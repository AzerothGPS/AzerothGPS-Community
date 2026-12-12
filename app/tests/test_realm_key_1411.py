"""The character's key with no realm name (1.4.11). On WoW Forever GetRealmName() gives "" all session, so a character
with no record of its own yet was saved as "?-<name>", apart from the rest. Now the realm is the one most records are
saved under (kept as db.fallbackRealm), and a "?-<name>" record is taken into the character's own key additively:
neither record deleted, a one-time backup first, field by field, the profile and every account-wide option untouched.

Kooki3z, 2026-12-11: "just make sure it doesn't wipe settings like the last time". The fixture is a trimmed copy of a
real saved file's shape (placeholder names): every option and every record's field must come through unchanged.
"""

import pytest

pytest.importorskip("lupa.lua51")

REALM = "Realm Seven"
OTHER = "Realm Six"

# (a Lua value as one text, keys sorted: two the same are the same text)
DUMP = """
local function dump(v, seen)
  local t = type(v)
  if t ~= "table" then return t == "string" and string.format("%q", v) or tostring(v) end
  local keys = {}
  for k in pairs(v) do keys[#keys + 1] = k end
  table.sort(keys, function(a, b) return tostring(a) < tostring(b) end)
  local out = {}
  for _, k in ipairs(keys) do out[#out + 1] = "[" .. dump(k) .. "]=" .. dump(v[k]) end
  return "{" .. table.concat(out, ",") .. "}"
end
return dump
"""

FIXTURE = """
return {
  settings = { gps = { useFlights = true, avoidHostile = true, avoidHighZones = true, eliteOffset = -10,
    flyAllowance = 2, worldGrid = true, routeColor = "marker", taxiIconSize = 100 }, minimap = { hide = false } },
  profiles = {
    Main = { gps = { useFlights = true, flightMapRing = true, routeColorAllStops = false, zoom = 402 } },
    Healer = { gps = { useFlights = false, routeColor = "pink" } },
  },
  chars = {
    ["%(R)s-Alpha One"] = { faction = "Horde", profile = "Main", bind = { name = "Hammerfall", cont = 0, x = -1108.6, y = -3542.4 },
      taxiNodes = { [1415] = { time = 1000, source = "login", nodes = { { nodeID = 11, name = "Undercity", known = true },
        { nodeID = 13, name = "Tarren Mill", known = true } } } },
      flights = { ["Undercity > Tarren Mill"] = { seconds = 144.9, samples = 3 } },
      stops = { { cont = 0, x = -915.7, y = -3627.9, name = "Iron Deposit" }, { cont = 0, x = -827.6, y = -3634.9, name = "Tin Vein" } },
      loop = true, moveSpeeds = { [5118] = 9.52 } },
    ["%(R)s-Bravo Two"] = { faction = "Horde", profile = "Healer", bind = { name = "The Sepulcher", cont = 0 },
      taxiNodes = { [1463] = { time = 900, source = "taximap", nodes = { { nodeID = 10, known = true } } } },
      floorTrack = { time = 1500, x = 1551.6, y = 270.6, z = -58.5, level = 10001 }, flights = {} },
    ["%(O)s-Echo Five"] = { faction = "Alliance", taxiNodes = {}, flights = {} },
    ["?-Charlie Three"] = { faction = "Horde", guidePick = "RestedXP", rxpFollow = false,
      bind = { name = "Freewind Post", cont = 1, x = -5473, y = -2457.7 },
      taxiNodes = { [1415] = { time = 2000, source = "login", nodes = { { nodeID = 10, known = true }, { nodeID = 11, known = false } } },
        [1463] = { time = 1900, source = "taximap", nodes = { { nodeID = 11, known = true } } } },
      flights = { ["Tarren Mill > Undercity"] = { seconds = 139.4, samples = 2 } },
      floorTrack = { time = 2100, x = -5470.9, y = -2459.1, z = 89.5, level = 1 }, hiddenQuestAreas = {}, shopList = {} },
    ["%(R)s-Delta"] = { faction = "Horde", bind = { name = "Orgrimmar" }, taxiNodes = {}, flights = {} },
  },
}
""".replace("%(R)s", REALM).replace("%(O)s", OTHER)


@pytest.fixture(scope="module")
def game():
    from azerothgps.gameharness import start

    lua, ns = start()
    lua.execute("AGPS_RN0, AGPS_UN0 = GetRealmName, UnitName")
    return lua, ns


