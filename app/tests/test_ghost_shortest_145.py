"""1.4.5: a ghost's corpse run is a plain shortest walk (Kooki3z 2026-11-30: "death runs shouldn't ever follow roads,
should always be the shortest path, there is no danger to avoid").

Released as a ghost with the body the first stop (Nav.ghostRun, Router.GhostRun): no road preference at any Road
tolerance, no other faction's guards, elite areas or zones too high (so no "Keep this route?"), any drop, and water as
land (the ghost walks on it: Nav.GhostWalksOnWater; seen swimming, Nav.ghostSwims, swum as before). Alive again, every
cost is back. The client's Ghost aura (8326) holds no water walking aura: the walk on water is the server's.
"""

import math

import pytest

from test_map_redraw import game  # noqa: F401

pytest.importorskip("lupa")

GOLDSHIRE_N, GOLDSHIRE_S = (0, -9464.0, 400.0), (0, -9464.0, -300.0)  # (straight through Goldshire's guards)
EVERSTILL_N, EVERSTILL_S = (0, -9300.0, -1900.0), (0, -9300.0, -2650.0)  # (across Redridge's Lake Everstill)
NOXIOUS_RIM, BELOW_IRONSTONE = (1, -7663.8, -2641.3), (1, -6539.0, -1464.7)  # (Un'Goro's rim, the drop down)
GHOST = "UnitIsGhost = function(u) return u == 'player' end"
ALIVE = "UnitIsGhost = function() return false end"


def _list(t):
    return [t[i] for i in range(1, len(t) + 1)] if t is not None else []


def _grids(ns, on):
    ns.settings.gps.cityGrid = on
    ns.settings.gps.worldGrid = on
    ns.WorldGrid.Set(on)


def _ghost_run(lua, ns, on):
    """The corpse run on or off, as Nav.DeathCheck sets it (a ghost with its body the first stop; alive again)."""
    lua.execute(GHOST if on else ALIVE)
    ns.Nav.SetGhostRun(on)
    ns.Nav.SyncSwim()


def _route(lua, ns, a, b, grids):
    _grids(ns, grids)
    return ns.Router.Route(a[0], a[1], a[2], b[1], b[2], lua.table())


def _length(r):
    pts = _list(r.pts)
    return sum(math.dist(pts[i:i + 2], pts[i + 2:i + 4]) for i in range(0, len(pts) - 2, 2))


def _guard_yards(ns, cont, r, side):
    pts = _list(r.pts)
    return sum(ns.Router.HostileYards(cont, pts[i], pts[i + 1], pts[i + 2], pts[i + 3], side)
               for i in range(0, len(pts) - 2, 2))


def _wet(ns, cont, r):
    return ns.Router.WalkSwimYards(cont, r.pts, None, None, None, None)


@pytest.fixture
def clean(game):  # noqa: F811
    lua, ns = game
    st = ns.settings.gps
    was = (st.roadTolerance, st.allowSwim, ns.CharDB().faction)
    yield lua, ns
    _ghost_run(lua, ns, False)
    ns.Nav.ghostSwims = False
    ns.Nav.ForgetWaterFast()
    st.roadTolerance, st.allowSwim, ns.CharDB().faction = was
    ns.Nav.SyncSwim()
    _grids(ns, False)
    ns.Nav.Clear()


def test_the_corpse_run_follows_the_body_stop(clean):
    """Nav.DeathCheck: a ghost with its body found is on its corpse run; alive again, it's over."""
    lua, ns = clean
    N, R = ns.Nav, ns.Router
    lua.execute("""
      local b = AGPS_NS.Maps[1414].bounds
      C_DeathInfo = { GetCorpseMapPosition = function(id) if id ~= 1414 then return nil end
        return { x = (b[4] - (-1464.7)) / (b[4] - b[2]), y = (b[3] - (-6539.0)) / (b[3] - b[1]) } end }""")
    lua.globals().AGPS_NS = ns
    lua.execute(GHOST)
    lua.execute("AGPS_T = AGPS_T + 2")
    N.DeathCheck()
    assert N.stops[1].corpse and N.ghostRun and R.GhostRun()
    lua.execute(ALIVE)
    lua.execute("AGPS_T = AGPS_T + 2")
    N.DeathCheck()
    assert not N.ghostRun and not R.GhostRun() and not (N.stops[1] and N.stops[1].corpse)
    lua.execute("C_DeathInfo = { GetCorpseMapPosition = function() return nil end }")


