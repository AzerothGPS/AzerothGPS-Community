"""The data volunteers' daily review into the data (`agps volunteers review`; docs/volunteers.md section 11).

Kooki3z 2026-12-04: "a daily process to go through collected data for upcoming releases". Until now the accepted
finds of `agps volunteers import` went into the data by hand. The review:

1. syncs the bucket's submissions into the cache (the dashboard's `sync`), reads them (`volunteer_dashboard.load`),
   and finds what's new against the shipped data (the dashboard's `find_groups`: a new id, a known NPC farther from
   its shipped spots than it roams, a station farther than NEW_YD from the shipped ones of its kind; the regular
   game's NPCs the server snapshot knows and we don't ship are counted "known, skipped", never a find: 1.4.7,
   npc_known.py);
2. sorts each accepted find (MIN_REPORTERS, `--min-reporters`) into one of:
   - **ship**: a friendly or neutral NPC (a new one, or one more spot of a shipped one) into Data/Npcs.lua, and the
     kinds Data/CraftStations.lua holds (anvils, forges, cooking fires, moonwells, libraries, barbers, guild vaults;
     mailboxes since 1.4.11, an opened one's only: MAILBOX_PREC) into it. What ships is kept in
     overrides/volunteer_finds.json (no dates, no reporters), which `agps npcs --write` and `agps craft-stations` read
     too, so a regeneration keeps it; the files are written by their generators' own
     writers (npcs.lua_text, craftstations.write), sorted, so a second run changes nothing;
   - **hold for Kooki3z**: only outside players reported it and fewer than HOLD_BELOW of them; a name that fails
     `name_problem`; a spot outside its map's bounds (Data/Maps.lua) or zone; a new NPC whose reaction is unknown,
     or whose side no reporter of a known faction proved (`proven_side`: a new NPC ships "A", "H" or "B" by it).
     Rares and bosses are listed for a look (no shipped home);
   - **the other faction's guards** (1.4.16): only those that would flag a player of the other faction for PvP, by
     place, into Data/VolunteerGuards.lua's enemy ground (volunteer_guards.py); the rest listed as rejected, or held
     till a 1.4.16 client's sighting says;
   - **listed, never shipped**: enemy NPCs (Data/Mobs.lua is the dump's), objects with no shipped home (meeting stones, portals, braziers),
     links, and anything on a map the data has no level for. Pins, herbs and ore never ship (Data/Pins.lua stays
     empty: test_shipped_data); route flips are listed as possible floor issues; new problem reports become issues
     (`volunteers.file_reports`, deduped by its filed list).
3. writes a short Markdown summary (`--out`), a CHANGELOG bullet under the release in progress when anything ships,
   and its state (review_state.json beside the cache): every find seen, its key and status, so a held find isn't
   listed as new again, `--approve KEY` ships a held one and `--reject KEY` keeps it out for good.

Kooki3z's own uploads (the dashboard's `me_matcher`: his Collector's install id and sent ids, `--me-install`,
`--me-tag`) are trusted: one of his sightings is enough. Nothing personal is written: no player or credit names, no
install ids or tags, no local paths.
"""

from __future__ import annotations

import datetime as dt
import json
import math
import re
from collections import Counter
from pathlib import Path

from . import craftstations as CS
from . import mobareas as MA
from . import npcspots
from . import volunteer_caves as VC
from . import volunteer_dashboard as VD
from . import volunteer_guards as VG
from . import volunteer_homes as VH
from . import volunteers as VO
from .mobs import ELITE_RANKS, refresh_elites
from .npcs import camp_npc, lua_text
from .paths import ADDON_DIR, REPO

STATE_FILE = "review_state.json"
FILED_FILE = "volunteer_reports_filed.json"
HOLD_BELOW = 2  # (an outside-only find needs this many independent reporters to ship)
# A reporter's faction, from how they saw the shipped one-faction NPCs (Data/Npcs.lua's side "A" or "H"): friendly to
# one side's NPCs, hostile to the other's. Uploads carry no faction (2026-12-05 audit), and a sighting's reaction is
# the reporter's: an NPC friendly to Horde reporters only is proven Horde's, not both sides' (FACTION_MIN sightings,
# FACTION_SHARE of them agreeing).
FACTION_MIN = 3
FACTION_SHARE = 0.9
BOUNDS_MARGIN = 25.0  # (yards past a map's bounds still counted in, plus the find's precision)
UNDERCITY_MAP = 1458  # (Data/Maps.lua's Undercity: its NPCs' level is 10001, npcs.UNDERCITY)
LEVELS = (0, 1, 2991)  # (the shipped NPC levels besides Undercity's: npcspots.LEVELS)
# the addon's object kinds (VolunteersPlaces.lua's V.OBJECT_WORDS) -> craftstations.CODES' kinds
STATIONS = {"anvil": "anvil", "forge": "forge", "fire": "cooking fire", "moonwell": "moonwell", "library": "library",
            "barber": "barber", "guildvault": "guild vault", "mailbox": "mailbox"}
# (1.4.11, item 273: a mailbox ships only from one opened, at interact range; one only hovered is somewhere in a ring
# this wide, VolunteersPlaces.lua's OBJECT_PREC: listed till one is opened there)
MAILBOX_PREC = 10
# an NPC line of these kinds is a place too (a librarian takes library books: craftstations.SEEDS' names)
NOTABLE_STATIONS = {"library": "{} (library books)", "barber": "{}", "guildvault": "{}"}
NEVER_KINDS = {"pin", "herb", "ore", "node", "vein", "treasure", "chest"}
# ---- NPC info (1.4.8, the 2026-12-05 audit's C1/C2/P5) ----
# An NPC's "i" records (title, faction, services, trainer kind, flight node, quests: volunteers.npc_info) fill a new
# NPC's sub, svc, trainer and side, and add the letters a shipped NPC lacks. Kooki3z 2026-12-05: a NEW NPC (an id we
# don't ship) never ships from sightings alone; it's held "waiting for NPC info" till an "i" record with its faction
# and services has come in (from 1.4.8 clients), then ships by itself. More spots of NPCs we ship are unaffected.
# An NPC line's kinds ("u") are services too (P5): an innkeeper "i", a flight master "f" (its node from `ex`), a
# spirit healer "h".
WAITING_INFO = "waiting for NPC info (title, faction, services: a 1.4.8 client's)"
U_KIND_SVC = {"inn": "i", "flight": "f", "spirit": "h"}
OFFERS = re.compile(r"[vrtfibasqh]")  # (a service beyond gossip: never a critter)
SIDE_OF = {"a": "A", "h": "H", "n": "B"}
NEVER_NAME = re.compile(r"\b(vein|deposit|lode|herb|bloom|weed|lotus|thistle|root|leaf|chest)\b", re.I)
STATION_SAME_YD = 4.0  # (craftstations.MERGE_YD)
# (the rule above, WAITING_INFO: a new NPC is held till its info has come in, approved or not; off only in tests that
# take every new NPC's info as come in)
NEW_NPCS_WAIT_FOR_INFO = True
# A failed check (mark_failed_checks, route_problem) holds the NPC's spots this near it too: a find's key is its
# averaged spot rounded, and the next days' sightings average a few dozen yards off, past volunteers.CLUSTER_YD, into a
# new key with no mark (2026-12-13: Kobold Vermin shipped again 92 yd from its mark, a second Archmage Tervosh stop 385
# yd from his). Listed till Kooki3z approves one; never copied onto the new key, so a mark doesn't creep across a zone.
FAILED_NEAR_YD = 500.0
# Hostile mobs test_shipped_npcs forbids in Data/Npcs.lua (their reporters' reaction was friendly, or missing): never
# shipped as friendly NPCs, by id or by name, approved or not (2026-12-13).
NEVER_FRIENDLY = {6: "Kobold Vermin", 448: "Hogger"}
NEVER_FRIENDLY_WHY = "test_shipped_npcs: {} is a hostile mob, never a friendly NPC"

# ---- names ---------------------------------------------------------------------------------------------------------

