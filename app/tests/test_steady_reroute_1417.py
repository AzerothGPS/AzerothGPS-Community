"""The arrow and the route line stay steady while the route is worked out again (1.4.17).

Kooki3z: "when recalculating a route, really need to minimize dropping arrow direction and no longer showing the route
line and going to a faded line while it recalculates this happens often".

- While a route of these stops is worked out again (off it, its leg or the whole trip searched again; N.route pending
  or none yet), the route shown till then is held (Nav.Held, Nav.Shown): drawn at full strength, the arrow along it, its
  distances in the directions with one small gray "Working out the route..." line. The new route is drawn in its place
  the frame it lands: no faded look between, no fade-in (GPSFrame's G.SketchLook).
- Just past the route's edge (Nav.OffGrace): the reroutes Kooki3z's client kept were mostly corner cuts on a mount that
  took him over the tolerance for a moment. Within OFF_GRACE_SHARE of it, the route is kept OFF_GRACE_SECONDS first.
- Rough first's route and a route being checked are never drawn faded (test_rough_route_first_1415.py,
  test_map_redraw.py); the stand-in's arrow points at the stop, never up and idle (test_world_grid.py)."""

from __future__ import annotations

import math

import pytest

pytest.importorskip("lupa.lua51")

from test_world_grid import WETLANDS, WETLANDS_STOP, _arrow_aim_off, _pending_routes, _stand_in_game  # noqa: E402

GRACE_S = 2.5  # (Nav's N.OFF_GRACE_SECONDS)


def _pts(lua_pts):
    p = [lua_pts[i] for i in range(1, len(lua_pts) + 1)]
    return list(zip(p[0::2], p[1::2]))


def _beside(path, s, off):
    """The point `s` yards along `path` [(x, y)], `off` yards to its left."""
    acc = 0.0
    for (ax, ay), (bx, by) in zip(path, path[1:]):
        L = math.hypot(bx - ax, by - ay)
        if L > 0 and acc + L >= s:
            f = (s - acc) / L
            dx, dy = (bx - ax) / L, (by - ay) / L
            return ax + (bx - ax) * f - dy * off, ay + (by - ay) * f + dx * off
        acc += L
    raise AssertionError("the route is shorter than that")


def test_a_route_worked_out_again_stays_drawn_at_full_strength_with_the_arrow_along_it_then_swaps_at_once():
    lua, ns = _stand_in_game()
    N, G, T = ns.Nav, ns.GPS, ns.Turns
    same = lua.eval("rawequal")
    x, y = WETLANDS[1], WETLANDS[2]
    try:
        N.SetStops(lua.eval(WETLANDS_STOP), False, "red")
        r0 = N.Route(x, y, 0)
        assert r0 is not None and not r0.pending
        G.Follow()
        G.Update()
        assert G.routeFade == 1
        r0 = N.route  # (as drawn: the later stretches put in since, a route of its own)
        assert not r0.pending
        # (off it, 60 yd beside its way 200 yd on, a few seconds later: worked out again, every leg still searching)
        ox, oy = _beside(_pts(r0.fullFirst.pts), 200, -60)
        at = N.OffRouteAt(r0, ox, oy)
        assert at.offRoute and at.yards > at.tolerance * N.OFF_GRACE_SHARE and at.yards < N.HOLD_FAR_YD, at.yards
        lua.execute(f"AGPS_POS[1], AGPS_POS[2] = {ox}, {oy}; AGPS_T = AGPS_T + 5")
        _pending_routes(lua, True)
        try:
            N.Route(ox, oy, 0)
            assert not same(N.route, r0) and N.route.pending and N.StandIn(), "not worked out again"
            status = N.Status(ox, oy, 0)
            # (the route shown till now, held: its distances, and one small line saying it's worked out again)
            assert same(N.holding, r0) and not N.StandInShown()
            assert status != N.WORKING_TEXT and N.WORKING_TEXT in status, status
            G.Follow()
            G.Update()
            assert G.routeFade == 1 and not G.RouteFaded()
            # (the arrow along it, from the nearest point on: never up and idle)
            tx, ty = T.Target(T.Path(r0), ox, oy)
            off = _arrow_aim_off(lua, ns, tx, ty)
            assert off is not None and off < 0.25, off
            # (frame after frame while the searches run: the same route, never none, never the stand-in)
            for _ in range(5):
                lua.execute("AGPS_T = AGPS_T + 0.2")
                assert same(N.Shown(N.Route(ox, oy, 0), ox, oy, 0), r0)
        finally:
            _pending_routes(lua, False)
        # (landed: in its place the next look, at full strength at once, no fade-in, the note gone)
        N.Invalidate(False)
        r1 = N.Route(ox, oy, 0)
        assert r1 is not None and not r1.pending and not same(r1, r0)
        assert same(N.Shown(r1, ox, oy, 0), r1) and N.holding is None
        assert N.WORKING_TEXT not in (N.Status(ox, oy, 0) or "")
        G.Follow()
        G.Update()
        assert G.routeFade == 1 and G.sketchLook.shown == 1
    finally:
        N.Clear()
        ns.settings.gps.worldGrid = False


