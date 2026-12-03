"""The world grid never swims the deep sea the terrain grid closes (#1044).

QA: a level 20 Horde character from Menethil Harbor to Southshore's town
hall was routed Walk 1.3k + Swim 2.0k + Walk 173 yd, the strait #687/#692 closed. The world grid's bake read its water
from data/pass_<cont>_clean.npy, a September grid with no deep value (3) that nothing writes any more, so every bake
since gave the closed deep sea swim surfaces, and the world grid (on by default) found the strait swim the Router's own
walk (Passability, Data/Terrain.lua) never takes. The bake reads Data/Terrain.lua's grid now (worldgrid.water_grid).

Rebaked: from the Wetlands' coast (#692's starts) and Menethil Harbor to Southshore the world grid's routes swam about
500 yd far out at sea each; none now. Piers and docks count as shore for the deep-sea rule now (roads/terrain.py's
`dock_shore`, test_dock_shore_1044.py), so the water beside Menethil Harbor's docks stays open. Menethil Harbor to
Southshore at level 20 walks by Thandol Span once worked out again after the yes to Arathi (#1046's pricing)."""

import math

import pytest
from test_deep_water import COAST_STARTS, MALEB, _far_out, ground  # noqa: F401 (ground: the fixture)
from test_enemy_territory import _pts, trip  # noqa: F401 (trip: the fixture, on this module's game)

from azerothgps.gridcheck import DEC, WG_REP
from azerothgps.paths import ADDON_DIR

F_SWIM = 1  # (worldbake.F_SWIM)
MENETHIL = (-3792.0, -828.0)
SOUTHSHORE = (-859.6, -526.4)  # (the town hall)
THANDOL_SPAN = (-2380.0, -2504.0)  # (its deck over the gorge)
T = 533.33333


def _tokens(part, width):
    out, i, last = [], 0, None
    while i < len(part):
        if part[i] == WG_REP:
            out += [last] * (DEC[part[i + 1]] + 2)
            i += 2
        else:
            last = part[i:i + width]
            out.append(last)
            i += width
    return out


