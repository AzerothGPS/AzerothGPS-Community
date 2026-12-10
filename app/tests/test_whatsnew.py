"""What's New in v1.4.10 (WhatsNew.lua; Kooki3z 2026-12-10): a line naming the quest panel, No-Go Areas and Saved
Routes (not farming: it moved to 1.4.11), a picture made from his own screenshots (three framed panels, the quest panel, No-Go Areas and Saved
Routes, one picture for everyone), and Close, in the setup's gold-outline look. No settings this time (Kooki3z: "we
actually don't need to have these options available to choose from this time around for whats new"): no New settings
block, no Reset Defaults, the window ends under the picture with no gap. The block still works for a release that
lists settings (W.SETTINGS), as 1.4.9's did. A player updating sees the popup once; a first install gets the setup
instead, never both; Options > Help's What's New and /agps whatsnew open it again; it works with the map in the game's
world map too; before a relog (new files) the relog note stands where the picture goes."""

import pytest

from test_setup import _close, _relog, _start

# (a player who's had the addon a while: the setup seen, no What's New stamp)
UPDATING = 'AzerothGPSDB = { setup = { shown = 1, done = "1.3.14" }, settings = { gps = { size = 400 } }, chars = {} }'
# (a release's settings, as W.SETTINGS lists them: 1.4.10 has none; the block's own test puts these in)
SOME = [("avoidNoGo", "Avoid my no-go areas"), ("farmLoopNodesOnly", "Only the loop's nodes while farming"),
        ("farmWholeLoop", "Show the whole farming loop")]
KEYS = [k for k, _ in SOME]
DEFAULTS = {"avoidNoGo": True, "farmLoopNodesOnly": True, "farmWholeLoop": True}


def _with_settings(lua):
    """W.SETTINGS given SOME, as a release with settings lists them (before the window is built)."""
    rows = ", ".join('{ "%s", "%s", "tip" }' % (k, label.replace('"', '\\"')) for k, label in SOME)
    lua.execute("""
      local W = AGPS_NS.WhatsNew
      W.SETTINGS = { %s }
      W.KEYS = {}
      for i, s in ipairs(W.SETTINGS) do W.KEYS[i] = s[1] end
      W.window = nil
    """ % rows)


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


def _tick(lua, cb, on):
    """A checkbox clicked to `on`, as the mouse clicks it."""
    cb._checked = on
    lua.globals().AGPS_CLICK(cb)


def test_a_player_updating_sees_it_once():
    lua, ns = _start(saved=UPDATING)
    W, S = ns.WhatsNew, ns.Setup
    assert S.Due() is False and W.Due() is True
    _login(lua, ns)
    f = W.window
    assert W.Shown()
    assert ns.db.whatsNewSeen == "1.4.10" and S.Shown() is False
    assert str(f.close._text) == "Close" and f.content.reset is None  # (no settings: no Reset Defaults)
    # (the picture: its own pixels of the canvas, never filtered above LINEAR)
    img = f.content.image
    assert "WhatsNew" in str(img._tex) and str(img._filter) == "LINEAR"
    _close(f)
    lua, ns = _relog(lua)
    _login(lua, ns)
    assert not ns.WhatsNew.Shown() and ns.WhatsNew.Due() is False  # (not again)


