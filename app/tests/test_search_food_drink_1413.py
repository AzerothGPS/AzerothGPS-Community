"""Food and drink in the search (1.4.13, Kooki3z 2026-12-15: a Horde player at Hammerfall, Arathi Highlands, typed
"food": only the NPCs titled "Food & Drink" were found, the nearest 12k yd away, never Hammerfall's own Innkeeper
Adegwa or Uttnar the Butcher he stood beside; "searching food or drink should yield closer results"). "food" finds
every friendly NPC selling food, "drink" and "water" every one selling drink, by what each stocks
(Data/ShopItems.lua's f and d items; a stock learned in game by the item's class, Consumable > Food & Drink), else
by its title's words or the innkeeper flag; nearest first, the other faction's never; "Innkeeper (sells food &
drink), Hammerfall" in grey where the title doesn't say it. In the game's language too ("essen", "wasser")."""
import pytest

pytest.importorskip("lupa.lua51")

HAMMERFALL = (-925.0, -3525.0, 0)  # (by Innkeeper Adegwa's and Uttnar's spawns, Arathi Highlands)
REFUGE_POINTE = (-1270.0, -2510.0, 0)  # (Alliance, Arathi Highlands: Narj Deepslice, Butcher)
ADEGWA, UTTNAR, NARJ = "Innkeeper Adegwa", "Uttnar", "Narj Deepslice"


@pytest.fixture(scope="module")
def game():
    from azerothgps.gameharness import start
    lua, ns = start()
    return lua, ns


def _setup(lua, ns, faction, spot):
    ns.CharDB().faction = faction
    ns.db.npcs = lua.eval("{}")
    lua.execute("AGPS_POS = { %s, %s, %s }" % spot)


@pytest.fixture
def horde(game):
    lua, ns = game
    was = ns.db.npcs
    _setup(lua, ns, "Horde", HAMMERFALL)
    yield lua, ns
    ns.db.npcs = was
    ns.CharDB().faction = "Horde"


def _search(ns, text, max=12):
    res = ns.GPS.SearchPlaces(text, max)
    return [res[i] for i in range(1, len(res) + 1)]


def _names(ns, text, max=12):
    return [str(e.name) for e in _search(ns, text, max)]


def test_food_at_hammerfall_lists_the_innkeeper_and_the_butcher_first(horde):
    lua, ns = horde
    res = _search(ns, "food")
    names = [str(e.name) for e in res]
    assert set(names[:2]) == {ADEGWA, UTTNAR}, names
    # nearest first: the yards only grow down the list, those with none (another land) after
    yards = [e.yd for e in res]
    have = [y for y in yards if y is not None]
    assert yards[:len(have)] == have and have == sorted(have), yards
    assert all(y < 200 for y in have[:2])
    # why each matched, where the title doesn't say: the innkeeper's; the butcher's title says it
    sub = {str(e.name): str(e.sub) for e in res}
    assert sub[ADEGWA].startswith("Innkeeper (sells food & drink)") and "Hammerfall" in sub[ADEGWA], sub[ADEGWA]
    assert sub[UTTNAR].startswith("Butcher, "), sub[UTTNAR]
    # the "Food & Drink" vendors are still found, after them
    assert any(str(e.title) and "Food & Drink" in str(e.title) for e in _search(ns, "food", 40))
    # the other faction's never
    assert all(not (e.shipped and str(e.shipped.side) == "A") for e in _search(ns, "food", 40))


@pytest.mark.parametrize("typed", ["drink", "water", "Water", "drinks", "dri", "food & drink"])
def test_drink_and_water_list_the_innkeeper_not_the_butcher(horde, typed):
    lua, ns = horde
    names = _names(ns, typed)
    if typed == "food & drink":  # (the whole phrase: both)
        assert set(names[:2]) == {ADEGWA, UTTNAR}, names
        return
    assert names and names[0] == ADEGWA, (typed, names)
    assert UTTNAR not in _names(ns, typed, 40), typed  # (he sells food only)


def test_foo_is_enough_and_milk_still_finds_the_item(horde):
    lua, ns = horde
    assert set(_names(ns, "foo")[:2]) == {ADEGWA, UTTNAR}
    # an item typed that isn't one of the words: its sellers by the item, "Sells ..." in grey, as before
    res = _search(ns, "ice cold milk")
    assert res and all("Ice Cold Milk" in str(e.sub) for e in res if e.shipped)


def test_alliance_at_refuge_pointe_gets_its_own_and_never_hammerfalls(game):
    lua, ns = game
    was = ns.db.npcs
    try:
        _setup(lua, ns, "Alliance", REFUGE_POINTE)
        res = _search(ns, "food", 40)
        names = [str(e.name) for e in res]
        assert names[0] == NARJ, names[:5]
        assert ADEGWA not in names and UTTNAR not in names
        assert all(not (e.shipped and str(e.shipped.side) == "H") for e in res)
        assert "Vikki Lonsav" in _names(ns, "water", 5)  # (General Goods, sells water: by her stock)
        # from Hammerfall itself an Alliance player still gets none of the Horde's
        lua.execute("AGPS_POS = { %s, %s, %s }" % HAMMERFALL)
        names = _names(ns, "food", 40)
        assert ADEGWA not in names and UTTNAR not in names and names
    finally:
        ns.db.npcs = was
        ns.CharDB().faction = "Horde"


