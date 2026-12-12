"""The height band from range checks (item 104, 1.4.1; HeightBand.lua): the game checks ranges in 3D, so an NPC standing
still at its one spawn nearby (Data/Npcs.lua, ns.NpcsStill) bounds the player's height. Extra evidence for the floor
followed (Nav.TrackCityZ, Nav.TrackGridZ, CityGrid.TrackFloor): floors out of the band are dropped, never the only source,
and with no NPC in reach nothing changes.

The range checks here are a small make-believe world (`_RangeWorld`): the player's true height, the NPCs the unit tokens
name, and the client's answers from the 3D distance to them."""

import math

import pytest

from test_map_redraw import game  # noqa: F401

# (shipped NPCs: level, x, y, z; all standing still, ns.NpcsStill)
GRIZZLE = (10001, 1331.9, 334.7, -63.6)  # Undercity, Grizzle Halfmane (347): the roads there at -65 and -35 overhead
RENEE = (0, 2269.5, 244.9, 34.3)  # Brill's inn, Innkeeper Renee (5688)
MARION = (0, 2271.0, 243.0, 41.2)  # upstairs, Marion Call (2130)
MARAUDON = (1, -1244.0, 2896.0)  # Maraudon's outer cave: passages over passages under the hill (74, 88, 128)

_SETUP = """
AGPS_RW = { units = {}, spellR = {}, interact = { [2] = 10.3, [3] = 10.3, [4] = 28 }, calls = 0, p = { 0, 0, 0 } }
AGPS_RW_SAVED = { C_Spell = rawget(_G, 'C_Spell'), UnitExists = rawget(_G, 'UnitExists'),
  IsPlayerSpell = rawget(_G, 'IsPlayerSpell'), CheckInteractDistance = rawget(_G, 'CheckInteractDistance'),
  AGPS_GUIDS = rawget(_G, 'AGPS_GUIDS'), InCombatLockdown = InCombatLockdown, C_Item = rawget(_G, 'C_Item'),
  C_Container = rawget(_G, 'C_Container') }
-- (items: itemR[id] = its use's range in the client's data; bag = the ids in the bags; unownedNil: the client says nil
-- for an item not in them; itemCalls, combatCalls: item checks asked, and asked in combat)
AGPS_RW.itemR, AGPS_RW.bag, AGPS_RW.unownedNil, AGPS_RW.itemCalls, AGPS_RW.combatCalls = {}, {}, false, 0, 0
local function D(n)
  local p = AGPS_RW.p
  return math.sqrt((n.x - p[1]) ^ 2 + (n.y - p[2]) ^ 2 + (n.z - p[3]) ^ 2)
end
UnitExists = function(u) return AGPS_RW.units[u] ~= nil end
IsPlayerSpell = function(id) return AGPS_RW.spellR[id] ~= nil end
C_Spell = {
  GetSpellInfo = function(id) local r = AGPS_RW.spellR[id] return r and { name = 'Spell', maxRange = r, minRange = 0 } end,
  IsSpellInRange = function(id, u)
    AGPS_RW.calls = AGPS_RW.calls + 1
    local n, r = AGPS_RW.units[u], AGPS_RW.spellR[id]
    if not (n and r) then return nil end
    return D(n) <= r
  end,
}
CheckInteractDistance = function(u, i)
  AGPS_RW.calls = AGPS_RW.calls + 1
  local n, r = AGPS_RW.units[u], AGPS_RW.interact[i]
  if not (n and r) then return false end
  return D(n) <= r
end
local function Owned(id)
  for _, b in ipairs(AGPS_RW.bag) do if b == id then return true end end
  return false
end
C_Item = {
  GetItemSpell = function(id) if AGPS_RW.itemR[id] then return 'Use', 900000 + id end end,
  GetItemCount = function(id) return Owned(id) and 1 or 0 end,
  IsItemInRange = function(id, u)
    AGPS_RW.calls, AGPS_RW.itemCalls = AGPS_RW.calls + 1, AGPS_RW.itemCalls + 1
    if AGPS_NS.inCombat or InCombatLockdown() then AGPS_RW.combatCalls = AGPS_RW.combatCalls + 1 end
    local n, r = AGPS_RW.units[u], AGPS_RW.itemR[id]
    if not (n and r) or (AGPS_RW.unownedNil and not Owned(id)) then return nil end
    return D(n) <= r
  end,
}
C_Container = setmetatable({
  GetContainerNumSlots = function(bag) return bag == 0 and #AGPS_RW.bag or 0 end,
  GetContainerItemID = function(bag, slot) return bag == 0 and AGPS_RW.bag[slot] or nil end,
}, { __index = AGPS_RW_SAVED.C_Container or {} })
AGPS_GUIDS = {}
"""
_TEARDOWN = """
C_Spell, UnitExists, IsPlayerSpell = AGPS_RW_SAVED.C_Spell, AGPS_RW_SAVED.UnitExists, AGPS_RW_SAVED.IsPlayerSpell
CheckInteractDistance, AGPS_GUIDS = AGPS_RW_SAVED.CheckInteractDistance, AGPS_RW_SAVED.AGPS_GUIDS
InCombatLockdown = AGPS_RW_SAVED.InCombatLockdown
C_Item, C_Container = AGPS_RW_SAVED.C_Item, AGPS_RW_SAVED.C_Container
AGPS_NS.inCombat = false
"""


