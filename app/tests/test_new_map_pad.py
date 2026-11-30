"""API 27 (1.4.4): NewMap's controller mode, m:SetPad(on, { onClose }) (Kooki3z 2026-11-29: "When playing ... from
street view, the controller controls should be active on that map now until that window is closed. Support LB + B or
something to end the game and close the window."): the GPS map's own pad controls (Pad.lua's pan, zoom and Set a
Stop's button, as the player has them bound) drive the companion's map instead of the GPS map, A a guess at the
crosshair, LB + B its onClose; the GPS map's pad back exactly after (SetPad(false), Release, the map hidden), combat
releasing it before the lockdown and taking it back after, a choice menu with the focus winning."""

import pytest

from test_atlas import _seamless

STORMWIND = (0, -8840.6, 489.7)

PAD = """
  AGPS_DOWNKEYS = {}
  C_GamePad = {
    IsEnabled = function() return true end,
    GetActiveDeviceID = function() return 1 end,
    GetDeviceMappedState = function()
      local b = {}
      for i = 1, #AGPS_DOWNKEYS do b[i] = true end
      return { labelStyle = "Letters", sticks = {}, buttons = b }
    end,
    ButtonIndexToBinding = function(i) return AGPS_DOWNKEYS[i + 1] end,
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
  -- a key's binding clicked, down or up (as the game's override binding clicks our button)
  AGPS_KEY = function(key, down)
    local b = AGPS_BINDS[key]
    if not b then return false end
    local btn = _G[b.button]
    btn._scripts.OnClick(btn, "LeftButton", down)
    return true
  end
  AGPS_CURSOR = { 300, 300 }
  GetCursorPosition = function() return AGPS_CURSOR[1], AGPS_CURSOR[2] end
  AGPS_CLICKS, AGPS_CLOSES, AGPS_SUBMITS = {}, 0, 0
  AGPS_ONSUBMIT = function() AGPS_SUBMITS = AGPS_SUBMITS + 1 end
  AGPS_ONCLICK = function(x, y, cont) AGPS_CLICKS[#AGPS_CLICKS + 1] = { x, y, cont } end
  AGPS_ONCLOSE = function() AGPS_CLOSES = AGPS_CLOSES + 1 end
"""


@pytest.fixture(scope="module")
def game():
    lua, ns = _seamless()
    lua.execute(PAD)
    ns.db.padOffered = True  # (the one offer of a toggle button: test_controller's)
    ns.settings.gps.padControl = True
    ns.Pad.used = True
    lua.execute("AzerothGPSFrame:Show() AGPS_T = AGPS_T + 1")
    ns.GPS.Update()
    ns.Pad.Apply()
    assert ns.Pad.bound is True  # (the GPS map's own pad, before)
    return lua, ns


@pytest.fixture
def m(game):
    lua, ns = game
    lua.execute("AGPS_CLICKS, AGPS_CLOSES, AGPS_SUBMITS, AGPS_LOCK, AGPS_DOWNKEYS = {}, 0, 0, false, {}")
    parent = lua.eval("CreateFrame('Frame', nil, UIParent)")
    made, why = ns.API.NewMap(parent, lua.eval("{ onClick = AGPS_ONCLICK }"))
    assert made is not None, why
    made.LookAt(made, *STORMWIND, 500)
    yield made
    made.Release(made)
    assert ns.Pad.bound is True  # (the GPS map's pad back after every test)


def _ours(lua):
    return {str(k): str(v.button) for k, v in lua.eval("AGPS_BINDS").items()}


def _gps_pad(lua, ns):
    """The GPS map's own pad bound, as before: its bindings, ours none."""
    binds = _ours(lua)
    return (ns.Pad.bound is True and binds.get("PAD1") == "AzerothGPSPad_PAD1"
            and binds.get("PADDUP") == "AzerothGPSPad_PADDUP"
            and not any(v.startswith("AzerothGPSNewMapPad_") for v in binds.values()))


