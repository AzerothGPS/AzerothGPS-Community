"""A quest's area cut off by a straight line (1.4.12, Kooki3z on the test build, Stranglethorn Vale by Bal'lal Ruins:
"sometimes quest area is cut off": the outline's bottom edge a straight line, the quest's mobs just past it).

The fine pass traces only a box: the coarse finds plus AREA_PAD cells, or, when the coarse pass found nothing (the
area not answered on that map yet, then looked for again around the player: the "local" look), one cell round the
first hit plus the pad. An area bigger than that box was cut at its edges. Now a fine pass whose inside reaches its
box's edge (not the map's) grows the box that way and traces again, AREA_GROW_MAX times at most.

The whole addon (gameharness) with a real traced area: the map's quest blob, as test_hidden_area_146.py."""

import math

import pytest

pytest.importorskip("lupa.lua51")

QUEST = 11
CENTER, R = (0.4, 0.6), 0.15  # (a big area: some 700 yd across, many coarse cells)


@pytest.fixture(scope="module")
def game():
    from azerothgps.gameharness import start
    lua, ns = start()
    lua.execute(f"""
      AGPS_OLD_QL = C_QuestLog
      AGPS_BLOB_ON = true
      C_QuestLog = setmetatable({{
        GetQuestsOnMap = function() return {{ {{ questID = 12, x = 0.8, y = 0.2 }},
          {{ questID = {QUEST}, x = {CENTER[0]}, y = {CENTER[1]} }} }} end,
        IsComplete = function() return false end,
        IsOnQuest = function() return true end,
        GetQuestObjectives = function() return {{ {{ text = "0/9 Bloodscalp Headhunter slain", finished = false }} }} end,
        GetTitleForQuestID = function() return "Bloodscalp Ears" end,
        GetNumQuestLogEntries = function() return 2, 2 end,
        GetInfo = function(i) return ({{ {{ questID = 12 }}, {{ questID = {QUEST} }} }})[i] end,
      }}, {{ __index = AGPS_OLD_QL }})
      AGPS_OLD_BLOB = C_Minimap
      C_Minimap = {{ IsInsideQuestBlob = function(q, u, v)
        if q == 12 then return (u - 0.8) ^ 2 + (v - 0.2) ^ 2 <= 0.0009 end  -- (another quest: the hit test chosen by it)
        return AGPS_BLOB_ON and q == {QUEST} and (u - {CENTER[0]}) ^ 2 + (v - {CENTER[1]}) ^ 2 <= {R * R}
      end }}
    """)
    st = ns.settings.gps
    st.layerQuests, st.layerQuestAreas = True, True
    yield lua, ns
    lua.execute("C_QuestLog = AGPS_OLD_QL C_Minimap = AGPS_OLD_BLOB")


def _trace(lua, ns):
    L = ns.Layers
    x, y, c = L.MapToWorld(1411, *CENTER)
    L.Areas(c, x, y, 1e6, lua.table(1411))
    L.TraceAll()


def _spawns():
    """Mobs all over the area: a ring just inside its edge (5% in) every 15 degrees, and its middle."""
    out = [CENTER]
    for k in range(24):
        a = k * math.pi / 12
        out.append((CENTER[0] + 0.95 * R * math.cos(a), CENTER[1] + 0.95 * R * math.sin(a)))
    return out


def _outside(lua, ns):
    L = ns.Layers
    bad = []
    for uv in _spawns():
        x, y, c = L.MapToWorld(1411, *uv)
        if not L.AreaContains(QUEST, c, x, y):
            bad.append(uv)
    return bad


def test_an_area_found_late_round_the_player_is_traced_whole(game):
    """Not answered at first (the empty trace), then found by the look round the player: every spawn inside."""
    lua, ns = game
    L = ns.Layers
    lua.execute("AGPS_BLOB_ON = false")
    _trace(lua, ns)
    x, y, c = L.MapToWorld(1411, *CENTER)
    assert not L.AreaContains(QUEST, c, x, y)  # (found nothing yet)
    lua.execute("AGPS_BLOB_ON = true")
    # (the player near the area's middle, the retry due)
    pu, pv = CENTER[0] + 0.02, CENTER[1] + 0.03
    x, y, c = L.MapToWorld(1411, pu, pv)
    lua.execute(f"""AGPS_POS[1], AGPS_POS[2], AGPS_POS[3] = {x}, {y}, {c}
      AGPS_GPMP = C_Map.GetPlayerMapPosition
      C_Map.GetPlayerMapPosition = function() return {{ GetXY = function() return {pu}, {pv} end }} end""")
    lua.execute(f"AGPS_T = AGPS_T + {L.AREA_EMPTY_RETRY + L.AREA_LIST_TTL + 1}")
    try:
        _trace(lua, ns)
    finally:
        lua.execute("C_Map.GetPlayerMapPosition = AGPS_GPMP")
    bad = _outside(lua, ns)
    assert not bad, f"spawns outside the drawn area (cut off): {bad}"
    # (and colored: its own quest color, as every quest's area, 1.4.12)
    assert ns.GPS.QuestAreaTints()[QUEST]


def test_a_coarse_found_area_is_not_cut_at_its_box(game):
    """The coarse finds' box too small (the pad taken away): grown until the inside clears its edges."""
    lua, ns = game
    L = ns.Layers
    pad = L.AREA_PAD
    try:
        L.AREA_PAD = 0
        lua.execute(f"""AGPS_T = AGPS_T + 5
          local o = AGPS_NS.Layers  -- (traced again: its objectives changed)
          C_QuestLog.GetQuestObjectives = function() return {{ {{ text = "1/9", finished = true }} }} end""")
        _trace(lua, ns)
        assert not _outside(lua, ns)
    finally:
        L.AREA_PAD = pad
