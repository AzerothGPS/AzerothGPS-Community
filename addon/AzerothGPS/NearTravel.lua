-- Nearest by travel time (1.4.10, Track C item 7, approved by Kooki3z: "Nearby services by real travel time"). Search
-- Places and Quick Find listed the nearest by straight-line yards: a vendor across a river or up a cliff, or a trainer
-- a flight away, came before one a shorter trip off. Now what's on the player's continent or island is ordered by the
-- time to get there:
--   - the cheap estimate first, for every result: the straight-line yards (a lower bound of any walk), as before;
--   - the few results at the top worked out in the background (one Router background job, R.Background's slices, never
--     in the frame): the planner's way there (Nav.Plan: flights the character knows, boats, the tram, lifts, zones too
--     high), its walks measured along the world grid's quick sketch (WorldHPA's HP.Sketch: round cliffs and water),
--     then the list put in order again. Those that came up to the top without being worked out are worked out next, a
--     few rounds at most, so what's shown first is the quickest of what was looked at.
--   - Quick Find (and a search button in it) waits for its few nearest to be worked out (at most WAIT_SECS) and takes
--     the quickest; the search's rows show the time beside the yards once known.
-- And a hint at a better one close by (NT.Better): a profession trainer of a higher rank (Journeyman, Expert, Artisan,
-- Master) or, for a vendor that doesn't repair, a vendor that does, at most BETTER_SECS (or BETTER_SHARE of the trip)
-- farther: said in chat when the first is picked, and in its row's tooltip. Read-only: nothing is routed or drawn for
-- it, and the stop is only ever the one picked.
local _, ns = ...
local L = ns.L or setmetatable({}, { __index = function(_, k) return k end })
local Format = ns.Format or string.format
local Geo = ns.Geo

local NT = {}
ns.NearTravel = NT

NT.REFINE_TOP = 6 -- results worked out at a time (a search's first rows; Quick Find's nearest by yards)
NT.ROUNDS = 4 -- rounds of that per search typed and spot (those come up to the top worked out next)
NT.SPOT_ROUND = 40 -- yards: the player's spot rounded, for what's known (moved on: worked out again)
NT.KEEP = 400 -- trips remembered at most, then started over
NT.WAIT_SECS = 1.5 -- Quick Find waits at most this long for its nearest to be worked out
NT.SKETCH_MIN_YD = 120 -- a walk shorter than this isn't sketched: its straight yards times Nav.WALK_FACTOR
NT.BETTER_SECS = 60 -- a better one is hinted at when at most this much farther ...
NT.BETTER_SHARE = 0.5 -- ... or this share of the trip to the first, whichever is more
NT.TIERS = { apprentice = 1, journeyman = 2, expert = 3, artisan = 4, master = 5 } -- (a trainer's title's first word)

local known = {} -- [trip key] = seconds there, or false: no way worked out
local count = 0
local queue = {} -- entries waiting to be worked out: { key, pc, px, py, cont, x, y }
local queued = {} -- [trip key] = true while waiting
local waiters = {} -- functions called when the queue is empty again
local rounds = {} -- [search key] = rounds asked
NT.stats = { worked = 0, jobs = 0 }

local function Spot()
  local px, py, pc = Geo.PlayerWorld()
  if not (px and pc) then return nil end
  local r = NT.SPOT_ROUND
  return math.floor(px / r + 0.5) * r, math.floor(py / r + 0.5) * r, Geo.Base(pc)
end
-- The trip's key: from the player's rounded spot to the entry's own.
local function TripKey(base, sx, sy, e)
  return string.format("%d:%.0f:%.0f>%d:%.0f:%.0f", base, sx, sy, e.cont, e.x, e.y)
end
-- Whether entry `e` can be worked out from the player's land: an NPC, place or pin there (a mob's camp isn't).
local function Here(e, base)
  return e and e.x and e.cont and not e.mob and Geo.Base(e.cont) == base
end

