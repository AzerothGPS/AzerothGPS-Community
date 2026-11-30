"""What's New in v1.4.4 (WhatsNew.lua, item 34): a picture of the center map over a city (our own render, kept from
1.4.3), a line, 1.4.4's new settings live (the 3D arrow, everyone's arrow since 1.4.4, with Use Classic Arrow the way
back; the center map's key; Tap the key to toggle the center map, and under it Hide when combat starts, gray while the
toggle is off), Reset Defaults (lit only while one of THESE differs from its default; resets only these)
and Close. A player updating sees
the popup once; a first install gets the setup with it as the last page instead (Kooki3z), never both; Options >
Help's What's New and /agps whatsnew open it again; it works with the map in the game's world map too."""

import pytest

from test_setup import _close, _relog, _start

# (a player who's had the addon a while: the setup seen, no What's New stamp)
UPDATING = 'AzerothGPSDB = { setup = { shown = 1, done = "1.3.14" }, settings = { gps = { size = 400 } }, chars = {} }'


def _login(lua, ns):
    ns.WhatsNew.asked = None
    ns.Setup.asked = None
    lua.execute("AGPS_AFTER = {}")
    ns.WhatsNew.OnEnteringWorld()
    ns.Setup.OnEnteringWorld()
    for fn in list(lua.eval("AGPS_AFTER").values()):
        fn()


def test_a_player_updating_sees_it_once():
    lua, ns = _start(saved=UPDATING)
    W, S = ns.WhatsNew, ns.Setup
    assert S.Due() is False and W.Due() is True
    _login(lua, ns)
    f = W.window
    assert W.Shown() and str(f.title._text if hasattr(f, "title") and f.title else "") in ("", "What's new in v1.4.4")
    assert ns.db.whatsNewSeen == "1.4.4" and S.Shown() is False
    assert str(f.close._text) == "Close" and str(f.content.reset._text) == "Reset Defaults"
    # (the picture: its own pixels of the canvas, never filtered above LINEAR)
    img = f.content.image
    assert "WhatsNew" in str(img._tex) and str(img._filter) == "LINEAR"
    _close(f)
    lua, ns = _relog(lua)
    _login(lua, ns)
    assert not ns.WhatsNew.Shown() and ns.WhatsNew.Due() is False  # (not again)


@pytest.mark.parametrize("older", ["1.4.0", "1.4.3"])
def test_a_player_who_saw_an_older_release_s_sees_1_4_4_s_once(older):
    # (a 1.4.3 player saw 1.4.3's: 1.4.4's pops up once, then never again)
    saved = UPDATING.replace("chars = {} }", 'chars = {}, whatsNewSeen = "%s" }' % older)
    lua, ns = _start(saved=saved)
    W = ns.WhatsNew
    assert W.VERSION == "1.4.4" and ns.db.whatsNewSeen == older and W.Due() is True
    _login(lua, ns)
    assert W.Shown() and ns.db.whatsNewSeen == "1.4.4"
    _close(W.window)
    lua, ns = _relog(lua)
    _login(lua, ns)
    assert not ns.WhatsNew.Shown() and ns.WhatsNew.Due() is False


def test_a_first_install_gets_the_setup_with_what_s_new_as_its_last_page_never_both():
    lua, ns = _start()
    W, S = ns.WhatsNew, ns.Setup
    assert S.Due() is True and W.Due() is False
    _login(lua, ns)
    assert S.Shown() and not W.Shown()
    assert ns.db.whatsNewSeen == "1.4.4"  # (set as the setup opens)
    click = lua.globals().AGPS_CLICK
    f = S.window
    click(f.next)
    click(f.next)
    assert str(f.heading._text) == "What's new in v1.4.4" and f.whatsNew._shown
    click(f.next)  # Finish
    lua, ns = _relog(lua)
    _login(lua, ns)
    assert not ns.WhatsNew.Shown() and not ns.Setup.Shown()


def _controls(c):
    return {str(ctl.key): ctl for ctl in c.controls.values()}


KEY = "bind:AZEROTHGPS_CENTERMAP"
CHECKS = ("centerMapToggle", "centerMapToggleCombat", "centerMapArt")
ON = ("centerMapToggleCombat", "centerMapArt")  # (on by default, faint art since 1.4.4; the toggle off)


