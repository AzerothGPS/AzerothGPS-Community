"""Camp Taurajo's buildings: routes out by their doors, not through their walls (1.4.10, Kooki3z 2026-12-06).

- Inside the long tent north-east of the "Camp Taurajo" label (the Barrens 45.4, 59.1; taurenlonghouse in
  Data/Indoors.lua, the inn): "sends me out the side wall here, only way out of the building is green". The route to a
  stop south-east of the camp left through the tent's north-east wall; the only way out is its doorway in the
  north-west end, toward the road.
- The big hut west of it (taurenhutbig: Mahani, Gahroot and the trainers) has one doorway, on its north side; routes
  from inside it west and north-west went out through its west end.

Both from the world grid's 8.33 yd cells, which straddle the buildings' walls. Camp Taurajo was a walled town (cluster
1016, finepatch.WALLED, kept in 1.4.5's batch 5) but open only over its stacked floors; it ships now as a town on the
ground whose buildings are fenced (finepatch.WALLED_ROOFED, as Brill and Tarren Mill): the coarse grid keeps out of
the buildings, and a leg with an end in one walks the 2 yd patch, in and out by the doors.

The walls and doorways below are the buildings' collision faces cut at 1.5 yd over the floor (the client's
taurenlonghouse and taurenhutbig, `agps fine-patch extract --only 1016`'s triangles).
"""

from __future__ import annotations

import math

import pytest

pytest.importorskip("lupa.lua51")

from test_cave_inside_routes import points, settle  # noqa: E402

TOWN = "The Barrens -2376,-1938"
SE_STOP = (-2643.9, -2190.4)  # (the Barrens 47.5, 63.0: south-east of the camp, past the huts)
# The long tent (its floor 96.5): its long walls run north-west to south-east; its one doorway is in the north-west end.
LONGHOUSE_IN = [(-2363.0, -1986.0), (-2368.0, -1995.0)]  # (where Kooki3z stood; the inn's middle, by Innkeeper Byula)
LONGHOUSE_WALLS = [
    ((-2352.2, -1977.3), (-2366.6, -2001.8)), ((-2366.6, -2001.8), (-2375.3, -2016.6)),  # (north-east, the old way out)
    ((-2370.2, -1966.7), (-2379.4, -1982.3)), ((-2379.4, -1982.3), (-2393.4, -2006.0)),  # (south-west)
    ((-2375.3, -2016.6), (-2382.1, -2012.6)), ((-2382.1, -2012.6), (-2393.4, -2006.0)),  # (the south-east end)
    ((-2352.2, -1977.3), (-2357.4, -1974.3)), ((-2365.1, -1969.7), (-2370.2, -1966.7)),  # (the north-west end's sides)
]
LONGHOUSE_DOOR = ((-2357.4, -1974.3), (-2365.1, -1969.7))  # (the gap in the north-west end)
# The big hut (its floor 96.5): its doorway on the north side, between its north walls.
HUT_IN = [(-2400.3, -1929.8), (-2402.2, -1911.0)]  # (Mahani's spot; Gahroot's)
HUT_DOOR = (-2387.6, -1917.8)
HUT_WEST_WALLS = [((-2410.3, -1918.1), (-2411.3, -1922.2)), ((-2411.3, -1918.7), (-2409.9, -1913.0)),
                  ((-2409.6, -1903.8), (-2410.8, -1898.6)), ((-2396.6, -1899.1), (-2395.9, -1904.4)),
                  ((-2397.7, -1901.3), (-2397.6, -1898.1)), ((-2409.6, -1903.8), (-2408.4, -1906.7))]
WEST_STOP = (-2376.0, -1778.0)  # (160 yd west of the camp, by the road)


@pytest.fixture(scope="module")
def game():
    from azerothgps.gameharness import start
    lua, ns = start()
    ns.Nav.FUN = False
    st = ns.settings.gps
    st.worldGrid, st.cityGrid = True, True
    ns.WorldGrid.Set(True)
    ns.CityGrid.Set(True)
    lua.execute("AGPS_LEVEL = 22; UnitFactionGroup = function() return 'Horde' end")
    ns.CharDB().faction = "Horde"
    lua.execute("AGPS_IND_WAS = IsIndoors")
    yield lua, ns
    lua.execute("IsIndoors = AGPS_IND_WAS")
    st.worldGrid, st.cityGrid = False, False