-- The seconds there by the planner's way (Nav.Plan, without teleports or the hearthstone: a trip to a vendor shouldn't
-- spend them), its walks measured along the world grid's sketch where it has one (not in a capital). In a background job (the planner and
-- the sketch pause there); nil: no way.
function NT.TravelSecs(base, sx, sy, cont, x, y)
  local N = ns.Nav
  if not (N and N.Plan and N.Speeds) then return nil end
  local _, walk = N.Speeds()
  walk = math.max(walk or 7, 0.1)
  local tbase = Geo.Base(cont)
  local legs = N.Plan(base, sx, sy, walk, { cont = tbase, x = x, y = y, name = "" })
  if not legs then return nil end
  local WG, HP = ns.WorldGrid, ns.WorldHPA
  local factor = N.WALK_FACTOR or 1.35
  local secs = 0
  for _, l in ipairs(legs) do
    if l.ride then
      secs = secs + (tonumber(l.ride[7]) or 0)
    else
      local straight = math.sqrt((l.x2 - l.x1) ^ 2 + (l.y2 - l.y1) ^ 2)
      local yd = straight * factor
      -- (not in a capital: its streets are the city grid's, not the world grid's; the sketch went round Stormwind's
      -- canals, 3k yd for 200)
      local R = ns.Router
      local city = R and R.CapitalAt and (R.CapitalAt(l.cont, l.x1, l.y1) or R.CapitalAt(l.cont, l.x2, l.y2))
      if not city and straight >= NT.SKETCH_MIN_YD and WG and HP and HP.Sketch and WG.Cont and WG.Drops then
        local c = WG.Cont(l.cont)
        local pts = c and HP.Sketch(c, l.x1, l.y1, l.x2, l.y2, HP.SKETCH_POPS, WG.Drops())
        if type(pts) == "table" and #pts >= 4 then
          local len = 0
          for i = 3, #pts - 1, 2 do len = len + math.sqrt((pts[i] - pts[i - 2]) ^ 2 + (pts[i + 1] - pts[i - 1]) ^ 2) end
          yd = math.max(straight, len)
        end
      end
      secs = secs + N.TripSecs(yd, 0, 0, walk)
    end
  end
  return secs
end

-- The seconds to entry `e` from where the player is, once worked out (else nil).
function NT.Secs(e)
  local sx, sy, base = Spot()
  if not (sx and Here(e, base)) then return nil end
  local s = known[TripKey(base, sx, sy, e)]
  return s or nil
end
-- The search's order key for entry `e` on the player's land (yards): its time there as yards walked (the seconds times
-- the walking speed) once worked out. Else the cheap estimate: its straight yards `yd` (no walk there is shorter), or,
-- within NEIGHBOR_YD of one worked out from here, that one's less the walk between them (Nav.WALK_FACTOR times the
-- straight yards), when more: a crowd of vendors up in Ironforge, one of them 20 minutes away, all are about as far.
NT.NEIGHBOR_YD = 200
local done = {} -- [spot key] = { { cont, x, y, yards }, ... }: worked out from that spot
local function Walk()
  local N = ns.Nav
  if not (N and N.Speeds) then return 7 end
  local _, walk = N.Speeds()
  return math.max(walk or 7, 0.1)
end
function NT.OrderYards(e, yd)
  local s = NT.Secs(e)
  if s then return s * Walk() end
  local sx, sy, base = Spot()
  local list = sx and yd and Here(e, base) and done[string.format("%d:%.0f:%.0f", base, sx, sy)]
  if not list then return yd end
  local factor = (ns.Nav and ns.Nav.WALK_FACTOR) or 1.35
  local best = yd
  for _, p in ipairs(list) do
    if Geo.Base(p[1]) == base then
      local d2 = (p[2] - e.x) ^ 2 + (p[3] - e.y) ^ 2
      if d2 <= NT.NEIGHBOR_YD ^ 2 then
        local v = p[4] - math.sqrt(d2) * factor
        if v > best then best = v end
      end
    end
  end
  return best
end

local function Fire()
  local list = waiters
  waiters = {}
  for _, f in ipairs(list) do f() end
