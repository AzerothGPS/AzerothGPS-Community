"""Stormwind's canal bridges walked, not swum (1.4.3 regression; Kooki3z 2026-11-29, his shot on his test client:
"seems all stormwind bridges now route as a swim"). The way out of a canal (test_canal_exit_143, CityGrid.WayOut) drew
its swim from the capital's own water cells (Data/Capitals.lua's stormwind_water, Nav.CapitalWaterSpans), and Nav's
SwimSpans looked at them for every walk piece starting over that water: a bridge is over it too, on the map, so each
bridge's piece was drawn wavy and timed and said as a swim. Now only the way out's own pieces are (Nav.WayOutPieces: a
part starting off the grid's floors in the water, while it keeps in the water). 1.4.2 walked them: no swim at all."""

import pytest

from azerothgps.gameharness import start

import test_sw_mage_portal_143 as SW

TRADE = (-8830.1, 625.5)  # (Data/Capitals.lua's district spots)
OLD_TOWN = (-8679.5, 430.9)
CUT_THROAT = (-8537.2, 575.2)
MAGE = (-8900.0, 820.0)  # (the Mage Quarter's street past its bridge)
# (the bridges' middles, over the canal: Trade -> Old Town, Old Town -> Cut-Throat Alley, Trade -> Mage Quarter)
TRIPS = {
    "old town": (TRADE, OLD_TOWN, (-8730.0, 537.0)),
    "cut-throat alley": (OLD_TOWN, CUT_THROAT, (-8598.0, 525.0)),
    "mage quarter": (TRADE, MAGE, (-8854.0, 740.0)),
}


@pytest.fixture(scope="module", params=[True, False], ids=["floor-commit", "no-floor-commit"])
def game(request):
    lua, ns = start()
    st = ns.settings.gps
    st.worldGrid, st.cityGrid = True, True
    ns.WorldGrid.Set(True)
    ns.CityGrid.Set(True)
    ns.Router.SYNC_WALKS, ns.Router.WARM = False, True
    ns.Nav.FUN = False
    ns.Nav.FLOOR_COMMIT = request.param  # (his test build: false)
    lua.execute("AGPS_LEVEL = 60; UnitFactionGroup = function() return 'Alliance' end;"
                "IsSwimming = function() return false end")
    ns.CharDB().faction = "Alliance"
    return lua, ns


def _trip(lua, ns, start_xy, stop_xy, name):
    N = ns.Nav
    N.Clear()
    lua.execute(f"AGPS_MAP = 1453; AGPS_POS = {{ {start_xy[0]}, {start_xy[1]}, 0 }}")
    N.SetStops(lua.eval(f"{{ {{ x = {stop_xy[0]}, y = {stop_xy[1]}, cont = 0, name = '{name}' }} }}"), False, "red")
    assert SW._frames(lua, ns, 3000, lambda: SW._settled(ns)) is not None
    return N.route


def _near(part, x, y, yd):
    p = list(part.pts.values())
    return any(((p[2 * i] - x) ** 2 + (p[2 * i + 1] - y) ** 2) ** 0.5 < yd for i in range(len(p) // 2))


@pytest.mark.parametrize("trip", list(TRIPS))
def test_the_bridge_is_walked_not_swum(game, trip):
    lua, ns = game
    a, b, bridge = TRIPS[trip]
    r = _trip(lua, ns, a, b, trip)
    parts = list(r.parts.values())
    assert any(_near(p, *bridge, 15) for p in parts), "the walk doesn't cross the bridge"
    swims = [(k, i) for k, p in enumerate(parts) for i in range(1, len(p.pts) // 2) if ns.Nav.SwimSpans(p, i)]
    assert swims == [], f"swum pieces {swims}"
    assert not r.swimYards
    assert r.length < 450  # (straight over the bridge, no way round)
