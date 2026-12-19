"""The walk to Stormwind's mage trainers from the Valley of Heroes (1.4.3; Kooki3z 2026-11-28, "bug for 1.4.3", his
/agps debug route). The trainers are in the room the Wizard's Sanctum's portal leads to, the portal at the top of its
tower (#704, its trigger at 151.6). The trigger stands over a hole in the tower top's floor on the city's grid (149.2,
2 yd off); its own cell's floors are the rooms under it, 112.8 and down. So the portal's end was "off the grid"
(CityGrid's OffGrid) and, with the grids on, every walk to it from inside the city "no way on the city grid": the plan
walked out to the harbor's boat dock and back to the Mage Quarter (2,455 yd, his first shot), and once he backed up,
hearthed to Northshire and ran all the way back (his second). Walks from outside the city reached the portal's cell on
the floor under it. CityGrid's FloorsNear: a height with no floor in its own cell takes one in a cell next to it."""

import pytest

from azerothgps.gameharness import start

# (his routeDebug, 2026-11-28 01:31: his spot, level 1, Alliance, the stop)
START = (-9036.4, 452.7)
STOP = (-8989.7, 861.9, "Stormwind Mage Trainer")
DOCK = (-8654.5, 1344.4)  # (Stormwind Harbor's boat to Darkshore: where his route walked to first)
PORTAL = (-9020.1, 880.5, 151.6)  # (#704: Data/Transports.lua's Wizard's Sanctum row, z1)
TOP_FLOOR_Z = 145  # (the tower top's floor on the city's grid: 148-150)
# (backing up from his spot out through the Valley of Heroes' gate, the road's own line, 2 yd a step)
BACK = ([(-9036.4 - 27.0 * k / 30, 452.7 - 53.7 * k / 30) for k in range(0, 31, 3)]
        + [(-9063.4 - 27.0 * k / 30, 399.0 - 58.0 * k / 30) for k in range(0, 31, 3)])


@pytest.fixture(scope="module")
def game():
    lua, ns = start()
    st = ns.settings.gps
    st.worldGrid, st.cityGrid = True, True
    ns.WorldGrid.Set(True)
    ns.CityGrid.Set(True)
    ns.Router.SYNC_WALKS, ns.Router.WARM = False, True
    ns.Nav.FUN = False
    # (a hearthstone in the bags, bound at Northshire Abbey: the one his second shot used)
    lua.execute("AGPS_LEVEL = 1; UnitFactionGroup = function() return 'Alliance' end;"
                "GetBindLocation = function() return 'Northshire Abbey' end;"
                "GetItemCount = function(id) return id == 6948 and 1 or 0 end")
    ns.CharDB().faction = "Alliance"
    return lua, ns


def _frames(lua, ns, n, until=None, now=None):
    """`n` game frames (each: a redraw, then route work in a slice); the frame `until` came true at, or None. `now`:
    the slices' clock in ms (a Lua function; the CPU's by default)."""
    N, G, R = ns.Nav, ns.GPS, ns.Router
    now = now or lua.eval("function() return os.clock() * 1000 end")
    for i in range(n):
        lua.execute("AGPS_T = (AGPS_T or 1000) + 0.05")
        G.Update()
        G.PumpSearches()
        t1 = now()
        while R.HasWork() and now() - t1 < 8:
            res = R.Pump(now() + 4, now)
            done, fixed = res if isinstance(res, tuple) else (res, None)
            if done:
                N.SearchDone(fixed)
        if until and until():
            return i
    return None


def _settled(ns):
    # (and not a quick route still being bettered: rough first, 1.4.15, Nav.Improving; nor the trip being worked out
    # again after a faster way was swapped in: Nav shows the old route meanwhile, not pending, while its "route:" job
    # waits in the queue. On a slow or busy CI runner the test read the rough route there: Darnassus' bay swum with
    # Ghost Wolf, on #1529)
    N, R = ns.Nav, ns.Router
    r = N.route
    if r is None or r.pending or N.Improving():
        return False
    return not any(R.Queued(f"route:{r.version}:{o}") for o in ("false", "true"))


def _trip(lua, ns, x, y):
    N = ns.Nav
    N.Clear()
    lua.execute(f"AGPS_MAP = 1453; AGPS_POS = {{ {x}, {y}, 0 }}")
    N.SetStops(lua.eval(f"{{ {{ x = {STOP[0]}, y = {STOP[1]}, cont = 0, name = '{STOP[2]}' }} }}"), False, "red")
    assert _frames(lua, ns, 3000, lambda: _settled(ns)) is not None
    return N.route


def _legs(r):
    return list(r.legs.values())


def _walk_portal_ride_walk(ns, r):
    """The plan: a walk to the portal, the portal, a walk to the trainer; nothing else (no dock, no boat, no hearth)."""
    legs = _legs(r)
    said = [("ride " + str(lg.ride[8])) if lg.ride else f"walk ({lg.x1:.0f},{lg.y1:.0f})->({lg.x2:.0f},{lg.y2:.0f})"
            for lg in legs]
    assert len(legs) == 3, said
    assert legs[0].walk and (legs[0].x2, legs[0].y2) == pytest.approx(PORTAL[:2]), said
    assert legs[1].ride and legs[1].ride[8] == "teleporter" and "Wizard's Sanctum" in str(legs[1].ride[9]), said
    assert legs[2].walk and (legs[2].x2, legs[2].y2) == pytest.approx(STOP[:2]), said


def test_the_portal_top_is_on_the_city_grid(game):
    lua, ns = game
    CG = ns.CityGrid
    c = CG.City("Stormwind City")
    assert CG.OffGrid(c, *PORTAL) is False
    near = list(CG.FloorsNear(c, *PORTAL).values())
    assert near and abs(near[0].z - PORTAL[2]) <= CG.FLOOR_Z
    # (a height nothing round it is near: still off the grid, the Router's own's case, Ironforge's Hall of Thanes)
    assert CG.OffGrid(c, PORTAL[0], PORTAL[1], 80.0) is True


def test_the_walk_from_his_spot_climbs_the_tower_to_the_portal(game):
    lua, ns = game
    R = ns.Router
    R.SYNC_WALKS = True  # (searched at once, not in the background)
    try:
        r = R.Route(0, START[0], START[1], PORTAL[0], PORTAL[1], lua.table(tz=PORTAL[2]))
    finally:
        R.SYNC_WALKS = False
    assert not r.noWay and r.cityGrid == "Stormwind City"
    hs = list((r.fz or r.zs).values())
    assert hs[-1] >= TOP_FLOOR_Z  # (on the tower top, not the room under the portal)
    assert r.length < 900


def test_his_route_walks_to_the_portal_not_by_the_harbor(game):
    lua, ns = game
    r = _trip(lua, ns, *START)
    _walk_portal_ride_walk(ns, r)
    assert not any(lg.walk and (lg.x2, lg.y2) == pytest.approx(DOCK) for lg in _legs(r))
    assert r.length < 1000  # (2,455 yd by the dock)


def test_backing_up_through_the_valley_of_heroes_never_hearths(game):
    lua, ns = game
    _trip(lua, ns, *START)
    for x, y in BACK:
        lua.execute(f"AGPS_POS = {{ {x}, {y}, 0 }}")
        _frames(lua, ns, 400, lambda: _settled(ns))
        _walk_portal_ride_walk(ns, ns.Nav.route)
