"""Item 241 (Kooki3z 2026-12-09): "sometimes I have to stop and restart the restedXP button to be on the correct step".

Every way a RestedXP step change reaches us goes through X.Tick (every X.TICK s, RXPG_ARROW.element): (a) a step
skipped in RestedXP's window, (b) an area-trigger step, (c) two changes inside a second, (d) the next step close by,
(e) a guide or section change, (f) a /reload. Each is checked here against an RXP stub, then (g): with TomTom not
installed, RestedXP's own TomTom waypoints were answered by the stand-in as stops set by code, and the follow waited
behind them (Nav's N.GuideNoStop): one left in place kept the route on an old step till the button was toggled.
"""
import pytest

pytest.importorskip("lupa.lua51")


def _game():
    from azerothgps.gameharness import start
    lua, ns = start()
    ns.Nav.FUN = False
    lua.execute("AGPS_PRINTS = {} AGPS_NS.Print = function(m) AGPS_PRINTS[#AGPS_PRINTS + 1] = m end")
    lua.execute("""
      AGPS_STEPS = {}
      for i = 1, 12 do AGPS_STEPS[i] = { index = i, active = true } end
      RXP = { currentGuide = { steps = AGPS_STEPS, name = "1-6 Durotar" } }
      function AGPS_POINT(i, wx, wy)
        RXPG_ARROW.element = { wx = wx, wy = wy, instance = 1, step = AGPS_STEPS[i] }
      end
      RXPG_ARROW = {}
      AGPS_POINT(1, -4400.0, 300.0)
    """)
    ns.CharDB().rxpFollow = False
    X = ns.RestedXP
    X.Toggle()
    assert X.On()
    return lua, ns


def _tick(lua, ns, secs=0.5):
    lua.execute(f"AGPS_T = AGPS_T + {secs}")
    ns.RestedXP.Tick()


def _rxp_stops(ns):
    return [(round(d.x), round(d.y), str(d.guideStep)) for d in ns.Nav.stops.values() if d.rxp]


def _on_step(ns, i, wx, wy):
    s = _rxp_stops(ns)
    assert s == [(round(wy), round(wx), str(i))], s
    assert ns.Nav.stops[1].rxp, "the guide's stop isn't the route's next"


def test_a_a_step_skipped_in_restedxps_window():
    lua, ns = _game()
    _on_step(ns, 1, -4400, 300)
    lua.execute("AGPS_POINT(4, -4200.0, 520.0)")  # (skipped 2 and 3: never checked off)
    _tick(lua, ns)
    _on_step(ns, 4, -4200, 520)


def test_b_an_area_trigger_step_done_by_walking_in():
    lua, ns = _game()
    lua.execute("AGPS_STEPS[1].completed = true AGPS_STEPS[1].active = false AGPS_POINT(2, -4300.0, 600.0)")
    _tick(lua, ns)
    _on_step(ns, 2, -4300, 600)


def test_c_two_changes_inside_a_second():
    lua, ns = _game()
    lua.execute("AGPS_POINT(2, -4300.0, 600.0)")
    _tick(lua, ns, 0.3)
    lua.execute("AGPS_POINT(3, -4100.0, 700.0)")
    _tick(lua, ns, 0.3)
    _on_step(ns, 3, -4100, 700)


def test_d_the_next_step_a_few_yards_on():
    lua, ns = _game()
    lua.execute("AGPS_POINT(2, -4390.0, 308.0)")  # (12 yd away: inside the same-step hold's 25 yd, another step)
    _tick(lua, ns)
    _on_step(ns, 2, -4390, 308)


def test_e_the_next_guide_loaded_at_the_end_of_a_section():
    lua, ns = _game()
    # (the next guide's steps numbered from 1 again: step 1, far off, then its step 2)
    lua.execute("""
      AGPS_STEPS = {}
      for i = 1, 12 do AGPS_STEPS[i] = { index = i, active = true } end
      RXP.currentGuide = { steps = AGPS_STEPS, name = "6-10 Durotar" }
      AGPS_POINT(1, -3900.0, 1200.0)
    """)
    for _ in range(int(ns.Nav.GUIDE_MOVE_HOLD / 0.5) + 2):  # (the same index, moved far: held at most GUIDE_MOVE_HOLD)
        _tick(lua, ns)
    _on_step(ns, 1, -3900, 1200)
    lua.execute("AGPS_POINT(2, -3800.0, 1250.0)")
    _tick(lua, ns)
    _on_step(ns, 2, -3800, 1250)


