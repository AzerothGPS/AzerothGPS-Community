"""Reopen following me (Options > Map, Following and zooming, `reopenFollow`; Kooki3z 2026-12-10: "I don't think that
the 'Reopen following me' feature is working. I reopen the map and it doesn't start following"). It only worked with a
route set (GPSFrame's G.ConfirmPendingOnClose asked for ns.Nav.dest); with none the map opened where it was left. Now a
map looked around in (panned, or a map browsed) opens following the player whenever the option is on, in its own window
and in the game's world map. A zoom alone isn't looking around: kept."""

import pytest

from test_world_map_host import SETUP

X0, Y0 = 2254.0, 293.0  # (Brill, the harness's start)


@pytest.fixture(scope="module")
def game():
    pytest.importorskip("lupa.lua51")
    from azerothgps.gameharness import start
    lua, ns = start()
    ns.Nav.FUN = False
    lua.execute(SETUP)
    assert ns.GPS.HookWorldMap()  # (the game's world map's OnShow and OnHide hooked, as at login)
    return lua, ns


@pytest.fixture(params=["window", "worldmap"])
def mode(request, game):
    lua, ns = game
    G, st = ns.GPS, ns.settings.gps
    keys = ("useWorldMap", "replaceMinimap", "shown", "minimized", "reopenFollow", "zoom")
    was = {k: st[k] for k in keys}
    st.shown, st.minimized, st.replaceMinimap = True, None, False
    st.useWorldMap = request.param == "worldmap"
    lua.execute(f"AGPS_POS = {{ {X0}, {Y0}, 0 }}")
    G.ApplySettings()
    try:
        yield request.param
    finally:
        lua.execute("WorldMapFrame:Hide()")
        ns.Nav.Clear()
        G.Follow()
        for k, v in was.items():
            st[k] = v
        G.WorldMapChanged()
        G.ApplySettings()


def _open(lua, ns, mode):
    G = ns.GPS
    if mode == "worldmap":
        if not lua.eval("WorldMapFrame:IsShown()"):
            lua.globals().ToggleWorldMap()
        assert G.WorldMapHosted()
    else:
        ns.settings.gps.shown = True
        G.ApplySettings()
        assert not G.WorldMapHosted()
    assert G.IsVisible()


def _close(lua, ns, mode):
    """Closed as in the game: the harness's widgets don't run OnHide themselves, so it's run here as the game does."""
    G = ns.GPS
    if mode == "worldmap":
        lua.execute("WorldMapFrame:Hide() local f = WorldMapFrame:GetScript('OnHide') if f then f(WorldMapFrame) end")
    else:
        ns.settings.gps.shown = False
        G.ApplySettings()
    assert not G.IsVisible()
    if mode != "worldmap":
        lua.execute("local f = AzerothGPSFrame:GetScript('OnHide') if f then f(AzerothGPSFrame) end")


def _route(lua, ns):
    ns.Nav.SetStops(lua.eval(f"{{ {{ x = {X0 + 400}, y = {Y0}, cont = 0, name = 'Far stop' }} }}"), False, "red")
    assert ns.Nav.dest is not None


@pytest.mark.parametrize("with_route", [False, True])
def test_a_map_panned_and_closed_reopens_following_with_the_option(mode, game, with_route):
    lua, ns = game
    G, st = ns.GPS, ns.settings.gps
    if with_route:
        _route(lua, ns)
    else:
        ns.Nav.Clear()
        assert ns.Nav.dest is None
    _open(lua, ns, mode)
    # off: it opens where it was left
    st.reopenFollow = False
    G.LookAt(0, X0 + 300, Y0, 200)
    assert G.IsFree()
    _close(lua, ns, mode)
    _open(lua, ns, mode)
    assert G.IsFree()
    # on: closed while looked around, it opens following the player (the bug: only with a route)
    st.reopenFollow = True
    G.LookAt(0, X0 + 300, Y0, 200)
    _close(lua, ns, mode)
    _open(lua, ns, mode)
    assert not G.IsFree()
    G.Update()
    assert not G.IsFree()
    if with_route:
        assert ns.Nav.dest is not None  # (the route kept)


def test_a_browsed_map_closed_reopens_following_and_a_zoom_alone_is_kept(mode, game):
    lua, ns = game
    G, st = ns.GPS, ns.settings.gps
    ns.Nav.Clear()
    st.reopenFollow = True
    _open(lua, ns, mode)
    # a map browsed (zoomed out to the continent's): following again
    G.Browse(1415)
    assert G.BrowseState()[0] == 1415 and G.IsFree()
    _close(lua, ns, mode)
    _open(lua, ns, mode)
    assert G.BrowseState()[0] is None and not G.IsFree()
    # only zoomed, still following: the zoom stays
    G.Follow()
    st.zoom = 333.0
    _close(lua, ns, mode)
    _open(lua, ns, mode)
    assert not G.IsFree() and st.zoom == pytest.approx(333.0)
