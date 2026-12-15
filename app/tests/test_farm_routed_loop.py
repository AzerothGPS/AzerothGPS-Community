"""A farming loop that follows the ground (1.4.10, item 246). Kooki3z 2026-12-10, farming The Barrens' hills by Far
Watch Post: "seem the farming loop is just straight lines an doesn't consider the actual route".

- Each leg of the loop past the route's own is routed in the background (FarmLegs.lua: the terrain grid's search, or
  the route's way for one it can't do), a few at a time in the Router's jobs, kept by its two nodes for the session,
  and the loop's layer lays it along its way (G.DrawLoopLegs); not yet routed: straight and fainter.
- The loop's order is improved by walking cost (Nav.LoopRefine, N.LoopCostFn): a neighbor over a cliff is far.
- The frame budget holds on a zone's loop with its legs routed.
"""
import math
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parent))
from test_farm_target import _start_zone, _zone_with  # noqa: E402
from test_farming_area_draw import _tick  # noqa: E402

FRAME_INSTRUCTIONS = 1_600_000


def _game_mode(lua, ns):
    """Routing as in the game (searches in the Router's background jobs), the router warmed with a route first."""
    R, N = ns.Router, ns.Nav
    R.SYNC_WALKS, R.WARM = False, True
    x, y, level = ns.Tutorial.Here()
    N.SetStops(lua.eval(f"{{ {{ x = {x + 300}, y = {y + 200}, cont = {level}, name = 'A' }} }}"))
    for _ in range(60):
        _frame(lua, ns)
    N.Clear()
    _tick(lua, ns)


def _frame(lua, ns):
    _tick(lua, ns, 1 / 60)
    ns.GPS.PumpSearches()


def _nodes(lua, level, pts):
    return lua.eval("{ " + ", ".join(f"{{ x = {x}, y = {y}, cont = {level}, name = 'Copper Vein' }}" for x, y in pts)
                    + " }")


def test_a_loops_legs_are_drawn_along_their_routes():
    lua, ns, _ = _start_zone()
    _game_mode(lua, ns)
    N, G, FL = ns.Nav, ns.GPS, ns.FarmLegs
    x, y, level = ns.Tutorial.Here()
    # (round the player, 8 nodes ~120 yd apart: legs past the route's own two)
    pts = [(x + 160 * math.cos(k * math.pi / 4), y + 160 * math.sin(k * math.pi / 4)) for k in range(8)]
    N.SetLoop(_nodes(lua, level, pts), x, y)
    # (the legs are clock-sliced across frames: wait for all of them, not a set count of frames)
    frames = 0
    while frames < 30000:
        _frame(lua, ns)
        frames += 1
        got, n = FL.Count()
        if n and got >= n:
            break
    got, n = FL.Count()
    assert n == 8 and got == 8, f"{got} of {n} legs drawn after {frames} frames"
    stops = N.stops
    k = N.PlannedStops() + 2  # (a leg the route doesn't draw: the loop's layer does)
    leg = FL.Get(stops[k - 1], stops[k])
    assert leg and len(leg.pts) >= 4 and leg.len >= math.dist((stops[k - 1].x, stops[k - 1].y), (stops[k].x, stops[k].y)) - 1
    # (laid along it: with the layer laid again for them, its routed legs aren't straight ones)
    for _ in range(90):
        _frame(lua, ns)
    st = G.LoopLegsState()
    assert st and st.legs >= 3 and st.straight == 0
    # (a lap: the same legs, nothing asked again)
    asked = FL.n
    N.Clear()
    assert FL.Count() == (0, 0)
    _frame(lua, ns)
    assert FL.n == 0 and asked >= 6


def test_a_leg_with_a_bent_way_is_laid_with_its_points():
    """A leg's route bends round something: the layer lays it in more than one line, not the straight one."""
    lua, ns, _ = _start_zone()
    N, G, FL = ns.Nav, ns.GPS, ns.FarmLegs
    x, y, level = ns.Tutorial.Here()
    pts = [(x + 160 * math.cos(k * math.pi / 4), y + 160 * math.sin(k * math.pi / 4)) for k in range(8)]
    N.SetLoop(_nodes(lua, level, pts), x, y)
    stops = N.stops
    k = N.PlannedStops() + 1
    a, b = stops[k], stops[k + 1]
    mx, my = (a.x + b.x) / 2 + 40, (a.y + b.y) / 2 + 40
    FL.INFLIGHT = 0  # (no legs routed here but this one)
    FL.Put(a, b, level, lua.table_from([a.x, a.y, mx, my, b.x, b.y]))
    for _ in range(90):
        _frame(lua, ns)
    st = G.LoopLegsState()
    assert st.lines >= st.legs + 1  # (the bent leg: two lines)
    assert st.straight == st.legs - 1


