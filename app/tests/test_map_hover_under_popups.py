"""The map's hover labels never show over a popup (1.4.11, Kooki3z: "can we make sure this tool tip for elites and enemy
factions don't show on top of any popups?"): the elite area's "Elite enemies (level 45-52): avoided" drew over the
Farming targets popup, the area on the map under it. The map's hovers (the route's swims and jumps, the enemy towns' and
elite areas', the quest areas', the zone's label) show only with the map the topmost thing under the mouse
(G.MouseOnMapTop: the frame the game gives the mouse to is the map's, no popup of ours on the way up from it); any
popup or other window over that spot covers them, gone the moment the mouse is on one. In world-map mode too."""

import pytest

from test_area_layer import GEOMETRY, _draw, _hover, game, jump_in_elites  # noqa: F401
from test_world_map_host import SETUP as WM_SETUP


def _focus(lua, f):
    lua.globals().AGPS_FOCUS = f
    lua.execute("GetMouseFoci = function() return { AGPS_FOCUS } end")


def _popup(lua, ns):
    p = lua.eval("AGPS_TEST_POPUP")
    if p is None:
        p = ns.Window("AzerothGPSTestPopup", 300, 200, "Farming targets")
        lua.globals().AGPS_TEST_POPUP = p
    p.Show(p)
    return p


def _in_the_area_off_the_route(lua, M):
    place = lua.execute(GEOMETRY)
    sg = M.jumpSegs[1]
    jx, jy = (sg[1] + sg[3]) / 2, (sg[2] + sg[4]) / 2
    place(M, jx, jy)
    z = M.AvoidedAt()
    r = z._w / 2
    place(M, z._pt[4], z._pt[5] + r * 0.6)
    if M.JumpAtCursor():
        place(M, z._pt[4], z._pt[5] - r * 0.6)
    return place, (jx, jy)


def _covered_then_not(lua, ns, M):
    tip = lua.eval("GameTooltip")
    place, jump = _in_the_area_off_the_route(lua, M)
    p = _popup(lua, ns)
    try:
        # (the popup over the spot, its close button under the mouse: no label)
        _focus(lua, p.CloseButton or lua.eval("CreateFrame")("Button", None, p))
        _hover(M)
        assert not tip._shown, tip._text
        # (the popup gone, the map under the mouse: the area's label)
        p.Hide(p)
        _focus(lua, M.Frame())
        _hover(M)
        assert tip._shown and str(tip._text).startswith("Elite enemies (level "), tip._text
        # (a popup coming over it while it shows: hidden at the next look, a tenth of a second on)
        p.Show(p)
        _focus(lua, p)
        _hover(M)
        assert not tip._shown
        # (the route's jump the same: under the popup no "Jump across")
        place(M, *jump)
        _hover(M)
        assert not tip._shown
        _focus(lua, M.Frame())
        _hover(M)
        assert tip._shown and str(tip._text) == "Jump across"
    finally:
        p.Hide(p)
        lua.execute("GetMouseFoci = nil")


def test_no_area_label_over_a_popup_in_the_gps_window(jump_in_elites):
    lua, ns = jump_in_elites
    G = ns.GPS
    _draw(lua, G)
    _covered_then_not(lua, ns, G)


def test_no_area_label_over_a_popup_in_world_map_mode(jump_in_elites):
    lua, ns = jump_in_elites
    G, st = ns.GPS, ns.settings.gps
    lua.execute(WM_SETUP)
    st.useWorldMap = True
    G.ApplySettings()
    lua.globals().ToggleWorldMap()
    assert G.WorldMapHosted()
    _draw(lua, G)
    _covered_then_not(lua, ns, G)


def test_what_counts_as_the_map_on_top(jump_in_elites):
    lua, ns = jump_in_elites
    G = ns.GPS
    mk = lua.eval("CreateFrame")
    try:
        lua.execute("GetMouseFoci = nil GetMouseFocus = nil")
        assert G.MouseOnMapTop()  # (no way to ask: as before)
        _focus(lua, None)
        assert G.MouseOnMapTop()  # (nothing taking the mouse there)
        _focus(lua, lua.eval("WorldFrame") or mk("Frame", "WorldFrame"))
        assert G.MouseOnMapTop()  # (the 3D world under a click-through map)
        _focus(lua, G.Frame())
        assert G.MouseOnMapTop()
        _focus(lua, mk("Button", None, G.Canvas()))  # (an icon on the map)
        assert G.MouseOnMapTop()
        # (a popup, a frame in one, even one made on the map's own frame)
        p = _popup(lua, ns)
        _focus(lua, mk("Button", None, p))
        assert not G.MouseOnMapTop()
        on_map = mk("Frame", None, G.Frame())
        ns.RegisterPopup(on_map, "DIALOG")
        _focus(lua, mk("Button", None, on_map))
        assert not G.MouseOnMapTop()
        # (the quest info panel, on the map's canvas)
        QP = ns.QuestPanel
        if QP.Frame():
            _focus(lua, QP.frame)
            assert not G.MouseOnMapTop()
        # (a game window: the bags, the quest log)
        _focus(lua, mk("Frame", "AGPSTestBags", lua.eval("UIParent")))
        assert not G.MouseOnMapTop()
        p.Hide(p)
    finally:
        lua.execute("GetMouseFoci = nil")
