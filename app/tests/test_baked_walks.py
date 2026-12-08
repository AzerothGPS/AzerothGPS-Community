"""Baked walks (1.4.10, the ideas page's #9): the trip planner's walks between fixed places (flight masters, docks, the
tram's and teleporters' ends, the dungeons' ways in) routed at build time by the addon's own router (`agps walk-bake`,
walkbake.py) into Data/Walks.lua, and N.Plan weighing them (BakedWalks.lua) by their routed yards reweighted for the
player (the zones too high, the other faction's guards) with no search.

- the bake is the same bake in any order (each walk from the router's caches as new) and renders the same file;
- the shipped bake is fresh: no baked walk passes near routing data changed since (stale(), from the files and
  app/azerothgps/data/walk_inputs.json alone) and it's for the world grid's own bake ids (`wg`, which the addon checks
  too); a change nowhere near a walk keeps it fresh, and a stale one names `agps walk-bake --refresh --write`, which
  `agps watch-roads` (the road watcher's imports) and `agps world-grid bake --write` run themselves;
- N.Plan uses the baked walks (one the bake found no way for keeps its straight line), reweights them for a lower level's zones
  too high with no search, and falls back to its straight lines wherever the player's options aren't the bake's;
- trips planned with the baked walks come out the same or better than with the planner's straight lines."""
import json
import math
import re

import pytest

from azerothgps import walkbake as wb
from azerothgps.paths import ADDON_DIR


def test_the_shipped_bake_is_fresh():
    text = wb.OUT.read_text(encoding="utf-8")
    hd = wb.baked_header(text)
    assert hd["format"] == wb.FORMAT
    # (the world grid's bake ids, as Data/WorldGrid<cont>.lua have them now: the addon reads no bake for another)
    assert {c: hd["wg"].get(c) for c in wb.CONTS} == {c: wb.world_grid_ids().get(c) for c in wb.CONTS}, (
        "Data/Walks.lua was baked for another world grid: `agps world-grid bake --write` bakes the walks too, or run "
        f"`{wb.REFRESH_CMD}`")
    assert wb.stale_message(wb.stale(text)) is None, wb.stale_message(wb.stale(text))


def _manifest_with(monkeypatch, source, cont, key, digest="changed"):
    """MANIFEST as shipped but one key of a source different: as if the data changed there since the bake."""
    man = json.loads(json.dumps(wb.load_manifest()))
    man["sources"].setdefault(source, {}).setdefault(str(cont), {})[key] = digest
    monkeypatch.setattr(wb, "load_manifest", lambda: man)


def test_a_change_reaches_only_the_walks_near_it(monkeypatch):
    # (a road changed by Crossroads' flight master: the walks that could pass there are stale, and only those)
    text = wb.OUT.read_text(encoding="utf-8")
    walks = wb.parse(text)
    nodes = [tuple(float(v) for v in k.split(":")) for k in walks[1]["nodes"]]
    i = min(range(len(nodes)), key=lambda k: math.hypot(nodes[k][0] - -441, nodes[k][1] - -2596))
    x, y = nodes[i]
    _manifest_with(monkeypatch, "roads", 1, wb._cell(x, y))
    st = wb.stale(text)
    assert not st["full"] and st["walks"]
    assert all(c == 1 for c, *_ in st["walks"])
    assert any(w[1] == i or w[2] == i for w in st["walks"])
    assert len(st["walks"]) < len(walks[1]["lines"]) / 2, len(st["walks"])
    msg = wb.stale_message(st)
    assert wb.REFRESH_CMD in msg and "watch-roads" in msg


def test_a_change_near_no_walk_keeps_the_bake_fresh(monkeypatch):
    # (a wall drawn far out at sea, nowhere a walk between fixed places could go: no trap for the PR that ships it)
    _manifest_with(monkeypatch, "roads", 0, wb._cell(-30000, 30000))
    st = wb.stale()
    assert st["changed"] and not st["walks"] and not st["full"]
    assert wb.stale_message(st) is None


