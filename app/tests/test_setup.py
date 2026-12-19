"""The first-run setup and the first route's tips (Setup.lua, 1.3.10; Kooki3z: "A one-time popup that lets users choose
cards for major options ... One popup for setup on initial install. Then tutorials would not be a popup, just a dialog
panel message where route directions go, until the player does their first route"; 2026-11-25: "From here on new
install is setup page only and updates are What's New only"): shown once to a first install (a stamp in the saved
settings), never by itself to a player updating (Run Setup Again opens it on their own settings, lit); the minimap's
live preview put back by Skip or closing (or a /reload meanwhile); Finish keeps the picks; no tutorial popup ever (only
Options > Help and /agps tutorial start it); the cards' pictures from Media/Setup or the drawing; the tips in the
route panel's place (on the map and detached) until the first route is done, a first install's only; the cards driven
by a controller."""

import os
import struct

import pytest

UPGRADE = 'AzerothGPSDB = { settings = { gps = { size = 400, iconSize = "large", useWorldMap = true } }, chars = {} }'


def _start(saved=None):
    pytest.importorskip("lupa.lua51")
    from azerothgps.gameharness import start
    lua, ns = start(saved=saved)
    lua.execute("""
      AGPS_PRINTS = {}
      AGPS_NS.Print = function(...) AGPS_PRINTS[#AGPS_PRINTS + 1] = tostring((...)) end
      AGPS_CLICK = function(b) assert(b:GetScript("OnClick"), "nothing to click")(b, "LeftButton") end
      AGPS_AFTER = {}
      C_Timer.After = function(s, fn) AGPS_AFTER[#AGPS_AFTER + 1] = fn end
      function AGPS_SAVED() -- (the saved variables as the game writes them, for the next session)
        local function Lit(v)
          local t = type(v)
          if t == "string" then return string.format("%q", v) end
          if t == "number" then return string.format("%.17g", v) end
          if t ~= "table" then return tostring(v) end
          local out = {}
          for k, x in pairs(v) do out[#out + 1] = "[" .. Lit(k) .. "]=" .. Lit(x) end
          return "{" .. table.concat(out, ",") .. "}"
        end
        return "AzerothGPSDB = " .. Lit(AzerothGPSDB)
      end
    """)
    return lua, ns


def _close(f):
    """The X or Escape: hidden, its OnHide run (as the game does)."""
    f.Hide(f)
    f._scripts.OnHide(f)


def _cards(ns):
    return [b for b in ns.Setup.window.cards.values() if b._shown]


def _redraw(lua, ns):
    lua.execute("AGPS_T = AGPS_T + 1")
    ns.GPS.Update()


def _full(lua, ns, game_minimap=True):
    """1.4.11: on the first page (Choose your setup) Recommended picked and Next: the guide's pages from the minimap page
    on. `game_minimap`: the game's minimap picked back there (Recommended picks the GPS minimap), as a fresh install's."""
    S = ns.Setup
    click = lua.globals().AGPS_CLICK
    assert str(S.pages[S.at].id) == "preset"
    click(_cards(ns)[1])
    click(S.window.next)
    assert str(S.window.heading._text) == "Your minimap"
    if game_minimap:
        click(_cards(ns)[1])
    return S.window


def _full_pages(ns):
    """Recommended picked on the first page (all the guide's pages in the list), staying where it is."""
    S = ns.Setup
    if str(S.pages[1].id) == "preset" and S.PresetValue() != "recommended" or S.preset is None:
        S.PickCard(S.pages[1], "recommended")


# ---------------------------------------------------------------- shown once, to a first install

def test_the_setup_shows_on_a_first_install_once():
    lua, ns = _start()
    S = ns.Setup
    assert ns.db.setup.shown is None and ns.db.tips.due is True and S.Due() is True
    # (some seconds after the world is entered)
    S.OnEnteringWorld()
    assert S.Shown() is False
    lua.eval("AGPS_AFTER[#AGPS_AFTER]")()
    f = S.window
    assert S.Shown() is True and f._shown
    # the popup window style: ns.Window's (the map window's frame and corner logo where the client has the template;
    # test_map_redraw's test_a_popup_window_has_the_map_windows_frame_and_a_small_logo), a popup lifted over the map
    assert lua.eval("AGPS_NS.popups[AzerothGPSSetup] ~= nil") and f.SetWindowTitle is not None
    # (1.4.11: the first page, the choice of two; Recommended lit, every page with it)
    assert [str(b.title._text) for b in _cards(ns)] == ["Minimal", "Recommended"]
    assert [bool(b.lit._shown) for b in _cards(ns)] == [False, True]
    assert str(f.step._text) == "Step 1 of 10" and str(f.heading._text) == "Choose your setup"
    assert [str(b._text) for b in (f.skip, f.back, f.next)] == ["Skip", "Back", "Next"]
    lua.globals().AGPS_CLICK(f.skip)
    assert S.Shown() is False and ns.db.setup.shown == S.VERSION
    S.asked = None
    S.OnEnteringWorld()
    assert S.MaybeShow() is False and S.Shown() is False  # (not again by itself)


def _relog(lua):
    """The game left and entered again: the saved variables written and read by a new session."""
    lua.eval("AGPS_FIRE")("PLAYER_LOGOUT")
    return _start(saved=lua.eval("AGPS_SAVED()"))


@pytest.mark.parametrize("leave", ["finish", "skip"])
def test_a_player_updating_never_gets_it_by_itself_and_run_by_hand_it_shows_their_own_settings(leave):
    # (saved settings from before the setup, no stamp: not shown, 2026-11-25 "updates are What's New only")
    lua, ns = _start(saved=UPGRADE)
    S = ns.Setup
    st = ns.settings.gps
    assert st.size == 400 and st.iconSize == "large" and st.useWorldMap is True  # (their settings kept)
    assert ns.db.tips.due is None  # (no first-route tips for a player who has done routes)
    assert S.Due() is False and ns.db.setup.fresh is None
    # (the volunteers' one-time question answered: with no What's New popup in 1.4.11 a login could ask it, and this is
    # about the setup itself)
    ns.db.volunteerAsked = True
    S.OnEnteringWorld()
    assert lua.eval("#AGPS_AFTER") == 0 and S.MaybeShow() is False and S.window is None
    S.Open()  # (Options > Help's Run Setup Again, /agps setup)
    f = S.window
    assert S.Shown() is True and ns.db.setup.shown == S.VERSION
    _redraw(lua, ns)
    assert S.tipPanel is None or not S.tipPanel._shown
    click = lua.globals().AGPS_CLICK
    # (1.4.11: their settings are neither, on the game's world map already: none lit, nothing changed until a pick)
    assert [bool(b.lit._shown) for b in _cards(ns)] == [False, False] and S.preset is None
    assert st.useWorldMap is True
    _full(lua, ns)
    st.useWorldMap = True  # (Recommended put the map window in; theirs again, to see it lit on its page)
    click(f.next)
    assert str(f.heading._text) == "Where the map opens"
    assert [bool(b.lit._shown) for b in _cards(ns)] == [False, True]  # (lit to what they have)
    click(_cards(ns)[0])
    if leave == "finish":
        click(f.next)
        while S.Shown():  # (1.4.5, item 167: the options guide's pages to its last; no What's New page)
            assert "What's new" not in str(f.heading._text)
            click(f.next)
        assert st.useWorldMap is False
    else:
        click(f.skip)
        assert st.useWorldMap is True  # (theirs, as it was)
    assert S.Shown() is False and ns.db.setup.shown == S.VERSION
    # the next login: not again
    lua, ns = _relog(lua)
    S = ns.Setup
    assert S.Due() is False and ns.settings.gps.useWorldMap is (leave != "finish")
    ns.db.volunteerAsked = True
    S.OnEnteringWorld()
    assert lua.eval("#AGPS_AFTER") == 0 and S.MaybeShow() is False and S.window is None


def test_a_reload_with_the_setup_open_puts_their_settings_back_and_doesnt_show_it_again():
    lua, ns = _start(saved=UPGRADE)
    S = ns.Setup
    S.Open()
    assert S.Shown() is True
    lua.globals().AGPS_CLICK(_cards(ns)[1])  # (Recommended: the GPS minimap, applied at once)
    assert ns.settings.gps.replaceMinimap is True and ns.settings.gps.useWorldMap is False
    lua, ns = _relog(lua)  # (a /reload: no OnHide, no Skip)
    assert ns.settings.gps.replaceMinimap is not True and ns.settings.gps.iconSize == "large"
    assert ns.settings.gps.useWorldMap is True
    assert ns.db.setup.before is None and ns.Setup.Due() is False


def test_a_later_version_of_the_setup_reaches_a_first_install_only():
    lua, ns = _start()
    S = ns.Setup
    S.Open()
    S.Close(True)
    assert S.Due() is False
    S.VERSION = S.VERSION + 1
    assert S.Due() is True
    lua, ns = _start(saved=UPGRADE)
    S = ns.Setup
    S.VERSION = S.VERSION + 1
    assert S.Due() is False  # (a player updating: What's New only)


