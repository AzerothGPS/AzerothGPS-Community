"""The map menu's right-click settings (the map menu redesign, Option A, Kooki3z 2026-12-06): every map menu button's
right-click opens a small flyout beside it with its most-used settings, live and bound to the same saved settings as
the Options window's controls, and a last line, "All settings for this...", that opens Options at their page and
section. The map menu button's own right-click: Map View's settings (no Map View button, Kooki3z 2026-12-06); a new
All Options button; the Options page list in the menu's order (names only, no icons); a first-time hint; the controller; the world map. MenuFlyouts.lua.

- Every button has one (the Quest Route button its own icons, QuestWays.lua), and every link lands on a real section.
- No setting's key is new or renamed: a player's saved settings all still apply.
- It shuts with the map menu, on Escape, when moving, in combat (never opened in combat), and 20 seconds untouched.
"""

import pytest

pytest.importorskip("lupa.lua51")

from test_options import HOME  # noqa: E402

# Every setting's key before Option A (origin/main, 1.4.9): none renamed or dropped, none added by the flyouts.
# (firstStopMarker, routeColorAllStops: 1.4.9's First stop's raid icon and For all stops, Options > Map)
GPS_KEYS = """acceptMapPins acceptShared acceptWay allowSwim alpha approachZoom arrivalEffect arrow arrowBg arrowCombatAlpha
arrowEase arrowHz arrowLocked arrowPoint arrowPx arrowShown arrowSide arrowSize arrowSnap arrowStyle arrowTattoo arrowTilt
arrowToStop autoPauseRouting autoPauseSeconds avoidElites avoidHighZones avoidHostile avoidNoGo buildingGrid centerMapAlpha
centerMapArt centerMapArtOutside centerMapFade centerMapKeep centerMapOutlines centerMapRotate centerMapShape
centerMapShapeAuto centerMapSize centerMapToggle centerMapToggleCombat centerMapUnlocked centerMapX centerMapY
centerMapZoom charm charmSwing cityGrid cityIconSize cityKeepOrder clickThroughCombat clickThroughMoving collectorReminder
combatAlpha
combatHideArrow combatHideMap companionsInMenu copyPins copyRoads copyRoutes copyWalls dirLocked dirShown
dirStopsOnly dirTextScale dirTextStyle distanceUnits dungeonPathColor dungeonRoute eliteOffset escClosesMap
expertJumper extraWindow fadeMoving fastestOrder firstStopMarker flightMapRing floorPicker flyAllowance followOnMove freeSize gentleBackground
guideStepsAhead heightProfile herbIconOpacity hz iconSize iconStack iconYdCaves iconYdCity iconYdHerbs iconYdInstances
iconYdMailboxes iconYdOre iconYdPins iconYdPoi iconYdQuests iconYdTaxi importKeepOrder interiorHoldSec interiorZoomYd interiors
jumpBlessingOfProtection jumpDivineProtection jumpDivineShield jumpIceBlock keyBlockedInCombat layerCaves layerCity
layerCityIcons layerDocks layerHerbs layerInstances layerMailboxes layerNpcs layerOre layerQuestAreas layerQuestAreasMinimap layerQuestTurnins
layerQuests layerRoute layerStops lockSize locked minimapIcons minimapRoute minimapShape movingAlpha navCloseClears
navPanelAlign navPanelAlpha navPanelDetached navPanelHideButtons navPanelLocked navPanelWidth navPanelWrap
noMapInsides nodeAvailable nodeFilter oreIconOpacity otherAddonPins padControl padLegend pinning poiLabels poiPoi
poiTaxi point questAreaShiftClick questAutoReroute questLevelOrder questObjectivesOnly questPickRoute
questTrackedOnly questTurninsOnly questZoneOnly questing quietChat reopenFollow replaceMinimap
replaceMinimapCollapseOnCombat replaceMinimapCollapseOnMove replaceMinimapHide replaceMinimapIdle
replaceMinimapKeepSquare replaceMinimapLogo replaceMinimapLogoKeep replaceMinimapLogoUnlocked replaceMinimapNoBorder
replaceMinimapResume replaceMinimapRoute replaceMinimapSize rerouteSeconds roadTolerance rotate roughFirst roundIcons
routeColor routeColorAllStops routeSlopeShade safeDropYd seamContinentAt seamContinentBlend seamExploredOnly seamTerrainBlend
seamWorldAt seamWorldBlend searchCommonNpcs searchEnemies shareRouteSpf shopAutoBuy shopBank shopButton shopReminder shopRepair shopSpendPct showAvoided showCoords showCrosshair
showCustomPins showDungeonPaths showParty showRoads showWalls shown size stepsAll stepsCollapsed stopsAhead
stutterPause style svFlightOffer targetNpcButton targetNpcMarkGroup targetNpcMarkSolo taxiIconSize terrainZoomOut
texturedInteriors useClassSpells useFlights useHearthstone usePartyPortals useQuestieData useTeleports
useWaterWalking useWorldMap volunteerRole waypointUI waypointUIPins windowButtons windowClose windowFrame windowTint
worldGrid zoom""".split() + ["farmNodeCooldown", "farmRespawnMin", "farmLoopNodesOnly", "farmWholeLoop"] + [  # (1.4.9: Skip nodes reached in the last 10 minutes, new since)
    "useBoats", "useZeppelins", "useTram", "teleportsPermanentOnly"] + [  # (1.4.10, item 12: each kind of ride, permanent items only)
    "mapTips"] + [  # (1.4.10, item 252: a tip when the map menu opens, MapTips.lua)
    "perfPreset", "perfAuto", "perfBackgroundMs", "perfRouteMs", "perfLoadMs", "perfLinkMs", "perfWaterMs", "perfOutlineMs",
    "perfGlideHz", "perfMinimapHz", "perfLoopAhead", "perfStillSeconds", "perfLoadLater"] + [  # (1.4.12: Options > Performance's presets and knobs, added)
    "questAreaFillOpacity"] + [  # (1.4.13: Quest area fill opacity, added)
    "questAddNew", "questAddTurnins",  # (1.4.16: Add new quests / Add turn-ins to the current quest route, added)
    "questIncludePickups"]  # (1.4.17: Include quests to pick up, added)


@pytest.fixture(scope="module")
def game():
    from azerothgps.gameharness import start
    lua, ns = start()
    ns.Nav.FUN = False
    st = ns.settings.gps
    st.shown = True
    ns.GPS.ApplySettings()
    return lua, ns


@pytest.fixture
def g(game):
    lua, ns = game
    yield lua, ns
    ns.GPS.CloseMenuFlyout()
    lua.execute("InCombatLockdown = function() return false end IsPlayerMoving = nil")
    opts = lua.eval("AzerothGPSOptions")
    if opts:
        opts.Hide(opts)


def _vals(t):
    return [t[i] for i in range(1, len(t) + 1)] if t else []


def _menu_ids(ns):
    """Every map menu button of ours: the quick buttons (not a group's members, the map editing tools', companions' or
    searches'), and the groups."""
    G = ns.GPS
    out = []
    for t in G.QUICK.values():
        tid = str(t.id)
        if t.nested or t.companion or t.custom or t.dev or t.wallDev or t.edit:
            continue
        if G.QuickGroupSlotOf(tid):
            continue
        out.append(tid)
    out += [str(k) for k in G.groupOf.keys()]
    return out


def _button(ns, sid):
    G = ns.GPS
    if sid == "mapView":  # (the map menu button's right-click)
        return G.mapButton
    t = G.QuickById(sid)
    if t and t.button:
        return t.button
    return G.groupOf[sid].button


def _right_click(b):
    b._scripts.OnClick(b, "RightButton")


def _lines(ns):
    return _vals(ns.GPS.menuFlyout.lines)


