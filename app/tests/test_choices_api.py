"""API 27 (1.4.4): AzerothGPS.Choices(parent, opts), a choice menu a companion addon puts in its own window, one step
of its options at a time (Kooki3z: "buttons to keep the theme like the rest of the menu and so its selectable using a
controller"): the map window's panel buttons, each as wide as its label, in Title Case and plain text; a click picks,
hovering shows the tip; the map menu's round icon buttons (Kooki3z: "the buttons need to be the same as quick buttons,
this is a map menu standard all items are icon menus"), laid out as Map Layers' flyout; with the focus and a controller,
the D-pad moves the map menu's ring, A picks, B goes back (or hides it), the map's own pad bindings off meanwhile and back after; Release lets it go. Never an error."""

from pathlib import Path

import pytest

DOCS = Path(__file__).resolve().parents[2] / "docs" / "api.md"

PAD = """
  C_GamePad = {
    IsEnabled = function() return true end,
    GetActiveDeviceID = function() return 1 end,
    GetDeviceMappedState = function() return { labelStyle = "Letters", sticks = {}, buttons = {} } end,
  }
  AGPS_LOCK = false
  InCombatLockdown = function() return AGPS_LOCK end
  AGPS_BINDS = {}
  SetOverrideBindingClick = function(owner, prio, key, button)
    if AGPS_LOCK then error("blocked: SetOverrideBindingClick in combat") end
    AGPS_BINDS[key] = { owner = owner, button = button }
  end
  ClearOverrideBindings = function(owner)
    if AGPS_LOCK then error("blocked: ClearOverrideBindings in combat") end
    for k, v in pairs(AGPS_BINDS) do if v.owner == owner then AGPS_BINDS[k] = nil end end
  end
  AGPS_PRESS = function(key)
    local b = AGPS_BINDS[key]
    if not b then return false end
    local btn = _G[b.button]
    btn._scripts.OnClick(btn, "LeftButton", true)
    -- (the map's own buttons hear the key's up too; ours only its down, as RegisterForClicks("AnyDown") in game)
    if b.button:find("^AzerothGPSPad_") then btn._scripts.OnClick(btn, "LeftButton", false) end
    return true
  end
  AGPS_PICKS = {}
  AGPS_BACKS = 0
  AGPS_ONPICK = function(id) AGPS_PICKS[#AGPS_PICKS + 1] = id end
  AGPS_ONBACK = function() AGPS_BACKS = AGPS_BACKS + 1 end
"""

# The companion game's steps (Kooki3z's): Solo or Link, Solo or Against Bots, the bots' level, the rounds.
STEPS = [
    ("How to play", [("solo", "Solo"), ("link", "Link")]),
    ("Opponents", [("solo", "Solo"), ("bots", "against bots")]),
    ("Bots", [("normal", "Normal"), ("heroic", "Heroic"), ("mythic", "Mythic")]),
    ("Rounds", [(1, "1 round"), (3, "3 rounds"), (5, "5 rounds")]),
]


@pytest.fixture(scope="module")
def game():
    pytest.importorskip("lupa.lua51")
    from azerothgps.gameharness import start
    lua, ns = start()
    lua.execute(PAD)
    return lua, ns


@pytest.fixture
def parent(game):
    lua, ns = game
    lua.execute("AGPS_PICKS = {} AGPS_BACKS = 0 AGPS_LOCK = false")
    return lua.eval("CreateFrame('Frame', nil, UIParent)")


def _items(lua, pairs, disabled=()):
    rows = []
    for i, (id_, label) in enumerate(pairs):
        idv = f"{id_!r}" if isinstance(id_, str) else str(id_)
        dis = "true" if i in disabled else "false"
        rows.append(f"{{ id = {idv}, label = {label!r}, tip = 'Tip ' .. {i}, disabled = {dis} }}")
    return lua.eval("{ " + ", ".join(rows) + " }")


def _menu(lua, ns, parent, pairs=STEPS[0][1], back=True, layout="row", title=None, disabled=()):
    opts = lua.eval("{}")
    opts.onPick = lua.eval("AGPS_ONPICK")
    if back:
        opts.onBack = lua.eval("AGPS_ONBACK")
    opts.layout = layout
    opts.items = _items(lua, pairs, disabled)
    if title:
        opts.title = title
    m, why = ns.API.Choices(parent, opts)
    assert m is not None, why
    return m


def _picks(lua):
    t = lua.eval("AGPS_PICKS")
    return [t[i] for i in range(1, len(t) + 1)]


def _labels(m):
    return [str(b.item.label) for b in m.buttons.values()]


def _ours(lua):
    return {str(k): str(v.button) for k, v in lua.eval("AGPS_BINDS").items()}


def _focus_label(m):
    return str(m.buttons[m.focus].item.label) if m.focus else None