def test_a_first_install_in_combat_gets_the_setup_when_the_fight_ends():
    lua, ns = _start()
    S = ns.Setup
    lua.execute("AGPS_NS.inCombat = true")
    assert S.MaybeShow() is False and S.waiting is True
    lua.execute("AGPS_NS.inCombat = false")
    S.events._scripts.OnEvent(S.events, "PLAYER_REGEN_ENABLED")
    assert S.Shown() is True
    _close(S.window)


def test_the_arrow_has_no_error_after_the_setup_is_closed():
    # (1.4.13, Kooki3z on a new account: "AzerothGPS direction arrow error: Setup.lua:1126: attempt to index local
    # 'page' (a boolean value)". Closed, S.open is false, not nil: the arrow's A.Placing asks S.OnDirections with no
    # route, and `false ~= nil` let it index the false)
    lua, ns = _start()
    S, A = ns.Setup, ns.Arrow
    assert S.OnDirections() is False and A.Placing() is False  # (never opened)
    assert S.Open() is True
    assert S.OnDirections() is False
    _close(S.window)
    assert S.open is False
    assert S.OnDirections() is False and A.Placing() is False


def test_the_setup_hidden_with_the_whole_ui_stays_open_and_comes_back():
    # (1.4.13, Kooki3z on a new account: no setup, the tips instead. A new character's intro cinematic hides the whole
    # UI (Alt+Z too): the game runs the window's OnHide with the window itself still shown. That closed it as Skip
    # would: the picks put back, stamped seen, never shown again. Now only the window's own hiding closes it)
    lua, ns = _start()
    S = ns.Setup
    enter_world(lua, ns)
    f = S.window
    assert S.Shown() is True
    lua.execute("UIParent:Hide()")
    f._scripts.OnHide(f)  # (the game's, for a parent hidden: the window's own shown flag kept)
    assert S.open is True and f._shown
    lua.execute("UIParent:Show()")
    assert S.Shown() is True and str(S.pages[S.at].id) == "preset"
    assert ns.db.tips.due is True and S.TipsWanted(ns.GPS) is False  # (the tips wait for the setup)
    _close(f)  # (the X or Escape still closes it)
    assert S.Shown() is False and S.open is False


def test_a_first_install_in_a_cinematic_gets_the_setup_when_it_ends():
    # (a new character's intro cinematic, or the whole UI hidden: opened then, the player never saw it)
    lua, ns = _start()
    S = ns.Setup
    lua.execute("AGPS_CINEMATIC = true; InCinematic = function() return AGPS_CINEMATIC end")
    assert S.MaybeShow() is False and S.waiting is True and S.open is not True
    lua.execute("AGPS_CINEMATIC = false")
    S.events._scripts.OnEvent(S.events, "CINEMATIC_STOP")
    assert S.Shown() is True
    _close(S.window)
    # (the UI hidden by Alt+Z: waits for it to show again)
    lua, ns = _start()
    S = ns.Setup
    lua.execute("UIParent:Hide()")
    assert S.MaybeShow() is False and S.waiting is True
    lua.execute("UIParent:Show(); UIParent:GetScript('OnShow')(UIParent)")  # (the game's OnShow, hooked)
    assert S.Shown() is True
    _close(S.window)
    # (a player updating, a new character's cinematic: the volunteers' page alone waits for it too)
    lua, ns = _start(saved=UPGRADE)
    S = ns.Setup
    ns.WhatsNew.POPUP = False  # (a release without a popup of its own: the volunteers' page the login's one)
    lua.execute("AGPS_CINEMATIC = true; InCinematic = function() return AGPS_CINEMATIC end")
    enter_world(lua, ns)
    assert popups(lua) == [] and S.volunteersWaiting is True and not ns.db.volunteerAsked
    lua.execute("AGPS_CINEMATIC = false")
    S.events._scripts.OnEvent(S.events, "CINEMATIC_STOP")
    assert popups(lua) == ["AzerothGPSSetup"] and S.only == "volunteers"
    _close(S.window)


def test_run_setup_again_from_options_and_the_slash_command():
    lua, ns = _start(saved=UPGRADE)
    S, O = ns.Setup, ns.Options
    O.Show()
    assert O.ShowPage("Help") is True
    ws = lua.eval("AGPS_WIDGETS")
    again = next(w for w in ws.values() if w._kind == "Button" and w._text == "Run Setup Again")
    lua.globals().AGPS_CLICK(again)
    assert S.Shown() is True and lua.eval("AzerothGPSOptions._shown") is False  # (Options out of the way)
    _close(S.window)
    assert ns.settings.gps.useWorldMap is True  # (closed: theirs as it was)
    lua.eval("SlashCmdList.AZEROTHGPS")("setup")
    assert S.Shown() is True
    _close(S.window)


# ---------------------------------------------------------------- the live preview and Finish

def test_the_minimap_preview_is_live_and_skip_or_closing_puts_it_back():
    lua, ns = _start()
    S, G = ns.Setup, ns.GPS
    st = ns.settings.gps
    size = st.replaceMinimapSize
    for leave in ("skip", "close"):
        assert S.Open() is True
        f = _full(lua, ns)
        assert st.replaceMinimap is False and G.mmState.on is False
        assert not f.sizes[1]._shown  # (the size row: with the GPS minimap only)
        gps_card, game_card = _cards(ns)
        assert game_card.lit._shown and not gps_card.lit._shown
        lua.globals().AGPS_CLICK(gps_card)
        # applied at once: the GPS map is the minimap now, at the size shown lit
        assert st.replaceMinimap is True and G.mmState.on is True and gps_card.lit._shown
        assert [str(b._text) for b in f.sizes.values()] == ["Small", "Medium", "Large"]
        assert f.sizes[1]._shown and f.sizes[1].lit._shown
        lua.globals().AGPS_CLICK(f.sizes[3])
        assert st.replaceMinimapSize == "large" and f.sizes[3].lit._shown and not f.sizes[1].lit._shown
        lua.globals().AGPS_CLICK(f.next)  # (a pick on another page is put back too)
        lua.globals().AGPS_CLICK(_cards(ns)[1])
        assert st.useWorldMap is True
        if leave == "skip":
            lua.globals().AGPS_CLICK(f.skip)
        else:
            _close(f)
        assert S.Shown() is False
        assert st.replaceMinimap is False and st.replaceMinimapSize == size and st.useWorldMap is False
        assert G.mmState.on is False


def test_finish_keeps_every_pick():
    lua, ns = _start()
    S, G = ns.Setup, ns.GPS
    st = ns.settings.gps
    S.Open()
    f = S.window
    click = lua.globals().AGPS_CLICK
    assert str(f.back._text) == "Back" and f.back._enabled is False
    _full(lua, ns, game_minimap=False)
    click(_cards(ns)[0])
    click(f.sizes[2])
    click(f.next)
    assert str(f.heading._text) == "Where the map opens" and f.back._enabled is True
    assert [str(b.title._text) for b in _cards(ns)] == ["GPS map window", "In the world map"]
    click(_cards(ns)[1])
    # (two pages since 2026-11-19: the route directions and icon size pages taken out; What's New the third, item 34)
    assert str(f.next._text) == "Next" and str(f.step._text) == "Step 3 of 10"
    click(f.back)
    assert str(f.heading._text) == "Your minimap" and _cards(ns)[0].lit._shown  # (Back shows what's picked)
    assert f.sizes[2].lit._shown
    click(f.next)
    assert _cards(ns)[1].lit._shown
    for _ in range(7):  # (1.4.11: the Quest Route page taken out; 1.4.6: the volunteers page too; 1.4.5, items 167/172/180: the options guide's pages, the last "change all of this in Options")
        click(f.next)
    assert str(f.next._text) == "Done" and str(f.step._text) == "Step 10 of 10" and not _cards(ns)  # (item 64: Done)
    assert f.finalText._shown and "Options" in str(f.finalText._text)
    click(f.next)  # Finish
    assert S.Shown() is False and ns.db.setup.shown == S.VERSION and ns.db.setup.done
    assert (st.replaceMinimap, st.replaceMinimapSize, st.useWorldMap) == (True, "medium", True)
    assert G.mmState.on is True
    assert [str(p.id) for p in S.PAGES.values()] == ["preset", "minimap", "map", "directions", "centerMap", "swimming", "jumping",
                                                     "guides", "performance", "volunteers", "done"]
    assert "Setup done." in str(lua.eval("AGPS_PRINTS[#AGPS_PRINTS]"))


def test_a_disabled_card_cant_be_picked():
    # (the world map with the game's controller UI on: as Options' own, gray)
    lua, ns = _start()
    S = ns.Setup
    lua.execute("AGPS_NS.GPS.ControllerUI = function() return true end")
    S.Open()
    _full(lua, ns)
    S.Go(1)
    world = _cards(ns)[1]
    assert world.agpsOn is False
    lua.globals().AGPS_CLICK(world)
    assert ns.settings.gps.useWorldMap is False
    _close(S.window)