class _RangeWorld:
    def __init__(self, lua, ns):
        self.lua, self.ns = lua, ns

    def __enter__(self):
        self.lua.globals().AGPS_NS = self.ns
        self.lua.execute(_SETUP)
        HB = self.ns.HeightBand
        HB.Reset()
        HB.ResetLadders()
        return self

    def __exit__(self, *exc):
        self.lua.execute(_TEARDOWN)
        HB = self.ns.HeightBand
        HB.Reset()
        HB.ResetLadders()
        HB.ResetSpawns()
        HB.ResetStill()

    def player(self, x, y, z):
        self.lua.execute(f"AGPS_RW.p = {{ {x}, {y}, {z} }}")

    def name(self, unit, npc_id, spot):
        """The unit token `unit` names NPC `npc_id` standing at `spot` (level, x, y, z)."""
        _, x, y, z = spot
        self.lua.execute(f"AGPS_RW.units['{unit}'] = {{ x = {x}, y = {y}, z = {z} }}"
                         f" AGPS_GUIDS['{unit}'] = 'Creature-0-1-0-1-{npc_id}-0000000001'")

    def forget(self):
        self.lua.execute("AGPS_RW.units = {} AGPS_GUIDS = {}")

    def spell(self, spell_id, r):
        self.lua.execute(f"AGPS_RW.spellR[{spell_id}] = {r}")
        self.ns.HeightBand.ResetLadders()

    def item(self, item_id, r, owned=False):
        """Item `item_id`'s use reaches `r` yd (the client's data), in the bags when `owned`."""
        self.lua.execute(f"AGPS_RW.itemR[{item_id}] = {r} AGPS_RW.spellR[{900000 + item_id}] = {r}")
        if owned:
            self.lua.execute(f"table.insert(AGPS_RW.bag, {item_id})")
        self.ns.HeightBand.ResetLadders()

    @property
    def item_calls(self):
        return int(self.lua.eval("AGPS_RW.itemCalls"))

    @property
    def combat_calls(self):
        return int(self.lua.eval("AGPS_RW.combatCalls"))

    @property
    def calls(self):
        return int(self.lua.eval("AGPS_RW.calls"))


@pytest.fixture(params=[True, False], ids=["grids", "roads"])
def grids(request, game):  # noqa: F811
    """With the grids on (the capitals' floor from CityGrid.TrackFloor) and off (the roads', Nav.TrackCityZ)."""
    st = game[1].settings.gps
    was = (st.cityGrid, st.worldGrid)
    st.cityGrid = st.worldGrid = request.param
    yield request.param
    st.cityGrid, st.worldGrid = was


def _tick(lua, s=1.0):
    lua.execute(f"AGPS_T = AGPS_T + {s}")


def _teleported(lua, ns):
    """A teleport, a hearth, a login: nothing followed, a while later."""
    ns.Nav.ResetCityTrack()
    ns.Nav.ResetTrack()
    _tick(lua, 30)


# --- the data -----------------------------------------------------------------------------------------------------------

