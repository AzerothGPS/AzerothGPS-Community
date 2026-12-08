"""The same route asked for again through the API is not worked out again (1.4.9.1, a player's report relayed by Kooki3z
2026-12-07: "STUTTER and STUTTER ... it just lags the game so much, i have 7800x3d and it uses 90% of it").

Another addon calling AzerothGPS.RouteTo or RouteToStops over and over with the stops it set last time (each frame, on a
timer, on every event it gets) restarted the whole route each time, the map redrawn with it: in the game harness, about
85 ms of work a second at 4 calls a second against 8 ms for the same route set once, and the route never settled.
(Shortest Path Forever's lag came from the same thing: another addon asking it for routes again and again.) Now the
answer it got last time comes back while those stops are still the route's, and any change to the stops asks afresh.

Also Debug.lua's line a second says the Lua memory, a collection, the background work's state, the jobs queued and how
often the stops changed, so an exported debug log shows such a loop."""

import pytest

pytest.importorskip("lupa.lua51")

BRILL = (2254.0, 293.0)


@pytest.fixture(scope="module")
def game():
    from azerothgps.gameharness import start
    lua, ns = start()
    ns.Nav.FUN = False
    return lua, ns


@pytest.fixture(autouse=True)
def _clear(game):
    lua, ns = game
    ns.Nav.Clear()
    yield
    ns.Nav.Clear()


def _multi(lua, f, *args):
    t = lua.eval("""function(f, ...)
      local function pack(...) return { n = select('#', ...), ... } end
      return pack(f(...))
    end""")(f, *args)
    return tuple(t[i] for i in range(1, t.n + 1))


def test_route_to_the_same_place_again_keeps_the_route(game):
    lua, ns = game
    A, N = lua.globals().AzerothGPS, ns.Nav
    assert A.RouteTo(0, BRILL[0] + 300, BRILL[1], None, "Mill")[0] is True
    v, first = N.Version(), N.stops[1]
    route = N.Route(BRILL[0], BRILL[1], 0)
    assert route is not None and N.route is not None
    for _ in range(20):
        assert A.RouteTo(0, BRILL[0] + 300, BRILL[1], None, "Mill")[0] is True
    assert N.Version() == v and lua.eval('rawequal')(N.stops[1], first)
    assert N.route is not None  # (not dropped to be worked out again)
    # (another place, or another name: set as before)
    assert A.RouteTo(0, BRILL[0] + 320, BRILL[1], None, "Mill")[0] is True
    assert N.Version() != v
    v = N.Version()
    assert A.RouteTo(0, BRILL[0] + 320, BRILL[1], None, "Farm")[0] is True
    assert N.Version() != v


def test_any_change_to_the_stops_asks_afresh(game):
    lua, ns = game
    A, N = lua.globals().AzerothGPS, ns.Nav
    assert A.RouteTo(0, BRILL[0] + 300, BRILL[1], None, "Mill")[0] is True
    N.Clear()  # (the player cleared it)
    assert A.RouteTo(0, BRILL[0] + 300, BRILL[1], None, "Mill")[0] is True
    assert len(N.stops) == 1
    v = N.Version()
    # (the player put another stop on the end: the call's route isn't the route any more)
    N.AddStop(lua.table_from({"x": BRILL[0] - 200, "y": BRILL[1], "cont": 0, "name": "Mine"}), False)
    assert len(N.stops) == 2
    assert A.RouteTo(0, BRILL[0] + 300, BRILL[1], None, "Mill")[0] is True
    assert len(N.stops) == 1 and N.Version() != v


def test_route_to_stops_again_keeps_the_route_in_its_fastest_order(game):
    lua, ns = game
    A, N = lua.globals().AzerothGPS, ns.Nav

    def given():
        return lua.table_from([
            lua.table_from({"continent": 0, "x": BRILL[0] + 400, "y": BRILL[1], "name": "Far"}),
            lua.table_from({"continent": 0, "x": BRILL[0] + 100, "y": BRILL[1], "name": "Near"}),
        ])

    assert _multi(lua, A.RouteToStops, given())[:2] == (True, 2)  # (API 28: then the yards and the status)
    # (the fastest order worked out, maybe after: the stops moved, the same ones)
    N.Route(BRILL[0], BRILL[1], 0)
    v, names = N.Version(), [str(N.stops[i].name) for i in (1, 2)]
    for _ in range(10):
        assert _multi(lua, A.RouteToStops, given())[:2] == (True, 2)
    assert N.Version() == v and [str(N.stops[i].name) for i in (1, 2)] == names
    # (in the order given this time: another call)
    assert _multi(lua, A.RouteToStops, given(), lua.table_from({"fastest": False}))[:2] == (True, 2)
    assert N.Version() != v


