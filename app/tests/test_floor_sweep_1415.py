"""1.4.15: the floor sweep (Kooki3z 2026-12-17, after #1509 and #1510 "work beautifully": "consider this type of fix for
any reported route flips and any building with multiple floors this could happen in").

The two kinds of bug, checked everywhere they can happen rather than where they were walked:
- A road link's end read as the next cell's surface (#1509: Ironforge's way down to the Hall of Thanes). The city grids'
  links are checked by test_thanes_way_up_1415 and the Eastern Kingdoms' and Kalimdor's world grid links by
  test_dam_canyon_147; here every other continent's world grid. (The building grids' and fine patches' links are their
  drops, made from the cell next door itself: BuildingGrid's BG.AddDrops.)
- The floor followed left on the floor below (or above) a ramp walked (#1510: Forgewright's Tomb's coil over the Molten
  Span). Every road that climbs TRACK_STEP x 2 and more in halls under the ground (Nav.InHallsUnderGround), walked up and
  down from a few yards along the road it starts from: the floor followed at its far end is its far end's. The coil
  from the span's side still stayed on the span: the span's road, joined to the one followed, kept 181 for the coil's
  first yards, and from the look after the climb was more than one look's (Nav.TrackCityZ's way walked since a road of
  the floor followed was last stood on, track.ox/oy).

Left as they are (KNOWN): two roads at about the same height that cross or run side by side a yard or two apart, one
climbing, one not. With no height from the game nothing tells which one the player is on.
"""

from __future__ import annotations

import pytest

lupa = pytest.importorskip("lupa.lua51")

# (cont, x, y, why): a ramp's foot within 12 yd of one of these may end off its floor
KNOWN = [
    (0, -10639.0, -3467.0, "Swamp of Sorrows' sunken temple: the coil crossed by a slower ramp at about -1"),
    (1, 7652.0, -2980.0, "Timbermaw Hold's Moonglade side: a ramp a yard beside the tunnel's level road"),
]
BRM_COIL = (0, -7538.0, -1072.0)  # (Forgewright's Tomb's coil's foot, on the Molten Span)


@pytest.fixture(scope="module")
def game():
    from azerothgps.gameharness import start
    lua, ns = start()
    st = ns.settings.gps
    st.cityGrid, st.worldGrid = True, True
    ns.WorldGrid.Set(True)
    ns.CityGrid.Set(True)
    ns.Nav.FUN = False
    lua.execute("AGPS_LEVEL = 60; AGPS_T = (AGPS_T or 1000)")
    yield lua, ns
    lua.execute("IsIndoors = function() return false end")
    ns.Nav.ResetCityTrack()
    ns.Nav.ResetTrack()


def test_every_other_continent_s_world_grid_links_end_in_their_surface_s_own_cell(game):
    lua, ns = game
    bad = lua.eval("""function()
      local WG, out, conts = AGPS_NS.WorldGrid, {}, 0
      for cont in pairs(AGPS_NS.WorldGridData or {}) do
        if cont ~= 0 and cont ~= 1 then
          conts = conts + 1
          local c = WG.Cont(cont)
          for rk in pairs(c.d.regions or {}) do
            local rx, ry = rk:match("(%d+):(%d+)")
            WG.LoadRegion(c, tonumber(rx), tonumber(ry))
          end
          for i, L in ipairs(c.links) do
            local ci = WG.LinkEndCell(c, L)
            local t = WG.Tile(c, L.bkey)
            local s = L.b - L.bkey * WG.SHIFT
            local f = ci and t and WG.First(t, ci)
            if not (f and s >= f and s < f + WG.Count(t, ci)) then out[#out + 1] = cont .. " #" .. i end
          end
        end
      end
      return table.concat(out, ", "), conts
    end""")
    got, conts = bad()
    assert conts >= 1 and not got, got


