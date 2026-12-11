"""Item 280 (Kooki3z 2026-12-10): RestedXP's step "Cast [Teleport: Orgrimmar]" (a mage in Booty Bay) was said under the
arrow as text alone: "should show the teleport icon if the step is to teleport". A guide's step that casts a teleport or
portal (RestedXP's `.cast 3567`, Zygor's `cast Teleport: Orgrimmar##3567`), or uses a hearthstone-type item, now shows
that spell's or item's icon: in the arrow's place for a step with no place to go (as a hearth's, N.guideStep.icon), by
the stop's name for one with a place (the stop's guideIcon, the arrow's label). The icon is the one the route's own
teleport leg shows (GPSFrame's G.UseTexture). A plain step, and a step that only names a teleport ("Train [Teleport:
Orgrimmar]"), stay as they were.
"""
import pytest

pytest.importorskip("lupa.lua51")

ORG_TEX = 135759  # (Teleport: Orgrimmar's icon, as RestedXP's own guide text has it)


def _game():
    from azerothgps.gameharness import start
    lua, ns = start()
    ns.Nav.FUN = False
    lua.execute("AGPS_PRINTS = {} AGPS_NS.Print = function(m) AGPS_PRINTS[#AGPS_PRINTS + 1] = m end")
    lua.execute(f"""
      AGPS_TEX = {{ [3567] = {ORG_TEX}, [818] = 135805 }}
      GetSpellTexture = function(id) return AGPS_TEX[id] or 134400 end
      AGPS_NAMES = {{ [3567] = "Teleport: Orgrimmar", [818] = "Basic Campfire" }}
      GetSpellInfo = function(id) return AGPS_NAMES[id] end
      GetItemIcon = function(id) if id == 18984 then return 133873 end return 134400 end
      AGPS_POS = {{ -14300, 400, 1 }}
      local px, py = AGPS_POS[1], AGPS_POS[2]
      AGPS_STEPS = {{}}
      for i = 1, 12 do AGPS_STEPS[i] = {{ index = i, active = true, elements = {{}} }} end
      -- (RestedXP's wx, wy: AzerothGPS's y, x)
      AGPS_STEPS[2].elements = {{ {{ tag = "turnin", questId = 1, text = "Talk to Skindle",
        wx = py + 10, wy = px + 10, instance = 1 }} }}
      -- (step 177 as seen: `.cast 3567 >> Cast |T135759:0|t[Teleport: Orgrimmar]`, its icon markup taken out first)
      AGPS_STEPS[3].elements = {{ {{ tag = "cast", ids = {{ 3567 }}, unit = "player",
        text = ">> Cast [Teleport: Orgrimmar]" }}, {{ tag = "zoneskip", text = "" }} }}
      AGPS_STEPS[4].elements = {{ {{ tag = "train", text = "Train [Teleport: Orgrimmar]" }} }}
      AGPS_STEPS[5].elements = {{ {{ tag = "cast", ids = {{ 818 }}, unit = "player", text = ">>Create a [Basic Campfire]" }} }}
      AGPS_STEPS[6].elements = {{ {{ tag = "use", activeItems = {{ [18984] = "" }},
        text = "Use [Dimensional Ripper - Everlook]" }} }}
      for i = 1, 12 do for _, f in ipairs(AGPS_STEPS[i].elements) do f.step = AGPS_STEPS[i] end end
      RXP = {{ currentGuide = {{ steps = AGPS_STEPS, name = "Booty Bay" }} }}
      RXPCData = {{ currentStep = 2 }}
      RXPG_ARROW = {{ element = AGPS_STEPS[2].elements[1] }}
      function AGPS_ON(i)
        RXPCData.currentStep = i
        local f = AGPS_STEPS[i].elements[1]
        if f and f.wx then RXPG_ARROW.element = f end
      end
    """)
    ns.CharDB().rxpFollow = False
    ns.RestedXP.Toggle()
    assert ns.RestedXP.On()
    return lua, ns


def _tick(lua, ns, secs=0.5):
    lua.execute(f"AGPS_T = AGPS_T + {secs}")
    ns.RestedXP.Tick()


def _redraw(lua):
    lua.execute("AGPS_T = AGPS_T + 1")
    af = lua.globals().AzerothGPSArrow
    af._scripts.OnUpdate(af, 1)


