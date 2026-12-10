"""Item 247 (Kooki3z 2026-12-09): zoomed out on a long route the line looked low-res, notched at its turns and splotchy
(uneven dashes and blobs). The route's points are yards apart, so zoomed out each piece was a pixel or less, its own
line: square ends at every turn, and each dotted piece starting its dash pattern afresh. Now the redraw's route
records are merged where they lie on one line within a fraction of a pixel (G.MergeSegs), joined round at their turns
(Media\\LineJoin), their dashes placed by their distance along the route, and every width snapped to whole pixels.
Under the game's Lua 5.1 with the stand-in UI (wowmock.lua), as test_map_redraw.py."""

import math
import random

import pytest


@pytest.fixture(scope="module")
def game():
    pytest.importorskip("lupa.lua51")
    from azerothgps.gameharness import start
    lua, ns = start()
    ns.Nav.FUN = False
    return lua, ns


def _route(lua, ns, n=600, spacing=(5, 8, 12, 20, 30, 45, 60), length=9600.0, wiggle=900.0, dotted_every=3):
    """A long walk off the roads round the player (Brill): points `spacing` yd apart with a yard or two of jitter, a
    navmesh walk's; every `dotted_every`-th stretch of n/8 pieces dotted (off-road), the rest solid (a road)."""
    rnd = random.Random(247)
    x0, y0 = 2254.0, 293.0
    ts = [0.0]
    for _ in range(n - 1):
        ts.append(ts[-1] + rnd.choice(spacing))
    pts = []
    for k in range(n):
        t = ts[k] / ts[-1]
        pts.append((x0 - length / 2 + length * t,
                    y0 + wiggle * math.sin(t * 9) + wiggle / 4 * math.sin(t * 37) + rnd.uniform(-1.5, 1.5)))
    run = max(1, n // 8)
    kinds = [1 if (k // run) % dotted_every == 1 else 0 for k in range(n - 1)]
    flat = ", ".join(f"{v:.2f}" for p in pts for v in p)
    ks = ", ".join(str(k) for k in kinds)
    part = lua.eval(f"{{ cont = 0, pts = {{ {flat} }}, kinds = {{ {ks} }}, stop = 1 }}")
    route = lua.eval("function(p) return { parts = { p }, pts = p.pts, kinds = p.kinds, totalYards = 20000 } end")(part)
    return route, pts


@pytest.fixture
def fake(game):
    lua, ns = game
    G, N, st = ns.GPS, ns.Nav, ns.settings.gps
    saved = (st.zoom, st.routeSlopeShade, N.Route, st.cityGrid, st.worldGrid, tuple(lua.eval("AGPS_POS")[k] for k in (1, 2, 3)))
    st.routeSlopeShade, st.cityGrid, st.worldGrid = False, False, False  # (walks dotted: G.WalksSolid)
    N.Clear()

    def use(route, at):
        lua.execute(f"AGPS_POS[1], AGPS_POS[2], AGPS_POS[3] = {at[0]}, {at[1]}, 0")
        lua.globals().AGPS_FAKE_ROUTE = route
        lua.execute("AGPS_NS.Nav.Route = function() return AGPS_FAKE_ROUTE end")
    try:
        yield use
    finally:
        G.lineMerge = True
        st.zoom, st.routeSlopeShade, st.cityGrid, st.worldGrid = saved[0], saved[1], saved[3], saved[4]
        N.Route = saved[2]
        lua.execute(f"AGPS_FAKE_ROUTE = nil AGPS_POS[1], AGPS_POS[2], AGPS_POS[3] = {saved[5][0]}, {saved[5][1]}, {saved[5][2]}")
        G.Redraw()
        G.Update()


def _draw(lua, ns, zoom, moves=2):
    G = ns.GPS
    G.SetZoom(zoom)
    for k in range(moves):
        lua.execute("AGPS_T = AGPS_T + 0.5 AGPS_POS[2] = AGPS_POS[2] + %g" % (1 if k % 2 else -1))
        G.Redraw()
        G.Update()
    segs, n = G.DrawnSegs()
    return [segs[i] for i in range(1, n + 1) if segs[i][11]]


def _len(sg):
    return math.hypot(sg[3] - sg[1], sg[4] - sg[2])


def _caps(lua):
    return [w for w in lua.eval("AGPS_WIDGETS").values()
            if w._shown and w._kind == "Texture" and w.agpsCapX is not None and "LineJoin" in str(w._tex)]


def test_zoomed_out_a_long_route_is_a_few_long_lines_with_no_gap_at_its_turns(game, fake):
    lua, ns = game
    G = ns.GPS
    route, pts = _route(lua, ns)
    fake(route, pts[len(pts) // 2])
    recs = _draw(lua, ns, 2500)
    assert len(recs) > 20
    # (every line on the map a few pixels or more, but where the look changes (solid to dotted) or the line stops (a
    # swim's waves, drawn apart): the pieces were about one)
    def same_run(a, b):
        return abs(a[3] - b[1]) < 0.01 and abs(a[4] - b[2]) < 0.01 and a[9] == b[9] and a[6] == b[6] and a[7] == b[7]

    inside = [i for i, sg in enumerate(recs) if max(abs(sg[k]) for k in (1, 2, 3, 4)) <= 200]  # (the stand-in's 400)
    assert len(inside) > 10
    short = [i for i in inside if 0 < i < len(recs) - 1 and same_run(recs[i - 1], recs[i])
             and same_run(recs[i], recs[i + 1]) and _len(recs[i]) < 3]
    assert not short, [(_len(recs[i])) for i in short]
    G.lineMerge = False
    pieces = _draw(lua, ns, 2500)
    G.lineMerge = True
    recs = _draw(lua, ns, 2500)
    assert sorted(_len(sg) for sg in pieces)[len(pieces) // 2] < 2  # (before: half the lines under 2 pixels)
    # (no gap: each line starts where the one before it ended, but where the route's drawn stretch stops)
    joined = turns = 0
    for a, b in zip(recs, recs[1:]):
        if abs(a[3] - b[1]) < 0.01 and abs(a[4] - b[2]) < 0.01:
            joined += 1
            if b[13]:
                turns += 1
    assert joined >= len(recs) * 0.7
    # (each turn between solid lines has its round join, placed at the turn, as wide as the line)
    caps = _caps(lua)
    assert caps and len(caps) <= turns
    starts = [(sg[1], sg[2]) for sg in recs if sg[13]]
    for w in caps:  # (each at a turn's point: within G.LINE_EPS, a join that moved less is left where it is)
        assert min(math.hypot(w.agpsCapX - x, w.agpsCapY - y) for x, y in starts) <= G.LINE_EPS * 1.5
    widths = {sg[6] for sg in recs if sg[13] and not sg[9]}
    assert {w.agpsCapW for w in caps} <= {G.SnapWidth(w, 1) for w in widths}


def test_the_line_count_drops_as_the_map_zooms_out(game, fake):
    # (a route wholly in view at every zoom: zoomed out it's drawn with fewer lines; before, the same count at each)
    lua, ns = game
    G = ns.GPS
    route, pts = _route(lua, ns, n=400, spacing=(2, 3, 4), length=900.0, wiggle=120.0)
    fake(route, pts[len(pts) // 2])
    counts = [len(_draw(lua, ns, z)) for z in (600, 1400, 2500)]
    assert counts[0] > counts[1] > counts[2], counts
    G.lineMerge = False
    flat = [len(_draw(lua, ns, z)) for z in (600, 1400, 2500)]
    assert flat[0] == flat[2] and counts[0] < flat[0], (counts, flat)  # (each piece its own line, as before 247)


def test_merging_keeps_every_look_and_makes_the_redraw_cheaper(game, fake):
    # (the colors, alphas, widths and dots drawn are the same set as each piece's own; fewer lines placed a redraw)
    lua, ns = game
    G = ns.GPS
    route, pts = _route(lua, ns)
    fake(route, pts[len(pts) // 2])

    def look(recs):
        def col(c):
            return tuple(round(c[k], 3) for k in (1, 2, 3)) if lua.eval("type")(c) == "table" else c
        return {(col(sg[5]), sg[6], round(sg[7], 3), bool(sg[9]), sg[10]) for sg in recs}

    def placed(zoom):
        _draw(lua, ns, zoom)
        worst = 0
        for k in range(4):  # (the view moved: every line placed again)
            lua.execute("AGPS_T = AGPS_T + 0.5 AGPS_POS[2] = AGPS_POS[2] + %d" % (3 if k % 2 else -3))
            m0 = G.lineMoves
            G.Update()
            worst = max(worst, G.lineMoves - m0)
        return worst

    merged = {z: (look(_draw(lua, ns, z)), placed(z)) for z in (600, 2500)}
    G.lineMerge = False
    flat = {z: (look(_draw(lua, ns, z)), placed(z)) for z in (600, 2500)}
    for z in (600, 2500):
        assert merged[z][0] == flat[z][0], z
        assert merged[z][1] <= flat[z][1], (z, merged[z][1], flat[z][1])
    assert merged[2500][1] * 2 < flat[2500][1]  # (zoomed out: far fewer)


def test_dotted_lines_carry_their_dashes_across_the_points(game, fake):
    # (each dotted piece used to start its dashes afresh: a piece shorter than a dash drawn solid, a longer one cut off
    # mid-gap, the uneven blobs; now the dashes run on by the distance along the route, sg[12])
    lua, ns = game
    G = ns.GPS
    route, pts = _route(lua, ns, n=600, spacing=(5, 8, 12, 20, 30, 45, 60))
    fake(route, pts[len(pts) // 2])
    G.lineMerge = False  # (each piece its own line: the most pieces to carry the dashes across)
    recs = [sg for sg in _draw(lua, ns, 1400) if sg[9]]
    assert len(recs) > 20
    carried = 0
    for a, b in zip(recs, recs[1:]):
        if abs(a[3] - b[1]) < 0.01 and abs(a[4] - b[2]) < 0.01:
            assert b[12] == pytest.approx(a[12] + _len(a), abs=0.05)
            carried += 1
    assert carried > 10
    # (the dash lines' texture start is that distance in dash lengths: s0 = along / (DASH + GAP), mod 1)
    dashes = [w for w in lua.eval("AGPS_WIDGETS").values()
              if w._shown and w._kind == "Line" and "Dash" in str(w._tex) and w.agpsS0 is not None]
    s0s = {round(w.agpsS0, 2) for w in dashes}
    assert len(s0s) > 5  # (not all 0, as when each piece started afresh)


def test_widths_snap_to_whole_pixels_and_the_join_texture_is_linear_at_most(game, fake):
    lua, ns = game
    G = ns.GPS
    route, pts = _route(lua, ns)
    fake(route, pts[len(pts) // 2])
    lua.execute("AGPS_OLD_PSS = GetPhysicalScreenSize GetPhysicalScreenSize = function() return 1920, 1080 end")
    try:
        _draw(lua, ns, 2500)
        ppu = 1080 / 768
        lines = [w for w in lua.eval("AGPS_WIDGETS").values() if w._shown and w._kind == "Line" and w.agpsW is not None
                 and w.agpsX1 is not None]
        assert lines
        for w in lines:
            px = w.agpsW * ppu
            assert abs(px - round(px)) < 1e-6 and px >= 1, w.agpsW
        caps = _caps(lua)
        assert caps
        for w in caps:
            assert w._filter in (None, "LINEAR", "NEAREST")  # (never above LINEAR: the client crashes)
            px = w.agpsCapW * ppu
            assert abs(px - round(px)) < 1e-6
    finally:
        lua.execute("GetPhysicalScreenSize = AGPS_OLD_PSS")
    # the media file: a white disc with soft alpha edges, square, a power of two
    from PIL import Image
    from azerothgps.paths import ADDON_DIR
    im = Image.open(ADDON_DIR / "Media" / "LineJoin.tga")
    assert im.size == (32, 32) and im.mode == "RGBA"
    alphas = {im.getpixel((x, y))[3] for x in range(32) for y in range(32)}
    assert im.getpixel((16, 16))[3] == 255 and im.getpixel((0, 0))[3] == 0 and any(0 < a < 255 for a in alphas)
    assert {im.getpixel((x, y))[:3] for x in range(32) for y in range(32)} == {(255, 255, 255)}


def test_lines_off_draws_each_piece_as_before(game, fake):
    # (/agps debug lines: G.lineMerge off, no merging and no round joins)
    lua, ns = game
    G = ns.GPS
    route, pts = _route(lua, ns)
    fake(route, pts[len(pts) // 2])
    G.lineMerge = False
    recs = _draw(lua, ns, 2500)
    assert not any(sg[13] for sg in recs)
    assert not _caps(lua)


def test_the_minimap_square_merges_and_joins_its_route_too(game, fake):
    lua, ns = game
    G, N = ns.GPS, ns.Nav
    route, pts = _route(lua, ns, n=400, spacing=(1, 2, 3), length=600.0, wiggle=60.0, dotted_every=99)
    fake(route, pts[len(pts) // 2])
    lua.execute("AGPS_NS.Nav.route = AGPS_FAKE_ROUTE; AGPS_NS.Nav.dest = { x = 0, y = 0, cont = 0 }")
    try:
        merged = G.UpdateMinimapRoute(True)
        caps = sum(1 for w in lua.eval("AGPS_WIDGETS").values()
                   if w._shown and w._kind == "Texture" and "LineJoin" in str(w._tex) and w._pt and w._pt[1] == "CENTER"
                   and w._pt[2] is not None and w._pt[2] != G.markLayer)
        G.lineMerge = False
        flat = G.UpdateMinimapRoute(True)
        assert 0 < merged < flat, (merged, flat)
        assert caps > 0
    finally:
        lua.execute("AGPS_NS.Nav.route = nil; AGPS_NS.Nav.dest = nil")
