"""Guidelime Route (1.4.10, item 13, Kooki3z 2026-12-07: "Guide/tracker bridges for Guidelime, Dugi and Kaliel's
Tracker"): with Guidelime installed, a quick button routes to each step of its guide in turn, from the place Guidelime's
arrow points at (its global frame `GuidelimeArrow`, `.element`: mapID, x and y 0-100, the step's title; a completed
element is none); a step's stop is done when Guidelime moves on, never by getting there. Without Guidelime, or with
another shape, nothing. The whole addon (gameharness) with a stand-in for Guidelime's arrow, as Questify Route's tests."""
import pytest

pytest.importorskip("lupa.lua51")

GUIDE_KEYS = ("RestedXP", "Zygor", "Polestar", "Questify", "AzerothPilot", "OpenXP", "FlowUp", "Guidelime", "Dugi")
FOLLOW_KEYS = ("rxpFollow", "zygorFollow", "polestarFollow", "questifyFollow", "aprFollow", "openxpFollow",
               "flowupFollow", "guidelimeFollow", "dugiFollow")


def _game(guidelime=True, off=True):
    from azerothgps.gameharness import start
    lua, ns = start()
    ns.Nav.FUN = False
    lua.execute("AGPS_PRINTS = {} AGPS_NS.Print = function(m) AGPS_PRINTS[#AGPS_PRINTS + 1] = m end")
    if guidelime:
        # Guidelime's arrow frame: the element it points at (uiMap, x and y 0-100, the step's title)
        lua.execute("""
          AGPS_GL = { element = { mapID = 1411, x = 52, y = 44, title = "Turn in Vanquish the Betrayers",
            step = { elements = {} } } }
          Guidelime = {}
          GuidelimeArrow = setmetatable({}, { __index = function(_, k) if k == "element" then return AGPS_GL.element end end })
        """)
    if off:
        cdb = ns.CharDB()
        for k in FOLLOW_KEYS:
            cdb[k] = False
    return lua, ns


def _stops(ns):
    return [(round(d.x), round(d.y), d.cont, str(d.name), d.guidelime) for d in ns.Nav.stops.values()]


def test_the_button_is_there_only_with_guidelime():
    lua, ns = _game(guidelime=False)
    assert "guidelimeRoute" not in [str(t.id) for t in ns.GPS.QuickSlots().values()]
    assert ns.Guidelime.Waypoint() is None
    ns.Guidelime.Toggle()  # (not loaded: said, nothing on)
    assert not ns.Guidelime.On()
    lua.execute("GuidelimeArrow = {}")
    assert "guidelimeRoute" in [str(t.id) for t in ns.GPS.QuickSlots().values()]
    assert ns.GPS.QuickPlace("guidelimeRoute") == "barRight"


def test_each_guidelime_step_is_the_next_stop_and_done_when_guidelime_moves_on():
    lua, ns = _game()
    N, GL = ns.Nav, ns.Guidelime
    where = ns.Import.ToStop(lua.eval("{ mapID = 1411, x = 52, y = 44 }"))
    N.SetDestination(-9000.0, 400.0, 0, "Somewhere else")
    GL.Toggle()
    assert GL.On()
    s = _stops(ns)
    assert len(s) == 1 and s[0][:3] == (round(where.x), round(where.y), 1)
    assert s[0][3] == "Turn in Vanquish the Betrayers"
    # getting there doesn't finish it
    lua.execute(f"AGPS_POS[1], AGPS_POS[2], AGPS_POS[3] = {where.x}, {where.y}, 1")
    GL.Tick()
    assert len(_stops(ns)) == 1 and N.stops[1].guidelime
    # Guidelime moves on: that stop done, the next one the stop, named by the step's parts with no title
    lua.execute("AGPS_GL.element = { mapID = 1411, x = 40, y = 30, step = { elements = { { text = 'Kill raptors' } } } }")
    GL.Tick()
    s = _stops(ns)
    assert len(s) == 1 and s[0][3] == "Kill raptors"
    # the attached target's title first
    lua.execute("AGPS_GL.element = { mapID = 1411, x = 41, y = 31, title = 'x', attached = { title = 'Talk to Gornek' } }")
    GL.Tick()
    assert _stops(ns)[0][3] == "Talk to Gornek"
    # no element, a completed one, a place off the map's frame, a malformed one: no stop, still following
    for setup in ("AGPS_GL.element = nil",
                  "AGPS_GL.element = { mapID = 1411, x = 40, y = 30, completed = true }",
                  "AGPS_GL.element = { mapID = 1411, x = 140, y = 30 }",
                  "AGPS_GL.element = { mapID = 'x', x = 'y' }"):
        lua.execute(setup)
        GL.Tick()
        assert _stops(ns) == [] and GL.On(), setup
    # no name: "Guidelime: Step"
    lua.execute("AGPS_GL.element = { mapID = 1411, x = 45, y = 35 }")
    GL.Tick()
    assert _stops(ns)[0][3] == "Guidelime: Step"


def test_an_arrow_that_errors_does_nothing():
    lua, ns = _game()
    lua.execute("GuidelimeArrow = setmetatable({}, { __index = function() error('boom') end })")
    assert ns.Guidelime.Waypoint() is None
    ns.Guidelime.Toggle()
    assert ns.Guidelime.On() and _stops(ns) == []


def test_one_guide_at_a_time():
    lua, ns = _game()
    lua.execute("Questify = { Nav = { Status = function(self) return { target = { mapId = 1411, x = 50, y = 50 } } end } }")
    GL, Q = ns.Guidelime, ns.Questify
    GL.Toggle()
    assert GL.On()
    Q.Toggle()
    assert Q.On() and not GL.On()
    GL.Toggle()
    assert GL.On() and not Q.On() and len(_stops(ns)) == 1 and _stops(ns)[0][4]


def test_guidelime_route_is_off_until_the_player_turns_it_on():
    lua, ns = _game(off=False)
    GL = ns.Guidelime
    assert not GL.On() and ns.CharDB().guidelimeFollow is None
    GL.Tick()
    assert _stops(ns) == []
    GL.Toggle()
    assert GL.On() and ns.CharDB().guidelimeFollow is True
    assert [k for k in GUIDE_KEYS if ns[k].On()] == ["Guidelime"]
    # the setup's guide page knows it
    assert "Guidelime" in [str(v) for v in ns.Setup.GuidesLoaded().values()]
