"""What's New in v1.4.9 (WhatsNew.lua; Kooki3z 2026-12-07, approved from its preview): a line, a picture made from his
own two screenshots with our 3D arrow wearing a faction tattoo (swapping live with Arrow tattoo; the player's own
faction's while it's None, the setting left None), 1.4.9's new settings live (Arrow tattoo, gray with the classic arrow;
Route color with For all stops under it, gray with Match raid icon; First stop's raid icon; not Skip nodes reached in
the last 10 minutes), Reset Defaults (lit only while one of THESE differs from its default; resets only these) and
Close, in the setup's gold-outline look. A player updating sees the popup once; a first install gets the setup instead,
never both; Options > Help's What's New and /agps whatsnew open it again; it works with the map in the game's world map
too; before a relog (new files) the relog note stands where the picture goes."""

import pytest

from test_setup import _close, _relog, _start

# (a player who's had the addon a while: the setup seen, no What's New stamp)
UPDATING = 'AzerothGPSDB = { setup = { shown = 1, done = "1.3.14" }, settings = { gps = { size = 400 } }, chars = {} }'
KEYS = ["arrowTattoo", "routeColor", "routeColorAllStops", "firstStopMarker"]
DEFAULTS = {"arrowTattoo": "none", "routeColor": "marker", "routeColorAllStops": False, "firstStopMarker": 6}


def _login(lua, ns):
    ns.WhatsNew.asked = None
    ns.Setup.asked = None
    lua.execute("AGPS_AFTER = {}")
    ns.WhatsNew.OnEnteringWorld()
    ns.Setup.OnEnteringWorld()
    for fn in list(lua.eval("AGPS_AFTER").values()):
        fn()


def _controls(c):
    return {str(ctl.key): ctl for ctl in c.controls.values()}


def _pick(ctl, value):
    """A dropdown row's choice picked, as its list (the mouse's or a controller's) picks it."""
    ctl.drop.padSet(value)


def test_a_player_updating_sees_it_once():
    lua, ns = _start(saved=UPDATING)
    W, S = ns.WhatsNew, ns.Setup
    assert S.Due() is False and W.Due() is True
    _login(lua, ns)
    f = W.window
    assert W.Shown()
    assert ns.db.whatsNewSeen == "1.4.9" and S.Shown() is False
    assert str(f.close._text) == "Close" and str(f.content.reset._text) == "Reset Defaults"
    # (the picture: its own pixels of the canvas, never filtered above LINEAR)
    img = f.content.image
    assert "WhatsNew" in str(img._tex) and str(img._filter) == "LINEAR"
    _close(f)
    lua, ns = _relog(lua)
    _login(lua, ns)
    assert not ns.WhatsNew.Shown() and ns.WhatsNew.Due() is False  # (not again)


@pytest.mark.parametrize("older", ["1.4.0", "1.4.4"])
def test_a_player_who_saw_an_older_release_s_sees_1_4_9_s_once(older):
    # (a 1.4.4 to 1.4.8 player saw 1.4.4's: 1.4.9's pops up once, then never again)
    saved = UPDATING.replace("chars = {} }", 'chars = {}, whatsNewSeen = "%s" }' % older)
    lua, ns = _start(saved=saved)
    W = ns.WhatsNew
    assert W.VERSION == "1.4.9" and ns.db.whatsNewSeen == older and W.Due() is True
    _login(lua, ns)
    assert W.Shown() and ns.db.whatsNewSeen == "1.4.9"
    texts = [str(w._text) for w in lua.eval("AGPS_WIDGETS").values() if w._text]
    assert "What's new in v1.4.9" in texts
    _close(W.window)
    lua, ns = _relog(lua)
    _login(lua, ns)
    assert not ns.WhatsNew.Shown() and ns.WhatsNew.Due() is False


def test_a_first_install_gets_the_setup_without_a_what_s_new_page_never_both():
    # (1.4.5, item 167, Kooki3z 2026-12-01: "no longer have the whats new at the end but make it a complete options
    # guide")
    lua, ns = _start()
    W, S = ns.WhatsNew, ns.Setup
    assert S.Due() is True and W.Due() is False
    _login(lua, ns)
    assert S.Shown() and not W.Shown()
    assert ns.db.whatsNewSeen == "1.4.9"  # (set as the setup opens)
    click = lua.globals().AGPS_CLICK
    f = S.window
    while S.Shown():
        assert "What's new" not in str(f.heading._text) and not f.whatsNew
        click(f.next)
    lua, ns = _relog(lua)
    _login(lua, ns)
    assert not ns.WhatsNew.Shown() and not ns.Setup.Shown()


