"""Farming loop in Drywhisker Gorge, Arathi Highlands (1.4.11, #1305's follow-up). Kooki3z 2026-12-11:

- "farming loop": legs into and out of the kobold cave stayed straight. The land's part of a cave leg started at the
  floor's edge by a way in, on the cave's own cells, which the land's search leaves to the cave's roads: no way, so the
  leg stayed straight. It starts at the way in now (the search turned round when only that way finds one).
- Some legs never got routed at all: the Router's Pump took a finished job off the queue by the place it had when it
  started; a job queued ahead of it meanwhile moved it on, and the job at its old place went off unfinished and untold.
  FarmLegs waited on that leg for good (only one leg in flight after, none after two such).
- "for nodes in caves, make them 50% opacity": a loop's node down in a cave, its icon and its stop's marker at half.
- "connections over non climbable terrain shouldn't be allowed": a leg the grid finds no way for is never drawn as a
  straight line, is dear in the order, and a node cut off both ways goes from the loop; a leg not routed yet is dashed.
- The directions list said "(not routed yet)" past the route's own stops even for legs routed in the background.
"""
import math
import sys
from pathlib import Path

import pytest

pytest.importorskip("lupa.lua51")

sys.path.insert(0, str(Path(__file__).parent))
from test_farm_routed_loop import _cliff, _frame, _nodes, _uncliff  # noqa: E402
from test_farming_whole_zone import _start_zone  # noqa: E402

CONT = 0
# (Kooki3z's own Iron Deposits by the gorge, his SV 2026-12-11: one in the cave by its ways in, two on the gorge's floor)
CAVE_IRON = (-992.5, -3829.5)
GORGE_A = (-1009.3, -3714.3)
GORGE_B = (-1165.3, -3735.9)
CAVE_DEEP = (-955.6, -3934.5)  # (well inside its tunnels)
HAMMERFALL = (-915.7, -3627.9)


@pytest.fixture(scope="module")
def game():
    from azerothgps.gameharness import start
    lua, ns = start(farming=True)
    ns.settings.gps.worldGrid = True  # (the players' default: the loop's legs are routed on the terrain grid)
    return lua, ns


def _node(lua, p, name="Iron Deposit"):
    return lua.eval(f"{{ x = {p[0]}, y = {p[1]}, cont = {CONT}, name = '{name}' }}")


def _search(lua, a, b):
    lua.globals().AGPS_A, lua.globals().AGPS_B = _node(lua, a), _node(lua, b)
    return lua.eval("{ AGPS_NS.FarmLegs.Search(0, AGPS_A, AGPS_B, true) }")


@pytest.mark.parametrize("land", [GORGE_A, GORGE_B, HAMMERFALL])
def test_a_leg_between_the_cave_and_the_gorge_is_routed_both_ways(game, land):
    """Failed before (no way: straight through the hillside on the map)."""
    lua, ns = game
    assert ns.FarmLegs.CaveOf(CONT, *CAVE_IRON) is not None and ns.FarmLegs.CaveOf(CONT, *land) is None
    for a, b in ((CAVE_IRON, land), (land, CAVE_IRON)):
        got = _search(lua, a, b)
        c, pts = got[1], got[2]
        assert c and pts and len(pts) >= 6, (a, b)
        assert c >= math.dist(a, b) - 1
        assert (pts[1], pts[2]) == pytest.approx(a) and (pts[len(pts) - 1], pts[len(pts)]) == pytest.approx(b)


def test_a_cave_walk_is_searched_once_for_every_pair(game):
    """The order weighs every pair near a cave's node; each went from that node to the same ways in again (~1M Lua
    instructions a search). Its walks to the ways in are kept (FL.walkMemo)."""
    lua, ns = game
    FL = ns.FarmLegs
    FL.Reset()
    _search(lua, CAVE_DEEP, GORGE_A)
    n = len(list(FL.walkMemo.keys()))
    assert n >= 2
    _search(lua, CAVE_DEEP, GORGE_B)
    keys = [str(k) for k in FL.walkMemo.keys()]
    cave_walks = [k for k in keys if k.startswith("cave:")]
    assert len(cave_walks) <= 2 + 2  # (the deep node to each way in once; not again for the second pair)


def test_a_job_queued_ahead_of_a_running_one_is_not_lost():
    """Router.Pump: job 1, while it runs, queues job 2 at the front (`first`: "now"); job 3 waits behind. All three
    finish. Before, job 2 went off the queue unrun and untold (no `done`, no `dropped`)."""
    from azerothgps.gameharness import start
    lua, ns = start(farming=True)
    R = ns.Router
    R.SYNC_WALKS = False
    lua.execute("""
    local R = AGPS_NS.Router
    AGPS_DONE = {}
    local function Done(k) return function() AGPS_DONE[#AGPS_DONE + 1] = k end end
    local function Gone(k) return function() AGPS_DONE[#AGPS_DONE + 1] = "dropped " .. k end end
    R.Background("t1", function()
      R.Background("t2", function() return 2 end, Done("t2"), "now", true, Gone("t2"))
      return 1
    end, Done("t1"), false, true, Gone("t1"))
    R.Background("t3", function() return 3 end, Done("t3"), false, true, Gone("t3"))
    """)
    for _ in range(20):
        if not R.HasWork():
            break
        R.Pump(lua.eval("debugprofilestop()") + 1000, lua.eval("debugprofilestop"))
    done = sorted(lua.eval("AGPS_DONE").values())
    assert done == ["t1", "t2", "t3"], done
    assert not R.HasWork()