def _line(ns, key):
    (r,) = [r for r in _lines(ns) if r.spec and str(r.spec.key) == key]
    return r


def test_every_map_menu_button_has_a_flyout(g):
    lua, ns = g
    G = ns.GPS
    ids = _menu_ids(ns)
    # (the buttons with no settings before: Search, Quick Find, Pause Routing, Import and Share; and the new two)
    for want in ("search", "quickFind", "pauseRoute", "import", "mapLayers", "gather", "allOptions", "hearth",
                 "questRoute", "styles", "city", "report", "rxpRoute", "zygorRoute", "flowupRoute"):
        assert want in ids, want
    for sid in ids:
        b = _button(ns, sid)
        assert b.agpsRightClick, sid  # (the controller's X: its right-click, Pad.MenuRun)
        assert "RightButtonUp" in _vals(b._clicks), sid
        if sid == "questRoute":  # (its own: the toggle icons, QuestWays.lua)
            assert G.FlyoutFor(sid) is None
            continue
        fid = G.FlyoutFor(sid)
        assert fid, sid
        _right_click(b)
        f = G.menuFlyout
        assert G.MenuFlyoutOpen() and str(f.fid) == fid, sid
        assert lua.eval("rawequal")(f.owner, b)
        lines = _lines(ns)
        # (3 to 6 settings or so, then the link)
        assert str(lines[-1].kind) == "link", sid
        if fid not in ("customSearch", "quickFind"):
            assert 1 <= len(lines) - 1 <= 9, (sid, len(lines))
        # (Map Layers' own and its buttons' say whose layers they are, 1.4.16: each map window its own)
        title = str(G.MENU_FLYOUTS[fid].title)
        if sid in ("mapLayers", "layersShowAll", "layersHideAll"):
            title = "Map layers: GPS map"
        elif sid.startswith("layer"):
            title += " (GPS map)"
        assert str(f.title._text) == title, sid
        _right_click(b)  # (again: shut)
        assert not G.MenuFlyoutOpen(), sid
    # a group's members share its flyout: Herbs and Ore in Herbs, Ore and Farming; Map Layers' buttons their own kind's
    assert G.FlyoutFor("herbs") == "herbs" and G.FlyoutFor("ore") == "ore" and G.FlyoutFor("farm") == "gather"
    assert G.FlyoutFor("layer_quests") == "layer_quests" and G.FlyoutFor("style_minimap") == "mapView"


def test_the_flyouts_hold_the_asked_for_settings(g):
    lua, ns = g
    G = ns.GPS

    def keys(fid):
        return [str(r.key) for r in _vals(G.FlyoutRows(fid))]

    assert keys("search") == ["searchEnemies", "useQuestieData", "searchCommonNpcs"]
    assert keys("pauseRoute") == ["autoPauseRouting", "autoPauseSeconds", "stutterPause"]
    assert keys("import")[:3] == ["acceptWay", "acceptMapPins", "acceptShared"]
    assert keys("gather") == ["layerHerbs", "herbIconOpacity", "layerOre", "oreIconOpacity", "farmNodeCooldown",
                              "farmRespawnMin", "farmLoopNodesOnly"]
    assert keys("mapLayers") == ["iconSize", "roundIcons", "iconStack"]  # (Icon stack: item 253, Kooki3z 2026-12-10)
    assert keys("mapView") == ["style", "rotate", "approachZoom", "seamExploredOnly", "useWorldMap"]
    kinds = {str(r.key): str(r.kind) for fid in ("mapLayers", "layer_quests", "gather") for r in _vals(G.FlyoutRows(fid))}
    assert kinds["iconSize"] == "choice" and kinds["herbIconOpacity"] == "slider" and kinds["layerQuests"] == "check"
    # Quick Find: which places it lists, a line each
    qf = _vals(G.FlyoutRows("quickFind"))
    assert len(qf) >= 4 and all(str(r.kind) == "check" for r in qf)


def test_every_all_settings_link_lands_on_a_section_that_exists(g):
    lua, ns = g
    G, O = ns.GPS, ns.Options
    O.EnsureBuilt()
    for fid, d in G.MENU_FLYOUTS.items():
        assert O.HasSection(d.page, d.section), (fid, d.page, d.section)
    assert not O.HasSection("Layers", "No such section")
    # the link itself: the flyout shut, Options open at that page
    for sid, page in (("search", "General"), ("import", "Routing"), ("mapView", "Map"), ("pauseRoute", "Performance")):
        _right_click(_button(ns, sid))
        link = _lines(ns)[-1]
        assert str(link.text._text) == "All settings for this..."
        link._scripts.OnClick(link)
        assert not G.MenuFlyoutOpen()
        assert O.IsShown() and O.CurrentPage() == O.pages[page].index, sid
        lua.execute("AzerothGPSOptions:Hide()")


def test_no_setting_key_changed_and_each_flyout_line_is_an_options_control(g):
    lua, ns = g
    G, O = ns.GPS, ns.Options
    # every saved setting's key as before: none renamed, dropped or added
    assert sorted(str(k) for k in ns.DEFAULTS.gps.keys()) == sorted(GPS_KEYS)
    home = {k for keys in HOME.values() for k in keys.split()}
    for fid, d in G.MENU_FLYOUTS.items():
        for key in _vals(d["keys"]):
            key = str(key)
            assert key in GPS_KEYS and key in home, (fid, key)
            c = O.SettingSpec(key)
            assert c is not None and c.spec is not None and not c.mirror, (fid, key)
    # (the second control is the Options control's own: the same get and set)
    c = O.SettingSpec("layerQuests")
    row = next(r for r in _vals(G.FlyoutRows("layer_quests")) if str(r.key) == "layerQuests")
    assert lua.eval("rawequal")(row.get, c.spec.get) and lua.eval("rawequal")(row.set, c.spec.set)


def test_a_check_box_changes_the_setting_and_options_follow(g):
    lua, ns = g
    G, O, st = ns.GPS, ns.Options, ns.settings.gps
    was = st.layerQuests
    try:
        st.layerQuests = True
        _right_click(_button(ns, "layers_questsGather"))
        r = _line(ns, "layerQuests")
        assert r.box._checked is True
        r.box._checked = False  # (the game ticks it, then OnClick)
        r.box._scripts.OnClick(r.box)
        assert st.layerQuests is False
        # Options' own control for it shows the same
        c = O.SettingSpec("layerQuests")
        assert c.control._checked is False
        # the dependent line went gray: Quest areas needs Quests
        qa = _line(ns, "layerQuestAreas")
        assert qa.agpsOn is False and qa.box._enabled is False
        r.box._checked = True
        r.box._scripts.OnClick(r.box)
        assert st.layerQuests is True and _line(ns, "layerQuestAreas").agpsOn is True
    finally:
        st.layerQuests = was


def test_a_slider_and_a_choice_set_their_settings(g):
    lua, ns = g
    G, st = ns.GPS, ns.settings.gps
    was = (st.herbIconOpacity, st.iconSize, st.layerHerbs)
    try:
        st.layerHerbs = True
        _right_click(_button(ns, "gather"))
        s = _line(ns, "herbIconOpacity")
        s.slider._scripts.OnValueChanged(s.slider, 40)
        assert st.herbIconOpacity == 40 and str(s.value._text) == "40%"
        G.CloseMenuFlyout()
        _right_click(_button(ns, "mapLayers"))
        c = _line(ns, "iconSize")
        st.iconSize = "small"
        G.menuFlyout.Refresh(G.menuFlyout)
        c.pick._scripts.OnClick(c.pick, "LeftButton")
        assert st.iconSize == "medium"
        c.pick._scripts.OnClick(c.pick, "RightButton")
        c.pick._scripts.OnClick(c.pick, "RightButton")
        assert st.iconSize == "xlarge"  # (round at the ends)
        assert "Extra large" in str(c.pick.label._text)
    finally:
        st.herbIconOpacity, st.iconSize, st.layerHerbs = was


