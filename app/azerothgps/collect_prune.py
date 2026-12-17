"""The website bucket's volunteer uploads cleaned once imported (`agps volunteers prune-bucket`; docs/volunteers.md 11b).

Kooki3z 2026-12-17: "ensure the bucket is being cleaned for information already imported". Until now nothing took an
upload out of s3://azerothgps-collect/collect/ (only the bucket's own 365-day lifecycle rule and a player's
collect-delete): every review synced it all again, and the website's collect-delete looks through one listing page
(1,000 keys) only, so a player's newer upload past that page couldn't be found.

The local cache (`volunteers review --cache`) is the record: the review is cumulative, it rebuilds every find from all
the cached uploads each day, so a held or still-pending find keeps its uploads there. An upload leaves the bucket only
when ALL of these hold (`plan`):

1. it is in the cache byte for byte: the same size and its MD5 the object's ETag (a multipart ETag can't be checked:
   kept);
2. a review that finished has read it: `volunteers review` writes each upload it read into the ledger's "reviewed"
   (`mark_reviewed`, the same MD5), only when it wasn't a dry run;
3. it is older than MIN_AGE_DAYS (7): a player can still take their upload back by its id for a week;
4. it is in an archive zip that was read back (`archive`): the dated zips in `--archive DIR` (a backed-up folder) hold
   each upload once, written the day it is first eligible, so the cache is never the only copy.

The ledger (collect_ledger.json, beside review_state.json; never inside the cache, which the review reads whole):
{"reviewed": {key: {"md5", "size", "at"}}, "archived": {key: {"zip", "md5"}}, "pruned": {key: day},
"player_deleted": {key: day}}, keys as the bucket's ("collect/YYYY/MM/DD/<id>.json").

A cached upload the bucket no longer has, that we never pruned, was deleted by its player (collect-delete): it goes
from the cache too (with `--delete`; listed on a dry run), and its key into "player_deleted" (`agps credits --ledger`
drops it from its own cache by that). More than PLAYER_DELETED_MAX at once is taken as a bad listing: none dropped.
An upload already archived stays in its zip (the zips are never rewritten).

A dry run (the default) archives and lists; only `--delete` deletes, from the bucket and the cache.
"""

from __future__ import annotations

import datetime as dt
import hashlib
import json
import os
import re
import subprocess
import tempfile
import zipfile
from collections import Counter
from pathlib import Path

from . import volunteer_dashboard as VD

LEDGER_FILE = "collect_ledger.json"
MIN_AGE_DAYS = 7
PLAYER_DELETED_MAX = 50
KEY_RE = re.compile(r"^collect/\d{4}/\d{2}/\d{2}/[0-9a-f]{32}\.json$")
DELETE_BATCH = 1000  # (S3 DeleteObjects' most keys a call)

# why an object stays (the summary's counts)
NOT_CACHED = "not in the cache yet"
ODD_KEY = "not an upload's key"
DIFFERS = "differs from the cached copy"
MULTIPART = "ETag can't be checked (multipart)"
NOT_REVIEWED = "not read by a finished review yet"
TOO_NEW = f"younger than {MIN_AGE_DAYS} days"
NOT_ARCHIVED = "not in a read-back archive"


def md5_of(path: Path) -> str:
    h = hashlib.md5()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def key_of(cache: Path, path: Path) -> str:
    return VD.PREFIX + Path(path).relative_to(cache).as_posix()


def path_of(cache: Path, key: str) -> Path:
    return Path(cache) / key[len(VD.PREFIX):]


def cached(cache: Path) -> dict[str, Path]:
    cache = Path(cache)
    return {key_of(cache, p): p for p in sorted(cache.rglob("*.json"))} if cache.is_dir() else {}


class Ledger:
    def __init__(self, path: Path):
        self.path = Path(path)
        doc = json.loads(self.path.read_text(encoding="utf-8")) if self.path.exists() else {}
        self.reviewed: dict[str, dict] = doc.get("reviewed") or {}
        self.archived: dict[str, dict] = doc.get("archived") or {}
        self.pruned: dict[str, str] = doc.get("pruned") or {}
        self.player_deleted: dict[str, str] = doc.get("player_deleted") or {}

    def save(self):
        self.path.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.path.with_suffix(".tmp")
        tmp.write_text(json.dumps({"reviewed": self.reviewed, "archived": self.archived, "pruned": self.pruned,
                                   "player_deleted": self.player_deleted}, indent=0, sort_keys=True),
                       encoding="utf-8")
        os.replace(tmp, self.path)