def test_a_world_grid_tile_or_terrain_block_changed_is_regional(monkeypatch):
    man = wb.load_manifest()
    tile = next(k for k in man["sources"]["wg"]["1"] if k.startswith("t"))
    _manifest_with(monkeypatch, "wg", 1, tile)
    st = wb.stale()
    assert not st["full"] and set(st["changed"]) == {1}
    block = next(iter(man["sources"]["hpa"]["0"]))
    _manifest_with(monkeypatch, "hpa", 0, block)
    assert not wb.stale()["full"]


def test_a_volunteer_places_change_keeps_the_bake_fresh(monkeypatch):
    # (the daily volunteer review ships Data/VolunteerPlaces.lua: new portals, ways in and flight masters, places only;
    # no baked walk is routed on it, so the bake stays fresh, #1234)
    real = wb._norm
    more = b"-- one more place\n"
    monkeypatch.setattr(wb, "_norm", lambda f: real(f) + (more if f.name == "VolunteerPlaces.lua" else b""))
    assert "VolunteerPlaces.lua" not in wb.OTHER_FILES
    assert wb.stale_message(wb.stale()) is None


def test_other_data_or_a_mismatched_manifest_makes_it_all_stale(monkeypatch):
    real = wb.input_parts()
    monkeypatch.setattr(wb, "input_parts", lambda: dict(real, other="0" * 12))
    st = wb.stale()
    assert set(st["full"]) == set(wb.CONTS)
    assert wb.REFRESH_CMD in wb.stale_message(st)
    monkeypatch.setattr(wb, "input_parts", lambda: real)
    man = dict(wb.load_manifest(), inputs="0" * 16)
    monkeypatch.setattr(wb, "load_manifest", lambda: man)
    st = wb.stale()
    assert set(st["full"]) == set(wb.CONTS) and wb.MANIFEST.name in wb.stale_message(st)


def test_the_bake_reads_back_as_written():
    text = wb.OUT.read_text(encoding="utf-8")
    walks = wb.parse(text)
    assert walks and all(w["lines"] for w in walks.values())
    hd = wb.baked_header(text)
    res = {"places": {str(c): [{"key": k} for k in w["nodes"]] for c, w in walks.items()},
           "lines": {f"{c}:{i}:{j}:{s}": line for c, w in walks.items() for (i, j, s), line in w["lines"].items()},
           "max_yd": hd["max_yd"], "header": {"wg": hd["wg"], "drop": float(re.search(r"drop = ([\d.]+)", text).group(1)),
                                               "tol": float(re.search(r"tol = (-?[\d.]+)", text).group(1)),
                                               "swim": float(re.search(r"swim = ([\d.]+)", text).group(1))}}
    again = wb.render(res, inputs=hd["inputs"])
    body = lambda t: t.split("walks = [[", 1)[1]  # noqa: E731
    assert body(again) == body(text)


def test_a_change_on_the_way_or_near_it_bakes_a_walk_again():
    # (a walk from (0, 0) to (1000, 0) of 1,200 yd: a change on its way, or within NEAR_YD and its own reach of the
    # ellipse a walk no longer can lie in, bakes it again; one far off doesn't)
    a, b = (0.0, 0.0), (1000.0, 0.0)
    assert wb._near_walk(a, b, 1200, [(500.0, 300.0, 0)])
    assert wb._near_walk(a, b, 1200, [(500.0, 400.0, 0)])  # (outside the ellipse, within NEAR_YD of it)
    assert wb._near_walk(a, b, 1200, [(500.0, 550.0, 141)])  # (a square whose corner is within NEAR_YD of it)
    assert not wb._near_walk(a, b, 1200, [(500.0, 900.0, 141), (3000.0, 0.0, 0)])


