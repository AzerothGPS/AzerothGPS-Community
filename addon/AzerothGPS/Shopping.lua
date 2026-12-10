-- The shopping list (1.4.10, designed by Kooki3z 2026-12-07): "a button that pops up when players are in town, called
-- Shopping List, that routes to vendors to buy food, water, arrows/ammo, reagents, etc. Players add/remove items on the
-- list ... customizable with a search for items they can buy, to keep stocked. Each item has a target amount."
--
-- The list is the character's own (ns.CharDB().shopList: what a mage keeps stocked isn't what their hunter does), a row
-- an item: { id = item id, want = amount }. The settings are the profile's, as every option (gps.shopButton, ...).
-- What can be added: whatever a vendor of the player's faction, or a neutral one, sells (Data/VendorItems.lua and the
-- stock learned in game: GPSFrame's G.VendorIndex, the search's own), found by name (Sh.SearchItems), or suggested:
-- the class's reagents (Sh.CLASS_REAGENTS) the player still needs.
--
-- Counted with the game's GetItemCount: the bags, and the bank too with "Count items in your bank" (gps.shopBank).
-- Reagents the Legacy System's Reagent Economy waives (Reagents.lua, the skill or the game saying the spell needs none)
-- are not needed: never suggested, shown as covered on the list, never routed to.
--
-- The Shopping List button (GPSFrame's quick button "shopList") shows only in town (Sh.InTown: resting, a capital or an
-- underground city, a town of the player's own faction by its guards, Data/Hostile.lua through Nav.OwnTowns, or a town
-- the building grid knows), and only with "Show the Shopping List button in town" on (gps.shopButton); its place in the
-- map menu is set like any quick button's. Its right-click: its settings (MenuFlyouts.lua).
--
-- Its settings are the last section of Options > Routing ("Shopping list"), with Edit List: the list itself is edited in
-- its own window (Sh.ShowWindow), a row an item with its count, - and + to change the amount and X to remove it; then
-- the suggestions and the search, a click adds.
local _, ns = ...
local L = ns.L or setmetatable({}, { __index = function(_, k) return k end })
local Format = ns.Format or string.format

-- (held for 1.4.11, item 264: with ns.FEATURE_SHOPPING off (Core.lua) none of the Shopping List loads)
if not ns.FEATURE_SHOPPING then return end

local Sh = {}
ns.Shopping = Sh

