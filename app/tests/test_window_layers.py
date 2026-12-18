"""Each map window's own Map Layers (1.4.16, Kooki3z: "can we have just the map layers be managed separately for each
window?"; a player on Discord had Questie's icons on the GPS map but not on the extra map window on a second monitor).

The GPS map (its window and in the game's world map) keeps the layer settings it always had; the extra map window's are
`gps.layersExtra`, the minimap's (the square, and the map's icons on the game's minimap) `gps.layersMinimap`, made from
the player's own the first time (Core.lua's ns.WindowLayerSet, ns.LayerView). Map Layers and its right-click flyouts
change the window they're opened from; Options > Map icons the window picked at the top of its switches. The setup's
Minimal sets every window. Other addons' icons (OtherPins.lua) are drawn in the extra window too, copies of its own."""

import pytest

from test_extra_map_window import CHROME
from test_other_pins import STANDIN
from test_world_map_host import SETUP as WM_SETUP

LAYER_KEYS = ["layerRoute", "layerStops", "heightProfile", "floorPicker", "showAvoided", "poiTaxi", "layerDocks",
              "layerInstances", "showDungeonPaths", "layerCaves", "poiLabels", "poiPoi", "layerCityIcons", "layerCity",
              "layerNpcs", "layerMailboxes", "showCustomPins", "otherAddonPins", "showParty", "layerQuests",
              "layerQuestAreas", "layerQuestTurnins", "layerHerbs", "layerOre"]
WINDOWS = ["map", "extra", "minimap"]


def _start(saved=None):
    pytest.importorskip("lupa.lua51")
    from azerothgps.gameharness import start, toc_files
    from azerothgps.paths import ADDON_DIR
    first = toc_files()[0]
    return start(saved=saved, replace={first: CHROME + (ADDON_DIR / first).read_text(encoding="utf-8")})


@pytest.fixture(scope="module")
def game():
    lua, ns = _start()
    ns.Nav.FUN = False
    lua.execute(WM_SETUP)
    lua.execute(STANDIN)
    ns.settings.gps.volunteerRole = "none"
    st = ns.settings.gps
    st.shown, st.minimized = True, None
    ns.GPS.ApplySettings()
    return lua, ns


@pytest.fixture
def extra(game):
    lua, ns = game
    st = ns.settings.gps
    st.extraWindow = True
    ns.GPS.ApplySettings()
    yield lua, ns, ns.extraMap
    st.extraWindow = False
    for win in ("extra", "minimap"):
        t = ns.WindowLayerSet(st, win)
        for k in LAYER_KEYS:
            if not (win == "minimap" and k == "layerQuestAreas"):
                t[k] = st[k]
    st.layerQuestAreasMinimap = True
    ns.GPS.ApplySettings()
    ns.Nav.Clear()


def _view(ns, win):
    return ns.LayerView(ns.settings.gps, win)


def _shown(ns, win):
    G = ns.GPS
    v = _view(ns, win)
    return {str(e.id): bool(G.LayerSet(e.id, v)) for e in G.MAP_LAYERS.values()}


def test_every_layer_key_is_one_a_window_keeps():
    lua, ns = _start()
    keys = [str(k) for k in ns.WINDOW_LAYER_KEYS.values()]
    assert keys == LAYER_KEYS
    assert sorted(str(e.key) for e in ns.GPS.MAP_LAYERS.values()) == sorted(LAYER_KEYS)
    S = ns.Setup
    assert sorted([str(k) for k in S.MINIMAL_ON.values()] + [str(k) for k in S.MINIMAL_OFF.values()]
                  + [str(v) for v in S.MINIMAL_LEAVE.values()]) == sorted(LAYER_KEYS)
    # (the minimap's Quest areas is 1.4.15's Quest areas on the minimap: that key kept, as every old one)
    assert ns.DEFAULTS.gps.layerQuestAreasMinimap is True
    for k in LAYER_KEYS:
        assert k in ns.DEFAULTS.gps.keys()
    assert "layersExtra" not in ns.DEFAULTS.gps.keys() and "layersMinimap" not in ns.DEFAULTS.gps.keys()


