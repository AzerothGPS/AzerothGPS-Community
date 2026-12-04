"""Hammerfall's palisade is a wall all round (1.4.6, Kooki3z 2026-12-03 on the 1.4.5-merged build: from the west the
route climbed over the palisade at its north-west bend, north of the barracks, to the flight master).

The palisade was in no model wall's outline at all, so neither the world grid's splice nor the fine patch's cut had a
wall to keep to. The wall finder (modelwalls.py) had it as one piece 255 yd across, and left it out twice:
"thick", its area over its box diagonal 4.3 yd (a wall round a town is some 700 yd along, not 255: BY_LENGTH measures
it along its skeleton), and on the west side "a ring", the 27 sq yd hollow of a gate tower in it (RING_SHARE: a ring's
hole spans the piece, a stone circle's, a pen's; a tower's 7 yd hollow in a 222 yd wall doesn't).

POSTS: the west and north-west palisade's posts (world yards, from the models' raster), north to south: a route
crossing the line between two posts has climbed the wall.

With the walls whole, no walk left the town by its south gate: its arch's top stands 8-11 yd over the street under
it, so the gate's cells were the walled town's fence (finepatch.fence_cells), and the world grid never steps into the
fence from outside it; every walk out went round by the north gate (Stromgarde Keep from the town's south side, 353 s
to 2114 s by a flight). A reviewed gate's passage (modelwalls.GATES) is never fence (finepatch.gate_cells). SOUTH_GATE:
the line through the arch between its posts."""

import math

import pytest

pytest.importorskip("lupa.lua51")

POSTS = [(-882.6, -3500.9), (-900.9, -3500.5), (-900.4, -3481.5), (-910.4, -3465.5), (-924.3, -3453.4),
         (-943.2, -3449.9), (-961.2, -3450.0), (-980.0, -3449.4), (-998.7, -3449.9), (-1016.9, -3451.5)]
SOUTH_GATE = ((-1034.0, -3544.0), (-1034.0, -3556.0), (-1052.0, -3556.0), (-1052.0, -3544.0))  # (its passage)
WEST = [(65.0, 35.0), (68.0, 33.0), (70.0, 32.0), (72.2, 31.9)]  # (Arathi Highlands map spots west of the town)


@pytest.fixture(scope="module")
def game():
    from azerothgps import worldcoverage as WC
    lua, ns = WC._game()
    ns.Nav.FUN = False
    ns.settings.gps.avoidHostile, ns.settings.gps.avoidHighZones = False, False
    ns.settings.gps.finePatches = None
    return lua, ns


def _world(lua, ns, m):
    s = ns.Import.ToStop(lua.eval("{ mapID = 1417, x = %f, y = %f }" % m))
    s = s[0] if isinstance(s, tuple) else s
    return (s.x, s.y)


def _npc(ns, name):
    for n in ns.Layers.ShippedNpcs()[0].values():
        if str(n.name) == name:
            return (n.spawns[2], n.spawns[3], n.spawns[4])
    raise AssertionError(name)


def _cross(a, b, c, d):
    def o(p, q, r):
        return (q[0] - p[0]) * (r[1] - p[1]) - (q[1] - p[1]) * (r[0] - p[0])
    return o(a, b, c) * o(a, b, d) < 0 and o(c, d, a) * o(c, d, b) < 0


def test_the_palisade_is_in_the_model_walls(game):
    _lua, ns = game
    P = ns.Passability
    for (ax, ay), (bx, by) in zip(POSTS, POSTS[1:]):
        mx, my = (ax + bx) / 2, (ay + by) / 2
        L = math.hypot(bx - ax, by - ay)
        nx, ny = -(by - ay) / L * 4, (bx - ax) / L * 4  # (4 yd either side, square to the wall)
        assert P.CrossesModelWall(0, mx - nx, my - ny, mx + nx, my + ny), (mx, my)


@pytest.mark.parametrize("who", ["Urda", "Innkeeper Adegwa"])
@pytest.mark.parametrize("spot", WEST)
def test_from_the_west_the_route_keeps_off_the_palisade(game, spot, who):
    lua, ns = game
    R, P = ns.Router, ns.Passability
    a, b = _world(lua, ns, spot), _npc(ns, who)
    R.SYNC_WALKS = True
    R.Reset()
    R.ClearSegMemo()
    r = R.Route(0, a[0], a[1], b[0], b[1], lua.table_from({"offroad": True, "tz": b[2]}))
    assert r is not None and r != "pending" and not r.noWay
    pts = [(r.pts[i], r.pts[i + 1]) for i in range(1, len(r.pts) + 1, 2)]
    assert math.dist(pts[-1], b[:2]) < 5, (who, pts[-1])
    over = [(p, q) for p, q in zip(pts, pts[1:]) for s in zip(POSTS, POSTS[1:]) if _cross(p, q, *s)]
    assert not over, over
    assert not [(p, q) for p, q in zip(pts, pts[1:]) if P.CrossesModelWall(0, p[0], p[1], q[0], q[1])]


@pytest.mark.parametrize("a, b", [((-1000.0, -3500.0), (-1100.0, -3555.0)), ((-1100.0, -3555.0), (-1000.0, -3500.0)),
                                  ((-950.0, -3550.0), (-1100.0, -3600.0))])
def test_walks_in_and_out_by_the_south_gate(game, a, b):
    lua, ns = game
    R, P = ns.Router, ns.Passability
    R.SYNC_WALKS = True
    R.Reset()
    R.ClearSegMemo()
    r = R.Route(0, a[0], a[1], b[0], b[1], lua.table_from({"offroad": True}))
    assert r is not None and r != "pending" and not r.noWay
    pts = [(r.pts[i], r.pts[i + 1]) for i in range(1, len(r.pts) + 1, 2)]
    assert r.length < 1.6 * math.dist(a, b), (r.length, pts)
    gate = list(SOUTH_GATE)
    assert any(_cross(p, q, gate[0], gate[1]) or _cross(p, q, gate[2], gate[3]) or _cross(p, q, gate[1], gate[2])
               or (gate[2][0] <= p[0] <= gate[0][0] and gate[1][1] <= p[1] <= gate[0][1])
               for p, q in zip(pts, pts[1:])), pts
    assert not [(p, q) for p, q in zip(pts, pts[1:]) if P.CrossesModelWall(0, p[0], p[1], q[0], q[1])]


def test_a_walk_out_is_not_joined_onto_another_over_the_palisade(game):
    """From Urda's patch door by the north-west palisade, the walk out to the south was joined straight onto the route
    an earlier trip (from Zengu's spot) had found outside the wall: over the palisade (WorldGrid.lua's JoinOnto)."""
    lua, ns = game
    R, P = ns.Router, ns.Passability
    ns.WorldGrid.Reset()
    out = (-1075.0, -3518.75)
    ur = _npc(ns, "Urda")
    for a in ((-948.3, -3523.5), ur[:2]):
        R.SYNC_WALKS = True
        R.Reset()
        R.ClearSegMemo()
        r = R.Route(0, a[0], a[1], out[0], out[1], lua.table_from({"offroad": True}))
        assert r is not None and r != "pending" and not r.noWay
        pts = [(r.pts[i], r.pts[i + 1]) for i in range(1, len(r.pts) + 1, 2)]
        assert not [(p, q) for p, q in zip(pts, pts[1:]) if P.CrossesModelWall(0, p[0], p[1], q[0], q[1])], (a, pts)
