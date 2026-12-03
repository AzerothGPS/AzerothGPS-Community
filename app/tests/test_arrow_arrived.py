"""The arrow standing on a stop that stays (1.4.4, Kooki3z, on a RestedXP step at "2 yd 0s" with the arrow still
pointing: "when at a stop that doesn't clear like RestedXP stops and within 2 yards or less maybe switch to grey or blue
flight arrow and hold turning the arrow and say "Arrived" under the arrow in text until player moves away more than 2
yds again. The arrow switching back shouldn't require reroute and should be instant"): Nav's N.StaysOnArrival and
N.ArrivedHold (within N.HOLD_YD, left past N.HOLD_LEAVE_YD), Arrow.lua's ShowArrived. The whole addon (gameharness)
with a stand-in for RestedXP's arrow, as test_restedxp.py."""
import math

import pytest

pytest.importorskip("lupa.lua51")

STOP = (2270.0, 330.0)  # (RestedXP's step: HereBeDragons' wy, wx below)
BLUE = "0.60,0.80,1.00"  # (the flight's)
ARRIVED = "|cff40ff40Arrived|r"


@pytest.fixture(scope="module")
def game():
    from azerothgps.gameharness import start
    lua, ns = start()
    ns.Nav.FUN = False
    cdb = ns.CharDB()
    cdb.rxpFollow, cdb.zygorFollow = False, False
    # (the step's own spot, not the NPC 3.6 yd off it: the hold's yards are from it, N.InsertStop's snap aside)
    lua.execute("AGPS_NS.Layers.GuideNpc = function() return nil end")
    lua.execute("""
      AGPS_STEP = { index = 60, active = true }
      RXPG_ARROW = { element = { wx = 330.0, wy = 2270.0, instance = 0, step = AGPS_STEP } }
      AGPS_ROTS = 0
      local t = AGPS_NS.Arrow.arrowTex
      t.SetRotation = function(s, r) s._rot = r AGPS_ROTS = AGPS_ROTS + 1 end
      AGPS_INVALIDATES = 0
      local inv = AGPS_NS.Nav.Invalidate
      AGPS_NS.Nav.Invalidate = function(...) AGPS_INVALIDATES = AGPS_INVALIDATES + 1 AGPS_INV_TB = (AGPS_INV_TB or "") .. debug.traceback() .. " ;; " return inv(...) end
    """)
    yield lua, ns


def _style(ns, v):
    ns.settings.gps.arrowStyle = v
    ns.Arrow.Apply()


def _at(lua, x, y, facing=0.0):
    lua.execute(f"AGPS_POS[1], AGPS_POS[2], AGPS_POS[3] = {x}, {y}, 0 "
                f"GetPlayerFacing = function() return {facing} end")


def _frame(lua, ns, dt=0.016):
    lua.execute("AGPS_T = AGPS_T + 0.02")
    af = lua.globals().AzerothGPSArrow
    af._scripts.OnUpdate(af, dt)


def _settle(lua, ns):
    for _ in range(4):
        lua.execute("AGPS_T = AGPS_T + 0.3")
        ns.GPS.Update()
        _frame(lua, ns, 0.3)


def _dist_text(ns):
    # (the font string under the arrow: the one anchored to its bottom)
    lua_dist = ns.Arrow.distText
    return str(lua_dist._text) if lua_dist._shown else None


def _restedxp_route(lua, ns, style):
    _style(ns, style)
    N, X = ns.Nav, ns.RestedXP
    N.Clear()
    if X.On():  # (from the step again: on afresh)
        X.Toggle()
    X.lastKey = None
    X.Toggle()
    _at(lua, STOP[0] - 25, STOP[1])
    _settle(lua, ns)
    assert N.dest is not None and N.dest.rxp and N.route is not None
    return N


