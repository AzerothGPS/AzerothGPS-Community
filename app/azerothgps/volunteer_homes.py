"""Shipped homes for the data volunteers' finds that had none (1.4.8; Kooki3z 2026-12-05, the audit's gap 25: "Approved
for all four"). `agps volunteers review` (volunteer_review.py) sorts these finds under the same ship rule as the NPCs'
(Kooki3z's own sightings, or 2+ independent outside reporters; one outside reporter's waits for his look; a name or a
spot that looks wrong is held) and ships them here:

- **WoW Forever's own enemies** (ids from CUSTOM_ID up; Data/Mobs.lua held only the dump's and Zephras Isle's): into
  Data/Mobs.lua (mobs.lua_text's line, `id|name|min|max|side|rank|spawns`), the search's enemies. A mob of the same name
  there takes the spot as one more camp, with its own levels (the line's levels all its camps'; Riverglades' Murloc
  Warriors at 40-41 beside the dump's at 15-16, Kooki3z 2026-12-05: "split by camp"). Side "B" (an enemy of both:
  uploads carry no faction), the levels seen, the rank its own line ("u") gave. The regular game's ids stay listed (the dump's camps; a sighting off them is a mob
  roaming).
  One whose rank is elite, rare elite or world boss is an elite area too (1.4.13: mobs.gathered_elites, Data/Elites.lua;
  the review rebuilds it where the dump is, else `agps mobs --write` does).
- **Portals** (a link record "l" of kind "portal": where the player stood by it, where it put them): one-way
  teleporter rows the planner takes (Nav.lua: a row's `oneway`, from its first end only), in Data/VolunteerPlaces.lua.
  A player's portal never ships (a mage's, a warlock's summoning: PLAYER_PORTALS, gone in a minute), nor one with an
  end off the shipped maps.
- **Dungeons' ways in** (a link of kind "instance": into a dungeon from the world, or out of one to the world: the
  game's exit puts you at its door, instances.py's "entrance"): the dungeon's `entrances` in Data/VolunteerPlaces.lua
  (added at load to Data/Instances.lua's, the map's entrance icons and a dungeon stop's spot), one not within
  ENTRANCE_SAME_YD of one shipped. A dungeon our data doesn't have (1.4.13, Kooki3z 2026-12-14: The Drowned City, a
  new dungeon behind an underwater door in Stranglethorn Vale) ships as one of its own: its `dungeons` row, named as
  the game named it to the volunteer (GetInstanceInfo), becomes a level of its own at load (ns.CityLevels and
  ns.Instances, its map only: the way in, no walk network, no bosses), so the search, the map's icon and a route take
  players to its door. Never a battleground's map (a queue's jump: NOT_DOOR_MAPS) nor the Deeprun Tram's (Transit.lua).
- **Flight masters' nodes** (an NPC line "u" of kind "flight", `ex` its taxi node from the flight map): a node the
  client's data lacks (Data/Pois.lua's flight masters, its TaxiNodes) gets a flight master there, the map's icon and the
  search's "flight master" (Data/VolunteerPlaces.lua into ns.Pois). Its flights come from the client's TaxiPath when
  the game adds them (Data/Flights.lua): a node no flight joins is shown, never flown to.
- **Caves' ways in** (1.4.16, Kooki3z 2026-12-17: "we need to track for new cave entrances"; the "e" records,
  volunteer_caves.py): a spot where players went indoors or out with no way in known near, two of them (or Kooki3z)
  agreeing within a few yards: one more of its cave's ways in (Data/Caves.lua's row, its fifth field, at load), or a way
  in of its own where no cave is known (approved only: ns.CaveWaysFound), in Data/VolunteerPlaces.lua.
- **The other faction's guards** (1.4.16, Kooki3z 2026-12-18: only NPCs that would flag a player of the other faction
  for PvP): their places, circles of enemy ground where Data/Hostile.lua has none, in Data/VolunteerGuards.lua
  (volunteer_guards.py: which guards count, the places, the file).
- **Stations off the two continents** (Zephras Isle's cooking fires, forges, anvils): volunteer_review's own path into
  Data/CraftStations.lua, now on every shipped level (level_of).

What ships is kept in overrides/volunteer_homes.json (no dates, no reporters), read again on every review, so the data
files are rebuilt from it the same way each time. Pins, herbs and ore never ship (volunteer_review.NEVER_KINDS).
"""

from __future__ import annotations

import json
import math
import re
from collections import Counter
from pathlib import Path
from statistics import median

from . import volunteer_dashboard as VD
from . import volunteer_guards as VG
from .paths import REPO

HOMES_FILE = REPO / "overrides" / "volunteer_homes.json"
PLACES_FILE = "VolunteerPlaces.lua"
CUSTOM_ID = VD.CUSTOM_ID
LEVEL_BASE = 20000  # (instances.LEVEL_BASE: a dungeon's level is this plus its map id)
SHIPPED_LEVELS = (0, 1, 2991, 10001)  # (npcspots.LEVELS: where shipped places can be)
ENTRANCE_SAME_YD = 40.0  # (instances.merge_entrances: a way in this near a known one is that one)
CAVE_SAME_YD = 10.0  # (a cave's way in this near one of its known ones is that one: volunteer_caves.SAME_YD)
FLIGHT_SAME_YD = 40.0
PORTAL_MIN_YD = 30.0  # (a portal's two ends nearer than this: a lift's, or the record's ends one spot)
LAND_SPREAD_YD = 40.0  # (where a portal put its reporters: all within this of each other, else held)
PORTAL_SECONDS = 10  # (a portal's step and its loading screen; addon_data's teleporter 5, instances.py's portal 15)
# Portals players open (a mage's to a capital, a warlock's or a meeting stone's summoning): gone in a minute, never a
# place. By name, lower case; WoW Forever's own portals have names of their own ("Skyborne Portal to Stormwind").
PLAYER_PORTALS = frozenset({
    "portal to stormwind", "portal to ironforge", "portal to darnassus", "portal to orgrimmar", "portal to undercity",
    "portal to thunder bluff", "summoning portal", "demon portal", "ritual of summoning", "meeting stone"})
