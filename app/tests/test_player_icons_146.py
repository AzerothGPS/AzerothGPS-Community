"""AzerothGPS players seen (1.4.6, items 212 and 217; VolunteersHello.lua). A tiny hello, the version only, from every
player with "Let other AzerothGPS players see I use it" on (the default), Neither too: on the hidden channel and in the
guild and group, at login and on a new zone, at most every 5 minutes, never in combat; a Neither player still sends
and takes no world data. Volunteers announce their kind (a Scanner "S" now too). A player heard gets an icon left of
the name, on the nameplate when the game gives one (never a forbidden one), on the target frame and in the tooltip:
a Collector the logo, a Scanner the GPS device, any other AzerothGPS player the device in gray; nobody unheard, and
nothing with "Show AzerothGPS icons on players" off. A newer released version heard: one notice a session."""

import pytest

pytest.importorskip("lupa.lua51")


@pytest.fixture()
def game():
    from azerothgps.gameharness import start
    lua, ns = start()
    lua.execute("""
      AGPS_SENT, AGPS_CHAT = {}, {}
      AGPS_NS.Import.io.send = function(prefix, msg, channel, target)
        AGPS_SENT[#AGPS_SENT + 1] = { prefix = prefix, msg = msg, channel = channel, target = target }
        return 0
      end
      DEFAULT_CHAT_FRAME.AddMessage = function(_, text) AGPS_CHAT[#AGPS_CHAT + 1] = text end
      AGPS_COMBAT = false
      InCombatLockdown = function() return AGPS_COMBAT end
      UnitAffectingCombat = function() return AGPS_COMBAT end
      IsInInstance = function() return false end
      UnitIsAFK = function() return false end
      IsInGuild = function() return true end
      GetChannelName = function() return 5 end
      C_Map = C_Map or {}
      C_Map.GetBestMapForUnit = function() return 1420 end
      -- (the units: the player, and other players by unit token)
      AGPS_PLAYERS = { nameplate1 = "Kookies", nameplate2 = "Thrallbro", nameplate3 = "Randomguy", target = "Kookies" }
      UnitName = function(u) if u == "player" then return "Me" end return AGPS_PLAYERS[u] end
      UnitIsPlayer = function(u) return u == "player" or AGPS_PLAYERS[u] ~= nil end
      UnitIsUnit = function(a, b) return a == b end
      -- (the plates the game gives addons: a friendly one in a dungeon is forbidden)
      AGPS_PLATES, AGPS_FORBIDDEN = {}, {}
      C_NamePlate = {
        GetNamePlateForUnit = function(u)
          if not AGPS_PLAYERS[u] or u == "target" then return nil end
          local p = AGPS_PLATES[u]
          if not p then
            p = CreateFrame("Frame")
            p.namePlateUnitToken = u
            p.IsForbidden = function() return AGPS_FORBIDDEN[u] == true end
            AGPS_PLATES[u] = p
          end
          return p
        end,
        GetNamePlates = function()
          local out = {}
          for u in pairs(AGPS_PLAYERS) do
            if u ~= "target" then out[#out + 1] = C_NamePlate.GetNamePlateForUnit(u) end
          end
          return out
        end,
      }
      TargetFrame = CreateFrame("Frame", "TargetFrame")
    """)
    ns.VERSION = "1.4.6"
    st = ns.settings.gps
    st.volunteerRole, st.helloShare, st.playerIcons, st.quietChat = "none", True, True, False
    ns.Volunteers.HelloReset()
    ns.Volunteers.Refresh()
    yield lua, ns
    st.volunteerRole, st.helloShare, st.playerIcons, st.quietChat = "none", None, None, False


def _sent(lua):
    return [(str(m.channel), str(m.msg)) for m in lua.eval("AGPS_SENT").values()]


def _clear(lua):
    lua.execute("AGPS_SENT, AGPS_CHAT = {}, {}")


def _chat(lua):
    return [str(t) for t in lua.eval("AGPS_CHAT").values()]


