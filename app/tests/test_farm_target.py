"""A farming route's targets (1.4.10, item 246 idea b part 1; idea from Gathering Guide Forever by cjber, ideas only).

Kooki3z on the farming build: "huge stutter when starting a large farming route, also I need to be able to set amount
per item for the zone, then the route should be set not before. So it should just default to all, then they can choose
to set a number if they want per item in the farming targets. Also this should only pop up if the right click for all
nodes, if they draw then the route is what they drew".

FarmTarget.lua: the whole zone's right-click opens a window first, one row an item (checkbox, icon, name, node count,
a count box that's All when empty, - and +); Start Farming builds the loop then (All: every node of the item; a count:
enough of its nearest, the learned yield counted, not the bags, times SIZE_SPARE). A drawn area starts at once, no
window. The bar counts each target; every one met, the route asks once (End Route / Keep Going / ended untouched). A
node found gone brings in another of an item still short. Nav's loop ordering is cheap now, and over
LOOP_BACKGROUND_MIN nodes it's shortened in a background job ("Planning the loop..."). Through the whole addon
(gameharness), the GPS window and the world map, mouse and controller; a frame budget for a 160-node zone.
"""

import math

import pytest

pytest.importorskip("lupa.lua51")

from test_farm_progress import LOOT, _bar, _gather  # noqa: E402
from test_farming_area_draw import _draw_with_mouse, _start, _start_drawing, _tick  # noqa: E402
from test_farming_node_cooldown import _clock, _reach, _reload  # noqa: E402
from test_farming_whole_zone import _add, _start_zone, _zone_at  # noqa: E402

BAGS = """
  AGPS_BAGS = {}
  C_Item = C_Item or {}
  C_Item.GetItemCount = function(id) return AGPS_BAGS[id] or 0 end
"""
COPPER, PEACE = 2770, 2447


def _game(world_map=False):
    lua, ns = _start(False, world_map)
    _clock(lua)
    lua.execute(LOOT + BAGS)
    ns.settings.gps.farmNodeCooldown = False
    return lua, ns


def _window(ns):
    w = ns.Farm.TargetWindow()
    return w if (w and w.IsShown(w)) else None


def _pool(lua, ns, veins=30, herbs=10, turn=0.0):
    """A zone's worth of nodes round the player: `veins` Copper Veins and `herbs` Peacebloom, the window for them up
    (as the zone's right-click opens it). `turn`: the spiral turned by that many radians."""
    x, y, level = ns.Tutorial.Here()
    pts = []
    for k in range(veins + herbs):
        r, a = 40 + 12 * k, k * 2.4 + turn
        name = "Copper Vein" if k < veins else "Peacebloom"
        pts.append(f"{{ x = {x + r * math.cos(a):.1f}, y = {y + r * math.sin(a):.1f}, cont = {level}, name = '{name}' }}")
    pool = lua.eval("{" + ", ".join(pts) + "}")
    ns.Farm.ShowPlan(lua.table_from({"pool": pool, "fx": x, "fy": y}))
    return _window(ns)


def _row(ns, key):
    for i, r in ns.Farm.plan.rows.items():
        if r.key == key:
            return i
    raise AssertionError(key)


def _names(ns):
    return [str(d.name) for d in ns.Nav.stops.values()]


def _zone_with(lua, ns, n_nodes):
    """`n_nodes` more nodes in the start's zone, five kinds, spread round it."""
    x, y, level = ns.Tutorial.Here()
    zat, add = _zone_at(lua), _add(lua)
    z0 = zat(level, x, y)
    kinds = [("Copper Vein", "ore"), ("Peacebloom", "herb"), ("Silverleaf", "herb"), ("Earthroot", "herb"),
             ("Tin Vein", "ore")]
    k = n = 0
    while n < n_nodes and k < 5000:
        r, a = 60 + 9 * k, k * 2.399
        px, py = x + r * math.cos(a) * 0.6, y + r * math.sin(a) * 0.6
        if zat(level, px, py) == z0 and add(level, px, py, *kinds[k % 5]):
            n += 1
        k += 1
    _tick(lua, ns)
    return n


