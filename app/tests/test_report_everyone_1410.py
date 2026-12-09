"""Report a Problem for everyone (1.4.10, Kooki3z 2026-12-08: "opens to everyone, and Collectors pick the reports up").

Under 1.4.7.1's consent rule: a player who isn't a volunteer (Neither) is never put into anything. Pressing Report is
the consent for that one report: it's kept in their own saved data and relayed to a Collector once (VolunteersComm.lua's
V.OpenTick: "W" asked, the volunteers' channel joined for the probe only and left after; the report whispered as a
Scanner's is, "P"; the answer "A" marks it sent). The window says where it is and has a Copy Report box with the
feedback page. Collectors take reports as untrusted input (V.ReportRoom's caps, "W" answered at most so often), keep
them with their own data, and the pipeline files them as any other. Synthetic data only."""

import pytest

pytest.importorskip("lupa.lua51")

from test_volunteers_channel_1471 import CHANNELS, _chans  # noqa: E402

COLLECTOR = "Coll-Realm"


def _start(role="none", guild=True):
    from azerothgps.gameharness import start
    lua, ns = start()
    lua.execute("""
      AGPS_SENT = {}
      AGPS_NS.Import.io.send = function(prefix, msg, channel, target)
        AGPS_SENT[#AGPS_SENT + 1] = { prefix = prefix, msg = msg, channel = channel, target = target }
        return 0
      end
      UnitName = function(u) if u == "player" then return "Me", "Myname" end end
      C_Map = C_Map or {}
      C_Map.GetBestMapForUnit = function() return 1420 end
      IsInInstance = function() return false end
      InCombatLockdown = function() return false end
      UnitIsAFK = function() return false end
      C_Timer.After = function(_, fn) fn() end
    """)
    lua.execute(f"IsInGuild = function() return {'true' if guild else 'false'} end")
    lua.execute(CHANNELS)
    lua.execute("AGPS_GAME_JOINS()")
    ns.Volunteers.ChannelReset()
    ns.settings.gps.volunteerRole = role
    ns.Volunteers.Refresh()
    lua.execute("AzerothGPS_Collected = nil")
    return lua, ns


def _sent(lua):
    return [(str(m.msg), str(m.channel), str(m.target) if m.target else None) for m in lua.eval("AGPS_SENT").values()]


def _clear(lua):
    lua.execute("AGPS_SENT = {}")


def _tick(lua, ns, seconds=5):
    lua.execute(f"AGPS_T = AGPS_T + {seconds}")
    ns.Volunteers.OpenTick()


def _report(lua, ns, text="the road ends in a wall"):
    V = ns.Volunteers
    assert V.OpenReport()
    V.PickKind("route")
    V.panel.box.SetText(V.panel.box, text)
    V.panel.send._scripts["OnClick"](V.panel.send)
    t = lua.eval("AzerothGPS_Collected")
    return t.reports[len(list(t.reports.keys()))]


def test_the_report_button_is_on_the_map_menu_for_everyone():
    lua, ns = _start()
    V = ns.Volunteers
    assert not V.On()
    entry = [e for e in ns.GPS.QUICK.values() if str(e.id) == "report"][0] if hasattr(ns.GPS, "QUICK") else None
    if entry is not None:
        assert entry.when()
    assert V.OpenReport()
    assert V.panel.IsShown(V.panel)


def test_nothing_is_joined_or_listened_to_before_a_report_is_sent():
    lua, ns = _start()
    V = ns.Volunteers
    for _ in range(10):
        _tick(lua, ns, 30)
        V.Tick()
    assert "AGPSVolunteers" not in _chans(lua).values()
    assert not _sent(lua)
    V.OnMessage("AGPSv1", "C\t1420\tu\t2", "GUILD", COLLECTOR)
    assert V.collectors[COLLECTOR] is None  # (Neither hears nothing)


def test_a_report_is_kept_asked_for_and_handed_to_the_first_collector_then_the_channel_left():
    lua, ns = _start()
    V = ns.Volunteers
    r = _report(lua, ns)
    assert r.open and not r.sent and str(r.kind) == "route"
    # the window: its status and the copy box with the feedback page
    w = V.openSent
    assert w and w.IsShown(w)
    assert str(V.OpenStatus()) == "trying"
    assert str(w.status.GetText(w.status)) == "Sending to a volunteer..."
    text = str(w.copy.edit.GetText(w.copy.edit))
    assert text.startswith("https://azerothgps.com/feedback/#report") and "the road ends in a wall" in text
    # asked on the channel (joined above the game's own, once the game's are settled) and the guild
    _tick(lua, ns)
    chans = _chans(lua)
    ch = [n for n, name in chans.items() if name == "AGPSVolunteers"]
    assert ch and ch[0] > 4
    sent = _sent(lua)
    assert ("W", "CHANNEL", str(ch[0])) in sent or any(m == "W" and c == "CHANNEL" for m, c, _ in sent)
    assert any(m == "W" and c == "GUILD" for m, c, _ in sent)
    # a Collector answers: the report whispered to it
    _clear(lua)
    V.OnMessage("AGPSv1", "C\t1426\tu\t2", "WHISPER", COLLECTOR)
    _tick(lua, ns)
    sent = _sent(lua)
    assert sent and all(m.startswith("P\t") and c == "WHISPER" and t == COLLECTOR for m, c, t in sent)
    batch = sent[0][0].split("\t")[1]
    V.OnMessage("AGPSv1", "A\t" + batch, "WHISPER", COLLECTOR)
    assert r.sent and str(V.OpenStatus()) == "sent"
    assert str(w.status.GetText(w.status)) == "Sent to a volunteer."
    assert "AGPSVolunteers" not in _chans(lua).values()
    _clear(lua)
    for _ in range(5):
        _tick(lua, ns, 60)
    assert not _sent(lua)  # (nothing more: that one report only)


