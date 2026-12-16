-- The route, read only, for companion addons (a second-screen map, a guide): API 24 (issue #1017). On the public
-- table, AzerothGPS (and AzerothGPS.API, the same table): Journey(), Route(), Guidance(), JourneyState(), Active(),
-- Subscribe(callback) and OnRouteChanged(owner, fn). Journey() answers in the shape Shortest Path Forever's route API
-- does (its version 2, minor 4: a goal, ordered legs with mode, text, from, to and seconds, the time left, optional z),
-- so an addon made to read that one reads AzerothGPS's by changing one name. While Shortest Path Forever isn't loaded,
-- its global answers with ours (the stand-in, RA.SyncStandIn; the option "Share my route with addons made for Shortest
-- Path", on by default). Nothing here moves the character or changes the route: every answer is a new table, built from
-- what Nav already holds. docs/api.md has the fields.
-- API 26 (1.4.4), the route leash: OffRoute() (the player's yards off the route now, read only), and for a companion
-- that strays on purpose (mobs, herbs, a quest's objectives) a say in how easily that works the route out again, per
-- owner and never saved: SetOffRouteTolerance, SetRoadTolerance, SetRerouteHold, ReleaseLeash (Nav's N.SetLeashYards,
-- N.RerouteHeld; Router's R.SetRoadTolerance). A stop set by the player or an addon is always routed at once.
-- API 28 (1.4.10, asked by a quest companion's developer, approved by Kooki3z): RouteStatus() (the route in numbers: its
-- stops, its yards, its owner), ClearRoute(owner, force) (only an owner's own route; force asks the player first),
-- OnRouteChanged's fn(what, status) told within a frame of a change (RA.Poke), and the rate limits on RouteToStops /
-- QuestStopsFor (RA.Allow, Api.lua). ShowOnlyQuests / ReleaseFilter are Api.lua's (Layers' Lay.SetQuestFilter).
local _, ns = ...
local L = ns.L or setmetatable({}, { __index = function(_, k) return k end }) -- (the game's language: Locales.lua)
local Format = ns.Format or string.format

local RA = {}
ns.RouteApi = RA

RA.SPF_ADDON = "ShortestPathForever"
RA.SPF_VERSION, RA.SPF_MINOR = 2, 4 -- (the Shortest Path API version our answers match: legs' from / to, z)
RA.PROVIDER = "AzerothGPS" -- (the stand-in's marker, and every journey's `provider`)
RA.POLL = 0.5 -- seconds between looks at the route, while anyone listens (RA.Check)
RA.GUIDANCE_POINTS = 200 -- at most this many of the walk's points in Guidance()

local function Nav() return ns.Nav end

-- A stop's or place's name with the game's color codes and textures taken out.
local function Plain(s)
  if type(s) ~= "string" then return nil end
  s = s:gsub("|c%x%x%x%x%x%x%x%x", ""):gsub("|r", ""):gsub("|T.-|t", ""):gsub("|A.-|a", "")
  return (s:gsub("^%s+", ""):gsub("%s+$", ""))
end

local function Num(v)
  return type(v) == "number" and v == v and v > -math.huge and v < math.huge and v or nil
end

-- A place: the zone's uiMapID with x (east) and y (south) as 0 to 1 on its map, as Shortest Path's places are, and our
-- own world position beside them (level: a continent, an underground city's level, a dungeon's; worldX north, worldY
-- west, as API.PlayerWorld). map, x and y are nil where no zone map holds it (inside a dungeon).
local function Place(level, wx, wy, z)
  level, wx, wy = Num(level), Num(wx), Num(wy)
  if not (level and wx and wy) then return nil end
  local p = { level = level, worldX = wx, worldY = wy, z = Num(z) }
  local G, Geo = ns.GPS, ns.Geo
  local base = Geo and Geo.Base and Geo.Base(level) or level
  if G and G.LocateWorld then
    local ok, map, _, u, v = pcall(G.LocateWorld, base, wx, wy)
    if ok and map and Num(u) and Num(v) and u >= 0 and u <= 1 and v >= 0 and v <= 1 then p.map, p.x, p.y = map, u, v end
  end
  return p
end

local function StopName(i, d, count)
  local name = Plain(d and d.name)
  if name and name ~= "" then return name end
  if count > 1 then return Format(L["stop %d"], i) end
  return L["your destination"]
end

local function StopPlace(i, d, count)
  local p = Place(d.cont, d.x, d.y, d.z or d.floorZ)
  if p then p.title = StopName(i, d, count) end
  return p
end

local MODES = { flight = "flight", boat = "boat", zeppelin = "zeppelin", tram = "tram", lift = "lift", portal = "portal",
  teleporter = "portal" }
-- A ride's mode in Shortest Path's words (walk, flight, boat, zeppelin, tram, lift, portal, teleport) and our own
-- kind beside it: "hearth" for the hearthstone or Astral Recall, "teleport" for a class teleport or an item, "party
-- portal" for a party mage's, "teleporter" for a fixed one in the world, else the ride's own kind.
local function RideMode(t)
  if t.ask then return "portal", "party portal" end
  if t.use then
    local T = ns.Teleports
    local hearth = T and t.spell and T.HOME_SPELLS and T.HOME_SPELLS[t.spell]
    for _, id in ipairs(T and t.item and T.HEARTHSTONE_ITEMS or {}) do
      if id == t.item then hearth = true end
    end
    return "teleport", hearth and "hearth" or "teleport"
  end
  local k = type(t[8]) == "string" and t[8] or "ride"
  return MODES[k] or k, k
end

local function RideText(t, from, r)
  local N = Nav()
  local text = t.flying and N.RidingText(r.flying and r.flying.kind, t[10])
    or t.ask and Format(L["Ask %s for a portal (to %s)"], t.ask, t[10])
    or t.use and Format(L["Use %s (to %s)"], t[8], t[10])
    or t.learn and Format(L["Learn the flight path, then take the flight to %s"], t[10])
    or N.TAKE[t[8]] and not t.called and Format(N.TAKE[t[8]], ns.RideEndName(t, from == 1 and 2 or 1))
    or Format(L["Take the %s to %s"], tostring(t.called or t[8]), tostring(ns.RideEndName(t, from == 1 and 2 or 1)))
  return Plain(text)
end

-- A ride's two ends (boarded from side `from`): level, x, y, z each.
local function RideEnds(t, from)
  local a = { t[1], t[2], t[3], t.z1 }
  local b = { t[4], t[5], t[6], t.z2 or t.iz }
  if from == 2 then a, b = b, a end
  return a, b
end

local function PartOf(st, leg)
  for _, p in ipairs(st.parts or {}) do
    if p.leg == leg then return p end
  end
  return nil
end

local function Speed()
  local _, walk, mount, mounted = Nav().Speeds()
  return mounted and mount or walk
end

local function Whole(secs) return math.max(0, math.ceil((secs or 0) - 1e-6)) end

-- The legs from where the player is to the last stop worked out, in order, as new tables.
local function Legs(r)
  local N = Nav()
  local out = {}
  local count = #N.stops
  local speed = Speed()
  for i, st in ipairs(r.stretches or {}) do
    local d = N.stops[i]
    if st and d then
      local legs = st.legs or {}
      for k, leg in ipairs(legs) do
        local done = (i == 1 and k == 1) and (r.consumed or 0) or 0
        if leg.ride then
          local t = leg.ride
          local a, b = RideEnds(t, leg.from)
          local mode, kind = RideMode(t)
          out[#out + 1] = { mode = mode, kind = kind, text = RideText(t, leg.from, r), seconds = Whole(t[7]),
            from = Place(a[1], a[2], a[3], a[4]), to = Place(b[1], b[2], b[3], b[4]), stop = i }
        else
          local yards = math.max(0, (leg.yards or 0) - done)
          if yards >= 1 or k == #legs then
            local swim = 0
            for _, p in ipairs(N.LegPieces(st, leg, done) or {}) do
              if p.swim then swim = swim + (p.sw or 0) end
            end
            -- (the line it's drawn along: the walk from the player is the route's own, trimmed as it's followed)
            local part = (i == 1 and r.fullFirst and r.fullFirst.leg == leg and r.parts and r.parts[1]) or PartOf(st, leg)
            local pts, zs = part and part.pts, part and part.zs
            local n = pts and #pts or 0
            local fx, fy, tx, ty = leg.x1, leg.y1, leg.x2, leg.y2
            if n >= 4 then fx, fy, tx, ty = pts[1], pts[2], pts[n - 1], pts[n] end
            local fz, tz = zs and zs[1], zs and zs[n / 2]
            local nxt = legs[k + 1]
            local into = not nxt and st.inside and st.inside.ride -- (a stop in a dungeon: the walk to its way in)
            if into then nxt = { ride = into, from = st.inside.from } end
            local text
            local dist = N.FormatDistance(yards)
            if nxt and nxt.ride then
              local t = nxt.ride
              local e = nxt.from == 1 and 1 or 2
              if into then e = 3 - e end
              local here = ns.RideEndName(t, e)
              local at = not t.called and N.WALK_TO[t[11] or t[8]]
              text = at and Format(at, dist, here) or Format(L["Walk %s to the %s (%s)"], dist, tostring(t.called or t[11] or t[8]), tostring(here))
              if not into then tz = tz or RideEnds(t, nxt.from)[4] end
            else
              text = Format(L["Walk %s to %s"], dist, StopName(i, d, count))
              if leg.x2 == d.x and leg.y2 == d.y then tz = tz or d.z or d.floorZ end
            end
            out[#out + 1] = { mode = "walk", kind = "walk", text = Plain(text),
              seconds = Whole(N.TripSecs(yards, swim, 0, speed)), yards = math.floor(yards + 0.5),
              from = Place(leg.cont, fx, fy, fz), to = Place(leg.cont, tx, ty, tz), stop = i }
          end
        end
      end
    end
  end
  return out
end

-- Whether there's a route to tell about: stops set and routing not paused.
local function Active()
  local N = Nav()
  return N ~= nil and N.dest ~= nil and #(N.stops or {}) > 0 and not N.paused
end
RA.Active = Active

-- Still being worked out: no route yet, its walks searched, the stretches after the first coming in, or a zone too high
-- being asked about first.
local function Settling(r)
  local N = Nav()
  if not r then return true end
  return (r.pending or (N.StretchesPending and N.StretchesPending()) or (N.RedAsking and N.RedAsking())) and true or false
end

-- Shortest Path's answers have every place on a zone map: a place without one (a dungeon's inside) is left out.
local function OnMap(p) return p and p.map and p or nil end

-- The journey (see the file's top): nil and a reason ("none": no route; "loading": the first route still being worked
-- out; "unreachable": no way found) when there's nothing to read. `spf`: as Shortest Path's stand-in answers.
function RA.Journey(spf)
  local N = Nav()
  if not Active() then return nil, "none" end
  local r = N.route
  if not (r and r.stretches) or (N.RedAsking and N.RedAsking()) then
    return nil, (N.noWayGrid and not r) and "unreachable" or "loading"
  end
  local count = #N.stops
  local stops = {}
  for i, d in ipairs(N.stops) do stops[#stops + 1] = StopPlace(i, d, count) end
  local goal = StopPlace(count, N.stops[count], count)
  if not goal or (spf and not goal.map) then return nil, "none" end
  local legs = Legs(r)
  local left = 0
  for _, leg in ipairs(legs) do
    left = left + leg.seconds
    if spf then leg.from, leg.to = OnMap(leg.from), OnMap(leg.to) end
  end
  return {
    provider = RA.PROVIDER,
    owner = nil, -- (the player's own route, as Shortest Path says for one the player made)
    goal = goal,
    legs = legs,
    index = 1, -- (legs[1] is the one under way: the legs behind the player aren't listed)
    guided = true,
    secondsLeft = left,
    settling = Settling(r),
    stops = stops,
  }
end

-- The route's walk from the player, its points ahead (Shortest Path's Guidance shape): { leg = 1, point (the next point
-- ahead), waypoints, index (point's place in waypoints) }; nil and a reason when there's none.
function RA.Guidance(spf)
  local N = Nav()
  if not Active() then return nil, "none" end
  local r = N.route
  if not (r and r.pts and #r.pts >= 2) or (N.RedAsking and N.RedAsking()) then return nil, "loading" end
  local part = r.parts and r.parts[1]
  local level = part and part.cont or r.cont
  local zs = part and part.pts == r.pts and part.zs or nil
  local wp = {}
  for i = 1, math.min(#r.pts / 2, RA.GUIDANCE_POINTS) do
    local p = Place(level, r.pts[2 * i - 1], r.pts[2 * i], zs and zs[i])
    if not p or (spf and not p.map) then return nil, "unavailable" end
    wp[#wp + 1] = p
  end
  local index = #wp >= 2 and 2 or 1
  local point = {}
  for k, v in pairs(wp[index]) do point[k] = v end
  return { provider = RA.PROVIDER, owner = nil, leg = 1, point = point, waypoints = wp, index = index }
end

-- Whether the route is busy, still being worked out or held up (Shortest Path's JourneyState shape), a new table.
function RA.JourneyState()
  local N = Nav()
  local on = Active()
  local r = on and N.route or nil
  local settling = on and Settling(r) or false
  local legs = {}
  if r and r.stretches then
    for i, st in ipairs(r.stretches) do
      for _, leg in ipairs(st and N.stops[i] and st.legs or {}) do
        legs[#legs + 1] = { mode = leg.ride and (RideMode(leg.ride)) or "walk", measured = not settling }
      end
    end
  end
  local combat = InCombatLockdown and InCombatLockdown()
  return {
    provider = RA.PROVIDER, owner = nil, policy = "normal", busy = on, pending = settling, settling = settling,
    blocked = combat and "combat" or (on and N.corpse and "corpse") or nil, preview = false,
    index = r and 1 or nil, legs = legs,
  }
end

-- Telling listeners (RA.Check, every RA.POLL seconds while anyone listens): fn(what) for OnRouteChanged's owners,
-- what = "replanned" (the route or its stops changed), "settled" (worked out in full: it changed too) or "cleared";
-- callback(changes) for Subscribe's, changes with Shortest Path's names set: started, changed, ended, stop, leg, replan,
-- active. Each in a pcall: one failing doesn't stop the others.
local owners, subs = {}, {}
local last
local ticker

local function LegKey(r)
  local n, first = 0, nil
  for i, st in ipairs(r and r.stretches or {}) do
    for _, leg in ipairs(st and Nav().stops[i] and st.legs or {}) do
      n = n + 1
      first = first or (leg.ride and (RideMode(leg.ride)) or "walk")
    end
  end
  return n .. ":" .. tostring(first)
end

local function Snapshot()
  local N = Nav()
  local on = Active()
  local r = on and N.route or nil
  return {
    active = on, route = r, goal = on and N.stops[#N.stops] or nil, first = on and N.stops[1] or nil,
    count = on and #N.stops or 0, settling = on and Settling(r) or false, legs = on and LegKey(r) or nil,
  }
end

local function Dispatch(what, changes)
  for _, fn in pairs(owners) do pcall(fn, what, RA.RouteStatus()) end -- (each its own status: theirs to keep or change)
  local now = {}
  for i, s in ipairs(subs) do now[i] = s end
  for _, s in ipairs(now) do
    if s.callback then
      local copy = {}
      for k, v in pairs(changes) do copy[k] = v end
      pcall(s.callback, copy)
    end
  end
end

-- One look at the route: what changed since the last look, told to the listeners. (Public for the tests.)
function RA.Check()
  if not Nav() then return nil end
  local now = Snapshot()
  local was = last or now
  last = now
  local what
  local changes = {}
  if was.active and not now.active then
    what = "cleared"
    changes.ended, changes.active = true, true
  elseif now.active then
    local moved = now.route ~= was.route or now.goal ~= was.goal or now.first ~= was.first or now.count ~= was.count
    if moved then what = "replanned" end
    if was.settling and not now.settling and now.route then what = "settled" end
    if not was.active then
      changes.started, changes.active = true, true
    elseif now.goal ~= was.goal then
      changes.changed = true
    end
    if now.first ~= was.first or now.count ~= was.count then changes.stop = true end
    if was.active and now.legs ~= was.legs then changes.leg = true end
    if what then changes.replan = true end
  end
  if what or next(changes) then Dispatch(what or "replanned", changes) end
  return what
end

-- (API 28) At most one look a frame (GetTime is the same all through a frame): the ticker's and a change's (RA.Poke).
-- Always from a timer of our own, never from inside the game's secure code, and each listener in a pcall.
local tickAt, poked
local function Listening() return next(owners) ~= nil or subs[1] ~= nil end
function RA.Tick()
  local now = GetTime and GetTime() or 0
  if now == tickAt then return RA.Poke() end -- (looked this frame already: again next frame)
  tickAt = now
  pcall(RA.Check)
end
-- The stops just changed (Nav's Changed: set, cleared, one reached or added): listeners told next frame, not at the
-- next half-second look. Many changes in one frame: one look.
function RA.Poke()
  if poked or not Listening() then return end
  if not (C_Timer and C_Timer.After) then return end
  poked = true
  C_Timer.After(0, function()
    poked = nil
    RA.Tick()
  end)
end

-- (Nav's Changed, every change of the stops): the most stops this trip has had (RouteStatus' stopsSet), and a poke.
local seen = { trip = nil, most = 0 }
local function NoteStops()
  local N = Nav()
  if not N then return end
  local n = #(N.stops or {})
  if seen.trip ~= N.trip then
    seen.trip, seen.most = N.trip, n
  elseif n > seen.most then
    seen.most = n
  end
end
function RA.StopsChanged()
  NoteStops()
  RA.Poke()
end

local function Listen()
  if not last then last = Snapshot() end -- (the first listener's baseline: only later changes are told)
  if not ticker and C_Timer and C_Timer.NewTicker then
    ticker = C_Timer.NewTicker(RA.POLL, RA.Tick)
  end
end

-- An owner as the API 28 calls take one: a string, not empty, at most OWNER_MAX bytes.
RA.OWNER_MAX = 64
function RA.ValidOwner(owner)
  return type(owner) == "string" and owner ~= "" and #owner <= RA.OWNER_MAX and owner:find("%S") ~= nil
end

-- fn(what, status) when the route replans, settles or clears (see above; status: RouteStatus(), API 28); fn = nil
-- stops. (API 24's owner: any key but nil; an empty string is no owner.)
function RA.OnRouteChanged(owner, fn)
  if owner == nil or owner == "" then return false end
  if fn ~= nil and type(fn) ~= "function" then return false end
  owners[owner] = fn
  if owners[owner] then Listen() end
  return owners[owner] ~= nil
end

-- callback(changes) as Shortest Path's Subscribe calls it; returns a function that stops it (safe to call twice).
-- Not a function: nothing subscribed, nil and "invalid".
function RA.Subscribe(callback)
  if type(callback) ~= "function" then return nil, "invalid" end
  local s = { callback = callback }
  subs[#subs + 1] = s
  Listen()
  return function()
    s.callback = nil
    for i, o in ipairs(subs) do
      if o == s then table.remove(subs, i) return end
    end
  end
end

-- (the tests: listeners and the baseline forgotten, the rate limits' buckets full again)
function RA.Reset()
  owners, subs, last = {}, {}, nil
  tickAt, poked = nil, nil
  RA.buckets = {}
end

-- ==== API 28 (1.4.10): the route's owner, its numbers, clearing it, and the rate limits ====

-- Who set the route: the owner RouteToStops was given, while every stop is still one it set (Nav's stops keep it,
-- `apiOwner`, saved with them: a /reload keeps it). A stop the player added, a route the player or AzerothGPS set
-- again (the quest route made again by itself, a guide's step): nil, the route isn't that addon's any more.
function RA.RouteOwner()
  local N = Nav()
  local owner
  for _, d in ipairs(N and N.stops or {}) do
    local o = d.apiOwner
    if type(o) ~= "string" or (owner and o ~= owner) then return nil end
    owner = o
  end
  return owner
end

-- The route in numbers, a new table each call, always a table: { active, paused, stops (left), stopsSet (the most it
-- had since it was set: stops reached are gone from `stops`), yards (from the player through the stops worked out, by
-- walking and riding the ground; nil while it's being worked out), complete (yards counts every stop: false with more
-- stops than are worked out ahead, Options > Routing's "Stops ahead"), rideSeconds (flights, boats and the rest),
-- seconds (the whole trip, estimated at the player's speed), pending (still being worked out: yards may change),
-- owner (RA.RouteOwner), trip (a number that changes with every new route) }.
function RA.RouteStatus()
  local N = Nav()
  local out = { active = false, paused = false, stops = 0, stopsSet = 0, pending = false, complete = false }
  if not N then return out end
  NoteStops()
  local n = #(N.stops or {})
  out.stops, out.trip, out.owner = n, N.trip, RA.RouteOwner()
  out.stopsSet = seen.trip == N.trip and math.max(seen.most, n) or n
  if n == 0 then return out end
  out.paused = N.paused and true or false
  out.active = Active()
  local r = N.route
  local asking = N.RedAsking and N.RedAsking()
  out.pending = Settling(r)
  if r and not asking and Num(r.totalYards) then
    out.yards = math.floor(r.totalYards + 0.5)
    out.rideSeconds = Whole(Num(r.totalRide) or 0)
    out.seconds = Whole(N.TripSecs(r.totalYards, r.totalSwim, r.totalRide, Speed()))
    local planned = N.PlannedStops and N.PlannedStops() or n
    out.complete = planned >= n and not out.pending
  end
  return out
end

-- ClearRoute(owner, force): the route cleared when it's `owner`'s own (RA.RouteOwner): true. Someone else's, or the
-- player's own: nil, "not_owner"; with `force` true, the player is asked first ("<owner> wants to clear your route"):
-- nil, "asking", and cleared only on Clear Route (and only if it's still the same route then). Never cleared without
-- the player's say. Other answers: nil and "bad_owner", "bad_options" (force not a boolean), "no_route", "not_ready",
-- "prompt_pending" (AzerothGPS is asking something already).
RA.OWNER_SHOWN_MAX = 40 -- an owner's name in the question, at most (plain text, cut)
function RA.ClearRoute(owner, force)
  if not RA.ValidOwner(owner) then return nil, "bad_owner" end
  if force ~= nil and type(force) ~= "boolean" then return nil, "bad_options" end
  local N, G = Nav(), ns.GPS
  if not (N and N.Clear and N.ByCode) then return nil, "not_ready" end
  if #(N.stops or {}) == 0 then return nil, "no_route" end
  local clear = (G and G.ClearRoute) or N.Clear
  if RA.RouteOwner() == owner then
    N.ByCode(clear) -- (its own route: AzerothGPS's change, not the player's; a guide waiting behind it comes back)
    RA.Poke()
    return true
  end
  if not force then return nil, "not_owner" end
  if not (G and G.Ask) then return nil, "not_ready" end
  local box = G.askBox
  if box and box.IsShown and box:IsShown() then return nil, "prompt_pending" end
  local name = Plain(owner) or ""
  name = name:gsub("|", "")
  if #name > RA.OWNER_SHOWN_MAX then name = name:sub(1, RA.OWNER_SHOWN_MAX) .. "..." end
  local trip = N.trip
  G.Ask("AzerothGPSApiClear", Format(L["%s wants to clear your route. Clear it?"], name), L["Clear Route"], L["Keep"],
    function()
      -- (the player's own answer: their change, as the Clear Route button; never a route set since it was asked)
      if N.trip == trip and #N.stops > 0 then
        clear()
        RA.Poke()
      end
    end,
    function() end)
  return nil, "asking"
end

-- Rate limits (1.4.10: a companion asking for a route every frame worked it all out again every frame). Per owner and
-- call: `burst` calls at once, then one more each `every` seconds. RA.Allow(call, owner): true, or false and the
-- seconds until the next one is let through. Calls with no owner share one allowance.
RA.RATES = {
  RouteToStops = { burst = 5, every = 2 },
  QuestStopsFor = { burst = 10, every = 0.5 },
}
RA.buckets = {}
function RA.Allow(call, owner)
  local rate = RA.RATES[call]
  if not rate then return true end
  local key = call .. "|" .. (type(owner) == "string" and owner or "")
  local now = GetTime and GetTime() or 0
  local b = RA.buckets[key]
  if not b then
    b = { tokens = rate.burst, at = now }
    RA.buckets[key] = b
  end
  b.tokens = math.min(rate.burst, b.tokens + math.max(0, now - b.at) / rate.every)
  b.at = now
  if b.tokens >= 1 then
    b.tokens = b.tokens - 1
    return true
  end
  return false, math.max(0.01, (1 - b.tokens) * rate.every)
end

-- The route leash (API 26, see the file's top).
-- How far off the route the player is now (where routing last saw them): { yards, tolerance (the yards allowed there
-- before it's worked out again), offRoute, along and length (yards along the walk from the player, and its whole
-- length), yardsLeft (of that walk), piece (the walk's segment nearest), x, y (that nearest point), level, held (a
-- reroute hold on now: its reason or true), holdOwner, holdSecondsLeft }. Nil and "none" (no route), "loading" or
-- "riding" (on a flight, boat or tram: no walk to be off).
function RA.OffRoute()
  local N = Nav()
  if not Active() then return nil, "none" end
  local r = N.route
  if not r then return nil, "loading" end
  if r.flying or not r.fullFirst then return nil, "riding" end
  local at = N.OffRouteAt(r, N.playerX, N.playerY)
  if not at then return nil, "loading" end
  local walk = r.fullFirst
  local hold = N.RerouteHold()
  return { yards = at.yards, tolerance = at.tolerance, offRoute = at.offRoute, along = at.along, length = at.length,
    yardsLeft = math.max(0, at.length - at.along), piece = at.piece, x = at.x, y = at.y, level = walk.cont,
    held = hold and (hold.reason or true) or false, holdOwner = hold and hold.owner or nil,
    holdSecondsLeft = hold and hold.secondsLeft or nil }
end

-- The bounds, for a companion's own sliders.
function RA.LeashLimits()
  local N, R = Nav(), ns.Router
  return { defaultYards = N.OFF_ROUTE_YD, minYards = N.LEASH_MIN_YD, maxYards = N.LEASH_MAX_YD,
    holdDefaultSeconds = N.HOLD_DEFAULT_SECONDS, holdMaxSeconds = N.HOLD_MAX_SECONDS,
    holdTotalSeconds = N.HOLD_TOTAL_SECONDS, roadMin = R.ROAD_TOLERANCE_MIN, roadMax = R.ROAD_TOLERANCE_MAX,
    roadDefault = ns.DEFAULTS and ns.DEFAULTS.gps and ns.DEFAULTS.gps.roadTolerance or 0 }
end

-- The yards off before an automatic recalculation: the one in use (any owner's, the most lenient), and `owner`'s own.
function RA.OffRouteTolerance(owner)
  local N = Nav()
  return N.leashBaseYd or N.OFF_ROUTE_YD, owner ~= nil and N.leashYards[owner] or nil
end

-- Road tolerance: the one in use (an owner's while set, else the player's option), and the option's own.
function RA.RoadTolerance()
  local R = ns.Router
  local st = ns.settings and ns.settings.gps
  local d = ns.DEFAULTS and ns.DEFAULTS.gps and ns.DEFAULTS.gps.roadTolerance or 0
  local opt = st and tonumber(st.roadTolerance) or d
  return R.RoadTolerance() or d, opt
end

-- Every leash `owner` set, let go: its tolerance, its Road tolerance and its hold.
function RA.ReleaseLeash(owner)
  if owner == nil then return false end
  local N, R = Nav(), ns.Router
  N.SetLeashYards(owner, nil)
  if R.roadTolerances[owner] then R.SetRoadTolerance(owner, nil) end
  N.SetRerouteHold(owner, nil)
  return true
end

-- On the public table (Api.lua's): AzerothGPS.Journey() and the rest. Route() is Journey()'s plainer name.
local API = ns.API
if API then
  function API.Journey() return RA.Journey(false) end
  function API.Route() return RA.Journey(false) end
  function API.Guidance() return RA.Guidance(false) end
  function API.JourneyState() return RA.JourneyState() end
  function API.Active() return Active() end
  function API.Subscribe(callback) return RA.Subscribe(callback) end
  function API.OnRouteChanged(owner, fn) return RA.OnRouteChanged(owner, fn) end
  -- (API 28: in a pcall, never an error, the answers as they are: nil, "error" when something failed inside)
  local function Answer(ok, ...)
    if ok then return ... end
    return nil, "error"
  end
  function API.RouteStatus() return Answer(pcall(RA.RouteStatus)) end
  function API.ClearRoute(owner, force) return Answer(pcall(RA.ClearRoute, owner, force)) end
  -- (API 26: the route leash)
  function API.OffRoute() return RA.OffRoute() end
  function API.LeashLimits() return RA.LeashLimits() end
  function API.OffRouteTolerance(owner) return RA.OffRouteTolerance(owner) end
  function API.SetOffRouteTolerance(owner, yards) return Nav().SetLeashYards(owner, yards) end
  function API.RoadTolerance() return RA.RoadTolerance() end
  function API.SetRoadTolerance(owner, value) return ns.Router.SetRoadTolerance(owner, value) end
  function API.SetRerouteHold(owner, fn) return Nav().SetRerouteHold(owner, fn) end
  function API.RerouteHold() return Nav().RerouteHold() end
  function API.ReleaseLeash(owner) return RA.ReleaseLeash(owner) end
end

-- The stand-in for Shortest Path Forever's API: ShortestPathForever.API answering with our route, only while that
-- addon isn't loaded and the option is on. Its read calls are ours in its shape; any other call (one that would plan,
-- steer or estimate) answers nil, "none", so a reader made for the real one doesn't break on it. Never touches the
-- real one's global: it's put up only where the global is nil, and taken down only while it's still ours.
local function Shared()
  local st = ns.settings and ns.settings.gps
  return not (st and st.shareRouteSpf == false)
end
local function NotHere() return nil, "none" end
local function Off() return nil, "disabled" end
local standIn = {
  version = RA.SPF_VERSION, minor = RA.SPF_MINOR, provider = RA.PROVIDER,
  Journey = function() if not Shared() then return Off() end return RA.Journey(true) end,
  Guidance = function() if not Shared() then return Off() end return RA.Guidance(true) end,
  JourneyState = function() if not Shared() then return Off() end return RA.JourneyState() end,
  Active = function() return Shared() and Active() or false end,
  Subscribe = function(callback)
    local stop, why = RA.Subscribe(type(callback) == "function" and function(changes)
      if Shared() then callback(changes) end
    end or nil)
    return stop or function() end, why
  end,
}
setmetatable(standIn, { __index = function(_, k)
  if type(k) == "string" and k:match("^%u") then return NotHere end -- (a call we don't answer: nil, "none")
  return nil
end })
local standInRoot = { API = standIn }
RA.standIn = standIn

local function SpfLoaded()
  local f = (C_AddOns and C_AddOns.IsAddOnLoaded) or IsAddOnLoaded
  if not f then return false end
  local ok, loaded = pcall(f, RA.SPF_ADDON)
  return ok and loaded and true or false
end
-- Whether the addon will load later in this start-up (installed and enabled): false when it can't (missing,
-- disabled), nil when the game doesn't say.
local function SpfLoadable()
  local f = (C_AddOns and C_AddOns.GetAddOnInfo) or GetAddOnInfo
  if not f then return nil end
  local ok, name, _, _, loadable, reason = pcall(f, RA.SPF_ADDON)
  if not ok then return nil end
  if not name then return false end
  if loadable then return true end
  if reason ~= nil then return false end -- (missing, disabled...: the game says why)
  return nil
end

-- Whether the stand-in is the global now.
function RA.StandingIn()
  local g = rawget(_G, RA.SPF_ADDON)
  return g ~= nil and g == standInRoot and rawget(g, "API") == standIn
end

-- Put the stand-in up or take it down, as the option and the real addon say. `early`: at our own load, before the
-- other addons have loaded (put up only when the game says the real one won't load). True when it stands in now.
function RA.SyncStandIn(early)
  local ours = RA.StandingIn()
  local want = Shared() and not SpfLoaded()
  if want and early and SpfLoadable() ~= false then want = false end -- (it may load after us: see at login)
  if want and not ours and rawget(_G, RA.SPF_ADDON) == nil then
    _G[RA.SPF_ADDON] = standInRoot
    return true
  end
  if not want and ours then
    _G[RA.SPF_ADDON] = nil
    return false
  end
  return RA.StandingIn()
end

-- At login (Core.lua's PLAYER_LOGIN, the settings in): the stand-in as the option says; and again when an addon loads
-- later (the real one, load on demand: it takes its global back).
function RA.Init()
  RA.SyncStandIn()
  if CreateFrame and not RA.frame then
    RA.frame = CreateFrame("Frame")
    RA.frame:RegisterEvent("ADDON_LOADED")
    RA.frame:SetScript("OnEvent", function(_, _, name)
      if name == RA.SPF_ADDON then pcall(RA.SyncStandIn) end
    end)
  end
end

pcall(RA.SyncStandIn, true)
