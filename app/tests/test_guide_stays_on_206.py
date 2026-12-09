"""A leveling guide's route stays on (item 206, Kooki3z 2026-12-02: "When following a leveling guide like restedxp,
sometimes the routing gets dropped and switched to off. This is a bug, if player didn't set another route or turn it off
themselves it should stay enabled"). Each guide (RestedXP, Zygor, Polestar, Questify, Azeroth Pilot, OpenXP, FlowUp)
turned itself off ("off (the route was changed)") whenever its stop went from the route while the guide stayed on the
same step, whoever took it out. Causes found, each tested here:

* the step's place in an open quest's area, the quest's objectives done before the guide moves on: Nav's QuestCheck
  marked the guide's stop done (`questDone`) and CheckArrival took it out (the route cleared with it);
* a service window opened by the stop (a flight master's, a trainer's, a vendor's; Nav's N.OnService): `served`, taken
  out the same way;
* a route set by code, not by the player: a dungeon's boss route started on entering it (GPSFrame's G.DungeonEntered),
  another addon's route through the API (Api.lua's RouteTo);
* the guide's stop not put in (the route full): the next look took it as gone and turned the guide off.

Now: the guide's stop is done only when its guide says; a route the player didn't set has the guide wait (on, "Waiting for
the guide's next step") and its stop comes back when that route is over; a step with no place to go waits the same way.
Only the player's own change (another route set, the route cleared, the guide's stop removed, the guide's button) turns
it off. The whole addon (gameharness) with each guide's stand-in from its own tests."""
import importlib

import pytest

pytest.importorskip("lupa.lua51")

QUEST = 9001

# (guide module's table in ns, its stop field, its test module (whose _game has its stand-in), its _game's own argument)
GUIDES = [
    ("RestedXP", "rxp", "test_restedxp"),
    ("Zygor", "zygor", "test_zygor"),
    ("Polestar", "polestar", "test_polestar"),
    ("Questify", "questify", "test_questify"),
    ("AzerothPilot", "apr", "test_azerothpilot"),
    ("OpenXP", "openxp", "test_openxp"),
    ("FlowUp", "flowup", "test_flowup"),
    ("Guidelime", "guidelime", "test_guidelime"),
    ("Dugi", "dugi", "test_dugi"),
]


def _guide_game(module):
    mod = importlib.import_module(module)
    lua, ns = mod._game()
    cdb = ns.CharDB()
    for k in ("rxpFollow", "zygorFollow", "polestarFollow", "questifyFollow", "aprFollow", "openxpFollow",
              "flowupFollow", "guidelimeFollow", "dugiFollow"):
        cdb[k] = False
    return lua, ns


def _rxp_game():
    return _guide_game("test_restedxp")


def _prints(lua):
    return [str(m) for m in lua.eval("AGPS_PRINTS").values()]


def _said_off(lua):
    return any("Route: off (the route was changed)" in m for m in _prints(lua))


def _guide_stops(ns, field):
    return [d for d in ns.Nav.stops.values() if d[field]]


def _quest_area_round(lua, cont, x, y, r=40.0, q=QUEST):
    """A quest's area: a square round (x, y) on `cont`, open until AGPS_DONE[q] (as test_guide_quest_area.py)."""
    lua.execute(f"""
      AGPS_DONE = {{}}
      C_QuestLog.IsComplete = function(id) return AGPS_DONE[id] == true end
      AGPS_AREA = {{ q = {q}, cont = {cont}, x1 = {x - r}, y1 = {y - r}, x2 = {x + r}, y2 = {y + r} }}
      local Lay = AGPS_NS.Layers
      local function inside(id, c, px, py)
        local a = AGPS_AREA
        return a ~= nil and id == a.q and c == a.cont and px >= a.x1 and px <= a.x2 and py >= a.y1 and py <= a.y2
      end
      Lay.AreaContains = function(id, c, px, py) return inside(id, c, px, py) end
      Lay.QuestsAt = function(c, px, py)
        local a = AGPS_AREA
        if a and not AGPS_DONE[a.q] and inside(a.q, c, px, py) then return {{ a.q }} end
        return {{}}
      end
      Lay.QuestObjectives = function(id) return "Boar Hunt", {{ {{ text = "Boar slain: 3/8", finished = false }} }} end
    """)


