"""Every enemy mob, for the search (1.4.0, Kooki3z 2026-11-22: "add all enemy mobs to the search function, only showing
the closest one in the list. If the mob level is orange or red to the player, show their level range like (11-12) or
(11) to the left of the enemies' name").

From the CMaNGOS dump (hostile.py's DUMP), its continents (maps 0 and 1; dungeons left out), and Zephras Isle's
(ISLE_FILE: a WoW Forever world database's spawns on map 2991 hostile to a side, numbers and names only, ISLE_SQL):
each creature hostile to the Alliance or the Horde by the client's FactionTemplate (npcs.py's `hostile`), and friendly
to neither (the other faction's guards and townsfolk are not mobs). Left out: critters, the unselectable and invisible
ones, the ones a seasonal event spawns, placeholders by name. Creatures of one name are one mob (the dump has a few ids
for some; the search lists a name once): the lowest id, the levels of all, the enemy of both sides when either.

Each mob's spawns are thinned to camps: a spawn within CAMP_YD of one kept on its level is that one (the search takes
the nearest spawn, and a camp's mobs walk about anyway). Kept as `level x y z`, whole yards, delta-coded within a level
(spawns_text()). Each camp keeps its own levels (1.4.8, Kooki3z 2026-12-05: Murloc Warrior's Riverglades camp, WoW
Forever's own at 40-41, made the dump's 15-16 camps read 15-41; "split by camp"): the line's levels are all its camps',
and a group of camps whose levels differ from them is written `lo,hi:level x y z ...`. One string, `ns.MobsPacked`, read at the first search (Layers' `L.ShippedMobs`: each line's head only; a
mob's spawns are read when it is found, `L.MobSpawns`), never at login. Search only: nothing routed or drawn but the
stop a player picks.

Each mob also has its rank (creature_template's Rank: 0 normal, 1 elite, 2 rare elite, 3 boss, 4 rare; of the
creatures of its name, an elite's over a plain rare's). Elite areas (Data/Elites.lua, item 91, Kooki3z 2026-11-26:
"avoid elite enemy areas", the Razorfen Downs quilboar a route from the Barrens' south cut through): the outdoor spawns
of the elites (ranks 1 to 3) on the continents and Zephras Isle (dungeons aren't in the data; Undercity's left out), each
a circle of ELITE_YD plus how far it wanders (at most ELITE_WANDER_YD), circles in one ELITE_CELL_YD cell merged, and
circles whose edges are within AREA_GAP_YD of each other one area, of one enemy side ("A", "H", "B"). An area needs
ELITE_MIN spawns (a lone rare elite or a quest's one elite is no area). Each area keeps its elites' levels: the router
avoids the areas whose top level is at or above the player's level plus the option's offset (Router.EliteMin), through
the guard zones' code (Router.HostileSide).

Gathered elites (1.4.13, Kooki3z 2026-12-14: "elite enemy areas must also come from the NPCs players gather"): the data
volunteers' enemies that passed the ship rule (overrides/volunteer_homes.json's "mobs", volunteer_homes.py: Kooki3z's
own sightings, or 2+ outside reporters') whose classification was elite, rare elite or world boss and whose level was
seen join the dump's elites (gathered_elites): each camp of theirs on the continents or Zephras Isle one more elite
spawn, unless the dump has an elite of that name within GATHERED_SAME_YD there (the same mob, counted once). They make
areas where the dump has none (WoW Forever's own spawns) and widen the levels and circles of an area they join. A camp
stands for the mobs players saw there, not one spawn: an elite's or a world boss's counts ELITE_MIN (an area by
itself), a rare elite's one (GATHERED_WEIGHT). Its side is the dump's mob of that name's, else both (uploads carry no
faction). One elite, one spot (1.4.14, Kooki3z 2026-12-16: "if sightings are the same elite name then just pick 1
spot to avoid"; Ghostmaw's 15 sightings south of Rog'mar were 15 circles): a gathered elite's sightings of one name on
one level chained within GATHERED_ONE_YD of each other are one patrolling elite, kept as the one sighting nearest their
middle (where it was really seen); farther apart, or on another level, they stay their own. A chain with a sighting
within GATHERED_SAME_YD of the dump's elite of that name is that elite: nothing more where the dump's spawn is in an
area already, else its one spot is the dump's spawn (a lone dump spawn is no area; the sightings make it one). Their
plain enemies are camps already (volunteer_homes.write_mobs: one more camp on the line of their name where the dump has
none within CAMP_YD; gathered_camps counts them).

`agps mobs` reports; `--write` writes Data/Mobs.lua and Data/Elites.lua. Run it again when the dump changes.
"""
from __future__ import annotations