def test_choices_is_api_27_and_refuses_bad_calls_without_an_error(game, parent):
    lua, ns = game
    assert ns.API.version >= 27 and lua.eval("AzerothGPS.Choices ~= nil")
    for bad_parent in (None, 5, "x", lua.eval("{}")):
        m, why = ns.API.Choices(bad_parent, lua.eval("{ onPick = AGPS_ONPICK }"))
        assert m is None and why == "bad_parent"
    for bad in ("nope", lua.eval("{}"), lua.eval("{ onPick = 3 }"), lua.eval("{ onPick = AGPS_ONPICK, onBack = 1 }")):
        m, why = ns.API.Choices(parent, bad)
        assert m is None and why == "bad_options"
    # (garbage items: left off, never an error)
    m, why = ns.API.Choices(parent, lua.eval("{ onPick = AGPS_ONPICK, items = { 5, {}, { id = 'a' }, "
                                             "{ label = 'No id' }, { id = {}, label = 'Table id' }, "
                                             "{ id = 'ok', label = 'Okay' } } }"))
    assert m is not None and why is None and _labels(m) == ["Okay"]
    m.Release(m)


def test_labels_are_title_case_plain_text_and_the_items_are_copied(game, parent):
    lua, ns = game
    items = lua.eval("""{
      { id = "a", label = "|cffff0000against|r bots" },
      { id = "b", label = "|TInterface\\\\Icons\\\\Foo:16|t heroic\\nmode" },
      { id = "c", label = "best of the rounds" },
      { id = "d", label = "|Hitem:1|hlinked text|h" },
    }""")
    m, _ = ns.API.Choices(parent, lua.eval("{ onPick = AGPS_ONPICK }"))
    assert m.SetItems(m, items, "|cff00ff00Pick|r one") == 4
    assert _labels(m) == ["Against Bots", "Heroic Mode", "Best of the Rounds", "Linked Text"]
    assert str(m.title) == "Pick one"
    # (the items copied: changing the caller's table changes nothing shown or picked)
    items[1].label = "Changed"
    items[1].id = "zzz"
    first = lua.eval("function(m) return m.items[1].label, m.items[1].id end")(m)
    assert tuple(first) == ("Against Bots", "a")
    m.Release(m)


SPYGLASS = "Interface\\Icons\\INV_Misc_Spyglass_02"
QUESTION = "Interface\\Icons\\INV_Misc_QuestionMark"


def test_each_item_is_a_quick_button_with_its_icon_and_count_and_no_text(game, parent):
    lua, ns = game
    G = ns.GPS
    lua.globals().AGPS_SPY = SPYGLASS
    items = lua.eval("""{
      { id = "spy", label = "Scout", tip = "Look around", icon = AGPS_SPY, count = "3" },
      { id = "none", label = "No icon here" },
      { id = "long", label = "Long count", icon = 134400, count = "|cffff000012345678|r" },
    }""")
    m, _ = ns.API.Choices(parent, lua.eval("{ onPick = AGPS_ONPICK }"))
    m.SetItems(m, items, "Step")
    b1, b2, b3 = m.buttons[1], m.buttons[2], m.buttons[3]
    same = lua.eval("rawequal")
    for b in (b1, b2, b3):
        a = b.agpsArt
        # (G.NewRoundButton's quick button: the round frame's art, 26 units, the icon 16 of them, masked round)
        assert a is not None and a.units == 26 and abs(a.share - 16 / 26) < 1e-9 and a.mask is not None
        assert any(same(t, b) for t in G.roundButtons.values())
        assert b.Left is None and str(b._text) == ""  # (no panel button, no text on it)
    assert str(b1.iconTex.agpsSrc) == SPYGLASS
    assert b1.countText._shown and str(b1.countText._text) == "3"
    # (no icon: the question mark, never refused; its label on its tooltip)
    assert str(b2.iconTex.agpsSrc) == QUESTION and not b2.countText._shown
    assert b3.iconTex.agpsSrc == 134400 and str(b3.countText._text) == "1234"  # (a short count: plain, 4 letters)
    tt = lua.eval("GameTooltip")
    b1._scripts.OnEnter(b1)
    assert same(tt._owner, b1) and str(tt._text) == "Scout"
    b2._scripts.OnEnter(b2)
    assert same(tt._owner, b2) and str(tt._text) == "No Icon Here"
    m.Release(m)


def test_laid_out_as_the_map_layers_flyout(game, parent):
    lua, ns = game
    G = ns.GPS
    bar, menu = G.QUICK_STEP_BAR, G.QUICK_STEP_MENU
    assert (bar, menu) == (30, 28)
    same = lua.eval("rawequal")
    m = _menu(lua, ns, parent, STEPS[2][1])
    for i, b in enumerate(m.buttons.values()):  # (a row going right, a bar step apart, as a column group's flyout)
        pt = b._pts["LEFT"]
        assert str(pt[1]) == "LEFT" and same(pt[2], m.frame) and str(pt[3]) == "LEFT" and pt[4] == i * bar and pt[5] == 0
    assert (m.frame._w, m.frame._h) == (26 + 2 * bar, 26)
    m.Release(m)
    m = _menu(lua, ns, parent, STEPS[2][1], layout="column")
    for i, b in enumerate(m.buttons.values()):  # (a column going up, a menu step apart, as a row group's flyout)
        pt = b._pts["BOTTOM"]
        assert str(pt[1]) == "BOTTOM" and str(pt[3]) == "BOTTOM" and pt[4] == 0 and pt[5] == i * menu
    assert (m.frame._w, m.frame._h) == (26, 26 + 2 * menu)
    m.Release(m)
    # (anchored on a button: out from it as a flyout from its button, 4 apart)
    btn = lua.eval("CreateFrame('Button', nil, UIParent)")
    for layout, want in (("column", ["BOTTOM", "TOP", 0, 4]), ("row", ["RIGHT", "LEFT", -4, 0])):
        opts = lua.eval("{ onPick = AGPS_ONPICK }")
        opts.anchor, opts.layout, opts.items = btn, layout, _items(lua, STEPS[0][1])
        m, _ = ns.API.Choices(parent, opts)
        pt = m.frame._pt
        assert same(pt[2], btn) and [str(pt[1]), str(pt[3]), pt[4], pt[5]] == want
        m.Release(m)


