"""The data volunteers' NPC spots (1.4.6, Kooki3z's live collection 2026-12-02; Volunteers.lua's V.Here / V.Sight,
VolunteersRange.lua). An NPC's title is its tooltip's subtitle line only, never the level line ("Level ?? (Elite)" was
saved as an Arcane Sentry's). Every sighting keeps where it was: UnitPosition's instance, the game's map id (Dalaran is
its own map on WoW Forever, its spots near 0,0 with instance 0), the zone and subzone, the height AzerothGPS believes
the player is at with its source (never UnitPosition's 0) and indoors or out. Its precision from the tightest range
check (a window open: ~5 yd), and better from the rings walked past: the character's spells' ranges and the interact
checks, the NPC's spot their best fit (a walk-by finds it within 3 yd). The import keys places by NPC, instance and map."""

import json
import math

import pytest

from azerothgps import volunteers as VO
from test_volunteers_places_146 import _at, _on, _rows, _unit, game  # noqa: F401 (the fixture)

pytest.importorskip("lupa.lua51")

NPC = (2260.0, 305.0)  # (the NPC's true spot, by Brill)


def _lines(lua, *texts):
    return lua.table_from({i + 1: lua.table_from({"leftText": t}) for i, t in enumerate(texts)})


# The title ---------------------------------------------------------------------------------------------------------------

def test_the_title_is_the_subtitle_line_only_never_the_level_line(game):
    lua, ns = game
    V = ns.Volunteers
    T = V.TitleFromLines
    assert T(_lines(lua, "Arcane Sentry", "Level ?? (Elite)")) is None  # (Kooki3z's live data: saved as its title)
    assert T(_lines(lua, "Arcane Sentry", "Level ?? (Elite)", "Dalaran")) is None
    assert T(_lines(lua, "Kirin Tor Guard", "Level 60 Humanoid")) is None
    assert T(_lines(lua, "Thuros", "Level 12 Humanoid (Rare)")) is None
    assert str(T(_lines(lua, "Kirin Tor Guard", "<Kirin Tor>", "Level 60 Humanoid"))) == "<Kirin Tor>"
    assert str(T(_lines(lua, "Bob", "<Weapon Merchant>"))) == "<Weapon Merchant>"
    assert str(T(_lines(lua, "Archmage", "Archmage of the Violet Eye", "Level 63 Humanoid (Elite)"))) \
        == "Archmage of the Violet Eye"
    assert T(_lines(lua, "Archmage", "Horde")) is None  # (no level line under it: not known to be a title)
    assert T(_lines(lua, "Lonely")) is None
    assert V.IsLevelLine("(Rare)") and V.IsLevelLine("|cffff0000Level ??|r Elite")


def test_the_level_line_in_the_clients_language(game):
    lua, ns = game
    V = ns.Volunteers
    lua.execute('TOOLTIP_UNIT_LEVEL = "Stufe %s" ELITE = "Elite" UNIT_LEVEL_TEMPLATE = "%d级"')
    assert V.IsLevelLine("Stufe ?? (Elite)") and V.IsLevelLine("Stufe 60 Humanoide")
    assert V.IsLevelLine("60级 人型生物")
    assert not V.IsLevelLine("<Waffenhändler>")


def test_the_arcane_sentry_gets_no_title_and_its_zone_subzone_and_map(game):
    lua, ns = game
    V = ns.Volunteers
    _on(ns)
    lua.execute("""
      C_TooltipInfo = { GetUnit = function() return { lines = { { leftText = "Arcane Sentry" },
        { leftText = "Level ?? (Elite)" } } } end }
      GetZoneText = function() return "Dalaran" end
      GetRealZoneText = GetZoneText
      GetSubZoneText = function() return "" end
      GetMinimapZoneText = function() return "Krasus' Landing" end
      AGPS_MAP = 125
    """)
    # (Data/Mobs.lua ships an Arcane Sentry camp at (-56, 33) since 1.4.8's data volunteers, #1124: a sighting that
    # near it is the shipped one roaming (V.Roaming) and keeps no row, so this one is well away from it)
    _at(lua, -10, 270, 0)
    _unit(lua, "target", 275164, "Arcane Sentry", cls="elite")
    assert V.Note("target")
    n = V.Store().npcs[275164]
    assert n.title is None
    assert str(n.zone) == "Dalaran" and str(n.subzone) == "Krasus' Landing" and n.map == 125
    r, = _rows(lua, ns, "records")
    assert str(r.t) == "n" and r.cont == 0 and r.map == 125 and str(r.zone) == "Dalaran"
    assert str(r.sub) == "Krasus' Landing"
    lua.execute('GetSubZoneText = function() return "The Violet Citadel" end')
    zone, sub, mapid = V.ZoneNow()
    assert (str(zone), str(sub), mapid) == ("Dalaran", "The Violet Citadel", 125)


# The height and precision ------------------------------------------------------------------------------------------------

