"""Rough first (1.4.15, Kooki3z 2026-12-17: "work on ways to show an initial rough path sooner, calculating route is
taking too long, show some kind of indicator that faster routes are still being considered in the background").

A trip's leg is searched first with the heuristic weighed (WorldGrid's WG.RoughSearch, CityGrid's CG.Walk `rough`): its
way is the route at once, followed and pointed at; the full search runs after it in the same slices and is swapped in
only when clearly shorter (WG.RoughBeaten). The rough way never goes past the other faction's guards or into a zone too
high away from its ends (WG.RoughUnsafe). Meanwhile "Looking for a faster route...", then "Found a faster route".

Click to the first followed route on the slow client's instruction clock, 30 frames a second, the road data built
first (as a while after login), world and city routing on: Razor Hill to Orgrimmar's bank 30 s -> 15 s, Brill to
Orgrimmar (the zeppelin) 43 s -> 20 s. Each run's frames while the rough or full searches run stay in their slices."""

import pytest

from test_frame_budget import _VM_CLOCK, VM_HOOK, VM_PER_MS

pytest.importorskip("lupa.lua51")

FPS = 30
SLICE_CAP_MS = 30  # (a frame while the rough or the full search runs: test_stutter_route_landing_1412's cap)
RAZOR_HILL, ORG_BANK = (271.0, -4650.0), (1627.3, -4376.1, 11.8)
BRILL, VALLEY_OF_STRENGTH = (2260.0, 290.0), (1630.0, -4380.0)
JOB_KEY = """(function()
  local _, j = debug.getupvalue(AGPS_NS.Router.HasWork, 1)
  if not j[1] then return '' end
  local p = j[1]
  if p.low then for i = 2, #j do if not j[i].low then p = j[i] break end end end
  return tostring(p.key)
end)"""


def _game(side, level, cont, start, rough=True):
    from azerothgps.gameharness import start as boot
    lua, ns = boot(pre=f'UnitFactionGroup = function() return "{side}", "{side}" end; AGPS_LEVEL = {level}')
    ns.CharDB().faction = side
    st = ns.settings.gps
    st.worldGrid, st.cityGrid, st.roughFirst = True, True, rough
    ns.WorldGrid.Set(True)
    ns.CityGrid.Set(True)
    ns.Nav.FUN = False
    lua.execute(f"AGPS_POS[1], AGPS_POS[2], AGPS_POS[3] = {start[0]}, {start[1]}, {cont}")
    return lua, ns


def _trip(side, level, cont, start, stop, rough=True, cap_s=90):
    """The click to the first followed route: { first (frames), notes (the note's text by frame), slice_ms (the frames
    the rough or full searches ran in), route }."""
    lua, ns = _game(side, level, cont, start, rough)
    N, R = ns.Nav, ns.Router
    undo = lua.eval(_VM_CLOCK)(VM_PER_MS, VM_HOOK)
    R.WARM, R.SYNC_WALKS = True, False
    lua.execute("""
      AGPS_FRAME = function(dt)
        local a = AGPS_VM
        AGPS_T = AGPS_T + dt
        AGPS_RUN_ONUPDATES(dt)
        return (AGPS_VM - a) / %d
      end""" % VM_PER_MS)
    frame, job = lua.eval("AGPS_FRAME"), lua.eval(JOB_KEY)
    try:
        # (the road data built first, as a while after login)
        R.WarmUp(cont, start[0], start[1])
        for k in lua.eval("(function() local t = {} for k in pairs(AGPS_NS.Roads) do t[#t+1] = k end return t end)()").values():
            R.WarmUp(k)
        for _ in range(FPS * 1200):
            if not (R.Warming() or R.HasWork()):
                break
            frame(1 / FPS)
        sc = stop[2] if len(stop) > 2 and stop[2] in (0, 1) else cont
        z = f", z = {stop[-1]}" if len(stop) == 3 and stop[2] not in (0, 1) else ""
        lua.execute(f"AGPS_STOP = {{ {{ x = {stop[0]}, y = {stop[1]}, cont = {sc}, name = 'stop'{z} }} }}")
        N.SetStops(lua.eval("AGPS_STOP"), False, "red")
        first, notes, slice_ms, faded = None, {}, [], []
        for i in range(FPS * cap_s):
            key = str(job())
            ms = frame(1 / FPS)
            if key.startswith(("worldgrid", "citygrid")):
                slice_ms.append(ms)
            r = N.route
            if first is None and r is not None and not N.StandIn():
                first = i
            if first is not None:
                notes[i] = N.ImprovingText() and str(N.ImprovingText())
                if ns.GPS.RouteFaded():
                    faded.append(i)
                if i - first > FPS * 30 and not N.Improving():
                    break
        return dict(first=first, notes=notes, slice_ms=slice_ms, route=N.route, lua=lua, ns=ns, faded=faded)
    finally:
        undo()


