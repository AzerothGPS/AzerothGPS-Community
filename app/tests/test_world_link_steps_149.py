"""No world grid link climbs more than a walk can (1.4.9, Kooki3z 2026-12-05 at Durnholde Keep: "this isn't climbable").

A link of the world grid (a road's, a recorded walk's, a stop's way along the mesh) is drawn by its points. The bake
took a road's crossing from one cell's surface to the next as one yard (worldbake.mark_roads: ROAD_LINK_SPAN_SLOPE let
the two surfaces' heights be apart by half the yards between their points), so a link could climb 9 yd in that yard:
the way from the ring between Durnholde Keep's curtain walls over the outer wall onto the road outside, baked from the
barracks' door road (Data/Indoors.lua) drawn through the walls. 943 shipped links did so (lifts' rides among them, which
are their own). The bake now gives each such link the mesh's way between its two surfaces, or drops it
(worldbake.mend_steep_links).
"""

from __future__ import annotations

import math
import re

import numpy as np
import pytest

from azerothgps import worldbake as B
from azerothgps.citygrid import KIND_LIFT

ROUND_YD = 0.15  # (the data's points are to a tenth of a yard)
DURNHOLDE_STEP = ((-556.5, -1409.0, 56.0), (-556.5, -1408.0, 65.2))  # (the old link: ring floor 56 to the road at 65)


def _links():
    """Every shipped link: (region folder, kind, [(x, y, z)])."""
    root = B.addons_root()
    for folder in sorted(root.glob("AzerothGPS_WG[0-9]*")):
        body = (folder / "Data.lua").read_text(encoding="utf-8")
        m = re.search(r'links = "([^"]*)"', body)
        for one in (m.group(1).split(";") if m and m.group(1) else ()):
            p = one.split(",")
            v = [float(t) for t in p[4:]]
            yield folder.name, int(p[3]), [tuple(v[i:i + 3]) for i in range(0, len(v), 3)]


def test_no_shipped_link_climbs_more_than_a_walk():
    steep = []
    grounds = {}
    for folder, kind, pts in _links():
        if kind == KIND_LIFT:
            continue
        cont = int(re.match(r"AzerothGPS_WG(\d+)_", folder).group(1))
        ground = grounds.get(cont) or grounds.setdefault(cont, B.Heights(cont))
        if B._under_ground(ground, pts):
            continue  # (a cave's or a tunnel's own road: mend_steep_links keeps those with no way on the mesh)
        for p, q in zip(pts, pts[1:]):
            if q[2] - p[2] > max(B.LINK_STEP_DZ + math.dist(p[:2], q[:2]), B.ROAD_FOLLOW_Z) + ROUND_YD:
                steep.append((folder, kind, p, q))
                break
    assert not steep, f"{len(steep)} links climb more than a walk can, the first {steep[:5]}"


def test_durnholde_keeps_ring_has_no_link_up_its_outer_wall():
    a, b = DURNHOLDE_STEP
    for _folder, kind, pts in _links():
        for p, q in zip(pts, pts[1:]):
            for u, v in ((p, q), (q, p)):
                assert not (math.dist(u[:2], a[:2]) < 1.5 and math.dist(v[:2], b[:2]) < 1.5
                            and abs(u[2] - a[2]) < 2 and abs(v[2] - b[2]) < 2), (kind, pts)


def test_steep_step():
    assert B.steep_step([(0, 0, 0), (1, 0, 9)])  # (Durnholde's: 9 yd up in a yard)
    assert not B.steep_step([(0, 0, 0), (1, 0, 4)])  # (a step over a stair's landing)
    assert not B.steep_step([(0, 0, -2.0), (1, 0, 2.7)])  # (Red Cloud Mesa's road down: a ramp's crossing, ROAD_FOLLOW_Z)
    assert not B.steep_step([(0, 0, 9), (1, 0, 0)])  # (down: a drop's to judge, not a climb)
    assert not B.steep_step([(0, 0, 0), (8, 0, 9)])  # (a ramp's 45 degrees and a step)


