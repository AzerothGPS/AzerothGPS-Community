"""Map icons that would cover each other (item 253, Kooki3z 2026-12-09). IconSpread.lua over the icons DrawPois placed:
the same place twice drawn once; a few (2 to SPREAD_MAX) touching at town zoom spread apart round their spots; any other
group stacked into one icon with its count in the corner (its tooltip names the rest, a click zooms in), and further out
than town zoom grouped by ZONE_LINK times the icon's size, so a zone never shows a field of caves. Flight masters,
docks and stops never move. Only where they're drawn: their world spot, a double-click's stop and routes keep the true
one.

Two halves: IconSpread.Layout alone (made-up icons, a Lua 5.1 with only that file), and the whole addon (gameharness)
over Elwynn with every city place revealed, as in Kooki3z's screenshot, and over the Plaguelands."""

import math
import random
from pathlib import Path

import pytest

lupa = pytest.importorskip("lupa.lua51")

ADDON = Path(__file__).resolve().parents[2] / "addon" / "AzerothGPS"
SPOT = (-9250, 250)  # (Elwynn, between Stormwind's gate and Goldshire)
TOWN, ZONE = 300, 2500  # (yards to the view's edge: town zoom, a zone's)


@pytest.fixture(scope="module")
def spread():
    lua = lupa.LuaRuntime()
    ns = lua.table()
    load = lua.eval("function(src, ns) return assert(loadstring(src, '@IconSpread.lua'))('AzerothGPS', ns) end")
    load((ADDON / "IconSpread.lua").read_text(encoding="utf-8"), ns)
    return lua, ns.IconSpread


def _layout(lua, S, icons, zoom=TOWN):
    """icons: [(x, y, size, kind, name, fixed)] -> (items as dicts, stacks as dicts)"""
    items = lua.table()
    for i, (x, y, w, kind, name, fixed) in enumerate(icons, 1):
        items[i] = lua.table_from({"x": x, "y": y, "w": w, "h": w, "kind": kind, "name": name, "wx": x * 3,
                                   "wy": y * 3, "fixed": fixed})
    stacks = S.Layout(items, zoom)
    out = [dict(sx=it.sx, sy=it.sy, x=it.x, y=it.y, w=it.w, h=it.h, hidden=bool(it.hidden), dup=bool(it.dup),
                name=it.name, kind=it.kind, fixed=bool(it.fixed),
                stack=sorted(o.name for o in it.stack.values()) if it.stack else None) for it in items.values()]
    st = [dict(name=t.name, kind=t.kind, n=len(t.stack) + 1, x=t.sx, y=t.sy) for t in stacks.values()]
    return out, st


def _overlaps(rects):
    n = 0
    for i in range(len(rects)):
        for j in range(i + 1, len(rects)):
            a, b = rects[i], rects[j]
            if abs(a[0] - b[0]) < (a[2] + b[2]) / 2 - 1e-9 and abs(a[1] - b[1]) < (a[3] + b[3]) / 2 - 1e-9:
                n += 1
    return n


def _shown_rects(items, fixed=True):
    return [(it["sx"], it["sy"], it["w"], it["h"]) for it in items if not it["hidden"] and (fixed or not it["fixed"])]


def _crowd(n, spread_units, seed=253, x0=0.0, y0=0.0, size=20, kind=4, name="Place"):
    rnd = random.Random(seed)
    return [(x0 + rnd.uniform(-spread_units, spread_units), y0 + rnd.uniform(-spread_units, spread_units), size, kind,
             f"{name} {k:02d}", False) for k in range(n)]


def _assert_near(S, items):
    """no icon drawn further than MAX_MOVE of its steps from its true spot"""
    for it in items:
        if not it["hidden"]:
            step = it["w"] + S.GAP
            assert math.hypot(it["sx"] - it["x"], it["sy"] - it["y"]) <= S.MAX_MOVE * step + 1e-6, it["name"]


def _assert_counted(items, stacks):
    """every icon not drawn is in exactly one stack, or the same place drawn once already"""
    hidden = sorted(it["name"] for it in items if it["hidden"] and not it["dup"])
    stacked = sorted(n for it in items if it["stack"] for n in it["stack"])
    assert stacked == hidden
    assert all(not it["hidden"] for it in items if it["stack"])


def test_a_few_touching_at_town_zoom_spread_apart(spread):
    lua, S = spread
    icons = [(0, 0, 20, 4, "Trainer", False), (6, 3, 20, 4, "Vendor", False), (-4, 5, 20, 4, "Inn", False)]
    items, stacks = _layout(lua, S, icons)
    assert not stacks and not any(it["hidden"] for it in items)
    assert _overlaps(_shown_rects(items)) == 0
    assert S.moved >= 2
    _assert_near(S, items)


