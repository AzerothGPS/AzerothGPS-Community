"""Crafting stations for the search (`agps craft-stations`, 1.4.5, item 178, Kooki3z 2026-12-01: "If possible, add
locations of cooking fires, anvils, etc to the search database for professions").

From data/craft_stations.tsv: the game server's world database: its game objects of type 8 (SPELL_FOCUS) whose focus is a
profession's (SpellFocusObject: 1 Anvil, 3 Forge, 4 Cooking Fire, 883 Moonwell) on the two continents, with their
heights (an export: guid, id, name, focus, map, position_x, position_y, position_z, PhaseId, PhaseGroup, spawntimesecs,
ev). Left out: a game event's (seasonal), a phase's, and the same kind again within MERGE_YD. Writes
Data/CraftStations.lua: per continent one string of "kind,name index,x,y,z;" (x, y AzerothGPS's: the DB's
position_x, position_y), the objects' names once.

1.4.6 (Kooki3z 2026-12-03: "find libraries too. look up other things added in wow forever like this to track
locations of for search database"): libraries (l), barbers (b) and guild vaults (g) too. The server's world database
has none of WoW Forever's: SEEDS (the library books' two librarians, the game's Library spell focus 2309 beside them) and the data volunteers' accepted finds (`--volunteers REPORT`, an `agps volunteers
import --out` report: volunteer_rows).

1.4.11 (item 273, Kooki3z 2026-12-10: "add mailbox locations"): mailboxes (p), for the search ("mailbox", the nearest
mailbox) and their own map layer. The seed is data/mailboxes.tsv: the game server's world database's mailboxes (game
objects of type 19, MAILBOX_SQL) kept only where the data volunteers saw a mailbox too (verify_mailboxes: within
MAILBOX_SEEN_YD of one), so a spot the server has and WoW Forever hasn't never ships; their heights the server's (a
volunteer's is the ground's, not an upstairs floor's). The rest come from the volunteers' finds the daily review ships
(volunteer_review: a mailbox opened, never one only hovered)."""

from __future__ import annotations

import csv
import json
from pathlib import Path

KINDS = {1: "anvil", 3: "forge", 4: "cooking fire", 883: "moonwell", 2309: "library"}
CODES = {"anvil": "a", "forge": "f", "cooking fire": "c", "moonwell": "m", "library": "l", "barber": "b",
         "guild vault": "g", "mailbox": "p"}
MERGE_YD = 4.0
FILE = "CraftStations.lua"
TSV = Path(__file__).parent / "data" / "craft_stations.tsv"
MAILBOX_TSV = Path(__file__).parent / "data" / "mailboxes.tsv"
# (read-only, on the server's world database: its mailboxes with their heights, TSV's columns less `focus`)
MAILBOX_SQL = ("SELECT g.guid, g.id, t.name, g.map, g.position_x, g.position_y, g.position_z, g.PhaseId, g.PhaseGroup, "
               "g.spawntimesecs, IFNULL(e.eventEntry, 0) AS ev FROM gameobject g JOIN gameobject_template t "
               "ON t.entry = g.id LEFT JOIN game_event_gameobject e ON e.guid = g.guid WHERE t.type = 19 "
               "ORDER BY g.map, g.position_x")
MAILBOX_SEEN_YD = 15.0  # (a volunteer's mailbox this near a server's: the same one, so WoW Forever has it)
# The places the server lacks (x, y, z as AzerothGPS's on continent 0). WoW Forever's library books are turned in to
# Owen Thadd (Undercity's Magic Quarter, 74, 33: where a volunteer saw him, at the shipped Oran Snakewrithe's floor
# beside him) and Garion Wendell (the top of Stormwind's Wizard's Sanctum, 49, 86: where the shipped Archmage Malin
# stands up there, till a volunteer's sighting says better). Only these two (Kooki3z 2026-12-03): never the capitals'
# old libraries, and never the library books themselves (each a player's own find, as herbs and ore).
SEEDS = [
    {"kind": "library", "name": "Owen Thadd (library books)", "cont": 0, "x": 1666.7, "y": 170.1, "z": -62.0},
    {"kind": "library", "name": "Garion Wendell (library books)", "cont": 0, "x": -9009.0, "y": 845.4, "z": 105.9},
]
# The volunteers' kinds that go into the search: an object's or an NPC line's kind, and the search's.
VOLUNTEER_KINDS = {"library": "library", "barber": "barber", "guildvault": "guild vault"}


