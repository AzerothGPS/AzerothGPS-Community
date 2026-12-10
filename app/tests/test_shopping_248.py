"""The Shopping List's list, one for everyone who reads it (item 248, Kooki3z 2026-12-09): the window showed "Food
(highest for my level)" and "Water (highest for my level)" while Route to Vendors said, twice, "your list is empty"; Clear
List left the rows; a level 1 character made 60 by a GM kept level 1's food and water. And item 249: a reagent sold 20
at a time with 10 needed is bought (one bundle), never "buy it yourself"."""
import pytest

from azerothgps.gameharness import start

WATER, KINGS = 159, 21177


@pytest.fixture(scope="module")
def game():
    lua, ns = start(shopping=True)  # (the Shopping List held for 1.4.11 behind its gate, item 264: tested on)
    yield lua, ns


@pytest.fixture
def sh(game):
    lua, ns = game
    Sh, N = ns.Shopping, ns.Nav
    Sh.Clear()
    N.Clear()
    lua.execute("""
      AGPS_CHAT = {}
      DEFAULT_CHAT_FRAME = { AddMessage = function(self, s) AGPS_CHAT[#AGPS_CHAT + 1] = s end }
      AGPS_REAL_UNITLEVEL, AGPS_REAL_UNITNAME = UnitLevel, UnitName
    """)
    Sh.said = None
    yield lua, ns, Sh, N
    lua.execute("UnitLevel, UnitName = AGPS_REAL_UNITLEVEL, AGPS_REAL_UNITNAME")
    Sh.lastLevel, Sh.upLevel = None, None
    Sh.Clear()
    N.Clear()
    w = Sh.window
    if w is not None:
        w.Hide(w)


def _chat(lua):
    c = lua.eval("AGPS_CHAT")
    return [str(c[i]) for i in range(1, len(c) + 1)]


def _tier(Sh, kind, level=None):
    r = Sh.BestTier(kind, level) if level else Sh.BestTier(kind)
    return r[0] if isinstance(r, tuple) else r


def _n(t):
    return len(list(t.values()))


def test_only_highest_for_my_level_rows_make_a_route(sh):
    lua, ns, Sh, N = sh
    assert Sh.AddBest("d") and Sh.AddBest("f")
    assert Sh.MakeRoute() is True
    assert _n(N.stops) >= 1
    chat = _chat(lua)
    assert not any("empty" in m for m in chat), chat
    assert any("route to" in m for m in chat), chat


def test_one_vendor_is_said_as_one(sh):
    lua, ns, Sh, N = sh
    Sh.Add(WATER, 20)
    Sh.MakeRoute()
    chat = _chat(lua)
    assert any("route to 1 vendor for 1 items" in m for m in chat), chat
    assert not any("1 vendors" in m for m in chat)


def test_a_moment_the_game_cant_name_the_character_keeps_the_list(sh):
    lua, ns, Sh, N = sh
    Sh.AddBest("d")
    Sh.AddBest("f")
    before = Sh.List()
    # (a loading screen: UnitName says nothing; ns.CharDB gives a stand-in record then)
    lua.execute("UnitName = function() return nil end")
    try:
        assert lua.eval("function(a, b) return a == b end")(Sh.List(), before)
        assert _n(Sh.List()) == 2
        assert Sh.MakeRoute() is True
        assert not any("empty" in m for m in _chat(lua))
    finally:
        lua.execute("UnitName = AGPS_REAL_UNITNAME")
    assert lua.eval("function(a, b) return a == b end")(Sh.List(), before)
    assert _n(Sh.List()) == 2


def test_clear_list_asks_then_empties_the_list_the_window_and_the_route_read(sh):
    lua, ns, Sh, N = sh
    Sh.AddBest("d")
    Sh.Add(WATER, 20)
    f = Sh.ShowWindow()
    P = Sh.ui
    same = Sh.List()
    P.clear._scripts.OnClick(P.clear, "LeftButton")
    ask = lua.globals().AzerothGPSShopClear
    assert ask is not None and ask._shown, "Clear List asks first"
    assert _n(Sh.List()) == 2  # (nothing gone till it's answered)
    Sh.Clear()  # (the answer's Clear List)
    ask.Hide(ask)
    assert _n(Sh.List()) == 0
    assert lua.eval("function(a, b) return a == b end")(Sh.List(), same)  # (emptied in place)
    assert P.empty._shown is True and not P.rows[1]._shown
    Sh.said = None
    assert Sh.MakeRoute() is False
    assert any("your list is empty" in m for m in _chat(lua))
    f.Hide(f)


def test_clear_list_with_mixed_rows(sh):
    lua, ns, Sh, N = sh
    Sh.AddBest("f")
    Sh.Add(KINGS, 10)
    Sh.Add(WATER, 5)
    Sh.Clear()
    assert _n(Sh.List()) == 0 and Sh.Needs() is not None and _n(Sh.Needs()) == 0


def test_the_empty_list_message_is_said_once_and_names_the_window(sh):
    lua, ns, Sh, N = sh
    Sh.MakeRoute()
    Sh.MakeRoute()
    said = [m for m in _chat(lua) if "your list is empty" in m]
    assert len(said) == 1, said
    assert "Shopping List window" in said[0] and "Options" not in said[0]


