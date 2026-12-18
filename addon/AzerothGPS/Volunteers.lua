-- Data volunteers (1.4.6, items 187/194, Kooki3z 2026-12-01; docs/volunteers.md; "NPC data volunteers" till Kooki3z
-- 2026-12-02: "Just say data volunteer", the objects, the NPCs worth their own line, the links and the route flips of
-- VolunteersPlaces.lua and VolunteersFlips.lua joining the NPCs): a player can choose to help fill
-- in what our data lacks (WoW Forever's own NPCs: Dalaran's Kirin Tor Guards, item 186, are on no server dump). Three
-- roles, `volunteerRole`: "scanner" (notes the NPCs it sees and hands them to a Collector nearby), "collector" (a
-- Scanner that also keeps everyone's notes to submit) and "none" (Neither, the default: nothing is scanned, sent or
-- kept, and no channel joined. Opt-in since 1.4.7.1; Scanner was the default from 1.4.6 to 1.4.7).
--
-- This part: the scanning. Passive only: an NPC is noted when the player looks at it (under the mouse, targeted, its
-- nameplate shown, a window opened with it); nothing is clicked, targeted or moved by the addon. Out of combat only, and
-- never a secret value. The game gives no NPC's position, so the spot is the player's own with how near the NPC was
-- (V.PRECISION: within interact range, ~28 yd, else nameplate range). One record per NPC, 20 yd cell and level; seen
-- again, its count and last time go up and the most precise spot is kept. Never any player, pet, chat, or anything of
-- the player's own (their names, guild, realm, items, finds).
--
-- The records: AzerothGPS_Collected (its own SavedVariables, so the website's upload page parses only that):
-- { v = 1, records = { [key] = { id, name, cont, x, y, z, prec, react, pvp, cls, level, first, last, n, sent } },
--   objects, notable, links, flips = { [key] = a typed record (VolunteersComm.lua's V.TYPES) }, npcs, reports }.
local _, ns = ...

local V = {}
ns.Volunteers = V

V.ROLES = { "none", "scanner", "collector" }
V.CELL_YD = 20 -- (one record per NPC per cell this size)
V.THROTTLE = 5 -- (seconds between looks at the same NPC)
V.MAX_RECORDS = 5000
-- (the typed records' tables, each capped on its own: VolunteersComm.lua's V.TYPES)
V.CAPS = { objects = 2000, notable = 3000, links = 500, flips = 300, npcinfo = 3000, vendors = 1000, guidenpcs = 300,
  caveways = 300 }
-- (yards the NPC was within at most: CheckInteractDistance's 3 and 4, else a nameplate's reach)
-- (yards: `window` a window open with the NPC, the game's own ~5 yd to talk; the rest the client's range checks, the
-- tightest first: V.Precision. VolunteersRange.lua's rings, walked past, do better still)
V.PRECISION = { window = 5, interact = 10, trade = 11, near = 28, plate = 40 }

-- (when each NPC, by GUID, was last looked at: a respawn is a new GUID, so the ones older than THROTTLE are let go
-- every LOOK_SWEEP looks; it stays a few hundred however long the session, test_volunteers_soak.py)
local lastLook, looks = {}, 0
V.LOOK_SWEEP = 500

function V.Role()
  local st = ns.settings and ns.settings.gps
  local r = st and st.volunteerRole
  if r == "scanner" or r == "collector" or r == "none" then return r end
  return "scanner" -- (unset: the default, Core's DEFAULTS)
end
function V.On() return V.Role() ~= "none" end

-- The collected data, made when first needed (never while Neither).
-- (1.4.8, the 2026-12-05 audit's C9: the addon's version and the client's language kept with it, for the upload's
-- header: a bad build's records can be found and dropped later)
function V.Store()
  local t = rawget(_G, "AzerothGPS_Collected")
  if type(t) ~= "table" then
    t = { v = 1, records = {} }
    _G.AzerothGPS_Collected = t
  end
  if type(t.records) ~= "table" then t.records = {} end
  if ns.VERSION and t.addon ~= ns.VERSION then t.addon = ns.VERSION end
  local loc = GetLocale and GetLocale()
  if type(loc) == "string" and t.locale ~= loc then t.locale = loc end
  V.EnsureSid(t)
  return t
end

-- (1.4.10, item 267: the store's own random id, `sid`, so the Collector app's CollectorSeen.lua, one file for every
-- account on the game, is only believed by the store it uploaded: V.AppSeen)
function V.EnsureSid(t)
  if type(t) ~= "table" or (type(t.sid) == "string" and t.sid ~= "") then return end
  local r = math.random and math.random(0, 0xffff) or 0
  local g = GetTime and math.floor((GetTime() % 1) * 0xffff) or 0
  t.sid = string.format("%x%04x%04x", (time and time() or 0) % 0x7fffffff, r, g)
end
V.EnsureSid(rawget(_G, "AzerothGPS_Collected")) -- (as this file loads: the saved store, given one before the app reads it)

-- The NPC id in a unit's GUID ("Creature-0-<server>-<instance>-<zone>-<id>-<spawn>", Vehicle too), or nil (a player,
-- a pet, an object, a secret).
function V.NpcId(guid)
  if type(guid) ~= "string" or (ns.IsSecret and ns.IsSecret(guid)) then return nil end
  local kind, _, _, _, _, id = strsplit("-", guid)
  if kind ~= "Creature" and kind ~= "Vehicle" then return nil end
  return tonumber(id)
end

local function Safe(fn, ...)
  if type(fn) ~= "function" then return nil end
  local ok, a, b = pcall(fn, ...)
  if not ok or (ns.IsSecret and (ns.IsSecret(a) or ns.IsSecret(b))) then return nil end
  return a, b
end

local function InCombat()
  return (InCombatLockdown and InCombatLockdown()) or (UnitAffectingCombat and UnitAffectingCombat("player")) or false
end

-- How near `unit` is: yards at most, from the client's range checks, the tightest that says "in range" (Kooki3z's live
-- collection 2026-12-02: most sightings 28-40 yd, the player's own spot saved as the NPC's). A window open with it: the
-- game's talk range. CheckInteractDistance's distances are the classic client's (3 duel ~10, 2 trade ~11, 4 follow
-- ~28); VolunteersRange.lua's ladder (the character's spells) when it has a tighter one.
function V.Precision(unit, window)
  if window then return V.PRECISION.window end
  local best = V.PRECISION.plate
  if V.RangeInside then
    local d = V.RangeInside(unit)
    if d and d < best then best = d end
  end
  if best > V.PRECISION.interact and Safe(CheckInteractDistance, unit, 3) then best = V.PRECISION.interact end
  if best > V.PRECISION.trade and Safe(CheckInteractDistance, unit, 2) then best = V.PRECISION.trade end
  if best > V.PRECISION.near and Safe(CheckInteractDistance, unit, 4) then best = V.PRECISION.near end
  return best
end

-- The height AzerothGPS believes the player is at, and where it's from (never UnitPosition's z: WoW Forever gives 0):
-- "floor" the floor followed (a capital's, a building's, a bridge's: Nav.FollowedZ), "grid" the world grid's floor
-- followed indoors (Nav.GridFollowedZ), "ground" the map's ground outdoors (Router.GroundZ); nil, nil with none there.
function V.HeightHere(cont, x, y, indoors)
  local N, R = ns.Nav, ns.Router
  local z = N and N.FollowedZ and Safe(N.FollowedZ, cont)
  if type(z) == "number" then return z, "floor" end
  z = N and N.GridFollowedZ and Safe(N.GridFollowedZ, cont)
  if type(z) == "number" then return z, "grid" end
  if indoors == false and R and R.GroundZ then
    z = Safe(R.GroundZ, cont, x, y)
    if type(z) == "number" then return z, "ground" end
  end
  return nil, nil
end
-- Where the player stands, for a sighting: { x, y, cont (UnitPosition's instance id), map (the game's map id: Dalaran
-- is its own on WoW Forever, its spots near 0,0 with instance 0), zone, sub, z, zsrc, io ("in"/"out") }, or nil.
function V.Here()
  local x, y, cont = ns.Geo.RealPlayerWorld() -- (never the dev tools' simulated player)
  if not x or not cont then return nil end
  local zone, sub, map = V.ZoneNow()
  local indoors = ns.Nav and ns.Nav.Indoors and Safe(ns.Nav.Indoors)
  local z, zsrc = V.HeightHere(cont, x, y, indoors)
  return { x = x, y = y, cont = cont, map = map, zone = zone, sub = sub, z = z, zsrc = zsrc,
    io = indoors == true and "in" or indoors == false and "out" or nil }
end

-- Roaming (Kooki3z 2026-12-02, item 214: "drop some that claim new location if its known those NPCs roam within X
-- amount of yards"). A sighting of an NPC we ship (Data/Npcs.lua, Data/Mobs.lua) is kept only when it could be a new
-- spot: even the nearest place the NPC could be (the sighting's spot less its precision) is farther than the NPC roams
-- from every shipped spot of it on that map. How far it roams: Data/NpcRoam.lua (`agps npc-roam`, the server
-- snapshot's world database: the most a spawn wanders, or a patrol's path, plus 10 yd), else ROAM_DEFAULT. The import and the
-- volunteers' dashboard judge old uploads the same way (npc_roam.py's new_spot).
V.ROAM_DEFAULT = 40
local roamYd, roamFrom
function V.RoamYd(id)
  local packed = ns.NpcRoamPacked
  if roamFrom ~= packed then
    roamYd, roamFrom = {}, packed
    for yd, ids in tostring(packed or ""):gmatch("(%d+):([^\n]*)") do
      local y = tonumber(yd)
      for i in ids:gmatch("%d+") do roamYd[tonumber(i)] = y end
    end
  end
  return roamYd[id] or V.ROAM_DEFAULT
end
-- The shipped spots of NPC `id`: { level, x, y, ... } (its one line found plainly in the packed text, never the whole
-- read), or false when we don't ship it. Kept per id, for the data loaded (new data, as an addon update's: made again).
local knownSpots, spotsNpcs, spotsMobs = {}, nil, nil
local function LineOf(packed, id)
  if type(packed) ~= "string" then return nil end
  local key = "\n" .. id .. "|"
  local at = packed:find(key, 1, true)
  if not at and packed:sub(1, #key - 1) == key:sub(2) then at = 0 end
  if not at then return nil end
  local nl = packed:find("\n", at + 1, true)
  return packed:sub(at + 1, (nl or 0) - 1)
end
function V.KnownSpots(id)
  if spotsNpcs ~= ns.NpcsPacked or spotsMobs ~= ns.MobsPacked then
    knownSpots, spotsNpcs, spotsMobs = {}, ns.NpcsPacked, ns.MobsPacked
  end
  local have = knownSpots[id]
  if have ~= nil then return have end
  local sp = {}
  local line = LineOf(ns.NpcsPacked, id)
  if line then
    local spawns = line:match("^%d+|[^|]*|[^|]*|[^|]*|[^|]*|[^|]*|(.*)$") or ""
    for lv, x, y in spawns:gmatch("(%-?%d+) (%-?[%d%.]+) (%-?[%d%.]+) %-?[%d%.]+") do
      sp[#sp + 1], sp[#sp + 2], sp[#sp + 3] = tonumber(lv), tonumber(x), tonumber(y)
    end
  end
  line = LineOf(ns.MobsPacked, id)
  if line then
    local spawns = line:match("^%d+|[^|]*|[^|]*|[^|]*|[^|]*|[^|]*|(.*)$") or ""
    for whole in spawns:gmatch("[^;]+") do -- ("level x y z dx dy dz ...": each after the first the change)
      local group = whole:match("^%d+,%d+:(.*)$") or whole -- (a group's own levels, "lo,hi:", left off)
      local k, lv, x, y = 0
      for txt in group:gmatch("%-?[%d%.]+") do
        local v = tonumber(txt)
        k = k + 1
        if k == 1 then lv = v elseif k == 2 then x = v elseif k == 3 then y = v
        elseif k > 4 then
          local j = (k - 5) % 3
          if j == 0 then x = x + v elseif j == 1 then y = y + v end
        end
        if k >= 4 and (k - 4) % 3 == 0 then sp[#sp + 1], sp[#sp + 2], sp[#sp + 3] = lv, x, y end
      end
    end
  end
  have = sp[1] and sp or false
  knownSpots[id] = have
  return have
end
-- Whether a sighting of NPC `id` at (x, y) on `cont` within `prec` yards is just it roaming about a shipped spot.
function V.Roaming(id, cont, x, y, prec)
  local sp = V.KnownSpots(id)
  if not sp then return false end
  local reach = V.RoamYd(id) + (prec or 0)
  local Base = ns.Geo and ns.Geo.Base
  local base = Base and Base(cont) or cont
  for i = 1, #sp - 2, 3 do
    local lv = sp[i]
    if (Base and Base(lv) or lv) == base and (sp[i + 1] - x) ^ 2 + (sp[i + 2] - y) ^ 2 <= reach * reach then return true end
  end
  return false
end

-- Known NPCs skipped (1.4.7, Kooki3z 2026-12-04: "skip known NPCs entirely"). Volunteering is for WoW Forever's own NPCs
-- and new spots of the NPCs we ship; the regular game's NPCs the server snapshot knows but we don't ship (critters,
-- wild beasts, plain townsfolk, untracked enemies) are neither kept nor sent. Data/NpcKnown.lua (`agps npc-known`,
-- npc_known.py): the snapshot's ids below 200000 as runs, read the first time it's asked, never at login. The import,
-- the dashboard and `agps volunteers review` count old uploads' such records "known, skipped". Rares and bosses
-- (VolunteersPlaces.lua's NPCs worth their own line) are kept as before.
local knownFrom, knownLo, knownHi
function V.KnownId(id)
  local packed = ns.NpcKnownPacked
  if knownFrom ~= packed then
    knownFrom, knownLo, knownHi = packed, {}, {}
    local last = 0
    for gap, len in tostring(packed or ""):gmatch("(%d+)%+?(%d*)") do
      local a = last + tonumber(gap)
      last = a + (tonumber(len) or 0)
      knownLo[#knownLo + 1], knownHi[#knownHi + 1] = a, last
    end
  end
  id = tonumber(id)
  if not id then return false end
  local lo, hi = 1, #knownLo
  while lo <= hi do
    local mid = math.floor((lo + hi) / 2)
    if id < knownLo[mid] then hi = mid - 1
    elseif id > knownHi[mid] then lo = mid + 1
    else return true end
  end
  return false
end
-- Whether a sighting of NPC `id` is skipped: one of the regular game's the snapshot knows, which we don't ship.
function V.SkipId(id)
  return V.KnownId(id) and not V.KnownSpots(id)
end
-- Whether NPC `id` had a window opened with it that shows it offers something (1.4.8, Kooki3z 2026-12-05, the
-- audit's decision 4: "always kept"): a merchant's, a trainer's, the flight map, the bank, an innkeeper's binding, a
-- quest's, the auction house, the stable; a gossip with a quest or a service in it. The player's own (`npcs`' `win`)
-- or a volunteer's NPC info handed on (its services). Such an NPC is never skipped, a classic id we don't ship too.
V.WINDOW_SVC = "[vrtfibasq]"
function V.Windowed(id)
  local t = rawget(_G, "AzerothGPS_Collected")
  if type(t) ~= "table" or id == nil then return false end
  local n = type(t.npcs) == "table" and t.npcs[id]
  if type(n) == "table" and n.win then return true end
  local inf = type(t.npcinfo) == "table" and t.npcinfo[tostring(id)]
  return type(inf) == "table" and type(inf.svc) == "string" and inf.svc:find(V.WINDOW_SVC) ~= nil
end
-- Whether a stored record is one the rule skips: an NPC sighting (the records table's: `code` nil or "n") of a
-- skipped id with no window opened. Such old records stay saved (never deleted: keep data forever) but are no longer
-- handed on or exported.
function V.SkipRecord(r, code)
  if type(r) ~= "table" or (code ~= nil and code ~= "n") or (r.t ~= nil and r.t ~= "n") then return false end
  return (V.SkipId(r.id) and not V.Windowed(r.id)) and true or false
end

-- A sighting's record key: one per NPC, place (instance and, when known, map) and 20 yd cell and level.
function V.SightKey(id, cont, x, y, level)
  return string.format("%d:%d:%d:%d:%s", id, cont, math.floor(x / V.CELL_YD), math.floor(y / V.CELL_YD),
    tostring(level or "?"))
end
-- One sighting of NPC `id` at (x, y) within `prec` yd, `w` V.Here's (its spot the NPC's when solved: VolunteersRange).
-- Records are typed ("n": VolunteersComm's V.TYPES) since 1.4.6's spots: the map, zone, floor height and its source.
-- (1.4.8, the audit's C2: `fg` the NPC's own faction, `pf` the reporter's, "a", "h" or "n": V.Faction)
V.FACTION_LETTER = { Alliance = "a", Horde = "h", Neutral = "n" }
function V.Faction(unit)
  return V.FACTION_LETTER[Safe(UnitFactionGroup, unit) or ""]
end
function V.Sight(id, name, level, react, prec, w, x, y, extra)
  local pf = V.Faction("player")
  -- (the regular game's, known and not shipped: skipped entirely, 1.4.7; unless a window showed what it offers, 1.4.8)
  if V.SkipId(id) and not V.Windowed(id) then return nil end
  if V.Roaming(id, w.cont, x, y, prec) then return nil end -- (a shipped NPC about its own spots: nothing new)
  V.changed = (V.changed or 0) + 1 -- (something new to hand on: VolunteersComm.lua's V.HandOff looks again)
  local recs = V.Store().records
  local key = V.SightKey(id, w.cont, x, y, level)
  local stamp = time and time() or 0
  local r = recs[key]
  if r then
    r.n, r.last = (r.n or 1) + 1, stamp
    if prec < (r.prec or math.huge) then
      r.x, r.y, r.prec = x, y, prec
      r.z, r.zsrc, r.io = w.z, w.zsrc, w.io
    end
    -- (a record saved before: the place's fields filled in)
    r.map, r.zone, r.sub = r.map or w.map, r.zone or w.zone, r.sub or w.sub
    if r.z == nil and w.z then r.z, r.zsrc = w.z, w.zsrc end
    r.io = r.io or w.io
    r.t = "n"
    -- (the reaction and the reporter's faction go together: an older record's reaction had no faction with it)
    if r.pf == nil and pf then r.react, r.pf = react or r.react, pf end
  else
    r = { t = "n", id = id, name = name, cont = w.cont, x = x, y = y, z = w.z, zsrc = w.zsrc, io = w.io, prec = prec,
      map = w.map, zone = w.zone, sub = w.sub, react = react, level = level, first = stamp, last = stamp, n = 1, pf = pf }
    recs[key] = r
    V.Trim(recs)
  end
  for k, v in pairs(extra or {}) do r[k] = v end
  return r
end

-- Notes the NPC `unit` (a unit token) is; `window`: a window is open with it. True when noted.
function V.Note(unit, window)
  if not V.On() or InCombat() then return false end
  if not (UnitExists and Safe(UnitExists, unit)) then return false end
  if Safe(UnitIsPlayer, unit) or Safe(UnitPlayerControlled, unit) then return false end
  local guid = Safe(UnitGUID, unit)
  local id = V.NpcId(guid)
  if not id then return false end
  -- (the regular game's, known and not shipped: 1.4.7 skips it entirely, its own fields and rings too; a rare's or a
  -- boss's own line is still noted. 1.4.8: never one whose window showed what it offers, V.Windowed)
  local skip = V.SkipId(id) and not V.Windowed(id)
  if V.RangeWatch and not skip then pcall(V.RangeWatch, unit, guid, id) end -- (its rings walked past: VolunteersRange)
  local now = GetTime()
  if lastLook[guid] and now - lastLook[guid] < V.THROTTLE and not window then return false end
  lastLook[guid] = now
  looks = looks + 1
  if looks >= V.LOOK_SWEEP then
    looks = 0
    for g, at in pairs(lastLook) do
      if now - at >= V.THROTTLE then lastLook[g] = nil end
    end
  end
  local name = Safe(UnitName, unit)
  if type(name) ~= "string" or name == "" then return false end
  local w = V.Here()
  if not w then return false end
  local level = Safe(UnitLevel, unit)
  local react = Safe(UnitReaction, unit, "player")
  local prec = V.Precision(unit, window)
  -- (a guide's NPC our data missed, item 279: its real spot with the guide's note, and never skipped)
  if V.GuideWanted(name) then
    pcall(V.GuideSeen, id, name, w, prec)
    skip = false
  end
  if not skip then pcall(V.NoteInfo, unit, id, level, name) end
  if V.NoteNotable then pcall(V.NoteNotable, unit, id, name, level, prec) end -- (a rare, a boss...: VolunteersPlaces)
  if skip then return true end
  V.Sight(id, name, level, react, prec, w, w.x, w.y,
    { pvp = Safe(UnitIsPVP, unit) and true or nil, cls = Safe(UnitClassification, unit), fg = V.Faction(unit) })
  return true
end

-- A guide's NPC our data misses (1.4.11, item 279, Kooki3z 2026-12-10: "make sure we are getting NPC info for these
-- out in updates so targeting and routing to them ends up correcting itself over time"). Nav.lua's N.GuideTargetMiss:
-- a guide step said to target `name` and our lists had none of it near the step's point (`kind` "missing") or only
-- farther than its point (`kind` "far", `id` that one's). Kept (`guidenpcs`, type "g", VolunteersComm.lua's V.TYPES)
-- with the guide's point (level `cont`, x, y), the map and subzone, `guide` the guide's word ("rxp"); one per name and
-- cell, counted. The name is wanted this session (V.guideWanted): when the player then targets it, has it under the
-- mouse or talks to it (V.Note), its real spot goes in with it (V.GuideSeen: "seen") and its sighting is never skipped.
-- Only while volunteering (the opt-in: Neither, the default, keeps and sends nothing); the NPC's name and spots only.
V.guideWanted = {}
function V.GuideWanted(name)
  return type(name) == "string" and V.guideWanted[name:lower()] ~= nil
end
function V.GuideMiss(kind, name, id, cont, x, y, guide)
  if not V.On() or type(name) ~= "string" or name == "" or not (cont and x and y) or not V.MergeTyped then return nil end
  local stamp = time and time() or 0
  local _, sub, map = V.ZoneNow()
  local r = { t = "g", kind = kind == "far" and "far" or "missing", id = tonumber(id), cont = cont, x = x, y = y,
    map = map, first = stamp, last = stamp, n = 1, name = name, guide = guide, sub = sub }
  local have = V.MergeTyped(r)
  local list = V.guideWanted[name:lower()] or {}
  list[V.KeyOf("g", r)] = true
  V.guideWanted[name:lower()] = list
  return have
end
-- NPC `id` called `name`, wanted by a guide (V.GuideWanted), seen at `w` (V.Here's) within `prec` yd: its spot and id
-- into each of its "g" records this session (V.MERGE.g keeps the most precise).
function V.GuideSeen(id, name, w, prec)
  local list = type(name) == "string" and V.guideWanted[name:lower()]
  local store = list and V.Store()
  local tbl = store and type(store.guidenpcs) == "table" and store.guidenpcs
  if not tbl then return 0 end
  local stamp, n = time and time() or 0, 0
  for key in pairs(list) do
    local g = tbl[key]
    if type(g) == "table" then
      V.MergeTyped({ t = "g", kind = "seen", id = tonumber(id), cont = g.cont, x = g.x, y = g.y, name = g.name,
        nx = w.x, ny = w.y, nz = w.z, prec = math.max(1, math.min(100, math.floor((prec or 40) + 0.5))),
        first = stamp, last = stamp, n = 1 })
      n = n + 1
    end
  end
  return n
end

-- At most MAX_RECORDS: the oldest handed on or submitted ones go first, then the oldest. Counted first, nothing made
-- unless it's over; then only the few over it are picked, in one pass (1.4.6.1: a list of the whole table, a table per
-- record, made on every call, a record merged or seen, and sorted: tens of MB in one frame, a player's stutters;
-- `test_volunteers_stutter_1461.py`). Exactly as many go as before: nothing more is dropped.
local function TrimScore(r)
  if type(r) ~= "table" then return 0 end
  return (r.sent and 0 or 4294967296) + (tonumber(r.last) or 0)
end
V.TRIM_PICK = 64 -- (over the cap by at most this many: picked in one pass; more (a cap lowered): the keys sorted)
function V.TrimTable(recs, max)
  local n = 0
  for _ in pairs(recs) do n = n + 1 end
  local drop = n - max
  if drop <= 0 then return 0 end
  if drop <= V.TRIM_PICK then
    -- (the `drop` lowest scores, kept in order in two small lists)
    local ks, ss, m = {}, {}, 0
    for k, r in pairs(recs) do
      local sc = TrimScore(r)
      if m < drop or sc < ss[m] then
        local i = (m < drop) and m + 1 or m
        while i > 1 and ss[i - 1] > sc do ks[i], ss[i] = ks[i - 1], ss[i - 1] i = i - 1 end
        ks[i], ss[i] = k, sc
        if m < drop then m = m + 1 end
      end
    end
    for i = 1, m do recs[ks[i]] = nil end
    return m
  end
  local keys, score, i = {}, {}, 0
  for k, r in pairs(recs) do
    i = i + 1
    keys[i], score[k] = k, TrimScore(r)
  end
  table.sort(keys, function(a, b)
    local sa, sb = score[a], score[b]
    if sa ~= sb then return sa < sb end
    return tostring(a) < tostring(b)
  end)
  for j = 1, drop do recs[keys[j]] = nil end
  return drop
end
function V.Trim(recs) return V.TrimTable(recs, V.MAX_RECORDS) end

-- The sweep (1.4.7, Kooki3z 2026-12-04: "if the data they have isn't shipped by a collector in a week or its not in
-- the search DB by then maybe we drop it", so the saved store doesn't fill up over days and weeks; an exception to keep
-- data forever, for AzerothGPS_Collected only). A record (the NPC records and the typed tables) is dropped when
-- (a) it's now known: a regular-game NPC we don't ship (V.SkipRecord), or a shipped NPC about its own spots (V.Roaming,
--     an addon update having shipped it); (b) it was handed on and a Collector took it (`sent`); (c) it was first seen
--     KEEP_DAYS ago or more, delivered or not.
-- A Collector's records are what the desktop Collector app uploads: (a) and (c) only, so the app (or the website) has
-- KEEP_DAYS to send them; VolunteersReminder.lua reminds a Collector at login. (d) (1.4.10) Records the app says it
-- uploaded (CollectorSeen.lua's `through`, V.AppSeen), unchanged since login, go too, for anyone. Run at login
-- and every SWEEP_EVERY seconds, SWEEP_SLICE records a tick (never the whole store in one frame: 1.4.6.1's stutters).
-- The caps (V.TrimTable) stay as a backstop, and bound the store whatever KEEP_DAYS is.
-- (1.4.9, Kooki3z 2026-12-06: "make it 14 days", a week before. Scanners' undelivered records keep the same 14. The
-- store at its caps, 14,800 records, is ~93,000 distinct saved values (36% of the saved file's limit, ns.SAVED_LIMIT,
-- before AzerothGPSDB's own), a sweep tick ~37,000 Lua instructions (~2 ms on the slow client's clock) as before: a
-- longer keep fills the caps sooner, never past them. Kooki3z's own live store was at 4,736 records, its rares and
-- bosses at their 3,000 cap, under 4 days old: an active Collector's oldest go by the caps before the 14 days.)
V.KEEP_DAYS = 14
V.SWEEP_EVERY = 300 -- (seconds between passes)
V.SWEEP_TICK = 0.5 -- (seconds between slices of a pass)
V.SWEEP_SLICE = 40 -- (records looked at a tick, at most)
V.SWEPT = { "records", "objects", "notable", "links", "flips", "npcinfo", "vendors", "guidenpcs", "caveways" }
local sweep = { tbl = 0, key = nil, nextAt = 0 }

-- The Collector app's last upload (1.4.10, item 267, Kooki3z 2026-12-09: the reminder nagged app users, as the addon
-- couldn't see the app's uploads). The app writes CollectorSeen.lua (AzerothGPS_CollectorApp) after each upload; read
-- here, never written. { lastUpload, through } checked, or nil: numbers, not past now (APP_SKEW for the clocks),
-- `through` not past `lastUpload`. Its `store` must be this store's `sid` (V.EnsureSid): another account's upload says
-- nothing about this one. `through` is believed only then; `lastUpload` also when this store had no sid when the app
-- read it (an addon before 1.4.10: the reminder only).
-- (1.4.14, Kooki3z 2026-12-16: a new game account's file switched Collector 0.1.9 to that account only, and its
-- CollectorSeen.lua named the new account's store. From 0.1.10 the app uploads every account and writes
-- `stores[sid] = { lastUpload, through }` for each, the top-level fields being the account saved last: this store's
-- own entry is read first, else the top level as before.)
V.APP_SKEW = 3600
local function Stamp(v)
  v = tonumber(v)
  if not v or v ~= v or v <= 0 or v == math.huge then return nil end
  return v
end
function V.AppSeen(now)
  now = now or (time and time() or 0)
  local app, t = rawget(_G, "AzerothGPS_CollectorApp"), rawget(_G, "AzerothGPS_Collected")
  if type(app) ~= "table" then return nil end
  local sid = type(t) == "table" and type(t.sid) == "string" and t.sid or nil
  local stores = type(app.stores) == "table" and app.stores or nil
  local own = sid and stores and stores[sid]
  if type(own) == "table" then
    -- (Collector 0.1.10: every account's upload, by its store's sid; the top level is only the account saved last)
    local last = Stamp(own.lastUpload)
    if not last or last > now + V.APP_SKEW then return nil end
    local through = Stamp(own.through)
    if through and through > last then through = nil end
    return { lastUpload = last, through = through }
  end
  local store = type(app.store) == "string" and app.store or nil
  local same = store ~= nil and sid ~= nil and store == sid
  if store and sid and not same then return nil end
  local last = Stamp(app.lastUpload)
  if last and last > now + V.APP_SKEW then last = nil end
  if not last then return nil end
  local through = same and Stamp(app.through) or nil
  if through and through > last then through = nil end
  return { lastUpload = last, through = through }
end

-- The records the app had uploaded as they were at login (last seen by its `through`), each with its last-seen time and
-- count then: the sweep drops one only while both are unchanged, so nothing noted or handed in since (a Scanner's old
-- record merged in, a sighting more) goes before the app sends it. One pass as the file loads, only when the app gave
-- a `through` (V.MarkUploaded); weak keys, the records themselves.
local uploaded = setmetatable({}, { __mode = "k" })
local function Mark(r) return (tonumber(r.last) or tonumber(r.first) or 0) .. ":" .. (tonumber(r.n) or 1) end
function V.MarkUploaded(now)
  for r in pairs(uploaded) do uploaded[r] = nil end
  local seen, t = V.AppSeen(now), rawget(_G, "AzerothGPS_Collected")
  local through = seen and seen.through
  if not through or type(t) ~= "table" then return 0 end
  local n = 0
  for _, name in ipairs(V.SWEPT) do
    local tbl = t[name]
    if type(tbl) == "table" then
      for _, r in pairs(tbl) do
        if type(r) == "table" then
          local stamp = Stamp(r.last) or Stamp(r.first)
          if stamp and stamp <= through then
            uploaded[r], n = Mark(r), n + 1
          end
        end
      end
    end
  end
  return n
end
-- Whether record `r` is one the app uploaded, unchanged since.
function V.Uploaded(r) return type(r) == "table" and uploaded[r] ~= nil and uploaded[r] == Mark(r) end

-- Whether record `r` of table `name` goes (`now`: time(), `collector`: the player's role is Collector).
function V.SweepDrops(r, name, now, collector)
  if type(r) ~= "table" then return true end
  if V.Uploaded(r) then return true end -- (the Collector app sent it: 1.4.10)
  if name == "records" and (r.t == nil or r.t == "n") and type(r.id) == "number" then
    if V.SkipRecord(r) then return true end
    if type(r.x) == "number" and type(r.y) == "number" and type(r.cont) == "number" and V.KnownSpots(r.id)
      and V.Roaming(r.id, r.cont, r.x, r.y, r.prec) then return true end
  end
  if r.sent and not collector then return true end
  local first = tonumber(r.first) or tonumber(r.last)
  if not first then
    r.first = now -- (no date: from now on, KEEP_DAYS counted)
    return false
  end
  return now - first >= V.KEEP_DAYS * 86400
end
V.MarkUploaded() -- (the saved store as it loads, before the login's first sweep)
-- One tick of the sweep: starts a pass when due, then looks at up to SWEEP_SLICE records. The records dropped.
function V.SweepStep(now)
  now = now or (time and time() or 0)
  local t = rawget(_G, "AzerothGPS_Collected")
  if type(t) ~= "table" then return 0 end
  if sweep.tbl == 0 then
    if now < sweep.nextAt then return 0 end
    sweep.tbl, sweep.key = 1, nil
  end
  local collector = V.Role() == "collector"
  local budget, dropped = V.SWEEP_SLICE, 0
  while budget > 0 and sweep.tbl > 0 do
    local name = V.SWEPT[sweep.tbl]
    local tbl = t[name]
    if type(tbl) ~= "table" then
      sweep.tbl, sweep.key = sweep.tbl + 1, nil
    else
      -- (the slice's keys first, from the cursor, which is never one dropped: a dropped key isn't walked on from)
      local keys, k = {}, sweep.key
      if k ~= nil and tbl[k] == nil then k = nil end -- (gone meanwhile, a cap or a Delete: from the start again)
      if k ~= nil then keys[1] = k end
      while #keys <= budget do
        local ok, nk = pcall(next, tbl, k)
        if not ok then nk = nil end
        if nk == nil then break end
        keys[#keys + 1], k = nk, nk
      end
      local n = math.min(#keys, budget)
      for i = 1, n do
        if V.SweepDrops(tbl[keys[i]], name, now, collector) then
          tbl[keys[i]] = nil
          dropped = dropped + 1
        end
      end
      budget = budget - n
      if keys[n + 1] ~= nil then
        sweep.key = keys[n + 1]
      else
        sweep.tbl, sweep.key = sweep.tbl + 1, nil
      end
    end
    if sweep.tbl > #V.SWEPT then
      sweep.tbl, sweep.key, sweep.nextAt = 0, nil, now + V.SWEEP_EVERY
    end
  end
  return dropped
end
function V.SweepReset() sweep.tbl, sweep.key, sweep.nextAt = 0, nil, 0 end
local sweeper
function V.SweepStart()
  if sweeper or not (C_Timer and C_Timer.NewTicker) then return end
  sweeper = C_Timer.NewTicker(V.SWEEP_TICK, function() pcall(V.SweepStep) end)
end

-- The counts for Options: { seen (records of every kind), sent (handed on or submitted) }.
V.COUNTED = { "records", "objects", "notable", "links", "flips", "npcinfo", "vendors", "guidenpcs", "caveways" }
function V.Counts()
  local t = rawget(_G, "AzerothGPS_Collected")
  local seen, sent = 0, 0
  for _, name in ipairs(V.COUNTED) do
    for _, r in pairs(type(t) == "table" and type(t[name]) == "table" and t[name] or {}) do
      seen = seen + 1
      if type(r) == "table" and r.sent then sent = sent + 1 end
    end
  end
  return seen, sent
end

-- "Delete my data": everything collected gone.
function V.DeleteAll()
  _G.AzerothGPS_Collected = nil
  wipe(lastLook)
end

-- The events: registered only while a volunteer (Neither: nothing listens).
-- (1.4.8, the audit's C3: the auction house, the stable, a quest's progress and completion, an innkeeper's binding
-- too, as Layers.lua's own learning has them)
local WINDOW = { GOSSIP_SHOW = true, MERCHANT_SHOW = true, TRAINER_SHOW = true, QUEST_DETAIL = true,
  QUEST_GREETING = true, TAXIMAP_OPENED = true, BANKFRAME_OPENED = true, AUCTION_HOUSE_SHOW = true,
  PET_STABLE_SHOW = true, QUEST_PROGRESS = true, QUEST_COMPLETE = true, CONFIRM_BINDER = true }
V.WINDOW = WINDOW

-- (item 203 B, Kooki3z 2026-12-02: "collect as much NPC info as possible", passive, what the player's own client shows
-- them) The NPC's own fields, once per id (the newest seen; the sightings stay per spot): its title line, type, family,
-- classification, faction group, sex, PvP flag, the levels seen. Never max health (a secret value) or a model id (none).
function V.Info(id)
  local t = V.Store()
  t.npcs = type(t.npcs) == "table" and t.npcs or {}
  local n = t.npcs[id]
  if not n then
    n = {}
    t.npcs[id] = n
  end
  return n
end
local function Str(v) return type(v) == "string" and v ~= "" and v or nil end
-- The tooltip's level line, in the client's language (Kooki3z's live collection 2026-12-02: "Level ?? (Elite)" saved
-- as an Arcane Sentry's title, no digit in it): its start from the game's own level templates ("Level %s %s" ->
-- "^Level "; a template starting with its value, "%s级": the words after it), and a classification in parentheses
-- ("(Elite)", "(Rare)", "(Boss)", the client's words and English).
V.LEVEL_TEMPLATES = { "TOOLTIP_UNIT_LEVEL", "TOOLTIP_UNIT_LEVEL_TYPE", "TOOLTIP_UNIT_LEVEL_CLASS",
  "TOOLTIP_UNIT_LEVEL_RACE_CLASS", "TOOLTIP_UNIT_LEVEL_CLASS_TYPE", "TOOLTIP_UNIT_LEVEL_RACE_CLASS_TYPE",
  "UNIT_LEVEL_TEMPLATE", "UNIT_TYPE_LEVEL_TEMPLATE", "UNIT_TYPE_PLUS_LEVEL_TEMPLATE", "UNIT_LETHAL_LEVEL_TEMPLATE",
  "UNIT_TYPE_LETHAL_LEVEL_TEMPLATE", "UNIT_PLUS_LEVEL_TEMPLATE", "LEVEL" }
V.CLASS_WORDS = { "ELITE", "RARE", "RARE_ELITE", "BOSS" }
local function Plain(text) return (text:gsub("([%^%$%(%)%%%.%[%]%*%+%-%?])", "%%%1")) end
local levelHeads
local function LevelHeads()
  if levelHeads then return levelHeads end
  local heads, seen = {}, {}
  local function add(h, anywhere) -- (`anywhere`: after the value, "60级", so found anywhere in the line)
    h = h and h:gsub("^%s+", ""):gsub("%s+$", "")
    if h and h ~= "" and not seen[h] then seen[h], heads[#heads + 1] = true, { h = h, anywhere = anywhere } end
  end
  for _, g in ipairs(V.LEVEL_TEMPLATES) do
    local t = rawget(_G, g)
    if type(t) == "string" and t ~= "" then
      local head = t:match("^(.-)%%") -- (the words before the first value)
      if head and head:find("%S") then add(head) else
        add(t:match("^%%%d?%$?[sd](.-)%%") or t:match("^%%%d?%$?[sd](.+)$"), true)
      end
    end
  end
  add("Level")
  levelHeads = heads
  return heads
end
local function ClassWords()
  local out = { "Elite", "Rare", "Rare Elite", "Boss" }
  for _, g in ipairs(V.CLASS_WORDS) do
    local t = rawget(_G, g)
    if type(t) == "string" and t ~= "" then out[#out + 1] = t end
  end
  return out
end
function V.IsLevelLine(text)
  if type(text) ~= "string" then return false end
  local s = text:gsub("|c%x%x%x%x%x%x%x%x", ""):gsub("|r", ""):gsub("^%s+", "")
  for _, e in ipairs(LevelHeads()) do
    local h = e.h
    if s:sub(1, #h) == h then return true end -- (starts like the level line)
    if e.anywhere and s:find(Plain(h)) then return true end -- (a value-first language: "60级")
  end
  if s:find("%?%?") then return true end -- ("??": a level too high to show)
  for _, w in ipairs(ClassWords()) do
    if s:find("%(" .. Plain(w) .. "%)") then return true end
  end
  return false
end
-- The NPC's title (its subtitle: "<Weapon Merchant>"): the tooltip's line between the name and the level line, never
-- the level line or a classification; nil when there's none (the level line straight under the name).
function V.TitleFromLines(lines)
  if type(lines) ~= "table" then return nil end
  local function text(i)
    local l = lines[i]
    local t = type(l) == "table" and Str(l.leftText) or nil
    if t and ns.IsSecret and ns.IsSecret(t) then return nil end
    return t
  end
  local second = text(2)
  if not second or V.IsLevelLine(second) then return nil end
  if second:find("^<.*>$") then return second end
  -- (not in <>: the title only with the level line next, under it)
  if V.IsLevelLine(text(3)) then return second end
  return nil
end
function V.TitleOf(unit)
  local TI = C_TooltipInfo
  if not (TI and TI.GetUnit) then return nil end
  local ok, d = pcall(TI.GetUnit, unit)
  return ok and type(d) == "table" and V.TitleFromLines(d.lines) or nil
end
-- Where the player is (every sighting, Kooki3z 2026-12-02: Dalaran's NPCs had none): the zone (the zone text, else
-- the map's name), the subzone (the subzone text, else the minimap's when it differs from the zone), the map id
-- (Dalaran its own map on WoW Forever).
function V.ZoneNow()
  local map = C_Map and C_Map.GetBestMapForUnit and Safe(C_Map.GetBestMapForUnit, "player")
  map = type(map) == "number" and map or nil
  local zone = Str(GetZoneText and Safe(GetZoneText)) or Str(GetRealZoneText and Safe(GetRealZoneText))
  if not zone and map and C_Map.GetMapInfo then
    local info = Safe(C_Map.GetMapInfo, map)
    zone = type(info) == "table" and Str(info.name) or nil
  end
  local sub = Str(GetSubZoneText and Safe(GetSubZoneText))
  if not sub then
    local mm = Str(GetMinimapZoneText and Safe(GetMinimapZoneText))
    if mm and mm ~= zone then sub = mm end
  end
  if zone and ns.IsSecret and ns.IsSecret(zone) then zone = nil end
  if sub and ns.IsSecret and ns.IsSecret(sub) then sub = nil end
  return zone, sub, map
end
function V.NoteInfo(unit, id, level, name)
  local n = V.Info(id)
  if type(name) == "string" and name ~= "" and not (ns.IsSecret and ns.IsSecret(name)) then n.name = name end
  local function set(k, fn, ...)
    local v = Safe(fn, ...)
    if v ~= nil and v ~= "" then n[k] = v end
  end
  set("ctype", UnitCreatureType, unit)
  set("family", UnitCreatureFamily, unit)
  set("cls", UnitClassification, unit)
  set("fgroup", UnitFactionGroup, unit)
  set("sex", UnitSex, unit)
  n.pvp = Safe(UnitIsPVP, unit) and true or n.pvp
  n.title = V.TitleOf(unit) or n.title
  if type(level) == "number" and level > 0 then
    n.lmin = math.min(n.lmin or level, level)
    n.lmax = math.max(n.lmax or level, level)
  end
  local zone, sub, map = V.ZoneNow()
  n.zone, n.subzone, n.map = zone or n.zone, sub or n.subzone, map or n.map
  n.seen = time and time() or 0
  n.first = n.first or n.seen
  if V.UpdateInfo then V.UpdateInfo(id) end
end

-- What a window the player opened with the NPC shows (never opened by the addon): its wares, its training, its flight
-- node, its gossip's kinds, its quests. Into V.Info(id). Since 1.4.8 (the audit's C1) also the services it offers as
-- Data/Npcs.lua's letters (`svc`: v vendor, r repairs, t trainer, f flight master, i innkeeper, b banker, a auctioneer,
-- s stable master, q quests, g gossip), its trainer kind (`tk`: "class" or "trade"), and `win` when the window proves
-- it offers something (V.Windowed: never skipped). The quests offered and taken are kept together, QUEST_MAX each.
V.QUEST_MAX = 16
V.SVC_ORDER = "gqvftibasr" -- (the letters kept in Data/Npcs.lua's order: npcspots.SVC_ORDER)
-- (a gossip option's icon, the game's own GossipFrame icons by file id: the service it leads to)
V.GOSSIP_ICON_SVC = { [132060] = "v", [132058] = "t", [132057] = "f", [132052] = "i", [132050] = "b" }
-- (the window events and what each proves: its letter; a quest window "q")
V.WINDOW_SVC_OF = { MERCHANT_SHOW = "v", TRAINER_SHOW = "t", TAXIMAP_OPENED = "f", BANKFRAME_OPENED = "b",
  CONFIRM_BINDER = "i", AUCTION_HOUSE_SHOW = "a", PET_STABLE_SHOW = "s", QUEST_DETAIL = "q", QUEST_GREETING = "q",
  QUEST_PROGRESS = "q", QUEST_COMPLETE = "q" }
function V.AddSvc(n, letters)
  local have = tostring(n.svc or "") .. tostring(letters or "")
  local out = {}
  for c in V.SVC_ORDER:gmatch(".") do
    if have:find(c, 1, true) then out[#out + 1] = c end
  end
  n.svc = out[1] and table.concat(out) or nil
end
local function AddQuest(n, k, q)
  if type(q) ~= "number" or q <= 0 then return end
  n[k] = type(n[k]) == "table" and n[k] or {}
  for _, x in ipairs(n[k]) do if x == q then return end end
  if #n[k] < V.QUEST_MAX then n[k][#n[k] + 1] = q end
end
V.AddQuest = AddQuest
function V.NoteWindow(ev)
  if not V.On() or InCombat() then return false end
  local id = V.NpcId(Safe(UnitGUID, "npc"))
  if not id then return false end
  local n = V.Info(id)
  local stamp = time and time() or 0
  local name = Safe(UnitName, "npc")
  if type(name) == "string" and name ~= "" then n.name = name end
  n.first = n.first or stamp
  n.seen = stamp
  local svc = V.WINDOW_SVC_OF[ev]
  if svc then
    V.AddSvc(n, svc)
    n.win = true
  end
  if ev == "MERCHANT_SHOW" then
    local items = {}
    local count = Safe(GetMerchantNumItems) or 0
    local MF = C_MerchantFrame
    for i = 1, math.min(count, 200) do
      local itemID = Safe(GetMerchantItemID, i)
      local price, stock, ext
      if MF and MF.GetItemInfo then
        local ok, info = pcall(MF.GetItemInfo, i)
        if ok and type(info) == "table" then price, stock, ext = info.price, info.numAvailable, info.hasExtendedCost end
      elseif GetMerchantItemInfo then
        local ok, _, _, p, _, avail, _, _, e = pcall(GetMerchantItemInfo, i)
        if ok then price, stock, ext = p, avail, e end
      end
      if itemID then
        items[#items + 1] = { item = itemID, price = price, stock = (stock and stock >= 0) and stock or nil,
          ext = ext and true or nil }
      end
    end
    n.sells, n.repairs, n.soldAt = items, Safe(CanMerchantRepair) and true or nil, stamp
    if n.repairs then V.AddSvc(n, "r") end
    if V.UpdateVendor then V.UpdateVendor(id) end
  elseif ev == "TRAINER_SHOW" then
    local list = {}
    for i = 1, math.min(Safe(GetNumTrainerServices) or 0, 300) do
      local ok, tname, rank, kind = pcall(GetTrainerServiceInfo, i)
      if ok and Str(tname) and kind ~= "header" then
        list[#list + 1] = { name = tname, rank = Str(rank), cost = Safe(GetTrainerServiceCost, i),
          level = Safe(GetTrainerServiceLevelReq, i) }
      end
    end
    n.trains, n.trainedAt = list, stamp
    if IsTradeskillTrainer then n.tk = Safe(IsTradeskillTrainer) and "trade" or "class" end
  elseif ev == "TAXIMAP_OPENED" then
    local TM = C_TaxiMap
    local map = C_Map and C_Map.GetBestMapForUnit and Safe(C_Map.GetBestMapForUnit, "player")
    local ok, nodes = pcall(TM and TM.GetAllTaxiNodes, map)
    if ok and type(nodes) == "table" then
      local here, reach = nil, {}
      for _, nd in ipairs(nodes) do
        if nd.state == 0 then here = nd.nodeID elseif nd.state == 1 then reach[#reach + 1] = nd.nodeID end
      end
      n.taxiNode, n.taxiReach = here or n.taxiNode, reach
    end
  elseif ev == "GOSSIP_SHOW" then
    local G = C_GossipInfo
    local kinds = {}
    V.AddSvc(n, "g")
    local ok, opts = pcall(G and G.GetOptions)
    for _, o in ipairs(ok and type(opts) == "table" and opts or {}) do
      if o.icon then
        kinds[#kinds + 1] = o.icon
        local l = V.GOSSIP_ICON_SVC[o.icon]
        if l then V.AddSvc(n, l) n.win = true end
      end
    end
    local ok2, av = pcall(G and G.GetAvailableQuests)
    for _, q in ipairs(ok2 and type(av) == "table" and av or {}) do AddQuest(n, "offers", q.questID) end
    local ok3, ac = pcall(G and G.GetActiveQuests)
    for _, q in ipairs(ok3 and type(ac) == "table" and ac or {}) do AddQuest(n, "takes", q.questID) end
    if kinds[1] then n.gossip = kinds end
    if (ok2 and type(av) == "table" and av[1]) or (ok3 and type(ac) == "table" and ac[1]) then
      V.AddSvc(n, "q")
      n.win = true
    end
  elseif ev == "QUEST_DETAIL" then
    AddQuest(n, "offers", Safe(GetQuestID))
  elseif ev == "QUEST_PROGRESS" or ev == "QUEST_COMPLETE" then
    AddQuest(n, "takes", Safe(GetQuestID))
  elseif ev == "QUEST_GREETING" then
    -- (several quests to pick from: the ones offered, the ones to hand in; their ids where the client gives them)
    for i = 1, math.min(Safe(GetNumAvailableQuests) or 0, 32) do
      if GetAvailableQuestInfo then
        local got = { pcall(GetAvailableQuestInfo, i) }
        if got[1] then AddQuest(n, "offers", got[6]) end
      end
    end
    for i = 1, math.min(Safe(GetNumActiveQuests) or 0, 32) do
      if GetActiveQuestID then AddQuest(n, "takes", Safe(GetActiveQuestID, i)) end
    end
  end
  if V.UpdateInfo then V.UpdateInfo(id) end
  return true
end

local frame
function V.Refresh()
  if not CreateFrame then return end
  frame = frame or CreateFrame("Frame")
  frame:UnregisterAllEvents()
  if not V.On() then return end
  V.SweepStart() -- (the store's old and handed-on records dropped, a slice at a time: 1.4.7)
  for _, ev in ipairs({ "UPDATE_MOUSEOVER_UNIT", "PLAYER_TARGET_CHANGED", "NAME_PLATE_UNIT_ADDED", "GOSSIP_SHOW",
    "MERCHANT_SHOW", "TRAINER_SHOW", "QUEST_DETAIL", "QUEST_GREETING", "TAXIMAP_OPENED", "BANKFRAME_OPENED",
    "MAIL_SHOW", "AUCTION_HOUSE_SHOW", "PET_STABLE_SHOW", "QUEST_PROGRESS", "QUEST_COMPLETE", "CONFIRM_BINDER" }) do
    pcall(frame.RegisterEvent, frame, ev)
  end
  frame:SetScript("OnEvent", function(_, ev, unit)
    if ev == "MAIL_SHOW" then
      pcall(V.NoteObject, "mailbox")
    elseif WINDOW[ev] then
      -- (what the window shows first: an NPC it proves offers something is then never skipped, V.Windowed)
      pcall(V.NoteWindow, ev)
      pcall(V.Note, "npc", true)
    elseif ev == "UPDATE_MOUSEOVER_UNIT" then
      pcall(V.Note, "mouseover")
    elseif ev == "PLAYER_TARGET_CHANGED" then
      pcall(V.Note, "target")
    elseif ev == "NAME_PLATE_UNIT_ADDED" and type(unit) == "string" then
      pcall(V.Note, unit)
    end
  end)
  if ns.TimeScript then ns.TimeScript(frame, "OnEvent", "events (volunteers)") end
end
V.frame = function() return frame end

-- The "?" Report button (1.4.6, item 200 B, Kooki3z 2026-12-01): on the map menu for volunteers only (GPSFrame's QUICK
-- "report"). One click captures what we need to see the problem (V.Capture: the versions, where the player is, the
-- route with its stops, legs and floor heights, why it was last worked out again, the guide, the settings changed, the
-- recent errors; never names or chat), then the Report a Problem window: what kind of problem, a few lines of what
-- happened (REPORT_LINE characters), and Report. Kept with the collected data (`reports`), at most REPORTS_MAX, sent to
-- us with the player's next upload; filed on our side, deduped.
-- (The window, Kooki3z 2026-12-02: AzerothGPS's own, ns.Window with the corner logo, and the setup's gold buttons
-- (Setup.lua's S.SkinGold, item 179); a real text box, several lines, a hint in it and a counter; "attached" said under
-- it, with Show What's Sent opening exactly the text that goes. Over every AzerothGPS window, the map popped out of the
-- minimap too: it opened behind that map at DIALOG.)
V.REPORT_KINDS = { "route", "missing", "map", "performance", "other" }
V.REPORT_LINE = 500
V.REPORTS_MAX = 20
V.REPORT_DEBUG_MAX = 6000 -- (the website takes this much: AzerothGPS-Website's lambda/report.py check_reports)
V.REPORT_STRATA = "FULLSCREEN_DIALOG" -- (ns.POPUP_OVER_STRATA: over the map in any of its windows, and the options)
V.REPORT_W, V.REPORT_H, V.REPORT_SENT_H = 440, 330, 170
function V.KindLabel(kind)
  local L = ns.L or setmetatable({}, { __index = function(_, k) return k end })
  return ({ route = L["Wrong route"], missing = L["Missing NPC or place"], map = L["Map or UI problem"],
    performance = L["Performance"], other = L["Other"] })[kind] or kind
end
-- A report kept: true when it was (a known kind). Since 1.4.10 anyone may report (Kooki3z 2026-12-08): a player who
-- isn't a volunteer keeps it here too, marked `open`, and pressing Report is the consent for that one report only: it's
-- relayed to a Collector once (VolunteersComm.lua's V.OpenTick), never anything else, and nothing joins for good.
function V.AddReport(kind, text, debug)
  local known = false
  for _, k in ipairs(V.REPORT_KINDS) do if k == kind then known = true end end
  if not known then return false end
  local t = V.Store()
  t.reports = type(t.reports) == "table" and t.reports or {}
  local line = tostring(text or ""):gsub("[%c|]", " "):gsub("  +", " "):gsub("^ ", ""):gsub(" $", "")
  line = line:sub(1, V.REPORT_LINE)
  t.reports[#t.reports + 1] = { kind = kind, text = line ~= "" and line or nil,
    debug = tostring(debug or ""):sub(1, V.REPORT_DEBUG_MAX), at = time and time() or 0, version = ns.VERSION,
    open = not V.On() or nil }
  while #t.reports > V.REPORTS_MAX do table.remove(t.reports, 1) end
  if not V.On() and V.OpenStart then V.OpenStart() end
  return true
end

-- The names never sent: the player's, their group's, a player targeted, focused or under the mouse, the realm and the
-- guild. Any of them in the captured text (a stop named after one, an error's text) is "<name>" there.
-- (UnitName gives the name and the realm, GetGuildInfo the guild's name and the rank: only the values wanted are passed
-- on, each call wrapped; Kooki3z's What's Sent, 1.4.6, "Volunteers.lua:576: attempt to compare string with number",
-- the realm taken for `min`. A player's realm from another realm is never sent either.)
function V.Names()
  local out = {}
  local function add(n, min)
    if type(min) ~= "number" then min = 2 end
    if type(n) == "string" and #n >= min and not (ns.IsSecret and ns.IsSecret(n)) then out[#out + 1] = n end
  end
  local function unit(u)
    local name, realm = Safe(UnitName, u)
    add(name)
    add(realm, 4)
  end
  if UnitName then
    unit("player")
    for i = 1, 4 do unit("party" .. i) end
    for i = 1, 40 do unit("raid" .. i) end
    for _, u in ipairs({ "target", "focus", "mouseover" }) do
      if UnitIsPlayer and Safe(UnitIsPlayer, u) then unit(u) end
    end
  end
  if GetRealmName then add((Safe(GetRealmName)), 4) end
  if GetGuildInfo then add((Safe(GetGuildInfo, "player")), 3) end
  table.sort(out, function(a, b) return #a > #b end) -- (the longest first: a name inside another's)
  return out
end
function V.Scrub(text, names)
  text = tostring(text or "")
  for _, n in ipairs(names or V.Names()) do
    text = text:gsub((n:gsub("[%^%$%(%)%%%.%[%]%*%+%-%?]", "%%%0")), "<name>")
  end
  return text
end

-- The text that goes with a report (what Show What's Sent shows): the most needed first, as the website keeps
-- REPORT_DEBUG_MAX characters. Like /agps debug route's: the route's stops, legs, parts with their floor heights, the
-- plan (Nav's N.DescribePlan), the ride check and the risk answers; and the last reasons it was worked out again
-- (Nav's N.rebuilds). Never names (V.Scrub) or chat.
V.CAPTURE_STOPS, V.CAPTURE_LEGS, V.CAPTURE_PARTS, V.CAPTURE_FLOORS, V.CAPTURE_ERRORS = 10, 12, 8, 10, 5
V.CAPTURE_STACK_LINES, V.CAPTURE_PERF, V.CAPTURE_KEPT = 4, 5, 8
V.GUIDES = { { "rxp", "RestedXP" }, { "zygor", "Zygor" }, { "openxp", "OpenXP" }, { "polestar", "Polestar" },
  { "questify", "Questify" }, { "flowup", "FlowUp" }, { "apr", "AzerothPilot" },
  { "guidelime", "Guidelime" }, { "dugi", "Dugi" } }
local function Num(v)
  if type(v) ~= "number" then return v == nil and "-" or tostring(v) end
  if v == math.floor(v) then return string.format("%d", v) end
  return string.format("%.1f", v)
end
function V.Capture()
  local D = ns.Debug or {}
  local Fields = D.Fields or function(t) return tostring(t) end
  local Val = D.Val or tostring
  local N, G, Geo = ns.Nav or {}, ns.GPS or {}, ns.Geo or {}
  local lines = {}
  local function add(s) lines[#lines + 1] = s end
  local now = GetTime and GetTime() or 0
  local build, num = "?", "?"
  if GetBuildInfo then build, num = GetBuildInfo() end
  add("AzerothGPS problem report")
  add(Fields({ version = ns.VERSION or "?", game = tostring(build) .. "." .. tostring(num),
    locale = GetLocale and GetLocale() or "?", date = date and date("%Y-%m-%d %H:%M:%S") or "?" }))
  -- (the addon's memory and CPU as the client counts them: ns.ResourceLine, Core.lua; near the top, never cut)
  add("resources: " .. tostring(Safe(ns.ResourceLine) or "?"))
  -- where: the spot, the map and the zone's names, an instance's, the floor
  local x, y, cont
  do
    local ok, a, b, c = pcall(Geo.RealPlayerWorld)
    if ok then x, y, cont = a, b, c end
  end
  local map = Safe(Geo.PlayerMap)
  local mapName = map and C_Map and C_Map.GetMapInfo and Safe(function() return C_Map.GetMapInfo(map).name end)
  local inInst, instType = Safe(IsInInstance)
  local instName, _, diff, instID
  if inInst and GetInstanceInfo then
    local ok, n, _, d, _, _, _, _, id = pcall(GetInstanceInfo)
    if ok then instName, diff, instID = n, d, id end
  end
  add("where: " .. Fields({ cont = cont or false, x = x or false, y = y or false, map = map or false,
    mapName = mapName or false, zone = Safe(GetRealZoneText) or false, subzone = Safe(GetSubZoneText) or false,
    minimapZone = Safe(GetMinimapZoneText) or false,
    instance = inInst and (tostring(instType) .. ":" .. tostring(instName) .. ":" .. tostring(instID) .. ":"
      .. tostring(diff)) or false,
    z = Safe(N.PlayerZ) or false, floor = cont and Safe(N.FollowedZ) or false, indoors = Safe(N.Indoors),
    swimming = Safe(N.Swimming), level = Safe(UnitLevel, "player") or false,
    class = Safe(UnitClassBase, "player") or false, faction = Safe(UnitFactionGroup, "player") or false,
    square = G.MinimapTaken and Safe(G.MinimapTaken) and true or false }))
  -- the guide followed and its step
  local guides = {}
  for _, g in ipairs(V.GUIDES) do
    local m = ns[g[2]]
    if type(m) == "table" and m.Available and Safe(m.Available) then
      guides[#guides + 1] = g[2] .. (m.On and Safe(m.On) and " (followed)" or "")
    end
  end
  add("guides: " .. (#guides > 0 and table.concat(guides, ", ") or "none") .. ", steps ahead "
    .. tostring(ns.settings and ns.settings.gps and ns.settings.gps.guideStepsAhead or 1))
  -- the route: its stops, legs and parts (each part's floor heights)
  local stops, r = N.stops or {}, N.route
  add("route: " .. Fields({ stops = #stops, shown = r and true or false, pending = r and r.pending and true or false,
    yards = r and (r.totalYards or r.length) or false, rideSeconds = r and r.totalRide or false,
    paused = N.paused and true or false, degraded = N.degraded and true or false,
    roadMode = G.roadMode or false, wallMode = G.wallMode or false }))
  for i = 1, math.min(#stops, V.CAPTURE_STOPS) do
    local d = stops[i]
    local guide = {}
    for _, g in ipairs(V.GUIDES) do
      if d[g[1]] ~= nil then guide[#guide + 1] = g[1] .. "=" .. Val(d[g[1]]) end
    end
    if d.guideStep then guide[#guide + 1] = "step=" .. Val(d.guideStep) end
    if d.guideAhead then guide[#guide + 1] = "ahead=" .. Val(d.guideAhead) end
    add(string.format("  stop %d: %s (%s, %s, %s) z=%s npc=%s%s", i, tostring(d.name or "?"), Num(d.cont), Num(d.x),
      Num(d.y), Num(d.z), Num(d.npc or d.npcId), #guide > 0 and (" " .. table.concat(guide, " ")) or ""))
  end
  if #stops > V.CAPTURE_STOPS then add(string.format("  (%d stops more)", #stops - V.CAPTURE_STOPS)) end
  for i, lg in ipairs(r and r.legs or {}) do
    if i > V.CAPTURE_LEGS then add(string.format("  (%d legs more)", #r.legs - V.CAPTURE_LEGS)) break end
    if lg.ride then
      add(string.format("  leg %d: ride %s %ss from %s", i, tostring(lg.ride[10] or lg.ride[8] or "?"),
        Num(lg.ride[7]), tostring(lg.from or "?")))
    else
      add(string.format("  leg %d: walk on %s (%s, %s) to (%s, %s) %s yd", i, Num(lg.cont), Num(lg.x1), Num(lg.y1),
        Num(lg.x2), Num(lg.y2), Num(lg.yards)))
    end
  end
  for i, part in ipairs(r and r.parts or {}) do
    if i > V.CAPTURE_PARTS then add(string.format("  (%d parts more)", #r.parts - V.CAPTURE_PARTS)) break end
    local pts = part.pts or {}
    local floors, seen, lo, hi = {}, {}, nil, nil
    for _, z in ipairs(part.fz or part.zs or {}) do
      if type(z) == "number" then
        lo, hi = math.min(lo or z, z), math.max(hi or z, z)
        local k = math.floor(z + 0.5)
        if not seen[k] and #floors < V.CAPTURE_FLOORS then seen[k] = true floors[#floors + 1] = tostring(k) end
      end
    end
    local flags = {}
    for _, f in ipairs({ "sketch", "unknown", "blocked", "unconnected", "pending" }) do
      if part[f] then flags[#flags + 1] = f end
    end
    add(string.format("  part %d: on %s, %d points, (%s, %s) to (%s, %s), floors %s%s%s", i, Num(part.cont), #pts / 2,
      Num(pts[1]), Num(pts[2]), Num(pts[#pts - 1]), Num(pts[#pts]),
      #floors > 0 and table.concat(floors, " > ") or "none",
      lo and string.format(" (%s to %s)", Num(lo), Num(hi)) or "", #flags > 0 and (" " .. table.concat(flags, " ")) or ""))
  end
  if #stops > 0 then
    add("plan: " .. tostring(Safe(N.DescribePlan) or "?"))
    local risk = {}
    for k, v in pairs(N.riskOk or {}) do risk[#risk + 1] = tostring(k) .. "=" .. tostring(v) end
    table.sort(risk)
    add("ride check: " .. tostring(N.lastRideCheck or "none") .. " | risk answers: "
      .. (#risk > 0 and table.concat(risk, " ") or "none") .. " | " .. tostring(Safe(N.HostileNote) or "no hostile note"))
  end
  local rb = N.rebuilds or {}
  add(string.format("worked out again (last %d):", #rb))
  for _, e in ipairs(rb) do
    add(string.format("  %.0f s ago: %s%s at (%s, %s, %s)", now - (e.t or now), tostring(e.why),
      (e.n or 1) > 1 and string.format(" x%d", e.n) or "", Num(e.cont), Num(e.x), Num(e.y)))
  end
  -- the recent errors (the last few, their stacks short)
  -- (kept across sessions, a kind each, counted: ns.KeepError; the newest last)
  local errors = ns.db and type(ns.db.errors) == "table" and ns.db.errors or {}
  add(string.format("errors (%d):", #errors))
  for i = math.max(1, #errors - V.CAPTURE_ERRORS + 1), #errors do
    local e = errors[i]
    add("  " .. Fields({ what = e.what, time = e.time, n = e.n or 1, first = e.first or e.time or false,
      version = e.version or false }) .. " " .. tostring(e.err))
    if e.stack then
      local n = 0
      for l in tostring(e.stack):gmatch("[^\n]+") do
        n = n + 1
        if n > V.CAPTURE_STACK_LINES then break end
        add("    " .. l)
      end
    end
  end
  -- the settings not at their defaults
  local st, def = ns.settings and ns.settings.gps, ns.DEFAULTS and ns.DEFAULTS.gps or {}
  if type(st) == "table" then
    local keys = {}
    for k, v in pairs(st) do
      if (type(v) ~= "table" or k == "nodeFilter") and Val(v) ~= Val(def[k]) then keys[#keys + 1] = k end
    end
    table.sort(keys)
    local out = {}
    for _, k in ipairs(keys) do out[#out + 1] = k .. "=" .. Val(st[k]) end
    add("settings changed: " .. (#out > 0 and table.concat(out, " ") or "none"))
  end
  -- the addon's timings: its busiest few; the last of what was kept since login
  local names = {}
  for k in pairs(ns.perf or {}) do names[#names + 1] = k end
  table.sort(names, function(a, b) return ns.perf[a].total > ns.perf[b].total end)
  local span = math.max(0.001, now - (ns.perfSince or 0))
  local top = {}
  for i = 1, math.min(V.CAPTURE_PERF, #names) do
    local p = ns.perf[names[i]]
    top[i] = string.format("%s %.2f ms/s %s", names[i], p.total / span, ns.PerfMaxText(p))
  end
  add(string.format("performance (%d fps): %s", GetFramerate and GetFramerate() or 0,
    #top > 0 and table.concat(top, ", ") or "none"))
  local kept = D.kept or {}
  add(string.format("since login (last %d of %d):", math.min(#kept, V.CAPTURE_KEPT), #kept))
  for i = math.max(1, #kept - V.CAPTURE_KEPT + 1), #kept do
    local e = kept[i]
    add(string.format("  %7.2f %s %s", (e.t or 0) - (D.loadedAt or 0), tostring(e.what), Fields(e.fields)))
  end
  -- (the website keeps REPORT_DEBUG_MAX: cut at a line, said so)
  local text = V.Scrub(table.concat(lines, "\n"))
  if #text > V.REPORT_DEBUG_MAX then
    local cut = text:sub(1, V.REPORT_DEBUG_MAX - 8)
    cut = cut:match("^(.*)\n") or cut
    text = cut .. "\n(cut)"
  end
  return text
end

-- The window's parts: a button in the setup's gold style (Setup.lua's S.SkinGold; the game's look where it's missing),
-- `font` its text's (GameFontNormal), and a box with a border holding a scrolling text of several lines.
local function GoldButton(parent, text, w, primary, font)
  local b = CreateFrame("Button", nil, parent)
  b:SetSize(w, 22)
  local fs = b:CreateFontString(nil, "ARTWORK", font or "GameFontNormal")
  fs:SetPoint("LEFT", 6, 0)
  fs:SetPoint("RIGHT", -6, 0)
  fs:SetJustifyH("CENTER")
  if fs.SetWordWrap then fs:SetWordWrap(false) end
  if b.SetFontString then b:SetFontString(fs) end
  if not b.GetFontString or b:GetFontString() == nil then b.GetFontString = function() return fs end end
  b.agpsText = fs
  b:SetText(text)
  fs:SetText(text)
  local S = ns.Setup
  if S and S.SkinGold then S.SkinGold(b, primary) end
  return b
end
V.GoldButton = GoldButton
V.BOX_EDGE = { 0.788, 0.627, 0.243, 0.7 } -- (the gold buttons' edge, a touch fainter)
local function TextBox(parent, w, h, font)
  local holder = CreateFrame("Frame", nil, parent, BackdropTemplateMixin and "BackdropTemplate" or nil)
  holder:SetSize(w, h)
  if holder.SetBackdrop then
    holder:SetBackdrop({ bgFile = "Interface\\Buttons\\WHITE8X8", edgeFile = "Interface\\Buttons\\WHITE8X8",
      edgeSize = 1 })
    holder:SetBackdropColor(0, 0, 0, 0.85)
    local e = V.BOX_EDGE
    holder:SetBackdropBorderColor(e[1], e[2], e[3], e[4])
  end
  local scroll = CreateFrame("ScrollFrame", nil, holder, "UIPanelScrollFrameTemplate")
  scroll:SetPoint("TOPLEFT", 6, -6)
  scroll:SetPoint("BOTTOMRIGHT", -26, 6)
  local edit = CreateFrame("EditBox", nil, scroll)
  edit:SetMultiLine(true)
  edit:SetAutoFocus(false)
  edit:SetFontObject(font or ChatFontNormal)
  edit:SetWidth(w - 36)
  edit:SetHeight(h - 12)
  edit:SetTextInsets(2, 2, 2, 2)
  scroll:SetScrollChild(edit)
  -- (the line typed in view: scrolled down to it, and back up)
  edit:SetScript("OnCursorChanged", function(_, _, cy, _, ch)
    local top, height = scroll:GetVerticalScroll() or 0, scroll:GetHeight() or 0
    local y = -(cy or 0)
    if y < top then
      scroll:SetVerticalScroll(y)
    elseif y + (ch or 0) > top + height then
      scroll:SetVerticalScroll(y + (ch or 0) - height)
    end
  end)
  edit:SetScript("OnEscapePressed", function(self) self:ClearFocus() end)
  -- (a click anywhere in the box: typing there)
  holder:EnableMouse(true)
  holder:SetScript("OnMouseDown", function() edit:SetFocus() end)
  scroll:SetScript("OnMouseDown", function() edit:SetFocus() end)
  holder.scroll, holder.edit = scroll, edit
  return holder
end

local panel
-- What's typed changed: the hint shown while it's empty, the counter.
local function Typed()
  if not panel then return end
  local n = #(panel.box:GetText() or "")
  panel.hint:SetShown(n == 0)
  panel.count:SetText(string.format("%d/%d", n, V.REPORT_LINE))
  if n >= V.REPORT_LINE then panel.count:SetTextColor(1, 0.35, 0.3) else panel.count:SetTextColor(0.6, 0.6, 0.6) end
end
-- What's sent, shown or not (the window grows by the box under it).
function V.ShowSent(on)
  if not panel then return end
  local L = ns.L or setmetatable({}, { __index = function(_, k) return k end })
  panel.sentShown = on and true or false
  panel.sent:SetShown(panel.sentShown)
  panel.sentToggle:SetText(on and L["Hide What's Sent"] or L["Show What's Sent"])
  panel:SetHeight(V.REPORT_H + (on and (V.REPORT_SENT_H + 10) or 0))
  if on then panel.sent.edit:SetText(V.SentText()) end
end
-- What goes with the report: the captured text with the map marks' lines in it (VolunteersMarks.lua's M.WithMarks).
function V.SentText()
  local debug = panel and panel.debug or ""
  local M = ns.ReportMarks
  return M and M.WithMarks(debug) or debug
end
-- The marks changed: the line by Mark the Map ("3 map marks"), and What's Sent when it's shown.
function V.MarksChanged()
  if not panel then return end
  local L = ns.L or setmetatable({}, { __index = function(_, k) return k end })
  local n = ns.ReportMarks and #ns.ReportMarks.marks or 0
  panel.marksLine:SetText(n == 0 and "" or n == 1 and L["1 map mark attached"]
    or string.format(L["%d map marks attached"], n))
  if panel.sentShown then panel.sent.edit:SetText(V.SentText()) end
end
-- A kind picked: its button lit (the gold style's selected look), the others not.
function V.PickKind(kind)
  if not panel then return end
  panel.kind = kind
  for _, b in ipairs(panel.kinds) do
    if b.SetSelected then b:SetSelected(b.kind == kind) end
  end
end
local function Build()
  local L = ns.L or setmetatable({}, { __index = function(_, k) return k end })
  local W, H = V.REPORT_W, V.REPORT_H
  local f = ns.Window("AzerothGPSReportPanel", W, H, L["Report a Problem"], ns.POPUP_OVER_STRATA or V.REPORT_STRATA)
  -- (over every AzerothGPS window, the options lifted over the map too: raised to the front each time it shows)
  f:HookScript("OnShow", function(self) if self.Raise then self:Raise() end end)
  local top = f.top
  local head = f:CreateFontString(nil, "ARTWORK", "GameFontNormal")
  head:SetPoint("TOPLEFT", 16, top - 8)
  head:SetText(L["What kind of problem?"])
  f.kinds = {}
  local cols, gap = 3, 6
  local bw = math.floor((W - 32 - gap * (cols - 1)) / cols)
  for i, k in ipairs(V.REPORT_KINDS) do
    local b = GoldButton(f, V.KindLabel(k), bw, false, "GameFontNormalSmall")
    local col, row = (i - 1) % cols, math.floor((i - 1) / cols)
    b:SetPoint("TOPLEFT", 16 + col * (bw + gap), top - 28 - row * 26)
    b.kind = k
    b:SetScript("OnClick", function(self) V.PickKind(self.kind) end)
    f.kinds[i] = b
  end
  local box = TextBox(f, W - 32, 120)
  box:SetPoint("TOPLEFT", 16, top - 86)
  f.boxFrame, f.box = box, box.edit
  f.box:SetMaxLetters(V.REPORT_LINE)
  local hint = box:CreateFontString(nil, "OVERLAY", "GameFontDisable")
  hint:SetPoint("TOPLEFT", 10, -9)
  hint:SetPoint("RIGHT", -30, 0)
  hint:SetJustifyH("LEFT")
  hint:SetText(L["What happened? Where were you going?"])
  f.hint = hint
  f.box:SetScript("OnTextChanged", function() Typed() end)
  local count = f:CreateFontString(nil, "ARTWORK", "GameFontDisableSmall")
  count:SetPoint("TOPRIGHT", box, "BOTTOMRIGHT", 0, -4)
  f.count = count
  local attached = f:CreateFontString(nil, "ARTWORK", "GameFontHighlightSmall")
  attached:SetPoint("TOPLEFT", box, "BOTTOMLEFT", 0, -4)
  attached:SetPoint("RIGHT", count, "LEFT", -8, 0)
  attached:SetJustifyH("LEFT")
  attached:SetText(L["Your position, route, settings and recent errors are attached."])
  f.attached = attached
  -- (a link more than a button: gold text, no box)
  local toggle = CreateFrame("Button", nil, f)
  toggle:SetSize(160, 16)
  toggle:SetPoint("TOPLEFT", box, "BOTTOMLEFT", 0, -22)
  local tfs = toggle:CreateFontString(nil, "ARTWORK", "GameFontNormalSmall")
  tfs:SetPoint("LEFT")
  tfs:SetJustifyH("LEFT")
  if toggle.SetFontString then toggle:SetFontString(tfs) end
  toggle:SetScript("OnClick", function() V.ShowSent(not panel.sentShown) end)
  toggle:SetScript("OnEnter", function() tfs:SetTextColor(1, 0.88, 0.54) end)
  toggle:SetScript("OnLeave", function() tfs:SetTextColor(1, 0.82, 0) end)
  f.sentToggle = toggle
  -- what's sent, read only: typing there puts it back
  local sent = TextBox(f, W - 32, V.REPORT_SENT_H, GameFontHighlightSmall)
  sent:SetPoint("TOPLEFT", box, "BOTTOMLEFT", 0, -44)
  sent.edit:SetScript("OnTextChanged", function(self, user)
    if user then self:SetText(V.SentText()) end
  end)
  sent:Hide()
  f.sent = sent
  local send = GoldButton(f, L["Report"], 110, true)
  send:SetPoint("BOTTOMRIGHT", -16, 14)
  send:SetScript("OnClick", function()
    if V.AddReport(f.kind or "other", f.box:GetText(), V.SentText()) then
      -- (1.4.8, the audit's C5: a Scanner's report is handed to a Collector, VolunteersComm.lua's V.HandOffReport)
      if not V.On() then
        -- (1.4.10, anyone may report: the result window with its status and a Copy Report box, V.ShowOpenSent)
        local t = V.Store()
        V.ShowOpenSent(t.reports[#t.reports])
      elseif V.Uploads and V.Uploads() then
        ns.Print(L["Report kept: it goes to us with the next upload of your collected data."])
      else
        ns.Print(L["Report kept: it's handed to a Collector near you, who sends it to us."])
      end
    end
    f:Hide()
    if ns.ReportMarks then ns.ReportMarks.Reset() end -- (sent with it: the map clear of them)
  end)
  f.send = send
  -- (1.4.10, Track C item 3: map marks with the report, VolunteersMarks.lua; the window aside while marking, and the
  -- marks gone when it closes otherwise: sent, cancelled, its close button)
  local markBtn = GoldButton(f, L["Mark the Map"], 130, false)
  markBtn:SetPoint("BOTTOMLEFT", 16, 14)
  markBtn:SetScript("OnClick", function() if ns.ReportMarks then ns.ReportMarks.Start() end end)
  f.markBtn = markBtn
  -- (the count on its own line: right of Show What's Sent, under the box's "... are attached"; between Mark the Map and
  -- Cancel it sat under Cancel, Kooki3z 2026-12-08, item 223)
  local marksLine = f:CreateFontString(nil, "ARTWORK", "GameFontHighlightSmall")
  marksLine:SetPoint("TOPRIGHT", box, "BOTTOMRIGHT", 0, -24)
  marksLine:SetJustifyH("RIGHT")
  f.marksLine = marksLine
  f:HookScript("OnHide", function()
    local M = ns.ReportMarks
    if M and not M.on then M.Reset() end
  end)
  local cancel = GoldButton(f, L["Cancel"], 110, false)
  cancel:SetPoint("RIGHT", send, "LEFT", -8, 0)
  cancel:SetScript("OnClick", function()
    f:Hide()
    if ns.ReportMarks then ns.ReportMarks.Reset() end
  end)
  f.cancel = cancel
  return f
end
-- A report from a player who isn't a volunteer, sent (1.4.10, Kooki3z 2026-12-08: Report a Problem for everyone): a
-- small window with where it is ("Sending to a volunteer...", then "Sent to a volunteer." or "Saved, will send when a
-- volunteer is online.") and the report in a box to copy, with the feedback site's address, for sending it by hand.
V.FEEDBACK_URL = "https://azerothgps.com/feedback/#report"
V.OPEN_SENT_W, V.OPEN_SENT_H = 440, 300
local openSent
function V.OpenReportText(r)
  if type(r) ~= "table" then return "" end
  local nl = string.char(10)
  return V.FEEDBACK_URL .. nl .. nl .. tostring(r.kind or "other") .. (r.text and (": " .. r.text) or "") .. nl .. nl
    .. tostring(r.debug or "")
end
function V.OpenStatusText()
  local L = ns.L or setmetatable({}, { __index = function(_, k) return k end })
  local st = V.OpenStatus and V.OpenStatus() or "saved"
  return st == "sent" and L["Sent to a volunteer."] or st == "trying" and L["Sending to a volunteer..."]
    or L["Saved, will send when a volunteer is online."]
end
function V.OpenSentRefresh()
  if openSent and openSent:IsShown() then openSent.status:SetText(V.OpenStatusText()) end
end
function V.ShowOpenSent(r)
  local L = ns.L or setmetatable({}, { __index = function(_, k) return k end })
  if not openSent then
    local W, H = V.OPEN_SENT_W, V.OPEN_SENT_H
    local f = ns.Window("AzerothGPSReportSent", W, H, L["Report a Problem"], ns.POPUP_OVER_STRATA or V.REPORT_STRATA)
    f:HookScript("OnShow", function(self) if self.Raise then self:Raise() end end)
    local status = f:CreateFontString(nil, "ARTWORK", "GameFontNormal")
    status:SetPoint("TOPLEFT", 16, f.top - 8)
    status:SetPoint("RIGHT", -16, 0)
    status:SetJustifyH("LEFT")
    f.status = status
    local how = f:CreateFontString(nil, "ARTWORK", "GameFontHighlightSmall")
    how:SetPoint("TOPLEFT", status, "BOTTOMLEFT", 0, -6)
    how:SetPoint("RIGHT", -16, 0)
    how:SetJustifyH("LEFT")
    how:SetText(L["You can also send it yourself: copy the report (Ctrl+C) and paste it on our feedback page:"] .. " "
      .. V.FEEDBACK_URL)
    f.how = how
    local box = TextBox(f, W - 32, H - 140, GameFontHighlightSmall)
    box:SetPoint("TOPLEFT", how, "BOTTOMLEFT", 0, -8)
    box.edit:SetScript("OnTextChanged", function(self, user) if user then self:SetText(f.text or "") end end)
    f.copy = box
    local copyBtn = GoldButton(f, L["Copy Report"], 130, false)
    copyBtn:SetPoint("BOTTOMLEFT", 16, 14)
    copyBtn:SetScript("OnClick", function()
      box.edit:SetFocus()
      box.edit:HighlightText()
    end)
    f.copyBtn = copyBtn
    local close = GoldButton(f, L["Close"], 110, true)
    close:SetPoint("BOTTOMRIGHT", -16, 14)
    close:SetScript("OnClick", function() f:Hide() end)
    f.close = close
    openSent = f
    V.openSent = f
  end
  openSent.text = V.OpenReportText(r)
  openSent.copy.edit:SetText(openSent.text)
  openSent:Show()
  V.OpenSentRefresh()
  return openSent
end
function V.OpenReport()
  if ns.ReportMarks then ns.ReportMarks.Reset() end -- (a report afresh: no marks from before)
  local debug = select(2, pcall(V.Capture))
  if type(debug) ~= "string" then debug = "AzerothGPS problem report\n(capture failed: " .. tostring(debug) .. ")" end
  panel = panel or Build()
  V.panel = panel
  panel.debug = debug
  V.PickKind(nil)
  panel.box:SetText("")
  panel.sent.edit:SetText(debug)
  V.ShowSent(false)
  Typed()
  panel:Show()
  if panel.Raise then panel:Raise() end
  -- (a controller: the text typed on the on-screen keyboard, open at once (Kooki3z: "the description uses the pop-up
  -- keyboard (auto-open)"); the kind stays Other unless picked with the mouse)
  local K, P = ns.PadKeys, ns.Pad
  if K and P and P.used and V.KeysTarget() and K.Open then pcall(K.Open) end
  return true
end

-- The report window's text box as the controller's on-screen keyboard's target (PadKeys.lua's Pad* functions, as
-- Options' search box is: PadOptions.lua's PO.KeysTarget): the keys type into it; B deletes; X closes the keyboard.
function V.KeysTarget()
  if V.keysTarget then return V.keysTarget end
  if not panel then return nil end
  local K = ns.PadKeys
  local box = panel.box
  local t = CreateFrame("Frame", nil, panel)
  t:SetAllPoints(panel.boxFrame)
  t.box = box
  local function OnIt() return K and K.open and K.frame and K.frame.target == t or false end
  function t.PadWanted() return panel:IsShown() and true or false end
  function t.PadBound() return false end
  function t.PadCount() return 0 end
  function t.PadArrow() return false end
  function t.PadHighlight() end
  function t.PadPick() end
  function t.PadEnterList() end
  function t.PadClose() if K then K.Close() end end
  function t.PadSetText(text)
    box:SetText(tostring(text or ""):sub(1, V.REPORT_LINE))
    if box.SetCursorPosition then box:SetCursorPosition(#box:GetText()) end
    Typed()
  end
  -- (the keyboard closed: the D-pad's left and right go along the window's buttons, A presses one; 1.4.10, Mark the
  -- Map for a controller)
  function t.PadButtons()
    local out = {}
    for _, b in ipairs(panel.kinds) do out[#out + 1] = b end
    out[#out + 1] = panel.markBtn
    out[#out + 1] = panel.cancel
    out[#out + 1] = panel.send
    return out
  end
  function t.PadPlaceKeys(kb)
    kb:SetPoint("TOP", panel, "BOTTOM", 0, -6)
    if kb.SetFrameLevel and panel.GetFrameLevel then kb:SetFrameLevel((panel:GetFrameLevel() or 1) + 50) end
  end
  function t.PadPlaceLegend(lg) lg:SetPoint("BOTTOM", panel, "TOP", 0, 6) end
  function t.PadLegend()
    local P = ns.Pad
    local function I(key) return P and (P.KeyIcon(key) or P.KeyLabel(key)) or key end
    if OnIt() then
      local L = ns.L or setmetatable({}, { __index = function(_, k) return k end })
      return string.format(L["%s: Move   %s: Type   %s: Close Keyboard   %s: Delete"], I("DPAD"), I("PAD1"), I("PAD3"),
        I("PAD2"))
    end
    return ""
  end
  V.keysTarget = t
  return t
end
