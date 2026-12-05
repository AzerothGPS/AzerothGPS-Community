"""The volunteers' hidden channel never takes a number the game's own channels use (1.4.7.1, a player: "Why was the /1
channel overwritten with the AGPS Volunteer channel?"; VolunteersComm.lua's V.ChannelId). The game gives a channel the
lowest number free; at login its own channels come in a few seconds after the world is entered. So the join waits for
them (or JOIN_DELAY), and never takes LOW_CHANNELS or below, nor a number below one of the game's; ours already at such
a number (a /reload after 1.4.7) is left, to join after the game's at the next login. Neither leaves it. The player's
own channels are never left or moved. And a whisper the game's send raises an error for (a player with a surname,
1.4.7.1) is dropped without a Lua error: that target waits, the rest still go. Synthetic data only."""

import pytest

pytest.importorskip("lupa.lua51")

# (the game's channels as a stand-in: numbers, the lowest free one to a join, the game's own names)
CHANNELS = """
  AGPS_CHANS, AGPS_LEFT, AGPS_JOINS = {}, {}, 0
  local function Free() for n = 1, 20 do if not AGPS_CHANS[n] then return n end end end
  GetChannelList = function()
    local out = {}
    for n = 1, 20 do
      if AGPS_CHANS[n] then out[#out + 1] = n out[#out + 1] = AGPS_CHANS[n] out[#out + 1] = false end
    end
    return unpack(out)
  end
  GetChannelName = function(name)
    for n = 1, 20 do if AGPS_CHANS[n] == name then return n, name end end
    return 0
  end
  JoinTemporaryChannel = function(name)
    AGPS_JOINS = AGPS_JOINS + 1
    if GetChannelName(name) == 0 then AGPS_CHANS[Free()] = name end
  end
  JoinChannelByName = JoinTemporaryChannel
  LeaveChannelByName = function(name)
    AGPS_LEFT[#AGPS_LEFT + 1] = name
    for n = 1, 20 do if AGPS_CHANS[n] == name then AGPS_CHANS[n] = nil end end
  end
  EnumerateServerChannels = function() return "General", "Trade", "LocalDefense", "LookingForGroup" end
  -- (the game's own channels joining at login, as the game does: each the lowest number free)
  function AGPS_GAME_JOINS()
    for _, name in ipairs({ "General", "Trade", "LocalDefense", "LookingForGroup" }) do
      if GetChannelName(name) == 0 then AGPS_CHANS[Free()] = name end
    end
  end
"""


