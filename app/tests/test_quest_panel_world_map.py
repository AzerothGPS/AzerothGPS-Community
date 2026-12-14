"""The quest info panel and the quest areas in the game's world map (Kooki3z 2026-12-10 for 1.4.10: "the popup quest
details and quest areas dont show on the world map on any map mode, fix that"; the "both maps" rule).

- The GPS map in the world map (`useWorldMap`), windowed and maximized: the panel was on our map's canvas, which is in
  the game's map canvas there, a layer the game draws at its scroll frame's level under every icon on it, and under our
  own HUD (the directions panel right at the panel's top-left spot). It goes on the world map's scroll frame now, over
  the game's icons and the HUD, clear of the game's quest log button and the window's size grip in the map's corner.
- The world map option off (the game's own world map): nothing of ours was there. Our quest areas are drawn on its
  canvas now (Map Layers' Quest areas on the map), their tooltip on hover, the panel on right-click.
- Either way the panel closes with the map it was opened on (item 243's map popups).
The whole addon (gameharness) with a real traced area, as test_quest_panel_226.py; the frames' levels, stratas and
screen places as the game orders them (test_hud_on_top's PRE, test_world_map_resize_grip's GEOMETRY and window)."""

import pytest

from test_hud_on_top import PRE
from test_no_map_style import CANVAS, UNDO
from test_world_map_host import SETUP as WM_SETUP
from test_world_map_resize_grip import GEOMETRY, WINDOW, WINDOW_UNDO

QUEST = 7
IN_UV = (0.4, 0.66)  # (inside the quest's area on Durotar's map, 1411)
OUT_UV = (0.8, 0.2)
MAP = 1411

QUESTS = f"""
  AGPS_OLD_QL = C_QuestLog
  C_QuestLog = setmetatable({{
    GetQuestsOnMap = function() return {{ {{ questID = {QUEST}, x = 0.4, y = 0.6 }} }} end,
    IsComplete = function() return false end,
    IsOnQuest = function() return true end,
    GetQuestObjectives = function(id) return id == {QUEST} and {{ {{ text = "3/8 Sentry Head", finished = false }} }} or {{}} end,
    GetTitleForQuestID = function(id) return id == {QUEST} and "Cenarius' Legacy" or nil end,
    GetLogIndexForQuestID = function() return nil end,
    GetNumQuestLogEntries = function() return 1, 1 end,
    GetInfo = function(i) return i == 1 and {{ questID = {QUEST} }} or nil end,
  }}, {{ __index = AGPS_OLD_QL }})
  C_Minimap = C_Minimap or {{}}
  C_Minimap.IsInsideQuestBlob = function(q, u, v) return q == {QUEST} and (u - 0.4) ^ 2 + (v - 0.6) ^ 2 <= 0.01 end
"""

# The game's world map as test_hud_on_top's hosted tests have it, with its canvas (the scroll frame's child) and the
# window's own frames (its quest log button), the scroll frame in the window, showing Durotar; the game's own quest
# area pins (QuestBlobPinTemplate) and its map click handlers.
GAME_MAP = """
  local wm, box = WorldMapFrame, WorldMapFrame.ScrollContainer
  box._parent = wm
  AGPS_WMS.map = 1411
  AGPS_BLOB = { a = 1 }
  function AGPS_BLOB:SetAlpha(a) self.a = a end
  function AGPS_BLOB:GetAlpha() return self.a end
  wm.EnumeratePinsByTemplate = function(_, tmpl)
    local done = tmpl ~= "QuestBlobPinTemplate"
    return function() if done then return nil end done = true return AGPS_BLOB end
  end
  AGPS_CLICKS = {}
  wm.AddCanvasClickHandler = function(_, fn, prio) AGPS_CLICKS[fn] = prio or 0 end
  wm.RemoveCanvasClickHandler = function(_, fn) AGPS_CLICKS[fn] = nil end
  AGPS_UV = { 0.5, 0.5 }
  wm.GetNormalizedCursorPosition = function() return AGPS_UV[1], AGPS_UV[2] end
  AGPS_CSCALE = 1
  wm.GetCanvasScale = function() return AGPS_CSCALE end
"""
GAME_MAP_UNDO = """
  local wm = WorldMapFrame
  wm.AddCanvasClickHandler, wm.RemoveCanvasClickHandler, wm.GetNormalizedCursorPosition, wm.GetCanvasScale = nil
  WorldMapFrame.ScrollContainer.IsMouseOver = nil
"""


