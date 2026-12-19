"""A quest finished on a route to one quest never starts a whole Quest Route (1.4.16; the whole addon, gameharness).

Kooki3z 2026-12-17: "when navigating to a quest, once completed a quest route auto starts when that feature is on to
auto recalculate route, shouldn't happen outside a active quest route."

"Quest route: reroute by itself" (`questAutoReroute`, Options > Routing) makes the Quest Route again when a quest is
picked up or finished. It went by any quest stop in the route (Nav.OnQuestRoute: a stop's `questRoute`), and a route
to one quest has those too: Route Here, the quest picked (`questPickRoute`), a quest double-clicked in the log, a
quest's icon double-clicked on the map (Nav.QuestStop), another addon's quest stops (RouteToStops). Finishing that quest
(or picking up its follow-up at the turn-in) made the whole Quest Route in its place. Now only a Quest Route the player
started (GPS.QuestRoute: its stops carry `questLog`, kept over a /reload) is made again; a route to one quest goes on
to its stops left, or ends, the usual way, with no Sprint icon pulsing and no "click the quest route button" in chat.

The quest log is a stub (C_QuestLog) around Brill on Tirisfal Glades' map (1420), where the harness player stands.
"""

import pytest

BRILL = (2254.0, 293.0)
A, B = 91601, 91602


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
        GetInfo = function(i) local q = AGPS_QL[i] return q and { questID = q.id, level = 12 } end,
        IsComplete = function(id) local q = find(id) return q and q.done or false end,
        IsOnQuest = function(id) return find(id) ~= nil end,
        GetTitleForQuestID = function(id) local q = find(id) return q and q.title end,
        GetQuestsOnMap = function(m)
          local out = {}
          if m ~= 1420 then return out end
          for _, q in ipairs(AGPS_QL) do out[#out + 1] = { questID = q.id, x = q.u, y = q.v } end
          return out
        end,
        GetNextWaypoint = function() end,
        GetQuestWatchType = function() return 0 end,
        GetQuestDifficultyLevel = function() return 12 end,
        GetQuestTagInfo = function() end,
        GetLogIndexForQuestID = function(id) for i, q in ipairs(AGPS_QL) do if q.id == id then return i end end end,
        GetQuestObjectives = function() return {} end,
      }, { __index = AGPS_OLD_QL })
    """)
    return lua, ns


def _uv(ns, x, y):
    b = ns.Maps[1420].bounds
    return (b[4] - y) / (b[4] - b[2]), (b[3] - x) / (b[3] - b[1])


@pytest.fixture
def log(game):
    """log(a_done=False, b_done=False): two quests near Brill, A ~180 yd north, B ~180 yd south. "Reroute by itself"
    on; chat kept (log.said()); every setting put back afterward."""
    lua, ns = game
    G, N, st = ns.GPS, ns.Nav, ns.settings.gps
    was = (st.questAutoReroute, st.questTrackedOnly, st.questZoneOnly, st.questTurninsOnly, st.questObjectivesOnly,
           ns.db.questAutoAsked, ns.Print)
    lua.execute("C_QuestLog = AGPS_QL_STUB AGPS_SAID = {}")
    ns.Print = lua.eval("function(m) AGPS_SAID[#AGPS_SAID + 1] = m end")
    st.questAutoReroute, ns.db.questAutoAsked = True, True
    st.questTrackedOnly = st.questZoneOnly = st.questTurninsOnly = st.questObjectivesOnly = False
    N.Clear()
    G.groupChoice = lua.eval("{}")
    N.questDropped = lua.eval("{}")
    N.questsDoneSeen = lua.eval("{}")

    def set_log(a_done=False, b_done=False):
        ua, va = _uv(ns, BRILL[0] + 180, BRILL[1])
        ub, vb = _uv(ns, BRILL[0] - 180, BRILL[1])
        lua.execute(f"""AGPS_QL = {{
          {{ id = {A}, title = "Quest A", u = {ua}, v = {va}, done = {str(a_done).lower()} }},
          {{ id = {B}, title = "Quest B", u = {ub}, v = {vb}, done = {str(b_done).lower()} }} }}""")

    set_log.said = lambda: [str(m) for m in lua.eval("AGPS_SAID").values()]
    yield set_log
    lua.execute("C_QuestLog = AGPS_OLD_QL AGPS_QL = {}")
    (st.questAutoReroute, st.questTrackedOnly, st.questZoneOnly, st.questTurninsOnly, st.questObjectivesOnly,
     ns.db.questAutoAsked, ns.Print) = was
    N.Clear()
    G.groupChoice = lua.eval("{}")
    N.questDropped = lua.eval("{}")
    N.SaveQuestChoices()
    G.autoQuestPending, N.questRouteStale = None, None


def _quests(ns):
    N = ns.Nav
    return sorted({int(N.stops[i].quest) for i in range(1, len(N.stops) + 1) if N.stops[i].quest})


def _finish(lua, ns, log, a_done=True, b_done=False):
    """Quest(s) finished, the quest log looked at (as QUEST_LOG_UPDATE does), then the moment after (AutoQuestTick)."""
    G, N = ns.GPS, ns.Nav
    log(a_done=a_done, b_done=b_done)
    N.CheckQuestsDone(ns.Layers.LogQuests())
    G.autoQuestPending = None
    G.AutoQuestTick()


def _accept(lua, ns):
    """A quest picked up (QUEST_ACCEPTED), then the moment after."""
    lua.eval("AGPS_FIRE")("QUEST_ACCEPTED", 1, B)
    ns.GPS.autoQuestPending = None
    ns.GPS.AutoQuestTick()


def test_route_to_one_quest_finished_starts_no_quest_route(game, log):
    lua, ns = game
    N = ns.Nav
    log()
    assert ns.GPS.RouteToQuest(A)
    assert _quests(ns) == [A]
    _finish(lua, ns, log)
    assert B not in _quests(ns), "finishing the one quest routed to made the whole Quest Route"
    assert not N.questRouteStale, "the Sprint icon pulses on a route to one quest"
    assert not any("quest route button" in s for s in log.said())


def test_quest_icon_double_clicked_finished_starts_no_quest_route(game, log):
    lua, ns = game
    N = ns.Nav
    log()
    stop = ns.Layers.QuestStops(False)[0]
    mine = [stop[i] for i in range(1, len(stop) + 1) if stop[i].quest and int(stop[i].quest) == A][0]
    d = N.QuestStop(lua.eval("function(s) return { x = s.x, y = s.y, cont = s.cont, name = s.name } end")(mine), A)
    N.SetStops(lua.eval("function(d) return { d } end")(d), True)
    assert _quests(ns) == [A]
    _finish(lua, ns, log)
    assert B not in _quests(ns)
    assert not N.questRouteStale


def test_quest_picked_up_on_route_to_one_quest_starts_no_quest_route(game, log):
    lua, ns = game
    N = ns.Nav
    log()
    lua.execute(f"AGPS_QL = {{ AGPS_QL[1] }}")  # (only A in the log)
    assert ns.GPS.RouteToQuest(A)
    log()  # (B picked up)
    _accept(lua, ns)
    assert _quests(ns) == [A]
    assert not N.questRouteStale
    assert not any("quest route button" in s for s in log.said())


def test_quest_route_still_made_again_by_itself(game, log):
    """Inside a Quest Route the option works as before: a quest finished, its turn-in in the route made again; a quest
    picked up, added. After a /reload too (the route's stops saved and restored)."""
    lua, ns = game
    N = ns.Nav
    log()
    lua.execute("AGPS_QL = { AGPS_QL[1] }")
    ns.GPS.QuestRoute()
    assert _quests(ns) == [A]
    log()  # (B picked up)
    _accept(lua, ns)
    assert _quests(ns) == [A, B], "a quest picked up on the Quest Route wasn't added by itself"
    _finish(lua, ns, log)
    names = [str(N.stops[i].name) for i in range(1, len(N.stops) + 1)]
    assert any(n.startswith("Turn in: Quest A") for n in names), names
    assert not N.questRouteStale


def test_quest_route_flag_kept_over_reload(game, log):
    lua, ns = game
    N = ns.Nav
    log()
    ns.GPS.QuestRoute()
    assert N.OnWholeQuestRoute()
    N.SaveStops()
    N.stops = lua.eval("{}")
    N.Restore()
    assert _quests(ns) == [A, B]
    assert N.OnWholeQuestRoute()