def test_a_crowd_or_a_zone_view_stacks_with_the_count_and_names(spread):
    """Five or more touching at town zoom, or any few further out: one icon, the most important kind's, its count the
    group's, its tooltip list the others."""
    lua, S = spread
    icons = [(0, 0, 20, 11, "Cave A", False), (4, 2, 20, 11, "Cave B", False), (-3, 4, 20, 6, "The Deadmines", False),
             (5, -5, 20, 4, "Quest giver", False), (2, 7, 20, 11, "Cave C", False)]
    for zoom in (TOWN, ZONE):
        items, stacks = _layout(lua, S, icons, zoom)
        assert len(stacks) == 1
        assert stacks[0]["name"] == "The Deadmines" and stacks[0]["n"] == 5  # (the dungeon before marks and caves)
        lead = next(it for it in items if it["stack"])
        assert lead["stack"] == sorted(["Cave A", "Cave B", "Cave C", "Quest giver"])
        assert (lead["sx"], lead["sy"]) == (lead["x"], lead["y"])  # (on its own spot: no dot)
        _assert_counted(items, stacks)
    # (only a few, but a zone's zoom: stacked too)
    items, stacks = _layout(lua, S, icons[:2], ZONE)
    assert len(stacks) == 1 and stacks[0]["n"] == 2 and S.moved == 0


def test_a_zone_view_shows_at_most_one_icon_in_three_icon_widths(spread):
    """Kooki3z's video: zoomed out to a zone, caves over the whole land. A zone's worth of caves scattered: no two drawn
    within ZONE_LINK times their size of each other, and only a handful of them."""
    lua, S = spread
    icons = _crowd(150, 200, seed=11, kind=11, name="Cave", size=14)
    items, stacks = _layout(lua, S, icons, ZONE)
    shown = [it for it in items if not it["hidden"]]
    for i, a in enumerate(shown):
        for b in shown[i + 1:]:
            reach = S.ZONE_LINK * (a["w"] + b["w"]) / 2
            assert abs(a["x"] - b["x"]) >= reach or abs(a["y"] - b["y"]) >= reach, (a["name"], b["name"])
    assert len(shown) <= 60 and stacks
    assert S.moved == 0
    _assert_counted(items, stacks)


def test_zoomed_in_the_stack_comes_apart(spread):
    lua, S = spread
    icons = _crowd(8, 12, size=16)
    items, stacks = _layout(lua, S, icons, ZONE)
    assert len(stacks) == 1 and stacks[0]["n"] == 8
    # (zoomed in 10 times: the spots 10 times further apart, the icons the same size)
    apart = [(x * 10, y * 10, w, k, n, f) for x, y, w, k, n, f in icons]
    items, stacks = _layout(lua, S, apart, TOWN / 10)
    assert not stacks and not any(it["hidden"] for it in items)
    if _overlaps([(it["x"], it["y"], it["w"], it["h"]) for it in items]) == 0:
        assert all((it["sx"], it["sy"]) == (it["x"], it["y"]) for it in items)
    assert _overlaps(_shown_rects(items)) == 0


def test_flight_masters_and_stops_never_move_or_stack(spread):
    lua, S = spread
    icons = [(0, 0, 20, 1, "Flight master", True), (3, 3, 20, 10, "Dock", True)] + _crowd(10, 6)
    for zoom in (TOWN, ZONE):
        items, stacks = _layout(lua, S, icons, zoom)
        for it in items:
            if it["fixed"]:
                assert (it["sx"], it["sy"]) == (it["x"], it["y"]) and not it["hidden"] and not it["stack"]
        assert all(n.startswith("Place") for it in items if it["stack"] for n in it["stack"])
        assert _overlaps(_shown_rects(items, fixed=False)) == 0


def test_the_layout_is_stable_across_a_small_pan_and_any_input_order(spread):
    lua, S = spread
    icons = _crowd(30, 60) + [(200, 0, 20, 4, "A", False), (206, 4, 20, 4, "B", False)]
    for zoom in (TOWN, ZONE):
        items, _ = _layout(lua, S, icons, zoom)
        base = {it["name"]: (it["sx"] - it["x"], it["sy"] - it["y"], it["hidden"], tuple(it["stack"] or ()))
                for it in items}
        for dx, dy in ((7.3, -4.1), (-13.0, 22.5), (0.5, 0.25)):
            moved = [(x + dx, y + dy, w, k, n, f) for x, y, w, k, n, f in icons]
            random.Random(int(dx * 10)).shuffle(moved)
            items2, _ = _layout(lua, S, moved, zoom)
            for it in items2:
                ox, oy, hid, st = base[it["name"]]
                assert abs((it["sx"] - it["x"]) - ox) < 1e-6 and abs((it["sy"] - it["y"]) - oy) < 1e-6, it["name"]
                assert (hid, st) == (it["hidden"], tuple(it["stack"] or ())), it["name"]


