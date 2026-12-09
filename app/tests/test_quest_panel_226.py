"""The quest info panel (item 226, Kooki3z 2026-12-08, screenshot 458: Stonetalon, "Cenarius' Legacy"): right-click a
quest's area or its objective icon on the map and a panel at the map's top-left shows the quest's own text (title and
level, objectives with progress, the log's description; Questie's objectives text for a quest the log has none for).
The wheel over it scrolls it and never zooms the map; dragged, it stays inside the map; the same quest's right-click
again closes it, another's swaps its text. Shift + left-click on the area itself hides that quest's area (as its
objective icon's, item 202). The whole addon (gameharness) with a real traced area, as test_hidden_area_146.py."""

import pytest

pytest.importorskip("lupa.lua51")

QUEST, OTHER = 7, 8
SPOT_UV = (0.4, 0.6)
IN_UV = (0.4, 0.66)  # (inside the quest's area)
OUT_UV = (0.8, 0.2)
DESC = "Long ago the Cenarion Circle kept watch over these woods."


@pytest.fixture(scope="module")
def game():
    from azerothgps.gameharness import start
    lua, ns = start()
    ns.Nav.FUN = False
    lua.execute(f"""
      AGPS_OLD_QL = C_QuestLog
      AGPS_LOG = {{ {QUEST} }}
      C_QuestLog = setmetatable({{
        GetQuestsOnMap = function() return {{ {{ questID = {QUEST}, x = 0.4, y = 0.6 }} }} end,
        IsComplete = function() return false end,
        IsOnQuest = function() return true end,
        GetQuestObjectives = function(id)
          if id ~= {QUEST} then return {{}} end
          return {{ {{ text = "3/8 Sentry Head", finished = false }}, {{ text = "Visit the shrine", finished = true }} }}
        end,
        GetTitleForQuestID = function(id) return id == {QUEST} and "Cenarius' Legacy" or nil end,
        GetQuestDifficultyLevel = function(id) return id == {QUEST} and 22 or nil end,
        GetLogIndexForQuestID = function(id) return id == {QUEST} and 1 or nil end,
        GetNumQuestLogEntries = function() return #AGPS_LOG, #AGPS_LOG end,
        GetInfo = function(i) return AGPS_LOG[i] and {{ questID = AGPS_LOG[i] }} end,
      }}, {{ __index = AGPS_OLD_QL }})
      AGPS_SEL = 3
      GetQuestLogSelection = function() return AGPS_SEL end
      SelectQuestLogEntry = function(i) AGPS_SEL = i end
      GetQuestLogQuestText = function()
        if AGPS_SEL ~= 1 then return "", "" end
        return "{DESC}", "Bring 8 Sentry Heads to Keeper Albagorm."
      end
      AGPS_OLD_BLOB = C_Minimap
      C_Minimap = {{ IsInsideQuestBlob = function(q, u, v) return q == {QUEST} and (u - 0.4) ^ 2 + (v - 0.6) ^ 2 <= 0.01 end }}
    """)
    st = ns.settings.gps
    st.layerQuests, st.layerQuestAreas = True, True
    L = ns.Layers
    x, y, c = L.MapToWorld(1411, *SPOT_UV)
    L.Areas(c, x, y, 1e6, lua.table(1411))
    L.TraceAll()
    px, py, _ = L.MapToWorld(1411, *IN_UV)  # (the player in the area, off its icon: the crosshair over the area only)
    lua.execute(f"AGPS_POS[1], AGPS_POS[2], AGPS_POS[3] = {px}, {py}, {c}; AGPS_MAP = 1411")
    st.shown, st.minimized = True, None
    ns.GPS.ApplySettings()
    for _ in range(3):
        lua.execute("AGPS_T = AGPS_T + 0.6")
        ns.GPS.Update()
    yield lua, ns
    lua.execute("C_QuestLog = AGPS_OLD_QL C_Minimap = AGPS_OLD_BLOB")


@pytest.fixture(autouse=True)
def _reset(game):
    lua, ns = game
    yield
    ns.QuestPanel.Hide()
    if ns.Layers.QuestAreaHidden(QUEST):
        ns.Layers.ToggleQuestArea(QUEST)
    lua.execute("""if AGPS_SV then AGPS_NS.GPS.ScreenToWorld = AGPS_SV.stw AGPS_SV = nil end""")


