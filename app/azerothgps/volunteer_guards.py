"""The other faction's guards the data volunteers found where our enemy ground has none (1.4.16; Kooki3z 2026-12-18:
"yes build guard importing for 1.4.16 but should only be for NPCs that would flag players of the opposing faction for
PvP"). Until now the daily review (volunteer_review.py) listed every guard and shipped none; hostile.py's enemy ground
is the dump's PvP NPCs and FOREVER_GUARDS, a few circles made by hand.

**Which guards count.** Only an NPC that would flag a player of the other faction for PvP: PvP flagged and of the
Alliance or the Horde. Decided, in this order, by
1. the guard's own line ("u", kind "guard") from a 1.4.16 addon: its `ex` says what the client showed
   (VolunteersPlaces.lua's V.GuardEx: UnitIsPVP and UnitFactionGroup): EX_ALLIANCE or EX_HORDE, a PvP-flagged guard
   of that faction; EX_NONE, not flagged or of neither faction (a monster's "guardian", a goblin town's bruiser):
   rejected. Sightings that disagree are held;
2. else the shipped data: a guard Data/Hostile.lua names among a side's guards (ns.HostileGuards' `who`: hostile.py
   made it one from the client's FactionTemplate, its PvP flag and the one side it's hostile to) is one;
3. else what the sightings prove it isn't: the NPC's faction "n" (UnitFactionGroup Neutral), or its reporters of both
   factions saw it alike (friendly or neutral to both: a neutral town's; hostile to both: a monster's): rejected;
4. else held till a 1.4.16 client's sighting says (an older addon's line has no `ex`).

**Places.** The guards that count are grouped by continent and side, a guard joining the group whose middle is within
PLACE_YD of it; each group one circle: at its guards' middle, as wide as they are spread (at most PLACE_YD) plus
hostile.GUARD_YD and half of hostile.CELL_YD, the reach the dump's merged guard circles have (FOREVER_GUARDS' dock:
GUARD_YD). A group whose guards all stand inside a guard circle of that side already (Data/Hostile.lua's, the dump's and
FOREVER_GUARDS', or one shipped here before) adds nothing. A group ships under the ship rule as the other finds
(Kooki3z's own sighting, or HOLD_BELOW independent outside reporters among its guards, or one he approved); else held.

**Shipped** into overrides/volunteer_homes.json's "guards" (no dates, no reporters) and Data/VolunteerGuards.lua (loaded
right after Data/Hostile.lua): its circles added to ns.Hostile's A and H lists and ns.HostileGuards' `at` and `who`, so
the routes, the "Avoid enemy guards" option, the towns, enemy-ground warnings and the elite areas' lists take them
exactly as the dump's guards.
"""

from __future__ import annotations

import math
import re
from pathlib import Path

from .hostile import CELL_YD, GUARD_YD

GUARDS_FILE = "VolunteerGuards.lua"
PLACE_YD = 50.0  # (a guard this near a group's middle is of that group; a group no wider)
GUARD_REACH = GUARD_YD + CELL_YD / 2  # (a guard's circle: the dump's merged guards')
SAME_PLACE_YD = 30.0  # (a place this near one shipped is that one)
# A guard's line's `ex` (VolunteersPlaces.lua's V.GUARD_EX): PvP flagged and the Alliance's / the Horde's, or neither
EX_ALLIANCE, EX_HORDE, EX_NONE = 1, 2, 3
# The circle list a faction's guards go in: Data/Hostile.lua's A is dangerous to Alliance players (the Horde's guards)
LIST_OF = {"a": "H", "h": "A"}
CONTINENTS = (0, 1)
GUARD_LEVELS = (0, 1, 10001)  # (volunteer_review.level_of: Undercity's guards are Eastern Kingdoms')
REJECT = "not a PvP guard"  # (the start of every rejected guard's reason: the summary lists them by it)
UNKNOWN = "a guard's PvP flag not known yet (an older addon's sighting; a 1.4.16 client's will say)"