@pytest.fixture(scope="module")
def game():
    pytest.importorskip("lupa.lua51")
    from azerothgps.gameharness import start
    lua, ns = start(pre=PRE + GEOMETRY)
    ns.Nav.FUN = False
    lua.execute(QUESTS)
    st = ns.settings.gps
    st.layerQuests, st.layerQuestAreas = True, True
    L = ns.Layers
    x, y, c = L.MapToWorld(MAP, 0.4, 0.6)
    L.Areas(c, x, y, 1e6, lua.table(MAP))
    L.TraceAll()
    px, py, _ = L.MapToWorld(MAP, *IN_UV)
    lua.execute(f"AGPS_POS[1], AGPS_POS[2], AGPS_POS[3] = {px}, {py}, {c}; AGPS_MAP = {MAP}")
    st.shown, st.minimized = True, None
    ns.GPS.ApplySettings()
    for _ in range(3):
        lua.execute("AGPS_T = AGPS_T + 0.6")
        ns.GPS.Update()
    yield lua, ns
    lua.execute("C_QuestLog = AGPS_OLD_QL")


@pytest.fixture
def world_map(game):
    """The game's world map with its canvas, closed; our settings put back after."""
    lua, ns = game
    G, st = ns.GPS, ns.settings.gps
    lua.execute(WM_SETUP)
    lua.execute(CANVAS)
    lua.execute(WINDOW)
    lua.execute(GAME_MAP)
    was = {k: st[k] for k in ("useWorldMap", "shown", "minimized", "worldMapSize", "layerQuestAreas", "questPanelPos")}
    st.useWorldMap, st.worldMapSize, st.questPanelPos = False, None, None
    ns.QuestPanel.map = None  # (each test's canvas a new one: the game's is made once)
    if ns.QuestPanel.HookGameMap:
        assert ns.QuestPanel.HookGameMap()
    yield lua, ns
    ns.QuestPanel.Hide()
    lua.execute("WorldMapFrame:Hide() ToggleWorldMap = nil")
    lua.execute("""if AGPS_WANT_OLD then AGPS_NS.GPS.WorldMapWanted = AGPS_WANT_OLD AGPS_WANT_OLD = nil end""")
    if ns.QuestPanel.map:
        ns.QuestPanel.MapTick(1)  # (the world map closed: its clicks given back)
    lua.execute(GAME_MAP_UNDO)
    lua.execute(WINDOW_UNDO)
    lua.execute(UNDO)
    for k, v in was.items():
        st[k] = v
    G.WorldMapChanged()
    G.ApplySettings()


def _hosted(lua, ns, maximized=False):
    """The GPS map in the world map (the option on), through the show/hide key."""
    G, st = ns.GPS, ns.settings.gps
    if maximized:  # (the game's maximized world map: the whole screen's width)
        lua.execute("""
          AGPS_FIXED[WorldMapFrame] = { 0, 40, 1920, 1080 }
          AGPS_FIXED[WorldMapFrame.ScrollContainer] = { 2, 42, 1917, 1078 }
          WorldMapFrame.IsMaximized = function() return true end
          WorldMapFrame.ScrollContainer.GetWidth = function() return 1915 end
          WorldMapFrame.ScrollContainer.GetHeight = function() return 1036 end""")
    st.useWorldMap = True
    G.ApplySettings()
    lua.globals().AzerothGPS_ToggleMap()
    assert G.WorldMapHosted()
    for _ in range(2):
        lua.execute("AGPS_T = AGPS_T + 1.5")
        G.WorldMapTick()
        G.Update()