def _point(lua, ns, uv):
    """The mouse over the map at `uv` of Durotar's map (G.ScreenToWorld answering that spot)."""
    x, y, _ = ns.Layers.MapToWorld(1411, *uv)
    lua.execute(f"""
      AGPS_SV = AGPS_SV or {{ stw = AGPS_NS.GPS.ScreenToWorld }}
      AGPS_NS.GPS.ScreenToWorld = function() return {float(x)}, {float(y)} end
    """)


def _press(lua, ns, script, button, shift=False):
    f = ns.GPS.Frame()
    lua.execute(f"IsShiftKeyDown = function() return {'true' if shift else 'false'} end")
    try:
        f.GetScript(f, script)(f, button)
    finally:
        lua.execute("IsShiftKeyDown = function() return false end")


def test_right_click_on_the_area_opens_the_panel_with_the_quests_text(game):
    lua, ns = game
    QP = ns.QuestPanel
    _point(lua, ns, IN_UV)
    assert list(ns.GPS.AreaQuestsUnder(False).values()) == [QUEST]
    s0 = ns.settings.gps.zoom
    _press(lua, ns, "OnMouseDown", "RightButton")
    assert QP.IsShown() and QP.id == QUEST
    assert ns.settings.gps.zoom == s0  # (the panel, not the map's zoom out)
    f = QP.frame
    title, body = str(f.title.GetText(f.title)), str(f.body.GetText(f.body))
    assert "Cenarius' Legacy" in title and "Level 22" in title
    assert "3/8 Sentry Head" in body and "|cff808080- Visit the shrine" in body  # (done: grayed)
    assert DESC in body and "Bring 8 Sentry Heads" in body
    assert int(lua.eval("AGPS_SEL")) == 3  # (the player's own log selection put back)
    # (its spot: the map's top-left, inside it)
    want = QP.Clamp(QP.INSET, QP.INSET, f.GetWidth(f), f.GetHeight(f), QP.canvas.GetWidth(QP.canvas),
                    QP.canvas.GetHeight(QP.canvas))  # (the tests' stand-in frames: all 400 wide)
    assert f._pt[1] == "TOPLEFT" and f._pt[3] == "TOPLEFT" and (f._pt[4], -f._pt[5]) == want


def test_right_click_on_the_same_quest_closes_it_another_swaps_it(game):
    lua, ns = game
    QP = ns.QuestPanel
    _point(lua, ns, IN_UV)
    _press(lua, ns, "OnMouseDown", "RightButton")
    assert QP.IsShown()
    _press(lua, ns, "OnMouseDown", "RightButton")
    assert not QP.IsShown()
    assert QP.Toggle(QUEST) and QP.IsShown()
    assert QP.Toggle(OTHER) and QP.IsShown() and QP.id == OTHER  # (another quest: its text instead)
    f = QP.frame
    assert "Quest 8" in str(f.title.GetText(f.title))
    assert "No text for this quest yet." in str(f.body.GetText(f.body))


def test_right_click_off_any_area_is_the_maps_own(game):
    lua, ns = game
    _point(lua, ns, OUT_UV)
    assert list(ns.GPS.AreaQuestsUnder(False).values()) == []
    _press(lua, ns, "OnMouseDown", "RightButton")
    assert not ns.QuestPanel.IsShown()


def test_right_click_on_a_quest_icon_opens_it_and_its_tooltip_says_so(game):
    lua, ns = game
    b = ns.GPS.PoiButton(99)
    b.questID, b.objective, b.pin, b.name = QUEST, True, None, "x"
    b.GetScript(b, "OnClick")(b, "RightButton")
    assert ns.QuestPanel.IsShown() and ns.QuestPanel.id == QUEST
    lines = []
    real = lua.eval("GameTooltip.AddLine")
    lua.execute("AGPS_TL = {} local a = GameTooltip.AddLine GameTooltip.AddLine = function(s, t, ...) AGPS_TL[#AGPS_TL + 1] = t return a(s, t, ...) end")
    try:
        b.GetScript(b, "OnEnter")(b)
        lines = [str(v) for v in lua.eval("AGPS_TL").values()]
    finally:
        lua.eval("function(f) GameTooltip.AddLine = f end")(real)
    assert "Right-click: quest details" in lines
    b.questID = None


