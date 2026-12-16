"""Inside a dungeon, the map outside it (1.4.13, Kooki3z 2026-12-15, level 38 in a dungeon with no map of ours, the GPS
map black with "No map here": "even in a instance, I should still be able to right click map and see the map outside").
The game hides the player's position in a dungeon; right-click on the map (G.InstanceOutside) shows the zone round its
way in, the way in in the middle with its icon; a map style, that zone's map. "Back to your position" comes back to the
dungeon's view. In the GPS window and in the game's world map alike (the same map, the same click)."""

import pytest

from test_world_map_host import SETUP as WM_SETUP
from test_map_redraw import game  # noqa: F401 (fixture)

KROLDOK = 23039  # (Krol'dok Stronghold: WoW Forever's own, no map of ours; its way in in the Badlands)
SFK = 20033  # (Shadowfang Keep: its map put up while in it)


def _draw(lua, G):
    lua.execute("AGPS_T = AGPS_T + 5")
    G.Redraw()
    G.Update()


@pytest.fixture
def inside(game):  # noqa: F811
    lua, ns = game
    G = ns.GPS
    st = ns.settings.gps
    was = {k: st[k] for k in ("style", "zoom", "shown", "minimized")}
    st.shown, st.minimized = True, None
    lua.execute("AGPS_IO = { UnitPosition, AGPS_NS.Nav.CurrentInstance }")
    lua.globals().AGPS_IO_LVL = KROLDOK

    def enter(lvl):
        lua.globals().AGPS_IO_LVL = lvl
        lua.execute("UnitPosition = function() return nil end "
                    "AGPS_NS.Nav.CurrentInstance = function() return AGPS_IO_LVL end")
        G.Follow()
        _draw(lua, G)

    yield lua, ns, G, enter
    lua.execute("UnitPosition = AGPS_IO[1] AGPS_NS.Nav.CurrentInstance = AGPS_IO[2]")
    for k, v in was.items():
        st[k] = v
    G.Follow()
    G.ApplySettings()


def _right_click(G):
    f = G.Frame()
    f._scripts.OnMouseDown(f, "RightButton")


def _view(lua, G):
    return lua.eval("function(g) local x, y, c = g.ViewState() return x, y, c end")(G)


def _way_in(lua, ns, lvl):
    return lua.eval("function(lvl) local e = AGPS_NS.GPS.InstanceWayOut(lvl) return AGPS_NS.Geo.Base(e[1]), e[2], e[3] end")(lvl)


def test_a_dungeon_with_no_map_right_click_shows_the_land_at_its_way_in_and_back(inside):
    lua, ns, G, enter = inside
    ns.settings.gps.style = "terrain"
    enter(KROLDOK)
    assert not G.InstanceHasMap(KROLDOK)
    # (no map: said, with how to see the outside)
    assert G.InstanceOutsideSpot(KROLDOK) is not None
    browse, free = G.BrowseState()
    assert browse is None and free is None
    _right_click(G)
    browse, free = G.BrowseState()
    c, x, y = _way_in(lua, ns, KROLDOK)
    assert browse is None and free is not None and free.outside
    assert free.cont == c and free.x == pytest.approx(x) and free.y == pytest.approx(y)
    _draw(lua, G)
    vx, vy, vc = _view(lua, G)
    assert vc == c and vx == pytest.approx(x) and vy == pytest.approx(y)  # (drawn: the land, the way in in the middle)
    assert ns.settings.gps.zoom > 1000  # (the zone round it, not a dungeon's few hundred yards)
    # (the next right-click: on out, as anywhere; no "No map here" in between)
    _right_click(G)
    _draw(lua, G)
    assert _view(lua, G)[2] is not None
    # back: "Back to your position", the dungeon's own view again
    G.Follow()
    _draw(lua, G)
    assert G.BrowseState() == (None, None)


def test_a_map_style_right_click_browses_the_zone_of_the_way_in(inside):
    lua, ns, G, enter = inside
    ns.settings.gps.style = "zone"
    enter(KROLDOK)
    _right_click(G)
    browse, free = G.BrowseState()
    assert browse is not None
    m = ns.Maps[browse]
    c, x, y = _way_in(lua, ns, KROLDOK)
    b = m.bounds  # (WoW Forever's Riverglades, its way in in it)
    assert m.type == 3 and m.continent == c and b[1] <= x <= b[3] and b[2] <= y <= b[4]
    _draw(lua, G)
    assert _view(lua, G)[2] is not None  # (the zone drawn, not "No map here")
    G.Follow()
    _draw(lua, G)
    assert G.BrowseState() == (None, None)


def test_a_dungeon_with_its_map_right_click_shows_the_land_and_back_to_its_map(inside):
    lua, ns, G, enter = inside
    ns.settings.gps.style = "terrain"
    enter(SFK)
    browse, free = G.BrowseState()
    assert free is not None and free.hidden and free.instance == SFK  # (its map put up)
    _right_click(G)
    browse, free = G.BrowseState()
    c, x, y = _way_in(lua, ns, SFK)
    assert free.outside and free.cont == c and free.x == pytest.approx(x)
    _draw(lua, G)
    assert _view(lua, G)[2] == c
    G.Follow()
    _draw(lua, G)
    browse, free = G.BrowseState()
    assert free is not None and free.hidden and free.instance == SFK and _view(lua, G)[2] == SFK


def test_an_unknown_dungeon_shows_where_the_player_was_last_outdoors(inside):
    lua, ns, G, enter = inside
    ns.settings.gps.style = "terrain"
    lua.execute("UnitPosition = AGPS_IO[1]")
    G.Follow()
    _draw(lua, G)
    px, py = lua.eval("function() local x, y = AGPS_NS.Geo.PlayerWorld() return x, y end")()
    enter(None)  # (a dungeon not in our data: no way in known)
    _right_click(G)
    browse, free = G.BrowseState()
    assert free is not None and free.outside and free.x == pytest.approx(px) and free.y == pytest.approx(py)


def test_out_of_the_dungeon_the_map_is_on_the_player_again(inside):
    lua, ns, G, enter = inside
    ns.settings.gps.style = "terrain"
    enter(KROLDOK)
    _right_click(G)
    assert G.BrowseState()[1].outside
    lua.execute("UnitPosition = AGPS_IO[1] AGPS_NS.Nav.CurrentInstance = AGPS_IO[2]")
    _draw(lua, G)
    assert G.BrowseState() == (None, None)


def test_in_the_games_world_map_too(inside):
    lua, ns, G, enter = inside
    st = ns.settings.gps
    lua.execute(WM_SETUP)
    was = st.useWorldMap
    st.style = "terrain"
    st.useWorldMap = True
    G.ApplySettings()
    try:
        lua.globals().ToggleWorldMap()
        assert G.WorldMapHosted()
        enter(KROLDOK)
        _right_click(G)
        c, x, y = _way_in(lua, ns, KROLDOK)
        _draw(lua, G)
        vx, vy, vc = _view(lua, G)
        assert vc == c and vx == pytest.approx(x)
    finally:
        lua.execute("WorldMapFrame:Hide() ToggleWorldMap = nil")
        st.useWorldMap = was
        G.ApplySettings()