def _status(lua, ns, x, y, cont, times=3):
    """Nav's Status (the arrow's and the map's look, every frame) a few times, the clock on past QUEST_CHECK."""
    out = None
    for _ in range(times):
        lua.execute("AGPS_T = AGPS_T + 2")
        out = ns.Nav.Status(x, y, cont)
    return out


@pytest.mark.parametrize("name,field,module", GUIDES)
def test_the_guides_quest_done_before_it_moves_on_keeps_its_stop_and_stays_on(name, field, module):
    """The known one: the step's place in an open quest's area, the player there, the quest's objectives done. Nav took
    the stop for a quest stop (QuestCheck's StopQuests), marked it done and CheckArrival took it out (the route cleared:
    the last stop); the guide, still on its step, read that as the player's change and turned off."""
    lua, ns = _guide_game(module)
    N, g = ns.Nav, ns[name]
    g.Toggle()
    assert g.On() and len(_guide_stops(ns, field)) == 1
    d = _guide_stops(ns, field)[0]
    x, y, cont = float(d.x), float(d.y), d.cont
    _quest_area_round(lua, cont, x, y)
    _status(lua, ns, x + 5, y, cont)  # (in the area: the stop's quests noted, the quest open)
    lua.execute(f"AGPS_DONE[{QUEST}] = true")  # (the objectives done; the guide hasn't moved on yet)
    _status(lua, ns, x + 5, y, cont)
    g.Tick()
    g.Tick()
    assert g.On(), f"{name} Route turned itself off"
    assert not _said_off(lua)
    assert len(_guide_stops(ns, field)) == 1, f"{name}'s stop was taken out by AzerothGPS"


def test_a_flight_masters_window_by_the_step_doesnt_finish_it():
    """A step at a service (its text "Talk to the flight master"): the flight map opened there (N.OnService) marked the
    stop `served`, taken out, and RestedXP Route turned off."""
    lua, ns = _rxp_game()
    N, X = ns.Nav, ns.RestedXP
    lua.execute("AGPS_STEP3.title = 'Talk to the flight master'")
    X.Toggle()
    d = N.stops[1]
    assert d.rxp and "flight master" in str(d.name).lower()
    x, y, cont = float(d.x), float(d.y), d.cont
    N.OnService("TAXIMAP_OPENED", x + 1, y, cont)
    N.Status(x + 1, y, cont)
    X.Tick()
    X.Tick()
    assert X.On() and not _said_off(lua)
    assert len(_guide_stops(ns, "rxp")) == 1


def test_a_route_set_by_another_addon_has_the_guide_wait_then_come_back():
    """Another addon's route through the API (RouteTo): not the player's own change. The guide stays on and waits
    (its stop not put in ahead of that route); once that route is over (arrived), the guide's step is the stop again."""
    lua, ns = _rxp_game()
    N, X = ns.Nav, ns.RestedXP
    X.Toggle()
    assert len(_guide_stops(ns, "rxp")) == 1
    assert lua.globals().AzerothGPS.RouteTo(0, -9000.0, 400.0, None, "Somewhere else")
    X.Tick()
    X.Tick()
    assert X.On() and not _said_off(lua)
    assert [str(d.name) for d in N.stops.values()] == ["Somewhere else"]
    # (that route reached: the guide's step back as the stop)
    N.Status(-9000.0, 400.0, 0)
    X.Tick()
    assert X.On() and len(_guide_stops(ns, "rxp")) == 1


def test_a_dungeons_boss_route_started_on_entering_has_the_guide_wait_then_come_back():
    """Into a dungeon with the dungeon route on: its boss route (G.DungeonEntered, by code). The guide waits (on); out of
    the dungeon the boss route ends and the guide's step is the stop again."""
    lua, ns = _rxp_game()
    N, X, G = ns.Nav, ns.RestedXP, ns.GPS
    ns.settings.gps.dungeonRoute = True
    X.Toggle()
    assert len(_guide_stops(ns, "rxp")) == 1
    lua.execute('GetInstanceInfo = function() return "Deadmines", "party", 1, "Normal", 5, 0, false, 36 end')
    lua.execute("AGPS_UP = UnitPosition UnitPosition = function() return -14.6, -385.5, 62, 36 end")
    G.DungeonEntered()
    assert N.stops[1].boss
    X.Tick()
    X.Tick()
    assert X.On() and not _said_off(lua)
    lua.execute('GetInstanceInfo = function() return "Westfall", "none", 0, "", 0, 0, false, 0 end '
                "UnitPosition = AGPS_UP")
    G.DungeonEntered()
    X.Tick()
    assert X.On() and len(_guide_stops(ns, "rxp")) == 1


