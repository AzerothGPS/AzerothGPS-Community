"""The saved nodes near the map's view found without a hitch: their grid built in the background, and a node
gathered put into it (1.4.12, the load hitches; the whole addon, gameharness).

Lay.NodesNear looks a continent's saved gathering nodes up in a grid (Lay.NEAR_CELL_YD cells). On main the grid was
built in one go in the first redraw after login: 9 ms of that frame for 8,000 nodes on the slow client's clock (Kooki3z
has 7,598 in Eastern Kingdoms), and built again from nothing in the redraw after every node gathered (the list one
longer). Now in a frame of the game's it is built in a background job (pausing; Lay.NODES_LATER), the nodes drawn when
it lands, and a node added at the end goes in as it is. The nodes found are the same.

The frames go by the slow client's instruction clock (test_frame_budget's _VM_CLOCK, VM_PER_MS)."""

import random

import pytest

from test_frame_budget import _VM_CLOCK, VM_HOOK, VM_PER_MS

NODES = 8000
ASK_MS = 1.5  # (a look in a frame; on main 9 ms when the grid was built in it, and again after a node was added)
SLICE_MS, OVER_MS = 5, 4  # (the background job's slices, R.Pump's)
SPOTS = [(2250.0, 250.0, 600.0), (-1000.0, 1500.0, 900.0), (3000.0, -2500.0, 300.0), (0.0, 0.0, 1500.0)]


@pytest.fixture(scope="module")
def game():
    pytest.importorskip("lupa.lua51")
    from azerothgps.gameharness import start

    lua, ns = start()
    return lua, ns


def _list(lua, seed):
    rng = random.Random(seed)
    return lua.eval("""function(n, r)
      local t = {}
      for i = 1, n do t[i] = { r(), r(), 'Peacebloom', 'herb', 1 } end
      return t
    end""")(NODES, lambda: rng.uniform(-4000, 4000))


def _yardstick(lst, cx, cy, reach):
    out = []
    for i in range(1, len(lst) + 1):
        n = lst[i]
        if abs(n[1] - cx) <= reach and abs(n[2] - cy) <= reach:
            out.append(i)
    return out


def _timed(lua):
    return lua.eval("""function(L, l, cx, cy, reach)
      local a = AGPS_VM
      local o = L.NodesNear(l, cx, cy, reach)
      local ms = (AGPS_VM - a) / %d
      local pos = {}
      for i, n in ipairs(l) do pos[n] = i end
      local idx = {}
      for j, n in ipairs(o) do idx[j] = pos[n] end
      return ms, idx
    end""" % VM_PER_MS)


def test_the_first_look_in_a_frame_builds_the_grid_in_slices_and_then_finds_the_same_nodes(game):
    lua, ns = game
    L, R = ns.Layers, ns.Router
    lst = _list(lua, 1412)
    timed = _timed(lua)
    pump = lua.eval("""function(R, ms)
      local a = AGPS_VM
      R.Pump(debugprofilestop() + ms, debugprofilestop)
      return (AGPS_VM - a) / %d
    end""" % VM_PER_MS)
    cx, cy, reach = SPOTS[0]
    undo = lua.eval(_VM_CLOCK)(VM_PER_MS, VM_HOOK)
    R.WARM, R.SYNC_WALKS = True, False  # (the game's way)
    try:
        asked, _ = timed(L, lst, cx, cy, reach)
        worst, n = 0, 0
        while R.HasWork() and n < 1000:
            worst = max(worst, pump(R, SLICE_MS))
            n += 1
        looks = []
        for k in range(len(SPOTS)):
            cx, cy, reach = SPOTS[k]
            ms, idx = timed(L, lst, cx, cy, reach)
            looks.append(ms)
            assert [idx[i] for i in range(1, len(idx) + 1)] == _yardstick(lst, cx, cy, reach)
    finally:
        undo()
        R.WARM, R.SYNC_WALKS = False, True
    print(f"the first look {asked:.1f} ms; built in {n} slices, the worst {worst:.1f} ms; then {max(looks):.1f} ms")
    assert asked < ASK_MS, f"the first look ran {asked:.1f} ms (the grid built in its frame)"
    assert worst < SLICE_MS + OVER_MS
    assert max(looks) < ASK_MS


def test_in_the_tests_way_the_first_look_finds_them_at_once(game):
    lua, ns = game
    lst = _list(lua, 99)
    timed = _timed(lua)
    cx, cy, reach = SPOTS[1]
    _, idx = timed(ns.Layers, lst, cx, cy, reach)
    assert [idx[i] for i in range(1, len(idx) + 1)] == _yardstick(lst, cx, cy, reach)


def test_a_node_gathered_goes_into_the_grid_and_one_taken_out_starts_it_again(game):
    lua, ns = game
    L = ns.Layers
    lst = _list(lua, 7)
    timed = _timed(lua)
    cx, cy, reach = SPOTS[0]
    for _ in range(10):  # (the grid built)
        timed(L, lst, cx, cy, reach)
    undo = lua.eval(_VM_CLOCK)(VM_PER_MS, VM_HOOK)
    try:
        lua.eval("function(l) l[#l + 1] = { 2260, 260, 'Peacebloom', 'herb', 1 } end")(lst)
        ms, idx = timed(L, lst, cx, cy, reach)
    finally:
        undo()
    print(f"after a node gathered: {ms:.1f} ms")
    assert [idx[i] for i in range(1, len(idx) + 1)] == _yardstick(lst, cx, cy, reach)
    assert len(lst) in [idx[i] for i in range(1, len(idx) + 1)]
    assert ms < ASK_MS, f"the look after a node was gathered ran {ms:.1f} ms (the grid built again)"
    # one taken out (an imported node deleted): the nodes after it move up; still the same nodes found
    lua.eval("function(l) table.remove(l, 1) end")(lst)
    for k in range(10):
        cx, cy, reach = SPOTS[k % len(SPOTS)]
        ms, idx = timed(L, lst, cx, cy, reach)
        assert [idx[i] for i in range(1, len(idx) + 1)] == _yardstick(lst, cx, cy, reach)
