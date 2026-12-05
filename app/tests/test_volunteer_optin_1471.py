"""Data volunteering is opt-in (1.4.7.1, Kooki3z 2026-12-05; Core.lua's DEFAULTS and its one-time move, Setup.lua's
volunteers' page). Scanner was the default from 1.4.6 to 1.4.7 (and 1.4.6 moved everyone who hadn't picked to it). Now
a new install is Neither; a player whose role wasn't their own pick (no db.volunteerPicked) goes back to Neither once,
in every profile, and gets the page once more with nothing picked on it; a Scanner or Collector the player picked
stays. Neither picked (on the page or in Options) stays, login after login. Neither does nothing: no notes, no whispers,
no channel."""

import pytest

from test_setup import _close, _relog, _start, enter_world, popups

pytest.importorskip("lupa.lua51")

# (a 1.4.7 player who never picked: 1.4.6 moved them to Scanner; an Alt profile too, a Main profile's own Collector)
UNPICKED = ('AzerothGPSDB = { setup = { shown = 1, done = "1.4.5" }, volunteerAsked = true, volunteerScanner146 = true, '
            'settings = { gps = { volunteerRole = "scanner" } }, '
            'profiles = { Alt = { gps = { volunteerRole = "scanner" } }, Main = { gps = { volunteerRole = "collector" } } }, '
            'chars = {} }')
PICKED = ('AzerothGPSDB = { setup = { shown = 1, done = "1.4.5" }, volunteerAsked = true, volunteerScanner146 = true, '
          'volunteerPicked = true, settings = { gps = { volunteerRole = "%s" } }, '
          'profiles = { Alt = { gps = { volunteerRole = "collector" } } }, chars = {} }')


def _role(ns):
    return str(ns.settings.gps.volunteerRole)


def _to_the_page(lua, ns):
    """The update's logins: What's New first, the next login the volunteers' page alone (test_setup's updating player)."""
    enter_world(lua, ns)
    if ns.WhatsNew.Shown():
        _close(ns.WhatsNew.window)
        lua, ns = _relog(lua)
        enter_world(lua, ns)
    return lua, ns


def _checked(pn):
    return [str(b.role) for b in pn.radios.values() if b.dot.GetChecked(b.dot)]


def test_a_new_install_is_neither_and_options_default_is_neither():
    lua, ns = _start()
    assert str(ns.DEFAULTS.gps.volunteerRole) == "none"
    assert _role(ns) == "none" and str(ns.Volunteers.Role()) == "none" and not ns.Volunteers.On()
    assert ns.db.volunteerPicked is None
    assert ns.db.volunteerOptIn1471 is True


def test_a_player_who_never_picked_goes_back_to_neither_once_and_is_asked_with_nothing_picked():
    lua, ns = _start(saved=UNPICKED)
    assert _role(ns) == "none" and not ns.Volunteers.On()
    assert str(ns.db.profiles.Alt.gps.volunteerRole) == "none"
    assert str(ns.db.profiles.Main.gps.volunteerRole) == "none"  # (no pick known: every profile's is the default's)
    assert ns.db.volunteerAsked is None and ns.db.volunteerOptIn1471 is True
    lua, ns = _to_the_page(lua, ns)
    S = ns.Setup
    assert popups(lua) == ["AzerothGPSSetup"] and S.only == "volunteers"
    pn = S.window.panels.volunteers
    assert _checked(pn) == []  # (it asks: nothing picked, Scanner least of all)
    assert _role(ns) == "none"
    # (closed without a pick: still Neither, and not asked again)
    S.Close(True)
    for _ in range(2):
        lua, ns = _relog(lua)
        enter_world(lua, ns)
        assert _role(ns) == "none" and "AzerothGPSSetup" not in popups(lua)


@pytest.mark.parametrize("role", ["scanner", "collector"])
def test_a_role_the_player_picked_stays(role):
    lua, ns = _start(saved=PICKED % role)
    assert _role(ns) == role and str(ns.Volunteers.Role()) == role and ns.Volunteers.On()
    assert str(ns.db.profiles.Alt.gps.volunteerRole) == "collector"
    assert ns.db.volunteerAsked is True  # (not asked again)
    lua, ns = _relog(lua)
    assert _role(ns) == role


def test_the_move_happens_once():
    lua, ns = _start(saved=UNPICKED)
    assert _role(ns) == "none"
    ns.settings.gps.volunteerRole = "scanner"  # (set later without the pick flag, by whatever: kept)
    lua, ns = _relog(lua)
    assert _role(ns) == "scanner"


@pytest.mark.parametrize("where", ["setup", "options"])
def test_a_pick_on_the_page_or_in_options_is_kept_login_after_login(where):
    lua, ns = _start(saved=UNPICKED)
    want = "scanner"
    if where == "setup":
        lua, ns = _to_the_page(lua, ns)
        S = ns.Setup
        pn = S.window.panels.volunteers
        b = next(b for b in pn.radios.values() if str(b.role) == want)
        b._scripts["OnClick"](b, "LeftButton")
        assert _checked(pn) == [want]
        S.Close(True)
    else:
        O = ns.Options
        assert O.ShowPage("General") is True
        c = next(c for c in O.settingControls.values() if str(c.key) == "volunteerRole")
        b = next(b for b in c.control.values() if str(b.value) == want)
        b._scripts["OnClick"](b, "LeftButton")
    assert _role(ns) == want and ns.db.volunteerPicked is True
    for _ in range(2):
        lua, ns = _relog(lua)
        enter_world(lua, ns)
        assert _role(ns) == want and str(ns.Volunteers.Role()) == want
        assert "AzerothGPSSetup" not in popups(lua)


def test_neither_notes_nothing_whispers_nothing_and_joins_no_channel():
    lua, ns = _start()
    lua.execute("""
      AGPS_SENT, AGPS_JOINS = {}, 0
      AGPS_NS.Import.io.send = function(prefix, msg, channel, target)
        AGPS_SENT[#AGPS_SENT + 1] = channel
        return 0
      end
      GetChannelName = function() return 0 end
      JoinTemporaryChannel = function() AGPS_JOINS = AGPS_JOINS + 1 end
      IsInGuild = function() return true end
    """)
    V = ns.Volunteers
    assert not V.On()
    lua.execute("AGPS_T = AGPS_T + 1000")
    for _ in range(10):
        V.Tick()
    assert V.ChannelId() is None
    V.OnMessage("AGPSv1", "C\t1420", "CHANNEL", "Col-Realm")  # (a Collector heard: nothing handed to it)
    assert V.collectors["Col-Realm"] is None
    assert lua.eval("AGPS_JOINS") == 0 and len(lua.eval("AGPS_SENT")) == 0
    assert V.Note("target") is False  # (nothing noted)
    assert lua.eval("AzerothGPS_Collected") is None  # (no store made: nothing kept)