@pytest.mark.parametrize("grids", [False, True], ids=["router", "grids"])
def test_a_ghost_walks_straight_through_the_guards_a_living_route_goes_round(clean, grids):
    lua, ns = clean
    R = ns.Router
    ns.CharDB().faction = "Horde"
    ns.settings.gps.roadTolerance = -10  # (the roads kept as much as the option allows: none for a ghost)
    _ghost_run(lua, ns, False)
    side = R.HostileSide()
    assert side is not None and R.RoadFactor(R.OFFROAD_PENALTY) > R.OFFROAD_PENALTY
    alive = _route(lua, ns, GOLDSHIRE_N, GOLDSHIRE_S, grids)
    straight = math.dist(GOLDSHIRE_N[1:], GOLDSHIRE_S[1:])
    assert _guard_yards(ns, 0, alive, side) < 40 and _length(alive) > straight * 1.2, _length(alive)
    _ghost_run(lua, ns, True)
    assert R.HostileSide() is None and R.RedZones() is None and R.RoadFactor(R.OFFROAD_PENALTY) == 1
    assert R.CapitalFactor(R.LEAVE_ROAD_FACTOR) == 1
    ghost = _route(lua, ns, GOLDSHIRE_N, GOLDSHIRE_S, grids)
    assert _guard_yards(ns, 0, ghost, side) > 150, _guard_yards(ns, 0, ghost, side)
    assert _length(ghost) < straight * 1.1 and _length(ghost) < _length(alive) - 100, (_length(ghost), _length(alive))
    # (the Road tolerance changes nothing for a ghost: the same walk at "Cut across")
    ns.settings.gps.roadTolerance = 10
    across = _route(lua, ns, GOLDSHIRE_N, GOLDSHIRE_S, grids)
    assert abs(_length(across) - _length(ghost)) < 1, (_length(across), _length(ghost))


def test_a_ghost_ignores_the_roads_at_any_road_tolerance(clean):
    """The road's price is a yard's off it: Router.RoadFactor 1 and the world grid's road price 1, not even "Cut across"'s
    ROAD_PRICE_TOP bonus (WorldGrid.Costs), and the grids' walks kept under costs of their own (CostKey's "|g")."""
    lua, ns = clean
    R, WG = ns.Router, ns.WorldGrid
    _grids(ns, True)
    c = WG.Cont(0)
    living_keys = set()
    for tol in (-10, 0, 10):
        ns.settings.gps.roadTolerance = tol
        _ghost_run(lua, ns, False)
        living_keys.add(str(WG.CostKey(None)))
        if c:
            assert WG.Costs(c, -9464.0, 400.0, -9464.0, -300.0, None).road < 1
        _ghost_run(lua, ns, True)
        for f in (R.OFFROAD_PENALTY, R.LEAVE_ROAD_FACTOR, R.ROAD_DIRECT_PENALTY):
            assert R.RoadFactor(f) == 1
        key = str(WG.CostKey(None))
        assert key.endswith("|g") and key not in living_keys
        if c:
            assert WG.Costs(c, -9464.0, 400.0, -9464.0, -300.0, None).road == 1


@pytest.mark.parametrize("grids", [False, True], ids=["router", "grids"])
def test_a_ghost_drops_off_the_rim_a_living_route_walks_round(clean, grids):
    lua, ns = clean
    ns.CharDB().faction = "Horde"
    straight = math.dist(NOXIOUS_RIM[1:], BELOW_IRONSTONE[1:])
    _ghost_run(lua, ns, False)
    alive = _route(lua, ns, NOXIOUS_RIM, BELOW_IRONSTONE, grids)
    _ghost_run(lua, ns, True)
    assert ns.Router.ExpertJumper() and ns.Nav.SafeDrop() == math.inf
    ghost = _route(lua, ns, NOXIOUS_RIM, BELOW_IRONSTONE, grids)
    assert _length(ghost) < straight * 1.15 + 60, (_length(ghost), straight)
    assert _length(alive) > _length(ghost) * 1.5, (_length(alive), _length(ghost))


