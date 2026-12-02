"""1.4.4: Kooki3z's Blackrock Depths run in game, 2026-11-29 ("Look at BRD run in latest video, still some issues"): from
the Molten Span's bridge at 234 (GM.log: (-7635, -1021)) up the ramp onto the ring over the lava, round the ring and
down the tomb's coil to the span's floor, then through the Grinding Quarry and the Masonary to Blackrock Depths' door.

1. On the ring over Molten Core's portal (its outside spot on the span's floor, 181, 80 yd under the ring at 262) the
   floor followed started down on the span: Nav.TrackCityZ took any portal's height within TRACK_LIFT_YD as the
   player's, as a lift's foot. The route went from the span ("Leave the road" in 148, 396 yd) while he was on the ring,
   and on round the ring no route was worked out at all: the directions stood still at "993 yd, take the ramp up in 67
   yd" for 30 s. A portal's floor is the player's only on coming out of its dungeon now.
2. In the Masonary "Turn left now", "turn right in 36 yd" and back: his walk's road from the span's floor to the door
   (#927's piece 1795410792) was one straight line between its ends' heights, 4-6 yd over the floor walked; the floor
   followed was the road's and the route started on the rock over the floor. Router.ZBends puts nodes on a walk deep
   under the ground too (Router.HALLS_DEEP_Z).
3. "Through elite territory: Blackchar Cave", "This route goes through Blackchar Cave (elite enemies)" and "Turn left
   now toward Blackchar Cave": the map label nearest, a cave out in Searing Gorge. Down under the ground the room's
   own name is said (Nav.RoomNameAt: The Grinding Quarry, The Masonary).
4. Round the coil from the tomb's door the route counted a way from the corridor (262) straight down onto the 250 turn
   under it: the world grid's links along his walk were baked from its road at its ends' heights only (259 at the
   door to 213 at the coil's foot, straight between: 253 at the corridor's end, the 250 turn's floor), before the roads
   took the walk's own heights (1.4.2's Router.ZBends). Walked along the corridor the directions stood still, then
   grew 47 yd. Blackrock Mountain's region (WG0 4:5) baked again.
"""

import json
import math

import pytest

pytest.importorskip("lupa")

from test_brd_switchback_142 import BRD, ROOT, WALK, _dense, _pieces, game  # noqa: F401

START = (-7634.4, -1022.4)  # (his video's first frame, 25.8 30.9 on Burning Steppes' map: the bridge at 234)
# (from the start up the ramp onto the ring, as the route goes and he walked: to the head of his recorded walk)
HEAD = [(-7634.4, -1022.4, 234.0), (-7609, -1016, 241), (-7587, -1012, 244), (-7575, -1018, 244), (-7520, -1045, 262),
        (-7494.7, -1073.4, 265.0)]
MC_PORTAL = (-7508.3, -1039.7, 180.9)  # (Molten Core's portal's outside spot, Data/Instances.lua)
MC = 20409
SPAN_FLOOR = 190  # (under this: the span's floor and the halls past it; the ring is over 255)
BLACKCHAR = "Blackchar Cave"
AGAIN = 1796168795  # (#1037: his walk from the span's floor to the door, recorded again on 2026-12-01)


def _start(lua, ns, x, y):
    N, G = ns.Nav, ns.GPS
    N.Clear()
    N.ResetGridTrack()
    N.ResetRouteTrack()
    N.ResetTrack()
    N.instanceAt = None
    lua.execute(f"AGPS_T = (AGPS_T or 1000) + 60; AGPS_MAP = 1428; AGPS_POS = {{ {x}, {y}, 0 }}")
    ents = G.InstanceEntrances(0)
    e = next(ents[i] for i in range(1, len(ents) + 1) if ents[i].level == BRD)
    assert G.AddStopAt(e.x, e.y, e.name, e.cont)
    G.ConfirmRoute()
    for _ in range(40):
        lua.execute("AGPS_T = AGPS_T + 0.5")
        G.Update()
        if N.route and not N.route.pending:
            break


def _his_walk():
    p = _pieces()
    return (_dense(HEAD) + _dense(p[WALK[0]] + p[WALK[1]][1:])[1:] + _dense(p[WALK[2]])[1:]
            + _dense(p[WALK[3]] + p[WALK[4]][1:])[1:])


def _total(ns, r):
    path, _ = ns.Turns.Ahead(r)
    return path.total if path else None


def _maneuvers(ns, r):
    _, ms = ns.Turns.Ahead(r)
    return [(str(ms[j].text), ms[j].toward and str(ms[j].toward), round(ms[j].dist)) for j in range(1, len(ms) + 1)]