@pytest.mark.parametrize("world_map", [False, True], ids=["window", "world-map"])
def test_the_zones_right_click_asks_first_every_item_on_all(world_map):
    lua, ns, want = _start_zone(False, world_map)
    lua.execute(LOOT + BAGS)
    assert ns.GPS.FarmWholeZone()
    w = _window(ns)
    assert w and len(list(ns.Nav.stops.values())) == 0  # (no route before Start Farming)
    rows = list(ns.Farm.plan.rows.values())
    assert sorted(str(r.text) for r in rows) == sorted(set(want))  # (the harness has no item names: the nodes')
    shown = [b for b in w.rows.values() if b.IsShown(b)]
    assert len(shown) == len(rows)
    for b in shown:
        assert b.check.GetChecked(b.check) and b.all.IsShown(b.all) and str(b.box.GetText(b.box)) == ""
        assert str(b.label.GetText(b.label)).endswith("|cff9d9d9d(1 node)|r")  # (on All: no laps)
    assert str(w.start.GetText(w.start)) == "Start Farming" and str(w.cancel.GetText(w.cancel)) == "Cancel"
    w.start._scripts.OnClick(w.start)
    assert not _window(ns) and ns.Nav.loop
    assert sorted(_names(ns)) == want
    assert ns.Farm.Session().targets is not None and len(list(ns.Farm.Session().targets.values())) == 0


def test_cancel_builds_nothing():
    lua, ns, _ = _start_zone()
    assert ns.GPS.FarmWholeZone()
    w = _window(ns)
    w.cancel._scripts.OnClick(w.cancel)
    assert not _window(ns) and not ns.Nav.loop and len(list(ns.Nav.stops.values())) == 0


def test_a_drawn_area_starts_at_once_with_what_was_drawn():
    lua, ns = _game()
    _start_drawing(lua, ns)
    _draw_with_mouse(lua, ns)
    assert ns.Nav.loop and not _window(ns)
    s = ns.Farm.Session()
    assert s.targets is None and len(s.pool) == len(ns.Nav.stops)  # (the drawn nodes, kept for targets later)


def test_a_count_sizes_its_items_nodes_and_unchecked_items_stay_out():
    lua, ns = _game()
    w = _pool(lua, ns)
    F = ns.Farm
    vein, bloom = _row(ns, COPPER), _row(ns, PEACE)
    F.SetCount(vein, "10")
    F.Toggle(bloom)
    assert not w.rows[bloom].check.GetChecked(w.rows[bloom].check)
    assert not w.rows[vein].all.IsShown(w.rows[vein].all) and str(w.rows[vein].box.GetText(w.rows[vein].box)) == "10"
    w.start._scripts.OnClick(w.start)
    assert _names(ns) == ["Copper Vein"] * 13  # (10 expected, times 1.3; Peacebloom left out)
    s = F.Session()
    assert len(s.pool) == 40 and len(list(s.targets.values())) == 1
    assert _bar(lua, ns)[0] == f"{F.ItemLabel(COPPER)} 0 / 10"


def test_a_count_and_all_together_and_a_learned_yield_the_bags_not_counted():
    """(Kooki3z 2026-12-11: "starting a farming route shouldn't count the ore/herbs I already have in inventory": the 4
    in the bags don't count toward the 10, nor shrink the loop)"""
    lua, ns = _game()
    lua.execute(f"AGPS_BAGS[{COPPER}] = 4")
    ns.db.farmYields = lua.eval(f"{{ [{COPPER}] = {{ n = 5, items = 10 }} }}")
    _pool(lua, ns)
    F = ns.Farm
    F.SetCount(_row(ns, COPPER), "10")  # (10, 2 a node: 5 nodes, 7 with the spare)
    F.StartPlan()
    names = _names(ns)
    assert names.count("Copper Vein") == 7 and names.count("Peacebloom") == 10
    assert _bar(lua, ns)[0] == f"{F.ItemLabel(COPPER)} 0 / 10"


