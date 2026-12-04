"""Questie's NPC data looked up at run time (1.4.6, Kooki3z 2026-12-02; QuestieData.lua, option useQuestieData). With
Questie installed and started, the NPCs (and objects, and quest turn-ins) our own data hasn't are looked up in the
player's own Questie database: read only, pcall'd, kept for the session; nothing copied into our files or saved. Our
data and the volunteers' always win; Questie's spots have no height (`noHeight`). Off cleanly with Questie absent, not
started yet, or erroring. A mocked Questie here (its loader's modules: QuestieDB's Query*Single and NPCPointers,
ZoneDB:GetUiMapIdByAreaId)."""

import pytest

from azerothgps.paths import ADDON_DIR

BRILL = (2254.0, 293.0, 0)
TIRISFAL_AREA, TIRISFAL_MAP = 85, 1420

MOCK = """
AGPS_QCALLS = 0
local npcs, objects, quests = {}, {}, {}
AGPS_QNPCS, AGPS_QOBJECTS, AGPS_QQUESTS = npcs, objects, quests
local function get(t) return function(id, key)
  AGPS_QCALLS = AGPS_QCALLS + 1
  if AGPS_QERROR then error("Questie broke") end
  local r = t[id]
  return r and r[key]
end end
local pointers = setmetatable({}, { __index = function() return nil end })
AGPS_QPOINTERS = pointers
local zdb = {}
function zdb:GetUiMapIdByAreaId(area)
  if AGPS_QZONE_ERROR then error("no zones") end
  return ({ [85] = 1420 })[area]
end
Questie = { started = true }
QuestieLoader = { _modules = { QuestieDB = { NPCPointers = pointers, QueryNPCSingle = get(npcs),
  QueryObjectSingle = get(objects), QueryQuestSingle = get(quests) }, ZoneDB = zdb } }
"""


def _pct(ns, x, y, ui=TIRISFAL_MAP):
    b = ns.Maps[ui].bounds
    v = (b[3] - x) / (b[3] - b[1])
    u = (b[4] - y) / (b[4] - b[2])
    return u * 100, v * 100


@pytest.fixture(scope="module")
def game():
    pytest.importorskip("lupa.lua51")
    from azerothgps.gameharness import start
    lua, ns = start()
    return lua, ns


def test_nothing_is_asked_at_login_and_absent_is_off(game):
    lua, ns = game
    QZ = ns.QuestieData
    assert QZ.index is None and QZ.building is None
    assert lua.eval("rawget(_G, 'Questie')") is None
    assert not QZ.Ready() and QZ.Npc(5688) is None and QZ.NameIndex(True) is None
    assert QZ.QuestEnderNear(1, 0, BRILL[0], BRILL[1], 120) is None
    assert ns.GPS.QuestieEntries("vendor", 8, lua.eval("{}"), lua.eval("{}"), BRILL[0], BRILL[1], 0) is not None


@pytest.fixture
def questie(game):
    lua, ns = game
    was_npcs = ns.db.npcs
    ns.db.npcs = lua.eval("{}")
    ns.CharDB().faction = "Horde"
    ns.settings.gps.useQuestieData = True
    lua.execute(MOCK)
    lua.execute(f"AGPS_POS = {{ {BRILL[0]}, {BRILL[1]}, {BRILL[2]} }}")
    ns.QuestieData.Reset()
    ns.GPS.questieSearch = None
    yield lua, ns
    lua.execute("Questie = nil QuestieLoader = nil AGPS_QERROR = nil AGPS_QZONE_ERROR = nil")
    ns.QuestieData.Reset()
    ns.GPS.questieSearch = None
    ns.db.npcs = was_npcs
    ns.settings.gps.useQuestieData = True


def _npc(lua, ns, id, name, x, y, side="H", title=None, area=TIRISFAL_AREA):
    u, v = _pct(ns, x, y)
    t = f'"{title}"' if title else "nil"
    s = f'"{side}"' if side else "nil"
    lua.execute(f"""AGPS_QNPCS[{id}] = {{ name = "{name}", subName = {t}, friendlyToFaction = {s},
      spawns = {{ [{area}] = {{ {{ {u}, {v} }} }} }} }} AGPS_QPOINTERS[{id}] = true""")