_NAME_CHARS = re.compile(r"^[A-Za-zÀ-ɏ0-9' .\-\"()!&:]+$")
_URL = re.compile(r"https?:|www\.|\.(com|net|org|gg|io|tv|ru|cn)\b|discord", re.I)
_RUDE = ("fuck", "shit", "cunt", "bitch", "nigg", "fag", "cock", "pussy", "whore", "slut", "rape", "nazi", "porn",
         "penis", "anal", "dildo", "retard")
_PLAYERISH = re.compile(r"^[A-ZÀ-Þ][a-zß-ÿ]{1,11}$|^[a-z]{2,12}$")


def name_problem(name: str, new_id: bool = True) -> str | None:
    """Why a find's name doesn't look like a game's NPC or object name, or None. `new_id`: an NPC we don't ship (a
    single capitalized word, as a player's name is, is held for a look)."""
    n = (name or "").strip()
    if not 3 <= len(n) <= 48:
        return "name length"
    if _URL.search(n):
        return "name has a link"
    if not _NAME_CHARS.match(n):
        return "name has characters game names don't use"
    if any(ord(ch) > 127 for ch in n):
        return "name isn't in English letters (another client's language?)"
    digits = sum(c.isdigit() for c in n)
    if digits > 3 or digits * 4 > len(n):
        return "name is mostly digits"
    low = n.lower()
    if any(w in low for w in _RUDE):
        return "name looks rude"
    if new_id and _PLAYERISH.match(n):
        return "name looks like a player's (one word)"
    return None


# ---- where ---------------------------------------------------------------------------------------------------------

def map_bounds(data: Path) -> dict[int, tuple]:
    """Data/Maps.lua's maps: {uiMap: (continent, (minX, minY, maxX, maxY) or None)}."""
    p = Path(data) / "Maps.lua"
    out: dict[int, tuple] = {}
    if not p.exists():
        return out
    cur = None
    for ln in p.read_text(encoding="utf-8", errors="replace").splitlines():
        m = re.match(r"^\s*\[(\d+)\] = \{ name = \"[^\"]*\", type = \d+, parent = -?\d+, continent = (-?\d+)", ln)
        if m:
            cur = int(m[1])
            out[cur] = (int(m[2]), None)
            continue
        m = re.match(r"^\s*bounds = \{ (-?[\d.]+), (-?[\d.]+), (-?[\d.]+), (-?[\d.]+) \}", ln)
        if m and cur is not None:
            out[cur] = (out[cur][0], tuple(float(v) for v in m.groups()))
    return out


def place_problem(cont, mapid, x, y, prec, maps: dict, shipped) -> str | None:
    """Why a find's spot can't be right, or None: off its map's bounds, a map on another continent, a map the data
    doesn't know, or (no map: an older build) on a continent spot in no zone."""
    if x is None or y is None:
        return "no spot"
    if mapid is not None:
        if mapid not in maps:
            return f"map {mapid} isn't in our data"
        mcont, b = maps[mapid]
        if mcont != cont:
            return f"map {mapid} is on another continent"
        if b:
            pad = BOUNDS_MARGIN + (prec or 0)
            if not (b[0] - pad <= x <= b[2] + pad and b[1] - pad <= y <= b[3] + pad):
                return "outside its zone's map"
        return None
    if cont in getattr(shipped, "zone_rows", {}) and not shipped.zone(cont, x, y):
        return "outside every zone"
    return None


def level_of(cont, mapid) -> int | None:
    """The shipped NPC level a find is on (Data/Npcs.lua's spawns), or None (an instance, a map we don't ship). Dalaran
    is Eastern Kingdoms' (VD.level_key: its spots are the continent's own)."""
    if cont == 0 and mapid == UNDERCITY_MAP:
        return 10001
    return cont if cont in LEVELS else None


# ---- the state ----------------------------------------------------------------------------------------------------

def _num(v) -> str:
    return "na" if v is None else f"{v:.0f}"