# ---- the shipped guards ------------------------------------------------------------------------------------------

def hostile_guards(data: Path) -> tuple[dict, dict]:
    """Data/Hostile.lua's guard circles {(cont, "A" or "H"): [(x, y, r)]} and its guards {(cont, side): {id}}
    (ns.HostileGuards' `who`), with Data/VolunteerGuards.lua's circles added (the ones shipped here)."""
    circles: dict[tuple, list] = {}
    ids: dict[tuple, set] = {}
    p = Path(data) / "Hostile.lua"
    text = p.read_text(encoding="utf-8", errors="replace") if p.exists() else ""
    mark = "\nns.HostileGuards = {"
    head, _, tail = text.partition(mark)
    cont = None
    for ln in head.split("\n"):
        m = re.match(r"^\s*\[(-?\d+)\] = \{\s*$", ln)
        if m:
            cont = int(m[1])
            continue
        m = re.match(r"^\s*([AH]) = \{([-\d.,\s]*)\}", ln)
        if m and cont is not None:
            v = [float(x) for x in m[2].split(",") if x.strip()]
            circles.setdefault((cont, m[1]), []).extend((v[i], v[i + 1], v[i + 2]) for i in range(0, len(v) - 2, 3))
    cont = None
    for ln in tail.split("\n"):
        m = re.match(r"^\s*\[(-?\d+)\] = \{\s*$", ln)
        if m:
            cont = int(m[1])
            continue
        m = re.match(r"^\s*([AH]) = \{ who = \{(.*)\},\s*$", ln)
        if m and cont is not None:
            ids.setdefault((cont, m[1]), set()).update(int(k) for k in re.findall(r"\[(\d+)\] = \"", m[2]))
    p = Path(data) / GUARDS_FILE
    if p.exists():
        for m in re.finditer(r"\{ (-?\d+), \"([AH])\", (-?[\d.]+), (-?[\d.]+), ([\d.]+), (\d+),",
                             p.read_text(encoding="utf-8", errors="replace")):
            circles.setdefault((int(m[1]), m[2]), []).append((float(m[3]), float(m[4]), float(m[5])))
    return circles, ids


# ---- one find ----------------------------------------------------------------------------------------------------

def is_guard(row: dict, g: list[dict]) -> bool:
    """Whether a find is a guard's: a guard's line ("u", kind "guard") among its records."""
    return row.get("subkind") == "guard" or any(i["t"] == "u" and i["r"].get("kind") == "guard" for i in g)


def _faction_reacts(g: list[dict], factions: dict) -> dict[str, set]:
    """{"A"/"H": {"friendly", "neutral", "hostile"}}: how each faction's reporters saw it, by each sighting's own
    reporter's faction (`pf`, 1.4.8 and up) only: an install's proven faction (volunteer_review.reporter_factions) is
    one install's, and a player with characters of both factions made Ironforge's Iron Kingsguard look neutral to
    both in the 12-18 dry run."""
    out: dict[str, set] = {}
    for it in g:
        react = it["r"].get("react")
        if react is None:
            continue
        how = "hostile" if react <= 3 else "neutral" if react == 4 else "friendly"
        pf = (it["r"].get("pf") or "").upper()
        if pf in ("A", "H"):
            out.setdefault(pf, set()).add(how)
    return out