def test_the_height_is_azerothgps_own_with_its_source_never_unitpositions(game):
    lua, ns = game
    V = ns.Volunteers
    _on(ns)
    lua.execute("AGPS_POS = { 2254, 293, 0, 55 }")  # (a height from UnitPosition: never used)
    lua.execute("IsIndoors = function() return true end")
    w = V.Here()
    assert w.z is None and w.zsrc is None and str(w.io) == "in"  # (no floor known there: none)
    lua.execute("AGPS_NS.Nav.FollowedZ = function(level) if level == 0 then return 61.5 end end")
    w = V.Here()
    assert w.z == pytest.approx(61.5) and str(w.zsrc) == "floor"
    lua.execute("""AGPS_NS.Nav.FollowedZ = function() return nil end
      IsIndoors = function() return false end
      AGPS_NS.Router.GroundZ = function(cont, x, y) return 42.25 end""")
    w = V.Here()
    assert w.z == pytest.approx(42.25) and str(w.zsrc) == "ground" and str(w.io) == "out"
    _unit(lua, "target", 31839, "Kirin Tor Guard")
    assert V.Note("target")
    r, = _rows(lua, ns, "records")
    assert r.z == pytest.approx(42.25) and str(r.zsrc) == "ground" and str(r.io) == "out"


def test_the_precision_is_the_tightest_range_check(game):
    lua, ns = game
    V = ns.Volunteers
    lua.execute("""AGPS_D = 50
      CheckInteractDistance = function(u, i) return AGPS_D <= ({ 28, 11.1, 9.9, 28 })[i] end
      IsSpellInRange = nil GetNumSpellTabs = nil""")
    V.RangeReset()
    _unit(lua, "target", 31839, "Kirin Tor Guard")
    assert V.Precision("target", True) == 5  # (a window open with it: the game's talk range)
    for d, prec in ((50, 40), (20, 28), (10.5, 11), (5, 10)):
        lua.execute(f"AGPS_D = {d}")
        assert V.Precision("target") == prec, d


# The rings walked past ---------------------------------------------------------------------------------------------------

RINGS = """
  AGPS_NPC = {{ {x}, {y} }}
  AGPS_REACH = 1.2
  local function dist()
    return math.sqrt((AGPS_POS[1] - AGPS_NPC[1]) ^ 2 + (AGPS_POS[2] - AGPS_NPC[2]) ^ 2)
  end
  local INTERACT = {{ [1] = 28, [2] = 11.1, [3] = 9.9, [4] = 28 }}
  CheckInteractDistance = function(u, i) if AGPS_UNITS[u] then return dist() <= INTERACT[i] end end
  -- (a classic spellbook: one tab, a 5 yd attack, a 20 and a 30 yd spell, one with a minimum, one passive)
  AGPS_SPELLS = {{ [101] = {{ "Strike", 0, 5 }}, [102] = {{ "Frostbolt", 0, 20 }}, [103] = {{ "Fireball", 0, 30 }},
    [104] = {{ "Auto Shot", 8, 35 }}, [105] = {{ "Toughness", 0, 0 }} }}
  GetNumSpellTabs = function() return 1 end
  GetSpellTabInfo = function() return "General", nil, 0, 5 end
  GetSpellBookItemInfo = function(slot) return "SPELL", 100 + slot end
  IsPassiveSpell = function(id) return id == 105 end
  GetSpellInfo = function(id)
    local s = AGPS_SPELLS[id]
    if s then return s[1], nil, nil, 0, s[2], s[3], id end
  end
  IsSpellInRange = function(name, u)
    if not AGPS_UNITS[u] then return nil end
    for _, s in pairs(AGPS_SPELLS) do
      if s[1] == name then return dist() <= s[3] + AGPS_REACH and 1 or 0 end
    end
  end
  AGPS_SPEED = 0
  GetUnitSpeed = function() return AGPS_SPEED, 7, 7, 4.7 end
"""


def _walk(lua, ns, path, step=1.75):
    """The player walks `path` (corners), checked every RANGE_EVERY (7 yd/s), the NPC targeted throughout."""
    V = ns.Volunteers
    _unit(lua, "target", 31839, "Kirin Tor Guard")
    (x, y), t = path[0], 1000.0
    _at(lua, x, y, 0, t)
    assert V.Note("target")
    for (ax, ay), (bx, by) in zip(path, path[1:]):
        n = max(1, int(math.hypot(bx - ax, by - ay) / step))
        for i in range(1, n + 1):
            t += 0.25
            _at(lua, ax + (bx - ax) * i / n, ay + (by - ay) * i / n, 0, t)
            V.RangeSample()
    lua.execute("AGPS_UNITS.target = nil")  # (the target cleared: the look over)
    return V.RangeSample()


def _solved(lua, ns):
    recs = [r for r in _rows(lua, ns, "records") if r.rings]
    return recs[0] if recs else None


