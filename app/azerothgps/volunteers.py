"""The data volunteers' submissions into candidates (AzerothGPS 1.4.6, items 187/194; docs/volunteers.md section 7).

`agps volunteers import FILES... [--out report.json]`. A file is one submission: the website's stored object
({"meta": {...}, "data": "<packed records>"}, aws/COLLECT.md in AzerothGPS-Website) or a Scout export ("AGPSC1\\n"
and the packed records). Records are unpacked as the addon packs them (VolunteersComm.lua's V.Pack, base 36).

Per NPC id and continent, sightings within CLUSTER_YD of each other are one place. Who reported a place: the record's
tags (hashes of the players who handed it over, never names), else the submission itself (its companion-app install
id, else its credit name, else its id). A place is ACCEPTED with at least MIN_REPORTERS independent reporters,
else PENDING (Kooki3z 2026-12-01: 3; 2026-12-02: 1 for now, till there's the volume to ask 3 again: the one setting,
`--min-reporters` on `agps volunteers import` and `dashboard`; the reporter count stays in every output). Its spot:
the mean of its most precise sightings; its height: their median; a place spread over more than PATROL_YD is marked
a patrol. Nothing is written into Data/ here: `agps volunteers review` (volunteer_review.py, run daily) puts the
accepted finds into the data, holds the doubtful ones for Kooki3z and lists the rest (guards among them).

The typed records (Kooki3z 2026-12-02, "Just say data volunteer"; the addon's VolunteersComm.lua V.TYPES, uploads
headed "AGPSC2"): objects (crafting stations, mailboxes, meeting stones, portals, moonwells, braziers, barber chairs,
guild vaults), NPCs worth their own line (rares, bosses and their kills, elites in the world, flight masters, spirit
healers, innkeepers, guards, librarians as "library", barbers), links (a portal or an instance's door: from where to where) and route flips (a route that turned back on a
player following it: a wrong floor's sign). Objects, NPC lines and links are places as the NPCs' are (the same
MIN_REPORTERS rule); flips are listed grouped by place as "possible floor issues" for us to look at, never shipped.
A camp's objects (WoW Forever's Camping: set down by a player, gone when they leave; PLACED_OBJECTS, PLACED_NAMES) are
never places: an older build noted them. The accepted libraries, barbers and guild vaults go into the search with
`agps craft-stations --volunteers REPORT` (craftstations.volunteer_rows).
"""

from __future__ import annotations

import json
import math
import re
from pathlib import Path
from statistics import median

HEADER = "AGPSC1\n"
HEADER2 = "AGPSC2\n"
HEADERS = (HEADER, HEADER2)
# 1.4.8 (the 2026-12-05 audit's C9): "AGPSC3 <addon version> <locale>" on its own line (VolunteersComm.lua V.Header3)
HEADER3 = re.compile(r"^AGPSC3 ([0-9A-Za-z.\-]{1,20}) ([A-Za-z]{4})\n")


def split_header(text: str) -> tuple[dict, str]:
    """({"format": 1-3, "addon": version, "locale": ...} or {}, the packed records) of an upload's text."""
    text = text or ""
    m = HEADER3.match(text)
    if m:
        return {"format": 3, "addon": m[1], "locale": m[2]}, text[m.end():]
    for i, h in enumerate(HEADERS):
        if text.startswith(h):
            return {"format": i + 1}, text[len(h):]
    return {}, text


def has_header(text: str) -> bool:
    return bool(split_header(text)[0])
MIN_REPORTERS = 1  # (the accept threshold: 3 once the volume's there; --min-reporters)
CLUSTER_YD = 40.0
FLIP_GROUP_YD = 20.0
PATROL_YD = 30.0
_B36 = re.compile(r"^-?[0-9a-z]+$")
# A camp's objects (1.4.6: the client's SpellEffect summoning them, most needing the Camping Fire spell focus), by id
# and by a lit campfire's name. Keep in step with the addon's VolunteersPlaces.lua V.PLACED_OBJECTS, V.PLACED_NAMES.
PLACED_OBJECTS = frozenset({
    29784, 31511, 469888, 528996, 529148, 529161, 573022, 573385, 612073, 612082, 612087, 612088, 612090, 612091,
    612092, 612110, 612120, 612122, 612123, 612125, 612130, 612132, 612134, 612136, 612139, 612140, 612142, 612143,
    612145, 612275, 612350, 612351, 630660, 630674, 650136, 650137, 651948, 651950, 651952, 651953, 651954, 651955,
    651956, 654285, 665365, 706458, 706992, 706993, 706994})
PLACED_NAMES = frozenset({"basic campfire", "bright campfire", "journeyman campfire", "expert campfire"})


def placed(r: dict) -> bool:
    """Whether object record `r` is a camp's (never a place)."""
    return r.get("oid") in PLACED_OBJECTS or (r.get("name") or "").lower() in PLACED_NAMES


def from36(s: str):
    if not s or not _B36.match(s):
        return None
    return -int(s[1:], 36) if s.startswith("-") else int(s, 36)


