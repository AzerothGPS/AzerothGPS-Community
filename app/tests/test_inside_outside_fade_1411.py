"""Inside and outside (1.4.11, Kooki3z 2026-12-11: "make it clear the route either goes inside a place (cave/building/
etc)"), with the whole addon (gameharness).

During any route the part on the other side of an entrance from the player draws at InsideFade's ALPHA: out in the open
air the stretches in a cave or a building, inside one the open air's, "until actually outside". The places are the
directions' own (Turns' T.Places: "Enter the cave", "Go into the building"), worked out once a part. The player's side
needs the game's IsIndoors and one of those places at the spot (a roof or an archway the game calls indoors is neither),
and turns at a doorway only after InsideFade's HOLD_S and PAST_YD. The herbs and ore follow it (Layers'
Lay.CaveNodeAlpha). The GPS map (and world-map mode, the same redraw) and the minimap draw it."""

import math

import pytest

from test_frame_budget import _VM_CLOCK, VM_HOOK, VM_PER_MS
from test_map_layers import _draw, _host_world_map, game, gps  # noqa: F401  (the fixtures)

# (Arathi Highlands: the Drywhisker gorge's open floor, and Kooki3z's Iron Deposit well inside the cave's tunnels)
OPEN = (-1009.3, -3714.3)
CAVE = (-955.6, -3934.5)
HERE = (-985.0, -3830.0)  # (between them: test_cave_node_opacity_1411's)


def _indoors(lua, on):
    lua.execute(f"IsIndoors = function() return {'true' if on else 'false'} end")


@pytest.fixture
def fade(gps):
    lua, ns = gps
    IF, N = ns.InsideFade, ns.Nav
    IF.Reset()
    N.ResetTrack()
    yield lua, ns
    IF.ON = True
    IF.Reset()
    N.ResetTrack()
    N.Clear()
    _indoors(lua, False)
    lua.execute("AGPS_POS = nil; AGPS_FAKE_ROUTE = nil")


_cached = {}


def _real_route(lua, ns, start, dest, cont=0):
    """The route the addon works out from `start` to `dest`: its parts as Lua tables of their own (pts, kinds, zs, fz)."""
    key = (start, dest, cont, bool(ns.settings.gps.worldGrid))
    if key in _cached:
        return _cached[key]
    N = ns.Nav
    N.Clear()
    lua.execute(f"AGPS_POS = {{ {start[0]}, {start[1]}, {cont} }}")
    N.SetStops(lua.eval(f"{{ {{ x = {dest[0]}, y = {dest[1]}, cont = {cont} }} }}"), False, "red")
    for _ in range(80):
        lua.execute("AGPS_T = AGPS_T + 0.5")
        ns.GPS.Update()
        if N.route and not N.route.pending and not N.route.standIn:
            break
    r = N.route
    assert r and not r.pending
    copy = lua.eval("""function(r)
      local out = {}
      for k, p in ipairs(r.parts) do
        local c = { cont = p.cont, stop = p.stop, pts = {}, kinds = {}, zs = p.zs and {} or nil, fz = p.fz and {} or nil }
        for i = 1, #p.pts do c.pts[i] = p.pts[i] end
        for i = 1, #p.kinds do c.kinds[i] = p.kinds[i] end
        for i = 1, #p.pts / 2 do
          if c.zs then c.zs[i] = p.zs[i] end
          if c.fz then c.fz[i] = p.fz[i] end
        end
        out[k] = c
      end
      return { parts = out }
    end""")(r)
    N.Clear()
    _cached[key] = copy
    return copy


def _cave_route(lua, ns):
    r = _real_route(lua, ns, OPEN, CAVE)
    p = r.parts[1]
    places = _places(ns, r, p)
    assert any(places) and not all(places), places  # (in the open, then into the cave)
    assert not places[0] and places[-1] == "cave"
    return r, p, places


def _places(ns, r, p):
    n = len(p.pts) // 2
    return [ns.InsideFade.Place(r, p, i) for i in range(1, n)]


def _stand(lua, ns, x, y, inside, z=None, cont=0):
    lua.execute(f"AGPS_POS = {{ {x}, {y}, {cont} }}; AGPS_T = AGPS_T + 1")
    _indoors(lua, inside)
    if z is not None:
        ns.Nav.SetTrackForTests(cont, x, y, z)
    ns.InsideFade.Reset()  # (a spot of its own: taken at once, no doorway hold)
    return ns.InsideFade.Update()


