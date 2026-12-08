"""Fly instead of a long walk (1.4.10, item 4, Kooki3z approved): Options > Routing's slider (gps.flyAllowance, minutes,
0 to 10, default 2) lets a way with a flight win the ride check (Nav's CompareRide) when it's up to that much slower than
walking all the way, never by more than N.FLY_ALLOW_SHARE of the walk's own time (Nav.FlyAllowance). It changes the
choice only: the times weighed and shown are the way's own.

The trip: a Horde level 60 character in Brill, Undercity's and Tarren Mill's flight masters known, to a stop in the
south of Silverpine by the Hillsbrad border: walked all the way about 398 s, by Undercity's lift and the flight to
Tarren Mill about 451 s.
"""

import pytest

pytest.importorskip("lupa.lua51")

BRILL = (2250.0, 290.0)
STOP = (800.0, -400.0)
KNOWN = (10, 11, 13, 20)  # (The Sepulcher, Undercity, Tarren Mill, Grom'gol)


@pytest.fixture(scope="module")
def game():
    from azerothgps.gameharness import start

    lua, ns = start()
    ns.Nav.FUN = False
    ns.settings.gps.fastestOrder = False
    lua.execute("AGPS_NS.GPS.Confirm = function() return true end")
    return lua, ns


def ns_share(game):
    return game[1].Nav.FLY_ALLOW_SHARE


def _trip(game, allowance, use_flights=True):
    """The route the addon settles on from Brill to STOP with the allowance at `allowance` minutes: (the ride check's
    line, the route's rides' kinds, the route)."""
    lua, ns = game
    N, st = ns.Nav, ns.settings.gps
    cdb = ns.CharDB()
    st.avoidHostile = True
    st.useFlights = use_flights
    st.flyAllowance = allowance
    lua.execute("AGPS_LEVEL = 60")
    cdb.faction = "Horde"
    cdb.taxiNodes = lua.eval("{ [1415] = { nodes = { " + "".join(
        f"{{ nodeID = {n}, known = true }}, " for n in KNOWN) + "} } }")
    ns.Teleports.Changed()
    N.FlightsChanged()
    N.Clear()
    ns.Router.Reset()
    lua.execute(f"AGPS_MAP = 1420; AGPS_POS[1], AGPS_POS[2], AGPS_POS[3] = {BRILL[0]}, {BRILL[1]}, 0")
    N.SetStops(lua.eval(f"{{ {{ x = {STOP[0]}, y = {STOP[1]}, cont = 0, name = 'stop' }} }}"), False, "red")
    N.Invalidate(True, True)
    ns.GPS.Follow()
    for _ in range(60):
        lua.execute("AGPS_T = AGPS_T + 0.5")
        ns.GPS.Update()
    r = N.route
    kinds = [str(leg.ride[8]) for leg in r.legs.values() if leg.ride] if r and r.legs else []
    return str(N.lastRideCheck), kinds, r


def test_the_setting_is_two_minutes_by_default_with_a_new_tagged_slider_under_use_flight_paths(game):
    lua, ns = game
    assert ns.DEFAULTS.gps.flyAllowance == 2
    assert ns.Nav.FLY_ALLOW_MAX == 10
    ns.Options.Show()
    keys = [str(c.key) for c in ns.Options.settingControls.values()]
    assert keys.count("flyAllowance") == 1
    assert keys.index("flyAllowance") == keys.index("useFlights") + 1
    assert str(ns.Options.NEW_TAGS.flyAllowance) == "1.4.10"


def test_the_allowance_is_capped_by_a_share_of_the_walk_and_only_for_a_flight(game):
    lua, ns = game
    N, st = ns.Nav, ns.settings.gps
    flight = lua.eval("{ { walk = true }, { ride = { 0, 0, 0, 0, 0, 0, 300, 'flight' } } }")
    boat = lua.eval("{ { walk = true }, { ride = { 0, 0, 0, 0, 0, 0, 300, 'boat' } } }")
    st.useFlights = True
    st.flyAllowance = 2
    assert N.FlyAllowance(flight, 3600) == 120  # (a long walk: the whole 2 minutes)
    assert N.FlyAllowance(flight, 240) == 60  # (a 4-minute walk: a quarter of it)
    assert N.FlyAllowance(boat, 3600) == 0  # (a boat isn't a flight)
    assert N.FlyAllowance(flight, lua.eval("math.huge")) == 0  # (no walk to weigh against)
    st.flyAllowance = 25
    assert N.FlyAllowanceMinutes() == 10  # (clamped to the slider's top)
    st.flyAllowance = 0
    assert N.FlyAllowance(flight, 3600) == 0
    st.flyAllowance = 5
    st.useFlights = False
    assert N.FlyAllowance(flight, 3600) == 0  # (flights off: nothing to allow)
    st.useFlights = True
    st.flyAllowance = 2


def test_off_the_walk_wins_as_before(game):
    said, kinds, r = _trip(game, 0)
    assert said.endswith(": walk") or ": walk " in said, said
    assert "fly allowance" not in said
    assert "flight" not in kinds


@pytest.mark.parametrize("minutes", [2, 10])
def test_on_the_slightly_slower_flight_wins_and_its_time_is_its_own(game, minutes):
    said, kinds, r = _trip(game, minutes)
    assert ": rides" in said and "fly allowance" in said, said
    assert "flight" in kinds
    # (the times stay the way's own: the rides' line weighs more than the walk's, and the route's rides are the flight's)
    import re
    walk = float(re.search(r"walk routed (\d+)s", said).group(1))
    rides = float(re.search(r"with rides (\d+)s", said).group(1))
    assert rides > walk and rides - walk <= min(minutes * 60, walk * ns_share(game))


def test_flights_off_the_slider_is_grayed_and_the_walk_wins(game):
    lua, ns = game
    said, kinds, r = _trip(game, 10, use_flights=False)
    assert "flight" not in kinds
    ns.Options.Show()
    c = [c for c in ns.Options.settingControls.values() if str(c.key) == "flyAllowance"][0].control
    ns.Options.Refresh()
    assert c.agpsOn is False
    ns.settings.gps.useFlights = True
    ns.Options.Refresh()
    assert c.agpsOn is True


def test_the_flight_masters_flyout_has_it(game):
    lua, ns = game
    keys = list(ns.GPS.MENU_FLYOUTS.layer_taxi["keys"].values())
    assert keys.index("flyAllowance") == keys.index("useFlights") + 1