# ---------------------------------------------------------------- the tips, in the route panel's place

def _start_set_up():
    """A first install whose setup was opened and skipped: the tips' turn (1.4.14: never before the setup)."""
    lua, ns = _start()
    assert ns.Setup.Open() is True
    _close(ns.Setup.window)
    return lua, ns


def test_a_first_install_sees_the_setup_first_and_the_tips_after():
    # (1.4.14, Kooki3z: a new player sees only the setup first, the tips after. The tips showed on the map in the
    # seconds before the setup opened, and through its wait for the intro cinematic, then hid under it and came back)
    for finish in (False, True):
        lua, ns = _start()
        S, G = ns.Setup, ns.GPS
        assert ns.db.tips.due is True and S.Due() is True
        _redraw(lua, ns)  # (before the setup opens: the map up, no route)
        assert S.TipsWanted(G) is False and not (S.tipPanel and S.tipPanel._shown)
        lua.execute("AGPS_CINEMATIC = true; InCinematic = function() return AGPS_CINEMATIC end")
        assert S.MaybeShow() is False and S.waiting is True
        _redraw(lua, ns)  # (the setup waiting out the cinematic)
        assert S.TipsWanted(G) is False and not (S.tipPanel and S.tipPanel._shown)
        lua.execute("AGPS_CINEMATIC = false")
        S.events._scripts.OnEvent(S.events, "CINEMATIC_STOP")
        assert S.Shown() is True
        _redraw(lua, ns)
        assert S.TipsWanted(G) is False
        if finish:  # (Recommended, the game's minimap kept: the map shows as a map, where the tips go)
            _full(lua, ns)
            while S.open:
                lua.globals().AGPS_CLICK(S.window.next)
        else:
            lua.globals().AGPS_CLICK(S.window.skip)
        assert S.Shown() is False and S.Due() is False
        _redraw(lua, ns)  # (after Skip or Done: the tips)
        assert S.TipsWanted(G) is True and S.tipPanel._shown
        assert str(S.tipPanel.head._text) == "Tip 1 of 5: Place a stop"


def test_the_tips_show_where_the_route_goes_until_the_first_route_is_done():
    lua, ns = _start_set_up()
    S, G, N = ns.Setup, ns.GPS, ns.Nav
    _redraw(lua, ns)
    p = S.tipPanel
    assert p is not None and p._shown and not G.navPanel._shown
    same = lua.eval("function(a, b) return a == b end")
    assert same(p.GetParent(p), G.navPanel.GetParent(G.navPanel))  # (on the map, where the route panel goes)
    assert str(p.head._text) == "Tip 1 of 5: Place a stop"
    assert str(p.text._text) == "Double-click anywhere on the map to place a stop."
    assert [str(b._text) for b in (p.next, p.hide)] == ["Next", "Hide Tips"]
    lua.globals().AGPS_CLICK(p.next)
    assert str(p.head._text) == "Tip 2 of 5: Start the route" and ns.db.tips.at == 2
    # a route: the panel shows it, the tip makes way
    N.SetDestination(2304.0, 293.0, 0, "Somewhere")
    _redraw(lua, ns)
    assert G.navPanel._shown and not p._shown
    # the route done (its last stop reached): no more tips, ever
    N.TellArrived(lua.eval("{ x = 2304, y = 293, cont = 0, name = 'Somewhere' }"), True)
    N.Clear()
    _redraw(lua, ns)
    assert ns.db.tips.due is None and not p._shown and S.TipsOn() is False


def test_the_tips_follow_a_detached_route_panel_and_hide_with_the_map():
    lua, ns = _start_set_up()
    S, G = ns.Setup, ns.GPS
    ns.settings.gps.navPanelDetached = True
    G.ApplySettings()
    _redraw(lua, ns)
    p = S.tipPanel
    assert G.navDetached is True and p._shown
    same = lua.eval("function(a, b) return a == b end")
    assert same(p.GetParent(p), G.navPanel.GetParent(G.navPanel)) and same(p.GetParent(p), lua.eval("UIParent"))
    # the map closed: the detached tip with it
    lua.execute("AzerothGPSFrame:Hide()")
    p._scripts.OnUpdate(p, 0.1)
    assert not p._shown
    # the minimap square: no tips on it
    lua.execute("AzerothGPSFrame:Show()")
    lua.execute("AGPS_NS.GPS.MinimapMode = function() return true end")
    assert S.TipsWanted(G) is False


def test_the_tip_buttons_sit_above_the_tip_panel_so_they_take_clicks():
    # (1.3.10, a player: "Hide Tips" and "Next" weren't clickable, on the map and detached. The buttons were made while
    # the panel was on UIParent and kept that low level when it was raised; the panel's own mouse took their clicks.)
    for detached in (False, True):
        lua, ns = _start_set_up()
        S, G = ns.Setup, ns.GPS
        if detached:
            ns.settings.gps.navPanelDetached = True
            G.ApplySettings()
        _redraw(lua, ns)
        p = S.tipPanel
        assert p._shown
        for b in (p.next, p.hide):  # (the levels set: the stand-in's GetFrameLevel is always 5)
            assert b._level is not None and b._level > p._level, (detached, b._level, p._level)


def test_got_it_on_the_last_tip_and_hide_tips_stop_them():
    lua, ns = _start_set_up()
    S = ns.Setup
    _redraw(lua, ns)
    p = S.tipPanel
    for i in range(1, 5):
        assert str(p.next._text) == "Next"
        lua.globals().AGPS_CLICK(p.next)
    assert str(p.head._text).startswith("Tip 5 of 5") and str(p.next._text) == "Got It"
    lua.globals().AGPS_CLICK(p.next)
    assert ns.db.tips.due is None and not p._shown
    lua, ns = _start_set_up()
    _redraw(lua, ns)
    p = ns.Setup.tipPanel
    lua.globals().AGPS_CLICK(p.hide)
    _redraw(lua, ns)
    assert ns.db.tips.due is None and not p._shown


# ---------------------------------------------------------------- the popups at login (Kooki3z, 2026-11-25)

def popups(lua):
    """The names of our popup windows showing (ns.Window, ns.Ask)."""
    names = lua.eval("""(function()
      local out = {}
      for f in pairs(AGPS_NS.popups) do
        if f:IsShown() then out[#out + 1] = tostring(f.GetName and f:GetName() or "?") end
      end
      return table.concat(out, ",")
    end)()""")
    return sorted(n for n in str(names).split(",") if n)


def enter_world(lua, ns):
    """PLAYER_ENTERING_WORLD as Core.lua passes it on, then every timer it started run out."""
    ns.Setup.asked, ns.WhatsNew.asked = None, None
    lua.execute("AGPS_AFTER = {}")
    lua.eval("AGPS_FIRE")("PLAYER_ENTERING_WORLD", True, False)
    for _ in range(5):
        fns = list(lua.eval("AGPS_AFTER").values())
        lua.execute("AGPS_AFTER = {}")
        for fn in fns:
            fn()


def test_a_first_install_gets_the_setup_alone_and_never_a_tutorial_offer():
    lua, ns = _start()
    T, S, W = ns.Tutorial, ns.Setup, ns.WhatsNew
    assert T.MaybePrompt is None and T.OnEnteringWorld is None and T.prompt is None  # (the offer's code gone)
    enter_world(lua, ns)
    assert S.Shown() is True and W.Shown() is False and T.run is None
    assert popups(lua) == ["AzerothGPSSetup"]
    _close(S.window)
    enter_world(lua, ns)  # (anything that waited for it: nothing)
    assert popups(lua) == [] and T.run is None and W.Shown() is False
    # the next login: nothing at all
    lua, ns = _relog(lua)
    enter_world(lua, ns)
    assert popups(lua) == [] and ns.Tutorial.run is None
    # (still there to play: Options > Help and /agps tutorial)
    assert "tutorial" in [str(e.id) for e in ns.Options.helpSections.values()]


