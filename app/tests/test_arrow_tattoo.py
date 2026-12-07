"""The arrow tattoo (1.4.9, Kooki3z: "a dropdown for the directions arrow that puts a faction tattoo on it", Horde or
Alliance only; the 3D arrow only: "no need for classic arrow, no tattoo option for that"): Options > Directions' Arrow
tattoo (`arrowTattoo`, a dropdown after Arrow style, grayed out with Classic picked), Arrow.lua's A.Tattoo /
A.TattooShown / A.SyncInk (the ink's own texture over the arrow, never tinted, the same frame and SetRotation), and the
overlays app/azerothgps/arrowtattoo.py draws (with arrow3d.py's rasterizer) from the source art (Media/ArrowTattoo/)."""

import math
import struct
from pathlib import Path

import numpy as np
import pytest

from azerothgps import arrow3d
from azerothgps import arrowtattoo as tat
from test_controller import PAD_STUBS, _control, _opts, _press, pad  # noqa: F401

REPO = Path(__file__).resolve().parents[2]
ADDON = REPO / "addon" / "AzerothGPS"
LOCALES = ["deDE", "esES", "esMX", "frFR", "itIT", "koKR", "ptBR", "ruRU", "zhCN", "zhTW"]
KEYS = ["Arrow tattoo", "Horde", "Alliance", "The arrow without a tattoo.", "Only for the 3D arrow.",
        "The Horde's emblem in faded ink on the arrow, in every arrow color. New after an update: log out and back in to see it.",
        "The Alliance's emblem in faded ink on the arrow, in every arrow color. New after an update: log out and back in to see it."]


@pytest.fixture(scope="module")
def game():
    pytest.importorskip("lupa.lua51")
    from azerothgps.gameharness import start
    lua, ns = start()
    yield lua, ns


def _set(ns, style, tattoo):
    A = ns.Arrow
    ns.settings.gps.arrowStyle, ns.settings.gps.arrowTattoo = style, tattoo
    A.Apply()


def _file(ns, name):
    return ns.Arrow.TATTOO_DIR + name


def _hide_options(ns):
    if ns.Options.IsShown():
        ns.Options.Toggle()


def test_the_default_is_none(game):
    lua, ns = game
    A = ns.Arrow
    assert ns.DEFAULTS.gps.arrowTattoo == "none"
    assert A.Tattoo() is None and not A.inkTex._shown
    _set(ns, "3d", "none")
    A.Turn(0.3, 0)
    assert A.TattooShown() is None and not A.inkTex._shown
    _set(ns, "3d", "bogus")  # (anything else saved: none)
    assert A.Tattoo() is None and not A.inkTex._shown
    _set(ns, "3d", "none")


def test_the_option_is_a_dropdown_after_arrow_style_with_none_horde_and_alliance(game):
    lua, ns = game
    O, st = ns.Options, ns.settings.gps
    _set(ns, "3d", "none")
    O.Show()
    try:
        c = next(c for c in O.settingControls.values() if c.key == "arrowTattoo" and not c.mirror)
        assert c.page == "Directions"
        dd = c.control
        assert dd.padGet is not None and dd.padSet is not None  # (a dropdown: the controller's path)
        opts = [(str(o.value), str(o.text)) for o in dd.options.values()]
        assert opts == [("none", "None"), ("horde", "Horde"), ("alliance", "Alliance")]
        O.Refresh()
        assert dd.padGet() == "none" and dd.agpsOn is True
        dd.padSet("horde")
        assert st.arrowTattoo == "horde" and ns.Arrow.Tattoo() == "horde"
        dd.padSet("none")
        assert st.arrowTattoo == "none" and ns.Arrow.Tattoo() is None
        # right after Arrow style, in the same group
        src = (ADDON / "Options.lua").read_text(encoding="utf-8")
        i, j = src.index('Key("arrowStyle")'), src.index('Key("arrowTattoo")')
        assert 0 < j - i and "Key(" not in src[i + 5:j]
        assert str(O.NEW_TAGS["arrowTattoo"]) == "1.4.9"
    finally:
        _hide_options(ns)


