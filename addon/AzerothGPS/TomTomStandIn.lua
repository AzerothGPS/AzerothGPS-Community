-- A TomTom stand-in (idea #2, 1.4.10): with TomTom not installed, a global `TomTom` that answers TomTom's waypoint
-- calls, so a guide or addon that calls TomTom directly (TomTom:AddWaypoint(uiMapID, x, y, { title = ... }), x and y
-- 0-1) sets AzerothGPS stops. Each waypoint is a stop at the end of the route (its `tomtom` key), the fastest order as
-- the Questie target's; RemoveWaypoint / ClearWaypoint take it out again (by code: a guide's own change, not the
-- player's), ClearAllWaypoints every one it made. The commonly used surface answers (AddWaypoint, AddMFWaypoint,
-- AddZWaypoint, AddWaypointToCurrentZone, RemoveWaypoint, ClearWaypoint, ClearAllWaypoints, IsValidWaypoint,
-- WaypointExists, GetKey, GetKeyArgs, GetDistanceToWaypoint, GetClosestWaypoint, SetClosestWaypoint, SetCrazyArrow,
-- IsCrazyArrowEmpty); any other method is a no-op returning nil (only names starting with a capital, as TomTom's
-- all do), so a caller that only checked `if TomTom then` never errors; fields (TomTom.db, profiles) read as nil.
--
-- Who owns the global: the stand-in is the last one asked. Never while TomTom is loaded or enabled in the AddOns list
-- (it loads later: its own file replaces the global, and the stand-in stands down on its ADDON_LOADED), never while
-- another addon's TomTom-shaped global is there (Shortest Path Forever's stand-in, Polestar's), and never while
-- Polestar is set to answer TomTom itself (its "nav.answerTomTom", read through Polestar.Get): then the global is
-- handed back to Polestar (its Nav.journey.RefreshTomTom). Taken T.DELAY s after login, once the others have
-- taken theirs, and checked again every T.WATCH s (a TomTom loaded on demand, a setting changed). Off with "Accept
-- TomTom /way commands" (gps.acceptWay), as /way and Questie's "Set TomTom Target" are. Stops already made stay on
-- the route when it stands down.
local _, ns = ...
local L = ns.L or setmetatable({}, { __index = function(_, k) return k end }) -- (the game's language: Locales.lua)
local Format = ns.Format or string.format

local T = {}
ns.TomTomStandIn = T

T.DELAY = 2 -- s after login before the global is taken (Polestar and Shortest Path Forever take theirs first)
T.WATCH = 2 -- s between checks of who owns it
T.SAME_YD = 2 -- a stop already this near with the same name is the waypoint's (Questie's target: added once)
T.active = false
T.OWNER = "TomTom" -- (the stand-in's stops' route API owner, RouteApi.lua)

local shim = { waypoints = {} } -- ([uiMapID] = { [key] = uid }, the shape TomTom keeps)
T.shim = shim
local uids = {} -- [key] = uid, the waypoints made while active

local function Num(v) return type(v) == "number" and v == v and v > -math.huge and v < math.huge end

-- The waypoint's key, as TomTom's GetKeyArgs: "map:x:y:title".
local function KeyOf(map, x, y, title)
  return string.format("%d:%.6f:%.6f:%s", map, x, y, type(title) == "string" and title or "")
end

-- The route's stop for a waypoint key: index, stop (or nil).
local function StopFor(key)
  for i, d in ipairs(ns.Nav and ns.Nav.stops or {}) do
    if d.tomtom == key then return i, d end
  end
end

local function Forget(key)
  local uid = uids[key]
  uids[key] = nil
  local byMap = uid and shim.waypoints[uid[1]]
  if byMap then
    byMap[key] = nil
    if next(byMap) == nil then shim.waypoints[uid[1]] = nil end
  end
end

local function KeyOfUid(uid)
  if type(uid) ~= "table" or not (Num(uid[1]) and Num(uid[2]) and Num(uid[3])) then return nil end
  return KeyOf(uid[1], uid[2], uid[3], uid.title)
end