import csv
import gzip
import math
from collections import defaultdict
from pathlib import Path

from .hostile import DUMP, _rows
from .npcs import (ALLIANCE_FT, CRITTER, HORDE_FT, INVISIBLE, NOISE, NOT_SELECTABLE, UNDER_Z, UNDERCITY, _undercity,
                   faction_templates, friendly, hostile)
from .paths import ADDON_DIR

FILE = ADDON_DIR / "Data" / "Mobs.lua"
ELITES_FILE = ADDON_DIR / "Data" / "Elites.lua"
ISLE_FILE = Path(__file__).parent / "data" / "isle_mobs.tsv"
ISLE = 2991
# (the query the isle's snapshot was made with, on that TrinityCore-style world database; the rows kept were the ones
# hostile to a side and friendly to neither by the client's FactionTemplate, their columns renamed as ISLE_FILE's)
ISLE_SQL = ("SELECT c.guid, c.id, c.map, c.position_x, c.position_y, c.position_z, c.MovementType, t.name, t.subname, "
            "t.faction, IF(c.npcflag <> 0, c.npcflag, t.npcflag), t.type, t.unit_flags, t.flags_extra, t.minlevel, "
            "t.maxlevel, t.`rank` FROM creature c JOIN creature_template t ON t.entry = c.id WHERE c.map = 2991")
CAMP_YD = 25.0
ELITE_RANKS = (1, 2, 3)  # (creature_template.Rank: elite, rare elite, boss; 4 is a plain rare)
ELITE_YD = 25.0  # about how far an elite near the player's level notices them
ELITE_WANDER_YD = 15.0  # (its wander counted up to this)
ELITE_CELL_YD = 10.0  # elites' circles in one cell this size: one circle
AREA_GAP_YD = 40.0  # circles whose edges are this near each other: one area
ELITE_MIN = 3  # spawns an area needs
GATHERED_SAME_YD = ELITE_YD + ELITE_WANDER_YD  # (a gathered elite this near the dump's of its name: that one)
GATHERED_ONE_YD = 500.0  # (a gathered elite's sightings of one name this near each other, chained: one elite, one spot)
GATHERED_WEIGHT = {1: ELITE_MIN, 2: 1, 3: ELITE_MIN}  # (a gathered camp's spawns, by rank: see the top)
GATHERED_LEVELS = (0, 1, ISLE)  # (the levels elite areas are on: the continents' outdoors and Zephras Isle)
# Gathered elites held out of the areas (by id: overrides/volunteer_homes.json's key), and why. The Theramore Elites'
# two camps stand on the Barrens-Dustwallow road, 1,500 yd from Theramore: their area slowed Orgrimmar's walk to
# Thousand Needles past the zeppelin-and-boat way, and the ride check then loaded four Eastern Kingdoms map regions
# for the session (+11 MB, test_memory_session). Held till that check lets go of them (1.4.14).
GATHERED_HELD = {"269453": "the Theramore Elites' road camps: the ride check's Eastern Kingdoms regions (1.4.14)"}


def mob_side(f: dict, alliance: dict, horde: dict) -> str | None:
    """Who mob faction template `f` is an enemy of: "A", "H", "B" (both); None: not a mob (hostile to neither, or one
    side's own: friendly to either)."""
    if friendly(f, alliance) or friendly(f, horde):
        return None
    ha, hh = hostile(f, alliance), hostile(f, horde)
    if ha and hh:
        return "B"
    if ha or hh:
        return "A" if ha else "H"
    return None


