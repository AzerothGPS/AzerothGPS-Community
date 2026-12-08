"""API 28 (1.4.10): the route API grown for a quest companion's developer (approved by Kooki3z), RouteApi.lua and Api.lua.

- RouteStatus(): the route in numbers (active, stops left, the stops it was set with, yards, the owner...).
- RouteToStops(stops, { owner = ... }): the route's owner kept; true, the stop count, the yards (nil until worked out) and
  the status; rate limited per owner, and the same stops set again never work the route out again.
- ClearRoute(owner, force): only the owner's own route; with force the player is asked first, never cleared silently.
- ShowOnlyQuests(owner, ids) / ReleaseFilter(owner): the map's quest icons and areas, union of the owners' lists, the
  player's own settings untouched and still winning.
- OnRouteChanged(owner, fn): fn(what, status) once a change, within a frame (RA.Poke), every listener in a pcall.
- Shortest Path Forever's stand-in unchanged.

The whole addon runs (gameharness), the quest log a stub around Brill (test_route_stops_api.py's fixtures).
"""

import pytest

from test_route_stops_api import BRILL, game, multi, quests, stop, stops  # noqa: F401 (fixtures)

TIRISFAL = 1420


@pytest.fixture
def api(game, quests):
    lua, ns = game
    RA = ns.RouteApi
    RA.Reset()
    lua.execute("AGPS_T = AGPS_T + 1000")  # (a fresh frame; the quest marks' cache old)
    lua.execute("AGPS_AFTER = {} AGPS_OLD_AFTER = C_Timer.After C_Timer.After = function(_, f) AGPS_AFTER[#AGPS_AFTER + 1] = f end")
    ns.Layers.questFilters = lua.eval("{}")
    yield lua, ns, lua.globals().AzerothGPS, quests
    lua.execute("C_Timer.After = AGPS_OLD_AFTER")
    ns.Layers.questFilters = lua.eval("{}")
    RA.Reset()


def run_timers(lua):
    """The C_Timer.After(0) callbacks due (the next frame's), run; how many ran."""
    return lua.execute("""
      local due = AGPS_AFTER
      AGPS_AFTER = {}
      AGPS_T = AGPS_T + 0.02
      for _, f in ipairs(due) do f() end
      return #due
    """)


def route_here(ns):
    ns.Nav.Route(BRILL[0], BRILL[1], 0)


def two(lua):
    return stops(lua, stop(lua, 120, name="Mill"), stop(lua, 260, 40, name="Farm"))


def test_version_and_the_new_calls(api):
    lua, ns, A, quests = api
    quests()
    assert A.version == 28
    for name in ("RouteStatus", "ClearRoute", "ShowOnlyQuests", "ReleaseFilter", "QuestFilter", "OnRouteChanged"):
        assert A[name] is not None and A.API[name] is not None, name
    st = A.RouteStatus()  # (no route: still a table)
    assert st.active is False and st.stops == 0 and st.stopsSet == 0 and st.yards is None and st.owner is None
    assert A.QuestFilter() is None


def test_route_to_stops_gives_its_yards_owner_and_status(api):
    lua, ns, A, quests = api
    N = ns.Nav
    quests()
    ok, n, yards, st = multi(lua, A.RouteToStops, two(lua), lua.table_from({"owner": "Tiras"}))
    assert (ok, n) == (True, 2)
    # (worked out a moment later, not yet: yards unknown, pending; the status says whose it is)
    assert yards is None and st.pending is True and st.owner == "Tiras" and st.stops == 2 and st.stopsSet == 2
    route_here(ns)
    st = A.RouteStatus()
    assert st.active is True and st.pending is False and st.owner == "Tiras"
    assert st.yards == int(N.route.totalYards + 0.5) and st.yards > 300
    assert st.complete is True and st.seconds > 0 and st.rideSeconds == 0
    # (asked again with the same stops: the route already, so the yards are known at once and nothing worked out again)
    r, ver = N.route, N.Version()
    ok, n, yards, st = multi(lua, A.RouteToStops, two(lua), lua.table_from({"owner": "Tiras"}))
    assert (ok, n, yards) == (True, 2, A.RouteStatus().yards)
    assert lua.eval("rawequal")(N.route, r) and N.Version() == ver
    # a stop gone (reached or removed): one left, set with two; still the owner's
    N.RemoveStop(1)
    st = A.RouteStatus()
    assert st.stops == 1 and st.stopsSet == 2 and st.owner == "Tiras"
    # (no owner given: none, as before API 28)
    assert multi(lua, A.RouteToStops, two(lua))[:2] == (True, 2)
    assert A.RouteStatus().owner is None


