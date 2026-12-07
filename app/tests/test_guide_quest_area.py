"""A guide's quest step in its quest's area (1.4.5, Kooki3z: "in like restedXP, often times the location keeps updating
but in the quest area, if following restedXP and the step is the quest maybe arrow gets blue arrived look with quest "!"
indicator instead of rerouting in the same quest area over and over"): Nav's N.GuideStepMoved (the step's waypoint
moved round the area: the stop moved quietly, no new route) and N.GuideQuestHold (in the area: held, the Arrived look
with the quest "!", "In the quest area"; left past QUEST_HOLD_LEAVE_YD, routed again at once), Arrow.lua's
QuestHeldText. The whole addon (gameharness) with stand-ins for RestedXP's arrow and Zygor's pointer, and a quest's area
(Layers' AreaContains / QuestsAt / QuestObjectives over a rectangle), as test_arrow_arrived.py."""
import pytest

pytest.importorskip("lupa.lua51")

BLUE = "0.60,0.80,1.00"  # (the flight's)
QUEST = 9001
# (RestedXP's step: HereBeDragons' wy, wx; the area round it, cont 0)
STOP = (2270.0, 330.0)
AREA = (2250.0, 300.0, 2300.0, 360.0)


@pytest.fixture(scope="module")
def game():
    from azerothgps.gameharness import start
    lua, ns = start()
    ns.Nav.FUN = False
    cdb = ns.CharDB()
    cdb.rxpFollow, cdb.zygorFollow = False, False
    lua.execute("""
      AGPS_PRINTS = {} AGPS_NS.Print = function(m) AGPS_PRINTS[#AGPS_PRINTS + 1] = m end
      AGPS_DONE = {}
      C_QuestLog.IsComplete = function(id) return AGPS_DONE[id] == true end
      -- (the quest's area: a rectangle on a continent, AGPS_AREA)
      local Lay = AGPS_NS.Layers
      local function inside(id, cont, x, y)
        local a = AGPS_AREA
        return a ~= nil and id == a.q and cont == a.cont and x >= a.x1 and x <= a.x2 and y >= a.y1 and y <= a.y2
      end
      Lay.AreaContains = function(id, cont, x, y) return inside(id, cont, x, y) end
      Lay.QuestsAt = function(cont, x, y)
        local a = AGPS_AREA
        if a and not AGPS_DONE[a.q] and inside(a.q, cont, x, y) then return { a.q } end
        return {}
      end
      Lay.QuestObjectives = function(id) return "Boar Hunt", { { text = "Boar slain: 3/8", finished = false } } end
      AGPS_STEP = { index = 60, active = true, title = "Kill boars",
        elements = { { tag = "complete", questId = 9001 }, { tag = "goto" } } }
      RXPG_ARROW = { element = { wx = 330.0, wy = 2270.0, instance = 0, step = AGPS_STEP } }
      AGPS_ROTS = 0
      local t = AGPS_NS.Arrow.arrowTex
      t.SetRotation = function(s, r) s._rot = r AGPS_ROTS = AGPS_ROTS + 1 end
      AGPS_INVALIDATES = 0
      local inv = AGPS_NS.Nav.Invalidate
      AGPS_NS.Nav.Invalidate = function(...) AGPS_INVALIDATES = AGPS_INVALIDATES + 1 return inv(...) end
      AGPS_REMOVES = 0
      local rm = AGPS_NS.Nav.RemoveStop
      AGPS_NS.Nav.RemoveStop = function(...) AGPS_REMOVES = AGPS_REMOVES + 1 return rm(...) end
    """)
    _area(lua, 0, *AREA)
    yield lua, ns


def _area(lua, cont, x1, y1, x2, y2, q=QUEST):
    lua.execute(f"AGPS_AREA = {{ q = {q}, cont = {cont}, x1 = {x1}, y1 = {y1}, x2 = {x2}, y2 = {y2} }}")


def _at(lua, x, y, cont=0, facing=0.0):
    lua.execute(f"AGPS_POS[1], AGPS_POS[2], AGPS_POS[3] = {x}, {y}, {cont} "
                f"GetPlayerFacing = function() return {facing} end")


def _frame(lua, ns, dt=0.016):
    lua.execute("AGPS_T = AGPS_T + 0.2")
    af = lua.globals().AzerothGPSArrow
    af._scripts.OnUpdate(af, dt)


def _settle(lua, ns):
    for _ in range(4):
        lua.execute("AGPS_T = AGPS_T + 0.3")
        ns.GPS.Update()
        _frame(lua, ns, 0.3)


def _dist_text(ns):
    d = ns.Arrow.distText
    return str(d._text) if d._shown else None


