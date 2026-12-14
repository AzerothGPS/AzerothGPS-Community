"""Walking a long route, the walk ahead (Turns.Ahead: the map's panel and the arrow's next turns, the arrow's aim) is no
longer made again point by point at every trim (1.4.12, a performance release: the steady cost of a long route's redraw
while walking).

Nav trims the walked part behind the player off the route's first part every Nav.TRIM_MOVED_YD (2 yd). Each ask after a
trim (the map's panel twice a second, the arrow window 4 times) made the walk's path again (Turns.Path, every point of
the walk: its yards along, heights and floors), and Turns.AheadFull checked the trim by summing the whole trimmed part's
length again. Now the path is cut from the whole walk's, kept (Turns.FollowedPath), and a trim Nav made itself
(Nav.trimmedOf) isn't measured again.

Measured by the slow client's instruction clock (test_frame_budget's _VM_CLOCK, VM_PER_MS: the same on every machine and
run), walking a 21 km route on foot from Brill to Stormwind (655 points) at a run, the map redrawn 5 times a second:
Turns.Ahead took 1.05 ms of each redraw on average on main (2-3 ms in the redraws it ran in), 0.41 now (the redraws a
new route came in left out). The path is the same as Turns.Path makes."""

import math

import pytest

from test_frame_budget import _VM_CLOCK, VM_HOOK, VM_PER_MS

STORMWIND = (-8913.0, 554.0)
HZ = 5  # (G.GLIDE_HZ: the map's full redraws a second walking)
RUN = 7.0  # (yards a second)
REDRAWS = 60
AHEAD_MS = 0.7  # (Turns.Ahead's share of a redraw on average, slow-client ms: 1.05 on main, 0.41 now)


@pytest.fixture(scope="module")
def game():
    pytest.importorskip("lupa.lua51")
    from azerothgps.gameharness import start

    lua, ns = start()
    G, N, st = ns.GPS, ns.Nav, ns.settings.gps
    N.FUN = False
    st.useFlights, st.avoidHighZones, st.avoidHostile = False, False, False
    for t in list((ns.Transports or lua.eval("{}")).values()):  # (on foot all the way: rides left out)
        N.skipRides[N.RideKey(t)] = True
    lua.execute("AGPS_T = 1000")
    N.SetStops(lua.eval(f"{{ {{ x = {STORMWIND[0]}, y = {STORMWIND[1]}, cont = 0, name = 'Stormwind' }} }}"), False,
               "red")
    for _ in range(60):
        lua.execute("AGPS_T = AGPS_T + 3.5")
        G.Update()
    r = N.route
    assert r and r.totalYards > 15000 and len(r.parts) == 1
    part = r.parts[1]
    pts = [(part.pts[i], part.pts[i + 1]) for i in range(1, len(part.pts), 2)]
    assert len(pts) > 400
    walk = iter(_walk(pts, RUN / HZ)[1:])  # (the spots walked by the tests in turn, a redraw's apart)
    return lua, ns, walk


def _walk(pts, yards):
    """Points `yards` apart along the polyline `pts`."""
    out, cur, seg, left = [], pts[0], 0, 0.0
    while seg < len(pts) - 1:
        while left > 0 and seg < len(pts) - 1:
            d = math.dist(cur, pts[seg + 1])
            if d <= left:
                cur, seg, left = pts[seg + 1], seg + 1, left - d
            else:
                f = left / d
                cur = (cur[0] + (pts[seg + 1][0] - cur[0]) * f, cur[1] + (pts[seg + 1][1] - cur[1]) * f)
                left = 0
        out.append(cur)
        left += yards
    return out


def test_walking_a_long_route_the_walk_ahead_costs_little_of_each_redraw(game):
    lua, ns, walk = game
    lua.execute("""
      AGPS_AH = 0
      local T = AGPS_NS.Turns
      local f = T.Ahead
      AGPS_AH_REAL = f
      T.Ahead = function(...)
        local a = AGPS_VM
        local p, ms = f(...)
        AGPS_AH = AGPS_AH + (AGPS_VM - a)
        return p, ms
      end""")
    undo = lua.eval(_VM_CLOCK)(VM_PER_MS, VM_HOOK)
    N = ns.Nav
    try:
        total, ahead = [], []
        for _ in range(REDRAWS):
            x, y = next(walk)
            lua.execute(f"AGPS_T = AGPS_T + {1 / HZ}; AGPS_POS[1], AGPS_POS[2] = {x}, {y}")
            was, a, h = str(N.route), lua.eval("AGPS_VM"), lua.eval("AGPS_AH")
            ns.GPS.Update()
            if str(N.route) == was:  # (the route worked out again: its new turns' own frame, not the walk's)
                total.append((lua.eval("AGPS_VM") - a) / VM_PER_MS)
                ahead.append((lua.eval("AGPS_AH") - h) / VM_PER_MS)
        assert len(ahead) > REDRAWS * 0.8
        ahead = sum(ahead) / len(ahead)
    finally:
        undo()
        lua.execute("AGPS_NS.Turns.Ahead = AGPS_AH_REAL")
    steady = sorted(total)[len(total) // 2]
    print(f"Turns.Ahead {ahead:.2f} ms a redraw on average; redraw median {steady:.2f} ms, worst {max(total):.2f}")
    assert ahead < AHEAD_MS, f"the walk ahead took {ahead:.2f} ms of each redraw (median redraw {steady:.2f} ms)"


def test_the_walk_ahead_cut_from_the_whole_walk_is_what_turns_path_makes(game):
    lua, ns, walk = game
    N, T = ns.Nav, ns.Turns
    same = lua.eval("""function(T, route)
      local a, b = T.FollowedPath(route), T.Path(route)
      if not a then return "none" end
      for _, k in ipairs({ "cont", "ends", "ride", "from" }) do
        if a[k] ~= b[k] then return k end
      end
      if math.abs(a.total - b.total) > 1e-6 then return "total" end
      for _, k in ipairs({ "pts", "kinds", "zs", "fz", "srcPart", "srcI" }) do
        local x, y = a[k], b[k]
        if #x ~= #y then return k .. " length " .. #x .. " " .. #y end
        for i = 1, math.max(#x, #y) do
          if x[i] ~= y[i] then return k .. " " .. i end
        end
      end
      if #a.cum ~= #b.cum then return "cum length" end
      for i = 1, #a.cum do
        if math.abs(a.cum[i] - b.cum[i]) > 1e-6 then return "cum " .. i end
      end
      return true
    end""")
    seen = 0
    for k in range(300):
        x, y = next(walk)
        lua.execute(f"AGPS_T = AGPS_T + {1 / HZ}; AGPS_POS[1], AGPS_POS[2] = {x}, {y}")
        ns.GPS.Update()
        r = N.route
        if k % 10 == 0 and N.trimmedOf[r.parts[1]]:
            T.Ahead(r, "Stormwind")  # (the whole walk's kept for this route)
            got = same(T, r)
            assert got is True, (k, got)
            seen += 1
    assert seen >= 20
