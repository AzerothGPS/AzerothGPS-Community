-- AzerothGPS: a farming route's session and its progress bar (1.4.10, item 246; idea from Gathering Guide Forever by
-- cjber, ideas only).
--
-- While a farming loop runs (Nav's N.loop), a session counts what the player gathers: each gathering cast that
-- succeeds (Layers' UNIT_SPELLCAST_SUCCEEDED, the same one that saves the node) is a node, and what the loot window
-- shows right after it is the items (Layers' L.OnLootOpened; never the combat log, which WoW Forever forbids). It
-- lives as long as the loop, in the character's saved data next to the stops (`farm`), so a /reload keeps it; the loop
-- cleared or replaced by another route, it ends. The loop's stops reached (Nav's arrival) give the place in the loop
-- and the lap. The directions show it as a thin bar (GPSFrame's G.LayoutGroupRows, F.Row): the place in the loop or the
-- target's count over the bar, the nodes gathered, the minutes and the nodes an hour under it. Nothing per frame: the
-- row's text is made again only when a count changes or a minute goes by (F.Row's key).
local _, ns = ...
-- (held for 1.4.11 behind Core.lua's ns.FEATURE_FARMING: off, none of this file loads)
if not ns.FEATURE_FARMING then return end
local L = ns.L
local Format = ns.Format or string.format

local F = {}
ns.Farm = F

F.version = 0 -- (bumped on every count: the bar's text made again)
F.RATE_MIN_SEC = 60 -- (no "an hour" before a minute of farming: one node in 5 s isn't 720 an hour)

function F.Now() return time and time() or 0 end -- (a fixed clock, a /reload's too; the tests mock it)

local function CDB() return ns.CharDB and ns.CharDB() or nil end

-- The session running, or nil.
function F.Session()
  local cdb = CDB()
  local s = cdb and cdb.farm
  if type(s) ~= "table" or type(s.start) ~= "number" then return nil end
  return s
end

local function Bump() F.version = F.version + 1 end

-- A new session for the loop just made (Nav's N.SetLoop). `target`: kept from the one before when asked (`keep`).
function F.Start(size, target)
  local cdb = CDB()
  if not cdb then return nil end
  cdb.farm = { start = F.Now(), nodes = 0, reached = 0, size = size or 0, items = {}, target = target }
  Bump()
  return cdb.farm
end

function F.Stop()
  local cdb = CDB()
  if cdb and cdb.farm ~= nil then
    cdb.farm = nil
    Bump()
  end
end

-- The stops changed (Nav's Changed, and its Restore): no loop, no session; a loop with none (one saved before 1.4.10,
-- or a session lost), a new one. Its size kept up with the loop's.
function F.Sync()
  local N = ns.Nav
  local loop = N and N.loop and #N.stops > 1
  local s = F.Session()
  if not loop then
    if s or (CDB() and CDB().farm ~= nil) then F.Stop() end
    return
  end
  if not s then
    F.Start(#N.stops)
  elseif s.size ~= #N.stops then
    s.size = #N.stops
    Bump()
  end
end

-- A gathering cast succeeded (Layers' UNIT_SPELLCAST_SUCCEEDED): a node.
function F.OnGather(p)
  local s = F.Session()
  if not s then return false end
  s.nodes = (tonumber(s.nodes) or 0) + 1
  -- (a node of the loop further on gathered now: round to the loop's end, the route not sent back to it, Nav's
  -- N.FarmGathered)
  if ns.Nav and ns.Nav.FarmGathered then ns.Nav.FarmGathered(p) end
  Bump()
  if F.OnCount then F.OnCount() end
  return true
end

-- What the node gave (Layers' L.OnLootOpened): { { name = , count = , id = }, ... }.
function F.OnLoot(slots)
  local s = F.Session()
  if not s or type(slots) ~= "table" then return false end
  if type(s.items) ~= "table" then s.items = {} end
  local any = false
  for _, it in ipairs(slots) do
    local key = it.id or it.name
    if key and (tonumber(it.count) or 0) > 0 then
      s.items[key] = (tonumber(s.items[key]) or 0) + it.count
      if it.id and it.name then
        s.names = type(s.names) == "table" and s.names or {}
        s.names[it.id] = it.name
      end
      any = true
    end
  end
  if any then
    Bump()
    if F.OnCount then F.OnCount() end
  end
  return any
end

-- The loop's shortened order is in (Nav's N.LoopPlanned): "Planning the loop..." gone from the bar.
function F.OnPlanned() Bump() end

-- A loop's stop reached (Nav's arrival): on to the next place in the loop.
function F.OnLoopStop()
  local s = F.Session()
  if not s then return end
  s.reached = (tonumber(s.reached) or 0) + 1
  Bump()
end

-- How many of item `key` (an item id or a name) the session gathered.
function F.ItemCount(key)
  local s = F.Session()
  local items = s and type(s.items) == "table" and s.items
  return items and tonumber(items[key]) or 0
end

-- The loop's lap and place: lap (1 on), the stop now (1 to size), size.
function F.Place(s)
  s = s or F.Session()
  local size = s and tonumber(s.size) or 0
  if size < 1 then return 1, 1, 0 end
  local r = tonumber(s.reached) or 0
  return math.floor(r / size) + 1, r % size + 1, size
end

-- Minutes farmed, and the nodes an hour (nil before RATE_MIN_SEC, or none yet).
function F.Rate(s, now)
  s = s or F.Session()
  if not s then return 0, nil end
  local secs = math.max(0, (now or F.Now()) - s.start)
  local n = tonumber(s.nodes) or 0
  local perHour = (secs >= F.RATE_MIN_SEC and n > 0) and math.floor(n * 3600 / secs + 0.5) or nil
  return math.floor(secs / 60), perHour
end

-- The bar's progress (0 to 1) and its top line. A target (F.Target, set with the loop) is counted; else the place in
-- the loop.
function F.Progress(s)
  s = s or F.Session()
  if not s then return 0, "" end
  if ns.Nav and ns.Nav.LoopPlanning and ns.Nav.LoopPlanning() then return 0, L["Planning the loop..."] end
  if F.TargetProgress then
    local frac, text = F.TargetProgress(s)
    if frac then return frac, text end
  end
  local lap, at, size = F.Place(s)
  if size < 1 then return 0, "" end
  return (at - 1) / size, Format(L["Lap %d: node %d of %d"], lap, at, size)
end

-- The directions' row: { frac, top, bottom }, or nil with no session. Made again only when its key changes (a count,
-- the minute).
local cache = { key = nil, row = nil }
function F.Row(now)
  local s = F.Session()
  if not s then
    cache.key, cache.row = nil, nil
    return nil
  end
  now = now or F.Now()
  local mins = math.floor(math.max(0, now - s.start) / 60)
  local key = F.version * 100000 + mins
  if cache.key == key and cache.row then return cache.row end
  local frac, top = F.Progress(s)
  local m, perHour = F.Rate(s, now)
  local n = tonumber(s.nodes) or 0
  local bottom = perHour and Format(L["Gathered %d in %d min (%d an hour)"], n, m, perHour)
    or Format(L["Gathered %d in %d min"], n, m)
  cache.key, cache.row = key, { frac = math.max(0, math.min(1, frac or 0)), top = top, bottom = bottom,
    done = F.TargetMet and F.TargetMet(s) or nil }
  return cache.row
end