def _bang_shown(lua):
    # (the arrow panel's "!": the game's available quest icon, shown)
    b = lua.globals().AGPS_NS.Arrow.bangTex
    return bool(b._shown) and "AvailableQuestIcon" in str(b._tex)


def _still(lua):
    # (the same stop as AGPS_D: moved, not put in again)
    return bool(lua.eval("AGPS_NS.Nav.dest == AGPS_D"))


def _rxp_step(lua, index=60, wx=330.0, wy=2270.0, elements="{ { tag = 'complete', questId = 9001 }, { tag = 'goto' } }"):
    lua.execute(f"""AGPS_STEP = {{ index = {index}, active = true, title = "Kill boars", elements = {elements} }}
      RXPG_ARROW.element = {{ wx = {wx}, wy = {wy}, instance = 0, step = AGPS_STEP }}""")


def _restedxp_route(lua, ns, start=(2220.0, 330.0)):
    N, X = ns.Nav, ns.RestedXP
    N.Clear()
    if X.On():
        X.Toggle()
    X.lastKey = None
    X.Toggle()
    _at(lua, *start)
    _settle(lua, ns)
    assert N.dest is not None and N.dest.rxp and N.route is not None
    return N, X


def _off(lua, ns):
    X = ns.RestedXP
    if X.On():
        X.Toggle()
    ns.Nav.Clear()
    _rxp_step(lua)
    _area(lua, 0, *AREA)
    lua.execute("AGPS_DONE = {}")


def test_in_the_quest_area_the_waypoint_moving_is_not_rerouted_and_the_arrow_shows_arrived_with_the_quest_bang(game):
    lua, ns = game
    A, tex = ns.Arrow, ns.Arrow.arrowTex
    _rxp_step(lua)
    N, X = _restedxp_route(lua, ns)
    try:
        d = N.dest
        lua.execute("AGPS_D = AGPS_NS.Nav.dest")
        assert list(d.guideQuests.values()) == [QUEST] and str(d.guideStep) == "60"
        # outside the area: routed as before, not held
        assert not N.GuideQuestHold(2220.0, 330.0, 0) and not A.held
        # walked into the area (not at the waypoint): held, the Arrived look with the "!" and "In the quest area"
        _at(lua, 2262.0, 320.0)
        _frame(lua, ns)
        _frame(lua, ns, 0.3)
        assert A.held and A.heldShown and A.questHeldShown
        assert str(tex._vc) == BLUE
        assert tex._w == pytest.approx((ns.settings.gps.arrowPx or A.ARROW_PX) * A.HELD_SCALE)
        assert _dist_text(ns) == str(A.QUEST_HELD_TEXT) and "In the quest area" in _dist_text(ns)
        assert _bang_shown(lua)
        assert "Kill boars" in str(A.line1._text) and "AvailableQuestIcon" in str(A.line1._text)
        assert "Boar slain: 3/8" in [str(l[1]) for l in N.GuideQuestLines().values()]
        assert "In the quest area" in str(N.Status(2262.0, 320.0, 0))
        lua.execute("AGPS_ROUTE = AGPS_NS.Nav.route")
        inv, removes, rots = lua.globals().AGPS_INVALIDATES, lua.globals().AGPS_REMOVES, lua.globals().AGPS_ROTS
        # RestedXP moves the step's waypoint round the area, again and again: the same stop, moved, no new route
        for wx, wy in ((345.0, 2285.0), (310.0, 2255.0), (352.0, 2296.0)):
            _rxp_step(lua, wx=wx, wy=wy)
            X.Tick()
            for facing in (0.5, 2.0):
                _at(lua, 2262.0, 320.0, facing=facing)
                _frame(lua, ns)
                _frame(lua, ns, 0.3)
            assert _still(lua) and len(N.stops) == 1
            assert (d.x, d.y) == (wy, wx)
            assert A.held and A.questHeldShown and str(tex._vc) == BLUE and _bang_shown(lua)
        assert lua.globals().AGPS_REMOVES == removes and lua.globals().AGPS_INVALIDATES == inv
        assert lua.eval("AGPS_ROUTE == AGPS_NS.Nav.route")
        assert lua.globals().AGPS_ROTS == rots  # (the heading held)
        assert X.On()  # (still following: the stop's key moved with it)
    finally:
        _off(lua, ns)


