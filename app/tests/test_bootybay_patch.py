"""1.4.5, item 158: Booty Bay (Kooki3z 2026-12-01, in the inn routing to the flight master: "are we using 2yd cells for
booty bay? this routing is very confused here, should be going up the steps"; the route looped 432 yd round the docks).
The town is one fine 2 yd patch (finepatch.WALLED) with a fence that isn't filled (WALLED_OPEN: the bay stays the world
grid's), its water's edge doors, and a leg ending in the fence goes through the patch before the building grid's houses
(WorldGrid's WG.Leg). FP.FenceZ takes the fence's own patch's floors (a 1.4.3 patch over the inn gave its roof)."""

from __future__ import annotations

import math

import pytest

from azerothgps import finepatch as FP

lupa = pytest.importorskip("lupa.lua51")

HIS_SPOT = (-14457.2, 491.5)  # (Stranglethorn 27.1, 77.3: by the innkeeper, the screenshot's)
INN = (-14457.7, 495.3, 15.2)  # (Innkeeper Skindle)
GRINGER = (-14448.6, 506.1, 26.4)  # (the wind rider master, up the tower)
BARON = (-14439.0, 483.5, 28.9)  # (Baron Revilgaz, over the inn)


def _shipped() -> bool:
    import re
    from azerothgps import worldbake as WB
    p = WB.addons_root() / "AzerothGPS" / "Data" / FP.INDEX
    return p.exists() and re.search(r'name = "Booty Bay"', p.read_text(encoding="utf-8")) is not None


pytestmark = pytest.mark.skipif(not _shipped(), reason="Booty Bay's patch not shipped")


@pytest.fixture(scope="module")
def game():
    from azerothgps import worldcoverage as WC
    lua, ns = WC._game()
    ns.Nav.FUN = False
    ns.settings.gps.avoidHostile, ns.settings.gps.avoidHighZones = False, False
    yield lua, ns
    ns.settings.gps.worldGrid = False


def _route(lua, ns, a, b, az=None, bz=None):
    R = ns.Router
    R.SYNC_WALKS = True
    R.Reset()
    R.ClearSegMemo()
    o = {"offroad": True}
    if az is not None:
        o["z"] = az
    if bz is not None:
        o["tz"] = bz
    r = R.Route(0, a[0], a[1], b[0], b[1], lua.table_from(o))
    assert r is not None and r != "pending" and not r.noWay
    pts = [(r.pts[i], r.pts[i + 1]) for i in range(1, len(r.pts) + 1, 2)]
    fz = [r.fz[i] for i in range(1, len(r.fz) + 1)] if r.fz else []
    return r, pts, fz


def test_the_fence_holds_the_town_and_its_own_floors(game):
    lua, ns = game
    FPL = ns.FinePatch
    F = FPL.Fences(0)
    names = [str(F.boxes[i].name) for i in range(1, len(F.boxes) + 1)]
    assert "Booty Bay" in names and "Dalaran" in names
    for p in (HIS_SPOT, INN[:2], GRINGER[:2]):
        assert FPL.FenceAt(0, *p), p
    # (an end with no height: the inn's floor there, not the roof a smaller patch over it has)
    assert FPL.FenceZ(0, HIS_SPOT[0], HIS_SPOT[1], None) == pytest.approx(16, abs=1.5)
    assert FPL.FenceZ(0, GRINGER[0], GRINGER[1], GRINGER[2]) == pytest.approx(26.75, abs=1)


def test_from_the_inn_to_the_flight_master_up_the_steps_not_round_the_docks(game):
    lua, ns = game
    for start, sz in ((HIS_SPOT, None), (HIS_SPOT, 15.2), (INN[:2], INN[2])):
        r, pts, fz = _route(lua, ns, start, GRINGER[:2], sz, GRINGER[2])
        assert r.finePatch, start
        assert r.length < 80, (start, sz, r.length)  # (432 yd round the docks before)
        assert math.dist(pts[-1], GRINGER[:2]) < 3
        assert fz and fz[-1] > 20  # (up the tower, not under it)