def unpack(text: str) -> list[dict]:
    """The records in a packed text; malformed or out-of-range ones left out (as V.Unpack)."""
    out = []
    for item in (text or "").split(";"):
        f = item.split(",")
        if item.startswith("!") or len(f) not in (12, 13):
            continue
        r = {"id": from36(f[0]), "cont": from36(f[1]), "x": from36(f[2]), "y": from36(f[3]),
             "z": from36(f[4]) if f[4] else None, "prec": from36(f[5]), "react": from36(f[6]) if f[6] else None,
             "level": from36(f[7]) if f[7] else None, "first": from36(f[8]), "last": from36(f[9]), "n": from36(f[10]),
             "name": f[11], "tags": [t for t in f[12].split("+") if _B36.match(t)][:8] if len(f) == 13 else []}
        ok = (r["id"] and 0 < r["id"] < 10_000_000 and r["cont"] is not None and r["x"] is not None
              and r["y"] is not None and r["prec"] and 0 < r["prec"] <= 100 and r["first"] is not None
              and r["last"] is not None and r["n"] and r["n"] > 0 and r["name"] and len(r["name"]) <= 64
              and abs(r["x"]) <= 200_000 and abs(r["y"]) <= 200_000 and (r["level"] is None or r["level"] <= 200)
              and (r["react"] is None or 1 <= r["react"] <= 8))
        if ok:
            r["x"], r["y"] = r["x"] / 10, r["y"] / 10
            if r["z"] is not None:
                r["z"] /= 10
            out.append(r)
    return out


# The typed records, field by field as the addon's V.TYPES (k a word, n a whole number >= 0, i a whole number, c a
# coordinate or height in tenths, p a precision 1-100, l a level -1..200, s a name, g a route's first legs; "?" may be
# empty). Keep in step with VolunteersComm.lua and the website's lambda/report.py.
TYPES = {
    # an NPC's sighting with its place (1.4.6's spots, Kooki3z 2026-12-02): the map id, the height AzerothGPS believed
    # the player was at and its source (floor, grid, ground), indoors or out ("in"/"out"), zone and subzone. Read with
    # the plain records (places()), keyed by NPC, instance and map: Dalaran is its own map with instance 0.
    "n": ("records", ["id:n", "cont:i", "x:c", "y:c", "z:c?", "zsrc:k?", "io:k?", "prec:p", "map:n?", "react:n?",
                      "level:l?", "first:n", "last:n", "n:n", "name:s", "zone:s?", "sub:s?", "fg:k?", "pf:k?"]),
    "o": ("objects", ["kind:k", "oid:n?", "cont:i", "x:c?", "y:c?", "z:c?", "prec:p", "map:n?", "first:n", "last:n",
                      "n:n", "name:s", "sub:s?"]),
    "u": ("notable", ["kind:k", "id:n", "cont:i", "x:c?", "y:c?", "z:c?", "prec:p", "map:n?", "level:l?", "cls:k?",
                      "ex:n?", "first:n", "last:n", "n:n", "name:s", "sub:s?"]),
    "l": ("links", ["kind:k", "c1:i", "x1:c?", "y1:c?", "z1:c?", "m1:n?", "c2:i", "x2:c?", "y2:c?", "z2:c?", "m2:n?",
                    "first:n", "last:n", "n:n", "name:s?"]),
    "f": ("flips", ["cont:i", "x:c", "y:c", "z:c?", "map:n?", "zb:c?", "za:c?", "dc:i?", "dx:c?", "dy:c?", "dz:c?",
                    "why:k", "first:n", "last:n", "n:n", "legs:g?", "sub:s?"]),
    # an NPC's own info, one per id (1.4.8, the audit's C1): its title, its faction (a, h, n), its services as
    # Data/Npcs.lua's letters, its trainer kind (class, trade), its flight node, the quests it offers and takes, the
    # levels seen, its creature type (the client's word)
    "i": ("npcinfo", ["id:n", "name:s", "title:s?", "fg:k?", "svc:k?", "tk:k?", "node:n?", "qo:q?", "qt:q?", "lmin:l?",
                      "lmax:l?", "ctype:s?", "first:n", "last:n", "n:n"]),
    # what a vendor sells, one per id (1.4.8: the merchant window's item ids)
    "v": ("vendors", ["id:n", "name:s", "items:q", "first:n", "last:n", "n:n"]),
    # a guide's NPC our data misses (1.4.11, item 279): "missing" (none of that name near the guide's point), "far"
    # (ours farther off) or "seen" (the player then targeted or talked to it: its real spot nx, ny, nz within prec);
    # the guide's point and map, its creature id when known, the guide ("rxp"), the subzone. Listed by the review for
    # the NPC data to be filled in; never shipped as it is (the spot ships from its sighting, "n")
    "g": ("guidenpcs", ["kind:k", "id:n?", "cont:i", "x:c", "y:c", "map:n?", "nx:c?", "ny:c?", "nz:c?", "prec:p?",
                        "first:n", "last:n", "n:n", "name:s", "guide:k?", "sub:s?"]),
    # a cave's way in (1.4.16, Kooki3z 2026-12-17: "we need to track for new cave entrances"): where the player went
    # indoors ("in") or out ("out") with no way in known near, the height AzerothGPS believed, the map, the way they went
    # (degrees, 0 north, counter-clockwise), "cave" over a known cave's cells (ck: the number of its key, "cave<ck>") or
    # "open", the subzone. The review ships a spot two players (or Kooki3z) agree on: volunteer_caves.py
    "e": ("caveways", ["kind:k", "cont:i", "x:c", "y:c", "z:c?", "map:n?", "dir:n?", "at:k?", "ck:n?", "first:n",
                       "last:n", "n:n", "sub:s?"]),
}
# (the types that are no places of the NPC kind: an NPC's info and stock, a guide's NPC, a cave's way in; typed_places
# and the dashboard's finds leave them out, the review reads them on their own)
NOT_PLACES = frozenset({"i", "v", "g", "e"})
# A type's field count before 1.4.8 (an older addon's record of that length still reads, the newer fields empty):
# "n" gained fg (the NPC's faction) and pf (the reporter's), the audit's C2.
LEGACY = {"n": 17}
LIST_MAX = 160  # ("q": a list of whole numbers, base 36 split by "/")
_LIST = re.compile(r"^[0-9a-z]{1,6}(?:/[0-9a-z]{1,6})*$")
_WORD = re.compile(r"^[a-z]{1,12}$")
_LEGS = re.compile(r"^[0-9a-z:/\-]{0,160}$")
_TAG = re.compile(r"^[0-9a-z]{1,8}$")


