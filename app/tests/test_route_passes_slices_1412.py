"""A long walk's route, worked out again, has no pass over all of it that can't pause (1.4.12, frame cost).

Walking a 21 km route (Brill to Stormwind, flights and rides off), the trip is worked out again in the background every
N.TRIP_RECHECK_SECONDS, and the leg into the capital (CityGrid's Leg) asks for the Router's own route (R.RouteOwn).
Several of its steps went over the whole route, or every guard, without a look at the slice's clock: the route's
pieces made into points (Build: each road's points, each straight leg's looks at the roads), the way out of the city
(OutOfCapital's look at the grids at every point, Respliced's yards along), and the guards near each end
(HostileTownsNear). Together one background slice of 14.6 ms on the slow client's clock with the redraw lane's #1417,
#1419 and #1418 in (the redraw lane put it under the leg provider's Sched.PCall; it isn't one: nothing could pause
there). Now each pauses by the clock in a background job (BreatheIfOver), and nothing changes out of one.

The slices go by the slow client's instruction clock (test_frame_budget's _VM_CLOCK), the background work in PUMP_MS
slices between redraws as in game; a stack sample every 2 counts gives each slice's time inside those passes, under
PUMP_MS + MARGIN_MS (main: about 11.5 ms). The route is the same worked out at once and in slices of a millisecond."""

import math
import re

import pytest

from test_frame_budget import VM_HOOK, VM_PER_MS

STEP_S = 0.2  # (a redraw while walking: GPS.GLIDE_HZ, 5 a second)
WALK_YD = 1.4  # (yards a step: 7 yd/s)
STEPS = 260
PUMP_MS, PUMPS = 6, 6  # (the background work between redraws: a slice in each of the frames between them)
MARGIN_MS = 1.5
SAMPLE_EVERY = 2  # (counts of VM_HOOK instructions between stack samples)
# (the passes: the innermost Router function of a sample one of these)
PASSES = {"Along", "Outside", "OutOfCapital", "Build", "add", "straight", "EdgePoints", "At", "HostileTownsNear"}

_VM_CLOCK_SAMPLED = """(function(per_ms, every, sample)
  AGPS_VM = 0
  AGPS_SAMP = {}
  local sethook, create, clock = debug.sethook, coroutine.create, debugprofilestop
  local tb = debug.traceback
  local k = 0
  local function count()
    AGPS_VM = AGPS_VM + every
    k = k + 1
    if k % sample == 0 then AGPS_SAMP[#AGPS_SAMP + 1] = tb("", 2) end
  end
  sethook(count, "", every)
  coroutine.create = function(f)
    local co = create(f)
    sethook(co, count, "", every)
    return co
  end
  debugprofilestop = function() return AGPS_T * 1000 + AGPS_VM / per_ms end
  return function()
    sethook()
    coroutine.create, debugprofilestop = create, clock
  end
end)"""


@pytest.fixture(scope="module")
def walk():
    pytest.importorskip("lupa.lua51")
    from azerothgps.gameharness import start

    lua, ns = start()
    G, N = ns.GPS, ns.Nav
    N.FUN = False
    st = ns.settings.gps
    st.useFlights, st.avoidHighZones, st.avoidHostile = False, False, False
    for t in list((ns.Transports or lua.eval("{}")).values()):
        N.skipRides[N.RideKey(t)] = True
    lua.execute("AGPS_T = 1000")
    N.SetStops(lua.eval("{ { x = -8913, y = 554, cont = 0, name = 'Stormwind' } }"), False, "red")
    for _ in range(60):
        lua.execute("AGPS_T = AGPS_T + 3.5")
        G.Update()
    part = N.route.parts[1]
    pts = [(part.pts[i], part.pts[i + 1]) for i in range(1, len(part.pts), 2)]
    assert sum(math.dist(a, b) for a, b in zip(pts, pts[1:])) > 15000
    spots, cur, seg, left = [], pts[0], 0, 0.0
    while seg < len(pts) - 1 and len(spots) <= STEPS:
        while left > 0 and seg < len(pts) - 1:
            d = math.dist(cur, pts[seg + 1])
            if d <= left:
                cur, seg, left = pts[seg + 1], seg + 1, left - d
            else:
                f = left / d
                cur = (cur[0] + (pts[seg + 1][0] - cur[0]) * f, cur[1] + (pts[seg + 1][1] - cur[1]) * f)
                left = 0
        spots.append(cur)
        left += WALK_YD
    return lua, ns, spots[1:]


def _in_passes(samples):
    n = 0
    for s in samples:
        for line in s.splitlines():
            if "Router.lua:" in line:
                m = re.search(r"in function [<']?([^'>]*)", line)
                if m and m.group(1) in PASSES:
                    n += 1
                break
    return n * SAMPLE_EVERY * VM_HOOK / VM_PER_MS


def test_walking_a_long_route_its_passes_over_the_route_pause_by_the_clock(walk):
    lua, ns, spots = walk
    G, R = ns.GPS, ns.Router
    pump = lua.eval("function(R, ms) return R.Pump(debugprofilestop() + ms, debugprofilestop) end")
    take = lua.eval("function() local s = AGPS_SAMP AGPS_SAMP = {} return s end")
    undo = lua.eval(_VM_CLOCK_SAMPLED)(VM_PER_MS, VM_HOOK, SAMPLE_EVERY)
    R.WARM, R.SYNC_WALKS = True, False  # (the game's way)
    worst, slices = 0.0, 0
    try:
        for x, y in spots:
            lua.execute(f"AGPS_T = AGPS_T + {STEP_S}; AGPS_POS[1], AGPS_POS[2] = {x}, {y}")
            G.Update()
            take()
            for _ in range(PUMPS):
                pump(R, PUMP_MS)
                s = take()
                ms = _in_passes([s[i] for i in range(1, len(s) + 1)])
                if ms > 0:
                    slices += 1
                    worst = max(worst, ms)
    finally:
        undo()
        R.WARM, R.SYNC_WALKS = False, True
    print(f"{slices} slices in the route's passes, the most of one in them {worst:.1f} ms")
    assert slices > 10  # (the trip worked out again on the way)
    assert worst < PUMP_MS + MARGIN_MS, f"{worst:.1f} ms of one slice in passes over the whole route"


def test_the_route_is_the_same_worked_out_in_slices(walk):
    lua, ns, spots = walk
    R = ns.Router
    sx, sy = spots[0]
    flat = lua.eval("""function(r)
      local s = {}
      for i = 1, #r.pts do s[#s + 1] = string.format("%.6f", r.pts[i]) end
      for i = 1, #r.kinds do s[#s + 1] = tostring(r.kinds[i]) end
      return table.concat(s, ",") .. "|" .. string.format("%.6f", r.length)
    end""")
    R.SYNC_WALKS = True
    want = flat(R.RouteOwn(0, sx, sy, -8913.0, 554.0, lua.eval("{}")))
    got = lua.eval("""function(R, sx, sy, now)
      local out, pauses
      R.SYNC_WALKS = false
      R.Background("test:route in slices", function()
        out = R.RouteOwn(0, sx, sy, -8913.0, 554.0, {})
        return true
      end, function() end)
      pauses = 0
      local c = 0
      local function now() c = c + 1 return c end -- (each look at the clock a step on: a slice over at its second look)
      while R.HasWork() and pauses < 1000000 do
        R.Pump(c + 2, now)
        pauses = pauses + 1
      end
      R.SYNC_WALKS = true
      return out, pauses
    end""")(R, sx, sy, None)
    r, pauses = got
    assert pauses > 20
    assert flat(r) == want
