"""Doors' roads onto the land's road through walls (1.4.9, Kooki3z 2026-12-05 at Durnholde Keep: "this isn't climbable").

Data/Indoors.lua's roads from a building's doors onto the land's road were walked on the terrain grid
(indoors.walk_joins: Passability.FindPath), which knows no model's walls; Durnholde Keep's barracks' two doors' roads
ran straight over the keep's curtain walls onto the road's end outside, and the world grid's bake made a road link of
one, 9 yd up in a yard. Each door's road is now walked at a body's height against the models' collision
(indoors.walk_through_wall): through a wall, it goes the mesh's way out instead, or with none it's taken out, never a
building's last way in (`agps indoors --wall-check --write`, indoors.wall_checked).
"""

from __future__ import annotations

import math
import re

import numpy as np

from azerothgps import indoors as D

BARRACKS = (-457.0, -1471.0, 53.0)  # (Durnholde Keep: outlandruinhumanbarracks01, ns.Indoors' middle and radius)
EAST_DOOR = (-415.8, -1451.0)  # (its road ran west over both curtain walls, 140 yd, onto the road's end outside)
WEST_DOOR = (-486.8, -1466.0)  # (its road ran straight over the inner wall: now the mesh's way down from the walls)
ROAD_END = (-556.8, -1405.0)


def _door_roads(cont: int = 0):
    """Every door's road onto the land's road in the shipped file: (the door's x, y, its floor, [(x, y)] from it)."""
    text = D.FILE.read_text(encoding="utf-8")
    lines = text.split("\n")
    cur = None
    for i, line in enumerate(lines):
        m = re.match(r"  local overlays = ns\.RoadOverlays\[(\d+)\]", line)
        if m:
            cur = int(m.group(1))
        if cur != cont or not line.startswith("  n = {"):
            continue
        n = [float(v) for v in line[len("  n = {"):-2].split(",") if v]
        nz = [float(v) for v in lines[i + 1][len("  nz = {"):-2].split(",") if v]
        e1 = lines.index("  },", i + 3)
        joins = {int(v) for v in lines[e1 + 1][len("  joins = {"):-2].split(",") if v}
        for k in range(i + 3, e1):
            em = re.match(r'    \{(\d+),(\d+),(\d+),(\d+),"([^"]*)"\}', lines[k])
            a, c = int(em.group(1)), int(em.group(2))
            if (a in joins) == (c in joins):
                continue
            pts = D._unpack_points(n[2 * a - 2], n[2 * a - 1], em.group(5))
            door = c if a in joins else a
            yield n[2 * door - 2], n[2 * door - 1], nz[door - 1], pts if door == a else list(reversed(pts))


def test_durnholde_barracks_doors_have_no_road_over_the_keeps_walls():
    mine = [r for r in _door_roads() if math.dist(r[:2], BARRACKS[:2]) <= BARRACKS[2] + 3]
    assert mine, "the barracks lost every way in"
    assert not [r for r in mine if math.dist(r[:2], EAST_DOOR) < 1], "the east door's road over both walls is back"
    for _x, _y, _z, pts in mine:
        yd = sum(math.dist(pts[i], pts[i + 1]) for i in range(len(pts) - 1))
        # (the old roads: two or three points straight from the door across the walls to the road's end)
        assert len(pts) > 3 or yd < 20, pts
    west = [r for r in mine if math.dist(r[:2], WEST_DOOR) < 1]
    assert west and math.dist(west[0][3][-1], ROAD_END) < 2  # (still onto the road outside, the mesh's way)


class _Walls(D.WallCheck):
    """A WallCheck over made-up walls and a flat floor at 0 (no world meshes)."""

    def __init__(self, tris, way=None):
        self.tris_ = np.asarray(tris, float).reshape(-1, 3, 3)
        self.way = way

    def ready(self, x, y):
        return True

    def walls_near(self, x0, y0, x1, y1):
        return self.tris_

    def floor(self, x, y, z):
        return 0.0

    def mesh_way(self, pts, z0):
        return self.way


def _wall(x, y0, y1, top=5.0):
    """A wall across x = `x` from y0 to y1, 0 to `top` high: two triangles."""
    a, b, c, d = (x, y0, 0.0), (x, y1, 0.0), (x, y1, top), (x, y0, top)
    return [[a, b, c], [a, c, d]]


def test_a_walk_through_a_wall_is_found_and_one_round_it_is_not():
    wc = _Walls(_wall(10.0, -5.0, 5.0))
    hit = D.walk_through_wall(wc, [(0.0, 0.0), (20.0, 0.0)], 0.0)
    assert hit is not None and 10.0 <= hit[0] <= 11.0
    assert D.walk_through_wall(wc, [(0.0, 0.0), (0.0, 8.0), (20.0, 8.0)], 0.0) is None  # (round its end)
    low = _Walls(_wall(10.0, -5.0, 5.0, top=0.5))  # (a curb: under the knee)
    assert D.walk_through_wall(low, [(0.0, 0.0), (20.0, 0.0)], 0.0) is None


def test_the_doors_own_frame_is_not_a_wall():
    wc = _Walls(_wall(0.8, -5.0, 5.0))  # (a jamb within DOOR_FRAME_YD of the door)
    assert D.walk_through_wall(wc, [(0.0, 0.0), (20.0, 0.0)], 0.0) is None


def test_mend_takes_the_mesh_way_or_drops_with_none():
    wall = _wall(10.0, -5.0, 5.0)
    walk = [(0.0, 0.0), (20.0, 0.0)]
    way = [(0.0, 0.0), (0.0, 8.0), (20.0, 8.0), (20.0, 0.0)]
    assert D.mend_door_road(_Walls(wall, way), walk, 0.0)[:2] == ("mended", way)
    assert D.mend_door_road(_Walls(wall, None), walk, 0.0)[:2] == ("dropped", None)
    assert D.mend_door_road(_Walls([], None), walk, 0.0)[:2] == ("ok", walk)


def test_packed_points_round_trip():
    pts = [(10, 20), (13, 18), (13, 40), (-5, 41)]
    assert D._unpack_points(10, 20, D.pack_points(pts)) == pts


def test_the_door_s_own_building_s_faces_are_not_a_wall():
    # (a ramp's rails or a porch's steps up to the door: the building's own, ns.Indoors' circle and OWN_PAD_YD round it)
    wc = _Walls(_wall(10.0, -5.0, 5.0))
    assert D.walk_through_wall(wc, [(0.0, 0.0), (20.0, 0.0)], 0.0, own=(5.0, 0.0, 4.0)) is None
    assert D.walk_through_wall(wc, [(0.0, 0.0), (20.0, 0.0)], 0.0, own=(-20.0, 0.0, 4.0)) is not None


RAZOR_HILL_BARRACKS_DOOR = (334.0, -4780.0)  # (its door road was taken out for the barracks' own ramp: the route to
#  its Warrior trainer went 74 yd off the roads, test_recorded_walk_by_a_building.py)


def test_razor_hill_barracks_keeps_its_door_road():
    assert [r for r in _door_roads(1) if math.dist(r[:2], RAZOR_HILL_BARRACKS_DOOR) < 2]