def test_the_settings_are_1_4_9_s_in_order_and_not_the_node_cooldown():
    # (Kooki3z 2026-12-07: "remove the nodes reached in the last 10 minutes from this whats new pop up")
    lua, ns = _start(saved=UPDATING)
    W = ns.WhatsNew
    W.Open()
    c = W.window.content
    assert [str(k.key) for k in c.controls.values()] == KEYS
    assert list(W.KEYS.values()) == KEYS
    assert str(c.heading._text) == "New settings"
    texts = [str(w._text) for w in lua.eval("AGPS_WIDGETS").values() if w._text]
    assert not any("10 minutes" in t for t in texts)
    assert "tattoo the 3D arrow" in str(c.line._text) and "right-click" in str(c.line._text)
    ctl = _controls(c)
    assert str(ctl["arrowTattoo"].label._text) == "Arrow tattoo"
    assert str(ctl["routeColor"].label._text) == "Route color"
    assert str(ctl["routeColorAllStops"].label._text) == "For all stops"
    assert str(ctl["firstStopMarker"].label._text) == "First stop's raid icon"
    # (the same choices as Options')
    assert [str(o.value) for o in W.TattooChoices().values()] == ["none", "horde", "alliance"]
    assert [str(o.value) for o in W.RouteColorChoices().values()] == ["marker", "pink", "black", "rainbow"]
    assert [int(o.value) for o in W.MarkerChoices().values()] == [1, 2, 3, 4, 5, 6]
    # (1.4.4's controls gone with its release)
    for gone in ("arrowStyle", "bind:AZEROTHGPS_CENTERMAP", "centerMapToggle", "centerMapArt", "farmNodeCooldown"):
        assert gone not in ctl


def test_the_options_are_live_and_reset_defaults_lights_and_resets_only_these():
    lua, ns = _start(saved=UPDATING)
    W = ns.WhatsNew
    st = ns.settings.gps
    for k, v in DEFAULTS.items():
        assert ns.DEFAULTS.gps[k] == v, k
    W.Open()
    c = W.window.content
    ctl = _controls(c)
    assert c.reset._enabled is False  # (everything at its default: not lit)
    _pick(ctl["routeColor"], "pink")
    assert st.routeColor == "pink" and ns.Nav.RouteColorMode() == "pink" and c.reset._enabled is True
    assert str(ctl["routeColor"].drop.text._text) == "Pink"
    click = lua.globals().AGPS_CLICK
    cb = ctl["routeColorAllStops"]
    cb._checked = True
    click(cb)
    assert st.routeColorAllStops is True and ns.Nav.RouteAllStops() is True
    _pick(ctl["firstStopMarker"], 3)
    assert st.firstStopMarker == 3 and ns.Nav.FirstMarker() == 3
    _pick(ctl["arrowTattoo"], "alliance")
    assert st.arrowTattoo == "alliance" and ns.Arrow.Tattoo() == "alliance"
    st.size = 333  # (another setting: never reset here)
    st.farmNodeCooldown = True  # (nor the node cooldown, not in this popup)
    click(c.reset)
    for k, v in DEFAULTS.items():
        assert W.Value(k) == v, k
    assert st.size == 333 and st.farmNodeCooldown is True
    assert c.reset._enabled is False and not cb._checked
    # (Options' own control shows it: changed here, Options refreshed)
    ns.Options.Show()
    _pick(ctl["routeColor"], "rainbow")
    opt = next(x for x in ns.Options.settingControls.values() if x.key == "routeColor" and not x.mirror)
    assert st.routeColor == "rainbow"
    assert lua.eval("AGPS_NS.Options.settingControls")  # (built)
    assert opt.control is not None
    click(c.reset)
    assert st.routeColor == "marker"


def test_the_route_is_drawn_again_at_once():
    lua, ns = _start(saved=UPDATING)
    W = ns.WhatsNew
    lua.execute("""
      AGPS_APPLIED = 0
      local G = AGPS_NS.GPS
      local apply = G.ApplySettings
      G.ApplySettings = function(...) AGPS_APPLIED = AGPS_APPLIED + 1 return apply(...) end
    """)
    W.Open()
    ctl = _controls(W.window.content)
    _pick(ctl["routeColor"], "black")
    assert lua.eval("AGPS_APPLIED") >= 1
    n = lua.eval("AGPS_APPLIED")
    _pick(ctl["firstStopMarker"], 2)
    assert lua.eval("AGPS_APPLIED") > n


def test_for_all_stops_is_gray_with_match_raid_icon():
    # (as in Options > Map: indented under Route color, gray and not clickable while Match raid icon is picked)
    lua, ns = _start(saved=UPDATING)
    W = ns.WhatsNew
    st = ns.settings.gps
    W.Open()
    ctl = _controls(W.window.content)
    sub = ctl["routeColorAllStops"]
    assert sub._enabled is False and sub.agpsOn is False
    _pick(ctl["routeColor"], "pink")
    assert sub._enabled is True and sub.agpsOn is True
    sub._checked = True
    lua.globals().AGPS_CLICK(sub)
    assert st.routeColorAllStops is True
    _pick(ctl["routeColor"], "marker")
    assert sub._enabled is False and st.routeColorAllStops is True  # (its own value kept)


