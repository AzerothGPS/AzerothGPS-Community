"""The center map's toggle (1.4.4, Kooki3z: "tick a box for toggle option to display the center map with the same hold
button, if they hold the button for 2 or more seconds then its a hold, less is a toggle and they press it again to
hide the display", and "add option to auto hide when entering combat as a sub choice to enabling toggle"): Options >
Map's "Tap the key to toggle the center map" (`centerMapToggle`, off by default) and under it "Hide when combat starts"
(`centerMapToggleCombat`, on by default, gray while the toggle is off). GPSFrame's G.CenterMapHeld: shown at once on
the key's press either way; let go within 2 seconds it stays shown till the next tap, held 2 seconds or longer it
hides on release (a hold). Keep the center map shown wins; an instance hides it and turns the toggle off."""

import pytest

HIDE_MAPS = "for _, n in ipairs({ 'WorldMapFrame', 'TaxiFrame', 'FlightMapFrame' }) do if _G[n] then _G[n]:Hide() end end"


@pytest.fixture(scope="module")
def game():
    pytest.importorskip("lupa.lua51")
    from azerothgps.gameharness import start
    lua, ns = start()
    ns.Nav.FUN = False
    lua.execute(HIDE_MAPS)
    return lua, ns


@pytest.fixture
def toggle(game):
    lua, ns = game
    st, G = ns.settings.gps, ns.GPS
    st.centerMapToggle, st.centerMapToggleCombat = True, True
    G.ApplySettings()
    yield lua, ns
    lua.execute("AzerothGPS_CenterMap('up')")
    lua.execute("InCombatLockdown = function() return false end")
    ns.inCombat = False
    st.centerMapToggle, st.centerMapToggleCombat = False, True
    st.centerMapKeep, st.centerMapUnlocked = False, False
    G.centerToggled = None
    G.ApplySettings()
    G.SyncCenterMap()


def _key(lua, state, after=0.0):
    """The key pressed ("down") or let go ("up"), `after` seconds on from now."""
    lua.execute(f"AGPS_T = AGPS_T + {after}")
    lua.execute(f"AzerothGPS_CenterMap('{state}')")


def _shown(ns):
    return ns.GPS.CenterMapShown()


def _event(ns, name):
    ev = ns.GPS.centerEvents
    ev._scripts.OnEvent(ev, name)


def test_off_by_default_the_key_is_a_plain_hold(game):
    lua, ns = game
    assert ns.DEFAULTS.gps.centerMapToggle is False and ns.DEFAULTS.gps.centerMapToggleCombat is True
    ns.settings.gps.centerMapToggle = False
    _key(lua, "down")
    assert _shown(ns)
    _key(lua, "up", 0.2)  # (a quick tap: hidden again, as 1.4.3's)
    assert not _shown(ns) and not ns.GPS.centerToggled


def test_a_tap_leaves_it_shown_and_the_next_tap_hides_it(toggle):
    lua, ns = toggle
    _key(lua, "down")
    assert _shown(ns)  # (at once on the press: never waiting the 2 seconds)
    _key(lua, "up", 0.3)
    assert _shown(ns) and ns.GPS.centerToggled is True
    _key(lua, "down", 5)
    assert _shown(ns)  # (still shown while the second tap is down)
    _key(lua, "up", 0.3)
    assert not _shown(ns) and not ns.GPS.centerToggled
    # (and again)
    _key(lua, "down", 1)
    _key(lua, "up", 1.9)
    assert _shown(ns)


@pytest.mark.parametrize("held", [2.0, 3.5])
def test_held_2_seconds_or_longer_it_is_a_hold(toggle, held):
    lua, ns = toggle
    _key(lua, "down")
    assert _shown(ns)
    lua.execute(f"AGPS_T = AGPS_T + {held}")
    assert _shown(ns)  # (shown all the while it's held)
    _key(lua, "up")
    assert not _shown(ns) and not ns.GPS.centerToggled  # (hidden on release, the toggle left off)


