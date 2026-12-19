"""Map menu tips (item 252, Kooki3z 2026-12-09, for 1.4.10): each time the map menu opens, a one-line tip about a feature
shows just over the bottom row of map menu buttons, right of the column, on a see-through black strip, for 10 seconds,
then fades; the mouse over it holds it. One tip each time, in turn (never the last one again), the place kept for the
account. Its yellow X turns tips off (the option "Show tips when the map menu opens", Options > Map, turns them back on).
A left-click opens a popup centered on the map with more about it, which closes with the map. With a controller, View
Controls (RB) opens it while the tip shows. In world-map mode too. MapTips.lua.

The addendum (Kooki3z): "buttons always goes on top of the tooltip preview until they click it for the more information":
the strip is under every map menu button (the column, the bottom row), drawn and clicked under them where they overlap;
only the popup goes over everything.
"""

import pytest

pytest.importorskip("lupa.lua51")

from test_map_extras import _REAL_LEVELS, _rect  # noqa: E402

# (the game's levels, a frame's mouse as the game's: a button takes it unless told not to, a frame only when told to)
PRE = _REAL_LEVELS + """
  AGPS_MOUSE_OF = function(w)
    if w._mouse ~= nil then return w._mouse end
    return w._kind == "Button" or w._kind == "CheckButton"
  end
  local made2 = NewWidget
  NewWidget = function(...)
    local w = made2(...)
    w.EnableMouse = function(s, on) s._mouse = on and true or false end
    w.IsMouseOver = function(s) return AGPS_OVER == s end
    return w
  end
"""


@pytest.fixture(scope="module")
def game():
    from azerothgps.gameharness import start
    lua, ns = start(pre=PRE)
    ns.Nav.FUN = False
    st = ns.settings.gps
    st.shown, st.minimized = True, None
    ns.GPS.ApplySettings()
    return lua, ns


@pytest.fixture
def g(game):
    lua, ns = game
    ns.db.menuFlyoutHinted = True  # (the first-time hint seen: the tips' turn)
    ns.db.mapTipLast = None
    ns.settings.gps.mapTips = None
    yield lua, ns
    lua.execute("AGPS_OVER = nil")
    m = ns.GPS.mapMenu
    m.Hide(m)
    m._scripts.OnHide(m)
    p = ns.MapTips.Popup()
    if p is not None:
        p.Hide(p)
    ns.settings.gps.mapTips = None


def _open(ns):
    """The map menu opened as its button's left-click does (the mock fires no OnShow of its own)."""
    G = ns.GPS
    m = G.mapMenu
    if m._shown:
        _close(ns)
    G.mapButton._scripts.OnClick(G.mapButton, "LeftButton")
    assert m._shown
    m._scripts.OnShow(m)
    return G.tips


def _close(ns):
    m = ns.GPS.mapMenu
    m.Hide(m)
    m._scripts.OnHide(m)


def _tick(tip, dt):
    tip._scripts.OnUpdate(tip, dt)


def test_a_tip_shows_when_the_menu_opens_and_hides_after_10_seconds(g):
    lua, ns = g
    MT = ns.MapTips
    tip = _open(ns)
    assert tip is not None and tip._shown
    assert str(tip.text._text) == str(MT.TIPS[1].text)
    # (beside the map menu button, over the bottom row)
    pt = tip._pts["BOTTOMLEFT"]
    assert lua.eval("rawequal")(pt[2], ns.GPS.mapButton) and pt[3] == "TOPRIGHT"
    assert MT.SHOW_SECONDS == 10
    _tick(tip, 5)
    _tick(tip, 4.9)
    assert tip._shown and tip._alpha == 1
    _tick(tip, 0.6)  # (fading)
    assert tip._shown and 0 < tip._alpha < 1
    _tick(tip, 0.6)
    assert not tip._shown
    # (the menu opened again: the next one; shut, the tip goes with it)
    tip = _open(ns)
    assert tip._shown and str(tip.text._text) == str(MT.TIPS[2].text)
    _close(ns)
    assert not tip._shown


def test_the_mouse_over_it_keeps_it_from_fading(g):
    lua, ns = g
    tip = _open(ns)
    _tick(tip, 10.5)
    assert 0 < tip._alpha < 1
    lua.globals().AGPS_OVER = tip
    for _ in range(30):
        _tick(tip, 1)
    assert tip._shown and tip._alpha == 1
    lua.globals().AGPS_OVER = None
    _tick(tip, 0.5)
    assert tip._shown
    _tick(tip, 1)
    assert not tip._shown


