"""The website's thank-you list (`agps credits`, credits.py): fake stored uploads; one name once however many installs
sent it, the removal list, a sender's latest upload wins (an empty credit clears it), the app's own check, the
profanity and impersonation filters, the output holds names only, and the sync deletes what the bucket lost."""

import json
from types import SimpleNamespace

from azerothgps import credits as CR
from azerothgps import volunteer_dashboard as VD


def put(cache, sub, at, credit, install=""):
    day = at[:10].replace("-", "/")
    p = cache / day / f"{sub}.json"
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps({"meta": {"v": 1, "at": at, "credit": credit, "install": install, "records": 3},
                             "data": "1,2,3", "reports": []}), encoding="utf-8")


def names(cache, removals=frozenset()):
    return CR.build_list(CR.uploads(cache), set(removals))


def test_one_name_once_however_many_installs_sent_it(tmp_path):
    put(tmp_path, "a1", "2026-12-01T10:00:00+00:00", "Bapple", "i1")
    put(tmp_path, "a2", "2026-12-02T10:00:00+00:00", "Bapple", "i1")
    put(tmp_path, "b1", "2026-12-03T10:00:00+00:00", "bapple", "i2")
    put(tmp_path, "c1", "2026-12-03T11:00:00+00:00", "  Enel  ", "i3")
    got, counts = names(tmp_path)
    assert got == ["bapple", "Enel"]  # the newest spelling, trimmed, sorted without regard to case
    assert counts["duplicate"] == 1 and counts["kept"] == 2 and counts["uploads"] == 4 and counts["senders"] == 3


def test_latest_upload_wins_and_an_empty_credit_clears_it(tmp_path):
    put(tmp_path, "a1", "2026-12-01T10:00:00+00:00", "OldName", "i1")
    put(tmp_path, "a2", "2026-12-05T10:00:00+00:00", "NewName", "i1")
    put(tmp_path, "b1", "2026-12-01T10:00:00+00:00", "Gone", "i2")
    put(tmp_path, "b2", "2026-12-06T10:00:00+00:00", "", "i2")
    put(tmp_path, "c1", "2026-12-06T10:00:00+00:00", "", "i3")  # never named: not "cleared"
    got, counts = names(tmp_path)
    assert got == ["NewName"]
    assert counts["cleared"] == 1


def test_an_upload_without_an_install_id_is_its_own_sender(tmp_path):
    put(tmp_path, "w1", "2026-12-01T10:00:00+00:00", "WebOne")
    put(tmp_path, "w2", "2026-12-02T10:00:00+00:00", "WebTwo")
    assert names(tmp_path)[0] == ["WebOne", "WebTwo"]


def test_the_removal_list_takes_a_name_out_whatever_its_case(tmp_path):
    put(tmp_path, "a1", "2026-12-01T10:00:00+00:00", "Altiokis", "i1")
    put(tmp_path, "b1", "2026-12-01T10:00:00+00:00", "Keep Me", "i2")
    rm = tmp_path / "credits-remove.txt"
    rm.write_text("# taken out on request\n\n  ALTIOKIS \n", encoding="utf-8")
    got, counts = names(tmp_path / "2026", CR.read_removals(rm))
    assert got == ["Keep Me"] and counts["removed"] == 1
    assert CR.read_removals(tmp_path / "missing.txt") == set()


def test_only_names_that_pass_the_apps_own_check(tmp_path):
    for i, n in enumerate(["Gerald Vomrewé", "O'Neil-Smith Jr.", "x" * 25, "<b>hi</b>", "a|cffff0000red", "semi;colon"]):
        put(tmp_path, f"s{i}", "2026-12-01T10:00:00+00:00", n, f"i{i}")
    got, counts = names(tmp_path)
    assert got == ["Gerald Vomrewé", "O'Neil-Smith Jr."]
    assert counts["invalid"] == 4


def test_profanity_and_slurs_are_dropped_without_catching_ordinary_names():
    for bad in ["Shithead", "F U C K", "fUcK3r", "Big Ass", "N1gger", "Rape Train"]:
        assert CR.is_profane(bad), bad
    for ok in ["Cassandra", "Bassist", "Altiokis", "Claw SilverFang", "Mishar Ross", "Hancock", "Scrapey",
               "Gerald Vomrewé", "Titania", "Raccoon", "Spice"]:
        assert not CR.is_profane(ok), ok


