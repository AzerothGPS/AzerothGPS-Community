-- Zygor Route (asked 2026-11-09: "support zygor in the same way we support restedxp"): with Zygor Guides Viewer
-- installed (ZygorGuidesViewerForever), a quick button that routes to each step of its guide in turn, as RestedXP Route
-- (RestedXP.lua). The place Zygor's own arrow is taking the player to (ZygorGuidesViewer.Pointer.DestinationWaypoint:
-- the guide goal's waypoint, its uiMap `m` and x, y from 0 to 1; with Zygor's travel on, its arrow points at the hops
-- on the way, the destination stays this one) is the route's first stop; when Zygor moves on (the goal done, the step
-- checked off or skipped), that stop is done and the next place is the stop. Getting there doesn't finish it (Zygor says
-- when: N.CheckArrival). A step with no place to go leaves no stop until one that has. The player's own route turns it
-- off, and so does RestedXP Route (one guide at a time). Read only: nothing in Zygor is changed;
-- only its goals' GetText is called, for a step's text (Z.StepText).
local _, ns = ...
local L = ns.L or setmetatable({}, { __index = function(_, k) return k end }) -- (the game's language: Locales.lua)

local Z = {}
ns.Zygor = Z

Z.TICK = 0.5 -- s between looks at Zygor's arrow
Z.lastKey = nil -- the step place the route was last given (nil: none yet since turned on)

local function ZGV() return type(_G.ZygorGuidesViewer) == "table" and _G.ZygorGuidesViewer or nil end

-- Zygor's guide viewer is loaded (its arrow's pointer is there).
function Z.Available()
  local z = ZGV()
  return (z and type(z.Pointer) == "table") and true or false
end

local function CDB() return ns.CharDB and ns.db and ns.CharDB() end

-- Following Zygor's steps (per character, kept over a /reload).
-- Off unless the player turns it on (since 1.4.5; one guide at a time: turning one on turns the others off).
function Z.On()
  -- (only when the player picked it: its button, or the setup's guide page. On by itself where its addon was loaded
  -- before 1.4.5; a player's report, 2026-12-02: "Zygor will get set to 'On'")
  local cdb = CDB()
  return (cdb and cdb.zygorFollow == true) and true or false
end

-- The waypoint Zygor is taking the player to, if it's a guide step's place: the waypoint, else nil (a corpse's, a
-- waypoint the player set by hand in Zygor, a goal done).
function Z.Waypoint()
  local z = ZGV()
  local w = z and type(z.Pointer) == "table" and z.Pointer.DestinationWaypoint
  if type(w) ~= "table" or not (tonumber(w.m) and tonumber(w.x) and tonumber(w.y)) then return nil end
  local g = w.goal
  if type(g) ~= "table" or type(g.parentStep) ~= "table" then return nil end
  if w.type == "corpse" or g.status == "complete" then return nil end
  return w
end

-- The waypoint in world yards: x, y, the level it's on (a city's own level where its map is one, Undercity's), or nil.
function Z.Place(w)
  local stop = ns.Import and ns.Import.ToStop({ mapID = tonumber(w.m), x = w.x * 100, y = w.y * 100 })
  if not stop then return nil end
  return stop.x, stop.y, stop.cont
end

-- A step place's key: the guide, step and goal, where.
function Z.Key(w)
  local g = w.goal
  local s = g.parentStep
  local guide = type(s.parentGuide) == "table" and s.parentGuide.title or "?"
  return string.format("%s#%s.%s:%s,%.4f,%.4f", tostring(guide), tostring(s.num or "?"), tostring(g.num or "?"),
    tostring(w.m), w.x, w.y)
end

-- The step's text as Zygor shows it: the waypoint's title, unless it's the one Zygor makes for a waypoint the guide
-- gave none (its map and spot, "Durotar 42,67", or "Step 12"), else its goal's line in Zygor's window, else the first of
-- its step's other lines (not a goto's), by Zygor's own Goal:GetText (read only, as Zygor's viewer does each frame);
-- nil when there's none.
local function Str(v) return type(v) == "string" and v:find("%S") and v or nil end
local function GoalText(g)
  if type(g) ~= "table" or g.action == "goto" or g.action == "mapmarker" or g.action == "at" or g.action == "fly" then
    return nil
  end
  if type(g.GetText) == "function" then
    local ok, t = pcall(g.GetText, g, false, false, false, true)
    if ok and Str(t) and t ~= "?" then return t end
  end
  return Str(rawget(g, "text"))
