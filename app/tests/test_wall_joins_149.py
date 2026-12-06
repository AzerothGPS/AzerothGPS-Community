"""Durnholde Keep, 1.4.9 (Kooki3z: a route from the ring between the keep's curtain walls, Hillsbrad 76.2, 46.2, went
over the outer wall, 9 yd up in a yard). Two causes, both fixed at their source:

1. indoors.walk_joins walked the barracks' door to the land's road on the terrain grid (Passability.FindPath), which
   doesn't know the models' walls: the walk went straight through the keep's walls, and Data/Indoors.lua shipped it
   as the door's road. A walk that crosses a placed model's collision wall at a body's height is refused now.
2. worldbake.mark_roads baked that road into a world-grid road link from the yard's ground (56 yd) to the wall's top
   (65.2) a yard away: the road's samples had no heights of their own, the link's heights were laid between its two
   surfaces', and the span check (ROAD_LINK_SPAN_SLOPE over the surfaces' points, 12+ yd apart) let it by. A link whose
   made-up heights climb more than a heightless road's own follow could between two of its points is refused now."""

from __future__ import annotations

import math
from types import SimpleNamespace

import numpy as np

from azerothgps import indoors as D
from azerothgps import worldbake as B
from test_world_bake_roads import STEP_AT, _gorge

QUIET = lambda *a: None  # noqa: E731


# --- 2. mark_roads: a heightless road's link up a wall -------------------------------------------------------------

def _wall_step(monkeypatch, step: float, heights=None):
    """The gorge's step (cell 4 to 5, the mesh not joining them) as Durnholde's: its two surfaces' points at their
    cells' far sides (cell 4's at its west edge, cell 5's at its east: ~16 yd apart; Durnholde's were 12+), so the span
    check lets a 9 yd climb by; a road crossing it in a yard, its samples on the two surfaces (road_floors' pick, as
    the bake's was there), their heights `heights` (None: the land's roads', none)."""
    g = _gorge(step=step)
    a, b = g._floor[STEP_AT], g._floor[STEP_AT + 1]
    g.off[a] = 0 * 8 + 4  # (sub-cell (0, 4): the cell's west edge)
    g.off[b] = 7 * 8 + 4  # (sub-cell (7, 4): its east edge)
    x, y = (STEP_AT + 1) * g.cell, 0.5 * g.cell
    za, zb = heights or (None, None)
    roads = [(0, 0, False, [(x - 0.5, y, za), (x + 0.5, y, zb)], 1.0)]
    monkeypatch.setattr(B, "road_floors", lambda g_, roads_: [[a, b]])
    return g, a, b, roads


def test_a_heightless_road_s_link_up_a_wall_is_refused(monkeypatch):
    g, a, b, roads = _wall_step(monkeypatch, 9.2)
    span = math.dist(g.point(a), g.point(b))
    assert 9.2 <= B.ROAD_LINK_DZ + span * B.ROAD_LINK_SPAN_SLOPE  # (the span check alone lets it by: Durnholde's)
    B.mark_roads(g, roads, log=QUIET)
    assert not any(r[1] == b for r in g.road_out.get(a, ())), "a 9 yd climb in a yard made a road link"
    assert not any(r[1] == a for r in g.road_out.get(b, ()))
    assert g.links_climb_refused == 1


def test_the_dun_algaz_ramp_s_link_is_kept(monkeypatch):
    # (the tunnel north of Dun Algaz: 86.5 to 90.6 yd, the road's crossing a yard; shipped as
    # 2343:899,2343:902,...,-4089.6,-2484.0,86.5,-4089.4,-2483.0,90.6. A heightless road's follow carries it up to
    # ROAD_FOLLOW_Z from one cell's surface to the next, so its link may climb that much in a yard too)
    g, a, b, roads = _wall_step(monkeypatch, 4.1)
    B.mark_roads(g, roads, log=QUIET)
    assert any(r[1] == b for r in g.road_out.get(a, ()))
    assert g.links_climb_refused == 0


def test_a_road_with_heights_of_its_own_keeps_its_climb(monkeypatch):
    # (a recorded walk or the stairs: the road's own heights are the truth, not this rule's)
    g, a, b, roads = _wall_step(monkeypatch, 9.2, heights=(0.0, 9.2))
    B.mark_roads(g, roads, log=QUIET)
    assert any(r[1] == b for r in g.road_out.get(a, ()))
    assert g.links_climb_refused == 0