def test_a_cast_teleport_step_shows_the_spells_icon_in_the_arrows_place():
    lua, ns = _game()
    N = ns.Nav
    lua.execute("AGPS_ON(3)")
    _tick(lua, ns)
    assert N.dest is None and N.guideWaiting
    assert N.guideStep.text == "Cast [Teleport: Orgrimmar]"
    assert N.guideStep.icon == ORG_TEX
    # (the same icon the route's own teleport leg shows)
    assert ns.GPS.UseTexture(lua.eval("{ spell = 3567 }")) == ORG_TEX
    _redraw(lua)
    A = ns.Arrow
    assert "Cast [Teleport: Orgrimmar]" in str(A.line1._text or "")


def test_b_a_plain_step_is_unchanged():
    lua, ns = _game()
    N = ns.Nav
    # (a train step that names the teleport, and a cast that isn't one: text alone, as before)
    lua.execute("AGPS_ON(4)")
    _tick(lua, ns)
    assert N.guideStep.text == "Train [Teleport: Orgrimmar]"
    assert N.guideStep.icon is None
    lua.execute("AGPS_ON(5)")
    _tick(lua, ns)
    assert N.guideStep.icon is None
    # (the stop for a plain step with a place has no guide icon)
    lua.execute("AGPS_ON(2)")
    _tick(lua, ns)
    d = N.stops[1]
    assert d.rxp and d.guideIcon is None


def test_c_a_teleport_item_step_shows_the_items_icon():
    lua, ns = _game()
    N = ns.Nav
    lua.execute("AGPS_ON(6)")
    _tick(lua, ns)
    assert N.guideStep.icon == 133873


def test_d_a_stop_whose_step_casts_a_teleport_has_its_icon_by_the_name():
    lua, ns = _game()
    N = ns.Nav
    # (by id: RestedXP's `.cast`, Zygor's cast goal)
    assert N.GuideCastIcon(3567, None, None) == ORG_TEX
    assert N.GuideCastIcon(818, None, None) is None  # (not a teleport)
    # (by the text alone: Polestar's, Questify's and the other guides' steps)
    assert N.GuideCastIcon(None, None, "Cast Teleport: Orgrimmar") == ORG_TEX
    assert N.GuideCastIcon(None, None, "|cRXP_WARN_Cast|r |T135759:0|t[Teleport: Orgrimmar]") == ORG_TEX
    assert N.GuideCastIcon(None, None, "Train [Teleport: Orgrimmar]") is None
    assert N.GuideCastIcon(None, None, "Talk to Skindle") is None
    # (a guide's stop put in with a step that casts it: the icon kept on the stop, shown on the arrow's label)
    lua.execute("""
      AGPS_NS.Nav.Clear()
      AGPS_NS.Nav.InsertStop({ x = AGPS_POS[1] + 40, y = AGPS_POS[2], cont = 1, name = "Cast Teleport: Orgrimmar",
        polestar = "k1", guideStep = "9" }, 1, true)
    """)
    d = N.stops[1]
    assert d.guideIcon == ORG_TEX
    lua.execute("""
      AGPS_NS.Nav.Clear()
      AGPS_NS.Nav.InsertStop({ x = AGPS_POS[1] + 40, y = AGPS_POS[2], cont = 1, name = "Talk to Skindle",
        polestar = "k2", guideStep = "10" }, 1, true)
    """)
    assert N.stops[1].guideIcon is None


def test_e_the_arrows_label_shows_the_stops_teleport_icon():
    lua, ns = _game()
    N = ns.Nav
    lua.execute("""
      AGPS_NS.Nav.Clear()
      AGPS_NS.Nav.InsertStop({ x = AGPS_POS[1] + 40, y = AGPS_POS[2], cont = 1, name = "Cast Teleport: Orgrimmar",
        polestar = "k1", guideStep = "9" }, 1, true)
    """)
    assert N.stops[1].guideIcon == ORG_TEX
    label = str(ns.Arrow.StopLabel(N.stops[1], 1))
    assert "|T%d:" % ORG_TEX in label and label.endswith("Cast Teleport: Orgrimmar"), label
    # (a plain stop's label as before: its marker and name alone)
    lua.execute("""
      AGPS_NS.Nav.Clear()
      AGPS_NS.Nav.InsertStop({ x = AGPS_POS[1] + 40, y = AGPS_POS[2], cont = 1, name = "Talk to Skindle",
        polestar = "k2", guideStep = "10" }, 1, true)
    """)
    label = str(ns.Arrow.StopLabel(N.stops[1], 1))
    assert label.count("|T") == 1 and label.endswith("Talk to Skindle"), label
