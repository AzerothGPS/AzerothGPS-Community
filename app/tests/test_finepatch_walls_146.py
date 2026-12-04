"""A fine patch's routes keep to the model walls (1.4.6, Kooki3z 2026-12-01 at Hammerfall: "seems we missed some
walls"). Hammerfall is a closed 2 yd fine patch (item 193), and its bake's Recast mesh has the thin palisade and iron
fence as no obstacle: the routes in it went through them where the world grid's own (its links spliced at the model
walls, item 140) didn't. The patch's links across a model wall's outline are cut when it's first used, and the
string-pulled lines never cross one (FinePatch.lua's FP.CutModelWalls, CityGrid.lua's CG.Line); the outlines are open
at the gates, so the walks go round to one. And the world grid's walk to the patch's door: its line from the step before
straight to the door cut the palisade's corner by the south gate's post (WorldGrid.lua's WG.Pull: an end by a model wall
keeps its surface's point as a step)."""

import math

import pytest

pytest.importorskip("lupa.lua51")

WEST = (72.2, 31.9)  # (his first screenshot: outside the west palisade)
FENCE = (73.6, 37.2)  # (his second: by the iron fence)
SOUTH = (-1075.0, -3518.8)  # (world yards: south of the town, the world grid's walk to the south gate's door)


@pytest.fixture(scope="module")
def game():
    from azerothgps import worldcoverage as WC
    lua, ns = WC._game()
    ns.Nav.FUN = False
    ns.settings.gps.avoidHostile, ns.settings.gps.avoidHighZones = False, False
    ns.settings.gps.finePatches = None
    return lua, ns


def _world(lua, ns, m):
    if abs(m[0]) > 100:
        return m
    s = ns.Import.ToStop(lua.eval("{ mapID = 1417, x = %f, y = %f }" % m))
    s = s[0] if isinstance(s, tuple) else s
    return (s.x, s.y)


def _npc(ns, name):
    for n in ns.Layers.ShippedNpcs()[0].values():
        if str(n.name) == name:
            return (n.spawns[2], n.spawns[3], n.spawns[4])
    raise AssertionError(name)


def _crossings(ns, cont, pts):
    P = ns.Passability
    return [(pts[i], pts[i + 1]) for i in range(len(pts) - 1)
            if P.CrossesModelWall(cont, pts[i][0], pts[i][1], pts[i + 1][0], pts[i + 1][1])]


@pytest.mark.parametrize("spot, who", [(WEST, "Urda"), (WEST, "Innkeeper Adegwa"), (WEST, "Drum Fel"),
                                       (FENCE, "Tor'gan"), (SOUTH, "Mu'uta")])
def test_hammerfall_s_routes_never_cross_its_walls(game, spot, who):
    lua, ns = game
    R = ns.Router
    a, b = _world(lua, ns, spot), _npc(ns, who)
    R.SYNC_WALKS = True
    R.Reset()
    R.ClearSegMemo()
    r = R.Route(0, a[0], a[1], b[0], b[1], lua.table_from({"offroad": True, "tz": b[2]}))
    assert r is not None and r != "pending" and not r.noWay
    assert r.finePatch
    pts = [(r.pts[i], r.pts[i + 1]) for i in range(1, len(r.pts) + 1, 2)]
    assert math.dist(pts[-1], b[:2]) < 5, (who, pts[-1])
    assert not _crossings(ns, 0, pts), (who, _crossings(ns, 0, pts))


def test_the_patch_s_links_across_a_wall_are_cut(game):
    lua, ns = game
    FP = ns.FinePatch
    a = _world(lua, ns, WEST)
    reg = FP.Region(0, a[0], a[1])
    p = next(p for p in reg.places.values() if p.wx0 <= a[0] < p.wx1 and p.wy0 <= a[1] < p.wy1)
    c = FP.Grid(p)
    assert c.modelWalls
    # (no link of the patch crosses an outline: every surface's, every direction)
    CG, BG, P = ns.CityGrid, ns.BuildingGrid, ns.Passability
    DX, DY = (1, 0, -1, 0, 1, -1, -1, 1), (0, 1, 0, -1, 1, 1, -1, -1)
    bad = 0
    for ci in range(c.w * c.h):
        f = CG.First(c, ci)
        for k in range(CG.Count(c, ci)):
            s = f + k
            sx, sy = BG.ToWorld(p, *CG.Pt(c, s, ci))
            for d in range(1, 9):
                kk = CG.Link(c, s, d)
                if kk:
                    nci = (ci // c.h + DX[d - 1]) * c.h + ci % c.h + DY[d - 1]
                    tx, ty = BG.ToWorld(p, *CG.Pt(c, CG.First(c, nci) + kk - 1, nci))
                    bad += bool(P.CrossesModelWall(0, sx, sy, tx, ty))
    assert bad == 0
