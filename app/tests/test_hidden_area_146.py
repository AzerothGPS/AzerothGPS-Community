"""A quest's area hidden by the player stops counting (1.4.6, item 215, Kooki3z 2026-12-03, screenshot 402: Raptor
Thieves 2/12 in the Barrens: "if a player shift-left clicks to hide a quest area, also stop tracking that quest in these
places, just route as if player isn't in the quest's area"). Hidden with Shift-click (1.4.5, item 202), the quest's area
is left out of Layers' AreaContains / QuestsAt / QuestAreaSpots: no "In the quest area" with the directions, no "In
quest area" and yards under the arrow, no "!" quest line, no guide in-area hold, no Quest Route area stop, no
tooltip when its area is hovered on the map; the route goes on to the stop's spot. Shown again, all back. The whole addon (gameharness) with a real traced area (the map's quest
blob, as test_quest_area_shift_202.py)."""

import pytest

pytest.importorskip("lupa.lua51")

QUEST = 7
SPOT_UV = (0.4, 0.6)  # (the quest's spot on Durotar's map, its area 0.1 round it)
IN_UV = (0.4, 0.66)  # (inside the area, ~210 yd from the spot)


@pytest.fixture(scope="module")
def game():
    from azerothgps.gameharness import start
    lua, ns = start()
    ns.Nav.FUN = False
    cdb = ns.CharDB()
    for k in ("rxpFollow", "zygorFollow"):
        cdb[k] = False
    lua.execute(f"""
      AGPS_OLD_QL = C_QuestLog
      AGPS_LOG = {{ {QUEST} }}
      C_QuestLog = setmetatable({{
        GetQuestsOnMap = function() return {{ {{ questID = {QUEST}, x = 0.4, y = 0.6 }} }} end,
        IsComplete = function() return false end,
        IsOnQuest = function() return true end,
        GetQuestObjectives = function() return {{ {{ text = "2/12 Raptor Head", finished = false }} }} end,
        GetTitleForQuestID = function() return "Raptor Thieves" end,
        GetNumQuestLogEntries = function() return #AGPS_LOG, #AGPS_LOG end,
        GetInfo = function(i) return AGPS_LOG[i] and {{ questID = AGPS_LOG[i] }} end,
      }}, {{ __index = AGPS_OLD_QL }})
      AGPS_OLD_BLOB = C_Minimap
      C_Minimap = {{ IsInsideQuestBlob = function(q, u, v) return q == {QUEST} and (u - 0.4) ^ 2 + (v - 0.6) ^ 2 <= 0.01 end }}
    """)
    st = ns.settings.gps
    st.layerQuests, st.layerQuestAreas = True, True
    L = ns.Layers
    x, y, c = L.MapToWorld(1411, *SPOT_UV)
    L.Areas(c, x, y, 1e6, lua.table(1411))
    L.TraceAll()
    yield lua, ns
    lua.execute("C_QuestLog = AGPS_OLD_QL C_Minimap = AGPS_OLD_BLOB")


@pytest.fixture(autouse=True)
def _shown(game):
    lua, ns = game
    yield
    if ns.Layers.QuestAreaHidden(QUEST):
        ns.Layers.ToggleQuestArea(QUEST)
    ns.Nav.Clear()


def _w(ns, uv):
    x, y, c = ns.Layers.MapToWorld(1411, *uv)
    return float(x), float(y), int(c)


def _icon(lua):
    b = lua.eval("function() return CreateFrame('Button') end")()
    b.questID, b.objective = QUEST, True
    return b


def _shift_click(lua, ns):
    assert ns.GPS.QuestAreaShiftClick(_icon(lua))


def _at(lua, x, y, cont):
    lua.execute(f"AGPS_POS[1], AGPS_POS[2], AGPS_POS[3] = {x}, {y}, {cont}")


def _settle(lua, ns):
    af = lua.globals().AzerothGPSArrow
    for _ in range(4):
        lua.execute("AGPS_T = AGPS_T + 0.6")
        ns.GPS.Update()
        af._scripts.OnUpdate(af, 0.3)


def _status(lua, ns):
    lua.execute("AGPS_T = AGPS_T + 0.6")
    x, y, c = _w(ns, IN_UV)
    return str(ns.Nav.Status(x, y, c))


def _dist_text(ns):
    d = ns.Arrow.distText
    return str(d._text) if d._shown else ""


def _quest_stop(lua, ns, **extra):
    x, y, c = _w(ns, SPOT_UV)
    fields = dict(x=x, y=y, cont=c, name="Raptor Thieves", **extra)
    ns.Nav.SetStops(lua.table(lua.table(**fields)))
    _at(lua, *_w(ns, IN_UV))
    _settle(lua, ns)