def _dec(kind: str, s: str):
    """A field's value, or ValueError."""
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
    if kind == "q":
        if not _LIST.match(s) or s.count("/") >= LIST_MAX:
            raise ValueError(kind)
        return [int(x, 36) for x in s.split("/")]
    v = from36(s)
    if v is None or (kind == "n" and v < 0) or (kind == "c" and abs(v) > 200_000) or (kind == "p" and not 1 <= v <= 100) \
            or (kind == "l" and not -1 <= v <= 200):
        raise ValueError(kind)
    return v / 10 if kind == "c" else v


def unpack_typed(item: str) -> dict | None:
    """One typed record ("!o,...") as a dict with "t", or None when anything in it is off (as V.UnpackTyped)."""
    f = item.split(",")
    t = f[0][1:] if f[0].startswith("!") else ""
    if t not in TYPES:
        return None
    spec = TYPES[t][1]
    if len(f) not in (len(spec) + 1, len(spec) + 2):
        old = LEGACY.get(t)
        if not old or len(f) not in (old + 1, old + 2):
            return None
        spec = spec[:old]  # (an older addon's form: the newer fields empty)
    r = {"t": t, **{fs.split(":")[0]: None for fs in TYPES[t][1][len(spec):]}}
    try:
        for fs, s in zip(spec, f[1:]):
            name, kind = fs.split(":")
            opt = kind.endswith("?")
            kind = kind.rstrip("?")
            if s == "":
                if not opt:
                    return None
                r[name] = None
            else:
                r[name] = _dec(kind, s)
    except ValueError:
        return None
    if r.get("n") is not None and r["n"] < 1:
        return None
    tags = f[len(spec) + 1].split("+") if len(f) == len(spec) + 2 else []
    if any(not _TAG.match(x) for x in tags):
        return None
    r["tags"] = tags[:8]
    return r


def unpack_typed_all(text: str) -> dict[str, list[dict]]:
    """Every typed record in a packed text, by type letter."""
    out: dict[str, list[dict]] = {t: [] for t in TYPES}
    for item in (text or "").split(";"):
        if item.startswith("!"):
            r = unpack_typed(item)
            if r:
                out[r["t"]].append(r)
    return out


def read_typed(path: Path) -> tuple[str, dict[str, list[dict]]]:
    """(who submitted it, its typed records by type) of one file."""
    text = Path(path).read_text(encoding="utf-8")
    if has_header(text):
        return f"file:{Path(path).name}", unpack_typed_all(split_header(text)[1])
    d = json.loads(text)
    meta = d.get("meta") or {}
    who = (f"install:{meta['install']}" if meta.get("install") else f"credit:{meta['credit'].lower()}"
           if meta.get("credit") else f"sub:{Path(path).stem}")
    return who, unpack_typed_all(split_header(d.get("data") or "")[1])


# Who reported a record (AzerothGPS 1.4.7: Collectors share with each other, so one record can come in through several
# submissions). A tagged record counts its tags, a set, so the same record arriving via several Collectors counts its
# reporters once. An untagged one is its own uploader's ("who"), unless the same record turns up elsewhere carrying
# exactly one tag: then that tag is its reporter's (a volunteer's own record gets their tag as it's handed on, while
# their own app may have uploaded it untagged before), so one player isn't counted twice, by install and by tag.
_SIG_FIELDS = {"n": ("id",), "o": ("kind",), "u": ("kind", "id"), "l": ("kind", "c1", "c2"), "f": (), "i": ("id",),
               "v": ("id",), "g": ("name",), "e": ("kind",)}


def _sig(t: str, r: dict) -> tuple:
    return (t, *(r.get(k) for k in _SIG_FIELDS.get(t, ())), r.get("cont", r.get("c1")), r.get("first"))


def self_tags(pairs) -> dict[tuple, str]:
    """{signature: tag} of the records (`pairs`: (type letter, record), an NPC sighting's "n") carrying one tag, where
    that signature has only the one."""
    seen: dict[tuple, set] = {}
    for t, r in pairs:
        tags = r.get("tags") or []
        if len(tags) == 1 and r.get("first") is not None:
            seen.setdefault(_sig(t, r), set()).add(tags[0])
    return {k: next(iter(v)) for k, v in seen.items() if len(v) == 1}


