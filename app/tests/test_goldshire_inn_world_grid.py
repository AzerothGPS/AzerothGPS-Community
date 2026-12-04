"""Goldshire's inn with the world grid on (Dev#1386, QA i245-places-building): from the road east of the town to the
Mage Trainer upstairs in the Lion's Pride Inn, the walk in is a grid walk (no road stretch inside the inn), and the
directions still say "Go into the building" where it goes in, before "Take the stairs up".

test_map_redraw.py's Brill test is the same check with the world grid off (the inn's indoor roads)."""

import pytest

pytest.importorskip("lupa.lua51")

START = (-9400.0, 60.0)
MAGE = "{ cont = 0, x = -9471.0, y = 33.4, z = 63.9, name = 'Goldshire Mage Trainer' }"


def _start():
    from azerothgps.gameharness import start
    lua, ns = start()
    st = ns.settings.gps
    st.cityGrid, st.worldGrid = True, True
    ns.WorldGrid.Set(True)
    ns.CityGrid.Set(True)
    ns.Nav.FUN = False
    ns.Router.SYNC_WALKS = True
    return lua, ns


@pytest.fixture(scope="module")
def game():
    lua, ns = _start()
    st = ns.settings.gps
    yield lua, ns
    st.cityGrid, st.worldGrid = False, False
    ns.WorldGrid.Set(False)
    ns.CityGrid.Set(False)


def _settle(lua, ns):
    N, G = ns.Nav, ns.GPS
    for _ in range(40):
        lua.execute("AGPS_T = AGPS_T + 0.5")
        G.Update()
        if N.route and not N.route.pending:
            break
    assert N.route and not N.route.pending


def _said(ns):
    T = ns.Turns
    ms = T.Maneuvers(T.Path(ns.Nav.route), "the trainer")
    return [(str(ms[i].text), float(ms[i].dist)) for i in range(1, len(ms) + 1)]


def test_into_goldshire_s_inn_on_a_grid_walk_says_go_into_the_building(game):
    lua, ns = game
    N = ns.Nav
    lua.execute(f"AGPS_LEVEL = 60; AGPS_T = 1000; AGPS_MAP = 1429; AGPS_POS = {{ {START[0]}, {START[1]}, 0 }}")
    try:
        N.SetStops(lua.eval("{ " + MAGE + " }"), True, "red")
        _settle(lua, ns)
        path = ns.Turns.Path(N.route)
        assert path.fz[1] and all(path.kinds[i] != 0 for i in range(1, len(path.cum))), "not a grid walk"
        said = _said(ns)
        into = [d for t, d in said if t == "Go into the building"]
        up = [d for t, d in said if t == "Take the stairs up"]
        assert len(into) == 1 and up and into[0] < up[0], said
        assert not any(t == "Leave the building" for t, d in said), said
        # (at the building grid's door: the walk's first point on the inn's floor is 56 yd along, from the road)
        door = ns.Turns.PointAt(path, into[0])
        assert ns.BuildingGrid.InTown(0, *door) == "Goldshire" and 50 <= into[0] <= 62, (door, said)
    finally:
        N.Clear()


def test_out_of_goldshire_s_inn_on_a_grid_walk_says_leave_the_building(game):
    """The way back, from the trainer upstairs to the road: down the stairs and "Leave the building" at the door (the
    start, on the inn's floor, isn't said: the game's IsIndoors is off here)."""
    lua, ns = game
    N = ns.Nav
    lua.execute("AGPS_LEVEL = 60; AGPS_T = 2000; AGPS_MAP = 1429; AGPS_POS = { -9471.0, 33.4, 0 }")
    try:
        N.SetStops(lua.eval("{ { cont = 0, x = -9400.0, y = 60.0, name = 'the road' } }"), True, "red")
        _settle(lua, ns)
        said = _said(ns)
        texts = [t for t, d in said]
        assert "Leave the building" in texts and "Go into the building" not in texts, said
        down = [d for t, d in said if t == "Take the stairs down"]
        out = [d for t, d in said if t == "Leave the building"]
        assert not down or down[0] < out[0], said
    finally:
        N.Clear()
