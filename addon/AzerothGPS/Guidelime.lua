-- Guidelime Route (1.4.10, item 13, Kooki3z 2026-12-07: "Guide/tracker bridges for Guidelime, Dugi and Kaliel's
-- Tracker"): with Guidelime installed, a quick button that routes to each step of its guide in turn, as Questify and
-- Polestar Route. Guidelime gives other addons no guide API; its arrow is a global frame, `GuidelimeArrow`, whose
-- `element` is the place the arrow points at: { mapID (a uiMap), x, y (0-100), title, completed, attached = { title },
-- step = { elements = { { text, title }, ... } } }, replaced by Guidelime whenever its step moves on. That's read on a
-- ticker; a completed element is no place to go. When Guidelime moves on, that stop is done and the next place is the
-- stop; getting there doesn't finish it. The player's own route turns it off, and so do the other guide routes (one
-- guide at a time). Read only: nothing of Guidelime's is called, hooked or changed. Any other shape: nothing.
local _, ns = ...
local L = ns.L or setmetatable({}, { __index = function(_, k) return k end }) -- (the game's language: Locales.lua)

local GL = {}
ns.Guidelime = GL

GL.TICK = 0.5 -- s between looks at Guidelime's arrow
GL.lastKey = nil -- the step place the route was last given (nil: none yet since turned on)
GL.OTHERS = { "RestedXP", "Zygor", "Polestar", "Questify", "AzerothPilot", "OpenXP", "FlowUp", "Dugi" } -- (one guide at a time)

local function Num(v) return type(v) == "number" and v == v and math.abs(v) < math.huge and v or nil end

-- Guidelime is loaded: its addon table or its arrow.
function GL.Available()
  return type(rawget(_G, "Guidelime")) == "table" or type(rawget(_G, "GuidelimeArrow")) == "table"
end

local function CDB() return ns.CharDB and ns.db and ns.CharDB() end

-- Following Guidelime's steps (per character, kept over a /reload). Off unless the player turns it on (one guide at a
-- time: turning one on turns the others off).
function GL.On()
  local cdb = CDB()
  return (cdb and cdb.guidelimeFollow == true) and true or false
end

local function Text(v)
  if type(v) ~= "string" then return nil end
  v = v:gsub("^%s+", ""):gsub("%s+$", "")
  return v ~= "" and v or nil
end

-- The step's words: the arrow's own title (the attached target's, else the element's), else the step's parts' text.
function GL.Label(e)
  local a = type(e.attached) == "table" and e.attached or nil
  local t = Text(a and a.title) or Text(e.title)
  if t then return t end
  local step = type(e.step) == "table" and e.step or nil
  local parts = {}
  for _, p in ipairs(step and type(step.elements) == "table" and step.elements or {}) do
    local w = type(p) == "table" and (Text(p.text) or Text(p.title))
    if w then parts[#parts + 1] = w end
  end
  return #parts > 0 and table.concat(parts, " ") or nil
end

-- The place Guidelime's arrow points at: { map, x, y (0-100), title }, else nil (no arrow, no element, a done one).
function GL.Waypoint()
  local arrow = rawget(_G, "GuidelimeArrow")
  if type(arrow) ~= "table" then return nil end
  local ok, e = pcall(function() return arrow.element end)
  if not ok or type(e) ~= "table" or e.completed then return nil end
  local map, x, y = Num(e.mapID), Num(e.x), Num(e.y)
  if not (map and x and y) or map <= 0 or x < 0 or x > 100 or y < 0 or y > 100 then return nil end
  local lok, title = pcall(GL.Label, e)
  return { map = map, x = x, y = y, title = lok and title or nil }
end

-- The place in world yards: x, y, the level it's on (a city's own level where its map is one), or nil.
function GL.Place(w)
  local stop = ns.Import and ns.Import.ToStop({ mapID = w.map, x = w.x, y = w.y })
  if not stop then return nil end
  return stop.x, stop.y, stop.cont
end

-- A step place's key: its title and where (Guidelime gives no step number).
function GL.Key(w)
  return string.format("%s:%s,%.1f,%.1f", tostring(w.title or ""), tostring(w.map), w.x, w.y)
end

-- The stop's name: the step's text (Nav's N.StepText: its markup taken out, cut), else "Guidelime: Step"; the guide's
-- line ("Guidelime"); the whole text (to find its NPC by).
function GL.Name(w)
  local N = ns.Nav
  local name, label = N.GuideStopName("Guidelime", w.title, nil)
  return name, label, N.StepText(w.title, false, true)
end

-- The route's Guidelime stop: index, stop (or nil).
function GL.Stop()
  for i, d in ipairs(ns.Nav and ns.Nav.stops or {}) do
    if d.guidelime then return i, d end
  end
end

-- One look at Guidelime's arrow (every GL.TICK while on).
function GL.Tick()
  if not GL.On() or not ns.Nav then return end
  local N = ns.Nav
  local w = GL.Waypoint()
  local x, y, cont
  if w then x, y, cont = GL.Place(w) end
  local key = x and GL.Key(w)
  local i, d = GL.Stop()
  if d and d.guidelime ~= key then
    -- (its place moved round a quest's area, the player in it: moved quietly, N.GuideStepMoved; else the step is done)
    if not (key and N.GuideStepMoved and N.GuideStepMoved(d, "guidelime", key, N.GuideKeyStep(key), x, y, cont, nil)) then
      N.ByCode(N.RemoveStop, i) -- (by the guide: not the player's change)
      d = nil
    end
  end
  local X = ns.RestedXP
  local H = X and X.HeightXY
  if d then N.RenameStop(d, GL.Name(w)) end
  if d and d.z == nil and H then
    local hz = H(d.cont, d.x, d.y)
    if hz then
      d.z = hz
      if N.Invalidate then N.Invalidate() end
    end
  end
  local what = not d and N.GuideNoStop(GL, key, "Guidelime")
  if what == "off" then
    GL.SetOn(false)
    ns.Print(L["Guidelime Route: off (the route was changed). Click Guidelime Route to follow the guide again."])
    return
  end
  if what == "put" then
    local name, guide, full = GL.Name(w)
    N.InsertStop({ x = x, y = y, z = H and H(cont, x, y), cont = cont, name = name, guide = guide, npcText = full,
      guidelime = key, guideStep = N.GuideKeyStep(key) }, 1, true)
  end
  GL.lastKey = key
  N.GuideSeen(GL, GL.Stop() ~= nil)
end

function GL.SetOn(on)
  local cdb = CDB()
  if not cdb then return end
  cdb.guidelimeFollow = on and true or false -- (off is kept too)
  if ns.Nav and ns.Nav.GuideReset then ns.Nav.GuideReset(GL) else GL.lastKey = nil end
end

-- The button: on replaces the route with Guidelime's current step (and each one after it); off leaves the route.
function GL.Toggle()
  if not GL.Available() then
    ns.Print(L["Guidelime Route: Guidelime isn't loaded."])
    return
  end
  if GL.On() then
    GL.SetOn(false)
    local i = GL.Stop()
    if i then ns.Nav.RemoveStop(i) end
    ns.Print(L["Guidelime Route: off."])
    return
  end
  for _, k in ipairs(GL.OTHERS) do -- (one guide at a time)
    local g = ns[k]
    if g and g.On and g.On() then g.Toggle() end
  end
  if ns.Nav.Clear then ns.Nav.Clear() end
  GL.SetOn(true)
  GL.Tick()
  ns.Print(GL.Stop() and L["Guidelime Route: on. Each Guidelime step is your next stop; it's done when Guidelime checks it off."]
    or L["Guidelime Route: on. Guidelime's step has no place to go right now; the route starts at the next one that has."])
end

if C_Timer and C_Timer.NewTicker then
  GL.ticker = C_Timer.NewTicker(GL.TICK, function()
    local ok, err = pcall(GL.Tick)
    if not ok and ns.GPS and ns.GPS.LogError then ns.GPS.LogError("Guidelime Route", err) end
  end)
end