def _left_out(name: str, ctype: int, unit_flags: int, extra: int, event: bool) -> str | None:
    if event:
        return "seasonal"
    if ctype == CRITTER:
        return "critter"
    if unit_flags & NOT_SELECTABLE or extra & INVISIBLE:
        return "unselectable"
    if NOISE.search(name) or "|" in name:
        return "placeholder"
    return None


def _add(mobs, key, cid, name, lo, hi, sd, spawn, rank=0):
    """One spawn of creature `cid` (levels lo to hi) onto mob `key`: the spawn kept as (level, x, y, z, lo, hi), its own
    creature's levels with it (a name's creatures can differ: each camp shows its own)."""
    spawn = (*spawn[:4], lo, hi)
    m = mobs.get(key)
    if m is None:
        m = mobs[key] = {"id": cid, "name": name, "lo": lo, "hi": hi, "side": sd, "rank": rank, "spawns": []}
    m["id"], m["lo"], m["hi"] = min(m["id"], cid), min(m["lo"], lo), max(m["hi"], hi)
    m["rank"] = max(m.get("rank", 0), rank, key=lambda r: (r in ELITE_RANKS, r))  # (an elite's over a plain rare's)
    if m["side"] != sd:
        m["side"] = "B"  # (an enemy of each side somewhere: listed once, for both)
    m["spawns"].append(spawn)


def build(data_dir: Path, ft: dict[int, dict] | None = None, isle: list[dict] | None = None, undercity=None,
          elites: list | None = None):
    """(mobs {name: {id, name, lo, hi, side, rank, spawns [(level, x, y, z)]}}, report {why left out: count}).
    Spawns as in the data (camps(): thinned); down in Undercity on its level (10001: the Apothecarium's captives), as
    npcs.py's `undercity(x, y, z)`. With `elites` (a list), each elite's outdoor spawn appended to it: (continent, x, y,
    min level, max level, side, wander yards, name), for elite_areas() and gathered_elites()."""
    ft = ft if ft is not None else faction_templates()
    if undercity is None:
        undercity = _undercity()
    alliance, horde = ft[ALLIANCE_FT], ft[HORDE_FT]
    txt = gzip.open(Path(data_dir) / DUMP, "rt", encoding="utf-8", errors="replace").read()
    tpl = {r["Entry"]: r for r in _rows(txt, "creature_template")}
    entries = defaultdict(list)  # (a spawn of one of several creatures: creature id 0)
    for r in _rows(txt, "creature_spawn_entry"):
        entries[r["guid"]].append(r["entry"])
    events = {r["guid"]: int(r["event"]) for r in _rows(txt, "game_event_creature")}
    report: dict[str, int] = defaultdict(int)
    mobs: dict[tuple, dict] = {}
    for s in _rows(txt, "creature"):
        m = int(s["map"])
        if m not in (0, 1):
            continue
        for e in ([s["id"]] if s["id"] != "0" else entries.get(s["guid"], [])):
            t = tpl.get(e)
            f = t and ft.get(int(t["Faction"]))
            if not f:
                report["unknown"] += 1
                continue
            sd = mob_side(f, alliance, horde)
            if sd is None:
                report["not an enemy"] += 1
                continue
            why = _left_out(t["Name"], int(t["CreatureType"]), int(t["UnitFlags"]), int(t["ExtraFlags"]),
                            events.get(s["guid"], 0) > 0)
            if why:
                report[why] += 1
                continue
            x, y, z = (float(s[k]) for k in ("position_x", "position_y", "position_z"))
            level = UNDERCITY if m == 0 and z < UNDER_Z and undercity(x, y, z) else m
            rank = int(t.get("Rank") or 0)
            _add(mobs, t["Name"], int(e), t["Name"], int(t["MinLevel"]), int(t["MaxLevel"]), sd, (level, x, y, z), rank)
            if elites is not None and rank in ELITE_RANKS and level == m:
                elites.append((m, x, y, int(t["MinLevel"]), int(t["MaxLevel"]), sd, float(s.get("spawndist") or 0),
                               t["Name"]))
            report["kept"] += 1
    for r in (isle if isle is not None else isle_rows()):
        f = ft.get(int(r["faction"]))
        sd = f and mob_side(f, alliance, horde)
        if not sd:
            report["not an enemy"] += 1
            continue
        why = _left_out(r["name"], int(r["type"]), int(r["unit_flags"]), int(r["flags_extra"]), False)
        if why:
            report[why] += 1
            continue
        rank = int(r.get("rank") or 0)
        _add(mobs, r["name"], int(r["id"]), r["name"], int(r["minlevel"]), int(r["maxlevel"]), sd,
             (ISLE, float(r["x"]), float(r["y"]), float(r["z"])), rank)
        if elites is not None and rank in ELITE_RANKS:
            elites.append((ISLE, float(r["x"]), float(r["y"]), int(r["minlevel"]), int(r["maxlevel"]), sd, 0.0,
                           r["name"]))
        report["kept"] += 1
    return mobs, dict(report)


