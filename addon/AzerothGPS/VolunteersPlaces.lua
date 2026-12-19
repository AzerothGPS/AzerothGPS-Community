-- Data volunteers, the places (1.4.6; Kooki3z 2026-12-02: "we need to expand this to cooking fires, anvils, moonwells"
-- and "Portals, bosses, rare spawns, etc"). Passive as the NPCs are (Volunteers.lua): only what the player's own client
-- shows them, nothing clicked, targeted or used by the addon, never a secret value, never a player, chat or anything of
-- the player's own. While a Scanner or Collector only; packed and handed on as VolunteersComm.lua's typed records.
--
-- Objects (`objects`, type "o"): a world object the player hovers (the game's tooltip over the world: its name, its
-- id when the tooltip gives its GUID) whose name is a kind we want (V.ObjectKind: crafting stations by the shipped
-- stations' names, Data/CraftStations.lua, item 178, else by words; mailboxes, meeting stones, portals, moonwells,
-- braziers; WoW Forever's barber chairs, guild vaults and libraries, 1.4.6, Kooki3z 2026-12-03: "find libraries too"),
-- placed at the player's spot with a rough ring (OBJECT_PREC.hover: the object can be that far); one used (a mailbox
-- opened, MAIL_SHOW) or a crafting window's tool requirement met ("Requires Anvil": the station within reach,
-- TRADE_SKILL_SHOW) is placed at interact range (OBJECT_PREC.used). Herbs, ore, chests: never (player finds). A camp's
-- stations never (WoW Forever's Camping: an anvil, a fermenter, a campfire a player sets down and leaves; V.PLACED_*).
--
-- NPCs worth their own line (`notable`, type "u"), beside their NPC records: rares and rare elites (every sighting's
-- spot, height and time: their spawn points and paths), bosses (a world boss, a skull level, a boss frame's unit; a
-- kill from ENCOUNTER_END / BOSS_KILL: just that it's there, at the player's spot), elites out in the world (an elite
-- area's reach), flight masters (their taxi node), spirit healers, innkeepers, guards (1.4.16: whether they'd flag a
-- player of the other faction for PvP, in `ex`: V.GuardEx); librarians (kind "library": WoW
-- Forever's library books are turned in to them, beside the game's own Library spell focus, an object nobody sees) and
-- barbers.
--
-- Links (`links`, type "l"): where a portal took the player (a portal's tooltip seen just before, near the spot left)
-- or an instance's door (in or out, not the dungeon finder's; kind "raid" a raid's, else "instance"): from-spot to
-- to-spot, continent, map and height on both ends. Never a hearthstone or the player's own teleport (a teleport of theirs cast just before), a summon, a flight, a
-- death's or a ghost's jump.
-- (1.4.13, Kooki3z 2026-12-14: "i just went into the drowned city instance myself and reloaded, make sure that was
-- tracked": it wasn't. Two ways the client's own readings lost a door, each a test in test_drowned_city_door_1413.py:
-- any spell of the player's cast within SELF_CAST_S of the door (a druid's Aquatic Form or a heal on the way in) was
-- read as their own teleport; and a look between maps, the spot gone and not yet in the dungeon, forgot the last spot
-- outside. Now only a teleport cast counts (V.TeleportCast), and a look with no spot keeps the last one. A door into
-- any map of its own counts too (one whose spot the game hides, or another map than the continents'), never a boat's,
-- a zeppelin's or a skycutter's crossing between the continents, nor a battleground's queue.)
local _, ns = ...
local V = ns.Volunteers
if not V then return end

V.OBJECT_PREC = { used = 10, hover = 60 }
V.HOVER_THROTTLE = 5 -- (seconds between looks at the same object name)
V.LINK_JUMP_YD = 150 -- (a jump this far between two looks a second apart: a teleport)
V.LINK_GAP = 90 -- (seconds a loading screen may take between them)
V.LINK_HOVER_S = 30 -- (a portal's tooltip seen this long before at most)
V.LINK_HOVER_YD = 40 -- (and the player this near where they saw it)
V.SELF_CAST_S = 15 -- (a teleport of the player's own cast this long before: their own, not the portal's or the door's)
V.SUMMON_S = 120
-- The maps players cross between on boats, zeppelins and skycutters (the continents, Zephras Isle, the skycutters' own):
-- a jump from one to another of these is never a door
V.OPEN_MAPS = { [0] = true, [1] = true, [530] = true, [571] = true, [2991] = true, [3217] = true, [3218] = true }
-- Instances reached by a queue, never a door (GetInstanceInfo's type)
V.QUEUE_TYPES = { pvp = true, arena = true }

local function Safe(fn, ...)
  if type(fn) ~= "function" then return nil end
  local ok, a, b = pcall(fn, ...)
  if not ok or (ns.IsSecret and (ns.IsSecret(a) or ns.IsSecret(b))) then return nil end
  return a, b
end
local function InCombat()
  return (InCombatLockdown and InCombatLockdown()) or (UnitAffectingCombat and UnitAffectingCombat("player")) or false
end
local function Now() return time and time() or 0 end
local function Str(v) return type(v) == "string" and v ~= "" and not (ns.IsSecret and ns.IsSecret(v)) and v or nil end

-- Where the player really is (never a simulated player): { x, y, cont, z, map, sub, inst, itype }; x and y nil in an
-- instance whose spot the game hides (cont: the instance's id then; a map of its own whose spot the game hides is one
-- too). nil when unknown (between maps: no spot, still on a continent).
function V.Where()
  local x, y, cont = ns.Geo.RealPlayerWorld()
  local inInst, itype = Safe(IsInInstance)
  local inst = inInst and true or false
  if not x then
    if not GetInstanceInfo then return nil end
    local ok, _, ty, _, _, _, _, _, iid = pcall(GetInstanceInfo)
    cont = ok and tonumber(iid) or nil
    if not cont or (not inst and V.OPEN_MAPS[cont]) then return nil end
    inst, itype = true, inInst and itype or Str(ty)
  end
  local indoors = ns.Nav and ns.Nav.Indoors and Safe(ns.Nav.Indoors)
  local z, zsrc
  if x then z, zsrc = V.HeightHere(cont, x, y, indoors) end -- (AzerothGPS's own floor, never UnitPosition's 0)
  local zone, sub0, map = V.ZoneNow()
  local sub = sub0 or zone
  return { x = x, y = y, cont = cont, z = z, zsrc = zsrc, map = map, sub = sub, inst = inst,
    itype = inst and Str(itype) or nil }
end

-- The kind an object's name is, or nil (not one we want). The shipped crafting stations' names first (anvil, forge,
-- cooking fire, moonwell), then words on any client in English.
V.OBJECT_WORDS = {
  { "mailbox", "mailbox" }, { "meeting stone", "stone" }, { "summoning stone", "stone" }, { "moon ?well", "moonwell" },
  { "barber", "barber" }, { "guild vault", "guildvault" }, { "^the library$", "library" }, { "^library$", "library" },
  { "anvil", "anvil" }, { "%f[%a]forge%f[%A]", "forge" }, { "portal", "portal" }, { "teleporter", "portal" },
  { "translocat", "portal" }, { "brazier", "brazier" }, { "cooking", "fire" }, { "campfire", "fire" },
  { "bonfire", "fire" }, { "%f[%a]fire%f[%A]", "fire" },
}
V.STATION_KINDS = { a = "anvil", f = "forge", c = "fire", m = "moonwell" }
local stationKinds -- [lowered name] = kind (Data/CraftStations.lua's, read the first time)
function V.ObjectKind(name)
  name = Str(name)
  if not name then return nil end
  local low = name:lower()
  if not stationKinds then
    stationKinds = {}
    local names = ns.CraftStationNames or {}
    for _, packed in pairs(ns.CraftStations or {}) do
      for k, i in tostring(packed):gmatch("([afcm]),(%d+),") do
        local n = names[tonumber(i)]
        if n and n ~= "" and not stationKinds[n:lower()] then stationKinds[n:lower()] = V.STATION_KINDS[k] end
      end
    end
  end
  if stationKinds[low] then return stationKinds[low] end
  for _, w in ipairs(V.OBJECT_WORDS) do
    if low:find(w[1]) then return w[2] end
  end
  return nil
end
V.OBJECT_NAMES = { mailbox = "Mailbox", stone = "Meeting Stone", moonwell = "Moonwell", anvil = "Anvil",
  forge = "Forge", portal = "Portal", brazier = "Brazier", fire = "Cooking Fire", barber = "Barbershop Chair",
  guildvault = "Guild Vault", library = "Library" }

-- A camp's objects (WoW Forever's Camping, 1.4.6): set down by a player's spell (the client's SpellEffect, summoning
-- these objects; most need the Camping Fire spell focus) and gone when they leave, so never a place: by the id the
-- tooltip's GUID gives, else by the name of a campfire a player lights. Keep in step with app/azerothgps/volunteers.py.
V.PLACED_OBJECTS = {
  [29784] = true, [31511] = true, [469888] = true, [528996] = true, [529148] = true, [529161] = true, [573022] = true,
  [573385] = true, [612073] = true, [612082] = true, [612087] = true, [612088] = true, [612090] = true, [612091] = true,
  [612092] = true, [612110] = true, [612120] = true, [612122] = true, [612123] = true, [612125] = true, [612130] = true,
  [612132] = true, [612134] = true, [612136] = true, [612139] = true, [612140] = true, [612142] = true, [612143] = true,
  [612145] = true, [612275] = true, [612350] = true, [612351] = true, [630660] = true, [630674] = true, [650136] = true,
  [650137] = true, [651948] = true, [651950] = true, [651952] = true, [651953] = true, [651954] = true, [651955] = true,
  [651956] = true, [654285] = true, [665365] = true, [706458] = true, [706992] = true, [706993] = true, [706994] = true,
}
V.PLACED_NAMES = { ["basic campfire"] = true, ["bright campfire"] = true, ["journeyman campfire"] = true,
  ["expert campfire"] = true }
-- The spells that set a camp's objects down (the player's own: a crafting window opened beside their camp meets its
-- tools with the camp's, never a place's; within CAMP_YD of where they cast it, CAMP_S after).
V.CAMP_SPELLS = {
  [818] = true, [7359] = true, [25085] = true, [465945] = true, [1302502] = true, [1303543] = true, [1307172] = true,
  [1307174] = true, [1307175] = true, [1307176] = true, [1307223] = true, [1307226] = true, [1307227] = true,
  [1307229] = true, [1307230] = true, [1307234] = true, [1307237] = true, [1307239] = true, [1307240] = true,
  [1307242] = true, [1307243] = true, [1307244] = true, [1307245] = true, [1307246] = true, [1307247] = true,
  [1307248] = true, [1307251] = true, [1307252] = true, [1307254] = true, [1307255] = true, [1307257] = true,
  [1307259] = true, [1307261] = true, [1307264] = true, [1307265] = true, [1307386] = true, [1307391] = true,
  [1307392] = true, [1307393] = true, [1307395] = true, [1307396] = true, [1307397] = true,
}
V.CAMP_S, V.CAMP_YD = 3600, 60
V.camp = nil -- ({ at, x, y, cont }: the player's own camp, the last set down)
-- Whether an object hovered (its name, its id when known) is a camp's.
function V.Placed(name, oid)
  if oid and V.PLACED_OBJECTS[oid] then return true end
  return type(name) == "string" and V.PLACED_NAMES[name:lower()] or false
end
-- Whether the player is beside their own camp now.
function V.AtOwnCamp()
  local c = V.camp
  if not c or GetTime() - c.at > V.CAMP_S then return false end
  local x, y, cont = ns.Geo.RealPlayerWorld()
  if not (x and c.x) or cont ~= c.cont then return false end
  return math.sqrt((x - c.x) ^ 2 + (y - c.y) ^ 2) <= V.CAMP_YD
end

-- An object of `kind` (its `name`, `prec` yards at most from the player, its game object id when known) noted at the
-- player's spot. The record, or nil.
function V.NoteObject(kind, name, prec, oid)
  if not V.On() or InCombat() or type(kind) ~= "string" then return nil end
  local w = V.Where()
  if not w then return nil end
  local stamp = Now()
  return V.MergeTyped({ t = "o", kind = kind, oid = oid, cont = w.cont, x = w.x, y = w.y, z = w.z,
    prec = prec or V.OBJECT_PREC.used, map = w.map, first = stamp, last = stamp, n = 1,
    name = Str(name) or V.OBJECT_NAMES[kind] or kind, sub = w.sub })
end

-- A game object's id in its GUID ("GameObject-0-<server>-<instance>-<zone>-<id>-<spawn>"), or nil.
function V.ObjectId(guid)
  if type(guid) ~= "string" or (ns.IsSecret and ns.IsSecret(guid)) then return nil end
  local kind, _, _, _, _, id = strsplit("-", guid)
  if kind ~= "GameObject" then return nil end
  return tonumber(id)
end

-- The game's tooltip shown over the world (not a unit, an item, a spell, a frame's): an object of a kind we want is
-- noted; a portal's is remembered for the link it may lead to.
local lastHover = {}
V.lastPortal = nil
function V.OnTooltip(tip)
  if not V.On() or InCombat() or not tip then return false end
  if tip.GetUnit and tip:GetUnit() then return false end
  if (tip.GetItem and tip:GetItem()) or (tip.GetSpell and tip:GetSpell()) then return false end
  local owner = tip.GetOwner and tip:GetOwner()
  if owner and owner ~= UIParent and owner ~= WorldFrame then return false end
  local focus = GetMouseFoci and (GetMouseFoci() or {})[1] or (GetMouseFocus and GetMouseFocus())
  if focus and focus ~= WorldFrame then return false end
  local fs = tip.GetName and _G[tip:GetName() .. "TextLeft1"]
  local text = fs and Str(fs:GetText())
  if not text then return false end
  text = strtrim((text:gsub("|c%x%x%x%x%x%x%x%x", ""):gsub("|r", ""):gsub("|T.-|t", "")))
  local kind = V.ObjectKind(text)
  if not kind then return false end
  local oid
  if tip.GetTooltipData then
    local ok, d = pcall(tip.GetTooltipData, tip)
    oid = ok and type(d) == "table" and V.ObjectId(d.guid) or nil
  end
  if V.Placed(text, oid) then return false end -- (a camp's: never a place)
  local now = GetTime()
  if kind == "portal" then
    local x, y, cont = ns.Geo.RealPlayerWorld()
    V.lastPortal = { name = text, at = now, x = x, y = y, cont = cont }
  end
  if lastHover[text] and now - lastHover[text] < V.HOVER_THROTTLE then return false end
  lastHover[text] = now
  return V.NoteObject(kind, text, V.OBJECT_PREC.hover, oid) ~= nil
end

-- A crafting window the player opened: a tool its recipes need that's met ("Requires Anvil" in white) is within reach.
-- The kinds met, noted (at most one each).
function V.NoteCraftTools()
  if not V.On() or InCombat() or V.AtOwnCamp() then return 0 end -- (beside their camp: its stations, not a place's)
  local met = {}
  local TS = C_TradeSkillUI
  if TS and TS.GetAllRecipeIDs and TS.GetRecipeRequirements then
    local ok, ids = pcall(TS.GetAllRecipeIDs)
    for i, id in ipairs(ok and type(ids) == "table" and ids or {}) do
      if i > 400 then break end
      local ok2, reqs = pcall(TS.GetRecipeRequirements, id)
      for _, r in ipairs(ok2 and type(reqs) == "table" and reqs or {}) do
        if r.met and Str(r.name) then met[r.name] = true end
      end
    end
  elseif GetNumTradeSkills and GetTradeSkillTools then
    for i = 1, math.min(Safe(GetNumTradeSkills) or 0, 400) do
      local ok, tools = pcall(function() return { GetTradeSkillTools(i) } end)
      for j = 1, ok and #tools or 0, 2 do
        if Str(tools[j]) and tools[j + 1] then met[tools[j]] = true end
      end
    end
  end
  local done, n = {}, 0
  for name in pairs(met) do
    local kind = V.ObjectKind(name)
    if (kind == "anvil" or kind == "forge" or kind == "fire" or kind == "moonwell") and not done[kind] then
      done[kind] = true
      if V.NoteObject(kind, name, V.OBJECT_PREC.used) then n = n + 1 end
    end
  end
  return n
end

-- NPCs worth their own line ------------------------------------------------------------------------------------------
-- (English names and title lines; the other kinds come by classification or the windows and events)
V.NPC_WORDS = { { "<innkeeper>", "inn" }, { "flight master", "flight" }, { "wind rider master", "flight" },
  { "gryphon master", "flight" }, { "hippogryph master", "flight" }, { "bat handler", "flight" },
  { "^spirit healer$", "spirit" }, { "guard", "guard" }, { "guardian", "guard" }, { "sentinel", "guard" },
  { "grunt", "guard" }, { "deathguard", "guard" }, { "peacekeeper", "guard" } }
-- (by their title, friendly or neutral ones: a librarian, where WoW Forever's library books are turned in; a barber)
V.NPC_TITLE_KINDS = { { "librarian", "library" }, { "barber", "barber" } }
-- (and by id: the library books' librarians, Owen Thadd in Undercity and Garion Wendell in Stormwind, whatever title)
V.NPC_ID_KINDS = { [211022] = "library", [211033] = "library" }
-- A guard's line says whether it would flag a player of the other faction for PvP (1.4.16, Kooki3z 2026-12-18: guard
-- importing "should only be for NPCs that would flag players of the opposing faction for PvP"), in its `ex`: GUARD_EX.a
-- or .h, PvP flagged (UnitIsPVP) and of the Alliance or the Horde (UnitFactionGroup); .none, not flagged or of neither
-- (a monster's "guardian", a goblin town's); nil when the client didn't say (a hidden value). The review ships only the
-- first two's places (volunteer_guards.py). Asked only of an NPC with a guard's name, once per look (V.Note's throttle).
V.GUARD_EX = { a = 1, h = 2, none = 3 }
function V.IsGuardName(name)
  local low = tostring(name or ""):lower()
  for _, w in ipairs(V.NPC_WORDS) do
    if w[2] == "guard" and low:find(w[1]) then return true end
  end
  return false
end
function V.GuardEx(unit)
  if type(UnitIsPVP) ~= "function" then return nil end
  local ok, pvp = pcall(UnitIsPVP, unit)
  if not ok or (ns.IsSecret and ns.IsSecret(pvp)) then return nil end
  local f = V.Faction and V.Faction(unit)
  if pvp and (f == "a" or f == "h") then return V.GUARD_EX[f] end
  if f == nil and pvp then return nil end -- (its faction hidden: not known)
  return V.GUARD_EX.none
end
-- The kind a looked-at NPC is (its classification, level, name and title), or nil. `pvpGuard`: a guard that would flag
-- the other faction (V.GuardEx's a or h): one hostile to the player too (the other faction's guards, 1.4.16).
function V.NotableKind(cls, level, name, title, react, inst, pvpGuard)
  if cls == "worldboss" or level == -1 then return "boss" end
  if cls == "rare" or cls == "rareelite" then return cls end
  local low, tl = tostring(name or ""):lower(), tostring(title or ""):lower()
  if (react or 0) >= 4 then
    for _, w in ipairs(V.NPC_TITLE_KINDS) do
      if tl:find(w[1], 1, true) then return w[2] end
    end
  end
  for _, w in ipairs(V.NPC_WORDS) do
    if (w[2] == "inn" or w[2] == "flight") and tl:find(w[1]) then return w[2] end
    if w[2] == "spirit" and low:find(w[1]) then return w[2] end
    if w[2] == "guard" and low:find(w[1]) and ((react or 0) >= 4 or pvpGuard) then return w[2] end
  end
  if cls == "elite" and not inst and react and react <= 4 then return "elite" end
  return nil
end
-- An NPC of `kind` noted at the player's spot (`ex`: a flight master's taxi node). The record, or nil.
function V.NoteKind(kind, id, name, level, prec, cls, ex)
  if not V.On() or type(id) ~= "number" or not Str(name) then return nil end
  local w = V.Where()
  if not w then return nil end
  local stamp = Now()
  return V.MergeTyped({ t = "u", kind = kind, id = id, cont = w.cont, x = w.x, y = w.y, z = w.z, prec = prec or 40,
    map = w.map, level = type(level) == "number" and level or nil, cls = Str(cls), ex = ex, first = stamp,
    last = stamp, n = 1, name = name, sub = w.sub })
end
-- (Volunteers.lua's V.Note, each NPC noted: its own line too when it's one of these)
function V.NoteNotable(unit, id, name, level, prec)
  local cls = Safe(UnitClassification, unit)
  local title = V.TitleOf and V.TitleOf(unit)
  local react = Safe(UnitReaction, unit, "player")
  local inst = (IsInInstance and Safe(IsInInstance)) and true or false
  local guardEx = V.IsGuardName(name) and V.GuardEx(unit) or nil
  local kind = V.NotableKind(cls, level, name, title, react, inst,
    guardEx == V.GUARD_EX.a or guardEx == V.GUARD_EX.h)
  if not kind and (react or 0) >= 4 then kind = V.NPC_ID_KINDS[id] end
  if not kind then return nil end
  return V.NoteKind(kind, id, name, level, prec, cls, kind == "guard" and guardEx or nil)
end
-- An NPC the player is talking to (a window's "npc"), of `kind`.
function V.NoteTalking(kind, ex)
  if not V.On() or InCombat() then return nil end
  local id = V.NpcId(Safe(UnitGUID, "npc"))
  if not id then return nil end
  return V.NoteKind(kind, id, Safe(UnitName, "npc"), Safe(UnitLevel, "npc"), V.PRECISION.interact,
    Safe(UnitClassification, "npc"), ex)
end
-- The flight master's node (the taxi map open: the node the player is at).
function V.TaxiNodeHere()
  local TM = C_TaxiMap
  local map = C_Map and C_Map.GetBestMapForUnit and Safe(C_Map.GetBestMapForUnit, "player")
  local ok, nodes = pcall(TM and TM.GetAllTaxiNodes, map)
  for _, nd in ipairs(ok and type(nodes) == "table" and nodes or {}) do
    if nd.state == 0 then return nd.nodeID end
  end
  return nil
end
-- A boss on a boss frame (the encounter started; values the game hides are skipped).
function V.NoteBossFrames()
  if not V.On() then return 0 end
  local n = 0
  for i = 1, 5 do
    local unit = "boss" .. i
    if UnitExists and Safe(UnitExists, unit) then
      local id = V.NpcId(Safe(UnitGUID, unit))
      if id and V.NoteKind("boss", id, Safe(UnitName, unit), Safe(UnitLevel, unit), 60, (Safe(UnitClassification, unit)))
      then n = n + 1 end
    end
  end
  return n
end
-- A boss killed (ENCOUNTER_END success, BOSS_KILL): the encounter's id and name at the player's spot; nothing else.
function V.NoteKill(encounterID, name)
  if type(encounterID) ~= "number" or (ns.IsSecret and ns.IsSecret(encounterID)) then return nil end
  return V.NoteKind("kill", encounterID, name, nil, 60, "boss")
end

-- Links --------------------------------------------------------------------------------------------------------------
V.lastSpot = nil -- (the last look's V.Where, with `at` and whether it was away: taxi, dead, a ghost)
V.selfCastAt, V.summonAt = -math.huge, -math.huge
local function Away()
  return (UnitOnTaxi and UnitOnTaxi("player")) or (UnitIsDeadOrGhost and UnitIsDeadOrGhost("player"))
    or (UnitInVehicle and UnitInVehicle("player")) or false
end
local function LFG()
  return (IsPartyLFG and Safe(IsPartyLFG)) or (IsInLFGDungeon and Safe(IsInLFGDungeon)) or false
end
local function Dist(ax, ay, bx, by)
  if not (ax and ay and bx and by) then return math.huge end
  return math.sqrt((ax - bx) ^ 2 + (ay - by) ^ 2)
end
-- The instance's name, or a map's of its own (a door's link): the name the game gives it.
local function InstanceName()
  local ok, name = pcall(GetInstanceInfo)
  return ok and Str(name) or nil
end
-- Whether spot `w` is through a door: in an instance, or on a map of its own (not a continent's).
local function Behind(w) return w.inst or not V.OPEN_MAPS[w.cont] end
-- Each second while a volunteer: where the player is now against a second ago. A link when they jumped (another
-- continent or instance, or LINK_JUMP_YD and more) through a portal or a door (an instance's, a map's of its own).
-- A look with no spot (between maps, the loading screen's) keeps the last one. The link noted, or nil.
function V.LinkSample(now)
  if not V.On() then
    V.lastSpot = nil
    return nil
  end
  now = now or GetTime()
  local w = V.Where()
  local prev = V.lastSpot
  if not w then
    if prev and now - prev.at > V.LINK_GAP then V.lastSpot = nil end
    return nil
  end
  local away = Away()
  w.at, w.away, w.lfg = now, away, LFG()
  w.iname = Behind(w) and InstanceName() or nil
  V.lastSpot = w
  if not prev or away or prev.away or now - prev.at > V.LINK_GAP then return nil end
  local door = Behind(w) ~= Behind(prev) or (w.cont ~= prev.cont and Behind(w) and Behind(prev))
  local jumped = door or w.cont ~= prev.cont or Dist(w.x, w.y, prev.x, prev.y) >= V.LINK_JUMP_YD
  if not jumped then return nil end
  if now - V.selfCastAt <= V.SELF_CAST_S or now - V.summonAt <= V.SUMMON_S then return nil end
  local kind, name
  local p = V.lastPortal
  if p and now - p.at <= V.LINK_HOVER_S and (p.cont == prev.cont or p.cont == nil)
    and (not (p.x and prev.x) or Dist(p.x, p.y, prev.x, prev.y) <= V.LINK_HOVER_YD) then
    kind, name = "portal", p.name
  elseif door and not w.lfg and not prev.lfg and not V.QUEUE_TYPES[w.itype or ""]
    and not V.QUEUE_TYPES[prev.itype or ""] then
    local side = Behind(w) and w or prev -- (the door's far side: a raid's door kind "raid", 1.4.13)
    kind, name = side.itype == "raid" and "raid" or "instance", side.iname
  else
    return nil
  end
  V.lastPortal = nil
  local stamp = Now()
  return V.MergeTyped({ t = "l", kind = kind, c1 = prev.cont, x1 = prev.x, y1 = prev.y, z1 = prev.z, m1 = prev.map,
    c2 = w.cont, x2 = w.x, y2 = w.y, z2 = w.z, m2 = w.map, first = stamp, last = stamp, n = 1, name = name })
end
-- A spell the player cast: a teleport of their own (the hearthstone's, a mage's, a shaman's Astral Recall: by id, by
-- its long cast, by its name) makes the next jump theirs, not a portal's or a door's. Their other spells never: a
-- druid's Aquatic Form or a heal on the way through a door is no teleport (1.4.13: the Drowned City's door lost so).
V.HEARTH_SPELLS = { [8690] = true, [556] = true, [3561] = true, [3562] = true, [3563] = true, [3565] = true,
  [3566] = true, [3567] = true, [18960] = true }
V.TELEPORT_CAST_MS = 5000 -- (a cast this long or longer: a hearthstone's, a teleport's 10 s; a mount's 1.5 to 3)
V.TELEPORT_WORDS = { "teleport", "portal", "hearth", "recall", "translocat", "return to" }
function V.TeleportCast(spellID)
  if V.HEARTH_SPELLS[spellID] then return true end
  local name, ms
  local info = C_Spell and C_Spell.GetSpellInfo and Safe(C_Spell.GetSpellInfo, spellID)
  if type(info) == "table" then
    name, ms = info.name, info.castTime
  elseif GetSpellInfo then
    local ok, n, _, _, cast = pcall(GetSpellInfo, spellID)
    if ok then name, ms = n, cast end
  end
  if type(ms) == "number" and not (ns.IsSecret and ns.IsSecret(ms)) and ms >= V.TELEPORT_CAST_MS then return true end
  local low = Str(name) and name:lower()
  for _, w in ipairs(low and V.TELEPORT_WORDS or {}) do
    if low:find(w, 1, true) then return true end
  end
  return false
end
function V.OnCast(spellID)
  if type(spellID) ~= "number" or (ns.IsSecret and ns.IsSecret(spellID)) then return end
  if V.CAMP_SPELLS[spellID] then -- (their camp set down here: its stations aren't places)
    local x, y, cont = ns.Geo.RealPlayerWorld()
    V.camp = { at = GetTime(), x = x, y = y, cont = cont }
    return
  end
  if V.TeleportCast(spellID) then V.selfCastAt = GetTime() end
end

-- Caves' ways in (`caveways`, type "e"; 1.4.16, Kooki3z 2026-12-17, after Riverglades' Twilight camp over a cave
-- (48.0, 49.2) drew the cave under him: "we need to track for new cave entrances"). The game says when the player goes
-- indoors or out (IsIndoors, Nav.Indoors; the minimap's zoom swaps then, MINIMAP_UPDATE_ZOOM, and ZONE_CHANGED*): at
-- that moment they're at an opening. Noted (V.CaveWaySample) on the open maps only, never in an instance, a capital
-- (P.CapitalGridAt) or a building (Data/Buildings.lua's cells, P.BuildingAt, CAVE_EDGE_YD round), and only where no
-- way in is known within CAVE_KNOWN_YD (Data/Caves.lua's, the volunteers' shipped ones too: V.CaveWayKnown): `kind`
-- "in" or "out", the spot, the map, the subzone, `dir` the way they went (degrees, 0 north, counter-clockwise as
-- GetPlayerFacing: from the last second's spot, else their facing), `at` "cave" over a known cave's cells (its grid
-- within CAVE_EDGE_YD, `ck` the number of its key, "cave<ck>") or "open" (no cave known there: one the data lacks).
-- One per kind and CAVE_CELL_YD cell, counted. `agps volunteers review` ships a spot two players (or Kooki3z) agree on
-- as one more way in (volunteer_caves.py). Events and the second's look already made; nothing per frame.
V.CAVE_KNOWN_YD = 25 -- (a known way in this near: nothing noted)
V.CAVE_EDGE_YD = 6 -- (a cave's cells or a building's this near the spot count)
V.CAVE_CELL_YD = 10 -- (one record per kind and cell this size)
V.CAVE_REPEAT_S = 10 -- (a flicker at the same opening: once in this long)
V.caveWas, V.caveXY, V.caveLast = nil, nil, nil
-- Whether a way into a cave is known within `yd` of (x, y) on continent `cont`.
function V.CaveWayKnown(cont, x, y, yd)
  local r2 = yd * yd
  for _, c in ipairs(ns.Caves and ns.Caves[cont] or {}) do
    local w = c[5]
    for k = 1, type(w) == "table" and #w - 1 or 0, 2 do
      local dx, dy = w[k] - x, w[k + 1] - y
      if dx * dx + dy * dy <= r2 then return true end
    end
  end
  for _, e in ipairs(ns.CaveWaysFound and ns.CaveWaysFound[cont] or {}) do
    local dx, dy = e[1] - x, e[2] - y
    if dx * dx + dy * dy <= r2 then return true end
  end
  return false
end
local caveKeys = {} -- [cont] = { [its grid] = the number of its key }
local function CaveNumber(cont, grid)
  local map = caveKeys[cont]
  if not map then
    map = {}
    for _, c in ipairs(ns.Caves and ns.Caves[cont] or {}) do
      local g = ns.Terrain and ns.Terrain[c[2]]
      local n = type(c[2]) == "string" and tonumber(c[2]:match("^cave(%d+)$"))
      if g and n then map[g] = n end
    end
    caveKeys[cont] = map
  end
  return map[grid]
end
-- What (x, y) on continent `cont` is: "capital", "building", "cave" (and its key's number) or "open".
function V.CaveHere(cont, x, y)
  local P = ns.Passability
  if not P then return "open" end
  if P.CapitalGridAt and P.CapitalGridAt(cont, x, y) then return "capital" end
  local e = V.CAVE_EDGE_YD
  local spots = { 0, 0, e, 0, -e, 0, 0, e, 0, -e }
  if P.BuildingAt then
    for i = 1, #spots, 2 do
      if P.BuildingAt(cont, x + spots[i], y + spots[i + 1]) then return "building" end
    end
  end
  for i = 1, P.OverlayRaw and #spots or 0, 2 do
    local v, grid = P.OverlayRaw(cont, x + spots[i], y + spots[i + 1])
    if v ~= nil and grid and grid.cave and not grid.capital then
      local n = CaveNumber(cont, grid)
      if n then return "cave", n end
    end
  end
  return "open"
end
-- The way the player went into (x, y): from the last second's spot when they moved, else where they face; degrees.
local function Heading(x, y, prev)
  local a
  if prev and prev.x and (x - prev.x) ^ 2 + (y - prev.y) ^ 2 >= 1 then
    a = math.atan2(y - prev.y, x - prev.x) -- (x north, y west: counter-clockwise from north, as GetPlayerFacing)
  else
    a = Safe(GetPlayerFacing)
  end
  if type(a) ~= "number" then return nil end
  return math.floor(math.deg(a) + 0.5) % 360
end
-- A look at indoors or out (an event's, or the second's): a way in noted when the player just went in or out. The
-- record, or nil.
function V.CaveWaySample(now)
  if not V.On() then
    V.caveWas, V.caveXY = nil, nil
    return nil
  end
  now = now or GetTime()
  local io = ns.Nav and ns.Nav.Indoors and Safe(ns.Nav.Indoors)
  local x, y, cont = ns.Geo.RealPlayerWorld()
  local inInst = Safe(IsInInstance)
  local prev, was = V.caveXY, V.caveWas
  if io == nil or not x or inInst or not V.OPEN_MAPS[cont] or Away() then
    V.caveWas, V.caveXY = nil, nil
    return nil
  end
  V.caveWas = io
  V.caveXY = { x = x, y = y, cont = cont, at = now }
  if was == nil or was == io or (prev and prev.cont ~= cont) then return nil end
  local kind = io and "in" or "out"
  local last = V.caveLast
  if last and last.cont == cont and now - last.at < V.CAVE_REPEAT_S
    and (x - last.x) ^ 2 + (y - last.y) ^ 2 <= V.CAVE_CELL_YD ^ 2 then
    return nil -- (standing in the opening: the game says in, out, in)
  end
  V.caveLast = { x = x, y = y, cont = cont, at = now }
  if V.CaveWayKnown(cont, x, y, V.CAVE_KNOWN_YD) then return nil end
  local at, ck = V.CaveHere(cont, x, y)
  if at == "capital" or at == "building" then return nil end
  local stamp = Now()
  local _, sub, map = V.ZoneNow()
  local z = V.HeightHere and V.HeightHere(cont, x, y, io) or nil
  return V.MergeTyped({ t = "e", kind = kind, cont = cont, x = x, y = y, z = z, map = map,
    dir = Heading(x, y, prev and prev.at and now - prev.at <= 2 and prev or nil), at = at, ck = ck,
    first = stamp, last = stamp, n = 1, sub = sub })
end

-- The events and the second's look (with VolunteersFlips.lua's): while a volunteer only ----------------------------
local frame, ticker, hooked
local refresh = V.Refresh
function V.Refresh()
  refresh()
  if not CreateFrame then return end
  frame = frame or CreateFrame("Frame")
  frame:UnregisterAllEvents()
  if not V.On() then
    if ticker then ticker:Cancel() ticker = nil end
    V.lastSpot, V.lastPortal = nil, nil
    V.caveWas, V.caveXY = nil, nil
    if V.ResetFlips then V.ResetFlips() end
    return
  end
  for _, ev in ipairs({ "TRADE_SKILL_SHOW", "TRADE_SKILL_LIST_UPDATE", "ENCOUNTER_END", "BOSS_KILL",
    "INSTANCE_ENCOUNTER_ENGAGE_UNIT", "CONFIRM_XP_LOSS", "CONFIRM_BINDER", "CONFIRM_SUMMON", "TAXIMAP_OPENED",
    "MINIMAP_UPDATE_ZOOM", "ZONE_CHANGED_INDOORS", "ZONE_CHANGED" }) do
    pcall(frame.RegisterEvent, frame, ev)
  end
  if frame.RegisterUnitEvent then pcall(frame.RegisterUnitEvent, frame, "UNIT_SPELLCAST_SUCCEEDED", "player") end
  local craftAt = -math.huge
  frame:SetScript("OnEvent", function(_, ev, a, b, c, d, e)
    if ev == "TRADE_SKILL_SHOW" or ev == "TRADE_SKILL_LIST_UPDATE" then
      if GetTime() - craftAt >= 10 then
        craftAt = GetTime()
        pcall(V.NoteCraftTools)
      end
    elseif ev == "ENCOUNTER_END" then
      if e == 1 then pcall(V.NoteKill, a, b) end
    elseif ev == "BOSS_KILL" then
      pcall(V.NoteKill, a, b)
    elseif ev == "INSTANCE_ENCOUNTER_ENGAGE_UNIT" then
      pcall(V.NoteBossFrames)
    elseif ev == "CONFIRM_XP_LOSS" then
      pcall(V.NoteTalking, "spirit")
    elseif ev == "CONFIRM_BINDER" then
      pcall(V.NoteTalking, "inn")
    elseif ev == "CONFIRM_SUMMON" then
      V.summonAt = GetTime()
    elseif ev == "TAXIMAP_OPENED" then
      local ok, node = pcall(V.TaxiNodeHere)
      pcall(V.NoteTalking, "flight", ok and node or nil)
    elseif ev == "UNIT_SPELLCAST_SUCCEEDED" then
      pcall(V.OnCast, c)
    elseif ev == "MINIMAP_UPDATE_ZOOM" or ev == "ZONE_CHANGED_INDOORS" or ev == "ZONE_CHANGED" then
      pcall(V.CaveWaySample) -- (indoors or out just now: a cave's way in, V.CaveWaySample)
    end
  end)
  if ns.TimeScript then ns.TimeScript(frame, "OnEvent", "events (volunteers' places)") end
  if not hooked and GameTooltip and GameTooltip.HookScript then
    hooked = true
    GameTooltip:HookScript("OnShow", function(tip) pcall(V.OnTooltip, tip) end) -- (V.On() checked inside)
  end
  if not ticker and C_Timer and C_Timer.NewTicker then
    ticker = C_Timer.NewTicker(1, function()
      local now = GetTime()
      pcall(V.LinkSample, now)
      pcall(V.CaveWaySample, now)
      if V.FlipSample then pcall(V.FlipSample, now) end
    end)
  end
end
