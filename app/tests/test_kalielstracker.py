"""Kaliel's Tracker (1.4.10, item 13, Kooki3z 2026-12-07: "Guide/tracker bridges for Guidelime, Dugi and Kaliel's
Tracker"): it replaces the game's objective tracker, whose menu has our Route Here, with its own; its quest menu's signal
for other addons ("!KalielsTracker.CONTEXT_MENU_UPDATE" in the game's EventRegistry: info, kind, questID) gets Route Here
too, after one shared separator, going the way the game's menus do (G.RouteToQuest). Registered only with Kaliel's
Tracker loaded; never with the controller UI on. The whole addon (gameharness) with stand-ins for Kaliel's dropdown
and the registry."""
import pytest

pytest.importorskip("lupa.lua51")


def _game(loaded=True):
    from azerothgps.gameharness import start
    lua, ns = start()
    lua.execute("""
      AGPS_KT = { loaded = %s, menu = {}, cbs = {}, routed = {} }
      C_AddOns = C_AddOns or {}
      local was = C_AddOns.IsAddOnLoaded
      C_AddOns.IsAddOnLoaded = function(n) if n == "!KalielsTracker" then return AGPS_KT.loaded end
        return was and was(n) end
      EventRegistry = { RegisterCallback = function(self, ev, fn, owner) AGPS_KT.cbs[ev] = { fn, owner } end }
      MSA_DROPDOWNMENU_MENU_LEVEL = 1
      MSA_DropDownMenu_CreateInfo = function() return {} end
      MSA_DropDownMenu_AddButton = function(info, level) AGPS_KT.menu[#AGPS_KT.menu + 1] = info end
      MSA_DropDownMenu_AddSeparator = function(level) AGPS_KT.menu[#AGPS_KT.menu + 1] = "-" end
      AGPS_NS.GPS.RouteToQuest = function(q) AGPS_KT.routed[#AGPS_KT.routed + 1] = q return true end
    """ % ("true" if loaded else "false"))
    return lua, ns


def _open_menu(lua, kind="quest", q=26, info="AGPS_INFO"):
    lua.execute(f"""
      AGPS_KT.menu = {{}}
      local cb = AGPS_KT.cbs["!KalielsTracker.CONTEXT_MENU_UPDATE"]
      if cb then cb[1](cb[2], {info}, "{kind}", {q}) end
    """)
    return lua.eval("AGPS_KT.menu")


def test_route_here_in_kaliels_quest_menu():
    lua, ns = _game()
    K = ns.KalielsTracker
    assert K.Register() and K.Register()  # (once)
    lua.execute("AGPS_INFO = {}")
    menu = _open_menu(lua)
    assert menu[1] == "-" and str(menu[2].text) == "Route Here" and menu[2].notCheckable
    lua.execute("AGPS_KT.menu[2].func()")
    assert list(lua.eval("AGPS_KT.routed").values()) == [26]
    # (another extension already put the separator: none of ours)
    lua.execute("AGPS_INFO = { KTmenuExtended = true }")
    menu = _open_menu(lua)
    assert len(menu) == 1 and str(menu[1].text) == "Route Here"
    # (a profession recipe's menu, no quest: nothing)
    assert len(_open_menu(lua, kind="recipe")) == 0
    assert len(_open_menu(lua, q="nil")) == 0


def test_nothing_without_kaliels_tracker_or_its_menu_functions():
    lua, ns = _game(loaded=False)
    assert not ns.KalielsTracker.Register()
    assert lua.eval("next(AGPS_KT.cbs)") is None
    lua, ns = _game()
    lua.execute("EventRegistry = nil")
    assert not ns.KalielsTracker.Register()
    # (its dropdown's functions gone: the menu opens without ours, no error)
    lua, ns = _game()
    ns.KalielsTracker.Register()
    lua.execute("MSA_DropDownMenu_CreateInfo = nil MSA_DropDownMenu_AddSeparator = nil AGPS_INFO = {}")
    assert len(_open_menu(lua)) == 0


def test_not_with_the_controller_ui_on():
    lua, ns = _game()
    ns.KalielsTracker.Register()
    lua.execute("AGPS_NS.GPS.ControllerUI = function() return true end AGPS_INFO = {}")
    assert len(_open_menu(lua)) == 0


def test_registered_a_frame_after_it_loads():
    lua, ns = _game()
    K = ns.KalielsTracker
    assert not K.registered  # (not loaded at our login in this stand-in's start: C_Timer.After waits)
    lua.execute("AGPS_KT.after = {} C_Timer.After = function(s, f) AGPS_KT.after[#AGPS_KT.after + 1] = f end")
    fire = lua.eval("AGPS_FIRE")
    fire("ADDON_LOADED", "SomethingElse")
    assert lua.eval("#AGPS_KT.after") == 0
    fire("ADDON_LOADED", "!KalielsTracker")
    assert lua.eval("#AGPS_KT.after") == 1 and not K.registered  # (a frame later: after its own handlers)
    lua.execute("AGPS_KT.after[1]()")
    assert K.registered
    assert lua.eval("AGPS_KT.cbs['!KalielsTracker.CONTEXT_MENU_UPDATE'] ~= nil")
