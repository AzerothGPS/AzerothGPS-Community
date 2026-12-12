"""Lava and deep water for routing (1.4.11, `agps liquids --write`): Data/Liquids.lua.

Two things the routes need from the game's liquids, read from the client:

- **Lava** (the LiquidTypes of the magma sound bank, 2: not slime's, 3, Felwood's and the Undercity's harmless green
  water, swum as water; the capitals' navmesh still weighs both, navmesh.AREA_MAGMA): the terrain's (each ADT's MH2O layers) and the models' (each WMO group's MLIQ, its group liquid a LiquidType
  id when the root's flags say so, else the old kinds). A cell of the world grid (8.33 yd) is lava when LAVA_SHARE of its
  quads (4.17 yd) are, with the lava's top there. The world grid and the fine patches weigh a yard on a floor in it
  (from LAVA_UNDER_Z under that top to Passability.LAVA_OVER_Z over it) as the navmesh does magma, and the terrain grid
  closes the terrain's own lava cells (Passability.lua). Blackrock Mountain's lava is its model's; Searing Gorge's and
  the Burning Steppes' the terrain's.
- **Deep water** (the terrain's water, not lava): a cell all of whose quads lie under DEEP_LAND_YD or more of water
  (the layer's lowest surface over the quad's highest point). A fall into such water hurts no one: the world grid's
  drops may land there whatever the fall (WorldGrid.lua's WATER_DROP_MAX), "Jump into the water".

Shipped as numbers only, per continent on the terrain grid's own cells (Data/Terrain.lua's tx0, ty0, w, h): `deep`,
its rows in Terrain.lua's codec (roads/terrain.py's encode_row; 1 deep water), and `lava`, runs along a row of the
world grid's cells: "gx,gy,n,top,m;" (gx = floor(X / cell), gy = floor(Y / cell), n cells on in gy, the lava's top in
yards (rounded up), m 1 for a model's lava, 0 the terrain's).
"""

from __future__ import annotations

import math
import re
import struct
import time

import numpy as np

from .extract import adt
from .roads import terrain as TR

QPT = 128  # quads a map tile's side
CPT = 64  # cells a map tile's side (the world grid's and the terrain grid's 8.33 yd)
T = adt.TILE_YD
CELL = T / CPT
LAVA_BANKS = (2,)  # LiquidType's SoundBank: magma (slime, 3, does no harm: route-quality's Felwood trips)
LAVA_SHARE = 2  # quads of a cell's four in lava: the cell's lava
# yards of water a fall lands in safely: the game swims a character (no landing, so no fall damage) once the water is
# over its head, the server cores' "under water" past 2 yd of it; a yard more for where in the cell the fall comes down
DEEP_LAND_YD = 3.0
MODEL_TILE = 4.1666625  # a WMO liquid tile's side (walknet.model_faces)
WMO_USE_LIQUID_ID = 0x4  # MOHD's flags: the groups' liquid is a LiquidType id
MOGP_LIQUID = 0x34  # offset of the group's liquid in the MOGP header


# (in the magma bank but no harm: 1.60's fel pools (Felwood, Shatter Scar Vale) and Un'Goro's tar pits, walked and swum)
NOT_LAVA = re.compile(r"\b(fel|tar)\b", re.I)


def lava_types(cd) -> set:
    """The LiquidType ids of lava: the magma sound bank's, but its fel and tar."""
    return {r["ID"] for r in cd.table("LiquidType")
            if r["SoundBank"] in LAVA_BANKS and not NOT_LAVA.search(str(r.get("Name") or ""))}


