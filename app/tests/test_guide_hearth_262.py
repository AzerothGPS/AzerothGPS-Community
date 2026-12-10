"""Item 262 (Kooki3z 2026-12-09): RestedXP's 28-30 Thousand Needles guide on step 107 "Hearth to Freewind Post" (106,
"Talk to Tatternack", done), and AzerothGPS still routed "Talk to Tatternack 16 yd": RestedXP's arrow keeps the last
step's waypoint when the step it's on has none (a hearth, a train, a create, a use-item, a "fly to"). Now the step
RestedXP is on (RXPCData.currentStep) is what counts: a waypoint left on a step before it is stale, and a step with no
place is said as itself (Nav's N.GuideNoPlace, shared by every guide's route): a hearth as "Use your Hearthstone (to
Freewind Post)" with its icon (no button: nothing protected from the guide's look, item 263), on its cooldown the route
to where it lands, after it the guide's next step with a place; "Fly to X" the route to X's flight master; a train or
create step its text, no route.
"""
import pytest

pytest.importorskip("lupa.lua51")


def _game():
    from azerothgps.gameharness import start
    lua, ns = start()
    ns.Nav.FUN = False
    lua.execute("AGPS_PRINTS = {} AGPS_NS.Print = function(m) AGPS_PRINTS[#AGPS_PRINTS + 1] = m end")
    lua.execute("""
      GetBindLocation = function() return "Freewind Post" end
      AGPS_HOME = AGPS_NS.Teleports.Place("Freewind Post")
      assert(AGPS_HOME and AGPS_HOME.cont == 1, "Freewind Post not found")
      -- (the player 1000 yd off Freewind Post, in Thousand Needles)
      AGPS_POS = { AGPS_HOME.x + 1000, AGPS_HOME.y, 1 }
      AGPS_HS_READY, AGPS_HS_ITEM = true, 6948
      AGPS_NS.Teleports.Hearthstone = function() return AGPS_HS_ITEM, AGPS_HS_READY end
      AGPS_NS.Teleports.CooldownLeft = function() return 1500 end
      local px, py = AGPS_POS[1], AGPS_POS[2]
      AGPS_STEPS = {}
      for i = 1, 110 do AGPS_STEPS[i] = { index = i, active = true, elements = {} } end
      -- (RestedXP's wx, wy: AzerothGPS's y, x)
      AGPS_STEPS[103].elements = { { tag = "create", text = "Create [Heavy Wool Bandage] until your skill is 150" } }
      AGPS_STEPS[104].elements = { { tag = "train", text = "Train [Silk Bandage]" } }
      AGPS_STEPS[105].elements = { { tag = "fly", text = "Fly to Camp Taurajo" } }
      AGPS_STEPS[106].elements = { { tag = "turnin", questId = 1, text = "Turn in A New Ore Sample",
        wx = py + 10, wy = px + 10, instance = 1 } }
      AGPS_STEPS[107].elements = { { tag = "hs", text = "Hearth to Freewind Post" } }
      AGPS_STEPS[108].elements = { { tag = "turnin", questId = 2, text = "Talk to Omusa",
        wx = AGPS_HOME.y + 15, wy = AGPS_HOME.x + 15, instance = 1 } }
      for i = 1, 110 do for _, f in ipairs(AGPS_STEPS[i].elements) do f.step = AGPS_STEPS[i] end end
      RXP = { currentGuide = { steps = AGPS_STEPS, name = "28-30 Thousand Needles" } }
      RXPCData = { currentStep = 106 }
      RXPG_ARROW = { element = AGPS_STEPS[106].elements[1] }
      function AGPS_ON(i)
        -- (RestedXP moves on: the arrow's element stays the last step's that had a waypoint, as seen in the game)
        RXPCData.currentStep = i
        local f = AGPS_STEPS[i].elements[1]
        if f and f.wx then RXPG_ARROW.element = f end
      end
    """)
    ns.CharDB().rxpFollow = False
    X = ns.RestedXP
    X.Toggle()
    assert X.On()
    return lua, ns


