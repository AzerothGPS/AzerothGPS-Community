"""Swims across the capitals' canals and lakes (1.4.4; Kooki3z 2026-11-29, in Stormwind by the fishing dock between the
Mage Quarter's and the Trade District's canals, near 53.6, 70.9: the route walked round over the bridge where swimming
straight across the canal to the other side looked faster). Swimming is about 2/3 of a run, so a crossing wins when the
walk round is more than about 1.5 times as long.

The city grid's walks now go into the water from any floor at its edge (CityGrid.SwimOut), swim straight across, and
climb out only at the water's ways out (CityGrid.WaysOut: Data/Capitals.lua's, from the city's collision: the floor
beside the water at most 1 yd over its surface; steps, docks, low banks, never a canal's wall). The swim is drawn, timed
and said as one (Nav.SwimSpans, CityGrid.SwimPiece). The bridges are still walked (test_sw_bridges_143) and the way out
of a canal still swum (test_canal_exit_143)."""

import pytest

from azerothgps.gameharness import start

import test_sw_mage_portal_143 as SW

# (his spot by the dock, 53.6, 70.9 on Stormwind's map: Data/Maps.lua's bounds; the Trade District's quay straight
# across the canal from it; the bridge the walk took round, Trade District -> Mage Quarter, test_sw_bridges_143's)
DOCK = (-8817.0, 792.0)
ACROSS = (-8812.0, 745.0)
BRIDGE = (-8854.0, 740.0)
OLD_TOWN = (-8679.5, 430.9)
# (Darnassus's lake, by its north shore: two of its ways out, 71 yd apart across a bay)
LAKE_A = (10044.0, 2344.0)
LAKE_B = (10032.0, 2414.0)

# The ways out of the water a swim climbs out at (CityGrid.WaysOut from Data/Capitals.lua, with the city grid's floors at
# them): x, y, and the floor's height, by city. Left out: a way out whose floor is under the water's surface (Stormwind's
# harbor's two at 90-92, the harbor at 94), one swum to only from another way out (Stormwind's (-8842, 970), (-8846,
# 974), Darnassus's (10026, 2374) has no floor of the grid near), and Thunder Bluff's (-956, 258) by a pool over it.
WAYS_OUT = {
    "Stormwind City": [(-8592, 646, 96), (-8658, 910, 96), (-8666, 906, 96), (-8748, 1114, 94), (-8754, 1120, 94),
                       (-8756, 534, 96), (-8760, 1094, 94), (-8762, 528, 96), (-8790, 758, 96), (-8798, 756, 96),
                       (-8834, 774, 96), (-8838, 966, 96), (-8840, 772, 96), (-8844, 770, 96)],
    "Darnassus": [(10044, 2344, 1314), (10032, 2414, 1314), (9970, 2590, 1314), (9912, 2500, 1314),
                  (9894, 2374, 1314), (9888, 2370, 1314), (9876, 2366, 1314), (9870, 2364, 1314), (9832, 2374, 1314),
                  (9820, 2374, 1314), (9810, 2364, 1314), (9644, 2530, 1332), (9624, 2518, 1334), (9620, 2528, 1334)],
    "Orgrimmar": [(1975, -4681, 24), (1997, -4635, 24), (1941, -4657, 26), (1539, -4191, 40), (1475, -4149, 40)],
    "Thunder Bluff": [(-1260, 76, 128), (-1276, 106, 128), (-1276, 94, 128)],
}


def _game(faction="Alliance"):
    lua, ns = start()
    st = ns.settings.gps
    st.worldGrid, st.cityGrid = True, True
    ns.WorldGrid.Set(True)
    ns.CityGrid.Set(True)
    ns.Router.SYNC_WALKS, ns.Router.WARM = False, True
    ns.Nav.FUN = False
    lua.execute(f"AGPS_LEVEL = 60; UnitFactionGroup = function() return '{faction}' end;"
                "IsSwimming = function() return false end")
    ns.CharDB().faction = faction
    return lua, ns


@pytest.fixture(scope="module")
def game():
    return _game()


def _trip(lua, ns, a, b, cont=0, ui_map=1453):
    N = ns.Nav
    N.Clear()
    lua.execute(f"AGPS_MAP = {ui_map}; AGPS_POS = {{ {a[0]}, {a[1]}, {cont} }}")
    N.SetStops(lua.eval(f"{{ {{ x = {b[0]}, y = {b[1]}, cont = {cont}, name = 'stop' }} }}"), False, "red")
    assert SW._frames(lua, ns, 3000, lambda: SW._settled(ns)) is not None
    return N.route


