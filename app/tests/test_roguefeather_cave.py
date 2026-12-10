"""Roguefeather Den (Thousand Needles, item 261): Kooki3z, standing in the cave's lower bend, got a route straight north
through the rock and out over the mesa ("Up 124 yd, down 185 yd"); the way out follows the S-shaped tunnel up the west
side and leaves by the opening in the north-east. Three causes:

- The start's floor (Nav.GridStart, indoors): the highest surface under the ground's height was taken, and over the
  cave the land's own surfaces (104-106.5) lie a few yards under the ground's sampled height (110): the route started up
  on the mesa, not on the cave's floor (23.5). Over a cave's grid it's now a floor WorldGrid.InCave's depth under it.
- The merge onto a road (WorldGrid.SnapRun): a road on the mesa's top runs over the tunnel, and the ride along it from
  the cave's floor took the mesa's surface 100 yd up where the tunnel bends away. A new piece never climbs more than a
  walkable slope a step now.
- The cave builder (caves.join_mouth_gaps): the cave's floor stops a cell short of the ground at its opening, so the
  tunnel's road ended 10 yd from the mouth's and the whole tunnel was left out of Caves.lua; the Router's own route (the
  world grid off) walked the terrain straight through the rock to the mouth. Now the tunnel's road joins the mouth's."""

from __future__ import annotations

import math

import numpy as np
import pytest

KEY = "cave69460539"
START = (-5556.0, -1631.0)  # (the lower bend, where Kooki3z stood: Thousand Needles about 27.3, 53.6)
STOP = (-5380.0, -1630.0)  # (down in the canyon north-east of the mesa)
WAY_IN = (-5465.0, -1648.0)  # (the cave's way in, Data/Caves.lua: the opening in the north-east)
FLOOR_Z = 23.5  # (the cave's floor at the start; the mesa's top over it is 104-158)
MAX_TICKS = 600


def _start(world_grid: bool):
    pytest.importorskip("lupa.lua51")
    from azerothgps.gameharness import start

    lua, ns = start()
    ns.Nav.FUN = False
    st = ns.settings.gps
    st.worldGrid, st.cityGrid = world_grid, world_grid
    if world_grid:
        ns.WorldGrid.Set(True)
        ns.CityGrid.Set(True)
    return lua, ns


@pytest.fixture(scope="module")
def grid_on():
    return _start(True)


@pytest.fixture(scope="module")
def grid_off():
    return _start(False)