@pytest.mark.parametrize("reload", [False, True], ids=["live", "reload"])
def test_ore_already_in_the_bags_doesnt_count_only_what_is_gathered(reload):
    """12 Copper Ore in the bags when the route starts, 3 gathered: the bar says 3, not 15, and not done; a /reload
    mid-loop keeps the 3 (no reset, no jump to the bags' 15)."""
    lua, ns = _game()
    lua.execute(f"AGPS_BAGS[{COPPER}] = 12")
    _pool(lua, ns)
    F = ns.Farm
    F.SetCount(_row(ns, COPPER), "10")
    F.StartPlan()
    label = F.ItemLabel(COPPER)
    assert _bar(lua, ns)[0] == f"{label} 0 / 10"
    _gather(lua, loot=(("Copper Ore", COPPER, 3),))
    lua.execute(f"AGPS_BAGS[{COPPER}] = 15")
    assert _bar(lua, ns)[0] == f"{label} 3 / 10"
    assert not F.TargetMet()
    if reload:
        lua, ns = _reload(lua, ns, 5)
        lua.execute(LOOT + BAGS)
        lua.execute(f"AGPS_BAGS[{COPPER}] = 15")
        F = ns.Farm
        assert ns.Nav.loop
        assert _bar(lua, ns)[0] == f"{F.ItemLabel(COPPER)} 3 / 10"
        _gather(lua, loot=(("Copper Ore", COPPER, 3),))
        assert _bar(lua, ns)[0] == f"{F.ItemLabel(COPPER)} 6 / 10"


def test_every_target_met_asks_once_and_end_route_ends_it():
    lua, ns = _game()
    _pool(lua, ns)
    F = ns.Farm
    F.SetCount(_row(ns, COPPER), "4")
    F.SetCount(_row(ns, PEACE), "2")
    F.StartPlan()
    copper, peace = F.ItemLabel(COPPER), F.ItemLabel(PEACE)
    assert _bar(lua, ns)[0] == f"{copper} 0 / 4, {peace} 0 / 2"
    _gather(lua)  # (2 Copper Ore)
    _gather(lua)
    assert not F.TargetMet()
    assert _bar(lua, ns)[0] == f"{peace} 0 / 2, {copper} 4 / 4"  # (the one still short first)
    _gather(lua, "Peacebloom", 2366, loot=(("Peacebloom", PEACE, 2),))
    assert F.TargetMet()
    assert _bar(lua, ns)[0] == f"Farm done: 4 {copper}, 2 {peace}"
    ask = ns.lastAsk
    assert ask and ask.IsShown(ask) and "End the farming route?" in str(ask.text.GetText(ask.text))
    assert str(ask.yes.GetText(ask.yes)) == "End Route" and str(ask.no.GetText(ask.no)) == "Keep Going"
    ask.yes._scripts.OnClick(ask.yes)
    assert not ns.Nav.loop and F.Session() is None


def test_every_item_on_all_never_ends():
    lua, ns = _game()
    _pool(lua, ns)
    ns.Farm.StartPlan()
    for _ in range(12):
        _gather(lua)
    assert not ns.Farm.TargetMet() and ns.Nav.loop
    assert _bar(lua, ns)[0].startswith("Lap ")


def test_keep_going_keeps_the_loop_and_isnt_asked_again():
    lua, ns = _game()
    _pool(lua, ns)
    ns.Farm.SetCount(_row(ns, COPPER), "1")
    ns.Farm.StartPlan()
    _gather(lua)
    ask = ns.lastAsk
    ask.no._scripts.OnClick(ask.no)
    assert ns.Nav.loop
    _gather(lua)
    assert not ask.IsShown(ask) and ns.Nav.loop


