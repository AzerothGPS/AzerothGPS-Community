-- The player's height band from range checks (item 104, 1.4.1; Kooki3z 2026-11-26: "use spell/item range checks as
-- another reference for where the player is").
--
-- WoW Forever gives addons no height for the player (UnitPosition's z is always 0), but the game's range checks are in
-- 3D. An NPC that stands still at its one spawn nearby (Data/Npcs.lua's spawns; `ns.NpcsStill`: every spawn of it idle,
-- MovementType 0, so no wanderers or patrols) is at a known height, and the player names it to the client through a
-- unit token (target, mouseover, the soft interact or soft friend target, focus, the NPC whose window is open). In
-- range R of it at d yards across, the player is within sqrt(R^2 - d^2) of its height; out of range, farther than that.
-- Each reading cuts the heights the player may stand at; together they're a band (a list of { lo, hi }).
--
-- The band is extra evidence for the floor followed (Nav.TrackCityZ in buildings, capitals and Undercity; Nav.TrackGridZ
-- over the world grid's stacked surfaces; CityGrid.TrackFloor): floors out of it are dropped from the candidates, and
-- where that leaves one floor it's picked (after a login, a /reload, a teleport, a hearthstone, a lift, or wherever the
-- candidates disagree). Never the only source: it only ever chooses among the floors the roads or the grids have there,
-- and with no NPC in reach (no reading) nothing changes.
--
-- The calls, all read-only (nothing is targeted, cast or used), checked against the client's own API docs
-- (Blizzard_APIDocumentationGenerated in WoW Forever's CASC, 1.60.1): C_Spell.IsSpellInRange (true, false, or nil when
-- the spell can't be asked about that unit), C_Item.IsItemInRange, CheckInteractDistance; none has secret returns or
-- restrictions there, UnitGUID's is secret where unit identity is restricted (checked with ns.IsSecret). UnitInRange is
-- secret and party only; UnitPosition gives no height. No friendly nameplates on Forever, so no nameplate tokens. Asked
-- only out of combat, off flights and outside instances, at most every EVERY seconds, each call in a pcall.
--
-- Items not in the bags (item 5 of 1.4.11): range-check items asked by id (C_Item.IsItemInRange(itemID, unit)) give more
-- readings to characters with few ranged spells, if the client answers for items the player doesn't own. That's proven
-- per session by the client itself (HB.UnownedWorks): standing within trade distance of an NPC (CheckInteractDistance,
-- 10.5 yd at most), an item of 11 yd or more must say in range (HB.ProbeTick, any friendly NPC named). Until it has,
-- none is used; nil there from items the client has loaded (it can't be asked) or false (a wrong answer) and they stay
-- off, the bag items as before. An item not loaded yet is no answer: loaded, and asked later. Asked a few a look (UNOWNED_PER_LOOK,
-- in turn), never in combat: the item range check is protected there (PLAYER_REGEN_DISABLED stops it, ns.inCombat, and
-- PLAYER_REGEN_ENABLED lets it go on).
local _, ns = ...
local HB = {}
ns.HeightBand = HB

local sqrt, max, min, huge, floor = math.sqrt, math.max, math.min, math.huge, math.floor

HB.UNITS = { "target", "mouseover", "softinteract", "softfriend", "focus", "npc" }
HB.SHORTEST_YD = 5 -- (5 yd and shorter ranges add both units' combat reach, which isn't known: left out)
HB.LONGEST_YD = 60
HB.RANGE_SLACK = 3 -- yards: in range means within the range and at most this more (the bodies' reach)
HB.WANDER_YD = 2 -- yards an NPC may stand off its spawn (the data's spot against the game's)
HB.SPAWN_YD = 60 -- an NPC's spawn this near the player is the one it stands at ...
HB.SPAWN_ALONE_YD = 40 -- ... when no other spawn of it is this near that one
HB.KEEP_SECONDS = 8 -- a reading counts this long ...
HB.KEEP_YD = 3 -- ... while the player is this near where it was taken
HB.EVERY = 0.25 -- seconds between looks
HB.SPELLS_SECONDS = 60 -- the spellbook's ranged spells looked at again this often
HB.ITEMS_SECONDS = 30 -- the bags' ranged items this often
HB.PER_RANGE = 2 -- spells (or items) asked at each range: one that can't be asked about the unit says nil
HB.RANGES = 6 -- distinct ranges asked, the shortest first (the long ones bound little)
HB.FLOOR_SLACK = 1 -- yards a floor may lie outside the band and still count as in it
-- CheckInteractDistance's yards by index: { in range of at most, out of range of at least }, 3D between the two
-- spots. Measured on WoW Forever (item 120b, Kooki3z's range probe 2026-11-26 at Goldshire's inn, Innkeeper Farley and
-- Keryn Sylvius alike): trade (2) and duel (3) both flip between 10.0 and 10.5 yd; follow (4) was in range at every
-- spot up to 13.8 yd (its 28 the out of range's bound only past that).
HB.INTERACT = { [2] = { 10.55, 9.95 }, [3] = { 10.55, 9.95 }, [4] = { 28, 13.8 } }
HB.INTERACT_SLACK = 0 -- yards: the interact checks were measured spot to spot, the bodies' reach in them already
-- The across rule (item 120b): an NPC standing on a building's floor (the building grids', BuildingGrid.NpcFloor) is a
-- floor marker. With the player FLOOR_ACROSS yards across from it, trade's or duel's in range means its floor, out of
-- range another (an inn's floors are 6 to 7 yd apart: in range from there reaches no other floor, out of range none of
-- its own), FLOOR_HALF either side of the floor's height.
HB.FLOOR_ACROSS = { 7.6, 10.3 }
HB.FLOOR_HALF = 3
-- Items whose use reaches another unit at a range (bandages, scrolls, nets, toys: the client's own item data gives each
-- one's range, RangeOf; one it doesn't have is left out), asked by id when the client answers for items not owned.
-- (Kooki3z's /agps rangeprobe on WoW Forever, 2026-12-11: bandages 15 yd, Mistletoe 20, scrolls 30, Zorbin's
-- Ultra-Shrinker 35 all answer, not carried, once the client has loaded them; the later expansions' ids it never knows)
HB.UNOWNED_ITEMS = { 1251, 2581, 3530, 6450, 8544, 14529, 21519, 1180, 954, 3012, 18904 }
HB.UNOWNED_PER_LOOK = 2 -- item checks by id a look (all units together), in turn: spread over looks, kept KEEP_SECONDS
HB.PROBE_MIN_YD = 11 -- an item of this range or more must say in range within trade distance (10.5 yd at most)
HB.PROBE_NILS = 3 -- NPCs every probed item said nil for (can't be asked): the client doesn't answer for items not owned
HB.PROBE_EVERY = 1 -- seconds between probes while not known (HB.ProbeTick: any NPC named, not only the band's)
HB.LOAD_RETRY_SECONDS, HB.LOAD_RETRIES = 2, 15 -- items not loaded yet: the ladder looked at again this soon, this often
-- (without the spellbook's API: spells that may be cast on a friendly NPC, asked when known)
HB.FALLBACK_SPELLS = { 2050, 17, 1243, 635, 19740, 5185, 774, 1126, 331, 1459, 5697 }

HB.readings = {}

local function Dist(ax, ay, bx, by)
  local dx, dy = ax - bx, ay - by
  return sqrt(dx * dx + dy * dy)
end
local function Secret(v) return ns.IsSecret ~= nil and ns.IsSecret(v) end

---------------------------------------------------------------------------------------------------- the NPCs
-- Whether creature `id` stands still at its spawns (ns.NpcsStill, read the first time).
local still
function HB.Still(id)
  if not still then
    still = {}
    for s in tostring(ns.NpcsStill or ""):gmatch("%d+") do still[tonumber(s)] = true end
  end
  return still[id] == true
end
function HB.ResetStill() still = nil end -- (the tests)

-- Creature `id`'s shipped spawns, { level, x, y, z, ... }, or nil: its line found in ns.NpcsPacked (not the whole list
-- unpacked: Layers.ShippedNpcs is the search's, at its first use), kept per id.
local spawnCache = {}
function HB.Spawns(id)
  local c = spawnCache[id]
  if c ~= nil then return c or nil end
  local packed, out = ns.NpcsPacked, false
  if type(packed) == "string" and type(id) == "number" then
    local key = string.format("%d|", id)
    local s
    if packed:sub(1, #key) == key then
      s = 1
    else
      local a = packed:find("\n" .. key, 1, true)
      s = a and a + 1
    end
    if s then
      local e = packed:find("\n", s, true) or (#packed + 1)
      local spawns = packed:sub(s, e - 1):match("([^|]*)$")
      local list = {}
      for lv, x, y, z in (spawns or ""):gmatch("(%-?%d+) (%-?[%d.]+) (%-?[%d.]+) (%-?[%d.]+)") do
        list[#list + 1], list[#list + 2], list[#list + 3], list[#list + 4] =
          tonumber(lv), tonumber(x), tonumber(y), tonumber(z)
      end
      if list[1] then out = list end
    end
  end
  spawnCache[id] = out
  return out or nil
end
function HB.ResetSpawns() spawnCache = {} end -- (the tests)

-- The spawn of creature `id` the unit stands at, near (px, py) on `level`: x, y, z, or nil (it doesn't stand still,
-- none near, or two near each other: can't tell which).
function HB.SpawnOf(id, level, px, py)
  if not HB.Still(id) then return nil end
  local sp = HB.Spawns(id)
  if not sp then return nil end
  local best, bd, second
  for i = 1, #sp - 3, 4 do
    if sp[i] == level then
      local d = Dist(sp[i + 1], sp[i + 2], px, py)
      if d <= HB.SPAWN_YD then
        if not bd or d < bd then
          second = best
          best, bd = i, d
        elseif not second then second = i end
      end
    end
  end
  if not best then return nil end
  if second and Dist(sp[best + 1], sp[best + 2], sp[second + 1], sp[second + 2]) < HB.SPAWN_ALONE_YD then return nil end
  return sp[best + 1], sp[best + 2], sp[best + 3]
end

---------------------------------------------------------------------------------------------------- the checks
-- The ranges to ask, shortest first: { { r, ids = { spell, ... } } }, from `byRange` ([r] = { id, ... }).
local function Ladder(byRange)
  local rs = {}
  for r in pairs(byRange) do rs[#rs + 1] = r end
  table.sort(rs)
  local out = {}
  for i = 1, min(#rs, HB.RANGES) do out[i] = { r = rs[i], ids = byRange[rs[i]] } end
  return out
end
local function RangeOf(spell)
  local S = C_Spell
  local ok, info = pcall(S.GetSpellInfo, spell)
  local r = ok and type(info) == "table" and info.maxRange
  if type(r) ~= "number" or Secret(r) or r <= HB.SHORTEST_YD or r > HB.LONGEST_YD then return nil end
  return r
end

-- The player's spells with a range, by range (the spellbook's, not passive; a spell that can't be cast on the NPC
-- answers nil and the next of its range is asked). Looked at again every SPELLS_SECONDS.
function HB.SpellLadder()
  local now = GetTime()
  if HB.spells and now >= HB.spellsAt and now - HB.spellsAt < HB.SPELLS_SECONDS then return HB.spells end
  local byRange = {}
  local S, SB = C_Spell, C_SpellBook
  local function Add(id)
    local r = RangeOf(id)
    if not r then return end
    local l = byRange[r]
    if not l then l = {} byRange[r] = l end
    if #l < HB.PER_RANGE then l[#l + 1] = id end
  end
  if S and S.GetSpellInfo and S.IsSpellInRange then
    if SB and SB.GetNumSpellBookSkillLines and SB.GetSpellBookSkillLineInfo and SB.GetSpellBookItemInfo then
      local bank = Enum and Enum.SpellBookSpellBank and Enum.SpellBookSpellBank.Player or 0
      local ok, n = pcall(SB.GetNumSpellBookSkillLines)
      for li = 1, (ok and type(n) == "number" and not Secret(n)) and min(n, 20) or 0 do
        local ok2, line = pcall(SB.GetSpellBookSkillLineInfo, li)
        local cnt = ok2 and type(line) == "table" and line.numSpellBookItems
        local off = ok2 and type(line) == "table" and line.itemIndexOffset
        if type(cnt) == "number" and not Secret(cnt) and not Secret(off) then
          local first = (type(off) == "number" and off or 0) + 1
          for slot = first, first + min(cnt, 200) - 1 do
            local ok3, it = pcall(SB.GetSpellBookItemInfo, slot, bank)
            local id = ok3 and type(it) == "table" and it.isPassive == false and it.spellID
            if type(id) == "number" and not Secret(id) then Add(id) end
          end
        end
      end
    else
      for _, id in ipairs(HB.FALLBACK_SPELLS) do
        local ok, known = pcall(IsPlayerSpell or function() return false end, id)
        if ok and known and not Secret(known) then Add(id) end
      end
    end
  end
  HB.spells, HB.spellsAt = Ladder(byRange), now
  return HB.spells
end

-- The items in the bags whose use has a range (its spell's), by range. Looked at again every ITEMS_SECONDS.
function HB.ItemLadder()
  local now = GetTime()
  if HB.items and now >= HB.itemsAt and now - HB.itemsAt < HB.ITEMS_SECONDS then return HB.items end
  local byRange, seen = {}, {}
  local Cn, I, S = C_Container, C_Item, C_Spell
  if Cn and Cn.GetContainerNumSlots and Cn.GetContainerItemID and I and I.GetItemSpell and I.IsItemInRange
      and S and S.GetSpellInfo then
    for bag = 0, 4 do
      local ok, n = pcall(Cn.GetContainerNumSlots, bag)
      for slot = 1, (ok and type(n) == "number" and not Secret(n)) and n or 0 do
        local ok2, id = pcall(Cn.GetContainerItemID, bag, slot)
        if ok2 and type(id) == "number" and not Secret(id) and not seen[id] then
          seen[id] = true
          local ok3, _, spell = pcall(I.GetItemSpell, id)
          local r = ok3 and type(spell) == "number" and not Secret(spell) and RangeOf(spell)
          if r then
            local l = byRange[r]
            if not l then l = {} byRange[r] = l end
            if #l < HB.PER_RANGE then l[#l + 1] = id end
          end
        end
      end
    end
  end
  HB.items, HB.itemsAt = Ladder(byRange), now
  return HB.items
end
function HB.ResetLadders() HB.spells, HB.items, HB.unownedRungs, HB.knownItems = nil, nil, nil, nil end -- (the tests; a new spell or bag)

-- One range check's answer: true (in range), false (out of it), nil (none: it can't be asked about that unit).
local function Ask(fn, a, b)
  local ok, v = pcall(fn, a, b)
  if not ok or v == nil or Secret(v) then return nil end
  return v and true or false
end

-- The range-check items asked by id (HB.UNOWNED_ITEMS), by range; looked at again every ITEMS_SECONDS. An item the
-- client hasn't loaded yet (no range: not cached, never a "no") is asked for, and the ladder looked at again after
-- LOAD_RETRY_SECONDS, up to LOAD_RETRIES times.
local function LoadItem(id)
  local I = C_Item
  if I and I.RequestLoadItemDataByID then
    pcall(I.RequestLoadItemDataByID, id)
  elseif GetItemInfo then
    pcall(GetItemInfo, id)
  end
end
HB.loadTries = 0
-- The range-check items the client knows the range of: { { id, r }, ... } (HB.UNOWNED_ITEMS' order), kept; looked at
-- again every ITEMS_SECONDS, or LOAD_RETRY_SECONDS while some aren't loaded yet. Shared: the height band's ladder and
-- the volunteers' rings (VolunteersRange.lua) both take theirs from here, never asking the client for an item's data
-- on their own.
function HB.KnownItems()
  local now = GetTime()
  local every = HB.unownedMissing and HB.loadTries <= HB.LOAD_RETRIES and HB.LOAD_RETRY_SECONDS or HB.ITEMS_SECONDS
  if HB.knownItems and now >= HB.unownedAt and now - HB.unownedAt < every then return HB.knownItems end
  local out, missing = {}, false
  local I, S = C_Item, C_Spell
  if I and I.GetItemSpell and I.IsItemInRange and S and S.GetSpellInfo then
    for _, id in ipairs(HB.UNOWNED_ITEMS) do
      local ok, _, spell = pcall(I.GetItemSpell, id)
      local r = ok and type(spell) == "number" and not Secret(spell) and RangeOf(spell)
      if r then
        out[#out + 1] = { id = id, r = r }
      else
        missing = true
        LoadItem(id)
      end
    end
  end
  local sig = {}
  for i, it in ipairs(out) do sig[i] = it.id .. ":" .. it.r end
  sig = table.concat(sig, ",")
  if sig ~= HB.knownSig then HB.knownSig, HB.knownStamp = sig, (HB.knownStamp or 0) + 1 end -- (changed: a new stamp)
  HB.knownItems, HB.unownedAt, HB.unownedMissing = out, now, missing
  if HB.knownStamp ~= HB.rungsStamp then HB.unownedRungs = nil end
  HB.loadTries = missing and HB.loadTries + 1 or 0
  return out
end
-- One item's answer for `unit`, asked by id: true, false, or nil (no answer: not loaded, can't be asked about that
-- unit, a secret; never "out of range"). Only once items not owned are proven to answer (HB.UnownedWorks), never in
-- combat.
function HB.ItemInRange(id, unit)
  local I = C_Item
  if HB.UnownedWorks ~= true or ns.inCombat or not (I and I.IsItemInRange) then return nil end
  return Ask(I.IsItemInRange, id, unit)
end
-- The height band's: those items by range (Ladder).
function HB.UnownedLadder()
  local items = HB.KnownItems()
  if HB.unownedRungs then return HB.unownedRungs end
  local byRange = {}
  for _, it in ipairs(items) do
    local l = byRange[it.r]
    if not l then l = {} byRange[it.r] = l end
    if #l < HB.PER_RANGE then l[#l + 1] = it.id end
  end
  HB.unownedRungs, HB.rungsStamp = Ladder(byRange), HB.knownStamp
  return HB.unownedRungs
end

-- Whether the client answers range checks for items not owned: true (proven this session), false (it said nil, or a
-- wrong answer), nil (not known yet). HB.unownedNils: NPCs (their GUIDs) every probed item, with a known range, said
-- nil for.
HB.UnownedWorks, HB.unownedNils = nil, {}
function HB.ResetUnowned()
  HB.UnownedWorks, HB.unownedNils, HB.unownedTurn, HB.unownedLeft, HB.probeAt = nil, {}, 0, nil, nil
  HB.loadTries = 0
end
HB.unownedTurn = 0

-- The probe on `unit` (key: its GUID), while not known: within trade distance (`near`, else asked), a friendly NPC, an
-- item of PROBE_MIN_YD or more with a known range must say in range. true: it works; false: a wrong answer; nil from
-- every one asked: one NPC against it (PROBE_NILS of them: off). Items not loaded yet aren't in the ladder: not asked,
-- never against it. Within HB.unownedLeft. Returns the reading { r, inside, src } when it proved it.
function HB.Probe(unit, key, near)
  local I = C_Item
  if HB.UnownedWorks ~= nil or not (I and I.IsItemInRange) then return nil end
  local left = HB.unownedLeft or HB.UNOWNED_PER_LOOK
  if left <= 0 then return nil end
  if near == nil then
    near = CheckInteractDistance and (Ask(CheckInteractDistance, unit, 2) or Ask(CheckInteractDistance, unit, 3)) or false
  end
  if not near then return nil end
  if UnitCanAttack then
    local ok, foe = pcall(UnitCanAttack, "player", unit)
    if not ok or foe == true then return nil end -- (a friendly NPC's: the items here are for friends)
  end
  local asked, got = 0, nil
  for _, rung in ipairs(HB.UnownedLadder()) do
    if rung.r >= HB.PROBE_MIN_YD and left > 0 then
      local id = rung.ids[1]
      left, asked = left - 1, asked + 1
      local inside = Ask(I.IsItemInRange, id, unit)
      if inside == true then
        HB.UnownedWorks, got = true, { r = rung.r, inside = true, src = "unowned" .. id }
        break
      elseif inside == false then
        HB.UnownedWorks = false -- (out of range within trade distance: not to be trusted)
        break
      end
    end
  end
  HB.unownedLeft = left
  if asked > 0 and HB.UnownedWorks == nil and key then
    HB.unownedNils[key] = true
    local n = 0
    for _ in pairs(HB.unownedNils) do n = n + 1 end
    if n >= HB.PROBE_NILS then HB.UnownedWorks = false end
  end
  return got
end

-- (every PROBE_EVERY seconds while not known, off combat: the units named, any NPC, the band's or not; the band asks
-- only where floors stack and of NPCs it knows, so on its own the probe might never run)
function HB.ProbeTick()
  if HB.UnownedWorks ~= nil then return HB.UnownedWorks end
  local now = GetTime()
  if HB.probeAt and now >= HB.probeAt and now - HB.probeAt < HB.PROBE_EVERY then return nil end
  HB.probeAt = now
  if not HB.CanLook() then return nil end
  HB.unownedLeft = HB.UNOWNED_PER_LOOK
  for _, unit in ipairs(HB.UNITS) do
    if HB.UnownedWorks ~= nil then break end
    local ok, exists = pcall(UnitExists or function() return false end, unit)
    if ok and exists and not Secret(exists) then
      local okp, isPlayer = pcall(UnitIsPlayer or function() return false end, unit)
      local okg, guid = pcall(UnitGUID or function() return nil end, unit)
      if okp and not isPlayer and okg and type(guid) == "string" and not Secret(guid) then HB.Probe(unit, guid) end
    end
  end
  return HB.UnownedWorks
end
if CreateFrame then
  local probe = CreateFrame("Frame")
  probe:SetScript("OnUpdate", function(self)
    if HB.UnownedWorks ~= nil then
      self:SetScript("OnUpdate", nil)
      return
    end
    pcall(HB.ProbeTick)
  end)
  HB.probeFrame = probe
end

-- The item checks by id for `unit` (NPC `npc`), into `out` (HB.Checks'), the ranges in `have` left out; within the
-- look's budget (HB.unownedLeft). Not known yet: a probe, only with trade's in range in `out`.
function HB.UnownedChecks(unit, out, have, npc)
  local I = C_Item
  if HB.UnownedWorks == false or not (I and I.IsItemInRange) then return end
  local left = HB.unownedLeft or HB.UNOWNED_PER_LOOK
  if left <= 0 then return end
  local rungs = HB.UnownedLadder()
  if not rungs[1] then return end
  if HB.UnownedWorks == nil then
    local near = false
    for _, ck in ipairs(out) do
      if ck.inside and (ck.src == "interact2" or ck.src == "interact3") then near = true end
    end
    local got = near and HB.Probe(unit, npc, true)
    if got and not have[got.r] then
      out[#out + 1] = got
      have[got.r] = true
    end
    return
  end
  -- (works: the rungs not covered, a few a look, in turn)
  local todo = {}
  for _, rung in ipairs(rungs) do
    if not have[rung.r] then todo[#todo + 1] = rung end
  end
  local n = #todo
  local asks = min(n, left)
  for k = 1, asks do
    local rung = todo[(HB.unownedTurn + k - 1) % n + 1]
    left = left - 1
    for _, id in ipairs(rung.ids) do
      local inside = Ask(I.IsItemInRange, id, unit)
      if inside ~= nil then
        out[#out + 1] = { r = rung.r, inside = inside, src = "unowned" .. id }
        have[rung.r] = true
        break
      end
    end
  end
  if n > 0 then HB.unownedTurn = (HB.unownedTurn + asks) % n end
  HB.unownedLeft = left
end

-- A unit's checks now: { r, inside, src } each (one a range: the first spell or item there that answers). `npc`: its
-- GUID (the probe of items not owned counts NPCs).
function HB.Checks(unit, npc)
  local out, have = {}, {}
  local S = C_Spell
  if S and S.IsSpellInRange then
    for _, rung in ipairs(HB.SpellLadder()) do
      for _, id in ipairs(rung.ids) do
        local inside = Ask(S.IsSpellInRange, id, unit)
        if inside ~= nil then
          out[#out + 1] = { r = rung.r, inside = inside, src = "spell" .. id }
          have[rung.r] = true
          break
        end
      end
    end
  end
  local I = C_Item
  if I and I.IsItemInRange then
    for _, rung in ipairs(HB.ItemLadder()) do
      if not have[rung.r] then
        for _, id in ipairs(rung.ids) do
          local inside = Ask(I.IsItemInRange, id, unit)
          if inside ~= nil then
            out[#out + 1] = { r = rung.r, inside = inside, src = "item" .. id }
            have[rung.r] = true
            break
          end
        end
      end
    end
  end
  if CheckInteractDistance then
    for idx, yd in pairs(HB.INTERACT) do
      local inside = Ask(CheckInteractDistance, unit, idx)
      if inside ~= nil then
        out[#out + 1] = { r = inside and yd[1] or yd[2], inside = inside, src = "interact" .. idx }
      end
    end
  end
  -- (the items asked by id, after the interact checks: the probe needs trade's answer)
  HB.UnownedChecks(unit, out, have, npc)
  return out
end

---------------------------------------------------------------------------------------------------- the readings
-- Whether the client may be asked now: out of combat, not on a flight, not in an instance.
function HB.CanLook()
  -- (ns.inCombat: from PLAYER_REGEN_DISABLED, before the lockdown, to PLAYER_REGEN_ENABLED; the item range check is
  -- protected in combat, ADDON_ACTION_BLOCKED, and a pcall doesn't stop that)
  if ns.inCombat then return false end
  local ok, v = pcall(InCombatLockdown or function() return false end)
  if not ok or v ~= false and v ~= nil then return false end
  ok, v = pcall(UnitAffectingCombat or function() return false end, "player")
  if not ok or v ~= false and v ~= nil then return false end
  if UnitOnTaxi and UnitOnTaxi("player") then return false end
  if IsInInstance then
    local ok2, inst = pcall(IsInInstance)
    if not ok2 or inst ~= false and inst ~= nil then return false end
  end
  return true
end

-- The readings at (px, py) on `level`: new ones from the units the player names (every EVERY seconds), and those kept
-- (taken within KEEP_SECONDS, the player within KEEP_YD of where), one per NPC and check, the newest.
function HB.Look(level, px, py)
  local now = GetTime()
  if not (HB.lookAt and now >= HB.lookAt and now - HB.lookAt < HB.EVERY) and HB.CanLook() then
    HB.lookAt = now
    HB.unownedLeft = HB.UNOWNED_PER_LOOK
    local seen = {}
    for _, unit in ipairs(HB.UNITS) do
      local ok, exists = pcall(UnitExists or function() return true end, unit)
      if ok and exists and not Secret(exists) then
        local okp, isPlayer = pcall(UnitIsPlayer or function() return false end, unit)
        local okg, guid = pcall(UnitGUID or function() return nil end, unit)
        local id = okp and not isPlayer and okg and type(guid) == "string" and not Secret(guid) and not seen[guid]
          and ns.Nav and ns.Nav.NpcOf and ns.Nav.NpcOf(guid)
        if id then
          seen[guid] = true
          local x, y, z = HB.SpawnOf(id, level, px, py)
          if x then
            -- (its floor in a building's own grid: a floor marker, the across rule; BuildingGrid.lua)
            local BG = ns.BuildingGrid
            local fz = BG and BG.NpcFloor and BG.NpcFloor(level, x, y, z) or nil
            for _, ck in ipairs(HB.Checks(unit, guid)) do
              HB.readings[#HB.readings + 1] = { x = x, y = y, z = z, r = ck.r, inside = ck.inside, src = ck.src,
                at = now, px = px, py = py, npc = id, unit = unit, level = level, fz = fz }
            end
          end
        end
      end
    end
  end
  local kept, by = {}, {}
  for i = #HB.readings, 1, -1 do
    local rd = HB.readings[i]
    if rd.level == level and now >= rd.at and now - rd.at <= HB.KEEP_SECONDS
        and Dist(rd.px, rd.py, px, py) <= HB.KEEP_YD then
      local k = string.format("%.1f:%.1f:%s", rd.x, rd.y, rd.src)
      if not by[k] then
        by[k] = true
        table.insert(kept, 1, rd)
      end
    end
  end
  HB.readings = kept
  return kept
end
function HB.Reset() -- (the tests)
  HB.readings, HB.lookAt, HB.last, HB.landing, HB.roomMemo = {}, nil, nil, nil, nil
  HB.ResetUnowned()
end

-- The band of heights the readings allow at (px, py): a list of { lo, hi } (nil: no reading, every height; empty:
-- the readings disagree).
function HB.Band(readings, px, py)
  if not (readings and readings[1]) then return nil end
  local band = { { -huge, huge } }
  local function Cut(lo, hi) -- (keep only [lo, hi])
    local out = {}
    for _, iv in ipairs(band) do
      local a, b = max(iv[1], lo), min(iv[2], hi)
      if a <= b then out[#out + 1] = { a, b } end
    end
    band = out
  end
  local function Hole(lo, hi) -- (take out (lo, hi))
    local out = {}
    for _, iv in ipairs(band) do
      if iv[2] <= lo or iv[1] >= hi then
        out[#out + 1] = iv
      else
        if iv[1] < lo then out[#out + 1] = { iv[1], lo } end
        if iv[2] > hi then out[#out + 1] = { hi, iv[2] } end
      end
    end
    band = out
  end
  for _, rd in ipairs(readings) do
    local d = Dist(rd.x, rd.y, px, py)
    local interact = type(rd.src) == "string" and rd.src:sub(1, 8) == "interact"
    local slack = interact and HB.INTERACT_SLACK or HB.RANGE_SLACK
    -- (the across rule: trade's or duel's from a floor marker, the player FLOOR_ACROSS across from it)
    if rd.fz and (rd.src == "interact2" or rd.src == "interact3") and d >= HB.FLOOR_ACROSS[1]
        and d <= HB.FLOOR_ACROSS[2] then
      if rd.inside then Cut(rd.fz - HB.FLOOR_HALF, rd.fz + HB.FLOOR_HALF)
      else Hole(rd.fz - HB.FLOOR_HALF, rd.fz + HB.FLOOR_HALF) end
    end
    if rd.inside then
      local R2 = rd.r + slack + HB.WANDER_YD
      local dd = max(0, d - HB.WANDER_YD)
      if dd < R2 then
        local hz = sqrt(R2 * R2 - dd * dd)
        Cut(rd.z - hz, rd.z + hz)
      end
    else
      local dd = d + HB.WANDER_YD
      if dd < rd.r then
        local hz = sqrt(rd.r * rd.r - dd * dd)
        Hole(rd.z - hz, rd.z + hz)
      end
    end
  end
  return band
end
-- Whether height z is in the band (within `slack`; no band: every height is).
function HB.InBand(band, z, slack)
  if not band then return true end
  slack = slack or HB.FLOOR_SLACK
  for _, iv in ipairs(band) do
    if z >= iv[1] - slack and z <= iv[2] + slack then return true end
  end
  return false
end

---------------------------------------------------------------------------------------------------- more evidence
-- (item 135d, 1.4.2; the ideas from Polestar, GPL-3, our own code) Two more cues, each a height range folded into the
-- band (HB.Here), so every floor tracker takes them as it takes the range checks: only ever choosing among the floors
-- the roads or the grids have there, never the only source, and dropped where they'd leave nothing of the band.
-- - The minimap's place name (GetMinimapZoneText, else GetSubZoneText) where floors stack: the rooms of the building,
--   cave or city model (Data/Interiors.lua's WMO placements round the player) named like it span a height range, the
--   floor the game names (Undercity's quarters, an inn's name, a cavern's). Only indoors (IsIndoors) or down in a city's
--   level (Undercity says outdoors): out on a hill over a cave the name can still be the cave's.
-- - A flight landed: the player stands on the flight master's floor (Data/Npcs.lua's spawns with the "f" service, the
--   nearest within LAND_MASTER_YD of where it landed) for LAND_SECONDS, within LAND_YD of the landing, LAND_Z either way.
HB.ROOM_PAD_YD = 5 -- (a placement's box, this much bigger: a door's step)
HB.LAND_MASTER_YD, HB.LAND_SECONDS, HB.LAND_YD, HB.LAND_Z = 40, 30, 12, 3

-- The services' spawns (Data/Npcs.lua's lines with service letter `letter`): { level, x, y, z, ... }, read once a
-- letter (the packed list's lines scanned, a few ms; only at a landing or as a ghost, never at login).
local serviceCache = {}
function HB.ServiceSpawns(letter)
  local c = serviceCache[letter]
  if c then return c end
  c = {}
  local packed = ns.NpcsPacked
  if type(packed) == "string" then
    for line in packed:gmatch("[^\n]+") do
      local svc, spawns = line:match("^%d+|[^|]*|[^|]*|([^|]*)|[^|]*|[^|]*|(.*)$")
      if svc and svc:find(letter, 1, true) then
        for lv, x, y, z in spawns:gmatch("(%-?%d+) (%-?[%d.]+) (%-?[%d.]+) (%-?[%d.]+)") do
          c[#c + 1], c[#c + 2], c[#c + 3], c[#c + 4] = tonumber(lv), tonumber(x), tonumber(y), tonumber(z)
        end
      end
    end
  end
  serviceCache[letter] = c
  return c
end
function HB.ResetServices() serviceCache = {} end -- (the tests)
-- The nearest of `letter`'s spawns to (x, y) on `level` (or its continent) within `yd`: x, y, z, yards; or nil.
function HB.NearestService(letter, level, x, y, yd)
  local base = ns.Geo and ns.Geo.Base and ns.Geo.Base(level) or level
  local sp, best, bd = HB.ServiceSpawns(letter), nil, yd or huge
  for i = 1, #sp - 3, 4 do
    if sp[i] == level or sp[i] == base then
      local d = Dist(sp[i + 1], sp[i + 2], x, y)
      if d <= bd then best, bd = i, d end
    end
  end
  if best then return sp[best + 1], sp[best + 2], sp[best + 3], bd end
end

-- A flight landed (Taxi.lua, the player off the taxi): where, and the flight master's height there.
HB.landing = nil
function HB.Landed(level, x, y)
  HB.landing = nil
  if not (level and x and y) then
    local px, py, cont = ns.Geo.PlayerWorld()
    if not px then return nil end
    level = ns.Nav and ns.Nav.PlayerLevel and ns.Nav.PlayerLevel(cont) or cont
    x, y = px, py
  end
  local _, _, z = HB.NearestService("f", level, x, y, HB.LAND_MASTER_YD)
  if not z then return nil end
  HB.landing = { level = level, x = x, y = y, z = z, at = GetTime() }
  return z
end

-- The heights the rooms named `name` of model `w` span (its own coordinates; kept on the model): lo, hi or nil.
local function RoomsNamed(w, name)
  w.hbNamed = w.hbNamed or {}
  local b = w.hbNamed[name]
  if b == nil then
    b = false
    for _, g in ipairs(w.groups or {}) do
      if g.n and g.n ~= "" and ns.IsPlaceNamed and ns.IsPlaceNamed(g.n, name) then
        if not b then b = { g[3], g[6] } else b[1], b[2] = min(b[1], g[3]), max(b[2], g[6]) end
      end
    end
    w.hbNamed[name] = b
  end
  if b then return b[1], b[2] end
end
-- The heights (the game's) the rooms named `text` near (px, py) on `level` span: lo, hi, or nil (no name, no model with
-- rooms of that name round the player).
function HB.RoomBand(level, px, py, text)
  if not (text and text ~= "" and ns.Interiors and ns.WMOs) then return nil end
  local base = ns.Geo and ns.Geo.Base and ns.Geo.Base(level) or level
  local pad, lo, hi = HB.ROOM_PAD_YD, nil, nil
  for _, p in ipairs(ns.Interiors[base] or {}) do
    if px >= p[6] - pad and px <= p[8] + pad and py >= p[7] - pad and py <= p[9] + pad then
      local w = ns.WMOs[p[1]]
      local a, b = nil, nil
      if w then a, b = RoomsNamed(w, text) end
      if a then lo, hi = min(lo or huge, a + p[4]), max(hi or -huge, b + p[4]) end
    end
  end
  return lo, hi
end
-- The place name's height range where the player stands (HB.RoomBand of the minimap's text, else the subzone's),
-- indoors or down in a city's level only: lo, hi, the name; or nil.
HB.roomMemo = nil
function HB.ZoneTextBand(level, px, py)
  local N = ns.Nav
  local cityLevel = ns.CityLevels and ns.CityLevels[level]
  if not cityLevel and not (N and N.Indoors and N.Indoors() == true) then return nil end
  local function Text(f)
    local ok, t = pcall(f or error)
    return ok and type(t) == "string" and not Secret(t) and t ~= "" and t or nil
  end
  local texts = { Text(GetMinimapZoneText), Text(GetSubZoneText) }
  local m = HB.roomMemo
  local key = string.format("%s|%s|%s|%d|%d", tostring(level), texts[1] or "", texts[2] or "", floor(px / 4), floor(py / 4))
  if m and m.key == key then return m.lo, m.hi, m.text end
  local lo, hi, text
  for i = 1, 2 do
    if texts[i] and not lo then
      lo, hi = HB.RoomBand(level, px, py, texts[i])
      if lo then text = texts[i] end
    end
  end
  HB.roomMemo = { key = key, lo = lo, hi = hi, text = text }
  return lo, hi, text
end

-- The extra evidence at (px, py) on `level`: a list of { lo, hi, by }, the strongest first (a landing, then the name).
function HB.Extras(level, px, py)
  local out = {}
  local l = HB.landing
  local now = GetTime()
  if l and l.level == level and now >= l.at and now - l.at <= HB.LAND_SECONDS and Dist(l.x, l.y, px, py) <= HB.LAND_YD then
    out[#out + 1] = { l.z - HB.LAND_Z, l.z + HB.LAND_Z, by = "landing" }
  end
  local ok, lo, hi = pcall(HB.ZoneTextBand, level, px, py)
  if ok and lo then out[#out + 1] = { lo, hi, by = "place name" } end
  return out
end
-- `band` (HB.Band's; nil: every height) cut to [lo, hi]: the new band, or nil when that leaves nothing.
function HB.CutTo(band, lo, hi)
  local out = {}
  for _, iv in ipairs(band or { { -huge, huge } }) do
    local a, b = max(iv[1], lo), min(iv[2], hi)
    if a <= b then out[#out + 1] = { a, b } end
  end
  return out[1] and out or nil
end

-- `band` (nil: every height; empty: the readings disagree, nothing) with the extra evidence at (px, py) cut in, each only
-- where it leaves some of it: the band, and the evidence used ({ by, ... } or nil).
function HB.WithExtras(band, level, px, py)
  if band and not band[1] then band = nil end
  local ok, extras = pcall(HB.Extras, level, px, py)
  local used
  for _, e in ipairs(ok and extras or {}) do
    local cut = HB.CutTo(band, e[1], e[2])
    if cut then
      band = cut
      used = used or {}
      used[#used + 1] = e.by
    end
  end
  return band, used
end

-- The band where the player stands at (px, py) on `level` (nil: no NPC in reach, or it says nothing; never errors).
-- With the extra evidence (HB.Extras) cut in, each only where it leaves some of the band. Kept for the debug readout
-- (HB.last).
function HB.Here(level, px, py)
  if not (level and px and py) then return nil end
  local ok, readings = pcall(HB.Look, level, px, py)
  if not ok then return nil end
  local band = HB.Band(readings, px, py)
  -- (the readings disagree, an empty band: bad data or an NPC off its spot; it says nothing)
  if band and not band[1] then band = nil end
  -- (a band of everything: no reading near enough to bound the height)
  if band and band[1][1] == -huge and band[#band][2] == huge and #band == 1 then band = nil end
  local used
  band, used = HB.WithExtras(band, level, px, py)
  local last = HB.last
  HB.last = { level = level, x = px, y = py, band = band, readings = readings, at = GetTime(), extras = used,
    pick = last and last.level == level and Dist(last.x, last.y, px, py) <= HB.KEEP_YD and last.pick or nil }
  return band
end

-- The heights of `list` in the band (each `list[i]` a number, or a table with `key`): a new list; nil when the band
-- leaves none of them (it's wrong there: none counts) or there's no band.
function HB.Keep(band, list, key)
  if not band then return nil end
  local out = {}
  for _, e in ipairs(list) do
    local z = key and e[key] or e
    if type(z) == "number" and HB.InBand(band, z) then out[#out + 1] = e end
  end
  return out[1] and out or nil
end

-- A floor picked or confirmed by the band (the debug readout's: HB.last.pick).
function HB.NotePick(z, by)
  local last = HB.last
  if not last then
    last = {}
    HB.last = last
  end
  last.pick = { z = z, by = by, at = GetTime() }
end

---------------------------------------------------------------------------------------------------- the range probe
-- (debug, /agps rangeprobe: the in-game check of item 5, 1.4.11) For the target: each range-check item by id, owned or
-- not, its range and the client's answer, beside trade's, duel's and follow's; and whether items not owned are used.
-- Never in combat. Lines printed and returned (the tests).
function HB.DebugProbe(unit)
  unit = unit or "target"
  local out = {}
  local function Say(s) out[#out + 1] = s end
  if ns.inCombat or (ns.InCombat and ns.InCombat()) then
    Say("range probe: off in combat")
  elseif not (UnitExists and UnitExists(unit)) then
    Say("range probe: target an NPC first")
  else
    local I = C_Item
    local parts = {}
    for idx = 2, 4 do
      local ok, v = pcall(CheckInteractDistance or error, unit, idx)
      parts[#parts + 1] = string.format("interact%d %s", idx, ok and tostring(v) or "error")
    end
    Say("range probe: " .. table.concat(parts, ", "))
    for _, id in ipairs(HB.UNOWNED_ITEMS) do
      local okc, count = pcall(I and I.GetItemCount or error, id)
      local oks, _, spell = pcall(I and I.GetItemSpell or error, id)
      local r = oks and type(spell) == "number" and not Secret(spell) and RangeOf(spell) or nil
      local okr, v = pcall(I and I.IsItemInRange or error, id, unit)
      Say(string.format("item %d owned %s range %s in range %s", id,
        tostring(okc and type(count) == "number" and not Secret(count) and count > 0),
        r and string.format("%g", r) or "-", okr and (Secret(v) and "secret" or tostring(v)) or "error"))
    end
    if HB.UnownedWorks == nil and HB.CanLook() then
      local okg, guid = pcall(UnitGUID or function() return nil end, unit)
      HB.unownedLeft = HB.UNOWNED_PER_LOOK
      HB.Probe(unit, okg and type(guid) == "string" and not Secret(guid) and guid or unit)
    end
    Say("items not owned used: " .. tostring(HB.UnownedWorks)
      .. (HB.UnownedWorks == nil and " (stand within trade distance of a friendly NPC)" or ""))
  end
  for _, s in ipairs(out) do print("|cff33ff99AzerothGPS|r " .. s) end
  return out
end