@pytest.fixture
def db(game):
    """The fixture's records, options and profiles in the saved table, the realm name empty; put back after."""
    lua, ns = game
    real = ns.db
    keep = {k: real[k] for k in ("chars", "settings", "profiles", "lastRealm", "fallbackRealm", "realmKeyMoves",
                                 "_realmKeyBackup", "lastChar")}
    fx = lua.execute(FIXTURE)
    for k in ("chars", "settings", "profiles"):
        real[k] = fx[k]
    for k in ("lastRealm", "fallbackRealm", "realmKeyMoves", "_realmKeyBackup"):
        real[k] = None
    lua.execute("GetRealmName = function() return '' end")
    ns.ResetStandInChecks()
    try:
        yield real
    finally:
        lua.execute("GetRealmName, UnitName = AGPS_RN0, AGPS_UN0")
        for k, v in keep.items():
            real[k] = v
        ns.ResetStandInChecks()


def as_char(lua, first, surname=""):
    lua.execute(f"UnitName = function() return {first!r}, {surname!r} end")


def dump(lua, v):
    return lua.execute(DUMP)(v)


def options(lua, db):
    return dump(lua, db.settings), dump(lua, db.profiles)


def records(lua, db, keys):
    return {k: dump(lua, db.chars[k]) for k in keys}


def subset(lua):
    """subset(a, b): every value in a is in b, the same (b may have more)."""
    return lua.execute("""
      local function sub(a, b)
        if type(a) ~= "table" then return a == b end
        if type(b) ~= "table" then return false end
        for k, v in pairs(a) do if not sub(v, b[k]) then return false end end
        return true
      end
      return sub
    """)


def test_a_question_mark_record_moves_to_the_realm_most_records_use_with_no_field_lost(game, db):
    lua, ns = game
    before_opts = options(lua, db)
    stray_before = dump(lua, db.chars["?-Charlie Three"])
    others = [f"{REALM}-Alpha One", f"{REALM}-Bravo Two", f"{OTHER}-Echo Five", f"{REALM}-Delta"]
    others_before = records(lua, db, others)
    as_char(lua, "Charlie", "Three")
    assert ns.CharKey() == f"{REALM}-Charlie Three" and db.fallbackRealm == REALM
    own = ns.CharDB()
    assert subset(lua)(db.chars["?-Charlie Three"], own)  # (every field it had)
    assert own.taxiNodes[1415].nodes[1].known and own.taxiNodes[1463].nodes[1].known
    # (the stand-in record stays as it was; a backup of it; the other characters and every option untouched)
    assert dump(lua, db.chars["?-Charlie Three"]) == stray_before
    assert dump(lua, db._realmKeyBackup[f"{REALM}-Charlie Three"].records["?-Charlie Three"]) == stray_before
    assert records(lua, db, others) == others_before
    assert options(lua, db) == before_opts
    # (the next session: the same key, from its own record now)
    db.fallbackRealm = None
    ns.ResetStandInChecks()
    assert ns.CharKey() == f"{REALM}-Charlie Three"


def test_run_twice_nothing_changes_and_the_options_never_do(game, db):
    lua, ns = game
    before_opts = options(lua, db)
    as_char(lua, "Charlie", "Three")
    ns.CharDB()
    once = dump(lua, db.chars)
    ns.ResetStandInChecks()
    ns.CharDB()
    ns.TakeStandInRecords(db, ns.CharKey())
    assert dump(lua, db.chars) == once
    assert options(lua, db) == before_opts


def test_with_both_records_the_newer_values_win_the_profile_stays_and_every_flight_path_stays_known(game, db):
    lua, ns = game
    before_opts = options(lua, db)
    key = f"{REALM}-Alpha One"
    # (a stand-in record from a later session: newer flight map reads, another bind, a new stop list, no profile)
    db.chars["?-Alpha One"] = lua.eval("""{ faction = "Horde", bind = { name = "Brill", cont = 0 },
      taxiNodes = { [1415] = { time = 3000, source = "login", nodes = { { nodeID = 11, known = false },
        { nodeID = 13, known = false }, { nodeID = 17, known = true } } } },
      stops = { { cont = 0, x = -383.3, y = 16.7, name = "Hillsbrad Fields" } }, shopLists = {} }""")
    own_before = dump(lua, db.chars[key])
    as_char(lua, "Alpha", "One")
    own = ns.CharDB()
    assert own.bind.name == "Brill"  # (the record used last)
    assert own.profile == "Main"  # (the own record's choice of options, never taken from the stand-in)
    assert own.loop is True and own.moveSpeeds[5118] == 9.52 and own.flights["Undercity > Tarren Mill"].samples == 3
    assert len(own.stops) == 1 and own.stops[1].name == "Hillsbrad Fields"  # (a list taken whole, never mixed)
    known = {int(n.nodeID): bool(n.known) for n in own.taxiNodes[1415].nodes.values()}
    assert known == {11: True, 13: True, 17: True}
    assert dump(lua, db._realmKeyBackup[key].records[key]) == own_before  # (the own record as it was, kept)
    assert options(lua, db) == before_opts
    assert ns.ProfileName() == "Main"


