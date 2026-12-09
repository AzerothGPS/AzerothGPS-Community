"""The TomTom stand-in (idea #2, 1.4.10): with TomTom not installed, a global `TomTom` answers TomTom's waypoint calls
so a guide that calls TomTom directly sets AzerothGPS stops (TomTomStandIn.lua). Never while TomTom is loaded or
enabled, never over another addon's TomTom-shaped global (Shortest Path Forever's, Polestar's), and handed back to
Polestar when it's set to answer TomTom itself. The whole addon (gameharness)."""
import pytest

pytest.importorskip("lupa.lua51")


def _game():
    from azerothgps.gameharness import start
    lua, ns = start()
    ns.Nav.FUN = False
    lua.execute("AGPS_PRINTS = {} AGPS_NS.Print = function(m) AGPS_PRINTS[#AGPS_PRINTS + 1] = m end")
    lua.execute("TomTom = nil")
    return lua, ns


def _stops(ns):
    return [(str(d.name), d.tomtom) for d in ns.Nav.stops.values()]


def test_guides_calling_tomtom_set_stops_and_take_them_out_again():
    lua, ns = _game()
    T, N = ns.TomTomStandIn, ns.Nav
    assert T.Refresh() and lua.eval("TomTom == AGPS_NS.TomTomStandIn.shim")
    edits = N.playerEdits
    lua.execute("AGPS_UID = TomTom:AddWaypoint(1411, 0.52, 0.44, { title = 'Razor Hill', from = 'SomeGuide' })")
    s = _stops(ns)
    assert len(s) == 1 and s[0][0] == "Razor Hill" and s[0][1]
    assert lua.eval("TomTom:IsValidWaypoint(AGPS_UID)") and lua.eval("AGPS_UID.title") == "Razor Hill"
    assert lua.eval("TomTom:WaypointExists(1411, 0.52, 0.44, 'Razor Hill')")
    assert lua.eval("TomTom.waypoints[1411][TomTom:GetKey(AGPS_UID)] == AGPS_UID")
    # (where the stop is: as /way's, Durotar 52, 44)
    where = ns.Import.ToStop(lua.eval("{ mapID = 1411, x = 52, y = 44 }"))
    assert abs(N.stops[1].x - where.x) < 0.01 and abs(N.stops[1].y - where.y) < 0.01 and N.stops[1].byCode
    # (the same waypoint again: the same one, not a second stop)
    assert lua.eval("TomTom:AddWaypoint(1411, 0.52, 0.44, { title = 'Razor Hill' }) == AGPS_UID")
    assert len(_stops(ns)) == 1
    # (kept over a /reload: the stop keeps its key)
    N.Restore()
    assert _stops(ns)[0][1] == s[0][1]
    # (a distance while on the same continent)
    lua.execute(f"AGPS_POS[1], AGPS_POS[2], AGPS_POS[3] = {where.x + 30}, {where.y}, 1")
    assert abs(lua.eval("TomTom:GetDistanceToWaypoint(AGPS_UID)") - 30) < 0.5
    assert lua.eval("select(1, TomTom:GetClosestWaypoint()) == AGPS_UID")
    # the guide removes it: the stop goes, by code (not the player's change: a guide route isn't turned off by it)
    assert lua.eval("TomTom:RemoveWaypoint(AGPS_UID)")
    assert _stops(ns) == [] and N.playerEdits == edits
    assert not lua.eval("TomTom:IsValidWaypoint(AGPS_UID)")
    assert not lua.eval("TomTom:RemoveWaypoint(AGPS_UID)")


