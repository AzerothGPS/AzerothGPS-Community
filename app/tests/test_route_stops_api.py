"""API 25 (1.4.4): a route from a list of stops, and the quest log's stops, for companion addons (Api.lua).

Asked 2026-11-29 by the developer of a companion that marks quests and routes them (approved by Kooki3z): their addon
reached into Nav.SetStops, Layers.QuestStops and GPS.QuestRoute, which break with every update.

- AzerothGPS.RouteToStops(stops, opts) sets the route as the Quest Route button does (Nav.SetStops, the fastest order
  unless opts.fastest is false), with the button's checks: the dungeon route, combat, a question already up, the group
  quest questions (asked, as the button asks), the quests the player left out, the most stops. True and the stop count,
  or false and a stable reason code (bad_stop: its index and field too). Never an error; the caller's tables never kept.
- AzerothGPS.QuestStopsFor(questIDs) gives the stops the button would make for those quests, in RouteToStops' shape,
  with counts of the quests it couldn't place (not in the log, or no location).

The whole addon runs here (gameharness), the quest log a stub around Brill on Tirisfal Glades' map (1420), as in
test_quest_route_choices.py.
"""

import math

import pytest

BRILL = (2254.0, 293.0)
TIRISFAL = 1420


@pytest.fixture(scope="module")
def game():
    pytest.importorskip("lupa.lua51")
    from azerothgps.gameharness import start

    lua, ns = start()
    ns.Nav.FUN = False
    lua.execute("""
      AGPS_QL = {}
      AGPS_OLD_QL = C_QuestLog
      local function find(id) for _, q in ipairs(AGPS_QL) do if q.id == id then return q end end end
      AGPS_QL_STUB = setmetatable({
        GetNumQuestLogEntries = function() return #AGPS_QL, #AGPS_QL end,
        GetInfo = function(i) local q = AGPS_QL[i] return q and { questID = q.id, level = q.level } end,
        IsComplete = function(id) local q = find(id) return q and q.done or false end,
        IsOnQuest = function(id) return find(id) ~= nil end,
        GetTitleForQuestID = function(id) local q = find(id) return q and q.title end,
        GetQuestsOnMap = function(m)
          local out = {}
          if m ~= 1420 then return out end
          for _, q in ipairs(AGPS_QL) do if q.u then out[#out + 1] = { questID = q.id, x = q.u, y = q.v } end end
          return out
        end,
        GetNextWaypoint = function() end,
        GetQuestWatchType = function(id) local q = find(id) if q and q.tracked then return 0 end end,
        GetQuestDifficultyLevel = function(id) local q = find(id) return q and q.level end,
        GetQuestTagInfo = function(id)
          local q = find(id)
          if q and q.elite then return { isElite = true, tagName = "Elite" } end
        end,
        GetLogIndexForQuestID = function(id) for i, q in ipairs(AGPS_QL) do if q.id == id then return i end end end,
        GetQuestObjectives = function() return {} end,
      }, { __index = AGPS_OLD_QL })
      AGPS_OLD_ICL = InCombatLockdown
    """)
    return lua, ns


def _uv(ns, x, y):
    b = ns.Maps[TIRISFAL].bounds
    return (b[4] - y) / (b[4] - b[2]), (b[3] - x) / (b[3] - b[1])


