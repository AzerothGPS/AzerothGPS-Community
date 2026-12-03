"""1.4.4 (item 150): one-way ground downhill on the world grid. Ground too steep for the mesh (a climb no one makes) but
gentler than a far drop's 45 degrees on the whole is walked DOWN, never up, where the terrain's own slope at every
empty cell between is steep enough that the hole is the slope's (WorldGrid.FAR_DROP_HOLE_SLOPE), gated by its height
as a slope's drop (the player's drop limit).

The first case is Kooki3z's walk in Tirisfal Glades (issue #1022, time 1795911075): up the ridge from the Deathknell
side and down its far side toward Brill, a face the terrain reads 41-46 degrees and the mesh leaves empty from about
112 down to 81. Main has his walk as a one-way road (Data/Roads.lua's ns.RoadOneWay, test_one_way_roads.py: the
Router's graph); the world grid, which routes the open world, went 940 yd round by the road east instead, either way.
The slope rule finds the way down on its own; the way back up is still round.
"""

import math

import pytest

pytest.importorskip("lupa")

DOWN_FROM, DOWN_TO = (1752.0, 1350.0), (1752.0, 1110.0)  # (test_one_way_roads.py's trip over the ridge)
SLIDE = (1730.0, 1180.0)  # (on his walk's way down the far face)
ROUND_YD = 900  # (the way round by the road east, 1.4.3's: 949 down, 937 back)


@pytest.fixture(scope="module")
def game():
    from azerothgps.gameharness import start
    lua, ns = start()
    st = ns.settings.gps
    st.cityGrid, st.worldGrid = True, True
    ns.WorldGrid.Set(True)
    ns.CityGrid.Set(True)
    ns.Nav.FUN = False
    yield lua, ns


def _pts(r):
    p = r.pts
    return [(p[i], p[i + 1]) for i in range(1, len(p), 2)]


def _near(pts, spot, yd):
    for (ax, ay), (bx, by) in zip(pts, pts[1:]):
        dx, dy = bx - ax, by - ay
        t = 0.0 if dx == dy == 0 else max(0.0, min(1.0, ((spot[0] - ax) * dx + (spot[1] - ay) * dy) / (dx * dx + dy * dy)))
        if math.dist((ax + dx * t, ay + dy * t), spot) <= yd:
            return True
    return False


def _route(game, a, b, safe=None):
    lua, ns = game
    st = ns.settings.gps
    was = st.safeDropYd
    if safe:
        st.safeDropYd = safe
    try:
        ns.WorldGrid.Reset()
        ns.Router.WallsChanged()
        r = ns.Router.Route(0, a[0], a[1], b[0], b[1], lua.table())
    finally:
        st.safeDropYd = was
    assert r and not r.noWay and r.pts, (a, b)
    return r


def test_from_deathknell_the_route_goes_down_the_ridge_toward_brill(game):
    r = _route(game, DOWN_FROM, DOWN_TO)
    assert _near(_pts(r), SLIDE, 20), _pts(r)
    assert r.length < 400, r.length


def test_the_way_back_never_climbs_the_face(game):
    r = _route(game, DOWN_TO, DOWN_FROM)
    assert not _near(_pts(r), SLIDE, 20), _pts(r)
    assert r.length > ROUND_YD, r.length


def test_within_a_small_drop_limit_the_way_down_is_his_recorded_walk_as_the_routers(game):
    """The slope rule's way is gated by its height (about 31-38 yd down the face), but since #1044's rebake the grid has
    Kooki3z's own walk down it (overrides/roads_0.geojson, `"oneway": true`: recorded links, his way only), walked, not
    fallen: within a drop limit of 25 yd the route still goes down it, as the Router's own does on ns.RoadOneWay
    (test_one_way_roads.py), and the way back never climbs it (above)."""
    lua, ns = game
    r = _route(game, DOWN_FROM, DOWN_TO, safe=25)
    assert _near(_pts(r), SLIDE, 20), _pts(r)
    assert r.length < 400, r.length
    st = ns.settings.gps
    st.worldGrid = False
    ns.WorldGrid.Set(False)
    try:
        own = _route(game, DOWN_FROM, DOWN_TO, safe=25)
    finally:
        st.worldGrid = True
        ns.WorldGrid.Set(True)
    assert _near(_pts(own), SLIDE, 20) and own.length < 400, own.length


def test_one_way_ground_is_only_where_the_terrain_is_steep(game):
    """Every new entry (`down`) is a way down, never up: it falls FAR_DROP_MIN or more, and 30 degrees or more on the
    whole but less than a far drop's 45 (steeper ones were far drops before)."""
    lua, ns = game
    WG = ns.WorldGrid
    c = WG.Cont(0)
    _route(game, DOWN_FROM, DOWN_TO)
    seen = 0
    for x in range(1690, 1760, 8):
        for y in range(1170, 1215, 8):
            for s in WG.SurfacesAt(c, x, y).values():
                t = WG.Tile(c, s.key)
                fd = WG.FarDrops(c, t, s.s, s.key, s.ci, s.z, s.x, s.y)
                for e in (fd.values() if fd else []):
                    if not e.down:
                        continue
                    seen += 1
                    fall = s.z - e.z
                    yd = math.dist((s.x, s.y), (e.x, e.y))
                    assert fall >= WG.FAR_DROP_MIN
                    assert yd * WG.FAR_DROP_DOWN_SLOPE <= fall < yd * WG.FAR_DROP_STEEP + 1e-9
    assert seen > 0


def test_the_bake_reads_his_walk_as_one_way():
    # (#1044: worldbake.mark_recorded linked a recorded walk both ways whatever its `oneway`; the rebake's grid then
    # climbed the face on the way back)
    from azerothgps.worldbake import recorded_walks

    walks = [w for w in recorded_walks(0) if w[0] == 1795911075]
    assert walks and all(w[4] for w in walks)
    assert not any(w[4] for w in recorded_walks(0) if w[0] != 1795911075)