@pytest.mark.parametrize("saved", [
    UPGRADE,  # (from before the setup)
    # (after it, the tutorial's 1.2.0 sections offered before 1.4.0 added one: the old offer's fields, unread)
    'AzerothGPSDB = { setup = { shown = 1, done = "1.3.14" }, tutorial = { seen = {}, ask = true, declined = 0, '
    'offered = "1.2.0", askedFor = "1.2.0" }, settings = { gps = {} }, chars = {} }',
])
def test_a_player_updating_to_1_4_11_gets_no_whats_new_and_at_most_the_volunteers_page(saved):
    # (1.4.11, Kooki3z 2026-12-12: "no What's New panel this time": an update brings no popup of its own, so the login's
    # one popup is the volunteers' page alone, once ever (1.4.6, item 194), and never the setup or the tutorial)
    lua, ns = _start(saved=saved)
    T, S, W = ns.Tutorial, ns.Setup, ns.WhatsNew
    W.POPUP = False  # (a release without a popup of its own, as 1.4.11 to 1.4.15; 1.4.16's: test_whatsnew.py)
    assert W.Due() is False
    enter_world(lua, ns)
    assert W.Shown() is False and T.run is None
    assert popups(lua) == ["AzerothGPSSetup"] and S.only == "volunteers"
    assert [str(p.id) for p in S.Pages().values()] == ["volunteers", "done"]
    # (1.4.7.1, opt-in: Neither until the player picks; nothing picked on the page)
    assert ns.settings.gps.volunteerRole == "none" and ns.db.volunteerAsked is True
    S.Close(True)
    assert S.only is None and [str(p.id) for p in S.Pages().values()][-2:] == ["volunteers", "done"]
    enter_world(lua, ns)
    assert popups(lua) == [] and T.run is None
    lua, ns = _relog(lua)
    ns.WhatsNew.POPUP = False
    enter_world(lua, ns)
    assert popups(lua) == [] and ns.Tutorial.run is None and not ns.WhatsNew.Shown()


# ---------------------------------------------------------------- the cards' pictures

def test_a_card_shows_its_picture_file_and_the_drawing_without_one():
    lua, ns = _start()
    S = ns.Setup
    assert not any(S.ImageKnown(a) for a in S.ART.keys())  # (no files in the harness: the drawings)
    lua.execute("""
      local S = AGPS_NS.Setup
      AGPS_DRAWN = {}
      for name, fn in pairs(S.ART) do S.ART[name] = function(a) AGPS_DRAWN[name] = true return fn(a) end end
    """)
    S.Open()
    assert _cards(ns)[0].art.image is None  # (the first page's, 1.4.11: no files yet, their drawings)
    assert lua.eval("AGPS_DRAWN.presetMinimal and AGPS_DRAWN.presetRecommended")
    _full(lua, ns)
    assert _cards(ns)[0].art.image is None and lua.eval("AGPS_DRAWN.gpsMinimap and AGPS_DRAWN.gameMinimap")
    _close(S.window)
    lua.execute("AGPS_DRAWN = {}")
    # a file the client has: shown pixel for pixel, cropped from its power-of-two canvas, filtered no higher than LINEAR
    # (as at a new session's first open: the files are read at login, the cards made then)
    lua.execute("""
      local S = AGPS_NS.Setup
      S.imageKnown.gpsMinimap = true
      for _, b in ipairs(S.window.cards) do b.drawn = nil end
    """)
    S.Open()
    _full(lua, ns)
    a = _cards(ns)[0].art
    img = a.image
    assert img is not None and str(img._tex).endswith("Media\\Setup\\gpsMinimap")
    assert [float(c) for c in img._coords.values()] == [0, 300 / 512, 0, 180 / 256]
    assert img._filter in (None, "LINEAR")
    # (cut out with a glow: the card's own background behind it, no screen box; the drawings keep theirs)
    assert a.screen is not None and not a.screen._shown and _cards(ns)[1].art.screen._shown
    w, h = a._w, a._h
    assert (round(w * S.REF_PPU), round(h * S.REF_PPU)) == (300, 180)
    assert _cards(ns)[1].art.image is None  # (the game's minimap: no file, its drawing)
    assert lua.eval("AGPS_DRAWN.gameMinimap and not AGPS_DRAWN.gpsMinimap")
    _close(S.window)


