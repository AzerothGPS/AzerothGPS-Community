"""The quick sketch while world routing works a leg out (1.4.3). Kooki3z: "SPF gives this initial glowing line quickly and
ours stays a faded straight line until worked out, can we give a faded path immediately until confirmed to give players
a general direction to start?"

Router.GridWaiting's stand-in is the sketch over the map tiles' ways (WorldHPA.lua's HP.Sketch over worldsketch.py's
graph, `sk` in AzerothGPS_WGHPA's Hpa<cont>.lua), searched once per stop (Router.Sketch) in the frame or, a long way
round, in a background job ahead of the searches; with none, the straight line marked `unknownLine` (drawn dashed, its
first yards only). Faded and breathing on the map (GPSFrame's G.SketchLook), replaced by the route once it lands, which
comes up to full over G.ROUTE_FADE_IN. A stray or rejoin keeps the route shown (Nav.KeepOld, Nav's STRAY_HOLD)."""

from __future__ import annotations

import math
import re

import pytest

pytest.importorskip("lupa.lua51")

from azerothgps import undergroundsweep as U  # noqa: E402
from azerothgps import worldsketch  # noqa: E402
from azerothgps.paths import REPO  # noqa: E402

GOLDSHIRE, LAKESHIRE = (-9460.0, 60.0), (-9250.0, -2200.0)  # (Elwynn to Redridge: the ridge between, 2.3k yd)
DARKSHORE, FELWOOD = (5529.9, 308.6), (5322.0, -655.0)  # (986 yd apart, 8.2k round the ridge: test_world_hpa's)
SLICE_MS, TICK_S = 15, 0.5


@pytest.fixture(scope="module")
def game():
    lua, ns = U._game()
    yield lua, ns
    ns.Router.SYNC_WALKS = True
    ns.settings.gps.worldGrid = False
    ns.settings.gps.cityGrid = False


def _pts(part):
    p = part.pts
    return [(p[i], p[i + 1]) for i in range(1, len(p), 2)]


def _seg_dist(p, a, b):
    vx, vy = b[0] - a[0], b[1] - a[1]
    l2 = vx * vx + vy * vy
    t = 0.0 if l2 == 0 else max(0.0, min(1.0, ((p[0] - a[0]) * vx + (p[1] - a[1]) * vy) / l2))
    return math.dist(p, (a[0] + vx * t, a[1] + vy * t))


def _off(p, line):
    return min(_seg_dist(p, line[i], line[i + 1]) for i in range(len(line) - 1))


def _trip(lua, ns, start, stop, cont, ticks=400, after=None):
    """The trip asked for and worked out, the background pumped SLICE_MS a tick: [(tick, sketched, unknown, pending,
    points of the first part)] till the route lands (and `after(tick, r)` each tick)."""
    R, N = ns.Router, ns.Nav
    now = lua.eval("function() return os.clock() * 1000 end")
    R.Reset()
    R.SYNC_WALKS = False
    N.Clear()
    x, y = start
    lua.execute(f"AGPS_POS = {{ {x}, {y}, {cont} }}; AGPS_T = 0")
    N.SetStops(lua.eval(f"{{ {{ x = {stop[0]}, y = {stop[1]}, cont = {cont}, name = 'stop' }} }}"), False, "red")
    rows = []
    for tick in range(ticks):
        lua.execute(f"AGPS_T = {tick * TICK_S}")
        r = N.Route(x, y, cont)
        rows.append((tick, r is not None and N.Sketched(r), r is not None and N.UnknownLine(r),
                     r is not None and bool(r.pending), _pts(r.parts[1]) if r is not None else []))
        if after:
            after(tick, r)
        if r is not None and not r.pending and not R.HasWork():
            break
        t0 = now()
        while R.HasWork() and now() - t0 < SLICE_MS:
            res = R.Pump(now() + 4, now)
            done, fixed = res if isinstance(res, tuple) else (res, None)
            if done:
                N.SearchDone(fixed)
    return rows