def _pins(lua, levels=(2000, 2500, 2900)):
    """The game's and other addons' icons on the world map's canvas (the game's: 2000 to about 2900)."""
    return [lua.eval(f"""(function()
      local p = CreateFrame("Button", nil, WorldMapFrame.ScrollContainer.Child)
      p:SetFrameLevel({lvl})
      return p
    end)()""") for lvl in levels]


def _order(lua, w):
    return lua.globals().AGPS_ORDER(w, True)


def _hud_top(lua, G):
    walk = lua.eval("""function(f)
      local best = AGPS_ORDER(f, true)
      local function W(x) for _, k in ipairs(x._kids or {}) do
        if AGPS_STRATA_OF(k) == AGPS_STRATA_OF(f) then best = math.max(best, AGPS_ORDER(k, true)) end W(k) end end
      W(f)
      return best
    end""")
    return walk(G.hudLayer)


def _overlaps(a, b):
    return a[0] < b[2] and b[0] < a[2] and a[1] < b[3] and b[1] < a[3]


def _rect(lua, w):
    return tuple(lua.globals().AGPS_SCREEN(w))


@pytest.mark.parametrize("maximized", [False, True], ids=["windowed", "maximized"])
def test_in_the_world_map_the_panel_is_over_the_icons_and_the_hud(world_map, maximized):
    """Before: on our canvas in the game's, under every icon there and under our HUD (the directions over it)."""
    lua, ns = world_map
    G, QP = ns.GPS, ns.QuestPanel
    _hosted(lua, ns, maximized)
    pins = _pins(lua)
    lua.execute("AGPS_T = AGPS_T + 1.5")
    G.WorldMapTick()
    G.Update()
    assert QP.Toggle(QUEST) and QP.IsShown()
    f = QP.frame
    for _ in range(3):  # (and through the world map's level pass each second, the HUD moved with it)
        lua.execute("AGPS_T = AGPS_T + 1.5")
        G.WorldMapTick()
        G.Update()
        if QP.OnUpdate:
            QP.OnUpdate(1)
        assert QP.IsShown()
        mine = _order(lua, f)
        assert mine > max(_order(lua, p) for p in pins)
        assert mine > _hud_top(lua, G), (mine, _hud_top(lua, G))
    hud = G.hudLayer.GetFrameLevel(G.hudLayer)
    for _ in range(3):  # (nothing creeps: the HUD doesn't go over the panel, the panel over it, each second)
        lua.execute("AGPS_T = AGPS_T + 1.5")
        G.WorldMapTick()
        G.Update()
        QP.OnUpdate(1)
    assert G.hudLayer.GetFrameLevel(G.hudLayer) == hud
    assert QP.mode == "worldmap"
    # (at the map's top-left, inside it)
    box = lua.eval("WorldMapFrame.ScrollContainer")
    pl, pb, pr, pt = _rect(lua, f)
    bl, bb, br, bt = _rect(lua, box)
    assert bl <= pl and pr <= br and bb <= pb and pt <= bt


