"""Copies of one record counted once (2026-12-05, Kooki3z: "drop anything from the dashboard considered duplicate
data"; volunteer_dashboard.dedupe). The Collector sends a record again whenever its last-seen time or count changes,
and a record handed between Collectors is uploaded by each of them: 33,867 records received held 3,618 such copies.
A copy is the same type and key, the same first-seen second, a spot within COPY_YD, a reporter in common and another
submission; the newest is kept, with every copy's reporters and the day the first one came."""

import json

from azerothgps import volunteer_dashboard as VD

T0 = 1796262928  # (2026-12-03 in the client's time())


def b36(v: int) -> str:
    if v < 0:
        return "-" + b36(-v)
    s = ""
    while True:
        v, r = divmod(v, 36)
        s = "0123456789abcdefghijklmnopqrstuvwxyz"[r] + s
        if not v:
            return s


def c(v):
    return "" if v is None else b36(round(v * 10))


def npc(nid, x, y, first=T0, last=T0, n=1, tags=(), name="Someone", react=5):
    f = [b36(nid), "0", c(x), c(y), c(40.0), b36(10), b36(react), b36(20), b36(first), b36(last), b36(n), name]
    return ",".join(f + (["+".join(tags)] if tags else []))


def put(cache, day, sid, records, install):
    d = cache / "2026" / "12" / day
    d.mkdir(parents=True, exist_ok=True)
    (d / f"{sid}.json").write_text(json.dumps({"meta": {"install": install}, "data": "AGPSC1\n" + ";".join(records)}),
                                   encoding="utf-8")


def items(cache, copies=None):
    subs = VD.load(cache)
    return VD._items(subs, lambda s, t: False, copies)


def test_a_record_sent_again_is_one_record(tmp_path):
    put(tmp_path, "03", "a", [npc(300001, 100.0, 200.0)], "i1")
    put(tmp_path, "04", "b", [npc(300001, 101.0, 200.5, last=T0 + 600, n=4)], "i1")  # (its count went up: sent again)
    put(tmp_path, "05", "c", [npc(300001, 100.5, 200.0, last=T0 + 900, n=6)], "i1")
    copies = []
    got = items(tmp_path, copies)
    assert len(got) == 1 and len(copies) == 2
    (one,) = got
    assert one["r"]["n"] == 6 and one["r"]["last"] == T0 + 900  # (the newest copy kept)
    assert one["received"] == "2026-12-03"  # (the day the first came)


def test_a_record_through_two_collectors_keeps_both_reporters(tmp_path):
    # (one Scanner's record, uploaded by two Collectors with different tags added on the way)
    put(tmp_path, "03", "a", [npc(300002, 50.0, 60.0, tags=("aaa111",))], "i1")
    put(tmp_path, "03", "b", [npc(300002, 50.0, 60.0, tags=("aaa111", "bbb222"))], "i2")
    copies = []
    got = items(tmp_path, copies)
    assert len(got) == 1 and len(copies) == 1
    assert {"aaa111", "bbb222"} <= got[0]["reporters"]


def test_not_copies_another_sighting_or_spot_or_npc(tmp_path):
    put(tmp_path, "03", "a", [npc(300003, 0.0, 0.0), npc(300003, 0.0, 0.0, first=T0 + 5),  # (seen again later)
                              npc(300003, 300.0, 0.0),  # (another spot, same second)
                              npc(300004, 0.0, 0.0)], "i1")  # (another NPC)
    put(tmp_path, "03", "b", [npc(300004, 0.0, 0.0)], "i2")  # (another player, the same second: their own sighting)
    copies = []
    assert len(items(tmp_path, copies)) == 5 and copies == []


def test_the_dashboard_counts_each_record_once(tmp_path):
    cache, out = tmp_path / "cache", tmp_path / "out"
    put(cache, "03", "a", [npc(300005, 10.0, 10.0)], "i1")
    put(cache, "04", "b", [npc(300005, 10.0, 10.0, last=T0 + 60, n=2)], "i1")
    VD.build(cache, out, data_dir=tmp_path / "nodata", release_list=[], log=lambda *_: None)
    totals = json.loads((out / "totals.json").read_text(encoding="utf-8"))
    by = {r["date"]: r for r in totals["rows"]}
    assert by["2026-12-03"]["records_received"] == 1 and by["2026-12-04"]["records_received"] == 0
    assert by["2026-12-04"]["records_copies"] == 1 and totals["meta"]["records_copies_all_days"] == 1
    finds = json.loads((out / "new_finds.json").read_text(encoding="utf-8"))["rows"]
    assert [(f["id"], f["sightings"]) for f in finds] == [(300005, 1)]
