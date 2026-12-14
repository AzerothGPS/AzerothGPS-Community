"""The map grown out of the minimap's square and back with a route: the route's line not worked out again in those frames
(1.4.12; Kooki3z: a stutter on each expand or collapse of the GPS map in Undercity, with a route).

After the art's lay was spread over frames (test_stutter_expand_undercity_1412, #1409), the grow's frames were still
30-32 ms with a route on the slow client's clock: the map's redraw at its new scale, then the square's second map's first
redraw (G.SquareKeptOut), each worked the route's line out piece by piece, 5-8 ms of each frame for 83 points out of
Undercity. Now the line as it was drawn just before the key (G.KeepRouteLines) is moved and scaled onto each map's new
view in its next redraw (G.AddKeptRoute), and worked out for real at that map's redraw after, at its own rate.

Here, the route from Undercity's Trade Quarter to Brill, the map grown and shrunk 4 times: the worst frame was 31.7 ms
with #1409 alone and is 26.7 now; the route's share of a toggle's frames was up to 8.3 ms and is under 2.5. The line
comes back whole within a second, the same as a fresh redraw draws it."""

import pytest

from test_frame_budget import _VM_CLOCK, VM_HOOK, VM_PER_MS
from test_stutter_expand_undercity_1412 import FPS, _frames, _settle, game  # noqa: F401 (the fixture)

BRILL = (2254.0, 293.0)
CAP_MS = 29  # (worst frame of the grows and shrinks with the route: 31.7 with #1409 alone, 26.7 now)
ROUTE_MS = 3.5  # (the route's share of one of those frames: up to 8.3 before, 2.2 now)


def _route(lua, ns):
    N = ns.Nav
    if not N.route:
        N.SetStops(lua.eval(f"{{ {{ x = {BRILL[0]}, y = {BRILL[1]}, cont = 0, name = 'Brill' }} }}"), False, "red")
    return N


def _segs(lua):
    return lua.eval("""(function()
      local pool, n = AGPS_NS.GPS.DrawnSegs()
      local out = {}
      for i = 1, n do
        local s = pool[i]
        if s[14] then
          local c = s[5]
          if type(c) == "table" then c = string.format("%.3f,%.3f,%.3f", c[1], c[2], c[3]) end
          out[#out + 1] = string.format("%.2f %.2f %.2f %.2f %s %s %s", s[1], s[2], s[3], s[4], tostring(c),
            tostring(s[6]), tostring(s[9]))
        end
      end
      return table.concat(out, "\\n")
    end)()""")


def test_growing_and_shrinking_the_map_with_a_route_no_frame_over_budget(game):
    lua, ns = game
    G, R = ns.GPS, ns.Router
    N = _route(lua, ns)  # (worked out at once, the tests' way)
    R.WARM, R.SYNC_WALKS = True, False
    undo = lua.eval(_VM_CLOCK)(VM_PER_MS, VM_HOOK)
    try:
        _settle(lua, ns)
        assert N.route and G.mmState.on
        route_ms = lambda: float(ns.perf["redraw: route (incl. calculation)"].total) if ns.perf[
            "redraw: route (incl. calculation)"] else 0.0
        worst, worst_route = 0.0, 0.0
        for on in (True, False, True, False):
            a = lua.eval("AGPS_VM")
            G.SetMinimapExpanded(on, True)  # (the key press, in its own frame)
            worst = max(worst, (lua.eval("AGPS_VM") - a) / VM_PER_MS)
            for _ in range(4):  # (the frames of the toggle's own redraws, both maps')
                r0 = route_ms()
                worst = max(worst, _frames(lua, ns, 1, on))
                worst_route = max(worst_route, route_ms() - r0)
            worst = max(worst, _frames(lua, ns, FPS * 2, on))
        print(f"with a route, grown and shrunk 4 times: worst frame {worst:.1f} ms, the route's {worst_route:.1f} ms")
        assert worst_route < ROUTE_MS, f"the route's line took {worst_route:.1f} ms of a toggle's frame"
        assert worst < CAP_MS, f"a frame of {worst:.1f} ms growing or shrinking the map with a route"
    finally:
        undo()
        R.WARM, R.SYNC_WALKS = False, True


def test_the_line_comes_back_whole_within_a_second(game):
    lua, ns = game
    G, R = ns.GPS, ns.Router
    _route(lua, ns)
    R.WARM, R.SYNC_WALKS = True, False
    undo = lua.eval(_VM_CLOCK)(VM_PER_MS, VM_HOOK)
    try:
        _settle(lua, ns)
        for on in (True, False):
            G.SetMinimapExpanded(on, True)
            _frames(lua, ns, FPS, on)
            now = _segs(lua)
            assert now, "no route line drawn"
            G.keepRoute = False
            try:
                G.Redraw()
                _frames(lua, ns, 3, on)
                fresh = _segs(lua)
            finally:
                G.keepRoute = True
            assert now == fresh, f"the line a second after {'growing' if on else 'shrinking'} isn't the whole one"
    finally:
        undo()
        R.WARM, R.SYNC_WALKS = False, True


def test_the_kept_line_lands_where_the_new_view_draws_it(game):
    """(G.AddKeptRoute's move and scale: zoomed out with the lines unmerged, every kept piece is one a fresh redraw
    draws, to a hundredth of a unit)"""
    lua, ns = game
    G = ns.GPS
    _route(lua, ns)
    st = ns.settings.gps
    zoom, merge = st.zoom, G.lineMerge
    G.lineMerge = False
    try:
        G.Redraw()
        G.Update()
        G.KeepRouteLines()
        G.SetZoom(zoom * 1.6)
        G.Update()  # (the kept line, moved and scaled)
        kept = [tuple(float(v) for v in ln.split()[:4]) for ln in _segs(lua).split("\n") if ln]
        G.Update()  # (worked out for real)
        fresh = [tuple(float(v) for v in ln.split()[:4]) for ln in _segs(lua).split("\n") if ln]
        assert len(kept) > 5 and len(fresh) >= len(kept)
        miss = [k for k in kept if not any(max(abs(a - b) for a, b in zip(k, f)) <= 0.02 for f in fresh)]
        assert not miss, f"{len(miss)} of {len(kept)} kept pieces off where the new view draws them: {miss[:3]}"
    finally:
        G.lineMerge = merge
        G.SetZoom(zoom)
        G.Redraw()
        G.Update()