def test_not_with_the_first_time_hint(g):
    lua, ns = g
    ns.db.menuFlyoutHinted = None
    tip = _open(ns)
    assert ns.GPS.flyoutHint._shown
    assert tip is None or not tip._shown
    assert ns.db.mapTipLast is None  # (no tip used up)
    _close(ns)
    tip = _open(ns)  # (the next time: a tip)
    assert tip._shown and ns.db.mapTipLast == 1


def test_the_tips_take_turns_and_never_repeat_the_last_one(g):
    lua, ns = g
    MT = ns.MapTips
    n = MT.Count()
    assert 20 <= n <= 30
    seen = []
    for _ in range(n + 3):
        tip = _open(ns)
        seen.append(int(tip.index))
        _close(ns)
    assert all(a != b for a, b in zip(seen, seen[1:]))
    assert sorted(set(seen)) == list(range(1, n + 1))
    # (kept for the account: ns.db, the next one after a /reload is the one after the last shown)
    assert ns.db.mapTipLast == seen[-1]
    ns.db.mapTipLast = 7
    assert _open(ns).index == 8
    ns.db.mapTipLast = n
    _close(ns)
    assert _open(ns).index == 1


def test_every_tip_is_one_line_with_its_more_and_none_names_a_private_tool(g):
    lua, ns = g
    MT = ns.MapTips
    ids = set()
    for t in MT.TIPS.values():
        ids.add(str(t.id))
        text, more = str(t.text), str(t.more)
        assert t.title and text and more and "\n" not in text, t.id
        assert len(text) <= 90, (t.id, len(text))
        assert len(more) > len(text)
        for word in ("private " + "server", "AzerothGPS-" + "Dev", "Scout", "Go Shopping"):
            assert word not in text and word not in more, (t.id, word)
    assert len(ids) == MT.Count()


def test_the_x_turns_tips_off_and_the_option_turns_them_on(g):
    lua, ns = g
    O, st = ns.Options, ns.settings.gps
    tip = _open(ns)
    x = tip.close
    assert x._kind == "Button" and str(x.x._text) == "X"
    x._scripts.OnClick(x, "LeftButton")
    assert st.mapTips is False and not tip._shown
    _close(ns)
    tip = _open(ns)
    assert not tip._shown
    _close(ns)
    # (Options > Map, after the floor picker: its own control, on by default)
    assert ns.DEFAULTS.gps.mapTips is True
    if O.EnsureBuilt:
        O.EnsureBuilt()
    c = O.SettingSpec("mapTips")
    assert c is not None and c.spec is not None and not c.spec.get()
    c.spec.set(True)
    assert st.mapTips is True
    tip = _open(ns)
    assert tip._shown
    assert O.NEW_TAGS.mapTips == "1.4.10"


def test_a_click_opens_its_popup_centered_on_the_map_and_it_closes_with_the_map(g):
    lua, ns = g
    G, MT = ns.GPS, ns.MapTips
    same = lua.eval("rawequal")
    tip = _open(ns)
    i = int(tip.index)
    tip._scripts.OnMouseUp(tip, "LeftButton")
    p = MT.Popup()
    assert p is not None and p._shown and not tip._shown
    assert same(p._pts["CENTER"][2], G.Frame())  # (ns.CenterOnMap)
    assert str(p.body._text) == str(MT.TIPS[i].more)
    assert p.SetWindowTitle is not None and p.top is not None  # (the popup window style: ns.Window's frame and logo)
    assert lua.eval("AGPS_NS.MAP_POPUPS")["AzerothGPSMapTip"] and p.agpsFollowMap
    # (over everything: a dialog's strata, over the map's; lifted as it shows, ns.LiftPopup)
    p._scripts.OnShow(p)
    rank = {"BACKGROUND": 1, "LOW": 2, "MEDIUM": 3, "HIGH": 4, "DIALOG": 5, "FULLSCREEN": 6, "FULLSCREEN_DIALOG": 7}
    assert rank[str(p.GetFrameStrata(p))] > rank[str(G.Frame().GetFrameStrata(G.Frame()))]
    # (the map closed: the popup with it)
    w = ns.mapPopupWatch
    w._scripts.OnUpdate(w, 0.016)
    lua.execute("AzerothGPSFrame:Hide()")
    try:
        w._scripts.OnUpdate(w, 0.016)
        assert not p._shown
    finally:
        G.ApplySettings()
        w._scripts.OnUpdate(w, 0.016)