def test_with_classic_picked_the_dropdown_is_grayed_and_says_why(game):
    lua, ns = game
    O, st = ns.Options, ns.settings.gps
    O.Show()
    try:
        dd = next(c.control for c in O.settingControls.values() if c.key == "arrowTattoo" and not c.mirror)
        _set(ns, "classic", "horde")
        O.Refresh()
        assert dd.agpsOn is False and dd._enabled is False
        assert dd._motionWhileDisabled is True  # (hovered while grayed: its tooltip)
        lua.execute("GameTooltip._lines = {} GameTooltip.AddLine = function(s, t) table.insert(s._lines, t) end")
        dd._scripts.OnEnter(dd)
        assert "Only for the 3D arrow." in [str(x) for x in lua.eval("GameTooltip._lines").values()]
        dd._scripts.OnLeave(dd)
        # and no ink on the classic arrow, whatever is saved
        ns.Arrow.Turn(0.4)
        assert ns.Arrow.TattooShown() is None and not ns.Arrow.inkTex._shown
        # the 3D arrow picked again: on, and the saved tattoo shows
        _set(ns, "3d", "horde")
        O.Refresh()
        assert dd.agpsOn is True
        ns.Arrow.Turn(0.0, 0)
        assert ns.Arrow.inkTex._shown
        lua.execute("GameTooltip._lines = {}")
        dd._scripts.OnEnter(dd)
        assert "Only for the 3D arrow." not in [str(x) for x in lua.eval("GameTooltip._lines").values()]
    finally:
        _set(ns, "3d", "none")
        _hide_options(ns)


@pytest.mark.parametrize("tattoo, name", [("horde", "Horde"), ("alliance", "Alliance")])
def test_each_choice_sets_its_own_overlay(game, tattoo, name):
    lua, ns = game
    A = ns.Arrow
    ink = A.inkTex
    try:
        _set(ns, "3d", tattoo)
        A.Turn(0.0, 0)
        assert ink._shown and ink._tex == _file(ns, name) and ink._filter == "LINEAR"
        A.Turn(0.0, 2)  # (a floor up: the steep atlas, and its own overlay)
        assert A.steepShown and ink._tex == _file(ns, name + "Steep")
        A.Turn(0.0, 0)
        assert ink._tex == _file(ns, name)
        for f in (name, name + "Steep"):  # (every file named is in the addon, a .tga)
            assert (ADDON / "Media" / "ArrowTattoo" / f"{f}.tga").is_file()
        assert not list((ADDON / "Media" / "ArrowTattoo").glob("*Classic*"))  # (none for the classic arrow)
        assert getattr(ink, "_vc", None) is None  # (never tinted: the arrow's colors are the arrow's alone)
    finally:
        _set(ns, "3d", "none")


def test_the_overlay_tracks_the_arrows_frame_and_rotation(game):
    lua, ns = game
    A = ns.Arrow
    arrow, ink = A.arrowTex, A.inkTex
    try:
        _set(ns, "3d", "horde")
        for deg in range(-360, 361, 7):
            for tilt in (1, 0, -1, 2, -2):
                A.Turn(math.radians(deg + 0.3), tilt)
                assert ink._shown
                assert list(ink._coords.values()) == pytest.approx(list(arrow._coords.values()))
                assert ink._rot == pytest.approx(arrow._rot)
                assert ink._tex == _file(ns, "HordeSteep" if tilt in (2, -2) else "Horde")
        assert lua.eval("rawequal")(ink._all, arrow)  # (the same size and place: anchored on the arrow itself)
    finally:
        _set(ns, "3d", "none")


def test_the_ink_hides_with_the_arrow(game):
    lua, ns = game
    A = ns.Arrow
    arrow, ink = A.arrowTex, A.inkTex
    try:
        _set(ns, "3d", "horde")
        A.Turn(0.0, 0)
        assert ink._shown
        arrow.Hide(arrow)  # (a hearthstone's icon in its place, a quest area with no route: UpdateText)
        A.SyncInk()
        assert not ink._shown
        arrow.Show(arrow)
        A.SyncInk()
        assert ink._shown
        _set(ns, "3d", "none")
        assert not ink._shown
    finally:
        arrow.Show(arrow)
        _set(ns, "3d", "none")


def test_no_tattoo_till_the_game_knows_its_file(game):
    lua, ns = game
    A, G = ns.Arrow, ns.GPS
    ink = A.inkTex
    files = [_file(ns, n) for n in ("Horde", "HordeSteep")]
    try:
        _set(ns, "3d", "horde")
        G.artKnown[files[0]] = False  # (updated, not relogged)
        A.Turn(0.0, 0)
        assert not ink._shown and A.styleShown == "3d"  # (the arrow itself as ever)
        G.artKnown[files[1]] = False
        G.artKnown[files[0]] = None
        A.Turn(0.0, 0)
        assert ink._shown and ink._tex == files[0]
        A.Turn(0.0, 2)  # (the steep overlay unknown: none on the steep frames only)
        assert A.steepShown and not ink._shown
        A.Turn(0.0, 0)
        assert ink._shown
        # the 3D art itself not known yet: the classic arrow stands in, no tattoo
        G.artKnown[A.ARROW3D_FILE] = False
        A.Apply()
        assert A.styleShown == "classic" and not ink._shown
    finally:
        for f in files + [A.ARROW3D_FILE]:
            G.artKnown[f] = None
        _set(ns, "3d", "none")