def _route(lua, ns, start, stop, indoors=True):
    lua.execute(f"IsIndoors = function() return {'true' if indoors else 'false'} end")
    ticks, r, nodes = settle(lua, ns, start, stop, "nil", cont=1)
    assert ticks is not None, nodes
    assert r is not None and not r.noWay, "no route"
    return [p[:2] for p in points(r)]


def _crosses(p1, p2, q1, q2) -> bool:
    def cr(o, a, b):
        return (a[0] - o[0]) * (b[1] - o[1]) - (a[1] - o[1]) * (b[0] - o[0])
    return cr(q1, q2, p1) * cr(q1, q2, p2) < 0 and cr(p1, p2, q1) * cr(p1, p2, q2) < 0


def _walls_crossed(pts, walls):
    return [(a, b) for a, b in zip(pts, pts[1:]) for q1, q2 in walls if _crosses(a, b, q1, q2)]


@pytest.mark.parametrize("start", LONGHOUSE_IN)
def test_out_of_camp_taurajo_s_long_tent_by_its_north_west_door(game, start):
    lua, ns = game
    pts = _route(lua, ns, start, SE_STOP)
    assert not _walls_crossed(pts, LONGHOUSE_WALLS), "out through the long tent's walls"
    assert any(_crosses(a, b, *LONGHOUSE_DOOR) for a, b in zip(pts, pts[1:])), "not out by the north-west doorway"


@pytest.mark.parametrize("start", HUT_IN)
def test_out_of_camp_taurajo_s_big_hut_by_its_north_door(game, start):
    lua, ns = game
    pts = _route(lua, ns, start, WEST_STOP)
    assert min(math.dist(p, HUT_DOOR) for p in pts) <= 4, "not out by the hut's north door"
    assert not _walls_crossed(pts, HUT_WEST_WALLS), "out through the hut's west end"


def test_camp_taurajo_is_a_ground_town_with_fenced_buildings_no_npc_lost(game):
    """Its patch ships as Brill's (finepatch.WALLED_ROOFED), and no NPC of the camp loses its floor with it."""
    from azerothgps import finepatch as FP
    lua, ns = game
    assert TOWN in [w[1] for w in FP.WALLED] and TOWN in FP.WALLED_ROOFED
    assert ns.FinePatch.GroundFenceAt(1, *LONGHOUSE_IN[1]) and ns.FinePatch.GroundFenceAt(1, *HUT_IN[0])
    R = ns.Router
    c, _n, x0, y0, x1, y1 = next(w for w in FP.WALLED if w[1] == TOWN)
    npcs = []
    for n in ns.Layers.ShippedNpcs()[0].values():
        sp = n.spawns
        for i in range(1, len(sp) - 2, 4):
            if sp[i] == c and x0 <= sp[i + 1] <= x1 and y0 <= sp[i + 2] <= y1:
                npcs.append((sp[i + 1], sp[i + 2], sp[i + 3]))
    assert npcs
    start = (x1 + 40, (y0 + y1) / 2)

    def reached(on):
        ns.settings.gps.finePatches = None if on else False
        n = 0
        for q in npcs[:8]:
            R.SYNC_WALKS = True
            R.Reset()
            r = R.Route(c, start[0], start[1], q[0], q[1], lua.table_from({"offroad": True, "tz": q[2]}))
            if not r or r.noWay:
                continue
            pts = [(r.pts[i], r.pts[i + 1]) for i in range(1, len(r.pts) + 1, 2)]
            if math.dist(pts[-1], q[:2]) < 5 and r.fz and abs(r.fz[len(r.fz)] - q[2]) < 3:
                n += 1
        return n

    try:
        on, off = reached(True), reached(False)
    finally:
        ns.settings.gps.finePatches = None
    assert on >= off, (on, off)