@pytest.mark.parametrize("older", ["1.4.4", "1.4.9"])
def test_a_player_who_saw_an_older_release_s_sees_1_4_10_s_once(older):
    # (a 1.4.9 player saw 1.4.9's: 1.4.10's pops up once, then never again)
    saved = UPDATING.replace("chars = {} }", 'chars = {}, whatsNewSeen = "%s" }' % older)
    lua, ns = _start(saved=saved)
    W = ns.WhatsNew
    assert W.VERSION == "1.4.10" and ns.db.whatsNewSeen == older and W.Due() is True
    _login(lua, ns)
    assert W.Shown() and ns.db.whatsNewSeen == "1.4.10"
    texts = [str(w._text) for w in lua.eval("AGPS_WIDGETS").values() if w._text]
    assert "What's new in v1.4.10" in texts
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
    assert ns.db.whatsNewSeen == "1.4.10"  # (set as the setup opens)
    click = lua.globals().AGPS_CLICK
    f = S.window
    while S.Shown():
        assert "What's new" not in str(f.heading._text) and not f.whatsNew
        click(f.next)
    lua, ns = _relog(lua)
    _login(lua, ns)
    assert not ns.WhatsNew.Shown() and not ns.Setup.Shown()


LINE_1410 = ("New: right-click a quest on the map to read it, draw No-Go Areas that routes keep out of, and save routes "
             "by name in Saved Routes:")


def test_the_line_is_1_4_10_s_and_there_are_no_settings():
    # (coordinator 2026-12-10, item 259: the line names the three pictured features; not farming, 1.4.11's. Kooki3z, seeing
    # the popup with three settings: "we actually don't need to have these options available to choose from this time
    # around for whats new": no heading, no boxes, no Reset Defaults; the settings stay in Options)
    lua, ns = _start(saved=UPDATING)
    W = ns.WhatsNew
    W.Open()
    c = W.window.content
    assert str(c.line._text) == LINE_1410
    assert "farm" not in LINE_1410.lower()  # (farming moved to 1.4.11)
    assert len(W.SETTINGS) == 0 and len(W.KEYS) == 0 and len(c.controls) == 0
    assert c.block is None and c.heading is None and c.reset is None and c.blockAt is None
    texts = [str(w._text) for w in lua.eval("AGPS_WIDGETS").values() if w._text and w._shown is not False]
    for gone in ("New settings", "Reset Defaults", "Avoid my no-go areas", "Show the whole farming loop", "Arrow tattoo",
                 "Route color"):
        assert gone not in texts, gone
    assert W.Changed() is False and W.Set("avoidNoGo", False) is False  # (not this popup's: left alone)
    assert ns.settings.gps.avoidNoGo is not False
    # (still in Options, unchanged)
    ns.Options.Show()
    keys = {str(x.key) for x in ns.Options.settingControls.values() if x.key}
    assert {"avoidNoGo", "farmLoopNodesOnly", "farmWholeLoop"} <= keys


def test_a_release_with_settings_still_gets_the_block():
    # (the block kept for later releases: 1.4.9's had one; W.SETTINGS lists them)
    lua, ns = _start(saved=UPDATING)
    _with_settings(lua)
    W = ns.WhatsNew
    W.Open()
    c = W.window.content
    assert [str(k.key) for k in c.controls.values()] == KEYS
    assert str(c.heading._text) == "New settings" and str(c.reset._text) == "Reset Defaults"
    ctl = _controls(c)
    for k, label in SOME:
        assert str(ctl[k].label._text) == label