def _search(ns, text, max=30):
    res = ns.GPS.SearchPlaces(text, max)
    return [res[i] for i in range(1, len(res) + 1)]


def _questie_rows(ns, text):
    return [e for e in _search(ns, text) if e.fromQuestie]


def test_an_npc_only_questie_has_is_found_at_its_spot_with_no_height(questie):
    lua, ns = questie
    _npc(lua, ns, 990001, "Zorvex the Lantern Keeper", 2300.0, 300.0, title="Lantern Keeper")
    ns.QuestieData.NameIndex(True)
    (e,) = _questie_rows(ns, "lantern keeper")
    assert str(e.name) == "Zorvex the Lantern Keeper" and e.id == 990001 and e.npc and e.noHeight
    assert e.z is None and e.cont == 0
    assert e.x == pytest.approx(2300.0, abs=0.01) and e.y == pytest.approx(300.0, abs=0.01)
    assert e.yd == pytest.approx(((2300 - BRILL[0]) ** 2 + (300 - BRILL[1]) ** 2) ** 0.5, abs=0.01)
    assert str(e.sub).startswith("Lantern Keeper, ") and str(e.sub).endswith("(Questie)")
    # picked: a stop with no height, its NPC's id (the Target button's), marked noHeight
    lua.execute("AGPS_OLDADD = AGPS_NS.GPS.AddStopAt AGPS_NS.GPS.AddStopAt = function(...) AGPS_ADDED = { ... } end")
    try:
        ns.GPS.PickSearchEntry(e)
        got = lua.eval("AGPS_ADDED")
        assert got[1] == e.x and got[2] == e.y and str(got[3]) == "Zorvex the Lantern Keeper" and got[4] == 0
        assert got[6] is None and got[9] == 990001 and got[11] is True
    finally:
        lua.execute("AGPS_NS.GPS.AddStopAt = AGPS_OLDADD AGPS_OLDADD = nil AGPS_ADDED = nil")


def test_the_stop_keeps_no_height_through_the_route(questie):
    lua, ns = questie
    N = ns.Nav
    N.Clear()
    stop = lua.eval("function(x, y) return { x = x, y = y, cont = 0, name = 'Zorvex', noHeight = true } end")(2300.0, 300.0)
    assert N.AddStop(stop)
    try:
        got = [N.stops[i] for i in range(1, len(N.stops) + 1) if str(N.stops[i].name) == "Zorvex"]
        assert got and got[0].noHeight and got[0].zSource != "own" and got[0].z is None
    finally:
        N.Clear()


def test_our_data_wins_by_id_and_by_name(questie):
    lua, ns = questie
    # (Innkeeper Renee, Brill's: shipped, id 5688. Questie's copy of her somewhere else is never listed)
    _npc(lua, ns, 5688, "Innkeeper Renee", 2400.0, 400.0, title="Innkeeper")
    # (another id, the same name as ours: ours is the one listed)
    _npc(lua, ns, 990002, "Innkeeper Renee", 2410.0, 410.0, title="Innkeeper")
    ns.QuestieData.NameIndex(True)
    rows = _search(ns, "Innkeeper Renee")
    renee = [e for e in rows if str(e.name) == "Innkeeper Renee"]
    assert len(renee) == 1 and not renee[0].fromQuestie and renee[0].shipped
    # (one talked to, not shipped: ours too)
    _npc(lua, ns, 990003, "Grimble Talked", 2310.0, 310.0)
    lua.execute("AGPS_NS.db.npcs[990003] = { name = 'Grimble Talked', cont = 0, x = 2310, y = 310, z = 40 }")
    ns.QuestieData.Reset()
    ns.GPS.questieSearch = None
    ns.QuestieData.NameIndex(True)
    assert _questie_rows(ns, "Grimble Talked") == []


def test_the_other_factions_and_hostile_ones_are_left_out(questie):
    lua, ns = questie
    _npc(lua, ns, 990004, "Sentinel Qyx", 2300.0, 300.0, side="A")
    _npc(lua, ns, 990005, "Hostile Qyx", 2300.0, 300.0, side=None)
    _npc(lua, ns, 990006, "Both Qyx", 2300.0, 300.0, side="AH")
    ns.QuestieData.NameIndex(True)
    assert [str(e.name) for e in _questie_rows(ns, "qyx")] == ["Both Qyx"]