def test_a_drywhisker_loop_settles_with_every_leg_routed_in_game_mode(game):
    """Routing as in the game (the Router's background jobs, its slices): every leg of a loop of the gorge's and the
    cave's nodes is routed, none left straight, none lost."""
    lua, ns = game
    N, FL, R = ns.Nav, ns.FarmLegs, ns.Router
    lua.execute(f"AGPS_POS = {{ {HAMMERFALL[0]}, {HAMMERFALL[1]}, 0 }}")
    # (no warm-up: the continents' (warm:0, warm:10001) run first in the queue and on this clock take minutes)
    R.SYNC_WALKS, R.WARM = False, False
    pts = [HAMMERFALL, GORGE_A, GORGE_B, CAVE_IRON, CAVE_DEEP, (-1182.1, -3656.7), (-930.1, -3840.3)]
    # (the slices cut by a clock on the Lua instruction count, 60k a millisecond, not the wall's: the same on a busy PC;
    # on the wall clock a run beside 20 others left 6 of 7 legs unrouted at the frames' cap)
    lua.execute("""
    AGPS_VMS = 0 AGPS_REAL_DPS = AGPS_REAL_DPS or debugprofilestop
    AGPS_VCH = function() AGPS_VMS = AGPS_VMS + 100 / 60000 end
    debugprofilestop = function() return AGPS_VMS end
    AGPS_REAL_CC = AGPS_REAL_CC or coroutine.create
    coroutine.create = function(f)
      return AGPS_REAL_CC(function(...) debug.sethook(AGPS_VCH, '', 100) return f(...) end)
    end
    """)
    try:
        N.SetLoop(_nodes(lua, CONT, pts), *HAMMERFALL)
        for _ in range(6000):
            _frame(lua, ns)
            got, n = FL.Count()
            if n and got >= n and not FL.Busy():
                break
        got, n = FL.Count()
        assert n == len(pts) and got == n, (got, n)
        stops, count = N.stops, len(N.stops)
        for k in range(2, count + 2):
            a, b = stops[k - 1], stops[k if k <= count else 1]
            assert not FL.IsFailed(a, b), ((a.x, a.y), (b.x, b.y))
    finally:
        lua.execute("debug.sethook() debugprofilestop = AGPS_REAL_DPS coroutine.create = AGPS_REAL_CC")
        N.Clear()
        R.SYNC_WALKS, R.WARM = True, False


def test_a_loops_cave_nodes_are_drawn_at_half_opacity(game):
    """Kooki3z: "for nodes in caves, make them 50% opacity". The map's herb and ore icons (GPS window, world map,
    minimap: Layers.Marks' 17th) and the stops' markers; the others as they are, their hover and clicks kept."""
    lua, ns = game
    N, G = ns.Nav, ns.GPS
    st = ns.settings.gps
    st.layerOre = True
    lua.execute(f"AGPS_POS = {{ {CAVE_IRON[0]}, {CAVE_IRON[1]}, 0 }}")
    add = lua.eval("function(cont, x, y, name, kind) return AGPS_NS.Layers.AddNode(cont, x, y, name, kind) end")
    pts = [CAVE_IRON, CAVE_DEEP, GORGE_A, GORGE_B]
    for p in pts:
        add(CONT, p[0], p[1], "Iron Deposit", "ore")
    try:
        N.SetLoop(_nodes(lua, CONT, pts), *CAVE_IRON)
        assert N.loop
        def at(table, p):  # (the entry nearest p: a stop may be snapped off its node)
            k = min(table, key=lambda q: math.dist(q, p))
            assert math.dist(k, p) < 25, (k, p)
            return table[k]
        caves = {(d.x, d.y): bool(N.StopInCave(d)) for d in N.stops.values()}
        assert len(caves) == 4, caves
        assert at(caves, CAVE_IRON) and at(caves, CAVE_DEEP)
        assert not at(caves, GORGE_A) and not at(caves, GORGE_B)
        marks = ns.Layers.Marks(CONT, CAVE_IRON[0], CAVE_IRON[1], 400, lua.table_from([1417]), None)
        got = {(m[1], m[2]): bool(m[17]) for m in marks.values() if m[16] == "ore"}
        assert at(got, CAVE_DEEP) is True and at(got, GORGE_A) is False
        # (the minimap's list: the cave's icon at half the ore's own opacity)
        icons = G.MinimapIconList(CAVE_IRON[0], CAVE_IRON[1], CONT, 400)
        alpha = {(i[1], i[2]): i[9] for i in icons.values() if i[9] is not None}
        assert at(alpha, CAVE_DEEP) == pytest.approx(0.5 * G.NodeAlpha("ore"))
        assert at(alpha, GORGE_A) == pytest.approx(G.NodeAlpha("ore"))
        # (the GPS window: the stops' markers, the cave's at half, still taking the mouse)
        st.shown, st.minimized = True, None
        G.ApplySettings()
        for _ in range(3):
            lua.execute("AGPS_T = AGPS_T + 0.05")
            G.Update()
            G.Redraw()
        pins = [b for b in G.stopPins.values() if b.IsShown(b) and b.stopD]
        assert pins
        for b in pins:
            cave = bool(N.StopInCave(b.stopD))
            assert (b._alpha if b._alpha is not None else 1) == pytest.approx(0.5 if cave else 1.0), (b.stopD.x, b.stopD.y)
        assert any(bool(N.StopInCave(b.stopD)) for b in pins)
    finally:
        N.Clear()


