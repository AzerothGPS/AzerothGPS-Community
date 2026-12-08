"""The whole trip checked again on a timer (1.4.10, the ideas page's #11; SPF parity, the idea from Shortest Path
Forever, GPL-3, our own code): while following, every Nav.TRIP_RECHECK_SECONDS the trip is worked out again in a low
background job and swapped in only for a real saving, a tenth of the trip left or TRIP_RECHECK_SECS sooner, whichever
is less (Nav.TripBetter; real yards and rides, never the choosing costs). And a workable way first: while the route is
still worked out, the arrow follows the stand-in's rough path along the ways walkable now (Arrow.RoughPath), never its
straight line."""
import pytest

from test_map_redraw import game  # noqa: F401

A, B = (-441.0, -2596.0), (-956.0, -3754.0)  # (the Crossroads to Ratchet)


def _cost(ns, r):
    _, walk = ns.Nav.Speeds()
    return ns.Nav.RouteCost(r, walk)


def test_trip_better_takes_a_tenth_or_30_seconds_whichever_is_less(game):
    lua, ns = game
    N = ns.Nav
    walk = 7
    cur = lua.eval("{ totalYards = 7000, totalRide = 0 }")  # (1000 s)

    def new(yd, ride=0):
        return lua.eval(f"{{ totalYards = {yd}, totalRide = {ride} }}")

    assert N.TRIP_RECHECK_SHARE == 0.1 and N.TRIP_RECHECK_SECS == 30
    assert N.TripBetter(cur, new(7000 - 30 * walk), walk)  # (30 s sooner: under a tenth, taken)
    assert not N.TripBetter(cur, new(7000 - 29 * walk), walk)
    short = lua.eval("{ totalYards = 700, totalRide = 0 }")  # (100 s left: a tenth, 10 s)
    assert N.TripBetter(short, new(700 - 10 * walk), walk) and not N.TripBetter(short, new(700 - 9 * walk), walk)
    assert N.TripBetter(cur, new(0, 900), walk) and not N.TripBetter(cur, new(0, 990), walk)  # (rides count, real)
    assert not N.TripBetter(cur, cur, walk)


@pytest.fixture
def following(game):  # noqa: F811
    lua, ns = game
    N, R = ns.Nav, ns.Router
    st = ns.settings.gps
    saved = (st.useFlights, N.TRIP_RECHECK_SYNC)
    st.useFlights = False
    N.Clear()
    lua.execute(f"AGPS_POS = {{ {A[0]}, {A[1]}, 1 }}")
    N.SetStops(lua.eval(f"{{ {{ x = {B[0]}, y = {B[1]}, cont = 1, name = 'stop' }} }}"), False, "red")
    N.Invalidate(True, True)
    r = N.Route(A[0], A[1], 1)
    assert r and not r.pending
    N.TRIP_RECHECK_SYNC = True
    yield lua, ns, r
    st.useFlights, N.TRIP_RECHECK_SYNC = saved
    N.Clear()
    N.route = None


def _due(lua, ns, at):
    lua.execute(f"AGPS_T = {at}")
    return ns.Nav.TripRecheckDue(at, 1, False)


def test_a_route_clearly_worse_than_the_trip_worked_out_again_is_swapped(following):
    lua, ns, r = following
    N = ns.Nav
    t0 = float(lua.eval("AGPS_T"))
    N.route.base.totalYards = N.route.base.totalYards + 2000  # (as if the trip had got much slower than another way now)
    assert not _due(lua, ns, t0)  # (armed: the first check a while from now)
    assert not _due(lua, ns, t0 + N.TRIP_RECHECK_SECONDS - 1)
    assert _due(lua, ns, t0 + N.TRIP_RECHECK_SECONDS + 0.1)
    assert N.route.totalYards < r.totalYards + 100 and (N.stats.tripRecheckSwaps or 0) >= 1, (str(N.lastTripRecheck), dict(N.stats))


def test_a_small_saving_keeps_the_route(following):
    lua, ns, r = following
    N = ns.Nav
    t0 = float(lua.eval("AGPS_T"))
    shown = N.route
    shown.base.totalYards = shown.base.totalYards + 20  # (20 yd: about 3 s, under both bars)
    kept = N.stats.tripRechecksKept or 0 if N.stats else 0
    _due(lua, ns, t0)
    assert _due(lua, ns, t0 + N.TRIP_RECHECK_SECONDS + 0.1)
    assert lua.eval("rawequal")(N.route, shown) and N.stats.tripRechecksKept == kept + 1


def test_not_while_the_route_is_a_stand_in_or_a_way_back_on(following):
    lua, ns, r = following
    N = ns.Nav
    t0 = float(lua.eval("AGPS_T"))
    N.route.pending = True
    assert not _due(lua, ns, t0) and not _due(lua, ns, t0 + 100)
    N.route.pending = None
    N.route.rejoined = "way"
    assert not _due(lua, ns, t0 + 200) and not _due(lua, ns, t0 + 300)
    N.route.rejoined = None
    N.TRIP_RECHECK_SYNC = False  # (the tests' own synchronous searches: off unless asked)
    assert not _due(lua, ns, t0 + 400) and not _due(lua, ns, t0 + 500)


def test_the_arrow_follows_the_rough_sketch_never_the_straight_line(game):  # noqa: F811
    lua, ns = game
    A_ = ns.Arrow
    sketch = lua.eval("{ parts = { { sketch = true, pts = { 0, 0, 10, 0, 20, 5 } } } }")
    assert list(A_.RoughPath(sketch).values()) == [0, 0, 10, 0, 20, 5]
    line = lua.eval("{ parts = { { sketch = true, unknown = true, pts = { 0, 0, 20, 5 } } } }")
    assert A_.RoughPath(line) is None
    assert A_.RoughPath(lua.eval("{ parts = { { pts = { 0, 0, 20, 5 } } } }")) is None
    assert A_.RoughPath(None) is None