def test_only_npcs_that_stand_still_at_one_spawn_near_count(game):  # noqa: F811
    lua, ns = game
    HB = ns.HeightBand
    assert HB.Still(347) and HB.Still(5688)
    sp = HB.Spawns(5688)
    assert [sp[1], round(sp[2], 1), round(sp[3], 1), round(sp[4], 1)] == [0, 2269.5, 244.9, 34.3]
    x, y, z = HB.SpawnOf(5688, 0, 2266.0, 241.0)
    assert (round(x, 1), round(y, 1), round(z, 1)) == (2269.5, 244.9, 34.3)
    assert HB.SpawnOf(5688, 0, 2266.0, 541.0) is None  # (none near)
    assert HB.SpawnOf(5688, 1, 2266.0, 241.0) is None  # (another level)
    # (an NPC that wanders or patrols somewhere: never; and one the data hasn't)
    packed = str(ns.NpcsPacked)
    moving = next(int(line.split("|")[0]) for line in packed.split("\n")
                  if line and not HB.Still(int(line.split("|")[0])))
    assert HB.SpawnOf(moving, 0, 0, 0) is None
    assert HB.Spawns(99999999) is None


def test_the_band_from_in_and_out_of_range(game):  # noqa: F811
    lua, ns = game
    HB = ns.HeightBand
    rd = lua.eval("function(rows) return rows end")
    slack = HB.RANGE_SLACK + HB.WANDER_YD
    band = HB.Band(rd(lua.table(lua.table(x=0, y=0, z=10, r=9.9, inside=True))), 0, 0)
    assert band[1][1] == pytest.approx(10 - 9.9 - slack) and band[1][2] == pytest.approx(10 + 9.9 + slack)
    band = HB.Band(rd(lua.table(lua.table(x=0, y=0, z=10, r=28, inside=False))), 0, 0)
    h = math.sqrt(28 ** 2 - HB.WANDER_YD ** 2)
    assert len(band) == 2 and band[1][2] == pytest.approx(10 - h) and band[2][1] == pytest.approx(10 + h)
    assert HB.InBand(band, 10 + h + 0.5) and not HB.InBand(band, 10)
    assert HB.InBand(None, 1234)  # (no band: every height)
    kept = HB.Keep(band, lua.table(lua.table(z=10), lua.table(z=60)), "z")
    assert len(kept) == 1 and kept[1].z == 60
    assert HB.Keep(band, lua.table(lua.table(z=10)), "z") is None  # (it leaves none: it says nothing)


# --- Undercity: two floors 30 yd apart, after a teleport --------------------------------------------------------------

def test_after_a_teleport_by_an_npc_the_band_picks_the_floor_under_or_over_it(game, grids):  # noqa: F811
    """With the grids (the city grid's floor, CityGrid.TrackFloor) and without (the roads' floor, Nav.TrackCityZ)."""
    lua, ns = game
    N = ns.Nav
    lv, x, y = GRIZZLE[0], GRIZZLE[1], GRIZZLE[2] - 4.0
    with _RangeWorld(lua, ns) as w:
        # (no NPC named: the roads near are on both floors, -65 and -35; can't tell)
        _teleported(lua, ns)
        assert N.TrackCityZ(lv, x, y) is None
        # (down by Grizzle, his floor: in reach of him)
        w.name("mouseover", 347, GRIZZLE)
        w.player(x, y, -65.0)
        _teleported(lua, ns)
        z = N.TrackCityZ(lv, x, y)
        assert z is not None and abs(z - -65) < 2, z
        # (on the walkway over him: out of reach of him)
        w.player(x, y, -35.0)
        _teleported(lua, ns)
        ns.HeightBand.Reset()
        z = N.TrackCityZ(lv, x, y)
        assert z is not None and abs(z - -35) < 2, z
        assert str(ns.HeightBand.last.pick.by) == ("city grid" if grids else "band")


def test_a_floor_followed_wrong_is_put_right_by_the_band(game, grids):  # noqa: F811
    """Followed up on the walkway (a lift ridden, a drop, a guess gone wrong), the band by Grizzle says his floor."""
    lua, ns = game
    N = ns.Nav
    lv, x, y = GRIZZLE[0], GRIZZLE[1], GRIZZLE[2] - 4.0
    with _RangeWorld(lua, ns) as w:
        _teleported(lua, ns)
        N.SetTrackForTests(lv, x, y, -35.0)
        _tick(lua, 0.3)
        assert abs(N.TrackCityZ(lv, x + 0.5, y) - -35) < 2  # (no NPC named: the floor followed kept)
        w.name("target", 347, GRIZZLE)
        w.player(x + 1, y, -65.0)
        _tick(lua, 0.3)
        z = N.TrackCityZ(lv, x + 1, y)
        assert abs(z - -65) < 2, z
        assert str(ns.HeightBand.last.pick.by) == ("city grid" if grids else "band: not the floor followed")