def test_the_wheel_over_the_panel_scrolls_it_and_never_zooms_the_map(game):
    lua, ns = game
    QP, G = ns.QuestPanel, ns.GPS
    assert QP.Show(QUEST)
    f = QP.frame
    lua.execute("""local f = AGPS_NS.QuestPanel.frame
      f.body.GetStringHeight = function() return 500 end
      f.clip.GetHeight = function() return 180 end
      f.IsMouseOver = function() return true end""")
    try:
        z0 = ns.settings.gps.zoom
        wheel = G.Frame().GetScript(G.Frame(), "OnMouseWheel")
        wheel(G.Frame(), -1)
        assert f.scroll == QP.WHEEL_STEP and ns.settings.gps.zoom == z0
        for _ in range(30):
            wheel(G.Frame(), -1)
        assert f.scroll == 500 - 180  # (to its end, no further)
        f.GetScript(f, "OnMouseWheel")(f, 1)  # (its own: the game sends the wheel to the frame under the mouse)
        assert f.scroll == 500 - 180 - QP.WHEEL_STEP and ns.settings.gps.zoom == z0
        for _ in range(30):
            wheel(G.Frame(), 1)
        assert f.scroll == 0
        assert f.body._pt[5] == 0
    finally:
        lua.execute("""local f = AGPS_NS.QuestPanel.frame
          f.body.GetStringHeight = nil f.clip.GetHeight = nil f.IsMouseOver = nil""")


def test_dragging_keeps_it_inside_the_map_and_its_spot_is_kept_per_map_mode(game):
    lua, ns = game
    QP = ns.QuestPanel
    assert QP.Clamp(-50, -20, 270, 230, 600, 400) == (0, 0)
    assert QP.Clamp(900, 900, 270, 230, 600, 400) == (330, 170)
    assert QP.Clamp(40, 30, 270, 230, 600, 400) == (40, 30)
    assert QP.Frame()
    f = QP.frame
    lua.execute("""local f = AGPS_NS.QuestPanel.frame
      f.GetWidth = function() return 270 end f.GetHeight = function() return 230 end
      local c = AGPS_NS.QuestPanel.canvas
      c.GetWidth = function() return 600 end c.GetHeight = function() return 400 end
      GetCursorPosition = function() return 100, 100 end""")
    try:
        assert QP.Show(QUEST) and (f.ox, f.oy) == (QP.INSET, QP.INSET)
        f.GetScript(f, "OnMouseDown")(f, "LeftButton")
        QP.DragTo(100 + 5000, 100 - 5000)  # (far right and down: held at the map's bottom-right)
        assert (f.ox, f.oy) == (330, 170)
        QP.DragTo(100 - 5000, 100 + 5000)
        assert (f.ox, f.oy) == (0, 0)
        QP.DragTo(100 + 40, 100 - 25)
        assert (f.ox, f.oy) == (QP.INSET + 40, QP.INSET + 25)
        lua.execute("GetCursorPosition = function() return 140, 75 end")
        f.GetScript(f, "OnMouseUp")(f, "LeftButton")
        assert list(ns.settings.gps.questPanelPos["gps"].values()) == [QP.INSET + 40, QP.INSET + 25]
        QP.Hide()
        QP.Show(QUEST)
        assert (f.ox, f.oy) == (QP.INSET + 40, QP.INSET + 25)  # (back where it was left)
        lua.execute("AGPS_WMH = AGPS_NS.GPS.WorldMapHosted AGPS_NS.GPS.WorldMapHosted = function() return true end")
        try:
            QP.Hide()
            QP.Show(QUEST)
            assert QP.Mode() == "worldmap" and (f.ox, f.oy) == (QP.INSET, QP.INSET)  # (its own spot in the world map)
        finally:
            lua.execute("AGPS_NS.GPS.WorldMapHosted = AGPS_WMH")
    finally:
        ns.settings.gps.questPanelPos = None
        lua.execute("""local f = AGPS_NS.QuestPanel.frame f.GetWidth = nil f.GetHeight = nil
          local c = AGPS_NS.QuestPanel.canvas c.GetWidth = nil c.GetHeight = nil
          GetCursorPosition = function() return 0, 0 end""")


def test_escape_and_its_x_close_it(game):
    lua, ns = game
    QP = ns.QuestPanel
    assert QP.Show(QUEST)
    assert "AzerothGPSQuestPanel" in [str(v) for v in lua.eval("UISpecialFrames").values()]
    QP.frame.close.GetScript(QP.frame.close, "OnClick")(QP.frame.close)
    assert not QP.IsShown()


