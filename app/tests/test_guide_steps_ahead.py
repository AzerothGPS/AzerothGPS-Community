"""Guide steps ahead (GuideAhead.lua, 1.4.5, item 169, Kooki3z 2026-12-01: "add option for leveling guides to create
stops up to 3 total ... no more than 3 stops at a time"; 1 by default, item 170). With "Route this many guide steps
ahead" at 2 or 3, the guide's next steps with a place become stops after the one you're on, in the guide's order,
named by their step's text; never one the guide has done, marks optional or doesn't show this character, nor one on
another continent; as the guide moves on the list is made again. RestedXP and Zygor (their whole step list) and
OpenXP (the next step's pin: one ahead at most); Polestar, Questify, FlowUp and Azeroth Pilot hand over only the step
you're on, so they have no steps ahead."""
import pytest

pytest.importorskip("lupa.lua51")

from test_openxp import OPENXP


def _start():
    from azerothgps.gameharness import start
    lua, ns = start()
    ns.Nav.FUN = False
    lua.execute("AGPS_PRINTS = {} AGPS_NS.Print = function(m) AGPS_PRINTS[#AGPS_PRINTS + 1] = m end")
    cdb = ns.CharDB()
    for k in ("rxpFollow", "zygorFollow", "polestarFollow", "questifyFollow", "aprFollow", "openxpFollow", "flowupFollow",
              "guidelimeFollow", "dugiFollow"):
        cdb[k] = False
    return lua, ns


def _names(ns):
    return [(str(d.name), d.guideAhead and str(d.guideAhead) or None) for d in ns.Nav.stops.values()]


# RestedXP's guide in Durotar: its steps in order, the arrow on step 3 (RestedXP's wx, wy: ours y, x)
RXP = """
  local function st(i, title, wx, wy, more)
    local s = { index = i, title = title, active = true, elements = {} }
    if wx then s.elements[1] = { wx = wx, wy = wy, instance = 1, step = s } end
    for k, v in pairs(more or {}) do s[k] = v end
    return s
  end
  AGPS_RXP_STEPS = {
    st(1, "Talk to Gornek", -4900, -600),
    st(2, "Done before", -4910, -610, { completed = true }),
    st(3, "Kill Mottled Boars", -4500, -500),
    st(4, "Learn your spells"),                                    -- (no place)
    st(5, "Optional: the rare", -4400, -450, { optional = true }),
    st(6, "Go to Razor Hill", -4400, 300),
    st(7, "Not for this class", -4300, 200, { notShown = true }),
    st(8, "Talk to Grimtak", -4350, 250),
    st(9, "Go to the barrens", -3000, 900),
  }
  RXP = { currentGuide = { steps = AGPS_RXP_STEPS },
    IsStepShown = function(step, guide) return not step.notShown end }
  RXPG_ARROW = { element = AGPS_RXP_STEPS[3].elements[1] }
"""


def test_off_by_default_the_step_you_re_on_alone():
    lua, ns = _start()
    lua.execute(RXP)
    X = ns.RestedXP
    assert ns.GuideAhead.Count() == 1
    X.SetOn(True)
    X.Tick()
    assert _names(ns) == [("Kill Mottled Boars", None)]


def test_restedxp_three_steps_in_the_guide_s_order_and_moving_on():
    lua, ns = _start()
    lua.execute(RXP)
    ns.settings.gps.guideStepsAhead = 3
    X = ns.RestedXP
    X.SetOn(True)
    X.Tick()
    # (not done, optional, placeless or not shown to this character: skipped)
    assert _names(ns) == [("Kill Mottled Boars", None), ("Go to Razor Hill", "rxp"), ("Talk to Grimtak", "rxp")]
    X.Tick()  # (nothing changed: the same stops)
    assert len(ns.Nav.stops) == 3
    # RestedXP moves on to step 6: step 3's stop done, step 9 now ahead
    lua.execute("AGPS_RXP_STEPS[3].completed = true RXPG_ARROW.element = AGPS_RXP_STEPS[6].elements[1]")
    X.Tick()
    assert _names(ns) == [("Go to Razor Hill", None), ("Talk to Grimtak", "rxp"), ("Go to the barrens", "rxp")]
    assert ns.Nav.stops[1].rxp is not None
    # two at a time
    ns.settings.gps.guideStepsAhead = 2
    X.Tick()
    assert _names(ns) == [("Go to Razor Hill", None), ("Talk to Grimtak", "rxp")]
    # back to 1: only the step you're on
    ns.settings.gps.guideStepsAhead = 1
    X.Tick()
    assert _names(ns) == [("Go to Razor Hill", None)]


def test_restedxp_a_step_on_another_continent_ends_the_list():
    # (the guide goes there first: the steps after it aren't routed to before it)
    lua, ns = _start()
    lua.execute(RXP)
    lua.execute("AGPS_RXP_STEPS[6].elements[1].instance = 0")  # (Eastern Kingdoms)
    ns.settings.gps.guideStepsAhead = 3
    X = ns.RestedXP
    X.SetOn(True)
    X.Tick()
    assert _names(ns) == [("Kill Mottled Boars", None)]


