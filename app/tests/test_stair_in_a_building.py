"""Issue #1042: a stair with heights inside a building (Brill's inn) keeps its foot on the inside roads. #1041's
Router.WithTracks `shut` (a road with no floor stays off a building's inside roads, #1040) read `fl` above its
`local` declaration: a nil global, so every track, a stair with its heights too, counted as floorless, and the inn's
stairs lost their foot link (upstairs cut off from the ground floor)."""

import math

import pytest

FOOT, TOP = (2248.4, 247.3), (2256.4, 247.3)
TIME = 1790000099


@pytest.fixture(scope="module")
def game():
    pytest.importorskip("lupa.lua51")
    from azerothgps.gameharness import start
    return start()


def test_a_shipped_stair_in_brills_inn_joins_its_floors(game):
    lua, ns = game
    R = ns.Router
    saved = (ns.FloorTracks, ns.db.tracks)
    try:
        lua.execute(f"""
          AGPS_NS.FloorTracks = {{ [0] = {{ {{ op = "add", time = {TIME}, pts = {{ {FOOT[0]}, {FOOT[1]}, {TOP[0]},
            {TOP[1]} }}, zs = {{ 34.5, 41.5 }}, stair = true }} }} }}
          AGPS_NS.db.tracks = {{}}
        """)
        ns.Record.Changed()
        R.Reset()
        R.NearestEdges(0, 2252.4, 247.3)
        g = R.DebugGraph(0)
        stairs = [e for e in g.e.values() if e[4] == R.SOURCE_STAIR and math.dist((e[5], e[6]), FOOT) <= 3]
        assert len(stairs) == 1, "the stair's foot isn't joined to the inn's ground floor"
        e = stairs[0]
        assert sorted([g.nz[e[1]], g.nz[e[2]]]) == [34.5, 41.5]
    finally:
        ns.FloorTracks, ns.db.tracks = saved
        ns.Record.Changed()
        R.Reset()


def test_a_drawn_stair_in_brills_inn_joins_its_floors(game):
    lua, ns = game
    R = ns.Router
    saved = ns.db.tracks
    try:
        lua.execute(f"""
          AGPS_NS.db.tracks = {{ {{ op = "add", stair = true, drawn = true, continent = 0, time = {TIME + 1},
            pts = {{ {FOOT[0]}, {FOOT[1]}, {TOP[0]}, {TOP[1]} }}, zs = {{ 34.5, 41.5 }} }} }}
        """)
        ns.Record.Changed()
        R.Reset()
        R.NearestEdges(0, 2252.4, 247.3)
        g = R.DebugGraph(0)
        stairs = [e for e in g.e.values() if e[4] == R.SOURCE_STAIR and math.dist((e[5], e[6]), FOOT) <= 3]
        assert stairs, "the drawn stair's foot isn't joined to the inn's ground floor"
        assert sorted([g.nz[stairs[0][1]], g.nz[stairs[0][2]]]) == [34.5, 41.5]
    finally:
        ns.db.tracks = saved
        ns.Record.Changed()
        R.Reset()
