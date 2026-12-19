-- Questie's NPC data, looked up at run time (1.4.6, Kooki3z 2026-12-02; option `useQuestieData`, on by default): with
-- the Questie addon installed and started, the NPCs (and objects, and the NPCs a quest is turned in at) our own data
-- doesn't know are looked up in the player's own Questie database, only to fill gaps. Our data and the volunteers'
-- (with heights) always win; Questie's is the last word asked.
--
-- Rules: nothing of Questie's is copied into our files, data or SavedVariables, and none of its code: its loaded
-- database is only read while the game runs, through its own lookups (QuestieDB.QueryNPCSingle, QueryObjectSingle,
-- QueryQuestSingle, its NPCPointers; ZoneDB:GetUiMapIdByAreaId), every call pcall'd. Only once Questie has started
-- (`Questie.started`: its database built and corrected by Questie itself); before that, and with it not installed,
-- nothing is asked and nothing errors. Never in a per-frame path: what's looked up is kept for the session (QZ.cache),
-- and the search's name index is made once, a slice per frame (QZ.NameIndex).
--
-- Questie's spots are a zone's percent with no height: their stops are marked `noHeight` (Nav's Copy guesses the
-- height as for any spot on the map: the grid's floor, the ground), never given a z of their own.
local _, ns = ...

local QZ = {}
ns.QuestieData = QZ

QZ.INDEX_CHUNK = 2000 -- (NPC names read per frame while the search's name index is made)

local cache -- (this session's lookups: QZ.Reset empties it)
function QZ.Reset()
  cache = { npc = {}, object = {}, quest = {}, zone = {}, named = nil }
  QZ.index, QZ.building = nil, nil
  QZ.avail, QZ.availLook = nil, nil -- (the quests to pick up: QZ.Available)
end
QZ.Reset()

-- Whether the option is on (`useQuestieData`, on by default).
function QZ.Enabled()
  local s = ns.settings and ns.settings.gps
  return not (s and s.useQuestieData == false)
end

-- Questie's database module once Questie has started, else nil (not installed, still loading, or not the shape we
-- know). Read only: the loader's own module table, never ImportModule (which would make an empty module).
local function Find()
  local q = rawget(_G, "Questie")
  if type(q) ~= "table" or q.started ~= true then return nil end
  local loader = rawget(_G, "QuestieLoader")
  local mods = type(loader) == "table" and loader._modules
  if type(mods) ~= "table" then return nil end
  local db = mods.QuestieDB
  if type(db) ~= "table" or type(db.QueryNPCSingle) ~= "function" then return nil end
  return db, mods
end
function QZ.DB()
  if not QZ.Enabled() then return nil end
  local ok, db, mods = pcall(Find)
  if ok and db then return db, mods end
  return nil
end
function QZ.Ready() return QZ.DB() ~= nil end

-- One field of Questie's: kind "NPC", "Object" or "Quest". Nil on any error.
local function Query(db, kind, id, key)
  local f = db and db["Query" .. kind .. "Single"]
  if type(f) ~= "function" then return nil end
  local ok, v = pcall(f, id, key)
  if ok then return v end
  return nil
end

-- Questie's zone (an AreaTable id) as a uiMap: its ZoneDB's, kept for the session. Nil when it has none.
function QZ.ZoneMap(areaId, mods)
  local v = cache.zone[areaId]
  if v ~= nil then return v or nil end
  local zdb = mods and mods.ZoneDB
  local ok, ui = false, nil
  if type(zdb) == "table" and type(zdb.GetUiMapIdByAreaId) == "function" then
    ok, ui = pcall(zdb.GetUiMapIdByAreaId, zdb, areaId)
  end
  ui = ok and tonumber(ui) or nil
  local m = ui and ns.Maps and ns.Maps[ui]
  local b = m and m.bounds
  local cont = b and ns.Geo and ns.Geo.MapCont(ui)
  v = cont and { ui = ui, b = b, cont = cont } or false
  cache.zone[areaId] = v
  return v or nil
end

-- Questie's spawns ({ [areaId] = { { x, y }, ... } }, percent) as world spots: { { cont, x, y }, ... } (no height).
local function Spots(spawns, mods)
  local out = {}
  if type(spawns) ~= "table" then return out end
  for area, list in pairs(spawns) do
    local zm = type(area) == "number" and type(list) == "table" and QZ.ZoneMap(area, mods)
    if zm then
      local b = zm.b
      for _, s in ipairs(list) do
        local u, v = type(s) == "table" and tonumber(s[1]), type(s) == "table" and tonumber(s[2])
        if u and v and u >= 0 and v >= 0 and u <= 100 and v <= 100 then
          u, v = u / 100, v / 100
          out[#out + 1] = { cont = zm.cont, x = b[3] - v * (b[3] - b[1]), y = b[4] - u * (b[4] - b[2]) }
        end
      end
    end
  end
  return out
end

-- NPC `id` in Questie's data: { id, name, title, side ("A", "H", "B" both, false neither), spots }, or nil. Kept.
function QZ.Npc(id)
  if not QZ.Enabled() then return nil end
  id = tonumber(id)
  if not id then return nil end
  local v = cache.npc[id]
  if v ~= nil then return v or nil end
  local db, mods = QZ.DB()
  if not db then return nil end -- (not kept: Questie may be ready later)
  local name = Query(db, "NPC", id, "name")
  if type(name) ~= "string" or name == "" then
    cache.npc[id] = false
    return nil
  end
  local f = Query(db, "NPC", id, "friendlyToFaction")
  local side = f == "AH" and "B" or (f == "A" or f == "H") and f or false
  local title = Query(db, "NPC", id, "subName")
  v = { id = id, name = name, title = type(title) == "string" and title ~= "" and title or nil, side = side,
    spots = Spots(Query(db, "NPC", id, "spawns"), mods) }
  cache.npc[id] = v
  return v
end

-- Quest `id`'s text in Questie's data (the quest info panel's, QuestPanel.lua, for a quest the game's log has no text
-- for): { name, level, text = its objectives text's lines }, or nil. Not kept: read only when the panel opens.
function QZ.QuestText(id)
  if not QZ.Enabled() then return nil end
  id = tonumber(id)
  local db = id and QZ.DB()
  if not db then return nil end
  local name = Query(db, "Quest", id, "name")
  if type(name) ~= "string" or name == "" then return nil end
  local level = Query(db, "Quest", id, "questLevel")
  local text = {}
  local raw = Query(db, "Quest", id, "objectivesText")
  if type(raw) == "table" then
    for _, s in ipairs(raw) do
      if type(s) == "string" and s ~= "" then text[#text + 1] = s end
    end
  elseif type(raw) == "string" and raw ~= "" then
    text[1] = raw
  end
  return { name = name, level = type(level) == "number" and level > 0 and level or nil, text = text }
end

-- Object `id` (a mailbox, a chest a quest is turned in at): { id, name, spots }, or nil. Kept.
function QZ.Object(id)
  if not QZ.Enabled() then return nil end
  id = tonumber(id)
  if not id then return nil end
  local v = cache.object[id]
  if v ~= nil then return v or nil end
  local db, mods = QZ.DB()
  if not db then return nil end
  local name = Query(db, "Object", id, "name")
  if type(name) ~= "string" or name == "" then
    cache.object[id] = false
    return nil
  end
  v = { id = id, name = name, spots = Spots(Query(db, "Object", id, "spawns"), mods) }
  cache.object[id] = v
  return v
end

-- Who gives quest `qid` ("startedBy") or takes it in ("finishedBy"): { npcs = { ids }, objects = { ids } }, or nil.
function QZ.QuestNpcs(qid, which)
  if not QZ.Enabled() then return nil end
  qid = tonumber(qid)
  if not qid then return nil end
  local key = qid .. ":" .. which
  local v = cache.quest[key]
  if v ~= nil then return v or nil end
  local db = QZ.DB()
  if not db then return nil end
  local t = Query(db, "Quest", qid, which)
  v = false
  if type(t) == "table" then
    local function ids(l)
      local out = {}
      for _, i in ipairs(type(l) == "table" and l or {}) do
        if tonumber(i) then out[#out + 1] = tonumber(i) end
      end
      return out
    end
    v = { npcs = ids(t[1]), objects = ids(t[2]) }
  end
  cache.quest[key] = v
  return v or nil
end

-- The nearest spot of `spots` to (x, y) on `level`'s continent within `r` (nil: any): spot, its squared distance.
local function Nearest(spots, level, x, y, r)
  local Geo = ns.Geo
  local base = level and Geo.Base(level)
  local best, bd = nil, r and r * r or math.huge
  for _, s in ipairs(spots) do
    if base and x and Geo.Base(s.cont) == base then
      local d = (s.x - x) ^ 2 + (s.y - y) ^ 2
      if d <= bd then best, bd = s, d end
    end
  end
  return best, bd
end
QZ.Nearest = Nearest

-- Where quest `qid` is turned in near (x, y) on `level` by Questie's data: the nearest spot of an NPC (else an object)
-- that takes it within `r`. { id (an NPC's), object (an object's id), name, cont, x, y, noHeight = true } or nil.
function QZ.QuestEnderNear(qid, level, x, y, r)
  local t = QZ.QuestNpcs(qid, "finishedBy")
  if not t then return nil end
  local best, bd, who
  for _, id in ipairs(t.npcs) do
    local n = QZ.Npc(id)
    local s, d = Nearest(n and n.spots or {}, level, x, y, r)
    if s and (not bd or d < bd) then best, bd, who = s, d, n end
  end
  if not best then
    for _, id in ipairs(t.objects) do
      local o = QZ.Object(id)
      local s, d = Nearest(o and o.spots or {}, level, x, y, r)
      if s and (not bd or d < bd) then best, bd, who = s, d, { object = id, name = o.name } end
    end
  end
  if not best then return nil end
  return { id = who.object == nil and who.id or nil, object = who.object, name = who.name, cont = best.cont, x = best.x,
    y = best.y, noHeight = true }
end

-- The search's name index: every NPC of Questie's, { ids = { id, ... }, names = { name, ... } } in the same order,
-- `done` once whole. Made once a session, QZ.INDEX_CHUNK names a frame (C_Timer.After), started the first time it's
-- wanted; `now`: all at once (the tests). Nil while it's being made, or with Questie not ready.
function QZ.NameIndex(now)
  if QZ.index and QZ.index.done then return QZ.index end
  local db = QZ.DB()
  if not db then return nil end
  if not QZ.building then
    local ids = {}
    local ok = pcall(function()
      for id in pairs(db.NPCPointers or {}) do
        if type(id) == "number" then ids[#ids + 1] = id end
      end
    end)
    if not ok then return nil end
    table.sort(ids)
    QZ.building = { ids = ids, at = 1, out = { ids = {}, names = {} } }
  end
  local function step(n)
    local b = QZ.building
    if not b then return end
    local db2 = QZ.DB()
    if not db2 then QZ.building = nil return end
    local stop = math.min(#b.ids, b.at + n - 1)
    local o = b.out
    for i = b.at, stop do
      local id = b.ids[i]
      local name = Query(db2, "NPC", id, "name")
      if type(name) == "string" and name ~= "" then
        o.ids[#o.ids + 1], o.names[#o.names + 1] = id, name
      end
    end
    b.at = stop + 1
    if b.at > #b.ids then
      o.done = true
      QZ.index, QZ.building = o, nil
    end
  end
  if now then
    step(math.huge)
    return QZ.index
  end
  if not QZ.building.ticking then
    QZ.building.ticking = true
    local function tick()
      step(QZ.INDEX_CHUNK)
      if QZ.building and C_Timer and C_Timer.After then C_Timer.After(0, tick) end
    end
    if C_Timer and C_Timer.After then C_Timer.After(0, tick) end
  end
  return nil
end

-- Questie's NPCs named `name` exactly (any case): their ids, or nil (none, or the index not made yet).
function QZ.NamedIds(name)
  if not QZ.Enabled() then return nil end
  if type(name) ~= "string" or name == "" then return nil end
  local ix = QZ.NameIndex()
  if not ix then return nil end
  if not cache.named or cache.named.src ~= ix then
    local t = { src = ix }
    for k, n in ipairs(ix.names) do
      local key = n:lower()
      local l = t[key]
      if not l then l = {} t[key] = l end
      l[#l + 1] = ix.ids[k]
    end
    cache.named = t
  end
  return cache.named[name:lower()]
end

-- An NPC of Questie's named `name` with a spot within `r` of (x, y) on `level`'s continent (a /way at an NPC our data
-- hasn't): { id, name, cont, x, y, noHeight = true }, the nearest, or nil.
function QZ.NpcNamedNear(name, level, x, y, r)
  local ids = QZ.NamedIds(name)
  if not ids then return nil end
  local best, bd, who
  for _, id in ipairs(ids) do
    local n = QZ.Npc(id)
    local s, d = Nearest(n and n.spots or {}, level, x, y, r)
    if s and (not bd or d < bd) then best, bd, who = s, d, n end
  end
  if not best then return nil end
  return { id = who.id, name = who.name, cont = best.cont, x = best.x, y = best.y, noHeight = true }
end

-- Quests to pick up (1.4.17, Kooki3z 2026-12-18: "add another button that can be enabled to for quest route to include
-- quests to pick up and require questie or questieDB which ever has the quest pickup info to be installed"; the Quest
-- Route's "Include quests to pick up", `questIncludePickups`, QuestWays.lua). The game draws the "!" of a quest to pick
-- up only on its own minimap, which addons can't read; Questie knows them. Its data is the QuestieDB addon's (the
-- database Questie reads, installed with it: who starts each quest, `startedBy`), and which of them the character can
-- take is Questie's own check, QuestieDB.IsDoable (its race and faction, class, the quests before it, reputation,
-- profession, the quests that rule it out, and the ones the player hid in Questie), so we pick the quests Questie
-- shows. Before it we look at what's cheap: not in the log, not done already (C_QuestLog.IsQuestFlaggedCompleted), its
-- level (the level it needs reached, its top level not passed, not gray: QZ.GrayLevel), and someone or something to
-- pick it up from (not an item). The same rules as above: read only through Questie's lookups, every call pcall'd,
-- nothing kept past the session, only once Questie has started.
--
-- Never all at once: a look goes through Questie's quests QZ.AVAIL_CHUNK at a time, a slice a frame (C_Timer.After 0),
-- each slice also kept under QZ.AVAIL_BUDGET_MS. The answer is kept for the session (QZ.avail) and looked at again
-- only on a quest picked up, a quest turned in, or a level gained (QZ.PickupsChanged), the last answer used meanwhile;
-- a finished look tells the Quest Route (GPS.OnPickupsLooked) so new quests to pick up go into the one you're on.
QZ.AVAIL_CHUNK = 150
QZ.AVAIL_BUDGET_MS = 1.5
QZ.WARM_DELAY, QZ.WARM_TRIES = 15, 8 -- (after login: a first look once Questie has started, the option on)
QZ.availGen = 0 -- (bumped by every finished look)

local function Settings() return ns.settings and ns.settings.gps or nil end
-- Whether the Quest Route takes quests to pick up (the saved option; QuestWays.lua's toggle, grayed without Questie).
function QZ.PickupsWanted()
  local s = Settings()
  return s and s.questIncludePickups == true or false
end

-- Why quests to pick up can't be found now: nil (they can), "off" (Use Questie's NPC data off), "starting" (Questie
-- there, not started yet), "missing" (no Questie, or not the Questie we know: no QuestieDB.IsDoable or quest list).
function QZ.PickupsWhyNot()
  if not QZ.Enabled() then return "off" end
  local q = rawget(_G, "Questie")
  if type(q) ~= "table" then return "missing" end
  if q.started ~= true then return "starting" end
  local db = QZ.DB()
  if not db then return "missing" end
  local ok, good = pcall(function() return type(db.IsDoable) == "function" and type(db.QuestPointers) == "table" end)
  if not (ok and good) then return "missing" end
  return nil
end
function QZ.PickupsReady() return QZ.PickupsWhyNot() == nil end

local function Known(v) return v ~= nil and not (ns.IsSecret and ns.IsSecret(v)) end
local function PlayerLevel()
  local ok, n = pcall(UnitLevel or error, "player")
  return ok and Known(n) and type(n) == "number" and n > 0 and n or nil
end
-- The highest quest level that's gray (no experience) at `level`: the game's own green range when it has one
-- (GetQuestGreenRange), else the classic rule.
function QZ.GrayLevel(level)
  local f = rawget(_G, "GetQuestGreenRange")
  if type(f) == "function" then
    local ok, r = pcall(f, "player")
    if ok and Known(r) and type(r) == "number" and r >= 0 then return level - r - 1 end
  end
  if level <= 5 then return 0 end
  if level < 40 then return level - math.floor(level / 10) - 5 end
  return level - math.floor(level / 5) - 1
end
-- Whether quest `id` has been turned in by this character (the game's flag; false when it can't say).
function QZ.QuestDone(id)
  local Q = C_QuestLog
  local f = (Q and Q.IsQuestFlaggedCompleted) or rawget(_G, "IsQuestFlaggedCompleted")
  if not f then return false end
  local ok, v = pcall(f, id)
  return ok and Known(v) and v == true or false
end

-- Quest `id`'s name and level in Questie's data ({ name, level }; level -1: it goes with yours), or nil. Kept.
function QZ.QuestBrief(id)
  id = tonumber(id)
  if not id then return nil end
  local key = id .. ":brief"
  local v = cache.quest[key]
  if v ~= nil then return v or nil end
  local db = QZ.DB()
  if not db then return nil end
  local name = Query(db, "Quest", id, "name")
  local level = tonumber(Query(db, "Quest", id, "questLevel"))
  v = type(name) == "string" and name ~= "" and { name = name, level = level } or false
  cache.quest[key] = v
  return v or nil
end

-- Whether quest `id` can be picked up now, by one look's `ctx` ({ level, gray, log = { [questID] = true } }).
function QZ.CanPickUp(db, id, ctx)
  if ctx.log[id] or QZ.QuestDone(id) then return false end
  local q = tonumber(Query(db, "Quest", id, "questLevel"))
  if not q then return false end
  local need = tonumber(Query(db, "Quest", id, "requiredLevel")) or 0
  local top = tonumber(Query(db, "Quest", id, "requiredMaxLevel")) or 0
  if q == -1 then q = math.max(ctx.level, need) end -- (a quest at your level, whatever it is)
  if need <= 0 then need = q end
  if need > ctx.level or (top > 0 and ctx.level > top) or q <= ctx.gray then return false end
  -- (picked up from an NPC or an object, not from an item: a stop needs a place)
  local s = Query(db, "Quest", id, "startedBy")
  if type(s) ~= "table" or not ((type(s[1]) == "table" and s[1][1]) or (type(s[2]) == "table" and s[2][1])) then
    return false
  end
  local ok, yes = pcall(db.IsDoable, id)
  return ok and yes == true
end

-- One slice of the look under way: up to `n` quests (and QZ.AVAIL_BUDGET_MS). True when it's finished.
local function Clock()
  local f = rawget(_G, "debugprofilestop")
  return type(f) == "function" and f() or nil
end
local function LookStep(look, n)
  if QZ.availLook ~= look then return true end -- (a newer look took over)
  local db = QZ.DB()
  if not db or not QZ.PickupsReady() then
    QZ.availLook = nil
    return true
  end
  local t0 = Clock()
  local stop = math.min(#look.ids, look.at + n - 1)
  local i = look.at
  while i <= stop do
    local id = look.ids[i]
    if QZ.CanPickUp(db, id, look.ctx) then look.out[id] = true end
    i = i + 1
    if t0 and n ~= math.huge and Clock() - t0 > QZ.AVAIL_BUDGET_MS then break end
  end
  look.at = i
  if look.at <= #look.ids then return false end
  QZ.avail = { set = look.out, level = look.ctx.level }
  QZ.availLook = nil
  QZ.availGen = QZ.availGen + 1
  local G = ns.GPS
  if G and G.OnPickupsLooked then pcall(G.OnPickupsLooked) end
  return true
end
-- A new look at Questie's quests: started, a slice a frame (`now`: all at once, the tests). False when it can't be.
function QZ.LookAvailable(now)
  if not QZ.PickupsReady() then return false end
  local db = QZ.DB()
  local ids = {}
  local ok = pcall(function()
    for id in pairs(db.QuestPointers) do
      if type(id) == "number" then ids[#ids + 1] = id end
    end
  end)
  if not ok then return false end
  table.sort(ids)
  local level = PlayerLevel() or 1
  local log = {}
  for _, id in ipairs(ns.Layers and ns.Layers.LogQuests and ns.Layers.LogQuests() or {}) do log[id] = true end
  local look = { ids = ids, at = 1, out = {}, ctx = { level = level, gray = QZ.GrayLevel(level), log = log } }
  QZ.availLook = look
  if now then return LookStep(look, math.huge) end
  local after = C_Timer and C_Timer.After
  local function tick()
    if not LookStep(look, QZ.AVAIL_CHUNK) and after then after(0, tick) end
  end
  if after then after(0, tick) else LookStep(look, math.huge) end
  return true
end
-- The quests the character can pick up now ({ [questID] = true }), the last look's: nil before the first one is done
-- (one started then). With the look out of date (QZ.PickupsChanged) the old answer is given while a new one is made.
function QZ.Available()
  if not QZ.PickupsReady() then return nil end
  if (not QZ.avail or QZ.avail.stale) and not QZ.availLook then QZ.LookAvailable() end
  return QZ.avail and QZ.avail.set or nil
end
function QZ.AvailableLooking() return QZ.availLook ~= nil end

-- A quest picked up ("accepted", `id`), turned in ("turnedin") or a level gained ("level"): the answer out of date. A
-- quest picked up is out of it at once; a new look started only with the option on (none spent otherwise).
function QZ.PickupsChanged(why, id)
  id = tonumber(id)
  if QZ.avail then
    if why == "accepted" and id then QZ.avail.set[id] = nil end
    QZ.avail.stale = true
  end
  if QZ.PickupsWanted() and QZ.PickupsReady() then
    QZ.availLook = nil -- (one under way: its quests read before this, started again)
    QZ.LookAvailable()
    return true
  end
  return false
end

-- After login: the first look made ahead (the option on), once Questie has started; tried QZ.WARM_TRIES times.
function QZ.WarmPickups(tries)
  tries = tries or QZ.WARM_TRIES
  if QZ.avail or QZ.availLook or not QZ.PickupsWanted() then return end
  if QZ.PickupsReady() then
    QZ.LookAvailable()
  elseif tries > 1 and C_Timer and C_Timer.After then
    C_Timer.After(QZ.WARM_DELAY, function() QZ.WarmPickups(tries - 1) end)
  end
end
