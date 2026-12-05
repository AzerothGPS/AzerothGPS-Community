"""The direction arrow's 3D look (1.4.3, Kooki3z: "a 3D arrow like it", keeping the arrow's colors): Options >
Directions' Arrow style "3D" (`arrowStyle`), Arrow.lua's A.Style / A.Arrow3DFrame / A.Turn / A.SlopeAhead / A.TiltFor,
and its atlas, Media/Arrow3D/Arrow3D.tga, drawn from numbers by app/azerothgps/arrow3d.py."""

import hashlib
import math
from pathlib import Path

import pytest

from azerothgps import arrow3d

REPO = Path(__file__).resolve().parents[2]
ATLAS = REPO / "addon" / "AzerothGPS" / "Media" / "Arrow3D" / "Arrow3D.tga"
# The picture Kooki3z showed for the style (a stock image, someone else's art): its SHA-256, so the test can tell no
# file of ours is it. The picture itself is never in the repo.
REFERENCE_SHA256 = "729ef84a705e75a520627cab35302b4885597dc8ef19cece168de2290bb9009a"
STEP = math.radians(10)


@pytest.fixture(scope="module")
def game():
    pytest.importorskip("lupa.lua51")
    from azerothgps.gameharness import start
    lua, ns = start()
    # (a first install: the 3D arrow, the default since 1.4.4; these tests start from the classic one, as written for
    # 1.4.3, and put it back after each)
    assert ns.settings.gps.arrowStyle == "3d"
    _style(ns, "classic")
    yield lua, ns
    ns.settings.gps.arrowStyle = "classic"


def _hide_options(ns):
    if ns.Options.IsShown():
        ns.Options.Toggle()


def _style(ns, v):
    ns.settings.gps.arrowStyle = v
    ns.Arrow.Apply()


def test_the_3d_style_is_listed_and_its_atlas_loads(game):
    lua, ns = game
    A, st = ns.Arrow, ns.settings.gps
    assert st.arrowStyle == "classic" and A.Style() == "classic"  # (the fixture's: the classic arrow chosen)
    ns.Options.Show()
    try:
        c = next(c for c in ns.Options.settingControls.values() if c.key == "arrowStyle" and not c.mirror)
        assert c.page == "Directions"
    finally:
        _hide_options(ns)
    tex = A.arrowTex
    try:
        _style(ns, "3d")
        assert A.Style() == "3d" and A.styleShown == "3d"
        assert tex._tex == A.ARROW3D_FILE == "Interface\\AddOns\\AzerothGPS\\Media\\Arrow3D\\Arrow3D"
        assert tex._filter == "LINEAR"  # (never above LINEAR: it crashes this client)
        # the file the game is pointed at is the one in the addon
        assert (REPO / "addon" / A.ARROW3D_FILE.replace("Interface\\AddOns\\", "").replace("\\", "/")).with_suffix(".tga") == ATLAS
        _style(ns, "classic")
        assert A.styleShown == "classic" and tex._tex != A.ARROW3D_FILE
        # the file not known to the game yet (new in an update, before a relog): the classic arrow
        ns.GPS.artKnown[A.ARROW3D_FILE] = False
        _style(ns, "3d")
        assert A.Style() == "3d" and A.styleShown == "classic" and tex._tex != A.ARROW3D_FILE
    finally:
        ns.GPS.artKnown[A.ARROW3D_FILE] = None
        _style(ns, "classic")


