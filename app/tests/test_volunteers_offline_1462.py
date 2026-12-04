"""1.4.6.2 (Kooki3z 2026-12-04): two changes on 1.4.6.1.

1. A volunteer's hand-off whispered to a Collector who just logged off filled the chat with the game's "No player named
   '...' is currently playing." A chat filter (CHAT_MSG_SYSTEM, built from the game's own ERR_CHAT_PLAYER_NOT_FOUND_S)
   hides that line only for a name we whispered within the last minute. On it, the name is no longer a Collector near,
   its batch waiting for an answer is dropped (its records stay not handed on, to go again later), its chunks still
   queued are not sent, and it gets no whisper for 10 minutes.
2. Telling other AzerothGPS players apart is taken out: no hello, no player icons, no options for them, no newer-version
   notice. The volunteers' own protocol (the "C" / "S" announcements, the hand-offs and their "A" answers) is as it was;
   a hello ("H") from an older build is ignored."""

import pathlib
import re

import pytest

pytest.importorskip("lupa.lua51")

ADDON = pathlib.Path(__file__).resolve().parents[2] / "addon" / "AzerothGPS"


@pytest.fixture()
def game():
    from azerothgps.gameharness import start
    lua, ns = start()
    lua.execute("""
      AGPS_SENT, AGPS_CHAT = {}, {}
      AGPS_SEND_LIMIT = nil -- (a number: the game's own count full after that many, the rest refused for now)
      AGPS_NS.Import.io.send = function(prefix, msg, channel, target)
        if AGPS_SEND_LIMIT and #AGPS_SENT >= AGPS_SEND_LIMIT then return 3 end
        AGPS_SENT[#AGPS_SENT + 1] = { prefix = prefix, msg = msg, channel = channel, target = target }
        return 0
      end
      DEFAULT_CHAT_FRAME.AddMessage = function(_, text) AGPS_CHAT[#AGPS_CHAT + 1] = text end
      ERR_CHAT_PLAYER_NOT_FOUND_S = "No player named '%s' is currently playing."
      AzerothGPS_Collected = nil
      UnitName = function(u) if u == "player" then return "Me" end end
      C_Map = C_Map or {}
      C_Map.GetBestMapForUnit = function() return 1420 end
      IsInInstance = function() return false end
      InCombatLockdown = function() return false end
      UnitAffectingCombat = function() return false end
      UnitIsAFK = function() return false end
      IsInGuild = function() return true end
      GetChannelName = function() return 5 end
    """)
    ns.settings.gps.volunteerRole = "none"
    ns.Volunteers.Refresh()
    lua.execute("AzerothGPS_Collected = nil")
    yield lua, ns
    ns.settings.gps.volunteerRole = "none"


def _sent(lua):
    return [(str(m.channel), str(m.target) if m.target else None, str(m.msg)) for m in lua.eval("AGPS_SENT").values()]


def _clear(lua):
    lua.execute("AGPS_SENT, AGPS_CHAT = {}, {}")


def _records(lua, ns, n):
    lua.execute("""
      local recs = AGPS_NS.Volunteers.Store().records
      for i = 1, (...) do
        recs["k" .. i] = { id = 1000 + i, name = "Npc " .. i, cont = 0, x = i * 30.5, y = 500.25, z = 10.5, prec = 28,
          react = 4, level = 60, first = 1764600000, last = 1764600000 + i, n = 1 }
      end
    """, n)
    return ns.Volunteers.Store().records


def _system(lua, msg):
    """The game's system line through our filter: (hidden, the message passed on)."""
    return tuple(lua.eval("""function(msg)
      local fn = AGPS_NS.Volunteers.OfflineFilter
      local hide, out = fn(DEFAULT_CHAT_FRAME, "CHAT_MSG_SYSTEM", msg, "", "", "")
      return hide, out
    end""")(msg))


def _scanner_handing_to(lua, ns, who, records=1):
    V = ns.Volunteers
    ns.settings.gps.volunteerRole = "scanner"
    V.Refresh()
    _records(lua, ns, records)
    lua.execute("AGPS_T = AGPS_T + 1")
    V.OnMessage("AGPSv1", "C\t1420", "CHANNEL", who)
    return V.HandOff(who)