def test_leaving_the_area_routes_again_at_once_to_where_the_waypoint_is_now(game):
    lua, ns = game
    A, tex = ns.Arrow, ns.Arrow.arrowTex
    _rxp_step(lua)
    N, X = _restedxp_route(lua, ns)
    try:
        d = N.dest
        lua.execute("AGPS_D = AGPS_NS.Nav.dest")
        _at(lua, 2262.0, 330.0)
        _frame(lua, ns)
        _frame(lua, ns, 0.3)
        assert A.held and A.questHeldShown
        _rxp_step(lua, wx=350.0, wy=2290.0)
        X.Tick()
        assert _still(lua) and (d.x, d.y) == (2290.0, 350.0)
        inv = lua.globals().AGPS_INVALIDATES
        # just past the edge (within QUEST_HOLD_LEAVE_YD): still held, no flicker
        assert N.QUEST_HOLD_LEAVE_YD == 8
        _at(lua, AREA[0] - 5, 330.0)
        _frame(lua, ns)
        assert A.held and A.questHeldShown and str(tex._vc) == BLUE
        # farther out: routed again that frame, to the waypoint where it is now
        _at(lua, AREA[0] - 12, 330.0)
        _frame(lua, ns)
        assert not A.held and lua.globals().AGPS_INVALIDATES > inv
        _settle(lua, ns)
        assert not A.held and not A.heldShown and not A.questHeldShown and str(tex._vc) != BLUE
        assert N.route is not None and _still(lua) and (d.x, d.y) == (2290.0, 350.0)
        assert _dist_text(ns) is None and not _bang_shown(lua)
        # back in: held again
        _at(lua, 2262.0, 330.0)
        _frame(lua, ns)
        assert A.held
    finally:
        _off(lua, ns)


def test_the_step_changing_routes_again(game):
    lua, ns = game
    A = ns.Arrow
    _rxp_step(lua)
    N, X = _restedxp_route(lua, ns)
    try:
        _at(lua, 2262.0, 330.0)
        _frame(lua, ns)
        _frame(lua, ns, 0.3)
        assert A.held and A.questHeldShown
        removes = lua.globals().AGPS_REMOVES
        # the next step, a different quest (its area not here), its waypoint in this area: a new stop, routed
        _rxp_step(lua, index=61, wx=340.0, wy=2280.0, elements="{ { tag = 'complete', questId = 9002 } }")
        X.Tick()
        assert lua.globals().AGPS_REMOVES == removes + 1 and str(N.dest.guideStep) == "61"
        _frame(lua, ns)
        _settle(lua, ns)
        assert not A.held and not A.questHeldShown and N.route is not None
        # and a step moving on to a non-quest step (talk to someone) in the area: not held either
        _rxp_step(lua, index=62, wx=345.0, wy=2285.0, elements="{ { tag = 'goto' } }")
        X.Tick()
        assert N.dest.guideQuests is False
        _frame(lua, ns)
        _settle(lua, ns)
        assert not A.held and N.route is not None
        # its quest done: routed again too
        _rxp_step(lua, index=63)
        X.Tick()
        _frame(lua, ns)
        _frame(lua, ns, 0.3)
        assert A.held and A.questHeldShown
        lua.execute(f"AGPS_DONE[{QUEST}] = true")
        _frame(lua, ns)
        _settle(lua, ns)
        # (the stop itself then done in its area, as any stop with quests: Nav's QuestCheck and CheckArrival)
        assert not A.held and not A.questHeldShown and N.GuideQuestHeld() is None
    finally:
        _off(lua, ns)


def test_a_non_quest_step_moving_in_a_quest_area_is_routed_as_before(game):
    lua, ns = game
    A = ns.Arrow
    # (a travel step's gotos through another quest's area: RestedXP says it's no quest step)
    _rxp_step(lua, elements="{ { tag = 'goto' } }")
    N, X = _restedxp_route(lua, ns)
    try:
        assert N.dest.guideQuests is False
        _at(lua, 2262.0, 320.0)
        _frame(lua, ns)
        _frame(lua, ns, 0.3)
        assert not A.held and not A.questHeldShown
        removes = lua.globals().AGPS_REMOVES
        # (1.4.9.1: a few yards over, the same step: the stop kept where it is, nothing worked out again, Nav's
        # GUIDE_SAME_YD; a waypoint moving about each look made a whole new trip each time, a player's stutter)
        _rxp_step(lua, wx=345.0, wy=2285.0, elements="{ { tag = 'goto' } }")
        X.Tick()
        assert lua.globals().AGPS_REMOVES == removes and str(N.dest.rxp) == "60:345.0,2285.0@0"
        # (farther: a new stop, as before, once it has stayed there GUIDE_MOVE_HOLD seconds)
        _rxp_step(lua, wx=345.0, wy=2385.0, elements="{ { tag = 'goto' } }")
        X.Tick()
        assert lua.globals().AGPS_REMOVES == removes
        lua.execute(f"AGPS_T = AGPS_T + {N.GUIDE_MOVE_HOLD}")
        X.Tick()
        assert lua.globals().AGPS_REMOVES == removes + 1
        _settle(lua, ns)
        assert not A.held and N.route is not None
    finally:
        _off(lua, ns)


