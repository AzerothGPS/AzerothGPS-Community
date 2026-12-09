"""A guide step's stop named by its step's text (Kooki3z 2026-11-30, for 1.4.5: "when following leveling guides dont
say the step number as the destination, use the step title text like "Talk to Kanati" not "RestedXP: Step 89""):
Nav's N.StepText (color codes, textures, atlases and links taken out, a link's text kept, the first line, cut at
N.STEP_TEXT_MAX with "...") and N.GuideStopName ("<guide>: Step n" when there's no text; the guide and step as the
stop's `guide`, the map pin's tooltip's second line), for every guide route: RestedXP, Zygor, Polestar, Questify,
Azeroth Pilot, OpenXP and FlowUp. The name follows the step's text as it changes, with no new route; the directions
and the arrow say it. The whole addon (gameharness) with each guide's stand-in from its own tests."""
import pytest

from test_arrow_arrived import _at, _settle
from test_flowup import FLOWUP
from test_openxp import OPENXP

pytest.importorskip("lupa.lua51")

LONG = ("Kill |cffff0000Galak Scouts|r, Galak Wind Chasers and Galak Outrunners around the camp, then loot "
        "their bodies")


def _lua_str(t):
    return "nil" if t is None else "[==[" + t + "]==]"


def _start():
    from azerothgps.gameharness import start
    lua, ns = start()
    ns.Nav.FUN = False
    lua.execute("AGPS_PRINTS = {} AGPS_NS.Print = function(m) AGPS_PRINTS[#AGPS_PRINTS + 1] = m end")
    cdb = ns.CharDB()
    for k in ("rxpFollow", "zygorFollow", "polestarFollow", "questifyFollow", "aprFollow", "openxpFollow",
              "flowupFollow", "guidelimeFollow", "dugiFollow"):
        cdb[k] = False
    return lua, ns


# Each guide: its module, the stop's key field, its stand-in (set up once), how its current step's text is set (the
# step and place kept: the same stop), the name with no text and the guide's line.
GUIDES = {
    "restedxp": ("RestedXP", "rxp", """
        AGPS_STEP = { index = 89, active = true, elements = {} }
        RXPG_ARROW = { element = { wx = 330.0, wy = 2270.0, instance = 0, step = AGPS_STEP } }
      """, "AGPS_STEP.elements = { { text = %s } }",
        "RestedXP: Step 89", "RestedXP, step 89"),
    "zygor": ("Zygor", "zygor", """
        AGPS_ZSTEP = { num = 89, parentGuide = { title = "LEVELING\\\\Horde 1-10" } }
        ZygorGuidesViewer = { Pointer = { DestinationWaypoint = { m = 1411, x = 0.52, y = 0.44, type = "way",
          goal = { num = 2, status = "incomplete", parentStep = AGPS_ZSTEP } } } }
      """, "ZygorGuidesViewer.Pointer.DestinationWaypoint.title = %s",
        "Zygor: Step 89", "Zygor, step 89"),
    "polestar": ("Polestar", "polestar", """
        AGPS_PS = { target = { map = 1411, x = 52, y = 44, stepIndex = 89, goalIndex = 2, kind = "turnin" } }
        Polestar = { Nav = { GetTarget = function() return AGPS_PS.target end, GetTargetWorld = function() end,
          IsHeld = function() return false end, IsOverride = function() return false end } }
      """, "AGPS_PS.target.label = %s",
        "Polestar: Step 89", "Polestar, step 89"),
    "questify": ("Questify", "questify", """
        AGPS_QF = { target = { mapId = 1411, x = 52, y = 44 }, manual = false }
        Questify = { Nav = { Status = function(self) return { target = AGPS_QF.target, manual = false } end } }
      """, "AGPS_QF.target.title = %s",
        "Questify: Step", "Questify"),
    "azerothpilot": ("AzerothPilot", "apr", """
        AGPS_STEP = { index = 89, step = {} }
        APR = { ActiveRoute = "Forever-Durotar", Arrow = { Active = true, x = 2270.0, y = 330.0 },
          GetCurrentStep = function(self) return AGPS_STEP.step, AGPS_STEP.index, {} end }
        AGPS_POS[1], AGPS_POS[2], AGPS_POS[3] = 300.0, 2200.0, 1
      """, "AGPS_STEP.step.title = %s",
        "Azeroth Pilot: Step 89", "Azeroth Pilot, step 89"),
    "openxp": ("OpenXP", "openxp", OPENXP + """
        AGPS_OXP_LABEL = nil
        AGPS_OXP_STEP(89, 40.0, -8900.0, 0, nil)
      """, "AGPS_OXP_STEP(89, 40.0, -8900.0, 0, %s)",
        "OpenXP: Step 89", "OpenXP, step 89"),
    "flowup": ("FlowUp", "flowup", FLOWUP + """
        AGPS_FU_STEP({ s = { id = "s-089" }, m = 1429, x = 48, y = 40, wx = -8900.0, wy = 40.0 })
      """, "AGPS_FU_STEP({ s = { id = 's-089', plain = %s }, m = 1429, x = 48, y = 40, wx = -8900.0, wy = 40.0 })",
        "FlowUp: Step", "FlowUp"),
    "guidelime": ("Guidelime", "guidelime", """
        AGPS_GL = { mapID = 1411, x = 52, y = 44 }
        GuidelimeArrow = { element = AGPS_GL }
      """, "AGPS_GL.title = %s",
        "Guidelime: Step", "Guidelime"),
    "dugi": ("Dugi", "dugi", """
        AGPS_DGW = { map = 1411, x = 52, y = 44, guideIndex = 89 }
        CurrentTitle = "Durotar"
        DugisGuideViewer = { GuideOn = function() return true end, DugisArrow = { waypoints = { AGPS_DGW } } }
      """, "AGPS_DGW.desc = %s",
        "Dugi: Step", "Dugi"),
}