def test_the_shipped_bake_is_small_and_reads():
    text = wb.OUT.read_text(encoding="utf-8")
    assert len(text.encode()) < 400_000, len(text.encode())  # (the size budget: compact lines, read on first use)
    for cont, nodes, walks in re.findall(r"\[(\d+)\] = \{ nodes = \"([^\"]*)\",\s*walks = \[\[\n(.*?)\]\]", text, re.S):
        n = len(nodes.split(","))
        for line in walks.splitlines():
            m = re.match(r"^(\d+)>(\d+)\|(.*)$", line)
            assert m, line
            assert 1 <= int(m.group(1)) <= n and 1 <= int(m.group(2)) <= n, line
            for part in m.group(3).split("\t"):
                assert re.match(r"^[ABH]\|(x|\d+\|\d+\|\d+\|(\d+:\d+;?)*\|(\d+:\d+;?)*)$", part), line


@pytest.fixture(scope="module")
def baker():
    pytest.importorskip("lupa.lua51")
    return wb._start()


def test_the_bake_is_the_same_in_any_order(baker):
    lua, ns = baker
    walk = lua.eval("AGPS_BAKE.Walk")
    ps = wb.places(lua, ns, 1)
    # (four walks in the Barrens and Durotar, Horde: a flight master to a dock and back, and two others)
    todo = [w for w in wb.walk_list(lua, ns, conts=(1,), max_yd=2500) if w[3] == "H"][:4]
    assert len(todo) == 4
    wb._side(lua, ns, "Horde")

    def run(order):
        out = {}
        for cont, i, j, side in order:
            a, b = ps[i], ps[j]
            out[(i, j)] = str(walk(cont, a["x"], a["y"], a["z"], b["x"], b["y"], b["z"], side))
        return out

    first = run(todo)
    again = run(list(reversed(todo)))
    assert first == again
    assert all(v == "x" or re.match(r"^\d+\|", v) for v in first.values()), first
    res = {"places": {"1": ps}, "lines": {f"1:{i}:{j}:H": v for (i, j), v in first.items()}, "max_yd": 2500,
           "header": wb.header(lua, ns)}
    assert wb.render(res, inputs="t") == wb.render(dict(res, lines=dict(reversed(list(res["lines"].items())))),
                                                   inputs="t")


def _only_baked_places(monkeypatch, walks):
    """wb.places as the shipped bake has them: the data's places whose keys Walks.lua has. The daily volunteer data
    adds places (a portal, a way in) whose walks wait for the next bake (#1235), so refresh's own logic is tested on
    the bake's places, not on whatever the data added since (#1234: 41 more walks to bake)."""
    real = wb.places

    def baked(lua_, ns_, cont):
        have = set(walks[cont]["nodes"]) if cont in walks else set()
        return [p for p in real(lua_, ns_, cont) if p["key"] in have]
    monkeypatch.setattr(wb, "places", baked)
    return baked


def test_refresh_bakes_only_the_stale_walks_and_keeps_the_rest(baker, monkeypatch):
    lua, ns = baker
    text = wb.OUT.read_text(encoding="utf-8")
    walks = wb.parse(text)
    _only_baked_places(monkeypatch, walks)
    (i, j, side), line = next(((k, v) for k, v in sorted(walks[1]["lines"].items()) if v != "x"))
    monkeypatch.setattr(wb, "_start", lambda: (lua, ns))
    monkeypatch.setattr(wb, "stale", lambda text=None: {"full": {}, "walks": [(1, i, j, side)], "changed": {},
                                                         "parts": ["roads"]})
    asked = []
    monkeypatch.setattr(wb, "bake", lambda only, log, started: asked.append(only) or {"lines": {
        f"{c}:{a}:{b}:{s}": "1|0|0|0||" for c, a, b, s in only}})
    res, n = wb.refresh(log=lambda *a: None)
    assert n == 1 and asked == [[(1, i, j, side)]]
    total = sum(len(w["lines"]) for w in walks.values())
    assert len(res["lines"]) == total
    assert res["lines"][f"1:{i}:{j}:{side}"] == "1|0|0|0||"
    k, v = next(iter(walks[0]["lines"].items()))
    assert res["lines"][f"0:{k[0]}:{k[1]}:{k[2]}"] == v  # (the rest as baked)