# A continent's or the world's map (Data/Maps.lua: Kalimdor, Eastern Kingdoms, Azeroth): a link's end noted with one
# was noted mid loading screen (2026-12-05's uploads: Sunken Temple's, Blackrock Spire's and Blackrock Depths' ways out
# at their insides' coordinates, map 1415), never a door's spot
WIDE_MAPS = frozenset({946, 947, 1414, 1415})
# Maps a link of kind "instance" never makes a new dungeon of: the battlegrounds' and WoW Forever's other PvP maps
# (the client's Map InstanceType 3: Warsong Gulch and its winter copy, Arathi Basin, Alterac Valley, the Darkspear
# Islands, the Battle for Gilneas), joined by a queue from anywhere, never a door. (1.4.13's addon notes none.)
NOT_DOOR_MAPS = frozenset({30, 489, 529, 2996, 2997, 3005})
# A notable line's classification as Mobs.lua's rank (mobs.py: 0 normal, 1 elite, 2 rare elite, 3 boss, 4 rare)
RANKS = {"elite": 1, "rareelite": 2, "worldboss": 3, "rare": 4}
# The review's categories for these (volunteer_review.CATS' order)
CATS = (("ship_mob", "enemies shipped"), ("ship_portal", "portals shipped"),
        ("ship_entrance", "dungeon ways in shipped"), ("ship_flight", "flight masters shipped"),
        ("ship_enemy_spot", "enemy ground spots shipped"), ("ship_cave", "cave ways in shipped"),
        ("ship_guard", "guards in places shipped"))
SHIP = frozenset(c for c, _ in CATS)
COUNT_KEY = {"ship_mob": "mobs", "ship_portal": "portals", "ship_entrance": "entrances", "ship_flight": "flights",
             "ship_enemy_spot": "enemy_spots", "ship_cave": "caves", "ship_guard": "guards"}
# A regular game NPC hostile to its reporter, where it was seen (item 237, Kooki3z 2026-12-08: Talen at the Zoram
# Strand, 81 yd from the dump's spawn): "enemy_spots" { id: [[cont, x, y], ...] }, read by hostile.py (Data/Hostile.lua:
# enemy ground at the spot, for an NPC the dump makes one side's PvP NPC; `agps gen-addon-data`). A spot within
# ENEMY_SAME_YD of one kept is that one.
ENEMY_SAME_YD = 30.0


# ---- the file -------------------------------------------------------------------------------------------------------

def load(path: Path | None = None) -> dict:
    p = Path(path or HOMES_FILE)
    doc = json.loads(p.read_text(encoding="utf-8")) if p.exists() else {}
    doc.setdefault("mobs", {})
    doc.setdefault("portals", [])
    doc.setdefault("entrances", {})
    doc.setdefault("flights", {})
    doc.setdefault("enemy_spots", {})
    doc.setdefault("dungeons", {})  # (1.4.13: dungeons our data didn't have, { map: { "name": ... } })
    doc.setdefault("caves", [])  # (1.4.16: caves' ways in, [cont, x, y, its cave's key or "", name], volunteer_caves)
    doc.setdefault("guards", [])  # (1.4.16: the other faction's guarded places, volunteer_guards.py)
    return doc


def save(doc: dict, path: Path | None = None) -> None:
    """Sorted, one find a line (small diffs), so the same finds give the same file."""
    p = Path(path or HOMES_FILE)
    p.parent.mkdir(parents=True, exist_ok=True)

    def one(v) -> str:
        return json.dumps(v, ensure_ascii=False)

    mobs = {k: dict(m, spawns=sorted(m["spawns"])) for k, m in sorted(doc["mobs"].items(), key=lambda kv: int(kv[0]))}
    portals = sorted(doc["portals"], key=lambda r: (r["c1"], r["x1"], r["y1"], r["name"]))
    entrances = {k: sorted(v) for k, v in sorted(doc["entrances"].items(), key=lambda kv: int(kv[0]))}
    flights = dict(sorted(doc["flights"].items(), key=lambda kv: int(kv[0])))
    enemy = {k: sorted(v) for k, v in sorted(doc.get("enemy_spots", {}).items(), key=lambda kv: int(kv[0]))}
    dungeons = dict(sorted(doc.get("dungeons", {}).items(), key=lambda kv: int(kv[0])))
    caves = sorted(doc.get("caves", []), key=lambda c: (c[0], c[1], c[2]))
    guards = sorted(doc.get("guards", []), key=lambda p: (p["cont"], p["side"], p["x"], p["y"]))
    parts = [("mobs", mobs), ("portals", portals), ("entrances", entrances), ("flights", flights),
             ("enemy_spots", enemy)] + ([("dungeons", dungeons)] if dungeons else []) \
        + ([("caves", caves)] if caves else []) + ([("guards", guards)] if guards else [])  # (no empty one: old files)
    lines = ["{"]
    for i, (name, body) in enumerate(parts):
        last = i == len(parts) - 1
        if isinstance(body, dict):
            lines.append(f' "{name}": {{')
            lines += [f"  {one(k)}: {one(v)}," for k, v in body.items()]
            close = " }"
        else:
            lines.append(f' "{name}": [')
            lines += [f"  {one(v)}," for v in body]
            close = " ]"
        if body:
            lines[-1] = lines[-1][:-1]
        lines.append(close + ("" if last else ","))
    lines.append("}")
    p.write_text("\n".join(lines) + "\n", encoding="utf-8", newline="\n")