def reporters_of(t: str, r: dict, who: str, alias: dict[tuple, str]) -> set:
    """The reporters of record `r` (type `t`) in submission `who`."""
    if r.get("tags"):
        return set(r["tags"])
    tag = alias.get(_sig(t, r)) if r.get("first") is not None else None
    return {tag} if tag else {who}


def _copy_key(t: str, r: dict) -> tuple | None:
    """What makes two records copies of one sighting: type, id/kind, place's 20 yd cell, level, first and last seen."""
    if r.get("first") is None or r.get("last") is None:
        return None
    x, y = (r.get("x1"), r.get("y1")) if t == "l" else (r.get("x"), r.get("y"))
    cell = (math.floor(x / 20), math.floor(y / 20)) if x is not None and y is not None else None
    return (*_sig(t, r), cell, r.get("level"), r.get("last"))


def same_reporters(entries: list[tuple[str, dict, set]]) -> list[set]:
    """`entries` (type letter, record, its reporters) with the reporters of copies of one sighting made one: two copies
    (_copy_key: same NPC or kind, cell, level, first and last seen) each with a single reporter are the same player
    under two names. One player's records can carry two tags (1.4.7 test builds tagged their own "First-Realm" while
    Collectors hearing them tag "First Surname"), which counted as two independent reporters. A record with several
    tags is a Collector's merge of several players and stays as it is; an untagged record is its uploader's own
    (two uploaders' are two players, and self_tags already joins one to its tagged copies)."""
    parent: dict[str, str] = {}

    def find(a: str) -> str:
        while parent.get(a, a) != a:
            parent[a] = parent.get(parent[a], parent[a])
            a = parent[a]
        return a

    first_of: dict[tuple, str] = {}
    for t, r, rep in entries:
        k = _copy_key(t, r) if len(rep) == 1 and len(r.get("tags") or ()) == 1 else None
        if k is None:
            continue
        (one,) = rep
        if k in first_of:
            a, b = find(first_of[k]), find(one)
            if a != b:
                parent[max(a, b)] = min(a, b)
        else:
            first_of[k] = one
    if not parent:
        return [rep for _, _, rep in entries]
    return [{find(x) for x in rep} for _, _, rep in entries]


def _cluster(items: list[tuple[dict, set]], xy, yd: float) -> list[list[tuple[dict, set]]]:
    groups: list[list[tuple[dict, set]]] = []
    for s in items:
        p = xy(s[0])
        for g in groups:
            if p is None and xy(g[0][0]) is None or p is not None and any(
                    (q := xy(t[0])) is not None and math.hypot(p[0] - q[0], p[1] - q[1]) <= yd for t in g):
                g.append(s)
                break
        else:
            groups.append([s])
    return groups


