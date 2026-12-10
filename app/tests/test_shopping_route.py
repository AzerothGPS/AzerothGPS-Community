"""The Shopping list's route (1.4.10, ShoppingRoute.lua): the vendors for what's missing, the fewest and nearest of the
player's faction or neutral, none in the other faction's towns; their stops wait until what they're for is bought."""
import pytest

from azerothgps.gameharness import start

WATER, ARROW, BREAD, PICK = 159, 2512, 4540, 2901  # (Refreshing Spring Water, Rough Arrow, Tough Hunk of Bread, Mining Pick)
WINTERS = 2134  # Mrs. Winters, Brill: water and arrows both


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
      AGPS_COUNTS = {}
      GetItemCount = function(id) return AGPS_COUNTS[id] or 0 end
      AGPS_SHOP_HTN = AGPS_NS.Router.HostileTownsNear
    """)
    yield lua, ns, Sh, N
    lua.execute("""
      GetItemCount = function() return 0 end
      AGPS_NS.Router.HostileTownsNear = AGPS_SHOP_HTN
      AGPS_NS.CharDB().faction = 'Horde'
      AGPS_POS[1], AGPS_POS[2], AGPS_POS[3] = 2254.0, 293.0, 0
    """)
    Sh.Clear()
    N.Clear()


def _stops(N):
    out = []
    for i in range(1, len(N.stops) + 1):
        d = N.stops[i]
        keys = sorted(str(d.shop["keys"][j]) for j in range(1, len(d.shop["keys"]) + 1)) if d.shop else None
        out.append((d.npcId, keys))
    return out


def _chat(lua):
    c = lua.eval("AGPS_CHAT")
    return [str(c[i]) for i in range(1, len(c) + 1)]


def _have(lua, item, n):
    lua.execute("AGPS_COUNTS[%d] = %d" % (item, n))


def test_a_route_to_the_vendors_for_what_is_missing(sh):
    lua, ns, Sh, N = sh
    for item, want in ((WATER, 20), (ARROW, 200), (BREAD, 10), (PICK, 1)):
        Sh.Add(item, want)
    _have(lua, PICK, 1)  # (the pick in the bags already: no stop for it)
    assert Sh.MakeRoute() is True
    stops = _stops(N)
    keys = sorted(k for _, ks in stops for k in ks)
    # (in Brill: its vendors only, item 250; the bread isn't sold there: a red line on its row, not a stop)
    assert keys == ["i:%d" % i for i in sorted((WATER, ARROW))], stops
    # one vendor for both water and arrows (Mrs. Winters, Brill), not two
    assert (WINTERS, sorted(["i:%d" % ARROW, "i:%d" % WATER])) in stops
    assert len(stops) == 1
    assert Sh.ElsewhereText("i:%d" % BREAD) is not None
    # every one of the player's faction or neutral, on this continent, each selling what its stop is for
    idx = ns.GPS.VendorIndex()
    for i in range(1, len(N.stops) + 1):
        d = N.stops[i]
        assert d.cont == 0 and d.z is not None and str(d.tex) == str(Sh.ICON)
        for k in d.shop["keys"].values():
            sellers = idx.sellers[int(str(k)[2:])]
            assert any(str(s) == str(d.npcId) for s in sellers.values())
        assert Sh.SellerOk(d.npcId)
    assert any("route to 1 vendor for 2 items" in m for m in _chat(lua))
    # the quick button's on: clicked again, the vendors' stops go
    t = next(t for t in ns.GPS.QUICK.values() if str(t.id) == "shopList")
    assert t.isOn() is True
    Sh.RouteClick()
    assert len(N.stops) == 0 and t.isOn() is False


def test_the_route_already_set_stays_after_the_vendors(sh):
    lua, ns, Sh, N = sh
    N.SetStops(lua.eval("{ { x = 1800.0, y = 1600.0, cont = 0, name = 'Deathknell' } }"))
    Sh.Add(WATER, 20)
    assert Sh.MakeRoute() is True
    names = [str(N.stops[i].name) for i in range(1, len(N.stops) + 1)]
    assert "Deathknell" in names and len(names) == 2
    Sh.RouteOff()
    assert [str(N.stops[i].name) for i in range(1, len(N.stops) + 1)] == ["Deathknell"]


def test_nothing_missing_or_an_empty_list_makes_no_route(sh):
    lua, ns, Sh, N = sh
    assert Sh.MakeRoute() is False and len(N.stops) == 0
    assert any("your list is empty" in m for m in _chat(lua))
    Sh.Add(WATER, 5)
    _have(lua, WATER, 5)
    assert Sh.MakeRoute() is False and len(N.stops) == 0
    assert any("you have everything" in m for m in _chat(lua))


def test_another_factions_vendor_is_never_picked(sh):
    lua, ns, Sh, N = sh
    lua.execute("AGPS_NS.CharDB().faction = 'Alliance'")
    Sh.Add(WATER, 20)
    # (the vendors picked, not the route: an Alliance character's nearest is in a zone too high, asked about first)
    picked, missing, _ = Sh.PickVendors(Sh.Needs(), 2254.0, 293.0, 0)
    assert len(picked) == 1 and len(missing) == 0
    npc = picked[1].spot.npcId
    assert npc != WINTERS and Sh.SellerOk(npc)  # (Mrs. Winters is Horde's)


def test_a_vendor_in_a_town_hostile_to_the_player_is_left_out(sh):
    lua, ns, Sh, N = sh
    # (Brill's guards made hostile to the player: its vendors left out, one further off picked)
    lua.execute("""
      AGPS_NS.Router.HostileTownsNear = function(cont, side, x, y)
        if (x - 2254) ^ 2 + (y - 293) ^ 2 < 200 ^ 2 then return { [1] = true } end
        return nil
      end
    """)
    Sh.Add(WATER, 20)
    # (the vendors picked over the continent, not only the town's: item 250's in-town rule left out here)
    picked, missing, _ = Sh.PickVendors(Sh.Needs(), 2254.0, 293.0, 0)
    s = picked[1].spot
    assert len(missing) == 0 and (s.x - 2254) ** 2 + (s.y - 293) ** 2 >= 200 ** 2


def test_an_item_no_vendor_sells_is_said(sh):
    lua, ns, Sh, N = sh
    Sh.Add(19019, 1)  # (Thunderfury: no vendor)
    Sh.Add(WATER, 20)
    assert Sh.MakeRoute() is True
    assert len(N.stops) == 1
    assert any("no vendor on this continent sells" in m for m in _chat(lua))


def test_a_vendors_stop_waits_until_its_items_are_bought(sh):
    lua, ns, Sh, N = sh
    Sh.Add(WATER, 20)
    Sh.Add(ARROW, 200)
    Sh.MakeRoute()
    d = N.stops[1]
    assert Sh.HoldStop(d, False) is False  # (not there yet)
    lua.execute("AGPS_POS[1], AGPS_POS[2] = %f, %f" % (d.x, d.y))
    assert Sh.HoldStop(d, True) is False  # (there: water and arrows still to buy)
    _have(lua, WATER, 20)
    assert Sh.HoldStop(d, False) is False  # (arrows still)
    _have(lua, ARROW, 200)
    assert Sh.HoldStop(d, False) is True


def test_a_vendors_window_opened_and_shut_is_done_there(sh):
    lua, ns, Sh, N = sh
    Sh.Add(WATER, 20)
    Sh.MakeRoute()
    d = N.dest
    lua.execute("AGPS_POS[1], AGPS_POS[2] = %f, %f" % (d.x, d.y))
    Sh.OnEvent("MERCHANT_SHOW")
    assert Sh.HoldStop(d, False) is False
    Sh.OnEvent("MERCHANT_CLOSED")
    assert Sh.HoldStop(d, False) is True


def test_walking_off_a_reached_vendor_moves_on(sh):
    lua, ns, Sh, N = sh
    Sh.Add(WATER, 20)
    Sh.MakeRoute()
    d = N.dest
    lua.execute("AGPS_POS[1], AGPS_POS[2] = %f, %f" % (d.x, d.y))
    assert Sh.HoldStop(d, True) is False
    lua.execute("AGPS_POS[1] = %f" % (d.x + Sh.LEAVE_YD + 5))
    assert Sh.HoldStop(d, False) is True


def test_a_vendor_not_reached_goes_when_its_items_are_bought_elsewhere(sh):
    lua, ns, Sh, N = sh
    Sh.Add(WATER, 20)
    Sh.Add(PICK, 1)
    Sh.MakeRoute()
    assert len(N.stops) == 2
    _have(lua, PICK, 1)
    Sh.BagsChanged()
    assert _stops(N) == [(WINTERS, ["i:%d" % WATER])]


def test_the_stop_keeps_its_shop_through_nav(sh):
    lua, ns, Sh, N = sh
    Sh.Add(WATER, 20)
    Sh.MakeRoute()
    # (Nav's copy of a stop, saved and set again: its `shop` kept)
    N.SetStops(N.stops, False)
    assert N.stops[1].shop is not None