def _settle(lua, ns):
    R = ns.Router
    now = lua.eval("function() return os.clock() * 1000 end")
    while R.HasWork():
        R.Pump(now() + 50, now)
    R.SYNC_WALKS = True


def test_from_goldshire_to_lakeshire_the_sketch_shows_at_once_along_the_walk_then_the_route(game):
    lua, ns = game
    try:
        rows = _trip(lua, ns, GOLDSHIRE, LAKESHIRE, 0, ticks=1500)
    finally:
        _settle(lua, ns)
    # (the session's first: once the tiles' folder is loaded, in a job (HP.SketchReady; 2.4 MB of Lua, slow under
    # lupa), within the next two ticks; the marked line before it, never the plain one. Loaded: the first frame's,
    # below)
    first = next((r for r in rows if r[1]), None)
    assert first is not None and first[0] <= 2 and first[3], [r[:4] for r in rows[:3]]
    assert all(r[2] for r in rows[:first[0]])
    sketch, final = first[4], rows[-1][4]
    assert len(sketch) >= 5  # (through the tiles' ways, not one line)
    assert not rows[-1][3] and not rows[-1][1] and not rows[-1][2]  # (replaced by the route once it lands)
    # (along the walk worked out: each of its points near the route, unlike the line's middle over the ridge)
    offs = [_off(p, final) for p in sketch]
    assert max(offs) < 500 and sum(offs) / len(offs) < 200, offs
    late = [r[:4] for r in rows[first[0]:] if r[3] and not r[1]]
    assert late == [], late[:3]  # (the sketch till it lands)


def test_once_the_tiles_are_loaded_the_sketch_is_the_first_frame_s_route(game):
    lua, ns = game
    ns.settings.gps.worldGrid = True
    assert ns.WorldHPA.SketchGraph(ns.WorldGrid.Cont(0))
    try:
        rows = _trip(lua, ns, (-9440.0, 80.0), LAKESHIRE, 0, ticks=1)
    finally:
        _settle(lua, ns)
    assert rows[0][1] and rows[0][3] and not rows[0][2], rows[0][:4]


def test_from_darkshore_to_felwood_the_sketch_goes_round_the_ridge_within_a_few_frames(game):
    # (986 yd straight, 8.2k round: the line over the ridge was all the player saw for the search's seconds)
    lua, ns = game
    try:
        rows = _trip(lua, ns, DARKSHORE, FELWOOD, 1, ticks=1500)
    finally:
        _settle(lua, ns)
    first = next((r for r in rows if r[1]), None)
    assert first is not None and first[0] <= 2, [r[:4] for r in rows[:4]]  # (a long way round: its background job)
    assert all(r[2] for r in rows[:first[0]])  # (meanwhile the marked line)
    sketch, final = first[4], rows[-1][4]
    length = sum(math.dist(sketch[i], sketch[i + 1]) for i in range(len(sketch) - 1))
    assert length > 4 * math.dist(DARKSHORE, FELWOOD), length  # (round the ridge, not over it)
    assert sum(_off(p, final) for p in sketch) / len(sketch) < 400
    assert not rows[-1][3] and not rows[-1][1]