def pvp_side(row: dict, g: list[dict], shipped, fg: str | None) -> tuple[str | None, str | None]:
    """(the circle list it goes in, "A" or "H", or None; why not: a REJECT reason, UNKNOWN, or one held)."""
    exs = {i["r"].get("ex") for i in g if i["t"] == "u" and i["r"].get("kind") == "guard"} - {None}
    if exs:
        if exs == {EX_NONE}:
            return None, f"{REJECT}: no PvP flag, or of neither faction (a 1.4.16 client's sighting)"
        if len(exs) > 1 or not exs <= {EX_ALLIANCE, EX_HORDE}:
            return None, "its sightings disagree on its PvP flag or faction"
        return LIST_OF["a" if exs == {EX_ALLIANCE} else "h"], None
    ids = getattr(shipped, "guard_ids", {})
    sides = {s for (c, s), have in ids.items() if row["id"] in have}
    if len(sides) == 1:
        return sides.pop(), None
    if fg == "n":
        return None, f"{REJECT}: of neither faction (a neutral one)"
    seen = _faction_reacts(g, getattr(shipped, "factions", {}))
    a, h = seen.get("A", set()), seen.get("H", set())
    if a and h and a <= {"friendly", "neutral"} and h <= {"friendly", "neutral"}:
        return None, f"{REJECT}: friendly or neutral to both factions (a neutral town's guard)"
    if a and h and a == {"hostile"} and h == {"hostile"}:
        return None, f"{REJECT}: hostile to both factions (a monster's)"
    return None, UNKNOWN  # (of a faction, maybe, but not every one's NPCs are PvP flagged: an escort's bodyguard)


def decide(d: dict, row: dict, g: list[dict], shipped, fg: str | None, cont, mapid, level_of, approved: bool) -> dict:
    """A guard's find: "ship_guard" (a guard that counts; whether its place ships is guard_places'), "held" (its PvP
    flag not known), or "listed" (rejected: not one that flags the other faction; off the continents). Each marked
    `guard`."""
    d = dict(d, guard=True)
    if cont not in CONTINENTS or level_of(cont, mapid) not in GUARD_LEVELS:
        return dict(d, cat="listed", why=["a guard off the two continents (no enemy ground there)"])
    if row["x"] is None or row["y"] is None:
        return dict(d, cat="listed", why=["no spot"])
    side, why = pvp_side(row, g, shipped, fg)
    if side is None and approved and why == UNKNOWN and fg in LIST_OF:
        side, why = LIST_OF[fg], None  # (Kooki3z's approval: its faction's guard, as he saw it)
    if side is None:
        return dict(d, cat="listed" if why.startswith(REJECT) else "held", why=[why])
    me = any(i["me"] for i in g)
    outside = sorted(set().union(*(i["reporters"] for i in g if not i["me"])) if not all(i["me"] for i in g)
                     else set())
    return dict(d, cat="ship_guard", why=[], payload={
        "id": row["id"], "name": row["name"] or "", "cont": cont, "side": side, "x": row["x"], "y": row["y"],
        "me": me or approved, "outside": outside})


# ---- the places --------------------------------------------------------------------------------------------------

def _group(finds: list[dict]) -> list[list[dict]]:
    """The guards' finds in places: each joins the first group (same continent and side) whose middle is within
    PLACE_YD of it, in a fixed order, so the same finds make the same places."""
    groups: list[dict] = []
    for d in sorted(finds, key=lambda d: (d["payload"]["cont"], d["payload"]["side"], d["payload"]["x"],
                                          d["payload"]["y"], d["payload"]["id"])):
        p = d["payload"]
        for gr in groups:
            if gr["k"] == (p["cont"], p["side"]) and math.hypot(gr["x"] - p["x"], gr["y"] - p["y"]) <= PLACE_YD:
                gr["m"].append(d)
                n = len(gr["m"])
                gr["x"] += (p["x"] - gr["x"]) / n
                gr["y"] += (p["y"] - gr["y"]) / n
                break
        else:
            groups.append({"k": (p["cont"], p["side"]), "x": p["x"], "y": p["y"], "m": [d]})
    return [gr["m"] for gr in groups]


def circle_of(members: list[dict]) -> tuple[float, float, float]:
    """A place's circle (x, y, r): its guards' middle, their spread (at most PLACE_YD) and a guard's reach."""
    pts = [(d["payload"]["x"], d["payload"]["y"]) for d in members]
    x = sum(p[0] for p in pts) / len(pts)
    y = sum(p[1] for p in pts) / len(pts)
    spread = min(PLACE_YD, max(math.hypot(px - x, py - y) for px, py in pts))
    return round(x, 1), round(y, 1), round(spread + GUARD_REACH)


