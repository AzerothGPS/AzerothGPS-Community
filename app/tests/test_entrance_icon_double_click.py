"""A double-click on a cave's or dungeon's entrance icon adds a stop there, as its tooltip says (issue #1047). Its first
click opened the map at once, the view jumped to the cave and the second click missed the icon, so its OnDoubleClick
never came. Now the map opens once the click is clear of being a double-click's first, as G.CaveClick's does."""

import pytest

from test_map_redraw import game  # noqa: F401

PLAYER = (3029.0, 684.0)  # (Tirisfal, by the Agamand Family Crypt's way in)


@pytest.fixture
def icons(game):  # noqa: F811
    lua, ns = game
    G = ns.GPS
    lua.execute("""
      AGPS_TIMERS = {}
      AGPS_OLD_AFTER = C_Timer.After
      C_Timer.After = function(s, fn) AGPS_TIMERS[#AGPS_TIMERS + 1] = fn end
      AGPS_OPENED = {}
      AGPS_OLD_SHOW = { cave = AGPS_NS.GPS.ShowCave, inst = AGPS_NS.GPS.ShowInstance }
      AGPS_NS.GPS.ShowCave = function(cont, key) AGPS_OPENED[#AGPS_OPENED + 1] = "cave" return true end
      AGPS_NS.GPS.ShowInstance = function(lvl) AGPS_OPENED[#AGPS_OPENED + 1] = "instance" return true end
      AGPS_OLD_POS = { AGPS_POS[1], AGPS_POS[2], AGPS_POS[3] }
      AGPS_POS[1], AGPS_POS[2], AGPS_POS[3] = %r, %r, 0
    """ % PLAYER)
    ns.Nav.Clear()
    G.Follow()
    ns.settings.gps.zoom = 300
    lua.execute("AGPS_T = AGPS_T + 1")
    G.Update()
    try:
        yield lua, ns
    finally:
        lua.execute("""
          C_Timer.After = AGPS_OLD_AFTER
          AGPS_NS.GPS.ShowCave, AGPS_NS.GPS.ShowInstance = AGPS_OLD_SHOW.cave, AGPS_OLD_SHOW.inst
          AGPS_POS[1], AGPS_POS[2], AGPS_POS[3] = AGPS_OLD_POS[1], AGPS_OLD_POS[2], AGPS_OLD_POS[3]
        """)
        while G.PendingStop(1):
            G.RemovePending(1)
        G.iconClick = None


def _cave_icon(ns):
    for b in ns.GPS.poiButtons.values():
        if b._shown and b.cave:
            return b
    return None


def _fire_timers(lua):
    lua.execute("local t = AGPS_TIMERS AGPS_TIMERS = {} for _, fn in ipairs(t) do fn() end")


def _pending_count(G):
    n = 0
    while G.PendingStop(n + 1):
        n += 1
    return n


def test_a_double_click_on_a_cave_icon_adds_a_stop_and_opens_no_map(icons):
    lua, ns = icons
    G = ns.GPS
    b = _cave_icon(ns)
    assert b is not None, "no cave entrance icon by the Agamand Family Crypt"
    before = _pending_count(G)
    stops = len(ns.Nav.stops)
    b._scripts.OnClick(b, "LeftButton")
    assert lua.eval("#AGPS_OPENED") == 0  # (not at once: it may be a double-click's first)
    b._scripts.OnDoubleClick(b, "LeftButton")
    _fire_timers(lua)
    assert lua.eval("#AGPS_OPENED") == 0  # (no cave map)
    assert _pending_count(G) > before or len(ns.Nav.stops) > stops  # (a stop there, as its tooltip says)


def test_a_lone_click_on_a_cave_icon_opens_its_map_after_the_wait(icons):
    lua, ns = icons
    b = _cave_icon(ns)
    assert b is not None
    b._scripts.OnClick(b, "LeftButton")
    assert lua.eval("#AGPS_OPENED") == 0
    b.cave = None  # (the pooled button showing another icon meanwhile: the click's own cave still opens)
    _fire_timers(lua)
    assert lua.eval("AGPS_OPENED[1]") == "cave"


def test_a_lone_click_on_a_dungeon_icon_waits_too(icons):
    lua, ns = icons
    b = _cave_icon(ns)
    assert b is not None
    cave, inst = b.cave, b.instance
    try:
        b.cave, b.instance = None, 20036
        b._scripts.OnClick(b, "LeftButton")
        assert lua.eval("#AGPS_OPENED") == 0
        _fire_timers(lua)
        assert lua.eval("AGPS_OPENED[1]") == "instance"
        lua.execute("AGPS_OPENED = {}")
        b._scripts.OnClick(b, "LeftButton")
        b._scripts.OnDoubleClick(b, "LeftButton")
        _fire_timers(lua)
        assert lua.eval("#AGPS_OPENED") == 0
    finally:
        b.cave, b.instance = cave, inst


def test_a_controllers_select_opens_the_map_at_once(icons):
    lua, ns = icons
    G = ns.GPS
    b = _cave_icon(ns)
    assert b is not None
    G.padClickAt = lua.eval("AGPS_T")
    try:
        b._scripts.OnClick(b, "LeftButton")
        assert lua.eval("AGPS_OPENED[1]") == "cave"
    finally:
        G.padClickAt = None