def tile_liquids(root: bytes, lava_ids: set):
    """One ADT's quads (128 x 128, row = south, col = east, as roads/terrain.tile_grid's): (bed, water, lava): the quad's
    highest point (world), the water's lowest surface over it and the lava's highest (nan: none)."""
    bed = np.full((QPT, QPT), np.nan, np.float32)
    water = np.full((QPT, QPT), np.nan, np.float32)
    lava = np.full((QPT, QPT), np.nan, np.float32)
    for magic, a, b in adt.iter_chunks(root):
        if magic == "MCNK":
            ix, iy = struct.unpack_from("<II", root, a + 4)
            if ix >= 16 or iy >= 16:
                continue
            base = struct.unpack_from("<f", root, a + 0x68 + 8)[0]
            for m2, a2, b2 in adt.iter_chunks(root, a + TR.MCNK_HEADER, b):
                if m2 == "MCVT" and b2 - a2 >= 145 * 4:
                    mcvt = np.frombuffer(root[a2:a2 + 145 * 4], np.float32)
                    bed[iy * 8:iy * 8 + 8, ix * 8:ix * 8 + 8] = TR.chunk_tops(mcvt) + base
                    break
        elif magic == "MH2O":
            for ci in range(256):
                off_inst, n_layers, _ = struct.unpack_from("<III", root, a + ci * 12)
                if not n_layers or not off_inst:
                    continue
                cy, cx = divmod(ci, 16)
                for li in range(n_layers):
                    p = a + off_inst + li * 24
                    ltype, _f, low, high, x0, y0, w, h, off_mask, _ov = struct.unpack_from("<HHffBBBBII", root, p)
                    cells = np.zeros((8, 8), bool)
                    if off_mask:
                        raw = root[a + off_mask:a + off_mask + (w * h + 7) // 8]
                        bits = np.unpackbits(np.frombuffer(raw, np.uint8), bitorder="little")[:w * h]
                        cells[y0:y0 + h, x0:x0 + w] = bits.reshape(h, w).astype(bool)
                    else:
                        cells[y0:y0 + h, x0:x0 + w] = True
                    if ltype in lava_ids:
                        sub = lava[cy * 8:cy * 8 + 8, cx * 8:cx * 8 + 8]
                        sub[cells] = np.fmax(sub[cells], high)
                    else:
                        sub = water[cy * 8:cy * 8 + 8, cx * 8:cx * 8 + 8]
                        sub[cells] = np.fmin(sub[cells], low)
    return bed, water, lava


def model_lava(cd, wmo: int, lava_ids: set) -> list:
    """A model's lava in its own frame: [(x, y, z)] each liquid tile's middle and surface."""
    from . import interiors as I

    try:
        data = cd.casc.read(wmo)
    except Exception:
        return []
    flags = 0
    for magic, a, _b in adt.iter_chunks(data):
        if magic == "MOHD":
            flags = struct.unpack_from("<H", data, a + 60)[0]
            break
    w = I.read_wmo(cd, wmo)
    if w is None:
        return []
    out = []
    for gi in range(min(w.n_groups, len(w.group_files))):
        try:
            g = cd.casc.read(w.group_files[gi])
        except Exception:
            continue
        for magic, a, b in adt.iter_chunks(g):
            if magic != "MOGP":
                continue
            gl = struct.unpack_from("<I", g, a + MOGP_LIQUID)[0]
            sub = {m: (x, y) for m, x, y in adt.iter_chunks(g, a + 68, b)}
            if "MLIQ" in sub:
                la, lb = sub["MLIQ"]
                xv, yv, xt, yt = struct.unpack_from("<4i", g, la)
                cx, cy, _cz = struct.unpack_from("<3f", g, la + 16)
                if 0 < xv * yv <= 100000 and xt > 0 and yt > 0:
                    by_id = flags & WMO_USE_LIQUID_ID
                    hs = [struct.unpack_from("<f", g, la + 30 + i * 8 + 4)[0] for i in range(xv * yv)]
                    tb = la + 30 + xv * yv * 8
                    for j in range(yt):
                        for i in range(xt):
                            k = tb + j * xt + i
                            if k >= lb or g[k] & 0x0F == 0x0F:
                                continue
                            # (by id: the group's liquid; else the old way, the tile's kind (2 magma) or the
                            # group's green lava)
                            hot = gl in lava_ids if by_id else (g[k] & 0x03) in LAVA_BANKS or gl in lava_ids
                            if hot:
                                h = max(hs[j * xv + i], hs[j * xv + i + 1], hs[(j + 1) * xv + i], hs[(j + 1) * xv + i + 1])
                                out.append((cx + (i + 0.5) * MODEL_TILE, cy + (j + 0.5) * MODEL_TILE, h))
            break
    return out


def continent_tiles(cd, cont: int):
    """(wdt, tiles with terrain, tx0, ty0, w, h): the terrain grid's frame (roads/terrain.py's _continent_grid)."""
    m = next(r for r in cd.table("Map") if r["ID"] == cont)
    wdt = adt.parse_wdt(cd.casc.read(m["WdtFileDataID"]))
    tiles = sorted(k for k, t in wdt.tiles.items() if t.root)
    tx0, ty0 = min(x for x, _ in tiles), min(y for _, y in tiles)
    tx1, ty1 = max(x for x, _ in tiles), max(y for _, y in tiles)
    return wdt, tiles, tx0, ty0, (tx1 - tx0 + 1) * CPT, (ty1 - ty0 + 1) * CPT


def cells_of(bed, water, lava):
    """A tile's quads to its cells (64 x 64): (deep, lava top (nan: none), the water's surface (nan: none), the ground's
    highest point)."""
    def blocks(a):
        return a.reshape(CPT, 2, CPT, 2).transpose(0, 2, 1, 3).reshape(CPT, CPT, 4)

    b, wt, lv = blocks(bed), blocks(water), blocks(lava)
    with np.errstate(invalid="ignore"):
        depth = wt - b
        deep = np.all(np.isfinite(depth) & (depth >= DEEP_LAND_YD), axis=2)
        hot = np.isfinite(lv).sum(axis=2) >= LAVA_SHARE
        top = np.where(hot, np.nanmax(np.where(np.isfinite(lv), lv, -np.inf), axis=2), np.nan)
        surface = np.where(deep, np.nanmin(np.where(np.isfinite(wt), wt, np.inf), axis=2), np.nan)
        high = np.nanmax(np.where(np.isfinite(b), b, -np.inf), axis=2)
    return deep & ~hot, top.astype(np.float32), surface.astype(np.float32), high.astype(np.float32)


def build(cd, cont: int, log=print) -> dict:
    """A continent's liquids: {tx0, ty0, w, h, deep (h x w bool, row = south, col = east), lava {(gx, gy): (top, model)}}."""
    from . import interiors as I
    from . import walknet

    t0 = time.time()
    wdt, tiles, tx0, ty0, W, H = continent_tiles(cd, cont)
    lava_ids = lava_types(cd)
    deep = np.zeros((H, W), bool)
    surface = np.full((H, W), np.nan, np.float32)
    high = np.full((H, W), -np.inf, np.float32)
    lava: dict = {}
    for (tx, ty) in tiles:
        try:
            bed, water, lv = tile_liquids(cd.casc.read(wdt.tiles[(tx, ty)].root), lava_ids)
        except Exception:
            continue
        dp, top, sf, hi = cells_of(bed, water, lv)
        r, c = (ty - ty0) * CPT, (tx - tx0) * CPT
        deep[r:r + CPT, c:c + CPT] = dp
        surface[r:r + CPT, c:c + CPT] = sf
        high[r:r + CPT, c:c + CPT] = hi
        for i, j in zip(*np.nonzero(np.isfinite(top))):
            # (cell (row i, col j) of the tile: its middle X = (32 - ty) T - (i + 0.5) cell, likewise Y by tx)
            gx = (32 - ty) * CPT - i - 1
            gy = (32 - tx) * CPT - j - 1
            lava[(gx, gy)] = (float(top[i, j]), 0)
    n_terrain = len(lava)
    # (the models' lava: each placed model's liquid tiles, counted by cell, LAVA_SHARE of them a cell's; and each
    # model's top over its box, ground a fall may start from, for the deep water's reach)
    seen: dict = {}
    hits: dict = {}
    for p in I.placements(cd, cont):
        got = seen.get(p.wmo)
        if got is None:
            w = I.read_wmo(cd, p.wmo)
            got = seen[p.wmo] = (model_lava(cd, p.wmo, lava_ids), w.bbox[5] if w else None)
        pts, zmax = got
        if zmax is not None:
            x0, y0, x1, y1 = p.bounds
            r0, r1 = max(0, int((32 - x1 / T - ty0) * CPT)), min(H, int((32 - x0 / T - ty0) * CPT) + 1)
            c0, c1 = max(0, int((32 - y1 / T - tx0) * CPT)), min(W, int((32 - y0 / T - tx0) * CPT) + 1)
            if r1 > r0 and c1 > c0:
                high[r0:r1, c0:c1] = np.maximum(high[r0:r1, c0:c1], p.z + zmax)
        if not pts:
            continue
        xf = walknet.Placed(p)
        for x, y, z in pts:
            X, Y, Z = xf((x, y, z))
            k = (math.floor(X / CELL), math.floor(Y / CELL))
            n, top = hits.get(k, (0, -1e9))
            hits[k] = (n + 1, max(top, Z))
    n_model = 0
    for k, (n, top) in hits.items():
        if n >= LAVA_SHARE:
            old = lava.get(k)
            if old is None or top > old[0] + MODEL_OVER_TERRAIN_Z:
                lava[k] = (top, 1)
                n_model += 1
    n_deep = int(deep.sum())
    deep &= reachable(deep, surface, high)
    # (only the water the terrain grid swims, Data/Terrain.lua's 1: the world grid's swims are there alone, its closed
    # deep sea never)
    from . import worldgrid as WGP
    own = WGP.terrain_lua_grid(cont)
    if own is not False and own[0].shape == deep.shape and own[1:] == (tx0, ty0):
        deep &= own[0] == 1
    log(f"  cont {cont}: {int(deep.sum())} cells of deep water a fall may come into ({n_deep} in all), {n_terrain} of "
        f"the terrain's lava, {n_model} of the models' ({time.time() - t0:.0f} s)")
    return {"tx0": tx0, "ty0": ty0, "w": W, "h": H, "deep": deep, "lava": lava}


# The deep water a fall comes into: ground at most FALL_REACH_CELLS off, over its surface FALL_MIN_Z or more and as
# much as it is off (WorldGrid.lua's FarDrops: a fall lands no further out than it falls, FAR_DROP_STEEP, and looks
# FAR_DROP_CELLS out). A fall within the free fall (FALL_MIN_Z: Nav.FALL_FREE) is anyone's anyway; open water out of
# reach of any fall is left out: no fall lands there, and the data stays small.
FALL_REACH_CELLS = 12
FALL_MIN_Z = 14.0


def reachable(deep, surface, high):
    from scipy import ndimage

    h = np.where(np.isfinite(high), high, -1e9)
    out = np.zeros_like(deep)
    with np.errstate(invalid="ignore"):
        for d in range(1, FALL_REACH_CELLS + 1):
            near = ndimage.maximum_filter(h, size=2 * d + 1, mode="constant", cval=-1e9)
            out |= near >= surface + max(FALL_MIN_Z, (d - 1) * CELL)
    return deep & out


MODEL_OVER_TERRAIN_Z = 5.0  # (a model's lava over the terrain's in a cell by this much: the model's kept)


def lava_runs(lava: dict) -> str:
    """The lava cells as runs along gy: "gx,gy,n,top,m;" (top rounded up to a yard; a run's cells' tops within a yard)."""
    out = []
    for gx in sorted({k[0] for k in lava}):
        ys = sorted(k[1] for k in lava if k[0] == gx)
        run = None
        for gy in ys:
            top, m = lava[(gx, gy)]
            z = math.ceil(top)
            if run and gy == run[1] + run[2] and run[3] == z and run[4] == m:
                run[2] += 1
            else:
                if run:
                    out.append(run)
                run = [gx, gy, 1, z, m]
        if run:
            out.append(run)
    return ";".join(f"{a},{b},{n},{z},{m}" for a, b, n, z, m in out)


def to_lua(cd, conts=(0, 1, 2991), log=print) -> str:
    out = [f"-- GENERATED by `agps liquids --write` (app/azerothgps/liquids.py) from client {cd.casc.version}. Do not edit by hand.",
           "-- Lava and deep water for routing (1.4.11): per continent, on Data/Terrain.lua's cells, `deep` rows from deepRow0 split",
           "-- by \"/\" (Terrain.lua's codec: 1 water a fall lands in safely) and `lava` runs \"gx,gy,n,top,m;\" of the world",
           "-- grid's cells (Passability.lua's LavaTop, DeepWaterAt).",
           "local _, ns = ...",
           "ns.Liquids = {"]
    for cont in conts:
        got = build(cd, cont, log)
        d = got["deep"]
        any_ = np.nonzero(d.any(axis=1))[0]
        r0, r1 = (int(any_[0]), int(any_[-1]) + 1) if len(any_) else (0, 0)
        rows = "/".join(TR.encode_row(row.astype(np.uint8)) for row in d[r0:r1])
        out.append(f"  [{cont}] = {{ tx0 = {got['tx0']}, ty0 = {got['ty0']}, cell = {CELL:.6f}, w = {got['w']}, "
                   f"h = {got['h']}, deepYd = {DEEP_LAND_YD:g}, deepRow0 = {r0 + 1},")
        out.append(f'    lava = "{lava_runs(got["lava"])}",')
        out.append(f'    deep = "{rows}" }},')
    out.append("}")
    return "\n".join(out) + "\n"


def write(cd, log=print):
    from .paths import ADDON_DIR

    text = to_lua(cd, log=log)
    p = ADDON_DIR / "Data" / "Liquids.lua"
    p.write_text(text, encoding="utf-8", newline="\n")
    return p, len(text)
