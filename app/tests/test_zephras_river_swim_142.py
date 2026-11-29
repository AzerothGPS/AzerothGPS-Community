"""Zephras Isle's rivers and lakes are in the world grid: a swim across the river by Shen'dar Highlands, not 960 yd round.

Kooki3z's screenshot, 2026-11-28: standing at the river's west bank at the east foot of Shen'dar Highlands, a stop by the
road west of Falaath Village (190 yd straight, across the river) was routed north round the highlands and back over the
bridge to the south-west, 959 yd (1.4.1 the same). The isle had no water in its grid at all: the bake's water came from
data/pass_<cont>_clean.npy, which only the two continents have, so the river (Data/Terrain.lua's water, 40-60 yd wide,
banks at its top's height) was a hole with no surface and no swim. The bake now takes Data/Terrain.lua's own grid there
(worldgrid.terrain_lua_grid); the isle's grid rebaked with its swims."""

import math

import pytest

pytest.importorskip("lupa")

ZEPHRAS = 2991
BANK = (3034.0, 1744.0)  # (the river's west bank, the east foot of Shen'dar Highlands)
STOP = (2880.0, 1630.0)  # (by the road west of Falaath Village)
RIVER = (3010.0, 1722.0)  # (the river between them: Data/Terrain.lua's water)
BEFORE_YD = 958.8  # (1.4.1's and the combined build's way round by the bridge)


@pytest.fixture(scope="module")
def game():
    from azerothgps.gameharness import start
    lua, ns = start()
    ns.Nav.FUN = False
    st = ns.settings.gps
    st.worldGrid, st.cityGrid = True, True
    ns.WorldGrid.Set(True)
    ns.CityGrid.Set(True)
    return lua, ns


def test_the_isles_terrain_grid_gives_the_bake_its_water():
    from azerothgps import worldgrid as W

    wg = W.water_grid(ZEPHRAS)
    assert wg is not False
    assert W.terrain_water(wg, *RIVER)
    assert not W.terrain_water(wg, *STOP) and not W.terrain_water(wg, 3034.0, 1800.0)  # (the stop; the highlands)
    cells = W.terrain_lua_grid(0)[0]
    assert 3 in set(cells.ravel().tolist())  # (a continent's far deep water stays its own value: never read as water)


def test_the_river_has_a_swim_surface(game):
    lua, ns = game
    WG = ns.WorldGrid
    c = WG.Cont(ZEPHRAS)
    got = WG.SurfacesAt(c, *RIVER)
    assert got, "no surface over the river"
    assert any(math.floor(s.f) % 2 == 1 for s in got.values()), [(s.z, s.f) for s in got.values()]


@pytest.mark.parametrize("side", ["Horde", "Alliance"])
def test_the_bank_to_falaath_village_swims_across(game, side):
    lua, ns = game
    R = ns.Router
    lua.execute(f"UnitFactionGroup = function() return '{side}', '{side}' end; AGPS_LEVEL = 60")
    ns.CharDB().faction = side
    R.Reset()
    R.SYNC_WALKS = True
    now = lua.eval("function() return os.clock() * 1000 end")
    r = None
    for _ in range(50):
        r = R.Route(ZEPHRAS, *BANK, *STOP, lua.table())
        if r and not r.pending:
            break
        while R.HasWork():
            R.Pump(now() + 50, now)
    assert r and not r.pending
    pts = [(r.pts[2 * i - 1], r.pts[2 * i]) for i in range(1, len(r.pts) // 2 + 1)]
    straight = math.dist(BANK, STOP)
    assert r.length <= 1.6 * straight, (r.length, pts)  # (959 yd before; the swim's way about 240)
    assert r.length < BEFORE_YD / 2
    # (no straight line over unchecked ground: never north of the bank or west round the highlands)
    assert max(p[0] for p in pts) < BANK[0] + 40 and max(p[1] for p in pts) < BANK[1] + 40, pts