def load(tsv: Path) -> list[dict]:
    out = []
    with open(tsv, encoding="utf-8", errors="replace") as f:
        for r in csv.DictReader(f, delimiter="\t"):
            try:
                focus, cont = int(r["focus"]), int(r["map"])
            except (KeyError, ValueError):
                continue
            kind = KINDS.get(focus)
            if not kind or cont not in (0, 1):
                continue
            if r.get("ev", "0") != "0" or r.get("PhaseId", "0") != "0" or r.get("PhaseGroup", "0") != "0":
                continue
            out.append({"kind": kind, "name": r["name"].strip(), "cont": cont, "x": float(r["position_x"]),
                        "y": float(r["position_y"]), "z": float(r["position_z"])})
    return out


def server_mailboxes(tsv: Path) -> list[dict]:
    """MAILBOX_SQL's output (tab-separated, its header first) as rows: the mailboxes on the two continents, not a game
    event's or a phase's."""
    out = []
    with open(tsv, encoding="utf-8", errors="replace") as f:
        for r in csv.DictReader(f, delimiter="\t"):
            try:
                cont = int(r["map"])
                x, y, z = float(r["position_x"]), float(r["position_y"]), float(r["position_z"])
            except (KeyError, TypeError, ValueError):
                continue
            if cont not in (0, 1) or (r.get("ev") or "0") != "0" or (r.get("PhaseId") or "0") != "0" \
                    or (r.get("PhaseGroup") or "0") != "0":
                continue
            out.append({**r, "cont": cont, "x": x, "y": y, "z": z})
    return out


def verify_mailboxes(server: list[dict], seen: list[dict], yd: float = MAILBOX_SEEN_YD) -> tuple[list[dict], list[dict]]:
    """(kept, dropped): the server's mailboxes (server_mailboxes) with a volunteer's mailbox within `yd` (`seen`: {cont,
    x, y, reporters}), each with `seen` (the reporters near it); and those nobody saw (never shipped)."""
    kept, dropped = [], []
    for m in server:
        near = [s for s in seen if s.get("cont") == m["cont"] and s.get("x") is not None
                and (s["x"] - m["x"]) ** 2 + (s["y"] - m["y"]) ** 2 <= yd ** 2]
        if near:
            kept.append({**m, "seen": sum(s.get("reporters") or 1 for s in near)})
        else:
            dropped.append(m)
    return kept, dropped


MAILBOX_COLS = ["guid", "id", "name", "map", "position_x", "position_y", "position_z", "PhaseId", "PhaseGroup",
                "spawntimesecs", "ev", "seen"]


def write_mailbox_tsv(rows: list[dict], path: Path = MAILBOX_TSV) -> Path:
    """verify_mailboxes' kept into data/mailboxes.tsv, sorted."""
    lines = ["\t".join(MAILBOX_COLS)] + ["\t".join(str(r.get(c, "")) for c in MAILBOX_COLS)
                                         for r in sorted(rows, key=lambda r: (r["cont"], r["x"], r["y"]))]
    Path(path).write_text("\n".join(lines) + "\n", encoding="utf-8", newline="\n")
    return Path(path)


def load_mailboxes(tsv: Path | None = None) -> list[dict]:
    """data/mailboxes.tsv as rows (none without it)."""
    tsv = Path(tsv) if tsv else MAILBOX_TSV
    if not tsv.exists():
        return []
    return [{"kind": "mailbox", "name": "Mailbox", "cont": r["cont"], "x": r["x"], "y": r["y"], "z": r["z"]}
            for r in server_mailboxes(tsv)]