def _swims(ns, r):
    """The route's swum pieces: (part, piece, its start, its end)."""
    out = []
    for k, p in r.parts.items():
        pts = list(p.pts.values())
        for i in range(1, len(pts) // 2):
            if ns.Nav.SwimSpans(p, i):
                out.append((k, i, (pts[2 * i - 2], pts[2 * i - 1]), (pts[2 * i], pts[2 * i + 1])))
    return out


def _near(r, x, y, yd):
    for p in r.parts.values():
        pts = list(p.pts.values())
        if any(((pts[2 * i] - x) ** 2 + (pts[2 * i + 1] - y) ** 2) ** 0.5 < yd for i in range(len(pts) // 2)):
            return True
    return False


def _secs(ns, r):
    return ns.Nav.TripSecs(r.walkYards, r.swimYards, r.rideSeconds, 7)


def _without_swims(lua, ns, fn):
    """fn() with the city grid's swims off (CityGrid.Water: none), its walks searched again."""
    CG = ns.CityGrid
    water = CG.Water
    CG.Water = lua.eval("function() return false end")
    CG.routes, CG.order = lua.table(), lua.table()
    try:
        return fn()
    finally:
        CG.Water = water
        CG.routes, CG.order = lua.table(), lua.table()


def test_the_ways_out_listed(game):
    """The climb-out spots: the data's ways out with the grid's floors at them, every floor at the water's height (no
    more than CLIMB_Z over the way out, which is at most 1 yd over the water: no canal wall), none under it."""
    lua, ns = game
    CG = ns.CityGrid
    for name, want in WAYS_OUT.items():
        w = CG.Water(CG.City(name))
        assert w, name
        got = [(int(e.x), int(e.y), int(e.z)) for e in w.exits.values()]
        assert got == want, name
        for e in w.exits.values():
            assert e.z <= e.lvl + 1.5, (name, e.x, e.y)  # (the data's: at most 1 yd over the water, heights rounded)
            floors = list(e.floors.values())
            assert floors, (name, e.x, e.y)
            for f in floors:
                assert e.lvl - CG.CLIMB_UNDER_Z <= f.z <= e.lvl + 1.5 + CG.CLIMB_Z, (name, e.x, e.y, f.z)
                assert ((f.x - e.x) ** 2 + (f.y - e.y) ** 2) ** 0.5 <= CG.CLIMB_R
    for name in ("Ironforge", "Undercity"):  # (no water to swim)
        assert not CG.Water(CG.City(name))


def test_his_dock_case_swims_across_the_canal(game):
    lua, ns = game
    r = _trip(lua, ns, DOCK, ACROSS)
    sw = _swims(ns, r)
    assert len(sw) == 1, sw
    assert 15 < r.swimYards < 50
    assert not _near(r, *BRIDGE, 15)  # (not round over the bridge)
    # (out of the water at a way out: the Trade District's steps)
    _, _, _, (ox, oy) = sw[0]
    exits = ns.CityGrid.Water(ns.CityGrid.City("Stormwind City")).exits.values()
    assert min(((e.x - ox) ** 2 + (e.y - oy) ** 2) ** 0.5 for e in exits) <= ns.CityGrid.SWIM_OUT_YD + ns.CityGrid.CLIMB_R
    secs, length = _secs(ns, r), r.length
    # (the walk round, the swims off: over the bridge, more than twice as long, and slower even at the swim's speed)
    rw = _without_swims(lua, ns, lambda: _trip(lua, ns, DOCK, ACROSS))
    assert not _swims(ns, rw) and not rw.swimYards
    assert _near(rw, *BRIDGE, 15)
    assert rw.length > 1.5 * length
    assert _secs(ns, rw) > secs + 5
    # (said as a swim: "Swim 33 yd", then the walk)
    r = _trip(lua, ns, DOCK, ACROSS)
    steps = list(ns.Nav.Steps().values())
    assert any(str(s).startswith("Swim") for s in steps), steps


def test_back_across_the_same_way(game):
    lua, ns = game
    r = _trip(lua, ns, ACROSS, DOCK)
    assert len(_swims(ns, r)) == 1
    assert 15 < r.swimYards < 50
    assert not _near(r, *BRIDGE, 15)
    assert r.length < 100


def test_a_longer_trip_swims_only_where_it_saves_time(game):
    """From the dock to Old Town: the swim across, then the Trade District's streets; faster than over the bridge."""
    lua, ns = game
    r = _trip(lua, ns, DOCK, OLD_TOWN)
    assert len(_swims(ns, r)) == 1 and r.swimYards < 50
    secs = _secs(ns, r)
    rw = _without_swims(lua, ns, lambda: _trip(lua, ns, DOCK, OLD_TOWN))
    assert _secs(ns, rw) > secs


def test_swimming_left_out_walks_round(game):
    """Options > Routing's "Allow swimming" off (or a swim removed from the trip): over the bridge, no swim."""
    lua, ns = game
    st = ns.settings.gps
    st.allowSwim = False
    try:
        ns.Nav.SyncSwim()
        r = _trip(lua, ns, DOCK, ACROSS)
        assert not _swims(ns, r) and not r.swimYards
        assert _near(r, *BRIDGE, 15)
    finally:
        st.allowSwim = True
        ns.Nav.SyncSwim()
    r = _trip(lua, ns, DOCK, ACROSS)
    assert len(_swims(ns, r)) == 1


def test_every_swim_climbs_out_at_a_way_out(game):
    """Each swim the searches found (CityGrid's water links) ends on a way out's floor and starts at the water's edge no
    higher than SWIM_IN_Z over it."""
    lua, ns = game
    CG = ns.CityGrid
    _trip(lua, ns, DOCK, OLD_TOWN)
    c = CG.City("Stormwind City")
    w = CG.Water(c)
    floors = {f.s: e for e in w.exits.values() for f in e.floors.values()}
    links = list(w.links.values())
    assert links
    for L in links:
        e = floors.get(L.b)
        assert e is not None, (L.pts[1][1], L.pts[1][2])
        assert L.pts[1][3] <= e.lvl + CG.SWIM_IN_Z
        assert L.pts[1][3] >= e.lvl - CG.SWIM_UNDER_Z


def test_darnassus_lake_swims_across_a_bay():
    lua, ns = _game()
    r = _trip(lua, ns, LAKE_A, LAKE_B, cont=1, ui_map=1457)
    assert len(_swims(ns, r)) == 1
    assert 40 < r.swimYards < 75
    secs, length = _secs(ns, r), r.length
    rw = _without_swims(lua, ns, lambda: _trip(lua, ns, LAKE_A, LAKE_B, cont=1, ui_map=1457))
    assert rw.length > 1.5 * length and _secs(ns, rw) > secs