Sh.MAX = 20 -- items on the list
Sh.WANT_MAX = 2000
Sh.DEFAULT_WANT = 20 -- (a new item's amount: Sh.DefaultWant)
Sh.TOWN_EVERY = 2 -- seconds between the "in town?" looks (Sh.Tick)
Sh.SEARCH_MAX = 8 -- search results shown
Sh.SEARCH_MIN = 2 -- letters before the search looks
Sh.ICON = "Interface\\Icons\\INV_Misc_Bag_10" -- (drawn at every icon size, Data/IconSizes.lua; GPSFrame's button the same)
Sh.QUESTION = "Interface\\Icons\\INV_Misc_QuestionMark"

-- The classes' reagents a vendor sells (their spells' ids from the game's data, for Reagents.R.Waived): `class` (or
-- several), `spell` one spell that uses it, `skill` when Reagent Economy's class aura is known to cover that spell
-- (Reagents.lua: the mage's teleports, portals and Arcane Brilliance, the priest's Prayers, the shaman's Reincarnation).
-- The others are waived only when the game says the spell is usable without it (Reagents.R.Waived's second check).
Sh.CLASS_REAGENTS = {
  [17031] = { class = "MAGE", spell = 3561, skill = true }, -- Rune of Teleportation (Teleport: Stormwind)
  [17032] = { class = "MAGE", spell = 10059, skill = true }, -- Rune of Portals (Portal: Stormwind)
  [17020] = { class = "MAGE", spell = 23028, skill = true }, -- Arcane Powder (Arcane Brilliance)
  [17056] = { class = { "MAGE", "PRIEST" }, spell = 130 }, -- Light Feather (Slow Fall; Levitate 1706)
  [17028] = { class = "PRIEST", spell = 21562, skill = true }, -- Holy Candle (Prayer of Fortitude)
  [17029] = { class = "PRIEST", spell = 21564, skill = true }, -- Sacred Candle (Prayer of Fortitude, rank 2)
  [17030] = { class = "SHAMAN", spell = 20608, skill = true }, -- Ankh (Reincarnation)
  [17058] = { class = "SHAMAN", spell = 546 }, -- Fish Oil (Water Walking)
  [17057] = { class = "SHAMAN", spell = 131 }, -- Shiny Fish Scales (Water Breathing)
  [17033] = { class = "PALADIN", spell = 19752 }, -- Symbol of Divinity (Divine Intervention)
  [21177] = { class = "PALADIN", spell = 25898 }, -- Symbol of Kings (Greater Blessing of Kings)
  [17021] = { class = "DRUID", spell = 21849 }, -- Wild Berries (Gift of the Wild)
  [17026] = { class = "DRUID", spell = 21850 }, -- Wild Thornroot (Gift of the Wild, rank 2)
  [17034] = { class = "DRUID", spell = 20484 }, -- Maple Seed (Rebirth)
  [17035] = { class = "DRUID", spell = 20739 }, -- Stranglethorn Seed (Rebirth, rank 2)
  [17036] = { class = "DRUID", spell = 20742 }, -- Ashwood Seed (Rebirth, rank 3)
  [17037] = { class = "DRUID", spell = 20747 }, -- Hornbeam Seed (Rebirth, rank 4)
  [17038] = { class = "DRUID", spell = 20748 }, -- Ironwood Seed (Rebirth, rank 5)
  [5140] = { class = "ROGUE", spell = 1856 }, -- Flash Powder (Vanish)
  [5565] = { class = "WARLOCK", spell = 1122 }, -- Infernal Stone (Inferno)
  [16583] = { class = "WARLOCK", spell = 18540 }, -- Demonic Figurine (Ritual of Doom)
}

local function S() return ns.settings and ns.settings.gps or {} end
local function Secret(v) return ns.IsSecret ~= nil and ns.IsSecret(v) end
local function Safe(fn, ...)
  if type(fn) ~= "function" then return nil end
  local ok, a, b, c, d = pcall(fn, ...)
  if not ok or Secret(a) then return nil end
  return a, b, c, d
end
local function InCombat() return (ns.inCombat or (InCombatLockdown and InCombatLockdown())) and true or false end

---------------------------------------------------------------------------------------------------------- the list
-- The character's list: { { id = item, want = n }, ... } (made the first time). One table for the session (item 248,
-- Kooki3z 2026-12-09: the window showed two rows while Route to Vendors said "your list is empty" and Clear List did
-- nothing): while the game can't name the character (ns.PlayerName nil, a loading screen), ns.CharDB is a stand-in
-- record with no list, so the list last had stays the one; and it's only ever emptied in place (Sh.Clear), never
-- swapped for another table, so the window, the route and the reminder all read the same one.
function Sh.List()
  local named = ns.PlayerName and ns.PlayerName()
  if not named and Sh.listT then return Sh.listT end
  local c = ns.CharDB and ns.CharDB()
  if not c then return Sh.listT or {} end
  if type(c.shopList) ~= "table" then c.shopList = {} end
  if named then Sh.listT = c.shopList end
  return c.shopList
end
function Sh.Key(e)
  if e and e.best then return "b:" .. e.best end -- (Highest for my level's: its kind, ShoppingBest.lua)
  return e and e.id and ("i:" .. e.id) or nil
end
function Sh.Find(key)
  for i, e in ipairs(Sh.List()) do
    if Sh.Key(e) == key then return e, i end
  end
  return nil
end
-- A changed list: what shows it shown again.
Sh.version = 0
function Sh.Changed()
  Sh.version = Sh.version + 1
  Sh.townNote = nil -- ("Nothing on your list is sold in ...": said again only by the next Route to Vendors)
  if Sh.RefreshPage then Sh.RefreshPage() end
  if ns.GPS and ns.GPS.RefreshQuick then ns.GPS.RefreshQuick() end
end
local function Clamp(n)
  n = math.floor(tonumber(n) or 0)
  return math.max(1, math.min(Sh.WANT_MAX, n))
end
-- How many a new item starts with: a stack of the class's reagents' size is too many, ammo by the quiver.
function Sh.DefaultWant(id)
  if Sh.CLASS_REAGENTS[id] then return 10 end
  return Sh.DEFAULT_WANT
end
-- The steps - and + take (Shift: ten of them).
function Sh.Step(e)
  if Sh.BestStep and e and e.best then return Sh.BestStep(e) end
  if e and e.id and Sh.CLASS_REAGENTS[e.id] then return 1 end
  return 5
end
-- Add item `id` (amount `want`, else its default). False and why: already there, the list full, no such item.
function Sh.Add(id, want)
  id = tonumber(id)
  if not id then return false, "none" end
  local key = "i:" .. id
  if Sh.Find(key) then return false, "have" end
  local list = Sh.List()
  if #list >= Sh.MAX then return false, "full" end
  list[#list + 1] = { id = id, want = Clamp(want or Sh.DefaultWant(id)) }
  Sh.Changed()
  return true
end
function Sh.Remove(key)
  local _, i = Sh.Find(key)
  if not i then return false end
  table.remove(Sh.List(), i)
  Sh.Changed()
  return true
end
function Sh.SetWant(key, n)
  local e = Sh.Find(key)
  if not e then return false end
  e.want = Clamp(n)
  Sh.Changed()
  return true
end
-- Every row off, the Highest for my level ones too (in place: Sh.List).
function Sh.Clear()
  local list = Sh.List()
  for i = #list, 1, -1 do list[i] = nil end
  Sh.Changed()
end
-- The window's Clear List: asked first (item 248).
function Sh.ClearAsk()
  if #Sh.List() == 0 then return false end
  if not ns.Ask then Sh.Clear() return true end
  ns.Ask("AzerothGPSShopClear", L["Clear your shopping list?"], L["Clear List"], L["Cancel"], function() Sh.Clear() end)
  return true
end

---------------------------------------------------------------------------------------------------------- counting
-- How many of item `id` the character has: the bags, and the bank too with gps.shopBank (GetItemCount's own; 0 when
-- the client can't say).
function Sh.Count(id)
  local get = (C_Item and C_Item.GetItemCount) or GetItemCount
  if not (get and id) then return 0 end
  local n = Safe(get, id, S().shopBank == true)
  return type(n) == "number" and n or 0
end
-- The item ids entry `e` is bought as (more than one: Highest for my level's, ShoppingBest.lua).
function Sh.ItemsOf(e)
  if Sh.BestItems and e and e.best then return Sh.BestItems(e) end
  return e and e.id and { e.id } or {}
end
function Sh.Have(e)
  if Sh.BestHave and e and e.best then return Sh.BestHave(e) end
  return e and e.id and Sh.Count(e.id) or 0
end

-- The player's class file ("MAGE").
function Sh.Class()
  return UnitClass and Safe(function() return select(2, UnitClass("player")) end) or nil
end
-- The character's level: the game's, else the last one read (a value it won't give: not 1, item 248). PLAYER_LEVEL_UP's
-- own level counts till the game's catches up (UnitLevel still says the old one in that event: a GM's 1 to 60 left
-- the list's food and water at level 1's).
function Sh.Level()
  local v = Safe(UnitLevel, "player")
  if type(v) == "number" and v > 0 then Sh.lastLevel = v end
  v = Sh.lastLevel or 1
  if Sh.upLevel and Sh.upLevel > v then return Sh.upLevel end
  Sh.upLevel = nil
  return v
end
-- PLAYER_LEVEL_UP (`level`: the new one): the rows shown again now and a moment later, once the game's level is new too.
function Sh.LevelUp(level)
  level = tonumber(level)
  if level and level > 0 then Sh.upLevel = level end
  Sh.Changed()
  if C_Timer and C_Timer.After then C_Timer.After(1, Sh.Changed) end
end
-- Whether reagent `id` is one of class `class`'s.
function Sh.ReagentFor(id, class)
  local r = Sh.CLASS_REAGENTS[id]
  if not r then return false end
  if type(r.class) == "table" then
    for _, c in ipairs(r.class) do if c == class then return true end end
    return false
  end
  return r.class == class
end
-- Whether item `id` is a class reagent the character doesn't need now: Reagent Economy covers its spell (the skill,
-- Reagents.lua), or the game says the spell is usable with none in the bags.
function Sh.Waived(id)
  local r = id and Sh.CLASS_REAGENTS[id]
  local R = ns.Reagents
  if not (r and R) then return false end
  if r.skill and R.SkillKnown and R.SkillKnown() then return true end
  return R.Waived ~= nil and R.Waived(r.spell, id) or false
end
-- What's still to buy of entry `e` (0: enough, or not needed).
function Sh.Need(e)
  if not e then return 0 end
  if e.id and Sh.Waived(e.id) then return 0 end
  return math.max(0, (e.want or 0) - Sh.Have(e))
end
-- The list's rows still short: { { e, key, need, items }, ... } in the list's order.
function Sh.Needs()
  local out = {}
  for _, e in ipairs(Sh.List()) do
    local n = Sh.Need(e)
    if n > 0 then out[#out + 1] = { e = e, key = Sh.Key(e), need = n, items = Sh.ItemsOf(e) } end
  end
  return out
end

---------------------------------------------------------------------------------------------------------- names
-- Item `id`'s name in the game's language (ns.ItemName), the shipped English one else; one only learned in game (a
-- vendor's stock): the client's.
function Sh.ItemName(id)
  local en = Sh.EnglishNames()[id]
  local shown = ns.ItemName and ns.ItemName(id, en) or en
  if shown then return shown end
  local get = (C_Item and C_Item.GetItemNameByID) or GetItemInfo
  local n = get and Safe(get, id)
  return type(n) == "string" and n ~= "" and n or ("item:" .. tostring(id))
end
-- The shipped items' English names by id (Layers.VendorItems), made once.
function Sh.EnglishNames()
  local Lay = ns.Layers
  local items = Lay and Lay.VendorItems and Lay.VendorItems()
  if Sh.namesFrom == items and Sh.names then return Sh.names end
  local t = {}
  for id, it in pairs(items or {}) do t[id] = it.name end
  Sh.namesFrom, Sh.names = items, t
  return t
end
function Sh.Icon(id)
  local get = (C_Item and C_Item.GetItemIconByID) or GetItemIcon
  local icon = get and Safe(get, id)
  return icon or Sh.QUESTION
end
function Sh.Label(e)
  if Sh.BestLabel and e and e.best then return Sh.BestLabel(e) end
  return e and e.id and Sh.ItemName(e.id) or "?"
end

---------------------------------------------------------------------------------------------------------- sellers
-- Whether a seller (G.VendorIndex's key: a shipped NPC's id, else "r<id>", one talked to) is one the player can buy
-- from: the player's faction's or neutral. Its shipped record, or the one talked to.
function Sh.Seller(key)
  local Lay = ns.Layers
  if type(key) == "number" then
    local _, byId = Lay.ShippedNpcs()
    return byId[key], nil
  end
  local id = tonumber(tostring(key):match("^r(%d+)$") or "")
  local rec = id and ns.db and ns.db.npcs and ns.db.npcs[id]
  return nil, rec, id
end
function Sh.SellerOk(key)
  local fac = ns.Nav and ns.Nav.Faction and ns.Nav.Faction() or false
  local n, rec = Sh.Seller(key)
  if n then return n.side == "B" or not fac or n.side == fac end
  if rec then
    local f = rec.faction
    if not f or f == "Neutral" or not fac then return true end
    return (f == "Alliance" and "A" or f == "Horde" and "H" or nil) == fac
  end
  return false
end
-- Whether any seller the player can buy from sells item `id`.
function Sh.Buyable(id)
  local idx = ns.GPS and ns.GPS.VendorIndex and ns.GPS.VendorIndex()
  for _, key in ipairs(idx and idx.sellers[id] or {}) do
    if Sh.SellerOk(key) then return true end
  end
  return false
end

---------------------------------------------------------------------------------------------------------- search
-- The items a vendor the player can buy from sells whose name has `q` in it (either language), shorter names first:
-- { { id, name }, ... }, at most `max` (Sh.SEARCH_MAX).
function Sh.SearchItems(q, max)
  max = max or Sh.SEARCH_MAX
  local G = ns.GPS
  local idx = G and G.VendorIndex and G.VendorIndex()
  if not (idx and q) then return {} end
  q = G.SearchLower(tostring(q)):gsub("^ +", ""):gsub(" +$", "")
  if #q < Sh.SEARCH_MIN then return {} end
  local out = {}
  for _, it in ipairs(idx.items) do
    local hit = false
    for _, l in ipairs(it.lowers) do
      if l:find(q, 1, true) then hit = true break end
    end
    if hit and Sh.Buyable(it.id) then
      out[#out + 1] = { id = it.id, name = it.name }
      if #out >= max then break end
    end
  end
  return out
end
-- The suggestions: the class's reagents a vendor near enough sells and the character still needs (Reagent Economy's
-- left out), not on the list yet; then Highest for my level's kinds (ShoppingBest.lua). { { id | best, label }, ... }.
function Sh.Suggestions()
  local out, class = {}, Sh.Class()
  if Sh.BestSuggestions then
    for _, s in ipairs(Sh.BestSuggestions()) do out[#out + 1] = s end
  end
  local ids = {}
  for id in pairs(Sh.CLASS_REAGENTS) do
    if Sh.ReagentFor(id, class) and not Sh.Find("i:" .. id) and not Sh.Waived(id) and Sh.Buyable(id) then
      ids[#ids + 1] = id
    end
  end
  table.sort(ids)
  for _, id in ipairs(ids) do out[#out + 1] = { id = id, label = Sh.ItemName(id) } end
  return out
end

---------------------------------------------------------------------------------------------------------- in town
-- Whether (x, y) on level `cont` is in a town: a capital (its city grid, or an underground city's level), a town of the
-- player's own faction (its guards: Nav.OwnTowns), or a town the building grid has; or the game says the player rests
-- (an inn, a city; not with `noRest`: a stop's spot, not the player's).
function Sh.InTownAt(cont, x, y, noRest)
  if not noRest and Safe(IsResting) then return true end
  if not (cont and x and y) then return false end
  local l = ns.CityLevels and ns.CityLevels[cont]
  if l and not l.instance then return true end
  local Geo, N = ns.Geo, ns.Nav
  local base = Geo and Geo.Base and Geo.Base(cont) or cont
  if N and N.InCapital and N.InCapital(base, x, y) then return true end
  if N and N.OwnTowns and N.OwnTowns(base, x, y) then return true end
  local BG = ns.BuildingGrid
  if BG and BG.InTown and BG.InTown(base, x, y) then return true end
  return false
end
Sh.inTown = false
function Sh.InTown() return Sh.inTown end
-- The button's `when`: in town, with the option on.
function Sh.ButtonShown()
  -- (and while its vendors' stops are in the route, to take them off again: ShoppingRoute.lua)
  return S().shopButton ~= false and (Sh.inTown == true or (Sh.RouteOn ~= nil and Sh.RouteOn()))
end
-- Looked at every TOWN_EVERY s (not in combat, not on a flight): the button shown or hidden as it changes.
function Sh.Tick()
  if InCombat() or Safe(UnitOnTaxi, "player") then return end
  local Geo = ns.Geo
  local px, py, cont
  if Geo and Geo.PlayerWorld then px, py, cont = Geo.PlayerWorld() end
  local lvl = cont and ns.Nav and ns.Nav.PlayerLevel and ns.Nav.PlayerLevel(cont) or cont
  local on = Sh.InTownAt(lvl, px, py) and true or false
  if on ~= Sh.inTown then
    Sh.inTown = on
    if ns.GPS and ns.GPS.RefreshQuick then ns.GPS.RefreshQuick() end
  end
end

---------------------------------------------------------------------------------------------------------- the button
-- The button clicked: the list's page in Options (the route made from it: ShoppingRoute.lua's Sh.ButtonClick).
function Sh.OpenList()
  if ns.GPS and ns.GPS.mapMenu then ns.GPS.mapMenu:Hide() end
  Sh.ShowWindow()
end
-- (Shift-click: the list's window, Kooki3z 2026-12-08; the controller's Select on it the same, Pad.MenuRun)
function Sh.ButtonClick()
  if IsShiftKeyDown and IsShiftKeyDown() then return Sh.ShowWindow() end
  if Sh.RouteClick then return Sh.RouteClick() end
  Sh.OpenList()
end
function Sh.ButtonTip()
  -- (its action line in the tooltips' action blue, item 260; "Right-click: its settings" under it, G.AddRightClickTip)
  return L["Routes to the vendors for what's missing from your shopping list: food, water, ammo, reagents and anything else you keep stocked. Shown in town."] .. "\n" .. ns.TipActionText(L["Shift-click: edit your list"])
end

---------------------------------------------------------------------------------------------------------- the page
-- Options' "Shopping list" page (Options.lua builds it with its own helpers, `ui`): the settings, the list, then
-- what to add. The rows are made once (Sh.MAX, SEARCH_MAX) and shown as the list has them.
Sh.ROW_H, Sh.RESULT_H = 34, 22 -- (a row: room for its red line under the name, item 250)
local function Tip(w, title, line)
  w:HookScript("OnEnter", function(self)
    GameTooltip:SetOwner(self, "ANCHOR_RIGHT")
    GameTooltip:SetText(title, 1, 1, 1)
    if line then GameTooltip:AddLine(line, nil, nil, nil, true) end
    GameTooltip:Show()
  end)
  w:HookScript("OnLeave", GameTooltip_Hide)
end
-- A small button with a word or a sign on it, in the setup's gold-outline look when there is one.
function Sh.SmallButton(parent, text, w, onClick)
  local b = CreateFrame("Button", nil, parent)
  b:SetSize(w, 20)
  local fs = b:CreateFontString(nil, "ARTWORK", "GameFontNormalSmall")
  fs:SetPoint("CENTER")
  fs:SetText(text)
  if b.SetFontString then b:SetFontString(fs) end
  if not b.GetFontString or b:GetFontString() == nil then b.GetFontString = function() return fs end end
  b.agpsText = fs
  b:SetScript("OnClick", onClick)
  local Set = ns.Setup
  if Set and Set.SkinGold then Set.SkinGold(b) end
  return b
end
function Sh.GoldButton(parent, text, onClick, primary)
  local Set = ns.Setup
  if Set and Set.GoldButton then return Set.GoldButton(parent, text, onClick, primary) end
  local b = CreateFrame("Button", nil, parent, "UIPanelButtonTemplate")
  b:SetSize(140, 22)
  b:SetText(text)
  b:SetScript("OnClick", onClick)
  function b.Label(self, t) self:SetText(t) end
  return b
end
-- Said in chat when an add didn't go in.
function Sh.SayAdd(ok, why, name)
  if ok then
    ns.Print(Format(L["Shopping List: added %s."], name or "?"))
  elseif why == "have" then
    ns.Print(Format(L["Shopping List: %s is on your list already."], name or "?"))
  elseif why == "full" then
    ns.Print(Format(L["Shopping List: your list is full (%d items)."], Sh.MAX))
  end
end
function Sh.AddSuggestion(s)
  local ok, why
  if s.best and Sh.AddBest then ok, why = Sh.AddBest(s.best) else ok, why = Sh.Add(s.id) end
  Sh.SayAdd(ok, why, s.label)
end

function Sh.BuildOptions(ui)
  local page, place, header, note, check = ui.page, ui.place, ui.header, ui.note, ui.check
  local W = (ui.width or 560) - 40
  local P = { ui = ui }
  Sh.ui = P
  header(L["Shopping list"], L["Items you keep stocked, each with how many you want. The Shopping List button (in town) routes you to the vendors for what's missing."])
  ui.Key("shopButton")
  check(L["Show the Shopping List button in town"], L["The button shows on the map menu's bar while you're in a town or city, and goes again as you leave. Where it sits: Options > Keys and buttons."],
    function() return S().shopButton ~= false end,
    function(v)
      S().shopButton = v
      if ns.GPS and ns.GPS.RefreshQuick then ns.GPS.RefreshQuick() end
    end)
  ui.Key("shopBank")
  check(L["Count items in your bank"], L["What's in your bank counts toward each amount too, as well as your bags."],
    function() return S().shopBank == true end,
    function(v)
      S().shopBank = v
      Sh.Changed()
    end)
  if Sh.BuildOptionsMore then Sh.BuildOptionsMore(ui, P) end -- (the route's, auto buy's and the reminder's settings)

  -- the list: how many on it, and Edit List for the window that edits it (Kooki3z 2026-12-08, of the list made on
  -- this page: "nowhere to actually manage items"; its 20 rows' room left the search two screens down)
  -- (in the section, after its settings: Options > Routing > Shopping list)
  local bar = CreateFrame("Frame", nil, page)
  bar:SetSize(W, 26)
  local edit = Sh.GoldButton(bar, L["Edit List"], function() Sh.ShowWindow() end, true)
  edit:SetPoint("LEFT", 0, 0)
  Tip(edit, L["Edit List"], L["Opens your shopping list: add, remove and set how many of each. Also: Shift-click the Shopping List button, or /agps shop."])
  bar.label = edit -- (what Options' search reads: its `place`)
  local count = bar:CreateFontString(nil, "ARTWORK", "GameFontHighlightSmall")
  count:SetPoint("LEFT", edit, "RIGHT", 10, 0)
  place(bar, 30, 4)
  Sh.optEdit, Sh.optCount = edit, count
  ui.controls[#ui.controls + 1] = function() Sh.RefreshOptCount() end
end
function Sh.RefreshOptCount()
  local c = Sh.optCount
  if not c then return end
  local n = #Sh.List()
  c:SetText(n == 0 and L["Your list is empty."] or Format(L["Items on your list: %d"], n))
end

---------------------------------------------------------------------------------------------------------- the window
-- The Shopping List window (Kooki3z 2026-12-08: "a popup like the herb list", Layers.lua's Find Herbs and Ore): ns.Window
-- with the corner logo; the list's rows (Sh.WIN_ROWS at a time, the mouse wheel for more), Clear List and Route to
-- Vendors, the suggestions, then the search over what vendors sell. Opened by Options' Edit List, the Shopping List
-- button's Shift-click (the controller's Select, Pad.MenuRun) and its right-click flyout, and /agps shop. The
-- controller's D-pad and keyboard as the finder's (PadKeys.lua): up and down the results, left and right the buttons.
Sh.WIN_W, Sh.WIN_ROWS, Sh.WIN_RESULTS = 440, 8, 6
function Sh.ToggleWindow()
  local f = Sh.window
  if f and f:IsShown() then f:Hide() return f end
  return Sh.ShowWindow()
end
function Sh.ShowWindow()
  if ns.GPS and ns.GPS.CloseMenuFlyout then ns.GPS.CloseMenuFlyout() end
  local f = Sh.window or Sh.BuildWindow()
  if not f:IsShown() then
    f:ClearAllPoints()
    f:SetPoint("CENTER", Sh.WindowAnchor(), "CENTER", 0, 0) -- (clamped to the screen: ns.Window)
  end
  f:Show()
  Sh.RefreshPage()
  return f
end
-- Centered on the map it's opened from (Kooki3z 2026-12-08): the GPS map, the game's world map in world-map mode, else
-- the screen (from Options, or /agps shop with no map up). Not the minimap square (item 243: it went to the screen's
-- corner, cut off, as the map closed): ns.MapHost. Opened from the map, it closes with it (ns.MAP_POPUPS).
function Sh.WindowAnchor()
  return ns.MapHost() or UIParent
end
function Sh.BuildWindow()
  local W = Sh.WIN_W
  local f = ns.Window("AzerothGPSShoppingList", W, 10, L["Shopping List"], "FULLSCREEN_DIALOG")
  Sh.window = f
  local y = f.top - 6
  local function place(w, h, indent)
    w:SetPoint("TOPLEFT", 14 + (indent or 0), y)
    y = y - h
  end
  local function header(text)
    y = y - 4
    local fs = f:CreateFontString(nil, "ARTWORK", "GameFontNormal")
    fs:SetText(text)
    place(fs, 18)
  end
  Sh.BuildEditor(f, W - 28, place, header)
  f:SetHeight(-y + 14)
  f.PadClose = function() f.box:ClearFocus() f:Hide() end
  f:SetScript("OnShow", function()
    ns.LiftPopup(f)
    Sh.RefreshPage()
  end)
  f:SetScript("OnHide", function() if f.box then f.box:ClearFocus() end end)
  return f
end

-- The editor in frame `f` (the window), `W` wide: `place(w, h, indent)` sets each part under the one before.
function Sh.BuildEditor(f, W, place, header)
  local P = { offset = 0 }
  Sh.ui = P
  header(L["Your list"])
  local host = CreateFrame("Frame", nil, f)
  host:SetSize(W, Sh.WIN_ROWS * Sh.ROW_H + 4)
  P.rows = {}
  for i = 1, Sh.WIN_ROWS do
    local row = CreateFrame("Frame", nil, host)
    row:SetSize(W, Sh.ROW_H)
    row:SetPoint("TOPLEFT", 0, -(i - 1) * Sh.ROW_H)
    row.icon = row:CreateTexture(nil, "ARTWORK")
    row.icon:SetSize(18, 18)
    row.icon:SetPoint("LEFT", 4, 0)
    row.name = row:CreateFontString(nil, "ARTWORK", "GameFontHighlightSmall")
    row.name:SetPoint("LEFT", 28, 0)
    row.name:SetWidth(W - 210)
    row.name:SetJustifyH("LEFT")
    row.name:SetWordWrap(false)
    row.count = row:CreateFontString(nil, "ARTWORK", "GameFontHighlightSmall")
    row.count:SetPoint("RIGHT", row, "RIGHT", -98, 0)
    row.count:SetWidth(84)
    row.count:SetJustifyH("RIGHT")
    local function Change(sign)
      local e = Sh.Find(row.key)
      if not e then return end
      local step = Sh.Step(e) * ((IsShiftKeyDown and IsShiftKeyDown()) and 10 or 1)
      Sh.SetWant(row.key, (e.want or 0) + sign * step)
    end
    row.minus = Sh.SmallButton(row, "-", 22, function() Change(-1) end)
    row.minus:SetPoint("RIGHT", row, "RIGHT", -68, 0)
    Tip(row.minus, L["Fewer"], L["Lowers the amount you want (Shift: by more)."])
    row.plus = Sh.SmallButton(row, "+", 22, function() Change(1) end)
    row.plus:SetPoint("LEFT", row.minus, "RIGHT", 4, 0)
    Tip(row.plus, L["More"], L["Raises the amount you want (Shift: by more)."])
    row.remove = CreateFrame("Button", nil, row)
    row.remove:SetSize(20, 20)
    row.remove:SetPoint("LEFT", row.plus, "RIGHT", 6, 0)
    row.remove:SetNormalTexture("Interface\\Buttons\\UI-GroupLoot-Pass-Up")
    row.remove:SetPushedTexture("Interface\\Buttons\\UI-GroupLoot-Pass-Down")
    row.remove:SetHighlightTexture("Interface\\Buttons\\UI-GroupLoot-Pass-Highlight", "ADD")
    row.remove:SetScript("OnClick", function() if row.key then Sh.Remove(row.key) end end)
    Tip(row.remove, L["Remove"], L["Takes it off your shopping list."])
    -- (sold only elsewhere: a red line under the name, clicked: Route There, ShoppingRoute.lua's Sh.ElsewhereText)
    row.notice = CreateFrame("Button", nil, row)
    row.notice:SetSize(W - 210, 14)
    row.notice:SetPoint("LEFT", 28, -8)
    row.notice.text = row.notice:CreateFontString(nil, "ARTWORK", "GameFontNormalSmall")
    row.notice.text:SetAllPoints()
    row.notice.text:SetJustifyH("LEFT")
    row.notice.text:SetWordWrap(false)
    row.notice.text:SetTextColor(1, 0.3, 0.3)
    row.notice:SetScript("OnClick", function() if row.key and Sh.RouteThere then Sh.RouteThere(row.key) end end)
    Tip(row.notice, L["Route There"], L["Routes to this vendor as a trip of its own."])
    row.notice:Hide()
    row:EnableMouse(true)
    row:SetScript("OnEnter", function(self)
      local e = Sh.Find(self.key)
      if not e then return end
      GameTooltip:SetOwner(self, "ANCHOR_RIGHT")
      local id = Sh.ItemsOf(e)[1]
      if id and GameTooltip.SetItemByID then
        pcall(GameTooltip.SetItemByID, GameTooltip, id)
      else
        GameTooltip:SetText(Sh.Label(e), 1, 1, 1)
      end
      if e.id and Sh.Waived(e.id) then
        GameTooltip:AddLine(L["Not needed: Reagent Economy covers it."], 0.6, 0.9, 0.6, true)
      end
      GameTooltip:Show()
    end)
    row:SetScript("OnLeave", GameTooltip_Hide)
    row:Hide()
    P.rows[i] = row
  end
  -- (more than Sh.WIN_ROWS: the mouse wheel moves through them)
  host:EnableMouseWheel(true)
  host:SetScript("OnMouseWheel", function(_, d)
    P.offset = P.offset - (d or 0)
    Sh.RefreshPage()
  end)
  P.empty = host:CreateFontString(nil, "ARTWORK", "GameFontDisableSmall")
  P.empty:SetPoint("TOPLEFT", 4, -4)
  P.empty:SetText(L["Your list is empty: add items below."])
  P.more = host:CreateFontString(nil, "ARTWORK", "GameFontDisableSmall")
  P.more:SetPoint("BOTTOMRIGHT", host, "BOTTOMRIGHT", -4, -8)
  place(host, Sh.WIN_ROWS * Sh.ROW_H + 10)
  P.host = host
  -- (Clear List and Route to Vendors, ShoppingRoute.lua's)
  local bar = CreateFrame("Frame", nil, f)
  bar:SetSize(W, 26)
  P.clear = Sh.GoldButton(bar, L["Clear List"], function() Sh.ClearAsk() end)
  P.clear:SetPoint("LEFT", 0, 0)
  Tip(P.clear, L["Clear List"], L["Takes every item off your shopping list."])
  if Sh.BuildRouteButton then Sh.BuildRouteButton(bar, P) end
  place(bar, 30)

  -- adding
  header(L["Add items"])
  local sug = CreateFrame("Frame", nil, f)
  sug:SetSize(W, 52)
  P.sug, P.sugButtons = sug, {}
  P.sugLine = { CreateFrame("Frame", nil, sug), CreateFrame("Frame", nil, sug) }
  for i, ln in ipairs(P.sugLine) do
    ln:SetSize(W, 24)
    ln:SetPoint("TOPLEFT", 0, -(i - 1) * 26)
  end
  P.sugNone = sug:CreateFontString(nil, "ARTWORK", "GameFontDisableSmall")
  P.sugNone:SetPoint("TOPLEFT", 4, -4)
  P.sugNone:SetText(L["Nothing to suggest: search below."])
  place(sug, 56)
  local label = f:CreateFontString(nil, "ARTWORK", "GameFontNormalSmall")
  label:SetText(L["Search items vendors sell"])
  place(label, 16)
  local box = CreateFrame("EditBox", nil, f, "InputBoxTemplate")
  box:SetSize(math.min(260, W - 20), 20)
  box:SetAutoFocus(false)
  box:SetMaxLetters(40)
  place(box, 26, 6)
  P.box, f.box = box, box
  local res = CreateFrame("Frame", nil, f)
  res:SetSize(W, Sh.WIN_RESULTS * Sh.RESULT_H + 4)
  P.results = {}
  for i = 1, Sh.WIN_RESULTS do
    local b = CreateFrame("Button", nil, res)
    b:SetSize(W - 8, Sh.RESULT_H - 2)
    b:SetPoint("TOPLEFT", 0, -(i - 1) * Sh.RESULT_H)
    b.icon = b:CreateTexture(nil, "ARTWORK")
    b.icon:SetSize(16, 16)
    b.icon:SetPoint("LEFT", 4, 0)
    b.text = b:CreateFontString(nil, "ARTWORK", "GameFontHighlightSmall")
    b.text:SetPoint("LEFT", 26, 0)
    b.text:SetPoint("RIGHT", -60, 0)
    b.text:SetJustifyH("LEFT")
    b.text:SetWordWrap(false)
    b.add = b:CreateFontString(nil, "ARTWORK", "GameFontNormalSmall")
    b.add:SetPoint("RIGHT", -6, 0)
    b.add:SetText(L["Add"])
    local hl = b:CreateTexture(nil, "HIGHLIGHT")
    hl:SetAllPoints()
    hl:SetColorTexture(1, 0.82, 0, 0.12)
    b.sel = b:CreateTexture(nil, "BACKGROUND")
    b.sel:SetAllPoints()
    b.sel:SetColorTexture(1, 0.82, 0, 0.18)
    b.sel:Hide()
    b:SetScript("OnClick", function(self)
      if not self.id then return end
      local ok, why = Sh.Add(self.id)
      Sh.SayAdd(ok, why, self.label)
    end)
    b:SetScript("OnEnter", function(self)
      if not self.id then return end
      GameTooltip:SetOwner(self, "ANCHOR_RIGHT")
      if GameTooltip.SetItemByID then pcall(GameTooltip.SetItemByID, GameTooltip, self.id) end
      GameTooltip:Show()
    end)
    b:SetScript("OnLeave", GameTooltip_Hide)
    b:Hide()
    P.results[i] = b
  end
  P.noMatch = res:CreateFontString(nil, "ARTWORK", "GameFontDisableSmall")
  P.noMatch:SetPoint("TOPLEFT", 4, -4)
  P.noMatch:SetText(L["No items match."])
  P.noMatch:Hide()
  place(res, Sh.WIN_RESULTS * Sh.RESULT_H + 4)

  -- the keyboard and the controller (PadKeys.lua's target): up and down the results, Enter the highlighted one
  local function Shown()
    local n = 0
    for _, b in ipairs(P.results) do if b:IsShown() and b.id then n = n + 1 end end
    return n
  end
  function f.PadCount() return Shown() end
  function f.PadHighlight(i)
    if i and (i < 1 or i > Shown()) then i = nil end
    f.sel = i
    for k, b in ipairs(P.results) do b.sel:SetShown(f.sel == k) end
  end
  function f.PadArrow(key)
    local n = Shown()
    if n == 0 or (key ~= "UP" and key ~= "DOWN") then return false end
    local i = f.sel
    if key == "DOWN" then i = i and math.min(n, i + 1) or 1
    elseif i then i = math.max(1, i - 1) end
    f.PadHighlight(i)
    return true
  end
  function f.PadEnterList() if Shown() > 0 then f.PadHighlight(Shown()) end end
  function f.PadPick()
    local b = P.results[f.sel or 1]
    if b and b:IsShown() and b.id then b:GetScript("OnClick")(b, "LeftButton") end
  end
  function f.PadSetText(text)
    box:SetText(text)
    Sh.RefreshResults()
    if box.SetCursorPosition then box:SetCursorPosition(#text) end
  end
  -- (left and right: the suggestions, Clear List, Route to Vendors, then each row's -, + and X)
  function f.PadButtons()
    local out = {}
    for _, b in ipairs(P.sugButtons) do out[#out + 1] = b end
    out[#out + 1] = P.clear
    if P.route then out[#out + 1] = P.route end
    for _, r in ipairs(P.rows) do
      out[#out + 1] = r.minus
      out[#out + 1] = r.plus
      out[#out + 1] = r.remove
    end
    return out
  end
  if box.SetAltArrowKeyMode then box:SetAltArrowKeyMode(false) end
  box:SetScript("OnArrowPressed", function(_, key) f.PadArrow(key) end)
  box:SetScript("OnEscapePressed", function(self) self:ClearFocus() end)
  box:SetScript("OnEnterPressed", function(self)
    f.PadPick()
    self:ClearFocus()
  end)
  box:SetScript("OnTextChanged", function()
    f.sel = nil
    Sh.RefreshResults()
  end)
  return P
end

-- The search's results for the box's text.
function Sh.RefreshResults()
  local P = Sh.ui
  if not (P and P.box) then return end
  local text = P.box:GetText() or ""
  local list = Sh.SearchItems(text)
  for i, b in ipairs(P.results) do
    local r = list[i]
    b.id = r and r.id or nil
    if r then
      b.label = ns.ItemName and ns.ItemName(r.id, r.name) or r.name
      b.text:SetText(b.label)
      ns.SetIcon(b.icon, Sh.Icon(r.id), Sh.QUESTION)
      local have = Sh.Find("i:" .. r.id) ~= nil
      b.add:SetText(have and L["On your list"] or L["Add"])
      b:Show()
    else
      b:Hide()
    end
    if b.sel then b.sel:SetShown(Sh.window ~= nil and Sh.window.sel == i and b.id ~= nil) end
  end
  P.noMatch:SetShown(#list == 0 and #(text:gsub("^ +", "")) >= Sh.SEARCH_MIN)
end

-- The page's rows as the list and the bags have them now.
function Sh.RefreshPage()
  Sh.RefreshOptCount()
  local P = Sh.ui
  if not (P and P.rows) then return end
  if Sh.RefreshElsewhere and P.host and P.host:IsVisible() then Sh.RefreshElsewhere() end
  local list = Sh.List()
  P.offset = math.max(0, math.min(P.offset or 0, #list - #P.rows))
  for i, row in ipairs(P.rows) do
    local e = list[P.offset + i]
    row.key = e and Sh.Key(e) or nil
    if e then
      local id = Sh.ItemsOf(e)[1]
      ns.SetIcon(row.icon, id and Sh.Icon(id) or Sh.QUESTION, Sh.QUESTION)
      local waived = e.id and Sh.Waived(e.id)
      row.name:SetText(waived and ("|cff808080" .. Sh.Label(e) .. "|r") or Sh.Label(e))
      local have = Sh.Have(e)
      if waived then
        row.count:SetText("|cff80c080" .. L["Not needed"] .. "|r")
      else
        local c = have >= (e.want or 0) and "|cff40ff40" or "|cffffd100"
        row.count:SetText(c .. string.format("%d / %d", have, e.want or 0) .. "|r")
      end
      local note = Sh.ElsewhereText and Sh.ElsewhereText(row.key) or nil
      row.notice.text:SetText(note or "")
      row.notice:SetShown(note ~= nil)
      row.name:ClearAllPoints()
      row.name:SetPoint("LEFT", 28, note and 7 or 0)
      row:Show()
    else
      row:Hide()
    end
  end
  P.empty:SetShown(#list == 0)
  local below = #list - P.offset - #P.rows
  P.more:SetText(Sh.townNote or (below > 0 and Format(L["%d more: scroll the list"], below)) or "")
  P.clear:SetEnabled(#list > 0)
  if P.RefreshRoute then P.RefreshRoute() end
  -- the suggestions: gold buttons, as many as fit on two lines
  for _, b in ipairs(P.sugButtons) do b:Hide() end
  local sugs = Sh.Suggestions()
  local line, x, n = 1, 0, 0
  local W = P.sug:GetWidth()
  for _, s in ipairs(sugs) do
    n = n + 1
    local b = P.sugButtons[n]
    if not b then
      b = Sh.GoldButton(P.sugLine[1], "", function(self) if self.sug then Sh.AddSuggestion(self.sug) end end)
      P.sugButtons[n] = b
    end
    b.sug = s
    if b.Label then b:Label(s.label) else b:SetText(s.label) end
    local bw = b:GetWidth()
    if x > 0 and x + bw > W then line, x = line + 1, 0 end
    if line > #P.sugLine then b:Hide() break end
    b:SetParent(P.sugLine[line])
    b:ClearAllPoints()
    b:SetPoint("LEFT", P.sugLine[line], "LEFT", x, 0)
    b:Show()
    x = x + bw + 6
  end
  P.sugNone:SetShown(#sugs == 0)
  Sh.RefreshResults()
end

---------------------------------------------------------------------------------------------------------- events
function Sh.Init()
  if Sh.frame or not CreateFrame then return end
  local f = CreateFrame("Frame")
  Sh.frame = f
  for _, ev in ipairs({ "BAG_UPDATE_DELAYED", "PLAYER_LEVEL_UP", "PLAYER_UPDATE_RESTING", "ZONE_CHANGED",
    "ZONE_CHANGED_NEW_AREA", "ZONE_CHANGED_INDOORS" }) do
    pcall(f.RegisterEvent, f, ev)
  end
  if Sh.Events then Sh.Events(f) end
  f:SetScript("OnEvent", function(_, ev, ...)
    if Sh.OnEvent and Sh.OnEvent(ev, ...) then return end
    if ev == "PLAYER_LEVEL_UP" then
      Sh.LevelUp(...)
      if Sh.BagsChanged then Sh.BagsChanged() end
    elseif ev == "BAG_UPDATE_DELAYED" then
      local P = Sh.ui
      if P and P.host and P.host:IsVisible() then Sh.RefreshPage() end
      if Sh.BagsChanged then Sh.BagsChanged() end
    else
      Sh.Tick()
    end
  end)
  if C_Timer and C_Timer.NewTicker then Sh.ticker = C_Timer.NewTicker(Sh.TOWN_EVERY, Sh.Tick) end
  if ns.TimeScript then ns.TimeScript(f, "OnEvent", "events (shopping list)") end
end