def covered(cont: int, side: str, members: list[dict], circles: dict) -> bool:
    """Whether every guard of a place stands inside a guard circle of that side already."""
    have = circles.get((cont, side), [])
    return all(any(math.hypot(cx - d["payload"]["x"], cy - d["payload"]["y"]) <= r for cx, cy, r in have)
               for d in members)


def guard_places(finds: list[dict], circles: dict, hold_below: int, doc: dict | None = None) -> None:
    """The review's guard finds ("ship_guard") into places, in place: a place covered already lists its guards
    ("listed"), one short of the ship rule holds them ("held"); a shipping place's guards keep "ship_guard", each with
    the place's circle (payload "place": [cont, side, x, y, r, id, name], id and name its guard most seen)."""
    have = {k: list(v) for k, v in circles.items()}
    for p in (doc or {}).get("guards", []):
        have.setdefault((p["cont"], p["side"]), []).append((p["x"], p["y"], p["r"]))
    for members in _group([d for d in finds if d["cat"] == "ship_guard"]):
        cont, side = members[0]["payload"]["cont"], members[0]["payload"]["side"]
        if covered(cont, side, members, have):
            for d in members:
                d.update(cat="listed", why=["a guard inside the enemy ground we ship (Data/Hostile.lua's circles)"])
            continue
        outside = set().union(*(set(d["payload"]["outside"]) for d in members))
        if not any(d["payload"]["me"] for d in members) and len(outside) < hold_below:
            for d in members:
                d.update(cat="held", why=["only one outside reporter (this guarded place's)"])
            continue
        x, y, r = circle_of(members)
        top = max(members, key=lambda d: (len(d["payload"]["outside"]) + d["payload"]["me"], -d["payload"]["id"]))
        for d in members:
            d["payload"]["place"] = [cont, side, x, y, r, top["payload"]["id"], top["payload"]["name"]]


# ---- the file's doc and the data file ------------------------------------------------------------------------------

def add_to_doc(doc: dict, d: dict) -> bool:
    """A shipping place into overrides/volunteer_homes.json's "guards"; False when it's in already (one of its guards
    added it, or a place within SAME_PLACE_YD)."""
    pl = d["payload"].get("place")
    if not pl:
        return False
    cont, side, x, y, r, gid, name = pl
    places = doc.setdefault("guards", [])
    if any(p["cont"] == cont and p["side"] == side and math.hypot(p["x"] - x, p["y"] - y) <= SAME_PLACE_YD
           for p in places):
        return False
    places.append({"cont": cont, "side": side, "x": x, "y": y, "r": r, "id": gid, "name": name})
    return True


def describe(d: dict) -> str:
    cont, side, x, y, r, gid, name = d["payload"]["place"]
    whose = "Horde" if side == "A" else "Alliance"
    return f"guarded place: {whose} guards ({name}, {gid}) at {x:.0f}, {y:.0f}, {r:.0f} yd"


def _lua_str(s: str) -> str:
    return '"' + str(s).replace("\\", "\\\\").replace('"', '\\"').replace("\n", " ") + '"'


