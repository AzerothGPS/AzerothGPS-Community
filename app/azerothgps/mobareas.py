"""Enemy areas for the walking searches (1.4.17, Kooki3z 2026-12-18: "should calculate aggro range and proximity of
areas and ship those for routing. Maybe a concentration of enemies have a higher weight?" and "a single enemy spot
probably shouldn't have any weight at all").

Worked out here, when the data is built, so the game does no grouping at run time (Router.CampIndex only reads the
string). From every ordinary (not elite: ranks 1 to 3 are the elite areas', Data/Elites.lua) enemy spawn: the dump's
spawns of each Data/Mobs.lua line, each with the levels of its Mobs.lua camp (a camp's own levels: WoW Forever's, the
volunteers' sightings, 1.4.8), and the camps Mobs.lua has where the dump has no spawn of that name within mobs.CAMP_YD
(the data volunteers' shipped plain enemies, volunteer_homes.write_mobs), one spawn each. With no dump here, each
Mobs.lua camp is one spawn.

- Spots: spawns of one side and one level range within MERGE_YD of each other are one spot (their middle) counting
  them all: what the game tests, a circle each.
- Each spawn's aggro circle at the reach it has for a player of its own level, AREA_REACH_YD (the game's 20 yd and
  Router.CAMP_WANDER_YD's 5). Per side (the Alliance's enemies: sides A and B; the Horde's: H and B):
  - a spot's density is how many spawns' circles overlap its own (centers within OVERLAP_YD), its own in;
  - spots whose circles overlap or come within NEAR_GAP_YD of each other, chained, are one area. A spot alone in its
    area, one spawn, is a lone enemy: density 0 (Router: weightless unless far above the player).
- The levels stay each spot's own, so the client still works out each spot's reach for the player's level
  (Router.CampReach); only the grouping and the density are fixed here, at the nominal reach (a player of the mob's
  level). A reach band per level would be bigger and still a guess between bands.

Data/MobAreas.lua: one string, `ns.MobAreasPacked`, an area a line, `level|spawns|groups`: the level (continent, or
Undercity's 10001; mobs.build's), the area's spawns (both sides'), groups split by ";", each `lo,hi,s:` and its spots
`x y v` (whole yards, each after the first the change from the one before, sorted; v the density, at most
DENSITY_MAX): s 1 the Alliance's enemy, 2 the Horde's, 3 both's with one density, 4 both's with two, `x y vA vH`.
Read the first time a search asks (Router.CampIndex), never at login. `agps mobs --write` writes it; the volunteers' review again where the dump is.
"""
from __future__ import annotations

import math
from collections import defaultdict
from pathlib import Path

from .mobs import CAMP_YD, ELITE_RANKS, read_camps

FILE_NAME = "MobAreas.lua"
AREA_REACH_YD = 25.0  # (Router.CAMP_AGGRO_YD 20 + CAMP_WANDER_YD 5: a mob's reach for a player of its level)
OVERLAP_YD = 2 * AREA_REACH_YD  # (two spawns' circles overlap: no way between them out of both)
NEAR_GAP_YD = 20.0  # (circles whose edges are this near: one area. A mob up to 4 levels over the player, still "about
# their level", reaches 4 yd further, and so does its neighbour: 12 yd left between them is no safe way through. At 10,
# route-quality's Wildbend River to the Cleft went 111 yd round, past a Darkshore Thresher 63 yd from a pair, for free)
MERGE_YD = 10.0  # (spawns this near: one spot at their middle; the circle's edge moves about this at most)
DENSITY_MAX = 9  # (densities over this shipped as this: Router weighs at most CAMP_DENSE_MAX's anyway)
SIDES = {"A": 1, "H": 2, "B": 3}


def mobs_lines(text: str) -> list:
    """Data/Mobs.lua's lines as (name, side, rank, camps [(level, x, y, z, lo, hi)])."""
    body = text.replace("\r\n", "\n").split("ns.MobsPacked = [==[", 1)[1].split("]==]", 1)[0] \
        if "ns.MobsPacked = [==[" in text else text
    out = []
    for ln in body.split("\n"):
        f = ln.split("|")
        if len(f) < 7 or not f[6]:
            continue
        out.append((f[1], f[4], int(f[5]), read_camps(f[6], int(f[2]), int(f[3]))))
    return out


