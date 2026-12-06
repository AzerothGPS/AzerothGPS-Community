"""Dungeon quests route to the dungeon's entrance (1.4.9; Kooki3z, after a player's report on 1.4.8 from Orgrimmar: an
Italian client, Horde, level 22, routing to a dungeon quest, Ragefire Chasm's by all signs: the line dotted, no route or
one out of the city toward the zeppelin, the frame rate down. #1156 fixed the city grid's side).

The quest side: WoW Forever's client has no dungeon maps at all (its UiMap table: zones, continents and cities only), so
the game gives a quest whose objective is inside a dungeon no spot (the quest route said "no location found") or one on
the zone's map by the way in. Now Layers.QuestStops puts it at the dungeon's way in (Lay.QuestDungeon: Data/
DungeonQuests.lua from the CMaNGOS dump, else the quest log's header being the dungeon's name), at its portal's height.

And the old stop itself: a spot a few yards off Ragefire Chasm's portal, with no height of its own, took the land sealed
under the Cleft of Shadow's floor (-24.75) for its height (N.GuessStopZ's lowest floor), and no walk reached it: the plan
searched the continent (150k+ nodes), never settled. Now N.GridFloorZ never guesses a buried patch (CityGrid.Buried).

The whole addon (gameharness), the world grid and city grid on (AGPS_TEST_WORLD_GRID=1's routing); the GPS map and the
world map mode both."""

import math

import pytest

pytest.importorskip("lupa.lua51")

RFC = 20389
RFC_DOOR = (1815.0, -4419.2)  # (Ragefire Chasm's portal in the Cleft of Shadow, Orgrimmar; its z1 -18.8)
VALLEY = (1630.0, -4410.0)  # (Orgrimmar's Valley of Strength)
CLEFT_BOX = (1760.0, 1880.0, -4470.0, -4340.0)  # (x0, x1, y0, y1: the Cleft of Shadow round the portal)
WC, WC_DOOR = 20043, (-738.5, -2217.8)  # (Wailing Caverns, the Barrens)
CROSSROADS = (-450.0, -2650.0)
DM, DM_DOOR = 20036, (-11208.7, 1675.9)  # (the Deadmines, Westfall: its portal down in the Defias Hideout)
SENTINEL_HILL = (-10630.0, 1080.0)
SLAYING_THE_BEAST, HIDDEN_ENEMIES, LEADERS_OF_THE_FANG, DEFIAS_BROTHERHOOD = 5761, 5728, 914, 166
SETTLE_FRAMES = 60
LONG_FRAMES = 600  # (a trip across a zone: the Crossroads to Wailing Caverns lands in about 270 frames)


@pytest.fixture(scope="module")
def game():
    from azerothgps.gameharness import start
    lua, ns = start()
    st = ns.settings.gps
    st.worldGrid, st.cityGrid = True, True
    ns.WorldGrid.Set(True)
    ns.CityGrid.Set(True)
    ns.Nav.FUN = False
    lua.execute("AGPS_LEVEL = 22; IsIndoors = function() return false end")
    lua.execute("""
      AGPS_QL = {}
      AGPS_OLD_QL = C_QuestLog
      local function find(id) for _, q in ipairs(AGPS_QL) do if q.id == id then return q end end end
      AGPS_QL_STUB = setmetatable({
        GetNumQuestLogEntries = function() return #AGPS_QL, #AGPS_QL end,
        GetInfo = function(i)
          local q = AGPS_QL[i]
          if q and q.header then return { title = q.header, isHeader = true } end
          return q and { questID = q.id, level = 22 }
        end,
        IsComplete = function(id) local q = find(id) return q and q.done or false end,
        IsOnQuest = function(id) return find(id) ~= nil end,
        GetTitleForQuestID = function(id) local q = find(id) return q and q.title end,
        GetQuestsOnMap = function(m)
          local out = {}
          for _, q in ipairs(AGPS_QL) do
            if q.map == m then out[#out + 1] = { questID = q.id, x = q.u, y = q.v } end
          end
          return out
        end,
        GetNextWaypoint = function() end,
        GetQuestWatchType = function() return 0 end,
        GetQuestDifficultyLevel = function() return 22 end,
        GetQuestTagInfo = function() end,
        GetLogIndexForQuestID = function(id) for i, q in ipairs(AGPS_QL) do if q.id == id then return i end end end,
        GetQuestObjectives = function() return {} end,
      }, { __index = AGPS_OLD_QL })
    """)
    return lua, ns