def test_arrow_tattoo_is_gray_with_the_classic_arrow():
    # (Kooki3z: "no need for classic arrow, no tattoo option for that": as in Options > Directions)
    lua, ns = _start(saved=UPDATING)
    W = ns.WhatsNew
    st = ns.settings.gps
    assert ns.Arrow.Style() == "3d"
    W.Open()
    row = _controls(W.window.content)["arrowTattoo"]
    assert row.agpsOn is True and row.drop.agpsOn is True
    st.arrowStyle = "classic"
    W.Refresh()
    assert row.agpsOn is False and row.drop._enabled is False
    st.arrowStyle = "3d"
    W.Refresh()
    assert row.agpsOn is True


@pytest.mark.parametrize("faction", ["Horde", "Alliance"])
def test_the_picture_shows_the_player_s_faction_s_tattoo_while_none_and_never_changes_the_setting(faction):
    # (Kooki3z 2026-12-07: the picture shows the player's own faction's tattoo while the setting is None, "but the
    # setting itself stays None. Showing the popup must never change arrowTattoo; only his own pick does")
    lua, ns = _start(saved=UPDATING)
    lua.execute('UnitFactionGroup = function() return "%s" end' % faction)
    W = ns.WhatsNew
    st = ns.settings.gps
    assert st.arrowTattoo == "none"
    _login(lua, ns)
    c = W.window.content
    assert W.Shown() and str(c.image._tex).endswith("WhatsNew\\tattoo" + faction)
    assert st.arrowTattoo == "none" and ns.Arrow.Tattoo() is None and c.reset._enabled is False
    W.Refresh()
    _close(W.window)
    W.Open()
    assert st.arrowTattoo == "none"
    lua, ns = _relog(lua)
    assert ns.settings.gps.arrowTattoo == "none"  # (nor saved so)


def test_the_picture_swaps_with_arrow_tattoo():
    lua, ns = _start(saved=UPDATING)  # (a Horde player: the mock's faction)
    W = ns.WhatsNew
    st = ns.settings.gps
    W.Open()
    c = W.window.content
    row = _controls(c)["arrowTattoo"]
    assert str(c.image._tex).endswith("tattooHorde")
    _pick(row, "alliance")
    assert str(c.image._tex).endswith("tattooAlliance") and str(c.image._filter) == "LINEAR"
    _pick(row, "horde")
    assert str(c.image._tex).endswith("tattooHorde")
    # (set in Options: the popup's picture follows)
    st.arrowTattoo = "alliance"
    W.Refresh()
    assert str(c.image._tex).endswith("tattooAlliance") and str(row.drop.text._text) == "Alliance"
    lua.globals().AGPS_CLICK(c.reset)
    assert st.arrowTattoo == "none" and str(c.image._tex).endswith("tattooHorde")


def test_before_a_relog_the_note_stands_where_the_picture_goes():
    # (new files in 1.4.9: the game doesn't know them until a relog after updating; never a blank or green box)
    lua, ns = _start(saved=UPDATING)
    W = ns.WhatsNew
    lua.execute("AGPS_KNOWN = false AGPS_NS.GPS.ArtFileKnown = function() return AGPS_KNOWN end")
    W.Open()
    c = W.window.content
    assert not c.image._shown and c.blank._shown and c.wait._shown
    assert str(c.wait._text) == "Log out and back in to load the new art."
    lua.execute("AGPS_KNOWN = true")
    W.Refresh()
    assert c.image._shown and not c.blank._shown and not c.wait._shown
    assert str(c.image._tex).endswith("tattooHorde") and str(c.image._filter) == "LINEAR"


def test_the_buttons_and_dropdowns_are_the_newer_look():
    # (Kooki3z: "use newer style for buttons": the setup's gold outline, Setup.lua's S.SkinGold; the dropdowns
    # Options' own, O.OwnDropdown, whose list is the controller's too)
    lua, ns = _start(saved=UPDATING)
    W = ns.WhatsNew
    W.Open()
    f = W.window
    assert f.close.agpsGold and f.content.reset.agpsGold
    assert str(f.content.reset.agpsGoldState) == "off"  # (nothing to reset: gray)
    _pick(_controls(f.content)["routeColor"], "pink")
    assert str(f.content.reset.agpsGoldState) == "normal"
    for k in ("arrowTattoo", "routeColor", "firstStopMarker"):
        d = _controls(f.content)[k].drop
        assert d.padGet and d.padSet and d.padList, k  # (PadOptions' own dropdown)