def typed_places(subs: list[tuple[str, dict[str, list[dict]]]],
                 min_reporters: int | None = None) -> dict[str, list[dict]]:
    """Objects, NPC lines and links as places (CLUSTER_YD; MIN_REPORTERS independent reporters accept one); the flips
    grouped by place (their map and subzone, then FLIP_GROUP_YD), most reports first."""
    out: dict[str, list[dict]] = {}
    alias = self_tags((t, r) for _, recs in subs for t, rs in recs.items() for r in rs)
    every = [(t, r, reporters_of(t, r, who, alias)) for who, recs in subs for t, rs in recs.items() for r in rs]
    reps = {id(r): rep for (_, r, _), rep in zip(every, same_reporters(every))}
    for t, (name, _) in TYPES.items():
        if t == "n" or t in NOT_PLACES:
            continue  # (the NPC sightings: places(); an NPC's info and stock are no places: npc_info(); NOT_PLACES)
        by: dict[tuple, list[tuple[dict, set]]] = {}
        for who, recs in subs:
            for r in recs.get(t, []):
                if t == "o" and placed(r):
                    continue  # (a camp's: an older build noted them)
                rep = reps[id(r)]
                if t == "o":
                    key = (r["kind"], r["cont"])
                elif t == "u":
                    key = (r["kind"], r["id"], r["cont"])
                elif t == "l":
                    key = (r["kind"], r["c1"], r["c2"], r.get("name") or "")
                else:
                    key = (r["cont"], r.get("map"), r.get("sub") or "")
                by.setdefault(key, []).append((r, rep))
        rows = []
        for key, items in sorted(by.items(), key=lambda kv: str(kv[0])):
            if t == "l":
                xy = (lambda r: (r["x1"], r["y1"]) if r.get("x1") is not None else None)
            else:
                xy = (lambda r: (r["x"], r["y"]) if r.get("x") is not None else None)
            for g in _cluster(sorted(items, key=lambda s: (xy(s[0]) or (0, 0))), xy,
                              FLIP_GROUP_YD if t == "f" else CLUSTER_YD):
                rs = [r for r, _ in g]
                who = set().union(*(w for _, w in g))
                names = sorted({r.get("name") or "" for r in rs}, key=lambda n: -sum(r["n"] for r in rs if (r.get("name") or "") == n))
                pts = [xy(r) for r in rs if xy(r) is not None]
                row = {"type": name, "reporters": len(who), "sightings": len(rs), "seen": sum(r["n"] for r in rs),
                       "first": min(r["first"] for r in rs), "last": max(r["last"] for r in rs)}
                if pts:
                    row["x"] = round(sum(p[0] for p in pts) / len(pts), 1)
                    row["y"] = round(sum(p[1] for p in pts) / len(pts), 1)
                if t == "o":
                    zs = [r["z"] for r in rs if r.get("z") is not None]
                    row.update(kind=key[0], cont=key[1], name=names[0], z=round(median(zs), 1) if zs else None,
                               prec=min(r["prec"] for r in rs), ids=sorted({r["oid"] for r in rs if r.get("oid")}),
                               sub=next((r["sub"] for r in rs if r.get("sub")), None))
                elif t == "u":
                    zs = [r["z"] for r in rs if r.get("z") is not None]
                    row.update(kind=key[0], id=key[1], cont=key[2], name=names[0],
                               z=round(median(zs), 1) if zs else None, prec=min(r["prec"] for r in rs),
                               levels=sorted({r["level"] for r in rs if r.get("level") is not None}),
                               ex=sorted({r["ex"] for r in rs if r.get("ex") is not None}),
                               spots=len({(round(p[0] / 20), round(p[1] / 20)) for p in pts}),
                               sub=next((r["sub"] for r in rs if r.get("sub")), None))
                elif t == "l":
                    ends = [(r["c2"], r.get("x2"), r.get("y2"), r.get("z2"), r.get("m2")) for r in rs]
                    best = max(set(ends), key=ends.count)
                    row.update(kind=key[0], name=key[3], c1=key[1], z1=next((r["z1"] for r in rs if r.get("z1") is not None), None),
                               m1=next((r["m1"] for r in rs if r.get("m1") is not None), None),
                               to={"cont": best[0], "x": best[1], "y": best[2], "z": best[3], "map": best[4]})
                else:
                    row.update(cont=key[0], map=key[1], sub=key[2] or None,
                               floors=sorted({(r.get("zb"), r.get("za")) for r in rs}, key=str),
                               rebuilt=sum(1 for r in rs if str(r.get("why") or "").startswith("r")),
                               # (1.4.11: "r" plus the reroute's kind, Nav's N.NoteReroute: "roff", "rfloor", "rfaster"...)
                               reasons=_flip_reasons(rs),
                               dests=sorted({(r.get("dc"), r.get("dx"), r.get("dy"), r.get("dz")) for r in rs}, key=str)[:5],
                               legs=next((r["legs"] for r in rs if r.get("legs")), None))
                row["accepted"] = t != "f" and len(who) >= (MIN_REPORTERS if min_reporters is None else min_reporters)
                rows.append(row)
        if t == "f":
            rows.sort(key=lambda r: (-r["reporters"], -r["seen"]))
        out[name] = rows
    return out


SVC_LETTERS = "gqvftibasr"  # (Data/Npcs.lua's order: npcspots.SVC_ORDER, the addon's V.SVC_ORDER)
QUEST_MAX = 16


def npc_info(records) -> dict[int, dict]:
    """The "i" records (any order, every submission's) joined per NPC id as the addon's V.MERGE.i joins them: the
    services, quests and levels together; a title, faction, trainer kind, node or type the newest one's. Each with its
    reporters' tags ("tags") and "last"."""
    out: dict[int, dict] = {}
    for r in sorted(records, key=lambda r: r.get("last") or 0):
        nid = r.get("id")
        if not isinstance(nid, int):
            continue
        have = out.setdefault(nid, {"id": nid, "svc": "", "qo": [], "qt": [], "tags": set(), "last": 0})
        for k in ("name", "title", "fg", "tk", "node", "ctype"):
            if r.get(k) not in (None, ""):
                have[k] = r[k]
        got = set(have["svc"]) | set(r.get("svc") or "")
        have["svc"] = "".join(c for c in SVC_LETTERS if c in got)
        for k in ("qo", "qt"):
            for q in r.get(k) or []:
                if q not in have[k] and len(have[k]) < QUEST_MAX:
                    have[k].append(q)
        if r.get("lmin") is not None:
            have["lmin"] = min(have.get("lmin", r["lmin"]), r["lmin"])
        if r.get("lmax") is not None:
            have["lmax"] = max(have.get("lmax", r["lmax"]), r["lmax"])
        have["tags"] |= set(r.get("tags") or [])
        have["last"] = max(have["last"], r.get("last") or 0)
    return out


def vendor_lists(records) -> dict[int, list[int]]:
    """The "v" records' stock per NPC id: the newest list seen."""
    out: dict[int, tuple] = {}
    for r in records:
        nid, items = r.get("id"), r.get("items")
        if isinstance(nid, int) and items and (nid not in out or (r.get("last") or 0) >= out[nid][0]):
            out[nid] = (r.get("last") or 0, list(items))
    return {k: v[1] for k, v in out.items()}