def test_untouched_for_fifteen_seconds_the_route_ends_escape_keeps_it():
    for wait, ends in ((15.5, True), (2, False)):
        lua, ns = _game()
        _pool(lua, ns)
        ns.Farm.SetCount(_row(ns, COPPER), "1")
        ns.Farm.StartPlan()
        _gather(lua)
        ask = ns.lastAsk
        lua.execute(f"AGPS_T = AGPS_T + {wait}")
        if ends:
            ask._scripts.OnUpdate(ask, 0.5)
        else:
            ask.Hide(ask)  # (Escape)
        ask._scripts.OnHide(ask)  # (the game's, as it hides)
        assert bool(ns.Nav.loop) is not ends, wait


def test_a_node_found_gone_brings_in_the_nearest_left_out_of_an_item_still_short():
    lua, ns = _game()
    _pool(lua, ns)
    ns.Farm.SetCount(_row(ns, COPPER), "5")
    ns.Farm.Toggle(_row(ns, PEACE))
    ns.Farm.StartPlan()
    N = ns.Nav
    n = len(N.stops)
    keys = {str(N.NodeKey(d)) for d in N.stops.values()}
    gone = _reach(lua, ns)  # (reached, nothing gathered)
    assert len(N.stops) == n
    lua.execute("AGPS_T = AGPS_T + 20")  # (time to gather it went by)
    _reach(lua, ns)  # (the next: the one before was gone)
    # (Kooki3z 2026-12-11, 41 -> 75 nodes: the gone one goes, the new one comes in, the loop stays its size)
    assert len(N.stops) == n
    now = {str(N.NodeKey(d)) for d in N.stops.values()}
    added = [d for d in N.stops.values() if str(N.NodeKey(d)) not in keys]
    assert len(added) == 1 and str(added[0].name) == "Copper Vein"
    assert gone not in now
    lua.execute("AGPS_T = AGPS_T + 20")
    _gather(lua, loot=())
    _reach(lua, ns)
    assert len(N.stops) == n
    # (said in the debug log, not chat: Kooki3z "too much here, dont show these")
    said = []
    ns.Print = lambda *a: said.append(" ".join(str(x) for x in a))
    lua.execute("AGPS_T = AGPS_T + 20")
    _reach(lua, ns)
    lua.execute("AGPS_T = AGPS_T + 20")
    _reach(lua, ns)
    assert len(N.stops) == n
    assert not [t for t in said if "node was gone" in t or "to the loop" in t], said


def test_stops_reached_one_after_the_other_arent_gone_nodes():
    """Nodes a few yards apart are reached a tick apart, nothing gathered between (there was no time to): not gone."""
    lua, ns = _game()
    _pool(lua, ns)
    ns.Farm.SetCount(_row(ns, COPPER), "5")
    ns.Farm.Toggle(_row(ns, PEACE))
    ns.Farm.StartPlan()
    N = ns.Nav
    keys = sorted(str(N.NodeKey(d)) for d in N.stops.values())
    for _ in range(4):
        _reach(lua, ns)
    assert sorted(str(N.NodeKey(d)) for d in N.stops.values()) == keys


def test_growing_stops_at_the_most_a_loop_takes():
    lua, ns = _game()
    # (turned clear of the elite areas near Brill: 1.4.13's gathered level-60 Omni Diffusion Armor at (2143, 628) took
    # the 28th vein out of the loop, an elite area's node never a stop)
    _pool(lua, ns, veins=80, herbs=0, turn=0.5)
    N = ns.Nav
    N.MAX_LOOP_STOPS = 60  # (a ceiling only since 1.4.10, every node of a zone under it: set low here)
    ns.Farm.SetCount(1, "999")
    ns.Farm.StartPlan()
    assert len(N.stops) == N.MAX_LOOP_STOPS
    assert not ns.Farm.Extend(ns.Farm.Session()) and len(N.stops) == N.MAX_LOOP_STOPS