def test_with_no_way_over_the_tiles_the_line_is_marked_as_a_direction_only(game):
    lua, ns = game
    R, WG, HP = ns.Router, ns.WorldGrid, ns.WorldHPA
    ns.settings.gps.worldGrid = True
    R.ClearSketches()
    # (in one tile: no tiles' way to sketch)
    r = R.GridWaiting(0, -9460.0, 60.0, -9400.0, 120.0, lua.table())
    assert r.unknownLine and not r.sketch and r.pending and r.standIn and len(r.pts) == 4
    # (with a Safe drop other than the bake's: the tiles' ways go round the drops the trip may take)
    r = R.GridWaiting(1, DARKSHORE[0], DARKSHORE[1], FELWOOD[0], FELWOOD[1], lua.eval("{ maxDrop = 60 }"))
    assert r.unknownLine and not r.sketch
    # (the sketch's graph missing: the line)
    c = WG.Cont(0)
    was = c.sketchG
    c.sketchG = False
    try:
        r = R.GridWaiting(0, GOLDSHIRE[0], GOLDSHIRE[1], LAKESHIRE[0], LAKESHIRE[1], lua.table())
        assert r.unknownLine
    finally:
        c.sketchG = was
        R.ClearSketches()
    # (and the map draws it dashed, fainter and short: its first UNKNOWN_LINE_YD only)
    G = ns.GPS
    assert 50 <= G.UNKNOWN_LINE_YD <= 200 and G.UNKNOWN_SHARE < 1
    src = (REPO / "addon" / "AzerothGPS" / "GPSFrame.lua").read_text(encoding="utf-8")
    assert re.search(r"if part and part\.unknown then.*?dotted = true.*?floorA = floorA \* G\.UNKNOWN_SHARE", src, re.S)


def test_the_sketch_breathes_faded_and_the_route_landing_fades_in(game):
    lua, ns = game
    G = ns.GPS
    lua.execute("""
      AGPS_FADED = true
      local G = AGPS_NS.GPS
      AGPS_RF, AGPS_SI = G.RouteFaded, AGPS_NS.Nav.StandIn
      G.RouteFaded = function() return AGPS_FADED end
      AGPS_NS.Nav.StandIn = function() return AGPS_FADED end""")
    try:
        sketch = lua.eval("{ parts = { { sketch = true } } }")
        plain = lua.eval("{ parts = { {} } }")
        looks = [G.SketchLook(sketch, t / 10) for t in range(0, 30)]
        lo, hi = min(looks), max(looks)
        assert G.SKETCH_ALPHA - G.SKETCH_PULSE - 0.01 <= lo < hi <= G.SKETCH_ALPHA + G.SKETCH_PULSE + 0.01
        assert hi < 1 and G.sketchLook.pulsing
        # (landed: from where it was up to full over ROUTE_FADE_IN, never at once)
        lua.execute("AGPS_FADED = false")
        a0 = G.SketchLook(plain, 3.0 + 0.05)
        assert a0 < 0.8
        a1 = G.SketchLook(plain, 3.0 + 0.05 + G.ROUTE_FADE_IN / 2)
        assert a0 < a1 < 1
        assert G.SketchLook(plain, 3.0 + 0.1 + G.ROUTE_FADE_IN * 2) == 1
        assert not G.sketchLook.pulsing
        # (the old straight line meanwhile, no sketch: steady at the checked route's alpha)
        lua.execute("AGPS_FADED = true")
        assert G.SketchLook(plain, 9.0) == G.CHECKING_ALPHA == G.SketchLook(plain, 9.6)
    finally:
        lua.execute("AGPS_NS.GPS.RouteFaded = AGPS_RF; AGPS_NS.Nav.StandIn = AGPS_SI")
        G.sketchLook.shown = 1


# The slow client's clock (test_frame_budget's _VM_CLOCK): the sketch in the frame within a few ms, and a long way
# round's job in short slices.
@pytest.mark.parametrize("cont, a, b", [(0, GOLDSHIRE, LAKESHIRE), (1, (318.0, -4706.0), (-441.8, -2596.1)),
                                        (0, (-5600.0, -500.0), (-5380.0, -2950.0)), (1, (-8063.0, -3567.0), (-9650.0, -2783.3)),
                                        (1, DARKSHORE, FELWOOD), (1, (-2292.7, -2142.6), (-7446.7, -1316.7))])
