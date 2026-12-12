"""Why each reroute happened (1.4.11, Kooki3z: "record WHY each reroute happens", to find what turns the route round on
the same floor), with the whole addon (gameharness).

Nav's N.NoteReroute keeps a line each time the route shown is replaced by another way (Apply, N.NoteRouteChange), a stop
is reached, or a flight takes over: its kind (off, floor, faster, search, settings, stop, mode, zone, other), the spot,
zone, a timestamp and how the player goes. The same way worked out again is only counted. The last REROUTES_KEPT in the
saved variables (ns.db.reroutes, beside the rest), in Export Debug Log, and the volunteers' flips say the kind ("r" and
it). Nothing per frame: the worst frame walking a route is the same."""

import math

import pytest

from test_frame_budget import _VM_CLOCK, VM_HOOK, VM_PER_MS
from test_map_redraw import game  # noqa: F401  (the fixture)

# (Arathi Highlands: the Drywhisker gorge's floor, a spot a few hundred yards on)
START = (-1009.3, -3714.3)
DEST = (-955.6, -3934.5)


@pytest.fixture
def nav(game):  # noqa: F811
    lua, ns = game
    N = ns.Nav
    N.Clear()
    lua.execute("AGPS_NS.db.reroutes = nil; AGPS_NS.Nav.lastReroute = nil; AGPS_NS.Nav.quietRecalcs = nil")
    yield lua, ns
    N.Clear()
    lua.execute("AGPS_POS = nil; AGPS_NS.db.reroutes = nil")


def _entries(ns):
    lst = ns.Nav.RerouteList()
    return [lst[i] for i in range(1, len(lst) + 1)]


def _routed(lua, ns, start=START, dest=DEST):
    N = ns.Nav
    lua.execute(f"AGPS_POS = {{ {start[0]}, {start[1]}, 0 }}")
    N.SetStops(lua.eval(f"{{ {{ x = {dest[0]}, y = {dest[1]}, cont = 0 }} }}"), False, "red")
    for _ in range(60):
        lua.execute("AGPS_T = AGPS_T + 0.5")
        ns.GPS.Update()
        if N.route and not N.route.pending and not N.route.standIn:
            return N.route
    raise AssertionError("no route")


def test_a_line_has_the_kind_the_spot_the_zone_and_a_time_and_the_list_is_capped(nav):
    lua, ns = nav
    N = ns.Nav
    lua.execute(f"AGPS_POS = {{ {START[0]}, {START[1]}, 0 }}")
    e = N.NoteReroute("off", lua.eval("{ yd = 41.234, detail = 'off the route: a way back on' }"))
    assert e.kind == "off" and e.yd == 41.2 and e.cont == 0
    assert abs(e.x - START[0]) < 0.1 and abs(e.y - START[1]) < 0.1
    assert e.t and e.t > 0 and e.mode in ("foot", "mount", "swim", "taxi")
    assert e.zone is None or isinstance(e.zone, str)
    # (kept in the saved variables, beside the rest: nothing else in them touched)
    assert lua.eval("rawequal")(ns.db.reroutes, N.RerouteList())
    keys = sorted(str(k) for k in ns.settings.gps.keys())
    for k in range(N.REROUTES_KEPT + 30):
        N.NoteReroute("other", lua.eval(f"{{ n = {k} }}"))
    es = _entries(ns)
    assert len(es) == N.REROUTES_KEPT
    assert es[-1].n == N.REROUTES_KEPT + 29 and es[0].n == 30  # (the oldest dropped)
    assert sorted(str(k) for k in ns.settings.gps.keys()) == keys


def _two(lua, old_pts, new_pts, cont=0, oy=None, ny=None, oz=None, nz=None):
    """Two routes as Apply has them: their walks' points, costs (yards) and heights."""
    def part(pts, z):
        flat = ", ".join(f"{v}" for p in pts for v in p)
        fz = f", fz = {{ {', '.join(str(z) for _ in pts)} }}" if z is not None else ""
        return f"{{ cont = {cont}, pts = {{ {flat} }}, kinds = {{ {', '.join('0' for _ in pts[1:])} }}{fz} }}"
    return lua.eval(f"""{{
      {{ cont = {cont}, fullFirst = {part(old_pts, oz)}, totalYards = {oy or 300}, followIdx = 1 }},
      {{ cont = {cont}, fullFirst = {part(new_pts, nz)}, totalYards = {ny or 300}, followIdx = 1 }} }}""")


def test_the_same_way_again_is_counted_not_a_line(nav):
    lua, ns = nav
    N = ns.Nav
    line = [(START[0] + 10 * k, START[1]) for k in range(12)]
    near = [(x, y + 2) for x, y in line]  # (2 yd beside: the same way)
    r = _two(lua, line, near)
    lua.execute(f"AGPS_POS = {{ {START[0]}, {START[1]}, 0 }}")
    walk = 7.0
    for _ in range(3):
        assert N.NoteRouteChange(r[1], r[2], START[0], START[1], 0, walk) is None
    assert N.quietRecalcs == 3 and len(_entries(ns)) == 0
    # (another way: a line, and how many the same before it)
    other = [(START[0] + 10 * k, START[1] + (40 if 2 < k < 9 else 0)) for k in range(12)]
    r2 = _two(lua, line, other, oy=300, ny=200)
    e = N.NoteRouteChange(r2[1], r2[2], START[0], START[1], 0, walk)
    assert e.kind == "faster" and e.same == 3
    assert e.eta0 == pytest.approx(300 / walk, abs=0.1) and e.eta1 == pytest.approx(200 / walk, abs=0.1)
    assert N.quietRecalcs is None


