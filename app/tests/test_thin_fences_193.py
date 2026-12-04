"""Thin fences and palisades as walls, the whole map (1.4.5, item 193: Kooki3z 2026-12-01 at Hammerfall, the route through
its palisade and through an iron fence on a stone base, "we should do this everywhere"). The wall finder
(modelwalls.py) joins a palisade's stakes across their gaps (GAP_YD) and counts low fences (LOW_TALL_YD); the shipped
world grid's steps across the walls are cut in place (wallsplice.py)."""

import math

import pytest

from azerothgps import modelwalls as MW
from azerothgps import wallsplice as WS

pytest.importorskip("lupa.lua51")

WEST = (72.2, 31.9)  # (his first screenshot: outside Hammerfall's west palisade)
FENCE = (73.6, 37.2)  # (his second: by the iron fence)


@pytest.fixture(scope="module")
def game():
    from azerothgps import worldcoverage as WC
    lua, ns = WC._game()
    yield lua, ns


def _world(lua, ns, m):
    s = ns.Import.ToStop(lua.eval("{ mapID = 1417, x = %f, y = %f }" % m))
    s = s[0] if isinstance(s, tuple) else s
    return (s.x, s.y)


def _npc(ns, name):
    for n in ns.Layers.ShippedNpcs()[0].values():
        if str(n.name) == name:
            return (n.spawns[2], n.spawns[3])
    raise AssertionError(name)


def test_the_rules_stamped():
    st = MW.stamp()
    for k in ("GAP_YD", "LOW_TALL_YD", "LOW_THIN_YD"):
        assert k + "=" in st
    assert MW.LOW_TALL_YD < MW.TALL_YD and MW.GAP_YD >= MW.RES


def test_the_shipped_walls_have_the_new_rules(game):
    _lua, ns = game
    assert "LOW_TALL_YD=" in str(ns.ModelWalls.stamp)


@pytest.mark.parametrize("spot, who", [(WEST, "Drum Fel"), (FENCE, "Tor'gan")])
def test_hammerfall_lines_cross_a_model_wall(game, spot, who):
    lua, ns = game
    a, b = _world(lua, ns, spot), _npc(ns, who)
    assert ns.Passability.CrossesModelWall(0, a[0], a[1], b[0], b[1]), (who, a, b)


def test_no_new_wall_on_a_bridge_model(game):
    """BRIDGE_SHARE (2026-12-03): Thousand Needles' rope bridge by the Great Lift, its railing 115 yd over the canyon,
    was a low fence of item 193's and an outline is a wall at every height: the canyon floor under it was shut and
    bench trips 43, 49 and 62 went round. The way under it (the base route's step at -4862, -2112) is open again."""
    _lua, ns = game
    assert not ns.Passability.CrossesModelWall(1, -4854.0, -2095.0, -4870.0, -2120.0)
    assert MW.BRIDGE_SHARE > 0 and "BRIDGE_SHARE=" in str(ns.ModelWalls.stamp)
    polys = MW.bridges(1)
    bridge = [p for p in polys if MW._inside(-4865.0, -2123.0, p)]
    assert bridge, "the bridge's outline in Data/Bridges.lua"
    for w in ns.Passability.ModelWallOutlines(1).values():
        v = [w[i] for i in range(1, len(w) + 1)]
        pts = [(v[i], v[i + 1]) for i in range(0, len(v) - 1, 2)]
        assert not MW.on_bridge(pts, bridge)


def test_tiles_decode_and_encode_back():
    S = WS.Shipped(0)
    keys = sorted(S.raw)[::25]
    for k in keys:
        T = S.tile(k)  # (raises when its string doesn't come back)
        assert T.n == sum(T.cnt)


def test_no_grid_step_crosses_a_wall_round_hammerfall(game):
    """The splice's invariant (the bake's, worldbake.cut_wall_links): no shipped step across a shipped model wall."""
    lua, ns = game
    hx, hy = _world(lua, ns, (73.6, 34.0))
    segs = [s for s in WS.wall_segments(0) if math.dist((s[0], s[1]), (hx, hy)) < 400]
    assert segs
    S = WS.Shipped(0)
    assert WS.cut(S, segs, log=lambda *_: None)["links"] == 0