def test_held_long_while_toggled_on_it_hides_on_release_and_stays_off(toggle):
    lua, ns = toggle
    _key(lua, "down")
    _key(lua, "up", 0.2)
    assert _shown(ns)
    _key(lua, "down", 3)
    _key(lua, "up", 2.5)
    assert not _shown(ns) and not ns.GPS.centerToggled
    _key(lua, "down", 1)
    _key(lua, "up", 0.2)
    assert _shown(ns)  # (a tap after it turns it on again)


def test_keep_shown_wins(toggle):
    lua, ns = toggle
    st, G = ns.settings.gps, ns.GPS
    st.centerMapKeep = True
    G.ApplySettings()
    G.SyncCenterMap()
    assert _shown(ns)
    _key(lua, "down")
    _key(lua, "up", 0.2)
    assert _shown(ns) and not G.centerToggled  # (shown as kept: a tap turns nothing on behind it)
    _key(lua, "down", 1)
    _key(lua, "up", 0.2)
    assert _shown(ns)  # (a second tap never hides a kept map)
    st.centerMapKeep = False
    G.ApplySettings()
    G.SyncCenterMap()
    assert not _shown(ns)  # (nothing left toggled on to come back)
    # (toggled on, then kept: still shown; un-kept later, off with it)
    _key(lua, "down", 1)
    _key(lua, "up", 0.2)
    assert _shown(ns) and G.centerToggled
    st.centerMapKeep = True
    G.SyncCenterMap()
    assert _shown(ns) and not G.centerToggled
    st.centerMapKeep = False
    G.SyncCenterMap()
    assert not _shown(ns)


def test_the_toggle_turned_off_hides_a_toggled_on_map(toggle):
    lua, ns = toggle
    st, G = ns.settings.gps, ns.GPS
    _key(lua, "down")
    _key(lua, "up", 0.2)
    assert _shown(ns)
    st.centerMapToggle = False
    G.ApplySettings()
    G.SyncCenterMap()
    assert not _shown(ns) and not G.centerToggled
    st.centerMapToggle = True  # (ticked again: not back by itself)
    G.SyncCenterMap()
    assert not _shown(ns)


def test_combat_starting_hides_the_toggled_map_and_clears_the_toggle(toggle):
    lua, ns = toggle
    G = ns.GPS
    assert G.centerEvents._events and G.centerEvents._events.PLAYER_REGEN_DISABLED  # (registered)
    _key(lua, "down")
    _key(lua, "up", 0.2)
    assert _shown(ns)
    ns.inCombat = True
    _event(ns, "PLAYER_REGEN_DISABLED")
    assert not _shown(ns) and not G.centerToggled
    ns.inCombat = False
    _event(ns, "PLAYER_REGEN_DISABLED")  # (nothing toggled: nothing happens)
    assert not _shown(ns)


def test_with_hide_when_combat_starts_off_a_toggled_map_stays_in_combat(toggle):
    lua, ns = toggle
    ns.settings.gps.centerMapToggleCombat = False
    _key(lua, "down")
    _key(lua, "up", 0.2)
    ns.inCombat = True
    _event(ns, "PLAYER_REGEN_DISABLED")
    assert _shown(ns) and ns.GPS.centerToggled


def test_holding_the_key_in_combat_still_shows_it(toggle):
    lua, ns = toggle
    lua.execute("InCombatLockdown = function() return true end")
    ns.inCombat = True
    _event(ns, "PLAYER_REGEN_DISABLED")
    _key(lua, "down", 1)
    assert _shown(ns)
    _key(lua, "up", 2.5)
    assert not _shown(ns)


def test_a_press_when_combat_starts_counts_as_a_hold(toggle):
    lua, ns = toggle
    _key(lua, "down")
    assert _shown(ns)
    lua.execute("AGPS_T = AGPS_T + 0.2")
    ns.inCombat = True
    _event(ns, "PLAYER_REGEN_DISABLED")
    assert _shown(ns)  # (still held: shown)
    _key(lua, "up", 0.2)
    assert not _shown(ns) and not ns.GPS.centerToggled  # (let go: hidden, not left on into the fight)


