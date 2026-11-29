"""1.4.3: committed to the way where floors stack (Kooki3z 2026-11-28: "for routing to prevent route flipping mid
accent/decent, can we assume when routing in buildings with floors the route cant change without evidence to do so? im
thinking the hall of thanes problem that cob web tunnel is 2 ways up or down").

Ironforge's cobwebbed switchback down to the Hall of Thanes (Kooki3z's recorded walk, Roads.lua's FloorTracks 1795740878)
coils over itself: from about 230 yd along to its foot its upper turns lie over its lower ones, 30 to 40 yd apart in
height. Walked up it with a sample now and then over the other turn (x/y alone: the game gives no height), the floor
followed went to the lower turn's and the route worked out again from there went back down that turn, the way the
player had come up, for 8 samples running (N.FLOOR_COMMIT off). Committed, the way followed is kept: every
recalculation starts on its floor (Nav.StartFloor, Nav.CommitFloorAt), the following measures the player on it, and a
recalculated route off it isn't taken (Nav.HoldWay) until there's evidence (Nav.CommitEvidence, Follow).
"""

import json
import math
from pathlib import Path

import pytest

pytest.importorskip("lupa")

ROOT = Path(__file__).resolve().parents[2]
THANES_WALK = 1795740878  # (the Great Forge's floor, 502, down the switchback to the Hall of Thanes' way in, 399)
WAY_IN = (-4822.3, -932.4, 399.0)  # (the Hall of Thanes' way in: test_hall_of_thanes.py's)
BRD_WALK = (1795410704, 1795410730, 1795410740, 1795410783, 1795410792)  # (test_brd_switchback_142.py's)
BRD = 20230


@pytest.fixture(scope="module")
def game():
    from azerothgps.gameharness import start
    lua, ns = start()
    st = ns.settings.gps
    st.cityGrid, st.worldGrid = True, True
    ns.WorldGrid.Set(True)
    ns.CityGrid.Set(True)
    ns.Nav.FUN = False
    lua.execute("AGPS_LEVEL = 60")
    was = ns.Nav.FLOOR_COMMIT
    ns.Nav.FLOOR_COMMIT = True  # (off by default since 1.4.3: these tests pin the feature for its return)
    yield lua, ns
    ns.Nav.FLOOR_COMMIT = was
    lua.execute("IsIndoors = function() return false end")


def _side(lua, ns, side):
    ns.CharDB().faction = side
    lua.execute(f'UnitFactionGroup = function() return "{side}", "{side}" end')


def _road(time):
    d = json.loads((ROOT / "overrides" / "roads_0.geojson").read_text(encoding="utf-8"))
    f = next(f for f in d["features"] if f["properties"].get("time") == time)
    return [(x, y, z) for (x, y), z in zip(f["geometry"]["coordinates"], f["properties"]["zs"])]


def _dense(pts, step=2.0):
    out = []
    for a, b in zip(pts, pts[1:]):
        n = max(1, int(math.dist(a[:2], b[:2]) / step))
        out += [tuple(a[j] + (b[j] - a[j]) * k / n for j in range(3)) for k in range(n)]
    return out + [pts[-1]]


def _along(walk):
    out = [0.0]
    for a, b in zip(walk, walk[1:]):
        out.append(out[-1] + math.dist(a[:2], b[:2]))
    return out


def _where(walk, al, x, y, z):
    """(yards across, yards along) of the walk's point nearest (x, y) within 6 yd of height z."""
    best = None
    for a, b, la, lb in zip(walk, walk[1:], al, al[1:]):
        dx, dy = b[0] - a[0], b[1] - a[1]
        L2 = dx * dx + dy * dy or 1e-9
        f = max(0.0, min(1.0, ((x - a[0]) * dx + (y - a[1]) * dy) / L2))
        if z is not None and abs(a[2] + (b[2] - a[2]) * f - z) > 6:
            continue
        d = math.hypot(a[0] + dx * f - x, a[1] + dy * f - y)
        if best is None or d < best[0]:
            best = (d, la + (lb - la) * f)
    return best


