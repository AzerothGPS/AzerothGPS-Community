"""The map's caves' ways in (G.CaveEntrances) are merged by name without looking at every kept one (the stutter sweep,
2026-12-09, Kooki3z: "not having fps drop for players is more important").

Ways in of the same name closer than CAVE_SAME_YD are one (SameNameMerge). Each against every kept one, a continent's were
about 36 ms of the map's first draw on it, the slow client's clock. Now by buckets: the same ones kept, in the same order."""

import pytest

from test_frame_budget import _VM_CLOCK, VM_HOOK, VM_PER_MS

BUDGET_MS = 8

# (the old merge, every way in against every kept one: what the buckets must agree with)
ALL_PAIRS = """
return function(list, yd)
  local near2, out = yd ^ 2, {}
  for _, m in ipairs(list) do
    local dup = false
    for _, o in ipairs(out) do
      if o.name == m.name and (o.x - m.x) ^ 2 + (o.y - m.y) ^ 2 < near2 then dup = true break end
    end
    if not dup then out[#out + 1] = m end
  end
  return out
end
"""


@pytest.fixture(scope="module")
def game():
    pytest.importorskip("lupa.lua51")
    from azerothgps.gameharness import start
    return start()


def test_cave_ways_in_merge_fast_and_the_same(game):
    lua, ns = game
    G = ns.GPS
    cont = 1
    caves = ns.Caves[cont] if ns.Caves else None
    if not caves:
        pytest.skip("no caves data")
    # (the raw ways in, as G.CaveEntrances lists them before the merge)
    raw = lua.eval("""function(caves, L)
      local list = {}
      for _, c in ipairs(caves) do
        local name, w = c[1] ~= "" and c[1] or "Cave", c[5]
        if type(w) == "table" then
          for k = 1, #w - 1, 2 do list[#list + 1] = { x = w[k], y = w[k + 1], name = name, key = c[2] } end
        end
      end
      return list
    end""")(caves, None)
    want = lua.execute(ALL_PAIRS)(raw, G.CAVE_SAME_YD)
    undo = lua.eval(_VM_CLOCK)(VM_PER_MS, VM_HOOK)
    try:
        a = lua.eval("AGPS_VM")
        got = G.CaveEntrances(cont)
        ms = (lua.eval("AGPS_VM") - a) / VM_PER_MS
    finally:
        undo()
    key = lua.eval("function(l) local t = {} for i, m in ipairs(l) do t[i] = m.name .. '@' .. m.x .. ',' .. m.y end return table.concat(t, ';') end")
    assert key(got) == key(want)
    assert ms < BUDGET_MS, f"the continent's ways in took {ms:.0f} ms to merge"