def _cliff(lua, ns, x0, y0, y1):
    """A cliff in the harness's terrain: the line x = x0 from y0 to y1 closed (Passability's straight-line cost and its
    search, as the terrain grid's own would be), the way round over its top end."""
    lua.execute(f"""
    local P = AGPS_NS.Passability
    AGPS_SEG, AGPS_FIND = P.SegmentCost, P.FindPath
    local x0, y0, y1 = {x0}, {y0}, {y1}
    local function Crosses(ax, ay, bx, by)
      if (ax - x0) * (bx - x0) >= 0 then return false end
      local t = (x0 - ax) / (bx - ax)
      local y = ay + (by - ay) * t
      return y >= y0 and y <= y1
    end
    local function D(ax, ay, bx, by) return math.sqrt((ax - bx) ^ 2 + (ay - by) ^ 2) end
    P.SegmentCost = function(c, ax, ay, bx, by)
      if Crosses(ax, ay, bx, by) then return nil end
      return D(ax, ay, bx, by)
    end
    P.FindPath = function(c, ax, ay, bx, by)
      if not Crosses(ax, ay, bx, by) then return D(ax, ay, bx, by), {{ ax, ay, bx, by }} end
      local tx, ty = x0, y1 + 5
      return D(ax, ay, tx, ty) + D(tx, ty, bx, by), {{ ax, ay, tx, ty, bx, by }}
    end
    """)


def _uncliff(lua):
    lua.execute("local P = AGPS_NS.Passability P.SegmentCost, P.FindPath = AGPS_SEG, AGPS_FIND")


def test_the_order_goes_round_a_cliff_not_over_it():
    """Two columns of nodes either side of a cliff (x = 0, closed up to 120 yd; the way round over its top), A and B
    60 yd apart across it at the bottom. By the straight line the loop takes A-B; by walking cost (N.LoopRefine) it
    doesn't, and the whole loop walks shorter; the next stop stays first."""
    lua, ns, _ = _start_zone()
    N = ns.Nav
    x, y, level = ns.Tutorial.Here()
    rel = [(-30, 0), (30, 0)] + [(sx * cx, yy) for sx in (-1, 1) for cx in (30, 90) for yy in (80, 160)] + [(-90, 0), (90, 0)]
    pts = [(x + a, y + b) for a, b in rel]
    _cliff(lua, ns, x, y - 1000, y + 120)
    walk = lua.eval("function(ax, ay, bx, by) return (AGPS_NS.Passability.FindPath(0, ax, ay, bx, by)) end")

    def edges():
        s = N.stops
        n = len(s)
        return [((round(s[k].x - x), round(s[k].y - y)), (round(s[k % n + 1].x - x), round(s[k % n + 1].y - y)))
                for k in range(1, n + 1)]

    def walked():
        return sum(walk(x + a[0], y + a[1], x + b[0], y + b[1]) for a, b in edges())

    def has_ab():
        return any({a, b} == {(-30, 0), (30, 0)} for a, b in edges())
    try:
        N.SetLoop(_nodes(lua, level, pts), x - 30, y - 5)
        assert has_ab()  # (by the straight line alone)
        before = walked()
        N.Clear()
        N.loopRefineSync = True
        N.SetLoop(_nodes(lua, level, pts), x - 30, y - 5)
        assert not has_ab() and len(edges()) == 12
        assert walked() < before - 50
        assert (round(N.stops[1].x - x), round(N.stops[1].y - y)) == (-30, 0)  # (the next stop kept first)
    finally:
        N.loopRefineSync = None
        N.Clear()
        _uncliff(lua)


def test_a_zones_routed_loop_stays_in_the_frame_budget():
    """A zone's ~400 nodes on All, routing as in the game: every frame while the loop is planned, its order improved by
    walking cost and its legs routed (the Router's and the loop's background jobs counted too) is under
    FRAME_INSTRUCTIONS Lua instructions."""
    lua, ns, _ = _start_zone()
    n = _zone_with(lua, ns, 400)
    assert n >= 300
    _game_mode(lua, ns)
    N, FL = ns.Nav, ns.FarmLegs
    lua.execute("""
    AGPS_IC = 0 AGPS_ICH = function() AGPS_IC = AGPS_IC + 100 end
    local co = coroutine.create
    AGPS_CO = co
    coroutine.create = function(f) return co(function(...) debug.sethook(AGPS_ICH, '', 100) return f(...) end) end
    """)

    def counted(fn):
        lua.execute("AGPS_IC = 0 debug.sethook(AGPS_ICH, '', 100)")
        try:
            fn()
        finally:
            lua.execute("debug.sethook()")
        return lua.eval("AGPS_IC")
    try:
        worst = counted(ns.GPS.FarmWholeZone)
        worst = max(worst, counted(ns.Farm.StartPlan))
        assert N.loop
        frames = 0
        while N.LoopPlanning() and frames < 5000:
            worst = max(worst, counted(lambda: _frame(lua, ns)))
            frames += 1
        assert not N.LoopPlanning()
        for _ in range(1500):
            worst = max(worst, counted(lambda: _frame(lua, ns)))
        got, all_ = FL.Count()
        assert got >= 20, (got, all_)  # (legs coming in round the player)
        assert worst < FRAME_INSTRUCTIONS, worst
    finally:
        lua.execute("coroutine.create = AGPS_CO")