def test_at_most_twelve_items(game, parent):
    lua, ns = game
    m = _menu(lua, ns, parent, [(i, f"Item {i}") for i in range(1, 20)])
    assert lua.eval("function(m) return #m.items end")(m) == 12 and len(m.buttons) == 12
    m.Release(m)


def test_a_click_picks_and_hover_shows_the_tip(game, parent):
    lua, ns = game
    m = _menu(lua, ns, parent, STEPS[2][1], disabled=(1,))
    m.Show(m)
    b1, b2 = m.buttons[1], m.buttons[2]
    b1._scripts.OnClick(b1, "LeftButton")
    assert _picks(lua) == ["normal"]
    # (a disabled one: no pick, still its tip)
    assert b2._enabled is False
    b2._scripts.OnClick(b2, "LeftButton")
    assert _picks(lua) == ["normal"]
    tt = lua.eval("GameTooltip")
    b2._scripts.OnEnter(b2)
    assert lua.eval("function(b) return GameTooltip._owner == b end")(b2) and str(tt._text) == "Heroic"
    # (an error in the caller's onPick: caught)
    m.onPick = lua.eval("function() error('boom') end")
    b1._scripts.OnClick(b1, "LeftButton")
    m.Release(m)


def test_the_controller_moves_picks_and_goes_back_and_the_map_gets_the_pad_back(game, parent):
    lua, ns = game
    P = ns.Pad
    _map_open(lua, ns)
    assert P.bound is True and _ours(lua).get("PAD1") == "AzerothGPSPad_PAD1"  # (the map's own, before)
    m = _menu(lua, ns, parent, STEPS[2][1], disabled=(1,))
    m.Show(m)
    assert ns.Choices.padBound is False  # (shown, no focus yet: the pad stays the map's)
    assert m.Focus(m) is True and m.HasFocus(m) is True
    binds = _ours(lua)
    assert binds["PAD1"] == "AzerothGPSChoicesPad_PAD1" and binds["PADDRIGHT"] == "AzerothGPSChoicesPad_PADDRIGHT"
    assert binds["PAD2"] == "AzerothGPSChoicesPad_PAD2" and P.bound is False  # (the map's own off meanwhile)
    same = lua.eval("rawequal")
    tt = lua.eval("GameTooltip")
    assert _focus_label(m) == "Normal" and m.ring._shown and same(m.ring._parent, m.buttons[1])
    assert "MapMenu" in str(m.ring.tex._tex) or "Frame" in str(m.ring.tex._tex)  # (the map menu's ring art)
    assert same(tt._owner, m.buttons[1]) and str(tt._text) == "Normal"  # (the focus shows its tooltip)
    press = lua.eval("AGPS_PRESS")
    press("PADDRIGHT")
    assert _focus_label(m) == "Mythic"  # (Heroic disabled: skipped)
    assert same(tt._owner, m.buttons[3]) and str(tt._text) == "Mythic" and same(m.ring._parent, m.buttons[3])
    press("PADDRIGHT")
    assert _focus_label(m) == "Normal"  # (round at the end)
    press("PADDLEFT")
    assert _focus_label(m) == "Mythic"
    press("PAD1")
    assert _picks(lua) == ["mythic"]
    press("PAD2")
    assert lua.eval("AGPS_BACKS") == 1 and m.IsShown(m) is True
    # (the companion's window closed: the menu's hidden with it, the map's pad back)
    m.Hide(m)
    assert ns.Choices.padBound is False and P.bound is True and _ours(lua)["PAD1"] == "AzerothGPSPad_PAD1"
    m.Show(m)  # (the focus kept: taken again)
    assert ns.Choices.padBound is True and P.bound is False
    m.Release(m)
    assert ns.Choices.padBound is False and P.bound is True
    assert not any(v.startswith("AzerothGPSChoicesPad_") for v in _ours(lua).values())
    lua.execute("AzerothGPSFrame:Hide()")
    P.Apply()


def test_b_with_no_onback_hides_it_and_a_column_moves_up_and_down(game, parent):
    lua, ns = game
    m = _menu(lua, ns, parent, STEPS[3][1], back=False, layout="column")
    m.Show(m)
    m.Focus(m)
    press = lua.eval("AGPS_PRESS")
    press("PADDUP")
    press("PADDUP")
    assert _focus_label(m) == "5 Rounds"  # (up the column: the next, as in a flyout)
    press("PADDDOWN")
    press("PAD1")
    assert _picks(lua) == [3]
    press("PAD2")
    assert m.IsShown(m) is False and ns.Choices.padBound is False and "PAD1" not in _ours(lua)
    m.Release(m)