def test_a_plain_stop_in_a_quest_area_is_not_held(game):
    lua, ns = game
    N, A = ns.Nav, ns.Arrow
    _off(lua, ns)
    _at(lua, 2220.0, 330.0)
    N.SetStops(lua.eval(f"{{ {{ x = {STOP[0]}, y = {STOP[1]}, cont = 0, name = 's' }}, "
                        f"{{ x = 2600.0, y = 293.0, cont = 0, name = 't' }} }}"), False, "red")
    _settle(lua, ns)
    try:
        assert not N.GuideQuestHold(2262.0, 320.0, 0)
        assert not N.GuideStepMoved(N.dest, "rxp", "k", "60", 2280.0, 340.0, 0, None, None)
        _at(lua, 2262.0, 320.0)
        _frame(lua, ns)
        _frame(lua, ns, 0.3)
        assert not A.questHeldShown
    finally:
        N.Clear()


def test_zygor_kill_step_held_in_its_area(game):
    lua, ns = game
    N, Z, A, tex = ns.Nav, ns.Zygor, ns.Arrow, ns.Arrow.arrowTex
    _off(lua, ns)
    lua.execute("""
      AGPS_ZGUIDE = { title = "LEVELING\\\\Horde 1-10" }
      AGPS_ZSTEP = { num = 7, parentGuide = AGPS_ZGUIDE }
      AGPS_ZKILL = { num = 2, action = "kill", questid = 9001, status = "incomplete", parentStep = AGPS_ZSTEP }
      AGPS_ZSTEP.goals = { { num = 1, action = "goto", parentStep = AGPS_ZSTEP }, AGPS_ZKILL }
      ZygorGuidesViewer = { Pointer = { DestinationWaypoint = { m = 1411, x = 0.52, y = 0.44, type = "way",
        title = "Kill Boars", goal = AGPS_ZKILL } } }
    """)
    where = ns.Import.ToStop(lua.eval("{ mapID = 1411, x = 52, y = 44 }"))
    cx, cy, cont = float(where.x), float(where.y), int(where.cont)
    _area(lua, cont, cx - 60, cy - 60, cx + 60, cy + 60)
    try:
        _at(lua, cx - 100, cy, cont)
        Z.Toggle()
        assert Z.On()
        _settle(lua, ns)
        d = N.dest
        lua.execute("AGPS_D = AGPS_NS.Nav.dest")
        assert d is not None and d.zygor and list(d.guideQuests.values()) == [QUEST]
        _at(lua, cx - 30, cy, cont)
        _frame(lua, ns)
        _frame(lua, ns, 0.3)
        assert A.held and A.questHeldShown and str(tex._vc) == BLUE and _bang_shown(lua)
        removes, inv = lua.globals().AGPS_REMOVES, lua.globals().AGPS_INVALIDATES
        for x, y in ((0.521, 0.442), (0.519, 0.439)):
            lua.execute(f"ZygorGuidesViewer.Pointer.DestinationWaypoint.x = {x} "
                        f"ZygorGuidesViewer.Pointer.DestinationWaypoint.y = {y}")
            Z.Tick()
            _frame(lua, ns)
            assert _still(lua) and len(N.stops) == 1 and A.held and A.questHeldShown
        assert lua.globals().AGPS_REMOVES == removes and lua.globals().AGPS_INVALIDATES == inv
        # out of the area: routed again
        _at(lua, cx - 100, cy, cont)
        _frame(lua, ns)
        _settle(lua, ns)
        assert not A.held and not A.questHeldShown and _still(lua)
    finally:
        if Z.On():
            Z.Toggle()
        lua.execute("ZygorGuidesViewer = nil")
        _off(lua, ns)