def test_a_leg_over_a_cliff_is_never_a_straight_line():
    """Kooki3z: "connections over non climbable terrain shouldn't be allowed". A cliff with no way round (the line
    x = x0, closed its whole length): the loop's legs across it find no way. None is drawn as a line (G.DrawLoopLegs'
    noWay), the order puts as few across it as it can (N.LoopCostFn's LOOP_NO_WAY); before they're routed, the legs are
    dashed (several lines a leg), not one straight line."""
    lua, ns, _ = _start_zone()
    N, G, FL = ns.Nav, ns.GPS, ns.FarmLegs
    x, y, level = ns.Tutorial.Here()
    rel = [(sx * cx, yy) for sx in (-1, 1) for cx in (30, 90) for yy in (0, 80, 160)]
    pts = [(x + a, y + b) for a, b in rel]
    _cliff(lua, ns, x, y - 100000, y + 100000)
    lua.execute("""
    local P = AGPS_NS.Passability
    local find = P.FindPath
    P.FindPath = function(c, ax, ay, bx, by, ...)
      local d, path = find(c, ax, ay, bx, by, ...)
      if path and #path > 4 then return nil end -- (the way round over the top: none, the cliff closed its whole length)
      return d, path
    end
    """)
    try:
        N.SetLoop(_nodes(lua, level, pts), x - 30, y)
        FL.INFLIGHT = 0  # (nothing routed yet: the faint legs dashed)
        for _ in range(3):
            _frame(lua, ns)
        G.Redraw()
        st = G.LoopLegsState()
        assert st and st.straight >= 1 and st.dashes > st.straight
        FL.INFLIGHT = 2
        for _ in range(400):
            _frame(lua, ns)
            got, n = FL.Count()
            if n and got >= n and not FL.Busy():
                break
        for _ in range(90):
            _frame(lua, ns)
        G.Redraw()
        st = G.LoopLegsState()
        stops, count = N.stops, len(N.stops)
        across = [k for k in range(2, count + 2)
                  if (stops[k - 1].x - x) * (stops[k if k <= count else 1].x - x) < 0]
        assert len(across) >= 1  # (a loop round both sides crosses at least twice; the live ones are the route's)
        for k in across:
            a, b = stops[k - 1], stops[k if k <= count else 1]
            assert FL.Get(a, b) is None and FL.IsFailed(a, b)
        assert st.straight == 0 and st.dashes == 0
        assert (st.noWay or 0) >= 1
        assert len(across) <= 2  # (dear in the order: crossed only where it must)
    finally:
        FL.INFLIGHT = 2
        N.Clear()
        _uncliff(lua)


def test_a_node_cut_off_both_ways_goes_from_the_loop():
    """A node on the far side of a closed cliff from all the others: both its legs find no way; once the order is done
    with them, it goes from the loop (FL.DropUnreachable), in FL.dropped; the rest stay."""
    lua, ns, _ = _start_zone()
    N, FL = ns.Nav, ns.FarmLegs
    x, y, level = ns.Tutorial.Here()
    rel = [(-30, 0), (-60, 60), (-90, 0), (-60, -60), (-120, 60), (90, 0)]
    pts = [(x + a, y + b) for a, b in rel]
    _cliff(lua, ns, x, y - 100000, y + 100000)
    lua.execute("""
    local P = AGPS_NS.Passability
    local find = P.FindPath
    P.FindPath = function(c, ax, ay, bx, by, ...)
      local d, path = find(c, ax, ay, bx, by, ...)
      if path and #path > 4 then return nil end
      return d, path
    end
    """)
    try:
        N.SetLoop(_nodes(lua, level, pts), x - 30, y)
        for _ in range(60):
            FL.Step()
        names = [(round(d.x - x), round(d.y - y)) for d in N.stops.values()]
        assert (90, 0) not in names and len(names) == 5
        assert len(list(FL.dropped.values())) >= 1
    finally:
        N.Clear()
        _uncliff(lua)


def test_the_directions_list_says_a_routed_legs_walk(game):
    """Past the route's own stops, a leg FarmLegs routed reads "Walk N yd to ...", not "(not routed yet)"."""
    lua, ns = game
    N, FL = ns.Nav, ns.FarmLegs
    x, y = HAMMERFALL
    pts = [(x + 160 * math.cos(k * math.pi / 4), y + 160 * math.sin(k * math.pi / 4)) for k in range(8)]
    try:
        N.SetLoop(_nodes(lua, CONT, pts), x, y)
        planned = N.PlannedStops()
        a, b = N.stops[planned], N.stops[planned + 1]
        FL.INFLIGHT = 0
        FL.Put(a, b, CONT, lua.table_from([a.x, a.y, b.x, b.y]), 123)
        lua.execute(f"AGPS_POS = {{ {x}, {y}, 0 }}")
        for _ in range(10):
            _frame(lua, ns)
            if N.route and N.route.stretches:
                break
        steps = [str(s) for s in N.Steps().values()]
        joined = "\n".join(steps)
        assert "Walk 123 yd to" in joined
        line = next(s for s in steps if "Walk 123 yd to" in s)
        assert "not routed yet" not in line
        assert "not routed yet" in joined  # (the others still say so)
    finally:
        FL.INFLIGHT = 2
        N.Clear()


def test_every_loop_stop_draws_its_icon_with_the_gold_ring_over_it(game):
    """Kooki3z: "why different icons here? should all be the ones with gold rings". The next stops are snapped off their
    node (made ready, Nav's Copy), so they show their own marker, not the map's icon; its ring was a texture on the
    marker's own layer and sublevel, drawn in no set order: under the icon. Every stop's icon now, the marker's or the
    map's, has its ring set over it (OVERLAY 1), the minimap's next stop too."""
    lua, ns = game
    N, G = ns.Nav, ns.GPS
    st = ns.settings.gps
    st.layerOre = True
    lua.execute(f"AGPS_POS = {{ {HAMMERFALL[0]}, {HAMMERFALL[1]}, 0 }}")
    x, y = HAMMERFALL
    pts = [(x + 60 * math.cos(k * math.pi / 3), y + 60 * math.sin(k * math.pi / 3)) for k in range(6)]
    add = lua.eval("function(cont, x, y, name, kind) return AGPS_NS.Layers.AddNode(cont, x, y, name, kind) end")
    nodes = lua.eval("{ " + ", ".join(f"{{ x = {a}, y = {b}, cont = 0, name = 'Iron Deposit', "
                                        "tex = AGPS_NS.Layers.NodeIcon('ore', 'Iron Deposit') }"
                                        for a, b in pts) + " }")
    for a, b in pts:
        add(CONT, a, b, "Iron Deposit", "ore")
    try:
        N.SetLoop(nodes, x, y)
        st.shown, st.minimized = True, None
        G.ApplySettings()
        for _ in range(3):
            _frame(lua, ns)
            G.Redraw()
        seen = 0
        for d in N.stops.values():
            cover = G.stopCover[d]
            pin = None
            for b in G.stopPins.values():
                if b.IsShown(b) and b.stopD is not None and b.stopD.x == d.x and b.stopD.y == d.y:
                    pin = b
            t = cover.icon if cover else (pin.icon if pin else None)
            if t is None:
                continue
            seen += 1
            assert t.ring is not None and t.ring.IsShown(t.ring), (d.x, d.y)
            assert (t.ring._layer, t.ring._sub) == ("OVERLAY", 1), (d.x, d.y)
            assert (t._layer or "ARTWORK") in ("ARTWORK", "OVERLAY") and (t._sub or 0) < 1
        assert seen == len(pts)
    finally:
        N.Clear()


