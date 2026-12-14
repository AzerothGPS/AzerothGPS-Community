"""1.4.12: the route's steps (Nav.Steps) worked out once a frame, not by each asker.

A map redraw asked for them three times (the panel's steps, how many there are, its size): with 10 stops ~11 ms of
each redraw on the slow client's clock with Kooki3z's saved data, the multi-stop walk's frames all near 16 ms. Now the
frame's first ask works them out and the others share it; again for another frame, route, stop list or speed. Tests
that route at once (SYNC_WALKS) work them out each time, as before."""

import pytest

from azerothgps.gameharness import start


@pytest.fixture(scope="module")
def trip():
    lua, ns = start()
    N = ns.Nav
    N.FUN = False
    lua.execute("AGPS_T = 1000")
    N.SetStops(lua.eval("{ { x = 1700, y = 300, cont = 0, name = 'A' }, { x = 1500, y = 600, cont = 0, name = 'B' } }"),
               False, "red")
    for _ in range(60):
        lua.execute("AGPS_T = AGPS_T + 3.5")
        ns.GPS.Update()
    assert N.route and len(N.Steps()) >= 2
    return lua, ns


def _count(lua, N):
    lua.execute("AGPS_STEPS_N = 0")
    was = N.StepsWork
    lua.globals().AGPS_WAS_STEPS = was
    N.StepsWork = lua.eval("function() AGPS_STEPS_N = AGPS_STEPS_N + 1 return AGPS_WAS_STEPS() end")
    return lambda: setattr(N, "StepsWork", was)


def _list(t):
    return [t[i] for i in range(1, len(t) + 1)]


def test_the_frames_askers_share_one_working_out(trip):
    lua, ns = trip
    N, R = ns.Nav, ns.Router
    R.SYNC_WALKS = True
    want = _list(N.Steps())
    R.WARM, R.SYNC_WALKS = True, False
    undo = _count(lua, N)
    try:
        lua.execute("AGPS_T = AGPS_T + 0.02")
        a = N.Steps()
        assert _list(N.Steps()) == _list(a) == want and N.StepsText(3) != ""
        assert lua.eval("AGPS_STEPS_N") == 1
        lua.execute("AGPS_T = AGPS_T + 0.02")  # (the next frame: again)
        N.Steps()
        assert lua.eval("AGPS_STEPS_N") == 2
        N.route.consumed = (N.route.consumed or 0) + 10  # (walked on in the frame: again)
        N.Steps()
        assert lua.eval("AGPS_STEPS_N") == 3
    finally:
        undo()
        R.WARM, R.SYNC_WALKS = False, True


def test_routing_at_once_works_them_out_each_time(trip):
    lua, ns = trip
    N, R = ns.Nav, ns.Router
    R.SYNC_WALKS = True
    undo = _count(lua, N)
    try:
        N.Steps()
        N.Steps()
        assert lua.eval("AGPS_STEPS_N") == 2
    finally:
        undo()
