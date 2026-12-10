-- AzerothGPS: the Shopping list's "Highest for my level" (1.4.10, Kooki3z 2026-12-07: "For items like water, food,
-- arrows/bullets: an option "Highest for my level" that always suggests the highest-ranked item usable at the player's
-- level, updating as they level").
--
-- A row of the list can be a kind instead of an item: `{ best = "d", want = 20 }` (d water and other drinks, f food,
-- a arrows, b bullets; Data/ShopItems.lua, `agps shop-items`, the ones the shipped vendors sell, with the level each
-- needs). Its tier is the highest level needed of that kind at or under the player's level that a vendor the player can
-- buy from sells (Sh.BestTier, worked out each time: a level gained moves it up). It's bought as any item of that tier
-- (Sh.BestItems: the route goes to their vendors, auto buy takes exactly those ids), and what's in the bags counts if
-- it's that tier or better and usable (Sh.BestHave: the tier's level up to the player's).
-- Suggested in the Shopping List window: water and food for everyone, arrows or bullets for a hunter by the ranged weapon
-- (both when it can't tell).
local _, ns = ...
local L = ns.L
local Sh = ns.Shopping
if not Sh then return end -- (held for 1.4.11, item 264: ns.FEATURE_SHOPPING off, Shopping.lua)

-- each kind: its label, a new row's amount and the - / + step
Sh.BEST_KINDS = {
  d = { label = function() return L["Water (highest for my level)"] end, want = 20, step = 5 },
  f = { label = function() return L["Food (highest for my level)"] end, want = 20, step = 5 },
  a = { label = function() return L["Arrows (highest for my level)"] end, want = 1000, step = 200 },
  b = { label = function() return L["Bullets (highest for my level)"] end, want = 1000, step = 200 },
}
Sh.BEST_ORDER = { "d", "f", "a", "b" }
Sh.BOW_SUBCLASSES = { [2] = "a", [18] = "a", [3] = "b" } -- (the ranged weapon's: bow, crossbow; gun)

-- Data/ShopItems.lua read once: { [kind] = { { id, level }, ... } highest level first }, { [id] = { kind, level } }.
function Sh.ShopItems()
  local packed = ns.ShopItemsPacked
  if Sh.shopItemsFrom == packed and Sh.shopItems then return Sh.shopItems, Sh.shopItemOf end
  local byKind, of = {}, {}
  for sid, k, slvl in tostring(packed or ""):gmatch("(%d+)|(%a)|(%d+)") do
    local id, lvl = tonumber(sid), tonumber(slvl)
    byKind[k] = byKind[k] or {}
    table.insert(byKind[k], { id = id, level = lvl })
    of[id] = { kind = k, level = lvl }
  end
  for _, list in pairs(byKind) do
    table.sort(list, function(a, b)
      if a.level ~= b.level then return a.level > b.level end
      return a.id < b.id
    end)
  end
  Sh.shopItemsFrom, Sh.shopItems, Sh.shopItemOf = packed, byKind, of
  return byKind, of
end
-- Kind `kind`'s tier for level `level` (default the player's): the highest level needed at or under it that a vendor
-- the player can buy from sells; and its item ids. Nil when none.
function Sh.BestTier(kind, level)
  level = level or Sh.Level()
  local list = Sh.ShopItems()[kind]
  local tier, ids = nil, {}
  for _, it in ipairs(list or {}) do
    if it.level <= level and (tier == nil or it.level == tier) and Sh.Buyable(it.id) then
      tier = it.level
      ids[#ids + 1] = it.id
    elseif tier and it.level < tier then
      break
    end
  end
  if not tier then return nil end
  return tier, ids
end
function Sh.BestItems(e)
  local _, ids = Sh.BestTier(e.best)
  return ids or {}
end
-- What's in the bags of the kind, at the tier or better and usable now.
function Sh.BestHave(e)
  local tier = Sh.BestTier(e.best)
  if not tier then return 0 end
  local level, n = Sh.Level(), 0
  for _, it in ipairs(Sh.ShopItems()[e.best] or {}) do
    if it.level >= tier and it.level <= level then n = n + Sh.Count(it.id) end
  end
  return n
end
function Sh.BestLabel(e)
  local k = Sh.BEST_KINDS[e.best]
  local label = k and k.label() or "?"
  local ids = Sh.BestItems(e)
  if ids[1] then label = label .. ": " .. (Sh.ItemName(ids[1]) or "?") end
  return label
end
function Sh.BestStep(e)
  local k = Sh.BEST_KINDS[e.best]
  return k and k.step or 5
end
-- Add kind `kind`'s row. False and why, as Sh.Add.
function Sh.AddBest(kind)
  local k = Sh.BEST_KINDS[kind]
  if not k then return false, "none" end
  if Sh.Find("b:" .. kind) then return false, "have" end
  local list = Sh.List()
  if #list >= Sh.MAX then return false, "full" end
  list[#list + 1] = { best = kind, want = k.want }
  Sh.Changed()
  return true
end
-- A hunter's ammo kinds: by the ranged weapon (arrows for a bow or crossbow, bullets for a gun), both when unknown.
function Sh.AmmoKinds()
  local id = GetInventoryItemID and select(2, pcall(GetInventoryItemID, "player", 18))
  local info = C_Item and C_Item.GetItemInfoInstant or GetItemInfoInstant
  if type(id) == "number" and info then
    local ok, _, _, _, _, _, classID, subID = pcall(info, id)
    local k = ok and classID == 2 and Sh.BOW_SUBCLASSES[subID]
    if k then return { k } end
  end
  return { "a", "b" }
end
-- The page's suggestions of this kind: { { best, label } } for those not on the list yet, with a tier now.
function Sh.BestSuggestions()
  local kinds = { "d", "f" }
  if Sh.Class() == "HUNTER" then
    for _, k in ipairs(Sh.AmmoKinds()) do kinds[#kinds + 1] = k end
  end
  local out = {}
  for _, k in ipairs(kinds) do
    if not Sh.Find("b:" .. k) and Sh.BestTier(k) then
      out[#out + 1] = { best = k, label = Sh.BEST_KINDS[k].label() }
    end
  end
  return out
end