def _side(lua, ns, faction):
    lua.execute(f"UnitFactionGroup = function() return '{faction}', '{faction}' end")
    cdb = ns.CharDB()
    cdb.faction = faction
    if faction == "Horde":  # (Orgrimmar's and the Crossroads' flight paths known, as a level 22 Horde player's are)
        cdb.taxiNodes = lua.eval("{ [1414] = { nodes = { { nodeID = 23, known = true }, { nodeID = 22, known = true } } } }")
    else:
        cdb.taxiNodes = lua.eval("{ [1415] = { nodes = { { nodeID = 2, known = true }, { nodeID = 4, known = true } } } }")
    ns.Nav.FlightsChanged()


def _uv(ns, mapID, x, y):
    b = ns.Maps[mapID].bounds
    return (b[4] - y) / (b[4] - b[2]), (b[3] - x) / (b[3] - b[1])


@pytest.fixture
def log(game):
    """log(*q, at=(x, y, cont)): the quest log, each q a dict: id, title, header (a header row), done, and the game's spot
    for it, `spot` (x, y, uiMap). The player stands at `at`."""
    lua, ns = game
    lua.execute("C_QuestLog = AGPS_QL_STUB")
    ns.Nav.Clear()

    def set_log(*qs, at=(VALLEY[0], VALLEY[1], 1)):
        rows = []
        for q in qs:
            if "header" in q:
                rows.append("{ header = %r }" % q["header"])
                continue
            fields = [f"id = {q['id']}", f"title = {q.get('title', 'Quest')!r}"]
            if q.get("done"):
                fields.append("done = true")
            if "spot" in q:
                x, y, m = q["spot"]
                u, v = _uv(ns, m, x, y)
                fields += [f"map = {m}", f"u = {u}", f"v = {v}"]
            rows.append("{ " + ", ".join(fields) + " }")
        lua.execute("AGPS_QL = { " + ", ".join(rows) + " }")
        lua.execute(f"AGPS_T = (AGPS_T or 0) + 1000; AGPS_POS = {{ {at[0]}, {at[1]}, {at[2]} }}")

    yield set_log
    lua.execute("C_QuestLog = AGPS_OLD_QL AGPS_QL = {} "
                "GetInstanceInfo = function() return 'Eastern Kingdoms', 'none', 0, '', 5, 0, false, 0, 0 end")
    ns.Nav.Clear()


def _stops(ns):
    stops, counts = ns.Layers.QuestStops()
    return [dict(s.items()) for s in stops.values()] if stops else [], counts


def _settle(lua, ns, x, y, cont, frames=SETTLE_FRAMES * 3):
    """The route to the stops set worked out as the game does (in slices between frames): (frames till settled or None,
    its points)."""
    N, R = ns.Nav, ns.Router
    now = lua.eval("function() return os.clock() * 1000 end")
    N.ResetTrack()
    N.ResetGridTrack()
    R.SYNC_WALKS = False
    settled, r = None, None
    try:
        for k in range(frames):
            lua.execute(f"AGPS_T = AGPS_T + 0.05; AGPS_POS = {{ {x}, {y}, {cont} }}")
            N.Status(x, y, cont)
            r = N.Route(x, y, cont)
            t1 = now()
            while R.HasWork() and now() - t1 < 8:
                res = R.Pump(now() + 4, now)
                done, fixed = res if isinstance(res, tuple) else (res, None)
                if done:
                    N.SearchDone(fixed)
            if r and not r.pending:
                settled = k
                break
    finally:
        while R.HasWork():
            R.Pump(now() + 50, now)
        R.SYNC_WALKS = True
    pts = []
    full = r and not r.pending and r.fullFirst
    if full and full.pts:
        p = [full.pts[i] for i in range(1, len(full.pts) + 1)]
        pts = [(p[i], p[i + 1]) for i in range(0, len(p) - 1, 2)]
    return settled, pts