def test_the_options_are_live_and_reset_defaults_lights_and_resets_only_these():
    # (with a release's settings in the block)
    lua, ns = _start(saved=UPDATING)
    _with_settings(lua)
    W = ns.WhatsNew
    st = ns.settings.gps
    for k, v in DEFAULTS.items():
        assert ns.DEFAULTS.gps[k] == v, k
    lua.execute("""
      AGPS_CALLS = {}
      local function count(t, name)
        local f = t[name]
        t[name] = function(...) AGPS_CALLS[name] = (AGPS_CALLS[name] or 0) + 1 return f(...) end
      end
      count(AGPS_NS.NoGo, "Changed")
      count(AGPS_NS.Nav, "FarmLoopNodesChanged")
      count(AGPS_NS.GPS, "Redraw")
    """)
    W.Open()
    c = W.window.content
    ctl = _controls(c)
    assert c.reset._enabled is False  # (everything at its default: not lit)
    assert all(ctl[k]._checked for k in KEYS)
    calls = lua.eval("AGPS_CALLS")
    _tick(lua, ctl["avoidNoGo"], False)
    assert st.avoidNoGo is False and c.reset._enabled is True and calls["Changed"] >= 1  # (rerouted at once)
    _tick(lua, ctl["farmLoopNodesOnly"], False)
    assert st.farmLoopNodesOnly is False and calls["FarmLoopNodesChanged"] >= 1
    _tick(lua, ctl["farmWholeLoop"], False)
    assert st.farmWholeLoop is False and calls["Redraw"] >= 1
    st.size = 333  # (another setting: never reset here)
    st.farmNodeCooldown = True  # (nor the node cooldown, not in this popup)
    st.routeColor = "pink"  # (nor 1.4.9's settings)
    lua.globals().AGPS_CLICK(c.reset)
    for k, v in DEFAULTS.items():
        assert W.Value(k) == v, k
    assert st.size == 333 and st.farmNodeCooldown is True and st.routeColor == "pink"
    assert c.reset._enabled is False and all(ctl[k]._checked for k in KEYS)
    # (set in Options: the popup's box follows)
    st.farmWholeLoop = False
    W.Refresh()
    assert not ctl["farmWholeLoop"]._checked and c.reset._enabled is True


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
    assert str(c.image._tex).endswith("panels1410") and str(c.image._filter) == "LINEAR"


def test_the_buttons_are_the_newer_look():
    # (Kooki3z: "use newer style for buttons": the setup's gold outline, Setup.lua's S.SkinGold; Close only in 1.4.10)
    lua, ns = _start(saved=UPDATING)
    W = ns.WhatsNew
    W.Open()
    f = W.window
    assert f.close.agpsGold and f.content.reset is None
    lua, ns = _start(saved=UPDATING)
    _with_settings(lua)
    ns.WhatsNew.Open()
    f = ns.WhatsNew.window
    assert f.close.agpsGold and f.content.reset.agpsGold
    assert str(f.content.reset.agpsGoldState) == "off"  # (nothing to reset: gray)
    _tick(lua, _controls(f.content)["farmWholeLoop"], False)
    assert str(f.content.reset.agpsGoldState) == "normal"


def test_options_help_s_what_s_new_is_1_4_9_s_and_the_popup_1_4_10_s():
    # (1.4.9: Help's What's new list is 1.4.9's, release.yml wants the tag's, until 1.4.10's release; the What's New
    # popup is 1.4.10's, with its own settings and picture. Help's lines are text only)
    lua, ns = _start(saved=UPDATING)
    O, W = ns.Options, ns.WhatsNew
    assert str(W.VERSION) == "1.4.10"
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
    ns.db.whatsNewSeen = "1.4.10"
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
    assert W.window.content.image._shown and "panels1410" in str(W.window.content.image._tex)
    click(W.window.close)
    assert not W.Shown()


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
def test_the_layout_picture_centered_under_the_line_and_no_gap_under_it(locale):
    # (item 37, Kooki3z's screenshot on 3c85cf49: the picture centered under the line in a gold glow, nothing over the
    # line; 1.4.10 without settings: Close bottom right right under the picture, no empty block's gap)
    from azerothgps.gameharness import start
    lua, ns = start(locale=locale, saved=UPDATING)
    W = ns.WhatsNew
    W.Open()
    f = W.window
    c = f.content
    at = c.imageAt
    glow = W.GLOW[len(W.GLOW)][1]
    assert at.x == 0  # (centered)
    assert -at.y >= 30  # (under the line: nothing over its second line)
    assert len(c.glow) >= 2 and "panels1410" in str(c.image._tex)  # (the gold edge and the glow)
    assert at.w == W.IMAGE_PX[1] <= W.W - 36  # (at its own pixels, inside the window)
    # (the content ends at the picture's glow; the window holds the top, the content and the bottom row: no gap)
    assert c.height == -at.y + at.h + glow
    assert abs(f._h - max(W.H, -f.top + 8 + c.height + 16 + 22 + 14)) < 0.5
    assert f._h - (-f.top + 8 + c.height) <= 16 + 22 + 14 + 0.5
    assert str(f.close._pt[1]) == "BOTTOMRIGHT" and c.reset is None


