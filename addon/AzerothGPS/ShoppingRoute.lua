-- AzerothGPS: the Shopping list's route (1.4.10, Kooki3z 2026-12-07: "builds the fastest route to every vendor the
-- list needs"). The Shopping List button (or Route to Vendors on its Options page) puts a stop at the vendors that sell
-- what's still missing from the list (Shopping.lua's Sh.Needs): the fewest, nearest vendors that between them sell it
-- all, then the route's own fastest order (Nav's N.SetStops with `fastest`), the stops already in the route kept after
-- them. Clicked again: the vendors' stops taken out.
--
-- The vendors: those G.VendorIndex knows sell each item (the shipped data, Data/VendorItems.lua and Data/Npcs.lua, and
-- the stock seen at vendors talked to), of the player's faction or neutral (Sh.SellerOk), at their spawn nearest the
-- player on the player's continent, with its floor (the one learned there, Layers.LearnedZ, else the spawn's height),
-- and never one standing in a town of the other faction (its guards: Router.HostileTownsNear, Data/Hostile.lua).
-- Picked greedily: each item's SELLERS_PER_ITEM nearest, then over and over the vendor with the fewest yards (from the
-- player or a vendor already picked, plus STOP_YD for the stop itself) per item still not covered.
--
-- A vendor's stop (`shop`: the list's keys it's for) waits there (Nav's CheckArrival, Sh.HoldStop) until what it's for
-- is in the bags, or its window was opened and shut, or the player walks LEAVE_YD off; one not reached yet goes by itself
-- once its items are in the bags (bought elsewhere, Sh.BagsChanged). Nothing is bought or clicked for the player:
-- addons can't move the character or talk to an NPC.
local _, ns = ...
local L = ns.L
local Sh = ns.Shopping
local Format = string.format

Sh.SELLERS_PER_ITEM = 6 -- vendors weighed for each item, the nearest
Sh.STOP_YD = 40 -- a stop's own cost, in yards, when picking: one vendor for two items beats two a little nearer
Sh.MAX_STOPS = 10 -- vendors' stops at most
Sh.LEAVE_YD = 60 -- a vendor's stop reached, walked this far off: on to the next

local function S() return ns.settings and ns.settings.gps or {} end

---------------------------------------------------------------------------------------------------------- the vendors
-- Seller `key`'s spot nearest (px, py) on the player's level `cont`'s continent: { x, y, z, cont, name, npcId,
-- npcName }, or nil when none there.
function Sh.SellerSpot(key, px, py, cont)
  local Lay, Geo = ns.Layers, ns.Geo
  local base = cont and Geo.Base(cont)
  if not base then return nil end
  local n, rec, rid = Sh.Seller(key)
  if n and n.spawns then
    local lv, x, y, z = Lay.NearestSpawn(n, px, py, cont)
    if not (lv and x) or Geo.Base(lv) ~= base then return nil end
    local learned = ns.db and ns.db.npcs and ns.db.npcs[n.id]
    z = Lay.LearnedZ and Lay.LearnedZ(learned, lv, x, y) or z
    local name = ns.NpcName and ns.NpcName(n.id, n.name) or n.name
    return { x = x, y = y, z = z, cont = lv, name = name, npcId = n.id, npcName = name }
  end
  if rec then
    -- (one talked to: its spot, or the one of its spots nearest the player)
    local best, bd
    local function try(s)
      if s and s.x and s.cont and Geo.Base(s.cont) == base then
        local d = (s.x - px) ^ 2 + (s.y - py) ^ 2
        if not bd or d < bd then best, bd = s, d end
      end
    end
    try(rec)
    for _, s in ipairs(rec.spots or {}) do try(s) end
    if not best then return nil end
    return { x = best.x, y = best.y, z = best.z, cont = best.cont, name = rec.name, npcId = rid, npcName = rec.name }
  end
  return nil
end
-- Whether `spot` is somewhere the player can shop: not in a town of the other faction (its guards).
function Sh.SpotOk(spot)
  local N, R, Geo = ns.Nav, ns.Router, ns.Geo
  local fac = N and N.Faction and N.Faction()
  if not (fac and R and R.HostileTownsNear) then return true end
  return R.HostileTownsNear(Geo.Base(spot.cont), fac, spot.x, spot.y) == nil
end

