"""The zeppelin towers' spiral stairs (1.4.7, Kooki3z: "fix zeppelin tower spiral staircases").

His screen recording, walking down Durotar's zeppelin tower (Orgrimmar's): "Stairs down in 6 yd" the whole way down,
never counting, and the arrow swinging round, green, red and white, as he circled. Why:

- the world grid's 8.33 yd cells can't hold a spiral: its way down stepped from turn to turn by small drops (or ran a
  road a turn over or under the player). The towers have grids of their own (BuildingGrid.lua, 2 yd cells, the
  spiral itself), but building routing was only on in BG.TOWNS: the towers are in it now;
- a small drop (under Router.JUMP_CALLOUT_YD, no step said) still held the route at its top (Nav.JumpHold): the follow
  stayed there the whole way down, so the distance never changed, and the arrow aimed past the drop's foot (Turns.
  JumpAhead), a fixed spot the player circled round;
- with no floor followed, the following matched by x/y alone: a step by the turn under the player took the route a
  whole turn on (Nav.WayBand now keeps it on the turn they were matched on), and the arrow's spot along the path and its
  open-world look-ahead (averaged round the turns: the stair's middle) did the same (Turns.AlongNear, Turns.Coils).
"""

import math

import pytest

pytest.importorskip("lupa.lua51")

# (each tower's zeppelin master up top, Data/Npcs.lua, and a spot on the ground outside)
DUROTAR_TOP = (1, 1331.1, -4649.4, 53.6)  # (Frezza)
DUROTAR_TOP2 = (1, 1354.0, -4642.6, 53.6)
DUROTAR_OUT = (1, 1290.0, -4560.0, 22.0)
BRILL_TOP = (0, 2054.6, 241.7, 99.9)  # (Tirisfal Glades' tower, to Grom'gol)
BRILL_OUT = (0, 2100.0, 200.0, None)
GROMGOL_TOP = (0, -12441.3, 215.0, 31.3)
GROMGOL_OUT = (0, -12400.0, 160.0, None)
TOWERS = [(DUROTAR_TOP, DUROTAR_OUT), (DUROTAR_TOP2, DUROTAR_OUT), (BRILL_TOP, BRILL_OUT), (GROMGOL_TOP, GROMGOL_OUT)]
IDS = ["durotar", "durotar-2nd-dock", "tirisfal", "gromgol"]


@pytest.fixture(scope="module")
def game():
    from azerothgps.gameharness import start
    lua, ns = start()
    st = ns.settings.gps
    st.cityGrid, st.worldGrid, st.buildingGrid = True, True, True
    ns.WorldGrid.Set(True)
    ns.CityGrid.Set(True)
    ns.Nav.FUN = False
    lua.execute("AGPS_LEVEL = 60")
    ns.CharDB().faction = "Horde"
    lua.execute('UnitFactionGroup = function() return "Horde", "Horde" end')
    yield lua, ns
    lua.execute("IsIndoors = function() return false end")


def _list(t):
    return [t[i] for i in range(1, len(t) + 1)] if t is not None else []


def _route(lua, ns, a, b):
    R = ns.Router
    R.Reset()
    opts = {}
    if a[3] is not None:
        opts["z"] = a[3]
    if b[3] is not None:
        opts["tz"] = b[3]
    return R.Route(a[0], a[1], a[2], b[1], b[2], lua.table(**opts))


def _said(lua, ns, cont, r):
    part = lua.table(cont=cont, pts=r.pts, kinds=r.kinds, stop=1, fz=r.fz, zs=r.zs)
    p = ns.Turns.Path(lua.table(parts=lua.table(part), legs=lua.table(lua.table(walk=True))))
    ms = ns.Turns.Maneuvers(p)
    return p, [ms[i] for i in range(1, len(ms) + 1)]


def _heights(r):
    fz, zs = _list(r.fz), _list(r.zs)
    n = len(r.pts) // 2
    return [(fz[i] if i < len(fz) and fz[i] else (zs[i] if i < len(zs) and zs[i] else None)) for i in range(n)]


