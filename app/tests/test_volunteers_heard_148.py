"""The volunteers heard nobody (1.4.8, Kooki3z 2026-12-05: the Scout window said "Volunteers heard: none yet" the day
1.4.7.1 shipped). Two causes, VolunteersComm.lua:

- The game keeps each channel's number from one login to the next (chat-cache.txt): after 1.4.7's join took /1,
  General stayed at /2 for good, so /1 stayed free below the game's channels and 1.4.7.1's "never a number of the
  game's" rule never let our channel join again. Now that hole is joined and ours is moved up past the game's own
  channels (C_ChatInfo.SwapChatChannelsByChannelIndex), General back at /1. The player's own channels are never
  swapped; when the move can't be done ours is left and not tried again this session.
- The player's own announcement, come back on the joined channel, was dropped (V.IsMe, since 1.4.7), so the player
  never saw itself listed. Kooki3z: his own row must come only from that echo, as it shows the channel works; never
  added otherwise.

Synthetic data only."""

import pytest

pytest.importorskip("lupa.lua51")

from test_volunteers_channel_1471 import _chans, _start, _tick  # noqa: E402

SWAP = """
  C_ChatInfo = C_ChatInfo or {}
  AGPS_SWAPS = 0
  C_ChatInfo.SwapChatChannelsByChannelIndex = function(a, b)
    AGPS_SWAPS = AGPS_SWAPS + 1
    AGPS_CHANS[a], AGPS_CHANS[b] = AGPS_CHANS[b], AGPS_CHANS[a]
  end
"""

# (the game's channels at 2-5 since 1.4.7's join took /1: kept so at every login after)
PUSHED = 'AGPS_CHANS = { [2] = "General", [3] = "Trade", [4] = "LocalDefense", [5] = "LookingForGroup", [6] = "Mine" }'


@pytest.fixture()
def game():
    lua, ns = _start("collector")
    lua.execute(SWAP)
    yield lua, ns
    lua.execute("C_ChatInfo.SwapChatChannelsByChannelIndex = nil")
    ns.settings.gps.volunteerRole = "none"


def _ready(lua, ns):
    lua.execute(f"AGPS_T = AGPS_T + {ns.Volunteers.JOIN_SETTLE + 1}")
    ns.Volunteers.ChannelReady()
    lua.execute(f"AGPS_T = AGPS_T + {ns.Volunteers.JOIN_SETTLE + 1}")


def test_the_hole_1_4_7_left_is_joined_and_ours_moved_above_the_games_channels(game):
    lua, ns = game
    V = ns.Volunteers
    lua.execute(PUSHED)
    _ready(lua, ns)
    assert V.ChannelId() == 5
    # (General back at /1, the game's channels back at their numbers; the player's own untouched)
    assert _chans(lua) == {1: "General", 2: "Trade", 3: "LocalDefense", 4: "LookingForGroup", 5: "AGPSVolunteers",
                           6: "Mine"}
    assert lua.eval("AGPS_JOINS") == 1 and lua.eval("#AGPS_LEFT") == 0
    assert V.ChannelId() == 5 and lua.eval("AGPS_JOINS") == 1  # (kept: nothing more)


def test_without_the_swap_the_hole_is_never_taken(game):
    lua, ns = game
    V = ns.Volunteers
    lua.execute("C_ChatInfo.SwapChatChannelsByChannelIndex = nil")
    lua.execute(PUSHED)
    _ready(lua, ns)
    assert V.ChannelId() is None and lua.eval("AGPS_JOINS") == 0


def test_a_players_own_channel_in_between_is_never_swapped(game):
    lua, ns = game
    V = ns.Volunteers
    lua.execute('AGPS_CHANS = { [2] = "General", [3] = "Mine", [4] = "Trade", [5] = "LocalDefense" }')
    _ready(lua, ns)
    assert V.ChannelId() is None and lua.eval("AGPS_JOINS") == 0 and lua.eval("AGPS_SWAPS") == 0