def _tick(lua, ns, secs=0.5):
    lua.execute(f"AGPS_T = AGPS_T + {secs}")
    ns.RestedXP.Tick()


def _rxp_stops(ns):
    return [(str(d.rxp), str(d.name)) for d in ns.Nav.stops.values() if d.rxp]


def _status(lua):
    return lua.eval("AGPS_NS.Nav.Status(AGPS_POS[1], AGPS_POS[2], AGPS_POS[3])")


def test_a_hearth_step_drops_the_old_target_and_says_use_your_hearthstone():
    lua, ns = _game()
    N = ns.Nav
    assert [k.split(":")[0] for k, _ in _rxp_stops(ns)] == ["106"]  # (Talk to Tatternack)
    lua.execute("AGPS_ON(107)")
    _tick(lua, ns)
    assert _rxp_stops(ns) == []  # (Tatternack's stop gone: never kept for a step with no place)
    assert N.dest is None and N.guideWaiting
    assert N.guideStep.text == "Use your Hearthstone (to Freewind Post)"
    assert N.guideStep.icon == N.GUIDE_HEARTH_ICON
    assert "Use your Hearthstone (to Freewind Post)" in _status(lua)
    # (the arrow's panel says it too, the hearthstone's icon in the arrow's place: a picture, not a button)
    lua.execute("AGPS_T = AGPS_T + 1")
    af = lua.globals().AzerothGPSArrow
    af._scripts.OnUpdate(af, 1)
    assert "Use your Hearthstone (to Freewind Post)" in str(ns.Arrow.line1._text or "")
    # (said again each look, no route put in meanwhile)
    _tick(lua, ns)
    assert _rxp_stops(ns) == [] and N.guideStep.text == "Use your Hearthstone (to Freewind Post)"


def test_b_on_its_cooldown_the_route_goes_to_where_it_lands():
    lua, ns = _game()
    lua.execute("AGPS_HS_READY = false AGPS_ON(107)")
    _tick(lua, ns)
    stops = _rxp_stops(ns)
    assert len(stops) == 1 and stops[0][0] == "hearth:107", stops
    assert stops[0][1] == "Hearthstone ready in 25 min: going to Freewind Post"
    d = ns.Nav.stops[1]
    home = lua.eval("AGPS_HOME")
    assert d.cont == 1 and (d.x - home.x) ** 2 + (d.y - home.y) ** 2 < 100 ** 2
    # (none in the bags: the same way there)
    lua.execute("AGPS_HS_ITEM = nil")
    _tick(lua, ns)
    assert _rxp_stops(ns) == [("hearth:107", "No Hearthstone in your bags: going to Freewind Post")]


def test_c_after_the_hearth_the_next_step_with_a_place():
    lua, ns = _game()
    lua.execute("AGPS_ON(107)")
    _tick(lua, ns)
    assert _rxp_stops(ns) == []
    # (the hearth taken: a loading screen, the player at the inn; RestedXP not moved on yet)
    lua.execute("AGPS_POS = { AGPS_HOME.x + 5, AGPS_HOME.y + 5, 1 }")
    _tick(lua, ns)
    stops = _rxp_stops(ns)
    assert len(stops) == 1 and stops[0][0].startswith("108:"), stops
    assert "Omusa" in stops[0][1]
    assert ns.Nav.guideStep is None
    # (RestedXP moves on to it itself: the same stop, kept)
    lua.execute("AGPS_ON(108)")
    _tick(lua, ns)
    assert len(_rxp_stops(ns)) == 1 and _rxp_stops(ns)[0][0] == stops[0][0]


def test_c_restedxp_moving_on_after_the_zone_change():
    lua, ns = _game()
    lua.execute("AGPS_ON(107)")
    _tick(lua, ns)
    lua.execute("AGPS_ON(108)")  # (RestedXP checked the hearth off itself, PLAYER_ENTERING_WORLD)
    _tick(lua, ns)
    stops = _rxp_stops(ns)
    assert len(stops) == 1 and stops[0][0].startswith("108:") and "Omusa" in stops[0][1], stops


