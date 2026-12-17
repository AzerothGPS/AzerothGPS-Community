"""The bucket cleaned of uploads already imported (`agps volunteers prune-bucket`, collect_prune.py), with a fake
bucket (never S3): an upload goes only when cached byte for byte, read by a finished review, 7 days old and in a
read-back archive zip; a dry run deletes nothing; a player's own delete drops the cached copy; a key we pruned is never
taken for a player's delete; the review marks what it read; `agps credits --ledger` keeps pruned uploads."""

import datetime as dt
import hashlib
import json
import zipfile

from azerothgps import collect_prune as CP
from azerothgps import credits as CR

NOW = dt.datetime(2026, 12, 17, 12, 0, tzinfo=dt.timezone.utc)
TODAY = NOW.date().isoformat()


class FakeBucket:
    def __init__(self):
        self.objs = {}
        self.deleted = []
        self.fail_delete = set()

    def put(self, key, body: bytes, modified):
        self.objs[key] = {"key": key, "size": len(body), "etag": hashlib.md5(body).hexdigest(), "modified": modified,
                          "body": body}

    def list(self, prefix="collect/"):
        return [dict(o) for k, o in sorted(self.objs.items()) if k.startswith(prefix)]

    def delete(self, keys):
        done = [k for k in keys if k not in self.fail_delete]
        for k in done:
            self.objs.pop(k, None)
        self.deleted += done
        return done


def sub_id(n):
    return f"{n:032x}"


def upload(bucket, cache, n, days_old, body=None, cached=True):
    when = NOW - dt.timedelta(days=days_old)
    key = f"collect/{when:%Y/%m/%d}/{sub_id(n)}.json"
    body = body or json.dumps({"meta": {"v": 1, "at": when.isoformat(), "credit": f"Name{n}", "install": f"{n:016x}"},
                               "data": "AGPSC1\n1,2,3", "reports": []}).encode()
    bucket.put(key, body, when)
    if cached:
        p = CP.path_of(cache, key)
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(body)
    return key


def world(tmp_path):
    state = tmp_path / "state"
    cache = state / "cache"
    cache.mkdir(parents=True)
    return FakeBucket(), cache, state, tmp_path / "archive"


def go(bucket, cache, state, archive, delete=False, logs=None):
    return CP.run(str(cache), str(state), str(archive) if archive else None, delete=delete, bucket=bucket, now=NOW,
                  log=(logs.append if logs is not None else lambda *_: None))


def test_only_old_reviewed_identical_archived_uploads_go(tmp_path):
    bucket, cache, state, archive = world(tmp_path)
    old = upload(bucket, cache, 1, 10)
    young = upload(bucket, cache, 2, 3)
    unreviewed = upload(bucket, cache, 3, 10)
    uncached = upload(bucket, cache, 4, 10, cached=False)
    CP.mark_reviewed(cache, state, TODAY)
    changed = upload(bucket, cache, 5, 10)
    CP.mark_reviewed(cache, state, TODAY)
    # the reviewed record of #3 dropped: it counts as never read by a finished review
    led = CP.Ledger(state / CP.LEDGER_FILE)
    led.reviewed.pop(unreviewed)
    led.save()
    CP.path_of(cache, changed).write_bytes(b"{}")  # (the cached copy differs from the bucket's)
    assert go(bucket, cache, state, archive, delete=True) == 0
    assert bucket.deleted == [old]
    assert set(bucket.objs) == {young, unreviewed, uncached, changed}
    p = CP.plan(bucket.list(), cache, CP.Ledger(state / CP.LEDGER_FILE), NOW)
    why = {o["key"]: w for o, w in p["keep"]}
    assert why == {young: CP.TOO_NEW, unreviewed: CP.NOT_REVIEWED, uncached: CP.NOT_CACHED, changed: CP.DIFFERS}
    assert CP.path_of(cache, old).exists()  # (the cache keeps it: the review is cumulative)


