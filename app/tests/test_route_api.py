"""API 24 (issue #1017, 1.4.3): the route read only, for companion addons (RouteApi.lua). AzerothGPS.Journey() answers in
the shape Shortest Path Forever's Journey() does (a goal, ordered legs with mode, text, from, to and seconds, the time
left), Route() is its plainer name, OnRouteChanged / Subscribe tell of replans, settling and clearing; and while Shortest
Path Forever isn't loaded, its global ShortestPathForever.API answers with ours (never replacing the real one)."""

import pytest

from test_addon_lua import env, load, nav_env  # noqa: F401 (fixtures)

pytest.importorskip("lupa")

UNDERCITY = (1600.0, 240.0, 0)
RAZOR_HILL = (-440.0, -4700.0, 1)
VALLEY = (-600.0, -4180.0, 1)


@pytest.fixture
def route_env(nav_env):
    lua, ns = nav_env
    load(lua, ns, "Api.lua", "RouteApi.lua")
    ns.RouteApi.Reset()
    return lua, ns, lua.globals().AzerothGPS


def trip(lua, ns, *places):
    ns.Nav.SetStops(lua.table(*[lua.table(x=x, y=y, cont=c, name=f"Stop {i}") for i, (x, y, c) in enumerate(places, 1)]))
    ns.Nav.Route(*UNDERCITY)


def multi(lua, f, *args):
    """Every value a Lua function returns, a leading nil too (lupa keeps only the first)."""
    t = lua.eval("""function(f, ...)
      local function pack(...) return { n = select('#', ...), ... } end
      return pack(f(...))
    end""")(f, *args)
    return tuple(t[i] for i in range(1, t.n + 1))


def same(lua, a, b):
    """Whether a and b are the same Lua table (lupa's == compares its Python wrappers)."""
    return lua.eval("rawequal")(a, b) is True


def items(t):
    return [t[i] for i in range(1, len(t) + 1)]


def check_place(p, need_map=True):
    assert p is not None
    assert isinstance(p.worldX, float) and isinstance(p.worldY, float) and p.level is not None
    if need_map:
        assert isinstance(p.map, int) and p.map > 0
        assert 0 <= p.x <= 1 and 0 <= p.y <= 1


def test_journey_of_a_trip_by_zeppelin_with_two_stops(route_env):
    lua, ns, A = route_env
    trip(lua, ns, RAZOR_HILL, VALLEY)
    j = A.Journey()
    assert j.provider == "AzerothGPS" and j.index == 1 and j.guided is True and j.settling is False
    assert j.owner is None  # (the player's own route)
    # the goal: the trip's last stop, named, on its zone's map (Durotar), with our own world position
    check_place(j.goal)
    assert j.goal.title == "Stop 2" and j.goal.map == 1411
    assert (j.goal.worldX, j.goal.worldY, j.goal.level) == VALLEY
    assert [s.title for s in items(j.stops)] == ["Stop 1", "Stop 2"]
    legs = items(j.legs)
    assert [leg.mode for leg in legs] == ["walk", "zeppelin", "walk", "walk"]
    assert [leg.stop for leg in legs] == [1, 1, 1, 2]
    for leg in legs:
        assert isinstance(leg.text, str) and leg.text and "|c" not in leg.text and "|T" not in leg.text
        assert isinstance(leg.seconds, int) and leg.seconds > 0
        check_place(getattr(leg, "from"))
        check_place(leg.to)
    assert "to the zeppelin (Brill, Tirisfal Glades)" in legs[0].text
    assert legs[1].text == "Take the zeppelin to Jaggedswine Farm, Durotar"
    assert legs[1].seconds == int(ns.Nav.route.stretches[1].legs[2].ride[7] + 0.999)
    # (the zeppelin's ends are its docks, on the two continents)
    assert getattr(legs[1], "from").level == 0 and legs[1].to.level == 1
    assert legs[3].text.endswith("Stop 2")
    assert j.secondsLeft == sum(leg.seconds for leg in legs)
    # Route() is the same answer, and AzerothGPS.API is the same table (one name changed from Shortest Path's)
    r = A.Route()
    assert [leg.mode for leg in items(r.legs)] == ["walk", "zeppelin", "walk", "walk"]
    assert same(lua, A.API, A) and A.API.Journey().secondsLeft == j.secondsLeft
    assert A.version >= 24