def volunteer_rows(report: dict) -> list[dict]:
    """The accepted libraries, barbers and guild vaults of an `agps volunteers import` report, as rows (with a height
    and on a continent only: the search's stops)."""
    out = []
    for r in (report.get("objects") or []) + (report.get("notable") or []):
        kind = VOLUNTEER_KINDS.get(r.get("kind"))
        if not kind or not r.get("accepted") or r.get("cont") not in (0, 1) or None in (r.get("x"), r.get("y"),
                                                                                         r.get("z")):
            continue
        out.append({"kind": kind, "name": (r.get("name") or "").strip() or kind.title(), "cont": r["cont"],
                    "x": r["x"], "y": r["y"], "z": r["z"]})
    return out


def merged(rows: list[dict]) -> list[dict]:
    kept: list[dict] = []
    for r in sorted(rows, key=lambda r: (r["cont"], r["kind"], r["x"], r["y"])):
        if any(k["cont"] == r["cont"] and k["kind"] == r["kind"] and (k["x"] - r["x"]) ** 2 + (k["y"] - r["y"]) ** 2
               <= MERGE_YD ** 2 for k in kept[-40:]):
            continue
        kept.append(r)
    return kept


def lua_text(rows: list[dict]) -> str:
    names = sorted({r["name"] for r in rows})
    idx = {n: i + 1 for i, n in enumerate(names)}
    lines = ["-- GENERATED by `agps craft-stations` (app/azerothgps/craftstations.py). Do not edit by hand.",
             "-- Crafting stations for the search (item 178): anvils, forges, cooking fires and moonwells, the game's",
             "-- own spell focus objects, per continent \"kind,name,x,y,z;\" (a anvil, f forge, c cooking fire, m moonwell).",
             "-- And WoW Forever's places (1.4.6): l library, b barber, g guild vault. Mailboxes (1.4.11): p.",
             "local _, ns = ...",
             "ns.CraftStationNames = {"]
    for n in names:
        lines.append('  "%s",' % n.replace("\\", "\\\\").replace('"', '\\"'))
    lines.append("}")
    lines.append("ns.CraftStations = {")
    for cont in sorted({r["cont"] for r in rows}):
        parts = [f'{CODES[r["kind"]]},{idx[r["name"]]},{r["x"]:.1f},{r["y"]:.1f},{r["z"]:.1f}'
                 for r in rows if r["cont"] == cont]
        lines.append(f'  [{cont}] = "' + ";".join(parts) + '",')
    lines.append("}")
    return "\n".join(lines) + "\n"


def shipped_volunteer_rows(path: Path | None = None) -> list[dict]:
    """The stations `agps volunteers review` shipped (overrides/volunteer_finds.json's "stations"), always written."""
    from .npcspots import VOLUNTEER_FILE, load_volunteers

    return [dict(r) for r in load_volunteers(path or VOLUNTEER_FILE)["stations"]]


def write(tsv: Path, addon_dir: Path, log=print, volunteers: Path | None = None,
          volunteer_file: Path | None = None, mailboxes: Path | None = None) -> Path:
    extra = volunteer_rows(json.loads(Path(volunteers).read_text(encoding="utf-8"))) if volunteers else []
    rows = merged(load(tsv) + SEEDS + load_mailboxes(mailboxes) + extra + shipped_volunteer_rows(volunteer_file))
    p = addon_dir / "Data" / FILE
    p.write_text(lua_text(rows), encoding="utf-8", newline="\n")
    counts = {}
    for r in rows:
        counts[r["kind"]] = counts.get(r["kind"], 0) + 1
    log(f"{p}: {len(rows)} stations {counts}, {p.stat().st_size // 1024} KB")
    return p