def test_dry_run_archives_but_deletes_nothing(tmp_path):
    bucket, cache, state, archive = world(tmp_path)
    keys = [upload(bucket, cache, n, 8 + n) for n in range(3)]
    CP.mark_reviewed(cache, state, TODAY)
    logs = []
    assert go(bucket, cache, state, archive, logs=logs) == 0
    assert bucket.deleted == [] and len(bucket.objs) == 3
    assert any("would delete 3" in m for m in logs) and any("dry run" in m for m in logs)
    z = archive / f"collect-{TODAY}.zip"
    with zipfile.ZipFile(z) as f:
        assert sorted(f.namelist()) == sorted(keys)
        assert all(f.read(k) == bucket.objs[k]["body"] for k in keys)
    # a second run archives nothing new (each upload once), and --delete then takes them
    assert go(bucket, cache, state, archive, delete=True) == 0
    assert sorted(bucket.deleted) == sorted(keys)
    assert [p.name for p in archive.iterdir()] == [z.name]


def test_no_archive_folder_means_nothing_goes(tmp_path):
    bucket, cache, state, _ = world(tmp_path)
    k = upload(bucket, cache, 1, 30)
    CP.mark_reviewed(cache, state, TODAY)
    assert go(bucket, cache, state, None, delete=True) == 0
    assert bucket.deleted == [] and k in bucket.objs


def test_a_lost_archive_zip_keeps_the_upload(tmp_path):
    bucket, cache, state, archive = world(tmp_path)
    k = upload(bucket, cache, 1, 30)
    CP.mark_reviewed(cache, state, TODAY)
    go(bucket, cache, state, archive)
    for z in archive.iterdir():
        z.unlink()
    p = CP.plan(bucket.list(), cache, CP.Ledger(state / CP.LEDGER_FILE), NOW)
    assert [(o["key"], w) for o, w in p["keep"]] == [(k, CP.NOT_ARCHIVED)]


def test_multipart_etag_and_odd_keys_stay(tmp_path):
    bucket, cache, state, archive = world(tmp_path)
    k = upload(bucket, cache, 1, 30)
    bucket.objs[k]["etag"] += "-2"
    bucket.put("collect/notes.json", b"x", NOW - dt.timedelta(days=30))
    CP.mark_reviewed(cache, state, TODAY)
    go(bucket, cache, state, archive, delete=True)
    assert bucket.deleted == []


def test_player_delete_drops_the_cached_copy_but_never_a_pruned_one(tmp_path):
    bucket, cache, state, archive = world(tmp_path)
    pruned = upload(bucket, cache, 1, 20)
    taken_back = upload(bucket, cache, 2, 2)
    CP.mark_reviewed(cache, state, TODAY)
    go(bucket, cache, state, archive, delete=True)
    assert bucket.deleted == [pruned]
    del bucket.objs[taken_back]  # (the player's collect-delete)
    logs = []
    go(bucket, cache, state, archive, logs=logs)  # dry run: listed, kept
    assert any("deleted by their players" in m for m in logs) and CP.path_of(cache, taken_back).exists()
    go(bucket, cache, state, archive, delete=True)
    assert not CP.path_of(cache, taken_back).exists()
    assert CP.path_of(cache, pruned).exists()
    led = CP.Ledger(state / CP.LEDGER_FILE)
    assert set(led.player_deleted) == {taken_back} and set(led.pruned) == {pruned}
    assert CP.player_deleted_ids(state / CP.LEDGER_FILE) == {sub_id(2)}


def test_a_failed_delete_is_not_taken_for_pruned(tmp_path):
    bucket, cache, state, archive = world(tmp_path)
    a = upload(bucket, cache, 1, 20)
    b = upload(bucket, cache, 2, 20)
    bucket.fail_delete = {b}
    CP.mark_reviewed(cache, state, TODAY)
    assert go(bucket, cache, state, archive, delete=True) == 1
    assert set(CP.Ledger(state / CP.LEDGER_FILE).pruned) == {a}


def test_too_many_missing_at_once_drops_nothing(tmp_path):
    bucket, cache, state, archive = world(tmp_path)
    keys = [upload(bucket, cache, n, 1) for n in range(CP.PLAYER_DELETED_MAX + 1)]
    bucket.objs.clear()  # (a listing that came back empty)
    assert go(bucket, cache, state, archive, delete=True) == 1
    assert all(CP.path_of(cache, k).exists() for k in keys)