@pytest.mark.parametrize("code, food, water, why", [
    ("deDE", "Essen", "wasser", "verkauft Essen & Getränke"),
    ("ruRU", "Еда", "вода", "продаёт еду и напитки"),
    ("zhCN", "食物", "水", "出售食物和饮料"),
])
def test_food_and_water_in_the_games_language(code, food, water, why):
    from azerothgps.gameharness import start
    lua, ns = start(locale=code)
    _setup(lua, ns, "Horde", HAMMERFALL)
    found = _search(ns, food)
    ids = [int(e.id) for e in found[:2]]
    assert sorted(ids) == [4954, 9501], [str(e.name) for e in found]  # (Uttnar, Innkeeper Adegwa: by id, names shown in the language)
    assert int(_search(ns, water)[0].id) == 9501
    assert 4954 not in [int(e.id) for e in _search(ns, water, 40) if e.id]
    inn = next(e for e in found if int(e.id) == 9501)
    assert why in str(inn.sub), str(inn.sub)
    # the English as well
    assert sorted(int(e.id) for e in _search(ns, "food")[:2]) == [4954, 9501]


def test_the_games_own_name_for_food_and_drink(game):
    lua, ns = game
    was = ns.db.npcs
    try:
        _setup(lua, ns, "Horde", HAMMERFALL)
        lua.execute('GetItemSubClassInfo = function(c, s) if c == 0 and s == 5 then return "Essen & Trinken" end end')
        ns.GPS.foodPhrases = None
        names = _names(ns, "essen & trinken")
        assert set(names[:2]) == {ADEGWA, UTTNAR}, names
    finally:
        lua.execute("GetItemSubClassInfo = nil")
        ns.GPS.foodPhrases = None
        ns.db.npcs = was


def test_a_vendor_talked_to_by_what_it_stocks_and_by_its_title(game):
    lua, ns = game
    was, packed = ns.db.npcs, ns.NpcsPacked
    try:
        _setup(lua, ns, "Horde", HAMMERFALL)
        ns.NpcsPacked = ""  # (the learned ones alone)
        ns.Layers.ShippedNpcs()
        # 901 sells an item the data doesn't know, the client's Food & Drink; 902 a cheese title, stock unknown;
        # 903 a general goods vendor selling only bags
        ns.db.npcs = lua.eval("""{
          [901] = { name = "Grub Seller", title = "Odd Goods", cont = 0, x = -930, y = -3520, faction = "Horde",
            vendor = true, sells = { [990001] = { name = "Mystery Stew" } } },
          [902] = { name = "Cheesy", title = "Cheese Vendor", cont = 0, x = -935, y = -3520, faction = "Horde",
            vendor = true },
          [903] = { name = "Baggy", title = "General Goods", cont = 0, x = -931, y = -3520, faction = "Horde",
            vendor = true, sells = { [4496] = { name = "Small Brown Pouch" } } },
        }""")
        ns.Layers.sellsVersion = ns.Layers.sellsVersion + 1
        lua.execute("GetItemInfoInstant = function(id) if id == 990001 then return id, 'Consumable', 'Food & Drink', "
                    "'', 0, 0, 5 end return id, 'Container', 'Bag', '', 0, 1, 0 end")
        names = _names(ns, "food")
        assert "Grub Seller" in names and "Cheesy" in names and "Baggy" not in names, names
        assert "Cheesy" not in _names(ns, "water")  # (cheese: food only)
        sub = {str(e.name): str(e.sub) for e in _search(ns, "food")}
        assert "Odd Goods (sells food & drink)" in sub["Grub Seller"]
    finally:
        lua.execute("GetItemInfoInstant = nil")
        ns.NpcsPacked = packed
        ns.db.npcs = was
        ns.Layers.sellsVersion = ns.Layers.sellsVersion + 1


def test_title_words():
    from azerothgps.gameharness import start
    lua, ns = start()
    tf = ns.GPS.TitleFood
    assert tf("Butcher") == "f" and tf("Baker") == "f" and tf("Fruit Vendor") == "f" and tf("Cook") == "f"
    assert tf("Bartender") == "d" and tf("Wine Vendor") == "d" and tf("Ale and Wine") == "d"
    assert tf("Food & Drink") == "fd" and tf("Food and Drinks") == "fd" and tf("Waitress") == "fd"
    assert tf("Cooking Supplier") is None and tf("General Goods") is None and tf("Alemaker") is None
    assert tf("Fishing Supplies") is None and tf(None) is None