def _settle(lua, ns, indoors=True):
    """The route from the lower bend to the stop, worked out as the game does (in slices between frames)."""
    R, N = ns.Router, ns.Nav
    lua.execute(f"IsIndoors = function() return {'true' if indoors else 'false'} end")
    if ns.WorldGrid:
        ns.WorldGrid.Reset()
    now = lua.eval("function() return os.clock() * 1000 end")
    R.Reset()
    R.SYNC_WALKS = False
    N.Clear()
    lua.execute(f"AGPS_POS = {{ {START[0]}, {START[1]}, 1 }}")
    N.SetStops(lua.eval(f"{{ {{ x = {STOP[0]}, y = {STOP[1]}, cont = 1, name = 'stop' }} }}"), False, "red")
    r = None
    t0 = float(lua.globals().AGPS_T or 0) + 1000
    try:
        for tick in range(MAX_TICKS):
            lua.execute(f"AGPS_T = {t0 + tick * 0.05}")
            r = N.Route(START[0], START[1], 1)
            t1 = now()
            while R.HasWork() and now() - t1 < 8:
                res = R.Pump(now() + 4, now)
                done, fixed = res if isinstance(res, tuple) else (res, None)
                if done:
                    N.SearchDone(fixed)
            if r and not r.pending:
                break
    finally:
        while R.HasWork():
            R.Pump(now() + 50, now)
        R.SYNC_WALKS = True
    assert r is not None and not r.pending and not r.noWay, "no route out of the cave"
    pts, zs = [], []
    for i in range(1, len(r.parts) + 1):
        p = r.parts[i]
        for k in range(1, len(p.pts) + 1, 2):
            pts.append((p.pts[k], p.pts[k + 1]))
            fz = p.fz and p.fz[(k + 1) // 2]
            zs.append(fz if isinstance(fz, (int, float)) else None)
    return r, pts, zs


def _in_cave(ns, x, y):
    return ns.WorldGrid.CaveAt(1, x, y) == KEY


def _open(ns, x, y):
    return _in_cave(ns, x, y) and ns.Passability.Overlay(1, x, y) in (0, 3)


def _into_rock(ns, pts):
    """How far into the cave's rock the route goes: of its spots over the cave's grid every yard, the farthest from
    the cave's open floor (yards; 0 when all are on it)."""
    far, at = 0.0, None
    for (x1, y1), (x2, y2) in zip(pts, pts[1:]):
        n = max(1, int(math.hypot(x2 - x1, y2 - y1)))
        for j in range(n + 1):
            x, y = x1 + (x2 - x1) * j / n, y1 + (y2 - y1) * j / n
            if not _in_cave(ns, x, y) or _open(ns, x, y):
                continue
            d = min((math.hypot(dx, dy) for dx in range(-12, 13) for dy in range(-12, 13)
                     if _open(ns, x + dx, y + dy)), default=99.0)
            if d > far:
                far, at = d, (round(x), round(y))
    return far, at


def _inside_part(pts):
    """The route up to where it comes nearest the way in (from there on it's outside, on the way out's road)."""
    best, k = 1e9, len(pts) - 1
    for i, (x, y) in enumerate(pts):
        d = math.hypot(x - WAY_IN[0], y - WAY_IN[1])
        if d < best:
            best, k = d, i
    return pts[:k + 1]


def _near(pts, spot):
    best = 1e9
    for (x1, y1), (x2, y2) in zip(pts, pts[1:]):
        n = max(1, int(math.hypot(x2 - x1, y2 - y1)))
        for j in range(n + 1):
            best = min(best, math.hypot(x1 + (x2 - x1) * j / n - spot[0], y1 + (y2 - y1) * j / n - spot[1]))
    return best


@pytest.mark.parametrize("indoors", [True, False], ids=["indoors", "outdoors"])
def test_with_the_world_grid_the_way_out_follows_the_tunnel(grid_on, indoors):
    lua, ns = grid_on
    r, pts, zs = _settle(lua, ns, indoors)
    far, at = _into_rock(ns, _inside_part(pts))
    assert far <= 3, f"{far:.1f} yd into the cave's rock at {at}"
    assert _near(pts, WAY_IN) <= 4, f"not out by the cave's opening ({_near(pts, WAY_IN):.0f} yd off)"
    # (never up onto the mesa over it: the route's heights over the cave's grid stay on its floor)
    over = [z for (x, y), z in zip(pts, zs) if z is not None and _in_cave(ns, x, y)]
    assert over and max(over) < 40, max(over)
    assert r.totalYards < 500, r.totalYards


def test_an_indoors_start_over_the_cave_is_on_its_floor(grid_on):
    """Nav.GridStart: indoors over the cave, the cave's floor, not the land's surfaces a few yards under the ground's
    sampled height (104-106.5 under 110)."""
    lua, ns = grid_on
    WG = ns.WorldGrid
    ss = WG.SurfacesAt(WG.Cont(1), *START)
    zs = sorted(ss[i].z for i in range(1, len(ss) + 1))
    assert zs[0] == pytest.approx(FLOOR_Z, abs=1) and len(zs) > 1, zs
    cands = ns.Nav.GridStart(1, START[0], START[1], ss, False, True)
    assert len(cands) == 1 and cands[1].z == pytest.approx(FLOOR_Z, abs=1), [cands[i].z for i in range(1, len(cands) + 1)]


def test_a_road_merge_never_climbs_out_of_the_cave(grid_on):
    """WorldGrid.SnapRun: the road on the mesa's top over the tunnel isn't ridden from the cave's floor (its line took
    the mesa's surface where the tunnel bends away: from 24.5 to 126.5 in one step)."""
    lua, ns = grid_on
    WG = ns.WorldGrid
    lua.execute(f"IsIndoors = function() return true end")
    WG.Reset()
    c = WG.Cont(1)
    x = lua.table(road=0.7, any=False)
    # (the pulled way as the grid walks the tunnel: the lower bend, west, up the west side, east to the opening's passage)
    way = [(-5556, -1631, 23.5), (-5539, -1621, 24.5), (-5537, -1604, 28.5), (-5512, -1587, 29.0), (-5495, -1604, 29.0),
           (-5491, -1620, 28.5), (-5470, -1629, 29.5)]
    pts = lua.table(*[v for p in way for v in p[:2]])
    hs = lua.table(*[p[2] for p in way])
    kinds = lua.table(*([ns.Router.KIND_OFFROAD or 1] * (len(way) - 1)))
    snap = WG.SnapRun(c, x, pts, kinds, hs, 1, len(way), *STOP)
    if snap is not None:
        zs = [snap.pts[i].z for i in range(1, len(snap.pts) + 1)]
        assert max(zs) < 40, zs


def test_without_the_world_grid_the_way_out_follows_the_caves_road(grid_off):
    lua, ns = grid_off
    r, pts, _ = _settle(lua, ns, True)
    far, at = _into_rock(ns, _inside_part(pts))
    assert far <= 3, f"{far:.1f} yd into the cave's rock at {at}"
    assert _near(pts, WAY_IN) <= 4, f"not out by the cave's opening ({_near(pts, WAY_IN):.0f} yd off)"


def test_the_caves_roads_reach_the_lower_bend_from_its_way_in(grid_off):
    """Data/Caves.lua: Roguefeather Den's tunnel has its road, joined to the one at its way in."""
    lua, ns = grid_off
    nodes, adj = [], {}
    for ov in ns.RoadOverlays[1].values():
        if not ov.cave:
            continue
        n = ov.n
        base = len(nodes)
        nodes += [(n[i], n[i + 1]) for i in range(1, len(n) + 1, 2)]
        for e in ov.e.values():
            a, b = base + int(e[1]) - 1, base + int(e[2]) - 1
            adj.setdefault(a, set()).add(b)
            adj.setdefault(b, set()).add(a)
    way = min(range(len(nodes)), key=lambda i: math.dist(nodes[i], WAY_IN))
    assert math.dist(nodes[way], WAY_IN) < 2
    seen, todo = {way}, [way]
    while todo:
        for b in adj.get(todo.pop(), ()):
            if b not in seen:
                seen.add(b)
                todo.append(b)
    inside = [i for i in seen if _open(ns, *nodes[i])]
    assert len(inside) >= 6, "no road through the cave from its way in"
    # (down to the lower bend's far side: the tunnel's roads reach past the start)
    assert min(nodes[i][0] for i in inside) < START[0] - 20


# ------------------------------------------------------------------------------------------- the cave builder's join


class _Ground:
    def sample(self, X, Y):
        return np.full(np.shape(X), 27.0), np.ones(np.shape(X), bool)


def _cave(gap_yd: float, rock_between=False, layered=False, dz=0.0):
    """A made-up cave for caves.join_mouth_gaps (2 yd cells, as the builder's): a tunnel's road (two nodes) ending `gap_yd`
    yards west of its mouth's road (two nodes), a seam one cell wide between them that isn't walkable (three: rock)."""
    from azerothgps.roads.graph import RoadGraph

    g = RoadGraph()
    t1, t2 = g.add_node((1.0, -41.0)), g.add_node((1.0, 1.0 - gap_yd))
    m1, m2 = g.add_node((1.0, 1.0)), g.add_node((1.0, 21.0))
    g.add_edge(t1, t2, [g.nodes[t1], g.nodes[t2]])
    g.add_edge(m1, m2, [g.nodes[m1], g.nodes[m2]])
    H, W = 80, 80
    top = np.full((H, W), 27.0)
    top[:, :38] += dz  # (the tunnel's side)
    walk = np.ones((H, W), bool)
    if rock_between:
        walk[:, 36:39] = False
    else:
        walk[:, 38] = False
    u = {"graph": g, "top": top, "has": walk.copy(), "walk": walk, "H": H, "W": W,
         "world_to_px": lambda x, y: (int(x // 2) + 40, int(y // 2) + 40),
         "px_to_world": lambda r, c: ((np.asarray(r) - 40) * 2 + 1.0, (np.asarray(c) - 40) * 2 + 1.0)}
    if layered:
        u["layered"] = {"graph": None}
    return u, [m1], (t2, m1)


def test_the_builder_joins_a_tunnels_road_across_a_seam_at_its_mouth():
    from azerothgps.caves import join_mouth_gaps

    u, mouths, (t2, m1) = _cave(10)
    added = join_mouth_gaps(u, mouths, _Ground())
    assert [(a, b) for a, b, _ in added] == [(t2, m1)]
    assert len(u["graph"].components()) == 1


@pytest.mark.parametrize("case", ["far", "rock", "layered", "height"])
def test_the_builder_doesnt_join_across_rock_far_or_another_floor(case):
    from azerothgps.caves import MOUTH_GAP_YD, MOUTH_GAP_Z, join_mouth_gaps

    u, mouths, _ = _cave(MOUTH_GAP_YD + 4 if case == "far" else 10, rock_between=case == "rock",
                         layered=case == "layered", dz=MOUTH_GAP_Z + 2 if case == "height" else 0.0)
    assert join_mouth_gaps(u, mouths, _Ground()) == []
    assert len(u["graph"].components()) == 2
