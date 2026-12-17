"""1.4.15: Blackrock Mountain, walked up from the door of Blackrock Depths (Kooki3z 2026-12-17: "for 1.4.15 we should
consider the same fix for blackrock mountain ... those are still buggy").

Walked up his recorded walk from the door (#1037's pieces, backwards) the floor followed stayed on the Molten Span's
(181) the whole way up Forgewright's Tomb's coil and on round the ring (264): 256 of the walk's 459 steps off by more
than 4 yd, and every route worked out again on the way started down on the span. The coil's road leaves the span's at
about 0.6 yd up a yard: between two looks the walk was 4.1 yd up it, past Nav.TRACK_STEP, while the span's road at the
height followed was still near (Nav.TrackCityZ, the roads joined to the one followed). A joined road stood on now may
climb a ramp's height for the way walked (Nav.TRACK_RAMP_SLOPE).

(Booty Bay's fix, a walled 2 yd patch over the mountain (finepatch.WALLED, cluster 1067 as baked on 2026-12-17), was
tried again for 1.4.15 and held: see finepatch.WALLED_HELD.) The data volunteers' route flips in the mountain were all
on the way to the door, in the tomb's coil, the Grinding Quarry and the Masonary: routes from them are checked too."""

from __future__ import annotations

import json
import math
from pathlib import Path

import pytest

lupa = pytest.importorskip("lupa.lua51")

ROOT = Path(__file__).resolve().parents[2]
NORTH = (1796168619, 1796168678, 1796168700, 1796168778, 1796168795)  # (#1037: the north way in to the door, his walk)
BRD_DOOR = (-7179.5, -922.7, 166.2)
# (the data volunteers' route flips on the way to the door: their spots and heights)
FLIPS = [(-7595.0, -1137.1, 233.6), (-7466.0, -1022.5, 173.5), (-7308.8, -909.5, 166.8)]


@pytest.fixture(scope="module")
def game():
    from azerothgps.gameharness import start
    lua, ns = start()
    st = ns.settings.gps
    st.cityGrid, st.worldGrid = True, True
    ns.WorldGrid.Set(True)
    ns.CityGrid.Set(True)
    ns.Nav.FUN = False
    st.avoidHostile, st.avoidHighZones = False, False
    ns.CharDB().faction = "Alliance"
    lua.execute('UnitFactionGroup = function() return "Alliance", "Alliance" end')
    lua.execute("IsIndoors = function() return true end")
    lua.execute("AGPS_LEVEL = 60")
    yield lua, ns
    lua.execute("IsIndoors = function() return false end")


def _walk(pieces):
    d = json.loads((ROOT / "overrides" / "roads_0.geojson").read_text(encoding="utf-8"))
    out = []
    for t in pieces:
        f = next(f for f in d["features"] if f["properties"].get("time") == t)
        pts = [(x, y, z) for (x, y), z in zip(f["geometry"]["coordinates"], f["properties"]["zs"])]
        out += pts if not out else pts[1:]
    return out


def _dense(pts, step=2.0):
    out = []
    for a, b in zip(pts, pts[1:]):
        n = max(1, int(math.dist(a[:2], b[:2]) / step))
        out += [tuple(a[j] + (b[j] - a[j]) * k / n for j in range(3)) for k in range(n)]
    return out + [pts[-1]]


def test_walked_up_from_the_door_of_blackrock_depths_the_floor_followed_is_the_walk_s(game):
    lua, ns = game
    N, G = ns.Nav, ns.GPS
    pts = _dense(_walk(NORTH)[::-1])
    x0, y0, _ = pts[0]
    xe, ye, _ = pts[-1]
    N.Clear()
    N.ResetGridTrack()
    N.ResetRouteTrack()
    N.ResetTrack()
    N.instanceAt = None
    lua.execute(f"AGPS_T = (AGPS_T or 1000) + 120; AGPS_MAP = 1428; AGPS_POS = {{ {x0}, {y0}, 0 }}")
    assert G.AddStopAt(xe, ye, "the north way in", 0)
    G.ConfirmRoute()
    lua.execute("""
      AGPS_STARTS = {}
      local N = AGPS_NS.Nav
      AGPS_REAL_START_FLOOR = AGPS_REAL_START_FLOOR or N.StartFloor
      N.StartFloor = function(cont, px, py)
        local z, zs, c = AGPS_REAL_START_FLOOR(cont, px, py)
        AGPS_STARTS[#AGPS_STARTS + 1] = { px, py, z or false }
        return z, zs, c
      end
    """)
    try:
        for _ in range(20):
            lua.execute("AGPS_T = AGPS_T + 0.5")
            G.Update()
        off, starts = [], []
        for i, (x, y, z) in enumerate(pts):
            lua.execute(f"AGPS_T = AGPS_T + 0.3; AGPS_POS[1], AGPS_POS[2] = {x}, {y}")
            n0 = len(lua.eval("AGPS_STARTS"))
            G.Update()
            ss = lua.eval("AGPS_STARTS")
            for k in range(n0 + 1, len(ss) + 1):
                sz = ss[k][3]
                if sz is not False and abs(sz - z) > 5:
                    starts.append((i, round(x), round(y), round(z, 1), round(sz, 1)))
            got = N.PlayerFloorZ(0)
            if i > 5 and (got is None or abs(got - z) > 4):
                off.append((i, round(x), round(y), round(z, 1), got and round(got, 1)))
        # (main: 225 of the 459 steps on the span's 181 up the coil and round the ring, and 39 routes worked out again
        # from it. Left: the last stretch down from the ring to the north way in, 21 steps a few yards over the walk)
        assert len(off) <= 25, off[:12]
        assert not starts, starts[:8]
    finally:
        lua.execute("if AGPS_REAL_START_FLOOR then AGPS_NS.Nav.StartFloor = AGPS_REAL_START_FLOOR end")
        N.Clear()


@pytest.mark.parametrize("spot", FLIPS)
def test_from_the_volunteers_flips_the_door_of_blackrock_depths_is_reached_on_its_floor(game, spot):
    lua, ns = game
    R = ns.Router
    R.SYNC_WALKS = True
    R.Reset()
    R.ClearSegMemo()
    r = R.Route(0, spot[0], spot[1], BRD_DOOR[0], BRD_DOOR[1],
                lua.table_from({"offroad": True, "z": spot[2], "tz": BRD_DOOR[2]}))
    assert r is not None and r != "pending" and not r.noWay
    n = len(r.pts) // 2
    pts = [(r.pts[2 * i - 1], r.pts[2 * i], r.fz[i]) for i in range(1, n + 1)]
    assert math.dist(pts[-1][:2], BRD_DOOR[:2]) < 5 and abs(pts[-1][2] - BRD_DOOR[2]) < 3, pts[-1]
    for a, b in zip(pts, pts[1:]):
        if b[2] > a[2]:  # (a climb: never more than a ramp's)
            assert b[2] - a[2] <= 5 + math.dist(a[:2], b[:2]) * 0.6, (a, b)