def test_the_state_colors_leave_the_ink_alone_on_a_route(game):
    lua, ns = game
    A, N, G = ns.Arrow, ns.Nav, ns.GPS
    af = A.frame
    try:
        _set(ns, "3d", "alliance")
        N.SetStops(lua.eval("{ { x = 2600.0, y = 293.0, cont = 0, name = 's' } }"), False, "red")
        lua.execute("AGPS_T = AGPS_T + 1")
        G.Update()
        assert N.route is not None
        checked = 0
        for facing in (0.0, 1.2, 2.4, 3.1):
            lua.execute(f"GetPlayerFacing = function() return {facing} end")
            for _ in range(12):
                lua.execute("AGPS_T = AGPS_T + 0.1")
                af._scripts.OnUpdate(af, 0.1)
            if A.arrowTex._shown:
                checked += 1
                assert A.inkTex._shown and getattr(A.inkTex, "_vc", None) is None
                assert list(A.inkTex._coords.values()) == pytest.approx(list(A.arrowTex._coords.values()))
                assert A.inkTex._rot == pytest.approx(A.arrowTex._rot)
        assert checked
    finally:
        lua.execute("GetPlayerFacing = function() return 0 end")
        N.Clear()
        _set(ns, "3d", "none")


def test_the_choice_never_follows_the_characters_faction():
    src = (ADDON / "Arrow.lua").read_text(encoding="utf-8")
    assert "UnitFactionGroup" not in src and "PLAYER_FACTION" not in src
    opt = (ADDON / "Options.lua").read_text(encoding="utf-8")
    i = opt.index('Key("arrowTattoo")')
    assert "UnitFactionGroup" not in opt[i:i + 1500]


def test_every_new_string_is_in_every_language():
    for code in LOCALES:
        src = (ADDON / "Locales" / f"{code}.lua").read_text(encoding="utf-8")
        for k in KEYS:
            assert f'L["{k}"] = "' in src, (code, k)
    # (Horde and Alliance as each client names them)
    de = (ADDON / "Locales" / "deDE.lua").read_text(encoding="utf-8")
    assert 'L["Alliance"] = "Allianz"' in de
    zh = (ADDON / "Locales" / "zhCN.lua").read_text(encoding="utf-8")
    assert 'L["Horde"] = "部落"' in zh and 'L["Alliance"] = "联盟"' in zh


def test_the_controller_steps_and_picks_the_tattoo(pad):  # noqa: F811
    lua, ns = pad
    st = ns.settings.gps
    st.arrowShown, st.arrowStyle = True, "3d"
    O, P, PO = _opts(lua, ns)
    O.ShowPage("Directions")
    O.Refresh()
    dd = _control(ns, "arrowTattoo")
    assert PO.FocusOn(dd)
    st.arrowTattoo = "none"
    _press(lua, "PADDRIGHT")
    assert st.arrowTattoo == "horde"  # (left and right: the choice before and after)
    _press(lua, "PADDRIGHT")
    assert st.arrowTattoo == "alliance"
    _press(lua, "PADDLEFT")
    assert st.arrowTattoo == "horde"
    _press(lua, "PAD1")  # (A: its list)
    assert PO.listOpen and PO.list._shown
    _press(lua, "PADDDOWN")
    assert st.arrowTattoo == "horde"  # (moving in the list picks nothing yet)
    _press(lua, "PAD1")
    assert st.arrowTattoo == "alliance" and not PO.listOpen
    _press(lua, "PAD1")
    _press(lua, "PADDUP")
    _press(lua, "PAD2")  # (B: closed, nothing picked)
    assert st.arrowTattoo == "alliance" and not PO.listOpen
    st.arrowTattoo = "none"


def test_with_classic_the_controller_passes_the_grayed_dropdown_by(pad):  # noqa: F811
    lua, ns = pad
    st = ns.settings.gps
    st.arrowShown, st.arrowStyle, st.arrowTattoo = True, "classic", "none"
    try:
        O, P, PO = _opts(lua, ns)
        O.ShowPage("Directions")
        O.Refresh()
        dd = _control(ns, "arrowTattoo")
        assert dd.agpsOn is False
        assert not PO.FocusOn(dd)  # (the pad never lands on it)
        _press(lua, "PADDRIGHT")
        _press(lua, "PAD1")
        assert st.arrowTattoo == "none"
    finally:
        st.arrowStyle = "3d"


# ------------------------------------------------------------------------------------------------- the overlays
def _tga_head(p):
    d = p.read_bytes()[:18]
    return d[2], struct.unpack("<HH", d[12:16]), d[16]