def test_out_in_the_open_the_cave_part_is_at_half(fade):
    lua, ns = fade
    IF = ns.InsideFade
    r, p, places = _cave_route(lua, ns)
    assert _stand(lua, ns, *OPEN, inside=False) is False
    a = [IF.PartAlpha(r, p, i) for i in range(1, len(places) + 1)]
    for place, alpha in zip(places, a):
        assert alpha == (IF.ALPHA if place else 1), (place, alpha)
    assert IF.ALPHA == 0.5


def test_inside_the_cave_the_open_air_part_is_at_half(fade):
    lua, ns = fade
    IF = ns.InsideFade
    r, p, places = _cave_route(lua, ns)
    n = len(p.pts) // 2
    end = (p.pts[2 * n - 1], p.pts[2 * n])
    z = (p.fz and p.fz[n]) or (p.zs and p.zs[n]) or None
    assert _stand(lua, ns, *end, inside=True, z=z) is True
    a = [IF.PartAlpha(r, p, i) for i in range(1, len(places) + 1)]
    for place, alpha in zip(places, a):
        assert alpha == (1 if place else IF.ALPHA), (place, alpha)


def test_the_followed_first_part_reads_the_whole_parts_places(fade):
    lua, ns = fade
    IF = ns.InsideFade
    r, p, places = _cave_route(lua, ns)
    _stand(lua, ns, *OPEN, inside=False)
    places = _places(ns, r, p)
    tagged = IF.stats.tagged
    k = 4
    trimmed = lua.eval("""function(full, k)
      local t = { cont = full.cont, pts = { full.pts[2 * k - 1] + 0.5, full.pts[2 * k] }, kinds = {} }
      for j = k + 1, #full.pts / 2 do t.pts[#t.pts + 1], t.pts[#t.pts + 2] = full.pts[2 * j - 1], full.pts[2 * j] end
      for j = k, #full.kinds do t.kinds[#t.kinds + 1] = full.kinds[j] end
      return t
    end""")(p, k)
    fr = lua.eval("function(full, t, k) return { parts = { t }, fullFirst = full, followIdx = k } end")(p, trimmed, k)
    got = [IF.Place(fr, trimmed, i) for i in range(1, len(places) - k + 2)]
    assert got == places[k - 1:]
    assert IF.stats.tagged == tagged  # (nothing worked out again as the player walks)


def test_a_roof_or_archway_the_game_calls_indoors_doesnt_fade(fade):
    # (Orgrimmar's south gate and Tirisfal's open fields, IsIndoors saying indoors: no cave, no building, no inside
    # road there. The player stays outside, and a route out there stays at full)
    lua, ns = fade
    IF = ns.InsideFade
    b = ns.Maps[1454].bounds
    gate = (b[3] - 49.5 / 100 * (b[3] - b[1]), b[4] - 92.0 / 100 * (b[4] - b[2]))
    assert _stand(lua, ns, *gate, inside=True, cont=1) is False
    assert _stand(lua, ns, 2000.0, 0.0, inside=True) is False
    r = _real_route(lua, ns, (2000.0, 0.0), (2060.0, 40.0))
    _stand(lua, ns, 2000.0, 0.0, inside=True)
    for p in r.parts.values():
        n = len(p.pts) // 2
        assert all(IF.PartAlpha(r, p, i) == 1 for i in range(1, n))
    # (and the same spots in the cave, the game saying outdoors: not inside either)
    assert _stand(lua, ns, -953.6, -3895.3, inside=False) is False
    assert _stand(lua, ns, -953.6, -3895.3, inside=True) is True