# ---- the shipped data these are judged against ----------------------------------------------------------------------

def flight_nodes(data: Path) -> dict[int, tuple]:
    """Data/Pois.lua's flight masters: {node: (cont, x, y)}."""
    p = Path(data) / "Pois.lua"
    out: dict[int, tuple] = {}
    if not p.exists():
        return out
    cont = None
    for ln in p.read_text(encoding="utf-8", errors="replace").split("\n"):
        m = re.match(r"^  \[(-?\d+)\] = \{", ln)
        if m:
            cont = int(m[1])
        if ln.startswith("ns.AreaSpots"):
            break
        for m in re.finditer(r'\{1,(-?[\d.]+),(-?[\d.]+),"(?:[^"\\]|\\.)*",(\d+)', ln):
            out[int(m[3])] = (cont, float(m[1]), float(m[2]))
    return out


def instance_entrances(data: Path) -> dict[int, list[tuple]]:
    """Data/Instances.lua's dungeons: {map id: [(cont, x, y), ...]} (each one's ways in on the world)."""
    p = Path(data) / "Instances.lua"
    out: dict[int, list[tuple]] = {}
    if not p.exists():
        return out
    text = p.read_text(encoding="utf-8", errors="replace")
    for m in re.finditer(r"^ns\.Instances\[(\d+)\] = \{[^\n]*?\bmap = (\d+)[^\n]*(?:\n  entrances = [^\n]*)?", text,
                         re.M):
        body = m[0]
        at = body.find("entrances = {")
        spots = []
        if at >= 0:
            for e in re.finditer(r"\{ (-?\d+), (-?[\d.]+), (-?[\d.]+)", body[at + len("entrances = {"):]):
                spots.append((int(e[1]), float(e[2]), float(e[3])))
        out[int(m[2])] = spots
    return out


def transit_maps(data: Path) -> frozenset:
    """Data/Transit.lua's maps between places (the Deeprun Tram's): never a dungeon of the volunteers'."""
    p = Path(data) / "Transit.lua"
    if not p.exists():
        return frozenset()
    text = p.read_text(encoding="utf-8", errors="replace")
    return frozenset(int(m[1]) for m in re.finditer(r"^ns\.Instances\[\d+\] = \{[^\n]*?\bmap = (\d+)", text, re.M))


def level_of(cont, mapid) -> int | None:
    """The shipped level a place is on (volunteer_review.level_of: Undercity's map its own), or None."""
    lv = VD.level_key(cont, mapid)
    return lv if lv in SHIPPED_LEVELS else None


# ---- the decisions --------------------------------------------------------------------------------------------------

def decide_mob(d: dict, row: dict, g: list[dict], trust, cont, mapid, prec, maps, shipped, approved: bool,
               name_problem, place_problem) -> dict | None:
    """An enemy NPC find: WoW Forever's own (CUSTOM_ID up) into Data/Mobs.lua (ship_mob, or held); None for the regular
    game's (listed by the review: Data/Mobs.lua is the dump's)."""
    nid = row["id"]
    if nid is None or nid < CUSTOM_ID:
        return None
    level = level_of(cont, mapid)
    if level is None:
        return dict(d, cat="listed", why=["an enemy not on a map the mob data has"])
    x, y, z = row["x"], row["y"], row["height"]
    if x is None or z is None:
        return dict(d, cat="listed", why=["no height yet"])
    new_id = row["why_new"] == "new id"
    levels = sorted({i["r"]["level"] for i in g if isinstance(i["r"].get("level"), int) and i["r"]["level"] > 0})
    rank = max((RANKS.get(i["r"].get("cls") or "", 0) for i in g if i["t"] == "u"),
               key=lambda r: (r in (1, 2, 3), r), default=0)
    name = row["name"] if new_id else (getattr(shipped, "names", {}).get(nid) or row["name"])
    why = [w for w in (trust, name_problem(name, new_id) if new_id else None,
                       place_problem(cont, mapid, x, y, prec, maps, shipped)) if w]
    d = dict(d, payload={"id": nid, "name": name, "lo": levels[0] if levels else 0,
                         "hi": levels[-1] if levels else 0, "rank": rank, "spawn": [level, x, y, z],
                         "new_id": new_id})
    if why and not approved:
        return dict(d, cat="held", why=why)
    return dict(d, cat="ship_mob", why=why)


def decide_enemy_spot(d: dict, row: dict, trust, cont, mapid, prec, maps, shipped, approved: bool,
                      place_problem, fg: str | None = None) -> dict | None:
    """A regular game NPC (under CUSTOM_ID) of one side (its info's faction `fg`, "a" or "h": not a mob, hostile to
    both) found hostile to its reporters, on one of the two continents: its spot for the enemy ground
    (ship_enemy_spot, or held by the ship rule); None for WoW Forever's own (decide_mob's) and for the rest."""
    nid = row["id"]
    if nid is None or nid >= CUSTOM_ID or fg not in ("a", "h"):
        return None
    if cont not in (0, 1) or level_of(cont, mapid) not in (0, 1):
        return dict(d, cat="listed", why=["an enemy off the two continents (no enemy ground there)"])
    x, y = row["x"], row["y"]
    if x is None or y is None:
        return dict(d, cat="listed", why=["no spot"])
    why = [w for w in (trust, place_problem(cont, mapid, x, y, prec, maps, shipped)) if w]
    d = dict(d, payload={"id": nid, "name": row["name"] or "", "cont": cont, "x": round(x, 1), "y": round(y, 1)})
    if why and not approved:
        return dict(d, cat="held", why=why)
    return dict(d, cat="ship_enemy_spot", why=why)


