"""Quick Search's default key (1.4.16, Kooki3z: "default keybindings for search function to be ctrl+s (as long as the
player doesn't have a ctrl+s keybinding already). Add as a tip when opening map menu."): at login, out of combat, once
for the account (ns.db.searchKeyOffered), AZEROTHGPS_SEARCH gets CTRL-S only when Quick Search has no key and nothing is
on CTRL-S; saved with SaveBindings(GetCurrentBindingSet()). The flag is set whether or not the key was given, so a
player who takes it off never gets it back. A map menu tip names the key, or says where to set one. Core.lua's
ns.SearchKey, MapTips.lua's "searchKey"."""

import pytest

pytest.importorskip("lupa.lua51")

from test_map_tips import _close, _open, g, game  # noqa: F401,E402

# (the game's key bindings: action by key, the saved set, Escape's game menu always bound once they're read in)
BINDINGS = """
  AGPS_KEYS, AGPS_SAVED, AGPS_LOCK = { ESCAPE = "TOGGLEGAMEMENU" }, nil, false
  GetBindingAction = function(key) return AGPS_KEYS[key] or "" end
  GetBindingKey = function(action)
    for k, a in pairs(AGPS_KEYS) do if a == action then return k end end
    return nil
  end
  SetBinding = function(key, action)
    if AGPS_LOCK then error("blocked: SetBinding in combat") end
    for k, a in pairs(AGPS_KEYS) do if a == action then AGPS_KEYS[k] = nil end end
    AGPS_KEYS[key] = action
    return true
  end
  SaveBindings = function(set) AGPS_SAVED = set end
  GetCurrentBindingSet = function() return 2 end
  GetBindingText = function(key) return (key:gsub("CTRL", "Ctrl")) end
  InCombatLockdown = function() return AGPS_LOCK end
"""


def _reset(lua, ns, keys="{ ESCAPE = 'TOGGLEGAMEMENU' }", lock=False):
    lua.execute(BINDINGS)
    lua.execute("AGPS_KEYS = %s AGPS_LOCK = %s" % (keys, "true" if lock else "false"))
    ns.db.searchKeyOffered = None
    ns.SearchKey.pending = None


def _key(lua, k):
    v = lua.eval("AGPS_KEYS")[k]
    return None if v is None else str(v)


def test_a_free_ctrl_s_is_given_to_quick_search_and_saved(g):
    lua, ns = g
    _reset(lua, ns)
    assert ns.SearchKey.Offer() == "bound"
    assert _key(lua, "CTRL-S") == "AZEROTHGPS_SEARCH"
    assert lua.eval("AGPS_SAVED") == 2  # (the set in use: SaveBindings(GetCurrentBindingSet()))
    assert ns.db.searchKeyOffered is True


def test_not_when_quick_search_already_has_a_key(g):
    lua, ns = g
    _reset(lua, ns, "{ ESCAPE = 'TOGGLEGAMEMENU', ['ALT-F'] = 'AZEROTHGPS_SEARCH' }")
    assert ns.SearchKey.Offer() == "kept"
    assert _key(lua, "ALT-F") == "AZEROTHGPS_SEARCH" and _key(lua, "CTRL-S") is None
    assert lua.eval("AGPS_SAVED") is None
    assert ns.db.searchKeyOffered is True  # (offered: never again)


def test_not_when_something_is_on_ctrl_s(g):
    lua, ns = g
    # (the game's own default: CTRL-S is Toggle Sound, wtf/defaultbindings.wtf)
    _reset(lua, ns, "{ ESCAPE = 'TOGGLEGAMEMENU', ['CTRL-S'] = 'TOGGLESOUND' }")
    assert ns.SearchKey.Offer() == "kept"
    assert _key(lua, "CTRL-S") == "TOGGLESOUND"
    assert lua.eval("AGPS_SAVED") is None
    assert ns.db.searchKeyOffered is True


def test_offered_once_a_key_taken_off_never_comes_back(g):
    lua, ns = g
    _reset(lua, ns)
    assert ns.SearchKey.Offer() == "bound"
    lua.execute("AGPS_KEYS['CTRL-S'] = nil AGPS_SAVED = nil")  # (the player took it off)
    assert ns.SearchKey.Offer() == "done"
    assert _key(lua, "CTRL-S") is None and lua.eval("AGPS_SAVED") is None
    # (and one never given, the rule said no: not given later either)
    _reset(lua, ns, "{ ESCAPE = 'TOGGLEGAMEMENU', ['CTRL-S'] = 'TOGGLESOUND' }")
    assert ns.SearchKey.Offer() == "kept"
    lua.execute("AGPS_KEYS['CTRL-S'] = nil")
    assert ns.SearchKey.Offer() == "done" and _key(lua, "CTRL-S") is None


def test_in_combat_it_waits_for_the_fight_to_end(g):
    lua, ns = g
    _reset(lua, ns, lock=True)
    assert ns.SearchKey.Offer() == "wait"
    assert _key(lua, "CTRL-S") is None and ns.db.searchKeyOffered is None
    lua.execute("AGPS_LOCK = false")
    lua.eval("AGPS_FIRE")("PLAYER_REGEN_ENABLED")
    assert _key(lua, "CTRL-S") == "AZEROTHGPS_SEARCH" and ns.db.searchKeyOffered is True
    assert not ns.SearchKey.pending


def test_not_before_the_games_bindings_are_read_in(g):
    lua, ns = g
    _reset(lua, ns, "{}")  # (nothing bound at all, not even Escape: not loaded yet)
    assert ns.SearchKey.Offer() is None
    assert ns.db.searchKeyOffered is None and lua.eval("AGPS_SAVED") is None


def test_login_offers_it():
    from azerothgps.gameharness import start
    lua, ns = start(pre=BINDINGS)
    assert _key(lua, "CTRL-S") == "AZEROTHGPS_SEARCH"
    assert ns.db.searchKeyOffered is True


def _search_tip(ns):
    for i, t in ns.MapTips.TIPS.items():
        if str(t.id) == "searchKey":
            return int(i)
    raise KeyError("searchKey")


def test_the_map_menu_tip_names_the_key_or_where_to_set_one(g):
    lua, ns = g
    MT = ns.MapTips
    i = _search_tip(ns)
    try:
        _reset(lua, ns, "{ ESCAPE = 'TOGGLEGAMEMENU', ['CTRL-S'] = 'AZEROTHGPS_SEARCH' }")
        ns.db.mapTipLast = i - 1
        tip = _open(ns)
        assert tip._shown and tip.index == i
        assert str(tip.text._text) == "Tip: Press Ctrl-S to search."
        p = MT.OpenMore(ns.GPS, i)
        assert "Ctrl-S" in str(p.body._text)
        assert p.open._shown  # (Open Settings: Options' Quick search key)
        p.Hide(p)
        _close(ns)
        # (no key: where to set one)
        lua.execute("AGPS_KEYS['CTRL-S'] = nil")
        ns.db.mapTipLast = i - 1
        tip = _open(ns)
        assert str(tip.text._text) == "Tip: Set a Quick Search key in Key Bindings > AddOns."
    finally:
        _close(ns)
        p = MT.Popup()
        if p is not None:
            p.Hide(p)