# --- Brill's inn: floors 7 yd apart, no NPC in reach -------------------------------------------------------------------

def test_with_no_npc_in_reach_nothing_changes(game):  # noqa: F811
    lua, ns = game
    N = ns.Nav
    with _RangeWorld(lua, ns) as w:
        # (by the innkeeper, the roads near on every floor: can't tell, with or without the band, as before)
        _teleported(lua, ns)
        assert N.TrackCityZ(0, 2266.0, 241.0) is None
        assert w.calls == 0
        # (the innkeeper named, a few yards across: her floor and upstairs are 7 yd apart, both within trade's reach
        # from here; still unknown, never a guess. From 7.6-10.3 yd across the across rule tells them: the test below)
        w.name("target", 5688, RENEE)
        w.name("mouseover", 2130, MARION)
        w.player(2266.0, 241.0, 34.3)
        _teleported(lua, ns)
        assert N.TrackCityZ(0, 2266.0, 241.0) is None
        assert w.calls > 0
        # (followed in by the door: the floor followed kept, the band allowing it)
        _teleported(lua, ns)
        N.SetTrackForTests(0, 2266.0, 241.0, 34.3)
        _tick(lua, 0.3)
        assert abs(N.TrackCityZ(0, 2266.5, 241.0) - 34.3) < 1
        # (an NPC named far off (a spawn not near): no reading)
        w.forget()
        ns.HeightBand.Reset()
        w.name("target", 347, GRIZZLE)
        _tick(lua, 0.3)
        assert abs(N.TrackCityZ(0, 2267.0, 241.0) - 34.3) < 1
        assert ns.HeightBand.readings[1] is None


@pytest.mark.parametrize("z, want", [(34.3, 34.3), (41.2, 41.2)], ids=["her-floor", "upstairs"])
def test_from_8_yd_across_the_innkeeper_tells_her_floor_from_upstairs(game, z, want):  # noqa: F811
    """Item 120b: trade and duel flip at 10.0-10.5 yd in 3D (the range probe). 7.6-10.3 yd across from an NPC standing on a
    building's floor (the building grids' NPC floor), in range is its floor, out of range the other: Brill's inn's two
    floors, 7 yd apart, told apart by the innkeeper alone."""
    lua, ns = game
    N, st, HB = ns.Nav, ns.settings.gps, ns.HeightBand
    was = (st.worldGrid, st.buildingGrid)
    st.worldGrid, st.buildingGrid = True, True
    px, py = 2261.5, 243.0  # (8.2 yd across from Renee)
    try:
        assert ns.BuildingGrid.NpcFloor(0, RENEE[1], RENEE[2], RENEE[3]) is not None
        with _RangeWorld(lua, ns) as w:
            w.name("target", 5688, RENEE)
            w.player(px, py, z)
            _teleported(lua, ns)
            band = HB.Here(0, px, py)
            assert band is not None
            assert HB.InBand(band, want, 1)
            other = 41.2 if want < 40 else 34.3
            assert not HB.InBand(band, other, 1)
    finally:
        st.worldGrid, st.buildingGrid = was


def test_the_hearthstone_into_brills_inn_still_lands_on_the_innkeepers_floor(game):  # noqa: F811
    lua, ns = game
    N = ns.Nav
    with _RangeWorld(lua, ns) as w:
        w.name("softinteract", 5688, RENEE)
        w.player(2266.0, 241.0, 34.3)
        _teleported(lua, ns)
        N.Hearthed(0, 2266.0, 241.0)
        _tick(lua, 1)
        assert abs(N.TrackCityZ(0, 2266.0, 241.0) - 34.5) < 1


# --- a cave under a hill (the world grid's stacked surfaces) ----------------------------------------------------------