def spawns_of(mobs_text: str, raw: dict | None = None, yd: float = CAMP_YD) -> list:
    """Every ordinary enemy spawn [(level, x, y, lo, hi, side)]: the dump's (`raw`, mobs.build's mobs, by name) on
    their Mobs.lua camp's levels, and the Mobs.lua camps with none of the dump's within `yd`; with no `raw`, the
    camps."""
    out = []
    for name, side, rank, camps in mobs_lines(mobs_text):
        if rank in ELITE_RANKS or side not in SIDES:
            continue
        spawns = raw[name]["spawns"] if raw and name in raw else []
        by_level: dict = defaultdict(list)
        for c in camps:
            by_level[c[0]].append(c)
        used = set()
        for s in spawns:
            lv, x, y = s[0], s[1], s[2]
            near = [c for c in by_level.get(lv, ()) if math.hypot(c[1] - x, c[2] - y) <= yd]
            if not near:
                continue  # (a spawn Mobs.lua has no camp for: not shipped)
            c = min(near, key=lambda c: math.hypot(c[1] - x, c[2] - y))
            used.add(id(c))
            out.append((lv, x, y, c[4], c[5], side))
        for c in camps:
            if id(c) not in used and not any(s[0] == c[0] and math.hypot(s[1] - c[1], s[2] - c[2]) <= yd
                                             for s in spawns):
                out.append((c[0], float(c[1]), float(c[2]), c[4], c[5], side))
    return out


def _grid(pts, cell):
    g: dict = defaultdict(list)
    for i, p in enumerate(pts):
        g[(math.floor(p[1] / cell), math.floor(p[2] / cell))].append(i)
    return g


def _near(g, cell, p, yd):
    kx, ky = math.floor(p[1] / cell), math.floor(p[2] / cell)
    for dx in (-1, 0, 1):
        for dy in (-1, 0, 1):
            yield from g.get((kx + dx, ky + dy), ())


def spots_of(spawns: list) -> list:
    """`spawns` merged: [(level, x, y, lo, hi, side, n)], those of one level, side and levels within MERGE_YD of a spot
    kept (in their order) that one, at their middle."""
    keep: dict = defaultdict(list)  # [(level, lo, hi, side)] = [[sx, sy, n, x0, y0]]
    cells: dict = defaultdict(lambda: defaultdict(list))
    for lv, x, y, lo, hi, side in sorted(spawns):
        k = (lv, lo, hi, side)
        grid = cells[k]
        kx, ky = math.floor(x / MERGE_YD), math.floor(y / MERGE_YD)
        hit = None
        for dx in (-1, 0, 1):
            for dy in (-1, 0, 1):
                for s in grid.get((kx + dx, ky + dy), ()):
                    if math.hypot(s[3] - x, s[4] - y) <= MERGE_YD:
                        hit = s
                        break
                if hit:
                    break
            if hit:
                break
        if hit:
            hit[0], hit[1], hit[2] = hit[0] + x, hit[1] + y, hit[2] + 1
        else:
            s = [x, y, 1, x, y]
            keep[k].append(s)
            grid[(kx, ky)].append(s)
    out = []
    for (lv, lo, hi, side), ss in keep.items():
        out += [(lv, s[0] / s[2], s[1] / s[2], lo, hi, side, s[2]) for s in ss]
    return sorted(out)


def _view(spots: list, f: str) -> dict:
    """{spot index: density} for the enemies of side `f` ("A" or "H"): 0 for a lone one."""
    idx = [i for i, s in enumerate(spots) if s[5] in (f, "B")]
    pts = [spots[i] for i in idx]
    link = OVERLAP_YD + NEAR_GAP_YD
    g = _grid(pts, link)
    parent = list(range(len(pts)))

    def find(i):
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i

    dens = [0] * len(pts)
    for i, p in enumerate(pts):
        for j in _near(g, link, p, link):
            q = pts[j]
            if q[0] != p[0]:
                continue
            d = math.hypot(p[1] - q[1], p[2] - q[2])
            if d <= OVERLAP_YD:
                dens[i] += q[6]
            if j > i and d <= link:
                a, b = find(i), find(j)
                if a != b:
                    parent[a] = b
    size: dict = defaultdict(int)
    for i, p in enumerate(pts):
        size[find(i)] += p[6]
    return {idx[i]: (0 if size[find(i)] == 1 else min(dens[i], DENSITY_MAX)) for i in range(len(pts))}


def areas_of(spots: list) -> list:
    """The areas (both sides' spots chained as _view's, whatever their side): [(level, spawns, [spot index])]."""
    link = OVERLAP_YD + NEAR_GAP_YD
    g = _grid(spots, link)
    parent = list(range(len(spots)))

    def find(i):
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i

    for i, p in enumerate(spots):
        for j in _near(g, link, p, link):
            q = spots[j]
            if j > i and q[0] == p[0] and math.hypot(p[1] - q[1], p[2] - q[2]) <= link:
                a, b = find(i), find(j)
                if a != b:
                    parent[a] = b
    members: dict = defaultdict(list)
    for i in range(len(spots)):
        members[find(i)].append(i)
    out = [(spots[m[0]][0], sum(spots[i][6] for i in m), sorted(m)) for m in members.values()]
    return sorted(out, key=lambda a: (a[0], spots[a[2][0]][1], spots[a[2][0]][2]))