def test_no_collector_saved_and_tried_again_later_out_of_the_channel_meanwhile():
    lua, ns = _start(guild=False)
    V = ns.Volunteers
    r = _report(lua, ns)
    _tick(lua, ns)
    assert "AGPSVolunteers" in _chans(lua).values()
    _tick(lua, ns, V.OPEN_PROBE_SECONDS + 1)
    assert str(V.OpenStatus()) == "saved"
    assert str(V.openSent.status.GetText(V.openSent.status)) == "Saved, will send when a volunteer is online."
    assert "AGPSVolunteers" not in _chans(lua).values()
    _clear(lua)
    _tick(lua, ns, 60)
    assert not _sent(lua) and "AGPSVolunteers" not in _chans(lua).values()
    _tick(lua, ns, V.OPEN_RETRY_SECONDS)
    _tick(lua, ns)
    assert "AGPSVolunteers" in _chans(lua).values() and any(m == "W" for m, _, _ in _sent(lua))
    assert not r.sent


def test_a_collector_answers_want_and_keeps_a_players_report_within_its_caps():
    lua, ns = _start(role="collector")
    V = ns.Volunteers
    V.OnMessage("AGPSv1", "W", "CHANNEL", "Player-Realm")
    V.OnMessage("AGPSv1", "W", "CHANNEL", "Player-Realm")  # (again at once: not answered twice)
    answers = [s for s in _sent(lua) if s[0].startswith("C\t") and s[2] == "Player-Realm"]
    assert len(answers) == 1 and answers[0][1] == "WHISPER"
    packed = lua.eval("""function(i)
      return AGPS_NS.Volunteers.PackReport({ kind = "route", at = 1800000000 + i, version = "1.4.10",
        text = "report " .. i, debug = "where: cont 0" })
    end""")
    for i in range(V.REPORTS_PER_SENDER_HOUR + 2):
        V.OnMessage("AGPSv1", f"P\tb{i}\t1/1\t{packed(i)}", "WHISPER", "Player-Realm")
    t = lua.eval("AzerothGPS_Collected")
    kept = [t.reports[k] for k in t.reports.keys()]
    assert len(kept) == V.REPORTS_PER_SENDER_HOUR
    # untrusted: an unknown kind or a broken packing is dropped
    V.OnMessage("AGPSv1", "P\tbx\t1/1\tbogus~1~x~y~z", "WHISPER", "Other-Realm")
    V.OnMessage("AGPSv1", "P\tby\t1/1\tnot a report", "WHISPER", "Other-Realm")
    assert len(list(t.reports.keys())) == V.REPORTS_PER_SENDER_HOUR


def test_the_pipeline_files_a_relayed_report_as_a_volunteers_own(tmp_path):
    from azerothgps import volunteers as VO
    lua, ns = _start(role="collector")
    V = ns.Volunteers
    packed = str(lua.eval("""AGPS_NS.Volunteers.PackReport({ kind = "missing", at = 1800000123, version = "1.4.10",
      text = "no trainer here", debug = "where: cont 0" })"""))
    V.OnMessage("AGPSv1", f"P\tb1\t1/1\t{packed}", "WHISPER", "Player-Realm")
    own = {"kind": "missing", "text": "no trainer here", "debug": "where: cont 0", "version": "1.4.10", "at": 1800000123}
    t = lua.eval("AzerothGPS_Collected")
    (rep,) = [t.reports[k] for k in t.reports.keys()]
    relayed = {"kind": str(rep.kind), "text": str(rep.text), "debug": str(rep.debug), "version": str(rep.version),
               "at": int(rep.at)}
    import json
    a, b = tmp_path / "a.json", tmp_path / "b.json"
    a.write_text(json.dumps({"reports": [own]}), encoding="utf-8")
    b.write_text(json.dumps({"reports": [relayed]}), encoding="utf-8")
    (ra,), (rb,) = VO.reports_of([str(a)]), VO.reports_of([str(b)])
    assert ra["key"] == rb["key"] and VO.issue_text(ra) == VO.issue_text(rb)
    assert len(VO.reports_of([str(a), str(b)])) == 1  # (deduped: filed once)