def test_with_both_records_an_older_stand_in_only_fills_in(game, db):
    lua, ns = game
    key = f"{REALM}-Bravo Two"
    db.chars["?-Bravo Two"] = lua.eval("""{ faction = "Horde", profile = "Main", bind = { name = "Kargath" },
      floorTrack = { time = 100 }, guidePick = "RestedXP" }""")
    as_char(lua, "Bravo", "Two")
    own = ns.CharDB()
    assert own.bind.name == "The Sepulcher" and own.profile == "Healer" and own.floorTrack.time == 1500
    assert own.guidePick == "RestedXP"


def test_an_empty_realm_at_load_then_named_ends_on_one_key_with_everything(game, db):
    lua, ns = game
    for k in list(db.chars.keys()):
        db.chars[k] = None  # (a new install: no records yet)
    as_char(lua, "Foxtrot", "Six")
    assert ns.CharKey() == f"{ns.FALLBACK_REALM}-Foxtrot Six"
    early = ns.CharDB()
    early.faction = "Horde"
    early.flights = lua.eval("{ ['A > B'] = { seconds = 60, samples = 1 } }")
    early.taxiNodes = lua.eval("{ [1415] = { time = 50, nodes = { { nodeID = 11, known = true } } } }")
    lua.execute("GetRealmName = function() return 'Realm Named' end")
    key = ns.CharKey()
    assert key == "Realm Named-Foxtrot Six"
    rec = ns.CharDB()
    assert rec.flights["A > B"].seconds == 60 and rec.taxiNodes[1415].nodes[1].known and rec.faction == "Horde"
    assert lua.eval("function(ns, rec) return ns.CharDB() == rec end")(ns, rec) and ns.CharKey() == key  # (one key)
    assert db.chars[f"{ns.FALLBACK_REALM}-Foxtrot Six"] is not None  # (never deleted)


def test_surnames_the_whole_name_is_matched(game, db):
    lua, ns = game
    db.chars["?-Golf"] = lua.eval("{ faction = 'Alliance', bind = { name = 'Darnassus' } }")
    db.chars["?-Golf Seven"] = lua.eval("{ faction = 'Horde', bind = { name = 'Orgrimmar' } }")
    as_char(lua, "Golf", "Seven")
    assert ns.CharKey() == f"{REALM}-Golf Seven"
    rec = ns.CharDB()
    assert rec.bind.name == "Orgrimmar" and rec.faction == "Horde"  # (not the first name's record)
    assert db.chars[f"{REALM}-Golf"] is None
    # (and a surname record never taken for a first name alone: "Delta" stays its own)
    db.chars["?-Delta Eight"] = lua.eval("{ bind = { name = 'Gadgetzan' } }")
    as_char(lua, "Delta")
    assert ns.CharDB().bind.name == "Orgrimmar"


def test_an_error_leaves_both_records_untouched(game, db):
    lua, ns = game
    db.chars[f"{REALM}-Charlie Three"] = lua.eval("{ faction = 'Horde', bind = { name = 'Undercity' } }")
    before = records(lua, db, [f"{REALM}-Charlie Three", "?-Charlie Three"])
    before_opts = options(lua, db)
    lua.execute("AGPS_CT = CopyTable; CopyTable = function() error('boom') end")
    try:
        as_char(lua, "Charlie", "Three")
        assert ns.TakeStandInRecord(db, f"{REALM}-Charlie Three", "?-Charlie Three") is False
    finally:
        lua.execute("CopyTable = AGPS_CT")
    assert records(lua, db, [f"{REALM}-Charlie Three", "?-Charlie Three"]) == before
    assert options(lua, db) == before_opts
    assert db.realmKeyMoves is None or db.realmKeyMoves["?-Charlie Three>" + REALM + "-Charlie Three"] is None
    assert any("realm key" in str(e.what) for e in db.errors.values())