def test_the_same_place_twice_is_drawn_once(spread):
    """One kind and name within SAME_YD (the client's Plaguewood Tower, 7 copies at one spot): one icon, at any zoom,
    the others in no stack; far apart (a cave's two mines of one name), both drawn."""
    lua, S = spread
    for zoom in (30, TOWN, ZONE):
        icons = [(k * 0.5, k * 0.25, 20, 2, "Plaguewood Tower", False) for k in range(7)] + \
            [(200, 0, 20, 11, "Echo Ridge Mine", False)]
        items, stacks = _layout(lua, S, icons, zoom)
        shown = [it for it in items if not it["hidden"]]
        assert sorted(it["name"] for it in shown) == ["Echo Ridge Mine", "Plaguewood Tower"]
        assert not stacks and S.moved == 0 and S.dups == 6
    items, _ = _layout(lua, S, [(0, 0, 20, 11, "Echo Ridge Mine", False), (30, 0, 20, 11, "Echo Ridge Mine", False)])
    assert not any(it["hidden"] for it in items)  # (90 yd apart: two ways in)


def test_the_cost_of_a_layout_stays_bounded(spread):
    """A capital's worth (120 icons in a 100-unit square) and a whole continent of scattered ones: the checks grow
    with the icons, not their square."""
    lua, S = spread
    import time
    for zoom in (TOWN, ZONE):
        for icons in (_crowd(120, 50), _crowd(400, 600, seed=7) + _crowd(60, 20, seed=8)):
            t0 = time.perf_counter()
            _layout(lua, S, icons, zoom)
            ms = (time.perf_counter() - t0) * 1000
            assert S.checks <= 60 * len(icons), (len(icons), S.checks)
            assert ms < 250, ms  # (Lua 5.1 here, LuaJIT-less; a few ms in the game)


# ---------------------------------------------------------------------------------------------------------------------
# the whole addon over Elwynn


@pytest.fixture(scope="module")
def elwynn():
    from azerothgps.gameharness import start
    lua, ns = start()
    G, st = ns.GPS, ns.settings.gps
    st.iconStack = True  # (Map Layers > Icon stack: off by default)
    ns.Nav.FUN = False
    ns.CharDB().faction = "Alliance"
    lua.execute('UnitFactionGroup = function() return "Alliance", "Alliance" end')
    lua.execute(f"AGPS_MAP = 1429; AGPS_POS[1], AGPS_POS[2], AGPS_POS[3] = {SPOT[0]}, {SPOT[1]}, 0; AGPS_T = AGPS_T + 10")
    lua.execute("""
      local db = AGPS_NS.db
      db.cityRevealed = db.cityRevealed or {}
      for ui in pairs(AGPS_NS.CityPlaces or {}) do db.cityRevealed[ui] = true end
      for ui in pairs(AGPS_NS.TownPlaces or {}) do db.cityRevealed[ui] = true end
      AGPS_NS.Layers.version = AGPS_NS.Layers.version + 1
    """)
    ns.Nav.Clear()
    G.Follow()
    return lua, ns


def _draw(lua, ns, zoom, on=True):
    G = ns.GPS
    ns.IconSpread.on = on
    ns.settings.gps.zoom = zoom
    G.laidIcons = None  # (gathered and placed afresh)
    G.Follow()  # (on the player: a double-click's stop leaves the view where it was)
    for _ in range(2):
        lua.execute("AGPS_T = AGPS_T + 6")
        G.Redraw()
        G.Update()
    return [b for b in G.poiButtons.values() if b._shown]


def _rects(buttons):
    return [(b._pt[4], b._pt[5], b.spreadW, b.spreadH) for b in buttons]


def _free_rects(buttons):
    """the drawn icons that may move or stack (not flight masters, docks, stops: those stay, as on main)"""
    S_MOV = {2, 4, 6, 7, 11, 12, 16}
    return [(b._pt[4], b._pt[5], b.spreadW, b.spreadH) for b in buttons
            if b.kind in S_MOV and b.stopOf is None and b.dock is None]


