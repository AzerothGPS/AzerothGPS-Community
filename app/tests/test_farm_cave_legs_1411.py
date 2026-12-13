"""A farming loop's legs in a cave (1.4.11, #1305's follow-up): Drywhisker Gorge's kobold cave in the Arathi Highlands
(Data/Caves.lua cave398380, two ways in on its north side).

The loop's legs past the route's own are routed in the background on the terrain grid (FarmLegs.lua). That grid is the
land's: over a cave it knows nothing of the cave's walls, so a leg between two nodes down in the cave went straight
through its rock (up to 66 yd of a 115 yd leg on the cave's closed cells), and one out of it through the hillside. Now
a leg with an end in a cave goes along the cave's own floor and out (or in) by one of its ways in; the loop's order
weighs that walk, not the straight line. Farming's gate (Core.lua's ns.FEATURE_FARMING) on, the tests' default.
"""
import math

import pytest

pytest.importorskip("lupa.lua51")

CONT = 0
WAYS_IN = [(-986, -3799), (-1022, -3823)]  # (Data/Caves.lua's, cave398380)
INSIDE = [(-955.6, -3934.5), (-887.6, -3962.5), (-871.6, -3930.5), (-971.6, -3890.5), (-939.6, -3942.5),
          (-959.6, -3910.5)]  # (on the cave's floor, well inside its tunnels)
OUTSIDE = [(-986, -3779), (-1042, -3823)]  # (the gorge's ground by its two ways in)
CLIP_YD = 2  # (yards of a closed cell a smoothed corner may graze)
DOOR_YD = 25  # (a leg leaves or enters the cave's cells this near one of its ways in: the floor's edge by it)


@pytest.fixture(scope="module")
def game():
    from azerothgps.gameharness import start
    lua, ns = start(farming=True)
    assert ns.FEATURE_FARMING and ns.FarmLegs
    return lua, ns


def _raw(lua):
    return lua.eval("function(x, y) local v, o = AGPS_NS.Passability.OverlayRaw(0, x, y) return v end")


def _walk(lua, ns, pts):
    """The leg's points sampled a yard at a time: (the longest run of yards through the cave's closed cells, past a
    corner's CLIP_YD (the search's smoothed corners graze a 2 yd cell), the spots where the leg goes from the cave's
    cells to the land's or back)."""
    raw = _raw(lua)
    xy = [(pts[i], pts[i + 1]) for i in range(1, len(pts), 2)]
    walls, run, crossings, prev = 0, 0, [], None
    for (ax, ay), (bx, by) in zip(xy, xy[1:]):
        n = max(1, int(math.dist((ax, ay), (bx, by))))
        for k in range(n + 1):
            x, y = ax + (bx - ax) * k / n, ay + (by - ay) * k / n
            v = raw(x, y)
            run = run + 1 if v == 2 else 0
            if run > CLIP_YD:
                walls = max(walls, run)
            here = v is not None
            if prev is not None and here != prev:
                crossings.append((x, y))
            prev = here
    return walls, crossings


def _nodes(lua, pts):
    return lua.eval("{ " + ", ".join(f"{{ x = {x}, y = {y}, cont = {CONT}, name = 'Mithril Deposit' }}" for x, y in pts)
                    + " }")


def _search(lua, ns, a, b):
    lua.globals().AGPS_A, lua.globals().AGPS_B = _nodes(lua, [a])[1], _nodes(lua, [b])[1]
    return lua.eval("{ AGPS_NS.FarmLegs.Search(0, AGPS_A, AGPS_B, true) }")


def test_the_cave_is_known_and_the_gorge_is_not(game):
    lua, ns = game
    FL = ns.FarmLegs
    for x, y in INSIDE:
        cave = FL.CaveOf(CONT, x, y)
        assert cave and cave.key == "cave398380"
    for x, y in OUTSIDE:
        assert FL.CaveOf(CONT, x, y) is None
    assert len(list(FL.CaveDoors(FL.CaveOf(CONT, *INSIDE[0]), CONT).values())) == 2


