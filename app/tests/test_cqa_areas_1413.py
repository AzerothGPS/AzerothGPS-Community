"""Colorized Quest Areas does the drawing (1.4.13, Kooki3z: "if players have colorized quest area addon installed, have
that addon do the drawing, just support the additional things like right clicking the area for more info, option to
hide it, etc").

With that addon loaded and on (its public API, the global ColorizedQuestAreas, API 1 since its 0.1.9):
- the game's own world map gets none of our areas (world-map mode with the GPS map kept out of it, and GPS map mode);
  the game's own blue areas are left to it;
- our extras work on its areas: the hover's action lines in its tooltip, the right-click's quest panel, the Shift-click's
  hide (here and there, through its SetHidden; the ones hidden before it was seen given to it too);
- with the GPS map in the world map, it's asked to step aside there (ours are drawn on the GPS map);
- the GPS map draws ours in its colors (the route's quests keep their raid icon's shade).
Without it, off, or older than API 1: all as before (test_quest_panel_world_map.py's own tests).
Also (Kooki3z 2026-12-14): "make fill opacity 20% as default for quest areas"."""

import pytest

from test_quest_panel_world_map import (  # noqa: F401  (the fixtures, used by name)
    IN_UV, MAP, OUT_UV, QUEST, _game_map, _hosted, game, world_map)

CQA_RGB = (0.1, 0.2, 0.3)

# A stand-in for Colorized Quest Areas' API: what our code may ask of it, and what it was told.
FAKE = f"""
  CQA_ON, CQA_GEN, CQA_HIDDEN, CQA_PAUSES, CQA_TIPCB, CQA_CALLS = true, 1, {{}}, {{}}, {{}}, 0
  ColorizedQuestAreas = {{
    version = "0.1.9", apiVersion = 1,
    IsActive = function() CQA_CALLS = CQA_CALLS + 1 return CQA_ON end,
    IsActiveOnMinimap = function() return false end,
    Color = function(q) if q == {QUEST} then return {CQA_RGB[0]}, {CQA_RGB[1]}, {CQA_RGB[2]} end return nil end,
    QuestsAt = function(map, u, v)
      if map == {MAP} and not CQA_HIDDEN[{QUEST}] and (u - 0.4) ^ 2 + (v - 0.6) ^ 2 <= 0.01 then return {{ {QUEST} }} end
      return {{}}
    end,
    SetHidden = function(q, h) CQA_HIDDEN[q] = h and true or nil end,
    IsHidden = function(q) return CQA_HIDDEN[q] == true end,
    SetWorldMapPaused = function(o, p) CQA_PAUSES[o] = p and true or nil end,
    Generation = function() return CQA_GEN end,
    RegisterCallback = function(e, fn) if e == "Tooltip" then CQA_TIPCB[#CQA_TIPCB + 1] = fn end return true end,
  }}
  ColorizedQuestAreas.QuestAt = function(m, u, v) return ColorizedQuestAreas.QuestsAt(m, u, v)[1] end
  WorldMapFrame.GetMapID = WorldMapFrame.GetMapID or function() return {MAP} end
"""


@pytest.fixture
def cqa(world_map):
    lua, ns = world_map
    lua.execute(FAKE)
    QP, L = ns.QuestPanel, ns.Layers
    QP.cqaTipHooked, QP.cqaPaused = None, None
    L.cqaSynced = None
    yield lua, ns
    lua.execute("ColorizedQuestAreas = nil IsShiftKeyDown = nil")
    QP.cqaTipHooked, QP.cqaPaused = None, None
    L.cqaSynced = None
    if L.QuestAreaHidden(QUEST):
        L.ToggleQuestArea(QUEST)


def _hidden(lua):
    return lua.eval(f"CQA_HIDDEN[{QUEST}]") is True