def test_a_column_on_the_game_button_stacks_up_from_it_centered_and_the_pad_goes_up_and_down(game, parent):
    # (Kooki3z: the options vertical, the game button being on the horizontal row: layout "column", anchored on it)
    lua, ns = game
    G = ns.GPS
    same = lua.eval("rawequal")
    btn = lua.eval("CreateFrame('Button', nil, AzerothGPS.MapButtonParent())")
    opts = lua.eval("{ onPick = AGPS_ONPICK }")
    opts.anchor, opts.layout, opts.items = btn, "column", _items(lua, STEPS[3][1])
    m, why = ns.API.Choices(parent, opts)
    assert m is not None, why
    f = m.frame
    # the menu's bottom middle 4 over the button's top middle: centered on it, never over it (Map Layers' gap)
    pt = f._pt
    assert [str(pt[1]), str(pt[3]), pt[4], pt[5]] == ["BOTTOM", "TOP", 0, 4] and same(pt[2], btn)
    assert [str(k) for k in f._pts.keys()] == ["BOTTOM"]  # (one point: nothing pulls it over the button's right edge)
    assert f._w == 26  # (as wide as one button: each one's middle is the menu's)
    for i, b in enumerate(m.buttons.values()):
        p = b._pts["BOTTOM"]
        assert [str(p[1]), str(p[3]), p[4], p[5]] == ["BOTTOM", "BOTTOM", 0, i * G.QUICK_STEP_MENU]
        assert same(p[2], f) and [str(k) for k in b._pts.keys()] == ["BOTTOM"]
    assert f._h == 26 + 2 * G.QUICK_STEP_MENU
    # the pad: up the column the next (from the bottom), down the one before; left and right nothing
    m.Show(m)
    m.Focus(m)
    press = lua.eval("AGPS_PRESS")
    assert _focus_label(m) == "1 Round"  # (the bottom one, nearest the button)
    press("PADDUP")
    assert _focus_label(m) == "3 Rounds"
    press("PADDUP")
    assert _focus_label(m) == "5 Rounds"
    press("PADDUP")
    assert _focus_label(m) == "1 Round"  # (round at the top)
    press("PADDDOWN")
    assert _focus_label(m) == "5 Rounds"
    press("PADDLEFT")
    press("PADDRIGHT")
    assert _focus_label(m) == "5 Rounds"
    press("PAD1")
    assert _picks(lua) == [5]
    m.Release(m)


def _anchored_column(lua, ns, parent):
    btn = lua.eval("CreateFrame('Button', nil, AzerothGPS.MapButtonParent())")
    opts = lua.eval("{ onPick = AGPS_ONPICK }")
    opts.anchor, opts.layout, opts.items = btn, "column", _items(lua, STEPS[3][1])
    m, why = ns.API.Choices(parent, opts)
    assert m is not None, why
    return m, btn


def _hints(lua, ns, dt):
    """The pad's hints after `dt` seconds of its own tick: [(target, text, alpha)] of those shown."""
    lua.execute("AGPS_NS.Pad.hintTargets = nil")  # (looked at again now)
    ns.Pad.HintTick(dt)
    return [(h.target, str(h.text._text), h.alpha) for h in ns.Pad.hints.values() if h._shown]


def test_the_pad_focus_is_the_map_menus_own_ring_and_fading_hints(game, parent):
    # (Kooki3z: "Button should follow the controller standard, the select button should fade like the others do")
    lua, ns = game
    P = ns.Pad
    same = lua.eval("rawequal")
    _map_open(lua, ns)
    m, btn = _anchored_column(lua, ns, parent)
    m.Show(m)
    m.Focus(m)
    assert ns.Choices.padBound is True and P.used is True
    # the ring: Pad.NewRing's, put by Pad.PlaceRing as Pad.SetFocus puts the map menu's
    b1 = m.buttons[1]
    assert m.ring._shown and same(m.ring._parent, b1)
    ref = P.NewRing(parent)
    P.PlaceRing(ref, b1)  # (the map menu's ring on the same button: the same art and size)
    assert str(m.ring.tex._tex) == str(ref.tex._tex) and m.ring.tex._vc == ref.tex._vc
    assert (m.ring._w, m.ring._h) == (ref._w, ref._h)
    ref.Hide(ref)
    # the hints: A's icon over the item in focus, Back's over the game button, pulsing (Pad.HintAlpha)
    P.hintT = 0
    shown = _hints(lua, ns, 0.5)  # (the pulse's top)
    assert len(shown) == 2
    (t1, x1, a1), (t2, x2, a2) = shown
    assert same(t1, b1) and x1 == str(P.HintText("select")) and same(t2, btn) and x2 == str(P.HintText("back"))
    assert a1 == 1 and a2 == 1
    shown = _hints(lua, ns, 1.5)  # (2 s in: faded out till the next pulse)
    assert [a for _, _, a in shown] == [0, 0]
    # (moved: the ring and A's icon follow)
    lua.eval("AGPS_PRESS")("PADDUP")
    shown = _hints(lua, ns, 0.1)
    assert same(m.ring._parent, m.buttons[2]) and same(shown[0][0], m.buttons[2])
    m.Release(m)
    lua.execute("AzerothGPSFrame:Hide()")
    P.Apply()


