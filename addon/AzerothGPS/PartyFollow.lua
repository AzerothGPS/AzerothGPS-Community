-- Route to a party member as they move (item 15, 1.4.10, approved by Kooki3z): the arrow and the route go to a group
-- member, and the stop follows them. From the right-click on their icon on the map (either map: the window, the square
-- opened out, the world map's; G.MemberChoice), the controller's Select over their icon (Pad.ClickAt), or
-- `/agps routeto <name|party1|raid5>` (`/agps routeto off` stops). Display only: the member is never targeted.
-- The stop is the player's own route (it replaces the one there was) with `follow` = the member's whole name
-- (ns.UnitFullName, as G.party.io.members gives it). A ticker (PF.TICK) reads where they are from the same
-- G.party.io.members the map's party icons use (UnitPosition: party and raid members only, the dev addon's fake ones
-- too) and moves the stop to them, quietly: the route worked out again only once they're PF.MOVE_YD from the stop, and
-- at most every PF.MIN_SECONDS (another level or continent: at once). Where the game gives no position (they're in an
-- instance, a dungeon, or the client has none for them), the stop stays where they were last seen, named so ("Anna (last
-- seen)"), said once; when their position comes back the stop follows again. Reaching them never finishes it
-- (N.StaysOnArrival: "Arrived" is held while you stand by them, the stop moves on with them); it ends when they leave
-- the group (said), when the player removes the stop, clears or replaces the route, or `/agps routeto off`.
local _, ns = ...
local L = ns.L or setmetatable({}, { __index = function(_, k) return k end }) -- (the game's language: Locales.lua)
local Format = ns.Format or string.format

local PF = {}
ns.PartyFollow = PF

PF.TICK = 1 -- s between looks at where the member is
PF.MOVE_YD = 15 -- yards they move from the stop before it's moved (and the route worked out again)
PF.MIN_SECONDS = 3 -- s at least between two moves (a member running: one new route every few seconds, not each tick)
PF.GONE_SECONDS = 5 -- s out of the group on end before it ends (a loading screen has a moment with no group units)
PF.movedAt = nil -- (when the stop was last moved: GetTime)
PF.goneSince = nil -- (when the member was first missed from the group: GetTime)

local function Short(name)
  if type(name) ~= "string" then return "?" end
  return Ambiguate and Ambiguate(name, "none") or name
end

-- The group members with a position now (the map's own list): { name, cont, x, y, unit, ... }.
function PF.Members()
  local G = ns.GPS
  local io = G and G.party and G.party.io
  if not (io and io.members) then return {} end
  local ok, list = pcall(io.members)
  return ok and type(list) == "table" and list or {}
end

-- `a` (a member's whole name) is the one meant by `b` (a whole name, or as typed: the first name alone, any case;
-- WoW Forever's names are "First Surname", ns.UnitFullName)
local function Same(a, b)
  if type(a) ~= "string" or type(b) ~= "string" then return false end
  if a == b or a:lower() == b:lower() or Short(a):lower() == Short(b):lower() then return true end
  return not b:find("[ %-]") and (a:match("^([^ %-]+)") or ""):lower() == b:lower()
end

-- The member named `name` with a position now (from PF.Members), or nil.
function PF.Find(name)
  for _, m in ipairs(PF.Members()) do
    if Same(m.name, name) then return m end
  end
  return nil
end

-- The game's group units, party1-4 or raid1-40 (the player left out).
local function Units()
  local out = {}
  local raid = IsInRaid and IsInRaid()
  for i = 1, raid and 40 or 4 do
    local u = (raid and "raid" or "party") .. i
    if UnitExists and UnitExists(u) and not (UnitIsUnit and UnitIsUnit(u, "player")) then out[#out + 1] = u end
  end
  return out
end

-- `name` still in the group: one of the game's group units by that name (offline or in an instance too), or on the
-- map's list (the dev addon's fake members have no unit).
function PF.InGroup(name)
  if PF.Find(name) then return true end
  for _, u in ipairs(Units()) do
    local n = ns.UnitFullName and ns.UnitFullName(u) or (UnitName and UnitName(u))
    if Same(n, name) then return true end
  end
  return false
end

-- What the player typed (a name, or a unit: party1, raid5) as the member's whole name, or nil.
function PF.Resolve(what)
  if type(what) ~= "string" then return nil end
  what = what:gsub("^%s+", ""):gsub("%s+$", "")
  if what == "" then return nil end
  local low = what:lower()
  if low:find("^party%d+$") or low:find("^raid%d+$") then
    if UnitExists and UnitExists(low) then return ns.UnitFullName and ns.UnitFullName(low) or (UnitName and UnitName(low)) end
    return nil
  end
  local m = PF.Find(what)
  if m then return m.name end
  for _, u in ipairs(Units()) do
    local n = ns.UnitFullName and ns.UnitFullName(u) or (UnitName and UnitName(u))
    if Same(n, what) then return n end
  end
  return nil
end

-- The route's follow stop: index, stop (or nil).
function PF.Stop()
  for i, d in ipairs(ns.Nav and ns.Nav.stops or {}) do
    if d.follow then return i, d end
  end
end

-- The member being followed (their whole name), or nil.
function PF.Following()
  local _, d = PF.Stop()
  return d and d.follow or nil
end

local function StopName(name, lost)
  return lost and Format(L["%s (last seen)"], Short(name)) or Short(name)
end

local function Redraw()
  if ns.GPS and ns.GPS.Redraw then pcall(ns.GPS.Redraw) end
end

-- Route to group member `name` (their whole name, or one PF.Resolve takes): the route replaced by a stop on them that
-- follows them. True when started.
function PF.Start(name)
  local N = ns.Nav
  if not N then return false end
  local who = PF.Resolve(name) or name
  if not (who and PF.InGroup(who)) then
    ns.Print(Format(L["%s isn't in your group."], Short(name)))
    return false
  end
  local m = PF.Find(who)
  if not m then
    ns.Print(Format(L["Can't see where %s is right now (in an instance, or the game gives no position for them)."], Short(who)))
    return false
  end
  local ok = N.SetStops({ { x = m.x, y = m.y, cont = m.cont, name = StopName(who), icon = 1, follow = who } })
  if not ok then
    ns.Print(L["Can't change the route right now."])
    return false
  end
  PF.movedAt = GetTime and GetTime() or 0
  ns.Print(Format(L["Routing to %s: the route follows them as they move."], Short(who)))
  Redraw()
  return true
end

-- Stop following (the stop taken off the route). True when there was one.
function PF.StopFollowing(quiet)
  local i, d = PF.Stop()
  if not i then
    if not quiet then ns.Print(L["You're not routing to a party member."]) end
    return false
  end
  ns.Nav.RemoveStop(i)
  if not quiet then ns.Print(Format(L["No longer routing to %s."], Short(d.follow))) end
  Redraw()
  return true
end

-- One look at where the member is (every PF.TICK while a follow stop is on the route).
function PF.Tick()
  local N = ns.Nav
  local i, d = PF.Stop()
  if not d then return end
  local who = d.follow
  local now = GetTime and GetTime() or 0
  if not PF.InGroup(who) then
    -- (gone for PF.GONE_SECONDS on end: a loading screen's moment with no group units isn't leaving)
    PF.goneSince = PF.goneSince or now
    if now - PF.goneSince < PF.GONE_SECONDS then return end
    PF.goneSince = nil
    N.ByCode(N.RemoveStop, i) -- (not the player's change)
    ns.Print(Format(L["%s left your group: no longer routing to them."], Short(who)))
    Redraw()
    return
  end
  PF.goneSince = nil
  local m = PF.Find(who)
  if not m then
    if not d.followLost then
      d.followLost = true
      N.RenameStop(d, StopName(who, true))
      ns.Print(Format(L["Can't see where %s is now (in an instance, or the game gives no position for them): routing to where they were last seen."], Short(who)))
      Redraw()
    end
    return
  end
  if d.followLost then
    d.followLost = nil
    N.RenameStop(d, StopName(who))
    ns.Print(Format(L["%s is on the map again: the route follows them."], Short(who)))
  end
  local other = m.cont ~= d.cont
  local far = other or math.sqrt((m.x - d.x) ^ 2 + (m.y - d.y) ^ 2) >= PF.MOVE_YD
  if not far then return end
  if not other and PF.movedAt and now - PF.movedAt < PF.MIN_SECONDS then return end
  d.x, d.y, d.cont, d.z = m.x, m.y, m.cont, nil
  PF.movedAt = now
  if N.Invalidate then N.Invalidate(true, "a party member moved") end
  Redraw()
end

-- `/agps routeto <name|party1|raid5>`, `/agps routeto off`; with nothing: the one party member there is.
function PF.Command(_, msg)
  local rest = (msg or ""):gsub("^%s*%S+%s*", "")
  rest = rest:gsub("%s+$", "")
  if rest:lower() == "off" or rest:lower() == "stop" then
    PF.StopFollowing()
    return
  end
  if rest == "" then
    local list = PF.Members()
    if #list == 1 then
      PF.Start(list[1].name)
      return
    end
    ns.Print(L["/agps routeto <name|party1|raid5>  (route to a group member as they move) | off"])
    return
  end
  PF.Start(rest)
end
if ns.COMMANDS then ns.COMMANDS.routeto = PF.Command end

if C_Timer and C_Timer.NewTicker then
  PF.ticker = C_Timer.NewTicker(PF.TICK, function()
    local ok, err = pcall(PF.Tick)
    if not ok and ns.GPS and ns.GPS.LogError then ns.GPS.LogError("Party route", err) end
  end)
end