def test_a_hearthstone_is_a_teleport_leg_of_kind_hearth(route_env):
    lua, ns, A = route_env
    trip(lua, ns, RAZOR_HILL)
    r = ns.Nav.route
    # (as Teleports.lua's rows are, the hearthstone used from where the player stands)
    lua.globals().HS = lua.eval("{ 0, 1600, 240, 1, -600, -4180, 25, 'your Hearthstone', '', 'Razor Hill', 'your Hearthstone',"
                                " use = true, item = 6948 }")
    ns.Teleports = lua.eval("{ HEARTHSTONE_ITEMS = { 6948 }, HOME_SPELLS = { [8690] = true } }")
    r.stretches[1].legs = lua.eval("{ { ride = HS, from = 1 } }")
    leg = A.Journey().legs[1]
    assert (leg.mode, leg.kind, leg.seconds) == ("teleport", "hearth", 25)
    assert leg.text == "Use your Hearthstone (to Razor Hill)"


def test_no_route_and_a_route_still_worked_out(route_env):
    lua, ns, A = route_env
    N = ns.Nav
    assert multi(lua, A.Journey) == (None, "none")
    assert A.Active() is False
    state = A.JourneyState()
    assert state.busy is False and len(state.legs) == 0
    # stops set, nothing worked out yet: "loading", as Shortest Path says of its first plan
    N.SetStops(lua.table(lua.table(x=RAZOR_HILL[0], y=RAZOR_HILL[1], cont=1)))
    assert N.route is None
    assert multi(lua, A.Journey) == (None, "loading")
    assert A.Active() is True and A.JourneyState().settling is True
    # a route whose walk is still being searched: shown, and said to be settling
    N.Route(*UNDERCITY)
    assert A.Journey().settling is False
    N.route.pending = True
    j = A.Journey()
    assert j.settling is True and len(j.legs) == 3
    st = A.JourneyState()
    assert st.pending is True and st.settling is True and [x.mode for x in items(st.legs)] == ["walk", "zeppelin", "walk"]
    # cleared: nothing again
    N.Clear()
    assert multi(lua, A.Journey) == (None, "none")


def test_answers_are_copies_never_the_route_itself(route_env):
    lua, ns, A = route_env
    trip(lua, ns, RAZOR_HILL, VALLEY)
    N = ns.Nav
    r, stops = N.route, N.stops
    before = (len(r.stretches[1].legs), r.stretches[1].legs[1].x2, stops[2].x, stops[2].name, r.totalYards)
    j = A.Journey()
    assert not same(lua, A.Journey(), j) and not same(lua, A.Journey().goal, j.goal)
    # a caller changing everything it was given
    j.goal.worldX, j.goal.title = 0, "Mine"
    j.stops[1].worldX = 0
    getattr(j.legs[1], "from").worldX = 0
    j.legs[1].mode = "teleport"
    lua.eval("function(j) table.remove(j.legs, 1); j.legs[1].to = nil; j.stops[2] = nil end")(j)
    g = A.Guidance()
    g.waypoints[1].worldX = 0
    g.point.worldX = 0
    # the route, the stops and the next answers as they were
    assert same(lua, N.route, r) and same(lua, N.stops, stops)
    assert (len(r.stretches[1].legs), r.stretches[1].legs[1].x2, stops[2].x, stops[2].name, r.totalYards) == before
    k = A.Journey()
    assert k.goal.title == "Stop 2" and k.goal.worldX == VALLEY[0] and k.stops[1].worldX == RAZOR_HILL[0]
    assert [leg.mode for leg in items(k.legs)] == ["walk", "zeppelin", "walk", "walk"]
    assert A.Guidance().waypoints[1].worldX == r.pts[1]


