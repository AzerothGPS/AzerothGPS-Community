"""A ride check whose walk is still searched doesn't turn the route round (1.4.8; the data volunteers' route flips, Kooki3z
approved 2026-12-05: from Thunder Bluff's central rise to a stop up in Thousand Needles the route went west on foot, then
east to Orgrimmar's zeppelin and round by Booty Bay's boat, then west again, at each recalculation: 7 turn-rounds in 15
minutes for the reporter).

The walk all the way there has no way on the world grid ("No way found yet"). A ride check (Nav's CompareRide) that
searched it said "rides", provisional (the rides' own walks still searched); the next check found that walk's search
queued again, weighed its stand-in line (a 4.6k yd sketch) and said "walk"; the stop's answer (rideLast) took each in
turn, and every route came out the other way. Now an answer whose walk all the way is still searched doesn't replace one
whose walk was searched, a way or none (Nav.RideWalkHeld); a final answer replaces any, as ever. The world grid and city
grid on (AGPS_TEST_WORLD_GRID=1's routing)."""

import pytest

from azerothgps.gameharness import start

RISE = (-1222.8, 84.4)  # (the flip's spot on the central rise, map 1456)
STOP = (-5429.3, -1647.3, 114.5)  # (Thousand Needles, the reporter's stop)


@pytest.fixture(scope="module")
def game():
    lua, ns = start()
    st = ns.settings.gps
    st.worldGrid, st.cityGrid = True, True
    ns.WorldGrid.Set(True)
    ns.CityGrid.Set(True)
    ns.Nav.FUN = False
    lua.execute("AGPS_LEVEL = 60; UnitFactionGroup = function() return 'Horde' end")
    ns.CharDB().faction = "Horde"
    return lua, ns


def test_a_check_with_the_walk_still_searched_is_held_only_after_one_that_searched_it(game):
    lua, ns = game
    N = ns.Nav
    H = N.RideWalkHeld
    N.rideWalkKnown = lua.eval("{}")
    assert not H(lua.eval("{ won = false, final = false }"), "s")  # (nothing searched before: taken)
    N.rideWalkKnown.s = True
    assert H(lua.eval("{ won = false, final = false }"), "s")  # (the stand-in's "walk" over the searched "rides")
    assert not H(lua.eval("{ won = false, final = false, walkKnown = true }"), "s")  # (searched again: taken)
    assert not H(lua.eval("{ won = false, final = true }"), "s")  # (final: taken, as ever)
    assert not H(lua.eval("{ won = true, final = false }"), "other")  # (another stop's)
    N.rideWalkKnown = lua.eval("{}")


def _route(lua, ns, x, y):
    """The route from (x, y) to STOP worked out afresh (a recalculation's: the ride checks' answers kept), its searches
    and the ride check run to the end."""
    N, R, WG = ns.Nav, ns.Router, ns.WorldGrid
    now = lua.eval("function() return os.clock() * 1000 end")
    WG.Reset()
    R.Reset()
    N.Clear()
    lua.execute(f"AGPS_T = (AGPS_T or 0) + 1000; AGPS_MAP = 1456; AGPS_POS = {{ {x}, {y}, 1 }}")
    N.SetStops(lua.eval(f"{{ {{ x = {STOP[0]}, y = {STOP[1]}, z = {STOP[2]}, cont = 1, name = 'stop' }} }}"), False,
               "red")
    R.SYNC_WALKS = False
    r = None
    try:
        for tick in range(600):
            lua.execute(f"AGPS_T = AGPS_T + 0.05")
            r = N.Route(x, y, 1)
            t1 = now()
            while R.HasWork() and now() - t1 < 8:
                res = R.Pump(now() + 4, now)
                done, fixed = res if isinstance(res, tuple) else (res, None)
                if done:
                    N.SearchDone(fixed)
            if (r and not r.pending) or (r is None and N.noWayGrid and not N.warming):
                break
    finally:
        while R.HasWork():
            R.Pump(now() + 50, now)
        R.SYNC_WALKS = True
    return r


def test_thunder_bluffs_rise_to_thousand_needles_keeps_one_plan(game):
    lua, ns = game
    plans = []
    for _ in range(4):
        r = _route(lua, ns, *RISE)
        assert r is not None
        plans.append(ns.Nav.RidesOf(r))
    # (the first route before any check's answer; from the first answer on, one plan, never the other way at the next)
    assert len(set(plans[1:])) == 1, plans
