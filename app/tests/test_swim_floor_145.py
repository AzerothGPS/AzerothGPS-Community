"""A swimming player's floor is the water's top from the first route (1.4.5; Kooki3z 2026-11-30, AzerothGPS 1.4.4:
swimming at the foot of Darkcloud Pinnacle in Thousand Needles, "in water, route seems to think im
up high and need to jump"; it "eventually corrected").

Under the pinnacles' rope bridge the world grid's cells have only the bridge's surface, 47 yd over the water, no
water's. The game said the player swam, but the start looked for the water's surface in the spot's cell alone, found
none, and took the bridge: "Walk 49 yd" along it, a drop off it ("Up 0 yd, down 48 yd"), then the swim. Once the player
swam out from under the bridge, the water's cell, the route put itself right. Now a swimming player starts on the water's
surface in the cells round them (WorldGrid.SwimSurfacesNear), in the walk's start (WorldGrid's Ends), the floor followed
(Nav.TrackGridZ) and the start's floor (Nav.StartFloor, Nav.SwimmingZ), never on a floor followed before the swim."""

import pytest

from azerothgps.gameharness import start

import test_sw_mage_portal_143 as SW

# (Thousand Needles' map, uiMap 1441: Data/Maps.lua's bounds)
B = (-6900.00, -4833.33, -3966.67, -433.33)


def _world(u, v):
    return B[2] - v / 100 * (B[2] - B[0]), B[3] - u / 100 * (B[3] - B[1])


UNDER_BRIDGE = _world(36.0, 33.9)  # (under the rope bridge: its cells have the bridge alone, 2 yd up)
OPEN_WATER = _world(36.1, 34.9)  # (his spot, out in the pool)
STOP = _world(36.4, 37.7)  # (the RestedXP step in the water)
WATER_Z = -45  # (the pool's top, the world grid's)


@pytest.fixture(scope="module")
def game():
    lua, ns = start()
    st = ns.settings.gps
    st.worldGrid, st.cityGrid = True, True
    ns.WorldGrid.Set(True)
    ns.CityGrid.Set(True)
    ns.Router.SYNC_WALKS, ns.Router.WARM = False, True
    ns.Nav.FUN = False
    lua.execute("AGPS_LEVEL = 60; UnitFactionGroup = function() return 'Alliance' end; AGPS_SWIM = false;"
                "IsSwimming = function() return AGPS_SWIM end")
    ns.CharDB().faction = "Alliance"
    return lua, ns


def _at(lua, ns, a, swim):
    lua.execute(f"AGPS_SWIM = {'true' if swim else 'false'}; AGPS_MAP = 1441; AGPS_POS = {{ {a[0]}, {a[1]}, 1 }}")


def _trip(lua, ns, a, swim, keep_track=False):
    N = ns.Nav
    N.Clear()
    _at(lua, ns, a, swim)
    if not keep_track:
        N.ResetGridTrack()
        N.ResetRouteTrack()
    N.SetStops(lua.eval(f"{{ {{ x = {STOP[0]}, y = {STOP[1]}, cont = 1, name = 'stop' }} }}"), False, "red")
    assert SW._frames(lua, ns, 3000, lambda: SW._settled(ns)) is not None
    return N.route


def _pieces(r):
    """(kinds, heights) of the route's walk."""
    kinds, zs = [], []
    for p in r.parts.values():
        if p.kinds:
            kinds += list(p.kinds.values())
        if p.fz:
            zs += [z for z in p.fz.values() if z is not None]
    return kinds, zs


def _start_z(lua, ns, a):
    return lua.eval("function(x, y) return (AGPS_NS.Nav.StartFloor(1, x, y)) end")(*a)


def _steps(ns):
    return [str(s) for s in ns.Nav.Steps().values()]


def _swims_straight(ns, r):
    kinds, zs = _pieces(r)
    assert ns.Router.KIND_DROP not in kinds, kinds
    assert zs and max(zs) <= WATER_Z + 3, zs  # (no climb: all of it at the water's top)
    steps = _steps(ns)
    assert steps[0].startswith("Swim"), steps
    assert not any(s.startswith("Walk") for s in steps), steps


def test_under_the_bridge_the_grid_has_no_water(game):
    """The case's premise: the spot's cell has only the bridge, the pool's top a cell or two away."""
    lua, ns = game
    WG = ns.WorldGrid
    c = WG.Cont(1)
    ss = list(WG.SurfacesAt(c, *UNDER_BRIDGE).values())
    assert ss and not any(e.f % 2 == 1 for e in ss)
    assert min(e.z for e in ss) > WATER_Z + 40
    near = list(WG.SwimSurfacesNear(c, *UNDER_BRIDGE).values())
    assert near and all(abs(e.z - WATER_Z) <= 1 for e in near)
    assert near[0].cost <= WG.SWIM_NEAR_CELLS * c.cell * 1.5