@pytest.fixture(scope="module")
def bank():
    return _trip("Horde", 24, 1, RAZOR_HILL, ORG_BANK)


@pytest.fixture(scope="module")
def zeppelin():
    return _trip("Horde", 30, 0, BRILL, VALLEY_OF_STRENGTH + (1,), cap_s=300)


def test_a_route_into_a_capital_building_is_followed_within_20_s(bank):
    assert bank["first"] is not None and bank["first"] <= FPS * 20, bank["first"]  # (main: 30 s)


def test_a_trip_across_the_sea_into_a_capital_is_followed_within_26_s(zeppelin):
    assert zeppelin["first"] is not None and zeppelin["first"] <= FPS * 26, zeppelin["first"]  # (main: 43 s)


def test_the_rough_route_is_drawn_at_full_strength_while_the_faster_one_is_looked_for(bank):
    # (1.4.17, Kooki3z: "no longer showing the route line and going to a faded line while it recalculates": the rough
    # route followed at once is never drawn faded, the full search running or not; "Looking for a faster route..." or
    # "Checking for a shorter way..." in the directions is the only mark)
    assert bank["first"] is not None
    assert bank["faded"] == [], bank["faded"][:10]


def test_with_the_option_off_the_route_waits_for_the_full_search_as_before(bank):
    off = _trip("Horde", 24, 1, RAZOR_HILL, ORG_BANK, rough=False, cap_s=60)
    assert off["first"] is not None and off["first"] > bank["first"] + FPS * 5, (off["first"], bank["first"])
    assert not [v for v in off["notes"].values() if v == "Looking for a faster route..."]


@pytest.mark.parametrize("which", ["bank", "zeppelin"])
def test_the_rough_and_full_searches_stay_in_their_slices(which, request):
    run = request.getfixturevalue(which)
    assert run["slice_ms"], "no search ran"
    assert max(run["slice_ms"]) < SLICE_CAP_MS, max(run["slice_ms"])


@pytest.mark.parametrize("which", ["bank", "zeppelin"])
def test_the_note_says_a_faster_route_is_looked_for_then_goes(which, request):
    run = request.getfixturevalue(which)
    seq = [v for _, v in sorted(run["notes"].items())]
    assert "Looking for a faster route..." in seq
    # (gone at the end: the full searches done; "Found a faster route" only for a few seconds after a swap)
    assert seq[-1] in (None, "Found a faster route")


# --- the swap: only when the full search's way is clearly shorter
def _bare():
    from azerothgps.gameharness import start
    return start()


@pytest.fixture(scope="module")
def bare():
    lua, ns = _bare()
    ns.Nav.FUN = False
    return lua, ns