def test_a_reload_keeps_the_targets():
    lua, ns = _game()
    _pool(lua, ns)
    ns.Farm.SetCount(_row(ns, COPPER), "10")
    ns.Farm.StartPlan()
    _gather(lua)
    lua2, ns2 = _reload(lua, ns, 30)
    lua2.execute(LOOT + BAGS)
    s = ns2.Farm.Session()
    assert len(list(s.targets.values())) == 1 and len(s.pool) == 40
    assert _bar(lua2, ns2)[0].endswith(" 2 / 10")


def test_the_controller_picks_counts_checks_and_starts():
    lua, ns = _game()
    w = _pool(lua, ns)
    F = ns.Farm
    tbl = lua.table
    assert F.PadRun(tbl(panDown=True)) and F.plan.pick == 2
    assert F.PadRun(tbl(panUp=True)) and F.plan.pick == 1
    assert F.PadRun(tbl(panRight=True)) and F.PadRun(tbl(panRight=True)) and F.plan.rows[1].n == 10
    assert str(w.rows[1].box.GetText(w.rows[1].box)) == "10"
    assert F.PadRun(tbl(panLeft=True)) and F.PadRun(tbl(panLeft=True)) and F.plan.rows[1].n is None  # (All again)
    assert F.PadRun(tbl(panRight=True)) and F.plan.rows[1].n == 5
    assert F.PadRun(tbl(panDown=True)) and F.PadRun(tbl(remove=True)) and F.plan.rows[2].on is False  # (X: unchecked)
    key1 = F.plan.rows[1].key
    assert F.PadRun(tbl(select=True))  # (A: Start Farming)
    assert not _window(ns) and ns.Nav.loop
    t = F.Session().targets[1]
    assert t.n == 5 and t.key == key1
    assert F.PadRun(tbl(back=True)) is None  # (closed: the map's own controls again)


def test_the_controllers_b_cancels():
    lua, ns = _game()
    _pool(lua, ns)
    assert ns.Farm.PadRun(lua.table(back=True))
    assert not _window(ns) and not ns.Nav.loop


def test_clicking_the_progress_bar_sets_targets_on_a_drawn_loop():
    lua, ns = _game()
    _start_drawing(lua, ns)
    _draw_with_mouse(lua, ns)
    _bar(lua, ns)
    b = ns.GPS.farmBar
    b._scripts.OnMouseUp(b, "LeftButton")
    w = _window(ns)
    assert w and str(w.start.GetText(w.start)) == "Set Targets"
    F = ns.Farm
    F.SetCount(_row(ns, COPPER), "6")
    w.start._scripts.OnClick(w.start)
    s = F.Session()
    assert ns.Nav.loop and s.targets[1].n == 6 and s.targets[1].key == COPPER
    # (again: its count and checkboxes as set)
    b._scripts.OnMouseUp(b, "LeftButton")
    assert F.plan.rows[_row(ns, COPPER)].n == 6


def test_a_big_loop_is_shortened_in_the_background_planning_the_loop_on_the_bar():
    lua, ns = _game()
    N, R = ns.Nav, ns.Router
    R.SYNC_WALKS = False
    N.LOOP_BACKGROUND_MIN = 10
    _pool(lua, ns, veins=40, herbs=0)
    ns.Farm.StartPlan()
    assert N.LoopPlanning() and N.loop
    first = N.stops[1]
    assert _bar(lua, ns)[0] == "Planning the loop..."
    for _ in range(400):
        ns.GPS.PumpSearches()
        _tick(lua, ns, 1 / 60)
        if not N.LoopPlanning():
            break
    assert not N.LoopPlanning()
    assert N.NodeKey(N.stops[1]) == N.NodeKey(first)  # (the stop it was going to, still first)
    pts = [(d.x, d.y) for d in N.stops.values()]

    def length(p):
        return sum(math.dist(p[i], p[(i + 1) % len(p)]) for i in range(len(p)))
    nodes = lua.eval("function(st) local o = {} for i, d in ipairs(st) do o[i] = d end return o end")(N.stops)
    greedy = N.LoopGreedy(nodes, first.x, first.y)
    gpts = [pts[greedy[k] - 1] for k in range(1, len(pts) + 1)]
    assert length(pts) <= length(gpts) + 1e-6
    assert not _bar(lua, ns)[0].startswith("Planning")