def test_a_portal_s_floor_is_the_player_s_only_coming_out_of_its_dungeon(game):  # noqa: F811
    lua, ns = game
    N = ns.Nav
    x, y = MC_PORTAL[0] - 2, MC_PORTAL[1] - 2
    try:
        lua.execute("AGPS_T = (AGPS_T or 1000) + 60")
        N.ResetCityTrack()
        N.instanceAt = None
        got = N.TrackCityZ(0, x, y)
        assert got is None or got > 255, got  # (the ring over it, or unknown: never the portal's 181)
        lua.execute("AGPS_T = AGPS_T + 60")
        N.ResetCityTrack()
        N.instanceAt = lua.eval(f"{{ level = {MC}, at = GetTime() - 2 }}")
        assert abs(N.TrackCityZ(0, x, y) - MC_PORTAL[2]) < 0.5  # (just come out of Molten Core: its portal's floor)
    finally:
        N.instanceAt = None
        N.ResetCityTrack()


def test_up_onto_the_ring_and_round_it_the_floor_and_the_routes_stay_on_the_ring(game):  # noqa: F811
    """His walk from the bridge up onto the ring over Molten Core's portal and round the ring to the tomb: the floor
    followed is never the span's under it, there's a route all the way and it gets shorter as he walks it (before: the
    floor followed 180 from the portal on, a route from the span, then none)."""
    lua, ns = game
    N, G = ns.Nav, ns.GPS
    walk = _his_walk()
    p = _pieces()
    ring_end = len(_dense(HEAD)) + len(_dense(p[WALK[0]] + p[WALK[1]][1:])) - 2  # (the tomb's door: the coil's head)
    try:
        _start(lua, ns, *START)
        t0 = _total(ns, N.route)
        assert t0 and 900 < t0 < 1100, t0  # (up onto the ring, round it, down the coil: as the route went in game)
        low, none, short, last = [], [], [], t0
        for i, (x, y, z) in enumerate(walk[:ring_end]):
            lua.execute(f"AGPS_T = AGPS_T + 0.3; AGPS_POS[1], AGPS_POS[2] = {x}, {y}")
            G.Update()
            fz = N.FollowedZ()
            if fz is not None and fz < SPAN_FLOOR:
                low.append((i, round(x), round(y), round(fz)))
            r = N.route
            if not r:
                none.append((i, round(x), round(y)))
                continue
            t = _total(ns, r)
            if t is not None and t < 600:  # (from the span's floor: 396-410 yd)
                short.append((i, round(x), round(y), round(t)))
            last = t if t is not None else last
        assert not low, low[:6]
        assert not none, none[:6]
        assert not short, short[:6]
        assert last < t0 - 250, (t0, last)  # (the ring walked: the route counted down along it)
    finally:
        N.Clear()


def test_the_road_to_the_door_has_the_walk_s_heights(game):  # noqa: F811
    """At every point of his walk from the span's floor to the door a road nearby is at the walk's height (within 3
    yd): before, 4-6 yd over it from the span to the Masonary (178 for 175, 177 for 172, 175 for 170). He walked it
    again on 2026-12-01 (#1037, 1796168795: the same heights, up to 4 yd beside the old walk by the door's corridor),
    and that newer road took the old one's place there: the newer walk's points have a road within 2 yd, the older's
    one within 4.5 yd (the corridor's width)."""
    lua, ns = game
    R = ns.Router
    d = json.loads((ROOT / "overrides" / "roads_0.geojson").read_text(encoding="utf-8"))
    f = next(f for f in d["features"] if f["properties"].get("time") == AGAIN)
    again = [(x, y, z) for (x, y), z in zip(f["geometry"]["coordinates"], f["properties"]["zs"])]
    off = []
    # (the newer walk's last point, at the door, is trimmed off its road; the older walk's end covers it)
    for pts, reach in ((again[:-1], 2.0), (_pieces()[WALK[4]], 4.5)):
        for x, y, z in pts:
            hs = R.HeightsNear(0, x, y, reach)
            near = [hs[i].z for i in range(1, len(hs) + 1)] if hs else []
            if not any(abs(h - z) <= 3 for h in near):
                off.append((reach, round(x), round(y), round(z, 1), sorted(round(h) for h in near)))
    assert not off, off[:8]