def test_a_node_gathered_out_of_turn_goes_round_and_its_leg_with_it(game):
    """Kooki3z: "once the destination is reached that route leg should be cleared ... UNLESS the route is actually
    sending the player back to those nodes". A loop's stop further on gathered now goes to the loop's end: the route no
    longer goes to it this lap (its leg and directions line go), and it comes up again next lap (its icon kept). The
    next stop's gather is its own arrival: nothing moved."""
    from test_farm_progress import LOOT, _gather
    lua, ns = game
    N = ns.Nav
    lua.execute(LOOT)
    x, y = HAMMERFALL
    pts = [(x + 80 * math.cos(k * math.pi / 3), y + 80 * math.sin(k * math.pi / 3)) for k in range(6)]
    try:
        N.SetLoop(_nodes(lua, CONT, pts), x, y)
        before = [(d.x, d.y) for d in N.stops.values()]
        third = before[2]
        ahead = N.PlannedStops()
        assert ahead >= 3
        lua.execute(f"AGPS_POS = {{ {third[0]}, {third[1]}, 0 }}")
        _gather(lua, "Iron Deposit", 2575, loot=(("Iron Ore", 2772, 1),))
        after = [(d.x, d.y) for d in N.stops.values()]
        assert after[0] == before[0]  # (the next stop still next)
        assert after[-1] == third and third not in after[:ahead]  # (round to the end: not routed to this lap)
        assert sorted(after) == sorted(before)  # (still one of the loop's: its icon kept, next lap)
        first = after[0]
        lua.execute(f"AGPS_POS = {{ {first[0]}, {first[1]}, 0 }}")
        assert N.FarmGathered(lua.eval(f"{{ x = {first[0]}, y = {first[1]}, cont = 0 }}")) is False
    finally:
        N.Clear()


def test_a_node_reached_and_cooling_down_leaves_the_map_with_its_legs(game):
    """Kooki3z: "once the destination is reached that route leg should be cleared and the icon should clear the green
    check mark UNLESS the route is actually sending the player back to those nodes". A node reached went round to the
    loop's end keeping its marker, its map icon and its legs. Cooling down (the respawn time's option) it's off the
    map, its legs, marker and directions line with it, until it's due again; with the option off the loop comes back to
    it next lap, so it stays."""
    lua, ns = game
    N, G = ns.Nav, ns.GPS
    st = ns.settings.gps
    st.layerOre = True
    lua.execute("AGPS_NOW = 1800000000; time = function() return AGPS_NOW end")
    x, y = HAMMERFALL
    pts = [(x + 70 * math.cos(k * math.pi / 3), y + 70 * math.sin(k * math.pi / 3)) for k in range(6)]
    add = lua.eval("function(cont, x, y, name, kind) return AGPS_NS.Layers.AddNode(cont, x, y, name, kind) end")
    for a, b in pts:
        add(CONT, a, b, "Iron Deposit", "ore")
    shown = lua.eval("""function()
      local G, out = AGPS_NS.GPS, {}
      for _, b in ipairs(G.stopPins) do
        if b:IsShown() and b.stopD then out[#out + 1] = AGPS_NS.Nav.StopKey(b.stopD) end
      end
      return out
    end""")

    for cool in (True, False):
        st.farmNodeCooldown = cool
        ns.db.farmReached = None
        try:
            N.SetLoop(_nodes(lua, CONT, pts), x, y)
            st.shown, st.minimized = True, None
            G.ApplySettings()
            for _ in range(3):
                _frame(lua, ns)
                G.Redraw()
            d = N.stops[1]
            key = str(N.StopKey(d))
            legs0 = G.loopL.state.legs - (G.loopL.state.cooling or 0)
            lua.execute(f"AGPS_POS = {{ {d.x}, {d.y}, 0 }}")
            for _ in range(3):
                _frame(lua, ns)
                G.Redraw()
            assert str(N.StopKey(N.stops[len(N.stops)])) == key  # (round to the loop's end)
            pins = {str(k) for k in shown().values()}
            if cool:
                assert N.StopCooling(N.stops[len(N.stops)])
                assert key not in pins
                assert G.loopL.state.cooling == 2  # (its legs in and out)
                # due again: back
                lua.execute("AGPS_NOW = AGPS_NOW + 3600")
                N.Tick()
                assert not N.StopCooling(N.stops[len(N.stops)])
                for _ in range(2):
                    _frame(lua, ns)
                    G.Redraw()
                assert not G.loopL.state.cooling
            else:
                assert not N.StopCooling(N.stops[len(N.stops)])
                assert not G.loopL.state.cooling
                assert G.loopL.state.legs - (G.loopL.state.cooling or 0) == legs0
        finally:
            N.Clear()
            st.farmNodeCooldown = None
            ns.db.farmReached = None


REFUGE_POINTE = (-1239.7, -2515.5)  # (Arathi Highlands, the Alliance's town: its guards)


def test_a_horde_loop_leaves_out_a_node_inside_refuge_pointe(game):
    """Kooki3z, Horde: "farming loops are still subject to avoiding elite/enemy faction areas, same routing as usual".
    His loop went into Refuge Pointe for its nodes. A node within the other faction's guards' reach (or an avoided elite
    area: the same rules as every route, Router's R.HostileAt) isn't one of the loop's, nor brought in for a gone one."""
    lua, ns = game
    N, R = ns.Nav, ns.Router
    lua.execute("UnitFactionGroup = function() return 'Horde' end AGPS_LEVEL = 30")
    x, y = REFUGE_POINTE
    assert R.HostileAt(CONT, x, y)
    pts = [(x, y), (x - 400, y - 60), (x - 440, y + 80), (x - 520, y)]
    try:
        N.SetLoop(_nodes(lua, CONT, pts), x - 400, y)
        stops = [(d.x, d.y) for d in N.stops.values()]
        assert len(stops) == 3 and N.loopAvoided == 1
        assert all(not R.HostileAt(CONT, a, b) for a, b in stops)
        assert N.FarmNodeAvoided(lua.eval(f"{{ x = {x}, y = {y}, cont = 0 }}"))
    finally:
        N.Clear()


