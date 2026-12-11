"""Drop links in the fine patches and the building grids (1.4.11; Kooki3z 2026-12-11, from a look at how another addon
does Blackrock Mountain's spell jumps: the idea only, built from our own data). Before, a patch and a building's grid
were walk-only (finepatch.box_grid: "walked links only, never a drop"), so a leg handed to one never took a spell jump.

A drop is an edge where the player steps off one floor and lands on a lower one in the next cell: from a surface, in
one of its 8 directions, onto the highest surface of the neighbor cell under it (the floor a fall lands on), DROP_MIN
or more lower and DROP_MAX at most, that direction not already walked onto a floor about as high. Kept only where the
fall is clear (the Forgewright's Tomb lesson, WorldGrid.lua's WG.NO_DROP_IN: a fall must never pass through a wall or a
floor): the way off the edge, level at body heights (BODY_Z) from the surface's point to the landing's, and the fall
straight down there to the landing, cross none of the grid's own triangles (the client's collision: the models'
faces, walls and railings and floors, and the terrain's). A landing in WorldGrid.lua's NO_DROP_IN boxes is never kept.

The fall's height is the two surfaces' heights; whether it needs a fall spell is decided in the game by the player's
own safe drop (Nav.SafeDrop, the world grid's x.maxDrop rule; FallSpells), counted here against the world grid's own
threshold (worldgrid.SAFE_DROP_HIDDEN, about 39 yd: SPELL_Z).

Encoding: the grid string (buildinggrid.encode's "x0,y0,w,h|counts|recs|zs|links") gets a sixth part, "|drops":
its first character the width W (in characters) of a surface's index, then per drop the top surface's index (W
characters, the decoder's order: cells a-major, then b, then the cell's surfaces), and one character d * 8 + k (its
direction 0-7, citygrid.DIRS, and the landing's place k 0-6 in that neighbor cell). Sorted by the top's index. Read by
BuildingGrid.lua's BG.Decode (both grids), its links made by BG.AddDrops.

`agps grid-drops` (the shipped grids, their surfaces kept as they are; only the drops part added): the fine patches'
from their clusters' triangles (finepatch.tris_dir, `--tris` extra folders), the building grids' from their variants'
(buildinggrid.tris_dir). Heavy: run it where the bakes run.
"""

from __future__ import annotations

import json
import math
import re
from pathlib import Path

import numpy as np

from . import citygrid as CGP

DROP_MIN = 3.0  # yards: a fall this big or more is a drop (WorldGrid.lua's WG.DROP_Z)
DROP_MAX = 400.0  # yards (worldgrid.DROP_FAR, FallSpells' DROP_CAP)
WALK_Z = 2.0  # yards: a direction already linked onto a floor this near the top's height is walked, no drop that way
BODY_Z = (0.5, 1.2, 1.9)  # yards over the top's floor the way off the edge is checked at (a railing, a wall, a low roof)
LAND_CLEAR_Z = 0.4  # yards over the landing the fall's check stops (its own floor not counted)
TOP_CLEAR_Z = 0.5  # yards over the top the fall's check starts
BUCKET = 4.0  # yards: the triangles' buckets
SPELL_Z = None  # (worldgrid.SAFE_DROP_HIDDEN, read when first needed)
PER_TOP = 2  # drops kept a top surface at most (the nearest falls first: one per landing floor)


def spell_z() -> float:
    global SPELL_Z
    if SPELL_Z is None:
        from . import worldgrid as WGP
        SPELL_Z = float(WGP.SAFE_DROP_HIDDEN)
    return SPELL_Z


# --- the triangles ------------------------------------------------------------------------------------------------------

