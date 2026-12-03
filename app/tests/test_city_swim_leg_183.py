"""A swim removed in a capital with world routing on (1.4.5, item 183, Kooki3z 2026-12-01, a video after 181's fix: the
dock canal in Stormwind, the swim right-clicked, Remove? clicked, the route unchanged). With world routing on, Remove?
avoids swimming for that stop's leg (Nav.AvoidLegSwim, item 42c), not 181's trip ban; the leg's no-swim never reached the
capitals' grid (CityGrid.Walk took no options, its costs and cache key didn't know). Driven through the map's own
Remove? button, the background searches settled."""

import pytest

import test_canal_swims_144 as C
import test_sw_mage_portal_143 as SW

pytest.importorskip("lupa.lua51")


@pytest.fixture(scope="module")
def game():
    return C._game()


def _remove_by_the_button(lua, ns, r):
    """The map's Remove? as a right-click on the swim shows it (GPSFrame's removeAsk), clicked."""
    G = ns.GPS
    sw = C._swims(ns, r)
    assert sw
    k, i = sw[0][0], sw[0][1]
    part = r.parts[k]
    # (as the swim's right-click asks: GPSFrame's G.SwimRightClick -> G.AskRemove)
    G.AskRemove(lua.table_from({"swim": True, "swimX": 0, "swimY": 0, "swimPart": part, "swimI": i, "swimT1": 0,
                                "swimT2": 1}))
    b = G.removeAsk
    assert b is not None and b.swim
    b._scripts.OnClick(b)
    assert SW._frames(lua, ns, 3000, lambda: SW._settled(ns)) is not None
    return ns.Nav.route


def test_remove_on_a_stormwind_canal_swim_walks_round_with_world_routing_on(game):
    lua, ns = game
    assert ns.WorldGrid.On()
    r = C._trip(lua, ns, C.DOCK, C.ACROSS)
    assert len(C._swims(ns, r)) == 1
    r = _remove_by_the_button(lua, ns, r)
    assert not C._swims(ns, r) and not r.swimYards
    assert C._near(r, *C.BRIDGE, 15)
    assert ns.Nav.stops[1].avoidSwim is True
    # (Undo: the swim back)
    ns.Nav.UndoAvoid()
    assert SW._frames(lua, ns, 3000, lambda: SW._settled(ns)) is not None
    assert len(C._swims(ns, ns.Nav.route)) == 1


def test_the_city_walk_s_cache_keeps_the_two_apart(game):
    lua, ns = game
    CG = ns.CityGrid
    c = CG.City("Stormwind City")
    lua.execute("AGPS_NS.Router.SYNC_WALKS = true")
    try:
        a = CG.Walk(c, C.DOCK[0], C.DOCK[1], 96, C.ACROSS[0], C.ACROSS[1], 96, 30, None, None)
        b = CG.Walk(c, C.DOCK[0], C.DOCK[1], 96, C.ACROSS[0], C.ACROSS[1], 96, 30, None, True)
        assert a and b and b.length > 1.5 * a.length
    finally:
        lua.execute("AGPS_NS.Router.SYNC_WALKS = false")
