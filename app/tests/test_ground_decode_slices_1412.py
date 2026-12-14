"""A straight leg's first look at the ground, and the walls' build, pause by the job's clock (1.4.12, frame cost).

A walking search's straight legs (Passability's SegmentCost) check the ground's cliffs and drops (CliffAlong,
DropsAlong) from the baked heights (Ground.lua). The first look at a map tile decodes its heights in one go: about
4 ms of a route's slice on the slow client's clock, with no pause. And the walls' first build (or after one is drawn)
tests the wall erasers' points against the cells round them 4000 points between looks at the clock: 4.7 ms in Tanaris.
The stutter lane found both left in a route's slices once its own pauses were in (Router.EliteExitRecord).

Now, in a job that may pause, a tile is decoded round the job's pauses (Ground's DECODE_PAUSE_EVERY characters
between looks), and the erasers look every WALL_POINTS_BREATHE (500) points. Out of a job nothing changes. The
answers are the same; the longest stretch between pauses is under CAP_MS (main: 4-5 ms)."""

import random

import pytest

from test_frame_budget import _VM_CLOCK, VM_HOOK, VM_PER_MS

pytest.importorskip("lupa.lua51")

SLICE_MS = 1  # (the slice a job is given each time it's resumed, on the slow client's clock)
CAP_MS = 2.5
TANARIS = 1
SPOT = (-7035.0, -2850.0)

