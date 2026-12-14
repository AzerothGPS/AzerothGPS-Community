"""The lava read after a login without a hitch (1.4.12, the login hitch; the whole addon, gameharness).

Replayed offline after a login, a slice of the login's warm-up (Router.WarmUp: the roads built, joining the cave pieces,
Passability's search) ran 26-31 ms on the slow client's clock, its 5 ms slice: Eastern Kingdoms' lava (Data/Liquids.lua,
P.LavaCells) read in one go, 16 ms, and its terrain cells for the grid (LavaRC) 6 more, with no pause. Asked in a frame
first (the map's first redraw: is a spot open ground, P.IsOpen) it was 22 ms of that frame. Now the read pauses every
LAVA_PACE runs as its slice runs out, and a frame of the game's that asks before it's read starts a background job for it
and goes on as if there were none (P.LAVA_LATER); a route's search, a background job, reads it itself, pausing.

The frames go by the slow client's instruction clock (test_frame_budget's _VM_CLOCK, VM_PER_MS), the same on every
machine and run."""

import pytest

from test_frame_budget import _VM_CLOCK, VM_HOOK, VM_PER_MS

FPS = 30
ASK_MS = 3  # (the frame's own ask, the lava not read: on main ~22 ms)
SLICE_MS = 5  # (a background slice's end, R.Pump's)
OVER_MS = 4  # (how far past its end a slice may run: on main the read ran ~22 ms past it)
SPOT = (-5000.0, -2000.0)  # (open ground in Eastern Kingdoms: its cell asks the lava)


def _game():
    pytest.importorskip("lupa.lua51")
    from azerothgps.gameharness import start

    lua, ns = start()
    ns.Nav.FUN = False
    ns.Passability.IsOpen(1, 0, 0)  # (the walls built: test_login_walls_1412's)
    ns.Passability.IsOpen(0, SPOT[0], SPOT[1])  # (and the spot's row of the terrain read)
    return lua, ns


def _forget(lua, ns):
    """The lava as before its first read (the walls kept): Passability's own tables of it emptied (lavaCells, lavaRC,
    found by name among the upvalues of the functions reading them)."""
    lua.eval("""function(P)
      local seen = {}
      local function clear(fn)
        if seen[fn] then return end
        seen[fn] = true
        local j = 1
        while true do
          local name, v = debug.getupvalue(fn, j)
          if not name then break end
          if (name == "lavaRC" or name == "lavaCells") and type(v) == "table" then
            for k in pairs(v) do v[k] = nil end
          elseif type(v) == "function" then
            clear(v)
          end
          j = j + 1
        end
      end
      clear(P.IsOpen)
      clear(P.LavaCells)
    end""")(ns.Passability)
    assert not ns.Passability.LavaReady or not ns.Passability.LavaReady(0)


def _summary(lua, L):
    return tuple(lua.eval("""function(L)
      if not L then return 0, 0, 0, 0 end
      local n, z, t, b = 0, 0, 0, 0
      for k, v in pairs(L.top) do n = n + 1 z = z + v + k % 997 end
      for _ in pairs(L.terrain) do t = t + 1 end
      for _ in pairs(L.blocks) do b = b + 1 end
      return n, z, t, b
    end""")(L))


def test_a_frame_asking_before_the_lava_is_read_goes_on_and_the_read_lands_in_slices():
    lua, ns = _game()
    P, R = ns.Passability, ns.Router
    want = _summary(lua, P.LavaCells(0))  # (read at once, the tests' way)
    assert want[0] > 1000
    _forget(lua, ns)
    undo = lua.eval(_VM_CLOCK)(VM_PER_MS, VM_HOOK)
    R.WARM, R.SYNC_WALKS = True, False  # (the game's way)
    try:
        a = lua.eval("AGPS_VM")
        P.IsOpen(0, SPOT[0], SPOT[1])  # (the map's first redraw's ask)
        asked = (lua.eval("AGPS_VM") - a) / VM_PER_MS
        # (the background slices, as the map's pump gives them)
        pump = lua.eval("""function(R, ms)
          local a = AGPS_VM
          local t0 = debugprofilestop()
          R.Pump(t0 + ms, debugprofilestop)
          return (AGPS_VM - a)
        end""")
        worst, n = 0, 0
        while R.HasWork() and n < 2000:
            worst = max(worst, pump(R, SLICE_MS) / VM_PER_MS)
            n += 1
        ready = P.LavaReady is None or P.LavaReady(0)
        print(f"the asking frame {asked:.1f} ms; {n} slices, the worst {worst:.1f} ms")
        assert asked < ASK_MS, f"the first ask ran {asked:.1f} ms (the lava read in its frame)"
        assert ready and _summary(lua, P.LavaCells(0)) == want
        assert worst < SLICE_MS + OVER_MS, f"a slice of {worst:.1f} ms as the lava was read"
    finally:
        undo()
        R.WARM, R.SYNC_WALKS = False, True


def test_a_job_asking_reads_it_itself_pausing_as_its_slice_runs_out():
    lua, ns = _game()
    P, R = ns.Passability, ns.Router
    want = _summary(lua, P.LavaCells(0))
    _forget(lua, ns)
    undo = lua.eval(_VM_CLOCK)(VM_PER_MS, VM_HOOK)
    R.WARM, R.SYNC_WALKS = True, False
    try:
        lua.eval("""function(R, P, x, y)
          R.Background("test-isopen", function() return P.IsOpen(0, x, y) end, nil, "now")
        end""")(R, P, SPOT[0], SPOT[1])
        pump = lua.eval("""function(R, ms)
          local a = AGPS_VM
          R.Pump(debugprofilestop() + ms, debugprofilestop)
          return AGPS_VM - a
        end""")
        worst, n = 0, 0
        while R.HasWork() and n < 2000:
            worst = max(worst, pump(R, SLICE_MS) / VM_PER_MS)
            n += 1
        print(f"{n} slices, the worst {worst:.1f} ms")
        assert _summary(lua, P.LavaCells(0)) == want
        assert n > 1 and worst < SLICE_MS + OVER_MS, f"a slice of {worst:.1f} ms as the lava was read"
    finally:
        undo()
        R.WARM, R.SYNC_WALKS = False, True


def test_in_the_tests_way_or_with_the_knob_off_its_read_at_once():
    lua, ns = _game()
    P, R = ns.Passability, ns.Router
    _forget(lua, ns)
    P.InLava(0, SPOT[0], SPOT[1])
    assert P.LavaReady(0)
    _forget(lua, ns)
    R.WARM, R.SYNC_WALKS = True, False
    try:
        P.LAVA_LATER = False
        P.InLava(0, SPOT[0], SPOT[1])
        assert P.LavaReady(0)
    finally:
        P.LAVA_LATER = True
        R.WARM, R.SYNC_WALKS = False, True
