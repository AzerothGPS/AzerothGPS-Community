"""Orgrimmar's Cleft of Shadow: no route from by its tunnel (1.4.9; a player's report on 1.4.8, an Italian client, Horde,
level 22: "whichever quest I select, the route either doesn't appear or takes an unnecessary detour outside the city",
a faint straight line from the Cleft out past the walls to the zeppelin towers, "Working out the route..." that never
went, the frame rate down). The world grid and city grid on (AGPS_TEST_WORLD_GRID=1's routing).

Under the Cleft's floor (-17) the city's grid has the land under it too (-25): patches walked to from nowhere and
walking nowhere. By the tunnel from the Valley of Strength the Cleft's floor has no surface in a few cells, the land
under it the only one there; the floor followed (CityGrid.TrackFloor) took it, and 1.4.8's N.CityGridFloorAt kept it
across the whole Cleft (no road at -25 near: the grid's floor held). Every walk from that floor was "no way", and the
plan searched the continent for another (the zeppelins, Ratchet's boat), each frame, never settling: its stand-in the
straight line to the zeppelin dock. Now a patch with no way out (CityGrid.Sealed) is never a walk's start, and the land
under a floor (CityGrid.Buried) never the floor followed."""

import math

import pytest

pytest.importorskip("lupa")

FM = (1676.2, -4313.4)  # (Doras, Orgrimmar's wind rider master, up on his tower)
NEERU = (1800.7, -4374.5)  # (Neeru Fireblade, in the Cleft of Shadow, -17)
GANRUL = (1850.3, -4357.3)  # (Gan'rul Bloodeye, further in)
TUNNEL = (1775.0, -4403.0)  # (by the tunnel from the Valley of Strength: the Cleft's floor has no surface in its cell)
CITY_X = 1600.0  # (south of this: out of the Valley of Strength's gate, toward the zeppelin towers at 1,361)
SETTLE_FRAMES = 60
NODE_BUDGET = 20000


@pytest.fixture(scope="module")
def game():
    from azerothgps.gameharness import start
    lua, ns = start()
    st = ns.settings.gps
    st.worldGrid, st.cityGrid = True, True
    ns.WorldGrid.Set(True)
    ns.CityGrid.Set(True)
    ns.Nav.FUN = False
    lua.execute("AGPS_LEVEL = 22; IsIndoors = function() return false end")
    lua.execute("UnitFactionGroup = function() return 'Horde', 'Horde' end")
    cdb = ns.CharDB()
    cdb.faction = "Horde"
    # (Orgrimmar's and the Crossroads' flight paths known, as a level 22 Horde player's are)
    cdb.taxiNodes = lua.eval("{ [1414] = { nodes = { { nodeID = 23, known = true }, { nodeID = 22, known = true } } } }")
    ns.Nav.FlightsChanged()
    return lua, ns


def _walk(lua, ns, pts, seed):
    """The player walked along `pts` (half a yard a step, the floor trackers updated each), from a floor followed of
    `seed` at the first; returns the floors followed on the way."""
    N = ns.Nav
    N.Clear()
    ns.Router.Reset()
    N.ResetTrack()
    N.ResetGridTrack()
    lua.execute(f"AGPS_T = (AGPS_T or 0) + 1000; AGPS_POS = {{ {pts[0][0]}, {pts[0][1]}, 1 }}")
    N.SetTrackForTests(1, pts[0][0], pts[0][1], seed)
    zs = []
    for (ax, ay), (bx, by) in zip(pts, pts[1:]):
        n = max(1, int(math.dist((ax, ay), (bx, by)) / 0.5))
        for i in range(1, n + 1):
            x, y = ax + (bx - ax) * i / n, ay + (by - ay) * i / n
            lua.execute(f"AGPS_T = AGPS_T + 0.075; AGPS_POS = {{ {x}, {y}, 1 }}")
            N.Status(x, y, 1)
            zs.append(((round(x), round(y)), N.FollowedZ(1)))
    return zs


