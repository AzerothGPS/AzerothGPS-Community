"""The nearest roads to a spot are found with less garbage, and the same (1.4.12, GC churn).

Router's NearestEdges is asked at every stop of every route, and its search (NearestEdgesRaw) at every few yards of a
pulled way's run along roads (WorldGrid's SnapRun). Each call made a table of every road segment it looked at
(thousands of keys) and a new table for a road each time a nearer segment of it turned up. Now the segments met are
kept in one table across calls, stamped with the call's number, and a road's entry is written over in place.

The same answers: every road found, at its nearest segment's point, against a brute-force look at all of its segments,
for spots across Kalimdor, asked fresh and again after thousands of other calls. The garbage: KB a call under
CAP_KB_PER_CALL (main: about 140 KB; now about 96, most of it the answer's own entries and their copies)."""

import random

import pytest

CAP_KB_PER_CALL = 115
CENTERS = [(271, -4650), (-5440, -2420), (1360, -4950), (2040, -1320), (-1000, -400)]


@pytest.fixture(scope="module")
def game():
    pytest.importorskip("lupa.lua51")
    from azerothgps.gameharness import start
    lua, ns = start()
    ns.Router.SYNC_WALKS = True
    return lua, ns


def _spots(seed, per=60):
    rnd = random.Random(seed)
    out = []
    for cx, cy in CENTERS:
        for _ in range(per):
            out += [cx + rnd.uniform(-400, 400), cy + rnd.uniform(-400, 400)]
    return out


ANSWERS = """function(R, cont, spots)
  local out = {}
  for s = 1, #spots, 2 do
    for _, b in ipairs(R.NearestEdges(cont, spots[s], spots[s + 1])) do
      out[#out + 1] = string.format("%d %.17g %.17g %.17g %.17g", b.edge, b.px, b.py, b.d2, b.along)
    end
    out[#out + 1] = "|"
  end
  return table.concat(out, "\\n")
end"""


def test_the_nearest_roads_are_the_same(game):
    """Against the search as it was: a table of the segments met of its own each call (NEAREST_SEEN_KEEP below 0
    starts it over every call), nothing remembered (NEAREST_MEMO_MAX 0)."""
    lua, ns = game
    R = ns.Router
    answers = lua.eval(ANSWERS)
    keep, memo = R.NEAREST_SEEN_KEEP, R.NEAREST_MEMO_MAX
    try:
        R.NEAREST_MEMO_MAX = 0
        R.NEAREST_SEEN_KEEP = -1
        spots = lua.table_from(_spots(1412))
        ref = answers(R, 1, spots)
        R.NEAREST_SEEN_KEEP = keep
        answers(R, 1, lua.table_from(_spots(99, per=120)))  # (the table of segments met full of other calls' stamps)
        got = answers(R, 1, spots)
        R.NEAREST_SEEN_KEEP = 2000  # (and started over now and then, mid-list)
        got2 = answers(R, 1, spots)
    finally:
        R.NEAREST_SEEN_KEEP, R.NEAREST_MEMO_MAX = keep, memo
    assert ref.count("\n") > 1000
    assert got == ref
    assert got2 == ref


def test_a_nearest_roads_call_makes_less_garbage(game):
    lua, ns = game
    measure = lua.eval("""function(R, spots)
      R.NearestEdges(1, spots[1] + 0.25, spots[2])
      collectgarbage("collect"); collectgarbage("stop")
      local k0 = collectgarbage("count")
      local n = 0
      for i = 1, #spots, 2 do R.NearestEdges(1, spots[i], spots[i + 1]); n = n + 1 end
      local d = collectgarbage("count") - k0
      collectgarbage("restart")
      return d / n
    end""")
    kb = measure(ns.Router, lua.table_from(_spots(3)))  # (spots never asked before: no remembered answers)
    print(f"a nearest roads call: {kb:.1f} KB")
    assert kb < CAP_KB_PER_CALL, f"{kb:.0f} KB a call"
