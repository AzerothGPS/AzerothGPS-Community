"""A road network's rebuild puts the drawn roads on with less garbage, and builds the same (1.4.12, GC churn).

The roads are rebuilt in the background on a level up, a death and back, a setting changed (Router's GraphKey), and
each rebuild puts the drawn and shipped roads with their heights on (Router.WithTracks). For each one it made a list of
every road on the continent, even when none was near enough to be cut, and a table of the roads met for every look
round a spot. Now a track with nothing to cut leaves the list as it is, the two lists are reused in turn, and the roads
met are marked with the look's number in one table for the build.

The same: Kalimdor's network built both ways (R.TRACKS_REUSE false: new tables each time, as before), every node,
road and link alike. The garbage: MB made inside WithTracks under CAP_MB (main: about 20 MB; now about 9)."""

import pytest

CAP_MB = 13

FINGERPRINT = """function(R, cont)
  local g = R.DebugGraph(cont)
  local out = { g.count, #g.e }
  for i = 1, #g.n do out[#out + 1] = string.format("%.6f", g.n[i]) end
  for _, e in ipairs(g.e) do
    local s = 0
    for i = 5, #e do s = s + e[i] * (i % 7 + 1) end
    out[#out + 1] = string.format("%d,%d,%.4f,%s,%d,%.4f", e[1], e[2], e[3], tostring(e[4]), #e, s)
  end
  for i = 1, #g.adjTo do out[#out + 1] = g.adjTo[i] .. "/" .. g.adjE[i] .. "/" .. string.format("%.4f", g.adjCost[i]) end
  for i = 1, #g.adjIdx do out[#out + 1] = g.adjIdx[i] end
  return table.concat(out, ";")
end"""

MEASURE = """function(R)
  local orig = R.WithTracks
  local kb = 0
  R.WithTracks = function(...)
    collectgarbage("collect")
    collectgarbage("stop")
    local k0 = collectgarbage("count")
    local r = { orig(...) }
    kb = kb + collectgarbage("count") - k0
    collectgarbage("restart")
    return unpack(r, 1, 6)
  end
  return function() R.WithTracks = orig return kb end
end"""


@pytest.fixture(scope="module")
def game():
    pytest.importorskip("lupa.lua51")
    from azerothgps.gameharness import start
    lua, ns = start()
    ns.Router.SYNC_WALKS = True
    return lua, ns


def _build(lua, ns, reuse):
    R = ns.Router
    R.TRACKS_REUSE = reuse
    R.Reset()
    done = lua.eval(MEASURE)(R)
    try:
        R.NearestEdges(1, 271.0, -4650.0)  # (Kalimdor's roads built here, at once: SYNC_WALKS)
    finally:
        kb = done()
    return lua.eval(FINGERPRINT)(R, 1), kb / 1024


def test_the_rebuilt_roads_are_the_same_and_make_less_garbage(game):
    lua, ns = game
    try:
        before, mb0 = _build(lua, ns, False)
        after, mb = _build(lua, ns, True)
    finally:
        ns.Router.TRACKS_REUSE = True
    print(f"Kalimdor's drawn roads put on: {mb0:.1f} MB made new each time, {mb:.1f} MB reused")
    assert before.count(";") > 50000
    assert after == before
    assert mb < CAP_MB, f"{mb:.1f} MB made putting the drawn roads on"