def _stacked(ns):
    return [b for b in ns.GPS.poiButtons.values() if b._shown and b.spreadStack]


def _assert_drawn_or_counted(ns, before, after):
    """no icon added or lost: each drawn, in one stack's count, or the same place drawn once already"""
    hidden = [b for b in ns.GPS.poiButtons.values() if b.spreadHidden]
    assert len(after) + len(hidden) == len(before)
    stacks = _stacked(ns)
    assert sum(len(b.spreadStack) for b in stacks) == sum(1 for b in hidden if not b.spreadDup)
    for b in stacks:
        assert b.spreadCount._shown and str(b.spreadCount._text) == str(len(b.spreadStack) + 1)
    for b in after:
        if not b.spreadStack:
            assert not (b.spreadCount and b.spreadCount._shown)


def test_elwynn_zoomed_out_stacks_and_nothing_overlaps(elwynn):
    lua, ns = elwynn
    before = _draw(lua, ns, 700, on=False)
    spots = {(b.kind, b.name, b.wx, b.wy): (b.spreadX, b.spreadY) for b in before}
    assert len(before) >= 40 and _overlaps(_rects(before)) > 30
    after = _draw(lua, ns, 700)
    assert _overlaps(_free_rects(after)) == 0
    assert len(after) <= len(before) / 2 and _stacked(ns)
    _assert_drawn_or_counted(ns, before, after)
    # (out past town zoom nothing is spread: each drawn on its own spot, no dots)
    assert not any(b.spreadMoved for b in after)
    assert not [t for t in ns.IconSpread.dots.values() if t._shown]
    for b in after:
        assert spots[(b.kind, b.name, b.wx, b.wy)] == (b.spreadX, b.spreadY)
        assert abs(b._pt[4] - b.spreadX) <= 1 and abs(b._pt[5] - b.spreadY) <= 1
    assert not any(b.spreadHidden for b in ns.GPS.poiButtons.values() if b.kind in (1, 10))


def test_elwynn_zoomed_in_each_icon_is_on_its_spot(elwynn):
    """Zoomed in on Goldshire: an icon that touches no other at its spot is drawn right on it (the trainers in the inn,
    a few yards apart, still touch each other at the closest zoom, and only they move or stack)."""
    lua, ns = elwynn
    lua.execute("AGPS_POS[1], AGPS_POS[2] = -9464, 62")  # (Goldshire)
    try:
        for zoom in (200, 100):
            shown = _draw(lua, ns, zoom)
            assert shown
            spots = [(b.spreadX, b.spreadY, b.spreadW, b.spreadH) for b in shown]
            assert _overlaps(_free_rects(shown)) == 0
            for i, b in enumerate(shown):
                touches = _overlaps([spots[i]] + spots[:i] + spots[i + 1:]) > _overlaps(spots[:i] + spots[i + 1:])
                if not touches:
                    assert not b.spreadMoved, (zoom, b.name)
                    assert abs(b._pt[4] - b.spreadX) <= 1 and abs(b._pt[5] - b.spreadY) <= 1
    finally:
        lua.execute(f"AGPS_POS[1], AGPS_POS[2] = {SPOT[0]}, {SPOT[1]}")


@pytest.mark.parametrize("zoom", [400, 700])
def test_elwynn_small_pan_keeps_the_clusters(elwynn, zoom):
    lua, ns = elwynn
    G = ns.GPS

    def offsets():
        out = {}
        for b in _draw(lua, ns, zoom):
            # (away from the view's edge: icons culled there change what's near)
            if abs(b.spreadX) < 120 and abs(b.spreadY) < 120:
                out[(b.kind, b.name)] = (round(b._pt[4] - b.spreadX, 6), round(b._pt[5] - b.spreadY, 6),
                                         len(b.spreadStack or ()))
        return out

    a = offsets()
    lua.execute("AGPS_POS[1], AGPS_POS[2] = AGPS_POS[1] + 9, AGPS_POS[2] - 6")
    try:
        b = offsets()
    finally:
        lua.execute(f"AGPS_POS[1], AGPS_POS[2] = {SPOT[0]}, {SPOT[1]}")
    common = set(a) & set(b)
    assert len(common) >= 5
    bad = {k: (a[k], b[k]) for k in common
           if abs(a[k][0] - b[k][0]) > 1 or abs(a[k][1] - b[k][1]) > 1 or a[k][2] != b[k][2]}
    assert not bad
    assert G.poiLayer


