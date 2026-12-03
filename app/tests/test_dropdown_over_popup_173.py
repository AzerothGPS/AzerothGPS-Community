"""Dropdown lists over the popup they open from (1.4.5, item 173, Kooki3z 2026-12-01, a screenshot: the Search Button
popup's Where list opened behind it, only its last two choices peeking out under it). A popup lifted over the
opened-out map (ns.LiftPopup: FULLSCREEN_DIALOG, raised) took the list's own layer; now each list goes over the window
it opens from (ns.ListOver): our own list (PadOptions' PO.OpenList, also outside Options now) and the game's menu
(ns.MenuOver, on its OnMenuOpen event or the menu description's acquired callback)."""

import pytest

pytest.importorskip("lupa.lua51")

ORDER = {"BACKGROUND": 1, "LOW": 2, "MEDIUM": 3, "HIGH": 4, "DIALOG": 5, "FULLSCREEN": 6, "FULLSCREEN_DIALOG": 7,
         "TOOLTIP": 8}


@pytest.fixture(scope="module")
def game():
    from azerothgps.gameharness import start
    lua, ns = start()
    return lua, ns


def _lifted(lua, ns, f, level=300):
    f.SetFrameStrata(f, "FULLSCREEN_DIALOG")
    lua.execute("local f = ... f.GetFrameLevel = function() return %d end" % level)  # (raised over the map)
    return f


def test_our_list_opens_over_the_search_button_popup_lifted_over_the_map(game):
    lua, ns = game
    f = ns.Searches.Edit(None)
    try:
        f.SetFrameStrata(f, "FULLSCREEN_DIALOG")
        lua.globals().AGPS_TMP = f
        lua.execute("AGPS_TMP.GetFrameLevel = function() return 300 end")
        own = f.placeDD.own or f.placeDD
        PO = ns.Pad.Opt
        assert PO.OpenList(own) is not False  # (opens without Options open)
        lst = PO.list
        assert lst._shown
        assert ORDER[str(lst._strata)] >= ORDER["FULLSCREEN_DIALOG"]
        assert lst._level > 300  # (over the raised popup)
        PO.CloseList()
    finally:
        f.Hide(f)


def test_a_list_from_a_plain_window_keeps_its_old_layer(game):
    lua, ns = game
    lst = lua.eval("CreateFrame('Frame', nil, UIParent)")
    win = lua.eval("CreateFrame('Frame', nil, UIParent)")
    win.SetFrameStrata(win, "DIALOG")
    btn = lua.eval("function(p) return CreateFrame('Button', nil, p) end")(win)
    assert ns.ListOver(lst, btn)
    assert str(lst._strata) == "FULLSCREEN_DIALOG" and lst._level == 40


def test_the_game_s_menu_is_lifted_over_its_popup_when_it_opens(game):
    lua, ns = game
    lua.execute("""
      AGPS_CB = nil
      DropdownButtonMixin = DropdownButtonMixin or { Event = { OnMenuOpen = "OnMenuOpen" } }
      AGPS_WIN = CreateFrame("Frame", nil, UIParent)
      AGPS_WIN:SetFrameStrata("FULLSCREEN_DIALOG")
      AGPS_WIN.GetFrameLevel = function() return 500 end
      AGPS_DD = CreateFrame("Button", nil, AGPS_WIN)
      AGPS_DD.RegisterCallback = function(self, ev, fn, owner) AGPS_CB = { ev = ev, fn = fn } end
      AGPS_MENU = CreateFrame("Frame", nil, UIParent)
      AGPS_MENU:SetFrameStrata("FULLSCREEN_DIALOG")
      AGPS_DD.menu = AGPS_MENU
      AGPS_NS.MenuOver(AGPS_DD)
      AGPS_CB.fn(nil, AGPS_DD)
    """)
    menu = lua.eval("AGPS_MENU")
    assert str(lua.eval("AGPS_CB.ev")) == "OnMenuOpen"
    assert str(menu._strata) == "FULLSCREEN_DIALOG" and menu._level > 500
    # (by the menu description's acquired callback too)
    lua.execute("""
      AGPS_ROOT = { AddMenuAcquiredCallback = function(self, fn) AGPS_ACQ = fn end }
      AGPS_NS.MenuOver(AGPS_DD, AGPS_ROOT)
      AGPS_MENU2 = CreateFrame("Frame", nil, UIParent)
      AGPS_ACQ(AGPS_MENU2)
    """)
    assert lua.eval("AGPS_MENU2")._level > 500

