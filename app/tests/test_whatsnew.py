"""What's New in v1.4.16 (WhatsNew.lua): a popup again (Kooki3z 2026-12-18: "make it a whatsnew question off by default
if the user would rather have ctrl+s do a quick search"): its line and Quick Search's key row (QuickSearchKey.lua: the
Ctrl+S box, off by default, Set Key and Clear; test_quick_search_key.py has the row itself), no picture. Skipped for a
player whose CTRL-S is already Quick Search's. A release without a popup (W.POPUP false, 1.4.11 to 1.4.15) showed
Options > Help instead, where the release's text lines are (O.WHATS_NEW). A first install still gets the setup, never
both.

The popup itself is kept for a release that has one again (W.POPUP, W.LINE, W.IMAGE, W.SETTINGS): those tests put a
popup in with _with_popup, 1.4.3's center map picture standing in for a release's own. As 1.4.10's: a line, a picture
in a gold glow, Close in the setup's gold-outline look, no gap under it without settings; the settings block for a
release that lists them, as 1.4.9's did; before a relog (new files) the relog note stands where the picture goes."""

import pytest

from test_setup import _close, _relog, _start

# (a player who's had the addon a while: the setup seen, no What's New stamp)
UPDATING = 'AzerothGPSDB = { setup = { shown = 1, done = "1.3.14" }, settings = { gps = { size = 400 } }, chars = {} }'
# (a release's settings, as W.SETTINGS lists them: 1.4.11 has none; the block's own test puts these in)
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


# (a release with a popup, as 1.4.10's: its line (any L key), a picture of the right size (1.4.3's center map,
# 512 x 352 in 512 x 512, as whatsnewart.py makes them), before the window is built)
POPUP_IMAGE = "Interface\\AddOns\\AzerothGPS\\Media\\WhatsNew\\centerMap"
POPUP_LINE = "Log out and back in to load the new art."


def _with_popup(lua):
    lua.execute("""
      local W = AGPS_NS.WhatsNew
      W.POPUP = true
      W.LINE = "%s"
      W.IMAGE = "%s"
      W.ROWS = {}
      W.window = nil
    """ % (POPUP_LINE, POPUP_IMAGE.replace("\\", "\\\\")))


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


@pytest.mark.parametrize("older", [None, "1.4.10", "1.4.15"])
def test_a_player_updating_to_1_4_16_gets_the_quick_search_question_once(older):
    # (Kooki3z 2026-12-18: "make it a whatsnew question off by default if the user would rather have ctrl+s do a quick
    # search": the line, the Quick Search key row, its Ctrl+S box off; once, stamped)
    seen = "" if older is None else ', whatsNewSeen = "%s"' % older
    saved = UPDATING.replace("chars = {} }", "chars = {}, volunteerAsked = true, volunteerPicked = true%s }" % seen)
    lua, ns = _start(saved=saved)
    W, S = ns.WhatsNew, ns.Setup
    assert W.VERSION == "1.4.16" and W.POPUP is True and W.IMAGE is None
    assert S.Due() is False and W.Due() is True
    _login(lua, ns)
    assert W.Shown() and ns.db.whatsNewSeen == "1.4.16"
    c = W.window.content
    assert str(c.line._text).startswith("Quick Search opens the map")
    rows = list(c.rows.values())
    assert len(rows) == 1 and str(rows[0].agpsRow) == "quickSearchKey"
    r = rows[0]
    assert str(r.ctrlS.label._text) == "Use Ctrl+S for Quick Search (replaces the game's Toggle Sound key)"
    assert not r.ctrlS.GetChecked(r.ctrlS)  # (off by default)
    assert str(r.set._text) == "Set Key" and str(r.clear._text) == "Clear"
    assert r.set.agpsGold and r.clear.agpsGold
    # (the window holds the line and the row)
    f = W.window
    assert f._h >= -f.top + 8 + c.height + 16 + 22 + 14 - 0.5
    _close(f)
    lua, ns = _relog(lua)
    _login(lua, ns)
    assert not ns.WhatsNew.Shown() and ns.WhatsNew.Due() is False


def test_skipped_when_ctrl_s_is_already_quick_searchs():
    # (Kooki3z's own: CTRL-S on Quick Search already: nothing to ask, no popup, no stamp)
    pre = """
      AGPS_KEYS = { ESCAPE = "TOGGLEGAMEMENU", ["CTRL-S"] = "AZEROTHGPS_SEARCH" }
      GetBindingAction = function(k) return AGPS_KEYS[k] or "" end
      GetBindingKey = function(a) for k, v in pairs(AGPS_KEYS) do if v == a then return k end end return nil end
    """
    saved = UPDATING.replace("chars = {} }", 'chars = {}, volunteerAsked = true, volunteerPicked = true }')
    lua, ns = _start(saved=saved)
    lua.execute(pre)
    W = ns.WhatsNew
    assert W.Skip() is True and W.Due() is False
    _login(lua, ns)
    assert not W.Shown() and ns.db.whatsNewSeen is None
    # (Options > Help's What's New still opens it, the box shown ticked)
    assert W.Open() is True
    r = list(W.window.content.rows.values())[0]
    assert r.ctrlS.GetChecked(r.ctrlS)
    _close(W.window)