def test_the_kinds_told_apart(nav):
    lua, ns = nav
    N = ns.Nav
    walk = 7.0
    line = [(START[0] + 10 * k, START[1]) for k in range(12)]
    other = [(START[0] + 10 * k, START[1] + (40 if 2 < k < 9 else 0)) for k in range(12)]
    lua.execute(f"AGPS_POS = {{ {START[0]}, {START[1]}, 0 }}")
    # (worked out again, the same cost, nothing else: other)
    r = _two(lua, line, other)
    assert N.NoteRouteChange(r[1], r[2], START[0], START[1], 0, walk).kind == "other"
    # (a jump since the route was worked out: a teleport)
    N.routeX, N.routeY = START[0] - 900, START[1]
    e = N.NoteRouteChange(r[1], r[2], START[0], START[1], 0, walk)
    assert e.kind == "zone" and e.yd > 800
    N.routeX, N.routeY = START[0], START[1]
    # (the new way at the player a floor from the old, the player's floor known)
    N.SetTrackForTests(0, START[0], START[1], 100)
    r = _two(lua, line, other, oz=100, nz=110)
    e = N.NoteRouteChange(r[1], r[2], START[0], START[1], 0, walk)
    assert e.kind == "floor" and e.dz == 0
    N.ResetTrack()
    # (a terrain search done, an option changed: by the reason noted just before)
    lua.execute("AGPS_T = AGPS_T + 1")
    N.lastApplyAt = lua.eval("AGPS_T") - 0.5
    N.NoteRebuild("a terrain search finished")
    r = _two(lua, line, other)
    assert N.NoteRouteChange(r[1], r[2], START[0], START[1], 0, walk).kind == "search"
    lua.execute("AGPS_T = AGPS_T + 2")
    N.NoteRebuild("worked out afresh (settings, rides or roads changed) at Options.lua:12")
    e = N.NoteRouteChange(r[1], r[2], START[0], START[1], 0, walk)
    assert e.kind == "settings" and "Options.lua:12" in e.detail


def test_off_the_route_in_the_game_says_off_and_how_far(nav):
    lua, ns = nav
    N = ns.Nav
    r = _routed(lua, ns)
    full = r.fullFirst
    n = len(full.pts) // 2
    k = min(n, 6)
    x, y = full.pts[2 * k - 1], full.pts[2 * k]
    # (the route settled first, where the player stands: world routing's searches landed)
    lua.execute(f"AGPS_POS = {{ {x}, {y}, 0 }}")
    for _ in range(20):
        lua.execute("AGPS_T = AGPS_T + 0.5")
        ns.GPS.Update()
    lua.execute("AGPS_NS.db.reroutes = nil")
    # (walked 45 yd off to the side of its walk, a few yards a step)
    before = len(_entries(ns))
    for step in range(1, 40):
        off = min(45, 3 * step)
        lua.execute(f"AGPS_POS = {{ {x - off}, {y + off / 4}, 0 }}; AGPS_T = AGPS_T + 0.5")
        ns.GPS.Update()
        if any(e.kind == "off" for e in _entries(ns)[before:]):
            break
    es = _entries(ns)
    assert len(es) > before, "no reroute noted"
    e = next((e for e in es[before:] if e.kind == "off"), es[-1])
    if ns.settings.gps.worldGrid:
        # (world routing works the way out again from the player as they drift, each time still within the last one's
        # tolerance: "other", how far off it said)
        assert e.kind in ("off", "other") and e.yd is not None and e.tol, dict(e)
        assert any(x.yd and x.yd > 1 for x in es[before:]), [dict(x) for x in es]
    else:
        assert e.kind == "off" and e.yd and e.yd > 5 and e.yd > e.tol, dict(e)


def test_a_stop_reached_is_a_line(nav):
    lua, ns = nav
    N = ns.Nav
    _routed(lua, ns, START, (START[0] + 30, START[1] + 30))
    lua.execute(f"AGPS_POS = {{ {START[0] + 30}, {START[1] + 30}, 0 }}")
    for _ in range(6):
        lua.execute("AGPS_T = AGPS_T + 0.5")
        ns.GPS.Update()
    kinds = [e.kind for e in _entries(ns)]
    assert "stop" in kinds, kinds


