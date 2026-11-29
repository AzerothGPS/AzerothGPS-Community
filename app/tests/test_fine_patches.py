"""1.4.3, item 146: fine 2 yd walk-grid patches where the world grid's 8.33 yd cells fail (finepatch.py, FinePatch.lua;
Kooki3z 2026-11-27: "queue it for 1.4.3"). The shipped patches' data (each region folder's Patches.lua, listed in its
toc, the bake's stamp, read back as the addon reads them) and their routing: a leg whose end is on a patch's floor the
coarse grid doesn't serve goes through the patch's door; one on a floor the coarse grid serves is the coarse grid's,
as before; the option off, never a patch."""

from __future__ import annotations

import math

import pytest

from azerothgps import buildinggrid as BGP
from azerothgps import citygrid as CGP
from azerothgps import finepatch as FP
from azerothgps import worldbake as WB


def _toy():
    """A 6 x 4 cell patch: a slope of one floor and a ledge over its east half, linked as the bake links them."""
    surf, links = {}, {}
    for i in range(6):
        for j in range(4):
            ss = [[100.0 + i * 0.5, {1}, (i + 0.5) * FP.CELL + 1000.0, (j + 0.5) * FP.CELL - 200.0]]
            if i >= 3:
                ss.append([110.0 + j * 0.25, {2}, (i + 0.5) * FP.CELL + 1000.0, (j + 0.5) * FP.CELL - 200.0])
            surf[(i, j)] = ss
    for (i, j), ss in surf.items():
        for k in range(len(ss)):
            row = []
            for dx, dy in CGP.DIRS:
                tt = surf.get((i + dx, j + dy))
                row.append(k if tt and k < len(tt) else (0 if tt else -1))
            links[(i, j, k)] = row
    g = FP.FineGrid(1, (30, 41), 1000.0, -200.0, 6, 4, surf, links)
    g.flags = {n: (FP.F_DOOR | FP.F_OK if n[0] == 0 else 0) for n in g.nodes()}
    return g


def test_a_patch_s_string_reads_back_as_the_addon_reads_it():
    g = _toy()
    s, (ox, oy, oz) = FP.encode(g)
    assert s.startswith("0,0,6,4|")
    assert (ox, oy) == (1000.0, -200.0) and oz == 98.0
    d = BGP.decode(s)
    for (i, j), ss in g.surf.items():
        got = d["cells"][(i, j)]
        assert [round(z + oz, 2) for z, *_r in got] == [round(q[0] * 4) / 4 for q in ss]
        assert [f for _z, f, *_r in got] == [g.flags[(i, j, k)] for k in range(len(ss))]
    # (the links: to the same floor's neighbor, the ledge's own over the slope's east half)
    _z, _f, _ox, _oy, lk = d["cells"][(4, 1)][1]
    assert lk[0] == 2 and lk[2] == 2  # (east and west on the ledge: the neighbors' second surface)


def test_pruned_patches_keep_their_links_to_what_is_kept():
    g = _toy()
    keep = {n for n in g.nodes() if n[2] == 0}
    p = FP.prune(g, keep)
    assert all(len(ss) == 1 for ss in p.surf.values())
    assert all(all(t in (-1, 0) for t in row) for row in p.links.values())


def test_the_shipped_patches_are_of_this_bake_and_their_boxes_listed():
    data = FP.shipped()
    if not data:
        pytest.skip("no patches shipped")
    root = WB.addons_root()
    toc = (root / FP.FOLDER / f"{FP.FOLDER}.toc").read_text(encoding="utf-8").splitlines()
    assert "## LoadOnDemand: 1" in toc and "## Dependencies: AzerothGPS" in toc
    boxes = FP.shipped_boxes()
    stamp = FP.bake_stamp()
    total = 0
    for c, reg in data.items():
        assert f"Patches{c}.lua" in toc
        assert reg["bake"] == stamp and boxes[c][0] == stamp, (c, reg["bake"], stamp)
        assert len(boxes[c][1]) == len(reg["p"])
        for (pid, x, y, _z, yaw), (bx0, by0, bx1, by1) in zip(reg["p"], boxes[c][1]):
            assert yaw == 180 and pid in reg["m"]
            d = BGP.decode(reg["m"][pid])
            assert d["x0"] == 0 and d["y0"] == 0
            doors = sum(1 for ss in d["cells"].values() for _z2, f, *_r in ss if f & FP.F_DOOR)
            assert doors > 0, (c, pid)
            # (its box in the index: the placement's corner and its cells)
            assert abs(bx0 - x) < 0.1 and abs(by0 - y) < 0.1
            assert abs(bx1 - (x + d["w"] * FP.CELL)) < 0.1 and abs(by1 - (y + d["h"] * FP.CELL)) < 0.1
        total += sum(len(s) for s in reg["m"].values())
    print(f"{sum(len(r['p']) for r in data.values())} patches, {total / 1e6:.2f} MB")