def test_the_older_forms_and_clear_all():
    lua, ns = _game()
    T = ns.TomTomStandIn
    T.Refresh()
    lua.execute("""
      AGPS_A = TomTom:AddZWaypoint(nil, 1411, 40, 30, 'Sen\\'jin')
      AGPS_B = TomTom:AddMFWaypoint(1411, nil, 0.5, 0.6, { title = 'Two', silent = true })
      AGPS_C = TomTom:AddWaypointToCurrentZone(45, 35, 'Three')""")
    names = sorted(n for n, _ in _stops(ns))
    assert lua.eval("AGPS_A ~= nil and AGPS_B ~= nil") and "Sen'jin" in names and "Two" in names
    # (a map with no data, a corpse's (AzerothGPS has its own), bad numbers: nothing)
    for call in ("TomTom:AddWaypoint(999999, 0.5, 0.5)", "TomTom:AddWaypoint(1411, 0.5, 0.5, { corpse = true })",
                 "TomTom:AddWaypoint(1411, 5, 0.5)", "TomTom:AddWaypoint('x', 0.5, 0.5)"):
        assert lua.eval(call) is None, call
    # (a stop of the player's own stays)
    ns.Nav.AddStop(lua.eval("{ x = -600, y = -4200, cont = 1, name = 'Mine' }"))
    lua.execute("TomTom:ClearAllWaypoints()")
    assert [n for n, _ in _stops(ns)] == ["Mine"]


def test_set_crazy_arrow_makes_it_the_next_stop():
    lua, ns = _game()
    ns.TomTomStandIn.Refresh()
    lua.execute("""
      AGPS_A = TomTom:AddWaypoint(1411, 0.52, 0.44, { title = 'First' })
      AGPS_B = TomTom:AddWaypoint(1411, 0.40, 0.30, { title = 'Second' })""")
    ns.Nav.stops[1], ns.Nav.stops[2]  # (two stops)
    lua.execute("TomTom:SetCrazyArrow(AGPS_B)")
    assert str(ns.Nav.stops[1].name) == "Second" and lua.eval("TomTom:IsValidWaypoint(AGPS_B)")
    assert not lua.eval("TomTom:IsCrazyArrowEmpty()")


def test_other_methods_do_nothing_and_fields_are_not_there():
    lua, ns = _game()
    ns.TomTomStandIn.Refresh()
    assert lua.eval("TomTom:HijackCrazyArrow(function() end)") is None
    assert lua.eval("TomTom:SetCrazyArrowColor(1, 0, 0)") is None
    assert lua.eval("TomTom.db") is None and lua.eval("TomTom.profile") is None


def test_questies_target_is_one_stop():
    # (Questie's "Set TomTom Target": our hook adds the stop, then Questie calls TomTom:AddWaypoint itself)
    lua, ns = _game()
    ns.TomTomStandIn.Refresh()
    stop = ns.Import.ToStop(lua.eval("{ mapID = 1411, x = 52, y = 44, name = 'Kill boars' }"))
    stop.questie = True
    ns.Nav.AddStop(stop)
    lua.execute("AGPS_UID = TomTom:AddWaypoint(1411, 0.52, 0.44, { title = 'Kill boars' })")
    assert len(_stops(ns)) == 1 and _stops(ns)[0][1]
    lua.execute("TomTom:RemoveWaypoint(AGPS_UID)")
    assert _stops(ns) == []


def test_never_over_tomtom_or_another_addons_stand_in():
    # TomTom loaded, or enabled in the AddOns list (it loads later): the global is left alone
    lua, ns = _game()
    T = ns.TomTomStandIn
    lua.execute("C_AddOns.IsAddOnLoaded = function(n) return n == 'TomTom' end")
    assert not T.Refresh() and lua.eval("TomTom") is None
    lua, ns = _game()
    T = ns.TomTomStandIn
    lua.execute("C_AddOns.GetAddOnInfo = function(n) if n == 'TomTom' then return 'TomTom', 'TomTom', '', true, nil end end")
    assert not T.Refresh() and lua.eval("TomTom") is None
    # (TomTom switched off in the AddOns list never loads: the stand-in answers)
    lua.execute("C_AddOns.GetAddOnInfo = function(n) return n, n, '', false, 'DISABLED' end")
    assert T.Refresh()
    # another addon's TomTom-shaped global already there (Shortest Path Forever's): left alone
    lua, ns = _game()
    T = ns.TomTomStandIn
    lua.execute("AGPS_OTHER = { AddWaypoint = function() return 'theirs' end } TomTom = AGPS_OTHER")
    assert not T.Refresh() and lua.eval("TomTom == AGPS_OTHER")


