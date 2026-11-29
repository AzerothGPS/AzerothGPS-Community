"""The quick sketch's graph (1.4.3, Kooki3z: "SPF gives this initial glowing line quickly and ours stays a faded straight
line until worked out, can we give a faded path immediately until confirmed to give players a general direction to
start?"): the HPA* tiles' ways (worldhpa.py's strings, AzerothGPS_WGHPA) boiled down to what a few ms of search can
read in game (WorldHPA.lua's HP.Sketch, the faded path shown while the grid works a leg out, Router.GridWaiting).

- Each tile's ways in and out put in groups the tile joins inside (a way in i and a way out j in one group when the
  bake has a cost from i to j at its own drop limit): a node a group (`tiles`: each tile's first node and count).
- The crossings from one node onto a node of the next tile, close ones (CLUSTER_YD) as one: a hop (`g`: the node it
  goes onto and its point), the hops listed by the node they leave (`nf`: each node's first hop; the last entry one past
  the end). Strings (WorldGrid's alphabet), read a node at a time in game: a table of numbers took four times the memory.
- The point of a hop: the middle of its crossing's two cells (the one nearest the middle of the crossings it stands for).

Made from the shipped strings alone (no client data), so `agps world-grid sketch --write` brings it up to date after any
HPA bake, and the HPA bake writes it too (worldhpa.hpa_text). Written into each Hpa<cont>.lua as `sk`."""

from __future__ import annotations

import math
import re
from pathlib import Path

ALPHA = "0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz-_"
DEC = {ch: i for i, ch in enumerate(ALPHA)}
CLUSTER_YD = 80.0  # (crossings between the same two nodes this near: one hop)
ROW = 18  # (numbers a line in the written file)


def _num(s: str, p: int, w: int) -> int:
    v = 0
    for ch in s[p:p + w]:
        v = v * 64 + DEC[ch]
    return v


