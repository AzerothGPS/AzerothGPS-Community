"""1.4.12 perf sweep: Router.HostileTownsNear looks only at the guards in the buckets round each point.

It looked at every guard and elite circle on the continent for each point asked about, ~0.7 ms of the slow client's
clock a call: the Shopping List's vendors (each seller's town) ~100 ms, and a farming loop's legs (each terrain search's
ends, Router.EndsExempt) a few ms a leg in the frame. Now only the circles in the guards' buckets (HostileBuckets, made
with the towns) round each point, in the same order: the same answers.

The cost check failed on main."""

import random

import pytest

from test_frame_budget import VM_HOOK, VM_PER_MS, _VM_CLOCK

CALL_MS = 0.15  # a call's average on the slow client, points by the guards (main: 0.71 ms, now 0.05)

# Every guard on the continent, each point (the old way): the answers compared with.
BRUTE = """
return function(cont, side, x, y)
  local R = AGPS_NS.Router
  local list = side and AGPS_NS.Hostile and AGPS_NS.Hostile[cont] and AGPS_NS.Hostile[cont][side]
  if not list then return nil end
  local town, out = R.HostileTowns(cont, side), nil
  local near, guardN = R.TOWN_NEAR, list.guardN or #list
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
  return out
end
"""


def _game():
    pytest.importorskip("lupa.lua51")
    from azerothgps.gameharness import start
    lua, ns = start()
    return lua, ns


def _plain(v):
    if v is None:
        return None
    out = {}
    for k, w in v.items():
        out[k] = True if w is True else tuple(float(x) for x in w.values())
    return out


def _points(ns, cont, side, rnd):
    """Points on and round the guards and elites (in, at the edge, just out) and anywhere on the continent."""
    lst = ns.Hostile[cont][side]
    n = len(lst)
    pts = []
    for _ in range(400):
        i = rnd.randrange(0, n // 3) * 3 + 1
        x, y, r = lst[i], lst[i + 1], lst[i + 2]
        d = r + rnd.choice((0, 10, 19.9, 20, 20.1, 40, 59.9, 60, 60.1, 90, 150)) * rnd.choice((0, 0.5, 1))
        a = rnd.random() * 6.283
        import math
        pts.append((x + d * math.cos(a), y + d * math.sin(a)))
    for _ in range(200):
        pts.append((rnd.uniform(-12000, 12000), rnd.uniform(-12000, 12000)))
    return pts


def test_the_same_towns_as_every_guard_looked_at():
    lua, ns = _game()
    R = ns.Router
    brute = lua.execute(BRUTE)
    rnd = random.Random(1412)
    checked = 0
    for cont in (0, 1):
        for side in ("A", "H"):
            if not (ns.Hostile[cont] and ns.Hostile[cont][side]):
                continue
            for x, y in _points(ns, cont, side, rnd):
                assert _plain(R.HostileTownsNear(cont, side, x, y)) == _plain(brute(cont, side, x, y)), (cont, side, x, y)
                checked += 1
    assert checked >= 2000
    # (two points at once: each point's own, together)
    x1, y1, x2, y2 = -1000.0, 1500.0, 1600.0, -4400.0
    a = _plain(R.HostileTownsNear(1, "A", x1, y1, x2, y2)) or {}
    b = {**(_plain(brute(1, "A", x1, y1)) or {}), **(_plain(brute(1, "A", x2, y2)) or {})}
    assert set(a) == set(b)


def test_a_call_is_cheap_on_the_slow_client():
    lua, ns = _game()
    R = ns.Router
    rnd = random.Random(7)
    pts = _points(ns, 1, "A", rnd)[:300]
    R.HostileTownsNear(1, "A", 0.0, 0.0)  # (the towns and buckets made first: once a continent)
    undo = lua.eval(_VM_CLOCK)(VM_PER_MS, VM_HOOK)
    try:
        clock = lua.eval("function() return debugprofilestop() end")
        a = clock()
        for x, y in pts:
            R.HostileTownsNear(1, "A", x, y)
        each = (clock() - a) / len(pts)
    finally:
        undo()
    print(f"HostileTownsNear: {each * 1000:.1f} us a call")
    assert each < CALL_MS, f"a HostileTownsNear call ran {each:.2f} ms on the slow client"