def test_no_turn_within_the_doorway_hold(fade):
    lua, ns = fade
    IF = ns.InsideFade
    raw = {"v": False}
    real = IF.InsideAt
    IF.InsideAt = lambda level, x, y: raw["v"]
    try:
        x0, y0 = -990.0, -3800.0
        lua.execute(f"AGPS_POS = {{ {x0}, {y0}, 0 }}; AGPS_T = 7000")
        IF.Reset()
        assert IF.Update() is False
        gen = IF.gen

        def at(dx, t):
            lua.execute(f"AGPS_POS = {{ {x0 + dx}, {y0}, 0 }}; AGPS_T = {7000 + t}")
            return IF.Update()

        # in through the door: the inside held, but not long enough yet
        raw["v"] = True
        assert at(1.2, 0.2) is False
        assert at(2.5, 0.45) is False
        # long enough, but standing in the doorway (under PAST_YD from where it turned)
        assert at(2.6, 2.0) is False
        assert at(2.0, 3.0) is False
        # back and forth across the doorway: never turns
        for k in range(10):
            raw["v"] = k % 2 == 0
            assert at(1.2 + 0.4 * (k % 2), 3.2 + 0.2 * k) is False
        assert IF.gen == gen
        # walked in, PAST_YD on and HOLD_S held: inside
        raw["v"] = True
        at(1.5, 6.0)
        assert at(1.5 + IF.PAST_YD + 0.5, 6.2) is False  # (moved, but the hold just began)
        assert at(1.5 + IF.PAST_YD + 1.0, 6.0 + IF.HOLD_S + 0.05) is True
        assert IF.gen == gen + 1
        # and out again the same way
        raw["v"] = False
        assert at(1.0, 7.0) is True
        assert at(1.0 - IF.PAST_YD - 1.0, 7.0 + IF.HOLD_S + 0.05) is False
        # a teleport (or a login): taken at once
        raw["v"] = True
        lua.execute(f"AGPS_POS = {{ {x0 + 500}, {y0}, 0 }}; AGPS_T = 7010")
        assert IF.Update() is True
    finally:
        IF.InsideAt = real


def _route_alphas(lua, ns, r, x, y, inside, world_map=False):
    """The GPS map's route lines (its redraw, the same in world-map mode) with the player at (x, y) on the side
    `inside`: each line's alpha, in drawn order."""
    G, IF, st = ns.GPS, ns.InsideFade, ns.settings.gps
    if world_map and not G.WorldMapHosted():
        _host_world_map(lua, ns)
    st.zoom, st.routeSlopeShade = 400, False
    lua.globals().AGPS_FAKE_ROUTE = r
    lua.execute("AGPS_NS.Nav.Route = function() return AGPS_FAKE_ROUTE end")
    G.lineMerge = False
    real = IF.InsideAt
    IF.InsideAt = lambda level, px, py: inside
    try:
        _stand(lua, ns, x, y, inside)
        assert IF.side is inside
        G.Follow()
        _draw(lua, G)
        segs, n = G.DrawnSegs()
        return [round(segs[i][7], 3) for i in range(1, n + 1) if segs[i][8]]
    finally:
        IF.InsideAt = real
        G.lineMerge = True


@pytest.mark.parametrize("world_map", [False, True])
def test_the_map_draws_it_both_ways(fade, world_map):
    # (at the cave's mouth, both sides in view: each line at half one way and full the other)
    lua, ns = fade
    N = ns.Nav
    r, p, places = _cave_route(lua, ns)
    first = places.index("cave") + 1
    mouth = (p.pts[2 * first - 1], p.pts[2 * first])
    saved, learn = N.Route, N.LearnOnRoute
    N.LearnOnRoute = lua.eval("function() return {} end")  # (no flight master's detour line: not the route's own)
    try:
        out = _route_alphas(lua, ns, r, *mouth, inside=False, world_map=world_map)
        inn = _route_alphas(lua, ns, r, *mouth, inside=True, world_map=world_map)
        assert out and len(out) == len(inn), (out, inn)
        assert 0.5 in out and 1 in out and 0.5 in inn and 1 in inn, (out, inn)
        assert all((u == 0.5) != (v == 0.5) for u, v in zip(out, inn)), list(zip(out, inn))
        assert all(u in (0.5, 1) for u in out + inn), (out, inn)
    finally:
        N.Route, N.LearnOnRoute = saved, learn