def test_a_gray_line_changes_nothing(g):
    lua, ns = g
    G, st = ns.GPS, ns.settings.gps
    was = (st.layerHerbs, st.herbIconOpacity)
    try:
        st.layerHerbs = False
        st.herbIconOpacity = 80
        _right_click(_button(ns, "gather"))
        s = _line(ns, "herbIconOpacity")
        assert s.agpsOn is False
        assert not G.FlyoutActivate(s, 30) and st.herbIconOpacity == 80
    finally:
        st.layerHerbs, st.herbIconOpacity = was


def test_quick_finds_flyout_picks_which_places_it_lists(g):
    lua, ns = g
    G, S = ns.GPS, ns.Searches
    r = _vals(S.List())[0]
    rid = str(r.id)
    try:
        assert any(str(e.label) == str(S.Name(r)) for e in _vals(G.QuickFindEntries()))
        _right_click(_button(ns, "quickFind"))
        line = next(x for x in _lines(ns) if x.spec and str(x.spec.search) == rid)
        assert line.box._checked is True
        line.box._checked = False
        line.box._scripts.OnClick(line.box)
        assert str(S.Place(S.Get(rid)[0])) == "hidden"
        # not in Quick Find, and no map menu button either: kept in the list
        assert not any(str(e.label) == str(S.Name(r)) for e in _vals(G.QuickFindEntries()))
        assert G.QuickById("cs:" + rid) is None and S.Get(rid)[0] is not None
        line.box._checked = True
        line.box._scripts.OnClick(line.box)
        assert str(S.Place(S.Get(rid)[0])) == "quickFind"
    finally:
        S.SetPlace(rid, "quickFind")


def test_it_shuts_with_the_menu_on_escape_moving_in_combat_and_untouched(g):
    lua, ns = g
    G = ns.GPS
    f = None

    def open_():
        nonlocal f
        b = _button(ns, "search")
        b.Show(b)  # (the menu's drawer may have tucked it in: shown, as it is while it's clicked)
        _right_click(b)
        f = G.menuFlyout
        assert G.MenuFlyoutOpen()

    # the map menu shut (its 20 seconds, a click on the map) and G.CloseMapMenus (starting to move with the map closed)
    open_()
    G.CloseMapMenus()
    assert not G.MenuFlyoutOpen()
    open_()
    G.mapMenu.Show(G.mapMenu)
    G.mapMenu._scripts.OnHide(G.mapMenu)
    assert not G.MenuFlyoutOpen()
    # Escape: it alone, the key taken from the game (not the map nor the game's menu)
    open_()
    assert f._keyboard is True
    f._scripts.OnKeyDown(f, "ESCAPE")
    assert not G.MenuFlyoutOpen() and f._propagate is False
    # another key goes on to the game
    open_()
    f._scripts.OnKeyDown(f, "W")
    assert G.MenuFlyoutOpen() and f._propagate is True
    # combat: shut, and never opened in it
    f._scripts.OnEvent(f, "PLAYER_REGEN_DISABLED")
    assert not G.MenuFlyoutOpen()
    lua.execute("InCombatLockdown = function() return true end")
    _right_click(_button(ns, "search"))
    assert not G.MenuFlyoutOpen()
    lua.execute("InCombatLockdown = function() return false end")
    # starting to move
    open_()
    lua.execute("IsPlayerMoving = function() return true end")
    f._scripts.OnUpdate(f, 0.1)
    assert not G.MenuFlyoutOpen()
    lua.execute("IsPlayerMoving = nil")
    # 20 seconds untouched (the mouse away)
    open_()
    lua.globals().AGPS_TMP = f
    lua.execute("AGPS_TMP.IsMouseOver = function() return false end AGPS_TMP = nil")
    for _ in range(19):
        f._scripts.OnUpdate(f, 1.0)
    assert G.MenuFlyoutOpen()
    f._scripts.OnUpdate(f, 1.5)
    assert not G.MenuFlyoutOpen()
    # its button gone (the map closed)
    open_()
    b = f.owner
    b.Hide(b)
    f._scripts.OnUpdate(f, 0.1)
    assert not G.MenuFlyoutOpen()
    b.Show(b)
    # a click anywhere else
    open_()
    lua.globals().AGPS_TMP = b
    lua.execute("AGPS_TMP.IsMouseOver = function() return false end AGPS_TMP = nil")
    f._scripts.OnEvent(f, "GLOBAL_MOUSE_DOWN")
    assert not G.MenuFlyoutOpen()


def _hover_lines(lua, b):
    lua.execute("AGPS_MF_TIP = {} AGPS_MF_ADD = GameTooltip.AddLine "
                "GameTooltip.AddLine = function(_, t) AGPS_MF_TIP[#AGPS_MF_TIP + 1] = tostring(t) end")
    try:
        b._scripts.OnEnter(b)
        tip = lua.eval("AGPS_MF_TIP")
        return [str(x) for x in _vals(tip)]
    finally:
        lua.execute("GameTooltip.AddLine = AGPS_MF_ADD")


def test_every_map_menu_button_says_right_click_in_its_tooltip(g):
    # (Kooki3z on live 2026-12-06: "Search Places is missing right click for settings tooltip"; Import and Share was too)
    lua, ns = g
    want = str(ns.L["Right-click: its settings"])
    for sid in _menu_ids(ns):
        lines = _hover_lines(lua, _button(ns, sid))
        if sid == "questRoute":  # (its own right-click: the toggle icons)
            assert str(ns.L["Right-click: choose how it routes"]) in lines
        else:
            assert want in lines, sid


def _one_right_click_opens_each(lua, ns):
    G = ns.GPS
    fire = lua.eval("AGPS_FIRE")
    for sid in _menu_ids(ns):
        if sid == "questRoute":
            continue
        b = _button(ns, sid)
        for start in (None, "import" if sid != "import" else "hearth"):
            G.CloseMenuFlyout()
            if start:
                _right_click(_button(ns, start))
                assert G.MenuFlyoutOpen(), start
            fire("GLOBAL_MOUSE_DOWN", "RightButton")  # (the press first, the click on its release)
            _right_click(b)
            f = G.menuFlyout
            assert G.MenuFlyoutOpen() and str(f.fid) == str(G.FlyoutFor(sid)), (sid, start)
            assert lua.eval("rawequal")(f.owner, b), (sid, start)
        _right_click(b)  # (and a second one shuts it)
        assert not G.MenuFlyoutOpen(), sid


def test_one_right_click_opens_every_buttons_flyout(g):
    # (Kooki3z on live 2026-12-06: Search Places "requires 2 right clicks")
    lua, ns = g
    _one_right_click_opens_each(lua, ns)


def test_one_right_click_opens_it_in_world_map_mode_too(g):
    from test_world_map_host import SETUP

    lua, ns = g
    G, st = ns.GPS, ns.settings.gps
    lua.execute(SETUP)
    was = (st.useWorldMap, st.shown, st.minimized)
    try:
        st.shown, st.minimized, st.useWorldMap = True, None, True
        G.ApplySettings()
        lua.globals().AzerothGPS_ToggleMap()
        assert G.WorldMapHosted()
        _one_right_click_opens_each(lua, ns)
    finally:
        lua.execute("WorldMapFrame:Hide() ToggleWorldMap = nil")
        st.useWorldMap, st.shown, st.minimized = was
        G.ApplySettings()


