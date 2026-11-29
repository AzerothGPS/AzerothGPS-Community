"""Textured auto maps (1.4.3, look (b) of the mock-ups, Kooki3z 2026-11-28): the cell-drawn maps of Data/AutoMaps.lua
filled with the game's own interior art (Data/AutoArt.lua, autoart.py; G.LayoutAutoMap, G.LayoutAutoArt): pointed at by
fileID at runtime, nothing shipped; the picks stable and the crops in their blocks; the biggest cave within the cap;
nothing laid again while the view is still; the option off the plain look."""

import math
import re

import numpy as np
import pytest

from azerothgps import automaps as A
from azerothgps import autoart as AA
from azerothgps.paths import ADDON_DIR
from test_map_redraw import game  # noqa: F401

AUBERDINE_INN = "in292313"  # (Darkshore: a night elf inn, no art, two floors; Kooki3z's screenshot)
STONESPLINTER = "cave566969"  # (Loch Modan: md_mushroomcave 65 yd away in the same valley)
MUSHROOM_CAVE = 111185  # (world/wmo/dungeon/md_mountaincave/md_mushroomcave.wmo)
CLOSE = 60  # yards middle to edge: the map's closest zoom


def _table():
    return AA.read()


def _biggest():
    maps = A.FILE.read_text(encoding="utf-8")
    best = None
    for cont, key, _n, _k, _x, _y in AA.auto_maps(maps):
        m = re.search(r'\{ "%s", .*$' % key, maps, re.M)
        cells = sum(len(A.unpack(s)) // 4 for s in re.findall(r'\{ [-\d.]+, [-\d.]+, "([^"]*)" \}', m.group(0)))
        if best is None or cells > best[0]:
            best = (cells, cont, key)
    return best[1], best[2]


# ---------------------------------------------------------------------------------------------- the data
def test_the_style_picks_are_the_ones_meant():
    t = _table()
    assert t["maps"][1][AUBERDINE_INN] == "nightelf"
    assert t["maps"][0][STONESPLINTER] == "md_mushroomcave"
    assert t["styles"]["md_mushroomcave"][0] == MUSHROOM_CAVE


def test_the_picks_follow_from_the_shipped_data():
    # (stable: each map's style comes again from Data/AutoMaps, Caves, Interiors and Indoors alone)
    t = _table()
    art = AA.caves_with_art()
    buildings = A.indoor_buildings()
    cave_models = {t["styles"][s][0] for m in t["maps"].values() for k, s in m.items() if k.startswith("cave")}
    for cont, key, town, kind, x, y in AA.auto_maps():
        got = t["maps"].get(cont, {}).get(key)
        if kind == "cave":
            assert got, key
            near = next(w for _d, w in AA.cave_candidates(cont, x, y, art) if w in cave_models)
            assert t["styles"][got][0] == near, (key, got)
        else:
            want = AA.building_style(AA.building_model(cont, x, y, buildings), town)
            if AA.STYLE_SOURCES[want] or AA.STYLE_HINTS.get(want):
                assert got == want, (key, got, want)
            else:
                assert got is None, key  # (a style with no clean art: the plain fill)
    # (the rules themselves)
    assert AA.building_style("Auberdine: dsnightelfinn", "Auberdine") == "nightelf"
    assert AA.building_style("Shadowprey Village: trollshop01") == "troll"
    assert AA.building_style("Goldshire: goldshireblacksmith") == "human"


def test_the_crops_are_in_their_blocks():
    t = _table()
    models = AA.wmos()
    blocks = {b[0]: b for g in models.values() for _i, bl in g for b in bl}
    assert t["styles"] and t["maps"]
    for name, (wmo, size, sw) in t["styles"].items():
        assert size in AA.SIZES and 1 <= len(sw) <= AA.SWATCHES, name
        own = {b[0] for _i, bl in models[wmo] for b in bl}
        for fid, x, y, w, h in sw:
            assert fid in own, (name, fid)  # (the style's own model's art)
            assert (w, h) == blocks[fid][3:5], (name, fid)
            assert 0 <= x and x + size <= w and 0 <= y and y + size <= h, (name, fid, x, y)
    for cont, m in t["maps"].items():
        for key, style in m.items():
            assert style in t["styles"], (key, style)


def test_the_table_is_small():
    assert AA.FILE.stat().st_size < 6 * 1024


def test_picking_is_stable_and_takes_clean_floor_only():
    rng = np.random.default_rng(3)
    im = np.zeros((128, 128, 4), np.uint8)
    im[..., 3] = 255
    im[..., :3] = (110, 90, 70)
    im[..., :3] = np.clip(im[..., :3].astype(int) + rng.integers(-6, 7, (128, 128, 1)), 0, 255)
    im[:, 70:, :3] = (40, 90, 160)  # (water: never)
    im[60:64, :, :3] = (10, 10, 10)  # (a dark wall: never)
    got = AA.pick([(1, 0, 0, 128, 128)], lambda f: im)
    assert got == AA.pick([(1, 0, 0, 128, 128)], lambda f: im)
    size, sw = got
    ok = AA.clean(im)
    for fid, x, y, w, h in sw:
        assert ok[y - AA.MARGIN:y + size + AA.MARGIN, x - AA.MARGIN:x + size + AA.MARGIN].all()
    # (a block whose image isn't its listed size is never used)
    assert AA.pick([(1, 0, 0, 64, 64)], lambda f: im) is None


def test_no_texture_file_ships_for_it():
    # (the game's art by fileID only: no new texture files in the addon for the auto maps)
    names = [p.name.lower() for p in ADDON_DIR.rglob("*") if p.suffix.lower() in (".tga", ".blp", ".png")]
    assert not any("autoart" in n or "automap" in n or "interiorart" in n for n in names)
    src = (ADDON_DIR / "Data" / "AutoArt.lua").read_text(encoding="utf-8")
    assert "Interface" not in src and ".tga" not in src and ".blp" not in src


# ---------------------------------------------------------------------------------------------- the addon
def _layout(lua, ns, cont, key, floor=None, zoom=CLOSE, rot=0.0, outline=True):
    G = ns.GPS
    art = G.AutoArt(cont, key)
    cx, cy = (art.x0 + art.x1) / 2, (art.y0 + art.y1) / 2
    q = G.LayoutAutoMap(lua.eval("{}"), cx, cy, art, floor, rot, zoom, 225, outline)
    return art, [q[i] for i in range(1, len(q) + 1)]


def test_a_cell_drawn_map_uses_the_game_s_own_art_by_file_id(game):  # noqa: F811
    lua, ns = game
    G = ns.GPS
    t = _table()
    st = t["styles"][t["maps"][0][STONESPLINTER]]
    fids = {sw[0] for sw in st[2]}
    art, q = _layout(lua, ns, 0, STONESPLINTER)
    laid = [x for x in q if not isinstance(x[1], str)]
    assert laid and {x[1] for x in laid} <= fids  # (numbers: the game's own blocks, nothing of ours)
    assert all(x[1] == G.AUTO_TEX for x in q if isinstance(x[1], str))  # (and our plain white for lines and shadows)
    size = st[1]
    for x in laid:
        sw = next(s for s in st[2] if s[0] == x[1])
        lo, hi = sw[1] / sw[3], (sw[1] + size) / sw[3]
        assert all(lo <= x[k] <= hi for k in (7, 8)), (x[7], x[8])  # (TexCoords inside the swatch)
        lo, hi = sw[2] / sw[4], (sw[2] + size) / sw[4]
        assert all(lo <= x[k] <= hi for k in (9, 10))
    # (mirrored every other tile: both ways along X)
    assert any(x[7] < x[8] for x in laid) and any(x[7] > x[8] for x in laid)
    # (the wall shadows: black gradients; the wall line: the outline's first ring full dark)
    shades = [x for x in q if x.grad is not None]
    assert shades and all(x.grad[4][1] == 0 for x in shades)
    assert any(x.outline and x.tint[4] == 1 for x in q)
    # (heading-up: the pieces turn with the map as the plain quads do)
    _a, turned = _layout(lua, ns, 0, STONESPLINTER, rot=0.7)
    assert all(abs(x[6] - (math.pi / 2 + 0.7)) < 1e-9 for x in turned if not isinstance(x[1], str))


def test_the_floors_are_told_apart(game):  # noqa: F811
    lua, ns = game
    G = ns.GPS
    art, every = _layout(lua, ns, 1, AUBERDINE_INN)
    laid = [x for x in every if not isinstance(x[1], str)]
    lows = {x.tint[1] for x in laid if x[11] == -1}
    highs = {x.tint[1] for x in laid if x[11] == 2}
    assert lows and highs and max(lows) < max(highs)  # (the upper floor lighter)
    assert any(x[11] == 1 and x.tint and x.tint[1] == 0 and x.tint[4] < 1 for x in every)  # (its shadow on the lower)
    _a, one = _layout(lua, ns, 1, AUBERDINE_INN, floor=1)
    faint = [x for x in one if isinstance(x[1], str) and x.tint and x.tint[4] == G.AUTO_FAINT_ALPHA]
    assert faint and all(x.tint[1] == G.AUTO_GHOST[1] and x.tint[3] == G.AUTO_GHOST[3] for x in faint)  # (the other floor faint gray)
    assert all(x.tint[1] == x.tint[2] for x in one if not isinstance(x[1], str))


def test_the_wall_runs_follow_the_cells(game):  # noqa: F811
    lua, ns = game
    G = ns.GPS
    art = G.AutoArt(1, AUBERDINE_INN)
    text = A.FILE.read_text(encoding="utf-8")
    row = re.search(r'\{ "%s", .*$' % AUBERDINE_INN, text, re.M).group(0)
    for i, packed in enumerate(re.findall(r'\{ [-\d.]+, [-\d.]+, "([^"]*)" \}', row), start=1):
        v = A.unpack(packed)
        cells = set()
        for k in range(0, len(v), 4):
            r, c, h, w = v[k:k + 4]
            cells |= {(rr, cc) for rr in range(r, r + h) for cc in range(c, c + w)}
        edges = sum((r + dr, c + dc) not in cells for r, c in cells for dr, dc in ((1, 0), (-1, 0), (0, 1), (0, -1)))
        walls = G.AutoWalls(art, i)
        runs = [walls[j] for j in range(1, len(walls) + 1)]
        length = sum(runs[j + 3] if runs[j + 4] <= 2 else runs[j + 2] for j in range(0, len(runs), 5))
        assert length == pytest.approx(edges * 2)  # (every cell edge with no cell past it, 2 yd each)


def test_the_biggest_cave_stays_under_the_cap(game):  # noqa: F811
    lua, ns = game
    G = ns.GPS
    cont, key = _biggest()
    for zoom in (CLOSE, 150, G.INTERIOR_MAX_ZOOM):
        art, q = _layout(lua, ns, cont, key, zoom=zoom)
        laid = [x for x in q if not isinstance(x[1], str)]
        if laid:
            assert len(laid) == G.autoArtPieces <= G.AUTO_ART_MAX_PIECES, zoom
        else:  # (past the cap: the plain fill, never a partial one)
            assert G.autoArtPieces > G.AUTO_ART_MAX_PIECES, zoom
        shades = sum(1 for x in q if x.grad is not None)
        assert shades <= G.AUTO_ART_MAX_STRIPS
        print(f"{key} at {zoom} yd: {G.autoArtPieces} pieces, {len(q)} quads")
    # (at the closest zoom it is textured)
    _a, q = _layout(lua, ns, cont, key, zoom=CLOSE)
    assert any(not isinstance(x[1], str) for x in q)


def test_the_option_off_gives_the_plain_look(game):  # noqa: F811
    lua, ns = game
    G = ns.GPS
    st = ns.settings.gps
    assert st.texturedInteriors is not False  # (on by default)
    st.texturedInteriors = False
    try:
        for cont, key in ((0, STONESPLINTER), (1, AUBERDINE_INN)):
            _a, q = _layout(lua, ns, cont, key)
            assert q and all(x[1] == G.AUTO_TEX and x.grad is None for x in q)
    finally:
        st.texturedInteriors = True


def test_a_file_the_client_can_t_load_gives_the_plain_look(game):  # noqa: F811
    lua, ns = game
    G = ns.GPS
    art = G.AutoArt(0, STONESPLINTER)
    st = G.AutoArtStyle(art)
    fid = st[3][1]
    lua.execute(f"AGPS_NS.GPS.autoTexOk[{fid}] = false")
    art.style = None
    try:
        _a, q = _layout(lua, ns, 0, STONESPLINTER)
        assert q and all(x[1] == G.AUTO_TEX for x in q)
    finally:
        lua.execute(f"AGPS_NS.GPS.autoTexOk[{fid}] = nil")
        art.style = None


def test_nothing_is_laid_again_while_the_view_is_still(game):  # noqa: F811
    lua, ns = game
    G = ns.GPS
    lua.execute("""
      AGPS_AUTO_LAYOUTS = 0
      local G = AGPS_NS.GPS
      AGPS_REAL_LAYOUT = G.LayoutAutoMap
      G.LayoutAutoMap = function(...) AGPS_AUTO_LAYOUTS = AGPS_AUTO_LAYOUTS + 1 return AGPS_REAL_LAYOUT(...) end
    """)
    zoom = ns.settings.gps.zoom
    try:
        assert G.ShowCave(0, STONESPLINTER)
        ns.settings.gps.zoom = CLOSE
        lua.execute("AGPS_T = AGPS_T + 1")
        G.Update()
        assert G.shownView.cave is not None and str(G.shownView.cave.key) == STONESPLINTER
        first = lua.eval("AGPS_AUTO_LAYOUTS")
        assert first >= 1
        for _ in range(5):
            lua.execute("AGPS_T = AGPS_T + 0.05")
            G.Update()
        assert lua.eval("AGPS_AUTO_LAYOUTS") == first  # (each frame: the quads kept, nothing laid)
    finally:
        lua.execute("AGPS_NS.GPS.LayoutAutoMap = AGPS_REAL_LAYOUT")
        ns.settings.gps.zoom = zoom
        G.Follow()
        G.Update()
