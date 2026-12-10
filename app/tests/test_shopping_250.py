"""Route to Vendors stays in the town the player is in (item 250, Kooki3z 2026-12-09: from Stormwind it flew north to a
vendor in another zone for one item). An item no vendor there sells stays on the list with a red line under it ("Only
sold at ...: not in this route"), clicked: Route There, a trip of its own. Nothing on the list sold there: said, no
route."""
import pytest

from azerothgps.gameharness import start

WATER, ARROW, BREAD = 159, 2512, 4540
BRILL = (2254.0, 293.0)
STORMWIND = (-8833.0, 622.0)  # (the Trade District)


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
    """)
    Sh.said = None
    yield lua, ns, Sh, N
    lua.execute("""
      GetItemCount = function() return 0 end
      AGPS_NS.CharDB().faction = 'Horde'
      AGPS_POS[1], AGPS_POS[2], AGPS_POS[3] = 2254.0, 293.0, 0
    """)
    Sh.Clear()
    N.Clear()
    w = Sh.window
    if w is not None:
        w.Hide(w)


def _chat(lua):
    c = lua.eval("AGPS_CHAT")
    return [str(c[i]) for i in range(1, len(c) + 1)]


def _key(r):
    return r[0] if isinstance(r, tuple) else r


def _town(Sh, d):
    return _key(Sh.TownAt(d.cont, d.x, d.y))


def test_brill_only_brills_vendors_and_a_red_line_for_the_rest(sh):
    lua, ns, Sh, N = sh
    here = _key(Sh.TownAt(0, *BRILL))
    assert here is not None
    Sh.Add(WATER, 20)
    Sh.Add(BREAD, 10)  # (not sold in Brill)
    assert Sh.MakeRoute() is True
    assert len(N.stops) >= 1
    for i in range(1, len(N.stops) + 1):
        d = N.stops[i]
        assert _town(Sh, d) == here, (d.name, d.x, d.y)
    note = Sh.ElsewhereText("i:%d" % BREAD)
    assert note and note.startswith("Only sold") and "not in this route" in note
    assert Sh.ElsewhereText("i:%d" % WATER) is None
    assert not any("no vendor on this continent" in m for m in _chat(lua))
    # the window's row shows it in red, under the name
    Sh.ShowWindow()
    rows = [Sh.ui.rows[i] for i in range(1, len(Sh.ui.rows) + 1)]
    bread = [r for r in rows if r.key == "i:%d" % BREAD][0]
    water = [r for r in rows if r.key == "i:%d" % WATER][0]
    assert bread.notice._shown and "Only sold" in str(bread.notice.text._text)
    assert not water.notice._shown


def test_nothing_sold_in_this_town_no_route_and_said(sh):
    lua, ns, Sh, N = sh
    Sh.Add(BREAD, 10)
    assert Sh.MakeRoute() is False
    assert len(N.stops) == 0
    chat = _chat(lua)
    assert any("nothing on your list is sold in" in m for m in chat), chat
    Sh.ShowWindow()
    assert "Nothing on your list is sold in" in str(Sh.ui.more._text)
    # (the list changed: the note goes)
    Sh.Add(WATER, 5)
    assert str(Sh.ui.more._text) == "" or "Nothing" not in str(Sh.ui.more._text)


def test_route_there_is_a_trip_of_its_own(sh):
    lua, ns, Sh, N = sh
    Sh.Add(WATER, 20)
    Sh.Add(BREAD, 10)
    Sh.MakeRoute()
    assert Sh.RouteThere("i:%d" % BREAD) is True
    assert len(N.stops) == 1
    d = N.stops[1]
    assert list(d.shop["keys"].values()) == ["i:%d" % BREAD]
    assert _town(Sh, d) != _key(Sh.TownAt(0, *BRILL))
    # clicking the red line does it too
    N.Clear()
    Sh.ShowWindow()
    Sh.RefreshPage()
    row = [Sh.ui.rows[i] for i in range(1, len(Sh.ui.rows) + 1) if Sh.ui.rows[i].key == "i:%d" % BREAD][0]
    row.notice._scripts.OnClick(row.notice, "LeftButton")
    assert len(N.stops) == 1


def test_stormwind_stays_in_stormwind(sh):
    lua, ns, Sh, N = sh
    lua.execute("AGPS_NS.CharDB().faction = 'Alliance'; AGPS_POS[1], AGPS_POS[2], AGPS_POS[3] = %f, %f, 0" % STORMWIND)
    here = _key(Sh.TownAt(0, *STORMWIND))
    assert here is not None and str(here).startswith("cap:"), here
    Sh.Add(WATER, 20)
    Sh.Add(ARROW, 200)
    Sh.MakeRoute()
    assert len(N.stops) >= 1
    for i in range(1, len(N.stops) + 1):
        d = N.stops[i]
        assert _town(Sh, d) == here, (d.name, d.x, d.y)