@pytest.mark.parametrize("full_yd, swapped", [(990, False), (975, False), (960, True), (700, True)])
def test_the_full_search_replaces_the_rough_way_only_when_clearly_shorter(bare, full_yd, swapped):
    lua, ns = bare
    WG = ns.WorldGrid
    lua.execute("AGPS_INV = 0; AGPS_NS.Nav.Invalidate_was = AGPS_NS.Nav.Invalidate; "
                "AGPS_NS.Nav.Invalidate = function() AGPS_INV = AGPS_INV + 1 end; AGPS_NS.WorldGrid.On_was = AGPS_NS.WorldGrid.On; "
                "AGPS_NS.WorldGrid.On = function() return true end")
    try:
        WG.fasterAt = None
        rough = lua.eval("{ pts = { 0, 0, 1000, 0 }, length = 1000, rough = true }")
        full = lua.eval(f"{{ pts = {{ 0, 0, {full_yd}, 0 }}, length = {full_yd} }}")
        WG.routes["k"] = lua.eval("function(r) return { route = r } end")(rough)
        WG.RoughDone(None, "k", lua.eval("function(f) return { route = f } end")(full), 0, 0, 1000, 0)
        kept = WG.routes["k"].route
        assert bool(lua.eval("function(a, b) return a == b end")(kept, full)) is swapped
        assert not kept.rough  # (settled either way)
        assert lua.eval("AGPS_INV") == 1  # (the trip worked out again either way, as when any search is done)
        assert (WG.fasterAt is not None) is swapped
    finally:
        lua.execute("AGPS_NS.Nav.Invalidate = AGPS_NS.Nav.Invalidate_was; AGPS_NS.WorldGrid.On = AGPS_NS.WorldGrid.On_was")
        WG.routes["k"] = None


def test_a_city_walk_hopping_down_a_level_gives_way_to_the_walkway(bare):
    # (Kooki3z 2026-11-23: in a city a drop only where there's no walkable way at all; the rough walk may hop)
    lua, ns = bare
    CG = ns.CityGrid
    hop = lua.eval("{ length = 300 }")
    walkway = lua.eval("{ length = 340, noDrops = true }")
    assert CG.RoughBeaten(hop, walkway)
    assert not CG.RoughBeaten(lua.eval("{ length = 300, noDrops = true }"), lua.eval("{ length = 295, noDrops = true }"))


# --- the rough way never past the other faction's guards
CROSSROADS = (-441.8, -2596.1)


def test_a_rough_way_past_the_guards_is_never_shown(bare):
    lua, ns = bare
    WG, R = ns.WorldGrid, ns.Router
    lua.execute('UnitFactionGroup = function() return "Alliance", "Alliance" end; AGPS_LEVEL = 30')
    ns.CharDB().faction = "Alliance"
    c = WG.Cont(1)
    x = WG.Costs(c, CROSSROADS[0] - 600, CROSSROADS[1], CROSSROADS[0] + 600, CROSSROADS[1], None)
    assert x.side and R.HostileAt(1, CROSSROADS[0], CROSSROADS[1], x.side, x.exempt), "the Crossroads not guarded?"
    a, b = (CROSSROADS[0] - 600, CROSSROADS[1]), (CROSSROADS[0] + 600, CROSSROADS[1])
    through = lua.eval(f"{{ pts = {{ {a[0]}, {a[1]}, {b[0]}, {b[1]} }} }}")
    assert WG.RoughUnsafe(x, through, a[0], a[1], b[0], b[1]) == "guards"
    # (a stop just inside the guards' reach: reached past them by any way, the full search's too)
    edge = next(a[0] + d for d in range(0, 600, 2) if R.HostileAt(1, a[0] + d, a[1], x.side, x.exempt))
    stop = (edge + WG.ROUGH_GUARD_END_YD - 40, a[1])
    near = lua.eval(f"{{ pts = {{ {a[0]}, {a[1]}, {stop[0]}, {stop[1]} }} }}")
    assert WG.RoughUnsafe(x, near, a[0], a[1], stop[0], stop[1]) is None
    # (and a jump off a ledge, the world grid's rough way only)
    hop = lua.eval("{ pts = { 0, 0, 10, 0 }, kinds = { AGPS_NS.Router.KIND_DROP }, fz = { 50, 20 } }")
    assert WG.RoughUnsafe(x, hop, -5000, 0, 5000, 0, True) == "drop"
    assert WG.RoughUnsafe(x, hop, -5000, 0, 5000, 0) is None


@pytest.mark.parametrize("a, b", [((-1000.0, -2596.0), (100.0, -2596.0)), ((-441.8, -2000.0), (-441.8, -3200.0))],
                         ids=["west-east", "north-south"])