# (runs `fn(...)` in a job whose slice ends SLICE_MS of the slow client's clock after each resume: its answers, the
# pauses taken and the longest stretch between them, in ms)
_IN_JOB = """function(fn, per_ms, slice_ms, ...)
  local R = AGPS_NS.Router
  local was = R.SliceOver
  local from = 0
  R.SliceOver = function() return coroutine.running() ~= nil and AGPS_VM - from >= slice_ms * per_ms end
  local args, n = { ... }, select("#", ...)
  local co = coroutine.create(function() return { fn(unpack(args, 1, n)) } end)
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


@pytest.fixture(scope="module")
def game():
    from azerothgps.gameharness import start
    lua, ns = start()
    lua.globals().AGPS_NS = ns
    return lua, ns


def _legs(n=40, seed=1412):
    rnd = random.Random(seed)
    x0, y0 = SPOT
    out = []
    for _ in range(n):
        x, y = x0 + rnd.uniform(-600, 600), y0 + rnd.uniform(-600, 600)
        out.append((x, y, x + rnd.uniform(-150, 150), y + rnd.uniform(-150, 150)))
    return out


ALL_LEGS = """function(P, cont, legs)
  local out = {}
  for i = 1, #legs, 4 do
    local x1, y1, x2, y2 = legs[i], legs[i + 1], legs[i + 2], legs[i + 3]
    local c = P.CliffAlong(cont, x1, y1, x2, y2)
    local d = P.DropsAlong(cont, x1, y1, x2, y2)
    local ds = {}
    for _, v in ipairs(d) do ds[#ds + 1] = string.format("%.9g/%.9g", v[1], v[2]) end
    out[#out + 1] = tostring(c) .. ":" .. table.concat(ds, ",") .. ":" .. tostring(P.CrossesWall(cont, x1, y1, x2, y2))
  end
  return table.concat(out, ";")
end"""


def _flat(legs):
    return [v for leg in legs for v in leg]


def test_a_legs_first_look_at_the_ground_pauses_by_the_clock_and_answers_the_same(game):
    lua, ns = game
    P, GD = ns.Passability, ns.Ground
    legs = lua.table_from(_flat(_legs()))
    run = lua.eval(ALL_LEGS)
    GD.Release()
    P.ClearCliffMemo()
    want = run(P, TANARIS, legs)
    decoded = GD.decoded
    assert decoded > 0
    GD.Release()
    P.ClearCliffMemo()
    in_job = lua.eval(_IN_JOB)
    undo = lua.eval(_VM_CLOCK)(VM_PER_MS, VM_HOOK)
    try:
        got, pauses, worst = in_job(run, VM_PER_MS, SLICE_MS, P, TANARIS, legs)
    finally:
        undo()
    print(f"the legs' first looks at the ground: {GD.decoded - decoded} tiles, {pauses} pauses, "
          f"the longest stretch {worst:.1f} ms")
    assert got[1] == want
    assert GD.decoded > decoded  # (decoded again here, in the job)
    assert worst < CAP_MS, f"a stretch of {worst:.1f} ms without a pause"


def test_the_ground_isnt_handed_out_meanwhile(game):
    """GroundZ reads the heights with the tools closed (GD.force) and puts that back while it's paused."""
    lua, ns = game
    P, GD = ns.Passability, ns.Ground
    GD.Release()
    P.ClearCliffMemo()
    seen = lua.eval("""function(P, GD, cont, x1, y1, x2, y2)
      local R = AGPS_NS.Router
      local was = R.SliceOver
      R.SliceOver = function() return coroutine.running() ~= nil end
      local co = coroutine.create(function() return P.CliffAlong(cont, x1, y1, x2, y2) end)
      local open = {}
      repeat
        local ok, err = coroutine.resume(co)
        if not ok then R.SliceOver = was error(err) end
        open[#open + 1] = GD.force and "forced" or "-"
      until coroutine.status(co) == "dead"
      R.SliceOver = was
      return table.concat(open, ",")
    end""")(P, GD, TANARIS, SPOT[0], SPOT[1], SPOT[0] + 200, SPOT[1] + 100)
    assert GD.force is None
    assert "forced" not in seen, seen
    assert seen.count("-") > 1  # (it paused)


def test_the_walls_build_pauses_by_the_clock_and_builds_the_same(game):
    lua, ns = game
    P = ns.Passability
    # (the walls' and the erasers' answers: legs across every wall's pieces, and the cells round every eraser's points)
    answers = lua.eval("""function(P)
      local out, nw, no = {}, 0, 0
      for cont = 0, 1 do
        for _, w in ipairs(P.WallLines(cont)) do
          for k = 1, #w - 3, 2 do
            local mx, my = (w[k] + w[k + 2]) / 2, (w[k + 1] + w[k + 3]) / 2
            local dx, dy = w[k + 3] - w[k + 1], w[k] - w[k + 2]
            local x1, y1, x2, y2 = mx - dx, my - dy, mx + dx, my + dy
            out[#out + 1] = tostring(P.CrossesWall(cont, x1, y1, x2, y2, nil, true)) .. tostring(P.WallHit(cont, x1, y1, x2, y2))
            nw = nw + 1
          end
        end
        for _, o in ipairs(P.OpenAreas(cont)) do
          local pts = o.pts
          for i = 1, #pts - 1, 2 do
            for _, d in ipairs({ { 0, 0 }, { 9, 0 }, { 0, 9 }, { -9, -9 }, { 30, 0 } }) do
              out[#out + 1] = tostring(P.IsOpen(cont, pts[i] + d[1], pts[i + 1] + d[2]))
              no = no + 1
            end
          end
        end
      end
      return table.concat(out, ";"), nw, no
    end""")
    P.RefreshWalls()
    want, nw, no = answers(P)
    assert nw > 20 and no > 100, (nw, no)  # (walls and erasers to compare)
    in_job = lua.eval(_IN_JOB)
    undo = lua.eval(_VM_CLOCK)(VM_PER_MS, VM_HOOK)
    try:
        _, pauses, worst = in_job(P.RefreshWalls, VM_PER_MS, SLICE_MS)
    finally:
        undo()
    print(f"the walls' build: {pauses} pauses, the longest stretch {worst:.1f} ms")
    got, _, _ = answers(P)
    assert got == want
    assert pauses > 0
    assert worst < CAP_MS, f"a stretch of {worst:.1f} ms without a pause"


ALL_GROUND_Z = """function(R, cont, pts)
  local out = {}
  for i = 1, #pts, 2 do out[#out + 1] = string.format("%.9g", R.GroundZ(cont, pts[i], pts[i + 1]) or -1e9) end
  return table.concat(out, ";")
end"""


def test_the_road_networks_ground_heights_pause_by_the_clock_and_answer_the_same(game):
    """(Router.GroundZ, the stutter lane 1.4.12: R.FloorsAt's heights on a corpse run decoded a tile in one go inside
    a pcall, which can't pause: most of a 9.7 ms slice of the rebuild with Kooki3z's data. In a job now it decodes
    round the job's pauses; out of one, in its pcall as before)"""
    lua, ns = game
    R, GD = ns.Router, ns.Ground
    rnd = random.Random(1412)
    pts = lua.table_from([v for _ in range(60) for v in (SPOT[0] + rnd.uniform(-1500, 1500),
                                                         SPOT[1] + rnd.uniform(-1500, 1500))])
    run = lua.eval(ALL_GROUND_Z)
    GD.Release()
    want = run(R, TANARIS, pts)
    decoded = GD.decoded
    assert decoded > 3
    assert want.count("-1e+09") < 30  # (heights to compare)
    GD.Release()
    in_job = lua.eval(_IN_JOB)
    undo = lua.eval(_VM_CLOCK)(VM_PER_MS, VM_HOOK)
    try:
        got, pauses, worst = in_job(run, VM_PER_MS, SLICE_MS, R, TANARIS, pts)
    finally:
        undo()
    print(f"the network's ground heights: {GD.decoded - decoded} tiles, {pauses} pauses, "
          f"the longest stretch {worst:.1f} ms")
    assert got[1] == want
    assert GD.force is None
    assert worst < CAP_MS, f"a stretch of {worst:.1f} ms without a pause"
    GD.Release()
    assert run(R, TANARIS, pts) == want  # (out of a job: as before)
