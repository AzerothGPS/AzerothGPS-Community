"""The volunteers' submissions into NPC places (1.4.6; volunteers.py): what the addon packs reads back the same; a
place is accepted with MIN_REPORTERS independent reporters (tags, else the submission; 1 for now, 3 when asked),
pending below; a Scout export and the website's stored object both read; malformed records left out."""

import json

import pytest

from azerothgps import volunteers as VO

REC = {"id": 31839, "cont": 0, "x": 5803.4, "y": 652.1, "z": 640.5, "prec": 28, "react": 4, "level": 60,
       "first": 1764600000, "last": 1764600100, "n": 3, "name": "Kirin Tor Guard"}


def _pack(lua, ns, recs):
    return str(ns.Volunteers.Pack(lua.table_from([lua.table_from(
        {k: (lua.table_from(v) if isinstance(v, list) else v) for k, v in r.items()}) for r in recs])))


@pytest.fixture(scope="module")
def game():
    pytest.importorskip("lupa.lua51")
    from azerothgps.gameharness import start
    return start()


def test_what_the_addon_packs_reads_back(game):
    lua, ns = game
    text = _pack(lua, ns, [REC, dict(REC, id=5, z=None, tags=["abc123", "zz9"])])
    a, b = VO.unpack(text)
    assert a["id"] == 31839 and abs(a["x"] - 5803.4) < 0.11 and abs(a["z"] - 640.5) < 0.11 and a["tags"] == []
    assert a["name"] == "Kirin Tor Guard" and a["level"] == 60 and a["react"] == 4
    assert b["z"] is None and b["tags"] == ["abc123", "zz9"]
    assert VO.unpack("1,2,3;zz,0,0,0,,999,,,0,0,1,X") == []


def test_one_reporter_accepts_a_place_by_default(tmp_path):
    # (Kooki3z 2026-12-02: 1 for now, till there's the volume; the reporter count stays so 3 can come back)
    assert VO.MIN_REPORTERS == 1
    f = tmp_path / "one.json"
    f.write_text(json.dumps({"meta": {"install": "0123456789abcdef"}, "data": "ojz,0,4hx,i3,hsx,s,4,1o,tpg5cg,tpg5cg,1,A Guard"}))
    p, = VO.places([VO.read(f)])
    assert p["reporters"] == 1 and p["accepted"]
    p, = VO.places([VO.read(f)], 3)
    assert p["reporters"] == 1 and not p["accepted"]
    report = VO.run([str(f)], log=lambda *_: None)
    assert len(report["accepted"]) == 1 and not report["pending"]


def test_three_independent_reporters_accept_a_place(game, tmp_path):
    lua, ns = game
    # one collector's own sighting (no tags: the submission counts), and two scanners' handed over (tagged); its own
    # first sight is its own time (the very same record untagged here and under one tag elsewhere would be that
    # volunteer's own, shared on: volunteers.reporters_of counts it once)
    f1 = tmp_path / "s1.json"
    f1.write_text(json.dumps({"meta": {"install": "0123456789abcdef"},
                              "data": _pack(lua, ns, [dict(REC, first=REC["first"] + 40)])}))
    f2 = tmp_path / "scout.txt"
    f2.write_text(VO.HEADER + _pack(lua, ns, [dict(REC, x=5810.0, prec=10, tags=["t1", "t2"])]))
    p, = VO.places([VO.read(f1), VO.read(f2)], 3)
    assert p["reporters"] == 3 and p["accepted"] and p["prec"] == 10 and p["x"] == 5810.0 and not p["patrol"]
    # the same scanners again in another submission: still 3, not more
    f3 = tmp_path / "s3.json"
    f3.write_text(json.dumps({"meta": {}, "data": _pack(lua, ns, [dict(REC, tags=["t1"])])}))
    p, = VO.places([VO.read(f1), VO.read(f2), VO.read(f3)], 3)
    assert p["reporters"] == 3
    # two reporters only, far from there: its own place, pending
    f4 = tmp_path / "s4.json"
    f4.write_text(json.dumps({"meta": {"credit": "Someone"}, "data": _pack(lua, ns, [dict(REC, x=6100.0, tags=["t9", "t8"])])}))
    ps = VO.places([VO.read(f1), VO.read(f2), VO.read(f4)], 3)
    assert [(q["x"] > 6000, q["accepted"]) for q in ps] == [(False, True), (True, False)]
    out = tmp_path / "r.json"
    report = VO.run([str(f1), str(f2), str(f4)], str(out), log=lambda *_: None, min_reporters=3)
    assert len(report["accepted"]) == 1 and len(report["pending"]) == 1 and json.loads(out.read_text())["records"] == 3


def test_problem_reports_are_listed_once_and_kept_filed(tmp_path):
    rep = {"kind": "route", "text": "Through the wall", "debug": "AzerothGPS debug log", "version": "1.4.6"}
    for i in (1, 2):  # (the same report in two uploads: once)
        (tmp_path / f"s{i}.json").write_text(json.dumps({"meta": {}, "data": "", "reports": [rep, dict(rep, kind="spam")]}))
    files = [str(tmp_path / "s1.json"), str(tmp_path / "s2.json")]
    got = VO.reports_of(files)
    assert len(got) == 1
    title, body = VO.issue_text(got[0])
    assert title == "[Player report: Wrong route] Through the wall" and "AzerothGPS debug log" in body
    filed = tmp_path / "filed.json"
    filed.write_text(json.dumps({got[0]["key"]: "https://example/1"}))
    assert VO.file_reports(files, filed, do_file=False, log=lambda *_: None) == []  # (filed before: not again)
