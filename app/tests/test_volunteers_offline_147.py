"""A volunteer who logged off (1.4.7, VolunteersComm.lua; docs/volunteers.md section 7): the game's "No player named
'...' is currently playing." answer to one of our whispers drops that name at once and nothing whispers it again for
OFFLINE_FOR, or until it's heard again; the answer is hidden from the chat only when it's about a name we whispered
within WHISPERED_FOR. A batch's first chunk goes alone, the rest a moment later unless the first failed. Synthetic
data only: nothing is sent anywhere."""

import pytest

pytest.importorskip("lupa.lua51")

from test_volunteers_share_147 import REC, _put, _sent, _start  # noqa: E402

NOT_FOUND = "No player named '%s' is currently playing."


@pytest.fixture()
def game():
    lua, ns = _start()
    lua.execute(f"""
      ERR_CHAT_PLAYER_NOT_FOUND_S = "{NOT_FOUND}"
      AGPS_AFTER = {{}}
      C_Timer.After = function(_, fn) AGPS_AFTER[#AGPS_AFTER + 1] = fn end
      GetChannelName = function() return 5 end
    """)
    yield lua, ns
    ns.settings.gps.volunteerRole = "none"


def _later(lua):
    lua.execute("local l = AGPS_AFTER AGPS_AFTER = {} for _, fn in ipairs(l) do fn() end")


def _many(lua, ns, n=12):
    for i in range(n):
        _put(lua, ns, f"k{i}", dict(REC, id=31000 + i, x=5800.0 + 40 * i, name="A rather long NPC name number %d" % i))


def _filter(lua):
    f = lua.eval("AGPS_CHAT_FILTERS.CHAT_MSG_SYSTEM[1]")
    # (a chat filter: true hides the message; false, then the message, shows it)
    return lambda *a: (lambda r: r if isinstance(r, tuple) else (r,))(f(*a))


def test_the_pattern_comes_from_the_games_own_text_in_any_language(game):
    lua, ns = game
    V = ns.Volunteers
    assert V.NotFoundPattern() == "^No player named '(.+)' is currently playing%.$"
    lua.execute("""ERR_CHAT_PLAYER_NOT_FOUND_S = "Kein Spieler namens '%s' ist derzeit online." """)
    assert lua.eval("string.match")("Kein Spieler namens 'Ata Raxi' ist derzeit online.", V.NotFoundPattern()) == "Ata Raxi"
    lua.execute("""ERR_CHAT_PLAYER_NOT_FOUND_S = "%1$s (no such player)." """)
    assert lua.eval("string.match")("Col-Realm (no such player).", V.NotFoundPattern()) == "Col-Realm"
    lua.execute("ERR_CHAT_PLAYER_NOT_FOUND_S = nil")
    assert V.NotFoundPattern() is None and V.NotFoundOurs("No player named 'X' is currently playing.") is None


def test_the_answer_is_hidden_only_for_names_we_whispered_within_the_minute(game):
    lua, ns = game
    V = ns.Volunteers
    f = _filter(lua)
    assert f is not None
    V.Whisper("A\tb1", "Col-Realm")
    ours = NOT_FOUND.replace("%s", "Col-Realm")
    assert f(None, "CHAT_MSG_SYSTEM", ours)[0] is True
    assert f(None, "CHAT_MSG_SYSTEM", NOT_FOUND.replace("%s", "Col"))[0] is True  # (its short name: the same player)
    # someone the player whispered themselves, and any other system message: shown as ever
    other = f(None, "CHAT_MSG_SYSTEM", NOT_FOUND.replace("%s", "Friend"))
    assert other[0] is False and other[1] == NOT_FOUND.replace("%s", "Friend")
    assert f(None, "CHAT_MSG_SYSTEM", "Col-Realm has come online.")[0] is False
    # a minute on: ours no more
    lua.execute("AGPS_T = AGPS_T + 61")
    assert f(None, "CHAT_MSG_SYSTEM", ours)[0] is False


def test_a_collector_gone_offline_is_dropped_and_not_whispered_again(game):
    lua, ns = game
    V = ns.Volunteers
    _many(lua, ns)
    lua.execute("AGPS_T = AGPS_T + 1000")
    V.OnMessage("AGPSv1", "C\t1420", "CHANNEL", "Gone-Realm")
    _sent(lua)
    b = V.HandOff("Gone-Realm")
    sent = [s for s in _sent(lua) if s[0] == "WHISPER"]
    assert b and len(sent) == 1 and sent[0][1] == "Gone-Realm"  # (the first chunk alone)
    # the game says it isn't online: dropped at once, its batch too, and the rest of the chunks never go
    lua.eval("AGPS_FIRE")("CHAT_MSG_SYSTEM", NOT_FOUND.replace("%s", "Gone-Realm"))
    assert V.collectors["Gone-Realm"] is None and V.Offline("Gone-Realm")
    assert len(list(V.pending().keys())) == 0
    _later(lua)
    assert [s for s in _sent(lua) if s[0] == "WHISPER"] == []
    # its records not marked: they go to another Collector later
    assert all(not r.sent for r in V.Store().records.values())
    # the ticks after: nothing to it, nor any answer to it
    lua.execute("AGPS_T = AGPS_T + 60")
    V.Tick()
    assert [s for s in _sent(lua) if s[0] == "WHISPER"] == []
    assert V.Whisper("A\tb2", "Gone-Realm") is False
    # heard again: online, handed to again
    lua.execute("AGPS_T = AGPS_T + 60")
    V.OnMessage("AGPSv1", "C\t1420", "CHANNEL", "Gone-Realm")
    assert not V.Offline("Gone-Realm")
    assert V.HandOff("Gone-Realm")
    assert [s[1] for s in _sent(lua) if s[0] == "WHISPER"] == ["Gone-Realm"]
    _later(lua)
    assert len([s for s in _sent(lua) if s[0] == "WHISPER"]) >= 1  # (the rest, the first having gone through)