def test_guidance_is_the_walk_ahead(route_env):
    lua, ns, A = route_env
    trip(lua, ns, RAZOR_HILL)
    g = A.Guidance()
    r = ns.Nav.route
    wp = items(g.waypoints)
    assert g.leg == 1 and g.index == 2 and len(wp) == min(len(r.pts) // 2, ns.RouteApi.GUIDANCE_POINTS)
    assert (wp[0].worldX, wp[0].worldY) == (r.pts[1], r.pts[2])
    assert (g.point.worldX, g.point.worldY) == (wp[1].worldX, wp[1].worldY)


def test_listeners_hear_of_replans_settling_and_clearing(route_env):
    lua, ns, A = route_env
    N, RA = ns.Nav, ns.RouteApi
    heard, changes = [], []
    keep = lua.eval("function(f) return function(...) f(...) end end")
    assert A.OnRouteChanged("Test", keep(lambda what, *status: heard.append(what))) is True  # (API 28: and the status)
    # (one that fails doesn't stop the others)
    A.OnRouteChanged("Broken", lua.eval("function() error('boom') end"))
    stop = A.Subscribe(keep(lambda c: changes.append(sorted(k for k, v in c.items() if v))))
    assert RA.Check() is None and heard == [] and changes == []  # (nothing yet: the baseline)
    # stops set, still being worked out
    N.SetStops(lua.table(lua.table(x=RAZOR_HILL[0], y=RAZOR_HILL[1], cont=1)))
    assert RA.Check() == "replanned"
    assert changes[-1] == ["active", "replan", "started", "stop"]
    # worked out: settled
    N.Route(*UNDERCITY)
    assert RA.Check() == "settled"
    assert "replan" in changes[-1]
    RA.Check()
    assert heard == ["replanned", "settled"]  # (nothing changed: nothing told)
    # worked out again, a new route for the same stops: a replan
    N.Invalidate(True)
    N.Route(*UNDERCITY)
    assert RA.Check() == "replanned" and changes[-1] == ["replan"]
    # cleared
    N.Clear()
    assert RA.Check() == "cleared" and heard[-1] == "cleared"
    assert changes[-1] == ["active", "ended"]
    # unsubscribed, removed: not told again
    stop()
    stop()
    A.OnRouteChanged("Test", None)
    trip(lua, ns, RAZOR_HILL)
    RA.Check()
    assert heard[-1] == "cleared" and changes[-1] == ["active", "ended"]


def test_the_stand_in_answers_only_without_shortest_path(route_env):
    lua, ns, A = route_env
    RA, G = ns.RouteApi, lua.globals()
    G.ShortestPathForever = None
    assert RA.SyncStandIn() is True and RA.StandingIn() is True
    api = G.ShortestPathForever.API
    assert api.provider == "AzerothGPS" and api.version == 2 and api.minor == 4
    trip(lua, ns, RAZOR_HILL)
    j = api.Journey()
    assert [leg.mode for leg in items(j.legs)] == ["walk", "zeppelin", "walk"] and j.goal.map == 1411
    assert api.Active() is True
    # the option off: taken down, and anything that kept the table hears "disabled"
    ns.settings = lua.eval("{ gps = { shareRouteSpf = false } }")
    assert RA.SyncStandIn() is False and G.ShortestPathForever is None
    assert multi(lua, api.Journey) == (None, "disabled") and api.Active() is False
    ns.settings.gps.shareRouteSpf = True
    assert RA.SyncStandIn() is True and same(lua, G.ShortestPathForever.API, api)


def test_a_real_shortest_path_is_never_replaced(route_env):
    lua, ns, A = route_env
    RA, G = ns.RouteApi, lua.globals()
    lua.execute("SPF_REAL = { API = { version = 2, minor = 11, Journey = function() return 'theirs' end } }")
    # its global already there (loaded before us, or made by another addon): left alone, whatever the option
    G.ShortestPathForever = G.SPF_REAL
    for on in (True, False, True):
        ns.settings = lua.eval("{ gps = { shareRouteSpf = %s } }" % ("true" if on else "false"))
        assert RA.SyncStandIn() is False and same(lua, G.ShortestPathForever, G.SPF_REAL)
    assert G.ShortestPathForever.API.Journey() == "theirs"
    # loaded, its global not made (yet): no stand-in
    G.ShortestPathForever = None
    lua.execute("C_AddOns = { IsAddOnLoaded = function(n) return n == 'ShortestPathForever' end }")
    assert RA.SyncStandIn() is False and G.ShortestPathForever is None
    # at our own load, with the game saying it will load after us: no stand-in either
    lua.execute("C_AddOns = { IsAddOnLoaded = function() return false end,"
                " GetAddOnInfo = function(n) return n, n, '', true, nil end }")
    assert RA.SyncStandIn(True) is False and G.ShortestPathForever is None
    # ... and when it's missing: up at once
    lua.execute("C_AddOns.GetAddOnInfo = function(n) return n, n, '', false, 'MISSING' end")
    assert RA.SyncStandIn(True) is True
    # loaded on demand later, into the table we put up (`ShortestPathForever = ShortestPathForever or {}`): its own
    # API replaces ours there, and the table is never taken down again
    root = G.ShortestPathForever
    root.API = G.SPF_REAL.API
    lua.execute("C_AddOns.IsAddOnLoaded = function(n) return n == 'ShortestPathForever' end")
    for on in (False, True):
        ns.settings = lua.eval("{ gps = { shareRouteSpf = %s } }" % ("true" if on else "false"))
        assert RA.SyncStandIn() is False and same(lua, G.ShortestPathForever, root) and same(lua, root.API, G.SPF_REAL.API)


def test_a_shortest_path_call_we_dont_answer_is_safe(route_env):
    lua, ns, A = route_env
    RA = ns.RouteApi
    api = RA.standIn
    # (calls a reader of the real one may make: plan, steer, estimate; and one added to it later)
    for name in ("NavigateRoute", "Navigate", "CurrentStop", "Cancel", "Ended", "Estimate", "EstimateDetail",
                 "EstimateWalks", "WalkPath", "NavVersion", "ObserveStops", "Pause", "Resume", "SkipLeg", "Stats",
                 "Leaderboard", "ResumeRestedXP", "RenameStop", "SetArrowShown", "SomethingAddedLater"):
        assert multi(lua, api[name], "Reader", 1, 0.5, 0.5) == (None, "none"), name
    assert api.someField is None  # (a field, not a call: nil)
    # a bad Subscribe doesn't error either: nothing subscribed, a stop that does nothing
    stop = multi(lua, api.Subscribe, None)
    assert stop[1] == "invalid"
    stop[0]()
    # and nothing it was asked changed the route
    trip(lua, ns, RAZOR_HILL)
    r = ns.Nav.route
    api.NavigateRoute("Reader", lua.eval("{ { map = 1411, x = 0.5, y = 0.5 } }"))
    api.Cancel("Reader")
    assert same(lua, ns.Nav.route, r) and len(ns.Nav.stops) == 1


def test_the_stand_in_at_start_up_and_its_option():
    # (the whole addon started as in the game: no Shortest Path, the stand-in up at login; the option on by default, in
    # the Routing page, and turning it off takes the stand-in down)
    pytest.importorskip("lupa.lua51")
    from azerothgps.gameharness import start
    lua, ns = start()
    G = lua.globals()
    assert ns.settings.gps.shareRouteSpf is True and ns.DEFAULTS.gps.shareRouteSpf is True
    api = G.ShortestPathForever.API
    assert api.provider == "AzerothGPS" and same(lua, api, ns.RouteApi.standIn)
    assert G.AzerothGPS.API.Journey is not None
    ns.Options.Show()
    control = next(c.control for c in ns.Options.settingControls.values() if c.key == "shareRouteSpf")
    assert c_page(ns, "shareRouteSpf") == "Routing"
    control.SetChecked(control, False)
    control._scripts.OnClick(control)
    assert ns.settings.gps.shareRouteSpf is False and G.ShortestPathForever is None
    control.SetChecked(control, True)
    control._scripts.OnClick(control)
    assert same(lua, G.ShortestPathForever.API, api)


def test_with_shortest_path_loaded_the_addon_leaves_its_global_alone():
    pytest.importorskip("lupa.lua51")
    from azerothgps.gameharness import start
    lua, ns = start(pre="""
      SPF_REAL = { API = { version = 2, minor = 11 } }
      ShortestPathForever = SPF_REAL
      C_AddOns.IsAddOnLoaded = function(n) return n == "ShortestPathForever" end
      IsAddOnLoaded = C_AddOns.IsAddOnLoaded
    """)
    G = lua.globals()
    assert same(lua, G.ShortestPathForever, G.SPF_REAL) and G.ShortestPathForever.API.provider is None
    assert ns.RouteApi.StandingIn() is False


def c_page(ns, key):
    return next(c.page for c in ns.Options.settingControls.values() if c.key == key)