def _mean(vals: list[float]) -> float | None:
    return round(sum(vals) / len(vals), 1) if vals else None


def _spread(pts: list[tuple]) -> float:
    return max((math.hypot(a[0] - b[0], a[1] - b[1]) for a in pts for b in pts), default=0.0)


def decide_link(d: dict, row: dict, g: list[dict], trust, maps, shipped, approved: bool, name_problem,
                place_problem, entrances: dict, transit: frozenset = frozenset()) -> dict | None:
    """A link find (a portal, a dungeon's door): ship_portal / ship_entrance (a dungeon our data doesn't have: `new`,
    one of its own), held, or listed; None: not a link. `transit`: the maps between places (transit_maps)."""
    if g[0]["key"][0] != "link":
        return None
    kind = g[0]["key"][1]
    rs = [i["r"] for i in g]
    name = row["name"] or ""
    if kind == "portal":
        if name.strip().lower() in PLAYER_PORTALS:
            return dict(d, cat="listed", why=["a player's portal (a mage's or a summoning: gone in a minute)"])
        both = [r for r in rs if None not in (r.get("x1"), r.get("y1"), r.get("x2"), r.get("y2"))]
        lv1 = {level_of(r["c1"], r.get("m1")) for r in both}
        lv2 = {level_of(r["c2"], r.get("m2")) for r in both}
        if not both or None in lv1 | lv2 or len(lv1) > 1 or len(lv2) > 1:
            return dict(d, cat="listed", why=["a portal with an end off the shipped maps"])
        l1, l2 = lv1.pop(), lv2.pop()
        a = [(r["x1"], r["y1"]) for r in both]
        b = [(r["x2"], r["y2"]) for r in both]
        x1, y1 = _mean([p[0] for p in a]), _mean([p[1] for p in a])
        x2, y2 = _mean([p[0] for p in b]), _mean([p[1] for p in b])
        if l1 == l2 and math.hypot(x2 - x1, y2 - y1) < PORTAL_MIN_YD:
            return dict(d, cat="listed", why=["a portal's two ends at one spot"])
        z1s = [r["z1"] for r in both if r.get("z1") is not None]
        z2s = [r["z2"] for r in both if r.get("z2") is not None]
        c1, c2 = both[0]["c1"], both[0]["c2"]
        m1 = Counter(r.get("m1") for r in both).most_common(1)[0][0]
        m2 = Counter(r.get("m2") for r in both).most_common(1)[0][0]
        why = [w for w in (trust, name_problem(name, False),
                           "where it put its reporters disagrees" if _spread(b) > LAND_SPREAD_YD else None,
                           place_problem(c1, m1, x1, y1, 10, maps, shipped),
                           place_problem(c2, m2, x2, y2, 10, maps, shipped)) if w]
        d = dict(d, payload={"kind": "portal", "name": name, "c1": l1, "x1": x1, "y1": y1,
                             "z1": round(median(z1s), 1) if z1s else None, "c2": l2, "x2": x2, "y2": y2,
                             "z2": round(median(z2s), 1) if z2s else None,
                             "from": shipped.zone(c1, x1, y1) or shipped.map_names.get(m1) or "",
                             "to": shipped.zone(c2, x2, y2) or shipped.map_names.get(m2) or name})
        if why and not approved:
            return dict(d, cat="held", why=why)
        return dict(d, cat="ship_portal", why=why)
    if kind in ("instance", "raid"):  # ("raid": a raid's door, 1.4.13's addon; an older one's raids are "instance")
        spots = []  # (the dungeon's map, its door's level, x, y)
        for r in rs:
            if r.get("m1") in WIDE_MAPS or r.get("m2") in WIDE_MAPS:
                continue  # (noted during the loading screen: the dungeon's own spot, read as the continent's)
            l1, l2 = level_of(r["c1"], r.get("m1")), level_of(r["c2"], r.get("m2"))
            if l1 is not None and l2 is None and r.get("x1") is not None:  # (in from the world)
                spots.append((r["c2"], l1, r["x1"], r["y1"], r["c1"], r.get("m1")))
            elif l2 is not None and l1 is None and r.get("x2") is not None:  # (out to the world: its door)
                spots.append((r["c1"], l2, r["x2"], r["y2"], r["c2"], r.get("m2")))
        if not spots:
            return dict(d, cat="listed", why=["not a way into a dungeon (no end on the world)"])
        inst, lv, cont, mapid = Counter((s[0], s[1], s[4], s[5]) for s in spots).most_common(1)[0][0]
        new = inst not in entrances
        if new and inst in NOT_DOOR_MAPS:
            return dict(d, cat="listed", why=[f"a battleground's map (map {inst}): a queue's jump, never a door"])
        if new and inst in transit:
            return dict(d, cat="listed", why=[f"a map between places (map {inst}, Data/Transit.lua's)"])
        mine = [(s[2], s[3]) for s in spots if (s[0], s[1]) == (inst, lv)]
        x, y = _mean([p[0] for p in mine]), _mean([p[1] for p in mine])
        on = 0 if lv == VD.UNDERCITY_LEVEL else lv  # (Data/Instances.lua's ways in are on a continent)
        if not new and any(e[0] == on and math.hypot(e[1] - x, e[2] - y) <= ENTRANCE_SAME_YD for e in entrances[inst]):
            return dict(d, cat="listed", why=["a dungeon's known way in"])
        lv = on
        if new:  # (its name as the game gave it to its reporters: the most of them)
            names = Counter((r.get("name") or "").strip() for r in rs if (r.get("name") or "").strip()).most_common(1)
            name = names[0][0] if names else ""
        why = [w for w in (trust, "its doors disagree" if _spread(mine) > LAND_SPREAD_YD else None,
                           name_problem(name, False) if new else None,
                           place_problem(cont, mapid, x, y, 10, maps, shipped)) if w]
        raid = new and any(r.get("kind") == "raid" for r in rs)  # (an older addon's reporters say "instance")
        d = dict(d, payload={"kind": "entrance", "map": inst, "name": name, "cont": lv, "x": x, "y": y,
                             **({"new": True} if new else {}), **({"raid": True} if raid else {})})
        if why and not approved:
            return dict(d, cat="held", why=why)
        return dict(d, cat="ship_entrance", why=why)
    return None


