"""Quick Search's key, the player's choice (1.4.16, Kooki3z 2026-12-18: "make it a whatsnew question off by default if the
user would rather have ctrl+s do a quick search", then "allow setting another binding on that page as well"):
QuickSearchKey.lua's row, in What's New and in Options > Keys and buttons, and Core.lua's ns.SearchKey under it.

- The Ctrl+S box, off by default: on gives CTRL-S to Quick Search whatever was on it (Toggle Sound remembered); off
  gives CTRL-S back to Toggle Sound when that's what it had, else leaves it free.
- Set Key waits for the next key (modifiers with it); Escape cancels; Clear or Set Key's right-click takes the key off.
  A key another action has asks "<key> is used by <action>. Replace It?" with Replace and Cancel. A key of their own
  turns the Ctrl+S box off (CTRL-S given back); the box on again replaces that key with Ctrl+S.
- Every change saved with SaveBindings(GetCurrentBindingSet()); in a fight it waits for PLAYER_REGEN_ENABLED."""

import pytest

pytest.importorskip("lupa.lua51")

from test_search_key_default import BINDINGS, _key  # noqa: E402

MORE = BINDINGS + """
  AGPS_MODS = {}
  IsControlKeyDown = function() return AGPS_MODS.ctrl == true end
  IsShiftKeyDown = function() return AGPS_MODS.shift == true end
  IsAltKeyDown = function() return AGPS_MODS.alt == true end
  GetBindingName = function(a)
    local names = { TOGGLESOUND = "Toggle Sound", TOGGLEWORLDMAP = "Toggle World Map" }
    return names[a] or a
  end
"""


@pytest.fixture(scope="module")
def game():
    from azerothgps.gameharness import start
    lua, ns = start(pre=MORE)
    return lua, ns


@pytest.fixture
def row(game):
    lua, ns = game
    lua.execute(MORE)
    lua.execute("AGPS_KEYS = { ESCAPE = 'TOGGLEGAMEMENU', ['CTRL-S'] = 'TOGGLESOUND', M = 'TOGGLEWORLDMAP' }")
    ns.db.searchKeyCtrlSWas = None
    ns.SearchKey.later = None
    r = ns.QuickSearchKey.Row(lua.globals().UIParent)
    yield lua, ns, r
    lua.execute("AGPS_LOCK = false AGPS_MODS = {}")


def _click(b, button="LeftButton"):
    b._scripts.OnClick(b, button)


def _tick(cb, on):
    cb._checked = on
    cb._scripts.OnClick(cb, "LeftButton")


def _press(lua, r, key, ctrl=False, shift=False, alt=False):
    """Set Key clicked, then `key` pressed with the modifiers held."""
    _click(r.set)
    assert r.waiting() and r.set._keyboard is True and str(r.set._text) == "Press a key..."
    lua.execute("AGPS_MODS = { ctrl = %s, shift = %s, alt = %s }" % tuple(
        "true" if v else "false" for v in (ctrl, shift, alt)))
    for mod in (["LCTRL"] if ctrl else []) + (["LSHIFT"] if shift else []):
        r.set._scripts.OnKeyDown(r.set, mod)  # (a modifier alone: still waiting)
        assert r.waiting()
    r.set._scripts.OnKeyDown(r.set, key)
    lua.execute("AGPS_MODS = {}")


def test_the_ctrl_s_box_is_off_by_default_and_takes_ctrl_s_from_toggle_sound(row):
    lua, ns, r = row
    assert not r.ctrlS.GetChecked(r.ctrlS)
    assert str(r.key._text) == "Not bound"
    _tick(r.ctrlS, True)
    assert _key(lua, "CTRL-S") == "AZEROTHGPS_SEARCH" and lua.eval("AGPS_SAVED") == 2
    assert ns.db.searchKeyCtrlSWas == "TOGGLESOUND"
    assert r.ctrlS.GetChecked(r.ctrlS) and str(r.key._text) == "Ctrl-S"
    # (off: Toggle Sound back on CTRL-S, as it was)
    lua.execute("AGPS_SAVED = nil")
    _tick(r.ctrlS, False)
    assert _key(lua, "CTRL-S") == "TOGGLESOUND" and lua.eval("AGPS_SAVED") == 2
    assert ns.db.searchKeyCtrlSWas is None
    assert not r.ctrlS.GetChecked(r.ctrlS) and str(r.key._text) == "Not bound"


def test_off_leaves_ctrl_s_free_when_it_was_free_or_something_else(row):
    lua, ns, r = row
    lua.execute("AGPS_KEYS['CTRL-S'] = nil")
    _tick(r.ctrlS, True)
    assert _key(lua, "CTRL-S") == "AZEROTHGPS_SEARCH"
    _tick(r.ctrlS, False)
    assert _key(lua, "CTRL-S") is None
    # (another action was there: not put back, only Toggle Sound is)
    lua.execute("AGPS_KEYS['CTRL-S'] = 'TOGGLEMUSIC'")
    _tick(r.ctrlS, True)
    _tick(r.ctrlS, False)
    assert _key(lua, "CTRL-S") is None


def test_set_key_captures_the_next_key_with_its_modifiers(row):
    lua, ns, r = row
    _press(lua, r, "F", ctrl=True, shift=True)
    assert _key(lua, "CTRL-SHIFT-F") == "AZEROTHGPS_SEARCH"
    assert not r.waiting() and r.set._keyboard is False and str(r.set._text) == "Set Key"
    assert str(r.key._text) == "Ctrl-SHIFT-F" and lua.eval("AGPS_SAVED") == 2
    # (one key: another picked, the first let go)
    _press(lua, r, "G", alt=True)
    assert _key(lua, "ALT-G") == "AZEROTHGPS_SEARCH" and _key(lua, "CTRL-SHIFT-F") is None