def test_the_pictures_are_power_of_two_and_shown_at_their_own_pixels():
    # (1.4.10: whatsnewart.py's write_panels, one TGA of exact power-of-two sizes, the picture's pixels in its top left,
    # shown at 1:1 in the popup, never filtered above LINEAR; 1.4.3's center map pictures kept for Options' and the
    # setup's cards; 1.4.9's tattoo pictures gone)
    from pathlib import Path
    from PIL import Image
    from azerothgps import whatsnewart
    from azerothgps.gameharness import start
    lua, ns = start(saved=UPDATING)
    W = ns.WhatsNew
    media = Path(__file__).resolve().parents[2] / "addon" / "AzerothGPS" / "Media" / "WhatsNew"
    assert sorted(p.name for p in media.iterdir()) == ["centerMap.tga", "centerMapArt.tga", "panels1410.tga"]
    assert str(W.IMAGE).replace("\\", "/").endswith("Media/WhatsNew/" + whatsnewart.PANELS_NAME)
    name = f"{whatsnewart.PANELS_NAME}.tga"
    with Image.open(media / name) as im:
        assert im.format == "TGA" and im.mode == "RGBA", name
        assert im.size == (W.IMAGE_CANVAS[1], W.IMAGE_CANVAS[2]) == whatsnewart.CANVAS, name
        assert all(n & (n - 1) == 0 for n in im.size)
        assert (W.IMAGE_PX[1], W.IMAGE_PX[2]) == whatsnewart.PANELS_PX
        assert im.getpixel((W.IMAGE_PX[1] - 1, W.IMAGE_PX[2] - 1))[3] == 255  # (the picture's last pixel)
        assert im.getpixel((0, W.IMAGE_PX[2]))[3] == 0  # (and nothing under it)
    W.Open()
    assert W.window.content.imageAt.w == W.IMAGE_PX[1] and W.window.content.imageAt.h == W.IMAGE_PX[2]


def test_the_1410_panels_fill_the_picture_with_a_dark_gap_between_them():
    # (Kooki3z 2026-12-10: "use more of the screenshot to fill the space give each section a clear divide so it doesn't
    # mesh together in 1 image": three framed cells, a dark gap round each, together the whole picture)
    from azerothgps import whatsnewart as w
    cells = w.panel_cells()
    assert set(cells) == {"quest", "nogo", "saved"} == set(w.PANELS_SHOTS)
    W, H = w.PANELS_PX
    g = w.PANELS_GAP
    assert 2 <= g <= 4
    area = 0
    for key, (x, y, cw, ch) in cells.items():
        assert x >= g and y >= g and x + cw <= W - g and y + ch <= H - g, key
        area += cw * ch
        file, box = w.PANELS_SHOTS[key]
        # (shrunk, never grown: the crop is at least the cell's size each way)
        assert box[2] - box[0] >= cw and box[3] - box[1] >= ch, key
    for a, b in (("quest", "nogo"), ("quest", "saved"), ("nogo", "saved")):  # (never touching: a gap between)
        ax, ay, aw, ah = cells[a]
        bx, by, bw, bh = cells[b]
        assert ax + aw + g <= bx or bx + bw + g <= ax or ay + ah + g <= by or by + bh + g <= ay, (a, b)
    assert area >= 0.9 * W * H  # (the panels fill the picture; only the gaps between)
    # (the No-Go crop's top edge stays under the route's coils at the top of his shot, item 266)
    assert w.PANELS_SHOTS["nogo"][1][1] >= 125