def test_refresh_bakes_a_new_places_walks_and_keeps_the_others(baker, monkeypatch):
    # (a data volunteer's new way in: the others' indexes move, their walks are kept; only the new place's are baked)
    lua, ns = baker
    text = wb.OUT.read_text(encoding="utf-8")
    walks = wb.parse(text)
    real = _only_baked_places(monkeypatch, walks)
    first = real(lua, ns, 1)[0]

    def with_one_more(lua_, ns_, cont):
        ps = real(lua_, ns_, cont)
        if cont == 1:
            x, y = first["x"] - 300, first["y"]
            ps = sorted(ps + [dict(first, key=wb.key(x, y), x=x, y=y)], key=lambda p: (p["x"], p["y"]))
        return ps
    monkeypatch.setattr(wb, "places", with_one_more)
    monkeypatch.setattr(wb, "_start", lambda: (lua, ns))
    monkeypatch.setattr(wb, "stale", lambda text=None: {"full": {}, "walks": [], "changed": {}, "parts": []})
    asked = []
    monkeypatch.setattr(wb, "bake", lambda only, log, started: asked.append(only) or {"lines": {
        f"{c}:{a}:{b}:{s}": "1|0|0|0||" for c, a, b, s in only}})
    res, n = wb.refresh(log=lambda *a: None)
    new = wb.key(first["x"] - 300, first["y"])
    keys = [p["key"] for p in with_one_more(lua, ns, 1)]
    assert n and all(c == 1 and new in (keys[i], keys[j]) for c, i, j, _ in asked[0])
    assert len(res["lines"]) == sum(len(w["lines"]) for w in walks.values()) + n
    old_keys = walks[1]["nodes"]
    (oi, oj, side), line = next(iter(walks[1]["lines"].items()))
    assert res["lines"][f"1:{keys.index(old_keys[oi])}:{keys.index(old_keys[oj])}:{side}"] == line


# ---------------------------------------------------------------- the planner (no search: N.Plan routes nothing)

@pytest.fixture(scope="module")
def game():
    pytest.importorskip("lupa.lua51")
    from azerothgps.gameharness import start

    lua, ns = start()
    ns.Nav.FUN = False
    ns.settings.gps.worldGrid = True  # (the baked walks hold only with the world grid on, as players have it)
    return lua, ns


def _as(lua, ns, fac, level=60, masters=None):
    from azerothgps import tripsweep as ts

    lua.execute(f"AGPS_LEVEL = {level}; UnitFactionGroup = function() return '{fac}' end")
    ns.CharDB().faction = fac
    known = masters if masters is not None else ts._masters(ns, 1, fac[0]) + ts._masters(ns, 0, fac[0])
    ns.CharDB().taxiNodes = lua.eval("{ [1415] = { nodes = { " + "".join(
        f"{{ nodeID = {m}, known = true }}," for m in known) + " } }, [1414] = { nodes = { " + "".join(
        f"{{ nodeID = {m}, known = true }}," for m in known) + " } } }")
    ns.Teleports.Changed()
    ns.Nav.FlightsChanged()


def _plan(lua, ns, cont, a, b, baked):
    N = ns.Nav
    N.BAKED_WALKS = baked
    try:
        d = lua.eval(f"{{ x = {b[0]}, y = {b[1]}, cont = {cont} }}")
        legs, secs = N.Plan(cont, a[0], a[1], 7, d)
    finally:
        N.BAKED_WALKS = True
    return (secs if secs is not None else math.inf), legs


def _no_search(lua, ns):
    """Router.Route and the world grid's walk counted while a plan is made: N.Plan searches nothing."""
    lua.execute("""
      AGPS_SEARCHES = 0
      local R = AGPS_NS.Router
      if not AGPS_ROUTE0 then AGPS_ROUTE0 = R.Route end
      R.Route = function(...) AGPS_SEARCHES = AGPS_SEARCHES + 1 return AGPS_ROUTE0(...) end
    """)