@pytest.mark.parametrize("grids", [False, True], ids=["router", "grids"])
def test_a_ghost_walks_across_the_lake_a_living_route_goes_round(clean, grids):
    lua, ns = clean
    N, P = ns.Nav, ns.Passability
    ns.CharDB().faction = "Alliance"
    ns.settings.gps.allowSwim = False  # (swimming left out: no swim for the living, the ghost's water is land)
    _ghost_run(lua, ns, False)
    assert P.avoidSwim and not P.waterFast
    alive = _route(lua, ns, EVERSTILL_N, EVERSTILL_S, grids)
    _ghost_run(lua, ns, True)
    fast = N.WaterFast()
    assert fast and fast.ghost and P.waterFast and not P.avoidSwim and P.SwimCost() == P.WATER_FAST_COST
    ghost = _route(lua, ns, EVERSTILL_N, EVERSTILL_S, grids)
    assert _wet(ns, 0, ghost) > 400 and _wet(ns, 0, ghost) > _wet(ns, 0, alive) + 300, (_wet(ns, 0, ghost), _wet(ns, 0, alive))
    assert _length(ghost) < _length(alive) - 40, (_length(ghost), _length(alive))
    # (timed at the ghost's run speed on the water too)
    assert N.TripSecs(700, 600, 0, 8.75) == pytest.approx(700 / 8.75)


def test_seen_swimming_as_a_ghost_water_is_swum_again(clean):
    lua, ns = clean
    N, P = ns.Nav, ns.Passability
    ns.settings.gps.allowSwim = True
    _ghost_run(lua, ns, True)
    assert N.GhostWalksOnWater() and P.waterFast
    lua.execute("IsSwimming = function() return true end")
    N.GhostSwimCheck()  # (Nav.DeathCheck's, each second)
    lua.execute("IsSwimming = function() return false end")
    assert N.ghostSwims and not N.GhostWalksOnWater() and not P.waterFast
    assert ns.Router.GhostRun()  # (still the corpse run: only the water's price is back)


def test_alive_again_every_cost_is_back(clean):
    lua, ns = clean
    R, P = ns.Router, ns.Passability
    ns.CharDB().faction = "Horde"
    ns.settings.gps.roadTolerance = 0
    ns.settings.gps.allowSwim = False
    _ghost_run(lua, ns, False)
    before = _route(lua, ns, GOLDSHIRE_N, GOLDSHIRE_S, False)
    side = R.HostileSide()
    _ghost_run(lua, ns, True)
    _route(lua, ns, GOLDSHIRE_N, GOLDSHIRE_S, False)
    _ghost_run(lua, ns, False)
    assert R.HostileSide() == side and R.RoadFactor(R.OFFROAD_PENALTY) == R.OFFROAD_PENALTY
    assert P.avoidSwim and not P.waterFast and not ns.Nav.WaterFast()
    after = _route(lua, ns, GOLDSHIRE_N, GOLDSHIRE_S, False)
    assert abs(_length(after) - _length(before)) < 1 and _guard_yards(ns, 0, after, side) < 40


def test_a_flip_drops_the_walks_being_worked_out(clean):
    """A route being worked out when the corpse run starts or ends is dropped and worked out again once (Router.Reset's
    `dropped`, as walls drawn: R.WallsChanged)."""
    lua, ns = clean
    R = ns.Router
    seen = []
    was = R.SYNC_WALKS
    R.SYNC_WALKS = False  # (queued, as in game)
    R.Background("test:ghost-flip", lua.eval("function() coroutine.yield() return 1 end"), None, None, None,
                 lambda: seen.append("dropped"))
    _ghost_run(lua, ns, True)
    R.SYNC_WALKS = was
    assert seen == ["dropped"] and not R.Queued("test:ghost-flip")


def test_the_spirit_healer_line_still_shows_on_the_corpse_run(clean):
    lua, ns = clean
    N = ns.Nav
    hx, hy = -9341.0, 165.0  # (Elwynn's Spirit Healer, test_polestar_ideas' ELWYNN_HEALER)
    lua.execute("AGPS_LEVEL = 42 GetResSicknessDuration = nil")
    lua.execute(f"AGPS_POS[1], AGPS_POS[2], AGPS_POS[3] = {hx + 3}, {hy}, 0")
    lua.execute(f"""local N = AGPS_NS.Nav
      N.stops = {{ {{ x = {hx - 900}, y = {hy}, cont = 0, corpse = true, name = 'Your body' }} }}
      N.dest, N.corpse = N.stops[1], true""")
    _ghost_run(lua, ns, True)
    lua.execute("""local N = AGPS_NS.Nav
      N.route = { walkYards = 1050, length = 1050, swimYards = 0, pts = {}, kinds = {} }""")
    note = str(N.CorpseNote())
    assert note.startswith("|cffbfbfbfCorpse ") and "Spirit Healer" in note, note
    lua.execute("AGPS_LEVEL = nil")
    N.corpse = None