@pytest.mark.parametrize("faction", list(tat.TATTOOS))
def test_the_overlays_are_power_of_two_tgas_of_black_ink_and_small(faction):
    main, steep = tat.tattoo_files(faction)
    for f in (main, steep):
        kind, (w, h), bpp = _tga_head(f)
        assert (kind, bpp) == (10, 32) and (w, h) == (2048, 1024), f.name
        assert w & (w - 1) == 0 and h & (h - 1) == 0
        px = arrow3d.read_tga(f)
        assert not px[..., :3].any()  # (black: the ink's lightness never tinted)
        assert 0 < px[..., 3].max() <= 140  # (faded: about half opaque at most)
    assert main.stat().st_size < 640 * 1024 and steep.stat().st_size < 400 * 1024
    # the cells the arrow's own, frame for frame, at its resolution (Kooki3z 2026-12-07: half of it looked blurry)
    assert (tat.INK_ATLAS_W, tat.INK_ATLAS_H, tat.INK_CELL_PX) == (arrow3d.ATLAS_W, arrow3d.ATLAS_H, arrow3d.CELL_PX)
    assert tat.INK_ATLAS_W // tat.INK_CELL_PX == arrow3d.COLS


@pytest.mark.parametrize("faction", list(tat.TATTOOS))
def test_the_ink_is_only_on_the_arrow_and_follows_its_cells(faction):
    main, steep = tat.tattoo_files(faction)
    c, k = tat.INK_CELL_PX, tat.INK_DOWN
    # (at 30 degrees the top shows from every side, arrow3d's STEEP_TILTS note: ink on every frame; a steep frame's
    # underside, where it shows, has none)
    for f, art, n, least in ((main, arrow3d.ATLAS_FILE, arrow3d.YAWS * len(arrow3d.TILTS), 1.0),
                             (steep, arrow3d.STEEP_FILE, arrow3d.YAWS * len(arrow3d.STEEP_TILTS), 0.75)):
        ink = arrow3d.read_tga(f)[..., 3].astype(float)
        cover = arrow3d.read_tga(art)[..., 3].astype(float)
        cover = cover.reshape(cover.shape[0] // k, k, cover.shape[1] // k, k).max(axis=(1, 3))
        assert not (ink > 0)[cover == 0].any()  # (never off the arrow)
        inked = 0
        for i in range(arrow3d.COLS * arrow3d.ROWS):
            x, y = tat.ink_box(i)
            a = ink[y:y + c, x:x + c]
            if i >= n:
                assert not a.any(), i
            inked += a.any()
        assert inked >= n * least
    # the straight-ahead level frame is the logo's ink as placed on it, the notch walls' too (within the alpha steps'
    # and the mapping's rounding)
    src = tat.ink_map(faction)
    x, y = tat.ink_box(arrow3d.frame_index(0, 0))
    got = arrow3d.read_tga(main)[y:y + c, x:x + c, 3].astype(float) / 255
    ref = src.reshape(c, tat.INK_UP, c, tat.INK_UP).mean(axis=(1, 3))
    cover = arrow3d.read_tga(arrow3d.ATLAS_FILE)[..., 3]
    fx, fy = arrow3d.frame_box(arrow3d.frame_index(0, 0))
    inside = cover[fy:fy + c, fx:fx + c] == 255  # (the edge pixels are part outline)
    assert np.abs(got - ref)[inside].mean() < 0.01 and np.abs(got - ref)[inside].max() < 0.15


def test_the_overlays_are_what_arrowtattoo_draws_from_the_source(tmp_path):
    files = tat.write_tattoos(tmp_path)
    assert len(files) == 2 * len(tat.TATTOOS)
    for f in files:
        assert (tat.TATTOO_DIR / f.name).read_bytes() == f.read_bytes(), f.name
    for faction in tat.TATTOOS:  # (the client's logos, the bake source, and Kooki3z's drawings, the look reference)
        assert (tat.TATTOO_SRC_DIR / tat.LOGOS[faction][0]).is_file()
        assert (tat.TATTOO_SRC_DIR / f"arrow_{faction}.png").is_file()


@pytest.mark.parametrize("faction", list(tat.TATTOOS))
def test_the_logo_sits_where_kooki3zs_emblem_is_as_tall_and_as_faded(faction):
    cx, cy, h = tat.emblem_box(faction)
    ink = tat.ink_map(faction)
    ys, xs = np.nonzero(ink > 0.02)
    up = tat.INK_UP
    assert abs((ys.min() + ys.max() + 1) / 2 / up - cy) < 1 and abs((xs.min() + xs.max() + 1) / 2 / up - cx) < 1
    assert abs((ys.max() - ys.min() + 1) / up - h) < 1.5
    assert ink.max() == pytest.approx(tat.INK_ALPHA, abs=0.01)
    assert tat.reference_ink(faction).max() == pytest.approx(tat.INK_ALPHA, abs=0.02)
