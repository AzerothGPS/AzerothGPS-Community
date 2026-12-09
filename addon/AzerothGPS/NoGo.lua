-- No-go areas (1.4.10, Track C item 17, Kooki3z's ideas list: "Let players paint an area for routes to avoid, not only a
-- line"): an area drawn on the map (the map menu's Draw a No-Go Area: the farming area's lasso, GPSFrame's drawKind
-- "nogo", the mouse's drag or a controller's corners) that routes keep out of.
--
-- How routes avoid it: its outline is a closed wall (Passability.WallLines takes NG.Lines, marked `nogo`): nothing walks
-- across it, roads that cross it are cut there, the world grid's links and the straight checks too, the same as the
-- player's own walls. Flights fly over it. An area the player stands in (or near: NG.LIFT_YD), or with a stop of the
-- route in it, is lifted for as long as that lasts (NG.Sync: else that route has no way out or in); lifted, it's drawn
-- fainter. The walls are built again only when what's avoided changes (NG.key).
--
-- Kept account-wide (ns.db.noGo, the walls' own place, ns.db.tracks, is account-wide too: the ground is the same for
-- every character), each { cont, pts = { x, y, ... } (world yards, the loop's points), time }. Never part of the road
-- data or a report: a player's own wish, not a fix to the map (the road watcher never sees them).
local _, ns = ...
local L = ns.L or setmetatable({}, { __index = function(_, k) return k end })
local Format = ns.Format or string.format

local NG = {}
ns.NoGo = NG

NG.MAX_AREAS = 20 -- areas kept at most (a new one past it: said, not made)
NG.MAX_POINTS = 64 -- a drawn loop thinned to this many points at most (its wall's pieces: the walls' build per area)
NG.MIN_POINT_YD = 4 -- (points nearer than this to the last one kept: dropped)
NG.MIN_SIDE_YD = 8 -- an area narrower than this either way: too small, not made
NG.MAX_SPAN_YD = 4000 -- an area wider than this either way: too big, not made (a zone's width; the walls' cells cost)
NG.LIFT_YD = 20 -- the player within this of an area (or in it): lifted
NG.RELIFT_YD = 40 -- ... and avoided again only once this far out (no flapping at its edge)
NG.SYNC_SECONDS = 0.5 -- (looked at again at most this often from Nav.Tick)

local function Areas()
  ns.db.noGo = ns.db.noGo or {}
  return ns.db.noGo
end
NG.Areas = Areas

-- Whether (x, y) is inside the loop `pts` (even-odd).
function NG.Inside(pts, x, y)
  local n = #pts
  if n < 6 then return false end
  local inside = false
  local jx, jy = pts[n - 1], pts[n]
  for i = 1, n - 1, 2 do
    local ix, iy = pts[i], pts[i + 1]
    if (iy > y) ~= (jy > y) and x < (jx - ix) * (y - iy) / (jy - iy) + ix then inside = not inside end
    jx, jy = ix, iy
  end
  return inside
end

-- The distance from (x, y) to the loop's outline.
function NG.EdgeDistance(pts, x, y)
  local n = #pts
  local best = math.huge
  local jx, jy = pts[n - 1], pts[n]
  for i = 1, n - 1, 2 do
    local ax, ay, bx, by = jx, jy, pts[i], pts[i + 1]
    local dx, dy = bx - ax, by - ay
    local l2 = dx * dx + dy * dy
    local t = l2 > 0 and math.max(0, math.min(1, ((x - ax) * dx + (y - ay) * dy) / l2)) or 0
    local d = (ax + dx * t - x) ^ 2 + (ay + dy * t - y) ^ 2
    if d < best then best = d end
    jx, jy = bx, by
  end
  return math.sqrt(best)
end

-- The loop's box: x1, y1, x2, y2 (kept on the area, not saved: `box` is made again after a reload).
local boxes = setmetatable({}, { __mode = "k" })
function NG.Box(a)
  local b = boxes[a]
  if b then return b[1], b[2], b[3], b[4] end
  local p = a.pts
  local x1, y1, x2, y2 = math.huge, math.huge, -math.huge, -math.huge
  for i = 1, #p - 1, 2 do
    x1, x2 = math.min(x1, p[i]), math.max(x2, p[i])
    y1, y2 = math.min(y1, p[i + 1]), math.max(y2, p[i + 1])
  end
  boxes[a] = { x1, y1, x2, y2 }
  return x1, y1, x2, y2
end
-- Whether (x, y) on `cont` is in area `a` or within `reach` of it.
function NG.Near(a, cont, x, y, reach)
  if not (a and x and y) or a.cont ~= cont then return false end
  reach = reach or 0
  local x1, y1, x2, y2 = NG.Box(a)
  if x < x1 - reach or x > x2 + reach or y < y1 - reach or y > y2 + reach then return false end
  if NG.Inside(a.pts, x, y) then return true end
  return reach > 0 and NG.EdgeDistance(a.pts, x, y) <= reach
end

-- A drawn lasso's points thinned to an area's: nearer points dropped, then every other one till MAX_POINTS. nil and why
-- when it's too small or too big.
function NG.Thin(pts)
  local out = {}
  for i = 1, #pts - 1, 2 do
    local x, y = pts[i], pts[i + 1]
    local n = #out
    if n == 0 or (x - out[n - 1]) ^ 2 + (y - out[n]) ^ 2 >= NG.MIN_POINT_YD ^ 2 then
      out[n + 1], out[n + 2] = x, y
    end
  end
  while #out / 2 > NG.MAX_POINTS do
    local half = {}
    for i = 1, #out - 1, 4 do half[#half + 1], half[#half + 2] = out[i], out[i + 1] end
    out = half
  end
  if #out < 6 then return nil, "small" end
  local x1, y1, x2, y2 = NG.Box({ pts = out })
  boxes[out] = nil
  if x2 - x1 < NG.MIN_SIDE_YD or y2 - y1 < NG.MIN_SIDE_YD then return nil, "small" end
  if x2 - x1 > NG.MAX_SPAN_YD or y2 - y1 > NG.MAX_SPAN_YD then return nil, "big" end
  return out
end

-- A no-go area from a drawn loop on `cont` (GPSFrame's G.FinishDrawing, drawKind "nogo"). The area, or nil (said why).
function NG.Add(cont, pts)
  if not (cont and pts) then return nil end
  local list = Areas()
  if #list >= NG.MAX_AREAS then
    ns.Print(Format(L["You have %d no-go areas, the most there can be. Remove one first (right-click its edge)."], NG.MAX_AREAS))
    return nil
  end
  local thin, why = NG.Thin(pts)
  if not thin then
    ns.Print(why == "big" and L["That no-go area is too big: draw one smaller than a zone."]
      or L["That no-go area is too small: drag a loop around the place to avoid."])
    return nil
  end
  local a = { cont = cont, pts = thin, time = time and time() or 0 }
  list[#list + 1] = a
  ns.Print(L["No-go area added: routes keep out of it. Right-click its edge to remove it."])
  NG.Changed()
  return a
end

-- Area `a` removed (its right-click's question, a controller's X on it).
function NG.Remove(a)
  local list = Areas()
  for i = #list, 1, -1 do
    if list[i] == a then
      table.remove(list, i)
      NG.Changed()
      return true
    end
  end
  return false
end

-- Every area removed.
function NG.Clear()
  if #Areas() == 0 then return false end
  ns.db.noGo = {}
  NG.Changed()
  return true
end

NG.lifted = setmetatable({}, { __mode = "k" }) -- [area] = true: the player stands in or near it (NG.Sync)
NG.key = "" -- what's avoided now, as NG.Lines builds it
local active = {} -- the areas avoided now, in order

-- Whether `a` has a stop of the route in it (or within LIFT_YD).
local function HasStop(a)
  local N = ns.Nav
  for _, d in ipairs(N and N.stops or {}) do
    if d.cont and NG.Near(a, d.cont, d.x, d.y, NG.LIFT_YD) then return true end
  end
  return false
end

-- Which areas are avoided now; when that changed, the walls built again, the roads cut by them and the route worked
-- out afresh. `force`: built again anyway (an area added or removed). Returns whether it changed.
local syncAt = -math.huge
function NG.Sync(force)
  syncAt = GetTime and GetTime() or 0
  local px, py, pc = nil, nil, nil
  if ns.Geo and ns.Geo.PlayerWorld then px, py, pc = ns.Geo.PlayerWorld() end
  local now, parts = {}, {}
  local st = ns.settings and ns.settings.gps
  local on = not (st and st.avoidNoGo == false) -- (Options > Routing's Avoid my no-go areas)
  for i, a in ipairs(Areas()) do
    if type(a) == "table" and type(a.pts) == "table" and #a.pts >= 6 and a.cont then
      -- (the player: lifted within LIFT_YD, avoided again past RELIFT_YD)
      if px and pc == a.cont then
        if NG.lifted[a] then
          if not NG.Near(a, pc, px, py, NG.RELIFT_YD) then NG.lifted[a] = nil end
        elseif NG.Near(a, pc, px, py, NG.LIFT_YD) then
          NG.lifted[a] = true
        end
      end
      if on and not NG.lifted[a] and not HasStop(a) then
        now[#now + 1] = a
        parts[#parts + 1] = i .. ":" .. a.cont .. ":" .. #a.pts .. ":" .. (a.time or 0)
      end
    end
  end
  local key = table.concat(parts, "/")
  if key == NG.key and not force then return false end
  NG.key, active = key, now
  local P, R = ns.Passability, ns.Router
  if P and P.RefreshWalls then P.RefreshWalls() end
  if R and R.WallsChanged then R.WallsChanged() end
  if R and R.Reset then R.Reset() end -- (the roads cut by the walls: the network built again, as walls drawn)
  -- (the world grid's and the capitals' routes found, and its ways known to fail: searched again with the walls as they
  -- are now; its decoded tiles kept)
  local WG = ns.WorldGrid
  if WG and WG.routes then
    WG.routes, WG.order, WG.targets = {}, {}, {}
    WG.failed, WG.failOrder, WG.unreached, WG.exhausted = {}, {}, {}, {}
    if ns.WorldHPA then ns.WorldHPA.gaveUp = {} end
  end
  local CG = ns.CityGrid
  if CG and CG.routes then CG.routes, CG.order, CG.track = {}, {}, nil end
  if ns.Nav and ns.Nav.Invalidate then ns.Nav.Invalidate(true, true) end
  if ns.GPS and ns.GPS.Redraw then ns.GPS.Redraw() end
  return true
end
-- From Nav.Tick (every redraw): at most every SYNC_SECONDS.
-- (the stops changed: at once, so the first route to a stop in an area isn't worked out with it avoided)
local stopsSeen
function NG.Tick()
  if not (ns.db and ns.db.noGo and (ns.db.noGo[1] or NG.key ~= "")) then return end
  local N = ns.Nav
  local seen = N and (tostring(N.stops) .. ":" .. #(N.stops or {}) .. ":" .. tostring(N.stops and N.stops[1])) or ""
  local t = GetTime and GetTime() or 0
  if seen == stopsSeen and t - syncAt < NG.SYNC_SECONDS then return end
  stopsSeen = seen
  NG.Sync()
end
-- An area added or removed: what's avoided worked out again now.
function NG.Changed()
  NG.Sync(true)
end

-- Whether `a` is avoided now (not lifted).
function NG.Active(a)
  for _, b in ipairs(active) do
    if b == a then return true end
  end
  return false
end

-- The avoided areas' outlines on `cont` as closed walls (Passability.WallLines): flat point lists, the first point again
-- at the end, `nogo` set (made once an area).
local lines = setmetatable({}, { __mode = "k" })
function NG.Lines(cont)
  local out = {}
  for _, a in ipairs(active) do
    if a.cont == cont then
      local w = lines[a]
      if not w then
        w = {}
        for i = 1, #a.pts do w[i] = a.pts[i] end
        w[#w + 1], w[#w + 2] = a.pts[1], a.pts[2]
        w.nogo = true
        lines[a] = w
      end
      out[#out + 1] = w
    end
  end
  return out
end
-- The continents with an area avoided now.
function NG.Conts()
  local set = {}
  for _, a in ipairs(active) do set[a.cont] = true end
  return set
end
function NG.AnyOn(cont)
  for _, a in ipairs(active) do
    if a.cont == cont then return true end
  end
  return false
end

-- The yards a walk from (x1, y1) to (x2, y2) on `cont` goes out of its straight line round the areas avoided now: for
-- each area the line crosses, the shortest way round its convex hull less the line's own yards there (Nav's
-- N.PlanYards adds it to the plan's walks). Kooki3z, 2026-12-08 (1.4.10, #1201): from Orgrimmar to a stop west of
-- Brackenwall, with an area drawn on the way from Brackenwall's flight master, the plan weighed that walk by its straight
-- line, flew to Brackenwall and walked 4k yd round the area, where Camp Taurajo's flight was a short walk; "it picks the
-- closest flight path first then always finds a route from that". The plan's walks are only ever estimates (the walks
-- routed after weigh them truly); N.PlanBound's lower bound stays the straight line, under this.
local hulls = setmetatable({}, { __mode = "k" })
local function Cross(ox, oy, ax, ay, bx, by) return (ax - ox) * (by - oy) - (ay - oy) * (bx - ox) end
local function Hull(a)
  local h = hulls[a]
  if h then return h end
  local p = {}
  for i = 1, #a.pts - 1, 2 do p[#p + 1] = { a.pts[i], a.pts[i + 1] } end
  table.sort(p, function(u, v) return u[1] < v[1] or (u[1] == v[1] and u[2] < v[2]) end)
  local lo, up = {}, {}
  for _, q in ipairs(p) do
    while #lo >= 2 and Cross(lo[#lo - 1][1], lo[#lo - 1][2], lo[#lo][1], lo[#lo][2], q[1], q[2]) <= 0 do lo[#lo] = nil end
    lo[#lo + 1] = q
  end
  for i = #p, 1, -1 do
    local q = p[i]
    while #up >= 2 and Cross(up[#up - 1][1], up[#up - 1][2], up[#up][1], up[#up][2], q[1], q[2]) <= 0 do up[#up] = nil end
    up[#up + 1] = q
  end
  h = {} -- (counterclockwise, no point twice)
  for i = 1, #lo - 1 do h[#h + 1] = lo[i] end
  for i = 1, #up - 1 do h[#h + 1] = up[i] end
  local x1, y1, x2, y2 = math.huge, math.huge, -math.huge, -math.huge
  local per, at = 0, { [1] = 0 }
  for i, q in ipairs(h) do
    x1, y1, x2, y2 = math.min(x1, q[1]), math.min(y1, q[2]), math.max(x2, q[1]), math.max(y2, q[2])
    local r = h[i % #h + 1]
    per = per + math.sqrt((r[1] - q[1]) ^ 2 + (r[2] - q[2]) ^ 2)
    at[i + 1] = per
  end
  h.box, h.per, h.at = { x1, y1, x2, y2 }, per, at
  hulls[a] = h
  return h
end
-- (strictly inside the counterclockwise hull)
local function InHull(h, x, y)
  for i, q in ipairs(h) do
    local r = h[i % #h + 1]
    if Cross(q[1], q[2], r[1], r[2], x, y) <= 1e-6 then return false end
  end
  return true
end
-- (whether the line from (x, y) to hull point i stays out of the hull: a convex hull entered on the way is left at i)
local function Sees(h, i, x, y)
  local q = h[i]
  local dx, dy = x - q[1], y - q[2]
  local l = math.sqrt(dx * dx + dy * dy)
  if l < 1e-6 then return true end
  local t = math.min(0.5, 0.01 * l) / l
  return not InHull(h, q[1] + dx * t, q[2] + dy * t)
end
function NG.Detour(cont, x1, y1, x2, y2)
  local extra = 0
  for _, a in ipairs(active) do
    if a.cont == cont then
      local h = Hull(a)
      local b = h.box
      if #h >= 3 and math.max(x1, x2) > b[1] and math.min(x1, x2) < b[3] and math.max(y1, y2) > b[2]
          and math.min(y1, y2) < b[4] and not InHull(h, x1, y1) and not InHull(h, x2, y2) then
        -- (the line crosses it: its middle part inside, a point along it in the hull)
        local crosses = false
        for k = 1, 15 do
          local t = k / 16
          if InHull(h, x1 + (x2 - x1) * t, y1 + (y2 - y1) * t) then
            crosses = true
            break
          end
        end
        if crosses then
          local best = math.huge
          local n = #h
          for i = 1, n do
            if Sees(h, i, x1, y1) then
              local da = math.sqrt((h[i][1] - x1) ^ 2 + (h[i][2] - y1) ^ 2)
              for j = 1, n do
                if Sees(h, j, x2, y2) then
                  local arc = math.abs(h.at[j] - h.at[i])
                  arc = math.min(arc, h.per - arc)
                  local yd = da + arc + math.sqrt((h[j][1] - x2) ^ 2 + (h[j][2] - y2) ^ 2)
                  if yd < best then best = yd end
                end
              end
            end
          end
          local line = math.sqrt((x2 - x1) ^ 2 + (y2 - y1) ^ 2)
          if best < math.huge and best > line then extra = extra + best - line end
        end
      end
    end
  end
  return extra
end

-- The question to remove area `a` (its edge right-clicked, a controller's X in it).
function NG.AskRemove(a)
  if not a then return false end
  local ask = ns.GPS and ns.GPS.Ask or ns.Ask -- (on the map, where the controller answers it)
  ask("AzerothGPSNoGoRemove", L["Remove this no-go area? Routes may go through it again."], L["Remove"], L["Cancel"],
    function() NG.Remove(a) end)
  return true
end
-- The question to remove every area (the map menu button's right-click).
function NG.AskClear()
  local n = #Areas()
  if n == 0 then
    ns.Print(L["You have no no-go areas."])
    return false
  end
  local ask = ns.GPS and ns.GPS.Ask or ns.Ask
  ask("AzerothGPSNoGoClear", Format(L["Remove all %d no-go areas?"], n), L["Remove All"], L["Cancel"],
    function() NG.Clear() end)
  return true
end
