"""API 26 (1.4.4): the route leash, for a companion addon whose player strays off the route on purpose (mobs, herbs, a
quest's objectives) and wants a say in how easily that works the route out again (Kooki3z approved 2026-11-29).

OffRoute() reads how far off the route the player is (read only); SetOffRouteTolerance raises or lowers the yards off
before an automatic recalculation (per owner, bounded, scaled per stretch as ever); SetRoadTolerance sets the Road
tolerance for the session (the option's bounds, never saved); SetRerouteHold asks an owner before the whole trip is
worked out again off the route: a hold expires, an error is an allow, and stops set by the player or an addon are
always routed at once. 1.4.3's way back on ahead (Rejoin) goes on as before, the hold never asked for it."""

import pytest

from test_addon_lua import env, load, nav_env  # noqa: F401 (fixtures)

pytest.importorskip("lupa")

UNDERCITY = (1600.0, 240.0, 0)
RAZOR_HILL = (-440.0, -4700.0, 1)
BRILL = (2260.0, 290.0, 0)


@pytest.fixture
def leash_env(nav_env):
    lua, ns = nav_env
    lua.execute("AGPS_NOW = 0; GetTime = function() return AGPS_NOW end; AGPS_COMBAT = false; "
                "InCombatLockdown = function() return AGPS_COMBAT end")
    ns.DEFAULTS = lua.eval("{ gps = { roadTolerance = 3 } }")
    ns.settings = lua.eval("{ gps = { roadTolerance = 3 } }")
    load(lua, ns, "Api.lua", "RouteApi.lua")
    ns.RouteApi.Reset()
    return lua, ns, lua.globals().AzerothGPS


def at(lua, t):
    lua.execute(f"AGPS_NOW = {t}")


def now(lua):
    return float(lua.eval("AGPS_NOW"))


def multi(lua, f, *args):
    """Every value a Lua function returns, a leading nil too (lupa keeps only the first)."""
    t = lua.eval("""function(f, ...)
      local function pack(...) return { n = select('#', ...), ... } end
      return pack(f(...))
    end""")(f, *args)
    return tuple(t[i] for i in range(1, t.n + 1))


def same(lua, a, b):
    return lua.eval("rawequal")(a, b) is True


def trip(lua, ns, *places, start=UNDERCITY):
    ns.Nav.SetStops(lua.table(*[lua.table(x=x, y=y, cont=c, name=f"Stop {i}") for i, (x, y, c) in enumerate(places, 1)]))
    ns.Nav.Route(*start)
    assert ns.Nav.route and ns.Nav.route.fullFirst
    return ns.Nav.route