def mark_reviewed(cache: Path, state_dir: Path, today: str, before: float | None = None) -> int:
    """Every cached upload into the ledger's "reviewed" (the review's, after a finished run). `before`: only files
    whose time (the bucket's LastModified, `aws s3 sync` keeps it) is earlier. How many were new."""
    led = Ledger(Path(state_dir) / LEDGER_FILE)
    n = 0
    for key, p in cached(cache).items():
        if before is not None and p.stat().st_mtime >= before:
            continue
        m = md5_of(p)
        e = led.reviewed.get(key)
        if not e or e.get("md5") != m:
            led.reviewed[key] = {"md5": m, "size": p.stat().st_size, "at": today}
            n += 1
    led.save()
    return n


# ---- the bucket (the AWS CLI, as the review's sync; tests pass a fake with the same two methods) -------------------

class AwsBucket:
    def __init__(self, bucket: str = VD.BUCKET, profile: str = VD.PROFILE, run=subprocess.run):
        self.bucket, self.profile, self.run = bucket, profile, run
        self.exe = VD.aws_exe()

    def _aws(self, *args) -> subprocess.CompletedProcess:
        if not self.exe:
            raise RuntimeError("the AWS CLI isn't installed")
        return self.run([self.exe, "--profile", self.profile, "s3api", *args, "--bucket", self.bucket,
                         "--output", "json"], capture_output=True, text=True, encoding="utf-8", errors="replace")

    def list(self, prefix: str = VD.PREFIX) -> list[dict]:
        """Every object under `prefix` (the CLI pages through them all): key, size, etag (no quotes), modified."""
        got = self._aws("list-objects-v2", "--prefix", prefix)
        if got.returncode != 0:
            raise RuntimeError(f"listing failed: {((got.stderr or '') + (got.stdout or '')).strip()[:300]}")
        doc = json.loads(got.stdout or "{}") or {}
        return [{"key": o["Key"], "size": int(o["Size"]), "etag": str(o.get("ETag", "")).strip('"'),
                 "modified": dt.datetime.fromisoformat(o["LastModified"].replace("Z", "+00:00"))}
                for o in doc.get("Contents") or []]

    def delete(self, keys: list[str]) -> list[str]:
        """The keys deleted (DeleteObjects, quiet: only errors come back)."""
        done = []
        for i in range(0, len(keys), DELETE_BATCH):
            part = keys[i:i + DELETE_BATCH]
            fd, tmp = tempfile.mkstemp(suffix=".json")
            try:
                with os.fdopen(fd, "w", encoding="utf-8") as f:
                    json.dump({"Objects": [{"Key": k} for k in part], "Quiet": True}, f)
                got = self._aws("delete-objects", "--delete", "file://" + Path(tmp).as_posix())
            finally:
                os.unlink(tmp)
            if got.returncode != 0:
                raise RuntimeError(f"delete failed: {((got.stderr or '') + (got.stdout or '')).strip()[:300]}")
            errs = {e.get("Key") for e in (json.loads(got.stdout or "{}") or {}).get("Errors") or []}
            done += [k for k in part if k not in errs]
        return done


# ---- the rules ----------------------------------------------------------------------------------------------------

def plan(objects: list[dict], cache: Path, led: Ledger, now: dt.datetime, min_age_days: int = MIN_AGE_DAYS,
         need_archive: bool = True) -> dict:
    """{"delete": [obj...], "keep": [(obj, why)...], "player_deleted": [key...]} for the listing `objects`."""
    cache = Path(cache)
    have = cached(cache)
    out = {"delete": [], "keep": [], "player_deleted": []}
    for o in objects:
        key, p = o["key"], have.get(o["key"])
        why = None
        if not KEY_RE.match(key):
            why = ODD_KEY
        elif p is None:
            why = NOT_CACHED
        elif "-" in o["etag"]:
            why = MULTIPART
        else:
            m = md5_of(p)
            if p.stat().st_size != o["size"] or m != o["etag"]:
                why = DIFFERS
            elif (led.reviewed.get(key) or {}).get("md5") != m:
                why = NOT_REVIEWED
            elif now - o["modified"] < dt.timedelta(days=min_age_days):
                why = TOO_NEW
            elif need_archive and not archived_ok(led, key, m):
                why = NOT_ARCHIVED
        if why:
            out["keep"].append((o, why))
        else:
            out["delete"].append(o)
    listed = {o["key"] for o in objects}
    out["player_deleted"] = sorted(k for k in have if KEY_RE.match(k) and k not in listed and k not in led.pruned)
    return out


def archived_ok(led: Ledger, key: str, md5: str) -> bool:
    e = led.archived.get(key)
    return bool(e) and e.get("md5") == md5 and Path(e.get("zip", "")).is_file()