def flight_finds(items: list[dict], data: Path, shipped, need: int) -> list[tuple[dict, list[dict]]]:
    """The flight masters' nodes (a "u" line of kind "flight" with its taxi node) the client's data lacks: each (its row,
    its items), as VD.find_groups' rows."""
    have = flight_nodes(data)
    by: dict[tuple, list[dict]] = {}
    for it in items:
        r = it["r"]
        if it["t"] != "u" or r.get("kind") != "flight" or r.get("ex") is None or it["x"] is None:
            continue
        lv = level_of(it["cont"], r.get("map"))
        if lv is None or r["ex"] in have:
            continue
        by.setdefault((r["ex"], lv), []).append(it)
    out = []
    for (node, lv), g in sorted(by.items()):
        p = VD._place(g)
        cont = g[0]["cont"]
        rows_sub = next((i["r"]["sub"] for i in g if i["r"].get("sub")), None)
        out.append(({"first_seen": VD._date(p["first"]) or p["received"], "received": p["received"], "kind": "npc",
                     "subkind": "flight", "name": p["name"], "id": g[0]["r"]["id"], "node": node, "level": lv,
                     "custom": g[0]["r"]["id"] >= CUSTOM_ID, "why_new": "new flight node",
                     "zone": shipped.zone(cont, p["x"], p["y"]) or shipped.map_names.get(g[0]["r"].get("map"))
                     or VD.CONTINENTS.get(cont, f"map {cont}"),
                     "subzone": rows_sub, "continent": VD.CONTINENTS.get(cont, f"map {cont}"), "x": p["x"],
                     "y": p["y"], "height": p["z"], "reporters": p["reporters"], "sightings": p["sightings"],
                     "status": "accepted" if p["reporters"] >= need else "pending",
                     "found_by": "You" if p["me"] else "Players"}, g))
    return out


def decide_flight(row: dict, g: list[dict], trust, maps, shipped, approved: bool, name_problem,
                  place_problem) -> dict:
    """A flight master's node the client's data lacks: ship_flight (into ns.Pois), or held."""
    cont = g[0]["cont"]
    mapid = Counter(i["r"].get("map") for i in g).most_common(1)[0][0]
    d = {"cont": row["level"], "map": mapid, "why": [], "payload": None, "ident": ["flight", row["node"]]}
    if row["status"] != "accepted":
        return dict(d, cat="pending")
    x, y = row["x"], row["y"]
    side = (getattr(shipped, "info", {}).get(row["id"]) or {}).get("side") or ""
    where = ", ".join(w for w in (row.get("subzone"), row.get("zone")) if w) or row["name"]
    why = [w for w in (trust, name_problem(row["name"], False),
                       place_problem(cont, mapid, x, y, 10, maps, shipped)) if w]
    d["payload"] = {"node": row["node"], "npc": row["id"], "name": where, "cont": row["level"], "x": x, "y": y,
                    "z": row["height"], "side": {"A": "A", "H": "H", "B": "AH"}.get(side, "")}
    if why and not approved:
        return dict(d, cat="held", why=why)
    return dict(d, cat="ship_flight", why=why)


# ---- into the file's doc ----------------------------------------------------------------------------------------------

