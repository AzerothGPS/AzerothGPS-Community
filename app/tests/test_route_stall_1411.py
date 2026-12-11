"""A background job that never finishes can't hold a route back for good (1.4.11, item 283).

Kooki3z 2026-12-10, live client, RestedXP's Horde 30s just after "Exit Thunder Bluff": "look at my log after reload,
this route wont resolve". Mulgore at (-1033.1, -200.8) to "Follow the path up to Skywatcher Plateau" and on to Hgarth.
`/agps debug route` saved no route at all (no legs, no points), the ride check to the first stop done (walk) and none
asked for Hgarth: the route's own job never landed. Another /reload and it settled; offline (world grid and city grid
on, his settings, pumped in the game's slices) it settles in seconds. Whatever held the queue was the session's.

The orphan check (Nav's KickWait, item 80) only works a waiting route out again when the background queue is empty; a
job that never finishes keeps it from ever being empty, and ahead of the route's own job it takes every slice. Now a
route waiting Nav.STALL_SECONDS with work queued puts the jobs started Nav.JOB_STALL_SECONDS ago and still running
behind the others (Router.DemoteStalled), and `/agps debug route` saves what the route waited on: routing paused or not,
how long it waited, the queue with each job's age, the stall watch's last look.

The stall injected here: a job that yields forever, queued ahead of everything, before the stops are set.
"""

import pytest

from azerothgps.gameharness import start

PLAYER = (-1033.1, -200.8)  # (Mulgore, by Thunder Bluff's way down; his routeDebug at 23:19:24)
SKYWATCHER = (-445.0, 7.9)


@pytest.fixture(scope="module")
def game():
    lua, ns = start()
    st = ns.settings.gps
    st.worldGrid, st.cityGrid = True, True
    st.avoidHostile, st.avoidHighZones, st.avoidElites = True, True, True
    ns.WorldGrid.Set(True)
    ns.CityGrid.Set(True)
    ns.Nav.FUN = False
    lua.execute("AGPS_LEVEL = 31; UnitFactionGroup = function() return 'Horde' end")
    ns.CharDB().faction = "Horde"
    return lua, ns


def _drive(lua, ns, seconds, stuck_job=False):
    """Stops set at the player's spot (the stuck job queued first when asked), the game's frames for `seconds` of game
    time, each with a slice of the background queue as GPSFrame pumps it. Returns (route, seconds it took or None)."""
    N, R, WG = ns.Nav, ns.Router, ns.WorldGrid
    now = lua.eval("function() return os.clock() * 1000 end")
    WG.Reset()
    R.Reset()
    N.Clear()
    x, y = PLAYER
    lua.execute(f"AGPS_T = (AGPS_T or 0) + 1000; AGPS_MAP = 1412; AGPS_POS = {{ {x}, {y}, 1 }}")
    R.SYNC_WALKS = False
    if stuck_job:
        lua.eval("function(R) R.Background('test:stuck', function() while true do coroutine.yield() end end, nil, 'now') end")(R)
    N.SetStops(lua.eval(f"{{ {{ x = {SKYWATCHER[0]}, y = {SKYWATCHER[1]}, cont = 1, name = 'Skywatcher' }} }}"),
               False, "red")
    r, took = None, None
    try:
        for tick in range(int(seconds / 0.05)):
            lua.execute("AGPS_T = AGPS_T + 0.05")
            r = N.Route(x, y, 1)
            t1 = now()
            while R.HasWork() and now() - t1 < 6:
                res = R.Pump(now() + 3, now)
                done, fixed = res if isinstance(res, tuple) else (res, None)
                if done:
                    N.SearchDone(fixed)
            if r is not None and not r.pending:
                took = tick * 0.05
                break
    finally:
        R.DropJobs(lua.eval("function(k) return k == 'test:stuck' end"))
        while R.HasWork():
            R.Pump(now() + 50, now)
        R.SYNC_WALKS = True
    return r, took


def test_the_route_settles_with_nothing_stuck(game):
    lua, ns = game
    r, took = _drive(lua, ns, 30)
    assert took is not None, "no route from Mulgore to Skywatcher Plateau in 30 s"
    assert not ns.Nav.stalls


def test_a_job_that_never_finishes_is_put_behind_and_the_route_settles(game):
    lua, ns = game
    N = ns.Nav
    before = N.stalls
    r, took = _drive(lua, ns, 90, stuck_job=True)
    assert took is not None, "the stuck job held the route back for good"
    assert took <= N.STALL_SECONDS + N.JOB_STALL_SECONDS + 30
    assert N.stalls > before
    assert "test:stuck" in list(N.lastStall.moved.values())
    assert ns.Router.stats.stalled >= 1


def test_debug_route_saves_what_the_route_waits_on(game):
    lua, ns = game
    N, R = ns.Nav, ns.Router
    R.SYNC_WALKS = False
    try:
        lua.eval("function(R) R.Background('test:stuck2', function() while true do coroutine.yield() end end, nil, 'now') end")(R)
        now = lua.eval("function() return os.clock() * 1000 end")
        R.Pump(now() + 1, now)
        lua.execute("AGPS_T = AGPS_T + 3")
        lua.execute("SlashCmdList.AZEROTHGPS('debug route')")
        db = ns.db.routeDebug
        jobs = list(db.jobs.values())
        assert any(j.startswith("test:stuck2 started") for j in jobs), jobs
        assert db.jobCount >= 1
        assert db.wait is not None and db.stalls is not None
    finally:
        R.DropJobs(lua.eval("function(k) return k == 'test:stuck2' end"))
        R.SYNC_WALKS = True