@pytest.mark.parametrize("maximized", [False, True], ids=["windowed", "maximized"])
def test_in_the_world_map_the_panel_keeps_clear_of_the_quest_log_button_and_the_grip(world_map, maximized):
    lua, ns = world_map
    G, QP = ns.GPS, ns.QuestPanel
    _hosted(lua, ns, maximized)
    assert QP.Show(QUEST)
    f = QP.frame
    lua.execute("GetCursorPosition = function() return 100, 100 end")
    try:
        f.GetScript(f, "OnMouseDown")(f, "LeftButton")
        QP.DragTo(100 + 5000, 100 - 5000)  # (dragged far into the bottom-right corner)
        f.GetScript(f, "OnMouseUp")(f, "LeftButton")
    finally:
        lua.execute("GetCursorPosition = function() return 0, 0 end")
    panel = _rect(lua, f)
    assert not _overlaps(panel, _rect(lua, lua.eval("AGPS_TOGGLE")))
    if G.wmGrip is not None and G.wmGrip._shown:
        assert not _overlaps(panel, tuple(lua.globals().AGPS_HIT(G.wmGrip)))
    box = _rect(lua, lua.eval("WorldMapFrame.ScrollContainer"))
    assert box[0] <= panel[0] and panel[2] <= box[2] and box[1] <= panel[1] and panel[3] <= box[3]
    # (the game's button takes its own clicks still)
    top, name = lua.globals().AGPS_TOP_AT(*[(a + b) / 2 for a, b in zip(_rect(lua, lua.eval("AGPS_TOGGLE"))[:2],
                                                                          _rect(lua, lua.eval("AGPS_TOGGLE"))[2:])])
    assert lua.eval("rawequal")(top, lua.eval("AGPS_TOGGLE")), name


def test_in_the_world_map_a_right_click_on_the_area_and_the_controller_open_it(world_map):
    lua, ns = world_map
    G, QP, P = ns.GPS, ns.QuestPanel, ns.Pad
    _hosted(lua, ns)
    x, y, _ = ns.Layers.MapToWorld(MAP, *IN_UV)
    lua.execute(f"""AGPS_SV = AGPS_NS.GPS.ScreenToWorld
      AGPS_NS.GPS.ScreenToWorld = function() return {float(x)}, {float(y)} end""")
    try:
        assert list(G.AreaQuestsUnder(False).values()) == [QUEST]
        f = G.Frame()
        f.GetScript(f, "OnMouseDown")(f, "RightButton")
        assert QP.IsShown() and QP.id == QUEST and QP.mode == "worldmap"
        assert lua.eval("rawequal")(QP.frame.GetParent(QP.frame), lua.eval("WorldMapFrame.ScrollContainer"))
        f.GetScript(f, "OnMouseDown")(f, "RightButton")
        assert not QP.IsShown()
    finally:
        lua.execute("AGPS_NS.GPS.ScreenToWorld = AGPS_SV")
    lua.execute(f"""AGPS_SVV = AGPS_NS.GPS.AreaQuestsUnder
      AGPS_NS.GPS.AreaQuestsUnder = function(pad) if pad then return {{ {QUEST} }} end return {{}} end
      AGPS_SVC = {{ AGPS_NS.GPS.CaveClick, AGPS_NS.GPS.PendingStop }}
      AGPS_NS.GPS.CaveClick = function() return false end
      AGPS_NS.GPS.PendingStop = function() return nil end""")
    try:
        assert P.ClickAt() and QP.IsShown() and QP.mode == "worldmap"  # (the controller's Select at the crosshair)
    finally:
        lua.execute("""AGPS_NS.GPS.AreaQuestsUnder = AGPS_SVV
          AGPS_NS.GPS.CaveClick, AGPS_NS.GPS.PendingStop = AGPS_SVC[1], AGPS_SVC[2]""")


def test_in_the_world_map_the_areas_are_drawn_and_the_games_own_hidden(world_map):
    lua, ns = world_map
    G = ns.GPS
    _hosted(lua, ns)
    assert G.QuestAreasOn() and G.areaFillUsed > 0 and G.areaFills[1]._shown
    assert lua.eval("AGPS_BLOB.a") == 0  # (the game's own unseen under ours, not doubled up)
    assert ns.QuestPanel.map.nl == 0  # (the game's map's layer: not drawn there too)


def test_it_closes_with_the_world_map(world_map):
    lua, ns = world_map
    QP = ns.QuestPanel
    _hosted(lua, ns)
    assert QP.Show(QUEST)
    lua.globals().AzerothGPS_ToggleMap()  # (the world map closed)
    QP.OnUpdate(1)
    assert not QP.IsShown()
    lua.globals().AzerothGPS_ToggleMap()  # (opened again: not back)
    QP.OnUpdate(1)
    assert not QP.IsShown()