@pytest.mark.parametrize("deg, tilt, frame, rest", [
    (0, 0, 36, 0), (4.999, 0, 36, 4.999), (5, 0, 37, -5), (-5, 0, 36, -5), (-5.001, 0, 71, 4.999),
    (180, 0, 54, 0), (-180, 0, 54, 0), (355, 0, 36, -5), (354.9, 0, 71, 4.9), (90, 0, 45, 0), (-90, 0, 63, 0),
    (0, 1, 0, 0), (14.9, 1, 1, 4.9), (15, 1, 2, -5), (0, -1, 72, 0), (-15.1, -1, 72 + 34, 4.9), (350, -1, 107, 0),
])
def test_the_frame_is_the_nearest_turn_and_the_rest_within_five_degrees(game, deg, tilt, frame, rest):
    lua, ns = game
    i, r = ns.Arrow.Arrow3DFrame(math.radians(deg), tilt)[:2]
    assert i == frame
    assert math.degrees(r) == pytest.approx(rest, abs=1e-6)
    assert i == arrow3d.frame_index(i % 36, tilt)  # (the same frame numbering as the art's)


def test_every_way_round_turns_at_most_half_a_step(game):
    lua, ns = game
    A = ns.Arrow
    for d10 in range(-3600, 3601, 7):
        rel = math.radians(d10 / 10)
        for tilt in (1, 0, -1):
            i, r = A.Arrow3DFrame(rel, tilt)[:2]
            assert abs(r) <= STEP / 2 + 1e-9
            k = i % 36
            assert math.isclose(math.remainder(rel - (k * STEP + r), 2 * math.pi), 0, abs_tol=1e-9)
            assert i // 36 == {1: 0, 0: 1, -1: 2}[tilt]
            assert i == arrow3d.frame_index(k, tilt)


def test_a_frames_coordinates_are_its_cell(game):
    lua, ns = game
    A = ns.Arrow
    assert (A.ARROW3D_YAWS, A.ARROW3D_COLS, A.ARROW3D_ROWS) == (arrow3d.YAWS, arrow3d.COLS, arrow3d.ROWS)
    for i in (0, 1, 15, 16, 35, 36, 71, 72, 107):
        left, right, top, bottom = A.Arrow3DCoords(i)
        x, y = arrow3d.frame_box(i)
        assert (left, right) == pytest.approx((x / arrow3d.ATLAS_W, (x + arrow3d.CELL_PX) / arrow3d.ATLAS_W))
        assert (top, bottom) == pytest.approx((y / arrow3d.ATLAS_H, (y + arrow3d.CELL_PX) / arrow3d.ATLAS_H))


def test_the_color_states_tint_the_3d_arrow_as_the_classic_one(game):
    lua, ns = game
    N, G, A = ns.Nav, ns.GPS, ns.Arrow
    af = lua.globals().AzerothGPSArrow
    tex = A.arrowTex
    seen = {}
    try:
        for style in ("classic", "3d"):
            _style(ns, style)
            N.SetStops(lua.eval("{ { x = 2600.0, y = 293.0, cont = 0, name = 's' } }"), False, "red")
            lua.execute("AGPS_T = AGPS_T + 1")
            G.Update()
            assert N.route is not None
            got = []
            for facing in (None, 0.0, 1.2, 2.4, 3.1):  # (the way the route goes, a turn, behind)
                if facing is None:  # (facing the route: green)
                    px, py = ns.Geo.PlayerWorld()[:2]
                    tx, ty = ns.Turns.Target(ns.Turns.Path(N.route), px, py)
                    facing = math.atan2(ty - py, tx - px)
                lua.execute(f"GetPlayerFacing = function() return {facing} end")
                af._scripts.OnUpdate(af, 0.3)
                for _ in range(10):  # (a new color shown once it's lasted Arrow.COLOR_DWELL: A.Hold)
                    lua.execute("AGPS_T = AGPS_T + 0.1")
                    af._scripts.OnUpdate(af, 0.1)
                af._scripts.OnUpdate(af, 0.016)
                got.append(str(tex._vc))
                if style == "3d":
                    # the frame shown is the nearest turn of the way, its cell's coordinates
                    rel = A.easeState.shown
                    i, _ = A.Arrow3DFrame(rel, A.tilt)[:2]
                    assert list(tex._coords.values()) == pytest.approx(list(A.Arrow3DCoords(i)))
                    assert tex._tex == A.ARROW3D_FILE
            seen[style] = got
            N.Clear()
            lua.execute("AGPS_T = AGPS_T + 1")
            G.Update()
        assert seen["3d"] == seen["classic"]
        assert seen["3d"][0] == "0.45,1.00,0.45"  # (green: heading the right way)
        assert "1.00,0.45,0.35" in seen["3d"]  # (red: behind you)
        # no route, Options open (placing it): the gray placeholder, level and pointing ahead
        _style(ns, "3d")
        lua.execute("GetPlayerFacing = function() return 0 end")
        ns.settings.gps.arrowLocked = False
        ns.Options.Show()
        af._scripts.OnUpdate(af, 0.3)
        assert str(tex._vc) == "0.50,0.50,0.50"
        assert A.frame3D == 36  # (level, straight ahead)
    finally:
        _hide_options(ns)
        lua.execute("GetPlayerFacing = function() return 0 end")
        N.Clear()
        _style(ns, "classic")