def test_in_a_cave_under_a_hill_the_band_picks_the_passage(game):  # noqa: F811
    lua, ns = game
    N, WG, HB, st = ns.Nav, ns.WorldGrid, ns.HeightBand, ns.settings.gps
    was = st.worldGrid
    st.worldGrid = True
    WG.Set(True)
    old_still = ns.NpcsStill
    lx, ly = MARAUDON[1], MARAUDON[2]
    try:
        c = WG.Cont(1)
        zs = sorted(e.z for e in WG.SurfacesAt(c, lx, ly).values())
        assert len(zs) >= 3, zs
        low, mid = zs[0], zs[1]
        # (an NPC standing still in the passage over the low one, a few yards off: a made-up one, Maraudon has no
        # friendly NPC)
        npc = (1, lx + 3.0, ly, mid)
        ns.NpcsStill = str(old_still) + " 99999991"
        HB.ResetStill()
        lua.execute(f"AGPS_NS.NpcsPacked = '99999991|Test|||||1 {npc[1]} {npc[2]} {npc[3]}\\n' .. AGPS_NS.NpcsPacked")
        HB.ResetSpawns()
        lua.execute("AGPS_T = AGPS_T + 1000; IsIndoors = function() return true end")
        with _RangeWorld(lua, ns) as w:
            # (nothing named: indoors, the highest surface under the hill's ground, as before)
            N.ResetTrack()
            lua.execute("AGPS_T = AGPS_T + 100")
            before = N.TrackGridZ(1, lx, ly)
            assert before is not None and abs(before - low) > 5, (before, zs)
            # (named, but out of the short checks' reach of the NPC in the passage overhead: not its passage, nor the
            # hill's top over it; the low one)
            w.name("target", 99999991, npc)
            w.player(lx, ly, low)
            lua.execute("AGPS_T = AGPS_T + 100")
            z = N.TrackGridZ(1, lx, ly)
            assert z is not None and abs(z - low) < 1, (z, zs)
    finally:
        lua.execute("IsIndoors = function() return false end")
        lua.execute("AGPS_NS.NpcsPacked = AGPS_NS.NpcsPacked:gsub('^99999991|[^\\n]*\\n', '')")
        ns.NpcsStill = old_still
        HB.ResetStill()
        HB.ResetSpawns()
        st.worldGrid = was
        WG.Set(bool(was))


# --- cost and safety ---------------------------------------------------------------------------------------------------

def test_the_client_is_asked_at_most_every_quarter_second_and_never_in_combat(game):  # noqa: F811
    lua, ns = game
    HB = ns.HeightBand
    lv, x, y = GRIZZLE[0], GRIZZLE[1], GRIZZLE[2] - 4.0
    with _RangeWorld(lua, ns) as w:
        w.spell(2050, 40)
        w.name("target", 347, GRIZZLE)
        w.player(x, y, -65.0)
        _tick(lua, 10)
        HB.Here(lv, x, y)
        n = w.calls
        assert n > 0 and n <= 2 * HB.RANGES + 3
        assert any(str(r.src) == "spell2050" for r in HB.readings.values())
        for _ in range(20):  # (twenty frames in the same quarter second: no more asking)
            lua.execute("AGPS_T = AGPS_T + 0.01")
            HB.Here(lv, x, y)
        assert w.calls == n
        # (in combat: nothing asked, and an error in a check is caught)
        lua.execute("InCombatLockdown = function() return true end")
        _tick(lua, 1)
        HB.Here(lv, x, y)
        assert w.calls == n
        lua.execute("InCombatLockdown = AGPS_RW_SAVED.InCombatLockdown")
        lua.execute("C_Spell.IsSpellInRange = function() error('boom') end")
        _tick(lua, 1)
        HB.Here(lv, x, y)


# --- range-check items by id, not owned (item 5 of 1.4.11) ------------------------------------------------------------

# (the unowned items here: ranges in the client's data; the rest of HB.UNOWNED_ITEMS it hasn't)
_ITEMS = {1251: 15, 21519: 20, 1180: 30, 18904: 35}


def _look(lua, HB, lv, x, y, n=1):
    for _ in range(n):
        _tick(lua, 0.3)
        HB.Look(lv, x, y)
    return HB.Band(HB.Look(lv, x, y), x, y)


def _width(band):
    return sum(iv[2] - iv[1] for iv in band.values())


