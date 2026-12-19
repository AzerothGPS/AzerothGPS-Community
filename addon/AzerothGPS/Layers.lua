-- Map layers on the GPS, from what the game tells addons (display only):
--  * Quests: objectives and turn-ins of your quests (C_QuestLog.GetQuestsOnMap). Clients
--    without that API: the quest pins the world map showed when you opened it. (Quests to
--    pick up aren't shown: this client only draws them on its own minimap, where addons
--    can't read them.)
--  * Gathering nodes (like GatherMate): herbs and ore you gathered, plus nodes you hover on
--    the minimap (its tooltip names them; the cursor gives the spot). The game doesn't give
--    addons the minimap's icons themselves, so nodes are only known once seen this way.
--    Saved account-wide; shown only for professions the character has.
local _, ns = ...
local L = ns.L or setmetatable({}, { __index = function(_, k) return k end }) -- (the game's language: Locales.lua)
local Format = ns.Format or string.format

local Geo = ns.Geo

local Lay = {}
ns.Layers = Lay
Lay.version = 0 -- bumped when there's something new to draw (the GPS redraws on change)
-- (bumped only when a quest's traced area changes, or is hidden or shown: Lay.QuestAreaSpots' cache,
-- Nav.CheckQuestParts)
Lay.areaGen = 0

Lay.QUEST_TTL = 5 -- seconds a map's quest list is reused
Lay.NODE_MERGE_YD = 20 -- the same node seen again within this distance is the same node
Lay.MAX_MARKS = 120
-- Minimap width in yards per zoom level (index 1 = zoom 0), outdoors and indoors.
Lay.MINIMAP_OUTDOOR = { 1400 / 3, 400, 1000 / 3, 800 / 3, 200, 400 / 3 }
Lay.MINIMAP_INDOOR = { 300, 240, 180, 120, 80, 50 }

Lay.ICON = {
  objective = "atlas:SideInProgressQuestIcon", -- the world map's in-progress quest (circle, three dots)
  objectiveFallback = "Interface\\RaidFrame\\ReadyCheck-Waiting",
  turnin = "Interface\\GossipFrame\\ActiveQuestIcon",
  available = "Interface\\GossipFrame\\AvailableQuestIcon",
}

-- The herbs and ore veins there are (enUS names): only these are ever saved, whatever was gathered, hovered or
-- imported, and those whose tooltip shows the profession (L.LearnNode). (Asked 2026-11-05: collecting a quest's
-- ground pickups with a Dark Enforcer targeted saved "Dark Enforcer" as a herb, and pickups like "Doom Weed" passed
-- for herbs by their words. The client's cache: these have the gathering locks, 29 and up for herbs and 38 for veins;
-- the pickups have others, 43 and 259. WoW Forever's own: Poor Copper Vein, Stunted Silverleaf.)
Lay.KNOWN_NODES = {
  ore = { "Copper Vein", "Poor Copper Vein", "Tin Vein", "Silver Vein", "Iron Deposit", "Gold Vein", "Mithril Deposit",
    "Truesilver Deposit", "Small Thorium Vein", "Rich Thorium Vein", "Dark Iron Deposit",
    "Incendicite Mineral Vein", "Lesser Bloodstone Deposit", "Indurium Mineral Vein",
    "Ooze Covered Silver Vein", "Ooze Covered Gold Vein", "Ooze Covered Truesilver Deposit",
    "Ooze Covered Mithril Deposit", "Ooze Covered Thorium Vein", "Ooze Covered Rich Thorium Vein",
    "Hakkari Thorium Vein", "Small Obsidian Chunk", "Large Obsidian Chunk" },
  herb = { "Peacebloom", "Silverleaf", "Earthroot", "Mageroyal", "Briarthorn", "Stranglekelp",
    "Bruiseweed", "Wild Steelbloom", "Grave Moss", "Kingsblood", "Liferoot", "Fadeleaf", "Goldthorn",
    "Khadgar's Whisker", "Wintersbite", "Firebloom", "Purple Lotus", "Arthas' Tears", "Sungrass",
    "Blindweed", "Ghost Mushroom", "Gromsblood", "Golden Sansam", "Dreamfoil", "Mountain Silversage",
    "Plaguebloom", "Icecap", "Black Lotus", "Stunted Silverleaf" },
}
-- What gathering each gives (asked 2026-11-06: each node on the map shows the bag icon of its item, not the gathering
-- spell's for all): the item's ID, its icon read at runtime (C_Item.GetItemIconByID, no item cache needed). From the
-- CMaNGOS classic dump's loot (gameobject_loot_template, the 100% item). WoW Forever's own (Stunted Silverleaf, Poor
-- Copper Vein, those learned by their tooltips) aren't here: their icon is learned from the loot (L.OnGatherLoot).
Lay.NODE_ITEMS = {
  ["Peacebloom"] = 2447, ["Silverleaf"] = 765, ["Earthroot"] = 2449, ["Mageroyal"] = 785, ["Briarthorn"] = 2450,
  ["Stranglekelp"] = 3820, ["Bruiseweed"] = 2453, ["Wild Steelbloom"] = 3355, ["Grave Moss"] = 3369,
  ["Kingsblood"] = 3356, ["Liferoot"] = 3357, ["Fadeleaf"] = 3818, ["Goldthorn"] = 3821, ["Khadgar's Whisker"] = 3358,
  ["Wintersbite"] = 3819, ["Firebloom"] = 4625, ["Purple Lotus"] = 8831, ["Arthas' Tears"] = 8836, ["Sungrass"] = 8838,
  ["Blindweed"] = 8839, ["Ghost Mushroom"] = 8845, ["Gromsblood"] = 8846, ["Golden Sansam"] = 13464,
  ["Dreamfoil"] = 13463, ["Mountain Silversage"] = 13465, ["Plaguebloom"] = 13466, ["Icecap"] = 13467,
  ["Black Lotus"] = 13468,
  ["Copper Vein"] = 2770, ["Tin Vein"] = 2771, ["Silver Vein"] = 2775, ["Iron Deposit"] = 2772, ["Gold Vein"] = 2776,
  ["Mithril Deposit"] = 3858, ["Truesilver Deposit"] = 7911, ["Small Thorium Vein"] = 10620,
  ["Rich Thorium Vein"] = 10620, ["Dark Iron Deposit"] = 11370, ["Incendicite Mineral Vein"] = 3340,
  ["Lesser Bloodstone Deposit"] = 4278, ["Indurium Mineral Vein"] = 5833, ["Ooze Covered Silver Vein"] = 2775,
  ["Ooze Covered Gold Vein"] = 2776, ["Ooze Covered Truesilver Deposit"] = 7911, ["Ooze Covered Mithril Deposit"] = 3858,
  ["Ooze Covered Thorium Vein"] = 10620, ["Ooze Covered Rich Thorium Vein"] = 10620, ["Hakkari Thorium Vein"] = 10620,
  ["Small Obsidian Chunk"] = 22202, ["Large Obsidian Chunk"] = 22203,
}
-- The node variants that give the same thing at the same skill, one row in Find Herbs and Ore under the plain node's
-- name (asked 2026-12-09, item 258: "Ooze Covered Rich Thorium Vein 275" and "Rich Thorium Vein 275" listed apart):
-- { [variant] = plain name }. Grouped by NODE_ITEMS' item and NODE_SKILL's skill (app/tests/test_node_variants.py
-- checks every group against them); a different skill stays its own row (Small Thorium 245, Rich Thorium 275).
-- WoW Forever's own (not in NODE_ITEMS): Poor Copper Vein (Copper Ore, 1) and Stunted Silverleaf (Silverleaf, 1).
-- A picked variant saved before 1.4.10 is read as its plain name's row (Lay.NodeFilter).
Lay.NODE_VARIANTS = {
  ["Poor Copper Vein"] = "Copper Vein", ["Stunted Silverleaf"] = "Silverleaf",
  ["Ooze Covered Silver Vein"] = "Silver Vein", ["Ooze Covered Gold Vein"] = "Gold Vein",
  ["Ooze Covered Mithril Deposit"] = "Mithril Deposit", ["Ooze Covered Truesilver Deposit"] = "Truesilver Deposit",
  ["Ooze Covered Thorium Vein"] = "Small Thorium Vein", ["Ooze Covered Rich Thorium Vein"] = "Rich Thorium Vein",
  ["Hakkari Thorium Vein"] = "Rich Thorium Vein",
}
-- (Lay.NodeBase, the row's name, is below Learned: on a client in another language it's the name the game gives it)
Lay.LOOT_AFTER_GATHER = 5 -- seconds after a gathering cast its loot window is that node's
local function SpellName(id) return ns.SpellName and ns.SpellName(id) end -- Core.lua
local function SpellIcon(id) return ns.SpellIcon and ns.SpellIcon(id) end
Lay.GATHER_SPELLS = { ore = 2575, herb = 2366 } -- Mining, Herb Gathering (apprentice)
-- every rank's gathering spell (a higher rank casts a different spell ID)
Lay.GATHER_IDS = {
  [2575] = "ore", [2576] = "ore", [3564] = "ore", [10248] = "ore", [29354] = "ore", [50310] = "ore",
  [2366] = "herb", [2368] = "herb", [3570] = "herb", [11993] = "herb", [28695] = "herb", [50300] = "herb",
}
Lay.PROFESSION = { ore = "Mining", herb = "Herbalism" } -- skill line names (enUS; localized below)

local nodeKind = {} -- node name -> "ore" / "herb"
for kind, names in pairs(Lay.KNOWN_NODES) do
  for _, n in ipairs(names) do nodeKind[n] = kind end
end

---------------------------------------------------------------------------
-- Coordinates
---------------------------------------------------------------------------

-- World position (continent x, y) of a normalized position on uiMap `mapID`.
function Lay.MapToWorld(mapID, u, v)
  local m = ns.Maps and ns.Maps[mapID]
  local b = m and m.bounds
  if not b or not u or not v then return nil end
  return b[3] - v * (b[3] - b[1]), b[4] - u * (b[4] - b[2]), Geo.MapCont(mapID)
end

-- World offset of a point `dx`, `dy` UI units right/up of the minimap center: minimap
-- `width` UI units showing `yards` yards; `facing` when the minimap turns with the player.
function Lay.MinimapOffset(dx, dy, width, yards, facing)
  local k = yards / width
  dx, dy = dx * k, dy * k
  local f = facing or 0
  -- forward = (cos f, sin f) in (X north, Y west); right = (sin f, -cos f)
  return dy * math.cos(f) + dx * math.sin(f), dy * math.sin(f) - dx * math.cos(f)
end

---------------------------------------------------------------------------
-- Gathering nodes
---------------------------------------------------------------------------

local function DB()
  local db = ns.db
  if not db then return nil end
  db.nodes = db.nodes or {}
  return db.nodes
end

-- Nodes: { x, y, name, kind, times seen, unconfirmed? } per continent. Imported nodes are
-- unconfirmed (drawn faded) until the player gathers there.

-- Names learned from the game's tooltips (account-wide): { [name] = "herb" / "ore" }.
local function Learned()
  local db = ns.db
  if not db then return nil end
  db.nodeNames = db.nodeNames or {}
  return db.nodeNames
end

-- The herbs' and veins' names in the client's language (reported 2026-12-15 from a German client: "Copper Vein  ore,
-- none known" listed above "Kupfervorkommen  ore, 153 known" and "Mageres Kupfervorkommen", the same for Tin; the
-- tables here are by the English names, a German client's nodes are named in German): Data/NodeNames.lua's
-- ns.NodeNamesLoc, { [English] = { shown, other names... } } (none on an English, Italian or Portuguese client), and
-- back, { [name] = English }. Read at the first use.
local localNames, toEnglish, nameRank
local function LocalNames()
  if not toEnglish then
    localNames, toEnglish, nameRank = type(ns.NodeNamesLoc) == "table" and ns.NodeNamesLoc or {}, {}, {}
    for en, list in pairs(localNames) do
      for i, n in ipairs(list) do
        if toEnglish[n] == nil then toEnglish[n], nameRank[n] = en, i end
      end
    end
  end
  return toEnglish
end
-- A node's English name (the tables' key): its own for an English one, a name in the client's language from
-- Data/NodeNames.lua, else nil.
function Lay.NodeEnglish(name)
  if not name or (ns.IsSecret and ns.IsSecret(name)) then return nil end
  if nodeKind[name] then return name end
  return LocalNames()[name]
end

-- A node's kind from its name ("herb" / "ore"), or nil: not a herb or vein (KNOWN_NODES, or learned).
function Lay.NodeKind(name)
  -- (a secret name, a cast's target in combat, can't be a table key: a player's report 2026-11-16, an error on every
  -- cast in combat in Blackfathom Deeps)
  if not name or (ns.IsSecret and ns.IsSecret(name)) then return nil end
  local learned = nodeKind[name] == nil and Learned()
  local en = not (learned and learned[name]) and nodeKind[name] == nil and LocalNames()[name]
  return nodeKind[name] or (learned and learned[name]) or (en and nodeKind[en]) or nil
end

-- A name none of the tables has, on a client in another language than English, that holds a known node's name in
-- that language as whole words ("Mageres Kupfervorkommen", "Kupfervorkommen" in it: WoW Forever's own variants,
-- named as their node with a word more): that node's English, else nil. The longest such name; the same kind only.
-- (No spaces between words in Chinese: a name there may sit anywhere in it.) English names stay as KNOWN_NODES says.
local holdsCache = {}
local function Boundary(b) return b == nil or b == 32 or b == 39 or b >= 128 end -- (none, a space, ', or UTF-8)
local function HeldNode(name, kind)
  local c = holdsCache[name]
  if c ~= nil then return c or nil end
  local best, bestLen = nil, 0
  for n, en in pairs(LocalNames()) do
    if #n > bestLen and #n < #name and nodeKind[en] == kind then
      local i = name:find(n, 1, true)
      if i and Boundary(name:byte(i - 1)) and Boundary(name:byte(i + #n)) then best, bestLen = en, #n end
    end
  end
  holdsCache[name] = best or false
  return best
end

-- A node's plain node's English name (a variant's, Lay.NODE_VARIANTS, its plain node's), or nil when the tables know
-- it not (a name learned of WoW Forever's own, on an English client: its own row).
local function BaseEnglish(name)
  local en = Lay.NodeEnglish(name)
  if not en then
    LocalNames()
    local kind = next(localNames) ~= nil and Lay.NodeKind(name)
    en = kind and HeldNode(name, kind)
  end
  return en and (Lay.NODE_VARIANTS[en] or en) or nil
end
Lay.NodeBaseEnglish = BaseEnglish

-- The name a node of English name `en` is shown by: on a client in another language, the one its game gave it (a
-- learned name, the first in Data/NodeNames.lua's order when there are more), else Data/NodeNames.lua's first; the
-- English on an English client.
local seenLabel -- [English] = the learned name shown (built at the first use, again when a name is learned)
function Lay.NodeLabel(en)
  LocalNames()
  local list = localNames[en]
  if not list then return en end
  if not seenLabel then
    seenLabel = {}
    for name in pairs(Learned() or {}) do
      local e = toEnglish[name]
      if e and (not seenLabel[e] or nameRank[name] < nameRank[seenLabel[e]]) then seenLabel[e] = name end
    end
  end
  return seenLabel[en] or list[1]
end

-- A node's row in Find Herbs and Ore: its plain node's name for a variant, else its own; on a client in another
-- language, as that game names it (the English "Copper Vein" of a GatherMate2 import or KNOWN_NODES, "Kupferader",
-- "Mageres Kupfervorkommen": all "Kupfervorkommen").
function Lay.NodeBase(name)
  local en = name and BaseEnglish(name)
  if not en then return name end
  return Lay.NodeLabel(en)
end

-- A world object's tooltip: its name, then the profession that gathers it ("Herbalism", "Mining") when it's a herb
-- or vein; units, items and quest pickups have no such line. (2026-11-06: WoW Forever's Stunted Silverleaf in
-- Teldrassil wasn't in KNOWN_NODES and its gathering wasn't saved.) Returns the kind learned, or nil.
function Lay.LearnNode(name, line2)
  if not name or name == "" or not line2 then return nil end
  for kind, prof in pairs(Lay.PROFESSION) do
    -- (the profession in the client's language too, its gathering spell's name: "Bergbau", "Kräuterkunde". A German
    -- client's tooltips never said "Mining", no name was learned, and KNOWN_NODES are the English ones: no herb or
    -- vein was ever saved, "Kupfervorkommen" isn't "Copper Vein"; reported 2026-11-19)
    local shown = SpellName(Lay.GATHER_SPELLS[kind])
    if (line2 == prof or line2 == shown) and name ~= prof and name ~= shown then
      local learned = Learned()
      if learned and not nodeKind[name] then
        if learned[name] == nil then seenLabel, holdsCache = nil, {} end -- (a name new to this client: rows again)
        learned[name] = kind
      end
      return kind
    end
  end
  return nil
end

-- A saved node that is a herb or vein, as its name says (one saved before 2026-11-05 may be a unit or a pickup).
function Lay.IsNode(n) return Lay.NodeKind(n[3]) == n[4] end

-- Add a node sighting (merging with one already known nearby). Returns true if new. Only a herb or vein, of
-- `kind` when given (KNOWN_NODES).
-- `imported`: from a list, not seen here yet (unconfirmed until gathered).
function Lay.AddNode(cont, x, y, name, kind, imported)
  local db = DB()
  if not db or not cont or not name then return false end
  local real = Lay.NodeKind(name)
  if not real or (kind and kind ~= real) then return false end
  kind = real
  local list = db[cont]
  if not list then
    list = {}
    db[cont] = list
  end
  local r2 = Lay.NODE_MERGE_YD * Lay.NODE_MERGE_YD
  for _, n in ipairs(list) do
    -- the same node: the same name nearby (or an imported one of the same kind)
    if (n[3] == name or (n[6] and n[4] == kind)) and (n[1] - x) ^ 2 + (n[2] - y) ^ 2 <= r2 then
      if not imported then
        n[5] = (n[5] or 1) + 1
        if n[6] then -- gathered here: confirmed (its name its own: the map's shown nodes made again, Lay.ShownNodes)
          n[3], n[6] = name, nil
          Lay.version = Lay.version + 1
        end
      end
      return false
    end
  end
  list[#list + 1] = { math.floor(x * 10 + 0.5) / 10, math.floor(y * 10 + 0.5) / 10, name, kind, 1, imported or nil }
  return true
end

-- Imported nodes in one go ({ { level, x, y, name, kind }, ... }; unconfirmed until gathered): as L.AddNode, but the
-- nodes near each looked up by a grid of NODE_MERGE_YD (an import of thousands: not each against every node known).
-- Returns how many were added, how many were known already. `state`: a table kept between calls for an import done in
-- slices (L.GM2Pump): the grids built once, built again for a level whose list changed meanwhile (a node gathered).
function Lay.AddNodes(list, state)
  local db = DB()
  if not db then return 0, 0 end
  local C = Lay.NODE_MERGE_YD
  local grids = state and state.grids or {}
  local lens = state and state.lens or {}
  if state then state.grids, state.lens = grids, lens end
  -- (a level's list changed since the last call, a node gathered or removed meanwhile: its grid built again. Looked at
  -- once a call, never per node: this call's own nodes go into the grid as they're added)
  for cont in pairs(grids) do
    if lens[cont] ~= #(db[cont] or {}) then grids[cont] = nil end
  end
  local function cell(x, y) return math.floor(x / C) * 65536 + math.floor(y / C) end
  local function grid(cont)
    local g = grids[cont]
    if not g then
      g = {}
      for _, n in ipairs(db[cont] or {}) do
        local k = cell(n[1], n[2])
        g[k] = g[k] or {}
        g[k][#g[k] + 1] = n
      end
      grids[cont] = g
    end
    return g
  end
  local added, had = 0, 0
  for _, s in ipairs(list or {}) do
    local kind = Lay.NodeKind(s.name)
    if kind and (not s.kind or s.kind == kind) and s.level and s.x and s.y then
      local g = grid(s.level)
      local cx, cy = math.floor(s.x / C), math.floor(s.y / C)
      local same = false
      for dx = -1, 1 do
        for dy = -1, 1 do
          for _, n in ipairs(g[(cx + dx) * 65536 + cy + dy] or {}) do
            -- (the same node: the same name nearby, or an imported one of the same kind; as L.AddNode)
            if (n[3] == s.name or (n[6] and n[4] == kind)) and (n[1] - s.x) ^ 2 + (n[2] - s.y) ^ 2 <= C * C then same = true end
          end
        end
      end
      if same then
        had = had + 1
      else
        local nodes = db[s.level] or {}
        db[s.level] = nodes
        local n = { math.floor(s.x * 10 + 0.5) / 10, math.floor(s.y * 10 + 0.5) / 10, s.name, kind, 1, true }
        nodes[#nodes + 1] = n
        local k = cell(n[1], n[2])
        g[k] = g[k] or {}
        g[k][#g[k] + 1] = n
        added = added + 1
      end
    end
  end
  for cont in pairs(grids) do lens[cont] = #(db[cont] or {}) end
  return added, had
end

-- The saved nodes of `list` (a level's, DB()[cont]) within `reach` of (cx, cy) on each axis, in the list's own order:
-- looked up in a grid of NEAR_CELL_YD cells, built again when the list is another table or its length changed (a node
-- gathered, an import). Each redraw of the map's marks walked every saved node of the continent, checking the skill
-- for each before its place (Kooki3z 2026-11-30: the map opening out of the square hitched on the live client only;
-- its 7,291 Kalimdor nodes with Find Herbs and Ore's Available on cost the opening's frame ~80 ms on the slow client).
-- (1.4.12, the load hitches) Built in one go it was 9 ms of the first redraw after login for 8,000 nodes on the slow
-- client, and built again from nothing in the redraw after each node gathered. Now a node added at the list's end goes
-- into the grid as it is; and in a frame of the game's a list with no grid yet has it built in a background job
-- (pausing), its nodes drawn when it lands (Lay.NODES_LATER).
Lay.NEAR_CELL_YD = 400
Lay.NODES_LATER = true
local nearGrids = setmetatable({}, { __mode = "k" }) -- { [list] = { n = filled up to, last = list[n], cells = { [key] = { index, ... } } } }
local function FillNear(list, g, upto, pause)
  local C = Lay.NEAR_CELL_YD
  for i = g.n + 1, upto do
    local n = list[i]
    if n then
      local k = math.floor(n[1] / C) * 65536 + math.floor(n[2] / C)
      local c = g.cells[k]
      if not c then c = {} g.cells[k] = c end
      c[#c + 1] = i
    end
    if pause and i % 64 == 0 and pause() then coroutine.yield() end
  end
  g.n, g.last = upto, list[upto]
end
-- The grid of `list`, or nil while it is built in the background (a frame of the game's: Lay.NODES_LATER).
local function NearGrid(list)
  local total = #list
  local g = nearGrids[list]
  if g and g.building then return nil end
  if g and g.n <= total and (g.n == 0 or list[g.n] == g.last) then -- (only added to: those added put in)
    if g.n < total then FillNear(list, g, total) end
    return g
  end
  local R = ns.Router
  local later = not g and Lay.NODES_LATER and R and R.Background and R.WARM and not R.SYNC_WALKS
    and not coroutine.running()
  g = { n = 0, cells = {} }
  nearGrids[list] = g
  if not later then -- (the tests' way, or a list changed otherwise (a node taken out): at once, as before)
    FillNear(list, g, total)
    return g
  end
  g.building = true
  R.Background("nodesnear:" .. tostring(list), function()
    FillNear(list, g, #list, R.SliceOver)
    return true
  end, function()
    g.building = nil
    Lay.version = (Lay.version or 0) + 1
    if ns.GPS and ns.GPS.Redraw then pcall(ns.GPS.Redraw) end
  end, "now", nil, function() -- (dropped (R.Reset): asked again next time)
    if nearGrids[list] == g then nearGrids[list] = nil end
  end)
  return nil
end
-- The nodes of `list` (a continent's) that are a farming loop's (`loopKeys`, Nav's N.LoopNodeKeys: a stop's key is
-- its node's, N.NodeKeyXY at the same rounded spot), found round its stops (Lay.NodesNear, a yard and a half), made
-- once a loop (its keys' table) and a list.
Lay.LOOP_NODE_YD = 1.5
local loopNodesMemo = setmetatable({}, { __mode = "k" }) -- [loopKeys] = { list, n, out }
function Lay.LoopNodes(list, cont, loopKeys)
  local m = loopNodesMemo[loopKeys]
  if m and m.list == list and m.n == #list then return m.out end
  local N = ns.Nav
  local out, seen = {}, {}
  for _, d in ipairs(N.stops or {}) do
    if d.x and d.cont == cont then
      for _, n in ipairs(Lay.NodesNear(list, d.x, d.y, Lay.LOOP_NODE_YD)) do
        if not seen[n] and loopKeys[N.NodeKeyXY(cont, n[1], n[2])] then
          seen[n] = true
          out[#out + 1] = n
        end
      end
    end
  end
  loopNodesMemo[loopKeys] = { list = list, n = #list, out = out }
  return out
end
function Lay.NodesNear(list, cx, cy, reach)
  local out = {}
  if type(list) ~= "table" or #list == 0 then return out end
  local C = Lay.NEAR_CELL_YD
  local x0, x1 = math.floor((cx - reach) / C), math.floor((cx + reach) / C)
  local y0, y1 = math.floor((cy - reach) / C), math.floor((cy + reach) / C)
  if (x1 - x0 + 1) * (y1 - y0 + 1) > #list then -- (the whole continent in reach: every node, as it was)
    for i, n in ipairs(list) do
      if math.abs(n[1] - cx) <= reach and math.abs(n[2] - cy) <= reach then out[#out + 1] = n end
    end
    return out
  end
  local g = NearGrid(list)
  if not g then return out end -- (its grid being built: none drawn this moment, all once it lands)
  local idx = {}
  for gx = x0, x1 do
    for gy = y0, y1 do
      for _, i in ipairs(g.cells[gx * 65536 + gy] or {}) do
        local n = list[i]
        if math.abs(n[1] - cx) <= reach and math.abs(n[2] - cy) <= reach then idx[#idx + 1] = i end
      end
    end
  end
  table.sort(idx)
  for j, i in ipairs(idx) do out[j] = list[i] end
  return out
end

-- Import nodes from text: lines like TomTom's "/way Elwynn Forest 43.2 65.1 Copper Vein"
-- (see Import.lua). The name says what it is ("Copper Vein", "Peacebloom": KNOWN_NODES).
-- Returns added, skipped (already known), errors.
function Lay.ImportNodes(text)
  local stops, errors = ns.Import.Parse(text, C_Map and C_Map.GetBestMapForUnit and C_Map.GetBestMapForUnit("player"))
  local list = {}
  for _, d in ipairs(stops) do
    local kind = not d.unnamed and Lay.NodeKind(d.name) -- (a line with no name: its zone's isn't the node's)
    if d.unnamed then
      errors[#errors + 1] = L["a line with no herb or ore name"]
    elseif not kind then
      errors[#errors + 1] = string.format(L["'%s': not a herb or ore name"], d.name or "?")
    else
      list[#list + 1] = { level = d.cont, x = d.x, y = d.y, name = d.name, kind = kind }
    end
  end
  local added, skipped = Lay.AddNodes(list)
  return added, skipped, errors
end

-- Is world (x, y) inside the polygon { x1, y1, x2, y2, ... } (even-odd rule)?
function Lay.InPolygon(x, y, poly)
  local inside, n = false, #poly / 2
  local j = n
  for i = 1, n do
    local xi, yi, xj, yj = poly[2 * i - 1], poly[2 * i], poly[2 * j - 1], poly[2 * j]
    if (yi > y) ~= (yj > y) and x < (xj - xi) * (y - yi) / (yj - yi) + xi then inside = not inside end
    j = i
  end
  return inside
end

-- The known nodes inside a drawn area on continent `cont`, of the kinds in `kinds`
-- ({ ore = true, herb = true }; nil: all) and the names in `names` ({ [name] = true }; nil: any; L.NodeFilter):
-- { { x, y, cont, name }, ... }. `anySkill`: Find Herbs and Ore's Available left out (every node, gatherable or not: the
-- farming area's "Available hides them all" message, GPSFrame's G.FinishDrawing).
function Lay.NodesInPolygon(cont, poly, kinds, names, anySkill)
  return Lay.NodesWhere(cont, function(x, y) return Lay.InPolygon(x, y, poly) end, kinds, names, anySkill)
end
-- The same for any place: the nodes at whose spot `inside(x, y)` is true (a drawn area's, a whole zone's, GPSFrame's
-- G.FarmWholeZone).
function Lay.NodesWhere(cont, inside, kinds, names, anySkill)
  local out = {}
  local db = DB()
  local avail = not anySkill and Lay.AvailableOnly() -- (Available on: only those the character's skill gathers)
  for _, n in ipairs(db and db[cont] or {}) do
    if (not kinds or kinds[n[4]]) and (not names or names[n[3]] or names[Lay.NodeBase(n[3])]) and Lay.IsNode(n)
        and (not avail or Lay.CanGather(n[3], n[4])) and inside(n[1], n[2]) then
      out[#out + 1] = { x = n[1], y = n[2], cont = cont, name = n[3], tex = Lay.NodeIcon(n[4], n[3]) }
    end
  end
  -- (the tutorial's example herbs and ore, Tutorial.lua: Lay.demoNodes[cont] = { { x, y, name, kind }, ... }, in
  -- memory only, never the saved nodes)
  for _, n in ipairs(Lay.demoNodes and Lay.demoNodes[cont] or {}) do
    if (not kinds or kinds[n[4]]) and inside(n[1], n[2]) then
      out[#out + 1] = { x = n[1], y = n[2], cont = cont, name = n[3], tex = Lay.NodeIcon(n[4], n[3]) }
    end
  end
  return out
end
-- The known nodes in zone `zid` (a uiMap id, Router's R.ZoneAt) on `cont`, as Lay.NodesInPolygon. Its map's bounds
-- first, when known: the zone grid looked up only for the nodes inside them.
function Lay.NodesInZone(cont, zid, kinds, names, anySkill)
  local R = ns.Router
  local m = ns.Maps and ns.Maps[zid]
  local b = m and m.bounds
  if b and m.continent ~= nil and m.continent ~= cont then b = nil end
  return Lay.NodesWhere(cont, function(x, y)
    if b and (x < b[1] or x > b[3] or y < b[2] or y > b[4]) then return false end
    return R.ZoneAt(cont, x, y) == zid
  end, kinds, names, anySkill)
end

-- Herbalism's and Mining's skill lines (locale-free): GetProfessionInfo's 7th value.
Lay.GATHER_SKILL_LINES = { [182] = "herb", [186] = "ore" }

-- The character's gathering professions as the game gives them: { herb = rank, ore = rank } (0 without it) and
-- { [kind] = true } for those it has. WoW Forever has retail's GetProfessions / GetProfessionInfo (its own
-- Blizzard_ProfessionsBook; GatherMate2 reads them too): GetSkillLineInfo gave no Mining there (Kooki3z, 2026-11-19,
-- Mining read as 0). The classic skill lines as well, for a client with those.
local function ReadGatherSkills()
  local ranks, have = { herb = 0, ore = 0 }, {}
  local function found(kind, rank)
    have[kind] = true
    ranks[kind] = math.max(ranks[kind], tonumber(rank) or 0)
  end
  local want = {}
  pcall(function()
    for kind, spell in pairs(Lay.GATHER_SPELLS) do
      want[Lay.PROFESSION[kind]] = kind
      local sname = SpellName(spell)
      if sname then want[sname] = kind end -- e.g. localized "Mining"
    end
  end)
  pcall(function()
    local list = GetProfessions and GetProfessionInfo and { n = select("#", GetProfessions()), GetProfessions() }
    for i = 1, list and list.n or 0 do
      local book = list[i]
      if book then
        local name, _, rank, _, _, _, line = GetProfessionInfo(book)
        local kind = Lay.GATHER_SKILL_LINES[line] or (name and want[name])
        if kind then found(kind, rank) end
      end
    end
  end)
  pcall(function()
    if not (GetNumSkillLines and GetSkillLineInfo) then return end
    for i = 1, GetNumSkillLines() do
      local name, isHeader, _, rank = GetSkillLineInfo(i)
      if not isHeader and name and want[name] then found(want[name], rank) end
    end
  end)
  return ranks, have
end
Lay.ReadGatherSkills = ReadGatherSkills

-- Whether the character has a profession of skill line `ids` ({ 164, 202 }: Blacksmithing, Engineering), by the game's
-- GetProfessions (WoW Forever's), else the classic skill lines by the profession's spell name (item 178: the Quick Find
-- stations a crafter's). Checked again at most every 10 s.
Lay.SKILL_SPELLS = { [164] = 2018, [202] = 4036, [186] = 2575, [185] = 2550, [197] = 3908, [165] = 2108 }
local skillCache, skillAt = nil, -100
function Lay.SkillLines()
  if skillCache and GetTime() - skillAt < 10 then return skillCache end
  local have = {}
  pcall(function()
    local list = GetProfessions and GetProfessionInfo and { n = select("#", GetProfessions()), GetProfessions() }
    for i = 1, list and list.n or 0 do
      local book = list[i]
      if book then
        local _, _, _, _, _, _, line = GetProfessionInfo(book)
        if line then have[line] = true end
      end
    end
  end)
  pcall(function()
    if not (GetNumSkillLines and GetSkillLineInfo) then return end
    local byName = {}
    for line, spell in pairs(Lay.SKILL_SPELLS) do
      local n = SpellName(spell)
      if n then byName[n] = line end
    end
    for i = 1, GetNumSkillLines() do
      local name, isHeader = GetSkillLineInfo(i)
      if not isHeader and name and byName[name] then have[byName[name]] = true end
    end
  end)
  skillCache, skillAt = have, GetTime()
  return have
end
function Lay.HasProfession(ids)
  local have = Lay.SkillLines()
  for _, id in ipairs(ids or {}) do
    if have[id] then return true end
  end
  return false
end

-- Profession skill lines the character has (by kind).
local profCache, profAt = nil, -100
local function Professions()
  if profCache and GetTime() - profAt < 10 then return profCache end
  local _, have = ReadGatherSkills()
  profCache, profAt = have, GetTime()
  return have
end
Lay.Professions = Professions

-- The skill each herb and vein needs (asked 2026-11-19: "for nodes that require a certain skill level ... if the player
-- doesn't have the required skill level then say in red in the tooltip like 'Requires Mining 125'"). Classic's. One
-- not here (WoW Forever's own, learned by tooltip): 1.
Lay.NODE_SKILL = {
  ["Peacebloom"] = 1, ["Silverleaf"] = 1, ["Stunted Silverleaf"] = 1, ["Earthroot"] = 15, ["Mageroyal"] = 50,
  ["Briarthorn"] = 70, ["Stranglekelp"] = 85, ["Bruiseweed"] = 100, ["Wild Steelbloom"] = 115, ["Grave Moss"] = 120,
  ["Kingsblood"] = 125, ["Liferoot"] = 150, ["Fadeleaf"] = 160, ["Goldthorn"] = 170, ["Khadgar's Whisker"] = 185,
  ["Wintersbite"] = 195, ["Firebloom"] = 205, ["Purple Lotus"] = 210, ["Arthas' Tears"] = 220, ["Sungrass"] = 230,
  ["Blindweed"] = 235, ["Ghost Mushroom"] = 245, ["Gromsblood"] = 250, ["Golden Sansam"] = 260, ["Dreamfoil"] = 270,
  ["Mountain Silversage"] = 280, ["Plaguebloom"] = 285, ["Icecap"] = 290, ["Black Lotus"] = 300,
  ["Copper Vein"] = 1, ["Poor Copper Vein"] = 1, ["Tin Vein"] = 65, ["Incendicite Mineral Vein"] = 65,
  ["Silver Vein"] = 75, ["Ooze Covered Silver Vein"] = 75, ["Lesser Bloodstone Deposit"] = 75, ["Iron Deposit"] = 125,
  ["Indurium Mineral Vein"] = 150, ["Gold Vein"] = 155, ["Ooze Covered Gold Vein"] = 155, ["Mithril Deposit"] = 175,
  ["Ooze Covered Mithril Deposit"] = 175, ["Truesilver Deposit"] = 230, ["Ooze Covered Truesilver Deposit"] = 230,
  ["Dark Iron Deposit"] = 230, ["Small Thorium Vein"] = 245, ["Ooze Covered Thorium Vein"] = 245,
  ["Rich Thorium Vein"] = 275, ["Ooze Covered Rich Thorium Vein"] = 275, ["Hakkari Thorium Vein"] = 275,
  ["Small Obsidian Chunk"] = 305, ["Large Obsidian Chunk"] = 310,
}

-- The character's Herbalism and Mining skill: { herb = rank, ore = rank } (0 without the profession). Kept until the
-- skills change (SKILL_LINES_CHANGED, CHAT_MSG_SKILL: L.OnSkillChanged); none found, only RANK_EMPTY_SECONDS (read
-- at login, before the game has the professions, it stayed 0).
Lay.RANK_EMPTY_SECONDS = 5
local rankCache, rankAt
function Lay.SkillRanks()
  if rankCache and (rankCache.herb + rankCache.ore > 0 or GetTime() - rankAt < Lay.RANK_EMPTY_SECONDS) then
    return rankCache
  end
  rankCache, rankAt = ReadGatherSkills(), GetTime()
  return rankCache
end

-- The skill a node needs (1 when not known), and whether the character has it.
-- (a name in the client's language by its English one, a variant only the name tells by its plain node's)
function Lay.NodeSkill(name)
  local need = Lay.NODE_SKILL[name]
  if need then return need end
  local en = Lay.NodeEnglish(name) or BaseEnglish(name)
  return en and Lay.NODE_SKILL[en] or 1
end
-- What gathering node `name` gives: its item's ID (NODE_ITEMS, by its English name), or nil (WoW Forever's own: learned
-- from its loot, L.OnGatherLoot).
function Lay.NodeItemID(name)
  if not name then return nil end
  local id = Lay.NODE_ITEMS[name]
  if id then return id end
  local en = Lay.NodeEnglish(name)
  return en and Lay.NODE_ITEMS[en] or nil
end
function Lay.CanGather(name, kind)
  return (Lay.SkillRanks()[kind] or 0) >= Lay.NodeSkill(name)
end

-- The tooltip's red line for one the character can't gather yet ("Requires Mining 125"), or nil.
function Lay.SkillNote(name, kind)
  if Lay.CanGather(name, kind) then return nil end
  local need = Lay.NodeSkill(name)
  return "|cffff3030" .. Format(kind == "ore" and L["Requires Mining %d"] or L["Requires Herbalism %d"], need) .. "|r"
end

-- Find Herbs and Ore's Available (asked 2026-11-19: "filter for only icons they have the skill to actually mine or
-- gather the herb", kept up to date as the skill goes up): `gps.nodeAvailable`.
function Lay.AvailableOnly(st)
  st = st or (ns.settings and ns.settings.gps)
  return (st and st.nodeAvailable == true) and true or false
end
function Lay.SetAvailableOnly(on)
  ns.settings.gps.nodeAvailable = on and true or false
  Lay.version = Lay.version + 1
  if Lay.finder and Lay.finder:IsShown() and Lay.finder.Refresh then Lay.finder.Refresh() end
  if ns.GPS and ns.GPS.RefreshQuick then pcall(ns.GPS.RefreshQuick) end
  if ns.GPS and ns.GPS.Redraw then pcall(ns.GPS.Redraw) end
end

-- A skill went up (or a profession learned or dropped): the ranks read again, the map drawn again (Available's list,
-- the red lines).
function Lay.OnSkillChanged()
  rankCache, profCache = nil, nil
  Lay.version = Lay.version + 1
  if Lay.finder and Lay.finder:IsShown() and Lay.finder.Refresh then Lay.finder.Refresh() end
end

-- The node kinds shown on the map (the Herbs and Ore layers), which a farming area uses too.
function Lay.VisibleKinds(st)
  st = st or ns.settings.gps
  return { herb = st.layerHerbs ~= false, ore = st.layerOre ~= false }
end

-- The herbs and veins picked in Find Herbs and Ore (asked 2026-11-06: search for particular herbs or veins, only
-- theirs on the map): { [name] = true }, or nil when none are picked (every one shown). `gps.nodeFilter`.
-- A variant picked before 1.4.10 (its own row then) is its plain name's row now: mapped once per filter table.
local baseFilter -- (the nodeFilter table last mapped)
function Lay.NodeFilter(st)
  st = st or ns.settings.gps
  local f = st and st.nodeFilter
  if type(f) ~= "table" or next(f) == nil then return nil end
  if f ~= baseFilter then
    -- (and one picked by another of its names: on a client in another language, an English one or an older name)
    local old = {}
    for name in pairs(f) do
      if Lay.NodeBase(name) ~= name then old[#old + 1] = name end
    end
    for _, name in ipairs(old) do
      local base = Lay.NodeBase(name)
      f[base] = f[base] or f[name]
      f[name] = nil
    end
    baseFilter = f
  end
  return f
end

-- Whether a node of `kind` named `name` shows on the map: its layer on (Herbs, Ore) and, with some picked, one of them.
function Lay.NodeShown(name, kind, st, kinds, filter)
  st = st or ns.settings.gps
  kinds = kinds or Lay.VisibleKinds(st)
  if not kinds[kind] then return false end
  filter = filter or Lay.NodeFilter(st)
  if filter and filter[name] ~= true and filter[Lay.NodeBase(name)] ~= true then return false end
  if Lay.AvailableOnly(st) and not Lay.CanGather(name, kind) then return false end -- (Available: their skill's only)
  return true
end

-- Pick a herb or vein to show (`on`), or put it back; `name` nil with `on` false: none picked, every one shown. A pick
-- turns its kind's layer on (only it would show otherwise: nothing). The map is drawn again at once.
-- Available on with nothing picked, one unticked: every other one the skill gathers picked instead (only it hidden).
function Lay.PickAvailableBut(name)
  local st = ns.settings.gps
  local f = {}
  name = name and Lay.NodeBase(name)
  for n, kind in pairs(nodeKind) do
    if Lay.NodeBase(n) ~= name and Lay.CanGather(n, kind) then f[Lay.NodeBase(n)] = true end
  end
  for n, kind in pairs(Learned() or {}) do
    if Lay.NodeBase(n) ~= name and Lay.CanGather(n, kind) then f[Lay.NodeBase(n)] = true end
  end
  st.nodeFilter = f
  Lay.SetNodeFilter(nil, true) -- (drawn again, the finder and buttons refreshed)
end

function Lay.SetNodeFilter(name, on)
  local st = ns.settings.gps
  if type(st.nodeFilter) ~= "table" then st.nodeFilter = {} end
  if name == nil then
    if not on then st.nodeFilter = {} end
  else
    name = Lay.NodeBase(name) -- (a variant: its plain node's row, every variant with it)
    st.nodeFilter[name] = on and true or nil
    for v in pairs(st.nodeFilter) do
      if v ~= name and Lay.NodeBase(v) == name then st.nodeFilter[v] = nil end
    end
    local kind = on and Lay.NodeKind(name)
    if kind == "herb" then st.layerHerbs = true elseif kind == "ore" then st.layerOre = true end
  end
  Lay.version = Lay.version + 1
  local G = ns.GPS
  if G and G.Redraw then G.Redraw() end
  if G and G.RefreshQuick then G.RefreshQuick() end
  if ns.Options and ns.Options.Refresh then ns.Options.Refresh() end
  if Lay.finder and Lay.finder:IsShown() and Lay.finder.Refresh then Lay.finder.Refresh() end
end

-- Every herb and vein name there is (KNOWN_NODES, the learned ones, any saved), for Find Herbs and Ore: matching
-- `query` (any case; "" or nil: all), { { name, kind, count = nodes known, picked, checked, icon, skill }, ... }:
-- by the skill each needs, lowest first, then by name. Available on (asked
-- 2026-11-19: "auto filter the list to show what would be selected"): only those the skill gathers, each `checked`
-- (shown on the map) unless others are picked.
-- `onlyKind`: "herb" or "ore" for those only (the finder's round buttons, Lay.finderKind).
-- Variants (Lay.NODE_VARIANTS) are one row under the plain name: `count` all of theirs, `variants` their names (sorted,
-- for its tooltip), found by any of their names.
function Lay.NodeNames(query, onlyKind)
  local q = (query or ""):lower():gsub("^%s+", ""):gsub("%s+$", "")
  local counts, kinds = {}, {}
  for name, kind in pairs(nodeKind) do kinds[name] = kind end
  for name, kind in pairs(Learned() or {}) do kinds[name] = kinds[name] or kind end
  for _, list in pairs(DB() or {}) do
    for _, n in ipairs(list) do
      if Lay.IsNode(n) then counts[n[3]] = (counts[n[3]] or 0) + 1 end
    end
  end
  local filter = Lay.NodeFilter() or {}
  local avail = Lay.AvailableOnly()
  local none = next(filter) == nil
  local rows, out = {}, {}
  LocalNames()
  local anyLocal = next(localNames) ~= nil
  for name, kind in pairs(kinds) do
    local base = Lay.NodeBase(name)
    if Lay.NodeKind(base) ~= kind then base = name end -- (a plain name of another kind: never, but its own row then)
    local r = rows[base]
    if not r then
      r = { name = base, kind = kind, count = 0 }
      rows[base] = r
    end
    r.count = r.count + (counts[name] or 0)
    -- (the variants named as the client names them, once each; not the same node's other names, the English "Copper
    -- Vein" on a German client; nor an English one there that its language's data hasn't and no spot is known of)
    local en = Lay.NodeEnglish(name)
    local shown = en and Lay.NodeLabel(en) or name
    if base ~= name and en ~= Lay.NodeEnglish(base) and not (nodeKind[shown] and anyLocal and not counts[name]) then
      r.variants = r.variants or {}
      r.seen = r.seen or {}
      if not r.seen[shown] then
        r.seen[shown] = true
        r.variants[#r.variants + 1] = shown
      end
    end
    -- (found by any of its names, and by the one it shows: a name from Data/NodeNames.lua not met yet)
    local i = q == "" and 1 or name:lower():find(q, 1, true)
    local j = q ~= "" and base ~= name and base:lower():find(q, 1, true)
    if j and (not i or j < i) then i = j end
    if i then
      r.match = true
      if i == 1 then r.starts = true end
    end
  end
  for base, r in pairs(rows) do
    local kind = r.kind
    if r.match and (not onlyKind or kind == onlyKind) and (not avail or Lay.CanGather(base, kind)) then
      local picked = filter[base] == true
      if r.variants then table.sort(r.variants) end
      out[#out + 1] = { name = base, kind = kind, count = r.count, picked = picked, variants = r.variants,
        checked = picked or (avail and none), icon = Lay.NodeIcon(kind, base), starts = r.starts == true }
    end
  end
  -- (by the skill each needs, lowest first, asked 2026-11-19; then by name)
  for _, e in ipairs(out) do e.skill = Lay.NodeSkill(e.name) end
  table.sort(out, function(a, b)
    if a.skill ~= b.skill then return a.skill < b.skill end
    return a.name < b.name
  end)
  return out
end

---------------------------------------------------------------------------
-- Quests
---------------------------------------------------------------------------

local questCache = {} -- [mapID] = { t, marks }
local seenPins = {} -- [mapID] = { { kind, u, v, name }, ... } from the world map, this session

-- (each quest's title as last read: a quest turned in may have none from the game any more)
local titles = {}
local function QuestTitle(id)
  local Q = C_QuestLog
  local t
  if Q.GetTitleForQuestID then t = Q.GetTitleForQuestID(id) elseif Q.GetQuestInfo then t = Q.GetQuestInfo(id) end
  if type(t) == "string" and t ~= "" and not (ns.IsSecret and ns.IsSecret(t)) then titles[id] = t end
  return t or titles[id]
end
Lay.QuestTitle = QuestTitle

-- A quest for a group (asked 2026-10-06: the quest route asks before keeping one): { size = players suggested,
-- elite = true/false, tag = its tag's name ("Elite", "Group", "Dungeon") }, or nil for a quest to do alone.
Lay.GROUP_TAGS = { elite = true, group = true, dungeon = true, raid = true }
function Lay.QuestGroup(id)
  local Q = C_QuestLog
  if not (Q and id) then return nil end
  local function known(v) return v ~= nil and not (ns.IsSecret and ns.IsSecret(v)) end
  local size = 0
  if Q.GetSuggestedGroupSize then
    local ok, n = pcall(Q.GetSuggestedGroupSize, id)
    if ok and known(n) then size = tonumber(n) or 0 end
  end
  if size <= 1 and Q.GetLogIndexForQuestID and Q.GetInfo then -- (the log's own field)
    local ok, i = pcall(Q.GetLogIndexForQuestID, id)
    local info = ok and known(i) and i and Q.GetInfo(i)
    if type(info) == "table" and known(info.suggestedGroup) then size = math.max(size, tonumber(info.suggestedGroup) or 0) end
  end
  local elite, tagName = false, nil
  if Q.GetQuestTagInfo then
    local ok, tag = pcall(Q.GetQuestTagInfo, id)
    if ok and type(tag) == "table" then
      if known(tag.isElite) and tag.isElite then elite = true end
      if known(tag.tagName) and type(tag.tagName) == "string" then tagName = tag.tagName end
    end
  end
  local grouped = tagName and Lay.GROUP_TAGS[tagName:lower()]
  if tagName and tagName:lower() == "elite" then elite = true end
  if size > 1 or elite or grouped then return { size = size, elite = elite, tag = tagName } end
  return nil
end

-- A red quest (asked 2026-11-07: "do the same for red quests to offer leaving them out of the route", as the group
-- quests): its level at least QUEST_RED_LEVELS over the player's, as the quest log colors it red. Its level, or nil.
Lay.QUEST_RED_LEVELS = 5
local function KnownNumber(v) return type(v) == "number" and not (ns.IsSecret and ns.IsSecret(v)) end
-- A quest's level in the log (its difficulty level, as the log colors it), or nil.
function Lay.QuestLevel(id)
  local Q = C_QuestLog
  if not (Q and id) then return nil end
  if Q.GetQuestDifficultyLevel then
    local ok, n = pcall(Q.GetQuestDifficultyLevel, id)
    if ok and KnownNumber(n) and n > 0 then return n end
  end
  if Q.GetLogIndexForQuestID and Q.GetInfo then
    local ok, i = pcall(Q.GetLogIndexForQuestID, id)
    local info = ok and i and not (ns.IsSecret and ns.IsSecret(i)) and Q.GetInfo(i)
    if type(info) == "table" and KnownNumber(info.level) and info.level > 0 then return info.level end
  end
  return nil
end
local function PlayerLevel()
  local ok, me = pcall(UnitLevel or error, "player")
  return ok and KnownNumber(me) and me > 0 and me or nil
end
function Lay.QuestRed(id)
  local lvl, me = Lay.QuestLevel(id), PlayerLevel()
  if not (lvl and me) then return nil end
  return lvl - me >= Lay.QUEST_RED_LEVELS and lvl or nil
end
-- Quest marks on uiMap `mapID`: { { x, y, cont, kind, name }, ... }
local function QuestMarks(mapID, st)
  local c = questCache[mapID]
  local now = GetTime()
  if c and now - c.t < Lay.QUEST_TTL then return c.marks end
  local marks = {}
  local function add(u, v, kind, name, questID)
    local x, y, cont = Lay.MapToWorld(mapID, u, v)
    if x then marks[#marks + 1] = { x, y, cont, kind, name, questID } end
  end
  local direct = false
  local Q = C_QuestLog
  if Q and Q.GetQuestsOnMap then
    direct = true
    for _, q in ipairs(Q.GetQuestsOnMap(mapID) or {}) do
      local complete = Q.IsComplete and Q.IsComplete(q.questID)
      add(q.x, q.y, complete and "turnin" or "objective", QuestTitle(q.questID), q.questID)
    end
  end
  if not direct then
    for _, p in ipairs(seenPins[mapID] or {}) do add(p[2], p[3], p[1], p[4]) end
  end
  questCache[mapID] = { t = now, marks = marks }
  return marks
end

-- Fallback for clients without the quest APIs: remember the quest pins the world map
-- shows (read-only), per map, for this session.
local function ScrapeWorldMap()
  local wm = WorldMapFrame
  if not (wm and wm.EnumerateAllPins and wm.GetMapID) then return end
  local mapID = wm:GetMapID()
  if not mapID then return end
  local list = {}
  for pin in wm:EnumerateAllPins() do
    local tmpl = pin.pinTemplate or ""
    if tmpl:find("Quest") and pin.GetPosition then
      local u, v = pin:GetPosition()
      if u and v then
        if not tmpl:find("Offer") then -- your quests only
          list[#list + 1] = { pin.isComplete and "turnin" or "objective", u, v, pin.questID and QuestTitle(pin.questID) or nil }
        end
      end
    end
  end
  seenPins[mapID] = list
  questCache[mapID] = nil
  Lay.lastTemplates = Lay.lastTemplates or {}
  for pin in wm:EnumerateAllPins() do Lay.lastTemplates[pin.pinTemplate or "?"] = true end
end

---------------------------------------------------------------------------
-- Quest objective areas (the shapes the minimap and world map outline)
---------------------------------------------------------------------------
-- The game gives no outline data, but it can say whether a point on a map is inside a
-- quest's area (C_Minimap.IsInsideQuestBlob, or the world map's QuestPOIFrame widget).
-- Each area is traced once in the background: a coarse grid over the zone finds it, a
-- finer grid over its box gives the shape, marching squares turn that into an outline.
-- Cached per quest until its objectives change.

Lay.AREA_COARSE = 72 -- samples across the whole zone (finding the areas)
Lay.AREA_PAD = 2 -- coarse cells added around what was found, for the fine pass
Lay.AREA_GROW_MAX = 12 -- times a fine pass's box grows where the inside reaches its edge (then traced as it is)
Lay.AREA_STEP_YD = 5 -- fine sampling step
Lay.AREA_FINE_MIN, Lay.AREA_FINE_MAX = 40, 200 -- fine samples per side
Lay.AREA_SMOOTH = 2 -- rounds of corner cutting on the traced outline
Lay.AREA_SIMPLIFY = 0.35 -- grid cells: points closer than this to the line are dropped
Lay.AREA_BUDGET_MS = 2 -- tracing time per frame

-- Outline of a sampled shape: inside(i, j) for i = 0..nu-1, j = 0..nv-1 (outside the grid
-- counts as outside). Returns segments { i1, j1, i2, j2, ... } in grid units (edge midpoints).
function Lay.Outline(inside, nu, nv)
  local o = Lay.OutlineStart(inside, nu, nv)
  Lay.OutlineStep(o)
  return o.out
end
-- The same a few columns at a time (a quest area's trace, within the frame's budget: a 200 x 200 trace finished in one
-- go ran 60-80 ms on the slow client's clock, 1.4.12): Lay.OutlineStep(o, deadline, now) until it returns true, then
-- o.out. (Each sample read once a column, and a table only for a square the outline crosses.)
function Lay.OutlineStart(inside, nu, nv)
  return { inside = inside, nu = nu, nv = nv, i = -1, out = {}, n = 0, px = {}, py = {} }
end
function Lay.OutlineStep(o, deadline, now)
  local inside, nu, nv, out, px, py = o.inside, o.nu, o.nv, o.out, o.px, o.py
  local function at(i, j)
    if i < 0 or j < 0 or i >= nu or j >= nv then return false end
    return inside(i, j) and true or false
  end
  local n = o.n
  while o.i <= nu - 1 do
    local i = o.i
    local a, b = at(i, -1), at(i + 1, -1)
    for j = -1, nv - 1 do
      -- corners a (i, j), b (i+1, j), c (i+1, j+1), d (i, j+1); crossing points on the
      -- edges whose two corners differ, in order ab, bc, cd, da
      local c, d = at(i + 1, j + 1), at(i, j + 1)
      if a ~= b or b ~= c or c ~= d then
        local m = 0
        if a ~= b then m = m + 1 px[m], py[m] = i + 0.5, j end
        if b ~= c then m = m + 1 px[m], py[m] = i + 1, j + 0.5 end
        if c ~= d then m = m + 1 px[m], py[m] = i + 0.5, j + 1 end
        if d ~= a then m = m + 1 px[m], py[m] = i, j + 0.5 end
        for k = 1, m - 1, 2 do
          out[n + 1], out[n + 2], out[n + 3], out[n + 4] = px[k], py[k], px[k + 1], py[k + 1]
          n = n + 4
        end
      end
      a, b = d, c
    end
    o.i = i + 1
    if deadline and now() > deadline then break end
  end
  o.n = n
  return o.i > nu - 1
end

-- The inside of a sampled shape as world rectangles (asked 2026-10-08: a faint fill in each quest area, so being inside
-- one shows at any zoom): each row's runs of inside samples, a run carried on down the rows while it stays the same
-- (few rectangles: a circle 40 samples across is about 40). inside(i, j) as for Outline; toWorld(u, v) gives the world
-- (x, y) of grid point (u, v) (sample i spans u = i .. i + 1). Flat { x1, y1, x2, y2, ... } (each rectangle's two
-- corners, x1 <= x2, y1 <= y2), or nil when empty.
function Lay.FillRects(inside, nu, nv, toWorld)
  local f = Lay.FillStart(inside, nu, nv, toWorld)
  Lay.FillStep(f)
  return f.result
end
-- The same a few rows at a time, as Lay.OutlineStep: Lay.FillStep(f, deadline, now) until it returns true, then f.result.
function Lay.FillStart(inside, nu, nv, toWorld)
  return { inside = inside, nu = nu, nv = nv, toWorld = toWorld, j = 0, out = {}, open = {} }
end
function Lay.FillStep(f, deadline, now)
  local inside, nu, nv, toWorld = f.inside, f.nu, f.nv, f.toWorld
  local out, open = f.out, f.open -- (open: [i0 .. ":" .. i1] = { i0, i1, j0 } still going)
  local function close(r, j1)
    local xa, ya = toWorld(r[1], r[3])
    local xb, yb = toWorld(r[2] + 1, j1)
    if xa and xb then
      out[#out + 1], out[#out + 2] = math.min(xa, xb), math.min(ya, yb)
      out[#out + 1], out[#out + 2] = math.max(xa, xb), math.max(ya, yb)
    end
  end
  while f.j <= nv do
    local j = f.j
    local now_ = {}
    if j < nv then
      local i = 0
      while i < nu do
        if inside(i, j) then
          local i0 = i
          while i + 1 < nu and inside(i + 1, j) do i = i + 1 end
          now_[i0 .. ":" .. i] = { i0, i }
        end
        i = i + 1
      end
    end
    for k, r in pairs(open) do
      if not now_[k] then
        close(r, j)
        open[k] = nil
      end
    end
    for k, r in pairs(now_) do
      if not open[k] then open[k] = { r[1], r[2], j } end
    end
    f.j = j + 1
    if deadline and now() > deadline then break end
  end
  if f.j <= nv then return false end
  f.result = #out > 0 and out or nil
  return true
end

-- Douglas-Peucker: the points of polyline `pts` needed to stay within `eps` of it.
-- (`pause`, when given: called now and then, Lay.Smooth's)
local function Simplify(pts, eps, pause)
  local n = #pts
  if n < 3 then return pts end
  local keep = { [1] = true, [n] = true }
  local stack = { { 1, n } }
  while #stack > 0 do
    if pause then pause() end
    local seg = table.remove(stack)
    local i0, i1 = seg[1], seg[2]
    local a, b = pts[i0], pts[i1]
    local vx, vy = b[1] - a[1], b[2] - a[2]
    local L2 = vx * vx + vy * vy
    local best, bi = -1, nil
    for i = i0 + 1, i1 - 1 do
      local p = pts[i]
      local d
      if L2 == 0 then
        d = (p[1] - a[1]) ^ 2 + (p[2] - a[2]) ^ 2
      else
        local cross = (p[1] - a[1]) * vy - (p[2] - a[2]) * vx
        d = cross * cross / L2
      end
      if d > best then best, bi = d, i end
    end
    if bi and best > eps * eps then
      keep[bi] = true
      stack[#stack + 1] = { i0, bi }
      stack[#stack + 1] = { bi, i1 }
    end
  end
  local out = {}
  for i = 1, n do if keep[i] then out[#out + 1] = pts[i] end end
  return out
end

-- Join outline segments into loops and round them off (Chaikin corner cutting, `rounds`
-- times), so a grid-traced outline doesn't look like stairs. Returns segments again.
-- `pause`, when given, is called now and then (a quest area's trace runs this in a coroutine that yields there when the
-- frame's budget is spent: a big area's took 40 ms on the slow client's clock, 1.4.12).
function Lay.Smooth(segs, rounds, pause)
  local function key(x, y) return string.format("%.3f,%.3f", x, y) end
  local nbr, pos = {}, {}
  for k = 1, #segs - 3, 4 do
    if pause and k % 128 == 1 then pause() end
    local a, b = key(segs[k], segs[k + 1]), key(segs[k + 2], segs[k + 3])
    pos[a], pos[b] = { segs[k], segs[k + 1] }, { segs[k + 2], segs[k + 3] }
    nbr[a] = nbr[a] or {}
    nbr[b] = nbr[b] or {}
    table.insert(nbr[a], b)
    table.insert(nbr[b], a)
  end
  local used, out = {}, {}
  local function edgeKey(a, b) return a < b and (a .. "|" .. b) or (b .. "|" .. a) end
  for start in pairs(nbr) do
    for _, first in ipairs(nbr[start]) do
      if not used[edgeKey(start, first)] then
        -- walk a loop (or an open chain) from start
        local chain, prev, cur = { pos[start] }, start, first
        used[edgeKey(start, first)] = true
        local closed = false
        while true do
          if pause and #chain % 128 == 0 then pause() end
          chain[#chain + 1] = pos[cur]
          if cur == start then
            closed = true
            break
          end
          local nxt
          for _, n in ipairs(nbr[cur]) do
            if not used[edgeKey(cur, n)] then nxt = n break end
          end
          if not nxt then break end
          used[edgeKey(cur, nxt)] = true
          prev, cur = cur, nxt
        end
        local pts = chain
        if closed then table.remove(pts) end -- last == first
        for _ = 1, rounds do
          if pause then pause() end
          local n = #pts
          if n < 3 then break end
          local nxtPts = {}
          local last = closed and n or n - 1
          if not closed then nxtPts[1] = pts[1] end
          for i = 1, last do
            local p, q = pts[i], pts[i % n + 1]
            nxtPts[#nxtPts + 1] = { 0.75 * p[1] + 0.25 * q[1], 0.75 * p[2] + 0.25 * q[2] }
            nxtPts[#nxtPts + 1] = { 0.25 * p[1] + 0.75 * q[1], 0.25 * p[2] + 0.75 * q[2] }
          end
          if not closed then nxtPts[#nxtPts + 1] = pts[n] end
          pts = nxtPts
        end
        -- drop points that barely bend the line (keeps drawing cheap)
        if closed and #pts > 3 then pts[#pts + 1] = pts[1] end -- simplify as an open chain
        pts = Simplify(pts, Lay.AREA_SIMPLIFY, pause)
        if closed and #pts > 3 then table.remove(pts) end
        local n = #pts
        for i = 1, closed and n or n - 1 do
          local p, q = pts[i], pts[i % n + 1]
          out[#out + 1], out[#out + 2], out[#out + 3], out[#out + 4] = p[1], p[2], q[1], q[2]
        end
      end
    end
  end
  return out
end

local poiFrame
local function POIHit(mapID, questID, u, v)
  if not poiFrame then
    poiFrame = CreateFrame("QuestPOIFrame", nil, UIParent)
    poiFrame:SetSize(2048, 2048) -- the shape may be rasterised at the frame's size
    poiFrame:SetPoint("CENTER")
    poiFrame:SetAlpha(0)
    if poiFrame.SetFillAlpha then poiFrame:SetFillAlpha(0) end
    if poiFrame.SetBorderAlpha then poiFrame:SetBorderAlpha(0) end
    poiFrame:EnableMouse(false)
  end
  if poiFrame.map ~= mapID then
    poiFrame:SetMapID(mapID)
    poiFrame.map, poiFrame.drawn = mapID, nil
  end
  if poiFrame.drawn ~= questID then
    poiFrame:DrawNone()
    poiFrame:DrawBlob(questID, true)
    poiFrame.drawn = questID
  end
  local r = poiFrame:UpdateMouseOverTooltip(u, v)
  return r == questID or r == true
end

-- Ways to ask "is (u, v) on map `mapID` inside quest `q`'s area?"; the first that answers
-- sensibly (inside at a quest's map icon, outside far away) is used.
local HITTERS = {
  { "IsInsideQuestBlob(q, u, v)", function(m, q, u, v) return C_Minimap.IsInsideQuestBlob(q, u, v) end },
  { "IsInsideQuestBlob(q, x, y)", function(m, q, u, v)
    local x, y = Lay.MapToWorld(m, u, v)
    return x and C_Minimap.IsInsideQuestBlob(q, x, y)
  end },
  { "QuestPOIFrame", POIHit },
}
local hitter -- chosen HITTERS entry (retried every 30 s until one works)
Lay.hitterName = nil

-- Inside: true, false, or nil when the game hides the answer (a secret value, in combat): no answer, not "outside"
-- (read as outside, a trace then came out empty or with holes, and stayed so: an area that didn't draw in the live
-- game, 2026-10-08)
local function Hit(h, m, q, u, v)
  local ok, r = pcall(h[2], m, q, u, v)
  if ok and ns.IsSecret and ns.IsSecret(r) then return nil end
  return ok and r and true or false
end
Lay.HIDDEN_WAIT = 1 -- seconds: tracing waits this long after a hidden answer

-- In combat the game hides what the hit tests return (secret values): every spot would
-- read as outside, and areas traced then would come out empty. Tracing (and choosing the
-- hit test) waits until combat ends; areas already traced keep working (QuestsAt uses the
-- outlines, not the game).
local function InCombat()
  return InCombatLockdown and InCombatLockdown() or false
end

-- The game only loads quest area shapes for "the map the quest POIs are for" (what the
-- world map last showed). Tracing points it at the job's map (not while the world map is
-- open on another map) and puts it back when the queue is done: switching it is not cheap,
-- so it happens once per job, not every frame.
local poiPrev -- the map to restore, while switched
local function UsePOIMap(mapID)
  local Q = C_QuestLog
  if not (Q.SetMapForQuestPOIs and Q.GetMapForQuestPOIs) then return true end
  local cur = Q.GetMapForQuestPOIs()
  if cur == mapID then return true end
  if WorldMapFrame and WorldMapFrame:IsShown() then return false end -- don't fight the open map
  if poiPrev == nil then poiPrev = cur or false end
  Q.SetMapForQuestPOIs(mapID)
  return true
end

local function RestorePOIMap()
  if poiPrev ~= nil then
    if poiPrev and C_QuestLog.SetMapForQuestPOIs then C_QuestLog.SetMapForQuestPOIs(poiPrev) end
    poiPrev = nil
  end
end

local function WithPOIMap(mapID, fn, ...)
  UsePOIMap(mapID)
  local ok, a, b = pcall(fn, ...)
  RestorePOIMap()
  if not ok then error(a, 0) end
  return a, b
end

-- One quest's area hidden or shown by the player (item 202, Kooki3z 2026-12-01: "allow shift-left click to
-- disable/enable the quest area just for that one quest"): Shift-click its objective icon on the map. Its outline and
-- shading go, and (1.4.6, item 215, Kooki3z 2026-12-03: "also stop tracking that quest in these places, just route as if
-- player isn't in the quest's area") the area stops counting: Lay.AreaContains and Lay.QuestsAt leave it out, so no "In
-- the quest area" in the directions or under the arrow, no blue arrow or "!" quest line, no guide in-area hold, no
-- Quest Route area stop, no tooltip when hovered on the map; routed as if the player weren't in it. Shown again, all
-- back. Saved per character by quest (ns.CharDB().hiddenQuestAreas), let go once the quest leaves the log.
local function HiddenAreas(make)
  local cdb = ns.CharDB and ns.CharDB()
  if not cdb then return nil end
  if make and type(cdb.hiddenQuestAreas) ~= "table" then cdb.hiddenQuestAreas = {} end
  return type(cdb.hiddenQuestAreas) == "table" and cdb.hiddenQuestAreas or nil
end
function Lay.QuestAreaHidden(questID)
  local t = questID and HiddenAreas(false)
  return t and t[questID] and true or false
end
-- Turned the other way; true when it's hidden now.
function Lay.ToggleQuestArea(questID)
  if not questID then return false end
  local t = HiddenAreas(true)
  if not t then return false end
  t[questID] = (not t[questID]) or nil
  Lay.version = Lay.version + 1
  Lay.areaGen = Lay.areaGen + 1 -- (its parts gone or back: Lay.QuestAreaSpots)
  if ns.Nav and ns.Nav.QuestAreasChanged then ns.Nav.QuestAreasChanged() end -- (counted again, or not, at once)
  local cqa = Lay.CQA()
  if cqa then -- (its drawing too: Lay.CQA)
    Lay.cqaHidden[questID] = t[questID]
    pcall(cqa.SetHidden, questID, t[questID] and true or false)
  end
  return t[questID] and true or false
end

-- Colorized Quest Areas (1.4.13, Kooki3z: "if players have colorized quest area addon installed, have that addon do the
-- drawing, just support the additional things like right clicking the area for more info, option to hide it"): a
-- standalone addon that colors each quest's area on the game's world map and minimap, through its public API (the
-- global ColorizedQuestAreas, API 1 since its 0.1.9). While it's loaded and on, it draws the areas on the game's own
-- world map, ours not (QuestPanel's QP.MapTick); our hover lines go in its tooltip and our right-click and Shift-click
-- work on its areas; a quest's area hidden here is hidden there too; our own maps (the GPS map, the square, the GPS map
-- in the world map, where it steps aside) keep drawing ours in its colors (GPSFrame's G.QuestAreaTints). Off, missing,
-- or older than API 1: all as before. Lay.CQA_API: the API version needed.
Lay.CQA_API = 1
-- Its API while it's loaded, new enough and on; else nil. Asked only as the maps draw or tick (no per-frame work).
function Lay.CQA()
  local c = rawget(_G, "ColorizedQuestAreas")
  if type(c) ~= "table" or type(c.IsActive) ~= "function" or (tonumber(c.apiVersion) or 0) < Lay.CQA_API then
    return nil
  end
  local ok, on = pcall(c.IsActive)
  if not (ok and on == true) then return nil end
  if Lay.cqaSynced ~= c then Lay.CQASyncHidden(c) end
  return c
end
-- The areas hidden here hidden there, the ones shown again here shown there (its hidden list lasts a session: given on
-- first sight, and again when ours was swapped as a whole, the tutorial's Lay.cqaSynced = nil).
Lay.cqaHidden = {} -- [questID] = true: hidden there by us
function Lay.CQASyncHidden(c)
  Lay.cqaSynced = c
  local t = HiddenAreas(false) or {}
  for id in pairs(Lay.cqaHidden) do
    if not t[id] then pcall(c.SetHidden, id, false) end
  end
  Lay.cqaHidden = {}
  for id in pairs(t) do
    Lay.cqaHidden[id] = true
    pcall(c.SetHidden, id, true)
  end
end
-- Its color for quest `questID` as { r, g, b } (one table per quest while the color stays: what's drawn compares
-- them), or nil.
Lay.cqaTints = {}
function Lay.CQAColor(c, questID)
  local ok, r, g, b = pcall(c.Color, questID)
  if not (ok and type(r) == "number" and type(g) == "number" and type(b) == "number") then return nil end
  local t = Lay.cqaTints[questID]
  if not (t and t[1] == r and t[2] == g and t[3] == b) then
    t = { r, g, b }
    Lay.cqaTints[questID] = t
  end
  return t
end
-- Its generation (a number that moves when its colors, areas or settings may have), or nil without it.
function Lay.CQAGeneration(c)
  if not (c and type(c.Generation) == "function") then return nil end
  local ok, v = pcall(c.Generation)
  return ok and v or nil
end
-- (the quests no longer in the log let go: their areas would show again if picked up again)
function Lay.PruneHiddenAreas()
  local t = HiddenAreas(false)
  if not t or next(t) == nil then return end
  local inLog = {}
  for _, id in ipairs(Lay.LogQuests()) do inLog[id] = true end
  if not next(inLog) then return end -- (the log not read yet: nothing let go)
  for id in pairs(t) do
    if not inLog[id] then
      t[id] = nil
      if Lay.cqaHidden and Lay.cqaHidden[id] and Lay.cqaSynced then -- (and shown again in Colorized Quest Areas)
        Lay.cqaHidden[id] = nil
        pcall(Lay.cqaSynced.SetHidden, id, false)
      end
    end
  end
end

-- (API 28, 1.4.10) Another addon's "only these quests" on the map (Api.lua's ShowOnlyQuests / ReleaseFilter): per
-- owner, { [questID] = true }, never saved. Only what the map draws (quest icons, areas and their tooltips): never the
-- route, nor what the directions count. A quest shows when any owner's list has it; a mark with no questID (the world
-- map's pins read on old clients) doesn't while a filter is on.
Lay.questFilters = {}
function Lay.SetQuestFilter(owner, set)
  Lay.questFilters[owner] = set
  Lay.version = Lay.version + 1 -- (drawn again)
end
function Lay.QuestShown(questID)
  if next(Lay.questFilters) == nil then return true end
  if not questID then return false end
  for _, set in pairs(Lay.questFilters) do
    if set[questID] then return true end
  end
  return false
end

-- The quests in the log (not headers): { questID, ... }.
function Lay.LogQuests()
  local Q, out = C_QuestLog, {}
  if not (Q and Q.GetNumQuestLogEntries and Q.GetInfo) then return out end
  for i = 1, (Q.GetNumQuestLogEntries()) or 0 do
    local info = Q.GetInfo(i)
    if info and not info.isHeader and info.questID and info.questID > 0 then out[#out + 1] = info.questID end
  end
  return out
end

-- A way that answers sensibly: inside somewhere on the map for one of the quests (at its
-- icon, or anywhere on a rough grid: an icon needn't be inside its area), and outside at
-- the far corner from there. L.hitterNote says what was tried (for /agps debug).
Lay.HITTER_GRID = 16
Lay.HITTER_QUESTS = 8
-- Stops for the quest log (the quest route button): each open quest's objective spot and
-- each finished quest's turn-in, from the maps' quest pins (the map you're on first, then
-- every zone), else the quest's next waypoint. Returns stops { x, y, cont, name } and
-- { todo = n, turnin = n, missing = { title, ... } }.
-- The zone a map is in (a city's: the zone around it), for "only this zone".
function Lay.ZoneOf(id)
  local m = id and ns.Maps and ns.Maps[id]
  if m and m.zoneParent then return m.zoneParent end
  return id
end

-- Whether a quest in the log is one the player tracks (`questTrackedOnly`): the quests Questie's tracker shows when
-- it's on (with its "Auto Track Quests" every quest but the ones untracked, else just the ones tracked: its quests
-- show there with the game's quest log's track box empty), else the game's own quest watch.
function Lay.QuestTracked(id)
  local qdb = type(_G.Questie) == "table" and type(_G.Questie.db) == "table" and _G.Questie.db
  local prof, char = qdb and qdb.profile, qdb and qdb.char
  if type(prof) == "table" and type(char) == "table" and prof.trackerEnabled then
    if prof.autoTrackQuests then
      return not (char.AutoUntrackedQuests and char.AutoUntrackedQuests[id]) and true or false
    end
    return (char.TrackedQuests and char.TrackedQuests[id]) and true or false
  end
  local Q = C_QuestLog
  local function known(v) return v ~= nil and not (ns.IsSecret and ns.IsSecret(v)) end
  if Q and Q.GetQuestWatchType then
    local ok, w = pcall(Q.GetQuestWatchType, id)
    return ok and known(w) or false
  end
  if Q and Q.IsQuestWatched then
    local ok, w = pcall(Q.IsQuestWatched, id)
    return ok and known(w) and w and true or false
  end
  if IsQuestWatched and GetQuestLogIndexByID then
    local i = GetQuestLogIndexByID(id)
    return i and i > 0 and IsQuestWatched(i) and true or false
  end
  return true -- (no way to tell: every quest)
end

-- Dungeon quests (1.4.9, Kooki3z: a quest whose objective is inside a dungeon routes to that dungeon's entrance, the
-- instance's portal in the open world; never the objective's own spot, a point inside, nor the dungeon's map). This
-- client has no dungeon maps (its UiMap table: zones, continents and cities only), so the game gives such a quest no
-- spot (the quest route said "no location found") or one on the zone's map by the way in; a stop a few yards off
-- Ragefire Chasm's portal took the land sealed under the Cleft of Shadow's floor for its height (N.GuessStopZ) and the
-- route never settled (a player's report on 1.4.8, Orgrimmar). Which quests: Data/DungeonQuests.lua (`agps
-- dungeon-quests --write`, dungeonquests.py: every spawn of what the quest asks for is in that one instance; its
-- turn-in, ns.DungeonTurnIns, whoever takes it is), else, for an objective, the quest log's header the quest is under
-- being a dungeon's or raid's name (WoW Forever's own quests the data hasn't) with no spot of the game's or one
-- within QUEST_HEADER_NEAR_YD of its way in. The stop is at the way in (Lay.DungeonEntrance: the one of its part, by a
-- spot inside, for a dungeon with several), its portal's height (Nav's Copy, N.EntrancePortalAt). The player inside
-- that instance: as before (the game's own spot, if any).
Lay.QUEST_HEADER_NEAR_YD = 150

-- Quest `id`'s dungeon: its level (Data/Instances.lua's) and a spot inside it (or nil), from the shipped data;
-- `complete`: where it's turned in. Nil when not a dungeon's.
function Lay.QuestDungeon(id, complete)
  local t = complete and ns.DungeonTurnIns or ns.DungeonQuests
  local row = t and id and t[id]
  if row and ns.Instances and ns.Instances[row[1]] then return row[1], row[2], row[3] end
  return nil
end

-- A dungeon's or raid's level by its name as the quest log's headers show it (the client's language, or English), or
-- nil. "The Deadmines" and "Deadmines" alike.
local function PlainName(s)
  s = type(s) == "string" and s:lower():gsub("^%s+", ""):gsub("%s+$", "") or nil
  return s and (s:gsub("^the ", "")) or nil
end
function Lay.InstanceNamed(title)
  local want = PlainName(title)
  if not want or want == "" then return nil end
  for lvl, info in pairs(ns.Instances or {}) do
    if PlainName(info.name) == want or PlainName(ns.InstanceName and ns.InstanceName(lvl)) == want then return lvl end
  end
  return nil
end

-- The quest log's quests under a dungeon's or raid's header: { [questID] = level }.
function Lay.QuestLogDungeons()
  local Q, out = C_QuestLog, {}
  if not (Q and Q.GetNumQuestLogEntries and Q.GetInfo) then return out end
  local lvl
  for i = 1, (Q.GetNumQuestLogEntries()) or 0 do
    local info = Q.GetInfo(i)
    if info and info.isHeader then
      lvl = Lay.InstanceNamed(info.title)
    elseif info and lvl and info.questID and info.questID > 0 then
      out[info.questID] = lvl
    end
  end
  return out
end

-- Instance `lvl`'s way in on a continent: the one of its part holding spot (ix, iy) inside (the instance's own yards:
-- the entrance's 4th and 5th values), else the one nearest the player's (pcont, px, py), else the first; a raid's
-- through another instance its spot on the continent (`ghost`). { cont, x, y, wing, name } or nil.
function Lay.DungeonEntrance(lvl, ix, iy, pcont, px, py)
  local info = ns.Instances and ns.Instances[lvl]
  if not info then return nil end
  local best, bd
  for _, e in ipairs(info.ghost and { info.ghost } or info.entrances or {}) do
    if not (ns.CityLevels and ns.CityLevels[e[1]] and ns.CityLevels[e[1]].instance) then -- (not one inside another)
      local d
      if ix and iy and e[4] and e[5] and not info.ghost then
        d = (e[4] - ix) ^ 2 + (e[5] - iy) ^ 2
      elseif px and pcont and Geo.Base(pcont) == e[1] then
        d = (e[2] - px) ^ 2 + (e[3] - py) ^ 2
      else
        d = math.huge
      end
      if not bd or d < bd then best, bd = e, d end
    end
  end
  if not best then return nil end
  local wing = not info.ghost and best[7] or nil
  return { cont = best[1], x = best[2], y = best[3], wing = wing, name = ns.InstanceName and ns.InstanceName(lvl, wing)
    or info.name }
end

-- `onlyZone`: just the quests whose spot is in the zone the player is in (counts.elsewhere:
-- how many were left out). `onlyTracked`: just the quests the player tracks (Lay.QuestTracked;
-- counts.untracked: how many were left out). `onlyIDs` (questID -> true; API 25's QuestStopsFor): just those quests,
-- the others not counted at all. counts.missingIDs: the missing ones' questIDs, in the same order as `missing`.
function Lay.QuestStops(onlyZone, onlyTracked, onlyIDs)
  local Q = C_QuestLog
  local out, placed = {}, {}
  local counts = { todo = 0, turnin = 0, missing = {}, missingIDs = {}, elsewhere = 0, untracked = 0 }
  local myZone = onlyZone and Lay.ZoneOf(C_Map and C_Map.GetBestMapForUnit and C_Map.GetBestMapForUnit("player"))
  if not Q then return out, counts end
  local wanted = {}
  for _, id in ipairs(Lay.LogQuests()) do
    if onlyIDs and not onlyIDs[id] then -- (not asked for: left out, not counted)
    elseif not onlyTracked or Lay.QuestTracked(id) then wanted[id] = true else counts.untracked = counts.untracked + 1 end
  end
  local function secret(v) return ns.IsSecret and ns.IsSecret(v) end
  -- (the city levels' own maps: a pin there is down in the city)
  local cityMap = {}
  for lc, l in pairs(ns.CityLevels or {}) do if l.map then cityMap[l.map] = lc end end
  -- (a dungeon's quest: its way in, Lay.QuestDungeon; `x`, `y` on `cont` the game's spot for it, if any)
  local inDungeons, playerIn, pcont, px, py
  local function entranceFor(id, complete, cont, x, y)
    local lvl, ix, iy = Lay.QuestDungeon(id, complete)
    if not lvl and not complete then
      inDungeons = inDungeons or Lay.QuestLogDungeons()
      lvl = inDungeons[id]
      if lvl and x then -- (a header's dungeon, with a spot of the game's: only one by its way in)
        local near
        for _, e in ipairs(ns.Instances[lvl].entrances or {}) do
          if Geo.Base(cont) == e[1] and (e[2] - x) ^ 2 + (e[3] - y) ^ 2 <= Lay.QUEST_HEADER_NEAR_YD ^ 2 then near = true end
        end
        if not near then lvl = nil end
      end
    end
    if not lvl then return nil end
    if playerIn == nil then
      playerIn = ns.Nav and ns.Nav.CurrentInstance and ns.Nav.CurrentInstance() or false
      px, py, pcont = Geo.PlayerWorld()
    end
    if playerIn == lvl then return nil end -- (inside it: as before)
    local e = Lay.DungeonEntrance(lvl, ix, iy, pcont, px, py)
    if e then e.lvl = lvl end
    return e
  end
  local put
  local function add(id, mapID, u, v)
    local x, y, cont = Lay.MapToWorld(mapID, u, v)
    if not x or secret(x) then return end
    if cityMap[mapID] and Lay.CityLevelAt(cont, x, y) == cityMap[mapID] then cont = cityMap[mapID] end
    local complete = Q.IsComplete and Q.IsComplete(id)
    if secret(complete) then complete = false end
    local e = entranceFor(id, complete, cont, x, y)
    if e then x, y, cont = e.x, e.y, e.cont end
    put(id, x, y, cont, complete, e)
  end
  put = function(id, x, y, cont, complete, e)
    if myZone then
      -- (the zone the ground there is in, Data/Zones.lua; zones' map outlines overlap: by them a
      -- Tirisfal spot by its eastern edge could be in Western Plaguelands)
      local R = ns.Router
      local at = R and R.ZoneAt and R.ZoneAt(Geo.Base(cont), x, y) or 0
      if at == 0 then at = ns.GPS and ns.GPS.LocateWorld and ns.GPS.LocateWorld(Geo.Base(cont), x, y) end
      if Lay.ZoneOf(at) ~= myZone then
        placed[id] = true -- (found, just not here)
        counts.elsewhere = counts.elsewhere + 1
        return
      end
    end
    local title = QuestTitle(id) or string.format(L["Quest %d"], id)
    local name = complete and string.format(L["Turn in: %s"], title) or title
    if e then
      -- (at a dungeon's way in: its portal's height (Nav's Copy, N.EntrancePortalAt), no area, no NPC of its own)
      out[#out + 1] = { x = x, y = y, cont = cont, name = name .. " (" .. e.name .. ")", questRoute = true, quest = id,
        turnin = complete and true or nil, dungeon = e.lvl }
    else
      -- (its quest, asked 2026-10-06: done by the quest, not by getting there; Nav.QuestStopDone)
      out[#out + 1] = { x = x, y = y, cont = cont, name = name, questRoute = true,
        quest = id, turnin = complete and true or nil, z = (ns.Nav and ns.Nav.SpawnZ and ns.Nav.SpawnZ(cont, x, y)) or Lay.QuestNpcZ(id, cont, x, y), -- (its NPC's floor, if known)
        parts = not complete and Lay.QuestAreaSpots(id) or nil } -- (its area's other parts: Nav.OrderStops picks one)
      Lay.AtQuestNpc(out[#out]) -- (a turn-in: at the NPC who takes it, its height and Target button)
    end
    placed[id] = true
    if complete then counts.turnin = counts.turnin + 1 else counts.todo = counts.todo + 1 end
  end
  local maps = {}
  local here = C_Map and C_Map.GetBestMapForUnit and C_Map.GetBestMapForUnit("player")
  for id, m in pairs(ns.Maps or {}) do
    if m.type == 3 and m.bounds and id ~= here then maps[#maps + 1] = id end
  end
  -- (the map you're on first, then cities' own maps: a quest in a city is found there
  -- before on the zone around it, which can't tell the city from the ground above it)
  table.sort(maps, function(a, b)
    local ca, cb = cityMap[a] and 0 or 1, cityMap[b] and 0 or 1
    if ca ~= cb then return ca < cb end
    return a < b
  end)
  -- (the map you're on next, after the cities' own; asked 2026-10-06: up in Tirisfal, Undercity's quests were found on
  -- Tirisfal's map first, their stops up on the surface over the NPCs, and the route led there, outside the city)
  if here and ns.Maps and ns.Maps[here] and not cityMap[here] then
    local at = 1
    while maps[at] and cityMap[maps[at]] do at = at + 1 end
    table.insert(maps, at, here)
  elseif here and cityMap[here] then
    table.insert(maps, 1, here) -- (in a city: its own map first, as before)
  end
  if Q.GetQuestsOnMap then
    for _, mapID in ipairs(maps) do
      UsePOIMap(mapID)
      for _, q in ipairs(Q.GetQuestsOnMap(mapID) or {}) do
        if wanted[q.questID] and not placed[q.questID] and q.x and not secret(q.x) then add(q.questID, mapID, q.x, q.y) end
      end
    end
    RestorePOIMap()
  end
  for _, id in ipairs(Lay.LogQuests()) do
    if wanted[id] then -- (not the ones left out as not tracked)
      if not placed[id] and Q.GetNextWaypoint then
        local mapID, u, v = Q.GetNextWaypoint(id)
        if mapID and u and v and ns.Maps and ns.Maps[mapID] then add(id, mapID, u, v) end
      end
      if not placed[id] then -- (no spot from the game: a dungeon's quest at its way in)
        local complete = Q.IsComplete and Q.IsComplete(id)
        if secret(complete) then complete = false end
        local e = entranceFor(id, complete)
        if e then put(id, e.x, e.y, e.cont, complete, e) end
      end
      if not placed[id] then
        counts.missing[#counts.missing + 1] = QuestTitle(id) or string.format(L["Quest %d"], id)
        counts.missingIDs[#counts.missingIDs + 1] = id
      end
    end
  end
  return out, counts
end

local function ChooseHitter(mapID, quests)
  return WithPOIMap(mapID, function()
    local G = Lay.HITTER_GRID
    for _, h in ipairs(HITTERS) do
      for n, q in ipairs(quests) do
        if n > Lay.HITTER_QUESTS then break end
        local spots = {}
        if q.x then spots[1] = { q.x, q.y } end
        for k = 0, G * G - 1 do spots[#spots + 1] = { (k % G + 0.5) / G, (math.floor(k / G) + 0.5) / G } end
        for _, sp in ipairs(spots) do
          local u, v = sp[1], sp[2]
          if Hit(h, mapID, q.questID, u, v) then
            if not Hit(h, mapID, q.questID, u > 0.5 and 0.01 or 0.99, v > 0.5 and 0.01 or 0.99) then
              Lay.hitterName = h[1]
              Lay.hitterNote = string.format("chosen on map %d with quest %d", mapID, q.questID)
              return h
            end
            break -- inside everywhere: not a real answer, next quest
          end
        end
      end
    end
    Lay.hitterNote = string.format("none answered on map %d (%d quests, %s)", mapID, #quests,
      InCombat() and "in combat" or "out of combat")
  end)
end

Lay.AREA_VERSION = 4 -- bump to retrace cached areas after changing the tracer (4: boxes grown, 1.4.12)
-- Small areas (a circle of a few dozen yards) can fall between the coarse samples: then
-- the ground around the quest's map icon and around the player is sampled closely, and a
-- quest with no area found is looked for again around the player every AREA_EMPTY_RETRY s.
Lay.AREA_LOCAL_CELLS = 3 -- coarse cells each way around the icon / the player
Lay.AREA_LOCAL_SUB = 5 -- samples per coarse cell there
Lay.AREA_EMPTY_RETRY = 60

-- The player's spot on uiMap `mapID` (u, v in 0..1), or nil when not on it.
local function PlayerUV(mapID)
  local pos = C_Map.GetPlayerMapPosition and C_Map.GetPlayerMapPosition(mapID, "player")
  if not pos then return nil end
  local u, v
  if pos.GetXY then u, v = pos:GetXY() else u, v = pos.x, pos.y end
  if u and v and u > 0 and u < 1 and v > 0 and v < 1 then return u, v end
end
Lay.PlayerUV = PlayerUV
local areas = {} -- ["map:quest"] = { sig, cont, segs = { x1, y1, x2, y2, ... } world } (segs nil while tracing)
local jobs = {} -- queue of { key, map, quest, sig, phase, ... }

local function ObjectivesSig(questID)
  local parts = { Lay.AREA_VERSION }
  local list = C_QuestLog.GetQuestObjectives and C_QuestLog.GetQuestObjectives(questID)
  for _, o in ipairs(list or {}) do parts[#parts + 1] = o.finished and "1" or "0" end
  return table.concat(parts)
end

-- One step of the current tracing job, within the time budget. Returns true while busy.
local function TraceStep(deadline, now)
  local job = jobs[1]
  if not job then return false end
  local h = hitter
  local function done(segs, cont, fill)
    -- bounding box, so areas out of view are skipped without looking at their segments
    local bb
    for k = 1, #segs - 1, 2 do
      local x, y = segs[k], segs[k + 1]
      if not bb then bb = { x, y, x, y } else
        bb[1], bb[2], bb[3], bb[4] = math.min(bb[1], x), math.min(bb[2], y), math.max(bb[3], x), math.max(bb[4], y)
      end
    end
    areas[job.key] = { sig = job.sig, cont = cont, segs = segs, bbox = bb, fill = fill,
      emptyAt = #segs == 0 and GetTime() or nil }
    Lay.version = Lay.version + 1 -- something new to draw
    Lay.areaGen = Lay.areaGen + 1
    table.remove(jobs, 1)
  end
  -- the fine grid: the found box plus a margin, sampled every AREA_STEP_YD
  local function Fine()
    local N = Lay.AREA_COARSE
    local P = Lay.AREA_PAD
    job.fu0, job.fu1 = math.max(0, (job.u0 - P) / N), math.min(1, (job.u1 + 1 + P) / N)
    job.fv0, job.fv1 = math.max(0, (job.v0 - P) / N), math.min(1, (job.v1 + 1 + P) / N)
    local b = ns.Maps[job.map].bounds
    local function count(span, yards)
      return math.max(Lay.AREA_FINE_MIN, math.min(Lay.AREA_FINE_MAX, math.ceil(span * yards / Lay.AREA_STEP_YD)))
    end
    job.mu = count(job.fu1 - job.fu0, b[4] - b[2]) -- u runs east-west (world Y)
    job.mv = count(job.fv1 - job.fv0, b[3] - b[1]) -- v runs north-south (world X)
    job.phase, job.k, job.grid = "fine", 0, {}
  end
  -- close look around the icon and the player (small areas the coarse pass stepped over)
  if job.phase == "local" then
    local N = Lay.AREA_COARSE
    local M = 2 * Lay.AREA_LOCAL_CELLS * Lay.AREA_LOCAL_SUB
    if not job.centers then
      job.centers = {}
      if job.px and not job.nearPlayerOnly then job.centers[#job.centers + 1] = { job.px, job.py } end
      local pu, pv = PlayerUV(job.map)
      if pu then job.centers[#job.centers + 1] = { pu, pv } end
      job.k = 0
    end
    while job.k < #job.centers * M * M do
      local c = job.centers[math.floor(job.k / (M * M)) + 1]
      local r = job.k % (M * M)
      local u = c[1] + ((r % M + 0.5) / M * 2 - 1) * Lay.AREA_LOCAL_CELLS / N
      local v = c[2] + ((math.floor(r / M) + 0.5) / M * 2 - 1) * Lay.AREA_LOCAL_CELLS / N
      local hit = u > 0 and u < 1 and v > 0 and v < 1 and Hit(h, job.map, job.quest, u, v)
      if hit == nil then return "hidden" end -- (asked again later, this sample too)
      job.k = job.k + 1
      if hit then
        local ci, cj = math.floor(u * N), math.floor(v * N)
        job.u0, job.u1, job.v0, job.v1 = ci, ci, cj, cj
        Fine()
        return true
      end
      if now() > deadline then return true end
    end
    done({}, nil)
    return true
  end
  if job.phase == "coarse" then
    local N = Lay.AREA_COARSE
    while job.k < N * N do
      local i, j = job.k % N, math.floor(job.k / N)
      local hit = Hit(h, job.map, job.quest, (i + 0.5) / N, (j + 0.5) / N)
      if hit == nil then return "hidden" end
      if hit then
        job.u0, job.u1 = math.min(job.u0 or i, i), math.max(job.u1 or i, i)
        job.v0, job.v1 = math.min(job.v0 or j, j), math.max(job.v1 or j, j)
      end
      job.k = job.k + 1
      if now() > deadline then return true end
    end
    if not job.u0 then
      -- too small for the coarse grid? look closely around the quest's icon and the player
      local hit = job.px and Hit(h, job.map, job.quest, job.px, job.py)
      if hit == nil and job.px then return "hidden" end
      if hit then
        local ci, cj = math.floor(job.px * N), math.floor(job.py * N)
        job.u0, job.u1, job.v0, job.v1 = ci, ci, cj, cj
      else
        job.phase = "local"
        return true
      end
    end
    Fine()
    return true
  end
  local MU, MV = job.mu, job.mv
  local du, dv = (job.fu1 - job.fu0) / MU, (job.fv1 - job.fv0) / MV
  while job.k < MU * MV do
    local i, j = job.k % MU, math.floor(job.k / MU)
    local hit = Hit(h, job.map, job.quest, job.fu0 + (i + 0.5) * du, job.fv0 + (j + 0.5) * dv)
    if hit == nil then return "hidden" end
    job.grid[job.k] = hit
    job.k = job.k + 1
    if now() > deadline then return true end
  end
  -- the samples made into the outline and the fill, a few columns and rows a step (Lay.OutlineStep, Lay.FillStep)
  local g = job.grid
  -- (the inside up against the box's edge, not the map's: the area goes on past it. Grown that way and traced again;
  -- 1.4.12, Kooki3z by Bal'lal Ruins: "sometimes quest area is cut off", a straight edge with the quest's mobs past it.
  -- The box was the coarse finds plus AREA_PAD cells, or one cell round a hit of the close look round the player)
  -- (looked at once, before the sliced outline starts: a grown box starts its grid, and so its outline, over)
  if not job.outline and (job.grows or 0) < Lay.AREA_GROW_MAX then
    local N, P = Lay.AREA_COARSE, Lay.AREA_PAD + 1
    local w, e, nn, sth = false, false, false, false
    for i = 0, MU - 1 do
      if g[i] then nn = true end
      if g[(MV - 1) * MU + i] then sth = true end
    end
    for j = 0, MV - 1 do
      if g[j * MU] then w = true end
      if g[j * MU + MU - 1] then e = true end
    end
    w, e = w and job.fu0 > 0, e and job.fu1 < 1
    nn, sth = nn and job.fv0 > 0, sth and job.fv1 < 1
    if w or e or nn or sth then
      local fu0, fu1, fv0, fv1 = job.fu0, job.fu1, job.fv0, job.fv1
      if w then fu0 = math.max(0, fu0 - P / N) end
      if e then fu1 = math.min(1, fu1 + P / N) end
      if nn then fv0 = math.max(0, fv0 - P / N) end
      if sth then fv1 = math.min(1, fv1 + P / N) end
      job.grows = (job.grows or 0) + 1
      job.fu0, job.fu1, job.fv0, job.fv1 = fu0, fu1, fv0, fv1
      local b = ns.Maps[job.map].bounds
      local function count(span, yards)
        return math.max(Lay.AREA_FINE_MIN, math.min(Lay.AREA_FINE_MAX, math.ceil(span * yards / Lay.AREA_STEP_YD)))
      end
      job.mu, job.mv = count(fu1 - fu0, b[4] - b[2]), count(fv1 - fv0, b[3] - b[1])
      job.k, job.grid = 0, {}
      return true
    end
  end
  local function inside(i, j) return g[j * MU + i] end
  job.outline = job.outline or Lay.OutlineStart(inside, MU, MV)
  if not Lay.OutlineStep(job.outline, deadline, now) then return true end
  job.fill = job.fill or Lay.FillStart(inside, MU, MV, function(u, v)
    return Lay.MapToWorld(job.map, job.fu0 + u * du, job.fv0 + v * dv)
  end)
  if not Lay.FillStep(job.fill, deadline, now) then return true end
  if not job.smooth then
    job.smooth = coroutine.create(function()
      return Lay.Smooth(job.outline.out, Lay.AREA_SMOOTH, function()
        if job.now() > job.deadline then coroutine.yield() end
      end)
    end)
  end
  job.now, job.deadline = now, deadline
  local ok, raw = coroutine.resume(job.smooth)
  if not ok then error(raw, 0) end
  if coroutine.status(job.smooth) ~= "dead" then return true end
  local segs, cont = {}, nil
  for k = 1, #raw, 2 do
    local x, y, c = Lay.MapToWorld(job.map, job.fu0 + (raw[k] + 0.5) * du, job.fv0 + (raw[k + 1] + 0.5) * dv)
    segs[k], segs[k + 1], cont = x, y, c
  end
  done(segs, cont, job.fill.result)
  return true
end

-- Finish every queued trace now (tests, /agps debug).
function Lay.TraceAll()
  if not hitter then return end
  while jobs[1] do
    UsePOIMap(jobs[1].map)
    if TraceStep(math.huge, function() return 0 end) == "hidden" then break end
  end
  RestorePOIMap()
end

-- Called every frame (Init): trace in the background, a couple of milliseconds a frame.
local function OnUpdate()
  if Lay.questLogDue then Lay.ApplyQuestLog() end -- (the quest log's events of this frame, once: Lay.OnQuestLogUpdate)
  if not hitter or not jobs[1] then
    RestorePOIMap()
    return
  end
  if InCombat() then return end -- see InCombat
  if Lay.hiddenAt and GetTime() - Lay.hiddenAt < Lay.HIDDEN_WAIT then return end -- (hidden still: a moment)
  if not UsePOIMap(jobs[1].map) then return end -- wait until the world map closes
  local now = debugprofilestop
  local t0 = now()
  -- (its share of the frame's total for every background job, Scheduler.lua)
  local Sched = ns.Sched
  local deadline = t0 + (Sched and Sched.Grant("areas", Lay.AREA_BUDGET_MS) or Lay.AREA_BUDGET_MS)
  while jobs[1] and now() < deadline do
    local map = jobs[1].map
    if TraceStep(deadline, now) == "hidden" then
      Lay.hiddenAt = GetTime()
      break
    end
    if jobs[1] and jobs[1].map ~= map and not UsePOIMap(jobs[1].map) then break end
  end
  if Sched then Sched.Spent("areas", now() - t0, jobs[1] ~= nil) end
  if ns.PerfEnd then ns.PerfEnd("quest area tracing", t0) end
end

-- Whether (x, y) is inside a traced outline (flat segments x1, y1, x2, y2, ...): even-odd
-- rule, counting the outline's crossings of a ray going +Y from the point.
function Lay.InsideOutline(segs, x, y)
  local inside = false
  for k = 1, #segs - 3, 4 do
    local x1, y1, x2, y2 = segs[k], segs[k + 1], segs[k + 2], segs[k + 3]
    if (x1 > x) ~= (x2 > x) then
      local yc = y1 + (x - x1) / (x2 - x1) * (y2 - y1)
      if yc > y then inside = not inside end
    end
  end
  return inside
end

-- Whether quest `questID`'s traced area contains (x, y) on continent `cont` (an area the player hid: never, item 215).
function Lay.AreaContains(questID, cont, x, y)
  if Lay.QuestAreaHidden(questID) then return false end
  local a = areas["q:" .. questID]
  if not (a and a.segs and a.cont and #a.segs > 0) then return false end
  local qx, qy = Geo.ToContinent(cont, x, y, a.cont)
  return qx ~= nil and Lay.InsideOutline(a.segs, qx, qy)
end

-- A quest's area in separate parts (asked 2026-11-07: Quest Route led to the north one while the same quest's area
-- was also by another quest's stop, the better way round): a spot inside each part, the parts at least AREA_PART_GAP
-- yards apart (from the traced areas' fill rectangles: those touching, or closer than that, are one part; the spot
-- the middle of the part's largest rectangle, so inside it). { { x, y, cont }, ... } biggest part first; nil for an
-- area in one part, or none traced yet.
Lay.AREA_PART_GAP = 40
-- (1.4.12, Kooki3z: "these 2 areas are the same quest but routing only goes to the quest icon, we need to consider
-- either area that is closest") Worked out once per change of the traced areas (Lay.areaGen), not on every look: the
-- map asks for each quest on every redraw of its areas (Lay.QuestMultiArea) and the route about once a second
-- (Nav.CheckQuestParts). `all`: an area in one part too ({ one spot }), for a stop whose part is gone.
Lay.partCache = { gen = -1, parts = {}, all = {} }
local function Rects(questID)
  local rects, id = {}, tostring(questID)
  for key, a in pairs(areas) do
    if a.fill and a.cont and key:match(":(%d+)$") == id then
      for k = 1, #a.fill - 3, 4 do
        rects[#rects + 1] = { a.fill[k], a.fill[k + 1], a.fill[k + 2], a.fill[k + 3], a.cont }
      end
    end
  end
  return rects
end
function Lay.QuestAreaSpots(questID, all)
  if not questID or Lay.QuestAreaHidden(questID) then return nil end -- (hidden: no area, item 215)
  local c = Lay.partCache
  if c.gen ~= Lay.areaGen then c.gen, c.parts, c.all = Lay.areaGen, {}, {} end
  local t = all and c.all or c.parts
  local v = t[questID]
  if v == nil then
    v = Lay.AreaParts(Rects(questID), all) or false
    t[questID] = v
  end
  return v or nil
end
-- Whether quest `questID`'s area is traced (something found, not hidden): its parts (Lay.QuestAreaSpots) are known,
-- one or more; else they aren't known yet (the map not drawn there since a /reload), and a stop keeps the ones it had.
function Lay.QuestAreaKnown(questID)
  if not questID or Lay.QuestAreaHidden(questID) then return false end
  local a = areas["q:" .. questID]
  return (a and a.fill and a.cont and #a.fill > 0) and true or false
end
-- Whether the quest's area is in two parts or more (drawn in its own light color, GPSFrame's G.QuestAreaTints).
function Lay.QuestMultiArea(questID)
  return Lay.QuestAreaSpots(questID) ~= nil
end
-- The open quests with a traced area (something found), on any map, by quest id: each one given a color of its own by
-- the map (GPSFrame's G.QuestAreaTints; 1.4.12: "they all should get a unique color, 1 area or not"). Hidden ones and
-- another addon's filtered-out ones too (not drawn, their colors kept). Only when the areas are drawn again.
function Lay.AreaQuests()
  local out, seen = {}, {}
  local Q = C_QuestLog
  for key, a in pairs(areas) do
    local id = tonumber(key:match(":(%d+)$"))
    if id and not seen[id] and a.segs and #a.segs > 0 and not (Q.IsComplete and Q.IsComplete(id))
      and not (Q.IsOnQuest and not Q.IsOnQuest(id)) then
      seen[id] = true
      out[#out + 1] = id
    end
  end
  table.sort(out)
  return out
end
-- The parts of an area from its fill rectangles { { x1, y1, x2, y2, cont }, ... }, as QuestAreaSpots (`single`: an
-- area in one part too)
function Lay.AreaParts(rects, single)
  if #rects < (single and 1 or 2) then return nil end
  local g = Lay.AREA_PART_GAP
  local part, n = {}, 0
  for i = 1, #rects do
    if not part[i] then
      n = n + 1
      part[i] = n
      local stack = { i }
      while #stack > 0 do
        local a = rects[table.remove(stack)]
        for j = 1, #rects do
          local b = rects[j]
          if not part[j] and b[5] == a[5] and b[1] <= a[3] + g and a[1] <= b[3] + g and b[2] <= a[4] + g
            and a[2] <= b[4] + g then
            part[j] = n
            stack[#stack + 1] = j
          end
        end
      end
    end
  end
  if n < (single and 1 or 2) then return nil end
  local best, size = {}, {}
  for i, r in ipairs(rects) do
    local p, area = part[i], (r[3] - r[1]) * (r[4] - r[2])
    size[p] = (size[p] or 0) + area
    if not best[p] or area > best[p][2] then best[p] = { r, area } end
  end
  local out = {}
  for p = 1, n do
    local r = best[p][1]
    out[#out + 1] = { x = (r[1] + r[3]) / 2, y = (r[2] + r[4]) / 2, cont = r[5], size = size[p] }
  end
  table.sort(out, function(a, b) return a.size > b.size end)
  return out
end

-- Quests whose traced area contains (x, y) on continent `cont` (the maps' areas as
-- drawn): { questID, ... }. Uses the outlines, so it costs no game calls.
-- (an area the player hid left out, item 215: no tooltip when hovered either)
function Lay.QuestsAt(cont, x, y)
  local out, seen = {}, {}
  for key, a in pairs(areas) do
    if a.segs and a.cont and #a.segs > 0 then
      local qx, qy = Geo.ToContinent(cont, x, y, a.cont)
      local questID = tonumber(key:match(":(%d+)$"))
      local Q = C_QuestLog
      local active = questID and not (Q.IsComplete and Q.IsComplete(questID))
        and not (Q.IsOnQuest and not Q.IsOnQuest(questID)) -- finished or abandoned: not drawn either
      if qx and active and not seen[questID] and not Lay.QuestAreaHidden(questID)
        and Lay.InsideOutline(a.segs, qx, qy) then
        seen[questID] = true
        out[#out + 1] = questID
      end
    end
  end
  return out
end

-- A quest's title and objectives: title, { { text, finished }, ... } (text as the quest
-- log shows it, e.g. "Vile Familiar slain: 3/8").
function Lay.QuestObjectives(questID)
  local out = {}
  local list = C_QuestLog.GetQuestObjectives and C_QuestLog.GetQuestObjectives(questID)
  for _, o in ipairs(list or {}) do
    if o.text and o.text ~= "" then out[#out + 1] = { text = o.text, finished = o.finished and true or false } end
  end
  return QuestTitle(questID), out
end

-- Add a quest to a tooltip like the minimap does: title, then its objectives.
function Lay.AddQuestToTooltip(tip, questID)
  tip:AddLine(QuestTitle(questID) or string.format(L["Quest %d"], questID), 1, 0.82, 0)
  local list = C_QuestLog.GetQuestObjectives and C_QuestLog.GetQuestObjectives(questID)
  for _, o in ipairs(list or {}) do
    if o.text and o.text ~= "" then
      if o.finished then tip:AddLine("- " .. o.text, 0.5, 0.5, 0.5) else tip:AddLine("- " .. o.text, 1, 1, 1) end
    end
  end
end

Lay.AREA_LIST_TTL = 2 -- seconds
local areaLists = {} -- [mapID] = { t, quests } (cleared on quest log changes)

-- Quest area outlines near (cx, cy) on `cont`: flat { x1, y1, x2, y2, ... } in `cont`
-- coordinates. Starts tracing areas not known yet.
function Lay.Areas(cont, cx, cy, reach, mapIDs)
  local out = {}
  Lay.EachArea(cont, cx, cy, reach, mapIDs, function(x1, y1, x2, y2)
    out[#out + 1], out[#out + 2], out[#out + 3], out[#out + 4] = x1, y1, x2, y2
  end)
  return out
end

-- Same, calling fn(x1, y1, x2, y2, questID) per outline segment (no tables: called every redraw), and
-- `fillFn(x1, y1, x2, y2, questID)`, when given, per rectangle of each area's inside (L.FillRects: two opposite
-- corners) near the view.
function Lay.EachArea(cont, cx, cy, reach, mapIDs, fn, fillFn)
  local Q = C_QuestLog
  if not (Q and Q.GetQuestsOnMap) then return end
  local seenMap = {}
  for _, mapID in ipairs(mapIDs) do
    if mapID and not seenMap[mapID] and ns.Maps and ns.Maps[mapID] then
      seenMap[mapID] = true
      -- the map's open quests and their objective state, refreshed every AREA_LIST_TTL
      local c = areaLists[mapID]
      if not c or GetTime() - c.t > Lay.AREA_LIST_TTL then
        c = { t = GetTime(), quests = {} }
        Lay.PruneHiddenAreas()
        local listed = {}
        for _, q in ipairs(Q.GetQuestsOnMap(mapID) or {}) do
          listed[q.questID] = true
          if not (Q.IsComplete and Q.IsComplete(q.questID)) then
            q.sig = ObjectivesSig(q.questID)
            c.quests[#c.quests + 1] = q
          end
        end
        -- the log's other open quests too: an area can be on this map without the quest's
        -- icon being here (e.g. "enter the Dead Fields"); no icon, so they're looked for
        -- over the whole map, then closely around the player
        for _, id in ipairs(Lay.LogQuests()) do
          if not listed[id] and not (Q.IsComplete and Q.IsComplete(id)) then
            c.quests[#c.quests + 1] = { questID = id, sig = ObjectivesSig(id) }
          end
        end
        areaLists[mapID] = c
      end
      local quests = c.quests
      if not hitter and #quests > 0 and GetTime() - (Lay.hitterTried or -100) > 30 and not InCombat() then
        Lay.hitterTried = GetTime()
        hitter = ChooseHitter(mapID, quests)
      end
      if hitter then
        for _, q in ipairs(quests) do
          -- per quest, not per map: outlines are in world coordinates, so one traced on
          -- another map (the zone, a city) is drawn right away here too
          local key = "q:" .. q.questID
          local sig = q.sig
          local a = areas[key]
          local retry = a and a.emptyAt and not a.tracing and GetTime() - a.emptyAt > Lay.AREA_EMPTY_RETRY
          if retry then
            -- none found yet: look again around where the player is now (close look only)
            a.tracing = true
            jobs[#jobs + 1] = { key = key, map = mapID, quest = q.questID, sig = sig, phase = "local", k = 0,
              nearPlayerOnly = true }
          elseif not a or a.sig ~= sig then
            if not (a and a.tracing) then
              -- re-traced in the background: the old outline stays drawn until then (all of it,
              -- its bounding box too, or it wouldn't be drawn at all)
              areas[key] = { sig = sig, tracing = true, segs = a and a.segs, cont = a and a.cont, bbox = a and a.bbox,
                fill = a and a.fill }
              jobs[#jobs + 1] = { key = key, map = mapID, quest = q.questID, sig = sig, phase = "coarse", k = 0,
                px = q.x, py = q.y }
            end
          end
          a = areas[key]
          local segs, bb = a and a.segs, a and a.bbox
          -- (drawn: fillFn is the map's drawing only; an area the player hid isn't drawn, item 202)
          if fillFn and (Lay.QuestAreaHidden(q.questID) or not Lay.QuestShown(q.questID)) then segs, bb = nil, nil end
          local fill = fillFn and segs and a and a.fill
          if fill and a.cont then
            for k = 1, #fill - 3, 4 do
              local x1, y1, x2, y2 = fill[k], fill[k + 1], fill[k + 2], fill[k + 3]
              if a.cont ~= cont then
                x1, y1 = Geo.ToContinent(a.cont, x1, y1, cont)
                x2, y2 = Geo.ToContinent(a.cont, x2, y2, cont)
              end
              if x1 and x2 and x2 >= cx - reach and x1 <= cx + reach and y2 >= cy - reach and y1 <= cy + reach then
                fillFn(x1, y1, x2, y2, q.questID)
              end
            end
          end
          if segs and a.cont and bb then
            if a.cont == cont then
              -- the usual case: no conversion; skip the whole area when it's out of view
              if bb[3] >= cx - reach and bb[1] <= cx + reach and bb[4] >= cy - reach and bb[2] <= cy + reach then
                for k = 1, #segs - 3, 4 do
                  local x1, y1 = segs[k], segs[k + 1]
                  if math.abs(x1 - cx) <= reach and math.abs(y1 - cy) <= reach then
                    fn(x1, y1, segs[k + 2], segs[k + 3], q.questID)
                  end
                end
              end
            else
              for k = 1, #segs - 3, 4 do
                local x1, y1 = Geo.ToContinent(a.cont, segs[k], segs[k + 1], cont)
                local x2, y2 = Geo.ToContinent(a.cont, segs[k + 2], segs[k + 3], cont)
                if x1 and x2 and math.abs(x1 - cx) <= reach and math.abs(y1 - cy) <= reach then
                  fn(x1, y1, x2, y2, q.questID)
                end
              end
            end
          end
        end
      end
    end
  end
end

---------------------------------------------------------------------------
-- What to draw
---------------------------------------------------------------------------

local nodeIcons = {} -- kind -> gathering spell icon
Lay.itemIcons = {} -- node name -> its item's icon (L.NODE_ITEMS), once the game gave it

-- The icons learned from what gathering gave (account-wide): { [node name] = { icon = file id or path, item = name } }.
local function LootIcons()
  local db = ns.db
  if not db then return nil end
  db.nodeItems = db.nodeItems or {}
  return db.nodeItems
end

-- A node's item icon (asked 2026-11-06): its item's bag icon (L.NODE_ITEMS), else the one learned from its loot, else
-- nil.
function Lay.NodeItemIcon(name)
  if not name then return nil end
  local icon = Lay.itemIcons[name]
  if icon then return icon end
  local id = Lay.NodeItemID(name)
  if id then
    icon = (C_Item and C_Item.GetItemIconByID and C_Item.GetItemIconByID(id)) or (GetItemIcon and GetItemIcon(id))
    if icon then
      Lay.itemIcons[name] = icon
      return icon
    end
  end
  local learned = LootIcons()
  local e = learned and learned[name]
  return e and e.icon or nil
end

-- A node's icon: what gathering it gives (L.NodeItemIcon), else its kind's (the gathering spell's), or nil.
function Lay.NodeIcon(kind, name)
  local item = Lay.NodeItemIcon(name)
  if item then return item end
  local icon = nodeIcons[kind]
  if icon == nil then
    icon = SpellIcon(Lay.GATHER_SPELLS[kind]) or false
    nodeIcons[kind] = icon
  end
  return icon or nil
end

-- The loot window just after a gathering cast on node `name`: the first item in it is what that node gives, its icon
-- the node's on the map from now (account-wide, kept; for a node with no item in L.NODE_ITEMS: WoW Forever's own).
-- `slots` = { { icon, item name, quest item? }, ... } in the loot's order. Returns the icon learned, or nil.
function Lay.OnGatherLoot(name, slots)
  if not name or not Lay.NodeKind(name) or Lay.NodeItemID(name) then return nil end
  local learned = LootIcons()
  if not learned or learned[name] then return nil end
  for _, s in ipairs(slots or {}) do
    local icon, item = s[1], s[2]
    if icon and not s[3] and (type(icon) == "number" or type(icon) == "string") then
      learned[name] = { icon = icon, item = type(item) == "string" and item or nil }
      Lay.version = Lay.version + 1
      if ns.GPS and ns.GPS.Redraw then ns.GPS.Redraw() end
      return icon
    end
  end
  return nil
end

-- Whether Questie is loaded: its global table, else the game's own word (C_AddOns.IsAddOnLoaded, or the older
-- IsAddOnLoaded). Asked each time, never kept: Questie loaded after us is seen on the next draw (and Core.lua bumps
-- Lay.version at its ADDON_LOADED so the drawn icons are gathered again).
function Lay.QuestieLoaded()
  if type(rawget(_G, "Questie")) == "table" then return true end
  local AO = rawget(_G, "C_AddOns")
  local asks = { type(AO) == "table" and AO.IsAddOnLoaded or false, rawget(_G, "IsAddOnLoaded") or false }
  for i = 1, 2 do
    local f = asks[i]
    if type(f) == "function" then
      local ok, on = pcall(f, "Questie")
      if ok and on then return true end
    end
  end
  return false
end

-- Questie shows the turn-ins itself (its "?" over the quest giver), and its icons are on the GPS map (OtherPins, option
-- otherAddonPins) or on the game's minimap under the GPS map's square: ours left out, or each showed twice (reported
-- 2026-11-21 by players with Questie). Its objectives stay ours: those are areas and spots, Questie's are its NPCs and
-- items. The one rule for every map (asked 2026-12-02 with a screenshot of Brill on the world map, ours beside
-- Questie's: "just like on the GPS map, hide our '?' when questie is installed to prevent duplicates"). `where`:
-- "worldmap" (the GPS map laid over the game's world map window: Questie's pins are on that window's own canvas, over
-- ours) and "minimap" (our icons on the game's minimap, where Questie puts its own): Questie loaded is enough. Else
-- (the GPS map's window, the minimap square, the extra window, the center map): only where Questie's icons show on it
-- too, copied there (OtherPins) or on the game's minimap under the square. Quest areas, routes and stops never change.
-- (`st`, `g`: the map's own window's layers and the map, 1.4.16; the GPS map's by default)
function Lay.QuestieTurnIns(where, st, g)
  if not Lay.QuestieLoaded() then return false end
  if where == "worldmap" or where == "minimap" then return true end
  local OP, G = ns.OtherPins, g or ns.GPS
  if OP and OP.On and OP.On(st, G) then return true end
  return G and G.MinimapMode and G.MinimapMode() and true or false
end

-- Map Layers' Quest turn-ins (?) (1.4.15, Kooki3z: "a toggle in map layers to show this icon regardless if questie is
-- installed or not (off by default when questie is installed)"): setting `layerQuestTurnins`. "auto", its default till
-- the player flips it: on without Questie, off with it (ours left out where Questie shows its own, Lay.QuestieTurnIns,
-- as before). Flipped, it's the player's: true, ours on every map with Questie or not; false, on none. Kept as set.
Lay.TURNINS_AUTO = "auto"
-- Whether the layer reads as on (its toggle, its Options box): the player's choice, else on unless Questie is loaded.
function Lay.TurnInsSet(st)
  local v = st and st.layerQuestTurnins
  if v == true or v == false then return v end
  return not Lay.QuestieLoaded()
end
-- Whether our turn-ins are drawn on map `where` (Lay.QuestieTurnIns' `where`): the player's choice, else auto's rule.
-- (asked once a gather, not once a mark)
function Lay.TurnInsShown(where, st, g)
  local v = st and st.layerQuestTurnins
  if v == true or v == false then return v end
  return not Lay.QuestieTurnIns(where, st, g)
end

-- Marks near (cx, cy) on continent `cont`, within `reach` yards: { { x, y, icon, name, note,
-- size, r, g, b }, ... } in `cont` coordinates. mapIDs: uiMaps to ask for quests.
-- `level`: the player's level when the view is theirs (a city's own places, down in it,
-- show only while on that city's level). `questsOnly`: the quests' marks alone (the seamless map's world stage).
-- The mailboxes on continent `cont` (1.4.11, item 273, Kooki3z 2026-12-10: "add mailbox locations"): Data/CraftStations.lua's
-- "p" entries (`agps craft-stations`: the server's mailboxes the data volunteers saw too, and the volunteers' opened
-- ones), { { x, y, z }, ... }. Read once a continent: no work per frame.
Lay.MAILBOX_ICON = "Interface\\Minimap\\Tracking\\Mailbox" -- (the game's minimap tracking icon for one)
Lay.mailboxes = {}
function Lay.Mailboxes(cont)
  local got = Lay.mailboxes[cont]
  if got then return got end
  got = {}
  local packed = ns.CraftStations and ns.CraftStations[cont]
  if packed then
    for x, y, z in tostring(packed):gmatch("p,%d+,([%-%d%.]+),([%-%d%.]+),([%-%d%.]+)") do
      got[#got + 1] = { tonumber(x), tonumber(y), tonumber(z) }
    end
  end
  Lay.mailboxes[cont] = got
  return got
end

-- `shown` (optional): { quests, city, herbs, ore, mailboxes = false } leaves that kind out (GPSFrame's G.IconKinds: past the zoom it
-- shows out to, asked 2026-11-14). `where` (optional): the map they're for, "worldmap" or "minimap" (Lay.QuestieTurnIns)
-- A herb or ore down in a cave (Kooki3z 2026-12-11: "for nodes in caves even outside of farming routing being set, set
-- those to 50% opacity as well"): over a cave's own grid (Data/Caves.lua, Router's R.InCaveGrid; not a capital's floors)
-- and down in it there (R.CaveDown). The map's icon, the world map's and the minimap's at CAVE_NODE_ALPHA; hover and
-- clicks as ever. Each node looked up once (`node`: its own table, Lay.caveMemo), never per draw; asked again only when
-- the continent's laid grids change (Passability's ns.CityHalls[cont], as its own index).
Lay.CAVE_NODE_ALPHA = 0.5
Lay.caveMemo = {} -- ([cont] = { keys = ns.CityHalls[cont], n = #keys, at = { [node] = true / false } (weak) })
local function CaveLookup(cont, x, y)
  local R = ns.Router
  if not (R and R.InCaveGrid and R.CaveDown) then return false end
  local ok, inGrid = pcall(R.InCaveGrid, cont, x, y)
  if not (ok and inGrid) then return false end
  local ok2, down = pcall(R.CaveDown, cont, x, y)
  return ok2 and down and true or false
end
-- (1.4.11, inside and outside, InsideFade.lua: half on the other side of a cave's mouth from the player. Out of a cave,
-- or the player's side not known yet: the cave's nodes at CAVE_NODE_ALPHA, as above; inside one, the open air's.)
function Lay.CaveNodeAlpha(cave)
  local IF = ns.InsideFade
  local inside = IF and IF.ON and IF.side
  if inside then return cave and 1 or Lay.CAVE_NODE_ALPHA end
  return cave and Lay.CAVE_NODE_ALPHA or 1
end
function Lay.NodeInCave(cont, x, y, node)
  if not (cont and x and y) then return false end
  if not node then return CaveLookup(cont, x, y) end
  local keys = ns.CityHalls and ns.CityHalls[cont]
  local m = Lay.caveMemo[cont]
  if not (m and m.keys == keys and m.n == (keys and #keys or 0)) then
    m = { keys = keys, n = keys and #keys or 0, at = setmetatable({}, { __mode = "k" }) }
    Lay.caveMemo[cont] = m
  end
  local v = m.at[node]
  if v == nil then
    v = CaveLookup(cont, x, y)
    m.at[node] = v
  end
  return v
end

-- The nodes of `list` shown on the map (Lay.NodeShown, Lay.IsNode), in its order: made once for the list and what
-- picks them (the Herbs and Ore layers, Find Herbs and Ore's filter, Available and the skill, Lay.version: a pick, a
-- skill up), `list` itself when every one shows. A map redraw looked at each node near its view for them: with a few
-- picked from Kooki3z's 7,300 on Kalimdor, ~1,350 looked at for 5 shown, 16 ms of a 43 ms frame panning the map with
-- a controller on the slow client (1.4.12 perf sweep).
-- (a list of at most SHOWN_SCAN_MAX: its near ones looked for along it, Lay.Marks; past that by the grid, NodesNear)
Lay.SHOWN_SCAN_MAX = 1500
-- (made in a background job, the clock looked at every this many nodes, nil returned till it's whole: the map draws no
-- herbs or ore meanwhile, a few frames, then redraws with them. Made in one go, Kooki3z's 7,300 were ~17.5 ms of the
-- first redraw on the slow client, twice at login (the skill read after the first), the multi-stop sweep's 41 ms
-- frame; made a slice a redraw with those near looked at one by one meanwhile, thousands at the world map's zoom, still
-- 5-8 ms of the world map's first frame and the Shopping List's; 1.4.12. 0: in one go)
Lay.SHOWN_BUILD_STEP = 64
do
  -- [list] = { [kinds] = { out, and what it was made for } }: one for each pick of Herbs and Ore (1.4.16: each map window
  -- has its own layers, and a window with Ore hidden didn't make the other's list again at each redraw)
  local shownMemo = setmetatable({}, { __mode = "k" })
  function Lay.ShownNodes(list, st, kinds, filter)
    if type(list) ~= "table" then return {} end
    local n = #list
    local avail = Lay.AvailableOnly(st)
    local ranks = avail and Lay.SkillRanks() or nil
    local rh, ro = ranks and ranks.herb or 0, ranks and ranks.ore or 0
    local herb, ore = kinds.herb and true or false, kinds.ore and true or false
    local byKinds = shownMemo[list]
    if not byKinds then
      byKinds = {}
      shownMemo[list] = byKinds
    end
    local kk = (herb and 2 or 0) + (ore and 1 or 0)
    local m = byKinds[kk]
    if not (m and m.n == n and m.last == list[n] and m.herb == herb and m.ore == ore and m.filter == filter
        and m.v == Lay.version and m.avail == avail and m.rh == rh and m.ro == ro) then
      m = { out = {}, at = 0, n = n, last = list[n], herb = herb, ore = ore, filter = filter, v = Lay.version,
        avail = avail, rh = rh, ro = ro }
      byKinds[kk] = m
    end
    if m.whole then return m.out end
    local function build(pause)
      local out, R = m.out, ns.Router
      for i = m.at + 1, n do
        if m.whole then return end -- (made meanwhile by a caller out of a job)
        local d = list[i]
        if Lay.NodeShown(d[3], d[4], st, kinds, filter) and Lay.IsNode(d) then out[#out + 1] = d end
        m.at = i
        if pause and i % pause == 0 and R.SliceOver() and ns.CanYield() then coroutine.yield() end
      end
      if m.whole then return end -- (made meanwhile by a caller out of a job)
      if #out == n then m.out = list end -- (every one: the list itself, its grid kept, NodesNear)
      m.whole = true
    end
    local step, R = Lay.SHOWN_BUILD_STEP, ns.Router
    if step and step > 0 and R and R.Background and R.WARM and not R.SYNC_WALKS and R.SliceOver and ns.CanYield
        and not ns.CanYield() then
      if not m.queued then -- (its own key: a job for an older pick runs on to its own memo, unused)
        m.queued = R.Background("shownnodes:" .. tostring(m), function() build(step) return true end) or nil
      end
      return nil -- (the map's redraw when it's done: a job done redraws it)
    end
    build(nil)
    return m.out
  end
end

-- The city locations' marks of `cont` (and level `level`): each its put()'s arguments in Lay.Marks. Kept till
-- Lay.version, the faction or the saved data change: worked out each redraw, a continent's places (their heights,
-- names and icons looked up, each against the guards' saved ones) were ~8 ms of the world map's first redraw on the
-- slow client (1.4.12 sweep). `later` (the map's redraws): not kept yet, worked out in a background job of the
-- Router's, pausing in its slices, and the map drawn again once it's in; the last ones (that continent's) or none
-- meanwhile. Worked out in the frame, the first redraw of the Shopping List and multi-stop routes had ~4.6 ms of it
do
  local memo
  local NONE = {}
  Lay.CITY_BREATHE = 32 -- (places looked at between pauses, worked out in the background)
  local function Build(cont, level, faction, pause)
    local version, db = Lay.version, ns.db
    local out = {}
    -- (and those down in its underground cities, saved on their levels, drawn here too)
    local saved = {}
    for lc, list in pairs(Lay.CityDB()) do
      if lc == cont or (lc == level and Geo.Base(lc) == cont) then
        for _, c in ipairs(list) do
          if not Lay.InHiddenCity(lc, c[1], c[2]) then -- (one in the other faction's city: not for this character)
            out[#out + 1] = { c[1], c[2], c[4] or Lay.CITY_DEFAULT_ICON, c[3], L["City location (a guard pointed it out)"],
              16, nil, nil, nil, nil, nil, lc, Lay.PlaceZ(lc, c[1], c[2], c[3]), true }
            saved[#saved + 1] = c
            if pause then pause(#out) end
          end
        end
      end
    end
    -- a city's other places, once a guard there has been talked to (not a stop until a
    -- guard is asked for it)
    local places = Lay.RevealedPlaces(cont)
    -- (and the towns' banks: no guard there to ask, so always, with the layer; Lay.TownBanks)
    for _, b in ipairs(Lay.TownBanks(cont)) do places[#places + 1] = b end
    for i, p in ipairs(places) do
      if pause then pause(i) end
      local dup = p.cont ~= cont and p.cont ~= level -- (down in a city, the player elsewhere)
      for _, c in ipairs(saved) do
        if c[3] == p[3] or (c[1] - p[1]) ^ 2 + (c[2] - p[2]) ^ 2 <= Lay.CITY_SAME_YD ^ 2 then dup = true break end
      end
      if not dup then
        out[#out + 1] = { p[1], p[2], Lay.CityIcon(p[3]) or Lay.CITY_DEFAULT_ICON, Lay.PlaceLabel(p[3]), L["City location"],
          16, nil, nil, nil, nil, true, p.cont, p.z, true }
      end
    end
    memo = { cont = cont, level = level, version = version, faction = faction, db = db, out = out }
    return out
  end
  function Lay.CityMarks(cont, level, later)
    local faction = ns.Nav and ns.Nav.Faction and ns.Nav.Faction()
    local m = memo
    if m and m.cont == cont and m.level == level and m.version == Lay.version and m.faction == faction
        and m.db == ns.db then
      return m.out
    end
    local R = ns.Router
    -- (only with the map's pump running the Router's jobs, GPSFrame's G.pumpFrame)
    if later and R and R.Background and not R.SYNC_WALKS and ns.GPS and ns.GPS.pumpFrame then
      R.Background("citymarks:" .. tostring(cont) .. ":" .. tostring(level), function()
        Build(cont, level, faction, R.Breathe and function(i) R.Breathe(i, Lay.CITY_BREATHE) end)
        return true
      end, function()
        if ns.GPS and ns.GPS.Redraw then ns.GPS.Redraw() end
      end, nil, true)
      return (m and m.cont == cont and m.out) or NONE
    end
    return Build(cont, level, faction)
  end
end
-- `st` (optional): the settings the map reads its layers by (its own window's, 1.4.16: GPSFrame's G.LS), `g` the map.
function Lay.Marks(cont, cx, cy, reach, mapIDs, level, questsOnly, shown, where, st, g)
  st = st or ns.settings.gps
  shown = shown or {}
  local out = {}
  local function near(x, y) return math.abs(x - cx) <= reach and math.abs(y - cy) <= reach end
  -- (`level`: the level a stop made from it is on: a city's places are down in it, wherever the
  -- floor data under them has a gap: a trainer's booth)
  -- (`z`: its height, the game's: a city place's, from its NPC; the floor, where they lie over each other)
  -- (`exact`: a game icon drawn at its exact size, GPSFrame's G.ICON_PX: the nodes' items)
  -- (`node`: "herb" or "ore", a gathering node's: its own opacity, GPSFrame's G.NodeAlpha)
  -- (`cave`: a herb or ore down in a cave, Lay.NodeInCave: at half opacity, GPSFrame)
  local function put(x, y, icon, name, note, size, r, g, b, questID, preview, level, z, city, exact, node, cave)
    if #out < Lay.MAX_MARKS and near(x, y) then
      out[#out + 1] = { x, y, icon, name, note, size, r, g, b, questID, preview, level, z, city, exact, node, cave }
    end
  end
  if st.layerQuests and shown.quests ~= false then
    local seen = {}
    local turnins = Lay.TurnInsShown(where, st, g) -- (asked once a gather, not once a mark)
    for _, id in ipairs(mapIDs) do
      if id and not seen[id] then
        seen[id] = true
        for _, m in ipairs(QuestMarks(id, st)) do
          local x, y = Geo.ToContinent(m[3], m[1], m[2], cont)
          local kind = m[4]
          if x and Lay.QuestShown(m[6]) then -- (an addon's filter, API 28)
            if kind == "objective" and st.layerQuests then
              put(x, y, Lay.ICON.objective, m[5] or L["Quest objective"], L["Quest objective"], 16, nil, nil, nil, m[6])
            elseif kind == "turnin" and st.layerQuests and turnins then
              -- (`exact`: on whole pixels, our own "?" art drawn 1:1 at that size, GPSFrame's G.TurnInArt; 1.4.15)
              put(x, y, Lay.ICON.turnin, m[5] or L["Quest"], L["Ready to turn in"], 16, nil, nil, nil, m[6], nil, nil,
                nil, nil, true)
            end
          end
        end
      end
    end
  end
  if questsOnly then return out end
  -- (city locations on the terrain view only, not on the world map styles)
  if st.layerCity and shown.city ~= false and not (ns.GPS and ns.GPS.IsMapStyle and ns.GPS.IsMapStyle(ns.GPS.Style and ns.GPS.Style() or st.style)) then
    local unpackArgs = unpack or table.unpack
    for _, a in ipairs(Lay.CityMarks(cont, level, true)) do put(unpackArgs(a, 1, 14)) end
  end
  -- (1.4.11, item 273: the mailboxes, Map Layers' Mailboxes; each at its height, its floor where floors lie over each
  -- other, and a stop made from it at that floor)
  if st.layerMailboxes and shown.mailboxes ~= false then
    local note = ns.TipActionText and ns.TipActionText(L["Double-click: a stop there"]) or nil
    for _, m in ipairs(Lay.Mailboxes(cont)) do
      put(m[1], m[2], Lay.MAILBOX_ICON, L["Mailbox"], note, 16, nil, nil, nil, nil, nil, nil, m[3])
    end
  end
  local kinds = Lay.VisibleKinds(st)
  if shown.herbs == false or shown.ore == false then
    kinds = { herb = kinds.herb and shown.herbs ~= false, ore = kinds.ore and shown.ore ~= false }
  end
  if kinds.herb or kinds.ore then
    local db = DB()
    local filter = Lay.NodeFilter(st) -- (Find Herbs and Ore: only those picked)
    -- (a farming loop running: only its own nodes, Nav's N.LoopNodeKeys; option farmLoopNodesOnly)
    local loopKeys = ns.Nav and ns.Nav.LoopNodeKeys and ns.Nav.LoopNodeKeys()
    local NodeKeyXY = ns.Nav and ns.Nav.NodeKeyXY
    local caveKeys = ns.Nav and ns.Nav.loop and ns.Nav.loopKeys -- (the loop's: each asked if down in a cave, N.LoopCaveKey)
    -- (and not those it reached, cooling down: Nav's N.SyncLoopCooling)
    local coolKeys = ns.Nav and ns.Nav.loop and ns.Nav.loopCoolKeys
    -- (a farming loop's nodes only: from its stops, Lay.LoopNodes, not every node on the continent looked at; at a
    -- zoomed-out map Kooki3z's 7,600 were ~400k Lua instructions a redraw)
    local src = db and db[cont]
    if loopKeys and src then src = Lay.LoopNodes(src, cont, loopKeys) end
    -- (those shown only, Lay.ShownNodes; then only those near: Lay.NodesNear, or along a short list. Not made whole
    -- yet (in a background job): none drawn, the map redrawn with them when it's done)
    local shownNodes = src and Lay.ShownNodes(src, st, kinds, filter)
    local nearNodes
    if src and not shownNodes then -- (being made in the background, Lay.ShownNodes: none drawn till then)
      nearNodes = {}
    elseif shownNodes and shownNodes ~= src and #shownNodes <= Lay.SHOWN_SCAN_MAX then
      nearNodes = {}
      for _, n in ipairs(shownNodes) do
        if near(n[1], n[2]) then nearNodes[#nearNodes + 1] = n end
      end
    else
      nearNodes = Lay.NodesNear(shownNodes, cx, cy, reach)
    end
    for _, n in ipairs(nearNodes) do
      local key = (loopKeys or caveKeys or coolKeys) and NodeKeyXY(cont, n[1], n[2])
      if not (loopKeys and not loopKeys[key]) and not (coolKeys and coolKeys[key]) then
        -- (down in a cave: half opacity, Lay.NodeInCave; a farming loop's node also by its stop, N.LoopCaveKey)
        local cave = Lay.NodeInCave(cont, n[1], n[2], n)
          or (caveKeys and caveKeys[key] and ns.Nav.LoopCaveKey(key, cont, n[1], n[2])) or nil
        -- (the item gathering it gives, else the gathering spell's: game icons, drawn at their exact size)
        local icon = Lay.NodeIcon(n[4], n[3])
        local ore = n[4] == "ore"
        local need = Lay.SkillNote(n[3], n[4]) -- (red: "Requires Mining 125", the character's skill too low)
        local function note(text) return need and (text .. "\n" .. need) or text end
        if n[6] then
          put(n[1], n[2], icon or "Interface\\Icons\\INV_Misc_QuestionMark", n[3],
            note(ore and L["Mining node (imported, not confirmed yet: gather it to confirm)"]
              or L["Herb (imported, not confirmed yet: gather it to confirm)"]), 16, 0.55, 0.55, 0.55, nil, nil, nil, nil, nil, true,
            n[4], cave)
        else
          put(n[1], n[2], icon or "Interface\\Icons\\INV_Misc_QuestionMark", n[3], note(ore and L["Mining node"] or L["Herb"]), 16, nil, nil, nil, nil, nil, nil, nil,
            nil, true, n[4], cave)
        end
      end
    end
    for _, n in ipairs(Lay.demoNodes and Lay.demoNodes[cont] or {}) do -- (the tutorial's examples: in memory only)
      if kinds[n[4]] and near(n[1], n[2]) then
        put(n[1], n[2], Lay.NodeIcon(n[4], n[3]) or "Interface\\Icons\\INV_Misc_QuestionMark", n[3], L["Example for the tutorial"],
          16, nil, nil, nil, nil, nil, nil, nil, nil, true, n[4])
      end
    end
  end
  return out
end

---------------------------------------------------------------------------
-- City locations: what a guard points out when asked for directions ("Alchemy
-- Trainer", "Bank"): the game marks it on the map (a gossip point of interest). Each is
-- saved for all characters, drawn with a matching icon (layerCity), and made a stop.
---------------------------------------------------------------------------

Lay.CITY_DEFAULT_ICON = "Interface\\Icons\\INV_Misc_Map_01"
Lay.CITY_ICONS = { -- words in the name -> icon (the first that matches)
  { "alchem", "Interface\\Icons\\Trade_Alchemy" },
  { "blacksmith", "Interface\\Icons\\Trade_BlackSmithing" },
  { "cook", "Interface\\Icons\\INV_Misc_Food_15" },
  { "enchant", "Interface\\Icons\\Trade_Engraving" },
  { "engineer", "Interface\\Icons\\Trade_Engineering" },
  { "first aid", "Interface\\Icons\\Spell_Holy_SealOfSacrifice" },
  { "fish", "Interface\\Icons\\Trade_Fishing" },
  { "herbalis", "Interface\\Icons\\Trade_Herbalism" },
  { "leatherwork", "Interface\\Icons\\Trade_LeatherWorking" },
  { "mining", "Interface\\Icons\\Trade_Mining" },
  { "skinning", "Interface\\Icons\\INV_Misc_Pelt_Wolf_01" },
  { "tailor", "Interface\\Icons\\Trade_Tailoring" },
  { "bank", "Interface\\Icons\\INV_Misc_Bag_10_Blue" },
  { "auction", "Interface\\Icons\\INV_Misc_Coin_02" },
  { "mail", "Interface\\Icons\\INV_Letter_15" },
  { "inn", "Interface\\Icons\\INV_Drink_05" },
  { "flight", "Interface\\Icons\\Ability_Mount_Wyvern_01" },
  { "gryphon", "Interface\\Icons\\Ability_Mount_Wyvern_01" },
  { "wind rider", "Interface\\Icons\\Ability_Mount_Wyvern_01" },
  { "bat handler", "Interface\\Icons\\Ability_Mount_Wyvern_01" },
  { "hippogryph", "Interface\\Icons\\Ability_Mount_Wyvern_01" },
  { "stable", "Interface\\Icons\\Ability_Hunter_BeastTaming" },
  { "weapon", "Interface\\Icons\\INV_Sword_04" },
  { "battlemaster", "Interface\\Icons\\INV_Misc_Rune_07" },
  { "warrior", "Interface\\Icons\\INV_Sword_27" },
  { "paladin", "Interface\\Icons\\Spell_Holy_HolyBolt" },
  { "hunter", "Interface\\Icons\\INV_Weapon_Bow_07" },
  { "rogue", "Interface\\Icons\\INV_ThrowingKnife_04" },
  { "priest", "Interface\\Icons\\INV_Staff_30" },
  { "shaman", "Interface\\Icons\\Spell_Nature_BloodLust" },
  { "mage", "Interface\\Icons\\INV_Staff_13" },
  { "warlock", "Interface\\Icons\\Spell_Shadow_DeathCoil" },
  { "druid", "Interface\\Icons\\Ability_Druid_Maul" },
}
Lay.CITY_SAME_YD = 15 -- the same place again (same name, this close): updated, not added

function Lay.CityIcon(name)
  local n = (name or ""):lower()
  for _, e in ipairs(Lay.CITY_ICONS) do
    if n:find(e[1], 1, true) then return e[2] end
  end
  return Lay.CITY_DEFAULT_ICON
end

-- Saved city locations, for all characters: [cont] = { { x, y, name, icon }, ... }.
-- A city's places (Data/CityPlaces.lua) show once any character has talked to a guard in
-- that city (saved for the account). { {x, y, name}, ... } on `cont` (or its city levels).
local placeCache = {}
-- A shipped place's name as the map shows it, in the addon's language (GPS.PlaceName; asked 2026-11-12 for the
-- search): "Orgrimmar Mining Trainer" is "Bergbaulehrer, Orgrimmar" in German, as it is in English.
function Lay.PlaceLabel(name)
  local G = ns.GPS
  if not (G and G.PlaceName) then return name end
  local shown, before = G.PlaceName(name)
  if shown == name then return name end
  return before and (shown .. ", " .. before) or shown
end

-- The towns' banks (ns.TownBanks) on `cont` this character's side may use: each { x, y, name, cont, z, town, side }.
function Lay.TownBanks(cont)
  local out = {}
  local mine = ns.Nav and ns.Nav.Faction and ns.Nav.Faction()
  for _, b in ipairs(ns.TownBanks or {}) do
    if (b.side == "B" or not mine or b.side == mine) and (cont == nil or Geo.Base(b.cont) == Geo.Base(cont)) then
      out[#out + 1] = { b.x, b.y, b[1], cont = b.cont, z = b.z, town = b.town, side = b.side }
    end
  end
  return out
end

function Lay.RevealedPlaces(cont)
  local db = ns.db
  local out = {}
  if not (db and db.cityRevealed and ns.CityPlaces) then return out end
  for ui in pairs(db.cityRevealed) do
    local list = placeCache[ui]
    if list == nil then
      list = {}
      local c = ns.CityPlaces[ui]
      for _, p in ipairs(c or {}) do
        local x, y, pc = Lay.MapToWorld(ui, p[1] / 100, p[2] / 100)
        if x then
          pc = Lay.CityLevelAt(pc, x, y) or pc
          list[#list + 1] = { x, y, p[3], cont = pc, z = p[4] }
        end
      end
      -- (a starting zone's town: its places in world yards, ns.TownPlaces)
      local t = ns.TownPlaces and ns.TownPlaces[ui]
      for _, p in ipairs(t or {}) do list[#list + 1] = { p.x, p.y, p[1], cont = t.cont, z = p.z } end
      placeCache[ui] = list
    end
    local hidden = Lay.HiddenCity(ui) -- (the other faction's city: its places not shown to this character)
    for _, p in ipairs(list) do
      if not hidden and (p.cont == cont or Geo.Base(p.cont) == cont) then out[#out + 1] = p end
    end
  end
  return out
end
-- The cities and towns each faction's guards give directions in (CityPlaces' and TownPlaces' uiMaps): a character of
-- the other faction doesn't see the places learned there by one of this one (cityRevealed is account-wide), nor the
-- guards' places saved there (asked 2026-11-14: "If player has opposing faction character just hide the city guard
-- locations that get marked"; the NPCs inside the buildings there still show).
Lay.GUARD_CITY_SIDE = { [1453] = "A", [1455] = "A", [1457] = "A", [1429] = "A", [1426] = "A", [1438] = "A",
  [1454] = "H", [1456] = "H", [1458] = "H", [1420] = "H", [1412] = "H", [1411] = "H" }
Lay.GUARD_CITY_REACH = 120 -- yards past a hidden city's places a saved guard's place counts as in it
function Lay.HiddenCity(ui)
  local mine = ns.Nav and ns.Nav.Faction and ns.Nav.Faction()
  local side = Lay.GUARD_CITY_SIDE[ui]
  return mine ~= nil and side ~= nil and side ~= mine
end
-- whether (x, y) on level `cont` is in a city or town of the other faction (its places' box, GUARD_CITY_REACH round it)
function Lay.InHiddenCity(cont, x, y)
  local mine = ns.Nav and ns.Nav.Faction and ns.Nav.Faction()
  if not (mine and ns.CityPlaces) then return false end
  Lay.guardBoxes = Lay.guardBoxes or {}
  for ui, side in pairs(Lay.GUARD_CITY_SIDE) do
    if side ~= mine then
      local box = Lay.guardBoxes[ui]
      if box == nil then
        box = false
        local pts = {}
        for _, p in ipairs(ns.CityPlaces[ui] or {}) do
          local px, py, pc = Lay.MapToWorld(ui, p[1] / 100, p[2] / 100)
          if px then pts[#pts + 1] = { px, py, pc } end
        end
        local t = ns.TownPlaces and ns.TownPlaces[ui]
        for _, p in ipairs(t or {}) do pts[#pts + 1] = { p.x, p.y, t.cont } end
        for _, p in ipairs(pts) do
          if not box then box = { Geo.Base(p[3]), p[1], p[2], p[1], p[2] } end
          if Geo.Base(p[3]) == box[1] then
            box[2], box[3] = math.min(box[2], p[1]), math.min(box[3], p[2])
            box[4], box[5] = math.max(box[4], p[1]), math.max(box[5], p[2])
          end
        end
        Lay.guardBoxes[ui] = box
      end
      local r = Lay.GUARD_CITY_REACH
      if box and box[1] == Geo.Base(cont) and x >= box[2] - r and x <= box[4] + r and y >= box[3] - r
          and y <= box[5] + r then
        return true
      end
    end
  end
  return false
end

-- The capitals' factions (Data/CityPlaces.lua's uiMaps), for the search: only the player's own (asked 2026-10-03).
Lay.CITY_FACTION = { [1454] = "Horde", [1456] = "Horde", [1458] = "Horde",
  [1453] = "Alliance", [1455] = "Alliance", [1457] = "Alliance" }

-- The city places the player knows, for the search (asked 2026-10-03: "Inn Ir" finds Ironforge's inn): every place of
-- a city a guard there was talked to (L.RevealedPlaces), and the spots guards pointed out (L.CityDB), in the
-- player's faction's capitals. Each: { name ("Inn"), full ("Ironforge Inn", the stop's name), city, x, y, cont, z, icon }.
-- `all`: every capital's and town's places of their faction, guards talked to or not (the search, asked 2026-10-30:
-- "Rogue Trainer", "Skinning Trainer" without talking to a guard first; the map still shows them once one was).
function Lay.KnownPlaces(all)
  local side = UnitFactionGroup and UnitFactionGroup("player")
  local out, seen = {}, {}
  local function add(full, city, x, y, cont, z, icon, ui, faction)
    local f = faction or (ui and Lay.CITY_FACTION[ui])
    if f and side and f ~= side then return end
    local key = full:lower() .. ":" .. math.floor(x / 30) .. ":" .. math.floor(y / 30)
    if seen[key] then return end
    seen[key] = true
    local short = city and full:sub(1, #city + 1):lower() == (city .. " "):lower() and full:sub(#city + 2) or full
    out[#out + 1] = { name = short, full = full, city = city, x = x, y = y, cont = cont, z = z,
      icon = icon or Lay.CityIcon(full) or Lay.CITY_DEFAULT_ICON }
  end
  local db = ns.db
  local cities = db and db.cityRevealed or {}
  if all then
    cities = {}
    for ui in pairs(ns.CityPlaces or {}) do cities[ui] = true end
    for ui in pairs(ns.TownPlaces or {}) do cities[ui] = true end
  end
  local breathe = ns.GPS and ns.GPS.SearchBreathe -- (in the search job: pauses when the frame's slice is used, item 239)
  for ui in pairs(cities) do
    local c = ns.CityPlaces and ns.CityPlaces[ui]
    for i, p in ipairs(c or {}) do
      if breathe then breathe(i) end
      local x, y, pc = Lay.MapToWorld(ui, p[1] / 100, p[2] / 100)
      if x then add(p[3], c.city, x, y, Lay.CityLevelAt(pc, x, y) or pc, p[4], nil, ui) end
    end
    local t = ns.TownPlaces and ns.TownPlaces[ui]
    for _, p in ipairs(t or {}) do add(p[1], t.town, p.x, p.y, t.cont, p.z, nil, ui, t.faction) end
  end
  -- (the towns' banks, their side's: shown without a guard, so found without one too)
  for _, b in ipairs(Lay.TownBanks()) do
    add(b[3], b.town, b[1], b[2], b.cont, b.z, nil, nil, b.side == "A" and "Alliance" or b.side == "H" and "Horde" or nil)
  end
  for lc, list in pairs(Lay.CityDB()) do
    for _, c in ipairs(list) do
      local ui, city
      if ns.GPS and ns.GPS.CityMapAt then
        ui = ns.GPS.CityMapAt(Geo.Base(lc), c[1], c[2])
        local cp = ui and ns.CityPlaces and ns.CityPlaces[ui]
        city = cp and cp.city or (ui and ns.Maps and ns.Maps[ui] and ns.Maps[ui].name)
      end
      add(c[3], city, c[1], c[2], lc, nil, c[4], ui)
    end
  end
  return out
end

-- The city (Data/CityPlaces.lua uiMap) the player is in: their map or one it's inside; outside the capitals, a
-- starting zone with a town whose guards give directions (ns.TownPlaces: Dolanaar's in Teldrassil, asked 2026-10-04).
function Lay.CityHere()
  local id = C_Map and C_Map.GetBestMapForUnit and C_Map.GetBestMapForUnit("player")
  for _ = 1, 4 do
    if not id then return nil end
    if (ns.CityPlaces and ns.CityPlaces[id]) or (ns.TownPlaces and ns.TownPlaces[id]) then return id end
    local m = ns.Maps and ns.Maps[id]
    id = m and m.parent
  end
  return nil
end

-- Talked to a guard here: this city's places show from now on.
function Lay.RevealCity()
  local ui = Lay.CityHere()
  local db = ns.db
  if not (ui and db) then return end
  db.cityRevealed = db.cityRevealed or {}
  if not db.cityRevealed[ui] then
    db.cityRevealed[ui] = true
    Lay.version = Lay.version + 1
    if ns.MarkUnsaved then ns.MarkUnsaved("cityRevealed:" .. tostring(ui), "add") end
  end
end

-- A guard's directions menu: a capital's offers the bank and the inn or the auction house; a town's (Dolanaar,
-- Razor Hill: no bank) the inn, the stable master and trainers. So: the bank or the inn, and three places at least.
Lay.GUARD_WORDS = { "bank", "inn", "auction", "stable", "trainer", "master", "mailbox", "zeppelin", "boat", "tram" }
function Lay.IsGuardMenu(options)
  local anchor, places = false, 0
  for _, o in ipairs(options or {}) do
    local t = (o.name or ""):lower()
    if t:find("bank", 1, true) or t:find("the inn", 1, true) or t == "inn" then anchor = true end
    for _, w in ipairs(Lay.GUARD_WORDS) do
      if t:find(w, 1, true) then
        places = places + 1
        break
      end
    end
  end
  return anchor and places >= 3
end

-- NPCs the player has talked to (asked 2026-10-05): the game doesn't tell addons where NPCs are, but a window of
-- theirs opening (gossip, a vendor, a trainer, a quest, a flight master, the bank...) means the player stands by
-- them, so the player's spot is theirs. Searchable (G.SearchPlaces) and a stop when picked; never drawn on the map.
-- Every spot an NPC (its creature id) was talked to at is kept (asked 2026-10-06, keep data forever): the first in its
-- record, the others in `spots` (one within NPC_SAME_YD of another is that one). In two places far apart it's a
-- `common` one (a guard, a vendor in every town): left out of the search unless the option `searchCommonNpcs` is on,
-- then found at its spot nearest the player (L.KnownNpcs); a guard's directions menu isn't kept. Saved account-wide in
-- ns.db.npcs: { [id] = { name, title, place, cont, x, y, common, vendor, repair, spots = { { cont, x, y, place }, ... } },
-- ["imp:<name>"] = { ..., imported } }.
-- Imported ones (the import window's "Import as NPCs", /way lines as herbs and ore) are unconfirmed until the
-- player talks to one of that name nearby (NPC_CONFIRM_YD), which replaces it.
Lay.NPC_SAME_YD = 50
Lay.NPC_CONFIRM_YD = 150
-- The events of an NPC's window, with the kind said when it has no title of its own.
Lay.NPC_EVENTS = {
  GOSSIP_SHOW = "NPC", MERCHANT_SHOW = L["Vendor"], TRAINER_SHOW = L["Trainer"], TAXIMAP_OPENED = L["Flight master"],
  BANKFRAME_OPENED = L["Banker"], AUCTION_HOUSE_SHOW = L["Auctioneer"], QUEST_GREETING = L["Quest giver"],
  QUEST_DETAIL = L["Quest giver"], QUEST_PROGRESS = L["Quest giver"], QUEST_COMPLETE = L["Quest giver"],
  PET_STABLE_SHOW = L["Stable master"], -- (translated: saved as the NPC's title, as the game's own titles are)
}
local function NpcDB()
  if not ns.db then return nil end
  ns.db.npcs = ns.db.npcs or {}
  return ns.db.npcs
end
-- The title under an NPC's name ("<Weapon Merchant>"), from its tooltip's second line; nil when it has none.
function Lay.NpcTitle(unit)
  if not (C_TooltipInfo and C_TooltipInfo.GetUnit) then return nil end
  local ok, info = pcall(C_TooltipInfo.GetUnit, unit)
  local line = ok and info and info.lines and info.lines[2]
  local text = line and line.leftText
  if type(text) ~= "string" or ns.IsSecret(text) then return nil end
  return text:match("^<(.+)>$")
end
-- Note the NPC `id` (`name`, `title`) talked to with the player at (x, y) on level `cont`, in `place` (the subzone). Returns true when it's
-- new (or moved from an import), false when known or left out.
-- `z`: the floor the player was followed on there (Nav.FollowedZ: in a building with its inside, down in Undercity, in
-- a capital; asked 2026-10-06, "learn NPC floors"), else nil: the record's (or the spot's) `z`, learned only, never
-- shipped; a route to the NPC goes to it (the stop's height), and a quest stop for one of its quests (L.QuestNpcZ).
function Lay.NoteNpc(id, name, title, cont, x, y, place, z)
  local db = NpcDB()
  if not (db and id and name and cont and x) then return false end
  z = z and math.floor(z * 10 + 0.5) / 10 or nil
  local n = db[id]
  if n then
    local spot = Lay.NpcSpotNear(n, cont, x, y)
    if not spot then -- (another place: kept too, and it's one of many)
      n.spots = n.spots or {}
      n.spots[#n.spots + 1] = { cont = cont, x = math.floor(x * 10 + 0.5) / 10, y = math.floor(y * 10 + 0.5) / 10,
        place = place, z = z }
      n.common = true
      ns.MarkUnsaved("npc:" .. id .. ":" .. #n.spots, "add")
    elseif z and spot.z == nil then -- (its floor learned: talked to again, followed there this time)
      spot.z = z
      ns.MarkUnsaved("npc:" .. id .. ":z", "add")
    end
    return false
  end
  -- an imported one of that name near here: talked to now, confirmed
  local imp = db["imp:" .. name:lower()]
  if imp and Geo.Base(imp.cont) == Geo.Base(cont) and (imp.x - x) ^ 2 + (imp.y - y) ^ 2 <= Lay.NPC_CONFIRM_YD ^ 2 then
    db["imp:" .. name:lower()] = nil
  end
  db[id] = { name = name, title = title, place = place, cont = cont, x = math.floor(x * 10 + 0.5) / 10,
    y = math.floor(y * 10 + 0.5) / 10, z = z }
  ns.MarkUnsaved("npc:" .. id, "add")
  return true
end
-- The quests the NPC in the open window gives or takes in (asked 2026-10-06: a quest stop goes to its NPC's floor): the
-- gossip's lists (C_GossipInfo.GetActiveQuests / GetAvailableQuests, in this client's own API docs), else the quest
-- window's own (GetQuestID). Their ids.
function Lay.WindowQuests(event)
  local out = {}
  local function take(id)
    if type(id) == "number" and not ns.IsSecret(id) and id > 0 then out[#out + 1] = id end
  end
  local G = C_GossipInfo
  if event == "GOSSIP_SHOW" and G then
    for _, fn in ipairs({ G.GetActiveQuests or false, G.GetAvailableQuests or false }) do
      local ok, list = false, nil
      if fn then ok, list = pcall(fn) end
      if ok and type(list) == "table" then
        for _, q in ipairs(list) do take(type(q) == "table" and q.questID) end
      end
    end
  elseif (event == "QUEST_DETAIL" or event == "QUEST_PROGRESS" or event == "QUEST_COMPLETE") and GetQuestID then
    local ok, id = pcall(GetQuestID)
    if ok then take(id) end
  end
  return out
end
-- NPC `id`'s quests (L.WindowQuests'), kept with it (`quests` = { [quest id] = true }). Whether any was new.
function Lay.NoteNpcQuests(id, quests)
  local n = NpcDB() and NpcDB()[id]
  if not (n and quests and quests[1]) then return false end
  n.quests = n.quests or {}
  local new = false
  for _, q in ipairs(quests) do
    if not n.quests[q] then n.quests[q], new = true, true end
  end
  if new then ns.MarkUnsaved("npc:" .. id .. ":quests", "add") end
  return new
end
-- The floor (height) of quest `qid`'s NPC near (x, y) on level `cont`: one talked to whose window had that quest (its
-- giver, or the one who takes it in), its floor known, within QUEST_NPC_YD, the nearest. Nil when none.
Lay.QUEST_NPC_YD = 40
function Lay.QuestNpcZ(qid, cont, x, y)
  local best, bd
  for _, n in pairs(NpcDB() or {}) do
    if type(n) == "table" and n.quests and n.quests[qid] and not n.imported then
      local spots = { n }
      for _, s in ipairs(n.spots or {}) do spots[#spots + 1] = s end
      for _, s in ipairs(spots) do
        if s.z and s.cont == cont and s.x then
          local d = (s.x - x) ^ 2 + (s.y - y) ^ 2
          if d <= Lay.QUEST_NPC_YD ^ 2 and (not bd or d < bd) then best, bd = s.z, d end
        end
      end
    end
  end
  return best
end
-- The NPCs who take quest `qid` in: the shipped ones' creature ids (Data/QuestNpcs.lua, `agps quest-npcs`: the CMaNGOS
-- dump's creature_involvedrelation for the NPCs in Data/Npcs.lua, numbers only; read the first time), or nil.
-- (each quest looked up in the text as it's asked for, and kept: read all at once, the first turn-in stop of a session
-- was ~4.5 ms of a slow PC's frame, in the frame a quest route was made again as a quest was finished; Kooki3z
-- 2026-12-13. `questEnders`: the quests looked up, false for none)
function Lay.QuestEnders(qid)
  local packed = ns.QuestEndersPacked
  if Lay.questEndersFrom ~= packed or not Lay.questEnders then
    Lay.questEnders, Lay.questEndersFrom = {}, packed
    Lay.questEndersText = type(packed) == "string" and "\n" .. packed .. "\n" or nil
  end
  qid = tonumber(qid)
  if not qid then return nil end
  local got = Lay.questEnders[qid]
  if got == nil then
    local ids = Lay.questEndersText and Lay.questEndersText:match("\n" .. string.format("%d", qid) .. " ([%d,]+)")
    got = false
    if ids then
      got = {}
      for i in ids:gmatch("%d+") do got[#got + 1] = tonumber(i) end
    end
    Lay.questEnders[qid] = got
  end
  return got or nil
end
-- Where quest `qid` is turned in near (x, y) on level `cont` (its map spot): the spawn of an NPC who takes it in
-- (Lay.QuestEnders, the shipped spawns) within QUEST_NPC_STOP_YD, the nearest; for a quest the data has none for, an
-- NPC talked to whose window had it (`quests`, its spot learned). { id, name, cont, x, y, z } or nil.
Lay.QUEST_NPC_STOP_YD = 120
function Lay.QuestNpcSpot(qid, cont, x, y)
  if not (qid and cont and x and y) then return nil end
  local base = Geo.Base(cont)
  local best, bd
  local function try(id, name, lv, sx, sy, sz)
    if not (lv and sx and sy) or Geo.Base(lv) ~= base then return end
    local d2 = (sx - x) ^ 2 + (sy - y) ^ 2
    if d2 <= Lay.QUEST_NPC_STOP_YD ^ 2 and (not bd or d2 < bd) then
      best, bd = { id = id, name = name, cont = lv, x = sx, y = sy, z = sz }, d2
    end
  end
  local enders = Lay.QuestEnders(qid)
  if enders then
    local _, byId = Lay.ShippedNpcs()
    for _, id in ipairs(enders) do
      local n = byId[id]
      local sp = n and n.spawns or {}
      for i = 1, #sp - 3, 4 do try(id, n.name, sp[i], sp[i + 1], sp[i + 2], sp[i + 3]) end
    end
    return best
  end
  for id, n in pairs(NpcDB() or {}) do
    if type(id) == "number" and type(n) == "table" and n.quests and n.quests[qid] and not n.imported then
      try(id, n.name, n.cont, n.x, n.y, n.z)
      for _, s in ipairs(n.spots or {}) do try(id, n.name, s.cont, s.x, s.y, s.z) end
    end
  end
  -- (none in our data or talked to: Questie's, with it installed (1.4.6, QuestieData.lua): an NPC or object that takes
  -- it in, its spot with no height, `noHeight`)
  if not best and ns.QuestieData then
    best = ns.QuestieData.QuestEnderNear(qid, cont, x, y, Lay.QUEST_NPC_STOP_YD)
  end
  return best
end
-- A quest's turn-in stop (`quest`, `turnin`) put at the NPC who takes it (Lay.QuestNpcSpot; Kooki3z, 2026-11-22): its
-- spawn's spot and height, and `npcId`/`npcName` (the Target button's), not the quest marker's map spot. Returns it.
function Lay.AtQuestNpc(stop)
  if not (stop and stop.quest and stop.turnin) or stop.npcId then return stop end
  local s = Lay.QuestNpcSpot(stop.quest, stop.cont, stop.x, stop.y)
  if not s then return stop end
  if s.noHeight then
    -- (Questie's, no height: the stop moved there only when ours knew no height at the marker (an NPC's spot of ours
    -- there: that one's place and height win, only the Target button's NPC taken); `noHeight`, its height guessed)
    if stop.z == nil then stop.x, stop.y, stop.cont, stop.noHeight = s.x, s.y, s.cont, true end
  else
    stop.x, stop.y, stop.cont = s.x, s.y, s.cont
    stop.z = s.z or stop.z
  end
  if s.id then stop.npcId, stop.npcName = s.id, s.name end -- (an object's (Questie's): no Target button)
  return stop
end

-- Quests to pick up (1.4.17, the Quest Route's "Include quests to pick up", QuestWays.lua) -------------------------
-- The volunteers' NPC sightings kept this install (AzerothGPS_Collected, only while volunteering), by creature id:
-- { [id] = { { name, cont, x, y, z }, ... } }. Made once per Quest Route's look (Lay.PickupStops), not per quest.
local function VolunteerNpcs()
  local out = {}
  local col = rawget(_G, "AzerothGPS_Collected")
  local recs = type(col) == "table" and type(col.records) == "table" and col.records
  if not (recs and ns.Volunteers and ns.Volunteers.On and ns.Volunteers.On()) then return out end
  for _, r in pairs(recs) do
    local id = type(r) == "table" and (r.t == nil or r.t == "n") and tonumber(r.id)
    if id and r.cont and r.x and r.y then
      out[id] = out[id] or {}
      local l = out[id]
      l[#l + 1] = { name = r.name, cont = r.cont, x = r.x, y = r.y, z = r.z }
    end
  end
  return out
end
-- Where quest `qid` is picked up, the nearest to the player (`pcont`, `px`, `py`): its givers by Questie's data (who
-- starts it, QuestieData's QZ.QuestNpcs), each NPC at our own spots first, as QuestieData's rule is (the shipped
-- spawns, else where the player talked to it, else the volunteers' sightings), and only with none of those at
-- Questie's (no height, `noHeight`); an object (a "Wanted" poster) at Questie's. Never one of the other faction's
-- (Questie's friendlyToFaction), never another continent. `vol`: VolunteerNpcs()'s. { id (an NPC's), object, name,
-- cont, x, y, z, noHeight, d2 (squared yards from the player) } or nil.
function Lay.QuestGiverSpot(qid, pcont, px, py, vol)
  local QZ = ns.QuestieData
  local t = QZ and QZ.QuestNpcs and QZ.QuestNpcs(qid, "startedBy")
  if not (t and pcont and px and py) then return nil end
  local base = Geo.Base(pcont)
  local ok, faction = pcall(UnitFactionGroup or error, "player")
  local other = ok and (faction == "Horde" and "A" or faction == "Alliance" and "H") or nil
  local best
  local function try(id, obj, name, lv, sx, sy, sz, noHeight)
    if not (lv and sx and sy) or Geo.Base(lv) ~= base then return end
    local d2 = (sx - px) ^ 2 + (sy - py) ^ 2
    if not best or d2 < best.d2 then
      best = { id = id, object = obj, name = name, cont = lv, x = sx, y = sy, z = sz, noHeight = noHeight, d2 = d2 }
    end
  end
  local _, byId = Lay.ShippedNpcs()
  local npcs = NpcDB() or {}
  vol = vol or {}
  for _, id in ipairs(t.npcs) do
    local q = QZ.Npc(id)
    if not (q and other and q.side == other) then
      local n, any = byId[id], false
      if n then
        local nm = ns.NpcName and ns.NpcName(id, n.name) or n.name
        local sp = n.spawns
        for i = 1, #sp - 3, 4 do
          any = true
          try(id, nil, nm, sp[i], sp[i + 1], sp[i + 2], sp[i + 3])
        end
      end
      local met = not any and npcs[id]
      if type(met) == "table" and not met.imported then
        if met.cont then any = true try(id, nil, met.name, met.cont, met.x, met.y, met.z) end
        for _, s in ipairs(met.spots or {}) do
          any = true
          try(id, nil, met.name, s.cont, s.x, s.y, s.z)
        end
      end
      if not any then
        for _, s in ipairs(vol[id] or {}) do
          any = true
          try(id, nil, s.name, s.cont, s.x, s.y, s.z)
        end
      end
      if not any and q then
        for _, s in ipairs(q.spots or {}) do try(id, nil, q.name, s.cont, s.x, s.y, nil, true) end
      end
    end
  end
  if not best then
    for _, id in ipairs(t.objects) do
      local o = QZ.Object(id)
      for _, s in ipairs(o and o.spots or {}) do try(nil, id, o.name, s.cont, s.x, s.y, nil, true) end
    end
  end
  return best
end
-- Whether (x, y) on `cont` is in zone `zone` (Lay.ZoneOf's: a city counts as its zone), as "only this zone" reads it.
local function InZone(zone, cont, x, y)
  local R = ns.Router
  local at = R and R.ZoneAt and R.ZoneAt(Geo.Base(cont), x, y) or 0
  if at == 0 then at = ns.GPS and ns.GPS.LocateWorld and ns.GPS.LocateWorld(Geo.Base(cont), x, y) end
  return Lay.ZoneOf(at) == zone
end
-- The Quest Route's stops at the quests the character can pick up now (QuestieData's QZ.Available): each its giver
-- (Lay.QuestGiverSpot), "Pick up: <quest>" with the game's "!" (Nav's N.QUEST_BANG), `pickup` (done once the quest is
-- accepted, Nav.QuestStopDone), its quest's level (`questLevel`, for "Lowest level first", Nav.QuestBands). On the
-- player's continent only; `onlyZone` ("This zone only"): in the player's zone. The nearest PICKUP_MAX, the nearest
-- first. Not the ones the player took off a route this session (Nav's N.pickupDropped). Nil while Questie's quests are
-- still being looked through (the first look; QZ.Available starts it); {} without Questie.
Lay.PICKUP_MAX = 12
function Lay.PickupStops(onlyZone)
  local QZ = ns.QuestieData
  if not (QZ and QZ.PickupsReady and QZ.PickupsReady()) then return {} end
  local set = QZ.Available()
  if not set then return nil end
  local px, py, pcont = Geo.PlayerWorld()
  if not px then return {} end
  local myZone = onlyZone and Lay.ZoneOf(C_Map and C_Map.GetBestMapForUnit and C_Map.GetBestMapForUnit("player"))
  local log = {}
  for _, id in ipairs(Lay.LogQuests()) do log[id] = true end
  local N = ns.Nav
  local dropped = N and N.pickupDropped or {}
  local vol = VolunteerNpcs()
  local ids = {}
  for id in pairs(set) do ids[#ids + 1] = id end
  table.sort(ids)
  local found = {}
  for _, id in ipairs(ids) do
    if not log[id] and not dropped[id] then
      local s = Lay.QuestGiverSpot(id, pcont, px, py, vol)
      if s and (not myZone or InZone(myZone, s.cont, s.x, s.y)) then
        s.quest = id
        found[#found + 1] = s
      end
    end
  end
  table.sort(found, function(a, b)
    if a.d2 ~= b.d2 then return a.d2 < b.d2 end
    return a.quest < b.quest
  end)
  local bang = N and N.QUEST_BANG or "Interface\\GossipFrame\\AvailableQuestIcon"
  local out = {}
  for i = 1, math.min(#found, Lay.PICKUP_MAX) do
    local s = found[i]
    local brief = QZ.QuestBrief(s.quest)
    local title = brief and brief.name or QuestTitle(s.quest) or string.format(L["Quest %d"], s.quest)
    local lvl = brief and brief.level
    if lvl == -1 then lvl = nil end -- (one at your level: no band of its own)
    out[#out + 1] = { x = s.x, y = s.y, cont = s.cont, z = s.z, noHeight = s.noHeight,
      name = string.format(L["Pick up: %s"], title), questRoute = true, quest = s.quest, pickup = true, tex = bang,
      questLevel = lvl, npcId = s.id, npcName = s.id and s.name or nil }
  end
  return out
end
-- The NPC at a spot with no NPC of its own (Kooki3z, 2026-11-22, "consider /way points too": a /way, a guide's step):
-- the shipped NPCs' spawns and the ones talked to (ns.db.npcs) within `r` of (x, y) on `level`'s continent. With
-- `name` (the waypoint's text), only those it names: their name or title, or the text holding their name ("Talk to
-- Gelman Stonehand"); a text naming none of them: none. Several left: the nearest when it alone is that near, else
-- none (WAY_NPC_AMBIGUOUS_YD). { id, name, cont (the spawn's level), x, y, z } or nil.
Lay.WAY_NPC_YD, Lay.WAY_NPC_AMBIGUOUS_YD = 5, 1
-- A guide step's point at an NPC (Kooki3z 2026-11-30: "if the step is to go to a NPC and its X, Y matches our data then
-- route to the NPC instead so we know height"): the NPCs within GUIDE_NPC_YD of it (2D, its continent), the one its text
-- names, else the nearest. { id, name, cont, x, y, z } or nil.
-- A text naming an NPC who is NOT within GUIDE_NPC_YD (Lay.TextNamesNpc, anywhere on the continent): none, the step
-- keeps its own point and height (Kooki3z 2026-11-30: "fall back to whatever the guide's point is, don't try to
-- resolve it"; "Go to Executor Zygand" 35 yd from him was put on Faruza, 3.6 yd off the step's point).
Lay.GUIDE_NPC_YD = 10
function Lay.GuideNpc(level, x, y, text)
  local hasText = type(text) == "string" and text ~= ""
  local n = hasText and Lay.NpcNear(level, x, y, Lay.GUIDE_NPC_YD, text, true) or nil
  if n then return n end
  if hasText and Lay.TextNamesNpc(level, text) then return nil end
  return Lay.NpcNear(level, x, y, Lay.GUIDE_NPC_YD, nil, true)
end
-- A guide step that says whom to target (1.4.11, item 279, Kooki3z 2026-12-10 in Orgrimmar: RestedXP's "Talk to
-- Craven" step, `.target Craven Drok`, put the Target button on Mirket, the NPC nearest its point, 1.5 yd away; Craven
-- patrols the Cleft of Shadow 23 yd off): `targets` the names (or creature ids) the guide gives. Only an NPC of one of
-- them is that step's, never the nearest other: the one nearest the step's point within GUIDE_TARGET_YD on its
-- continent, from every NPC list we have, the same ones the search reads: the shipped spawns (Data/Npcs.lua, the
-- volunteers' finds merged in each update), every spot the player talked to one at (ns.db.npcs, a shipped NPC's
-- too: where it really stands now), and the volunteer sightings kept this install (AzerothGPS_Collected, only while
-- volunteering). A name matches whole ("Craven Drok") or as its first words ("Craven"). { id, name, cont, x, y, z,
-- d (yards from the point), src ("shipped", "talked", "seen") } or nil (none of them known: the step keeps its point,
-- the Target button targets the name).
Lay.GUIDE_TARGET_YD = 150
function Lay.GuideTargetNpc(level, x, y, targets)
  if not (level and x and y and type(targets) == "table" and targets[1]) then return nil end
  local base = Geo.Base(level)
  local names, ids = {}, {}
  for _, t in ipairs(targets) do
    if type(t) == "number" then ids[t] = true
    elseif type(t) == "string" and t ~= "" then
      if t:find("^%d+$") then ids[tonumber(t)] = true else names[#names + 1] = t:lower() end
    end
  end
  local function wanted(id, nm)
    if id and ids[id] then return true end
    if type(nm) ~= "string" then return false end
    nm = nm:lower()
    for _, w in ipairs(names) do
      if nm == w or nm:sub(1, #w + 1) == w .. " " then return true end
    end
    return false
  end
  local best
  local function try(id, nm, lv, sx, sy, sz, src)
    if not (lv and sx and sy) or Geo.Base(lv) ~= base then return end
    local d = math.sqrt((sx - x) ^ 2 + (sy - y) ^ 2)
    if d > Lay.GUIDE_TARGET_YD or (best and best.d <= d) then return end
    best = { id = id, name = nm, cont = lv, x = sx, y = sy, z = sz, d = d, src = src }
  end
  local list, byId = Lay.ShippedNpcs()
  for _, n in ipairs(list) do
    local nm = ns.NpcName and ns.NpcName(n.id, n.name) or n.name
    if wanted(n.id, nm) or wanted(n.id, n.name) then
      local sp = n.spawns
      for i = 1, #sp - 3, 4 do try(n.id, nm, sp[i], sp[i + 1], sp[i + 2], sp[i + 3], "shipped") end
    end
  end
  for id, n in pairs(NpcDB() or {}) do
    if type(id) == "number" and type(n) == "table" and not n.imported and wanted(id, n.name) then
      local nm = byId[id] and (ns.NpcName and ns.NpcName(id, byId[id].name) or byId[id].name) or n.name
      try(id, nm, n.cont, n.x, n.y, n.z, "talked")
      for _, s in ipairs(n.spots or {}) do try(id, nm, s.cont, s.x, s.y, s.z, "talked") end
    end
  end
  local col = rawget(_G, "AzerothGPS_Collected")
  local recs = type(col) == "table" and type(col.records) == "table" and col.records
  if recs and ns.Volunteers and ns.Volunteers.On and ns.Volunteers.On() then
    for _, r in pairs(recs) do
      if type(r) == "table" and (r.t == nil or r.t == "n") and tonumber(r.id) and wanted(tonumber(r.id), r.name) then
        try(tonumber(r.id), r.name, r.cont, r.x, r.y, r.z, "seen")
      end
    end
  end
  return best
end
-- True when `text` names an NPC on `level`'s continent (a shipped one's or one talked to's name, as a whole word or
-- words in it: "Go to Executor Zygand"; names under TEXT_NPC_MIN_LEN letters never count, "Al" in "Alliance").
Lay.TEXT_NPC_MIN_LEN = 3
function Lay.TextNamesNpc(level, text)
  if not (level and type(text) == "string" and text ~= "") then return false end
  local key = text:lower()
  local base = Geo.Base(level)
  local function word(c) return c ~= "" and c:find("^[%w]") ~= nil end -- (ASCII letters and digits only)
  local function names(nm)
    if type(nm) ~= "string" or #nm < Lay.TEXT_NPC_MIN_LEN then return false end
    nm = nm:lower()
    local init = 1
    while true do
      local a, b = key:find(nm, init, true)
      if not a then return false end
      if not word(key:sub(a - 1, a - 1)) and not word(key:sub(b + 1, b + 1)) then return true end
      init = a + 1
    end
  end
  local _, byId = Lay.ShippedNpcs()
  for _, n in ipairs((Lay.ShippedNpcs())) do
    local sp = n.spawns
    local here = false
    for i = 1, #sp - 3, 4 do
      if Geo.Base(sp[i]) == base then here = true break end
    end
    if here and names(ns.NpcName and ns.NpcName(n.id, n.name) or n.name) then return true end
  end
  for id, n in pairs(NpcDB() or {}) do
    if type(id) == "number" and type(n) == "table" and not byId[id] and not n.imported and names(n.name) then
      if n.cont and Geo.Base(n.cont) == base then return true end
      for _, s in ipairs(n.spots or {}) do
        if s.cont and Geo.Base(s.cont) == base then return true end
      end
    end
  end
  return false
end
-- (`nearest`: the nearest of several left, never none for being near each other: Lay.GuideNpc's)
function Lay.NpcNear(level, x, y, r, name, nearest)
  if not (level and x and y and r) then return nil end
  local base = Geo.Base(level)
  local key = type(name) == "string" and name ~= "" and name:lower() or nil
  local function named(nm, title)
    if not key then return true end
    nm = type(nm) == "string" and nm:lower() or nil
    title = type(title) == "string" and title:lower() or nil
    return (nm and (key == nm or key:find(nm, 1, true) ~= nil)) or (title and key == title) or false
  end
  local found, seen = {}, {}
  local function try(id, nm, title, lv, sx, sy, sz)
    if not (lv and sx and sy) or Geo.Base(lv) ~= base then return end
    local d2 = (sx - x) ^ 2 + (sy - y) ^ 2
    if d2 > r * r or not named(nm, title) then return end
    local f = seen[id]
    if f and f.d2 <= d2 then return end
    if not f then f = {} found[#found + 1] = f seen[id] = f end
    f.id, f.name, f.cont, f.x, f.y, f.z, f.d2 = id, nm, lv, sx, sy, sz, d2
  end
  local _, byId = Lay.ShippedNpcs()
  for _, n in ipairs((Lay.ShippedNpcs())) do
    local sp = n.spawns
    for i = 1, #sp - 3, 4 do
      if math.abs(sp[i + 1] - x) <= r and math.abs(sp[i + 2] - y) <= r then
        try(n.id, ns.NpcName and ns.NpcName(n.id, n.name) or n.name, n.title, sp[i], sp[i + 1], sp[i + 2], sp[i + 3])
      end
    end
  end
  for id, n in pairs(NpcDB() or {}) do
    if type(id) == "number" and type(n) == "table" and not byId[id] and not n.imported then
      try(id, n.name, n.title, n.cont, n.x, n.y, n.z)
      for _, sp in ipairs(n.spots or {}) do try(id, n.name, n.title, sp.cont, sp.x, sp.y, sp.z) end
    end
  end
  if #found == 0 then return nil end
  table.sort(found, function(a, b) return a.d2 < b.d2 end)
  if found[2] and not nearest and math.sqrt(found[2].d2) - math.sqrt(found[1].d2) < Lay.WAY_NPC_AMBIGUOUS_YD then return nil end
  if found[2] and not key and not nearest then return nil end -- (no text to tell them apart)
  local f = found[1]
  return { id = f.id, name = f.name, cont = f.cont, x = f.x, y = f.y, z = f.z }
end
-- Stop `stop` (a /way's, a guide step's) at an NPC (Lay.NpcNear within WAY_NPC_YD, by `name`): that NPC's creature
-- id and name, and its height when the stop has none (not with `noHeight`: a guide's step, its heights its own,
-- RestedXP.lua's X.Height), so the Target button and the floor rules apply. Returns it.
function Lay.AttachNpc(stop, name, noHeight)
  if not (stop and stop.x and stop.cont) or stop.npcId then return stop end
  local n = Lay.NpcNear(stop.cont, stop.x, stop.y, Lay.WAY_NPC_YD, name)
  -- (none of ours there: one of Questie's named so, with it installed (1.4.6, QuestieData.lua): its id and name only)
  if not n and name and ns.QuestieData then
    local q = ns.QuestieData.NpcNamedNear(name, stop.cont, stop.x, stop.y, Lay.WAY_NPC_YD)
    if q then stop.npcId, stop.npcName = q.id, q.name end
    return stop
  end
  if not n then return stop end
  stop.npcId, stop.npcName = n.id, n.name
  if stop.z == nil and not noHeight then stop.z = n.z end
  if Geo.Base(n.cont) == Geo.Base(stop.cont) and n.cont ~= stop.cont and stop.cont == Geo.Base(stop.cont) then
    stop.cont = n.cont -- (down in Undercity: its level)
  end
  return stop
end
-- The shipped flight master nearest (x, y) on `level`'s continent within FLIGHT_NPC_YD (a taxi node is a few yards off
-- its NPC: Thunder Bluff's 3.6 yd off Tal): { id, name, cont, x, y, z } or nil. `anyNpc`: any shipped NPC there, a
-- flight master or not (Nighthaven's two ship with gossip only: Nav.FlightMasterZ, a landing's height).
Lay.FLIGHT_NPC_YD = 15
function Lay.FlightMasterNear(level, x, y, anyNpc)
  if not (level and x and y) then return nil end
  local base = Geo.Base(level)
  local best, bd
  for _, n in ipairs((Lay.ShippedNpcs())) do
    if anyNpc or (n.svc and n.svc:find("f", 1, true)) then
      local sp = n.spawns
      for i = 1, #sp - 3, 4 do
        local d2 = (sp[i + 1] - x) ^ 2 + (sp[i + 2] - y) ^ 2
        if d2 <= Lay.FLIGHT_NPC_YD ^ 2 and Geo.Base(sp[i]) == base and (not bd or d2 < bd) then
          best, bd = { id = n.id, name = ns.NpcName and ns.NpcName(n.id, n.name) or n.name, cont = sp[i],
            x = sp[i + 1], y = sp[i + 2], z = sp[i + 3] }, d2
        end
      end
    end
  end
  return best
end
-- NPC `id`'s shipped spawn nearest (x, y) on `level`'s continent within FLIGHT_NPC_YD: { cont, x, y, z } or nil.
function Lay.NpcSpawnNear(id, level, x, y)
  local _, byId = Lay.ShippedNpcs()
  local n = id and byId[id]
  if not (n and level and x and y) then return nil end
  local base = Geo.Base(level)
  local best, bd
  local sp = n.spawns
  for i = 1, #sp - 3, 4 do
    local d2 = (sp[i + 1] - x) ^ 2 + (sp[i + 2] - y) ^ 2
    if d2 <= Lay.FLIGHT_NPC_YD ^ 2 and Geo.Base(sp[i]) == base and (not bd or d2 < bd) then
      best, bd = { cont = sp[i], x = sp[i + 1], y = sp[i + 2], z = sp[i + 3] }, d2
    end
  end
  return best
end
-- A city place's NPC (Kooki3z, 2026-11-22: "Locations that have a single trainer like the first aid trainer in
-- ironforge, have routing go to the NPC. If it has more than 1 just pick one of them"): the places (Data/CityPlaces.lua,
-- TownPlaces) are the guards' map spots, near the NPC but not at it, and often on another floor. By the place's kind
-- (its English name's ending, PLACE_NPC_KINDS: a trainer's `trainer`, else a service letter, Data/Npcs.lua's), the
-- shipped NPCs of the player's side (or both) offering it within PLACE_NPC_YD of the place's spot. One: it. Several: the
-- nearest the player while they're within PLACE_NPC_NEAR_YD of the place (in that city), else the nearest the place's
-- spot. None, or a kind with no NPC (a mailbox, a zeppelin): nil, the place's spot as before.
-- { id, name, cont (the spawn's level), x, y, z } or nil.
Lay.PLACE_NPC_YD, Lay.PLACE_NPC_NEAR_YD = 150, 500
Lay.PLACE_NPC_KINDS = {
  { "Alchemy Trainer", trainer = "Alchemy" }, { "Blacksmithing Trainer", trainer = "Blacksmithing" },
  { "Cooking Trainer", trainer = "Cooking" }, { "Enchanting Trainer", trainer = "Enchanting" },
  { "Engineering Trainer", trainer = "Engineering" }, { "First Aid Trainer", trainer = "First Aid" },
  { "Fishing Trainer", trainer = "Fishing" }, { "Herbalism Trainer", trainer = "Herbalism" },
  { "Leatherworking Trainer", trainer = "Leatherworking" }, { "Mining Trainer", trainer = "Mining" },
  { "Skinning Trainer", trainer = "Skinning" }, { "Tailoring Trainer", trainer = "Tailoring" },
  { "Druid Trainer", trainer = "DRUID" }, { "Hunter Trainer", trainer = "HUNTER" }, { "Mage Trainer", trainer = "MAGE" },
  { "Paladin Trainer", trainer = "PALADIN" }, { "Priest Trainer", trainer = "PRIEST" },
  { "Rogue Trainer", trainer = "ROGUE" }, { "Shaman Trainer", trainer = "SHAMAN" },
  { "Warlock Trainer", trainer = "WARLOCK" }, { "Warrior Trainer", trainer = "WARRIOR" },
  { "Weapon Master", trainer = "Weapon" }, { "Bank", svc = "b" }, { "Inn", svc = "i" }, { "Innkeeper", svc = "i" },
  { "Stable Master", svc = "s" }, { "Guild Master", svc = "p" }, { "Auction House", svc = "a" },
  { "Auctioneer", svc = "a" }, { "Battlemaster", svc = "m" }, { "Gryphon Master", svc = "f" },
  { "Wind Rider Master", svc = "f" }, { "Bat Handler", svc = "f" }, { "Hippogryph Master", svc = "f" },
  { "Flight Master", svc = "f" },
}
function Lay.PlaceNpcKind(name)
  if type(name) ~= "string" then return nil end
  local low = name:lower()
  for _, k in ipairs(Lay.PLACE_NPC_KINDS) do
    local e = k[1]:lower()
    if low == e or low:sub(-#e - 1) == " " .. e then return k end
  end
  return nil
end
-- Whether `name` is a shipped city or town place's (English) name.
function Lay.IsPlaceName(name)
  if type(name) ~= "string" then return false end
  if not Lay.placeNames then
    local t = {}
    for _, c in pairs(ns.CityPlaces or {}) do
      for _, p in ipairs(c) do if type(p[3]) == "string" then t[p[3]:lower()] = true end end
    end
    for _, c in pairs(ns.TownPlaces or {}) do
      for _, p in ipairs(c) do if type(p[1]) == "string" then t[p[1]:lower()] = true end end
    end
    for _, b in ipairs(ns.TownBanks or {}) do t[b[1]:lower()] = true end
    Lay.placeNames = t
  end
  return Lay.placeNames[name:lower()] == true
end
function Lay.PlaceNpc(name, level, x, y, px, py, pcont)
  local k = Lay.IsPlaceName(name) and Lay.PlaceNpcKind(name)
  if not (k and level and x and y) then return nil end
  local fac = ns.Nav and ns.Nav.Faction and ns.Nav.Faction() or false
  local base = Geo.Base(level)
  local nearPlayer = px and pcont and Geo.Base(pcont) == base
    and (px - x) ^ 2 + (py - y) ^ 2 <= Lay.PLACE_NPC_NEAR_YD ^ 2
  local fx, fy = nearPlayer and px or x, nearPlayer and py or y
  -- (a trainer whose title is the kind's own, "Mage Trainer", before one who only trains that class: Undercity's
  -- Portal Trainer Lexington Mortaim trains mages too and stands nearer, Kooki3z 2026-11-23)
  local kind = k[1]:lower()
  local best, bd, bt
  for _, n in ipairs((Lay.ShippedNpcs())) do
    local offers = (k.trainer and n.trainer == k.trainer) or (k.svc and n.svc and n.svc:find(k.svc, 1, true) ~= nil)
    if offers and (n.side == "B" or not fac or n.side == fac) then
      local tier = (k.trainer and type(n.title) == "string" and n.title:lower() ~= kind) and 0 or 1
      local sp = n.spawns
      for i = 1, #sp - 3, 4 do
        if Geo.Base(sp[i]) == base and (sp[i + 1] - x) ^ 2 + (sp[i + 2] - y) ^ 2 <= Lay.PLACE_NPC_YD ^ 2 then
          local d2 = (sp[i + 1] - fx) ^ 2 + (sp[i + 2] - fy) ^ 2
          if not bt or tier > bt or (tier == bt and d2 < bd) then
            best, bd, bt = { id = n.id, name = ns.NpcName and ns.NpcName(n.id, n.name) or n.name, cont = sp[i],
              x = sp[i + 1], y = sp[i + 2], z = sp[i + 3] }, d2, tier
          end
        end
      end
    end
  end
  return best
end
-- The window of an NPC opening (L.NPC_EVENTS): who it is and where the player stands. `options`: the gossip's.
function Lay.OnNpcWindow(event, options)
  local kind = Lay.NPC_EVENTS[event]
  if not kind or not UnitGUID then return false end
  if event == "GOSSIP_SHOW" and Lay.IsGuardMenu(options) then return false end -- (a guard's directions)
  local guid, name = UnitGUID("npc"), UnitName("npc")
  if ns.IsSecret(guid) or ns.IsSecret(name) or not name then return false end
  local id = ns.Nav and ns.Nav.NpcOf(guid)
  if not id then return false end -- (an object's: a quest from a board, a chest)
  if ns.Nav.OnNpcWindow then ns.Nav.OnNpcWindow(id) end -- (the route's stop at it: reached)
  if Geo.Simulated() then return false end -- (the dev tools' simulated player: not where the NPC is)
  local px, py, cont = Geo.PlayerWorld()
  if not px then return false end -- (in a dungeon: no position)
  if ns.Nav.InstanceLevel and ns.Nav.InstanceLevel(cont) then return false end
  local level = ns.Nav.PlayerLevel and ns.Nav.PlayerLevel(cont) or cont -- (down in Undercity: its level)
  local place = GetSubZoneText and GetSubZoneText()
  if ns.IsSecret(place) or place == "" then place = GetZoneText and GetZoneText() end
  if ns.IsSecret(place) or place == "" then place = nil end
  local z = ns.Nav.FollowedZ and ns.Nav.FollowedZ(level) -- (the floor followed: in a building, a city)
  -- (down in a city's level or in a capital, the NPC's own height where it's shipped: the player's floor, followed from
  -- there, and the one learned; the floor followed can be a walkway over them, Undercity 2026-11-14)
  local inCity = (ns.CityLevels and ns.CityLevels[level]) or (ns.Nav.InCapital and ns.Nav.InCapital(level, px, py))
  -- (the shipped NPCs not read yet: read in a background job, the height put on a moment later, Lay.NpcZLater. Read
  -- in the window's frame, the 15k lines were 24 ms and 4.4 MB in the game harness: Kooki3z's StutterAlert,
  -- 2026-12-16, the first auctioneer opened in Orgrimmar, a 147 ms frame with 36 ms of it ours)
  local later = inCity and not Lay.ShippedNpcsReady() and Lay.NpcZLater(id, name, level, px, py)
  local sz = inCity and not later and Lay.ShippedSpawnZ(id, name, level, px, py)
  if sz and ns.Nav.AnchorFloor and ns.Nav.AnchorFloor(level, px, py, sz) then z = sz end
  local new = Lay.NoteNpc(id, name, Lay.NpcTitle("npc") or (kind ~= "NPC" and kind or nil), level, px, py, place, z)
  if later then later.new = new end
  Lay.NoteNpcQuests(id, Lay.WindowQuests(event))
  -- (its faction, for the search: L.NpcFaction. "Neutral": the goblins' towns, and anyone the game gives none)
  local f = UnitFactionGroup and UnitFactionGroup("npc")
  local rec = NpcDB() and NpcDB()[id]
  if rec and not ns.IsSecret(f) then
    rec.faction = (f == "Alliance" or f == "Horde") and f or "Neutral"
  end
  if event == "MERCHANT_SHOW" then
    Lay.NoteMerchant(id)
    Lay.NoteMerchantItems(id)
  end
  return new
end
-- The shipped height of NPC `id` (`name`), its window opened with the player at (x, y) on `level`, put on when the
-- shipped NPCs are read in the background (Lay.ShippedNpcsLater): the floor followed anchored to it while the player
-- is still by it (NPC_FLOOR_YD), and kept as the record's height there (as L.OnNpcWindow does when they're read).
-- False when they can't be read later (the tests' way: read now).
Lay.npcZPending = {}
function Lay.NpcZLater(id, name, level, x, y)
  local q = Lay.npcZPending
  local p = { id = id, name = name, level = level, x = x, y = y }
  q[#q + 1] = p
  if Lay.ShippedNpcsLater(Lay.FinishNpcZ) then return p end
  q[#q] = nil
  return false
end
function Lay.FinishNpcZ()
  if not Lay.ShippedNpcsReady() then return end
  local q = Lay.npcZPending
  Lay.npcZPending = {}
  for _, p in ipairs(q) do
    local sz = Lay.ShippedSpawnZ(p.id, p.name, p.level, p.x, p.y)
    if sz then
      local px, py = Geo.PlayerWorld()
      local anchored = px and (px - p.x) ^ 2 + (py - p.y) ^ 2 <= Lay.NPC_FLOOR_YD ^ 2 and ns.Nav.AnchorFloor
        and ns.Nav.AnchorFloor(p.level, p.x, p.y, sz)
      local rec = NpcDB() and NpcDB()[p.id]
      local spot = rec and Lay.NpcSpotNear(rec, p.level, p.x, p.y)
      -- (as the window's frame would have: a new record's height, else a spot's not known yet)
      if anchored and spot and spot.z ~= sz and (p.new or spot.z == nil) then
        spot.z = sz
        ns.MarkUnsaved("npc:" .. p.id .. ":z", "add")
      end
    end
  end
end
-- A vendor's window open (asked 2026-11-14: "repair" and "vendor" in the search, nearest first): NPC `id` is a vendor
-- (`vendor`), and whether it repairs (`repair`: CanMerchantRepair, the merchant window's own; left unknown, nil, when
-- the client doesn't give it or hides it). Older records have neither: a vendor by its title (L.NpcIsVendor).
function Lay.NoteMerchant(id)
  local n = NpcDB() and NpcDB()[id]
  if not n then return false end
  local changed = not n.vendor
  n.vendor = true
  if CanMerchantRepair then
    local ok, can = pcall(CanMerchantRepair)
    if ok and not ns.IsSecret(can) then
      can = (can and can ~= 0) and true or false -- (1/nil in the old API, a boolean in the new)
      if n.repair ~= can then n.repair, changed = can, true end
    end
  end
  if changed then ns.MarkUnsaved("npc:" .. id .. ":vendor", "add") end
  return changed
end
-- What the open vendor sells (asked 2026-11-15, the user's "Both": the shipped lists, Data/VendorItems.lua, and each
-- vendor's real stock learned here, which wins): every item its window lists, kept with NPC `id` as `sells` =
-- { [item id] = { name = the client's, kind = "a" arrows / "b" bullets / nil } }. Added to, never taken from (keep data
-- forever: an item sold out comes back). Again on MERCHANT_UPDATE (names the client hadn't loaded yet). Whether any
-- was new; then L.sellsVersion goes up (the search's index made again).
Lay.sellsVersion = 0
function Lay.NoteMerchantItems(id)
  local n = NpcDB() and NpcDB()[id]
  if not (n and GetMerchantNumItems) then return false end
  local ok, count = pcall(GetMerchantNumItems)
  if not ok or type(count) ~= "number" or ns.IsSecret(count) then return false end
  local changed = false
  for i = 1, count do
    local item, name, kind = Lay.MerchantItem(i)
    if item then
      n.sells = n.sells or {}
      local had = n.sells[item]
      if not had then
        n.sells[item], changed = { name = name, kind = kind }, true
      elseif (name and had.name ~= name) or (kind and had.kind ~= kind) then
        had.name, had.kind, changed = name or had.name, kind or had.kind, true
      end
    end
  end
  if changed then
    Lay.sellsVersion = Lay.sellsVersion + 1
    ns.MarkUnsaved("npc:" .. id .. ":sells", "add")
  end
  return changed
end
-- The open vendor's item `i`: its item id, name (nil when not loaded yet) and kind ("a" arrows, "b" bullets, nil), or nil.
function Lay.MerchantItem(i)
  local function safe(fn, ...)
    if not fn then return nil end
    local ok, a = pcall(fn, ...)
    if ok and not ns.IsSecret(a) then return a end
    return nil
  end
  local id = safe(GetMerchantItemID, i)
  if type(id) ~= "number" then
    local link = safe(GetMerchantItemLink, i)
    id = type(link) == "string" and tonumber(link:match("item:(%d+)")) or nil
  end
  if not id then return nil end
  local info = C_MerchantFrame and safe(C_MerchantFrame.GetItemInfo, i)
  local name = type(info) == "table" and info.name or safe(GetMerchantItemInfo, i)
  if type(name) ~= "string" or ns.IsSecret(name) or name == "" then name = nil end
  local kind
  local instant = GetItemInfoInstant or (C_Item and C_Item.GetItemInfoInstant)
  if instant then
    local ok, _, _, _, _, _, class, sub = pcall(instant, id)
    if ok and class == 6 and not ns.IsSecret(sub) then kind = sub == 2 and "a" or sub == 3 and "b" or nil end
  end
  return id, name, kind
end
-- The vendor window's list changing (its items' names loaded): the open vendor's stock noted again.
function Lay.OnMerchantUpdate()
  if not UnitGUID then return false end
  local guid = UnitGUID("npc")
  if ns.IsSecret(guid) or not guid then return false end
  local id = ns.Nav and ns.Nav.NpcOf(guid)
  return id and Lay.NoteMerchantItems(id) or false
end
-- Whether NPC record `n` sells (its window was a vendor's: `vendor`; an older record by its title, the window's kind
-- when it had none of its own).
function Lay.NpcIsVendor(n)
  return n.vendor == true or (n.title ~= nil and (n.title == L["Vendor"] or n.title == "Vendor"))
end
-- NPC record `n`'s spot within NPC_SAME_YD of (x, y) on level `cont` (the record itself for its first), or nil.
function Lay.NpcSpotNear(n, cont, x, y)
  local function near(c, sx, sy)
    return c and sx and Geo.Base(c) == Geo.Base(cont) and (sx - x) ^ 2 + (sy - y) ^ 2 <= Lay.NPC_SAME_YD ^ 2
  end
  if near(n.cont, n.x, n.y) then return n end
  for _, s in ipairs(n.spots or {}) do
    if near(s.cont, s.x, s.y) then return s end
  end
  return nil
end
-- NPC record `n` at its spot nearest the player (on their continent first): a copy with that spot's cont, x, y, place.
-- `allow(spot)`: only those spots (none allowed: nil).
function Lay.NearestNpcSpot(n, allow)
  local px, py, pc = Geo.PlayerWorld()
  local best, bd = { n.cont, n.x, n.y, n.place, n.z }, math.huge
  local spots = { { cont = n.cont, x = n.x, y = n.y, place = n.place, z = n.z } }
  for _, s in ipairs(n.spots or {}) do spots[#spots + 1] = s end
  local any = false
  for _, s in ipairs(spots) do
    if s.cont and s.x and (not allow or allow(s)) then
      any = true
      local d = (px and pc and Geo.Base(s.cont) == Geo.Base(pc)) and (s.x - px) ^ 2 + (s.y - py) ^ 2 or 1e30
      if d < bd then best, bd = { s.cont, s.x, s.y, s.place, s.z }, d end
    end
  end
  if allow and not any then return nil end
  return { name = n.name, title = n.title, imported = n.imported, common = n.common, vendor = Lay.NpcIsVendor(n) or nil,
    repair = n.repair, cont = best[1], x = best[2], y = best[3], place = best[4], z = best[5] }
end
-- The NPCs to search: { { name, title, cont, x, y, imported }, ... }; common ones only with the option (asked
-- 2026-10-06), at their spot nearest the player.
-- An NPC's side for the search (the user's 1.1.6 test pass, 2026-10-07: "routing to an opposing faction NPC
-- shouldn't show up in the list"; the NPCs met are account-wide, so the other faction's character's were offered):
-- "A", "H" or "N" (neutral). Talked to since, as the game gave it (`faction`, L.OnNpcWindow); else (met before, or
-- imported) by where `spot` (default: its own) stands for a player of side `mine`: within the other faction's guards'
-- reach (Data/Hostile.lua, the circles routes keep out of) is theirs, anywhere else neutral (offered).
function Lay.NpcFaction(n, mine, spot)
  local f = n.faction
  if f == "Alliance" then return "A" elseif f == "Horde" then return "H" elseif f == "Neutral" then return "N" end
  spot = spot or n
  local cont = spot.cont and Geo.Base(spot.cont)
  local list = (mine == "A" or mine == "H") and cont and ns.Hostile and ns.Hostile[cont] and ns.Hostile[cont][mine]
  if not (list and spot.x and spot.y) then return "N" end
  for i = 1, #list - 2, 3 do
    if (list[i] - spot.x) ^ 2 + (list[i + 1] - spot.y) ^ 2 <= list[i + 2] ^ 2 then return mine == "A" and "H" or "A" end
  end
  return "N"
end
-- `allCommon`: the common ones too, with the option off (the search's generic words: "repair", "vendor"; asked
-- 2026-11-14); each has `common` set, so the search can tell them.
function Lay.KnownNpcs(allCommon)
  return (Lay.KnownNpcsWithIds(allCommon))
end
-- L.KnownNpcs' list, and each one's creature id by its place in it (the search merges it with the shipped NPC).
function Lay.KnownNpcsWithIds(allCommon)
  local out = {}
  local s = ns.settings and ns.settings.gps
  local withCommon = allCommon or (s and s.searchCommonNpcs)
  local mine = ns.Nav and ns.Nav.Faction and ns.Nav.Faction()
  local theirs = mine == "A" and "H" or mine == "H" and "A" or nil
  local function ours(n, spot) return not (theirs and Lay.NpcFaction(n, mine, spot) == theirs) end
  local ids = {}
  for id, n in pairs(NpcDB() or {}) do
    if n.name and n.x then
      if not n.common then
        if ours(n, n) then out[#out + 1] = n ids[#out] = id end
      elseif withCommon then -- (met in many places: the nearest of those on the player's side)
        local spot = Lay.NearestNpcSpot(n, function(s) return ours(n, s) end)
        if spot then out[#out + 1] = spot ids[#out] = id end
      end
    end
  end
  return out, ids
end

-- Every friendly NPC, shipped (Data/Npcs.lua, `agps npcs`; asked 2026-11-14: "the search function for
-- repairs/trainers/etc should always show for any NPC", the user's choice "Ship all NPCs"): read from its one string at
-- the first search, not at login. Each { id, name, title, svc (the services' letters: "v" vendor, "r" repairs, "t"
-- trainer, "f" flight master, "i" innkeeper, "b" banker, "a" auctioneer, "s" stable master, "q" quests...), trainer
-- ("MAGE", "Mining", "Weapon", "Riding", "Pet" or nil), side ("A", "H", "B"), spawns = { level, x, y, z, ... } }; and
-- { [id] = that }, and { [its name, lower case] = { those of that name } }. Read again when the string changes (the
-- tests' own).
-- (`paced`: in a background job, a pause every SHIPPED_NPCS_PACE lines when its slice is over; the warm-up's, and the
-- map's NPC dots asked before it's done (Lay.ShippedNpcsLater). Read in a frame, the 15k lines were 80 ms of the map's
-- frame on the slow client's clock: the stutter sweep, 2026-12-09)
Lay.SHIPPED_NPCS_PACE = 64
function Lay.ShippedNpcs(paced)
  local packed = ns.NpcsPacked
  if Lay.shippedFrom == packed and Lay.shippedNpcs then return Lay.shippedNpcs, Lay.shippedById, Lay.shippedByName end
  local R = paced and ns.Router
  local pace = R and R.SliceOver and Lay.SHIPPED_NPCS_PACE or nil
  local lines = 0
  local out, byId, byName = {}, {}, {}
  -- (stand-ins: WoW Forever's own NPCs from Wowhead's pages, unverified, till logged in game: standin.py)
  local standin = {}
  for sid in tostring(ns.NpcsStandIn or ""):gmatch("%d+") do standin[tonumber(sid)] = true end
  if type(packed) == "string" then
    for line in packed:gmatch("[^\n]+") do
      lines = lines + 1
      if pace and lines % pace == 0 and R.SliceOver() then coroutine.yield() end
      local id, name, title, svc, trainer, side, spawns =
        line:match("^(%d+)|([^|]*)|([^|]*)|([^|]*)|([^|]*)|([^|]*)|(.*)$")
      id = tonumber(id)
      if id and name ~= "" then
        local sp = {}
        for lv, x, y, z in spawns:gmatch("(%-?%d+) (%-?[%d%.]+) (%-?[%d%.]+) (%-?[%d%.]+)") do
          local k = #sp
          sp[k + 1], sp[k + 2], sp[k + 3], sp[k + 4] = tonumber(lv), tonumber(x), tonumber(y), tonumber(z)
        end
        if sp[1] then
          local n = { id = id, name = name, title = title ~= "" and title or nil, svc = svc,
            trainer = trainer ~= "" and trainer or nil, side = side, spawns = sp, standin = standin[id] or nil }
          out[#out + 1], byId[id] = n, n
          local key = name:lower()
          byName[key] = byName[key] or {}
          byName[key][#byName[key] + 1] = n
        end
      end
    end
  end
  -- (read meanwhile in a frame, Lay.ShippedNpcs(): that one kept, the tables the same ones from then on)
  if Lay.shippedFrom == packed and Lay.shippedNpcs then return Lay.shippedNpcs, Lay.shippedById, Lay.shippedByName end
  Lay.shippedFrom, Lay.shippedNpcs, Lay.shippedById, Lay.shippedByName = packed, out, byId, byName
  return out, byId, byName
end
function Lay.ShippedNpcsReady()
  return Lay.shippedFrom == ns.NpcsPacked and Lay.shippedNpcs ~= nil
end
-- In a frame of the game's with the shipped NPCs not read yet: read in a background job (`done` after), true meanwhile.
-- Else (read, the tests' way, in a job already) false: Lay.ShippedNpcs() answers at once.
function Lay.ShippedNpcsLater(done)
  if Lay.ShippedNpcsReady() then return false end
  local R = ns.Router
  if not (R and R.Background and R.WARM and not R.SYNC_WALKS) or (ns.CanYield and ns.CanYield()) then return false end
  R.Background("shippednpcs", function() Lay.ShippedNpcs(true) return true end, done, true)
  return true
end
-- The shipped NPC that NPC record `n` (talked to: ns.db.npcs[id]) is: by its creature id, else one of its name with a
-- spawn within NPC_SAME_YD of its spot (a creature id the data does not have: the same NPC). Nil when none.
function Lay.ShippedFor(id, n)
  local _, byId, byName = Lay.ShippedNpcs()
  if id and byId[id] then return byId[id] end -- (the game's own ids: its name may be in the client's language)
  if not (n and n.name and n.cont and n.x) then return nil end
  local base = Geo.Base(n.cont)
  for _, s in ipairs(byName[n.name:lower()] or {}) do
    local sp = s.spawns
    for i = 1, #sp - 3, 4 do
      if Geo.Base(sp[i]) == base and (sp[i + 1] - n.x) ^ 2 + (sp[i + 2] - n.y) ^ 2 <= Lay.NPC_SAME_YD ^ 2 then return s end
    end
  end
  return nil
end
-- The height of shipped NPC `id` (else the one named `name` there: L.ShippedFor) at its spawn within NPC_FLOOR_YD of
-- (x, y) on level `level`, the game's, or nil: its window open, the player stands by it (L.OnNpcWindow).
Lay.NPC_FLOOR_YD = 8
function Lay.ShippedSpawnZ(id, name, level, x, y)
  local n = Lay.ShippedFor(id, { name = name, cont = level, x = x, y = y })
  local sp = n and n.spawns
  local best, bd = nil, Lay.NPC_FLOOR_YD ^ 2
  for i = 1, sp and #sp - 3 or 0, 4 do
    local d = (sp[i + 1] - x) ^ 2 + (sp[i + 2] - y) ^ 2
    if sp[i] == level and d <= bd then best, bd = sp[i + 3], d end
  end
  return best
end
-- What the shipped vendors sell (Data/VendorItems.lua, `agps vendors`; asked 2026-11-15: "arrows" or "sharp arrow"
-- should send the player to the closest vendor that sells them): read from its one string at the first search. Items
-- { [item id] = { name (English), kind ("a" arrows, "b" bullets, or nil) } }, and { [npc id] = { item ids } } (a list
-- several vendors share is one table). An emulator's lists: the stock learned (L.NoteMerchantItems) wins.
function Lay.VendorItems()
  local packed = ns.VendorItemsPacked
  if Lay.vendorFrom == packed and Lay.vendorItems then return Lay.vendorItems, Lay.vendorSells end
  local items, sells, order, inItems = {}, {}, {}, true
  -- (in the search's background job: paused by the frame's slice, as GPSFrame's G.VendorIndex, 1.4.14)
  local G, looks = ns.GPS, 0
  local Breathe = G and G.SearchBreathe or function() end
  if type(packed) == "string" then
    for line in packed:gmatch("[^\n]+") do
      looks = looks + 1
      Breathe(looks)
      if line == "#" then
        inItems = false
      elseif inItems then
        local id, kind, name = line:match("^(%d+)|(%a?)|(.+)$")
        id = tonumber(id)
        if id then
          order[#order + 1] = id
          items[id] = { name = name, kind = kind ~= "" and kind or nil }
        end
      else
        local npc, rest = line:match("^(%d+)|(.+)$")
        npc = tonumber(npc)
        if npc then
          local same = tonumber(rest:match("^=(%d+)$") or "")
          if same then
            sells[npc] = sells[same]
          else
            local list = {}
            for k in rest:gmatch("[^,]+") do list[#list + 1] = order[(tonumber(k, 36) or -1) + 1] end
            sells[npc] = list
          end
        end
      end
    end
  end
  if Lay.vendorFrom == packed and Lay.vendorItems then return Lay.vendorItems, Lay.vendorSells end -- (made meanwhile)
  Lay.vendorFrom, Lay.vendorItems, Lay.vendorSells = packed, items, sells
  return items, sells
end
-- Whether shipped NPC `n` offers service `letter` (L.ShippedNpcs' `svc`).
function Lay.NpcOffers(n, letter)
  return n.svc ~= nil and n.svc:find(letter, 1, true) ~= nil
end
-- Shipped NPC `n`'s spawn nearest (x, y) on the player's continent `cont` (any level over it: Undercity's too), else
-- its first: level, x, y, z, and where it starts in n.spawns (a mob's camp levels: Lay.MobCampLevels).
function Lay.NearestSpawn(n, x, y, cont)
  local sp = n.spawns
  local base = cont and Geo.Base(cont)
  local bi, bd = 1, math.huge
  for i = 1, #sp - 3, 4 do
    if x and base and Geo.Base(sp[i]) == base then
      local d = (sp[i + 1] - x) ^ 2 + (sp[i + 2] - y) ^ 2
      if d < bd then bi, bd = i, d end
    end
  end
  return sp[bi], sp[bi + 1], sp[bi + 2], sp[bi + 3], bi
end
-- Every enemy mob, shipped (Data/Mobs.lua, `agps mobs`; 1.4.0, Kooki3z 2026-11-22: "add all enemy mobs to the search
-- function, only showing the closest one in the list"): read from its one string at the first search, never at login,
-- and only each line's head (id, name, levels, side): a mob's spawns are read when the search finds it (L.MobSpawns).
-- Each { id, name, lo, hi (its levels), side (the enemy of "A", "H" or "B": both), rank (creature_template's: 0
-- normal, 1 elite, 2 rare elite, 3 boss, 4 rare; item 91), src, at (its spawns' text is src's from `at` to the line's
-- end, cut only once the mob is listed, L.MobSpawns: copying every mob's spawns at the first search, and a pattern
-- walking through them, were most of its cost, #1034) }. Read again when the string changes (the tests' own).
Lay.MOB_HEAD = "^(%d+)|([^|\n]+)|(%d+)|(%d+)|(%a)|(%d)|()"
function Lay.ShippedMobs()
  local packed = ns.MobsPacked
  if Lay.mobsFrom == packed and Lay.shippedMobs then return Lay.shippedMobs end
  local out = {}
  if type(packed) == "string" then
    -- (line by line, each line's end found plainly and only its head matched)
    local find, match, head, pos = string.find, string.match, Lay.MOB_HEAD, 1
    while true do
      local nl = find(packed, "\n", pos, true)
      local id, name, lo, hi, side, rank, at = match(packed, head, pos)
      if id then
        out[#out + 1] = { id = tonumber(id), name = name, lo = tonumber(lo), hi = tonumber(hi), side = side,
          rank = tonumber(rank), src = packed, at = at }
      end
      if not nl then break end
      pos = nl + 1
    end
  end
  Lay.mobsFrom, Lay.shippedMobs = packed, out
  return out
end
-- Mob `m`'s spawns (L.ShippedMobs), as a shipped NPC's: { level, x, y, z, ... }. Read from its text the first time
-- (`level x y z dx dy dz ...` a level, split by ";"), then kept.
function Lay.MobSpawns(m)
  if m.spawns then return m.spawns end
  local sp = {}
  local text = m.packed or ""
  if m.src then
    local nl = m.src:find("\n", m.at, true)
    text = m.src:sub(m.at, (nl or 0) - 1)
  end
  for whole in text:gmatch("[^;]+") do
    local group, k, lv, x, y, z = whole, 0
    -- (a group "lo,hi:level x y z ...": its camps' own levels, not the line's; m.campLo / m.campHi by each camp's
    -- place in sp, Lay.MobCampLevels. 1.4.8, Kooki3z 2026-12-05: each camp shows its own levels)
    local lo, hi, rest = whole:match("^(%d+),(%d+):(.*)$")
    if lo then
      group, lo, hi = rest, tonumber(lo), tonumber(hi)
      m.campLo, m.campHi = m.campLo or {}, m.campHi or {}
    end
    for txt in group:gmatch("%-?%d+") do
      local v = tonumber(txt)
      k = k + 1
      if k == 1 then
        lv = v
      elseif k == 2 then
        x = v
      elseif k == 3 then
        y = v
      elseif k == 4 then
        z = v
      else
        local j = (k - 5) % 3
        if j == 0 then x = x + v elseif j == 1 then y = y + v else z = z + v end
      end
      if k >= 4 and (k - 4) % 3 == 0 then
        local n = #sp
        sp[n + 1], sp[n + 2], sp[n + 3], sp[n + 4] = lv, x, y, z
        if lo then m.campLo[n + 1], m.campHi[n + 1] = lo, hi end
      end
    end
  end
  m.spawns = sp
  return sp
end
-- Mob `m`'s levels at its camp starting at `i` in its spawns (L.MobSpawns; Layers.NearestSpawn's fifth value): the
-- camp's own, else the line's (all its camps').
function Lay.MobCampLevels(m, i)
  local lo = i and m.campLo and m.campLo[i]
  if lo then return lo, m.campHi[i] end
  return m.lo, m.hi
end
-- The floor (z) learned for NPC record `n` (talked to: L.NoteNpc) at a spot within LEARNED_Z_YD of (x, y) on level
-- `level`, or nil: the search's stop at a shipped NPC takes the learned floor first (where the player was followed
-- there), else the spawn's own height.
Lay.LEARNED_Z_YD = 15
function Lay.LearnedZ(n, level, x, y)
  if not n then return nil end
  local function at(s)
    return s.z and s.cont == level and s.x and (s.x - x) ^ 2 + (s.y - y) ^ 2 <= Lay.LEARNED_Z_YD ^ 2
  end
  if at(n) then return n.z end
  for _, s in ipairs(n.spots or {}) do
    if at(s) then return s.z end
  end
  return nil
end
-- Import NPCs from /way lines ("/way Elwynn Forest 42.1 65.9 Innkeeper Farley"): unconfirmed until talked to.
-- Returns added, skipped (known by that name), errors.
function Lay.ImportNpcs(text)
  local stops, errors = ns.Import.Parse(text, C_Map and C_Map.GetBestMapForUnit and C_Map.GetBestMapForUnit("player"))
  local added, skipped = 0, 0
  if not NpcDB() then return 0, 0, errors end
  local known = Lay.TalkedToNames()
  for _, d in ipairs(stops) do
    if d.unnamed then -- (no name: Parse's "Zone x, y")
      errors[#errors + 1] = L["a line with no NPC name"]
    elseif Lay.AddImportedNpc(d.cont, d.x, d.y, d.name, nil, known) then
      added = added + 1
    else
      skipped = skipped + 1
    end
  end
  if added > 0 then ns.MarkUnsaved("import:npcs:" .. (time and time() or 0), "add") end -- (one change for them all)
  return added, skipped, errors
end
-- The names (lowercase) of the NPCs talked to: { [name] = true }.
function Lay.TalkedToNames()
  local known = {}
  for _, n in pairs(NpcDB() or {}) do
    if n.name and not n.imported then known[n.name:lower()] = true end
  end
  return known
end
-- An imported NPC (`name`, `title` or nil, at (x, y) on level `cont`): kept unconfirmed until talked to, unless one of
-- that name is known already (talked to: `known`, L.TalkedToNames(), made once for a whole import; or imported).
-- Whether it was added.
function Lay.AddImportedNpc(cont, x, y, name, title, known)
  local db = NpcDB()
  name = name and ns.MapText.CleanName(name)
  if not (db and cont and x and y and name and name ~= "") then return false end
  local key = "imp:" .. name:lower()
  if db[key] or (known or Lay.TalkedToNames())[name:lower()] then return false end
  db[key] = { name = name, title = title, cont = cont, x = x, y = y, imported = true }
  return true -- (the import counts as one unsaved change: its caller's)
end

-- The underground city level a place on `cont` is down in (on its floors), or nil. A guard
-- may mark it on the continent's map (asked up top, say), but city places are down there.
function Lay.CityLevelAt(cont, x, y)
  -- (any floor of its there: a trainer's booth or a counter is blocked, but down there)
  local P, N = ns.Passability, ns.Nav
  for id, l in pairs(ns.CityLevels or {}) do
    if l.base == cont and ((N and N.CityHeight and N.CityHeight(id, x, y)) or (P and P.IsOpen(id, x, y))) then return id end
  end
  return nil
end

-- The height (the game's) of the city place named `name` near (x, y) on `cont` (a guard's
-- directions to it, a spot a guard pointed out), from Data/CityPlaces.lua; nil when none.
Lay.PLACE_Z_YD = 25
function Lay.PlaceZ(cont, x, y, name)
  if not (name and ns.CityPlaces) then return nil end
  local want = name:lower()
  for ui, c in pairs(ns.CityPlaces) do
    for _, p in ipairs(c) do
      if p[4] and p[3]:lower() == want then
        local px, py, pc = Lay.MapToWorld(ui, p[1] / 100, p[2] / 100)
        if px and Geo.Base(pc) == Geo.Base(cont) and (px - x) ^ 2 + (py - y) ^ 2 <= Lay.PLACE_Z_YD ^ 2 then return p[4] end
      end
    end
  end
  for _, t in pairs(ns.TownPlaces or {}) do
    for _, p in ipairs(t) do
      if p.z and t.cont == Geo.Base(cont) and p[1]:lower() == want and (p.x - x) ^ 2 + (p.y - y) ^ 2 <= Lay.PLACE_Z_YD ^ 2 then
        return p.z
      end
    end
  end
  return nil
end

-- The shipped place (its English name, Data/CityPlaces.lua or TownPlaces) a guard's map marker named `name` at (x, y)
-- on `cont` marks, or nil. The game's names aren't always ours (item 97, Kooki3z 2026-11-26: a guard's "Orgrimmar
-- Hunter's Hall" is our "Orgrimmar Hunter Trainer"; the server's list has "Bank of Orgrimmar", "Undercity Warrior
-- Trainers"): taken by name, the stop had no height, no NPC and no Target button, and in the hall it said "Below you,
-- 50 yd down" by the rock's height under it. The same name; else the nearest within PLACE_Z_YD whose service starts as
-- the marker's first word does (or that word as it: "Tailor", "Tailoring Trainer"), the city's name, "of", "the", "'s"
-- and a plural's "s" left out; else, in another language's client (its names not ours), the only place within
-- GUARD_PLACE_YD.
Lay.GUARD_PLACE_YD = 12
local function PlacesNear(cont, x, y, r)
  local out = {}
  local base = Geo.Base(cont)
  for ui, c in pairs(ns.CityPlaces or {}) do
    for _, p in ipairs(c) do
      local px, py, pc = Lay.MapToWorld(ui, p[1] / 100, p[2] / 100)
      local d2 = px and Geo.Base(pc) == base and (px - x) ^ 2 + (py - y) ^ 2
      if d2 and d2 <= r * r then out[#out + 1] = { name = p[3], town = c.city, d2 = d2 } end
    end
  end
  for _, t in pairs(ns.TownPlaces or {}) do
    if t.cont == base then
      for _, p in ipairs(t) do
        local d2 = p.x and (p.x - x) ^ 2 + (p.y - y) ^ 2
        if d2 and d2 <= r * r then out[#out + 1] = { name = p[1], town = t.town, d2 = d2 } end
      end
    end
  end
  table.sort(out, function(a, b) return a.d2 < b.d2 end)
  return out
end
local function FirstWord(name, town)
  local s = " " .. name:lower():gsub("'s%f[%A]", "") .. " "
  if town then s = s:gsub(" " .. town:lower():gsub("%p", "%%%0") .. " ", " ") end
  for word in s:gmatch("%a+") do
    if word ~= "of" and word ~= "the" then
      -- (Lua 5.5: a for loop's variable is constant)
      if #word > 4 and word:sub(-1) == "s" then return word:sub(1, -2) end
      return word
    end
  end
  return nil
end
function Lay.GuardPlace(cont, x, y, name)
  if not (cont and x and y and type(name) == "string") then return nil end
  local near = PlacesNear(cont, x, y, Lay.PLACE_Z_YD)
  local want = name:lower()
  for _, p in ipairs(near) do
    if p.name:lower() == want then return p.name end
  end
  for _, p in ipairs(near) do
    local a, b = FirstWord(name, p.town), FirstWord(p.name, p.town)
    if a and b and (a == b or (#a >= 4 and #b >= 4 and (a:sub(1, #b) == b or b:sub(1, #a) == a))) then return p.name end
  end
  local loc = ns.LOCALE or (GetLocale and GetLocale()) or "enUS"
  if loc == "enUS" or loc == "enGB" then return nil end
  local close = PlacesNear(cont, x, y, Lay.GUARD_PLACE_YD)
  if #close == 1 then return close[1].name end
  return nil
end

local cityDbChecked
function Lay.CityDB()
  local db = ns.db
  if not db then return {} end
  db.cityPois = db.cityPois or {}
  if not cityDbChecked and ns.CityLevels then
    -- (saved on the continent before its cities had levels: moved down to theirs)
    cityDbChecked = true
    for cont, list in pairs(db.cityPois) do
      if not ns.CityLevels[cont] then
        for i = #list, 1, -1 do
          local c = list[i]
          local lvl = Lay.CityLevelAt(cont, c[1], c[2])
          if lvl then
            table.remove(list, i)
            db.cityPois[lvl] = db.cityPois[lvl] or {}
            table.insert(db.cityPois[lvl], c)
          end
        end
      end
    end
  end
  return db.cityPois
end

-- Save a city location (or update it: the same name close by). Returns the entry.
function Lay.AddCityPoi(cont, x, y, name, icon)
  local db = Lay.CityDB()
  db[cont] = db[cont] or {}
  for _, c in ipairs(db[cont]) do
    if c[3] == name and (c[1] - x) ^ 2 + (c[2] - y) ^ 2 <= Lay.CITY_SAME_YD ^ 2 then
      if c[1] ~= x or c[2] ~= y or c[4] ~= icon then
        c[1], c[2], c[4] = x, y, icon
        Lay.version = Lay.version + 1 -- (its mark moved: Lay.CityMarks)
        if ns.MarkUnsaved then ns.MarkUnsaved(("city:%s:%s"):format(tostring(cont), name), "add") end
      end
      return c
    end
  end
  local c = { x, y, name, icon }
  db[cont][#db[cont] + 1] = c
  Lay.version = Lay.version + 1
  -- (a guard's place counts as made, as a pin: Save Now, asked 2026-10-06; a crash lost it)
  if ns.MarkUnsaved then ns.MarkUnsaved(("city:%s:%s"):format(tostring(cont), name), "add") end
  return c
end

local lastGossipPoi, lastGossipAt -- "name:x:y" of the last one made a stop, and when (the event repeats)
Lay.GOSSIP_REPEAT_SECONDS = 3

-- A guard marked something on the map: save it, and make it a stop (again too, when asked
-- again for a place already known: `asked`, the player picked the guard's answer).
function Lay.OnGossipPoi(asked)
  local G = C_GossipInfo
  if not (G and G.GetPoiForUiMapID and G.GetPoiInfo and C_Map and C_Map.GetBestMapForUnit) then return end
  local mapID = C_Map.GetBestMapForUnit("player")
  local maps = { mapID }
  local info, onMap
  for _, id in ipairs(maps) do
    local poi = id and G.GetPoiForUiMapID(id)
    if poi and not (ns.IsSecret and ns.IsSecret(poi)) then
      info, onMap = G.GetPoiInfo(id, poi), id
      if info then break end
    end
  end
  if not (info and info.position and info.name) then return end
  local u, v
  if info.position.GetXY then u, v = info.position:GetXY() else u, v = info.position.x, info.position.y end
  local x, y, cont = Lay.MapToWorld(onMap, u, v)
  if not x then return end
  cont = Lay.CityLevelAt(cont, x, y) or cont
  local icon = Lay.CityIcon(info.name)
  Lay.AddCityPoi(cont, x, y, info.name, icon)
  local key = string.format("%s:%.0f:%.0f", info.name, x, y)
  local now = GetTime()
  if key == lastGossipPoi and now - (lastGossipAt or 0) < Lay.GOSSIP_REPEAT_SECONDS then return end
  if key == lastGossipPoi and not asked then return end -- (the same marker, not asked for again)
  lastGossipPoi, lastGossipAt = key, now
  -- as a stop (unless it's one already)
  local px, py, pcont = Geo.PlayerWorld()
  local pin = Lay.GuardStop(cont, x, y, info.name, icon, px, py, pcont)
  for _, d in ipairs(ns.Nav and ns.Nav.stops or {}) do
    if d.name == info.name and d.cont == pin.cont and ((d.x - x) ^ 2 + (d.y - y) ^ 2 <= Lay.CITY_SAME_YD ^ 2
        or (pin.npcId and d.npcId == pin.npcId)) then return end
  end
  if ns.Import and ns.Import.AddMapPin then ns.Import.AddMapPin(pin) end
end
-- The stop a guard's marker (`name` at (x, y) on `cont`) makes: at the shipped place it marks (Lay.GuardPlace), its
-- height, and at its NPC, as a place's icon clicked is (GPSFrame's stop from an icon, Lay.PlaceNpc: the one nearest the
-- player at (px, py) on `pcont` of several), so the Target button shows by it. Its name stays the game's.
function Lay.GuardStop(cont, x, y, name, icon, px, py, pcont)
  local place = Lay.GuardPlace(cont, x, y, name)
  local pin = { cont = cont, x = x, y = y, name = name, tex = icon, z = place and Lay.PlaceZ(cont, x, y, place) }
  local n = place and Lay.PlaceNpc(place, cont, x, y, px, py, pcont)
  if n then pin.x, pin.y, pin.cont, pin.z, pin.npcId, pin.npcName = n.x, n.y, n.cont, n.z, n.id, n.name end
  return pin
end

---------------------------------------------------------------------------
-- Events: gathering, minimap tooltips, world map
---------------------------------------------------------------------------

local pendingCast -- { guid, name, kind, x, y, cont }
local lastGather -- { name, at }: the node a gathering cast just finished on (its loot window is next)

-- The loot window open: right after a gathering cast, what the node gave (L.OnGatherLoot). `now`: GetTime().
function Lay.OnLootOpened(now)
  local g = lastGather or (pendingCast and { name = pendingCast.name, at = pendingCast.at or -math.huge })
  if not g or now - g.at > Lay.LOOT_AFTER_GATHER or not GetNumLootItems or not GetLootSlotInfo then return nil end
  lastGather = nil
  local slots, got = {}, {}
  for i = 1, GetNumLootItems() or 0 do
    local item = not GetLootSlotType or GetLootSlotType(i) == 1 -- (LOOT_SLOT_ITEM: not money)
    local icon, name, count, _, _, _, isQuest = GetLootSlotInfo(i)
    if item and icon and not ns.IsSecret(icon) and not ns.IsSecret(name) then
      slots[#slots + 1] = { icon, name, isQuest and true or nil }
      -- (what a farming session counts, FarmSession.lua: the item, by its id from the slot's link, and how many)
      local link = GetLootSlotLink and GetLootSlotLink(i)
      local id = type(link) == "string" and not ns.IsSecret(link) and tonumber(link:match("item:(%d+)")) or nil
      local n = not ns.IsSecret(count) and tonumber(count) or 1
      got[#got + 1] = { name = name, id = id, count = n > 0 and n or 1 }
    end
  end
  if ns.Farm and got[1] then pcall(ns.Farm.OnLoot, got) end
  return Lay.OnGatherLoot(g.name, slots)
end

-- Gathering from a spell cast on a target: by the spell (any rank, or its name matching
-- Mining / Herb Gathering), or by the target being a known node name.
function Lay.GatherKind(spellID, target)
  if ns.IsSecret and (ns.IsSecret(spellID) or ns.IsSecret(target)) then return nil end
  if Lay.GATHER_IDS[spellID] then return Lay.GATHER_IDS[spellID] end
  local name = spellID and SpellName(spellID)
  if name then
    for kind, id in pairs(Lay.GATHER_SPELLS) do
      if name == SpellName(id) then return kind end
    end
  end
  return Lay.NodeKind(target)
end
local GatherKind = Lay.GatherKind

-- Whether the minimap is in its indoor (smaller) scale: each mode keeps its zoom in its own
-- CVar and the active one follows Minimap:GetZoom().
local indoorsAt, indoorsCached = -100, false
local MinimapIndoors
-- The game's minimap across, in yards (its zoom, indoors or out), for drawing on it (GPS.UpdateMinimapRoute).
function Lay.MinimapYards()
  if not (Minimap and Minimap.GetZoom) then return nil end
  local ok, indoors = pcall(MinimapIndoors)
  local sizes = (ok and indoors) and Lay.MINIMAP_INDOOR or Lay.MINIMAP_OUTDOOR
  return sizes[(tonumber(Minimap:GetZoom()) or 0) + 1] or sizes[1]
end
function MinimapIndoors()
  if GetTime() - indoorsAt < 5 then return indoorsCached end
  indoorsAt = GetTime()
  local z = Minimap:GetZoom()
  if GetCVar("minimapZoom") == GetCVar("minimapInsideZoom") then
    Minimap:SetZoom(z < 2 and z + 1 or z - 1)
    indoorsCached = tonumber(GetCVar("minimapZoom")) ~= Minimap:GetZoom()
    Minimap:SetZoom(z)
  else
    indoorsCached = tonumber(GetCVar("minimapZoom")) ~= z
  end
  return indoorsCached
end

-- The minimap's tooltip names what's under the cursor: remember gathering nodes there.
-- The last thing in the world the mouse was over (not a unit), from the tooltip: its name.
local worldName, worldAt = nil, -100

function Lay.NoteWorldObject(name, now) worldName, worldAt = name, now end

-- Right-clicking a herb or ore without the profession: the game says "Requires Herbalism"
-- (or Mining). The node is right next to the player then: save it (account-wide) for a
-- character that has the profession. Its name comes from the tooltip just shown.
function Lay.OnGatherError(message, now, px, py, cont)
  if not message or not worldName or now - worldAt > 3 or not px then return false end
  local kind
  for k, prof in pairs(Lay.PROFESSION) do
    local local_name = SpellName(Lay.GATHER_SPELLS[k])
    if message:find(prof, 1, true) or (local_name and message:find(local_name, 1, true)) then kind = k end
  end
  if not kind then return false end
  local added = Lay.AddNode(cont, px, py, worldName, kind)
  if added and ns.Print then ns.Print(string.format(L["saved %s on the map for later (all your characters)"], worldName)) end
  if added and ns.MarkUnsaved then
    ns.MarkUnsaved(("node:%s:%.0f:%.0f"):format(tostring(cont), px, py), "add") -- (Save Now, as a pin: asked 2026-10-06)
  end
  return added
end

-- Whether the tooltip is the minimap's blips under the mouse. This client's Minimap_OnUpdate shows them with
-- GameTooltip:SetOwner(UIParent, "ANCHOR_CURSOR") (Blizzard_Minimap/Mainline/Minimap.lua), not owned by the Minimap:
-- an owner check alone saved no herb or ore hovered (reported 2026-11-13).
function Lay.IsMinimapTip(tip)
  local owner = tip:GetOwner()
  if not Minimap then return false end
  if owner == Minimap then return true end
  if owner ~= UIParent then return false end
  if not (Minimap.IsVisible and Minimap:IsVisible()) then return false end
  if Minimap.GetEffectiveAlpha and (Minimap:GetEffectiveAlpha() or 1) <= 0 then return false end
  if Minimap.IsMouseOver and Minimap:IsMouseOver() then return true end
  return Lay.CursorOnMinimap()
end
-- The cursor inside the Minimap's square, worked out (the GPS square: the mouse is on the map's own frame over it, and
-- Minimap:IsMouseOver() says false while the game still shows its blips' tooltip, the hover log 2026-11-13).
function Lay.CursorOnMinimap()
  if not (Minimap.GetCenter and Minimap.GetWidth and GetCursorPosition) then return false end
  local mx, my = Minimap:GetCenter()
  if not mx then return false end
  local sc = Minimap:GetEffectiveScale() or 1
  local cx, cy = GetCursorPosition()
  if not cx or sc <= 0 then return false end
  local w, h = Minimap:GetWidth() or 0, (Minimap.GetHeight and Minimap:GetHeight()) or Minimap:GetWidth() or 0
  return math.abs(cx / sc - mx) <= w / 2 and math.abs(cy / sc - my) <= h / 2
end

-- The minimap across, in yards, for a hover: the game's own view radius (the square's Minimap is bigger than the
-- usual one: the zoom table's yards are the usual one's), else the zoom table's.
function Lay.HoverYards()
  local C = C_Minimap
  if C and C.GetViewRadius then
    local ok, r = pcall(C.GetViewRadius)
    if ok and not ns.IsSecret(r) and type(r) == "number" and r > 0 then return 2 * r end
  end
  local sizes = MinimapIndoors() and Lay.MINIMAP_INDOOR or Lay.MINIMAP_OUTDOOR
  return sizes[Minimap:GetZoom() + 1]
end

-- The debug log's notes (ns.Debug, Options > Help > Debugging; nothing while it's off). Tooltips naming a herb or vein:
-- what the hover reader saw (2026-11-13: a vein hovered on the GPS square wasn't saved), each once (its text changing or
-- 2 s); the player's gathering casts: which of their values the game hid and what they were taken for.
local function Debugging() return ns.Debug and ns.Debug.on end
function Lay.NoteCast(what, unit, target, guid, spell)
  if not Debugging() or unit ~= "player" then return end
  local secret = (ns.IsSecret(target) and "t" or "") .. (ns.IsSecret(guid) and "g" or "") .. (ns.IsSecret(spell) and "s" or "")
  local name = not ns.IsSecret(target) and target or nil
  local spellName = not ns.IsSecret(spell) and SpellName and SpellName(spell) or nil
  local gather = false
  for _, id in pairs(Lay.GATHER_SPELLS or {}) do
    if spellName and spellName == SpellName(id) then gather = true end
  end
  if what == "sent" and not gather and not (name and Lay.NodeKind(name)) then return end
  ns.Debug.Log("cast " .. what, { secret = secret, target = name or false, spell = spellName or false,
    kind = name and Lay.NodeKind(name) or false })
end
-- A gather's spot and whether it was new; the map's next few icon gathers say whether its icon was placed
-- (Lay.drawWatch, GPSFrame's AddMarks: 2026-11-13, a vein mined that never showed, Find Herbs and Ore's pick).
function Lay.NoteGather(p, added)
  if not Debugging() then return end
  ns.Debug.Log("gathered", { name = p.name, cont = p.cont, x = p.x, y = p.y, added = added and true or false,
    shown = Lay.NodeShown(p.name, p.kind) })
  Lay.drawWatch = { name = p.name, x = p.x, y = p.y, left = 6 }
end
function Lay.NoteDraw(entry)
  local w = Lay.drawWatch
  if not w then return end
  w.left = w.left - 1
  if w.left <= 0 then Lay.drawWatch = nil end
  if Debugging() then ns.Debug.Log("icons after the gather", entry) end
end
function Lay.NoteHover(tip)
  if not Debugging() then return end
  local lines, node = {}, false
  for i = 1, math.min(tip:NumLines() or 0, 6) do
    local fs = _G[tip:GetName() .. "TextLeft" .. i]
    local text = fs and fs:GetText()
    if ns.IsSecret(text) then
      lines[#lines + 1] = "<secret>"
    elseif text then
      lines[#lines + 1] = text
      for line in text:gmatch("[^\n]+") do
        if Lay.NodeKind(strtrim((line:gsub("|c%x%x%x%x%x%x%x%x", ""):gsub("|r", ""):gsub("|T.-|t", "")))) then node = true end
      end
    end
  end
  if not node then return end
  local key = table.concat(lines, "/")
  local now = GetTime()
  if Lay.lastHover == key and now - (Lay.lastHoverAt or 0) < 2 then return end
  Lay.lastHover, Lay.lastHoverAt = key, now
  local owner = tip:GetOwner()
  local function name(f) return f and (f.GetName and f:GetName() or tostring(f)) or "nil" end
  ns.Debug.Log("tooltip", { lines = key, owner = name(owner), minimapTip = Lay.IsMinimapTip(tip),
    mouseOver = Minimap and Minimap:IsMouseOver() or false, cursorOn = Lay.CursorOnMinimap(),
    square = ns.GPS and ns.GPS.MinimapTaken and ns.GPS.MinimapTaken() or false })
end

-- A herb or vein just gathered that the map doesn't show (its layer off, or Find Herbs and Ore showing others only):
-- said once a session for each name, so it doesn't look unsaved (2026-11-13: a Copper Vein mined with only Tin Vein
-- picked).
local hiddenSaid = {}
function Lay.SayIfHidden(name, kind)
  if not name or hiddenSaid[name] or Lay.NodeShown(name, kind) then return false end
  hiddenSaid[name] = true
  local st = ns.settings.gps
  if not Lay.VisibleKinds(st)[kind] then
    ns.Print(Format(kind == "herb" and L["%s saved, but the map hides herbs: turn the Herbs layer on to see them."]
      or L["%s saved, but the map hides ore: turn the Ore layer on to see it."], name))
  else
    ns.Print(Format(L["%s saved, but hidden: Find Herbs and Ore shows only the ones you picked."], name))
  end
  return true
end

local function OnTooltip(tip)
  if not Lay.IsMinimapTip(tip) then
    -- the world: remember what's under the mouse (for OnGatherError); units don't count
    if tip.GetUnit and tip:GetUnit() then return end
    local fs = _G[tip:GetName() .. "TextLeft1"]
    local text = fs and fs:GetText()
    if ns.IsSecret(text) then return end -- (hidden from addons: in a dungeon, in combat)
    if text and text ~= "" then
      Lay.NoteWorldObject(strtrim(text), GetTime())
      if not (tip.GetItem and tip:GetItem()) and not (tip.GetSpell and tip:GetSpell()) then
        local fs2 = _G[tip:GetName() .. "TextLeft2"]
        local line2 = fs2 and fs2:GetText()
        if line2 and not ns.IsSecret(line2) then Lay.LearnNode(strtrim(text), strtrim(line2)) end
      end
    end
    return
  end
  local px, py, cont = Geo.RealPlayerWorld() -- (the minimap is round the real player, simulated or not)
  if not px then return end
  local names = {}
  for i = 1, tip:NumLines() do
    local fs = _G[tip:GetName() .. "TextLeft" .. i]
    local text = fs and fs:GetText()
    if text and not ns.IsSecret(text) then
      for line in text:gmatch("[^\n]+") do
        local name = line:gsub("|c%x%x%x%x%x%x%x%x", ""):gsub("|r", ""):gsub("|T.-|t", "")
        name = strtrim(name)
        if Lay.NodeKind(name) then names[#names + 1] = name end
      end
    end
  end
  if #names == 0 then return end
  local mx, my = Minimap:GetCenter()
  local cx, cy = GetCursorPosition()
  local sc = Minimap:GetEffectiveScale()
  local yards = Lay.HoverYards()
  local facing = GetCVar("rotateMinimap") == "1" and Geo.RealFacing() or 0
  local ox, oy = Lay.MinimapOffset(cx / sc - mx, cy / sc - my, Minimap:GetWidth(), yards, facing)
  local any = false
  for _, name in ipairs(names) do any = Lay.AddNode(cont, px + ox, py + oy, name) or any end
  -- (one change for every node seen on the minimap, not one each: the Save button doesn't flicker as the mouse moves)
  if any and ns.MarkUnsaved then ns.MarkUnsaved("nodes:minimap", "add") end
end
Lay.OnTooltip = OnTooltip

-- The quest log changed (QUEST_LOG_UPDATE). A kill toward an objective fires it two or three times, with
-- UNIT_QUEST_LOG_CHANGED and QUEST_WATCH_UPDATE (Kooki3z 2026-12-13, 1.4.12: "CPU usage spikes to about 20% after every
-- kill" on a quest route): each one cleared the maps' quest lists and areas' lists (read again at the next draw), read the
-- whole log and looked for quests newly finished. Now the frame's events are one look, at the frame's end
-- (Lay.ApplyQuestLog, from the quest areas' frame), and a look that finds the same quests, finished or not, with the same
-- objectives done (Lay.QuestLogSig) changes nothing: "Boar slain: 3/8" going to 4/8 is only text, read where it's shown.
function Lay.OnQuestLogUpdate()
  Lay.questLogDue = true
  if not (Lay.frame and Lay.frame:IsShown()) then Lay.ApplyQuestLog() end -- (no frame to look from: at once)
end

-- The log's state that matters to its quest stops, areas and icons: each quest in it, whether it's finished, and which
-- of its objectives are done (not their counts). A value the game hides (in combat) reads "?": looked at again after.
local sigParts = {}
function Lay.QuestLogSig(ids)
  local Q = C_QuestLog
  local secret = ns.IsSecret or function() return false end
  local n = 0
  for _, id in ipairs(ids) do
    local done = Q.IsComplete and Q.IsComplete(id)
    local s = id .. (secret(done) and "?" or done and "+" or "-")
    local list = Q.GetQuestObjectives and Q.GetQuestObjectives(id)
    if secret(list) then
      s = s .. "?"
    elseif type(list) == "table" then
      for _, o in ipairs(list) do
        local f = type(o) == "table" and o.finished
        s = s .. (secret(f) and "?" or f and "1" or "0")
      end
    end
    n = n + 1
    sigParts[n] = s
  end
  for k = n + 1, #sigParts do sigParts[k] = nil end
  return table.concat(sigParts, ",", 1, n)
end

-- The quest log's events since the last look: when its quests or their finished objectives changed, the maps' quest
-- lists and areas' lists are read again (only a quest whose objectives changed is traced again: its area's `sig`,
-- Lay.EachArea), titles kept and newly finished quests looked for (Nav's N.CheckQuestsDone). Else nothing.
-- Returns true when it changed.
Lay.questLogSig = nil
function Lay.ApplyQuestLog()
  Lay.questLogDue = nil
  local ids = Lay.LogQuests()
  local sig = Lay.QuestLogSig(ids)
  if sig == Lay.questLogSig then return false end
  Lay.questLogSig = sig
  Lay.questLogChanges = (Lay.questLogChanges or 0) + 1 -- (for the tests)
  questCache, areaLists = {}, {}
  for _, id in ipairs(ids) do QuestTitle(id) end -- (each title kept, for after it's turned in)
  -- (a quest finished on a quest route without its turn-in: the Sprint icon pulses, Nav's N.CheckQuestsDone)
  if ns.Nav and ns.Nav.CheckQuestsDone then ns.Nav.CheckQuestsDone(ids) end
  return true
end

function Lay.Init()
  if Lay.frame then return end
  -- (the quests to pick up looked through ahead, the option on, once Questie has started: QuestieData's QZ.WarmPickups)
  if ns.QuestieData and C_Timer and C_Timer.After then
    C_Timer.After(ns.QuestieData.WARM_DELAY, function() ns.QuestieData.WarmPickups() end)
  end
  local f = CreateFrame("Frame")
  Lay.frame = f
  f:RegisterEvent("UNIT_SPELLCAST_SENT")
  f:RegisterEvent("UNIT_SPELLCAST_SUCCEEDED")
  f:RegisterEvent("QUEST_LOG_UPDATE")
  f:RegisterEvent("QUEST_ACCEPTED")
  -- (a quest turned in or dropped: its route stops are done, asked 2026-10-06)
  pcall(f.RegisterEvent, f, "QUEST_TURNED_IN")
  pcall(f.RegisterEvent, f, "QUEST_REMOVED")
  pcall(f.RegisterEvent, f, "PLAYER_LEVEL_UP") -- (a quest route by level: in order again, Nav.OnLevelUp)
  pcall(f.RegisterEvent, f, "DYNAMIC_GOSSIP_POI_UPDATED") -- a guard's directions
  -- Asked again for a place the guard already marked: the marker doesn't change, so no
  -- event. A pick that ends the talk (the answer: no more choices, or the window closes)
  -- checks the marker again.
  -- (only with those who have given directions: "Undercity Guardian" and the like)
  local pickedAt = -math.huge
  local guides = {} -- NPC names that marked a place
  if hooksecurefunc and C_GossipInfo then
    for _, fn in ipairs({ "SelectOption", "SelectOptionByIndex" }) do
      if C_GossipInfo[fn] then
        hooksecurefunc(C_GossipInfo, fn, function()
          -- (inside a dungeon the game hides other units' names, a secret value, and one can't be a table key: no
          -- name then, 1.4.16, Kooki3z's error starting the Disciple of Naralex's escort in Wailing Caverns)
          local npc = UnitName("npc")
          if ns.IsSecret(npc) then npc = nil end
          pickedAt = npc and guides[npc] and GetTime() or -math.huge
        end)
      end
    end
  end
  pcall(f.RegisterEvent, f, "GOSSIP_SHOW")
  pcall(f.RegisterEvent, f, "GOSSIP_CLOSED")
  for e in pairs(Lay.NPC_EVENTS) do pcall(f.RegisterEvent, f, e) end -- (NPCs talked to: L.OnNpcWindow)
  pcall(f.RegisterEvent, f, "MERCHANT_UPDATE") -- (a vendor's stock: L.OnMerchantUpdate)
  Lay.gossipPicked = function(event)
    if GetTime() - pickedAt > 2 then return end
    if event == "GOSSIP_SHOW" then
      local opts = C_GossipInfo.GetOptions and C_GossipInfo.GetOptions()
      if opts and #opts > 0 then return end -- (a list of places: not the answer yet)
    end
    pickedAt = -math.huge
    C_Timer.After(0.3, function() Lay.OnGossipPoi(true) end)
  end
  f:RegisterEvent("UI_ERROR_MESSAGE")
  pcall(f.RegisterEvent, f, "SKILL_LINES_CHANGED") -- (Herbalism or Mining up: L.OnSkillChanged)
  pcall(f.RegisterEvent, f, "CHAT_MSG_SKILL")
  pcall(f.RegisterEvent, f, "LOOT_OPENED") -- (what a node gave: its icon, L.OnLootOpened)
  pcall(f.RegisterEvent, f, "LOOT_READY")
  f:SetScript("OnUpdate", OnUpdate)
  if ns.TimeScript then ns.TimeScript(f, "OnUpdate", "quest areas' frame") end
  f:SetScript("OnEvent", function(_, event, unit, a, b, c)
    if event == "QUEST_TURNED_IN" or event == "QUEST_REMOVED" then -- (questID, ...)
      local id = tonumber(unit)
      if id and ns.Nav and ns.Nav.OnQuestGone then ns.Nav.OnQuestGone(id, QuestTitle(id)) end
      questCache, areaLists = {}, {}
      -- (a quest turned in: its next ones may be there to pick up now, QuestieData's QZ.PickupsChanged)
      if event == "QUEST_TURNED_IN" and ns.QuestieData then ns.QuestieData.PickupsChanged("turnedin", id) end
    elseif event == "QUEST_LOG_UPDATE" then
      Lay.OnQuestLogUpdate()
    elseif event == "DYNAMIC_GOSSIP_POI_UPDATED" then
      local npc = UnitName("npc")
      if npc and not ns.IsSecret(npc) then guides[npc] = true end -- (a hidden name: no key, as above)
      Lay.RevealCity()
      Lay.OnGossipPoi()
    elseif event == "GOSSIP_SHOW" or event == "GOSSIP_CLOSED" then
      if event == "GOSSIP_SHOW" and C_GossipInfo and C_GossipInfo.GetOptions then
        local ok, opts = pcall(C_GossipInfo.GetOptions)
        if ok and Lay.IsGuardMenu(opts) then Lay.RevealCity() end
        pcall(Lay.OnNpcWindow, event, ok and opts or nil)
      end
      Lay.gossipPicked(event)
    elseif Lay.NPC_EVENTS[event] then
      pcall(Lay.OnNpcWindow, event)
    elseif event == "MERCHANT_UPDATE" then
      pcall(Lay.OnMerchantUpdate)
    elseif event == "PLAYER_LEVEL_UP" then -- (newLevel, ...: not a unit)
      -- (a moment later: UnitLevel can still say the old level during the event)
      local up = function()
        if ns.Nav and ns.Nav.OnLevelUp then ns.Nav.OnLevelUp() end
        if ns.QuestieData then ns.QuestieData.PickupsChanged("level") end -- (quests to pick up at the new level)
      end
      if C_Timer and C_Timer.After then C_Timer.After(1, up) else up() end
    elseif event == "QUEST_ACCEPTED" then
      -- on a quest route: it doesn't have the new quest yet
      questCache, areaLists = {}, {}
      -- (not on one made "Turn-ins only": a quest picked up has nothing to turn in yet. Its questID: the event's second
      -- value (questLogIndex, questID), else its only one; Nav.OnQuestPickedUp puts it in, or the Sprint icon pulses)
      if ns.Nav and ns.Nav.OnQuestPickedUp then
        local id
        if not (ns.IsSecret and (ns.IsSecret(a) or ns.IsSecret(unit))) then id = tonumber(a) or tonumber(unit) end
        -- (a quest to pick up no more, QuestieData's QZ.PickupsChanged; its "Pick up" stop done, Nav.QuestStopDone)
        if ns.QuestieData then ns.QuestieData.PickupsChanged("accepted", id) end
        ns.Nav.OnQuestPickedUp(id)
      end
    elseif event == "LOOT_OPENED" or event == "LOOT_READY" then
      pcall(Lay.OnLootOpened, GetTime())
    elseif event == "SKILL_LINES_CHANGED" or event == "CHAT_MSG_SKILL" then
      Lay.OnSkillChanged()
    elseif event == "UI_ERROR_MESSAGE" then -- (errorType, message)
      local px, py, cont = Geo.RealPlayerWorld() -- (where the player really gathers, simulated or not)
      Lay.OnGatherError(a, GetTime(), px, py, cont)
    elseif unit ~= "player" then
      return
    elseif event == "UNIT_SPELLCAST_SENT" then
      -- unit, target name, castGUID, spellID (secret in combat: no gathering then, nothing looked up)
      pcall(Lay.NoteCast, "sent", unit, a, b, c)
      local secret = ns.IsSecret and (ns.IsSecret(a) or ns.IsSecret(b) or ns.IsSecret(c))
      local kind = not secret and GatherKind(c, a) or nil
      local px, py, cont = Geo.RealPlayerWorld()
      pendingCast = kind and px and a and a ~= "" and { guid = b, name = a, kind = kind, x = px, y = py, cont = cont, at = GetTime() } or nil
    elseif event == "UNIT_SPELLCAST_SUCCEEDED" and pendingCast and not (ns.IsSecret and ns.IsSecret(a))
        and a == pendingCast.guid then
      pcall(Lay.NoteCast, "done", unit, pendingCast.name, a, b)
      local p = pendingCast
      pendingCast = nil
      local added = Lay.AddNode(p.cont, p.x, p.y, p.name, p.kind)
      pcall(Lay.NoteGather, p, added)
      pcall(Lay.SayIfHidden, p.name, p.kind)
      if ns.Farm then pcall(ns.Farm.OnGather, p) end -- (a farming session's node, FarmSession.lua)
      lastGather = { name = p.name, at = GetTime() }
      if ns.MarkUnsaved then ns.MarkUnsaved(("node:%s:%.0f:%.0f"):format(tostring(p.cont), p.x, p.y), "add") end
    end
  end)
  if ns.TimeScript then ns.TimeScript(f, "OnEvent", "events (quests, NPCs, herbs and ore)") end
  -- (a tooltip the game hides values of, or anything else odd in it: never an error each frame)
  local function Watch(tip)
    pcall(Lay.NoteHover, tip)
    local ok, err = pcall(OnTooltip, tip)
    if not ok and not Lay.hoverErrorSaid and ns.GPS and ns.GPS.LogError then
      Lay.hoverErrorSaid = true -- (once a session: it runs four times a second)
      ns.GPS.LogError("minimap hover", err)
    end
  end
  GameTooltip:HookScript("OnShow", Watch)
  -- moving across blips changes the tooltip's text without showing it again
  local since = 0
  GameTooltip:HookScript("OnUpdate", function(tip, dt)
    since = since + dt
    if since >= 0.25 then
      since = 0
      Watch(tip)
    end
  end)
  if WorldMapFrame then
    WorldMapFrame:HookScript("OnShow", function() C_Timer.After(0.2, ScrapeWorldMap) end)
    if WorldMapFrame.OnMapChanged then
      hooksecurefunc(WorldMapFrame, "OnMapChanged", function() C_Timer.After(0.2, ScrapeWorldMap) end)
    end
  end
end

---------------------------------------------------------------------------
-- Find Herbs and Ore (asked 2026-11-06): search the herbs and veins by name and pick those to show on the map, the
-- others hidden until Show All. The map menu's "Herbs, Ore and Farming" group has its button (GPSFrame's QUICK).
---------------------------------------------------------------------------

Lay.FINDER_ROWS = 12
Lay.FINDER_ROW_H = 20
Lay.FINDER_GAP = 8 -- room between the hint, the search box and the list
Lay.FINDER_KIND_SIZE = 24 -- the herbs and ore buttons, top right
Lay.FINDER_KIND_NODE = { herb = "Peacebloom", ore = "Copper Vein" } -- (their icons: these nodes' items')
Lay.FINDER_KIND_ICON = { herb = "Interface\\Icons\\INV_Misc_Flower_02", ore = "Interface\\Icons\\INV_Ore_Copper_01" }
Lay.finderKind = nil -- "herb" / "ore": the finder lists only those (this session)

-- The finder's herbs or ore button (`kind`, or nil for both): the list again, the one picked lit, the other dimmed.
function Lay.SetFinderKind(kind)
  Lay.finderKind = kind
  local f = Lay.finder
  if f and f.Refresh then f.Refresh() end
end

-- What the finder's last line says: "Showing all herbs and ore" or the names picked.
function Lay.FilterText()
  local f = Lay.NodeFilter()
  if not f and Lay.AvailableOnly() then return L["Showing the herbs and ore your skill can gather."] end
  if not f then return L["Showing all herbs and ore you know."] end
  local names = {}
  for name in pairs(f) do names[#names + 1] = name end
  table.sort(names)
  return string.format(L["Showing only: %s"], table.concat(names, ", "))
end

function Lay.ToggleNodeFinder()
  local f = Lay.finder
  if f and f:IsShown() then
    f:Hide()
    return f
  end
  return Lay.ShowNodeFinder()
end

function Lay.ShowNodeFinder()
  local f = Lay.finder
  if not f then
    local W = 300
    f = ns.Window("AzerothGPSNodeFinder", W, 0, L["Find Herbs and Ore"])
    Lay.finder = f
    local hint = f:CreateFontString(nil, "ARTWORK", "GameFontHighlightSmall")
    hint:SetPoint("TOPLEFT", 14, f.top - 4)
    hint:SetWidth(W - 28 - 2 * Lay.FINDER_KIND_SIZE - 10) -- (beside the herbs and ore buttons)
    -- Herbs and Ore buttons, top right (asked 2026-11-19: "round icons at the top right of the window, one is a
    -- copper ore and the other a peacebloom. clicking 1 or the other will filter to just ore or herbs. Clicking it
    -- again takes the filter off, so does selecting the other type"): the list only, Lay.finderKind.
    f.kindButtons = {}
    local function KindButton(kind, x)
      local G = ns.GPS
      local icon = Lay.NodeIcon(kind, Lay.FINDER_KIND_NODE[kind]) or Lay.FINDER_KIND_ICON[kind]
      local b, tex
      if G and G.NewRoundButton then
        b, tex = G.NewRoundButton(f, Lay.FINDER_KIND_SIZE, icon)
      else
        b = CreateFrame("Button", nil, f)
        b:SetSize(Lay.FINDER_KIND_SIZE, Lay.FINDER_KIND_SIZE)
        tex = b:CreateTexture(nil, "ARTWORK")
        tex:SetAllPoints()
        ns.SetIcon(tex, icon, "Interface\\Icons\\INV_Misc_QuestionMark")
      end
      b:SetPoint("TOPRIGHT", x, f.top - 2)
      b.kind, b.iconTex = kind, tex
      b:SetScript("OnClick", function(self)
        Lay.SetFinderKind(Lay.finderKind ~= kind and kind or nil)
        if GameTooltip:GetOwner() == self then self:GetScript("OnEnter")(self) end
      end)
      b:SetScript("OnEnter", function(self)
        GameTooltip:SetOwner(self, "ANCHOR_RIGHT")
        GameTooltip:SetText(kind == "ore" and L["Ore Only"] or L["Herbs Only"], 1, 1, 1)
        GameTooltip:AddLine(kind == "ore" and L["Lists only the ore veins. Click again for every herb and vein."]
          or L["Lists only the herbs. Click again for every herb and vein."], nil, nil, nil, true)
        GameTooltip:Show()
      end)
      b:SetScript("OnLeave", GameTooltip_Hide)
      f.kindButtons[kind] = b
      return b
    end
    KindButton("ore", -14)
    KindButton("herb", -14 - Lay.FINDER_KIND_SIZE - 6)
    hint:SetJustifyH("LEFT")
    hint:SetText(L["Type a name, then click herbs or veins to show only those on the map."])
    -- (under the hint by its own height, two lines in English, with room: asked 2026-11-19, the box was on the hint's
    -- second line)
    local hintH = math.max(12, math.ceil(tonumber(hint:GetStringHeight()) or 0))
    local boxTop = f.top - 4 - hintH - Lay.FINDER_GAP
    local box = CreateFrame("EditBox", nil, f, "InputBoxTemplate")
    box:SetSize(W - 34, 20)
    box:SetPoint("TOPLEFT", 20, boxTop)
    box:SetAutoFocus(false)
    box:SetMaxLetters(40)
    f.box, f.hint = box, hint
    local rows, list, offset = {}, {}, 0
    f.rows = rows
    local listTop = boxTop - 20 - Lay.FINDER_GAP
    for i = 1, Lay.FINDER_ROWS do
      local r = CreateFrame("Button", nil, f)
      r:SetSize(W - 28, Lay.FINDER_ROW_H)
      r:SetPoint("TOPLEFT", 14, listTop - (i - 1) * Lay.FINDER_ROW_H)
      -- (the highlighted row: the mouse over it, the arrow keys or the controller's D-pad, one highlight for all, as
      -- Search Places'; Kooki3z 2026-11-20: "add D pad controller and keyboard functions to this too")
      local hl = r:CreateTexture(nil, "BACKGROUND")
      hl:SetAllPoints()
      hl:SetColorTexture(1, 1, 1, 0.1)
      hl:Hide()
      r.hl, r.index = hl, i
      r.check = r:CreateTexture(nil, "ARTWORK")
      r.check:SetSize(16, 16)
      r.check:SetPoint("LEFT", 2, 0)
      r.check:SetTexture("Interface\\Buttons\\UI-CheckBox-Check")
      r.icon = r:CreateTexture(nil, "ARTWORK")
      r.icon:SetSize(16, 16) -- (a game icon at its exact size: never a filter above LINEAR)
      r.icon:SetPoint("LEFT", 22, 0)
      r.text = r:CreateFontString(nil, "ARTWORK", "GameFontHighlightSmall")
      r.text:SetPoint("LEFT", r.icon, "RIGHT", 6, 0)
      r.text:SetPoint("RIGHT", -4, 0)
      r.text:SetJustifyH("LEFT")
      r.text:SetWordWrap(false)
      r:SetScript("OnClick", function(self)
        local e = self.entry
        if not e then return end
        if e.checked and not e.picked then return Lay.PickAvailableBut(e.name) end -- (Available's own tick taken off)
        Lay.SetNodeFilter(e.name, not e.picked)
      end)
      r:SetScript("OnEnter", function(self)
        f.PadHighlight(offset + self.index)
        -- (a merged row: its variants named, item 258)
        local e = self.entry
        if e and e.variants then
          GameTooltip:SetOwner(self, "ANCHOR_RIGHT")
          GameTooltip:SetText(e.name, 1, 1, 1)
          GameTooltip:AddLine(Format(L["Also: %s"], table.concat(e.variants, ", ")), nil, nil, nil, true)
          GameTooltip:Show()
        end
      end)
      r:SetScript("OnLeave", GameTooltip_Hide)
      rows[i] = r
    end
    local status = f:CreateFontString(nil, "ARTWORK", "GameFontNormalSmall")
    status:SetPoint("TOPLEFT", 14, listTop - Lay.FINDER_ROWS * Lay.FINDER_ROW_H - 6)
    status:SetPoint("RIGHT", -14, 0)
    status:SetJustifyH("LEFT")
    status:SetWordWrap(true)
    f.status = status
    local all = ns.UI.NewButton(f)
    all:SetSize(100, 22)
    all:SetPoint("BOTTOMRIGHT", -12, 10)
    all:SetText(L["Show All"])
    -- (Show All: every one again, Available off too, asked 2026-11-19)
    all:SetScript("OnClick", function()
      if Lay.AvailableOnly() then Lay.SetAvailableOnly(false) end
      Lay.SetNodeFilter(nil, false)
    end)
    f.showAll = all
    -- Available (asked 2026-11-19): only the herbs and veins the character's skill gathers, on the map and in a farming
    -- area; "on" in green or "off" in red beside it.
    local avail = ns.UI.NewButton(f)
    avail:SetSize(90, 22)
    avail:SetPoint("BOTTOMLEFT", 12, 10)
    avail:SetText(L["Available"])
    local tw = avail.GetTextWidth and avail:GetTextWidth()
    if tw and tw + 24 > 90 then avail:SetWidth(tw + 24) end -- (a longer language's word)
    local state = f:CreateFontString(nil, "ARTWORK", "GameFontNormalSmall")
    state:SetPoint("LEFT", avail, "RIGHT", 6, 0)
    f.available, f.availableState = avail, state
    -- (the controller's D-pad left and right go through these, in this order; Kooki3z 2026-11-20: "Make D pad left and
    -- right on this screen toggle through these 4 options", PadKeys.lua)
    function f.PadButtons() return { f.kindButtons.herb, f.kindButtons.ore, avail, all } end
    avail:SetScript("OnClick", function(self)
      Lay.SetAvailableOnly(not Lay.AvailableOnly())
      if GameTooltip:GetOwner() == self then self:GetScript("OnEnter")(self) end
    end)
    avail:SetScript("OnEnter", function(self)
      GameTooltip:SetOwner(self, "ANCHOR_RIGHT")
      GameTooltip:SetText(L["Available"], 1, 1, 1)
      -- (what the button does in the state it's in, one line for on and one for off: a German player via Kooki3z,
      -- 2026-12-09, item 238)
      if Lay.AvailableOnly() then
        GameTooltip:AddLine(L["Only the herbs and ore your current skill can gather show on the map, and a farming area uses only those. It follows your skill as it goes up."], nil, nil, nil, true)
      else
        GameTooltip:AddLine(L["Every herb and ore shows, even those your skill is still too low for: their tooltip says the skill they need."], nil, nil, nil, true)
      end
      local r = Lay.SkillRanks()
      GameTooltip:AddLine(Format(L["Your skill: Herbalism %d, Mining %d"], r.herb or 0, r.ore or 0), 0.8, 0.8, 0.8)
      GameTooltip:Show()
    end)
    avail:SetScript("OnLeave", GameTooltip_Hide)
    f:SetHeight(-listTop + Lay.FINDER_ROWS * Lay.FINDER_ROW_H + 74)
    function f.Refresh()
      list = Lay.NodeNames(box:GetText(), Lay.finderKind)
      offset = math.max(0, math.min(offset, #list - Lay.FINDER_ROWS))
      if f.sel and f.sel > #list then f.sel = nil end
      for i, r in ipairs(rows) do
        local e = list[offset + i]
        r.entry = e
        r.hl:SetShown(e ~= nil and f.sel == offset + i)
        if e then
          ns.SetIcon(r.icon, e.icon, "Interface\\Icons\\INV_Misc_QuestionMark")
          r.check:SetShown(e.checked)
          local ore = e.kind == "ore"
          -- (the skill it needs in red beside its name when the character's is lower, asked 2026-11-19)
          local name = Lay.CanGather(e.name, e.kind) and e.name or (e.name .. " |cffff3030" .. Lay.NodeSkill(e.name) .. "|r")
          if e.count == 0 then
            r.text:SetText(string.format(ore and L["%s  |cff9d9d9dore, none known|r"] or L["%s  |cff9d9d9dherb, none known|r"], name))
          elseif e.count == 1 then
            r.text:SetText(string.format(ore and L["%s  |cff9d9d9dore, 1 known|r"] or L["%s  |cff9d9d9dherb, 1 known|r"], name))
          else
            r.text:SetText(Format(ore and L["%s  |cff9d9d9dore, %s known|r"] or L["%s  |cff9d9d9dherb, %s known|r"], name, Lay.Thousands(e.count)))
          end
          r:Show()
        else
          r:Hide()
        end
      end
      local more = #list > Lay.FINDER_ROWS and string.format(L["  |cff9d9d9d(%d-%d of %d: scroll for more)|r"], offset + 1,
        math.min(#list, offset + Lay.FINDER_ROWS), #list) or ""
      status:SetText((#list == 0 and L["|cff9d9d9dNo herb or vein by that name.|r\n"] or "") .. Lay.FilterText() .. more)
      all:SetEnabled(Lay.NodeFilter() ~= nil or Lay.AvailableOnly())
      -- (the herbs or ore button picked lit with the map menu's gold ring, the other dimmed)
      for k, b in pairs(f.kindButtons) do
        local picked = Lay.finderKind == k
        local dim = Lay.finderKind ~= nil and not picked
        if b.iconTex then
          b.iconTex:SetDesaturated(dim)
          b.iconTex:SetAlpha(dim and 0.45 or 1)
        end
        if picked and not b.glow and ns.GPS and ns.GPS.MakeGlow then b.glow = ns.GPS.MakeGlow(b) end
        if b.glow then b.glow:SetShown(picked) end
      end
      local on = Lay.AvailableOnly()
      state:SetText(on and ("|cff40ff40" .. L["on"] .. "|r") or ("|cffff4040" .. L["off"] .. "|r"))
    end
    f:EnableMouseWheel(true)
    f:SetScript("OnMouseWheel", function(_, delta)
      offset = math.max(0, math.min(offset - delta * 3, #list - Lay.FINDER_ROWS))
      f.Refresh()
    end)
    box:SetScript("OnTextChanged", function()
      offset = 0
      f.sel = nil -- (the text changed: no row highlighted till an arrow key, the D-pad or the mouse picks one)
      f.changes = (f.changes or 0) + 1
      f.Refresh()
    end)
    -- Up and Down move the highlight through the rows as in Search Places (Kooki3z 2026-11-20), stopping at the ends,
    -- the first Down the first row, the list scrolled to keep it in view; the controller's D-pad the same (PadKeys.lua)
    function f.PadHighlight(i)
      if i and (i < 1 or i > #list) then i = nil end
      f.sel = i
      local was = offset
      if i and i <= offset then offset = i - 1 end
      if i and i > offset + Lay.FINDER_ROWS then offset = i - Lay.FINDER_ROWS end
      if offset ~= was then return f.Refresh() end -- (scrolled: the rows filled again)
      for k, r in ipairs(rows) do r.hl:SetShown(r.entry ~= nil and f.sel == offset + k) end
    end
    function f.PadArrow(key)
      local n = #list
      if n == 0 or (key ~= "UP" and key ~= "DOWN") then return false end
      local i = f.sel
      if key == "DOWN" then i = i and math.min(n, i + 1) or 1
      elseif i then i = math.max(1, i - 1) end
      f.PadHighlight(i)
      return true
    end
    function f.PadCount() return #list end
    -- (coming up off the controller's keyboard: the last row shown, the one nearest it)
    function f.PadEnterList() if #list > 0 then f.PadHighlight(math.min(#list, offset + Lay.FINDER_ROWS)) end end
    function f.PadClose() box:ClearFocus() f:Hide() end
    -- (the controller's keyboard typing: as typed; the game's SetText runs OnTextChanged itself, a stand-in may not)
    function f.PadSetText(text)
      local was = f.changes
      box:SetText(text)
      if f.changes == was then box:GetScript("OnTextChanged")(box, true) end
      if box.SetCursorPosition then box:SetCursorPosition(#text) end
    end
    -- Enter: the highlighted row, as a click on it; none highlighted, the first one picked, or put back, as before
    function f.PadPick()
      local r = f.sel and rows[f.sel - offset]
      if r and r.entry then
        r:GetScript("OnClick")(r, "LeftButton")
        return
      end
      local e = list[1]
      if e and box:GetText() ~= "" then Lay.SetNodeFilter(e.name, not e.picked) end
    end
    if box.SetAltArrowKeyMode then box:SetAltArrowKeyMode(false) end
    box:SetScript("OnArrowPressed", function(self, key)
      if f.PadArrow(key) and self.SetCursorPosition then self:SetCursorPosition(#(self:GetText() or "")) end
    end)
    box:SetScript("OnEnterPressed", function() f.PadPick() end)
    box:SetScript("OnEscapePressed", function() f.PadClose() end)
    local function Quick() if ns.GPS and ns.GPS.RefreshQuick then ns.GPS.RefreshQuick() end end -- (its button lit)
    f:SetScript("OnShow", function()
      ns.LiftPopup(f) -- (over the map popped out of the minimap at once; this script replaced RegisterPopup's hook)
      f.Refresh()
      Quick()
    end)
    f:SetScript("OnHide", Quick)
  end
  -- (over the map it was opened from, each time it opens: the world map in world-map mode, the screen with no map;
  -- ns.CenterOnMap, Kooki3z 2026-12-08)
  if not f:IsShown() then ns.CenterOnMap(f) end
  f:Show()
  f.Refresh()
  f.box:SetFocus()
  return f
end

---------------------------------------------------------------------------
-- Import From GatherMate2 (1.3.10, asked 2026-11-19: "a way for players to import GatherMate2 data for herbs/mines";
-- once per startup check for new data and make the button glow, glowing too if never imported). Read only: nothing in
-- GatherMate2 is called. Its saved variables GatherMate2HerbDB / GatherMate2MineDB are { [uiMapID] = { [coord] =
-- nodeID } }, coord = floor(x * 10000 + 0.5) * 1000000 + floor(y * 10000 + 0.5) * 100 (its GatherMate:EncodeLoc /
-- DecodeLoc); the zones a storage addon of its holds are in GatherMate2.gmdbs[type].__gm2_storage_map. The nodes go
-- into the player's own herbs and ore (L.AddNodes: unconfirmed until gathered, the same node within NODE_MERGE_YD
-- known once), never into the shipped data.
---------------------------------------------------------------------------

-- GatherMate2's node IDs for the herbs and veins there are (its Constants.lua node_ids, by their English names as
-- KNOWN_NODES has them). Its variants (Poor Copper Vein, Stunted Silverleaf) share their node's ID.
Lay.GM2_NODES = {
  [201] = "Copper Vein", [202] = "Tin Vein", [203] = "Iron Deposit", [204] = "Silver Vein", [205] = "Gold Vein",
  [206] = "Mithril Deposit", [207] = "Ooze Covered Mithril Deposit", [208] = "Truesilver Deposit",
  [209] = "Ooze Covered Silver Vein", [210] = "Ooze Covered Gold Vein", [211] = "Ooze Covered Truesilver Deposit",
  [212] = "Ooze Covered Rich Thorium Vein", [213] = "Ooze Covered Thorium Vein", [214] = "Small Thorium Vein",
  [215] = "Rich Thorium Vein", [216] = "Hakkari Thorium Vein", [217] = "Dark Iron Deposit",
  [218] = "Lesser Bloodstone Deposit", [219] = "Incendicite Mineral Vein", [220] = "Indurium Mineral Vein",
  [225] = "Large Obsidian Chunk", [226] = "Small Obsidian Chunk",
  [401] = "Peacebloom", [402] = "Silverleaf", [403] = "Earthroot", [404] = "Mageroyal", [405] = "Briarthorn",
  [407] = "Stranglekelp", [408] = "Bruiseweed", [409] = "Wild Steelbloom", [410] = "Grave Moss", [411] = "Kingsblood",
  [412] = "Liferoot", [413] = "Fadeleaf", [414] = "Goldthorn", [415] = "Khadgar's Whisker", [416] = "Wintersbite",
  [417] = "Firebloom", [418] = "Purple Lotus", [420] = "Arthas' Tears", [421] = "Sungrass", [422] = "Blindweed",
  [423] = "Ghost Mushroom", [424] = "Gromsblood", [425] = "Golden Sansam", [426] = "Dreamfoil",
  [427] = "Mountain Silversage", [428] = "Plaguebloom", [429] = "Icecap", [431] = "Black Lotus",
}
Lay.GM2_DBS = { { kind = "herb", global = "GatherMate2HerbDB", type = "Herb Gathering" },
  { kind = "ore", global = "GatherMate2MineDB", type = "Mining" } }
Lay.GM2_CHECK_WAIT = 8 -- seconds after login the check starts (off the login's own busy frames)
Lay.GM2_SLICE_MS = 3 -- the check's and the import's work per frame
Lay.GM2_BATCH = 100 -- nodes read between looks at the clock

-- GatherMate2_Data (asked 2026-11-19: "the 1 button should handle both data, either from player collected or from the
-- additional data addon"): its WoW Forever node set (Wowhead's, its forever\ files: every herb and vein, by the same
-- uiMapIDs and coords as GatherMate2's own) in GatherMateData2HerbDB / GatherMateData2MineDB. Load on demand: loaded by
-- the import's click (nothing else in it runs: no merge into GatherMate2), never at login; the startup check reads
-- only its version, so a new version glows too.
Lay.GM2_DATA_ADDON = "GatherMate2_Data"
Lay.GM2_DATA_DBS = { { kind = "herb", global = "GatherMateData2HerbDB" }, { kind = "ore", global = "GatherMateData2MineDB" } }

local function AddOnLoaded(name)
  local fn = (C_AddOns and C_AddOns.IsAddOnLoaded) or IsAddOnLoaded
  if not fn then return false end
  local ok, on = pcall(fn, name)
  return (ok and on) and true or false
end

-- GatherMate2 loaded (the button shows only then).
function Lay.GM2Loaded() return AddOnLoaded("GatherMate2") end

-- GatherMate2_Data installed and enabled (loaded already, or loadable on demand).
function Lay.GM2DataInstalled()
  if AddOnLoaded(Lay.GM2_DATA_ADDON) then return true end
  local info = (C_AddOns and C_AddOns.GetAddOnInfo) or GetAddOnInfo
  if not info then return false end
  local ok, name, _, _, loadable, reason = pcall(info, Lay.GM2_DATA_ADDON)
  if not ok or not name then return false end
  return (loadable == true or reason == "DEMAND_LOADED") and true or false
end

-- Its version ("v42.0"), or nil without it: part of the startup check's signature.
function Lay.GM2DataVersion()
  if not Lay.GM2DataInstalled() then return nil end
  local meta = (C_AddOns and C_AddOns.GetAddOnMetadata) or GetAddOnMetadata
  local ok, v = false, nil
  if meta then ok, v = pcall(meta, Lay.GM2_DATA_ADDON, "Version") end
  return (ok and v and tostring(v)) or "?"
end

-- Load it for the import (a click: its files read once, a short pause the first time). True when its tables are there.
function Lay.GM2LoadData()
  if not Lay.GM2DataInstalled() then return false end
  if not AddOnLoaded(Lay.GM2_DATA_ADDON) then
    local load = (C_AddOns and C_AddOns.LoadAddOn) or LoadAddOn
    if load then pcall(load, Lay.GM2_DATA_ADDON) end
  end
  return type(rawget(_G, Lay.GM2_DATA_DBS[1].global)) == "table" or type(rawget(_G, Lay.GM2_DATA_DBS[2].global)) == "table"
end

-- GatherMate2's herb and mine tables: { { kind, t, data }, ... } (its main ones, any its storage addons hold, and with
-- `withData` GatherMate2_Data's, loaded, `data` true).
function Lay.GM2Stores(withData)
  local out, seen = {}, {}
  local function add(kind, t, data)
    if type(t) == "table" and not seen[t] then
      seen[t] = true
      out[#out + 1] = { kind = kind, t = t, data = data or nil }
    end
  end
  local gm = rawget(_G, "GatherMate2")
  for _, d in ipairs(Lay.GM2_DBS) do
    add(d.kind, rawget(_G, d.global))
    pcall(function()
      local dbs = type(gm) == "table" and rawget(gm, "gmdbs")
      local meta = type(dbs) == "table" and rawget(dbs, d.type)
      local map = type(meta) == "table" and rawget(meta, "__gm2_storage_map")
      if type(map) == "table" then for _, t in pairs(map) do add(d.kind, t) end end
    end)
  end
  -- (after the player's own: what they gathered goes in first)
  if withData then
    for _, d in ipairs(Lay.GM2_DATA_DBS) do add(d.kind, rawget(_G, d.global), true) end
  end
  return out
end

-- Every zone of every table: { { store, zone }, ... }.
local function GM2Zones(withData)
  local zones = {}
  for _, store in ipairs(Lay.GM2Stores(withData)) do
    for zone, list in pairs(store.t) do
      if type(list) == "table" then zones[#zones + 1] = { store = store, zone = zone } end
    end
  end
  return zones
end

-- A walk over every node of GatherMate2's, in slices: job.zones and where it is (zi, key). `job.each(kind, zone,
-- coord, id, store)` per node. Stops at `deadline` (looked at every GM2_BATCH nodes). Returns true when done.
local function GM2Walk(job, deadline, now)
  local n = 0
  while job.zi <= #job.zones do
    local z = job.zones[job.zi]
    local list = z.store.t[z.zone]
    if type(list) ~= "table" then list = {} end
    local k = job.key
    if k ~= nil and list[k] == nil then
      -- (the node it stopped at gone since, GatherMate2 removing it: the rest of that zone left, never an error)
      job.zi, job.key = job.zi + 1, nil
    else
      local v
      while true do
        k, v = next(list, k)
        if k == nil then break end
        job.each(z.store.kind, z.zone, k, v, z.store)
        n = n + 1
        if n >= Lay.GM2_BATCH then
          n = 0
          if job.flush then job.flush(job) end -- (the import's: its nodes in before the clock's looked at)
          if now() >= deadline then
            job.key = k
            return false
          end
        end
      end
      job.zi, job.key = job.zi + 1, nil
    end
  end
  return true
end

-- The signature's running checksum of one node.
local function GM2Sum(sum, zone, coord, id)
  if type(coord) ~= "number" or type(id) ~= "number" then return sum end
  return (sum + (coord % 1000003) * 31 + (tonumber(zone) or 0) * 7 + id) % 2147483647
end

-- Lay.gm2: the check's and the import's state, in memory: { phase = "check" / "import" / nil, job, sig, herbs, mines
-- (what GatherMate2 itself has, once checked), dataVer (GatherMate2_Data's version, nil without it), progress (0..1),
-- result (the last import's line) }. Saved: ns.db.gm2 = { sig (the signature when last imported), herbs, mines, at }.
-- The signature: GatherMate2's own nodes (counts, checksum) and GatherMate2_Data's version, never its nodes (they're
-- read only by the import, loaded then), so it's the same whether that's loaded or not.
Lay.gm2 = Lay.gm2 or {}

local function Refresh()
  if ns.GPS and ns.GPS.RefreshQuick then pcall(ns.GPS.RefreshQuick) end
end

-- Start the signature check (how many of each and a checksum of every node), done by L.GM2Pump in slices.
function Lay.GM2StartCheck()
  local g = Lay.gm2
  if g.phase or not Lay.GM2Loaded() then return false end
  local job = { zones = GM2Zones(false), zi = 1, herbs = 0, mines = 0, sum = 0, dataVer = Lay.GM2DataVersion() }
  job.each = function(kind, zone, coord, id)
    if kind == "herb" then job.herbs = job.herbs + 1 else job.mines = job.mines + 1 end
    job.sum = GM2Sum(job.sum, zone, coord, id)
  end
  g.phase, g.job = "check", job
  Lay.GM2Drive()
  return true
end

-- What the check found: GatherMate2 has herbs or mines (or GatherMate2_Data is installed), and the player never
-- imported them or they changed since (a new GatherMate2_Data version too).
function Lay.GM2HasNew()
  local g = Lay.gm2
  if not g.sig or ((g.herbs or 0) + (g.mines or 0) == 0 and not g.dataVer) then return false end
  local saved = ns.db and ns.db.gm2
  return not saved or saved.sig ~= g.sig
end

-- The button glows: GatherMate2 loaded, the check done and something new, not importing now.
function Lay.GM2Glow()
  return (Lay.GM2Loaded() and Lay.gm2.phase ~= "import" and Lay.GM2HasNew()) and true or false
end

-- Import every GatherMate2 herb and mine into the player's own (L.AddNodes), in slices with the progress on the
-- button. The signature is taken on the way (the import reads every node anyway) and saved at the end.
function Lay.GM2Import()
  local g = Lay.gm2
  if g.phase == "import" or not Lay.GM2Loaded() then return false end
  local dataVer = Lay.GM2DataVersion()
  if dataVer then Lay.GM2LoadData() end -- (GatherMate2_Data's every herb and vein, with the player's own)
  local zones = GM2Zones(true)
  local total = 0
  for _, z in ipairs(zones) do
    for _ in pairs(z.store.t[z.zone]) do total = total + 1 end -- (counting only: cheap, no garbage)
  end
  local job = { zones = zones, zi = 1, herbs = 0, mines = 0, sum = 0, total = total, seen = 0, dataVer = dataVer,
    batch = { herb = {}, ore = {} }, state = {}, added = { herb = 0, ore = 0 }, had = 0, skipped = 0 }
  job.each = function(kind, zone, coord, id, store)
    job.seen = job.seen + 1
    if not (store and store.data) then -- (the signature: GatherMate2's own, as the startup check takes it)
      if kind == "herb" then job.herbs = job.herbs + 1 else job.mines = job.mines + 1 end
      job.sum = GM2Sum(job.sum, zone, coord, id)
    end
    local name = type(id) == "number" and Lay.GM2_NODES[id]
    local x, y, cont
    if name and nodeKind[name] == kind and type(coord) == "number" then
      x, y, cont = Lay.MapToWorld(tonumber(zone), math.floor(coord / 1000000) / 10000,
        math.floor(coord % 1000000 / 100) / 10000)
    end
    if x and cont then
      local b = job.batch[kind]
      b[#b + 1] = { level = cont, x = x, y = y, name = name, kind = kind }
    else
      job.skipped = job.skipped + 1 -- (a node of a later expansion's, a map this client hasn't got)
    end
  end
  g.phase, g.job, g.progress, g.result = "import", job, 0, nil
  Lay.GM2Drive()
  Refresh()
  return true
end

-- The import's nodes read this slice into the player's own.
local function GM2Flush(job)
  for kind, list in pairs(job.batch) do
    if #list > 0 then
      local added, had = Lay.AddNodes(list, job.state)
      job.added[kind] = job.added[kind] + added
      job.had = job.had + had
      job.batch[kind] = {}
    end
  end
end

-- The group separator of each language's numbers when the game has no BreakUpLargeNumbers (its own follows the
-- client's language): German, Spanish, Italian and Portuguese "1.234", French and Russian "1 234", the rest "1,234".
Lay.THOUSANDS_SEP = { deDE = ".", esES = ".", esMX = ",", itIT = ".", ptBR = ".", frFR = " ", ruRU = " " }

-- A count as the game writes them (BreakUpLargeNumbers: 1,234 in English, 1.234 in German), else grouped by the
-- language's own separator (Lay.THOUSANDS_SEP). Every count a player reads goes through this (item 238).
function Lay.Thousands(n)
  n = math.floor(n or 0)
  local fn = rawget(_G, "BreakUpLargeNumbers")
  if fn then
    local ok, s = pcall(fn, n)
    if ok and type(s) == "string" then return s end
  end
  local loc = rawget(_G, "GetLocale") and GetLocale() or "enUS"
  local sep = Lay.THOUSANDS_SEP[loc] or ","
  local sign, out = "", tostring(n)
  if out:sub(1, 1) == "-" then sign, out = "-", out:sub(2) end
  local b = 1
  while b > 0 do out, b = out:gsub("^(%d+)(%d%d%d)", "%1" .. sep:gsub("%%", "%%%%") .. "%2") end
  return sign .. out
end
Lay.GM2Thousands = Lay.Thousands -- (its first name, from the GatherMate2 import)

-- The import's line: "Imported 1,234 herbs and 567 mines, 89 already known."
function Lay.GM2ResultText(job)
  if job.added.herb + job.added.ore + job.had == 0 then return L["GatherMate2 has no herbs or mines to import."] end
  local T = Lay.GM2Thousands
  return Format(L["Imported %s herbs and %s mines, %s already known."], T(job.added.herb), T(job.added.ore), T(job.had))
end

-- One slice of the check or the import, until `deadline` (ms on `now()`'s clock; debugprofilestop's by default).
-- Returns true while there's more.
function Lay.GM2Pump(deadline, now)
  local g = Lay.gm2
  local job = g.job
  if not g.phase or not job then return false end
  now = now or debugprofilestop
  -- (its share of the frame's total for every background job, Scheduler.lua; a deadline given: the caller's own)
  local Sched = not deadline and ns.Sched
  local t0 = now()
  deadline = deadline or (t0 + (Sched and Sched.Grant("gm2", Lay.GM2_SLICE_MS) or Lay.GM2_SLICE_MS))
  if g.phase == "import" then job.flush = GM2Flush end
  local done = GM2Walk(job, deadline, now)
  if Sched then Sched.Spent("gm2", now() - t0, not done) end
  if g.phase == "import" then
    GM2Flush(job)
    g.progress = job.total > 0 and math.min(1, job.seen / job.total) or 1
    if not done and ns.GPS and ns.GPS.SetQuickProgress then pcall(ns.GPS.SetQuickProgress, "gm2Import", g.progress) end
  end
  if not done then return true end
  g.sig = job.herbs .. ":" .. job.mines .. ":" .. job.sum .. (job.dataVer and ("|" .. job.dataVer) or "")
  g.herbs, g.mines, g.dataVer = job.herbs, job.mines, job.dataVer
  if g.phase == "import" then
    if ns.db then ns.db.gm2 = { sig = g.sig, herbs = job.herbs, mines = job.mines, at = time and time() or 0 } end
    g.result = Lay.GM2ResultText(job)
    if job.added.herb + job.added.ore > 0 then
      Lay.version = Lay.version + 1
      if ns.MarkUnsaved then ns.MarkUnsaved("gm2:" .. tostring(time and time() or 0), "add") end
    end
    if ns.Print then ns.Print(g.result) end
    if ns.GPS and ns.GPS.SetQuickProgress then pcall(ns.GPS.SetQuickProgress, "gm2Import", nil) end
  end
  g.phase, g.job = nil, nil
  Refresh()
  return false
end

-- The frame that pumps it: GM2_SLICE_MS a frame while there's work, hidden otherwise.
function Lay.GM2Drive()
  if not CreateFrame then return end
  local f = Lay.gm2Frame
  if not f then
    f = CreateFrame("Frame")
    Lay.gm2Frame = f
    f:SetScript("OnUpdate", function(self)
      local ok, more = pcall(Lay.GM2Pump)
      if not ok then
        Lay.gm2.phase, Lay.gm2.job = nil, nil
        if ns.GPS and ns.GPS.SetQuickProgress then pcall(ns.GPS.SetQuickProgress, "gm2Import", nil) end
      end
      if not (ok and more) then self:Hide() end
    end)
  end
  f:Show()
end

-- Once per startup (PLAYER_LOGIN, Core.lua): the check, GM2_CHECK_WAIT seconds in. Nothing without GatherMate2.
function Lay.GM2OnLogin()
  if not Lay.GM2Loaded() then return end
  if C_Timer and C_Timer.After then C_Timer.After(Lay.GM2_CHECK_WAIT, function() pcall(Lay.GM2StartCheck) end) end
end

-- The unconfirmed herbs and ore (imported, from GatherMate2 or a list, not gathered here since): how many.
function Lay.UnconfirmedCount()
  local n = 0
  for _, list in pairs(DB() or {}) do
    for _, node in ipairs(list) do if node[6] then n = n + 1 end end
  end
  return n
end

-- Remove every unconfirmed herb and vein (asked 2026-11-19: "a way to remove this data from an import ... wipe
-- unverified nodes from the local data. Require confirmation": Options > Map icons' button, asked first,
-- O.AskRemoveUnconfirmed). Only by the player's click: never by itself (keep data forever). Those gathered stay.
-- GatherMate2's import is undone with them, so its button glows again. Returns how many, or nil while importing.
function Lay.RemoveUnconfirmed()
  if Lay.gm2.phase == "import" then return nil end
  local db = DB()
  if not db then return 0 end
  local removed = 0
  for _, list in pairs(db) do
    local j = 0
    for i = 1, #list do
      local node = list[i]
      list[i] = nil
      if node[6] then
        removed = removed + 1
      else
        j = j + 1
        list[j] = node
      end
    end
  end
  if ns.db then ns.db.gm2 = nil end
  Lay.gm2.result = nil
  if removed > 0 then
    Lay.version = Lay.version + 1
    if ns.MarkUnsaved then ns.MarkUnsaved("unconfirmed:" .. tostring(time and time() or 0), "remove") end
  end
  Refresh()
  return removed
end

-- The quick button's tooltip line: importing, the last import's line, or what the check found.
function Lay.GM2Status()
  local g = Lay.gm2
  if g.phase == "import" then
    return Format(L["Importing from GatherMate2: %d%%"], math.floor((g.progress or 0) * 100 + 0.5))
  end
  if g.result then return g.result end
  if Lay.GM2HasNew() then return L["GatherMate2 has herbs or mines you haven't imported."] end
  return nil
end

-- For /agps debug layers.
function Lay.Describe()
  local Q, QL = C_QuestLog, C_QuestLine
  local db = DB() or {}
  local n = 0
  for _, list in pairs(db) do n = n + #list end
  local tmpl = {}
  for t in pairs(Lay.lastTemplates or {}) do tmpl[#tmpl + 1] = t end
  table.sort(tmpl)
  local prof = {}
  for k in pairs(Professions()) do prof[#prof + 1] = k end
  local nAreas = 0
  for _, a in pairs(areas) do if a.segs and #a.segs > 0 then nAreas = nAreas + 1 end end
  local nEmpty, nTracing = 0, 0
  for _, a in pairs(areas) do
    if a.tracing then nTracing = nTracing + 1 elseif a.segs and #a.segs == 0 then nEmpty = nEmpty + 1 end
  end
  local job = jobs[1]
  local here = C_Map.GetBestMapForUnit and C_Map.GetBestMapForUnit("player")
  local list = here and areaLists[here]
  return string.format("areas: hit test=%s (%s, tried %s s ago) traced=%d empty=%d tracing=%d queued=%d%s"
      .. " combat=%s map=%s quests listed=%d log=%d | ",
    tostring(Lay.hitterName), tostring(Lay.hitterNote), Lay.hitterTried and string.format("%.0f", GetTime() - Lay.hitterTried) or "never",
    nAreas, nEmpty, nTracing, #jobs,
    job and string.format(" (first: quest %d map %d %s %d)", job.quest, job.map, job.phase, job.k or 0) or "",
    tostring(InCombat()), tostring(here), list and #list.quests or -1, #Lay.LogQuests())
    .. string.format("GetQuestsOnMap=%s GetAvailableQuestLines=%s IsQuestTrivial=%s nodes=%d professions=%s worldmap pins=%s",
    tostring(Q and Q.GetQuestsOnMap ~= nil), tostring(QL and QL.GetAvailableQuestLines ~= nil),
    tostring(Q and Q.IsQuestTrivial ~= nil), n, table.concat(prof, ","), table.concat(tmpl, ","))
end