def _swim_cells(cont):
    """Every shipped world-grid swim surface's cell (gx, gy) on `cont` (the region folders' strings)."""
    import re

    head = (ADDON_DIR / "Data" / f"WorldGrid{cont}.lua").read_text(encoding="utf-8")
    per = int(re.search(r"\bper = (\d+)", head).group(1))
    out = set()
    for folder in sorted(ADDON_DIR.parent.glob(f"AzerothGPS_WG{cont}_*")):
        body = (folder / "Data.lua").read_text(encoding="utf-8")
        for k, s in re.findall(r'\n  \[(\d+)\] = "([^"]*)",', body):
            key = int(k)
            counts_s, recs_s = s.split("|")[:2]
            counts = [DEC[c] for c in _tokens(counts_s, 1)]
            recs = _tokens(recs_s, 2)
            tx, ty = key // 64, key % 64
            gx0, gy0 = (31 - ty) * per, (31 - tx) * per
            q = 0
            for ci, n in enumerate(counts):
                for _ in range(n):
                    if DEC[recs[q][0]] & F_SWIM:
                        out.add((gx0 + ci // per, gy0 + ci % per))
                    q += 1
            assert q == len(recs), (cont, key)
    return per, out


@pytest.mark.parametrize("cont", [0, 1])
def test_no_world_grid_swim_on_the_terrain_grids_deep_sea(cont):
    from azerothgps import worldgrid as W

    cells, tx0, ty0 = W.terrain_lua_grid(cont)
    per, swims = _swim_cells(cont)
    assert per == 64 and swims  # (the terrain grid's cells: one world-grid cell each)
    deep, water = [], 0
    for gx, gy in swims:
        x, y = (gx + 0.5) * T / per, (gy + 0.5) * T / per
        row, col = math.floor((32 - x / T - ty0) * 64), math.floor((32 - y / T - tx0) * 64)
        if 0 <= row < cells.shape[0] and 0 <= col < cells.shape[1]:
            v = int(cells[row, col])
            water += v == 1
            if v == 3:
                deep.append((round(x), round(y)))
    assert not deep, f"{len(deep)} swim surfaces over the closed deep sea, e.g. {sorted(deep)[:5]}"
    assert water > 0.9 * len(swims), (water, len(swims))  # (the swims are the terrain grid's water)


def test_the_bake_reads_the_shipped_terrain_grid_and_its_deep_cells():
    from azerothgps import worldgrid as W

    for cont in (0, 1):
        wg = W.water_grid(cont)
        assert wg is not False and 3 in set(wg[0].ravel().tolist())
        assert not W.terrain_water(wg, -2000.0, -1000.0)  # (the strait between the Wetlands and Hillsbrad: deep)


@pytest.fixture(scope="module")
def game():
    pytest.importorskip("lupa.lua51")
    from azerothgps.gameharness import start

    lua, ns = start()
    ns.Nav.FUN = False
    st = ns.settings.gps
    st.fastestOrder = False
    st.worldGrid, st.cityGrid = True, True
    ns.WorldGrid.Set(True)
    ns.CityGrid.Set(True)
    return lua, ns


def _grid_route(lua, ns, a, b):
    """The Router's route from a to b on the Eastern Kingdoms with the world grid on, settled (the searches pumped)."""
    R = ns.Router
    lua.execute("UnitFactionGroup = function() return 'Alliance', 'Alliance' end; AGPS_LEVEL = 60")
    ns.CharDB().faction = "Alliance"
    R.Reset()
    R.SYNC_WALKS = True
    now = lua.eval("function() return os.clock() * 1000 end")
    r = None
    for _ in range(80):
        r = R.Route(0, *a, *b, lua.table())
        if r and not r.pending:
            break
        while R.HasWork():
            R.Pump(now() + 50, now)
    assert r and not r.pending
    return r


@pytest.mark.parametrize("start", COAST_STARTS + [MENETHIL])
def test_on_the_world_grid_no_route_from_the_wetlands_swims_out_into_the_open_sea(game, ground, start):
    # (test_deep_water.py's rule for the Router alone, here with the world grid on: main's bake swam 470-520 yd of each)
    lua, ns = game
    assert ns.settings.gps.worldGrid
    r = _grid_route(lua, ns, start, MALEB)
    pts = _pts(r)
    out = 0.0
    for a, b in zip(pts, pts[1:]):
        d = math.dist(a, b)
        n = max(1, int(d / 10))
        out += sum(d / n for i in range(n)
                   if _far_out(ground, a[0] + (b[0] - a[0]) * (i + 0.5) / n, a[1] + (b[1] - a[1]) * (i + 0.5) / n))
    assert out < 50, (start, round(out), round(r.length))


def test_menethil_to_southshore_goes_by_land_on_the_world_grid(game, trip):
    # (the QA recipe's case: level 20 Horde, no flights; Arathi "too high" answered Yes).
    # Before the yes the coast's swim round Arathi and the road through it cost alike (#1046: LEVEL_FACTOR a yard of
    # either); worked out again after it, Arathi free and the swim still dear, the road through Arathi by Thandol
    # Span: 5.6k yd, no long swim (the rebake alone: 3.8k yd, 1.4k swum down the coast)
    from test_enemy_territory import _asks, _wet_yards

    lua, ns = game
    assert ns.settings.gps.worldGrid
    ns.settings.gps.useFlights = False
    try:
        trip(MENETHIL, SOUTHSHORE, "Horde", 20, known=[], rides=False, force=None)
        asks = _asks(lua)
        assert len(asks) == 1 and "Arathi" in str(asks[0].text), [str(a.text) for a in asks]
        asks[0].yes()
        trip.settle()
        ns.Router.Reset()
        ns.WorldGrid.Reset()
        ns.Nav.Invalidate(True, True)
        trip.settle()
        r = ns.Nav.route
        assert r and len(_asks(lua)) == 1, [str(a.text) for a in _asks(lua)]
        # (the route's own swim yards, not _wet_yards' longest run: Passability's water spans count the Wetlands'
        # marsh road too, 337 yd of it between -3437,-970 and -2962,-2104 walked, none swum)
        wet, longest = _wet_yards(ns, r)
        span = min(math.dist(p, THANDOL_SPAN) for p in _pts(r))
        assert (r.totalSwim or 0) < 300 and r.length > 5000 and span < 150, (r.length, r.totalSwim, wet, longest, span)
    finally:
        ns.settings.gps.useFlights = True