def test_search_places_right_click_with_the_search_open(g):
    # (the search opens beside its button where the flyout does, its box holding the keys: one at a time)
    lua, ns = g
    G = ns.GPS
    b = _button(ns, "search")
    b._scripts.OnClick(b, "LeftButton")
    assert G.searchPanel.IsShown(G.searchPanel)
    _right_click(b)
    assert G.MenuFlyoutOpen() and str(G.menuFlyout.fid) == "search"
    assert not G.searchPanel.IsShown(G.searchPanel)
    b._scripts.OnClick(b, "LeftButton")  # (and the search opened shuts the flyout)
    assert G.searchPanel.IsShown(G.searchPanel) and not G.MenuFlyoutOpen()
    G.searchPanel.Hide(G.searchPanel)


def test_a_flyout_left_shown_but_unseen_opens_on_one_right_click(g):
    # (shown under a hidden parent its OnUpdate never shuts it: a right-click must open it, not take it for open)
    lua, ns = g
    G = ns.GPS
    b = _button(ns, "search")
    _right_click(b)
    f = G.menuFlyout
    unseen = lua.eval("function(f, on) if on then f.IsVisible = function() return false end else f.IsVisible = nil end end")
    unseen(f, True)
    try:
        assert f.IsShown(f) and not G.MenuFlyoutOpen()
        assert G.ToggleMenuFlyout("search", b) is True  # (opened, not shut)
    finally:
        unseen(f, False)
    assert G.MenuFlyoutOpen() and str(f.fid) == "search"
    G.CloseMenuFlyout()


def test_one_pop_out_at_a_time(g):
    lua, ns = g
    G = ns.GPS
    G.SetQuickFindOpen(True)
    _right_click(_button(ns, "search"))
    assert G.MenuFlyoutOpen() and not G.quickFindOpen
    G.OpenQuestWays(G.questRouteButton)
    assert G.QuestWaysOpen() and not G.MenuFlyoutOpen()
    _right_click(_button(ns, "import"))
    assert G.MenuFlyoutOpen() and not G.QuestWaysOpen()


def test_no_map_view_button_and_the_all_options_button(g):
    lua, ns = g
    G, O = ns.GPS, ns.Options
    # (Kooki3z 2026-12-06: "remove the map view button, make the map menu itself right click shows the map view quick
    # options": no such button, the column going up as before the redesign)
    assert G.QuickById("mapView") is None and "mapView" not in _menu_ids(ns)
    col = [str(t.id) for t in _vals(G.QuickSlots()) if G.QuickPlace(str(t.id)) == "menuUp"]
    # (1.4.10: Report a Problem for everyone, Kooki3z 2026-12-08: its "?" above Gather; Saved Routes in Map Layers >
    # Route since item 257)
    assert col == ["search", "quickFind", "mapLayers", "gather", "report"], col
    ao = G.QuickById("allOptions")
    assert str(ao.label) == "All Options" and G.QuickPlace("allOptions") == "menuRight"
    # All Options last in the row going right
    row = [str(t.id) for t in _vals(G.QuickSlots()) if G.QuickPlace(str(t.id)) == "menuRight"]
    assert row[-1] == "allOptions", row
    # All Options' click: the Options window
    ao.button._scripts.OnClick(ao.button)
    assert O.IsShown()
    # both have rows in Options > Keys and buttons, like every other button
    O.Refresh()
    ids = [str(c.id) for c in lua.eval(
        "function(t) local o = {} for _, c in ipairs({ t:GetChildren() }) do o[#o + 1] = c end return o end")(
        O.quickTable).values() if c._shown and c.id is not None]
    assert "mapView" not in ids and "allOptions" in ids


def _map_button_right_click_opens_map_view(lua, ns):
    G = ns.GPS
    mb, menu = G.mapButton, G.mapMenu
    fire = lua.eval("AGPS_FIRE")
    assert "RightButtonUp" in _vals(mb._clicks) and "LeftButtonUp" in _vals(mb._clicks)
    for open_menu in (False, True):
        G.CloseMenuFlyout()
        menu.SetShown(menu, open_menu)
        fire("GLOBAL_MOUSE_DOWN", "RightButton")
        mb._scripts.OnClick(mb, "RightButton")  # (one right-click)
        f = G.menuFlyout
        assert G.MenuFlyoutOpen() and str(f.fid) == "mapView", open_menu
        assert lua.eval("rawequal")(f.owner, mb)
        assert bool(menu.IsShown(menu)) == open_menu  # (the menu as it was: only its left-click opens or shuts it)
        lines = _lines(ns)
        assert [str(r.spec.key) for r in lines if r.spec] == ["style", "rotate", "approachZoom", "seamExploredOnly",
                                                             "useWorldMap"]
        assert str(lines[-1].kind) == "link"
        mb._scripts.OnClick(mb, "RightButton")  # (and again: shut)
        assert not G.MenuFlyoutOpen()
    # from another button's flyout: one right-click
    menu.Show(menu)
    _right_click(_button(ns, "import"))
    fire("GLOBAL_MOUSE_DOWN", "RightButton")
    mb._scripts.OnClick(mb, "RightButton")
    assert G.MenuFlyoutOpen() and str(G.menuFlyout.fid) == "mapView"
    # its left-click: the menu opened and shut as before, the flyout shut
    mb._scripts.OnClick(mb, "LeftButton")
    assert not G.MenuFlyoutOpen() and not menu.IsShown(menu)
    mb._scripts.OnClick(mb, "LeftButton")
    assert menu.IsShown(menu)
    menu.Hide(menu)


def test_the_map_menu_buttons_right_click_opens_map_view(g):
    lua, ns = g
    _map_button_right_click_opens_map_view(lua, ns)
    # and its tooltip says so
    lines = _hover_lines(lua, ns.GPS.mapButton)
    assert str(ns.L["Right-click: map view settings"]) in lines


def test_the_map_menu_buttons_right_click_in_world_map_mode(g):
    from test_world_map_host import SETUP

    lua, ns = g
    G, st = ns.GPS, ns.settings.gps
    lua.execute(SETUP)
    was = (st.useWorldMap, st.shown, st.minimized)
    try:
        st.shown, st.minimized, st.useWorldMap = True, None, True
        G.ApplySettings()
        lua.globals().AzerothGPS_ToggleMap()
        assert G.WorldMapHosted()
        _map_button_right_click_opens_map_view(lua, ns)
    finally:
        lua.execute("WorldMapFrame:Hide() ToggleWorldMap = nil")
        st.useWorldMap, st.shown, st.minimized = was
        G.ApplySettings()


def test_map_views_flyout_shuts_like_the_others(g):
    # (Escape, starting to walk, 20 seconds untouched, combat: as every flyout)
    lua, ns = g
    G = ns.GPS
    mb = G.mapButton

    def opened():
        G.CloseMenuFlyout()
        mb._scripts.OnClick(mb, "RightButton")
        assert G.MenuFlyoutOpen()
        return G.menuFlyout

    f = opened()
    f._scripts.OnKeyDown(f, "ESCAPE")
    assert not G.MenuFlyoutOpen()
    f = opened()
    lua.execute("IsPlayerMoving = function() return true end")
    try:
        f._scripts.OnUpdate(f, 0.02)
        assert not G.MenuFlyoutOpen()
    finally:
        lua.execute("IsPlayerMoving = nil")
    f = opened()
    f._scripts.OnUpdate(f, 0)
    f.idle = G.FLYOUT_IDLE
    lua.eval("function(f) f.IsMouseOver = function() return false end end")(f)
    lua.eval("function(b) b.IsMouseOver = function() return false end end")(mb)
    try:
        f._scripts.OnUpdate(f, 0.02)
        assert not G.MenuFlyoutOpen()
    finally:
        lua.eval("function(f) f.IsMouseOver = nil end")(f)
        lua.eval("function(b) b.IsMouseOver = nil end")(mb)
    f = opened()
    f._scripts.OnEvent(f, "PLAYER_REGEN_DISABLED")
    assert not G.MenuFlyoutOpen()
    lua.execute("InCombatLockdown = function() return true end")
    try:
        mb._scripts.OnClick(mb, "RightButton")
        assert not G.MenuFlyoutOpen()  # (never opened in combat)
    finally:
        lua.execute("InCombatLockdown = function() return false end")


