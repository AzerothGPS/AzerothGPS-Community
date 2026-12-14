"""A new route's lines built over a few redraws, not all in its first (1.4.12; the whole addon, gameharness).

With Kooki3z's saved data on the slow client's clock, the world map's first frame with a route built every stretch of it
in view at once: ~5 ms of an 18 ms frame. Now each redraw builds stretches for up to G.ROUTE_LINES_MS, nearest along the
route first; the rest are left for the next frames' redraws (G.LinesSoon), the ones built kept (G.KeepRouteSet) and
placed again meanwhile. Once all are in, the lines are a fresh redraw's. Tests that route at once (SYNC_WALKS) build
them all in one redraw, as before."""

import pytest

from test_frame_budget import _VM_CLOCK, VM_HOOK, VM_PER_MS
from test_redraw_keep_lines_1412 import _fresh, _snap, walk  # noqa: F401

TOL = 0.01
FIRST_CAP_MS = 4.5  # (a redraw's stretches while some are left: 1 ms built, the kept ones placed, the rest passed by;
# all at once at this zoom: 7.3 ms)

CB = """function(G)
  AGPS_CB, AGPS_CB_WAS = 0, G.EachSegmentNear
  G.EachSegmentNear = function(route, view, x, y, r, fn, ...)
    return AGPS_CB_WAS(route, view, x, y, r, function(...)
      local a = AGPS_VM; fn(...); AGPS_CB = AGPS_CB + (AGPS_VM - a)
    end, ...)
  end
  return function() G.EachSegmentNear = AGPS_CB_WAS end
end"""


def _first_redraws(lua, ns, budget):
    """The route drawn as new at a wide zoom, in the game's way of routing: each redraw's stretch time (ms) till none
    are left, and the lines then."""
    G, R = ns.GPS, ns.Router
    G.ROUTE_LINES_MS = budget
    R.WARM, R.SYNC_WALKS = True, False
    undo_cb = lua.eval(CB)(G)
    undo = lua.eval(_VM_CLOCK)(VM_PER_MS, VM_HOOK)
    out = []
    try:
        G.routeKeep = None  # (nothing kept: a new route's first redraw)
        for _ in range(40):
            lua.execute("AGPS_T = AGPS_T + 0.02")
            c = lua.eval("AGPS_CB")
            G.overlayDue = None
            G.Update()
            out.append((float(lua.eval("AGPS_CB")) - float(c)) / VM_PER_MS)
            if not G.linesLeft:
                break
            assert G.overlayDue  # (the next frame's redraw asked for: G.LinesSoon)
    finally:
        undo()
        undo_cb()
        R.WARM, R.SYNC_WALKS = False, True
        G.ROUTE_LINES_MS = 1
    return out


def _same(a, b):
    assert len(a) == len(b)
    for p, q in zip(a, b):
        assert p[4] == q[4]
        assert all(abs(p[k] - q[k]) <= TOL for k in range(4)), (p, q)


def test_a_new_routes_lines_come_over_a_few_redraws_and_end_as_a_fresh_redraw(walk):  # noqa: F811
    lua, ns, spots = walk
    G = ns.GPS
    x, y = spots[0]
    lua.execute(f"AGPS_POS[1], AGPS_POS[2] = {x}, {y}")
    G.SetZoom(ns.settings.gps.zoom * 4)  # (wide: a long stretch of the route in view, as in the world map)
    try:
        ms = _first_redraws(lua, ns, 1)
        assert 2 <= len(ms) < 40, ms  # (more than a redraw's worth at this zoom, a frame each)
        assert max(ms) < FIRST_CAP_MS, ms
        assert not G.linesLeft
        got = _snap(lua, G)
        _same(got, _fresh(lua, G))
        # (as before: all in the first redraw, over the cap at this zoom)
        whole = _first_redraws(lua, ns, None)
        assert len(whole) == 1 and whole[0] > FIRST_CAP_MS, whole
    finally:
        G.SetZoom(ns.settings.gps.zoom / 4)


def test_routing_at_once_builds_them_all_in_one_redraw(walk):  # noqa: F811
    lua, ns, spots = walk
    G = ns.GPS
    G.routeKeep = None
    G.Update()
    assert not G.linesLeft