def _route(lua, ns, stops, at, frames=SETTLE_FRAMES * 3):
    N = ns.Nav
    N.Clear()
    ns.Router.Reset()
    lua.execute(f"AGPS_POS = {{ {at[0]}, {at[1]}, {at[2]} }}")
    tbl = lua.eval("{}")
    for i, s in enumerate(stops, 1):
        tbl[i] = lua.table_from(s)
    N.SetStops(tbl, False, "red")
    return _settle(lua, ns, *at, frames=frames)


# ------------------------------------------------------------------------------------------------------ the data
def test_the_shipped_data_has_ragefire_chasms_wailing_caverns_and_the_deadmines_quests(game):
    lua, ns = game

    class L:  # (Lay.QuestDungeon's level alone)
        @staticmethod
        def QuestDungeon(*a):
            r = ns.Layers.QuestDungeon(*a)
            return r[0] if isinstance(r, tuple) else r
        DungeonEntrance = ns.Layers.DungeonEntrance
    for q in (5723, 5725, HIDDEN_ENEMIES, SLAYING_THE_BEAST):  # (Ragefire Chasm's, the Horde's)
        assert L.QuestDungeon(q) == RFC, q
    assert L.QuestDungeon(LEADERS_OF_THE_FANG) == WC  # (the Barrens: the Horde's)
    assert L.QuestDungeon(DEFIAS_BROTHERHOOD) == DM  # (Westfall: the Alliance's)
    assert L.QuestDungeon(5722) is None and L.QuestDungeon(5722, True) == RFC  # (the satchel: found and turned in inside)
    assert L.QuestDungeon(1486) is None  # (Deviate Hides: the deviates outside Wailing Caverns drop them too)
    # every dungeon the data names has a way in on a continent to route to
    for t in ("DungeonQuests", "DungeonTurnIns"):
        for q, row in ns[t].items():
            e = L.DungeonEntrance(row[1], row[2], row[3])
            assert e is not None and e.cont in (0, 1), (t, q, row[1])


# --------------------------------------------------------------------------------- Ragefire Chasm from Orgrimmar
def test_a_ragefire_chasm_quest_with_no_spot_from_the_game_is_a_stop_at_its_portal(game, log):
    lua, ns = game
    _side(lua, ns, "Horde")
    log({"id": SLAYING_THE_BEAST, "title": "Slaying the Beast"})
    stops, counts = _stops(ns)
    assert len(stops) == 1 and not list(counts.missing.values()), (stops, counts)
    s = stops[0]
    assert (s["cont"], round(s["x"], 1), round(s["y"], 1)) == (1, *RFC_DOOR)
    assert s["quest"] == SLAYING_THE_BEAST and s["dungeon"] == RFC and "Ragefire Chasm" in s["name"]
    assert "parts" not in s  # (no quest area: the dungeon's way in)


def test_a_spot_the_game_gives_by_the_way_in_or_far_off_moves_to_the_portal(game, log):
    lua, ns = game
    _side(lua, ns, "Horde")
    # (by the way in, on Orgrimmar's map; and, whatever the game's spot, in Durotar's middle)
    log({"id": SLAYING_THE_BEAST, "title": "Slaying the Beast", "spot": (1805.0, -4424.0, 1454)},
        {"id": HIDDEN_ENEMIES, "title": "Hidden Enemies", "spot": (300.0, -4500.0, 1411)})
    stops, _ = _stops(ns)
    assert sorted((s["quest"], round(s["x"], 1), round(s["y"], 1)) for s in stops) == [
        (HIDDEN_ENEMIES, *RFC_DOOR), (SLAYING_THE_BEAST, *RFC_DOOR)]


