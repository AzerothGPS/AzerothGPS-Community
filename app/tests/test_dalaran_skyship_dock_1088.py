"""Issue #1088 (a website report, 1.4.7): "Route to Dalaran skyship dock (on the Dalaran side) routes to the ground
rather than up on the platform": the route went round the outside of Dalaran and ended under the platform.

Old Dalaran's skycutter (Data/Transports.lua, the Alliance's ride to Valanaar Skydocks, Zephras Isle) waits 8 yd off
the city's dock platform; its row had the ship's own spot and no height, outside the town's fence (finepatch.WALLED),
so the walk to it was the world grid's, on the crater's ground (z 35) under the platform. The row now has the
platform's spot and height (addon_data.DOCK_SPOTS: z 80.6, where characters stood on it in the server's GM.log), and
the walk goes through the city to the platform."""

from __future__ import annotations

import math
import re
from pathlib import Path

import pytest

lupa = pytest.importorskip("lupa.lua51")

ROW = '"Old Dalaran Ruins, Alterac Mountains", "Valanaar Skydocks, Zephras Isle"'
TRANSPORTS = Path(__file__).resolve().parents[2] / "addon" / "AzerothGPS" / "Data" / "Transports.lua"
PLATFORM_Z = 80.6  # (GM.log: characters waiting on the platform at z 80.54-80.56)
ECLIPSE_WITH_SHEARS = (262.1, 232.6)  # (inside the city: test_dalaran_walls.py's)
MISTY_SHORE = (683.3, -16.7)  # (outside, east of the city)
SOUTH_GATE = (5.0, 214.0)  # (the ramp up to the city's south gate)


def test_the_dock_row_is_on_the_platform():
    from azerothgps.addon_data import DOCK_SPOTS

    row = next(line for line in TRANSPORTS.read_text(encoding="utf-8").splitlines() if ROW in line)
    x, y = (float(v) for v in re.match(r"\s*\{ 0, (-?[\d.]+), (-?[\d.]+),", row).groups())
    z = float(re.search(r"z1 = (-?[\d.]+)", row).group(1))
    assert (x, y, z) == DOCK_SPOTS["Old Dalaran Ruins, Alterac Mountains"]
    assert abs(z - PLATFORM_Z) < 1


@pytest.fixture(scope="module")
def game():
    from azerothgps import worldcoverage as WC
    lua, ns = WC._game()
    ns.Nav.FUN = False
    ns.settings.gps.avoidHostile, ns.settings.gps.avoidHighZones = False, False
    yield lua, ns
    ns.settings.gps.worldGrid = False
    ns.settings.gps.cityGrid = False


def _dock(ns):
    t = next(ns.Transports[i] for i in range(1, len(ns.Transports) + 1)
             if ns.Transports[i][9] == "Old Dalaran Ruins, Alterac Mountains")
    return t[2], t[3], t.z1


def _route(lua, ns, a):
    # (as Nav's walk to a ride: the ride's end, at its height, Nav's EndZ)
    x, y, z = _dock(ns)
    R = ns.Router
    R.SYNC_WALKS = True
    R.Reset()
    R.ClearSegMemo()
    r = R.Route(0, a[0], a[1], x, y, lua.table_from({"offroad": True, "tz": z}))
    assert r is not None and r != "pending" and not r.noWay
    pts = [(r.pts[i], r.pts[i + 1]) for i in range(1, len(r.pts) + 1, 2)]
    fz = [r.fz[i] for i in range(1, len(r.fz) + 1)] if r.fz else []
    assert len(fz) == len(pts)
    return pts, fz


def _dist_to(pts, p):
    best = math.inf
    for (x1, y1), (x2, y2) in zip(pts, pts[1:]):
        dx, dy = x2 - x1, y2 - y1
        L2 = dx * dx + dy * dy
        t = 0.0 if L2 == 0 else max(0.0, min(1.0, ((p[0] - x1) * dx + (p[1] - y1) * dy) / L2))
        best = min(best, math.hypot(x1 + t * dx - p[0], y1 + t * dy - p[1]))
    return best


def test_the_dock_is_in_dalarans_fence_on_a_patch_floor(game):
    lua, ns = game
    x, y, z = _dock(ns)
    FPL = ns.FinePatch
    assert FPL.FenceAt(0, x, y)
    assert ns.Router.GroundZ(0, x, y) < PLATFORM_Z - 5  # (the ground the old row's walk ended on: 35 under the ship)
    fz = FPL.FenceZ(0, x, y, z)
    assert fz is not None and abs(fz - PLATFORM_Z) < 3


def test_from_inside_the_city_the_route_stays_up_and_ends_on_the_platform(game):
    lua, ns = game
    pts, fz = _route(lua, ns, ECLIPSE_WITH_SHEARS)
    x, y, _ = _dock(ns)
    assert math.dist(pts[-1], (x, y)) < 3
    assert abs(fz[-1] - PLATFORM_Z) < 3, fz[-5:]
    # (never down onto the crater's ground round the outside or under the platform: the city's floors the whole way)
    low = [(round(p[0]), round(p[1]), round(z)) for p, z in zip(pts, fz) if z < PLATFORM_Z - 4]
    assert not low, low[:8]


def test_from_outside_the_city_the_route_goes_in_by_the_gate_and_ends_on_the_platform(game):
    lua, ns = game
    pts, fz = _route(lua, ns, MISTY_SHORE)
    x, y, _ = _dock(ns)
    assert math.dist(pts[-1], (x, y)) < 3
    assert abs(fz[-1] - PLATFORM_Z) < 3, fz[-5:]
    assert _dist_to(pts, SOUTH_GATE) <= 25, "not in by the south gate"
    # (once up on the city's floors it stays there: no drop back to the ground under the platform)
    first_up = next(i for i, z in enumerate(fz) if z >= PLATFORM_Z - 4)
    low = [(round(p[0]), round(p[1]), round(z)) for p, z in zip(pts[first_up:], fz[first_up:]) if z < PLATFORM_Z - 4]
    assert not low, low[:8]