def test_a_step_ahead_isn_t_finished_by_getting_there_and_is_a_guide_stop():
    lua, ns = _start()
    lua.execute(RXP)
    ns.settings.gps.guideStepsAhead = 2
    X = ns.RestedXP
    X.SetOn(True)
    X.Tick()
    d = ns.Nav.stops[2]
    assert d.guideAhead == "rxp" and ns.GuideAhead.IsGuideStop(d)
    assert d.guideQuests is None  # (the quest-area hold is the step you're on's only)


# Zygor's guide: the pointer on step 7's goal; steps 8 (done), 9 (optional: all goals auxiliary), 10, 11, 12
ZYGOR = """
  AGPS_GUIDE = { title = "LEVELING\\\\Horde 1-10", steps = {} }
  local function step(n, text, x, y, more)
    local s = { num = n, parentGuide = AGPS_GUIDE, goals = {} }
    local g = { num = 1, action = "goto", map = 1411, x = x, y = y, parentStep = s, text = text,
      GetText = function(self) return self.text end }
    if not x then g.map, g.x, g.y, g.action = nil, nil, nil, "talk" end
    s.goals[1] = g
    local t = { text = text, action = "talk", parentStep = s, GetText = function(self) return self.text end }
    s.goals[2] = t
    for k, v in pairs(more or {}) do s[k] = v end
    s.IsComplete = function(self) return self.done == true end
    s.IsAuxiliary = function(self) return self.aux == true end
    s.AreRequirementsMet = function(self) return self.wrong ~= true end
    AGPS_GUIDE.steps[n] = s
    return s
  end
  for i = 1, 6 do step(i, "Earlier " .. i, 0.5, 0.5, { done = true }) end
  step(7, "Talk to Gornek", 0.42, 0.68)
  step(8, "Already done", 0.44, 0.66, { done = true })
  step(9, "Side: a rare", 0.45, 0.6, { aux = true })
  step(10, "Kill Scorpids", 0.47, 0.55)
  step(11, "Not for this race", 0.48, 0.5, { wrong = true })
  step(12, "Go to Razor Hill", 0.52, 0.44)
  step(13, "Learn spells")
  ZygorGuidesViewer = { CurrentGuide = AGPS_GUIDE, Pointer = { DestinationWaypoint = { m = 1411, x = 0.42, y = 0.68,
    type = "way", title = "Talk to Gornek", goal = AGPS_GUIDE.steps[7].goals[1] } } }
"""


def test_zygor_three_steps_in_the_guide_s_order_and_moving_on():
    lua, ns = _start()
    lua.execute(ZYGOR)
    ns.settings.gps.guideStepsAhead = 3
    Z = ns.Zygor
    Z.SetOn(True)
    Z.Tick()
    assert _names(ns) == [("Talk to Gornek", None), ("Kill Scorpids", "zygor"), ("Go to Razor Hill", "zygor")]
    lua.execute("""AGPS_GUIDE.steps[7].done = true
      local g = AGPS_GUIDE.steps[10].goals[1]
      ZygorGuidesViewer.Pointer.DestinationWaypoint = { m = 1411, x = g.x, y = g.y, type = "way", title = "Kill Scorpids",
        goal = g }""")
    Z.Tick()
    assert _names(ns) == [("Kill Scorpids", None), ("Go to Razor Hill", "zygor")]


def test_openxp_one_step_ahead_at_most():
    lua, ns = _start()
    lua.execute(OPENXP)
    lua.execute('AGPS_OXP_STEP(4, 40.0, -8900.0, 0, "Kill Kobold Vermin")')
    ns.settings.gps.guideStepsAhead = 3
    O = ns.OpenXP
    O.SetOn(True)
    O.Tick()
    assert _names(ns) == [("Kill Kobold Vermin", None), ("Next", "openxp")]
    lua.execute('AGPS_OXP_STEP(5, 340.0, -8600.0, 0, "Next")')
    O.Tick()
    assert [n for n, _ in _names(ns)] == ["Next", "Next"] and _names(ns)[1][1] == "openxp"
    assert ns.Nav.stops[1].openxp is not None and ns.Nav.stops[2].guideAhead == "openxp"


def test_the_guides_that_share_only_the_step_you_re_on_have_no_steps_ahead():
    lua, ns = _start()
    for mod in ("Polestar", "Questify", "FlowUp", "AzerothPilot", "Guidelime", "Dugi"):
        assert ns[mod].Ahead is None, mod
    for mod in ("RestedXP", "Zygor", "OpenXP"):
        assert ns[mod].Ahead is not None, mod


def test_the_option_is_on_the_routing_page_1_by_default():
    lua, ns = _start()
    assert ns.DEFAULTS.gps.guideStepsAhead == 1
    for v, want in ((None, 1), (0, 1), (2, 2), (3, 3), (9, 3)):
        ns.settings.gps.guideStepsAhead = v
        assert ns.GuideAhead.Count() == want, v
