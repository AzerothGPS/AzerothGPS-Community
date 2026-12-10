"""The floor followed in a capital (CityGrid.TrackFloor) never floods the city's grid in a frame of the game's (the stutter
sweep, 2026-12-09, Kooki3z: "not having fps drop for players is more important").

A fresh pick of the player's floor (into the city, after a jump or a .go) leaves out the land under a floor with no way out
(CG.Buried, 1.4.8), each surface's flood up to SEALED_MAX surfaces over the grid. In the sweep's Orgrimmar runs (the slow
client's instruction clock) that was 105-200 ms and 17-33 MB in one frame of the arrow's or the map's, standing in the
Valley of Strength and walking out of the gate. Now, in the game, those floods run in a background job first (pausing as
they go): meanwhile no grid floor is picked (the roads' floor, as while the city's grid is still being read), and the pick
after is the one made at once before. The tests' way (synchronous) is as before."""

import pytest

from test_frame_budget import _VM_CLOCK, VM_HOOK, VM_PER_MS

VALLEY_OF_STRENGTH = (1630.0, -4380.0)
FRAME_MS = 16


@pytest.fixture(scope="module")
def game():
    pytest.importorskip("lupa.lua51")
    from azerothgps.gameharness import start
    lua, ns = start(pre='UnitFactionGroup = function() return "Horde", "Horde" end; AGPS_LEVEL = 30')
    ns.CharDB().faction = "Horde"
    lua.execute(f"AGPS_MAP = 1454; AGPS_POS = {{ {VALLEY_OF_STRENGTH[0]}, {VALLEY_OF_STRENGTH[1]}, 1 }}; AGPS_T = 1000")
    return lua, ns


def _city(ns):
    CG = ns.CityGrid
    name = CG.GridCityAt(1, *VALLEY_OF_STRENGTH)
    assert name, "no city grid at the Valley of Strength"
    c = CG.CityNow(name)
    assert c is not None
    return CG, c


def _pick(ns, x, y):
    """The floor followed: its height (nil with several floors here) and the surfaces it's on."""
    z = ns.CityGrid.TrackFloor(1, x, y)
    t = ns.CityGrid.track
    return z, sorted(int(k) for k in t.set.keys()) if t and t.set else None


def _fresh(lua, ns, c):
    """Nothing followed, nothing flooded yet (as walking into the city)."""
    c.sealedMemo, c.buriedMemo = None, None
    ns.CityGrid.track = None
    lua.execute("AGPS_T = AGPS_T + 5")


def test_a_fresh_floor_pick_floods_the_grid_in_the_background(game):
    lua, ns = game
    R = ns.Router
    CG, c = _city(ns)
    _fresh(lua, ns, c)
    want = _pick(ns, *VALLEY_OF_STRENGTH)  # (the tests' way: at once)
    assert want[1], "no floor followed"
    assert c.sealedMemo is not None  # (it flooded)
    _fresh(lua, ns, c)
    R.WARM, R.SYNC_WALKS = True, False
    try:
        undo = lua.eval(_VM_CLOCK)(VM_PER_MS, VM_HOOK)
        try:
            a = lua.eval("AGPS_VM")
            first = CG.TrackFloor(1, *VALLEY_OF_STRENGTH)
            ms = (lua.eval("AGPS_VM") - a) / VM_PER_MS
        finally:
            undo()
        assert ms < FRAME_MS, f"the floor's pick took {ms:.0f} ms of the frame"
        assert first is None, "a floor picked before its floods were done"
        lua.eval("function(R) while R.HasWork() do R.Pump(math.huge, function() return 0 end) end end")(R)
        lua.execute("AGPS_T = AGPS_T + 1")
        got = _pick(ns, *VALLEY_OF_STRENGTH)
    finally:
        R.WARM, R.SYNC_WALKS = False, True
    assert got == want, f"picked {got}, at once {want}"


def test_a_followed_floor_needs_no_floods(game):
    """(walking on from a floor followed: no flood, and nothing waits)"""
    lua, ns = game
    R = ns.Router
    CG, c = _city(ns)
    _fresh(lua, ns, c)
    CG.TrackFloor(1, *VALLEY_OF_STRENGTH)
    R.WARM, R.SYNC_WALKS = True, False
    try:
        lua.execute("AGPS_T = AGPS_T + 1")
        _, on = _pick(ns, VALLEY_OF_STRENGTH[0] + 3, VALLEY_OF_STRENGTH[1])
        assert on, "no floor followed"
        assert not R.Queued("citysealed:Orgrimmar"), "a followed floor waited on floods"
    finally:
        R.WARM, R.SYNC_WALKS = False, True


def test_the_floods_never_wait_behind_a_warm_up(game):
    """(the center map test in Stormwind, 2026-12-09: queued behind the login's warm-up, the floods waited the whole
    warm-up, no floor picked meanwhile and the roads' floor worked out each frame)"""
    lua, ns = game
    R = ns.Router
    CG, c = _city(ns)
    _fresh(lua, ns, c)
    R.Reset()
    R.WARM, R.SYNC_WALKS = True, False
    try:
        assert R.WarmUp(1, *VALLEY_OF_STRENGTH)
        lua.eval("function(R) R.Pump(0, function() return 0 end) end")(R)  # (the warm-up started)
        assert CG.TrackFloor(1, *VALLEY_OF_STRENGTH) is None
        assert R.Queued("citysealed:Orgrimmar")
        assert lua.eval("function(R) return R.JobList()[1].key end")(R) == "citysealed:Orgrimmar"
        clock = lua.eval("function() return os.clock() * 1000 end")
        for _ in range(200):
            if not R.Queued("citysealed:Orgrimmar"):
                break
            R.Pump(clock() + 4, clock)
        assert not R.Queued("citysealed:Orgrimmar"), "the floods still waiting"
        assert R.Queued("warm:1"), "(the warm-up finished first: nothing tested)"
    finally:
        lua.eval("function(R) while R.HasWork() do R.Pump(math.huge, function() return 0 end) end end")(R)
        R.WARM, R.SYNC_WALKS = False, True
