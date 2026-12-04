"""The shipped world grid's links across the model walls cut in place (item 193: the thin fences and palisades).

Item 193 (Kooki3z 2026-12-01, Hammerfall's palisade and iron fence: "we should do this everywhere"): the wall finder
(modelwalls.py) now finds palisades whose stakes have gaps between them and low fences on stone bases. The game refuses
a far drop's or a road link's way across a model wall as it searches (Passability.CrossesModelWall), but not a neighbor
step: the bake drops every step across one (worldbake.cut_wall_links), so a new wall needs its steps cut in the shipped
region folders. A full bake would change every tile the data has drifted on since (patches, roads); this splice changes
only the links that cross a wall, as the bake's own cut does (cell point to cell point, worldbake._cross), and the road
links across one (worldbake.cut_wall_roads). Each tile's string decoded (worldbake.encode_tiles' format), its links'
part written again; its counts, surfaces and heights kept character for character (the region's HPA ways, Hpa.lua,
baked again after: `agps world-grid hpa --write`).

`agps world-grid splice-walls [--cont 0,1] [--write]`: the shipped Data/ModelWalls.lua's walls against the shipped
region folders (AGPS_WORLDGRID_OUT: a trial's folders)."""

from __future__ import annotations

import math
import re
from collections import defaultdict
from pathlib import Path

from . import worldbake as WB
from .citygrid import ALPHA, DIRS

A = ALPHA
AI = {c: i for i, c in enumerate(A)}
REP = WB.REP
ZESC_CH = A[WB.ZESC]


def _unrle(part: str, kind: str) -> list:
    """A part's tokens (worldbake._rle undone): kind "c" a character each, "r" two, "z" one or four (ZESC and three),
    "l" "0" or "1" and four."""
    out, i, n = [], 0, len(part)
    while i < n:
        ch = part[i]
        if ch == REP:
            out.extend([out[-1]] * (AI[part[i + 1]] + 2))
            i += 2
            continue
        if kind == "c":
            w = 1
        elif kind == "r":
            w = 2
        elif kind == "z":
            w = 4 if ch == ZESC_CH else 1
        else:
            w = 1 if ch == "0" else 5
        out.append(part[i:i + w])
        i += w
    return out


