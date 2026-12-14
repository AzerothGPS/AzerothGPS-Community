"""A long route's lines kept from redraw to redraw while walking, placed again where nothing they're drawn by changed
(1.4.12; the whole addon, gameharness).

On foot along a 21 km route (Brill to Stormwind, flights and rides off), each redraw (5 a second) drew every stretch of
the route near the view again, though only the view had moved: its floor's, side's and slope's looks, the other
faction's guards and the swims worked out again for each, and its lines (#1420 made that cheaper). Now a stretch's lines
are kept in the ground's yards and placed again on the screen (G.KeepRouteSet, G.KeptSeg): only the followed first
part's cut stretch, new every few yards, and stretches newly in view are drawn. Anything they're drawn by changing (a
new route, the zoom, the level shown, the stops, the looks, the player's side of an entrance or floor) draws them all
afresh; turning the map moves them as they are.

The redraws go by the slow client's instruction clock (test_frame_budget's _VM_CLOCK, VM_PER_MS): the route's stretches
(EachSegmentNear's callbacks) took 1.6 ms a redraw on #1420's head, here under KEEP_CAP_MS. The lines drawn are a fresh
redraw's (G.lineKeep off) at every step of the walk, and after a reroute, a floor change, a zoom and a turn."""

import math

import pytest

from test_frame_budget import _VM_CLOCK, VM_HOOK, VM_PER_MS

STEP_S = 0.2  # (a redraw while walking: GPS.GLIDE_HZ, 5 a second)
WALK_YD = 1.4  # (yards a step: 7 yd/s)
STEPS = 200
KEEP_CAP_MS = 1.2  # (the stretches built a redraw: #1420's head 1.6 ms)
TOL = 0.01  # (UI units: far under a pixel)


@pytest.fixture(scope="module")
def walk():
    pytest.importorskip("lupa.lua51")
    from azerothgps.gameharness import start

    lua, ns = start()
    G, N = ns.GPS, ns.Nav
    N.FUN = False
    st = ns.settings.gps
    st.useFlights, st.avoidHighZones, st.avoidHostile = False, False, False
    for t in list((ns.Transports or lua.eval("{}")).values()):
        N.skipRides[N.RideKey(t)] = True
    lua.execute("AGPS_T = 1000")
    N.SetStops(lua.eval("{ { x = -8913, y = 554, cont = 0, name = 'Stormwind' } }"), False, "red")
    for _ in range(60):
        lua.execute("AGPS_T = AGPS_T + 3.5")
        G.Update()
    part = N.route.parts[1]
    pts = [(part.pts[i], part.pts[i + 1]) for i in range(1, len(part.pts), 2)]
    assert sum(math.dist(a, b) for a, b in zip(pts, pts[1:])) > 15000
    spots, cur, seg, left = [], pts[0], 0, 0.0
    while seg < len(pts) - 1 and len(spots) <= STEPS:
        while left > 0 and seg < len(pts) - 1:
            d = math.dist(cur, pts[seg + 1])
            if d <= left:
                cur, seg, left = pts[seg + 1], seg + 1, left - d
            else:
                f = left / d
                cur = (cur[0] + (pts[seg + 1][0] - cur[0]) * f, cur[1] + (pts[seg + 1][1] - cur[1]) * f)
                left = 0
        spots.append(cur)
        left += WALK_YD
    return lua, ns, spots[1:]


SNAP = """function(G)
  local pool, n = G.DrawnSegs()
  local out = {}
  for k = 1, n do
    local sg = pool[k]
    local c = sg[5]
    local col = type(c) == "table" and string.format("%.4f,%.4f,%.4f", c[1], c[2], c[3]) or tostring(c)
    out[k] = { sg[1], sg[2], sg[3], sg[4], string.format("%s|%s|%s|%s|%s|%s|%s", col, tostring(sg[6]), tostring(sg[7]),
      tostring(sg[8]), tostring(sg[9]), tostring(sg[10]), tostring(sg[13])) }
  end
  return out
end"""


def _snap(lua, G):
    return [(r[1], r[2], r[3], r[4], r[5]) for r in lua.eval(SNAP)(G).values()]


def _fresh(lua, G):
    """The same spot drawn afresh (G.lineKeep off), the kept lines left as they were."""
    kept = G.routeKeep
    G.lineKeep = False
    try:
        G.Update()
        return _snap(lua, G)
    finally:
        G.lineKeep = True
        G.routeKeep = kept


def _same(a, b, what):
    assert len(a) == len(b), f"{what}: {len(a)} lines kept, {len(b)} drawn afresh"
    for p, q in zip(a, b):
        assert p[4] == q[4], f"{what}: a line's look {p[4]} kept, {q[4]} afresh"
        assert max(abs(p[k] - q[k]) for k in range(4)) < TOL, f"{what}: {p[:4]} kept, {q[:4]} afresh"