def _route_to_fm(lua, ns, x, y):
    """The route to Doras worked out as the game does (in slices between frames): (frames till settled or None, nodes
    searched, its points)."""
    N, R, WG, CG = ns.Nav, ns.Router, ns.WorldGrid, ns.CityGrid
    now = lua.eval("function() return os.clock() * 1000 end")
    N.SetStops(lua.eval(f"{{ {{ x = {FM[0]}, y = {FM[1]}, cont = 1, name = 'fm' }} }}"), False, "red")
    n0 = WG.stats.nodes + CG.stats.nodes
    R.SYNC_WALKS = False
    settled, r = None, None
    try:
        for k in range(SETTLE_FRAMES * 3):
            lua.execute("AGPS_T = AGPS_T + 0.05")
            N.Status(x, y, 1)
            r = N.Route(x, y, 1)
            t1 = now()
            while R.HasWork() and now() - t1 < 8:
                res = R.Pump(now() + 4, now)
                done, fixed = res if isinstance(res, tuple) else (res, None)
                if done:
                    N.SearchDone(fixed)
            if r and not r.pending:
                settled = k
                break
    finally:
        while R.HasWork():
            R.Pump(now() + 50, now)
        R.SYNC_WALKS = True
    pts = []
    full = r and not r.pending and r.fullFirst
    if full and full.pts:
        p = [full.pts[i] for i in range(1, len(full.pts) + 1)]
        pts = [(p[i], p[i + 1]) for i in range(0, len(p) - 1, 2)]
    return settled, WG.stats.nodes + CG.stats.nodes - n0, pts


def test_the_land_under_the_cleft_is_a_buried_patch_and_the_cleft_floor_isnt(game):
    lua, ns = game
    CG = ns.CityGrid
    c = CG.City("Orgrimmar")

    def floors(x, y):
        out = []
        ci = CG.CellAt(c, x, y)
        for f in CG.SurfacesAt(c, x, y).values():
            if f.ci == ci:
                sealed, buried = CG.Sealed(c, f.s, f.ci)
                out.append((round(f.z, 1), sealed, buried))
        return out

    tunnel = floors(*TUNNEL)
    assert tunnel and all(z < -20 and sealed and buried for z, sealed, buried in tunnel), tunnel
    neeru = floors(*NEERU)
    assert any(-20 < z < -10 and not sealed for z, sealed, _b in neeru), neeru
    assert any(sealed and buried for z, sealed, buried in neeru if z < -20), neeru  # (the land under him)
    vos = floors(1600.0, -4390.0)
    assert vos and not any(sealed for _z, sealed, _b in vos), vos


def test_walked_by_the_tunnel_and_back_the_floor_followed_stays_the_cleft_s(game):
    # (1.4.8: by the tunnel the floor followed went down to the land under the Cleft, -25, and stayed there all the way
    # back in past Neeru to Gan'rul; no route came from anywhere in the Cleft)
    lua, ns = game
    zs = _walk(lua, ns, [NEERU, (1774.0, -4404.0), NEERU, GANRUL], -17.3)
    assert not [p for p in zs if p[1] is not None and p[1] < -20], [p for p in zs if p[1] is not None and p[1] < -20][:5]
    settled, nodes, pts = _route_to_fm(lua, ns, *GANRUL)
    assert settled is not None and settled <= SETTLE_FRAMES, (settled, nodes)
    assert nodes <= NODE_BUDGET, nodes
    assert pts and math.dist(pts[-1], FM) < 5 and min(x for x, _y in pts) > CITY_X, pts[:6]


def test_from_by_the_tunnel_the_route_to_the_flight_master_comes_and_stays_in_the_city(game):
    # (the player's screenshot: standing by the tunnel, a faint straight line out past the walls to the zeppelin dock,
    # "Working out the route..." the whole time; 1.4.7.1 the same at this spot)
    lua, ns = game
    _walk(lua, ns, [NEERU, TUNNEL], -17.3)
    settled, nodes, pts = _route_to_fm(lua, ns, *TUNNEL)
    assert settled is not None and settled <= SETTLE_FRAMES, (settled, nodes)
    assert nodes <= NODE_BUDGET, nodes
    assert pts and math.dist(pts[-1], FM) < 5, pts[-3:]
    assert min(x for x, _y in pts) > CITY_X, [(round(x), round(y)) for x, y in pts]
