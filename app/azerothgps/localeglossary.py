"""The translation glossary: the game's own words for its terms in each client language (Track B, 1.4.10).

The addon's text (addon/AzerothGPS/Locales/<locale>.lua) names game things: the Hearthstone, a Flight Master, an
Innkeeper, Herbalism. A translation should call them what the game calls them, or a player reading "Pierre de foyer"
in their bags reads something else in our directions. The client's own strings are the glossary:

- GlobalStrings (the client's DB2 of its UI text: the minimap tracking menu's "Flight Master", "Innkeeper", ...), by
  its BaseTag;
- ItemSparse, by item ID, for a term that is an item's name (the Hearthstone, as the bags and our Use button show it;
  not spell 8690's name, which esES has as "Descorazonado").

Where they come from, per language, read only, never shipped:
- the local client's CASC storage (dbfilesclient/globalstrings.db2, its layout in extract/dbd/) for every language whose
  files the install holds on disk (an enUS install keeps enUS, and here esMX and ptBR too);
- else wago.tools' DB2 export of the same client build, the source place_names.py uses:
    https://wago.tools/db2/<table>/csv?build=<build>&locale=<locale>
  saved as data/thirdparty/wago/<build>/<table>_<locale>.csv (never committed; `--fetch` gets the missing ones).
itIT has no client language of its own here (an Italian player's game is in English): none.

Out: app/azerothgps/data/locale_glossary.json, a few dozen short strings (never a dump of the tables), which
test_locale_glossary.py checks every locale file against without the client. `agps locale-glossary` reports what it
read and the translations that miss a term; `--write` writes the file.
"""
from __future__ import annotations

import csv
import json
import re
import struct
import urllib.request
from pathlib import Path

from .paths import ADDON_DIR

GLOSSARY = Path(__file__).parent / "data" / "locale_glossary.json"
LOCALES_DIR = ADDON_DIR / "Locales"
BUILD = "1.60.1.71309"
SOURCE = Path("thirdparty") / "wago"
# (the game's client languages with a locale file of ours; itIT's game text is the English)
LOCALES = ("deDE", "esES", "esMX", "frFR", "koKR", "ptBR", "ruRU", "zhCN", "zhTW")
CASC_LOCALES = {"enUS": 0x2, "koKR": 0x4, "frFR": 0x10, "deDE": 0x20, "zhCN": 0x40, "esES": 0x80, "zhTW": 0x100,
                "esMX": 0x1000, "ruRU": 0x2000, "ptBR": 0x4000}
# (the tables read; those with a file here are read from the local client where it has that language, ItemSparse's
# hundred-odd columns have no layout of ours: always the export)
TABLES = ("GlobalStrings", "ItemSparse")
TABLE_FILES = {"GlobalStrings": "dbfilesclient/globalstrings.db2"}

# The terms: the English as our keys say it (matched as whole words, any case), and where the game's own word is.
# Kept to names of things (services, professions, the Hearthstone), whose translation is one fixed word in the game;
# not everyday words (quest, raid, dungeon, boat) that our sentences inflect, join or say otherwise on purpose.
TERMS = [
    {"term": "Hearthstone", "table": "ItemSparse", "key": 6948},
    {"term": "Flight Master", "table": "GlobalStrings", "key": "MINIMAP_TRACKING_FLIGHTMASTER"},
    {"term": "Innkeeper", "table": "GlobalStrings", "key": "MINIMAP_TRACKING_INNKEEPER"},
    {"term": "Stable Master", "table": "GlobalStrings", "key": "MINIMAP_TRACKING_STABLEMASTER"},
    {"term": "Auctioneer", "table": "GlobalStrings", "key": "MINIMAP_TRACKING_AUCTIONEER"},
    {"term": "Banker", "table": "GlobalStrings", "key": "MINIMAP_TRACKING_BANKER"},
    {"term": "Mailbox", "table": "GlobalStrings", "key": "MINIMAP_TRACKING_MAILBOX"},
    {"term": "Herbalism", "table": "GlobalStrings", "key": "HERBALISM"},
    {"term": "Mining", "table": "GlobalStrings", "key": "MINING"},
    {"term": "Skinning", "table": "GlobalStrings", "key": "SKINNING"},
    {"term": "Fishing", "table": "GlobalStrings", "key": "FISHING"},
]