def test_the_planner_uses_the_baked_walks(game):
    lua, ns = game
    BW, N = ns.BakedWalks, ns.Nav
    _as(lua, ns, "Horde")
    assert BW.Usable(1, None)
    _no_search(lua, ns)
    hits = BW.stats.hits
    # (Orgrimmar's Valley of Strength to the Crossroads: walks between Orgrimmar's flight master, the zeppelin tower and
    # the Crossroads' flight master among the plan's)
    secs, legs = _plan(lua, ns, 1, (1550.8, -4411.4), (-441.8, -2596.1), True)
    assert secs < math.inf
    assert BW.stats.hits > hits
    assert lua.eval("AGPS_SEARCHES") == 0


def test_a_walk_baked_as_no_way_keeps_its_straight_line(game):
    lua, ns = game
    BW, N = ns.BakedWalks, ns.Nav
    _as(lua, ns, "Horde")
    p = BW.Parse(1)
    # (a baked "no way on foot" (a dungeon's way in down a cave, the grid's own gaps): planned by its straight line, as
    # the live planner does, so a trip there still has a route)
    nodes = list(p["keys"].items())
    none = None
    for a, i in nodes:
        row = p.walks[i]
        for j, line in (row.items() if row else ()):
            if BW.Record(line, "H") is False:
                none = (a, [k for k, v in nodes if v == j][0])
                break
        if none:
            break
    if not none:
        pytest.skip("no walk without a way baked for the Horde on Kalimdor")
    a = tuple(float(v) for v in none[0].split(":"))
    b = tuple(float(v) for v in none[1].split(":"))
    before = N.bakedNoWay or 0
    secs, _ = _plan(lua, ns, 1, (a[0] + 5, a[1]), b, True)
    assert (N.bakedNoWay or 0) > before
    assert secs < math.inf


def test_zones_too_high_reweigh_a_baked_walk_with_no_search(game):
    lua, ns = game
    BW, R = ns.BakedWalks, ns.Router
    _as(lua, ns, "Horde")
    p = BW.Parse(1)
    # (a baked walk with yards in a zone that's too high at level 10: its weighed yards that zone's yards LEVEL_FACTOR
    # times, worked out from its shares, no search)
    lua.execute("AGPS_LEVEL = 10")
    red = R.RedZones()
    assert red
    found = None
    for i, row in p.walks.items():
        for j, line in row.items():
            rec = BW.Record(line, "H")
            if rec and rec[3] == 0 and rec[4] == 0:
                z = rec
                shares = {int(z[k]): float(z[k + 1]) for k in range(5, len(z), 2)}
                if any(red[zz] for zz in shares) and not all(red[zz] for zz in shares):
                    found = rec, shares
                    break
        if found:
            break
    assert found
    rec, shares = found
    _no_search(lua, ns)
    full, plain = BW.Yards(rec, 1, None, 0, 0, 0, 0)
    high = sum(y for zz, y in shares.items() if red[zz])
    assert plain == pytest.approx(rec[1] + rec[2])
    assert full == pytest.approx(plain + high * (R.LEVEL_FACTOR - 1))
    # (and the trip's own ends' zones exempt: not counted)
    ex = lua.table()
    for zz in shares:
        ex[zz] = True
    assert BW.Yards(rec, 1, ex, 0, 0, 0, 0)[0] == pytest.approx(plain)
    lua.execute("AGPS_LEVEL = 60")
    assert BW.Yards(rec, 1, None, 0, 0, 0, 0)[0] == pytest.approx(plain)
    assert lua.eval("AGPS_SEARCHES") == 0