def decode_tile(s: str):
    """A tile's string (worldhpa.py's format): (ins [(s, ci)], outs [(s, ci, tkey, ts, tci, cost_units, fall)],
    costs {(i, j): biggest drop}), i and j 0-based."""
    n_e, n_x = _num(s, 6, 2), _num(s, 8, 2)
    p = 10
    ins, outs = [], []
    for _ in range(n_e):
        ins.append((_num(s, p, 3), _num(s, p + 3, 2)))
        p += 5
    for _ in range(n_x):
        outs.append((_num(s, p, 3), _num(s, p + 3, 2), _num(s, p + 5, 2), _num(s, p + 7, 3), _num(s, p + 10, 2),
                     _num(s, p + 12, 2), DEC[s[p + 14]]))
        p += 15
    costs = {}
    k, total = 0, n_e * n_x
    while k < total:
        if s[p] == "_":
            k += DEC[s[p + 1]] + 1
            p += 2
        else:
            costs[(k // n_x, k % n_x)] = DEC[s[p + 3]]
            p += 4
            k += 1
    return ins, outs, costs


def cell_pt(key: int, ci: int, per: int, cell: float) -> tuple[float, float]:
    """A cell's middle (WorldHPA.lua's CellPt)."""
    tx, ty = key // 64, key % 64
    gx0, gy0 = (31 - ty) * per, (31 - tx) * per
    return (gx0 + ci // per + 0.5) * cell, (gy0 + ci % per + 0.5) * cell


def graph(tiles: dict, per: int, cell: float, drop: int, unit: int = 2) -> dict:
    """The sketch's graph from the tiles' strings ({key: str}): {"tiles": [key, first node, count, ...], "nf": [...],
    "g": [to node, x, y, cost, ...]} (nodes and hops 1-based, as Lua's)."""
    dec = {k: decode_tile(s) for k, s in tiles.items()}
    node_of_in, node_of_out = {}, {}  # (key, index) -> node
    tile_rows = []
    n = 0
    for k in sorted(dec):
        ins, outs, costs = dec[k]
        n_e = len(ins)
        up = list(range(n_e + len(outs)))

        def root(a):
            while up[a] != a:
                up[a] = up[up[a]]
                a = up[a]
            return a
        for (i, j), md in costs.items():
            if md <= drop:
                a, b = root(i), root(n_e + j)
                if a != b:
                    up[a] = b
        roots = {}
        for q in range(n_e + len(outs)):
            r = root(q)
            if r not in roots:
                roots[r] = n + 1 + len(roots)
            if q < n_e:
                node_of_in[(k, ins[q][0])] = roots[r]
            else:
                node_of_out[(k, q - n_e)] = roots[r]
        if roots:
            tile_rows.append((k, n + 1, len(roots)))
        n += len(roots)
    hops = {}  # from node -> to node -> [(x, y, cost)]
    for k in sorted(dec):
        _, outs, _ = dec[k]
        for j, (_s, ci, tkey, ts, tci, cost, fall) in enumerate(outs):
            if fall > drop or tkey == k:
                continue
            a = node_of_out.get((k, j))
            b = node_of_in.get((tkey, ts))
            if a is None or b is None:
                continue
            ax, ay = cell_pt(k, ci, per, cell)
            bx, by = cell_pt(tkey, tci, per, cell)
            hops.setdefault(a, {}).setdefault(b, []).append(((ax + bx) / 2, (ay + by) / 2, cost * unit))
    nf, g = [], []
    for node in range(1, n + 1):
        nf.append(len(g) + 1)
        for b in sorted(hops.get(node, {})):
            for pts in _clusters(hops[node][b]):
                mx = sum(p[0] for p in pts) / len(pts)
                my = sum(p[1] for p in pts) / len(pts)
                x, y, _ = min(pts, key=lambda p: (p[0] - mx) ** 2 + (p[1] - my) ** 2)
                g.append((b, round(x), round(y)))
    nf.append(len(g) + 1)
    flat = []
    for row in tile_rows:
        flat += list(row)
    return {"tiles": flat, "nf": nf, "g": g, "nodes": n}


def _clusters(pts: list) -> list:
    """The crossings as groups, each within CLUSTER_YD of another of its own (single link, in the order given)."""
    groups: list[list] = []
    for p in pts:
        near = [gr for gr in groups if any(math.dist(p[:2], q[:2]) <= CLUSTER_YD for q in gr)]
        if not near:
            groups.append([p])
            continue
        first = near[0]
        first.append(p)
        for other in near[1:]:
            first += other
            groups.remove(other)
    return groups


OFF = 131072  # (a point's yards plus this: 3 characters)


def _enc(v: int, w: int) -> str:
    out = []
    for _ in range(w):
        out.append(ALPHA[v % 64])
        v //= 64
    assert v == 0
    return "".join(reversed(out))


def lua_text(sk: dict) -> str:
    """The `sk = { ... }` field's lines: `tiles` numbers (key, first node, count), `nf` each node's first hop (3
    characters a node, WorldGrid's alphabet), `g` the hops (9 characters each: the node it goes onto, x and y plus OFF)."""
    tiles = sk["tiles"]
    rows = [", ".join(str(v) for v in tiles[i:i + ROW]) for i in range(0, len(tiles), ROW)]
    nf = "".join(_enc(v, 3) for v in sk["nf"])
    g = "".join(_enc(b, 3) + _enc(x + OFF, 3) + _enc(y + OFF, 3) for b, x, y in sk["g"])
    out = ["}, sk = { off = %d," % OFF, "  tiles = {"] + [f"    {r}," for r in rows] + ["  },"]
    out += [f'  nf = "{nf}",', f'  g = "{g}",', "} }"]
    return "\n".join(out)


def geometry(root: Path, cont: int) -> tuple[int, float]:
    """The grid's cells a tile side and a cell's yards (Data/WorldGrid<cont>.lua), as the game reads them."""
    text = (root / "AzerothGPS" / "Data" / f"WorldGrid{cont}.lua").read_text(encoding="utf-8")
    per = int(re.search(r"\bper = (\d+)", text).group(1))
    cell = float(re.search(r"\bcell = ([\d.]+)", text).group(1))
    return per, cell


TILE = re.compile(r'^  \[(\d+)\] = "([^"]*)",$', re.M)
HEAD = re.compile(r"drop = (\d+), unit = (\d+)")


def with_sketch(text: str, per: int, cell: float) -> str:
    """An Hpa<cont>.lua's text with its sketch's graph (made again from its tiles' strings)."""
    tiles = {int(k): s for k, s in TILE.findall(text)}
    m = HEAD.search(text)
    drop, unit = int(m.group(1)), int(m.group(2))
    cut = text.find("\n}, sk = {")
    if cut < 0:
        cut = text.rstrip().rfind("\n} }")
    body = text[:cut].rstrip("\n")
    return body + "\n" + lua_text(graph(tiles, per, cell, drop, unit)) + "\n"


def write(root: Path, conts=None, log=print) -> int:
    """Each Hpa<cont>.lua's sketch made again from its tiles; returns the files changed."""
    from .worldhpa import FOLDER
    changed = 0
    for f in sorted((root / FOLDER).glob("Hpa*.lua")):
        cont = int(f.stem[3:])
        if conts and cont not in conts:
            continue
        old = f.read_text(encoding="utf-8")
        new = with_sketch(old, *geometry(root, cont))
        if new != old:
            f.write_text(new, encoding="utf-8", newline="\n")
            changed += 1
        log(f"  cont {cont}: sketch {'written' if new != old else 'up to date'} ({len(new) / 1e6:.2f} MB)")
    return changed