def test_every_setup_picture_file_is_a_cards_and_exactly_its_size():
    # (Media/Setup/<art>.tga: a card's art name, its picture S.IMAGE_PX big in the top left of a power-of-two canvas,
    # the rest clear; every card has one since 2026-11-19, Kooki3z's screenshots, `agps setup-art`)
    lua, ns = _start()
    S = ns.Setup
    sizes = {}
    for p in S.PAGES.values():
        n = len(list(p.cards.values()))
        for c in p.cards.values():
            if c.art is not None:  # (a page with no pictures: noArt, 1.4.11)
                sizes[str(c.art)] = tuple(S.IMAGE_PX[n].values())
    here = os.path.dirname(os.path.abspath(__file__))
    media = os.path.join(here, "..", "..", "addon", "AzerothGPS", "Media", "Setup")
    files = os.listdir(media) if os.path.isdir(media) else []
    for name in files:
        art, ext = os.path.splitext(name)
        assert art in sizes and ext.lower() in (".tga", ".blp"), name
        if ext.lower() == ".tga":
            with open(os.path.join(media, name), "rb") as fh:
                w, h = struct.unpack("<HH", fh.read(18)[12:16])
            pw, ph = sizes[art]
            assert w >= pw and h >= ph and w & (w - 1) == 0 and h & (h - 1) == 0, name
            from PIL import Image
            with Image.open(os.path.join(media, name)) as im:
                im = im.convert("RGBA")
                # (the picture the right way up in the top left, the rest of the canvas clear; cut out, with alpha)
                assert im.getpixel((pw // 2, ph // 2))[3] == 255, name
                assert im.crop((pw, 0, w, h)).getchannel("A").getextrema()[1] == 0, name
                assert im.crop((0, ph, w, h)).getchannel("A").getextrema()[1] == 0, name
                assert im.getpixel((0, 0))[3] < 255 and im.getpixel((pw - 1, ph - 1))[3] < 255, name
    # (the first two pages' cards have theirs; the options guide's, item 167, the plain box until Kooki3z's screenshots
    # are in: worker-status.md's shot list)
    assert {"gpsMinimap", "gameMinimap", "window", "worldMap"} <= {os.path.splitext(n)[0] for n in files}


# ---------------------------------------------------------------- the controller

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
    return true
  end
"""


def _pad(lua, used=True):
    """A controller connected (PAD); `used`: its input seen (the game's GAME_PAD_ACTIVE_CHANGED), as a player on it."""
    lua.execute(PAD)
    if used:
        _pad_event(lua, "GAME_PAD_ACTIVE_CHANGED", "true")


def _pad_event(lua, event, arg="nil"):
    lua.execute(f"AzerothGPSPadOwner._scripts.OnEvent(AzerothGPSPadOwner, '{event}', {arg})")


def test_the_cards_are_picked_with_a_controller():
    lua, ns = _start()
    _pad(lua)
    S = ns.Setup
    st = ns.settings.gps
    press = lua.eval("AGPS_PRESS")
    same = lua.eval("function(a, b) return a == b end")
    S.Open()
    f = S.window
    binds = {str(k): str(v.button) for k, v in lua.eval("AGPS_BINDS").items()}
    assert binds["PAD1"] == "AzerothGPSSetupPad_PAD1" and binds["PADDRIGHT"] == "AzerothGPSSetupPad_PADDRIGHT"
    assert ns.Pad.bound is False  # (the map's own off meanwhile)
    # (1.4.11: the first page's choice, the focus on Recommended, lit)
    assert str(f.step._text) == "Step 1 of 10" and str(f.heading._text) == "Choose your setup"
    assert same(S.focus, _cards(ns)[1]) and f.focus._shown
    press("PADDLEFT")
    assert same(S.focus, _cards(ns)[0])
    press("PADDRIGHT")
    press("PAD1")
    assert S.preset == "recommended" and _cards(ns)[1].lit._shown
    # (no controller page: item 172, "there is no harm in having controller support on")
    assert str(f.step._text) == "Step 1 of 10"
    assert st.replaceMinimap is True and ns.GPS.mmState.on is True  # (Recommended: the GPS minimap)
    press("PADDDOWN")
    assert same(S.focus, f.next)
    press("PAD1")
    assert str(f.heading._text) == "Your minimap"
    assert same(S.focus, _cards(ns)[0]) and f.focus._shown  # (the card picked: the GPS minimap)
    press("PADDRIGHT")
    assert same(S.focus, _cards(ns)[1])
    press("PADDLEFT")
    press("PAD1")
    assert st.replaceMinimap is True and ns.GPS.mmState.on is True
    press("PADDDOWN")
    assert same(S.focus, f.sizes[1])
    press("PADDRIGHT")
    press("PAD1")
    assert st.replaceMinimapSize == "medium"
    press("PADDDOWN")  # (the GPS minimap's follow-up row, item 167: the logo button)
    assert same(S.focus, f.rows[1].buttons[1])
    press("PADDRIGHT")
    press("PAD1")
    assert st.replaceMinimapLogo is False
    press("PADDDOWN")
    assert same(S.focus, f.next)
    press("PAD1")
    assert str(f.heading._text) == "Where the map opens"
    press("PAD2")  # B: back a page
    assert str(f.heading._text) == "Your minimap"
    press("PADRSHOULDER")
    assert str(f.heading._text) == "Where the map opens"
    press("PADDRIGHT")  # (from the map window, lit as it opened)
    press("PAD1")
    assert st.useWorldMap is True and S.padBound is True
    for _ in range(8):  # (1.4.11: the Quest Route page taken out; the guide's other seven pages, the volunteers' with them since 1.4.6, then Finish)
        press("PADRSHOULDER")
    assert S.Shown() is False and st.useWorldMap is True and st.replaceMinimap is True
    assert not any(str(v.button).startswith("AzerothGPSSetupPad_") for v in lua.eval("AGPS_BINDS").values())


def test_the_controller_is_let_go_before_combat_and_b_on_the_first_page_closes():
    lua, ns = _start()
    _pad(lua)
    S = ns.Setup
    S.Open()
    assert S.padBound is True
    ns.Pad.Clear()  # (PLAYER_REGEN_DISABLED: before the lockdown)
    assert S.padBound is False and not list(lua.eval("AGPS_BINDS").values())
    S.PadApply()
    assert S.padBound is True
    lua.eval("AGPS_PRESS")("PAD2")
    assert S.Shown() is False and S.padBound is False


# The controller's hints ("D-pad: Move   A: Pick   B: Back"), its focus box and its A / B only with a controller detected
# (Kooki3z 2026-12-03, the setup showing them with no controller in use; as the map's own pad hints): a device there and
# its input seen, the mouse not used since (Pad.Detected). A client reporting a device with none in use: none of them.
HINT = "D-pad: Move   A: Pick   B: Back"


def test_a_device_reported_with_no_controller_in_use_shows_no_controller_hints():
    lua, ns = _start()
    _pad(lua, used=False)
    S = ns.Setup
    S.Open()
    assert str(S.window.hint._text) == "" and S.padBound is False
    assert not S.window.focus._shown
    assert not any(str(v.button).startswith("AzerothGPSSetupPad_") for v in lua.eval("AGPS_BINDS").values())


def test_the_controller_s_hints_follow_the_input_live():
    lua, ns = _start()
    _pad(lua, used=False)
    S = ns.Setup
    S.Open()
    assert str(S.window.hint._text) == ""
    _pad_event(lua, "GAME_PAD_ACTIVE_CHANGED", "true")  # (the controller picked up)
    assert S.padBound is True and str(S.window.hint._text) == HINT
    assert str(lua.eval("AGPS_BINDS.PAD1.button")) == "AzerothGPSSetupPad_PAD1"
    _pad_event(lua, "GLOBAL_MOUSE_DOWN")  # (the mouse used)
    assert S.padBound is False and str(S.window.hint._text) == ""
    assert not list(lua.eval("AGPS_BINDS").values()) and ns.Pad.bound is False  # (none: the map's not while it shows)
    _pad_event(lua, "GAME_PAD_ACTIVE_CHANGED", "true")
    assert S.padBound is True
    _pad_event(lua, "GAME_PAD_DISCONNECTED")
    assert S.padBound is False and str(S.window.hint._text) == ""


def test_a_button_pressed_on_the_pad_counts_as_the_controller_in_use():
    # (a press the game kept, no event of its own: read from the pad's state, Pad.DetectPoll, as a button goes down)
    lua, ns = _start()
    _pad(lua, used=False)
    lua.execute("C_GamePad.ButtonIndexToBinding = function(i) return i == 0 and 'PAD1' or nil end")
    S = ns.Setup
    S.Open()
    ns.Pad.DetectPoll()
    assert S.padBound is False
    lua.execute("C_GamePad.GetDeviceMappedState = function() return { labelStyle = 'Letters', sticks = {}, buttons = { true } } end")
    ns.Pad.DetectPoll()
    assert ns.Pad.used is True and S.padBound is True and str(S.window.hint._text) == HINT


# ---------------------------------------------------------------- 1.4.5, item 167: the options guide

def _page(lua, ns, pid):
    S = ns.Setup
    _full_pages(ns)  # (1.4.11: the guide's pages with Recommended picked)
    i = next(n for n, p in enumerate(S.pages.values(), 1) if str(p.id) == pid)
    S.ShowPage(i)
    return S.window


def _rows(f):
    return [r for r in f.rows.values() if r._shown]


def _guide(lua):
    # (a leveling guide loaded: RestedXP's, as its addon there)
    lua.execute("AGPS_NS.RestedXP.Available = function() return true end")


def test_the_minimap_s_follow_up_switches_with_the_pick():
    # (Kooki3z 2026-12-01, item 171: "the minimap choice, and right below it the follow-up that fits the pick")
    lua, ns = _start()
    S = ns.Setup
    st = ns.settings.gps
    click = lua.globals().AGPS_CLICK
    S.Open()
    f = _full(lua, ns)
    for pick, label, key in ((0, "Logo button", "replaceMinimapLogo"), (1, "Route on your minimap", "minimapRoute"),
                             (0, "Logo button", "replaceMinimapLogo")):
        click(_cards(ns)[pick])
        rows = _rows(f)
        assert [str(r.label._text) for r in rows] == [label], pick
        on, off = rows[0].buttons[1], rows[0].buttons[2]
        assert on.lit._shown and not off.lit._shown  # (on by default, both)
        click(off)
        assert st[key] is False and off.lit._shown and not on.lit._shown
        click(on)
        assert st[key] is True
    # (the rows under the size row, the window grown for them, nothing over the buttons)
    assert rows[0]._pt[5] < f.sizeLabel._pt[5]
    S.Close(False)


def test_every_page_s_choice_sets_its_option():
    lua, ns = _start()
    _guide(lua)
    lua.execute(PAD)
    S = ns.Setup
    st = ns.settings.gps
    click = lua.globals().AGPS_CLICK
    S.Open()
    _full_pages(ns)
    ids = [str(p.id) for p in S.pages.values()]
    assert ids == ["preset", "minimap", "map", "directions", "centerMap", "swimming", "jumping", "guides",
                   "performance", "volunteers", "done"]
    f = _page(lua, ns, "directions")
    for i, want in enumerate(((True, True, True), (True, True, False), (True, False, True), (False, None, None))):
        click(_cards(ns)[i])
        got = (st.arrow, st.arrowShown, st.dirShown)
        assert got[0] == want[0] and (want[1] is None or got[1:] == want[1:]), i
        assert _cards(ns)[i].lit._shown
        # (the arrow style row only with an arrow; the move-them line and the Lock buttons with either shown)
        labels = [str(r.label._text) for r in _rows(f)]
        assert ("Arrow style" in labels) == (i < 2) and (len(labels) > 0) == (i < 3), (i, labels)
    click(_cards(ns)[1])
    click(_rows(f)[0].buttons[2])
    assert st.arrowStyle == "classic"
    f = _page(lua, ns, "centerMap")
    pn = f.panels.centerMap
    assert not _cards(ns)
    pn.tap._checked = True
    click(pn.tap)
    assert st.centerMapToggle is True
    _page(lua, ns, "swimming")
    click(_cards(ns)[1])
    assert st.allowSwim is False
    f = _page(lua, ns, "jumping")
    expert = _rows(f)[0]
    assert "just before you land" in str(_rows(f)[1].label._text)  # (item 190: what it does)
    click(expert.buttons[2])
    assert st.expertJumper is True
    click(_cards(ns)[1])
    assert st.useClassSpells is False and not _rows(f)  # (Expert jumper only with spell jumps on)
    _page(lua, ns, "guides")
    assert _cards(ns)[1].lit._shown and not _cards(ns)[0].lit._shown  # (a guide is never on by itself since 1.4.5)
    assert ns.CharDB().rxpFollow is None and ns.RestedXP.On() is False
    click(_cards(ns)[0])
    assert ns.CharDB().rxpFollow is True and ns.RestedXP.On() is True
    click(_cards(ns)[1])
    assert ns.CharDB().rxpFollow is False and ns.RestedXP.On() is False
    _page(lua, ns, "performance")
    click(_cards(ns)[1])
    assert st.hz == S.LOW_HZ and _cards(ns)[1].lit._shown
    click(_cards(ns)[0])
    assert st.hz == 20
    S.Close(True)


def test_skip_puts_back_every_page_s_settings():
    lua, ns = _start()
    _guide(lua)
    lua.execute(PAD)
    S = ns.Setup
    st = ns.settings.gps
    click = lua.globals().AGPS_CLICK
    keys = [str(k) for k in S.KEYS.values()] + ["hz"]
    S.Open()
    was = {k: st[k] for k in keys}
    char = {str(k): ns.CharDB()[k] for k in S.CHAR_KEYS.values()}
    f = _full(lua, ns, game_minimap=False)
    while str(S.pages[S.at].id) != "done":
        for b in _cards(ns):
            if b.agpsOn is not False and not b.lit._shown:
                click(b)
                break
        for r in _rows(f):
            for b in r.buttons.values():
                if b._shown and not b.lit._shown:
                    click(b)
                    break
        click(f.next)
    assert any(st[k] != was[k] for k in keys) and ns.CharDB().rxpFollow is True
    click(f.skip)
    assert {k: st[k] for k in keys} == was
    assert {str(k): ns.CharDB()[k] for k in S.CHAR_KEYS.values()} == char


def test_no_what_s_new_page_no_controller_page_and_the_guide_page_only_with_one():
    lua, ns = _start()
    S = ns.Setup
    S.Open()
    _full_pages(ns)
    ids = [str(p.id) for p in S.pages.values()]
    assert ids == ["preset", "minimap", "map", "directions", "centerMap", "swimming", "jumping", "performance",
                   "volunteers", "done"]
    assert not any("What's new" in str(p.title) for p in S.PAGES.values())
    assert not any(p.whatsNew for p in S.PAGES.values())
    S.Close(False)


# ---------------------------------------------------------------- 1.4.5, item 172: the live pages

def _go(S, pid):
    if str(S.pages[1].id) == "preset" and S.preset != "recommended":  # (1.4.11: the guide's pages, Recommended)
        S.PickCard(S.pages[1], "recommended")
    i = next(n for n, p in enumerate(S.pages.values(), 1) if str(p.id) == pid)
    S.ShowPage(i)
    return S.window


def test_the_directions_page_is_live_with_an_example_route_and_unlocked_while_there():
    lua, ns = _start()
    S, N = ns.Setup, ns.Nav
    st = ns.settings.gps
    click = lua.globals().AGPS_CLICK
    lua.execute("""AGPS_NS.GPS.QuickFindNearest = function(kind)
      if kind == "flight master" then return { x = -4000, y = -2000, cont = 1, name = "Example Flight Master" } end
    end""")
    S.Open()
    assert len(N.stops) == 0
    f = _go(S, "directions")
    # (no route: one to the nearest flight master, the arrow and directions unlocked, shown with no route too)
    assert len(N.stops) == 1 and str(N.stops[1].name) == "Example Flight Master"
    assert st.arrowLocked is False and st.dirLocked is False and ns.Arrow.Placing()
    # (a pick is applied at once: no Finish needed)
    click(_cards(ns)[1])
    assert st.arrowShown is True and st.dirShown is False
    click(_cards(ns)[0])
    rows = _rows(f)
    assert "Move them now" in str(rows[-2].label._text)
    lock_arrow, lock_dir = rows[-1].buttons[1], rows[-1].buttons[2]
    assert str(lock_arrow._text) == "Lock Arrow" and str(lock_dir._text) == "Lock Directions"
    click(lock_arrow)
    assert st.arrowLocked is True and st.dirLocked is False
    # (item 189: a toggle, "Unlock Arrow" once locked, the primary look; again: unlocked)
    assert str(lock_arrow._text) == "Unlock Arrow" and str(lock_arrow.agpsGoldState) == "primary"
    click(lock_arrow)
    assert st.arrowLocked is False and str(lock_arrow._text) == "Lock Arrow"
    click(lock_dir)
    assert st.dirLocked is True and str(lock_dir._text) == "Unlock Directions"
    click(lock_dir)
    assert st.dirLocked is False and str(lock_dir._text) == "Lock Directions"
    click(lock_arrow)
    click(lock_dir)
    assert "Locked" in str(_rows(f)[-2].label._text)
    click(lock_dir)  # (the arrow locked, the directions not: as the next lines expect)
    assert st.arrowLocked is True and st.dirLocked is False
    # (the arrow alone: Lock Directions gray)
    click(_cards(ns)[1])
    assert _rows(f)[-1].buttons[2].agpsOn is False
    # leaving the page: both locked, the example route gone
    click(f.next)
    assert st.arrowLocked is True and st.dirLocked is True and len(N.stops) == 0 and not ns.Arrow.Placing()
    S.Close(False)


def test_the_directions_page_keeps_a_route_the_player_had():
    lua, ns = _start()
    S, N = ns.Setup, ns.Nav
    N.SetStops(lua.eval('{ { x = -4100, y = -2100, cont = 1, name = "Mine" } }'), False, True)
    S.Open()
    _go(S, "directions")
    assert len(N.stops) == 1 and str(N.stops[1].name) == "Mine"
    S.Close(True)
    assert len(N.stops) == 1 and str(N.stops[1].name) == "Mine"
    assert ns.settings.gps.arrowLocked is True  # (closed on the page: locked as leaving it)


def test_the_center_map_page_sets_it_up_and_shows_it_while_there():
    lua, ns = _start()
    S = ns.Setup
    st = ns.settings.gps
    click = lua.globals().AGPS_CLICK
    S.Open()
    was_keep = st.centerMapKeep
    f = _go(S, "centerMap")
    pn = f.panels.centerMap
    assert st.centerMapKeep is True  # (shown while on this page)
    assert not _cards(ns) and pn._shown
    # the tap box, its 2-second rule, Hide when combat starts gray until it's ticked
    assert "2 seconds" in str(pn.rule._text)
    assert pn.combat.agpsOn is False
    pn.tap._checked = True
    click(pn.tap)
    assert st.centerMapToggle is True and pn.combat.agpsOn is True
    # its key, as Options' Set Key
    assert pn.key is not None and pn.key.button is not None
    # its look: shape, size, opacity, zoom, edge fade, faint art
    pn.shape.padSet("square") if pn.shape.padSet else None
    for key, v in (("centerMapSize", 60), ("centerMapAlpha", 70), ("centerMapZoom", 200), ("centerMapFade", 30)):
        sl = pn["slider_" + key]
        sl.slider._scripts.OnValueChanged(sl.slider, v)
        assert st[key] == v, key
    pn.art._checked = False
    click(pn.art)
    assert st.centerMapArt is False
    # unlocked to move it, Lock
    pn.unlock._checked = True
    click(pn.unlock)
    assert st.centerMapUnlocked is True and pn.lock.agpsOn is True
    click(pn.lock)
    assert st.centerMapUnlocked is False and pn.lock.agpsOn is False
    pn.unlock._checked = True
    click(pn.unlock)
    # leaving the page: shown as before, locked
    S.Go(1)
    assert st.centerMapKeep == was_keep and st.centerMapUnlocked is False
    S.Close(True)
    assert st.centerMapToggle is True and st.centerMapSize == 60


def test_the_center_map_page_has_keep_and_turn_with_me():
    lua, ns = _start()
    S = ns.Setup
    st = ns.settings.gps
    click = lua.globals().AGPS_CLICK
    S.Open()
    f = _go(S, "centerMap")
    pn = f.panels.centerMap
    assert st.centerMapKeep is True and pn.keep._checked is False  # (shown on the page; the player's own choice off)
    pn.keep._checked = True
    click(pn.keep)
    pn.rotate._checked = False
    click(pn.rotate)
    assert st.centerMapRotate is False
    S.Go(1)
    assert st.centerMapKeep is True  # (kept after the page: the player ticked it)
    S.Close(True)


def test_performance_has_no_pictures():
    lua, ns = _start()
    S = ns.Setup
    S.Open()
    _go(S, "performance")
    for b in _cards(ns):
        assert b.card.art is None and b.art.image is None
    S.Close(False)

def test_every_setup_button_is_gold_and_next_is_the_primary():
    # (Kooki3z 2026-12-01, option 1 of 5 mockups: dark fill, 1 px gold edge, gold text; Next / Done stronger; a picked
    # toggle the primary look; brighter under the mouse; gray when off; no game art)
    lua, ns = _start()
    S = ns.Setup
    st = ns.settings.gps
    click = lua.globals().AGPS_CLICK
    S.Open()
    f = S.window
    for b in (f.skip, f.back, f.next):
        assert b.agpsGold and b.agpsBg is not None and len(b.agpsEdge) == 4
    assert f.next.agpsPrimary and str(f.next.agpsGoldState) == "primary"
    assert str(f.skip.agpsGoldState) == "normal"
    assert str(f.back.agpsGoldState) == "off"  # (step 1: Back disabled, gray)
    # (the size row: the picked one primary)
    _full(lua, ns, game_minimap=False)
    click(_cards(ns)[0])
    picked = [b for b in f.sizes.values() if b._shown and b.lit._shown]
    assert picked and all(str(b.agpsGoldState) == "primary" for b in picked)
    assert all(str(b.agpsGoldState) == "normal" for b in f.sizes.values() if b._shown and not b.lit._shown)
    # (hover: brighter)
    f.skip._scripts.OnEnter(f.skip)
    assert str(f.skip.agpsGoldState) == "hover"
    f.skip._scripts.OnLeave(f.skip)
    # every page's buttons: the rows', the center map's Lock and Set Key
    for i in range(1, len(S.pages) + 1):
        S.ShowPage(i)
        for r in f.rows.values():
            if r._shown:
                for b in r.buttons.values():
                    if b._shown:
                        assert b.agpsGold, (i, str(r.label._text))
        page = S.pages[i]
        pn = f.panels and f.panels[page.id]
        if pn and str(page.id) == "centerMap":
            assert pn.lock.agpsGold and (pn.key is None or pn.key.button.agpsGold)
    # (the arrow style pair: the chosen one primary)
    i = next(n for n, p in enumerate(S.pages.values(), 1) if str(p.id) == "directions")
    S.ShowPage(i)
    row = next(r for r in f.rows.values() if r._shown and str(r.label._text) == "Arrow style")
    on = [b for b in row.buttons.values() if b._shown and str(b.agpsGoldState) == "primary"]
    assert len(on) == 1
    S.Close(False)


# ---------------------------------------------------------------- 1.4.11: Minimal or Recommended first
# (Kooki3z: "rework setup popup to have a minimal, default, full suite options. Minimal is game map, no change, default
# minimap, no directions panel or arrows ..."; then "change setup to just have Minimal and Recommended with minimal the
# way it is now and Recommended being the way full suite is now")

PRESETS = {
    # (replaceMinimap, useWorldMap, arrow, arrowShown, dirShown), the pages
    "minimal": ((False, True, False, True, True), ["preset", "volunteers", "done"]),
    "recommended": ((True, False, True, True, True), ["preset", "minimap", "map", "directions", "centerMap", "swimming",
                                                      "jumping", "performance", "volunteers", "done"]),
}
PRESET_CARD = {"minimal": 0, "recommended": 1}


def _dir(st):
    return (st.replaceMinimap, st.useWorldMap, st.arrow, st.arrowShown, st.dirShown)


@pytest.mark.parametrize("preset", ["minimal", "recommended"])
def test_each_preset_sets_its_settings_and_its_pages_and_finish_keeps_them(preset):
    lua, ns = _start()
    S, G = ns.Setup, ns.GPS
    st = ns.settings.gps
    click = lua.globals().AGPS_CLICK
    S.Open()
    f = S.window
    want, pages = PRESETS[preset]
    click(_cards(ns)[PRESET_CARD[preset]])
    # applied at once (the live preview), the card lit, the step count as its pages are
    assert _dir(st) == want and S.preset == preset
    assert [bool(b.lit._shown) for b in _cards(ns)] == [i == PRESET_CARD[preset] for i in range(2)]
    assert [str(p.id) for p in S.pages.values()] == pages
    assert str(f.step._text) == "Step 1 of %d" % len(pages)
    assert G.mmState.on is (preset == "recommended")
    click(f.next)
    # (Minimal: straight to the volunteers' page; Recommended: the guide's pages, set to its values)
    assert str(S.pages[S.at].id) == ("minimap" if preset == "recommended" else "volunteers")
    if preset == "recommended":
        assert _cards(ns)[0].lit._shown  # (the GPS minimap)
    while str(S.pages[S.at].id) != "done":
        click(f.next)
    assert "Options" in str(f.finalText._text) and "Options > Help" in str(f.finalText._text)
    assert str(f.next._text) == "Done"
    click(f.next)
    assert S.Shown() is False and ns.db.setup.done and _dir(st) == want and S.preset is None
    # (Run Setup Again: the card lit to what they have)
    S.Open()
    assert S.preset == preset and _cards(ns)[PRESET_CARD[preset]].lit._shown
    S.Close(False)
    assert _dir(st) == want


@pytest.mark.parametrize("preset", ["minimal", "recommended"])
def test_skip_after_a_preset_puts_everything_back(preset):
    # (a player's own settings, neither preset's: Skip, the X and Escape put them all back)
    lua, ns = _start(saved='AzerothGPSDB = { settings = { gps = { replaceMinimap = true, useWorldMap = true, '
                           'arrow = true, arrowShown = true, dirShown = false } }, chars = {} }')
    S = ns.Setup
    st = ns.settings.gps
    click = lua.globals().AGPS_CLICK
    was = _dir(st)
    assert was == (True, True, True, True, False)
    for leave in ("skip", "close", "reload"):
        S.Open()
        # (neither, on the world map already: none lit, nothing applied)
        assert S.preset is None and not any(b.lit._shown for b in _cards(ns))
        assert _dir(st) == was
        click(_cards(ns)[PRESET_CARD[preset]])
        n = 3 if preset == "minimal" else 5  # (Minimal: the arrow off, which panels were shown kept for later)
        assert _dir(st)[:n] == PRESETS[preset][0][:n]
        click(S.window.next)
        if leave == "skip":
            click(S.window.skip)
        elif leave == "close":
            _close(S.window)
        else:
            lua, ns = _relog(lua)  # (a /reload with it open: put back at the next login, S.RestoreSaved)
            S, st = ns.Setup, ns.settings.gps
            click = lua.globals().AGPS_CLICK
        assert S.Shown() is False and _dir(st) == was, leave


MISMATCHED = 'AzerothGPSDB = { settings = { gps = { size = 400, arrowShown = false } }, chars = {} }'


def test_next_on_the_first_page_with_nothing_picked_sets_recommended():
    # (settings neither card's, the GPS map window: Recommended lit, set by Next)
    lua, ns = _start(saved=MISMATCHED)
    S = ns.Setup
    st = ns.settings.gps
    S.Open()
    assert S.preset is None and st.useWorldMap is not True and st.replaceMinimap is not True  # (nothing changed yet)
    assert [bool(b.lit._shown) for b in _cards(ns)] == [False, True]
    lua.globals().AGPS_CLICK(S.window.next)
    assert S.preset == "recommended" and _dir(st) == PRESETS["recommended"][0]
    assert str(S.pages[S.at].id) == "minimap" and str(S.window.step._text) == "Step 2 of 10"
    S.Close(True)
    assert st.useWorldMap is False and st.replaceMinimap is True


def test_a_world_map_player_s_next_with_nothing_picked_changes_nothing():
    # (Kooki3z: Recommended by itself "only if they haven't set to use the in game map already")
    lua, ns = _start(saved=UPGRADE)
    S = ns.Setup
    st = ns.settings.gps
    click = lua.globals().AGPS_CLICK
    keys = [str(k) for k in S.KEYS.values()]
    was = {k: st[k] for k in keys}
    S.Open()
    f = S.window
    assert S.preset is None and S.PresetValue() is None and st.useWorldMap is True
    assert [bool(b.lit._shown) for b in _cards(ns)] == [False, False]
    assert [str(p.id) for p in S.pages.values()] == ["preset", "volunteers", "done"]
    click(f.next)
    assert S.preset is None and str(S.pages[S.at].id) == "volunteers" and {k: st[k] for k in keys} == was
    click(f.next)
    click(f.next)  # (Done)
    assert S.Shown() is False and {k: st[k] for k in keys} == was
    assert st.useWorldMap is True and st.replaceMinimap is not True
    # (a pick still works: Recommended's pages, then back to none lit at the next open)
    S.Open()
    click(_cards(ns)[1])
    assert S.preset == "recommended" and len(S.pages) == 10 and st.replaceMinimap is True
    S.Close(False)
    assert {k: st[k] for k in keys} == was


def test_minimal_with_the_game_s_controller_ui_uses_the_map_window_and_says_so():
    # (the route can't show in the world map with the game's controller UI on: the map page's card, gray)
    lua, ns = _start()
    S = ns.Setup
    st = ns.settings.gps
    lua.execute("AGPS_NS.GPS.ControllerUI = function() return true end")
    S.Open()
    minimal = _cards(ns)[0]
    assert minimal.agpsOn is not False and "controller UI" in str(minimal.text._text)
    lua.globals().AGPS_CLICK(minimal)
    assert _dir(st)[:3] == (False, False, False) and S.preset == "minimal"
    S.Close(True)
    S.Open()
    assert S.preset == "minimal"  # (lit again: its settings with the controller UI on)
    S.Close(False)
    lua.execute("AGPS_NS.GPS.ControllerUI = function() return false end")
    S.Open()
    assert "controller UI" not in str(_cards(ns)[0].text._text) and "world map" in str(_cards(ns)[0].text._text)
    S.Close(False)


def test_going_back_to_the_choice_and_picking_again_switches_the_pages():
    lua, ns = _start()
    S = ns.Setup
    st = ns.settings.gps
    click = lua.globals().AGPS_CLICK
    S.Open()
    f = _full(lua, ns)
    assert len(S.pages) == 10 and str(f.step._text) == "Step 2 of 10"
    click(f.back)
    assert str(f.heading._text) == "Choose your setup" and _cards(ns)[1].lit._shown
    click(_cards(ns)[0])
    assert len(S.pages) == 3 and str(f.step._text) == "Step 1 of 3" and str(f.next._text) == "Next"
    assert _dir(st) == PRESETS["minimal"][0]
    click(f.next)
    assert str(f.heading._text) == "Help improve AzerothGPS"
    S.Close(False)


def test_the_volunteers_page_alone_has_no_choice_page():
    lua, ns = _start(saved=UPGRADE)
    S = ns.Setup
    st = ns.settings.gps
    was = _dir(st)
    assert S.OpenVolunteers() is True
    assert [str(p.id) for p in S.pages.values()] == ["volunteers", "done"] and S.preset is None
    lua.globals().AGPS_CLICK(S.window.next)
    lua.globals().AGPS_CLICK(S.window.next)
    assert S.Shown() is False and _dir(st) == was


# ---------------------------------------------------------------- 1.4.11: Minimal's map layers
# (Kooki3z on #1342: "on minimal, only map layers on is route lines and the stop/destination icons")

def _layers(ns):
    """The map's layers as drawn, and the crosshair (Options > Map's "Show the crosshair and Confirm Route button")."""
    G = ns.GPS
    out = {str(e.id): bool(G.LayerSet(e.id)) for e in G.MAP_LAYERS.values()}
    out["crosshair"] = ns.settings.gps.showCrosshair is not False
    return out


def test_minimal_s_layer_keys_are_every_map_layer_and_skip_puts_them_back():
    lua, ns = _start()
    S, G = ns.Setup, ns.GPS
    keys = [str(e.key) for e in G.MAP_LAYERS.values()]
    mine = [str(k) for k in S.MINIMAL_ON.values()] + [str(k) for k in S.MINIMAL_OFF.values()]
    leave = {str(k): str(v) for k, v in S.MINIMAL_LEAVE.items()}
    assert leave == {"party": "showParty"} and "floorPicker" in mine  # (Kooki3z: Party members kept, Floor picker off)
    # (every layer, kept the same as Map Layers')
    assert sorted(keys) == sorted(mine + list(leave.values())) and len(mine) == len(set(mine))
    assert set(mine) | {"showCrosshair"} <= {str(k) for k in S.KEYS.values()}  # (put back by Skip, X, Escape, /reload)
    assert [str(k) for k in S.MINIMAL_ALSO_OFF.values()] == ["showCrosshair"]


def test_minimal_leaves_only_the_route_and_stops_and_the_minimap_route():
    lua, ns = _start()
    S = ns.Setup
    st = ns.settings.gps
    click = lua.globals().AGPS_CLICK
    before = _layers(ns)
    assert before["herbs"] and before["taxi"] and before["labels"] and before["crosshair"]  # (a fresh install's: shown)
    S.Open()
    click(_cards(ns)[0])
    on = _layers(ns)
    assert {k for k, v in on.items() if v} == {"route", "stops", "party"}  # (Party members left on)
    assert st.minimapRoute is not False and st.layerMailboxes is False  # (the game's minimap keeps its route line)
    assert st.showCrosshair is False  # (no crosshair or Confirm Route button while looking around the map)
    assert S.MatchPreset() == "minimal"
    # (switched back during the same setup: the layers as they were when it opened, not all on)
    click(_cards(ns)[1])
    assert _layers(ns) == before and S.preset == "recommended"
    click(_cards(ns)[0])
    S.Close(True)
    assert {k for k, v in _layers(ns).items() if v} == {"route", "stops", "party"}
    # (Run Setup Again: Minimal lit only with its layers off)
    S.Open()
    assert S.preset == "minimal"
    S.Close(False)
    st.layerHerbs = True
    S.Open()
    assert S.preset is None and not any(b.lit._shown for b in _cards(ns))  # (on the world map: none lit)
    S.Close(False)
    st.layerHerbs, st.showCrosshair = False, True  # (the crosshair back on: not Minimal's either)
    S.Open()
    assert S.preset is None
    S.Close(False)
    st.showCrosshair, st.showParty = False, False  # (Party members off: still Minimal's, as the player left it)
    S.Open()
    assert S.preset == "minimal"
    S.Close(False)


def test_switching_back_from_minimal_keeps_a_player_s_own_layers():
    # (a player's own layers, some off: back as they were, not all on)
    lua, ns = _start(saved='AzerothGPSDB = { settings = { gps = { layerHerbs = false, poiLabels = false, '
                           'layerMailboxes = true, showCrosshair = false } }, chars = {} }')
    S = ns.Setup
    click = lua.globals().AGPS_CLICK
    before = _layers(ns)
    assert before["herbs"] is False and before["labels"] is False and before["mailboxes"] is True
    assert before["crosshair"] is False
    for leave in ("recommended", "skip", "close", "reload"):
        S.Open()
        click(_cards(ns)[0])
        assert {k for k, v in _layers(ns).items() if v} == {"route", "stops", "party"}
        if leave == "recommended":
            click(_cards(ns)[1])
            assert _layers(ns) == before
            S.Close(False)
        elif leave == "skip":
            click(S.window.skip)
        elif leave == "close":
            _close(S.window)
        else:
            lua, ns = _relog(lua)
            S = ns.Setup
            click = lua.globals().AGPS_CLICK
        assert S.Shown() is False and _layers(ns) == before, leave


# ---------------------------------------------------------------- 1.4.11: no gray boxes, compact text cards
# (Kooki3z on the Leveling guides page: "don't like these boxes and wording here is confusing"; on Performance's:
# "shrink these boxes"; on the Quest Route page: "remove this step")

def test_no_page_shows_a_gray_box_for_a_picture_it_doesn_t_have():
    # (a card's picture: a file in Media/Setup, else a drawing of the minimap's or the map's; no card left with neither)
    lua, ns = _start()
    _guide(lua)
    S = ns.Setup
    here = os.path.dirname(os.path.abspath(__file__))
    media = os.path.join(here, "..", "..", "addon", "AzerothGPS", "Media", "Setup")
    files = {os.path.splitext(n)[0] for n in os.listdir(media)}
    for p in S.PAGES.values():
        for c in p.cards.values():
            if c.art is not None:
                assert not p.noArt and (str(c.art) in files or S.ART[c.art] is not None), (str(p.id), str(c.art))
            else:
                assert p.noArt, str(p.id)
    no_art = sorted(str(p.id) for p in S.PAGES.values() if p.noArt)
    assert no_art == ["guides", "performance", "volunteers"]
    # (the first page: Kooki3z's own screenshots, 1.4.11, "images to use for the setup step 1")
    assert {"presetMinimal", "presetRecommended"} <= files
    assert not any(str(n).startswith("qr") for n in files)  # (the Quest Route page's pictures gone with it)


def test_the_quest_route_page_is_gone_and_setup_leaves_its_settings_alone():
    lua, ns = _start()
    _guide(lua)
    S = ns.Setup
    st = ns.settings.gps
    assert "quests" not in [str(p.id) for p in S.PAGES.values()] and S.BuildQuestPanel is None
    keys = {str(k) for k in S.KEYS.values()}
    for k in ("questZoneOnly", "questTrackedOnly", "questTurninsOnly", "questObjectivesOnly", "questLevelOrder",
              "questAutoReroute"):
        assert k not in keys, k
    S.Open()
    _full_pages(ns)
    st.questZoneOnly = True  # (changed meanwhile, in Options: Skip leaves it be)
    S.Close(False)
    assert st.questZoneOnly is True


def test_the_guides_page_has_plain_words_and_no_pictures():
    lua, ns = _start()
    _guide(lua)
    S = ns.Setup
    S.Open()
    f = _page(lua, ns, "guides")
    cards = _cards(ns)
    assert [str(b.title._text) for b in cards] == ["Route my guide automatically", "Only when I click"]
    assert str(cards[0].text._text) == "Each step of your RestedXP guide gets a route as soon as you reach it."
    assert "Click RestedXP Route in the map menu" in str(cards[1].text._text)
    for b in cards:
        assert b.card.art is None and b.art.image is None and not b.art.screen
    assert float(cards[0]._h) < S.CARD_H
    S.Close(False)
    # (Options > Routing's same setting, worded the same)
    O = ns.Options
    O.Show()
    assert O.ShowPage("Routing") is True
    texts = [str(w._text) for w in lua.eval("AGPS_WIDGETS").values() if w._text is not None]
    assert "Off (no guide)" not in texts


def test_a_text_card_is_as_tall_as_its_text():
    lua, ns = _start()
    _guide(lua)
    S = ns.Setup
    S.Open()
    heights = {}
    for pid in ("guides", "performance"):
        f = _page(lua, ns, pid)
        cards = _cards(ns)
        want = max(S.TextCardH(b) for b in cards)
        for b in cards:
            assert float(b._h) == want and want < S.CARD_H, pid
            # (its title and text inside it, a little room under them)
            th, xh = float(b.title.GetStringHeight(b.title)), float(b.text.GetStringHeight(b.text))
            assert want >= 8 + 1 + 6 + th + 4 + xh + S.TEXT_CARD_PAD - 1
        heights[pid] = want
        # (the window shorter by as much as the cards are, the buttons kept clear of them)
        assert float(f._h) <= S.H - (S.CARD_H - want) + 1
    # (more text, a taller card: its height follows the text)
    lua.execute("""
      local S = AGPS_NS.Setup
      local b = S.window.cards[1]
      local gs = b.text.GetStringHeight
      b.text.GetStringHeight = function(self) return 60 end
      S.FitTextCards(S.pages[S.at])
      AGPS_TALL = S.textCardH
      b.text.GetStringHeight = gs
    """)
    assert lua.eval("AGPS_TALL") > heights["performance"]
    S.Close(False)
