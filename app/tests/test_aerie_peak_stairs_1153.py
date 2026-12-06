"""#1153: the route to Harggan in Wildhammer Keep (Aerie Peak) climbs the keep's real stairs on the world grid; the
directions say "Take the stairs up" (a stairs road along a grid piece makes it stairs, off a building grid too)."""

import pytest

from test_directions_ground import game, _route_path, _said  # noqa: F401

START, STOP = (236.0, -2112.0), (333.7, -2091.5)


def test_the_keep_stairs_are_said_on_the_world_grid(game):
    lua, ns = game
    # (Harggan's height is given; the player starts at the foot of the hill)
    from test_cave_inside_routes import settle
    _, r, _ = settle(lua, ns, START, STOP, 131.6, cont=0, ticks=400)
    assert r is not None and r.parts, "no route"
    path = ns.Turns.Path(r)
    said, _ = _said(ns, path)
    assert [t for k, t, _d in said if k == "stairs" and "up" in t.lower()], said
    assert len(ns.Turns.Stairs(path)) >= 1
