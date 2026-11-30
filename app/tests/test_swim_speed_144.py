"""Swims weighed against the speed the player moves at on land (1.4.4; Kooki3z 2026-11-29: "does this consider other
speed increases? like if the player has Ghost Wolf the bridge might actually be faster because swim speed doesn't get
increased by movement speed buffs unless Aquatic Form"; "this should apply everywhere not just stormwind").

Every swim a route weighs (the world grid's rivers and lakes, the capitals' canals and lakes, Passability's water, the
plan's walk against a ride) takes one weight, Nav.SwimLandWeight: the land speed now (the plain run, a movement ability's
while it's on, a mount's while mounted) over the swim speed, which those don't raise. Mounted, each swim also costs the
remount (Nav.SwimEnterYd). Water walking and Aquatic Form: water as fast as land, as before. The weight changes only
once a new reading has held for SWIM_LAND_HOLD_S (Nav.CheckSwimLand), then the routes are worked out again."""

import pytest

from azerothgps.gameharness import start

import test_sw_mage_portal_143 as SW

# (Stormwind: the Trade District to the fishing dock his shot was by: across the canal on foot, 38 yd swum, 163 yd
# against 189 over the bridge; Kooki3z's own dock spot and the quay straight across it)
TRADE = (-8830.1, 625.5)
DOCK_FLOOR = (-8836.7, 772.7)
DOCK = (-8817.0, 792.0)
ACROSS = (-8812.0, 745.0)
# (Darnassus: Warrior's Terrace's way to the lake's south-east way out, 34 yd across a bay on foot)
DARN_A, DARN_B = (9950.0, 2316.7), (9969.2, 2589.9)
# (Redridge: across the water below Lakeshire's bridge, 100 yd from it: 101 yd swum on foot, 331 round by the bridge)
REDRIDGE_A, REDRIDGE_B = (-9430.0, -2180.0), (-9265.0, -2180.0)

MODES = {
    "foot": "",
    "ghost wolf": ("IsPlayerSpell = function(id) return id == 2645 end;"
                   "C_UnitAuras = { GetPlayerAuraBySpellID = function(id) if id == 2645 then return {} end end };"
                   "GetUnitSpeed = function() return 9.8, 9.8, 7, 4.7 end"),
    "mounted": "IsMounted = function() return true end; GetUnitSpeed = function() return 14, 14, 7, 4.7 end",
    "aquatic form": "IsPlayerSpell = function(id) return id == 1066 end",
}


def _game(mode):
    lua, ns = start()
    st = ns.settings.gps
    st.worldGrid, st.cityGrid = True, True
    ns.WorldGrid.Set(True)
    ns.CityGrid.Set(True)
    ns.Router.SYNC_WALKS, ns.Router.WARM = False, True
    ns.Nav.FUN = False
    lua.execute("AGPS_LEVEL = 60; UnitFactionGroup = function() return 'Alliance' end;"
                "IsSwimming = function() return false end")
    ns.CharDB().faction = "Alliance"
    if MODES[mode]:
        lua.execute(MODES[mode])
    ns.Nav.ForgetWaterFast()
    ns.Nav.ResetSpeeds()
    ns.Nav.SyncSwim()
    return lua, ns


@pytest.fixture(scope="module", params=list(MODES))
def game(request):
    lua, ns = _game(request.param)
    return request.param, lua, ns


def _trip(lua, ns, a, b, cont=0, ui_map=1453):
    N = ns.Nav
    N.Clear()
    lua.execute(f"AGPS_MAP = {ui_map}; AGPS_POS = {{ {a[0]}, {a[1]}, {cont} }}")
    N.SetStops(lua.eval(f"{{ {{ x = {b[0]}, y = {b[1]}, cont = {cont}, name = 'stop' }} }}"), False, "red")
    assert SW._frames(lua, ns, 4000, lambda: SW._settled(ns)) is not None
    return N.route


