"""The look-around crosshair and its Confirm Route button (1.4.5, item 192, a player's feedback #1036: with the map in
the game's world map "the crosshair and Confirm Route button are almost always showing" with no route). The game's own
map changes (a zone, its continent) browsed ours with the crosshair on; in the world map it now shows only after a drag
or look around of ours. And Options > Map > "Show the crosshair and Confirm Route button" (on by default): off, never
a crosshair, and Confirm Route only for stops set (a double-click, the controller's A)."""

import pytest

pytest.importorskip("lupa.lua51")


@pytest.fixture
def game():
    from azerothgps.gameharness import start
    lua, ns = start()
    ns.Nav.FUN = False
    return lua, ns


def _tick(lua, ns):
    lua.execute("AGPS_T = AGPS_T + 1")
    ns.GPS.Update()


def test_on_by_default_a_look_around_shows_it(game):
    lua, ns = game
    G = ns.GPS
    assert ns.settings.gps.showCrosshair is not False
    G.PadLookAt(0, -9000.0, 600.0)  # (looked round: the map's middle elsewhere)
    _tick(lua, ns)
    assert G.crossShown


def test_off_never_a_crosshair_and_the_button_only_with_stops(game):
    lua, ns = game
    G, N = ns.GPS, ns.Nav
    ns.settings.gps.showCrosshair = False
    G.PadLookAt(0, -9000.0, 600.0)
    _tick(lua, ns)
    assert not G.crossShown
    assert not G.routeButton._shown
    # (a stop set by a double-click: Confirm Route for it)
    G.AddStopAt(-9000.0, 600.0, 'x', 0)
    _tick(lua, ns)
    assert G.routeButton._shown and not G.crossShown


def test_in_the_world_map_a_map_change_shows_no_crosshair_a_drag_does(game):
    lua, ns = game
    G = ns.GPS
    lua.execute("AGPS_NS.GPS.WorldMapHosted = function() return true end")
    G.Browse(1411)  # (the game's map changed to a zone: ours browses it)
    _tick(lua, ns)
    assert not G.crossShown and not G.routeButton._shown
    G.PadLookAt(1, 300.0, -4700.0)  # (a look around of ours)
    _tick(lua, ns)
    assert G.crossShown