@pytest.mark.parametrize("gps_mode", [False, True], ids=["world-map mode", "gps map mode"])
def test_with_it_none_of_ours_on_the_games_map_and_its_blue_areas_left_to_it(cqa, gps_mode):
    lua, ns = cqa
    lua.execute("AGPS_BLOB.a = 0")  # (it hid the game's own blue areas under its colors)
    _game_map(lua, ns, gps_mode=gps_mode)
    m = ns.QuestPanel.map
    for _ in range(3):
        ns.QuestPanel.MapTick(1)
    assert m.nl == 0 and m.nf == 0
    assert lua.eval("AGPS_BLOB.a") == 0  # (not shown again by us)
    assert len(list(lua.eval("AGPS_CLICKS").keys())) == 1  # (our clicks on its areas)
    assert lua.eval("next(CQA_PAUSES)") is None  # (not paused: the GPS map isn't in the world map)


def test_right_click_on_its_area_opens_the_quest_panel(cqa):
    lua, ns = cqa
    QP = ns.QuestPanel
    _game_map(lua, ns, gps_mode=True)
    click = list(lua.eval("AGPS_CLICKS").keys())[0]
    wm = lua.eval("WorldMapFrame")
    assert click(wm, "RightButton", *IN_UV) is True
    assert QP.IsShown() and QP.id == QUEST and QP.mode == "gamemap"
    assert click(wm, "RightButton", *IN_UV) is True and not QP.IsShown()
    assert click(wm, "RightButton", *OUT_UV) is False  # (off its areas: the map's own step out)
    assert click(wm, "LeftButton", *IN_UV) is False  # (a plain left-click: the map's)


def test_shift_click_hides_the_area_here_and_there(cqa):
    lua, ns = cqa
    L, st = ns.Layers, ns.settings.gps
    _game_map(lua, ns, gps_mode=True)
    click = list(lua.eval("AGPS_CLICKS").keys())[0]
    wm = lua.eval("WorldMapFrame")
    lua.execute("IsShiftKeyDown = function() return true end")
    assert click(wm, "LeftButton", *IN_UV) is True
    assert L.QuestAreaHidden(QUEST) and _hidden(lua)
    assert click(wm, "LeftButton", *IN_UV) is False  # (hidden there: nothing under the pointer now)
    # (shown again from our side, its objective icon's Shift-click: shown there too)
    L.ToggleQuestArea(QUEST)
    assert not L.QuestAreaHidden(QUEST) and not _hidden(lua)
    # (the option off: no Shift-click hide)
    st.questAreaShiftClick = False
    try:
        assert click(wm, "LeftButton", *IN_UV) is False and not L.QuestAreaHidden(QUEST)
    finally:
        st.questAreaShiftClick = None


def test_hidden_before_it_was_seen_is_hidden_there(cqa):
    lua, ns = cqa
    L = ns.Layers
    lua.execute("AGPS_KEEP_CQA = ColorizedQuestAreas ColorizedQuestAreas = nil")
    L.ToggleQuestArea(QUEST)  # (hidden while it wasn't there)
    lua.execute("ColorizedQuestAreas = AGPS_KEEP_CQA")
    assert not _hidden(lua)
    assert L.CQA() is not None
    assert _hidden(lua)
    L.ToggleQuestArea(QUEST)
    assert not _hidden(lua)
    # (our list swapped as a whole, the tutorial's way: given again, the ones no longer hidden shown)
    L.ToggleQuestArea(QUEST)
    lua.execute(f"AGPS_NS.CharDB().hiddenQuestAreas[{QUEST}] = nil")
    L.cqaSynced = None
    L.CQA()
    assert not _hidden(lua)