def test_the_first_time_the_menu_opens_it_says_right_click_once(g):
    lua, ns = g
    G = ns.GPS
    ns.db.menuFlyoutHinted = None
    m = G.mapMenu
    m.Hide(m)
    G.mapButton._scripts.OnClick(G.mapButton)
    m._scripts.OnShow(m)
    h = G.flyoutHint
    assert h is not None and h._shown and str(h.text._text) == "Right-click any button for its settings."
    assert ns.db.menuFlyoutHinted is True
    # a flyout opened puts it away; never again
    _right_click(_button(ns, "search"))
    assert not h._shown
    G.CloseMenuFlyout()
    m.Hide(m)
    m._scripts.OnShow(m)
    assert not h._shown
    m.Hide(m)


def test_in_world_map_mode_too(g):
    from test_world_map_host import SETUP

    lua, ns = g
    G, st = ns.GPS, ns.settings.gps
    lua.execute(SETUP)
    was = (st.useWorldMap, st.shown, st.minimized)
    try:
        st.shown, st.minimized, st.useWorldMap = True, None, True
        G.ApplySettings()
        lua.globals().AzerothGPS_ToggleMap()
        assert G.WorldMapHosted()
        b = _button(ns, "layers_travel")
        _right_click(b)
        f = G.menuFlyout
        assert G.MenuFlyoutOpen()
        assert lua.eval("rawequal")(f.GetParent(f), b.GetParent(b))  # (with the map's buttons, in the world map)
        assert f._level > 5  # (over the map's buttons: in its canvas by level alone)
        r = _line(ns, "layerDocks")
        before = st.layerDocks
        r.box._checked = not (before is not False)
        r.box._scripts.OnClick(r.box)
        assert (st.layerDocks is not False) != (before is not False)
        st.layerDocks = before
    finally:
        lua.execute("WorldMapFrame:Hide() ToggleWorldMap = nil")
        st.useWorldMap, st.shown, st.minimized = was
        G.ApplySettings()


def test_with_a_controller_x_opens_it_and_the_pad_works_it(g):
    lua, ns = g
    G, st = ns.GPS, ns.settings.gps
    was = (st.layerHerbs, st.herbIconOpacity)
    has = lua.eval("function(k) return { [k] = true } end")
    try:
        st.layerHerbs = True
        st.herbIconOpacity = 50
        _right_click(_button(ns, "gather"))  # (X on the button in focus: its right-click, Pad.MenuRun)
        assert G.MenuFlyoutPad(has("panDown"))
        assert G.FlyoutSelected() is not None and str(G.FlyoutSelected().spec.key) == "layerHerbs"
        assert G.MenuFlyoutPad(has("select"))  # (A: the check box)
        assert st.layerHerbs is False
        assert G.MenuFlyoutPad(has("select"))
        assert st.layerHerbs is True
        G.MenuFlyoutPad(has("panDown"))
        assert str(G.FlyoutSelected().spec.key) == "herbIconOpacity"
        G.MenuFlyoutPad(has("panRight"))
        assert st.herbIconOpacity == 55
        G.MenuFlyoutPad(has("panUp"))
        G.MenuFlyoutPad(has("panUp"))  # (round: the link)
        assert str(G.FlyoutSelected().kind) == "link"
        assert G.MenuFlyoutPad(has("back"))
        assert not G.MenuFlyoutOpen()
        assert G.MenuFlyoutPad(has("back")) is None  # (shut: the map menu's own again)
    finally:
        st.layerHerbs, st.herbIconOpacity = was


def test_options_list_follows_the_map_menu_without_icons(g):
    lua, ns = g
    O = ns.Options
    O.EnsureBuilt()
    tabs = _vals(O.tabs)[: O.builtInPages]
    by_y = sorted(tabs, key=lambda t: -float(t.listY))
    assert [str(t.id) for t in by_y] == [str(x) for x in _vals(O.PAGE_ORDER)]
    assert [str(x) for x in _vals(O.PAGE_ORDER)][:4] == ["General", "Layers", "Routing", "Map"]
    # no page has an icon, General's included (Kooki3z, 2026-12-06): only the names, all at the list's left edge
    assert [str(t.id) for t in tabs if t.icon] == []
    assert O.PAGE_ICONS is None and O.PageIcon is None
    # the pages keep their numbers (O.ShowPage, companions): only where they show in the list moved
    assert O.pages.General.index == 1 and O.pages.Map.index == 2 and O.pages.Layers.index == 3
    # a controller goes down the list as it shows
    PO = ns.PadOptions
    if PO and PO.ListItems:
        items = _vals(PO.ListItems())
        assert [str(t.id) for t in items if t.id is not None][:4] == ["General", "Layers", "Routing", "Map"]


def test_the_help_tutorial_says_so():
    from pathlib import Path
    src = (Path(__file__).resolve().parents[2] / "addon" / "AzerothGPS" / "Tutorial.lua").read_text(encoding="utf-8")
    assert 'L["Right-click any button in the map menu for its settings, and a link to all of them here."]' in src


def test_draw_a_farming_areas_right_click_stays_its_whole_zone_and_its_group_keeps_the_flyout():
    """Draw a Farming Area's right-click is its own (every node in the zone, test_farming_whole_zone.py), not its group's
    settings flyout; the Herbs, Ore and Farming button's right-click still opens that flyout."""
    from test_farming_whole_zone import _check_zone_loop, _open_farm_button, _start_zone
    lua, ns, want = _start_zone()
    G = ns.GPS
    farm = _open_farm_button(lua, ns)
    assert farm.button.agpsRightClick
    _right_click(farm.button)
    assert not G.MenuFlyoutOpen()
    _check_zone_loop(lua, ns, want)
    lines = lua.eval("""function(b)
      local out = {}
      local add = GameTooltip.AddLine
      GameTooltip.AddLine = function(self, t, ...) out[#out + 1] = tostring(t) return add(self, t, ...) end
      b:GetScript("OnEnter")(b)
      GameTooltip.AddLine = add
      return out
    end""")
    said = list(lines(farm.button).values())
    assert "Right-click: route every node in this zone." in said and "Right-click: its settings" not in said
    _open_farm_button(lua, ns)
    _right_click(_button(ns, "gather"))
    assert G.MenuFlyoutOpen() and str(G.menuFlyout.fid) == "gather"


# (Kooki3z on live 2026-12-06: "when these pop ups are up, it only closes on right click. Also close it if any button is
# left clicked as well or the map is closed/collapsed to minimap")
def _over(lua, f, on):
    """The mouse over frame `f` (True / False), or as the stand-in game has it (None)."""
    lua.eval("function(f, on) if on == nil then f.IsMouseOver = nil else f.IsMouseOver = function() return on end end end")(
        f, on)