# Kooki3z's Northfold Manor iron and tin (his SavedVariables, read only), map 26-42, 20-36 of Arathi Highlands
NORTHFOLD = [(-913.3, -1892.7, "Tin Vein"), (-865.0, -1812.4, "Iron Deposit"), (-690.5, -2240.7, "Iron Deposit"),
             (-889.9, -2367.0, "Iron Deposit"), (-813.9, -2335.3, "Iron Deposit"), (-741.1, -2168.5, "Iron Deposit"),
             (-649.8, -2110.0, "Iron Deposit"), (-964.1, -2235.1, "Iron Deposit"), (-697.1, -2098.7, "Tin Vein"),
             (-678.5, -2014.3, "Iron Deposit"), (-915.7, -1971.8, "Iron Deposit")]


def test_a_loops_order_walks_no_further_than_a_sweep_round_it(game):
    """Kooki3z by Northfold Manor: "need to validate the route is actually the fastest, there seems to be backtracking
    here ... how is the red line I drew not the faster path?". By the walking costs the legs are routed with (FarmLegs'
    FL.WalkCost), the loop's order (N.LoopOrder, then N.LoopImprove by walking cost) is no longer than going round its
    middle by the angle (a sweep) nor his way (east, west along the ridge, down past the manor, south). Its 2-opt now has
    an Or-opt pass (1 to 3 nodes moved between two others): his zone's 172 iron and tin, 75.2k yd -> 67.4k."""
    lua, ns = game
    N = ns.Nav
    t = lua.eval("{ " + ", ".join(f"{{ x = {a}, y = {b}, cont = 0, name = '{c}' }}" for a, b, c in NORTHFOLD) + " }")
    walk = lua.eval("""function(t, o)
      local FL, s = AGPS_NS.FarmLegs, 0
      for k = 1, #o do
        local a, b = t[o[k]], t[o[k % #o + 1]]
        s = s + (FL.WalkCost(a, b) or 1e9)
      end
      return s
    end""")
    ours = lua.eval("""function(t, px, py)
      local N = AGPS_NS.Nav
      local o = N.LoopOrder(t, px, py)
      return N.LoopImprove(t, o, N.LoopCostFn(t))
    end""")(t, NORTHFOLD[3][0], NORTHFOLD[3][1])
    n = len(NORTHFOLD)
    cx, cy = sum(p[0] for p in NORTHFOLD) / n, sum(p[1] for p in NORTHFOLD) / n
    sweep = sorted(range(n), key=lambda i: math.atan2(NORTHFOLD[i][1] - cy, NORTHFOLD[i][0] - cx))
    his = [3, 4, 2, 5, 6, 8, 9, 1, 0, 10, 7]
    assert sorted(his) == list(range(n))
    def total(o):
        return walk(t, lua.table_from([i + 1 for i in o]))
    mine = walk(t, ours)
    assert mine < 1e9
    assert mine <= total(sweep) + 1, (mine, total(sweep))
    assert mine <= total(his) + 1, (mine, total(his))


def test_an_items_target_met_takes_its_nodes_out_of_the_loop(game):
    """Kooki3z: "I reached 10 tin ores but the route didn't remove the tin ore stops, we should reroute once a goal is
    met". Tin met with iron still short: the tin nodes leave the loop at once (the route on to the next iron); both met:
    the ask to end the route, the loop kept meanwhile."""
    from test_farm_progress import LOOT, _gather
    lua, ns = game
    N, F = ns.Nav, ns.Farm
    lua.execute(LOOT)
    x, y = HAMMERFALL
    kinds = ["Tin Vein", "Iron Deposit"] * 3
    pts = [(x + 80 * math.cos(k * math.pi / 3), y + 80 * math.sin(k * math.pi / 3)) for k in range(6)]
    t = lua.eval("{ " + ", ".join(f"{{ x = {a}, y = {b}, cont = 0, name = '{c}' }}" for (a, b), c in zip(pts, kinds))
                 + " }")
    try:
        N.SetLoop(t, x, y)
        s = F.Session()
        s.targets = lua.eval("{ { key = 2771, n = 2 }, { key = 2772, n = 10 } }")  # (tin ore 2, iron ore 10)
        assert len(N.stops) == 6
        lua.execute(f"AGPS_POS = {{ {pts[0][0]}, {pts[0][1]}, 0 }}")
        _gather(lua, "Tin Vein", 2575, loot=(("Tin Ore", 2771, 2),))
        names = [str(d.name) for d in N.stops.values()]
        assert names.count("Tin Vein") == 0 and len(names) == 3, names
        assert N.loop and not F.TargetMet(s)
    finally:
        N.Clear()


