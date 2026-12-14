"""The walls built after a login without a hitch (1.4.12, the login hitch; the whole addon, gameharness).

Kooki3z's StutterAlert over 11 hours of 1.4.11: AzerothGPS's worst frame 499 ms, a login hitch among them. Replayed
offline with his saved data, the first frame after the login ran 448 ms on the slow client's clock: the map's first
redraw asked whether a spot near a city is open ground (Layers' CityLevelAt, Passability's P.IsOpen) and that built
every wall and wall eraser, the shipped ones too, in the frame (P.EnsureWalls, BuildWalls: 413 ms of it). Now a frame of
the game's that finds the walls not built starts a background job for them (its slices, BuildWalls' pauses) and goes on
with the walls as they were (P.WALLS_LATER); a route's search, a background job, still builds them itself, pausing. And
an eraser's cells are found a column (a loop) or a row (a stroke) at a time, the same cells, about 4x faster.

The frames go by the slow client's instruction clock (test_frame_budget's _VM_CLOCK, VM_PER_MS), the same on every
machine and run."""

import math
import random

import pytest

from test_frame_budget import _VM_CLOCK, VM_HOOK, VM_PER_MS

FPS = 30
CAP_MS = 25  # (Nav's STUTTER_MS: a frame the stutter watch counts. On main the asking frame ran ~410 ms)
BRILL = (2250.0, 250.0)

FRAME = """
  AGPS_TIMERS = {}
  C_Timer.After = function(s, f) AGPS_TIMERS[#AGPS_TIMERS + 1] = { AGPS_T + s, f } end
  AGPS_FRAME = function(dt)
    local due = {}
    for i = #AGPS_TIMERS, 1, -1 do
      if AGPS_TIMERS[i][1] <= AGPS_T then due[#due + 1] = table.remove(AGPS_TIMERS, i)[2] end
    end
    for _, f in ipairs(due) do f() end
    for _, w in ipairs(AGPS_WIDGETS) do
      local f = w._scripts.OnUpdate
      if f and w._shown then f(w, dt) end
    end
  end
"""


def _game():
    pytest.importorskip("lupa.lua51")
    from azerothgps.gameharness import start

    lua, ns = start()
    ns.Nav.FUN = False
    lua.execute('UnitFactionGroup = function() return "Horde", "Horde" end; AGPS_LEVEL = 12')
    ns.CharDB().faction = "Horde"
    lua.execute(FRAME)
    return lua, ns


def test_the_first_ask_after_a_login_builds_the_walls_in_slices_not_in_its_frame():
    lua, ns = _game()
    P, R, Lay = ns.Passability, ns.Router, ns.Layers
    P.LavaCells(0)  # (the lava's own first read: test_login_lava_1412's)
    P.SetJumpBans(None)  # (the walls to build again, as at a login: nothing built yet)
    built = lambda: P.WallsBuilt is None or P.WallsBuilt()  # (before 1.4.12: built in the asking frame)
    assert P.WallsBuilt is None or not P.WallsBuilt()
    undo = lua.eval(_VM_CLOCK)(VM_PER_MS, VM_HOOK)
    R.WARM, R.SYNC_WALKS = True, False  # (the game's way)
    frame = lua.eval("AGPS_FRAME")
    t = [float(lua.eval("AGPS_T"))]

    def ms(fn):
        a = lua.eval("AGPS_VM")
        fn()
        return (lua.eval("AGPS_VM") - a) / VM_PER_MS

    try:
        # (the map's first redraw's question: is a spot by Brill on one of Undercity's floors?)
        asked = ms(lambda: Lay.CityLevelAt(0, BRILL[0], BRILL[1]))
        worst, frames = 0, 0
        while not built() and frames < FPS * 20:
            t[0] += 1 / FPS
            lua.execute(f"AGPS_T = {t[0]}")
            worst = max(worst, ms(lambda: frame(1 / FPS)))
            frames += 1
        print(f"the asking frame {asked:.1f} ms; built in {frames} frames, the worst {worst:.1f} ms")
        assert built(), f"the walls not built after {frames} frames"
        assert asked < CAP_MS, f"the first ask after a login ran {asked:.1f} ms (the walls built in its frame)"
        assert worst < CAP_MS, f"a frame of {worst:.1f} ms while the walls were built"
    finally:
        undo()
        R.WARM, R.SYNC_WALKS = False, True


