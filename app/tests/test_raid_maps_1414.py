"""Raids' world maps (1.4.14, Data/DungeonMaps.lua: the classic raids laid out alike, dungeonmaps.py's checks): each
shows its own floor's map like a dungeon's, in the GPS map's styles and in the game's world map (useWorldMap); its
floors step with "+"/"-" and the mouse wheel zooms without changing the floor; the dotted usual way goes past every boss
in order, a stretch to each, as a dungeon's does."""

import math

import pytest

from test_map_redraw import game  # noqa: F401 (fixture)

ONYXIA, ZG, MC, BWL, AQ20, AQ40, NAXX = 20249, 20309, 20409, 20469, 20509, 20531, 20533
RAIDS = (ONYXIA, ZG, MC, BWL, AQ20, AQ40, NAXX)


def _fids(ns, lvl):
    return {f.ui: {t[1] for t in f.tiles.values()} for f in ns.DungeonMaps[lvl].floors.values()}


def _laid(ns):
    q = ns.GPS.laidTiles.quads
    return {q[i][1] for i in range(1, len(q) + 1)}


def _draw(lua, ns, lvl=None):
    if lvl is not None:
        ns.GPS.ShowInstance(lvl)
    lua.execute("AGPS_T = AGPS_T + 1")
    ns.GPS.Update()  # (not the frame's pcall: a failure fails the test)


@pytest.fixture
def world_map(game, request):  # noqa: F811
    """The GPS map in the game's world map window (useWorldMap) when the test's parameter says so."""
    lua, ns = game
    G, st = ns.GPS, ns.settings.gps
    was = {k: st[k] for k in ("useWorldMap", "shown", "minimized", "style")}
    hosted = request.param
    if hosted:
        from test_world_map_host import SETUP
        lua.execute(SETUP)
        st.shown, st.minimized, st.useWorldMap = True, None, True
        G.ApplySettings()
        lua.globals().AzerothGPS_ToggleMap()
        assert G.WorldMapHosted()
    try:
        yield lua, ns, hosted
    finally:
        if hosted:
            lua.execute("WorldMapFrame:Hide() ToggleWorldMap = nil")
        for k, v in was.items():
            st[k] = v
        G.ApplySettings()
        G.Follow()


@pytest.mark.parametrize("world_map", [False, True], indirect=True, ids=["gps-map", "world-map"])
def test_each_raid_shows_its_own_floors_map_in_both_maps(world_map):
    lua, ns, hosted = world_map
    G = ns.GPS
    assert all(ns.Instances[lvl].raid and ns.DungeonMaps[lvl] is not None for lvl in RAIDS)
    every = set().union(*(s for lvl in RAIDS for s in _fids(ns, lvl).values()))
    for lvl in RAIDS:
        fids = _fids(ns, lvl)
        for style in ("minimap", "zone"):
            ns.settings.gps.style = style
            _draw(lua, ns, lvl)
            f, alone = G.DungeonMapShown()
            assert f is not None, (lvl, style, hosted)
            laid = _laid(ns)
            assert laid & fids[f.ui], (lvl, style, hosted)  # (its floor's art)
            assert not laid & (every - fids[f.ui]), (lvl, style, hosted)  # (nothing of another floor or raid)
            if style == "zone":
                assert alone and laid <= fids[f.ui]  # (the world map's styles: the map alone, as a dungeon's)
    # back outside: no raid's map left
    G.Follow()
    _draw(lua, ns)
    assert G.DungeonMapShown()[0] is None and not _laid(ns) & every


@pytest.mark.parametrize("world_map", [False, True], indirect=True, ids=["gps-map", "world-map"])
@pytest.mark.parametrize("lvl", [BWL, NAXX])
def test_a_raids_floors_step_and_the_wheel_zooms_like_a_dungeons(world_map, lvl):
    lua, ns, hosted = world_map
    G = ns.GPS
    fids = _fids(ns, lvl)
    every = set().union(*fids.values())
    ns.settings.gps.style = "minimap"
    _draw(lua, ns, lvl)
    n = len(G.InstanceFloors(lvl))
    assert n >= 2
    seen = set()
    for _ in range(n):
        assert G.FloorStep(False)  # ("-": a floor down)
        _draw(lua, ns)
        f = G.DungeonMapShown()[0]
        laid = _laid(ns)
        assert f is not None and laid & fids[f.ui] and not laid & (every - fids[f.ui]), (lvl, f and f.ui)
        seen.add(f.ui)
        # the wheel zooms in and out; the floor stays
        frame = lua.eval("AzerothGPSFrame")
        z0 = ns.settings.gps.zoom
        frame._scripts.OnMouseWheel(frame, 1)
        _draw(lua, ns)
        if not hosted:
            assert ns.settings.gps.zoom != z0
        assert G.DungeonMapShown()[0].ui == f.ui
        frame._scripts.OnMouseWheel(frame, -1)
        _draw(lua, ns)
        assert G.DungeonMapShown()[0].ui == f.ui
    assert not G.FloorStep(False)  # (the bottom one: no further)
    assert len(seen) >= min(2, len(fids))  # (the floors' heights pick their maps)
    while G.FloorStep(True):  # ("+" back up, past the top: all of them)
        _draw(lua, ns)
        assert G.DungeonMapShown()[0] is not None


def test_ahn_qiraj_temples_floors_go_by_where_the_view_is(game):  # noqa: F811
    # (its two floors' heights overlap, the Vault of C'Thun off to the side: the map is picked by where the view is, as the
    # Scarlet Monastery's wings are; the Temple Gates have none, their rooms off its map's bounds)
    lua, ns = game
    G = ns.GPS
    fl = {f.ui: f for f in ns.DungeonMaps[AQ40].floors.values()}
    assert set(fl) == {319, 321}
    for ui, f in fl.items():
        cx, cy = (f.rooms[1] + f.rooms[3]) / 2, (f.rooms[2] + f.rooms[4]) / 2
        assert G.DungeonMapFloor(AQ40, None, cx, cy).ui == ui
        assert len(G.LayoutDungeonMap(cx, cy, f, 0.0, 300.0, 300.0)) > 0


@pytest.mark.parametrize("lvl", RAIDS)
def test_a_raids_map_shows_the_usual_way_through_like_a_dungeons(game, lvl):  # noqa: F811
    lua, ns = game
    G = ns.GPS
    order = G.BossOrder(lvl)
    rows = [order[i] for i in range(1, len(order) + 1)]
    assert rows and all(r[3] is not None for r in rows)  # (every stop placed)
    path, _zs, legs = G.SuggestedPath(lvl)
    pts = [(path[i], path[i + 1]) for i in range(1, len(path), 2)]
    assert len(legs) == len(rows)  # (a stretch to each boss)
    assert pts
    last = rows[-1]
    assert math.hypot(pts[-1][0] - last[3], pts[-1][1] - last[4]) < 15, last[1]  # (to the last boss)
    at = 0
    for r in rows:  # (past every boss, in order)
        near = [k for k, (x, y) in enumerate(pts) if k >= at and math.hypot(x - r[3], y - r[4]) < 15]
        assert near, (lvl, r[1])
        at = near[0]
    # drawn on its map with the raid's world map under it
    ns.settings.gps.style = "minimap"
    _draw(lua, ns, lvl)
    assert G.DungeonMapShown()[0] is not None
    G.Follow()
