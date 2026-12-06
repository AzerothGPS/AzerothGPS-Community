"""A dropdown's list over all of the window it opens from, its border too (1.4.5, item 173 again, Kooki3z 2026-12-02,
two screenshots: the Search Button popup's Where list behind the popup, only its last two choices under it; a search
row's Where list in Options > Keys and buttons with the window's bottom border drawn across it).

The earlier fix (test_dropdown_over_popup_173.py) only checked our own list (PadOptions' PO.OpenList); the Where
dropdowns are the game's menu (Blizzard_Menu). The game opens a dropdown's menu at FULLSCREEN_DIALOG, 500 frame levels
over the dropdown (over the NineSlice border's level 500), then fires the dropdown's OnMenuOpen. ns.ListOver then put
it at the window's top frame's level + 100: under the window's border (and whatever in it was over that level) when
the window is at FULLSCREEN_DIALOG itself, lifted over the opened-out map. Here the harness gives frames the game's
levels (a child one over its parent, the border at 500, strata from the parent) and opens a dropdown's menu the
game's way; the menu must end over every frame of its window."""

import pytest

pytest.importorskip("lupa.lua51")

ORDER = {"BACKGROUND": 1, "LOW": 2, "MEDIUM": 3, "HIGH": 4, "DIALOG": 5, "FULLSCREEN": 6, "FULLSCREEN_DIALOG": 7,
         "TOOLTIP": 8}

# (the game's frame levels and stratas; the game's DropdownButton's callbacks; its menu opened as Blizzard_Menu does:
# MenuManagerMixin:AcquireMenu / OpenMenu, DropdownButtonMixin:OpenMenu, Menu.lua of the client, 2026-12)
PRE = r"""
local probe = CreateFrame("Frame")
local mt = getmetatable(probe)
local index = mt.__index
local function Level(s)
  if s._level then return s._level end
  local p = s._parent
  if type(p) == "table" and p ~= UIParent and p.GetFrameLevel then return p:GetFrameLevel() + 1 end
  return 1
end
local function Strata(s)
  if s._strata then return s._strata end
  local p = s._parent
  if type(p) == "table" and p ~= UIParent and p.GetFrameStrata then return p:GetFrameStrata() end
  return "MEDIUM"
end
local function Register(s, ev, fn, owner)
  s._cbs = s._cbs or {}
  s._cbs[ev] = { fn = fn, owner = owner }
end
mt.__index = function(s, k)
  if k == "GetFrameLevel" then return Level end
  if k == "GetFrameStrata" then return Strata end
  if k == "RegisterCallback" and rawget(s, "_kind") == "DropdownButton" then return Register end
  return index(s, k)
end
DropdownButtonMixin = { Event = { OnMenuOpen = "OnMenuOpen", OnMenuClose = "OnMenuClose" } }
-- Open `dd`'s menu as the game does: acquired callbacks, FULLSCREEN_DIALOG, the dropdown's level + 500, OnMenuOpen.
function AGPS_OPEN_MENU(dd)
  dd:GenerateMenu()
  local menu = CreateFrame("Frame", nil, UIParent)
  for _, cb in ipairs(dd._acquired or {}) do cb(menu) end
  menu:SetFrameStrata((dd:GetFrameStrata() == "TOOLTIP") and "TOOLTIP" or "FULLSCREEN_DIALOG")
  menu:SetFrameLevel(dd:GetFrameLevel() + 500 + 1)
  menu:Show()
  dd.menu = menu
  local cb = dd._cbs and dd._cbs.OnMenuOpen
  if cb then cb.fn(cb.owner, dd) end
  return menu
end
-- A window's border as the game's NineSlice: a frame in it at level 500.
function AGPS_BORDER(win)
  local b = CreateFrame("Frame", nil, win)
  b:SetFrameLevel(500)
  return b
end
-- The front of `f` and every frame shown in it (not `skip`, the list): its highest strata and the highest level at that strata.
function AGPS_FRONT(f, skip, strata, level)
  level = level or 0
  if f == skip or not f:IsShown() then return strata, level end
  local s, l = f:GetFrameStrata(), f:GetFrameLevel()
  local order = { BACKGROUND = 1, LOW = 2, MEDIUM = 3, HIGH = 4, DIALOG = 5, FULLSCREEN = 6, FULLSCREEN_DIALOG = 7,
    TOOLTIP = 8 }
  local o, cur = order[s] or 0, order[strata] or 0
  if o > cur then strata, level = s, l elseif o == cur and l > level then level = l end
  for _, c in ipairs({ f:GetChildren() }) do strata, level = AGPS_FRONT(c, skip, strata, level) end
  return strata, level
end
"""


@pytest.fixture(scope="module")
def game():
    from azerothgps.gameharness import start
    lua, ns = start(pre=PRE)
    ns.Nav.FUN = False
    return lua, ns


