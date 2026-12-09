"""Dugi Route (1.4.10, item 13, Kooki3z 2026-12-07: "Guide/tracker bridges for Guidelime, Dugi and Kaliel's Tracker"):
with Dugi Guides installed, a quick button routes to each step of its guide in turn, from its arrow module's waypoints
(`DugisGuideViewer.DugisArrow.waypoints`: the first that isn't a travel leg, `isRouteWaypoint`, and stands for a guide
step, `guideIndex` or `questId`; map, x and y 0-100, desc), only while a guide is on (`GuideOn()`, `CurrentTitle`). A
step's stop is done when Dugi moves on, never by getting there. Without Dugi, or with another shape, nothing. The whole
addon (gameharness) with a stand-in for Dugi's viewer, as Questify Route's tests."""
import pytest

pytest.importorskip("lupa.lua51")

from test_guidelime import FOLLOW_KEYS, GUIDE_KEYS  # noqa: E402


def _game(dugi=True, off=True):
    from azerothgps.gameharness import start
    lua, ns = start()
    ns.Nav.FUN = False
    lua.execute("AGPS_PRINTS = {} AGPS_NS.Print = function(m) AGPS_PRINTS[#AGPS_PRINTS + 1] = m end")
    if dugi:
        lua.execute("""
          AGPS_DG = { on = true, waypoints = {
            { map = 1411, x = 49, y = 41, isRouteWaypoint = true, desc = "Fly to Orgrimmar" },
            { map = 1411, x = 52, y = 44, guideIndex = 12, desc = "Turn in Vanquish the Betrayers" } } }
          CurrentTitle = "Durotar (1-10)"
          DugisGuideViewer = { GuideOn = function(self) return AGPS_DG.on end,
            DugisArrow = setmetatable({}, { __index = function(_, k) if k == "waypoints" then return AGPS_DG.waypoints end end }) }
        """)
    if off:
        cdb = ns.CharDB()
        for k in FOLLOW_KEYS:
            cdb[k] = False
    return lua, ns


def _stops(ns):
    return [(round(d.x), round(d.y), d.cont, str(d.name), d.dugi) for d in ns.Nav.stops.values()]


def test_the_button_is_there_only_with_dugi():
    lua, ns = _game(dugi=False)
    assert "dugiRoute" not in [str(t.id) for t in ns.GPS.QuickSlots().values()]
    assert ns.Dugi.Waypoint() is None
    ns.Dugi.Toggle()
    assert not ns.Dugi.On()
    lua.execute("DugisGuideViewer = {}")
    assert "dugiRoute" in [str(t.id) for t in ns.GPS.QuickSlots().values()]
    assert ns.GPS.QuickPlace("dugiRoute") == "barRight"
    assert ns.Dugi.Waypoint() is None  # (no GuideOn, no arrow: nothing)


def test_each_dugi_step_is_the_next_stop_and_done_when_dugi_moves_on():
    lua, ns = _game()
    N, DG = ns.Nav, ns.Dugi
    where = ns.Import.ToStop(lua.eval("{ mapID = 1411, x = 52, y = 44 }"))
    N.SetDestination(-9000.0, 400.0, 0, "Somewhere else")
    DG.Toggle()
    assert DG.On()
    s = _stops(ns)
    # (the travel leg before it skipped: the guide's own objective)
    assert len(s) == 1 and s[0][:3] == (round(where.x), round(where.y), 1)
    assert s[0][3] == "Turn in Vanquish the Betrayers"
    lua.execute(f"AGPS_POS[1], AGPS_POS[2], AGPS_POS[3] = {where.x}, {where.y}, 1")
    DG.Tick()
    assert len(_stops(ns)) == 1 and N.stops[1].dugi
    # its text changed on the same step: renamed, the same stop
    lua.execute("AGPS_DG.waypoints[2].desc = 'Talk to Gornek'")
    DG.Tick()
    assert _stops(ns)[0][3] == "Talk to Gornek"
    # Dugi moves on (a quest's POI waypoint): that stop done, the next one the stop
    lua.execute("AGPS_DG.waypoints = { { map = 1411, x = 40, y = 30, questId = 790 } }")
    DG.Tick()
    s = _stops(ns)
    assert len(s) == 1 and s[0][3] == "Dugi: Step"
    # no guide on, only travel legs, a manual waypoint (no step), no waypoints: no stop, still following
    for setup in ("AGPS_DG.on = false",
                  "AGPS_DG.waypoints = { { map = 1411, x = 40, y = 30, isRouteWaypoint = true, guideIndex = 3 } }",
                  "AGPS_DG.waypoints = { { map = 1411, x = 40, y = 30 } }",
                  "AGPS_DG.waypoints = nil",
                  "CurrentTitle = nil"):
        lua.execute("AGPS_DG.on = true CurrentTitle = 'Durotar (1-10)' "
                    "AGPS_DG.waypoints = { { map = 1411, x = 40, y = 30, questId = 790 } } " + setup)
        DG.Tick()
        assert _stops(ns) == [] and DG.On(), setup


def test_a_viewer_that_errors_does_nothing():
    lua, ns = _game()
    lua.execute("DugisGuideViewer.GuideOn = function() error('boom') end")
    assert ns.Dugi.Waypoint() is None
    lua.execute("DugisGuideViewer.GuideOn = function() return true end "
                "DugisGuideViewer.DugisArrow = setmetatable({}, { __index = function() error('boom') end })")
    assert ns.Dugi.Waypoint() is None
    ns.Dugi.Toggle()
    assert ns.Dugi.On() and _stops(ns) == []


def test_one_guide_at_a_time_and_off_until_picked():
    lua, ns = _game(off=False)
    DG = ns.Dugi
    assert not DG.On() and ns.CharDB().dugiFollow is None
    DG.Tick()
    assert _stops(ns) == []
    lua.execute("GuidelimeArrow = { element = { mapID = 1411, x = 50, y = 50, title = 'Go' } }")
    DG.Toggle()
    assert [k for k in GUIDE_KEYS if ns[k].On()] == ["Dugi"]
    ns.Guidelime.Toggle()
    assert [k for k in GUIDE_KEYS if ns[k].On()] == ["Guidelime"]
    DG.Toggle()
    assert [k for k in GUIDE_KEYS if ns[k].On()] == ["Dugi"] and len(_stops(ns)) == 1