def test_through_the_quarry_and_the_masonary_the_floor_is_the_walk_s_and_no_jog(game):  # noqa: F811
    """Walked from the span's floor through the Grinding Quarry and the Masonary to the door: the floor followed is the
    walk's (within 4 yd) and no step says to turn back or jog off ("Make a U-turn", "Turn left now" and back in the
    Masonary before: the route from the rock over the floor)."""
    lua, ns = game
    N, G = ns.Nav, ns.GPS
    p = _pieces()
    walk = _dense(p[WALK[4]])
    x0, y0, _ = walk[0]
    try:
        _start(lua, ns, x0, y0)
        floor, back = [], []
        for i, (x, y, z) in enumerate(walk):
            lua.execute(f"AGPS_T = AGPS_T + 0.3; AGPS_POS[1], AGPS_POS[2] = {x}, {y}")
            G.Update()
            fz = N.FollowedZ()
            if fz is not None and abs(fz - z) > 4:
                floor.append((i, round(x), round(y), round(z, 1), round(fz, 1)))
            r = N.route
            if r and math.dist((x, y), walk[-1][:2]) > 30:
                ms = _maneuvers(ns, r)
                if any(t.startswith("Make a U-turn") or t.startswith("Sharp") for t, _, d in ms if d < 60):
                    back.append((i, round(x), round(y), ms[:3]))
        assert not floor, floor[:8]
        assert not back, back[:6]
    finally:
        N.Clear()


def test_the_elite_halls_are_named_by_their_rooms_never_blackchar_cave(game):  # noqa: F811
    """The route from the span's floor to Blackrock Depths' door through the Anvilrage's elite halls: named by the rooms
    it walks (The Grinding Quarry, The Masonary), and no step says "toward Blackchar Cave"."""
    lua, ns = game
    N = ns.Nav
    rooms = {"The Grinding Quarry", "The Masonary"}
    assert N.RoomNameAt(0, -7450, -1007, 172) == "The Grinding Quarry"
    assert N.RoomNameAt(0, -7275, -914, 165) == "The Masonary"
    assert N.UnderGround(0, -7275, -914, 165) and not N.UnderGround(0, -7275, -914, None)
    try:
        for x, y in ((-7487.0, -1039.0), START):  # (on the span's floor past the ring; his start)
            _start(lua, ns, x, y)
            r = N.route
            assert r
            h = N.HostileOnRoute(r)
            names = [str(h[i][1]) for i in range(1, len(h) + 1)] if h else []
            assert names and set(names) <= rooms, names
            ms = _maneuvers(ns, r)
            assert not [m for m in ms if m[1] == BLACKCHAR], ms
    finally:
        N.Clear()


def test_the_grid_s_way_round_the_coil_is_the_walk_s_not_through_the_corridor_s_floor(game):  # noqa: F811
    """The world grid's walk from the tomb's door (the ring's end, 260) to the 250 turn under the corridor: along the
    corridor at its height and round the 259 and 255 turns as he walked them, never from the corridor down onto the
    turn under it (before: a baked link at 257-253 along the corridor ending on the 250 turn's floor)."""
    lua, ns = game
    WG = ns.WorldGrid
    c = WG.Cont(0)
    r = WG.Walk(c, -7561.0, -1130.0, 260.0, -7577.0, -1114.0, 250.0, lua.table())
    assert r
    pts = [(r.pts[2 * i - 1], r.pts[2 * i], r.fz[i]) for i in range(1, len(r.pts) // 2 + 1)]
    corridor = [(round(x), round(y), round(z, 1)) for x, y, z in pts
                if -7598 <= x <= -7568 and -1127 <= y <= -1121 and z < 258]
    assert not corridor, pts
    assert min(math.dist((x, y), (-7618.0, -1118.0)) for x, y, _ in pts) < 8, pts  # (round the 255 turn)


def test_his_whole_walk_the_distance_counts_down_and_never_says_jump(game):  # noqa: F811
    """His whole walk from the bridge to Blackrock Depths' door: there's a route at every step, the yards left never
    grow by more than a few yards from one step to the next (before: frozen on the ring, then 47-63 yd more round the
    coil, a way through the corridor's floor or a 22 yd drop off the ledge by the tomb's door counted first), and no
    step says to jump."""
    lua, ns = game
    N, G = ns.Nav, ns.GPS
    walk = _his_walk()
    try:
        _start(lua, ns, *START)
        grew, jumps, none, last = [], [], [], None
        for i, (x, y, z) in enumerate(walk):
            lua.execute(f"AGPS_T = AGPS_T + 0.3; AGPS_POS[1], AGPS_POS[2] = {x}, {y}")
            G.Update()
            r = N.route
            if not r:
                if math.dist((x, y), walk[-1][:2]) > 20:
                    none.append((i, round(x), round(y)))
                continue
            t = _total(ns, r)
            if t is not None and last is not None and t > last + 8:
                grew.append((i, round(x), round(y), round(z), round(last), round(t)))
            last = t if t is not None else last
            _, ms = ns.Turns.Ahead(r)
            j = [str(ms[k].text) for k in range(1, len(ms) + 1) if ms[k].kind == "drop"]
            if j:
                jumps.append((i, round(x), round(y), round(z), j))
        assert not none, none[:6]
        assert not grew, grew[:6]
        assert not jumps, jumps[:6]
    finally:
        N.Clear()
