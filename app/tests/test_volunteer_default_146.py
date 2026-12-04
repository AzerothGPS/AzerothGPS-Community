"""The data volunteers Scanner by default (1.4.6, Kooki3z 2026-12-02; Core.lua's DEFAULTS and its one-time move,
Setup.lua's volunteers' page). A new install starts as Scanner; a player who hadn't picked (test builds saved "none",
the old default, for everyone) moves to Scanner once and gets the page once more, Scanner picked on it. Neither picked
(on the page or in Options) is the player's own choice from then on and stays, login after login."""

import pytest

from test_setup import _close, _relog, _start, enter_world, popups

pytest.importorskip("lupa.lua51")

UNPICKED = ('AzerothGPSDB = { setup = { shown = 1, done = "1.4.5" }, volunteerAsked = true, '
            'settings = { gps = { volunteerRole = "none" } }, '
            'profiles = { Alt = { gps = { volunteerRole = "none" } }, Main = { gps = { volunteerRole = "collector" } } }, '
            'chars = {} }')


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


def test_a_new_install_is_a_scanner_and_options_default_is_scanner():
    lua, ns = _start()
    assert str(ns.DEFAULTS.gps.volunteerRole) == "scanner"
    assert _role(ns) == "scanner" and str(ns.Volunteers.Role()) == "scanner" and ns.Volunteers.On()
    assert ns.db.volunteerPicked is None  # (the default, not a pick)
    # (nothing saved at all: the default still)
    ns.settings.gps.volunteerRole = None
    assert str(ns.Volunteers.Role()) == "scanner"


def test_a_player_who_never_picked_moves_to_scanner_once_and_sees_the_page_again():
    lua, ns = _start(saved=UNPICKED)
    assert _role(ns) == "scanner" and ns.db.volunteerScanner146 is True
    assert str(ns.db.profiles.Alt.gps.volunteerRole) == "scanner"
    assert str(ns.db.profiles.Main.gps.volunteerRole) == "collector"  # (a Collector stays one)
    assert ns.db.volunteerAsked is None  # (the page once more, Scanner picked on it)
    lua, ns = _to_the_page(lua, ns)
    assert _role(ns) == "scanner"
    S = ns.Setup
    assert popups(lua) == ["AzerothGPSSetup"] and S.only == "volunteers"
    pn = S.window.panels.volunteers
    assert [str(b.role) for b in pn.radios.values() if b.dot.GetChecked(b.dot)] == ["scanner"]


@pytest.mark.parametrize("where", ["setup", "options"])
def test_neither_picked_stays_neither_login_after_login(where):
    lua, ns = _start(saved=UNPICKED)
    assert _role(ns) == "scanner"
    if where == "setup":
        lua, ns = _to_the_page(lua, ns)
        S = ns.Setup
        pn = S.window.panels.volunteers
        none = next(b for b in pn.radios.values() if str(b.role) == "none")
        none._scripts["OnClick"](none, "LeftButton")
        assert [str(b.role) for b in pn.radios.values() if b.dot.GetChecked(b.dot)] == ["none"]
        S.Close(True)
    else:
        O = ns.Options
        assert O.ShowPage("General") is True
        c = next(c for c in O.settingControls.values() if str(c.key) == "volunteerRole")
        b = next(b for b in c.control.values() if str(b.value) == "none")  # (its Neither radio clicked)
        b._scripts["OnClick"](b, "LeftButton")
    assert _role(ns) == "none" and str(ns.Volunteers.Role()) == "none" and ns.db.volunteerPicked is True
    for _ in range(2):
        lua, ns = _relog(lua)
        enter_world(lua, ns)
        assert _role(ns) == "none" and str(ns.Volunteers.Role()) == "none"
        assert "AzerothGPSSetup" not in popups(lua)  # (asked once; not again)


def test_neither_saved_after_the_move_stays_even_without_the_pick_flag():
    # (the move happens once: a "none" saved after it is the player's, whatever else is saved)
    lua, ns = _start(saved='AzerothGPSDB = { volunteerScanner146 = true, volunteerAsked = true, '
                           'settings = { gps = { volunteerRole = "none" } }, chars = {} }')
    assert _role(ns) == "none" and ns.db.volunteerAsked is True


def test_a_pick_known_before_the_move_is_kept():
    lua, ns = _start(saved='AzerothGPSDB = { volunteerPicked = true, volunteerAsked = true, '
                           'settings = { gps = { volunteerRole = "none" } }, chars = {} }')
    assert _role(ns) == "none" and ns.db.volunteerAsked is True and ns.db.volunteerScanner146 is True