def sightings(text: str) -> list[dict]:
    """The NPC sightings in a packed text: the plain records (an older build's: no map) and the typed ones ("!n")."""
    out = unpack(text)
    for r in unpack_typed_all(text)["n"]:
        out.append(dict(r))
    for r in out:
        for k in ("map", "zsrc", "io", "zone", "sub", "react", "level", "z", "fg", "pf"):
            r.setdefault(k, None)
    return out


def read(path: Path) -> tuple[str, list[dict]]:
    """(who submitted it, its NPC sightings) of one file."""
    text = Path(path).read_text(encoding="utf-8")
    if has_header(text):
        return f"file:{Path(path).name}", sightings(split_header(text)[1])
    d = json.loads(text)
    meta = d.get("meta") or {}
    who = (f"install:{meta['install']}" if meta.get("install") else f"credit:{meta['credit'].lower()}"
           if meta.get("credit") else f"sub:{Path(path).stem}")
    return who, sightings(split_header(d.get("data") or "")[1])


def places(subs: list[tuple[str, list[dict]]], min_reporters: int | None = None) -> list[dict]:
    """Every NPC's places: { id, name, cont, map, x, y, z, zsrc, io, prec, reporters, sightings, seen, levels, patrol,
    accepted, zone, sub }. Keyed by NPC, instance and map (Kooki3z 2026-12-02: Dalaran's spots, instance 0 near 0,0,
    are its own map's, never Eastern Kingdoms'); an older build's record has no map."""
    need = MIN_REPORTERS if min_reporters is None else min_reporters
    by_npc: dict[tuple, list[tuple[dict, set]]] = {}
    alias = self_tags(("n", r) for _, recs in subs for r in recs)
    every = [("n", r, reporters_of("n", r, who, alias)) for who, recs in subs for r in recs]
    reps = {id(r): rep for (_, r, _), rep in zip(every, same_reporters(every))}
    for who, recs in subs:
        for r in recs:
            reporters = reps[id(r)]
            by_npc.setdefault((r["id"], r["cont"], r.get("map")), []).append((r, reporters))
    out = []
    for (nid, cont, mapid), sights in sorted(by_npc.items(), key=lambda kv: (kv[0][0], kv[0][1], kv[0][2] or 0)):
        groups: list[list[tuple[dict, set]]] = []
        for s in sorted(sights, key=lambda s: (s[0]["x"], s[0]["y"])):
            for g in groups:
                if any(math.hypot(s[0]["x"] - t[0]["x"], s[0]["y"] - t[0]["y"]) <= CLUSTER_YD for t in g):
                    g.append(s)
                    break
            else:
                groups.append([s])
        for g in groups:
            rs = [r for r, _ in g]
            best = min(r["prec"] for r in rs)
            top = [r for r in rs if r["prec"] == best]
            zr = [r for r in top if r["z"] is not None] or [r for r in rs if r["z"] is not None]
            zs = [r["z"] for r in zr]
            zsrc = sorted({r.get("zsrc") for r in zr if r.get("zsrc")})
            who = set().union(*(w for _, w in g))
            names = sorted({r["name"] for r in rs}, key=lambda n: -sum(r["n"] for r in rs if r["name"] == n))
            spread = max((math.hypot(a["x"] - b["x"], a["y"] - b["y"]) for a in rs for b in rs), default=0.0)
            ios = [r.get("io") for r in rs if r.get("io")]
            out.append({"id": nid, "name": names[0], "cont": cont, "map": mapid,
                        "zone": next((r["zone"] for r in rs if r.get("zone")), None),
                        "sub": next((r["sub"] for r in rs if r.get("sub")), None),
                        "zsrc": zsrc[0] if len(zsrc) == 1 else ("+".join(zsrc) if zsrc else None),
                        "io": max(set(ios), key=ios.count) if ios else None,
                        "x": round(sum(r["x"] for r in top) / len(top), 1),
                        "y": round(sum(r["y"] for r in top) / len(top), 1),
                        "z": round(median(zs), 1) if zs else None, "prec": best, "reporters": len(who),
                        "sightings": len(rs), "seen": sum(r["n"] for r in rs),
                        "levels": sorted({r["level"] for r in rs if r["level"] is not None}),
                        "react": sorted({r["react"] for r in rs if r["react"] is not None}),
                        "patrol": spread > PATROL_YD, "accepted": len(who) >= need})
    return out


def mark_roaming(ps: list[dict], spots: dict[int, list[tuple]], table: dict[int, float]) -> None:
    """A place of an NPC we ship that is just it roaming about a shipped spot (Kooki3z 2026-12-02, item 214;
    npc_roam.new_spot, the addon's V.Roaming): marked "roaming", never accepted (nothing new to add)."""
    from .npc_roam import new_spot
    for p in ps:
        known = spots.get(p["id"])
        if known and not new_spot(p["id"], p["cont"], p["x"], p["y"], p["prec"], known, table):
            p["roaming"], p["accepted"] = True, False


def mark_known(ps: list[dict], shipped_ids: set[int], runs: list[tuple[int, int]]) -> None:
    """A place of one of the regular game's NPCs the server snapshot knows and we don't ship (1.4.7, Kooki3z 2026-12-04:
    "skip known NPCs entirely"; npc_known.skipped, the addon's V.SkipId): an older build's, marked "known", never
    accepted (known, skipped)."""
    from .npc_known import skipped
    for p in ps:
        if skipped(p["id"], shipped_ids, runs):
            p["known"], p["accepted"] = True, False


