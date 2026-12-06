"""Quests done inside a dungeon or raid (1.4.9; Kooki3z: dungeon quests route to the dungeon's entrance, never to the
objective's own spot, a point inside or the dungeon's map center).

From the CMaNGOS dump (hostile.py's DUMP, offline; game data only, never players' finds): a quest's objective is in an
instance when every spawn of everything it asks for is on that one instance's map:
- the creatures and game objects it asks for (quest_template's ReqCreatureOrGOId: a creature, or a game object when
  negative),
- (their spawns: the spawn tables' own, `*_spawn_entry`'s and the spawn groups'; a thing with no spawn in the dump,
  a script's summon, is left out of the count)
- the creatures and game objects the items it asks for drop from (ReqItemId through creature_loot_template, its
  `LootId`, and gameobject_loot_template, a chest's `data1`; reference_loot_template's references followed), the item
  the quest hands out itself (SrcItemId) left out.
Its turn-in is in an instance when every spawn of whoever takes it (creature_ and gameobject_involvedrelation) is.
Only the instances the addon has (Data/Instances.lua's levels: LEVEL_BASE + MapID) count.

Each row keeps one spot inside (the instance's own world yards: the middle spawn of the first thing asked for), so
the addon picks the way in of that part of a dungeon with several (the Scarlet Monastery's wings, Maraudon's,
Dire Maul's), as a stop picked on its map does (`G.InstanceStopEntrance`).

`agps dungeon-quests --write` writes Data/DungeonQuests.lua (ns.DungeonQuests: objectives; ns.DungeonTurnIns:
turn-ins) and the inventory app/azerothgps/data/dungeon_quests.json.
"""

from __future__ import annotations

import gzip
import json
import re
from collections import defaultdict
from pathlib import Path

from .hostile import DUMP, _rows
from .instances import LEVEL_BASE
from .paths import ADDON_DIR

REF_DEPTH = 3  # reference loot tables followed this deep


def instance_levels(path: Path | None = None) -> dict[int, str]:
    """{MapID: name} of the instances Data/Instances.lua has."""
    path = path or ADDON_DIR / "Data" / "Instances.lua"
    out = {}
    for m in re.finditer(r'^ns\.Instances\[(\d+)\] = \{ name = "((?:[^"\\]|\\.)*)", map = (\d+)',
                         path.read_text(encoding="utf-8"), re.M):
        out[int(m.group(3))] = m.group(2)
    return out


def _spawns(txt: str, table: str, kind: str) -> dict[int, list]:
    """{template id: [(map, x, y)]} of a spawn table (`kind` "creature" or "gameobject"): its own ids, and the
    entries spawned at its rows by `<kind>_spawn_entry` and the spawn groups (spawn_group's Type 0 creatures,
    1 game objects)."""
    multi = defaultdict(set)
    for r in _rows(txt, f"{kind}_spawn_entry"):
        multi[r["guid"]].add(r["entry"])
    gtype = "0" if kind == "creature" else "1"
    groups = {r["Id"] for r in _rows(txt, "spawn_group") if r["Type"] == gtype}
    entries = defaultdict(set)
    for r in _rows(txt, "spawn_group_entry"):
        if r["Id"] in groups:
            entries[r["Id"]].add(r["Entry"])
    for r in _rows(txt, "spawn_group_spawn"):
        if r["Id"] in groups:
            multi[r["Guid"]] |= entries[r["Id"]]
    out = defaultdict(list)
    for r in _rows(txt, table):
        ids = ({r["id"]} if r["id"] != "0" else set()) | multi.get(r["guid"], set())
        for e in ids:
            out[int(e)].append((int(r["map"]), float(r["position_x"]), float(r["position_y"])))
    return out


def _droppers(txt: str):
    """(item -> creature ids, item -> game object ids) that drop it, references followed."""
    refs = defaultdict(set)  # reference entry -> items (and deeper references)
    for r in _rows(txt, "reference_loot_template"):
        refs[int(r["entry"])].add((int(r["item"]), int(r["mincountOrRef"])))

    def items_of(rows):
        out = defaultdict(set)  # loot entry -> items
        for r in rows:
            out[int(r["entry"])].add((int(r["item"]), int(r["mincountOrRef"])))
        return out

    def expand(pairs, depth=0):
        found = set()
        for item, mc in pairs:
            if mc < 0:
                if depth < REF_DEPTH:
                    found |= expand(refs.get(-mc, ()), depth + 1)
            else:
                found.add(item)
        return found

    cloot = items_of(_rows(txt, "creature_loot_template"))
    gloot = items_of(_rows(txt, "gameobject_loot_template"))
    by_item_c, by_item_g = defaultdict(set), defaultdict(set)
    for r in _rows(txt, "creature_template"):
        lid = int(r.get("LootId") or 0)
        if lid and lid in cloot:
            for item in expand(cloot[lid]):
                by_item_c[item].add(int(r["Entry"]))
    for r in _rows(txt, "gameobject_template"):
        if r["type"] == "3" and int(r["data1"] or 0) in gloot:  # (a chest: its loot by data1)
            for item in expand(gloot[int(r["data1"])]):
                by_item_g[item].add(int(r["entry"]))
    return by_item_c, by_item_g


def _one_instance(spots: list, maps: dict) -> int | None:
    """The instance map every spot is on, or None (none, the open world, or several)."""
    ms = {m for m, _, _ in spots}
    if len(ms) == 1:
        m = next(iter(ms))
        if m in maps:
            return m
    return None