def test_its_tooltip_gets_our_action_lines(cqa):
    lua, ns = cqa
    _game_map(lua, ns, gps_mode=True)
    assert lua.eval("#CQA_TIPCB") == 1
    lua.execute("""AGPS_TL = {} GameTooltip:ClearLines()
      AGPS_AL = GameTooltip.AddLine
      GameTooltip.AddLine = function(s, t, r, g, b, ...) AGPS_TL[#AGPS_TL + 1] = { t, r, g, b } return AGPS_AL(s, t, r, g, b, ...) end""")
    try:
        lua.execute(f"CQA_TIPCB[1](GameTooltip, {{ {QUEST} }})")
        got = [(str(v[1]), v[2], v[3], v[4]) for v in lua.eval("AGPS_TL").values()]
    finally:
        lua.execute("GameTooltip.AddLine = AGPS_AL")
    texts = [g[0] for g in got]
    assert texts == ["Right-click: quest details", "Shift-click: hide this quest's area"]
    blue = tuple(lua.eval("AGPS_NS.TIP_ACTION")[i] for i in (1, 2, 3))
    assert all(g[1:] == blue for g in got)  # (the tooltip actions' blue, ns.TipAction)
    # (the map closed: none)
    lua.execute("WorldMapFrame:Hide() AGPS_TL = {}")
    lua.execute(f"CQA_TIPCB[1](GameTooltip, {{ {QUEST} }})")
    assert len(list(lua.eval("AGPS_TL").values())) == 0


def _ours_shown(lua, ns):
    """How many of our quest-area textures are shown: the GPS map's (window, square, in the world map) and the game's
    map's layer (QuestPanel)."""
    G, m = ns.GPS, ns.QuestPanel.map
    n = 0
    for t in list(G.areaFills.values()) + list(G.areaLines.values()):
        if t._shown:
            n += 1
    if m:
        for t in list(m.fills.values()) + list(m.lines.values()):
            if t._shown:
                n += 1
    return n


def _draw(lua, ns):
    G = ns.GPS
    G.Redraw()
    lua.execute("AGPS_T = AGPS_T + 5")  # (past the areas' refresh)
    G.Update()


# (Kooki3z on 9cf241fb: "when Colorized Quest Area is installed you are still drawing quest areas, you shouldn't be in
# AzerothGPS") with it on: none of ours anywhere, in every map mode; it draws them.
@pytest.mark.parametrize("mode", ["gps window", "minimap square", "gps map in the world map", "game map", "gps mode"])
def test_with_it_on_none_of_our_quest_areas_in_any_map_mode(cqa, mode):
    lua, ns = cqa
    G = ns.GPS
    keep = G.MinimapMode
    try:
        lua.execute("CQA_ON = false")  # (drawn first without it: something to clear)
        if mode == "minimap square":
            lua.execute("AGPS_NS.GPS.MinimapMode = function() return true end")
        if mode == "gps map in the world map":
            _hosted(lua, ns)
        elif mode in ("game map", "gps mode"):
            _game_map(lua, ns, gps_mode=(mode == "gps mode"))
        _draw(lua, ns)
        if mode != "gps mode":
            assert _ours_shown(lua, ns) > 0, "nothing drawn without it: the test draws nothing"
        lua.execute("CQA_ON = true")
        _draw(lua, ns)
        ns.QuestPanel.MapTick(1)
        assert _ours_shown(lua, ns) == 0
        # (and staying so: a later redraw draws none again)
        _draw(lua, ns)
        assert _ours_shown(lua, ns) == 0
    finally:
        G.MinimapMode = keep
        lua.execute("CQA_ON = true")


