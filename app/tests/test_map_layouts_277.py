"""Two saved map layouts and a switch (item 277, 1.4.11; a player's suggestion: "A few of us switch between a large map
and a smaller one tucked into a corner"). Layout 1 and Layout 2 each keep the map window's place, size (and width with
"Any shape"), zoom, and the detached route panel's place and size (GPSFrame's G.SwitchMapLayout). Switching saves the
one in use first; the first switch, with no Layout 2 saved, copies the one in use. A key binding (Bindings.xml), the
All Options button's right-click (MenuFlyouts.lua), a controller control (Pad.lua) and /agps layout. Not in the world
map (its own size rules) nor as the minimap square."""

import re

import pytest

from azerothgps.paths import ADDON_DIR

KEYS = ("point", "size", "width", "zoom", "navPanelPoint", "navPanelDetachedWidth", "navPanelDetachedHeight")


@pytest.fixture(scope="module")
def game():
    pytest.importorskip("lupa.lua51")
    from azerothgps.gameharness import start
    lua, ns = start()
    st = ns.settings.gps
    st.shown, st.minimized = True, None
    ns.GPS.ApplySettings()
    return lua, ns


@pytest.fixture
def gps(game):
    lua, ns = game
    st = ns.settings.gps
    keep = {k: st[k] for k in KEYS + ("freeSize", "lockSize", "navPanelDetached")}
    keep_point = list(st.point.values()) if st.point else None
    st.mapLayouts, st.mapLayout = None, None
    printed = []
    old_print = ns.Print
    ns.Print = lambda *a: printed.append(str(a[-1]))
    yield lua, ns, st, printed
    ns.Print = old_print
    for k, v in keep.items():
        st[k] = v
    if keep_point:
        st.point = lua.table(*keep_point)
    st.mapLayouts, st.mapLayout = None, None
    ns.GPS.ApplySettings()


def _set(lua, ns, st, point, size, zoom, width=None):
    """The map moved and sized (its zoom kept to scale, as a resize does), then zoomed."""
    st.point = lua.table(*point)
    st.size, st.width = size, width
    ns.GPS.ApplySettings()
    st.zoom = zoom
    ns.GPS.ApplySettings()


def _shown(lua, ns, st):
    """What the window shows now: its anchor, size, and the zoom."""
    return _anchor(lua, ns.GPS.Frame()), _size(ns.GPS.Frame()), st.zoom


def _anchor(lua, f):
    """A frame's last anchor (the stand-in's record): its point, the relative's point and the offsets."""
    p = f._pt
    return (p[1], p[3], p[4], p[5])


def _size(f):
    return (round(f._w), round(f._h))


def test_the_first_switch_copies_the_layout_in_use(gps):
    lua, ns, st, printed = gps
    _set(lua, ns, st, ("TOPLEFT", "UIParent", "BOTTOMLEFT", 300, 700), 500, 900)
    before = _shown(lua, ns, st)
    assert ns.GPS.SwitchMapLayout() is True
    assert ns.GPS.MapLayoutIndex() == 2
    assert _shown(lua, ns, st) == before  # (nothing moves: Layout 2 starts as a copy)
    one, two = st.mapLayouts[1], st.mapLayouts[2]
    assert list(one.point.values()) == list(two.point.values()) == ["TOPLEFT", "UIParent", "BOTTOMLEFT", 300, 700]
    assert one.size == two.size == 500 and one.zoom == two.zoom == 900
    assert "copy" in printed[-1]
    # (a copy, not the same table: moving the map in Layout 2 leaves Layout 1's place alone)
    st.point[4] = 10
    assert one.point[4] == 300


def test_switching_back_and_forth_restores_each_layout_exactly(gps):
    lua, ns, st, printed = gps
    G = ns.GPS
    big = (("TOPLEFT", "UIParent", "BOTTOMLEFT", 200, 900), 700, 1500)
    small = (("BOTTOMRIGHT", "UIParent", "BOTTOMRIGHT", -20, 30), 260, 350)
    _set(lua, ns, st, *big)
    shown_big = _shown(lua, ns, st)
    G.SwitchMapLayout()  # (Layout 2, a copy of 1)
    _set(lua, ns, st, *small)  # (moved, sized and zoomed in Layout 2)
    shown_small = _shown(lua, ns, st)
    assert shown_small != shown_big
    for _ in range(3):
        assert G.SwitchMapLayout() and G.MapLayoutIndex() == 1
        assert _shown(lua, ns, st) == shown_big
        assert list(st.point.values()) == list(big[0]) and st.size == 700 and st.zoom == 1500
        assert G.SwitchMapLayout() and G.MapLayoutIndex() == 2
        assert _shown(lua, ns, st) == shown_small
        assert list(st.point.values()) == list(small[0]) and st.size == 260 and st.zoom == 350
    assert printed[-1] == "Map layout 2"
    # (a layout picked by number: the one in use again is no change)
    assert G.SwitchMapLayout(2) and _shown(lua, ns, st) == shown_small
    assert G.SwitchMapLayout(1) and _shown(lua, ns, st) == shown_big


