"""Piers, docks and jetties: the walkable model ground standing over the sea (#1044).

The terrain grid (terrain.py) closes the sea `SEA_REACH_YD` from dry ground and the deep mask's water `DEEP_REACH_YD`
from water that isn't deep. Its dry ground is the terrain's alone, so a pier out over the water (Menethil Harbor's, a
model on the sea) wasn't shore: the harbor beside its docks was closed, and a player who fell off the deck had no water
to swim to the ladder in. A pier is land to a player, so its cells count as dry ground for both distances.

Found from the world meshes (worldmesh.py, dev data: `AGPS_WORLDMESH_DIR`), so it's written once into
`app/azerothgps/data/dock_cells.json` (`agps docks --write`) and gen-addon-data reads that without the meshes: a terrain
grid cell is a dock's when a walkable surface of the mesh stands `DOCK_MIN_Z` to `DOCK_MAX_Z` over the water's top
there (any depth: a pier's shore end stands over the shallows). Only the cells joined, 8-ways, to dry ground count
(terrain.py's `dock_shore`): a wreck or a buoy out at sea isn't shore."""

from __future__ import annotations

import json
import math
import time
from pathlib import Path

import numpy as np

from .. import worldmesh as WM
from ..paths import REPO

DOCK_MIN_Z = 0.5  # yards over the water's top: a deck, not the water's own surface or a wade
DOCK_MAX_Z = 6.0  # yards: higher is a bridge or a ship's upper deck, not climbed onto from the water
CELL_QUADS = 2  # the terrain grid's cell: 2 x 2 of the water's 4.17 yd quads
PER_TILE = 64
OUT = REPO / "app" / "azerothgps" / "data" / "dock_cells.json"


def tile_docks(job) -> list:
    """[(world x, y) of each dock cell's middle] in one map tile."""
    from ..citygrid import rasterize
    from ..worldgrid import _mesh

    cont, tx, ty = job
    wp = WM.tile_path(cont, tx, ty).with_suffix(".water.npy")
    if not wp.exists():
        return []
    water = np.load(wp)
    if not len(water):
        return []
    c = WM.T / PER_TILE
    gx0, gy0 = (31 - ty) * PER_TILE, (31 - tx) * PER_TILE
    x0, y0 = gx0 * c, gy0 * c
    tops: dict = {}
    for wx0, wy0, wx1, wy1, top, g in water:
        i, j = int(((wx0 + wx1) / 2 - x0) // c), int(((wy0 + wy1) / 2 - y0) // c)
        if 0 <= i < PER_TILE and 0 <= j < PER_TILE:
            tops.setdefault((i, j), []).append((float(top), float(g)))
    wet = {k: max(t for t, _ in v) for k, v in tops.items() if len(v) * 2 >= CELL_QUADS * CELL_QUADS}
    if not wet:
        return []
    got = WM.load_tile(cont, tx, ty)
    if got is None:
        return []
    mesh = _mesh(*got)
    if not mesh.vs:
        return []
    samples = rasterize(mesh, x0, y0, PER_TILE, PER_TILE, c, keep=lambda i, j: (i, j) in wet)
    out = []
    for (i, j), ss in samples.items():
        top = wet.get((i, j))
        if top is not None and any(top + DOCK_MIN_Z <= s[0] <= top + DOCK_MAX_Z for s in ss):
            out.append((x0 + (i + 0.5) * c, y0 + (j + 0.5) * c))
    return out


def find(conts=(0, 1), workers: int = 8, log=print) -> dict:
    """{cont: [(x, y)]}: every dock cell's middle (world yards)."""
    from multiprocessing import Pool

    out = {}
    for cont in conts:
        jobs = sorted({(cont, int(p.stem.split("_")[1]), int(p.stem.split("_")[2].split(".")[0]))
                       for p in WM.mesh_dir().glob(f"{cont}_*_*.water.npy")})
        t = time.time()
        pts = []
        with Pool(workers) as pool:
            for got in pool.imap_unordered(tile_docks, jobs, chunksize=4):
                pts += got
        out[cont] = sorted(pts)
        log(f"  cont {cont}: {len(pts)} dock cells over the water in {len(jobs)} tiles ({time.time() - t:.0f} s)")
    return out


def write(found: dict, path: Path = OUT) -> None:
    data = {str(c): [[round(x, 2), round(y, 2)] for x, y in pts] for c, pts in sorted(found.items())}
    path.write_text("{\n" + ",\n".join(f'  "{c}": ' + json.dumps(v, separators=(",", ":"))
                                       for c, v in data.items()) + "\n}\n", encoding="utf-8")


def load(path: Path = OUT) -> dict:
    """{cont: [(x, y)]} as written, or {} with no file."""
    if not path.exists():
        return {}
    return {int(c): [tuple(p) for p in v] for c, v in json.loads(path.read_text(encoding="utf-8")).items()}


def cells_mask(cont: int, shape: tuple, tx0: int, ty0: int, docks: dict | None = None) -> np.ndarray:
    """The terrain grid's cells (row = south from tile ty0, col = east from tile tx0) with a dock."""
    m = np.zeros(shape, bool)
    for x, y in (load() if docks is None else docks).get(cont, ()):
        col = int(math.floor((32 - y / WM.T - tx0) * PER_TILE))
        row = int(math.floor((32 - x / WM.T - ty0) * PER_TILE))
        if 0 <= row < shape[0] and 0 <= col < shape[1]:
            m[row, col] = True
    return m