def run(paths: list[str], out: str | None = None, log=print, addon: Path | None = None,
        min_reporters: int | None = None) -> dict:
    need = MIN_REPORTERS if min_reporters is None else min_reporters
    from .npc_roam import roam_table, shipped_spots, FILE as ROAM_FILE
    subs = [read(Path(p)) for p in paths]
    typed = typed_places([read_typed(Path(p)) for p in paths], need)
    ps = places(subs, need)
    addon_dir = Path(addon) if addon else ROAM_FILE.parent.parent
    from .npc_known import known_table
    spots = shipped_spots(addon_dir)
    mark_roaming(ps, spots, roam_table(addon_dir / "Data" / "NpcRoam.lua"))
    mark_known(ps, {i for i, v in spots.items() if v}, known_table(addon_dir / "Data" / "NpcKnown.lua"))
    report = {"submissions": len(subs), "records": sum(len(r) for _, r in subs),
              "accepted": [p for p in ps if p["accepted"]],
              "pending": [p for p in ps if not p["accepted"] and not p.get("roaming") and not p.get("known")],
              "roaming": [p for p in ps if p.get("roaming")],
              "known": [p for p in ps if p.get("known")],
              "objects": typed["objects"], "notable": typed["notable"], "links": typed["links"],
              "possible_floor_issues": typed["flips"]}
    log(f"{report['submissions']} submissions, {report['records']} records: {len(report['accepted'])} places accepted "
        f"({need}+ reporters), {len(report['pending'])} pending, {len(report['roaming'])} shipped NPCs "
        f"roaming about their own spots (left out), {len(report['known'])} known, skipped (the regular game's NPCs "
        f"we don't ship: {sum(p['sightings'] for p in report['known'])} records)")
    for name in ("objects", "notable", "links"):
        rows = report[name]
        log(f"{name}: {sum(1 for r in rows if r['accepted'])} accepted, {sum(1 for r in rows if not r['accepted'])} pending")
        if name in ("objects", "notable") and rows:
            kinds: dict[str, int] = {}
            for r in rows:
                if r["accepted"]:
                    kinds[r["kind"]] = kinds.get(r["kind"], 0) + 1
            if kinds:
                log("  accepted by kind: " + ", ".join(f"{k} {n}" for k, n in sorted(kinds.items())))
    flips = report["possible_floor_issues"]
    log(f"possible floor issues (a route turned back on a player following it): {len(flips)} places")
    for f in flips[:50]:
        where = f.get("sub") or f"map {f.get('map')}"
        floors = ", ".join(f"{a}->{b}" for a, b in f["floors"][:3])
        log(f"  {where} (cont {f['cont']}, {f.get('x')}, {f.get('y')}): {f['seen']}x by {f['reporters']}, "
            f"floors {floors or '?'}{', rebuilt' if f['rebuilt'] else ''}")
    if out:
        Path(out).write_text(json.dumps(report, indent=1), encoding="utf-8")
        log(f"written {out}")
    return report


# The "?" Report a Problem button's reports (1.4.6, item 200 B) -----------------------------------------------------
# Each upload may carry the player's reports ("reports": kind, text, debug, version, at). `agps volunteers reports
# FILES [--file]` lists them, deduped (the same kind, line and debug text once), and with --file opens each new one as
# an issue in the private AzerothGPS repo (gh), remembered in data/volunteer_reports_filed.json so it's never filed
# twice. The debug text goes in a folded block; it has no names or chat (the addon's Debug.D.Text).
KIND_TITLES = {"route": "Wrong route", "missing": "Missing NPC or place", "map": "Map or UI problem",
               "performance": "Performance", "other": "Other"}
REPO = "AzerothGPS/AzerothGPS"


# Map marks (1.4.10, Track C item 3: Report a Problem's Mark the Map, the addon's VolunteersMarks.lua): up to MARKS_MAX
# lines of the debug text, each strictly "mark <n>: kind=<kind> cont=<level> x=<x> y=<y> z=<z or ->" (world yards); any
# other line, or a kind not in MARK_KINDS, is not a mark. In the filed issue as a table, and with --marks-out as GeoJSON
# points for whoever fixes the roads and walls (the road tools' overrides are GeoJSON too).
MARK_KINDS = {"road": "Road missing", "wall": "Wall here", "blocked": "Can't pass", "floor": "Wrong floor",
              "other": "Other"}
MARKS_MAX = 20
_NUM = r"-?\d{1,6}(?:\.\d)?"
_MARK = re.compile(rf"^\s*mark (\d{{1,2}}): kind=([a-z]+) cont=(-?\d{{1,6}}) x=({_NUM}) y=({_NUM}) z=(-|{_NUM})\s*$")


def marks_of(debug: str) -> list[dict]:
    """The map marks in a report's debug text: [{n, kind, cont, x, y, z (None: unknown)}], at most MARKS_MAX."""
    out = []
    for line in (debug or "").splitlines():
        m = _MARK.match(line)
        if not m or m.group(2) not in MARK_KINDS:
            continue
        z = None if m.group(6) == "-" else float(m.group(6))
        out.append({"n": int(m.group(1)), "kind": m.group(2), "cont": int(m.group(3)), "x": float(m.group(4)),
                    "y": float(m.group(5)), "z": z})
        if len(out) >= MARKS_MAX:
            break
    return out