end
function Z.StepText(w)
  local g = w.goal
  local s = g.parentStep
  local own = ns.Nav.StepText(w.title, false, true)
  if own and not own:find("%d+,%d+$") and not own:find("^Step %d+$") then return w.title end
  local t = GoalText(g)
  if t then return t end
  for _, o in ipairs(type(s.goals) == "table" and s.goals or {}) do
    t = o ~= g and GoalText(o)
    if t and ns.Nav.StepText(t) then return t end
  end
  return nil
end

-- The stop's name: the step's text (Nav's N.StepText: its markup and "(in zone)" line taken out, cut), else "Zygor:
-- Step n"; the guide's line ("Zygor, step 12"); the whole text (to find its NPC by).
function Z.Name(w)
  local N = ns.Nav
  local t = Z.StepText(w)
  local name, label = N.GuideStopName("Zygor", t, w.goal.parentStep.num)
  return name, label, N.StepText(t, false, true)
end

-- The step itself, without its place or goal (its waypoint moved round a quest's area is the same step: Nav's
-- N.GuideStepMoved).
function Z.StepId(w)
  local s = w.goal.parentStep
  local guide = type(s.parentGuide) == "table" and s.parentGuide.title or "?"
  return string.format("%s#%s", tostring(guide), tostring(s.num or "?"))
end

-- The quests the step is to do where it points (its goals' quest ids, `|q 123/1`: kill, get, ...; not those it picks
-- up or turns in): { id, ... }, or false. Nav's N.GuideQuestHold holds the arrow in their areas.
Z.NOT_DONE_THERE = { accept = true, turnin = true, talk = true }
function Z.Quests(w)
  local s = w.goal.parentStep
  local out, seen = {}, {}
  for _, g in ipairs(type(s.goals) == "table" and s.goals or {}) do
    local q = type(g) == "table" and tonumber(rawget(g, "questid"))
    if q and not Z.NOT_DONE_THERE[g.action or ""] and not seen[q] then
      seen[q] = true
      out[#out + 1] = q
    end
  end
  return out[1] and out or false -- (false: not a quest step, never held)
end

-- The spell the step casts and the item it uses (its goals `cast Teleport: Orgrimmar##3567`, `use Hearthstone##6948`:
-- Zygor's castspellid, itemid): { spell, item }, or nil. Nav's N.GuideCastIcon shows a teleport's icon with the step
-- (item 280).
function Z.Cast(s)
  local spell, item
  for _, g in ipairs(type(s) == "table" and type(s.goals) == "table" and s.goals or {}) do
    if type(g) == "table" then
      if not spell and g.action == "cast" then spell = tonumber(rawget(g, "castspellid")) end
      if not item and g.action == "use" then item = tonumber(rawget(g, "itemid")) end
    end
  end
  if not (spell or item) then return nil end
  return { spell = spell, item = item }
end

-- The route's Zygor stop: index, stop (or nil).
function Z.Stop()
  for i, d in ipairs(ns.Nav and ns.Nav.stops or {}) do
    if d.zygor then return i, d end
  end
end

-- One look at Zygor's arrow (every Z.TICK while on).
-- The guide's next steps with a place after the one `w` is on, for Guide steps ahead (GuideAhead.lua, item 169): up to
-- `n`, in the guide's order: { { x, y, cont, z, name, guide, npcText, key }, ... }. Not a step Zygor counts done, nor
-- an optional one (all its goals auxiliary), nor one not for this character (its own Step:IsComplete, IsAuxiliary and
-- AreRequirementsMet, read only); a step's first goal with a place (goal.map, x, y: 0 to 1, as its waypoints).
local function Ask(t, f)
  if type(t[f]) ~= "function" then return nil end
  local ok, v = pcall(t[f], t)
  if ok then return v end
  return nil
end
function Z.Ahead(w, n)
  local out = {}
  local z = ZGV()
  local guide = z and z.CurrentGuide
  local s = w and w.goal and w.goal.parentStep
  local i = type(s) == "table" and tonumber(s.num)
  if not (i and n and n > 0 and type(guide) == "table" and type(guide.steps) == "table") then return out end
  local X = ns.RestedXP
  local H = X and X.HeightXY
  for j = i + 1, #guide.steps do
    if #out >= n then break end
    local t = guide.steps[j]
    if type(t) == "table" and type(t.goals) == "table" and Ask(t, "IsComplete") ~= true
      and Ask(t, "IsAuxiliary") ~= true and Ask(t, "AreRequirementsMet") ~= false then
      for _, g in ipairs(t.goals) do
        if type(g) == "table" and tonumber(g.map) and tonumber(g.x) and tonumber(g.y) then
          local p = { m = g.map, x = g.x, y = g.y, goal = g, title = g.waytitle }
          if g.parentStep == nil then p.goal = setmetatable({ parentStep = t }, { __index = g }) end
          local x, y, cont = Z.Place(p)
          if x then
            local name, label, full = Z.Name(p)
            local cast = Z.Cast(t)
            out[#out + 1] = { x = x, y = y, cont = cont, z = H and H(cont, x, y), name = name, guide = label,
              npcText = full, key = Z.Key(p), castSpell = cast and cast.spell, castItem = cast and cast.item }
          end
          break
        end
      end
    end
  end
  return out
end

-- The step Zygor is on, with no place to go (a hearth, a flight, a train ...): Nav's N.GuideNoPlace (item 262): a row
-- to route to, or nil (its text said as the directions). Its goals' actions (`hearth`, `fly`, ...) tell what it is.
function Z.NoPlace()
  local N = ns.Nav
  local z = ZGV()
  local s = z and z.CurrentStep
  if type(s) ~= "table" or type(s.goals) ~= "table" then return N.GuideNoPlace(Z, nil) end
  local t, tag
  for _, g in ipairs(s.goals) do
    if type(g) == "table" then
      local a = g.action
      if a == "fly" then
        local to = Str(rawget(g, "landing")) or Str(rawget(g, "param"))
        if to then t, tag = "Fly to " .. to, "fly" break end -- (the guides' own words: matched as RestedXP's are)
      elseif a == "hearth" then
        local to = Str(rawget(g, "param"))
        t, tag = GoalText(g) or (to and "Hearth to " .. to) or "Hearth", "hearth"
        break
      else
        t = t or GoalText(g)
        if N.GUIDE_KIND_TAGS[a or ""] then tag = a end
      end
    end
  end
  local num = s.num
  local row = N.GuideNoPlace(Z, string.format("%s#%s", tostring(type(s.parentGuide) == "table" and s.parentGuide.title
    or "?"), tostring(num or "?")), t, tag, function()
      return Z.Ahead({ goal = { parentStep = s } }, 1)[1]
    end, Z.Cast(s))
  if row and not row.guide then row.guide = select(2, N.GuideStopName("Zygor", t, num)) end
  return row
end

function Z.Tick()
  if not Z.On() or not ns.Nav then return end
  local N = ns.Nav
  local w = Z.Waypoint()
  local x, y, cont
  if w then x, y, cont = Z.Place(w) end
  local key = x and Z.Key(w)
  local row
  if key then
    N.GuideNoPlace(Z, nil)
  else
    w = nil
    row = Z.NoPlace()
    if row then x, y, cont, key = row.x, row.y, row.cont, row.key end
  end
  local i, d = Z.Stop()
  local X = ns.RestedXP
  if d and d.zygor ~= key then
    -- (its waypoint moved round its quest's area, the player in it: the stop moved there quietly, no new route;
    -- N.GuideStepMoved)
    local H0 = X and X.HeightXY
    if not (w and N.GuideStepMoved and N.GuideStepMoved(d, "zygor", key, Z.StepId(w), x, y, cont,
      H0 and H0(cont, x, y), Z.Quests(w))) then
      -- (Zygor moved past it: the goal or step is done, so is the stop)
      N.ByCode(N.RemoveStop, i) -- (by the guide: not the player's change)
      d = nil
    end
  end
  -- (where floors stack: the guides' shipped heights, Data/GuideFloors.lua, Zygor's waypoints in it too (the user,
  -- 2026-11-09: "use it for both"), else an NPC's spot's (Nav's N.SpawnZ), else an NPC talked to there, else the
  -- followed floor: as RestedXP Route's)
  local H = X and X.HeightXY
  if d and w then N.RenameStop(d, Z.Name(w)) end -- (its text filled in since; no new route)
  if d and row then N.RenameStop(d, row.name, row.guide) end -- (a hearth's cooldown, its minutes)
  if d and d.z == nil and H then
    local z = H(d.cont, d.x, d.y)
    if z then
      d.z = z
      if N.Invalidate then N.Invalidate() end
    end
  end
  local what = not d and N.GuideNoStop(Z, key, "Zygor")
  if what == "off" then
    -- (its stop gone with the player's own change, the guide still on the same place: another route set, the route
    -- cleared, its stop removed by hand. Nothing else turns it off, item 206: a stop AzerothGPS took out is put back,
    -- a route set by code (a dungeon's boss route, another addon's) waited behind; Nav's N.GuideNoStop)
    Z.SetOn(false)
    ns.Print(L["Zygor Route: off (the route was changed). Click Zygor Route to follow the guide again."])
    return
  end
  if what == "put" and row then
    N.InsertStop({ x = x, y = y, z = row.z, cont = cont, name = row.name, guide = row.guide, npcText = row.npcText,
      zygor = key, guideStep = row.step or N.GuideKeyStep(key), guideQuests = false }, 1, true)
  elseif what == "put" then
    local name, guide, full = Z.Name(w)
    local cast = Z.Cast(w.goal.parentStep)
    N.InsertStop({ x = x, y = y, z = H and H(cont, x, y), cont = cont, name = name, guide = guide, npcText = full,
      zygor = key, guideStep = Z.StepId(w), guideQuests = Z.Quests(w), castSpell = cast and cast.spell,
      castItem = cast and cast.item }, 1, true)
  end
  Z.lastKey = key
  local GA = ns.GuideAhead
  if GA then GA.Sync("zygor", w and key and Z.Ahead(w, GA.Count() - 1)) end
  N.GuideSeen(Z, Z.Stop() ~= nil) -- (its stop in the route now: N.GuideNoStop)
end

function Z.SetOn(on)
  local cdb = CDB()
  if not cdb then return end
  cdb.zygorFollow = on and true or false -- (off is kept too)
  if ns.Nav and ns.Nav.GuideReset then ns.Nav.GuideReset(Z) else Z.lastKey = nil end
end

-- The button: on replaces the route with Zygor's current step (and each one after it); off leaves the route.
function Z.Toggle()
  if not Z.Available() then
    ns.Print(L["Zygor Route: Zygor Guides isn't loaded."])
    return
  end
  if Z.On() then
    Z.SetOn(false)
    local i = Z.Stop()
    if i then ns.Nav.RemoveStop(i) end
    ns.Print(L["Zygor Route: off."])
    return
  end
  for _, k in ipairs({ "RestedXP", "Polestar", "Questify", "AzerothPilot", "OpenXP", "FlowUp", "Guidelime", "Dugi" }) do -- (one guide at a time)
    local g = ns[k]
    if g and g.On and g.On() then g.Toggle() end
  end
  if ns.Nav.Clear then ns.Nav.Clear() end
  Z.SetOn(true)
  Z.Tick()
  ns.Print(Z.Stop() and L["Zygor Route: on. Each Zygor step is your next stop; it's done when Zygor checks it off."]
    or L["Zygor Route: on. Zygor's step has no place to go right now; the route starts at the next one that has."])
end

if C_Timer and C_Timer.NewTicker then
  Z.ticker = C_Timer.NewTicker(Z.TICK, function()
    local ok, err = pcall(Z.Tick)
    if not ok and ns.GPS and ns.GPS.LogError then ns.GPS.LogError("Zygor Route", err) end
  end)
end