def test_options_help_s_what_s_new_is_1_4_9_s_and_so_is_the_popup():
    # (1.4.9: Help's What's new list is 1.4.9's, release.yml wants the tag's; the What's New popup is 1.4.9's too, with
    # its own settings and picture. Help's lines are text only (Kooki3z: no button on the arrow tattoo's line))
    lua, ns = _start(saved=UPDATING)
    O, W = ns.Options, ns.WhatsNew
    assert str(W.VERSION) == "1.4.9"
    # (the hotfix, 1.4.9.1, gives Help's list its own number for release.yml; its lines stay 1.4.9's)
    assert str(O.WHATS_NEW_VERSION) in ("1.4.9", "1.4.9.1", "1.4.9.2", "1.4.9.3")
    lines = [str(O.NewsText(x)) for x in O.WHATS_NEW.values()]
    news = " ".join(lines)
    for want in ("Arrow tattoo", "Horde or Alliance", "map menu button", "Route color", "raid icon", "Rainbow",
                 "Draw a Farming Area", "green check", "dungeon entrance"):
        assert want in news, want
    assert len(lines) == 6 and all(len(x) <= 130 for x in lines)  # (short: the CHANGELOG has the full list)
    # (1.4.8's lines gone from Help)
    assert "opacity" not in news and "Thunder Bluff" not in news and "zeppelin timers" not in news
    # (no buttons in 1.4.9's list)
    assert all(type(e) is str for e in O.WHATS_NEW.values())
    # (Help's lines are its own: none of them in the popup)
    W.Open()
    texts = [str(w._text) for w in lua.eval("AGPS_WIDGETS").values() if w._text]
    assert not any(t in texts for t in lines)


def test_options_help_and_the_command_open_it_again_and_it_works_in_world_map_mode():
    lua, ns = _start(saved=UPDATING)
    W, O = ns.WhatsNew, ns.Options
    ns.db.whatsNewSeen = "1.4.9"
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
    _pick(_controls(W.window.content)["routeColor"], "pink")
    assert st.routeColor == "pink"
    click(W.window.content.reset)
    assert st.routeColor == "marker"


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
    # block under it, nothing over the line, Reset Defaults and Close bottom right under it all)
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
    assert len(c.glow) >= 2 and "tattoo" in str(c.image._tex)  # (the gold edge and the glow)
    assert W.BLOCK_W <= W.W - 36  # (the block inside the window)
    # (the content ends above the buttons: the window's height holds the top, the content and the bottom row)
    assert f._h >= -f.top + 8 + c.height + 16 + 22 + 14 - 0.5
    assert str(f.close._pt[1]) == "BOTTOMRIGHT" and str(c.reset._pt[1]) == "RIGHT"


def test_the_pictures_are_power_of_two_and_shown_at_their_own_pixels():
    # (1.4.9: whatsnewart.py's write_tattoo, a TGA per tattoo of exact power-of-two sizes, the picture's pixels in its
    # top left, shown at 1:1 in the popup; 1.4.3's center map pictures kept for Options' and the setup's cards)
    from pathlib import Path
    from PIL import Image
    from azerothgps import whatsnewart
    from azerothgps.gameharness import start
    lua, ns = start(saved=UPDATING)
    W = ns.WhatsNew
    media = Path(__file__).resolve().parents[2] / "addon" / "AzerothGPS" / "Media" / "WhatsNew"
    assert sorted(p.name for p in media.iterdir()) == ["centerMap.tga", "centerMapArt.tga", "tattooAlliance.tga",
                                                       "tattooHorde.tga"]
    assert str(W.IMAGE).replace("\\", "/").endswith("Media/WhatsNew/tattoo")
    assert whatsnewart.TATTOOS == ("Horde", "Alliance") and set(W.FACTIONS.values()) == set(whatsnewart.TATTOOS)
    for faction in whatsnewart.TATTOOS:
        name = f"{whatsnewart.TATTOO_NAME}{faction}.tga"
        with Image.open(media / name) as im:
            assert im.format == "TGA" and im.mode == "RGBA", name
            assert im.size == (W.IMAGE_CANVAS[1], W.IMAGE_CANVAS[2]) == whatsnewart.CANVAS, name
            assert all(n & (n - 1) == 0 for n in im.size)
            assert (W.IMAGE_PX[1], W.IMAGE_PX[2]) == whatsnewart.TATTOO_PX
            assert im.getpixel((W.IMAGE_PX[1] - 1, W.IMAGE_PX[2] - 1))[3] == 255  # (the picture's last pixel)
            assert im.getpixel((0, W.IMAGE_PX[2]))[3] == 0  # (and nothing under it)
    W.Open()
    assert W.window.content.imageAt.w == W.IMAGE_PX[1] and W.window.content.imageAt.h == W.IMAGE_PX[2]