def test_escape_cancels_the_capture(row):
    lua, ns, r = row
    _click(r.set)
    r.set._scripts.OnKeyDown(r.set, "ESCAPE")
    assert not r.waiting() and r.set._keyboard is False
    assert _key(lua, "ESCAPE") == "TOGGLEGAMEMENU" and lua.eval("AGPS_SAVED") is None
    assert str(r.key._text) == "Not bound"


def test_a_key_in_use_asks_first_and_cancel_keeps_it(row):
    lua, ns, r = row
    _press(lua, r, "M")
    assert str(r.msg._text) == "M is used by Toggle World Map. Replace It?"
    assert r.replace._shown and r.cancel._shown
    assert str(r.replace._text) == "Replace" and str(r.cancel._text) == "Cancel"
    assert _key(lua, "M") == "TOGGLEWORLDMAP" and lua.eval("AGPS_SAVED") is None  # (nothing yet)
    _click(r.cancel)
    assert not r.replace._shown and str(r.msg._text) == ""
    assert _key(lua, "M") == "TOGGLEWORLDMAP" and lua.eval("AGPS_SAVED") is None


def test_replace_overwrites_it(row):
    lua, ns, r = row
    _press(lua, r, "M")
    _click(r.replace)
    assert _key(lua, "M") == "AZEROTHGPS_SEARCH" and lua.eval("AGPS_SAVED") == 2
    assert not r.replace._shown and str(r.msg._text) == ""


def test_clear_and_right_click_take_the_key_off(row):
    lua, ns, r = row
    _press(lua, r, "F", ctrl=True)
    _click(r.clear)
    assert _key(lua, "CTRL-F") is None and str(r.key._text) == "Not bound"
    _press(lua, r, "F", ctrl=True)
    _click(r.set, "RightButton")
    assert _key(lua, "CTRL-F") is None and not r.waiting()
    # (Clear with the Ctrl+S box on: CTRL-S back to Toggle Sound, the box off)
    _tick(r.ctrlS, True)
    _click(r.clear)
    assert _key(lua, "CTRL-S") == "TOGGLESOUND" and not r.ctrlS.GetChecked(r.ctrlS)


def test_a_key_of_their_own_turns_the_ctrl_s_box_off_and_the_box_replaces_it(row):
    lua, ns, r = row
    _tick(r.ctrlS, True)
    _press(lua, r, "F", ctrl=True)
    assert _key(lua, "CTRL-F") == "AZEROTHGPS_SEARCH"
    assert _key(lua, "CTRL-S") == "TOGGLESOUND" and not r.ctrlS.GetChecked(r.ctrlS)
    _tick(r.ctrlS, True)
    assert _key(lua, "CTRL-S") == "AZEROTHGPS_SEARCH" and _key(lua, "CTRL-F") is None
    # (Ctrl+S picked with Set Key: in use by Toggle Sound, asked first; Replace is the box on)
    _tick(r.ctrlS, False)
    _press(lua, r, "S", ctrl=True)
    assert str(r.msg._text) == "Ctrl-S is used by Toggle Sound. Replace It?"
    _click(r.replace)
    assert _key(lua, "CTRL-S") == "AZEROTHGPS_SEARCH" and r.ctrlS.GetChecked(r.ctrlS)
    assert ns.db.searchKeyCtrlSWas == "TOGGLESOUND"


def test_in_combat_every_change_waits_for_the_fight_to_end(row):
    lua, ns, r = row
    fire = lua.eval("AGPS_FIRE")
    lua.execute("AGPS_LOCK = true")
    _tick(r.ctrlS, True)
    assert str(r.msg._text) == "Changes after the fight."
    assert _key(lua, "CTRL-S") == "TOGGLESOUND" and lua.eval("AGPS_SAVED") is None
    lua.execute("AGPS_LOCK = false")
    fire("PLAYER_REGEN_ENABLED")
    assert _key(lua, "CTRL-S") == "AZEROTHGPS_SEARCH" and lua.eval("AGPS_SAVED") == 2
    assert r.ctrlS.GetChecked(r.ctrlS)  # (the row brought up to date)
    # (a key picked, Replace in a fight)
    lua.execute("AGPS_LOCK = true AGPS_SAVED = nil")
    _press(lua, r, "M")
    _click(r.replace)
    assert str(r.msg._text) == "Changes after the fight." and _key(lua, "M") == "TOGGLEWORLDMAP"
    lua.execute("AGPS_LOCK = false")
    fire("PLAYER_REGEN_ENABLED")
    assert _key(lua, "M") == "AZEROTHGPS_SEARCH" and _key(lua, "CTRL-S") == "TOGGLESOUND"
    # (Clear in a fight)
    lua.execute("AGPS_LOCK = true")
    _click(r.clear)
    assert _key(lua, "M") == "AZEROTHGPS_SEARCH"
    lua.execute("AGPS_LOCK = false")
    fire("PLAYER_REGEN_ENABLED")
    assert _key(lua, "M") is None and ns.SearchKey.later is None


def test_options_has_the_same_row_and_both_rows_match(row):
    lua, ns, r = row
    O = ns.Options
    if O.EnsureBuilt:
        O.EnsureBuilt()
    o = O.quickSearchRow
    assert o is not None and str(o.ctrlS.label._text) == str(r.ctrlS.label._text)
    _tick(r.ctrlS, True)
    assert o.ctrlS.GetChecked(o.ctrlS) and str(o.key._text) == "Ctrl-S"
    _tick(o.ctrlS, False)
    assert not r.ctrlS.GetChecked(r.ctrlS) and _key(lua, "CTRL-S") == "TOGGLESOUND"