def test_it_closes_with_the_gps_window(game):
    lua, ns = game
    QP, st = ns.QuestPanel, ns.settings.gps
    assert QP.Show(QUEST) and QP.mode == "gps"
    QP.OnUpdate(1)
    assert QP.IsShown()
    st.minimized = True
    ns.GPS.ApplySettings()
    try:
        QP.OnUpdate(1)
        assert not QP.IsShown()
    finally:
        st.minimized = None
        ns.GPS.ApplySettings()
    # (hidden with its map's frame: closed, never back as the map shows again)
    assert QP.Show(QUEST)
    f = QP.frame
    f.GetScript(f, "OnHide")(f)
    assert not QP.IsShown()


def _game_map(lua, ns, gps_mode=False):
    """The game's own world map open on Durotar: in world-map mode with the GPS map kept out of it (G.WorldMapWanted
    false, as with the game's controller UI on), where our areas go on the game's canvas; `gps_mode`: the world map
    option off."""
    st = ns.settings.gps
    st.useWorldMap = not gps_mode
    if not gps_mode:
        lua.execute("""AGPS_WANT_OLD = AGPS_WANT_OLD or AGPS_NS.GPS.WorldMapWanted
          AGPS_NS.GPS.WorldMapWanted = function() return false end""")
    lua.execute("WorldMapFrame:Show()")
    ns.GPS.WorldMapChanged()
    assert not ns.GPS.WorldMapHosted()
    ns.QuestPanel.MapTick(1)


def test_in_gps_map_mode_nothing_of_ours_is_on_the_games_map(world_map):
    """(1.4.12, Kooki3z, the game's world map in Stranglethorn: "when on GPS map mode these still are showing on the
    game's map, shouldn't be") with the world map option off, the game's own world map gets none of our areas, no
    tooltip or right-click of ours, and the game's own filled areas stay; switching to GPS map mode with them drawn
    clears them at once."""
    lua, ns = world_map
    QP, st = ns.QuestPanel, ns.settings.gps
    _game_map(lua, ns, gps_mode=True)
    m = QP.map
    assert m.nl == 0 and m.nf == 0
    assert lua.eval("AGPS_BLOB.a") == 1  # (the game's own areas shown)
    assert len(list(lua.eval("AGPS_CLICKS").keys())) == 0
    assert QP.MapClick("RightButton", *IN_UV) is False and not QP.IsShown()
    # (drawn in world-map mode, then GPS map mode: gone at the next look)
    lua.execute("WorldMapFrame:Hide()")
    _game_map(lua, ns)
    assert m.nl > 10 and lua.eval("AGPS_BLOB.a") == 0
    st.useWorldMap = False
    QP.MapTick(1)
    assert m.nl == 0 and m.nf == 0 and not m.lines[1]._shown and lua.eval("AGPS_BLOB.a") == 1
    assert len(list(lua.eval("AGPS_CLICKS").keys())) == 0