def _gps_view(ns):
    return tuple(ns.GPS.ViewState())


def _pad_on(lua, ns, m):
    assert m.SetPad(m, True, lua.eval("{ onClose = AGPS_ONCLOSE }")) is True
    assert m.PadActive(m) is True and ns.NewMap.padBound is True
    assert ns.Pad.bound is False  # (the GPS map ignores the pad meanwhile)


def _clicks(lua):
    t = lua.eval("AGPS_CLICKS")
    return [(t[i][1], t[i][2], t[i][3]) for i in range(1, len(t) + 1)]


def test_set_pad_takes_the_gps_maps_own_controls(game, m):
    lua, ns = game
    before = _ours(lua)
    _pad_on(lua, ns, m)
    binds = _ours(lua)
    P = ns.Pad
    # (the GPS map's controls as bound in Options > Controller, on our buttons now; LB + B's pair: B and LB)
    for action in ("panUp", "panDown", "panLeft", "panRight", "zoomIn", "zoomOut", "select"):
        key = P.Key(action)
        assert binds[key] == "AzerothGPSNewMapPad_" + key, action
    assert binds["PAD2"] == "AzerothGPSNewMapPad_PAD2" and binds["PADLSHOULDER"] == "AzerothGPSNewMapPad_PADLSHOULDER"
    assert ns.NewMap.PAD_CLOSE == "PADLSHOULDER+PAD2"
    # (LB + B is free among the pad's own defaults: no control of the GPS map's on it)
    assert all(a[2] != "PADLSHOULDER+PAD2" for a in P.ACTIONS.values())
    assert m.reticle._shown  # (the crosshair, the controller in use)
    assert m.SetPad(m, True, lua.eval("{ onClose = 5 }")) is False  # (a bad onClose)
    assert m.SetPad(m, False) is True
    assert m.PadActive(m) is False and _ours(lua) == before and _gps_pad(lua, ns) and not m.reticle._shown


def test_pad_pan_and_zoom_move_only_this_maps_view(game, m):
    lua, ns = game
    P, NM = ns.Pad, ns.NewMap
    gps = _gps_view(ns)
    _pad_on(lua, ns, m)
    key = lua.eval("AGPS_KEY")
    x0, y0, _, z0 = m.View(m)
    key("PADDUP", True)
    NM.PadTick(0.5)  # (held half a second: Pad.PAN_UI UI units a second, 0.4 UI units a yard at 500 yd)
    key("PADDUP", False)
    NM.PadTick(0.5)  # (let go: no more)
    x1, y1, _, z1 = m.View(m)
    assert x1 - x0 == pytest.approx(P.PAN_UI * 0.5 / 0.4) and y1 == pytest.approx(y0) and z1 == pytest.approx(z0)
    key("PADDRIGHT", True)
    NM.PadTick(0.25)
    key("PADDRIGHT", False)
    x2, y2, _, _ = m.View(m)
    assert y2 - y1 == pytest.approx(-P.PAN_UI * 0.25 / 0.4) and x2 == pytest.approx(x1)  # (right: east, -y)
    key("PADRTRIGGER", True)  # (zoom in, about the middle)
    NM.PadTick(1.0)
    key("PADRTRIGGER", False)
    x3, y3, _, z3 = m.View(m)
    assert z3 == pytest.approx(z0 / P.ZOOM_TIMES) and (x3, y3) == pytest.approx((x2, y2))
    key("PADLTRIGGER", True)
    NM.PadTick(1.0)
    key("PADLTRIGGER", False)
    assert m.View(m)[3] == pytest.approx(z0)
    # the GPS map's view never moved
    ns.GPS.Update()
    assert _gps_view(ns) == gps
    assert _clicks(lua) == []