def _spy(lua):
    # (what the options' side effects reach: both maps drawn again, Shortest Path's stand-in API synced)
    lua.execute("""
      AGPS_REDRAWN, AGPS_SYNCED = 0, 0
      local G = AGPS_NS.GPS
      local redraw = G.Redraw
      G.Redraw = function(...) AGPS_REDRAWN = AGPS_REDRAWN + 1 if redraw then return redraw(...) end end
      local R = AGPS_NS.RouteApi
      local sync = R.SyncStandIn
      R.SyncStandIn = function(...) AGPS_SYNCED = AGPS_SYNCED + 1 return sync(...) end
    """)


def test_the_options_are_live_and_reset_defaults_lights_and_resets_only_these():
    lua, ns = _start(saved=UPDATING)
    W = ns.WhatsNew
    st = ns.settings.gps
    _spy(lua)
    W.Open()
    c = W.window.content
    ctl = _controls(c)
    keys = [str(k.key) for k in c.controls.values()]
    assert keys == ["arrowStyle", KEY, *CHECKS]  # (1.4.4: the arrow, the key, the toggle, its combat choice, faint art)
    assert str(c.heading._text) == "New settings"
    # (1.4.3's own settings gone with its release: turning with you, Shortest Path's, textured interiors)
    for gone in ("centerMapRotate", "shareRouteSpf", "texturedInteriors"):
        assert gone not in ctl
    assert "Shortest Path" not in str(c.line._text) and "floor art" not in str(c.line._text)
    assert "3D direction arrow" in str(c.line._text) and "Use Classic Arrow" in str(c.line._text)
    assert str(ctl["centerMapToggle"].label._text) == "Tap the key to toggle the center map"
    assert str(ctl["centerMapToggleCombat"].label._text) == "Hide when combat starts"
    assert ns.DEFAULTS.gps.centerMapToggle is False and ns.DEFAULTS.gps.centerMapToggleCombat is True
    assert all(ctl[k]._checked for k in ON) and not ctl["centerMapToggle"]._checked  # (as their defaults)
    assert c.reset._enabled is False  # (everything at its default: not lit)
    click = lua.globals().AGPS_CLICK
    # (each applied at once, as Options does)
    cb = ctl["centerMapToggle"]
    cb._checked = True
    click(cb)
    assert st.centerMapToggle is True and c.reset._enabled is True
    st.size = 333  # (another setting: never reset here)
    click(c.reset)
    assert st.centerMapToggle is False and st.size == 333
    assert c.reset._enabled is False
    assert all(ctl[k]._checked for k in ON) and not ctl["centerMapToggle"]._checked
    # (Options' own checkbox shows it: changed here, Options refreshed)
    ns.Options.Show()
    ctl["centerMapToggle"]._checked = True
    click(ctl["centerMapToggle"])
    opt = next(x for x in ns.Options.settingControls.values() if x.key == "centerMapToggle" and not x.mirror)
    assert opt.control._checked
    click(c.reset)
    assert not opt.control._checked


def test_hide_when_combat_starts_is_gray_until_the_toggle_is_ticked():
    # (Kooki3z: "auto hide when entering combat as a sub choice to enabling toggle": gray and not clickable while the
    # toggle is off, in the popup and in Options > Map alike; its own value kept)
    lua, ns = _start(saved=UPDATING)
    W, O = ns.WhatsNew, ns.Options
    st = ns.settings.gps
    W.Open()
    ctl = _controls(W.window.content)
    sub = ctl["centerMapToggleCombat"]
    assert sub._enabled is False and sub.agpsOn is False and sub._checked  # (gray, still ticked: its default)
    click = lua.globals().AGPS_CLICK
    ctl["centerMapToggle"]._checked = True
    click(ctl["centerMapToggle"])
    assert sub._enabled is True and sub.agpsOn is True
    sub._checked = False
    click(sub)
    assert st.centerMapToggleCombat is False and W.window.content.reset._enabled
    # (Options > Map: the same, indented under the toggle)
    O.Show()
    O.Refresh()
    by_key = {x.key: x for x in O.settingControls.values() if not x.mirror}
    toggle, combat = by_key["centerMapToggle"].control, by_key["centerMapToggleCombat"].control
    assert toggle._checked and combat._enabled is not False and not combat._checked
    st.centerMapToggle = False
    O.Refresh()
    assert combat._enabled is False
    click(W.window.content.reset)
    assert st.centerMapToggleCombat is True and st.centerMapToggle is False