def test_shift_click_on_the_area_hides_it_and_makes_no_pin(game):
    lua, ns = game
    L, G = ns.Layers, ns.GPS
    _point(lua, ns, IN_UV)
    lua.execute("AGPS_PINNED = 0 AGPS_SVP = AGPS_NS.GPS.PinClickDown AGPS_NS.GPS.PinClickDown = function() AGPS_PINNED = AGPS_PINNED + 1 end")
    try:
        _press(lua, ns, "OnMouseDown", "LeftButton", shift=True)
        assert L.QuestAreaHidden(QUEST) and int(lua.eval("AGPS_PINNED")) == 0
        _point(lua, ns, OUT_UV)  # (off any area: Shift-click makes a pin, as before)
        _press(lua, ns, "OnMouseDown", "LeftButton", shift=True)
        assert int(lua.eval("AGPS_PINNED")) == 1
        G.Frame().GetScript(G.Frame(), "OnMouseUp")(G.Frame(), "LeftButton")
    finally:
        lua.execute("AGPS_NS.GPS.PinClickDown = AGPS_SVP")
    ns.settings.gps.questAreaShiftClick = False
    try:
        L.ToggleQuestArea(QUEST)
        _point(lua, ns, IN_UV)
        assert not G.QuestAreaShiftAt() and not L.QuestAreaHidden(QUEST)  # (the option off: as before)
    finally:
        ns.settings.gps.questAreaShiftClick = True


def test_the_area_tooltip_says_both_clicks(game):
    lua, ns = game
    G = ns.GPS
    _point(lua, ns, IN_UV)
    lua.execute("""AGPS_OVER = AGPS_NS.GPS.Canvas().IsMouseOver AGPS_NS.GPS.Canvas().IsMouseOver = function() return true end
      AGPS_TL = {} AGPS_AL = GameTooltip.AddLine
      GameTooltip.AddLine = function(s, t, ...) AGPS_TL[#AGPS_TL + 1] = t return AGPS_AL(s, t, ...) end
      GameTooltip:Hide()""")
    try:
        G.AreaTooltip(1)
        lines = [str(v) for v in lua.eval("AGPS_TL").values()]
        assert "Right-click: quest details" in lines and "Shift-click: hide this quest's area" in lines
    finally:
        lua.execute("""AGPS_NS.GPS.Canvas().IsMouseOver = AGPS_OVER GameTooltip.AddLine = AGPS_AL GameTooltip:Hide()""")


def test_the_controllers_select_opens_it_and_the_d_pad_scrolls_it(game):
    lua, ns = game
    QP, P, G = ns.QuestPanel, ns.Pad, ns.GPS
    x, y, _ = ns.Layers.MapToWorld(1411, *IN_UV)
    lua.execute(f"""AGPS_SVV = AGPS_NS.GPS.AreaQuestsUnder
      AGPS_NS.GPS.AreaQuestsUnder = function(pad) if pad then return {{ {QUEST} }} end return {{}} end
      AGPS_SVC = {{ AGPS_NS.GPS.CaveClick, AGPS_NS.GPS.PendingStop }}
      AGPS_NS.GPS.CaveClick = function() return false end  -- (no cave map, no stop waiting at the crosshair)
      AGPS_NS.GPS.PendingStop = function() return nil end""")
    try:
        assert P.ClickAt() and QP.IsShown() and QP.id == QUEST
        lua.execute("""local f = AGPS_NS.QuestPanel.frame
          f.body.GetStringHeight = function() return 500 end f.clip.GetHeight = function() return 180 end""")
        P.used = True
        f = QP.frame
        G.PadPan(0, -10)  # (D-pad down)
        assert f.scroll == QP.PAD_STEP
        G.PadPan(0, 10)
        assert f.scroll == 0
        assert not QP.PadScroll(10, 0)  # (left and right still pan the map)
    finally:
        P.used = False
        lua.execute("""AGPS_NS.GPS.AreaQuestsUnder = AGPS_SVV
          AGPS_NS.GPS.CaveClick, AGPS_NS.GPS.PendingStop = AGPS_SVC[1], AGPS_SVC[2] local f = AGPS_NS.QuestPanel.frame
          if f then f.body.GetStringHeight = nil f.clip.GetHeight = nil end""")


def test_questies_text_for_a_quest_the_log_has_none_for(game):
    lua, ns = game
    QZ = ns.QuestieData
    real = QZ.QuestText
    QZ.QuestText = lua.eval("""function(id) if id == 8 then
      return { name = "Ashenvale Hunt", level = 24, text = { "Kill 10 Ashenvale bears." } } end end""")
    try:
        c = ns.QuestPanel.Content(OTHER)
        assert c.title == "Ashenvale Hunt" and c.level == 24 and "Kill 10 Ashenvale bears." in c.body
    finally:
        QZ.QuestText = real


if __name__ == "__main__":
    pytest.main([__file__, "-q"])