class Tris:
    """Triangles (N, 3, 3) bucketed by BUCKET yards of their xy box, for the segment checks."""

    def __init__(self, T: np.ndarray):
        T = np.asarray(T, np.float64).reshape(-1, 3, 3)
        self.T = T
        self.idx: dict = {}
        if not len(T):
            return
        lo, hi = T.min(axis=1), T.max(axis=1)
        bx0, by0 = np.floor(lo[:, 0] / BUCKET).astype(int), np.floor(lo[:, 1] / BUCKET).astype(int)
        bx1, by1 = np.floor(hi[:, 0] / BUCKET).astype(int), np.floor(hi[:, 1] / BUCKET).astype(int)
        for i in range(len(T)):
            for bx in range(bx0[i], bx1[i] + 1):
                for by in range(by0[i], by1[i] + 1):
                    self.idx.setdefault((bx, by), []).append(i)
        self.idx = {k: np.array(v, int) for k, v in self.idx.items()}

    def near(self, ax, ay, bx, by):
        got = []
        for qx in range(int(math.floor(min(ax, bx) / BUCKET)), int(math.floor(max(ax, bx) / BUCKET)) + 1):
            for qy in range(int(math.floor(min(ay, by) / BUCKET)), int(math.floor(max(ay, by) / BUCKET)) + 1):
                v = self.idx.get((qx, qy))
                if v is not None:
                    got.append(v)
        if not got:
            return None
        return self.T[np.unique(np.concatenate(got))]

    def hits(self, p0, p1) -> bool:
        """Whether segment p0-p1 crosses a triangle (worldgrid._segment_hit_t's Moller-Trumbore, both sides)."""
        from .worldgrid import _segment_hit_t
        T = self.near(p0[0], p0[1], p1[0], p1[1])
        if T is None:
            return False
        return _segment_hit_t(np.asarray(p0, float), np.asarray(p1, float), T) is not None


def fall_clear(tris: Tris, top: tuple, land: tuple) -> bool:
    """Whether the fall from `top` (x, y, z: the top surface's point) to `land` (the landing's) passes no geometry: the
    way off the edge level at each BODY_Z over the top, and straight down at the landing from TOP_CLEAR_Z over the top
    to LAND_CLEAR_Z over the landing (a wall, a railing, a floor or a ceiling in between: no drop)."""
    tx, ty, tz = top
    lx, ly, lz = land
    for h in BODY_Z:
        if tris.hits((tx, ty, tz + h), (lx, ly, tz + h)):
            return False
    return not tris.hits((lx, ly, tz + TOP_CLEAR_Z), (lx, ly, lz + LAND_CLEAR_Z))


# --- the drops of a decoded grid ----------------------------------------------------------------------------------------

def points(d: dict, cell: float) -> dict:
    """{(a, b, k): (x, y, z)} of a decoded grid (buildinggrid.decode's): each surface's point, its frame's yards."""
    out = {}
    for (a, b), ss in d["cells"].items():
        for k, s in enumerate(ss):
            z, _f, ox, oy, _l = s
            out[(a, b, k)] = (d["x0"] + (a + (ox + 0.5) / 8) * cell, d["y0"] + (b + (oy + 0.5) / 8) * cell, z)
    return out


def find(d: dict, cell: float, tris: Tris, no_drop=None) -> list:
    """The drops of decoded grid `d` (frame yards, its triangles in the same frame): [(a, b, k, dir, k2, fall)].
    `no_drop(x, y, z)`: a landing (frame) never taken (WG.NO_DROP_IN, in the world's frame)."""
    pts = points(d, cell)
    cells = d["cells"]
    out = []
    for (a, b), ss in cells.items():
        for k, s in enumerate(ss):
            zs, _f, _ox, _oy, links = s
            top = pts[(a, b, k)]
            found = []
            for di, (dx, dy) in enumerate(CGP.DIRS):
                nb = cells.get((a + dx, b + dy))
                if not nb:
                    continue
                lk = links[di]
                if lk > 0 and lk <= len(nb) and abs(nb[lk - 1][0] - zs) <= WALK_Z:
                    continue  # (walked that way: no edge)
                # (the floor a fall there lands on: the highest under the top)
                under = [(t[0], kk) for kk, t in enumerate(nb) if t[0] < zs - 0.5]
                if not under:
                    continue
                zt, kk = max(under)
                fall = zs - zt
                if fall < DROP_MIN or fall > DROP_MAX:
                    continue
                if lk == kk + 1:
                    continue  # (already a link of the grid's: walked down)
                found.append((fall, di, kk))
            seen = set()
            kept = 0
            for fall, di, kk in sorted(found):
                dx, dy = CGP.DIRS[di]
                key = (a + dx, b + dy, kk)
                if key in seen or kept >= PER_TOP:
                    continue
                land = pts[key]
                if no_drop and no_drop(*land):
                    continue
                if not fall_clear(tris, top, land):
                    continue
                seen.add(key)
                kept += 1
                out.append((a, b, k, di, kk, round(fall, 2)))
    return out


def order(d: dict) -> dict:
    """{(a, b, k): its index in the decoder's order (cells a-major, then b, then the cell's surfaces)}."""
    idx, n = {}, 0
    for a in range(d["w"]):
        for b in range(d["h"]):
            for k in range(len(d["cells"].get((a, b), ()))):
                idx[(a, b, k)] = n
                n += 1
    return idx


