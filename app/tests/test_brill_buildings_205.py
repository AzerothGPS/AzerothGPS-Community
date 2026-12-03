"""Brill's buildings (1.4.5, item 205, Kooki3z 2026-12-02 in Brill: "here routing tries to go through the building, might
be resolved by 2yd grid for brill though"). The world grid's 8.33 yd cells straddle the town hall's, the inn's and the
houses' walls, and its walks went straight through them. Brill is a fine 2 yd patch now (finepatch.WALLED), held in item
164 batch 4 / item 195 for the coverage sample: its First Aid trainer, downstairs in the inn at the ground's height, was
walked to upstairs (FinePatch.lua's FP.FenceZ took the ground's height for "no height", Dalaran's platform rule). Its
fence holds the buildings too (finepatch.WALLED_ROOFED: the coarse cells under the models' roofs), so a walk through the
town goes round them and a leg ending in one walks in by its door (on the building's own grid where it has one,
BuildingGrid.lua's, else the patch); the fence is marked `ground`, so FenceZ keeps an end's height at the ground
floor."""

from __future__ import annotations

import math

import pytest

from azerothgps import buildinggrid as BGP
from azerothgps import finepatch as FP

pytest.importorskip("lupa.lua51")

BRILL = 1000 + [w[1] for w in FP.WALLED].index("Brill") + 1
# (the buildings' insides, a few yards in from their walls: the patch's grid under the models' roofs, item 205's bake)
TOWN_HALL = (2292.0, 264.0, 2322.0, 302.0)  # (Magistrate Sevren's)
INN = (2245.0, 232.0, 2290.0, 254.0)  # (the Gallows' End Tavern)
HOUSE_NW = (2221.0, 312.0, 2240.0, 340.0)
HOUSE_N = (2249.0, 322.0, 2268.0, 350.0)  # (the apothecaries', Zachariah Post's)
BUILDINGS = {"town hall": TOWN_HALL, "inn": INN, "north-west house": HOUSE_NW, "north house": HOUSE_N}
# (through the town's middle, past its buildings: the roads in from the north, the south, the west and the east)
NORTH, SOUTH, WEST, EAST = (2265.0, 395.0), (2275.0, 185.0), (2180.0, 290.0), (2380.0, 280.0)
SEVREN = (2305.9, 265.2, 38.8)  # (Magistrate Sevren, in the town hall: its own building grid's)
ZACHARIAH = (2250.4, 328.1, 35.3)  # (Zachariah Post, in the houses north of the square: the patch's)


@pytest.fixture(scope="module")
def game():
    from azerothgps import worldcoverage as WC
    lua, ns = WC._game()
    ns.Nav.FUN = False
    ns.settings.gps.avoidHostile, ns.settings.gps.avoidHighZones = False, False
    yield lua, ns
    ns.settings.gps.finePatches = None


def _route(lua, ns, a, b, bz=None, on=True):
    ns.settings.gps.finePatches = None if on else False
    R, WG = ns.Router, ns.WorldGrid
    R.SYNC_WALKS = True
    R.Reset()
    R.ClearSegMemo()
    WG.routes, WG.order, WG.targets = lua.table(), lua.table(), lua.table()
    opts = {"offroad": True}
    if bz is not None:
        opts["tz"] = bz
    try:
        r = R.Route(0, a[0], a[1], b[0], b[1], lua.table_from(opts))
    finally:
        ns.settings.gps.finePatches = None
    assert r is not None and r != "pending" and not r.noWay
    pts = [(r.pts[i], r.pts[i + 1]) for i in range(1, len(r.pts) + 1, 2)]
    fz = [r.fz[i] for i in range(1, len(r.fz) + 1)] if r.fz else []
    return r, pts, (fz if len(fz) == len(pts) else None)


def _samples(pts, zs=None, step=1.0):
    for k, ((x1, y1), (x2, y2)) in enumerate(zip(pts, pts[1:])):
        n = max(1, math.ceil(math.hypot(x2 - x1, y2 - y1) / step))
        for q in range(n + 1):
            z = zs[k] + (zs[k + 1] - zs[k]) * q / n if zs else None
            yield x1 + (x2 - x1) * q / n, y1 + (y2 - y1) * q / n, z


def _inside(x, y, box, pad=0.0):
    return box[0] - pad <= x <= box[2] + pad and box[1] - pad <= y <= box[3] + pad


def _in_buildings(pts):
    return sorted({name for x, y, _z in _samples(pts) for name, b in BUILDINGS.items() if _inside(x, y, b)})