def test_a_at_the_crosshair_is_a_guess(game, m):
    lua, ns = game
    _pad_on(lua, ns, m)
    lua.execute("AGPS_CURSOR = { 120, 470 }")  # (the mouse elsewhere: the crosshair's, the middle, counts)
    assert lua.eval("AGPS_KEY")("PAD1", True) is True
    lua.eval("AGPS_KEY")("PAD1", False)
    (x, y, cont), = _clicks(lua)
    assert cont == 0 and (x, y) == pytest.approx(STORMWIND[1:], abs=0.01)
    assert len(ns.Nav.stops) == 0  # (never a stop)


def test_lb_and_b_call_on_close_b_alone_does_not(game, m):
    lua, ns = game
    _pad_on(lua, ns, m)
    key = lua.eval("AGPS_KEY")
    key("PAD2", True)  # (B alone)
    key("PAD2", False)
    assert lua.eval("AGPS_CLOSES") == 0
    lua.execute("AGPS_DOWNKEYS = { 'PADLSHOULDER' }")  # (LB held)
    key("PADLSHOULDER", True)
    key("PAD2", True)
    key("PAD2", False)
    key("PADLSHOULDER", False)
    lua.execute("AGPS_DOWNKEYS = {}")
    assert lua.eval("AGPS_CLOSES") == 1 and _clicks(lua) == []
    # (an onClose that raises: never an error)
    m.SetPad(m, True, lua.eval("{ onClose = function() error('boom') end }"))
    lua.execute("AGPS_DOWNKEYS = { 'PADLSHOULDER' }")
    assert key("PAD2", True) is True
    lua.execute("AGPS_DOWNKEYS = {}")


def test_hidden_or_released_the_gps_map_gets_its_pad_back(game, m):
    lua, ns = game
    _pad_on(lua, ns, m)
    f = m.frame
    f.Hide(f)
    f._scripts.OnHide(f)  # (the companion's window closed)
    assert m.PadActive(m) is False and _gps_pad(lua, ns)
    f.Show(f)
    f._scripts.OnShow(f)  # (open again: on until SetPad(false) or Release)
    assert m.PadActive(m) is True and ns.Pad.bound is False
    m.Release(m)
    assert ns.NewMap.padBound is False and _gps_pad(lua, ns)


def test_combat_releases_it_before_the_lockdown_and_takes_it_back_after(game, m):
    lua, ns = game
    _pad_on(lua, ns, m)
    ns.Pad.Clear()  # (PLAYER_REGEN_DISABLED: before the lockdown)
    assert ns.NewMap.padBound is False and not any(v.startswith("AzerothGPSNewMapPad_") for v in _ours(lua).values())
    lua.execute("AGPS_LOCK = true")
    m.SetPad(m, True, lua.eval("{ onClose = AGPS_ONCLOSE }"))  # (in combat: no binding call at all)
    ns.Pad.Apply()
    assert ns.NewMap.padBound is False
    lua.execute("AGPS_LOCK = false")
    ns.Pad.Apply()  # (PLAYER_REGEN_ENABLED)
    assert m.PadActive(m) is True and ns.Pad.bound is False
    assert _ours(lua)["PAD1"] == "AzerothGPSNewMapPad_PAD1"


def _hint_lines(m):
    h = m.hints
    if not (h and h._shown):
        return None
    return [str(t) for t in h.shownLines.values()]