def test_offline_for_ten_minutes_at_most(game):
    lua, ns = game
    V = ns.Volunteers
    V.Whisper("A\tb1", "Away-Realm")
    lua.eval("AGPS_FIRE")("CHAT_MSG_SYSTEM", NOT_FOUND.replace("%s", "Away-Realm"))
    assert V.Offline("Away-Realm")
    lua.execute(f"AGPS_T = AGPS_T + {int(V.OFFLINE_FOR) + 1}")
    assert not V.Offline("Away-Realm")


def test_someone_we_never_whispered_isnt_dropped(game):
    lua, ns = game
    V = ns.Volunteers
    V.OnMessage("AGPSv1", "C\t1420", "CHANNEL", "Col-Realm")
    lua.eval("AGPS_FIRE")("CHAT_MSG_SYSTEM", NOT_FOUND.replace("%s", "Col-Realm"))
    assert V.collectors["Col-Realm"] is not None and not V.Offline("Col-Realm")


def test_the_sweep_lets_go_of_what_the_session_is_done_with(game):
    # (the perf agent's soak, 2026-12-04: a 6-hour session's tables only grew; V.Sweep, from V.Tick every SWEEP_EVERY,
    # in memory only)
    lua, ns = game
    V = ns.Volunteers
    _many(lua, ns, 3)
    lua.execute("AGPS_T = AGPS_T + 1000")
    V.OnMessage("AGPSv1", "C\t1420", "CHANNEL", "Quiet-Realm")
    V.OnMessage("AGPSv1", "S\t1420", "CHANNEL", "Scan-Realm")
    assert V.HandOff("Quiet-Realm")
    V.Whisper("A\tb1", "Away-Realm")
    lua.eval("AGPS_FIRE")("CHAT_MSG_SYSTEM", NOT_FOUND.replace("%s", "Away-Realm"))
    _sent(lua)
    # a batch never answered: dropped after HEARD_FOR, its records not marked, so they go again
    lua.execute(f"AGPS_T = AGPS_T + {int(V.HEARD_FOR) + 1}")
    V.Sweep()
    assert len(list(V.pending().keys())) == 0
    assert all(not r.sent for r in V.Store().records.values())
    assert V.collectors["Quiet-Realm"] is None and V.offline["Away-Realm"] is None
    assert V.heard["Scan-Realm"] is not None  # (a volunteer heard is kept HEARD_KEEP)
    V.OnMessage("AGPSv1", "C\t1420", "CHANNEL", "Quiet-Realm")
    assert V.HandOff("Quiet-Realm")
    lua.execute(f"AGPS_T = AGPS_T + {int(V.HEARD_KEEP) + 1}")
    V.Sweep()
    assert V.heard["Scan-Realm"] is None and V.heard["Quiet-Realm"] is None
    # (the saved store: never touched)
    assert len(list(V.Store().records.keys())) == 3


def test_a_whisper_held_in_the_send_queue_is_ours_from_when_it_went(game):
    # (issue #1089, "No player named '...' is currently playing" in a Scanner's chat: the minute counted from when the
    # whisper was queued, so one the game's throttle held back past it had its answer shown)
    lua, ns = game
    V = ns.Volunteers
    f = _filter(lua)
    lua.execute("""
      AGPS_HOLD = true
      local send = AGPS_NS.Import.io.send
      AGPS_NS.Import.io.send = function(...)
        if AGPS_HOLD then return 8 end -- (the server's throttle: tried again a moment later)
        return send(...)
      end
    """)
    V.Whisper("A\tb1", "Late-Realm")
    assert [s for s in _sent(lua) if s[0] == "WHISPER"] == []
    lua.execute(f"AGPS_T = AGPS_T + {int(V.WHISPERED_FOR) + 30}")
    lua.execute("AGPS_HOLD = false")
    _later(lua)
    assert [s[1] for s in _sent(lua) if s[0] == "WHISPER"] == ["Late-Realm"]
    ours = NOT_FOUND.replace("%s", "Late-Realm")
    assert f(None, "CHAT_MSG_SYSTEM", ours)[0] is True
    lua.eval("AGPS_FIRE")("CHAT_MSG_SYSTEM", ours)
    assert V.Offline("Late-Realm")
