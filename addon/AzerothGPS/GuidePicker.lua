-- Which leveling guide the route follows (1.4.10, issue #1157, Kooki3z 2026-12-10: a player with Zygor and RestedXP both
-- installed found the route waiting on a RestedXP step while following Zygor, "no way for me to choose either one";
-- Kooki3z: "add showing buttons for all installed guides but only allow one to be active at a time").
--
-- The buttons are the map menu's guide route buttons (GPSFrame.lua's rxpRoute, zygorRoute, ...): one for each guide
-- addon that's loaded, lit while that guide is followed, in both maps and with a controller (they're quick buttons).
-- Clicking one follows that guide and turns the others off (GP.Pick); clicking the one that's on turns guide following
-- off, as before. Options > Routing > Leveling guides has the same choice ("Route follows this guide").
--
-- The choice is kept per character (CharDB's guidePick) and is the one picked again when guide following is turned on
-- from the setup's guide page. Before any choice: the guide whose window is shown (or, for a guide with no window we
-- know of, whose arrow has a step) when the others' aren't, else the old order (RestedXP first: Setup.lua's
-- S.GUIDE_ORDER, which picked RestedXP over Zygor every time). Never two at once: a character saved with two on (an
-- older version) keeps the chosen one (GP.Sync).
local _, ns = ...
local L = ns.L or setmetatable({}, { __index = function(_, k) return k end })

local GP = {}
ns.GuidePicker = GP

