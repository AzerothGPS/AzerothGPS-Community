"""A player's stutters on 1.4.6 (1.4.6.1): a Collector merging a hand-off trimmed its store once per record, and each trim
listed the whole store as a table per record: a 50-record batch into a full store took 243 ms and made 33.8 MB of
garbage in one frame (the harness, before the fix); every new NPC seen into a full store did the same, and every hello
heard redid every nameplate's icon. Bounded here: a hand-off trims each table once, a trim under the cap makes
nothing, a full store's trim picks only the records over the cap (exactly as many go as before: nothing more is
dropped), and hellos only redo the icons when a player's kind changes."""

import pytest

pytest.importorskip("lupa.lua51")


@pytest.fixture()
def game():
    from azerothgps.gameharness import start
    lua, ns = start()
    lua.execute("""
      AGPS_NS.Import.io.send = function() return 0 end
      AzerothGPS_Collected = nil
      UnitName = function(u) if u == "player" then return "Me" end end
      C_Map = C_Map or {}
      C_Map.GetBestMapForUnit = function() return 1420 end
      IsInInstance = function() return false end
      InCombatLockdown = function() return false end
      UnitIsAFK = function() return false end
    """)
    ns.settings.gps.volunteerRole = "none"
    ns.Volunteers.Refresh()
    lua.execute("AzerothGPS_Collected = nil")
    yield lua, ns
    ns.settings.gps.volunteerRole = "none"


FILL = """
  local V = AGPS_NS.Volunteers
  AzerothGPS_Collected = nil
  local recs = V.Store().records
  for i = 1, (...) do
    local r = { t = "n", id = 1000 + i, name = "Npc " .. i, cont = 0, x = i * 30, y = 500, z = 10, prec = 28,
      first = 1764600000, last = 1764600000 + i, n = 1, zone = "Elwynn Forest" }
    recs[V.SightKey(r.id, 0, r.x, r.y, nil)] = r
  end
"""

# (the garbage made by fn, the collector stopped: KB)
MEASURE = """
  local fn = ...
  collectgarbage("collect")
  collectgarbage("stop")
  local m0 = collectgarbage("count")
  fn()
  local kb = collectgarbage("count") - m0
  collectgarbage("restart")
  return kb
"""


def _count_trims(lua):
    lua.execute("""
      local V = AGPS_NS.Volunteers
      AGPS_TRIMS = 0
      local trim = AGPS_TRIM_WAS or V.TrimTable
      AGPS_TRIM_WAS = trim
      V.TrimTable = function(...) AGPS_TRIMS = AGPS_TRIMS + 1 return trim(...) end
    """)


def test_a_hand_off_into_a_full_store_trims_once_and_makes_little_garbage(game):
    lua, ns = game
    V = ns.Volunteers
    ns.settings.gps.volunteerRole = "collector"
    lua.execute(FILL, V.MAX_RECORDS)
    msgs = lua.execute("""
      local V = AGPS_NS.Volunteers
      local list = {}
      for i = 1, 50 do
        list[i] = { t = "n", id = 900000 + i, name = "New " .. i, cont = 0, x = i * 31, y = 900, z = 12, zsrc = "grid",
          io = "out", prec = 28, map = 1429, first = 1764700000, last = 1764700000 + i, n = 2, zone = "Elwynn Forest" }
      end
      return V.Chunks("b1", V.Pack(list))
    """)
    assert len(msgs) > 5  # (a real batch: many chunks, the last one merging)
    _count_trims(lua)
    lua.globals().AGPS_MSGS = msgs
    kb = lua.execute(MEASURE, lua.eval("""function()
      for _, m in ipairs(AGPS_MSGS) do AGPS_NS.Volunteers.OnMessage("AGPSv1", m, "WHISPER", "Scan-Realm") end
    end"""))
    assert lua.eval("AGPS_TRIMS") <= 2  # (the records' table once, the other tables touched once: was 50)
    assert kb < 3 * 1024, f"{kb:.0f} KB of garbage for one hand-off (was 33.8 MB)"
    assert sum(1 for _ in V.Store().records.keys()) == V.MAX_RECORDS  # (at the cap: exactly the 50 oldest went)