def _heading(ns, walk, al, me):
    """The route's way along the walk from the player: + on along it, - back, None where the route isn't on it (its
    points from 6 to 30 yd on, by their own heights)."""
    r = ns.Nav.route
    if not r or r.pending or me is None or r.fullFirst is None:
        return None
    pts, fz, k0 = r.pts, r.fullFirst.fz, r.followIdx
    acc, last = 0.0, None
    for k in range(2, len(pts) // 2 + 1):
        acc += math.hypot(pts[2 * k - 1] - pts[2 * k - 3], pts[2 * k] - pts[2 * k - 2])
        if acc > 30:
            break
        z = fz[k0 + k - 1] if fz is not None and k0 + k - 1 <= len(fz) else None
        w = _where(walk, al, pts[2 * k - 1], pts[2 * k], z)
        if acc >= 6 and w and w[0] < 4:
            last = w[1]
    return None if last is None else last - me[1]


def _log(ns):
    lg = ns.Nav.commitLog
    return [lg[k] for k in range(1, len(lg) + 1)]


def _start(lua, ns, start, stop, mp, stop_args=None):
    N, G = ns.Nav, ns.GPS
    N.Clear()
    N.ResetGridTrack()
    N.ResetRouteTrack()
    N.ResetTrack()
    lua.execute(f"AGPS_T = (AGPS_T or 1000) + 60; AGPS_MAP = {mp}; AGPS_POS = {{ {start[0]}, {start[1]}, 0 }}")
    lua.execute("for k in pairs(AGPS_NS.Nav.commitLog) do AGPS_NS.Nav.commitLog[k] = nil end")
    assert G.AddStopAt(*(stop_args or (stop[0], stop[1], "stop", 0, None, stop[2])))
    G.ConfirmRoute()
    for _ in range(10):
        lua.execute("AGPS_T = AGPS_T + 0.5")
        G.Update()


def _walk_it(lua, ns, path, walk, al, forward, over_every=3, upto=None):
    """Walk `path` (on `walk`, `forward` along it or back), every `over_every`-th sample put at the x/y of a turn over or
    under the player (within 6 yd across, 8 yd or more in height): the steps where the route heads the other way, and
    how many steps had a route on the walk to look at."""
    N, G = ns.Nav, ns.GPS
    flips, routed = [], 0
    for i, (x, y, z) in enumerate(path[:upto]):
        sx, sy = x, y
        if over_every and i % over_every == 0:
            other = [q for q in path if math.dist(q[:2], (x, y)) < 6 and abs(q[2] - z) >= 8]
            if other:
                sx, sy = min(other, key=lambda q: math.dist(q[:2], (x, y)))[:2]
        lua.execute(f"AGPS_T = AGPS_T + 0.25; AGPS_POS[1], AGPS_POS[2] = {sx}, {sy}")
        G.Update()
        h = _heading(ns, walk, al, _where(walk, al, x, y, z))
        if h is None:
            continue
        routed += 1
        if (h < -2) if forward else (h > 2):
            flips.append((i, round(x), round(y), round(z), round(h), N.FollowedZ(0) and round(N.FollowedZ(0))))
    return flips, routed


def _stacked_index(path, z_below=441, after=100):
    return next(i for i, p in enumerate(path) if p[2] < z_below and i > after)


# --- the Hall of Thanes' switchback ----------------------------------------------------------------------------------

@pytest.mark.parametrize("down", [True, False], ids=["down", "up"])
def test_walking_the_thanes_switchback_the_route_never_turns_back(game, down):
    """Down to the Hall of Thanes' way in and up to the Great Forge's floor, a sample in three over the other turn where
    the turns stack: the route goes on the way walked at every step (before, walking up: back down the lower turn from
    about 300 yd along, 8 steps running), committed to it while the floors stack."""
    lua, ns = game
    _side(lua, ns, "Alliance")
    walk = _road(THANES_WALK)
    al = _along(walk)
    path = _dense(walk if down else walk[::-1])
    _start(lua, ns, path[0], WAY_IN if down else walk[0], 1455)
    try:
        flips, routed = _walk_it(lua, ns, path, walk, al, down)
        log = _log(ns)
    finally:
        ns.Nav.Clear()
    assert routed > len(path) * 0.8, (routed, len(path))
    assert not flips, flips[:8]
    assert "made" in log, log  # (committed on the stacked turns)


def test_the_floor_told_on_the_other_turn_reroutes_once_and_settles(game):
    """Walking down, committed on the upper turn at 440 over the lower one at 401: an NPC's window on the lower turn
    (Nav.AnchorFloor, the player there) is evidence; the route is worked out again from the lower turn and goes on down
    it from there, and stays so walked on down."""
    lua, ns = game
    N, G = ns.Nav, ns.GPS
    _side(lua, ns, "Alliance")
    walk = _road(THANES_WALK)
    al = _along(walk)
    path = _dense(walk)
    _start(lua, ns, path[0], WAY_IN, 1455)
    try:
        upper = _stacked_index(path)
        flips, _ = _walk_it(lua, ns, path, walk, al, True, over_every=0, upto=upper + 1)
        assert not flips, flips
        x, y, z = path[upper]
        cm = N.Commit()
        assert cm is not None and abs(cm.z - z) < 4, (cm and cm.z, path[upper])
        lower = min((i for i in range(upper + 20, len(path)) if abs(path[i][2] - z) >= 25),
                    key=lambda i: math.dist(path[i][:2], (x, y)))
        lx, ly, lz = path[lower]
        assert math.dist((lx, ly), (x, y)) < 6, (path[lower], path[upper])
        # (no evidence yet: a sample over the lower turn starts the recalculations on the upper turn's floor)
        assert abs(N.CommitFloorAt(0, lx, ly) - z) < 4
        lua.execute(f"AGPS_T = AGPS_T + 0.25; AGPS_POS[1], AGPS_POS[2] = {lx}, {ly}")
        assert N.AnchorFloor(0, lx, ly, lz)
        n0 = len(_log(ns))
        G.Update()
        assert "npc" in _log(ns)[n0:], _log(ns)
        cz = N.CommitFloorAt(0, lx, ly)
        assert cz is None or abs(cz - lz) < 4, (cz, lz)
        flips, routed = _walk_it(lua, ns, path[lower:], walk, al, True, over_every=0)
        assert routed > 0
        assert not flips, flips[:8]
        later = _log(ns)[n0:]
        assert later.count("npc") == 1 and "back" not in later, later  # (once, then settled)
    finally:
        N.Clear()


def test_a_cheaper_way_back_is_no_evidence_and_the_same_way_is_taken(game):
    """Committed on the switchback: a recalculation that heads back up (however short) is held off (Nav.HoldWay keeps
    the way), one that goes on down the same way takes the commit over; a new stop ends it."""
    lua, ns = game
    N, G = ns.Nav, ns.GPS
    _side(lua, ns, "Alliance")
    walk = _road(THANES_WALK)
    al = _along(walk)
    path = _dense(walk)
    _start(lua, ns, path[0], WAY_IN, 1455)
    try:
        mid = _stacked_index(path)
        _walk_it(lua, ns, path, walk, al, True, over_every=0, upto=mid + 1)
        old, cm = N.route, N.Commit()
        assert cm is not None and old is not None
        x, y, z = path[mid]
        lua.execute("""
          function AGPS_FAKE(pts3, old, len)
            local p, fz = {}, {}
            for i, q in ipairs(pts3) do p[#p + 1], p[#p + 2], fz[i] = q[1], q[2], q[3] end
            local part = { cont = 0, pts = p, kinds = {}, fz = fz }
            return { version = old.version, fullFirst = part, pts = p, length = len, totalYards = len }
          end
        """)
        fake = lua.eval("AGPS_FAKE")

        def to_lua(pts):
            return lua.table_from([lua.table_from(list(q)) for q in pts])
        cheap_back = fake(to_lua(path[mid - 12:mid + 1][::-1]), old, 1.0)
        same = lua.eval("function(a, b) return a == b end")
        assert same(N.HoldWay(old, cheap_back, x, y), old), "the way back up was taken"
        assert N.Commit() is not None and same(N.Commit().full, old.fullFirst)
        on = fake(to_lua(path[mid:mid + 13]), old, 50.0)
        assert N.HoldWay(old, on, x, y) is None
        assert N.Commit() is not None and same(N.Commit().full, on.fullFirst)
        lua.globals().AGPS_ON = on
        lua.execute("AGPS_NS.Nav.route = AGPS_ON")  # (Apply's: the route taken over shown)
        assert abs(N.CommitFloorAt(0, x, y) - z) < 4
        # (the stops changed: nothing committed for the new trip)
        assert G.AddStopAt(walk[0][0], walk[0][1], "up", 0, None, walk[0][2])
        assert N.CommitFloorAt(0, x, y) is None
    finally:
        N.Clear()


@pytest.mark.parametrize("how", ["away", "back"])
def test_off_the_way_or_back_along_it_ends_the_commit(game, how):
    """Committed on the switchback: 20 yd across from it is away; walked back up it 20 yd or so, back."""
    lua, ns = game
    N, G = ns.Nav, ns.GPS
    _side(lua, ns, "Alliance")
    walk = _road(THANES_WALK)
    al = _along(walk)
    path = _dense(walk)
    _start(lua, ns, path[0], WAY_IN, 1455)
    try:
        mid = _stacked_index(path)
        _walk_it(lua, ns, path, walk, al, True, over_every=0, upto=mid + 1)
        assert N.Commit() is not None
        n0 = len(_log(ns))
        if how == "away":
            x, y, _ = path[mid]
            # (20 yd across, where no turn of the walk is within 15 yd)
            spots = [(x + 20 * math.cos(a * math.pi / 8), y + 20 * math.sin(a * math.pi / 8)) for a in range(16)]
            sx, sy = max(spots, key=lambda q: min(math.dist(q, w[:2]) for w in walk))
            assert min(math.dist((sx, sy), w[:2]) for w in walk) >= 15
            lua.execute(f"AGPS_T = AGPS_T + 0.25; AGPS_POS[1], AGPS_POS[2] = {sx}, {sy}")
            G.Update()
        else:
            for (x, y, _z) in path[mid - 14:mid][::-1]:
                lua.execute(f"AGPS_T = AGPS_T + 0.4; AGPS_POS[1], AGPS_POS[2] = {x}, {y}")
                G.Update()
        assert how in _log(ns)[n0:], (how, _log(ns))
    finally:
        N.Clear()


# --- another place where floors stack: Blackrock Mountain's switchback down to Blackrock Depths ----------------------

def test_walking_down_blackrock_mountain_s_switchback_the_route_never_turns_back(game):
    """test_brd_switchback_142.py's walk from the ring over the Molten Span down the switchback's turns (264 over 250 over
    226) to Blackrock Depths' door, a sample in three over the turn under the player: the route goes on down at every
    step, committed while the turns stack."""
    lua, ns = game
    N, G = ns.Nav, ns.GPS
    _side(lua, ns, "Horde")
    lua.execute("IsIndoors = function() return true end")
    walk = []
    for t in BRD_WALK:
        p = _road(t)
        walk += p if not walk else p[1:]
    al = _along(walk)
    path = _dense(walk)
    try:
        ents = G.InstanceEntrances(0)
        e = next(ents[i] for i in range(1, len(ents) + 1) if ents[i].level == BRD)
        _start(lua, ns, path[0], None, 1428, (e.x, e.y, e.name, e.cont))
        flips, routed = _walk_it(lua, ns, path, walk, al, True)
        log = _log(ns)
    finally:
        lua.execute("IsIndoors = function() return false end")
        N.Clear()
    assert routed > len(path) * 0.5, (routed, len(path))
    assert not flips, flips[:8]
    assert "made" in log, log
