-- Map icons that would cover each other: stacked, or spread apart when only a few (item 253, Kooki3z 2026-12-09).
-- Zoomed out over Elwynn, Stormwind's trainers and services piled on each other at the gate and Goldshire's overlapped.
-- The first builds spread every crowd out round its spot; zoomed out to a zone or the continent that filled the land
-- with an even grid of cave icons and dots ("we can't have the map just look like a grid of cave icons, if needed
-- stack and put a number in the bottom right of the icon until zoomed in enough"). Now:
--
-- - The same place twice (one kind and name within SAME_YD on one level: the client's map POIs come in a copy for each
--   state of a tower, Plaguewood Tower 7 times) is drawn once, at every zoom. Never counted in a stack.
-- - Icons near each other are grouped round leaders (the most important first): touching one (town zoom and closer,
--   TOWN_YD), or within ZONE_LINK times their size of it (further out). Leaders are never that near each other, so a
--   zone shows at most one icon in a few icon widths: never a field of them.
-- - A group of 2 to SPREAD_MAX at town zoom or closer is spread apart: each in the free place nearest its own spot, never
--   more than MAX_MOVE icon steps off, with a small dot on its true spot. One that finds no room: the group is stacked.
-- - Any other group is stacked: one icon, its most important kind's (KIND_RANK; then kind, name and spot), on its own
--   spot, with the group's count in its bottom-right corner (white, outlined, as an item stack's). Its tooltip names
--   the others; a click zooms in on it. Zoomed in, the group comes apart into single icons again.
-- - Never moved or stacked: flight masters, docks, the map pin, stairs, ways out, cities (route ends and rides: the
--   route's lines are drawn to them) and any icon that is a stop (`stopOf`).
-- - Only where icons are drawn: a button moves or hides, never what it stands for. Its world spot (`wx`, `wy`), and so
--   routes, distances, a double-click's stop and "nearest", are the true one.
-- - Map Layers > Icon stack (`iconStack`, off by default: Kooki3z 2026-12-10, "a toggle option off by default"): off,
--   only the same place twice is drawn once (a fix of the data, always on); no spread, no stack, no dot.
-- - When: only as the icons are gathered and placed (GPSFrame's DrawPois: zoomed, turned, panned past ICON_PAN_PX, or
--   the icons changed), never per frame. Grid buckets (cells a group's reach wide: an icon is checked against the 3x3
--   cells round it only), O(n) for icons over the map. Nothing depends on where on the screen a spot is, only on the
--   spots' distances: a pan, which moves them all alike, groups and lays them out the same.
local _, ns = ...
local L = ns.L or setmetatable({}, { __index = function(_, k) return k end }) -- (the game's language: Locales.lua)
local Format = ns.Format or string.format

local S = {}
ns.IconSpread = S

S.GAP = 2 -- UI units between two icons spread apart
S.SAME_YD = 30 -- one kind and name this near on one level: the same place
S.TOWN_YD = 600 -- yards from the map's middle to its edge (at the reference size): town zoom or closer
S.ZONE_LINK = 3 -- further out than TOWN_YD: icons within this many times their size are one group
S.SPREAD_MAX = 4 -- a group of at most this many, at town zoom or closer, is spread apart, not stacked
S.MAX_MOVE = 1.5 -- a spread icon goes at most this many of its steps (its size and the gap) from its true spot
S.REACH = 5 -- the places it tries: out to sqrt(REACH) steps round its group grid's point nearest its spot
S.DOT_MIN = 4 -- UI units: a spread icon moved further than this from its spot leaves a dot there
S.DOT_SIZE = 4 -- UI units across
S.TIP_NAMES = 15 -- a stack's tooltip names this many of the others
S.ZOOM_STEPS = 5 -- a stack's click: zoomed in this many of the wheel's notches
-- GPSFrame's icon kinds (DrawPois' p[1]) that may move or stack: 2 points of interest, 4 map layers' marks (quests,
-- city places, herbs and ore, search results), 6 dungeon entrances, 7 bosses, 11 caves, 12 the player's pins, 16 an
-- inside map's NPCs
S.MOVABLE = { [2] = true, [4] = true, [6] = true, [7] = true, [11] = true, [12] = true, [16] = true }
-- which kind a stack shows (lower first): the player's own pins, dungeons, bosses, NPCs, marks (quests, city places),
-- points of interest, caves
S.KIND_RANK = { [12] = 1, [6] = 2, [7] = 3, [16] = 4, [4] = 5, [2] = 6, [11] = 7 }