def test_the_debug_log_s_line_a_second_says_memory_background_work_and_stop_changes(game):
    lua, ns = game
    D, N = ns.Debug, ns.Nav
    was = D.on
    D.on = True
    try:
        D.Second()  # (the first: a baseline)
        lua.execute("for _, p in pairs(AGPS_NS.perf) do p.total = p.total + 1 end")
        N.SetDestination(BRILL[0] + 300, BRILL[1], 0, "Mill")
        lua.execute("AGPS_NS.perf['redraw'] = AGPS_NS.perf['redraw'] or { last = 0, max = 0, n = 0, slow = 0, total = 0 }")
        lua.execute("AGPS_NS.perf['redraw'].total = AGPS_NS.perf['redraw'].total + 5")
        D.Second()
        log = D.log
        e = log[len(log)]
        assert e.what == "second"
        f = e.fields
        assert float(f.mem) > 0
        assert str(f.bg) in ("none", "keep", "warm", "build", "fresh", "landing", "reroute")
        assert f.jobs is not None and int(f.jobs) >= 0
        assert int(f.replans) >= 1  # (the stops set since the last line)
    finally:
        D.on = was


def test_a_guide_waypoint_moving_about_the_same_step_is_not_a_new_trip_each_look(game):
    """RestedXP's arrow moving its waypoint a few yards each look (the nearest of a step's spots as the player goes)
    made a new stop and a whole new trip every half a second: 210-290 ms of route work a second in the harness. Now
    the stop stays; a move far off is routed once it has stayed there Nav's GUIDE_MOVE_HOLD seconds."""
    lua, ns = game
    N, X = ns.Nav, ns.RestedXP
    lua.execute("""
      AGPS_STEP = { index = 3, title = "Go to the mill", active = true }
      RXPG_ARROW = { element = { wx = 293.0, wy = 2554.0, instance = 0, step = AGPS_STEP } }
    """)
    cdb = ns.CharDB()
    was = cdb.rxpFollow
    cdb.rxpFollow = False
    try:
        X.Toggle()
        assert X.On() and N.dest is not None and N.dest.rxp is not None
        v, d = N.Version(), N.dest
        for k in range(20):  # (ten seconds of looks, the waypoint a few yards about each time)
            lua.execute(f"RXPG_ARROW.element = {{ wx = {293.0 + (k % 7) * 3}, wy = {2554.0 + (k % 5) * 3}, "
                        "instance = 0, step = AGPS_STEP }")
            lua.execute("AGPS_T = AGPS_T + 0.5")
            X.Tick()
        assert N.Version() == v and lua.eval("rawequal")(N.dest, d)
        assert (d.x, d.y) == (2554.0, 293.0)
        # (far off, and staying there: the stop moves, once)
        lua.execute("RXPG_ARROW.element = { wx = 293.0, wy = 2754.0, instance = 0, step = AGPS_STEP }")
        X.Tick()
        assert N.Version() == v
        for _ in range(int(N.GUIDE_MOVE_HOLD / 0.5) + 1):
            lua.execute("AGPS_T = AGPS_T + 0.5")
            X.Tick()
        assert N.Version() != v and round(N.dest.x) == 2754
        v = N.Version()
        lua.execute("AGPS_T = AGPS_T + 0.5")
        X.Tick()
        assert N.Version() == v
        # (the next step: a new stop at once, as always)
        lua.execute("""
          AGPS_STEP.completed = true
          AGPS_STEP4 = { index = 4, title = "Go to the farm", active = true }
          RXPG_ARROW = { element = { wx = 393.0, wy = 2354.0, instance = 0, step = AGPS_STEP4 } }
        """)
        X.Tick()
        assert round(N.dest.x) == 2354
    finally:
        if X.On():
            X.Toggle()
        cdb.rxpFollow = was
        lua.execute("RXPG_ARROW = nil")
