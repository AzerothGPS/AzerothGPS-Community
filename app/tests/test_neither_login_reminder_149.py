"""Neither's login line (1.4.9; Kooki3z 2026-12-06: "For players that picked neither, add a reminder (shows in chat
only even if quiet chat is on) when logging in only, they can opt in at anytime in general > help improve").
VolunteersReminder.lua's NR: one chat line at a real login, out of combat, for role "none" only, past Quiet chat; its
path a link to Options > General's Help improve AzerothGPS. Never changes the role."""

import pytest

pytest.importorskip("lupa.lua51")

LINE = ("AzerothGPS: want to help improve the maps/routing? You can opt in any time in "
        "Options > General > Help improve AzerothGPS.")


@pytest.fixture()
def game():
    from azerothgps.gameharness import start
    lua, ns = start()
    lua.execute("""
      AGPS_COMBAT = false
      InCombatLockdown = function() return AGPS_COMBAT end
      UnitAffectingCombat = function() return AGPS_COMBAT end
      AGPS_CHAT = {}
      DEFAULT_CHAT_FRAME = { AddMessage = function(self, s) AGPS_CHAT[#AGPS_CHAT + 1] = s end }
    """)
    ns.inCombat = False
    ns.settings.gps.volunteerRole = "none"
    yield lua, ns
    ns.settings.gps.volunteerRole = "none"


def _plain(s):
    import re
    return re.sub(r"\|H.*?\|h(.*?)\|h", r"\1", re.sub(r"\|c[0-9a-fA-F]{8}|\|r", "", str(s)))


def _chat(lua):
    return [str(m) for m in lua.eval("AGPS_CHAT").values()]


def _login(lua, ns, initial=True, reload=False):
    NR = ns.NeitherReminder
    NR.asked, NR.said, NR.waiting = None, None, None
    lua.execute("AGPS_CHAT = {}; AGPS_AFTER = {}; C_Timer = C_Timer or {}; "
                "C_Timer.After = function(s, fn) AGPS_AFTER[#AGPS_AFTER + 1] = fn end")
    NR.OnEnteringWorld(initial, reload)
    for fn in list(lua.eval("AGPS_AFTER").values()):
        fn()
    return _chat(lua)


def test_one_line_for_neither_at_login(game):
    lua, ns = game
    said = _login(lua, ns)
    assert len(said) == 1
    assert _plain(said[0]) == LINE
    assert "|Haddon:AzerothGPS:options:volunteer|h" in said[0]  # (the path, a link)
    assert ns.settings.gps.volunteerRole == "none"  # (never changed)


def test_also_for_a_player_who_never_picked(game):
    lua, ns = game
    ns.settings.gps.volunteerRole = None  # (unset in a profile: Core's DEFAULTS give "none")
    lua.execute("AGPS_NS.settings.gps.volunteerRole = AGPS_NS.DEFAULTS.gps.volunteerRole")
    assert len(_login(lua, ns)) == 1
    assert ns.settings.gps.volunteerRole == "none"


def test_never_on_a_reload_or_a_loading_screen(game):
    lua, ns = game
    assert _login(lua, ns, initial=False, reload=True) == []
    assert _login(lua, ns, initial=False, reload=False) == []
    # once a login: a second PLAYER_ENTERING_WORLD after the login's says nothing
    assert len(_login(lua, ns)) == 1
    ns.NeitherReminder.OnEnteringWorld(True, False)
    assert ns.NeitherReminder.Say() is False


@pytest.mark.parametrize("role", ["scanner", "collector"])
def test_never_for_a_volunteer(game, role):
    lua, ns = game
    ns.settings.gps.volunteerRole = role
    assert _login(lua, ns) == []
    assert ns.settings.gps.volunteerRole == role


def test_shown_with_quiet_chat_on(game):
    lua, ns = game
    ns.settings.gps.quietChat = True
    try:
        assert ns.ChatQuiet() is True
        said = _login(lua, ns)
        assert len(said) == 1 and _plain(said[0]) == LINE
    finally:
        ns.settings.gps.quietChat = False


def test_waits_out_combat(game):
    lua, ns = game
    lua.execute("AGPS_COMBAT = true")
    assert _login(lua, ns) == []
    assert ns.NeitherReminder.waiting
    lua.execute("AGPS_COMBAT = false")
    ns.NeitherReminder.OnCombatEnded()
    assert len(_chat(lua)) == 1
    ns.NeitherReminder.OnCombatEnded()  # (said once only)
    assert len(_chat(lua)) == 1
    assert ns.settings.gps.volunteerRole == "none"


def test_a_role_picked_before_the_line_is_due_stops_it(game):
    lua, ns = game
    NR = ns.NeitherReminder
    NR.asked, NR.said, NR.waiting = None, None, None
    lua.execute("AGPS_CHAT = {}; AGPS_AFTER = {}; C_Timer.After = function(s, fn) AGPS_AFTER[#AGPS_AFTER + 1] = fn end")
    NR.OnEnteringWorld(True, False)
    ns.settings.gps.volunteerRole = "scanner"  # (picked in the setup meanwhile)
    for fn in list(lua.eval("AGPS_AFTER").values()):
        fn()
    assert _chat(lua) == []


def test_the_link_opens_options_at_help_improve(game):
    lua, ns = game
    _login(lua, ns)
    lua.execute("AGPS_AT = nil; AGPS_NS.Options.ShowSettingsAt = function(id, title) AGPS_AT = { id, title } return true end")
    assert ns.NeitherReminder.OnLink("addon:AzerothGPS:options:volunteer") is True
    at = lua.eval("AGPS_AT")
    assert (str(at[1]), str(at[2])) == ("General", "Help improve AzerothGPS")
    assert ns.NeitherReminder.OnLink("addon:AzerothGPS:route:ab:Me") is False
    assert ns.settings.gps.volunteerRole == "none"


def test_the_section_title_is_generals_real_heading(game):
    lua, ns = game
    O = ns.Options
    assert O.ShowSettingsAt("General", "Help improve AzerothGPS") is True
    keys = [c for c in O.settingControls.values() if c.key == "volunteerRole"]
    assert keys and keys[0].page == "General"


def test_the_string_is_in_all_ten_locales():
    from pathlib import Path
    addon = Path(__file__).resolve().parents[2] / "addon" / "AzerothGPS"
    key = "want to help improve the maps/routing? You can opt in any time in %s."
    assert f'L["{key}"]' in (addon / "VolunteersReminder.lua").read_text(encoding="utf-8")
    for loc in ("deDE", "esES", "esMX", "frFR", "itIT", "koKR", "ptBR", "ruRU", "zhCN", "zhTW"):
        text = (addon / "Locales" / f"{loc}.lua").read_text(encoding="utf-8")
        line = next((ln for ln in text.splitlines() if ln.startswith(f'L["{key}"] = "')), None)
        assert line is not None and line.count("%s") == 2, loc
