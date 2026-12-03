"""Blackwing Lair's stop at its way in (1.4.5, item 185, Kooki3z 2026-12-01: at the Orb of Command by Blackrock Spire's
door, "Straight, then arrive at Blackwing Lair in 18 yd / Below you, 148 yd down"). Its way in is through Blackrock
Spire, so its icon is the client's ghost spot (Data/Instances.lua's `ghost`) with no portal of its own on the continent:
the stop took the ground's height there, the mountain's. The ghost spot has the orb's height now (the game server's
Orb of Command, 287.8) and the stop takes it (Nav.EntranceGhostZ)."""

import math

import pytest

pytest.importorskip("lupa.lua51")

ORB = (-7662.9, -1218.7, 287.8)


@pytest.fixture(scope="module")
def game():
    from azerothgps.gameharness import start
    lua, ns = start()
    ns.Nav.FUN = False
    return lua, ns


def test_the_bwl_stop_has_the_orb_s_height(game):
    lua, ns = game
    G, N = ns.GPS, ns.Nav
    e = next(e for e in G.InstanceEntrances(0).values() if e.level == 20469)
    assert math.dist((e.x, e.y), ORB[:2]) < 2
    N.Clear()
    lua.execute("AGPS_T = (AGPS_T or 1000) + 60; AGPS_MAP = 1428; AGPS_POS = { -7640.0, -1210.0, 0 }")
    assert G.AddStopAt(e.x, e.y, e.name, e.cont)
    G.ConfirmRoute()
    d = N.stops[1]
    assert d.z == pytest.approx(ORB[2], abs=1.0)
    assert N.EntranceGhostZ(0, e.x, e.y) == pytest.approx(ORB[2], abs=0.1)
    N.Clear()


def test_every_entrance_stop_in_a_stacked_place_has_its_own_height(game):
    # (the dungeons' and raids' ways in over or under other floors: a portal's height, or the ghost spot's)
    lua, ns = game
    G, N = ns.GPS, ns.Nav
    for e in G.InstanceEntrances(0).values():
        if e.level in (20229, 20230, 20409, 20469):  # (Blackrock Mountain's four)
            t = N.EntrancePortalAt(e.cont, e.x, e.y)
            z = (t and t.z1) or N.EntranceGhostZ(e.cont, e.x, e.y)
            assert z is not None, str(e.name)
