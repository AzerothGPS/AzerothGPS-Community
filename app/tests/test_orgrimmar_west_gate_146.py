"""Orgrimmar's west gate from outside (1.4.6, Kooki3z 2026-12-03 on the 1.4.6 test build: outside Orgrimmar to the
west, across the canyon from the west gate, a stop at the gate: the route went far south, east past Rocktusk Farm, in
through the main gate (Valley of Strength), through the city and out of the west gate to the stop).

Not new in 1.4.6 (1.4.5 the same): a leg with one end in a capital (WorldGrid.lua's WG.Leg) crossed into the city where
the Router's own route does, and the Router's own goes by the roads, whose only way into Orgrimmar is the main gate.
Now, when that way in is a long way round (WG.CROSS_DETOUR_*), the city's edge where the straight line meets it is tried
too (its spots, WG.OtherCrossings), and the shorter of the two is the route."""

import math

import pytest

pytest.importorskip("lupa.lua51")

WEST_GATE = [(1700.0, -3925.0), (1720.0, -3945.0)]  # (just inside the west gate; the bridge over the canyon west of it)
OUTSIDE = [(1336.0, -3628.0), (1300.0, -3800.0)]  # (the road south-west of the canyon; the canyon's far side)
CITY_WEST_Y = -4000.0  # (east of this: into the city past its west side; Rocktusk Farm is at -4,217, the main gate -4,372)


@pytest.fixture(scope="module")
def game():
    from azerothgps import worldcoverage as WC
    lua, ns = WC._game()
    ns.Nav.FUN = False
    ns.settings.gps.avoidHostile, ns.settings.gps.avoidHighZones = False, False
    lua.execute('UnitFactionGroup = function() return "Horde", "Horde" end; AGPS_LEVEL = 60')
    return lua, ns


def _route(lua, ns, a, b):
    R = ns.Router
    R.SYNC_WALKS = True
    R.Reset()
    R.ClearSegMemo()
    r = R.Route(1, a[0], a[1], b[0], b[1], lua.table_from({"offroad": True}))
    assert r is not None and r != "pending" and not r.noWay, (a, b)
    pts = [(r.pts[i], r.pts[i + 1]) for i in range(1, len(r.pts) + 1, 2)]
    return r, pts


@pytest.mark.parametrize("b", WEST_GATE, ids=["gate", "bridge"])
@pytest.mark.parametrize("a", OUTSIDE, ids=["road", "canyon"])
def test_to_the_west_gate_from_outside_goes_in_by_it(game, a, b):
    lua, ns = game
    r, pts = _route(lua, ns, a, b)
    assert math.dist(pts[-1], b) < 5
    assert min(y for _x, y in pts) > CITY_WEST_Y, (r.length, [(round(x), round(y)) for x, y in pts])
    assert r.length < 2 * math.dist(a, b) + 150, r.length


@pytest.mark.parametrize("a", WEST_GATE, ids=["gate", "bridge"])
def test_out_of_the_west_gate_to_outside(game, a):
    lua, ns = game
    b = OUTSIDE[0]
    r, pts = _route(lua, ns, a, b)
    assert math.dist(pts[-1], b) < 5
    assert min(y for _x, y in pts) > CITY_WEST_Y, (r.length, [(round(x), round(y)) for x, y in pts])
    assert r.length < 2 * math.dist(a, b) + 150, r.length


def test_the_main_gate_still_goes_in_by_it(game):
    # (a trip the roads take in by the main gate: in by it, as before)
    lua, ns = game
    a, b = (1180.0, -4410.0), (1621.0, -4361.0)  # (Durotar's road south of the city, to the Valley of Strength)
    r, pts = _route(lua, ns, a, b)
    assert math.dist(pts[-1], b) < 5
    assert r.length < 1.6 * math.dist(a, b) + 150, r.length