def test_the_way_back_and_up_to_the_baron(game):
    lua, ns = game
    r, _pts, fz = _route(lua, ns, GRINGER[:2], INN[:2], GRINGER[2], INN[2])
    assert r.finePatch and r.length < 60 and fz[-1] == pytest.approx(15.5, abs=2)
    r, _pts, fz = _route(lua, ns, INN[:2], BARON[:2], INN[2], BARON[2])
    assert r.finePatch and r.length < 90 and fz[-1] > 25


def test_a_swim_in_the_bay_reaches_the_inn(game):
    # (the bay isn't fenced off: the water's edge doors let a swimmer in)
    lua, ns = game
    r, _pts, fz = _route(lua, ns, (-14330.0, 450.0), INN[:2], 0.0, INN[2])
    assert r.length < 300 and fz[-1] == pytest.approx(15.5, abs=2)


def test_with_fine_patches_off_there_is_no_fence(game):
    lua, ns = game
    st = ns.settings.gps
    try:
        st.finePatches = False
        assert ns.FinePatch.FenceAt(0, *HIS_SPOT) is None
    finally:
        st.finePatches = None


def test_ian_strom_up_his_building_is_walked_to_on_his_floor(game):
    # (test_world_coverage's stop up a building at its foot: the world grid alone no longer walks into the town's fence,
    # the patch does: from the tunnel road and the wharf)
    lua, ns = game
    IAN = (-14450.8, 509.7, 21.9)
    for start, sz in (((-14140.0, 390.0), None), ((-14298.2, 539.6), 8.9)):  # (the tunnel road in, the wharf)
        r, pts, fz = _route(lua, ns, start, IAN[:2], sz, IAN[2])
        assert math.dist(pts[-1], IAN[:2]) < 3, start
        assert fz and fz[-1] == pytest.approx(IAN[2], abs=2.5), (start, fz[-3:])


# 1.4.10 (Kooki3z): routes to Gringer ended about 4 yd under his platform, in the tower's room under it, and to Krazek
# the route never climbed. The patch's cell under each has two floors within CityGrid's FLOOR_Z (4 yd) of the NPC's
# height, the platform and the room 4 yd under it, and both were the walk's ends: the room's, nearer from below, won.
# CityGrid's FloorsNear keeps the floor nearest the height (OTHER_FLOOR_Z).
KRAZEK = (-14453.3, 501.5, 26.4)
IAN_STROM = (-14450.8, 509.7, 21.9)


def test_gringer_is_reached_on_his_platform_not_the_room_under_it(game):
    lua, ns = game
    for start, sz in ((INN[:2], INN[2]), (IAN_STROM[:2], IAN_STROM[2]), ((-14426.2, 527.3), 5.2)):
        r, pts, fz = _route(lua, ns, start, GRINGER[:2], sz, GRINGER[2])
        assert math.dist(pts[-1], GRINGER[:2]) < 3, start
        assert fz[-1] == pytest.approx(26.75, abs=1), (start, fz[-3:])  # (22.75 before: the room under him)
    # (and from him, the route starts on his platform)
    r, _pts, fz = _route(lua, ns, GRINGER[:2], INN[:2], GRINGER[2], INN[2])
    assert fz[0] == pytest.approx(26.75, abs=1), fz[:3]


def test_krazek_is_climbed_to(game):
    lua, ns = game
    for start, sz in ((IAN_STROM[:2], IAN_STROM[2]), (INN[:2], INN[2])):
        r, pts, fz = _route(lua, ns, start, KRAZEK[:2], sz, KRAZEK[2])
        assert math.dist(pts[-1], KRAZEK[:2]) < 3, start
        assert fz[-1] == pytest.approx(26.5, abs=1), (start, fz[-3:])  # (23 before: the floor under him)
        assert max(fz) - min(fz[:2]) > 3  # (it climbs)


def test_floors_near_keeps_the_floor_at_the_height_not_the_one_under_it(game):
    lua, ns = game
    FPL, CG, BG = ns.FinePatch, ns.CityGrid, ns.BuildingGrid
    reg = FPL.Region(0, *GRINGER[:2])
    p = next(q for q in reg.places.values() if q.v == 1002)
    c = FPL.Grid(p)
    lx, ly = BG.ToFrame(p, *GRINGER[:2])
    zs = sorted(f.z + p.z for f in CG.FloorsNear(c, lx, ly, GRINGER[2] - p.z).values())
    assert zs and min(zs) > 25, zs