def test_a_quest_under_a_dungeons_header_the_data_hasnt_goes_to_its_way_in_and_others_stay(game, log):
    lua, ns = game
    _side(lua, ns, "Horde")
    log({"header": "Ragefire Chasm"},
        {"id": 990001, "title": "No spot"},  # (none from the game: its way in)
        {"id": 990002, "title": "By the door", "spot": (1830.0, -4440.0, 1454)},  # (near its way in: its way in)
        {"id": 990003, "title": "Far off", "spot": (300.0, -4500.0, 1411)},  # (far off: the game's spot kept)
        {"header": "Durotar"},
        {"id": 990004, "title": "Durotar's"})  # (not a dungeon's: missing, as before)
    stops, counts = _stops(ns)
    got = {s["quest"]: (round(s["x"], 1), round(s["y"], 1)) for s in stops}
    assert got[990001] == RFC_DOOR and got[990002] == RFC_DOOR
    assert got[990003] != RFC_DOOR and 990004 not in got
    assert list(counts.missingIDs.values()) == [990004]


def test_inside_ragefire_chasm_the_quest_is_as_before(game, log):
    lua, ns = game
    _side(lua, ns, "Horde")
    log({"id": SLAYING_THE_BEAST, "title": "Slaying the Beast"})
    lua.execute("GetInstanceInfo = function() return 'Ragefire Chasm', 'party', 1, '', 5, 0, false, 389, 0 end")
    stops, counts = _stops(ns)
    assert stops == [] and list(counts.missingIDs.values()) == [SLAYING_THE_BEAST]


def test_a_turn_in_outside_stays_at_its_npc(game, log):
    lua, ns = game
    _side(lua, ns, "Horde")
    neeru = (1801.6, -4374.5)  # (Neeru Fireblade takes Slaying the Beast, in the Cleft)
    log({"id": SLAYING_THE_BEAST, "title": "Slaying the Beast", "done": True, "spot": (*neeru, 1454)})
    stops, _ = _stops(ns)
    assert len(stops) == 1 and stops[0].get("dungeon") is None
    assert math.dist((stops[0]["x"], stops[0]["y"]), neeru) < 10


@pytest.mark.parametrize("world_map", [False, True])
def test_the_ragefire_chasm_quest_from_orgrimmar_routes_to_its_portal_and_settles(game, log, world_map):
    lua, ns = game
    G, N, st = ns.GPS, ns.Nav, ns.settings.gps
    _side(lua, ns, "Horde")
    was = (st.shown, st.minimized, st.useWorldMap)
    if world_map:
        from test_world_map_host import SETUP
        lua.execute(SETUP)
        st.shown, st.minimized, st.useWorldMap = True, None, True
        G.ApplySettings()
        lua.globals().AzerothGPS_ToggleMap()
        assert G.WorldMapHosted()
    try:
        log({"id": SLAYING_THE_BEAST, "title": "Slaying the Beast"})
        assert G.RouteToQuest(SLAYING_THE_BEAST)  # (as Route Here, the quest picked, a double-click do)
        d = N.stops[1]
        assert (round(d.x, 1), round(d.y, 1), d.cont, d.quest) == (*RFC_DOOR, 1, SLAYING_THE_BEAST)
        assert d.z == pytest.approx(-18.8) and d.zSource == "own"  # (the portal's height, the Cleft's floor)
        settled, pts = _settle(lua, ns, VALLEY[0], VALLEY[1], 1)
        assert settled is not None and settled <= SETTLE_FRAMES, settled  # (main: never, 150k+ nodes)
        assert pts and math.dist(pts[-1], RFC_DOOR) < 3, pts[-1:]
        assert all(x > 1600 for x, _ in pts), "out of the city"  # (never out past the Valley of Strength's gate)
        lua.execute("AGPS_T = AGPS_T + 1")
        G.Update()  # (the map drawn with it: no error)
    finally:
        if world_map:
            lua.execute("WorldMapFrame:Hide() ToggleWorldMap = nil")
        st.shown, st.minimized, st.useWorldMap = was
        G.ApplySettings()