def test_a_trim_under_the_cap_makes_nothing(game):
    lua, ns = game
    V = ns.Volunteers
    lua.execute(FILL, V.MAX_RECORDS - 10)
    kb = lua.execute(MEASURE, lua.eval("function() AGPS_NS.Volunteers.Trim(AGPS_NS.Volunteers.Store().records) end"))
    assert kb < 16, f"{kb:.1f} KB made by a trim that trims nothing"


def test_new_sightings_into_a_full_store_drop_one_each_and_make_little_garbage(game):
    lua, ns = game
    V = ns.Volunteers
    ns.settings.gps.volunteerRole = "scanner"
    lua.execute(FILL, V.MAX_RECORDS)
    kb = lua.execute(MEASURE, lua.eval("""function()
      local V = AGPS_NS.Volunteers
      local w = { cont = 0, x = 7, y = 7, z = 1, zsrc = "grid", io = "out", map = 1429, zone = "Z" }
      AGPS_DROPPED = 0
      local trim = V.TrimTable
      V.TrimTable = function(...) local d = trim(...) AGPS_DROPPED = AGPS_DROPPED + d return d end
      for i = 1, 100 do V.Sight(800000 + i, "Seen " .. i, 10, 4, 40, w, i * 40, 7) end
      V.TrimTable = trim
    end"""))
    assert lua.eval("AGPS_DROPPED") == 100  # (one each: the store stays at its cap, never under it)
    assert sum(1 for _ in V.Store().records.keys()) == V.MAX_RECORDS
    assert kb < 1024, f"{kb:.0f} KB of garbage for 100 new sightings (was 13 MB for 20)"
    assert V.Store().records[V.SightKey(800100, 0, 4000, 7, 10)]  # (the newest kept)


@pytest.mark.parametrize("over", [4, 200])  # (picked in one pass; more than TRIM_PICK over: sorted)
def test_the_oldest_handed_on_records_still_go_first_and_no_more(game, over):
    lua, ns = game
    V = ns.Volunteers
    was = V.MAX_RECORDS
    V.MAX_RECORDS = 300
    try:
        recs = V.Store().records
        total = V.MAX_RECORDS + over
        for k in range(total):
            recs[f"k{k}"] = lua.table_from({"id": k, "last": 1000 + k, "sent": (k % 2 == 0) or None})
        assert V.Trim(recs) == over
        gone = {f"k{k}" for k in range(total)} - {str(k) for k in recs.keys()}
        assert gone == {f"k{k}" for k in range(0, 2 * over, 2)}  # (the handed-on ones, oldest first)
    finally:
        V.MAX_RECORDS = was


def test_hellos_redo_the_icons_only_when_a_players_kind_changes(game):
    lua, ns = game
    V = ns.Volunteers
    V.HelloReset()
    lua.execute("""
      local V = AGPS_NS.Volunteers
      AGPS_REFRESHES = 0
      local was = V.RefreshIcons
      V.RefreshIcons = function(...) AGPS_REFRESHES = AGPS_REFRESHES + 1 end
      AGPS_REFRESH_WAS = was
    """)
    try:
        for _ in range(14):  # (a channel's burst: the same player's hello over and over)
            V.OnMessage("AGPSv1", "H\t1.4.6", "CHANNEL", "Other-Realm")
        assert lua.eval("AGPS_REFRESHES") == 1
        V.OnMessage("AGPSv1", "S\t1420", "CHANNEL", "Other-Realm")  # (now a Scanner: its icon changes)
        V.OnMessage("AGPSv1", "S\t1420", "CHANNEL", "Other-Realm")
        assert lua.eval("AGPS_REFRESHES") == 2
        V.OnMessage("AGPSv1", "H\t1.4.6", "CHANNEL", "Third-Realm")
        assert lua.eval("AGPS_REFRESHES") == 3
    finally:
        lua.execute("AGPS_NS.Volunteers.RefreshIcons = AGPS_REFRESH_WAS")