def test_everyone_says_a_version_only_hello_at_login_and_a_new_zone_at_most_every_five_minutes(game):
    lua, ns = game
    lua.execute("AGPS_FIRE('PLAYER_ENTERING_WORLD')")
    sent = _sent(lua)
    assert ("CHANNEL", "H\t1.4.6") in sent and ("GUILD", "H\t1.4.6") in sent
    assert all(msg == "H\t1.4.6" for _, msg in sent)  # (a Neither player: the hello and nothing else)
    _clear(lua)
    lua.execute("AGPS_T = AGPS_T + 120 AGPS_FIRE('ZONE_CHANGED_NEW_AREA')")
    assert _sent(lua) == []  # (2 minutes on: not yet)
    lua.execute("AGPS_T = AGPS_T + 200 AGPS_COMBAT = true AGPS_FIRE('ZONE_CHANGED_NEW_AREA')")
    assert _sent(lua) == []  # (never in combat)
    lua.execute("AGPS_COMBAT = false AGPS_FIRE('ZONE_CHANGED_NEW_AREA')")
    assert ("GUILD", "H\t1.4.6") in _sent(lua)


def test_the_hello_option_off_says_nothing_and_it_is_on_by_default(game):
    lua, ns = game
    assert ns.DEFAULTS.gps.helloShare is True and ns.DEFAULTS.gps.playerIcons is True
    ns.settings.gps.helloShare = False
    ns.Volunteers.Refresh()
    lua.execute("AGPS_FIRE('PLAYER_ENTERING_WORLD')")
    assert not ns.Volunteers.SayHello() and _sent(lua) == []


def test_a_scanner_announces_its_kind_too_and_a_neither_player_hears_kinds_but_takes_no_data(game):
    lua, ns = game
    V = ns.Volunteers
    ns.settings.gps.volunteerRole = "scanner"
    V.Refresh()
    lua.execute("AGPS_T = AGPS_T + 1000")
    V.Tick()
    assert ("CHANNEL", "S\t1420") in _sent(lua)
    ns.settings.gps.volunteerRole = "none"
    V.Refresh()
    V.OnMessage("AGPSv1", "C\t1420", "CHANNEL", "Kookies-Realm")
    V.OnMessage("AGPSv1", "S\t1420", "CHANNEL", "Thrallbro-Realm")
    V.OnMessage("AGPSv1", "H\t1.4.6", "CHANNEL", "Randomguy-Realm")
    V.OnMessage("AGPSv1", "H\tnot a version", "CHANNEL", "Faker-Realm")
    assert V.UserKind("Kookies") == "collector" and V.UserKind("Thrallbro-Realm") == "scanner"
    assert V.UserKind("Randomguy") == "user" and V.UserKind("Faker") is None and V.UserKind("Nobody") is None
    assert len(V.collectors) == 0  # (no hand-offs for Neither: the Collector isn't kept for one)
    # (a volunteer not heard again for two announcements is just a user)
    lua.execute("AGPS_T = AGPS_T + 700")
    assert V.UserKind("Kookies") == "user"


def _hear_all(ns):
    V = ns.Volunteers
    V.OnMessage("AGPSv1", "H\t1.4.6", "CHANNEL", "Kookies-Realm")
    V.OnMessage("AGPSv1", "C\t1420", "CHANNEL", "Kookies-Realm")
    V.OnMessage("AGPSv1", "S\t1420", "CHANNEL", "Thrallbro-Realm")