def test_owner_rules(api):
    lua, ns, A, quests = api
    N, t = ns.Nav, lua.table_from
    quests()
    long = "x" * 65
    for bad in ("", "   ", 5, long):
        assert multi(lua, A.RouteToStops, two(lua), t({"owner": bad})) == (False, "bad_owner"), bad
        assert multi(lua, A.ClearRoute, bad) == (None, "bad_owner"), bad
        assert multi(lua, A.ShowOnlyQuests, bad, t([1])) == (None, "bad_owner"), bad
        assert multi(lua, A.ReleaseFilter, bad) == (None, "bad_owner"), bad
        assert multi(lua, A.QuestStopsFor, 1, bad) == (False, "bad_owner"), bad
    assert multi(lua, A.ClearRoute) == (None, "bad_owner")
    assert A.OnRouteChanged("", lua.eval("function() end")) is False
    assert multi(lua, A.ClearRoute, "Tiras") == (None, "no_route")
    # the owner's own route: cleared
    assert multi(lua, A.RouteToStops, two(lua), t({"owner": "Tiras"}))[0] is True
    assert multi(lua, A.ClearRoute, "Other") == (None, "not_owner") and len(N.stops) == 2
    assert A.ClearRoute("Tiras") is True and len(N.stops) == 0
    # a stop the player added: not the addon's route any more
    assert multi(lua, A.RouteToStops, two(lua), t({"owner": "Tiras"}))[0] is True
    N.AddStop(t({"x": BRILL[0] - 80, "y": BRILL[1], "cont": 0, "name": "Mine"}))
    assert A.RouteStatus().owner is None
    assert multi(lua, A.ClearRoute, "Tiras") == (None, "not_owner") and len(N.stops) == 3
    # the player's own route: never the addon's
    N.Clear()
    N.SetStops(t([t({"x": BRILL[0] + 90, "y": BRILL[1], "cont": 0, "name": "Mine"})]))
    assert multi(lua, A.ClearRoute, "Tiras") == (None, "not_owner") and len(N.stops) == 1
    # the owner survives a /reload: kept with the saved stops
    assert multi(lua, A.RouteToStops, two(lua), t({"owner": "Tiras"}))[0] is True
    N.Restore()
    assert len(N.stops) == 2 and A.RouteStatus().owner == "Tiras"


def test_force_clear_asks_the_player_first(api):
    lua, ns, A, quests = api
    N, G, t = ns.Nav, ns.GPS, lua.table_from
    quests()
    N.SetStops(t([t({"x": BRILL[0] + 90, "y": BRILL[1], "cont": 0, "name": "Mine"})]))
    assert multi(lua, A.ClearRoute, "Tiras", "yes") == (None, "bad_options")
    assert multi(lua, A.ClearRoute, "|cffff0000Tiras|r", True) == (None, "asking")
    box = G.askBox
    assert box._shown and str(box.text._text) == "Tiras wants to clear your route. Clear it?"
    assert len(N.stops) == 1  # (nothing cleared until the player says so)
    assert multi(lua, A.ClearRoute, "Other", True) == (None, "prompt_pending")
    box.no._scripts.OnClick(box.no)  # (Keep)
    box._shown = False
    assert len(N.stops) == 1
    assert multi(lua, A.ClearRoute, "Tiras", True) == (None, "asking")
    G.askBox.yes._scripts.OnClick(G.askBox.yes)  # (Clear Route)
    G.askBox._shown = False
    assert len(N.stops) == 0
    # asked, then another route set before the answer: that one is never cleared by the old question
    N.SetStops(t([t({"x": BRILL[0] + 90, "y": BRILL[1], "cont": 0, "name": "Mine"})]))
    assert multi(lua, A.ClearRoute, "Tiras", True) == (None, "asking")
    yes = G.askBox.yes
    G.askBox._shown = False
    N.SetStops(t([t({"x": BRILL[0] - 300, "y": BRILL[1], "cont": 0, "name": "Elsewhere"})]))
    yes._scripts.OnClick(yes)
    G.askBox._shown = False
    assert len(N.stops) == 1 and str(N.stops[1].name) == "Elsewhere"