def test_a_loop_leaves_out_nodes_in_a_zone_too_high_but_not_the_players_own(game):
    """The coordinator's follow-up: nodes in a zone too high for the player are left out (Router's R.RedZones, "Avoid
    zones too high": the levels every route prices), as the enemy towns' are. The zone the player is in never counts,
    as a route's start zone doesn't: a zone farmed on purpose keeps its nodes."""
    lua, ns = game
    N, R = ns.Nav, ns.Router
    lua.execute("AGPS_SAVED_LEVEL = AGPS_LEVEL AGPS_LEVEL = 32 AGPS_SAVED_UL = UnitLevel "
                "UnitLevel = function() return AGPS_LEVEL end")
    hinter = [(-200, -2600), (-150, -2400)]  # (The Hinterlands, 40 and up)
    arathi = [(-1004.5, -3735.9), (-1009.3, -3714.3), (-1165.3, -3735.9)]  # (Arathi Highlands)
    try:
        red = R.RedZones()
        hz = R.ZoneAt(CONT, *hinter[0])
        assert red and red[hz] and not red[R.ZoneAt(CONT, *arathi[0])]
        lua.execute(f"AGPS_POS = {{ {arathi[0][0]}, {arathi[0][1]}, 0 }}")
        N.SetLoop(_nodes(lua, CONT, arathi + hinter), *arathi[0])
        stops = [(d.x, d.y) for d in N.stops.values()]
        assert len(stops) == 3 and N.loopAvoided == 2
        assert all(R.ZoneAt(CONT, x, y) != hz for x, y in stops)
        N.Clear()
        # (the player in The Hinterlands: its nodes kept)
        lua.execute(f"AGPS_POS = {{ {hinter[0][0]}, {hinter[0][1]}, 0 }}")
        N.SetLoop(_nodes(lua, CONT, arathi + hinter), *hinter[0])
        assert len(N.stops) == 5 and N.loopAvoided == 0
        # (the option off: every node)
        N.Clear()
        lua.execute(f"AGPS_POS = {{ {arathi[0][0]}, {arathi[0][1]}, 0 }}")
        ns.settings.gps.avoidHighZones = False
        N.SetLoop(_nodes(lua, CONT, arathi + hinter), *arathi[0])
        assert len(N.stops) == 5
    finally:
        ns.settings.gps.avoidHighZones = None
        N.Clear()
        lua.execute("AGPS_LEVEL = AGPS_SAVED_LEVEL UnitLevel = AGPS_SAVED_UL")


def test_a_routed_leg_is_drawn_as_the_routes_line_one_still_routing_faint_and_dashed():
    """Kooki3z: "have the node route lines go solid like a normal route line once its path is worked out". A leg still
    routing: thin (LOOP_LEGS_PX), faint (LOOP_STRAIGHT_ALPHA) and dashed; once worked out: solid, a walk's width as the
    route draws it (G.LoopRoutedWidth), the route's alpha and its stop's color (Match raid icon), and on the minimap."""
    lua, ns, _ = _start_zone()
    N, G, FL = ns.Nav, ns.GPS, ns.FarmLegs
    x, y, level = ns.Tutorial.Here()
    pts = [(x + 40 * math.cos(k * math.pi / 4), y + 40 * math.sin(k * math.pi / 4)) for k in range(8)]
    lines = lua.eval("""function()
      local out = {}
      local LL = AGPS_NS.GPS.loopL
      for i = 1, LL.used do
        local l = LL.lines[i]
        out[#out + 1] = { w = l.agpsW, a = l.agpsA, tex = l._tex }
      end
      return out
    end""")
    try:
        N.SetLoop(_nodes(lua, level, pts), x, y)
        FL.INFLIGHT = 0  # (nothing routed yet)
        for _ in range(3):
            _frame(lua, ns)
        G.Redraw()
        st = G.LoopLegsState()
        assert st.dashes > 0
        before = list(lines().values())
        assert before and all(ln.w == G.LOOP_LEGS_PX and ln.a == G.LOOP_STRAIGHT_ALPHA for ln in before)
        FL.INFLIGHT = 2
        for _ in range(400):
            _frame(lua, ns)
            got, n = FL.Count()
            if n and got >= n and not FL.Busy():
                break
        for _ in range(90):
            _frame(lua, ns)
        G.Redraw()
        st = G.LoopLegsState()
        assert st.dashes == 0 and st.straight == 0
        after = list(lines().values())
        assert after and all(ln.a == G.LOOP_ROUTED_ALPHA for ln in after)
        assert all(ln.w > G.LOOP_LEGS_PX for ln in after)  # (a walk's width, snapped to pixels)
        cols = set()
        for k in range(N.PlannedStops() + 1, len(N.stops) + 1):
            c = G.LoopRoutedColor(N.stops[k])
            cols.add("color:%.2f,%.2f,%.2f" % (c[1], c[2], c[3]))
        assert {str(ln.tex) for ln in after} <= cols | {"color:%.2f,%.2f,%.2f" % tuple(
            G.LoopRoutedColor(N.stops[1]).values())}
        # (the minimap: the legs worked out near the player drawn too, the route's look)
        assert G.MinimapLoopKey() is not None
        with_legs = G.UpdateMinimapRoute(True)
        n_saved, FL.n = FL.n, 0
        without = G.UpdateMinimapRoute(True)
        FL.n = n_saved
        assert with_legs > without, (with_legs, without)
    finally:
        FL.INFLIGHT = 2
        N.Clear()