@pytest.mark.parametrize("style", ["classic", "3d"])
def test_on_a_guide_step_the_arrow_holds_blue_and_says_arrived_till_walked_off(game, style):
    lua, ns = game
    A, tex = ns.Arrow, ns.Arrow.arrowTex
    N = _restedxp_route(lua, ns, style)
    try:
        assert not A.held and str(tex._vc) != BLUE
        # walked up to 3 yd: not yet
        _at(lua, STOP[0] - 3, STOP[1])
        _frame(lua, ns)
        _frame(lua, ns)
        assert not A.held and not A.heldShown and A.line1._text != ARRIVED
        lua.execute("AGPS_ROUTE = AGPS_NS.Nav.route")
        inv = lua.globals().AGPS_INVALIDATES
        # 1.5 yd: held, that frame (no text update waited for)
        _at(lua, STOP[0] - 1.5, STOP[1])
        _frame(lua, ns)
        assert A.held and A.heldShown
        assert str(tex._vc) == BLUE
        assert _dist_text(ns) == ARRIVED and A.line1._text == ARRIVED
        assert tex._w == pytest.approx(ns.settings.gps.arrowPx * A.HELD_SCALE if ns.settings.gps.arrowPx
                                       else A.ARROW_PX * A.HELD_SCALE)
        # the heading held: turning round, the arrow isn't turned (nor its 3D frame changed)
        rots, coords = lua.globals().AGPS_ROTS, str(list(tex._coords.values())) if tex._coords else None
        for facing in (0.5, 1.5, 3.0, -2.0):
            _at(lua, STOP[0] - 1.5, STOP[1], facing)
            _frame(lua, ns)
            _frame(lua, ns, 0.3)
        assert lua.globals().AGPS_ROTS == rots
        assert (str(list(tex._coords.values())) if tex._coords else None) == coords
        assert str(tex._vc) == BLUE and A.held
        # 2.2 yd: still held (left only past HOLD_LEAVE_YD, no flicker on the ring)
        _at(lua, STOP[0] - 2.2, STOP[1], 0.0)
        _frame(lua, ns)
        assert A.held and str(tex._vc) == BLUE
        # 3 yd: back at once, the arrow turning and colored by the way again, its size and the words gone
        _at(lua, STOP[0] - 3, STOP[1], 0.0)
        _frame(lua, ns)
        assert not A.held and not A.heldShown
        assert str(tex._vc) != BLUE and not lua.globals().AzerothGPSArrow is None
        assert _dist_text(ns) is None and A.line1._text != ARRIVED
        assert tex._w == pytest.approx(ns.settings.gps.arrowPx or A.ARROW_PX)
        assert lua.globals().AGPS_ROTS > rots  # (turned again)
        # and the route never worked out again for any of it
        assert lua.eval("AGPS_ROUTE == AGPS_NS.Nav.route") and lua.globals().AGPS_INVALIDATES == inv, lua.globals().AGPS_INV_TB
        assert N.dest is not None and N.dest.rxp  # (the step stays: RestedXP checks it off)
    finally:
        N.Clear()
        _style(ns, "classic")


def test_a_stop_that_clears_on_arrival_is_not_held(game):
    lua, ns = game
    N, A, tex = ns.Nav, ns.Arrow, ns.Arrow.arrowTex
    X = ns.RestedXP
    if X.On():
        X.Toggle()
    N.Clear()
    _at(lua, STOP[0] - 25, STOP[1])
    N.SetStops(lua.eval(f"{{ {{ x = {STOP[0]}, y = {STOP[1]}, cont = 0, name = 's' }}, "
                        f"{{ x = 2600.0, y = 293.0, cont = 0, name = 't' }} }}"), False, "red")
    _settle(lua, ns)
    try:
        d = N.dest
        assert d is not None and not N.StaysOnArrival(d)
        assert not N.ArrivedHold(STOP[0] - 1, STOP[1], 0)
        _at(lua, STOP[0] - 1, STOP[1])
        _frame(lua, ns)
        _frame(lua, ns, 0.3)
        assert not A.held and not A.heldShown and str(tex._vc) != BLUE
        assert N.dest != d  # (reached: on to the next stop, as before)
    finally:
        N.Clear()


def test_which_stops_stay(game):
    lua, ns = game
    N = ns.Nav
    for k in ("rxp", "zygor", "polestar", "questify", "apr", "openxp", "flowup"):
        assert N.StaysOnArrival(lua.eval(f"{{ x = 1, y = 1, cont = 0, {k} = true }}")), k
    assert N.StaysOnArrival(lua.eval("{ x = 1, y = 1, cont = 0, boss = 1 }"))
    assert not N.StaysOnArrival(lua.eval("{ x = 1, y = 1, cont = 0, boss = 1, bossDone = true }"))
    assert not N.StaysOnArrival(lua.eval("{ x = 1, y = 1, cont = 0 }"))
    assert not N.StaysOnArrival(lua.eval("{ x = 1, y = 1, cont = 0, corpse = true }"))


def test_the_hold_ring_has_a_little_give(game):
    lua, ns = game
    N = ns.Nav
    assert N.HOLD_YD == 2 and N.HOLD_LEAVE_YD == 2.5
    N.SetStops(lua.eval(f"{{ {{ x = {STOP[0]}, y = {STOP[1]}, cont = 0, name = 'g', rxp = true }} }}"), False, "red")
    try:
        x, y = STOP
        assert not N.ArrivedHold(x - 2.3, y, 0)  # (not in yet)
        assert N.ArrivedHold(x - 2.0, y, 0)  # (in at 2)
        assert N.ArrivedHold(x - 2.4, y, 0)  # (held to 2.5)
        assert not N.ArrivedHold(x - 2.6, y, 0)  # (off)
        assert not N.ArrivedHold(x - 2.3, y, 0)
        assert not N.ArrivedHold(x, y, 1)  # (another continent)
        assert N.ArrivedHold(x + 1.0 / math.sqrt(2), y + 1.0 / math.sqrt(2), 0)  # (across, any way round)
    finally:
        N.Clear()