def _middle(spots: list) -> tuple[float, float]:
    """The spawn nearest the middle of `spots` (one that's really there)."""
    mx = sum(x for _, x, _ in spots) / len(spots)
    my = sum(y for _, _, y in spots) / len(spots)
    _, x, y = min(spots, key=lambda s: (s[1] - mx) ** 2 + (s[2] - my) ** 2)
    return round(x, 1), round(y, 1)


def build(data_dir: Path, maps: dict[int, str] | None = None) -> dict:
    """{"objectives": {quest: [level, x, y]}, "turnins": {quest: [level, x, y]}, "titles": {quest: title}}."""
    maps = maps if maps is not None else instance_levels()
    txt = gzip.open(Path(data_dir) / DUMP, "rt", encoding="utf-8", errors="replace").read()
    cspawn = _spawns(txt, "creature", "creature")
    gspawn = _spawns(txt, "gameobject", "gameobject")
    by_item_c, by_item_g = _droppers(txt)
    enders = defaultdict(list)
    for r in _rows(txt, "creature_involvedrelation"):
        enders[int(r["quest"])] += cspawn.get(int(r["id"]), [])
    for r in _rows(txt, "gameobject_involvedrelation"):
        enders[int(r["quest"])] += gspawn.get(int(r["id"]), [])
    objectives, turnins, titles = {}, {}, {}
    for q in _rows(txt, "quest_template"):
        qid = int(q["entry"])
        groups = []  # (each thing asked for: its spawns)
        for i in range(1, 5):
            c = int(q[f"ReqCreatureOrGOId{i}"] or 0)
            if c > 0:
                groups.append(cspawn.get(c, []))
            elif c < 0:
                groups.append(gspawn.get(-c, []))
            item = int(q[f"ReqItemId{i}"] or 0)
            if item and item != int(q["SrcItemId"] or 0):
                s = []
                for e in by_item_c.get(item, ()):
                    s += cspawn.get(e, [])
                for e in by_item_g.get(item, ()):
                    s += gspawn.get(e, [])
                groups.append(s)
        spots = [s for g in groups for s in g]  # (a thing with no spawn in the dump, a script's: left out)
        m = _one_instance(spots, maps) if spots else None
        if m is not None:
            first = next(g for g in groups if g)
            objectives[qid] = [LEVEL_BASE + m, *_middle(first)]
            titles[qid] = q["Title"]
        m = _one_instance(enders.get(qid, []), maps)
        if m is not None:
            turnins[qid] = [LEVEL_BASE + m, *_middle(enders[qid])]
            titles[qid] = q["Title"]
    return {"objectives": objectives, "turnins": turnins, "titles": titles}


def lua_text(doc: dict, maps: dict[int, str]) -> str:
    out = ["-- GENERATED by `agps dungeon-quests --write` (app/azerothgps/dungeonquests.py) from the CMaNGOS dump.",
           "-- Do not edit by hand.",
           "local _, ns = ...",
           "",
           "-- Quests done inside a dungeon or raid: [quest id] = { level (Data/Instances.lua's), x, y } (a spot inside, in the",
           "-- instance's own yards: which way in, for a dungeon with several). ns.DungeonQuests: its objectives there;",
           "-- ns.DungeonTurnIns: turned in there. Numbers only (Layers' Lay.QuestDungeon).",
           ]
    for name, key in (("DungeonQuests", "objectives"), ("DungeonTurnIns", "turnins")):
        rows = doc[key]
        out.append(f"ns.{name} = {{")
        by_level = defaultdict(list)
        for qid in sorted(rows):
            by_level[rows[qid][0]].append(qid)
        for lvl in sorted(by_level):
            out.append(f"  -- {maps.get(lvl - LEVEL_BASE, lvl)}")
            line = "  "
            for qid in by_level[lvl]:
                _, x, y = rows[qid]
                item = f"[{qid}] = {{ {lvl}, {x:.1f}, {y:.1f} }}, "
                if len(line) + len(item) > 118:
                    out.append(line.rstrip())
                    line = "  "
                line += item
            if line.strip():
                out.append(line.rstrip())
        out.append("}")
    return "\n".join(out) + "\n"


def out_path() -> Path:
    return ADDON_DIR / "Data" / "DungeonQuests.lua"


def inventory_path() -> Path:
    return Path(__file__).parent / "data" / "dungeon_quests.json"


def run(data_dir: Path, write: bool = False, log=print) -> dict:
    maps = instance_levels()
    doc = build(data_dir, maps)
    per = defaultdict(lambda: [0, 0])
    for rows, k in ((doc["objectives"], 0), (doc["turnins"], 1)):
        for qid, (lvl, _, _) in rows.items():
            per[maps.get(lvl - LEVEL_BASE, str(lvl))][k] += 1
    for name in sorted(per):
        log(f"{name}: {per[name][0]} objectives, {per[name][1]} turn-ins")
    log(f"{len(doc['objectives'])} quests with objectives inside, {len(doc['turnins'])} turned in inside")
    if write:
        out_path().write_text(lua_text(doc, maps), encoding="utf-8", newline="\n")
        inv = {"source": "CMaNGOS classic dump (data/thirdparty/cmangos-classic-db)",
               "quests": {str(q): {"title": doc["titles"][q],
                                   **({"objectives": doc["objectives"][q]} if q in doc["objectives"] else {}),
                                   **({"turnin": doc["turnins"][q]} if q in doc["turnins"] else {})}
                          for q in sorted(doc["titles"])}}
        inventory_path().write_text(json.dumps(inv, indent=1, ensure_ascii=False) + "\n", encoding="utf-8",
                                    newline="\n")
        log(f"wrote {out_path()} and {inventory_path()}")
    return doc
