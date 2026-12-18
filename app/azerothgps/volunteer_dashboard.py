"""The data volunteers' dashboard files (AzerothGPS 1.4.6, item 203 A; docs/volunteers.md section 10).

`agps volunteers dashboard --cache DIR --out DIR [--no-sync] [--min-reporters N]`: brings the website's stored
submissions down into DIR (`aws s3 sync` of the private bucket's collect/ folder; a missing read grant is said in one
line and the files already in DIR are used), then writes six small JSON files for the maintainer's private claude.ai
Dashboard, each {"rows": [...], "meta": {...}} (meta: the script and its inputs; JSON only, never NaN):

- totals.json: one row a day (the day the website stored the submission, UTC): submissions, uploaders (distinct
  install ids, else credit names, else submissions: counted, never listed), records received (each record once:
  dedupe, its copies sent again counted apart as records_copies), records new (in a new
  find), records known (1.4.7: the regular game's NPCs the server snapshot knows and we don't ship, Data/NpcKnown.lua:
  known, skipped, never a new find; new_finds.json's meta counts their places), reports, and the records by kind
  (npc, object, portal, boss, rare, flip).
- new_finds.json: every find not in the shipped data, one row per find (an NPC id; an object, portal or link by its
  kind and name), newest first, its places counted (`places`, `zones`, `zone_count`; 2026-12-05, "too long, compress
  that": one row a place made 9,578 rows and 5 MB; the places stay in find_groups, `volunteers review`'s), with only the
  fields the page shows (rollup). A find: a new id, a known id farther from every shipped
  spot of it than it roams (npc_roam.new_spot, item 214: Data/NpcRoam.lua's distance, else 40 yd, plus the sighting's
  precision; the addon's and `volunteers import`'s rule), or a shipped spot without height that now has one. Shipped: Data/Npcs.lua, Mobs.lua,
  QuestNpcs.lua, Hostile.lua's guards, Instances.lua's bosses (and encounters), CraftStations.lua. `custom`: an id
  above the classic range (CUSTOM_ID: the server's own NPCs). Status "accepted" with the threshold's reporters
  (volunteers.MIN_REPORTERS, or --min-reporters) at any of its places, else "pending"; found_by "You" when any of
  its records is the maintainer's own (his Collector's install id, its sent ids, his reporter tag), else "Players".
- zones.json: the zones by records received, with their new finds (the finds with a place there).
- reports.json: the Report a Problem reports (deduped as `volunteers reports`), the line cut at 200; counts by kind in
  meta.
- app.json: the Collector's release downloads per version (GitHub), the app versions seen in the submissions, the
  installs (distinct install ids).
- flips.json: the route flips (a route that turned back on a player following it) grouped by place, the floors before
  and after.

The files are written compact (no indent): the page loads them whole.

Read with both upload formats: AGPSC1 (NPC records) and AGPSC2 (typed records beside them, "!o"/"!u"/"!l"/"!f";
the addon's VolunteersComm.lua V.TYPES). Credit names are public thank-you names, opt-in: counted, never written.
"""

from __future__ import annotations

import datetime as dt
import hashlib
import json
import math
import os
import re
import shutil
import subprocess
from collections import Counter, defaultdict
from pathlib import Path
from statistics import median

from . import npc_known, npc_roam
from . import volunteers as VO
from .paths import ADDON_DIR

SCRIPT = "agps volunteers dashboard (app/azerothgps/volunteer_dashboard.py)"
BUCKET = "azerothgps-collect"
PREFIX = "collect/"
PROFILE = "azerothgps"
RELEASES_REPO = "AzerothGPS/AzerothGPS-Collector"
NEW_YD = 40.0  # (an object's: a crafting station, a mailbox; an NPC goes by how far it roams, npc_roam)
CUSTOM_ID = 200_000
TEXT_MAX = 200
KINDS = ("npc", "object", "portal", "boss", "rare", "flip")
CONTINENTS = {0: "Eastern Kingdoms", 1: "Kalimdor"}
# (the object kinds with a shipped list: CraftStations.lua's letters; the addon's kinds, VolunteersPlaces.lua's
# V.OBJECT_WORDS: a cooking fire is "fire"; WoW Forever's places since 1.4.6, craftstations.CODES)
STATION_KIND = {"anvil": "a", "forge": "f", "fire": "c", "cooking": "c", "brazier": "c", "moonwell": "m",
                "library": "l", "barber": "b", "guildvault": "g", "mailbox": "p"}  # (mailboxes: 1.4.11, item 273)
CONFIG_NOTE = "%LOCALAPPDATA%\\AzerothGPS Collector\\config.json (install, read only) and sent.json (sent ids)"
# Each record's place is keyed by its level too (1.4.8, the 2026-12-05 audit's gap 14): `volunteers import` keys by NPC,
# instance and map, and the review and these files by NPC and instance only, so a map with its own level mixed with the
# continent's. The level a map is on: Undercity's map its own (10001, Data/Npcs.lua's), every other map its instance's.
# WoW Forever's Dalaran is on Eastern Kingdoms (Kooki3z 2026-12-05: "that's where Dalaran is"): the game reports its
# spots in the continent's own coordinates (instance 0, map 1416 Alterac Mountains: the city's streets over the old
# crater, inside finepatch.WALLED's "Dalaran" box), the same frame the addon routes Dalaran in (FinePatch.lua's fence),
# so they need no moving; only its zone name (CITY_FENCES).
UNDERCITY_MAP = 1458
UNDERCITY_LEVEL = 10001
# (a town's fence in Data/FinePatches.lua, FinePatch.lua's FP.FenceAt: the cells the town's platform covers; a spot in
# one is in that city, whatever Data/Zones.lua says under it: Dalaran's streets read "Alterac Mountains" there)
CITY_FENCES = {"Dalaran": "Dalaran"}
FENCE_CELL = 533.3333333 / 64  # (FinePatch.lua's FP.WALL_CELL: the world grid's cell)


def level_key(cont, mapid):
    """The level a record with instance `cont` and map `mapid` is on: Undercity's map its own, else the instance."""
    if cont == 0 and mapid == UNDERCITY_MAP:
        return UNDERCITY_LEVEL
    return cont


def fence_cells(text: str) -> set:
    """A fence's cells (finepatch.fence_cells_of, without its imports): "gx0,gy0,w,h|" then each row's runs."""
    if not text or "|" not in text:
        return set()
    head, body = text.split("|", 1)
    gx0, gy0 = (int(v) for v in head.split(",")[:2])
    out = set()
    for i, row in enumerate(body.split(";")):
        for run in filter(None, row.split(",")):
            a, b = (int(v) for v in run.split("-"))
            out.update((gx0 + i, gy0 + q) for q in range(a, b + 1))
    return out


# ---- the typed records (AGPSC2): volunteers.py's own once feat/data-volunteer-146 is in, else read here as it does --