def test_f_after_a_reload():
    lua, ns = _game()
    N, X = ns.Nav, ns.RestedXP
    N.Restore()
    X.lastKey = None
    lua.execute("AGPS_POINT(5, -4000.0, 900.0)")  # (RestedXP moved on while loading)
    _tick(lua, ns)
    _on_step(ns, 5, -4000, 900)
    assert len(_rxp_stops(ns)) == 1


def _standin(lua, ns):
    lua.execute("TomTom = nil")
    assert ns.TomTomStandIn.Refresh()
    # (RestedXP's own calls: the call stack names its folder, as debugstack does in the game)
    lua.execute("""
      AGPS_CALLER = "Interface/AddOns/RXPGuides/RXPGuides.lua:1234: in function 'UpdateArrow'"
      debugstack = function() return AGPS_CALLER end
      function AGPS_RXP_WAYPOINT(i, wx, wy)
        local Lay = AGPS_NS.Layers
        if AGPS_UID then TomTom:RemoveWaypoint(AGPS_UID) end
        AGPS_UID = TomTom:AddWaypoint(1411, 0.52 + i / 200, 0.44, { title = "Step " .. i })
      end
    """)


def test_g_restedxps_own_tomtom_waypoints_never_hold_the_route_on_an_old_step():
    lua, ns = _game()
    N = ns.Nav
    _standin(lua, ns)
    lua.execute("AGPS_RXP_WAYPOINT(1)")
    assert lua.eval("AGPS_UID ~= nil and TomTom:IsValidWaypoint(AGPS_UID)")  # (answered, as TomTom would)
    assert [d for d in N.stops.values() if d.tomtom] == []  # (no second stop: its step is the route's stop already)
    for i, (wx, wy) in ((2, (-4300.0, 600.0)), (3, (-4100.0, 700.0))):
        # (RestedXP moves on: its new waypoint first, a moment before our look)
        lua.execute(f"AGPS_RXP_WAYPOINT({i}) AGPS_POINT({i}, {wx}, {wy})")
        _tick(lua, ns)
        _on_step(ns, i, wx, wy)
        assert [d for d in N.stops.values() if d.tomtom] == []
        assert not N.guideWaiting
    # (another addon's waypoint, not the guide's: a stop as before, the guide waiting behind it, item 206)
    lua.execute("AGPS_CALLER = 'Interface/AddOns/SomeQuestHelper/Core.lua:12'")
    lua.execute("AGPS_OTHER = TomTom:AddWaypoint(1411, 0.40, 0.30, { title = 'Elsewhere' })")
    assert [str(d.name) for d in N.stops.values() if d.tomtom] == ["Elsewhere"]


def test_g_a_waypoint_the_guide_set_before_it_was_followed_isnt_waited_behind():
    # (a stop RestedXP's TomTom waypoint made while the follow was off, still on the route, kept over a /reload; the
    # follow on at login, as saved: the guide's step put in, not waited behind its own old waypoint)
    lua, ns = _game()
    N, X = ns.Nav, ns.RestedXP
    X.Toggle()  # (off)
    assert not X.On()
    N.Clear()
    _standin(lua, ns)
    lua.execute("AGPS_RXP_WAYPOINT(1)")  # (not followed: a stop, as for any addon)
    assert [(str(d.name), d.tomtomGuide) for d in N.stops.values() if d.tomtom] == [("Step 1", "RestedXP")]
    N.Restore()
    assert [d.tomtomGuide for d in N.stops.values() if d.tomtom] == ["RestedXP"]
    ns.CharDB().rxpFollow = True  # (on at login: no Toggle, the route as it was)
    N.GuideReset(X)
    lua.execute("AGPS_POINT(2, -4300.0, 600.0)")
    _tick(lua, ns)
    assert not N.guideWaiting
    assert [s[2] for s in _rxp_stops(ns)] == ["2"]
    lua.execute("TomTom:ClearAllWaypoints()")