@pytest.fixture
def quests(game):
    """quests(*q): the quest log, each q a dict: id, title, dx/dy (yards from Brill; none: no place), level, done,
    elite. Every choice and setting put back afterward."""
    lua, ns = game
    G, N, st = ns.GPS, ns.Nav, ns.settings.gps
    was = (st.questTrackedOnly, st.questAutoReroute, st.questLevelOrder, st.questZoneOnly, ns.Print,
           st.questTurninsOnly, st.questObjectivesOnly)
    lua.execute("C_QuestLog = AGPS_QL_STUB AGPS_SAID = {}")
    ns.Print = lua.eval("function(m) AGPS_SAID[#AGPS_SAID + 1] = m end")
    st.questTrackedOnly = st.questAutoReroute = st.questZoneOnly = st.questTurninsOnly = st.questObjectivesOnly = False
    st.questLevelOrder = "off"
    N.Clear()
    G.groupChoice = lua.eval("{}")
    N.questDropped = lua.eval("{}")
    ns.RouteApi.buckets = lua.eval("{}")  # (API 28's rate limits: each test from a full allowance)

    def set_log(*qs):
        rows = []
        for q in qs:
            fields = [f"id = {q['id']}", f"title = {q['title']!r}", f"level = {q.get('level', 12)}"]
            if "dx" in q:
                u, v = _uv(ns, BRILL[0] + q["dx"], BRILL[1] + q.get("dy", 0))
                fields += [f"u = {u}", f"v = {v}"]
            for k in ("done", "elite"):
                if q.get(k):
                    fields.append(f"{k} = true")
            rows.append("{ " + ", ".join(fields) + " }")
        lua.execute("AGPS_QL = { " + ", ".join(rows) + " }")

    yield set_log
    lua.execute("C_QuestLog = AGPS_OLD_QL AGPS_QL = {} InCombatLockdown = AGPS_OLD_ICL")
    (st.questTrackedOnly, st.questAutoReroute, st.questLevelOrder, st.questZoneOnly, ns.Print,
     st.questTurninsOnly, st.questObjectivesOnly) = was
    N.Clear()
    G.groupChoice = lua.eval("{}")
    N.questDropped = lua.eval("{}")
    N.SaveQuestChoices()
    G.groupQuests = lua.eval("{}")
    if G.askBox is not None:
        G.askBox._shown = False
    N.questRouteStale = None


def multi(lua, f, *args):
    """Every value a Lua function returns (lupa keeps only the first)."""
    t = lua.eval("""function(f, ...)
      local function pack(...) return { n = select('#', ...), ... } end
      return pack(f(...))
    end""")(f, *args)
    return tuple(t[i] for i in range(1, t.n + 1))


def stop(lua, dx=0.0, dy=0.0, **kw):
    """A world stop `dx`, `dy` yards from Brill (x north, y west), on the Eastern Kingdoms (continent 0)."""
    return lua.table_from({"continent": 0, "x": BRILL[0] + dx, "y": BRILL[1] + dy, **kw})


def stops(lua, *items):
    return lua.table_from(list(items))


def _names(ns):
    N = ns.Nav
    return [str(N.stops[i].name) for i in range(1, len(N.stops) + 1)]


def _ids(t):
    return [t[i] for i in range(1, len(t) + 1)]


def test_the_api_version_and_both_names(game):
    lua, ns = game
    A = lua.globals().AzerothGPS
    assert A.version >= 25
    assert A.API.RouteToStops is not None and A.API.QuestStopsFor is not None


def test_a_list_of_world_stops_is_the_route_and_never_the_callers_tables(game, quests):
    lua, ns = game
    A, N = lua.globals().AzerothGPS, ns.Nav
    quests()
    given = stops(lua, stop(lua, 60, name="Mill"), stop(lua, 140, 30, name="Farm"))
    assert multi(lua, A.RouteToStops, given)[:2] == (True, 2)
    assert sorted(_names(ns)) == ["Farm", "Mill"]
    first = N.stops[1]
    assert first.cont == 0 and first.questRoute is None and first.quest is None
    # (copies: the caller's tables changed afterward change nothing, and none of them is a stop)
    rawequal = lua.eval("rawequal")
    for i in (1, 2):
        for k in (1, 2):
            assert rawequal(N.stops[i], given[k]) is False
    xs = sorted(N.stops[i].x for i in (1, 2))
    given[1].x, given[2].name = 0.0, "Changed"
    assert sorted(N.stops[i].x for i in (1, 2)) == xs and "Changed" not in _names(ns)
    assert N.keepOrder is False


