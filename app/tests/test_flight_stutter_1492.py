"""Hotfix 1.4.9.2 (Kooki3z 2026-12-08, 1.4.9.1): stutters of 225-241 ms in a burst on a flight out of Orgrimmar to a place
not on the route. Two parts of the frame's work on such a flight, both in the frame the game draws:

- boarding: the flights' table made again looked up every flight master's height through every shipped NPC
  (Nav.FlightMasterZ, Layers.FlightMasterNear), about 100 ms; and the flight's own route looked its landing up again
  every redraw. Now kept per spot.
- some seconds in: the way on from the landing (and the stops after it) was worked out in the frame (Nav's RideOn), a
  130 ms, 19 MB frame, its garbage collected over the frames after. Now in the background, the flight alone shown
  meanwhile.

Each check here failed on 1.4.9.1."""

import pytest

from test_flight_info_no_route import TARREN_MILL, UNDERCITY, _session, _tick

SOUTHSHORE = (-850.5, -576.8)  # (a route's stop the flight to Undercity is off the way of: i438's)


def _count(lua, path):
    """Calls to `path` (a field of the addon's namespace, e.g. "Layers.FlightMasterNear") counted in AGPS_COUNT[path]."""
    lua.execute(f"""
      AGPS_COUNT = AGPS_COUNT or {{}}
      AGPS_COUNT["{path}"] = 0
      local t, k = AGPS_NS.{path.split('.')[0]}, "{path.split('.')[1]}"
      local f = t[k]
      t[k] = function(...) AGPS_COUNT["{path}"] = AGPS_COUNT["{path}"] + 1 return f(...) end
    """)
    return lambda: int(lua.eval(f'AGPS_COUNT["{path}"]'))


def test_a_flight_masters_height_is_looked_up_once():
    lua, ns, masters = _session("Horde", [TARREN_MILL, UNDERCITY])
    looks = _count(lua, "Layers.FlightMasterNear")
    _, x, y = masters[TARREN_MILL]
    m = lua.eval(f"{{ 0, {x}, {y} }}")
    z = ns.Nav.FlightMasterZ(m)
    first = looks()
    assert z is not None and first >= 1
    for _ in range(20):
        assert ns.Nav.FlightMasterZ(m) == z
    assert looks() == first, "a flight master's height looked up through the shipped NPCs again"


def test_the_kept_heights_follow_the_shipped_npcs():
    """(the NPCs read again when their string changes, the tests' own: a height kept from the old ones isn't used)"""
    lua, ns, masters = _session("Horde", [TARREN_MILL, UNDERCITY])
    _, x, y = masters[TARREN_MILL]
    m = lua.eval(f"{{ 0, {x}, {y} }}")
    before = ns.Nav.FlightMasterZ(m)
    old = ns.NpcsPacked
    try:
        ns.NpcsPacked = f"9990002|Test Wind Rider Master||f||H|0 {x + 2} {y + 1} 123.5"
        assert ns.Nav.FlightMasterZ(m) == 123.5
    finally:
        ns.NpcsPacked = old
    assert ns.Nav.FlightMasterZ(m) == before


def test_boarding_again_doesnt_look_up_every_flight_masters_height():
    lua, ns, masters = _session("Horde", [TARREN_MILL, UNDERCITY])
    _, x, y = masters[TARREN_MILL]
    lua.execute(f"AGPS_MAP = 1424; AGPS_POS = {{ {x}, {y}, 0 }}; AGPS_T = 1000")
    ns.Nav.SetStops(lua.eval(f"{{ {{ x = {SOUTHSHORE[0]}, y = {SOUTHSHORE[1]}, cont = 0 }} }}"), False, "red")
    _tick(lua, ns, 10)
    looks = _count(lua, "Layers.FlightMasterNear")
    for _ in range(2):  # (the flights' table made again: the flight map read, a flight path learned)
        ns.Nav.FlightsChanged()
        _tick(lua, ns, 2)
    assert looks() == 0, f"{looks()} flight master height lookups when the flights' table was made again"


def test_the_way_on_from_an_unplanned_flights_landing_is_worked_out_in_the_background():
    lua, ns, masters = _session("Horde", [TARREN_MILL, UNDERCITY])
    _, x, y = masters[TARREN_MILL]
    lua.execute(f"AGPS_MAP = 1424; AGPS_POS = {{ {x}, {y}, 0 }}; AGPS_T = 1000")
    ns.Nav.SetStops(lua.eval(f"{{ {{ x = {SOUTHSHORE[0]}, y = {SOUTHSHORE[1]}, cont = 0 }} }}"), False, "red")
    _tick(lua, ns, 10)  # (the route and its roads worked out, as the tests do: at once)
    R = ns.Router
    # (the landing's roads built too, Undercity's down in the city: not a road network still building at boarding, which
    # waits for it either way)
    lua.execute(f"""
      for _, p in pairs(AGPS_NS.Pois[0]) do
        if p[1] == 1 and p[4] == "{UNDERCITY}" then AGPS_NS.Router.HeightsNear(p[7] or 0, p[2], p[3], 5) end
      end
    """)
    R.WARM, R.SYNC_WALKS = True, False  # (the game's way from here: searches in the background)
    plans = _count(lua, "Nav.Plan")
    lua.eval("AGPS_HOOKS.TakeTaxiNode")(2)  # (Undercity: not on the way to Southshore)
    lua.execute("UnitOnTaxi = function() return true end")
    try:
        _tick(lua, ns, 3)  # (the frames the map and the arrow are drawn in)
        r = ns.Nav.route
        assert r is not None and r.flying and r.flying.to == UNDERCITY
        assert plans() == 0, "the way on from the landing worked out in the frame"
        # (then in the background's slices: the route goes on from the landing to Southshore)
        lua.eval("function(R) while R.HasWork() do R.Pump(math.huge, function() return 0 end) end end")(R)
        _tick(lua, ns, 1)
        r = ns.Nav.route
        assert plans() >= 1
        assert len(r.parts) > 1, "the way on from the landing never came"
        assert r.walkYards and r.walkYards > 0
    finally:
        R.WARM, R.SYNC_WALKS = False, True


def test_a_routed_flight_still_has_its_way_on_at_once_in_the_tests():
    """(the tests' synchronous searches: the way on from the landing in the same call, as before)"""
    lua, ns, masters = _session("Horde", [TARREN_MILL, UNDERCITY])
    _, x, y = masters[TARREN_MILL]
    lua.execute(f"AGPS_MAP = 1424; AGPS_POS = {{ {x}, {y}, 0 }}; AGPS_T = 1000")
    ns.Nav.SetStops(lua.eval(f"{{ {{ x = {SOUTHSHORE[0]}, y = {SOUTHSHORE[1]}, cont = 0 }} }}"), False, "red")
    _tick(lua, ns, 10)
    lua.eval("AGPS_HOOKS.TakeTaxiNode")(2)
    lua.execute("UnitOnTaxi = function() return true end")
    _tick(lua, ns, 1)
    r = ns.Nav.route
    assert r.flying and r.flying.to == UNDERCITY and len(r.parts) > 1


if __name__ == "__main__":
    pytest.main([__file__, "-q"])