@pytest.mark.parametrize("top,out", TOWERS, ids=IDS)
@pytest.mark.parametrize("down", [True, False], ids=["down", "up"])
def test_a_walk_to_or_from_a_zeppelin_towers_top_takes_its_spiral_stairs(game, top, out, down):
    """From the zeppelin master up top to the ground outside, and back up: the tower's own grid's walk round its spiral,
    no drop from turn to turn (before: the world grid's, "Take the ramp down" off small drops, or "Jump down here (32
    yd)"), and the climb said once, one flight of stairs from near the top to near the foot."""
    lua, ns = game
    a, b = (top, out) if down else (out, top)
    r = _route(lua, ns, a, b)
    assert r is not None and r.pts is not None
    kinds = _list(r.kinds)
    assert ns.Router.KIND_DROP not in kinds and ns.Router.KIND_JUMP not in kinds, kinds
    hs = _heights(r)
    known = [h for h in hs if h is not None]
    climb = max(known) - min(known)
    assert climb > 25, known
    # (the spiral walked: no piece of the walk a turn's height (LAYER_Z) down or up, steeper than a stair: through a floor)
    pts = [(r.pts[2 * i + 1], r.pts[2 * i + 2]) for i in range(len(hs))]
    steep = [(round(p, 1), round(q, 1), round(math.dist(a, b), 1)) for p, q, a, b in zip(hs, hs[1:], pts, pts[1:])
             if p is not None and q is not None and abs(q - p) > 5 and abs(q - p) > math.dist(a, b)]
    assert not steep, steep
    p, said = _said(lua, ns, top[0], r)
    stairs = [m for m in said if str(m.kind) == "stairs"]
    texts = [str(m.text) for m in said]
    assert len(stairs) == 1, texts
    m = stairs[0]
    assert bool(m.up) == (not down), texts
    h0, h1 = ns.Turns.HeightAlong(p, m.dist), ns.Turns.HeightAlong(p, m.stop)
    assert abs(h1 - h0) >= 0.7 * climb, (h0, h1, climb, texts)  # (the rest: the ground outside)


# --- walking down Durotar's tower ------------------------------------------------------------------------------------

def _dense(pts, step=1.5):
    out = []
    for a, b in zip(pts, pts[1:]):
        n = max(1, int(math.dist(a[:2], b[:2]) / step))
        out += [tuple(a[j] + (b[j] - a[j]) * k / n for j in range(3)) for k in range(n)]
    return out + [pts[-1]]


def _spiral_walk(lua, ns, off):
    """The tower's own walk down its spiral (the grid's line, string-pulled along the turns' inside), `off` yards out
    from the stair's middle on the stairs: where a player walks."""
    r = _route(lua, ns, DUROTAR_TOP, DUROTAR_OUT)
    hs = _heights(r)
    walk = _dense([(r.pts[2 * i + 1], r.pts[2 * i + 2], hs[i]) for i in range(len(hs))])
    tower = [q for q in walk if q[2] > 26]
    cx, cy = sum(q[0] for q in tower) / len(tower), sum(q[1] for q in tower) / len(tower)

    def push(q):
        if q[2] <= 26:
            return q
        d = math.dist(q[:2], (cx, cy)) or 1.0
        return (q[0] + (q[0] - cx) / d * off, q[1] + (q[1] - cy) / d * off, q[2])
    return [push(q) for q in walk]


def _aim_height(lua, path, tx, ty):
    """The height of the path at the point aimed at (Turns.Target's, a point on the path: its first piece through it)."""
    f = lua.eval("""function(path, tx, ty)
      local pts, cum = path.pts, path.cum
      for i = 1, #cum - 1 do
        local ax, ay, bx, by = pts[2 * i - 1], pts[2 * i], pts[2 * i + 1], pts[2 * i + 2]
        local vx, vy = bx - ax, by - ay
        local L2 = vx * vx + vy * vy
        local t = L2 > 0 and math.max(0, math.min(1, ((tx - ax) * vx + (ty - ay) * vy) / L2)) or 0
        if (ax + vx * t - tx) ^ 2 + (ay + vy * t - ty) ^ 2 < 0.01 then
          return AGPS_NS.Turns.HeightAlong(path, cum[i] + (cum[i + 1] - cum[i]) * t)
        end
      end
    end""")
    return f(path, tx, ty)