end
local function Work()
  while queue[1] do
    local q = table.remove(queue, 1)
    queued[q[1]] = nil
    if count >= NT.KEEP then known, count, done = {}, 0, {} end
    local s = NT.TravelSecs(q[2], q[3], q[4], q[5], q[6], q[7])
    known[q[1]] = s or false
    if s then
      local sk = string.format("%d:%.0f:%.0f", q[2], q[3], q[4])
      local list = done[sk] or {}
      done[sk] = list
      list[#list + 1] = { q[5], q[6], q[7], s * Walk() }
    end
    count = count + 1
    NT.stats.worked = NT.stats.worked + 1
  end
  return true
end
local function Start()
  local R = ns.Router
  if not (R and R.Background) then
    Work()
    Fire()
    return
  end
  NT.stats.jobs = NT.stats.jobs + 1
  R.Background("neartravel", Work, function() Fire() end, true, nil, function()
    -- (dropped with a new trip's other jobs: what's waiting forgotten, the waiters told with what's known)
    for _, q in ipairs(queue) do queued[q[1]] = nil end
    queue = {}
    Fire()
  end)
end

-- Entries of `list` (the first `top`, default REFINE_TOP, of those on the player's land) worked out in the background;
-- `done()` called once they are (at once when they're known already). True when any was queued.
function NT.Refine(list, done, top)
  local sx, sy, base = Spot()
  local added = false
  if sx then
    local n = 0
    for _, e in ipairs(list or {}) do
      if n >= (top or NT.REFINE_TOP) then break end
      if Here(e, base) then
        n = n + 1
        local key = TripKey(base, sx, sy, e)
        if known[key] == nil and not queued[key] then
          queued[key] = true
          queue[#queue + 1] = { key, base, sx, sy, e.cont, e.x, e.y }
          added = true
        end
      end
    end
  end
  if done then
    if not queue[1] then
      done()
      return added
    end
    waiters[#waiters + 1] = done
  end
  if added then Start() end
  return added
end

-- A search's results shown (`text` typed): its first rows worked out, then `again()` (the panel put in order again)
-- when that changed anything; ROUNDS at most per text and spot.
function NT.Want(results, text, again)
  local sx, sy, base = Spot()
  if not sx then return false end
  local key = string.format("%s@%d:%.0f:%.0f", tostring(text), base, sx, sy)
  local any = false
  for _, e in ipairs(results or {}) do
    if Here(e, base) and NT.Secs(e) == nil then any = true break end
  end
  if not any or (rounds[key] or 0) >= NT.ROUNDS then return false end
  rounds[key] = (rounds[key] or 0) + 1
  if count == 0 then rounds = { [key] = rounds[key] } end -- (started over: the rounds too)
  return NT.Refine(results, again)
end

-- Quick Find's nearest of `kind` by travel time: its nearest by yards worked out first (at most WAIT_SECS), then
-- `cb(found, elsewhere)` with the quickest (G.QuickFindNearest's answer, in order by NearTravel's keys). Called at once
-- when they're known already (and in the tests, where background work runs at once).
function NT.QuickNearest(kind, cb)
  local G = ns.GPS
  local called, round = false, 0
  local function finish(final)
    if called then return end
    local found, elsewhere = G.QuickFindNearest(kind)
    -- (the quickest so far not worked out itself, its yards a lower bound: the next few worked out, ROUNDS at most)
    round = round + 1
    if not final and found and found.yd and NT.Secs(found) == nil and round < NT.ROUNDS then
      NT.Refine(G.QuickFindCandidates(kind), finish)
      return -- (finish again once they're worked out; at once when none was left to: then by its yards)
    end
    if called then return end
    called = true
    cb(found, elsewhere)
  end
  NT.Refine(G.QuickFindCandidates(kind), finish)
  if not called and C_Timer and C_Timer.After then C_Timer.After(NT.WAIT_SECS, function() finish(true) end) end
end

-- A profession trainer's rank by its English title ("Expert Blacksmith": 3) and its profession; nil for others.
function NT.TrainerTier(e)
  local n = e and e.shipped
  local t = n and n.title
  if not (t and n.trainer and n.trainer ~= "" and not n.trainer:find("^%u+$")) then return nil end -- (a class's: MAGE)
  local first = t:match("^(%a+)%s")
  local tier = first and NT.TIERS[first:lower()]
  if not tier then return nil end
  return tier, n.trainer
end
local function Offers(e, s)
  local Lay = ns.Layers
  if e.shipped then return Lay and Lay.NpcOffers and Lay.NpcOffers(e.shipped, s) or false end
  if s == "r" then return e.repair and true or false end
  if s == "v" then return e.vendor and true or false end
  return false
end
-- A better one than `e` among `list` close by (both worked out): a trainer of the same profession with a higher rank,
-- or for a vendor that doesn't repair, one that does. Returns it, the seconds more and why ("rank", "repair"); nil.
function NT.Better(e, list)
  local s = NT.Secs(e)
  if not (s and e.npc) then return nil end
  local tier, prof = NT.TrainerTier(e)
  local vendorNoRepair = not tier and Offers(e, "v") and not Offers(e, "r")
  if not (tier or vendorNoRepair) then return nil end
  local reach = s + math.max(NT.BETTER_SECS, s * NT.BETTER_SHARE)
  local best, bestS, why
  for _, b in ipairs(list or {}) do
    local bs = b ~= e and b.npc and NT.Secs(b)
    if bs and bs <= reach and (not best or bs < bestS) then
      if tier then
        local bt, bp = NT.TrainerTier(b)
        if bt and bp == prof and bt > tier then best, bestS, why = b, bs, "rank" end
      elseif Offers(b, "v") and Offers(b, "r") then
        best, bestS, why = b, bs, "repair"
      end
    end
  end
  if not best then return nil end
  return best, math.max(0, bestS - s), why
end
-- The hint's words for `better` (NT.Better's), or nil.
function NT.HintText(better, extra, why)
  if not better then return nil end
  local N = ns.Nav
  local more = N and N.FormatTime and N.FormatTime(extra) or tostring(math.floor(extra + 0.5))
  local name = better.title and (better.name .. " <" .. better.title .. ">") or better.name
  if why == "rank" then
    return Format(L["Tip: %s is only %s farther and trains higher ranks."], name, more)
  end
  return Format(L["Tip: %s is only %s farther and also repairs."], name, more)
end
-- Said in chat when `e` is picked, with a better one close by among `list`.
function NT.SayBetter(e, list)
  local text = NT.HintText(NT.Better(e, list))
  if text then ns.Print(text) end
  return text
end

-- (the tests: everything known forgotten)
function NT.Forget()
  known, count, queue, queued, waiters, rounds, done = {}, 0, {}, {}, {}, {}, {}
end
