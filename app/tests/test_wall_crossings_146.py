"""The last walks through model walls in the walled towns' sweep (1.4.6, after Hammerfall's): each a real wall, the walk
round it. Lakeshire: a road link's end on the near side of the town hall's wall, its cell's point past it, and the walk
on from the end straight through (WorldGrid.lua's WG.WalledLinks: a link's ends to their surfaces' points; WG.Pull: on
by the step's own point). Zoram'gar Outpost: a road link starting 6 yd off its cell's point, past a troll hut's pile of
sacks, pots and a torch (the same). Shadowprey Village and Razor Hill: the Router's own way inside a building
(WG.BuildingLeg), 25 yd straight from its "door" through a ruin's wall and a palisade's posts by the gate: the grid
walks on past the last wall it crosses."""

import math

import pytest

pytest.importorskip("lupa.lua51")

TRIPS = [
    ("Lakeshire, Vernon Hale", 0, (-9114.58, -2163.54), (-9267.6, -2167.6, 62.7)),
    ("Lakeshire, Penny", 0, (-9261.46, -2354.17), (-9249.1, -2152.7, 64.0)),
    ("Zoram'gar, Kil'Hiwana", 1, (3275.0, 1022.92), (3379.2, 1075.5, 0.4)),
    ("Zoram'gar, Muglash", 1, (3355.21, 1108.33), (3341.7, 1004.4, 3.9)),
    ("Shadowprey Village, Lui'Mala", 1, (-1537.5, 3150.0), (-1719.0, 3212.9, 4.4)),
    ("Razor Hill, Gar'Thok", 1, (212.5, -4711.46), (275.0, -4709.3, 17.6)),
]


@pytest.fixture(scope="module")
def game():
    from azerothgps import worldcoverage as WC
    lua, ns = WC._game()
    ns.Nav.FUN = False
    ns.settings.gps.avoidHostile, ns.settings.gps.avoidHighZones = False, False
    return lua, ns


@pytest.mark.parametrize("name, cont, a, b", TRIPS, ids=[t[0] for t in TRIPS])
def test_the_walk_goes_round_the_wall(game, name, cont, a, b):
    lua, ns = game
    R, P = ns.Router, ns.Passability
    R.SYNC_WALKS = True
    R.Reset()
    R.ClearSegMemo()
    r = R.Route(cont, a[0], a[1], b[0], b[1], lua.table_from({"offroad": True, "tz": b[2]}))
    assert r is not None and r != "pending" and not r.noWay
    pts = [(r.pts[i], r.pts[i + 1]) for i in range(1, len(r.pts) + 1, 2)]
    assert math.dist(pts[-1], b[:2]) < 5, (name, pts[-1])
    crossed = [(pts[i], pts[i + 1]) for i in range(len(pts) - 1)
               if P.CrossesModelWall(cont, pts[i][0], pts[i][1], pts[i + 1][0], pts[i + 1][1])]
    assert not crossed, (name, crossed)


def test_a_spot_boxed_in_by_walls_walks_out(game):
    # (route-quality's H30 Beezil's Wreck -> The Golden Plains had no way after item 193: the place's label is in the
    # trunk of a swamp tree whose roots became a wall round it; WorldGrid.lua's Ends: out of it as before the walls)
    lua, ns = game
    R, WG = ns.Router, ns.WorldGrid
    a = (-3983.3, -3750.0)
    assert ns.Passability.CrossesModelWall(1, a[0], a[1], a[0] + 30, a[1])
    for q in ((a[0] + 30, a[1]), (a[0], a[1] + 30)):
        R.SYNC_WALKS = True
        R.Reset()
        R.ClearSegMemo()
        w = WG.Leg(1, a[0], a[1], q[0], q[1], lua.table_from({}))
        assert w and w != "pending" and not w.noWay, q
