"""The road network's rebuild after a death: more stretches without a pause (1.4.12, the stutter lane).

With the corpse run's own slices in (#1427, the elite areas' #1397, the ground's decodes), Kooki3z's Barrens rebuild
still had slices over 8 ms on the slow client's clock:
- R.HostileTownsNear looked at every guard's and elite's circle on the continent for each point (R.EndsExempt, each of
  the rebuild's searches): 9.2 ms. The sweep lane's #1425 takes the circles from the buckets round the point; its
  test compares the guards' lists, "A" and "H". Here the lists with the elite areas avoided (R.EnemyKey's "H+20"), whose
  circles answer with their ways out (R.EliteExit), against every circle looked at.
- Bridges' sample of each group of roads went through Kalimdor's biggest group's nodes in one go: 8.3 ms. Now
  R.BridgeSamples looks at the clock every BRIDGE_NODE_BREATHE nodes, the same samples."""

import random

import pytest

from test_frame_budget import _VM_CLOCK, VM_HOOK, VM_PER_MS

pytest.importorskip("lupa.lua51")

SLICE_MS = 1
CAP_MS = 2.5


@pytest.fixture(scope="module")
def game():
    from azerothgps.gameharness import start
    lua, ns = start()
    lua.globals().AGPS_NS = ns
    ns.Router.HostileSide()  # (the elite areas' lists set up, R.EnemyKey's keys: InstallElites)
    return lua, ns


# (R.HostileTownsNear as it was: every circle looked at for each point)
_SCAN = """function(cont, side, ...)
  local R = AGPS_NS.Router
  local list = side and AGPS_NS.Hostile and AGPS_NS.Hostile[cont] and AGPS_NS.Hostile[cont][side]
  if not list then return nil end
  local town, out, pts = R.HostileTowns(cont, side), nil, { ... }
  local near, guardN = R.TOWN_NEAR, list.guardN or #list
  for p = 1, #pts - 1, 2 do
    local x, y = pts[p], pts[p + 1]
    local done
    for i = 1, #list - 2, 3 do
      local d = i > guardN and R.ELITE_NEAR or near
      if (list[i] - x) ^ 2 + (list[i + 1] - y) ^ 2 <= (list[i + 2] + d) ^ 2 then
        out = out or {}
        local t = town[i]
        if i <= guardN then
          out[t] = true
        elseif out[t] ~= true and not (done and done[t]) then
          done = done or {}
          done[t] = true
          local ex, ey = R.EliteExit(cont, side, t, x, y)
          if R.EliteWalled(cont, side, t, x, y) then
            out[t] = true
          else
            local f = out[t] or {}
            f[#f + 1], f[#f + 2], f[#f + 3], f[#f + 4] = x, y, ex, ey
            out[t] = f
          end
        end
      end
    end
  end
  return out
end"""

_SHOW = """function(out)
  if not out then return "nil" end
  local keys = {}
  for t in pairs(out) do keys[#keys + 1] = t end
  table.sort(keys)
  local s = {}
  for _, t in ipairs(keys) do
    local v = out[t]
    if v == true then s[#s + 1] = t .. "=T"
    else
      local f = {}
      for _, n in ipairs(v) do f[#f + 1] = string.format("%.6g", n) end
      s[#s + 1] = t .. "=" .. table.concat(f, ",")
    end
  end
  return table.concat(s, ";")
end"""


def _spots(lua, cont, side, n, seed):
    """(points round the circles, near and far, and their edges: where the answers change)"""
    rnd = random.Random(seed)
    lst = lua.eval(f"AGPS_NS.Hostile[{cont}]['{side}']")
    m = len(lst) // 3
    out = []
    for _ in range(n):
        i = rnd.randrange(m) * 3 + 1
        x, y, r = lst[i], lst[i + 1], lst[i + 2]
        far = rnd.choice((0, 0.5, 1, 1.2, 2)) * (r + rnd.uniform(0, 90))
        a = rnd.uniform(0, 6.283)
        import math
        out.append((x + far * math.cos(a), y + far * math.sin(a)))
    return out