def test_listing_failure_does_nothing(tmp_path):
    bucket, cache, state, archive = world(tmp_path)
    upload(bucket, cache, 1, 20)

    def boom(prefix="collect/"):
        raise RuntimeError("AccessDenied")
    bucket.list = boom
    assert go(bucket, cache, state, archive, delete=True) == 1
    assert not archive.exists() and bucket.deleted == []


def test_mark_reviewed_before_and_changed_copy(tmp_path):
    bucket, cache, state, _ = world(tmp_path)
    a = upload(bucket, cache, 1, 20)
    b = upload(bucket, cache, 2, 1)
    import os
    os.utime(CP.path_of(cache, a), (NOW.timestamp() - 20 * 86400,) * 2)
    os.utime(CP.path_of(cache, b), (NOW.timestamp() - 3600,) * 2)
    assert CP.mark_reviewed(cache, state, TODAY, before=NOW.timestamp() - 86400) == 1
    assert set(CP.Ledger(state / CP.LEDGER_FILE).reviewed) == {a}
    assert CP.mark_reviewed(cache, state, TODAY) == 1  # (b now; a unchanged)


def test_aws_bucket_lists_and_deletes_through_the_cli(tmp_path, monkeypatch):
    calls = []

    class R:
        def __init__(self, out, rc=0):
            self.stdout, self.stderr, self.returncode = out, "", rc

    def run(cmd, **kw):
        calls.append(cmd)
        if "list-objects-v2" in cmd:
            return R(json.dumps({"Contents": [{"Key": "collect/2026/12/01/" + sub_id(1) + ".json", "Size": 5,
                                               "ETag": '"abc"', "LastModified": "2026-12-01T10:00:00+00:00"}]}))
        body = json.loads(open(cmd[cmd.index("--delete") + 1][len("file://"):], encoding="utf-8").read())
        assert body["Quiet"] is True
        return R(json.dumps({"Errors": [{"Key": body["Objects"][0]["Key"]}]}))
    monkeypatch.setattr(CP.VD, "aws_exe", lambda: "aws")
    b = CP.AwsBucket(run=run)
    got = b.list()
    assert got[0]["etag"] == "abc" and got[0]["modified"].year == 2026 and got[0]["size"] == 5
    assert b.delete(["k1", "k2"]) == ["k2"]
    assert all("--profile" in c and "azerothgps-collect" in c for c in calls)


def test_credits_with_the_ledger_keeps_pruned_and_drops_player_deleted(tmp_path, monkeypatch):
    bucket, cache, state, archive = world(tmp_path)
    upload(bucket, cache, 1, 20)
    upload(bucket, cache, 2, 2)
    CP.mark_reviewed(cache, state, TODAY)
    go(bucket, cache, state, archive, delete=True)
    del bucket.objs[next(k for k in bucket.objs if sub_id(2) in k)]
    go(bucket, cache, state, archive, delete=True)
    syncs = []
    monkeypatch.setattr(CR, "SITE_DIR", tmp_path / "site", raising=False)
    (tmp_path / "site").mkdir()
    from azerothgps import volunteer_dashboard as VD
    monkeypatch.setattr(VD, "sync", lambda c, log, delete=False: syncs.append(delete) or "ok")
    credits_cache = tmp_path / "cc"
    import shutil
    shutil.copytree(cache, credits_cache)
    # (the credits cache still had the player's deleted upload from before)
    p2 = CP.path_of(credits_cache, f"collect/{(NOW - dt.timedelta(days=2)):%Y/%m/%d}/{sub_id(2)}.json")
    p2.parent.mkdir(parents=True, exist_ok=True)
    p2.write_text("{}", encoding="utf-8")
    assert CR.run(str(credits_cache), str(tmp_path / "site"), dry_run=True, ledger=str(state / CP.LEDGER_FILE),
                  log=lambda *_: None) == 0
    assert syncs == [False]
    assert not p2.exists() and any(sub_id(1) in p.name for p in credits_cache.rglob("*.json"))
