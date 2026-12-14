"""1.4.12 perf sweep: a redraw on a flight doesn't make the flight masters' table again.

On a flight the route is the flight to its landing, then on from there (Nav's FlyingRoute). Each redraw asked for the
landing's flight master and the flight's time by name and node (MasterNamed, FlightSeconds, FlightLeft): each of those
made the whole table of flight masters again (Masters: every point of interest of every continent read, each master's
name asked of the game's), five or six times a redraw, two or three redraws' worth of route a redraw. On the slow
client's clock (test_frame_budget's) that was about two thirds of every redraw for the whole flight: about 19 ms a
redraw flying, against 8 ms walking, with Kooki3z's settings. Now the table is made once, again only when the points of
interest or the game's names for the masters change.

On the slow client's instruction clock, with the tests' settings: the worst redraw on a flight stays under REDRAW_MS
(main: 12.2 ms, now 8.9) and the route asked for in it under ROUTE_MS (main: 1.9 ms, now 0.3)."""

import pytest

from test_flight_info_no_route import TARREN_MILL, UNDERCITY, _board, _session, _tick
from test_frame_budget import VM_HOOK, VM_PER_MS, _VM_CLOCK

REDRAW_MS = 10.5
ROUTE_MS = 1.0
BRILL = (2270.0, 250.0)  # (on from Undercity's landing)


def _flying():
    lua, ns, masters = _session("Horde", [TARREN_MILL, UNDERCITY])
    x, y = _board(lua, ns, masters, TARREN_MILL, 2, BRILL)
    _tick(lua, ns, 6)  # (the way on from the landing worked out: the tests' at once)
    return lua, ns, masters, x, y


def _worst_flying_redraw(lua, ns, masters, x, y, n=30):
    _, ux, uy = masters[UNDERCITY]
    R = ns.Router
    # (the game's way: the route's background checks queued for the background's slices, not run in the redraw; the
    # hostile towns' look again, N.CheckHostileRoute, every few seconds)
    R.WARM, R.SYNC_WALKS = True, False
    undo = lua.eval(_VM_CLOCK)(VM_PER_MS, VM_HOOK)
    try:
        clock = lua.eval("function() return debugprofilestop() end")
        # (the route asked for in the redraw: N.Route's own time, its worst call)
        lua.execute("""
          AGPS_ROUTE_WORST = 0
          local N = AGPS_NS.Nav
          AGPS_ROUTE_WAS = N.Route
          N.Route = function(...)
            local a = debugprofilestop()
            local r = AGPS_ROUTE_WAS(...)
            AGPS_ROUTE_WORST = math.max(AGPS_ROUTE_WORST, debugprofilestop() - a)
            return r
          end
        """)
        worst = 0.0
        for i in range(n):
            f = (i + 1) / (n * 3)
            lua.execute(f"AGPS_POS = {{ {x + (ux - x) * f}, {y + (uy - y) * f}, 0 }}; AGPS_T = AGPS_T + 0.2; "
                        "AGPS_ST = AGPS_ST + 0.2")
            a = clock()
            ns.GPS.Update()
            worst = max(worst, clock() - a)
        return worst, float(lua.eval("AGPS_ROUTE_WORST"))
    finally:
        lua.execute("AGPS_NS.Nav.Route = AGPS_ROUTE_WAS or AGPS_NS.Nav.Route")
        undo()
        R.WARM, R.SYNC_WALKS = False, True


def test_a_redraw_on_a_flight_is_cheap():
    pytest.importorskip("lupa.lua51")
    lua, ns, masters, x, y = _flying()
    r = ns.Nav.route
    assert r is not None and r.flying is not None, "not flying"
    worst, route = _worst_flying_redraw(lua, ns, masters, x, y)
    print(f"worst redraw on the flight: {worst:.1f} ms, the route in it {route:.2f} ms")
    assert route < ROUTE_MS, f"the flight's route took {route:.1f} ms in a redraw on the slow client"
    assert worst < REDRAW_MS, f"a redraw on the flight ran {worst:.1f} ms on the slow client"


def test_the_flight_masters_table_is_made_once_a_flight():
    pytest.importorskip("lupa.lua51")
    lua, ns, masters, x, y = _flying()
    lua.execute("""
      AGPS_TAXI_ASKED = 0
      local tn = AGPS_NS.TaxiName
      AGPS_NS.TaxiName = function(...) AGPS_TAXI_ASKED = AGPS_TAXI_ASKED + 1 return tn(...) end
    """)
    _tick(lua, ns, 10)
    assert lua.eval("AGPS_TAXI_ASKED") == 0, "the flight masters' names asked again on every redraw"
    # (the game's names for them changed: made again, once, with the new name)
    node = masters[UNDERCITY][0]
    cdb = ns.CharDB()
    cdb.taxiNodes = lua.eval(f"{{ [1415] = {{ nodes = {{ {{ nodeID = {node}, known = true, name = 'Undercity, Tirisfal' }} }} }} }}")
    ns.TaxiNamesChanged()
    _tick(lua, ns, 4)
    assert 0 < lua.eval("AGPS_TAXI_ASKED") <= 3 * len(masters), "not made again once for the new names"
    r = ns.Nav.route
    assert r is not None and r.flying is not None and str(r.flying.to) == UNDERCITY
