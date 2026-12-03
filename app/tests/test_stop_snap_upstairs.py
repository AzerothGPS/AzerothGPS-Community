"""A stop upstairs in a town's building stays upstairs (QA v115-r-down on 1.4.5's main). StopSnap.lua
moved a stop with a height onto the world grid's nearest walkable floor, and the world grid's 8.33 yd cells have no
floor upstairs in a building: Brill's Mage Trainer (Data/TownPlaces' fl = 1, upstairs in the Gallows' End Tavern) went
15 yd out of the inn onto the ground (2263.0, 221.4 at 33), the route to him was a flat walk outside, and the trip down
to the First Aid trainer never said "Take the stairs down". A stop with a height on a floor of a building's own grid
(BuildingGrid.lua) or a fine patch (FinePatch.lua) is that grid's now, as a capital's is its city grid's."""

from __future__ import annotations

import math

import pytest

pytest.importorskip("lupa.lua51")

MAGE = (2259.0, 235.9, 41.2)  # (Brill Mage Trainer, upstairs in the inn)
FIRST_AID = (2247.0, 242.8, 34.3)  # (Brill First Aid Trainer, downstairs in the same inn)
UPSTAIRS_ROAD = (2235.0, 260.0)  # (the recipe's start, outside the inn)


@pytest.fixture(scope="module")
def game():
    from azerothgps import worldcoverage as WC
    lua, ns = WC._game()
    ns.Nav.FUN = False
    ns.settings.gps.avoidHostile, ns.settings.gps.avoidHighZones = False, False
    yield lua, ns


def _spot(lua, ns, x, y, z, name="Test stop"):
    got = lua.eval("function(SS, d) return {SS.Spot(d)} end")(
        ns.StopSnap, lua.table_from({"cont": 0, "x": x, "y": y, "z": z, "name": name}))
    return None if got[1] is None else (got[1], got[2], got[3])


def _town_places(ns, upstairs_only=False):
    for town in ns.TownPlaces.values():
        cont = town.cont or 0
        for i in range(1, len(town) + 1):
            p = town[i]
            if p.z is None or not ns.BuildingGrid.InTown(cont, p.x, p.y):
                continue
            if upstairs_only and p.fl != 1:
                continue
            yield cont, p[1], p.x, p.y, p.z


def test_brill_s_upstairs_mage_trainer_stays_upstairs(game):
    lua, ns = game
    assert ns.StopSnap.OnFineFloor(0, *MAGE)
    assert _spot(lua, ns, *MAGE, name="Brill Mage Trainer") is None
    # (the stop as Nav keeps it: Copy asks StopSnap once)
    s = ns.StopSnap.Stop(lua.table_from({"cont": 0, "x": MAGE[0], "y": MAGE[1], "z": MAGE[2]}))
    assert (s.x, s.y, s.z) == MAGE and s.snapFrom is None


def test_the_first_aid_trainer_downstairs_stays_where_he_stands(game):
    # (moved 9 yd across the inn before, onto the world grid's cell by its north wall)
    lua, ns = game
    assert _spot(lua, ns, *FIRST_AID, name="Brill First Aid Trainer") is None


def test_every_upstairs_town_place_in_the_building_towns_stays_put(game):
    lua, ns = game
    places = list(_town_places(ns, upstairs_only=True))
    assert len(places) >= 8  # (Goldshire's three, Brill's five)
    moved = [(name, _spot(lua, ns, x, y, z, name)) for cont, name, x, y, z in places if cont == 0]
    assert [m for m in moved if m[1] is not None] == []


def test_the_route_to_the_mage_trainer_ends_upstairs(game):
    lua, ns = game
    R, WG = ns.Router, ns.WorldGrid
    R.SYNC_WALKS = True
    R.Reset()
    R.ClearSegMemo()
    WG.routes, WG.order, WG.targets = lua.table(), lua.table(), lua.table()
    s = ns.StopSnap.Stop(lua.table_from({"cont": 0, "x": MAGE[0], "y": MAGE[1], "z": MAGE[2]}))
    r = R.Route(0, UPSTAIRS_ROAD[0], UPSTAIRS_ROAD[1], s.x, s.y, lua.table_from({"offroad": True, "tz": s.z}))
    assert r is not None and r != "pending" and not r.noWay
    end = (r.pts[len(r.pts) - 1], r.pts[len(r.pts)])
    assert math.dist(end, MAGE[:2]) < 3
    assert r.fz and abs(r.fz[len(r.fz)] - MAGE[2]) < 2, "the route ends on the ground floor"


def test_a_height_off_the_building_s_floors_is_not_one_of_them(game):
    # (the rule is only for a floor of a building's or patch's grid: a height 30 yd over the inn's roof is snapped as
    # before)
    lua, ns = game
    assert not ns.StopSnap.OnFineFloor(0, MAGE[0], MAGE[1], MAGE[2] + 30.0)