def test_use_3d_arrow_is_help_s_own_one_click_switch_with_its_relog_note():
    # (Kooki3z, 1.4.3: the 3D arrow a highlight, with Options > Help's "Use 3D Arrow" switch: arrowStyle "3d" at once;
    # until the new art is loaded, a relog after updating, it says so beside the button. The 3D arrow the default since
    # 1.4.4, Kooki3z: "make the 3d arrow default": on already, the button the way back to the classic one)
    lua, ns = _start(saved=UPDATING)
    W, O = ns.WhatsNew, ns.Options
    st = ns.settings.gps
    assert W.ArrowAction() is not None and W.ArrowAction().key == "arrowStyle"
    lua.execute("AGPS_KNOWN = false AGPS_NS.GPS.ArtFileKnown = function() return AGPS_KNOWN end")
    ns.Arrow.Apply()
    W.Open()
    c = W.window.content
    arrow = _controls(c)["arrowStyle"]
    b = arrow.button
    assert st.arrowStyle == "3d" and ns.Arrow.Style() == "3d" and c.reset._enabled is False
    assert str(b._text) == "Use Classic Arrow"
    assert "Log out and back in to load the new art." in str(arrow.status._text)  # (not loaded yet: the relog)
    assert ns.Arrow.styleShown == "classic"  # (and the classic arrow meanwhile, never a blank one)
    lua.execute("AGPS_KNOWN = true")
    W.Refresh()
    assert str(arrow.status._text) == "3D arrow on."  # (loaded: just on)
    click = lua.globals().AGPS_CLICK
    click(b)
    assert st.arrowStyle == "classic" and ns.Arrow.Style() == "classic"
    assert str(b._text) == "Use 3D Arrow" and str(arrow.status._text) == ""
    assert c.reset._enabled is True
    # (Help's own button says the same: one setting)
    O.Show()
    help_b = O.newsButtons[1]
    help_b._scripts.OnClick(help_b)
    assert st.arrowStyle == "3d"
    W.Refresh()
    assert str(b._text) == "Use Classic Arrow"
    click(b)
    click(c.reset)  # (Reset Defaults: back to the 3D arrow, its default)
    assert st.arrowStyle == "3d" and str(b._text) == "Use Classic Arrow" and c.reset._enabled is False


def test_faint_map_art_is_live_and_the_picture_swaps_between_the_two():
    # (Kooki3z 2026-11-29: "Faint map art under the center map" back in the popup "to select between the 2", on by
    # default since 1.4.4: ticked, the picture shows the center map with the faint art under it, unticked the plain
    # one; Reset Defaults puts it back on; set in Options, the popup follows)
    lua, ns = _start(saved=UPDATING)
    W = ns.WhatsNew
    st = ns.settings.gps
    assert ns.DEFAULTS.gps.centerMapArt is True and st.centerMapArt is True
    W.Open()
    c = W.window.content
    cb = _controls(c)["centerMapArt"]
    assert str(cb.label._text) == "Faint map art under the center map"
    assert cb._checked and str(c.image._tex).endswith("centerMapArt") and c.reset._enabled is False
    click = lua.globals().AGPS_CLICK
    cb._checked = False
    click(cb)
    assert st.centerMapArt is False and ns.GPS.CenterArt() is False  # (the center map's own reading of it)
    assert str(c.image._tex).endswith("WhatsNew\\centerMap") and str(c.image._filter) == "LINEAR" and c.reset._enabled
    cb._checked = True
    click(cb)
    assert st.centerMapArt is True and str(c.image._tex).endswith("centerMapArt")
    cb._checked = False
    click(cb)
    click(c.reset)
    assert st.centerMapArt is True and cb._checked and str(c.image._tex).endswith("centerMapArt")
    # (set in Options: the popup's picture follows)
    st.centerMapArt = False
    W.Refresh()
    assert str(c.image._tex).endswith("WhatsNew\\centerMap") and not cb._checked


