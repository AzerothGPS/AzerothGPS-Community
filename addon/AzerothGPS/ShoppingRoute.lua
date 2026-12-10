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
if not Sh then return end -- (held for 1.4.11, item 264: ns.FEATURE_SHOPPING off, Shopping.lua)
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
---------------------------------------------------------------------------------------------------------- the town
-- Route to Vendors stays in the town the player is in (item 250, Kooki3z 2026-12-09: from Stormwind it flew north to
-- another zone for one item). The town a spot is in: a key and, when known, its name. A capital (its city grid, the
-- name from Data/Capitals.lua) or a city's own level; else a town of the player's own faction (its guards' circles,
-- Router.HostileTownsNear, the lowest town id of those it's in); else a town of the building grid. Nil in the open
-- world: there the vendors within NEAR_YD of the player are the town's.
Sh.NEAR_YD = 250
function Sh.TerrainKey(o)
  local m = Sh.terrainKeys
  if not m or Sh.terrainKeysFrom ~= ns.Terrain then
    m = {}
    for k, v in pairs(ns.Terrain or {}) do m[v] = k end
    Sh.terrainKeys, Sh.terrainKeysFrom = m, ns.Terrain
  end
  return m[o]
end
function Sh.TownAt(cont, x, y)
  if not (cont and x and y) then return nil end
  local Geo, R, N, P = ns.Geo, ns.Router, ns.Nav, ns.Passability
  local l = ns.CityLevels and ns.CityLevels[cont]
  if l and not l.instance then return "lvl:" .. tostring(cont), l.name end
  local base = Geo and Geo.Base and Geo.Base(cont) or cont
  if P and P.OverlayRaw then
    local _, o = P.OverlayRaw(base, x, y)
    if o and o.capital == true then
      local key = tostring(Sh.TerrainKey(o) or "?")
      for _, c in ipairs(ns.Capitals and ns.Capitals[base] or {}) do
        if key:sub(1, #c[2]) == c[2] then return "cap:" .. c[2], ns.L and ns.L[c[1]] or c[1] end
      end
      return "cap:" .. key, nil
    end
  end
  local fac = N and N.Faction and N.Faction()
  if fac and R and R.HostileTownsNear then
    local towns = R.HostileTownsNear(base, fac == "A" and "H" or "A", x, y)
    local best
    for t in pairs(towns or {}) do
      if type(t) == "number" and (not best or t < best) then best = t end
    end
    if best then return "own:" .. base .. ":" .. best, nil end
  end
  local BG = ns.BuildingGrid
  local name = BG and BG.InTown and BG.InTown(base, x, y)
  if name then return "bg:" .. tostring(name), tostring(name) end
  return nil
end
-- Whether `spot` is in the town (`town`: Sh.TownAt's key; nil: within NEAR_YD of (px, py)).
function Sh.InPlayersTown(spot, town, px, py)
  if not town then return (spot.x - px) ^ 2 + (spot.y - py) ^ 2 <= Sh.NEAR_YD ^ 2 end
  return Sh.TownAt(spot.cont, spot.x, spot.y) == town
end
-- Whether `spot` is somewhere the player can shop: not in a town of the other faction (its guards).
function Sh.SpotOk(spot)
  local N, R, Geo = ns.Nav, ns.Router, ns.Geo
  local fac = N and N.Faction and N.Faction()
  if not (fac and R and R.HostileTownsNear) then return true end
  return R.HostileTownsNear(Geo.Base(spot.cont), fac, spot.x, spot.y) == nil
end

-- The vendors to go to for `needs` (Sh.Needs) from (px, py) on level `cont`: { { spot, keys = { list keys } }, ... }
-- in the order picked, and the needs no vendor near enough sells ({ need, ... }). With `inTown` (item 250) only the
-- vendors in the player's town (Sh.InPlayersTown); the needs sold only elsewhere, a third: { [key] = { spot = the
-- nearest of those elsewhere, more = how many other vendors } }, and those are in `missing` too.
function Sh.PickVendors(needs, px, py, cont, inTown)
  local G = ns.GPS
  local idx = G and G.VendorIndex and G.VendorIndex()
  local missing, pool, cands = {}, {}, {}
  if not idx then
    for _, nd in ipairs(needs) do missing[#missing + 1] = nd end
    return {}, missing
  end
  local function dist2(s, x, y) return (s.x - x) ^ 2 + (s.y - y) ^ 2 end
  local town = inTown and Sh.TownAt(cont, px, py) or nil
  local far, elsewhere = {}, {}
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
            if c and inTown and not Sh.InPlayersTown(s, town, px, py) then
              far[key], c = c, false
            end
          end
          cands[key] = c
        end
        if c and not seen[key] then
          seen[key] = true
          list[#list + 1] = c
        elseif c == false and far[key] and not seen[key] then
          seen[key] = true
          local e = elsewhere[nd.key]
          if not e then
            e = { spot = far[key].spot, d2 = far[key].d2, more = 0 }
            elsewhere[nd.key] = e
          else
            e.more = e.more + 1
            if far[key].d2 < e.d2 then e.spot, e.d2 = far[key].spot, far[key].d2 end
          end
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
    if #list > 0 then elsewhere[nd.key] = nil end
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
  return out, missing, elsewhere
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
  local picked, missing, elsewhere = Sh.PickVendors(needs, px, py, cont, true)
  Sh.elsewhere = elsewhere or {}
  local stops = {}
  for _, p in ipairs(picked) do stops[#stops + 1] = Sh.ShopStop(p.spot, p.keys) end
  -- (gear worn: a vendor who repairs too, ShoppingBuy.lua)
  if Sh.AddRepairStop then stops = Sh.AddRepairStop(stops, px, py, cont) end
  return stops, missing, needs, Sh.elsewhere
end
-- A vendor's stop at `s` (Sh.SellerSpot's) for the list's `keys`.
function Sh.ShopStop(s, keys)
  return { x = s.x, y = s.y, z = s.z, cont = s.cont, name = s.name, npcId = s.npcId, npcName = s.npcName,
    tex = Sh.ICON, shop = { keys = keys } }
end
-- The town the player is in, by name: the game's subzone (or zone) there, else "this town".
function Sh.PlayerTownName()
  local sub = GetSubZoneText and GetSubZoneText()
  if type(sub) == "string" and sub ~= "" then return sub end
  local zone = GetZoneText and GetZoneText()
  if type(zone) == "string" and zone ~= "" then return zone end
  return L["this town"]
end
-- A row's red line (item 250): where its item is sold instead, not in this route; nil when it's sold here (or nowhere).
function Sh.ElsewhereText(key)
  local e = Sh.elsewhere and Sh.elsewhere[key]
  if not e then return nil end
  local s = e.spot
  local _, town = Sh.TownAt(s.cont, s.x, s.y)
  local who = s.npcName or s.name or "?"
  if town and e.more > 0 then
    return Format(L["Only sold in %s (%s) and %d more places: not in this route"], town, who, e.more)
  elseif town then
    return Format(L["Only sold in %s (%s): not in this route"], town, who)
  elseif e.more > 0 then
    return Format(L["Only sold at %s and %d more places: not in this route"], who, e.more)
  end
  return Format(L["Only sold at %s: not in this route"], who)
end
-- Route There: the nearest vendor elsewhere for row `key`, a trip of its own (the route's stops replaced).
function Sh.RouteThere(key)
  local e = Sh.elsewhere and Sh.elsewhere[key]
  local N = ns.Nav
  if not (e and N and N.SetStops) then return false end
  local ok = N.SetStops({ Sh.ShopStop(e.spot, { key }) }, true)
  if ok then Sh.Say(Format(L["Shopping List: route to 1 vendor for %d items."], 1)) end
  if ns.GPS and ns.GPS.RefreshQuick then ns.GPS.RefreshQuick() end
  return ok and true or false
end
-- The rows' red lines worked out again (the window opened, the list changed, at most every ELSEWHERE_EVERY s).
Sh.ELSEWHERE_EVERY = 5
function Sh.RefreshElsewhere()
  local now = GetTime and GetTime() or 0
  if Sh.elsewhereAt and Sh.elsewhereVer == Sh.version and now - Sh.elsewhereAt < Sh.ELSEWHERE_EVERY then return end
  Sh.elsewhereAt, Sh.elsewhereVer = now, Sh.version
  local Geo, N = ns.Geo, ns.Nav
  local px, py, cont = Geo.PlayerWorld()
  if not px then return end
  cont = N.PlayerLevel and N.PlayerLevel(cont) or cont
  local _, _, elsewhere = Sh.PickVendors(Sh.Needs(), px, py, cont, true)
  Sh.elsewhere = elsewhere or {}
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
  local stops, missing, needs, elsewhere = Sh.ShopStops()
  local none, away = {}, 0
  for _, nd in ipairs(missing) do
    if elsewhere and elsewhere[nd.key] then away = away + 1 else none[#none + 1] = nd end
  end
  Sh.townNote = nil
  if #none > 0 then
    Sh.Say(Format(L["Shopping List: no vendor on this continent sells %s."], Sh.NeedNames(none)))
  end
  if (not needs or #needs == 0) and #stops == 0 then
    Sh.Say(L["Shopping List: you have everything on your list."])
    return false
  end
  if #stops == 0 and away > 0 then
    Sh.townNote = Format(L["Nothing on your list is sold in %s."], Sh.PlayerTownName())
    Sh.Say(Format(L["Shopping List: nothing on your list is sold in %s."], Sh.PlayerTownName()))
    if Sh.RefreshPage then Sh.RefreshPage() end
    return false
  end
  if Sh.RefreshPage then Sh.RefreshPage() end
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
