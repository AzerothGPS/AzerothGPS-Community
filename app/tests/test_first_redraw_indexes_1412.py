"""A map redraw's first looks at buildings and capitals cost it little (1.4.12, frame cost).

The Shopping List's and the multi-stop's first redraws (sweep round 2, Kooki3z's saved data) were 16-20 ms on the slow
client, much of it indexes made the first time the redraw looked:
- the continent's buildings by area (G.InteriorBucket, for G.InteriorUnder): ~2.4 ms;
- each capital's hall looked for over every building of the continent (G.InteriorCities, G.CityInterior,
  G.FindInterior): ~2.5 ms;
- the capitals' and caves' grids by area (Passability's OverlayIndex, for P.At): ~1 ms.
Asked in a frame of the game's, the first two are now made in a background job (pausing past its slices) and the frame
goes without them; in a job, or the tests' way, at once as before. The grids' index is made in the warm-up's job
(P.WarmOverlay) instead: deferred from a frame, the passability's caches kept its answers without it, and the center map
in the Defias Hideout traced its outlines again once it came, 2.2 ms every idle frame (1.4.13). G.FindInterior looks only at the buildings by the spot once
their index is made: the same answers.

Instructions counted in the frame's call (the slow client runs 18,000 a ms)."""

import random

import pytest

CALL_INSTRUCTIONS = 6_000  # (main: the buildings' index ~46k, the capitals' halls ~54k, the grids' with the capital's grid read ~7.5M)
STORMWIND = (-8833.0, 628.0)
IRONFORGE = (-4893.0, -920.0)

COUNT = """function(f, ...)
  local n = 0
  debug.sethook(function() n = n + 100 end, "", 100)
  local a, b, c = f(...)
  debug.sethook()
  return n, a, b, c
end"""


def _start():
    pytest.importorskip("lupa.lua51")
    from azerothgps.gameharness import start
    lua, ns = start()
    lua.execute("AGPS_T = 1000")
    return lua, ns


def _drain(lua, R):
    lua.eval("function(R) for _ = 1, 20000 do if not R.HasWork() then return end "
             "R.Pump(debugprofilestop() + 50, debugprofilestop) end end")(R)


def _in_frames(ns):
    R = ns.Router
    R.WARM, R.SYNC_WALKS = True, False


def _out(ns):
    ns.Router.WARM, ns.Router.SYNC_WALKS = False, True


def _place_name(r):
    if isinstance(r, tuple):
        r = r[0]
    return None if r is None else (r[1], r[2], r[3])


def test_the_buildings_first_look_in_a_frame_costs_it_little():
    lua, ns = _start()
    G, R = ns.GPS, ns.Router
    count = lua.eval(COUNT)
    spots = [(STORMWIND[0] + dx, STORMWIND[1] + dy) for dx in (-120, -40, 0, 40, 90) for dy in (-80, 0, 60)]
    _in_frames(ns)
    try:
        used, first, _, _ = count(G.InteriorUnder, *STORMWIND, 0)
        print(f"the buildings' first look in the frame: {used} Lua instructions (cap {CALL_INSTRUCTIONS})")
        assert used < CALL_INSTRUCTIONS
        assert first is None  # (none meanwhile)
        _drain(lua, R)
    finally:
        _out(ns)
    got = [_place_name(G.InteriorUnder(x, y, 0)) for x, y in spots]
    ref_lua, ref_ns = _start()
    want = [_place_name(ref_ns.GPS.InteriorUnder(x, y, 0)) for x, y in spots]
    assert got == want
    assert any(w is not None for w in want)


def test_the_capitals_halls_first_look_in_a_frame_costs_it_little():
    lua, ns = _start()
    G, R = ns.GPS, ns.Router
    count = lua.eval(COUNT)
    _in_frames(ns)
    try:
        used, first, _, _ = count(G.InteriorCities, 0)
        print(f"the capitals' halls' first look in the frame: {used} Lua instructions (cap {CALL_INSTRUCTIONS})")
        assert used < CALL_INSTRUCTIONS
        assert len(first) == 0  # (none meanwhile)
        _drain(lua, R)
    finally:
        _out(ns)
    got = sorted((int(c.id), str(c.name)) for c in G.InteriorCities(0).values())
    ref_lua, ref_ns = _start()
    want = sorted((int(c.id), str(c.name)) for c in ref_ns.GPS.InteriorCities(0).values())
    assert got == want and want  # (Ironforge's, Undercity's)


def test_a_building_found_by_its_area_is_the_same():
    lua, ns = _start()
    G = ns.GPS
    lists = lua.eval("AGPS_NS.Interiors")
    rnd = random.Random(1412)
    for cont, (cx, cy) in ((0, STORMWIND), (0, IRONFORGE), (1, (1630.0, -4420.0))):
        lst = lists[cont]
        spots = [(cx + rnd.uniform(-400, 400), cy + rnd.uniform(-400, 400)) for _ in range(150)]
        lua.execute(f"AGPS_NS.GPS.interiorBuckets[AGPS_NS.Interiors[{cont}]] = nil")
        whole = [_place_name(G.FindInterior(x, y, None, cont, None, True)) for x, y in spots]
        G.InteriorBucket(lst, cx, cy)  # (the index made: looked at by area)
        by_area = [_place_name(G.FindInterior(x, y, None, cont, None, True)) for x, y in spots]
        assert by_area == whole
        assert any(w is not None for w in whole)


def test_the_grids_first_look_in_a_frame_costs_it_little():
    lua, ns = _start()
    P, R = ns.Passability, ns.Router
    count = lua.eval(COUNT)
    spots = [(IRONFORGE[0] + dx, IRONFORGE[1] + dy) for dx in (-60, 0, 60) for dy in (-60, 0, 60)]
    # (the continent's own cells read, its buildings' among them: the grids' index is what's asked here)
    P.CliffAlong(0, IRONFORGE[0], IRONFORGE[1], IRONFORGE[0] + 30, IRONFORGE[1])
    _in_frames(ns)
    try:
        # (made in the warm-up's job, P.WarmOverlay: not deferred from a frame, whose answers without it the
        # passability's caches kept; the Defias Hideout's idle center map, 1.4.13)
        assert R.WarmUp(0, IRONFORGE[0], IRONFORGE[1])
        _drain(lua, R)
        used, _, _, _ = count(P.At, 0, *IRONFORGE)
        print(f"the grids' first look in the frame after the warm-up: {used} Lua instructions (cap {CALL_INSTRUCTIONS})")
        assert used < CALL_INSTRUCTIONS
    finally:
        _out(ns)
    got = [P.At(0, x, y) for x, y in spots]
    ref_lua, ref_ns = _start()
    want = [ref_ns.Passability.At(0, x, y) for x, y in spots]
    assert got == want