# --- 1. walk_joins: a door's walk through a model's wall ------------------------------------------------------------

DOOR = (0.0, 0.0)
ROAD = (40.0, 0.0)
WALL = ((20.0, -10.0), (20.0, 10.0))  # (a curtain wall across the walk, north to south)


class _Pass:
    """The harness's Passability: FindPath the straight walk (the terrain grid has no walls)."""

    def FindPath(self, cont, x0, y0, x1, y1):  # noqa: N802 (the addon's name)
        path = {1: x0, 2: y0, 3: (x0 + x1) / 2, 4: (y0 + y1) / 2, 5: x1, 6: y1}
        return (math.dist((x0, y0), (x1, y1)), path)


def _built():
    return [{"cont": 0, "town": "Durnholde Keep", "name": "barracks", "nodes": [DOOR, (-5.0, 0.0)], "zs": [50.0, 50.0],
             "edges": [(1, 0, [(-5.0, 0.0), DOOR], 0)], "joins": [], "doors": [0]}]


def _fake_world(monkeypatch):
    import azerothgps.gameharness as GH

    monkeypatch.setattr(GH, "start", lambda: (None, SimpleNamespace(Passability=_Pass())))
    road = SimpleNamespace(edges=[SimpleNamespace(pts=[(ROAD[0], -30.0), (ROAD[0], 30.0)])])
    monkeypatch.setattr(D, "shipped_roads", lambda cont: road)


def test_a_door_s_walk_through_a_wall_is_refused(monkeypatch):
    _fake_world(monkeypatch)
    built = _built()
    walls = D.segment_walls({0: np.array([WALL], float)})
    assert D.walk_joins(built, log=QUIET, walls=walls) == 0
    assert built[0]["joins"] == []


def test_a_door_s_walk_clear_of_walls_is_kept(monkeypatch):
    _fake_world(monkeypatch)
    built = _built()
    walls = D.segment_walls({0: np.array([((20.0, 5.0), (20.0, 10.0))], float)})  # (the wall's end, north of the walk)
    assert D.walk_joins(built, log=QUIET, walls=walls) == 1
    assert len(built[0]["joins"]) == 1


def test_the_door_s_own_wall_at_its_doorstep_doesn_t_count():
    # (the building's own wall the door is in: the walk starts on the doorstep, DOOR_CLEAR_YD of it not checked)
    walls = D.segment_walls({0: np.array([((0.5, -3.0), (0.5, -0.4)), ((0.5, 0.4), (0.5, 3.0)),
                                          ((0.9, -2.0), (0.9, 2.0))], float)})
    assert not walls(0, [DOOR, ROAD])
    assert walls(0, [DOOR, (20.0, 0.0), (20.0, 20.0)]) is False
    walls = D.segment_walls({0: np.array([WALL], float)})
    assert walls(0, [DOOR, (10.0, 0.0), ROAD])
    assert not walls(1, [DOOR, ROAD])  # (another continent's walls)


def _client():
    from azerothgps.cli import DATA, DEFAULT_WOW, PRODUCT

    from pathlib import Path
    for ref in (DATA / "ref", Path(__file__).resolve().parents[2].parent / "AzerothGPS" / "data" / "ref"):
        if (DEFAULT_WOW / ".build.info").exists() and (ref / "listfile.csv").exists():
            from azerothgps.extract.spike import ClientData
            return ClientData(DEFAULT_WOW, PRODUCT, ref)
    return None


def test_durnholde_s_barracks_walk_crosses_the_keep_s_wall():
    """The shipped walk's last leg, from the barracks (placement 461820) to the road outside the keep: through the
    keep's curtain walls, their own model (durnholdedestroyedwall.wmo, 290 by 375 yd: no building by
    buildings.MAX_SIZE_YD, a wall model by WALL_MODEL_MAX_YD)."""
    import pytest

    cd = _client()
    if cd is None:
        pytest.skip("needs the local WoW install and data/ref (listfile + dbd)")
    walls = D.model_walls(cd, clear=0.0)
    assert walls(0, [(-545.8, -1537.0), (-556.8, -1405.0)], 461820)
    assert not walls(0, [(-700.0, -1300.0), (-720.0, -1250.0)], 461820)  # (outside the keep)