def test_a_gm_level_up_1_to_60_moves_food_and_water_to_level_60s(sh):
    lua, ns, Sh, N = sh
    lua.execute("UnitLevel = function() return 1 end")
    Sh.lastLevel, Sh.upLevel = None, None
    Sh.AddBest("d")
    Sh.AddBest("f")
    d1, f1 = _tier(Sh, "d"), _tier(Sh, "f")
    # (the event says 60; the game's UnitLevel still says 1 in it)
    Sh.LevelUp(60)
    d60, f60 = _tier(Sh, "d"), _tier(Sh, "f")
    assert d60 > d1 and f60 > f1, (d1, d60, f1, f60)
    assert d60 == _tier(Sh, "d", 60) and f60 == _tier(Sh, "f", 60)
    # (and the game catching up changes nothing)
    lua.execute("UnitLevel = function() return 60 end")
    assert _tier(Sh, "d") == d60 and Sh.Level() == 60
    # the rows' names are the level 60 items'
    e = Sh.Find("b:d")[0]
    assert str(Sh.ItemName(Sh.BestItems(e)[1])) in str(Sh.Label(e))


def test_level_10_and_level_60_differ(sh):
    lua, ns, Sh, N = sh
    assert _tier(Sh, "d", 10) < _tier(Sh, "d", 60)
    assert _tier(Sh, "f", 10) < _tier(Sh, "f", 60)


def test_a_level_the_game_wont_give_is_the_last_one_read_not_1(sh):
    lua, ns, Sh, N = sh
    lua.execute("UnitLevel = function() return 42 end")
    assert Sh.Level() == 42
    lua.execute("UnitLevel = function() return nil end")
    assert Sh.Level() == 42


# ---------------------------------------------------------------------------------------------------- item 249
@pytest.fixture
def buy(sh):
    lua, ns, Sh, N = sh
    gps = ns.settings.gps
    lua.execute("""
      AGPS_COUNTS, AGPS_MERCHANT, AGPS_BUYS, AGPS_MONEY = {}, {}, {}, 1000000
      GetItemCount = function(id) return AGPS_COUNTS[id] or 0 end
      GetMerchantNumItems = function() return #AGPS_MERCHANT end
      GetMerchantItemID = function(i) return AGPS_MERCHANT[i].id end
      GetMerchantItemMaxStack = function(i) return AGPS_MERCHANT[i].max or 20 end
      C_MerchantFrame = { GetItemInfo = function(i)
        local m = AGPS_MERCHANT[i]
        return { price = m.price, stackCount = m.stack or 1, numAvailable = -1, hasExtendedCost = false,
          isPurchasable = true }
      end }
      BuyMerchantItem = function(i, q)
        AGPS_BUYS[#AGPS_BUYS + 1] = { i, q }
        local id = AGPS_MERCHANT[i].id
        AGPS_COUNTS[id] = (AGPS_COUNTS[id] or 0) + q
      end
      GetMoney = function() return AGPS_MONEY end
    """)
    yield lua, ns, Sh, N
    for k in ("shopAutoBuy", "shopSpendPct"):
        gps[k] = ns.DEFAULTS.gps[k]
    lua.execute("""
      GetItemCount = function() return 0 end
      GetMerchantNumItems, GetMerchantItemID, GetMerchantItemMaxStack, C_MerchantFrame, BuyMerchantItem = nil, nil, nil, nil, nil
      GetMoney = nil
    """)


def _buys(lua):
    b = lua.eval("AGPS_BUYS")
    return [(int(b[i][1]), int(b[i][2])) for i in range(1, len(b) + 1)]


def test_a_bundle_bigger_than_the_need_is_bought_with_auto_buy_on(buy):
    lua, ns, Sh, N = buy
    ns.settings.gps.shopAutoBuy = True
    Sh.Add(KINGS, 10)
    lua.execute("AGPS_MERCHANT = { { id = %d, price = 25, stack = 20 } }" % KINGS)
    Sh.AutoBuy()
    assert _buys(lua) == [(1, 20)]
    chat = _chat(lua)
    assert any("bought 20" in m for m in chat), chat
    assert not any("yourself" in m for m in chat)


def test_a_bundle_bigger_than_the_need_with_auto_buy_off_says_nothing(buy):
    lua, ns, Sh, N = buy
    assert ns.settings.gps.shopAutoBuy is False
    Sh.Add(KINGS, 10)
    lua.execute("AGPS_MERCHANT = { { id = %d, price = 25, stack = 20 } }" % KINGS)
    Sh.OnEvent("MERCHANT_SHOW")
    assert _buys(lua) == [] and _chat(lua) == []


def test_a_bundle_over_the_spending_limit_says_why_plainly(buy):
    lua, ns, Sh, N = buy
    ns.settings.gps.shopAutoBuy = True
    lua.execute("AGPS_MONEY = 100")  # (50%: 50 copper; the bundle is 60)
    Sh.Add(KINGS, 10)
    lua.execute("AGPS_MERCHANT = { { id = %d, price = 60, stack = 20 } }" % KINGS)
    Sh.AutoBuy()
    assert _buys(lua) == []
    chat = _chat(lua)
    assert any("didn't buy" in m and "comes in 20" in m and "need 10" in m for m in chat), chat
    assert not any("yourself" in m for m in chat)