def test_a_swap_that_does_not_take_leaves_ours_and_is_not_tried_again(game):
    lua, ns = game
    V = ns.Volunteers
    lua.execute("C_ChatInfo.SwapChatChannelsByChannelIndex = function() AGPS_SWAPS = AGPS_SWAPS + 1 end")
    lua.execute(PUSHED)
    _ready(lua, ns)
    assert V.ChannelId() is None
    assert list(lua.eval("AGPS_LEFT").values()) == ["AGPSVolunteers"] and 1 not in _chans(lua)
    assert V.ChannelId() is None and lua.eval("AGPS_JOINS") == 1  # (this session: not again)


def test_too_few_game_channels_after_the_move_leaves_ours(game):
    lua, ns = game
    V = ns.Volunteers
    lua.execute('AGPS_CHANS = { [2] = "General", [3] = "Trade" }')
    _ready(lua, ns)
    assert V.ChannelId() is None  # (ours would be /3: one of the low numbers)
    assert _chans(lua) == {1: "General", 2: "Trade"} and list(lua.eval("AGPS_LEFT").values()) == ["AGPSVolunteers"]


# ---- the player's own row: only from its announcement come back on the channel ------------------------------------

ECHO = """
  -- (the game hands a channel's addon message back to its sender too: only on a channel the player is in)
  AGPS_NS.Import.io.send = function(prefix, msg, channel, target)
    AGPS_SENT[#AGPS_SENT + 1] = { prefix = prefix, msg = msg, channel = channel, target = target }
    if channel == "CHANNEL" and AGPS_CHANS[target] then
      AGPS_NS.Volunteers.OnMessage(prefix, msg, "CHANNEL", "Me Myname")
    end
    return 0
  end
"""


def _announce(lua, ns):
    lua.execute("AGPS_T = AGPS_T + 1000")
    for _ in range(ns.Volunteers.CHANNEL_WAIT + 2):
        _tick(lua, ns)


def test_the_players_own_row_comes_from_its_announcement_back_on_the_joined_channel(game):
    lua, ns = game
    V = ns.Volunteers
    lua.execute(ECHO)
    lua.execute(PUSHED)
    _ready(lua, ns)
    assert V.heard["Me Myname"] is None
    _announce(lua, ns)
    assert ("CHANNEL", 5) in [(str(m.channel), m.target) for m in lua.eval("AGPS_SENT").values()]
    me = V.heard["Me Myname"]
    assert me is not None and me.me and me.role == "collector" and me.zone == 1420
    # (listed only: never handed to, never a Collector of its own)
    assert V.collectors["Me Myname"] is None


def test_no_own_row_when_the_channel_is_not_joined(game):
    lua, ns = game
    V = ns.Volunteers
    lua.execute(ECHO)
    lua.execute("C_ChatInfo.SwapChatChannelsByChannelIndex = nil IsInGuild = function() return true end")
    lua.execute(PUSHED)
    _ready(lua, ns)
    _announce(lua, ns)
    sent = [str(m.channel) for m in lua.eval("AGPS_SENT").values()]
    assert "GUILD" in sent and "CHANNEL" not in sent
    assert V.heard["Me Myname"] is None


def test_only_the_channel_echo_of_an_announcement_lists_the_player(game):
    lua, ns = game
    V = ns.Volunteers
    for kind, channel in (("C\t1420", "GUILD"), ("C\t1420", "WHISPER"), ("Q\t1420", "CHANNEL"), ("D\t1\tA\t5\t9", "CHANNEL")):
        V.OnMessage("AGPSv1", kind, channel, "Me Myname")
    assert V.heard["Me Myname"] is None
    V.OnMessage("AGPSv1", "S\t1429", "CHANNEL", "Me Myname")
    assert V.heard["Me Myname"].role == "scanner" and V.heard["Me Myname"].me
    ns.settings.gps.volunteerRole = "none"  # (Neither hears nothing, itself neither)
    V.heard["Me Myname"] = None
    V.OnMessage("AGPSv1", "C\t1420", "CHANNEL", "Me Myname")
    assert V.heard["Me Myname"] is None
