"""Walking a long route, a redraw no longer cuts the route's first part into chunks again (1.4.12, a performance release:
the steady cost of a long route's redraw while walking, the map's full redraw G.GLIDE_HZ times a second).

Nav trims the walked part behind the player off the route's first part every Nav.TRIM_MOVED_YD (2 yd): a new part each
time, its points after the first the whole part's (Nav.trimmedOf). G.EachSegmentNear's chunks are kept per part, so
each trim cut the new part afresh: every point of its walk taken to the view's coordinates (Geo.ToContinent) and its
bounds worked out again, a few times a second, for the map, the minimap and the stairs icons alike; and its swims
(Nav.SwimSpans) were looked up again piece by piece near the player. Now a trimmed part's pieces after the first are
read from the whole part's chunks and swims, kept (G.TrimmedChunks, G.TrimmedNear); its first piece, from the player, on
its own.

Measured by the slow client's instruction clock (test_frame_budget's _VM_CLOCK, VM_PER_MS: the same on every machine
and run), walking a 21 km route on foot from Brill to Stormwind (655 points) at a run, the map redrawn 5 times a
second. G.EachSegmentNear's own work (its callbacks' not counted) was 1.5 ms of each 8.0 ms redraw on main, now 0.1; the
whole redraw 8.0 then 6.7 ms. The pieces given near the view are the same, as are the segments drawn."""

import math

import pytest

from test_frame_budget import _VM_CLOCK, VM_HOOK, VM_PER_MS

STORMWIND = (-8913.0, 554.0)
HZ = 5  # (G.GLIDE_HZ: the map's full redraws a second walking)
RUN = 7.0  # (yards a second)
REDRAWS = 60
OWN_MS = 0.5  # (G.EachSegmentNear's own share of a redraw, slow-client ms: 1.5 on main, 0.1 now)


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


def test_walking_a_long_route_the_route_near_the_view_costs_little_of_each_redraw(game):
    lua, ns, walk = game
    # (G.EachSegmentNear's own work: its time less its callbacks')
    lua.execute("""
      AGPS_ESN, AGPS_ESN_FN = 0, 0
      local G = AGPS_NS.GPS
      local each = G.EachSegmentNear
      AGPS_ESN_REAL = each
      G.EachSegmentNear = function(route, view, x, y, radius, fn)
        local a = AGPS_VM
        each(route, view, x, y, radius, function(...)
          local b = AGPS_VM
          fn(...)
          AGPS_ESN_FN = AGPS_ESN_FN + (AGPS_VM - b)
        end)
        AGPS_ESN = AGPS_ESN + (AGPS_VM - a)
      end""")
    undo = lua.eval(_VM_CLOCK)(VM_PER_MS, VM_HOOK)
    try:
        total = []
        for _ in range(REDRAWS):
            x, y = next(walk)
            lua.execute(f"AGPS_T = AGPS_T + {1 / HZ}; AGPS_POS[1], AGPS_POS[2] = {x}, {y}")
            a = lua.eval("AGPS_VM")
            ns.GPS.Update()
            total.append((lua.eval("AGPS_VM") - a) / VM_PER_MS)
        own = (float(lua.eval("AGPS_ESN")) - float(lua.eval("AGPS_ESN_FN"))) / VM_PER_MS / len(total)
    finally:
        undo()
        lua.execute("AGPS_NS.GPS.EachSegmentNear = AGPS_ESN_REAL")
    steady = sorted(total)[len(total) // 2]
    print(f"G.EachSegmentNear's own {own:.2f} ms a redraw; redraw median {steady:.2f} ms")
    assert own < OWN_MS, f"the route near the view took {own:.2f} ms of each redraw (median redraw {steady:.2f} ms)"


def _on(lua, ns, walk, redraws):
    """`redraws` redraws walked on, and on till the route's first part is a trimmed one (a route worked out again
    starts at the player: trimmed after TRIM_MOVED_YD more); the spot reached."""
    k = 0
    while True:
        x, y = next(walk)
        lua.execute(f"AGPS_T = AGPS_T + {1 / HZ}; AGPS_POS[1], AGPS_POS[2] = {x}, {y}")
        ns.GPS.Update()
        k += 1
        if k >= redraws and ns.Nav.trimmedOf[ns.Nav.route.parts[1]]:
            return x, y
        assert k < redraws + 10, "the route's first part not trimmed as followed"


def _near(lua, ns, view, x, y, radius):
    """G.EachSegmentNear's pieces wholly or partly in the box `radius` round (x, y): each one's ends, kind, piece, part
    (the trimmed part's own, or not), yards along and floors."""
    return lua.eval("""function(G, route, view, x, y, radius)
      local out = {}
      G.EachSegmentNear(route, view, x, y, radius, function(x1, y1, x2, y2, kind, stop, partCont, along, f1, f2, part, i)
        if math.max(x1, x2) >= x - radius and math.min(x1, x2) <= x + radius and math.max(y1, y2) >= y - radius
            and math.min(y1, y2) <= y + radius then
          out[#out + 1] = { x1, y1, x2, y2, kind or -1, stop or -1, partCont, along, f1 or -1, f2 or -1,
            tostring(part), i }
        end
      end)
      return out
    end""")(ns.GPS, ns.Nav.route, view, x, y, radius)


def test_the_pieces_near_the_view_are_the_same_read_from_the_whole_part(game):
    lua, ns, walk = game
    G, N = ns.GPS, ns.Nav
    checked = 0
    for _ in range(12):
        x, y = _on(lua, ns, walk, 40)  # (followed: the first part trimmed to here)
        part = N.route.parts[1]
        assert N.trimmedOf[part], "the route's first part not trimmed as followed"
        for radius in (60.0, 400.0, 2500.0):
            G.trimChunks = True
            now = _near(lua, ns, 0, x, y, radius)
            G.trimChunks = False
            try:
                was = _near(lua, ns, 0, x, y, radius)
            finally:
                G.trimChunks = True
            assert len(now) == len(was) > 0, (x, y, radius)
            for k in range(1, len(now) + 1):
                a, b = now[k], was[k]
                assert [a[j] for j in (1, 2, 3, 4, 5, 6, 7, 9, 10, 11, 12)] == \
                    [b[j] for j in (1, 2, 3, 4, 5, 6, 7, 9, 10, 11, 12)], (x, y, radius, k)
                assert abs(a[8] - b[8]) < 1e-6, (x, y, radius, k, a[8], b[8])
            checked += 1
    assert checked == 36


def _segs(lua):
    return lua.eval("""(function()
      local pool, n = AGPS_NS.GPS.DrawnSegs()
      local out = {}
      for i = 1, n do
        local s = pool[i]
        local c = s[5]
        if type(c) == "table" then c = string.format("%.4f,%.4f,%.4f", c[1], c[2], c[3]) end
        out[i] = string.format("%.3f %.3f %.3f %.3f %s %s %s %s %s %.3f", s[1], s[2], s[3], s[4], tostring(c),
          tostring(s[6]), tostring(s[7]), tostring(s[9]), tostring(s[10]), s[12] or -1)
      end
      return table.concat(out, "\\n")
    end)()""")


def test_the_map_draws_the_same_segments_walking(game):
    lua, ns, walk = game
    G, N = ns.GPS, ns.Nav
    for _ in range(8):
        x, y = _on(lua, ns, walk, 40)
        assert N.trimmedOf[N.route.parts[1]]
        now = _segs(lua)
        assert now
        G.trimChunks, N.trimSwims = False, False
        try:
            G.Update()
            was = _segs(lua)
        finally:
            G.trimChunks, N.trimSwims = True, True
        assert now == was, (x, y)