def test_the_minimap_draws_it_and_again_when_the_player_turns(fade):
    lua, ns = fade
    G, IF = ns.GPS, ns.InsideFade
    r, p, places = _cave_route(lua, ns)
    rr = lua.eval("function(r) r.pts = r.parts[1].pts; r.kinds = r.parts[1].kinds; return r end")(r)
    lua.globals().AGPS_FAKE_ROUTE = rr
    lua.execute("AGPS_NS.Nav.route = AGPS_FAKE_ROUTE; AGPS_NS.Nav.dest = { x = 0, y = 0, cont = 0 }")
    hook = lua.eval("""function()
      local G = AGPS_NS.GPS
      local mm = G.minimapRoute
      G.UpdateMinimapRoute(true)
      for i = 1, #mm.lines do
        mm.lines[i].SetColorTexture = function(l, r, g, b, a) l._alpha = a end
      end
    end""")
    read = lua.eval("""function()
      local mm = AGPS_NS.GPS.minimapRoute
      local out = {}
      for i = 1, mm.used do out[i] = mm.lines[i]._alpha or -1 end
      return out, mm.used, mm.draws
    end""")
    first = places.index("cave") + 1
    mid = (p.pts[2 * first - 1], p.pts[2 * first])  # (at the cave's mouth: both sides on the minimap)
    real = IF.InsideAt
    try:
        _stand(lua, ns, *mid, inside=False)
        hook()
        G.UpdateMinimapRoute(True)
        a, used, draws = read()
        assert used > 0
        out = [round(a[i], 3) for i in range(1, used + 1)]
        top = max(out)
        assert any(v <= 0.5 * top + 1e-6 for v in out) and top in out, out  # (the cave's at half)
        # (the player inside now: drawn again with no forcing, the halves the other way round)
        lua.execute("AGPS_T = AGPS_T + 1")
        assert G.UpdateMinimapRoute(False) == used and read()[2] == draws  # (nothing changed: not drawn)
        IF.InsideAt = lambda level, x, y: True
        IF.side = None
        lua.execute("AGPS_T = AGPS_T + 1")
        G.UpdateMinimapRoute(False)
        b, used2, draws2 = read()
        assert IF.side is True and draws2 == draws + 1
        out2 = [round(b[i], 3) for i in range(1, used2 + 1)]
        assert out2 != out
        assert any(v <= 0.5 * max(out2) + 1e-6 for v in out2) and max(out2) == top
    finally:
        IF.InsideAt = real
        lua.execute("AGPS_NS.Nav.route = nil; AGPS_NS.Nav.dest = nil")


def _node_buttons(lua, ns):
    mine = lua.eval("""function(w, c)
      local p = w
      while p do
        if rawequal(p, c) then return true end
        p = p.GetParent and p:GetParent() or nil
      end
      return false
    end""")
    c = ns.GPS.Canvas()
    return {(w.wx, w.wy): (w._alpha if w._alpha is not None else 1) for w in lua.eval("AGPS_WIDGETS").values()
            if w._shown and mine(w, c) and w.kind == 4 and w.node == "ore" and w.wx is not None}


def _near(table, p):
    k = min(table, key=lambda q: (q[0] - p[0]) ** 2 + (q[1] - p[1]) ** 2)
    assert (k[0] - p[0]) ** 2 + (k[1] - p[1]) ** 2 < 4, (k, p)
    return table[k]


@pytest.mark.parametrize("world_map", [False, True])
def test_the_nodes_turn_with_the_player(fade, world_map):
    lua, ns = fade
    G, st, db, Lay = ns.GPS, ns.settings.gps, ns.db, ns.Layers
    was = {k: st[k] for k in ("layerHerbs", "layerOre", "nodeFilter", "zoom", "oreIconOpacity")}
    saved_nodes = db.nodes
    db.nodes = lua.eval("{}")
    st.layerHerbs, st.layerOre, st.nodeFilter, st.oreIconOpacity = True, True, lua.eval("{}"), None
    try:
        for q in (CAVE, OPEN):
            Lay.AddNode(0, q[0], q[1], "Iron Deposit", "ore")
        if world_map:
            _host_world_map(lua, ns)
        st.zoom = 400

        def alphas(x, y, inside):
            _stand(lua, ns, x, y, inside)
            G.ApplySettings()
            G.LayersChanged()
            _draw(lua, G)
            return _node_buttons(lua, ns)

        Lay.CAVE_NODE_ALPHA = 1
        plain = alphas(*HERE, inside=False)
        Lay.CAVE_NODE_ALPHA = 0.5
        out = alphas(*HERE, inside=False)
        assert ns.InsideFade.side is False
        assert _near(out, CAVE) == pytest.approx(0.5 * _near(plain, CAVE))
        assert _near(out, OPEN) == pytest.approx(_near(plain, OPEN))
        inn = alphas(-953.6, -3895.3, inside=True)  # (down in the cave's tunnels)
        assert ns.InsideFade.side is True
        # (the center fade is by the spot on the screen: compared with the same spot's plain draw)
        Lay.CAVE_NODE_ALPHA = 1
        plain_in = alphas(-953.6, -3895.3, inside=True)
        Lay.CAVE_NODE_ALPHA = 0.5
        assert _near(inn, CAVE) == pytest.approx(_near(plain_in, CAVE))
        assert _near(inn, OPEN) == pytest.approx(0.5 * _near(plain_in, OPEN))
        # the minimap's icons alike
        icons = G.MinimapIconList(HERE[0], HERE[1], 0, 400)
        mm = {(i[1], i[2]): i[9] for i in icons.values() if i[9] is not None}
        assert _near(mm, CAVE) == pytest.approx(G.NodeAlpha("ore"))
        assert _near(mm, OPEN) == pytest.approx(0.5 * G.NodeAlpha("ore"))
    finally:
        Lay.CAVE_NODE_ALPHA = 0.5
        db.nodes = saved_nodes
        for k, v in was.items():
            st[k] = v
        G.LayersChanged()


