"""The Shopping List window (1.4.10, Kooki3z 2026-12-08): the list edited in a popup like Find Herbs and Ore's, opened
by Options' Edit List, the Shopping List button's Shift-click (the controller's Select), its right-click flyout's Edit
List and /agps shop. On the Options page the list's 20 empty rows had pushed the search and the suggestions two screens
down: "nothing is below it"."""
import pytest

from azerothgps.gameharness import start

WATER = 159  # Refreshing Spring Water


@pytest.fixture(scope="module")
def game():
    lua, ns = start(shopping=True)  # (the Shopping List held for 1.4.11 behind its gate, item 264: tested on)
    yield lua, ns


@pytest.fixture
def sh(game):
    lua, ns = game
    Sh = ns.Shopping
    Sh.Clear()
    lua.execute("UnitClass = function() return 'Mage', 'MAGE' end; IsShiftKeyDown = function() return false end")
    yield lua, ns, Sh
    Sh.Clear()
    lua.execute("UnitClass = function() return 'Warrior', 'WARRIOR' end; IsShiftKeyDown = function() return false end")
    if Sh.window:
        Sh.window.Hide(Sh.window)


def _y(w):
    return w._pt[3]


def test_routing_has_a_shopping_list_section_with_edit_list_and_no_list_of_its_own(sh):
    lua, ns, Sh = sh
    O = ns.Options
    assert "Shopping" not in list(O.PAGE_ORDER.values()) and O.PAGE_ALIASES["Shopping"] == "Routing"
    assert O.ShowSettingsAt("Routing", "Shopping list") is not False
    O.Refresh()
    edit = Sh.optEdit
    assert edit._shown is True
    # (within the page's height, a row of the page's own: the controller's rows, PadOptions' padY)
    bar = lua.eval("function(w) return w:GetParent() end")(edit)
    p = O.pages["Routing"]
    assert -_y(bar) + 30 <= p.child._h, (_y(bar), p.child._h)
    assert bar.padY is not None
    # the last section of Routing, foldable as the others; the Options search finds it
    sp = O.search.pages[p.index]
    rows = list(sp.rows.values())
    heads = [r for r in rows if r.header]
    last = heads[-1]
    assert str(last.w._text) == "Shopping list" and last.foldButton
    eq = lua.eval("function(a, b) return a == b end")
    assert any(eq(r.w, bar) for r in rows[rows.index(last):])
    try:
        last.foldButton._scripts["OnClick"](last.foldButton)
        assert bar._shown is False
        O.Search("edit list")
        assert bar._shown is True
    finally:
        O.Search("")
        ns.db.optFold = None
        O.ApplyFolds(sp)
    assert "empty" in str(Sh.optCount._text)
    edit._scripts.OnClick(edit, "LeftButton")
    assert Sh.window._shown is True
    lua.execute("AzerothGPSOptions:Hide()")


def test_an_empty_list_shows_the_search_box_and_suggestions_in_the_window(sh):
    lua, ns, Sh = sh
    f = Sh.ShowWindow()
    P = Sh.ui
    assert f._shown and P.empty._shown is True
    # the box and the suggestions inside the window's height, shown
    for w in (P.box, P.sug):
        assert w._shown is not False
        assert -_y(w) < f._h, (w, _y(w), f._h)
    shown = [b for b in (P.sugButtons[i] for i in range(1, len(P.sugButtons) + 1)) if b._shown]
    assert shown, "no suggestions on an empty list"
    # a suggestion clicked goes on the list
    shown[0]._scripts.OnClick(shown[0], "LeftButton")
    assert len(Sh.List()) == 1


def test_the_search_finds_vendor_items_and_a_click_adds_one(sh):
    lua, ns, Sh = sh
    f = Sh.ShowWindow()
    P = Sh.ui
    f.PadSetText("spring water")
    r = P.results[1]
    assert r._shown is True and int(r.id) == WATER
    assert f.PadCount() >= 1
    # the keyboard's (and the controller's) Down then Enter: the first result added
    f.PadArrow("DOWN")
    assert r.sel._shown is True
    f.PadPick()
    assert int(Sh.List()[1].id) == WATER
    assert "On your list" in str(r.add._text)


def test_a_long_list_scrolls_with_the_mouse_wheel(sh):
    lua, ns, Sh = sh
    ids = [int(x) for x in lua.eval("""(function()
      local out = {}
      for id in pairs(AGPS_NS.GPS.VendorIndex().sellers) do
        if #out < 12 and AGPS_NS.Shopping.Buyable(id) then out[#out + 1] = id end
      end
      return out end)()""").values()]
    for i in ids:
        Sh.Add(i)
    n = len(Sh.List())
    assert n > Sh.WIN_ROWS
    Sh.ShowWindow()
    P = Sh.ui
    assert "more" in str(P.more._text)
    P.host._scripts.OnMouseWheel(P.host, -1)
    assert P.offset == 1 and P.rows[1].key == Sh.Key(Sh.List()[2])
    P.host._scripts.OnMouseWheel(P.host, -50)
    assert P.offset == n - Sh.WIN_ROWS and str(P.more._text) == ""