def test_a_hidden_area_holds_no_one_and_shown_again_it_does(game):
    lua, ns = game
    L = ns.Layers
    x, y, c = _w(ns, IN_UV)
    assert list(L.QuestsAt(c, x, y).values()) == [QUEST] and L.AreaContains(QUEST, c, x, y)
    _shift_click(lua, ns)
    assert list(L.QuestsAt(c, x, y).values()) == [] and not L.AreaContains(QUEST, c, x, y)
    assert L.QuestAreaSpots(QUEST) is None
    _shift_click(lua, ns)
    assert list(L.QuestsAt(c, x, y).values()) == [QUEST] and L.AreaContains(QUEST, c, x, y)


def test_a_quest_route_stop_s_area_hidden_routes_on_to_its_spot(game):
    lua, ns = game
    N = ns.Nav
    _quest_stop(lua, ns, quest=QUEST, questRoute=True)
    text = _status(lua, ns)
    assert "In the quest area" in text and "Raptor Thieves" in text and "2/12 Raptor Head" in text
    assert N.questing and "In quest area" in _dist_text(ns)
    _shift_click(lua, ns)
    _settle(lua, ns)
    text = _status(lua, ns)
    assert "In the quest area" not in text and "2/12 Raptor Head" not in text and not N.questing
    assert N.route is not None and "In quest area" not in _dist_text(ns) and len(N.stops) == 1
    _shift_click(lua, ns)  # (shown again: back)
    _settle(lua, ns)
    assert "In the quest area" in _status(lua, ns) and N.questing


def test_a_plain_stop_in_a_hidden_area_shows_no_quest_lines(game):
    lua, ns = game
    N = ns.Nav
    _quest_stop(lua, ns)
    assert N.questing and "In the quest area" in _status(lua, ns)
    _shift_click(lua, ns)
    _settle(lua, ns)
    text = _status(lua, ns)
    assert not N.questing and not N.areaQuests and "Raptor Head" not in text and "In the quest area" not in text
    assert "In quest area" not in _dist_text(ns)


def test_on_the_way_a_hidden_area_s_quest_is_not_listed(game):
    lua, ns = game
    N = ns.Nav
    ns.Nav.SetDestination(*_w(ns, (0.4, 0.8)), "Elsewhere")  # (outside the area)
    _at(lua, *_w(ns, IN_UV))
    _settle(lua, ns)
    assert N.areaQuests and list(N.areaQuests.values()) == [QUEST] and "Raptor Head" in _status(lua, ns)
    _shift_click(lua, ns)
    _settle(lua, ns)
    assert not N.areaQuests and "Raptor Head" not in _status(lua, ns)


def test_a_guide_step_in_a_hidden_area_is_not_held(game):
    lua, ns = game
    N = ns.Nav
    _quest_stop(lua, ns, guideStep="60:", guideQuests=lua.table(QUEST), rxp="60:x")
    x, y, c = _w(ns, IN_UV)
    lua.execute("AGPS_T = AGPS_T + 1")
    assert N.GuideQuestHold(x, y, c) and N.GuideQuestHeld()
    _shift_click(lua, ns)
    assert not N.GuideQuestHold(x, y, c) and not N.GuideQuestHeld()  # (at once, not at its next look)
    lua.execute("AGPS_T = AGPS_T + 1")
    assert not N.GuideQuestHold(x, y, c)
    _shift_click(lua, ns)
    assert N.GuideQuestHold(x, y, c)


def test_quest_route_s_stops_for_a_hidden_area_have_no_parts(game):
    lua, ns = game
    L = ns.Layers
    lua.execute("AGPS_PARTS = { { x = 1, y = 2, cont = 1 }, { x = 3, y = 4, cont = 1 } }")
    real = L.AreaParts
    L.AreaParts = lua.eval("function() return AGPS_PARTS end")
    try:
        stops, _ = L.QuestStops()
        assert all(s.parts is not None for s in stops.values())
        _shift_click(lua, ns)
        stops, _ = L.QuestStops()
        assert all(s.parts is None for s in stops.values()) and len(stops) == 1
    finally:
        L.AreaParts = real