def test_the_rough_search_across_the_crossroads_goes_round_or_gives_up(bare, a, b):
    lua, ns = bare
    WG, R = ns.WorldGrid, ns.Router
    lua.execute('UnitFactionGroup = function() return "Alliance", "Alliance" end; AGPS_LEVEL = 30')
    ns.CharDB().faction = "Alliance"
    ns.settings.gps.worldGrid = True
    WG.Set(True)
    c = WG.Cont(1)
    r = WG.RoughSearch(c, a[0], a[1], None, b[0], b[1], None, None)
    if r is None:
        return  # (no rough way: the full search as before)
    x = WG.Costs(c, a[0], a[1], b[0], b[1], None)
    pts = r.pts
    import math
    for i in range(1, len(pts) - 2, 2):
        ax, ay, bx, by = pts[i], pts[i + 1], pts[i + 2], pts[i + 3]
        n = max(1, int(math.hypot(bx - ax, by - ay) / 10))
        for k in range(n + 1):
            px, py = ax + (bx - ax) * k / n, ay + (by - ay) * k / n
            if min(math.hypot(px - a[0], py - a[1]), math.hypot(px - b[0], py - b[1])) > WG.ROUGH_GUARD_END_YD + 20:
                assert not R.HostileAt(1, px, py, x.side, x.exempt), (px, py)


def test_the_option_turns_it_off(bare):
    lua, ns = bare
    WG = ns.WorldGrid
    ns.Nav.stops = lua.eval("{ { x = 1000, y = 0, cont = 0 } }")
    assert ns.DEFAULTS.gps.roughFirst is True
    ns.settings.gps.roughFirst = False
    try:
        assert not WG.RoughFirst(0, 0, 1000, 0, None, None)
    finally:
        ns.settings.gps.roughFirst = True
    assert WG.RoughFirst(0, 0, 1000, 0, None, None)  # (to the stop)
    assert not WG.RoughFirst(0, 0, 1000, 0, None, True)  # (a ride check's side walk: never)
    assert not WG.RoughFirst(0, 0, 5000, 0, None, None)  # (a long leg: weighed and refined already)
    assert not WG.RoughFirst(0, 0, 900, 0, None, None)  # (a plan's walk to a dock or a flight master: as before)


# --- the note's states
def test_the_note_s_states(bare):
    lua, ns = bare
    N, WG, R = ns.Nav, ns.WorldGrid, ns.Router
    lua.execute("AGPS_POS[1], AGPS_POS[2], AGPS_POS[3] = 2260.0, 290.0, 0")
    N.SetStops(lua.eval("{ { x = 2400, y = 330, cont = 0, name = 'stop' } }"), False, "red")
    N.Route(2260.0, 290.0, 0)
    assert N.route is not None
    lua.execute("AGPS_T = AGPS_T + 60")  # (past the fresh route's own "Checking for a shorter way...")
    assert not N.Checking()
    assert N.ImprovingText() is None
    R.SYNC_WALKS = False
    try:
        R.Background("worldgrid-full:test", lua.eval("function() end"), None, None, True)
        WG.improving["worldgrid-full:test"] = N.Version()
        assert N.ImprovingText() == "Looking for a faster route..."
        assert "Looking for a faster route..." in str(N.Status(2260.0, 290.0, 0))
        WG.improving["worldgrid-full:test"] = N.Version() - 1  # (another trip's search: not this one's)
        assert N.ImprovingText() is None
        WG.improving["worldgrid-full:test"] = N.Version()
        while R.HasWork():
            R.Pump(1e12, lua.eval("function() return 0 end"))
        assert N.ImprovingText() is None  # (its job gone: forgotten)
        assert "worldgrid-full:test" not in dict(WG.improving.items())
        WG.NoteFaster()
        assert N.ImprovingText() == "Found a faster route"
        lua.execute(f"AGPS_T = AGPS_T + {WG.FASTER_NOTE_SECONDS + 0.1}")
        assert N.ImprovingText() is None
    finally:
        R.SYNC_WALKS = True
        N.Clear()
