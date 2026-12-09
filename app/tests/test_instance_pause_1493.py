"""Hotfix 1.4.9.3, items 235/236 (Kooki3z 2026-12-08: "routes are paused during dungeons right?"; a player's FPS collapse
in Gnomeregan out of combat, "they had a route and its constantly trying to route to a place it cant get to"): a route to
a place outside a dungeon, raid or scenario kept being worked out again as the party moved about inside ("off the route:
the leg again" every couple of seconds). Now held there as the Pause Routing button does (the stops kept), resumed on
the way out with the route worked out once; a stop inside that dungeon routed to as before.

The checks marked so failed on 1.4.9.1."""

import pytest

from test_flight_info_no_route import _tick

GNOMEREGAN = ('"Gnomeregan", "party", 1, "Normal", 5, 0, false, 90, 5')
OUTSIDE = (-5163.0, 925.0)  # (Dun Morogh, by Gnomeregan's way in)
INSIDE = (-332.2, -2.3)  # (a spot in Gnomeregan, its own map's: the game gives it, WoW Forever)
IRONFORGE = (-4981.0, -881.0)


def _game():
    pytest.importorskip("lupa.lua51")
    from azerothgps.gameharness import start
    pre = ("AGPS_ST = 50000; GetServerTime = function() return AGPS_ST end; "
           "UnitOnTaxi = function() return false end; "
           'UnitFactionGroup = function() return "Alliance", "Alliance" end\n')
    lua, ns = start(saved=pre)
    lua.execute("AGPS_LEVEL = 30")
    ns.CharDB().faction = "Alliance"
    st = ns.settings.gps
    st.shown, st.minimized, st.dungeonRoute = True, None, False  # (no boss route started: the route outside stays)
    ns.GPS.ApplySettings()
    lua.execute(f"AGPS_MAP = 1426; AGPS_POS = {{ {OUTSIDE[0]}, {OUTSIDE[1]}, 0 }}; AGPS_T = 1000")
    # (each time the route is worked out (Router.Route) and each rebuild counted)
    lua.execute("""
      AGPS_ROUTES = 0
      local f = AGPS_NS.Router.Route
      AGPS_NS.Router.Route = function(...) AGPS_ROUTES = AGPS_ROUTES + 1 return f(...) end
    """)
    return lua, ns


def _enter(lua, ns, x=INSIDE[0], y=INSIDE[1]):
    lua.execute(f"""
      IsInInstance = function() return true, "party" end
      GetInstanceInfo = function() return {GNOMEREGAN} end
      AGPS_MAP = 226; AGPS_POS = {{ {x}, {y}, 90 }}
    """)
    ns.GPS.DungeonEntered()


def _leave(lua, ns):
    lua.execute(f"""
      IsInInstance = function() return false, "none" end
      GetInstanceInfo = function() return "Dun Morogh", "none", 0, "", 0, 0, false, 0, 0 end
      AGPS_MAP = 1426; AGPS_POS = {{ {OUTSIDE[0]}, {OUTSIDE[1]}, 0 }}
    """)
    ns.GPS.DungeonEntered()


def _walk_inside(lua, ns, seconds):
    """Walked about in a circle inside, half a second a step: off any way to the stop outside."""
    import math
    for i in range(int(seconds * 2)):
        a = i * 0.35
        lua.execute(f"AGPS_POS = {{ {INSIDE[0] + 40 * math.cos(a)}, {INSIDE[1] + 40 * math.sin(a)}, 90 }}")
        _tick(lua, ns, 1)


def _routes(lua):
    return int(lua.eval("AGPS_ROUTES"))


def test_a_route_outside_isnt_worked_out_again_and_again_inside_a_dungeon():
    """(failed on 1.4.9.1: worked out again as the player moved about inside)"""
    lua, ns = _game()
    ns.Nav.SetStops(lua.eval(f"{{ {{ x = {IRONFORGE[0]}, y = {IRONFORGE[1]}, cont = 0 }} }}"), False, "red")
    _tick(lua, ns, 10)
    assert ns.Nav.route is not None
    _enter(lua, ns)
    _tick(lua, ns, 2)
    n0 = _routes(lua)
    _walk_inside(lua, ns, 60)
    assert _routes(lua) == n0, f"the route outside worked out {_routes(lua) - n0} times in 60 s inside the dungeon"
    assert ns.Nav.paused == "instance" and ns.Nav.route is None
    assert len(ns.Nav.stops) == 1  # (the stops kept)
    assert not ns.Router.HasWork()  # (no background route jobs)


def test_out_of_the_dungeon_the_route_is_worked_out_once():
    lua, ns = _game()
    ns.Nav.SetStops(lua.eval(f"{{ {{ x = {IRONFORGE[0]}, y = {IRONFORGE[1]}, cont = 0 }} }}"), False, "red")
    _tick(lua, ns, 10)
    _enter(lua, ns)
    _walk_inside(lua, ns, 10)
    _leave(lua, ns)
    n0 = len(ns.Nav.rebuilds or {})
    _tick(lua, ns, 20)
    assert ns.Nav.paused is None and ns.Nav.route is not None
    assert len(ns.Nav.rebuilds or {}) - n0 == 1, "not worked out exactly once on the way out"


def test_a_stop_inside_the_dungeon_is_routed_to_as_before():
    lua, ns = _game()
    _enter(lua, ns)
    lvl = ns.Nav.CurrentInstance()
    assert lvl
    ns.Nav.SetStops(lua.eval(f"{{ {{ x = {INSIDE[0] + 60}, y = {INSIDE[1] + 30}, cont = {lvl} }} }}"), False, "red")
    _tick(lua, ns, 6)
    assert ns.Nav.paused is None and ns.Nav.route is not None


def test_resumed_by_hand_in_the_dungeon_it_stays_resumed_there():
    lua, ns = _game()
    ns.Nav.SetStops(lua.eval(f"{{ {{ x = {IRONFORGE[0]}, y = {IRONFORGE[1]}, cont = 0 }} }}"), False, "red")
    _tick(lua, ns, 10)
    _enter(lua, ns)
    _tick(lua, ns, 4)
    assert ns.Nav.paused == "instance"
    ns.Nav.SetPaused(False)  # (the square's Resume button)
    _tick(lua, ns, 6)
    assert ns.Nav.paused is None
    # (the next dungeon: held again)
    _leave(lua, ns)
    _tick(lua, ns, 4)
    _enter(lua, ns)
    _tick(lua, ns, 4)
    assert ns.Nav.paused == "instance"


def test_a_paused_route_isnt_resumed_by_leaving_a_dungeon():
    """(paused by hand before going in: still paused on the way out; only the dungeon's own hold is let go)"""
    lua, ns = _game()
    ns.Nav.SetStops(lua.eval(f"{{ {{ x = {IRONFORGE[0]}, y = {IRONFORGE[1]}, cont = 0 }} }}"), False, "red")
    _tick(lua, ns, 4)
    ns.Nav.SetPaused(True, "manual")
    _enter(lua, ns)
    _tick(lua, ns, 4)
    _leave(lua, ns)
    _tick(lua, ns, 4)
    assert ns.Nav.paused == "manual"


if __name__ == "__main__":
    pytest.main([__file__, "-q"])