def test_1_4_11_has_no_popup_line_or_picture_and_help_shows_the_lines_instead():
    from pathlib import Path
    lua, ns = _start(saved=UPDATING)
    W, O = ns.WhatsNew, ns.Options
    W.POPUP = False  # (a release without a popup, as 1.4.11 to 1.4.15)
    assert W.IMAGE is None and len(W.SETTINGS) == 0
    media = Path(__file__).resolve().parents[2] / "addon" / "AzerothGPS" / "Media" / "WhatsNew"
    assert sorted(p.name for p in media.iterdir()) == ["centerMap.tga", "centerMapArt.tga"]  # (no farm1411, no panels1410)
    locales = Path(__file__).resolve().parents[2] / "addon" / "AzerothGPS" / "Locales"
    for f in locales.glob("*.lua"):
        text = f.read_text(encoding="utf-8")
        assert "New: farming routes" not in text and "New: right-click a quest on the map" not in text, f.name
    lua.execute("""
      AGPS_PAGES = {}
      local O = AGPS_NS.Options
      local show = O.ShowPage
      O.ShowPage = function(title, ...) AGPS_PAGES[#AGPS_PAGES + 1] = title return show(title, ...) end
    """)
    # (Options > Help's What's New button and /agps whatsnew: Options > Help, its What's new lines at the top)
    assert W.Open() is False and not W.Shown() and W.window is None
    assert O.IsShown() and list(lua.eval("AGPS_PAGES").values()) == ["Help"]
    assert ns.db.whatsNewSeen is None  # (no stamp: nothing was shown)
    lua.globals().SlashCmdList.AZEROTHGPS("whatsnew")
    assert not W.Shown() and list(lua.eval("AGPS_PAGES").values()) == ["Help", "Help"]


def test_a_release_with_a_popup_shows_it_once_to_a_player_updating():
    # (the popup kept for a release that has one: once, some seconds after the world is entered; stamped)
    lua, ns = _start(saved=UPDATING.replace("chars = {} }", 'chars = {}, whatsNewSeen = "1.4.10" }'))
    _with_popup(lua)
    W, S = ns.WhatsNew, ns.Setup
    assert S.Due() is False and W.Due() is True
    _login(lua, ns)
    f = W.window
    assert W.Shown()
    assert ns.db.whatsNewSeen == W.VERSION and S.Shown() is False
    assert str(f.close._text) == "Close" and f.content.reset is None  # (no settings: no Reset Defaults)
    assert str(f.content.line._text) == POPUP_LINE
    texts = [str(w._text) for w in lua.eval("AGPS_WIDGETS").values() if w._text]
    assert "What's new in v%s" % W.VERSION in texts
    # (the picture: its own pixels of the canvas, never filtered above LINEAR)
    img = f.content.image
    assert str(img._tex).endswith("centerMap") and str(img._filter) == "LINEAR"
    _close(f)
    lua, ns = _relog(lua)
    _with_popup(lua)
    _login(lua, ns)
    assert not ns.WhatsNew.Shown() and ns.WhatsNew.Due() is False  # (not again)


def test_a_first_install_gets_the_setup_without_a_what_s_new_page_never_both():
    # (1.4.5, item 167, Kooki3z 2026-12-01: "no longer have the whats new at the end but make it a complete options
    # guide")
    lua, ns = _start()
    W, S = ns.WhatsNew, ns.Setup
    assert S.Due() is True and W.Due() is False
    _login(lua, ns)
    assert S.Shown() and not W.Shown()
    assert ns.db.whatsNewSeen == W.VERSION  # (set as the setup opens)
    click = lua.globals().AGPS_CLICK
    f = S.window
    while S.Shown():
        assert "What's new" not in str(f.heading._text) and not f.whatsNew
        click(f.next)
    lua, ns = _relog(lua)
    _login(lua, ns)
    assert not ns.WhatsNew.Shown() and not ns.Setup.Shown()