def _double_click_stop(lua, ns, b):
    """the stop a double-click on `b` makes: (x, y, cont, name)"""
    G = ns.GPS
    n = 0
    while G.PendingStop(n + 1):
        n += 1
    stops = len(ns.Nav.stops)
    b._scripts.OnDoubleClick(b, "LeftButton")
    try:
        d = G.PendingStop(n + 1) or (len(ns.Nav.stops) > stops and ns.Nav.stops[len(ns.Nav.stops)])
        assert d, "no stop from the icon's double-click"
        return round(d.x, 3), round(d.y, 3), d.cont, d.name
    finally:
        while G.PendingStop(1):
            G.RemovePending(1)
        ns.Nav.Clear()


def test_hover_and_double_click_act_on_the_moved_icon_with_its_true_spot(elwynn):
    lua, ns = elwynn
    shown = _draw(lua, ns, 400)
    b = next(b for b in shown if b.spreadMoved and b.kind == 4)
    key = (b.kind, b.name, b.wx, b.wy)
    assert math.hypot(b._pt[4] - b.spreadX, b._pt[5] - b.spreadY) > 1  # (drawn off its spot)
    b._scripts.OnEnter(b)
    tip = lua.eval("GameTooltip")
    assert lua.globals().rawequal(tip.GetOwner(tip), b)
    moved = _double_click_stop(lua, ns, b)
    # (the same icon with nothing spread: the same stop, on its true spot)
    same = next(x for x in _draw(lua, ns, 400, on=False) if (x.kind, x.name, x.wx, x.wy) == key)
    assert not same.spreadMoved
    assert _double_click_stop(lua, ns, same) == moved


def test_a_crowd_of_pins_stacks_with_its_count_names_and_a_zoom_in_click(elwynn):
    lua, ns = elwynn
    G, st, S = ns.GPS, ns.settings.gps, ns.IconSpread
    st.showCustomPins = True
    lua.execute(f"""
      AGPS_SPREAD_PINS = {{}}
      local own = AGPS_NS.Pins.Own()
      for k = 1, 60 do
        local p = {{ level = 0, x = {SPOT[0] + 20}, y = {SPOT[1] - 20}, icon = "INV_Misc_Herb_07",
          name = string.format("Crowd pin %02d", k), time = 1000 + k }}
        own[#own + 1] = p
        AGPS_SPREAD_PINS[#AGPS_SPREAD_PINS + 1] = p
      end
    """)
    try:
        shown = _draw(lua, ns, 300)
        pins = [b for b in shown if str(b.name).startswith("Crowd pin")]
        assert len(pins) == 1  # (one icon: the pins' own, on their spot)
        b = pins[0]
        assert not b.spreadMoved and str(b.spreadCount._text) == "60"
        names = [str(o.name) for o in b.spreadStack.values()]
        assert sorted(names) == sorted(f"Crowd pin {k:02d}" for k in range(1, 61) if f"Crowd pin {k:02d}" != b.name)
        assert not [t for t in S.dots.values() if t._shown and (t._pt[4], t._pt[5]) == (b.spreadX, b.spreadY)]
        lua.execute("AGPS_TIP = {}; AGPS_OLD_ADD = GameTooltip.AddLine; "
                    "GameTooltip.AddLine = function(t, text) AGPS_TIP[#AGPS_TIP + 1] = tostring(text) end")
        try:
            b._scripts.OnEnter(b)
        finally:
            lua.execute("GameTooltip.AddLine = AGPS_OLD_ADD")
        tip = lua.eval("GameTooltip")
        assert lua.globals().rawequal(tip.GetOwner(tip), b)
        lines = list(lua.eval("AGPS_TIP").values())
        # (the others named, at most TIP_NAMES, then how many more; then the click)
        assert "59 more here" in lines and "44 more not shown" in lines and "Click: zoom in here" in lines
        assert sum(1 for x in lines if x.startswith("Crowd pin")) == S.TIP_NAMES
        lua.execute("AGPS_WHEEL = nil; AGPS_OLD_WHEEL = AGPS_NS.GPS.WheelAt; "
                    "AGPS_NS.GPS.WheelAt = function(f, dx, dy) AGPS_WHEEL = { f, dx, dy } end")
        try:
            b._scripts.OnClick(b, "LeftButton")
        finally:
            lua.execute("AGPS_NS.GPS.WheelAt = AGPS_OLD_WHEEL")
        f, dx, dy = lua.eval("AGPS_WHEEL[1]"), lua.eval("AGPS_WHEEL[2]"), lua.eval("AGPS_WHEEL[3]")
        assert f < 1  # (in)
        assert abs(dx - b.spreadX) < 1e-6 and abs(dy - b.spreadY) < 1e-6  # (on the stack's spot)
        # (zoomed all the way in: still one spot, still one stack; the stack never spreads past SPREAD_MAX)
        shown = _draw(lua, ns, 30)
        assert len([x for x in shown if str(x.name).startswith("Crowd pin")]) == 1
    finally:
        lua.execute("""
          local own = AGPS_NS.Pins.Own()
          for i = #own, 1, -1 do
            for _, p in ipairs(AGPS_SPREAD_PINS) do if own[i] == p then table.remove(own, i) break end end
          end
        """)
        _draw(lua, ns, 700)