def test_a_route_is_never_held_far_off_it_nor_for_other_stops():
    lua, ns = _stand_in_game()
    N = ns.Nav
    same = lua.eval("rawequal")
    x, y = WETLANDS[1], WETLANDS[2]
    try:
        N.SetStops(lua.eval(WETLANDS_STOP), False, "red")
        r0 = N.Route(x, y, 0)
        assert r0 is not None and not r0.pending
        _pending_routes(lua, True)
        try:
            # (far off it: the stand-in, the arrow at the stop, as the last resort)
            fx, fy = _beside(_pts(r0.fullFirst.pts), 200, -(N.HOLD_FAR_YD + 60))
            lua.execute(f"AGPS_POS[1], AGPS_POS[2] = {fx}, {fy}; AGPS_T = AGPS_T + 5")
            N.Route(fx, fy, 0)
            assert N.route.pending and same(N.Shown(N.route, fx, fy, 0), N.route) and N.StandInShown()
            assert not N.StandInFaded()  # (a recalculation's stand-in: at full strength)
            off = _arrow_aim_off(lua, ns, -3800, -2700)
            assert off is not None and off < 0.2, off
            # (other stops: the old route isn't theirs)
            lua.execute(f"AGPS_POS[1], AGPS_POS[2] = {x}, {y}")
            N.SetStops(lua.eval("{ { x = -3700, y = -2300, cont = 0, name = 'elsewhere' } }"), False, "red")
            N.Route(x, y, 0)
            assert same(N.Shown(N.route, x, y, 0), N.route) and N.holding is None
        finally:
            _pending_routes(lua, False)
    finally:
        N.Clear()
        ns.settings.gps.worldGrid = False


def _jitter_walk(grace_s):
    """Gold Road south to the Crossroads on a mount, the player swinging just past the route's edge for a moment every
    few seconds (a corner cut) and back: how many times the route was asked for again off it, and the frames whose
    directions had no route (none, or the stand-in)."""
    from test_rejoin_143 import GOLD_ROAD, Trip

    trip = Trip(GOLD_ROAD)
    lua, ns = trip.lua, trip.ns
    N = ns.Nav
    N.OFF_GRACE_SECONDS = grace_s
    fps, speed = 30.0, 14.0  # (a mount's yards a second)
    period, out_s, ramp_s = 5.0, 1.2, 0.3
    try:
        asks0 = int(lua.globals().AGPS_ASKS)
        blank, frames = 0, 0
        s, t = 30.0, 0.0
        end = min(trip.cum[-1] - 60, s + 70 * speed)
        while s < end:
            t += 1 / fps
            s += speed / fps
            x, y, dx, dy, u = trip.at(s)
            tol = N.OffRouteYd(trip.r0, 1, 0)
            ph = t % period
            # (beside it at 0.6 of the tolerance, out to 1.25 of it for `out_s` a period, eased in and out)
            k = min(1.0, ph / ramp_s, max(0.0, (out_s - ph) / ramp_s)) if ph < out_s else 0.0
            o = tol * (0.6 + 0.65 * k)
            trip.pos[:] = [x - dy * o, y + dx * o]
            trip.indoors = u
            trip.frame()
            frames += 1
            if not trip.shown:
                blank += 1
        return int(lua.globals().AGPS_ASKS) - asks0, blank, frames
    finally:
        trip.stop()


def test_a_mounted_walk_swinging_just_past_the_route_s_edge_is_worked_out_again_far_less_often():
    before, blank0, frames = _jitter_walk(0)
    after, blank1, _ = _jitter_walk(GRACE_S)
    print(f"{frames} frames: asked again {before} times without the grace, {after} with; blank {blank0} -> {blank1}")
    assert before >= 6, before  # (the walk does swing off it: about one a period without the grace)
    assert after <= before // 3, (before, after)
    assert blank1 == 0, blank1  # (and the directions never without a route meanwhile)