def test_the_one_swim_weight(game):
    mode, lua, ns = game
    want = {"foot": 1.5, "ghost wolf": 2.1, "mounted": 3.0, "aquatic form": 1.02}[mode]
    assert ns.WorldGrid.SwimWeight() == pytest.approx(want, abs=0.026)
    assert ns.Passability.SwimCost() == pytest.approx(want, abs=0.026)  # (the Router's and the prepared blocks' too)
    remount = ns.Nav.REMOUNT_S * 14 if mode == "mounted" else 0
    assert ns.WorldGrid.SwimEnterYd() == pytest.approx(ns.WorldGrid.SWIM_ENTER_YD + remount)


def test_stormwind_trade_district_to_the_dock(game):
    """Swum on foot and in Aquatic Form; over the bridge with Ghost Wolf or mounted."""
    mode, lua, ns = game
    r = _trip(lua, ns, TRADE, DOCK_FLOOR)
    if mode in ("foot", "aquatic form"):
        assert 25 < r.swimYards < 50 and r.length < 175
    else:
        assert not r.swimYards and r.length > 180


def test_his_dock_case_across_the_canal(game):
    """Straight across from his spot: still swum with Ghost Wolf (35 yd at 9.8 and 31 swum at 4.7 is 10 s, the bridge's
    139 yd 14 s); mounted, the remount and the swim at 4.7 against 139 yd at 14: over the bridge."""
    mode, lua, ns = game
    r = _trip(lua, ns, DOCK, ACROSS)
    if mode == "mounted":
        assert not r.swimYards and r.length > 120
    else:
        assert 25 < r.swimYards < 45 and r.length < 80


def test_darnassus_lake_bay(game):
    mode, lua, ns = game
    r = _trip(lua, ns, DARN_A, DARN_B, cont=1, ui_map=1457)
    if mode in ("foot", "aquatic form"):
        assert 25 < r.swimYards < 45 and r.length < 290
    else:
        assert not r.swimYards and r.length > 295


def test_redridge_across_the_water_by_lakeshires_bridge(game):
    """The world grid's swims: across on foot, round by the bridge with Ghost Wolf or mounted."""
    mode, lua, ns = game
    r = _trip(lua, ns, REDRIDGE_A, REDRIDGE_B, ui_map=1433)
    if mode in ("foot", "aquatic form"):
        assert r.swimYards > 80 and r.length < 200
    else:
        assert r.swimYards < 10 and r.length > 300


def test_a_form_toggled_changes_the_weight_only_once_held():
    lua, ns = _game("foot")
    N, WG = ns.Nav, ns.WorldGrid
    key0 = WG.CostKey()
    assert WG.SwimWeight() == pytest.approx(1.5, abs=0.026)
    _trip(lua, ns, TRADE, DOCK_FLOOR)
    wolf = MODES["ghost wolf"]
    lua.execute("AGPS_GUS, AGPS_IPS, AGPS_UA = GetUnitSpeed, IsPlayerSpell, C_UnitAuras")
    lua.execute(wolf)
    t = 5000.0

    def check(dt):
        lua.execute(f"AGPS_T = {t + dt}")  # (GetTime: the abilities and auras looked at again by it too)
        return N.CheckSwimLand()
    # (Ghost Wolf for a second, then off: nothing changes)
    assert not check(0) and not check(1)
    lua.execute("GetUnitSpeed, IsPlayerSpell, C_UnitAuras = AGPS_GUS, AGPS_IPS, AGPS_UA")
    assert not check(1.6)
    assert WG.SwimWeight() == pytest.approx(1.5, abs=0.026) and N.swimLandPending is None
    # (on, and held: the weight changes once, the route's worked out again, another cost key)
    lua.execute(wolf)
    assert not check(10)
    assert not check(11)
    assert check(12.1)
    assert N.route is None
    assert WG.SwimWeight() == pytest.approx(2.1, abs=0.026)
    assert WG.CostKey() != key0
    assert not check(13)  # (no more changes while it holds)
    r = _trip(lua, ns, TRADE, DOCK_FLOOR)
    assert not r.swimYards