def test_options_not_the_bakes_fall_back_to_the_straight_lines(game):
    lua, ns = game
    BW, N, R, P = ns.BakedWalks, ns.Nav, ns.Router, ns.Passability
    _as(lua, ns, "Horde")
    assert BW.Usable(1, None)
    st = ns.settings.gps
    # (Expert jumper, water walking, a no-go area, another Road tolerance, the world grid off, a stop with its swims
    # avoided: none of them the bake's)
    st.expertJumper = True
    assert not BW.Usable(1, None)
    st.expertJumper = False
    P.waterFast = True
    assert not BW.Usable(1, None)
    P.waterFast = None
    lua.execute("AGPS_NS.NoGo = AGPS_NS.NoGo or {}; AGPS_NOGO0 = AGPS_NS.NoGo.AnyOn; "
                "AGPS_NS.NoGo.AnyOn = function(c) return c == 1 end")
    assert not BW.Usable(1, None) and BW.Usable(0, None)
    lua.execute("AGPS_NS.NoGo.AnyOn = AGPS_NOGO0")
    R.roadToleranceOverride = 9
    assert not BW.Usable(1, None)
    R.roadToleranceOverride = None
    assert not BW.Usable(1, lua.eval("{ x = 0, y = 0, cont = 1, avoidSwim = true }"))
    st.worldGrid = False
    assert not BW.Usable(1, None)
    st.worldGrid = True
    # (a bake for another world grid: never read)
    data = BW.Data()
    keep = data.wg[1]
    data.wg[1] = "another"
    assert not BW.Usable(1, None)
    data.wg[1] = keep
    assert BW.Usable(1, None)
    # (not usable: the plan is the straight lines' own)
    st.expertJumper = True
    try:
        off = _plan(lua, ns, 1, (1550.8, -4411.4), (-441.8, -2596.1), False)[0]
        on = _plan(lua, ns, 1, (1550.8, -4411.4), (-441.8, -2596.1), True)[0]
    finally:
        st.expertJumper = False
    assert on == pytest.approx(off)


# ---------------------------------------------------------------- trips: the same or better

@pytest.fixture(scope="module")
def world():
    pytest.importorskip("lupa.lua51")
    import os

    os.environ["AGPS_TEST_WORLD_GRID"] = "1"
    try:
        from azerothgps.gameharness import start

        lua, ns = start()
    finally:
        os.environ.pop("AGPS_TEST_WORLD_GRID", None)
    ns.Nav.FUN = False
    return lua, ns


# (each faction's trips with a ride a walk between fixed places can change: a capital to a town by flight or zeppelin)
TRIPS = [
    ("Horde", 1, (1550.8, -4411.4), (-441.8, -2596.1)),  # Orgrimmar -> the Crossroads
    ("Horde", 1, (-441.8, -2596.1), (-5454.0, -2446.0)),  # the Crossroads -> Freewind Post
    ("Alliance", 0, (-8840.0, 600.0), (-10504.0, 1028.0)),  # Stormwind -> Sentinel Hill
    ("Alliance", 0, (-5586.0, -482.0), (-3673.0, -828.0)),  # Kharanos -> Menethil Harbor
]


def _trip(lua, ns, fac, cont, a, b, baked):
    from azerothgps import tripsweep as ts

    N = ns.Nav
    _as(lua, ns, fac)
    N.BAKED_WALKS = baked
    try:
        N.Clear()
        lua.execute(f"AGPS_POS[1], AGPS_POS[2], AGPS_POS[3] = {a[0]}, {a[1]}, {cont}")
        N.SetStops(lua.eval(f"{{ {{ x = {b[0]}, y = {b[1]}, cont = {cont}, name = 'stop' }} }}"), False, "red")
        N.Invalidate(True, True)
        ns.Router.WallsChanged()
        h0 = ns.BakedWalks.stats.hits
        r = N.Route(a[0], a[1], cont)
        return (ts._weighed(lua, ns, r, cont, a, b) if r else math.inf), ns.BakedWalks.stats.hits - h0
    finally:
        N.BAKED_WALKS = True


@pytest.mark.parametrize("fac,cont,a,b", TRIPS)
def test_trips_with_the_baked_walks_are_the_same_or_better(world, fac, cont, a, b):
    lua, ns = world
    live, h_live = _trip(lua, ns, fac, cont, a, b, False)
    baked, h_baked = _trip(lua, ns, fac, cont, a, b, True)
    assert h_live == 0 and h_baked > 0  # (the plans weighed baked walks only when asked to)
    assert baked <= live * 1.02 + 5, (live, baked)