def test_tomtom_loading_later_wins_cleanly():
    lua, ns = _game()
    T = ns.TomTomStandIn
    assert T.Refresh()
    lua.execute("AGPS_UID = TomTom:AddWaypoint(1411, 0.52, 0.44, { title = 'Kept' })")
    # TomTom loaded on demand: its own file puts its table in the global
    lua.execute("AGPS_REAL = { AddWaypoint = function() end } TomTom = AGPS_REAL")
    assert not T.Refresh() and not T.active and lua.eval("TomTom == AGPS_REAL")
    assert not T.Refresh() and lua.eval("TomTom == AGPS_REAL")  # (never taken back)
    assert [n for n, _ in _stops(ns)] == ["Kept"]  # (the stop already made stays on the route)
    # its ADDON_LOADED with ours still in the global (a TomTom that sets its global late): ours given up
    lua, ns = _game()
    T = ns.TomTomStandIn
    T.Refresh()
    T.StandDown()
    assert lua.eval("TomTom") is None and not T.active


def test_polestar_answering_tomtom_gets_the_global():
    lua, ns = _game()
    T = ns.TomTomStandIn
    lua.execute("""
      AGPS_PS = { answer = false, refreshed = 0 }
      Polestar = { Get = function(path) if path == 'nav.answerTomTom' then return AGPS_PS.answer end end,
        Nav = { journey = { RefreshTomTom = function()
          AGPS_PS.refreshed = AGPS_PS.refreshed + 1
          if TomTom == nil then TomTom = Polestar.Nav.tomtomShim end end } } }
      Polestar.Nav.tomtomShim = { AddWaypoint = function() return 'polestar' end }""")
    assert T.Refresh()  # (Polestar not set to answer TomTom: ours)
    lua.execute("AGPS_PS.answer = true")
    assert not T.Refresh()
    assert lua.eval("TomTom == Polestar.Nav.tomtomShim") and lua.eval("AGPS_PS.refreshed") == 1
    assert not T.Refresh() and lua.eval("TomTom == Polestar.Nav.tomtomShim")


def test_off_with_accept_way():
    lua, ns = _game()
    T = ns.TomTomStandIn
    assert T.Refresh()
    ns.settings.gps.acceptWay = False
    assert not T.Refresh() and lua.eval("TomTom") is None
    assert lua.eval("AGPS_NS.TomTomStandIn.shim:AddWaypoint(1411, 0.5, 0.5)") is None
    ns.settings.gps.acceptWay = True
    assert T.Refresh()


def test_route_api_ownership_is_respected():
    # (API 28, RouteApi.lua: a route another addon set with an owner stays theirs; the stand-in's own stops are owned
    # "TomTom", so RouteStatus names it and ClearRoute("TomTom") clears a route made only of them)
    lua, ns = _game()
    A, N = lua.globals().AzerothGPS, ns.Nav
    ns.TomTomStandIn.Refresh()
    lua.execute("AGPS_UID = TomTom:AddWaypoint(1411, 0.52, 0.44, { title = 'Razor Hill' })")
    assert A.RouteStatus().owner == "TomTom"
    N.Restore()
    assert A.RouteStatus().owner == "TomTom"  # (kept over a /reload)
    assert A.ClearRoute("TomTom") is True and _stops(ns) == []
    # another addon's route: nothing added to it, still theirs
    t = lua.table_from
    ok = lua.eval("function(f, ...) return (f(...)) end")(
        A.RouteToStops, t([t({"x": -600, "y": -4200, "continent": 1, "name": "Theirs"})]), t({"owner": "Tiras"}))
    assert ok is True and A.RouteStatus().owner == "Tiras"
    assert lua.eval("TomTom:AddWaypoint(1411, 0.40, 0.30, { title = 'Guide step' })") is None
    assert [n for n, _ in _stops(ns)] == ["Theirs"] and A.RouteStatus().owner == "Tiras"
    # the player's own route: the stop is added (a route of no owner)
    N.Clear()
    N.AddStop(t({"x": -600, "y": -4200, "cont": 1, "name": "Mine"}))
    assert lua.eval("TomTom:AddWaypoint(1411, 0.40, 0.30, { title = 'Guide step' })") is not None
    assert len(_stops(ns)) == 2 and A.RouteStatus().owner is None