# (the guards' with the elite areas avoided, R.EnemyKey's: the guards' own, "H" and "A", are #1425's test's)
@pytest.mark.parametrize("cont,side", [(1, "H+20"), (1, "A+20"), (0, "H+20"), (0, "A+20")])
def test_the_towns_and_elite_areas_near_a_walks_ends_are_the_same(game, cont, side):
    lua, ns = game
    R = ns.Router
    assert lua.eval(f"AGPS_NS.Hostile[{cont}]['{side}'] ~= nil"), "no list"
    elites = lua.eval(f"AGPS_NS.Hostile[{cont}]['{side}'].area ~= nil")
    scan, show = lua.eval(_SCAN), lua.eval(_SHOW)
    pts = _spots(lua, cont, side, 300, 1412 + cont)
    hits = ways = 0
    for k in range(0, len(pts) - 1, 2):
        (x1, y1), (x2, y2) = pts[k], pts[k + 1]
        want = show(scan(cont, side, x1, y1, x2, y2))
        got = show(R.HostileTownsNear(cont, side, x1, y1, x2, y2))
        assert got == want, (x1, y1, x2, y2)
        hits += want != "nil"
        ways += "," in want
        assert show(R.HostileTownsNear(cont, side, x1, y1)) == show(scan(cont, side, x1, y1))
    assert hits > 40  # (towns to compare)
    assert elites
    assert ways > 3  # (an elite area's ways out to compare)


def _groups(n_groups=6, big=40000, seed=1412):
    rnd = random.Random(seed)
    nodes, groups, order = [], {}, []
    for gi in range(n_groups):
        size = big if gi == 0 else rnd.randint(5, 400)
        cx, cy = rnd.uniform(-8000, 2000), rnd.uniform(-6000, 4000)
        g = []
        for _ in range(size):
            nodes += [cx + rnd.uniform(-2500, 2500), cy + rnd.uniform(-2500, 2500)]
            g.append(len(nodes) // 2)
        groups[gi + 1] = g
        order.append(gi + 1)
    return nodes, groups, order


def test_the_bridges_samples_pause_by_the_clock_and_are_the_same(game):
    lua, ns = game
    R = ns.Router
    nodes, groups, order = _groups()
    t = lua.table_from
    L_nodes, L_order = t(nodes), t(order)
    L_groups = lua.eval("{}")
    for k, g in groups.items():
        L_groups[k] = t(g)
    show = lua.eval("""function(s)
      local out = {}
      for gi, sm in ipairs(s) do out[gi] = table.concat(sm, ",") end
      return table.concat(out, ";")
    end""")
    want = show(R.BridgeSamples(L_order, L_groups, L_nodes))
    R.WARM, R.SYNC_WALKS = True, False
    undo = lua.eval(_VM_CLOCK)(VM_PER_MS, VM_HOOK)
    try:
        got, pauses, worst = lua.eval("""function(R, order, groups, nodes, per_ms, slice_ms)
          local res
          R.Background("bridge-samples-test", function() res = R.BridgeSamples(order, groups, nodes) return true end)
          local now = function() return AGPS_VM / per_ms end
          local pauses, worst = 0, 0
          while res == nil and pauses < 100000 do
            local a = AGPS_VM
            R.Pump(now() + slice_ms, now)
            worst = math.max(worst, (AGPS_VM - a) / per_ms)
            pauses = pauses + 1
          end
          return res, pauses, worst
        end""")(R, L_order, L_groups, L_nodes, VM_PER_MS, SLICE_MS)
    finally:
        undo()
        R.WARM, R.SYNC_WALKS = False, True
    print(f"the bridges' samples, {len(nodes) // 2} nodes: {pauses} slices, the longest {worst:.1f} ms")
    assert got is not None
    assert show(got) == want
    assert pauses > 3
    assert worst < CAP_MS, f"a slice of {worst:.1f} ms"
