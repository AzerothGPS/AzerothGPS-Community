"""The map's guard zones never build the continent's tiles, nor look along a new route for the zones near it, in a frame
of the game's (the stutter sweep, 2026-12-09, Kooki3z: "not having fps drop for players is more important").

Nav's EnemyTiles (every guard circle of the continent by tile) were built at the map's first draw with the zones on, and
the zones near each new route (N.EnemyZonesNearRoute) looked for in the map's frame: with the map expanded, 18 ms and
8 ms of 40-74 ms frames on the slow client's clock. Now both are background jobs; meanwhile none drawn (the tiles), or the
zones held as they were (the route's), and the map drawn again after. The tests' way is as before."""

import pytest

from test_frame_budget import _VM_CLOCK, VM_HOOK, VM_PER_MS

ASK_MS = 2
BOX = (-1500.0, -3700.0, 500.0, -1700.0)  # (the Barrens round the Crossroads: Alliance guards and elites in it)
PX, PY = -450.0, -2650.0


@pytest.fixture(scope="module")
def game():
    pytest.importorskip("lupa.lua51")
    from azerothgps.gameharness import start
    lua, ns = start(pre='UnitFactionGroup = function() return "Horde", "Horde" end; AGPS_LEVEL = 30')
    ns.CharDB().faction = "Horde"
    return lua, ns


def _drain(lua, ns):
    lua.eval("function(R) while R.HasWork() do R.Pump(math.huge, function() return 0 end) end end")(ns.Router)


def _timed(lua, f, *args):
    undo = lua.eval(_VM_CLOCK)(VM_PER_MS, VM_HOOK)
    try:
        a = lua.eval("AGPS_VM")
        out = f(*args)
        return out, (lua.eval("AGPS_VM") - a) / VM_PER_MS
    finally:
        undo()


def _ids(t):
    return sorted(int(z[4]) for z in t.values()) if t else []


def _route(lua, ns):
    """A route's shape through the first enemy guard circle of Kalimdor, 600 yd each way (a fresh table each time)."""
    side = ns.Nav.EnemySide()
    lst = ns.Hostile[1][side]
    x, y = lst[1], lst[2]
    return lua.eval(f"{{ parts = {{ {{ cont = 1, pts = {{ {x - 600}, {y}, {x}, {y}, {x + 600}, {y + 50} }} }} }} }}")


def test_the_zones_never_build_the_tiles_in_the_frame(game):
    lua, ns = game
    R, N = ns.Router, ns.Nav
    R.WARM, R.SYNC_WALKS = True, False
    try:
        first, ms = _timed(lua, N.EnemyZonesShown, 1, *BOX, PX, PY, None)
        assert ms < ASK_MS, f"the map's zones took {ms:.1f} ms of the frame"
        assert not _ids(first)
        _drain(lua, ns)
        got, ms2 = _timed(lua, N.EnemyZonesShown, 1, *BOX, PX, PY, None)
    finally:
        R.WARM, R.SYNC_WALKS = False, True
    want = N.EnemyZonesShown(1, *BOX, PX, PY, None)
    assert _ids(got) == _ids(want) and _ids(want), "no zones round the Crossroads"


def test_a_new_routes_zones_are_looked_for_in_the_background(game):
    lua, ns = game
    R, N = ns.Router, ns.Nav
    want = N.EnemyZonesNearRoute(_route(lua, ns), 1)
    assert want and len(list(want.keys())) > 0
    r = _route(lua, ns)
    R.WARM, R.SYNC_WALKS = True, False
    try:
        (near, pending), ms = _timed(lua, N.EnemyZonesNearRoute, r, 1, True)
        assert ms < ASK_MS, f"the route's zones took {ms:.1f} ms of the frame"
        assert near is None and pending
        _drain(lua, ns)
        got = N.EnemyZonesNearRoute(r, 1, True)
    finally:
        R.WARM, R.SYNC_WALKS = False, True
    assert sorted(got.keys()) == sorted(want.keys())