def _left_click_shuts_it(lua, ns):
    G = ns.GPS
    fire = lua.eval("AGPS_FIRE")
    ids = _menu_ids(ns) + ["mapView"]
    for sid in ids:
        b = _button(ns, sid)
        _right_click(_button(ns, "gather"))  # (Herbs, Ore and Farming's, as in his screenshot)
        assert G.MenuFlyoutOpen()
        shown = b._shown
        b.Show(b)  # (as it is while it's clicked)
        _over(lua, b, True)  # (the mouse on that button: its own included)
        try:
            fire("GLOBAL_MOUSE_DOWN", "LeftButton")
            assert not G.MenuFlyoutOpen(), sid
        finally:
            _over(lua, b, None)
            b._shown = shown
    # its own button: the left button down on it shuts it, and its click does its own job (Search Places: the search)
    sb = _button(ns, "search")
    G.searchPanel.Hide(G.searchPanel)
    _right_click(sb)
    _over(lua, sb, True)
    try:
        fire("GLOBAL_MOUSE_DOWN", "LeftButton")
        assert not G.MenuFlyoutOpen()
        sb._scripts.OnClick(sb, "LeftButton")
    finally:
        _over(lua, sb, None)
    assert G.searchPanel.IsShown(G.searchPanel)
    G.searchPanel.Hide(G.searchPanel)
    # a click on the flyout itself keeps it; a right button down on its own button too (its right-click shuts it)
    b = _button(ns, "gather")
    _right_click(b)
    f = G.menuFlyout
    _over(lua, f, True)
    try:
        fire("GLOBAL_MOUSE_DOWN", "LeftButton")
        assert G.MenuFlyoutOpen()
    finally:
        _over(lua, f, None)
    b.Show(b)  # (the menu's drawer may have tucked it in: shown, as it is while it's clicked)
    _over(lua, b, True)
    try:
        fire("GLOBAL_MOUSE_DOWN", "RightButton")
        assert G.MenuFlyoutOpen()
        _right_click(b)
        assert not G.MenuFlyoutOpen()
    finally:
        _over(lua, b, None)


def test_a_left_click_on_any_button_or_the_map_shuts_it(g):
    lua, ns = g
    _left_click_shuts_it(lua, ns)


def test_the_map_closed_shuts_it(g):
    lua, ns = g
    G = ns.GPS
    frame = lua.eval("AzerothGPSFrame")
    _right_click(_button(ns, "gather"))
    assert G.MenuFlyoutOpen()
    frame._scripts.OnHide(frame)  # (the map's window closed)
    assert not G.MenuFlyoutOpen()
    _right_click(_button(ns, "import"))
    G.hudLayer._scripts.OnHide(G.hudLayer)
    assert not G.MenuFlyoutOpen()


def test_collapsed_to_the_minimap_shuts_it(g):
    from test_map_redraw import MM_SETUP

    lua, ns = g
    G, st = ns.GPS, ns.settings.gps
    lua.execute(MM_SETUP)
    was = (st.replaceMinimap, st.replaceMinimapKeepSquare)
    try:
        st.replaceMinimap, st.replaceMinimapKeepSquare = True, False
        G.ApplySettings()
        G.SetMinimapExpanded(True)
        assert G.mmState.expanded
        _right_click(_button(ns, "gather"))
        assert G.MenuFlyoutOpen()
        G.SetMinimapExpanded(False)
        assert not G.MenuFlyoutOpen()
    finally:
        st.replaceMinimap, st.replaceMinimapKeepSquare = was
        G.ApplySettings()


def test_in_world_map_mode_a_left_click_or_the_world_map_closed_shuts_it(g):
    from test_world_map_host import SETUP

    lua, ns = g
    G, st = ns.GPS, ns.settings.gps
    lua.execute(SETUP)
    was = (st.useWorldMap, st.shown, st.minimized)
    try:
        st.shown, st.minimized, st.useWorldMap = True, None, True
        G.ApplySettings()
        lua.globals().AzerothGPS_ToggleMap()
        assert G.WorldMapHosted()
        _left_click_shuts_it(lua, ns)
        _right_click(_button(ns, "gather"))
        assert G.MenuFlyoutOpen()
        wm = lua.eval("WorldMapFrame")
        wm._scripts.OnHide(wm)  # (the world map closed)
        assert not G.MenuFlyoutOpen()
    finally:
        lua.execute("WorldMapFrame:Hide() ToggleWorldMap = nil")
        st.useWorldMap, st.shown, st.minimized = was
        G.ApplySettings()


# Each button's own settings (Kooki3z 2026-12-06: "some of these mini menus are the same when really they could be more
# specific to the setting right clicked. for example, only route related ones ... for right clicking route"). Map
# Layers' own: what every icon shares (Icon size); each group and each layer its kind's.
OWN_FLYOUTS = {
    "mapLayers": ("mapLayers", ["iconSize", "roundIcons", "iconStack"]),
    "layersShowAll": ("mapLayers", None),
    "layersHideAll": ("mapLayers", None),
    "layers_route": ("layersRoute", ["layerRoute", "layerStops", "routeColor", "routeColorAllStops", "firstStopMarker",
                                     "heightProfile", "floorPicker", "showAvoided"]),
    "layers_travel": ("layersTravel", ["poiTaxi", "layerDocks", "layerInstances", "layerCaves", "useFlights"]),
    "layers_places": ("layersPlaces", ["poiLabels", "poiPoi", "layerCityIcons", "layerCity", "layerMailboxes",
                                       "showCustomPins", "showParty"]),
    "layers_questsGather": ("layersQuestsGather", ["layerQuests", "layerQuestAreas", "layerQuestTurnins", "layerHerbs", "layerOre",
                                                   "herbIconOpacity", "oreIconOpacity"]),
    # (each layer's button: only its own settings, Kooki3z 2026-12-06: "clicked the top one for party members, got
    # options for pins ... only show relevant settings for that option")
    "layer_route": ("layer_route", ["layerRoute", "routeColor", "routeColorAllStops", "firstStopMarker",
                                    "routeSlopeShade"]),
    "layer_stops": ("layer_stops", ["layerStops"]),
    "layer_heightProfile": ("layer_heightProfile", ["heightProfile"]),
    "layer_floorPicker": ("layer_floorPicker", ["floorPicker"]),
    "layer_avoided": ("layer_avoided", ["showAvoided", "avoidHostile"]),
    "layer_taxi": ("layer_taxi", ["poiTaxi", "taxiIconSize", "iconYdTaxi", "useFlights", "flyAllowance", "flightMapRing"]),
    "layer_docks": ("layer_docks", ["layerDocks"]),
    "layer_instances": ("layer_instances", ["layerInstances", "iconYdInstances"]),
    "layer_dungeonPaths": ("layer_dungeonPaths", ["showDungeonPaths"]),
    "layer_caves": ("layer_caves", ["layerCaves", "iconYdCaves"]),
    "layer_labels": ("layer_labels", ["poiLabels"]),
    "layer_poi": ("layer_poi", ["poiPoi", "iconYdPoi"]),
    "layer_cityIcons": ("layer_cityIcons", ["layerCityIcons", "cityIconSize"]),
    "layer_city": ("layer_city", ["layerCity", "iconYdCity"]),
    "layer_npcs": ("layer_npcs", ["layerNpcs"]),
    "layer_mailboxes": ("layer_mailboxes", ["layerMailboxes", "iconYdMailboxes"]),
    "layer_pins": ("layer_pins", ["showCustomPins", "iconYdPins"]),
    "layer_otherPins": ("layer_otherPins", ["otherAddonPins"]),
    "layer_party": ("layer_party", ["showParty"]),
    "layer_quests": ("layer_quests", ["layerQuests", "iconYdQuests"]),
    "layer_questAreas": ("layer_questAreas", ["layerQuestAreas", "layerQuestAreasMinimap", "questAreaShiftClick",
                                              "questAreaFillOpacity"]),
    "layer_questTurnins": ("layer_questTurnins", ["layerQuestTurnins"]),
    "layer_herbs": ("herbs", ["layerHerbs", "herbIconOpacity", "iconYdHerbs", "farmNodeCooldown", "farmRespawnMin",
                              "farmLoopNodesOnly"]),
    "layer_ore": ("ore", ["layerOre", "oreIconOpacity", "iconYdOre", "farmNodeCooldown", "farmRespawnMin",
                          "farmLoopNodesOnly"]),
    # (Herbs' and Ore's own buttons in Herbs, Ore and Farming: each only its own; the group both)
    "herbs": ("herbs", None),
    "ore": ("ore", None),
    "gather": ("gather", ["layerHerbs", "herbIconOpacity", "layerOre", "oreIconOpacity", "farmNodeCooldown",
                          "farmRespawnMin", "farmLoopNodesOnly"]),
}
NEW_TITLES = ["%s: how far out"]


