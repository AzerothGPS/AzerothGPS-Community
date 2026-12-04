"""The road data loaded a little a frame (1.4.6, Kooki3z: "lets load road data more gradually, there are reports of high
spikes of cpu usage ... Show loading percentage if needed in directions and/or steps").

The cause, measured by the slow client's instruction clock (test_frame_budget's _VM_CLOCK): a continent's roads were
built in the background (Router.WarmUp), but only for WARM_WAIT (10) seconds from its start. On a slower PC the
warm-up's 5 ms slices took longer than that (Eastern Kingdoms' is 13 s of the slow client's work, Undercity's 8 s), and
past it the first road query in the frame (the floor followed, the map's roads) built all that was left there: one frame
of 10.2-12.1 s on the slow client's clock (1.3-1.5 s on a dev PC). A warm-up queued ahead of another (Undercity's,
after a route was asked) held that one back past its wait the same way. And the first redraw after login read the
capital's city grid in the frame (Stormwind's 115 ms, Orgrimmar's 76 ms). Now the warm-up is waited on while any runs,
the city grids are read in slices (the warm-up's, CityGrid.CityNow's), and the directions say "Loading roads 42%"
meanwhile (Nav.LoadingText, Router.WarmProgress).
"""

import time

import pytest

from test_frame_budget import _VM_CLOCK, VM_HOOK, VM_PER_MS

STORMWIND = (-8900.0, 560.0)
GOLDSHIRE = (-9460.0, 60.0)
# the longest a frame may run (all of its OnUpdates' work, by the slow client's clock) while the roads load: the frames
# besides the first are 20-25 ms (the map's redraw, the arrow, a warm-up's 5 ms slice); the spikes were 76 ms to 12 s
# (the clock counts Lua instructions only, but a run's work still moves a little from run to run: pairs() over tables
# keyed by tables goes in their addresses' order (a sort after it compares more or less), and WorldGrid's collector
# steps look at the heap; so where the 5 ms slices end, and the frame a route lands in, moves by a few frames. That
# once put the arrow's 0.25 s text update (22 ms, its first look at the new route) in the map's landing redraw (37 ms):
# 60.5 ms about one run in three. Now the text waits a frame after a heavy redraw (Arrow.lua's BUSY_REDRAW_MS); over
# 30 runs the frames after the first were 34.7-40.2 ms, the first 43.9-44.2 every time)
FRAME_MS = 60


def _start():
    pytest.importorskip("lupa.lua51")
    from azerothgps.gameharness import start

    lua, ns = start()
    ns.Nav.FUN = False
    lua.execute('UnitFactionGroup = function() return "Alliance", "Alliance" end; AGPS_LEVEL = 30')
    ns.CharDB().faction = "Alliance"
    lua.execute(f"AGPS_POS[1], AGPS_POS[2], AGPS_POS[3] = {STORMWIND[0]}, {STORMWIND[1]}, 0")
    return lua, ns


def _cpu(lua):
    lua.execute("AGPS_CLOCK = function() return os.clock() * 1000 end")
    return lua.eval("AGPS_CLOCK")


def test_a_road_query_in_the_frame_never_builds_the_roads_while_their_warm_up_runs():
    # (past WARM_WAIT from its start, the floor followed built the rest of Eastern Kingdoms' roads in the frame; and a
    # warm-up queued ahead, Undercity's, held Eastern Kingdoms' back past its wait the same way)
    lua, ns = _start()
    R = ns.Router
    clock = _cpu(lua)
    R.Reset()
    R.WARM, R.SYNC_WALKS = True, False
    try:
        x, y = STORMWIND
        assert R.HeightsNear(0, x, y, 20) is None  # (in the frame: starts the warm-up, nothing yet)
        R.Pump(clock() + 2, clock)
        assert not R.GraphReady(0)
        R.WarmUp(10001, 1600.0, 240.0)  # (queued ahead of it: runs first)
        for _ in range(40):  # (a slice a second, the game's clock on 40 s)
            lua.execute("AGPS_T = AGPS_T + 1")
            R.Pump(clock() + 1, clock)
            t0 = time.perf_counter()
            R.HeightsNear(0, x, y, 20)
            R.NearestEdges(0, x, y)
            assert not R.GraphReady(0), "Eastern Kingdoms' roads were built in the frame"
            assert (time.perf_counter() - t0) * 1000 < 50
        # (its pump left alone past WARM_WAIT: given up on, as before)
        lua.execute(f"AGPS_T = AGPS_T + {R.WARM_WAIT + 1}")
        assert not R.WarmUp(0, x, y)
    finally:
        R.WARM, R.SYNC_WALKS = False, True