def test_hovering_a_hidden_area_on_the_map_shows_no_tooltip_for_it(game):
    # (Kooki3z 2026-12-03, "yes hide the tooltip too": G.AreaTooltip, the GPS map's and world-map mode's hover)
    lua, ns = game
    G = ns.GPS
    x, y, _ = _w(ns, IN_UV)
    lua.execute(f"""
      AGPS_SV = {{ over = AGPS_NS.GPS.Canvas().IsMouseOver, stw = AGPS_NS.GPS.ScreenToWorld,
        add = AGPS_NS.Layers.AddQuestToTooltip }}
      AGPS_NS.GPS.Canvas().IsMouseOver = function() return true end
      AGPS_NS.GPS.ScreenToWorld = function() return {x}, {y} end
      AGPS_TIPPED = {{}}
      AGPS_NS.Layers.AddQuestToTooltip = function(tip, q) AGPS_TIPPED[#AGPS_TIPPED + 1] = q end
      GameTooltip:Hide()
    """)
    try:
        G.AreaTooltip(1)
        assert G.areaTip and list(lua.eval("AGPS_TIPPED").values()) == [QUEST]
        _shift_click(lua, ns)
        lua.execute("AGPS_TIPPED = {}")
        G.AreaTooltip(1)
        assert not G.areaTip and list(lua.eval("AGPS_TIPPED").values()) == []
        _shift_click(lua, ns)  # (shown again: its tooltip back)
        G.AreaTooltip(1)
        assert G.areaTip and list(lua.eval("AGPS_TIPPED").values()) == [QUEST]
    finally:
        lua.execute("""AGPS_NS.GPS.Canvas().IsMouseOver = AGPS_SV.over AGPS_NS.GPS.ScreenToWorld = AGPS_SV.stw
          AGPS_NS.Layers.AddQuestToTooltip = AGPS_SV.add GameTooltip:Hide()""")


def _square(lua, ns, on):
    """The GPS map as the minimap's square (G.MinimapMode), the quest areas drawn there (`layerQuestAreasMinimap`)."""
    G = ns.GPS
    if on:
        lua.execute("AGPS_SQ = AGPS_NS.GPS.MinimapMode AGPS_NS.GPS.MinimapMode = function() return true end")
        ns.settings.gps.layerQuestAreasMinimap = True
    else:
        lua.execute("AGPS_NS.GPS.MinimapMode = AGPS_SQ")
    G.Redraw()


def _drawn_fills(lua, ns):
    ns.GPS.Redraw()
    lua.execute("AGPS_T = AGPS_T + 5")  # (past the areas' refresh)
    ns.GPS.Update()
    return int(ns.GPS.areaFillUsed)


def test_on_the_minimap_a_hidden_area_is_not_drawn_and_shows_no_tooltip(game):
    # (Kooki3z 2026-12-03, "do the same for the minimap as well")
    lua, ns = game
    G = ns.GPS
    _at(lua, *_w(ns, IN_UV))
    _square(lua, ns, True)
    x, y, _ = _w(ns, IN_UV)
    lua.execute(f"""
      AGPS_SV = {{ over = AGPS_NS.GPS.Canvas().IsMouseOver, stw = AGPS_NS.GPS.ScreenToWorld,
        add = AGPS_NS.Layers.AddQuestToTooltip }}
      AGPS_NS.GPS.Canvas().IsMouseOver = function() return true end
      AGPS_NS.GPS.ScreenToWorld = function() return {x}, {y} end
      AGPS_TIPPED = {{}}
      AGPS_NS.Layers.AddQuestToTooltip = function(tip, q) AGPS_TIPPED[#AGPS_TIPPED + 1] = q end
      GameTooltip:Hide()
    """)
    try:
        assert G.MinimapMode() and G.QuestAreasOn()
        assert _drawn_fills(lua, ns) > 0
        G.AreaTooltip(1)
        assert G.areaTip and list(lua.eval("AGPS_TIPPED").values()) == [QUEST]
        _shift_click(lua, ns)
        assert _drawn_fills(lua, ns) == 0
        lua.execute("AGPS_TIPPED = {}")
        G.AreaTooltip(1)
        assert not G.areaTip and list(lua.eval("AGPS_TIPPED").values()) == []
        _shift_click(lua, ns)  # (shown again: drawn, and its tooltip back)
        assert _drawn_fills(lua, ns) > 0
        G.AreaTooltip(1)
        assert G.areaTip and list(lua.eval("AGPS_TIPPED").values()) == [QUEST]
    finally:
        lua.execute("""AGPS_NS.GPS.Canvas().IsMouseOver = AGPS_SV.over AGPS_NS.GPS.ScreenToWorld = AGPS_SV.stw
          AGPS_NS.Layers.AddQuestToTooltip = AGPS_SV.add GameTooltip:Hide()""")
        _square(lua, ns, False)