class Tile:
    """A shipped tile's surfaces: its cells' counts and first surfaces, each surface's cell, spot, height step, links."""

    def __init__(self, key: int, s: str, per: int, cell: float):
        self.key, self.raw, self.per, self.cell = key, s, per, cell
        parts = s.split("|")
        self.parts = parts
        cnt = [AI[t] for t in _unrle(parts[0], "c")]
        assert len(cnt) == per * per, (key, len(cnt))
        recs = _unrle(parts[1], "r")
        zt = _unrle(parts[2], "z")
        lk = _unrle(parts[3], "l")
        n = sum(cnt)
        assert len(recs) == n and len(zt) == n and len(lk) == n, (key, n, len(recs), len(zt), len(lk))
        self.cnt, self.n = cnt, n
        self.first = [0] * (per * per)
        acc = 0
        for ci in range(per * per):
            self.first[ci] = acc
            acc += cnt[ci]
        self.cellof = [0] * n
        for ci in range(per * per):
            for k in range(cnt[ci]):
                self.cellof[self.first[ci] + k] = ci
        self.off = [AI[r[1]] for r in recs]
        # (the heights: worldbake.encode_tiles' predictions)
        zq, pos, last, prev = [0] * n, 0, None, []
        for ci in range(per * per):
            c_ = cnt[ci]
            if ci % per == 0:
                prev = []
            if not c_:
                prev = []
                continue
            cz = []
            for k in range(c_):
                t = zt[pos]
                if len(t) == 4:
                    v = (AI[t[1]] << 12) | (AI[t[2]] << 6) | AI[t[3]]
                else:
                    pred = prev[k] if k < len(prev) else (prev[-1] if prev else last)
                    v = pred + AI[t] - 31
                zq[pos] = v
                last = v
                cz.append(v)
                pos += 1
            prev = cz
        self.zq = zq
        tx, ty = key // 64, key % 64
        self.gx0, self.gy0 = (31 - ty) * per, (31 - tx) * per
        imp = [self.implied(s_) for s_ in range(n)]
        self.links = []
        for s_ in range(n):
            t = lk[s_]
            if t == "0":
                self.links.append(list(imp[s_]))
            else:
                d = []
                for m in range(4):
                    v = AI[t[1 + m]]
                    d += [v // 8, v % 8]
                self.links.append([(imp[s_][q] + d[q]) % 8 for q in range(8)])
        self.imp = imp
        self.changed = False

    def implied(self, s: int) -> list:
        """worldbake.implied_rows for one surface: per direction the same tile's neighbor surface nearest in height."""
        per = self.per
        ci = self.cellof[s]
        a, b = ci // per, ci % per
        out = [0] * 8
        for d, (dx, dy) in enumerate(DIRS):
            na, nb = a + dx, b + dy
            if not (0 <= na < per and 0 <= nb < per):
                continue
            nci = na * per + nb
            f, c_ = self.first[nci], self.cnt[nci]
            best, bk = 10 ** 9, 0
            for k in range(min(c_, 7)):
                dz = abs(self.zq[f + k] - self.zq[s])
                if dz < best:
                    best, bk = dz, k + 1
            out[d] = bk if best <= WB.IMPLIED_Q else 0
        return out

    def gxy(self, s: int) -> tuple:
        ci = self.cellof[s]
        return self.gx0 + ci // self.per, self.gy0 + ci % self.per

    def point(self, s: int) -> tuple:
        gx, gy = self.gxy(s)
        o = self.off[s]
        return (gx + (o // 8 + 0.5) / 8) * self.cell, (gy + (o % 8 + 0.5) / 8) * self.cell

    def encode(self) -> str:
        lks = []
        for s in range(self.n):
            L, I = self.links[s], self.imp[s]
            diff = [(L[q] - I[q]) % 8 for q in range(8)]
            if not any(diff):
                lks.append("0")
            else:
                lks.append("1" + "".join(A[diff[2 * m] * 8 + diff[2 * m + 1]] for m in range(4)))
        return "|".join(self.parts[:3] + [WB._rle(lks)])


TILE_RE = re.compile(r'\n  \[(\d+)\] = "([^"]*)",')
LINKS_RE = re.compile(r'\n  links = "([^"]*)",')


class Shipped:
    """A continent's shipped region folders: tiles decoded when first asked for."""

    def __init__(self, cont: int, root: Path | None = None):
        self.cont = cont
        self.root = Path(root or WB.addons_root())
        head = WB.out_path(cont)
        head = (self.root / "AzerothGPS" / "Data" / head.name) if not head.exists() else head
        t = head.read_text(encoding="utf-8")
        self.per = int(re.search(r"per = (\d+)", t).group(1))
        self.cell = float(re.search(r"cell = ([\d.]+)", t).group(1))
        self.files, self.raw = {}, {}
        for folder in sorted(self.root.glob(f"AzerothGPS_WG{cont}_*")):
            f = folder / "Data.lua"
            if not f.exists():
                continue
            for k, v in TILE_RE.findall(f.read_text(encoding="utf-8")):
                self.raw[int(k)] = v
                self.files[int(k)] = f
        self.tiles = {}

    def tile(self, key: int):
        if key not in self.raw:
            return None
        if key not in self.tiles:
            T = Tile(key, self.raw[key], self.per, self.cell)
            if T.encode() != T.raw:  # (the decode checked: its links written back give the string again)
                raise ValueError(f"cont {self.cont} tile {key}: doesn't encode back to its string")
            self.tiles[key] = T
        return self.tiles[key]

    def at(self, gx: int, gy: int):
        """The tile a cell is in, and the cell's index there."""
        per = self.per
        key = (31 - gy // per) * 64 + (31 - gx // per)
        T = self.tile(key)
        if T is None:
            return None, None
        return T, (gx - T.gx0) * per + (gy - T.gy0)


def wall_segments(cont: int, walls: dict | None = None) -> list:
    """The model walls' segments as the game has them (Data/ModelWalls.lua's half yards): [(ax, ay, bx, by)].
    `walls` {cont: [outline]} (modelwalls' json) or the shipped file's."""
    from . import modelwalls as MW
    if walls is None:
        from .gameharness import start
        _lua, ns = start()
        out = []
        for w in ns.Passability.ModelWallOutlines(cont).values():
            pts = [w[i] for i in range(1, len(w) + 1)]
            for i in range(0, len(pts) - 3, 2):
                out.append((pts[i], pts[i + 1], pts[i + 2], pts[i + 3]))
        return out
    out = []
    for w in walls.get(cont, []):
        q = [float(v) * MW.Q for v in MW.encode(w).split(",")]
        x, y = q[0], q[1]
        pts = [(x, y)]
        for i in range(2, len(q), 2):
            x, y = x + q[i], y + q[i + 1]
            pts.append((x, y))
        out += [(a[0], a[1], b[0], b[1]) for a, b in zip(pts, pts[1:])]
    return out


def cut(S: Shipped, segs: list, log=print) -> dict:
    """Every shipped neighbor step across one of `segs` dropped, both ways (worldbake.cut_wall_links' rule); and the
    road links across one (cut_wall_roads'). Returns the counts and the cut links' places."""
    c = S.cell
    cuts, where = 0, defaultdict(int)
    for ax, ay, bx, by in segs:
        i0, i1 = int(math.floor(min(ax, bx) / c)) - 1, int(math.floor(max(ax, bx) / c)) + 1
        j0, j1 = int(math.floor(min(ay, by) / c)) - 1, int(math.floor(max(ay, by) / c)) + 1
        for gx in range(i0, i1 + 1):
            for gy in range(j0, j1 + 1):
                T, ci = S.at(gx, gy)
                if T is None:
                    continue
                f = T.first[ci]
                for s in range(f, f + T.cnt[ci]):
                    px, py = T.point(s)
                    for d, (dx, dy) in enumerate(DIRS):
                        v = T.links[s][d]
                        if not v:
                            continue
                        U, nci = S.at(gx + dx, gy + dy)
                        if U is None or v > U.cnt[nci]:
                            continue
                        qx, qy = U.point(U.first[nci] + v - 1)
                        if WB._cross(px, py, qx, qy, ax, ay, bx, by):
                            T.links[s][d] = 0
                            T.changed = True
                            cuts += 1
                            where[(round(px / 50) * 50, round(py / 50) * 50)] += 1
    log(f"  cont {S.cont}: {len(segs)} wall segments, {cuts} grid links across them cut in "
        f"{sum(1 for t in S.tiles.values() if t.changed)} tiles")
    return {"links": cuts, "tiles": sorted(k for k, t in S.tiles.items() if t.changed), "where": dict(where)}


def cut_roads(S: Shipped, segs: list, log=print) -> dict:
    """The region folders' road links across one of `segs` dropped: {folder file: new links string}, count."""
    out, n = {}, 0
    files = sorted(set(S.files.values()))
    for f in files:
        text = f.read_text(encoding="utf-8")
        m = LINKS_RE.search(text)
        if not m or not m.group(1):
            continue
        keep, dropped = [], 0
        for item in m.group(1).split(";"):
            vals = item.split(",")
            pts = [(float(vals[i]), float(vals[i + 1])) for i in range(4, len(vals) - 2, 3)]
            hit = False
            for (px, py), (qx, qy) in zip(pts, pts[1:]):
                for ax, ay, bx, by in segs:
                    if (min(ax, bx) - 50 < px < max(ax, bx) + 50 and min(ay, by) - 50 < py < max(ay, by) + 50
                            and WB._cross(px, py, qx, qy, ax, ay, bx, by)):
                        hit = True
                        break
                if hit:
                    break
            if hit:
                dropped += 1
            else:
                keep.append(item)
        if dropped:
            out[f] = ";".join(keep)
            n += dropped
    log(f"  cont {S.cont}: {n} road links across the walls dropped")
    return {"files": out, "roads": n}


def check_roundtrip(S: Shipped, keys) -> int:
    """Tiles whose decode and encode don't give their string back (should be none)."""
    bad = 0
    for k in keys:
        T = S.tile(k)
        if T.encode() != T.raw:
            bad += 1
    return bad


def write(S: Shipped, roads: dict, log=print) -> list:
    """The changed tiles' strings and the roads' links written into their region files. Returns the files."""
    byfile = defaultdict(dict)
    for k, T in S.tiles.items():
        if T.changed:
            byfile[S.files[k]][k] = T.encode()
    files = sorted(set(byfile) | set(roads))
    for f in files:
        text = f.read_text(encoding="utf-8")
        for k, s in byfile.get(f, {}).items():
            old = f'\n  [{k}] = "{S.raw[k]}",'
            assert text.count(old) == 1, (f, k)
            text = text.replace(old, f'\n  [{k}] = "{s}",')
        if f in roads:
            text = LINKS_RE.sub(lambda m: f'\n  links = "{roads[f]}",', text, count=1)
        f.write_text(text, encoding="utf-8", newline="\n")
    log(f"  cont {S.cont}: wrote {len(files)} region files")
    return files


def splice(cont: int, walls: dict | None = None, write_: bool = False, log=print) -> dict:
    S = Shipped(cont)
    segs = wall_segments(cont, walls)
    st = cut(S, segs, log)
    bad = check_roundtrip(S, [k for k in S.tiles if not S.tiles[k].changed][:200])
    st["roundtrip_bad"] = bad
    if bad:
        raise SystemExit(f"cont {cont}: {bad} tiles don't encode back to their strings; nothing written")
    r = cut_roads(S, segs, log)
    st["roads"] = r["roads"]
    if write_:
        st["files"] = [str(p) for p in write(S, r["files"], log)]
    return st
