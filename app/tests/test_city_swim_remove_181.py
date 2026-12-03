"""A swim removed in a capital (1.4.5, item 181, Kooki3z 2026-12-01: right-clicking a swim on the route in Stormwind to
remove it, it stayed). The remove banned the swim's water as cells of the coarse terrain grid, which has no canal water
in Stormwind, and the capitals' own grid never looked at bans. Each ban now keeps its swim's own line too (Passability's
line bans, P.NearLine), every grid closes it (the world grid by P.SwimBanned, the capitals' by CityGrid.SwimLinkBanned),
the route goes round by land or a bridge, and Undo puts the swim back."""

import pytest

import test_canal_swims_144 as C
import test_sw_mage_portal_143 as SW

pytest.importorskip("lupa.lua51")


@pytest.fixture(scope="module")
def game():
    return C._game()


def _settled(lua, ns):
    assert SW._frames(lua, ns, 3000, lambda: SW._settled(ns)) is not None
    return ns.Nav.route


def _remove_swims(lua, ns):
    N = ns.Nav
    N.SkipSwim()
    return _settled(lua, ns)


def test_a_stormwind_canal_swim_removed_goes_over_the_bridge_and_undo_brings_it_back(game):
    lua, ns = game
    N = ns.Nav
    r = C._trip(lua, ns, C.DOCK, C.ACROSS)
    assert len(C._swims(ns, r)) == 1
    r = _remove_swims(lua, ns)
    assert not C._swims(ns, r) and not r.swimYards
    assert C._near(r, *C.BRIDGE, 15)
    ban = N.swimBans[len(N.swimBans)]
    assert ban.pts is not None and len(ban.pts) >= 4
    # (the swim's water now banned: a remove there again adds nothing, the tooltip's "stays" check sees it)
    mx, my = (C.DOCK[0] + C.ACROSS[0]) / 2, (C.DOCK[1] + C.ACROSS[1]) / 2
    assert N.InSwimBan(0, mx, my) is not None
    N.UndoAvoid()
    r = _settled(lua, ns)
    assert len(C._swims(ns, r)) == 1


def test_a_removed_swim_survives_a_reload_s_restore(game):
    lua, ns = game
    N = ns.Nav
    C._trip(lua, ns, C.DOCK, C.ACROSS)
    _remove_swims(lua, ns)
    saved = ns.CharDB().swimBans
    assert saved and saved[len(saved)].pts is not None
    N.Restore()
    assert N.swimBans[len(N.swimBans)].pts is not None
    N.Clear()


def test_a_darnassus_lake_swim_removed_walks_round():
    lua, ns = C._game()
    r = C._trip(lua, ns, C.LAKE_A, C.LAKE_B, cont=1, ui_map=1457)
    assert len(C._swims(ns, r)) == 1
    length = r.length
    r = _remove_swims(lua, ns)
    assert not C._swims(ns, r) and not r.swimYards
    assert r.length > length


def test_allow_swimming_off_walks_in_cities_too(game):
    lua, ns = game
    st = ns.settings.gps
    st.allowSwim = False
    try:
        ns.Nav.SyncSwim()
        r = C._trip(lua, ns, C.DOCK, C.ACROSS)
        assert not C._swims(ns, r) and C._near(r, *C.BRIDGE, 15)
    finally:
        st.allowSwim = True
        ns.Nav.SyncSwim()