def test_the_volunteers_flip_says_the_kind(nav):
    lua, ns = nav
    V, N = ns.Volunteers, ns.Nav
    b = lua.eval("{ t = 100, route = {} }")
    r = lua.eval("{}")
    assert V.FlipWhy(lua.eval("{ t = 100, route = AGPS_X }") if False else b, b.route) == "t"
    N.lastReroute = None
    assert V.FlipWhy(b, r) == "r"
    N.lastReroute = lua.eval("{ at = 101, kind = 'floor' }")
    assert V.FlipWhy(b, r) == "rfloor"
    N.lastReroute = lua.eval("{ at = 50, kind = 'floor' }")  # (before the look while following: not this flip's)
    assert V.FlipWhy(b, r) == "r"
    # (packed as the field always was, letters only: an older Collector reads it)
    rec = lua.eval("""{ t = "f", cont = 0, x = 1, y = 2, why = "rsettings", first = 1, last = 1, n = 1 }""")
    packed = V.PackTyped("f", rec)
    got = V.UnpackTyped(lua.eval("function(s) return { strsplit(',', s) } end")(packed))
    assert got and got.why == "rsettings"


def test_export_debug_log_lists_them(nav):
    lua, ns = nav
    N = ns.Nav
    lua.execute(f"AGPS_POS = {{ {START[0]}, {START[1]}, 0 }}")
    N.NoteReroute("off", lua.eval("{ yd = 30 }"))
    N.NoteReroute("off", lua.eval("{ yd = 31 }"))
    N.NoteReroute("faster", lua.eval("{ eta0 = 90, eta1 = 70 }"))
    text = str(ns.Debug.Text())
    assert "reroutes (3 kept): off=2 faster=1" in text
    assert "yd=31" in text and "eta1=70" in text


def test_the_python_review_reads_the_new_kinds():
    from azerothgps.volunteer_dashboard import _flip_reasons
    rs = [{"why": "r"}, {"why": "rfloor"}, {"why": "rfloor"}, {"why": "t"}, {"why": "roff"}]
    assert _flip_reasons(rs) == {"floor": 2, "unknown": 1, "same route": 1, "off": 1}


def test_nothing_per_frame_and_a_note_is_cheap(nav):
    """On the slow client's instruction clock (test_frame_budget's): walking a route, the same frames with the notes and
    with them a no-op (each step's own work, a recalculation, in a frame before both); and a note itself, two real
    routes compared, well under a millisecond."""
    lua, ns = nav
    N, G = ns.Nav, ns.GPS
    r = _routed(lua, ns)
    full = r.fullFirst
    pts = [(full.pts[2 * i - 1], full.pts[2 * i]) for i in range(1, len(full.pts) // 2 + 1)]
    clock = lua.eval(_VM_CLOCK)
    real = N.NoteRouteChange
    noop = lua.eval("function() return nil end")
    top = {True: 0.0, False: 0.0}
    total = sum(math.dist(a, b) for a, b in zip(pts, pts[1:]))
    try:
        for k in range(30):
            s = total * k / 30
            x, y = pts[-1]
            for a, b in zip(pts, pts[1:]):
                d = math.dist(a, b)
                if s <= d and d > 0:
                    x, y = a[0] + (b[0] - a[0]) * s / d, a[1] + (b[1] - a[1]) * s / d
                    break
                s -= d
            lua.execute(f"AGPS_POS = {{ {x}, {y}, 0 }}; AGPS_T = AGPS_T + 0.6")
            G.Update()
            for on in (False, True):
                N.NoteRouteChange = real if on else noop
                lua.execute("AGPS_T = AGPS_T + 0.02")
                undo = clock(VM_PER_MS, VM_HOOK)
                try:
                    a0 = lua.eval("AGPS_VM")
                    G.Update()
                    top[on] = max(top[on], (lua.eval("AGPS_VM") - a0) / VM_PER_MS)
                finally:
                    undo()
    finally:
        N.NoteRouteChange = real
    # a note: the walk from the start against the route from a spot 40 yd off it (another way)
    old = r
    lua.execute(f"AGPS_POS = {{ {START[0] - 40}, {START[1]}, 0 }}")
    N.Clear()
    new = _routed(lua, ns, (START[0] - 40, START[1]))
    undo = clock(VM_PER_MS, VM_HOOK)
    try:
        a0 = lua.eval("AGPS_VM")
        N.NoteRouteChange(old, new, START[0] - 40, START[1], 0, 7.0)
        note = (lua.eval("AGPS_VM") - a0) / VM_PER_MS
    finally:
        undo()
    print(f"\nworst frame: notes off {top[False]:.2f} ms, on {top[True]:.2f} ms; a note {note:.2f} ms")
    assert top[True] <= top[False] * 1.10 + 0.5, top
    assert note < 1.0, note


def test_no_nav_function_defined_twice():
    """The notes' functions are new names: none takes over one Nav already has (a second N.SameWay replaced the floor
    commit's own and its hold on the way was lost, the merge train's CI on main c21bf035)."""
    import re
    from collections import Counter
    from azerothgps.paths import ADDON_DIR
    text = (ADDON_DIR / "Nav.lua").read_text(encoding="utf-8")
    names = Counter(re.findall(r"^function (N\.[A-Za-z_][A-Za-z0-9_]*)\(", text, re.M))
    twice = {n for n, k in names.items() if k > 1} - {"N.Route"}  # (N.Route: its frame timing's wrapper, on purpose)
    assert not twice, twice