# (the worst frame walking a route, fade on against off, on the slow client's instruction clock: test_frame_budget's)
UC = 10001


def _undercity_spot(ns):
    b = ns.Maps[1458].bounds
    return b[3] - 52.4 / 100 * (b[3] - b[1]), b[4] - 61.3 / 100 * (b[4] - b[2])


def _worst_frames(lua, ns, start, dest, cont, frames=24):
    """The worst frame walking the way from `start` to `dest` with the fade off and on, at each step the same frame
    drawn both ways (a frame before them takes the step's own work: a reroute's search, the places' job)."""
    G, N, IF = ns.GPS, ns.Nav, ns.InsideFade
    clock = lua.eval(_VM_CLOCK)
    IF.Reset()
    N.Clear()
    lua.execute(f"AGPS_POS = {{ {start[0]}, {start[1]}, {cont} }}")
    N.SetStops(lua.eval(f"{{ {{ x = {dest[0]}, y = {dest[1]}, cont = {dest[2]} }} }}"), False, "red")
    for _ in range(80):
        lua.execute("AGPS_T = AGPS_T + 0.5")
        G.Update()
        if N.route and not N.route.pending and not N.route.standIn:
            break
    r = N.route
    assert r and not r.pending
    p = r.fullFirst or r.parts[1]
    pts = [(p.pts[2 * i - 1], p.pts[2 * i]) for i in range(1, len(p.pts) // 2 + 1)]
    total = sum(math.dist(a, b) for a, b in zip(pts, pts[1:]))
    top = {False: 0.0, True: 0.0}
    for k in range(frames):
        s = total * k / frames
        x, y = pts[-1]
        for a, b in zip(pts, pts[1:]):
            d = math.dist(a, b)
            if s <= d and d > 0:
                x, y = a[0] + (b[0] - a[0]) * s / d, a[1] + (b[1] - a[1]) * s / d
                break
            s -= d
        lua.execute(f"AGPS_POS = {{ {x}, {y}, {cont} }}; AGPS_T = AGPS_T + 0.2")
        IF.ON = True
        G.Update()
        for flag in (False, True):
            IF.ON = flag
            lua.execute("AGPS_T = AGPS_T + 0.02")
            undo = clock(VM_PER_MS, VM_HOOK)
            try:
                a0 = lua.eval("AGPS_VM")
                G.Redraw()
                G.Update()
                G.UpdateMinimapRoute(True)
                top[flag] = max(top[flag], (lua.eval("AGPS_VM") - a0) / VM_PER_MS)
            finally:
                undo()
    IF.ON = True
    return top[False], top[True]


@pytest.mark.parametrize("trip", ["drywhisker", "undercity"])
def test_the_fade_costs_little_in_a_frame(fade, trip):
    lua, ns = fade
    if trip == "drywhisker":
        start, dest, cont = OPEN, (CAVE[0], CAVE[1], 0), 0
    else:
        x, y = _undercity_spot(ns)
        start, dest, cont = (1810.0, 240.0), (x, y, UC), 0  # (from the Ruins of Lordaeron's front)
    _indoors(lua, False)
    off, on = _worst_frames(lua, ns, start, dest, cont)
    print(f"\n{trip}: worst frame off {off:.2f} ms, on {on:.2f} ms")
    assert on <= off * 1.10 + 0.5, (off, on)


def test_working_out_the_places_is_once_a_part_and_cheap(fade):
    lua, ns = fade
    IF = ns.InsideFade
    r, p, places = _cave_route(lua, ns)
    clock = lua.eval(_VM_CLOCK)
    fresh = lua.eval("""function(p)
      local c = { cont = p.cont, pts = {}, kinds = p.kinds, zs = p.zs, fz = p.fz }
      for i = 1, #p.pts do c.pts[i] = p.pts[i] end
      return c
    end""")(p)
    undo = clock(VM_PER_MS, VM_HOOK)
    try:
        a0 = lua.eval("AGPS_VM")
        IF.Tag(fresh, False)
        ms = (lua.eval("AGPS_VM") - a0) / VM_PER_MS
    finally:
        undo()
    print(f"\nplaces of a {len(places)}-stretch part: {ms:.2f} ms")
    assert ms < 15, ms  # (a background job's, sliced in game; never a frame's)