def test_the_tilt_holds_till_the_slope_is_well_past_its_line(game):
    lua, ns = game
    A = ns.Arrow
    on, off = A.TILT_ON, A.TILT_OFF
    assert 0 < off < on
    seq, t = [], 0
    for g in (0, 0.10, on, 0.10, off + 0.001, off - 0.001, -0.10, -on, -0.08, -off - 0.001, -off + 0.001, on, -on):
        t = A.TiltFor(g, t)
        seq.append(t)
    assert seq == [0, 0, 1, 1, 1, 0, 0, -1, -1, -1, 0, 1, -1]
    assert A.TiltFor(None, 1) == 0  # (no heights: level)
    # flickering round the line never flips it
    t = 0
    flips = 0
    for k in range(200):
        g = on + 0.02 * math.sin(k)  # (from 0.10 to 0.14)
        nt = A.TiltFor(g, t)
        flips += nt != t
        t = nt
    assert flips == 1 and t == 1


def test_the_slope_ahead_is_the_routes_own_heights(game):
    lua, ns = game
    A = ns.Arrow

    def route(grade, consumed=0.0, kinds=0):
        n = 12
        pts = ", ".join(f"{1000.0 + 5 * k}, 200.0" for k in range(n))
        zs = ", ".join(f"{50 + grade * 5 * k}" for k in range(n))
        ks = ", ".join(str(kinds) for _ in range(n))
        return lua.eval(f"{{ fullFirst = {{ cont = 0, pts = {{ {pts} }}, zs = {{ {zs} }}, kinds = {{ {ks} }} }}, "
                        f"consumed = {consumed} }}")

    assert A.SlopeAhead(route(0.2)) == pytest.approx(0.2)
    assert A.SlopeAhead(route(-0.3, consumed=10)) == pytest.approx(-0.3)
    assert A.SlopeAhead(route(0.0)) == pytest.approx(0.0)
    assert A.TiltFor(A.SlopeAhead(route(0.2)), 0) == 1 and A.TiltFor(A.SlopeAhead(route(-0.2)), 0) == -1
    assert A.SlopeAhead(route(0.2, consumed=53)) is None  # (too little route left to tell)
    assert A.SlopeAhead(route(0.2, kinds=2)) is None  # (a ride: level)
    assert A.SlopeAhead(lua.eval("{}")) is None


def _walk(lua, heights, key="zs", step=5.0, extra=""):
    pts = ", ".join(f"{1000.0 + step * k}, 200.0" for k in range(len(heights)))
    hs = ", ".join(str(h) for h in heights)
    ks = ", ".join("0" for _ in heights)
    return f"{{ cont = 0, pts = {{ {pts} }}, {key} = {{ {hs} }}, kinds = {{ {ks} }} {extra} }}"


