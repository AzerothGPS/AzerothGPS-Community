"""1.4.5: Highperch in Thousand Needles (Kooki3z on 1.4.4, a level 30 on the wyvern plateau in the
northwest: "this area seems confused on routing, never resolves fix for 1.4.5"). The plateau's only way up from the
canyon, the slope he drew from the north-east (15.0, 32.0) onto the plateau's east side (13.5, 33.9), was missing from
the world grid: the mesh left the slope empty (faces up to 49.5 degrees in the client's terrain, every one walkable, no
rock on it), the grid had only a 32 yd drop down beside it, so the plateau was an island from below. A walk up to it
searched the grid's whole budget, then tile to tile, then the way through the guards: "Working out the route..." and the
faded line for minutes, again once the stop's "unreached" ran out. The slope is in the grid now (overrides/roads_1.geojson's
hand road with the terrain's heights, its links spliced into AzerothGPS_WG1_4_5 as worldbake.mark_recorded makes them).

And a route a stand-in for good, whatever the cause (Nav.StandInGivenUp): after STAND_IN_MAX_SECONDS the faded line
isn't drawn and the directions say "No way found yet".

Spots: zone % in Thousand Needles to world yards by Data/Maps.lua's bounds; world routing and the city grid on."""

import math

import pytest

from test_common_trips_settle import NODE_BUDGET, settle
from test_map_redraw import game  # noqa: F401

BOUNDS = (-6900.00, -4833.33, -3966.67, -433.33)  # (Thousand Needles, Data/Maps.lua)


def pct(px, py):
    x0, y0, x1, y1 = BOUNDS
    return x1 - py / 100 * (x1 - x0), y1 - px / 100 * (y1 - y0)


PLATEAU = pct(10.8, 32.2)  # (the player, on the plateau by the wyverns' nests)
STOP = pct(13.4, 38.8)  # (his stop at the plateau's south-east edge)
CANYON = pct(15.5, 30.0)  # (the canyon floor north-east, the foot of his line)
SLOPE = [pct(14.4, 32.4), pct(14.1, 32.9), pct(14.1, 33.4)]  # (up the slope, 40 to 15 yd under the plateau)
TICKS = 200  # (frames worked: these settle in under 20, the canyon's took 2,000 and more before)


def _on(game):  # noqa: F811
    lua, ns = game
    st, WG, CG = ns.settings.gps, ns.WorldGrid, ns.CityGrid
    saved = (st.worldGrid, st.cityGrid)
    st.worldGrid, st.cityGrid = True, True
    WG.Set(True)
    CG.Set(True)
    lua.execute("AGPS_UFG = UnitFactionGroup")
    return saved


def _off(game, saved):  # noqa: F811
    lua, ns = game
    st = ns.settings.gps
    lua.execute("UnitFactionGroup = AGPS_UFG; AGPS_LEVEL = nil")
    st.worldGrid, st.cityGrid = saved
    ns.WorldGrid.Set(bool(saved[0]))
    ns.CityGrid.Set(bool(saved[1]))
    ns.Nav.Clear()


def _pts(r):
    p = r.pts
    return [(p[i], p[i + 1]) for i in range(1, len(p), 2)]


def _near(pts, spot, yd):
    for (ax, ay), (bx, by) in zip(pts, pts[1:]):
        dx, dy = bx - ax, by - ay
        t = 0.0 if dx == dy == 0 else max(0.0, min(1.0, ((spot[0] - ax) * dx + (spot[1] - ay) * dy) / (dx * dx + dy * dy)))
        if math.dist((ax + dx * t, ay + dy * t), spot) <= yd:
            return True
    return False


def _settled(game, side, a, b):  # noqa: F811
    import test_common_trips_settle as T
    lua, ns = game
    was = T.MAX_TICKS
    T.MAX_TICKS = TICKS
    try:
        lua.execute("AGPS_LEVEL = 30")
        ticks, nodes, r = settle(lua, ns, side, 1, a, b)
    finally:
        T.MAX_TICKS = was
    return ticks, nodes, r


@pytest.mark.parametrize("side", ["Horde", "Alliance"])
@pytest.mark.parametrize("name,a,b", [("canyon-plateau", CANYON, PLATEAU), ("canyon-stop", CANYON, STOP)],
                         ids=["canyon-plateau", "canyon-stop"])
def test_from_the_canyon_the_route_settles_up_the_slope(game, side, name, a, b):  # noqa: F811
    saved = _on(game)
    try:
        ticks, nodes, r = _settled(game, side, a, b)
        assert ticks is not None, f"{name}: never settled ({nodes} nodes)"
        assert nodes <= NODE_BUDGET, (name, nodes)
        assert not r.noWay, name
        pts = _pts(r)
        for spot in SLOPE:
            assert _near(pts, spot, 15), (name, spot, pts)
        assert r.totalYards < 600, (name, r.totalYards)
    finally:
        _off(game, saved)