def _hit(lua, ns, x, y):
    """The frame a click at (x, y) on the map's button layer goes to: of every shown frame there taking the mouse, the
    one drawn on top (strata, then level), as the game picks it."""
    G = ns.GPS
    top = G.topLayer
    W, H = 400, 400
    rank = {"BACKGROUND": 1, "LOW": 2, "MEDIUM": 3, "HIGH": 4, "DIALOG": 5, "FULLSCREEN": 6, "FULLSCREEN_DIALOG": 7}
    level = lua.eval("AGPS_LEVEL_OF")
    mouse = lua.eval("AGPS_MOUSE_OF")
    best, order = None, None

    def strata(w):
        while w is not None and w._strata is None:
            w = w._parent
        return str(w._strata) if w is not None else "MEDIUM"

    def walk(f):
        nonlocal best, order
        for k in (f._kids or {}).values():
            if not k._shown:
                continue
            r = _rect(lua, k, top, W, H)
            if r is not None and mouse(k) and r[0] <= x <= r[2] and r[1] <= y <= r[3]:
                o = (rank[strata(k)], level(k))
                if order is None or o > order:
                    best, order = k, o
            walk(k)
    walk(top)
    return best


def _menu_buttons(lua, ns, tip):
    """Every button on the map's button layer but the tip's own X: the map menu button, the column, the bottom row."""
    same = lua.eval("rawequal")
    out = []

    def walk(f):
        for k in (f._kids or {}).values():
            if same(k, tip):
                continue
            if k._kind in ("Button", "CheckButton"):
                out.append(k)
            walk(k)
    walk(ns.GPS.topLayer)
    return out


def _under_every_button(lua, ns, tip):
    level = lua.eval("AGPS_LEVEL_OF")
    buttons = _menu_buttons(lua, ns, tip)
    assert len(buttons) > 20
    G = ns.GPS
    assert any(lua.eval("rawequal")(b, G.mapButton) for b in buttons)
    bad = [f"{b._kind} {b._text} at {level(b)}" for b in buttons if level(b) <= level(tip)]
    assert not bad, f"tip at {level(tip)}: " + "; ".join(bad)
    assert level(tip) == level(G.topLayer)  # (the layer's own level, as the height strip)


def test_the_tip_is_under_every_map_menu_button_and_a_click_where_they_overlap_is_the_buttons(g):
    lua, ns = g
    G = ns.GPS
    tip = _open(ns)
    _under_every_button(lua, ns, tip)
    # (its X over the tip: a click on it is the X's)
    xr = _rect(lua, tip.close, G.topLayer, 400, 400)
    assert lua.eval("rawequal")(_hit(lua, ns, (xr[0] + xr[2]) / 2, (xr[1] + xr[3]) / 2), tip.close)
    # (a button of the column laid over the tip: the click there is the button's, not the tip's)
    col = [b for b in _menu_buttons(lua, ns, tip) if b._shown and b._w and b._h
           and not lua.eval("rawequal")(b, G.mapButton)]
    b = col[0]
    pts = b._pts
    b.ClearAllPoints(b)
    b.SetPoint(b, "BOTTOMLEFT", tip, "BOTTOMLEFT", 10, 0)
    try:
        r = _rect(lua, b, G.topLayer, 400, 400)
        tr = _rect(lua, tip, G.topLayer, 400, 400)
        assert r is not None and tr is not None
        x, y = (max(r[0], tr[0]) + min(r[2], tr[2])) / 2, (max(r[1], tr[1]) + min(r[3], tr[3])) / 2
        assert tr[0] <= x <= tr[2] and tr[1] <= y <= tr[3]
        assert lua.eval("rawequal")(_hit(lua, ns, x, y), b)
        # (and off the button, the tip's own)
        assert lua.eval("rawequal")(_hit(lua, ns, (tr[0] + r[0]) / 2, (tr[1] + tr[3]) / 2), tip)
    finally:
        b._pts = pts