def test_no_stop_guess_by_the_cleft_of_shadow_is_on_the_land_sealed_under_it(game):
    # (the old stop: a spot a few yards off the portal guessed -24.75, the land under the Cleft's floor, and the route
    # searched 150k+ nodes, never settling; every spot round the portal now gets an open floor)
    lua, ns = game
    N, CG = ns.Nav, ns.CityGrid
    c = CG.City("Orgrimmar")
    x0, x1, y0, y1 = CLEFT_BOX
    r = N.STOP_OPEN_NEAR_CELLS

    def floors(x, y, buried):  # (the heights of the cell's floors, buried or open)
        ci = CG.CellAt(c, x, y)
        return [f.z for f in CG.SurfacesAt(c, x, y).values() if f.ci == ci and bool(CG.Buried(c, f.s, f.ci)) == buried]

    bad, n = [], 0
    for i in range(int((x1 - x0) / 3) + 1):
        for j in range(int((y1 - y0) / 3) + 1):
            x, y = x0 + i * 3, y0 + j * 3
            z = N.GridFloorZ(1, x, y)
            if z is None:
                continue
            n += 1
            if any(abs(fz - z) < 0.01 for fz in floors(x, y, True)):
                # (a buried floor's height: only if no open floor within reach has it)
                near = [fz for di in range(-r, r + 1) for dj in range(-r, r + 1)
                        for fz in floors(x + di * 3, y + dj * 3, False)]
                if not any(abs(fz - z) < 0.01 for fz in near):
                    bad.append((x, y, z))
    assert n > 1000 and not bad, (n, bad[:10])


@pytest.mark.parametrize("off", [(4.0, 0.0), (-10.0, -5.0), (12.0, 0.0)])
def test_a_stop_a_few_yards_off_ragefire_chasms_portal_settles(game, log, off):
    lua, ns = game
    _side(lua, ns, "Horde")
    goal = {"x": RFC_DOOR[0] + off[0], "y": RFC_DOOR[1] + off[1], "cont": 1, "name": "q"}
    settled, pts = _route(lua, ns, [goal], (VALLEY[0], VALLEY[1], 1))
    assert settled is not None and settled <= SETTLE_FRAMES, settled  # (main: never, 150k+ nodes)
    assert pts and math.dist(pts[-1], (goal["x"], goal["y"])) < 3


# --------------------------------------------------------------------------------------- the other dungeons
def test_leaders_of_the_fang_from_the_crossroads_routes_to_wailing_caverns_way_in(game, log):
    lua, ns = game
    _side(lua, ns, "Horde")
    at = (CROSSROADS[0], CROSSROADS[1], 1)
    log({"id": LEADERS_OF_THE_FANG, "title": "Leaders of the Fang"}, at=at)
    stops, _ = _stops(ns)
    assert [(s["cont"], round(s["x"], 1), round(s["y"], 1)) for s in stops] == [(1, *WC_DOOR)]
    settled, pts = _route(lua, ns, stops, at, LONG_FRAMES)
    assert settled is not None, settled
    assert pts and math.dist(pts[-1], WC_DOOR) < 3


def test_the_defias_brotherhood_from_sentinel_hill_routes_to_the_deadmines_way_in(game, log):
    lua, ns = game
    _side(lua, ns, "Alliance")
    at = (SENTINEL_HILL[0], SENTINEL_HILL[1], 0)
    try:
        log({"id": DEFIAS_BROTHERHOOD, "title": "The Defias Brotherhood"}, at=at)
        stops, _ = _stops(ns)
        assert [(s["cont"], round(s["x"], 1), round(s["y"], 1)) for s in stops] == [(0, *DM_DOOR)]
        settled, pts = _route(lua, ns, stops, at, LONG_FRAMES)
        assert settled is not None, settled
        assert pts and math.dist(pts[-1], DM_DOOR) < 3
    finally:
        _side(lua, ns, "Horde")


def test_a_scarlet_monastery_quest_goes_to_its_wings_way_in(game, log):
    lua, ns = game
    log({"id": 1050, "title": "Mythology of the Titans"},  # (the Library's book)
        {"id": 1053, "title": "In the Name of the Light"},  # (the Cathedral's Mograine and Whitemane)
        at=(2254.0, 293.0, 0))
    stops, _ = _stops(ns)
    got = {s["quest"]: s["name"] for s in stops}
    assert got[1050].endswith("(Scarlet Monastery: Library)"), got
    assert got[1053].endswith("(Scarlet Monastery: Cathedral)"), got