-- The guides, in the old order (the default's tie-break), each its module's name in ns, its name, and its quick button.
GP.ORDER = { "RestedXP", "Zygor", "Polestar", "Questify", "AzerothPilot", "OpenXP", "FlowUp", "Guidelime", "Dugi" }
GP.NAMES = { RestedXP = "RestedXP", Zygor = "Zygor", Polestar = "Polestar", Questify = "Questify",
  AzerothPilot = "Azeroth Pilot", OpenXP = "OpenXP", FlowUp = "FlowUp", Guidelime = "Guidelime", Dugi = "Dugi" }
GP.BUTTONS = { RestedXP = "rxpRoute", Zygor = "zygorRoute", Polestar = "polestarRoute", Questify = "questifyRoute",
  AzerothPilot = "aprRoute", OpenXP = "openxpRoute", FlowUp = "flowupRoute", Guidelime = "guidelimeRoute",
  Dugi = "dugiRoute" }
-- The guide's own window, where its addon has one we know (global frame names): shown or not says whether the player
-- is using it. The others: whether their arrow has a step (STEP, the module's own reading of it).
GP.WINDOWS = { RestedXP = { "RXPFrame" }, Zygor = { "ZygorGuidesViewerFrame" } }
GP.STEP = { RestedXP = "Element" } -- (the rest: their module's Waypoint())
GP.SYNC_SECONDS = 1

local function CDB() return ns.CharDB and ns.db and ns.CharDB() or nil end
local function Call(m, f, ...)
  local fn = m and m[f]
  if type(fn) ~= "function" then return nil end
  local ok, v = pcall(fn, ...)
  return ok and v or nil
end

-- The guides loaded now, in GP.ORDER.
function GP.Loaded()
  local out = {}
  for _, mod in ipairs(GP.ORDER) do
    if Call(ns[mod], "Available") then out[#out + 1] = mod end
  end
  return out
end
function GP.IsLoaded(mod)
  return mod ~= nil and GP.NAMES[mod] ~= nil and Call(ns[mod], "Available") and true or false
end

-- The guides on now (one, or none; two only from an older version's saved settings till GP.Sync).
function GP.OnList()
  local out = {}
  for _, mod in ipairs(GP.Loaded()) do
    if Call(ns[mod], "On") then out[#out + 1] = mod end
  end
  return out
end
-- The guide the route follows: its module's name, or nil (none on).
function GP.Active()
  local cdb = CDB()
  local on = GP.OnList()
  if #on > 1 and cdb and cdb.guidePick then
    for _, mod in ipairs(on) do if mod == cdb.guidePick then return mod end end
  end
  return on[1]
end

-- Whether the player is using guide `mod` now: its window shown (where we know it), else its arrow on a step.
function GP.InUse(mod)
  for _, name in ipairs(GP.WINDOWS[mod] or {}) do
    local f = rawget(_G, name)
    if type(f) == "table" and type(f.IsShown) == "function" then
      local ok, v = pcall(f.IsShown, f)
      return (ok and v) and true or false
    end
  end
  return Call(ns[mod], GP.STEP[mod] or "Waypoint") ~= nil
end

-- The guide to follow when the player turns guide following on without picking one (the setup's guide page): the one
-- picked last (per character), else of `among` (default: the loaded ones) the first in use when not all are, else the
-- first in GP.ORDER. Nil with none loaded.
function GP.Default(among)
  among = among or GP.Loaded()
  if not among[1] then return nil end
  local cdb = CDB()
  local pick = cdb and cdb.guidePick
  for _, mod in ipairs(among) do if mod == pick then return mod end end
  local used = {}
  for _, mod in ipairs(among) do
    if GP.InUse(mod) then used[#used + 1] = mod end
  end
  if used[1] and #used < #among then return used[1] end
  return among[1]
end

-- Only `mod` on (nil: none), quietly: the follow switches alone (the setup's page, GP.Sync). The route is the guide's
-- own to change at its next look.
function GP.SetOnly(mod)
  for _, k in ipairs(GP.ORDER) do
    local m = ns[k]
    if m and m.SetOn and (k == mod) ~= (Call(m, "On") and true or false) then
      pcall(m.SetOn, k == mod)
      local i = k ~= mod and Call(m, "Stop")
      local N = ns.Nav
      if i and N and N.RemoveStop then -- (its stop out of the route: by code, not the player's change)
        if N.ByCode then N.ByCode(N.RemoveStop, i) else N.RemoveStop(i) end
      end
    end
  end
  local cdb = CDB()
  if mod and cdb then cdb.guidePick = mod end
end

-- The player's click on guide `mod`'s button (or the Options choice): follow it, the others off; on already, off (the
-- same as before: its button's second click stops following).
function GP.Pick(mod)
  local m = ns[mod]
  if not (m and m.Toggle) then return end
  local cdb = CDB()
  if Call(m, "On") then
    m.Toggle() -- (off)
  else
    if cdb and GP.IsLoaded(mod) then cdb.guidePick = mod end
    m.Toggle() -- (on: it turns the others off, one guide at a time)
  end
  local G = ns.GPS
  if G and G.RefreshQuick then pcall(G.RefreshQuick) end
end

-- Options > Routing's choice: the guide followed, or "off".
function GP.Get()
  return GP.Active() or "off"
end
function GP.Set(v)
  local now = GP.Active()
  if v == "off" or v == nil then
    if now then GP.Pick(now) end
    return
  end
  if v ~= now then GP.Pick(v) end
end

-- Never two guides on: a character saved with two on keeps the one picked (or GP.Default's of them); one on is
-- remembered as the pick (turned on by /agps or the setup's page too).
function GP.Sync()
  local on = GP.OnList()
  if #on > 1 then
    GP.SetOnly(GP.Default(on))
  elseif on[1] then
    local cdb = CDB()
    if cdb then cdb.guidePick = on[1] end
  end
end

-- The guide buttons' click line in their tooltip (GPSFrame.lua's clickTip): what a click does now.
function GP.ClickTip(mod)
  if Call(ns[mod], "On") then return L["Click: stop following this guide."] end
  return L["Click: follow this guide."]
end
-- A line under it with more than one guide loaded: only one at a time.
function GP.ManyTip()
  if #GP.Loaded() < 2 then return nil end
  return L["Only one guide is followed at a time: clicking another guide's button switches to it."]
end

if C_Timer and C_Timer.NewTicker then
  GP.ticker = C_Timer.NewTicker(GP.SYNC_SECONDS, function()
    local ok, err = pcall(GP.Sync)
    if not ok and ns.GPS and ns.GPS.LogError then ns.GPS.LogError("Guide picker", err) end
  end)
end
