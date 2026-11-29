"""Roads walked one way only (issue #1022): Kooki3z's recorded walk in Tirisfal Glades (time 1795911075) goes up a
ridge from the Deathknell side and slides down its far side toward Brill, which can't be climbed back. Its override
has `"oneway": true`; Data/Roads.lua ships it as ns.RoadOneWay and the Router takes the roads along it that way only
(R.OneWayEdges)."""

import math

import pytest

lupa = pytest.importorskip("lupa")

from test_addon_lua import PRELUDE, load, route_pts  # noqa: E402

WALK_TIME = 1795911075
# (the walk's top end, by Deathknell, and its foot, toward Brill; and a spot on its slide down)
TOP, FOOT, SLIDE = (1741.4, 1331.1), (1747.2, 1131.9), (1725.6, 1192.4)
# (a trip from the Deathknell side over the ridge, and the same back)
DOWN_FROM, DOWN_TO = (1752.0, 1350.0), (1752.0, 1110.0)


@pytest.fixture(scope="module")
def world():
    lua = lupa.LuaRuntime()
    lua.execute(PRELUDE)
    ns = lua.table()
    ns.IsSecret = lua.eval("function(v) return false end")
    load(lua, ns, "Geo.lua", "Data/Roads.lua", "Data/Terrain.lua", "Passability.lua", "Router.lua")
    ns.Router.SYNC_WALKS = True
    return lua, ns


def _near(pts, p, yd=3.0):
    """Whether the route's line passes within `yd` of p."""
    for (x1, y1), (x2, y2) in zip(pts, pts[1:]):
        vx, vy = x2 - x1, y2 - y1
        l2 = vx * vx + vy * vy
        t = max(0.0, min(1.0, ((p[0] - x1) * vx + (p[1] - y1) * vy) / l2)) if l2 > 0 else 0.0
        if math.hypot(x1 + vx * t - p[0], y1 + vy * t - p[1]) <= yd:
            return True
    return False


def _route(world, a, b):
    lua, ns = world
    ns.Router.Reset()
    r = ns.Router.Route(0, *a, *b)
    assert r is not None and not r.noWay
    return route_pts(r)[0]


def test_the_walk_ships_as_one_way_the_way_it_was_recorded():
    from azerothgps.paths import RESOURCES
    from azerothgps.roads.tracks import one_way_lines

    lines = one_way_lines(RESOURCES / "overrides")[0]
    walk = next(L for L in lines if math.hypot(L[0] - TOP[0], L[1] - TOP[1]) < 1)
    assert math.hypot(walk[-2] - FOOT[0], walk[-1] - FOOT[1]) < 1


def test_its_road_is_one_way_in_the_graph(world):
    lua, ns = world
    ns.Router.Reset()
    ns.Router.Route(0, *TOP, *FOOT)  # (builds the graph)
    g = ns.Router.DebugGraph(0)
    ow = g.oneway
    assert ow is not None
    found = [(ei, d) for ei, d in ow.items()]
    assert found, "no road along the one-way walk"
    for ei, d in found:
        e = g.e[ei]
        a, b = (e[1], e[2]) if d == 1 else (e[2], e[1])
        # (its way down only: from the end nearer the top to the one nearer the foot)
        ax, ay = g.n[a * 2 - 1], g.n[a * 2]
        bx, by = g.n[b * 2 - 1], g.n[b * 2]
        assert math.hypot(ax - TOP[0], ay - TOP[1]) < math.hypot(bx - TOP[0], by - TOP[1])
        # (and the packed adjacency has it from a to b, never from b to a)
        def leads(n, m):
            return any(g.adjTo[k] == m and abs(g.adjE[k]) == ei for k in range(g.adjIdx[n], g.adjIdx[n + 1]))
        assert leads(a, b) and not leads(b, a)


def test_a_trip_from_deathknell_toward_brill_slides_down_it(world):
    pts = _route(world, DOWN_FROM, DOWN_TO)
    assert _near(pts, SLIDE), pts


def test_the_trip_back_never_climbs_it(world):
    pts = _route(world, DOWN_TO, DOWN_FROM)
    assert not _near(pts, SLIDE, 8.0), pts