def test_the_first_redraw_never_reads_a_city_grid_in_the_frame():
    # (the floor followed and the map's floors read Stormwind's grid in the first frame after login: 115 ms on the slow
    # client's clock; now in a background job's slices, CityGrid.CityNow)
    lua, ns = _start()
    R, CG = ns.Router, ns.CityGrid
    R.Reset()
    CG.cities = lua.table()
    R.WARM, R.SYNC_WALKS = True, False
    undo = lua.eval(_VM_CLOCK)(VM_PER_MS, VM_HOOK)
    try:
        lua.execute("AGPS_T = AGPS_T + 0.25")
        a = float(lua.eval("AGPS_VM"))
        ns.GPS.Update()
        ns.Nav.Status(STORMWIND[0], STORMWIND[1], 0)
        took = (float(lua.eval("AGPS_VM")) - a) / VM_PER_MS
        assert CG.cities["Stormwind City"] is None, "Stormwind's grid was read in the frame"
        assert took < FRAME_MS, f"the first redraw ran {took:.0f} ms"
        clock = lua.eval("function() return debugprofilestop() end")
        worst = 0.0
        for _ in range(20000):
            if CG.cities["Stormwind City"] is not None:
                break
            t = clock()
            R.Pump(t + 5, clock)
            worst = max(worst, clock() - t)
        assert CG.cities["Stormwind City"] is not None  # (read in the background)
        assert worst < 3 * 5, f"a slice of the reading ran {worst:.1f} ms"
    finally:
        undo()
        R.WARM, R.SYNC_WALKS = False, True


def _frames(lua):
    """The game's frames: each widget's OnUpdate, as test_frame_budget's slow-client test; each frame's work by the
    slow client's clock in AGPS_FRAMES (worst, the frame it was, how many)."""
    lua.execute("""
      AGPS_FRAMES = { worst = 0, at = 0, n = 0 }
      AGPS_FRAME = function(dt)
        local a = AGPS_VM
        for _, w in ipairs(AGPS_WIDGETS) do
          local f = w._scripts.OnUpdate
          if f and w._shown then f(w, dt) end
        end
        local s = AGPS_FRAMES
        s.n = s.n + 1
        local d = (AGPS_VM - a) / %d
        if d > s.worst then s.worst, s.at = d, s.n end
      end""" % VM_PER_MS)
    return lua.eval("AGPS_FRAME")