def test_an_existing_players_layers_come_out_the_same_in_every_window():
    # (a player updating: the windows' own layers made at the first load from theirs, every window as it was; the
    # minimap's Quest areas from Quest areas on the minimap; their own settings left as they were)
    saved = ('AzerothGPSDB = { settings = { gps = { poiTaxi = false, layerCaves = false, otherAddonPins = false, '
             'layerMailboxes = true, layerQuestAreas = false, layerQuestAreasMinimap = false, showParty = false, '
             'layerQuestTurnins = true, heightProfile = false } }, chars = {} }')
    lua, ns = _start(saved=saved)
    st = ns.settings.gps
    db = lua.eval("AzerothGPSDB.settings.gps")
    assert db.layersExtra is not None and db.layersMinimap is not None  # (made at the first load, saved)
    mine = _shown(ns, "map")
    assert mine["taxi"] is False and mine["caves"] is False and mine["otherPins"] is False and mine["mailboxes"] is True
    assert mine["questTurnins"] is True and mine["party"] is False and mine["heightProfile"] is False
    assert _shown(ns, "extra") == mine
    mm = _shown(ns, "minimap")
    assert mm["questAreas"] is False and {k: v for k, v in mm.items() if k != "questAreas"} == \
        {k: v for k, v in mine.items() if k != "questAreas"}
    # (the old keys as they were, still read: the GPS map's)
    assert st.poiTaxi is False and st.layerCaves is False and st.layerQuestAreasMinimap is False
    assert st.layerQuestAreas is False and st.otherAddonPins is False
    # (made once: a window's own change kept, not made again from the GPS map's at a profile's use or a load)
    st.layersExtra.layerCaves = True
    ns.SeedLayerSets(st)
    assert st.layersExtra.layerCaves is True and st.layerCaves is False


def test_a_fresh_install_gets_every_window_as_the_defaults():
    lua, ns = _start()
    st = ns.settings.gps
    assert st.layersExtra is not None and st.layersMinimap is not None
    want = _shown(ns, "map")
    assert want["mailboxes"] is False and want["caves"] is True
    assert _shown(ns, "extra") == want and _shown(ns, "minimap") == want


def test_the_extra_windows_layers_are_its_own(extra):
    lua, ns, e = extra
    G, st = ns.GPS, ns.settings.gps
    assert e.LayerWindow() == "extra" and G.LayerWindow() == "map"
    e.SetLayer("taxi", False)
    assert st.layersExtra.poiTaxi is False and st.poiTaxi is True  # (only its own)
    assert not e.LayerOn("taxi") and G.LayerOn("taxi")
    G.SetLayer("ore", False)
    assert st.layerOre is False and st.layersExtra.layerOre is True and e.LayerOn("ore") and not G.LayerOn("ore")
    # (Show All and Hide All: that window's alone)
    e.SetAllLayers(False)
    assert all(st.layersExtra[k] is False for k in LAYER_KEYS)
    assert st.layerRoute is not False and G.LayerOn("route") and G.LayerOn("caves")
    e.SetAllLayers(True)
    assert all(st.layersExtra[k] is True for k in LAYER_KEYS)
    assert st.layerOre is False  # (the GPS map's left as it was)
    G.SetLayer("ore", True)
    # (its settings for everything else the player's, written through: as before)
    was = st.iconSize
    e.SetLayer("caves", False)
    assert st.iconSize == was