def _marked(lua, ns):
    """The questIDs of the quest icons the map would draw around Brill."""
    marks = ns.Layers.Marks(0, BRILL[0], BRILL[1], 3000, lua.table_from([TIRISFAL]), None, True)
    return sorted(m[10] for m in marks.values() if m[10] is not None)


def test_the_quest_filter_with_two_owners(api):
    lua, ns, A, quests = api
    Lay, st, t = ns.Layers, ns.settings.gps, lua.table_from
    quests({"id": 701, "title": "Wolves", "dx": 60}, {"id": 702, "title": "Boars", "dx": 120},
           {"id": 703, "title": "Spiders", "dx": 180})
    was_quests = st.layerQuests
    st.layerQuests = True
    before = {k: v for k, v in st.items() if not lua.eval("type")(v) == "table"}
    try:
        assert _marked(lua, ns) == [701, 702, 703]
        v = Lay.version
        assert multi(lua, A.ShowOnlyQuests, "Tiras", t([701, 701])) == (True, 1)
        assert Lay.version > v  # (drawn again)
        assert _marked(lua, ns) == [701] and Lay.QuestShown(701) is True and Lay.QuestShown(702) is False
        # a second owner: a quest shows when any owner's list has it
        assert multi(lua, A.ShowOnlyQuests, "Other", 702) == (True, 1)
        assert _marked(lua, ns) == [701, 702]
        f = A.QuestFilter()
        assert list(f.quests.values()) == [701, 702] and list(f.owners.values()) == ["Other", "Tiras"]
        # one released: the other's still on
        assert multi(lua, A.ReleaseFilter, "Tiras") == (True, True)
        assert _marked(lua, ns) == [702]
        assert multi(lua, A.ReleaseFilter, "Tiras") == (True, False)
        # the player's own settings win: quest icons off stay off, whatever the filter
        st.layerQuests = False
        assert _marked(lua, ns) == []
        st.layerQuests = True
        # an empty list: no quests
        assert multi(lua, A.ShowOnlyQuests, "Other", t([])) == (True, 0)
        assert _marked(lua, ns) == []
        assert multi(lua, A.ReleaseFilter, "Other") == (True, True)
        assert _marked(lua, ns) == [701, 702, 703] and A.QuestFilter() is None
        # never the player's settings: nothing added or changed
        assert {k: v for k, v in st.items() if not lua.eval("type")(v) == "table"} == before
        # bad lists
        assert multi(lua, A.ShowOnlyQuests, "Tiras", "701") == (None, "bad_quests")
        assert multi(lua, A.ShowOnlyQuests, "Tiras", t({"a": 1})) == (None, "bad_quests")
        assert multi(lua, A.ShowOnlyQuests, "Tiras", t([701, 1.5])) == (None, "bad_quest", 2)
        assert multi(lua, A.ShowOnlyQuests, "Tiras", t(list(range(1, 202)))) == (None, "too_many_quests")
        assert A.QuestFilter() is None
        # the most owners at once
        for i in range(ns.API.QUEST_FILTER_OWNERS_MAX):
            assert A.ShowOnlyQuests(f"Owner{i}", 701)[0] is True
        assert multi(lua, A.ShowOnlyQuests, "OneTooMany", 701) == (None, "too_many_owners")
        for i in range(ns.API.QUEST_FILTER_OWNERS_MAX):
            A.ReleaseFilter(f"Owner{i}")
        assert A.QuestFilter() is None
    finally:
        st.layerQuests = was_quests


def test_a_filtered_quests_area_isnt_drawn_and_its_route_counts_as_ever(api):
    lua, ns, A, quests = api
    Lay = ns.Layers
    quests({"id": 711, "title": "Wolves", "dx": 60})
    A.ShowOnlyQuests("Tiras", 999)
    # (the drawing's own check, as Lay.EachArea makes it for the map; QuestsAt, what routing counts, isn't filtered)
    assert Lay.QuestShown(711) is False and Lay.QuestAreaHidden(711) is False
    A.ReleaseFilter("Tiras")
    assert Lay.QuestShown(711) is True