def test_d_train_and_create_steps_show_their_text_with_no_stale_route():
    lua, ns = _game()
    N = ns.Nav
    # (the case seen: RestedXP on to a train step, the arrow's element a step before)
    lua.execute("""
      AGPS_STEPS[109].elements = { { tag = "train", text = "Train [Silk Bandage]" } }
      AGPS_STEPS[109].elements[1].step = AGPS_STEPS[109]
      AGPS_ON(109)
    """)
    _tick(lua, ns)
    assert _rxp_stops(ns) == []
    assert N.dest is None and N.guideStep.text == "Train [Silk Bandage]" and N.guideStep.icon is None
    assert "Train [Silk Bandage]" in _status(lua)
    lua.execute("""
      AGPS_STEPS[110].elements = { { tag = "create", text = "Create [Heavy Wool Bandage]" } }
      AGPS_STEPS[110].elements[1].step = AGPS_STEPS[110]
      AGPS_ON(110)
    """)
    _tick(lua, ns)
    assert _rxp_stops(ns) == [] and N.guideStep.text == "Create [Heavy Wool Bandage]"


def test_e_fly_to_routes_to_its_flight_master():
    lua, ns = _game()
    fm = ns.Nav.FlightMasterNamed("Camp Taurajo")
    assert fm and fm.cont == 1
    lua.execute("""
      AGPS_STEPS[109].elements = { { tag = "fly", text = "Fly to Camp Taurajo" } }
      AGPS_STEPS[109].elements[1].step = AGPS_STEPS[109]
      AGPS_ON(109)
    """)
    _tick(lua, ns)
    stops = _rxp_stops(ns)
    assert stops == [("fly:109:Camp Taurajo", "Fly to Camp Taurajo")], stops
    d = ns.Nav.stops[1]
    assert (d.x - fm.x) ** 2 + (d.y - fm.y) ** 2 < 60 ** 2


def test_f_a_completewith_step_before_the_current_one_isnt_stale():
    lua, ns = _game()
    lua.execute("AGPS_STEPS[106].completewith = 'Omusa' RXPCData.currentStep = 107")
    _tick(lua, ns)
    assert [k.split(":")[0] for k, _ in _rxp_stops(ns)] == ["106"]


def test_g_zygor_hearth_step_through_the_shared_path():
    lua, ns = _game()
    N = ns.Nav
    ns.RestedXP.Toggle()  # (off)
    lua.execute("""
      ZygorGuidesViewer = { Pointer = {}, CurrentStep = { num = 7, parentGuide = { title = "Thousand Needles" },
        goals = { { action = "hearth", param = "Freewind Post" } } } }
    """)
    Z = ns.Zygor
    ns.CharDB().zygorFollow = False
    Z.Toggle()
    assert Z.On()
    Z.Tick()
    assert [d for d in N.stops.values() if d.zygor] == []
    assert N.guideStep.text == "Use your Hearthstone (to Freewind Post)"
    lua.execute("AGPS_HS_READY = false")
    Z.Tick()
    assert [str(d.name) for d in N.stops.values() if d.zygor] == ["Hearthstone ready in 25 min: going to Freewind Post"]


def test_no_protected_call_from_the_guides_look():
    # (item 263: a guide's look never uses an item nor touches a secure button)
    lua, ns = _game()
    lua.execute("""
      AGPS_PROT = {}
      for _, f in ipairs({ "UseItemByName", "CastSpellByName", "UseContainerItem" }) do
        _G[f] = function() AGPS_PROT[#AGPS_PROT + 1] = f end
      end
      AGPS_ON(107)
    """)
    _tick(lua, ns)
    lua.execute("AGPS_HS_READY = false")
    _tick(lua, ns)
    assert len(lua.eval("AGPS_PROT")) == 0