def test_not_started_or_option_off_finds_none_and_asks_nothing(questie):
    lua, ns = questie
    _npc(lua, ns, 990007, "Pending Plinth", 2300.0, 300.0)
    lua.execute("Questie.started = false AGPS_QCALLS = 0")
    assert not ns.QuestieData.Ready() and ns.QuestieData.NameIndex(True) is None
    assert _questie_rows(ns, "Pending Plinth") == [] and lua.eval("AGPS_QCALLS") == 0
    lua.execute("Questie.started = true")  # (started later: found then, nothing kept from before)
    ns.QuestieData.NameIndex(True)
    assert [str(e.name) for e in _questie_rows(ns, "Pending Plinth")] == ["Pending Plinth"]
    ns.settings.gps.useQuestieData = False
    lua.execute("AGPS_QCALLS = 0")
    assert _questie_rows(ns, "Pending Plinth") == [] and lua.eval("AGPS_QCALLS") == 0
    assert ns.QuestieData.Npc(990007) is None and lua.eval("AGPS_QCALLS") == 0  # (nothing, kept or new, while off)


def test_errors_in_questie_are_caught(questie):
    lua, ns = questie
    _npc(lua, ns, 990008, "Broken Bix", 2300.0, 300.0)
    lua.execute("AGPS_QERROR = true")
    assert ns.QuestieData.NameIndex(True).done  # (every name failed: none)
    assert _questie_rows(ns, "Broken Bix") == []
    assert ns.QuestieData.QuestEnderNear(424242, 0, BRILL[0], BRILL[1], 120) is None
    lua.execute("AGPS_QERROR = nil AGPS_QZONE_ERROR = true")
    ns.QuestieData.Reset()
    n = ns.QuestieData.Npc(990008)
    assert str(n.name) == "Broken Bix" and len(n.spots) == 0  # (no zone: no spot)
    lua.execute("QuestieLoader._modules = 'odd'")  # (not the shape we know)
    ns.QuestieData.Reset()
    assert not ns.QuestieData.Ready()


def test_lookups_are_kept_for_the_session(questie):
    lua, ns = questie
    _npc(lua, ns, 990009, "Cached Cog", 2300.0, 300.0)
    QZ = ns.QuestieData
    QZ.Npc(990009)
    lua.execute("AGPS_QCALLS = 0")
    for _ in range(5):
        QZ.Npc(990009)
    assert lua.eval("AGPS_QCALLS") == 0
    QZ.NameIndex(True)
    _questie_rows(ns, "Cached Cog")
    lua.execute("AGPS_QCALLS = 0")
    _questie_rows(ns, "Cached Cog")
    assert lua.eval("AGPS_QCALLS") == 0


def test_the_name_index_is_made_a_slice_a_frame(questie):
    lua, ns = questie
    for k in range(25):
        _npc(lua, ns, 991000 + k, f"Slice Npc {k}", 2300.0, 300.0)
    lua.execute("""AGPS_TIMERS = {} AGPS_OLDAFTER = C_Timer.After
      C_Timer.After = function(_, f) AGPS_TIMERS[#AGPS_TIMERS + 1] = f end""")
    QZ = ns.QuestieData
    QZ.INDEX_CHUNK = 10
    try:
        assert QZ.NameIndex() is None and QZ.building
        assert _questie_rows(ns, "Slice Npc") == []  # (not made yet: none, no wait)
        ticks = 0
        while lua.eval("#AGPS_TIMERS") > 0:
            lua.execute("local f = table.remove(AGPS_TIMERS, 1) AGPS_QCALLS = 0 f()")
            assert lua.eval("AGPS_QCALLS") <= 10
            ticks += 1
        assert ticks >= 3 and QZ.index.done and QZ.building is None
        assert len(_questie_rows(ns, "Slice Npc")) == 25
    finally:
        QZ.INDEX_CHUNK = 2000
        lua.execute("C_Timer.After = AGPS_OLDAFTER AGPS_TIMERS = nil")