def test_zone_map_coordinates_with_a_map_field(game, quests):
    lua, ns = game
    A, N = lua.globals().AzerothGPS, ns.Nav
    quests()
    u, v = _uv(ns, BRILL[0] + 80, BRILL[1] - 20)
    assert multi(lua, A.RouteToStops, stops(lua, lua.table_from({"map": TIRISFAL, "x": u, "y": v, "name": "Here"})))[:2] \
        == (True, 1)
    d = N.stops[1]
    assert d.cont == 0 and math.isclose(d.x, BRILL[0] + 80, abs_tol=0.01) and math.isclose(d.y, BRILL[1] - 20, abs_tol=0.01)
    # the same as MapToWorld; a continent beside it must agree
    x, y, c = multi(lua, A.MapToWorld, TIRISFAL, u, v)
    assert math.isclose(d.x, x) and math.isclose(d.y, y) and c == 0
    ok = multi(lua, A.RouteToStops, stops(lua, lua.table_from({"map": TIRISFAL, "x": u, "y": v, "continent": 0})))
    assert ok[:2] == (True, 1)
    assert multi(lua, A.RouteToStops, stops(lua, lua.table_from({"map": TIRISFAL, "x": u, "y": v, "continent": 1}))) \
        == (False, "bad_stop", 1, "continent")
    assert multi(lua, A.RouteToStops, stops(lua, lua.table_from({"map": TIRISFAL, "x": 1.5, "y": v}))) \
        == (False, "bad_stop", 1, "x")
    assert multi(lua, A.RouteToStops, stops(lua, lua.table_from({"map": 999999, "x": u, "y": v}))) \
        == (False, "bad_stop", 1, "map")


def test_fastest_by_default_and_the_order_given_with_fastest_false(game, quests):
    lua, ns = game
    A, N = lua.globals().AzerothGPS, ns.Nav
    quests()
    # far, near, middle along one line north of Brill: the fastest order is near, middle, far
    far, near, mid = (400, 0), (60, 0), (220, 0)

    def given():
        return stops(lua, *(stop(lua, dx, dy, name=n) for (dx, dy), n in ((far, "Far"), (near, "Near"), (mid, "Mid"))))

    assert multi(lua, A.RouteToStops, given(), lua.table_from({"fastest": True}))[0] is True
    api_order = _names(ns)
    # the same order Nav.SetStops' fastest gives (the Quest Route button's)
    N.Clear()
    N.SetStops(lua.table_from([lua.table_from({"x": BRILL[0] + dx, "y": BRILL[1] + dy, "cont": 0, "name": n})
                               for (dx, dy), n in ((far, "Far"), (near, "Near"), (mid, "Mid"))]), True)
    assert _names(ns) == api_order and api_order != ["Far", "Near", "Mid"]
    assert multi(lua, A.RouteToStops, given())[0] is True and _names(ns) == api_order  # (the default)
    assert multi(lua, A.RouteToStops, given(), lua.table_from({"fastest": False}))[0] is True
    assert _names(ns) == ["Far", "Near", "Mid"] and N.keepOrder is True


def test_quest_stops_route_in_the_quest_route_buttons_order(game, quests):
    lua, ns = game
    A, G, N = lua.globals().AzerothGPS, ns.GPS, ns.Nav
    quests({"id": 601, "title": "Wolves", "dx": 300, "dy": 40}, {"id": 602, "title": "Boars", "dx": 60},
           {"id": 603, "title": "Spiders", "dx": 180, "dy": -60}, {"id": 604, "title": "Letter", "dx": -90, "done": True})
    G.QuestRoute()
    button = _names(ns)
    assert len(button) == 4
    N.Clear()
    found, info = multi(lua, A.QuestStopsFor, lua.table_from([601, 602, 603, 604]))
    assert info.located == 4 and info.missing == 0
    assert multi(lua, A.RouteToStops, found)[:2] == (True, 4)
    assert _names(ns) == button
    # quest and turnin carried as the button's stops carry them (done by the quest, not by arriving)
    by_quest = {N.stops[i].quest: N.stops[i] for i in range(1, 5)}
    assert set(by_quest) == {601, 602, 603, 604}
    assert all(d.questRoute is True for d in by_quest.values())
    assert by_quest[604].turnin is True and by_quest[601].turnin is None
    assert str(by_quest[604].name) == "Turn in: Letter"
    assert N.OnQuestRoute() is True