def test_shift_click_on_the_button_opens_the_window_and_a_plain_click_doesnt(sh):
    lua, ns, Sh = sh
    calls = lua.eval("{0}")
    lua.globals().AGPS_SHOP_CALLS = calls
    lua.execute("AGPS_SHOP_RC = AGPS_NS.Shopping.RouteClick; AGPS_NS.Shopping.RouteClick = function() AGPS_SHOP_CALLS[1] = AGPS_SHOP_CALLS[1] + 1 end")
    try:
        Sh.ButtonClick()
        assert calls[1] == 1 and not (Sh.window and Sh.window._shown)  # (not made yet: run on its own)
        lua.execute("IsShiftKeyDown = function() return true end")
        Sh.ButtonClick()
        assert calls[1] == 1 and Sh.window._shown is True
    finally:
        lua.execute("AGPS_NS.Shopping.RouteClick = AGPS_SHOP_RC")
    assert "Shift-click: edit your list." in Sh.ButtonTip()


def test_the_controllers_select_on_the_button_opens_the_window(sh):
    lua, ns, Sh = sh
    G = ns.GPS
    b = lua.eval("CreateFrame('Button')")
    b.agpsMenuId = "shopList"
    ns.Pad.focus = b
    try:
        taken = ns.Pad.MenuRun(lua.eval("{ click = true }"), True)
        assert taken is True and Sh.window._shown is True
    finally:
        ns.Pad.focus = None
    assert G.MENU_ALT_CLICK.shopList is not None


def test_the_flyout_has_edit_list_and_it_opens_the_window(sh):
    lua, ns, Sh = sh
    G = ns.GPS
    d = G.MENU_FLYOUTS.shopList
    assert "Edit List" in str(d.action.label)
    r = lua.eval("{ run = AGPS_NS.GPS.MENU_FLYOUTS.shopList.action.run }")
    G.FlyoutLink(r)
    assert Sh.window._shown is True


def test_agps_shop_opens_and_closes_the_window(sh):
    lua, ns, Sh = sh
    lua.execute("SlashCmdList.AZEROTHGPS('shop')")
    assert Sh.window._shown is True
    lua.execute("SlashCmdList.AZEROTHGPS('shop')")
    assert Sh.window._shown is False


def test_the_window_is_a_popup_with_the_corner_logo_and_a_controller_target(sh):
    lua, ns, Sh = sh
    f = Sh.ShowWindow()
    assert f.SetWindowTitle is not None and f.top is not None  # (ns.Window: the map window's frame and logo)
    assert lua.eval("""function(f)
      for _, c in ipairs(AGPS_NS.PadKeys.Candidates()) do if c == f then return true end end
      return false end""")(f) is True
    assert len([b for b in f.PadButtons().values()]) > 0


def test_the_window_opens_in_world_map_mode_too(sh):
    lua, ns, Sh = sh
    was = ns.settings.gps.useWorldMap
    ns.settings.gps.useWorldMap = True
    try:
        f = Sh.ShowWindow()
        assert f._shown is True and f._strata == "FULLSCREEN_DIALOG"
    finally:
        ns.settings.gps.useWorldMap = was


def test_the_window_centers_on_the_map_its_opened_from_else_the_screen(sh):
    lua, ns, Sh = sh
    lua.execute("""
      AGPS_SHOP_MAPS = { AzerothGPSFrame and AzerothGPSFrame:IsShown(), WorldMapFrame and WorldMapFrame:IsShown() }
      if AzerothGPSFrame then AzerothGPSFrame:Hide() end
      if WorldMapFrame then WorldMapFrame:Hide() end
    """)
    on = lua.eval("function(f, n) return f._pt[2] == _G[n] end")
    try:
        f = Sh.ShowWindow()
        assert on(f, "UIParent")
        f.Hide(f)
        # (the game's world map with the GPS map in it: world-map mode; up without it, not a map of ours, item 243)
        lua.execute("if not WorldMapFrame then WorldMapFrame = CreateFrame('Frame') end; WorldMapFrame:Show()")
        f = Sh.ShowWindow()
        assert on(f, "UIParent")
        f.Hide(f)
        was = ns.settings.gps.useWorldMap
        ns.settings.gps.useWorldMap = True
        try:
            f = Sh.ShowWindow()
            assert on(f, "WorldMapFrame")
            f.Hide(f)
        finally:
            ns.settings.gps.useWorldMap = was
        lua.execute("WorldMapFrame:Hide(); AzerothGPSFrame:Show()")
        f = Sh.ShowWindow()
        assert on(f, "AzerothGPSFrame")
    finally:
        lua.execute("""
          if AzerothGPSFrame then AzerothGPSFrame:SetShown(AGPS_SHOP_MAPS[1] and true or false) end
          if WorldMapFrame then WorldMapFrame:SetShown(AGPS_SHOP_MAPS[2] and true or false) end
        """)
