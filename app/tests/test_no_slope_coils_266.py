"""Item 266 (Kooki3z 2026-12-09, 1.4.10 What's New shot): in Silverpine, north of a no-go area, the route had COILS (a
looping zig-zag at about 50.3, 55.5). It wasn't the path doubling back (item 228's guess): the world grid's way down a
steep hillside there is a drop, a 30 yd fall noted over 25 yd of slope, and any drop of Router.JUMP_CALLOUT_YD or more
is called out as a jump: drawn as a coil on the map, "Jump down here" said. A world grid drop where the map's ground
falls most of the way smoothly (Router.SlopeDrop: no ledge's wall) is a slope slid down: a plain walk, unless it's past
the safe drop (then still called out, so a fall spell is asked for). Ledges are jumps as before.

The route checks failed before (the coil on the hillside)."""

import math

import pytest

pytest.importorskip("lupa.lua51")

SILVERPINE = (-1133.33, -750.00, 1666.67, 3450.00)  # (Maps.lua uiMap 1421's bounds)
HILLSIDE = (113.0, 1341.0)  # (Silverpine 50.3, 55.5: the slope in Kooki3z's shot)


def _w(u, v):
    b = SILVERPINE
    return b[2] - v / 100 * (b[2] - b[0]), b[3] - u / 100 * (b[3] - b[1])


@pytest.fixture(scope="module")
def game():
    from azerothgps import worldcoverage as WC
    lua, ns = WC._game()
    ns.Nav.FUN = False
    ns.settings.gps.avoidHostile, ns.settings.gps.avoidHighZones = False, False
    lua.execute('UnitFactionGroup = function() return "Horde", "Horde" end; AGPS_LEVEL = 30')
    return lua, ns


def _route(lua, ns, a, b, wg):
    R = ns.Router
    ns.WorldGrid.Set(wg)
    ns.settings.gps.worldGrid = wg
    R.SYNC_WALKS = True
    R.Reset()
    R.ClearSegMemo()
    r = R.Route(0, a[0], a[1], b[0], b[1], lua.table_from({"offroad": True}))
    assert r is not None and r != "pending" and not r.noWay, (a, b)
    return r


def _cross(p1, p2, p3, p4):
    def o(a, b, c):
        return (b[0] - a[0]) * (c[1] - a[1]) - (b[1] - a[1]) * (c[0] - a[0])
    return o(p1, p2, p3) * o(p1, p2, p4) < 0 and o(p3, p4, p1) * o(p3, p4, p2) < 0


def _no_loops(r):
    pts = [(r.pts[i], r.pts[i + 1]) for i in range(1, len(r.pts) + 1, 2)]
    where = [(round(x), round(y)) for x, y in pts]
    for i in range(1, len(pts) - 1):  # (no doubling straight back)
        ax, ay = pts[i][0] - pts[i - 1][0], pts[i][1] - pts[i - 1][1]
        bx, by = pts[i + 1][0] - pts[i][0], pts[i + 1][1] - pts[i][1]
        la, lb = math.hypot(ax, ay), math.hypot(bx, by)
        assert la < 0.5 or lb < 0.5 or (ax * bx + ay * by) / (la * lb) > -0.8, ("reversal", i, where)
    for i in range(len(pts) - 1):  # (and never across itself)
        for j in range(i + 2, len(pts) - 1):
            assert not _cross(pts[i], pts[i + 1], pts[j], pts[j + 1]), ("self-crossing", i, j, where)


def _coils(ns, r):
    R = ns.Router
    out = []
    for i in range(1, len(r.kinds) + 1):
        if r.kinds[i] == R.KIND_DROP and r.kinds[i - 1] != R.KIND_DROP and R.JumpCalledOut(r.pts, r.kinds, i):
            out.append((round(r.pts[2 * i - 1]), round(r.pts[2 * i]), R.DropFall(r.pts, r.kinds, i)[0]))
    return out


@pytest.mark.parametrize("wg", [True, False], ids=["world_grid", "no_world_grid"])
@pytest.mark.parametrize("a,b", [((50, 52), (50.9, 63)), ((50.5, 50), (45, 67.5)), ((51.8, 61), (50, 50))],
                         ids=["down_the_hillside", "to_shadowfang", "north_past_nogo"])
def test_silverpine_hillside_no_coils(game, a, b, wg):
    lua, ns = game
    r = _route(lua, ns, _w(*a), _w(*b), wg)
    _no_loops(r)
    near = [c for c in _coils(ns, r) if math.dist(c[:2], HILLSIDE) < 40]
    assert not near, near


def test_the_hillside_is_a_slope_not_a_ledge(game):
    _lua, ns = game
    R = ns.Router
    assert R.SlopeDrop(0, 113.0, 1338.0, 88.0, 1338.0, 30)  # (the map's ground, down Kooki3z's hillside)


@pytest.fixture
def ground(game):
    """R.GroundZ replaced by a made-up ground along x (y anything): f(x) -> z."""
    lua, ns = game
    R = ns.Router
    was = R.GroundZ

    def put(f):
        R.GroundZ = lambda _cont, x, _y: f(x)
    yield put
    R.GroundZ = was


def _called(lua, ns, dz, run, slope):
    """A route: a walk, a drop from x 5000 `run` yd across falling `dz` (its note's slope flag `slope`), a walk."""
    R = ns.Router
    x0, y0 = 5000.0, 7000.0
    pts = lua.table_from([x0 - 10, y0, x0, y0, x0 + run, y0, x0 + run + 10, y0])
    kinds = lua.table_from([R.KIND_OFFROAD, R.KIND_DROP, R.KIND_OFFROAD, R.KIND_OFFROAD])
    R.NoteDrop(x0, y0, dz, slope)
    return R.JumpCalledOut(pts, kinds, 2)


def test_a_ledge_is_not_a_slope(game, ground):
    _lua, ns = game
    R = ns.Router
    ground(lambda x: 100.0 if x < 5004 else 70.0)  # (a wall: 30 yd down at once)
    assert not R.SlopeDrop(0, 5000.0, 7000.0, 5025.0, 7000.0, 30)
    ground(lambda x: 100.0 - 1.2 * max(0.0, min(25.0, x - 5000)))  # (30 yd down over 25: a hillside)
    assert R.SlopeDrop(0, 5000.0, 7000.0, 5025.0, 7000.0, 30)
    assert not R.SlopeDrop(0, 5000.0, 7000.0, 5025.0, 7000.0, 60)  # (the grid's fall far past the ground's)
    assert not R.SlopeDrop(0, 5000.0, 7000.0, 5004.0, 7000.0, 5)  # (a few yards across: a ledge's step)


def test_a_slope_is_walked_a_ledge_jumped_and_past_the_safe_drop_still_said(game):
    lua, ns = game
    assert _called(lua, ns, 30, 25, False)  # (a ledge: a jump, as before)
    assert not _called(lua, ns, 30, 25, True)  # (Kooki3z's hillside: walked)
    assert not _called(lua, ns, 10, 4, False)  # (a small step: a walk, as before)
    assert _called(lua, ns, 55, 40, True)  # (past the safe drop: still said, a fall spell or the long way)