def test_the_filter_is_on_chat_msg_system_and_built_from_the_games_own_text(game):
    lua, ns = game
    V = ns.Volunteers
    V.Refresh()
    V.Refresh()
    # (the harness keeps the chat filters added: ours once, on the game's system lines)
    assert lua.eval("""(function()
      local n = 0
      for _, f in ipairs(AGPS_CHAT_FILTERS.CHAT_MSG_SYSTEM or {}) do
        if f == AGPS_NS.Volunteers.OfflineFilter then n = n + 1 end
      end
      return n
    end)()""") == 1
    assert V.NotPlayingName("No player named 'Col-Realm' is currently playing.") == "Col-Realm"
    assert V.NotPlayingName("No player named 'Ab.c' is currently playing.") == "Ab.c"
    assert V.NotPlayingName("Col-Realm has gone offline.") is None
    # (another language's text: the pattern is the game's string, whatever it says)
    lua.execute("ERR_CHAT_PLAYER_NOT_FOUND_S = \"Kein Spieler namens '%s' ist momentan online.\"")
    assert V.NotPlayingName("Kein Spieler namens 'Col' ist momentan online.") == "Col"
    lua.execute("ERR_CHAT_PLAYER_NOT_FOUND_S = nil")
    assert V.NotPlayingName("No player named 'Col' is currently playing.") is None  # (no text: nothing hidden)


def test_the_filter_hides_only_our_own_whispers_failures(game):
    lua, ns = game
    assert _scanner_handing_to(lua, ns, "Col-Realm")
    hide, out = _system(lua, "No player named 'Col-Realm' is currently playing.")
    assert hide is True
    # (the player's own whisper to someone else, and any other system line: shown, untouched)
    msg = "No player named 'Friend' is currently playing."
    hide, out = _system(lua, msg)
    assert hide is False and str(out) == msg
    hide, out = _system(lua, "You are now Away.")
    assert hide is False and str(out) == "You are now Away."
    # (our whisper more than a minute ago: the error is no longer ours to hide)
    assert _scanner_handing_to(lua, ns, "Old-Realm")
    lua.execute("AGPS_T = AGPS_T + 61")
    hide, _ = _system(lua, "No player named 'Old-Realm' is currently playing.")
    assert hide is False


def test_the_error_without_a_realm_matches_the_name_we_whispered(game):
    lua, ns = game
    assert _scanner_handing_to(lua, ns, "Col-Realm")
    hide, _ = _system(lua, "No player named 'col' is currently playing.")
    assert hide is True and ns.Volunteers.IsOffline("Col-Realm")
    # (an error naming another realm's player is not ours)
    assert _scanner_handing_to(lua, ns, "Two-Realm")
    hide, _ = _system(lua, "No player named 'Two-Elsewhere' is currently playing.")
    assert hide is False and not ns.Volunteers.IsOffline("Two-Realm")


def test_no_more_whispers_to_an_offline_name_and_its_records_stay_unsent(game):
    lua, ns = game
    V = ns.Volunteers
    # (a big batch, the game's own count full after 3: the rest waiting in the send queue)
    lua.execute("AGPS_SEND_LIMIT = 3")
    batch = _scanner_handing_to(lua, ns, "Col-Realm", records=V.BATCH)
    assert batch
    assert len([m for m in _sent(lua) if m[1] == "Col-Realm"]) == 3 and ns.Import.Pump() > 0
    hide, _ = _system(lua, "No player named 'Col-Realm' is currently playing.")
    assert hide is True
    assert V.pending()[batch] is None and V.collectors["Col-Realm"] is None
    # (the queue drained over time: nothing more to that name)
    _clear(lua)
    lua.execute("AGPS_SEND_LIMIT = nil AGPS_T = AGPS_T + 120")
    assert ns.Import.Pump() == 0
    assert [m for m in _sent(lua) if m[1] == "Col-Realm"] == []
    # (its answer can't mark them now; they go again later)
    V.OnMessage("AGPSv1", "A\t" + str(batch), "WHISPER", "Col-Realm")
    assert all(r.sent is None for r in V.Store().records.values())
    # (heard again within 10 minutes: no hand-off to it)
    lua.execute("AGPS_T = AGPS_T + 60")
    V.OnMessage("AGPSv1", "C\t1420", "CHANNEL", "Col-Realm")
    assert V.CollectorNear(lua.eval("GetTime()")) is None and V.HandOff("Col-Realm") is None
    lua.execute("AGPS_T = AGPS_T + 100 AGPS_NS.Volunteers.Tick()")
    assert [m for m in _sent(lua) if m[1] == "Col-Realm"] == []
    # (after 10 minutes, heard again: hand-offs resume)
    lua.execute("AGPS_T = AGPS_T + 600")
    V.OnMessage("AGPSv1", "C\t1420", "CHANNEL", "Col-Realm")
    assert V.CollectorNear(lua.eval("GetTime()")) == "Col-Realm"
    assert V.HandOff("Col-Realm")