def test_in_the_world_map_it_draws_and_is_never_asked_to_step_aside(cqa):
    """Its areas in the GPS map's world-map mode too: no pause asked of it; our clicks and lines on its areas there."""
    lua, ns = cqa
    _hosted(lua, ns)
    ns.QuestPanel.MapTick(1)
    _draw(lua, ns)
    assert lua.eval("next(CQA_PAUSES)") is None
    assert _ours_shown(lua, ns) == 0
    G, QP = ns.GPS, ns.QuestPanel
    # (the GPS map's own right-click and Shift-click there go by its areas: the world map's pointer spot)
    lua.execute(f"AGPS_UV = {{ {IN_UV[0]}, {IN_UV[1]} }}")
    assert list(G.AreaQuestsUnder(False).values()) == [QUEST]
    lua.execute(f"AGPS_UV = {{ {OUT_UV[0]}, {OUT_UV[1]} }}")
    assert len(G.AreaQuestsUnder(False)) == 0
    lua.execute(f"AGPS_UV = {{ {IN_UV[0]}, {IN_UV[1]} }}")
    f = G.Frame()
    f.GetScript(f, "OnMouseDown")(f, "RightButton")
    assert QP.IsShown() and QP.id == QUEST and QP.mode == "worldmap"
    QP.Hide()
    # (its tooltip gets our lines there too)
    lua.execute("AGPS_TL = {} AGPS_AL = GameTooltip.AddLine "
                "GameTooltip.AddLine = function(s, t, ...) AGPS_TL[#AGPS_TL + 1] = t return AGPS_AL(s, t, ...) end")
    try:
        lua.execute(f"CQA_TIPCB[#CQA_TIPCB](GameTooltip, {{ {QUEST} }})")
        assert "Right-click: quest details" in [str(v) for v in lua.eval("AGPS_TL").values()]
    finally:
        lua.execute("GameTooltip.AddLine = AGPS_AL")
    # (no tooltip of our own over its areas: its tooltip has them)
    assert not G.areaTip


def test_on_our_own_window_no_areas_and_no_clicks_on_them(cqa):
    """In the GPS map's own window (and the square) it draws nothing and neither do we: nothing there to click."""
    lua, ns = cqa
    G = ns.GPS
    assert not G.WorldMapHosted()
    assert len(G.AreaQuestsUnder(True)) == 0


@pytest.mark.parametrize("how", ["off", "old", "broken"])
def test_off_or_old_all_as_before(cqa, how):
    """Off (IsActive false), an older version without the API (no apiVersion), or one whose calls fail: ours drawn on
    the game's map as before, no stepping aside asked of an old one."""
    lua, ns = cqa
    if how == "off":
        lua.execute("CQA_ON = false")
    elif how == "old":
        lua.execute("ColorizedQuestAreas.apiVersion = nil")
    else:
        lua.execute("ColorizedQuestAreas.IsActive = function() error('boom') end")
    _game_map(lua, ns)
    m = ns.QuestPanel.map
    assert m.nl > 10 and m.nf > 0 and lua.eval("AGPS_BLOB.a") == 0
    assert ns.Layers.CQA() is None
    assert ns.QuestPanel.MapClick("RightButton", *IN_UV) is True  # (ours, as before)


def test_the_gps_map_uses_its_colors(cqa):
    lua, ns = cqa
    G = ns.GPS
    t = G.QuestAreaTints()
    c = t[QUEST]
    assert tuple(round(float(c[i]), 3) for i in (1, 2, 3)) == CQA_RGB
    assert lua.eval("rawequal")(G.QuestAreaTints()[QUEST], c)  # (one table while the color stays: drawn again only when it moves)
    lua.execute("CQA_ON = false")
    c2 = G.QuestAreaTints()[QUEST]
    assert tuple(round(float(c2[i]), 3) for i in (1, 2, 3)) != CQA_RGB  # (off: ours)


def test_its_colors_moving_draws_the_areas_again(cqa):
    lua, ns = cqa
    G = ns.GPS
    gen = G.CQAGeneration()
    assert gen == 1
    lua.execute("CQA_GEN = 2")
    assert G.CQAGeneration() == 2
    lua.execute("CQA_ON = false")
    assert G.CQAGeneration() is False


def test_no_calls_to_it_while_the_world_map_is_closed(cqa):
    """No work of ours for it while the map is closed: even a tick of the game's map's layer (which runs only while
    the map shows) asks it nothing then."""
    lua, ns = cqa
    _game_map(lua, ns, gps_mode=True)
    lua.execute("WorldMapFrame:Hide()")
    ns.QuestPanel.MapTick(1)
    n = lua.eval("CQA_CALLS")
    for _ in range(50):
        ns.QuestPanel.MapTick(1)
    assert lua.eval("CQA_CALLS") == n