def test_the_working_out_notice_stays_up_while_loop_legs_are_pending(game):
    """Kooki3z 2026-12-11 (1/38 stops, half the legs dashed): "while there are legs still being worked out, can we keep
    the calculating route notification up? this looks done". The directions say "Working out the route... k of n nodes"
    and give the loop's time as an estimate ("Lap: ~12m 40s") till the last leg is in; the count goes up as
    legs land, counted again only then; a reroute's new legs bring it back."""
    lua, ns = game
    N, FL, R = ns.Nav, ns.FarmLegs, ns.Router
    L = ns.L
    lua.execute(f"AGPS_POS = {{ {HAMMERFALL[0]}, {HAMMERFALL[1]}, 0 }}")
    # (as in the game: the road network warmed after login (a loop's stops made ready look up the roads' heights))
    # (built at once here, the harness's way: in the game in the login's background warm-up)
    R.SYNC_WALKS, R.WARM = True, False
    N.SetStops(lua.eval(f"{{ {{ x = {HAMMERFALL[0] - 150}, y = {HAMMERFALL[1] - 120}, cont = {CONT}, name = 'A' }} }}"))
    for _ in range(5):
        _frame(lua, ns)
    N.Clear()
    R.SYNC_WALKS = False
    pts = [HAMMERFALL, GORGE_A, GORGE_B, CAVE_IRON, CAVE_DEEP, (-1182.1, -3656.7), (-930.1, -3840.3)]
    # (the player a little off the first node: not arrived at it, a route there)
    lua.execute(f"AGPS_POS = {{ {HAMMERFALL[0] + 60}, {HAMMERFALL[1] + 60}, 0 }}")
    working = str(L["Working out the route... %d of %d nodes"]).split("%d")[0]
    lua.execute("""
    AGPS_VMS = 0 AGPS_REAL_DPS = AGPS_REAL_DPS or debugprofilestop
    AGPS_VCH = function() AGPS_VMS = AGPS_VMS + 100 / 60000 end
    debugprofilestop = function() return AGPS_VMS end
    AGPS_REAL_CC = AGPS_REAL_CC or coroutine.create
    coroutine.create = function(f)
      return AGPS_REAL_CC(function(...) debug.sethook(AGPS_VCH, '', 100) return f(...) end)
    end
    """)

    def status():
        return str(N.Status(*tuple(ns.Geo.PlayerWorld())[:3]) or "")

    def settle():
        seen = []
        for _ in range(6000):
            _frame(lua, ns)
            left = N.LoopLegsPending()
            seen.append(left)
            if left is None and not FL.Busy():
                break
        return seen

    step = FL.Step

    walk_cost = FL.WalkCost

    def route_in(p):
        # (the legs held till the route to the first stop is in: a loop this small has every leg searched by its own
        # order (FL.WalkCost) before then; in the game a zone's take minutes. Before the route, its own notice)
        FL.Step, FL.WalkCost = lua.eval("function() return true end"), None
        try:
            if p is pts:
                FL.Reset()  # (an earlier test's legs for these very nodes kept till FarmLegs next steps with no loop)
            N.SetLoop(_nodes(lua, CONT, p), *HAMMERFALL)
            for _ in range(1200):
                _frame(lua, ns)
                if N.route and not N.route.pending and N.LoopStopsReady():
                    break
            assert N.route and N.LoopStopsReady()
        finally:
            FL.Step, FL.WalkCost = step, walk_cost

    try:
        route_in(pts)
        left, total = N.LoopLegsPending()
        assert total == len(N.stops) and 0 < left <= total
        s = status()
        assert working in s and f" {total - left} " in s, s
        assert "Lap: ~" in s, s
        # (counted again only when a leg lands or the stops change: asked again with nothing new, no leg looked up)
        calls = lua.eval("{ n = 0 }")
        real = FL.Get
        FL.Get = lua.eval("function(t, f) return function(...) t.n = t.n + 1 return f(...) end end")(calls, real)
        try:
            for _ in range(5):
                N.LoopLegsPending()
                status()
            assert calls.n == 0
        finally:
            FL.Get = real
        seen = settle()
        lefts = [x for x in seen if x is not None]
        assert lefts == sorted(lefts, reverse=True)  # (counting down as legs land)
        assert seen[-1] is None
        s = status()
        assert working not in s and "Lap: ~" not in s and "Lap: " in s, s
        # (a reroute, the loop made again with a node more (as an item's goal met or a node gone change it): back)
        route_in(pts + [(-1060.0, -3600.0)])
        assert N.LoopLegsPending() is not None
        assert working in status()
        settle()
        assert working not in status()
    finally:
        lua.execute("debug.sethook() debugprofilestop = AGPS_REAL_DPS coroutine.create = AGPS_REAL_CC")
        N.Clear()
        R.SYNC_WALKS, R.WARM = True, False


def test_starting_a_farming_loop_never_hitches_a_frame(game):
    """Kooki3z 2026-12-11, StutterAlert in Arathi: "starting a farming loop needs to be smoother on the fps". His 33
    Iron and Tin nodes' Start Farming was one 250 ms frame: every stop snapped onto the world grid's walkable ground
    (StopSnap, its tiles decoded) at once in the click, 20.7M Lua instructions; a loop under N.LOOP_BACKGROUND_MIN
    had none of a big one's background stop prep. Now made ready in the Router's jobs (N.LoopPrepLater) and the map's
    loop nodes found from its stops (Layers' Lay.LoopNodes). The click and every frame after it, counted in Lua
    instructions (the same on a busy PC), stay under the frame budget with world routing on."""
    FRAME_INSTRUCTIONS = 1_600_000
    CLICK_INSTRUCTIONS = 1_000_000
    lua, ns = game
    N, R, FL = ns.Nav, ns.Router, ns.FarmLegs
    assert ns.settings.gps.worldGrid
    lua.execute(f"AGPS_POS = {{ {HAMMERFALL[0]}, {HAMMERFALL[1]}, 0 }}")
    # (as in the game: the road network warmed after login, a route there first (the town's fine patch decoded by the
    # router's own first route, not the farming loop's))
    # (built at once here, the harness's way: in the game in the login's background warm-up)
    R.SYNC_WALKS, R.WARM = True, False
    N.SetStops(lua.eval(f"{{ {{ x = {HAMMERFALL[0] - 150}, y = {HAMMERFALL[1] - 120}, cont = {CONT}, name = 'A' }} }}"))
    for _ in range(5):
        _frame(lua, ns)
    N.Clear()
    R.SYNC_WALKS = False
    # (33 nodes, a sunflower about 70 yd apart round the gorge and its cave: open ground, the cave, the hills)
    cx, cy = -1010.0, -3780.0
    pts = [(cx + 70 / math.sqrt(math.pi) * math.sqrt(k + 1) * math.cos(k * 2.399963),
            cy + 70 / math.sqrt(math.pi) * math.sqrt(k + 1) * math.sin(k * 2.399963)) for k in range(33)]
    lua.execute("""
    AGPS_IC = 0 AGPS_VMS = 0 AGPS_REAL_DPS = AGPS_REAL_DPS or debugprofilestop
    AGPS_ICH = function() AGPS_IC = AGPS_IC + 100 AGPS_VMS = AGPS_VMS + 100 / 60000 end
    debugprofilestop = function() return AGPS_VMS end
    AGPS_REAL_CC = AGPS_REAL_CC or coroutine.create
    coroutine.create = function(f)
      return AGPS_REAL_CC(function(...) debug.sethook(AGPS_ICH, '', 100) return f(...) end)
    end
    """)

    def counted(fn, *a):
        lua.execute("AGPS_IC = 0 debug.sethook(AGPS_ICH, '', 100)")
        try:
            fn(*a)
        finally:
            lua.execute("debug.sethook()")
        return lua.eval("AGPS_IC")

    try:
        N.Clear()
        FL.Reset()
        nodes = _nodes(lua, CONT, pts)
        click = counted(N.SetLoop, nodes, *HAMMERFALL)
        assert N.loop and len(N.stops) >= 20
        assert click < CLICK_INSTRUCTIONS, click
        # (its stops not made ready in the click: in the background after)
        assert not all(d.snapped or d.loopReady for d in N.stops.values())
        worst = 0
        for _ in range(900):
            worst = max(worst, counted(_frame, lua, ns))
        assert worst < FRAME_INSTRUCTIONS, worst
        # (made ready meanwhile: the route's next stops at least)
        assert N.stops[1].loopReady or N.stops[1].snapped
    finally:
        lua.execute("debug.sethook() debugprofilestop = AGPS_REAL_DPS coroutine.create = AGPS_REAL_CC")
        N.Clear()
        R.SYNC_WALKS, R.WARM = True, False