def packed(spawns: list) -> str:
    """The `ns.MobAreasPacked` string for `spawns` (spawns_of()'s)."""
    spots = spots_of(spawns)
    va, vh = _view(spots, "A"), _view(spots, "H")
    lines = []
    for lv, n, members in areas_of(spots):
        groups: dict = defaultdict(list)
        for i in members:
            s = spots[i]
            x, y = round(s[1]), round(s[2])
            if s[5] == "A":
                side, vs = 1, [va[i]]
            elif s[5] == "H":
                side, vs = 2, [vh[i]]
            elif va[i] == vh[i]:
                side, vs = 3, [va[i]]
            else:
                side, vs = 4, [va[i], vh[i]]
            groups[(s[3], s[4], side)].append((x, y, vs))
        parts = []
        for (lo, hi, side), ss in sorted(groups.items()):
            ss.sort()
            nums = []
            px = py = None
            for x, y, vs in ss:
                nums += ([x, y] if px is None else [x - px, y - py]) + vs
                px, py = x, y
            parts.append(f"{lo},{hi},{side}:" + " ".join(map(str, nums)))
        lines.append(f"{lv}|{n}|" + ";".join(parts))
    return "\n".join(lines)


def read_packed(text: str) -> list:
    """packed()'s back: [(level, x, y, lo, hi, side 1..3, density)] (a both-sides' spot with two densities as two)."""
    body = text.split("ns.MobAreasPacked = [==[", 1)[1].split("]==]", 1)[0] if "[==[" in text else text
    out = []
    for ln in body.strip().split("\n"):
        if not ln:
            continue
        lv, _, groups = ln.split("|", 2)
        for g in groups.split(";"):
            head, nums = g.split(":", 1)
            lo, hi, side = (int(v) for v in head.split(","))
            t = [int(v) for v in nums.split()]
            step = 4 if side == 4 else 3
            x = y = None
            for i in range(0, len(t), step):
                x, y = (t[i], t[i + 1]) if x is None else (x + t[i], y + t[i + 1])
                if side == 4:
                    out += [(int(lv), x, y, lo, hi, 1, t[i + 2]), (int(lv), x, y, lo, hi, 2, t[i + 3])]
                else:
                    out.append((int(lv), x, y, lo, hi, side, t[i + 2]))
    return out


def lua_text(spawns: list) -> str:
    body = packed(spawns)
    assert "]==]" not in body
    head = ["-- GENERATED by `agps mobs --write` (mobareas.py) from Data/Mobs.lua's ordinary enemies and the CMaNGOS",
            "-- dump's spawns. Do not edit by hand. The enemy areas the walking searches weigh (1.4.17): one line an area,",
            "-- level|spawns|groups, each group \"lo,hi,side:\" and its spots \"x y density\" (whole yards, each after the",
            "-- first the change from the one before; side 1 the Alliance's enemy, 2 the Horde's, 3 both's, 4 both's with",
            "-- two densities \"x y a h\"). Density: the spawns whose aggro circles overlap the spot's (at most 9); 0: a lone",
            "-- enemy.",
            "-- Read at the first search (Router.CampIndex), never at login.",
            "local _, ns = ...",
            "ns.MobAreasPacked = [==["]
    return "\n".join(head + [body, "]==]"]) + "\n"


def stats(spawns: list) -> dict:
    """Counts for the report: spawns, spots, areas, lone spots (each side's view)."""
    spots = spots_of(spawns)
    va, vh = _view(spots, "A"), _view(spots, "H")
    lone = sum(1 for i in range(len(spots)) if va.get(i, 1) == 0 and vh.get(i, 1) == 0)
    return {"spawns": len(spawns), "spots": len(spots), "areas": len(areas_of(spots)), "lone spots": lone,
            "lone spawns": sum(1 for i, s in enumerate(spots) if s[6] == 1 and va.get(i, 1) == 0
                               and vh.get(i, 1) == 0)}


def refresh(addon: Path, data: Path | None = None, raw: dict | None = None) -> bool | None:
    """Data/MobAreas.lua again from Data/Mobs.lua and the dump (`raw`, mobs.build's; read from `data` when not given);
    None: no dump here (`agps mobs --write` on a PC with one), else whether the file changed."""
    from .hostile import DUMP
    from .mobs import build
    from .paths import data_dir

    if raw is None:
        data = Path(data) if data else data_dir()
        if not (data / DUMP).exists():
            return None
        raw, _ = build(data)
    mobs = Path(addon) / "Data" / "Mobs.lua"
    p = Path(addon) / "Data" / FILE_NAME
    new = lua_text(spawns_of(mobs.read_text(encoding="utf-8"), raw))
    old = p.read_text(encoding="utf-8").replace("\r\n", "\n") if p.exists() else ""
    if new == old:
        return False
    p.write_text(new, encoding="utf-8", newline="\n")
    return True
