"""Item 280 extended (Kooki3z 2026-12-11, yes to "any spell or item a guide step casts or uses shows its icon, not
only teleports"): a campfire cast, a quest item used, a spell used (RestedXP's `.cast`, `.use`, `.usespell`; Zygor's
cast and use goals) show that spell's or item's icon with the step, and the text-only guides' steps (Polestar,
Questify, ...) where the text says to cast or use a spell or item the game knows by name, or puts its icon by it.
Teleports still show the route's own leg icon (G.UseTexture). Plain steps, and steps that only name a spell ("Train
[Teleport: Orgrimmar]"), stay as they were.
"""
import pytest

pytest.importorskip("lupa.lua51")

ORG_TEX, FIRE_TEX, GHOST_TEX, ARMOR_TEX, BOTTLE_TEX = 135759, 135805, 133878, 135843, 134712


def _game():
    from azerothgps.gameharness import start
    lua, ns = start()
    ns.Nav.FUN = False
    lua.execute("AGPS_PRINTS = {} AGPS_NS.Print = function(m) AGPS_PRINTS[#AGPS_PRINTS + 1] = m end")
    lua.execute(f"""
      AGPS_TEX = {{ [3567] = {ORG_TEX}, [818] = {FIRE_TEX}, [168] = {ARMOR_TEX}, ["Frost Armor"] = {ARMOR_TEX} }}
      GetSpellTexture = function(id) return AGPS_TEX[id] or 134400 end
      AGPS_NAMES = {{ [3567] = "Teleport: Orgrimmar", [818] = "Basic Campfire", [168] = "Frost Armor" }}
      GetSpellInfo = function(id) return AGPS_NAMES[id] end
      AGPS_ITEMS = {{ [22115] = {GHOST_TEX} }}
      GetItemIcon = function(id) return AGPS_ITEMS[id] or 134400 end
      GetItemInfo = function(name)
        if name == "Empty Bottle" then return name, nil, 1, 1, 1, "Quest", "Quest", 1, "", {BOTTLE_TEX} end
        return nil
      end
      AGPS_POS = {{ -14300, 400, 1 }}
      local px, py = AGPS_POS[1], AGPS_POS[2]
      AGPS_STEPS = {{}}
      for i = 1, 12 do AGPS_STEPS[i] = {{ index = i, active = true, elements = {{}} }} end
      -- (RestedXP's wx, wy: AzerothGPS's y, x)
      AGPS_STEPS[2].elements = {{ {{ tag = "turnin", questId = 1, text = "Talk to Skindle",
        wx = py + 10, wy = px + 10, instance = 1 }} }}
      AGPS_STEPS[3].elements = {{ {{ tag = "cast", ids = {{ 818 }}, unit = "player",
        text = ">>|cRXP_WARN_Create a|r |T135805:0|t[Basic Campfire]" }} }}
      -- (a quest item used at a place)
      AGPS_STEPS[4].elements = {{ {{ tag = "use", activeItems = {{ [22115] = "" }},
        text = ">>|cRXP_WARN_Use the|r [Extra-Dimensional Ghost Revealer] on the ghosts",
        wx = py + 30, wy = px + 30, instance = 1 }} }}
      AGPS_STEPS[5].elements = {{ {{ tag = "usespell", activeItems = {{ [168] = "" }}, text = "Cast Frost Armor" }} }}
      AGPS_STEPS[6].elements = {{ {{ tag = "train", text = "Train [Teleport: Orgrimmar]" }} }}
      for i = 1, 12 do for _, f in ipairs(AGPS_STEPS[i].elements) do f.step = AGPS_STEPS[i] end end
      RXP = {{ currentGuide = {{ steps = AGPS_STEPS, name = "Test" }} }}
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


def test_a_restedxp_cast_and_usespell_steps_show_their_spells_icon():
    lua, ns = _game()
    N = ns.Nav
    lua.execute("AGPS_ON(3)")
    _tick(lua, ns)
    assert N.guideStep.icon == FIRE_TEX
    lua.execute("AGPS_ON(5)")
    _tick(lua, ns)
    assert N.guideStep.icon == ARMOR_TEX


def test_b_a_quest_item_step_with_a_place_has_the_items_icon_on_its_stop():
    lua, ns = _game()
    N = ns.Nav
    lua.execute("AGPS_ON(4)")
    _tick(lua, ns)
    d = N.stops[1]
    assert d.rxp and d.guideIcon == GHOST_TEX
    label = str(ns.Arrow.StopLabel(d, 1))
    assert "|T%d:" % GHOST_TEX in label, label


def test_c_plain_and_train_steps_are_unchanged():
    lua, ns = _game()
    N = ns.Nav
    lua.execute("AGPS_ON(6)")
    _tick(lua, ns)
    assert N.guideStep.text == "Train [Teleport: Orgrimmar]" and N.guideStep.icon is None
    lua.execute("AGPS_ON(2)")
    _tick(lua, ns)
    d = N.stops[1]
    assert d.rxp and d.guideIcon is None
    assert str(ns.Arrow.StopLabel(d, 1)).count("|T") == 1


def test_d_zygor_cast_and_use_goals():
    lua, ns = _game()
    Z = ns.Zygor
    c = Z.Cast(lua.eval('{ goals = { { action = "talk" }, { action = "cast", castspellid = 818 } } }'))
    assert c.spell == 818 and ns.Nav.GuideCastIcon(c.spell, c.item, None) == FIRE_TEX
    c = Z.Cast(lua.eval('{ goals = { { action = "use", itemid = 22115 } } }'))
    assert c.item == 22115 and ns.Nav.GuideCastIcon(c.spell, c.item, None) == GHOST_TEX
    assert Z.Cast(lua.eval('{ goals = { { action = "talk" } } }')) is None


def test_e_text_only_guides_by_the_name_the_game_knows():
    lua, ns = _game()
    N = ns.Nav
    # (a spell the character has, by its name)
    assert N.GuideCastIcon(None, None, "Cast Frost Armor") == ARMOR_TEX
    # (an item the game has seen, bracketed, and the words after the verb)
    assert N.GuideCastIcon(None, None, "Use the [Empty Bottle] at the well") == BOTTLE_TEX
    assert N.GuideCastIcon(None, None, "Use Empty Bottle on the well") == BOTTLE_TEX
    # (the guide's own icon by the name)
    assert N.GuideCastIcon(None, None, "Use |T133878:0|t[Some Quest Thing]") == 133878
    # (a teleport: the route's leg's icon)
    assert N.GuideCastIcon(None, None, "Cast Teleport: Orgrimmar") == ORG_TEX == ns.GPS.UseTexture(
        lua.eval("{ spell = 3567 }"))
    # (unknown, no verb, or only named: nothing)
    assert N.GuideCastIcon(None, None, "Use [Nothing Known]") is None
    assert N.GuideCastIcon(None, None, "Train [Frost Armor]") is None
    assert N.GuideCastIcon(None, None, "Talk to Skindle") is None
    # (a text-only guide's stop: its icon on the stop)
    lua.execute("""
      AGPS_NS.Nav.Clear()
      AGPS_NS.Nav.InsertStop({ x = AGPS_POS[1] + 40, y = AGPS_POS[2], cont = 1, name = "Use the [Empty Bottle] at the well",
        questify = "k1", guideStep = "9" }, 1, true)
    """)
    assert N.stops[1].guideIcon == BOTTLE_TEX
