-- AzerothGPS: a farming loop's legs routed in the background (1.4.10, item 246; idea from Gathering Guide Forever by
-- cjber, ideas only).
--
-- A farming loop routes and draws only its next few stops (Nav's PlannedStops); the rest of the loop is drawn faintly
-- (GPSFrame's G.DrawLoopLegs). Kooki3z 2026-12-10, farming The Barrens' hills by Far Watch Post: "seem the farming
-- loop is just straight lines an doesn't consider the actual route". So each leg between two of the loop's nodes is
-- routed here too: the terrain grid's search between the two (Passability.FindPath: its walls, cliffs and water), a
-- few at a time: FL.Step puts at most INFLIGHT legs into the Router's background jobs, worked out in its slices after
-- the route's own (`low`). Legs
-- near the player first, then the ones coming up round the loop. Each leg is kept by its two nodes (either way round)
-- for the session: a lap reuses them. The layer lays a routed leg along its way, the others straight and fainter
-- ("not worked out yet"). The legs' yards are the loop's walking cost (Nav's N.LoopCostFn): once the whole loop is
-- routed its order is improved again by them (N.LoopRefine).
local _, ns = ...
-- (held for 1.4.11 behind Core.lua's ns.FEATURE_FARMING: off, none of this file loads; the loop's legs as in 1.4.9)
if not ns.FEATURE_FARMING then return end

local FL = {}
ns.FarmLegs = FL

FL.INFLIGHT = 2 -- (legs asked of the Router at a time)
-- (ms a frame for the legs while nothing else of the Router's waits: a share of the frame, at most SLICE_MAX_MS, at
-- least the plain 1 ms. The bigger warm-up slice (~4 ms) made the worst frame of a zone's loop worse than before)
FL.SLICE_MAX_MS, FL.SLICE_SHARE = 2, 0.12
function FL.SliceMs(frameMs)
  return math.max(1, math.min(FL.SLICE_MAX_MS, (frameMs or 16) * FL.SLICE_SHARE))
end
FL.NEAR_YD = 400 -- (legs with an end this near the player: first)
FL.ROUTED_GAP = 1 -- (seconds: the loop's layer laid again for new legs at most this often, GPSFrame)
-- (the terrain grid searched round a leg's two nodes: half their distance, at least PAD_MIN_YD, at most PAD_MAX_YD; a way
-- round further than that isn't a neighbor's, and a search that finds none is quick)
FL.PAD_MIN_YD, FL.PAD_MAX_YD = 40, 200
function FL.Pad(a, b)
  local d = math.sqrt((a.x - b.x) ^ 2 + (a.y - b.y) ^ 2)
  return math.max(FL.PAD_MIN_YD, math.min(FL.PAD_MAX_YD, d * 0.5))
end
FL.MAX = 6000 -- (legs kept at most: a zone's loop, twice round, and the ones its order dropped)

FL.legs, FL.n, FL.v = {}, 0, 0 -- [key] = { cont, pts, len } or false (no way found: straight); FL.v bumped on each
FL.failed = {}

-- (memoized by the two stop tables, weakly: the faint layer looks up every leg of a zone's loop each time it's laid, and
-- a new string a leg each time was a third of that)
local keyMemo = setmetatable({}, { __mode = "k" })
local function Key(a, b)
  local m = keyMemo[a]
  local e = m and m[b]
  if e and e[2] == a.x and e[3] == a.y and e[4] == b.x and e[5] == b.y then return e[1] end -- (made again if one moved)
  local N = ns.Nav
  local ka, kb = N.StopKey(a), N.StopKey(b)
  if ka > kb then ka, kb = kb, ka end
  local k = ka .. "|" .. kb
  if not m then
    m = setmetatable({}, { __mode = "k" })
    keyMemo[a] = m
  end
  m[b] = { k, a.x, a.y, b.x, b.y }
  return k
end
FL.Key = Key

-- A leg's route kept (either way round): { cont, pts, len }, or nil.
-- (by the two ends' own numbers, FL.at[ax][ay] = { bx, by, leg, ... }: no key string made, the faint layer asks for
-- every leg of a zone's loop each time it's laid, most of them not routed yet)
FL.at, FL.atFailed = {}, {}
local function At(ax, ay, bx, by, leg, t)
  t = t or FL.at
  local col = t[ax]
  if not col then
    col = {}
    t[ax] = col
  end
  local list = col[ay]
  if not list then
    list = {}
    col[ay] = list
  end
  for i = 1, #list, 3 do
    if list[i] == bx and list[i + 1] == by then
      list[i + 2] = leg
      return
    end
  end
  list[#list + 1], list[#list + 2], list[#list + 3] = bx, by, leg
end
function FL.Get(a, b, t)
  local col = (t or FL.at)[a.x]
  local list = col and col[a.y]
  if not list then return nil end
  local bx, by = b.x, b.y
  for i = 1, #list, 3 do
    if list[i] == bx and list[i + 1] == by then return list[i + 2] end
  end
  return nil
end
-- Its yards (the loop's walking cost), or nil when not routed.
function FL.Len(a, b)
  local g = FL.Get(a, b)
  return g and g.len or nil
end
local function Failed(key, a, b) -- (no way found: kept straight)
  FL.failed[key] = true
  At(a.x, a.y, b.x, b.y, true, FL.atFailed)
  At(b.x, b.y, a.x, a.y, true, FL.atFailed)
end
-- (a way's points thinned for the faint layer: the grid's cell by cell ones on a straight run dropped, a point kept
-- where the way bends more than THIN_YD off the line from the last one kept; each kept one is a Screen() and a line in
-- every lay, and a zone's loop lays a thousand legs)
FL.THIN_YD = 3
function FL.Thin(pts)
  local n = #pts / 2
  if n <= 2 then return pts end
  local out = { pts[1], pts[2] }
  local ax, ay = pts[1], pts[2]
  local lo = 2 -- (the run since the last kept point: points lo .. i - 1, each within THIN_YD of the line to i)
  for i = 3, n do
    local bx, by = pts[2 * i - 1], pts[2 * i]
    local dx, dy = bx - ax, by - ay
    local d = math.sqrt(dx * dx + dy * dy)
    local off = i - lo > 32 -- (a long run: kept anyway, the check's cost bounded)
    if d > 0 and not off then
      for m = lo, i - 1 do
        local px, py = pts[2 * m - 1], pts[2 * m]
        if math.abs((px - ax) * dy - (py - ay) * dx) / d > FL.THIN_YD then off = true break end
      end
    end
    if off then
      local kx, ky = pts[2 * i - 3], pts[2 * i - 2]
      out[#out + 1], out[#out + 2] = kx, ky
      ax, ay, lo = kx, ky, i
    end
  end
  out[#out + 1], out[#out + 2] = pts[#pts - 1], pts[#pts]
  return out
end
function FL.Put(a, b, cont, pts, len)
  if not (pts and #pts >= 4) then return end
  local k = Key(a, b)
  if not FL.legs[k] then FL.n = FL.n + 1 end
  if not len then
    len = 0
    for i = 1, #pts - 3, 2 do len = len + math.sqrt((pts[i + 2] - pts[i]) ^ 2 + (pts[i + 3] - pts[i + 1]) ^ 2) end
  end
  -- (thinned over the land; a leg with an end in a cave not: its tunnels are narrower than THIN_YD's bends, and a
  -- corner cut is through its rock)
  if not (FL.NodeCave(a) or FL.NodeCave(b)) then pts = FL.Thin(pts) end
  local leg = { cont = cont, pts = pts, len = len }
  FL.legs[k] = leg
  At(a.x, a.y, b.x, b.y, leg)
  At(b.x, b.y, a.x, a.y, leg)
  FL.v = FL.v + 1
  -- (where it landed: the map's loop layer laid again only for one in its view, FL.LandedIn)
  local ring = FL.landed
  ring.i = ring.i % FL.LANDED_MAX + 1
  ring[ring.i] = { v = FL.v, cont = cont, x0 = math.min(a.x, b.x), x1 = math.max(a.x, b.x), y0 = math.min(a.y, b.y),
    y1 = math.max(a.y, b.y) }
  if FL.n > FL.MAX then FL.Reset() end
end
FL.LANDED_MAX = 64
FL.landed = { i = 0 }
-- Whether a leg routed since FL.v was `since` lies in the box (x0..x1, y0..y1 on `cont`), or too many landed to tell:
-- the GPS window's and the map's loop layer laid again only then (GPSFrame.lua's DrawLoopLegs), not each second while
-- the far side of a zone's loop is routed. (A leg's way may bow past its ends: the caller's box has slack.)
function FL.LandedIn(since, cont, x0, x1, y0, y1)
  if FL.v - since > FL.LANDED_MAX then return true end
  for _, e in ipairs(FL.landed) do
    if e.v > since and (e.cont ~= cont or not (e.x1 < x0 or e.x0 > x1 or e.y1 < y0 or e.y0 > y1)) then return true end
  end
  return false
end
function FL.Reset()
  if FL.n > 0 or next(FL.failed) then FL.v = FL.v + FL.LANDED_MAX + 1 end -- (laid again: nothing landed to say where)
  FL.landed = { i = 0 }
  FL.at, FL.atFailed = {}, {}
  FL.legs, FL.n, FL.failed, FL.ask, FL.queue, FL.qv, FL.again, FL.cost = {}, 0, {}, {}, nil, nil, {}, {}
end
FL.ask = {} -- [key] = { a, b } asked of the Router, its search pending

-- The loop's legs not routed yet (k: the leg into stop k, count + 1 the one closing the loop), near the player first,
-- then on round the loop from the next stop. Made again when the stops change (Nav.Version).
local function Queue(px, py)
  local N = ns.Nav
  local stops, count = N.stops, #N.stops
  local near, rest = {}, {}
  local r2 = FL.NEAR_YD ^ 2
  for k = 2, count + 1 do
    local a, b = stops[k - 1], stops[k <= count and k or 1]
    local key = Key(a, b)
    if not FL.legs[key] and not FL.failed[key] then
      local close = px and (((a.x - px) ^ 2 + (a.y - py) ^ 2) <= r2 or ((b.x - px) ^ 2 + (b.y - py) ^ 2) <= r2)
      local list = close and near or rest
      list[#list + 1] = k
    end
  end
  local nearN = #near
  for _, k in ipairs(rest) do near[#near + 1] = k end
  return near, nearN
end

-- How many of the loop's legs are routed (its own ones, past those the route works out): routed, all.
function FL.Count()
  local N = ns.Nav
  if not (N.loop and #N.stops > 1) then return 0, 0 end
  local stops, count, got = N.stops, #N.stops, 0
  for k = 2, count + 1 do
    local key = Key(stops[k - 1], stops[k <= count and k or 1])
    if FL.legs[key] or FL.failed[key] then got = got + 1 end
  end
  return got, count
end

local function Opts(a, b)
  local N = ns.Nav
  local o = { offroad = false }
  o.z = N.StopZ and N.StopZ(a) or nil
  o.tz = N.StopZ and N.StopZ(b) or nil
  return o
end

-- Caves (Data/Caves.lua). The terrain grid is the land's: over a cave it knows nothing of the cave's walls (its
-- search leaves a cave's cells to the cave's roads, Passability's Search), so a leg between two nodes down in a cave
-- went straight through its rock, and one out of it through the hillside (1.4.11: Drywhisker Gorge's kobold cave in
-- Arathi). A leg with an end down in a cave goes on the cave's own grid instead: its floor between two nodes in the
-- same cave; else out by one of its ways in (Caves.lua's openings) and over the land to the other end (and in by one
-- of that one's cave's ways in, an end in another cave). The cheapest of the ways in wins.
FL.CAVE_SNAP_YD = 10 -- (a node on a cave's wall: its nearest floor this near)
FL.CAVE_DOOR_YD = 30 -- (a way in, a patch of ground outside the opening: the cave's floor nearest it, this near)
local caveIx = {} -- [cont] = { [grid] = { key, ways } }
local function CaveIndex(cont)
  local ix = caveIx[cont]
  if ix then return ix end
  ix = {}
  for _, c in ipairs(ns.Caves and ns.Caves[cont] or {}) do
    local g = ns.Terrain and ns.Terrain[c[2]]
    if g then ix[g] = { key = c[2], grid = g, ways = c[5] or {} } end
  end
  caveIx[cont] = ix
  return ix
end
-- The cave (its CaveIndex entry) a spot is down in, or nil (not over a cave's grid, or up on the ground over one: the
-- Router's own rule, R.CaveDown; `z` the node's height when known).
function FL.CaveOf(cont, x, y, z)
  local P, R = ns.Passability, ns.Router
  if not (cont and x and y and P and P.OverlayRaw and R and R.CaveDown) then return nil end
  local v, o = P.OverlayRaw(cont, x, y)
  if not (v and o and o.cave and not o.capital) or not R.CaveDown(cont, x, y, nil, z) then return nil end
  return CaveIndex(cont)[o]
end
-- A node's cave, kept by the node (the loop's order asks for each pair's: N.LoopCostFn). False: none.
local nodeCave = setmetatable({}, { __mode = "k" })
function FL.NodeCave(d)
  local m = nodeCave[d]
  if m and m[1] == d.x and m[2] == d.y then return m[3] or nil end
  local N = ns.Nav
  local c = FL.CaveOf(d.cont, d.x, d.y, N and N.StopZ and N.StopZ(d) or nil) or false
  nodeCave[d] = { d.x, d.y, c }
  return c or nil
end
-- The cave's floor at (x, y), or its nearest within `yd` (CAVE_SNAP_YD; a ring at a time): x, y, or nil.
function FL.CaveFloor(cave, cont, x, y, yd)
  local P = ns.Passability
  local function Floor(px, py)
    local v, o = P.OverlayRaw(cont, px, py)
    return o == cave.grid and (v == 0 or v == 3)
  end
  if Floor(x, y) then return x, y end
  for r = 1, yd or FL.CAVE_SNAP_YD do
    local n = math.max(8, math.floor(r * 6.3))
    for k = 0, n - 1 do
      local a = k * 2 * math.pi / n
      local px, py = x + r * math.cos(a), y + r * math.sin(a)
      if Floor(px, py) then return px, py end
    end
  end
  return nil
end
-- Its ways in, each on its floor: { { fx, fy (the floor nearest the way in), x, y (the way in) }, ... }, worked out once.
-- A leg leaves (or comes in) at the floor's edge there, the land's search on from it.
function FL.CaveDoors(cave, cont)
  if cave.doors then return cave.doors end
  local doors = {}
  for i = 1, #cave.ways - 1, 2 do
    local wx, wy = cave.ways[i], cave.ways[i + 1]
    local fx, fy = FL.CaveFloor(cave, cont, wx, wy, FL.CAVE_DOOR_YD)
    if fx then doors[#doors + 1] = { fx, fy, wx, wy } end
  end
  cave.doors = doors
  return doors
end
local function Join(out, pts) -- (pts after out's, the shared point once)
  local from = 1
  if #out >= 2 and #pts >= 2 and out[#out - 1] == pts[1] and out[#out] == pts[2] then from = 3 end
  for i = from, #pts do out[#out + 1] = pts[i] end
  return out
end
-- On a cave's floor between two spots (each snapped to its floor): yards, points from (ax, ay) to (bx, by); or nil.
local function InCave(cave, cont, ax, ay, bx, by)
  local P = ns.Passability
  local fax, fay = FL.CaveFloor(cave, cont, ax, ay)
  local fbx, fby = FL.CaveFloor(cave, cont, bx, by)
  if not (fax and fbx) then return nil end
  local c, path
  if (fax - fbx) ^ 2 + (fay - fby) ^ 2 < 1 then
    c, path = 0, { fax, fay, fbx, fby }
  else
    c, path = P.FindPath(cave.key, fax, fay, fbx, fby)
  end
  if not (c and path) then return nil end
  local out = { ax, ay }
  c = c + math.sqrt((ax - fax) ^ 2 + (ay - fay) ^ 2) + math.sqrt((bx - fbx) ^ 2 + (by - fby) ^ 2)
  Join(out, path)
  Join(out, { bx, by })
  return c, out
end
-- A leg's way: yards and points (x, y, ...) from a to b, or nil when none is found. Over the land, the terrain grid's
-- search in a box round the two (FL.Pad; `wide`: then once in its usual wider one); with an end down in a cave, by its
-- floor and its ways in (above). In a background job: the searches pause.
function FL.Search(cont, a, b, wide)
  local P = ns.Passability
  if not (P and P.FindPath) then return nil end
  local ca, cb = FL.NodeCave(a), FL.NodeCave(b)
  local function Land(ax, ay, bx, by)
    local pad = FL.Pad({ x = ax, y = ay }, { x = bx, y = by })
    local c, path = P.FindPath(cont, ax, ay, bx, by, nil, nil, nil, pad)
    if not (c and path) and wide then c, path = P.FindPath(cont, ax, ay, bx, by) end
    return c, path
  end
  if not (ca or cb) then return Land(a.x, a.y, b.x, b.y) end
  if ca and ca == cb then
    local c, path = InCave(ca, cont, a.x, a.y, b.x, b.y)
    if c then return c, path end
  end
  -- (out of a's cave by one of its ways in, over the land, into b's by one of its: the cheapest)
  local outs = ca and FL.CaveDoors(ca, cont) or { false }
  local ins = cb and FL.CaveDoors(cb, cont) or { false }
  local best, bestPts
  local inParts = {}
  for _, da in ipairs(outs) do
    local c1, p1 = 0, { a.x, a.y }
    if da then c1, p1 = InCave(ca, cont, a.x, a.y, da[1], da[2]) end
    if c1 and (not best or c1 < best) then
      local sx, sy = da and da[1] or a.x, da and da[2] or a.y
      for j, db in ipairs(ins) do
        local tx, ty = db and db[1] or b.x, db and db[2] or b.y
        local c3, p3 = 0, { b.x, b.y }
        if db then
          local got = inParts[j]
          if got == nil then
            local cc, pp = InCave(cb, cont, db[1], db[2], b.x, b.y)
            got = cc and { cc, pp } or false
            inParts[j] = got
          end
          if got then c3, p3 = got[1], got[2] else c3 = nil end
        end
        if c3 and (not best or c1 + c3 < best) then
          local c2, p2
          if (sx - tx) ^ 2 + (sy - ty) ^ 2 < 1 then c2, p2 = 0, { sx, sy, tx, ty } else c2, p2 = Land(sx, sy, tx, ty) end
          if c2 and (not best or c1 + c2 + c3 < best) then
            best = c1 + c2 + c3
            bestPts = Join(Join(Join({}, p1), p2), p3)
          end
        end
      end
    end
  end
  if best then return best, bestPts end
  return nil
end

-- A leg's answer from the Router: kept, or no way (straight), or still searched (asked again later, a few times).
FL.TRIES = 4
local function Landed(key, q, r)
  FL.ask[key] = nil
  if r and (r.pending or r.hopPending) then
    q.tries = (q.tries or 0) + 1
    if q.tries < FL.TRIES then FL.again[#FL.again + 1] = q return end
  end
  if r and r.pts and #r.pts >= 4 and not (r.pending or r.hopPending or r.unconnected or r.noWay or r.unknown) then
    FL.Put(q.a, q.b, q.cont, r.pts, r.length)
  else
    Failed(key, q.a, q.b)
    FL.v = FL.v + 1
  end
  FL.CheckDone()
end
FL.again = {}
local seq = 0
-- One leg into the Router's background jobs (`low`: after the route's own searches): Router.Route worked out in the
-- job, pausing at its slices' ends as a route's own walks do.
local function Ask(q)
  local R = ns.Router
  local key = q.key
  FL.ask[key] = q
  seq = seq + 1
  -- (no pcall round the Router's work: a job can't pause inside one; an error ends the job, Router.Pump, and its answer
  -- isn't a table: no way, straight)
  local ok = pcall(R.Background, "farmleg:" .. seq, function()
    -- (the terrain grid's own search, its walls, cliffs and water: ~3 ms a leg between two nodes in a box round them,
    -- then once in its usual wider one; the whole route's (roads joined, the world grid) was ~100 ms a leg and queued
    -- searches of its own that set the live route working again: none here. A leg neither finds stays straight)
    local c, path = FL.Search(q.cont, q.a, q.b, true)
    if c and path and #path >= 4 then return { pts = path, length = c } end
    return nil
  end, function(r) Landed(key, q, type(r) == "table" and r or nil) end, false, true, function() FL.ask[key] = nil end)
  if not ok then
    FL.ask[key] = nil
    Failed(key, q.a, q.b)
  end
end

-- Each frame (GPSFrame's G.PumpSearches): up to INFLIGHT legs in the Router's jobs at a time, the next ones asked as
-- they land. Nothing while the route's own way is still worked out (its searches first), nor while the loop's order
-- is still coming.
function FL.Step()
  local N, R = ns.Nav, ns.Router
  if not (N and N.loop and #N.stops > 1 and R and R.Route and R.Background) then
    if FL.n > 0 or next(FL.ask) then FL.Reset() end
    return false
  end
  if N.loopPlanning then return false end
  local busy = 0
  for _ in pairs(FL.ask) do busy = busy + 1 end
  if busy >= FL.INFLIGHT then return true end
  local route = N.route
  if route and route.pending then return true end
  while busy < FL.INFLIGHT and FL.again[1] do
    local q = table.remove(FL.again, 1)
    if not (FL.legs[q.key] or FL.failed[q.key] or FL.ask[q.key]) then
      Ask(q)
      busy = busy + 1
    end
  end
  local v = N.Version and N.Version()
  if FL.qv ~= v or not FL.queue then
    -- (made the frame after the stops changed, not in it: that frame lays the loop's layer and plans the route again)
    if FL.seenV ~= v then
      FL.seenV = v
      return true
    end
    FL.queue, FL.nearN = Queue(N.playerX, N.playerY)
    FL.qv, FL.qi = v, 1
  end
  -- (the legs round the player routed (or none near): the order by walking cost, once a loop, N.LoopRefine; its legs
  -- after are routed as they come up)
  if FL.qi > FL.nearN and not next(FL.ask) and FL.refined ~= N.loopSeq then
    FL.refined = N.loopSeq
    if N.LoopRefine then N.LoopRefine(true) end
  end
  local stops, count = N.stops, #N.stops
  while busy < FL.INFLIGHT and FL.qi <= #FL.queue do
    local k = FL.queue[FL.qi]
    FL.qi = FL.qi + 1
    local a, b = stops[k - 1], stops[k <= count and k or 1]
    if a and b then
      local key = Key(a, b)
      if not (FL.legs[key] or FL.failed[key] or FL.ask[key]) then
        if a.cont ~= b.cont then
          Failed(key, a, b)
        else
          Ask({ key = key, a = a, b = b, cont = a.cont, o = Opts(a, b) })
          busy = busy + 1
        end
      end
    end
  end
  return true
end

-- Every leg of the loop routed: its order again by their yards (N.LoopRefine, a few times at most).
function FL.CheckDone()
  local got, all = FL.Count()
  if all > 0 and got >= all and FL.doneV ~= ns.Nav.Version() then
    FL.doneV = ns.Nav.Version()
    if ns.Nav.LoopRefine then ns.Nav.LoopRefine(true) end
  end
end

-- Legs being worked out: the Router's slice the bigger one meanwhile (GPSFrame's G.PumpSearches, ~4 ms a frame at 60
-- fps, as the loop's own planning), so a zone's loop is routed in minutes, not half an hour.
function FL.Busy() return next(FL.ask) ~= nil end

-- The walking cost between two nodes whose straight line the terrain grid closes (N.LoopCostFn's): its own search
-- (Passability.FindPath), kept for the session by the pair; nil when there's no way. In a background job: it pauses.
FL.cost = {} -- [key] = yards, or false (no way)
function FL.WalkCost(a, b)
  local key = Key(a, b)
  local c = FL.cost[key]
  if c == nil then
    c = false
    if a.cont == b.cont then c = FL.Search(a.cont, a, b) or false end
    FL.cost[key] = c
  end
  return c or nil
end
function FL.HasWalkCost(a, b) return FL.cost[Key(a, b)] ~= nil end

-- How many of the loop's legs into stops `from` on (and the one closing it) aren't routed yet: the directions' "Then
-- 900 more stops round the loop (412 not routed yet)", counting down. Worked out again only when the stops or the legs
-- change.
function FL.Unrouted(from)
  local N = ns.Nav
  if not (N.loop and #N.stops > 1) then return nil end
  local v = N.Version()
  local c = FL.unroutedMemo
  if c and c.v == v and c.flv == FL.v and c.from == from then return c.n end
  local stops, count, n = N.stops, #N.stops, 0
  if FL.n == 0 and not next(FL.failed) then -- (none yet: every one, no keys made)
    n = count + 2 - math.max(2, from)
    FL.unroutedMemo = { v = v, flv = FL.v, from = from, n = n }
    return n
  end
  for k = math.max(2, from), count + 1 do
    local a, b = stops[k - 1], stops[k <= count and k or 1]
    if not (FL.Get(a, b) or FL.Get(a, b, FL.atFailed)) then n = n + 1 end
  end
  FL.unroutedMemo = { v = v, flv = FL.v, from = from, n = n }
  return n
end