def test_names_that_pass_as_staff_or_as_us_are_dropped():
    for bad in ["Blizzard", "GM Thrall", "Admin", "AzerothGPS", "Azeroth GPS", "Kooki3z", "K00KI3Z", "Blizz Support",
                "Game Master", "the mod"]:
        assert CR.impersonates(bad), bad
    for ok in ["Gmork", "Modred", "Bapple", "Enel", "Devon", "Beefcan"]:
        assert not CR.impersonates(ok), ok


def test_filtered_names_are_counted_by_reason(tmp_path):
    put(tmp_path, "a", "2026-12-01T10:00:00+00:00", "GM Bob", "i1")
    put(tmp_path, "b", "2026-12-01T10:00:00+00:00", "Shitlord", "i2")
    put(tmp_path, "c", "2026-12-01T10:00:00+00:00", "Fine", "i3")
    got, counts = names(tmp_path)
    assert got == ["Fine"] and counts["impersonation"] == 1 and counts["profanity"] == 1


def test_the_written_file_holds_the_names_only(tmp_path):
    cache, site = tmp_path / "cache", tmp_path / "site"
    site.mkdir()
    put(cache, "deadbeef", "2026-12-01T10:00:00+00:00", "Bartol", "install-secret-id")
    (site / "credits-remove.txt").write_text("", encoding="utf-8")
    assert CR.run(str(cache), str(site), do_sync=False, log=lambda *a: None) == 0
    text = (site / "content" / "credits.json").read_text(encoding="utf-8")
    body = json.loads(text)
    assert body["names"] == ["Bartol"] and body["meta"]["count"] == 1
    for leak in ("install-secret-id", "deadbeef", "2026-12-01"):
        assert leak not in text


def test_a_dry_run_writes_nothing_and_a_missing_site_is_said(tmp_path):
    put(tmp_path / "cache", "a", "2026-12-01T10:00:00+00:00", "Bartol", "i1")
    (tmp_path / "site").mkdir()
    assert CR.run(str(tmp_path / "cache"), str(tmp_path / "site"), do_sync=False, dry_run=True,
                  log=lambda *a: None) == 0
    assert not (tmp_path / "site" / "content").exists()
    said = []
    assert CR.run(str(tmp_path / "cache"), str(tmp_path / "nope"), do_sync=False, log=said.append) == 2
    assert "website checkout" in said[0]


def test_no_write_when_the_bucket_cant_be_read(tmp_path, monkeypatch):
    monkeypatch.setattr(VD, "sync", lambda cache, log, delete=False: "denied")
    (tmp_path / "site").mkdir()
    assert CR.run(str(tmp_path / "cache"), str(tmp_path / "site"), log=lambda *a: None) == 1
    assert not (tmp_path / "site" / "content").exists()


def test_the_credits_sync_deletes_uploads_the_bucket_no_longer_has(tmp_path, monkeypatch):
    monkeypatch.setattr(VD, "aws_exe", lambda: "aws")
    seen = []

    def run(cmd, **kw):
        seen.append(cmd)
        return SimpleNamespace(returncode=0, stdout="", stderr="")
    assert VD.sync(tmp_path, log=lambda *a: None, run=run, delete=True) == "ok"
    assert VD.sync(tmp_path, log=lambda *a: None, run=run) == "ok"
    assert "--delete" in seen[0] and "--delete" not in seen[1]


def test_extras_added_by_hand_stay_at_every_refresh(tmp_path):
    cache, site = tmp_path / "cache", tmp_path / "site"
    site.mkdir()
    put(cache, "a", "2026-12-01T10:00:00+00:00", "Bartol", "i1")
    put(cache, "b", "2026-12-01T10:00:00+00:00", "Helper", "i2")
    (site / "credits-extra.txt").write_text("# thanked by hand: help that isn't an upload\nwendy\n  helper \n<bad>\n",
                                            encoding="utf-8")
    (site / "credits-remove.txt").write_text("", encoding="utf-8")
    for _ in range(2):  # a second refresh keeps it too
        assert CR.run(str(cache), str(site), do_sync=False, log=lambda *a: None) == 0
        got = json.loads((site / "content" / "credits.json").read_text(encoding="utf-8"))["names"]
        assert got == ["Bartol", "Helper", "wendy"]  # an extra a player already sent isn't listed twice


def test_the_removal_list_beats_an_extra(tmp_path):
    got, counts = CR.build_list([], {"wendy"}, ["Wendy", "Other"])
    assert got == ["Other"] and counts["extras"] == 1
