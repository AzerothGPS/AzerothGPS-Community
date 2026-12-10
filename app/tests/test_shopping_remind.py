"""The Shopping list's leaving-town reminder (1.4.10, ShoppingRemind.lua): in town, a route out of town and the list
missing something: a row in the directions with Shop First; not with the option off, nothing missing, the vendors'
stops in the route already, or the whole route in town."""
import pytest

from azerothgps.gameharness import start

WATER = 159
WILDS = "{ x = 2600.0, y = 800.0, cont = 0, name = 'Tirisfal wilds' }"  # (out of Brill: no guards, no grid)
IN_TOWN = "{ x = 2260.0, y = 276.0, cont = 0, name = 'Brill' }"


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
      AGPS_COUNTS = {}
      GetItemCount = function(id) return AGPS_COUNTS[id] or 0 end
      AGPS_CHAT = {}
      DEFAULT_CHAT_FRAME = { AddMessage = function(self, s) AGPS_CHAT[#AGPS_CHAT + 1] = s end }
    """)
    Sh.Tick()
    assert Sh.InTown() is True  # (the harness's player: in Brill)
    yield lua, ns, Sh, N
    ns.settings.gps.shopReminder = True
    lua.execute("GetItemCount = function() return 0 end")
    Sh.Clear()
    N.Clear()
    Sh.UpdateReminder()


def _rows(ns):
    G = ns.GPS
    panel = G.navText.GetParent(G.navText)
    G.LayoutGroupRows(panel, G.navText, True)
    return [r for r in (G.groupRows or {}).values() if r._shown]


def test_the_reminder_is_on_by_default(sh):
    lua, ns, Sh, N = sh
    assert ns.DEFAULTS.gps.shopReminder is True


def test_a_route_leaving_town_with_the_list_short_reminds(sh):
    lua, ns, Sh, N = sh
    Sh.Add(WATER, 20)
    N.SetStops(lua.eval("{ %s }" % WILDS))
    Sh.Tick()
    assert Sh.reminder == 1
    rows = _rows(ns)
    assert len(rows) == 1
    row = rows[0]
    assert "Leaving town:" in str(row.text._text) and "1 missing" in str(row.text._text)
    assert str(row.button.label._text) == "Shop First"
    # Shop First: the vendors' stops in, the route's own after; the reminder gone
    row.button._scripts.OnClick(row.button)
    assert Sh.RouteOn() is True
    assert any(str(N.stops[i].name) == "Tirisfal wilds" for i in range(1, len(N.stops) + 1))
    assert Sh.reminder is None and _rows(ns) == []


def test_no_reminder_when_nothing_is_missing(sh):
    lua, ns, Sh, N = sh
    Sh.Add(WATER, 20)
    lua.execute("AGPS_COUNTS[%d] = 20" % WATER)
    N.SetStops(lua.eval("{ %s }" % WILDS))
    Sh.Tick()
    assert Sh.reminder is None and _rows(ns) == []
    # bought down below the amount: it comes when the bags change
    lua.execute("AGPS_COUNTS[%d] = 5" % WATER)
    Sh.BagsChanged()
    assert Sh.reminder == 1


def test_no_reminder_for_a_route_inside_town(sh):
    lua, ns, Sh, N = sh
    Sh.Add(WATER, 20)
    N.SetStops(lua.eval("{ %s }" % IN_TOWN))
    Sh.Tick()
    assert Sh.reminder is None


def test_no_reminder_out_of_town_or_with_the_option_off(sh):
    lua, ns, Sh, N = sh
    Sh.Add(WATER, 20)
    N.SetStops(lua.eval("{ %s }" % WILDS))
    ns.settings.gps.shopReminder = False
    Sh.Tick()
    assert Sh.reminder is None
    ns.settings.gps.shopReminder = True
    Sh.inTown = False
    assert Sh.UpdateReminder() is False and Sh.reminder is None
    Sh.inTown = True
    Sh.UpdateReminder()
    assert Sh.reminder == 1


def test_another_continent_is_leaving_town(sh):
    lua, ns, Sh, N = sh
    Sh.Add(WATER, 20)
    N.SetStops(lua.eval("{ { x = 1000.0, y = -4400.0, cont = 1, name = 'Orgrimmar' } }"))
    Sh.Tick()
    assert Sh.reminder == 1