def _start(role="scanner"):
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
    """)
    lua.execute(CHANNELS)
    ns.Volunteers.ChannelReset()
    ns.settings.gps.volunteerRole = role
    ns.Volunteers.Refresh()
    lua.execute("AzerothGPS_Collected = nil")
    return lua, ns


def _chans(lua):
    t = lua.eval("AGPS_CHANS")
    return {int(k): str(v) for k, v in t.items()}


def _tick(lua, ns, seconds=5):
    lua.execute(f"AGPS_T = AGPS_T + {seconds}")
    ns.Volunteers.Tick()


@pytest.fixture()
def game():
    lua, ns = _start()
    yield lua, ns
    ns.settings.gps.volunteerRole = "none"


def test_the_join_waits_for_the_games_channels_and_comes_after_them(game):
    lua, ns = game
    V = ns.Volunteers
    V.OnChannelEvent("PLAYER_ENTERING_WORLD")
    for _ in range(3):  # (the first seconds in the world: the game's channels not in yet)
        _tick(lua, ns, 1)
        assert V.ChannelId() is None
    assert lua.eval("AGPS_JOINS") == 0 and _chans(lua) == {}
    lua.execute("AGPS_GAME_JOINS()")
    # the game's notice for General (a zone channel: its zoneChannelID), then JOIN_SETTLE for the rest
    V.OnChannelEvent("CHAT_MSG_CHANNEL_NOTICE", "YOU_CHANGED", "", "", "1. General - Durotar", "", "", 1, 1, "General")
    assert V.ChannelId() is None
    lua.execute(f"AGPS_T = AGPS_T + {V.JOIN_SETTLE}")
    assert V.ChannelId() == 5
    assert _chans(lua) == {1: "General", 2: "Trade", 3: "LocalDefense", 4: "LookingForGroup", 5: "AGPSVolunteers"}
    # (and the announcement goes on it)
    lua.execute("AGPS_SENT = {} AGPS_T = AGPS_T + 1000")
    V.Tick()
    assert ("CHANNEL", 5) in [(str(m.channel), m.target) for m in lua.eval("AGPS_SENT").values()]


def test_the_channel_events_reach_it_from_the_game(game):
    lua, ns = game
    V = ns.Volunteers
    lua.execute("AGPS_GAME_JOINS()")
    lua.eval("AGPS_FIRE")("CHAT_MSG_CHANNEL_NOTICE", "YOU_CHANGED", "", "", "1. General", "", "", 1, 1, "General")
    lua.execute(f"AGPS_T = AGPS_T + {V.JOIN_SETTLE}")
    assert V.ChannelId() == 5


def test_no_game_channels_ever_never_takes_a_low_number(game):
    lua, ns = game
    V = ns.Volunteers
    V.OnChannelEvent("PLAYER_ENTERING_WORLD")
    lua.execute(f"AGPS_T = AGPS_T + {V.JOIN_DELAY + 1}")
    assert V.ChannelReady()  # (waited long enough)
    assert V.ChannelId() is None and lua.eval("AGPS_JOINS") == 0  # (but /1 is the lowest free: not taken)
    # (the player's own channels count as taken: above LOW_CHANNELS, it joins after them)
    lua.execute('AGPS_CHANS[1], AGPS_CHANS[2], AGPS_CHANS[3], AGPS_CHANS[4] = "Mine", "Guildies", "Market", "Raid"')
    assert V.ChannelId() == 5
    assert _chans(lua)[1] == "Mine" and lua.eval("#AGPS_LEFT") == 0


def test_a_disabled_game_channel_keeps_its_number(game):
    lua, ns = game
    V = ns.Volunteers
    # (outside a city Trade is listed, disabled, at 2; the player's own channels up to 6; the game's LookingForGroup at 7)
    lua.execute('AGPS_CHANS = { "General", "Trade", "LocalDefense", "Mine", nil, "Other", "LookingForGroup" }')
    assert not V.ChannelReady()  # (seen in: JOIN_SETTLE more for the rest)
    lua.execute(f"AGPS_T = AGPS_T + {V.JOIN_SETTLE + 1}")
    assert V.ChannelId() is None  # (5 is free, below the game's 7)
    lua.execute('AGPS_CHANS[5] = "Friends"')
    assert V.ChannelId() == 8


def test_our_channel_already_at_a_low_number_is_left_and_joins_after_the_games_next_login(game):
    lua, ns = game
    V = ns.Volunteers
    # a /reload after 1.4.7: ours kept /1, General pushed to 2, the rest after it
    lua.execute('AGPS_CHANS = { "AGPSVolunteers", "General", "Trade", "LocalDefense", "LookingForGroup", "Mine" }')
    assert V.ChannelId() is None  # (not used before the game's channels are seen in)
    lua.execute(f"AGPS_T = AGPS_T + {V.JOIN_SETTLE + 1}")
    assert V.ChannelId() is None
    assert list(lua.eval("AGPS_LEFT").values()) == ["AGPSVolunteers"]
    assert _chans(lua) == {2: "General", 3: "Trade", 4: "LocalDefense", 5: "LookingForGroup", 6: "Mine"}
    for _ in range(5):  # (not joined again this session: /1 is free, the game's number)
        _tick(lua, ns)
    assert V.ChannelId() is None and lua.eval("AGPS_JOINS") == 0
    # the next login: the game's channels back at 1-4 (the player's own after them), ours after all of them
    lua.execute('AGPS_CHANS = {}')
    V.ChannelReset()
    V.OnChannelEvent("PLAYER_ENTERING_WORLD")
    _tick(lua, ns, 1)
    assert V.ChannelId() is None
    lua.execute('AGPS_GAME_JOINS() AGPS_CHANS[5] = "Mine"')
    V.OnChannelEvent("CHANNEL_UI_UPDATE")
    lua.execute(f"AGPS_T = AGPS_T + {V.JOIN_SETTLE}")
    assert V.ChannelId() == 6
    assert _chans(lua)[1] == "General" and _chans(lua)[5] == "Mine"


def test_our_channel_above_the_games_is_kept(game):
    lua, ns = game
    V = ns.Volunteers
    lua.execute('AGPS_CHANS = { "General", "Trade", "LocalDefense", "LookingForGroup", "AGPSVolunteers" }')
    V.ChannelReady()
    lua.execute(f"AGPS_T = AGPS_T + {V.JOIN_SETTLE + 1}")
    assert V.ChannelId() == 5 and lua.eval("#AGPS_LEFT") == 0 and lua.eval("AGPS_JOINS") == 0


def test_neither_leaves_our_channel_and_only_ours(game):
    lua, ns = game
    V = ns.Volunteers
    lua.execute('AGPS_CHANS = { "General", "Trade", "LocalDefense", "LookingForGroup", "Mine", "AGPSVolunteers" }')
    ns.settings.gps.volunteerRole = "none"
    V.Refresh()
    assert list(lua.eval("AGPS_LEFT").values()) == ["AGPSVolunteers"]
    assert _chans(lua) == {1: "General", 2: "Trade", 3: "LocalDefense", 4: "LookingForGroup", 5: "Mine"}
    lua.execute(f"AGPS_T = AGPS_T + {V.JOIN_DELAY + 100}")
    for _ in range(5):
        V.Tick()
    assert V.ChannelId() is None and lua.eval("AGPS_JOINS") == 0
    # (a player never in it: nothing left at login)
    lua.execute("AGPS_LEFT = {}")
    V.Refresh()
    assert lua.eval("#AGPS_LEFT") == 0


def test_the_announcement_still_goes_to_the_guild_without_the_channel(game):
    lua, ns = game
    V = ns.Volunteers
    lua.execute("IsInGuild = function() return true end AGPS_SENT = {}")
    lua.execute(f"AGPS_T = AGPS_T + {V.JOIN_DELAY + 1}")
    for _ in range(V.CHANNEL_WAIT + 1):
        _tick(lua, ns)
    assert [(str(m.channel), str(m.msg)) for m in lua.eval("AGPS_SENT").values()] == [("GUILD", "S\t1420")]


# ---- a whisper the game's send raises an error for -----------------------------------------------------------------

def test_a_send_error_to_a_surnamed_player_is_no_lua_error_and_that_target_waits():
    from azerothgps.gameharness import start
    lua, ns = start()
    lua.execute("""
      AGPS_GOT, AGPS_ERRORS = {}, 0
      C_ChatInfo = C_ChatInfo or {}
      C_ChatInfo.SendAddonMessage = function(prefix, msg, channel, target)
        if target == "Bapple Magic" then
          AGPS_ERRORS = AGPS_ERRORS + 1
          error("|WHISPER| " .. prefix .. " " .. channel .. " " .. target)
        end
        AGPS_GOT[#AGPS_GOT + 1] = tostring(target)
        return 0
      end
      UnitName = function(u) if u == "player" then return "Me", "Myname" end end
      IsInInstance = function() return false end
    """)
    I = ns.Import
    # (the name as the game may give it, with a realm: the whisper goes to "First Surname", the realm dropped)
    assert str(ns.WhisperTarget("Bapple Magic-Realm")) == "Bapple Magic"
    assert str(ns.WhisperTarget("Thrall-Realm")) == "Thrall-Realm"  # (no surname: Name-Realm as it is)
    assert ns.WhisperTarget("") is None and ns.WhisperTarget("a|b") is None and ns.WhisperTarget(None) is None
    I.Queue("AGPSv1", "R\tb1\t1/2\tx", "WHISPER", "Bapple Magic")  # (no error raised here)
    I.Queue("AGPSv1", "R\tb1\t2/2\ty", "WHISPER", "Bapple Magic-Realm")
    I.Queue("AGPSv1", "S\t1420", "WHISPER", "Noralana Rose")
    assert lua.eval("AGPS_ERRORS") == 1  # (the first raised; the rest to it dropped, not tried)
    assert list(lua.eval("AGPS_GOT").values()) == ["Noralana Rose"]
    assert I.BadTarget("Bapple Magic")
    I.Queue("AzerothGPS", "!\troute?", "WHISPER", "Bapple Magic")  # (later ones wait BAD_TARGET_FOR)
    assert lua.eval("AGPS_ERRORS") == 1 and I.Pump() == 0
    lua.execute(f"AGPS_T = AGPS_T + {I.BAD_TARGET_FOR + 1}")
    assert not I.BadTarget("Bapple Magic")


def test_a_volunteer_hand_off_to_a_target_whose_send_fails_lets_that_collector_go():
    lua, ns = _start("scanner")
    V = ns.Volunteers
    lua.execute("""
      AGPS_ERRORS = 0
      AGPS_NS.Import.io.send = function(prefix, msg, channel, target)
        if target == "Bapple Magic" then AGPS_ERRORS = AGPS_ERRORS + 1 error("bad target") end
        AGPS_SENT[#AGPS_SENT + 1] = { prefix = prefix, msg = msg, channel = channel, target = target }
        return 0
      end
    """)
    rec = {"id": 999001, "cont": 0, "x": 5803.4, "y": 652.1, "z": 640.5, "prec": 28, "react": 4, "level": 60,
           "first": 1764600000, "last": 1764600100, "n": 3, "name": "Kirin Tor Guard"}
    V.Store().records["k"] = lua.table_from(rec)
    V.OnMessage("AGPSv1", "C\t1420", "CHANNEL", "Bapple Magic")
    assert V.collectors["Bapple Magic"]
    V.HandOff("Bapple Magic")  # (V.Tick's hand-off: no Lua error)
    assert lua.eval("AGPS_ERRORS") == 1
    assert V.collectors["Bapple Magic"] is None and V.Offline("Bapple Magic")
    assert V.Whisper("x", "Bapple Magic") is False
    lua.execute("AGPS_T = AGPS_T + 31")
    V.Tick()
    assert lua.eval("AGPS_ERRORS") == 1  # (not tried again)
