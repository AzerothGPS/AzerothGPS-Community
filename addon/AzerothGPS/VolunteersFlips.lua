-- Data volunteers, the route flips (1.4.6; Kooki3z 2026-12-02: "anytime a path seems to flip direction while being
-- followed because thats an indicator of a floor issue"). While a Scanner or Collector follows a route (moving, a
-- route shown and worked out, not a flight, a taxi, a vehicle, not dead or a ghost unless the trip is the corpse run,
-- no simulated player), each second (VolunteersPlaces.lua's ticker) the way the route says to go right where the
-- player is (V.RouteWay: the route's piece nearest them, its earliest within FLIP_SAME_YD of the nearest, so a hairpin's
-- way back isn't taken for it) is kept with where the player went. A flip:
--   * FLIP_BEFORE_MIN to FLIP_BEFORE_MAX seconds ago the player followed it (within FLIP_ON_ROUTE_YD of the route, its
--     way within FLIP_FOLLOW_DEG of where they were going) and moved FLIP_MOVE_YD or more since;
--   * now, and a second before too, the way is FLIP_DEG or more off what it was, against where they still go;
--   * they kept going forward (their own heading changed less than FLIP_KEEP_DEG, and they moved FLIP_STEP_YD or more
--     in the last second) and the stop is more than
--     FLIP_DEST_YD away (walking past it turns the arrow round).
-- The route worked out again ("r") or the same one ("t"). Kept (`flips`, type "f"): the spot, the floor followed (the
-- best height the client gives: none of its own), the map, subzone, continent or instance, the route's height there
-- before and after (`zb`, `za`: the floor the router picked), the stop, the route's first FLIP_LEGS points, the times
-- and a count; one per FLIP_CELL cell (V.KeyOf), at most V.CAPS.flips. Nothing else: no names, no settings.
local _, ns = ...
local V = ns.Volunteers
if not V then return end

V.FLIP_DEG = 150
V.FLIP_FOLLOW_DEG = 60
V.FLIP_KEEP_DEG = 45
V.FLIP_BEFORE_MIN, V.FLIP_BEFORE_MAX = 2, 6
V.FLIP_MOVE_YD = 4
V.FLIP_STEP_YD = 0.5
V.FLIP_ON_ROUTE_YD = 8
V.FLIP_SAME_YD = 2
V.FLIP_DEST_YD = 25
V.FLIP_CELL = 10
V.FLIP_LEGS = 6
V.FLIP_QUIET = 10 -- (seconds after a flip before the next can be told)
V.FLIP_SAMPLES = 10
V.FLIP_SEARCH = 40 -- (the route's pieces looked at from its progress on)

local samples = {}
local quietTill = -math.huge
function V.ResetFlips()
  samples = {}
  quietTill = -math.huge
end
V.flipSamples = function() return samples end

-- The angle between two headings, 0 to 180 degrees.
local function Off(a, b)
  local d = math.abs(a - b) % (2 * math.pi)
  if d > math.pi then d = 2 * math.pi - d end
  return d * 180 / math.pi
end
V.AngleOff = Off
local function Heading(dx, dy) return math.atan2(dy, dx) end

-- The way route `r`'s walk says to go at (px, py): its heading, the piece's index, the distance off it and the
-- route's height there. nil when the route has no walk on `cont`.
function V.RouteWay(r, cont, px, py)
  local full = r and r.fullFirst
  local pts = full and full.pts
  if not (pts and #pts >= 4) or (full.cont ~= nil and full.cont ~= cont) then return nil end
  local n = #pts / 2
  local i0 = math.max(1, (r.followIdx or 1) - 1)
  local list, best = {}, math.huge
  for i = i0, math.min(n - 1, i0 + V.FLIP_SEARCH) do
    local ax, ay, bx, by = pts[2 * i - 1], pts[2 * i], pts[2 * i + 1], pts[2 * i + 2]
    local vx, vy = bx - ax, by - ay
    local L2 = vx * vx + vy * vy
    if L2 > 0.01 then
      local t = math.max(0, math.min(1, ((px - ax) * vx + (py - ay) * vy) / L2))
      local d = math.sqrt((ax + vx * t - px) ^ 2 + (ay + vy * t - py) ^ 2)
      list[#list + 1] = { i = i, d = d, t = t, h = Heading(vx, vy) }
      if d < best then best = d end
    end
  end
  for _, s in ipairs(list) do
    if s.d <= best + V.FLIP_SAME_YD then
      local fz = full.fz
      local za, zb = fz and fz[s.i], fz and fz[s.i + 1]
      return s.h, s.i, s.d, (za and zb) and (za + (zb - za) * s.t) or za
    end
  end
  return nil
end

-- Whether the player is following a route now (the route, the player's spot), else nil.
function V.Following()
  if not V.On() then return nil end
  local Geo, N = ns.Geo, ns.Nav
  if not N or (Geo.Simulated and Geo.Simulated()) then return nil end
  local r, d = N.route, N.dest
  if not (r and d) or r.flying or r.pending or N.paused then return nil end
  if N.StandIn and N.StandIn() then return nil end
  if (UnitOnTaxi and UnitOnTaxi("player")) or (UnitInVehicle and UnitInVehicle("player")) then return nil end
  if UnitIsDeadOrGhost and UnitIsDeadOrGhost("player") and not d.corpse then return nil end
  local x, y, cont = Geo.RealPlayerWorld()
  if not x then return nil end
  return r, d, x, y, cont
end

-- The route's first FLIP_LEGS points from piece `i` on: "x:y:z/..." in tenths of a yard, base 36.
function V.LegsText(r, i)
  local full = r.fullFirst
  local pts, fz = full.pts, full.fz
  local out = {}
  for k = i, math.min(#pts / 2, i + V.FLIP_LEGS - 1) do
    local z = fz and fz[k]
    out[#out + 1] = V.To36(pts[2 * k - 1] * 10) .. ":" .. V.To36(pts[2 * k] * 10) .. ":" .. (z and V.To36(z * 10) or "")
  end
  return table.concat(out, "/")
end

-- A second's look: the flip noted when there is one (its record), else nil.
function V.FlipSample(now)
  now = now or GetTime()
  local r, d, x, y, cont = V.Following()
  if not r then
    samples = {}
    return nil
  end
  local way, idx, off, rz = V.RouteWay(r, cont, x, y)
  local s = { t = now, x = x, y = y, way = way, idx = idx, off = off, rz = rz, route = r }
  samples[#samples + 1] = s
  while #samples > V.FLIP_SAMPLES do table.remove(samples, 1) end
  if not way or now < quietTill then return nil end
  local dd = (d.cont == nil or d.cont == cont) and d.x and math.sqrt((d.x - x) ^ 2 + (d.y - y) ^ 2) or math.huge
  if dd <= V.FLIP_DEST_YD then return nil end
  local last = samples[#samples - 1]
  if not (last and last.way) then return nil end
  -- (still going: moved FLIP_STEP_YD or more since the last look)
  local sx, sy = x - last.x, y - last.y
  if sx * sx + sy * sy < V.FLIP_STEP_YD ^ 2 then return nil end
  for i = #samples - 2, 1, -1 do
    local b = samples[i]
    local age = now - b.t
    if age > V.FLIP_BEFORE_MAX then break end
    if age >= V.FLIP_BEFORE_MIN and b.way and b.off <= V.FLIP_ON_ROUTE_YD then
      -- (where the player went: from b to the look between, and on to now)
      local mid = samples[math.floor((i + #samples) / 2)]
      local m1x, m1y, m2x, m2y = mid.x - b.x, mid.y - b.y, x - mid.x, y - mid.y
      local moved = math.sqrt((x - b.x) ^ 2 + (y - b.y) ^ 2)
      if moved >= V.FLIP_MOVE_YD and m1x * m1x + m1y * m1y >= 1 and m2x * m2x + m2y * m2y >= 1 then
        local h1, h2 = Heading(m1x, m1y), Heading(m2x, m2y)
        if Off(b.way, h1) <= V.FLIP_FOLLOW_DEG and Off(h1, h2) < V.FLIP_KEEP_DEG
          and Off(h1, Heading(sx, sy)) < V.FLIP_KEEP_DEG
          and Off(b.way, way) >= V.FLIP_DEG and Off(b.way, last.way) >= V.FLIP_DEG
          and Off(way, h2) >= 180 - V.FLIP_FOLLOW_DEG then
          quietTill = now + V.FLIP_QUIET
          samples = {}
          return V.NoteFlip(r, d, b, s, cont)
        end
      end
    end
  end
  return nil
end

-- The flip's `why`: "t" the same route turned, else "r" worked out again, and since 1.4.11 the reroute's kind after it
-- when one was noted since the look while following (Nav's N.NoteReroute: "roff", "rfloor", "rfaster", "rsearch",
-- "rsettings", "rstop", "rmode", "rzone", "rother"). Letters only, as the field always was: an older Collector reads it.
function V.FlipWhy(b, r)
  if b.route == r then return "t" end
  local lr = ns.Nav and ns.Nav.lastReroute
  if lr and type(lr.kind) == "string" and lr.at >= (b.t or 0) - 1 and lr.kind:find("^[a-z]+$") and #lr.kind <= 11 then
    return "r" .. lr.kind
  end
  return "r"
end
-- The flip kept (b: the look while following, s: now's).
function V.NoteFlip(r, d, b, s, cont)
  local w = V.Where and V.Where() or {}
  local stamp = time and time() or 0
  local dz = d.z
  if dz == nil and ns.Nav.StopZ then
    local ok, z = pcall(ns.Nav.StopZ, d)
    dz = ok and type(z) == "number" and z or nil
  end
  return V.MergeTyped({ t = "f", cont = cont, x = s.x, y = s.y, z = w.z or s.rz, map = w.map, zb = b.rz, za = s.rz,
    dc = d.cont, dx = d.x, dy = d.y, dz = dz, why = V.FlipWhy(b, r), first = stamp, last = stamp, n = 1,
    legs = V.LegsText(r, s.idx), sub = w.sub })
end