def test_on_route_changed_fires_once_per_change_with_the_status(api):
    lua, ns, A, quests = api
    RA, N, t = ns.RouteApi, ns.Nav, lua.table_from
    quests()
    heard = []
    keep = lua.eval("function(f) return function(...) f(...) end end")
    assert A.OnRouteChanged("Broken", lua.eval("function() error('boom') end")) is True
    assert A.OnRouteChanged("Tiras", keep(lambda what, st: heard.append((what, st.owner, st.stops, st.yards)))) is True
    run_timers(lua)
    heard.clear()
    # one route set: several changes of the stops inside (set, put in the fastest order), one call, the next frame
    assert multi(lua, A.RouteToStops, two(lua), t({"owner": "Tiras"}))[0] is True
    assert run_timers(lua) == 1
    assert heard == [("replanned", "Tiras", 2, None)]
    assert run_timers(lua) == 0 and heard == [("replanned", "Tiras", 2, None)]
    # worked out: "settled", with its yards
    route_here(ns)
    lua.execute("AGPS_T = AGPS_T + 1")
    RA.Tick()
    assert [h[0] for h in heard] == ["replanned", "settled"] and heard[-1][3] == A.RouteStatus().yards
    # looked at twice in one frame: once (the second, the next frame)
    RA.Tick()
    assert len(heard) == 2
    # cleared by its owner: "cleared", once
    assert A.ClearRoute("Tiras") is True
    assert run_timers(lua) == 1
    assert heard[-1] == ("cleared", None, 0, None) and len(heard) == 3
    assert A.OnRouteChanged("Tiras", None) is False
    assert A.OnRouteChanged("Tiras", "not a function") is False


def test_rate_limits_per_owner(api):
    lua, ns, A, quests = api
    N, t = ns.Nav, lua.table_from
    quests({"id": 721, "title": "Wolves", "dx": 60})
    rate = ns.RouteApi.RATES.RouteToStops
    for i in range(int(rate.burst)):
        assert multi(lua, A.RouteToStops, stops(lua, stop(lua, 100 + i)), t({"owner": "Spam"}))[0] is True, i
    got = multi(lua, A.RouteToStops, stops(lua, stop(lua, 50, name="Late")), t({"owner": "Spam"}))
    assert got[:2] == (False, "rate_limited") and 0 < got[2] <= rate.every
    assert "Late" not in [str(N.stops[i].name) for i in range(1, len(N.stops) + 1)]  # (refused: not set)
    # another owner has its own allowance; time lets the first go again
    assert multi(lua, A.RouteToStops, stops(lua, stop(lua, 50)), t({"owner": "Other"}))[0] is True
    lua.execute("AGPS_T = AGPS_T + %f" % rate.every)
    assert multi(lua, A.RouteToStops, stops(lua, stop(lua, 70)), t({"owner": "Spam"}))[0] is True
    # QuestStopsFor's own
    q = ns.RouteApi.RATES.QuestStopsFor
    for i in range(int(q.burst)):
        assert multi(lua, A.QuestStopsFor, 721, "Spam")[0] is not False, i
    got = multi(lua, A.QuestStopsFor, 721, "Spam")
    assert got[:2] == (False, "rate_limited") and 0 < got[2] <= q.every
    # (refusals that cost nothing aren't counted: a bad list, combat)
    ns.RouteApi.buckets = lua.eval("{}")
    for _ in range(int(rate.burst) * 3):
        assert multi(lua, A.RouteToStops, t([]), t({"owner": "Spam"}))[:2] == (False, "no_stops")
    assert multi(lua, A.RouteToStops, stops(lua, stop(lua, 90)), t({"owner": "Spam"}))[0] is True


def test_shortest_path_stand_in_unchanged(api):
    lua, ns, A, quests = api
    quests()
    s = ns.RouteApi.standIn
    keys = sorted(lua.eval("function(t) local o = {} for k in pairs(t) do o[#o + 1] = k end return o end")(s).values())
    assert keys == ["Active", "Guidance", "Journey", "JourneyState", "Subscribe", "minor", "provider", "version"]
    assert (s.version, s.minor, s.provider) == (2, 4, "AzerothGPS")
    # the new calls aren't Shortest Path's: its stand-in answers them as any call it doesn't know
    for name in ("RouteStatus", "ClearRoute", "ShowOnlyQuests", "ReleaseFilter"):
        assert multi(lua, s[name], "Tiras") == (None, "none"), name
    assert multi(lua, A.RouteToStops, two(lua), lua.table_from({"owner": "Tiras"}))[0] is True
    route_here(ns)
    j = s.Journey()
    assert j.provider == "AzerothGPS" and j.owner is None and len(j.legs) >= 1
