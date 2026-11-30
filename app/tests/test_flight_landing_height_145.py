"""A flight's landing is at its flight master's height (Kooki3z 2026-11-30, 1.4.5 test build, a level 30 Horde hunter at
Freewind Post's wind rider master, the stop Innkeeper Pala up on Thunder Bluff: "why is this faster than flying to
thunderbluff directly?", then "the fastest now is no flight path which makes no sense": a 6.2k yd walk, 10m 54s, down
Freewind's lift, through the Barrens and Mulgore and up the lift, or a flight to Camp Taurajo and the run from there).

The direct flight is 6,690 yd, 224 s with the take-off. Its rows had no heights at their ends, so the ride check
searched the walk from Thunder Bluff's landing (Tal, 177 yd up on the bluff) from the ground under it, found no way up
within the side walk's cap and weighed it as never arriving: every plan landing there lost. The rows now carry the
flight masters' heights (z1, z2: their shipped NPCs', Layers.FlightMasterNear)."""

import pytest

THUNDER_BLUFF, ORGRIMMAR, CROSSROADS, SUN_ROCK, FREEWIND, CAMP_TAURAJO = 22, 23, 25, 29, 30, 77
KNOWN = (THUNDER_BLUFF, ORGRIMMAR, CROSSROADS, SUN_ROCK, FREEWIND, CAMP_TAURAJO)
NYSE = (-5407.1, -2419.6, 89.7)  # (Freewind Post's wind rider master)
PALA = (-1300.3, 38.5, 129.3)  # (Innkeeper Pala, Thunder Bluff)


@pytest.fixture(scope="module")
def game():
    pytest.importorskip("lupa.lua51")
    from azerothgps.gameharness import start
    lua, ns = start(saved="UnitFactionGroup = function() return 'Horde', 'Horde' end; AGPS_LEVEL = 30\n")
    ns.Nav.FUN = False
    cdb = ns.CharDB()
    cdb.faction = "Horde"
    nodes = "".join(f"{{ nodeID = {n}, known = true }}, " for n in KNOWN)
    cdb.taxiNodes = lua.eval(f"{{ [1414] = {{ nodes = {{ {nodes} }} }} }}")
    ns.Nav.FlightsChanged()
    return lua, ns


def _route(lua, ns, stop):
    N, G = ns.Nav, ns.GPS
    x, y, z = NYSE
    lua.execute(f"AGPS_MAP = 1441; AGPS_POS = {{ {x}, {y}, 1, {z} }}")
    sx, sy, sz = stop
    N.SetStops(lua.eval(f"{{ {{ x = {sx}, y = {sy}, z = {sz}, cont = 1 }} }}"), False, "red")
    for _ in range(40):
        lua.execute("AGPS_T = (AGPS_T or 1000) + 0.5")
        G.Update()
    return N.route


def test_the_flights_landing_at_thunder_bluff_is_up_on_the_bluff(game):
    lua, ns = game
    assert ns.Nav.FlightMasterZ(lua.eval("{ 1, -1197.2, 29.7 }")) == pytest.approx(177.0)


def test_every_flight_master_has_a_landing_height(game):
    # (its NPC's, Moonglade's gossip-only ones too; the Eastern Plaguelands' towers, with none shipped: the ground's)
    lua, ns = game
    N = ns.Nav
    missing = []
    for cont, lst in ns.Pois.items():
        for p in lst.values():
            if p[1] == 1 and N.FlightMasterZ(lua.table(cont, p[2], p[3])) is None:
                missing.append(str(p[4]))
    assert not missing, missing
    assert N.FlightMasterZ(lua.table(1, 7787.7, -2404.1)) == pytest.approx(489.6)  # (Bunthen Plainswind)


def test_from_freewind_to_an_inn_on_thunder_bluff_the_route_flies_there_directly(game):
    lua, ns = game
    r = _route(lua, ns, PALA)
    assert r is not None
    rides = [r.legs[i].ride for i in range(1, len(r.legs) + 1) if r.legs[i].ride]
    assert len(rides) == 1, ns.Nav.lastRideCheck  # (was: no ride, the walk all the way, 6.2k yd)
    assert rides[0][8] == "flight" and "Thunder Bluff" in str(rides[0][10]), str(rides[0][10])
    assert rides[0].z2 == pytest.approx(177.0)
    assert r.totalYards < 1000, r.totalYards  # (the walk from Tal to Pala, not across the Barrens)