def test_the_mouse_drops_the_ring_and_the_next_pad_press_takes_it_back(game, parent):
    lua, ns = game
    P = ns.Pad
    same = lua.eval("rawequal")
    tt = lua.eval("GameTooltip")
    _map_open(lua, ns)
    m, _ = _anchored_column(lua, ns, parent)
    m.Show(m)
    m.Focus(m)
    assert m.ring._shown and same(tt._owner, m.buttons[1])
    # hovering another item: no ring, no hints, its own tooltip (the mouse's)
    b3 = m.buttons[3]
    b3._scripts.OnEnter(b3)
    assert P.used is False and not m.ring._shown and _hints(lua, ns, 0.5) == []
    assert same(tt._owner, b3) and str(tt._text) == "5 Rounds"
    assert ns.Choices.padBound is True  # (the pad still the menu's: its next press works)
    # the next pad press: the ring back, moved from where it was
    lua.eval("AGPS_PRESS")("PADDUP")
    assert P.used is True and m.ring._shown and same(m.ring._parent, m.buttons[2]) and same(tt._owner, m.buttons[2])
    # a click: the ring goes too (and it picks)
    b1 = m.buttons[1]
    b1._scripts.OnClick(b1, "LeftButton")
    assert _picks(lua) == [1] and P.used is False and not m.ring._shown
    # (no ring unless the pad is in use: focused anew with the mouse last, none till a press)
    m.Focus(m)
    assert not m.ring._shown
    lua.eval("AGPS_PRESS")("PADDDOWN")
    assert m.ring._shown
    m.Release(m)
    lua.execute("AzerothGPSFrame:Hide()")
    P.Apply()


def test_the_parent_hidden_hides_the_menu_and_drops_its_pad_focus(game, parent):
    lua, ns = game
    P = ns.Pad
    _map_open(lua, ns)
    m, btn = _anchored_column(lua, ns, parent)
    m.Show(m)
    m.Focus(m)
    assert ns.Choices.padBound is True and P.bound is False
    f = m.frame
    # (the game: the parent hidden sends the menu's OnHide while its own flag says shown)
    parent.Hide(parent)
    f._scripts.OnHide(f)
    assert f._shown is False and m.IsShown(m) is False and m.HasFocus(m) is False
    assert ns.Choices.focused is None and ns.Choices.padBound is False and not m.ring._shown
    assert P.bound is True and "AzerothGPSChoicesPad_PAD1" not in _ours(lua).values()  # (the map's pad back)
    # (shown again: no pad till Focus is called again)
    parent.Show(parent)
    m.Show(m)
    assert ns.Choices.padBound is False
    m.Release(m)
    lua.execute("AzerothGPSFrame:Hide()")
    P.Apply()


def test_set_items_steps_through_the_games_options(game, parent):
    lua, ns = game
    m = _menu(lua, ns, parent, STEPS[0][1], title=STEPS[0][0])
    m.Show(m)
    m.Focus(m)
    step = {"i": 0}

    # (the companion's onPick: the next step's items)
    def on_pick(_id):
        step["i"] += 1
        if step["i"] < len(STEPS):
            title, pairs = STEPS[step["i"]]
            m.SetItems(m, _items(lua, pairs), title)

    lua.globals().AGPS_STEP = on_pick
    m.onPick = lua.eval("function(id) AGPS_ONPICK(id) AGPS_STEP(id) end")
    press = lua.eval("AGPS_PRESS")
    press("PAD1")  # Solo (first step)
    assert str(m.title) == "Opponents" and _labels(m) == ["Solo", "Against Bots"]
    assert _focus_label(m) == "Solo"  # (the focus on the new step's first)
    press("PADDRIGHT")
    press("PAD1")  # Against Bots
    assert _labels(m) == ["Normal", "Heroic", "Mythic"]
    b = m.buttons[2]
    b._scripts.OnClick(b, "LeftButton")  # Heroic, by the mouse
    assert _labels(m) == ["1 Round", "3 Rounds", "5 Rounds"]
    press("PADDLEFT")
    press("PAD1")  # 5 rounds
    assert _picks(lua) == ["solo", "bots", "heroic", 5]
    m.Release(m)


def test_combat_and_options_take_the_pad_and_callbacks_never_raise(game, parent):
    lua, ns = game
    m = _menu(lua, ns, parent)
    m.Show(m)
    m.Focus(m)
    assert ns.Choices.padBound is True
    ns.Pad.Clear()  # (PLAYER_REGEN_DISABLED: before the lockdown)
    assert ns.Choices.padBound is False and "PAD1" not in _ours(lua) and not m.ring._shown
    lua.execute("AGPS_LOCK = true")
    m.Hide(m)
    m.Show(m)  # (in combat: no binding call at all)
    assert ns.Choices.padBound is False
    lua.execute("AGPS_LOCK = false")
    ns.Pad.Apply()  # (PLAYER_REGEN_ENABLED)
    assert ns.Choices.padBound is True
    # (Options open: its pad)
    opt_open = ns.Pad.Opt.Open
    ns.Pad.Opt.Open = lua.eval("function() return true end")
    ns.Choices.PadApply()
    assert ns.Choices.padBound is False
    ns.Pad.Opt.Open = opt_open
    ns.Choices.PadApply()
    m.onBack = lua.eval("function() error('boom') end")
    assert lua.eval("AGPS_PRESS")("PAD2") is True and m.IsShown(m) is True
    m.Release(m)