class _FakeMeshes:
    """_Meshes for mend_steep_links with no tiles: nothing to check by."""

    def __init__(self, cont):
        pass

    def get(self, key):
        return None

    @staticmethod
    def key(x, y):
        return (0, 0)


def _grid_with(links):
    from collections import defaultdict
    g = type("G", (), {})()
    g.cont, g.cell = 0, 8.333333
    g.z = np.array([0.0, 9.0, 0.0, 2.0])
    pts_ = {0: (0.0, 0.0), 1: (8.3, 0.0), 2: (0.0, 8.3), 3: (8.3, 8.3)}
    g.point = lambda s: pts_[s]
    g.road = list(links)
    g.road_out = defaultdict(list)
    g._ground = _NoGround()
    return g


class _NoGround:
    """Heights with no ground anywhere (nothing under it)."""

    @staticmethod
    def sample(xs, ys):
        return np.full(len(xs), np.nan)


def test_mend_steep_links_keeps_them_with_no_mesh_and_mends_or_drops_by_the_mesh(monkeypatch):
    steep = (0, 1, 1.0, 0, [(4.0, 0.0, 0.0), (5.0, 0.0, 9.0)])
    gentle = (2, 3, 1.0, 0, [(4.0, 8.3, 0.0), (5.0, 8.3, 2.0)])
    lift = (0, 1, 1.0, KIND_LIFT, [(4.0, 0.0, 0.0), (4.0, 0.0, 60.0)])
    monkeypatch.setattr(B, "_Meshes", _FakeMeshes)
    g = _grid_with([steep, gentle, lift])
    assert B.mend_steep_links(g, log=lambda *a: None) == (0, 0, 1)
    assert len(g.road) == 3

    class _Mesh(_FakeMeshes):
        def get(self, key):
            return ([], [], [])
    monkeypatch.setattr(B, "_Meshes", _Mesh)
    way = [(0.0, 0.0, 0.0), (4.0, -6.0, 4.5), (8.3, 0.0, 9.0)]  # (round by the ramp)
    monkeypatch.setattr(B, "link_mesh_way", lambda g_, M, a, b: way if (a, b) == (0, 1) else None)
    down = (1, 0, 1.0, 0, list(reversed(steep[4])))  # (its way back: down, a drop's, not a climb)
    cliff = (2, 1, 1.0, 0, [(4.0, 4.0, 0.0), (5.0, 4.0, 9.0)])  # (no way on the mesh)
    g = _grid_with([steep, gentle, lift, down, cliff])
    mended, dropped, unchecked = B.mend_steep_links(g, log=lambda *a: None)
    assert (mended, dropped, unchecked) == (1, 1, 0)
    assert [r[4] for r in g.road if (r[0], r[1]) == (0, 1) and r[3] == 0] == [way]
    assert gentle in g.road and lift in g.road and down in g.road
    assert cliff not in g.road
    yd = sum(math.dist(way[i][:2], way[i + 1][:2]) for i in range(2))
    assert [r[2] for r in g.road if r[4] is way] == [pytest.approx(yd * B.ROAD_PREF)]


class _HighGround:
    """The land's ground 40 yd up everywhere: every link under it, a cave's."""

    @staticmethod
    def sample(xs, ys):
        return np.full(len(xs), 40.0)


def test_a_cave_s_steep_link_with_no_mesh_way_is_kept(monkeypatch):
    # (Plaguewood's tunnel never settled when its cave roads' links were dropped: the meshes don't walk every cave)
    class _Mesh(_FakeMeshes):
        def get(self, key):
            return ([], [], [])
    monkeypatch.setattr(B, "_Meshes", _Mesh)
    monkeypatch.setattr(B, "link_mesh_way", lambda g_, M, a, b: None)
    cave = (0, 1, 1.0, 0, [(4.0, 0.0, 0.0), (5.0, 0.0, 9.0)])
    g = _grid_with([cave])
    g._ground = _HighGround()
    assert B.mend_steep_links(g, log=lambda *a: None) == (0, 0, 1)
    assert cave in g.road