def isle_rows(path: Path = ISLE_FILE) -> list[dict]:
    """ISLE_FILE's rows (tab-separated, a header line)."""
    with open(path, encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f, delimiter="\t"))


def camps(spawns: list, yd: float = CAMP_YD) -> list:
    """`spawns` (level, x, y, z[, lo, hi]) thinned: one within `yd` of one kept on its level is left out (in their
    order), its levels added to that camp's (a camp's levels: all of its spawns')."""
    kept: list = []
    for p in spawns:
        k = next((k for k in kept if k[0] == p[0] and math.hypot(k[1] - p[1], k[2] - p[2]) <= yd), None)
        if k is None:
            kept.append(list(p))
        elif len(p) > 4 and len(k) > 4:
            k[4], k[5] = min(k[4], p[4]), max(k[5], p[5])
    return [tuple(k) for k in kept]


def levels_of(spawns: list, lo: int, hi: int) -> tuple[int, int]:
    """A mob's levels: all its camps' (lo, hi when none has its own)."""
    own = [s for s in spawns if len(s) > 4]
    return (min(s[4] for s in own), max(s[5] for s in own)) if own else (lo, hi)


def spawns_text(spawns: list, lo: int | None = None, hi: int | None = None) -> str:
    """Spawns as `level x y z dx dy dz ...` a level, split by ";": whole yards, each after the first the change from the
    one before (sorted by x within a level). Camps (level, x, y, z, lo, hi) whose levels aren't the line's (`lo`, `hi`)
    are a group of their own, `lo,hi:level x y z ...`."""
    groups = []
    by: dict[tuple, list] = defaultdict(list)
    for s in spawns:
        lv, x, y, z = s[:4]
        own = (s[4], s[5]) if len(s) > 4 and lo is not None and (s[4], s[5]) != (lo, hi) else None
        by[(lv, own)].append((round(x), round(y), round(z)))
    for lv, own in sorted(by, key=lambda k: (k[0], k[1] or (-1, -1))):
        pts = sorted(set(by[(lv, own)]))
        nums = [lv, *pts[0]]
        for a, b in zip(pts, pts[1:]):
            nums += [b[0] - a[0], b[1] - a[1], b[2] - a[2]]
        groups.append((f"{own[0]},{own[1]}:" if own else "") + " ".join(map(str, nums)))
    return ";".join(groups)


def read_camps(text: str, lo: int = 0, hi: int = 0) -> list:
    """spawns_text's back: [(level, x, y, z, lo, hi)], each camp's levels its group's, else the line's (`lo`, `hi`)."""
    out = []
    for g in text.split(";"):
        clo, chi = lo, hi
        if ":" in g:
            head, g = g.split(":", 1)
            clo, chi = (int(v) for v in head.split(","))
        n = [int(v) for v in g.split()]
        lv, x, y, z = n[:4]
        out.append((lv, x, y, z, clo, chi))
        for i in range(4, len(n), 3):
            x, y, z = x + n[i], y + n[i + 1], z + n[i + 2]
            out.append((lv, x, y, z, clo, chi))
    return out


