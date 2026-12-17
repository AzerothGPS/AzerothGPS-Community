"""1.4.15: Ironforge's way down to the Hall of Thanes, walked back up (Kooki3z 2026-12-17: "ironforge path to the hall
of thanes dungeon those are still buggy"; players' route flips under the High Seat, 440-480 yd up, the Collector's).

From anywhere on his recorded walk down (1795740878) the route back up to the Great Forge went straight up 20 yd in 4 yd
at (-4861, -1087), from a turn of the walk at 471.5 onto the turn over it at 491.5, through the rock. The city grid's
road link onto the lower turn ended at a point in the next cell over from its surface's; the search read the surface as
that cell's and took its neighbors by the wrong cell's links (CityGrid's CG.LinkEndCell, as the world grid's
LinkEndCell since 1.4.6)."""

from __future__ import annotations

import json
import math
from pathlib import Path

import pytest

lupa = pytest.importorskip("lupa.lua51")

ROOT = Path(__file__).resolve().parents[2]
WALK = 1795740878  # (his walk from the Great Forge down to the Hall of Thanes' way in)
FORGE = (-4841.4, -1050.9, 502.2)  # (the walk's start, by the Great Forge)


@pytest.fixture(scope="module")
def game():
    from azerothgps import worldcoverage as WC
    lua, ns = WC._game()
    ns.Nav.FUN = False
    ns.settings.gps.avoidHostile, ns.settings.gps.avoidHighZones = False, False
    ns.CharDB().faction = "Alliance"
    lua.execute('UnitFactionGroup = function() return "Alliance", "Alliance" end')
    yield lua, ns
    ns.settings.gps.worldGrid = False


def _walk():
    d = json.loads((ROOT / "overrides" / "roads_0.geojson").read_text(encoding="utf-8"))
    f = next(f for f in d["features"] if f["properties"].get("time") == WALK)
    return [(x, y, z) for (x, y), z in zip(f["geometry"]["coordinates"], f["properties"]["zs"])]


def _route(lua, ns, a, b):
    R = ns.Router
    R.SYNC_WALKS = True
    R.Reset()
    R.ClearSegMemo()
    r = R.Route(0, a[0], a[1], b[0], b[1], lua.table_from({"offroad": True, "z": a[2], "tz": b[2]}))
    assert r is not None and r != "pending" and not r.noWay
    n = len(r.pts) // 2
    return r, [(r.pts[2 * i - 1], r.pts[2 * i], r.fz[i]) for i in range(1, n + 1)]


def test_every_capital_s_road_links_end_in_their_surface_s_own_cell(game):
    lua, ns = game
    bad = lua.eval("""function()
      local CG, out = AGPS_NS.CityGrid, {}
      for name in pairs(AGPS_NS.CityGridData or {}) do
        local c = CG.City(name)
        for i, L in ipairs(c.links) do
          if L.bci then
            local n = CG.Count(c, L.bci)
            local f = n > 0 and CG.First(c, L.bci)
            if not (f and L.b >= f and L.b < f + n) then out[#out + 1] = name .. " #" .. i end
          end
        end
      end
      return table.concat(out, ", ")
    end""")()
    assert not bad, bad  # (main: 28 links, 9 of them Ironforge's)


@pytest.mark.parametrize("k", [57, 95, 133, 171, 209])
def test_from_the_way_down_back_up_to_the_great_forge_never_climbs_through_the_rock(game, k):
    lua, ns = game
    w = _walk()
    r, pts = _route(lua, ns, w[k], FORGE)
    assert abs(pts[-1][2] - FORGE[2]) < 3, pts[-1]
    for a, b in zip(pts, pts[1:]):
        d = math.dist(a[:2], b[:2])
        assert abs(a[2] - b[2]) <= 5 + d * 0.6, (k, a, b)  # (main: 471.5 to 491.5 in 4.2 yd at -4861, -1087)
    # (no shorter than the walk up from there: no cut through the turns)
    walked = sum(math.dist(p, q) for p, q in zip(w[:k + 1], w[1:k + 1]))
    assert r.length > 0.8 * walked, (k, r.length, walked)