def test_a_town_comes_apart_as_you_zoom_in(elwynn):
    """Goldshire: a stack zoomed out, its icons each drawn (spread or on their spots) zoomed in."""
    lua, ns = elwynn
    lua.execute("AGPS_POS[1], AGPS_POS[2] = -9464, 62")  # (Goldshire)
    try:
        _draw(lua, ns, 1000)
        stacks = _stacked(ns)
        assert stacks
        big = min(stacks, key=lambda b: math.hypot(b.spreadX, b.spreadY))  # (Goldshire's own, in the middle)
        group = {str(big.name)} | {str(o.name) for o in big.spreadStack.values()}
        assert len(group) >= 3
        near = _draw(lua, ns, 300)
        drawn = [b for b in near if str(b.name) in group]
        assert len(drawn) >= 2, len(drawn)  # (apart: more than one of them drawn)
        assert _overlaps(_free_rects(near)) == 0
    finally:
        lua.execute(f"AGPS_POS[1], AGPS_POS[2] = {SPOT[0]}, {SPOT[1]}")


def test_the_stormwind_cluster_redraw_cost_stays_bounded(elwynn):
    """Zoomed out to 1,000 yd over Stormwind's gate and Goldshire (about 60 icons, half of them in crowds): the layout's
    rect checks a few dozen an icon, and it runs with the icons' gather only, never on a redraw that keeps them."""
    lua, ns = elwynn
    G = ns.GPS
    S = ns.IconSpread
    before = _draw(lua, ns, 1000, on=False)
    assert len(before) >= 50
    _draw(lua, ns, 1000)
    assert S.checks <= 40 * len(before), S.checks
    calls = lua.eval("{ n = 0 }")
    lua.globals().AGPS_SPREAD_CALLS = calls
    lua.execute("AGPS_OLD_APPLY = AGPS_NS.IconSpread.Apply; AGPS_NS.IconSpread.Apply = function(...) "
                "AGPS_SPREAD_CALLS.n = AGPS_SPREAD_CALLS.n + 1 return AGPS_OLD_APPLY(...) end")
    try:
        for _ in range(10):  # (frames with the view still: the icons kept, no layout)
            lua.execute("AGPS_T = AGPS_T + 0.04")
            G.Update()
        assert calls.n == 0
    finally:
        lua.execute("AGPS_NS.IconSpread.Apply = AGPS_OLD_APPLY")


@pytest.mark.parametrize("mode", ["worldmap", "square"])
def test_both_maps_and_the_minimap_square_stack_too(mode):
    """The GPS map in the game's world map (useWorldMap) and as the minimap square: the same icons, the same stacks
    (DrawPois is theirs too)."""
    from azerothgps.gameharness import start
    from test_world_map_host import SETUP
    lua, ns = start()
    G, st = ns.GPS, ns.settings.gps
    ns.Nav.FUN = False
    ns.CharDB().faction = "Alliance"
    lua.execute('UnitFactionGroup = function() return "Alliance", "Alliance" end')
    lua.execute("AGPS_MAP = 1429; AGPS_POS[1], AGPS_POS[2], AGPS_POS[3] = -9464, 62, 0; AGPS_T = AGPS_T + 10")
    lua.execute("""
      local db = AGPS_NS.db
      db.cityRevealed = db.cityRevealed or {}
      for ui in pairs(AGPS_NS.TownPlaces or {}) do db.cityRevealed[ui] = true end
      AGPS_NS.Layers.version = AGPS_NS.Layers.version + 1
    """)
    lua.execute(SETUP)
    st.iconStack = True
    st.shown, st.minimized = True, None
    st.useWorldMap = True
    if mode == "square":
        st.replaceMinimap = True
        G.ApplySettings()
        assert G.MinimapMode()
    else:
        st.replaceMinimap = False
        G.ApplySettings()
        lua.globals().AzerothGPS_ToggleMap()
        assert G.WorldMapHosted()
    G.Follow()
    st.zoom = 700
    for _ in range(3):
        lua.execute("AGPS_T = AGPS_T + 6")
        G.Redraw()
        G.Update()
    shown = [b for b in G.poiButtons.values() if b._shown]
    hidden = [b for b in G.poiButtons.values() if b.spreadHidden]
    spots = [(b.spreadX, b.spreadY, b.spreadW, b.spreadH) for b in shown + hidden]
    assert _overlaps(spots) > 0, "Goldshire's trainers don't overlap here: the check proves nothing"
    assert _overlaps(_free_rects(shown)) == 0
    assert any(b.spreadStack or b.spreadMoved for b in shown)


