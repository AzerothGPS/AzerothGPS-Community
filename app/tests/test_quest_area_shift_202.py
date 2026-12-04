"""Shift-click a quest's objective icon: that one quest's area hidden or shown (item 202, Kooki3z 2026-12-01: "allow
shift-left click to disable/enable the quest area just for that one quest"). Not drawn (EachArea's fillFn callers);
Lay.Areas still has it traced, and since 1.4.6 (item 215, test_hidden_area_146.py) it doesn't count for "in the quest
area" (AreaContains / QuestsAt). Saved per character by quest, let go once the
quest leaves the log; Options > Map's "Shift-click a quest icon to hide its area" (on by default) turns it off."""

import pytest

pytest.importorskip("lupa.lua51")

QUEST = 7


@pytest.fixture(scope="module")
def game():
    from azerothgps.gameharness import start
    lua, ns = start()
    lua.execute(f"""
      AGPS_OLD_QL = C_QuestLog
      AGPS_LOG = {{ {QUEST} }}
      C_QuestLog = setmetatable({{
        GetQuestsOnMap = function() return {{ {{ questID = {QUEST}, x = 0.4, y = 0.6 }} }} end,
        IsComplete = function() return false end,
        GetQuestObjectives = function() return {{ {{ finished = false }} }} end,
        GetNumQuestLogEntries = function() return #AGPS_LOG, #AGPS_LOG end,
        GetInfo = function(i) return AGPS_LOG[i] and {{ questID = AGPS_LOG[i] }} end,
      }}, {{ __index = AGPS_OLD_QL }})
      AGPS_OLD_BLOB = C_Minimap
      C_Minimap = {{ IsInsideQuestBlob = function(q, u, v) return q == {QUEST} and (u - 0.4) ^ 2 + (v - 0.6) ^ 2 <= 0.01 end }}
    """)
    st = ns.settings.gps
    st.layerQuests, st.layerQuestAreas = True, True
    yield lua, ns
    lua.execute("C_QuestLog = AGPS_OLD_QL C_Minimap = AGPS_OLD_BLOB")


def _drawn(lua, ns):
    L = ns.Layers
    maps = lua.table(1411)
    b = ns.Maps[1411].bounds
    cx, cy = (b[1] + b[3]) / 2, (b[2] + b[4]) / 2
    L.Areas(1, cx, cy, 1e6, maps)
    L.TraceAll()
    segs, fills = [], []
    L.EachArea(1, cx, cy, 1e6, maps, lambda *a: segs.append(a), lambda *a: fills.append(a))
    kept = list(L.Areas(1, cx, cy, 1e6, maps).values())
    return len(segs), len(fills), len(kept)


def _icon(lua, ns):
    b = lua.eval("function() return CreateFrame('Button') end")()
    b.questID, b.objective = QUEST, True
    return b


def test_shift_click_hides_and_shows_that_quests_area_only_in_the_drawing(game):
    lua, ns = game
    G, L = ns.GPS, ns.Layers
    segs, fills, kept = _drawn(lua, ns)
    assert segs > 0 and fills > 0 and kept > 0
    b = _icon(lua, ns)
    assert G.QuestAreaClickLine(b) == "Shift-click: hide this quest's area"
    assert G.QuestAreaShiftClick(b) and L.QuestAreaHidden(QUEST)
    segs2, fills2, kept2 = _drawn(lua, ns)
    assert segs2 == 0 and fills2 == 0  # (not drawn)
    assert kept2 == kept  # (still traced: shown again at once)
    assert ns.CharDB().hiddenQuestAreas[QUEST] is True  # (saved per character)
    assert G.QuestAreaClickLine(b) == "Shift-click: show this quest's area"
    assert G.QuestAreaShiftClick(b) and not L.QuestAreaHidden(QUEST)
    assert _drawn(lua, ns)[0] == segs


def test_a_turn_in_or_the_option_off_leaves_the_click_alone(game):
    lua, ns = game
    G, L, st = ns.GPS, ns.Layers, ns.settings.gps
    b = _icon(lua, ns)
    b.objective = None  # (a turn-in's mark: no area)
    assert not G.QuestAreaShiftClick(b) and G.QuestAreaClickLine(b) is None
    b.objective = True
    st.questAreaShiftClick = False
    try:
        assert not G.QuestAreaShiftClick(b) and G.QuestAreaClickLine(b) is None and not L.QuestAreaHidden(QUEST)
    finally:
        st.questAreaShiftClick = True
    assert ns.Options.NEW_TAGS["questAreaShiftClick"] == "1.4.5"


def test_a_hidden_area_is_let_go_when_its_quest_leaves_the_log(game):
    lua, ns = game
    L = ns.Layers
    L.ToggleQuestArea(QUEST)
    assert L.QuestAreaHidden(QUEST)
    L.PruneHiddenAreas()
    assert L.QuestAreaHidden(QUEST)  # (still in the log)
    lua.execute("AGPS_LOG = { 99 }")
    try:
        L.PruneHiddenAreas()
        assert not L.QuestAreaHidden(QUEST)
    finally:
        lua.execute(f"AGPS_LOG = {{ {QUEST} }}")