def _lift(win, level=300):
    """`win` lifted over the opened-out map (ns.LiftPopup: FULLSCREEN_DIALOG) and raised."""
    win.SetFrameStrata(win, "FULLSCREEN_DIALOG")
    win.SetFrameLevel(win, level)


def _assert_over(lua, menu, win):
    strata, level = lua.eval("AGPS_FRONT")(win, menu)
    ms, ml = str(menu.GetFrameStrata(menu)), int(menu.GetFrameLevel(menu))
    assert ORDER[ms] >= ORDER[str(strata)], (ms, str(strata))
    if ms == str(strata):
        assert ml > int(level), (ml, int(level))  # (over its border, the game's 500, and all in it)


def test_the_search_button_popup_s_where_menu_opens_over_the_popup_lifted_over_the_map(game):
    lua, ns = game
    f = ns.Searches.Edit(None)
    try:
        border = lua.eval("AGPS_BORDER")(f)
        _lift(f)
        dd = f.placeDD
        assert str(dd._kind) == "DropdownButton" and dd._cbs and dd._cbs.OnMenuOpen  # (the game's menu, watched)
        menu = lua.eval("AGPS_OPEN_MENU")(dd)
        _assert_over(lua, menu, f)
        assert int(menu.GetFrameLevel(menu)) > int(border.GetFrameLevel(border))
    finally:
        f.Hide(f)


def test_the_search_button_popup_s_where_menu_opens_over_the_popup_at_its_own_strata(game):
    lua, ns = game
    f = ns.Searches.Edit(None)
    try:
        f.SetFrameStrata(f, "DIALOG")
        f.SetFrameLevel(f, 20)
        menu = lua.eval("AGPS_OPEN_MENU")(f.placeDD)
        _assert_over(lua, menu, f)
    finally:
        f.Hide(f)


def test_a_search_row_s_where_menu_in_options_opens_over_the_window_and_its_border(game):
    lua, ns = game
    O = ns.Options
    O.Show()
    O.Refresh()
    win = lua.eval("AzerothGPSOptions")
    try:
        border = lua.eval("AGPS_BORDER")(win)
        _lift(win, 120)
        row = next(r for r in O.searchRows.values() if r._shown)
        menu = lua.eval("AGPS_OPEN_MENU")(row.where)
        _assert_over(lua, menu, win)
        assert int(menu.GetFrameLevel(menu)) > int(border.GetFrameLevel(border))
        # (Options at its own strata: the menu over it all the same)
        win.SetFrameStrata(win, "DIALOG")
        menu = lua.eval("AGPS_OPEN_MENU")(row.where)
        _assert_over(lua, menu, win)
    finally:
        win.SetFrameStrata(win, "DIALOG")
        win.Hide(win)


def test_a_list_is_never_put_under_where_the_game_put_it(game):
    lua, ns = game
    win = lua.eval("CreateFrame('Frame', nil, UIParent)")
    _lift(win, 50)
    btn = lua.eval("function(p) return CreateFrame('Button', nil, p) end")(win)
    menu = lua.eval("CreateFrame('Frame', nil, UIParent)")
    menu.SetFrameStrata(menu, "FULLSCREEN_DIALOG")
    menu.SetFrameLevel(menu, 2000)
    assert ns.ListOver(menu, btn)
    assert str(menu.GetFrameStrata(menu)) == "FULLSCREEN_DIALOG" and int(menu.GetFrameLevel(menu)) == 2000


def test_our_list_opens_over_the_window_s_border_and_flips_up_near_the_screen_s_bottom(game):
    lua, ns = game
    f = ns.Searches.Edit(None)
    try:
        lua.eval("AGPS_BORDER")(f)
        _lift(f)
        own = f.placeDD.own or f.placeDD
        PO = ns.Pad.Opt
        # (well up the screen: the stand-in's editor sits low, and its place list is a row longer since Quick Find's
        # "Hidden", the map menu redesign)
        lua.globals().AGPS_TMP = own
        lua.execute("AGPS_TMP.GetBottom = function() return 500 end")
        assert PO.OpenList(own) is not False
        lst = PO.list
        _assert_over(lua, lst, f)
        assert lst._pts.TOPLEFT and not lst.up  # (under the dropdown)
        PO.CloseList()
        lua.globals().AGPS_TMP = own
        lua.execute("AGPS_TMP.GetBottom = function() return 30 end")
        assert PO.OpenList(own) is not False
        assert lst._pts.BOTTOMLEFT and lst.up  # (over it: under it, it'd run off the screen)
        PO.CloseList()
    finally:
        lua.execute("if AGPS_TMP then AGPS_TMP.GetBottom = nil end AGPS_TMP = nil")
        f.Hide(f)