def test_on_the_games_own_map_our_areas_are_drawn_on_its_canvas(world_map):
    """Before: nothing of ours on the game's own world map. (World-map mode with the GPS map kept out of it; in GPS map
    mode nothing since 1.4.12: test_in_gps_map_mode_nothing_of_ours_is_on_the_games_map.)"""
    lua, ns = world_map
    QP, st = ns.QuestPanel, ns.settings.gps
    lua.execute("""local L = AGPS_NS.QuestPanel.map.layer  -- (each line's start recorded)
      local made = L.CreateLine
      L.CreateLine = function(s, ...)
        local l = made(s, ...)
        l.SetStartPoint = function(self, p, rel, x, y) self._start = { p, rel, x, y } end
        return l
      end""")
    _game_map(lua, ns)
    m = QP.map
    assert m.nl > 10 and m.nf > 0
    child = lua.eval("WorldMapFrame.ScrollContainer.Child")
    assert lua.eval("rawequal")(m.layer.GetParent(m.layer), child)  # (on its canvas: its zoom and pan follow)
    assert m.layer._mouse is False  # (the map's own clicks and drags)
    # (the lines round the area's middle, in the canvas's own units: 0.4, 0.6 of its 1002 x 668)
    xs, ys = [], []
    for i in range(1, m.nl + 1):
        ln = m.lines[i]
        p, rel, x, y = ln._start[1], ln._start[2], ln._start[3], ln._start[4]
        assert p == "TOPLEFT" and lua.eval("rawequal")(rel, m.layer)
        xs.append(x / 1002)
        ys.append(-y / 668)
    assert abs((min(xs) + max(xs)) / 2 - 0.4) < 0.03 and abs((min(ys) + max(ys)) / 2 - 0.6) < 0.03
    assert 0.05 < max(xs) - min(xs) < 0.3
    # (over the map's art, under its icons)
    assert child.GetFrameLevel(child) < m.layer.GetFrameLevel(m.layer) < 2000
    assert lua.eval("AGPS_BLOB.a") == 0  # (the game's own filled areas: not doubled up under ours)
    # (zoomed in: the lines as wide on the screen)
    w0 = m.lines[1]._thick
    lua.execute("AGPS_CSCALE = 2")
    QP.MapTick(1)
    assert m.lines[1]._thick == pytest.approx(w0 / 2)
    # (the Map Layers toggle off: none, the game's own back)
    st.layerQuestAreas = False
    QP.MapTick(1)
    assert m.nl == 0 and not m.lines[1]._shown and lua.eval("AGPS_BLOB.a") == 1
    st.layerQuestAreas = True
    QP.MapTick(1)
    assert m.nl > 10


def test_on_the_games_own_map_hover_and_right_click_open_the_panel(world_map):
    lua, ns = world_map
    QP = ns.QuestPanel
    _game_map(lua, ns)
    handlers = list(lua.eval("AGPS_CLICKS").keys())
    assert len(handlers) == 1
    click = handlers[0]
    wm = lua.eval("WorldMapFrame")
    # (hovering the area: its quest, and that a right-click opens it)
    lua.execute(f"""AGPS_UV = {{ {IN_UV[0]}, {IN_UV[1]} }}
      WorldMapFrame.ScrollContainer.IsMouseOver = function() return true end
      GameTooltip:Hide()
      AGPS_TL = {{}} AGPS_AL = GameTooltip.AddLine
      GameTooltip.AddLine = function(s, t, ...) AGPS_TL[#AGPS_TL + 1] = t return AGPS_AL(s, t, ...) end""")
    try:
        QP.MapTick(1)
        lines = [str(v) for v in lua.eval("AGPS_TL").values()]
        assert "Right-click: quest details" in lines and any("Cenarius' Legacy" in t for t in lines)
    finally:
        lua.execute("GameTooltip.AddLine = AGPS_AL GameTooltip:Hide()")
    # (right-click on the area: the panel, the map's own step out not taken)
    pins = _pins(lua)
    assert click(wm, "RightButton", *IN_UV) is True
    assert QP.IsShown() and QP.id == QUEST and QP.mode == "gamemap"
    f = QP.frame
    box = lua.eval("WorldMapFrame.ScrollContainer")
    assert lua.eval("rawequal")(f.GetParent(f), box)
    assert _order(lua, f) > max(_order(lua, p) for p in pins)  # (over the map's icons)
    assert click(wm, "RightButton", *IN_UV) is True and not QP.IsShown()  # (again: closed)
    assert click(wm, "RightButton", *OUT_UV) is False and not QP.IsShown()  # (off the area: the map's own)
    assert click(wm, "LeftButton", *IN_UV) is False
    # (as the game's MapCanvas calls its handlers: the button and the spot alone)
    assert click("RightButton", *IN_UV) is True and QP.IsShown()
    assert click("RightButton", *IN_UV) is True and not QP.IsShown()
    # (closed with the map)
    assert click(wm, "RightButton", *IN_UV) is True and QP.IsShown()
    lua.execute("WorldMapFrame:Hide()")
    QP.OnUpdate(1)
    assert not QP.IsShown()
    # (the option off for the areas: the clicks are the map's again)
    lua.execute("WorldMapFrame:Show()")
    ns.settings.gps.layerQuestAreas = False
    try:
        QP.MapTick(1)
        assert len(list(lua.eval("AGPS_CLICKS").keys())) == 0
    finally:
        ns.settings.gps.layerQuestAreas = True


