"""The Shopping list's auto buy and repair (1.4.10, ShoppingBuy.lua): off by default; in a vendor's window the player
opened, the items the list still needs by exact id, the fewest whole bundles that cover it, within the spending limit,
never an extended cost or a sold-out item, each buy said; repairs first; a vendor who repairs in the route."""
import pytest

from azerothgps.gameharness import start

WATER, ARROW, BREAD = 159, 2512, 4540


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
    gps = ns.settings.gps
    lua.execute("""
      AGPS_CHAT = {}
      DEFAULT_CHAT_FRAME = { AddMessage = function(self, s) AGPS_CHAT[#AGPS_CHAT + 1] = s end }
      AGPS_COUNTS = {}
      GetItemCount = function(id) return AGPS_COUNTS[id] or 0 end
      AGPS_MERCHANT, AGPS_BUYS, AGPS_MONEY, AGPS_REPAIRED, AGPS_DUR = {}, {}, 1000000, nil, {}
      AGPS_REPAIR_COST = 0
      GetMerchantNumItems = function() return #AGPS_MERCHANT end
      GetMerchantItemID = function(i) return AGPS_MERCHANT[i].id end
      GetMerchantItemMaxStack = function(i) return AGPS_MERCHANT[i].max or 20 end
      C_MerchantFrame = { GetItemInfo = function(i)
        local m = AGPS_MERCHANT[i]
        return { price = m.price, stackCount = m.stack or 1, numAvailable = m.avail or -1,
          hasExtendedCost = m.ext or false, isPurchasable = true }
      end }
      BuyMerchantItem = function(i, q)
        AGPS_BUYS[#AGPS_BUYS + 1] = { i, q }
        local id = AGPS_MERCHANT[i].id
        AGPS_COUNTS[id] = (AGPS_COUNTS[id] or 0) + q
      end
      GetMoney = function() return AGPS_MONEY end
      CanMerchantRepair = function() return true end
      GetRepairAllCost = function() return AGPS_REPAIR_COST, AGPS_REPAIR_COST > 0 end
      RepairAllItems = function() AGPS_REPAIRED = true; AGPS_DUR = {} end
      GetInventoryItemDurability = function(slot) local d = AGPS_DUR[slot]; if d then return d[1], d[2] end end
    """)
    yield lua, ns, Sh, N
    for k in ("shopAutoBuy", "shopRepair", "shopSpendPct"):
        gps[k] = ns.DEFAULTS.gps[k]
    lua.execute("""
      GetItemCount = function() return 0 end
      GetMerchantNumItems, GetMerchantItemID, GetMerchantItemMaxStack, C_MerchantFrame, BuyMerchantItem = nil, nil, nil, nil, nil
      GetMoney, CanMerchantRepair, GetRepairAllCost, RepairAllItems, GetInventoryItemDurability = nil, nil, nil, nil, nil
    """)
    Sh.Clear()
    N.Clear()


def _sell(lua, *items):
    """Each (id, price, stack, extra lua fields) on the vendor's list."""
    rows = []
    for it in items:
        id_, price = it[0], it[1]
        stack = it[2] if len(it) > 2 else 1
        extra = it[3] if len(it) > 3 else ""
        rows.append("{ id = %d, price = %d, stack = %d%s }" % (id_, price, stack, (", " + extra) if extra else ""))
    lua.execute("AGPS_MERCHANT = { %s }" % ", ".join(rows))


def _buys(lua):
    b = lua.eval("AGPS_BUYS")
    return [(int(b[i][1]), int(b[i][2])) for i in range(1, len(b) + 1)]


def _chat(lua):
    c = lua.eval("AGPS_CHAT")
    return [str(c[i]) for i in range(1, len(c) + 1)]


def _have(lua, item, n):
    lua.execute("AGPS_COUNTS[%d] = %d" % (item, n))


def test_auto_buy_is_off_by_default(sh):
    lua, ns, Sh, N = sh
    assert ns.DEFAULTS.gps.shopAutoBuy is False and ns.DEFAULTS.gps.shopRepair is False
    assert ns.DEFAULTS.gps.shopSpendPct == 50
    assert ns.settings.gps.shopAutoBuy is False
    Sh.Add(WATER, 5)
    _sell(lua, (WATER, 25))
    Sh.OnEvent("MERCHANT_SHOW")
    assert _buys(lua) == [] and Sh.AutoBuy() is False


def test_five_wanted_three_owned_buys_two(sh):
    lua, ns, Sh, N = sh
    ns.settings.gps.shopAutoBuy = True
    Sh.Add(WATER, 5)
    _have(lua, WATER, 3)
    _sell(lua, (BREAD, 25), (WATER, 25))
    Sh.OnEvent("MERCHANT_SHOW")
    assert _buys(lua) == [(2, 2)]  # (the vendor's second item, 2 of it; not the bread, not on the list)
    assert Sh.Need(Sh.List()[1]) == 0
    assert any("bought 2 Refreshing Spring Water" in m for m in _chat(lua))
    # opened again: nothing more to buy
    Sh.OnEvent("MERCHANT_SHOW")
    assert _buys(lua) == [(2, 2)]