def test_a_release_with_settings_still_gets_the_block():
    # (the block kept for later releases: 1.4.9's had one; W.SETTINGS lists them)
    lua, ns = _start(saved=UPDATING)
    _with_popup(lua)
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
    _with_popup(lua)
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
    _with_popup(lua)
    W = ns.WhatsNew
    lua.execute("AGPS_KNOWN = false AGPS_NS.GPS.ArtFileKnown = function() return AGPS_KNOWN end")
    W.Open()
    c = W.window.content
    assert not c.image._shown and c.blank._shown and c.wait._shown
    assert str(c.wait._text) == "Log out and back in to load the new art."
    lua.execute("AGPS_KNOWN = true")
    W.Refresh()
    assert c.image._shown and not c.blank._shown and not c.wait._shown
    assert str(c.image._tex).endswith("centerMap") and str(c.image._filter) == "LINEAR"


def test_the_buttons_are_the_newer_look():
    # (Kooki3z: "use newer style for buttons": the setup's gold outline, Setup.lua's S.SkinGold; Close only without settings)
    lua, ns = _start(saved=UPDATING)
    _with_popup(lua)
    W = ns.WhatsNew
    W.Open()
    f = W.window
    assert f.close.agpsGold and f.content.reset is None
    lua, ns = _start(saved=UPDATING)
    _with_popup(lua)
    _with_settings(lua)
    ns.WhatsNew.Open()
    f = ns.WhatsNew.window
    assert f.close.agpsGold and f.content.reset.agpsGold
    assert str(f.content.reset.agpsGoldState) == "off"  # (nothing to reset: gray)
    _tick(lua, _controls(f.content)["farmWholeLoop"], False)
    assert str(f.content.reset.agpsGoldState) == "normal"


def test_options_help_s_what_s_new_is_1_4_17_s_and_the_popup_1_4_16_s():
    # (1.4.17: Help's What's new list is 1.4.17's, as release.yml wants for the tag; the popup stays 1.4.16's Quick Search
    # key, so nobody is asked twice. Help's lines are text only, quests to pick up first)
    lua, ns = _start(saved=UPDATING)
    O, W = ns.Options, ns.WhatsNew
    assert str(W.VERSION) == "1.4.16"
    # (a hotfix, 1.4.17.1, gives Help's list its own number for release.yml; its lines stay 1.4.17's)
    assert str(O.WHATS_NEW_VERSION) in ("1.4.17", "1.4.17.1", "1.4.17.2", "1.4.17.3")
    lines = [str(O.NewsText(x)) for x in O.WHATS_NEW.values()]
    news = " ".join(lines)
    assert lines[0].startswith("- Quest Route can also take you to quests you can pick up")  # (the headline first)
    for want in ("Include quests to pick up", "packs of enemies", "guards", "arrow keeps pointing"):
        assert want in news, want
    assert len(lines) == 4 and all(len(x) <= 130 for x in lines)  # (short: the CHANGELOG has the full list)
    # (1.4.16's lines gone from Help; the Shopping List is on its own branch, no version yet)
    assert "Quest Route menu:" not in news and "Ctrl+S" not in news and "map layers" not in news
    assert "shopping" not in news.lower()
    # (no buttons in 1.4.17's list)
    assert all(type(e) is str for e in O.WHATS_NEW.values())
    # (Help's lines are its own: none of them in a popup)
    _with_popup(lua)
    W.Open()
    texts = [str(w._text) for w in lua.eval("AGPS_WIDGETS").values() if w._text]
    assert not any(t in texts for t in lines)


def test_options_help_and_the_command_open_it_again_and_it_works_in_world_map_mode():
    lua, ns = _start(saved=UPDATING)
    _with_popup(lua)
    W, O = ns.WhatsNew, ns.Options
    ns.db.whatsNewSeen = W.VERSION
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
    assert W.window.content.image._shown and "centerMap" in str(W.window.content.image._tex)
    click(W.window.close)
    assert not W.Shown()


def test_never_in_combat():
    lua, ns = _start(saved=UPDATING)
    _with_popup(lua)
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
    # line; a popup without settings: Close bottom right right under the picture, no empty block's gap)
    from azerothgps.gameharness import start
    lua, ns = start(locale=locale, saved=UPDATING)
    _with_popup(lua)
    W = ns.WhatsNew
    W.Open()
    f = W.window
    c = f.content
    at = c.imageAt
    glow = W.GLOW[len(W.GLOW)][1]
    assert at.x == 0  # (centered)
    assert -at.y >= 30  # (under the line: nothing over its second line)
    assert len(c.glow) >= 2 and "centerMap" in str(c.image._tex)  # (the gold edge and the glow)
    assert at.w == W.IMAGE_PX[1] <= W.W - 36  # (at its own pixels, inside the window)
    # (the content ends at the picture's glow; the window holds the top, the content and the bottom row: no gap)
    assert c.height == -at.y + at.h + glow
    assert abs(f._h - max(W.H, -f.top + 8 + c.height + 16 + 22 + 14)) < 0.5
    assert f._h - (-f.top + 8 + c.height) <= 16 + 22 + 14 + 0.5
    assert str(f.close._pt[1]) == "BOTTOMRIGHT" and c.reset is None