def test_switching_saves_the_layout_in_use_first(gps):
    lua, ns, st, _ = gps
    G = ns.GPS
    _set(lua, ns, st, ("TOPLEFT", "UIParent", "BOTTOMLEFT", 200, 900), 600, 1000)
    G.SwitchMapLayout()
    G.SwitchMapLayout()  # (back on 1)
    _set(lua, ns, st, ("TOPLEFT", "UIParent", "BOTTOMLEFT", 250, 850), 640, 1100)  # (Layout 1 changed by hand)
    G.SwitchMapLayout()
    G.SwitchMapLayout()
    assert list(st.point.values()) == ["TOPLEFT", "UIParent", "BOTTOMLEFT", 250, 850]
    assert st.size == 640 and st.zoom == 1100


def test_any_shape_keeps_each_layouts_width(gps):
    lua, ns, st, _ = gps
    G = ns.GPS
    st.freeSize, st.lockSize = True, False
    _set(lua, ns, st, ("TOPLEFT", "UIParent", "BOTTOMLEFT", 100, 900), 500, 1200, width=900)
    wide = _shown(lua, ns, st)
    assert wide[1][0] > wide[1][1]  # (wider than tall)
    G.SwitchMapLayout()
    _set(lua, ns, st, ("TOPLEFT", "UIParent", "BOTTOMLEFT", 100, 400), 300, 500)  # (Layout 2 square: no width)
    square = _shown(lua, ns, st)
    assert square[1][0] == square[1][1]
    G.SwitchMapLayout()
    assert _shown(lua, ns, st) == wide and st.width == 900
    G.SwitchMapLayout()
    assert _shown(lua, ns, st) == square and st.width is None
    # ("Resize from the corner" off, the size locked: the layouts still switch)
    st.lockSize = True
    G.SwitchMapLayout()
    assert _shown(lua, ns, st) == wide


def test_the_detached_route_panel_keeps_its_place_and_size_per_layout(gps):
    lua, ns, st, _ = gps
    G = ns.GPS
    st.navPanelDetached = True
    st.navPanelPoint = lua.table("TOPLEFT", "UIParent", "BOTTOMLEFT", 900, 800)
    st.navPanelDetachedWidth, st.navPanelDetachedHeight = 320, 200
    _set(lua, ns, st, ("TOPLEFT", "UIParent", "BOTTOMLEFT", 200, 900), 600, 1000)
    G.SwitchMapLayout()
    st.navPanelPoint = lua.table("TOPLEFT", "UIParent", "BOTTOMLEFT", 40, 300)
    st.navPanelDetachedWidth, st.navPanelDetachedHeight = 260, 150
    G.ApplySettings()
    G.SwitchMapLayout()
    p = G.navPanel
    assert _anchor(lua, p) == ("TOPLEFT", "BOTTOMLEFT", 900, 800) and _size(p) == (320, 200)
    assert st.navPanelDetachedWidth == 320 and st.navPanelDetachedHeight == 200
    G.SwitchMapLayout()
    assert _anchor(lua, p) == ("TOPLEFT", "BOTTOMLEFT", 40, 300) and _size(p) == (260, 150)
    assert st.navPanelDetachedWidth == 260 and st.navPanelDetachedHeight == 150


def test_not_in_the_world_map_nor_as_the_minimap_square(gps):
    lua, ns, st, printed = gps
    G = ns.GPS
    _set(lua, ns, st, ("TOPLEFT", "UIParent", "BOTTOMLEFT", 200, 900), 600, 1000)
    for name in ("WorldMapHosted", "MinimapSide"):
        old = G[name]
        G[name] = lambda *a: True
        try:
            assert G.SwitchMapLayout() is False
        finally:
            G[name] = old
        assert st.mapLayouts is None and G.MapLayoutIndex() == 1
        assert "world map" in printed[-1]


def test_the_key_binding_the_menu_the_controller_and_the_slash_command(gps):
    lua, ns, st, _ = gps
    xml = (ADDON_DIR / "Bindings.xml").read_text(encoding="utf-8")
    assert re.search(r'<Binding name="AZEROTHGPS_LAYOUT"[^>]*>\s*AzerothGPS_SwitchMapLayout\(\)', xml)
    g = lua.globals()
    assert g.BINDING_NAME_AZEROTHGPS_LAYOUT == "Switch Map Layout"
    _set(lua, ns, st, ("TOPLEFT", "UIParent", "BOTTOMLEFT", 200, 900), 600, 1000)
    g.AzerothGPS_SwitchMapLayout()
    assert ns.GPS.MapLayoutIndex() == 2
    # (the All Options button's right-click: its own line, as the Shopping List's Edit List)
    act = ns.GPS.MENU_FLYOUTS.allOptions.action
    assert act.label == "Switch Map Layout"
    act.run()
    assert ns.GPS.MapLayoutIndex() == 1
    # (a controller control, no button by default; its macro)
    P = ns.Pad
    assert [str(a[1]) for a in P.ACTIONS.values() if a[1] == "mapLayout"] == ["mapLayout"]
    assert P.Key("mapLayout") is None and P.MACROS.mapLayout == "/agps layout"
    assert P.Run(lua.table("mapLayout"), True) is True and ns.GPS.MapLayoutIndex() == 2
    # (/agps layout [1/2])
    g.SlashCmdList.AZEROTHGPS("layout 1")
    assert ns.GPS.MapLayoutIndex() == 1
    g.SlashCmdList.AZEROTHGPS("layout")
    assert ns.GPS.MapLayoutIndex() == 2
