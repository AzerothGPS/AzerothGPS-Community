"""The trip planner's lower bound (1.4.10, the ideas page's #14): N.Plan searches by the seconds so far plus
N.PlanBound's lower bound on the seconds left to the stop (A*), so places that can't help are never weighed. The plan
found is the same plan; only fewer places are weighed. Trips that walk to a flight master not yet learned and fly from it
(Flights' new flight masters) still plan."""
import math
import random

import pytest

from azerothgps import tripsweep as ts


@pytest.fixture(scope="module")
def game():
    pytest.importorskip("lupa.lua51")
    from azerothgps.gameharness import start

    lua, ns = start()
    ns.Nav.FUN = False
    return lua, ns


def _know(lua, ns, fac, masters):
    lua.execute(f"UnitFactionGroup = function() return '{fac}' end")
    ns.CharDB().faction = fac
    ns.CharDB().taxiNodes = lua.eval("{ [1415] = { nodes = { " + "".join(
        f"{{ nodeID = {m}, known = true }}," for m in masters) + " } }, [1414] = { nodes = { " + "".join(
        f"{{ nodeID = {m}, known = true }}," for m in masters) + " } } }")
    ns.Teleports.Changed()
    ns.Nav.FlightsChanged()


def _plan(lua, ns, cont, a, b, bound, direct=None):
    N = ns.Nav
    N.PLAN_BOUND = bound
    d = lua.eval(f"{{ x = {b[0]}, y = {b[1]}, cont = {cont} }}")
    legs, secs = N.Plan(cont, a[0], a[1], 7, d, None, direct)
    return (secs if secs is not None else math.inf), legs, int(N.lastPlanExpanded)


def test_the_same_plans_with_fewer_places_weighed(game):
    lua, ns = game
    rnd = random.Random(14)
    weighed = {True: 0, False: 0}
    try:
        for _ in range(30):
            cont, fac = rnd.choice((0, 1)), rnd.choice(("Horde", "Alliance"))
            masters = ts._masters(ns, cont, fac[0])
            _know(lua, ns, fac, [m for m in masters if rnd.random() < 0.6] or masters[:1])
            places = ts._places(ns, cont)
            a, b = rnd.choice(places), rnd.choice(places)
            for direct in (None, 300.0):
                plain, _, n0 = _plan(lua, ns, cont, a, b, False, direct)
                bound, _, n1 = _plan(lua, ns, cont, a, b, True, direct)
                assert bound == pytest.approx(plain, rel=1e-9, abs=1e-6), (a, b, direct)
                weighed[False] += n0
                weighed[True] += n1
    finally:
        ns.Nav.PLAN_BOUND = True
    assert weighed[True] < weighed[False] * 0.8, weighed


def test_a_walk_to_a_new_flight_master_then_the_flight_still_plans(game):
    lua, ns = game
    fac, cont = "Horde", 1
    pois = {int(p[5]): (float(p[2]), float(p[3])) for p in ns.Pois[cont].values() if p[1] == 1 and p[5]}
    masters = [m for m in ts._masters(ns, cont, "H") if m in pois]
    # (the start beside one not learned yet; the stop by the one farthest from it, learned)
    new = masters[0]
    far = max(masters[1:], key=lambda m: math.dist(pois[m], pois[new]))
    _know(lua, ns, fac, [m for m in masters if m != new])
    a = (pois[new][0] + 60, pois[new][1])
    b = (pois[far][0] + 60, pois[far][1])
    try:
        for bound in (False, True):
            secs, legs, _ = _plan(lua, ns, cont, a, b, bound)
            rides = [leg for leg in legs.values() if leg.ride]
            assert rides, "walked all the way"
            assert secs < math.dist(a, b) / 7, secs
    finally:
        ns.Nav.PLAN_BOUND = True


def test_the_bound_is_kept_for_the_trip(game):
    lua, ns = game
    N = ns.Nav
    masters = ts._masters(ns, 1, "H")
    _know(lua, ns, "Horde", masters)
    places = ts._places(ns, 1)
    a, b = places[0], places[-1]
    _plan(lua, ns, 1, a, b, True)
    n = N.planBounds.n
    _plan(lua, ns, 1, (a[0] + 30, a[1]), b, True)  # (the player on a bit: the same stop and places, the same bound)
    assert N.planBounds.n == n
