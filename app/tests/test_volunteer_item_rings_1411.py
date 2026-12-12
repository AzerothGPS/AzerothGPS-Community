"""More rings for the volunteers' NPC spots from range-check items asked by id, not carried (1.4.11; VolunteersRange.lua
with HeightBand's HB.KnownItems / HB.ItemInRange). Kooki3z's /agps rangeprobe on WoW Forever (2026-12-11): items not
carried answer once the client has loaded them (bandages 15 yd, Mistletoe 20, scrolls 30, Zorbin's Ultra-Shrinker 35).
Only once the client has proven it (HB.UnownedWorks), only items whose range it knows, never in combat; their ranges
count to the edges like a spell's (RANGE_REACH); one test a distance."""

import math

import pytest

from test_volunteers_places_146 import _at, _on, _unit, game  # noqa: F401 (the fixture)
from test_volunteers_spots_146 import NPC, RINGS

pytest.importorskip("lupa.lua51")

# (the client's item data: use ranges; items asked for by id answer from the 3D... here 2D distance, to the edges)
ITEMS = """
  AGPS_ITEMR = { [1251] = 15, [14529] = 15, [21519] = 20, [1180] = 30, [954] = 30, [3012] = 30, [18904] = 35 }
  AGPS_ITEM_CALLS, AGPS_ITEM_COMBAT = 0, 0
  local function dist()
    return math.sqrt((AGPS_POS[1] - AGPS_NPC[1]) ^ 2 + (AGPS_POS[2] - AGPS_NPC[2]) ^ 2)
  end
  C_Item = {
    GetItemSpell = function(id) if AGPS_ITEMR[id] then return 'Use', 900000 + id end end,
    IsItemInRange = function(id, u)
      AGPS_ITEM_CALLS = AGPS_ITEM_CALLS + 1
      if AGPS_COMBAT or AGPS_NS.inCombat then AGPS_ITEM_COMBAT = AGPS_ITEM_COMBAT + 1 end
      if not (AGPS_UNITS[u] and AGPS_ITEMR[id]) then return nil end
      return dist() <= AGPS_ITEMR[id] + AGPS_REACH
    end,
    RequestLoadItemDataByID = function() end,
  }
  C_Spell = { GetSpellInfo = function(id)
    local r = id > 900000 and AGPS_ITEMR[id - 900000]
    if r then return { name = 'Use', minRange = 0, maxRange = r } end
  end }
"""
LOW_LEVEL = """
  AGPS_SPELLS = { [101] = { "Strike", 0, 5 } }
  GetSpellTabInfo = function() return "General", nil, 0, 1 end
"""
WALK = [(2230.0, 290.0), (2275.0, 293.0), (2278.0, 325.0)]


def _setup(lua, ns, low=False, works=True):
    V, HB = ns.Volunteers, ns.HeightBand
    _on(ns)
    lua.globals().AGPS_NS = ns
    lua.execute(RINGS.format(x=NPC[0], y=NPC[1]))
    if low:
        lua.execute(LOW_LEVEL)
    lua.execute(ITEMS)
    HB.ResetUnowned()
    HB.ResetLadders()
    HB.UnownedWorks = True if works else None
    V.RangeReset()
    for k in list(V.rangeLastSolved.keys()):
        V.rangeLastSolved[k] = None


def _walk_solve(lua, ns, npc=31839, path=WALK, step=1.75):
    """The player walks `path` with NPC `npc` targeted (checked every RANGE_EVERY): the solve's x, y, precision."""
    V = ns.Volunteers
    _unit(lua, "target", npc, "Kirin Tor Guard")
    (x, y), t = path[0], float(lua.eval("AGPS_T or 1000")) + 100
    _at(lua, x, y, 0, t)
    assert V.Note("target")
    for (ax, ay), (bx, by) in zip(path, path[1:]):
        n = max(1, int(math.hypot(bx - ax, by - ay) / step))
        for i in range(1, n + 1):
            t += 0.25
            _at(lua, ax + (bx - ax) * i / n, ay + (by - ay) * i / n, 0, t)
            V.RangeSample()
    lua.execute("AGPS_UNITS.target = nil")
    return V.RangeSample()


def _ladder(V):
    return [round(e.d, 1) for e in V.RangeLadder().values()]


def _off_items(lua, ns, low):
    _setup(lua, ns, low=low, works=False)
    return _walk_solve(lua, ns)


def _with_items(lua, ns, low):
    _setup(lua, ns, low=low, works=True)
    return _walk_solve(lua, ns, npc=31840)


@pytest.mark.parametrize("low", [False, True], ids=["spellbook", "low_level"])
def test_item_rings_make_the_walk_by_spot_more_precise(game, low):
    """Spells only (Strike 5, Frostbolt 20, Fireball 30; low level: Strike only) vs spells and items, the same walk."""
    lua, ns = game
    V = ns.Volunteers
    bx, by, bprec = _off_items(lua, ns, low)
    before = _ladder(V)
    lua.execute("AGPS_DLOG = {} local D = AGPS_NS.Debug D.on = true D.log = AGPS_DLOG")
    ax, ay, aprec = _with_items(lua, ns, low)
    after = _ladder(V)
    lua.execute("AGPS_NS.Debug.on = false")
    spots = [e for e in lua.eval("AGPS_DLOG").values() if str(e.what) == "volunteer spot"]
    assert spots and spots[-1].fields.prec == aprec and spots[-1].fields.itemRings >= 2  # (the debug log says it)
    berr, aerr = math.hypot(bx - NPC[0], by - NPC[1]), math.hypot(ax - NPC[0], ay - NPC[1])
    print(f"\n{'low level' if low else 'spellbook'}: rings {before} -> {after}; "
          f"precision {bprec} -> {aprec} yd, miss {berr:.1f} -> {aerr:.1f} yd")
    assert set(before) < set(after)
    assert aprec < bprec, (bprec, aprec)
    assert aerr <= aprec and aerr <= 3, (ax, ay, aprec)