def test_a_walk_by_finds_the_npcs_spot_within_3_yd(game):
    lua, ns = game
    V = ns.Volunteers
    _on(ns)
    lua.execute(RINGS.format(x=NPC[0], y=NPC[1]))
    V.RangeReset()
    ladder = [round(e.d, 1) for e in V.RangeLadder().values()]
    assert ladder == [6.5, 9.9, 11.1, 21.5, 28, 31.5]  # (no Auto Shot: a minimum range; no passive)
    # (walked up the road past it, then turned off toward the inn)
    _walk(lua, ns, [(2230.0, 290.0), (2275.0, 293.0), (2278.0, 325.0)])
    r = _solved(lua, ns)
    assert r is not None
    err = math.hypot(r.x - NPC[0], r.y - NPC[1])
    # (its precision honest: the spread of the spots fitting the rings as well, never less than the miss)
    assert err <= 3 and err <= r.prec <= 10 and r.cont == 0, (r.x, r.y, r.prec, err)
    assert V.RangeWatching() is None
    # (the plain sighting at the player's spot stays, less precise: the import takes the most precise)
    assert min(x.prec for x in _rows(lua, ns, "records")) == r.prec


def test_a_moving_npc_or_rings_that_disagree_give_nothing(game):
    lua, ns = game
    V = ns.Volunteers
    _on(ns)
    lua.execute(RINGS.format(x=NPC[0], y=NPC[1]))
    V.RangeReset()
    lua.execute("AGPS_SPEED = 2.5")  # (it walks)
    _walk(lua, ns, [(2230.0, 290.0), (2275.0, 293.0), (2278.0, 325.0)])
    assert _solved(lua, ns) is None
    lua.execute("AGPS_SPEED = 0")
    # (inside rings that can't meet)
    obs = lua.table_from({1: lua.table_from({"x": 0, "y": 0, "r": 5, "inside": True}),
                          2: lua.table_from({"x": 30, "y": 0, "r": 5, "inside": True})})
    assert V.RangeSolve(obs) is None


def test_no_spells_or_no_answers_just_a_shorter_ladder(game):
    lua, ns = game
    V = ns.Volunteers
    _on(ns)
    lua.execute("GetNumSpellTabs = nil IsSpellInRange = nil C_Spell = nil C_SpellBook = nil")
    V.RangeReset()
    assert [round(e.d, 1) for e in V.RangeLadder().values()] == [9.9, 11.1, 28]
    lua.execute("CheckInteractDistance = function() error('not here') end")
    _unit(lua, "target", 31839, "Kirin Tor Guard")
    assert V.Note("target")
    assert V.RangeSample() is True and V.RangeInside("target") is None
    lua.execute("AGPS_UNITS.target = nil")
    assert V.RangeSample() is None and V.RangeWatching() is None


def test_never_in_combat(game):
    lua, ns = game
    V = ns.Volunteers
    _on(ns)
    lua.execute(RINGS.format(x=NPC[0], y=NPC[1]))
    _unit(lua, "target", 31839, "Kirin Tor Guard")
    _at(lua, 2254, 293, 0, 1000)
    assert V.Note("target") and V.RangeWatching() is not None
    lua.execute("AGPS_COMBAT = true")
    V.RangeSample()
    assert V.RangeWatching() is None
    assert not V.RangeWatch("target", "x", 1)


# The import --------------------------------------------------------------------------------------------------------------

def test_the_import_keys_places_by_npc_instance_and_map(game, tmp_path):
    lua, ns = game
    V = ns.Volunteers

    def pack(recs):
        return "AGPSC2\n" + str(V.Pack(lua.table_from({i + 1: lua.table_from(r) for i, r in enumerate(recs)})))

    # (an id no data ships: the daily volunteer data shipped the real Arcane Sentry, 275164, in #1234, and a shipped
    # NPC's sightings near its spawns are left out as roaming; this test is about the keys, not that NPC)
    base = {"t": "n", "id": 9990001, "cont": 0, "prec": 5, "first": 1, "last": 2, "n": 1, "name": "Arcane Sentry",
            "react": 2, "level": 62}
    dal = dict(base, x=-10.0, y=70.0, z=640.5, zsrc="floor", io="in", map=125, zone="Dalaran", sub="Krasus Landing")
    ek = dict(base, x=-12.0, y=68.0, map=1424, zone="Hillsbrad Foothills")  # (Eastern Kingdoms' own 0,0)
    files = []
    for i in range(3):
        f = tmp_path / f"s{i}.json"
        f.write_text(json.dumps({"meta": {"install": f"i{i}"}, "data": pack([dal, ek])}), encoding="utf-8")
        files.append(str(f))
    rep = VO.run(files, log=lambda *a: None)
    got = {(p["map"]): p for p in rep["accepted"]}
    assert set(got) == {125, 1424}  # (never one place)
    d = got[125]
    assert d["cont"] == 0 and d["z"] == pytest.approx(640.5) and d["zsrc"] == "floor" and d["io"] == "in"
    assert d["zone"] == "Dalaran" and d["sub"] == "Krasus Landing" and d["prec"] == 5 and d["reporters"] == 3
    assert got[1424]["z"] is None and got[1424]["zsrc"] is None
    # (a typed sighting checked field by field: a bad height source is refused)
    assert VO.unpack_typed("!n,1,0,1,1,,Floor!,,5,,,,1,1,1,Bob,,") is None