def test_the_center_map_s_key_is_set_and_cleared_here_as_in_options():
    lua, ns = _start(saved=UPDATING)
    W, O = ns.WhatsNew, ns.Options
    lua.execute("""
      AGPS_SETBIND, AGPS_SAVED_KEYS = {}, 0
      SetBinding = function(k, a) AGPS_SETBIND[k] = a return true end
      SaveBindings = function() AGPS_SAVED_KEYS = AGPS_SAVED_KEYS + 1 end
      GetBindingKey = function(action)
        local out = {}
        for k, a in pairs(AGPS_SETBIND) do if a == action then out[#out + 1] = k end end
        table.sort(out)
        return unpack(out)
      end
      GetBindingAction = function(k) return AGPS_SETBIND[k] or "" end
      GetBindingText = function(k) return k end
    """)
    O.Show()
    options_key = O.keyBinds[O.CENTER_MAP_BINDING]
    lua.execute("AGPS_OPT_KEY = AGPS_NS.Options.keyBinds.AZEROTHGPS_CENTERMAP")
    W.Open()
    holder = _controls(W.window.content)[KEY]
    # (Options' button is still the one it names)
    assert lua.eval("AGPS_OPT_KEY == AGPS_NS.Options.keyBinds.AZEROTHGPS_CENTERMAP")
    b = holder.button
    assert str(b._text) == "Not bound"
    b._scripts.OnClick(b, "LeftButton")
    assert str(b._text) == "Press a key..."
    b._scripts.OnKeyDown(b, "V")
    assert lua.eval("AGPS_SETBIND.V") == "AZEROTHGPS_CENTERMAP" and lua.eval("AGPS_SAVED_KEYS") > 0
    assert str(b._text) == "V" and str(options_key.button._text) == "V"  # (Options' own button shows it at once)
    b._scripts.OnClick(b, "RightButton")  # (right-click clears it)
    assert lua.eval("AGPS_SETBIND.V") is None and str(b._text) == "Not bound"
    # (never in combat: the game doesn't allow changing key bindings then)
    lua.execute("AGPS_OLD_ICL = InCombatLockdown InCombatLockdown = function() return true end")
    try:
        b._scripts.OnClick(b, "LeftButton")
        assert str(b._text) == "Not bound" and "combat" in str(holder.msg._text)
    finally:
        lua.execute("InCombatLockdown = AGPS_OLD_ICL")
    # (Reset Defaults never touches the key: a binding has no default to go back to)
    b._scripts.OnClick(b, "LeftButton")
    b._scripts.OnKeyDown(b, "V")
    lua.globals().AGPS_CLICK(W.window.content.reset)
    assert lua.eval("AGPS_SETBIND.V") == "AZEROTHGPS_CENTERMAP"


def test_options_help_s_what_s_new_is_this_popup_s_release():
    # (Options > Help's What's new list: the same release, its lines the popup's highlights; release.yml wants it to be
    # the tag's, so both are 1.4.4 for 1.4.4's release; the toc says 1.4.3 until the release bumps it, and test_options'
    # check only wants What's New never older than the toc)
    lua, ns = _start(saved=UPDATING)
    O, W = ns.Options, ns.WhatsNew
    # (a hotfix, 1.4.4.1, keeps the popup at its release's 1.4.4 so players who saw it aren't shown it again; Help's
    # list carries the hotfix's own number for release.yml. Kooki3z 2026-11-30)
    assert str(W.VERSION) == "1.4.4"
    assert str(O.WHATS_NEW_VERSION) in ("1.4.4", "1.4.4.1", "1.4.4.2")
    text = getattr(O, "NewsText", None) or (lambda e: e)
    lines = [str(text(x)) for x in O.WHATS_NEW.values()]
    news = " ".join(lines)
    # (1.4.4's biggest: the 3D arrow everyone's, the center map toggle, routes in Dalaran, Plaguewood and Blackrock
    # Mountain, canal swims that know your speed, downhill slopes, Arrived at guide steps, flights after Clear/Pause)
    assert "3D direction arrow is now everyone's" in lines[0] and O.WHATS_NEW[1].set.key == "arrowStyle"
    assert "Use Classic Arrow" in lines[0]
    for want in ("Center map: tap its key", "combat", "Dalaran", "Plaguewood", "Blackrock Mountain", "canals",
                 "how fast you move on land", "down slopes", "Arrived", "On a flight", "pausing"):
        assert want in news, want
    assert len(lines) == 7 and all(len(x) <= 130 for x in lines)  # (short: the CHANGELOG has the full list)
    # (1.4.3's lines gone)
    assert "Textured interior maps" not in news and "faded rough path" not in news and "New tag" not in news
    assert "Shortest Path" not in news  # (kept off What's New, Kooki3z 2026-11-29)