def test_the_games_controls_show_on_the_map_with_the_pad_and_drop_with_the_mouse(game, m):
    lua, ns = game
    P, L = ns.Pad, ns.L
    _pad_on(lua, ns, m)
    lines = _hint_lines(m)
    assert lines == [P.ActionIcon("select") + ": " + L["Guess"],
                     P.ActionIcon("zoomOut") + "/" + P.ActionIcon("zoomIn") + ": " + L["Zoom"],
                     P.PanLabel(True) + ": " + L["Pan"],
                     P.IconLabel("PADLSHOULDER+PAD2") + ": " + L["Close"]]
    A = ns.NewMap.Art()
    assert m.hints._level > m.canvas._level and m.hints._level > m.reticle._level  # (over the art, m.canvas, the crosshair)
    assert m.hints._pt[1] == "BOTTOMLEFT"
    # the mouse used on the map: dropped, the crosshair too; the pad again: back
    f = m.frame
    f._scripts.OnMouseDown(f, "LeftButton")
    f._scripts.OnMouseUp(f, "LeftButton")
    assert _hint_lines(m) is None and not m.reticle._shown and P.used is False
    lua.eval("AGPS_KEY")("PADDUP", True)
    lua.eval("AGPS_KEY")("PADDUP", False)
    assert _hint_lines(m) == lines and m.reticle._shown and P.used is True
    # SetPad(false): gone
    m.SetPad(m, False)
    assert _hint_lines(m) is None and not m.reticle._shown
    # the box off in Options > Controller: one line at the bottom, as the GPS map's legend
    ns.settings.gps.padLegend = False
    try:
        _pad_on(lua, ns, m)
        assert _hint_lines(m) == ["   ".join(lines)] and m.hints._pt[1] == "BOTTOM"
    finally:
        ns.settings.gps.padLegend = None
        m.SetPad(m, False)


def test_the_players_own_select_is_the_guess_and_its_icon_shows(game, m):
    lua, ns = game
    P = ns.Pad
    st = ns.settings.gps
    was = st.padBinds
    st.padBinds = lua.eval("{ select = 'PAD3' }")  # (Set a Stop on X, Options > Controller)
    try:
        _pad_on(lua, ns, m)
        binds = _ours(lua)
        assert binds["PAD3"] == "AzerothGPSNewMapPad_PAD3" and "PAD1" not in binds
        assert _hint_lines(m)[0] == P.ActionIcon("select") + ": " + ns.L["Guess"]
        assert P.ActionIcon("select") == P.IconLabel("PAD3")
        lua.eval("AGPS_KEY")("PAD3", True)
        lua.eval("AGPS_KEY")("PAD3", False)
        assert len(_clicks(lua)) == 1  # (X: the guess now)
    finally:
        m.SetPad(m, False)
        st.padBinds = was
        ns.Pad.Apply()


def test_submit_guess_on_x_calls_on_submit_and_without_it_x_does_nothing(game, m):
    lua, ns = game
    P, L = ns.Pad, ns.L
    key = lua.eval("AGPS_KEY")
    _pad_on(lua, ns, m)  # (no onSubmit)
    assert "PAD3" not in _ours(lua) and key("PAD3", True) is False and lua.eval("AGPS_SUBMITS") == 0
    assert not any(L["Submit Guess"] in t for t in _hint_lines(m))
    assert m.SetPad(m, True, lua.eval("{ onClose = AGPS_ONCLOSE, onSubmit = AGPS_ONSUBMIT }")) is True
    assert P.Key("remove") == "PAD3" and _ours(lua)["PAD3"] == "AzerothGPSNewMapPad_PAD3"  # (X: Remove a Stop's)
    assert ns.Pad.bound is False and m.PadActive(m) is True
    key("PAD3", True)
    key("PAD3", False)
    assert lua.eval("AGPS_SUBMITS") == 1 and _clicks(lua) == [] and lua.eval("AGPS_CLOSES") == 0
    assert _hint_lines(m)[1] == P.IconLabel("PAD3") + ": " + L["Submit Guess"]
    assert m.SetPad(m, True, lua.eval("{ onSubmit = 5 }")) is False
    # (Remove a Stop's button the guess's here, the player's: Submit Guess on Map Menu's, Y)
    st = ns.settings.gps
    was = st.padBinds
    st.padBinds = lua.eval("{ select = 'PAD3' }")
    try:
        m.SetPad(m, True, lua.eval("{ onSubmit = AGPS_ONSUBMIT }"))
        assert _ours(lua)["PAD3"] == "AzerothGPSNewMapPad_PAD3" and _ours(lua)["PAD4"] == "AzerothGPSNewMapPad_PAD4"
        key("PAD4", True)
        key("PAD4", False)
        assert lua.eval("AGPS_SUBMITS") == 2
    finally:
        m.SetPad(m, False)
        st.padBinds = was
        ns.Pad.Apply()