def test_release_frees_it_and_its_calls_do_nothing_after(game, parent):
    lua, ns = game
    C = ns.Choices
    m = _menu(lua, ns, parent)
    f = m.frame
    kids = lua.eval("function(p, f) for _, k in ipairs(p._kids or {}) do if k == f then return true end end "
                    "return false end")
    assert kids(parent, f) is True
    m.Show(m)
    m.Focus(m)
    free_before = len(C.freeButtons)
    assert m.Release(m) is True
    assert kids(parent, f) is False and f._shown is False
    assert len(C.freeButtons) == free_before + 2 and C.focused is None and C.padBound is False
    assert lua.eval("function(f) return AGPS_NS.Choices.menus[f] == nil end")(f)
    for call in ("Show", "Hide", "Focus", "Release"):
        assert getattr(m, call)(m) is False
    assert m.SetItems(m, _items(lua, STEPS[1][1])) is False
    # (the next menu takes its frame and buttons again)
    m2 = _menu(lua, ns, parent, STEPS[1][1])
    assert lua.eval("function(a, b) return a == b end")(m2.frame, f) and len(C.freeButtons) == free_before
    m2.Release(m2)


def test_the_docs_list_the_calls():
    text = DOCS.read_text(encoding="utf-8")
    assert "## A choice menu: Choices (version 27)" in text
    for call in ("AzerothGPS.Choices(parent, opts)", "menu:SetItems(items, title)", "menu:Show()", "menu:Hide()",
                 "menu:Release()", "menu:Focus()", "onPick", "onBack",
                 "AzerothGPS.PadButton(button, label, tip)", "AzerothGPS.PadButton(button, nil)"):
        assert call in text, call


# ---------------------------------------------------------------- a companion's own button on the map: API.PadButton


def _map_open(lua, ns):
    ns.db.padOffered = True  # (the one offer: test_controller's)
    ns.settings.gps.padControl = True
    ns.Pad.used = True
    lua.execute("AzerothGPSFrame:Show() AGPS_T = AGPS_T + 1")
    ns.GPS.Update()
    ns.Pad.Apply()
    assert ns.Pad.bound is True


def _open_menu(lua, ns):
    """Y: the map menu (pressed again only if it isn't open already)."""
    if not ns.Pad.MenuOpen():
        lua.eval("AGPS_PRESS")("PAD4")
    ns.GPS.LayoutQuick()
    # (the frames' own OnUpdates, as the client runs them: the menu's drawer slides out, its buttons shown)
    lua.execute("""for _ = 1, 30 do
      AGPS_T = AGPS_T + 0.05
      for _, w in ipairs(AGPS_WIDGETS) do
        local f = w._scripts and w._scripts.OnUpdate
        if f and w._shown then pcall(f, w, 0.05) end
      end
    end""")
    assert ns.Pad.MenuOpen() is True, (ns.GPS.mapMenu._shown, ns.Pad.bound)


def _reach(lua, ns, b):
    """The D-pad up the menu's column and then right along its row until the ring is on `b`; True when it got there."""
    same = lua.eval("function(a, b) return a == b end")
    press = lua.eval("AGPS_PRESS")
    for key in ("PADDUP", "PADDRIGHT"):
        for _ in range(40):
            if same(ns.Pad.focus, b):
                return True
            press(key)
    return same(ns.Pad.focus, b)


@pytest.fixture
def figure_button(game):
    lua, ns = game
    lua.execute("AGPS_GAME_CLICKS = 0")
    b = lua.eval("""(function()
      local b = CreateFrame("Button", nil, AzerothGPS.MapButtonParent())
      b:SetSize(28, 28)
      b:SetScript("OnClick", function() AGPS_GAME_CLICKS = AGPS_GAME_CLICKS + 1 end)
      return b
    end)()""")
    yield b
    ns.API.PadButton(b, None)
    lua.execute("AzerothGPSFrame:Hide()")
    ns.Pad.Apply()


def test_a_companions_map_button_is_reached_by_the_pad_and_a_clicks_it(game, figure_button):
    lua, ns = game
    b = figure_button
    _map_open(lua, ns)
    ok, why = ns.API.PadButton(b, "|cffffd100Pick|r game", "Play a round")
    assert ok is True and why is None
    press = lua.eval("AGPS_PRESS")
    _open_menu(lua, ns)
    assert ns.Pad.MenuOpen() is True
    same = lua.eval("function(a, b) return a == b end")
    assert any(same(x, b) for x in ns.Pad.MenuButtons().values())
    assert _reach(lua, ns, b) is True and ns.Pad.ring._shown
    tt = lua.eval("GameTooltip")
    assert same(tt._owner, b) and str(tt._text) == "Pick game"  # (its label, plain text, as the controller's tip)
    press("PAD1")
    assert lua.eval("AGPS_GAME_CLICKS") == 1
    # (hidden: skipped)
    b.Hide(b)
    assert not any(same(x, b) for x in ns.Pad.MenuButtons().values())
    b.Show(b)
    # (let go: gone)
    ok, _ = ns.API.PadButton(b, None)
    assert ok is True
    assert not any(same(x, b) for x in ns.Pad.MenuButtons().values())


def test_pad_button_refuses_bad_and_secure_buttons(game):
    lua, ns = game
    ok, why = ns.API.PadButton(lua.eval("{}"), "x")
    assert ok is False and why == "bad_button"
    sec = lua.eval("(function() local b = CreateFrame('Button', nil, UIParent) "
                   "b.IsProtected = function() return true end return b end)()")
    ok, why = ns.API.PadButton(sec, "Secure")
    assert ok is False and why == "secure"