def test_each_map_layers_button_opens_its_own_settings(g):
    lua, ns = g
    G = ns.GPS
    # every layer and group of Map Layers is listed here: none left on another's
    want = {"layer_" + str(e.id) for e in _vals(G.MAP_LAYERS)} | {"layers_" + str(lg.id) for lg in _vals(G.LAYER_GROUPS)}
    assert want <= set(OWN_FLYOUTS), want - set(OWN_FLYOUTS)
    for sid, (fid, keys) in OWN_FLYOUTS.items():
        assert G.FlyoutFor(sid) == fid, sid
        t = G.QuickById(sid)
        b = t.button if t and t.button else _button(ns, sid)
        assert b.agpsRightClick, sid
        _right_click(b)
        f = G.menuFlyout
        assert G.MenuFlyoutOpen() and str(f.fid) == fid, sid
        lines = _lines(ns)
        assert str(lines[-1].kind) == "link", sid
        got = [str(r.spec.key) for r in lines[:-1]]
        assert 1 <= len(got) <= 8, (sid, got)  # (the Route group's: Route color's two under it, 1.4.9)
        if keys is not None:
            assert got == keys, (sid, got)
        G.CloseMenuFlyout()


def test_no_button_falls_back_on_map_layers_own(g):
    lua, ns = g
    G = ns.GPS
    ids = _menu_ids(ns) + [str(t.id) for t in G.QUICK.values()
                           if t.nested or (G.QuickGroupSlotOf(str(t.id)) and not (t.companion or t.custom or t.dev))]
    shared = sorted(sid for sid in ids if G.FlyoutFor(sid) == "mapLayers")
    assert shared == ["layersHideAll", "layersShowAll", "mapLayers"], shared
    assert G.FlyoutFor("layer_noSuchLayer") is None and G.FlyoutFor("layers_noSuchGroup") is None
    # each layer's button: its own layer's line first, and no other layer's (Party members: no Pins)
    mains = {str(e.id): str(e.key) for e in _vals(G.MAP_LAYERS)}
    for lid, main in mains.items():
        fid = G.FlyoutFor("layer_" + lid)
        assert fid not in ("layersRoute", "layersTravel", "layersPlaces", "layersQuestsGather", "gather"), lid
        keys = [str(r.key) for r in _vals(G.FlyoutRows(fid))]
        assert keys[0] == main, (lid, keys)
        others = set(mains.values()) - {main}
        assert not others & set(keys), (lid, others & set(keys))
    # Icon size: Map Layers' own only
    assert [fid for fid, d in G.MENU_FLYOUTS.items() if "iconSize" in [str(k) for k in _vals(d["keys"])]] == ["mapLayers"]


def test_how_far_out_sliders_say_which_icons_and_the_new_names_are_translated(g):
    lua, ns = g
    G = ns.GPS
    rows = {str(r.key): r for r in _vals(G.FlyoutRows("layer_instances"))}
    assert str(rows["iconYdInstances"].label) == "Dungeons and raids: how far out"
    assert str(rows["layerInstances"].label) == "Dungeons and raids"
    rows = {str(r.key): r for r in _vals(G.FlyoutRows("layer_caves"))}
    assert str(rows["iconYdCaves"].label) == "Cave entrances: how far out"
    import pathlib
    loc = pathlib.Path(__file__).resolve().parents[2] / "addon" / "AzerothGPS" / "Locales"
    for code in ("deDE", "esES", "esMX", "frFR", "itIT", "koKR", "ptBR", "ruRU", "zhCN", "zhTW"):
        text = (loc / (code + ".lua")).read_text(encoding="utf-8")
        for s in NEW_TITLES:
            assert 'L["%s"] = "' % s in text, (code, s)


def _group_members_keep_their_group_out(lua, ns):
    """Every group's buttons, and Map Layers' groups' own columns: a right-click opens that button's flyout beside it,
    the group (and the column it's in) staying out; a click on the flyout keeps it; a left button down on the button
    shuts it, the column still out (Kooki3z 2026-12-06: a right-click in the column shut the menu's group, no flyout)."""
    G = ns.GPS
    fire = lua.eval("AGPS_FIRE")
    same = lua.eval("rawequal")
    checked = 0
    for gid, grp in G.groupOf.items():
        gid = str(gid)
        if grp.keep:  # (Map Editing: open on its own)
            continue
        G.CloseOpenGroup()
        grp.button.Show(grp.button)  # (in the open menu)
        G.ToggleGroup(grp)
        assert same(G.OpenGroupSlot(), grp), gid
        for m in _vals(grp.members):
            mid = str(m.id)
            if not (m.button and m.button._shown and G.FlyoutFor(mid)) or m.rightClick:  # (Draw a Farming Area: its own)
                continue
            targets = [(mid, m.button, None)]
            if m.subMembers:
                targets += [(str(x), G.QuickById(str(x)).button, m) for x in _vals(m.subMembers)]
            for sid, b, parent in targets:
                if parent is not None and not same(G.OpenSubSlot(), parent):
                    G.ToggleSubGroup(parent)
                if parent is not None:
                    assert same(G.OpenSubSlot(), parent) and b._shown, sid
                _over(lua, b, True)
                try:
                    fire("GLOBAL_MOUSE_DOWN", "RightButton")
                    _right_click(b)
                finally:
                    _over(lua, b, None)
                f = G.menuFlyout
                assert G.MenuFlyoutOpen() and str(f.fid) == G.FlyoutFor(sid), (gid, sid)
                assert same(f.owner, b), sid
                assert same(G.OpenGroupSlot(), grp), (gid, sid)  # (the group still out)
                assert b._shown, sid
                if parent is not None:
                    assert same(G.OpenSubSlot(), parent), sid  # (its column still out)
                    if str(grp.where) in ("barUp", "menuUp"):  # (the group a row: the column goes up; beside it)
                        pt = f._pt
                        assert str(pt[1]) == "BOTTOMLEFT" and str(pt[3]) == "BOTTOMRIGHT", (sid, str(pt[1]), str(pt[3]))
                # a click on the flyout keeps it
                _over(lua, f, True)
                try:
                    fire("GLOBAL_MOUSE_DOWN", "LeftButton")
                finally:
                    _over(lua, f, None)
                assert G.MenuFlyoutOpen(), sid
                checked += 1
                # a left button down on the button: shut, the column still out
                _over(lua, b, True)
                try:
                    fire("GLOBAL_MOUSE_DOWN", "LeftButton")
                finally:
                    _over(lua, b, None)
                assert not G.MenuFlyoutOpen(), sid
                if parent is not None:
                    assert same(G.OpenSubSlot(), parent), sid
        G.CloseOpenGroup()
    return checked


def test_right_click_in_a_groups_column_opens_its_flyout_and_keeps_the_column(g):
    lua, ns = g
    G = ns.GPS
    n = _group_members_keep_their_group_out(lua, ns)
    assert n >= 30, n  # (every layer's and every group member's)
    # a layer's left-click still toggles it, its column out
    same = lua.eval("rawequal")
    gb = G.groupOf["mapLayers"].button
    gb.Show(gb)
    G.ToggleGroup(G.groupOf["mapLayers"])
    t = G.QuickById("layers_questsGather")
    G.ToggleSubGroup(t)
    b = G.QuickById("layer_herbs").button
    was = G.LayerSet("herbs")
    try:
        b._scripts.OnClick(b, "LeftButton")
        assert G.LayerSet("herbs") != was and same(G.OpenSubSlot(), t)
    finally:
        G.SetLayer("herbs", was)
        G.CloseOpenGroup()