def test_the_volunteer_protocol_still_works(game):
    lua, ns = game
    V = ns.Volunteers
    batch = _scanner_handing_to(lua, ns, "Col-Realm")
    sent = _sent(lua)
    assert batch and sent and all(ch == "WHISPER" and to == "Col-Realm" and m.startswith("R\t") for ch, to, m in sent)
    V.OnMessage("AGPSv1", "A\t" + str(batch), "WHISPER", "Col-Realm")
    assert V.Store().records["k1"].sent
    # (a Scanner's and a Collector's announcements, still on the channel and in the guild)
    _clear(lua)
    lua.execute("AGPS_T = AGPS_T + 1000 AGPS_NS.Volunteers.Tick()")
    assert ("CHANNEL", "5", "S\t1420") in _sent(lua) and ("GUILD", None, "S\t1420") in _sent(lua)
    ns.settings.gps.volunteerRole = "collector"
    V.Refresh()
    _clear(lua)
    lua.execute("AGPS_T = AGPS_T + 1000 AGPS_NS.Volunteers.Tick()")
    assert ("GUILD", None, "C\t1420") in _sent(lua)
    # (a Collector takes a hand-off and answers)
    _clear(lua)
    rec = lua.eval("{ id = 31839, cont = 0, x = 5803.4, y = 652.1, z = 640.5, prec = 28, n = 3, name = 'Guard',"
                   " first = 1764600000, last = 1764600100 }")
    for m in V.Chunks("b7", V.Pack(lua.table_from([rec]))).values():
        V.OnMessage("AGPSv1", str(m), "WHISPER", "Scan-Realm")
    assert _sent(lua)[-1] == ("WHISPER", "Scan-Realm", "A\tb7")


def test_the_heard_hook_is_called_and_does_nothing_itself(game):
    lua, ns = game
    V = ns.Volunteers
    ns.settings.gps.volunteerRole = "scanner"
    V.Refresh()
    lua.execute("""
      AGPS_HEARD = {}
      local was = AGPS_NS.Volunteers.OnHeard
      AGPS_HEARD_WAS = was
      AGPS_NS.Volunteers.OnHeard = function(sender, kind, zone) AGPS_HEARD[#AGPS_HEARD + 1] = kind .. " " .. sender end
    """)
    try:
        V.OnMessage("AGPSv1", "H\t1.4.6", "CHANNEL", "Old-Realm")
        V.OnMessage("AGPSv1", "C\t1420", "CHANNEL", "Col-Realm")
        V.OnMessage("AGPSv1", "S\t1420", "CHANNEL", "Scan-Realm")
        assert [str(h) for h in lua.eval("AGPS_HEARD").values()] == ["H Old-Realm", "C Col-Realm", "S Scan-Realm"]
    finally:
        lua.execute("AGPS_NS.Volunteers.OnHeard = AGPS_HEARD_WAS")
    # (the hook as shipped: nothing said, nothing kept, an old build's hello ignored)
    _clear(lua)
    for _ in range(20):
        V.OnMessage("AGPSv1", "H\t1.5.0", "CHANNEL", "Old-Realm")
    assert _sent(lua) == [] and list(lua.eval("AGPS_CHAT").values()) == []
    assert V.collectors["Old-Realm"] is None and V.heard["Old-Realm"] is None


def test_a_non_volunteer_sends_nothing(game):
    lua, ns = game
    V = ns.Volunteers
    ns.settings.gps.volunteerRole = "none"
    V.Refresh()
    _records(lua, ns, 3)
    _clear(lua)
    lua.execute("""
      AGPS_FIRE('PLAYER_LOGIN')
      AGPS_FIRE('PLAYER_ENTERING_WORLD', true, false)
      AGPS_T = AGPS_T + 400
      AGPS_FIRE('ZONE_CHANGED_NEW_AREA')
      AGPS_NS.Volunteers.Tick()
    """)
    V.OnMessage("AGPSv1", "C\t1420", "CHANNEL", "Col-Realm")
    V.OnMessage("AGPSv1", "H\t1.4.6", "GUILD", "Friend-Realm")
    lua.execute("AGPS_T = AGPS_T + 400 AGPS_NS.Volunteers.Tick() AGPS_NS.Import.Pump()")
    assert [m for m in _sent(lua) if m[2].split("\t")[0] in ("H", "C", "S", "R", "A")] == []
    assert V.collectors["Col-Realm"] is None


def test_core_has_no_icons_hello_options_or_version_notice(game):
    lua, ns = game
    V = ns.Volunteers
    for gone in ("users", "HeardUser", "UserKind", "RefreshIcons", "HelloReset", "SayHello", "NewerRelease"):
        assert V[gone] is None, gone
    st = ns.DEFAULTS.gps
    assert st.helloShare is None and st.playerIcons is None
    keys = {str(c.key) for c in ns.Options.settingControls.values()} if ns.Options.settingControls else set()
    assert "helloShare" not in keys and "playerIcons" not in keys
    src = "\n".join(p.read_text(encoding="utf-8") for p in ADDON.rglob("*.lua"))
    for word in ("helloShare", "playerIcons", "GetNamePlateForUnit", "NewerRelease", "A newer AzerothGPS is out",
                 '["Uses AzerothGPS"]', '["AzerothGPS Collector"]', '["AzerothGPS Scanner"]'):
        assert word not in src, word
    # (no "H" hello said anywhere: only the volunteers' kinds)
    assert not re.search(r'"H\\t', src)
