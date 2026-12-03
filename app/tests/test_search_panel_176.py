"""The map's Search Places panel with another addon about (1.4.5, item 176, Kooki3z 2026-12-01: with Leatrix Plus loaded
"sometimes it won't show at all, other times it will but they can['t type]"). Leatrix Plus (read for reference only)
adds a key watcher and info cards at FULLSCREEN_DIALOG, edit boxes of its own that take the focus on key presses, and
rescales the minimap's cluster. The panel's strata was fixed at DIALOG under the search button: under a map at a higher
strata it drew underneath. Now it goes over its map's front each time it opens (ns.RaiseOver), and its box takes the
keys again a moment later if something else took them as it opened."""

import pytest

pytest.importorskip("lupa.lua51")

ORDER = {"BACKGROUND": 1, "LOW": 2, "MEDIUM": 3, "HIGH": 4, "DIALOG": 5, "FULLSCREEN": 6, "FULLSCREEN_DIALOG": 7,
         "TOOLTIP": 8}


@pytest.fixture
def game():
    from azerothgps.gameharness import start
    lua, ns = start()
    lua.execute("AGPS_AFTER = {} C_Timer.After = function(s, fn) AGPS_AFTER[#AGPS_AFTER + 1] = fn end")
    return lua, ns


def _open(lua, ns):
    G = ns.GPS
    panel, search = G.searchPanel, G.searchButton
    if panel._shown:
        panel.Hide(panel)
    search._scripts.OnClick(search)
    if panel._shown and panel._scripts.OnShow:
        panel._scripts.OnShow(panel)  # (the game runs it as it shows; the stand-in doesn't)
    return panel


def test_the_panel_opens_over_a_map_at_a_higher_strata(game):
    lua, ns = game
    G = ns.GPS
    lua.globals().AGPS_SB = G.searchButton
    # (the map lifted, as opened out over the world map, or put in a frame at FULLSCREEN by another addon)
    lua.execute("""
      local top = AGPS_SB
      while top:GetParent() and top:GetParent() ~= UIParent do top = top:GetParent() end
      top:SetFrameStrata("FULLSCREEN")
      top.GetFrameLevel = function() return 120 end
    """)
    panel = _open(lua, ns)
    assert panel._shown
    assert ORDER[str(panel._strata)] >= ORDER["FULLSCREEN"] and panel._level > 120


def test_the_panel_keeps_dialog_over_a_plain_map(game):
    lua, ns = game
    panel = _open(lua, ns)
    assert ORDER[str(panel._strata)] >= ORDER["DIALOG"]


def test_the_box_takes_the_keys_again_when_something_took_them_as_it_opened(game):
    lua, ns = game
    G = ns.GPS
    lua.globals().AGPS_BOX = G.searchPanel.box
    lua.execute("""
      AGPS_FOCUS = nil
      AGPS_BOX.SetFocus = function(self) AGPS_FOCUS = self end
      AGPS_BOX.HasFocus = function(self) return AGPS_FOCUS == self end
      GetCurrentKeyBoardFocus = function() return AGPS_FOCUS end
      AGPS_OTHER = CreateFrame("EditBox", "SomeOtherAddonBox", UIParent)
    """)
    _open(lua, ns)
    assert lua.eval("AGPS_FOCUS == AGPS_BOX")
    lua.execute("AGPS_FOCUS = AGPS_OTHER")  # (another addon's box took the keys in the same frame)
    lua.eval("AGPS_AFTER[#AGPS_AFTER]")()
    assert lua.eval("AGPS_FOCUS == AGPS_BOX")


def test_it_leaves_the_keys_to_another_of_ours_and_to_a_closed_panel(game):
    lua, ns = game
    G = ns.GPS
    lua.globals().AGPS_BOX = G.searchPanel.box
    lua.execute("""
      AGPS_FOCUS = nil
      AGPS_BOX.SetFocus = function(self) AGPS_FOCUS = self end
      AGPS_BOX.HasFocus = function(self) return AGPS_FOCUS == self end
      GetCurrentKeyBoardFocus = function() return AGPS_FOCUS end
      AGPS_OURS = CreateFrame("EditBox", nil, UIParent)
      AGPS_OURS.agpsOwn = true
    """)
    panel = _open(lua, ns)
    lua.execute("AGPS_FOCUS = AGPS_OURS")
    lua.eval("AGPS_AFTER[#AGPS_AFTER]")()
    assert lua.eval("AGPS_FOCUS == AGPS_OURS")
    _open(lua, ns)
    lua.execute("AGPS_FOCUS = nil")
    panel.Hide(panel)
    lua.eval("AGPS_AFTER[#AGPS_AFTER]")()
    assert lua.eval("AGPS_FOCUS == nil")