-- The leveling guides' own addons (their folders, as the call stack names them) by the guide module that follows them.
-- A guide followed (its button on) already has its step as a stop; its TomTom waypoints for that step were a second stop,
-- set by code, that the guide's follow then waited behind (Nav's N.GuideNoStop), and one RestedXP left in place kept the
-- route on an old step till the button was turned off and on (item 241, Kooki3z 2026-12-09: "sometimes I have to stop
-- and restart the restedXP button to be on the correct step").
T.GUIDE_ADDONS = { RestedXP = "RXPGuides", Zygor = "ZygorGuidesViewer", Guidelime = "Guidelime",
  Dugi = "DugisGuideViewer" }
-- The guide module (ns key) whose addon made this call, or nil (debugstack's file paths; none to be had: nil).
function T.GuideCaller()
  local ds = rawget(_G, "debugstack")
  if type(ds) ~= "function" then return nil end
  local ok, stack = pcall(ds, 3)
  if not ok or type(stack) ~= "string" then return nil end
  for k, folder in pairs(T.GUIDE_ADDONS) do
    if stack:find("AddOns[/\\]" .. folder) then return k end
  end
  return nil
end
local own = {} -- [key] = uid: the followed guide's own waypoints, answered with no stop

-- A waypoint (uiMapID, x and y 0-1) made a stop: the uid TomTom would give, or nil (not active, a map with no data,
-- a corpse's: AzerothGPS has its own, the route full or held).
local function Add(map, x, y, opts)
  if not T.active or not (ns.Import and ns.Import.Enabled()) then return nil end
  local guide = T.GuideCaller()
  local g = guide and ns[guide]
  if g and g.On and g.On() then -- (the guide followed: its step is a stop already; the waypoint answered, no stop)
    map, x, y = tonumber(map), tonumber(x), tonumber(y)
    if not (Num(map) and Num(x) and Num(y)) then return nil end
    local title = type(opts) == "table" and type(opts.title) == "string" and opts.title ~= "" and opts.title or nil
    local uid = { map, x, y, title = title }
    own[KeyOf(map, x, y, title)] = uid
    return uid
  end
  map, x, y = tonumber(map), tonumber(x), tonumber(y)
  if not (Num(map) and Num(x) and Num(y)) or x < 0 or x > 1 or y < 0 or y > 1 then return nil end
  if opts ~= nil and type(opts) ~= "table" then opts = nil end
  if opts and opts.corpse then return nil end
  local title = opts and type(opts.title) == "string" and opts.title ~= "" and opts.title or nil
  local key = KeyOf(map, x, y, title)
  if uids[key] and StopFor(key) then return uids[key] end -- (TomTom's own: the same waypoint once)
  local stop = ns.Import.ToStop({ mapID = map, x = x * 100, y = y * 100, name = title })
  if not stop then return nil end
  local uid = { map, x, y, title = title }
  if opts then
    for k, v in pairs(opts) do
      if uid[k] == nil then uid[k] = v end
    end
  end
  local N = ns.Nav
  -- (a stop already there under the same name, Questie's "Set TomTom Target" made a moment before: that one's)
  for _, d in ipairs(N.stops) do
    if d.cont == stop.cont and d.name == stop.name and math.abs(d.x - stop.x) <= T.SAME_YD
        and math.abs(d.y - stop.y) <= T.SAME_YD then
      d.tomtom = key
      uids[key] = uid
      shim.waypoints[map] = shim.waypoints[map] or {}
      shim.waypoints[map][key] = uid
      return uid
    end
  end
  -- (a route another addon set through the route API, RouteToStops with an owner: left as theirs, nothing added;
  -- RouteApi.lua's RA.RouteOwner. The stand-in's own stops are owned "TomTom", so RouteStatus names it and
  -- ClearRoute("TomTom") clears a route made only of them)
  local RA = ns.RouteApi
  local owner = RA and RA.RouteOwner and RA.RouteOwner()
  if owner and owner ~= T.OWNER then return nil end
  stop.tomtom = key
  stop.tomtomGuide = guide -- (a guide's own, not followed now: its follow never waits behind it, N.GuideNoStop)
  stop.apiOwner = T.OWNER
  stop.byCode = true -- (another addon's stop, not the player's: N.ByCode)
  local added = N.ByCode(N.AddStop, stop, ns.settings and ns.settings.gps.fastestOrder)
  if not added then return nil end
  uids[key] = uid
  shim.waypoints[map] = shim.waypoints[map] or {}
  shim.waypoints[map][key] = uid
  if not (opts and opts.silent) and ns.Print then ns.Print(Format(L["%s added to your route."], stop.name)) end
  if ns.GPS and ns.GPS.Redraw then ns.GPS.Redraw() end
  return uid
end
T.Add = Add

function shim:AddWaypoint(map, x, y, opts) return Add(map, x, y, opts) end

-- The map, its floor (none here) and the same point.
function shim:AddMFWaypoint(map, _, x, y, opts) return Add(map, x, y, opts) end

-- The old form: continent, zone, x and y 0-100, desc; the zone wins when it names a map we have.
function shim:AddZWaypoint(continent, zone, x, y, desc, _, _, _, _, silent)
  if not (Num(x) and Num(y)) then return nil end
  local Maps = ns.Maps or {}
  local map = (Num(zone) and Maps[zone] and zone) or (Num(continent) and Maps[continent] and continent) or nil
  if not map then return nil end
  return Add(map, x / 100, y / 100, { title = desc, silent = silent })
end

-- x, y 0-100 on the map the player is on.
function shim:AddWaypointToCurrentZone(x, y, desc)
  local map = C_Map and C_Map.GetBestMapForUnit and C_Map.GetBestMapForUnit("player")
  if not (map and Num(x) and Num(y)) then return nil end
  return Add(map, x / 100, y / 100, { title = desc })
end

function shim:RemoveWaypoint(uid)
  local key = KeyOfUid(uid)
  if key and own[key] then
    own[key] = nil
    return true
  end
  if not key or not uids[key] then return false end
  local i = StopFor(key)
  Forget(key)
  if i then
    ns.Nav.ByCode(ns.Nav.RemoveStop, i) -- (the caller's change, not the player's)
    if ns.GPS and ns.GPS.Redraw then ns.GPS.Redraw() end
  end
  return true
end
shim.ClearWaypoint = shim.RemoveWaypoint

function shim:ClearAllWaypoints()
  for k in pairs(own) do own[k] = nil end
  local list = {}
  for _, uid in pairs(uids) do list[#list + 1] = uid end
  for _, uid in ipairs(list) do self:RemoveWaypoint(uid) end
end

function shim:IsValidWaypoint(uid)
  local key = KeyOfUid(uid)
  return key ~= nil and (own[key] ~= nil or (uids[key] ~= nil and StopFor(key) ~= nil))
end

function shim:WaypointExists(map, x, y, desc)
  for key, uid in pairs(uids) do
    if uid[1] == map and uid[2] == x and uid[3] == y and (desc == nil or uid.title == desc) and StopFor(key) then
      return true
    end
  end
  return false
end

function shim:GetKey(uid) return KeyOfUid(uid) end
function shim:GetKeyArgs(map, x, y, title)
  if not (Num(map) and Num(x) and Num(y)) then return nil end
  return KeyOf(map, x, y, title)
end

-- Straight-line yards from the player to the waypoint's stop (nil: another continent, no position, not ours).
function shim:GetDistanceToWaypoint(uid)
  local key = KeyOfUid(uid)
  if not key then return nil end
  local _, d = StopFor(key)
  if not d then return nil end
  local Geo = ns.Geo
  if not Geo then return nil end
  local px, py, pc = Geo.PlayerWorld()
  if not px or (Geo.Base and Geo.Base(pc) ~= Geo.Base(d.cont)) then return nil end
  return math.sqrt((px - d.x) ^ 2 + (py - d.y) ^ 2)
end

-- The nearest of our waypoints still on the route: uid, its yards.
function shim:GetClosestWaypoint()
  local best, bestYd
  for _, uid in pairs(uids) do
    local yd = self:GetDistanceToWaypoint(uid)
    if yd and (not bestYd or yd < bestYd) then best, bestYd = uid, yd end
  end
  return best, bestYd
end

-- The route's order decides which stop is next (fastest order); a waypoint picked for the arrow goes first.
function shim:SetClosestWaypoint() end
function shim:SetCrazyArrow(uid)
  local key = KeyOfUid(uid)
  if not key then return end
  local i, d = StopFor(key)
  if not i or i == 1 then return end
  local N = ns.Nav
  N.ByCode(N.RemoveStop, i)
  N.ByCode(N.InsertStop, d, 1, true)
  if ns.GPS and ns.GPS.Redraw then ns.GPS.Redraw() end
end

function shim:IsCrazyArrowEmpty()
  return not (ns.Nav and ns.Nav.stops and ns.Nav.stops[1])
end

-- Any other of TomTom's methods: nothing, nil.
local function Ignored() return nil end
setmetatable(shim, { __index = function(_, k)
  if type(k) == "string" and k:find("^%u") then return Ignored end
end })

-- TomTom itself loaded, or enabled in the AddOns list (loading later or on demand). One switched off never loads.
function T.TomTomInstalled()
  local A = C_AddOns
  local loaded = (A and A.IsAddOnLoaded and A.IsAddOnLoaded("TomTom")) or (IsAddOnLoaded and IsAddOnLoaded("TomTom"))
  if loaded then return true end
  local info = A and A.GetAddOnInfo or GetAddOnInfo
  if info then
    local ok, name, _, _, loadable, reason = pcall(info, "TomTom")
    if ok and name and (loadable or reason == "DEMAND_LOADED") then return true end
  end
  return false
end

-- Polestar set to answer TomTom's calls itself (its own stand-in, off by default there).
function T.PolestarAnswers()
  local p = rawget(_G, "Polestar")
  local get = type(p) == "table" and rawget(p, "Get")
  if type(get) ~= "function" then return false end
  local ok, on = pcall(get, "nav.answerTomTom")
  return ok and on and true or false
end

local function PolestarNudge()
  local p = rawget(_G, "Polestar")
  local nav = type(p) == "table" and rawget(p, "Nav")
  local j = type(nav) == "table" and rawget(nav, "journey")
  local f = type(j) == "table" and rawget(j, "RefreshTomTom")
  if type(f) == "function" then pcall(f) end
end

function T.StandDown()
  if not T.active then return end
  T.active = false
  for k in pairs(uids) do uids[k] = nil end
  for k in pairs(own) do own[k] = nil end
  for k in pairs(shim.waypoints) do shim.waypoints[k] = nil end
  if rawget(_G, "TomTom") == shim then
    _G.TomTom = nil
    if T.PolestarAnswers() then PolestarNudge() end -- (Polestar's own stand-in takes it)
  end
end

-- Take the global or give it back, by who else wants it (see the top).
function T.Refresh()
  local g = rawget(_G, "TomTom")
  if T.active and g ~= shim then
    T.StandDown() -- (someone replaced it: TomTom itself, another addon's)
    return false
  end
  local want = ns.Import and ns.Import.Enabled() and not T.TomTomInstalled() and not T.PolestarAnswers()
  if want and not T.active and g == nil then
    T.active = true
    _G.TomTom = shim
  elseif not want and T.active then
    T.StandDown()
  end
  return T.active
end

function T.Init()
  if not (C_Timer and C_Timer.After) then return T.Refresh() end
  C_Timer.After(T.DELAY, function()
    pcall(T.Refresh)
    if C_Timer.NewTicker then T.ticker = C_Timer.NewTicker(T.WATCH, function() pcall(T.Refresh) end) end
  end)
  if CreateFrame then
    local f = CreateFrame("Frame")
    f:RegisterEvent("ADDON_LOADED")
    f:SetScript("OnEvent", function(_, _, name)
      if name == "TomTom" then pcall(T.StandDown) end
    end)
    T.frame = f
  end
end