_TYPES = {
    "o": ["kind:k", "oid:n?", "cont:i", "x:c?", "y:c?", "z:c?", "prec:p", "map:n?", "first:n", "last:n", "n:n",
          "name:s", "sub:s?"],
    "u": ["kind:k", "id:n", "cont:i", "x:c?", "y:c?", "z:c?", "prec:p", "map:n?", "level:l?", "cls:k?", "ex:n?",
          "first:n", "last:n", "n:n", "name:s", "sub:s?"],
    "l": ["kind:k", "c1:i", "x1:c?", "y1:c?", "z1:c?", "m1:n?", "c2:i", "x2:c?", "y2:c?", "z2:c?", "m2:n?", "first:n",
          "last:n", "n:n", "name:s?"],
    "f": ["cont:i", "x:c", "y:c", "z:c?", "map:n?", "zb:c?", "za:c?", "dc:i?", "dx:c?", "dy:c?", "dz:c?", "why:k",
          "first:n", "last:n", "n:n", "legs:g?", "sub:s?"],
}
_TBL = {"o": "objects", "u": "notable", "l": "links", "f": "flips"}
_WORD = re.compile(r"^[a-z]{1,12}$")
_LEGS = re.compile(r"^[0-9a-z:/\-]{0,160}$")
_TAG = re.compile(r"^[0-9a-z]{1,8}$")


def _dec(kind: str, s: str):
    if kind == "k":
        if not _WORD.match(s):
            raise ValueError(kind)
        return s
    if kind == "s":
        if len(s) > 64 or any(ch in s for ch in ";,\t|"):
            raise ValueError(kind)
        return s
    if kind == "g":
        if not _LEGS.match(s):
            raise ValueError(kind)
        return s
    v = VO.from36(s)
    if v is None or (kind == "n" and v < 0) or (kind == "c" and abs(v) > 200_000) or (kind == "p" and not 1 <= v <= 100) \
            or (kind == "l" and not -1 <= v <= 200):
        raise ValueError(kind)
    return v / 10 if kind == "c" else v


def _typed_one(item: str) -> dict | None:
    f = item.split(",")
    t = f[0][1:] if f[0].startswith("!") else ""
    if t not in _TYPES:
        return None
    spec = _TYPES[t]
    if len(f) not in (len(spec) + 1, len(spec) + 2):
        return None
    r = {"t": t}
    try:
        for fs, s in zip(spec, f[1:]):
            name, kind = fs.split(":")
            if s == "":
                if not kind.endswith("?"):
                    return None
                r[name] = None
            else:
                r[name] = _dec(kind.rstrip("?"), s)
    except ValueError:
        return None
    if r.get("n") is not None and r["n"] < 1:
        return None
    tags = f[len(spec) + 1].split("+") if len(f) == len(spec) + 2 else []
    if any(not _TAG.match(x) for x in tags):
        return None
    r["tags"] = tags[:8]
    return r


def unpack_typed(text: str) -> dict[str, list[dict]]:
    """The typed records of a packed text, by type letter."""
    shared = getattr(VO, "unpack_typed_all", None)
    if shared:
        return shared(text)
    out: dict[str, list[dict]] = {t: [] for t in _TYPES}
    for item in (text or "").split(";"):
        if item.startswith("!"):
            r = _typed_one(item)
            if r:
                out[r["t"]].append(r)
    return out


def _strip_header(text: str) -> str:
    return VO.split_header(text)[1]  # (AGPSC1, AGPSC2, 1.4.8's "AGPSC3 <addon version> <locale>")


# ---- the submissions ----------------------------------------------------------------------------------------------

def _day(meta: dict, path: Path) -> str:
    at = meta.get("at")
    if isinstance(at, str):
        try:
            return dt.datetime.fromisoformat(at).astimezone(dt.timezone.utc).date().isoformat()
        except ValueError:
            pass
    m = re.search(r"(\d{4})[\\/](\d{2})[\\/](\d{2})[\\/][^\\/]+$", str(path))
    if m:
        return f"{m[1]}-{m[2]}-{m[3]}"
    return dt.datetime.fromtimestamp(path.stat().st_mtime, dt.timezone.utc).date().isoformat()


def load(cache: Path) -> list[dict]:
    """Every submission under `cache` (the bucket's collect/YYYY/MM/DD/<id>.json): its day, who sent it, its records."""
    subs = []
    for p in sorted(Path(cache).rglob("*.json")):
        try:
            d = json.loads(p.read_text(encoding="utf-8"))
        except (OSError, ValueError, UnicodeDecodeError):
            continue
        if not isinstance(d, dict) or not isinstance(d.get("data", ""), str):
            continue
        meta = d.get("meta") if isinstance(d.get("meta"), dict) else {}
        head, data = VO.split_header(d.get("data") or "")
        plain = ";".join(i for i in data.split(";") if i and not i.startswith("!"))
        install = meta.get("install") if isinstance(meta.get("install"), str) else ""
        credit = meta.get("credit") if isinstance(meta.get("credit"), str) else ""
        who = f"install:{install}" if install else f"credit:{credit.lower()}" if credit else f"sub:{p.stem}"
        subs.append({"id": p.stem, "path": p, "day": _day(meta, p), "who": who, "install": install, "credit": credit,
                     "app": str(meta.get("app") or meta.get("app_version") or meta.get("version") or "")[:20],
                     "addon": str(meta.get("addon") or head.get("addon") or "")[:20],
                     "locale": str(meta.get("locale") or head.get("locale") or "")[:4],
                     "npcs": VO.unpack(plain), "typed": unpack_typed(data),
                     "reports": [r for r in (d.get("reports") or []) if isinstance(r, dict)]})
    return subs


# ---- who is the maintainer ----------------------------------------------------------------------------------------

def collector_dir() -> Path | None:
    base = os.environ.get("LOCALAPPDATA")
    return Path(base) / "AzerothGPS Collector" if base else None


def me_from_collector(folder: Path | None) -> tuple[set, set]:
    """(his install ids, his sent submission ids) from the Collector's own files, only read."""
    installs, sent = set(), set()
    if not folder:
        return installs, sent
    try:
        inst = json.loads((folder / "config.json").read_text(encoding="utf-8")).get("install")
        if isinstance(inst, str) and inst:
            installs.add(inst)
    except (OSError, ValueError, AttributeError):
        pass
    try:
        log = json.loads((folder / "sent.json").read_text(encoding="utf-8")).get("log") or []
        sent = {e["id"] for e in log if isinstance(e, dict) and isinstance(e.get("id"), str)}
    except (OSError, ValueError, AttributeError):
        pass
    return installs, sent


def me_matcher(subs: list[dict], me_installs=(), me_subs=(), me_tags=()):
    """(his submissions' ids, is_me(sub, record_tags)): his by install id, sent id, or reporter tag (my_tags)."""
    me_installs, me_subs = set(me_installs), set(me_subs)
    mine = {s["id"] for s in subs if (s["install"] and s["install"] in me_installs) or s["id"] in me_subs}
    tags = set(me_tags) | my_tags(subs, mine)

    def is_me(sub, rec_tags):
        return sub["id"] in mine or any(t in tags for t in rec_tags)

    return mine, is_me


def my_tags(subs: list[dict], mine: set) -> set:
    """His reporter tag: the one on at least half the records of his own submissions (each record of his carries it)."""
    n, c = 0, Counter()
    for s in subs:
        if s["id"] in mine:
            for r in s["npcs"] + [r for rs in s["typed"].values() for r in rs]:
                n += 1
                c.update(set(r.get("tags") or []))
    return {t for t, k in c.items() if n and k * 2 >= n}