def add_to_doc(doc: dict, d: dict) -> bool:
    """A shipped find into overrides/volunteer_homes.json's doc; False when it's in already."""
    p = d["payload"]
    if d["cat"] == "ship_mob":
        m = doc["mobs"].setdefault(str(p["id"]), {"name": p["name"], "lo": p["lo"], "hi": p["hi"], "rank": p["rank"],
                                                  "spawns": []})
        if p["lo"] and (not m["lo"] or p["lo"] < m["lo"]):
            m["lo"] = p["lo"]
        m["hi"] = max(m["hi"], p["hi"])
        lv, x, y, z = p["spawn"]
        if any(s[0] == lv and math.hypot(s[1] - x, s[2] - y) <= mobs_camp_yd() for s in m["spawns"]):
            return False
        m["spawns"].append([lv, round(x, 1), round(y, 1), round(z, 1)])
        return True
    if d["cat"] == "ship_portal":
        for r in doc["portals"]:
            if r["c1"] == p["c1"] and r["c2"] == p["c2"] and math.hypot(r["x1"] - p["x1"], r["y1"] - p["y1"]) \
                    <= ENTRANCE_SAME_YD and math.hypot(r["x2"] - p["x2"], r["y2"] - p["y2"]) <= ENTRANCE_SAME_YD:
                return False
        doc["portals"].append(dict(p))
        return True
    if d["cat"] == "ship_entrance":
        have = doc["entrances"].setdefault(str(p["map"]), [])
        if p.get("new"):  # (a dungeon our data didn't have: its own row, its first name kept)
            row = doc.setdefault("dungeons", {}).setdefault(str(p["map"]), {"name": p["name"]})
            if p.get("raid"):
                row["raid"] = True
        if any(e[0] == p["cont"] and math.hypot(e[1] - p["x"], e[2] - p["y"]) <= ENTRANCE_SAME_YD for e in have):
            return False
        have.append([p["cont"], p["x"], p["y"]])
        return True
    if d["cat"] == "ship_enemy_spot":
        have = doc.setdefault("enemy_spots", {}).setdefault(str(p["id"]), [])
        if any(s[0] == p["cont"] and math.hypot(s[1] - p["x"], s[2] - p["y"]) < ENEMY_SAME_YD for s in have):
            return False
        have.append([p["cont"], p["x"], p["y"]])
        return True
    if d["cat"] == "ship_cave":
        have = doc.setdefault("caves", [])
        if any(c[0] == p["cont"] and math.hypot(c[1] - p["x"], c[2] - p["y"]) <= CAVE_SAME_YD for c in have):
            return False
        have.append([p["cont"], p["x"], p["y"], p.get("cave") or "", p.get("name") or ""])
        return True
    if d["cat"] == "ship_guard":
        return VG.add_to_doc(doc, d)
    if d["cat"] == "ship_flight":
        if str(p["node"]) in doc["flights"]:
            return False
        doc["flights"][str(p["node"])] = {k: p[k] for k in ("name", "npc", "cont", "x", "y", "z", "side")}
        return True
    return False


def mobs_camp_yd() -> float:
    from .mobs import CAMP_YD
    return CAMP_YD


def describe(d: dict) -> str:
    """A shipped find in the summary's words."""
    p = d["payload"]
    if d["cat"] == "ship_mob":
        return f"enemy {p['name']} ({p['id']}, {'new' if p['new_id'] else 'one more camp'})"
    if d["cat"] == "ship_portal":
        return f"portal \"{p['name']}\" to {p['to']}"
    if d["cat"] == "ship_entrance":
        new = (", a raid new to the data" if p.get("raid") else ", a dungeon new to the data") if p.get("new") else ""
        return f"way into {p['name']} (map {p['map']}{new})"
    if d["cat"] == "ship_cave":
        return f"way into {p.get('name') or 'a cave'} ({p.get('cave') or 'no cave known there'}, {p['x']:.0f}, " \
               f"{p['y']:.0f})"
    if d["cat"] == "ship_guard":
        return VG.describe(d)
    if d["cat"] == "ship_enemy_spot":
        return f"enemy ground at {p['name']} ({p['id']}, {p['x']:.0f}, {p['y']:.0f})"
    return f"flight master node {p['node']} ({p['name']})"


# ---- the data files -------------------------------------------------------------------------------------------------

def write_mobs(addon: Path, doc: dict) -> bool:
    """Data/Mobs.lua with the volunteers' enemies (a line each, or a camp more on the line of the same name: mobs.build
    lists a name once); the other lines as they are. Whether it changed."""
    from .mobs import levels_of, read_camps, spawns_text

    p = Path(addon) / "Data" / "Mobs.lua"
    if not p.exists():
        return False
    old = p.read_text(encoding="utf-8").replace("\r\n", "\n")
    head, rest = old.split("ns.MobsPacked = [==[\n", 1)
    body, tail = rest.split("]==]", 1)
    lines = [ln for ln in body.split("\n") if ln]
    by_name = {ln.split("|")[1]: i for i, ln in enumerate(lines) if ln.count("|") >= 6}
    by_id = {ln.split("|")[0]: i for i, ln in enumerate(lines) if ln.count("|") >= 6}
    for key, m in sorted(doc.get("mobs", {}).items(), key=lambda kv: int(kv[0])):
        # (each camp with this find's levels: a camp's own, never the line's; none seen, the line's)
        spawns = [(int(s[0]), float(s[1]), float(s[2]), float(s[3]), m["lo"], m["hi"]) for s in m["spawns"]]
        i = by_id.get(key, by_name.get(m["name"]))
        if i is None:
            lines.append("|".join((key, m["name"], str(m["lo"]), str(m["hi"]), m.get("side") or "B",
                                   str(m.get("rank", 0)),
                                   spawns_text(spawns, m["lo"], m["hi"]))))
            by_id[key] = by_name[m["name"]] = len(lines) - 1
            continue
        f = lines[i].split("|")
        lo, hi = int(f[2]), int(f[3])
        have = [list(c) for c in read_camps(f[6], lo, hi)] if f[6] else []
        more = []
        for s in spawns:
            near = next((h for h in have if h[0] == s[0] and math.hypot(h[1] - s[1], h[2] - s[2]) <= mobs_camp_yd()),
                        None)
            if near is None:
                more.append(s if m["lo"] else (*s[:4], lo, hi))
            elif m["lo"]:  # (seen at a camp there: that camp's levels take its, as mobs.camps' do)
                near[4], near[5] = min(near[4], m["lo"]), max(near[5], m["hi"])
        camps = [tuple(c) for c in have] + more
        lo2, hi2 = levels_of(camps, lo, hi)
        text = spawns_text(camps, lo2, hi2)
        if (f[2], f[3], f[6]) != (str(lo2), str(hi2), text):
            f[2], f[3], f[6] = str(lo2), str(hi2), text
            lines[i] = "|".join(f)

    def order(ln):
        f = ln.split("|")
        return (int(f[0]), f[4])

    lines.sort(key=order)
    new = head + "ns.MobsPacked = [==[\n" + "\n".join(lines) + "\n]==]" + tail
    if new == old:
        return False
    p.write_text(new, encoding="utf-8", newline="\n")
    return True


