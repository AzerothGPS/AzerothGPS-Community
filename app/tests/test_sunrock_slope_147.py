"""1.4.7: a walk's start on a slope the world grid leaves out is never put on a ledge over the player.

Kooki3z 2026-12-04, Stonetalon Mountains, walking to the new flight master at Sun Rock Retreat (Tharm) from the
mountain north-east of it ("not climable", his screenshot: the map's crosshair at 41.3, 52.3, the route's first yards
dashed from his arrow up the face). He stood on a face the bake has no surface for (the ground ~209 there); the
nearest cell with surfaces (WorldGrid.SurfacesAt's ring, NEAR_CELLS) was the ledge 26-28 yd over him, the walk started
up there, and its first pieces, drops off that ledge (Router.KIND_DROP, drawn dashed), were drawn from his spot up a 58
degree face. Now a start whose own cell has no surface keeps only the surfaces the terrain lets the player walk to
(WorldGrid.StartEnds, Passability.SegmentCost: never up a steep run): the walk starts down the slope he stands on.
"""

import math

import pytest

pytest.importorskip("lupa")

SLOPE = (1268.0, 1300.0)  # (his spot by the screenshot: the route's shape there matched it)
THARM = (968.1, 1042.3, 104.6)  # (Sun Rock Retreat's wind rider master, Data/Npcs.lua; Pois.lua's node 29 by him)


@pytest.fixture(scope="module")
def game():
    from azerothgps.gameharness import start
    lua, ns = start()
    st = ns.settings.gps
    st.cityGrid, st.worldGrid = True, True
    ns.WorldGrid.Set(True)
    ns.CityGrid.Set(True)
    ns.Nav.FUN = False
    ns.Router.SYNC_WALKS = True
    yield lua, ns
    st.cityGrid, st.worldGrid = False, False
    ns.WorldGrid.Set(False)
    ns.CityGrid.Set(False)


def _ground(lua):
    return lua.eval("function(x, y) local GD = AGPS_NS.Ground GD.force = true local h = GD.At(1, x, y) "
                    "GD.force = false return h end")


def _route(lua, ns, a, b, tz=None):
    ns.WorldGrid.Reset()
    ns.Router.WallsChanged()
    ns.Router.Reset()
    return ns.Router.Route(1, a[0], a[1], b[0], b[1], lua.table(offroad=True, tz=tz, maxDrop=ns.Nav.SafeDrop()))


def test_the_walk_from_the_slope_never_starts_up_the_ledge_over_him(game):
    lua, ns = game
    ground = _ground(lua)
    g0 = ground(*SLOPE)
    if g0 is None:
        pytest.skip("no ground data there")
    WG, P = ns.WorldGrid, ns.Passability
    c = WG.Cont(1)
    # (the case: his cell has no surface, and the nearest ring's are all on the ledge over him, none walked up to)
    near = WG.SurfacesAt(c, *SLOPE)
    near = [near[i] for i in range(1, len(near) + 1)]
    assert near and all(f.z > g0 + 20 for f in near), [f.z for f in near]
    assert all(P.SegmentCost(1, SLOPE[0], SLOPE[1], f.x, f.y) is None for f in near)
    starts = WG.StartEnds(c, SLOPE[0], SLOPE[1], None)
    starts = [starts[i] for i in range(1, len(starts) + 1)]
    assert starts and all(f.z <= g0 + WG.FLOOR_Z for f in starts), [f.z for f in starts]
    r = _route(lua, ns, SLOPE, THARM[:2], THARM[2])
    assert r and not r.noWay and r.fz, "no grid walk"
    pts = [(r.pts[i], r.pts[i + 1]) for i in range(1, len(r.pts), 2)]
    # (its first piece goes down from his spot, walkable by the terrain's rules; no piece of the first 100 yd climbs
    # over the ground he stands on)
    assert r.fz[1] <= g0 + WG.FLOOR_Z, (r.fz[1], g0)
    assert P.SegmentCost(1, pts[0][0], pts[0][1], pts[1][0], pts[1][1]) is not None
    along = 0.0
    for i in range(1, len(pts)):
        along += math.dist(pts[i - 1], pts[i])
        if along > 100:
            break
        assert r.fz[i + 1] <= g0 + WG.FLOOR_Z, (i, r.fz[i + 1], g0)
    assert pts[-1] == pytest.approx(THARM[:2], abs=1)


def test_from_the_ledge_itself_the_walk_still_drops_off_it(game):
    """Standing on the ledge (its own cell has surfaces): as before, the drops off it down to the mountain's road."""
    lua, ns = game
    ledge = (1254.0, 1284.0)
    g0 = _ground(lua)(*ledge)
    if g0 is None:
        pytest.skip("no ground data there")
    r = _route(lua, ns, ledge, THARM[:2], THARM[2])
    assert r and not r.noWay and r.fz
    assert abs(r.fz[1] - g0) <= ns.WorldGrid.FLOOR_Z, (r.fz[1], g0)
    kinds = [r.kinds[i] for i in range(1, len(r.pts) // 2)]
    assert ns.Router.KIND_DROP in kinds[:6], kinds[:6]