@pytest.mark.parametrize("off", [0.0, 1.5], ids=["on-the-line", "stair-middle"])
def test_walking_down_durotars_zeppelin_tower_the_line_counts_and_the_arrow_follows_the_stairs(game, off):
    """Kooki3z's walk, replayed: from Frezza's dock down the spiral and out. The route followed along the stairs as
    walked (never a whole turn on, never held back), "Stairs down in N" counting down to "Take the stairs down", said
    once till the foot, and the arrow's spot on the stairs ahead, on the walker's own turn (not over or under them) and
    near (not across the stair's middle)."""
    lua, ns = game
    N, G, T = ns.Nav, ns.GPS, ns.Turns
    walk = _spiral_walk(lua, ns, off)
    yd = lua.eval("function(d) return string.format('%d yd', math.floor(d + 0.5)) end")
    N.Clear()
    N.ResetGridTrack()
    N.ResetRouteTrack()
    N.ResetTrack()
    x, y, z = walk[0]
    lua.execute(f"AGPS_T = (AGPS_T or 1000) + 60; AGPS_MAP = 1411; AGPS_POS = {{ {x}, {y}, 1 }}")
    lua.execute("IsIndoors = function() return AGPS_INDOORS == true end; AGPS_INDOORS = true")
    N.SetGridTrackForTests(1, x, y, lua.table_from([z]), True)
    try:
        assert G.AddStopAt(DUROTAR_OUT[1], DUROTAR_OUT[2], "stop", 1, None, DUROTAR_OUT[3])
        G.ConfirmRoute()
        for _ in range(10):
            lua.execute("AGPS_T = AGPS_T + 0.5")
            G.Update()
        lines, along, aims = [], [], []
        for (x, y, z) in walk:
            lua.execute(f"AGPS_T = AGPS_T + 0.25; AGPS_POS[1], AGPS_POS[2] = {x}, {y}")
            lua.execute(f"AGPS_INDOORS = {'true' if z > 26 else 'false'}")
            G.Update()
            for _ in range(40):
                if N.route and not N.route.pending:
                    break
                lua.execute("AGPS_T = AGPS_T + 0.05")
                G.Update()
            r = N.route
            if r is None and z < 26 and lines:
                break  # (arrived at the stop outside)
            assert r is not None and not r.pending, (len(lines), x, y, z, lines[-3:])
            path, ms = T.Ahead(r, "Stop 1")
            line = str(T.NowText(ms[1], yd))
            lines.append(line)
            along.append((r.consumed or 0.0, z))
            if 28 < z < 52:  # (on the stairs, not their ends)
                tx, ty = T.Target(path, x, y)
                aims.append((round(z, 1), round(math.dist((tx, ty), (x, y)), 1), _aim_height(lua, path, tx, ty)))
    finally:
        N.Clear()
        lua.execute("IsIndoors = function() return false end")
    said = "\n".join(lines)
    # (followed: never a turn on (20 yd and more) in a step, never back)
    leaps = [(i, round(a[0], 1), round(b[0], 1)) for i, (a, b) in enumerate(zip(along, along[1:]))
             if b[1] > 25 and (b[0] - a[0] > 10 or b[0] - a[0] < -2)]  # (in the tower: outside, worked out again)
    assert not leaps, (leaps, said)
    # (the stairs said once: their lines one run, "Stairs down in N" counting down, then "Take the stairs down" to the foot)
    on = [i for i, t in enumerate(lines) if t.startswith("Stairs down") or t == "Take the stairs down"]
    assert on and on == list(range(on[0], on[-1] + 1)), said
    counts = [int(t.split(" in ")[1].split()[0]) for t in lines if t.startswith("Stairs down in")]
    assert counts == sorted(counts, reverse=True) and (len(counts) < 2 or counts[-1] < counts[0]), said
    took = [i for i, t in enumerate(lines) if t == "Take the stairs down"]
    assert took and along[took[-1]][1] < 30, (along[took[-1]], said)
    # (the arrow on the stairs: near, on the player's own turn)
    assert aims
    far = [a for a in aims if a[1] > 12]
    assert len(far) <= len(aims) * 0.1, aims
    other = [a for a in aims if a[2] is None or abs(a[2] - a[0]) > 7]  # (a turn over or under: 10 yd and more)
    assert not other, other


# --- a small drop is part of the walk -------------------------------------------------------------------------------

def test_a_small_drop_on_the_world_grids_way_down_holds_nothing(game):
    """The world grid's way down the tower (building routing off, a 14 yd safe drop): small drops from turn to turn,
    under Router.JUMP_CALLOUT_YD, no step said. None holds the route at its top (Nav.JumpHold) or sends the arrow past its
    foot (Turns.JumpAhead): the follow went on past them. A drop called out still does (test_navfeatures.py's ledge)."""
    lua, ns = game
    N, R, T = ns.Nav, ns.Router, ns.Turns
    st = ns.settings.gps
    was = (st.buildingGrid, st.safeDropYd)
    st.buildingGrid, st.safeDropYd = False, 14
    try:
        r = _route(lua, ns, DUROTAR_TOP, DUROTAR_OUT)
        kinds = _list(r.kinds)
        drops = [i + 1 for i, k in enumerate(kinds) if k == R.KIND_DROP and (i == 0 or kinds[i - 1] != R.KIND_DROP)]
        assert drops, kinds  # (the world grid's way down: small drops)
        assert not any(R.JumpCalledOut(r.pts, r.kinds, i) for i in drops)
        part = lua.table(cont=1, pts=r.pts, kinds=r.kinds, fz=r.fz, zs=r.zs)
        p = T.Path(lua.table(parts=lua.table(part), legs=lua.table(lua.table(walk=True))))
        cum = p.cum
        route = lua.table(fullFirst=part, cum=cum, followIdx=1)
        i = drops[0]
        tx, ty = r.pts[2 * i - 1], r.pts[2 * i]
        assert lua.eval("function(f, ...) return (f(...)) end")(N.JumpHold, route, tx, ty) is None
        assert T.JumpAhead(p, cum[i] - 1) is None
        # (called out, as a fall the player can't take: held, the arrow past it)
        R.JUMP_CALLOUT_YD = 0
        try:
            assert lua.eval("function(f, ...) return (f(...)) end")(N.JumpHold, route, tx, ty) == i
            assert T.JumpAhead(p, cum[i] - 1) is not None
        finally:
            R.JUMP_CALLOUT_YD = 25
    finally:
        st.buildingGrid, st.safeDropYd = was