# Kooki3z 2026-12-10 on #1304 (the world map on Arathi Highlands while he stood in Orgrimmar, the game's own "..." quest
# pins there): "don't see quest icons or areas". The map's quests (icons and areas) were the player's zone's and a
# browsed map's alone; a zone looked at by panning, or the one the world map shows, had none.
ARATHI, OTHER_Q = 1417, 9


@pytest.fixture
def arathi(game):
    lua, ns = game
    lua.execute(f"""
      AGPS_QOM = C_QuestLog.GetQuestsOnMap
      C_QuestLog.GetQuestsOnMap = function(id)
        if id == {ARATHI} then return {{ {{ questID = {OTHER_Q}, x = 0.5, y = 0.5 }} }} end
        return {{ {{ questID = {QUEST}, x = 0.4, y = 0.6 }} }}
      end
      AGPS_BLOB = C_Minimap.IsInsideQuestBlob
      C_Minimap.IsInsideQuestBlob = function(q, u, v)
        if q == {OTHER_Q} then return (u - 0.5) ^ 2 + (v - 0.5) ^ 2 <= 0.01 end
        return AGPS_BLOB(q, u, v)
      end""")
    yield lua, ns
    lua.execute("C_QuestLog.GetQuestsOnMap = AGPS_QOM C_Minimap.IsInsideQuestBlob = AGPS_BLOB")
    ns.GPS.Follow()
    ns.GPS.Update()


def _settle(lua, ns):
    for _ in range(3):
        lua.execute("AGPS_T = AGPS_T + 2.5")
        ns.GPS.Update()
        ns.Layers.TraceAll()
    lua.execute("AGPS_T = AGPS_T + 2.5")
    ns.GPS.Update()


def test_a_zone_looked_at_on_another_continent_shows_its_quests_icons_and_areas(arathi):
    """The player in Durotar (Kalimdor), the map panned to Arathi Highlands (the Eastern Kingdoms)."""
    lua, ns = arathi
    G = ns.GPS
    x, y, c = ns.Layers.MapToWorld(ARATHI, 0.5, 0.5)
    assert c == 0 and ns.Geo.PlayerMap() != ARATHI
    G.LookAt(c, x, y, 1500)
    _settle(lua, ns)
    icons = [b for b in G.poiButtons.values() if b._shown and b.questID == OTHER_Q]
    assert icons, "no quest icon for Arathi's quest"
    assert G.areaFillUsed > 0 and G.areaFills[1]._shown
    # (its area under the crosshair: its tooltip and its right-click, on that continent's areas)
    assert list(G.AreaQuestsUnder(True).values()) == [OTHER_Q]
    assert ARATHI in list(G.QuestLayerMaps(c, x, y).values())


def test_in_the_world_map_the_zone_it_shows_is_one_of_the_maps_quests(world_map):
    lua, ns = world_map
    G = ns.GPS
    _hosted(lua, ns)
    lua.execute(f"AGPS_WMS.map = {ARATHI}")
    assert ARATHI in list(G.QuestLayerMaps(1, 0, 0).values())
    lua.execute("AGPS_WMS.map = 1414")  # (a continent's: its zones' quests, not its own list)
    assert 1414 not in list(G.QuestLayerMaps(1, 0, 0).values())


if __name__ == "__main__":
    pytest.main([__file__, "-q"])
