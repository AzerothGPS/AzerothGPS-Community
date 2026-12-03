"""Piers and docks are shore for the terrain grid's sea rules (#1044, the CTO's option (c)).

The deep-sea rule (#687/#692) closes open sea far from land: `SEA_REACH_YD` from dry ground, `DEEP_REACH_YD` from water
that isn't deep. Dry ground was the terrain's alone, so the water right beside Menethil Harbor's docks (a model out on
the sea) was closed: once the world grid's bake read Data/Terrain.lua's water, a fall off the deck had no water under
it (test_floor_evidence.py, test_water_exits.py's menethil_flight). Walkable model ground over the water (docks.py,
app/azerothgps/data/dock_cells.json) counts as shore now, when it's joined to dry ground."""

import math

import numpy as np

from azerothgps.roads import docks
from azerothgps.roads.terrain import DEEP_VALUE, dock_shore

T = 533.33333


def _value(cont, x, y):
    from azerothgps import worldgrid as W
    cells, tx0, ty0 = W.terrain_lua_grid(cont)
    return int(cells[math.floor((32 - x / T - ty0) * 64), math.floor((32 - y / T - tx0) * 64)])


def test_the_water_off_menethils_deck_is_swum_not_closed():
    assert _value(0, -3937.2, -621.8) == 1  # (test_floor_evidence.MENETHIL_OFF_DECK: main's grid had it deep, 3)
    assert _value(0, -3920.0, -630.0) == 1  # (under the pier)


def test_the_strait_away_from_the_docks_stays_closed():
    # (#692's strait between the Wetlands and Hillsbrad: no pier there, still deep)
    assert _value(0, -2000.0, -1000.0) == DEEP_VALUE


def test_the_shipped_dock_cells_have_menethils_pier():
    found = docks.load()
    assert set(found) == {0, 1}
    assert any(math.dist(p, (-3920.0, -630.0)) < 15 for p in found[0])


def test_only_docks_joined_to_dry_ground_are_shore():
    wet = np.ones((40, 40), bool)
    wet[:, :5] = False  # (land down the west edge)
    dry = ~wet
    tx0 = ty0 = 30
    cell = T / 64

    def spot(row, col):  # (a cell's middle in world yards, docks.cells_mask's inverse)
        return ((32 - ty0 - (row + 0.5) / 64) * T, (32 - tx0 - (col + 0.5) / 64) * T)
    pier = [spot(20, c) for c in range(5, 15)]  # (out from the shore)
    gap = [spot(10, c) for c in range(6, 10)]  # (a cell of water before the shore: still joined)
    wreck = [spot(30, c) for c in range(30, 33)]  # (out at sea, nothing near)
    m = dock_shore(0, wet, dry, tx0, ty0, {0: pier + gap + wreck})
    assert m[20, 5:15].all() and m[10, 6:10].all()
    assert not m[30, 30:33].any()
    assert cell > 8  # (the terrain grid's 8.33 yd cells)