def test_quest_stops_for_counts_the_quests_it_cant_place(game, quests):
    lua, ns = game
    A = lua.globals().AzerothGPS
    quests({"id": 611, "title": "Wolves", "dx": 60}, {"id": 612, "title": "Lost", "level": 10},
           {"id": 613, "title": "Letter", "dx": 120, "done": True})
    found, info = multi(lua, A.QuestStopsFor, lua.table_from([613, 999, 612, 611, 611]))
    # in the order asked, each once, in RouteToStops' shape
    assert [found[i].quest for i in range(1, len(found) + 1)] == [613, 611]
    letter, wolves = found[1], found[2]
    assert letter.turnin is True and str(letter.name) == "Turn in: Letter" and letter.continent == 0
    assert wolves.turnin is None and str(wolves.name) == "Wolves"
    assert math.isclose(wolves.x, BRILL[0] + 60, abs_tol=0.5) and math.isclose(wolves.y, BRILL[1], abs_tol=0.5)
    assert (info.located, info.todo, info.turnin, info.missing) == (2, 1, 1, 2)
    assert _ids(info.notInLog) == [999] and _ids(info.noLocation) == [612]
    # one questID alone; new tables each time
    one, info1 = multi(lua, A.QuestStopsFor, 611)
    assert len(one) == 1 and one[1].quest == 611 and info1.missing == 0
    again = multi(lua, A.QuestStopsFor, 611)[0]
    assert lua.eval("rawequal")(one[1], again[1]) is False


def test_quest_stops_for_reasons(game, quests):
    lua, ns = game
    A = lua.globals().AzerothGPS
    quests({"id": 621, "title": "Wolves", "dx": 60})
    t = lua.table_from
    assert multi(lua, A.QuestStopsFor, "621") == (False, "bad_quests")
    assert multi(lua, A.QuestStopsFor, t([])) == (False, "no_quests")
    assert multi(lua, A.QuestStopsFor, t({"a": 621})) == (False, "bad_quests")
    assert multi(lua, A.QuestStopsFor, t([621, 1.5])) == (False, "bad_quest", 2)
    assert multi(lua, A.QuestStopsFor, t([621, -3])) == (False, "bad_quest", 2)
    assert multi(lua, A.QuestStopsFor, t(list(range(1, 102)))) == (False, "too_many_quests")
    lua.execute("InCombatLockdown = function() return true end")
    assert multi(lua, A.QuestStopsFor, 621) == (False, "in_combat")


def test_each_failure_reason(game, quests):
    lua, ns = game
    A, G, N = lua.globals().AzerothGPS, ns.GPS, ns.Nav
    quests({"id": 631, "title": "Wolves", "dx": 60})
    t = lua.table_from

    def route(*args):
        return multi(lua, A.RouteToStops, *args)

    one = stops(lua, stop(lua, 60))
    assert route(one, "fast") == (False, "bad_options")
    assert route(one, t({"fastest": "yes"})) == (False, "bad_options")
    assert route("stops") == (False, "bad_stops")
    assert route(t({"a": stop(lua)})) == (False, "bad_stops")
    assert route(t({1: stop(lua), 3: stop(lua)})) == (False, "bad_stops")
    assert route(t([])) == (False, "no_stops")
    assert route(t([stop(lua, i) for i in range(101)])) == (False, "too_many_stops")
    assert len(N.stops) == 0  # (none of those changed the route)
    # each field, strictly
    nan, inf = float("nan"), float("inf")
    for bad, field in (({"continent": 12345}, "continent"), ({"continent": None}, "continent"),
                       ({"continent": 0.5}, "continent"), ({"x": nan}, "x"), ({"x": inf}, "x"), ({"y": "293"}, "y"),
                       ({"y": 1e9}, "y"), ({"z": nan}, "z"), ({"name": 5}, "name"), ({"quest": -1}, "quest"),
                       ({"quest": 1.5}, "quest"), ({"quest": "631"}, "quest"), ({"turnin": "yes"}, "turnin"),
                       ({"turnin": True}, "turnin")):
        d = {"continent": 0, "x": BRILL[0], "y": BRILL[1], **bad}
        d = {k: v for k, v in d.items() if v is not None}
        assert route(stops(lua, stop(lua, 60), t(d))) == (False, "bad_stop", 2, field), bad
    assert route(stops(lua, stop(lua, 60), "a stop")) == (False, "bad_stop", 2, "stop")
    assert len(N.stops) == 0
    # the button's checks: the dungeon route, combat, a question already up
    was = N.DungeonLocked
    N.DungeonLocked = lua.eval("function() return true end")
    try:
        assert route(one) == (False, "dungeon_locked")
    finally:
        N.DungeonLocked = was
    lua.execute("InCombatLockdown = function() return true end")
    assert route(one) == (False, "in_combat")
    lua.execute("InCombatLockdown = AGPS_OLD_ICL")
    G.Confirm("Something else?", None, None)
    assert G.askBox._shown
    assert route(one) == (False, "prompt_pending")
    G.askBox._shown = False
    # a zone too high: asked first by Nav.SetStops (its second value): "asking"
    was = N.SetStops
    N.SetStops = lua.eval("function() return false, true end")
    try:
        assert route(one) == (False, "asking")
    finally:
        N.SetStops = was
    # a quest the player left out: its stop dropped; every one left out: "left_out"
    G.groupChoice[631] = "leave"
    assert route(stops(lua, stop(lua, 60, quest=631))) == (False, "left_out")
    assert route(stops(lua, stop(lua, 60, quest=631), stop(lua, 200, name="Farm")))[:2] == (True, 1)
    assert _names(ns) == ["Farm"]
    # an error inside is never raised: "error"
    angry = lua.eval("setmetatable({}, { __index = function() error('boom') end })")
    assert route(stops(lua, angry)) == (False, "error")
    # AzerothGPS not ready: "not_ready"
    lay = ns.Layers
    ns.Layers = None
    try:
        assert route(one) == (False, "not_ready")
        assert multi(lua, A.QuestStopsFor, 631) == (False, "not_ready")
    finally:
        ns.Layers = lay


