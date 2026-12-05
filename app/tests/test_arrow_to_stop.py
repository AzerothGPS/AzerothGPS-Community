"""Arrow points straight at the next stop (1.4.7, Kooki3z: "add an option (off by default) for the arrow to point to the
destination instead of following the route"): Options > Directions, `arrowToStop`, Arrow.lua's A.StopAim. Off, the
arrow aims along the route (Turns.Target) as before; on, straight at the stop being headed to (Nav's N.dest), as the
crow flies. The same in the GPS window and with the map hosted in the game's world map. The whole addon (gameharness)
on Undercity's way down from the Cooking Trainer to the bridge (test_arrow_stairs.py): a route that winds, so the two
aims are far apart."""

import math

import pytest

from test_world_map_host import SETUP

STOP = (1611.7, 252.5)


@pytest.fixture(scope="module")
def game():
    pytest.importorskip("lupa.lua51")
    from azerothgps.gameharness import start
    lua, ns = start()
    ns.settings.gps.cityGrid = False  # (the Router's own route, as test_arrow_stairs)
    ns.Nav.FUN = False
    ns.CharDB().faction = "Horde"
    lua.execute('UnitFactionGroup = function() return "Horde", "Horde" end')
    lua.execute(SETUP)
    return lua, ns


@pytest.fixture(params=["window", "worldmap"])
def mode(request, game):
    lua, ns = game
    G, st = ns.GPS, ns.settings.gps
    keys = ("useWorldMap", "replaceMinimap", "shown", "minimized", "arrowEase", "arrowToStop")
    was = {k: st[k] for k in keys}
    st.shown, st.minimized, st.replaceMinimap = True, None, False
    st.arrowEase = False  # (the angle shown at once: the aim itself)
    st.useWorldMap = request.param == "worldmap"
    G.ApplySettings()
    if st.useWorldMap:
        lua.globals().ToggleWorldMap()
        assert G.WorldMapHosted()
    else:
        assert not G.WorldMapHosted()
    try:
        yield request.param
    finally:
        lua.execute("WorldMapFrame:Hide()")
        ns.Nav.Clear()
        for k, v in was.items():
            st[k] = v
        G.WorldMapChanged()
        G.ApplySettings()


def _route(lua, ns):
    N, G = ns.Nav, ns.GPS
    N.ResetCityTrack()
    res = G.SearchPlaces("cooking trainer", 8)
    e = next(res[i] for i in range(1, len(res) + 1) if res[i].cont == 10001)
    lua.execute(f"AGPS_MAP = 1458; AGPS_POS[1], AGPS_POS[2], AGPS_POS[3] = {e.x}, {e.y}, 0; "
                f"AGPS_T = (AGPS_T or 5000) + 100; GetPlayerFacing = function() return 0.7 end")
    N.AnchorFloor(10001, e.x, e.y, e.z)
    N.SetStops(lua.eval(f"{{ {{ x = {STOP[0]}, y = {STOP[1]}, cont = 10001, z = -62, name = 'Bridge' }} }}"),
               False, "red")
    for _ in range(6):
        lua.execute("AGPS_T = AGPS_T + 0.3")
        G.Update()
    assert N.route is not None and N.dest is not None
    return e.x, e.y


def _shown(lua, ns, seconds=3.0):
    """The arrow's angle once settled: text updates and frames for `seconds` of game time (the aim's smoothing, the
    tilt's and color's holds: Arrow.lua's A.AimStep, A.Hold)."""
    af = lua.globals().AzerothGPSArrow
    if ns.Arrow.targetMemo:
        ns.Arrow.targetMemo.path = None
    af._scripts.OnUpdate(af, 0.3)
    for _ in range(int(seconds / 0.1)):
        lua.execute("AGPS_T = AGPS_T + 0.1")
        af._scripts.OnUpdate(af, 0.1)
    return ns.Arrow.easeState.shown


def _diff(a, b):
    return abs(math.remainder(a - b, 2 * math.pi))


def test_off_the_arrow_follows_the_route_on_it_points_straight_at_the_stop(game, mode):
    lua, ns = game
    T, st = ns.Turns, ns.settings.gps
    px, py = _route(lua, ns)
    path = T.Ahead(ns.Nav.route, "Bridge")[0]
    tx, ty = T.Target(path, px, py)
    along = T.RelativeAngle(px, py, 0.7, tx, ty)
    straight = T.RelativeAngle(px, py, 0.7, STOP[0], STOP[1])
    assert _diff(along, straight) > math.radians(20), "the route goes straight at the stop here: no test"

    assert ns.DEFAULTS.gps.arrowToStop is False  # (off by default)
    assert not st.arrowToStop
    assert _diff(_shown(lua, ns), along) < 1e-6
    assert ns.Arrow.StopAim(px, py, 0) is None

    # on: straight at the stop. The game says Eastern Kingdoms (0) down in Undercity; the stop is on its level, 10001
    st.arrowToStop = True
    assert _diff(_shown(lua, ns), straight) < 1e-6
    assert tuple(ns.Arrow.StopAim(px, py, 0)) == pytest.approx(STOP)
    assert tuple(ns.Arrow.StopAim(px, py, 10001)) == pytest.approx(STOP)

    st.arrowToStop = False
    assert _diff(_shown(lua, ns), along) < 1e-6


def test_on_with_no_stop_or_the_stop_on_another_map_the_arrow_follows_the_route(game):
    lua, ns = game
    N, A, st = ns.Nav, ns.Arrow, ns.settings.gps
    was = st.arrowToStop
    st.arrowToStop = True
    try:
        N.Clear()
        assert A.StopAim(1600.0, 250.0, 0) is None  # (no stop: as without the option)
        px, py = _route(lua, ns)
        assert A.StopAim(px, py, 1) is None  # (the stop on another map, Kalimdor's: along the route)
        assert A.StopAim(None, None, 0) is None
    finally:
        st.arrowToStop = was
        N.Clear()