@pytest.mark.parametrize("key", ["zs", "fz"])
def test_a_short_rise_before_a_long_drop_never_tilts_up(game, key):
    # (Kooki3z, 1.4.3 test build in Orgrimmar: "the 3d arrow seems to point up when the route is bright blue but the
    # directions are correct in saying the trainer is down": the tilt read a short rise over the next 16 yd)
    lua, ns = game
    A = ns.Arrow
    # 4 yd up over the first 10 yd (as steep as TILT_ON over the old 16 yd look), then down 1.5 yd every 5 yd
    hs = [50, 52, 54] + [54 - 1.5 * k for k in range(1, 11)]
    part = _walk(lua, hs, key)
    r = lua.eval(f"(function() local p = {part} return {{ fullFirst = p, parts = {{ p }}, consumed = 0 }} end)()")
    assert str(ns.Nav.SlopeHint(r.parts[1])[0]) == "up"  # (the directions' first stretch climbs...)
    g = A.SlopeAhead(r)
    assert g is not None and g <= 0  # (...but over the look-ahead it drops: never up; level, the directions saying
    # "4 yd up" for the stretch they read)
    nohint = lua.eval(f"{{ fullFirst = {part}, consumed = 0 }}")
    assert A.SlopeAhead(nohint) <= -A.TILT_ON and A.TiltFor(A.SlopeAhead(nohint), 0) == -1  # (the net drop: down)
    t = 0
    for _ in range(5):
        t = A.TiltFor(A.SlopeAhead(r), t)
        assert t != 1
    # a little bump on level ground: level
    bump = _walk(lua, [50, 51, 51.5, 51, 50] + [50] * 8, key)
    rb = lua.eval(f"(function() local p = {bump} return {{ fullFirst = p, parts = {{ p }}, consumed = 0 }} end)()")
    assert A.SlopeAhead(rb) == 0 and A.TiltFor(A.SlopeAhead(rb), 0) == 0


def test_the_tilt_never_goes_against_the_directions_up_or_down(game):
    # (the ground the shading reads rising over a route whose own floors go down: the directions say "down", so the
    # arrow never points up)
    lua, ns = game
    A, G = ns.Arrow, ns.GPS
    flat = _walk(lua, [50] * 13, "fz")  # (its floors carried on, no change: the ground is read)
    down = _walk(lua, [50 - 1.0 * k for k in range(13)], "fz")  # (the trimmed part the directions read: down)
    r = lua.eval(f"{{ fullFirst = {flat}, parts = {{ {down} }}, consumed = 0 }}")
    old = G.SlopeHeightAt
    try:
        G.SlopeHeightAt = lua.eval("function(part, e, s) return 100 + 0.3 * s end")  # (the ground: uphill)
        assert str(ns.Nav.SlopeHint(r.parts[1])[0]) == "down"
        assert A.SlopeAhead(r) == 0 and A.TiltFor(A.SlopeAhead(r), 0) == 0
        # the directions saying nothing: the ground's climb tilts it up
        r2 = lua.eval(f"{{ fullFirst = {flat}, parts = {{ {flat} }}, consumed = 0 }}")
        assert A.SlopeAhead(r2) == pytest.approx(0.3) and A.TiltFor(A.SlopeAhead(r2), 0) == 1
    finally:
        G.SlopeHeightAt = old


def _tga_head(path):
    data = path.read_bytes()[:18]
    import struct
    return data[2], struct.unpack("<HH", data[12:16]), data[16]