@pytest.mark.parametrize("spot,zoom", [((-6700, -1200), 3000), ((-6700, -1200), 5000), ((1300, -1500), 2500)])
def test_a_zone_or_continent_view_is_no_field_of_caves(elwynn, spot, zoom):
    """Kooki3z's video (2026-12-09): the Plaguelands and the Eastern Kingdoms over Searing Gorge zoomed out, caves over
    the whole land. The icons gathered are the same as with nothing stacked; the drawn ones that may stack never within
    ZONE_LINK times their size of each other; none moved, no dots; the rest counted in stacks."""
    lua, ns = elwynn
    G, S = ns.GPS, ns.IconSpread
    lua.execute(f"AGPS_POS[1], AGPS_POS[2] = {spot[0]}, {spot[1]}")
    try:
        before = _draw(lua, ns, zoom, on=False)
        keys = sorted((b.kind, str(b.name), b.wx, b.wy) for b in before)
        after = _draw(lua, ns, zoom)
        hidden = [b for b in G.poiButtons.values() if b.spreadHidden]
        assert sorted((b.kind, str(b.name), b.wx, b.wy) for b in after + hidden) == keys  # (no new icon, none twice)
        _assert_drawn_or_counted(ns, before, after)
        free = _free_rects(after)
        for i, a in enumerate(free):
            for c in free[i + 1:]:
                reach = S.ZONE_LINK * (a[2] + c[2]) / 2
                assert abs(a[0] - c[0]) >= reach - 1 or abs(a[1] - c[1]) >= reach - 1
        caves = [b for b in after if b.kind == 11]
        assert len(caves) <= 25, len(caves)
        assert not any(b.spreadMoved for b in after)
        assert not [t for t in S.dots.values() if t._shown]
        shown = _draw(lua, ns, 60)
        assert shown is not None
        assert not [x for x in shown if x.spreadCount and x.spreadCount._shown and not x.spreadStack]
    finally:
        lua.execute(f"AGPS_POS[1], AGPS_POS[2] = {SPOT[0]}, {SPOT[1]}")


def test_plaguewood_tower_is_drawn_once_with_no_dots(elwynn):
    """Kooki3z's video: Plaguewood Tower in the Eastern Plaguelands, one icon with a block of 8 dots round it, zoomed all
    the way in. The client's map POIs had a copy for each of the tower's states (7 at one spot); the data keeps one, and
    the map draws one place once whatever it's given."""
    lua, ns = elwynn
    G, S = ns.GPS, ns.IconSpread
    lua.execute("AGPS_POS[1], AGPS_POS[2] = 2967.5, -3034.4")
    try:
        for zoom in (40, 100, 300, 600, 1500):
            shown = _draw(lua, ns, zoom)
            pw = [b for b in shown if str(b.name) == "Plaguewood Tower"]
            assert len(pw) <= 1, zoom
            if pw and zoom <= 300:
                b = pw[0]
                near = [t for t in S.dots.values()
                        if t._shown and math.hypot(t._pt[4] - b.spreadX, t._pt[5] - b.spreadY) < 3 * b.spreadW]
                assert not near, (zoom, len(near))
        assert len([b for b in _draw(lua, ns, 100) if str(b.name) == "Plaguewood Tower"]) == 1
        # (seven copies put back on the map: still drawn once, none in a stack's count)
        lua.execute("""
          AGPS_PW_OLD = AGPS_NS.Pois[0]
          local list = {}
          for _, p in ipairs(AGPS_PW_OLD) do list[#list + 1] = p end
          for _, p in ipairs(AGPS_PW_OLD) do
            if p[1] == 2 and p[4] == "Plaguewood Tower" then
              for k = 1, 6 do list[#list + 1] = { 2, p[2] + k * 0.3, p[3] - k * 0.2, p[4], p[5], 9000 + k } end
            end
          end
          AGPS_NS.Pois[0] = list
        """)
        try:
            shown = _draw(lua, ns, 100)
            assert len([b for b in shown if str(b.name) == "Plaguewood Tower"]) == 1
            assert not any("Plaguewood Tower" in [str(o.name) for o in b.spreadStack.values()]
                           for b in shown if b.spreadStack)
        finally:
            lua.execute("AGPS_NS.Pois[0] = AGPS_PW_OLD")
    finally:
        lua.execute(f"AGPS_POS[1], AGPS_POS[2] = {SPOT[0]}, {SPOT[1]}")


