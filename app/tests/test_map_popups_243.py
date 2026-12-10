"""Popups opened from the map close with it (item 243, Kooki3z 2026-12-09, a video): the Shopping List opened from the
big GPS map stayed up as the map closed, and jumped to the screen's top-right corner, cut off (it was centered on the
AzerothGPS map's window, which goes back to the minimap square there). Opened from the map, a popup is the map's
(ns.MAP_POPUPS): closing the map hides it, and opening the map again doesn't bring it back; opened with no map up
(Options, a slash command) it's a popup like any other, centered on the screen. The minimap square is no map to center
on (G.MapHost). The same with the game's world map in world-map mode."""
import pytest

from azerothgps.gameharness import start
from test_map_redraw import MM_SETUP


@pytest.fixture(scope="module")
def game():
    lua, ns = start(shopping=True)  # (the Shopping List held for 1.4.11 behind its gate, item 264: tested on)
    yield lua, ns


@pytest.fixture
def mm(game):
    """The map as the minimap square, opened out of it as the player's big map."""
    lua, ns = game
    G, st = ns.GPS, ns.settings.gps
    lua.execute(MM_SETUP)
    was = (st.replaceMinimap, st.replaceMinimapKeepSquare)
    st.replaceMinimap, st.replaceMinimapKeepSquare = True, False
    G.ApplySettings()
    yield lua, ns, G
    G.SetMinimapExpanded(False)
    st.replaceMinimap, st.replaceMinimapKeepSquare = was
    G.ApplySettings()
    _step(ns)
    for name in ns.MAP_POPUPS:
        f = lua.globals()[name]
        if f is not None and f._shown:
            f.Hide(f)
    _step(ns)  # (seen hidden: shown again, it's looked at afresh)


def _step(ns, n=2):
    w = ns.mapPopupWatch
    for _ in range(n):
        if w is not None:
            w._scripts.OnUpdate(w, 0.016)


def _on(lua, f, name):
    return lua.eval("function(f, n) return f._pt[2] == _G[n] end")(f, name)


def test_the_shopping_list_from_the_big_map_closes_with_it_and_stays_closed(mm):
    lua, ns, G = mm
    G.SetMinimapExpanded(True)
    assert G.mmState.expanded and G.MapHost() is not None
    _step(ns)
    f = ns.Shopping.ShowWindow()
    _step(ns)  # (the next frame: the game's OnShow already marked it, the mock has none)
    assert f._shown and _on(lua, f, "AzerothGPSFrame")
    G.SetMinimapExpanded(False)
    assert G.MinimapMode() and G.MapHost() is None
    _step(ns)
    assert f._shown is False
    # (the map opened again: the list isn't back)
    G.SetMinimapExpanded(True)
    _step(ns)
    assert f._shown is False


def test_opened_with_only_the_minimap_square_up_it_centers_on_the_screen_and_stays(mm):
    lua, ns, G = mm
    assert G.MinimapMode()
    _step(ns)
    f = ns.Shopping.ShowWindow()
    _step(ns)
    assert f._shown and _on(lua, f, "UIParent")  # (not the square in the corner)
    G.SetMinimapExpanded(True)
    _step(ns)
    G.SetMinimapExpanded(False)
    _step(ns)
    assert f._shown is True
    f.Hide(f)


def test_the_map_window_put_away_closes_its_popups(game):
    lua, ns = game
    G = ns.GPS
    lua.execute("AzerothGPSFrame:Show()")
    try:
        assert G.MapHost() is not None
        _step(ns)
        f = ns.Shopping.ShowWindow()
        _step(ns)
        assert _on(lua, f, "AzerothGPSFrame")
        lua.execute("AzerothGPSFrame:Hide()")
        _step(ns)
        assert f._shown is False
    finally:
        G.ApplySettings()
        _step(ns)


def test_world_map_mode_the_world_map_closing_closes_them(game):
    lua, ns = game
    G, st = ns.GPS, ns.settings.gps
    was = st.useWorldMap
    st.useWorldMap = True
    lua.execute("if not WorldMapFrame then WorldMapFrame = CreateFrame('Frame') end; WorldMapFrame:Show()")
    try:
        assert G.WorldMapHosted()
        _step(ns)
        f = ns.Shopping.ShowWindow()
        _step(ns)
        assert _on(lua, f, "WorldMapFrame")
        lua.execute("WorldMapFrame:Hide()")
        G.ApplySettings()  # (the world map's OnHide: the map out of it, no window of its own)
        assert G.MapHost() is None
        _step(ns)
        assert f._shown is False
    finally:
        st.useWorldMap = was
        lua.execute("WorldMapFrame:Hide()")
        G.ApplySettings()
        _step(ns)


OPENERS = {
    "AzerothGPSShoppingList": "ns.Shopping.ShowWindow()",
    "AzerothGPSSavedRoutes": "ns.SavedRoutes.Toggle(true)",
    "AzerothGPSImport": "ns.Import.Toggle()",
    "AzerothGPSCopyLine": "ns.Import.ShowCopyLine('/way 50 50', 'x')",
    "AzerothGPSFaq": "ns.Faq.Open()",
    "AzerothGPSNodeFinder": "ns.Layers.ShowNodeFinder()",
    "AzerothGPSReportPanel": "ns.Volunteers.OpenReport()",
    "AzerothGPSSearchEdit": "ns.Searches.Edit(nil)",
}


@pytest.mark.parametrize("name", sorted(OPENERS))
def test_every_map_popup_closes_with_the_map(mm, name):
    lua, ns, G = mm
    assert ns.MAP_POPUPS[name]
    G.SetMinimapExpanded(True)
    _step(ns)
    lua.execute("local ns = ...; " + OPENERS[name], ns)
    _step(ns)
    f = lua.globals()[name]
    assert f is not None and f._shown, name
    G.SetMinimapExpanded(False)
    _step(ns)
    assert f._shown is False, name


def test_the_list_names_only_windows_that_exist(game):
    lua, ns = game
    import pathlib
    import re

    src = "".join(p.read_text(encoding="utf-8") for p in
                  (pathlib.Path(__file__).resolve().parents[2] / "addon" / "AzerothGPS").glob("*.lua"))
    made = set(re.findall(r'ns\.Window\("(AzerothGPS\w+)"', src))
    for name in ns.MAP_POPUPS:
        assert name in made, name