def test_swimming_under_the_bridge_swims_to_the_stop(game):
    """His case, from the first route: a swim to the stop, no walk on the bridge, no drop off it."""
    lua, ns = game
    r = _trip(lua, ns, UNDER_BRIDGE, swim=True)
    _swims_straight(ns, r)
    z = _start_z(lua, ns, UNDER_BRIDGE)
    assert z is not None and abs(z - WATER_Z) <= 1


def test_standing_on_the_bridge_walks_it(game):
    """Not swimming there: on the bridge, as before (its walk and the drop off it). Since 1.4.11 the drop is into the
    pool's deep water ("Jump into the water", no fall spell), a few steps along the bridge, not at its far end."""
    lua, ns = game
    r = _trip(lua, ns, UNDER_BRIDGE, swim=False)
    kinds, zs = _pieces(r)
    assert zs and max(zs) > WATER_Z + 40
    R = ns.Router
    p = r.parts[1]
    drops = [i for i in range(1, len(p.pts) // 2) if p.kinds[i] == R.KIND_DROP]
    assert drops and p.kinds[1] != R.KIND_DROP, [p.kinds[i] for i in range(1, len(p.pts) // 2)]
    assert R.WaterDrop(p.pts, p.kinds, drops[0])
    ms = ns.Turns.Maneuvers(ns.Turns.Path(r), None, 2000)
    assert str(ms[1].kind) == "drop" and ms[1].water and ms[1].dist > 5, [(str(m.kind), m.dist) for m in ms.values()]


def test_on_the_bridge_the_steps_walk_to_the_jump(game):
    """1.4.11: on the bridge, not swimming, the steps' first is the walk across it to the jump, not the swim below
    (the 33 yd to the jump was folded into the swim, under SWIM_STEP_MIN_YD: "Swim 157 yd" while 47 yd over the water),
    and the jump isn't "Swim, then jump into the water"."""
    lua, ns = game
    r = _trip(lua, ns, UNDER_BRIDGE, swim=False)
    steps = _steps(ns)
    assert steps[0].startswith("Walk") and len(steps) >= 2 and steps[1].startswith("Swim"), steps
    T = ns.Turns
    path = T.Path(r)
    # (the water's world grid tiles are decoded by background jobs, N.WantSwimTiles: till then N.SwimSpans has none.
    # Asked once, then the jobs run out: the test passed or failed by how far they'd got, the 1.4.12 sweep)
    T.Swims(path)
    SW._frames(lua, ns, 600, lambda: not ns.Router.HasWork())
    swims = list(T.Swims(path).values())
    ms = T.Maneuvers(path, None, 2000)
    drop = ms[1]
    assert str(drop.kind) == "drop" and drop.water, [(str(m.kind), m.dist) for m in ms.values()]
    assert swims and swims[0] >= drop.dist, (swims, drop.dist)
    T.Ahead(ns.Nav.route, None)  # (the panel's maneuvers: worked out in a background job, T.Later)
    SW._frames(lua, ns, 600, lambda: not ns.Router.HasWork())  # (until the job is done: 30 frames ran short on a busy CI)
    _, ahead = T.Ahead(ns.Nav.route, None)
    first = ahead[1]
    assert str(first.kind) == "drop" and first.water and not first.swimNow, [(str(m.kind), m.dist) for m in ahead.values()]


def test_fallen_off_the_bridge_swims_from_the_water(game):
    """Following the bridge's route, then in the water under it: the floor followed on the bridge (the grid's, the
    route's own heights) isn't the swimmer's; the start is the water's top and the way a swim."""
    lua, ns = game
    N = ns.Nav
    _trip(lua, ns, UNDER_BRIDGE, swim=False)
    for _ in range(4):  # (the status updates follow the bridge's floor)
        lua.execute("AGPS_T = AGPS_T + 0.3")
        ns.GPS.Update()
    assert N.TrackRouteZ(1, *UNDER_BRIDGE) > WATER_Z + 40
    _at(lua, ns, UNDER_BRIDGE, swim=True)
    z = _start_z(lua, ns, UNDER_BRIDGE)
    assert z is not None and abs(z - WATER_Z) <= 1
    r = _trip(lua, ns, UNDER_BRIDGE, swim=True, keep_track=True)
    _swims_straight(ns, r)


def test_open_water_swims_to_the_stop(game):
    lua, ns = game
    r = _trip(lua, ns, OPEN_WATER, swim=True)
    _swims_straight(ns, r)