def _guide(name, text):
    lua, ns = _start()
    mod, field, setup, set_text, fallback, label = GUIDES[name]
    lua.execute(setup)
    lua.execute(set_text % _lua_str(text))
    g = getattr(ns, mod)
    g.Toggle()
    assert g.On()
    return lua, ns, g


def _stop(ns, name):
    field = GUIDES[name][1]
    stops = [d for d in ns.Nav.stops.values() if d[field]]
    assert len(stops) == 1
    return stops[0]


def test_step_text_takes_out_the_markup_and_keeps_a_links_text():
    lua, ns = _start()
    T = ns.Nav.StepText
    assert T("|cffffd100Talk to|r |cRXP_FRIENDLY_Kanati|r") == "Talk to Kanati"
    assert T(">>Talk to |cRXP_FRIENDLY_Kanati|r") == "Talk to Kanati"  # (RestedXP's step text mark)
    assert T("Turn in |cffffff00|Hquest:744:6|h[Wind Rider]|h|r") == "Turn in Wind Rider"
    assert T("|TInterface\\GossipFrame\\AvailableQuestIcon:0|t  Kill   |A:questlog-questtypeicon-elite:12:12|aGalak"
             "  Scouts ") == "Kill Galak Scouts"
    assert T("Kill |cnRED_FONT_COLOR:Galak Scouts|r") == "Kill Galak Scouts"
    # (the first line with any text; all its lines with `join`, RestedXP's arrow text)
    assert T("Razor Hill\n(in Durotar)") == "Razor Hill"
    assert T("   \n   Talk to Kanati\nAccept Wind Rider") == "Talk to Kanati"
    assert T("Talk to\n|cRXP_FRIENDLY_Kanati|r", True) == "Talk to Kanati"
    # (nothing left: none)
    assert T("|cffffffff|r |T123:0|t") is None and T("") is None and T(None) is None