def test_the_setup_s_skip_puts_back_what_its_what_s_new_page_changed():
    lua, ns = _start()
    S, W = ns.Setup, ns.WhatsNew
    st = ns.settings.gps
    S.Open()
    click = lua.globals().AGPS_CLICK
    click(S.window.next)
    click(S.window.next)
    cb = _controls(S.window.whatsNew)["centerMapToggle"]
    cb._checked = True
    click(cb)
    assert st.centerMapToggle is True
    click(S.window.skip)
    assert st.centerMapToggle is not True


def test_options_help_and_the_command_open_it_again_and_it_works_in_world_map_mode():
    lua, ns = _start(saved=UPDATING)
    W, O = ns.WhatsNew, ns.Options
    ns.db.whatsNewSeen = "1.4.4"
    O.Show()
    O.ShowPage("Help")
    click = lua.globals().AGPS_CLICK
    click(O.whatsNewButton)
    assert W.Shown()
    _close(W.window)
    lua.globals().SlashCmdList.AZEROTHGPS("whatsnew")
    assert W.Shown()
    _close(W.window)
    # (the map in the game's world map: the popup over it, its options still live)
    st = ns.settings.gps
    st.useWorldMap = True
    ns.GPS.ApplySettings()
    W.Open()
    assert W.Shown() and lua.eval("AGPS_NS.popups[AGPS_NS.WhatsNew.window] ~= nil")  # (lifted over the map as any popup)
    cb = _controls(W.window.content)["centerMapToggle"]
    cb._checked = True
    click(cb)
    assert st.centerMapToggle is True
    click(W.window.content.reset)
    assert st.centerMapToggle is False


def test_never_in_combat():
    lua, ns = _start(saved=UPDATING)
    ns.inCombat = True
    try:
        assert ns.WhatsNew.Open() is False and not ns.WhatsNew.Shown()
        assert ns.WhatsNew.MaybeShow() is False and ns.WhatsNew.waiting
    finally:
        ns.inCombat = None


LOCALES = ["enUS", "deDE", "esES", "esMX", "frFR", "itIT", "koKR", "ptBR", "ruRU", "zhCN", "zhTW"]


@pytest.mark.parametrize("locale", LOCALES)
def test_the_layout_picture_centered_settings_under_it_and_the_window_fits(locale):
    # (item 37, Kooki3z's screenshot on 3c85cf49: the picture centered under the line in a gold glow, the settings one
    # block under it, nothing over the line, Reset Defaults and Close bottom right under it all; the setup's page too)
    from azerothgps.gameharness import start
    lua, ns = start(locale=locale, saved=UPDATING)
    W = ns.WhatsNew
    W.Open()
    f = W.window
    c = f.content
    at, bt = c.imageAt, c.blockAt
    assert at.x == 0 and bt.x == 0  # (both centered)
    assert -at.y >= 30  # (under the line: nothing over its second line)
    assert -bt.y >= -at.y + at.h  # (the settings under the picture, not beside it)
    assert len(c.glow) >= 2 and str(c.image._tex).endswith("centerMapArt")  # (the gold edge and the glow; faint art on)
    # (the content ends above the buttons: the window's height holds the top, the content and the bottom row)
    assert f._h >= -f.top + 8 + c.height + 16 + 22 + 14 - 0.5
    assert str(f.close._pt[1]) == "BOTTOMRIGHT" and str(c.reset._pt[1]) == "RIGHT"
    # (the setup's last page: its window grown for it, Reset Defaults under the settings)
    S = ns.Setup
    S.Open()
    S.ShowPage(3)
    sw = S.window
    assert sw.whatsNew._shown and sw._h >= -sw.top + 50 + sw.whatsNew.height + 30 + 16 + 22 + 14 - 0.5
    S.ShowPage(1)
    assert sw._h == S.H


