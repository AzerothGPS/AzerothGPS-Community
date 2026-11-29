"""1.4.3: no jump through Forgewright's Tomb's walls on the way down to Blackrock Depths (Kooki3z 2026-11-27, his map at
Forgewright's Tomb: "when I get to this area for BRD path it tells me to jump but the interior is walls").

The ramp from the ring over the Molten Span down to the span's floor coils round Forgewright's Tomb inside its walls
(his recorded walk, #927's piece 1795410740: 263 at its head, the turns at 259, 250, 232 and 225, 213 at its foot). The
world grid had a drop link off the 250 turn at (-7612, -1120) onto the bottom turn, 224 at (-7611, -1112): "Jump down
here (27 yd)" from the turns over it (the checklist's "27-yd jump railing" question). The client's collision has a wall
there at every height from the 250 turn's floor to the 259 turn's slab over it; the bake keeps a deep drop past a wall
the walk mesh knows off anything but the ground's rim (worldgrid.cut_wall_links). WorldGrid.NO_DROP_IN: no drop lands in
the tomb's coil, and the route goes round the turns as he walked them.
"""

import math

import pytest

pytest.importorskip("lupa")

from test_brd_switchback_142 import BRD, SWITCHBACK, WALK, _dense, _pieces, game  # noqa: F401

TOP = (-7612.0, -1120.3, 251.0)  # (the drop's top, by the 250 turn's wall)
LANDING = (-7610.9, -1112.0, 224.5)  # (its foot, on the bottom turn under the 259 turn)
COIL = (-7630, -1145, -7555, -1093)  # (WorldGrid.NO_DROP_IN's box)
ON_THE_250_TURN = (-7607.7, -1120.8, 250.2)  # (his walk's point on the 250 turn, past the drop's top)


def _route_from(lua, ns, x, y, z=None):
    N, G = ns.Nav, ns.GPS
    N.Clear()
    N.ResetGridTrack()
    N.ResetRouteTrack()
    N.ResetTrack()
    zs = f", {z}" if z is not None else ""
    lua.execute(f"AGPS_T = (AGPS_T or 1000) + 60; AGPS_MAP = 1428; AGPS_POS = {{ {x}, {y}, 0{zs} }}")
    ents = G.InstanceEntrances(0)
    e = next(ents[i] for i in range(1, len(ents) + 1) if ents[i].level == BRD)
    assert G.AddStopAt(e.x, e.y, e.name, e.cont)
    G.ConfirmRoute()
    for _ in range(10):
        lua.execute("AGPS_T = AGPS_T + 0.5")
        G.Update()
    return N.route