def test_the_atlas_is_power_of_two_and_its_frames_stay_in_their_cells():
    kind, (w, h), bpp = _tga_head(ATLAS)
    assert (kind, bpp) == (10, 32)  # (32-bit run-length, as the charms)
    assert (w, h) == (arrow3d.ATLAS_W, arrow3d.ATLAS_H) == (2048, 1024)
    assert w & (w - 1) == 0 and h & (h - 1) == 0
    assert arrow3d.COLS * arrow3d.ROWS >= arrow3d.YAWS * len(arrow3d.TILTS)
    assert ATLAS.stat().st_size < 700 * 1024
    px = arrow3d.read_tga(ATLAS)
    c = arrow3d.CELL_PX
    for i in range(arrow3d.COLS * arrow3d.ROWS):
        x, y = arrow3d.frame_box(i)
        a = px[y:y + c, x:x + c, 3]
        if i >= arrow3d.YAWS * len(arrow3d.TILTS):
            assert not a.any(), i  # (the cells past the last frame: clear)
            continue
        assert a.max() == 255, i
        # a clear margin round each frame (LINEAR filtering never pulls in a neighbor; a 5 degree turn stays in)
        assert not a[:3].any() and not a[-3:].any() and not a[:, :3].any() and not a[:, -3:].any(), i
        # gray: tinted in the game
        rgb = px[y:y + c, x:x + c, :3]
        assert (rgb[..., 0] == rgb[..., 1]).all() and (rgb[..., 1] == rgb[..., 2]).all(), i


def test_the_atlas_is_what_arrow3d_draws_from_numbers():
    # (our own: made by arrow3d.py from its mesh alone, so `agps arrow3d` makes it again byte for byte)
    assert ATLAS.read_bytes() == arrow3d.tga_rle(arrow3d.atlas())
    assert (arrow3d.read_tga(arrow3d.tga_rle(arrow3d.atlas()[:64, :64])) == arrow3d.atlas()[:64, :64]).all()
    # the mesh is small and faceted: 8 to 16 faces, a ridge (the peak the highest point) and a notched tail
    assert 8 <= len(arrow3d.FACES) <= 16
    v = arrow3d.VERTS
    assert v[:, 2].argmax() == 4
    assert v[3, 1] > v[1, 1] and v[3, 1] > v[2, 1]  # (the tail's notch between the wings)


def _arrow_holder(lua, ns):
    """The What's New popup's 3D arrow button (its own action since 1.4.5: Options > Help's list is 1.4.5's), synced."""
    W = ns.WhatsNew
    W.Open()
    holder = next(c for c in W.window.content.controls.values() if str(c.key) == "arrowStyle")
    W.Refresh()
    return holder


def _close_popup(ns):
    W = ns.WhatsNew
    if W.window and W.window._shown:
        W.window.Hide(W.window)


def test_whats_new_has_the_3d_arrow_with_a_button_that_turns_it_on_and_back(game):
    # (Kooki3z for 1.4.3: "make a whatsnew item for the new arrow with option to turn it on right then"; 1.4.4: the 3D
    # arrow everyone's, the button the way back. 1.4.5: Help's list is 1.4.5's, the 1.4.4 popup keeps the button,
    # its own action, WhatsNew.lua's W.ARROW_ACTION)
    lua, ns = game
    O, A, st, W = ns.Options, ns.Arrow, ns.settings.gps, ns.WhatsNew
    assert W.ArrowAction() is not None and W.ArrowAction().key == "arrowStyle"
    try:
        h = _arrow_holder(lua, ns)
        b = h.button
        assert st.arrowStyle == "classic"
        assert b._text == "Use 3D Arrow" and str(h.status._text) == ""
        b._scripts.OnClick(b)  # (turned on at once)
        assert st.arrowStyle == "3d" and A.styleShown == "3d" and A.arrowTex._tex == A.ARROW3D_FILE
        assert b._text == "Use Classic Arrow" and str(h.status._text) == "3D arrow on."
        b._scripts.OnClick(b)  # (and back)
        assert st.arrowStyle == "classic" and A.styleShown == "classic"
        assert b._text == "Use 3D Arrow" and str(h.status._text) == ""
        # set elsewhere (Options > Directions): the button follows on the next refresh
        st.arrowStyle = "3d"
        W.Refresh()
        assert b._text == "Use Classic Arrow"
    finally:
        _close_popup(ns)
        _hide_options(ns)
        _style(ns, "classic")