def marks_geojson(reports: list[dict]) -> dict:
    """Every report's marks as GeoJSON points ([x, y] world yards, as the road overrides are), each with its kind,
    level, height, and the report's key, kind and line."""
    feats = []
    for r in reports:
        for m in marks_of(r.get("debug") or ""):
            props = {"mark": m["n"], "kind": m["kind"], "label": MARK_KINDS[m["kind"]], "continent": m["cont"],
                     "report": r.get("key"), "report_kind": r.get("kind"), "text": r.get("text") or ""}
            if m["z"] is not None:
                props["z"] = m["z"]
            feats.append({"type": "Feature", "geometry": {"type": "Point", "coordinates": [m["x"], m["y"]]},
                          "properties": props})
    return {"type": "FeatureCollection", "features": feats}


def _reports_in(p: str) -> list:
    """A file's reports: an upload's (the website's stored object, JSON), or a player's own saved file (AzerothGPS.lua
    in WTF, as the road watcher snapshots it: AzerothGPS_Collected's)."""
    if str(p).lower().endswith(".lua"):
        from .savedvars.parser import load_savedvariables
        col = load_savedvariables(Path(p)).get("AzerothGPS_Collected") or {}
        got = col.get("reports") if isinstance(col, dict) else None
        if isinstance(got, dict):  # (a Lua array read as a table keyed 1..n)
            got = [got[k] for k in sorted(got, key=lambda k: int(k) if str(k).isdigit() else 0)]
        return got if isinstance(got, list) else []
    text = Path(p).read_text(encoding="utf-8")
    if has_header(text):
        return []
    return json.loads(text).get("reports") or []


def reports_of(paths: list[str]) -> list[dict]:
    import hashlib
    seen, out = set(), []
    for p in paths:
        for r in _reports_in(p):
            if not isinstance(r, dict) or r.get("kind") not in KIND_TITLES:
                continue
            key = hashlib.sha256("\x00".join((r["kind"], r.get("text") or "", r.get("debug") or "")).encode()).hexdigest()[:16]
            if key in seen:
                continue
            seen.add(key)
            out.append(dict(r, key=key))
    return out


def issue_text(r: dict) -> tuple[str, str]:
    line = (r.get("text") or "").strip() or "(no description)"
    title = f"[Player report: {KIND_TITLES[r['kind']]}] {line[:80]}"
    body = (f"A player's **Report a Problem** (AzerothGPS {r.get('version') or '?'}), kind: "
            f"{KIND_TITLES[r['kind']]}.\n\n> {line}\n\n<details><summary>Debug text</summary>\n\n```\n"
            f"{(r.get('debug') or '').replace('```', '`` `')}\n```\n</details>\n\n(report {r['key']})")
    marks = marks_of(r.get("debug") or "")
    if marks:  # (Mark the Map, 1.4.10: where on the map, for whoever fixes roads and walls)
        title = f"[Player report: {KIND_TITLES[r['kind']]}, {len(marks)} map mark{'s' if len(marks) > 1 else ''}] {line[:80]}"
        rows = "\n".join(f"| {m['n']} | {MARK_KINDS[m['kind']]} | {m['cont']} | {m['x']:.1f} | {m['y']:.1f} | "
                         f"{'-' if m['z'] is None else format(m['z'], '.1f')} |" for m in marks)
        body = body.replace("\n\n<details>", "\n\n**Map marks** (world yards; `agps volunteers reports --marks-out FILE` "
                            "writes them as GeoJSON):\n\n| # | Kind | Level | x | y | z |\n|---|---|---|---|---|---|\n"
                            + rows + "\n\n<details>", 1)
    return title, body


def file_reports(paths: list[str], filed_path: Path, do_file: bool, log=print) -> list[dict]:
    import subprocess
    filed = json.loads(filed_path.read_text(encoding="utf-8")) if filed_path.exists() else {}
    new = [r for r in reports_of(paths) if r["key"] not in filed]
    log(f"{len(new)} new reports")
    for r in new:
        title, body = issue_text(r)
        log(f"  {title}")
        if do_file:
            got = subprocess.run(["gh", "issue", "create", "-R", REPO, "--title", title, "--body", body],
                                 capture_output=True, text=True, encoding="utf-8")
            if got.returncode != 0:
                log(f"  not filed: {got.stderr.strip()[:200]}")
                continue
            filed[r["key"]] = got.stdout.strip()
    if do_file:
        filed_path.write_text(json.dumps(filed, indent=1), encoding="utf-8")
    return new


def _flip_reasons(rs) -> dict:
    """A flip group's reroute kinds (1.4.11: a flip's `why` is "t", "r", or "r" and the kind, e.g. "rfloor"), most first."""
    out: dict = {}
    for r in rs:
        w = str(r.get("why") or "")
        k = "same route" if w == "t" else (w[1:] or "unknown") if w.startswith("r") else (w or "unknown")
        out[k] = out.get(k, 0) + 1
    return dict(sorted(out.items(), key=lambda kv: -kv[1]))