def read_spawns(text: str) -> list:
    """spawns_text's back: [(level, x, y, z)] (the tests')."""
    return [c[:4] for c in read_camps(text)]


def lua_text(mobs: dict, yd: float = CAMP_YD) -> str:
    """Data/Mobs.lua: one line a mob in one long string, `id|name|min level|max level|side|rank|spawns`."""
    lines = []
    for m in sorted(mobs.values(), key=lambda m: (m["id"], m["side"])):
        kept = camps(m["spawns"], yd)
        lo, hi = levels_of(kept, m["lo"], m["hi"])
        lines.append("|".join((str(m["id"]), m["name"], str(lo), str(hi), m["side"], str(m.get("rank", 0)),
                               spawns_text(kept, lo, hi))))
    body = "\n".join(lines)
    assert "]==]" not in body
    out = ["-- GENERATED by `agps mobs --write` from the CMaNGOS dump's creatures and Zephras Isle's (isle_mobs.tsv).",
           "-- Do not edit by hand. Every enemy mob, for the search only (1.4.0): one line each,",
           "-- id|name|min level|max level|side|rank|spawns. Side: the enemy of A, H, or B (both). Rank: creature_template's",
           "-- (0 normal, 1 elite, 2 rare elite, 3 boss, 4 rare). Spawns: one camp each,",
           "-- \"level x y z dx dy dz ...\" a level (whole yards, each after the first the change from the one before),",
           "-- split by \";\"; a group \"lo,hi:level x y z ...\" its camps' own levels (1.4.8: each camp shows its own).",
           "-- Read at the first search (Layers.lua's L.ShippedMobs), never at login.",
           "local _, ns = ...",
           "ns.MobsPacked = [==[",
           body,
           "]==]"]
    return "\n".join(out) + "\n"


def _clusters(pts: list) -> list[list]:
    """`pts` (x, y, reach, ...) in groups: circles whose edges are within AREA_GAP_YD of each other, chained."""
    n = len(pts)
    parent = list(range(n))

    def find(i):
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i

    cell = 2 * (ELITE_YD + ELITE_WANDER_YD) + AREA_GAP_YD
    buckets: dict = defaultdict(list)
    for i, p in enumerate(pts):
        buckets[(math.floor(p[0] / cell), math.floor(p[1] / cell))].append(i)
    for i, p in enumerate(pts):
        kx, ky = math.floor(p[0] / cell), math.floor(p[1] / cell)
        for dx in (-1, 0, 1):
            for dy in (-1, 0, 1):
                for j in buckets.get((kx + dx, ky + dy), ()):
                    q = pts[j]
                    if j > i and math.hypot(p[0] - q[0], p[1] - q[1]) <= p[2] + q[2] + AREA_GAP_YD:
                        a, b = find(i), find(j)
                        if a != b:
                            parent[a] = b
    members: dict = defaultdict(list)
    for i in range(n):
        members[find(i)].append(pts[i])
    return list(members.values())


def _circles(ms: list) -> list:
    """Spawns `ms` (x, y, reach, ...) as circles: those in one ELITE_CELL_YD cell one (their middle, the biggest reach
    plus half a cell), sorted."""
    cells: dict = {}
    for x, y, r, *_ in ms:
        c = cells.setdefault((math.floor(x / ELITE_CELL_YD), math.floor(y / ELITE_CELL_YD)), [0.0, 0.0, 0, 0.0])
        c[0], c[1], c[2], c[3] = c[0] + x, c[1] + y, c[2] + 1, max(c[3], r)
    return sorted((round(c[0] / c[2]), round(c[1] / c[2]), round(c[3] + ELITE_CELL_YD / 2)) for c in cells.values())


