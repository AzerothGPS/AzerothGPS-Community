"""The Shopping list (1.4.10): the per-character list of items to keep stocked, its amounts (what's still to buy is
the amount wanted less what the bags hold), the buyable-item search, the class reagent suggestions (none that
Reagent Economy waives), the town-only quick button and the Options page it's edited on."""
import pytest

from azerothgps.gameharness import start


@pytest.fixture(scope="module")
def game():
    lua, ns = start(shopping=True)  # (the Shopping List held for 1.4.11 behind its gate, item 264: tested on)
    yield lua, ns


@pytest.fixture
def sh(game):
    lua, ns = game
    Sh = ns.Shopping
    Sh.Clear()
    lua.execute("AGPS_COUNTS = {}; GetItemCount = function(id) return AGPS_COUNTS[id] or 0 end")
    lua.execute("UnitClass = function() return 'Warrior', 'WARRIOR' end")
    yield lua, ns, Sh
    Sh.Clear()
    lua.execute("GetItemCount = function() return 0 end; UnitClass = function() return 'Warrior', 'WARRIOR' end")
    lua.execute("AGPS_NS.Reagents.SkillKnown = AGPS_SHOP_SK or AGPS_NS.Reagents.SkillKnown")
    ns.settings.gps.shopButton = True
    ns.settings.gps.shopBank = False


def _list(Sh):
    lst = Sh.List()
    return [(int(lst[i].id), int(lst[i].want)) for i in range(1, len(lst) + 1)]


def _add(Sh, item, want=None):
    r = Sh.Add(item, want)
    return r if isinstance(r, tuple) else (r, None)


def _have(lua, item, n):
    lua.execute("AGPS_COUNTS[%d] = %d" % (item, n))


WATER = 159  # Refreshing Spring Water
POWDER = 17020  # Arcane Powder


def test_add_remove_and_amounts(sh):
    lua, ns, Sh = sh
    ok, why = _add(Sh, WATER, 5)
    assert ok is True and _list(Sh) == [(WATER, 5)]
    ok, why = _add(Sh, WATER, 9)
    assert ok is False and str(why) == "have" and _list(Sh) == [(WATER, 5)]  # (once only)
    key = Sh.Key(Sh.List()[1])
    Sh.SetWant(key, 0)
    assert _list(Sh) == [(WATER, 1)]  # (at least one)
    Sh.SetWant(key, 999999)
    assert _list(Sh) == [(WATER, int(Sh.WANT_MAX))]
    Sh.Remove(key)
    assert _list(Sh) == []
    # the list is the character's own (CharDB), not the profile's
    Sh.Add(WATER, 5)
    assert ns.CharDB().shopList[1].id == WATER
    assert ns.settings.gps.shopList is None


def test_the_list_holds_at_most_max_items(sh):
    lua, ns, Sh = sh
    for i in range(int(Sh.MAX)):
        assert _add(Sh, 1000 + i, 1)[0] is True
    ok, why = _add(Sh, 5000, 1)
    assert ok is False and str(why) == "full"


def test_five_wanted_three_owned_needs_two(sh):
    lua, ns, Sh = sh
    Sh.Add(WATER, 5)
    e = Sh.List()[1]
    assert Sh.Need(e) == 5
    _have(lua, WATER, 3)
    assert Sh.Have(e) == 3 and Sh.Need(e) == 2
    needs = Sh.Needs()
    assert len(needs) == 1 and needs[1].need == 2 and int(needs[1]["items"][1]) == WATER
    _have(lua, WATER, 7)
    assert Sh.Need(e) == 0 and len(Sh.Needs()) == 0  # (more than wanted: nothing to buy)


def test_the_bank_counts_only_with_its_option(sh):
    lua, ns, Sh = sh
    lua.execute("GetItemCount = function(id, bank) return bank and 10 or 1 end")
    ns.settings.gps.shopBank = False
    assert Sh.Count(WATER) == 1
    ns.settings.gps.shopBank = True
    assert Sh.Count(WATER) == 10


def test_reagent_economy_waives_a_class_reagent(sh):
    lua, ns, Sh = sh
    lua.execute("UnitClass = function() return 'Mage', 'MAGE' end")
    lua.execute("AGPS_SHOP_SK = AGPS_NS.Reagents.SkillKnown; AGPS_NS.Reagents.SkillKnown = function() return false end")
    sugs = Sh.Suggestions()
    ids = [int(sugs[i].id) for i in range(1, len(sugs) + 1) if sugs[i].id]
    assert POWDER in ids
    Sh.Add(POWDER, 10)
    assert Sh.Need(Sh.List()[1]) == 10
    # with Reagent Economy: not suggested, and not needed when on the list
    lua.execute("AGPS_NS.Reagents.SkillKnown = function() return true end")
    sugs = Sh.Suggestions()
    ids = [int(sugs[i].id) for i in range(1, len(sugs) + 1) if sugs[i].id]
    assert POWDER not in ids
    assert Sh.Need(Sh.List()[1]) == 0 and len(Sh.Needs()) == 0
    # another class's reagent is never suggested
    lua.execute("UnitClass = function() return 'Warrior', 'WARRIOR' end")
    sugs = Sh.Suggestions()
    assert not any(sugs[i].id and int(sugs[i].id) in (POWDER, 17031, 17032) for i in range(1, len(sugs) + 1))


def test_search_finds_buyable_items(sh):
    lua, ns, Sh = sh
    r = Sh.SearchItems("water")
    ids = [int(r[i].id) for i in range(1, len(r) + 1)]
    assert WATER in ids and len(ids) <= int(Sh.SEARCH_MAX)
    assert all(Sh.Buyable(i) for i in ids)
    assert len(Sh.SearchItems("zzqqxx")) == 0


def test_the_button_shows_in_town_only_and_can_be_hidden(sh):
    lua, ns, Sh = sh
    G = ns.GPS
    assert Sh.InTownAt(0, 2254.0, 293.0)  # (Brill, a Horde town: the harness's player)
    Sh.Tick()
    assert Sh.InTown() is True and Sh.ButtonShown() is True
    t = next(t for t in G.QUICK.values() if str(t.id) == "shopList")
    assert t.when() is True and str(G.QuickPlace("shopList")) == "barRight"
    ns.settings.gps.shopButton = False
    assert t.when() is False
    ns.settings.gps.shopButton = True
    was = Sh.inTown
    try:
        Sh.inTown = False
        assert t.when() is False
    finally:
        Sh.inTown = was


def test_the_list_window_lists_the_items(sh):
    lua, ns, Sh = sh
    Sh.Add(WATER, 5)
    _have(lua, WATER, 3)
    Sh.ShowWindow()
    row = Sh.ui.rows[1]
    assert row._shown is True and "3 / 5" in str(row.count._text)
    assert Sh.ui.rows[2]._shown is False
    # its + adds a step, its X takes it off
    row.plus._scripts.OnClick(row.plus, "LeftButton")
    assert _list(Sh) == [(WATER, 10)]
    row.remove._scripts.OnClick(row.remove, "LeftButton")
    assert _list(Sh) == []
    Sh.window.Hide(Sh.window)
