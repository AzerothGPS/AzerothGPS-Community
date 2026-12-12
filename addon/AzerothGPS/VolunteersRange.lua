-- Data volunteers: an NPC's spot from the range checks walked past (1.4.6, Kooki3z 2026-12-02: "use spell range to
-- lock down NPC positions"). The game gives no NPC's position, only whether it's within a distance of the player: the
-- client's interact checks (CheckInteractDistance) and the character's own spells' ranges (IsSpellInRange: each known
-- spell with a range and no minimum, one per distance; a hostile NPC answers to attacks, a friendly one to heals and
-- buffs, a spell that doesn't apply answers nothing and is skipped). Together a ladder of distances ("inside 10",
-- "outside 28"...), the ones this character has.
--
-- While an NPC looked at (targeted, under the mouse, its window open) stays so and the player moves, the ladder is
-- checked a few times a second (RANGE_EVERY; out of combat only, stopped the moment it isn't needed). Each time a
-- distance's answer changes, the player's spot before and after with what each said is kept: the NPC was inside that
-- ring around one spot and outside it around the other. When the look ends (RANGE_FOR at most), the NPC's spot is the
-- one that best fits every ring (a grid search over the smallest ring's square: the least squared misses, then the
-- middle of the spots fitting as well within RANGE_TOL), its precision the farthest of those spots from it. A spell's
-- range counts to the edge of the NPC and the player (RANGE_REACH, ~1.5 yd), the interact checks between centers.
-- Nothing when the rings disagree (a moving NPC), the NPC moved (GetUnitSpeed), or no ring had it inside; a solved
-- spot far from the last one solved for that NPC (patrols) is left out. The player's movement is never touched.
-- Only the client's own checks, each in a pcall: a client where one answers nothing just has a shorter ladder.
--
-- More rings from range-check items asked by id, not carried (1.4.11; HeightBand's items: HB.KnownItems, HB.ItemInRange):
-- only once the client has proven it answers for items not owned (HB.UnownedWorks), only items whose range it knows
-- (one not loaded yet is no ring, and no "outside"), never in combat. Their ranges count like a spell's, to the edges
-- (RANGE_REACH). One test a distance: the interact check's, else the spells', else the items'.
local _, ns = ...
local V = ns.Volunteers
if not V then return end

V.RANGE_EVERY = 0.25 -- (seconds between checks while watching)
V.RANGE_FOR = 30 -- (a look watched this long at most)
V.RANGE_REACH = 1.5 -- (yards a spell's range reaches past the centers: the NPC's and the player's size)
V.RANGE_MAX_OBS = 80
V.RANGE_GRID = 0.5 -- (the search's step; RANGE_GRID_WIDE over a square wider than RANGE_WIDE)
V.RANGE_GRID_WIDE = 1
V.RANGE_WIDE = 40
V.RANGE_TOL = 0.5 -- (squared yards: the spots fitting this near the best one are as good)
V.RANGE_BAD = 4 -- (squared yards of miss per ring at the best spot: the rings disagree, nothing solved)
V.RANGE_MIN_MOVE = 3 -- (yards the player must have moved over the look for a solve)
V.RANGE_PATROL_YD = 6 -- (a solve this much farther than both precisions from the last: a patrol, left out)
V.RANGE_MAX_YD = 45
-- (the interact checks' distances, center to center, the classic client's)
V.INTERACT_RANGES = { { i = 3, d = 9.9 }, { i = 2, d = 11.1 }, { i = 4, d = 28 } }

local function Safe(fn, ...)
  if type(fn) ~= "function" then return nil end
  local ok, a, b = pcall(fn, ...)
  if not ok or (ns.IsSecret and (ns.IsSecret(a) or ns.IsSecret(b))) then return nil end
  return a, b
end
local function InCombat()
  return ns.inCombat or (InCombatLockdown and InCombatLockdown()) or (UnitAffectingCombat and UnitAffectingCombat("player"))
    or false
end

-- The character's spells with a range and no minimum: { { id, name, d } }, the newest client's spellbook or the
-- classic one's. A spell's range from the game (C_Spell.GetSpellInfo or GetSpellInfo).
local function SpellRange(id)
  local CS = C_Spell
  if CS and CS.GetSpellInfo then
    local info = Safe(CS.GetSpellInfo, id)
    if type(info) == "table" then return info.name, info.minRange, info.maxRange end
  end
  if GetSpellInfo then
    local ok, name, _, _, _, minR, maxR = pcall(GetSpellInfo, id)
    if ok then return name, minR, maxR end
  end
end
function V.RangeSpells()
  local ids = {}
  local SB = C_SpellBook
  if SB and SB.GetNumSpellBookSkillLines and SB.GetSpellBookSkillLineInfo and SB.GetSpellBookItemInfo then
    local bank = Enum and Enum.SpellBookSpellBank and Enum.SpellBookSpellBank.Player or 0
    for line = 1, Safe(SB.GetNumSpellBookSkillLines) or 0 do
      local li = Safe(SB.GetSpellBookSkillLineInfo, line)
      if type(li) == "table" then
        for slot = (li.itemIndexOffset or 0) + 1, (li.itemIndexOffset or 0) + (li.numSpellBookItems or 0) do
          local it = Safe(SB.GetSpellBookItemInfo, slot, bank)
          if type(it) == "table" and not it.isPassive and (it.spellID or it.actionID) then
            ids[#ids + 1] = it.spellID or it.actionID
          end
        end
      end
    end
  elseif GetNumSpellTabs and GetSpellTabInfo and GetSpellBookItemInfo then
    for tab = 1, Safe(GetNumSpellTabs) or 0 do
      local ok, _, _, offset, count = pcall(GetSpellTabInfo, tab)
      if ok and offset and count then
        for slot = offset + 1, offset + count do
          local kind, id = Safe(GetSpellBookItemInfo, slot, "spell")
          if kind == "SPELL" and id and not (IsPassiveSpell and Safe(IsPassiveSpell, id)) then ids[#ids + 1] = id end
        end
      end
    end
  end
  local out = {}
  for _, id in ipairs(ids) do
    local name, minR, maxR = SpellRange(id)
    if type(name) == "string" and type(maxR) == "number" and maxR > 0 and maxR <= V.RANGE_MAX_YD
      and (minR or 0) <= 0 then
      out[#out + 1] = { id = id, name = name, d = maxR }
    end
  end
  return out
end
-- A spell's answer for `unit`: true (in range), false, or nil (it doesn't apply to that unit, or no answer).
local function SpellIn(sp, unit)
  local CS = C_Spell
  if CS and CS.IsSpellInRange then
    local v = Safe(CS.IsSpellInRange, sp.id, unit)
    if v ~= nil then return v == true or v == 1 end
  end
  if IsSpellInRange then
    local v = Safe(IsSpellInRange, sp.name, unit)
    if v == 1 or v == true then return true end
    if v == 0 or v == false then return false end
  end
  return nil
end

-- The items asked by id now: HeightBand's known ones once they're proven to answer, else none (no client call: the
-- list is kept there), and a stamp that changes with it.
local function Items()
  local HB = ns.HeightBand
  if not (HB and HB.UnownedWorks == true and HB.KnownItems and HB.ItemInRange) then return nil, -1 end
  local ok, items = pcall(HB.KnownItems)
  if not ok or type(items) ~= "table" then return nil, -1 end
  return items, HB.knownStamp or 0
end

-- The ladder: { { d (yards, center to center), test(unit) -> true/false/nil } }, nearest first. Made again when the
-- spells change (SPELLS_CHANGED), the items asked by id do (proven, loaded), or after a while.
local ladder, ladderAt, ladderItems
function V.RangeLadder()
  local now = GetTime()
  local items, stamp = Items()
  if ladder and ladderAt and now - ladderAt < 300 and ladderItems == stamp then return ladder end
  local list = {}
  for _, c in ipairs(V.INTERACT_RANGES) do
    local i = c.i
    list[#list + 1] = { d = c.d, src = "i" .. i, test = function(unit)
      if not CheckInteractDistance then return nil end
      local ok, v = pcall(CheckInteractDistance, unit, i)
      if not ok or (ns.IsSecret and ns.IsSecret(v)) then return nil end
      return v and true or false
    end }
  end
  local by = {}
  for _, sp in ipairs(V.RangeSpells()) do
    local d = sp.d + V.RANGE_REACH
    local key = string.format("%.1f", d)
    if not by[key] then
      by[key] = { d = d, src = "s", spells = {} }
      list[#list + 1] = by[key]
    end
    local e = by[key]
    if #e.spells < 4 then e.spells[#e.spells + 1] = sp end -- (a hostile one's and a friendly one's both)
  end
  -- (the items by id: a distance the spells have already gets them as the spells' fallback, one test a distance)
  for _, it in ipairs(items or {}) do
    local d = it.r + V.RANGE_REACH
    if d <= V.RANGE_MAX_YD + V.RANGE_REACH then
      local key = string.format("%.1f", d)
      if not by[key] then
        by[key] = { d = d, src = "t", spells = {} }
        list[#list + 1] = by[key]
      end
      local e = by[key]
      e.items = e.items or {}
      if #e.items < 2 then e.items[#e.items + 1] = it.id end
    end
  end
  local HB = ns.HeightBand
  for _, e in ipairs(list) do
    if e.spells then
      local spells, ids = e.spells, e.items
      e.test = function(unit)
        for _, sp in ipairs(spells) do
          local v = SpellIn(sp, unit)
          if v ~= nil then return v end
        end
        for _, id in ipairs(ids or {}) do
          local v = HB.ItemInRange(id, unit)
          if v ~= nil then return v end
        end
        return nil
      end
    end
  end
  table.sort(list, function(a, b) return a.d < b.d end)
  ladder, ladderAt, ladderItems = list, now, stamp
  return list
end
function V.RangeReset() ladder, ladderAt, ladderItems = nil, nil, nil end

-- The nearest distance `unit` is inside by the ladder, or nil.
function V.RangeInside(unit)
  for _, e in ipairs(V.RangeLadder()) do
    if e.test(unit) == true then return math.ceil(e.d) end
  end
  return nil
end

-- The NPC's spot from `obs` ({ x, y, r, inside }): x, y, precision (yards), or nil. A grid search over the smallest
-- inside ring's square (narrowed by the other inside rings'): each spot's misses squared summed, the best, the spots
-- within RANGE_TOL of it, their middle and how far the farthest is.
function V.RangeSolve(obs)
  local box
  for _, o in ipairs(obs) do
    if o.inside then
      local b = { o.x - o.r, o.y - o.r, o.x + o.r, o.y + o.r }
      if not box then box = b else
        box = { math.max(box[1], b[1]), math.max(box[2], b[2]), math.min(box[3], b[3]), math.min(box[4], b[4]) }
      end
    end
  end
  if not box then return nil end
  if box[1] > box[3] or box[2] > box[4] then return nil end -- (inside rings that don't meet: it moved)
  local wide = math.max(box[3] - box[1], box[4] - box[2]) > V.RANGE_WIDE
  local g = wide and V.RANGE_GRID_WIDE or V.RANGE_GRID
  local cells, best = {}, math.huge
  for x = box[1], box[3] + 1e-6, g do
    for y = box[2], box[4] + 1e-6, g do
      local cost = 0
      for _, o in ipairs(obs) do
        local d = math.sqrt((x - o.x) ^ 2 + (y - o.y) ^ 2)
        local miss = o.inside and (d - o.r) or (o.r - d)
        if miss > 0 then cost = cost + miss * miss end
      end
      cells[#cells + 1] = { x, y, cost }
      if cost < best then best = cost end
    end
  end
  if best == math.huge or best > V.RANGE_BAD * #obs then return nil end
  local sx, sy, n = 0, 0, 0
  for _, c in ipairs(cells) do
    if c[3] <= best + V.RANGE_TOL then sx, sy, n = sx + c[1], sy + c[2], n + 1 end
  end
  local mx, my = sx / n, sy / n
  local far = 0
  for _, c in ipairs(cells) do
    if c[3] <= best + V.RANGE_TOL then
      far = math.max(far, math.sqrt((c[1] - mx) ^ 2 + (c[2] - my) ^ 2))
    end
  end
  local prec = math.max(1, math.min(100, math.ceil(far + g / 2)))
  return mx, my, prec
end

-- The look watched: { guid, id, unit, name, level, react, w, obs, states, px, py, t0, moved }.
local watch, ticker
local lastSolved = {} -- (the last spot solved per NPC this session: patrols)
V.rangeLastSolved = lastSolved

local function StopTicker()
  if ticker and ticker.Cancel then pcall(ticker.Cancel, ticker) end
  ticker = nil
end
local function UnitOf(guid)
  for _, u in ipairs({ "target", "mouseover", "npc" }) do
    if Safe(UnitGUID, u) == guid then return u end
  end
  return nil
end

-- A look begins (V.Note: an NPC targeted, under the mouse or its window open): watched, unless one is already.
function V.RangeWatch(unit, guid, id)
  if not V.On() or InCombat() then return false end
  if watch and watch.guid == guid then return true end
  if watch then V.RangeFinish() end
  local w = V.Here and V.Here()
  if not w then return false end
  local name = Safe(UnitName, unit)
  if type(name) ~= "string" or name == "" then return false end
  watch = { guid = guid, id = id, name = name, level = Safe(UnitLevel, unit), react = Safe(UnitReaction, unit, "player"),
    w = w, obs = {}, states = {}, t0 = GetTime() }
  V.RangeSample()
  if watch and C_Timer and C_Timer.NewTicker and not ticker then
    ticker = C_Timer.NewTicker(V.RANGE_EVERY, function() pcall(V.RangeSample) end)
  end
  return true
end
function V.RangeWatching() return watch end

-- One check of the ladder (the ticker's): a changed answer keeps the spots before and after.
function V.RangeSample()
  local wt = watch
  if not wt then return StopTicker() end
  local unit = UnitOf(wt.guid)
  if not unit or InCombat() or not V.On() or GetTime() - wt.t0 > V.RANGE_FOR then return V.RangeFinish() end
  local x, y, cont = ns.Geo.RealPlayerWorld()
  if not x or cont ~= wt.w.cont then return V.RangeFinish() end
  local speed = Safe(GetUnitSpeed, unit)
  if type(speed) == "number" and speed > 0 then wt.moved = true end
  wt.minX = math.min(wt.minX or x, x)
  wt.maxX = math.max(wt.maxX or x, x)
  wt.minY = math.min(wt.minY or y, y)
  wt.maxY = math.max(wt.maxY or y, y)
  for _, e in ipairs(V.RangeLadder()) do
    local v = e.test(unit)
    local i = e.d -- (by distance: a ladder made again mid-look keeps each ring's last answer)
    if v ~= nil and #wt.obs < V.RANGE_MAX_OBS then
      local was = wt.states[i]
      if was == nil then
        wt.obs[#wt.obs + 1] = { x = x, y = y, r = e.d, inside = v }
      elseif was.v ~= v then
        if was.x ~= x or was.y ~= y then wt.obs[#wt.obs + 1] = { x = was.x, y = was.y, r = e.d, inside = was.v } end
        wt.obs[#wt.obs + 1] = { x = x, y = y, r = e.d, inside = v }
      end
      wt.states[i] = { v = v, x = x, y = y }
    end
  end
  return true
end

-- The look over: the NPC's spot solved and noted (V.Sight keeps the most precise), or nothing. The spot or nil.
function V.RangeFinish()
  StopTicker()
  local wt = watch
  watch = nil
  if not wt or wt.moved or not V.On() then return nil end
  local moved = wt.minX and math.max(wt.maxX - wt.minX, wt.maxY - wt.minY) or 0
  if moved < V.RANGE_MIN_MOVE then return nil end
  local x, y, prec = V.RangeSolve(wt.obs)
  if not x then return nil end
  -- (the debug log: the solve's precision, its rings and whether items by id were among them; the NPC's id, no names)
  if ns.Debug and ns.Debug.Log then
    local items = 0
    for _, e in ipairs(ladder or {}) do if e.items then items = items + 1 end end
    pcall(ns.Debug.Log, "volunteer spot", { npc = wt.id, prec = prec, rings = #wt.obs, itemRings = items })
  end
  local last = lastSolved[wt.id]
  lastSolved[wt.id] = { x = x, y = y, prec = prec, cont = wt.w.cont }
  if last and last.cont == wt.w.cont
    and math.sqrt((last.x - x) ^ 2 + (last.y - y) ^ 2) > last.prec + prec + V.RANGE_PATROL_YD then
    return nil -- (somewhere else than last time: it walks about)
  end
  V.Sight(wt.id, wt.name, wt.level, wt.react, prec, wt.w, x, y, { rings = #wt.obs })
  return x, y, prec
end
function V.RangeStop()
  StopTicker()
  watch = nil
end

-- (with the volunteers' events: the ladder made again when the spells change; a look given up when turned off)
local rangeFrame
local baseRefresh = V.Refresh
function V.Refresh(...)
  local r = baseRefresh(...)
  if not CreateFrame then return r end
  rangeFrame = rangeFrame or CreateFrame("Frame")
  rangeFrame:UnregisterAllEvents()
  if not V.On() then
    V.RangeStop()
    return r
  end
  for _, ev in ipairs({ "SPELLS_CHANGED", "PLAYER_REGEN_DISABLED" }) do pcall(rangeFrame.RegisterEvent, rangeFrame, ev) end
  rangeFrame:SetScript("OnEvent", function(_, ev)
    if ev == "SPELLS_CHANGED" then V.RangeReset() else V.RangeStop() end -- (a fight: nothing watched)
  end)
  return r
end