def elite_areas(elites: list) -> dict:
    """{ continent: [ {lo, hi, side, n (spawns), gathered (of them), circles [(x, y, r)][, extends]} ] }: the elites'
    spawns (build()'s `elites`, and gathered_elites()': (continent, x, y, lo, hi, side, wander[, name[, weight]])) as
    areas: each a circle of ELITE_YD plus its wander (up to ELITE_WANDER_YD); circles in one ELITE_CELL_YD cell merged
    (their middle, the biggest reach plus half a cell); circles whose edges are within AREA_GAP_YD one area, per enemy
    side; ELITE_MIN spawns at least. Sorted by continent, then the area's first circle, for a stable file.

    The dump's spawns make the dump's areas exactly as without gathered ones, first in each continent's list: the Router
    numbers each area's town by its first circle's place in the list (Router.HostileTowns), and a dump area's town (a
    stop's walled keep, Stromgarde's in test_regress_142) must keep its number. Then the gathered spawns, clustered the
    same way among themselves (a gathered one counts its weight): a cluster that reaches a dump area widens that area's
    levels and adds the cells it doesn't cover as an area of its own after every dump area (`extends`: the same levels
    and side; never joining two dump areas into one), and one that reaches none is a new area when it weighs ELITE_MIN."""
    groups: dict = defaultdict(list)
    for e in elites:
        cont, x, y, lo, hi, sd, wander = e[:7]
        w = e[8] if len(e) > 8 else 0  # (0: the dump's, one spawn; a gathered camp's its weight)
        groups[(cont, sd)].append((x, y, ELITE_YD + min(max(wander, 0.0), ELITE_WANDER_YD), lo, hi, w))
    out: dict = defaultdict(list)
    for (cont, sd), pts in sorted(groups.items()):
        dump = [p for p in pts if not p[5]]
        mine = []
        for ms in _clusters(dump):
            if len(ms) < ELITE_MIN:
                continue
            mine.append({"lo": min(m[3] for m in ms), "hi": max(m[4] for m in ms), "side": sd, "n": len(ms),
                         "gathered": 0, "circles": _circles(ms), "pts": ms})
        mine.sort(key=lambda a: (a["circles"][0], a["side"]))
        more = []
        for gs in _clusters([p for p in pts if p[5]]):
            weight = sum(g[5] for g in gs)
            hit = next((a for a in mine if any(math.hypot(g[0] - d[0], g[1] - d[1]) <= g[2] + d[2] + AREA_GAP_YD
                                               for g in gs for d in a["pts"])), None)
            if hit is None:
                if weight >= ELITE_MIN:
                    more.append({"lo": min(g[3] for g in gs), "hi": max(g[4] for g in gs), "side": sd, "n": weight,
                                 "gathered": weight, "circles": _circles(gs)})
                continue
            hit["lo"], hit["hi"] = min(hit["lo"], *(g[3] for g in gs)), max(hit["hi"], *(g[4] for g in gs))
            hit["n"] += weight
            hit["gathered"] += weight
            have = {(math.floor(x / ELITE_CELL_YD), math.floor(y / ELITE_CELL_YD)) for x, y, *_ in hit["pts"]}
            new = [g for g in gs if (math.floor(g[0] / ELITE_CELL_YD), math.floor(g[1] / ELITE_CELL_YD)) not in have]
            if new:
                more.append({"side": sd, "n": weight, "gathered": weight, "circles": _circles(new), "extends": hit})
        for a in more:  # (an extension's levels: its dump area's, widened)
            if "extends" in a:
                a["lo"], a["hi"], a["extends"] = a["extends"]["lo"], a["extends"]["hi"], True
        more.sort(key=lambda a: (a["circles"][0], a["side"]))
        for a in mine:
            del a["pts"]
        if mine or more:
            out[cont] += mine + more
    # (each continent's: the dump's areas sorted, then the gathered ones' sorted; both sides' dump areas before either
    # side's gathered ones)
    for cont, list_ in out.items():
        list_.sort(key=lambda a: ("gathered" in a and a["gathered"] >= a["n"] or bool(a.get("extends")),
                                  a["circles"][0], a["side"]))
    return dict(sorted(out.items()))