class _Patch:
    """Brill's shipped patch (buildinggrid.decode): its floors and their links, to follow a line over them."""

    def __init__(self):
        v = FP.shipped()[0]
        _id, self.ox, self.oy, self.oz, _yaw = next(p for p in v["p"] if p[0] == BRILL)
        d = BGP.decode(v["m"][BRILL])
        self.x0, self.y0, self.cells = d["x0"], d["y0"], d["cells"]

    def cell(self, x, y):
        return (math.floor((x - self.ox) / FP.CELL) - self.x0, math.floor((y - self.oy) / FP.CELL) - self.y0)

    def floors(self, x, y, z, dz=3.5):
        c = self.cell(x, y)
        return c, [k for k, s in enumerate(self.cells.get(c, ())) if abs(s[0] + self.oz - z) <= dz]

    def joined(self, a, ka, b, kb, depth=3):
        """Whether floor ka of cell a reaches floor kb of cell b in `depth` steps over the links (either way)."""
        from azerothgps import citygrid as CGP

        def walk(src, k0, dst, k1):
            seen, front = {(src, k0)}, [(src, k0)]
            for _ in range(depth):
                nxt = []
                for c, k in front:
                    for d, (dx, dy) in enumerate(CGP.DIRS):
                        t = self.cells[c][k][4][d]
                        m = ((c[0] + dx, c[1] + dy), t - 1)
                        if t and m[0] in self.cells and m not in seen:
                            if m == (dst, k1):
                                return True
                            seen.add(m)
                            nxt.append(m)
                front = nxt
            return False
        return walk(a, ka, b, kb) or walk(b, kb, a, ka)

    def walls_crossed(self, pts, zs, near):
        """The spots where the line steps between the patch's floors with no link (a wall), within `near`'s boxes."""
        out, prev = [], None
        for x, y, z in _samples(pts, zs, 0.5):
            if z is None or not any(_inside(x, y, b, 3.0) for b in near):
                prev = None
                continue
            c, ks = self.floors(x, y, z)
            if not ks:
                prev = None
                continue
            if prev and prev[0] != c and not any(self.joined(prev[0], a, c, b) for a in prev[1] for b in ks):
                out.append((round(x, 1), round(y, 1), round(z, 1)))
            prev = (c, ks)
        return out


def test_brill_is_a_fine_patch_with_its_buildings_fenced(game):
    lua, ns = game
    assert "Brill" in [w[1] for w in FP.WALLED] and "Brill" not in [w[1] for w in FP.WALLED_HELD]
    assert "Brill" in FP.WALLED_OPEN and "Brill" in FP.WALLED_ROOFED
    F = ns.FinePatch.Fences(0)
    assert F and F.ground[BRILL]
    for name, b in BUILDINGS.items():
        mid = ((b[0] + b[2]) / 2, (b[1] + b[3]) / 2)
        assert ns.FinePatch.FenceAt(0, *mid) == BRILL, name
    # (the town square and the roads through it are the world grid's)
    for x, y in ((2275.0, 275.0), (2265.0, 300.0), (2250.0, 290.0), NORTH, SOUTH, WEST, EAST):
        assert not ns.FinePatch.FenceAt(0, x, y), (x, y)


@pytest.mark.parametrize("a, b", [(NORTH, SOUTH), (WEST, EAST), (SOUTH, (2280.3, 362.3))])
def test_through_brill_s_middle_round_its_buildings_not_through_them(game, a, b):
    lua, ns = game
    r, pts, _zs = _route(lua, ns, a, b)
    assert _in_buildings(pts) == [], r.length


def test_with_the_patch_off_the_world_grid_s_walk_went_through_them(game):
    # (as reported: the 8.33 yd grid alone walks through the buildings on these trips; with the patch they go round,
    # their lengths before and after printed)
    lua, ns = game
    through = []
    for a, b in ((NORTH, SOUTH), (WEST, EAST), (SOUTH, (2280.3, 362.3))):
        r0, p0, _ = _route(lua, ns, a, b, on=False)
        r1, _p1, _ = _route(lua, ns, a, b)
        print(f"{a} -> {b}: {r0.length:.0f} yd off, {r1.length:.0f} yd on; off through {_in_buildings(p0)}")
        through += _in_buildings(p0)
    assert through


@pytest.mark.parametrize("start, who", [(WEST, SEVREN), (WEST, ZACHARIAH), (EAST, ZACHARIAH)])
def test_into_a_building_by_its_door_not_through_its_walls(game, start, who):
    # (a building with its own grid, BuildingGrid.lua's (the inn, the town hall), is walked on that first, its stairs
    # said, the walk to its door kept out of the other buildings (FP.FenceFor); the patch's for the rest: either way in
    # by its door, never through another building, and on the patch every step near it over the patch's links. From the
    # west the walk to Sevren went through the houses)
    lua, ns = game
    r, pts, zs = _route(lua, ns, start, who[:2], who[2])
    assert r.buildingGrid or r.finePatch
    assert math.dist(pts[-1], who[:2]) < 3 and zs and abs(zs[-1] - who[2]) < 3, (pts[-1], zs and zs[-1])
    own = [name for name, b in BUILDINGS.items() if _inside(who[0], who[1], b)]
    assert [name for name in _in_buildings(pts) if name not in own] == []
    if r.finePatch:
        near = (who[0] - 15.0, who[1] - 15.0, who[0] + 15.0, who[1] + 15.0)
        crossed = _Patch().walls_crossed(pts, zs, [near])
        assert crossed == [], crossed[:6]


def test_the_first_aid_trainer_downstairs_is_walked_to_on_its_floor(game):
    # (the coverage sample's stop that held Brill: the patch's walk ended upstairs, 42.5 for 34.3)
    lua, ns = game
    from azerothgps import worldcoverage as WC
    d = [d for d in WC.stops(ns) if d["name"] == "Brill First Aid Trainer"]
    assert len(d) == 1
    assert abs(ns.FinePatch.FenceZ(0, d[0]["x"], d[0]["y"], d[0]["z"]) - d[0]["z"]) < 1.5
    row = WC.check_world(lua, ns, d[0])
    assert not WC.failed(row), row["issues"]
    # (Dalaran's platform rule kept: a label there with the ground's height is on the street, 40-60 yd over it)
    gz = ns.Router.GroundZ(0, 262.1, 232.6)
    assert ns.FinePatch.FenceZ(0, 262.1, 232.6, gz) > 90