def test_a_step_with_no_place_waits_on_and_says_so():
    """A step with no coordinates (talk to someone right here, or between steps): on, no stop, and the arrow and the
    directions say it's waiting for the guide's next step; the next step with a place is the stop."""
    lua, ns = _rxp_game()
    N, X = ns.Nav, ns.RestedXP
    lua.execute("RXPG_ARROW.element = nil")
    X.Toggle()
    for _ in range(3):
        X.Tick()
    assert X.On() and not _said_off(lua) and N.dest is None
    text = N.Status(-9000.0, 400.0, 0)
    assert text and "Waiting for the guide's next step" in str(text)
    # (the arrow's panel says it too, with the guide's name, instead of no route)
    lua.execute("AGPS_T = AGPS_T + 1")
    af = lua.globals().AzerothGPSArrow
    af._scripts.OnUpdate(af, 1)
    assert "Waiting for the guide's next step" in str(ns.Arrow.line1._text or "")
    lua.execute("RXPG_ARROW.element = { wx = 330.0, wy = 2270.0, instance = 0, step = AGPS_STEP3 }")
    X.Tick()
    assert len(_guide_stops(ns, "rxp")) == 1
    assert "Waiting" not in str(N.Status(2200.0, 330.0, 0) or "")


def test_the_step_briefly_without_a_place_comes_back_without_turning_off():
    """RestedXP's arrow empty for a moment (a loading screen, the corpse arrow while a ghost) and back on the same step:
    its stop again, still on."""
    lua, ns = _rxp_game()
    N, X = ns.Nav, ns.RestedXP
    X.Toggle()
    lua.execute("AGPS_EL = RXPG_ARROW.element RXPG_ARROW.element = nil")
    X.Tick()
    lua.execute("RXPG_ARROW.element = AGPS_EL")
    X.Tick()
    X.Tick()
    assert X.On() and not _said_off(lua) and len(_guide_stops(ns, "rxp")) == 1


def test_a_full_route_doesnt_turn_the_guide_off():
    """The guide's stop not put in (the route full: N.InsertStop refused): the next look took it as removed and turned the
    guide off. Now it tries again, on."""
    lua, ns = _rxp_game()
    N, X = ns.Nav, ns.RestedXP
    X.Toggle()
    lua.execute("AGPS_INS = AGPS_NS.Nav.InsertStop AGPS_NS.Nav.InsertStop = function() return false end")
    lua.execute("RXPG_ARROW.element = { wx = 500.0, wy = 2000.0, instance = 0, step = AGPS_STEP4 }")
    X.Tick()
    X.Tick()
    assert X.On() and not _said_off(lua)
    lua.execute("AGPS_NS.Nav.InsertStop = AGPS_INS")
    X.Tick()
    assert len(_guide_stops(ns, "rxp")) == 1


@pytest.mark.parametrize("name,field,module", GUIDES)
def test_the_players_own_changes_still_turn_it_off(name, field, module):
    """The player's own: another route set, the route cleared (the map's Clear Route), the guide's stop removed by hand.
    Each turns the guide off, said as before."""
    lua, ns = _guide_game(module)
    N, g, G = ns.Nav, ns[name], ns.GPS
    # another route set
    g.Toggle()
    assert g.On()
    N.SetDestination(-9000.0, 400.0, 0, "Somewhere else")
    g.Tick()
    assert not g.On() and _said_off(lua)
    # the route cleared
    N.Clear()
    g.Toggle()
    assert g.On() and len(_guide_stops(ns, field)) == 1
    G.ClearRoute()
    g.Tick()
    assert not g.On()
    # its stop removed by hand
    g.Toggle()
    assert g.On() and len(_guide_stops(ns, field)) == 1
    N.RemoveStop(1)
    g.Tick()
    assert not g.On()