def _srcs(HB):
    return {str(r.src) for r in HB.readings.values()}


def test_items_not_owned_stay_off_when_the_client_says_nil_for_them_and_the_bags_still_count(game):  # noqa: F811
    lua, ns = game
    HB = ns.HeightBand
    with _RangeWorld(lua, ns) as w:
        for i, r in _ITEMS.items():
            w.item(i, r)
        w.item(6450, 15, owned=True)  # (a bandage in the bags)
        lua.execute("AGPS_RW.unownedNil = true")
        # (three NPCs within trade distance, one after the other: every item by id says nil)
        spots = [(5688, RENEE, 0.0), (2130, MARION, 0.0), (347, GRIZZLE, 0.0)]
        for npc, spot, dz in spots:
            lv, x, y, z = spot
            w.forget()
            w.name("target", npc, spot)
            w.player(x - 6.0, y, z + dz)
            _look(lua, HB, lv, x - 6.0, y)
            assert not any(s.startswith("unowned") for s in _srcs(HB))
            assert "item6450" in _srcs(HB)  # (the bag's item: as before)
        assert HB.UnownedWorks is False
        # (off for the session: no item asked by id again)
        n = w.item_calls
        lv, x, y, z = GRIZZLE
        _look(lua, HB, lv, x - 6.0, y, n=5)
        assert w.item_calls - n == 5  # (the bag's bandage only, once a look)
        # (and with no C_Item.IsItemInRange at all: nothing breaks, no readings from items)
        HB.Reset()
        lua.execute("C_Item.IsItemInRange = nil")
        HB.ResetLadders()
        _look(lua, HB, lv, x - 6.0, y)
        assert not any(s.startswith("unowned") or s.startswith("item") for s in _srcs(HB))
        assert HB.UnownedWorks is None


def test_a_wrong_answer_within_trade_distance_turns_items_not_owned_off(game):  # noqa: F811
    lua, ns = game
    HB = ns.HeightBand
    with _RangeWorld(lua, ns) as w:
        for i, r in _ITEMS.items():
            w.item(i, r)
        lua.execute("local f = C_Item.IsItemInRange; C_Item.IsItemInRange = function(id, u) f(id, u) return false end")
        lv, x, y, z = GRIZZLE
        w.name("target", 347, GRIZZLE)
        w.player(x - 6.0, y, z)
        _look(lua, HB, lv, x - 6.0, y)
        assert HB.UnownedWorks is False
        assert not any(s.startswith("unowned") for s in _srcs(HB))


def test_items_not_owned_make_the_band_finer_once_the_client_proves_they_answer(game):  # noqa: F811
    """No ranged spells, nothing in the bags: trade's and follow's checks only, then the items by id as well."""
    lua, ns = game
    HB = ns.HeightBand
    lv, gx, gy, gz = GRIZZLE
    x, y, z = gx - 4.0, gy, gz + 13.0  # (4 yd across, 13 yd over him: out of trade distance)
    with _RangeWorld(lua, ns) as w:
        w.name("target", 347, GRIZZLE)
        w.player(x, y, z)
        coarse = _look(lua, HB, lv, x, y, n=4)
        assert HB.InBand(coarse, z) and HB.UnownedWorks is None
        assert w.item_calls == 0  # (no item data: nothing asked)
        for i, r in _ITEMS.items():
            w.item(i, r)
        _look(lua, HB, lv, x, y, n=4)
        assert HB.UnownedWorks is None and w.item_calls == 0  # (not proven, and out of trade distance: not asked)
        # (by him, within trade distance: the probe; an item of 15 yd says in range)
        HB.Reset()
        w.player(gx - 6.0, gy, gz)
        _look(lua, HB, lv, gx - 6.0, gy)
        assert HB.UnownedWorks is True
        # (back up over him: the items, a few a look, make the band finer)
        HB.readings = lua.table()
        w.player(x, y, z)
        fine = _look(lua, HB, lv, x, y, n=4)
        assert {"unowned1251", "unowned21519", "unowned1180", "unowned18904"} <= _srcs(HB)
        assert HB.InBand(fine, z)
        assert _width(fine) < _width(coarse) - 10, (_width(fine), _width(coarse))
        # (25 yd under him: the coarse band can't rule it out, the fine one does)
        assert not HB.InBand(fine, gz - 25.0) and HB.InBand(coarse, gz - 25.0)