def test_in_world_map_mode_too(g):
    from test_world_map_host import SETUP

    lua, ns = g
    G, st = ns.GPS, ns.settings.gps
    lua.execute(SETUP)
    was = (st.useWorldMap, st.shown, st.minimized)
    try:
        st.shown, st.minimized, st.useWorldMap = True, None, True
        G.ApplySettings()
        lua.globals().AzerothGPS_ToggleMap()
        assert G.WorldMapHosted()
        lua.execute("AGPS_T = (AGPS_T or 0) + 2")
        G.Update()
        tip = _open(ns)
        assert tip._shown
        assert lua.eval("AGPS_LEVEL_OF")(tip) > 100  # (moved up there with the map's buttons)
        _under_every_button(lua, ns, tip)
        # (the world map's level pass each second: still under them)
        for _ in range(2):
            lua.execute("AGPS_T = AGPS_T + 1.5")
            G.WorldMapTick()
            G.Update()
        _under_every_button(lua, ns, tip)
        tip._scripts.OnMouseUp(tip, "LeftButton")
        p = ns.MapTips.Popup()
        assert p._shown and lua.eval("rawequal")(p._pts["CENTER"][2], lua.globals().WorldMapFrame)
        p.Hide(p)
    finally:
        lua.execute("WorldMapFrame:Hide() ToggleWorldMap = nil")
        st.useWorldMap, st.shown, st.minimized = was
        G.ApplySettings()


def test_with_a_controller_view_controls_opens_it_and_b_closes_it(g):
    lua, ns = g
    P, MT = ns.Pad, ns.MapTips
    assert MT.PAD_ACTION == "viewControls"
    assert str(P.Action("viewControls")[1]) == "viewControls"
    was = P.used
    try:
        tip = _open(ns)
        assert P.Run(lua.table_from(["viewControls"]), True) is True
        p = MT.Popup()
        assert p._shown and not tip._shown
        assert P.Run(lua.table_from(["back"]), True) is True
        assert not p._shown
        # (no tip showing: View Controls is its own again, nothing of ours)
        assert MT.PadRun(lua.table_from({"viewControls": True})) is None
        # (the pad in use: the strip names its button)
        P.used = True
        lua.execute("AGPS_PAD_KEY_WAS = AGPS_PAD_KEY_WAS or AGPS_NS.Pad.Key"
                    " AGPS_NS.Pad.Key = function(id) if id == 'viewControls' then return 'PADRSHOULDER' end"
                    " return AGPS_PAD_KEY_WAS(id) end")
        tip = _open(ns)
        assert tip.hint._shown and "more" in str(tip.hint._text)
    finally:
        P.used = was
        lua.execute("AGPS_NS.Pad.Key = AGPS_PAD_KEY_WAS or AGPS_NS.Pad.Key")


# Item 274 (1.4.11, Kooki3z 2026-12-10): "instead of telling them where the setting is in options provide a button that
# goes there for them". The tips that named an Options path, by id: each now has an Open Settings button to it.
SETTING_TIPS = {"questHide", "shopping", "jumps", "rides", "centerMap", "extraWindow", "questRoute", "routeColor",
                "tattoo", "controller", "fly", "searchKey"}


def _tip(ns, tid):
    for i, t in ns.MapTips.TIPS.items():
        if str(t.id) == tid:
            return int(i), t
    raise KeyError(tid)


def test_no_tips_more_names_an_options_path_and_each_that_did_has_a_target_that_exists(g):
    lua, ns = g
    MT, O = ns.MapTips, ns.Options
    O.EnsureBuilt()
    have = set()
    for t in MT.TIPS.values():
        tid, more = str(t.id), str(t.more)
        assert "Options >" not in more and "in Options" not in more.replace("all of them in Options", ""), tid
        if MT.HasTarget(t):
            have.add(tid)
            page, section = MT.Target(t)
            assert page is not None and O.pages[page] is not None, tid
            if section is not None:
                assert O.HasSection(page, section), (tid, page, section)
    # (the Shopping list's tip is held with its feature, ns.FEATURE_SHOPPING: in the list only when that's on)
    held = set() if ns.FEATURE_SHOPPING else {"shopping"}
    assert have == SETTING_TIPS - held
    # (and the held one's target, as MapTips.lua names it, is the section Shopping.lua makes on Routing)
    from pathlib import Path
    root = Path(__file__).resolve().parents[2] / "addon" / "AzerothGPS"
    src = (root / "MapTips.lua").read_text(encoding="utf-8")
    assert 'section = { "Routing", L["Shopping list"] }' in src
    assert 'feature = "FEATURE_SHOPPING"' in src
    assert 'header(L["Shopping list"]' in (root / "Shopping.lua").read_text(encoding="utf-8")


