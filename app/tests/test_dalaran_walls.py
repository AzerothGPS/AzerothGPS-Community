"""1.4.4: Dalaran's walls (Kooki3z 2026-11-28, the SPF comparison's "Misty Shore -> Eclipse with Shears": "Ours fails
once inside of Dalaran, tries to go over walls"; Shortest Path's way, in by the south gate, walked). WoW Forever's
Dalaran is one model whose streets lie 40-60 yd over the old crater's ground. The world grid (8.33 yd) walked that ground
under the city, reached by drops off the bank, and a shop's map label, with no height of its own, took the ground's
height (Data/Heights.lua): the route dropped off the bank and ran under the city's buildings to the spot under the shop.
Now the town is one fine 2 yd patch (finepatch.WALLED) with a fence the world grid's walks never step into from outside:
a leg into the town walks the patch from a door outside the fence, in by the town's gates, to the patch's floor over the
label (FP.FenceZ); a walk past the town goes round it."""

from __future__ import annotations

import math

import pytest

from azerothgps import finepatch as FP

lupa = pytest.importorskip("lupa.lua51")

MISTY_SHORE = (683.3, -16.7)  # (the trip's start, Alterac Mountains 28.6, 43.8)
ECLIPSE_WITH_SHEARS = (262.1, 232.6)  # (Data/Pois.lua's label, Alterac Mountains 19.7, 66.3: no height)
SOUTH_GATE = (5.0, 214.0)  # (the ramp up to the city's south gate: Shortest Path's way in, walked in game)
STREET_Z = 90.0  # yards: the city's streets are 97-110; the crater's ground under them 42-60
ROUND_A, ROUND_B = (330.0, 62.0), (300.0, 700.0)  # (the land east and west of the city: the straight line crosses it)


def _dalaran_shipped() -> bool:
    import re
    from azerothgps import worldbake as WB
    p = WB.addons_root() / "AzerothGPS" / "Data" / FP.INDEX
    return p.exists() and re.search(r'name = "Dalaran"', p.read_text(encoding="utf-8")) is not None


pytestmark = pytest.mark.skipif(not _dalaran_shipped(), reason="Dalaran's patch not shipped")


@pytest.fixture(scope="module")
def game():
    from azerothgps import worldcoverage as WC
    lua, ns = WC._game()
    ns.Nav.FUN = False
    ns.settings.gps.avoidHostile, ns.settings.gps.avoidHighZones = False, False
    yield lua, ns
    ns.settings.gps.worldGrid = False
    ns.settings.gps.cityGrid = False


def _route(lua, ns, a, b, **opts):
    R = ns.Router
    R.SYNC_WALKS = True
    R.Reset()
    R.ClearSegMemo()
    o = lua.table_from(dict({"offroad": True}, **opts))
    r = R.Route(0, a[0], a[1], b[0], b[1], o)
    assert r is not None and r != "pending" and not r.noWay
    pts = [(r.pts[i], r.pts[i + 1]) for i in range(1, len(r.pts) + 1, 2)]
    fz = [r.fz[i] for i in range(1, len(r.fz) + 1)] if r.fz else []
    return r, pts, fz


def _samples(pts, step=1.0):
    for (x1, y1), (x2, y2) in zip(pts, pts[1:]):
        n = max(1, math.ceil(math.hypot(x2 - x1, y2 - y1) / step))
        for q in range(n + 1):
            yield x1 + (x2 - x1) * q / n, y1 + (y2 - y1) * q / n


def _dist_to(pts, p):
    best = math.inf
    for (x1, y1), (x2, y2) in zip(pts, pts[1:]):
        dx, dy = x2 - x1, y2 - y1
        L2 = dx * dx + dy * dy
        t = 0.0 if L2 == 0 else max(0.0, min(1.0, ((p[0] - x1) * dx + (p[1] - y1) * dy) / L2))
        best = min(best, math.hypot(x1 + t * dx - p[0], y1 + t * dy - p[1]))
    return best


