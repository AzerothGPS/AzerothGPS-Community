"""1.4.5, item 166 (Kooki3z 2026-12-01: "when getting off the lift at UC, the route to an npc is on the wrong floor until
walking out to the upper floor's ring, then it corrects itself"): stepping off one of Undercity's lifts down in the
city, the floor followed (CityGrid's TrackFloor) is the one the car arrives at (its bottom, Data/LiftTimes.lua's `lo`),
not the lower ring under the exit nor the floor followed before the ride (Nav's, from the ruins)."""

import pytest

lupa = pytest.importorskip("lupa.lua51")


@pytest.fixture(scope="module")
def game():
    from azerothgps.gameharness import start
    lua, ns = start()
    ns.settings.gps.worldGrid = True
    return lua, ns


def _cars(ns):
    return [c for c in ns.LiftCars.values() if str(c.place) == "Undercity"]


@pytest.mark.parametrize("station", [1, 2, 3])
def test_off_an_undercity_lift_the_floor_is_the_car_s_bottom(game, station):
    lua, ns = game
    CG = ns.CityGrid
    c = next(c for c in _cars(ns) if c.station == station)
    for dx in (4, 8):
        name = CG.GridCityAt(c.city, c.x + dx, c.y)
        cc = CG.City(name)
        zs = sorted(CG.Z(cc, f.s) for f in CG.SurfacesAt(cc, c.x + dx, c.y).values())
        CG.track = None  # (just arrived on the city's level)
        z = CG.TrackFloor(c.city, c.x + dx, c.y, min(zs))  # (Nav's floor: the lowest, as the wrong guess)
        assert z is not None and abs(z - c.lo) <= CG.LIFT_ARRIVE_Z, (station, dx, zs, z)


def test_away_from_the_lifts_nothing_changes(game):
    lua, ns = game
    CG = ns.CityGrid
    c = _cars(ns)[1]
    x, y = c.x + 40, c.y
    name = CG.GridCityAt(c.city, x, y)
    cc = CG.City(name)
    zs = sorted(CG.Z(cc, f.s) for f in CG.SurfacesAt(cc, x, y).values())
    CG.track = None
    z = CG.TrackFloor(c.city, x, y, min(zs))
    assert z is None or abs(z - min(zs)) <= 3 or len(zs) == 1
