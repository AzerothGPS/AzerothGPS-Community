-- Dugi Route (1.4.10, item 13, Kooki3z 2026-12-07: "Guide/tracker bridges for Guidelime, Dugi and Kaliel's
-- Tracker"): with Dugi Guides installed, a quick button that routes to each step of its guide in turn, as Questify and
-- Polestar Route. Dugi gives other addons no guide API; its arrow module, `DugisGuideViewer.DugisArrow` (published by
-- the viewer once it starts), keeps the guide's waypoints in visit order, `waypoints`: the guide's own objective is the
-- first one that isn't one of its travel legs (`isRouteWaypoint`) and stands for a guide step (`guideIndex`, or a quest,
-- `questId`): { map (a uiMap), x, y (0-100), desc }. Only while a guide is on (`DugisGuideViewer:GuideOn()`, the global
-- `CurrentTitle`). Read on a ticker; when Dugi moves on, that stop is done and the next place is the stop; getting there
-- doesn't finish it. The player's own route turns it off, and so do the other guide routes (one guide at a time). Read
-- only: nothing of Dugi's is hooked or changed (GuideOn alone is called, under pcall). Any other shape: nothing.
local _, ns = ...
local L = ns.L or setmetatable({}, { __index = function(_, k) return k end }) -- (the game's language: Locales.lua)

local DG = {}
ns.Dugi = DG

DG.TICK = 0.5 -- s between looks at Dugi's waypoints
DG.lastKey = nil -- the step place the route was last given (nil: none yet since turned on)
DG.OTHERS = { "RestedXP", "Zygor", "Polestar", "Questify", "AzerothPilot", "OpenXP", "FlowUp", "Guidelime" } -- (one guide at a time)

local function Num(v) return type(v) == "number" and v == v and math.abs(v) < math.huge and v or nil end

local function Viewer()
  local v = rawget(_G, "DugisGuideViewer")
  return type(v) == "table" and v or nil
end

-- Dugi Guides is loaded: its viewer.
function DG.Available()
  return Viewer() ~= nil
end

local function CDB() return ns.CharDB and ns.db and ns.CharDB() end

-- Following Dugi's steps (per character, kept over a /reload). Off unless the player turns it on (one guide at a time).
function DG.On()
  local cdb = CDB()
  return (cdb and cdb.dugiFollow == true) and true or false
end

-- The place Dugi's guide is taking the player: { map, x, y (0-100), title, step }, else nil (no guide on, no step
-- place, only travel legs, a manual or corpse waypoint; anything of Dugi's that errors).
local function Read()
  local v = Viewer()
  if not v or type(v.GuideOn) ~= "function" then return nil end
  local ok, on = pcall(v.GuideOn, v)
  if not ok or not on then return nil end
  local title = rawget(_G, "CurrentTitle")
  if type(title) ~= "string" or title == "" then return nil end
  local arrow = type(v.DugisArrow) == "table" and v.DugisArrow or nil
  local list = arrow and arrow.waypoints
  if type(list) ~= "table" then return nil end
  for _, w in ipairs(list) do
    if type(w) == "table" and w.isRouteWaypoint ~= true then
      local gi, q = w.guideIndex, Num(w.questId)
      if gi ~= nil or (q and q >= 1) then
        local map, x, y = Num(w.map), Num(w.x), Num(w.y)
        if not (map and x and y) or map <= 0 or x < 0 or x > 100 or y < 0 or y > 100 then return nil end
        local desc = type(w.desc) == "string" and w.desc or nil
        return { map = map, x = x, y = y, title = desc, step = gi ~= nil and tostring(gi) or ("q" .. tostring(q)) }
      end
    end
  end
  return nil
end
function DG.Waypoint()
  local ok, w = pcall(Read)
  return ok and w or nil
end

-- The place in world yards: x, y, the level it's on, or nil.
function DG.Place(w)
  local stop = ns.Import and ns.Import.ToStop({ mapID = w.map, x = w.x, y = w.y })
  if not stop then return nil end
  return stop.x, stop.y, stop.cont
end

-- A step place's key: its step (guide index, else quest) and where.
function DG.Key(w)
  return string.format("%s:%s,%.1f,%.1f", tostring(w.step or ""), tostring(w.map), w.x, w.y)
end

-- The stop's name: the waypoint's text (N.StepText), else "Dugi: Step"; the guide's line ("Dugi"); the whole text.
function DG.Name(w)
  local N = ns.Nav
  local name, label = N.GuideStopName("Dugi", w.title, nil)
  return name, label, N.StepText(w.title, false, true)
end

-- The route's Dugi stop: index, stop (or nil).
function DG.Stop()
  for i, d in ipairs(ns.Nav and ns.Nav.stops or {}) do
    if d.dugi then return i, d end
  end
end

-- One look at Dugi's waypoints (every DG.TICK while on).
function DG.Tick()
  if not DG.On() or not ns.Nav then return end
  local N = ns.Nav
  local w = DG.Waypoint()
  local x, y, cont
  if w then x, y, cont = DG.Place(w) end
  local key = x and DG.Key(w)
  local i, d = DG.Stop()
  if d and d.dugi ~= key then
    -- (its place moved round a quest's area, the player in it: moved quietly, N.GuideStepMoved; else the step is done)
    if not (key and N.GuideStepMoved and N.GuideStepMoved(d, "dugi", key, N.GuideKeyStep(key), x, y, cont, nil)) then
      N.ByCode(N.RemoveStop, i) -- (by the guide: not the player's change)
      d = nil
    end
  end
  local X = ns.RestedXP
  local H = X and X.HeightXY
  if d then N.RenameStop(d, DG.Name(w)) end
  if d and d.z == nil and H then
    local hz = H(d.cont, d.x, d.y)
    if hz then
      d.z = hz
      if N.Invalidate then N.Invalidate() end
    end
  end
  local what = not d and N.GuideNoStop(DG, key, "Dugi")
  if what == "off" then
    DG.SetOn(false)
    ns.Print(L["Dugi Route: off (the route was changed). Click Dugi Route to follow the guide again."])
    return
  end
  if what == "put" then
    local name, guide, full = DG.Name(w)
    N.InsertStop({ x = x, y = y, z = H and H(cont, x, y), cont = cont, name = name, guide = guide, npcText = full,
      dugi = key, guideStep = N.GuideKeyStep(key) }, 1, true)
  end
  DG.lastKey = key
  N.GuideSeen(DG, DG.Stop() ~= nil)
end

function DG.SetOn(on)
  local cdb = CDB()
  if not cdb then return end
  cdb.dugiFollow = on and true or false -- (off is kept too)
  if ns.Nav and ns.Nav.GuideReset then ns.Nav.GuideReset(DG) else DG.lastKey = nil end
end

-- The button: on replaces the route with Dugi's current step (and each one after it); off leaves the route.
function DG.Toggle()
  if not DG.Available() then
    ns.Print(L["Dugi Route: Dugi Guides isn't loaded."])
    return
  end
  if DG.On() then
    DG.SetOn(false)
    local i = DG.Stop()
    if i then ns.Nav.RemoveStop(i) end
    ns.Print(L["Dugi Route: off."])
    return
  end
  for _, k in ipairs(DG.OTHERS) do -- (one guide at a time)
    local g = ns[k]
    if g and g.On and g.On() then g.Toggle() end
  end
  if ns.Nav.Clear then ns.Nav.Clear() end
  DG.SetOn(true)
  DG.Tick()
  ns.Print(DG.Stop() and L["Dugi Route: on. Each Dugi step is your next stop; it's done when Dugi checks it off."]
    or L["Dugi Route: on. Dugi's step has no place to go right now; the route starts at the next one that has."])
end

if C_Timer and C_Timer.NewTicker then
  DG.ticker = C_Timer.NewTicker(DG.TICK, function()
    local ok, err = pcall(DG.Tick)
    if not ok and ns.GPS and ns.GPS.LogError then ns.GPS.LogError("Dugi Route", err) end
  end)
end