S.on = true -- (the tests turn it off for the "before": nothing done at all, as main)

-- Map Layers > Icon stack (Options' `iconStack`): stacks and spreads; off, the same place twice is still drawn once.
function S.Stacking()
  local st = ns.settings and ns.settings.gps
  return st ~= nil and st.iconStack == true
end
S.checks = 0 -- the last layout's rect checks (the tests: the cost stays bounded)
S.moved, S.stacks, S.dups = 0, 0, 0 -- the last layout's icons spread off their spot, stacks, places drawn once

-- The square grid's points round the middle, nearest first (then from the top round clockwise): the places a spread
-- icon tries in order.
local SLOTS = {}
do
  local r = 3
  for i = -r, r do
    for j = -r, r do
      if i * i + j * j <= S.REACH then SLOTS[#SLOTS + 1] = { i, j, i * i + j * j, math.atan2(i, j) } end
    end
  end
  table.sort(SLOTS, function(a, b)
    if a[3] ~= b[3] then return a[3] < b[3] end
    if a[4] ~= b[4] then return a[4] < b[4] end
    return a[1] < b[1]
  end)
end

local abs, max, floor = math.abs, math.max, math.floor

local function Overlap(ax, ay, aw, ah, bx, by, bw, bh, pad)
  return abs(ax - bx) < (aw + bw) / 2 + pad and abs(ay - by) < (ah + bh) / 2 + pad
end

-- The order icons are taken in: by kind, name and true spot (the first of a place drawn once, a spread's order).
local function Before(a, b)
  if (a.kind or 0) ~= (b.kind or 0) then return (a.kind or 0) < (b.kind or 0) end
  local an, bn = tostring(a.name or ""), tostring(b.name or "")
  if an ~= bn then return an < bn end
  if (a.wx or 0) ~= (b.wx or 0) then return (a.wx or 0) < (b.wx or 0) end
  if (a.wy or 0) ~= (b.wy or 0) then return (a.wy or 0) < (b.wy or 0) end
  if a.x ~= b.x then return a.x < b.x end
  return a.y < b.y
end
-- A stack's icon: its most important kind's, then as Before.
local function Leads(a, b)
  local ra, rb = S.KIND_RANK[a.kind] or 9, S.KIND_RANK[b.kind] or 9
  if ra ~= rb then return ra < rb end
  return Before(a, b)
end

-- Grid buckets of rects (x, y, w, h) no wider than `cell`.
local function NewGrid(cell) return { cell = cell } end
local function GridAdd(grid, r)
  local cell = grid.cell
  local gx, gy = floor(r.x / cell), floor(r.y / cell)
  local col = grid[gx]
  if not col then col = {} grid[gx] = col end
  local list = col[gy]
  if not list then list = {} col[gy] = list end
  list[#list + 1] = r
end
-- whether (x, y, w, h) overlaps a rect in `grid` (by `pad`)
local function GridHits(grid, x, y, w, h, pad)
  local cell = grid.cell
  local gx, gy = floor(x / cell), floor(y / cell)
  for cx = gx - 1, gx + 1 do
    local col = grid[cx]
    if col then
      for cy = gy - 1, gy + 1 do
        local list = col[cy]
        if list then
          for k = 1, #list do
            local r = list[k]
            S.checks = S.checks + 1
            if Overlap(x, y, w, h, r.x, r.y, r.w, r.h, pad) then return true end
          end
        end
      end
    end
  end
  return false
end

-- Lays out `items` ({ x, y, w, h, fixed, kind, name, wx, wy, level }: x and y the true spot on the layer, w and h the
-- icon's size, in UI units; wx, wy and level the world's spot). `zoomYd`: yards from the map's middle to its edge at
-- the reference size. Each item gets sx, sy (where it's drawn), hidden (not drawn: in a stack, or `dup`, the same place
-- drawn once already), and a stack's icon `stack` (the others in it, Leads order). Returns the stacks' icons.
-- `dupsOnly`: only the same place twice hidden (Icon stack off).
function S.Layout(items, zoomYd, gap, dupsOnly)
  gap = gap or S.GAP
  S.checks, S.moved, S.stacks, S.dups = 0, 0, 0, 0
  local n = #items
  local stacks = {}
  local town = (zoomYd or 0) <= S.TOWN_YD
  local link = town and 1 or S.ZONE_LINK
  for i = 1, n do
    local it = items[i]
    it.sx, it.sy, it.hidden, it.dup, it.stack, it.index = it.x, it.y, nil, nil, nil, i
  end
  if n < 2 then return stacks end
  -- 1. the same place twice: one kind and name within SAME_YD on one level (by name: few each)
  local byName = {}
  for i = 1, n do
    local it = items[i]
    if not it.fixed and it.name ~= nil and it.wx then
      local key = tostring(it.kind) .. "\0" .. tostring(it.name) .. "\0" .. tostring(it.level)
      local list = byName[key]
      if not list then list = {} byName[key] = list end
      list[#list + 1] = it
    end
  end
  local same2 = S.SAME_YD * S.SAME_YD
  for _, list in pairs(byName) do
    if #list > 1 then
      table.sort(list, Before)
      local kept = {}
      for _, it in ipairs(list) do
        local dup = false
        for _, k in ipairs(kept) do
          S.checks = S.checks + 1
          if (k.wx - it.wx) ^ 2 + (k.wy - it.wy) ^ 2 <= same2 then dup = true break end
        end
        if dup then
          it.dup, it.hidden = true, true
          S.dups = S.dups + 1
        else
          kept[#kept + 1] = it
        end
      end
    end
  end
  if dupsOnly then return stacks end
  -- 2. groups, round leaders: in the stacks' order (Leads: the most important kinds first, then kind, name and spot),
  -- an icon within `link` times their size of a leader joins the nearest; else it leads a group of its own. Leaders are
  -- never that near each other (no chain of icons running across a zone into one group), so a zone shows at most one
  -- icon in a few icon widths; the order depends on the icons alone, not where the view is.
  local cell = 4
  local free = {}
  for i = 1, n do
    local it = items[i]
    if not it.fixed and not it.dup then
      free[#free + 1] = it
      cell = max(cell, link * it.w + gap, link * it.h + gap)
    end
  end
  table.sort(free, Leads)
  local leaders = NewGrid(cell)
  local groups, order = {}, {}
  for _, it in ipairs(free) do
    local gx, gy = floor(it.x / cell), floor(it.y / cell)
    local best, bestD
    for cx = gx - 1, gx + 1 do
      local col = leaders[cx]
      if col then
        for cy = gy - 1, gy + 1 do
          local list = col[cy]
          if list then
            for k = 1, #list do
              local o = list[k]
              S.checks = S.checks + 1
              local dx, dy = abs(it.x - o.x), abs(it.y - o.y)
              if dx < link * (it.w + o.w) / 2 and dy < link * (it.h + o.h) / 2 then
                local d = dx * dx + dy * dy
                if not bestD or d < bestD then best, bestD = o, d end
              end
            end
          end
        end
      end
    end
    if best then
      local g = groups[best]
      g[#g + 1] = it
    else
      GridAdd(leaders, it)
      groups[it] = { it }
      order[#order + 1] = it
    end
  end
  -- 3. what stays where it is: the fixed icons, those alone, and each stack's icon
  local placed = NewGrid(max(cell, 4))
  local spreads = {}
  for i = 1, n do
    local it = items[i]
    if it.fixed then GridAdd(placed, { x = it.x, y = it.y, w = it.w, h = it.h }) end
  end
  local function Stack(g)
    table.sort(g, Leads)
    local lead = g[1]
    lead.stack = {}
    for k = 2, #g do
      g[k].hidden = true
      lead.stack[#lead.stack + 1] = g[k]
    end
    GridAdd(placed, { x = lead.x, y = lead.y, w = lead.w, h = lead.h })
    stacks[#stacks + 1] = lead
    S.stacks = S.stacks + 1
  end
  for _, lead in ipairs(order) do
    local g = groups[lead]
    if #g == 1 then
      GridAdd(placed, { x = g[1].x, y = g[1].y, w = g[1].w, h = g[1].h })
    elseif town and #g <= S.SPREAD_MAX then
      table.sort(g, Before)
      spreads[#spreads + 1] = g
    else
      Stack(g)
    end
  end
  -- 4. the few at town zoom: spread apart, each in the free place nearest its spot on its group's grid (from its first
  -- icon's spot, a step as wide as its widest), never more than MAX_MOVE of its own steps off; else stacked after all
  table.sort(spreads, function(a, b) return Before(a[1], b[1]) end)
  for _, g in ipairs(spreads) do
    local step = 0
    for _, it in ipairs(g) do step = max(step, it.w + gap, it.h + gap) end
    local ax, ay = g[1].x, g[1].y
    local got = {}
    for _, it in ipairs(g) do
      local gx = ax + floor((it.x - ax) / step + 0.5) * step
      local gy = ay + floor((it.y - ay) / step + 0.5) * step
      local maxd = S.MAX_MOVE * (max(it.w, it.h) + gap)
      local found
      for _, slot in ipairs(SLOTS) do
        local sx, sy = gx + slot[1] * step, gy + slot[2] * step
        local dx, dy = sx - it.x, sy - it.y
        if dx * dx + dy * dy <= maxd * maxd + 1e-6 and not GridHits(placed, sx, sy, it.w, it.h, gap / 2) then
          local r = { x = sx, y = sy, w = it.w, h = it.h }
          GridAdd(placed, r)
          got[#got + 1] = r
          it.sx, it.sy = sx, sy
          found = true
          break
        end
      end
      if not found then break end
    end
    if #got == #g then
      for _, it in ipairs(g) do
        if it.sx ~= it.x or it.sy ~= it.y then S.moved = S.moved + 1 end
      end
    else
      -- (no room for one of them: the places taken given back, the group stacked)
      for _, r in ipairs(got) do r.x, r.y, r.w, r.h = 1e9, 1e9, 0, 0 end
      for _, it in ipairs(g) do it.sx, it.sy = it.x, it.y end
      Stack(g)
    end
  end
  return stacks
end

---------------------------------------------------------------------------
-- On the map (GPSFrame's DrawPois, after its icons are placed at their true spots)
---------------------------------------------------------------------------
local dots = {}
S.dots = dots -- (the tests)

local function Dot(layer, i)
  local t = dots[i]
  if not t then
    t = layer:CreateTexture(nil, "ARTWORK")
    t:SetColorTexture(1, 0.85, 0.3, 0.9)
    dots[i] = t
  end
  return t
end

-- A stack's tooltip, after the icon's own: the others in it, and its click.
function S.StackTip(self)
  local list = self.spreadStack
  if not list or GameTooltip:GetOwner() ~= self then return end
  GameTooltip:AddLine(Format(L["%d more here"], #list), 1, 1, 1)
  for i = 1, math.min(#list, S.TIP_NAMES) do
    GameTooltip:AddLine(tostring(list[i].name or "?"), 0.8, 0.8, 0.8)
  end
  if #list > S.TIP_NAMES then GameTooltip:AddLine(Format(L["%d more not shown"], #list - S.TIP_NAMES), 0.6, 0.6, 0.6) end
  ns.TipAction(GameTooltip, L["Click: zoom in here"])
  GameTooltip:Show()
end

-- A stack's click: the map zoomed in on it (G.WheelAt, as the wheel there: the spot stays put), till it comes apart.
function S.StackClick(self)
  local G = ns.GPS
  if not (G and G.WheelAt and G.ZOOM_STEP) then return end
  local layer = self:GetParent()
  local ox, oy = 0, 0
  if layer and layer.GetPoint then
    local _, _, _, x, y = layer:GetPoint(1)
    ox, oy = tonumber(x) or 0, tonumber(y) or 0
  end
  if GameTooltip and GameTooltip.GetOwner and GameTooltip:GetOwner() == self then GameTooltip:Hide() end
  G.WheelAt((1 / G.ZOOM_STEP) ^ S.ZOOM_STEPS, (self.spreadX or 0) + ox, (self.spreadY or 0) + oy)
end

-- The button's own scripts kept: a stack's tooltip lines after its own, its left click a zoom (once a button).
local function Hook(b)
  if b.spreadHooked then return end
  b.spreadHooked = true
  b:HookScript("OnEnter", S.StackTip)
  local click = b:GetScript("OnClick")
  b:SetScript("OnClick", function(self, button, ...)
    if self.spreadStack and button == "LeftButton" and not (IsShiftKeyDown and IsShiftKeyDown())
        and not (IsControlKeyDown and IsControlKeyDown()) then
      return S.StackClick(self)
    end
    if click then return click(self, button, ...) end
  end)
  b.spreadCount = b:CreateFontString(nil, "OVERLAY", "NumberFontNormal")
  b.spreadCount:SetPoint("BOTTOMRIGHT", b, "BOTTOMRIGHT", 3, -2)
  b.spreadCount:SetTextColor(1, 1, 1)
end

local function Clear(b)
  b.spreadMoved, b.spreadHidden, b.spreadDup, b.spreadStack = nil, nil, nil, nil
  if b.spreadCount then b.spreadCount:Hide() end
end

-- `buttons[1..n]`: the icons just placed on `layer` (each with spreadX, spreadY: its true spot on the layer; spreadW,
-- spreadH: its size; spreadSnap: placed on whole pixels; kind, name, wx, wy, level, stopOf, dock). `zoom`: the view's
-- yards from its middle to its edge.
local laid = {}
function S.Apply(layer, buttons, n, zoom)
  local G = ns.GPS
  local nd = 0
  for i = #laid, 1, -1 do laid[i] = nil end
  if not (S.on and n and n > 1) then
    for i = 1, n or 0 do Clear(buttons[i]) end
  else
    for i = 1, n do
      local b = buttons[i]
      -- (laid out again over the same buttons, not placed afresh: those it hid or moved last time taken as they were)
      if b.spreadX and (b:IsShown() or b.spreadHidden) then
        laid[#laid + 1] = { x = b.spreadX, y = b.spreadY, w = b.spreadW or 16, h = b.spreadH or 16, kind = b.kind,
          name = b.name, wx = b.wx, wy = b.wy, level = b.level, button = b,
          fixed = not S.MOVABLE[b.kind] or b.stopOf ~= nil or b.dock ~= nil }
      else
        Clear(b)
      end
    end
    local zs = G and G.ZoomScale and G.ZoomScale() or 1
    S.Layout(laid, (zoom or 0) / math.max(zs, 1e-6), nil, not S.Stacking())
    for _, it in ipairs(laid) do
      local b = it.button
      local moved = not it.hidden and (it.sx ~= it.x or it.sy ~= it.y)
      if it.hidden then
        b:Hide()
      elseif b.spreadHidden then
        b:Show()
      end
      b.spreadHidden = it.hidden or nil
      b.spreadDup = it.dup or nil -- (the same place drawn once already: in no stack)
      if moved or b.spreadMoved then
        local sx, sy = it.sx, it.sy
        if b.spreadSnap and G and G.SnapPoint then sx, sy = G.SnapPoint(layer, sx, sy) end
        b:ClearAllPoints()
        b:SetPoint("CENTER", layer, "CENTER", sx, sy)
      end
      b.spreadMoved = moved or nil
      if moved then
        local dx, dy = it.sx - it.x, it.sy - it.y
        if dx * dx + dy * dy > S.DOT_MIN * S.DOT_MIN then
          nd = nd + 1
          local t = Dot(layer, nd)
          t:SetSize(S.DOT_SIZE, S.DOT_SIZE)
          t:ClearAllPoints()
          t:SetPoint("CENTER", layer, "CENTER", it.x, it.y)
          t:SetAlpha(b.GetAlpha and b:GetAlpha() or 1)
          t:Show()
        end
      end
      if it.stack then
        Hook(b)
        local list = {}
        for k, o in ipairs(it.stack) do list[k] = { name = o.name, kind = o.kind, wx = o.wx, wy = o.wy } end
        b.spreadStack = list
        b.spreadCount:SetText(#list + 1)
        b.spreadCount:Show()
      else
        b.spreadStack = nil
        if b.spreadCount then b.spreadCount:Hide() end
      end
    end
  end
  for i = (n or 0) + 1, #buttons do Clear(buttons[i]) end -- (the pool's unused ones: hidden by DrawPois, no flags)
  for i = nd + 1, #dots do dots[i]:Hide() end
end
