"""A long walk's route made again on the way, without a hitch (1.4.12; the whole addon, gameharness).

On foot along a 21 km route (Brill to Stormwind, flights and rides off), the trip is worked out again in the background
every N.TRIP_RECHECK_SECONDS (Nav's trip recheck), and the route found followed from the player (Nav's Follow) as the
job ends, in a frame. Following a route the first time (N.WayBand) looked for its own turns over or under each other
(N.FC.OverPieces) at every 3 yd of all 21 km: 7000 points, each against its neighbors, an 84 ms frame on the slow
client each time. Now a first pass by pieces (N.FC.MayOver) leaves only the pieces that come back near another one, far
enough along and apart enough in height, to be looked at point by point; the pieces found the same.

The frames go by the slow client's instruction clock (test_frame_budget's _VM_CLOCK, VM_PER_MS), the same on every
machine and run; the background work runs between the redraws in its slices, as in game (Router.SYNC_WALKS off)."""

import math

import pytest

from test_frame_budget import _VM_CLOCK, VM_HOOK, VM_PER_MS

STEP_S = 0.2  # (a redraw while walking: GPS.GLIDE_HZ, 5 a second)
WALK_YD = 1.4  # (yards a step: 7 yd/s)
STEPS = 260
PUMP_MS, PUMPS = 6, 6  # (the background work between redraws: a slice in each of the frames between them)
CAP_MS = 70  # (the walk's frames ~8 ms; a new route's first redraw ~52 ms, the landing's; main: 85 ms after each)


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


def _walk_frames(lua, ns, spots):
    """Each step's worst frame in the slow client's ms: its redraw (GPS.Update), or one of the background work's slices
    between redraws (Router.Pump, PUMP_MS each, their jobs' ends included), as in game; and how many new routes
    were followed on the way (their pieces over or under each other looked for)."""
    N, G, R = ns.Nav, ns.GPS, ns.Router
    pump = lua.eval("function(R, ms) return R.Pump(debugprofilestop() + ms, debugprofilestop) end")
    undo = lua.eval(_VM_CLOCK)(VM_PER_MS, VM_HOOK)
    R.WARM, R.SYNC_WALKS = True, False  # (the game's way)
    ms = []
    lua.execute("AGPS_OVERS = 0")
    lua.eval("""function(N)
        local was = N.FC.OverPieces
        N.FC.OverPieces = function(full, cum)
          if not full.overPieces then AGPS_OVERS = AGPS_OVERS + 1 end
          return was(full, cum)
        end
        AGPS_OVER_WAS = was
      end""")(N)

    def timed(fn, *args):
        a = lua.eval("AGPS_VM")
        fn(*args)
        return (lua.eval("AGPS_VM") - a) / VM_PER_MS

    try:
        for x, y in spots:
            lua.execute(f"AGPS_T = AGPS_T + {STEP_S}; AGPS_POS[1], AGPS_POS[2] = {x}, {y}")
            ms.append(max([timed(G.Update)] + [timed(pump, R, PUMP_MS) for _ in range(PUMPS)]))
    finally:
        undo()
        R.WARM, R.SYNC_WALKS = False, True
        N.FC.OverPieces = lua.eval("AGPS_OVER_WAS")
    return ms, int(lua.eval("AGPS_OVERS"))


def test_walking_a_long_route_has_no_frame_over_budget_as_it_is_worked_out_again(walk):
    lua, ns, spots = walk
    ms, routes = _walk_frames(lua, ns, spots)
    worst = max(ms)
    mid = sorted(ms)[len(ms) // 2]
    print(f"{len(ms)} steps, {routes} new routes followed: worst frame {worst:.1f} ms, median {mid:.1f} ms")
    assert routes >= 2  # (the recalculations this is about)
    assert worst < CAP_MS, f"a frame of {worst:.1f} ms walking the 21 km route (median {mid:.1f} ms)"


def test_the_pieces_over_or_under_each_other_are_the_same_with_the_first_pass(walk):
    lua, ns, _ = walk
    N = ns.Nav
    over = lua.eval("""function(N, full, cum)
        local out = {}
        for _, on in ipairs({ true, false }) do
          N.OVER_PREPASS = on
          full.overPieces = nil
          local s = {}
          for i in pairs(N.FC.OverPieces(full, cum)) do s[#s + 1] = i end
          table.sort(s)
          out[#out + 1] = table.concat(s, ",")
        end
        N.OVER_PREPASS = true
        return out[1], out[2]
      end""")
    # (the walk's route, and stacked ways: a spiral of 3 turns 8 yd up each, and a switchback 6 yd over itself)
    full = N.route.fullFirst
    cases = [(full, N.route.cum)]
    spiral = lua.eval("""function()
        local pts, zs, cum = {}, {}, { 0 }
        for k = 0, 72 do
          local a = k * math.pi / 12
          pts[#pts + 1], pts[#pts + 1] = 100 + 12 * math.cos(a), 200 + 12 * math.sin(a)
          zs[#zs + 1] = k * 8 / 24
        end
        for k = 0, 20 do pts[#pts + 1], pts[#pts + 1] = 112 + 10 * k, 200; zs[#zs + 1] = 24 end
        for k = 20, 0, -1 do pts[#pts + 1], pts[#pts + 1] = 112 + 10 * k, 205; zs[#zs + 1] = 34 end
        for i = 2, #pts / 2 do
          cum[i] = cum[i - 1] + math.sqrt((pts[2 * i - 1] - pts[2 * i - 3]) ^ 2 + (pts[2 * i] - pts[2 * i - 2]) ^ 2)
        end
        return { cont = 0, pts = pts, zs = zs }, cum
      end""")
    cases.append(spiral())
    found = 0
    for f, cum in cases:
        a, b = over(N, f, cum)
        assert a == b
        found += len(a.split(",")) if a else 0
    assert found > 0  # (the stacked ways' pieces found)