def test_right_click_in_a_groups_column_in_world_map_mode_too(g):
    from test_world_map_host import SETUP

    lua, ns = g
    G, st = ns.GPS, ns.settings.gps
    lua.execute(SETUP)
    was = (st.useWorldMap, st.shown, st.minimized)
    try:
        st.shown, st.minimized, st.useWorldMap = True, None, True
        G.ApplySettings()
        lua.globals().AzerothGPS_ToggleMap()
        assert G.WorldMapHosted()
        assert _group_members_keep_their_group_out(lua, ns) >= 30
    finally:
        lua.execute("WorldMapFrame:Hide() ToggleWorldMap = nil")
        st.useWorldMap, st.shown, st.minimized = was
        G.ApplySettings()


def test_herbs_and_ore_each_only_their_own(g):
    lua, ns = g
    G = ns.GPS
    herb = [str(k) for k in _vals(G.MENU_FLYOUTS["herbs"]["keys"])]
    ore = [str(k) for k in _vals(G.MENU_FLYOUTS["ore"]["keys"])]
    assert herb == ["layerHerbs", "herbIconOpacity", "iconYdHerbs", "farmNodeCooldown", "farmRespawnMin",
                    "farmLoopNodesOnly"], herb
    assert ore == ["layerOre", "oreIconOpacity", "iconYdOre", "farmNodeCooldown", "farmRespawnMin",
                   "farmLoopNodesOnly"], ore
    for sid, fid in (("herbs", "herbs"), ("ore", "ore"), ("layer_herbs", "herbs"), ("layer_ore", "ore"),
                     ("gather", "gather"), ("farm", "gather"), ("nodeFind", "gather")):
        assert G.FlyoutFor(sid) == fid, sid
    assert str(G.MENU_FLYOUTS["herbs"].title) == "Herbs" and str(G.MENU_FLYOUTS["ore"].title) == "Ore"


def test_the_party_members_button_is_the_top_of_places_and_opens_only_party_members(g):
    """Kooki3z 2026-12-06: "clicked the top one for party members, got options for pins". The Places column goes up:
    its top button is Party members (the priest class icon); it opened the shared "Pins and party" flyout, Pins its first
    line. Now its own: Party members only."""
    lua, ns = g
    G = ns.GPS
    sub = [str(x) for x in _vals(G.QuickById("layers_places").subMembers)]
    assert sub[-1] == "layer_party" and str(G.QuickById("layer_party").icon) == "atlas:classicon-priest"
    _right_click(G.QuickById("layer_party").button)
    assert str(G.menuFlyout.title._text) == "Party members (GPS map)"
    assert [str(r.spec.key) for r in _lines(ns)[:-1]] == ["showParty"]
    G.CloseMenuFlyout()


def test_routes_through_dungeons_line_is_its_layer_buttons_own(g):
    lua, ns = g
    G = ns.GPS
    was = G.LayerSet("dungeonPaths")
    instances = G.LayerSet("instances")
    try:
        G.SetLayer("instances", True)
        _right_click(G.QuickById("layer_dungeonPaths").button)
        (r,) = [r for r in _lines(ns) if r.spec]
        assert str(r.spec.key) == "showDungeonPaths" and r.agpsOn is not False
        r.box._checked = not was
        r.box._scripts.OnClick(r.box)
        assert G.LayerSet("dungeonPaths") == (not was)
        G.SetLayer("instances", False)  # (it needs Dungeons and raids: gray)
        G.menuFlyout.Refresh(G.menuFlyout)
        assert r.agpsOn is False
    finally:
        G.CloseMenuFlyout()
        G.SetLayer("dungeonPaths", was)
        G.SetLayer("instances", instances)


def test_the_groups_tick_survives_the_layout_shutting_its_group(g):
    """Kooki3z 2026-12-06 on live: "GPSFrame.lua:23224: attempt to index upvalue 'openGroup' (a nil value)", the map
    buttons' group tick. Asking a button where the mouse is can make the game lay the map out first, `top`'s
    OnSizeChanged (G.LayoutQuick), and that shuts a group whose button is hidden (the menu shut meanwhile): the group
    gone in the middle of the tick. The tick does nothing more then; a group still open goes on as before."""
    lua, ns = g
    G = ns.GPS
    same = lua.eval("rawequal")
    grp = G.groupOf["mapLayers"]
    drv = G.groupDriver
    top = drv.GetParent(drv)
    G.mapMenu.Show(G.mapMenu)
    G.LayoutQuick()
    grp.button.Show(grp.button)
    G.ToggleGroup(grp)
    assert same(G.OpenGroupSlot(), grp)
    # (the layout run from inside the mouse check, as the game does: the menu shut meanwhile)
    lua.eval("""function(b, menu, top)
      b.IsMouseOver = function(self)
        menu:Hide()
        top._scripts.OnSizeChanged(top)
        return false
      end
    end""")(grp.button, G.mapMenu, top)
    try:
        drv._scripts.OnUpdate(drv, 0.1)  # (raised "attempt to index upvalue 'openGroup'" before)
        assert G.OpenGroupSlot() is None
    finally:
        lua.eval("function(b) b.IsMouseOver = nil end")(grp.button)
    # a group left open: its tick as ever, shut after GROUP_IDLE untouched
    G.mapMenu.Show(G.mapMenu)
    G.LayoutQuick()
    grp.button.Show(grp.button)
    G.ToggleGroup(grp)
    assert same(G.OpenGroupSlot(), grp)
    drv._scripts.OnUpdate(drv, 0.1)
    assert same(G.OpenGroupSlot(), grp)
    drv._scripts.OnUpdate(drv, G.GROUP_IDLE + 1)
    assert G.OpenGroupSlot() is None
    G.mapMenu.Hide(G.mapMenu)


def test_route_color_s_two_sit_under_it_and_for_all_stops_grays_under_match_raid_icon(g):
    """#1172 (1.4.9): For all stops and First stop's raid icon under Route color, in Options > Map and in the route
    flyouts the same: Options' own controls, For all stops gray while Match raid icon is picked."""
    lua, ns = g
    G, st = ns.GPS, ns.settings.gps
    was = (st.routeColor, st.routeColorAllStops, st.firstStopMarker)
    try:
        for fid in ("layer_route", "layersRoute"):
            keys = [str(r.key) for r in _vals(G.FlyoutRows(fid))]
            i = keys.index("routeColor")
            assert keys[i + 1:i + 3] == ["routeColorAllStops", "firstStopMarker"], (fid, keys)
        st.routeColor = "marker"
        _right_click(G.QuickById("layer_route").button)
        box = _line(ns, "routeColorAllStops")
        assert box.agpsOn is False and box.box._enabled is False
        before = st.routeColorAllStops
        assert not G.FlyoutActivate(box) and st.routeColorAllStops == before
        pick = _line(ns, "routeColor")
        pick.pick._scripts.OnClick(pick.pick, "LeftButton")  # (Match raid icon -> Pink)
        assert st.routeColor == "pink"
        box = _line(ns, "routeColorAllStops")
        assert box.agpsOn is True
        box.box._checked = not before
        box.box._scripts.OnClick(box.box)
        assert st.routeColorAllStops == (not before)
        first = _line(ns, "firstStopMarker")
        assert str(first.spec.kind) == "choice"
        f0 = st.firstStopMarker
        first.pick._scripts.OnClick(first.pick, "LeftButton")
        assert st.firstStopMarker != f0
    finally:
        G.CloseMenuFlyout()
        st.routeColor, st.routeColorAllStops, st.firstStopMarker = was
