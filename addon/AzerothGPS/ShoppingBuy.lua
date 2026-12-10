-- AzerothGPS: the Shopping list's auto buy and repair (1.4.10, Kooki3z 2026-12-07: "Auto buy option, off by default.
-- It buys the amount still needed ... checks the item off, completes the stop and moves the route on"; "Include a
-- repair gear option").
--
-- Auto buy (gps.shopAutoBuy, off by default) works only in a vendor's window the player opened: addons can't move the
-- character or talk to an NPC. On MERCHANT_SHOW (ShoppingRoute.lua's Sh.OnEvent), for each item the vendor sells whose
-- item id is exactly one the list still needs (a name is never matched), it buys what's still needed, and no more:
-- * whole bundles, the fewest that cover what's needed (item 249, Kooki3z 2026-12-09: reagents come in 20s, 10 needed:
--   one bundle of 20; an item sold 5 at a time, 7 needed: 10);
-- * never an item costing anything but gold (tokens, other items: an extended cost), nor one sold out;
-- * at most gps.shopSpendPct percent (50 by default) of the money on hand when the window opened, repairs counted
--   first: what doesn't fit is said in chat and left;
-- * in calls of at most the item's stack size (GetMerchantItemMaxStack);
-- * each buy said in chat: how many, of what, for how much.
-- The bags then update, the row shows enough, and the vendor's stop is done (Sh.HoldStop): the route moves on.
--
-- Repair (gps.shopRepair, off by default): gear worn down (an item at REPAIR_BELOW or less of its durability) puts a
-- vendor who repairs in the Shopping List's route (one of the vendors picked who repairs, else the nearest who does);
-- with auto buy on, its window repairs everything first (RepairAllItems, own money, never the guild's), within the same
-- spending limit.
local _, ns = ...
local L = ns.L
local Sh = ns.Shopping
if not Sh then return end -- (held for 1.4.11, item 264: ns.FEATURE_SHOPPING off, Shopping.lua)
local Format = string.format

Sh.REPAIR_BELOW = 0.75 -- an item at or under this share of its durability: gear to repair
Sh.SPEND_DEFAULT = 50 -- percent of the money on hand, at most, a vendor's window
Sh.SPEND_RANGE = { 10, 100, 5 }
Sh.SLOTS = 18 -- inventory slots with durability (head to tabard)

local function S() return ns.settings and ns.settings.gps or {} end
local function Secret(v) return ns.IsSecret ~= nil and ns.IsSecret(v) end
local function Num(v) return type(v) == "number" and not Secret(v) and v or nil end
local function Call(fn, ...)
  if type(fn) ~= "function" then return nil end
  local ok, a, b, c, d, e, f, g, h, i, j = pcall(fn, ...)
  if not ok then return nil end
  return a, b, c, d, e, f, g, h, i, j
end

---------------------------------------------------------------------------------------------------------- money
-- Copper as the game shows it ("1g 2s 3c").
function Sh.Money(c)
  c = math.floor(c or 0)
  local s = Call(GetCoinTextureString, c) or Call(GetMoneyString, c)
  if type(s) == "string" and s ~= "" then return s end
  local g, sv, cu = math.floor(c / 10000), math.floor(c / 100) % 100, c % 100
  if g > 0 then return Format("%dg %ds %dc", g, sv, cu) end
  if sv > 0 then return Format("%ds %dc", sv, cu) end
  return Format("%dc", cu)
end
function Sh.SpendPct()
  local v = tonumber(S().shopSpendPct) or Sh.SPEND_DEFAULT
  return math.max(Sh.SPEND_RANGE[1], math.min(Sh.SPEND_RANGE[2], v))
end

---------------------------------------------------------------------------------------------------------- repair
-- Whether the gear wants repairing: an item at REPAIR_BELOW or less of its durability.
function Sh.NeedsRepair()
  for slot = 1, Sh.SLOTS do
    local cur, max = Call(GetInventoryItemDurability, slot)
    cur, max = Num(cur), Num(max)
    if cur and max and max > 0 and cur / max <= Sh.REPAIR_BELOW then return true end
  end
  return false
end
-- Whether the route should take in a vendor who repairs.
function Sh.RepairWanted()
  return S().shopRepair == true and Sh.NeedsRepair()
end
-- The nearest vendor who repairs to (px, py) on level `cont` (shipped, the player's faction or neutral, not in the
-- other faction's towns): its spot (ShoppingRoute.lua's Sh.SellerSpot), or nil.
function Sh.NearestRepair(px, py, cont)
  local Lay = ns.Layers
  if not (Lay and Lay.ShippedNpcs and Lay.NpcOffers) then return nil end
  local best, bd
  for _, n in ipairs(Lay.ShippedNpcs()) do
    if Lay.NpcOffers(n, "r") and Sh.SellerOk(n.id) then
      local s = Sh.SellerSpot(n.id, px, py, cont)
      if s then
        local d = (s.x - px) ^ 2 + (s.y - py) ^ 2
        if (not bd or d < bd) and Sh.SpotOk(s) then best, bd = s, d end
      end
    end
  end
  return best
end
-- Whether vendor `npcId` repairs (shipped data).
function Sh.Repairs(npcId)
  local Lay = ns.Layers
  if type(npcId) ~= "number" or not (Lay and Lay.ShippedNpcs) then return false end
  local _, byId = Lay.ShippedNpcs()
  local n = byId[npcId]
  return n ~= nil and Lay.NpcOffers(n, "r")
end
-- ShoppingRoute.lua's stops, the repair added: on a vendor picked who repairs, else a stop at the nearest who does.
function Sh.AddRepairStop(stops, px, py, cont)
  if not Sh.RepairWanted() then return stops end
  for _, d in ipairs(stops) do
    if Sh.Repairs(d.npcId) then
      d.shop.repair = true
      return stops
    end
  end
  local s = Sh.NearestRepair(px, py, cont)
  if s then
    stops[#stops + 1] = { x = s.x, y = s.y, z = s.z, cont = s.cont, name = s.name, npcId = s.npcId, npcName = s.npcName,
      tex = Sh.ICON, shop = { keys = {}, repair = true } }
  end
  return stops
end

---------------------------------------------------------------------------------------------------------- auto buy
-- The list's items still needed, by item id: { [id] = entry }. Only exact ids (Sh.ItemsOf: the item itself, or the
-- level's own items for Highest for my level).
function Sh.WantedIds()
  local out = {}
  for _, e in ipairs(Sh.List()) do
    if Sh.Need(e) > 0 then
      for _, id in ipairs(Sh.ItemsOf(e)) do
        if out[id] == nil then out[id] = e end
      end
    end
  end
  return out
end
-- Merchant item `i`: price (copper, a bundle), bundle size, how many bundles left (-1: no limit), whether it costs
-- something else too (an extended cost), whether it can be bought.
function Sh.MerchantItem(i)
  local C = C_MerchantFrame
  if C and C.GetItemInfo then
    local info = Call(C.GetItemInfo, i)
    if type(info) == "table" then
      return Num(info.price), Num(info.stackCount) or 1, Num(info.numAvailable) or -1,
        info.hasExtendedCost == true, info.isPurchasable ~= false
    end
  end
  local _, _, price, qty, avail, purchasable, _, ext = Call(GetMerchantItemInfo, i)
  return Num(price), Num(qty) or 1, Num(avail) or -1, ext == true, purchasable ~= false
end
Sh.lastBuy = nil -- (the last window's buys, for the tests: { { id, n, cost } })
-- The vendor's window opened: repair, then buy what the list needs. Nothing with auto buy off.
function Sh.AutoBuy()
  if S().shopAutoBuy ~= true then return false end
  if ns.inCombat or Call(InCombatLockdown) then return false end
  local money = Num(Call(GetMoney))
  if not money then return false end
  local budget = math.floor(money * Sh.SpendPct() / 100)
  local bought = {}
  Sh.lastBuy = bought
  -- repairs first (own money)
  if S().shopRepair == true and Call(CanMerchantRepair) then
    local cost, can = Call(GetRepairAllCost)
    cost = Num(cost)
    if cost and cost > 0 and can then
      if cost <= budget then
        Call(RepairAllItems, false)
        budget = budget - cost
        bought[#bought + 1] = { repair = true, cost = cost }
        ns.Print(Format(L["Shopping List: repaired your gear for %s."], Sh.Money(cost)))
      else
        ns.Print(Format(L["Shopping List: repairs cost %s, over your spending limit (%d%% of your money): not repaired."], Sh.Money(cost), Sh.SpendPct()))
      end
    end
  end
  local wanted = Sh.WantedIds()
  if not next(wanted) then return #bought > 0 end
  local done = {}
  local n = Num(Call(GetMerchantNumItems)) or 0
  for i = 1, n do
    local id = Num(Call(GetMerchantItemID, i))
    local e = id and wanted[id]
    if e and not done[e] then
      local price, bundle, avail, ext, ok = Sh.MerchantItem(i)
      local name = Sh.ItemName(id) or ("item " .. id)
      if price and ok and not ext and avail ~= 0 then
        done[e] = true
        bundle = math.max(1, bundle)
        local need = Sh.Need(e)
        local bundles = math.ceil(need / bundle) -- (the fewest whole bundles that cover it)
        if avail > 0 then bundles = math.min(bundles, avail) end
        if bundles > 0 then
          local afford = price > 0 and math.floor(budget / price) or bundles
          local take = math.min(bundles, afford)
          if take <= 0 and bundle > need then
            ns.Print(Format(L["Shopping List: didn't buy %s: it comes in %d and you need %d, over your spending limit (%d%% of your money)."], name, bundle, need, Sh.SpendPct()))
          elseif take <= 0 then
            ns.Print(Format(L["Shopping List: %s is over your spending limit (%d%% of your money): not bought."], name, Sh.SpendPct()))
          else
            local count = take * bundle
            local stack = Num(Call(GetMerchantItemMaxStack, i)) or count
            stack = math.max(bundle, stack - stack % bundle) -- (each call whole bundles, at most a stack)
            local left = count
            while left > 0 do
              local q = math.min(left, stack)
              Call(BuyMerchantItem, i, q)
              left = left - q
            end
            local cost = take * price
            budget = budget - cost
            bought[#bought + 1] = { id = id, n = count, cost = cost }
            ns.Print(Format(L["Shopping List: bought %d %s for %s."], count, name, Sh.Money(cost)))
            if take < bundles then
              ns.Print(Format(L["Shopping List: %s is over your spending limit (%d%% of your money): not bought."], name, Sh.SpendPct()))
            end
          end
        end
      end
    end
  end
  return #bought > 0
end
-- ShoppingRoute.lua's merchant events: a window opened, auto buy (a moment later too, when its items weren't in yet).
function Sh.OnMerchant(ev)
  if ev ~= "MERCHANT_SHOW" or S().shopAutoBuy ~= true then return end
  if (Num(Call(GetMerchantNumItems)) or 0) > 0 then
    Sh.AutoBuy()
  elseif C_Timer and C_Timer.After then
    C_Timer.After(0.5, function()
      if MerchantFrame and MerchantFrame.IsShown and not MerchantFrame:IsShown() then return end
      Sh.AutoBuy()
    end)
  end
end

---------------------------------------------------------------------------------------------------------- options
-- The Shopping list section's (Options > Routing) auto buy and repair settings (Shopping.lua's BuildOptions, under its own two).
function Sh.BuildOptionsMore(ui)
  local check, slider = ui.check, ui.slider
  ui.Key("shopAutoBuy")
  check(L["Buy what's missing at vendors (auto buy)"], L["When you open a vendor's window yourself, buys what your list still needs of the items it sells, never more than your list's amount, and says each buy in chat. It only matches items exactly and never buys items that cost anything but gold. Off: you buy it yourself."],
    function() return S().shopAutoBuy == true end,
    function(v) S().shopAutoBuy = v end)
  ui.Key("shopSpendPct")
  local R = Sh.SPEND_RANGE
  slider(L["Spend at most (share of your money)"], R[1], R[2], R[3], "%d%%",
    function() return Sh.SpendPct() end,
    function(v) S().shopSpendPct = v end,
    function() return S().shopAutoBuy == true end,
    L["Auto buy and repairs spend no more than this share of the money you have when you open a vendor's window. What doesn't fit is left, and said in chat."])
  ui.Key("shopRepair")
  check(L["Repair my gear on the way"], L["When an item of your gear is down to 75 percent durability or less, the Shopping List's route takes in a vendor who repairs. With auto buy on, it repairs there too (first, within the same spending limit)."],
    function() return S().shopRepair == true end,
    function(v) S().shopRepair = v end)
end