def test_the_minimap_keeps_its_own_layers(extra):
    lua, ns, e = extra
    G, st = ns.GPS, ns.settings.gps
    st.replaceMinimap = True
    G.ApplySettings()
    try:
        assert G.MinimapMode() and G.LayerWindow() == "minimap"
        mm = ns.LayerView(st, "minimap")
        mm.layerCaves = False
        assert not G.LayerOn("caves") and st.layerCaves is True and e.LayerOn("caves")
        # (the square's quest areas: the minimap's Quest areas is Quest areas on the minimap, its own key as ever)
        st.layerQuests = True
        mm.layerQuests, mm.layerQuestAreas = True, False
        assert not G.QuestAreasOn() and st.layerQuestAreas is True and st.layerQuestAreasMinimap is False
        assert ns.WindowLayerSet(st, "minimap").layerQuestAreas is False
        st.layerQuestAreasMinimap = True
        assert G.QuestAreasOn() and mm.layerQuestAreas is True
        G.SetLayer("questAreas", False)  # (its Map Layers button: that key)
        assert st.layerQuestAreasMinimap is False and st.layerQuestAreas is True
        G.SetLayer("questAreas", True)
        # (its icons on the game's minimap: the minimap's layers too)
        assert lua.eval("rawequal")(G.MinimapLayers(), ns.LayerView(st, "minimap"))
        # (the map grown out of the square into its window: the GPS map's layers)
        G.mmState.expanded = True
        assert G.LayerWindow() == "map" and G.LayerOn("caves")
        G.mmState.expanded = None
        # (with the GPS map in the game's world map, the square's second map: the minimap's)
        st.useWorldMap = True
        G.ApplySettings()
        G.mmButton._scripts.OnClick(G.mmButton, "LeftButton")
        assert G.WorldMapHosted() and G.LayerWindow() == "map" and G.LayerWindowName() == "world map"
        c = ns.mapClone
        assert c is not None and c.LayerWindow() == "minimap" and not c.LayerOn("caves") and G.LayerOn("caves")
    finally:
        lua.execute("WorldMapFrame:Hide()")
        st.useWorldMap, st.replaceMinimap = False, False
        G.WorldMapChanged()
        G.ApplySettings()


def test_map_layers_says_whose_layers_they_are(extra):
    lua, ns, e = extra
    G = ns.GPS
    assert str(G.LayersTitle()) == "Map layers: GPS map"
    assert str(e.LayersTitle()) == "Map layers: extra window"
    for g, title in ((G, "Map layers: GPS map"), (e, "Map layers: extra window")):
        b = g.groupOf.mapLayers.button
        b._scripts.OnEnter(b)
        assert str(lua.eval("GameTooltip._text")) == title
    # (a right-click flyout's: a layer's own, and Map Layers')
    G.OpenMenuFlyout("layer_caves", G.QuickById("layer_caves").button)
    assert str(G.menuFlyout.title._text) == "Cave entrances (GPS map)"
    G.CloseMenuFlyout()


def test_options_switches_change_the_window_picked_and_a_flyout_its_own(extra):
    lua, ns, e = extra
    G, O, st = ns.GPS, ns.Options, ns.settings.gps
    O.Show()
    try:
        assert O.layerWindow == "map"  # (the GPS map's each time the options open)
        spec = O.SettingSpec("layerCaves").spec
        O.layerWindow = "extra"
        version = e.drawVersion
        spec.set(False)
        O.Apply()
        assert st.layersExtra.layerCaves is False and st.layerCaves is True
        assert not e.LayerOn("caves") and G.LayerOn("caves") and e.drawVersion > version  # (drawn again)
        assert spec.get() is False
        O.layerWindow = "map"
        assert spec.get() is True
        # (a map menu flyout from the GPS map, the options picking the extra window meanwhile: the GPS map's)
        O.layerWindow = "extra"
        f = G.OpenMenuFlyout("layer_caves", G.QuickById("layer_caves").button)
        row = next(r for r in f.lines.values() if r.spec and str(r.spec.key) == "layerCaves")
        assert row.box.GetChecked(row.box) is True  # (the GPS map's: shown)
        G.FlyoutActivate(row, False)
        assert st.layerCaves is False and st.layersExtra.layerCaves is False and not G.LayerOn("caves")
        assert O.layerWindow == "extra" and O.layerWindowNow is None
        G.FlyoutActivate(row, True)
        assert st.layerCaves is True
        G.CloseMenuFlyout()
        # (Quest areas on the minimap: the minimap's own Quest areas, whichever is picked; the old key along)
        qm = O.SettingSpec("layerQuestAreasMinimap").spec
        qm.set(False)
        assert st.layersMinimap.layerQuestAreas is False and st.layerQuestAreasMinimap is False
        qm.set(True)
        assert st.layersMinimap.layerQuestAreas is True and st.layerQuestAreasMinimap is True
        st.layersExtra.layerCaves = True
    finally:
        O.layerWindow = "map"
        lua.execute("AGPS_NS.Options.Toggle()")