# ---------------------------------------------------------------------------------------------------- reading
def _casc_rows(casc, listfile, table: str, locale: str) -> dict | None:
    """{ key: text } of `table` in `locale` from the local client, or None when that language's file isn't on disk."""
    from .extract.casc import CONTENT_LOW_VIOLENCE, CONTENT_NO_NAME_HASH
    from .extract.db2 import read_db2

    fdid = listfile.id(TABLE_FILES[table])
    want = CASC_LOCALES[locale]
    data = casc.read_ckey(bytes.fromhex(casc.build_config["root"][0]))
    pos, version = 0, 0
    if data[:4] == b"TSFM":
        hdr_size, version = struct.unpack_from("<II", data, 4)
        pos = 0x18 if hdr_size == 0x18 else 12
    ckey = None
    while pos < len(data) and ckey is None:
        (n,) = struct.unpack_from("<I", data, pos)
        if version >= 2:
            loc, u1, u2, u3 = struct.unpack_from("<IIIB", data, pos + 4)
            content = u1 | u2 | (u3 << 17)
            pos += 17
        else:
            content, loc = struct.unpack_from("<II", data, pos + 4)
            pos += 12
        deltas = struct.unpack_from(f"<{n}i", data, pos)
        pos += 4 * n
        ckeys = pos
        pos += 16 * n
        if not (content & CONTENT_NO_NAME_HASH):
            pos += 8 * n
        if content & CONTENT_LOW_VIOLENCE or not (loc & want):
            continue
        f = -1
        for i, d in enumerate(deltas):
            f += d + 1
            if f == fdid:
                ckey = data[ckeys + 16 * i: ckeys + 16 * (i + 1)]
                break
    if ckey is None or not casc._on_disk(ckey):
        return None
    dbd = Path(__file__).parent / "extract" / "dbd" / f"{table}.dbd"
    rows = read_db2(casc.read_ckey(ckey, zero_encrypted=True), dbd)
    return {r["BaseTag"]: r["TagText_lang"] for r in rows}


def _csv_rows(path: Path, table: str, keys: set) -> dict:
    """{ key: text } of an export, only the terms' keys."""
    csv.field_size_limit(1 << 26)
    with open(path, encoding="utf-8", newline="") as f:
        if table == "GlobalStrings":
            return {r["BaseTag"]: r["TagText_lang"] for r in csv.DictReader(f) if r["BaseTag"] in keys}
        return {int(r["ID"]): r["Display_lang"] for r in csv.DictReader(f) if int(r["ID"]) in keys}


def wago_url(table: str, locale: str, build_id: str = BUILD) -> str:
    return f"https://wago.tools/db2/{table}/csv?build={build_id}&locale={locale}"


def read_tables(data_dir: Path, wow_path: Path | None = None, product: str = "wowf", fetch: bool = False,
                build_id: str = BUILD, log=print) -> tuple[dict, dict]:
    """{ table: { locale: { key: text } } } for the terms' tables, and { locale: its source }."""
    casc = listfile = None
    if wow_path is not None:
        try:
            from .extract.casc import CascStorage, Listfile
            casc = CascStorage(wow_path, product)
            listfile = Listfile(data_dir / "ref" / "listfile.csv")
            if casc.version != build_id:
                log(f"note: the client is {casc.version}, the glossary's build {build_id}")
        except Exception as e:  # (no client here: the exports alone)
            log(f"no local client ({e}): wago.tools' exports only")
            casc = None
    out: dict = {t: {} for t in TABLES}
    sources: dict = {}
    src_dir = data_dir / SOURCE / build_id
    for loc in ("enUS",) + LOCALES:
        for table in TABLES:
            keys = {t["key"] for t in TERMS if t["table"] == table}
            rows = _casc_rows(casc, listfile, table, loc) if casc is not None and table in TABLE_FILES else None
            how = "the local client's CASC"
            if rows is None:
                path = src_dir / f"{table}_{loc}.csv"
                if not path.exists() and fetch:
                    path.parent.mkdir(parents=True, exist_ok=True)
                    log(f"fetching {wago_url(table, loc, build_id)}")
                    with urllib.request.urlopen(wago_url(table, loc, build_id), timeout=120) as r:
                        path.write_bytes(r.read())
                if not path.exists():
                    raise FileNotFoundError(f"{loc} {table}: not in the local client; save {wago_url(table, loc, build_id)}"
                                            f" as {path} (or run with --fetch)")
                rows = _csv_rows(path, table, keys)
                how = f"wago.tools {build_id}"
            out[table][loc] = {k: v for k, v in rows.items() if k in keys}
            sources.setdefault(loc, set()).add(how)
    return out, {loc: " + ".join(sorted(v)) for loc, v in sources.items()}


def build(tables: dict, sources: dict, build_id: str = BUILD) -> dict:
    """The glossary file's content."""
    terms = []
    for t in TERMS:
        texts = {loc: (tables[t["table"]][loc].get(t["key"]) or "").strip() for loc in ("enUS",) + LOCALES}
        if texts["enUS"].lower() != t["term"].lower():
            raise ValueError(f"{t['table']} {t['key']} is {texts['enUS']!r} in enUS, not {t['term']!r}")
        terms.append({"term": t["term"], "table": t["table"], "key": t["key"], "text": texts})
    return {"build": build_id, "sources": dict(sorted(sources.items())), "terms": terms}