def _lua_str(s: str) -> str:
    return '"' + str(s).replace("\\", "\\\\").replace('"', '\\"').replace("\n", " ") + '"'


def places_lua(doc: dict) -> str:
    """Data/VolunteerPlaces.lua: the portals, dungeons' ways in, dungeons our data didn't have (1.4.13), flight
    masters and caves' ways in (1.4.16), added at load to the data the addon already reads (ns.Transports,
    ns.CityLevels and ns.Instances, ns.Pois, ns.Caves; ns.CaveWaysFound where no cave is known)."""
    L = ["-- GENERATED by `agps volunteers review` (app/azerothgps/volunteer_homes.py) from overrides/volunteer_homes.json.",
         "-- Do not edit by hand. The data volunteers' finds with no other shipped home (1.4.8): portals (one-way",
         "-- teleporters the planner takes from their first end only), dungeons' ways in, flight masters the client's",
         "-- data lacks; dungeons the client's data lacks, their map only (1.4.13). Added at load to ns.Transports,",
         "-- ns.CityLevels and ns.Instances (a dungeon of its own, unless the data has it), ns.Instances[level].entrances",
         "-- and ns.Pois; caves' ways in (1.4.16) to their cave's in ns.Caves (its fifth field), else ns.CaveWaysFound.",
         "local _, ns = ...",
         "ns.VolunteerPortals = {"]
    for r in sorted(doc.get("portals", []), key=lambda r: (r["c1"], r["x1"], r["y1"], r["name"])):
        z = "".join(f", {k} = {r[k]:.1f}" for k in ("z1", "z2") if r.get(k) is not None)
        L.append(f'  {{ {r["c1"]}, {r["x1"]:.1f}, {r["y1"]:.1f}, {r["c2"]}, {r["x2"]:.1f}, {r["y2"]:.1f}, '
                 f'{PORTAL_SECONDS}, "teleporter", {_lua_str(r["from"])}, {_lua_str(r["to"])}, "teleporter"{z}, '
                 f'oneway = true, volunteer = {_lua_str(r["name"])} }},')
    L.append("}")
    L.append("ns.VolunteerEntrances = {")
    for k, es in sorted(doc.get("entrances", {}).items(), key=lambda kv: int(kv[0])):
        spots = ", ".join(f"{{ {e[0]}, {e[1]:.1f}, {e[2]:.1f} }}" for e in sorted(es))
        L.append(f"  [{LEVEL_BASE + int(k)}] = {{ {spots} }},")
    L.append("}")
    L.append("ns.VolunteerDungeons = {")
    for k, dn in sorted(doc.get("dungeons", {}).items(), key=lambda kv: int(kv[0])):
        L.append(f"  [{LEVEL_BASE + int(k)}] = {{ map = {int(k)}, name = {_lua_str(dn['name'])}"
                 f"{', raid = true' if dn.get('raid') else ''} }},")
    L.append("}")
    L.append("ns.VolunteerFlightMasters = {")
    by: dict[int, list[str]] = {}
    for node, f in sorted(doc.get("flights", {}).items(), key=lambda kv: int(kv[0])):
        cont, lvl = (0, 10001) if f["cont"] == 10001 else (f["cont"], None)
        by.setdefault(cont, []).append(f'{{1,{f["x"]:.1f},{f["y"]:.1f},{_lua_str(f["name"])},{int(node)},'
                                       f'{_lua_str(f.get("side") or "")}{f",{lvl}" if lvl else ""}}}')
    for cont in sorted(by):
        L.append(f"  [{cont}] = {{ " + ", ".join(by[cont]) + " },")
    L.append("}")
    L.append("ns.VolunteerCaveEntrances = {")
    cby: dict[int, list[str]] = {}
    for c in sorted(doc.get("caves", []), key=lambda c: (c[0], c[1], c[2])):
        cby.setdefault(int(c[0]), []).append(f'{{ {c[1]:.1f}, {c[2]:.1f}, {_lua_str(c[3] if len(c) > 3 else "")}, '
                                             f'{_lua_str(c[4] if len(c) > 4 else "")} }}')
    for cont in sorted(cby):
        L.append(f"  [{cont}] = {{ " + ", ".join(cby[cont]) + " },")
    L.append("}")
    L += [
        "-- (into the data the addon reads: a portal a ride row; a way in one more of its dungeon's, unless one within",
        "-- ENTRANCE_YD is there (the next `agps instances --write` may ship it too); a flight master one more of its",
        "-- continent's, unless its node is there)",
        f"local ENTRANCE_YD = {ENTRANCE_SAME_YD:.0f}",
        "-- (a dungeon the data doesn't have: a level of its own, its map only, as Data/Instances.lua's WoW Forever ones;",
        "-- one the data has since is the data's)",
        "if ns.Instances then",
        "  ns.CityLevels = ns.CityLevels or {}",
        "  for level, d in pairs(ns.VolunteerDungeons) do",
        "    if not ns.Instances[level] then",
        "      ns.CityLevels[level] = ns.CityLevels[level] or { base = d.map, name = d.name, instance = true, raid = d.raid }",
        "      ns.Instances[level] = { name = d.name, map = d.map, raid = d.raid or false, entrances = {}, bosses = {},",
        "        volunteer = true }",
        "    end",
        "  end",
        "end",
        "if ns.Transports then",
        "  for _, t in ipairs(ns.VolunteerPortals) do ns.Transports[#ns.Transports + 1] = t end",
        "end",
        "for level, list in pairs(ns.VolunteerEntrances) do",
        "  local inst = ns.Instances and ns.Instances[level]",
        "  if inst then",
        "    inst.entrances = inst.entrances or {}",
        "    for _, e in ipairs(list) do",
        "      local near = false",
        "      for _, h in ipairs(inst.entrances) do",
        "        if h[1] == e[1] and (h[2] - e[2]) ^ 2 + (h[3] - e[3]) ^ 2 <= ENTRANCE_YD ^ 2 then near = true end",
        "      end",
        "      if not near then inst.entrances[#inst.entrances + 1] = e end",
        "    end",
        "  end",
        "end",
        "-- (a cave's way in: one more of its cave's in Data/Caves.lua, unless one within CAVE_YD is there; no cave known:",
        "-- ns.CaveWaysFound[cont], { x, y, name })",
        f"local CAVE_YD = {CAVE_SAME_YD:.0f}",
        "ns.CaveWaysFound = ns.CaveWaysFound or {}",
        "for cont, list in pairs(ns.VolunteerCaveEntrances) do",
        "  local rows = {}",
        "  for _, c in ipairs(ns.Caves and ns.Caves[cont] or {}) do rows[c[2]] = c end",
        "  for _, e in ipairs(list) do",
        "    local row = e[3] ~= \"\" and rows[e[3]]",
        "    if row and type(row[5]) == \"table\" then",
        "      local w, near = row[5], false",
        "      for k = 1, #w - 1, 2 do",
        "        if (w[k] - e[1]) ^ 2 + (w[k + 1] - e[2]) ^ 2 <= CAVE_YD ^ 2 then near = true end",
        "      end",
        "      if not near then",
        "        w[#w + 1] = e[1]",
        "        w[#w + 1] = e[2]",
        "      end",
        "    else",
        "      local found = ns.CaveWaysFound[cont] or {}",
        "      ns.CaveWaysFound[cont] = found",
        "      found[#found + 1] = { e[1], e[2], e[4] }",
        "    end",
        "  end",
        "end",
        "if ns.Pois then",
        "  for cont, list in pairs(ns.VolunteerFlightMasters) do",
        "    local have, pois = {}, ns.Pois[cont] or {}",
        "    ns.Pois[cont] = pois",
        "    for _, p in ipairs(pois) do",
        "      if p[1] == 1 then have[p[5]] = true end",
        "    end",
        "    for _, p in ipairs(list) do",
        "      if not have[p[5]] then pois[#pois + 1] = p end",
        "    end",
        "  end",
        "end",
    ]
    return "\n".join(L) + "\n"