def test_step_text_cuts_long_text_at_about_48_characters():
    lua, ns = _start()
    N = ns.Nav
    t = N.StepText(LONG)
    assert t.endswith("...") and len(t) <= N.STEP_TEXT_MAX
    assert t.startswith("Kill Galak Scouts, Galak Wind Chasers")
    assert not t[:-3].endswith((" ", ","))  # (at a word's end)
    assert N.StepText(LONG, False, True) == LONG.replace("|cffff0000", "").replace("|r", "")  # (whole: not cut)
    exact = "x" * N.STEP_TEXT_MAX
    assert N.StepText(exact) == exact
    # (by characters, not bytes: another language's text)
    ru = "Поговорите с Канати у входа в лагерь и возьмите задание у него"
    cut = N.StepText(ru)
    assert cut.endswith("...") and len(cut) <= N.STEP_TEXT_MAX and cut.startswith("Поговорите с Канати")
    cut.encode("utf-8")  # (whole characters)


def test_guide_stop_name_falls_back_to_the_guide_and_step():
    lua, ns = _start()
    g = lua.eval("function(...) local a, b = AGPS_NS.Nav.GuideStopName(...) return a .. '|' .. b end")
    assert g("RestedXP", "|cffffffffTalk to Kanati|r", 89) == "Talk to Kanati|RestedXP, step 89"
    assert g("RestedXP", None, 89) == "RestedXP: Step 89|RestedXP, step 89"
    assert g("Questify", "  ", None) == "Questify: Step|Questify"


@pytest.mark.parametrize("name", sorted(GUIDES))
def test_each_guide_names_its_stop_by_the_steps_text(name):
    lua, ns, g = _guide(name, "|cffffd100Talk to|r |cff00ff00|Hunit:1|h[Kanati]|h|r |TInterface\\Icons\\x:0|t\n(in Mulgore)")
    d = _stop(ns, name)
    assert str(d.name) == "Talk to Kanati"
    assert str(d.guide) == GUIDES[name][5]  # (the guide and its step: the pin's tooltip's second line)
    # (the step's text changes, the step and place the same: renamed, the same stop; long text cut)
    lua.execute(GUIDES[name][3] % _lua_str(LONG))
    g.Tick()
    d = _stop(ns, name)
    assert str(d.name) == ns.Nav.StepText(LONG) and str(d.name).endswith("...")
    # (no text: the guide's name and the step's number, as before)
    lua.execute(GUIDES[name][3] % "nil")
    g.Tick()
    d = _stop(ns, name)
    assert str(d.name) == GUIDES[name][4]
    assert str(d.guide) == GUIDES[name][5]


def test_restedxp_takes_its_arrow_text_title_and_steps_first_line():
    lua, ns, X = _guide("restedxp", None)
    lua.execute("AGPS_STEP.arrowtext = 'Talk to\\n|cRXP_FRIENDLY_Kanati|r'")
    X.Tick()
    assert str(_stop(ns, "restedxp").name) == "Talk to Kanati"
    lua.execute("AGPS_STEP.arrowtext = nil AGPS_STEP.title = 'Enter the Royal Quarter'")
    X.Tick()
    assert str(_stop(ns, "restedxp").name) == "Enter the Royal Quarter"
    # (the window's lines: a hidden one skipped, the first with text)
    lua.execute("AGPS_STEP.title = nil AGPS_STEP.elements = { { text = 'Hidden', hideTooltip = true }, { text = '' }, "
                "{ tooltipText = '|TInterface\\\\x:0|t Turn in |cRXP_FRIENDLY_Wind Rider|r' }, { text = 'Accept' } }")
    X.Tick()
    assert str(_stop(ns, "restedxp").name) == "Turn in Wind Rider"
    lua.execute("AGPS_STEP.elements = {} AGPS_STEP.text = '   Kill |cRXP_ENEMY_Galak Scouts|r\\n   Loot them'")
    X.Tick()
    assert str(_stop(ns, "restedxp").name) == "Kill Galak Scouts"


