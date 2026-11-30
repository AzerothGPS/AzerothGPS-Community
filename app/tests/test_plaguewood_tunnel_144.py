"""1.4.4: Plaguewood Tower to Caer Darrow through the tunnel under the hills to the Thondroril River (Kooki3z's trip 3 of
the comparison against Shortest Path, a level 60 Horde mage: "our route should go through the cave like Shortest Path's
does. It does when he gets closer, but from the start it should have won as the shortest").

The tunnel runs from its mouth north-west of Plaguewood (3030, -2770) under the hills to the river's gorge (2822, -2559),
and the world grid had a road through it (an NPC path) but no way past its narrow bend at (2905, -2617): the grid's links
there, cell middle to cell middle, crossed the rocks' model walls, the road through the gap between them got no road link
while those links stood (the bake marked the roads first), then the walls cut them. Only a start south of the bend found
the tunnel; from the trip's start the route went east round Plaguewood and south by Darrowshire, 4.3k yd and a swim to
the island, against about 2.8k by the tunnel and the river. The bake now cuts the walls first (worldbake.walls_then_roads):
the road's link past the bend is there.
"""

import math

import pytest

pytest.importorskip("lupa")

START = (2967.5, -3034.4)  # (Plaguewood Tower's foot, the trip's start: Eastern Plaguelands 18.1, 25.3)
STOP = (1216.7, -2550.0)  # (Caer Darrow: Western Plaguelands 69.0, 75.0)
BEND = (2905.0, -2617.0)  # (the tunnel's narrow bend)
EAST_LOOP_YD = 4300  # (the way round by Darrowshire, 1.4.2's and 1.4.3's)


@pytest.fixture(scope="module")
def game():
    from azerothgps.gameharness import start
    lua, ns = start()
    st = ns.settings.gps
    st.cityGrid, st.worldGrid = True, True
    st.avoidHostile, st.avoidHighZones = True, True
    ns.WorldGrid.Set(True)
    ns.CityGrid.Set(True)
    ns.Nav.FUN = False
    ns.CharDB().faction = "Horde"
    lua.execute('UnitFactionGroup = function() return "Horde", "Horde" end')
    lua.execute("AGPS_LEVEL = 60")
    yield lua, ns


def _pts(r):
    p = r.pts
    return [(p[i], p[i + 1]) for i in range(1, len(p), 2)]


def _near(pts, spot, yd):
    """Whether the line `pts` passes within `yd` of `spot`."""
    for (ax, ay), (bx, by) in zip(pts, pts[1:]):
        dx, dy = bx - ax, by - ay
        t = 0.0 if dx == dy == 0 else max(0.0, min(1.0, ((spot[0] - ax) * dx + (spot[1] - ay) * dy) / (dx * dx + dy * dy)))
        if math.dist((ax + dx * t, ay + dy * t), spot) <= yd:
            return True
    return False


def test_the_bend_is_walked_on_the_grid(game):
    """Through the tunnel's bend, both ways: before, no way on the grid (the road's link was never made)."""
    lua, ns = game
    R = ns.Router
    for a, b in (((2917.0, -2655.0), (2900.0, -2612.0)), ((2900.0, -2612.0), (2917.0, -2655.0))):
        R.WallsChanged()
        r = R.Route(0, a[0], a[1], b[0], b[1], lua.table())
        assert r and not r.noWay and r.pts, (a, b)
        assert r.length < 80, (a, b, r.length)


def test_from_plaguewood_tower_the_route_takes_the_tunnel(game):
    """From the trip's start the walk to Caer Darrow goes through the tunnel and down the river, shorter than the way
    round by Darrowshire (before: 4.3k yd east round Plaguewood, its line as far east as -4,100)."""
    lua, ns = game
    R = ns.Router
    R.WallsChanged()
    r = R.Route(0, START[0], START[1], STOP[0], STOP[1], lua.table())
    assert r and not r.noWay and r.pts
    pts = _pts(r)
    assert _near(pts, BEND, 15), "not through the tunnel's bend"
    assert min(y for _, y in pts) > -3150, "east round Plaguewood"
    assert r.length < EAST_LOOP_YD * 0.8, r.length


def test_the_trip_as_planned_takes_the_tunnel(game):
    """The whole addon's plan (Nav.Route, a level 60 Horde mage, enemy towns and zones too high avoided): its walk is the
    tunnel's, not the way round."""
    lua, ns = game
    N = ns.Nav
    N.Clear()
    lua.execute(f"AGPS_POS[1], AGPS_POS[2], AGPS_POS[3] = {START[0]}, {START[1]}, 0")
    N.SetStops(lua.eval(f"{{ {{ x = {STOP[0]}, y = {STOP[1]}, cont = 0, name = 'Caer Darrow' }} }}"), False, "red")
    N.Invalidate(True, True)
    ns.Router.WallsChanged()
    r = N.Route(START[0], START[1], 0)
    assert r and r.parts
    pts = [(part.pts[i], part.pts[i + 1]) for part in r.parts.values() for i in range(1, len(part.pts), 2)]
    assert _near(pts, BEND, 15), "the plan's walk isn't through the tunnel"
    assert (r.walkYards or 0) < EAST_LOOP_YD * 0.8, r.walkYards
    N.Clear()