@pytest.mark.parametrize("i", range(len(INSIDE)))
def test_a_leg_between_two_nodes_in_the_cave_keeps_to_its_floor(game, i):
    lua, ns = game
    a, b = INSIDE[i], INSIDE[(i + 1) % len(INSIDE)]
    got = _search(lua, ns, a, b)
    c, pts = got[1], got[2]
    assert c and pts, (a, b)
    walls, crossings = _walk(lua, ns, pts)
    assert walls == 0, (a, b, walls)
    assert not crossings, (a, b, crossings)  # (never out onto the land's cells and back: through the rock)
    assert c >= math.dist(a, b) - 1


@pytest.mark.parametrize("inside", [INSIDE[0], INSIDE[3]])
@pytest.mark.parametrize("outside", OUTSIDE)
def test_a_leg_out_of_the_cave_goes_by_a_way_in(game, inside, outside):
    lua, ns = game
    for a, b in ((inside, outside), (outside, inside)):
        got = _search(lua, ns, a, b)
        c, pts = got[1], got[2]
        assert c and pts, (a, b)
        walls, crossings = _walk(lua, ns, pts)
        assert walls == 0, (a, b, walls)
        assert crossings, (a, b)
        for x, y in crossings:  # (out of the cave's cells only at one of its ways in)
            assert min(math.dist((x, y), w) for w in WAYS_IN) <= DOOR_YD, (a, b, (x, y))
        assert (pts[1], pts[2]) == pytest.approx(a) and (pts[len(pts) - 1], pts[len(pts)]) == pytest.approx(b)


def test_a_drywhisker_loop_s_legs_are_routed_through_the_cave_not_its_rock(game):
    """The whole pipeline: a loop of the cave's nodes and the gorge's, its legs routed by FL.Step (the Router's jobs, at
    once in the tests), each leg FarmLegs routed (not the route's own, the Router's) on the cave's floor and out by its
    ways in."""
    lua, ns = game
    N, FL = ns.Nav, ns.FarmLegs
    raw = _raw(lua)
    pts = INSIDE + OUTSIDE
    x, y = OUTSIDE[0]
    N.SetLoop(_nodes(lua, pts), x, y)
    try:
        for _ in range(200):
            FL.Step()
            got, n = FL.Count()
            if n and got >= n:
                break
        got, n = FL.Count()
        assert n == len(pts) and got == n
        stops, count = N.stops, len(pts)
        checked = 0
        for k in range(N.PlannedStops() + 1, count + 2):
            a, b = stops[k - 1], stops[k if k <= count else 1]
            if raw(a.x, a.y) is None and raw(b.x, b.y) is None:  # (neither over the cave's cells)
                continue
            leg = FL.Get(a, b)
            assert leg, ((a.x, a.y), (b.x, b.y))  # (routed, not left straight through the rock)
            walls, crossings = _walk(lua, ns, leg.pts)
            assert walls == 0, ((a.x, a.y), (b.x, b.y), walls)
            for cx, cy in crossings:
                assert min(math.dist((cx, cy), w) for w in WAYS_IN) <= DOOR_YD, ((a.x, a.y), (b.x, b.y), (cx, cy))
            checked += 1
        assert checked >= 3
    finally:
        N.Clear()


def test_the_loops_order_weighs_the_caves_walk_not_its_straight_line(game):
    """N.LoopCostFn: two nodes in the cave whose straight line crosses its rock cost the walk along its floor."""
    lua, ns = game
    a, b = INSIDE[2], INSIDE[3]  # (115 yd round by the floor; straight 108 yd, 66 of it through the rock before)
    nodes = _nodes(lua, [a, b])
    d = lua.eval("function(nodes) return AGPS_NS.Nav.LoopCostFn(nodes) end")(nodes)
    walk = _search(lua, ns, a, b)[1]
    assert d(1, 2) == pytest.approx(walk, abs=1)
    assert ns.FarmLegs.HasWalkCost(nodes[1], nodes[2])


def test_with_the_gate_off_none_of_it_loads():
    from azerothgps.gameharness import start
    lua, ns = start(farming=False)
    assert ns.FEATURE_FARMING is False
    assert ns.FarmLegs is None
    assert ns.Nav.LoopRefine(True) is False