def test_a_farming_loop_says_one_laps_walk_not_the_next_few_stops(game):
    """Kooki3z 2026-12-12, a 134-node Arathi loop: the panel said "All stops: [Cheetah] 1m 29s". That was the route's
    total, and a loop's route goes only LOOP_AHEAD stops ahead (N.PlannedStops), so it was the next four nodes' walk.
    A farming loop now says one lap's: every leg round the loop, the last back to the first ("Lap: 12m 40s"; "~" while
    any leg is still a straight-line guess). Worked out again only when a leg lands or the stops change. A normal
    route with several stops still says "All stops"."""
    lua, ns = game
    N, FL, R = ns.Nav, ns.FarmLegs, ns.Router
    lua.execute(f"AGPS_POS = {{ {HAMMERFALL[0]}, {HAMMERFALL[1]}, 0 }}")
    R.SYNC_WALKS, R.WARM = True, False
    N.SetStops(lua.eval(f"{{ {{ x = {HAMMERFALL[0] - 150}, y = {HAMMERFALL[1] - 120}, cont = {CONT}, name = 'A' }} }}"))
    for _ in range(5):
        _frame(lua, ns)
    N.Clear()
    pts = [HAMMERFALL, GORGE_A, GORGE_B, (-1182.1, -3656.7), (-1100.0, -3600.0), (-1060.0, -3560.0),
           (-990.0, -3560.0), (-930.1, -3700.3)]
    lua.execute(f"AGPS_POS = {{ {HAMMERFALL[0] + 60}, {HAMMERFALL[1] + 60}, 0 }}")

    def status():
        return str(N.Status(*tuple(ns.Geo.PlayerWorld())[:3]) or "")

    try:
        FL.Reset()
        N.SetLoop(_nodes(lua, CONT, pts), *HAMMERFALL)
        for _ in range(6000):
            _frame(lua, ns)
            if N.route and not N.route.pending and N.LoopLegsPending() is None and not FL.Busy():
                break
        assert N.loop and len(N.stops) > ns.Nav.LOOP_AHEAD + 1 and N.LoopLegsPending() is None
        s = status()
        assert "All stops" not in s and "Lap: " in s and "Lap: ~" not in s, s
        stops = [N.stops[i] for i in range(1, len(N.stops) + 1)]
        # (every leg round it, the closing one too: routed, and their walks summed)
        # (a leg that found no way, FL.IsFailed: its straight line's guess, as the loop's order counts it)
        pairs = [(stops[i - 1], stops[i % len(stops)]) for i in range(1, len(stops) + 1)]
        lens = [FL.Len(a, b) for a, b in pairs]
        assert sum(1 for x in lens if x) >= len(pairs) - 2, lens
        assert all(x or FL.IsFailed(a, b) for x, (a, b) in zip(lens, pairs))
        legs = [x or math.dist((a.x, a.y), (b.x, b.y)) * N.WALK_FACTOR for x, (a, b) in zip(lens, pairs)]
        lap = N.LapYards()
        assert abs(lap - sum(legs)) < 0.01
        straight = sum(math.dist((a.x, a.y), (b.x, b.y)) for a, b in pairs)
        assert lap >= straight - 0.01
        # (more than the route's own total, the next few stops: what the line said before)
        assert lap > N.route.totalYards * 1.2, (lap, N.route.totalYards)
        walk = tuple(N.Speeds())[1]
        assert str(N.FormatTime(N.TripSecs(lap, 0, 0, walk))) in s, s
        # (asked again with nothing new: no leg looked up; the player walking doesn't count it again either)
        calls = lua.eval("{ n = 0 }")
        real = FL.Get
        FL.Get = lua.eval("function(t, f) return function(...) t.n = t.n + 1 return f(...) end end")(calls, real)
        try:
            for k in range(5):
                lua.execute(f"AGPS_POS = {{ {HAMMERFALL[0] + 60 + k}, {HAMMERFALL[1] + 60}, 0 }}")
                N.LapYards()
            assert calls.n == 0
        finally:
            FL.Get = real
        # (a leg not routed: its straight line's guess, and the line says "~")
        FL.Reset()
        assert N.LoopLegsPending() is not None
        guess = N.LapYards()
        assert abs(guess - straight * N.WALK_FACTOR) < 0.5, (guess, straight)
        assert "Lap: ~" in status()
    finally:
        N.Clear()
        R.SYNC_WALKS, R.WARM = True, False


def test_a_normal_route_with_several_stops_still_says_all_stops(game):
    lua, ns = game
    N = ns.Nav
    lua.execute(f"AGPS_POS = {{ {HAMMERFALL[0]}, {HAMMERFALL[1]}, 0 }}")
    try:
        N.SetStops(lua.eval(f"""{{ {{ x = {GORGE_A[0]}, y = {GORGE_A[1]}, cont = {CONT}, name = 'A' }},
          {{ x = {GORGE_B[0]}, y = {GORGE_B[1]}, cont = {CONT}, name = 'B' }} }}"""))
        for _ in range(200):
            _frame(lua, ns)
            if N.route and not N.route.pending:
                break
        s = str(N.Status(*tuple(ns.Geo.PlayerWorld())[:3]) or "")
        assert not N.loop and "All stops: " in s and "Lap: " not in s, s
    finally:
        N.Clear()
