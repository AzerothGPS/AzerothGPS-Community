-- AzerothGPS: the Shopping list's leaving-town reminder (1.4.10, Kooki3z 2026-12-07: "when a route leaves the city, say
-- so in the directions text ... with a button that builds the shopping route from the missing items").
--
-- In town (Shopping.lua's Sh.inTown), with a route set that has a stop out of town (or on another continent) and no
-- vendor's stop of the list's, and the list missing something (Sh.Needs; or worn gear, with Repair my gear on the way):
-- a row in the directions under the route's text, "Leaving town: 3 missing from your shopping list", with Shop First
-- (ShoppingRoute.lua's Sh.MakeRoute: the vendors' stops in, the route's own after them). Looked at with the town, every
-- TOWN_EVERY s (Sh.Tick) and when the bags change, not every frame; the row is GPSFrame's G.LayoutGroupRows'. Off with
-- the option `shopReminder` (on by default).
local _, ns = ...
local L = ns.L
local Sh = ns.Shopping
if not Sh then return end -- (held for 1.4.11, item 264: ns.FEATURE_SHOPPING off, Shopping.lua)
local Format = string.format

local function S() return ns.settings and ns.settings.gps or {} end

Sh.reminder = nil -- (what's missing, a count, while the reminder's due; nil: none)
Sh.stopOutside = setmetatable({}, { __mode = "k" }) -- (each stop's "out of town?", looked at once)

-- Whether stop `d` is out of town as seen from the player's continent `base`.
function Sh.StopOutside(d, base)
  local v = Sh.stopOutside[d]
  if v == nil then
    local Geo = ns.Geo
    if not (d.x and d.cont) then
      v = false
    elseif base and Geo.Base(d.cont) ~= base then
      v = true
    else
      v = not Sh.InTownAt(d.cont, d.x, d.y, true)
    end
    Sh.stopOutside[d] = v
  end
  return v
end
-- Whether the route leaves town: a stop of it out of town, none a vendor's of the list's.
function Sh.RouteLeavesTown()
  local N, Geo = ns.Nav, ns.Geo
  local stops = N and N.stops or {}
  if #stops == 0 then return false end
  local _, _, cont = Geo.PlayerWorld()
  local base = cont and Geo.Base(cont)
  local out = false
  for _, d in ipairs(stops) do
    if d.shop then return false end
    if not out and Sh.StopOutside(d, base) then out = true end
  end
  return out
end
-- What the reminder is about: how many of the list's rows are missing (worn gear counted as one), or nil.
function Sh.UpdateReminder()
  local was = Sh.reminder
  local n = nil
  if S().shopReminder ~= false and Sh.inTown and Sh.RouteLeavesTown() then
    local c = #Sh.Needs()
    if Sh.RepairWanted and Sh.RepairWanted() then c = c + 1 end
    if c > 0 then n = c end
  end
  Sh.reminder = n
  return n ~= was
end
-- The directions' row (GPSFrame's G.LayoutGroupRows), or nil.
function Sh.ReminderRow()
  local n = Sh.reminder
  if not n then return nil end
  return { text = Format(L["|cffffd100Leaving town:|r %d missing from your shopping list."], n),
    button = L["Shop First"], action = Sh.ShopFirst,
    tip = L["Adds stops at the vendors for what's missing from your shopping list, before you leave town."] }
end
function Sh.ShopFirst()
  local ok = Sh.MakeRoute()
  Sh.UpdateReminder()
  return ok
end

-- Looked at with the town (Sh.Tick) and when the bags change.
local tick, bags = Sh.Tick, Sh.BagsChanged
function Sh.Tick()
  tick()
  Sh.UpdateReminder()
end
function Sh.BagsChanged()
  if bags then bags() end
  Sh.UpdateReminder()
end

-- The option, in the Shopping list section (Options > Routing) after auto buy's and repair's.
local more = Sh.BuildOptionsMore
function Sh.BuildOptionsMore(ui, P)
  if more then more(ui, P) end
  ui.Key("shopReminder")
  ui.check(L["Remind me when a route leaves town"], L["When your route leaves town and your shopping list is missing something, the directions say so, with Shop First to visit the vendors on the way out."],
    function() return S().shopReminder ~= false end,
    function(v)
      S().shopReminder = v
      Sh.UpdateReminder()
    end)
end
