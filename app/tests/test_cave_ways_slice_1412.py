"""1.4.12 perf sweep: a route into Ironforge (a cave to the router) no longer runs ~15 ms past its slice.

RouteOne adds the ways out of the cave at the other end (R.CaveWaysOut) to the roads nearest an end: each was looked for
in the whole list, then the list sorted in one step (a sort can't pause). Walking into Ironforge on the slow client
(Kooki3z's settings, unsampled) the route searches ran 18-26 ms in slices of 1. Now a set of the roads listed, and the
sort pausing by the clock (R.SortPausing, Lua's own sort step for step: the same order, so the same routes).

The slice test failed on main."""

import pytest

lupa = pytest.importorskip("lupa.lua51")

from test_frame_budget import _VM_CLOCK, VM_PER_MS, VM_HOOK

GATE, INSIDE = (-5600.0, -480.0), (-4900.0, -960.0)  # (Dun Morogh by Ironforge's gate, a spot in the city)
SLICE_MS = 1
WORST_MS = 13  # (main: ~17.5 on this route, now ~11: most of the rest is R.HostileTownsNear, PR #1425's buckets)


@pytest.fixture(scope="module")
def game():
    from azerothgps.gameharness import start
    lua, ns = start(saved="UnitFactionGroup = function() return 'Alliance', 'Alliance' end; AGPS_LEVEL = 30\n")
    ns.CharDB().faction = "Alliance"
    return lua, ns


def test_sort_pausing_sorts_as_table_sort(game):
    lua, ns = game
    same = lua.execute("""
      local R = AGPS_NS.Router
      math.randomseed(7)
      for n = 0, 60 do
        local a, b = {}, {}
        for i = 1, n do
          local e = { dist = math.random(1, 9), edge = math.random(1, 40) }
          a[i], b[i] = e, e
        end
        table.sort(a, R.NearerEdge)
        R.SortPausing(b, R.NearerEdge)
        for i = 1, n do if a[i] ~= b[i] then return false end end
      end
      local t = { { 3 }, { 1 }, { 2 } }
      R.SortByFirst(t)
      return t[1][1] == 1 and t[3][1] == 3
    """)
    assert same


def test_a_route_into_ironforge_stays_near_its_slices(game):
    lua, ns = game
    R = ns.Router
    R.SYNC_WALKS = True
    R.Route(0, *GATE, *INSIDE)  # (the road network built first: not this test's)
    undo = lua.eval(_VM_CLOCK)(VM_PER_MS, VM_HOOK)
    try:
        R.WARM, R.SYNC_WALKS = True, False
        R.ClearSegMemo()
        out = lua.execute("""
          local R = AGPS_NS.Router
          local found
          R.Background("agps-test:ironforge", function() return R.Route(0, %f, %f, %f, %f) end,
            function(r) found = r end)
          local widths = {}
          for _ = 1, 20000 do
            if not R.HasWork() then break end
            local t0 = debugprofilestop()
            R.Pump(t0 + %d, debugprofilestop)
            widths[#widths + 1] = debugprofilestop() - t0
          end
          return widths, found ~= nil
        """ % (*GATE, *INSIDE, SLICE_MS))
        widths, found = [float(v) for v in out[0].values()], out[1]
        assert found
        assert max(widths) <= WORST_MS, sorted(widths)[-5:]
    finally:
        undo()
        R.WARM, R.SYNC_WALKS = False, True
