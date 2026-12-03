"""Blackrock Mountain to Blackrock Depths' door, his way (1.4.5, items 182/184, Kooki3z 2026-12-01: "the directions turn
you left to go outside when you should initially go past that, across the chain to the center thing to descend
first"). He recorded the right walk (#1037, imported by #1038): from the north entrance round the ring's west side,
across the chain to Forgewright's Tomb, down inside it to the Molten Span, on to the door. From anywhere along its start
the route now follows that walk: never out by the north gap, through the tomb, about as long as he walked it."""

import json
import math

import pytest

pytest.importorskip("lupa")

from test_brd_switchback_142 import BRD, ROOT, game  # noqa: F401

PIECES = (1796168619, 1796168678, 1796168700, 1796168778, 1796168795)  # (#1037's walks, in order)
TOMB = (-7605.0, -1128.0)  # (Forgewright's Tomb's middle: his screenshot's 29.4, 29.4)
OFF_YD = 40  # (the route within this of his walk everywhere: the corridors' width and the door's turns)


def _walk():
    d = json.loads((ROOT / "overrides" / "roads_0.geojson").read_text(encoding="utf-8"))
    out = []
    for t in PIECES:
        f = next(f for f in d["features"] if f["properties"].get("time") == t)
        out += [(x, y, z) for (x, y), z in zip(f["geometry"]["coordinates"], f["properties"]["zs"])]
    return out


def _route(lua, ns, x, y):
    N, G = ns.Nav, ns.GPS
    N.Clear()
    N.ResetGridTrack()
    N.ResetRouteTrack()
    N.ResetTrack()
    N.instanceAt = None
    lua.execute(f"AGPS_T = (AGPS_T or 1000) + 60; AGPS_MAP = 1428; AGPS_POS = {{ {x}, {y}, 0 }}")
    ents = G.InstanceEntrances(0)
    e = next(ents[i] for i in range(1, len(ents) + 1) if ents[i].level == BRD)
    assert G.AddStopAt(e.x, e.y, e.name, e.cont)
    G.ConfirmRoute()
    for _ in range(80):
        lua.execute("AGPS_T = AGPS_T + 0.5")
        G.Update()
        if N.route and not N.route.pending:
            break
    r = N.route
    pts = []
    for p in r.parts.values():
        q = list(p.pts.values())
        pts += [(q[i], q[i + 1]) for i in range(0, len(q), 2)]
    return r, pts


@pytest.mark.parametrize("start", [0, 20, 60, 100])
def test_from_his_walk_the_route_follows_it_through_the_tomb(game, start):  # noqa: F811
    lua, ns = game
    walk = _walk()
    x, y, _ = walk[start]
    r, pts = _route(lua, ns, x, y)
    assert r is not None and pts
    worst = max(min(math.dist(p, w[:2]) for w in walk) for p in pts)
    assert worst <= OFF_YD, worst  # (never out by the north gap: it's far off his walk)
    assert min(math.dist(p, TOMB) for p in pts) < 20  # (down inside the tomb)
    rest = sum(math.dist(a[:2], b[:2]) for a, b in zip(walk[start:], walk[start + 1:]))
    assert r.length < rest * 1.15, (r.length, rest)
