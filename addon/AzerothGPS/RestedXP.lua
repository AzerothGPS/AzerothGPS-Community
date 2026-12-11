-- RestedXP Route (asked 2026-11-08): with the RestedXP Guides addon (RXPGuides) installed, a quick button that routes
-- to each step of its guide in turn. The step RestedXP's own arrow points at (its global frame RXPG_ARROW, `.element`:
-- the step's waypoint in world yards, HereBeDragons' wx, wy, instance) is the route's first stop; when RestedXP moves on
-- (the step checked off there, its waypoint reached or skipped), that stop is done and the next step's place is the stop.
-- Getting to a RestedXP stop doesn't finish it (RestedXP says when its step is done: N.CheckArrival). A step with no
-- place to go (talk to someone right here) leaves no stop until one that has ("Waiting for the guide's next step"). Only
-- the player's own change (Quest Route, a search, the route cleared, its stop removed by hand) turns it off; a route set
-- by code is waited behind (item 206, Nav's N.GuideNoStop). Read only: nothing in RestedXP is changed or called.
local _, ns = ...
local L = ns.L or setmetatable({}, { __index = function(_, k) return k end }) -- (the game's language: Locales.lua)

local X = {}
ns.RestedXP = X

X.TICK = 0.5 -- s between looks at RestedXP's arrow
X.lastKey = nil -- the step place the route was last given (nil: none yet since turned on)

-- RestedXP is loaded (its arrow frame is there).
function X.Available()
  return type(_G.RXPG_ARROW) == "table" and true or false
end

local function CDB() return ns.CharDB and ns.db and ns.CharDB() end

-- Following RestedXP's steps (per character, kept over a /reload).
-- Off unless the player turns it on (since 1.4.5; one guide at a time: turning one on turns the others off).
function X.On()
  -- (only when the player picked it: its button, or the setup's guide page. On by itself where its addon was loaded
  -- before 1.4.5; a player's report, 2026-12-02: "Zygor will get set to 'On'")
  local cdb = CDB()
  return (cdb and cdb.rxpFollow == true) and true or false
end

-- The waypoint RestedXP's arrow points at, if it's a step's place to go: the element, else nil.
function X.Element()
  local af = _G.RXPG_ARROW
  local e = type(af) == "table" and af.element
  if type(e) ~= "table" or not (tonumber(e.wx) and tonumber(e.wy) and tonumber(e.instance)) then return nil end
  local s = e.step
  if type(s) ~= "table" then return nil end -- (its corpse or spirit healer arrow: no step)
  if s.completed or s.active == false or e.skip then return nil end
  return X.Lead(e)
end

-- A travel step's waypoint (`#completewith next`, "Travel to the Spirit Rise and enter the pools of vision": the way
-- in, on top of Spirit Rise), which RestedXP points at till the player comes within its few yards: with the player
-- already at the place the step leads to (the next step's waypoint, or its label's, within LEAD_YD), that place is the
-- stop instead. In the Pools of Vision beside Apothecary Zamah the route went back up and out to the way in (seen in
-- game 2026-11-12). RestedXP's own `RXP` (its addon table) for the guide's steps; read only.
X.LEAD_YD = 40
function X.Lead(e)
  local s = e.step
  local cw = s.completewith
  if not cw then return e end
  local rxp = rawget(_G, "RXP")
  local guide = type(rxp) == "table" and rxp.currentGuide
  if type(guide) ~= "table" or type(guide.steps) ~= "table" then return e end
  local idx = cw == "next" and tonumber(s.index) and s.index + 1 or (type(guide.labels) == "table" and guide.labels[cw])
  local t = idx and guide.steps[idx]
  if type(t) ~= "table" or t.completed or type(t.elements) ~= "table" then return e end
  local N = ns.Nav
  local px, py = N and N.playerX, N and N.playerY
  if not (px and py) then return e end
  for _, f in ipairs(t.elements) do
    local wx, wy = type(f) == "table" and tonumber(f.wx), type(f) == "table" and tonumber(f.wy)
    if wx and wy and tonumber(f.instance) == tonumber(e.instance) and not f.skip then
      -- (RestedXP's wx, wy: AzerothGPS's y, x)
      if (wy - px) ^ 2 + (wx - py) ^ 2 <= X.LEAD_YD ^ 2 then
        if f.step == nil then f.step = t end -- (its own step, as the arrow's element has)
        return f
      end
      return e
    end
  end
  return e
end

-- The level a step's place is on: its zone's (`e.zone`, a uiMap) when that's a city's own level (Undercity, down under
-- the ruins: 2026-11-08, "Enter the Royal Quarter" was put on the surface and the route went up the lift and out),
-- else the continent RestedXP gives.
function X.Cont(e)
  local c = tonumber(e.zone) and ns.Geo and ns.Geo.MapCont and ns.Geo.MapCont(tonumber(e.zone))
  if c and ns.CityLevels and ns.CityLevels[c] then return c end
  return tonumber(e.instance)
end

-- The height of a step's place, where floors lie over each other (RestedXP gives none; 2026-11-08, "Talk to Neeru
-- Fireblade" down in Orgrimmar's Cleft of Shadow went to the Drag's street over her, 600 yd round from 55 yd off): the
-- shipped height of its waypoint (Data/GuideFloors.lua, `agps rxp-floors`: its step's NPC's, within TABLE_YD), else
-- the shipped height of an NPC's spot there (Nav's N.SpawnZ: in the capitals and the caves;
-- 2026-11-14), else an NPC the player talked to there (Layers' NPCs, within NPC_YD: its floor), else, the roads near it being on floors
-- FLOOR_Z apart, the one nearest the floor the player is followed on, within FLOOR_NEAR_YD (wrong one time in four
-- along the guides, so last). Nil with one floor there, or nothing to tell. All the game's heights.
X.TABLE_YD, X.NPC_YD, X.FLOOR_NEAR_YD, X.FLOOR_ROAD_YD, X.FLOOR_Z = 2, 10, 200, 15, 8
function X.TableHeight(cont, x, y)
  local t = ns.GuideFloors and ns.GuideFloors[cont]
  local best, bd
  for i = 1, t and #t - 2 or 0, 3 do
    local d = (t[i] - x) ^ 2 + (t[i + 1] - y) ^ 2
    if d <= X.TABLE_YD ^ 2 and (not bd or d < bd) then best, bd = t[i + 2], d end
  end
  return best
end
function X.Height(e, cont)
  return X.HeightXY(cont, e.wy, e.wx)
end
-- (the same at (x, y): every guide route's, Zygor's, Polestar's, Questify's and Azeroth Pilot's too)
function X.HeightXY(cont, x, y)
  local N = ns.Nav
  return X.TableHeight(cont, x, y) or (N and N.SpawnZ and N.SpawnZ(cont, x, y)) or X.HeightAt(cont, x, y)
end
-- The same without the shipped table (an NPC talked to there, else the followed floor).
function X.HeightAt(cont, x, y)
  local best, bd
  for _, n in pairs(ns.db and ns.db.npcs or {}) do
    if type(n) == "table" and not n.imported then
      local spots = { n }
      for _, s in ipairs(n.spots or {}) do spots[#spots + 1] = s end
      for _, s in ipairs(spots) do
        if s.z and s.cont == cont and s.x then
          local d = (s.x - x) ^ 2 + (s.y - y) ^ 2
          if d <= X.NPC_YD ^ 2 and (not bd or d < bd) then best, bd = s.z, d end
        end
      end
    end
  end
  if best then return best end
  local N, R = ns.Nav, ns.Router
  local z = N and N.FollowedZ and N.FollowedZ(cont)
  local px, py = N and N.playerX, N and N.playerY
  if not (z and px and R and R.HeightsNear) or (px - x) ^ 2 + (py - y) ^ 2 > X.FLOOR_NEAR_YD ^ 2 then return nil end
  local hs = R.HeightsNear(cont, x, y, X.FLOOR_ROAD_YD)
  if not hs or #hs == 0 then return nil end
  local lo, hi, pick = math.huge, -math.huge, nil
  for _, h in ipairs(hs) do
    lo, hi = math.min(lo, h.z), math.max(hi, h.z)
    if not pick or math.abs(h.z - z) < math.abs(pick - z) then pick = h.z end
  end
  if hi - lo <= X.FLOOR_Z or math.abs(pick - z) > X.FLOOR_Z then return nil end
  return pick
end

-- A step place's key: the step, where and on what level (RestedXP's own hash is made again at each load).
function X.Key(e)
  return string.format("%s:%.1f,%.1f@%s", tostring(e.step.index or e.step.title or "?"), e.wx, e.wy, tostring(X.Cont(e)))
end

-- The step itself, without its place (its waypoint moved round a quest's area is the same step: Nav's
-- N.GuideStepMoved).
function X.StepId(e)
  return tostring(e.step.index or e.step.title or "?")
end

-- The quests the step is to do where it points (its kill or collect, `.complete`, `.mob`, ...: its elements' quest ids,
-- not those it picks up or turns in): { id, ... }, or false. Nav's N.GuideQuestHold holds the arrow in their areas.
X.NOT_DONE_THERE = { accept = true, turnin = true, abandon = true, pickup = true }
function X.Quests(e)
  local out, seen = {}, {}
  for _, f in ipairs(type(e.step.elements) == "table" and e.step.elements or {}) do
    local q = type(f) == "table" and tonumber(f.questId)
    if q and not X.NOT_DONE_THERE[f.tag or ""] and not seen[q] then
      seen[q] = true
      out[#out + 1] = q
    end
  end
  return out[1] and out or false -- (false: not a quest step, never held)
end

-- The step's text as RestedXP shows it: the waypoint's title, the step's arrow text ("Talk to|nKanati": its
-- lines joined), its title, else its first line in RestedXP's window (the step's elements' text, `>>Talk to Kanati`, or the
-- text RestedXP made of them); and whether it's the arrow text (its lines joined). Nil when there's none.
function X.StepText(e)
  local s = e.step
  local function str(v) return type(v) == "string" and v:find("%S") and v or nil end
  if str(e.title) then return e.title end
  if str(s.arrowtext) then return s.arrowtext, true end
  if str(s.title) then return s.title end
  for _, f in ipairs(type(s.elements) == "table" and s.elements or {}) do
    if type(f) == "table" and not f.hideTooltip then
      local t = str(f.tooltipText) or str(f.rawtext) or str(f.text)
      if t and ns.Nav.StepText(t) then return t end
    end
  end
  return str(s.text)
end

-- Whom the step says to target (RestedXP's `.target Craven Drok`: its elements' `targets`, names or creature ids), else
-- the friendly NPCs its text names in RestedXP's own color tag ("|cRXP_FRIENDLY_Craven|r"): { name or id, ... }, or
-- nil. Nav's N.InsertStop puts the step at that NPC only, never the nearest other (item 279).
function X.Targets(s)
  local out, seen = {}, {}
  local function add(v)
    if type(v) == "number" then v = tostring(v) end
    if type(v) ~= "string" then return end
    v = v:gsub("^%s+", ""):gsub("%s+$", "")
    if v ~= "" and not seen[v:lower()] and #out < 8 then seen[v:lower()], out[#out + 1] = true, v end
  end
  local els = type(s) == "table" and type(s.elements) == "table" and s.elements or {}
  for _, f in ipairs(els) do
    if type(f) == "table" and f.tag == "target" then
      for _, v in ipairs(type(f.targets) == "table" and f.targets or type(f.unitlist) == "table" and f.unitlist or {}) do
        add(v)
      end
    end
  end
  if out[1] then return out end
  for _, f in ipairs(els) do
    if type(f) == "table" then
      for _, t in ipairs({ f.text, f.rawtext, f.tooltipText }) do
        if type(t) == "string" then
          for nm in t:gmatch("|cRXP_FRIENDLY_(.-)|r") do add(nm) end
        end
      end
    end
  end
  return out[1] and out or nil
end

-- The spell the step casts and the item it uses (RestedXP's `.cast 3567` element: its `ids`; `.use 6948`: its
-- `activeItems`, by id; `.usespell`: its spells the same way): { spell, item }, or nil. Nav's N.GuideCastIcon shows its
-- icon with the step (item 280).
function X.Cast(s)
  local spell, item
  for _, f in ipairs(type(s) == "table" and type(s.elements) == "table" and s.elements or {}) do
    if type(f) == "table" then
      if not spell and f.tag == "cast" and type(f.ids) == "table" then
        local id = tonumber(f.ids[1])
        if id and id > 0 then spell = id end
      elseif not item and f.tag == "use" and type(f.activeItems) == "table" then
        for id in pairs(f.activeItems) do
          if tonumber(id) and (not item or tonumber(id) < item) then item = tonumber(id) end -- (the lowest: the same each look)
        end
      elseif not spell and f.tag == "usespell" and type(f.activeItems) == "table" then
        local low
        for id in pairs(f.activeItems) do
          if tonumber(id) and (not low or tonumber(id) < low) then low = tonumber(id) end
        end
        spell = low
      end
    end
  end
  if not (spell or item) then return nil end
  return { spell = spell, item = item }
end

-- The stop's name: the step's text (Nav's N.StepText: its markup taken out, cut), else "RestedXP: Step n"; the guide's
-- line ("RestedXP, step 89"); the whole text (to find its NPC by).
function X.Name(e)
  local N = ns.Nav
  local t, join = X.StepText(e)
  local name, label = N.GuideStopName("RestedXP", t, e.step.index, join)
  return name, label, N.StepText(t, join, true)
end

-- The route's RestedXP stop: index, stop (or nil).
function X.Stop()
  for i, d in ipairs(ns.Nav and ns.Nav.stops or {}) do
    if d.rxp then return i, d end
  end
end

-- The guide's next steps with a place after the one `e` is on, for Guide steps ahead (GuideAhead.lua, item 169): up to
-- `n` of them, in the guide's order: { { x, y, cont, z, name, guide, npcText, key }, ... }. Not a step RestedXP has done,
-- marks optional, or doesn't show this character (its own IsStepShown, read only); a step's first place to go.
function X.Ahead(e, n)
  local out = {}
  local rxp = rawget(_G, "RXP")
  local guide = type(rxp) == "table" and rxp.currentGuide
  local s = e and e.step
  local i = type(s) == "table" and tonumber(s.index)
  if not (i and n and n > 0 and type(guide) == "table" and type(guide.steps) == "table") then return out end
  local shown = type(rxp.IsStepShown) == "function" and rxp.IsStepShown
  for j = i + 1, #guide.steps do
    if #out >= n then break end
    local t = guide.steps[j]
    local ok = type(t) == "table" and not t.completed and not t.optional and t.active ~= false
      and type(t.elements) == "table"
    if ok and shown then
      local fine, v = pcall(shown, t, guide)
      ok = not fine or v ~= false
    end
    if ok then
      for _, f in ipairs(t.elements) do
        if type(f) == "table" and not f.skip and tonumber(f.wx) and tonumber(f.wy) and tonumber(f.instance) then
          local p = { wx = f.wx, wy = f.wy, instance = f.instance, zone = f.zone, title = f.title, step = t }
          local cont = X.Cont(p)
          local name, label, full = X.Name(p)
          local cast = X.Cast(t)
          out[#out + 1] = { x = p.wy, y = p.wx, cont = cont, z = X.Height(p, cont), name = name, guide = label,
            npcText = full, npcTargets = X.Targets(t), key = X.Key(p), castSpell = cast and cast.spell,
            castItem = cast and cast.item }
          break
        end
      end
    end
  end
  return out
end

-- The step RestedXP is on (its own RXPCData.currentStep, else its guide's), and its number; nil when it can't say.
function X.Current()
  local rxp = rawget(_G, "RXP")
  local guide = type(rxp) == "table" and rxp.currentGuide
  if type(guide) ~= "table" or type(guide.steps) ~= "table" then return nil end
  local cd = rawget(_G, "RXPCData")
  local n = (type(cd) == "table" and tonumber(cd.currentStep)) or tonumber(guide.currentStep)
  local s = n and guide.steps[n]
  if type(s) ~= "table" then return nil end
  return s, n
end

-- The arrow's waypoint left on a step before the one RestedXP is on (item 262: on step 107 "Hearth to Freewind Post",
-- which has no waypoint, the arrow's element was still step 106's "Talk to Tatternack", and the route stayed there).
-- A `#completewith` step stays on beside later ones: never stale.
function X.Stale(e, n)
  local i = tonumber(e.step.index)
  return (i and n and i < n and not e.step.completewith) and true or false
end

-- The step RestedXP is on, with no place to go: Nav's N.GuideNoPlace (a hearth, a flight, a train ...): a row to route
-- to, or nil (its text said as the directions). Its elements' tags (`.hs`, `.fly`, ...) tell what it is.
function X.NoPlace(s, n)
  local N = ns.Nav
  local t, join = X.StepText({ step = s })
  local tag
  for _, f in ipairs(type(s.elements) == "table" and s.elements or {}) do
    if type(f) == "table" and type(f.tag) == "string" and N.GUIDE_KIND_TAGS[f.tag] then
      tag = f.tag
      if not t then t = f.text end
      break
    end
  end
  if join then t = N.StepText(t, true, true) end
  local idx = s.index or n
  local row = N.GuideNoPlace(X, tostring(idx), t, tag, function()
    return X.Ahead({ step = s.index and s or setmetatable({ index = n }, { __index = s }) }, 1)[1]
  end, X.Cast(s))
  if row and not row.guide then row.guide = select(2, N.GuideStopName("RestedXP", t, idx)) end
  return row
end

-- One look at RestedXP's arrow (every X.TICK while on).
function X.Tick()
  if not X.On() or not ns.Nav then return end
  local N = ns.Nav
  local e = X.Element()
  local cur, n = X.Current()
  if e and X.Stale(e, n) then e = nil end
  local row
  if e or not cur then
    N.GuideNoPlace(X, nil)
  else
    row = X.NoPlace(cur, n)
  end
  local key = (e and X.Key(e)) or (row and row.key) or nil
  local i, d = X.Stop()
  if d and d.rxp ~= key then
    -- (its waypoint moved round its quest's area, the player in it: the stop moved there quietly, no new route;
    -- N.GuideStepMoved)
    local cont = e and X.Cont(e)
    if not (e and N.GuideStepMoved and N.GuideStepMoved(d, "rxp", key, X.StepId(e), e.wy, e.wx, cont, X.Height(e, cont),
      X.Quests(e))) then
      -- (RestedXP moved past it: the step is done, so is the stop)
      N.ByCode(N.RemoveStop, i) -- (by the guide: not the player's change)
      d = nil
    end
  end
  if d and e then N.RenameStop(d, X.Name(e)) end -- (its text filled in since: a quest's name; no new route)
  if d and row then N.RenameStop(d, row.name, row.guide) end -- (a hearth's cooldown, its minutes)
  if d and e and d.z == nil then
    -- (its floor told since: the player's followed floor taken up, an NPC there talked to)
    local z = X.Height(e, d.cont)
    if z then
      d.z = z
      if N.Invalidate then N.Invalidate() end
    end
  end
  local what = not d and N.GuideNoStop(X, key, "RestedXP")
  if what == "off" then
    -- (its stop gone with the player's own change, the guide still on the same place: another route set, the route
    -- cleared, its stop removed by hand. Nothing else turns it off, item 206: a stop AzerothGPS took out is put back,
    -- a route set by code (a dungeon's boss route, another addon's) waited behind; Nav's N.GuideNoStop)
    X.SetOn(false)
    ns.Print(L["RestedXP Route: off (the route was changed). Click RestedXP Route to follow the guide again."])
    return
  end
  if what == "put" and row then
    N.InsertStop({ x = row.x, y = row.y, z = row.z, cont = row.cont, name = row.name, guide = row.guide,
      npcText = row.npcText, rxp = key, guideStep = row.step or N.GuideKeyStep(key), guideQuests = false }, 1, true)
  elseif what == "put" then
    local cont = X.Cont(e)
    local name, guide, full = X.Name(e)
    local cast = X.Cast(e.step)
    N.InsertStop({ x = e.wy, y = e.wx, z = X.Height(e, cont), cont = cont, name = name, guide = guide, npcText = full,
      npcTargets = X.Targets(e.step), rxp = key, guideStep = X.StepId(e), guideQuests = X.Quests(e),
      castSpell = cast and cast.spell, castItem = cast and cast.item }, 1, true)
  end
  X.lastKey = key
  local GA = ns.GuideAhead
  if GA then GA.Sync("rxp", e and X.Ahead(e, GA.Count() - 1)) end
  N.GuideSeen(X, X.Stop() ~= nil) -- (its stop in the route now: N.GuideNoStop)
end

function X.SetOn(on)
  local cdb = CDB()
  if not cdb then return end
  cdb.rxpFollow = on and true or false -- (off is kept too)
  if ns.Nav and ns.Nav.GuideReset then ns.Nav.GuideReset(X) else X.lastKey = nil end
end

-- The button: on replaces the route with RestedXP's current step (and each one after it); off leaves the route.
function X.Toggle()
  if not X.Available() then
    ns.Print(L["RestedXP Route: RestedXP Guides isn't loaded."])
    return
  end
  if X.On() then
    X.SetOn(false)
    local i = X.Stop()
    if i then ns.Nav.RemoveStop(i) end
    ns.Print(L["RestedXP Route: off."])
    return
  end
  for _, k in ipairs({ "Zygor", "Polestar", "Questify", "AzerothPilot", "OpenXP", "FlowUp", "Guidelime", "Dugi" }) do -- (one guide at a time)
    local g = ns[k]
    if g and g.On and g.On() then g.Toggle() end
  end
  if ns.Nav.Clear then ns.Nav.Clear() end
  X.SetOn(true)
  X.Tick()
  ns.Print(X.Stop() and L["RestedXP Route: on. Each RestedXP step is your next stop; it's done when RestedXP checks it off."]
    or L["RestedXP Route: on. RestedXP's step has no place to go right now; the route starts at the next one that has."])
end

if C_Timer and C_Timer.NewTicker then
  X.ticker = C_Timer.NewTicker(X.TICK, function()
    local ok, err = pcall(X.Tick)
    if not ok and ns.GPS and ns.GPS.LogError then ns.GPS.LogError("RestedXP Route", err) end
  end)
end
