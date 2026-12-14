"""1.4.12 perf sweep: stops set are looked up in the background, not in the frame that sets them.

Each stop set (Nav's SetStops, AddStop) was put on walkable ground (StopSnap) and given a height (N.GuessStopZ) right
there: the world grid's tile under a stop far off decoded in that frame, 135-340 ms of the slow client's clock a stop
(its region's load too). Ten stops at once, a saved route, an import or the Shopping List's vendors, froze the game:
3.9 s for ten stops across the Barrens, 1.0 s for the Shopping List's route, with Kooki3z's settings. Now in the game
(the background on) the stops go in as given and a background job looks them up in its slices, puts the spot and
height on each stop and works the route out again where one moved. The tests' own way (Router.SYNC_WALKS) as before.

The checks failed on main, but for the tests' own way's (as before)."""

import pytest

from test_frame_budget import VM_HOOK, VM_PER_MS, _VM_CLOCK

SET_MS = 15.0  # the frame setting ten stops (main: thousands of ms)
SLICE_MS = 12.0  # a frame's background slice while they're looked up (a map ground tile read in one go: ~10 ms)
BARRENS = [(-900.0, -3700.0), (300.0, -3800.0), (-1900.0, -3700.0), (-100.0, -2000.0), (-1200.0, -2400.0),
           (1000.0, -2200.0), (-2000.0, -2000.0), (900.0, -3000.0), (-600.0, -3200.0), (-1600.0, -3000.0)]


def _game():
    pytest.importorskip("lupa.lua51")
    from azerothgps.gameharness import start
    lua, ns = start()
    ns.Nav.FUN = False
    ns.settings.gps.worldGrid = True
    ns.WorldGrid.Set(True)
    lua.execute('UnitFactionGroup = function() return "Horde", "Horde" end; AGPS_LEVEL = 30; '
                "AGPS_MAP = 1413; AGPS_POS = { -440.0, -2650.0, 1 }")
    ns.CharDB().faction = "Horde"
    # (the Barrens' roads built first, as by the login's warm-up in the game: worked out at once, the tests' way)
    ns.Nav.SetStops(_stops(lua, [(-500.0, -2700.0)]), False, "red")
    ns.Nav.Route(-440.0, -2650.0, 1)
    ns.Nav.Clear()
    lua.execute("""
      AGPS_FRAME = function(dt)
        for _, w in ipairs(AGPS_WIDGETS) do
          local f = w._scripts.OnUpdate
          if f and w._shown then f(w, dt) end
        end
      end
      AGPS_SLICE = 0
      local R = AGPS_NS.Router
      local pump = R.Pump
      R.Pump = function(deadline, now, ...)
        local a = debugprofilestop()
        local f, x = pump(deadline, now, ...)
        AGPS_SLICE = math.max(AGPS_SLICE, debugprofilestop() - a)
        return f, x
      end
    """)
    return lua, ns


def _stops(lua, pts):
    return lua.eval("{" + ", ".join(f"{{ x = {x}, y = {y}, cont = 1, name = 's{i}' }}" for i, (x, y) in enumerate(pts))
                    + "}")


def _waiting(ns):
    return sum(1 for d in ns.Nav.stops.values() if d.lookLater)


def test_ten_stops_set_in_one_short_frame_then_looked_up_in_slices():
    lua, ns = _game()
    N, R = ns.Nav, ns.Router
    R.WARM, R.SYNC_WALKS = True, False
    undo = lua.eval(_VM_CLOCK)(VM_PER_MS, VM_HOOK)
    try:
        clock = lua.eval("function() return debugprofilestop() end")
        a = clock()
        N.SetStops(_stops(lua, BARRENS), False, "red")
        took = clock() - a
        assert took < SET_MS, f"setting ten stops ran {took:.0f} ms on the slow client"
        assert len(N.stops) == 10
        assert _waiting(ns) == 10, "the stops looked up in the frame setting them"
        frame = lua.eval("AGPS_FRAME")
        t = float(lua.eval("AGPS_T"))
        for i in range(60 * 120):
            t += 1 / 60
            lua.execute(f"AGPS_T = {t}")
            frame(1 / 60)
            if _waiting(ns) == 0:
                break
        slice_ms = float(lua.eval("AGPS_SLICE"))
    finally:
        undo()
        R.WARM, R.SYNC_WALKS = False, True
    print(f"set: {took:.1f} ms; looked up by frame {i}; worst slice {slice_ms:.1f} ms")
    assert _waiting(ns) == 0, "the stops never looked up"
    assert slice_ms < SLICE_MS, f"a background slice ran {slice_ms:.0f} ms"
    # (each where it's looked up at once: the spot StopSnap gives it and a height of its own)
    SS = ns.StopSnap
    for i, (x, y) in enumerate(BARRENS):
        d = N.stops[i + 1]
        assert d.snapped and d.zSource is not None and d.lookFrom is None
        spot = SS.Spot(lua.eval(f"{{ x = {x}, y = {y}, cont = 1, name = 's' }}"))
        assert (float(d.x), float(d.y)) == ((spot[0], spot[1]) if spot else (x, y))


def test_a_stop_moved_meanwhile_keeps_its_own_spot():
    lua, ns = _game()
    N, R = ns.Nav, ns.Router
    R.WARM, R.SYNC_WALKS = True, False
    try:
        N.SetStops(_stops(lua, BARRENS[:2]), False, "red")
        assert _waiting(ns) == 2
        d = N.stops[1]
        d.x, d.y, d.z = d.x + 20, d.y + 20, 91.5  # (moved by what made it, before the look-up's done)
        frame = lua.eval("AGPS_FRAME")
        t = float(lua.eval("AGPS_T"))
        for _ in range(60 * 60):
            t += 1 / 60
            lua.execute(f"AGPS_T = {t}")
            frame(1 / 60)
            if _waiting(ns) == 0:
                break
    finally:
        R.WARM, R.SYNC_WALKS = False, True
    assert _waiting(ns) == 0
    assert (float(d.x), float(d.y), float(d.z)) == (BARRENS[0][0] + 20, BARRENS[0][1] + 20, 91.5)


def test_without_the_background_stops_are_looked_up_at_once():
    lua, ns = _game()
    N = ns.Nav
    N.SetStops(_stops(lua, BARRENS[:3]), False, "red")
    assert _waiting(ns) == 0
    assert all(d.snapped and d.zSource is not None for d in N.stops.values())


def test_a_saved_stop_waiting_is_saved_as_given_and_looked_up_again_when_set_again():
    lua, ns = _game()
    N, R = ns.Nav, ns.Router
    R.WARM, R.SYNC_WALKS = True, False
    try:
        N.SetStops(_stops(lua, BARRENS[:1]), False, "red")
        saved = ns.CharDB().stops
        assert saved[1].lookLater is None and saved[1].lookFrom is None  # (nothing of the job's in the saved file)
        # (set again before its look-up: the new copy waits on its own)
        N.SetStops(N.stops, False, "red")
        assert _waiting(ns) == 1 and N.stops[1].lookFrom is not None
        frame = lua.eval("AGPS_FRAME")
        t = float(lua.eval("AGPS_T"))
        for _ in range(60 * 60):
            t += 1 / 60
            lua.execute(f"AGPS_T = {t}")
            frame(1 / 60)
            if _waiting(ns) == 0:
                break
    finally:
        R.WARM, R.SYNC_WALKS = False, True
    assert _waiting(ns) == 0 and N.stops[1].snapped