def test_the_map_pois_data_has_each_place_once():
    """Data/Pois.lua (gen-addon-data's dedupe_area_pois): no map POI twice (one name, one continent, within 30 yd)."""
    import re
    text = (ADDON / "Data" / "Pois.lua").read_text(encoding="utf-8")
    cont, seen, twice = None, {}, []
    for line in text.splitlines():
        m = re.match(r"\s*\[(\d+)\] = \{", line)
        if m:
            cont = int(m.group(1))
        for e in re.finditer(r'\{2,(-?[\d.]+),(-?[\d.]+),"((?:[^"\\]|\\.)*)"', line):
            x, y, name = float(e.group(1)), float(e.group(2)), e.group(3)
            if any(math.hypot(x - a, y - b) <= 30 for a, b in seen.get((cont, name), ())):
                twice.append(name)
            seen.setdefault((cont, name), []).append((x, y))
    assert not twice


def test_gen_addon_data_keeps_one_poi_per_place():
    from azerothgps.addon_data import dedupe_area_pois
    pois = [dict(continent=0, name="Plaguewood Tower", wx=2967.5 + k * 0.2, wy=-3034.4, id=1756 + k) for k in range(7)]
    pois += [dict(continent=0, name="Plaguewood Tower", wx=3500, wy=-3034.4, id=1),
             dict(continent=1, name="Plaguewood Tower", wx=2967.5, wy=-3034.4, id=2)]
    assert [p["id"] for p in dedupe_area_pois(pois)] == [1756, 1, 2]


# ---------------------------------------------------------------------------------------------------------------------
# Map Layers > Icon stack (Kooki3z 2026-12-10: "a toggle option off by default to map layers row called 'Icon stack'")


def test_icon_stack_is_off_by_default_and_in_the_map_layers_flyout():
    from azerothgps.gameharness import start
    lua, ns = start()
    assert ns.DEFAULTS.gps.iconStack is False
    assert not ns.settings.gps.iconStack and not ns.IconSpread.Stacking()
    keys = list(ns.GPS.MENU_FLYOUTS.mapLayers["keys"].values())
    assert "iconStack" in keys
    c = ns.Options.SettingSpec("iconStack")
    assert c and c.page == "Layers" and c.spec.kind == "check"
    assert str(c.spec.label) == "Icon stack"


def test_icon_stack_off_draws_as_main_and_toggling_redraws(elwynn):
    """Off: the same icons on the same spots as with IconSpread not run at all (main), no counts, no dots. Toggled in the
    Map Layers flyout's control (its Options spec, then Options' Apply): the map redrawn at once, stacks in, then out."""
    lua, ns = elwynn
    G, st, S = ns.GPS, ns.settings.gps, ns.IconSpread
    O = ns.Options
    try:
        for zoom in (400, 700, 1000):
            main = _draw(lua, ns, zoom, on=False)
            want = sorted((b.kind, str(b.name), b.wx, b.wy, round(b._pt[4], 3), round(b._pt[5], 3)) for b in main)
            st.iconStack = False
            off = _draw(lua, ns, zoom)
            got = sorted((b.kind, str(b.name), b.wx, b.wy, round(b._pt[4], 3), round(b._pt[5], 3)) for b in off)
            assert got == want, zoom
            assert not any(b.spreadStack or b.spreadMoved or b.spreadHidden for b in G.poiButtons.values())
            assert not [b for b in off if b.spreadCount and b.spreadCount._shown]
            assert not [t for t in S.dots.values() if t._shown]
            st.iconStack = True
        # (the toggle: on at once, then off at once, with no other redraw asked for)
        _draw(lua, ns, 700)
        spec = O.SettingSpec("iconStack").spec
        spec.set(False)
        O.Apply()
        lua.execute("AGPS_T = AGPS_T + 0.05")
        G.Update()
        assert not st.iconStack and not _stacked(ns)
        v = G.drawVersion
        spec.set(True)
        O.Apply()
        assert G.drawVersion > v
        lua.execute("AGPS_T = AGPS_T + 0.05")
        G.Update()
        assert st.iconStack and _stacked(ns)
    finally:
        st.iconStack = True