def test_items_by_id_cost_at_most_a_few_checks_a_look(game):  # noqa: F811
    lua, ns = game
    HB = ns.HeightBand
    lv, gx, gy, gz = GRIZZLE
    with _RangeWorld(lua, ns) as w:
        for i, r in _ITEMS.items():
            w.item(i, r)
        for i in (2581, 3530, 8544, 954, 3012):  # (more items)
            w.item(i, {2581: 15, 3530: 15, 8544: 15, 954: 30, 3012: 30}[i])
        # (every unit names an NPC: still a few item checks a look, all units together)
        for unit in ("target", "mouseover", "softinteract", "focus"):
            w.name(unit, 347, GRIZZLE)
        w.player(gx - 6.0, gy, gz)
        _look(lua, HB, lv, gx - 6.0, gy)
        assert HB.UnownedWorks is True
        for _ in range(12):
            n = w.item_calls
            _tick(lua, 0.3)
            HB.Look(lv, gx - 6.0, gy)
            assert w.item_calls - n <= HB.UNOWNED_PER_LOOK
            for _ in range(10):  # (frames between looks: nothing asked)
                lua.execute("AGPS_T = AGPS_T + 0.01")
                m = w.item_calls
                HB.Look(lv, gx - 6.0, gy)
                assert w.item_calls == m
        # (in turn: every range asked within a few looks)
        assert len([s for s in _srcs(HB) if s.startswith("unowned")]) == 4  # (15, 20, 30, 35 yd)


def test_no_range_check_runs_in_combat(game):  # noqa: F811
    """PLAYER_REGEN_DISABLED (ns.inCombat, before the lockdown) to PLAYER_REGEN_ENABLED: the item range check is
    protected in combat (ADDON_ACTION_BLOCKED; a pcall doesn't stop it), so nothing is asked, by id or from the bags."""
    lua, ns = game
    HB = ns.HeightBand
    lv, gx, gy, gz = GRIZZLE
    with _RangeWorld(lua, ns) as w:
        for i, r in _ITEMS.items():
            w.item(i, r)
        w.item(6450, 15, owned=True)
        w.spell(2050, 40)
        w.name("target", 347, GRIZZLE)
        w.player(gx - 6.0, gy, gz)
        _look(lua, HB, lv, gx - 6.0, gy)
        assert HB.UnownedWorks is True
        # (combat starts: PLAYER_REGEN_DISABLED, InCombatLockdown still false)
        ns.inCombat = True
        n = w.calls
        _look(lua, HB, lv, gx - 6.0, gy, n=10)
        assert w.calls == n and w.combat_calls == 0
        out = HB.DebugProbe("target")
        assert str(out[1]) == "range probe: off in combat" and w.calls == n
        # (the lockdown too)
        lua.execute("InCombatLockdown = function() return true end")
        _look(lua, HB, lv, gx - 6.0, gy, n=3)
        assert w.calls == n and w.combat_calls == 0
        # (PLAYER_REGEN_ENABLED: asked again)
        lua.execute("InCombatLockdown = AGPS_RW_SAVED.InCombatLockdown")
        ns.inCombat = False
        _look(lua, HB, lv, gx - 6.0, gy)
        assert w.calls > n and w.item_calls > 0 and w.combat_calls == 0


def test_the_range_probe_command_lists_owned_and_not_owned_items(game):  # noqa: F811
    lua, ns = game
    HB = ns.HeightBand
    lv, gx, gy, gz = GRIZZLE
    with _RangeWorld(lua, ns) as w:
        w.item(1251, 15)
        w.item(6450, 15, owned=True)
        w.name("target", 347, GRIZZLE)
        w.player(gx - 6.0, gy, gz)
        lines = [str(s) for s in HB.DebugProbe("target").values()]
        assert lines[0].startswith("range probe: interact2 true")
        assert "item 1251 owned false range 15 in range true" in lines
        assert lines[-1] == "items not owned used: true"  # (by him: the command's own probe settles it)
        assert ns.COMMANDS.rangeprobe is not None
        w.forget()
        assert "target an NPC first" in str(HB.DebugProbe("target")[1])


# --- the probe settles (Kooki3z's /agps rangeprobe on WoW Forever, 2026-12-11: "items not owned used: nil") ------------