def test_in_the_tests_way_and_in_a_job_the_walls_are_built_at_once():
    lua, ns = _game()
    P, R = ns.Passability, ns.Router
    P.SetJumpBans(None)
    P.IsOpen(0, BRILL[0], BRILL[1])  # (SYNC_WALKS: the tests' way)
    assert P.WallsBuilt()
    P.SetJumpBans(None)
    R.WARM, R.SYNC_WALKS = True, False
    try:
        P.WALLS_LATER = False  # (the knob off: in the frame, as before)
        P.IsOpen(0, BRILL[0], BRILL[1])
        assert P.WallsBuilt()
        P.WALLS_LATER = True
        P.SetJumpBans(None)
        # (another's coroutine, not a slice of the Router's (the map's outline job, GPSFrame's EdgeWork, pausing only
        # by its own rows): as a frame, the walls to a job of their own. On entering a dungeon its ask built them all
        # in one of its steps, 81 ms)
        n = lua.eval("""function(P, x, y)
          local co = coroutine.create(function() return P.IsOpen(0, x, y) end)
          local n = 0
          while coroutine.status(co) ~= "dead" and n < 100000 do
            assert(coroutine.resume(co))
            n = n + 1
          end
          return n
        end""")(P, BRILL[0], BRILL[1])
        assert n == 1 and not P.WallsBuilt() and R.HasWork()
        lua.eval("function(R) while R.HasWork() do R.Pump(1e18, function() return 0 end) end end")(R)
        assert P.WallsBuilt()
        # (a route's job: built in it, before its answer, pausing as its slices run out)
        P.SetJumpBans(None)
        undo = lua.eval(_VM_CLOCK)(VM_PER_MS, VM_HOOK)
        try:
            lua.eval("""function(R, P, x, y)
              AGPS_JOB_SAW = nil
              R.Background("test-isopen", function()
                P.IsOpen(0, x, y)
                AGPS_JOB_SAW = P.WallsBuilt()
                return true
              end, nil, "now")
            end""")(R, P, BRILL[0], BRILL[1])
            slices = lua.eval("""function(R)
              local n = 0
              while R.HasWork() and n < 100000 do
                R.Pump(debugprofilestop() + 5, debugprofilestop)
                n = n + 1
              end
              return n
            end""")(R)
        finally:
            undo()
        assert lua.eval("AGPS_JOB_SAW") is True and slices > 3
    finally:
        P.WALLS_LATER = True
        R.WARM, R.SYNC_WALKS = False, True


# The cells an eraser opens, as before 1.4.12: every cell of its box, InLoop (a loop) or NearLine (a stroke) each. The
# grid's cell centers as Passability's CellCentre has them.
_EVERY_CELL = """(function(P, g, opens, openYd)
  local TILE = 1600 / 3
  local k = TILE / g.cell
  local function ToCell(x, y)
    return math.floor(((32 - y / TILE) - g.tx0) * k) + 1, math.floor(((32 - x / TILE) - g.ty0) * k) + 1
  end
  local function Centre(col, row) return (32 - g.ty0 - (row - 0.5) / k) * TILE, (32 - g.tx0 - (col - 0.5) / k) * TILE end
  local open, n = {}, 0
  for _, o in ipairs(opens) do
    local pts = o.pts
    local x0, x1, y0, y1 = math.huge, -math.huge, math.huge, -math.huge
    for i = 1, #pts - 1, 2 do
      x0, x1 = math.min(x0, pts[i]), math.max(x1, pts[i])
      y0, y1 = math.min(y0, pts[i + 1]), math.max(y1, pts[i + 1])
    end
    local pad = o.area and 0 or openYd + g.cell
    local cA, rA = ToCell(x1 + pad, y1 + pad)
    local cB, rB = ToCell(x0 - pad, y0 - pad)
    for r = math.min(rA, rB), math.max(rA, rB) do
      for c = math.min(cA, cB), math.max(cA, cB) do
        local x, y = Centre(c, r)
        if (o.area and P.InLoop(pts, x, y)) or (not o.area and P.NearLine(pts, x, y, openYd + g.cell / 2)) then
          if not open[r * 65536 + c] then n = n + 1 end
          open[r * 65536 + c] = true
        end
      end
    end
  end
  return open, n
end)"""


def test_an_erasers_cells_are_the_ones_testing_every_cell_finds():
    lua, ns = _game()
    P = ns.Passability
    g = ns.Terrain[0]
    every = lua.eval(_EVERY_CELL)
    rng = random.Random(1412)
    for trial in range(60):
        cx, cy = BRILL[0] + rng.uniform(-400, 400), BRILL[1] + rng.uniform(-400, 400)
        n = rng.randint(3, 60)
        area = trial % 2 == 0
        pts = []
        if area:  # (a loop, star-shaped round a center, now and then crossing itself)
            for i in range(n):
                a = 6.2832 * i / n + (rng.uniform(-0.6, 0.6) if trial % 6 == 0 else 0)
                rr = rng.uniform(10, 120)
                pts += [cx + rr * math.cos(a), cy + rr * math.sin(a)]
        else:  # (a stroke, wandering)
            x, y = cx, cy
            for _ in range(n):
                x, y = x + rng.uniform(-30, 30), y + rng.uniform(-30, 30)
                pts += [x, y]
            if trial % 10 == 1:
                pts = pts[:4]  # (one section)
        o = lua.table_from({"pts": lua.table_from(pts), "area": area or None})
        opens = lua.table_from([o])
        want, count = every(P, g, opens, P.OPEN_YD)
        _, _, got = P.WallGrid(g, lua.table(), opens)
        got_keys = set(got.keys())
        assert got_keys == set(want.keys()), (trial, area, n, len(got_keys), count)
