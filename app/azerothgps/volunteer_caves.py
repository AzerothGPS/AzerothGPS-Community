"""Caves' ways in found by the data volunteers (1.4.16; Kooki3z 2026-12-17, after Riverglades' Twilight camp over a cave
drew the cave's floor plan under him: "we need to track for new cave entrances").

The addon (VolunteersPlaces.lua's V.CaveWaySample, opted-in volunteers only) notes where a player went indoors or out
(the game's IsIndoors: at that moment they're at an opening) on the open maps, never in an instance, a capital or a
building, and only where no way in is known within KNOWN_YD: the "e" records (`caveways`; kind "in" or "out", the spot,
the map, the way they went, `at` "cave" over a known cave's cells with `ck` its key's number, else "open").

`agps volunteers review` (volunteer_review.py) groups them here: sightings within AGREE_YD of each other are one opening
(VD._group, per level), its spot their mean. The ship rule is the other finds' (Kooki3z's own sightings, or HOLD_BELOW+
independent outside reporters; one outside reporter's waits for his look):

- **ship_cave**: one more way into a cave Data/Caves.lua has (the most of its sightings' `ck`), on the two continents,
  no shipped way in within KNOWN_YD (Data/Caves.lua's, and the volunteers' shipped ones); into
  overrides/volunteer_homes.json's "caves" and Data/VolunteerPlaces.lua (volunteer_homes.py), which the addon adds at
  load to that cave's ways in (its map's icons, the route's "Enter the cave", the minimap's cave);
- **held**: one outside reporter; sightings that disagree (SPREAD_YD); a spot off its map; and every opening where no
  cave is known (a cave the data lacks, as Riverglades' under the camp, or a building our data doesn't have): listed
  for a look, `--approve KEY` ships it as a way in of its own (ns.CaveWaysFound);
- **listed**: a known way in already there, or off the two continents (Data/Caves.lua's).
"""

from __future__ import annotations

import math
import re
from collections import Counter
from pathlib import Path

from . import volunteer_dashboard as VD
from . import volunteer_homes as VH

AGREE_YD = 6.0  # (sightings this near each other: one opening, "within a few yards")
KNOWN_YD = 25.0  # (a shipped way in this near: known; the addon's V.CAVE_KNOWN_YD)
SPREAD_YD = 12.0  # (an opening's sightings farther apart than this: held, they disagree)
SAME_YD = VH.CAVE_SAME_YD
CAVE_LEVELS = (0, 1)  # (Data/Caves.lua's continents)
OPEN_WHY = "no known cave here (one our data lacks, or a building): look"

_SECTION = re.compile(r"^ns\.Caves\[(\d+)\] = \{")
_ROW = re.compile(r'^\s*\{ "((?:[^"\\]|\\.)*)", "(\w+)", (-?[\d.]+), (-?[\d.]+), \{ ([^}]*) \}')


def shipped_caves(data: Path) -> dict[int, list[dict]]:
    """Data/Caves.lua's caves: {continent: [{name, key, x, y, ways: [(x, y), ...]}]}."""
    p = Path(data) / "Caves.lua"
    out: dict[int, list[dict]] = {}
    if not p.exists():
        return out
    cont = None
    with p.open(encoding="utf-8") as f:
        for line in f:
            m = _SECTION.match(line)
            if m:
                cont = int(m[1])
                out.setdefault(cont, [])
                continue
            m = _ROW.match(line) if cont is not None else None
            if m:
                nums = [float(v) for v in m[5].split(",") if v.strip()]
                out[cont].append({"name": m[1], "key": m[2], "x": float(m[3]), "y": float(m[4]),
                                  "ways": list(zip(nums[0::2], nums[1::2]))})
    return out