def test_the_later_expansions_item_ids_are_gone_and_mistletoe_stays(game):  # noqa: F811
    HB = game[1].HeightBand
    ids = set(HB.UNOWNED_ITEMS.values())
    assert not ids & {32321, 33278, 31463, 34471, 32698, 32825}
    assert {1251, 14529, 21519, 1180, 954, 3012, 18904} <= ids


def test_a_cold_item_cache_is_no_answer_and_the_probe_switches_on_once_it_warms(game):  # noqa: F811
    """His first run: every item not loaded yet (range "-", nil). Not a "no": loaded, asked again a few seconds later,
    and by any friendly NPC, one the band doesn't know too (HB.ProbeTick)."""
    lua, ns = game
    HB = ns.HeightBand
    lv, gx, gy, gz = GRIZZLE
    with _RangeWorld(lua, ns) as w:
        for i, r in _ITEMS.items():
            w.item(i, r)
        # (cold: the client gives no item spell until the item is loaded, and nil for the check)
        lua.execute("""
          AGPS_RW.loaded, AGPS_RW.asked = {}, {}
          local spell, inRange = C_Item.GetItemSpell, C_Item.IsItemInRange
          C_Item.GetItemSpell = function(id) if AGPS_RW.loaded[id] then return spell(id) end end
          C_Item.IsItemInRange = function(id, u)
            local v = inRange(id, u)
            if AGPS_RW.loaded[id] then return v end
          end
          C_Item.RequestLoadItemDataByID = function(id) AGPS_RW.asked[id] = true end
        """)
        HB.ResetLadders()
        w.name("target", 99999999, GRIZZLE)  # (an NPC the band has no spawn of)
        w.player(gx - 6.0, gy, gz)
        for _ in range(5):  # (cold: many NPCs, many seconds; never a "no")
            _tick(lua, 1.1)
            HB.ProbeTick()
        assert HB.UnownedWorks is None and len(list(HB.unownedNils.keys())) == 0
        assert lua.eval("AGPS_RW.asked[1251]")  # (loaded on request)
        lua.execute("for id in pairs(AGPS_RW.asked) do AGPS_RW.loaded[id] = true end")
        for _ in range(3):
            _tick(lua, 1.1)
            HB.ProbeTick()
        assert HB.UnownedWorks is True
        # (settled: the probe's frame stops)
        n = w.item_calls
        _tick(lua, 2)
        HB.ProbeTick()
        assert w.item_calls == n


def test_nils_from_loaded_items_switch_it_off_and_the_probe_never_stays_unknown_by_an_npc(game):  # noqa: F811
    lua, ns = game
    HB = ns.HeightBand
    lv, gx, gy, gz = GRIZZLE
    with _RangeWorld(lua, ns) as w:
        for i, r in _ITEMS.items():
            w.item(i, r)
        lua.execute("AGPS_RW.unownedNil = true")
        w.player(gx - 6.0, gy, gz)
        for k in range(HB.PROBE_NILS):
            w.forget()
            w.name("target", 99999990 + k, GRIZZLE)
            _tick(lua, 1.1)
            HB.ProbeTick()
        assert HB.UnownedWorks is False
        # (an enemy is never asked: the items are for friends)
        HB.ResetUnowned()
        lua.execute("UnitCanAttack = function() return true end")
        try:
            w.forget()
            w.name("target", 99999999, GRIZZLE)
            n = w.item_calls
            _tick(lua, 1.1)
            HB.ProbeTick()
            assert w.item_calls == n and HB.UnownedWorks is None
        finally:
            lua.execute("UnitCanAttack = nil")
        # (out of trade distance: not asked; in combat: not asked)
        lua.execute("AGPS_RW.unownedNil = false")
        w.player(gx - 20.0, gy, gz)
        _tick(lua, 1.1)
        HB.ProbeTick()
        assert w.item_calls == n and HB.UnownedWorks is None
        w.player(gx - 6.0, gy, gz)
        ns.inCombat = True
        _tick(lua, 1.1)
        HB.ProbeTick()
        assert w.item_calls == n and HB.UnownedWorks is None and w.combat_calls == 0
        ns.inCombat = False
        _tick(lua, 1.1)
        assert HB.ProbeTick() is True