def test_the_fence_is_shipped_and_holds_the_city_not_its_approaches(game):
    lua, ns = game
    FPL = ns.FinePatch
    F = FPL.Fences(0)
    assert F and F.boxes[1].name == "Dalaran"
    assert FPL.FenceAt(0, *ECLIPSE_WITH_SHEARS)
    for x, y in (MISTY_SHORE, ROUND_A, ROUND_B, (-45.0, 163.0)):  # (by the ramp up to the south gate)
        assert not FPL.FenceAt(0, x, y), (x, y)
    # (the label's height: the street over it, not the crater's ground Data/Heights.lua gives)
    gz = ns.Router.GroundZ(0, *ECLIPSE_WITH_SHEARS)
    assert gz < 60
    z = FPL.FenceZ(0, ECLIPSE_WITH_SHEARS[0], ECLIPSE_WITH_SHEARS[1], gz)
    assert z is not None and z >= STREET_Z


def test_misty_shore_to_eclipse_with_shears_goes_in_by_the_south_gate_on_the_patch_s_floors(game):
    # (the trip as the SPF comparison ran it: on foot, no height for the label)
    lua, ns = game
    st = dict(ns.FinePatch.stats)
    r, pts, fz = _route(lua, ns, MISTY_SHORE, ECLIPSE_WITH_SHEARS)
    assert r.finePatch and ns.FinePatch.stats.legs > st["legs"]
    assert math.dist(pts[-1], ECLIPSE_WITH_SHEARS) < 3
    assert fz and fz[-1] >= STREET_Z, fz[-3:]  # (on the street, not under the city)
    assert _dist_to(pts, SOUTH_GATE) <= 20, "not in by the south gate"
    # (inside the fence every yard of the line is over the patch's floors, at the line's height: never through a wall,
    # a building or under the platform; the 1.4.3 line dropped to 43 yd under the city's buildings)
    FPL, BG, CG = ns.FinePatch, ns.BuildingGrid, ns.CityGrid
    reg = FPL.Region(0, *ECLIPSE_WITH_SHEARS)
    pid = FPL.FenceAt(0, *ECLIPSE_WITH_SHEARS)
    p = next(reg.places[i] for i in range(1, len(reg.places) + 1) if reg.places[i].v == pid)
    c = FPL.Grid(p)
    zs = fz if len(fz) == len(pts) else None
    inside = 0
    bad = []
    for k, ((x1, y1), (x2, y2)) in enumerate(zip(pts, pts[1:])):
        n = max(1, math.ceil(math.hypot(x2 - x1, y2 - y1)))
        for q in range(n + 1):
            x, y = x1 + (x2 - x1) * q / n, y1 + (y2 - y1) * q / n
            if not FPL.FenceAt(0, x, y):
                continue
            inside += 1
            lx, ly = BG.ToFrame(p, x, y)
            ci = CG.CellAt(c, lx, ly)
            floors = [CG.Z(c, CG.First(c, ci) + kk) + p.z for kk in range(CG.Count(c, ci))] if ci is not None else []
            want = zs[k] + (zs[k + 1] - zs[k]) * q / n if zs else None
            if not floors or (want is not None and min(abs(f - want) for f in floors) > 6):
                bad.append((round(x, 1), round(y, 1), want and round(want, 1), [round(f, 1) for f in floors]))
    assert inside > 50
    assert not bad, bad[:8]
    # (and across none of the shipped walls)
    P = ns.Passability
    for (x1, y1), (x2, y2) in zip(pts, pts[1:]):
        assert not P.CrossesWall(0, x1, y1, x2, y2), ((x1, y1), (x2, y2))


def test_a_walk_past_dalaran_goes_round_its_walls(game):
    lua, ns = game
    r, pts, _fz = _route(lua, ns, ROUND_A, ROUND_B)
    fenced = [(round(x), round(y)) for x, y in _samples(pts, 2.0) if ns.FinePatch.FenceAt(0, x, y)]
    assert not fenced, fenced[:8]


def test_with_fine_patches_off_there_is_no_fence(game):
    lua, ns = game
    st = ns.settings.gps
    try:
        st.finePatches = False
        assert ns.FinePatch.FenceAt(0, *ECLIPSE_WITH_SHEARS) is None
        assert ns.FinePatch.FenceFor(0, ROUND_A[0], ROUND_A[1], ROUND_B[0], ROUND_B[1]) is None
    finally:
        st.finePatches = None


def test_fence_text_reads_back():
    cells = {(3, 4), (3, 5), (3, 6), (5, 5), (4, 4), (-2, -7)}
    assert FP.fence_cells_of(FP.fence_text(cells)) == cells
    assert FP.fence_cells_of("") == set()