def test_a_menu_opened_from_the_button_takes_the_pad_and_b_gives_the_ring_back_to_it(game, figure_button, parent):
    lua, ns = game
    b = figure_button
    _map_open(lua, ns)
    ns.API.PadButton(b, "Game")
    holder = {}

    def open_menu():
        opts = lua.eval("{}")
        opts.onPick = lua.eval("AGPS_ONPICK")
        opts.anchor = b
        opts.items = _items(lua, STEPS[0][1])
        m, why = ns.API.Choices(parent, opts)
        assert m is not None, why
        m.Show(m)
        assert m.Focus(m) is True
        holder["m"] = m

    lua.globals().AGPS_OPEN_MENU = open_menu
    b.SetScript(b, "OnClick", lua.eval("function() AGPS_OPEN_MENU() end"))
    press = lua.eval("AGPS_PRESS")
    _open_menu(lua, ns)
    assert _reach(lua, ns, b) is True
    press("PAD1")  # (A: the companion opens its menu, anchored on its button, and gives it the focus)
    m = holder["m"]
    same = lua.eval("function(a, b) return a == b end")
    assert same(m.anchorButton, b) and ns.Choices.padBound is True and ns.Pad.bound is False
    assert _ours(lua)["PAD1"] == "AzerothGPSChoicesPad_PAD1"
    press("PADDRIGHT")
    press("PAD1")
    assert _picks(lua) == ["link"]
    press("PAD2")  # (B, no onBack: hidden, the pad the map's again, its ring on the button)
    assert m.IsShown(m) is False and ns.Choices.padBound is False and ns.Pad.bound is True
    assert ns.Pad.MenuOpen() is True and same(ns.Pad.focus, b)
    m.Release(m)


# ---------------------------------------------------------------- the player's own Select and Back; Y; the row's left


def _game_menu(lua, ns, parent, b, onback=True, close=None):
    """The companion's way: its game button's click opens a column on it, given the pad; onPick a step on, onBack one
    back (or closed from the first)."""
    holder = {"step": 0}
    wrap = lua.eval("function(f) return function(...) return f(...) end end")  # (a Lua function for the API's checks)

    def show():
        title, pairs = STEPS[holder["step"]]
        m = holder["m"]
        m.SetItems(m, _items(lua, pairs), title)
        m.Show(m)

    def pick(_id):
        holder["step"] = min(holder["step"] + 1, len(STEPS) - 1)
        show()

    def back():
        if holder["step"] == 0:
            holder["m"].Hide(holder["m"])
        else:
            holder["step"] -= 1
            show()

    def open_menu():
        if "m" not in holder:
            opts = lua.eval("{}")
            opts.onPick = wrap(pick)
            if onback:
                opts.onBack = wrap(back)
            if close:
                opts.onClose = wrap(close)
            opts.anchor, opts.layout, opts.items = b, "column", _items(lua, STEPS[0][1])
            m, why = ns.API.Choices(parent, opts)
            assert m is not None, why
            holder["m"] = m
        holder["step"] = 0
        show()
        holder["m"].Focus(holder["m"])

    lua.globals().AGPS_OPEN_MENU = open_menu
    b.SetScript(b, "OnClick", lua.eval("function() AGPS_OPEN_MENU() end"))
    return holder


def test_select_and_back_are_the_players_own_bindings(game, parent):
    lua, ns = game
    P = ns.Pad
    st = ns.settings.gps
    old = st.padBinds
    try:
        st.padBinds = lua.eval('{ select = "PAD3", back = "PADRSHOULDER" }')
        _map_open(lua, ns)
        m = _menu(lua, ns, parent, STEPS[2][1])
        m.Show(m)
        m.Focus(m)
        binds = _ours(lua)
        assert binds["PAD3"] == "AzerothGPSChoicesPad_PAD3"
        assert binds["PADRSHOULDER"] == "AzerothGPSChoicesPad_PADRSHOULDER"
        assert binds.get("PAD1") != "AzerothGPSChoicesPad_PAD1" and binds.get("PAD2") != "AzerothGPSChoicesPad_PAD2"
        press = lua.eval("AGPS_PRESS")
        press("PAD3")
        assert _picks(lua) == ["normal"]
        press("PADRSHOULDER")
        assert lua.eval("AGPS_BACKS") == 1
        # (the hint over the item: the same button's icon the menu answers to)
        same = lua.eval("rawequal")
        shown = _hints(lua, ns, 0.5)
        assert same(shown[0][0], m.buttons[1]) and shown[0][1] == str(P.IconLabel("PAD3", P.HINT_UNITS))
        # a pair: Select on LB + A, A alone does nothing then
        st.padBinds = lua.eval('{ select = "PADLSHOULDER+PAD1", back = "PADRSHOULDER" }')
        ns.Choices.PadApply()  # (the watchdog's: bound again to the new ones)
        assert _ours(lua)["PAD1"] == "AzerothGPSChoicesPad_PAD1" and "PAD3" not in _ours(lua)
        keys_down = P.KeysDown
        P.KeysDown = lua.eval("function() return {} end")
        press("PAD1")
        assert _picks(lua) == ["normal"]
        P.KeysDown = lua.eval("function() return { PADLSHOULDER = true } end")
        press("PAD1")
        assert _picks(lua) == ["normal", "normal"]
        P.KeysDown = keys_down
        m.Release(m)
        # the defaults: A and B as before
        st.padBinds = old
        m = _menu(lua, ns, parent, STEPS[2][1])
        m.Show(m)
        m.Focus(m)
        assert _ours(lua)["PAD1"] == "AzerothGPSChoicesPad_PAD1" and _ours(lua)["PAD2"] == "AzerothGPSChoicesPad_PAD2"
        m.Release(m)
    finally:
        st.padBinds = old
        lua.execute("AzerothGPSFrame:Hide()")
        P.Apply()