def test_the_pictures_are_power_of_two_and_shown_at_their_own_pixels():
    # (whatsnewart.py's TGAs: exact power-of-two sizes, the picture's pixels in its top left, shown at 1:1 in the popup,
    # never filtered above LINEAR; 1.4.3's center map pictures kept for Options' and the setup's cards, and for a
    # release's popup here; 1.4.9's tattoo pictures and 1.4.10's panels gone, 1.4.11 has none)
    from pathlib import Path
    from PIL import Image
    from azerothgps import whatsnewart
    from azerothgps.gameharness import start
    lua, ns = start(saved=UPDATING)
    _with_popup(lua)
    W = ns.WhatsNew
    media = Path(__file__).resolve().parents[2] / "addon" / "AzerothGPS" / "Media" / "WhatsNew"
    for name in ("centerMap.tga", "centerMapArt.tga"):
        with Image.open(media / name) as im:
            assert im.format == "TGA" and im.mode == "RGBA", name
            assert im.size == (W.IMAGE_CANVAS[1], W.IMAGE_CANVAS[2]) == whatsnewart.CANVAS, name
            assert all(n & (n - 1) == 0 for n in im.size)
            assert (W.IMAGE_PX[1], W.IMAGE_PX[2]) == whatsnewart.PX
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


@pytest.mark.parametrize("faction, spot", [("Horde", (1950.0, -4750.0, 1)), ("Alliance", (-8900.0, 560.0, 0))])
def test_1_4_16_s_search_examples_are_each_found(faction, spot):
    # (Kooki3z 2026-12-18: "add a bullet list of examples for search items to this", "a vendor, a enemy, an anvil,
    # etc": one bullet a kind, the kind then an example in quotes; every example found, by either faction)
    import re
    lua, ns = _start(saved=UPDATING)
    ns.Nav.FUN = False
    ns.CharDB().faction = faction
    lua.execute("AGPS_POS = { %s, %s, %s }" % spot)
    W = ns.WhatsNew
    lines = [str(x) for x in W.ExampleLines().values()]
    assert lines == ['- An NPC by name: "Gazlowe"', '- A vendor, by what they sell: "Refreshing Spring Water"',
                     '- An enemy: "Defias Bandit"', '- An object: "Anvil"', '- A service: "Flight master"',
                     '- A place: "Booty Bay"']

    def found(text, ok):
        res = ns.GPS.SearchPlaces(text, 12)
        hits = [res[i] for i in range(1, len(res) + 1)]
        assert any(ok(e) for e in hits), (text, [(str(e.name), str(e.sub)) for e in hits])

    want = [
        lambda e: str(e.name) == "Gazlowe",
        lambda e: str(e.sub).startswith("Sells Refreshing Spring Water"),
        lambda e: e.mob and str(e.name) == "Defias Bandit",
        lambda e: str(e.name) == "Anvil",
        lambda e: "Flight master" in str(e.sub) or "Master" in str(e.sub),
        lambda e: str(e.name).startswith("Booty Bay"),
    ]
    for line, ok in zip(lines, want):
        found(re.search(r'"(.*)"', line).group(1), ok)


def test_1_4_16_s_page_shows_the_examples_over_options_and_fits_them():
    # (Kooki3z's screenshot: Options showed through the text, the same strata with Options' frames up to level 500; the
    # page over it now, and tall enough for the line, the examples and the key row with Close at the bottom right)
    lua, ns = _start(saved=UPDATING)
    W, O = ns.WhatsNew, ns.Options
    O.Show()
    O.ShowPage("Help")
    lua.globals().AGPS_CLICK(O.whatsNewButton)
    f = W.window
    assert W.Shown()
    rank = {"BACKGROUND": 1, "LOW": 2, "MEDIUM": 3, "HIGH": 4, "DIALOG": 5, "FULLSCREEN": 6, "FULLSCREEN_DIALOG": 7}
    of = lua.eval("AzerothGPSOptions")
    assert rank[str(f.GetFrameStrata(f))] > rank[str(of.GetFrameStrata(of))]
    assert f.bg is not None and f.bg._shown is not False  # (its own solid fill)
    c = f.content
    text = str(c.examples._text)
    assert text.count("\n") == len(W.EXAMPLES) - 1 and str(c.tryHead._text) == "Try typing:"
    # (the row under the examples, the window holding all of it and Close under it)
    r = list(c.rows.values())[0]
    ry = r._pts["TOPLEFT"][5]
    assert -ry >= 8 + 18 + len(W.EXAMPLES) * W.EXAMPLE_LINE_H
    assert c.height >= -ry + r.GetHeight(r)
    assert f._h >= -f.top + 8 + c.height + 16 + 22 + 14 - 0.5
    assert str(f.close._pt[1]) == "BOTTOMRIGHT"
    _close(f)