def test_minimal_sets_every_window_and_skip_puts_each_back(extra):
    lua, ns, e = extra
    S, st = ns.Setup, ns.settings.gps
    st.layersExtra.layerOre = False  # (a window's own, different: put back as it was)
    st.layersMinimap.poiTaxi = False
    before = {w: _shown(ns, w) for w in WINDOWS}
    S.Open()
    lua.globals().AGPS_CLICK = lua.eval('function(b) b:GetScript("OnClick")(b, "LeftButton") end')
    S.SetPreset("minimal")
    for w in WINDOWS:
        assert {k for k, v in _shown(ns, w).items() if v} == {"route", "stops", "party"}, w
    assert S.MinimalLayers() and not e.LayerOn("caves")
    st.layersExtra.layerCaves = True  # (one window with a layer on: not Minimal's)
    assert not S.MinimalLayers()
    st.layersExtra.layerCaves = False
    S.SetPreset("recommended")  # (back from Minimal in the same setup: each window as it was)
    assert {w: _shown(ns, w) for w in WINDOWS} == before
    S.SetPreset("minimal")
    S.Close(False)  # (Skip, the X: every window as it was)
    assert {w: _shown(ns, w) for w in WINDOWS} == before
    st.layersExtra.layerOre, st.layersMinimap.poiTaxi = True, True


def _redraw(lua, g):
    lua.execute("AGPS_T = (AGPS_T or 1000) + 2")
    g.Redraw()
    g.Update()


def _shown_copies(lua, ns, g):
    pool = ns.OtherPins.PoolOf(g)
    return [b for b in pool.copies.values() if b._shown]


def test_other_addons_icons_show_in_the_extra_window_by_its_own_layer(extra):
    lua, ns, e = extra
    G, st = ns.GPS, ns.settings.gps
    lua.execute("AGPS_POS = { 2254.0, 293.0, 0 }")
    G.Follow()
    e.Follow()
    hbd = lua.globals().AGPS_HBDQ
    icon = lua.eval("AGPS_ICON(136050)")
    hbd.AddWorldMapIconWorld(hbd, "Questie", icon, 0, 293 + 10, 2254, 0)
    try:
        _redraw(lua, G)
        _redraw(lua, e)
        main, mine = _shown_copies(lua, ns, G), _shown_copies(lua, ns, e)
        same = lua.eval("rawequal")
        assert len(main) == 1 and len(mine) == 1 and same(main[0].orig, icon) and same(mine[0].orig, icon)
        assert not same(main[0], mine[0])  # (a copy of its own, on its own map)
        assert same(mine[0].GetParent(mine[0]), e.poiLayer) and same(main[0].GetParent(main[0]), G.poiLayer)
        assert same(ns.OtherPins.copies, ns.OtherPins.PoolOf(G).copies) and ns.OtherPins.used == 1
        # (its own layer: hidden there, the GPS map's still shown)
        e.SetLayer("otherPins", False)
        _redraw(lua, e)
        _redraw(lua, G)
        assert not _shown_copies(lua, ns, e) and len(_shown_copies(lua, ns, G)) == 1
        e.SetLayer("otherPins", True)
        G.SetLayer("otherPins", False)
        _redraw(lua, e)
        _redraw(lua, G)
        assert len(_shown_copies(lua, ns, e)) == 1 and not _shown_copies(lua, ns, G)
        # (a double-click on the extra window's copy: a stop both windows share)
        G.SetLayer("otherPins", True)
        b = _shown_copies(lua, ns, e)[0]
        b._scripts.OnDoubleClick(b, "LeftButton")
        assert e.PendingStop(1) or len(ns.Nav.stops) == 1  # (pending in free view, else the route's)
    finally:
        hbd.RemoveWorldMapIcon(hbd, "Questie", icon)
        ns.OtherPins.index = None
        if e.ClearPending:
            e.ClearPending()
        ns.Nav.Clear()
