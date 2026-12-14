"""A road network rebuilt in the background (after a death, a level up: R.RebuildGraph) in short slices (1.4.12,
item 1412-stutter).

The sweep's corpse run in the Barrens with Kooki3z's settings: frames of 30 ms and more while the network was rebuilt
behind the run back, and the same after each level up. On the slow client's clock, Kalimdor's rebuild had slices of
17.7 ms on main:
- Bridges: each node against its neighbors, each pair asking again whether either end was in a city's ruins
  (Passability's overlay), the clock looked at only once a node. Now looked up once a node, and the clock looked at
  within its pairs too (R.BRIDGE_PAIR_BREATHE).
- R.JoinCavePieces' scan of every node of the continent, no pause in it (R.NODE_SCAN_BREATHE).
- A long road's guards and camps along each of its pieces, the clock looked at only between roads (R.EDGE_SEG_BREATHE).
- A recorded walk's points looked over for stacked floors (R.FloorsAt, R.TurnsOver: R.TRACK_POINT_BREATHE).
The elite areas' exits in the caves' joining searches are #1397's (EliteExitRecord, its own test).

The slices go by the slow client's instruction clock (test_frame_budget's _VM_CLOCK, VM_PER_MS)."""

import pytest

from test_frame_budget import _VM_CLOCK, VM_HOOK, VM_PER_MS

pytest.importorskip("lupa.lua51")

CROSSROADS = (-450.0, -2650.0)
CAP_MS = 13  # (main: 15.1 ms here, 17.7 with Kooki3z's recordings; what's left over 10 is #1397's and the ground tiles' decoding)


def _graph_sig(lua, ns):
    """The network as built: its nodes, its edges and their costs, summed (the same build gives the same sums)."""
    return tuple(lua.eval("""function(g)
      local n, e, c = 0, 0, 0
      for _ in pairs(g.adj or {}) do n = n + 1 end
      for _, ed in ipairs(g.edges or {}) do e = e + 1 c = c + (ed[3] or 0) end
      return n, e, math.floor(c)
    end""")(ns.Router.DebugGraph(1)))


@pytest.fixture(scope="module")
def game():
    from azerothgps.gameharness import start
    lua, ns = start(pre='UnitFactionGroup = function() return "Horde", "Horde" end; AGPS_LEVEL = 20')
    ns.CharDB().faction = "Horde"
    lua.execute(f"AGPS_POS[1], AGPS_POS[2] = {CROSSROADS[0]}, {CROSSROADS[1]}")
    return lua, ns


def test_a_rebuild_after_a_death_runs_in_short_slices_and_builds_the_same_network(game):
    lua, ns = game
    R = ns.Router
    R.Reset()
    x, y = CROSSROADS
    lua.eval("function(R, x, y) return R.Route(1, x, y, x + 20, y + 20) end")(R, x, y)  # (built at once: as it was)
    assert R.GraphReady(1)
    before = _graph_sig(lua, ns)
    R.WARM, R.SYNC_WALKS = True, False
    undo = lua.eval(_VM_CLOCK)(VM_PER_MS, VM_HOOK)
    try:
        R.RebuildGraph(1, "rebuild-test")
        clock = lua.eval("function() return debugprofilestop() end")
        worst, n = 0.0, 0
        while R.HasWork() and n < 40000:
            lua.execute("AGPS_T = AGPS_T + 1 / 60")
            a = clock()
            R.Pump(a + 1, clock)
            worst = max(worst, clock() - a)
            n += 1
        assert not R.HasWork(), "the rebuild never finished"
    finally:
        undo()
        R.WARM, R.SYNC_WALKS = False, True
    print(f"Kalimdor rebuilt in {n} slices, the worst {worst:.1f} ms")
    assert worst < CAP_MS, f"a slice of {worst:.1f} ms rebuilding Kalimdor's roads"
    assert _graph_sig(lua, ns) == before, "the rebuild made another network"


def test_a_long_walks_points_pause_by_the_clock(game):
    """(R.TurnsOver and R.FloorsAt over a long recorded walk, in a background job: paused when the slice is over)"""
    lua, ns = game
    R = ns.Router
    yields = lua.eval("""function(R, M)
      local dx, dy, dz, along = {}, {}, {}, { 0 }
      for q = 1, M do dx[q], dy[q], dz[q] = -450 + q, -2650, 92 end
      for q = 2, M do along[q] = q - 1 end
      local so = R.SliceOver
      R.SliceOver = function() return true end
      local co = coroutine.create(function()
        R.TurnsOver(dx, dy, dz, along, M)
        R.FloorsAt(1, dx, dy, M, dz)
      end)
      local n = 0
      while coroutine.status(co) ~= "dead" do
        assert(coroutine.resume(co))
        n = n + 1
      end
      R.SliceOver = so
      return n - 1
    end""")(R, 640)
    assert yields >= 640 // R.TRACK_POINT_BREATHE
