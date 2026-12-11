"""Item 271 (1.4.11, Kooki3z 2026-12-10, Splithoof Hold: "need to make sure we can't route through walls in caves this
is a common issue"). In the cave against its west wall, indoors, the route to a hut outside went straight through the
wall: the start took the land's floor outside it (-43), a few yards off the cave's grid, not the cave's (-60.5). And by
the cave's east end, under its mesa, the land's own surfaces up top (114) lie 20 yd under the ground's coarse samples
(138), so an indoors start there was put on the mesa (WorldGrid.CaveNear, CaveFloorTop; Nav's N.GridStart). A stop on
a cave's wall is moved onto its floor (StopSnap.OffCaveWall).

The fast part of the cave walls sweep (`agps cave-wall-sweep`, cavewalls.py): a few caves' trips in, out, across and
from their walls' edges, none through the rock. The whole sweep is a separate, heavy run."""

from __future__ import annotations

import math

import pytest

pytest.importorskip("lupa.lua51")

from azerothgps import cavewalls as CW  # noqa: E402

SPLITHOOF = "cave282171"
WAY_IN = (-5075.0, -2360.0)
PLAYER = (-4993.6, -2286.0)  # (Kooki3z's spot in the screenshot, by the cave's west wall)
HUT = (-5043.8, -2329.0, -52.6)  # (the stop outside, by the hut)
UNDER_MESA = (-4950.9, -2403.8)  # (the cave's floor at -53 there; the mesa's top 114, its ground sampled 138)
# (caves the sweep's trips run on here: Splithoof Hold, and caves whose routes went through rock before the fix)
FAST_CAVES = [SPLITHOOF]


@pytest.fixture(scope="module")
def game():
    lua, ns = CW._game()
    yield lua, ns
    ns.settings.gps.worldGrid, ns.settings.gps.cityGrid = False, False


def _trip(lua, ns, frm, to, indoors=True):
    cv = {"cont": 1, "key": SPLITHOOF, "name": "Splithoof Hold"}
    trip = {"kind": "out", "from": (frm[0], frm[1], frm[2] if len(frm) > 2 else None), "to": to, "indoors": indoors}
    return CW.route_one(lua, ns, cv, trip)


def _route_points():
    r = CW.route_one.last
    out = []
    for i in range(1, len(r.parts) + 1):
        p = r.parts[i]
        if p.pts:
            for k in range(1, len(p.pts) + 1, 2):
                fz = p.fz and p.fz[(k + 1) // 2]
                out.append((p.pts[k], p.pts[k + 1], fz if isinstance(fz, (int, float)) else None))
    return out


def test_his_route_out_of_splithoof_hold_starts_on_the_caves_floor_and_leaves_by_its_mouth(game):
    lua, ns = game
    row = _trip(lua, ns, (*PLAYER, -60.5), HUT)
    assert not row.get("noway"), row
    pts = _route_points()
    assert pts[0][2] is not None and pts[0][2] < -55, pts[0]  # (the cave's floor, not the land's -43 outside the wall)
    near = min(math.hypot(x - WAY_IN[0], y - WAY_IN[1]) for x, y, _ in pts)
    assert near <= 30, f"not by the cave's mouth ({near:.0f} yd)"
    assert not row["issues"], row["issues"]


def test_an_indoors_start_under_the_mesa_is_on_the_caves_floor(game):
    lua, ns = game
    row = _trip(lua, ns, (*UNDER_MESA, -53.0), HUT)
    assert not row.get("noway"), row
    pts = _route_points()
    assert pts[0][2] is not None and pts[0][2] < -40, pts[0]  # (not the mesa's top, 114)
    assert not row["issues"], row["issues"]


def test_an_outdoors_start_by_the_wall_stays_on_the_land(game):
    # (outdoors, the game says so: the land's floor outside the wall, as before)
    lua, ns = game
    _trip(lua, ns, (*PLAYER, None), HUT, indoors=False)
    pts = _route_points()
    assert pts[0][2] is not None and pts[0][2] > -50, pts[0]


def test_a_stop_on_the_caves_wall_moves_onto_its_floor(game):
    lua, ns = game
    P = ns.Passability
    spot = lua.eval("function(x, y, z) return AGPS_NS.StopSnap.Spot({ x = x, y = y, z = z, cont = 1 }) end")
    raw = lua.eval("function(x, y) local v = AGPS_NS.Passability.OverlayRaw(1, x, y) return v end")
    # (on the wall between two of its passages: a closed cell)
    x, y, z = -4992.0, -2340.0, -56.0
    assert raw(x, y) == 2
    got = spot(x, y, z)
    assert got is not None
    mx, my = got[0], got[1]
    assert raw(mx, my) in (0, 3), (mx, my)
    assert math.hypot(mx - x, my - y) <= 8
    assert abs(got[2] - z) <= 8
    # (on its floor already: kept)
    assert spot(-4998.0, -2340.0, -55.0) is None
    assert P is not None


@pytest.mark.parametrize("key", FAST_CAVES)
def test_the_caves_trips_never_go_through_the_rock(game, key):
    lua, ns = game
    cvs = [c for c in CW.caves(lua, ns, only=key, spots=4)]
    assert cvs, key
    bad = []
    for cv in cvs:
        for trip in CW.trips_for(cv):
            row = CW.route_one(lua, ns, cv, trip)
            if row["issues"]:
                bad.append(row)
    assert not bad, bad