def _drops(ns, r):
    """Each drop piece on route r: (x, y, z) at its top, (x, y, z) at its foot."""
    R = ns.Router
    out = []
    for pi in range(1, len(r.parts) + 1):
        part = r.parts[pi]
        if not part.kinds:
            continue
        for i in range(1, len(part.pts) // 2):
            if part.kinds[i] == R.KIND_DROP:
                fz = part.fz
                out.append(((part.pts[2 * i - 1], part.pts[2 * i], fz and fz[i]),
                            (part.pts[2 * i + 1], part.pts[2 * i + 2], fz and fz[i + 1])))
    return out


def _walk_pts(r):
    pts = []
    for pi in range(1, len(r.parts) + 1):
        part = r.parts[pi]
        if part.leg and int(part.cont) == 0 and part.pts:
            pts += [(part.pts[i], part.pts[i + 1]) for i in range(1, len(part.pts) + 1, 2)]
    return pts


def _off(pts, line, near=12.0):
    """The share of the route's length farther than `near` yd from the recorded walk (`line`)."""
    def dist(q):
        best = math.inf
        for (ax, ay), (bx, by) in zip(line, line[1:]):
            vx, vy = bx - ax, by - ay
            L2 = vx * vx + vy * vy or 1e-9
            t = max(0.0, min(1.0, ((q[0] - ax) * vx + (q[1] - ay) * vy) / L2))
            best = min(best, math.hypot(ax + vx * t - q[0], ay + vy * t - q[1]))
        return best
    far = total = 0.0
    for a, b in zip(pts, pts[1:]):
        L = math.dist(a, b)
        n = max(1, int(L / 2))
        for k in range(n):
            q = (a[0] + (b[0] - a[0]) * (k + 0.5) / n, a[1] + (b[1] - a[1]) * (k + 0.5) / n)
            total += L / n
            if dist(q) > near:
                far += L / n
    return far / total if total else 0.0


def _in_coil(x, y):
    return COIL[0] <= x <= COIL[2] and COIL[1] <= y <= COIL[3]


def test_no_drop_lands_in_the_tomb_s_coil(game):  # noqa: F811
    lua, ns = game
    WG = ns.WorldGrid
    assert WG.NoDropAt(0, *LANDING)
    assert WG.NoDropAt(0, -7608.1, -1117.6, 225.1)  # (the bottom turn under the 259 turn)
    assert not WG.NoDropAt(0, -7533.8, -1068.5, 181.0)  # (the span's floor past the coil's foot)
    assert not WG.NoDropAt(0, -7494.7, -1073.4, 264.9)  # (the ring over the span)
    assert not WG.NoDropAt(1, *LANDING)


def test_from_the_250_turn_blackrock_depths_is_round_the_turns_never_a_jump_through_the_wall(game):  # noqa: F811
    """From his walk on the 250 turn, past the drop's top: before, the route went 4 yd to the wall and jumped 27 yd onto
    the bottom turn (554 yd); now it goes on round the turns as he walked them."""
    lua, ns = game
    try:
        r = _route_from(lua, ns, *ON_THE_250_TURN)
        assert r is not None
        coil = [d for d in _drops(ns, r) if _in_coil(d[1][0], d[1][1])]
        assert coil == [], coil
        _, ms = ns.Turns.Ahead(r)
        jumps = [(str(ms[j].text), round(ms[j].dist)) for j in range(1, len(ms) + 1) if ms[j].kind == "drop"]
        assert jumps == [], jumps
        p = _pieces()
        sw = p[SWITCHBACK]
        k = min(range(len(sw)), key=lambda i: math.dist(sw[i][:2], ON_THE_250_TURN[:2]))
        rest = [(x, y) for x, y, _ in sw[k:]] + [(x, y) for x, y, _ in p[1795410783][1:] + p[1795410792][1:]]
        pts = _walk_pts(r)
        assert _off([q for q in pts if _in_coil(*q)], rest) < 0.1
        # (down the turns: by the 232 turn on the coil's far side, not straight from the wall to the bottom turn)
        assert min(math.dist(q, (-7591.7, -1138.0)) for q in pts) < 10
    finally:
        ns.Nav.Clear()


def test_walking_down_from_the_ring_no_step_says_jump(game):  # noqa: F811
    """Walked down his recorded walk from the ring to the coil's foot (the stop: Blackrock Depths' icon), no route worked
    out on the way has a drop into the coil, and no step says "Jump down here" (before: "Jump down here (27 yd)" from the
    259 turn on, the route taking the 250 turn to the wall)."""
    lua, ns = game
    N, G = ns.Nav, ns.GPS
    p = _pieces()
    walk = _dense(p[WALK[0]] + p[WALK[1]][1:]) + _dense(p[SWITCHBACK])[1:]
    x0, y0, _ = walk[0]
    try:
        _route_from(lua, ns, x0, y0)  # (on the ring: the route from it once its floor is known)
        bad = []
        for i, (x, y, z) in enumerate(walk):
            lua.execute(f"AGPS_T = AGPS_T + 0.3; AGPS_POS[1], AGPS_POS[2] = {x}, {y}")
            G.Update()
            r = N.route
            if not r:
                continue
            coil = [d for d in _drops(ns, r) if _in_coil(d[1][0], d[1][1])]
            _, ms = ns.Turns.Ahead(r)
            jumps = [str(ms[j].text) for j in range(1, len(ms) + 1) if ms[j].kind == "drop"]
            if coil or jumps:
                bad.append((i, round(x), round(y), round(z), jumps, coil[:1]))
        assert not bad, bad[:6]
        assert N.route
    finally:
        N.Clear()


def test_the_grid_s_drop_is_there_without_the_box(game):  # noqa: F811
    """The world grid's data still has the drop (the bake keeps it): without NO_DROP_IN the route from the 250 turn jumps
    the 27 yd onto the bottom turn, so the box is what keeps it off (when a bake cuts the link, drop the box)."""
    lua, ns = game
    WG = ns.WorldGrid
    saved = WG.NO_DROP_IN
    try:
        WG.NO_DROP_IN = lua.table()
        WG.Reset()
        r = _route_from(lua, ns, *ON_THE_250_TURN)
        assert r is not None
        coil = [d for d in _drops(ns, r) if _in_coil(d[1][0], d[1][1])]
        assert coil and any(d[0][2] - d[1][2] > 20 for d in coil), coil
    finally:
        WG.NO_DROP_IN = saved
        WG.Reset()
        ns.Nav.Clear()
