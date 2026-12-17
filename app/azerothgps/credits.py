"""The website's thank-you list: the names data volunteers chose to be thanked by (`agps credits`).

The AzerothGPS Collector app and the website's upload page both send an optional "credit" with each upload: a name the
player typed "to thank on the website" (opt-in, editable, cleared on request). This brings the stored uploads down
(`aws s3 sync --delete` of the private bucket's collect/ folder into its own cache, so an upload the player deleted
drops out too; since `volunteers prune-bucket` takes imported uploads out of the bucket, run it with `--ledger`, its
collect_ledger.json: then the sync keeps what the cache has and drops only the players' deletes) and writes the list the site shows: AzerothGPS-Website's content/credits.json, {"names": [...],
"meta": {...}}. Only the chosen names go there: never an install id, a submission id, a date per name or anything else
from an upload. The website escapes them for HTML when it builds the page (sitegen/build.py credits_section).

The rules, in order:
1. One sender = one install id (the Collector app); an upload without one (the website's upload page) is its own sender.
   A sender's latest upload wins: an empty credit there means the player cleared it, and the name drops off.
2. The name trimmed; empty ones dropped; it must pass the app's own check (at most 24 characters, `[\\w .'-]+`).
3. The removal list: the website repo's credits-remove.txt, one name a line (# comments), matched without regard to
   case: a name taken out on request stays out whatever is sent later. It lives in the website repo, not here, so the
   names never reach this repo or the public community copy of it.
4. A basic profanity and slur list (stored ROT13 below, so the source doesn't spell them out) and names that pass as
   staff or as us (Blizzard, GM, Admin, AzerothGPS, Kooki3z...): dropped.
5. Exact duplicates without regard to case: one name once, however many installs sent it (the newest spelling kept).
6. The extras list: the website repo's credits-extra.txt, names thanked by hand for help that isn't an upload (a
   screenshot): kept at every refresh, still checked and still subject to the removal list.
7. Sorted alphabetically, without regard to case.

A release refreshes it (CLAUDE.md's release steps): `agps credits`, then a website PR with the new credits.json.
"""

from __future__ import annotations

import codecs
import datetime as dt
import json
import os
import re
import unicodedata
from pathlib import Path

from .paths import REPO

SCRIPT = "agps credits (app/azerothgps/credits.py)"
MAX_LEN = 24
VALID = re.compile(r"[\w .'-]+")  # the Collector app's own check (collector/server.py) and the site's (report.py)
SITE_DIR = REPO.parent / "AzerothGPS-Website"
OUT_NAME = Path("content") / "credits.json"
REMOVE_NAME = "credits-remove.txt"
EXTRA_NAME = "credits-extra.txt"

# (ROT13: profanity and slurs. LONG ones match anywhere in the squashed name; SHORT ones only as a whole word, so a
# name like "Cassandra" or "Scunthorpe" isn't caught by a short word inside it)
_LONG_ROT = ("shpx", "fuvg", "ovgpu", "phag", "chffl", "juber", "fyhg", "onfgneq", "nffubyr", "jnaxre", "gjng",
             "avttre", "avttn", "snttbg", "ergneq", "xvxr", "jrgonpx", "genaal", "qlxr", "uvgyre", "zbyrfg", "cravf",
             "intvan", "qvyqb", "fcrez", "tbbx", "ornare", "puvax")
_SHORT_ROT = ("nff", "gvg", "gvgf", "pyvg", "snt", "pbba", "fcvp", "pbpx", "qvpx", "encr", "crqb", "wvmm", "kkk",
              "frk", "cbea")
LONG_BAD = tuple(codecs.decode(w, "rot13") for w in _LONG_ROT)
SHORT_BAD = frozenset(codecs.decode(w, "rot13") for w in _SHORT_ROT)
# names that pass as the game's staff or as AzerothGPS itself: anywhere in the squashed name, or as a whole word
IMPERSONATE_ANY = ("blizzard", "blizz", "azerothgps", "kookiez", "kookies", "gamemaster", "admin", "moderator",
                   "official", "support", "developer")
IMPERSONATE_WORD = frozenset({"gm", "mod", "dev", "staff", "team", "agps"})
_LEET = str.maketrans({"0": "o", "1": "i", "3": "e", "4": "a", "5": "s", "7": "t", "8": "b", "@": "a", "$": "s",
                       "!": "i", "|": "i"})


def _plain(name: str) -> str:
    """Lowercase, accents off, look-alike digits as letters: "K00ki3z" -> "kookiez"."""
    s = unicodedata.normalize("NFKD", name.casefold())
    s = "".join(c for c in s if not unicodedata.combining(c))
    return s.translate(_LEET)


def _words(name: str) -> list[str]:
    return [w for w in re.split(r"[^a-z]+", _plain(name)) if w]


def _squashed(name: str) -> str:
    return re.sub(r"[^a-z]", "", _plain(name))


def is_profane(name: str) -> bool:
    sq, words = _squashed(name), _words(name)
    return any(w in sq for w in LONG_BAD) or any(w in SHORT_BAD for w in words)


def impersonates(name: str) -> bool:
    sq, words = _squashed(name), _words(name)
    return any(w in sq for w in IMPERSONATE_ANY) or any(w in IMPERSONATE_WORD for w in words)


def valid(name: str) -> bool:
    return 0 < len(name) <= MAX_LEN and bool(VALID.fullmatch(name))


def read_removals(path: Path) -> set[str]:
    """The removal list's names, casefolded (blank lines and # comments skipped)."""
    try:
        text = Path(path).read_text(encoding="utf-8-sig")
    except OSError:
        return set()
    return {ln.strip().casefold() for ln in text.splitlines() if ln.strip() and not ln.strip().startswith("#")}