def test_whole_bundles_the_fewest_that_cover_the_need(sh):
    lua, ns, Sh, N = sh
    ns.settings.gps.shopAutoBuy = True
    Sh.Add(ARROW, 1000)
    _have(lua, ARROW, 300)
    _sell(lua, (ARROW, 10, 200, "max = 400"))
    Sh.AutoBuy()
    buys = _buys(lua)
    # (700 needed: 4 bundles of 200, the fewest that cover it, item 249; was 3, leaving 100 short)
    assert sum(q for _, q in buys) == 800
    assert all(q % 200 == 0 and q <= 400 for _, q in buys)  # (each call whole bundles, at most a stack)
    # enough now: nothing more, nothing said about bundles
    lua.execute("AGPS_BUYS = {}")
    Sh.AutoBuy()
    assert _buys(lua) == [] and not any("at a time" in m or "yourself" in m for m in _chat(lua))


def test_never_an_extended_cost_or_sold_out_item(sh):
    lua, ns, Sh, N = sh
    ns.settings.gps.shopAutoBuy = True
    Sh.Add(WATER, 5)
    Sh.Add(BREAD, 5)
    _sell(lua, (WATER, 25, 1, "ext = true"), (BREAD, 25, 1, "avail = 0"))
    Sh.AutoBuy()
    assert _buys(lua) == []


def test_the_spending_limit(sh):
    lua, ns, Sh, N = sh
    ns.settings.gps.shopAutoBuy = True
    lua.execute("AGPS_MONEY = 100")  # (50% of it: 50 copper, two waters at 25)
    Sh.Add(WATER, 5)
    _sell(lua, (WATER, 25))
    Sh.AutoBuy()
    assert _buys(lua) == [(1, 2)]
    assert any("over your spending limit" in m for m in _chat(lua))
    # none affordable at all
    lua.execute("AGPS_BUYS = {}; AGPS_MONEY = 40")
    Sh.AutoBuy()
    assert _buys(lua) == []


def test_repairs_first_within_the_limit(sh):
    lua, ns, Sh, N = sh
    ns.settings.gps.shopAutoBuy = True
    ns.settings.gps.shopRepair = True
    lua.execute("AGPS_MONEY = 1000; AGPS_REPAIR_COST = 450; AGPS_DUR = { [5] = { 10, 100 } }")
    Sh.Add(WATER, 5)
    _sell(lua, (WATER, 25))
    Sh.AutoBuy()
    assert lua.eval("AGPS_REPAIRED") is True
    assert _buys(lua) == [(1, 2)]  # (500 to spend, 450 on repairs: two waters)
    assert any("repaired your gear" in m for m in _chat(lua))
    # repairs over the limit: not repaired
    lua.execute("AGPS_REPAIRED = nil; AGPS_REPAIR_COST = 900; AGPS_BUYS = {}")
    Sh.AutoBuy()
    assert lua.eval("AGPS_REPAIRED") is None


def test_no_repair_with_the_option_off(sh):
    lua, ns, Sh, N = sh
    ns.settings.gps.shopAutoBuy = True
    lua.execute("AGPS_REPAIR_COST = 100; AGPS_DUR = { [5] = { 10, 100 } }")
    Sh.AutoBuy()
    assert lua.eval("AGPS_REPAIRED") is None


def test_worn_gear_puts_a_vendor_who_repairs_in_the_route(sh):
    lua, ns, Sh, N = sh
    ns.settings.gps.shopRepair = True
    assert Sh.NeedsRepair() is False
    lua.execute("AGPS_DUR = { [5] = { 70, 100 } }")
    assert Sh.NeedsRepair() is True
    assert Sh.MakeRoute() is True  # (nothing on the list: the repair alone)
    assert len(N.stops) == 1
    d = N.stops[1]
    assert d.shop.repair is True and Sh.Repairs(d.npcId)
    assert Sh.HoldStop(d, True) is False  # (there, still worn)
    lua.execute("AGPS_DUR = {}")
    assert Sh.HoldStop(d, False) is True
    # with the option off: no repair stop
    N.Clear()
    ns.settings.gps.shopRepair = False
    lua.execute("AGPS_DUR = { [5] = { 70, 100 } }")
    assert Sh.MakeRoute() is False and len(N.stops) == 0


def test_a_vendors_stop_is_done_once_auto_buy_bought_it(sh):
    lua, ns, Sh, N = sh
    ns.settings.gps.shopAutoBuy = True
    Sh.Add(WATER, 5)
    Sh.MakeRoute()
    d = N.dest
    lua.execute("AGPS_POS[1], AGPS_POS[2] = %f, %f" % (d.x, d.y))
    assert Sh.HoldStop(d, True) is False
    _sell(lua, (WATER, 25))
    Sh.OnEvent("MERCHANT_SHOW")
    assert Sh.HoldStop(d, False) is True
    lua.execute("AGPS_POS[1], AGPS_POS[2] = 2254.0, 293.0")