def test_from_a_pad_button_on_the_row_left_goes_back_along_it_and_up_reaches_the_column(game, figure_button):
    # (Kooki3z: "how come I can't D pad left on horizontal row after getting to the guessing game icon?" The button is
    # one of the map menu's row too (a companion's, taken in as a quick slot) and a PadButton: listed twice, left found
    # it again)
    lua, ns = game
    P = ns.Pad
    b = figure_button
    same = lua.eval("rawequal")
    _map_open(lua, ns)
    assert ns.API.MapMenuButton(b, "Game", "Play") is True
    ns.API.PadButton(b, "Game")
    # (on the row's line, right of the column: by where it is, the row's; the stand-in's frames are all at 300, 300)
    b.GetCenter = lua.eval("function() return 1000, 300 end")
    _open_menu(lua, ns)
    ns.GPS.LayoutQuick()
    col, row = P.MenuParts()
    assert any(same(x, b) for x in list(col.values()) + list(row.values())), (len(col), len(row), b._shown)
    rows = list(row.values())
    cols = list(col.values())
    assert sum(1 for x in rows + cols if same(x, b)) == 1  # (once, in the row)
    at = next(i for i, x in enumerate(rows) if same(x, b))
    assert at > 0, "the button should have a row button before it"
    press = lua.eval("AGPS_PRESS")
    P.SetFocus(rows[0])
    for _ in range(at):
        press("PADDRIGHT")
    assert same(P.focus, b)
    press("PADDLEFT")
    assert same(P.focus, rows[at - 1])  # (back along the row, off the button)
    press("PADDRIGHT")
    assert same(P.focus, b)
    press("PADDUP")
    assert same(P.focus, cols[0])  # (up: the column, as from our own row buttons)
    press("PADDDOWN")
    assert same(P.focus, ns.GPS.mapButton)  # (the map menu button itself: the corner, X its Map View settings)
    press("PADDDOWN")
    assert same(P.focus, cols[-1])
    press("PADDRIGHT")
    assert same(P.focus, rows[0])
    P.CloseMenu()


def test_the_hints_fade_on_every_step_after_b_and_after_closing(game, figure_button, parent):
    # (Kooki3z: "the select buttons for closing the map menu or making a selection further no longer fade the button")
    lua, ns = game
    P = ns.Pad
    b = figure_button
    same = lua.eval("rawequal")
    _map_open(lua, ns)
    ns.API.PadButton(b, "Game")
    holder = _game_menu(lua, ns, parent, b)
    _open_menu(lua, ns)
    assert _reach(lua, ns, b)
    press = lua.eval("AGPS_PRESS")

    def fading(target):
        P.hintT = 0
        top = _hints(lua, ns, 0.5)
        low = _hints(lua, ns, 1.5)
        on = [a for t, _, a in top if same(t, target)]
        off = [a for t, _, a in low if same(t, target)]
        return on == [1] and off == [0]

    press("PAD1")  # (the game button: step 1)
    m = holder["m"]
    assert ns.Choices.padBound and fading(m.buttons[m.focus]) and fading(b)
    press("PAD1")  # (step 2: new items on the buttons)
    assert str(m.title) == STEPS[1][0] and fading(m.buttons[m.focus]) and fading(b)
    press("PADDUP")
    assert fading(m.buttons[2])
    press("PAD2")  # (B: back to step 1)
    assert str(m.title) == STEPS[0][0] and fading(m.buttons[m.focus]) and fading(b)
    press("PAD2")  # (B on the first: closed, back on the game button in the map menu)
    assert not m.IsShown(m) and P.bound and same(P.focus, b) and fading(b)
    m.Release(m)
    P.CloseMenu()


def test_y_closes_the_choice_menu_and_the_map_menu_together(game, figure_button, parent):
    # (Kooki3z: "Y from any sub menu should close it just like sub menus in map layers")
    lua, ns = game
    P = ns.Pad
    b = figure_button
    closes = []
    _map_open(lua, ns)
    ns.API.PadButton(b, "Game")
    holder = _game_menu(lua, ns, parent, b, close=lambda: closes.append(1))
    _open_menu(lua, ns)
    assert _reach(lua, ns, b)
    press = lua.eval("AGPS_PRESS")
    press("PAD1")
    press("PAD1")  # (on step 2)
    m = holder["m"]
    assert ns.Choices.padBound is True and _ours(lua)["PAD4"] == "AzerothGPSChoicesPad_PAD4"
    press("PAD4")  # Y
    assert m.IsShown(m) is False and m.HasFocus(m) is False and closes == [1]
    assert ns.Choices.padBound is False and P.bound is True and P.MenuOpen() is False
    assert _ours(lua)["PAD4"] == "AzerothGPSPad_PAD4"  # (the pad the map's: Y opens its menu again)
    press("PAD4")
    assert P.MenuOpen() is True
    m.Release(m)
    P.CloseMenu()