@pytest.mark.parametrize("name,a,b", [("plateau-stop", PLATEAU, STOP), ("stop-plateau", STOP, PLATEAU),
                                      ("plateau-canyon", PLATEAU, CANYON)],
                         ids=["plateau-stop", "stop-plateau", "plateau-canyon"])
def test_on_the_plateau_the_route_settles(game, name, a, b):  # noqa: F811
    """His own trip, the plateau to his stop (and back, and down to the canyon): on the plateau, never over the rock
    spine east of it (up 95 yd, down 92: the stand-in he saw) nor down into the canyon and back."""
    saved = _on(game)
    try:
        ticks, nodes, r = _settled(game, "Horde", a, b)
        assert ticks is not None, f"{name}: never settled ({nodes} nodes)"
        assert nodes <= NODE_BUDGET, (name, nodes)
        assert not r.noWay, name
        if name != "plateau-canyon":
            assert r.totalYards < 300, (name, r.totalYards)
    finally:
        _off(game, saved)


def test_a_route_that_never_lands_says_no_way_found_yet(game):  # noqa: F811
    """Every grid search never ending (WorldGrid.Search yields for good): "Working out the route..." and the faded
    line until Nav.STAND_IN_MAX_SECONDS, then "No way found yet" and no line drawn for it; a route that lands after is
    shown again."""
    lua, ns = game
    R, N, WG, G = ns.Router, ns.Nav, ns.WorldGrid, ns.GPS
    saved = _on(game)
    now = lua.eval("function() return os.clock() * 1000 end")
    lua.execute("AGPS_WS = AGPS_NS.WorldGrid.Search; AGPS_NS.WorldGrid.Search = function() "
                "while true do coroutine.yield() end end")
    try:
        lua.execute("AGPS_LEVEL = 30; UnitFactionGroup = function() return 'Horde' end")
        ns.CharDB().faction = "Horde"
        WG.routes, WG.order, WG.targets = lua.table(), lua.table(), lua.table()
        WG.failed, WG.failOrder = lua.table(), lua.table()
        R.Reset()
        R.SYNC_WALKS = False
        N.Clear()
        t0 = 5000.0
        lua.execute(f"AGPS_T = {t0}; AGPS_POS = {{ {CANYON[0]}, {CANYON[1]}, 1 }}")
        N.SetStops(lua.eval(f"{{ {{ x = {PLATEAU[0]}, y = {PLATEAU[1]}, cont = 1, name = 'stop' }} }}"), False, "red")

        def frame(t):
            lua.execute(f"AGPS_T = {t}")
            text = N.Status(CANYON[0], CANYON[1], 1)
            t1 = now()
            while R.HasWork() and now() - t1 < 1:
                res = R.Pump(now() + 1, now)
                done, fixed = res if isinstance(res, tuple) else (res, None)
                if done:
                    N.SearchDone(fixed)
            G.Update()
            segs, n = G.DrawnSegs()
            route = sum(1 for i in range(1, n + 1) if segs[i][8])
            return text, route

        limit = N.STAND_IN_MAX_SECONDS
        text, route = frame(t0 + 1)
        assert N.StandIn(), "a stand-in while the searches run"
        assert text == N.WORKING_TEXT and route > 0, (text, route)
        text, route = frame(t0 + limit / 2)
        assert text == N.WORKING_TEXT and route > 0, (text, route)
        assert not N.StandInGivenUp()
        text, route = frame(t0 + limit + 1)
        assert N.StandInGivenUp()
        assert text == lua.eval('AGPS_NS.L["No way found yet"]'), text
        assert route == 0, route
        # (the searches go on: one that lands is shown as ever)
        lua.execute("AGPS_NS.WorldGrid.Search = AGPS_WS")
        R.Reset()
        N.Invalidate(False)
        for k in range(200):
            text, route = frame(t0 + limit + 2 + k * 0.05)
            if N.route and not N.route.pending:
                break
            while R.HasWork():  # (its searches worked out between frames: the landing, not its speed, is the point)
                res = R.Pump(now() + 50, now)
                done, fixed = res if isinstance(res, tuple) else (res, None)
                if done:
                    N.SearchDone(fixed)
        assert N.route and not N.route.pending, "the route lands"
        assert not N.StandInGivenUp() and route > 0, (text, route)
    finally:
        lua.execute("AGPS_NS.WorldGrid.Search = AGPS_WS")
        while R.HasWork():
            R.Pump(now() + 50, now)
        R.Reset()
        R.SYNC_WALKS = True
        _off(game, saved)