def test_a_turn_in_our_data_hasnt_is_at_questies_npc_or_object(questie):
    lua, ns = questie
    Lay = ns.Layers
    qid = 424242
    assert Lay.QuestEnders(qid) is None
    _npc(lua, ns, 990010, "Turnin Tova", 2300.0, 300.0)
    lua.execute(f"AGPS_QQUESTS[{qid}] = {{ finishedBy = {{ {{ 990010 }}, nil }} }}")
    s = Lay.QuestNpcSpot(qid, 0, 2280.0, 290.0)
    assert s.id == 990010 and str(s.name) == "Turnin Tova" and s.noHeight and s.z is None
    assert s.x == pytest.approx(2300.0, abs=0.01)
    assert Lay.QuestNpcSpot(qid, 0, 2800.0, 900.0) is None  # (beyond QUEST_NPC_STOP_YD)
    # the quest route's turn-in stop: moved there with no height; one whose spot ours knows a height for stays
    stop = lua.eval("function(q) return { quest = q, turnin = true, cont = 0, x = 2280, y = 290 } end")(qid)
    Lay.AtQuestNpc(stop)
    assert stop.npcId == 990010 and stop.noHeight and stop.z is None and stop.x == pytest.approx(2300.0, abs=0.01)
    stop = lua.eval("function(q) return { quest = q, turnin = true, cont = 0, x = 2280, y = 290, z = 60 } end")(qid)
    Lay.AtQuestNpc(stop)
    assert stop.npcId == 990010 and not stop.noHeight and stop.z == 60 and stop.x == 2280
    # an object takes it in: its spot, no NPC for the Target button
    u, v = _pct(ns, 2290.0, 295.0)
    lua.execute(f"""AGPS_QOBJECTS[5000] = {{ name = "Dusty Crate", spawns = {{ [85] = {{ {{ {u}, {v} }} }} }} }}
      AGPS_QQUESTS[{qid + 1}] = {{ finishedBy = {{ nil, {{ 5000 }} }} }}""")
    o = Lay.QuestNpcSpot(qid + 1, 0, 2280.0, 290.0)
    assert o.id is None and o.object == 5000 and str(o.name) == "Dusty Crate" and o.noHeight
    stop = lua.eval("function(q) return { quest = q, turnin = true, cont = 0, x = 2280, y = 290 } end")(qid + 1)
    Lay.AtQuestNpc(stop)
    assert stop.npcId is None and stop.noHeight and stop.x == pytest.approx(2290.0, abs=0.01)


def test_a_shipped_turn_in_is_never_asked_of_questie(questie):
    lua, ns = questie
    Lay = ns.Layers
    packed = ns.QuestEndersPacked
    qid = int(str(packed).split()[0])  # (the first quest our data has its enders for)
    lua.execute("AGPS_QCALLS = 0")
    Lay.QuestNpcSpot(qid, 0, BRILL[0], BRILL[1])
    assert lua.eval("AGPS_QCALLS") == 0


def test_a_way_at_an_npc_our_data_hasnt_takes_questies_id(questie):
    lua, ns = questie
    _npc(lua, ns, 990011, "Wayward Wim", 2300.0, 300.0)
    ns.QuestieData.NameIndex(True)
    u, v = _pct(ns, 2300.0, 300.0)
    stops, _ = ns.Import.Parse(f"/way #{TIRISFAL_MAP} {u:.4f} {v:.4f} Wayward Wim", TIRISFAL_MAP)
    assert stops[1].npcId == 990011 and str(stops[1].npcName) == "Wayward Wim" and stops[1].z is None
    stops, _ = ns.Import.Parse(f"/way #{TIRISFAL_MAP} {u + 5:.4f} {v:.4f} Wayward Wim", TIRISFAL_MAP)
    assert stops[1].npcId is None  # (too far from its spot)


def test_the_file_copies_nothing_of_questie():
    text = (ADDON_DIR / "QuestieData.lua").read_text(encoding="utf-8")
    # (no saving: never ns.db, the character's db or a SavedVariables table; no ImportModule: read its modules only)
    for bad in ("ns.db", "CharDB", "AzerothGPSDB", "ImportModule(", "loadstring", "setfenv"):
        assert bad not in text, bad
    assert "pcall" in text
    toc = (ADDON_DIR / "AzerothGPS.toc").read_text(encoding="utf-8")
    assert "QuestieData.lua" in toc and "Questie" not in toc.replace("QuestieData.lua", "")  # (no dependency on it)
