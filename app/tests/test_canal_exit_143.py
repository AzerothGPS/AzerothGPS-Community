"""A walk from the player off the floors of a city's grid (1.4.3; from the Stormwind Wizard's Sanctum bug, Kooki3z
2026-11-28: "the route should guide the player out of the canal"). Swimming in Stormwind's canal by the Valley of Heroes
the player's spot has no city-grid floor: Ends had nothing to start on, every walk from there was "no way on the city
grid", the plan left those walks out (N.noWalk) for the whole 200-yd round for the rest of the trip, and hearthed to
Northshire (or, back on the street, still took the dock or the hearth). Now the walk swims out first by the canal's own
water roads to the nearest way out (CityGrid.WayOut), then walks on along the grid; and a walk left out from such a spot
is kept to it and put back once the player is on the grid again (Nav.CheckOffGridBlocks)."""

import pytest

from azerothgps.gameharness import start

import test_sw_mage_portal_143 as SW
from test_frame_budget import VM_HOOK, _VM_CLOCK

# (issue #1225) The trips' slices go by the Lua VM's instructions (test_frame_budget's _VM_CLOCK), not the CPU's clock:
# by the CPU's, a busy runner gave each frame less route work, the trip was searched again and didn't settle within
# its 3000 frames (main and every PR red on test_back_on_the_street_no_walk_is_left_out, 2026-12-08). Route work's
# own rate, as test_cave_sweep's: 120,000 instructions a millisecond.
VM_PER_MS = 120000

CANAL = (-8878.0, 730.0)  # (Stormwind's canal by the Valley of Heroes, no floor of the city's grid within 6 yd)
STREET = (-8857.0, 770.0)  # (the street on its bank, in the same 200-yd round as CANAL)
DOCK = SW.DOCK
LAKE = (9711.0, 2640.0)  # (Darnassus's lake by the Temple Gardens, no floor of the city's grid near)
TRADESMEN = (9716.7, 2283.3)  # (Darnassus's Tradesmen's Terrace)


def _game(level, bind, swimming=True):
    lua, ns = start()
    st = ns.settings.gps
    st.worldGrid, st.cityGrid = True, True
    ns.WorldGrid.Set(True)
    ns.CityGrid.Set(True)
    ns.Router.SYNC_WALKS, ns.Router.WARM = False, True
    ns.Nav.FUN = False
    lua.execute(f"AGPS_LEVEL = {level}; UnitFactionGroup = function() return 'Alliance' end;"
                f"GetBindLocation = function() return '{bind}' end;"
                "GetItemCount = function(id) return id == 6948 and 1 or 0 end;"
                f"AGPS_SWIMMING = {'true' if swimming else 'false'}; IsSwimming = function() return AGPS_SWIMMING end")
    ns.CharDB().faction = "Alliance"
    return lua, ns


@pytest.fixture(scope="module")
def game():
    return _game(1, "Northshire Abbey")


def _frames(lua, ns, n, until):
    """SW._frames on the instruction clock (VM_PER_MS): the frame `until` came true at, or None."""
    undo = lua.eval(_VM_CLOCK)(VM_PER_MS, VM_HOOK)
    try:
        return SW._frames(lua, ns, n, until, now=lua.eval("debugprofilestop"))
    finally:
        undo()


def _trip(lua, ns, x, y, stop=SW.STOP, cont=0, ui_map=1453):
    N = ns.Nav
    N.Clear()
    lua.execute(f"AGPS_MAP = {ui_map}; AGPS_POS = {{ {x}, {y}, {cont} }}")
    N.SetStops(lua.eval(f"{{ {{ x = {stop[0]}, y = {stop[1]}, cont = {cont}, name = '{stop[2]}' }} }}"), False, "red")
    assert _frames(lua, ns, 3000, lambda: SW._settled(ns)) is not None
    return N.route


def _from_cell(ns, cont, x, y):
    """The walks left out (N.noWalk) or kept (N.walkKept) from (x, y)'s 200-yd round."""
    N = ns.Nav
    cell = N.NoWalkCell(x, y)
    out = []
    for t in (N.noWalk, N.walkKept):
        c = t[cont]
        row = c and c[cell]
        out.append(sorted(k for k, v in row.items() if v) if row else [])
    return out