def elites_lua(areas: dict) -> str:
    """Data/Elites.lua: ns.EliteAreas[continent] = { { min level, max level, side, { x, y, r, ... } }, ... }."""
    out = ["-- GENERATED by `agps mobs --write` from the CMaNGOS dump's creatures and Zephras Isle's (isle_mobs.tsv).",
           "-- Do not edit by hand. Elite enemy areas (item 91; mobs.py's elite_areas): per continent, each area",
           "-- { min level, max level, side (the enemy of A, H or B: both), { x, y, reach, ... } } in world yards.",
           "-- Routes keep out of the ones at or above the player's level plus the option's offset (Router.EliteMin), as",
           "-- they keep out of the other faction's guards (Router.HostileSide); drawn gold on the map.",
           "-- With the data volunteers' elites (overrides/volunteer_homes.json, 1.4.13) where the dump has none.",
           "local _, ns = ...",
           "ns.EliteAreas = {"]
    for cont, areas in areas.items():
        out.append(f"  [{cont}] = {{")
        for a in areas:
            flat = ",".join(str(v) for c in a["circles"] for v in c)
            out.append(f'    {{ {a["lo"]}, {a["hi"]}, "{a["side"]}", {{ {flat} }} }},')
        out.append("  },")
    out.append("}")
    return "\n".join(out) + "\n"


def gathered_elites(homes: dict, elites: list, mobs: dict | None = None) -> tuple[list, dict]:
    """The data volunteers' shipped elites (`homes`: overrides/volunteer_homes.json's doc, volunteer_homes.load) as
    elite spawns for elite_areas: (level, x, y, lo, hi, side, 0, name, weight) for each camp of a mob of rank 1 to 3
    with its level seen, on GATHERED_LEVELS, that no elite of its name in the dump's `elites` (build()'s) is within
    GATHERED_SAME_YD of on that level, nor one GATHERED_HELD holds out; its side its own ("side", when given), else the dump's mob of its name's
    (`mobs`, build()'s), else "B". And a report {why: camps}."""
    dump: dict = defaultdict(list)
    for e in elites:
        if len(e) > 7 and not (len(e) > 8 and e[8]):
            dump[(e[7].lower(), e[0])].append((e[1], e[2]))
    in_area = _dump_in_areas(elites)
    out: list = []
    report: dict[str, int] = defaultdict(int)
    for key, m in sorted(homes.get("mobs", {}).items(), key=lambda kv: int(kv[0])):
        rank = int(m.get("rank") or 0)
        if rank not in ELITE_RANKS:
            continue
        if str(key) in GATHERED_HELD:
            report["held out (GATHERED_HELD)"] += len(m.get("spawns", []))
            continue
        lo, hi, name = int(m.get("lo") or 0), int(m.get("hi") or 0), m["name"]
        side = m.get("side") or (mobs or {}).get(name, {}).get("side") or "B"
        seen = []
        for lv, x, y, *_ in m.get("spawns", []):
            lv = int(lv)
            if lo <= 0 or hi < lo:
                report["no level seen"] += 1
            elif lv not in GATHERED_LEVELS:
                report["not outdoors on the continents or Zephras Isle"] += 1
            else:
                seen.append((lv, float(x), float(y)))
        for g in same_elite(seen):
            lv = g[0][0]
            at = [(px, py) for px, py in dump.get((name.lower(), lv), ())
                  if any(math.hypot(px - x, py - y) <= GATHERED_SAME_YD for _, x, y in g)]
            if any((lv, px, py) in in_area for px, py in at):
                report["the dump's own"] += len(g)  # (its one spot: the dump's area)
                continue
            if at:  # (the dump's spawn of it, too few for an area by itself: its one spot, made one by the sightings)
                mx, my = sum(p[1] for p in g) / len(g), sum(p[2] for p in g) / len(g)
                x, y = min(at, key=lambda p: math.hypot(p[0] - mx, p[1] - my))
                report["at the dump's spawn"] += 1
            else:
                lv, x, y = one_spot(g)
                report["added"] += 1
            out.append((lv, x, y, lo, hi, side, 0.0, name, GATHERED_WEIGHT[rank]))
            if len(g) > 1:
                report["the same elite's other sightings"] += len(g) - 1
    return out, dict(report)