-- The vendors to go to for `needs` (Sh.Needs) from (px, py) on level `cont`: { { spot, keys = { list keys } }, ... }
-- in the order picked, and the needs no vendor near enough sells ({ need, ... }).
function Sh.PickVendors(needs, px, py, cont)
  local G = ns.GPS
  local idx = G and G.VendorIndex and G.VendorIndex()
  local missing, pool, cands = {}, {}, {}
  if not idx then
    for _, nd in ipairs(needs) do missing[#missing + 1] = nd end
    return {}, missing
  end
  local function dist2(s, x, y) return (s.x - x) ^ 2 + (s.y - y) ^ 2 end
  for _, nd in ipairs(needs) do
    local list, seen = {}, {}
    for _, item in ipairs(nd.items) do
      for _, key in ipairs(idx.sellers[item] or {}) do
        local c = cands[key]
        if c == nil then
          c = false
          if Sh.SellerOk(key) then
            local s = Sh.SellerSpot(key, px, py, cont)
            if s and Sh.SpotOk(s) then c = { key = key, spot = s, covers = {}, d2 = dist2(s, px, py) } end
          end
          cands[key] = c
        end
        if c and not seen[key] then
          seen[key] = true
          list[#list + 1] = c
        end
      end
    end
    table.sort(list, function(a, b) return a.d2 < b.d2 end)
    for i = 1, math.min(#list, Sh.SELLERS_PER_ITEM) do
      local c = list[i]
      if not next(c.covers) then pool[#pool + 1] = c end
      c.covers[nd.key] = true
    end
    if #list == 0 then missing[#missing + 1] = nd end
  end
  -- (in the same order every time: by key)
  table.sort(pool, function(a, b) return tostring(a.key) < tostring(b.key) end)
  local open = {}
  for _, nd in ipairs(needs) do open[nd.key] = true end
  for _, nd in ipairs(missing) do open[nd.key] = nil end
  local pts, out = { { x = px, y = py } }, {}
  while next(open) and #out < Sh.MAX_STOPS do
    local best, bs, bkeys
    for _, c in ipairs(pool) do
      if not c.used then
        local keys = {}
        for k in pairs(c.covers) do
          if open[k] then keys[#keys + 1] = k end
        end
        if #keys > 0 then
          local d2
          for _, p in ipairs(pts) do
            local v = dist2(c.spot, p.x, p.y)
            if not d2 or v < d2 then d2 = v end
          end
          local score = (math.sqrt(d2) + Sh.STOP_YD) / #keys
          if not bs or score < bs then best, bs, bkeys = c, score, keys end
        end
      end
    end
    if not best then break end
    best.used = true
    table.sort(bkeys)
    for _, k in ipairs(bkeys) do open[k] = nil end
    pts[#pts + 1] = best.spot
    out[#out + 1] = { spot = best.spot, keys = bkeys }
  end
  -- (more items than MAX_STOPS vendors cover: the rest said as missing)
  for _, nd in ipairs(needs) do
    if open[nd.key] then missing[#missing + 1] = nd end
  end
  return out, missing
end

---------------------------------------------------------------------------------------------------------- the route
-- Whether the route has a vendor's stop of the list's.
function Sh.RouteOn()
  for _, d in ipairs(ns.Nav and ns.Nav.stops or {}) do
    if d.shop then return true end
  end
  return false
end
-- The vendors' stops for what's missing: { stops }, the vendors picked's count and the needs none sells.
function Sh.ShopStops()
  local Geo, N = ns.Geo, ns.Nav
  local px, py, cont = Geo.PlayerWorld()
  if not px then return {}, {} end
  cont = N.PlayerLevel and N.PlayerLevel(cont) or cont
  local needs = Sh.Needs()
  local picked, missing = Sh.PickVendors(needs, px, py, cont)
  local stops = {}
  for _, p in ipairs(picked) do
    local s = p.spot
    stops[#stops + 1] = { x = s.x, y = s.y, z = s.z, cont = s.cont, name = s.name, npcId = s.npcId, npcName = s.npcName,
      tex = Sh.ICON, shop = { keys = p.keys } }
  end
  -- (gear worn: a vendor who repairs too, ShoppingBuy.lua)
  if Sh.AddRepairStop then stops = Sh.AddRepairStop(stops, px, py, cont) end
  return stops, missing, needs
end
-- The names of `needs`, "a, b and c" as a list in chat.
function Sh.NeedNames(needs)
  local out = {}
  for _, nd in ipairs(needs) do out[#out + 1] = Sh.Label(nd.e) or "?" end
  return table.concat(out, ", ")
end
-- The button: the vendors' stops in the route, or out again when they're in.
function Sh.RouteClick()
  if Sh.RouteOn() then
    Sh.RouteOff()
    ns.Print(L["Shopping List: the vendors' stops are off the route."])
    return false
  end
  return Sh.MakeRoute()
end
-- Said in chat once: the same line again within SAY_AGAIN s isn't (item 248: "your list is empty" came twice).
Sh.SAY_AGAIN = 2
function Sh.Say(text)
  local now = GetTime and GetTime() or 0
  if Sh.said == text and now - (Sh.saidAt or -1e9) < Sh.SAY_AGAIN then return false end
  Sh.said, Sh.saidAt = text, now
  ns.Print(text)
  return true
end
function Sh.MakeRoute()
  local N = ns.Nav
  local repair = Sh.RepairWanted ~= nil and Sh.RepairWanted()
  if #Sh.List() == 0 and not repair then
    Sh.Say(L["Shopping List: your list is empty. Add items in the Shopping List window."])
    Sh.OpenList()
    return false
  end
  local stops, missing, needs = Sh.ShopStops()
  if #missing > 0 then
    Sh.Say(Format(L["Shopping List: no vendor on this continent sells %s."], Sh.NeedNames(missing)))
  end
  if (not needs or #needs == 0) and #stops == 0 then
    Sh.Say(L["Shopping List: you have everything on your list."])
    return false
  end
  if #stops == 0 then return false end
  local all = {}
  for _, d in ipairs(stops) do all[#all + 1] = d end
  for _, d in ipairs(N.stops) do
    if not d.shop then all[#all + 1] = d end
  end
  if ns.GPS and ns.GPS.mapMenu then ns.GPS.mapMenu:Hide() end
  local ok = N.SetStops(all, true)
  if ok then
    local items = #(needs or {}) - #missing
    Sh.Say(#stops == 1 and Format(L["Shopping List: route to 1 vendor for %d items."], items)
      or Format(L["Shopping List: route to %d vendors for %d items."], #stops, items))
  end
  if ns.GPS and ns.GPS.RefreshQuick then ns.GPS.RefreshQuick() end
  return ok and true or false
end
-- Every vendor's stop out of the route.
function Sh.RouteOff()
  local N = ns.Nav
  for i = #N.stops, 1, -1 do
    if N.stops[i].shop then N.ByCode(N.RemoveStop, i) end
  end
  if ns.GPS and ns.GPS.RefreshQuick then ns.GPS.RefreshQuick() end
end

---------------------------------------------------------------------------------------------------------- the stops
-- Whether vendor's stop `d` is done: everything it's for is in the bags (or off the list), or its window was opened
-- there and shut again.
function Sh.StopDone(d)
  local s = d and d.shop
  if not s then return true end
  if s.closed then return true end
  if s.repair and Sh.NeedsRepair and Sh.NeedsRepair() then return false end
  for _, k in ipairs(s.keys or {}) do
    local e = Sh.Find(k)
    if e and Sh.Need(e) > 0 then return false end
  end
  return true
end
-- Nav's CheckArrival for a vendor's stop `d` (`at`: got there by its rules): reached, it waits until it's done
-- (Sh.StopDone), or the player walks LEAVE_YD off. Whether it's done now.
function Sh.HoldStop(d, at)
  local s = d.shop
  if at then s.at = true end
  if not s.at then return false end
  if Sh.StopDone(d) then return true end
  local Geo = ns.Geo
  local px, py = Geo.PlayerWorld()
  if px and d.x and (d.x - px) ^ 2 + (d.y - py) ^ 2 > Sh.LEAVE_YD ^ 2 then return true end
  return false
end
-- The bags changed: a vendor's stop not reached yet whose items are all in the bags now (bought elsewhere) goes.
function Sh.BagsChanged()
  local N = ns.Nav
  if not (N and N.stops) then return end
  local gone = false
  for i = #N.stops, 1, -1 do
    local d = N.stops[i]
    if d.shop and not d.shop.at and Sh.StopDone(d) then
      N.ByCode(N.RemoveStop, i)
      gone = true
    end
  end
  if gone and ns.GPS and ns.GPS.RefreshQuick then ns.GPS.RefreshQuick() end
end
-- A vendor's window opened (MERCHANT_SHOW) and shut (MERCHANT_CLOSED) by the next stop, a vendor's: done there.
function Sh.Events(f)
  pcall(f.RegisterEvent, f, "MERCHANT_SHOW")
  pcall(f.RegisterEvent, f, "MERCHANT_CLOSED")
end
Sh.MERCHANT_YD = 60
function Sh.OnEvent(ev, ...)
  if ev ~= "MERCHANT_SHOW" and ev ~= "MERCHANT_CLOSED" then return false end
  local N, Geo = ns.Nav, ns.Geo
  local d = N and N.dest
  if d and d.shop then
    if ev == "MERCHANT_SHOW" then
      local px, py, cont = Geo.PlayerWorld()
      if px and Geo.Base(cont) == Geo.Base(d.cont) and (d.x - px) ^ 2 + (d.y - py) ^ 2 <= Sh.MERCHANT_YD ^ 2 then
        d.shop.opened, d.shop.at = true, true
      end
    elseif d.shop.opened then
      d.shop.closed = true
    end
  end
  if Sh.OnMerchant then Sh.OnMerchant(ev, ...) end -- (auto buy's, ShoppingBuy.lua)
  return true
end

---------------------------------------------------------------------------------------------------------- the page
-- Route to Vendors, by Clear List in the Shopping List window.
function Sh.BuildRouteButton(bar, P)
  local b = Sh.GoldButton(bar, L["Route to Vendors"], function() Sh.MakeRoute() end, true)
  b:SetPoint("LEFT", P.clear, "RIGHT", 8, 0)
  b:SetScript("OnEnter", function(w)
    if not GameTooltip then return end
    GameTooltip:SetOwner(w, "ANCHOR_RIGHT")
    GameTooltip:SetText(L["Route to Vendors"])
    GameTooltip:AddLine(L["Routes to the vendors that sell what's missing from your list: the fewest, nearest ones, in the fastest order. The stops already in your route stay after them."], 1, 1, 1, true)
    GameTooltip:Show()
  end)
  b:SetScript("OnLeave", function() if GameTooltip then GameTooltip:Hide() end end)
  P.route = b
end