def test_whats_new_says_to_relog_while_the_3d_art_isnt_loaded(game):
    lua, ns = game
    O, A, st = ns.Options, ns.Arrow, ns.settings.gps
    ns.GPS.artKnown[A.ARROW3D_FILE] = False  # (updated, not relogged: the game doesn't know the file yet)
    try:
        h = _arrow_holder(lua, ns)
        b = h.button
        b._scripts.OnClick(b)
        assert st.arrowStyle == "3d" and A.styleShown == "classic"  # (set, the classic arrow meanwhile)
        assert str(h.status._text) == "3D arrow on. Log out and back in to load the new art."
        on, label, _, tip = O.NewsAction(ns.WhatsNew.ArrowAction())
        assert on and label == "Use Classic Arrow" and tip == "Log out and back in to load the new art."
        b._scripts.OnEnter(b)  # (its tooltip says so too)
        b._scripts.OnClick(b)
        assert st.arrowStyle == "classic" and str(h.status._text) == ""
        assert O.NewsAction(ns.WhatsNew.ArrowAction())[3] is None
    finally:
        ns.GPS.artKnown[A.ARROW3D_FILE] = None
        _close_popup(ns)
        _hide_options(ns)
        _style(ns, "classic")


def test_no_pixel_is_lighter_than_the_brightness_allows():
    # (Kooki3z's first look in game: "colors are just to light"; arrow3d.BRIGHTNESS scales the whole arrow, so the
    # tinted colors stay deep: nothing past it, and the facets still apart)
    px = arrow3d.read_tga(ATLAS)
    solid = px[..., 3] == 255
    lum = px[..., 0][solid] / 255
    assert 0 < arrow3d.BRIGHTNESS < 1
    assert lum.max() <= arrow3d.BRIGHTNESS + 2 / 255
    assert lum.mean() < 0.5
    x, y = arrow3d.frame_box(36)  # (level, straight ahead)
    cell = px[y:y + arrow3d.CELL_PX, x:x + arrow3d.CELL_PX]
    shades = {int(v) for v in cell[..., 0][cell[..., 3] == 255]}
    assert max(shades) - min(shades) >= 100  # (the shape still reads)


def test_no_file_comes_from_the_reference_picture():
    found = []
    for top in ("addon", "assets", "docs", "app", "overrides"):
        for p in (REPO / top).rglob("*"):
            if not p.is_file() or "__pycache__" in p.parts:
                continue
            name = p.name.lower()
            if "vectorstock" in name or name == "340.png":
                found.append(str(p))
            elif p.suffix.lower() in (".png", ".jpg", ".jpeg", ".tga", ".blp", ".webp", ".bmp"):
                if hashlib.sha256(p.read_bytes()).hexdigest() == REFERENCE_SHA256:
                    found.append(str(p))
    assert not found, found
    src = (REPO / "app" / "azerothgps" / "arrow3d.py").read_text(encoding="utf-8")
    assert "Image.open" not in src and "imread" not in src  # (the art reads no picture)


# The 3D arrow the default since 1.4.4 (Kooki3z: "make the 3d arrow default"). 1.4.3 saved "classic" for everyone, its
# default then (Core.lua's Merge), so it can't be told from a choice: every saved "classic" moves to "3d" once (InitDB's
# arrowStyle144), in every profile; from then on a "classic" is the player's own and stays.
def _fresh_start(saved=None):
    pytest.importorskip("lupa.lua51")
    from azerothgps.gameharness import start
    return start(saved=saved)


# (a 1.4.3 player who never touched Arrow style: "classic" saved by the defaults, a profile the same)
UNTOUCHED_143 = ('AzerothGPSDB = { setup = { shown = 1 }, whatsNewSeen = "1.4.3", settings = { gps = { size = 400, '
                 'arrowStyle = "classic", roadTolerance = 3 } }, profiles = { Alt = { gps = { arrowStyle = "classic" } }, '
                 'Picked = { gps = { arrowStyle = "3d" } } }, chars = {} }')


