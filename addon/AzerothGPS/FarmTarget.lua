-- AzerothGPS: a farming route's targets (1.4.10, item 246 idea b part 1; idea from Gathering Guide Forever by cjber,
-- ideas only).
--
-- Kooki3z on the farming build: "I need to be able to set amount per item for the zone, then the route should be set
-- not before. So it should just default to all, then they can choose to set a number if they want per item ... this
-- should only pop up if the right click for all nodes, if they draw then the route is what they drew".
--
-- The right-click "every node in this zone" (GPSFrame's G.FarmWholeZone) opens a window first (F.ShowPlan): one row
-- for each item the zone's nodes give (Layers' NODE_ITEMS, else the item their loot was learned to be, else the node's
-- own name), each with its checkbox (in the loop or not), its icon, name and node count, and a count box with - and +
-- (empty: All). Start Farming builds the loop then, and only then: an item on All brings every one of its nodes in;
-- one with a count, enough of its nearest for the count (what's in the bags doesn't count) over the player's own average a
-- node (F.Yield, learned from their loot; 1 till then), times SIZE_SPARE; at most MAX_LOOP_STOPS in all (counted items
-- first). A drawn Farming Area starts at once with what was drawn round, no window, no targets; clicking the progress
-- bar opens the window for it too (Set Targets: the loop made again from the area's nodes).
-- The bar counts each target ("Copper Ore 4 / 10"); with every one met it turns green ("Farm done: ...") and the route
-- asks once, End Route or Keep Going (untouched DONE_WAIT seconds: End Route). With every item on All it never ends.
-- A node found gone (its stop reached, nothing gathered by the next) brings in the nearest one left out of an item
-- still short (F.Extend, Nav's N.AddLoopStop). Nothing per frame: the loop is built once on the click, a look at each
-- stop reached and each gather.
local _, ns = ...
-- (held for 1.4.11 behind Core.lua's ns.FEATURE_FARMING: off, none of this file loads)
if not ns.FEATURE_FARMING then return end
local L = ns.L
local Format = ns.Format or string.format
local F = ns.Farm

F.TARGET_STEP = 5
F.TARGET_MAX = 999
F.SIZE_SPARE = 1.3 -- (the loop holds this many times the nodes expected: some are taken, or cooling down)
F.POOL_MAX = 2000 -- (the area's nodes kept for growing the loop and Set Targets: a zone's, every one)
F.DONE_WAIT = 15 -- (s: End Route, untouched)
F.YIELD_MIN_NODES = 3 -- (an item's own average a node once this many gathers gave it; 1 till then)
F.WINDOW_ROWS = 10
F.SHOWN_TARGETS = 2 -- (on the bar's line; more: "+N")

local function Count(key) -- (in the bags: an item id's)
  if type(key) ~= "number" then return 0 end
  local get = (C_Item and C_Item.GetItemCount) or GetItemCount
  local ok, n = pcall(get or error, key)
  return ok and tonumber(n) or 0
end
F.BagCount = Count

-- (each node's distance worked out once, not in the sort's every comparison: a zone's 1,000+ nodes, 1.4.10)
local function Nearest(list, px, py)
  if not (px and py) or #list < 2 then return list end
  local d = {}
  for _, n in ipairs(list) do d[n] = (n.x - px) ^ 2 + (n.y - py) ^ 2 end
  table.sort(list, function(a, b) return d[a] < d[b] end)
  return list
end

-- The area's nodes, nearest (px, py) first, kept with the session (saved: a /reload can still grow the loop).
function F.SetPool(nodes, px, py)
  local s = F.Session()
  if not (s and type(nodes) == "table") then return end
  local list = {}
  for _, n in ipairs(nodes) do
    if n.x and n.y then list[#list + 1] = { x = n.x, y = n.y, cont = n.cont, name = n.name } end
  end
  Nearest(list, px, py)
  for i = #list, F.POOL_MAX + 1, -1 do list[i] = nil end
  s.pool = list
end

-- What gathering node `name` gives: its item id (Layers' NODE_ITEMS), else the item's name learned from its loot.
function F.NodeItem(name)
  local Lay = ns.Layers
  local id = Lay and (Lay.NodeItemID and Lay.NodeItemID(name) or Lay.NODE_ITEMS and Lay.NODE_ITEMS[name])
  if id then return id end
  local e = ns.db and type(ns.db.nodeItems) == "table" and ns.db.nodeItems[name]
  return type(e) == "table" and e.item or nil
end
-- A node's row in the window: its item (id, or learned name), else "node:" .. its own name (counted by gathers).
function F.NodeKey(name)
  return F.NodeItem(name) or ("node:" .. tostring(name))
end

-- An item's name: the game's (cached, else asked for), else the node it comes from (F.itemNode), else "Item 2770".
F.itemNode = {}
function F.ItemLabel(key)
  if type(key) == "string" and key:sub(1, 5) == "node:" then return key:sub(6) end
  if type(key) ~= "number" then return tostring(key) end
  local name = ns.ItemName and ns.ItemName(key)
  if not name then
    local ok, n = pcall(function()
      if C_Item and C_Item.GetItemNameByID then return C_Item.GetItemNameByID(key) end
      return GetItemInfo and (GetItemInfo(key)) or nil
    end)
    name = ok and type(n) == "string" and n ~= "" and n or nil
  end
  return name or F.itemNode[key] or Format(L["Item %d"], key)
end

-- The window's rows for `nodes`: { key, text, icon, nodes = how many }, the most nodes first.
function F.Rows(nodes)
  local rows, at = {}, {}
  for _, n in ipairs(nodes or {}) do
    local key = F.NodeKey(n.name)
    local r = at[key]
    if not r then
      if type(key) == "number" then F.itemNode[key] = F.itemNode[key] or n.name end
      local icon = ns.Layers and ns.Layers.NodeItemIcon and ns.Layers.NodeItemIcon(n.name)
      r = { key = key, text = F.ItemLabel(key), icon = icon, nodes = 0 }
      at[key] = r
      rows[#rows + 1] = r
    end
    r.nodes = r.nodes + 1
  end
  table.sort(rows, function(a, b)
    if a.nodes ~= b.nodes then return a.nodes > b.nodes end
    return tostring(a.text) < tostring(b.text)
  end)
  return rows
end

-- How many an item comes a node (the player's own loot, account-wide in ns.db.farmYields; 1 till learned).
function F.Yield(key)
  if type(key) ~= "number" and not (type(key) == "string" and key:sub(1, 5) ~= "node:") then return 1 end
  local y = ns.db and type(ns.db.farmYields) == "table" and ns.db.farmYields[key]
  if type(y) ~= "table" or (tonumber(y.n) or 0) < F.YIELD_MIN_NODES then return 1 end
  return math.max(1, (tonumber(y.items) or 0) / y.n)
end
local onLoot = F.OnLoot
function F.OnLoot(slots)
  local got = onLoot(slots)
  if got and ns.db then
    ns.db.farmYields = type(ns.db.farmYields) == "table" and ns.db.farmYields or {}
    for _, it in ipairs(slots) do
      local key = it.id or it.name
      if key and (tonumber(it.count) or 0) > 0 then
        local y = ns.db.farmYields[key] or { n = 0, items = 0 }
        y.n, y.items = y.n + 1, y.items + it.count
        ns.db.farmYields[key] = y
      end
    end
    F.CheckDone()
  end
  return got
end

-- The items the session gathered, an id's or (a learned item, by name) every id of that name's.
local itemCount = F.ItemCount
function F.ItemCount(key)
  local n = itemCount(key)
  local s = F.Session()
  if type(key) == "string" and s and type(s.names) == "table" then
    for id, name in pairs(s.names) do
      if name == key then n = n + itemCount(id) end
    end
  end
  return n
end

-- How many of target `t` the farming route got: only what the session gathered since it started, from 0; a node's own
-- row (no item known), its gathers. What was in the bags before doesn't count (Kooki3z 2026-12-11: "starting a farming
-- route shouldn't count the ore/herbs I already have in inventory"); the bags then are kept as the target's `bags`,
-- unused. The session's counts are saved (CharDB's farm): a /reload mid-loop neither resets nor jumps them.
function F.Have(t, s)
  s = s or F.Session()
  if not (t and s) then return 0 end
  if type(t.key) == "string" and t.key:sub(1, 5) == "node:" then
    local g = type(s.gathered) == "table" and tonumber(s.gathered[t.key:sub(6)]) or 0
    return g
  end
  return F.ItemCount(t.key)
end
local function Targets(s)
  local t = s and s.targets
  return type(t) == "table" and t[1] and t or nil
end
F.Targets = Targets

function F.TargetMet(s)
  s = s or F.Session()
  local ts = Targets(s)
  if not ts then return false end
  for _, t in ipairs(ts) do
    if F.Have(t, s) < t.n then return false end
  end
  return true
end
local function DoneText(ts)
  local parts = {}
  for _, t in ipairs(ts) do parts[#parts + 1] = Format("%d %s", t.n, F.ItemLabel(t.key)) end
  return table.concat(parts, ", ")
end
-- The bar's progress and line: each target "Copper Ore 4 / 10" (those still short first; at most SHOWN_TARGETS, "+N"
-- for the rest), the share of all of them got; every one met, "Farm done: 10 Copper Ore, 5 Peacebloom". None: nil.
function F.TargetProgress(s)
  local ts = Targets(s)
  if not ts then return nil end
  if F.TargetMet(s) then return 1, Format(L["Farm done: %s"], DoneText(ts)) end
  local got, want, short, met = 0, 0, {}, {}
  for _, t in ipairs(ts) do
    local have = math.min(F.Have(t, s), t.n)
    got, want = got + have, want + t.n
    local line = Format(L["%s %d / %d"], F.ItemLabel(t.key), have, t.n)
    if have < t.n then short[#short + 1] = line else met[#met + 1] = line end
  end
  for _, l in ipairs(met) do short[#short + 1] = l end
  local shown = {}
  for i = 1, math.min(#short, F.SHOWN_TARGETS) do shown[i] = short[i] end
  local text = table.concat(shown, ", ")
  if #short > F.SHOWN_TARGETS then text = text .. Format(" +%d", #short - F.SHOWN_TARGETS) end
  return want > 0 and got / want or 0, text
end

-- The nodes for a plan: `rows` = { key, on, n (nil: All) }, `pool` the area's nodes. Counted items' nearest first
-- (enough for each), then every node of the items on All, nearest first; at most MAX_LOOP_STOPS. Returns the nodes and
-- how many there were to pick from.
function F.PlanNodes(pool, rows, px, py)
  local byKey = {}
  for _, n in ipairs(pool or {}) do
    local k = F.NodeKey(n.name)
    byKey[k] = byKey[k] or {}
    table.insert(byKey[k], n)
  end
  local picked, all, total = {}, {}, 0
  for _, r in ipairs(rows) do
    local list = r.on ~= false and byKey[r.key]
    if list then
      if r.n then
        Nearest(list, px, py)
        local left = r.n -- (from 0: the bags don't count, F.Have)
        local need = math.ceil(math.max(1, left) / F.Yield(r.key))
        local want = math.max(1, math.ceil(need * F.SIZE_SPARE))
        for i = 1, math.min(want, #list) do picked[#picked + 1] = list[i] end
        total = total + math.min(want, #list)
      else
        for _, n in ipairs(list) do all[#all + 1] = n end
        total = total + #list
      end
    end
  end
  local cap = ns.Nav.MAX_LOOP_STOPS
  Nearest(picked, px, py)
  for i = #picked, cap + 1, -1 do picked[i] = nil end
  if #picked + #all > cap then Nearest(all, px, py) end -- (all of them in the loop: no order needed, SetLoop's)
  for _, n in ipairs(all) do
    if #picked >= cap then break end
    picked[#picked + 1] = n
  end
  return picked, total
end

-- The targets as the session keeps them: { key, n, bags } for each row with a count, its item checked.
local function TargetsOf(rows)
  local out = {}
  for _, r in ipairs(rows) do
    if r.on ~= false and r.n then out[#out + 1] = { key = r.key, n = r.n, bags = Count(r.key) } end
  end
  return out
end

-- A plan started (Start Farming / Set Targets): the loop built from the plan's nodes, its targets set. Whether it was.
function F.StartPlan(plan)
  plan = plan or F.plan
  if not plan then return false end
  F.HidePlan()
  local px, py = ns.Geo.PlayerWorld()
  local fx, fy = plan.fx or px, plan.fy or py
  local nodes, total = F.PlanNodes(plan.pool, plan.rows, fx, fy)
  if #nodes == 0 then
    ns.Print(L["Nothing to farm: every item is unchecked."])
    return false
  end
  local started
  if plan.start then
    started = plan.start(nodes, total)
  else
    started = ns.Nav.SetLoop(nodes, fx, fy) ~= false
  end
  local s = F.Session()
  if not (started and s) then return false end
  s.pool = plan.pool
  local include = {}
  for _, r in ipairs(plan.rows) do include[#include + 1] = { key = r.key, on = r.on ~= false } end
  s.include = include
  s.targets = TargetsOf(plan.rows)
  s.stopNodes = nil
  F.version = F.version + 1
  if s.targets[1] then
    -- (the bar says the targets: the debug log only, Kooki3z 2026-12-11 "too much here")
    if ns.Debug and ns.Debug.Log then
      ns.Debug.Log("farm targets", { targets = DoneText(s.targets), nodes = #ns.Nav.stops })
    end
  end
  F.CheckDone()
  return true
end

-- Whether a node's item is in the loop's plan (the window's checkbox; every one with none set).
local function Included(s, key)
  if type(s.include) ~= "table" then return true end
  for _, e in ipairs(s.include) do
    if e.key == key then return e.on ~= false end
  end
  return false
end
-- A node found missing (`gone`, a stop of the loop): the nearest of the area's left out, of an item still short of its
-- target, into the loop in its place, the gone one taken out, so the loop stays its size. Kooki3z 2026-12-11: his loop
-- went 41 -> 72 -> 75 nodes, "Added Iron Deposit to the loop" in chat four times in a row: each gone node brought in
-- another and stayed itself, and stops a few yards apart (reached one tick after the other, nothing gathered between:
-- there was no time to) each counted as gone (F.GONE_MIN_SEC). Said in the debug log, not chat ("too much here, dont
-- show these").
F.GONE_MIN_SEC = 6 -- (a stop reached sooner than this after the one before: that one not counted as gone)
function F.Extend(s, gone)
  local N = ns.Nav
  local ts = Targets(s)
  if not (ts and N.loop and #N.stops < N.MAX_LOOP_STOPS) then return false end
  local short = {}
  for _, t in ipairs(ts) do
    if F.Have(t, s) < t.n then short[t.key] = true end
  end
  local keys = N.loopKeys or {}
  local px, py = ns.Geo.PlayerWorld()
  local best, bd, side, red, here
  for _, n in ipairs(s.pool or {}) do
    local k = F.NodeKey(n.name)
    if short[k] and Included(s, k) and not keys[N.NodeKey(n)] then
      local d = px and (n.x - px) ^ 2 + (n.y - py) ^ 2 or 0
      -- (one within the other faction's guards' reach or an elite area: not brought in, Nav's N.FarmNodeAvoided; the
      -- side asked once)
      if not bd or d < bd then
        if side == nil then
          side = ns.Router and ns.Router.HostileSide and ns.Router.HostileSide() or false
          red, here = N.FarmRedZones()
        end
        if not N.FarmNodeAvoided(n, side, red, here) then best, bd = n, d end
      end
    end
  end
  if not best or not N.AddLoopStop(best) then return false end
  s.extended = (tonumber(s.extended) or 0) + 1
  local dropped
  if gone then
    for k = 2, #N.stops do
      if N.stops[k] == gone then
        N.DropLoopStops({ k })
        dropped = true
        break
      end
    end
  end
  if ns.Debug and ns.Debug.Log then
    ns.Debug.Log("farm loop node gone", { added = best.name, gone = gone and gone.name, dropped = dropped and true or false,
      x = gone and gone.x, y = gone and gone.y, nodes = #N.stops })
  end
  return true
end

-- Each loop stop reached: the one before it missing (nothing gathered since it was reached) brings in another.
local onStop = F.OnLoopStop
function F.OnLoopStop()
  local s = F.Session()
  local now = GetTime()
  local N = ns.Nav
  if s and Targets(s) and not F.TargetMet(s) and s.stopNodes ~= nil and (tonumber(s.nodes) or 0) <= s.stopNodes
      and now - (F.stopAt or -math.huge) >= F.GONE_MIN_SEC then
    -- (the stop reached before this one: the loop's last now, gone round; this one still first, CheckArrival)
    local gone = #N.stops > 2 and N.stops[#N.stops] or nil
    F.Extend(s, gone)
  end
  onStop()
  s = F.Session()
  if s then s.stopNodes = tonumber(s.nodes) or 0 end
  F.stopAt = now
end
-- A gather: its node's name counted too (a row with no item known counts these).
local onGather = F.OnGather
function F.OnGather(p)
  local got = onGather(p)
  local s = got and F.Session()
  if s and p and p.name then
    s.gathered = type(s.gathered) == "table" and s.gathered or {}
    s.gathered[p.name] = (tonumber(s.gathered[p.name]) or 0) + 1
  end
  if got then F.CheckDone() end
  return got
end

-- Every target met: asked once, End Route or Keep Going (End Route, untouched DONE_WAIT s; Escape keeps going).
-- An item's target met with others still short (Kooki3z 2026-12-11: "I reached 10 tin ores but the route didn't remove
-- the tin ore stops, we should reroute once a goal is met"): its nodes taken out of the loop at once, the route on to
-- the next of the others (Nav's N.KeepLoopStops), its row on the bar done. Each item once a session (s.metDropped).
-- Every target met: the ask below (End Route / Keep Going), the loop kept as it is meanwhile.
function F.DropMet(s)
  local ts = Targets(s)
  if not (ts and ns.Nav.loop) or F.TargetMet(s) then return 0 end
  local met
  for _, t in ipairs(ts) do
    if F.Have(t, s) >= t.n and not (type(s.metDropped) == "table" and s.metDropped[t.key]) then
      met = met or {}
      met[t.key] = true
    end
  end
  if not met then return 0 end
  s.metDropped = type(s.metDropped) == "table" and s.metDropped or {}
  for k in pairs(met) do s.metDropped[k] = true end
  local gone = ns.Nav.KeepLoopStops(function(d) return not met[F.NodeKey(d.name)] end)
  if ns.Debug and ns.Debug.Log then ns.Debug.Log("farm target met", { stopsDropped = gone, left = #ns.Nav.stops }) end
  if gone > 0 then F.version = F.version + 1 end
  return gone
end
function F.CheckDone()
  local s = F.Session()
  F.DropMet(s)
  local ts = Targets(s)
  if not (ts and not s.asked and F.TargetMet(s)) then return false end
  s.asked = true
  F.version = F.version + 1
  local askedAt = GetTime()
  if not ns.Ask then return true end
  F.doneAsk = ns.Ask("AzerothGPSFarmDone", Format(L["Farm done: %s.\nEnd the farming route?"], DoneText(ts)),
    L["End Route"], L["Keep Going"],
    function() F.EndRoute() end,
    function(clicked)
      if clicked then return end -- (Keep Going)
      if GetTime() - askedAt >= F.DONE_WAIT - 0.05 then F.EndRoute() end -- (untouched: ended; Escape: kept)
    end, { timeout = F.DONE_WAIT })
  return true
end
function F.EndRoute()
  if ns.Nav.loop then ns.Nav.Clear() end
end

---------------------------------------------------------------------------
-- The window: an item a row, All or a count each
---------------------------------------------------------------------------

F.plan = nil -- { pool, rows = { key, text, icon, nodes, on, n }, pick, fx, fy, start(nodes, total), bar }
local win

-- About how many times round the loop a count takes: the count (the bags don't count, F.Have) over the row's nodes times
-- what a node gives (F.Yield: 1 till learned), at least 1; nil on All. (Kooki3z 2026-12-10, "Iron Ore (6)" set to 50:
-- "why can I set a number higher than the ore available to farm?" The (6) was its nodes, each giving a few ore, and the
-- loop goes round again as they respawn)
function F.Laps(r)
  if not (r and r.n) then return nil end
  local left = math.max(1, r.n)
  return math.max(1, math.ceil(left / (math.max(1, r.nodes or 1) * F.Yield(r.key))))
end
local function RowText(r)
  local name = r.icon and Format("|T%s:16|t %s", tostring(r.icon), r.text) or r.text
  local nodes = r.nodes == 1 and L["1 node"] or Format(L["%d nodes"], r.nodes or 0)
  local text = Format("%s |cff9d9d9d(%s)|r", name, nodes)
  local laps = F.Laps(r)
  if laps then text = text .. "  |cff9d9d9d" .. (laps == 1 and L["about 1 lap"] or Format(L["about %d laps"], laps)) .. "|r" end
  return text
end

local function Refresh()
  local plan = F.plan
  if not (win and plan) then return end
  plan.pick = math.max(1, math.min(plan.pick or 1, #plan.rows))
  for i, b in ipairs(win.rows) do
    local r = plan.rows[i]
    if r then
      b.r = r
      b.label:SetText(RowText(r))
      b.check:SetChecked(r.on ~= false)
      b.lit:SetShown(i == plan.pick)
      if not b.box:HasFocus() then b.box:SetText(r.n and tostring(r.n) or "") end
      b.all:SetShown(r.n == nil and not b.box:HasFocus())
      local on = r.on ~= false
      b.label:SetAlpha(on and 1 or 0.45)
      b.box:SetAlpha(on and 1 or 0.45)
      b:Show()
    else
      b.r = nil
      b:Hide()
    end
  end
  win.start:SetText(plan.bar and L["Set Targets"] or L["Start Farming"])
end
F.RefreshPlan = Refresh

-- Row `i`'s count by `d` (- from 5 back to All; + from All to 5).
function F.Bump(i, d)
  local r = F.plan and F.plan.rows[i]
  if not r then return end
  local n = (r.n or 0) + d
  if n < 1 then r.n = nil else r.n = math.min(F.TARGET_MAX, n) end
  if r.n then r.on = true end
  Refresh()
end
function F.SetCount(i, text)
  local r = F.plan and F.plan.rows[i]
  if not r then return end
  local n = tonumber(text)
  r.n = n and n >= 1 and math.min(F.TARGET_MAX, math.floor(n)) or nil
  if r.n then r.on = true end
  Refresh()
end
function F.Toggle(i)
  local r = F.plan and F.plan.rows[i]
  if not r then return end
  r.on = r.on == false
  Refresh()
end
function F.Step(d)
  local plan = F.plan
  local n = plan and math.min(#plan.rows, F.WINDOW_ROWS) or 0
  if n == 0 then return end
  plan.pick = (plan.pick - 1 + d) % n + 1
  Refresh()
end
function F.HidePlan()
  if win then
    for _, b in ipairs(win.rows) do b.box:ClearFocus() end
    win:Hide()
  end
end
function F.CancelPlan()
  F.HidePlan()
  F.plan = nil
end

local function Button(parent, text, w, h, onClick)
  local b = ns.UI.NewButton(parent)
  b:SetSize(w, h or 22)
  b:SetText(text)
  b:SetScript("OnClick", onClick)
  return b
end

function F.MakePlanWindow()
  if win then return win end
  local rowH = 24
  win = ns.Window("AzerothGPSFarmTarget", 460, 112 + F.WINDOW_ROWS * rowH, L["Farming targets"])
  local hint = win:CreateFontString(nil, "OVERLAY", "GameFontHighlightSmall")
  hint:SetPoint("TOPLEFT", 16, win.top - 4)
  hint:SetPoint("TOPRIGHT", -16, win.top - 4)
  hint:SetJustifyH("LEFT")
  hint:SetText(L["Each node gives a few ore or herbs, and the loop goes round again as nodes respawn. All farms every node; a number ends the route when you have that many."])
  win.rows = {}
  for i = 1, F.WINDOW_ROWS do
    local b = CreateFrame("Button", nil, win)
    b:SetHeight(rowH)
    b:SetPoint("TOPLEFT", 12, win.top - 40 - (i - 1) * rowH)
    b:SetPoint("RIGHT", win, "RIGHT", -12, 0)
    b.lit = b:CreateTexture(nil, "BACKGROUND")
    b.lit:SetAllPoints()
    b.lit:SetColorTexture(1, 0.82, 0, 0.2)
    local okC, check = pcall(CreateFrame, "CheckButton", nil, b, "UICheckButtonTemplate")
    if not okC then check = CreateFrame("CheckButton", nil, b) end
    check:SetSize(22, 22)
    check:SetPoint("LEFT", 0, 0)
    check:SetScript("OnClick", function() F.Toggle(i) end)
    b.check = check
    -- (more and fewer: the standard +/-, Buttons.lua: yellow, white under the mouse)
    local plus = ns.UI.SignButton(b, "+", 22, 20, function() F.Bump(i, F.TARGET_STEP) end)
    plus:SetPoint("RIGHT", 0, 0)
    local okB, box = pcall(CreateFrame, "EditBox", nil, b, "InputBoxTemplate")
    if not okB then box = CreateFrame("EditBox", nil, b) end
    box:SetSize(42, 20)
    box:SetPoint("RIGHT", plus, "LEFT", -4, 0)
    box:SetAutoFocus(false)
    if box.SetNumeric then box:SetNumeric(true) end
    box:SetMaxLetters(3)
    box:SetJustifyH("CENTER")
    box:SetScript("OnEditFocusGained", function() b.all:Hide() end)
    box:SetScript("OnEditFocusLost", function(self) F.SetCount(i, self:GetText()) end)
    box:SetScript("OnEnterPressed", function(self) self:ClearFocus() end)
    box:SetScript("OnEscapePressed", function(self) self:ClearFocus() end)
    b.box = box
    b.all = b:CreateFontString(nil, "OVERLAY", "GameFontDisable")
    b.all:SetPoint("CENTER", box, "CENTER", 0, 0)
    b.all:SetText(L["All"])
    local minus = ns.UI.SignButton(b, "-", 22, 20, function() F.Bump(i, -F.TARGET_STEP) end)

    minus:SetPoint("RIGHT", box, "LEFT", -8, 0)
    b.minus, b.plus = minus, plus
    b.label = b:CreateFontString(nil, "OVERLAY", "GameFontHighlight")
    b.label:SetPoint("LEFT", check, "RIGHT", 4, 0)
    b.label:SetPoint("RIGHT", minus, "LEFT", -6, 0)
    b.label:SetJustifyH("LEFT")
    if b.label.SetWordWrap then b.label:SetWordWrap(false) end
    b:SetScript("OnClick", function()
      if F.plan then F.plan.pick = i end
      Refresh()
    end)
    win.rows[i] = b
  end
  win.start = Button(win, L["Start Farming"], 140, 22, function() F.StartPlan() end)
  win.start:SetPoint("BOTTOMRIGHT", win, "BOTTOM", -5, 14)
  win.cancel = Button(win, L["Cancel"], 140, 22, function() F.CancelPlan() end)
  win.cancel:SetPoint("BOTTOMLEFT", win, "BOTTOM", 5, 14)
  win:SetScript("OnHide", function() for _, b in ipairs(win.rows) do b.box:ClearFocus() end end)
  win:Hide()
  return win
end

-- The window for `plan`: { pool = the zone's (or area's) nodes, fx, fy = where the nearest are counted from, start =
-- function(nodes, total) that starts the loop (G.FarmLoop's), bar = true from the progress bar (Set Targets) }.
-- The zone the plan's nodes are in (a drawn area across zones: the one with the most), its name as the game gives it
-- (C_Map, so in the player's language); nil when none is known. (Kooki3z 2026-12-10: "Farming targets - The Barrens")
function F.PlanZoneName(pool)
  local R, count, best = ns.Router, {}, nil
  for _, n in ipairs(pool or {}) do
    local z = R and R.ZoneAt and n.cont and R.ZoneAt(n.cont, n.x, n.y) or 0
    if z ~= 0 then
      count[z] = (count[z] or 0) + 1
      if not best or count[z] > count[best] or (count[z] == count[best] and z < best) then best = z end
    end
  end
  if not best then return nil end
  local ok, info = pcall(function() return C_Map and C_Map.GetMapInfo and C_Map.GetMapInfo(best) end)
  local name = ok and info and info.name
  if not name or name == "" then name = ns.Maps and ns.Maps[best] and ns.Maps[best].name end
  return name ~= "" and name or nil
end
F.TITLE_ZONE_CHARS = 24 -- (a longer zone name cut with "...": the title fits beside the close button)
function F.PlanTitle(pool)
  local name = F.PlanZoneName(pool)
  if not name then return L["Farming targets"] end
  local chars = {}
  for ch in name:gmatch("[%z\1-\127\194-\244][\128-\191]*") do chars[#chars + 1] = ch end -- (letters, not bytes)
  if #chars > F.TITLE_ZONE_CHARS then name = table.concat(chars, "", 1, F.TITLE_ZONE_CHARS - 1) .. "..." end
  return Format(L["Farming targets - %s"], name)
end

function F.ShowPlan(plan)
  plan.rows = plan.rows or F.Rows(plan.pool) -- (more items than rows: the rest, the fewest nodes, on All)
  plan.pick = 1
  F.plan = plan
  F.MakePlanWindow()
  if win.SetWindowTitle then win:SetWindowTitle(F.PlanTitle(plan.pool)) end
  Refresh()
  if ns.CenterOnMap then ns.CenterOnMap(win) end
  win:Show()
  return win
end

-- The progress bar clicked: the window for the loop running, its targets as set (Set Targets makes it again).
function F.ShowTargetWindow()
  local s = F.Session()
  if not (s and s.pool and s.pool[1]) then return nil end
  local rows = F.Rows(s.pool)
  for _, r in ipairs(rows) do
    r.on = Included(s, r.key)
    for _, t in ipairs(Targets(s) or {}) do
      if t.key == r.key then r.n = t.n end
    end
  end
  return F.ShowPlan({ pool = s.pool, rows = rows, bar = true })
end
function F.TargetWindow() return win end

-- The controller, the window up (Pad.lua asks first): D-pad up and down pick a row, left and right its count less or
-- more (from 5 down: All), X its checkbox, A starts, B cancels. A question up is the pad's own as ever (nil: not ours).
function F.PadRun(has)
  if not (win and win:IsShown() and F.plan) then return nil end
  local P = ns.Pad
  if P and P.Question and P.Question() then return nil end
  local i = F.plan.pick
  if has.panUp then F.Step(-1) return true end
  if has.panDown then F.Step(1) return true end
  if has.panLeft then F.Bump(i, -F.TARGET_STEP) return true end
  if has.panRight then F.Bump(i, F.TARGET_STEP) return true end
  if has.remove then F.Toggle(i) return true end
  if has.back then F.CancelPlan() return true end
  if has.select or has.yes or has.click then F.StartPlan() return true end
  return true -- (the map's own controls wait while it's up)
end