def known_ways(caves: dict[int, list[dict]], hdoc: dict | None) -> dict[int, list[tuple]]:
    """Every shipped way in per continent: Data/Caves.lua's and the volunteers' (overrides/volunteer_homes.json)."""
    out: dict[int, list[tuple]] = {c: [w for row in rows for w in row["ways"]] for c, rows in caves.items()}
    for c in (hdoc or {}).get("caves", []):
        out.setdefault(int(c[0]), []).append((c[1], c[2]))
    return out


def cave_finds(items: list[dict], shipped, need: int) -> list[tuple[dict, list[dict]]]:
    """The openings (VD._items' "e" items, `caves=True`): each (its row, its items), as VD.find_groups' rows."""
    out = []
    for g in VD._group([it for it in items if it["t"] == "e" and it["x"] is not None], AGREE_YD):
        p = VD._place(g)
        cont = g[0]["cont"]
        mapid = Counter(i["r"].get("map") for i in g).most_common(1)[0][0]
        level = VH.level_of(cont, mapid)
        sub = Counter(i["r"]["sub"] for i in g if i["r"].get("sub")).most_common(1)
        sub = sub[0][0] if sub else None
        zone = shipped.zone(cont, p["x"], p["y"]) or shipped.map_names.get(mapid) or \
            VD.CONTINENTS.get(cont, f"map {cont}")
        out.append(({"first_seen": VD._date(p["first"]) or p["received"], "received": p["received"], "kind": "cave",
                     "subkind": "cave way in", "name": sub or zone, "level": level, "zone": zone, "subzone": sub,
                     "continent": VD.CONTINENTS.get(cont, f"map {cont}"), "x": p["x"], "y": p["y"],
                     "height": p["z"], "reporters": p["reporters"], "sightings": p["sightings"],
                     "status": "accepted" if p["reporters"] >= need else "pending",
                     "found_by": "You" if p["me"] else "Players"}, g))
    return out


def _spread(pts: list[tuple]) -> float:
    return max((math.hypot(a[0] - b[0], a[1] - b[1]) for a in pts for b in pts), default=0.0)


def decide(row: dict, g: list[dict], trust, maps, shipped, approved: bool, place_problem) -> dict:
    """An opening: ship_cave (one more way into a known cave, or one of its own when approved), held, listed or
    pending. `shipped.caves` (shipped_caves) and `shipped.cave_ways` (known_ways)."""
    cont = g[0]["cont"]
    mapid = Counter(i["r"].get("map") for i in g).most_common(1)[0][0]
    lv = row["level"]
    caves = getattr(shipped, "caves", {}) or {}
    cks = Counter(i["r"]["ck"] for i in g if i["r"].get("at") == "cave" and i["r"].get("ck") is not None)
    rows = {c["key"]: c for c in caves.get(lv, [])}
    key = next((f"cave{ck}" for ck, _ in cks.most_common() if f"cave{ck}" in rows), "")
    d = {"cont": lv, "map": mapid, "why": [], "payload": None, "ident": ["cave", key or "open"]}
    if row["status"] != "accepted":
        return dict(d, cat="pending")
    if lv not in CAVE_LEVELS:
        return dict(d, cat="listed", why=["off the two continents (Data/Caves.lua's)"])
    x, y = row["x"], row["y"]
    if any(math.hypot(wx - x, wy - y) <= KNOWN_YD for wx, wy in (getattr(shipped, "cave_ways", {}) or {}).get(lv, [])):
        return dict(d, cat="listed", why=["a cave's known way in"])
    name = (rows[key]["name"] if key else "") or row.get("subzone") or row.get("zone") or ""
    pts = [(i["x"], i["y"]) for i in g]
    why = [w for w in (trust, None if key else OPEN_WHY,
                       "its sightings disagree" if _spread(pts) > SPREAD_YD else None,
                       place_problem(cont, mapid, x, y, 10, maps, shipped)) if w]
    d["payload"] = {"kind": "cave", "cont": lv, "x": x, "y": y, "cave": key, "name": name}
    if why and not approved:
        return dict(d, cat="held", why=why)
    return dict(d, cat="ship_cave", why=why)