def _step(lua, x, y):
    lua.execute(f"AGPS_T = AGPS_T + {STEP_S}; AGPS_POS[1], AGPS_POS[2] = {x}, {y}")


def test_walking_a_long_route_places_its_kept_lines_under_budget(walk):
    lua, ns, spots = walk
    G = ns.GPS
    lua.eval("""function(G)
        AGPS_CB, AGPS_CB_WAS = 0, G.EachSegmentNear
        G.EachSegmentNear = function(route, view, x, y, r, fn, ...)
          return AGPS_CB_WAS(route, view, x, y, r, function(...)
            local a = AGPS_VM
            fn(...)
            AGPS_CB = AGPS_CB + (AGPS_VM - a)
          end, ...)
        end
      end""")(G)
    undo = lua.eval(_VM_CLOCK)(VM_PER_MS, VM_HOOK)
    per, kept0 = [], G.keptStretches
    try:
        for x, y in spots[:80]:
            _step(lua, x, y)
            a = lua.eval("AGPS_CB")
            G.Update()
            per.append((lua.eval("AGPS_CB") - a) / VM_PER_MS)
    finally:
        undo()
        G.EachSegmentNear = lua.eval("AGPS_CB_WAS")
    avg = sum(per) / len(per)
    print(f"{len(per)} redraws: the stretches built in {avg:.2f} ms a redraw (worst {max(per):.2f}), "
          f"{(G.keptStretches - kept0) / len(per):.0f} placed again a redraw")
    assert G.keptStretches > kept0
    assert avg < KEEP_CAP_MS, f"{avg:.2f} ms a redraw building the route's lines in view"


def test_the_kept_lines_are_a_fresh_redraws_all_along_a_long_walk(walk):
    lua, ns, spots = walk
    G = ns.GPS
    kept0, n = G.keptStretches, 0
    for x, y in spots:
        _step(lua, x, y)
        G.Update()
        _same(_snap(lua, G), _fresh(lua, G), f"walking, step {n}")
        n += 1
    assert G.keptStretches - kept0 > 10 * len(spots)  # (most of the stretches each redraw kept)


def _settled(lua, ns, spots, k):
    G = ns.GPS
    for x, y in spots[k:k + 4]:
        _step(lua, x, y)
        G.Update()
    return spots[k + 4]


def test_no_kept_line_left_after_a_turn_a_zoom_a_floor_or_a_reroute(walk):
    lua, ns, spots = walk
    G, N, st = ns.GPS, ns.Nav, ns.settings.gps
    lua.execute("AGPS_FACING = 0; GetPlayerFacing = function() return AGPS_FACING end")
    # (a turn: heading up, the player turned; the kept lines turned with the map)
    st.rotate = True
    try:
        x, y = _settled(lua, ns, spots, 20)
        kept0 = G.keptStretches
        lua.execute("AGPS_FACING = 1.1")
        _step(lua, x, y)
        G.Update()
        assert G.keptStretches > kept0  # (placed again, turned)
        _same(_snap(lua, G), _fresh(lua, G), "a turn")
    finally:
        st.rotate = False
    # (a zoom)
    x, y = _settled(lua, ns, spots, 30)
    G.SetZoom(st.zoom * 1.7)
    _step(lua, x, y)
    G.Update()
    _same(_snap(lua, G), _fresh(lua, G), "a zoom")
    # (the player's floor: each stretch's floor key, G.FloorFadeKey; the route's stretches a floor off him faded,
    # G.PartFloorFade, as indoors)
    x, y = _settled(lua, ns, spots, 40)
    was, fade = G.FloorFadeKey, G.PartFloorFade
    G.FloorFadeKey = lua.eval("function(cont) return 'upstairs' end")
    G.PartFloorFade = lua.eval("function(part, i, pz) return pz == 'upstairs' and i % 2 == 0 and 0.4 or 1 end")
    try:
        _step(lua, x, y)
        G.Update()
        now = _snap(lua, G)
        assert any("|0.4|" in r[4] or "0.4" in r[4].split("|")[2] for r in now)  # (faded, a floor off)
        _same(now, _fresh(lua, G), "the player's floor")
    finally:
        G.FloorFadeKey, G.PartFloorFade = was, fade
    # (the player's side of an entrance, InsideFade)
    x, y = _settled(lua, ns, spots, 50)
    IF = ns.InsideFade
    IF.side, IF.gen = (not IF.side), IF.gen + 1
    G.Update()
    _same(_snap(lua, G), _fresh(lua, G), "the side of an entrance")
    # (a reroute: another stop)
    x, y = _settled(lua, ns, spots, 60)
    N.SetStops(lua.eval("{ { x = -9465, y = 64, cont = 0, name = 'Goldshire' } }"), False, "red")
    for _ in range(3):
        lua.execute("AGPS_T = AGPS_T + 3.5")
        G.Update()
    _same(_snap(lua, G), _fresh(lua, G), "a reroute")