def write(glossary: dict, path: Path = GLOSSARY) -> None:
    path.write_text(json.dumps(glossary, ensure_ascii=False, indent=1) + "\n", encoding="utf-8", newline="\n")


def load(path: Path = GLOSSARY) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


# ---------------------------------------------------------------------------------------------------- checking
# Accepted other forms of a term, by locale and term: where the game's word can't stand as is in our sentence (a
# German or Russian case ending, a French plural or elision). Each is a stem or form the game's word takes in the
# language's grammar, never another word. test_locale_glossary.py checks each is used somewhere.
FORMS: dict[str, dict[str, list[str]]] = {
    "deDE": {"Fishing": ["Angel"]},  # (a compound: the game's fishing trainers are "Angellehrer")
    "esES": {"Flight Master": ["maestros de vuelo"]},  # (plural)
    "esMX": {"Flight Master": ["maestros de vuelo"]},
    "frFR": {"Flight Master": ["maîtres de vol"]},
    "ptBR": {"Flight Master": ["mestres de voo"]},
    "ruRU": {  # (the genitive case: "with the Hearthstone", "the Herbalism trainer")
        "Hearthstone": ["камня возвращения"],
        "Flight Master": ["распорядител"],  # (the stem: every case and the plural)
        "Herbalism": ["травничеств"],
        "Mining": ["горного дела"],
        "Skinning": ["снятия шкур"],
        "Fishing": ["рыбной ловли"],
    },
}
# English phrases where a term's word isn't the term: a mining node is an ore vein, not the profession; an NPC's own
# name (Innkeeper Farley) is the game's NPC data's to translate (Data/NpcNames/), not the glossary's.
NOT_THE_TERM: dict[str, list[str]] = {
    "Mining": ["Mining node"],
    "Innkeeper": ["Innkeeper Farley"],
}

# Terms the game's tables have no one string for, kept by hand, by locale: the English words (a regex) whose
# translation must use one of `words` and match none of the regexes in `never`. From players who play in that language (item 238:
# "Adern" for ore veins reads wrong to a German player; the game's German nodes are "...vorkommen").
HAND_TERMS: dict[str, list[dict]] = {
    "deDE": [
        {"term": "ore vein", "match": r"\bveins?\b|\bore nodes?\b", "words": ["Erzvorkommen", "Vorkommen"],
         "never": [r"(?<![a-zäöüß])adern?\b|(erz|kupfer|zinn|silber|gold|eisen|mithril|thorium)adern?\b"]},  # (Ader, Adern, Kupferader; not "gerader")
        {"term": "herb node", "match": r"\bherb nodes?\b", "words": ["Kräutervorkommen", "Kraut", "Kräuter"]},
    ],
}

_LINE = re.compile(r'^L\["((?:[^"\\]|\\.)*)"\]\s*=\s*"((?:[^"\\]|\\.)*)"\s*$')


def locale_pairs(locale: str, locales_dir: Path = LOCALES_DIR) -> list[tuple[str, str]]:
    """(English key, translation) of each line of a locale file."""
    out = []
    for line in (locales_dir / f"{locale}.lua").read_text(encoding="utf-8").splitlines():
        m = _LINE.match(line.strip())
        if m:
            out.append((m.group(1), m.group(2)))
    return out


def _has_term(english: str, term: str) -> bool:
    for phrase in NOT_THE_TERM.get(term, []):
        english = re.sub(re.escape(phrase), "", english, flags=re.I)
    return re.search(r"(?<![A-Za-z])" + re.escape(term) + r"(?![A-Za-z])", english, re.I) is not None


def misses(glossary: dict, locale: str, locales_dir: Path = LOCALES_DIR) -> list[tuple[str, str, str, str]]:
    """(term, the game's word, English key, translation) for each translation that lacks the game's word."""
    out = []
    pairs = locale_pairs(locale, locales_dir)
    for t in glossary["terms"]:
        word = t["text"].get(locale) or ""
        if not word:
            continue
        ok_forms = [word.casefold()] + [f.casefold() for f in FORMS.get(locale, {}).get(t["term"], [])]
        for en, tr in pairs:
            if not _has_term(en, t["term"]) or tr == en:
                continue
            low = tr.casefold()
            if not any(f in low for f in ok_forms):
                out.append((t["term"], word, en, tr))
    for h in HAND_TERMS.get(locale, []):
        for en, tr in pairs:
            if tr == en or not re.search(h["match"], en, re.I):
                continue
            low = tr.casefold()
            bad = [w for w in h.get("never", []) if re.search(w, tr, re.I)]
            if bad or not any(w.casefold() in low for w in h["words"]):
                out.append((h["term"], h["words"][0], en, tr))
    return out