@pytest.mark.parametrize("world_map,world_grid", [(False, False), (True, False), (False, True)])
def test_a_route_asked_while_the_roads_load_says_how_far_then_routes(world_map, world_grid):
    # From login in Stormwind (nothing built), the warm-up running; a route asked meanwhile: the directions say "Loading
    # roads N%", N going up, in the map's own window and in the game's world map alike; then the route as usual. No frame
    # of it all runs long, by the slow client's clock.
    from test_world_map_host import SETUP

    lua, ns = _start()
    N, R, G = ns.Nav, ns.Router, ns.GPS
    st = ns.settings.gps
    lua.execute(SETUP)
    st.shown, st.minimized = True, None
    st.worldGrid = world_grid  # (the players' default on: the world grid's walks, its towns' and buildings' grids)
    if world_map:
        st.useWorldMap = True
        G.ApplySettings()
        lua.globals().AzerothGPS_ToggleMap()
        assert G.WorldMapHosted()
    R.Reset()
    ns.CityGrid.cities = lua.table()
    R.WARM, R.SYNC_WALKS = True, False
    undo = lua.eval(_VM_CLOCK)(VM_PER_MS, VM_HOOK)
    frame = _frames(lua)
    fps, t = 30, float(lua.eval("AGPS_T"))
    shown, said = [], []
    try:
        for i in range(fps * 900):
            t += 1 / fps
            lua.execute(f"AGPS_T = {t}")
            frame(1 / fps)
            if i == fps * 2:  # (2 s in: the warm-up under way)
                assert R.Warming()
                N.SetStops(lua.eval("{ { x = %f, y = %f, cont = 0, name = 'Goldshire' } }" % GOLDSHIRE), False, "red")
            if i > fps * 2 and i % fps == 0:
                text = str(G.navText._text or "")
                if text.startswith("Loading roads"):
                    shown.append(text)
                    said.append(int(text.split()[-1].rstrip("%")))
            if N.route and not N.route.pending:
                break
        s = lua.eval("AGPS_FRAMES")
        seen = f"frame {s.n}, the worst at {s.at}"
        print(seen, f"worst frame {s.worst:.1f} ms", shown[:1], shown[-1:])
        assert N.route and not N.route.pending, seen
        assert s.worst < FRAME_MS, f"a frame ran {s.worst:.0f} ms (the slow client's clock); {seen}"
        assert R.GraphReady(0) and not R.Warming()
        # (said while loading, on the panel of the map shown, going up, never past 99 till done)
        assert len(said) >= 5 and said == sorted(said) and said[-1] > said[0] and said[-1] <= 99, shown
        assert str(G.navText._text or "")[:13] != "Loading roads"
        assert N.LoadingText() is None
    finally:
        undo()
        R.WARM, R.SYNC_WALKS = False, True
        if world_map:
            lua.execute("WorldMapFrame:Hide() ToggleWorldMap = nil")


def _route(lua, ns, warm):
    N, R = ns.Nav, ns.Router
    clock = _cpu(lua)
    R.Reset()
    ns.CityGrid.cities = lua.table()
    if warm:  # (the roads and the city grids built in the background's slices first, as after login)
        R.WARM, R.SYNC_WALKS = True, False
        try:
            assert R.WarmUp(0, *STORMWIND) and R.WarmUp(10001, 1600.0, 240.0)
            while R.HasWork():
                lua.execute("AGPS_T = AGPS_T + 0.05")
                R.Pump(clock() + 2, clock)
            assert R.GraphReady(0) and R.GraphReady(10001) and ns.CityGrid.cities["Stormwind City"] is not None
        finally:
            R.WARM, R.SYNC_WALKS = False, True
    N.SetStops(lua.eval("{ { x = %f, y = %f, cont = 0, name = 'Goldshire' } }" % GOLDSHIRE), False, "red")
    r = N.Route(STORMWIND[0], STORMWIND[1], 0)
    assert r and not r.pending
    pts = []
    N.EachSegment(r, 0, lambda x1, y1, x2, y2, *a: pts.append((x1, y1, x2, y2)))
    return r.totalYards, pts


def test_routes_are_the_same_once_the_roads_have_loaded_in_slices():
    # (the roads and the city grids built in the background's slices: the same route as with them built at once)
    lua, ns = _start()
    at_once = _route(lua, ns, False)
    lua2, ns2 = _start()
    sliced = _route(lua2, ns2, True)
    assert sliced[0] == at_once[0] and sliced[1] == at_once[1]


# (1.4.6's follow-up, world routing on: a Horde player in the Arathi Highlands, routes into Hammerfall (its 2 yd patch,
# FinePatch.lua) then inside Thandol Span (a building's grid, BuildingGrid.lua))
ARATHI = (-1250.0, -2530.0)
TOWN_STOPS = [("Hammerfall", -950.0, -3500.0), ("Thandol Span", -2357.0, -2423.0)]
# (the worst frame left there: a new 1.6 km route's directions worked out at once (Turns.Maneuvers: its places,
# bridges, ramps; the flight paths near it), 52-59 ms on the slow client's clock, 91 before; the grids were 100-328 ms)
TOWN_FRAME_MS = 80


