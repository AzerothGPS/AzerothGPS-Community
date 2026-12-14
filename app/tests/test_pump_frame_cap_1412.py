"""1.4.12 perf sweep: the background's bigger slices fit in what's left of the frame (G.FRAME_CAP_MS).

On the slow client, after a death or a level-up the road network is built again for the new side (R.RebuildGraph) and
the map pumps its jobs in the bigger slice (G.PumpBudget: 5 ms) for the whole build. The pump ran first in the map's
frame, and a redraw after it: 16-20 ms frames in the corpse run and after the level-ups (Kooki3z's settings, unsampled).
Now the map's own work runs first and the bigger slice takes only what's left of G.FRAME_CAP_MS (never less than the
plain slice). And the rebuild's copies of the merged road lists look at the clock: ~12 ms of one slice on Kalimdor.

These failed on main: the pump took its whole slice before the redraw; the copies never paused."""

import pytest

lupa = pytest.importorskip("lupa.lua51")

from test_frame_budget import _VM_CLOCK, VM_PER_MS, VM_HOOK


@pytest.fixture(scope="module")
def game():
    from azerothgps.gameharness import start
    lua, ns = start(saved="UnitFactionGroup = function() return 'Horde', 'Horde' end; AGPS_LEVEL = 30\n")
    ns.CharDB().faction = "Horde"
    return lua, ns


FRAME = r"""
return function(ns, redrawMs, gentle)
  local G, R = ns.GPS, ns.Router
  local frame = AzerothGPSFrame
  local clock, update, warming, st = debugprofilestop, G.Update, R.Warming, ns.settings.gps
  local gentleWas = st.gentleBackground
  local t = (AGPS_CAP_T or 1000) + 1000 -- (on from the last call's: the pump's frame time, G.PumpSearches' lastPump)
  debugprofilestop = function() return t end
  G.Update = function() t = t + redrawMs end -- (a redraw's cost, nothing drawn)
  R.Warming = function() return true end -- (the bigger slice: as while the road data is built)
  st.gentleBackground = gentle
  local was, sync = R.WARM, R.SYNC_WALKS
  R.WARM, R.SYNC_WALKS = true, false
  local spent = 0
  R.Background("agps-test:long", function()
    for _ = 1, 1e6 do
      t, spent = t + 0.05, spent + 0.05
      if R.SliceOver() then coroutine.yield() end
    end
  end)
  local out = {}
  local ok, err = pcall(function()
    for k = 1, 3 do
      if k ~= 2 then G.Redraw() end -- (frames 1 and 3 redraw; frame 2 doesn't)
      AGPS_T, t = AGPS_T + 1 / 60, t + 1000 / 60 -- (a frame's time since the last)
      local t0, s0 = t, spent
      frame._scripts.OnUpdate(frame, 1 / 60)
      out[#out + 1] = { t - t0, spent - s0 }
    end
  end)
  AGPS_CAP_T = t
  R.DropJobs(function(k) return k == "agps-test:long" end)
  debugprofilestop, G.Update, R.Warming, R.WARM, R.SYNC_WALKS, st.gentleBackground = clock, update, warming, was, sync, gentleWas
  assert(ok, err)
  return out
end
"""


def _frames(game, redraw_ms, gentle=False):
    lua, ns = game
    ns.Nav.Clear()
    out = lua.execute(FRAME)(ns, redraw_ms, gentle)
    return [(float(f[1]), float(f[2])) for f in out.values()]


def test_a_redraws_frame_leaves_the_bigger_slice_only_whats_left_of_the_cap(game):
    lua, ns = game
    G = ns.GPS
    assert G.FRAME_CAP_MS == 12
    frames = _frames(game, 9)
    # (a redraw of 9 ms: the slice gets the 3 left of 12; main: 9 + the whole bigger slice, 13 ms and more)
    for total, pump in (frames[0], frames[2]):
        assert total <= G.FRAME_CAP_MS + 0.2, frames
        assert pump >= 2.5, frames
    # (a frame with no redraw: the whole bigger slice, as before)
    assert frames[1][1] >= 3.9, frames


def test_a_redraw_over_the_cap_still_gets_the_plain_slice(game):
    frames = _frames(game, 14)
    for total, pump in (frames[0], frames[2]):
        assert 0.9 <= pump <= 1.2, frames  # (G.PumpBudget's plain 1 ms: routes never stop)


def test_smooth_has_a_smaller_cap(game):
    lua, ns = game
    G = ns.GPS
    assert G.GENTLE_FRAME_CAP_MS < G.FRAME_CAP_MS
    frames = _frames(game, 8, gentle=True)
    for total, pump in (frames[0], frames[2]):
        assert total <= G.GENTLE_FRAME_CAP_MS + 0.2, frames


REBUILD_SLICE_MS = 7  # (a 5 ms slice and what one step past its end may take; main: ~12 on Kalimdor, its copies)


def test_the_rebuilds_copies_of_the_road_lists_pause_by_the_clock(game):
    # (the copies come first in the rebuild (BuildGraph, the merged lists kept): its first slices. Later steps' slices
    # aren't this test's: on main some run longer, their pauses other lanes')
    lua, ns = game
    R = ns.Router
    me, there = (-440.0, -2650.0), (-900.0, -3700.0)  # (the Crossroads to Camp Taurajo, Kalimdor)
    R.SYNC_WALKS = True
    assert R.Route(1, *me, *there, lua.table_from({"offroad": True}))
    g0 = R.DebugGraph(1)
    ns.settings.gps.avoidHostile = False
    undo = lua.eval(_VM_CLOCK)(VM_PER_MS, VM_HOOK)
    try:
        assert R.HostileSide() != g0.side
        R.WARM, R.SYNC_WALKS = True, False
        R.DropBackground()
        assert R.RebuildGraph(1, R.HostileSide())
        slices = lua.execute("""
          local R, out = AGPS_NS.Router, {}
          for _ = 1, 3 do
            local t0 = debugprofilestop()
            R.Pump(t0 + 5, debugprofilestop)
            out[#out + 1] = debugprofilestop() - t0
          end
          return out
        """)
        widths = [float(v) for v in slices.values()]
        assert max(widths) <= REBUILD_SLICE_MS, widths
    finally:
        undo()
        R.DropJobs(lambda k: str(k).startswith("rebuild:"))
        ns.settings.gps.avoidHostile = None
        R.WARM, R.SYNC_WALKS = False, True