def test_fill_opacity_20_percent(game):
    """(Kooki3z 2026-12-14: "make fill opacity 20% as default for quest areas") the GPS map's colored and plain fills
    and the game's map's own, as Colorized Quest Areas' default since its 0.1.9."""
    lua, ns = game
    assert ns.GPS.AREA_MULTI_FILL_ALPHA == pytest.approx(0.2)
    assert ns.GPS.AREA_FILL_ALPHA == pytest.approx(0.2)
    assert ns.QuestPanel.MAP_FILL_ALPHA == pytest.approx(0.2)


# (1.4.13, Kooki3z: "add option to change the opacity settings in AzerothGPS for the quest areas too")
def test_fill_opacity_option_default_and_range(game):
    lua, ns = game
    G, st = ns.GPS, ns.settings.gps
    assert lua.eval("AGPS_NS.DEFAULTS.gps.questAreaFillOpacity") == 20
    was = st.questAreaFillOpacity
    try:
        st.questAreaFillOpacity = None  # (a saved file from before it: 20%)
        assert G.QuestAreaFillPct() == 20 and G.QuestAreaFillAlpha() == pytest.approx(0.2)
        st.questAreaFillOpacity = 0
        assert G.QuestAreaFillAlpha() == 0
        st.questAreaFillOpacity = 250
        assert G.QuestAreaFillPct() == 100
        assert list(G.QUEST_FILL_RANGE.values()) == [0, 100, 5]
    finally:
        st.questAreaFillOpacity = was
    assert ns.Options.NEW_TAGS["questAreaFillOpacity"] == "1.4.13"


def test_fill_opacity_option_drives_the_gps_map(game):
    lua, ns = game
    G, st = ns.GPS, ns.settings.gps
    was = st.questAreaFillOpacity
    lua.execute("""AGPS_FA = {}
      for _, t in pairs(AGPS_NS.GPS.areaFills) do t.agpsTint = nil end""")
    try:
        for pct in (50, 20):
            st.questAreaFillOpacity = pct
            G.Redraw()
            lua.execute("AGPS_T = AGPS_T + 0.2")
            G.Update()
            n = G.areaFillUsed
            assert n > 0
            assert all(G.areaFills[i].agpsFill == pytest.approx(pct / 100) for i in range(1, int(n) + 1))
    finally:
        st.questAreaFillOpacity = was


def test_fill_opacity_option_drives_the_game_map_without_it(world_map):
    lua, ns = world_map
    st = ns.settings.gps
    was = st.questAreaFillOpacity
    try:
        st.questAreaFillOpacity = 45
        _game_map(lua, ns)
        m = ns.QuestPanel.map
        assert m.nf > 0
        assert all(m.fills[i].agpsFill == pytest.approx(0.45) for i in range(1, int(m.nf) + 1))
        st.questAreaFillOpacity = 10
        ns.QuestPanel.MapTick(1)  # (drawn again at its next look)
        assert all(m.fills[i].agpsFill == pytest.approx(0.1) for i in range(1, int(m.nf) + 1))
    finally:
        st.questAreaFillOpacity = was


def test_the_fill_opacity_slider_is_gray_while_it_is_on(cqa):
    """(Kooki3z: with it on it draws the areas, its own Fill opacity is theirs) our slider grayed, its tooltip saying
    so; off: ours again."""
    lua, ns = cqa
    O = ns.Options
    O.Show()
    try:
        ctl = next(c.control for c in O.settingControls.values() if str(c.key) == "questAreaFillOpacity" and not c.mirror)
        O.Refresh()
        assert ctl.agpsOn is False
        lua.execute("CQA_ON = false")
        O.Refresh()
        assert ctl.agpsOn is True
    finally:
        lua.execute("CQA_ON = true")
    src = (__import__("pathlib").Path(__file__).resolve().parents[2] / "addon" / "AzerothGPS" / "Options.lua").read_text(encoding="utf-8")
    assert "With Colorized Quest Areas on, it draws the quest areas and controls their opacity" in src
