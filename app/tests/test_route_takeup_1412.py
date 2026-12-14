"""A route worked out in the background taken up without a long slice (1.4.12; the whole addon, gameharness).

Walking a 21 km route (Brill to Stormwind, flights and rides off), the trip is worked out again in the background every
N.TRIP_RECHECK_SECONDS, and the route found is followed from the player as the job ends (Nav's Follow). Following a
route the first time looks for its own turns over or under each other (N.FC.OverPieces): even with #1417's first pass
by pieces, about 7 ms of the 21 km in the job's end, in a slice of the background work of 18 ms on the slow client. Now a route
worked out in a background job has them worked out there (Nav's Assemble), pausing as the slice runs out; the route
shown stays the one followed till the job ends.

The time goes by the slow client's instruction clock (test_frame_budget's _VM_CLOCK), the background work in PUMP_MS
slices between redraws as in game (Router.SYNC_WALKS off)."""

import pytest

from test_frame_budget import _VM_CLOCK, VM_HOOK, VM_PER_MS
from test_walk_reroute_hitch_1412 import PUMP_MS, PUMPS, STEP_S, walk  # noqa: F401 (the walk's fixture)

CAP_MS = 1  # (looked for in the frame: only a route worked out in the frame itself)
SLICE_MS = PUMP_MS + 3  # (a slice that worked them out: its own budget, give or take a piece)


def test_a_route_from_the_background_has_its_stacked_turns_worked_out_in_short_slices(walk):  # noqa: F811
    lua, ns, spots = walk
    N, G, R = ns.Nav, ns.GPS, ns.Router
    N.FC.OverPieces(N.route.fullFirst, N.route.cum)  # (the route before the walk: worked out in the tests' way, at once)
    lua.eval("""function(N)
        AGPS_OP = { frame = 0, jobs = 0, worst = 0 }
        local was = N.FC.OverPieces
        AGPS_OP_WAS = was
        N.FC.OverPieces = function(full, cum)
          if full.overPieces then return full.overPieces end
          if N.InJob() then
            AGPS_OP.jobs = AGPS_OP.jobs + 1
            AGPS_OP.inJob = true
            local v = was(full, cum)
            AGPS_OP.inJob = nil
            return v
          end
          local a = AGPS_VM
          local v = was(full, cum)
          AGPS_OP.frame = AGPS_OP.frame + 1
          AGPS_OP.worst = math.max(AGPS_OP.worst, AGPS_VM - a)
          return v
        end
      end""")(N)
    pump = lua.eval("function(R, ms) return R.Pump(debugprofilestop() + ms, debugprofilestop) end")
    undo = lua.eval(_VM_CLOCK)(VM_PER_MS, VM_HOOK)
    R.WARM, R.SYNC_WALKS = True, False  # (the game's way)
    slices = []
    try:
        for x, y in spots:
            lua.execute(f"AGPS_T = AGPS_T + {STEP_S}; AGPS_POS[1], AGPS_POS[2] = {x}, {y}")
            G.Update()
            for _ in range(PUMPS):
                a, jobs = lua.eval("AGPS_VM"), lua.eval("AGPS_OP.jobs")
                busy = lua.eval("AGPS_OP.inJob")
                pump(R, PUMP_MS)
                if busy or lua.eval("AGPS_OP.jobs") > jobs:
                    slices.append((lua.eval("AGPS_VM") - a) / VM_PER_MS)
    finally:
        undo()
        R.WARM, R.SYNC_WALKS = False, True
        N.FC.OverPieces = lua.eval("AGPS_OP_WAS")
    op = lua.eval("AGPS_OP")
    worst = op.worst / VM_PER_MS
    print(f"stacked turns: {op.jobs} routes in jobs, {op.frame} in a frame (worst {worst:.1f} ms); "
          f"the slices working them out: {max(slices, default=0):.1f} ms at most")
    assert op.jobs >= 2  # (the trip checked again on the way)
    assert worst < CAP_MS, f"{worst:.1f} ms looking for a route's stacked turns in a frame"
    assert max(slices) < SLICE_MS, f"a slice of {max(slices):.1f} ms working out a route's stacked turns"
