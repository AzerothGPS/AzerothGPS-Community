"""A route's turns (Turns.Ahead: the maneuvers the arrow and the map's panel say) are never worked out in a frame of the
game's (the stutter sweep, 2026-12-09, Kooki3z: "it's ok if loading takes a bit longer, not having fps drop for players
is more important").

In the sweep's runs (the slow client's instruction clock), each new route's turns, stairs, places and bridges were looked
up in the arrow's OnUpdate: 90-100 ms and 15 MB a time walking Thousand Needles, 150-200 ms and 26-33 MB in Orgrimmar,
at the route's start, at every reroute and after the events that work the route out again (the bags, the spells, a
fight's end). Kooki3z's own StutterAlert reports had AzerothGPS's OnUpdate allocating 1-17 MB in one frame, out of
combat, walking. Now:

- in the game, worked out in a background job (Turns.Later, the Router's queue, ahead of the searches), pausing as it
  goes; the arrow shows the last ones meanwhile, a few frames;
- every road query of the frame's own work (each stretch's stairs, junctions and bridges asks) no longer makes the road
  network's key again (Router's GraphKey: the faction through ns.CharDB, the elite areas' level, the camps): kept for
  the frame. It was half of the turns' time.

The tests' way (synchronous): at once, the same maneuvers as before."""

import pytest

from test_frame_budget import _VM_CLOCK, VM_HOOK, VM_PER_MS

START = (2254.0, 293.0)  # (Brill: a 1.9k yd walk east, through Tirisfal and past the Bulwark)
STOP = (2900.0, -500.0)
FRAME_MS = 16


@pytest.fixture(scope="module")
def game():
    pytest.importorskip("lupa.lua51")
    from azerothgps.gameharness import start
    lua, ns = start(pre='UnitFactionGroup = function() return "Horde", "Horde" end; AGPS_LEVEL = 30')
    ns.CharDB().faction = "Horde"
    ns.Nav.FUN = False
    lua.execute(f"AGPS_MAP = 1420; AGPS_POS = {{ {START[0]}, {START[1]}, 0 }}; AGPS_T = 1000")
    ns.Nav.SetStops(lua.eval(f"{{ {{ x = {STOP[0]}, y = {STOP[1]}, cont = 0, name = 'there' }} }}"), False, "red")
    assert ns.Nav.Route(START[0], START[1], 0) is not None
    assert ns.Nav.route is not None
    return lua, ns


def _drain(lua, ns):
    lua.eval("function(R) while R.HasWork() do R.Pump(math.huge, function() return 0 end) end end")(ns.Router)


def _words(ms):
    return [(str(m.kind), str(m.text or ""), round(float(m.dist), 1)) for m in ms.values()]


def _timed(lua, f, *args):
    undo = lua.eval(_VM_CLOCK)(VM_PER_MS, VM_HOOK)
    try:
        a = lua.eval("AGPS_VM")
        out = f(*args)
        return out, (lua.eval("AGPS_VM") - a) / VM_PER_MS
    finally:
        undo()


def test_the_turns_of_a_new_route_are_worked_out_in_the_background(game):
    lua, ns = game
    T, R, N = ns.Turns, ns.Router, ns.Nav
    route = N.route
    T.Forget()
    want = _words(T.Ahead(route, "there")[1])  # (the tests' way: at once)
    assert len(want) >= 2
    T.Forget()
    runs = T.aheadRuns
    R.WARM, R.SYNC_WALKS = True, False
    try:
        (_, ms), took = _timed(lua, lambda: tuple(lua.eval("function(T, r) return { T.Ahead(r, 'there') } end")(T, route).values()))
        assert T.aheadRuns == runs, "a new route's turns worked out in the frame"
        assert took < FRAME_MS, f"the arrow's turns took {took:.0f} ms of the frame"
        _drain(lua, ns)  # (the background job's slices)
        assert T.aheadRuns > runs
        got = _words(T.Ahead(route, "there")[1])
    finally:
        R.WARM, R.SYNC_WALKS = False, True
    assert got == want, "the background's turns aren't the ones worked out at once"


def test_meanwhile_the_last_turns_shown_stay(game):
    lua, ns = game
    T, R, N = ns.Turns, ns.Router, ns.Nav
    route = N.route
    shown = _words(T.Ahead(route, "there")[1])
    assert shown
    T.Forget()  # (as a new route: nothing kept for it)
    R.WARM, R.SYNC_WALKS = True, False
    try:
        _, ms = tuple(lua.eval("function(T, r) return { T.Ahead(r, 'there') } end")(T, route).values())
        assert _words(ms) == shown, "the directions went blank while the new route's turns were worked out"
        _drain(lua, ns)
    finally:
        R.WARM, R.SYNC_WALKS = False, True


def test_a_frames_road_queries_make_the_road_networks_key_once(game):
    lua, ns = game
    T, N = ns.Turns, ns.Nav
    path = T.Path(N.route)
    lua.execute("""
      AGPS_CHARDB = 0
      local f = AGPS_NS.CharDB
      AGPS_NS.CharDB = function(...) AGPS_CHARDB = AGPS_CHARDB + 1 return f(...) end
      AGPS_REAL_CHARDB = f
    """)
    try:
        lua.execute("AGPS_T = AGPS_T + 1")
        T.Maneuvers(path, "there", 3000)
        n = int(lua.eval("AGPS_CHARDB"))
    finally:
        lua.execute("AGPS_NS.CharDB = AGPS_REAL_CHARDB")
    assert n <= 10, f"the character's record looked up {n} times for one route's turns"


def test_the_key_follows_a_change_in_the_same_frame(game):
    """(kept for the frame only while what it's made of is the same: an option or the level changed in the frame is seen)"""
    lua, ns = game
    R = ns.Router
    st = ns.settings.gps
    was = st.avoidHostile
    key = lua.eval("function(R) return R.HostileSide() end")
    lua.execute("AGPS_T = AGPS_T + 1")
    a = R.GraphKeyNow()
    try:
        st.avoidHostile = not (was is not False)
        b = R.GraphKeyNow()
        assert a != b
    finally:
        st.avoidHostile = was
    assert R.GraphKeyNow() == a
    lua.execute("AGPS_LEVEL = 50")
    try:
        c = R.GraphKeyNow()
    finally:
        lua.execute("AGPS_LEVEL = 30")
    assert key is not None
    assert c != a, "a level up in the frame wasn't seen"
    assert R.GraphKeyNow() == a