def _zone_of(lua, ns, n_nodes, spacing):
    """`n_nodes` more nodes in the start's zone, five kinds, about `spacing` yd apart (a sunflower round it)."""
    x, y, level = ns.Tutorial.Here()
    zat, add = _zone_at(lua), _add(lua)
    z0 = zat(level, x, y)
    kinds = [("Copper Vein", "ore"), ("Peacebloom", "herb"), ("Silverleaf", "herb"), ("Earthroot", "herb"),
             ("Tin Vein", "ore")]
    c = spacing / math.sqrt(math.pi)
    k = n = 0
    while n < n_nodes and k < 4 * n_nodes:
        r, a = c * math.sqrt(k + 1), k * 2.399963
        px, py = x + r * math.cos(a), y + r * math.sin(a)
        if zat(level, px, py) == z0 and add(level, px, py, *kinds[k % 5]):
            n += 1
        k += 1
    _tick(lua, ns)
    return n


def test_a_whole_zones_loop_stays_in_the_frame_budget():
    """Frame budget (Kooki3z: "huge stutter when starting a large farming route", then "yes raise the cap for all nodes
    in the zone"): the biggest zone's herbs and ore, Arathi Highlands' ~1,500 spawns about 57 yd apart, every item on
    All, the game's way of routing (searches and the loop's ordering in the background). The right-click, the Start
    Farming click, every frame while the loop is planned (its background slices counted too) and while walking it are
    each under FRAME_INSTRUCTIONS Lua instructions (counted, not timed: the same on a busy CI runner; about 10 ms here)."""
    FRAME_INSTRUCTIONS = 1_600_000
    INSTRUCTIONS_PER_MS = 60_000  # (the slices' clock: counted, see below; about the hooked harness's own rate)
    lua, ns, want = _start_zone()
    n = _zone_of(lua, ns, 1500, 57) + len(want)
    assert n >= 1000
    R, N = ns.Router, ns.Nav
    R.SYNC_WALKS, R.WARM = False, True
    x, y, level = ns.Tutorial.Here()
    # (a route first: the router's own first-route warm-up isn't the farming loop's)
    N.SetStops(lua.eval(f"{{ {{ x = {x + 300}, y = {y + 200}, cont = {level}, name = 'A' }} }}"))
    for _ in range(60):
        _tick(lua, ns, 1 / 60)
        ns.GPS.PumpSearches()
    N.Clear()
    _tick(lua, ns)
    # (the count's hook is the thread's own: every background job (a coroutine) sets it in itself too. The clock the
    # slices are cut by (debugprofilestop) runs on the same count, INSTRUCTIONS_PER_MS a millisecond, not the wall's:
    # how many frames the loop takes to plan is the same on a busy PC or CI runner as on an idle one. On the wall
    # clock it took ~1,850 of the 2,000 frames allowed and went over under load)
    lua.execute(f"""
    AGPS_IC = 0 AGPS_VMS = 0
    AGPS_ICH = function() AGPS_IC = AGPS_IC + 100 AGPS_VMS = AGPS_VMS + 100 / {INSTRUCTIONS_PER_MS} end
    debugprofilestop = function() return AGPS_VMS end
    local create = coroutine.create
    coroutine.create = function(f)
      return create(function(...) debug.sethook(AGPS_ICH, '', 100) return f(...) end)
    end
    """)

    def counted(fn):
        lua.execute("AGPS_IC = 0 debug.sethook(AGPS_ICH, '', 100)")
        try:
            fn()
        finally:
            lua.execute("debug.sethook()")
        return lua.eval("AGPS_IC")

    def frame():
        _tick(lua, ns, 1 / 60)
        ns.GPS.PumpSearches()
    costs = {"right-click": counted(ns.GPS.FarmWholeZone)}
    assert _window(ns)
    costs["Start Farming"] = counted(ns.Farm.StartPlan)
    n -= N.loopAvoided  # (those within the other faction's guards' reach: left out, Nav's N.FarmNodesAllowed)
    assert N.loop and len(N.stops) == n and N.LoopPlanning()
    assert _bar(lua, ns)[0] == "Planning the loop..."
    worst, frames = 0, 0
    while N.LoopPlanning() and frames < 2000:
        worst, frames = max(worst, counted(frame)), frames + 1
    assert not N.LoopPlanning() and len(N.stops) == n, frames
    costs["worst frame planning"] = worst
    # walking it: toward the next stop at 60 yd/s, a few stops reached
    first, worst = N.stops[1], 0
    for _ in range(300):
        d = N.dest
        px, py = lua.eval("AGPS_POS[1]"), lua.eval("AGPS_POS[2]")
        step = min(math.dist((px, py), (d.x, d.y)), 1.0)
        if step > 0:
            ux, uy = (d.x - px) / math.dist((px, py), (d.x, d.y)), (d.y - py) / math.dist((px, py), (d.x, d.y))
            lua.execute(f"AGPS_POS[1] = {px + ux * step}; AGPS_POS[2] = {py + uy * step}")
        worst = max(worst, counted(frame))
    assert N.stops[1] != first and len(N.stops) == n
    costs["worst frame walking"] = worst
    assert all(c < FRAME_INSTRUCTIONS for c in costs.values()), costs
    # (the whole loop drawn once, its far legs straight; its stops' pins the next few only)
    st = ns.GPS.LoopLegsState()
    assert st.legs >= n - 10 and st.lines <= ns.GPS.LOOP_LEGS_MAX
    assert len([b for b in ns.GPS.stopPins.values() if b._shown and b.stopIndex]) <= ns.GPS.LOOP_PINS