WALK_RAMPS = """function(level)
  local N, R = AGPS_NS.Nav, AGPS_NS.Router
  R.SYNC_WALKS = true
  R.HeightsNear(level, 0, 0, 8)
  local g = R.DebugGraph(level)
  local hz = g and (g.z or g.nz)
  local out = {}
  if not hz then return out end
  local adj = {}
  for ej, f in ipairs(g.e) do
    adj[f[1]] = adj[f[1]] or {}
    adj[f[2]] = adj[f[2]] or {}
    table.insert(adj[f[1]], ej)
    table.insert(adj[f[2]], ej)
  end
  local function Points(e) -- (a road's points, first node's end first)
    local P = {}
    for i = 5, #e - 1, 2 do P[#P + 1] = { e[i], e[i + 1] } end
    return P
  end
  local function Along(P, d) -- (x, y at d yd along points P)
    local acc = 0
    for i = 2, #P do
      local seg = math.sqrt((P[i][1] - P[i - 1][1]) ^ 2 + (P[i][2] - P[i - 1][2]) ^ 2)
      if acc + seg >= d or i == #P then
        local t = math.max(0, math.min(1, (d - acc) / math.max(seg, 1e-6)))
        return P[i - 1][1] + (P[i][1] - P[i - 1][1]) * t, P[i - 1][2] + (P[i][2] - P[i - 1][2]) * t
      end
      acc = acc + seg
    end
    return P[#P][1], P[#P][2]
  end
  IsIndoors = function() return true end
  for ei, e in ipairs(g.e) do
    local za, zb = hz[e[1]], hz[e[2]]
    if za and zb and za > -9000 and zb > -9000 and math.abs(zb - za) >= 2 * N.TRACK_STEP and e[3] >= 6
        and math.abs(zb - za) <= e[3] and not (g.drops and g.drops[ei]) and e[4] ~= R.SOURCE_LIFT
        and e[4] ~= R.SOURCE_SWIM then
      local P = Points(e)
      local len = 0
      for i = 2, #P do len = len + math.sqrt((P[i][1] - P[i - 1][1]) ^ 2 + (P[i][2] - P[i - 1][2]) ^ 2) end
      local fx, fy = Along(P, 0)
      if #P >= 2 and len >= 6 and N.InHallsUnderGround(level, fx, fy) and not N.InCapital(level, fx, fy) then
        for way = 1, 2 do
          local foot, z0, z1 = way == 1 and e[1] or e[2], way == 1 and za or zb, way == 1 and zb or za
          local pts = {}
          -- (the way there: 6, 4, 2 yd along the flattest other road from the foot's node, else straight on)
          local best, bdz
          for _, ej in ipairs(adj[foot]) do
            local f = g.e[ej]
            local other = f[1] == foot and f[2] or f[1]
            if ej ~= ei and not (g.drops and g.drops[ej]) and hz[other] then
              local s = math.abs(hz[other] - z0) / math.max(f[3], 1)
              if not best or s < bdz then best, bdz = ej, s end
            end
          end
          if best then
            local f = g.e[best]
            local Q = Points(f)
            if f[1] ~= foot then
              local r = {}
              for i = #Q, 1, -1 do r[#r + 1] = Q[i] end
              Q = r
            end
            for _, d in ipairs({ 6, 4, 2 }) do
              local x, y = Along(Q, math.min(d, f[3]))
              pts[#pts + 1] = { x, y }
            end
          end
          if not best then
            -- (a road with no other at its foot (the coil's, 3.5 yd over the span): walked onto from straight on)
            local x1, y1 = Along(P, way == 1 and 0 or len)
            local x2, y2 = Along(P, way == 1 and math.min(2, len) or math.max(0, len - 2))
            local dx, dy = x1 - x2, y1 - y2
            local dl = math.max(math.sqrt(dx * dx + dy * dy), 1e-6)
            for k = 3, 1, -1 do pts[#pts + 1] = { x1 + dx / dl * 2 * k, y1 + dy / dl * 2 * k } end
          end
          local nPre = #pts
          local n = math.max(1, math.floor(len / 2))
          for k = 0, n do
            local d = way == 1 and len * k / n or len - len * k / n
            local x, y = Along(P, d)
            pts[#pts + 1] = { x, y }
          end
          N.ResetCityTrack()
          N.ResetTrack()
          AGPS_T = AGPS_T + 60
          AGPS_POS = { pts[1][1], pts[1][2], 0 }
          N.SetTrackForTests(level, pts[1][1], pts[1][2], z0)
          local got
          for _, p in ipairs(pts) do
            AGPS_T = AGPS_T + 0.3
            AGPS_POS[1], AGPS_POS[2] = p[1], p[2]
            got = N.TrackCityZ(level, p[1], p[2])
          end
          out[#out + 1] = { pts[nPre + 1][1], pts[nPre + 1][2], z0, z1, got or false }
        end
      end
    end
  end
  IsIndoors = function() return false end
  return out
end"""


def test_walked_up_or_down_every_ramp_in_halls_under_the_ground_the_floor_followed_is_its_far_end_s(game):
    lua, ns = game
    walk = lua.eval(WALK_RAMPS)
    walked, off, coil = 0, [], 0
    for level in (0, 1):
        res = walk(level)
        for k in range(1, len(res) + 1):
            x, y, z0, z1, got = (res[k][j] for j in range(1, 6))
            walked += 1
            if level == BRM_COIL[0] and abs(x - BRM_COIL[1]) < 12 and abs(y - BRM_COIL[2]) < 12:
                coil += 1
            if got is not False and abs(got - z1) > 4:
                if not any(level == c and abs(x - kx) < 12 and abs(y - ky) < 12 for c, kx, ky, _ in KNOWN):
                    off.append((level, round(x), round(y), round(z0, 1), round(z1, 1), round(got, 1)))
    assert walked > 100 and coil >= 2, (walked, coil)
    # (main: Forgewright's Tomb's coil from the span's side, both of its roads, stayed on the span's 181)
    assert not off, off