def test_zygor_takes_the_goals_text_over_its_own_map_and_spot_title():
    # (a waypoint the guide gave no title: Zygor names it "Mulgore 47,61"; the step's own line is its text)
    lua, ns, Z = _guide("zygor", "Mulgore 47,61")
    assert str(_stop(ns, "zygor").name) == "Zygor: Step 89"
    lua.execute("""AGPS_ZSTEP.goals = {
      { action = "goto", GetText = function() return "Go to Mulgore 47,61" end },
      { action = "talk", GetText = function(self, a, b, c, nocolor) return "Talk to |cffffee00Kanati|r" end } }""")
    Z.Tick()
    assert str(_stop(ns, "zygor").name) == "Talk to Kanati"
    # (Zygor's own goal text where GetText isn't there or fails)
    lua.execute("""AGPS_ZSTEP.goals = {
      { action = "kill", GetText = function() error("no") end, text = "Kill Galak Scouts" } }""")
    Z.Tick()
    assert str(_stop(ns, "zygor").name) == "Kill Galak Scouts"


@pytest.mark.parametrize("name", sorted(GUIDES))
def test_the_directions_and_the_arrow_say_the_steps_text_and_a_rename_keeps_the_route(name):
    lua, ns, g = _guide(name, "Talk to Kanati")
    N, A, G = ns.Nav, ns.Arrow, ns.GPS
    d = _stop(ns, name)
    # (the directions' steps, 40 yd off: "Walk 40 yd to <marker> Talk to Kanati")
    _at(lua, d.x - 40, d.y)
    lua.execute(f"AGPS_POS[3] = {d.cont}")
    _settle(lua, ns)
    assert N.route is not None
    steps = [str(s) for s in N.Steps().values()]
    assert any("Talk to Kanati" in s for s in steps) and not any("Step" in s for s in steps), steps
    # (the arrow, 10 yd off: "Continue straight, then arrive at <marker> Talk to Kanati")
    _at(lua, d.x - 10, d.y)
    lua.execute(f"AGPS_POS[3] = {d.cont}")
    _settle(lua, ns)
    said = str(A.line1._text)
    assert "arrive at" in said.lower() and "Talk to Kanati" in said and "Step" not in said, said
    # (the map pin's tooltip: the step's text, the guide and its step under it)
    lua.execute("AGPS_TIP = {} AGPS_TIPR = { s = GameTooltip.SetText, a = GameTooltip.AddLine } "
                "GameTooltip.SetText = function(_, t) AGPS_TIP[#AGPS_TIP + 1] = t end "
                "GameTooltip.AddLine = function(_, t) AGPS_TIP[#AGPS_TIP + 1] = t end")
    try:
        G.Redraw()
        G.Update()
        (b,) = [b for b in G.stopPins.values() if b._shown and b.stopIndex]
        b._scripts.OnEnter(b)
        tip = [str(t) for t in lua.eval("AGPS_TIP").values()]
        assert tip[:2] == ["Talk to Kanati", GUIDES[name][5]], tip
    finally:
        lua.execute("GameTooltip.SetText, GameTooltip.AddLine = AGPS_TIPR.s, AGPS_TIPR.a")
    # (renamed: the same route, the new name said; its floor looked up first, as each look does)
    g.Tick()
    _settle(lua, ns)
    lua.execute("AGPS_ROUTE = AGPS_NS.Nav.route")
    lua.execute(GUIDES[name][3] % _lua_str("Turn in Wind Rider"))
    if name in ("questify", "guidelime"):  # (their place is keyed by its title: a new stop, so a new route)
        g.Tick()
        assert str(_stop(ns, name).name) == "Turn in Wind Rider"
        return
    g.Tick()
    assert str(_stop(ns, name).name) == "Turn in Wind Rider"
    assert lua.eval("rawequal(AGPS_ROUTE, AGPS_NS.Nav.route)")
    _settle(lua, ns)
    assert lua.eval("rawequal(AGPS_ROUTE, AGPS_NS.Nav.route)")
    said = str(A.line1._text)
    assert "Turn in Wind Rider" in said and "Talk to Kanati" not in said, said