def test_open_settings_opens_options_there_and_closes_the_popup(g):
    lua, ns = g
    MT, O = ns.MapTips, ns.Options
    for tid in sorted(SETTING_TIPS):
        try:
            i, t = _tip(ns, tid)
        except KeyError:
            continue  # (held)
        p = MT.OpenMore(ns.GPS, i)
        assert p._shown and p.open._shown, tid
        assert str(p.open.GetText(p.open)) == "Open Settings"
        O.Toggle() if O.IsShown() else None
        p.open._scripts.OnClick(p.open, "LeftButton")
        assert not p._shown and O.IsShown(), tid
        page, _ = MT.Target(t)
        assert O.CurrentPage() == O.pages[page].index, tid
        O.Toggle()
    # (a tip with no setting: no button)
    i, t = _tip(ns, "stops")
    p = MT.OpenMore(ns.GPS, i)
    assert p._shown and not p.open._shown
    p.Hide(p)


def test_with_a_controller_a_presses_open_settings(g):
    lua, ns = g
    P, MT, O = ns.Pad, ns.MapTips, ns.Options
    i, t = _tip(ns, "jumps")
    p = MT.OpenMore(ns.GPS, i)
    if O.IsShown():
        O.Toggle()
    assert P.Run(lua.table_from(["select"]), True) is True
    assert not p._shown and O.IsShown()
    assert O.CurrentPage() == O.pages["Routing"].index
    O.Toggle()
    # (no button: A closes it, as before)
    i, t = _tip(ns, "stops")
    p = MT.OpenMore(ns.GPS, i)
    assert P.Run(lua.table_from(["select"]), True) is True
    assert not p._shown and not O.IsShown()
    # (the pad's hint: A's icon over the button while it shows)
    i, t = _tip(ns, "jumps")
    p = MT.OpenMore(ns.GPS, i)
    was = (P.bound, P.marksOn)
    try:
        P.bound, P.marksOn = True, True
        hints = P.HintTargets()
        assert len(hints) == 1 and lua.eval("rawequal")(hints[1][1], p.open)
    finally:
        P.bound, P.marksOn = was
        p.Hide(p)


# Kooki3z 2026-12-11: "briefly glow or highlight the setting's own row so the player sees which one it is". A tip with a
# `setting`: its row in view and lit, faded in and out about 1.5 s (alpha only), then gone; a `section` alone: no glow.
def test_open_settings_lights_the_settings_own_row_a_moment(g):
    lua, ns = g
    P, MT, O = ns.Pad, ns.MapTips, ns.Options
    same = lua.eval("rawequal")
    O.EnsureBuilt()
    # (the pages as tall as laid out: the stand-in's heights are all 400)
    lua.execute("for _, pg in pairs(AGPS_NS.Options.pages) do pg.child.GetHeight = function(s) return s._h or 400 end end")
    for tid in ("routeColor", "tattoo", "extraWindow", "fly", "questHide"):
        i, t = _tip(ns, tid)
        p = MT.OpenMore(ns.GPS, i)
        if O.IsShown():
            O.Toggle()
        if tid == "fly":  # (the controller's A, the same way)
            assert P.Run(lua.table_from(["select"]), True) is True
        else:
            p.open._scripts.OnClick(p.open, "LeftButton")
        assert O.IsShown() and not p._shown, tid
        pp, pg, row, c = O.SettingRow(t.setting)
        assert row is not None, tid
        assert O.CurrentPage() == pg.index, tid
        glow = O.rowGlow
        assert glow is not None and glow._shown, tid
        assert same(glow.row, row) and same(glow._parent, pp.child), tid
        # (its row in view: between the scroll's top and its bottom)
        y = -(row.w.padY or row.y)
        at = pg.scroll.GetVerticalScroll(pg.scroll) or 0
        view = pg.scroll.GetHeight(pg.scroll) or 0
        if view:
            assert at <= y <= at + view, (tid, at, y, view)
        # (pulses: alpha only, then hidden by 1.5 s)
        alphas = []
        pt = glow._pts["TOPLEFT"]
        for _ in range(20):
            glow._scripts.OnUpdate(glow, 0.05)
            alphas.append(glow._alpha)
        assert max(alphas) > 0.2 and glow._shown
        assert same(glow._pts["TOPLEFT"], pt)  # (no relayout while it pulses)
        for _ in range(20):
            glow._scripts.OnUpdate(glow, 0.05)
        assert not glow._shown, tid
        O.Toggle()
    # (a section alone: no glow)
    i, t = _tip(ns, "jumps")
    p = MT.OpenMore(ns.GPS, i)
    if O.IsShown():
        O.Toggle()
    p.open._scripts.OnClick(p.open, "LeftButton")
    assert O.IsShown()
    assert O.rowGlow is None or not O.rowGlow._shown
    O.Toggle()