# ---- the shipped data ---------------------------------------------------------------------------------------------

def _packed(text: str) -> list[str]:
    m = re.search(r"\[==\[\n(.*?)\]==\]", text, re.S)
    return [ln for ln in (m[1] if m else "").split("\n") if ln.strip()]


class Shipped:
    """What the addon ships: creature ids and their spots (cont, x, y, z or None, height wanted), stations, zones."""

    def __init__(self, data: Path):
        self.data = Path(data)
        self.spots: dict[int, list[tuple]] = defaultdict(list)
        self.ids: set[int] = set()
        self.encounters: set[int] = set()
        self.info: dict[int, dict] = {}
        self.stations: dict[tuple, list[tuple]] = defaultdict(list)
        self.files: list[str] = []
        # (how far each shipped NPC roams, Data/NpcRoam.lua: item 214's rule, the addon's V.Roaming and `volunteers
        # import`'s; none read, every NPC the default 40 yd)
        self.roam: dict[int, float] = npc_roam.roam_table(self.data / "NpcRoam.lua")
        # (1.4.7, "skip known NPCs entirely": the regular game's NPC ids the server snapshot knows, Data/NpcKnown.lua;
        # one we don't ship (Npcs.lua, Mobs.lua: `spotted`, the addon's V.KnownSpots) is "known", skipped)
        self.known: list[tuple[int, int]] = npc_known.known_table(self.data / "NpcKnown.lua")
        self.spotted: set[int] = set()
        self._npcs()
        self._mobs()
        self._quest_npcs()
        self._guards()
        self._bosses()
        self._stations()
        self._zones()

    def _read(self, name: str) -> str:
        p = self.data / name
        if not p.exists():
            return ""
        if f"addon/AzerothGPS/Data/{name}" not in self.files:
            self.files.append(f"addon/AzerothGPS/Data/{name}")
        return p.read_text(encoding="utf-8", errors="replace")

    def _npcs(self):
        for ln in _packed(self._read("Npcs.lua")):
            f = ln.split("|")
            if len(f) < 7 or not f[0].isdigit():
                continue
            nid = int(f[0])
            self.ids.add(nid)
            self.spotted.add(nid)
            self.info[nid] = {"title": f[2], "services": f[3], "side": f[5]}
            for sp in f[6].split(";"):
                p = sp.split()
                if len(p) == 4:
                    self.spots[nid].append((int(float(p[0])), float(p[1]), float(p[2]), float(p[3]), True))

    def _mobs(self):
        for ln in _packed(self._read("Mobs.lua")):
            f = ln.split("|")
            if len(f) < 7 or not f[0].isdigit():
                continue
            nid = int(f[0])
            self.ids.add(nid)
            self.spotted.add(nid)
            self.info.setdefault(nid, {"title": "", "services": "", "side": f[4]})
            for camp in f[6].split(";"):
                p = camp.split(":")[-1].split()  # (a group's own levels, "lo,hi:", left off: mobs.spawns_text)
                if len(p) < 4:
                    continue
                lvl, x, y, z = int(p[0]), float(p[1]), float(p[2]), float(p[3])
                self.spots[nid].append((lvl, x, y, z, True))
                for i in range(4, len(p) - 2, 3):
                    x, y, z = x + float(p[i]), y + float(p[i + 1]), z + float(p[i + 2])
                    self.spots[nid].append((lvl, x, y, z, True))

    def _quest_npcs(self):
        for ln in _packed(self._read("QuestNpcs.lua")):
            for tok in ln.split()[1:]:
                for i in tok.split(","):
                    if i.isdigit():
                        self.ids.add(int(i))

    def _guards(self):
        text = self._read("Hostile.lua")
        mark = "\nns.HostileGuards = {"
        if mark not in text:
            return
        circles_part, guards_part = text.split(mark, 1)
        circles: dict[tuple, list[float]] = {}
        cont = None
        for ln in circles_part.split("\n"):
            m = re.match(r"^\s*\[(-?\d+)\] = \{\s*$", ln)
            if m:
                cont = int(m[1])
                continue
            m = re.match(r"^\s*([AH]) = \{([-\d.,\s]*)\}", ln)
            if m and cont is not None:
                circles[(cont, m[1])] = [float(v) for v in m[2].split(",") if v.strip()]
        cont = None
        side = None
        for ln in guards_part.split("\n"):
            m = re.match(r"^\s*\[(-?\d+)\] = \{\s*$", ln)
            if m:
                cont = int(m[1])
            m = re.match(r"^\s*([AH]) = \{", ln)
            if m:
                side = m[1]
            for k in re.findall(r"\[(\d+)\] = \"", ln):
                self.ids.add(int(k))
            m = re.search(r"\bat = \{([\d,\s]*)\}", ln)
            if m and cont is not None and side:
                at = [int(v) for v in m[1].split(",") if v.strip()]
                c = circles.get((cont, side), [])
                for i, gid in enumerate(at):
                    if gid and 3 * i + 1 < len(c):
                        self.ids.add(gid)
                        # (a circle has no height: the guards' heights aren't wanted)
                        self.spots[gid].append((cont, c[3 * i], c[3 * i + 1], None, False))

    def _bosses(self):
        for m in re.finditer(r'\{ "[^"]*", (\d+), -?[\d.]+, -?[\d.]+, -?[\d.]+, enc = \{([\d,\s]*)\}',
                             self._read("Instances.lua")):
            self.ids.add(int(m[1]))
            self.encounters.update(int(v) for v in m[2].split(",") if v.strip())

    def _stations(self):
        for m in re.finditer(r'\[(-?\d+)\] = "([^"]*)"', self._read("CraftStations.lua")):
            for item in m[2].split(";"):
                f = item.split(",")
                if len(f) == 5:
                    try:
                        self.stations[(f[0], int(m[1]))].append((float(f[2]), float(f[3]), float(f[4])))
                    except ValueError:
                        pass

    def _zones(self):
        self.map_names: dict[int, str] = {}
        for m in re.finditer(r'\[(\d+)\] = \{ name = "([^"]*)"', self._read("Maps.lua")):
            self.map_names[int(m[1])] = m[2]
        self.level_names: dict[int, str] = {}
        for name in ("Instances.lua", "Transit.lua", "Capitals.lua"):
            for m in re.finditer(r'ns\.(?:Instances|CityLevels)\[(\d+)\] = \{[^\n]*?name = "([^"]+)"', self._read(name)):
                self.level_names.setdefault(int(m[1]), m[2])
        self.zone_rows: dict[int, tuple[float, dict]] = {}
        cont, rows, chunk = None, {}, 0.0
        for ln in self._read("Zones.lua").split("\n"):
            m = re.match(r"^ns\.Zones\[(-?\d+)\] = \{ chunk = ([\d.]+), rows = \{", ln)
            if m:
                cont, chunk, rows = int(m[1]), float(m[2]), {}
                self.zone_rows[cont] = (chunk, rows)
                continue
            m = re.match(r"^\s*\[(\d+)\] = \{([\d,\s]*)\}", ln)
            if m and cont is not None:
                rows[int(m[1])] = [int(v) for v in m[2].split(",") if v.strip()]
        self._zone_cache: dict[tuple, str] = {}
        self.towns: list[tuple[int, set, str]] = []  # (cont, fence cells, city name): CITY_FENCES'
        text = self._read("FinePatches.lua")
        fences = text.split("ns.FinePatchFences = {", 1)[1] if "ns.FinePatchFences = {" in text else ""
        for ln in fences.split("\n"):
            m = re.match(r"^\s*\[(-?\d+)\] = \{", ln)
            if not m:
                continue
            for name, cells in re.findall(r'name = "([^"]+)", cells = "([^"]*)"', ln):
                if name in CITY_FENCES:
                    self.towns.append((int(m[1]), fence_cells(cells), CITY_FENCES[name]))

    # (Router.ZoneAt: row = floor((32 - x / 533.33) * 16), column the same of y; runs of uiMap from column 0)
    def zone(self, cont, x, y) -> str:
        if cont is None:
            return ""
        if x is None or y is None:
            return self.level_names.get(cont, "")
        key = (cont, int(x // 10), int(y // 10))
        if key in self._zone_cache:
            return self._zone_cache[key]
        name = self.level_names.get(cont, "")
        cell = (math.floor(x / FENCE_CELL), math.floor(y / FENCE_CELL))
        name = name or next((n for c, cells, n in self.towns if c == cont and cell in cells), "")
        if not name and cont in self.zone_rows:
            chunk, rows = self.zone_rows[cont]
            row, col = math.floor(512 - x / chunk), math.floor(512 - y / chunk)
            runs, at = rows.get(row, []), 0
            for i in range(0, len(runs) - 1, 2):
                if at <= col < at + runs[i + 1]:
                    name = self.map_names.get(runs[i], "") if runs[i] else ""
                    break
                at += runs[i + 1]
        self._zone_cache[key] = name
        return name

    def is_skipped(self, nid) -> bool:
        """One of the regular game's NPCs the server snapshot knows that we don't ship: a volunteer skips it (1.4.7)."""
        return npc_known.skipped(nid, self.spotted, self.known)

    def why_new_npc(self, nid: int, cont, x, y, z, prec=None, skip_known: bool = True) -> str:
        """"" when shipped; else "new id" / "new spot" / "new height"; "known" (`skip_known`) for one of the regular
        game's NPCs we don't ship (is_skipped: known, skipped, never a new find). A "new spot" only farther from every
        shipped spot than the NPC roams, plus the sighting's precision `prec` (npc_roam.new_spot, item 214)."""
        if skip_known and self.is_skipped(nid):
            return "known"
        if nid not in self.ids:
            return "new id"
        spots = self.spots.get(nid) or []
        if not spots or x is None or y is None:
            return ""
        if npc_roam.new_spot(nid, cont, x, y, prec, spots, self.roam):
            return "new spot"
        reach = npc_roam.roam_yd(nid, self.roam) + (prec or 0)
        # (Undercity's spawns are level 10001, its sightings instance 0: one level here, as npc_roam.new_spot; with
        # no shipped spot near at all, nothing is said about a height: all() of none was True, and every Undercity
        # sighting was listed "new height")
        base = lambda lv: 0 if lv == npc_roam.UNDERCITY_LEVEL else lv
        near = [s for s in spots if base(s[0]) == base(cont) and math.hypot(s[1] - x, s[2] - y) <= reach]
        if z is not None and near and all(s[3] is None and s[4] for s in near):
            return "new height"
        return ""

    def why_new_object(self, kind: str, cont, x, y, z) -> str:
        letter = STATION_KIND.get(kind)
        if not letter:
            return "not in shipped data"
        if x is None or y is None:
            return ""
        if any(math.hypot(s[0] - x, s[1] - y) <= NEW_YD for s in self.stations.get((letter, cont), [])):
            return ""
        return "new spot"


# ---- the finds ----------------------------------------------------------------------------------------------------

def _kind_of(t: str, r: dict) -> str:
    if t in ("npc", "n"):  # ("n": the typed NPC record, VolunteersComm.lua's V.TYPES.n)
        return "npc"
    if t == "o":
        return "portal" if r["kind"] == "portal" else "object"
    if t == "u":
        return "boss" if r["kind"] in ("boss", "kill") else "rare" if r["kind"] in ("rare", "rareelite") else "npc"
    if t == "l":
        return "portal"
    if t == "f":
        return "flip"
    if t == "e":
        return "cave"
    raise ValueError(f"unknown typed record {t!r}")


def _reaction(rs: list[int]) -> str:
    out = []
    for v in sorted(set(rs)):
        w = "hostile" if v <= 2 else "unfriendly" if v == 3 else "neutral" if v == 4 else "friendly"
        if w not in out:
            out.append(w)
    return "/".join(out)


def _date(ts) -> str | None:
    try:
        return dt.datetime.fromtimestamp(int(ts), dt.timezone.utc).date().isoformat() if ts else None
    except (OverflowError, OSError, ValueError):
        return None


COPY_YD = 20.0  # (a copy of one record: VolunteersComm's record cell, V.CELL_YD; its spot can move as it gets better)


def dedupe(items: list[dict]) -> tuple[list[dict], list[dict]]:
    """The copies of one record taken out (2026-12-05: "drop anything from the dashboard considered duplicate data"):
    the Collector sends a record again whenever its last-seen time or count changes, and a record handed between
    Collectors is uploaded by each, so one sighting arrived up to a dozen times and was counted each time. A copy: the
    same type and key (NPC id or object kind, instance; a flip's map), the same first-seen second, a spot within
    COPY_YD (or none on both), a reporter in common (a copy keeps its tags; two players seeing one NPC in the same
    second are two sightings) and another submission (one upload never holds a record twice). The newest copy is kept (its count and last-seen time the latest), with every copy's
    reporters and the day the first one arrived (`received`). (kept, copies)."""
    groups: dict[tuple, list[list[dict]]] = {}
    for it in items:
        r = it["r"]
        k = (it["t"] if it["t"] != "npc" else "n", it["key"], r.get("first"))
        for g in groups.setdefault(k, []):
            o = g[0]
            if all(m["sub"] is not it["sub"] for m in g) and it["reporters"] & o["reporters"] and (
                    it["x"] is None) == (o["x"] is None) and (
                    it["x"] is None or math.hypot(it["x"] - o["x"], it["y"] - o["y"]) <= COPY_YD):
                g.append(it)
                break
        else:
            groups[k].append([it])
    kept, copies = [], []
    for gs in groups.values():
        for g in gs:
            best = max(g, key=lambda i: (i["r"].get("last") or 0, i["r"].get("n") or 1, i["sub"].get("day") or ""))
            arrived = sorted(i["sub"].get("day") or "" for i in g)
            best["received"], best["copy_days"] = arrived[0], arrived[1:]  # (the copies: every arrival after the first)
            if len(g) > 1:
                best["reporters"] = set().union(*(i["reporters"] for i in g))
                best["me"] = any(i["me"] for i in g)
                if best["z"] is None:  # (a copy that knew the height: the newest one without it must not lose it)
                    best["z"] = next((i["z"] for i in sorted(g, key=lambda i: i["r"].get("last") or 0, reverse=True)
                                      if i["z"] is not None), None)
            kept.append(best)
            copies += [i for i in g if i is not best]
    order = {id(it): n for n, it in enumerate(items)}
    kept.sort(key=lambda i: order[id(i)])
    return kept, copies


def _items(subs: list[dict], is_me, copies: list | None = None, caves: bool = False) -> list[dict]:
    """Every record as one item: {kind, key, cont, x, y, z, rec, sub, reporters, me, received}, copies of one record
    made one (dedupe; the copies into `copies` when it's given). `caves`: the caves' ways in only (the "e" records,
    1.4.16: volunteer_caves.py), else every place but them."""
    out = []
    for s in subs:
        for r in s["npcs"] if not caves else ():
            # (no map in a plain record: its instance's level, level_key)
            out.append({"kind": "npc", "t": "npc", "key": ("npc", r["id"], r["cont"], r["cont"]), "cont": r["cont"],
                        "x": r["x"], "y": r["y"], "z": r["z"], "r": r, "sub": s})
        for t, rs in s["typed"].items():
            if (t == "e") != caves or (t in VO.NOT_PLACES and t != "e"):
                # (an NPC's info and a vendor's stock (1.4.8) are no places: volunteers.npc_info; a guide's NPC (1.4.11)
                # is the review's list; a cave's way in (1.4.16) its own finds, volunteer_caves.py)
                continue
            for r in rs:
                if t == "o" and VO.placed(r):
                    continue  # (a camp's object: never a place, as `volunteers import`)
                k = _kind_of(t, r)
                if t == "o":
                    key, xyz = ("obj", r["kind"], r["cont"]), (r.get("x"), r.get("y"), r.get("z"))
                    cont = r["cont"]
                elif t == "u":
                    key = ("kill", r["id"], r["cont"]) if r["kind"] == "kill" else ("npc", r["id"], r["cont"])
                    xyz, cont = (r.get("x"), r.get("y"), r.get("z")), r["cont"]
                elif t == "n":
                    key, xyz, cont = ("npc", r["id"], r["cont"]), (r.get("x"), r.get("y"), r.get("z")), r["cont"]
                elif t == "l":
                    # (a raid's door, 1.4.13's "raid", one find with an older addon's "instance" for it)
                    lk = "instance" if r["kind"] == "raid" else r["kind"]
                    key, xyz, cont = ("link", lk, r["c1"], r["c2"], r.get("name") or ""), \
                        (r.get("x1"), r.get("y1"), r.get("z1")), r["c1"]
                elif t == "f":
                    key, xyz, cont = ("flip", r["cont"], r.get("map"), r.get("sub") or ""), \
                        (r.get("x"), r.get("y"), r.get("z")), r["cont"]
                elif t == "e":
                    key, xyz, cont = ("cave", r["cont"]), (r.get("x"), r.get("y"), r.get("z")), r["cont"]
                if t != "f":  # (and the level its map is on, level_key; a flip's key has its map already)
                    key += (level_key(cont, r.get("m1") if t == "l" else r.get("map")),)
                out.append({"kind": k, "t": t, "key": key, "cont": cont, "x": xyz[0], "y": xyz[1], "z": xyz[2],
                            "r": r, "sub": s})
    # (one record through several Collectors counts its reporters once: volunteers.reporters_of)
    alias = VO.self_tags(("n" if it["t"] == "npc" else it["t"], it["r"]) for it in out)
    every = [("n" if it["t"] == "npc" else it["t"], it["r"],
              VO.reporters_of("n" if it["t"] == "npc" else it["t"], it["r"], it["sub"]["who"], alias)) for it in out]
    for it, rep in zip(out, VO.same_reporters(every)):  # (copies of one sighting under two tags: one player)
        tags = it["r"].get("tags") or []
        it["reporters"] = rep
        it["me"] = is_me(it["sub"], tags)
    out, dup = dedupe(out)
    if copies is not None:
        copies += dup
    return out


def _group(items: list[dict], yd: float) -> list[list[dict]]:
    by: dict[tuple, list[dict]] = defaultdict(list)
    for it in items:
        by[it["key"]].append(it)
    out = []
    for _, its in sorted(by.items(), key=lambda kv: str(kv[0])):
        groups: list[list[dict]] = []
        for it in sorted(its, key=lambda i: (i["x"] if i["x"] is not None else 0, i["y"] if i["y"] is not None else 0)):
            for g in groups:
                if it["x"] is None and g[0]["x"] is None or it["x"] is not None and any(
                        o["x"] is not None and math.hypot(it["x"] - o["x"], it["y"] - o["y"]) <= yd for o in g):
                    g.append(it)
                    break
            else:
                groups.append([it])
        out.extend(groups)
    return out


def _place(g: list[dict]) -> dict:
    rs = [i["r"] for i in g]
    best = min((r.get("prec") or 100) for r in rs)
    top = [i for i in g if (i["r"].get("prec") or 100) == best and i["x"] is not None] or \
        [i for i in g if i["x"] is not None]
    zs = [i["z"] for i in top if i["z"] is not None] or [i["z"] for i in g if i["z"] is not None]
    names = Counter()
    for r in rs:
        names[r.get("name") or ""] += r.get("n") or 1
    return {"x": round(sum(i["x"] for i in top) / len(top), 1) if top else None,
            "y": round(sum(i["y"] for i in top) / len(top), 1) if top else None,
            "z": round(median(zs), 1) if zs else None,
            "prec": best if best < 100 else None,
            "name": names.most_common(1)[0][0] if names else "",
            "reporters": len(set().union(*(i["reporters"] for i in g))),
            "sightings": len(g), "seen": sum(r.get("n") or 1 for r in rs),
            "first": min((r.get("first") or 0) for r in rs) or None, "last": max((r.get("last") or 0) for r in rs) or None,
            "received": min(i.get("received") or i["sub"]["day"] for i in g), "me": any(i["me"] for i in g)}


def finds(items: list[dict], shipped: Shipped, need: int, known: list | None = None) -> tuple[list[dict], set]:
    """The new finds (rows) and the ids of the items in them (`known`: find_groups')."""
    pairs = find_groups(items, shipped, need, known)
    return [r for r, _ in pairs], {id(i) for _, g in pairs for i in g}


def find_groups(items: list[dict], shipped: Shipped, need: int,
                known: list | None = None) -> list[tuple[dict, list[dict]]]:
    """The new finds, each (its row, its items), newest first (`volunteers review` reads the items too). The places of
    the regular game's NPCs we don't ship (1.4.7: Shipped.is_skipped) are no finds: each one's items go into `known`
    (a list, when given), "known, skipped". A rare's or a boss's own line ("u") keeps its place a find as before."""
    rows = []
    for g in _group([i for i in items if i["kind"] != "flip"], VO.CLUSTER_YD):
        p = _place(g)
        it = g[0]
        key, cont = it["key"], it["cont"]
        nid = key[1] if key[0] in ("npc", "kill") else None
        if key[0] == "npc":
            why = shipped.why_new_npc(nid, cont, p["x"], p["y"], p["z"], p.get("prec"))
            if why == "known":
                if not any(i["t"] == "u" for i in g):
                    if known is not None:
                        known.append(g)
                    continue
                why = shipped.why_new_npc(nid, cont, p["x"], p["y"], p["z"], p.get("prec"), skip_known=False)
        elif key[0] == "kill":
            why = "" if nid in shipped.encounters else "new id"
        elif key[0] == "obj":
            why = shipped.why_new_object(key[1], cont, p["x"], p["y"], p["z"])
        else:
            why = "not in shipped data"
        if not why:
            continue
        kinds = Counter(i["kind"] for i in g)
        kind = next((k for k in ("boss", "rare", "portal", "object", "npc") if kinds.get(k)), "npc")
        levels = sorted({i["r"]["level"] for i in g if i["r"].get("level") is not None})
        info = shipped.info.get(nid, {}) if nid is not None and key[0] == "npc" else {}
        subzone = next((i["r"]["sub"] for i in g if i["r"].get("sub")), None)
        rows.append(({
            "first_seen": _date(p["first"]) or p["received"], "received": p["received"], "kind": kind,
            "subkind": key[1] if key[0] in ("obj", "link") else next((i["r"]["kind"] for i in g if i["t"] == "u"), ""),
            "name": p["name"], "id": nid, "custom": bool(nid and key[0] == "npc" and nid >= CUSTOM_ID),
            "why_new": why, "zone": shipped.zone(cont, p["x"], p["y"]) or CONTINENTS.get(cont, f"map {cont}"),
            "subzone": subzone, "continent": CONTINENTS.get(cont, f"map {cont}"), "x": p["x"], "y": p["y"],
            "height": p["z"], "reporters": p["reporters"], "sightings": p["sightings"],
            "status": "accepted" if p["reporters"] >= need else "pending",
            "found_by": "You" if p["me"] else "Players",
            "title": info.get("title") or "", "services": info.get("services") or "",
            "level": (f"{levels[0]}" if len(levels) == 1 else f"{levels[0]}-{levels[-1]}") if levels else "",
            "reaction": _reaction([i["r"]["react"] for i in g if i["r"].get("react") is not None]),
            "classification": next((i["r"]["cls"] for i in g if i["r"].get("cls")), ""),
            "_first": p["first"] or 0}, g))
    rows.sort(key=lambda rg: (rg[0]["first_seen"] or "", rg[0]["_first"], rg[0]["name"]), reverse=True)
    for r, _ in rows:
        del r["_first"]
    return rows


def flips(items: list[dict], shipped: Shipped, need: int) -> list[dict]:
    rows = []
    for g in _group([i for i in items if i["kind"] == "flip"], getattr(VO, "FLIP_GROUP_YD", 20.0)):
        p = _place(g)
        rs = [i["r"] for i in g]
        pairs = Counter((r.get("zb"), r.get("za")) for r in rs)
        (zb, za), _ = pairs.most_common(1)[0]
        cont = g[0]["cont"]
        rows.append({"zone": shipped.zone(cont, p["x"], p["y"]) or CONTINENTS.get(cont, f"map {cont}"),
                     "subzone": next((r["sub"] for r in rs if r.get("sub")), None), "map": g[0]["r"].get("map"),
                     "continent": CONTINENTS.get(cont, f"map {cont}"), "x": p["x"], "y": p["y"], "height": p["z"],
                     "count": p["seen"], "reports": p["sightings"], "reporters": p["reporters"],
                     "last_seen": _date(p["last"]) or p["received"], "floor_before": zb, "floor_after": za,
                     "floors": ", ".join(f"{'?' if a is None else a}->{'?' if b is None else b}" for a, b in sorted(pairs, key=str)),
                     "rebuilt": sum(1 for r in rs if str(r.get("why") or "").startswith("r")),
                     "reasons": ", ".join(f"{k} {n}" for k, n in _flip_reasons(rs).items()),
                     "found_by": "You" if p["me"] else "Players"})
    rows.sort(key=lambda r: (-r["count"], -r["reporters"], r["zone"]))
    return rows


WHY_ORDER = ("new id", "new spot", "new height", "not in shipped data")
KIND_ORDER = ("boss", "rare", "portal", "object", "npc")
ZONES_LISTED = 5  # (a find's busiest zones named in its row; zone_count counts them all)


def find_key(row: dict, g: list[dict]) -> tuple:
    """Which find a place belongs to: its NPC id (a boss kill's encounter id apart), else its kind and name."""
    if row["id"] is not None:
        return ("kill" if g[0]["key"][0] == "kill" else "id", row["id"])
    return ("thing", row["kind"], row["subkind"], row["name"])


def rollup(pairs: list[tuple[dict, list[dict]]]) -> list[dict]:
    """One row per find from find_groups' places (2026-12-05: one row a place was too long for the dashboard): how
    many places, zones, sightings and reporters (each reporter once), the busiest zones, every reason it's new; status
    "accepted" when any place is; newest first (its earliest sighting), then the most places."""
    by: dict[tuple, list[tuple[dict, list[dict]]]] = {}
    for row, g in pairs:
        by.setdefault(find_key(row, g), []).append((row, g))
    out = []
    for parts in by.values():
        rows = [r for r, _ in parts]
        its = [i for _, g in parts for i in g]
        top = max(rows, key=lambda r: (r["sightings"], r["reporters"]))
        zones = sorted(Counter(r["zone"] for r in rows).items(), key=lambda zn: (-zn[1], zn[0]))
        kinds = {r["kind"] for r in rows}
        whys = {r["why_new"] for r in rows}
        levels = sorted({i["r"]["level"] for i in its if i["r"].get("level") is not None})
        firsts = [r["first_seen"] for r in rows if r["first_seen"]]
        out.append({
            "kind": next((k for k in KIND_ORDER if k in kinds), top["kind"]),
            "subkind": next((r["subkind"] for r in rows if r["subkind"]), ""),
            "name": top["name"], "id": top["id"], "custom": top["custom"], "title": top["title"],
            "why_new": ", ".join([w for w in WHY_ORDER if w in whys] + sorted(whys - set(WHY_ORDER))),
            "zone": zones[0][0], "zones": "; ".join(z for z, _ in zones[:ZONES_LISTED]), "zone_count": len(zones),
            "places": len(rows), "sightings": sum(r["sightings"] for r in rows),
            "reporters": len(set().union(*(i["reporters"] for i in its))),
            "status": "accepted" if any(r["status"] == "accepted" for r in rows) else "pending",
            "found_by": "You" if any(r["found_by"] == "You" for r in rows) else "Players",
            "level": (f"{levels[0]}" if len(levels) == 1 else f"{levels[0]}-{levels[-1]}") if levels else "",
            "reaction": _reaction([i["r"]["react"] for i in its if i["r"].get("react") is not None]),
            "first_seen": min(firsts) if firsts else None})
    out.sort(key=lambda r: (r["first_seen"] or "", r["places"], r["name"] or ""), reverse=True)
    return out


# ---- the reports --------------------------------------------------------------------------------------------------

_WHERE = re.compile(r"where:.*?cont\W+(-?\d+).*?\bx\W+(-?[\d.]+).*?\by\W+(-?[\d.]+)(?:.*?\bmap\W+(\d+))?")


def reports(subs: list[dict], shipped: Shipped, is_me) -> list[dict]:
    seen, rows = set(), []
    for s in subs:
        for r in s["reports"]:
            if r.get("kind") not in VO.KIND_TITLES:
                continue
            key = hashlib.sha256("\x00".join((r["kind"], r.get("text") or "", r.get("debug") or "")).encode()).hexdigest()[:16]
            if key in seen:
                continue
            seen.add(key)
            zone = ""
            m = _WHERE.search(str(r.get("debug") or ""))
            if m:
                if m[4] and int(m[4]) in shipped.map_names:
                    zone = shipped.map_names[int(m[4])]
                else:
                    zone = shipped.zone(int(m[1]), float(m[2]), float(m[3]))
            text = " ".join(str(r.get("text") or "").split())
            rows.append({"date": _date(r.get("at")) or s["day"], "received": s["day"], "kind": r["kind"],
                         "kind_title": VO.KIND_TITLES[r["kind"]], "zone": zone,
                         "text": text if len(text) <= TEXT_MAX else text[:TEXT_MAX - 1] + "\u2026",
                         "version": str(r.get("version") or "")[:20], "found_by": "You" if is_me(s, []) else "Players",
                         "key": key})
    rows.sort(key=lambda r: (r["date"], r["key"]), reverse=True)
    return rows


# ---- the outside inputs -------------------------------------------------------------------------------------------

def aws_exe() -> str | None:
    for p in (r"C:\Program Files\Amazon\AWSCLIV2\aws.exe", shutil.which("aws")):
        if p and Path(p).exists():
            return p
    return None


def sync(cache: Path, log=print, run=subprocess.run, delete: bool = False) -> str:
    """The bucket's submissions into `cache`: "ok", "denied" (no read grant yet) or "failed". `delete`: files no longer
    in the bucket (an upload its sender deleted) go from the cache too (`agps credits`' own cache)."""
    exe = aws_exe()
    if not exe:
        log("S3: the AWS CLI isn't installed: using the files already in the cache")
        return "failed"
    got = run([exe, "--profile", PROFILE, "s3", "sync", f"s3://{BUCKET}/{PREFIX}", str(cache), "--only-show-errors"]
              + (["--delete"] if delete else []),
              capture_output=True, text=True, encoding="utf-8", errors="replace")
    err = (got.stderr or "") + (got.stdout or "")
    if got.returncode != 0 and ("AccessDenied" in err or "not authorized" in err or "Forbidden" in err):
        log(f"S3: no read access to the bucket yet (s3://{BUCKET}/{PREFIX}): using the files already in the cache")
        return "denied"
    if got.returncode != 0:
        log(f"S3: sync failed ({err.strip()[:200]}): using the files already in the cache")
        return "failed"
    log(f"S3: synced s3://{BUCKET}/{PREFIX}")
    return "ok"


def releases(log=print, run=subprocess.run) -> tuple[list[dict] | None, str]:
    """The Collector's GitHub releases (download counts), or None and why."""
    try:
        got = run(["gh", "api", f"repos/{RELEASES_REPO}/releases", "--paginate"], capture_output=True, text=True,
                  encoding="utf-8", errors="replace")
    except OSError as e:
        log(f"GitHub: gh not run ({e})")
        return None, "gh not found"
    if got.returncode != 0:
        log(f"GitHub: releases not read ({(got.stderr or '').strip()[:200]})")
        return None, "gh failed"
    try:
        text = (got.stdout or "").strip() or "[]"
        data = json.loads(re.sub(r"\]\s*\[", ",", text))
    except ValueError:
        return None, "bad reply"
    return data if isinstance(data, list) else [], "ok"


# ---- the files ----------------------------------------------------------------------------------------------------

def _shown(path: Path) -> str:
    """A folder as the meta says it: the home folder as "~" (no user name in the files)."""
    p, home = Path(path).resolve().as_posix(), Path.home().resolve().as_posix()
    return "~" + p[len(home):] if p.lower().startswith(home.lower()) else p


def _write(out: Path, name: str, rows: list[dict], meta: dict):
    # (compact: the page loads each file whole; 2026-12-05, indent=1 alone was a third of new_finds.json)
    text = json.dumps({"rows": rows, "meta": meta}, separators=(",", ":"), ensure_ascii=False, allow_nan=False)
    (out / name).write_text(text + "\n", encoding="utf-8")


def build(cache: Path, out: Path, *, data_dir: Path | None = None, need: int | None = None, me_installs=(),
          me_subs=(), me_tags=(), release_list=None, release_status: str = "not asked", s3: str = "not asked",
          now: dt.datetime | None = None, log=print) -> dict:
    """The six files from the cached submissions; {file: rows written}."""
    need = VO.MIN_REPORTERS if need is None else need
    now = now or dt.datetime.now(dt.timezone.utc)
    out.mkdir(parents=True, exist_ok=True)
    shipped = Shipped(data_dir or ADDON_DIR / "Data")
    subs = load(cache)
    mine, is_me = me_matcher(subs, me_installs, me_subs, me_tags)
    copies: list[dict] = []
    items = _items(subs, is_me, copies)
    known_groups: list[list[dict]] = []
    pairs = find_groups(items, shipped, need, known_groups)
    new_ids = {id(i) for _, g in pairs for i in g}
    new_rows = rollup(pairs)
    known_ids = {id(i) for g in known_groups for i in g}
    base = {"script": SCRIPT, "generated_at": now.replace(microsecond=0).isoformat(),
            "min_reporters": need, "s3": s3}
    inputs_subs = f"s3://{BUCKET}/{PREFIX} cached in {_shown(cache)} ({len(subs)} submissions)"
    written = {}

    # totals
    days: dict[str, dict] = {}
    for s in subs:
        d = days.setdefault(s["day"], {"date": s["day"], "submissions": 0, "uploaders": set(), "records_received": 0,
                                        "records_new": 0, "records_known": 0, "records_copies": 0, "reports": 0,
                                        "you_submissions": 0,
                                        **{k: 0 for k in KINDS}})
        d["submissions"] += 1
        d["uploaders"].add(s["who"])
        d["reports"] += len(s["reports"])
        d["you_submissions"] += s["id"] in mine
    for it in items:
        for day in it.get("copy_days", ()):
            days[day]["records_copies"] += 1
    for it in items:
        d = days[it.get("received") or it["sub"]["day"]]  # (the day its first copy came)
        d["records_received"] += 1
        d[it["kind"]] += 1
        d["records_new"] += id(it) in new_ids
        d["records_known"] += id(it) in known_ids
    total_rows = [dict(d, uploaders=len(d["uploaders"])) for d in sorted(days.values(), key=lambda d: d["date"])]
    _write(out, "totals.json", total_rows, dict(base, inputs=[inputs_subs] + shipped.files + [CONFIG_NOTE],
           uploaders_all_days=len({s["who"] for s in subs}),
           credit_names=len({s["credit"].lower() for s in subs if s["credit"]}),
           records_copies_all_days=len(copies),
           note="days are the UTC day the website stored each submission; uploaders and credit names counted only; "
                "records_received counts each record once, on the day its first copy came; records_copies are the "
                "same records sent again (dedupe: same type, key, first-seen second and spot), left out of every "
                "count"))
    written["totals.json"] = len(total_rows)

    _write(out, "new_finds.json", new_rows, dict(base, inputs=[inputs_subs] + shipped.files + [CONFIG_NOTE],
           new_yd=NEW_YD, custom_id_from=CUSTOM_ID,
           accepted=sum(r["status"] == "accepted" for r in new_rows),
           pending=sum(r["status"] == "pending" for r in new_rows),
           places=len(pairs), places_accepted=sum(r["status"] == "accepted" for r, _ in pairs),
           rows_note="one row per find (an NPC id; an object or portal by kind and name), its places counted; "
                     "status accepted when any place has the threshold's reporters",
           known_skipped=len(known_groups), known_skipped_records=len(known_ids),
           known_note="the regular game's NPCs the server snapshot knows and we don't ship (Data/NpcKnown.lua): "
                      "known, skipped since 1.4.7, never a new find"))
    written["new_finds.json"] = len(new_rows)

    # zones
    z: dict[str, dict] = {}
    for it in items:
        name = shipped.zone(it["cont"], it["x"], it["y"]) or CONTINENTS.get(it["cont"], f"map {it['cont']}")
        row = z.setdefault(name, {"zone": name, "records": 0, "new_finds": 0, "new_accepted": 0, "you_records": 0,
                                  "players_records": 0, **{k: 0 for k in KINDS}})
        row["records"] += 1
        row[it["kind"]] += 1
        row["you_records" if it["me"] else "players_records"] += 1
    zone_finds: dict[str, set] = defaultdict(set)
    zone_accepted: dict[str, set] = defaultdict(set)
    for r, g in pairs:  # (a find counts once in each zone it has a place in)
        z.setdefault(r["zone"], {"zone": r["zone"], "records": 0, "new_finds": 0, "new_accepted": 0,
                                 "you_records": 0, "players_records": 0, **{k: 0 for k in KINDS}})
        zone_finds[r["zone"]].add(find_key(r, g))
        if r["status"] == "accepted":
            zone_accepted[r["zone"]].add(find_key(r, g))
    for name, row in z.items():
        row["new_finds"], row["new_accepted"] = len(zone_finds[name]), len(zone_accepted[name])
    zone_rows = sorted(z.values(), key=lambda r: (-r["records"], -r["new_finds"], r["zone"]))
    _write(out, "zones.json", zone_rows, dict(base, inputs=[inputs_subs, "addon/AzerothGPS/Data/Zones.lua",
                                                             "addon/AzerothGPS/Data/Maps.lua"]))
    written["zones.json"] = len(zone_rows)

    rep_rows = reports(subs, shipped, is_me)
    _write(out, "reports.json", rep_rows, dict(base, inputs=[inputs_subs], text_max=TEXT_MAX,
           by_kind={k: sum(r["kind"] == k for r in rep_rows) for k in VO.KIND_TITLES}))
    written["reports.json"] = len(rep_rows)

    # app
    app_rows = []
    for rel in release_list or []:
        for a in rel.get("assets") or []:
            app_rows.append({"section": "download", "version": str(rel.get("tag_name") or rel.get("name") or ""),
                             "asset": str(a.get("name") or ""), "count": int(a.get("download_count") or 0),
                             "date": str(rel.get("published_at") or "")[:10] or None})
    by_ver: dict[str, set] = defaultdict(set)
    for s in subs:
        if s["install"]:
            by_ver[s["app"] or "unknown"].add(s["install"])
    for v, ins in sorted(by_ver.items()):
        app_rows.append({"section": "app_version", "version": v, "asset": "", "count": len(ins), "date": None})
    addon = Counter(str(r.get("version") or "unknown") for s in subs for r in s["reports"])
    for v, n in sorted(addon.items()):
        app_rows.append({"section": "addon_version_in_reports", "version": v, "asset": "", "count": n, "date": None})
    installs = len({s["install"] for s in subs if s["install"]})
    # (unique Collector app users: an app upload carries its install's random id; website uploads have none)
    all_ins = {s["install"] for s in subs if s["install"]}
    my_ins = all_ins & set(me_installs)
    days = sorted({s["day"] for s in subs if s["day"]})
    last = days[-1] if days else None
    week = set()
    if last:
        cut = (dt.date.fromisoformat(last) - dt.timedelta(days=6)).isoformat()
        week = {s["install"] for s in subs if s["install"] and s["day"] and s["day"] >= cut}
    for label, n in (("all", len(all_ins)), ("players", len(all_ins - my_ins)), ("you", len(my_ins)),
                     ("last 7 days", len(week))):
        app_rows.append({"section": "collectors", "version": label, "asset": "", "count": n, "date": last})
    _write(out, "app.json", app_rows, dict(base, inputs=[inputs_subs, f"gh api repos/{RELEASES_REPO}/releases"],
           github=release_status, releases=len(release_list or []),
           downloads_total=sum(r["count"] for r in app_rows if r["section"] == "download"), installs=installs,
           note="app versions: from the submissions' meta when the website stores one (none yet: 'unknown')"))
    written["app.json"] = len(app_rows)

    flip_rows = flips(items, shipped, need)
    _write(out, "flips.json", flip_rows, dict(base, inputs=[inputs_subs, "addon/AzerothGPS/Data/Zones.lua"]))
    written["flips.json"] = len(flip_rows)

    log(f"{len(subs)} submissions ({len(mine)} yours), {len(items)} records, {len(new_rows)} new finds in "
        f"{len(pairs)} places ({sum(r['status'] == 'accepted' for r in new_rows)} accepted at {need}+ reporters), "
        f"{len(rep_rows)} reports, "
        f"{len(flip_rows)} flip places")
    for name, n in written.items():
        log(f"  {out / name}: {n} rows")
    return written


def run(cache: str, out: str, do_sync: bool = True, need: int | None = None, me_installs=(), me_tags=(),
        log=print) -> dict:
    cache_p, out_p = Path(cache), Path(out)
    cache_p.mkdir(parents=True, exist_ok=True)
    s3 = sync(cache_p, log) if do_sync else "skipped"
    rel, status = releases(log)
    installs, sent = me_from_collector(collector_dir())
    return build(cache_p, out_p, need=need, me_installs=installs | set(me_installs), me_subs=sent, me_tags=me_tags,
                 release_list=rel, release_status=status, s3=s3, log=log)


def _flip_reasons(rs) -> dict:
    """A flip group's reroute kinds (1.4.11: a flip's `why` is "t", "r", or "r" and the kind, e.g. "rfloor"), most first."""
    out: dict = {}
    for r in rs:
        w = str(r.get("why") or "")
        k = "same route" if w == "t" else (w[1:] or "unknown") if w.startswith("r") else (w or "unknown")
        out[k] = out.get(k, 0) + 1
    return dict(sorted(out.items(), key=lambda kv: -kv[1]))