def guards_lua(doc: dict) -> str:
    places = sorted(doc.get("guards", []), key=lambda p: (p["cont"], p["side"], p["x"], p["y"]))
    L = ["-- GENERATED by `agps volunteers review` (app/azerothgps/volunteer_guards.py) from overrides/volunteer_homes.json.",
         "-- Do not edit by hand. The other faction's guards the data volunteers found where Data/Hostile.lua has none",
         "-- (1.4.16): only NPCs that would flag a player of the other faction for PvP. Each { continent, list, x, y, reach,",
         "-- guard id, guard name }: list A is dangerous to Alliance players (the Horde's guards), H to Horde players.",
         "-- Added at load to ns.Hostile (Data/Hostile.lua, loaded just before) and ns.HostileGuards, as the dump's guards.",
         "local _, ns = ...",
         "ns.VolunteerGuards = {"]
    for p in places:
        L.append(f'  {{ {p["cont"]}, "{p["side"]}", {p["x"]:.1f}, {p["y"]:.1f}, {p["r"]:.0f}, {int(p["id"])}, '
                 f'{_lua_str(p["name"])} }},')
    L += [
        "}",
        "-- (each circle at the end of its list, its guard at the same place in `at`: a list's circles and `at` in step)",
        "if ns.Hostile then",
        "  ns.HostileGuards = ns.HostileGuards or {}",
        "  for _, p in ipairs(ns.VolunteerGuards) do",
        "    local cont, side = p[1], p[2]",
        "    local t = ns.Hostile[cont] or { A = {}, H = {}, a = {}, h = {} }",
        "    ns.Hostile[cont] = t",
        "    local list = t[side] or {}",
        "    t[side] = list",
        "    local gc = ns.HostileGuards[cont] or {}",
        "    ns.HostileGuards[cont] = gc",
        "    local g = gc[side] or { who = {}, at = {} }",
        "    gc[side] = g",
        "    g.who, g.at = g.who or {}, g.at or {}",
        "    for i = #g.at + 1, #list / 3 do g.at[i] = 0 end",
        "    list[#list + 1], list[#list + 2], list[#list + 3] = p[3], p[4], p[5]",
        "    g.at[#list / 3] = p[6]",
        "    g.who[p[6]] = g.who[p[6]] or p[7]",
        "  end",
        "end",
    ]
    return "\n".join(L) + "\n"


def write_guards(addon: Path, doc: dict) -> bool:
    """Data/VolunteerGuards.lua from the doc; whether it changed."""
    p = Path(addon) / "Data" / GUARDS_FILE
    new = guards_lua(doc)
    old = p.read_text(encoding="utf-8").replace("\r\n", "\n") if p.exists() else ""
    if new == old:
        return False
    p.write_text(new, encoding="utf-8", newline="\n")
    return True


# ---- the summary -------------------------------------------------------------------------------------------------

def summary_lines(finds: list[dict], dry: bool, cap: int = 12) -> list[str]:
    """The review summary's guards section: the places shipped (or that would ship), the held and the rejected."""
    gs = [d for d in finds if d.get("guard")]
    if not gs:
        return []
    places = [d for d in gs if d["cat"] == "ship_guard" and d.get("new_in_data")]
    held = [d for d in gs if d["cat"] == "held"]
    rejected = [d for d in gs if d["cat"] == "listed" and d["why"] and d["why"][0].startswith(REJECT)]
    inside = [d for d in gs if d["cat"] == "listed" and d["why"] and d["why"][0].startswith("a guard inside")]
    L = ["## The other faction's guards", "",
         f"{len(places)} guarded place(s) {'would ship' if dry else 'shipped'}; {len(held)} guard(s) held; "
         f"{len(rejected)} rejected (not PvP guards); {len(inside)} inside the enemy ground we ship already.", ""]

    def name(d):
        r = d["row"]
        return f"{r['name']} ({r['id']}), {r.get('subzone') or r.get('zone') or ''}".rstrip(", ")

    for d in places[:cap]:
        L.append(f"- {describe(d)}: {d['row'].get('subzone') or d['row'].get('zone') or ''}".rstrip(": "))
    if held:
        by: dict[str, list] = {}
        for d in held:
            by.setdefault(d["why"][0], []).append(d)
        for why, ds in sorted(by.items(), key=lambda kv: -len(kv[1])):
            more = f" and {len(ds) - cap} more" if len(ds) > cap else ""
            L.append(f"- held, {why}: {len(ds)}: " + "; ".join(name(d) for d in ds[:cap]) + more)
    if rejected:
        more = f" and {len(rejected) - cap} more" if len(rejected) > cap else ""
        L.append(f"- rejected: " + "; ".join(f"{name(d)} ({d['why'][0][len(REJECT) + 2:]})" for d in rejected[:cap])
                 + more)
    return L + [""]