def read_extras(path: Path) -> list[str]:
    """The extras list's names as written, trimmed (blank lines and # comments skipped): people thanked by hand, for
    help that isn't an upload (a screenshot, say)."""
    try:
        text = Path(path).read_text(encoding="utf-8-sig")
    except OSError:
        return []
    return [ln.strip() for ln in text.splitlines() if ln.strip() and not ln.strip().startswith("#")]


def _when(meta: dict, path: Path) -> str:
    at = meta.get("at")
    if isinstance(at, str):
        try:
            return dt.datetime.fromisoformat(at).astimezone(dt.timezone.utc).isoformat()
        except ValueError:
            pass
    m = re.search(r"(\d{4})[\\/](\d{2})[\\/](\d{2})[\\/][^\\/]+$", str(path))
    return f"{m[1]}-{m[2]}-{m[3]}T00:00:00+00:00" if m else ""


def uploads(cache: Path) -> list[dict]:
    """Every stored upload's sender, time and credit (nothing else is read)."""
    out = []
    for p in sorted(Path(cache).rglob("*.json")):
        try:
            d = json.loads(p.read_text(encoding="utf-8"))
        except (OSError, ValueError, UnicodeDecodeError):
            continue
        meta = d.get("meta") if isinstance(d, dict) and isinstance(d.get("meta"), dict) else None
        if meta is None:
            continue
        install = meta.get("install") if isinstance(meta.get("install"), str) else ""
        credit = meta.get("credit") if isinstance(meta.get("credit"), str) else ""
        out.append({"who": f"install:{install}" if install else f"sub:{p.stem}", "at": _when(meta, p),
                    "credit": credit})
    return out


def build_list(ups: list[dict], removals: set[str] = frozenset(), extras=()) -> tuple[list[str], dict]:
    """(the names to thank, sorted; counts of why the rest were dropped). `ups`: uploads()' rows. `extras`: names added
    by hand (credits-extra.txt): kept whatever the uploads say, but still checked and still taken out by the removal
    list; one already sent by a player isn't listed twice."""
    latest: dict[str, dict] = {}
    named_before: set[str] = set()
    for u in sorted(ups, key=lambda u: (u["at"], u["credit"])):
        if u["credit"].strip():
            named_before.add(u["who"])
        latest[u["who"]] = u
    counts = {"uploads": len(ups), "senders": len(latest), "names_ever": len({u["credit"].strip().casefold()
                                                                              for u in ups if u["credit"].strip()}),
              "senders_named": 0, "cleared": 0, "invalid": 0, "removed": 0, "profanity": 0, "impersonation": 0,
              "duplicate": 0, "extras": 0, "kept": 0}
    kept: dict[str, str] = {}
    for who, u in sorted(latest.items(), key=lambda kv: kv[1]["at"], reverse=True):  # newest first: its spelling wins
        name = u["credit"].strip()
        if not name:
            counts["cleared"] += who in named_before
            continue
        counts["senders_named"] += 1
        if not valid(name):
            counts["invalid"] += 1
        elif name.casefold() in removals:
            counts["removed"] += 1
        elif is_profane(name):
            counts["profanity"] += 1
        elif impersonates(name):
            counts["impersonation"] += 1
        elif name.casefold() in kept:
            counts["duplicate"] += 1
        else:
            kept[name.casefold()] = name
    for name in extras:
        name = name.strip()
        if valid(name) and name.casefold() not in removals and name.casefold() not in kept:
            kept[name.casefold()] = name
            counts["extras"] += 1
    names = sorted(kept.values(), key=lambda n: (n.casefold(), n))
    counts["kept"] = len(names)
    return names, counts


def cache_dir() -> Path:
    base = os.environ.get("LOCALAPPDATA") or str(Path.home())
    return Path(base) / "AGPS" / "collect-credits"


def write(out: Path, names: list[str]) -> None:
    out.parent.mkdir(parents=True, exist_ok=True)
    body = {"names": names, "meta": {"script": SCRIPT, "count": len(names)}}
    tmp = out.with_suffix(".tmp")
    tmp.write_text(json.dumps(body, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    os.replace(tmp, out)


def run(cache: str | None = None, site: str | None = None, do_sync: bool = True, dry_run: bool = False,
        ledger: str | None = None, log=print) -> int:
    from . import collect_prune as CP
    from . import volunteer_dashboard as VD
    cache_p = Path(cache) if cache else cache_dir()
    site_p = Path(site) if site else SITE_DIR
    cache_p.mkdir(parents=True, exist_ok=True)
    if do_sync:
        # (since `volunteers prune-bucket`, 2026-12-17: the bucket loses uploads already imported, so with its ledger
        # the sync keeps what it has and only the players' own deletes, the ledger's, drop out)
        state = VD.sync(cache_p, log, delete=not ledger)
        if state != "ok":
            log("credits: not written (the uploads couldn't be brought down; --no-sync uses the cache as it is)")
            return 1
    if ledger:
        gone = CP.player_deleted_ids(Path(ledger))
        for p in list(cache_p.rglob("*.json")):
            if p.stem in gone:
                p.unlink()
    if not site_p.is_dir():
        log(f"credits: the website checkout isn't at {site_p} (--site DIR)")
        return 2
    names, counts = build_list(uploads(cache_p), read_removals(site_p / REMOVE_NAME),
                               read_extras(site_p / EXTRA_NAME))
    log("credits: " + ", ".join(f"{k} {v}" for k, v in counts.items()))
    if dry_run:
        log("credits (dry run): " + ", ".join(names))
        return 0
    write(site_p / OUT_NAME, names)
    log(f"credits: wrote {site_p / OUT_NAME} ({len(names)} names); open a website PR with it")
    return 0