def _horde(world_grid=True):
    pytest.importorskip("lupa.lua51")
    from azerothgps.gameharness import start

    lua, ns = start()
    ns.Nav.FUN = False
    lua.execute('UnitFactionGroup = function() return "Horde", "Horde" end; AGPS_LEVEL = 35')
    ns.CharDB().faction = "Horde"
    lua.execute(f"AGPS_POS[1], AGPS_POS[2], AGPS_POS[3] = {ARATHI[0]}, {ARATHI[1]}, 0")
    ns.settings.gps.worldGrid = world_grid
    ns.Router.Reset()
    ns.CityGrid.cities = lua.table()
    return lua, ns


def _stop(lua, name, x, y):
    return lua.eval("{ { x = %f, y = %f, cont = 0, name = '%s' } }" % (x, y, name))


def _shape(ns, r):
    pts = []
    ns.Nav.EachSegment(r, 0, lambda x1, y1, x2, y2, *a: pts.append((round(x1, 3), round(y1, 3), round(x2, 3), round(y2, 3))))
    return round(r.totalYards, 3), pts


def _town_routes(sliced):
    """From cold in the game's way (the background's slices), each stop asked once the last route landed and the
    background's work was done: each route's shape, and the worst frame (AGPS_FRAMES). `sliced` off: the towns' and buildings' grids made at once when first
    looked at, as before 1.4.6."""
    lua, ns = _horde()
    N, R = ns.Nav, ns.Router
    ns.BuildingGrid.SLICED = sliced
    R.WARM, R.SYNC_WALKS = True, False
    undo = lua.eval(_VM_CLOCK)(VM_PER_MS, VM_HOOK)
    frame = _frames(lua)
    fps, t = 30, float(lua.eval("AGPS_T"))
    shapes, asked_at = [], fps * 2
    try:
        for i in range(fps * 1500):
            t += 1 / fps
            lua.execute(f"AGPS_T = {t}")
            frame(1 / fps)
            if i == asked_at:
                N.SetStops(_stop(lua, *TOWN_STOPS[len(shapes)]), False, "red")
            elif i > asked_at and N.route and not N.route.pending and not R.HasWork():
                # (landed and settled: its searches again (WorldGrid's Refine) done too)
                shapes.append(_shape(ns, N.route))
                if len(shapes) == len(TOWN_STOPS):
                    break
                asked_at = i + fps * 2
        s = lua.eval("AGPS_FRAMES")
        return shapes, s.worst, f"frame {s.n}, the worst at {s.at}"
    finally:
        undo()
        R.WARM, R.SYNC_WALKS = False, True


def test_the_towns_and_buildings_grids_are_made_in_slices_and_routes_into_them_are_the_same():
    # (measured by the slow client's clock: Thandol Span's building grid decoded at its first look was 161 ms of one
    # frame, Hammerfall's patch with its walls cut 100 ms more, a 328 ms frame; landing the route, its maneuvers' places
    # 54 ms and the building's doors looked over 50 ms more. Now in the background's slices, and routes as before)
    sliced, worst, seen = _town_routes(True)
    print(seen, f"worst frame {worst:.1f} ms", [r[0] for r in sliced])
    assert len(sliced) == len(TOWN_STOPS), seen
    assert worst < TOWN_FRAME_MS, f"a frame ran {worst:.0f} ms (the slow client's clock); {seen}"
    at_once, _, seen0 = _town_routes(False)
    assert len(at_once) == len(TOWN_STOPS), seen0
    for (name, _, _), a, b in zip(TOWN_STOPS, at_once, sliced):
        assert b[0] == a[0] and b[1] == a[1], f"{name}: {b[0]} yd sliced, {a[0]} made at once"
