"""The way out of an elite area, worked out in short slices (1.4.12, the load-hitch lane's lead).

A walking search whose end is in or near an elite area (Router.HostileTownsNear) looks for the end's shortest way out
of it (Router.EliteExitRecord). That means 16 walks out, a step at a time (Router.EliteTownsAt), then the shortest lines
checked for walkable ground (Passability.SegmentCost). From deep in an area this ran as one slice of about 17 ms on the
slow client's clock, with no pause. A long road's yards in the area off its free stretches (Router.EliteYardsOff) were
the same. Now both pause by the slice's clock (Router.SliceOver) in a background job, with the same answers, and so
does a line's walkable check between its steps (Passability's SegmentCostRaw: the buildings' cells, the grid's rows,
the cliffs, the drops, each maybe the first to decode its data). Out of a job (the frame, the tests' sync searches)
they run straight through as before. Here the longest stretch was 12-15 ms on main and is about 6 now."""

import pytest

from test_elite_ends import TAN_FAR, TAN_INSIDE, TANARIS, char, game  # noqa: F401
from test_frame_budget import _VM_CLOCK, VM_HOOK, VM_PER_MS

pytest.importorskip("lupa.lua51")

SLICE_MS = 1  # (the slice the job is given each time it's resumed, on the slow client's clock)
CAP_MS = 8  # (main: 12-15 ms without a pause, a line's first data decoded round its own pauses)

# (runs `fn(...)` in a job whose slice ends SLICE_MS of the slow client's clock after each resume: its answer, the
# pauses taken and the longest stretch between them, in ms)
_IN_JOB = """function(fn, per_ms, slice_ms, ...)
  local R = AGPS_NS.Router
  local was = R.SliceOver
  local from = 0
  R.SliceOver = function() return coroutine.running() ~= nil and AGPS_VM - from >= slice_ms * per_ms end
  local args, n = { ... }, select("#", ...)
  local co = coroutine.create(function() return fn(unpack(args, 1, n)) end)
  local pauses, worst, ok, a = -1, 0, true, nil
  repeat
    pauses = pauses + 1
    from = AGPS_VM
    ok, a = coroutine.resume(co)
    worst = math.max(worst, (AGPS_VM - from) / per_ms)
  until not ok or coroutine.status(co) == "dead"
  R.SliceOver = was
  if not ok then error(a) end
  return a, pauses, worst
end"""


def _flat(t):
    return [t[i] for i in range(1, 5)]


@pytest.mark.parametrize("spot", [TAN_FAR, TAN_INSIDE])
def test_the_way_out_of_an_elite_area_pauses_by_the_clock_and_answers_the_same(char, spot):  # noqa: F811
    lua, ns, be = char
    R = ns.Router
    be("Alliance", 25)
    side = R.HostileSide()
    (t,) = list(R.EliteTownsAt(TANARIS, *spot, side).keys())
    in_job = lua.eval(_IN_JOB)
    undo = lua.eval(_VM_CLOCK)(VM_PER_MS, VM_HOOK)
    try:
        R.DropEliteExits()
        got, pauses, worst = in_job(R.EliteExitRecord, VM_PER_MS, SLICE_MS, TANARIS, side, t, *spot)
    finally:
        undo()
    R.DropEliteExits()
    want = R.EliteExitRecord(TANARIS, side, t, *spot)
    print(f"the way out from {spot}: {pauses} pauses, the longest stretch between them {worst:.1f} ms")
    assert _flat(got) == _flat(want)
    assert pauses > 0, "worked out in one go"
    assert worst < CAP_MS, f"a stretch of {worst:.1f} ms without a pause"