def test_nameplates_show_the_logo_the_device_or_nothing_and_never_on_a_forbidden_plate(game):
    lua, ns = game
    V = ns.Volunteers
    _hear_all(ns)
    for u in ("nameplate1", "nameplate2", "nameplate3"):
        lua.execute(f"AGPS_FIRE('NAME_PLATE_UNIT_ADDED', '{u}')")
    plates = lua.eval("AGPS_PLATES")
    col, scan = plates["nameplate1"].agpsUser, plates["nameplate2"].agpsUser
    assert col.IsShown(col) and "CornerLogo" in str(col.tex.GetTexture(col.tex)) and col.kind == "collector"
    assert scan.IsShown(scan) and str(scan.tex.GetTexture(scan.tex)).endswith("Media\\Device")
    assert not scan.tex.IsDesaturated(scan.tex)
    assert plates["nameplate3"].agpsUser is None  # (Randomguy: not heard, no icon)
    # (heard later: the plate on screen gets it then; a plain user is the gray device)
    V.OnMessage("AGPSv1", "H\t1.4.5", "GUILD", "Randomguy")
    user = plates["nameplate3"].agpsUser
    assert user.IsShown(user) and user.kind == "user" and user.tex.IsDesaturated(user.tex)
    # (left of the name, on the base plate: whatever plate addon draws over it)
    point = lua.eval("function(f) local p = f._pts.RIGHT return p and p[3] end")(col)
    assert str(point) == "TOP"
    # (a plate the game keeps from addons: nothing touched)
    lua.execute("AGPS_FORBIDDEN.nameplate2 = true AGPS_PLATES.nameplate2 = nil")
    assert V.PlateIcon("nameplate2") is None and lua.eval("AGPS_PLATES.nameplate2.agpsUser") is None


def test_the_target_frame_and_tooltip_show_it_and_the_option_off_hides_them_all(game):
    lua, ns = game
    V = ns.Volunteers
    _hear_all(ns)
    lua.execute("AGPS_FIRE('PLAYER_TARGET_CHANGED')")
    tf = lua.eval("TargetFrame.agpsUser")
    assert tf.IsShown(tf) and tf.kind == "collector"
    lua.execute("""
      AGPS_TIP = { lines = {} }
      function AGPS_TIP:GetUnit() return "Kookies", "nameplate2" end
      function AGPS_TIP:AddLine(t) self.lines[#self.lines + 1] = t end
    """)
    assert V.TooltipUnit(lua.eval("AGPS_TIP"))
    line = str(lua.eval("AGPS_TIP.lines[1]"))
    assert "Device" in line and "AzerothGPS Scanner" in line
    lua.execute("AGPS_FIRE('NAME_PLATE_UNIT_ADDED', 'nameplate1')")
    ns.settings.gps.playerIcons = False
    V.Refresh()
    assert not tf.IsShown(tf)
    p1 = lua.eval("AGPS_PLATES.nameplate1.agpsUser")
    assert not p1.IsShown(p1)
    lua.execute("AGPS_TIP.lines = {}")
    assert not V.TooltipUnit(lua.eval("AGPS_TIP"))


def test_a_newer_release_heard_says_so_once_a_session_and_test_builds_never(game):
    lua, ns = game
    V = ns.Volunteers
    ns.VERSION = "1.4.6.2"  # (a test build: its release, 1.4.6)
    assert V.NewerRelease("1.4.7") and V.NewerRelease("1.5.0") and V.NewerRelease("2.0.0")
    assert not V.NewerRelease("1.4.6") and not V.NewerRelease("1.4.5") and not V.NewerRelease("1.4.7.1")
    V.OnMessage("AGPSv1", "H\t1.4.7.1", "CHANNEL", "Tester1")
    assert _chat(lua) == []
    V.OnMessage("AGPSv1", "H\t1.4.7", "CHANNEL", "Tester2")
    V.OnMessage("AGPSv1", "H\t1.4.8", "CHANNEL", "Tester3")
    chat = _chat(lua)
    assert len(chat) == 1 and "1.4.7" in chat[0] and "1.4.6.2" in chat[0]
    # (Quiet chat: no notice)
    V.HelloReset()
    _clear(lua)
    ns.settings.gps.quietChat = True
    V.OnMessage("AGPSv1", "H\t1.4.9", "CHANNEL", "Tester4")
    assert _chat(lua) == []
