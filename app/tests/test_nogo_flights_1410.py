"""No-go areas and the flights (1.4.10, #1201; Kooki3z 2026-12-08, two screenshots).

As Horde from Orgrimmar to a stop in the hills west of Brackenwall Village, with a no-go area drawn south-west of
Brackenwall: the route flew to Brackenwall and walked about 4k yd round the area to the stop, where Camp Taurajo's
flight was a short walk from it. "It picks the closest flight path first then always finds a route from that even if
another flight would be closer due to the walk around to avoid no go area." Each trip must take the flight whose whole
time, the walk round included, is best: Camp Taurajo's. The areas and stops are his, read off the screenshots.

Also NoGo.Detour, the plan's walk estimate round an area its straight line crosses (Nav's N.PlanYards).
"""

import pytest

pytest.importorskip("lupa.lua51")

from test_elite_areas import _horde, _route, horde  # noqa: E402,F401
from test_map_redraw import game  # noqa: E402,F401

ORG = (1580.0, -4400.0)  # (Orgrimmar, the Valley of Strength)
KNOWN = [22, 23, 25, 55, 77]  # (Thunder Bluff, Orgrimmar, the Crossroads, Brackenwall Village, Camp Taurajo)
TAURAJO = "Camp Taurajo, The Barrens"


def _px1(px, py):  # (the first screenshot: Camp Taurajo's and Brackenwall's flight masters at known spots)
    return (-2380.7 - (py - 207) * 3.63, -1882.7 - (px - 195) * 3.69)


def _px2(px, py):  # (the second, nearer)
    return (-2380.7 - (py - 60) * 2.893, -1882.7 - (px - 157) * 2.908)


TRIPS = {
    1: (_px1(238, 488), [c for p in [(315, 470), (445, 485), (440, 540), (410, 560), (345, 595), (275, 585), (270, 530)]
                         for c in _px1(*p)]),
    2: (_px2(308, 283), [c for p in [(310, 383), (470, 402), (478, 420), (455, 470), (430, 495), (370, 525), (300, 535),
                                     (258, 525), (265, 480), (290, 430)] for c in _px2(*p)]),
}


@pytest.fixture
def flier(horde):  # noqa: F811
    lua, ns = horde
    N, st = ns.Nav, ns.settings.gps
    st.useFlights = True
    _horde(lua, ns, 40)
    cdb = ns.CharDB()
    was = cdb.taxiNodes
    cdb.taxiNodes = lua.eval("{ [1415] = { nodes = { " + "".join(f"{{ nodeID = {n}, known = true }}," for n in KNOWN)
                             + " } } }")
    ns.Teleports.Changed()
    N.FlightsChanged()
    yield lua, ns
    ns.Router.SYNC_WALKS = True
    lua.execute("for i = #AGPS_NS.db.noGo, 1, -1 do table.remove(AGPS_NS.db.noGo, i) end")
    ns.NoGo.Changed()
    cdb.taxiNodes = was
    N.FlightsChanged()


def _add(lua, pts):
    assert lua.eval("function(c, t) return AGPS_NS.NoGo.Add(c, t) ~= nil end")(1, lua.table_from(pts))


def _rides(r):
    return [str(r.legs[i].ride[10] or r.legs[i].ride[9]) for i in range(1, len(r.legs) + 1) if r.legs[i].ride]


@pytest.mark.parametrize("trip", [1, 2])
def test_the_area_drawn_first_flies_to_camp_taurajo(flier, trip):
    lua, ns = flier
    stop, area = TRIPS[trip]
    _add(lua, area)
    r = _route(lua, ns, ORG, stop)
    assert _rides(r) == [TAURAJO], (_rides(r), round(r.totalYards), ns.Nav.lastRideCheck)
    assert r.totalYards < 2500, (round(r.totalYards), ns.Nav.lastRideCheck)  # (not 4k yd round from Brackenwall)


@pytest.mark.parametrize("trip", [1, 2])
def test_the_area_drawn_on_the_route_switches_it_to_camp_taurajo(flier, trip):
    """As in the game: the route worked out (its walks searched a little each frame), then the area drawn."""
    lua, ns = flier
    N, R = ns.Nav, ns.Router
    stop, area = TRIPS[trip]
    R.SYNC_WALKS = False
    N.Clear()
    lua.execute(f"AGPS_POS = {{ {ORG[0]}, {ORG[1]}, 1 }}")
    N.SetStops(lua.eval(f"{{ {{ x = {stop[0]}, y = {stop[1]}, cont = 1, name = 'stop' }} }}"), False, "red")
    now = lua.eval("function() return 0 end")

    def run():
        for _ in range(200):
            lua.execute("AGPS_T = AGPS_T + 0.25")
            ns.GPS.Update()
            if R.HasWork():
                R.Pump(0.05, now)
        assert N.route and not N.route.pending
        return N.route

    run()
    _add(lua, area)
    r = run()
    assert _rides(r) == [TAURAJO], (_rides(r), round(r.totalYards), N.lastRideCheck)
    assert r.totalYards < 2500, (round(r.totalYards), N.lastRideCheck)


def test_detour_round_an_area_the_line_crosses(game):  # noqa: F811
    lua, ns = game
    NG = ns.NoGo
    try:
        _add(lua, [0, 0, 100, 0, 100, 100, 0, 100])
        assert NG.Detour(1, -50, 50, 150, 50) == pytest.approx(2 * 50 * 2 ** 0.5 + 100 - 200, abs=0.5)
        assert NG.Detour(1, -50, 150, 150, 150) == 0  # (past it)
        assert NG.Detour(2, -50, 50, 150, 50) == 0  # (another continent)
        assert ns.Nav.PlanYards(1, -50, 50, 150, 50, False, None)[0] > 200 + 40  # (the plan's walk round it)
        ns.settings.gps.avoidNoGo = False
        NG.Changed()
        assert NG.Detour(1, -50, 50, 150, 50) == 0  # (not avoided)
    finally:
        ns.settings.gps.avoidNoGo = None
        lua.execute("for i = #AGPS_NS.db.noGo, 1, -1 do table.remove(AGPS_NS.db.noGo, i) end")
        NG.Changed()