def archive(objs: list[dict], cache: Path, led: Ledger, folder: Path, today: str, log=print) -> int:
    """The eligible uploads not archived yet into folder/collect-<today>[-N].zip, read back (each member's MD5 the
    cached file's) before the ledger takes them. How many were archived; a failed read-back raises."""
    todo = []
    for o in objs:
        p = path_of(cache, o["key"])
        m = md5_of(p)
        if not archived_ok(led, o["key"], m):
            todo.append((o["key"], p, m))
    if not todo:
        return 0
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    name, n = folder / f"collect-{today}.zip", 1
    while name.exists():
        n += 1
        name = folder / f"collect-{today}-{n}.zip"
    tmp = name.with_suffix(".tmp")
    with zipfile.ZipFile(tmp, "w", compression=zipfile.ZIP_DEFLATED) as z:
        for key, p, _ in todo:
            z.write(p, key)
    with open(tmp, "r+b") as f:
        os.fsync(f.fileno())
    os.replace(tmp, name)
    with zipfile.ZipFile(name) as z:
        bad = z.testzip()
        if bad:
            raise RuntimeError(f"archive {name.name}: {bad} doesn't read back")
        for key, _, m in todo:
            if hashlib.md5(z.read(key)).hexdigest() != m:
                raise RuntimeError(f"archive {name.name}: {key} doesn't match the cache")
    for key, _, m in todo:
        led.archived[key] = {"zip": str(name), "md5": m}
    led.save()
    log(f"archive: {len(todo)} uploads into {name} (read back)")
    return len(todo)


def run(cache: str, state_dir: str | None = None, archive_dir: str | None = None, delete: bool = False,
        bucket=None, now: dt.datetime | None = None, min_age_days: int = MIN_AGE_DAYS, log=print) -> int:
    cache_p = Path(cache)
    state_p = Path(state_dir) if state_dir else cache_p.parent
    now = now or dt.datetime.now(dt.timezone.utc)
    today = now.date().isoformat()
    led = Ledger(state_p / LEDGER_FILE)
    bucket = bucket or AwsBucket()
    try:
        objects = bucket.list()
    except (RuntimeError, ValueError, KeyError) as e:
        log(f"prune-bucket: {e}; nothing done")
        return 1
    # the ones eligible but for the archive go into it first
    pre = plan(objects, cache_p, led, now, min_age_days, need_archive=False)
    if archive_dir:
        try:
            archive(pre["delete"], cache_p, led, Path(archive_dir), today, log)
        except (OSError, RuntimeError, zipfile.BadZipFile) as e:
            log(f"prune-bucket: archive failed ({e}); nothing deleted")
            return 1
    else:
        log("prune-bucket: no --archive DIR: nothing is archived, so nothing can go")
    p = plan(objects, cache_p, led, now, min_age_days)
    size = sum(o["size"] for o in p["delete"])
    why = Counter(w for _, w in p["keep"])
    log(f"prune-bucket: {len(objects)} objects in s3://{VD.BUCKET}/{VD.PREFIX}; "
        f"{'deleting' if delete else 'would delete'} {len(p['delete'])} ({size / 1e6:.1f} MB); kept {len(p['keep'])}"
        + "".join(f"; {n} {w}" for w, n in why.most_common()))
    gone = p["player_deleted"]
    if gone:
        log(f"prune-bucket: {len(gone)} cached uploads deleted by their players: "
            + ", ".join(Path(k).stem for k in gone[:20]) + (" ..." if len(gone) > 20 else ""))
    if not delete:
        log("prune-bucket: dry run (--delete deletes)")
        return 0
    rc = 0
    if p["delete"]:
        keys = [o["key"] for o in p["delete"]]
        for k in keys:  # (in the ledger first: a key we pruned is never taken for a player's delete)
            led.pruned[k] = today
        led.save()
        try:
            done = bucket.delete(keys)
        except RuntimeError as e:
            log(f"prune-bucket: {e}")
            done, rc = [], 1
        for k in set(keys) - set(done):
            led.pruned.pop(k, None)
        led.save()
        log(f"prune-bucket: deleted {len(done)} of {len(keys)} from the bucket")
        rc = rc or (0 if len(done) == len(keys) else 1)
    if gone and len(gone) > PLAYER_DELETED_MAX:
        log(f"prune-bucket: {len(gone)} missing at once is more than {PLAYER_DELETED_MAX}: a bad listing? "
            "none dropped from the cache")
        return 1
    for k in gone:
        try:
            path_of(cache_p, k).unlink()
        except FileNotFoundError:
            pass
        led.player_deleted[k] = today
    if gone:
        led.save()
        log(f"prune-bucket: dropped {len(gone)} player-deleted uploads from the cache")
    return rc


def player_deleted_ids(ledger: Path) -> set[str]:
    """The upload ids players deleted (the ledger's), for `agps credits --ledger`."""
    return {Path(k).stem for k in Ledger(ledger).player_deleted}


def pruned_any(ledger: Path) -> bool:
    return bool(Ledger(ledger).pruned)