def test_a_first_install_gets_the_3d_arrow():
    lua, ns = _fresh_start()
    assert str(ns.DEFAULTS.gps.arrowStyle) == "3d"
    assert ns.settings.gps.arrowStyle == "3d" and ns.Arrow.Style() == "3d"
    ns.Arrow.Apply()
    assert ns.Arrow.styleShown == "3d" and ns.Arrow.arrowTex._tex == ns.Arrow.ARROW3D_FILE
    assert ns.db.arrowStyle144 is True


def test_an_untouched_1_4_3_player_moves_to_the_3d_arrow_once_in_every_profile():
    lua, ns = _fresh_start(saved=UNTOUCHED_143)
    db = ns.db
    assert db.settings.gps.arrowStyle == "3d" and ns.Arrow.Style() == "3d"
    assert db.profiles.Alt.gps.arrowStyle == "3d" and db.profiles.Picked.gps.arrowStyle == "3d"
    assert db.arrowStyle144 is True and db.settings.gps.size == 400  # (nothing else touched)


def test_classic_chosen_after_the_move_is_kept():
    # (the move done: Classic picked in Options, the What's New popup or Help's button stays Classic at every login)
    lua, ns = _fresh_start(saved=UNTOUCHED_143.replace("whatsNewSeen", "arrowStyle144 = true, whatsNewSeen"))
    db = ns.db
    assert db.settings.gps.arrowStyle == "classic" and ns.Arrow.Style() == "classic"
    assert db.profiles.Alt.gps.arrowStyle == "classic" and db.profiles.Picked.gps.arrowStyle == "3d"
    ns.Arrow.Apply()
    assert ns.Arrow.styleShown == "classic"
    # (a first install that picks Classic: the move already done at its first login, so Classic at the next)
    lua2, ns2 = _fresh_start()
    assert ns2.db.arrowStyle144 is True
    lua3, ns3 = _fresh_start(saved='AzerothGPSDB = { arrowStyle144 = true, settings = { gps = { arrowStyle = "classic" } }, '
                                   'chars = {} }')
    assert ns3.settings.gps.arrowStyle == "classic"


def test_reset_defaults_gives_the_3d_arrow():
    lua, ns = _fresh_start(saved=UNTOUCHED_143.replace("whatsNewSeen", "arrowStyle144 = true, whatsNewSeen"))
    assert ns.settings.gps.arrowStyle == "classic"
    ns.Options.ResetToDefaults()
    assert ns.settings.gps.arrowStyle == "3d" and ns.Arrow.Style() == "3d" and ns.Arrow.styleShown == "3d"


def test_the_3d_default_never_shows_a_blank_arrow_before_the_art_is_loaded():
    # (an update from before 1.4.3 to the 3D default: the game doesn't know Arrow3D.tga until a relog, loose files load
    # at login only; the classic arrow shows meanwhile, then the 3D one once it's known)
    lua, ns = _fresh_start(saved='AzerothGPSDB = { setup = { shown = 1 }, settings = { gps = { size = 400 } }, chars = {} }')
    A = ns.Arrow
    assert ns.settings.gps.arrowStyle == "3d"
    lua.execute("AGPS_KNOWN = false AGPS_NS.GPS.ArtFileKnown = function() return AGPS_KNOWN end")
    A.styleShown = None
    A.Apply()
    assert A.Style() == "3d" and not A.Showing3D()
    assert A.styleShown == "classic" and A.arrowTex._tex != A.ARROW3D_FILE
    assert A.arrowTex._atlas or A.arrowTex._tex  # (the classic art: never nothing)
    lua.execute("AGPS_KNOWN = true")
    A.Apply()
    assert A.styleShown == "3d" and A.arrowTex._tex == A.ARROW3D_FILE