def encode(d: dict, drops: list) -> str:
    """The drops part (the module's doc), "" with none."""
    if not drops:
        return ""
    A = CGP.ALPHA
    idx = order(d)
    n = len(idx)
    W = 1
    while 64 ** W <= n:
        W += 1
    rows = sorted((idx[(a, b, k)], di * 8 + kk) for a, b, k, di, kk, _f in drops)
    out = [A[W]]
    for s, v in rows:
        out.append("".join(A[(s // 64 ** (W - 1 - q)) % 64] for q in range(W)) + A[v])
    return "".join(out)


def decode_part(part: str) -> list:
    """[(index, dir, k)] of a drops part."""
    if not part:
        return []
    A = CGP.ALPHA
    W = A.index(part[0])
    out = []
    for i in range(1, len(part), W + 1):
        s = 0
        for q in range(W):
            s = s * 64 + A.index(part[i + q])
        v = A.index(part[i + W])
        out.append((s, v // 8, v % 8))
    return out


def with_drops(s: str, part: str) -> str:
    """Grid string `s` with its drops part `part` (any old one replaced; none: the five parts as before)."""
    base = "|".join(s.split("|")[:5])
    return base + "|" + part if part else base


# --- WorldGrid.lua's NO_DROP_IN ------------------------------------------------------------------------------------------

def no_drop_boxes() -> dict:
    """{cont: [(x0, y0, x1, y1, z0, z1)]} of WorldGrid.lua's WG.NO_DROP_IN."""
    from .paths import ADDON_DIR
    txt = (ADDON_DIR / "WorldGrid.lua").read_text(encoding="utf-8")
    m = re.search(r"WG\.NO_DROP_IN = \{(.*?)\n\}", txt, re.S)
    out: dict = {}
    if not m:
        return out
    for cont, body in re.findall(r"\[(\d+)\] = \{(.*?)\n  \},", m.group(1), re.S):
        for nums in re.findall(r"\{ (-?[\d.]+), (-?[\d.]+), (-?[\d.]+), (-?[\d.]+), (-?[\d.]+), (-?[\d.]+) \}", body):
            out.setdefault(int(cont), []).append(tuple(float(v) for v in nums))
    return out


def in_boxes(boxes, x, y, z) -> bool:
    return any(b[0] <= x <= b[2] and b[1] <= y <= b[3] and b[4] <= z <= b[5] for b in boxes)


# --- the fine patches ---------------------------------------------------------------------------------------------------

def patch_tris(pid: int, dirs) -> np.ndarray | None:
    """A patch's cluster's triangles (terrain and models, world yards), from the first folder holding <pid>.npz."""
    for d in dirs:
        p = Path(d) / f"{pid}.npz"
        if p.exists():
            with np.load(p) as z:
                parts = [np.asarray(z["terrain"], float).reshape(-1, 3, 3), np.asarray(z["models"], float).reshape(-1, 3, 3)]
            return np.concatenate(parts)
    return None


def patch_drops(enc: str, origin: tuple, cont: int, T: np.ndarray, boxes=None) -> tuple:
    """(the drops part, the drops [(..., fall)]) of a shipped patch (its string, its origin) from its triangles."""
    from . import buildinggrid as BGP
    from . import finepatch as FP
    d = BGP.decode(enc)
    ox, oy, oz = origin
    T2 = T - np.array([ox, oy, oz])
    # (only those round the patch's box)
    x1, y1 = d["x0"] + d["w"] * FP.CELL, d["y0"] + d["h"] * FP.CELL
    lo, hi = T2.min(axis=1), T2.max(axis=1)
    keep = (hi[:, 0] >= d["x0"] - 4) & (lo[:, 0] <= x1 + 4) & (hi[:, 1] >= d["y0"] - 4) & (lo[:, 1] <= y1 + 4)
    tris = Tris(T2[keep])
    bx = (boxes or {}).get(cont, [])
    nd = (lambda x, y, z: in_boxes(bx, x + ox, y + oy, z + oz)) if bx else None
    drops = find(d, FP.CELL, tris, nd)
    return encode(d, drops), drops


def run_patches(write: bool = False, only=None, tris_dirs=(), log=print) -> dict:
    """`agps grid-drops --patches`: every shipped patch's drops (`only`: these ids), the files rewritten with `write`."""
    from . import finepatch as FP
    from . import worldbake as WB
    dirs = [FP.tris_dir()] + [Path(p) for p in tris_dirs]
    boxes = no_drop_boxes()
    root = WB.addons_root()
    stats = {"patches": 0, "drops": 0, "spell": 0, "missing": [], "by": {}}
    new = {}
    for r in FP.shipped_results(root):
        if only and r["id"] not in only:
            continue
        T = patch_tris(r["id"], dirs)
        if T is None:
            stats["missing"].append(r["id"])
            continue
        part, drops = patch_drops(r["enc"], r["origin"], r["cont"], T, boxes)
        spell = sum(1 for q in drops if q[5] > spell_z())
        stats["patches"] += 1
        stats["drops"] += len(drops)
        stats["spell"] += spell
        stats["by"][r["id"]] = {"cont": r["cont"], "origin": r["origin"], "drops": len(drops), "spell": spell,
                                "bytes": len(part)}
        new[r["id"]] = with_drops(r["enc"], part)
        log(f"  patch {r['id']}: {len(drops)} drops ({spell} past {spell_z():.0f} yd), {len(part)} bytes")
    if write and new:
        for f in sorted((root / FP.FOLDER).glob("Patches*.lua")):
            txt = f.read_text(encoding="utf-8")

            def rep(m):
                i = int(m.group(1))
                return f'\n  [{i}] = "{new[i]}",' if i in new else m.group(0)
            out = re.sub(r'\n  \[(\d+)\] = "([^"]*)",', rep, txt)
            if out != txt:
                f.write_text(out, encoding="utf-8", newline="\n")
                log(f"  wrote {f.name}")
    return stats


# --- the building grids -------------------------------------------------------------------------------------------------

def variant_drops(enc: str, T: np.ndarray) -> tuple:
    from . import buildinggrid as BGP
    d = BGP.decode(enc)
    drops = find(d, BGP.CELL, Tris(T))
    return encode(d, drops), drops


def run_buildings(write: bool = False, only=None, log=print) -> dict:
    """`agps grid-drops --buildings`: every shipped variant's drops, the regions' Buildings.lua rewritten with `write`.
    No NO_DROP_IN check here (a variant's frame is shared by its placements): the game's search checks it (BuildingGrid.lua)."""
    from . import buildinggrid as BGP
    from . import worldbake as WB
    root = WB.addons_root()
    ship = BGP.shipped(root)
    encs = {}
    for reg in ship.values():
        encs.update(reg["m"])
    stats = {"variants": 0, "drops": 0, "spell": 0, "missing": [], "by": {}}
    new = {}
    for vid, enc in sorted(encs.items()):
        if only and vid not in only:
            continue
        p = BGP.tris_dir() / f"{vid}.npz"
        if not p.exists():
            stats["missing"].append(vid)
            continue
        with np.load(p) as z:
            T = np.asarray(z["T"], float).reshape(-1, 3, 3)
        part, drops = variant_drops(enc, T)
        spell = sum(1 for q in drops if q[5] > spell_z())
        stats["variants"] += 1
        stats["drops"] += len(drops)
        stats["spell"] += spell
        if drops:
            stats["by"][vid] = {"drops": len(drops), "spell": spell, "bytes": len(part)}
        new[vid] = with_drops(enc, part)
    log(f"  {stats['variants']} building grids: {stats['drops']} drops ({stats['spell']} past {spell_z():.0f} yd)")
    if write and new:
        n = 0
        for f in sorted(root.glob(f"AzerothGPS_WG*/{BGP.FILE}")):
            txt = f.read_text(encoding="utf-8")

            def rep(m):
                i = int(m.group(1))
                return f'\n  [{i}] = "{new[i]}",' if i in new else m.group(0)
            out = re.sub(r'\n  \[(\d+)\] = "([^"]*)",', rep, txt)
            if out != txt:
                f.write_text(out, encoding="utf-8", newline="\n")
                n += 1
        log(f"  wrote {n} regions' {BGP.FILE}")
    return stats


def run(patches: bool = True, buildings: bool = True, write: bool = False, only=None, tris_dirs=(), log=print) -> dict:
    from .paths import data_dir
    st = {}
    if patches:
        st["patches"] = run_patches(write, only, tris_dirs, log)
    if buildings:
        st["buildings"] = run_buildings(write, only, log)
    out = data_dir() / "debug" / "griddrops.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(st, indent=1, default=str), encoding="utf-8")
    return st