def walk_points(r):
    p = r.fullFirst.pts
    return [(p[2 * i - 1], p[2 * i]) for i in range(1, len(p) // 2 + 1)]


def beside(r, yd, frac=0.5):
    """A spot `yd` yards to the left of the first walk's longest road piece, `frac` of the way along it (on a road: off
    the walk to the first road, more than JOIN_REPICK_YD re-picks where it joins, whatever the tolerance)."""
    pts = walk_points(r)
    kinds = r.fullFirst.kinds
    best = max((i for i in range(len(pts) - 1) if kinds[i + 1] == ns_road(r)),
               key=lambda i: (pts[i + 1][0] - pts[i][0]) ** 2 + (pts[i + 1][1] - pts[i][1]) ** 2)
    (ax, ay), (bx, by) = pts[best], pts[best + 1]
    L = ((bx - ax) ** 2 + (by - ay) ** 2) ** 0.5
    x, y = ax + (bx - ax) * frac, ay + (by - ay) * frac
    return x - (by - ay) / L * yd, y + (bx - ax) / L * yd, L


def ns_road(r):
    return 0  # (Router.KIND_ROAD)


def far_off(r, yd=120):
    x, y, _ = beside(r, yd)
    return x, y


def test_version_and_the_calls(leash_env):
    lua, ns, A = leash_env
    assert A.version >= 26
    for name in ("OffRoute", "LeashLimits", "OffRouteTolerance", "SetOffRouteTolerance", "RoadTolerance",
                 "SetRoadTolerance", "SetRerouteHold", "RerouteHold", "ReleaseLeash"):
        assert A[name] is not None, name
    lim = A.LeashLimits()
    assert (lim.defaultYards, lim.minYards, lim.maxYards) == (30, 10, 150)
    assert (lim.holdDefaultSeconds, lim.holdMaxSeconds, lim.holdTotalSeconds) == (10, 60, 180)
    assert (lim.roadMin, lim.roadMax, lim.roadDefault) == (-10, 10, 3)


def test_off_route_reads_the_player_against_the_walk_without_changing_it(leash_env):
    lua, ns, A = leash_env
    N = ns.Nav
    assert multi(lua, A.OffRoute) == (None, "none")
    r = trip(lua, ns, BRILL)
    o = A.OffRoute()
    assert o.yards < 1 and o.offRoute is False and o.tolerance == 30 and o.level == 0
    assert o.held is False and o.along < 1 and abs(o.yardsLeft - o.length) < 1
    x, y, _ = beside(r, 20)
    before = (r.followIdx, r.consumed, len(r.pts), r.length)
    N.playerX, N.playerY = x, y
    o = A.OffRoute()
    assert abs(o.yards - 20) < 0.5 and o.offRoute is False
    assert 0 < o.along < o.length and abs(o.yardsLeft - (o.length - o.along)) < 1e-6
    assert abs(((o.x - x) ** 2 + (o.y - y) ** 2) ** 0.5 - 20) < 0.5
    assert (r.followIdx, r.consumed, len(r.pts), r.length) == before  # (read only: nothing trimmed)
    N.playerX, N.playerY = far_off(r, 45)
    o = A.OffRoute()
    assert abs(o.yards - 45) < 0.5 and o.offRoute is True
    # (a flight or ride under way: no walk to be off)
    r.fullFirst = None
    assert multi(lua, A.OffRoute) == (None, "riding")


def test_off_route_tolerance_bounds_owners_and_release(leash_env):
    lua, ns, A = leash_env
    N = ns.Nav
    assert multi(lua, A.OffRouteTolerance, "Leash") == (30, None)
    assert A.SetOffRouteTolerance("Leash", 500) == 150
    assert multi(lua, A.OffRouteTolerance, "Leash") == (150, 150)
    assert A.SetOffRouteTolerance("Leash", 1) == 10
    assert A.SetOffRouteTolerance("Leash", 60) == 60
    assert multi(lua, A.SetOffRouteTolerance, "Leash", "far") == (None, "invalid")
    assert multi(lua, A.SetOffRouteTolerance, None, 50) == (None, "invalid")
    assert A.OffRouteTolerance()[0] == 60  # (unchanged by the bad calls)
    # (several owners: the most lenient)
    A.SetOffRouteTolerance("Other", 40)
    assert A.OffRouteTolerance()[0] == 60
    A.SetOffRouteTolerance("Other", 90)
    assert A.OffRouteTolerance()[0] == 90
    assert A.SetOffRouteTolerance("Other", None) == 60
    # (still scaled per stretch: a finer grid's stretch takes its share)
    r = trip(lua, ns, BRILL)
    ns.Turns = lua.eval("{ ScaleOnPart = function() return 0.25 end }")
    assert N.OffRouteYd(r, 1, 0) == 15
    ns.Turns = None
    assert A.OffRoute().tolerance == 60
    assert A.ReleaseLeash("Leash") is True
    assert A.OffRouteTolerance()[0] == 30 and N.OffRouteYd(r, 1, 0) == 30


def test_a_raised_tolerance_keeps_following_the_route_a_stray_would_have_left(leash_env):
    lua, ns, A = leash_env
    N = ns.Nav
    r = trip(lua, ns, BRILL)
    x, y = far_off(r, 50)
    N.REJOIN_FIRST = False
    N.OFF_GRACE_SECONDS = 0  # (worked out again at once just past the edge: 1.4.17's grace is its own test)
    at(lua, 5)  # (past REROUTE_SECONDS, within FOLLOW_MAX_AGE: followed while on it)
    A.SetOffRouteTolerance("Leash", 80)
    assert same(lua, N.Route(x, y, 0), r)  # (followed, 50 yd off)
    assert r.consumed > 0
    assert A.OffRoute().offRoute is False
    # (at the default 30, the same spot works the route out again)
    A.ReleaseLeash("Leash")
    at(lua, 10)
    x, y, _ = beside(r, 50, 0.9)  # (on a little: moved past REROUTE_MOVED_YD)
    assert not same(lua, N.Route(x, y, 0), r)
    N.OFF_GRACE_SECONDS = 2.5


def test_road_tolerance_read_and_set_for_the_session_in_the_options_bounds(leash_env):
    lua, ns, A = leash_env
    N, R = ns.Nav, ns.Router
    assert multi(lua, A.RoadTolerance) == (3, 3)
    trip(lua, ns, BRILL)
    assert A.SetRoadTolerance("Leash", 50) == 10
    assert N.route is None  # (routes worked out again, as when the option changes)
    assert multi(lua, A.RoadTolerance) == (10, 3)
    assert ns.settings.gps.roadTolerance == 3  # (the player's option: never written)
    assert R.RoadFactor(1.25) == 1  # (+10: no road kept over open ground)
    assert A.SetRoadTolerance("Leash", -50) == -10
    assert A.SetRoadTolerance("Leash", 2.6) == 3
    assert multi(lua, A.SetRoadTolerance, "Leash", "roads") == (None, "invalid")
    assert multi(lua, A.SetRoadTolerance, None, 1) == (None, "invalid")
    # (two owners: the latest set; one letting go, the other's)
    A.SetRoadTolerance("Other", -4)
    assert A.RoadTolerance()[0] == -4
    A.SetRoadTolerance("Leash", 7)
    assert A.RoadTolerance()[0] == 7
    assert A.SetRoadTolerance("Leash", None) == -4
    A.ReleaseLeash("Other")
    assert multi(lua, A.RoadTolerance) == (3, 3)
    assert R.roadToleranceOverride is None
    # (the player's own change still counts once nobody holds one)
    ns.settings.gps.roadTolerance = -2
    assert multi(lua, A.RoadTolerance) == (-2, -2)


def test_a_hold_defers_the_whole_trips_recalculation_then_expires(leash_env):
    lua, ns, A = leash_env
    N = ns.Nav
    r = trip(lua, ns, BRILL)
    lua.execute("AGPS_ASKED = {}; AGPS_HOLD = function(info) AGPS_ASKED[#AGPS_ASKED + 1] = info "
                "return 'hold', 'herbs', 5 end")
    assert A.SetRerouteHold("Leash", lua.globals().AGPS_HOLD) is True
    x, y = far_off(r)
    at(lua, 25)
    assert same(lua, N.Route(x, y, 0), r)  # (held: the route as it was)
    asked = lua.globals().AGPS_ASKED
    assert len(asked) == 1
    info = asked[1]
    assert info.reason == "offroute" and info.tolerance == 30 and info.combat is False
    assert info.yards > 50 and abs(info.yards - N.OffRouteAt(r, x, y).yards) < 1e-6
    assert info.level == 0 and info.stops == 1 and info.stop.name == "Stop 1" and info.heldSeconds == 0
    h = A.RerouteHold()
    assert h.owner == "Leash" and h.reason == "herbs" and h.secondsLeft == 5
    N.playerX, N.playerY = x, y
    o = A.OffRoute()
    assert o.offRoute is True and o.held == "herbs" and o.holdOwner == "Leash"
    # (still held: not asked again)
    at(lua, 28)
    assert same(lua, N.Route(x, y, 0), r)
    assert len(asked) == 1
    # (run out: asked again; let go, worked out again from where the player is)
    at(lua, 31)
    A.SetRerouteHold("Leash", lua.eval("function(info) AGPS_ASKED[#AGPS_ASKED + 1] = info return nil end"))
    nr = N.Route(x, y, 0)
    assert len(asked) == 2 and asked[2].heldSeconds == 6
    assert nr is not None and not same(lua, nr, r)
    assert A.RerouteHold() is None


def test_each_hold_and_a_strays_holds_in_all_are_capped(leash_env):
    lua, ns, A = leash_env
    N = ns.Nav
    r = trip(lua, ns, BRILL)
    lua.execute("AGPS_N = 0")
    A.SetRerouteHold("Leash", lua.eval("function() AGPS_N = AGPS_N + 1 return 'hold', 'mobs', 9999 end"))
    x, y = far_off(r)
    t0 = 25
    at(lua, t0)
    assert same(lua, N.Route(x, y, 0), r)
    assert A.RerouteHold().secondsLeft == 60  # (at most HOLD_MAX_SECONDS a hold)
    for t in (55, 85, 115, 145, 175, 179):
        at(lua, t0 + t - 25)
        assert same(lua, N.Route(x, y, 0), r), t
    assert int(lua.globals().AGPS_N) == 3  # (asked as each ran out: at 0, 60 and 120 s)
    assert A.RerouteHold().secondsLeft <= 30
    at(lua, t0 + 181)  # (HOLD_TOTAL_SECONDS in all: worked out again whatever's said)
    nr = N.Route(x, y, 0)
    assert not same(lua, nr, r)
    assert int(lua.globals().AGPS_N) == 3 and N.stats.leashSpent == 1


def test_a_bad_number_of_seconds_is_the_default(leash_env):
    lua, ns, A = leash_env
    N = ns.Nav
    r = trip(lua, ns, BRILL)
    A.SetRerouteHold("Leash", lua.eval("function() return 'hold', 'x', 'soon' end"))
    at(lua, 25)
    assert same(lua, N.Route(*far_off(r), 0), r)
    assert A.RerouteHold().secondsLeft == N.HOLD_DEFAULT_SECONDS == 10
    A.SetRerouteHold("Leash", lua.eval("function() return 'hold', 'x', 0 end"))
    at(lua, 40)
    assert same(lua, N.Route(*far_off(r), 0), r)
    assert A.RerouteHold().secondsLeft == 1  # (at least a second)


def test_an_error_in_the_hook_is_an_allow_and_routing_goes_on(leash_env):
    lua, ns, A = leash_env
    N = ns.Nav
    r = trip(lua, ns, BRILL)
    lua.execute("AGPS_N = 0")
    A.SetRerouteHold("Broken", lua.eval("function() AGPS_N = AGPS_N + 1 error('oops') end"))
    at(lua, 25)
    nr = N.Route(*far_off(r), 0)
    assert int(lua.globals().AGPS_N) == 1
    assert nr is not None and not same(lua, nr, r) and nr.fullFirst
    assert A.RerouteHold() is None
    # (anything but "hold" or true allows too)
    for verdict in ("'allow'", "false", "42"):
        r = trip(lua, ns, BRILL)
        A.SetRerouteHold("Broken", lua.eval(f"function() return {verdict}, 'x', 30 end"))
        at(lua, now(lua) + 25)
        assert not same(lua, N.Route(*far_off(r), 0), r), verdict
    assert multi(lua, A.SetRerouteHold, "Broken", "sometimes") == (False, "invalid")
    assert multi(lua, A.SetRerouteHold, None, lua.eval("function() end")) == (False, "invalid")


def test_combat_policy_holds_only_in_combat(leash_env):
    lua, ns, A = leash_env
    N = ns.Nav
    r = trip(lua, ns, BRILL)
    assert A.SetRerouteHold("Leash", "combat") is True
    x, y = far_off(r)
    lua.execute("AGPS_COMBAT = true")
    at(lua, 25)
    assert same(lua, N.Route(x, y, 0), r)
    assert A.RerouteHold().reason == "combat"
    # (out of combat once the hold runs out: worked out again)
    lua.execute("AGPS_COMBAT = false")
    at(lua, 36)
    assert not same(lua, N.Route(x, y, 0), r)


def test_a_stop_set_by_the_player_or_an_addon_is_always_routed_at_once(leash_env):
    lua, ns, A = leash_env
    N = ns.Nav
    r = trip(lua, ns, BRILL)
    lua.execute("AGPS_N = 0")
    A.SetRerouteHold("Leash", lua.eval("function() AGPS_N = AGPS_N + 1 return 'hold', 'always', 60 end"))
    x, y = far_off(r)
    at(lua, 25)
    assert same(lua, N.Route(x, y, 0), r)
    assert int(lua.globals().AGPS_N) == 1
    # a new stop (the map's, a /way, API.RouteTo): routed from where the player is, the hook not asked
    assert A.RouteTo(1, RAZOR_HILL[0], RAZOR_HILL[1], None, "Razor Hill")[0] is True
    at(lua, 26)
    nr = N.Route(x, y, 0)
    assert nr is not None and not same(lua, nr, r) and nr.fullFirst
    assert int(lua.globals().AGPS_N) == 1
    assert A.RerouteHold() is None
    # (and the player's own: SetStops, as the map's click does)
    N.SetStops(lua.table(lua.table(x=BRILL[0], y=BRILL[1], cont=0, name="Brill")))
    nr2 = N.Route(x, y, 0)
    assert nr2 is not None and not same(lua, nr2, nr) and int(lua.globals().AGPS_N) == 1


def test_a_route_dropped_is_routed_as_ever_and_the_hook_never_asked_on_the_route(leash_env):
    lua, ns, A = leash_env
    N = ns.Nav
    r = trip(lua, ns, BRILL)
    lua.execute("AGPS_N = 0")
    A.SetRerouteHold("Leash", lua.eval("function() AGPS_N = AGPS_N + 1 return 'hold', 'mobs', 60 end"))
    x, y = far_off(r)
    at(lua, 25)
    assert same(lua, N.Route(x, y, 0), r) and int(lua.globals().AGPS_N) == 1
    # (a search done asks for the route again: still held)
    N.Invalidate(True)
    at(lua, 30)
    assert same(lua, N.Route(x, y, 0), r) and same(lua, N.route, r)
    # (the options changed, the flights known...: dropped afresh, routed again at once)
    N.OptionsChanged()
    at(lua, 35)
    nr = N.Route(x, y, 0)
    assert nr is not None and not same(lua, nr, r) and int(lua.globals().AGPS_N) == 1
    assert A.RerouteHold() is None
    # (on the route, its periodic refresh: never asked)
    for t in (60, 90):
        at(lua, t)
        N.Route(nr.fullFirst.pts[1], nr.fullFirst.pts[2], 0)
    assert int(lua.globals().AGPS_N) == 1


def test_letting_go_of_a_hold_ends_it(leash_env):
    lua, ns, A = leash_env
    N = ns.Nav
    r = trip(lua, ns, BRILL)
    A.SetRerouteHold("Leash", lua.eval("function() return true, 'quest', 60 end"))
    x, y = far_off(r)
    at(lua, 25)
    assert same(lua, N.Route(x, y, 0), r)
    assert A.RerouteHold().reason == "quest"
    assert A.ReleaseLeash("Leash") is True
    assert A.RerouteHold() is None
    at(lua, 28)
    assert not same(lua, N.Route(x, y, 0), r)


# As the game runs it (frames, the background's slices: test_rejoin_143's Trip): 1.4.3's way back on ahead still taken
# for a small stray with a hold registered, the hold never asked for it; a raised tolerance follows the same stray with
# nothing worked out; and a big stray held keeps the trip (no whole-trip recalculation) till the hold is let go.
def _rejoin_trip():
    from test_rejoin_143 import DUROTAR, Trip
    return Trip(DUROTAR)


def later_of(r):
    from test_rejoin_143 import later_of as lo
    return lo(r)


def _hook(trip, verdict="nil"):
    trip.lua.execute(f"AGPS_HOLD_ASKS = 0; AGPS_HOOK = function() AGPS_HOLD_ASKS = AGPS_HOLD_ASKS + 1 return {verdict} end")
    # (and every whole trip's recalculation queued off the route: Nav.Route's Replan, a "route:" job first in the queue;
    # the refresh while on it, every FOLLOW_MAX_AGE, isn't first)
    trip.lua.execute("""
      AGPS_REPLANS = 0
      local R = AGPS_NS.Router
      local bg = R.Background
      R.Background = function(key, fn, done, first, ...)
        if first and tostring(key):find("^route:") then AGPS_REPLANS = AGPS_REPLANS + 1 end
        return bg(key, fn, done, first, ...)
      end
    """)
    return trip.lua.globals().AGPS_HOOK


def test_a_small_stray_still_rejoins_ahead_and_the_hold_is_not_asked():
    pytest.importorskip("lupa.lua51")
    trip = _rejoin_trip()
    N, A = trip.ns.Nav, trip.ns.API
    try:
        assert A.SetRerouteHold("Leash", _hook(trip, "'hold', 'mobs', 60")) is True
        trip.walk_to(60)
        res = trip.stray(trip.detour(60, 80, 45, 1))
        print({k: v for k, v in res.items() if k != "rejoins"})
        assert res["asked"] is not None, "never off the route"
        assert res["full"] == 0 and res["rejoined"] + res["legs"] > 0
        assert res["blank"] == 0
        assert int(trip.lua.globals().AGPS_HOLD_ASKS) == 0
        assert int(N.stats.heldReplans or 0) == 0
    finally:
        trip.stop()


def test_a_raised_tolerance_follows_a_small_stray_with_nothing_worked_out():
    pytest.importorskip("lupa.lua51")
    trip = _rejoin_trip()
    A = trip.ns.API
    try:
        A.SetOffRouteTolerance("Leash", 60)
        trip.walk_to(60)
        res = trip.stray(trip.detour(60, 80, 45, 1))
        print({k: v for k, v in res.items() if k != "rejoins"})
        assert res["asked"] is None and res["rejoined"] + res["legs"] + res["full"] == 0
        assert res["blank"] == 0
        assert int(trip.ns.Nav.stats.heldReplans or 0) == 0 if trip.ns.Nav.stats else True
    finally:
        trip.stop()


def test_a_big_stray_held_keeps_the_trip_until_the_hold_is_let_go():
    pytest.importorskip("lupa.lua51")
    trip = _rejoin_trip()
    N, A = trip.ns.Nav, trip.ns.API
    try:
        A.SetRerouteHold("Leash", _hook(trip, "'hold', 'herbs', 60"))
        trip.walk_to(60)
        _, legs, _ = later_of(N.route)
        x, y, dx, dy, _ = trip.at(60)
        pts = [(x - dy * k * 7 / 30, y + dx * k * 7 / 30, False) for k in range(1, int(300 / (7 / 30)))]  # (300 yd out)
        res = trip.stray(pts, linger_s=10)
        print({k: v for k, v in res.items() if k != "rejoins"}, dict(N.stats or {}))
        g = trip.lua.globals()
        assert int(g.AGPS_HOLD_ASKS) >= 1
        # (no whole trip worked out again while held: the ways back on, Rejoin, as ever)
        assert res["full"] == 0 and int(g.AGPS_REPLANS) == 0
        assert int(N.stats.heldReplans or 0) >= 1
        assert res["blank"] == 0
        _, l2, _ = later_of(N.route)
        assert len(l2) == len(legs) and all(same(trip.lua, a, b) for a, b in zip(l2, legs))  # (the trip kept)
        assert A.RerouteHold().reason == "herbs"
        # let go: the whole trip worked out again from where the player went
        A.ReleaseLeash("Leash")
        for _ in range(int(20 * 30)):
            trip.frame()
            if int(g.AGPS_REPLANS) > 0 and not trip.ns.Router.HasWork():
                break
        assert int(g.AGPS_REPLANS) > 0
    finally:
        trip.stop()