def _pts(part):
    p = list(part.pts.values())
    return [(p[2 * i], p[2 * i + 1]) for i in range(len(p) // 2)]


def _wet(lua, cont, x, y):
    return lua.eval(f"function() return AGPS_NS.CityGrid.InWater({cont}, {x}, {y}) end")()


def test_the_canal_spot_is_off_the_grid(game):
    lua, ns = game
    CG = ns.CityGrid
    assert CG.OffGridSpot(0, *CANAL, True) is True
    assert CG.OffGridSpot(0, *CANAL, False) is True  # (no floor round it either)
    assert CG.OffGridSpot(0, *STREET, False) is False


def test_from_the_canal_the_route_swims_to_the_steps_and_walks_on(game):
    lua, ns = game
    lua.execute("AGPS_SWIMMING = true")
    r = _trip(lua, ns, *CANAL)
    SW._walk_portal_ride_walk(ns, r)  # (a walk to the portal, the portal, a walk to the trainer: no hearth, no dock)
    assert not any(lg.walk and (lg.x2, lg.y2) == pytest.approx(DOCK) for lg in SW._legs(r))
    assert r.length < 1000
    part = r.parts[1]
    pts = _pts(part)
    assert pts[0] == pytest.approx(CANAL)
    # (the first piece swum, N.SwimSpans: "Swim", then "Walk"; a short swim, to the canal's nearest way out)
    assert ns.Nav.SwimSpans(part, 1)
    assert 10 < r.swimYards < 150
    out = next(i for i, (x, y) in enumerate(pts) if not _wet(lua, 0, x, y))
    assert out <= 3
    ox, oy = pts[out]
    c = ns.CityGrid.City("Stormwind City")
    assert list(ns.CityGrid.SurfacesAt(c, ox, oy).values())  # (out onto the grid's floor)
    assert ((ox - CANAL[0]) ** 2 + (oy - CANAL[1]) ** 2) ** 0.5 < 120
    # (and nothing left out from the canal's round)
    assert _from_cell(ns, 0, *CANAL) == [[], []]


def test_not_swimming_there_the_route_goes_to_the_nearest_floor(game):
    lua, ns = game
    lua.execute("AGPS_SWIMMING = false")
    try:
        r = _trip(lua, ns, *CANAL)
    finally:
        lua.execute("AGPS_SWIMMING = true")
    SW._walk_portal_ride_walk(ns, r)
    assert r.length < 1000


def test_back_on_the_street_no_walk_is_left_out(game):
    lua, ns = game
    CG = ns.CityGrid
    # (no way out found: the walks from the canal "no way", as before the way out; left out, kept to the spot)
    way_out = CG.WayOut
    CG.WayOut = lua.eval("function() return nil end")
    try:
        _trip(lua, ns, *CANAL)
        assert _from_cell(ns, 0, *CANAL)[0]  # (the walks from there left out, the dock's or the hearth's taken)
        assert len(ns.Nav.offGridBlocks) > 0
    finally:
        CG.WayOut = way_out
    # (out on the street, the same trip going on: the walks put back, the walk to the portal, no dock, no hearth)
    lua.execute("AGPS_SWIMMING = false")
    try:
        lua.execute(f"AGPS_POS = {{ {STREET[0]}, {STREET[1]}, 0 }}")
        assert _frames(lua, ns, 1500, lambda: SW._settled(ns) and not ns.Nav.offGridBlocks[1]) is not None
        _frames(lua, ns, 1500, lambda: SW._settled(ns))
        assert _from_cell(ns, 0, *STREET) == [[], []]
        SW._walk_portal_ride_walk(ns, ns.Nav.route)
    finally:
        lua.execute("AGPS_SWIMMING = true")


def test_from_darnassus_lake_the_route_swims_out_and_walks_on():
    lua, ns = _game(10, "Dolanaar")
    r = _trip(lua, ns, *LAKE, stop=(*TRADESMEN, "Tradesmen Terrace"), cont=1, ui_map=1457)
    legs = SW._legs(r)
    said = [("ride " + str(lg.ride[8])) if lg.ride else "walk" for lg in legs]
    assert len(legs) == 1 and legs[0].walk, said  # (no walk to Rut'theran Village and the teleporter back up)
    assert (legs[0].x2, legs[0].y2) == pytest.approx(TRADESMEN)
    assert r.length < 700
    # (the swims of a route just worked out are read in a job of their own, "swimspans:": waited on, as the route's
    # own replan now is by SW._settled, #1529's flaky Darnassus bay)
    N = ns.Nav
    assert _frames(lua, ns, 300, lambda: N.route is not None and N.SwimSpans(N.route.parts[1], 1)) is not None
    assert _from_cell(ns, 1, *LAKE) == [[], []]


@pytest.mark.xfail(strict=True, reason="AzerothGPS#1543: rough first ends this trip on 584 yd, 454 with it off")
def test_from_darnassus_lake_the_settled_route_is_as_short_as_without_rough_first():
    lua, ns = _game(10, "Dolanaar")
    r = _trip(lua, ns, *LAKE, stop=(*TRADESMEN, "Tradesmen Terrace"), cont=1, ui_map=1457)
    assert r.length < 470  # (454 yd, 14 swum, with rough first off: settings.gps.roughFirst = false)
