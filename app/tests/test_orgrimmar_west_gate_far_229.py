"""Item 229 (Kooki3z 2026-12-08, 1.4.9.1): from Orgrimmar's west side (the Valley of Honor) to Felfire Hill in Ashenvale,
the route went down the east side, out of the SOUTH (main) gate, round past Rocktusk Farm and back west to the river
canyon: 2.8k yd for a stop 1.3k yd off. The way out is the WEST gate.

1.4.6's fix (test_orgrimmar_west_gate_146.py) tried the city's edge where the straight line meets it, only for a stop
within WG.CROSS_DETOUR_NEAR_YD of it; Felfire Hill is far beyond, and the straight line from the Valley of Honor meets
the city's edge on its cliffs. Now a capital's gates (WG.CITY_GATES) are tried too: the west gate's bridge, at its west
end (the world grid has no deck nearer the gate, only the canyon's floor under it), its walk outside ending on the
bridge's floor (WG.Walk's opts.strictEnd).

Each check here failed before (main gate, 2.2-2.8k yd)."""

import math

import pytest

pytest.importorskip("lupa.lua51")

FELFIRE_HILL = (2050.0, -3016.7)
VALLEY_OF_HONOR = (1920.0, -4270.0)
VALLEY_OF_SPIRITS = (1600.0, -4300.0)
MAIN_GATE_X = 1500.0  # (south of this: out of, or in by, the main gate; the west gate's bridge is at x 1,650-1,730)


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


def _by_the_west_gate(r, pts, a, b):
    where = (round(r.length), [(round(x), round(y)) for x, y in pts[::max(1, len(pts) // 16)]])
    assert min(x for x, _y in pts) > MAIN_GATE_X, where  # (never south to the main gate)
    assert any(math.dist(p, (1650.0, -3840.0)) < 60 for p in pts), where  # (over the west gate's bridge)
    assert r.length < 1.7 * math.dist(a, b), where


@pytest.mark.parametrize("a", [VALLEY_OF_HONOR, VALLEY_OF_SPIRITS], ids=["valley_of_honor", "valley_of_spirits"])
def test_from_west_orgrimmar_to_felfire_hill_leaves_by_the_west_gate(game, a):
    lua, ns = game
    r, pts = _route(lua, ns, a, FELFIRE_HILL)
    assert math.dist(pts[-1], FELFIRE_HILL) < 5
    _by_the_west_gate(r, pts, a, FELFIRE_HILL)


@pytest.mark.parametrize("b", [VALLEY_OF_HONOR, VALLEY_OF_SPIRITS], ids=["valley_of_honor", "valley_of_spirits"])
def test_from_felfire_hill_into_west_orgrimmar_comes_in_by_the_west_gate(game, b):
    lua, ns = game
    r, pts = _route(lua, ns, FELFIRE_HILL, b)
    assert math.dist(pts[-1], b) < 5
    _by_the_west_gate(r, pts, FELFIRE_HILL, b)


def test_the_main_gate_still_goes_south(game):
    # (a trip to the south: out of the main gate, as before)
    lua, ns = game
    a, b = VALLEY_OF_SPIRITS, (1180.0, -4410.0)  # (Durotar's road south of the city)
    r, pts = _route(lua, ns, a, b)
    assert math.dist(pts[-1], b) < 5
    assert r.length < 1.6 * math.dist(a, b) + 150, r.length