class State:
    """review_state.json: {"finds": {key: {...}}, "flips": {key: {...}}}, each with its first and last day seen."""

    def __init__(self, path: Path):
        self.path = Path(path)
        doc = json.loads(self.path.read_text(encoding="utf-8")) if self.path.exists() else {}
        self.finds: dict[str, dict] = doc.get("finds") or {}
        self.flips: dict[str, dict] = doc.get("flips") or {}

    def match(self, table: dict, ident: list, cont, x, y, yd: float) -> str | None:
        best, bd = None, math.inf
        for k, e in table.items():
            if e.get("ident") != ident or e.get("cont") != cont:
                continue
            if x is None or e.get("x") is None:
                d = 0.0 if x is None and e.get("x") is None else math.inf
            else:
                d = math.hypot(e["x"] - x, e["y"] - y)
            if d <= yd and d < bd:
                best, bd = k, d
        return best

    def key_for(self, table: dict, ident: list, cont, x, y, yd: float) -> tuple[str, bool]:
        """(the find's key, whether it was seen before)."""
        k = self.match(table, ident, cont, x, y, yd)
        if k:
            return k, True
        k = ":".join(str(v) for v in ident) + f":{cont}:{_num(x)}:{_num(y)}"
        while k in table:
            k += "+"
        return k, False

    def save(self):
        self.path.parent.mkdir(parents=True, exist_ok=True)
        doc = {"finds": dict(sorted(self.finds.items())), "flips": dict(sorted(self.flips.items()))}
        self.path.write_text(json.dumps(doc, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")


# ---- the finds ----------------------------------------------------------------------------------------------------

def station_items(items: list[dict]) -> list[dict]:
    """An NPC line that is a place (a librarian, a barber) as an object item too, so it's judged as a station."""
    out = []
    for it in items:
        r = it["r"]
        if it["t"] == "u" and r.get("kind") in NOTABLE_STATIONS:
            r2 = dict(r, name=NOTABLE_STATIONS[r["kind"]].format(r.get("name") or ""))
            key = ("obj", r["kind"], it["cont"], it["key"][-1])
            if r["kind"] == "library":
                # (each librarian its own place: Stormwind's Royal Library has two 32 yards apart, Milton Sheaf and
                # Donyal Tovald; grouped as one, the find took the other's name and a spot between them, 2026-12-07)
                key += (r.get("id"),)
            out.append(dict(it, kind="object", key=key, r=r2))
    return out


def guide_npcs(subs: list[dict]) -> list[dict]:
    """The guides' NPCs our data misses (1.4.11, item 279: the addon's "g" records), one row per name and continent:
    {name, cont, kind ("seen" once a volunteer targeted or talked to it, else "far" or "missing"), id, x, y (the
    guide's point), nx, ny, nz, prec (its real spot, the most precise), map, sub, guide, count, uploads}. Listed for the
    NPC data to be filled in (a backfill from the server's world database for the ones never seen), never shipped:
    a seen one's spot ships from its own sighting ("n")."""
    rows: dict[tuple, dict] = {}
    for s in subs:
        for r in s["typed"].get("g", []):
            name = (r.get("name") or "").strip()
            if not name:
                continue
            k = (name.lower(), r.get("cont"))
            row = rows.setdefault(k, {"name": name, "cont": r.get("cont"), "kind": r.get("kind"), "id": None,
                                      "x": r.get("x"), "y": r.get("y"), "nx": None, "ny": None, "nz": None,
                                      "prec": None, "map": r.get("map"), "sub": r.get("sub"), "guide": r.get("guide"),
                                      "count": 0, "uploads": 0})
            row["count"] += r.get("n") or 1
            row["uploads"] += 1
            if r.get("id") and not row["id"]:
                row["id"] = r["id"]
            if r.get("nx") is not None and (row["prec"] is None or (r.get("prec") or 100) < row["prec"]):
                row.update(nx=r["nx"], ny=r.get("ny"), nz=r.get("nz"), prec=r.get("prec") or 100, kind="seen",
                           id=r.get("id") or row["id"])
            elif row["kind"] != "seen" and r.get("kind") == "far":
                row["kind"] = "far"
            for f in ("map", "sub", "guide"):
                if row[f] is None and r.get(f) is not None:
                    row[f] = r[f]
    order = {"missing": 0, "far": 1, "seen": 2}
    return sorted(rows.values(), key=lambda r: (order.get(r["kind"], 3), -r["count"], r["name"].lower()))


def _decide(row: dict, g: list[dict], shipped, maps: dict, approved: bool) -> dict:
    """One find: {cat: ship_npc|ship_station|held|look|listed|never|pending, why: [...], ident, payload}."""
    cont = g[0]["cont"]
    maps_seen = Counter(i["r"].get("map") for i in g if i["r"].get("map") is not None)
    mapid = maps_seen.most_common(1)[0][0] if maps_seen else None
    prec = min((i["r"].get("prec") or 100) for i in g)
    key0 = g[0]["key"]
    sub = row.get("subkind") or ""
    d = {"cont": cont, "map": mapid, "why": [], "payload": None}
    if key0[0] == "obj":
        d["ident"] = ["obj", key0[1]]
    elif key0[0] in ("npc", "kill"):
        d["ident"] = [key0[0], row["id"]]
    else:
        d["ident"] = [key0[0], key0[1]]
    if row["status"] != "accepted":
        return dict(d, cat="pending")
    if key0[0] == "obj" and (key0[1] in NEVER_KINDS or NEVER_NAME.search(row["name"] or "")):
        return dict(d, cat="never", why=["pins, herbs and ore are the players' own finds"])
    if row["kind"] in ("boss", "rare") or key0[0] == "kill":
        return dict(d, cat="look", why=[row["kind"] if row["kind"] in ("boss", "rare") else "boss"])
    me = any(i["me"] for i in g)
    outside = set().union(*(i["reporters"] for i in g if not i["me"])) if any(not i["me"] for i in g) else set()
    trust = None if me or len(outside) >= HOLD_BELOW else "only one outside reporter"
    side = None
    x, y, z = row["x"], row["y"], row["height"]
    if key0[0] == "npc":
        if VG.is_guard(row, g):
            # (1.4.16: a PvP guard of a faction ships its place, guard_places below; Kooki3z 2026-12-18)
            fg = (getattr(shipped, "npc_info", {}).get(row["id"]) or {}).get("fg") or next(
                (i["r"]["fg"] for i in g if i["r"].get("fg")), None)
            return VG.decide(d, row, g, shipped, fg, cont, mapid, level_of, approved)
        hostile = NEVER_FRIENDLY.get(row["id"]) or next((n for n in NEVER_FRIENDLY.values() if n == row["name"]), None)
        if hostile:
            return dict(d, cat="listed", why=[NEVER_FRIENDLY_WHY.format(hostile)])
        if camp_npc(row["id"], row["name"] or "", row.get("title") or ""):
            # (npcs.py leaves a player's camp NPC out of Data/Npcs.lua from every source: the Reagent Bot, a minion)
            return dict(d, cat="listed", why=["a camp NPC players put down (npcs.camp_npc)"])
        if row["why_new"] == "new height":
            return dict(d, cat="listed", why=["a height for a shipped spot"])
        reacts = [i["r"]["react"] for i in g if i["r"].get("react") is not None]
        if reacts and max(reacts) <= 3:
            # (WoW Forever's own enemies into Data/Mobs.lua, 1.4.8: volunteer_homes)
            # (the regular game's, hostile to their reporters: their spot for the enemy ground, Data/Hostile.lua's
            # circles at where WoW Forever has them; item 237)
            fg = (getattr(shipped, "npc_info", {}).get(row["id"]) or {}).get("fg")
            return VH.decide_mob(d, row, g, trust, cont, mapid, prec, maps, shipped, approved, name_problem,
                                 place_problem) or VH.decide_enemy_spot(d, row, trust, cont, mapid, prec, maps, shipped,
                                                                        approved, place_problem, fg)                 or dict(d, cat="listed", why=["enemy NPC (Data/Mobs.lua is the dump's)"])
        level = level_of(cont, mapid)
        if level is None:
            return dict(d, cat="listed", why=["not on a map the NPC data has"])
        new_id = row["why_new"] == "new id"
        if z is None:
            # (Data/Npcs.lua's spawns always carry a height, and the addon takes it as the NPC's (Nav.SpawnZ): a find
            # with none would have shipped as 0.0. It ships once a sighting with a height comes in, as a station does)
            return dict(d, cat="listed", why=["no height yet"])
        info = getattr(shipped, "npc_info", {}).get(row["id"]) or {}
        offers = bool(OFFERS.search(info.get("svc") or ""))
        if new_id and row["id"] < VD.CUSTOM_ID and not offers:
            # (the dump's ids: npcs.py ships every one with something to offer, the server snapshot the rest; one
            # not shipped is left out on purpose: a critter, a beast, townsfolk, a guard with nothing to offer)
            return dict(d, cat="listed", why=["a classic id the NPC data leaves out (critters, beasts, townsfolk)"])
        name = row["name"] if new_id else (shipped_name(shipped, row["id"]) or row["name"])
        if z is not None and not approved:
            off = floor_problem(level, x, y, z)
            if off:
                return dict(d, cat="listed", why=[off])
        ready = info_ready(info)
        waiting = new_id and NEW_NPCS_WAIT_FOR_INFO and not ready
        side = None
        if new_id:
            # (the NPC's own faction from its info when it came in, else the side its reporters' factions proved)
            side = (SIDE_OF.get(info.get("fg") or "") if ready else None) or proven_side(g, getattr(shipped, "factions", {}))
        why = [w for w in (trust, name_problem(name, new_id) if new_id else None,
                           "side not proven (no reporter of a known faction saw it friendly)"
                           if new_id and reacts and max(reacts) >= 5 and not side else None,
                           place_problem(cont, mapid, x, y, prec, maps, shipped),
                           "reaction unknown" if not reacts and new_id and not info.get("fg") else None,
                           "neutral (what it offers isn't known)" if reacts and max(reacts) == 4 and new_id
                           and not offers else None) if w]
        d["payload"] = {"id": row["id"], "name": name, "spawn": [level, x, y, z], "new_id": new_id,
                        **({"side": side or "B"} if new_id else {})}
        if new_id and ready:
            d["payload"].update(info_fields(info))
        if waiting:  # (never shipped on sightings alone, approved or not)
            return dict(d, cat="held", why=[WAITING_INFO] + why)
        if why and not approved:
            return dict(d, cat="held", why=why)
        return dict(d, cat="ship_npc", why=why)
    if key0[0] == "obj" and key0[1] in STATIONS:
        if level_of(cont, mapid) is None:  # (Zephras Isle's too since 1.4.8: Data/CraftStations.lua's per instance)
            return dict(d, cat="listed", why=["a station off the shipped maps"])
        if z is None:
            return dict(d, cat="listed", why=["no height yet"])
        mailbox = STATIONS[key0[1]] == "mailbox"
        if mailbox and prec > MAILBOX_PREC:
            return dict(d, cat="listed", why=["a mailbox only hovered (opened: its spot within reach)"])
        # (a mailbox down in Undercity: its height against the city's floors, not the ruins' ground over it; 2026-12-10,
        # its volunteers' heights were the surface's)
        off = floor_problem(level_of(cont, mapid) if mailbox else cont, x, y, z) if not approved else None
        if off:
            return dict(d, cat="listed", why=[off])
        if STATIONS[key0[1]] == "library":
            trust = "a new librarian (Kooki3z 2026-12-03: only the library books' two, craftstations.SEEDS)"
        why = [w for w in (trust, name_problem(row["name"], False),
                           place_problem(cont, mapid, x, y, prec, maps, shipped)) if w]
        d["payload"] = {"kind": STATIONS[key0[1]], "name": row["name"], "cont": cont, "x": x, "y": y, "z": z}
        if why and not approved:
            return dict(d, cat="held", why=why)
        return dict(d, cat="ship_station", why=why)
    # (portals and dungeons' ways in, 1.4.8: volunteer_homes)
    got = VH.decide_link(d, row, g, trust, maps, shipped, approved, name_problem, place_problem,
                         getattr(shipped, "entrances", {}), getattr(shipped, "transit", frozenset()))
    return got or dict(d, cat="listed", why=[f"no shipped home ({sub or row['kind']})"])


def info_ready(info: dict) -> bool:
    """Whether an NPC's info is enough to ship it as a new NPC: an "i" record's faction and services."""
    return bool(info.get("from_i") and info.get("fg") and info.get("svc"))


def info_fields(info: dict) -> dict:
    """A new NPC's Data/Npcs.lua fields from its info: sub (its title), svc, trainer (npcs.server_trainer_kind by the
    title), side (its faction: a neutral one both sides')."""
    from .npcs import server_trainer_kind
    sub = (info.get("title") or "").strip()
    svc = info.get("svc") or ""
    if "i" in svc and "innkeeper" not in sub.lower() and not info.get("bound"):
        svc = svc.replace("i", "")  # (as npcs.py: the innkeeper letter only on innkeepers)
    return {"sub": sub, "svc": svc, "trainer": server_trainer_kind(0x10 if "t" in svc else 0, sub),
            "side": SIDE_OF.get(info.get("fg") or "", "B")}


def gather_info(subs: list[dict], is_me) -> dict[int, dict]:
    """Every NPC's info from the submissions: the "i" records joined (volunteers.npc_info), the letters of its NPC
    lines' kinds added (U_KIND_SVC; a flight master's node from `ex`), with "trusted" (Kooki3z's own, or HOLD_BELOW
    reporters: a shipped NPC's letters are added only then) and "from_i" (an "i" record came in)."""
    recs, reporters, me = [], {}, {}
    for s in subs:
        for r in s["typed"].get("i", []):
            recs.append(r)
            reporters.setdefault(r["id"], set()).update(r.get("tags") or [s["who"]])
            me[r["id"]] = me.get(r["id"]) or is_me(s, r.get("tags") or [])
    info = VO.npc_info(recs)
    for v in info.values():
        v["from_i"] = True
        if "i" in (v.get("svc") or ""):
            v["bound"] = True  # (an innkeeper's binding seen in its window: CONFIRM_BINDER)
    for s in subs:
        for r in s["typed"].get("u", []):
            letter = U_KIND_SVC.get(r.get("kind"))
            if not letter or not isinstance(r.get("id"), int):
                continue
            v = info.setdefault(r["id"], {"id": r["id"], "svc": "", "qo": [], "qt": [], "tags": set(), "last": 0})
            got = set(v["svc"]) | {letter}
            v["svc"] = "".join(c for c in npcspots.SVC_ORDER if c in got)
            if letter == "i":
                v["bound"] = True
            if letter == "f" and r.get("ex") is not None:
                v.setdefault("node", r["ex"])
            reporters.setdefault(r["id"], set()).update(r.get("tags") or [s["who"]])
            me[r["id"]] = me.get(r["id"]) or is_me(s, r.get("tags") or [])
    for nid, v in info.items():
        v["reporters"] = len(reporters.get(nid, ()))
        v["trusted"] = bool(me.get(nid)) or v["reporters"] >= HOLD_BELOW
    return info


def gather_vendors(subs: list[dict], is_me) -> dict[int, list[int]]:
    """The vendors' stock ("v" records) per NPC id: the newest list, from Kooki3z's own or HOLD_BELOW reporters."""
    recs, reporters, me = [], {}, {}
    for s in subs:
        for r in s["typed"].get("v", []):
            recs.append(r)
            reporters.setdefault(r["id"], set()).update(r.get("tags") or [s["who"]])
            me[r["id"]] = me.get(r["id"]) or is_me(s, r.get("tags") or [])
    return {nid: items for nid, items in VO.vendor_lists(recs).items()
            if me.get(nid) or len(reporters.get(nid, ())) >= HOLD_BELOW}


def add_info_to_doc(doc: dict, info: dict, shipped_npcs: dict, vendors: dict) -> dict[str, int]:
    """The services shipped NPCs lack (trusted info only) and the vendors' stock into the volunteers' file's doc.
    {"services": NPCs given letters, "vendors": lists changed}."""
    out = {"services": 0, "vendors": 0}
    for nid, v in sorted(info.items()):
        n = shipped_npcs.get(nid)
        if not n or not v.get("trusted"):
            continue
        letters = v.get("svc") or ""
        if "i" in letters and not v.get("bound"):
            letters = letters.replace("i", "")
        missing = "".join(c for c in letters if c not in n["svc"])
        if not missing:
            continue
        e = doc["npcs"].setdefault(str(nid), {"name": n["name"], "spawns": []})
        have = set(e.get("svc") or "") | set(missing)
        new = "".join(c for c in npcspots.SVC_ORDER if c in have)
        if new != e.get("svc"):
            e["svc"] = new
            out["services"] += 1
    known = set(shipped_npcs) | {int(k) for k in doc["npcs"]}
    for nid, items in sorted(vendors.items()):
        if nid in known and doc.setdefault("vendors", {}).get(str(nid)) != items:
            doc["vendors"][str(nid)] = items
            out["vendors"] += 1
    return out


def write_vendors(addon: Path, volunteer_file: Path, log) -> str:
    """Data/VendorItems.lua again with the volunteers' stock (vendors.build, the dump's item names): "written",
    "unchanged", or why not (no dump here: `agps vendors --write` where it is)."""
    from . import vendors as VN
    from .hostile import DUMP
    from .paths import data_dir
    if not (data_dir() / DUMP).exists():
        return "the dump isn't here: run `agps vendors --write`"
    p = Path(addon) / "Data" / "VendorItems.lua"
    items, sells = VN.build(data_dir(), VN.shipped_npc_ids(Path(addon) / "Data" / "Npcs.lua"),
                            volunteer_file=volunteer_file)
    new = VN.lua_text(items, sells)
    if p.exists() and p.read_text(encoding="utf-8").replace("\r\n", "\n") == new:
        return "unchanged"
    p.write_text(new, encoding="utf-8", newline="\n")
    return "written"


def floor_problem(level: int, x: float, y: float, z: float) -> str | None:
    """Why a spot's height is off every floor the walk grids have round it (gridcheck.check_spawn, the shipped data's
    own check: test_grid_data_checks), else None. A volunteer's height is the player's (2026-12-05: Undercity's came in
    over 100 yd above its floors); one off the floors would send the route to the wrong floor. Listed till a sighting
    on a floor comes in."""
    from . import gridcheck as G
    bad = G.check_spawn(level, x, y, z)
    if not bad:
        return None
    return f"height off the walk grid's floors ({bad['kind']} by {abs(bad['dz']):.0f} yd, agps grid-check)"


def reporter_factions(items: list[dict], sides: dict[int, str]) -> dict[str, str]:
    """Each reporter's faction ("A" or "H") where their sightings of the shipped one-faction NPCs (`sides`: id ->
    Data/Npcs.lua's side) show it: friendly (5 and up) to one side's NPCs, hostile (2 and under) to the other's."""
    votes: dict[str, Counter] = {}
    for it in items:
        r = it["r"]
        side = sides.get(r.get("id")) if it["t"] in ("npc", "n", "u") else None
        react = r.get("react")
        if side not in ("A", "H") or react is None or 2 < react < 5:
            continue
        said = side if react >= 5 else ("H" if side == "A" else "A")
        for rep in it["reporters"]:
            votes.setdefault(rep, Counter())[said] += 1
    out = {}
    for rep, c in votes.items():
        n = c["A"] + c["H"]
        top, k = c.most_common(1)[0]
        if n >= FACTION_MIN and k >= FACTION_SHARE * n:
            out[rep] = top
    return out


def proven_side(g: list[dict], factions: dict[str, str]) -> str | None:
    """The side a new NPC ships with: "B" when reporters of both factions saw it friendly, "A" or "H" when only one
    faction's did (and none of that faction saw it hostile), else None (not proven: held)."""
    friendly, hostile = set(), set()
    for it in g:
        react = it["r"].get("react")
        if react is None:
            continue
        for rep in it["reporters"]:
            f = factions.get(rep)
            if f and react >= 5:
                friendly.add(f)
            elif f and react <= 3:
                hostile.add(f)
    if friendly >= {"A", "H"}:
        return "B"
    if len(friendly) == 1 and not friendly & hostile:
        return next(iter(friendly))
    return None


def _npc_sides(data: Path) -> dict[int, str]:
    p = Path(data) / "Npcs.lua"
    if not p.exists():
        return {}
    _, npcs = npcspots.parse_lua(p.read_text(encoding="utf-8").replace("\r\n", "\n"))
    return {i: n["side"] for i, n in npcs.items()}


def shipped_name(shipped, nid) -> str | None:
    return getattr(shipped, "names", {}).get(nid)


def _npc_names(data: Path) -> dict[int, str]:
    out = {}
    for name in ("Npcs.lua", "Mobs.lua"):
        p = Path(data) / name
        if p.exists():
            for ln in VD._packed(p.read_text(encoding="utf-8", errors="replace")):
                f = ln.split("|")
                if len(f) > 1 and f[0].isdigit():
                    out.setdefault(int(f[0]), f[1])
    return out


# ---- writing ------------------------------------------------------------------------------------------------------

def spot_in_doc(doc: dict, d: dict) -> bool:
    """Whether a ship_npc find's spot is in the volunteers' file already (add_to_doc would add nothing)."""
    p = d["payload"]
    lv, x, y, _z = p["spawn"]
    n = doc["npcs"].get(str(p["id"]))
    return bool(n) and any(s[0] == lv and math.hypot(s[1] - x, s[2] - y) <= npcspots.VOLUNTEER_SAME_YD
                           for s in n["spawns"])


_ROUTE_GAME = None


def route_problem(level: int, x: float, y: float, z: float | None, name: str = "") -> str | None:
    """Why the walk grids can't take a player to this spot, else None: worldcoverage.check_world, the walk
    test_world_coverage makes to every shipped stop (no floor at its height with one over it, no walk from the starts
    round it). A volunteer's height is the player's map ground outdoors (docs/volunteers.md), so under Booty Bay's,
    Menethil's or Ratchet's docks it is the sea bed: floor_problem passes it (it is on the terrain), and the grids'
    floor there is the dock over it (2026-12-06, PR #1154: 30 such spots shipped and turned CI red). The addon is loaded
    once a run, only when a new spot needs it."""
    from . import worldcoverage as WC
    if level not in WC.CONTS:
        return None
    global _ROUTE_GAME
    if _ROUTE_GAME is None:
        _ROUTE_GAME = WC._game()
    lua, ns = _ROUTE_GAME
    CG, WG = ns.CityGrid, ns.WorldGrid
    if CG.CityFor(level, x, y) or CG.GridCityAt(level, x, y) or WG.NotMeshed(level, x, y):
        return None  # (the city grids' stops are the coverage sweep's, as in test_world_coverage)
    row = WC.check_world(lua, ns, {"kind": "npc", "name": name, "cont": level, "x": round(x, 1), "y": round(y, 1),
                                   "z": None if z is None else round(z, 1)})
    if not WC.failed(row):
        return None
    kinds = ", ".join(sorted({i["kind"] for i in row.get("issues", [])}))
    return f"the walk grids don't reach it ({kinds}; agps world-grid coverage)"


def add_to_doc(doc: dict, d: dict) -> bool:
    """A shipped find into the volunteers' file's doc; False when it's in already."""
    p = d["payload"]
    if d["cat"] == "ship_npc":
        n = doc["npcs"].setdefault(str(p["id"]), {"name": p["name"], **({"side": p["side"]} if p.get("side") else {}),
                                                  "spawns": []})
        if p.get("new_id") and "sub" in p:  # (its info: kept with it, and newer info replaces it)
            n["new"] = True
            for k in ("sub", "svc", "trainer", "side"):
                n[k] = p[k]
        lv, x, y, z = p["spawn"]
        if any(s[0] == lv and math.hypot(s[1] - x, s[2] - y) <= npcspots.VOLUNTEER_SAME_YD for s in n["spawns"]):
            return False
        n["spawns"].append([lv, x, y, z])
        return True
    if any(s["kind"] == p["kind"] and s["cont"] == p["cont"] and math.hypot(s["x"] - p["x"], s["y"] - p["y"])
           <= STATION_SAME_YD for s in doc["stations"]):
        return False
    doc["stations"].append({k: p[k] for k in ("kind", "name", "cont", "x", "y", "z")})
    return True


def write_npcs(addon: Path, doc: dict) -> bool:
    """Data/Npcs.lua with the volunteers' NPCs (npcspots.add_volunteer_npcs, npcs.lua_text); whether it changed."""
    p = Path(addon) / "Data" / "Npcs.lua"
    old = p.read_text(encoding="utf-8").replace("\r\n", "\n")
    _, npcs = npcspots.parse_lua(old)
    npcspots.add_volunteer_npcs(npcs, doc)
    new = lua_text(npcs)
    if new == old:
        return False
    p.write_text(new, encoding="utf-8", newline="\n")
    return True


def mark_failed_checks(state_dir: Path, keys_why: dict[str, str]) -> list[str]:
    """Mark finds (review_state.json's keys) that fail a shipped-data test (the grids' walk to every stop, a town's
    walls): the review lists them, with `why`, instead of shipping them, till Kooki3z approves one. The keys not
    found."""
    state = State(Path(state_dir) / STATE_FILE)
    missing = []
    for k, why in keys_why.items():
        if k in state.finds:
            state.finds[k]["failed_check"] = why
        else:
            missing.append(k)
    state.save()
    return missing


def failed_nearby(finds: dict, key: str, ident: list, cont, x, y) -> str | None:
    """A failed check on another, unapproved find of this NPC within FAILED_NEAR_YD of (x, y): its why, else None."""
    if not ident or ident[0] != "npc" or x is None:
        return None
    best, bd = None, math.inf
    for k, e in finds.items():
        if k == key or not e.get("failed_check") or e.get("approved") or e.get("ident") != ident \
                or e.get("cont") != cont or e.get("x") is None:
            continue
        dist = math.hypot(e["x"] - x, e["y"] - y)
        if dist <= FAILED_NEAR_YD and dist < bd:
            best, bd = e["failed_check"], dist
    return best


def write_roam(addon: Path) -> bool:
    """Data/NpcRoam.lua for the NPCs Data/Npcs.lua now ships (npc_roam.lua_text, `agps npc-roam --write`); whether it
    changed. Data/VendorItems.lua needs the dump (`agps vendors --write`), not here."""
    from . import npc_roam as NR
    p = Path(addon) / "Data" / "NpcRoam.lua"
    old = p.read_text(encoding="utf-8").replace("\r\n", "\n") if p.exists() else ""
    new = NR.lua_text(NR.read_snapshot(), NR.shipped_ids(Path(addon)))
    if new == old:
        return False
    p.write_text(new, encoding="utf-8", newline="\n")
    return True


def write_stations(addon: Path, volunteer_file: Path, tsv: Path, log) -> bool:
    """Data/CraftStations.lua from its generator (craftstations.write: the server's, the seeds, the volunteers');
    whether it changed."""
    p = Path(addon) / "Data" / CS.FILE
    old = p.read_text(encoding="utf-8").replace("\r\n", "\n") if p.exists() else ""
    CS.write(tsv, Path(addon), log=lambda *_: None, volunteer_file=volunteer_file)
    return p.read_text(encoding="utf-8") != old


_BULLET = re.compile(r"^- Search knows .* found by data volunteers\.$", re.M)


def _plural(n: int, one: str, many: str) -> str:
    return f"{n} more {one if n == 1 else many}"


def bullet_text(npcs: int, spots: int, places: int) -> str:
    parts = [p for n, p in ((npcs, _plural(npcs, "NPC", "NPCs")), (spots, _plural(spots, "spot of a known NPC",
                                                                                       "spots of known NPCs")),
                            (places, _plural(places, "place", "places"))) if n]
    text = parts[0] if len(parts) == 1 else ", ".join(parts[:-1]) + " and " + parts[-1]
    return f"- Search knows {text} found by data volunteers."


def changelog(path: Path, npcs: int, spots: int, places: int) -> str | None:
    """The release in progress' bullet, its counts added to the ones there; the bullet, or None (no release in
    progress)."""
    p = Path(path)
    text = p.read_text(encoding="utf-8").replace("\r\n", "\n")
    m = re.search(r"^## [^\n]*\(in progress\)\n", text, re.M)
    if not m:
        return None
    end = text.find("\n## ", m.end())
    end = len(text) if end < 0 else end + 1
    sec = text[m.end():end]
    old = _BULLET.search(sec)
    if old:
        line = old.group(0)
        def count(pat):
            got = re.search(pat, line)
            return int(got.group(1)) if got else 0
        npcs += count(r"(\d+) more NPCs?\b(?! spot)")
        spots += count(r"(\d+) more spots? of (?:a )?known NPCs?")
        places += count(r"(\d+) more places?\b")
        bullet = bullet_text(npcs, spots, places)
        sec = sec.replace(line, bullet, 1)
    else:
        bullet = bullet_text(npcs, spots, places)
        a = re.search(r"^### Added\n\n", sec, re.M)
        if a:
            sec = sec[:a.end()] + bullet + "\n" + sec[a.end():]
        else:
            sec = "\n### Added\n\n" + bullet + "\n" + (sec if sec.startswith("\n") else "\n" + sec)
    p.write_text(text[:m.end()] + sec + text[end:], encoding="utf-8", newline="\n")
    return bullet


# ---- the review ---------------------------------------------------------------------------------------------------

def _where(row: dict) -> str:
    zone = row.get("zone") or ""
    sub = row.get("subzone")
    at = f"{row['x']}, {row['y']}" if row.get("x") is not None else "no spot"
    return f"{zone}{' / ' + sub if sub and sub != zone else ''} ({at})"


def review(cache: Path, out: Path | None = None, *, addon: Path = ADDON_DIR, state_dir: Path | None = None,
           volunteer_file: Path | None = None, changelog_file: Path | None = None, tsv: Path | None = None,
           homes_file: Path | None = None,
           need: int | None = None, me_installs=(), me_subs=(), me_tags=(), approve=(), reject=(),
           dry_run: bool = False, file_issues: bool = True, filer=None, s3: str = "not asked",
           today: str | None = None, log=print) -> dict:
    """The review of the cached submissions; its result (counts, the finds by category, the summary's text)."""
    need = VO.MIN_REPORTERS if need is None else need
    today = today or dt.datetime.now(dt.timezone.utc).date().isoformat()
    cache = Path(cache)
    state_dir = Path(state_dir) if state_dir else cache.parent
    volunteer_file = Path(volunteer_file) if volunteer_file else npcspots.VOLUNTEER_FILE
    changelog_file = Path(changelog_file) if changelog_file else REPO / "CHANGELOG.md"
    addon = Path(addon)
    data = addon / "Data"
    state = State(state_dir / STATE_FILE)
    notes = []
    for k in approve:
        if k in state.finds:
            state.finds[k]["approved"], state.finds[k]["rejected"] = True, False
        else:
            notes.append(f"--approve {k}: no such find")
    for k in reject:
        if k in state.finds:
            state.finds[k]["rejected"], state.finds[k]["approved"] = True, False
        else:
            notes.append(f"--reject {k}: no such find")

    subs = VD.load(cache)
    mine, is_me = VD.me_matcher(subs, me_installs, me_subs, me_tags)
    shipped = VD.Shipped(data)
    shipped.names = _npc_names(data)
    shipped.npc_info = gather_info(subs, is_me)  # (1.4.8: the "i" records, the NPC lines' kinds)
    vendor_stock = gather_vendors(subs, is_me)
    maps = map_bounds(data)
    items = VD._items(subs, is_me)
    items += station_items(items)
    shipped.entrances = VH.instance_entrances(data)  # (the dungeons' ways in: volunteer_homes.decide_link)
    shipped.transit = VH.transit_maps(data)  # (the Deeprun Tram's map: never a new dungeon, 1.4.13)
    shipped.factions = reporter_factions(items, _npc_sides(data))  # (a new NPC's side: proven_side)
    shipped.guard_circles, shipped.guard_ids = VG.hostile_guards(data)  # (the guards we ship: volunteer_guards)
    known_groups: list[list[dict]] = []  # (1.4.7: the regular game's NPCs we don't ship: known, skipped)
    pairs = VD.find_groups(items, shipped, need, known_groups)

    doc = npcspots.load_volunteers(volunteer_file)
    # (beside the volunteers' file: overrides/volunteer_homes.json, VH.HOMES_FILE, for the real one)
    homes_file = Path(homes_file) if homes_file else volunteer_file.parent / VH.HOMES_FILE.name
    hdoc = VH.load(homes_file)
    # (the caves' ways in, 1.4.16: volunteer_caves)
    shipped.caves = VC.shipped_caves(data)
    shipped.cave_ways = VC.known_ways(shipped.caves, hdoc)
    doc_before = json.dumps(doc, sort_keys=True)
    finds = []
    seen_keys = set()

    def flight(row, g):  # (a flight master's node the client lacks, volunteer_homes)
        def decide(_row, _g, _shipped, _maps, ok):
            me = any(i["me"] for i in g)
            outside = set().union(*(i["reporters"] for i in g if not i["me"])) if not all(i["me"] for i in g) else set()
            trust = None if me or len(outside) >= HOLD_BELOW else "only one outside reporter"
            return VH.decide_flight(row, g, trust, maps, shipped, ok, name_problem, place_problem)
        return decide

    def cave(row, g):  # (a cave's way in, volunteer_caves)
        def decide(_row, _g, _shipped, _maps, ok):
            me = any(i["me"] for i in g)
            outside = set().union(*(i["reporters"] for i in g if not i["me"])) if not all(i["me"] for i in g) else set()
            trust = None if me or len(outside) >= HOLD_BELOW else "only one outside reporter"
            return VC.decide(row, g, trust, maps, shipped, ok, place_problem)
        return decide

    todo = [(row, g, _decide) for row, g in pairs]
    todo += [(row, g, flight(row, g)) for row, g in VH.flight_finds(items, data, shipped, need)]
    todo += [(row, g, cave(row, g)) for row, g in VC.cave_finds(VD._items(subs, is_me, caves=True), shipped, need)]
    for row, g, decide in todo:
        d0 = decide(row, g, shipped, maps, False)
        key, before = state.key_for(state.finds, d0["ident"], d0["cont"], row["x"], row["y"], VO.CLUSTER_YD)
        if key in seen_keys:  # (two finds this run near one recorded: the second its own)
            key, before = state.key_for({k: v for k, v in state.finds.items() if k not in seen_keys}, d0["ident"],
                                        d0["cont"], row["x"], row["y"], VO.CLUSTER_YD)
            if key in seen_keys:
                key += "+"
                before = False
        seen_keys.add(key)
        e = state.finds.get(key, {})
        d = d0
        if e.get("approved") and d0["cat"] == "held":
            d = decide(row, g, shipped, maps, True)
        if e.get("rejected") and (d0["cat"] == "held" or d0["cat"].startswith("ship_")):
            d = dict(d0, cat="rejected", why=["rejected by Kooki3z"])
        elif e.get("failed_check") and (d["cat"] in ("ship_npc", "ship_station") or d["cat"] in VH.SHIP) \
                and not e.get("approved"):
            # (a spot the shipped data's route tests can't walk to: listed till a better sighting moves it; set by
            # mark_failed_checks, 2026-12-05's first roll-in, or by route_problem below. An enemy's camp or enemy
            # ground too, 1.4.13: the 12-11..12-14 daily PRs went red on routes bent round new ones and never merged)
            d = dict(d0, cat="listed", why=[e["failed_check"]])
        elif d["cat"] == "ship_npc" and not e.get("approved") and \
                (near := failed_nearby(state.finds, key, d0["ident"], d0["cont"], row["x"], row["y"])):
            # (a spot drifted off a marked one of the same NPC: FAILED_NEAR_YD; not marked itself)
            d = dict(d0, cat="listed", why=[f"near a failed spot: {near}"])
        elif d["cat"] == "ship_npc" and not e.get("approved") and not dry_run and not spot_in_doc(doc, d):
            # (a new spot the walk grids can't take a player to: the world-coverage test would fail on it,
            # PR #1154; marked, so later runs list it without walking it again)
            lv, x, y, z = d["payload"]["spawn"]
            why = route_problem(lv, x, y, z, d["payload"].get("name") or row.get("name") or "")
            if why:
                e = dict(e, failed_check=why)
                d = dict(d0, cat="listed", why=[why])
        if d["map"] in shipped.map_names and row.get("zone") in VD.CONTINENTS.values():
            row["zone"] = shipped.map_names[d["map"]]  # (no zone from Data/Zones.lua there: its map's name)
        d.update(key=key, before=before, prior=e.get("status"), row=row)
        finds.append(d)
        state.finds[key] = {"ident": d["ident"], "cont": d["cont"], "x": row["x"], "y": row["y"],
                            "name": row["name"], "kind": row["kind"], "status": d["cat"], "why": d["why"],
                            "first": e.get("first", today), "last": today,
                            **({"approved": True} if e.get("approved") else {}),
                            **({"rejected": True} if e.get("rejected") else {}),
                            **({"failed_check": e["failed_check"]} if e.get("failed_check") else {})}

    # the guards that count, by place (1.4.16): covered ones listed, ones short of the ship rule held
    for d in finds:
        if d["cat"] == "ship_guard" and state.finds[d["key"]].get("approved"):
            d["payload"]["me"] = True  # (one Kooki3z approved: its place is trusted, as his own sighting)
    VG.guard_places(finds, shipped.guard_circles, HOLD_BELOW, hdoc)
    for d in finds:
        if d.get("guard"):
            state.finds[d["key"]].update(status=d["cat"], why=d["why"])

    # ship
    shipped_now = {"npcs": 0, "spots": 0, "places": 0}
    homes_now = {"mobs": 0, "portals": 0, "entrances": 0, "flights": 0, "enemy_spots": 0,
                 "caves": 0, "guards": 0}  # (volunteer_homes; the caves' ways in, volunteer_caves)
    for d in finds:
        if d["cat"] in ("ship_npc", "ship_station") and add_to_doc(doc, d):
            d["new_in_data"] = True
            if d["cat"] == "ship_station":
                shipped_now["places"] += 1
            elif d["payload"]["new_id"] and len(doc["npcs"][str(d["payload"]["id"])]["spawns"]) == 1:
                shipped_now["npcs"] += 1
            else:
                shipped_now["spots"] += 1
        elif d["cat"] in VH.SHIP and VH.add_to_doc(hdoc, d):
            d["new_in_data"] = True
            homes_now[VH.COUNT_KEY[d["cat"]]] += 1
    # the services shipped NPCs lack, the vendors' stock (1.4.8)
    npcs_lua = Path(data) / "Npcs.lua"
    shipped_npcs = npcspots.parse_lua(npcs_lua.read_text(encoding="utf-8").replace("\r\n", "\n"))[1] \
        if npcs_lua.exists() else {}
    added = add_info_to_doc(doc, shipped.npc_info, shipped_npcs, vendor_stock)
    changed = []
    bullet = None
    vendors_note = None
    if not dry_run:
        if json.dumps(doc, sort_keys=True) != doc_before:  # (finds shipped, info filled in, letters, stock)
            npcspots.save_volunteers(doc, volunteer_file)
            if volunteer_file.exists():
                changed.append("overrides/volunteer_finds.json")
        if write_npcs(addon, doc):
            changed.append("addon/AzerothGPS/Data/Npcs.lua")
        if shipped_now["places"] and write_stations(addon, volunteer_file, tsv or CS.TSV, log):
            changed.append("addon/AzerothGPS/Data/CraftStations.lua")
        if added["vendors"] or shipped_now["npcs"]:
            vendors_note = write_vendors(addon, volunteer_file, log)
            if vendors_note == "written":
                changed.append("addon/AzerothGPS/Data/VendorItems.lua")
        if any(shipped_now.values()):
            bullet = changelog(changelog_file, **shipped_now)
            if bullet:
                changed.append("CHANGELOG.md")
        if any(homes_now.values()):
            VH.save(hdoc, homes_file)
            changed.append("overrides/volunteer_homes.json")
            homes_bullet = VH.changelog(changelog_file, homes_now)
            if homes_bullet and "CHANGELOG.md" not in changed:
                changed.append("CHANGELOG.md")
            bullet = "\n".join(b for b in (bullet, homes_bullet) if b) or None
        if VH.write_mobs(addon, hdoc):
            changed.append("addon/AzerothGPS/Data/Mobs.lua")
            # (the enemy areas the walks weigh with the new camps, 1.4.17; from the dump too, so only where it is)
            got = MA.refresh(addon)
            if got:
                changed.append("addon/AzerothGPS/Data/" + MA.FILE_NAME)
            elif got is None:
                log("enemies shipped: run `agps mobs --write` where the dump is for Data/" + MA.FILE_NAME)
        # (an elite shipped: Data/Elites.lua's areas with it, 1.4.13; built from the dump, so only where it is: else
        # the next `agps mobs --write` takes it from overrides/volunteer_homes.json)
        if any(d["cat"] == "ship_mob" and d.get("new_in_data") and d["payload"]["rank"] in ELITE_RANKS
               for d in finds):
            got = refresh_elites(addon, hdoc)
            if got:
                changed.append("addon/AzerothGPS/Data/Elites.lua")
            elif got is None:
                log("an elite shipped: run `agps mobs --write` where the dump is for Data/Elites.lua")
        if VH.write_places(addon, hdoc):
            changed.append("addon/AzerothGPS/Data/" + VH.PLACES_FILE)
        if VG.write_guards(addon, hdoc):
            changed.append("addon/AzerothGPS/Data/" + VG.GUARDS_FILE)
        # (the new ids' roam, else a client keeps sending sightings about their spots: npc_roam.shipped_ids reads
        # Npcs.lua and Mobs.lua, so a homes-only run's new enemies need it too: #1124)
        if any(f in changed for f in ("addon/AzerothGPS/Data/Npcs.lua", "addon/AzerothGPS/Data/Mobs.lua")) \
                and write_roam(addon):
            changed.append("addon/AzerothGPS/Data/NpcRoam.lua")

    # flips
    flip_rows = VD.flips(items, shipped, need)
    for f in flip_rows:
        ident = ["flip", f.get("map"), f.get("zone") or ""]
        key, before = state.key_for(state.flips, ident, f["continent"], f["x"], f["y"], VO.FLIP_GROUP_YD)
        e = state.flips.get(key, {})
        f["key"], f["before"] = key, before
        state.flips[key] = {"ident": ident, "cont": f["continent"], "x": f["x"], "y": f["y"],
                            "first": e.get("first", today), "last": today}

    # problem reports
    paths = [str(p) for p in sorted(cache.rglob("*.json"))]
    filed_path = state_dir / FILED_FILE
    do_file = file_issues and not dry_run
    filer = filer or VO.file_reports
    new_reports = filer(paths, filed_path, do_file, log=log) if paths else []
    filed = json.loads(filed_path.read_text(encoding="utf-8")) if filed_path.exists() else {}
    issues = [filed[r["key"]] for r in new_reports if r["key"] in filed]

    if not dry_run:
        state.save()
        # (each upload this run read, for `volunteers prune-bucket`: only a finished review's go out of the bucket)
        from .collect_prune import mark_reviewed
        mark_reviewed(cache, state_dir, today)

    res = {"today": today, "dry_run": dry_run, "submissions": len(subs), "records": len(items), "s3": s3,
           "need": need, "finds": finds, "flips": flip_rows, "known": len(known_groups),
           "known_records": sum(len(g) for g in known_groups), "reports": new_reports, "issues": issues,
           "shipped": shipped_now, "shipped_homes": homes_now, "changed": changed, "bullet": bullet, "notes": notes,
           "added": added, "vendors_note": vendors_note, "guide_npcs": guide_npcs(subs)}
    res["text"] = summary(res)
    if out:
        Path(out).parent.mkdir(parents=True, exist_ok=True)
        Path(out).write_text(res["text"], encoding="utf-8")
    log(f"{len(subs)} submissions: " + ", ".join(f"{k} {v}" for k, v in counts(finds).items())
        + f"; known, skipped {len(known_groups)} ({res['known_records']} records)"
        + f"; {len(flip_rows)} flip places, {len(new_reports)} new reports"
        + (" (dry run: nothing written)" if dry_run else f"; changed: {', '.join(changed) or 'nothing'}"))
    return res


MAX_LINES = 40  # (a section's list in the summary; the rest counted)


def _capped(lines: list[str], what: str) -> list[str]:
    if len(lines) <= MAX_LINES:
        return lines
    return lines[:MAX_LINES] + [f"- ... and {len(lines) - MAX_LINES} more {what}"]


CATS = (("ship_npc", "NPCs shipped"), ("ship_station", "places shipped"), *VH.CATS, ("held", "held for Kooki3z"),
        ("look", "rares and bosses (a look)"), ("listed", "listed, not shipped"), ("never", "never shipped"),
        ("rejected", "rejected"), ("pending", "pending (too few reporters)"))


def counts(finds: list[dict]) -> dict[str, int]:
    c = Counter(d["cat"] for d in finds)
    return {name: c.get(cat, 0) for cat, name in CATS}


def summary(res: dict) -> str:
    finds = res["finds"]
    dry = res["dry_run"]
    L = [f"# Data volunteers' review, {res['today']}", ""]
    if dry:
        L += ["Dry run: nothing was written (Data/, the volunteers' file, CHANGELOG, the state, issues).", ""]
    L += [f"{res['submissions']} submissions, {res['records']} records; S3: {res['s3']}; accepted at "
          f"{res['need']}+ reporters.", "", "## Counts", "", "| | new today | all |", "|---|---|---|"]
    for cat, name in CATS:
        all_ = sum(d["cat"] == cat for d in finds)
        new = sum(d["cat"] == cat and not d["before"] for d in finds)
        L.append(f"| {name} | {new} | {all_} |")
    L.append(f"| possible floor issues | {sum(not f['before'] for f in res['flips'])} | {len(res['flips'])} |")
    L.append(f"| new problem reports | {len(res['reports'])} | |")
    if "known" in res:
        L.append(f"| known, skipped (the regular game's NPCs we don't ship; {res['known_records']} records) | "
                 f"| {res['known']} |")
    L.append("")

    ships = [d for d in finds if d["cat"].startswith("ship_") and d.get("new_in_data")]
    L += ["## " + ("Would ship" if dry else "Shipped"), ""]
    if ships:
        lines = []
        for d in ships:
            r, p = d["row"], d["payload"]
            if d["cat"] == "ship_npc":
                what = f"NPC {p['name']} ({p['id']}, {'new' if p['new_id'] else 'one more spot'})"
            elif d["cat"] in VH.SHIP:
                what = VH.describe(d)
            else:
                what = f"{p['kind']} \"{p['name']}\""
            lines.append(f"- {what}: {_where(r)}" + (" (approved)" if d["why"] else ""))
        L += _capped(lines, "(overrides/volunteer_finds.json has them all)")
    else:
        L.append("Nothing new.")
    added = res.get("added") or {}
    if added.get("services") or added.get("vendors"):
        L += ["", f"NPC info: {added.get('services', 0)} shipped NPCs given services they lacked; "
                  f"{added.get('vendors', 0)} vendors' stock" + (f" (VendorItems.lua: {res['vendors_note']})"
                                                                 if res.get("vendors_note") else "") + "."]
    if res.get("bullet"):
        L += [""] + [f"CHANGELOG: `{b[2:]}`" for b in res["bullet"].split("\n")]
    L.append("")

    held = [d for d in finds if d["cat"] == "held"]
    new_held = [d for d in held if not d["before"] or d["prior"] != "held"]
    L += ["## Held for Kooki3z", ""]
    if new_held:
        lines = []
        for d in sorted(new_held, key=lambda d: (d["why"], d["key"])):
            r = d["row"]
            what = f"NPC {r['name']} ({r['id']})" if d["ident"][0] == "npc" else f"{r.get('subkind')} \"{r['name']}\""
            lines.append(f"- `{d['key']}` {what}, {_where(r)}: {'; '.join(d['why'])}")
        by = Counter("; ".join(d["why"]) for d in new_held)
        L += ["By reason: " + ", ".join(f"{w} {n}" for w, n in by.most_common()) + ".", ""]
        L += _capped(lines, "(review_state.json, status \"held\")")
        L += ["", "Ship one with `agps volunteers review --approve KEY`, or keep it out with `--reject KEY`."]
    else:
        L.append("Nothing new.")
    older = len(held) - len(new_held)
    if older:
        L += ["", f"Still held from earlier days: {older} (`review_state.json`, status \"held\")."]
    L.append("")

    look = [d for d in finds if d["cat"] == "look" and not d["before"]]
    if look:
        L += ["## Rares and bosses (no shipped home: for a look)", ""]
        for d in look:
            r = d["row"]
            L.append(f"- {r['kind']} {r['name']} ({r['id']}), {_where(r)}"
                     + (f", level {r['level']}" if r.get("level") else ""))
        L.append("")

    listed = [d for d in finds if d["cat"] == "listed"]
    if listed:
        L += ["## Listed, not shipped", ""]
        for why, n in sorted(Counter(d["why"][0] for d in listed).items()):
            L.append(f"- {why}: {n}")
        L.append("")
    L += VG.summary_lines(finds, dry)

    never = [d for d in finds if d["cat"] == "never"]
    L += ["## Never shipped", "", f"Pins, herbs and ore: {len(never)} seen, none written (Data/Pins.lua stays empty).",
          ""]

    new_flips = [f for f in res["flips"] if not f["before"]]
    L += ["## Possible floor issues (route flips)", ""]
    if new_flips:
        for f in new_flips:
            where = f["zone"] + (f" / {f['subzone']}" if f.get("subzone") and f["subzone"] != f["zone"] else "")
            L.append(f"- {where} (map {f.get('map')}, {f['x']}, {f['y']}): floor {f['floor_before']} -> "
                     f"{f['floor_after']} ({f['floors']}), {f['count']}x by {f['reporters']}"
                     + (f", {f['rebuilt']} rebuilt" if f.get("rebuilt") else ""))
    else:
        L.append("Nothing new.")
    if len(res["flips"]) > len(new_flips):
        L += ["", f"Seen before: {len(res['flips']) - len(new_flips)}."]
    L.append("")

    gn = res.get("guide_npcs") or []
    L += ["## Guide NPCs our data misses", ""]
    if gn:
        L.append("Guide steps that named an NPC our data has nowhere near (missing) or farther off (far); seen: a "
                 "volunteer then targeted or talked to it. Fill these in (a backfill from the server's world database "
                 "for the missing ones).")
        L.append("")
        for g in gn:
            where = f"{g['cont']}, {g['x']:.1f}, {g['y']:.1f}" + (f", {g['sub']}" if g.get("sub") else "")
            real = (f"; seen at {g['nx']:.1f}, {g['ny']:.1f} (within {g['prec']} yd)"
                    if g.get("nx") is not None and g.get("ny") is not None else "")
            ident = f" ({g['id']})" if g.get("id") else ""
            L.append(f"- {g['kind']}: {g['name']}{ident}, guide point {where}{real}, {g['count']}x in "
                     f"{g['uploads']} upload(s)")
    else:
        L.append("Nothing new.")
    L.append("")

    L += ["## Problem reports", ""]
    if res["reports"]:
        by = Counter(VO.KIND_TITLES.get(r["kind"], r["kind"]) for r in res["reports"])
        L.append(f"{len(res['reports'])} new: " + ", ".join(f"{k} {n}" for k, n in sorted(by.items())) + ".")
        if res["issues"]:
            L.append("Filed: " + ", ".join(res["issues"]))
        elif dry:
            L.append("Not filed (dry run).")
    else:
        L.append("Nothing new.")
    if res["notes"]:
        L += ["", "## Notes", ""] + [f"- {n}" for n in res["notes"]]
    return "\n".join(L).rstrip() + "\n"


def run(cache: str, out: str | None, *, do_sync: bool = True, need: int | None = None, me_installs=(), me_tags=(),
        approve=(), reject=(), dry_run: bool = False, file_issues: bool = True, state_dir: str | None = None,
        log=print) -> dict:
    """The CLI's: sync, then review with Kooki3z's own installs (his Collector's files, read only)."""
    cache_p = Path(cache)
    cache_p.mkdir(parents=True, exist_ok=True)
    s3 = VD.sync(cache_p, log) if do_sync else "skipped"
    installs, sent = VD.me_from_collector(VD.collector_dir())
    return review(cache_p, Path(out) if out else None, state_dir=Path(state_dir) if state_dir else None, need=need,
                  me_installs=installs | set(me_installs), me_subs=sent, me_tags=me_tags, approve=approve,
                  reject=reject, dry_run=dry_run, file_issues=file_issues, s3=s3, log=log)