def test_a_guide_that_names_no_quests_is_held_once_its_waypoint_moves_in_an_open_quests_area(game):
    lua, ns = game
    N = ns.Nav
    _off(lua, ns)
    _at(lua, 2262.0, 320.0)
    N.SetStops(lua.eval(f"{{ {{ x = {STOP[0]}, y = {STOP[1]}, cont = 0, name = 'p', polestar = '3.1:1,1,1', "
                        f"guideStep = '3' }} }}"), False, "red")
    try:
        d = N.dest
        lua.execute("AGPS_D = AGPS_NS.Nav.dest")
        assert not N.GuideQuestHold(2262.0, 320.0, 0)  # (not said to be a quest step: not held yet)
        assert not N.GuideStepMoved(d, "polestar", "4.1:1,2,2", "4", 2280.0, 340.0, 0, None, None)  # (another step)
        assert N.GuideStepMoved(d, "polestar", "3.1:1,2,2", "3", 2280.0, 340.0, 0, None, None)
        assert (d.x, d.y, str(d.polestar)) == (2280.0, 340.0, "3.1:1,2,2") and list(d.guideMoved.values()) == [QUEST]
        assert N.GuideQuestHold(2262.0, 320.0, 0)
        # a move out of the area: a new stop, as before, once it has stayed there GUIDE_MOVE_HOLD seconds (1.4.9.1)
        assert N.GuideStepMoved(d, "polestar", "3.1:1,3,3", "3", 2400.0, 340.0, 0, None, None)
        assert (d.x, d.y, str(d.polestar)) == (2280.0, 340.0, "3.1:1,2,2")
        lua.execute(f"AGPS_T = AGPS_T + {N.GUIDE_MOVE_HOLD}")
        assert not N.GuideStepMoved(d, "polestar", "3.1:1,3,3", "3", 2400.0, 340.0, 0, None, None)
    finally:
        N.Clear()


def test_the_step_of_a_key(game):
    lua, ns = game
    N = ns.Nav
    assert N.GuideKeyStep("60:330.0,2270.0@0") == "60:"
    assert N.GuideKeyStep("route:12:-33.5,120.0") == "route:12:"
    assert N.GuideKeyStep("Kill boars:1411,52.0,44.0") == "Kill boars:1411,"
    assert N.GuideKeyStep(None) is None


def test_a_guide_stop_in_its_quest_area_with_no_way_falls_back_to_the_area_s_edge(game):
    # (item 162, Kooki3z 2026-12-01: a RestedXP step inside Hillsbrad's town hall "stuck routing": "if the destination is
    # quest location and destination is in the quest area maybe fall back to the quest location when can't find a path")
    lua, ns = game
    N = ns.Nav
    N.Clear()
    _at(lua, 2200.0, 330.0)  # (west of the area, outside it)
    N.SetStops(lua.eval(f"{{ {{ x = {STOP[0]}, y = {STOP[1]}, cont = 0, name = 'Kill boars', rxp = '60:x', "
                        f"guideStep = 60, guideQuests = {{ {QUEST} }} }} }}"), False, "red")
    d = N.dest
    try:
        # (a route found: nothing changes)
        assert N.CheckQuestAreaFallback() is False and d.areaFallback is None
        # (no way: the stop at the area's edge on the player's side, its own place kept)
        lua.execute("AGPS_NS.Nav.route = nil AGPS_NS.Nav.warming = nil AGPS_NS.Nav.routeX = 2200")
        assert N.CheckQuestAreaFallback() is False  # (not at once: a route being worked out again has none a moment)
        lua.execute("AGPS_T = AGPS_T + 21")
        lua.execute("AGPS_NS.Nav.route = nil AGPS_NS.Nav.warming = nil AGPS_NS.Nav.routeX = 2200")
        assert N.CheckQuestAreaFallback() is True
        assert (d.areaFallback.x, d.areaFallback.y) == STOP
        assert AREA[0] <= d.x <= AREA[0] + 3 and d.y == pytest.approx(STOP[1], abs=1)
        assert ns.Layers.AreaContains(QUEST, 0, d.x, d.y)
        # (once: never moved again, no loop)
        assert N.CheckQuestAreaFallback() is False
        # (its route said so)
        _settle(lua, ns)
        st = str(N.Status(2200.0, 330.0, 0))
        assert "Route to the quest area (the exact spot can't be reached)" in st, st
        # (the player inside the area: nothing to fall back to)
        N.SetStops(lua.eval(f"{{ {{ x = {STOP[0]}, y = {STOP[1]}, cont = 0, name = 'Kill boars', rxp = '60:x', "
                            f"guideStep = 60, guideQuests = {{ {QUEST} }} }} }}"), False, "red")
        _at(lua, 2260.0, 320.0)
        lua.execute("AGPS_NS.Nav.route = nil AGPS_NS.Nav.warming = nil AGPS_NS.Nav.routeX = 2260")
        N.CheckQuestAreaFallback()
        lua.execute("AGPS_T = AGPS_T + 21 AGPS_NS.Nav.route = nil AGPS_NS.Nav.warming = nil")
        assert N.CheckQuestAreaFallback() is False
    finally:
        N.Clear()