def test_the_patches_folder_ships_with_the_regions_and_the_index_with_the_addon():
    # (the release zip and the install take every AzerothGPS_WG* folder whole: test_world_grid.py's release_zip test;
    # the index is one of the addon's own Data files, in its toc)
    from azerothgps.paths import ADDON_DIR
    assert FP.FOLDER.startswith("AzerothGPS_WG")
    if FP.shipped():
        assert (ADDON_DIR.parent / FP.FOLDER).is_dir()
    toc = (ADDON_DIR / "AzerothGPS.toc").read_text(encoding="utf-8").splitlines()
    assert r"Data\FinePatches.lua" in toc and "FinePatch.lua" in toc
    assert toc.index(r"Data\FinePatches.lua") < toc.index("FinePatch.lua")
    # (the region folders don't hold patches: a trip near none never loads them)
    assert not list(ADDON_DIR.parent.glob("AzerothGPS_WG*_*_*/Patches*.lua"))


# --- the addon's side ---------------------------------------------------------------------------------------------------

lupa = pytest.importorskip("lupa.lua51")


@pytest.fixture(scope="module")
def game():
    from azerothgps import worldcoverage as WC
    lua, ns = WC._game()
    yield lua, ns
    ns.settings.gps.worldGrid = False
    ns.settings.gps.cityGrid = False


WOODPAW_MOUTH = (1, -4831.0, 851.0, 138.8)
WOODPAW_IN = (1, -4853.0, 885.0, 137.0)  # (the cave sweep's stop inside it)
WOODPAW_VALLEY = (-4722.3, 683.1)  # (the cave sweep's start, 200 yd out)


def test_every_shipped_patch_decodes_in_the_addon(game):
    lua, ns = game
    FPL = ns.FinePatch
    n = 0
    for c, reg in FP.shipped().items():
        _pid, x, y, _z, _yaw = reg["p"][0]
        r = FPL.Region(c, x + 1, y + 1)
        assert r, c
        for i in range(1, len(r.places) + 1):
            g = FPL.Grid(r.places[i])
            assert g and g.n > 0
            n += 1
    if not n:
        pytest.skip("no patches shipped")


def test_woodpaw_den_s_mouth_on_its_ledge_is_the_patch_s(game):
    lua, ns = game
    cont, x, y, z = WOODPAW_MOUTH
    p = ns.FinePatch.Need(cont, x, y, z)
    if p is None and not FP.shipped():
        pytest.skip("no patches shipped")
    assert p is not None


def test_woodpaw_den_is_walked_into_from_the_valley_by_the_patch(game):
    # (KNOWN_NO_WAY till 1.4.3: the coarse grid has its mouth's ledge as an island of 238 surfaces; the patch's mesh,
    # from the terrain's own detail, walks the slope up to it)
    lua, ns = game
    if not FP.shipped():
        pytest.skip("no patches shipped")
    R = ns.Router
    R.SYNC_WALKS = True
    R.Reset()
    st = dict(ns.FinePatch.stats)
    cont, x, y, z = WOODPAW_IN
    r = R.Route(cont, WOODPAW_VALLEY[0], WOODPAW_VALLEY[1], x, y, lua.table_from({"tz": z}))
    assert r is not None and not r.noWay
    assert ns.FinePatch.stats.legs > st["legs"]
    pts = [(r.pts[i], r.pts[i + 1]) for i in range(1, len(r.pts) + 1, 2)]
    assert min(math.hypot(px - WOODPAW_MOUTH[1], py - WOODPAW_MOUTH[2]) for px, py in pts) <= 30
    assert r.length < 4 * math.dist(WOODPAW_VALLEY, (x, y))


def test_an_end_the_coarse_grid_serves_is_never_the_patch_s(game):
    # (the patches' floors the coarse grid serves from every side, F_OK: their legs the coarse grid's as before)
    lua, ns = game
    data = FP.shipped()
    if not data:
        pytest.skip("no patches shipped")
    FPL, CG, BG = ns.FinePatch, ns.CityGrid, ns.BuildingGrid
    checked = 0
    for c, reg in sorted(data.items()):
        _pid, x, y, _z, _yaw = reg["p"][0]
        r = FPL.Region(c, x + 1, y + 1)
        p = r.places[1]
        g = FPL.Grid(p)
        for ci in range(0, g.w * g.h, 97):
            for k in range(CG.Count(g, ci)):
                s = CG.First(g, ci) + k
                f = BG.Flags(g, s)
                px, py = CG.Pt(g, s, ci)
                wx, wy = BG.ToWorld(p, px, py)
                z = CG.Z(g, s) + p.z
                got = FPL.At(c, wx, wy, z)
                if not got or got[2] != s or got[0].v != p.v:
                    continue  # (another floor nearer, or another patch's)
                others = FPL.Needs(c, wx, wy, z)
                if f & FP.F_OK:
                    # (unless an overlapping patch's bake says the coarse grid fails there: FP.Need's rule)
                    assert (FPL.Need(c, wx, wy, z) is None) == (len(others) == 0)
                    checked += 1
                else:
                    assert FPL.Need(c, wx, wy, z) is not None and len(others) >= 1
    assert checked > 0


def test_with_the_option_off_no_patch_is_used(game):
    lua, ns = game
    if not FP.shipped():
        pytest.skip("no patches shipped")
    st = ns.settings.gps
    try:
        st.finePatches = False
        cont, x, y, z = WOODPAW_MOUTH
        assert ns.FinePatch.Need(cont, x, y, z) is None
    finally:
        st.finePatches = None