def test_pad_hint_puts_the_players_button_on_the_companions_own_button(game, m):
    lua, ns = game
    P = ns.Pad
    submit = lua.eval("CreateFrame('Button', nil, UIParent)")
    submit.GetWidth = lua.eval("function() return 120 end")  # (a wide button: its right edge, as the GPS map's)
    submit.GetHeight = lua.eval("function() return 24 end")
    close = lua.eval("CreateFrame('Button', nil, UIParent)")  # (a square one: over its middle, fading)
    close.GetWidth = lua.eval("function() return 24 end")
    close.GetHeight = lua.eval("function() return 24 end")
    assert m.PadHint(m, submit, "submit") is True and m.PadHint(m, close, "close") is True
    assert m.PadHint(m, submit, "jump") is False and m.PadHint(m, None, "submit") is False
    shown = lua.eval("""function(f)
      for _, h in ipairs(AGPS_NS.Pad.hints) do
        if h._shown and rawequal(h.target, f) then return h end
      end
    end""")
    P.HintTick(0.1)
    assert shown(submit) is None  # (the pad not on this map: none)
    assert m.SetPad(m, True, lua.eval("{ onClose = AGPS_ONCLOSE, onSubmit = AGPS_ONSUBMIT }")) is True
    P.HintTick(0.2)
    h = shown(submit)
    assert h is not None and str(h.text._text) == P.IconLabel("PAD3", P.HINT_UNITS)  # (X: Submit Guess's button)
    assert h._pt[1] == "LEFT" and h._pt[3] == "RIGHT" and h.alpha == 1  # (a wide button's right edge, steady)
    c = shown(close)
    assert c is not None and str(c.text._text) == P.IconLabel("PADLSHOULDER+PAD2", P.HINT_UNITS)
    assert c._pt[1] == "CENTER" and c.alpha == pytest.approx(P.HintAlpha(P.hintT))  # (fading, as the GPS map's)
    # the mouse used: gone; the pad again: back
    P.SawInput(False)
    P.HintTick(0.2)
    assert shown(submit) is None and shown(close) is None
    lua.eval("AGPS_KEY")("PADDUP", True)
    lua.eval("AGPS_KEY")("PADDUP", False)
    P.HintTick(0.2)
    assert shown(submit) is not None
    # taken off; SetPad(false): none
    m.PadHint(m, submit, None)
    P.HintTick(0.2)
    assert shown(submit) is None and shown(close) is not None
    m.SetPad(m, False)
    P.HintTick(0.2)
    assert shown(close) is None


def test_a_choice_menu_with_the_focus_wins(game, m):
    lua, ns = game
    _pad_on(lua, ns, m)
    parent = lua.eval("CreateFrame('Frame', nil, UIParent)")
    opts = lua.eval("{ onPick = function() end, items = { { id = 'a', label = 'One' }, { id = 'b', label = 'Two' } } }")
    menu, why = ns.API.Choices(parent, opts)
    assert menu is not None, why
    menu.Show(menu)
    assert menu.Focus(menu) is True
    binds = _ours(lua)
    assert ns.Choices.padBound is True and ns.NewMap.padBound is False and ns.Pad.bound is False
    assert binds["PAD1"] == "AzerothGPSChoicesPad_PAD1" and not any(v.startswith("AzerothGPSNewMapPad_")
                                                                      for v in binds.values())
    menu.Hide(menu)  # (the menu gone: the companion's map has the pad again)
    assert ns.Choices.padBound is False and m.PadActive(m) is True and ns.Pad.bound is False
    menu.Release(menu)
    assert m.PadActive(m) is True