def _label(ns, w, key):
    b = w.rows[_row(ns, key)]
    return str(b.label.GetText(b.label))


def test_a_rows_label_says_nodes_and_a_count_its_laps():
    """Kooki3z 2026-12-10, "Iron Ore (6)" set to 50: "why can I set a number higher than the ore available to farm?" The
    gray number is the item's nodes ("6 nodes"); with a count, about how many laps it takes: what's missing over the
    nodes times what a node gives (1 till learned), the loop going round again as they respawn."""
    lua, ns = _game()
    w = _pool(lua, ns, veins=6, herbs=1)
    F = ns.Farm
    assert _label(ns, w, COPPER).endswith("|cff9d9d9d(6 nodes)|r") and "lap" not in _label(ns, w, COPPER)
    assert _label(ns, w, PEACE).endswith("|cff9d9d9d(1 node)|r")
    F.SetCount(_row(ns, COPPER), "50")
    assert _label(ns, w, COPPER).endswith("|cff9d9d9d(6 nodes)|r  |cff9d9d9dabout 9 laps|r")  # (50 / 6)
    lua.execute(f"AGPS_BAGS[{COPPER}] = 20")
    F.SetCount(_row(ns, COPPER), "50")
    assert _label(ns, w, COPPER).endswith("about 9 laps|r")  # (the bags don't count, 2026-12-11: still 50 / 6)
    ns.db.farmYields = lua.table_from({COPPER: lua.table_from({"n": 5, "items": 15})})  # (3 a node, learned)
    F.SetCount(_row(ns, COPPER), "50")
    assert _label(ns, w, COPPER).endswith("about 3 laps|r")  # (50 / 18)
    F.SetCount(_row(ns, COPPER), "18")
    assert _label(ns, w, COPPER).endswith("about 1 lap|r")
    F.SetCount(_row(ns, COPPER), "")
    assert "lap" not in _label(ns, w, COPPER)