def test_the_setup_s_last_page_shows_only_its_own_widgets_gold_and_done():
    """Item 64 (Kooki3z on 1173b42f): step 3 of 3 had step 2's cards and the focus box over it, the line cut off, a pink
    picture edge, Reset Defaults in the middle and "Next". Now: only its own widgets, the line given its lines, the gold
    edge, Reset Defaults at the bottom right over Back and Next, "Done"; the same after going Back and on again."""
    lua, ns = _start()
    S, W = ns.Setup, ns.WhatsNew
    S.Open()
    click = lua.globals().AGPS_CLICK
    f = S.window
    click(f.next)
    click(f.next)
    for again in (False, True):
        assert S.at == 3 and str(f.next._text) == "Done"
        assert not any(f.cards[i]._shown for i in range(1, len(f.cards) + 1))
        c = f.whatsNew
        assert c._shown and not f.focus._shown or f.focus._parent != f.cards[1]
        edge = W.GLOW[1]
        assert (edge[2], edge[3], edge[4]) == (1, 0.82, 0.25)  # (gold: r, g, b)
        assert c.imageAt["y"] <= -(28 + 10)  # (the line's lines kept clear of the picture)
        p = c.reset._pts.BOTTOMRIGHT
        assert p[3] == "BOTTOMRIGHT" and p[4] < 0 and p[5] > 22  # (bottom right, over Back and Next)
        if not again:
            click(f.back)
            assert S.at == 2 and not c._shown
            click(f.next)
    S.Close(False)


def test_the_picture_is_our_own_render_power_of_two_and_shown_at_its_own_pixels():
    # (1.4.3: the center map over a city, whatsnewart.py's render from the addon's own outlines, no game art; a TGA of
    # exact power-of-two sizes, the picture's pixels in its top left, shown at 1:1 in the popup and on the setup's page)
    from pathlib import Path
    from PIL import Image
    from azerothgps import whatsnewart
    from azerothgps.gameharness import start
    lua, ns = start(saved=UPDATING)
    W = ns.WhatsNew
    media = Path(__file__).resolve().parents[2] / "addon" / "AzerothGPS" / "Media" / "WhatsNew"
    # (the old picture gone with 1.4.0's content; the faint art's beside the plain one)
    assert sorted(p.name for p in media.iterdir()) == ["centerMap.tga", "centerMapArt.tga"]
    assert str(W.IMAGE).replace("\\", "/").endswith("Media/WhatsNew/centerMap")
    assert str(W.IMAGE_ART).replace("\\", "/").endswith("Media/WhatsNew/centerMapArt")
    for name in ("centerMap.tga", "centerMapArt.tga"):
        with Image.open(media / name) as im:
            assert im.format == "TGA" and im.mode == "RGBA", name
            assert im.size == (W.IMAGE_CANVAS[1], W.IMAGE_CANVAS[2]) == whatsnewart.CANVAS, name
            assert all(n & (n - 1) == 0 for n in im.size)
            assert (W.IMAGE_PX[1], W.IMAGE_PX[2]) == whatsnewart.PX
            assert im.getpixel((W.IMAGE_PX[1] - 1, W.IMAGE_PX[2] - 1))[3] == 255  # (the picture's last pixel)
            if W.IMAGE_PX[2] < im.size[1]:
                assert im.getpixel((0, W.IMAGE_PX[2]))[3] == 0  # (and nothing under it)
    W.Open()
    assert W.window.content.imageAt.w == W.IMAGE_PX[1] and W.window.content.imageAt.h == W.IMAGE_PX[2]
    S = ns.Setup
    S.Open()
    S.ShowPage(3)
    assert S.window.whatsNew.imageAt.w == W.IMAGE_PX[1]