def test_the_sketch_fits_the_slow_client_s_frame(game, cont, a, b):
    from test_frame_budget import FRAME_MS, VM_HOOK, VM_PER_MS, _VM_CLOCK
    lua, ns = game
    R = ns.Router
    ns.settings.gps.worldGrid = True
    ns.WorldHPA.SketchGraph(ns.WorldGrid.Cont(cont))  # (the folder loaded: once a session, as the grid's first long leg)
    R.ClearSketches()
    R.SYNC_WALKS = False
    undo = lua.eval(_VM_CLOCK)(VM_PER_MS, VM_HOOK)
    try:
        clock = lua.eval("function() return debugprofilestop() end")
        t0 = clock()
        R.GridWaiting(cont, a[0], a[1], b[0], b[1], lua.table())
        ms = clock() - t0
        assert ms < 6, f"the sketch's search in the frame ran {ms:.1f} ms (counted)"
        worst = 0.0
        while R.HasWork():
            t = clock()
            R.Pump(clock() + 5, clock)
            worst = max(worst, clock() - t)
        assert worst < FRAME_MS, f"a slice of the sketch's job ran {worst:.0f} ms (counted)"
        r = R.GridWaiting(cont, a[0], a[1], b[0], b[1], lua.table())
        assert r.sketch, (cont, a, b)
    finally:
        undo()
        R.SYNC_WALKS = True
        R.ClearSketches()


def test_a_stray_off_the_route_landed_never_shows_a_sketch_over_it(game):
    # (the rejoin work, 1.4.3: off the walk a little, the route shown is kept (rejoined ahead, or held while the trip is
    # worked out again, Nav's STRAY_HOLD); never the sketch or the line in its place)
    lua, ns = game
    R, N = ns.Router, ns.Nav
    try:
        rows = _trip(lua, ns, GOLDSHIRE, LAKESHIRE, 0)
        assert not rows[-1][3]
        final = rows[-1][4]
        now = lua.eval("function() return os.clock() * 1000 end")
        # (from 300 yd along the walk, then walked 70 and 160 yd off it to the side)
        ax, ay = final[0]
        bx, by = final[min(len(final) - 1, 8)]
        L = math.dist((ax, ay), (bx, by))
        ux, uy = (bx - ax) / L, (by - ay) / L
        lua.execute("AGPS_T = AGPS_T + 30")
        px, py = ax + ux * min(300, L), ay + uy * min(300, L)
        for off in (70, 160):
            x, y = ax + ux * min(300, L) - uy * off, ay + uy * min(300, L) + ux * off
            n = max(1, int(math.dist((px, py), (x, y)) / 7))
            path = [(px + (x - px) * i / n, py + (y - py) * i / n) for i in range(1, n + 1)] + [(x, y)] * 12
            px, py = x, y
            for k, (qx, qy) in enumerate(path):  # (walked there, the game's way: N.Status each tick)
                lua.execute(f"AGPS_POS = {{ {qx}, {qy}, 0 }}; AGPS_T = AGPS_T + {TICK_S}")
                N.Status(qx, qy, 0)
                r = N.Route(qx, qy, 0)
                assert r is not None
                assert not N.Sketched(r) and not N.UnknownLine(r), (off, k, bool(r.pending))
                t0 = now()
                while R.HasWork() and now() - t0 < SLICE_MS:
                    res = R.Pump(now() + 4, now)
                    done, fixed = res if isinstance(res, tuple) else (res, None)
                    if done:
                        N.SearchDone(fixed)
    finally:
        _settle(lua, ns)
        N.Clear()


def test_the_shipped_sketch_graphs_are_made_from_the_shipped_tiles():
    """`agps world-grid sketch --write` after any HPA bake (the bake writes it too: worldhpa.hpa_text)."""
    root = REPO / "addon"
    for cont in (0, 1, 2991):
        text = (root / "AzerothGPS_WGHPA" / f"Hpa{cont}.lua").read_text(encoding="utf-8")
        assert "}, sk = {" in text, cont
        assert worldsketch.with_sketch(text, *worldsketch.geometry(root, cont)) == text, cont