def _dump_in_areas(elites: list) -> set:
    """{(level, x, y)} of the dump's elite spawns in `elites` that are in an area of the dump's own (elite_areas'
    clusters of ELITE_MIN spawns or more)."""
    groups: dict = defaultdict(list)
    for e in elites:
        if not (len(e) > 8 and e[8]):
            groups[(e[0], e[5])].append((e[1], e[2], ELITE_YD + min(max(e[6], 0.0), ELITE_WANDER_YD)))
    return {(cont, m[0], m[1]) for (cont, _), pts in groups.items() for ms in _clusters(pts) if len(ms) >= ELITE_MIN
            for m in ms}


def same_elite(seen: list, yd: float = GATHERED_ONE_YD) -> list[list]:
    """One gathered elite's sightings `seen` [(level, x, y)] as the elites they are: on one level, chained within `yd`
    of each other (a patrol's sightings strung along its path), in the order of their first sighting."""
    n = len(seen)
    parent = list(range(n))

    def find(i):
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i

    for i in range(n):
        for j in range(i):
            if seen[i][0] == seen[j][0] and math.hypot(seen[i][1] - seen[j][1], seen[i][2] - seen[j][2]) <= yd:
                parent[find(i)] = find(j)
    groups: dict = {}
    for i in range(n):
        groups.setdefault(find(i), []).append(seen[i])
    return list(groups.values())


def one_spot(g: list) -> tuple:
    """The one spot of one elite's sightings `g` [(level, x, y)]: the sighting nearest their middle (a place it was
    seen, never a point between two: in a wall or the river); the first such on a tie."""
    mx, my = sum(p[1] for p in g) / len(g), sum(p[2] for p in g) / len(g)
    return min(g, key=lambda p: math.hypot(p[1] - mx, p[2] - my))


def gathered_counts(areas: dict) -> tuple[int, int]:
    """(areas made by gathered elites alone, the dump's areas gathered ones joined), of elite_areas()' `areas`."""
    new = sum(1 for list_ in areas.values() for a in list_
              if a.get("gathered") and a["gathered"] >= a["n"] and not a.get("extends"))
    joined = sum(1 for list_ in areas.values() for a in list_ if 0 < a.get("gathered", 0) < a["n"]
                 and not a.get("extends"))
    return new, joined


def gathered_camps(homes: dict, mobs: dict, yd: float = CAMP_YD) -> int:
    """How many of the data volunteers' plain enemies' camps (rank 0 or 4, their level seen) the dump has no camp of
    their name within `yd` of on their level: the camps they add to Data/Mobs.lua (volunteer_homes.write_mobs)."""
    n = 0
    for m in homes.get("mobs", {}).values():
        if int(m.get("rank") or 0) in ELITE_RANKS or not m.get("lo"):
            continue
        have = camps(mobs[m["name"]]["spawns"], yd) if m["name"] in mobs else []
        kept: list = []
        for lv, x, y, *_ in m.get("spawns", []):
            if any(h[0] == lv and math.hypot(h[1] - x, h[2] - y) <= yd for h in have + kept):
                continue
            kept.append((lv, x, y))
            n += 1
    return n


def refresh_elites(addon: Path, homes: dict, data: Path | None = None) -> bool | None:
    """Data/Elites.lua again with `homes`' elites (the review's, when it ships one); None: no dump here to build from
    (`agps mobs --write` on a PC with one), else whether the file changed."""
    from .paths import data_dir

    data = Path(data) if data else data_dir()
    if not (data / DUMP).exists():
        return None
    elites: list = []
    mobs, _ = build(data, elites=elites)
    extra, _ = gathered_elites(homes, elites, mobs)
    p = Path(addon) / "Data" / ELITES_FILE.name
    new = elites_lua(elite_areas(elites + extra))
    old = p.read_text(encoding="utf-8").replace("\r\n", "\n") if p.exists() else ""
    if new == old:
        return False
    p.write_text(new, encoding="utf-8", newline="\n")
    return True