def write_places(addon: Path, doc: dict) -> bool:
    """Data/VolunteerPlaces.lua from the doc; whether it changed."""
    p = Path(addon) / "Data" / PLACES_FILE
    new = places_lua(doc)
    old = p.read_text(encoding="utf-8").replace("\r\n", "\n") if p.exists() else ""
    if new == old:
        return False
    p.write_text(new, encoding="utf-8", newline="\n")
    return True


# ---- the CHANGELOG ----------------------------------------------------------------------------------------------------

_BULLET = re.compile(r"^- Data volunteers found .*\.$", re.M)
_PARTS = (("mobs", r"(\d+) more enem(?:y|ies) for the search", "more enemy for the search",
           "more enemies for the search"),
          ("portals", r"(\d+) portals?\b", "portal", "portals"),
          ("entrances", r"(\d+) dungeon ways? in", "dungeon way in", "dungeon ways in"),
          ("flights", r"(\d+) flight masters?\b", "flight master", "flight masters"),
          ("enemy_spots", r"(\d+) other-faction NPCs? where routes now keep off",
           "other-faction NPC where routes now keep off", "other-faction NPCs where routes now keep off"),
          ("caves", r"(\d+) cave ways? in", "cave way in", "cave ways in"),
          ("guards", r"(\d+) guarded places? now avoided", "guarded place now avoided", "guarded places now avoided"))


def bullet_text(counts: dict) -> str | None:
    parts = [f"{counts[k]} {one if counts[k] == 1 else many}" for k, _, one, many in _PARTS if counts.get(k)]
    if not parts:
        return None
    text = parts[0] if len(parts) == 1 else ", ".join(parts[:-1]) + " and " + parts[-1]
    return f"- Data volunteers found {text}."


def changelog(path: Path, counts: dict) -> str | None:
    """The release in progress' bullet for these, its counts added to the ones there; the bullet, or None."""
    p = Path(path)
    text = p.read_text(encoding="utf-8").replace("\r\n", "\n")
    m = re.search(r"^## [^\n]*\(in progress\)\n", text, re.M)
    if not m or not any(counts.values()):
        return None
    end = text.find("\n## ", m.end())
    end = len(text) if end < 0 else end + 1
    sec = text[m.end():end]
    old = _BULLET.search(sec)
    counts = dict(counts)
    if old:
        for k, pat, _, _ in _PARTS:
            got = re.search(pat, old.group(0))
            counts[k] = counts.get(k, 0) + (int(got.group(1)) if got else 0)
        bullet = bullet_text(counts)
        sec = sec.replace(old.group(0), bullet, 1)
    else:
        bullet = bullet_text(counts)
        a = re.search(r"^### (?:New|Added)\n\n", sec, re.M)
        if a:
            sec = sec[:a.end()] + bullet + "\n" + sec[a.end():]
        else:
            sec = "\n### Added\n\n" + bullet + "\n" + (sec if sec.startswith("\n") else "\n" + sec)
    p.write_text(text[:m.end()] + sec + text[end:], encoding="utf-8", newline="\n")
    return bullet