def test_the_window_title_says_the_zone():
    """Kooki3z 2026-12-10: "Farming targets - The Barrens": the zone the nodes are in, its name from the game (C_Map);
    across zones the one with the most nodes; none known: the plain title; a long name cut with "..."."""
    lua, ns = _game()
    F, R = ns.Farm, ns.Router
    x, y, level = ns.Tutorial.Here()
    z = R.ZoneAt(level, x, y)
    name = str(lua.eval(f"C_Map.GetMapInfo({z}).name"))
    _pool(lua, ns)
    assert str(F.PlanTitle(F.plan.pool)) == f"Farming targets - {name}"
    lua.globals().AGPS_TITLES = lua.table()
    lua.execute("local w = AGPS_NS.Farm.TargetWindow() local f = w.SetWindowTitle "
                "w.SetWindowTitle = function(self, t) table.insert(AGPS_TITLES, t) if f then f(self, t) end end")
    F.ShowPlan(lua.table_from({"pool": F.plan.pool}))
    assert str(lua.eval("AGPS_TITLES[#AGPS_TITLES]")) == f"Farming targets - {name}"
    # (a drawn area across zones: the zone of the most; no zone known: plain)
    far = next((x + dx, y + dy) for step in range(2, 80)
               for dx, dy in ((step * 100, 0), (-step * 100, 0), (0, step * 100), (0, -step * 100))
               if R.ZoneAt(level, x + dx, y + dy) not in (0, z))
    z2 = R.ZoneAt(level, *far)
    name2 = str(lua.eval(f"C_Map.GetMapInfo({z2}).name"))
    mixed = lua.eval("{" + ", ".join([f"{{ x = {x}, y = {y}, cont = {level}, name = 'Copper Vein' }}"] +
                                     [f"{{ x = {far[0]}, y = {far[1]}, cont = {level}, name = 'Copper Vein' }}"] * 2) + "}")
    assert str(F.PlanTitle(mixed)) == f"Farming targets - {name2}"
    assert str(F.PlanTitle(lua.eval("{ { x = 0, y = 0, cont = 999, name = 'Copper Vein' } }"))) == "Farming targets"
    lua.execute(f"AGPS_NS.Maps[{z}].name = 'The Extraordinarily Long Zone Name Here'")
    t = str(F.PlanTitle(F.plan.pool))
    assert t == "Farming targets - The Extraordinarily Lon..." and len(t) - len("Farming targets - ") == F.TITLE_ZONE_CHARS + 2


def test_the_new_strings_are_in_every_language():
    from azerothgps.paths import ADDON_DIR
    loc = ADDON_DIR / "Locales"
    keys = ["Farming targets", "Start Farming", "Set Targets", "Farm done: %s", "Farm done: %s.\\nEnd the farming route?",
            "Nothing to farm: every item is unchecked.",
            "Planning the loop...", "%s %d / %d", "|cff9d9d9dThen %d more stops round the loop (not routed yet)|r", "End Route", "Keep Going", "Item %d",
            "Click: set how many nodes or items to farm.",
            "Each node gives a few ore or herbs, and the loop goes round again as nodes respawn. All farms every node; a "
            "number ends the route when you have that many.", "1 node", "%d nodes", "about 1 lap", "about %d laps",
            "Farming targets - %s"]
    for code in ("deDE", "esES", "esMX", "frFR", "itIT", "koKR", "ptBR", "ruRU", "zhCN", "zhTW"):
        text = (loc / f"{code}.lua").read_text(encoding="utf-8")
        for s in keys:
            assert f'L["{s}"] = "' in text, (code, s)
