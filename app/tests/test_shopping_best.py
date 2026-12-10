"""The Shopping list's "Highest for my level" (1.4.10, ShoppingBest.lua, Data/ShopItems.lua): a row of a kind (water,
food, arrows, bullets) bought as the highest tier usable at the player's level that a vendor sells, moving up as they
level; what's in the bags counts at that tier or better."""
import pytest

from azerothgps.gameharness import start
from azerothgps.shopitems import kind_of, lua_text

WATER_1, WATER_5, WATER_15, WATER_25 = 159, 1179, 1205, 1708  # (Refreshing Spring Water, Ice Cold Milk, Melon Juice, Sweet Nectar)
ARROW_1, ARROW_10, BULLET_1 = 2512, 2515, 2516


@pytest.fixture(scope="module")
def game():
    lua, ns = start(shopping=True)  # (the Shopping List held for 1.4.11 behind its gate, item 264: tested on)
    yield lua, ns


@pytest.fixture
def sh(game):
    lua, ns = game
    Sh = ns.Shopping
    Sh.Clear()
    lua.execute("""
      AGPS_COUNTS, AGPS_LEVEL = {}, 1
      GetItemCount = function(id) return AGPS_COUNTS[id] or 0 end
      UnitLevel = function() return AGPS_LEVEL end
      UnitClass = function() return 'Warrior', 'WARRIOR' end
    """)
    yield lua, ns, Sh
    lua.execute("""
      GetItemCount = function() return 0 end
      UnitLevel = function() return 60 end
      UnitClass = function() return 'Mage', 'MAGE' end
      GetInventoryItemID, C_Item = nil, nil
    """)
    Sh.Clear()


def _level(lua, n):
    lua.execute("AGPS_LEVEL = %d" % n)


def _ids(t):
    return sorted(int(v) for v in t.values()) if t else []


def test_the_shipped_items_by_kind_and_level(sh):
    lua, ns, Sh = sh
    byKind, of = Sh.ShopItems()
    assert str(of[WATER_1].kind) == "d" and int(of[WATER_1].level) == 1
    assert str(of[WATER_15].kind) == "d" and int(of[WATER_15].level) == 15
    assert str(of[ARROW_10].kind) == "a" and str(of[BULLET_1].kind) == "b"
    for k in ("d", "f", "a", "b"):
        lv = [int(it.level) for it in byKind[k].values()]
        assert lv == sorted(lv, reverse=True)  # (highest first)


def test_the_tier_is_the_highest_usable_at_the_level_and_moves_up(sh):
    lua, ns, Sh = sh
    _level(lua, 1)
    tier, ids = Sh.BestTier("d")
    assert tier == 1 and WATER_1 in _ids(ids)
    _level(lua, 14)
    tier, ids = Sh.BestTier("d")
    assert tier == 5 and _ids(ids) == [WATER_5]
    _level(lua, 15)
    assert Sh.BestTier("d")[0] == 15
    _level(lua, 30)
    tier, ids = Sh.BestTier("d")
    assert tier == 25 and WATER_25 in _ids(ids)
    # arrows: 10 at level 10
    _level(lua, 10)
    assert _ids(Sh.BestTier("a")[1]) == [ARROW_10]


def test_a_best_row_counts_its_tier_or_better_and_needs_the_rest(sh):
    lua, ns, Sh = sh
    _level(lua, 16)
    assert Sh.AddBest("d") is True
    e = Sh.List()[1]
    assert str(Sh.Key(e)) == "b:d" and e.want == 20
    lua.execute("AGPS_COUNTS[%d] = 10; AGPS_COUNTS[%d] = 4" % (WATER_1, WATER_15))
    assert Sh.Have(e) == 4  # (the level 1 water isn't this tier's)
    assert Sh.Need(e) == 16
    assert _ids(Sh.ItemsOf(e)) == [WATER_15]
    assert "Water (highest for my level): Melon Juice" in str(Sh.Label(e))
    # levelled to 25: Sweet Nectar now, Melon Juice no longer counts
    _level(lua, 25)
    assert Sh.Have(e) == 0 and WATER_25 in _ids(Sh.ItemsOf(e))
    ok, why = Sh.AddBest("d")
    assert ok is False and str(why) == "have"


def test_the_route_and_auto_buy_take_the_tiers_items(sh):
    lua, ns, Sh = sh
    _level(lua, 16)
    Sh.AddBest("d")
    wanted = Sh.WantedIds()
    assert sorted(int(k) for k in wanted.keys()) == [WATER_15]
    needs = Sh.Needs()
    assert len(needs) == 1 and _ids(needs[1]["items"]) == [WATER_15]


def test_suggestions_water_and_food_and_a_hunters_ammo_by_weapon(sh):
    lua, ns, Sh = sh
    _level(lua, 10)
    sugs = Sh.Suggestions()
    best = [str(sugs[i].best) for i in range(1, len(sugs) + 1) if sugs[i].best]
    assert best == ["d", "f"]
    lua.execute("UnitClass = function() return 'Hunter', 'HUNTER' end")
    sugs = Sh.Suggestions()
    assert [str(sugs[i].best) for i in range(1, len(sugs) + 1) if sugs[i].best] == ["d", "f", "a", "b"]
    # a gun: bullets only
    lua.execute("""
      GetInventoryItemID = function(unit, slot) if slot == 18 then return 2508 end end
      C_Item = { GetItemInfoInstant = function(id) return id, 'Weapon', 'Guns', '', 0, 2, 3 end }
    """)
    sugs = Sh.Suggestions()
    assert [str(sugs[i].best) for i in range(1, len(sugs) + 1) if sugs[i].best] == ["d", "f", "b"]
    # on the list already: not suggested
    Sh.AddBest("d")
    sugs = Sh.Suggestions()
    assert "d" not in [str(sugs[i].best) for i in range(1, len(sugs) + 1) if sugs[i].best]
    # added from a suggestion: arrows step by 200
    Sh.AddBest("b")
    e = Sh.Find("b:b")[0]
    assert Sh.Step(e) == 200 and e.want == 1000


def test_the_generator_tells_the_kinds_and_writes_the_packed_list():
    assert kind_of({"class": 6, "subclass": 2}) == "a"
    assert kind_of({"class": 6, "subclass": 3}) == "b"
    assert kind_of({"class": 0, "subclass": 0, "spellcategory_1": 59}) == "d"
    assert kind_of({"class": 0, "subclass": 0, "spellcategory_1": 11}) == "f"
    assert kind_of({"class": 0, "subclass": 0, "spellcategory_1": 4}) is None
    assert kind_of({"class": 4, "subclass": 1}) is None
    text = lua_text({159: ("d", 1), 2512: ("a", 1)})
    assert "ns.ShopItemsPacked = [==[\n159|d|1\n2512|a|1\n]==]" in text