def test_a_group_quest_is_asked_about_as_the_button_asks(game, quests):
    lua, ns = game
    A, G, N = lua.globals().AzerothGPS, ns.GPS, ns.Nav
    quests({"id": 641, "title": "Wolves", "dx": 60}, {"id": 642, "title": "Ogre Mound", "dx": 160, "elite": True})
    found, _ = multi(lua, A.QuestStopsFor, lua.table_from([641, 642]))
    assert multi(lua, A.RouteToStops, found) == (False, "asking")
    assert G.askBox._shown and "Ogre Mound" in str(G.askBox.text._text)
    assert len(N.stops) == 0
    # another call while it's up: refused, not queued
    assert multi(lua, A.RouteToStops, found) == (False, "prompt_pending")
    G.askBox.yes._scripts.OnClick(G.askBox.yes)  # (Keep)
    assert sorted(_names(ns)) == ["Ogre Mound", "Wolves"] and G.groupChoice[642] == "keep"
    # decided: not asked again
    assert multi(lua, A.RouteToStops, found)[:2] == (True, 2)
    # Leave Out on a new one: the route without it
    G.groupChoice = lua.eval("{}")
    N.Clear()
    assert multi(lua, A.RouteToStops, found) == (False, "asking")
    G.askBox.no._scripts.OnClick(G.askBox.no)
    assert _names(ns) == ["Wolves"] and G.groupChoice[642] == "leave"


def test_names_are_plain_text(game, quests):
    lua, ns = game
    A, N = lua.globals().AzerothGPS, ns.Nav
    quests()
    name = "|cffff0000Red|r |Hquest:1:2|h[Link]|h |TInterface\\Icons\\X:0|t tail\n2||"
    assert multi(lua, A.RouteToStops, stops(lua, stop(lua, 60, name=name)))[:2] == (True, 1)
    assert str(N.stops[1].name) == "Red [Link] tail 2"
    assert multi(lua, A.RouteToStops, stops(lua, stop(lua, 60, name="x" * 500)))[:2] == (True, 1)
    assert len(str(N.stops[1].name)) == 100
    # (cut at a whole character, never inside one)
    long = ("x" * 99 + "é" * 5).encode("utf-8")
    assert multi(lua, A.RouteToStops, stops(lua, stop(lua, 60, name=long)))[:2] == (True, 1)
    got = N.stops[1].name
    got = got if isinstance(got, bytes) else str(got).encode("utf-8")
    assert got == b"x" * 99
    got.decode("utf-8")


def test_a_quest_stop_away_from_its_quest_is_kept_where_given(game, quests):
    lua, ns = game
    A, N = lua.globals().AzerothGPS, ns.Nav
    quests({"id": 651, "title": "Wolves", "dx": 60})
    assert multi(lua, A.RouteToStops, stops(lua, stop(lua, 400, quest=651)))[:2] == (True, 1)
    d = N.stops[1]
    assert math.isclose(d.x, BRILL[0] + 400, abs_tol=0.5) and d.quest == 651 and d.questRoute is True
    assert str(d.name) == "Wolves"  # (no name given: the quest's title)