def test_an_item_not_loaded_yet_adds_no_ring_and_the_flag_off_adds_none(game):
    lua, ns = game
    V, HB = ns.Volunteers, ns.HeightBand
    _setup(lua, ns, low=True, works=False)
    assert _ladder(V) == [6.5, 9.9, 11.1, 28]  # (not proven: no item rings, no item asked)
    _unit(lua, "target", 31839, "Kirin Tor Guard")
    _at(lua, 2254, 293, 0, 1000)
    for e in V.RangeLadder().values():
        e.test("target")
    assert lua.eval("AGPS_ITEM_CALLS") == 0
    # (proven; Zorbin's Ultra-Shrinker not loaded yet: no 36.5 ring, and never an "outside")
    lua.execute("AGPS_ITEMR[18904] = nil")
    HB.UnownedWorks = True
    HB.ResetLadders()
    assert _ladder(V) == [6.5, 9.9, 11.1, 16.5, 21.5, 28, 31.5]
    # (loaded later: its ring comes, the ladder made again on its own)
    lua.execute("AGPS_ITEMR[18904] = 35")
    lua.execute("AGPS_T = AGPS_T + 3")
    assert _ladder(V) == [6.5, 9.9, 11.1, 16.5, 21.5, 28, 31.5, 36.5]


def test_a_distance_the_spells_have_is_one_ring_the_items_its_fallback(game):
    lua, ns = game
    V = ns.Volunteers
    _setup(lua, ns, low=False, works=True)
    lad = _ladder(V)
    assert lad == sorted(set(lad))  # (no distance twice)
    assert lad == [6.5, 9.9, 11.1, 16.5, 21.5, 28, 31.5, 36.5]
    e = next(x for x in V.RangeLadder().values() if round(x.d, 1) == 21.5)
    assert str(e["spells"][1]["name"]) == "Frostbolt" and e["items"][1] == 21519
    _unit(lua, "target", 31839, "Kirin Tor Guard")
    _at(lua, NPC[0] + 18, NPC[1], 0, 1000)
    n = lua.eval("AGPS_ITEM_CALLS")
    assert e.test("target") is True and lua.eval("AGPS_ITEM_CALLS") == n  # (the spell answers: no item asked)
    lua.execute("IsSpellInRange = function() return nil end")  # (the spell can't be asked about it)
    assert e.test("target") is True and lua.eval("AGPS_ITEM_CALLS") == n + 1
    lua.execute(f"AGPS_POS = {{ {NPC[0] + 25}, {NPC[1]}, 0 }}")
    assert e.test("target") is False


def test_nothing_is_asked_in_combat(game):
    lua, ns = game
    V = ns.Volunteers
    _setup(lua, ns, low=True, works=True)
    _unit(lua, "target", 31839, "Kirin Tor Guard")
    _at(lua, 2254, 293, 0, 1000)
    assert V.Note("target") and V.RangeWatching() is not None
    # (PLAYER_REGEN_DISABLED: ns.inCombat, before the lockdown)
    ns.inCombat = True
    n = lua.eval("AGPS_ITEM_CALLS")
    V.RangeSample()
    assert V.RangeWatching() is None and not V.RangeWatch("target", "x", 1)
    assert ns.HeightBand.ItemInRange(1251, "target") is None
    assert lua.eval("AGPS_ITEM_CALLS") == n and lua.eval("AGPS_ITEM_COMBAT") == 0
    ns.inCombat = False
    lua.execute("AGPS_COMBAT = true")
    assert not V.RangeWatch("target", "x", 1)
    assert lua.eval("AGPS_ITEM_COMBAT") == 0
    lua.execute("AGPS_COMBAT = false")


def test_the_ladder_costs_no_item_data_lookups_a_tick(game):
    lua, ns = game
    V = ns.Volunteers
    _setup(lua, ns, low=True, works=True)
    lua.execute("for _, id in ipairs({ 2581, 3530, 6450, 8544 }) do AGPS_ITEMR[id] = 15 end")  # (every item loaded)
    lua.execute("""AGPS_SPELL_LOOKUPS = 0
      local f = C_Item.GetItemSpell
      C_Item.GetItemSpell = function(id) AGPS_SPELL_LOOKUPS = AGPS_SPELL_LOOKUPS + 1 return f(id) end""")
    V.RangeLadder()
    n = lua.eval("AGPS_SPELL_LOOKUPS")
    for _ in range(40):  # (ten seconds of ticks)
        lua.execute("AGPS_T = AGPS_T + 0.25")
        V.RangeLadder()
    assert lua.eval("AGPS_SPELL_LOOKUPS") == n  # (all loaded: looked at again only every ITEMS_SECONDS)