def test_an_instance_hides_it_and_turns_the_toggle_off(toggle):
    lua, ns = toggle
    G = ns.GPS
    lua.execute("AGPS_WAS_INST = IsInInstance")
    try:
        _key(lua, "down")
        _key(lua, "up", 0.2)
        assert _shown(ns)
        lua.execute("IsInInstance = function() return true, 'party' end")
        _event(ns, "PLAYER_ENTERING_WORLD")
        assert not _shown(ns) and not G.centerToggled
        _key(lua, "down", 1)
        _key(lua, "up", 0.2)
        assert not _shown(ns) and not G.centerToggled  # (a tap in there turns nothing on for later)
        lua.execute("IsInInstance = function() return false, 'none' end")
        _event(ns, "ZONE_CHANGED_NEW_AREA")
        assert not _shown(ns)  # (out again: off till tapped)
        _key(lua, "down", 1)
        _key(lua, "up", 0.2)
        assert _shown(ns)
    finally:
        lua.execute("IsInInstance = AGPS_WAS_INST")


def test_the_options_are_on_the_map_page_tagged_new_and_the_combat_one_gray_while_off(game):
    lua, ns = game
    O, st = ns.Options, ns.settings.gps
    assert O.NEW_TAGS.centerMapToggle == "1.4.4" and O.NEW_TAGS.centerMapToggleCombat == "1.4.4"
    O.Show()
    by_key = {c.key: c for c in O.settingControls.values() if not c.mirror}
    tog, com = by_key["centerMapToggle"], by_key["centerMapToggleCombat"]
    assert tog.page == "Map" and com.page == "Map"
    try:
        st.centerMapToggle = False
        O.Refresh()
        assert com.control._enabled is False and not tog.control._checked and com.control._checked
        tog.control._checked = True
        tog.control._scripts.OnClick(tog.control)
        assert st.centerMapToggle is True and com.control._enabled is not False
        assert O.Search("toggle") is True and tog.control._shown is not False
    finally:
        O.Search("")
        st.centerMapToggle = False
        O.Refresh()
        if O.IsShown():
            O.Toggle()


# (1.4.4, Kooki3z: "Faint map art under the center map" on by default, was off. 1.4.3's defaults saved false for
# everyone, so an untouched one can't be told apart: every saved false moved to on once, in every profile, Core.lua's
# centerMapArt144; an off chosen after that is kept)
ART_143 = ('AzerothGPSDB = { setup = { shown = 1 }, whatsNewSeen = "1.4.3", settings = { gps = { size = 400, '
           'centerMapArt = false } }, profiles = { Alt = { gps = { centerMapArt = false } }, '
           'Picked = { gps = { centerMapArt = true } } }, chars = {} }')


def _fresh(saved=None):
    pytest.importorskip("lupa.lua51")
    from azerothgps.gameharness import start
    return start(saved=saved)


def test_faint_art_is_on_for_a_first_install():
    lua, ns = _fresh()
    assert ns.DEFAULTS.gps.centerMapArt is True and ns.settings.gps.centerMapArt is True
    assert ns.GPS.CenterArt() is True and ns.CenterMap.ArtOn() is True and ns.db.centerMapArt144 is True


def test_a_1_4_3_saved_off_moves_to_on_once_in_every_profile():
    lua, ns = _fresh(saved=ART_143)
    db = ns.db
    assert db.settings.gps.centerMapArt is True and ns.GPS.CenterArt() is True
    assert db.profiles.Alt.gps.centerMapArt is True and db.profiles.Picked.gps.centerMapArt is True
    assert db.centerMapArt144 is True and db.settings.gps.size == 400  # (nothing else touched)


def test_off_chosen_after_the_move_is_kept():
    saved = ART_143.replace('chars = {} }', 'chars = {}, centerMapArt144 = true }')
    lua, ns = _fresh(saved=saved)
    assert ns.settings.gps.centerMapArt is False and ns.GPS.CenterArt() is False
    assert ns.db.profiles.Alt.gps.centerMapArt is False


def test_the_key_s_labels_have_no_hold(game):
    lua, ns = game
    assert lua.globals().BINDING_NAME_AZEROTHGPS_CENTERMAP == "Show the center map"
    O = ns.Options
    O.Show()
    kb = O.keyBinds[O.CENTER_MAP_BINDING]
    assert "(hold)" not in str(kb.label._text) and str(kb.label._text).startswith("Center map key")
    if O.IsShown():
        O.Toggle()
