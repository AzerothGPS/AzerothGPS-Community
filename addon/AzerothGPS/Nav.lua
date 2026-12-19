-- Navigation state: stops, current route (via Router), distance and ETAs.
local _, ns = ...
local L = ns.L or setmetatable({}, { __index = function(_, k) return k end }) -- (the game's language: Locales.lua)
local Format = ns.Format or string.format
local Geo = ns.Geo
local unpack = unpack or table.unpack

local N = {}
ns.Nav = N

local DEFAULT_RUN = 7 -- yd/s, normal run speed
N.SPEED_SANE = 3 -- (an ability's speed kept only up to this many times the plain run: past it, GM speed or a buff)
local ARRIVED_YD = 10
local REROUTE_SECONDS = 2 -- at most this often while moving (option rerouteSeconds, Performance)
local REROUTE_MOVED_YD = 15 -- ...and only after moving this far (scaled with it)
local REROUTE_STALE = 30 -- standing still: refresh this often anyway
local OFF_ROUTE_YD = 30 -- further than this from the route: recalculate it (on a finer grid's stretch, scaled: N.OffRouteYd)
-- A terrain search from the player's position finished: the route is recalculated to use
-- it, but at most this often: each recalculation starts searches from the new position,
-- and recalculating on each of those would loop (a recalculation a few times a second).
local SEARCH_RECALC_SECONDS = 3 -- (scaled with rerouteSeconds too)
-- How often a route off the player's way is recalculated (Options > Performance): seconds, and the
-- yards moved and seconds between recalculations for finished searches, scaled with it.
function N.RerouteTiming()
  local st = ns.settings and ns.settings.gps
  local secs = math.max(REROUTE_SECONDS, st and st.rerouteSeconds or REROUTE_SECONDS)
  local k = secs / REROUTE_SECONDS
  return secs, REROUTE_MOVED_YD * k, SEARCH_RECALC_SECONDS * k
end
local searchDirty, searchRecalcAt = false, -math.huge
local FOLLOW_MAX_AGE = 20 -- following the route: recalculate this often anyway
-- The walked part behind the player is trimmed off as they go (every TRIM_MOVED_YD), apart
-- from recalculations (at most every REROUTE_SECONDS and REROUTE_MOVED_YD): the route shrinks
-- behind them smoothly instead of in jumps. Only the next TRIM_AHEAD_YD of it is searched.
N.TRIM_MOVED_YD = 2
N.TRAM_MAP = 369 -- the Deeprun Tram's own map (Data/Transports.lua: its ride)
N.TRIM_AHEAD_YD = 120
-- A recalculation that comes out clearly longer while the player is still on the current
-- route (e.g. a terrain search near an obstacle hasn't finished yet) keeps the current
-- route: while the new one is provisional, or for up to KEEP_SECONDS if it's final.
local LONGER_SHARE, LONGER_YD = 1.1, 30 -- "clearly longer": more than 10% and 30 yd
local KEEP_SECONDS = 20

N.stops = {} -- { { x, y, cont, name, icon }, ... } in visiting order
-- Who changed the route (item 206, Kooki3z 2026-12-02: a leveling guide's route "gets dropped and switched to off ... if
-- player didn't set another route or turn it off themselves it should stay enabled"): N.playerEdits counts the routes
-- set, cleared or with a stop removed (N.SetStops, N.Clear, N.RemoveStop, N.SetLoop), but for those made by AzerothGPS
-- itself, inside N.ByCode (a stop reached, a dungeon's boss route, another addon's route through the API, a guide's own
-- step done). A guide turns off only when its stop went with the player's own change (N.GuideNoStop).
N.playerEdits = 0
N.byCode = 0
function N.PlayerEdit() -- (no more file locals: Lua 5.1 allows 200)
  if N.byCode == 0 then N.playerEdits = N.playerEdits + 1 end
end
-- fn(...) as AzerothGPS's own change, not the player's: its results (an error passed on, the count put back first).
function N.ByCodeDone(ok, ...)
  N.byCode = N.byCode - 1
  if not ok then error((...), 0) end
  return ...
end
function N.ByCode(fn, ...)
  N.byCode = N.byCode + 1
  return N.ByCodeDone(pcall(fn, ...))
end
N.dest = nil -- the next stop (N.stops[1])
N.route = nil -- Router result from the player's position at routeX/routeY
N.arrivedAt = nil
N.MAX_STOPS = 100 -- a trip's stops (imported lists, /way, placed)
N.PLAN_AHEAD = 8 -- stops routed and drawn ahead at most (option stopsAhead, default 3); the next comes in as each is reached
N.MAX_LOOP_STOPS = 5000 -- a farming loop (nodes circled on the map): every node of a zone (1.4.10, Kooki3z: "yes raise
-- the cap for all nodes in the zone"; was 60). A ceiling only: a zone's herbs and ore are 1,500 at the most
N.LOOP_AHEAD = 4 -- a loop routes this many stops ahead (it goes round and round)
N.loop = false -- the stops are a loop: reaching one moves it to the end
-- The stops go in the order listed, never reordered (an import with "Route in the listed order", gps.importKeepOrder:
-- the fastest order, its reorders on the way and a quest area's stop brought forward all left out; a stop added later
-- goes at the end). Saved with the stops.
N.keepOrder = false
-- (each stop of such a trip carries it too, `listed`: saved with it, so the order holds whatever reaches the stops)
function N.ListedOrder()
  if N.keepOrder then return true end
  for _, d in ipairs(N.stops) do
    if d.listed then return true end
  end
  return false
end
N.ICON = "Interface\\TargetingFrame\\UI-RaidTargetingIcon_%d"
-- Marker for the k-th stop placed (raid icon numbers): square, star, triangle, diamond,
-- moon, circle. Cross and skull aren't used: after the six, the markers start over.
N.MARKER_ORDER = { 6, 1, 4, 3, 5, 2 }
N.SQUARE = 6
-- (1.4.9, Kooki3z 2026-12-06: "allow players to start with another raid icon and its route color in the raid icon
-- rotation instead of square") The first stop's marker, Options > Map's "First stop's raid icon" (`firstStopMarker`,
-- one of the rotation's six, square by default): the rotation starts there and goes round in MARKER_ORDER's order, so
-- it never reaches cross or skull. (Kooki3z 2026-12-06: "cross and skull shouldn't be in the list at all": a cross or
-- skull saved before is the square)
function N.FirstMarker()
  local gps = ns.settings and ns.settings.gps
  local m = gps and tonumber(gps.firstStopMarker)
  for _, k in ipairs(N.MARKER_ORDER) do
    if m == k then return m end
  end
  return N.SQUARE
end
N.markerOrders = {} -- [first marker] = its rotation (not a file-level local: Nav.lua is at the 200 limit)
function N.MarkerOrder()
  local first = N.FirstMarker()
  local o = N.markerOrders[first]
  if o then return o end
  o = {}
  local at = 1
  for i, m in ipairs(N.MARKER_ORDER) do if m == first then at = i end end
  for i = 0, #N.MARKER_ORDER - 1 do o[#o + 1] = N.MARKER_ORDER[(at - 1 + i) % #N.MARKER_ORDER + 1] end
  N.markerOrders[first] = o
  return o
end
function N.MarkerFor(k)
  local o = N.MarkerOrder()
  return o[(k - 1) % #o + 1]
end

-- The first marker (in the rotation, N.MarkerOrder) that none of the given stop lists uses yet.
function N.NextMarker(...)
  local used = {}
  for _, list in ipairs({ ... }) do
    for _, d in ipairs(list) do if d.icon then used[d.icon] = true end end
  end
  local count = 0
  for _, list in ipairs({ ... }) do count = count + #list end
  local order = N.MarkerOrder()
  if count < #order then
    for _, m in ipairs(order) do
      if not used[m] then return m end
    end
  end
  return N.MarkerFor(count + 1) -- all in use: start over
end
-- The route's color (Options > Map's "Route color", `routeColor`; 1.4.9, Kooki3z 2026-12-06: "Raid icon color, pink,
-- or rainbow"): "marker" (the default: each leg in the color of the stop it leads to; a lone stop with the square keeps
-- the usual blues, as before), "pink", "black" (Kooki3z 2026-12-06: "Also add a color option for black") or "rainbow".
-- Anything else saved (1.4.8's "blue") reads as "marker".
N.ROUTE_COLORS = { "marker", "pink", "black", "rainbow" }
N.PINK = { 1, 0.4, 0.78 }
-- (near black, still seen over dark ground; rides a dark gray rather than a darker black, to tell them apart)
N.BLACK, N.BLACK_RIDE = { 0.06, 0.06, 0.06 }, { 0.3, 0.3, 0.3 }
function N.RouteColorMode()
  local gps = ns.settings and ns.settings.gps
  local v = gps and gps.routeColor
  if v == "pink" or v == "black" or v == "rainbow" then return v end
  return "marker"
end
-- Pink or Rainbow on every stop's leg (Options > Map's "For all stops", `routeColorAllStops`, off by default; Kooki3z
-- 2026-12-06: "add a tick box under this thats off by default and says "For all stops""). Off: only the way to the
-- first stop takes it, the legs after match their stops' raid icons.
function N.RouteAllStops()
  local gps = ns.settings and ns.settings.gps
  return gps and gps.routeColorAllStops == true or false
end
-- Stop `d`'s marker color for its leg (the `stop`-th; nil: the first), or nil for the route's own: "Match raid icon"'s
-- lone stop (`multi` false) with the square or no marker keeps the usual blues; with Pink or Rainbow the first stop's
-- leg (every leg with "For all stops") is the route look's (Looks.RouteLook). A stop drawn with a map icon (`tex`, the
-- green check of 1.4.9) still has its marker number from the rotation, and its leg takes that color.
function N.StopLegColor(d, multi, stop)
  if not d or d.corpse then return nil end
  if N.RouteColorMode() ~= "marker" and ((stop or 1) <= 1 or N.RouteAllStops()) then return nil end
  local m = d.icon or 1
  if not multi and (d.icon == nil or m == N.SQUARE) then return nil end
  return N.MARKER_COLORS[m]
end
-- Route color per marker (star, circle, diamond, triangle, moon, square, cross, skull),
-- for trips with several stops: each leg in the color of the stop it leads to.
N.MARKER_COLORS = {
  { 1, 0.85, 0.1 }, { 1, 0.5, 0.05 }, { 0.75, 0.3, 1 }, { 0.25, 0.85, 0.25 },
  { 0.65, 0.8, 1 }, { 0.15, 0.5, 1 }, { 1, 0.2, 0.15 }, { 0.92, 0.92, 0.92 },
}
-- (their names, as the dungeon map's color picker shows them: GPS.DUNGEON_PATH_COLORS)
N.MARKER_COLOR_NAMES = { L["Yellow"], L["Orange"], L["Purple"], L["Green"], L["Light Blue"], L["Blue"], L["Red"],
  L["White"] }
-- (and their ids, the saved `dungeonPathColor`: the same in every language)
N.MARKER_COLOR_KEYS = { "yellow", "orange", "purple", "green", "lightblue", "blue", "red", "white" }
-- A raid icon's name (1 star ... 8 skull) in the game's language (its own RAID_TARGET_n); English where it has none.
N.MARKER_NAMES = { "Star", "Circle", "Diamond", "Triangle", "Moon", "Square", "Cross", "Skull" }
function N.MarkerName(m)
  local g = _G["RAID_TARGET_" .. tostring(m)]
  if type(g) == "string" and g ~= "" then return g end
  return N.MARKER_NAMES[m] or tostring(m)
end
local version = 0 -- bumped when the stops change (cache key for the stretches between stops)

local function Copy(d)
  -- (in rock, a wall or on a roof: on the nearest walkable ground first, once a stop; StopSnap.lua, item 116b)
  -- (not while it's being made for a background look-up later, N.StopCopy: `N.copyLater`, or a stop waiting on one)
  local lookingLater = N.copyLater or d.lookLater
  if not d.snapped and ns.StopSnap and not lookingLater then
    d = ns.StopSnap.Stop(d)
    -- (in a background job, N.LookLater's: a pause before the height's look-up when the slice is up, its ground tile
    -- read in one go)
    local Rt = ns.Router
    if Rt and Rt.SliceOver and Rt.SliceOver() then coroutine.yield() end
  end
  -- (a stop with no height of its own at an NPC's spot: that NPC's, N.SpawnZ. Not a guide's: theirs is looked up their
  -- own way, the guides' shipped waypoint heights first, RestedXP.lua's X.HeightXY; nor a corpse's)
  -- (else every stop's best guess when it's made, N.GuessStopZ: the grid's floor, the ground, a road's near; `zSource`
  -- says which, "unknown" when none in range, not looked for again)
  local z, zSource = d.z, d.zSource
  -- (at a dungeon's or raid's way in, its icon's spot: its portal's height, N.EntrancePortalAt; Kooki3z 2026-11-23,
  -- Blackrock Depths' stop "arrived" on the mountainside 108 yd over its door)
  -- (looked at once: a stop copied again (Save's, each change of the route) has its `zSource` from the first time, and
  -- its portal or ghost height then was none. 1.4.10: a zone's farming loop of 1,000+ stops looked them all up again on
  -- every node reached, ~3 ms of instructions each time)
  if z == nil and zSource == nil and not d.corpse and N.EntrancePortalAt then
    local t = N.EntrancePortalAt(d.cont, d.x, d.y)
    if t and t.z1 then z, zSource = t.z1, "own" end
    -- (a raid's way in through another instance: its own spot's height, Blackwing Lair's orb; item 185)
    if z == nil and N.EntranceGhostZ then
      local gz = N.EntranceGhostZ(d.cont, d.x, d.y)
      if gz then z, zSource = gz, "own" end
    end
  end
  if z ~= nil then
    zSource = zSource or "own"
  elseif zSource == nil and not d.corpse and N.EntrancePortalAt then
    -- (at a dungeon's or raid's way in, its icon's spot: its portal's height, N.EntrancePortalAt; Kooki3z 2026-11-23,
    -- Blackrock Depths' stop "arrived" on the mountainside 108 yd over its door. A known height, as an NPC's)
    local t = N.EntrancePortalAt(d.cont, d.x, d.y)
    if t and t.z1 then z, zSource = t.z1, "portal" end
  end
  if z == nil and zSource == nil and not (d.corpse or d.rxp or d.zygor or d.polestar or d.questify or d.apr or d.openxp or d.flowup or d.guidelime or d.dugi
      or d.guideAhead)
      and N.GuessStopZ and not lookingLater then
    z, zSource = N.GuessStopZ(d)
  end
  -- (a guess is the route's height for the stop, `guessZ` (N.StopZ), not the stop's own: arriving and "Above you"
  -- go by a known height only, an NPC's, a portal's or its own. The map's ground's in the open land kept aside,
  -- `groundZ`: there the land's routes go as they did; by a city's grid (under Thunder Bluff's cliffs) it's the route's
  -- height)
  local groundZ, guessZ = d.groundZ, d.guessZ
  if z and zSource ~= "own" and zSource ~= "npc" and zSource ~= "portal" then
    if zSource == "terrain" and not N.InGridBox(d.cont, d.x, d.y) then groundZ = z else guessZ = z end
    z = nil
  end
  return { x = d.x, y = d.y, cont = d.cont, name = d.name, icon = d.icon, corpse = d.corpse, questRoute = d.questRoute,
    tex = d.tex, boss = d.boss, enc = d.enc, z = z, zSource = zSource, groundZ = groundZ, guessZ = guessZ, quest = d.quest,
    turnin = d.turnin,
    questLog = d.questLog, -- (the Quest Route's, made from the quest log: N.OnWholeQuestRoute)
    pickup = d.pickup, questLevel = d.questLevel, -- (a quest to pick up, its giver's: Layers.PickupStops, 1.4.17)
    parts = d.parts, partAt = d.partAt, -- (a quest area in parts, Layers.QuestAreaSpots: the one chosen, OrderStops)
    inPart = d.inPart, -- (moved from its quest's icon to a part of its area: N.RefreshQuestParts)
    rxp = d.rxp, -- (a RestedXP step's: its key, RestedXP.lua)
    zygor = d.zygor, -- (a Zygor step's: its key, Zygor.lua)
    polestar = d.polestar, -- (a Polestar step's: its key, Polestar.lua)
    questify = d.questify, -- (a Questify step's: its key, Questify.lua)
    apr = d.apr, -- (an Azeroth Pilot Reloaded step's: its key, AzerothPilot.lua)
    openxp = d.openxp, -- (an OpenXP step's: its key, OpenXP.lua)
    flowup = d.flowup, -- (a FlowUp step's: its key, FlowUp.lua)
    guidelime = d.guidelime, -- (a Guidelime step's: its key, Guidelime.lua)
    dugi = d.dugi, -- (a Dugi step's: its key, Dugi.lua)
    guideAhead = d.guideAhead, aheadKey = d.aheadKey, -- (a guide's step ahead: its guide and key, GuideAhead.lua)
    guide = d.guide, -- (a guide step's guide and step, "RestedXP, step 89": its map pin's tooltip, N.GuideStopName)
    guideStep = d.guideStep, -- (a guide step's own step, without its place: N.GuideStepMoved)
    guideQuests = d.guideQuests, -- (the quests the guide's step is to do there, its kill or collect: N.GuideQuestHold)
    guideMoved = d.guideMoved, -- (the quests whose area its place moved in, its guide's step the same: N.GuideStepMoved)
    guideIcon = d.guideIcon, -- (the spell or item its guide's step casts or uses: its icon by the stop's name, N.GuideCastIcon)
    areaFallback = d.areaFallback, -- (its own place, moved to its quest's area's edge: N.CheckQuestAreaFallback)
    questie = d.questie, -- (Questie's "Set TomTom Target", Import.QuestieTarget)
    tomtom = d.tomtom, -- (a waypoint set through the TomTom stand-in: its key, TomTomStandIn.lua)
    tomtomGuide = d.tomtomGuide, -- (and the guide's own addon that set it: never waited behind by that guide, item 241)
    follow = d.follow, followLost = d.followLost, -- (a group member followed, and not seen now: PartyFollow.lua)
    noHeight = d.noHeight, -- (a spot of Questie's data, no height of its own: its height guessed, QuestieData.lua)
    shop = d.shop, -- (a Shopping List vendor's: the list's items it's for, ShoppingRoute.lua)
    npcId = d.npcId, npcName = d.npcName, -- (an NPC's from the search or its pin: its creature id and name, the Target button's)
    npcTarget = d.npcTarget, -- (a guide's NPC by its name alone, none of our lists having it: N.InsertStop)
    listed = d.listed, -- (a trip in its listed order's, N.keepOrder)
    avoidJumps = d.avoidJumps, -- (its leg's jumps avoided: "spell" or "all", N.AvoidLegJumps)
    avoidSwim = d.avoidSwim, -- (its leg's swimming avoided, N.AvoidLegSwim)
    snapped = d.snapped, snapFrom = d.snapFrom, -- (on walkable ground, and where it was made when moved: StopSnap.lua)
    byCode = d.byCode, -- (set by AzerothGPS or another addon, not the player: N.ByCode; a guide waits behind it)
    apiOwner = d.apiOwner } -- (set by an addon's RouteToStops with an owner: its owner, RouteApi.lua's RA.RouteOwner)
end

-- The stops are saved per character, so /reload and relogging keep the route.
-- (not while the tutorial's spell-jump demo has the route, N.demoRoute: its example trip is never saved, the player's
-- own stays in the saved variables as it was and comes back with N.Restore when the demo ends; Tutorial.lua)
N.demoRoute = nil
local function Save()
  if N.demoRoute then return end
  local cdb = ns.CharDB and ns.db and ns.CharDB()
  if not cdb then return end
  local list = {}
  -- (a small loop's too in the game, made ready in the background as a big one's, N.LoopPrepLater)
  if N.loop and (#N.stops > N.LOOP_BACKGROUND_MIN or N.LoopPrepLater()) then
    -- (a zone's farming loop, hundreds of nodes: the stops themselves, not copies (N.PrepareLoopStops made the next few
    -- ready); saved on every node reached, 1,000+ copies were ~4 ms each time)
    for i, d in ipairs(N.stops) do list[i] = d end
  else
    for i, d in ipairs(N.stops) do list[i] = Copy(d) end
  end
  cdb.stops = #list > 0 and list or nil
  cdb.loop = (N.loop and #list > 1) or nil
  cdb.keepOrder = (N.keepOrder and #list > 0) or nil
  cdb.paused = (#list > 0 and N.paused) or nil -- (routing paused: kept over a /reload, N.SetPaused)
  cdb.questWay = nil -- (1.3.14's first one-shot Quest Route ways, a route's own: the saved options now)
  cdb.dest = nil -- older single-destination save
  -- (the zones too high the player said yes to for this route: not asked again after a /reload)
  local ok = {}
  for z in pairs(N.redOk or {}) do ok[#ok + 1] = z end
  cdb.redOk = (#list > 0 and #ok > 0) and ok or nil
  -- (and the "risk it?" answers for its stops: asked once for the route, a /reload too; asked 2026-11-16, "On a single
  -- route this should only be asked once and remembered while that route is active")
  local risk = {}
  for k, v in pairs(N.riskOk or {}) do risk[k] = v end
  cdb.riskOk = (#list > 0 and next(risk)) and risk or nil
  N.SaveQuestChoices(cdb) -- (the quests kept or left out: with or without a route, N.questDropped)
  local skip = {}
  for node in pairs(N.skipLearn or {}) do skip[#skip + 1] = node end
  cdb.skipLearn = (#list > 0 and #skip > 0) and skip or nil
  local rides = {}
  for key in pairs(N.skipRides or {}) do rides[#rides + 1] = key end
  cdb.skipRides = (#list > 0 and #rides > 0) and rides or nil
  cdb.noSwim = (#list > 0 and N.noSwim) or nil -- (a swim removed from this trip: N.SkipSwim)
  cdb.swimBans = (#list > 0 and N.noSwim and N.swimBans and #N.swimBans > 0) and N.swimBans or nil -- (its water)
  -- (the jumps avoided on this trip, N.AvoidJump, and the fall spell picked for it, N.PickFallSpell)
  local bans = {}
  for _, b in ipairs(N.jumpBans or {}) do
    if not b.auto then bans[#bans + 1] = b end -- (the trip planner's own, N.CheckSpellJumps: worked out again)
  end
  cdb.jumpBans = (#list > 0 and #bans > 0) and bans or nil
  cdb.fallPick = (#list > 0 and N.fallPick) or nil
  -- (the other faction's towns said in chat for this trip, N.CheckHostileRoute: not said again after a /reload)
  local towns = {}
  for name in pairs(N.hostileSaid or {}) do towns[#towns + 1] = name end
  cdb.hostileSaid = (#list > 0 and #towns > 0) and towns or nil
end
N.SaveStops = Save

local function Changed()
  if N.loop and N.PrepareLoopStops then N.PrepareLoopStops() end -- (a big loop's next few stops made ready)
  N.dest = N.stops[1]
  N.route, N.arrivedAt = nil, nil
  N.holding = nil -- (another trip's or stops' route: never held, N.Held)
  version = version + 1
  N.freshAt = GetTime and GetTime() or nil
  N.ResetStutter() -- (another trip: routed in full again; its later stretches are new)
  Save()
  if ns.NoGo and ns.db and ns.db.noGo and ns.db.noGo[1] then ns.NoGo.Sync() end -- (a stop in a no-go area: lifted)
  if ns.RouteApi and ns.RouteApi.StopsChanged then ns.RouteApi.StopsChanged() end -- (API 28: OnRouteChanged's listeners)
  if N.SyncLoopNodes then N.SyncLoopNodes() end -- (a farming loop's nodes: the map's herbs and ore, N.LoopNodeKeys)
  if ns.Farm then ns.Farm.Sync() end -- (its session: ended with the loop, FarmSession.lua)
end
-- A route just asked for (the stops changed FRESH_SECONDS ago or less): its background searches get the warm-up's
-- bigger slices (GPS.PumpBudget), not the 1 ms a frame of a route being kept up. At 1 ms, from Lakeshire's town hall
-- to Darkshire the walk across country (about 1.5 s of searching) took 13 s and more to land, and the long way by the
-- roads showed meanwhile (QA v116-ov-a, 2026-10-07: about 20 s in game).
-- Settled before that (N.Checking: shown with no work left for CHECK_QUIET), it's a route being kept up: the
-- recalculations as the player walks off it get the 1 ms again (issue #316: walking a long off-road leg just after
-- asking for it, the warm-up's slices ran on every frame).
N.FRESH_SECONDS = 20
local settledAt -- (the stops' version settled: N.Checking)
function N.Fresh()
  return N.freshAt ~= nil and N.dest ~= nil and settledAt ~= version and GetTime() - N.freshAt < N.FRESH_SECONDS
end

-- With world routing (new, test) on (WorldGrid.lua): the stops' first full answer still to land, the route shown (if
-- any) a stand-in while a search it depends on is still going (its `pending`: the grid's walk, the Router's own walks
-- over the land). Its searches keep the warm-up's bigger slices till then (GPS.PumpBudget), not only for FRESH_SECONDS;
-- and it's drawn faded and the directions say "Working out the route..." (N.StandIn). Kooki3z 2026-11-23: the stand-in
-- showed about a minute, a straight line through a ridge in the Wetlands, a road detour by Steamwheedle Port in
-- Tanaris, at 1 ms a frame. Once landed (a route with no pending for these stops, Apply), a reroute's searches go back
-- to 1 ms (issue #316). At most LANDING_SECONDS from the stops changing: a route that never settles isn't held for good.
-- Past that, still while one of the grid's searches is running (WorldGrid.jobCount), to LANDING_MAX_SECONDS: the
-- route-speed study, 2026-11-25: a long leg still searched at 90 s (22 s of search at a quarter of each frame) fell to
-- 1 ms a frame there, four times slower for the rest of it, just the trips that were slowest already.
N.LANDING_SECONDS = 90
N.LANDING_MAX_SECONDS = 300
local landedAt -- (the stops' version whose first full answer landed)
function N.Landing()
  local WG = ns.WorldGrid
  if not (N.dest and WG and WG.On and WG.On()) or N.paused or landedAt == version then return false end
  local age = N.freshAt and GetTime() - N.freshAt or 0
  if age < N.LANDING_SECONDS then return true end
  return age < N.LANDING_MAX_SECONDS and (WG.jobCount or 0) > 0
end
-- The route shown is a stand-in (N.Landing, and it's pending): faded on the map, no turns, "Working out the route...".
-- With world routing on, any route still pending is the line while the grid works (Router.GridWaiting): never turns
-- from it, landing or not (Kooki3z 2026-11-23: no fallback route followed).
function N.StandIn()
  local r = N.route
  if r == nil or not r.pending then return false end
  local WG = ns.WorldGrid
  return N.Landing() or (WG and WG.On and WG.On()) or false
end
-- A stand-in for good (1.4.5, Kooki3z at Highperch in Thousand Needles: "this area seems confused on routing, never
-- resolves"): the trip's route a stand-in (N.StandIn) for STAND_IN_MAX_SECONDS on end for the same stops, rerouted or
-- not, its searches still going (one to ground the grid can't reach from where the player is grinds its whole budget,
-- then the way through the guards', a minute and more at a frame's 1 ms, and again once WG.UNREACHED_SECONDS is up).
-- Then the faded line isn't drawn (GPSFrame) and the directions say "No way found yet" (N.Status); the searches go on,
-- and a route that lands is shown as ever.
N.STAND_IN_MAX_SECONDS = 120
N.standInWait = {} -- (since when the route has been a stand-in, `since`; the stops' version then, `v`. A field, not a
-- local: the file is at Lua 5.1's 200 locals)
function N.StandInGivenUp()
  local w = N.standInWait
  if not N.StandIn() then
    w.since, w.v = nil, nil
    return false
  end
  local now = GetTime()
  if w.v ~= version or not w.since or now < w.since then w.since, w.v = now, version end
  return now - w.since >= N.STAND_IN_MAX_SECONDS
end

-- A route through `stops` ({ x, y, cont, name?, icon? } each) in the given order, or in
-- the fastest order from the player's position when `fastest` is set.
-- Stops down in a city stay in the order they were placed (option, on by default): the
-- way through a city from one to the next is what the player means.
-- Whether stop `d` keeps the place it was given (option cityKeepOrder): down in a city, placed
-- by hand (the quest route button's stops are always put in the fastest order, in cities too).
function N.CityKept(d)
  local gps = ns.settings and ns.settings.gps
  if not gps or gps.cityKeepOrder == false or not ns.CityLevels then return false end
  return d.cont and ns.CityLevels[d.cont] and not d.questRoute and true or false
end

-- The stops aren't reordered at all: every one down in a city, in the order placed. With some
-- outside the city, the fastest order, the city's still in their order among themselves
-- (N.OrderStops): how you go round a city is up to you, not where the rest of the trip goes.
function N.KeepCityOrder()
  if #N.stops == 0 then return false end
  for _, d in ipairs(N.stops) do
    if not N.CityKept(d) then return false end
  end
  return true
end

-- In a dungeon or raid with the dungeon route on (option `dungeonRoute`) and its boss route
-- set: other routes wait (the quest route, stops added on the map, shared routes) until it's
-- done or turned off. `force`: the boss route itself.
function N.DungeonLocked()
  local gps = ns.settings and ns.settings.gps
  if not gps or gps.dungeonRoute == false then return false end
  local lvl = N.CurrentInstance and N.CurrentInstance()
  if not lvl then return false end
  for _, d in ipairs(N.stops) do
    if d.boss and d.cont == lvl then return true end
  end
  return false
end

local lockSaidAt = -100
function N.SayLocked()
  local now = GetTime and GetTime() or 0
  if now - lockSaidAt < 5 then return end
  lockSaidAt = now
  ns.Print(L["In a dungeon the dungeon route is on: other routes wait until its bosses are down. Turn it off in the map menu (Dungeon route) or with /agps dungeonroute."])
end

local function Locked(force)
  if force or not N.DungeonLocked() then return false end
  N.SayLocked()
  return true
end

-- Stops in zones too high for the player (red on the map; option avoidHighZones): { { zone
-- name, lowest level, highest }, ... } (each zone once), or nil. Not the zone the player is in.
function N.RedStops(list)
  local R = ns.Router
  local red = R and R.RedZones and R.RedZones()
  if not red then return nil end
  local px, py, pc = Geo.PlayerWorld()
  local here = px and R.ZoneAt(Geo.Base(pc), px, py)
  local out, seen = {}, {}
  for _, d in ipairs(list) do
    local z = d.x and R.ZoneAt(Geo.Base(d.cont), d.x, d.y)
    if z and red[z] and z ~= here and not seen[z] then
      seen[z] = true
      local lo, hi = R.ZoneLevels(z)
      local m = ns.Maps and ns.Maps[z]
      out[#out + 1] = { m and m.name or "?", lo, hi, z = z }
    end
  end
  return out[1] and out or nil
end

-- A route to stops in a zone too high for the player: asked first (GPSFrame's popup), and
-- `again` (setting them, confirmed) run on yes. True while asking.
local function AskRed(list, again)
  -- (the trip's zones too high already said yes to, or all of them: not asked again, N.redOk)
  if N.redOk.all then return false end
  local zones = {}
  for _, z in ipairs(N.RedStops(list) or {}) do
    if not N.redOk[z.z] then zones[#zones + 1] = z end
  end
  if not zones[1] or not (ns.GPS and ns.GPS.ConfirmRedZone) then return false end
  return ns.GPS.ConfirmRedZone(zones, list, function()
    for _, z in ipairs(zones) do N.redOk[z.z] = true end -- (asked: not again for passing through)
    -- (nor about the other zones too high the route walks through on its way: one popup a trip, asked 2026-11-14:
    -- "when routing through multiple higher level zones, just ask in 1 popup")
    N.redOk.all = true
    again()
  end)
end

-- A route walking through a zone too high for the player (the way round there isn't, for
-- their faction): asked once per zone per route, like a stop in one. Rides (boats, flights)
-- over one don't count, nor the zones the route starts and ends in.
N.RED_ROUTE_YD = 60 -- walked this far in one: asked
-- Asked once a trip (asked 2026-11-18, a trip of many stops asking at each one: "they should only be asked once in a
-- multi stop route"): Yes to "Keep this route?" is `all`, every zone too high on the rest of the trip's legs, and No in
-- a trip of several stops is `no`, the trip kept (the planner goes round them wherever there's a way, as always) and
-- not asked again. Saved with the stops (a /reload); a new trip (N.SameTrip) starts with none.
N.redOk = {} -- zones the player said yes to, for this route (and `all`, `no`)
function N.RedOnRoute(r, px, py, cont)
  local R = ns.Router
  local red = R and R.RedZones and R.RedZones()
  if not (red and r and r.parts) or N.redOk.all or N.redOk.no then return nil end
  local exempt = { [R.ZoneAt(Geo.Base(cont), px, py)] = true }
  for _, d in ipairs(N.stops) do exempt[R.ZoneAt(Geo.Base(d.cont), d.x, d.y)] = true end
  local yards = {}
  for _, part in ipairs(r.parts) do
    local c, pts = Geo.Base(part.cont), part.pts
    -- (a walk inside one of the player's own towns, Theramore's dock to its flight master: not asked about, N.InOwnTown)
    local lg = part.leg
    if lg and not lg.ride and lg.x1 and N.InOwnTown(lg.cont, lg.x1, lg.y1, lg.x2, lg.y2) then pts = {} end
    for i = 1, #pts - 3, 2 do
      if part.kinds[(i + 1) / 2] ~= N.KIND_TRANSPORT then
        for z, yd in pairs(R.ZoneYards(c, pts[i], pts[i + 1], pts[i + 2], pts[i + 3])) do
          if red[z] and not exempt[z] and not N.redOk[z] then yards[z] = (yards[z] or 0) + yd end
        end
      end
    end
  end
  local out = {}
  for z, yd in pairs(yards) do
    if yd >= N.RED_ROUTE_YD then
      local lo, hi = R.ZoneLevels(z)
      local m = ns.Maps and ns.Maps[z]
      out[#out + 1] = { m and m.name or "?", lo, hi, z = z, yards = yd }
    end
  end
  table.sort(out, function(a, b) return a.yards > b.yards end)
  return out[1] and out or nil
end

-- The other faction's territory on the route: their guards' reach (Data/Hostile.lua, Router.HostileAt). Asked
-- 2026-11-14, a Horde player's route through Dun Algaz past the Alliance's guards: "If we have to force a player
-- through opposing faction area we should warn them and that part of the route should be red ... Also if they have
-- that setting turned off for avoiding it should still show red for that area." So by the player's own faction
-- (N.Faction), whether "Avoid the other faction's towns" is on or off (Router.HostileSide is nil when it's off), and
-- on the walks only (a flight or a boat over them isn't in their reach; kinds as Router's: road, off the road, a drop).
N.HOSTILE_COLOR = { 1, 0.15, 0.15 }
N.HOSTILE_WALK_KINDS = { [0] = true, [1] = true, [4] = true }
N.HOSTILE_WARN_YD = 20 -- walked this far past one town's guards: in the warning
N.HOSTILE_NAME_YD = 800 -- a town's name: the nearest town or place label this near its guards, else the zone's
local hostileSpans = setmetatable({}, { __mode = "k" }) -- [part] = { side = , [i] = spans or false }
-- [a first part trimmed as followed] = { the whole part, its pieces before the trimmed one's first } (N.Follow's)
N.trimmedOf = setmetatable({}, { __mode = "k" })
-- The stretches of route part `part`'s piece i (its points i and i + 1) within their reach: { t1, t2, t1, t2, ... }
-- (0 to 1 along the piece), or false. Sampled every Router.HOSTILE_STEP yards, as the router weighs them; each piece
-- worked out once, when it's first drawn.
-- (the side once a redraw, N.DrawSide: N.EnemySide asks the player's level and the elite settings and makes its key each
-- call, and a long route's redraw asked it for every piece near the view, again for each piece's own (EachRoutePiece)
-- and for a trimmed part's whole part: about 0.7 ms of a 7 ms redraw on the slow client's clock, 1.4.12)
function N.HostileSpans(part, i)
  local side, R = N.SideNow(), ns.Router
  if not (side and part and part.pts and R and R.HostileAt and ns.Hostile and ns.Hostile[part.cont]) then return false end
  local memo = hostileSpans[part]
  if not memo or memo.side ~= side then
    memo = { side = side }
    hostileSpans[part] = memo
  end
  local v = memo[i]
  if v ~= nil then return v end
  -- (the first part as followed: a new trimmed copy every TRIM_MOVED_YD walked, its pieces after the first the whole
  -- part's own, read from there, so they're sampled once a route, not again each step; issue #1048: every redraw of the
  -- map and the minimap sampled the guards along each piece near the player again, most of the minimap route's cost)
  local tr = N.trimmedOf[part]
  if tr and i > 1 then
    v = N.HostileSpans(tr[1], i + tr[2])
    memo[i] = v
    return v
  end
  v = false
  local pts, k = part.pts, part.kinds and part.kinds[i]
  local x1, y1, x2, y2 = pts[2 * i - 1], pts[2 * i], pts[2 * i + 1], pts[2 * i + 2]
  if x2 and N.HOSTILE_WALK_KINDS[k or 0] then
    local n = math.max(1, math.ceil(math.sqrt((x2 - x1) ^ 2 + (y2 - y1) ^ 2) / R.HOSTILE_STEP))
    for s = 0, n - 1 do
      local t = (s + 0.5) / n
      if R.HostileAt(part.cont, x1 + (x2 - x1) * t, y1 + (y2 - y1) * t, side) then
        v = v or {}
        local m = #v
        if m > 0 and v[m] == s / n then v[m] = (s + 1) / n else v[m + 1], v[m + 2] = s / n, (s + 1) / n end
      end
    end
  end
  memo[i] = v
  return v
end
-- The route's drawing (the map's, the minimap's) works the side out once for all its pieces: N.DrawSide(true) before
-- them, N.DrawSide() after. Kept only for the frame it was set in (GetTime): a redraw that failed half-way leaves
-- nothing stale for later frames.
function N.DrawSide(on)
  if on then
    N.drawSide, N.drawSideAt = N.EnemySide and N.EnemySide() or false, GetTime()
  else
    N.drawSide, N.drawSideAt = nil, nil
  end
end
function N.SideNow()
  local s = N.drawSide
  if s ~= nil and N.drawSideAt == GetTime() then return s or nil end
  return N.EnemySide and N.EnemySide()
end
-- Pieces of a route piece for drawing it: fn(t1, t2, hostile) for each stretch from 0 to 1, in order (`spans` as
-- N.HostileSpans').
function N.EachHostilePiece(spans, fn)
  local t = 0
  for j = 1, #spans - 1, 2 do
    if spans[j] > t then fn(t, spans[j], false) end
    fn(spans[j], spans[j + 1], true)
    t = spans[j + 1]
  end
  if t < 1 then fn(t, 1, false) end
end

-- Swims on the route (asked for 1.3.10): the walks' stretches off the roads over water to swim (Passability.WaterSpans,
-- the terrain grid's water; the deep sea far out is closed). Drawn as a wavy line on both maps and the minimap, timed
-- at the game's swim speed (N.TripSecs), and removable from the trip (right-click: N.SkipSwim). Shorter than
-- SWIM_MIN_YD on a piece: a stream waded, not counted.
N.SWIM_MIN_YD = 10
N.SWIM_SPEED = 4.72 -- yd/s, the game's base swim speed (GetUnitSpeed's fourth value once seen: N.SwimSpeed)
local swimSpans = setmetatable({}, { __mode = "k" }) -- [part] = { [i] = spans or false }
N.trimSwims = true -- (a trimmed part's pieces read from the whole part's; false: its own, as before 1.4.12)
-- The stretches of route part `part`'s piece i that are swum: { t1, t2, ... } (0 to 1 along the piece), or false.
function N.SwimSpans(part, i)
  local P, R = ns.Passability, ns.Router
  if not (part and part.pts and P and P.WaterSpans and R) then return false end
  -- (the first part as followed, a new trimmed copy every TRIM_MOVED_YD walked: its pieces after the first the whole
  -- part's, read from there (as N.HostileSpans'), not sampled again each trim, nor a swims job started for each copy;
  -- the pieces near the player looked at again a few times a second walking, 0.4 ms of a redraw on the slow client's
  -- clock, 1.4.12)
  local tr = N.trimmedOf[part]
  if tr and i > 1 and N.trimSwims then return N.SwimSpans(tr[1], i + tr[2]) end
  local memo = swimSpans[part]
  if not memo then
    memo = {}
    swimSpans[part] = memo
  end
  local v = memo[i]
  if v ~= nil then return v end
  v = false
  local pts, k = part.pts, part.kinds and part.kinds[i]
  local x1, y1, x2, y2 = pts[2 * i - 1], pts[2 * i], pts[2 * i + 1], pts[2 * i + 2]
  -- (a city grid's swim across a capital's water, CityGrid.SwimPiece (1.4.4): all of the piece, however short)
  local CG = ns.CityGrid
  -- (world routing's straight line while it works the walk out, a direction only (`unknown`, Router.GridWaiting): no
  -- swims. The terrain's water cells under a town's walkways read it as one: Booty Bay's stand-in from the auction
  -- house to the inn was drawn as a wavy swim over the roofs and timed as 31 yd swum, Kooki3z 2026-12-10, 1.4.11)
  if part.unknown then
    x2 = nil
  end
  if x2 and k == R.KIND_OFFROAD and CG and CG.SwimPiece and CG.SwimPiece(part.cont, x1, y1, x2, y2) then
    v = { 0, 1 }
  elseif x2 and k == R.KIND_OFFROAD then
    local wet = N.GridWaterSpans(part, i) -- (a grid piece: its grid's own water; else the terrain's cells)
    -- (its world grid tiles not decoded yet, in the frame: none for now, nothing kept; asked again once they're in)
    if wet == N.SWIM_WAIT then
      N.swimWaits = N.swimWaits + 1
      return false
    end
    if wet == nil then wet = P.WaterSpans(part.cont, x1, y1, x2, y2) end
    -- (from a capital's water, its own cells (CityGrid.InWater: a canal the terrain's 8-yd cells don't see): the swim
    -- out of it, CityGrid.WayOut, 1.4.3. Only the way out's own pieces, N.WayOutPieces: a bridge over the canal is over
    -- its water too, 2D, and was drawn and said as a swim, every bridge in Stormwind, Kooki3z 2026-11-29)
    if not wet and i <= N.WayOutPieces(part) then wet = N.CapitalWaterSpans(part.cont, x1, y1, x2, y2) end
    if wet then
      local len = math.sqrt((x2 - x1) ^ 2 + (y2 - y1) ^ 2)
      for j = 1, #wet - 1, 2 do
        if (wet[j + 1] - wet[j]) * len >= N.SWIM_MIN_YD then
          v = v or {}
          v[#v + 1], v[#v + 2] = wet[j], wet[j + 1]
        end
      end
    end
  end
  memo[i] = v
  return v
end
-- How many pieces from route part `part`'s start are a way out of a capital's water (CityGrid.WayOut): the part
-- starting at a spot off the city grid's floors (CityGrid.OffGridSpot, as CityGrid.Leg asks it) in its water, then
-- each piece starting in the water (the way out's swim, string-pulled over the water, CityGrid.PullSwim; its last
-- piece ends on the grid's floor). 0: none, every walk on the streets and over the bridges.
-- (kept with the part's swims, swimSpans[part].wayOut: the file's main chunk is at Lua's 200 locals)
function N.WayOutPieces(part)
  local memo = swimSpans[part]
  if not memo then
    memo = {}
    swimSpans[part] = memo
  end
  local n = memo.wayOut
  if n then return n end
  n = 0
  local CG, pts = ns.CityGrid, part.pts
  if CG and CG.InWater and CG.OffGridSpot and pts and pts[3]
      and CG.InWater(part.cont, pts[1], pts[2]) and CG.OffGridSpot(part.cont, pts[1], pts[2], N.Swimming()) then
    for k = 1, #pts / 2 - 1 do
      if not CG.InWater(part.cont, pts[2 * k - 1], pts[2 * k]) then break end
      n = k
    end
  end
  memo.wayOut = n
  return n
end
-- A piece's stretches in a capital's water (Data/Capitals.lua's `<city>_water`), sampled each GRID_SWIM_STEP yards:
-- { t1, t2, ... } or false. Looked at only for a piece starting in it (a way out of a canal, CityGrid.WayOut).
function N.CapitalWaterSpans(cont, x1, y1, x2, y2)
  local CG = ns.CityGrid
  if not (CG and CG.InWater and CG.InWater(cont, x1, y1)) then return false end
  local len = math.sqrt((x2 - x1) ^ 2 + (y2 - y1) ^ 2)
  local n = math.max(1, math.floor(len / N.GRID_SWIM_STEP + 0.5))
  local out, from
  for s = 0, n - 1 do
    local t = (s + 0.5) / n
    local wet = CG.InWater(cont, x1 + (x2 - x1) * t, y1 + (y2 - y1) * t)
    if wet and not from then from = s / n end
    if not wet and from then
      out = out or {}
      out[#out + 1], out[#out + 2] = from, s / n
      from = nil
    end
  end
  if from then
    out = out or {}
    out[#out + 1], out[#out + 2] = from, 1
  end
  return out or false
end
-- A world-grid piece's swims (part.fz: its floors, the grid's): where the grid's surface at its height is water
-- (WorldGrid's F_SWIM), sampled every GRID_SWIM_STEP yards: { t1, t2, ... } or false; nil when not a grid piece. The
-- terrain's water cells (8.3 yd, Passability.WaterSpans) read a wade along a river's shallow edge as a swim, the ground
-- 0.3 yd under the water the grid walks: "Swim 328 yd" drawn down the Southfury from its bridge (item 78c, Kooki3z).
N.GRID_SWIM_STEP = 2
N.GRID_SWIM_NEAR_Z = 3
-- (1.4.5) In the frame (no background job running) its world grid tiles are read only once decoded: a tile decoded
-- there (WorldGrid's Tile) was tens of ms on the slow client's clock, and with the decoded tiles' cache at
-- WG.TILE_CACHE_MB a long route's first tiles are often dropped by the time it's put together in the frame (SetSwim)
-- or first drawn. Not decoded: N.SWIM_WAIT, the tiles decoded by a background job each (N.WantSwimTiles); SwimSpans
-- answers no swim and keeps nothing, nor do the swims' sums built on it while any waited (N.swimWaits), and once a tile
-- is in, the route's swims are summed again, its directions worked out again and the map redrawn (N.SwimTilesIn).
N.SWIM_WAIT = "wait"
N.SWIM_FRAME_MS = 2 -- (a frame's own look at the grid's water, N.GridWaterSpans; past it, in a job)
N.swimFrameMs = 0
N.swimWaits = 0
N.swimLooks = 0 -- (the grid's water looked at, in a job: the slice's clock looked at every 4, N.GridWaterSpans)
-- Whether this runs in a background job (a coroutine of the Router's), not in the frame. (Lua 5.1: nil on the main
-- thread; 5.2 and later: the main thread and true)
function N.InJob()
  local co, main = coroutine.running()
  return co ~= nil and not main
end
-- The world grid's tiles round the piece (x1, y1)-(x2, y2) (out to SurfacesAt's NEAR_CELLS) not decoded yet: each asked
-- of a background job (keyed by the tile: one asked once). True when none is missing (with the tests' SYNC_WALKS the
-- jobs run at once).
function N.WantSwimTiles(c, x1, y1, x2, y2)
  local WG, R = ns.WorldGrid, ns.Router
  if not (WG and WG.CellKey and WG.Tile) then return true end
  local cell, per = c.cell, c.per
  local r = (WG.NEAR_CELLS or 3) * cell
  local gx0, gx1 = math.floor((math.min(x1, x2) - r) / cell), math.floor((math.max(x1, x2) + r) / cell)
  local gy0, gy1 = math.floor((math.min(y1, y2) - r) / cell), math.floor((math.max(y1, y2) + r) / cell)
  local missing = false
  local gx = gx0
  while true do
    local gy = gy0
    while true do
      local key = WG.CellKey(c, gx, gy)
      if key and not c.tiles[key] and not c.none[key] then
        if not (R and R.Background) then return true end -- (no jobs: read as before)
        -- (with SYNC_WALKS decoded at once, here: nothing waited, nothing to refresh)
        R.Background("swimtiles:" .. tostring(c.cont) .. ":" .. key, function()
          WG.Tile(c, key)
          return true
        end, not R.SYNC_WALKS and N.SwimTilesIn or nil)
        if not c.tiles[key] and not c.none[key] then missing = true end
      end
      if gy >= gy1 then break end
      gy = math.min(gy + per, gy1)
    end
    if gx >= gx1 then break end
    gx = math.min(gx + per, gx1)
  end
  return not missing
end
-- A tile asked for by the swims is in: the route's swims summed again (its stretches' sums kept only when none waited),
-- its directions worked out again, the map redrawn.
N.swimTilesIn = 0
function N.SwimTilesIn()
  N.swimTilesIn = N.swimTilesIn + 1
  local routes = { N.route }
  if N.KeptRoute and N.KeptRoute() ~= N.route then routes[#routes + 1] = N.KeptRoute() end
  for _, r in ipairs(routes) do
    if r and r.stretches then
      N.SetSwim(r)
      if r.base then r.base.swimYards, r.base.totalSwim = r.swimYards, r.totalSwim end
    end
  end
  local T = ns.Turns
  if T and T.Forget then T.Forget() end
  local G = ns.GPS
  if G and G.Redraw then G.Redraw() end
end
function N.GridWaterSpans(part, i)
  local WG = ns.WorldGrid
  local fz = part.fz
  if not (fz and fz[i] and fz[i + 1] and WG and WG.On and WG.On() and WG.Cont and WG.SurfacesAt) then return nil end
  local c = WG.Cont(part.cont)
  if not c then return nil end
  local pts = part.pts
  local x1, y1, x2, y2 = pts[2 * i - 1], pts[2 * i], pts[2 * i + 1], pts[2 * i + 2]
  if not N.InJob() and not N.WantSwimTiles(c, x1, y1, x2, y2) then return N.SWIM_WAIT end
  -- (in the frame, its tiles in: looked at here up to SWIM_FRAME_MS of the frame, the rest in a job of the part's own
  -- (every piece of it), the map redrawn after (N.SwimTilesIn). A new route's first draw looked at all of its pieces'
  -- at once: 20 ms of a 65 ms frame in Stormwind on the slow client's clock, 1.4.6)
  local R0 = ns.Router
  local inFrame = not N.InJob() and R0 and R0.Background and not R0.SYNC_WALKS and debugprofilestop
  local function Later()
    R0.Background("swimspans:" .. tostring(part), function()
      for j = 1, #part.pts / 2 - 1 do N.SwimSpans(part, j) end
      return true
    end, N.SwimTilesIn)
    return N.SWIM_WAIT
  end
  if inFrame then
    local now = GetTime()
    if N.swimFrameAt ~= now then N.swimFrameAt, N.swimFrameMs = now, 0 end
    if N.swimFrameMs >= N.SWIM_FRAME_MS then return Later() end
    inFrame = debugprofilestop()
  end
  local len = math.sqrt((x2 - x1) ^ 2 + (y2 - y1) ^ 2)
  local n = math.max(1, math.floor(len / N.GRID_SWIM_STEP + 0.5))
  local out, from
  local R = ns.Router
  for s = 0, n - 1 do
    -- (in a background job, a look at the slice's clock: a long straight piece is hundreds of samples; on the slow
    -- client a route's swims were 45-80 ms in one slice. Item 108)
    -- (counted across pieces, N.swimLooks: a city grid route's pieces are a few yards each, under 32 samples, and the
    -- count started again on each never reached a look. A new route's swims job then ran 70-95 ms in one slice walking
    -- in Orgrimmar, item 281)
    N.swimLooks = N.swimLooks + 1
    if N.swimLooks % 4 == 0 and R and R.SliceOver and R.SliceOver() then coroutine.yield() end
    -- (in the frame, the frame's share used up partway along a long piece: the rest of it, the whole part, in the job
    -- (as past SWIM_FRAME_MS above), nothing kept. A piece off a boat's dock across open water is hundreds of samples:
    -- 25-35 ms of the frame stepping off the boat on the slow client's clock, the 1.4.12 perf sweep)
    if inFrame and s % 4 == 3 and N.swimFrameMs + debugprofilestop() - inFrame >= N.SWIM_FRAME_MS then
      N.swimFrameMs = N.swimFrameMs + debugprofilestop() - inFrame
      return Later()
    end
    local t = (s + 0.5) / n
    local z = fz[i] + (fz[i + 1] - fz[i]) * t
    -- (the nearest surface alone, nothing made: WorldGrid's NearestSurface, as SurfacesAt's first)
    local sz, sf = WG.NearestSurface(c, x1 + (x2 - x1) * t, y1 + (y2 - y1) * t, z)
    local wet = sz and math.abs(sz - z) <= N.GRID_SWIM_NEAR_Z and sf % 2 == 1 or false
    if wet and not from then from = s / n end
    if not wet and from then
      out = out or {}
      out[#out + 1], out[#out + 2] = from, s / n
      from = nil
    end
  end
  if from then
    out = out or {}
    out[#out + 1], out[#out + 2] = from, 1
  end
  if inFrame then N.swimFrameMs = N.swimFrameMs + debugprofilestop() - inFrame end
  return out or false
end
-- Pieces of a route piece for drawing it: fn(t1, t2, hostile, swim) for each stretch from 0 to 1, in order: the other
-- faction's guards' reach (N.HostileSpans) and the swims (N.SwimSpans) cut it alike.
local function InSpans(list, t)
  if not list then return false end
  for j = 1, #list - 1, 2 do
    if t >= list[j] and t <= list[j + 1] then return true end
  end
  return false
end
function N.EachRoutePiece(part, i, fn)
  local h = N.HostileSpans(part, i)
  local w = N.SwimSpans(part, i)
  if not h and not w then return fn(0, 1, false, false) end
  local cuts, seen = { 0, 1 }, { [0] = true, [1] = true }
  for _, list in ipairs({ h or {}, w or {} }) do
    for _, t in ipairs(list) do
      if not seen[t] then cuts[#cuts + 1], seen[t] = t, true end
    end
  end
  table.sort(cuts)
  for k = 1, #cuts - 1 do
    local a, b = cuts[k], cuts[k + 1]
    if b > a then
      local m = (a + b) / 2
      fn(a, b, InSpans(h, m), InSpans(w, m))
    end
  end
end
-- The yards swum along `part`: all of it, or before its piece i at t along it (from its start).
local swimAlong = setmetatable({}, { __mode = "k" }) -- [part] = { cumulative yards swum before each piece }
local function SwimCum(part)
  local cum = swimAlong[part]
  if cum then return cum end
  cum = { 0 }
  local pts = part.pts or {}
  local R = ns.Router
  local waits = N.swimWaits
  for i = 1, #pts / 2 - 1 do
    if R and R.Breathe then R.Breathe(i, 50) end -- (in a background job: a pause along a long walk)
    local w, yd = N.SwimSpans(part, i), 0
    if w then
      local len = math.sqrt((pts[2 * i + 1] - pts[2 * i - 1]) ^ 2 + (pts[2 * i + 2] - pts[2 * i]) ^ 2)
      for j = 1, #w - 1, 2 do yd = yd + (w[j + 1] - w[j]) * len end
    end
    cum[i + 1] = cum[i] + yd
  end
  if N.swimWaits == waits then swimAlong[part] = cum end -- (a piece's tiles still being decoded: summed again later)
  return cum
end
function N.SwimYards(part, i, t)
  if not (part and part.pts) then return 0 end
  local cum = SwimCum(part)
  if not i then return cum[#cum] end
  local before = cum[i] or cum[#cum]
  local w = t and t > 0 and cum[i] and N.SwimSpans(part, i)
  if w then
    local pts = part.pts
    local len = math.sqrt((pts[2 * i + 1] - pts[2 * i - 1]) ^ 2 + (pts[2 * i + 2] - pts[2 * i]) ^ 2)
    for j = 1, #w - 1, 2 do
      if t > w[j] then before = before + (math.min(t, w[j + 1]) - w[j]) * len end
    end
  end
  return before
end
-- The yards swum on a stretch's walks (its parts; a ride's has no piece off the roads).
function N.StretchSwim(st)
  if not st then return 0 end
  if st.swimYd then return st.swimYd end
  local yd, waits = 0, N.swimWaits
  for _, p in ipairs(st.parts or {}) do yd = yd + N.SwimYards(p) end
  if N.swimWaits == waits then st.swimYd = yd end
  return yd
end
-- The route's swims: r.swimYards to the next stop, r.totalSwim to the last one planned (from its stretches).
local function SetSwim(r)
  local yd, total = 0, 0
  for i, st in pairs(r.stretches or {}) do
    if type(i) == "number" and st then
      local s = N.StretchSwim(st)
      if i == 1 then yd = s end
      total = total + s
    end
  end
  r.swimYards, r.totalSwim = yd, total
end
N.SetSwim = SetSwim

-- A walk's steps split by what's done along it (asked for 1.3.10: "Walk 2.6k yd" over a coast's swims read as one walk):
-- "Walk 800 yd", "Swim 1.2k yd", "Walk 600 yd", each timed at its own speed. A piece under SWIM_STEP_MIN_YD is folded
-- into its neighbors (a bit of land between two swims: one swim; a puddle on a walk: the walk), the smallest first, so
-- the list doesn't flicker into many steps. Never folded: the walk to a jump into the water (Router.WaterDrop), the
-- player up on a bridge or a cliff over it (1.4.11: on Thousand Needles' rope bridge the 33 yd across it to the jump
-- was folded into the swim below, the steps' first "Swim 157 yd" while standing 47 yd over the water).
N.SWIM_STEP_MIN_YD = 40
local swimRuns = setmetatable({}, { __mode = "k" }) -- [part] = { runs, length, jumps }
-- Route part `part`'s swims as yards along it: { s0, s1, ... } (swims across a corner joined), its length, and where
-- its jumps into the water start, in yards along it: { s, ... }.
function N.SwimRuns(part)
  local v = swimRuns[part]
  if v then return v[1], v[2], v[3] end
  local runs, acc, pts, jumps = {}, 0, part and part.pts or {}, {}
  local waits = N.swimWaits
  local R, kinds = ns.Router, part and part.kinds
  for i = 1, #pts / 2 - 1 do
    local len = math.sqrt((pts[2 * i + 1] - pts[2 * i - 1]) ^ 2 + (pts[2 * i + 2] - pts[2 * i]) ^ 2)
    if kinds and R and R.WaterDrop and kinds[i] == R.KIND_DROP and R.WaterDrop(pts, kinds, i) then
      jumps[#jumps + 1] = acc
    end
    local w = N.SwimSpans(part, i)
    for j = 1, w and #w - 1 or 0, 2 do
      local s0, s1 = acc + w[j] * len, acc + w[j + 1] * len
      if #runs > 0 and s0 - runs[#runs] < 0.01 then runs[#runs] = s1 else runs[#runs + 1], runs[#runs + 2] = s0, s1 end
    end
    acc = acc + len
  end
  if N.swimWaits == waits then swimRuns[part] = { runs, acc, jumps } end
  return runs, acc, jumps
end
-- The stretch from `a` to `b` yards along a walk with swims `runs` (N.SwimRuns) as pieces, in order:
-- { s0, s1, swim = true or false, sw = yards swum in it }, folded (SWIM_STEP_MIN_YD); a walk with one of `jumps` (yards
-- along, N.SwimRuns') in it kept.
function N.SwimPieces(runs, a, b, jumps)
  local pieces = {}
  local function add(s0, s1, swim)
    if s1 <= s0 then return end
    local last = pieces[#pieces]
    if last and last.swim == swim then
      last.s1, last.sw = s1, last.sw + (swim and s1 - s0 or 0)
    else
      pieces[#pieces + 1] = { s0 = s0, s1 = s1, swim = swim, sw = swim and s1 - s0 or 0 }
    end
  end
  local t = a
  for j = 1, #runs - 1, 2 do
    local s0, s1 = math.max(runs[j], t), math.min(runs[j + 1], b)
    if s1 > s0 then
      add(t, s0, false)
      add(s0, s1, true)
      t = s1
    end
  end
  add(t, b, false)
  for _, s in ipairs(jumps or {}) do
    for _, p in ipairs(pieces) do
      if not p.swim and s >= p.s0 - 0.5 and s <= p.s1 + 0.5 then p.keep = true end
    end
  end
  while #pieces > 1 do
    local k, least
    for j, p in ipairs(pieces) do
      local yd = p.s1 - p.s0
      if yd < N.SWIM_STEP_MIN_YD and not p.keep and (not least or yd < least) then k, least = j, yd end
    end
    if not k then break end
    local p, prev, nxt = pieces[k], pieces[k - 1], pieces[k + 1]
    if prev and nxt then -- (between two of the other kind: the three one)
      prev.s1, prev.sw, prev.keep = nxt.s1, prev.sw + p.sw + nxt.sw, prev.keep or nxt.keep
      table.remove(pieces, k + 1)
    elseif prev then
      prev.s1, prev.sw = p.s1, prev.sw + p.sw
    else
      nxt.s0, nxt.sw = p.s0, nxt.sw + p.sw
    end
    table.remove(pieces, k)
  end
  return pieces
end
-- Walk leg `leg` of stretch `st` (its part: the one with that leg), `done` yards of it walked, as pieces in yards from
-- where the player is (adding up to leg.yards - done), or nil when none of it is swum.
function N.LegPieces(st, leg, done)
  local part
  for _, p in ipairs(st and st.parts or {}) do
    if p.leg == leg then part = p break end
  end
  if not part then return nil end
  local runs, len, jumps = N.SwimRuns(part)
  if #runs == 0 or len <= 0 then return nil end
  done = math.min(done or 0, len)
  local yards = math.max(0, (leg.yards or len) - done)
  local pieces = N.SwimPieces(runs, done, len, jumps)
  local any = false
  for _, p in ipairs(pieces) do
    if p.swim then any = true end
  end
  if not any then return nil end
  local k = len - done > 0 and yards / (len - done) or 0 -- (the leg's yards as the router counted them)
  for _, p in ipairs(pieces) do
    p.s0, p.s1, p.sw = (p.s0 - done) * k, (p.s1 - done) * k, p.sw * k
    p.yd = p.s1 - p.s0
  end
  return pieces
end

-- What makes water as fast as land for this character (asked for 1.3.10): water walking or levitation on, castable or
-- in the bags, or Aquatic Form (a druid swims about as fast as running in it). What the addon can read: the auras
-- (N.AuraOn), the spells known (IsPlayerSpell / IsSpellKnown) and the bags (GetItemCount). A spell with a reagent counts
-- only with the reagent in the bags (asked 2026-11-19; the client's SpellReagents: Water Walking takes a Fish Oil,
-- Levitate a Light Feather, Aquatic Form none), or when the game doesn't ask for it (1.4.10, Reagents.lua: the Legacy
-- System's skill, or the spell usable with none in the bags; its count then not said). Items: the client's on-use items
-- whose spell walks on water (ItemEffect, aura 104), the Elixir of Water Walking first; `aura`: walking on water while it's on (cast by another, a quest's).
-- { spell, item, reagent, count, name, icon, active } or nil; the auras checked at most every second, the spells and
-- bags every 10 s, and at once (at most every WATER_RECHECK s) when the bags or spells change (N.WaterChanged).
N.WATER_FAST = {
  { spell = 546, reagent = 17058, reagentName = "Fish Oil" }, -- Water Walking (shaman)
  { spell = 1706, reagent = 17056, reagentName = "Light Feather" }, -- Levitate (priest)
  { spell = 1066 },  -- Aquatic Form (druid)
  { spell = 11319, item = 8827 }, -- Elixir of Water Walking
  { spell = 1299351, item = 276274 }, -- (WoW Forever's own water walking items)
  { spell = 461120, item = 227923 },
  { spell = 1265304, item = 259890 },
  { spell = 10665, aura = true }, { spell = 27986, aura = true }, { spell = 461329, aura = true },
  { spell = 1221095, aura = true }, { spell = 1270422, aura = true }, { spell = 1310296, aura = true },
}
local function ItemNameOf(id)
  local ok, n = pcall(function()
    return (C_Item and C_Item.GetItemNameByID and C_Item.GetItemNameByID(id)) or (GetItemInfo and GetItemInfo(id))
  end)
  return ok and type(n) == "string" and n ~= "" and n or nil
end
local function ItemCountOf(id)
  local count = (C_Item and C_Item.GetItemCount) or GetItemCount
  if not count then return 0 end
  local ok, n = pcall(count, id)
  if not ok or type(n) ~= "number" or (ns.IsSecret and ns.IsSecret(n)) then return 0 end
  return n
end
-- A ghost on its corpse run (Router.GhostRun) walks on water (1.4.5): the client's Ghost aura (spell 8326, build
-- 1.60.1.71139's SpellEffect) holds no water walking aura (only the ghost's, +25% run speed and +25% swim speed), so the
-- walk on water is the server's, set with the ghost at release as the game's servers do; the client shows it through
-- IsSwimming: false on the water's top. Seen swimming as a ghost (N.DeathCheck: IsSwimming true), ghosts here swim:
-- for the rest of the session water is swum on corpse runs as before (N.ghostSwims).
N.GHOST_SPELL = 8326
N.ghostSwims = false
N.GHOST_WATER = { spell = N.GHOST_SPELL, ghost = true }
function N.GhostWalksOnWater()
  local R = ns.Router
  return R ~= nil and R.GhostRun ~= nil and R.GhostRun() and not N.ghostSwims
end
local waterHave, waterHaveAt, waterNow, waterNowAt
function N.WaterFast()
  -- (a ghost's corpse run: on the water's top, whatever the option says; N.GhostWalksOnWater)
  if N.GhostWalksOnWater() then
    local w = N.GHOST_WATER
    w.active = true
    w.name = (ns.SpellName and ns.SpellName(w.spell)) or L["Water walking"]
    w.icon = (ns.SpellIcon and ns.SpellIcon(w.spell)) or w.icon
    return w
  end
  -- (option `useWaterWalking`, Options > Routing, on; item 109: off, water is swum as without it)
  local st = ns.settings and ns.settings.gps
  if st and st.useWaterWalking == false then return nil end
  local now = GetTime()
  if waterNowAt and now - waterNowAt < 1 and now >= waterNowAt then return waterNow or nil end
  if not waterHaveAt or now - waterHaveAt >= 10 or now < waterHaveAt then
    waterHave, waterHaveAt = {}, now
    for _, w in ipairs(N.WATER_FAST) do
      local have = false
      w.count = nil
      if w.aura then
        have = false
      elseif w.item then
        local n = ItemCountOf(w.item)
        have, w.count = n > 0, n
      else
        have = N.KnownSpell(w.spell) and true or false
        if have and w.reagent then
          local n = ItemCountOf(w.reagent)
          have, w.count = n > 0, n
          if not have and ns.Reagents and ns.Reagents.Waived(w.spell, w.reagent) then have, w.count = true, nil end
        end
      end
      if have then waterHave[#waterHave + 1] = w end
    end
  end
  local best, on
  for _, w in ipairs(N.WATER_FAST) do
    if N.AuraOn(w.spell) then best, on = w, true break end
  end
  best = best or waterHave[1]
  if best then
    best.active = on or false
    local name = (best.item and ItemNameOf(best.item)) or (ns.SpellName and ns.SpellName(best.spell)) or L["Water walking"]
    -- (a spell with its reagent: how many are left, "Water Walking (Fish Oil: 5)")
    if best.reagent and best.count and not on then
      name = string.format("%s (%s: %d)", name, ItemNameOf(best.reagent) or best.reagentName, math.floor(best.count))
    end
    best.name = name
    best.icon = (ns.SpellIcon and ns.SpellIcon(best.spell)) or best.icon
  end
  waterNow, waterNowAt = best or false, now
  return best
end
function N.ForgetWaterFast() waterHaveAt, waterNowAt = nil, nil end -- (the tests: checked again at once)
-- The bags or the spells known changed (BAG_UPDATE, SPELLS_CHANGED): looked at again, at most every WATER_RECHECK s,
-- and the routes worked out again when water's speed for them changed (N.SyncSwim): a Fish Oil used up or bought.
N.WATER_RECHECK = 2
local waterCheckedAt, waterDirty = -math.huge, false
function N.WaterChanged()
  local now = GetTime()
  if now - waterCheckedAt < N.WATER_RECHECK and now >= waterCheckedAt then
    if not waterDirty and C_Timer and C_Timer.After then
      C_Timer.After(N.WATER_RECHECK, function() if waterDirty then N.WaterChanged() end end)
    end
    waterDirty = true
    return false
  end
  waterCheckedAt, waterDirty = now, false
  N.ForgetWaterFast()
  return N.SyncSwim()
end
-- Seconds for `yards` on foot (`swim` of them swum) and `ride` seconds of rides at `speed` (walking, mounted, the
-- player's now): the swum yards at the swim speed (a mount is left at the water's edge), unless water's as fast
-- as land for them (N.WaterFast).
function N.TripSecs(yards, swim, ride, speed)
  yards = yards or 0
  speed = math.max(speed or DEFAULT_RUN, 0.1)
  swim = math.max(0, math.min(swim or 0, yards))
  local secs = (yards - swim) / speed + (ride or 0)
  if swim > 0 then secs = secs + swim / ((N.WaterFast() and speed) or math.min(speed, N.SwimSpeed())) end
  return secs
end

-- Swimming left out of routes: the option off (Options > Routing, "Allow swimming"), or a swim removed from this trip
-- (N.SkipSwim); Passability weighs water dearly then (P.avoidSwim). Checked at each route worked out.
function N.SwimAllowed()
  local st = ns.settings and ns.settings.gps
  return not (st and st.allowSwim == false) and not N.noSwim
end
function N.SyncSwim()
  local P = ns.Passability
  if not (P and P.SetAvoidSwim) then return false end
  -- (a ghost walking on water swims none: "Allow swimming" off leaves its water as land, N.GhostWalksOnWater)
  local changed = P.SetAvoidSwim(not N.SwimAllowed() and not N.GhostWalksOnWater())
  -- (water as fast as land, N.WaterFast: priced as land, a hair over; swimming left out still goes round)
  if waterDirty and GetTime() - waterCheckedAt >= N.WATER_RECHECK then
    waterCheckedAt, waterDirty = GetTime(), false
    N.ForgetWaterFast()
  end
  if P.SetWaterFast and P.SetWaterFast(N.WaterFast() ~= nil) then changed = true end
  if P.SetSwimBans and P.SetSwimBans(N.ActiveSwimBans()) then changed = true end
  if not changed then return false end
  if ns.Router and ns.Router.WallsChanged then ns.Router.WallsChanged() end -- (the walks worked out again)
  N.Invalidate(true, true)
  return true
end
-- A swim right-clicked on the map, "Remove?": this trip goes round by land wherever there's a way, rerouting and after
-- a /reload (saved with the stops); a new trip swims again. Its water (the bay, the lake: Passability.SwimSection) is
-- banned for the trip, as a wall is (asked 2026-11-19: "ignored for the remainder of the time that route is active",
-- not merely dearer: weighed 10 times a yard, a swim along the coast in the same water came back), N.swimBans; each
-- swim removed adds its own. Water costs AVOID_SWIM_COST a yard elsewhere too (N.noSwim, P.avoidSwim). `cont`, `pts`:
-- the swim's points (N.SwimStretch); none, every swim on the route.
N.noSwim = nil
N.swimBans = {}
function N.ActiveSwimBans()
  local out = {}
  for _, b in ipairs(N.noSwim and N.swimBans or {}) do
    if not b.lifted then out[#out + 1] = b end
  end
  return out
end
-- The removed swim's water (N.swimBans) that (x, y) on `cont` is in (`liftedOnly`: one swum after all), or nil.
function N.InSwimBan(cont, x, y, liftedOnly)
  local P = ns.Passability
  for _, b in ipairs(N.noSwim and N.swimBans or {}) do
    if (b.lifted or not liftedOnly) and P.InSwimSection(b, cont, x, y) then return b end
  end
  return nil
end
function N.SkipSwim(cont, pts)
  local P = ns.Passability
  local list = {}
  if cont and pts then
    list[1] = { cont, pts }
  else -- (every swim on the route)
    for _, part in pairs(N.route and N.route.parts or {}) do
      for i = 1, #(part.pts or {}) / 2 - 1 do
        local sp = N.SwimSpans(part, i)
        for j = 1, sp and #sp - 1 or 0, 2 do
          local c, swim = N.SwimStretch(part, i, sp[j], sp[j + 1])
          if c then list[#list + 1] = { c, swim } end
        end
      end
    end
  end
  N.NoteAvoid({ what = "skipSwim", n = #N.swimBans, noSwim = N.noSwim, bans = N.swimBans }) -- (N.UndoAvoid)
  N.noSwim = true
  for _, e in ipairs(list) do
    local c, swim = e[1], e[2]
    local mx, my = (swim[1] + swim[#swim - 1]) / 2, (swim[2] + swim[#swim]) / 2
    -- (a swim in water banned already, lifted or the same bay's: nothing more)
    if not N.InSwimBan(c, swim[1], swim[2]) and not N.InSwimBan(c, mx, my) then
      -- (its water by the coarse grid's cells, and the swim's own line with it: a capital's canal the coarse grid
      -- hasn't as water is banned by the line alone, item 181)
      local sec = P and P.SwimSection and P.SwimSection(c, swim) or { cont = c, rows = {}, n = 0 }
      local line = {}
      for k = 1, #swim do line[k] = math.floor(swim[k] * 10 + 0.5) / 10 end
      sec.pts = line
      N.swimBans[#N.swimBans + 1] = sec
    end
  end
  N.SaveStops()
  N.SyncSwim()
end
-- The whole swim through route part `part`'s piece i from t1 to t2 (0 to 1 along it): on through the pieces before
-- and after while it's in the water. The part's continent and a flat point list, or nil.
function N.SwimStretch(part, i, t1, t2)
  local pts = part and part.pts
  if not (pts and pts[2 * i + 2]) then return nil end
  local function At(k, t)
    local x1, y1, x2, y2 = pts[2 * k - 1], pts[2 * k], pts[2 * k + 1], pts[2 * k + 2]
    return x1 + (x2 - x1) * t, y1 + (y2 - y1) * t
  end
  local ax, ay = At(i, t1)
  local out = { ax, ay }
  local k, t = i, t1
  while t <= 1e-6 and k > 1 do -- (back while the piece before ends in the water)
    local sp = N.SwimSpans(part, k - 1)
    if not (sp and sp[#sp] >= 1 - 1e-6) then break end
    k, t = k - 1, sp[#sp - 1]
    local x, y = At(k, t)
    table.insert(out, 1, y)
    table.insert(out, 1, x)
  end
  local bx, by = At(i, t2)
  out[#out + 1], out[#out + 2] = bx, by
  k, t = i, t2
  while t >= 1 - 1e-6 and pts[2 * k + 4] do -- (on while the piece after starts in it)
    local sp = N.SwimSpans(part, k + 1)
    if not (sp and sp[1] <= 1e-6) then break end
    k, t = k + 1, sp[2]
    local x, y = At(k, t)
    out[#out + 1], out[#out + 2] = x, y
  end
  return part.cont, out
end
-- A walk with no way at all with that water banned (an isle in the bay, or a stop cut off by it): the bans near its
-- ends (within SWIM_LIFT_YD of their water's box), else every one on its continent, lifted for the trip: that water is
-- swum (at AVOID_SWIM_COST), and its swims say "No way round by land: this swim stays." (N.SwimStays). Whether any was.
N.SWIM_LIFT_YD = 300
function N.LiftSwimBans(cont, x1, y1, x2, y2)
  local P = ns.Passability
  local near, same = {}, {}
  for _, b in ipairs(N.ActiveSwimBans()) do
    if b.cont == cont then
      same[#same + 1] = b
      local bx0, bx1, by0, by1 = P.SwimSectionBox(b)
      local m = N.SWIM_LIFT_YD
      for _, e in ipairs({ { x1, y1 }, { x2, y2 } }) do
        if bx0 and e[1] and e[1] >= bx0 - m and e[1] <= bx1 + m and e[2] >= by0 - m and e[2] <= by1 + m then
          near[#near + 1] = b
          break
        end
      end
    end
  end
  local lift = #near > 0 and near or same
  if #lift == 0 then return false end
  for _, b in ipairs(lift) do b.lifted = true end
  N.SaveStops()
  N.SyncSwim()
  return true
end
-- Yards of route `r`'s pieces off the roads (on `cont`) straight over banned water (N.ActiveSwimBans): a hop over it
-- (Router's `blocked`), no walk round found.
function N.SwimBanYards(cont, r)
  local P, R = ns.Passability, ns.Router
  if not (r and r.pts and r.kinds and P and R and N.noSwim and #N.swimBans > 0) then return 0 end
  local yd, pts = 0, r.pts
  for i, k in ipairs(r.kinds) do
    local x1, y1, x2, y2 = pts[2 * i - 1], pts[2 * i], pts[2 * i + 1], pts[2 * i + 2]
    if x2 and k == R.KIND_OFFROAD then
      local len = math.sqrt((x2 - x1) ^ 2 + (y2 - y1) ^ 2)
      local n = math.max(1, math.ceil(len / 6))
      for j = 0, n - 1 do
        local t = (j + 0.5) / n
        local x, y = x1 + (x2 - x1) * t, y1 + (y2 - y1) * t
        if P.At(cont, x, y) == 2 and N.InSwimBan(cont, x, y) and not N.InSwimBan(cont, x, y, true) then
          yd = yd + len / n
        end
      end
    end
  end
  return yd
end
-- Whether the swim at (x, y) on `cont` is one kept because there's no way round by land (N.LiftSwimBans).
function N.SwimStays(cont, x, y)
  return N.InSwimBan(cont, x, y, true) ~= nil
end

-- A name for where a town's guard stands (continent `c`, x, y): the nearest town (Data/Pois.lua kind 2), else place
-- label (kind 3), within HOSTILE_NAME_YD; else its zone's name; else nil.
local function GuardPlace(c, x, y)
  for _, kind in ipairs({ 2, 3 }) do
    local best, bd = nil, N.HOSTILE_NAME_YD ^ 2
    for _, p in ipairs(ns.Pois and ns.Pois[c] or {}) do
      if p[1] == kind and p[4] then
        local d = (p[2] - x) ^ 2 + (p[3] - y) ^ 2
        if d < bd then best, bd = p, d end
      end
    end
    if best then return ns.PoiName(best) end
  end
  local R = ns.Router
  local z = R and R.ZoneAt and R.ZoneAt(c, x, y)
  local m = z and ns.Maps and ns.Maps[z]
  return m and ns.ZoneName(z, m.name) or nil
end
-- A town of the other faction's guards by its name (item 99, Kooki3z 2026-11-25: "Through enemy territory: Greenpaw
-- Village", a lone NPC's walk named after the nearest village): continent `cont`, side `side` (Router.HostileSide's),
-- any of its circles `i` (the index of its x in ns.Hostile[cont][side]). Of the towns (Data/Pois.lua kind 2), else
-- place labels (kind 3), within HOSTILE_TOWN_NAME_YD of one of its guards, the one nearest where it's met: the walk
-- (x1, y1)-(x2, y2) past it, else circle i itself (the guards along Dun Algaz and on to Thelsamar are "Dun Algaz"
-- walked through the pass, N.HOSTILE_TOWN_AS; "Thelsamar" hovered there). None: its guards' own name (ns.HostileGuards: the NPC most of
-- its circles are, "Ashenvale Sentinel"); else as before (GuardPlace). A town's labels and guards worked out once.
N.HOSTILE_TOWN_NAME_YD = 200
local townNames = setmetatable({}, { __mode = "k" }) -- [Router's towns table] = { [root] = { labels, name } }
local function TownLabels(cont, side, list, town, root)
  local members, x0, y0, x1, y1 = {}, math.huge, math.huge, -math.huge, -math.huge
  for j = 1, #list - 2, 3 do
    if (town[j] or j) == root then
      members[#members + 1] = j
      x0, y0 = math.min(x0, list[j]), math.min(y0, list[j + 1])
      x1, y1 = math.max(x1, list[j]), math.max(y1, list[j + 1])
    end
  end
  local yd = N.HOSTILE_TOWN_NAME_YD
  local labels = {}
  for _, p in ipairs(ns.Pois and ns.Pois[cont] or {}) do
    if (p[1] == 2 or p[1] == 3) and p[4] and p[2] >= x0 - yd and p[2] <= x1 + yd and p[3] >= y0 - yd
        and p[3] <= y1 + yd then
      for _, j in ipairs(members) do
        if (p[2] - list[j]) ^ 2 + (p[3] - list[j + 1]) ^ 2 <= yd * yd then
          labels[#labels + 1] = p
          break
        end
      end
    end
  end
  local name, kind = nil, 3
  for _, p in ipairs(labels) do
    if p[1] == 2 then kind = 2 end
  end
  if not labels[1] then
    local g = ns.HostileGuards and ns.HostileGuards[cont] and ns.HostileGuards[cont][side]
    if g and g.at then
      local count, top, topN = {}, nil, 0
      for _, j in ipairs(members) do
        local id = g.at[(j + 2) / 3]
        if id and id ~= 0 then
          count[id] = (count[id] or 0) + 1
          if count[id] > topN or (count[id] == topN and id < top) then top, topN = id, count[id] end
        end
      end
      if top and g.who and g.who[top] then name = ns.NpcName(top, g.who[top]) end
    end
    name = name or GuardPlace(cont, list[root], list[root + 1]) or "?"
  end
  return { labels = labels, kind = kind, name = name }
end
-- The named room of a model's (ns.Interiors, ns.WMOs: the game's own names for its rooms, as the minimap's zone text)
-- that (x, y) on `cont` is in, at height z when given (within ROOM_Z_PAD of its box): the smallest such, or nil.
N.ROOM_Z_PAD = 3
function N.RoomNameAt(cont, x, y, z)
  local base = Geo and Geo.Base and Geo.Base(cont) or cont
  local list = x and y and ns.Interiors and ns.Interiors[base]
  if not (list and ns.WMOs) then return nil end
  local best, ba
  for _, p in ipairs(list) do
    local w = x >= p[6] and x <= p[8] and y >= p[7] and y <= p[9] and ns.WMOs[p[1]]
    if w and w.groups then
      local dx, dy = x - p[2], y - p[3]
      local c, s = math.cos(p[5]), math.sin(p[5])
      local lx, ly, lz = dx * c + dy * s, -dx * s + dy * c, z and z - p[4]
      for _, g in ipairs(w.groups) do
        if g.n and g.n ~= "" and lx >= g[1] and lx <= g[4] and ly >= g[2] and ly <= g[5]
            and (not lz or (lz >= g[3] - N.ROOM_Z_PAD and lz <= g[6] + N.ROOM_Z_PAD)) then
          local a = (g[4] - g[1]) * (g[5] - g[2])
          if not ba or a < ba then best, ba = g.n, a end
        end
      end
    end
  end
  return best
end
-- Whether height z at (x, y) on `cont` is down under the map's ground there (Router.UNDER_GROUND_Z or more: halls or a
-- cave under it). False with no height.
function N.UnderGround(cont, x, y, z)
  local R = ns.Router
  local gz = z and x and R and R.GroundZ and R.GroundZ(cont, x, y)
  return type(gz) == "number" and z < gz - (R.UNDER_GROUND_Z or 10)
end
-- The name an elite area or the other faction's town is said by where the route walks past it from (x1, y1) to
-- (x2, y2), at height z: down under the ground, the room there (N.RoomNameAt: in Blackrock Mountain's Grinding Quarry
-- and Masonary, Kooki3z's run 2026-11-29, "Through elite territory: Blackchar Cave" and "This route goes through
-- Blackchar Cave (elite enemies)", a cave out in Searing Gorge, the map's label nearest); else N.HostileTownName's.
function N.HostilePlaceName(cont, side, i, x1, y1, x2, y2, z)
  if z and x1 then
    local mx, my = (x1 + (x2 or x1)) / 2, (y1 + (y2 or y1)) / 2
    local room = N.UnderGround(cont, mx, my, z) and N.RoomNameAt(cont, mx, my, z)
    if room then return room end
  end
  return N.HostileTownName(cont, side, i, x1, y1, x2, y2)
end
function N.HostileTownName(cont, side, i, x1, y1, x2, y2)
  local R = ns.Router
  local list = ns.Hostile and ns.Hostile[cont] and ns.Hostile[cont][side]
  if not (list and list[i] and R and R.HostileTowns) then return nil end
  local town = R.HostileTowns(cont, side)
  local root = town[i] or i
  local memo = townNames[town]
  if not memo then
    memo = {}
    townNames[town] = memo
  end
  local t = memo[root]
  if not t then
    t = TownLabels(cont, side, list, town, root)
    memo[root] = t
  end
  if t.name then return t.name end
  if not x1 then x1, y1 = list[i], list[i + 1] end
  x2, y2 = x2 or x1, y2 or y1
  local vx, vy = x2 - x1, y2 - y1
  local L2 = vx * vx + vy * vy
  local best, bd
  for _, p in ipairs(t.labels) do
    if p[1] == t.kind then
      local u = L2 > 0 and math.max(0, math.min(1, ((p[2] - x1) * vx + (p[3] - y1) * vy) / L2)) or 0
      local d = (x1 + vx * u - p[2]) ^ 2 + (y1 + vy * u - p[3]) ^ 2
      if not bd or d < bd then best, bd = p, d end
    end
  end
  local as = best and N.HOSTILE_TOWN_AS[best[4]]
  if as then return ns.PlaceName(as) end
  return ns.PoiName(best)
end
-- Labels a town is never named by, and the place read instead (Kooki3z 2026-11-25: the guards along Dun Algaz and the
-- pass are "Dun Algaz", not their post "Algaz Station"). English names; the place label's own name in the game's
-- language (ns.PlaceName).
N.HOSTILE_TOWN_AS = { ["Algaz Station"] = "Dun Algaz" }
-- The other faction's guard zones in the box (x0, y0)-(x1, y1) on continent `cont` (item 98, Kooki3z 2026-11-25: drawn
-- wherever they're near, with or without a route; never the player's own faction's): { { x, y, r, i }, ... } (i: the
-- circle's index, N.HostileTownName's), or {} with no faction known. The circles are kept per map tile
-- (ENEMY_TILE_YD), each tile's list made once, and only the tiles under the box looked at.
N.ENEMY_TILE_YD = 400
local enemyTiles = {} -- [cont .. side] = { list = ns.Hostile's, [tile key] = { i, ... } }
local EnemyTiles
-- (each circle's { x, y, r, i, area } made once per list and handed out again, read only: the map asks for the zones in
-- view every redraw, and a new row per circle each time was most of an idle frame's garbage, 1.4.14)
N.enemyRows = setmetatable({}, { __mode = "k" }) -- [ns.Hostile's list] = { [i] = row, seen = { [i] = ask } }
N.NO_TILE = {} -- (a tile with no circles: none made per ask)
N.enemyAsk = 0 -- (each ask's own number: a circle already taken in this ask, its row's list's `seen`, no new set each time)
function N.EnemyZonesIn(cont, x0, y0, x1, y1)
  local side = N.EnemySide and N.EnemySide()
  local list = side and ns.Hostile and ns.Hostile[cont] and ns.Hostile[cont][side]
  if not list then return {} end
  local tiles = EnemyTiles(cont, side, list)
  local rows = N.enemyRows[list]
  if not rows then
    rows = { seen = {} }
    N.enemyRows[list] = rows
  end
  local seen, ask = rows.seen, N.enemyAsk + 1
  N.enemyAsk = ask
  local T, out = N.ENEMY_TILE_YD, {}
  for kx = math.floor(math.min(x0, x1) / T), math.floor(math.max(x0, x1) / T) do
    for ky = math.floor(math.min(y0, y1) / T), math.floor(math.max(y0, y1) / T) do
      for _, i in ipairs(tiles[kx * 65536 + ky] or N.NO_TILE) do
        local x, y, r = list[i], list[i + 1], list[i + 2]
        if seen[i] ~= ask and x + r >= math.min(x0, x1) and x - r <= math.max(x0, x1) and y + r >= math.min(y0, y1)
            and y - r <= math.max(y0, y1) then
          seen[i] = ask
          local row = rows[i]
          if not (row and row[1] == x and row[2] == y and row[3] == r) then
            row = { x, y, r, i, list.area and list.area[i] or nil } -- (5: an elite area's, item 91)
            rows[i] = row
          end
          out[#out + 1] = row
        end
      end
    end
  end
  return out
end
EnemyTiles = function(cont, side, list, paced)
  local key = cont .. side
  local tiles = enemyTiles[key]
  if not tiles or tiles.list ~= list then
    tiles = { list = list }
    local T = N.ENEMY_TILE_YD
    local R = paced and ns.Router
    for i = 1, #list - 2, 3 do
      if R and i % 192 == 1 and R.SliceOver() then coroutine.yield() end
      local x, y, r = list[i], list[i + 1], list[i + 2]
      for kx = math.floor((x - r) / T), math.floor((x + r) / T) do
        for ky = math.floor((y - r) / T), math.floor((y + r) / T) do
          local k = kx * 65536 + ky
          local t = tiles[k]
          if not t then
            t = {}
            tiles[k] = t
          end
          t[#t + 1] = i
        end
      end
    end
    local had = enemyTiles[key]
    if had and had.list == list then return had end -- (built meanwhile in a frame: that one kept)
    enemyTiles[key] = tiles
  end
  return tiles
end
-- (the map's guard zones in a frame of the game's: the tiles built in a background job first, none drawn meanwhile,
-- drawn at the map's next redraw (none forced: a whole redraw can be 40 ms); built in the frame, a continent's were
-- 18 ms of the map's first draw with them on the slow
-- client's clock, the stutter sweep 2026-12-09. The tests' way and a job's: false, built at once)
function N.InFrameOfGame() -- (fields: Nav's main chunk is at Lua's 200 locals)
  local R = ns.Router
  return R and R.Background and R.WARM and not R.SYNC_WALKS and R.SliceOver and not (ns.CanYield and ns.CanYield())
end
function N.EnemyTilesLater(cont, side, list)
  local t = enemyTiles[cont .. side]
  if (t and t.list == list) or not N.InFrameOfGame() then return false end
  ns.Router.Background("enemytiles:" .. cont .. side, function() EnemyTiles(cont, side, list, true) return true end,
    nil, true)
  return true
end
-- The guard zones drawn (Kooki3z on 6195a75c: item 98 drew every one in the map's view; as before it, only those near):
-- of N.EnemyZonesIn's in the box, those within ENEMY_NEAR_PLAYER_YD of the player at (px, py) (the minimap's view, about)
-- and those route `r` passes within ENEMY_NEAR_ROUTE_YD of (N.EnemyZonesNearRoute: the ones it bends round or walks by).
N.ENEMY_NEAR_PLAYER_YD = 300
N.ENEMY_NEAR_ROUTE_YD = 200
-- Whole groups, held (item 240, Kooki3z 2026-12-09, a video by Razorfen Kraul: "the elite/enemy circles shift on the
-- minimap as I move"): a circle near was picked one by one, so walking 300 yd changed the set 31 times, the union's
-- outline growing and shrinking with it. Now a group (an elite area, or a town's guards once Router.HostileTowns has
-- worked them out) shows whole when any of its circles is near, and stays till none is within ENEMY_NEAR_HOLD_YD more.
N.ENEMY_NEAR_HOLD_YD = 100
N.zoneNear = nil -- { key = continent and enemy side, groups = { [group] = true } }: the groups near the player
function N.EnemyZoneGroup(list, towns, i) -- (a field: Nav's main chunk is at Lua's 200 locals)
  local a = list.area and list.area[i]
  if a then return "a" .. tostring(a) end
  return towns and towns[i] or i
end
function N.EnemyZonesShown(cont, x0, y0, x1, y1, px, py, r)
  do
    local side = N.EnemySide and N.EnemySide()
    local list = side and ns.Hostile and ns.Hostile[cont] and ns.Hostile[cont][side]
    if list and N.EnemyTilesLater(cont, side, list) then return {} end
  end
  local all = N.EnemyZonesIn(cont, x0, y0, x1, y1)
  if not all[1] then return all end
  local near = N.EnemyZonesNearSteady(r, cont)
  local P, H = N.ENEMY_NEAR_PLAYER_YD, N.ENEMY_NEAR_HOLD_YD
  local side = N.EnemySide and N.EnemySide()
  local list = side and ns.Hostile and ns.Hostile[cont] and ns.Hostile[cont][side] or {}
  local R = ns.Router
  local towns = R and R.HostileTownsReady and R.HostileTownsReady(cont, side) or nil -- (never worked out in the frame)
  local key = tostring(cont) .. "|" .. tostring(side)
  local hold = px and N.zoneNear -- (the player on another continent: the hold left as it is)
  if px and (not hold or hold.key ~= key) then
    hold = { key = key, groups = {} }
    N.zoneNear = hold
  end
  local was, show, seen = hold and hold.groups or {}, {}, {}
  for _, z in ipairs(all) do
    local g = N.EnemyZoneGroup(list, towns, z[4])
    if px then
      local d = math.sqrt((z[1] - px) ^ 2 + (z[2] - py) ^ 2) - z[3]
      seen[g] = true
      if d <= P or (was[g] and d <= P + H) then show[g] = true end
    end
  end
  if px then
    -- (the groups near the player from now on: those near now, and those held not in this box at all, another map's)
    local now = {}
    for g in pairs(show) do now[g] = true end
    for g in pairs(was) do
      if not seen[g] then now[g] = true end
    end
    hold.groups = now
  end
  local out = {}
  for _, z in ipairs(all) do
    -- (near the route, each circle as before: the route doesn't move as the player walks, so they stay put)
    if show[N.EnemyZoneGroup(list, towns, z[4])] or (near and near[z[4]]) then out[#out + 1] = z end
  end
  return out
end
-- The zones near the trip's route (N.EnemyZonesNearRoute), held steady while it's worked out (item 139, Kooki3z
-- 2026-11-27: Felwood's elite area by the stop "keeps flashing" while the trip searched: the stand-in line, the
-- provisional ones and none came one after another, each with its own zones near). While route `r` (the trip's,
-- N.route) is pending or still being checked (N.Checking), or there's none yet, the zones near every route of this
-- trip since are shown; once one settles, its own (from then on the hold starts from them). Any other route `r`
-- (not the trip's) is looked at as it is.
N.zoneHold = nil -- { key = the trip's stop, continent and enemy side, set = { [i] = true }, settled = the route }
function N.EnemyZonesNearSteady(r, cont)
  local near, pending
  if r then near, pending = N.EnemyZonesNearRoute(r, cont, true) end
  if not N.dest or (r and r ~= N.route) then return near end
  -- (route r's still being looked at, in the background: the hold as it is, not settled on none)
  if pending then return N.zoneHold and N.zoneHold.set or nil end
  local key = tostring(N.dest) .. "|" .. tostring(cont) .. "|" .. tostring(N.EnemySide and N.EnemySide())
  local hold = N.zoneHold
  if not hold or hold.key ~= key then
    hold = { key = key, set = {} }
    N.zoneHold = hold
  end
  if r and not r.pending and not (N.Checking and N.Checking()) then
    if hold.settled ~= r then
      local set = {}
      for i in pairs(near or {}) do set[i] = true end
      hold.set, hold.settled = set, r
    end
    return hold.set
  end
  for i in pairs(near or {}) do hold.set[i] = true end
  return hold.set
end
-- The guard zones (their circles' indexes, a set) route `r` passes within ENEMY_NEAR_ROUTE_YD of on continent `cont`,
-- worked out once a route, faction and continent.
local nearRoute = setmetatable({}, { __mode = "k" }) -- [route] = { [cont .. side] = set }
-- With `bg`, in a frame of the game's: worked out in a background job, nil and true (pending) meanwhile.
function N.EnemyZonesNearRoute(r, cont, bg, paced)
  local side = N.EnemySide and N.EnemySide()
  local list = side and ns.Hostile and ns.Hostile[cont] and ns.Hostile[cont][side]
  if not (list and r and r.parts) then return nil end
  local memo = nearRoute[r]
  if not memo then
    memo = {}
    nearRoute[r] = memo
  end
  local key = cont .. side
  if memo[key] then return memo[key] end
  if bg and N.InFrameOfGame() then
    ns.Router.Background("enemynear:" .. tostring(r) .. key, function()
      N.EnemyZonesNearRoute(r, cont, nil, true)
      return true
    end, nil, true)
    return nil, true
  end
  local R = paced and ns.Router
  local tiles, T, D = EnemyTiles(cont, side, list, paced), N.ENEMY_TILE_YD, N.ENEMY_NEAR_ROUTE_YD
  local set = {}
  for _, part in ipairs(r.parts) do
    local pts = part.pts
    if part.cont == cont and pts and #pts >= 2 then
      local n = #pts
      for k = 1, math.max(1, n - 3), 2 do
        if R and k % 64 == 1 and R.SliceOver() then coroutine.yield() end
        local ax, ay = pts[k], pts[k + 1]
        local bx, by = pts[k + 2] or ax, pts[k + 3] or ay
        local vx, vy = bx - ax, by - ay
        local L2 = vx * vx + vy * vy
        for kx = math.floor((math.min(ax, bx) - D) / T), math.floor((math.max(ax, bx) + D) / T) do
          for ky = math.floor((math.min(ay, by) - D) / T), math.floor((math.max(ay, by) + D) / T) do
            for _, i in ipairs(tiles[kx * 65536 + ky] or {}) do
              if not set[i] then
                local zx, zy = list[i], list[i + 1]
                local u = L2 > 0 and math.max(0, math.min(1, ((zx - ax) * vx + (zy - ay) * vy) / L2)) or 0
                local d = math.sqrt((ax + vx * u - zx) ^ 2 + (ay + vy * u - zy) ^ 2) - list[i + 2]
                if d <= D then set[i] = true end
              end
            end
          end
        end
      end
    end
  end
  if memo[key] then return memo[key] end -- (worked out meanwhile in a frame)
  memo[key] = set
  return set
end

-- The way out of the elite area a walk starts in, left out of the question (item 124, Kooki3z 2026-11-27: level 25 from
-- Hearthglen's west edge, 23 yd out of its 55-63 Scarlet elites, to a stop at its north edge; the walk went straight
-- through the middle with no "Take it?"): from the start while the walk is in the area (or hasn't reached it yet, the
-- first ELITE_WAY_YD), at most the start's own depth in it (Router.EliteExit) times ELITE_WAY_FACTOR plus ELITE_WAY_YD.
-- The stop's area: all but its way in (Router.EliteFree, item 142), as the router prices it.
N.ELITE_WAY_YD = 30
N.ELITE_WAY_FACTOR = 1.5

-- The other faction's towns the route walks through: { { name, yards }, ... } most first, or nil. Not the towns at a
-- walk's own ends (a stop in one, the player in one: R.HostileTownsNear, as the router leaves them out); an elite area
-- at a walk's end only for its way in or out, the rest of it counted (items 124, 142).
function N.HostileOnRoute(r)
  local side, R = N.EnemySide and N.EnemySide(), ns.Router
  if not (side and r and r.parts and R and R.HostileYards and R.HostileTownsNear and ns.Hostile) then return nil end
  local yards, at = {}, {}
  for _, part in ipairs(r.parts) do
    local c, pts, kinds = part.cont, part.pts, part.kinds
    local list = ns.Hostile[c] and ns.Hostile[c][side]
    local n = pts and #pts or 0
    if list and kinds and n >= 4 then
      -- (the stop's towns: a guards' town all of it, an elite area but its way in; the start's guards' towns too)
      local exempt = R.HostileTownsNear(c, side, pts[n - 1], pts[n])
      local leads -- [town] = the start's elite area's way out: { cap, lead, open, seen }
      for t, v in pairs(R.HostileTownsNear(c, side, pts[1], pts[2]) or {}) do
        if v == true then
          exempt = exempt or {}
          exempt[t] = true
        elseif not (exempt and exempt[t] == true) then
          local _, _, depth = R.EliteExit(c, side, t, pts[1], pts[2])
          local at = R.EliteTownsAt(c, pts[1], pts[2], side)
          leads = leads or {}
          leads[t] = { cap = depth * N.ELITE_WAY_FACTOR + N.ELITE_WAY_YD, lead = 0, open = true,
            seen = at and at[t] or false }
        end
      end
      local towns = leads and R.HostileTowns(c, side)
      local walked, step = 0, R.HOSTILE_STEP or 5
      for i = 1, n - 3, 2 do
        if R.Breathe then R.Breathe((i + 1) / 2, 50) end -- (in a background job: a pause along a long route)
        local walk = N.HOSTILE_WALK_KINDS[kinds[(i + 1) / 2] or 0]
        local acc
        local x1, y1, x2, y2 = pts[i], pts[i + 1], pts[i + 2], pts[i + 3]
        local d = math.sqrt((x2 - x1) ^ 2 + (y2 - y1) ^ 2)
        local open = false
        for _, L in pairs(leads or {}) do open = open or L.open end
        if walk and open then
          -- (the start's way out still open: the piece step by step, its yards in the area up to its cap left out)
          local m = math.max(1, math.ceil(d / step))
          for k = 0, m - 1 do
            local u = (k + 0.5) / m
            local x, y = x1 + (x2 - x1) * u, y1 + (y2 - y1) * u
            walked = walked + d / m
            local in_ = R.EliteTownsAt(c, x, y, side)
            for t, L in pairs(leads) do
              if in_ and in_[t] then L.seen = true
              elseif L.seen or walked > N.ELITE_WAY_YD then L.open = false end
            end
            local hit, ci = R.HostileAt(c, x, y, side, exempt)
            if hit then
              local t = towns[ci]
              local L = leads[t]
              if L and L.open and L.lead + d / m <= L.cap then
                L.lead = L.lead + d / m
              else
                acc = acc or {}
                acc[t] = (acc[t] or 0) + d / m
              end
            end
          end
        elseif walk then
          walked = walked + d
          acc = {}
          if R.HostileYards(c, x1, y1, x2, y2, side, exempt, acc) <= 0 then acc = nil end
        end
        for t, yd in pairs(acc or {}) do
          local key = c .. ":" .. t
          yards[key] = (yards[key] or 0) + yd
          -- (named where the route walks the most past it: N.HostileTownName)
          if not at[key] or yd > at[key][7] then
            local fz = part.fz
            local za, zb = fz and fz[(i + 1) / 2], fz and fz[(i + 3) / 2]
            at[key] = { c, t, pts[i], pts[i + 1], pts[i + 2], pts[i + 3], yd, za and zb and (za + zb) / 2 or za or zb }
          end
        end
      end
    end
  end
  local out, seen = {}, {}
  for key, yd in pairs(yards) do
    if yd >= N.HOSTILE_WARN_YD then
      local a = at[key]
      local name = N.HostilePlaceName(a[1], side, a[2], a[3], a[4], a[5], a[6], a[8]) or "?"
      -- (an elite area's, item 91: its third value true; a name both a town's and an area's is the town's)
      local elite = R.EliteAreaOf and R.EliteAreaOf(a[1], side, a[2]) ~= nil or nil
      if seen[name] then
        seen[name][2] = seen[name][2] + yd
        if not elite then seen[name][3] = nil end
      else
        seen[name] = { name, yd, elite }
        out[#out + 1] = seen[name]
      end
    end
  end
  table.sort(out, function(a, b) return a[2] > b[2] end)
  return out[1] and out or nil
end
-- Looked for once a route (its stops, the option, the faction), when it's settled (not while its searches or the ride
-- check run: a walk through Dun Algaz shown first, the flight round it after): a line in the directions panel while the
-- route lasts (N.HostileNote), and a chat line once a trip for each town (N.hostileSaid, saved with the stops: issue
-- #652, said again at every stop reached, death, pause and resume, /reload, the same stops set again; Kooki3z saw it
-- over and over on a trip through Dun Algaz). Looked for in the background (Router.Background: the whole route sampled
-- every few yards, not in a frame).
N.hostileSaid = {} -- [town's name] = said in chat this trip
N.hostileAsking = nil -- ("Take it?" up: its question, N.CheckHostileRoute)
-- A yes-or-no question of the route's (GPSFrame's G.Confirm: "Take it?", "Risk enemy territory?", no way round the
-- guards, "Keep this route?") up and not answered yet. They share one box (one on the map, one off it): asked while
-- another is up, the new one took the old one's place and the old one was let go with no answer, its "asking" left set
-- and the "?" over the logo lit with nothing to answer (Kooki3z 2026-12-13, a quest route in Stranglethorn). One at a
-- time now: each waits for the one up (N.DropLetGoAsks for any let go all the same). Not for one about another trip,
-- left up unanswered (the route cleared or another set since: its answer does nothing now): never waited on, the new
-- trip's question takes its place, as before (Kooki3z would have had a new route's "Keep this route?" held for ever).
function N.ConfirmUp()
  return ns.AskUp and ns.AskUp("AzerothGPSConfirm", function(f) return f.agpsTrip == nil or f.agpsTrip == N.trip end)
    or false
end
-- Question `q` (N.hostileAsking, N.riskAsking, N.guardsAsking) asked: the box it's in, and its yes, kept with it; the
-- box marked with the trip it's about (N.ConfirmUp).
function N.MarkAsked(q, trip)
  local box = ns.GPS and ns.GPS.confirmBox
  if type(q) == "table" and box then q.box, q.boxYes = box, box.onYes end
  if box then box.agpsTrip = trip or N.trip end
end
-- Whether question `q` was let go unanswered: its box hidden, answered, or holding another question now.
function N.AskLetGo(q)
  local box = type(q) == "table" and q.box
  if not box then return false end
  if box.answered or box.onYes ~= q.boxYes then return true end
  return not (box.IsShown and box:IsShown())
end
local hostileChecked, hostileNames
N.hostileElite = nil -- (the towns said were all elite areas, item 91: the elites' words)
-- (and the route's towns both kinds, the other faction's guards and elite areas: "Through enemy and elite territory",
-- 1.4.2, Kooki3z 2026-11-27: "when going through elite areas the directions say "Through enemy territory" in red but
-- its should be "Through elite territory" in orange. If a route has both, say both.")
N.hostileMixed = nil
-- A later route of the same trip looked at again (item 132, Kooki3z 2026-11-27 in Tanaris: "routing was avoiding the
-- elites, then the background recalculate came back and went through them without asking"; the trip was looked at
-- once, on its first settled route): each settled route that isn't the one last looked at, at most every
-- HOSTILE_RECHECK_SECONDS. The towns and elite areas a question was asked about this trip (N.HostileSeen) aren't asked
-- about again; an elite area the trip's routes didn't cross before is, after a yes too.
N.HOSTILE_RECHECK_SECONDS = 2
-- (`route` the one last looked at, `at` when, `seq` the look's number; `seen`: { key = the trip's (stops, faction),
-- names = { [town's name] = true } })
N.hostileLook = { at = 0, seq = 0 } -- (a field, not a local: the main chunk is at Lua 5.1's 200)
-- The towns and elite areas asked about this trip: { [name] = true }.
function N.HostileSeenNames()
  local tk = version .. ":" .. tostring(N.EnemySide and N.EnemySide())
  local seen = N.hostileLook.seen
  if not (seen and seen.key == tk) then
    seen = { key = tk, names = {} }
    N.hostileLook.seen = seen
  end
  return seen.names
end
-- The towns of a question answered (`towns`: N.HostileOnRoute's), seen this trip: not asked about again.
function N.HostileSeen(towns)
  local seen = N.HostileSeenNames()
  for _, t in ipairs(towns or {}) do
    if type(t) == "table" and t[1] then seen[t[1]] = true end
  end
end
local hostileNoteRoute, hostileNoteHas -- (N.HostileNote: the route it was looked for on, and whether it passes guards)
function N.CheckHostileRoute()
  local r, d = N.route, N.dest
  if not (r and d) or d.corpse or r.pending or (N.Checking and N.Checking()) then return end
  local R = ns.Router
  -- (avoiding them, unless the player said to risk it: N.riskOk)
  local avoiding = R and R.HostileSide and R.HostileSide() ~= nil and not (d and N.RiskAnswer(d))
  local key = version .. ":" .. tostring(N.EnemySide and N.EnemySide()) .. ":" .. tostring(avoiding)
  local now = GetTime()
  if hostileChecked == key then
    -- (a later route of the trip: looked at again, item 132)
    if N.hostileLook.route == r or now - N.hostileLook.at < N.HOSTILE_RECHECK_SECONDS then return end
  else
    hostileChecked, hostileNames, N.hostileElite, N.hostileMixed = key, nil, nil, nil
  end
  N.hostileLook.route, N.hostileLook.at, N.hostileLook.seq = r, now, N.hostileLook.seq + 1
  local seq = N.hostileLook.seq
  -- (the elite areas, item 91, are listed only when avoided; the guards are listed avoided or not: asked about only
  -- with "Avoid the other faction's towns" on)
  local _, guardsOn = R.KeyFaction(R.HostileSide())
  local function Said(towns)
    if hostileChecked ~= key or seq ~= N.hostileLook.seq then return end -- (the route changed meanwhile)
    towns = N.WithEnemyCapital(d, towns or nil)
    if not towns then
      hostileNames, N.hostileElite, N.hostileMixed = nil, nil, nil -- (a later route clear of them)
      return
    end
    local names, askNames, ask, allElite, askElite, anyElite = {}, {}, {}, true, true, false
    for k, t in ipairs(towns) do
      if k <= 3 then names[k] = t[1] end
      allElite = allElite and t[3] == true
      anyElite = anyElite or t[3] == true
      if t[3] or guardsOn then
        ask[#ask + 1] = t
        if #askNames < 3 then askNames[#askNames + 1] = t[1] end
        askElite = askElite and t[3] == true
      end
    end
    hostileNames, N.hostileElite = table.concat(names, ", "), allElite
    N.hostileMixed = anyElite and not allElite or nil
    -- (avoiding them and still through them: no way round found. Asked once a trip, "Take it?" (Kooki3z 2026-11-23,
    -- Horde in Loch Modan past Thelsamar's guards and over the Stonewrought Dam with no question; the standing rule:
    -- only enemy ground, ask "take it?" and route through). Yes: as it is; no: the safe way with a ride where the
    -- ride check finds one (N.AnswerRisk), else said in chat as before. The trip's answer, N.riskOk.trip, as the ride
    -- check's own "Risk enemy territory?": one question a trip either way)
    -- (not with the ride check's own "Risk enemy territory?" up or coming: one question)
    -- (and after a yes, an elite area the trip's routes didn't cross before: asked about, item 132; a later route of the
    -- trip through the same ones isn't asked about again, N.HostileSeen)
    local answer = N.RiskAnswer(d)
    if answer == true and R.HostileSide() ~= nil then
      local seen, fresh = N.HostileSeenNames(), {}
      for _, t in ipairs(ask) do
        if t[3] == true and not seen[t[1]] then fresh[#fresh + 1] = t end
      end
      if fresh[1] then
        ask, askNames, askElite = fresh, {}, true
        for k = 1, math.min(3, #fresh) do askNames[k] = fresh[k][1] end
        answer = nil
      end
    end
    if answer == nil and R.HostileSide() ~= nil and ask[1] and not N.hostileAsking and not N.riskQuestion
        and not N.riskAsking and not N.guardsAsking and not N.ConfirmUp() and ns.GPS and ns.GPS.ConfirmHostile then
      local q = { key = N.RiskKey(d), towns = ask }
      N.hostileAsking = q
      local asked = ns.GPS.ConfirmHostile(askNames, N.Faction and N.Faction(), function()
        N.hostileAsking = nil
        N.AnswerRisk(q, true)
      end, function()
        N.hostileAsking = nil
        N.AnswerRisk(q, false)
      end, askElite)
      if asked then
        N.HostileSeen(ask)
        if N.hostileAsking == q then N.MarkAsked(q) end
      else
        N.hostileAsking = nil
      end
    end
    -- (and the chat line once a trip, as before)
    local new = false
    for _, name in ipairs(names) do
      if not N.hostileSaid[name] then new, N.hostileSaid[name] = true, true end
    end
    if not new then return end -- (all said already this trip: the directions and the map still show it)
    Save()
    if ns.Print and allElite then
      ns.Print(Format(avoiding and L["|cffffc71aElite enemies:|r no way round them found, the route passes the elites at %s (gold on the map)."]
        or L["|cffffc71aElite enemies:|r the route passes the elites at %s (gold on the map)."], hostileNames))
    elseif ns.Print and N.hostileMixed then
      ns.Print(Format(avoiding and L["|cffff4040Enemy|r and |cffffc71aelite|r territory: no way round them found, the route passes the other faction's guards and the elites at %s (red and gold on the map)."]
        or L["|cffff4040Enemy|r and |cffffc71aelite|r territory: the route passes the other faction's guards and the elites at %s (red and gold on the map)."], hostileNames))
    elseif ns.Print then
      ns.Print(Format(avoiding and guardsOn and L["|cffff4040Enemy territory:|r no way round it found, the route passes the other faction's guards at %s (red on the map)."]
        or L["|cffff4040Enemy territory:|r the route passes the other faction's guards at %s (red on the map)."], hostileNames))
    end
  end
  if R and R.Background then
    R.Background("hostile:" .. key .. ":" .. seq, function() return N.HostileOnRoute(r) or false end, Said)
  else
    Said(N.HostileOnRoute(r))
  end
end
-- "Take it?" -> No, and the way round the guards never settled (item 87, Kooki3z on e96d80ee: a Horde 60 in Dun
-- Morogh by Gol'Bolar Quarry to the Wetlands past Dun Algaz, minutes of "Routing..." and a faded line; Dun Algaz is the
-- only pass, so there's no way round on foot). With the trip's answer No, a route not settled clear of the guards within
-- REFUSED_SECONDS (a ride round them, found by then, is settled and clear): its searches stopped (routing paused) and
-- the player told and asked again, "No way around ... Take the way past them?" Yes: the way past them; No: the route
-- cleared. Watched per route version (a stop reached starts it again); `N.refused`: { version, at, ok, asked }.
N.REFUSED_SECONDS = 10
N.refused = nil
N.guardsAsking = nil -- (the question up: N.GiveUpRefused)
-- Whether route `r` passes the other faction's guards (N.HostileOnRoute's towns: the stops' own left out, as the router
-- leaves them), worked out once a route.
local throughGuards = setmetatable({}, { __mode = "k" })
function N.RouteThroughGuards(r)
  if not r then return false end
  local v = throughGuards[r]
  if v == nil then
    -- (the ones avoided: the elite areas listed, item 91, and the guards with their option on)
    local R = ns.Router
    local _, guardsOn = R.KeyFaction(R.HostileSide())
    v = false
    for _, t in ipairs(N.HostileOnRoute(r) or {}) do
      if t[3] or guardsOn then v = true end
    end
    throughGuards[r] = v
  end
  return v
end
function N.CheckRefused(now)
  local d = N.dest
  if not (d and not d.corpse and N.riskOk and N.riskOk.trip == false) then
    N.refused = nil
    return
  end
  local f = N.refused
  -- (the clock held while a question about the guards is up, or routing paused)
  local waiting = N.paused or N.hostileAsking or N.riskAsking or N.guardsAsking or N.ConfirmUp()
  if not f or f.version ~= version or waiting then
    if not (f and f.version == version and (f.ok or f.asked)) then f = { version = version, at = now } end
    N.refused = f
    if waiting then return end
  end
  if f.ok or f.asked then return end
  local r = N.route
  if r and not r.pending and not N.RouteThroughGuards(r) then
    f.ok = true -- (round them: settled)
    return
  end
  if now - f.at < N.REFUSED_SECONDS then return end
  f.asked = true
  N.GiveUpRefused()
end
-- The way round the guards given up: its searches stopped, and the player asked whether to take the way past them.
function N.GiveUpRefused()
  local d = N.dest
  if not d then return end
  local q = { key = N.RiskKey(d) }
  local towns, elite = hostileNames, N.hostileElite
  N.DropRideChecks()
  if ns.Router and ns.Router.DropBackground then ns.Router.DropBackground() end
  N.SetPaused(true, "guards")
  local trip = N.trip
  local function Yes()
    N.guardsAsking = nil
    if N.trip ~= trip then return end
    N.SetPaused(false)
    N.AnswerRisk(q, true)
  end
  local function No(clicked)
    N.guardsAsking = nil
    if N.trip ~= trip then return end
    if not clicked then return end -- (let go unanswered: left paused, Resume Routing tries again)
    if ns.Print then
      ns.Print(elite and L["Route cleared: no way around the elite enemies."]
        or L["Route cleared: no way around the other faction's guards."])
    end
    N.Clear()
  end
  N.guardsAsking = q
  local asked = ns.GPS and ns.GPS.ConfirmNoWayRound and ns.GPS.ConfirmNoWayRound(towns, Yes, No, elite)
  if asked and N.guardsAsking == q then N.MarkAsked(q) end
  if not asked then
    if ns.Print then
      ns.Print(elite and L["No way around the elite enemies: the route goes past them."]
        or L["No way around the other faction's guards: the route goes past them."])
    end
    Yes()
  end
  return asked
end
-- `towns` (N.HostileOnRoute's) with the other faction's capital the stop is in put first (Kooki3z 2026-11-23, Horde to
-- the Hall of Thanes under Ironforge: a stop's own town is left out of the route's towns, as the router leaves its
-- guards' cost out to get in at all, and a capital's walk in went by with no question). A capital: one of
-- ns.Capitals' whose map holds the stop, with the other faction's guards within ENEMY_CAPITAL_YD of it.
N.ENEMY_CAPITAL_YD = 120
function N.WithEnemyCapital(d, towns)
  local side = N.Faction and N.Faction()
  local c = d and d.cont and Geo.Base(d.cont)
  local list = side and c and ns.Hostile and ns.Hostile[c] and ns.Hostile[c][side]
  if not (list and d.x) then return towns end
  local name
  for _, cap in ipairs(ns.Capitals and ns.Capitals[c] or {}) do
    local m = ns.Maps and ns.Maps[cap[3]]
    local b = m and m.bounds
    if b and d.x >= math.min(b[1], b[3]) and d.x <= math.max(b[1], b[3]) and d.y >= math.min(b[2], b[4])
        and d.y <= math.max(b[2], b[4]) then
      name = ns.ZoneName and ns.ZoneName(cap[3], cap[1]) or cap[1]
      break
    end
  end
  if not name then return towns end
  local near = false
  for i = 1, #list - 2, 3 do
    if (list[i] - d.x) ^ 2 + (list[i + 1] - d.y) ^ 2 <= N.ENEMY_CAPITAL_YD ^ 2 then near = true break end
  end
  if not near then return towns end
  for _, t in ipairs(towns or {}) do
    if t[1] == name then return towns end
  end
  local out = { { name, 0 } }
  for _, t in ipairs(towns or {}) do out[#out + 1] = t end
  return out
end
-- The directions panel's line for it, or nil: the other faction's guards red, "Through enemy territory"; elite areas
-- only orange, "Through elite territory" (GPSFrame's ELITE_COLOR, the map's gold: |cffffc71a); both, "Through enemy
-- and elite territory", each word its own color (1.4.2, N.hostileMixed).
function N.HostileNote()
  if not (hostileNames and N.route and N.dest) then return nil end
  local R = ns.Router
  local d = N.dest
  local key = version .. ":" .. tostring(N.EnemySide and N.EnemySide()) .. ":"
    .. tostring(R and R.HostileSide and R.HostileSide() ~= nil and not (d and N.RiskAnswer(d)))
  if hostileChecked ~= key then return nil end
  -- (the route said it of can have been worked out again since, the stops the same: a route after a /reload that
  -- went through Southshore, then the hearthstone's round it, still said "Through enemy territory: Southshore", asked
  -- 2026-11-14. Said only while the route shown passes the guards: N.HostileSpans, the map's red, per route)
  local r = N.route
  if hostileNoteRoute ~= r then
    hostileNoteRoute, hostileNoteHas = r, false
    for _, part in ipairs(r.parts or {}) do
      local n = part.pts and #part.pts or 0
      for i = 1, n / 2 - 1 do
        if N.HostileSpans(part, i) then hostileNoteHas = true break end
      end
      if hostileNoteHas then break end
    end
  end
  if not hostileNoteHas then return nil end
  if N.hostileElite then return Format(L["|cffffc71aThrough elite territory: %s|r"], hostileNames) end
  if N.hostileMixed then return Format(L["|cffff4040Through enemy|r and |cffffc71aelite|r territory: %s"], hostileNames) end
  return Format(L["|cffff4040Through enemy territory: %s|r"], hostileNames)
end

-- Whether `stops` set as the route go on with the trip on now (its answers kept: N.redOk, the trip's "risk it?"): the
-- same stops again (a quest route's update, a reorder), or several stops with one of the trip's among them (stops
-- added to it, an import added to it, the quest route made again). Not a new single stop, nor a list of others (a new
-- import), nor anything after the route was cleared.
function N.SameTrip(stops)
  if #N.stops == 0 or #(stops or {}) == 0 then return false end
  local same = #stops == #N.stops
  for i, d in ipairs(stops) do
    local o = N.stops[i]
    same = same and o and d.x and N.RiskKey(d) == N.RiskKey(o)
  end
  if same then return true end
  if #stops < 2 then return false end
  local have = {}
  for _, o in ipairs(N.stops) do have[N.RiskKey(o)] = true end
  for _, d in ipairs(stops) do
    if d.x and have[N.RiskKey(d)] then return true end
  end
  return false
end
-- Counts trips (a new one set, the route cleared): a question about one, answered after another was set, does nothing.
N.trip = 0

-- A quest route's stop set again that the route has already (the same place, name and quest; made again by itself as
-- a quest is finished, Kooki3z 2026-12-13): its walkable spot and height as worked out then (StopSnap, N.GuessStopZ:
-- `snapped`, `zSource`), not looked up again. Its map's ground for each stop was most of the hitch as the quest route
-- was made again, a tile of heights read for each (Ground.lua). `made`: N.StopsMade's. Returns the stop to copy.
N.STOP_KEPT_FIELDS = { "x", "y", "z", "zSource", "groundZ", "guessZ", "snapped", "snapFrom", "noHeight" }
function N.StopMadeKey(d, x, y)
  return string.format("%s:%.1f:%.1f:%s:%s:%s", tostring(d.cont), x, y, tostring(d.name), tostring(d.quest),
    tostring(d.turnin))
end
function N.StopsMade(list)
  local made = {}
  for _, o in ipairs(list or {}) do
    -- (a quest route's, its height not one given with it (`own`): a stop of another kind at the same spot, a guide's
    -- or a corpse's, has its own ways)
    if o.questRoute and o.x and o.y and o.zSource ~= "own" and (o.snapped or o.zSource ~= nil) then
      local f = o.snapFrom
      made[N.StopMadeKey(o, f and f[1] or o.x, f and f[2] or o.y)] = o
    end
  end
  return made
end
function N.StopAsMade(d, made)
  if not (d and d.questRoute and d.x and d.y and not d.snapped and d.zSource == nil and d.z == nil) then return d end
  local o = made and made[N.StopMadeKey(d, d.x, d.y)]
  if not o then return d end
  local c = {}
  for k, v in pairs(d) do c[k] = v end
  for _, k in ipairs(N.STOP_KEPT_FIELDS) do c[k] = o[k] end
  return c
end
-- Stops about to be set (N.SetStops) with their walkable spots and heights worked out first, over the frames (a quest
-- route made: each new stop's height a tile of the map's ground read, ~6 ms of a slow PC's frame each): a stop looked up
-- a frame at most (N.StepPrepare, GPS.PumpSearches' every frame); those the route has already, as they were
-- (N.StopAsMade). done(list) once ready; in the tests (Router.SYNC_WALKS) done(stops) at once, SetStops' Copy doing it
-- all as before. The route shown stays till then. Not the Router's queue: behind a login's warm-up of the roads it
-- waited a minute and more.
N.preparing = nil -- { stops, made, out, i, done } of the one being prepared (a newer one replaces it)
function N.PrepareStops(stops, done)
  local R = ns.Router
  if not (R.WARM and not R.SYNC_WALKS) then return done(stops) end -- (SetStops' Copy does it all, as before)
  -- (`at`: none looked up in the frame asking, its own work done in it already)
  N.preparing = { stops = stops, made = N.StopsMade(N.stops), out = {}, i = 1, done = done, at = GetTime() }
  N.StepPrepare()
end
function N.StepPrepare()
  local p = N.preparing
  if not p then return end
  while p.i <= #p.stops do
    local d = p.stops[p.i]
    local s = N.StopAsMade(d, p.made)
    local look = s == d and d.x and d.y and not d.snapped and d.zSource == nil
    if look and (p.looked == GetTime() or p.at == GetTime()) then return end -- (one a frame: the next frame's)
    if look then
      local ok, c = pcall(Copy, d) -- (Copy's lookups: StopSnap, the portal's height, N.GuessStopZ)
      s = {}
      for k, v in pairs(d) do s[k] = v end
      if ok then
        for _, k in ipairs(N.STOP_KEPT_FIELDS) do s[k] = c[k] end
      end
      p.looked = GetTime()
    end
    p.out[p.i], p.i = s, p.i + 1
  end
  N.preparing = nil
  p.done(p.out)
end

-- A stop copied into the route (SetStops, AddStop). In the game its walkable spot and height (StopSnap,
-- N.GuessStopZ) are looked up in a background job, `lookLater` meanwhile (the spot as given, no height), then put on
-- the stop itself and the route worked out again if they moved it (N.LookLater). Looked up in the frame, a stop's world
-- grid tile decoded there the first time was 135-340 ms of a slow PC's frame each (and its region's load): ten stops
-- set at once (a saved route, an import, the Shopping List's vendors) froze the game 1-4 s (the 1.4.12 perf sweep).
-- In the tests (no background: Router.SYNC_WALKS) at once, as before.
N.lookSeq = 0
function N.StopCopy(d)
  local src = d.lookLater and d.lookFrom or d -- (one still waiting: its own look-up, again)
  local R = ns.Router
  if src.snapped or not (R and R.Background and R.WARM and not R.SYNC_WALKS) or coroutine.running() then
    return Copy(src)
  end
  N.copyLater = true
  local ok, c = pcall(Copy, src)
  N.copyLater = nil
  if not ok then error(c, 0) end
  c.lookLater, c.lookFrom, c.lookWas = true, src, { c.x, c.y, c.z, c.guessZ, c.groundZ }
  N.LookLater()
  return c
end
-- The background job looking up the stops waiting (`lookLater`): ahead of the route's searches, each stop's spot and
-- height as Copy has them, put on the stop itself (the route's own table: what points at it keeps it), the trip
-- worked out again when one moved (N.Invalidate). The world grid's tiles decode in its slices (WorldGrid's Tile pauses in a job).
function N.LookLater()
  if N.lookQueued then return end
  local R = ns.Router
  N.lookSeq = N.lookSeq + 1
  local seq = N.lookSeq
  N.lookQueued = seq
  local function Free() if N.lookQueued == seq then N.lookQueued = nil end end
  local ok, queued = pcall(R.Background, "stoplook:" .. seq, function()
    local list, out = {}, {}
    for _, c in ipairs(N.stops) do
      if c.lookLater then list[#list + 1] = c end
    end
    for i, c in ipairs(list) do
      out[i] = Copy(c.lookFrom)
      if R.SliceOver and R.SliceOver() then coroutine.yield() end
    end
    return { list, out }
  end, function(res)
    Free()
    if type(res) ~= "table" then return end
    local moved = false
    for i, c in ipairs(res[1]) do
      local o = res[2][i]
      local w = c.lookWas
      -- (only onto a stop as it was made: one moved meanwhile, by whatever made it, keeps its own spot and height)
      if c.lookLater and o and w and c.x == w[1] and c.y == w[2] and c.z == w[3] and c.guessZ == w[4]
          and c.groundZ == w[5] then
        for _, k in ipairs(N.STOP_KEPT_FIELDS) do
          if k ~= "x" and k ~= "y" and k ~= "z" and k ~= "guessZ" and k ~= "groundZ" then c[k] = o[k] end
        end
        if c.x ~= o.x or c.y ~= o.y or c.z ~= o.z or c.guessZ ~= o.guessZ or c.groundZ ~= o.groundZ then
          c.x, c.y, c.z, c.guessZ, c.groundZ = o.x, o.y, o.z, o.guessZ, o.groundZ
          moved = moved or N.StopIndex(c) ~= nil
        end
      end
      if c.lookLater then
        c.snapped = true
        c.lookLater, c.lookFrom, c.lookWas = nil, nil, nil
      end
    end
    -- (a stop moved: saved so, and the trip worked out again afresh for it, the route shown till its new one's in;
    -- not another trip (Changed): the route had gone, "Working out the route..." again for a few yards)
    if moved then
      Save()
      N.Invalidate(true, "a stop's walkable spot looked up")
      -- (a farming loop's legs to route made again: those to and from it, routed from where it was, asked again)
      if ns.FarmLegs then ns.FarmLegs.queue = nil end
    end
    for _, c in ipairs(N.stops) do
      if c.lookLater then return N.LookLater() end -- (set meanwhile)
    end
  end, "now", nil, Free)
  if not (ok and queued) then Free() end
end
function N.StopIndex(c)
  for i, d in ipairs(N.stops) do
    if d == c then return i end
  end
  return nil
end
function N.SetStops(stops, fastest, force, keep)
  if Locked(force) then return false end
  if not N.SameTrip(stops) then -- (another trip: its towns said again, N.CheckHostileRoute; it swims again, N.SkipSwim)
    N.hostileSaid, N.noSwim, N.swimBans, N.hostileAsking = {}, nil, {}, nil
    -- (and the lifts' waits worked out again for this trip's arrival, Lifts.CostSeconds: item 135a)
    if ns.Lifts and ns.Lifts.ResetCosts then ns.Lifts.ResetCosts() end
    -- (and the last trip's background searches dropped: never waited behind, item 82h)
    if ns.Router and ns.Router.DropBackground then ns.Router.DropBackground() end
    -- (and its walks ruled out (the ride check's, N.noWalk) and kept, a new trip "red" (asked about a zone too high and
    -- confirmed) too: they're the last trip's. Item 82h: a 550 yd trip in the Barrens after one to Gadgetzan, its walk
    -- barred by the last trip's ride check, planned by way of Gadgetzan and "no way"; set elsewhere and back, it settled)
    N.noWalk, N.walkKept = {}, {}
    N.ResetJumps() -- (and jumps again: N.AvoidJump, N.PickFallSpell)
  end
  if force ~= "red" then
    -- (the "risk it?" answers kept for the stops still in it: the same route set again, a quest route's update, a
    -- reorder, isn't asked again; a new stop is)
    local keep = {}
    for _, d in ipairs(stops or {}) do
      local k = d and d.x and N.RiskKey(d)
      if k and N.riskOk and N.riskOk[k] ~= nil then keep[k] = N.riskOk[k] end
    end
    -- (the same trip: the zones too high said yes to stay as well, and its "risk it?" answer, asked once a trip)
    local same = N.SameTrip(stops)
    if same and N.riskOk then keep.trip = N.riskOk.trip end
    if not same then N.trip = N.trip + 1 end
    local red = same and N.redOk or {}
    N.redOk, N.skipLearn, N.noWalk, N.walkKept, N.riskOk, N.riskQuestion, N.riskAsking = red, {}, {}, {}, keep, nil, nil
    N.ClearSkippedRides()
  end -- (a new route: its zones asked about again, its detours and rides back)
  -- ("red": asked and confirmed; true: the dungeon route, its own)
  local code = N.byCode > 0 -- (asked first, the answer later: still by code, N.ByCode)
  if not force and AskRed(stops, function()
    if code then return N.ByCode(N.SetStops, stops, fastest, "red", keep) end
    N.SetStops(stops, fastest, "red", keep)
  end) then return false, true end
  -- (a new route, "red" too (asked and confirmed): routed again, not paused; the same stops set again keep it)
  if N.paused then
    local same = #(stops or {}) == #N.stops
    for i, d in ipairs(stops or {}) do
      local o = N.stops[i]
      same = same and o and d.x and N.RiskKey(d) == N.RiskKey(o)
    end
    if not same then
      N.paused = nil
      N.PauseShown() -- (the Pause button's glow and the square's Resume button gone with it)
    end
  end
  N.pauseWatch = nil
  local was = {} -- (the stops already in the route: not marked as by code when set again)
  for _, d in ipairs(N.stops) do was[d] = true end
  local made = N.StopsMade(N.stops) -- (their spots and heights: not looked up again, N.StopAsMade)
  N.PlayerEdit()
  N.stops, N.loop, N.keepOrder = {}, false, keep and true or false
  for i, d in ipairs(stops) do
    if i > N.MAX_STOPS then break end
    local c = N.StopCopy(N.StopAsMade(d, made))
    if N.byCode > 0 and not was[d] then c.byCode = true end
    c.icon = c.icon or N.MarkerFor(i)
    c.listed = N.keepOrder or nil
    N.stops[#N.stops + 1] = c
  end
  Changed()
  if fastest and not N.keepOrder and #N.stops > 1 and not N.KeepCityOrder() then N.OrderNow() end
  return true
end

-- Add a stop at the end of the route (then reorder if `fastest`).
function N.AddStop(d, fastest, force)
  if Locked(force) then return false end
  if not force and AskRed({ d }, function() N.AddStop(d, fastest, "red") end) then return false, true end
  if #N.stops >= (N.loop and N.MAX_LOOP_STOPS or N.MAX_STOPS) then return false end
  if #N.stops == 0 then N.keepOrder = false end -- (a new route: the last one's listed order is over)
  local c = N.StopCopy(d)
  c.icon = c.icon or N.NextMarker(N.stops)
  c.listed = N.keepOrder or nil
  N.stops[#N.stops + 1] = c
  Changed()
  -- (a route kept in its listed order: the new stop stays at the end)
  if fastest and not N.loop and not N.keepOrder and #N.stops > 1 and not N.KeepCityOrder() then N.OrderNow() end
  return true
end

-- Put a stop in at place `at` (1: the next one; nil: last), the others kept in their order: a quest picked up or
-- finished on a Quest Route (QuestWays.lua's G.AddQuestToRoute, 1.4.16). Copied as AddStop's are (its spot and height
-- looked up in the background, N.StopCopy), not asked about zones too high (the route goes round them).
function N.InsertQuestStop(d, at, force)
  if Locked(force) then return false end
  if #N.stops >= N.MAX_STOPS then return false end
  local c = N.StopCopy(d)
  c.icon = c.icon or N.NextMarker(N.stops)
  c.listed = N.keepOrder or nil
  table.insert(N.stops, math.max(1, math.min(at or (#N.stops + 1), #N.stops + 1)), c)
  Changed()
  return true
end

-- A guide step's text as the guide shows it, made a stop's name (Kooki3z 2026-11-30, for 1.4.5: "when following
-- leveling guides dont say the step number as the destination, use the step title text like "Talk to Kanati" not
-- "RestedXP: Step 89""): its color codes, textures, atlases and RestedXP's color tags taken out, a link's text kept
-- (brackets dropped), its first line with any text (all its lines with `join`: RestedXP's arrow text, "Talk to\n
-- Kanati"), its spaces collapsed, cut at STEP_TEXT_MAX characters with "...". With `full`, not cut (Layers.AttachNpc's
-- text). Nil when nothing's left.
N.STEP_TEXT_MAX = 48
function N.StepText(t, join, full)
  if type(t) ~= "string" then return nil end
  t = t:gsub("\\n", "\n"):gsub("|n", "\n")
  t = t:gsub("|H.-|h%[?(.-)%]?|h", "%1") -- (a link: its text)
  t = t:gsub("|cRXP_[A-Z]+_", ""):gsub("RXP_[A-Z]+_", "") -- (RestedXP's color tags, "|cRXP_FRIENDLY_Kanati|r")
  t = t:gsub("|c%x%x%x%x%x%x%x%x", ""):gsub("|cn[%w_]+:", ""):gsub("|r", "")
  t = t:gsub("|T.-|t", ""):gsub("|A.-|a", ""):gsub("|K.-|k", ""):gsub("||", "|")
  if join then
    t = t:gsub("[ \t\r\n]+", " ")
  else
    local first
    for line in (t .. "\n"):gmatch("(.-)\n") do
      if line:find("[^ \t\r]") then first = line break end
    end
    t = first or ""
  end
  -- (spaces by hand, not %s: by the locale it can match a letter's byte, as the C runtime's under the tests)
  t = t:gsub("[ \t\r\n]+", " "):gsub("^ ?>>", ""):gsub("^ +", ""):gsub(" +$", "") -- (and RestedXP's ">>")
  if t == "" then return nil end
  if full then return t end
  -- (by characters, not bytes: the game's other languages)
  local chars = {}
  for ch in t:gmatch("[%z\1-\127\194-\244][\128-\191]*") do chars[#chars + 1] = ch end
  if #chars <= N.STEP_TEXT_MAX then return t end
  local keep = N.STEP_TEXT_MAX - 3
  local cut = keep
  for k = keep, math.floor(keep * 0.6), -1 do -- (at a word's end, when there's one near)
    if chars[k + 1] == " " then cut = k break end
  end
  -- (only ASCII spaces and marks off its end: %p, as %s, can take a letter's last byte)
  return (table.concat(chars, "", 1, cut):gsub("[ ,.;:!?%-]+$", "")) .. "..."
end

-- A guide step's stop name and the guide's own line under it (the stop's `guide`: the map pin's tooltip, "RestedXP,
-- step 89"): the step's text (N.StepText), else "<guide>: Step n" as before; `num` the step's number, or nil.
function N.GuideStopName(guide, text, num, join)
  local t = N.StepText(text, join)
  local label = num and Format(L["%s, step %s"], guide, tostring(num)) or guide
  if t then return t, label end
  return guide .. ": " .. (num and Format(L["Step %s"], tostring(num)) or L["Step"]), label
end

-- A guide's stop `d` named again as its step's text changes (the guide's text filled in after the stop was put in: a
-- quest's name from the server): only its name and guide line, no new route (the directions and the arrow name it
-- from the stop each time they're shown). True when it changed.
function N.RenameStop(d, name, guide)
  if type(d) ~= "table" or type(name) ~= "string" or (d.name == name and d.guide == guide) then return false end
  d.name, d.guide = name, guide
  Save()
  return true
end

-- Put a stop in at place `at` (1: the next one; RestedXP.lua's step). Not asked about zones too high (a guide's step).
N.GUIDE_NPC_Z = 5 -- (a guide step's NPC: within this of the step's own height, when it has one)
-- A guide step's named NPC (`targets`, RestedXP's `.target`) our data has nowhere near its point (`t` nil: none of that
-- name within Layers.GUIDE_TARGET_YD) or not at it (`t` farther than GUIDE_NPC_YD: our spot is off, or it walks about):
-- kept for this session (`N.guideMisses`, by name: the debug report's) and handed to the data volunteers
-- (Volunteers.lua's V.GuideMiss: only while volunteering, the opt-in), so the real spot, once the player targets or
-- talks to it, goes in with the next upload and the review ships it (item 279, Kooki3z 2026-12-10: "make sure we are
-- getting NPC info for these out in updates so targeting and routing to them ends up correcting itself over time").
N.guideMisses = {}
function N.GuideTargetMiss(c, targets, t)
  local Lay = ns.Layers
  if t and t.d <= (Lay and Lay.GUIDE_NPC_YD or 10) then return nil end
  local name = (t and t.name) or c.npcName
  if type(name) ~= "string" or name == "" then
    local first = targets and targets[1]
    name = first ~= nil and tostring(first) or nil
  end
  if not name then return nil end
  local kind = t and "far" or "missing"
  local key = name:lower()
  local m = N.guideMisses[key]
  if not m then
    m = { name = name, n = 0 }
    N.guideMisses[key] = m
  end
  m.kind, m.id, m.cont, m.x, m.y, m.n = kind, t and t.id or m.id, c.cont, c.x, c.y, m.n + 1
  if ns.Volunteers and ns.Volunteers.GuideMiss then
    pcall(ns.Volunteers.GuideMiss, kind, name, t and t.id, c.cont, c.x, c.y, c.rxp and "rxp" or nil)
  end
  return m
end
function N.InsertStop(d, at, force)
  if Locked(force) then return false end
  if #N.stops >= N.MAX_STOPS then return false end
  local c = Copy(d) -- (a guide's step: not snapped, StopSnap.Spot; its NPC's spot put on it below)
  local npcText = d.npcText -- (a guide step's whole text, not cut: to find its NPC by; not kept on the stop)
  if c.guideIcon == nil and N.IsGuideStop(c) and N.GuideCastIcon then
    -- (a guide's step that casts a spell or uses an item there: its icon by the step's name, item 280)
    c.guideIcon = N.GuideCastIcon(d.castSpell, d.castItem, npcText or c.name) or nil
  end
  -- (a guide's step at an NPC: the stop is that NPC's spot and height, Layers.GuideNpc (the one its text names, else the
  -- nearest, within GUIDE_NPC_YD), its name kept the step's. Kooki3z 2026-11-30: "if the step is to go to a NPC and its
  -- X, Y matches our data then route to the NPC instead so we know height". Else one named in its text nearer still:
  -- that NPC's, for the Target button; Layers.AttachNpc)
  if (c.rxp or c.zygor or c.polestar or c.questify or c.apr or c.openxp or c.flowup or c.guidelime or c.dugi or c.guideAhead) and ns.Layers and ns.Layers.AttachNpc then
    local Lay = ns.Layers
    local targets = type(d.npcTargets) == "table" and d.npcTargets[1] and d.npcTargets or nil -- (not kept on the stop)
    local n
    if targets and Lay.GuideTargetNpc then
      -- (the guide says whom to target, RestedXP's `.target`: only that NPC, never the nearest other; item 279,
      -- Layers.GuideTargetNpc. Not found near: the step's own point, the Target button by the name alone, and the
      -- miss noted for the data volunteers' review, N.GuideTargetMiss)
      local t = c.x and c.cont and Lay.GuideTargetNpc(c.cont, c.x, c.y, targets)
      if t and t.d <= Lay.GUIDE_NPC_YD then
        n = t
      elseif t then
        c.npcId, c.npcName = t.id, t.name
      else
        local first = targets[1]
        c.npcName = type(first) == "string" and not first:find("^%d+$") and first or nil
        c.npcTarget = c.npcName and true or nil -- (GPSFrame's Target button: by its name, no creature id known)
      end
      N.GuideTargetMiss(c, targets, t)
    else
      n = Lay.GuideNpc and c.x and c.cont and Lay.GuideNpc(c.cont, c.x, c.y, npcText or c.name)
    end
    -- (not one on another floor than the step's own known height: a guard on the walk over Undercity's Royal Quarter)
    if targets and not n then
      -- (its NPC set above, or none known: nothing else looked for)
    elseif n and n.z and not (c.z and math.abs(n.z - c.z) > N.GUIDE_NPC_Z) then
      c.x, c.y, c.z, c.npcId, c.npcName = n.x, n.y, n.z, n.id, n.name
      if Geo.Base(n.cont) == Geo.Base(c.cont) then c.cont = n.cont end -- (down in Undercity: its level)
    elseif targets then
      c.npcId, c.npcName = n.id, n.name -- (the guide's NPC on another floor, or its height unknown: the point stays)
    else
      Lay.AttachNpc(c, npcText or c.name, true)
    end
  end
  c.icon = c.icon or N.NextMarker(N.stops)
  table.insert(N.stops, math.max(1, math.min(at or 1, #N.stops + 1)), c)
  Changed()
  return true
end

-- Order for a loop through points { x, y } starting nearest (px, py): nearest-next, then
-- 2-opt on the closed loop (straight distances: the points are close together, one area).
-- (1.4.10, Kooki3z on the farming build: "huge stutter when starting a large farming route". The 2-opt copied the
-- whole loop and measured it again for every pair, n^3 a round: 60 nodes were ~90 ms in one frame. Now each pair is
-- weighed by the four distances it changes (from a table made once) and the stretch reversed in place: the same
-- loops, a fraction of the work; and in a background job (N.SetLoop, R.Background) it pauses at each slice's end.)
function N.LoopDist(pts)
  local n, dm = #pts, {}
  for i = 1, n do
    local a, row = pts[i], {}
    for j = 1, n do
      local b = pts[j]
      row[j] = math.sqrt((a.x - b.x) ^ 2 + (a.y - b.y) ^ 2)
    end
    dm[i] = row
    local R = ns.Router
    if i % 8 == 0 and R and R.SliceOver and R.SliceOver() then coroutine.yield() end
  end
  return dm
end
-- Nearest-next from (px, py): the loop's first draft (cheap, n^2).
function N.LoopGreedy(pts, px, py)
  local n = #pts
  local used, order = {}, {}
  local cx, cy = px, py
  for k = 1, n do
    local best, bd
    for i = 1, n do
      if not used[i] then
        local p = pts[i]
        local di = (p.x - cx) ^ 2 + (p.y - cy) ^ 2
        if not bd or di < bd then best, bd = i, di end
      end
    end
    used[best], order[k] = true, best
    cx, cy = pts[best].x, pts[best].y
  end
  return order
end
N.LOOP_DENSE_MAX = 150 -- (up to this many points: the distance table and every pair; more: the near ones only)
N.LOOP_NEAR = 8 -- (a big loop's 2-opt: each point's nearest this many, the only moves weighed)
function N.LoopPause(i, every)
  local R = ns.Router
  if i % every == 0 and R and R.SliceOver and R.SliceOver() then coroutine.yield() end
end
function N.LoopOrder(pts, px, py)
  local n = #pts
  if n < 2 then return { 1 } end
  if n > N.LOOP_DENSE_MAX then return N.LoopOrderBig(pts, px, py) end
  local order = N.LoopGreedy(pts, px, py)
  local dm = N.LoopDist(pts)
  -- (positions a..b of the loop reversed: the edges (a-1, a) and (b, b+1) become (a-1, b) and (a, b+1); a = 1 and
  -- b = n is the whole loop turned round, no shorter)
  local improved, rounds = true, 0
  while improved and rounds < 50 do
    improved, rounds = false, rounds + 1
    for a = 1, n - 1 do
      local pa = order[a == 1 and n or a - 1]
      for b = a + 1, n do
        if not (a == 1 and b == n) then
          local oa, ob, nb = order[a], order[b], order[b == n and 1 or b + 1]
          local delta = dm[pa][ob] + dm[oa][nb] - dm[pa][oa] - dm[ob][nb]
          if delta < -1e-6 then
            local i, j = a, b
            while i < j do
              order[i], order[j] = order[j], order[i]
              i, j = i + 1, j - 1
            end
            improved = true
          end
        end
      end
      N.LoopPause(a, 4)
    end
  end
  -- (the shortening reverses stretches of the loop, its first stop with them: Kooki3z, 2026-11-19, a loop round
  -- Hillsbrad's Headland started ~1k yd away with nodes all round. The loop the same length from any of its stops: it
  -- starts again at the one nearest the player, going the way whose next stop is nearer)
  return N.LoopFrom(pts, order, px, py, dm)
end

-- The points in grid cells about `per` points each: { size, cells = { [key] = { i, ... } } }, key = cx * 65536 + cy.
function N.LoopGrid(pts, per)
  local n = #pts
  local x0, y0, x1, y1 = math.huge, math.huge, -math.huge, -math.huge
  for i = 1, n do
    local p = pts[i]
    if p.x < x0 then x0 = p.x end
    if p.x > x1 then x1 = p.x end
    if p.y < y0 then y0 = p.y end
    if p.y > y1 then y1 = p.y end
  end
  local size = math.max(1, math.sqrt(math.max(1, (x1 - x0) * (y1 - y0)) * (per or 2) / n))
  local g = { size = size, x0 = x0, y0 = y0, cells = {}, span = math.floor(math.max(x1 - x0, y1 - y0) / size) + 2 }
  for i = 1, n do
    local p = pts[i]
    local k = math.floor((p.x - x0) / size) * 65536 + math.floor((p.y - y0) / size)
    local c = g.cells[k]
    if not c then
      c = {}
      g.cells[k] = c
    end
    c[#c + 1] = i
    N.LoopPause(i, 64)
  end
  return g
end
-- Nearest-next from (px, py) over the grid (rings of cells round the last point till none nearer can be): n log n-ish,
-- not n^2. Takes the points out of `g` as it goes.
function N.LoopGridGreedy(pts, g, px, py)
  local n, order, size, cells = #pts, {}, g.size, g.cells
  local cx, cy = px, py
  for k = 1, n do
    local gx, gy = math.floor((cx - g.x0) / size), math.floor((cy - g.y0) / size)
    local best, bd, bc, bj
    local function Cell(ix, iy)
      local c = cells[ix * 65536 + iy]
      if c then
        for j = 1, #c do
          local p = pts[c[j]]
          local d = (p.x - cx) ^ 2 + (p.y - cy) ^ 2
          if not bd or d < bd then best, bd, bc, bj = c[j], d, c, j end
        end
      end
    end
    local r = 0
    while true do
      -- (ring r's cells only, its edge: the last few points far apart walked out ring by ring)
      if r == 0 then
        Cell(gx, gy)
      else
        for ix = gx - r, gx + r do
          Cell(ix, gy - r)
          Cell(ix, gy + r)
        end
        for iy = gy - r + 1, gy + r - 1 do
          Cell(gx - r, iy)
          Cell(gx + r, iy)
        end
      end
      -- (none nearer than a found one can be past ring r; far from the points: up to the grid's own reach)
      if bd and bd <= (r * size) ^ 2 then break end
      r = r + 1
      if r > g.span then break end
      N.LoopPause(r, 8)
    end
    order[k] = best
    bc[bj] = bc[#bc]
    bc[#bc] = nil
    cx, cy = pts[best].x, pts[best].y
    N.LoopPause(k, 16)
  end
  return order
end
-- A big loop's order: nearest-next over a grid, then 2-opt with each point's LOOP_NEAR nearest only (a move joins a
-- point to one of them), the shorter side of the loop reversed; rounds till none shortens it (at most 50). Pauses at
-- each slice's end in a background job (N.SetLoop's).
function N.LoopOrderBig(pts, px, py)
  local g = N.LoopGrid(pts, 2)
  local order = N.LoopGridGreedy(pts, g, px, py)
  -- (by the straight line here, quick; then by walking cost, N.LoopRefine)
  N.LoopImprove(pts, order, function(i, j)
    local a, b = pts[i], pts[j]
    return math.sqrt((a.x - b.x) ^ 2 + (a.y - b.y) ^ 2)
  end)
  return N.LoopFrom(pts, order, px, py)
end
-- Each point's nearest LOOP_NEAR by the straight line (from a grid, the cells round it): { [i] = { j, ... } }.
function N.LoopNear(pts)
  local n, K = #pts, N.LOOP_NEAR
  local g2 = N.LoopGrid(pts, 4)
  local near, size = {}, g2.size
  for i = 1, n do
    local p = pts[i]
    local gx, gy = math.floor((p.x - g2.x0) / size), math.floor((p.y - g2.y0) / size)
    local list = {}
    local r = 1
    while true do
      list = {}
      for ix = gx - r, gx + r do
        for iy = gy - r, gy + r do
          local c = g2.cells[ix * 65536 + iy]
          if c then
            for j = 1, #c do
              if c[j] ~= i then list[#list + 1] = c[j] end
            end
          end
        end
      end
      if #list >= K or r >= 6 then break end
      r = r + 1
    end
    local di = {}
    for _, j in ipairs(list) do di[j] = (pts[j].x - p.x) ^ 2 + (pts[j].y - p.y) ^ 2 end
    table.sort(list, function(a, b) return di[a] < di[b] end)
    for j = #list, K + 1, -1 do list[j] = nil end
    near[i] = list
    N.LoopPause(i, 2)
  end
  return near
end
-- The walking cost between points i and j of a loop, not the straight line (Kooki3z 2026-12-10, The Barrens' hills:
-- "seem the farming loop is just straight lines an doesn't consider the actual route"; neighbors picked across a
-- cliff): the leg's own route's yards once worked out (FarmLegs.lua); else the terrain grid's cost of the straight
-- line (Passability.SegmentCost: its swims dearer); a line it closes (a cliff face, a wall, rocks on the way) the
-- terrain grid's own search between the two (FarmLegs' FL.WalkCost, kept for the session), none found LOOP_BLOCKED
-- times its yards and more. Each pair worked out once. In a background job only (N.LoopRefine): a search pauses.
N.LOOP_BLOCKED = { 4, 150 } -- (no way found: its yards times [1], plus [2])
N.LOOP_SEARCH_YD = 300 -- (a blocked line longer than this: not searched, its yards times LOOP_FAR_BLOCKED; the 2-opt's
-- far pairs are never joined anyway, and a search across a zone is long)
N.LOOP_FAR_BLOCKED = 1.5
N.LOOP_NO_WAY = { 10, 2000 } -- (a leg with no way found, FarmLegs' FL.IsFailed: its yards times this, plus this)
N.LOOP_SEARCHES = 6 -- (searches at most a point of the loop, a refine: the rest as LOOP_FAR_BLOCKED)
function N.LoopCostFn(pts)
  local memo, n = {}, #pts
  local searches = N.LOOP_SEARCHES * n
  local P, FL = ns.Passability, ns.FarmLegs
  return function(i, j)
    if i > j then i, j = j, i end
    local k = i * (n + 1) + j
    local c = memo[k]
    if c then return c end
    local a, b = pts[i], pts[j]
    local straight = math.sqrt((a.x - b.x) ^ 2 + (a.y - b.y) ^ 2)
    c = FL and FL.Len and FL.Len(a, b)
    -- (a leg the grid found no way for: dear, the order goes round by others, never along its straight line)
    if not c and FL and FL.IsFailed and FL.IsFailed(a, b) then c = straight * N.LOOP_NO_WAY[1] + N.LOOP_NO_WAY[2] end
    -- (an end down in a cave: the land's grid doesn't know its walls, so not its straight line's cost; the cave's floor
    -- and ways in, FL.WalkCost, as a closed line's. Drywhisker Gorge's kobold cave, 1.4.11)
    local cave = FL and FL.NodeCave and (FL.NodeCave(a) or FL.NodeCave(b))
    if not c and a.cont == b.cont and P and P.SegmentCost then
      local sc = not cave and P.SegmentCost(a.cont, a.x, a.y, b.x, b.y)
      if sc then
        c = math.max(straight, sc)
      elseif FL and FL.WalkCost and straight <= N.LOOP_SEARCH_YD and (searches > 0 or FL.HasWalkCost(a, b)) then
        if not FL.HasWalkCost(a, b) then searches = searches - 1 end
        c = FL.WalkCost(a, b) or (straight * N.LOOP_BLOCKED[1] + N.LOOP_BLOCKED[2])
      else
        c = straight * N.LOOP_FAR_BLOCKED
      end
    end
    c = c or straight
    memo[k] = c
    return c
  end
end
-- 2-opt from `order` (changed in place), each point joined only to one of its nearest (N.LoopNear) by cost `d` (N.LoopCostFn);
-- the shorter side of the loop reversed; rounds till none shortens it (at most 50). Pauses at each slice's end in a
-- background job.
function N.LoopImprove(pts, order, d, near)
  local n = #pts
  if n < 4 then return order end
  near = near or N.LoopNear(pts)
  local sorted = {}
  local function Near(a) -- (its nearest by cost, cheapest first: none further on joins cheaper)
    if not sorted[a] then
      local list = near[a]
      local c = {}
      for _, j in ipairs(list) do c[j] = d(a, j) end
      table.sort(list, function(x, y) return c[x] < c[y] end)
      sorted[a] = true
    end
    return near[a]
  end
  local pos = {}
  for k = 1, n do pos[order[k]] = k end
  local function Reverse(i, j) -- (positions i..j, cyclic, i before j going forward: the shorter side turned)
    local len = (j - i) % n + 1
    if len * 2 > n then i, j, len = j % n + 1, (i - 2) % n + 1, n - len end
    for _ = 1, math.floor(len / 2) do
      local a, b = order[i], order[j]
      order[i], order[j] = b, a
      pos[b], pos[a] = i, j
      i, j = i % n + 1, (j - 2) % n + 1
    end
  end
  local improved, rounds, steps = true, 0, 0
  while improved and rounds < 50 do
    improved, rounds = false, rounds + 1
    for a = 1, n do
      local ia = pos[a]
      local sa = order[ia % n + 1]
      local dsa = d(a, sa)
      for _, c in ipairs(Near(a)) do
        local dac = d(a, c)
        if dac >= dsa then break end
        local ic = pos[c]
        local sc = order[ic % n + 1]
        if c ~= sa and sc ~= a then
          local delta = dac + d(sa, sc) - dsa - d(c, sc)
          if delta < -1e-6 then
            Reverse(ia % n + 1, ic) -- (a, c ... sa, sc: a joined to c, sa to sc)
            improved = true
            ia = pos[a]
            sa = order[ia % n + 1]
            dsa = d(a, sa)
          end
        end
      end
      steps = steps + 1
      N.LoopPause(steps, 4)
    end
    -- (then a run of 1 to OR_OPT_MAX points moved, either way round, between two others near it: 2-opt alone leaves a
    -- node or two visited on the way back, the loop doubling back over the same ground. Kooki3z 2026-12-11 by Northfold
    -- Manor: "there seems to be backtracking here ... how is the red line I drew not the faster path?". His Arathi
    -- iron and tin, 172 nodes, by walking cost: 75.2k yd with 2-opt alone, 67.4k with these)
    if not improved and rounds < 50 then
      for len = 1, N.OR_OPT_MAX do
        for a = 1, n do
          if n - len < 3 then break end
          local i = pos[a]
          local e = order[(i + len - 2) % n + 1]
          local p, q = order[(i - 2) % n + 1], order[(i + len - 1) % n + 1]
          local gain = d(p, a) + d(e, q) - d(p, q)
          local inRun = {}
          for k = 0, len - 1 do inRun[order[(i + k - 1) % n + 1]] = true end
          local best, bc, bcn, flip = nil, nil, nil, false
          for _, ends in ipairs({ a, e }) do
            for _, c in ipairs(Near(ends)) do
              if d(ends, c) >= gain then break end
              if not inRun[c] then
                for _, side in ipairs({ 0, -1 }) do -- (between c and the one after it, or the one before)
                  local x = side == 0 and c or order[(pos[c] - 2) % n + 1]
                  local y = order[pos[x] % n + 1]
                  if not inRun[x] and not inRun[y] and not (x == p and y == q) then
                    local add1 = d(x, a) + d(e, y) - d(x, y)
                    local add2 = d(x, e) + d(a, y) - d(x, y)
                    local add, f = add1, false
                    if add2 < add1 then add, f = add2, true end
                    if add < gain - 1e-6 and (not best or add < best) then best, bc, bcn, flip = add, x, y, f end
                  end
                end
              end
            end
          end
          if best then
            local run, rest = {}, {}
            for k = 0, len - 1 do run[#run + 1] = order[(i + k - 1) % n + 1] end
            if flip then
              for k = 1, math.floor(#run / 2) do run[k], run[#run + 1 - k] = run[#run + 1 - k], run[k] end
            end
            for k = 1, n do
              local v = order[k]
              if not inRun[v] then
                rest[#rest + 1] = v
                if v == bc then for _, r in ipairs(run) do rest[#rest + 1] = r end end
              end
            end
            for k = 1, n do
              order[k] = rest[k]
              pos[rest[k]] = k
            end
            improved = true
          end
          steps = steps + 1
          N.LoopPause(steps, 4)
        end
      end
    end
  end
  return order
end
N.OR_OPT_MAX = 3 -- (the most points moved at once by LoopImprove's second pass)
-- A loop's first order, at once (a big loop's, shortened after in the background): round the points' middle by the
-- angle, from the one nearest (px, py). n log n; a star more than a loop, for the few moments it shows.
function N.LoopRough(pts, px, py)
  local n, mx, my = #pts, 0, 0
  for i = 1, n do mx, my = mx + pts[i].x, my + pts[i].y end
  mx, my = mx / n, my / n
  local ang, order, atan2 = {}, {}, math.atan2 or math.atan
  for i = 1, n do
    ang[i] = atan2(pts[i].y - my, pts[i].x - mx)
    order[i] = i
  end
  table.sort(order, function(a, b) return ang[a] < ang[b] end)
  return N.LoopFrom(pts, order, px, py)
end

-- `order` turned to start at the point nearest (px, py), going the way whose next point is nearer.
function N.LoopFrom(pts, order, px, py, dm)
  local n = #order
  local function d(i, j)
    if dm then return dm[i][j] end
    return math.sqrt((pts[i].x - pts[j].x) ^ 2 + (pts[i].y - pts[j].y) ^ 2)
  end
  local k0, bd = 1, nil
  for k = 1, n do
    local p = pts[order[k]]
    local dk = (p.x - px) ^ 2 + (p.y - py) ^ 2
    if not bd or dk < bd then k0, bd = k, dk end
  end
  local fwd = d(order[k0], order[k0 % n + 1]) <= d(order[k0], order[(k0 - 2) % n + 1])
  local out = {}
  for j = 0, n - 1 do
    out[j + 1] = order[fwd and ((k0 - 1 + j) % n + 1) or ((k0 - 1 - j) % n + 1)]
  end
  return out
end

-- A loop of more than this many nodes is first set in a rough order (N.LoopRough: round its middle, from the nearest),
-- the route starting at once to that nearest one only (N.PlannedStops while planning: the legs after it worked out
-- once, in the final order), and shortened in a background job (R.Background, its slices); fewer: shortened at once
-- (~3 ms at 60).
N.LOOP_BACKGROUND_MIN = 60
N.loopSeq = 0
function N.LoopPlanning() return N.loopPlanning ~= nil end
function N.LoopStops(nodes, order, old)
  local stops = {}
  -- (a big loop's: as they are, made ready (Copy: on walkable ground, their heights guessed, ~10k instructions each) only
  -- as they come up, N.PrepareLoopStops; 1,200 at once were ~80 ms)
  -- (a small one too in the game, N.LoopPrepLater: Kooki3z's 33 Arathi nodes made ready at once on Start Farming were
  -- 20.7M Lua instructions in that one frame, StopSnap decoding the world grid's tiles; StutterAlert's 250 ms hitch,
  -- 2026-12-11: "starting a farming loop needs to be smoother on the fps")
  local big = #order > N.LOOP_BACKGROUND_MIN
  local light = big or N.LoopPrepLater()
  local marks = N.MarkerOrder()
  for k, i in ipairs(order) do
    local n = nodes[i]
    local c = old and old[i] or (light and { x = n.x, y = n.y, cont = n.cont, name = n.name } or Copy(n))
    c.icon = marks[(k - 1) % #marks + 1] -- (N.MarkerFor's)
    c.loopIdx = big and i or nil -- (its node in `nodes`: N.LoopPlanned)
    stops[k] = c
  end
  return stops
end
-- A loop's next stops (those routed, and one more) made ready (Copy), each once: from Changed, so before the route is
-- worked out and saved.
-- A small loop's stops all made ready (N.PrepareLoopStops, in the game in the background): its legs are searched only
-- then, from their walkable spots; one still in a cave's rock searched for ages and held the Router's queue. A big
-- loop's, and outside the game's way, always.
function N.LoopStopsReady()
  for _, d in ipairs(N.stops) do
    if not N.StopReady(d) then return false end
  end
  return true
end
function N.StopReady(d)
  if not d or d.loopReady or d.snapped or #N.stops > N.LOOP_BACKGROUND_MIN then return true end
  return not N.LoopPrepLater()
end
-- Whether a loop's stops are made ready in the background (the game's way: the Router's background jobs), not at once.
function N.LoopPrepLater()
  local R = ns.Router
  return (R and R.Background and not R.SYNC_WALKS) and true or false
end
function N.PrepareLoopStops()
  local stops = N.stops
  if #stops <= N.LOOP_BACKGROUND_MIN and not N.LoopPrepLater() then return end
  local R = ns.Router
  local routed = math.min(#stops, 2 + N.LOOP_AHEAD)
  if not (R and R.Background and not R.SYNC_WALKS) then
    for k = 1, routed do
      local d = stops[k]
      if not d.loopReady then
        local c = Copy(d)
        c.loopReady, c.loopIdx = true, d.loopIdx
        stops[k] = c
      end
    end
    return
  end
  -- (in the game: in a background job, a few more than those routed, so a stop is ready before the route reaches it.
  -- Copy snaps it onto the world grid's walkable ground (StopSnap), and a tile decoded the first time there was ~2.8M
  -- Lua instructions in the frame a node was reached (the zone frame budget's, world routing on); the job pauses in
  -- the decoding. Kooki3z's standing rule: smooth frames over load time. Those routed already made ready: the route
  -- worked out again for them, Changed)
  if N.loopPrepSeq == N.loopSeq then return end
  local list = {}
  -- (a small loop's every stop in the end, LOOP_PREP_BATCH a job in its order: a leg and a stretch of the route wait
  -- for their own two, FarmLegs' FL.Step and N.PlannedStops, N.StopReady)
  local small = #stops <= N.LOOP_BACKGROUND_MIN
  local upto = small and #stops or math.min(#stops, routed + N.LOOP_PREP_SPARE)
  for k = 1, upto do
    if not stops[k].loopReady and not (small and #list >= N.LOOP_PREP_BATCH) then list[#list + 1] = stops[k] end
  end
  if #list == 0 then return end
  local seq = N.loopSeq
  N.loopPrepSeq = seq
  local function Free() if N.loopPrepSeq == seq then N.loopPrepSeq = nil end end
  local ok = pcall(R.Background, "farmprep:" .. seq .. ":" .. tostring(list[1]), function()
    local out = {}
    for i, d in ipairs(list) do
      local c = Copy(d)
      c.loopReady, c.loopIdx = true, d.loopIdx
      out[i] = c
    end
    return out
  end, function(out)
    Free()
    if N.loopSeq ~= seq or type(out) ~= "table" then return end
    local again
    for i, d in ipairs(list) do
      for k = 1, small and #N.stops or math.min(#N.stops, routed + N.LOOP_PREP_SPARE + 2) do
        if N.stops[k] == d then
          N.stops[k] = out[i]
          if k <= routed then again = true end
          break
        end
      end
    end
    if again or small then Changed() else N.PrepareLoopStops() end
  end, small and "now" or nil, not small or nil, Free) -- (a small loop's ahead of every job: its legs and route wait
  -- on it, and a long search already going (another route's) held it for minutes)
  if not ok then Free() end
end
N.LOOP_PREP_SPARE = 3 -- (a loop's stops made ready past those routed: the next ones in when a node's reached)
N.LOOP_PREP_BATCH = 3 -- (a small loop's stops made ready a job: its legs routed as they're ready)
-- The shortened order in (a background job's done): the loop the same nodes still, its stops set in the new order from
-- the stop it's going to now (the arrival's turning kept), the way round whose next stop is nearer. Whether it went in.
-- (`refine`: N.LoopRefine's, the order by walking cost on a loop already planned: only while it's still that loop)
function N.LoopPlanned(seq, nodes, order, refine)
  if refine then
    if N.loopSeq ~= seq or N.loopPlanning then return false end
  else
    if N.loopPlanning ~= seq then return false end
    N.loopPlanning = nil
    if ns.Farm and ns.Farm.OnPlanned then ns.Farm.OnPlanned() end
  end
  if not (N.loop and order and #order == #N.stops) then return false end
  -- (each stop's node: its `loopIdx`, N.LoopStops'; else by its key)
  local at
  local function Idx(d)
    if d.loopIdx and nodes[d.loopIdx] then return d.loopIdx end
    if not at then
      at = {}
      for i, n in ipairs(nodes) do at[N.NodeKey(n)] = i end
    end
    return at[N.NodeKey(d)]
  end
  local next = N.stops[1] and Idx(N.stops[1])
  if not next then return false end
  local pos
  for k, i in ipairs(order) do
    if i == next then pos = k end
  end
  if not pos then return false end
  local nx, ny = nodes[next].x, nodes[next].y
  local rot = N.LoopFrom(nodes, order, nx, ny)
  if rot[1] ~= next then return false end
  local same, old = true, {}
  for k, d in ipairs(N.stops) do
    local i = Idx(d)
    if i ~= rot[k] then same = false end
    if i then old[i] = d end
  end
  if same then return true end
  -- (the stops already made ready (N.PrepareLoopStops) kept, the next one's too: renumbered only, nothing worked out again)
  local stops = N.LoopStops(nodes, rot, old)
  N.stops = stops
  Changed()
  return true
end

-- The loop's order again by walking cost (N.LoopCostFn: the legs' own routes where worked out, FarmLegs.lua; else the
-- terrain grid's cost of the straight line, a cliff's line dear), from the order it has: 2-opt in a background job,
-- low, after the route's own searches. Once the loop is planned, and again (at most LOOP_REFINES times) as its legs'
-- routes come in, FL.Step. Never the loop's next stop changed: it stays first.
N.LOOP_REFINES = 3
N.loopRefines = 0
-- (`now`: FarmLegs' own call, once the legs near the player are routed; without it, only the tests' way (SYNC_WALKS))
function N.LoopRefine(now)
  if not ns.FEATURE_FARMING then return false end -- (held for 1.4.11, Core.lua: the straight line's order, as in 1.4.9)
  local R = ns.Router
  if not (N.loop and #N.stops >= 4 and not N.loopPlanning and R and R.Background) then return false end
  if not now and not R.SYNC_WALKS then return false end
  if N.loopRefines >= N.LOOP_REFINES then return false end
  N.loopRefines = N.loopRefines + 1
  local seq, nodes, order = N.loopSeq, {}, {}
  for k, d in ipairs(N.stops) do
    d.loopIdx = k
    nodes[k], order[k] = d, k
  end
  local function Run()
    N.LoopImprove(nodes, order, N.LoopCostFn(nodes))
    return order
  end
  if R.SYNC_WALKS then -- (the tests' way, routes worked out at once: at once too, when a test asks for it)
    if not N.loopRefineSync then
      N.loopRefines = N.loopRefines - 1
      return false
    end
    N.LoopPlanned(seq, nodes, Run(), true)
    return true
  end
  -- (N.loopRefineBusy while it's queued: FarmLegs lets no node go meanwhile, FL.DropUnreachable)
  N.loopRefineBusy = true
  local ok = R.Background("farmrefine:" .. seq .. ":" .. N.loopRefines, Run, function(o)
    N.loopRefineBusy = nil
    N.LoopPlanned(seq, nodes, o, true)
  end, false, true, function() N.loopRefineBusy = nil end)
  if not ok then N.loopRefineBusy = nil end
  return true
end

-- A farming loop's stops at `list` (indexes) let go, FarmLegs' FL.DropUnreachable: no walkable way to them. The rest
-- keep their order.
-- A loop's stops for which `keep(d)` is false taken out, the next one first if it goes (FarmTarget's F.DropMet: an item's
-- target met). Not when fewer than 2 would be left. How many went.
function N.KeepLoopStops(keep)
  if not (N.loop and keep) then return 0 end
  local left = {}
  for _, d in ipairs(N.stops) do
    if keep(d) then left[#left + 1] = d end
  end
  local gone = #N.stops - #left
  if gone == 0 or #left < 2 then return 0 end
  N.stops = left
  N.reorderDue = nil
  Changed()
  return gone
end
function N.DropLoopStops(list)
  if not (N.loop and list and #list > 0) then return end
  table.sort(list, function(a, b) return a > b end)
  for _, i in ipairs(list) do
    if i > 1 and N.stops[i] then table.remove(N.stops, i) end
  end
  N.loop = #N.stops > 1
  Changed()
end

-- A node within reach of the other faction's guards or an elite area avoided (Router's R.HostileAt: the same rules and
-- options as every route, "Avoid the other faction's guards", "Avoid elite enemy areas" and its levels). Kooki3z
-- 2026-12-11, Horde in Arathi: "farming loops are still subject to avoiding elite/enemy faction areas, same routing as
-- usual"; his loop went into Refuge Pointe for its nodes. A route's legs price the guards' reach, but a stop inside a
-- town is exempt (its own way in): a loop's node there drew every leg in and out along it.
-- (`side`: R.HostileSide()'s, asked once for many: it's the faction and the options read, ~300 Lua instructions; `red`:
-- R.RedZones()'s, `here` the zone the player's in, exempt as a route's start zone is)
-- And a node in a zone too high for the player (Router's R.RedZones: "Avoid zones too high", the same levels a route
-- prices; the coordinator's follow-up to Kooki3z's report, 2026-12-11). The player's own zone never counts, as a
-- route's start never does: a zone farmed on purpose keeps its nodes.
function N.FarmNodeAvoided(n, side, red, here)
  local R = ns.Router
  if not (n and n.x and R) then return false end
  if side == nil and R.HostileSide then side = R.HostileSide() or false end
  if red == nil then red, here = N.FarmRedZones() end
  local cont = n.cont
  if ns.Hostile and not ns.Hostile[cont] and Geo.Base then cont = Geo.Base(cont) end
  if red and R.ZoneAt then
    local z = R.ZoneAt(cont, n.x, n.y)
    if z and z ~= 0 and red[z] and z ~= here then return true end
  end
  if side and R.HostileAt and ns.Hostile then return R.HostileAt(cont, n.x, n.y, side) and true or false end
  return false
end
-- The zones too high (R.RedZones, nil when none or the option's off) and the player's own zone.
function N.FarmRedZones()
  local R = ns.Router
  local red = R and R.RedZones and R.RedZones() or false
  if not red then return false, nil end
  local px, py, cont = Geo.PlayerWorld()
  if cont and ns.Zones and not ns.Zones[cont] and Geo.Base then cont = Geo.Base(cont) end
  return red, px and cont and R.ZoneAt(cont, px, py) or nil
end
-- `nodes` less those avoided (N.FarmNodeAvoided), said in the debug log; all of them when none would be left.
function N.FarmNodesAllowed(nodes)
  local allowed, out = {}, 0
  local R = ns.Router
  local side = R and R.HostileSide and R.HostileSide() or false
  local red, here = N.FarmRedZones()
  if not (side or red) then return nodes, 0 end
  for _, n in ipairs(nodes) do
    if N.FarmNodeAvoided(n, side, red, here) then out = out + 1 else allowed[#allowed + 1] = n end
  end
  if out == 0 or #allowed == 0 then return nodes, 0 end
  if ns.Debug and ns.Debug.Log then
    ns.Debug.Log("farm loop nodes avoided", { avoided = out, allowed = #allowed,
      why = "the other faction's guards, an elite area or a zone too high" })
  end
  return allowed, out
end
function N.SetLoop(nodes, px, py)
  N.loopRefineBusy = nil
  if Locked() then return false end
  local avoided
  nodes, avoided = N.FarmNodesAllowed(nodes)
  N.loopAvoided = avoided -- (how many were left out: the tests and the debug dump)
  px, py = px or nodes[1].x, py or nodes[1].y
  if #nodes > N.MAX_LOOP_STOPS then
    local near = {}
    for i = 1, #nodes do near[i] = nodes[i] end
    local function d2(a) return (a.x - px) ^ 2 + (a.y - py) ^ 2 end
    table.sort(near, function(a, b) return d2(a) < d2(b) end)
    nodes = {}
    for i = 1, N.MAX_LOOP_STOPS do nodes[i] = near[i] end
  end
  local R = ns.Router
  local bg = #nodes > N.LOOP_BACKGROUND_MIN and R and R.Background and not R.SYNC_WALKS
  N.loopSeq = N.loopSeq + 1
  N.loopRefines = 0
  N.loopPlanning = nil
  local order = bg and N.LoopRough(nodes, px, py) or N.LoopOrder(nodes, px, py)
  N.PlayerEdit()
  N.stops = N.LoopStops(nodes, order)
  N.loop, N.keepOrder = #N.stops > 1, false
  N.farmAllCool = nil
  -- ("Planning the loop..." on the progress bar till it's in: FarmSession's F.Progress, N.LoopPlanning)
  if bg and N.loop then N.loopPlanning = N.loopSeq end
  if N.loop and ns.Farm then ns.Farm.Start(#N.stops) end -- (a new farming session: the progress bar, FarmSession.lua)
  if bg and N.loop then
    local seq, mine = N.loopSeq, {}
    for i, n in ipairs(nodes) do mine[i] = n end
    R.Background("farmloop:" .. seq, function() return N.LoopOrder(mine, px, py) end,
      function(o)
        N.LoopPlanned(seq, mine, o)
        if N.loopSeq == seq then N.LoopRefine() end -- (then by walking cost)
      end, true, nil,
      function() if N.loopPlanning == seq then N.loopPlanning = nil end end)
  end
  N.FarmSkipCooling() -- (Skip nodes reached in the last 10 minutes: on from the next one ready)
  Changed()
  if not bg and N.loop then N.LoopRefine() end -- (by walking cost: in the background)
end

-- A node into a running farming loop (1.4.10, item 246: a farming target's loop, a node found gone; FarmTarget.lua's
-- F.Extend): where it lengthens the loop least, never before the next stop; at most MAX_LOOP_STOPS. Whether it went in.
function N.AddLoopStop(node)
  if not (N.loop and node and node.x and #N.stops >= 2 and #N.stops < N.MAX_LOOP_STOPS) then return false end
  local function d(a, b) return math.sqrt((a.x - b.x) ^ 2 + (a.y - b.y) ^ 2) end
  local n, best, bc = #N.stops, nil, nil
  for k = 2, n + 1 do -- (between stop k-1 and stop k, the last one closing the loop)
    local a, b = N.stops[k - 1], N.stops[k <= n and k or 1]
    local c = d(a, node) + d(node, b) - d(a, b)
    if not bc or c < bc then best, bc = k, c end
  end
  local c = Copy(node)
  c.icon = N.MarkerFor(n + 1)
  table.insert(N.stops, best, c)
  Changed()
  return true
end

-- Skip nodes reached in the last 10 minutes (1.4.9, Kooki3z 2026-12-06: "add a off by default 10 min timer to not route
-- to a farming node that was reached in the last 10 minutes"; gps.farmNodeCooldown, off by default). A farming loop's
-- node reached (its own arrival, CheckArrival's) is remembered with the time (`time()`, so a /reload or a relog keeps
-- it) in ns.db.farmReached ({ [N.NodeKey] = seconds }); for N.FarmCooldownSec() the loop passes it by, on to the next one
-- not cooling down. Every one cooling down: the one ready soonest is next, said once in chat, and reaching it before
-- it's ready doesn't count (the route waits there, no spinning round). Only on arrival and a new loop: nothing per
-- frame but the lookup at the stop reached. Off: nothing remembered, nothing skipped. Timers, not player data: entries
-- older than FARM_COOLDOWN_SEC are dropped (N.PruneFarmReached), the store never grows.
N.FARM_COOLDOWN_SEC = 600
-- (1.4.10, item 246: how long, the option "Node respawn time", gps.farmRespawnMin: one of these minutes, 10 by default)
N.FARM_RESPAWN_CHOICES = { 5, 10, 15, 20, 30 }
function N.FarmRespawnMin()
  if not ns.FEATURE_FARMING then return N.FARM_COOLDOWN_SEC / 60 end -- (held for 1.4.11, Core.lua: 1.4.9's 10 minutes)
  local m = ns.settings and ns.settings.gps and tonumber(ns.settings.gps.farmRespawnMin)
  for _, c in ipairs(N.FARM_RESPAWN_CHOICES) do
    if m == c then return c end
  end
  return N.FARM_COOLDOWN_SEC / 60
end
function N.FarmCooldownSec() return N.FarmRespawnMin() * 60 end
N.farmAllCool = nil -- (every node cooling down was said: not again until one isn't)
function N.FarmCooldownOn()
  return ns.settings ~= nil and ns.settings.gps ~= nil and ns.settings.gps.farmNodeCooldown == true
end
function N.FarmNow() return time and time() or 0 end -- (`time()`: a fixed clock, a /reload's too)
-- A node's key: its continent and spot to the yard.
function N.NodeKey(d)
  return N.NodeKeyXY(d.cont, d.x, d.y)
end
-- N.NodeKey made once a stop (N.stopKeyMemo; again if the stop moved): a zone's loop asks for 1,000+ of them at a time.
function N.StopKey(d)
  local m = N.stopKeyMemo[d]
  if not (m and m[1] == d.x and m[2] == d.y and m[3] == d.cont) then
    m = { d.x, d.y, d.cont, N.NodeKey(d) }
    N.stopKeyMemo[d] = m
  end
  return m[4]
end
function N.NodeKeyXY(cont, x, y)
  return string.format("%s:%d:%d", tostring(cont or 0), math.floor((x or 0) + 0.5), math.floor((y or 0) + 0.5))
end
function N.FarmStore(create) -- (ns.db.farmReached; `create`: made when missing)
  local db = ns.db
  if not db then return nil end
  if create and type(db.farmReached) ~= "table" then db.farmReached = {} end
  return type(db.farmReached) == "table" and db.farmReached or nil
end
-- The reached times older than the respawn time (N.FarmCooldownSec; or not times, or ahead of the clock) let go; none left, the key too.
function N.PruneFarmReached(now)
  local s = N.FarmStore()
  if not s then
    if ns.db and ns.db.farmReached ~= nil then ns.db.farmReached = nil end
    return
  end
  now = now or N.FarmNow()
  local cool = N.FarmCooldownSec()
  for k, t in pairs(s) do
    if type(t) ~= "number" or now - t >= cool or t > now + 60 then s[k] = nil end
  end
  if not next(s) then ns.db.farmReached = nil end
end
-- Seconds until stop `d` is ready again; nil when it is (or the option is off).
function N.FarmCoolLeft(d, now)
  if not (d and d.x and N.FarmCooldownOn()) then return nil end
  local s = N.FarmStore()
  local t = s and s[N.NodeKey(d)]
  if type(t) ~= "number" then return nil end
  local left = t + N.FarmCooldownSec() - (now or N.FarmNow())
  return left > 0 and left or nil
end
-- A loop's node reached: remembered (the option on).
function N.FarmReached(d)
  if not (d and d.x and N.FarmCooldownOn()) then return end
  local now = N.FarmNow()
  N.PruneFarmReached(now)
  N.FarmStore(true)[N.NodeKey(d)] = now
end
-- A node gathered out of the loop's turn (FarmSession's F.OnGather: one the route was still to go to, a stop past the
-- next): reached, as if the loop had come to it. It goes round to the end of the loop, so the route no longer goes back
-- to it this lap (its leg and its place in the directions with it), and it comes up again next lap (a node respawns),
-- its icon kept as one of the loop's. Kooki3z 2026-12-11 by Hammerfall: "once the destination is reached that route leg
-- should be cleared ... UNLESS the route is actually sending the player back to those nodes". Before, only the next
-- stop counted as reached; a node gathered further on kept its leg and the route went back for it. The next stop's own
-- gather is its arrival (CheckArrival). Whether a stop moved.
N.FARM_GATHER_YD = 12 -- (a gather this near a loop stop's node: that stop)
function N.FarmGathered(p)
  if not (N.loop and p and p.x and #N.stops > 2) then return false end
  local best, bd
  for k = 1, #N.stops do -- (the next stop nearest: its own arrival's, none moved)
    local d = N.stops[k]
    if d.x and (d.cont == p.cont or Geo.Base(d.cont) == Geo.Base(p.cont)) then
      local x, y = Geo.ToContinent(p.cont, p.x, p.y, d.cont)
      if x then
        local dd = (d.x - x) ^ 2 + (d.y - y) ^ 2
        if dd <= N.FARM_GATHER_YD ^ 2 and (not bd or dd < bd) then best, bd = k, dd end
      end
    end
  end
  if not best or best == 1 then return false end
  local d = table.remove(N.stops, best)
  N.FarmReached(d)
  N.stops[#N.stops + 1] = d
  Changed()
  return true
end
-- The loop turned on to its next node not cooling down (its order kept: those passed go round to the end). Every one
-- cooling down: the one ready soonest first, said once. Whether the stops moved (the caller's Changed()).
function N.FarmSkipCooling()
  if not (N.loop and #N.stops > 1 and N.FarmCooldownOn()) then
    N.farmAllCool = nil
    return false
  end
  local now = N.FarmNow()
  local best, soonest
  for k = 1, #N.stops do
    local left = N.FarmCoolLeft(N.stops[k], now)
    if not left then
      best, soonest = k, nil
      break
    end
    if not soonest or left < soonest then best, soonest = k, left end
  end
  if soonest then
    if not N.farmAllCool and ns.Print then
      ns.Print(Format(L["All farming nodes were reached recently. The next one is ready in %d min."],
        math.max(1, math.ceil(soonest / 60))))
    end
    N.farmAllCool = true
  else
    N.farmAllCool = nil
  end
  if best == 1 then return false end
  for _ = 1, best - 1 do table.insert(N.stops, table.remove(N.stops, 1)) end
  return true
end
-- The option turned on with a loop going: its next node one not cooling down (reached while it was on before).
function N.FarmCooldownTurnedOn()
  if N.FarmSkipCooling() then Changed() end
end

-- Only the loop's nodes while farming (1.4.10, item 246; gps.farmLoopNodesOnly, on by default): while a farming loop
-- runs, the map's herbs and ore are its own nodes only (Layers' Lay.Marks asks N.LoopNodeKeys), in the GPS window, the
-- world map and the minimap alike; the rest come back when it ends. The set is made only when the stops change
-- (Changed), never per frame, and Layers.version goes up when it differs, so the icons are gathered again.
N.loopKeys = nil -- ({ [N.NodeKey] = true } of the loop's stops; nil: no loop)
function N.FarmLoopNodesOnly()
  if not ns.FEATURE_FARMING then return false end -- (held for 1.4.11, Core.lua: every node shows, as in 1.4.9)
  return not (ns.settings and ns.settings.gps and ns.settings.gps.farmLoopNodesOnly == false)
end
-- The loop's nodes by N.NodeKey while only they show; nil when every node shows (no loop, or the option off).
function N.LoopNodeKeys()
  if not (N.loop and N.loopKeys and N.FarmLoopNodesOnly()) then return nil end
  return N.loopKeys
end
N.stopKeyMemo = setmetatable({}, { __mode = "k" }) -- [stop] = { x, y, cont, N.NodeKey }
function N.SyncLoopNodes()
  local keys
  if N.loop and #N.stops > 1 then
    keys = {}
    for _, d in ipairs(N.stops) do
      if d.x then keys[N.StopKey(d)] = true end -- (each stop's key made once: on every node reached)
    end
  end
  local old, same = N.loopKeys, (keys == nil) == (N.loopKeys == nil)
  if same and keys then
    local n = 0
    for k in pairs(keys) do
      n = n + 1
      if not old[k] then same = false break end
    end
    if same then
      for _ in pairs(old) do n = n - 1 end
      same = n == 0
    end
  end
  -- (the same keys: the same table kept, so what's made from it stays, Layers' Lay.LoopNodes)
  if same and keys and old then keys = old end
  N.loopKeys = keys
  if not N.SyncLoopCooling() then same = false end
  if not same and ns.Layers and ns.Layers.version then ns.Layers.version = ns.Layers.version + 1 end
end
-- A farming loop's nodes reached and cooling down (N.FarmCoolLeft, the respawn time's option): off the map until they
-- are due again, their icons (the map's node, the stop's marker; GPS window, world map, minimap) and their legs with
-- them. Kooki3z 2026-12-11 by Hammerfall: "once the destination is reached that route leg should be cleared and the
-- icon should clear the green check mark UNLESS the route is actually sending the player back to those nodes". A node
-- reached went round to the loop's end (CheckArrival) and kept its marker, its map icon and the legs into and out of
-- it, drawn as if the route went there next. The loop's next stop never counts (every node cooling: the one ready
-- soonest is next). With the option off a reached node is due again next lap: it stays. Worked out when the stops
-- change and when the soonest one is due again (N.Tick), never per frame. Whether the set is the same as before.
N.loopCoolKeys = nil -- ({ [N.StopKey] = true }; nil: none)
N.loopCoolUntil = nil -- (N.FarmNow() when the soonest of them is due again)
N.loopCoolSeq = 0 -- (up by one when the set changes: the loop's legs laid again, GPSFrame's G.DrawLoopLegs)
function N.SyncLoopCooling()
  local cool, soonest
  local store = N.loop and #N.stops > 1 and N.loopKeys and N.FarmCooldownOn() and N.FarmStore()
  if store and next(store) then
    -- (the few reached lately, not every stop: a zone's loop has 1,500, looked at on every node reached)
    local now, sec, first = N.FarmNow(), N.FarmCooldownSec(), N.StopKey(N.stops[1])
    for key, t in pairs(store) do
      local due = type(t) == "number" and t + sec or nil
      if due and due > now and key ~= first and N.loopKeys[key] then
        cool = cool or {}
        cool[key] = true
        if not soonest or due < soonest then soonest = due end
      end
    end
  end
  local old, same = N.loopCoolKeys, (cool == nil) == (N.loopCoolKeys == nil)
  if same and cool then
    for k in pairs(cool) do if not old[k] then same = false break end end
    for k in pairs(old) do if not cool[k] then same = false break end end
  end
  N.loopCoolKeys, N.loopCoolUntil = cool, soonest
  if not same then N.loopCoolSeq = N.loopCoolSeq + 1 end
  return same
end
-- A loop's stop reached and cooling down, not to be drawn (N.SyncLoopCooling); by its key (the map's node icons).
function N.LoopCoolKey(key)
  local c = N.loop and N.loopCoolKeys
  return c and key and c[key] or nil
end
function N.StopCooling(d)
  local c = N.loop and N.loopCoolKeys
  return c and d and d.x and d ~= N.stops[1] and c[N.StopKey(d)] or nil
end
-- The soonest one due again: back on the map (N.Tick, once a second at most).
function N.CheckLoopCooling()
  local u = N.loopCoolUntil
  if not (u and N.loop) or N.FarmNow() < u then return end
  if not N.SyncLoopCooling() then
    if ns.Layers and ns.Layers.version then ns.Layers.version = ns.Layers.version + 1 end
    if ns.GPS and ns.GPS.Redraw then pcall(ns.GPS.Redraw) end
  end
end
-- A farming loop's node down in a cave (Kooki3z 2026-12-11: "for nodes in caves, make them 50% opacity"): by its key
-- (N.NodeKey; the map's herb and ore icons, Layers' Lay.Marks), or a stop of the loop (its marker). Nil when not, or
-- not the loop's. Asked only for the icons drawn, each spot looked up once (N.caveMemo): a zone's 1,500 stops looked
-- up on every change were ~130k Lua instructions on Start Farming.
N.caveMemo = {} -- ([key] = true / false; a spot's cave doesn't change)
function N.CaveAt(cont, x, y, key)
  local m = N.caveMemo[key]
  if m ~= nil then return m end
  local FL = ns.FarmLegs
  m = (FL and FL.CaveOf and FL.CaveOf(cont, x, y)) and true or false
  N.caveMemo[key] = m
  return m
end
function N.LoopCaveKey(key, cont, x, y)
  local k = N.loop and N.loopKeys
  if not (k and key and k[key]) then return nil end
  return N.CaveAt(cont, x, y, key) or nil
end
function N.StopInCave(d)
  if not (N.loop and N.loopKeys and d and d.x) then return nil end
  local key = N.StopKey(d)
  return N.loopKeys[key] and N.CaveAt(d.cont, d.x, d.y, key) or nil
end
-- The option turned on or off: the icons gathered again.
function N.FarmLoopNodesChanged()
  if ns.Layers and ns.Layers.version then ns.Layers.version = ns.Layers.version + 1 end
  if ns.GPS and ns.GPS.Redraw then pcall(ns.GPS.Redraw) end
end

-- How many stops the route is worked out through (and drawn): a few ahead. A long list
-- (an imported guide) is routed PLAN_AHEAD stops at a time; reaching one brings in the next.
function N.PlannedStops()
  -- (a small loop's stops still being made ready, N.LoopStopsReady: the next one only, the rest once they're on walkable
  -- ground; a stretch between two still in a cave's rock was searched for ages)
  if N.loop then
    if N.loopPlanning then return 1 end
    local limit, n = math.min(#N.stops, 1 + N.LOOP_AHEAD), 1
    while n < limit and N.StopReady(N.stops[n]) and N.StopReady(N.stops[n + 1]) do n = n + 1 end
    return n
  end
  local st = ns.settings and ns.settings.gps
  local ahead = math.max(1, math.min(N.PLAN_AHEAD, math.floor(tonumber(st and st.stopsAhead) or 3)))
  return math.min(#N.stops, ahead)
end

-- A stop's icon: its own (a city location's, say), else its marker.
function N.StopIcon(d)
  return d.tex or N.ICON:format(d.icon or 1)
end

-- Whether the route is a quest route (the Sprint button): a stop made for a quest is left.
function N.OnQuestRoute()
  for _, d in ipairs(N.stops) do
    if d.questRoute then return true end
  end
  return false
end
-- Whether the route is a Quest Route the player started (GPS.QuestRoute: its stops carry `questLog`, kept over a
-- /reload), not a route to one quest whose stops are quest stops too (Route Here, the quest picked, a quest
-- double-clicked in the log or on the map, another addon's quest stops). Only that one is made again when a quest is
-- picked up or finished (the Sprint icon, "Quest route: reroute by itself"). Till 1.4.15 any quest stop counted: a
-- quest finished on a route to it made the whole Quest Route by itself (Kooki3z 2026-12-17: "shouldn't happen outside
-- a active quest route").
function N.OnWholeQuestRoute()
  for _, d in ipairs(N.stops) do
    if d.questLog then return true end
  end
  return false
end

-- The quest route's stops the player removed (asked 2026-11-12: "Remember the quest stops they've dropped from the
-- route"): { quest, turnin, name }, left out when the quest route is made again (GPS.SetQuestRoute, by N.QuestDropped).
-- Since 1.3.13 (players' request relayed by Kooki3z 2026-11-21: "when a quest is excluded via the popup, it comes up
-- again every time the route regenerates") they stay out of every later quest route, not just this run's: saved per
-- character with or without a route, kept over a /reload, a new route and the route cleared, until the player puts
-- the quest back (N.PutBackQuest: the directions' Put Back, Options > Routing > Quest Route's Put Back All) or the
-- quest leaves the log (N.ForgetQuest). A stop is matched by its quest and part (objectives or turn-in), not where it
-- is: a quest's spot moves on as its objectives are done (its next one), and a removed stop matched by place (40 yd,
-- till 1.3.12) came back there. The group quests left out on the popup are GPS.groupChoice's, saved the same way.
N.questDropped = {}
-- (a quest to pick up taken off a route, 1.4.17: not offered again this session, never saved; its quest isn't in the
-- log, so N.ForgetGoneQuests would let a saved one go at once. questID -> true)
N.pickupDropped = {}
function N.QuestDropped(d)
  if not (d and d.quest) then return false end
  if d.pickup then return N.pickupDropped[d.quest] == true end
  for _, e in ipairs(N.questDropped or {}) do
    if e.quest == d.quest and (e.turnin or false) == (d.turnin or false) then return true end
  end
  return false
end
-- The group quests' choices (GPS.groupChoice: questID -> "keep" or "leave") and the stops removed (N.questDropped)
-- saved per character (CharDB `groupChoice`, `questDropped`; the same keys as before 1.3.13, when they were kept with
-- the route only).
function N.SaveQuestChoices(cdb)
  cdb = cdb or (ns.CharDB and ns.db and ns.CharDB())
  if not cdb then return end
  local group = {}
  for id, v in pairs(ns.GPS and ns.GPS.groupChoice or {}) do
    if v == "keep" or v == "leave" then group[id] = v end
  end
  cdb.groupChoice = next(group) and group or nil
  local dropped = {}
  for _, e in ipairs(N.questDropped or {}) do
    dropped[#dropped + 1] = { quest = e.quest, turnin = e.turnin or nil, name = e.name }
  end
  cdb.questDropped = #dropped > 0 and dropped or nil
end
function N.RestoreQuestChoices(cdb)
  N.questDropped = {}
  for _, e in ipairs(type(cdb.questDropped) == "table" and cdb.questDropped or {}) do
    if type(e) == "table" and type(e.quest) == "number" then
      N.questDropped[#N.questDropped + 1] = { quest = e.quest, turnin = e.turnin == true or nil,
        name = type(e.name) == "string" and e.name or nil }
    end
  end
  local G = ns.GPS
  if G and G.groupChoice then
    for id, v in pairs(type(cdb.groupChoice) == "table" and cdb.groupChoice or {}) do
      if G.groupChoice[id] == nil and (v == "keep" or v == "leave") then G.groupChoice[id] = v end
    end
  end
end
-- Whether quest `id` is left out of quest routes: Leave Out on the popup, or a stop of it removed.
function N.QuestLeftOut(id)
  local G = ns.GPS
  if G and G.groupChoice and G.groupChoice[id] == "leave" then return true end
  for _, e in ipairs(N.questDropped or {}) do
    if e.quest == id then return true end
  end
  return false
end
-- The quests left out: { { id, name }, ... } by name (Options > Routing > Quest Route lists them).
function N.LeftOutQuests()
  local out, seen = {}, {}
  local function add(id, name)
    if seen[id] then
      if not out[seen[id]].name and name then out[seen[id]].name = name end
      return
    end
    out[#out + 1] = { id = id, name = name }
    seen[id] = #out
  end
  local G = ns.GPS
  for id, v in pairs(G and G.groupChoice or {}) do
    if v == "leave" then add(id, nil) end
  end
  for _, e in ipairs(N.questDropped or {}) do add(e.quest, not e.turnin and e.name or nil) end
  local T = ns.Layers and ns.Layers.QuestTitle
  for _, q in ipairs(out) do
    local ok, t = pcall(function() return T and T(q.id) end)
    if ok and type(t) == "string" and t ~= "" and not (ns.IsSecret and ns.IsSecret(t)) then q.name = t end
    q.name = q.name or Format(L["Quest %d"], q.id)
  end
  table.sort(out, function(a, b) return a.name < b.name end)
  return out
end
-- Quest `id` put back in quest routes (the player's choice: a group quest isn't asked about again, it's kept).
function N.PutBackQuest(id)
  local G = ns.GPS
  if G and G.groupChoice and G.groupChoice[id] == "leave" then G.groupChoice[id] = "keep" end
  for i = #(N.questDropped or {}), 1, -1 do
    if N.questDropped[i].quest == id then table.remove(N.questDropped, i) end
  end
  N.SaveQuestChoices()
end
function N.PutBackAllQuests()
  for _, q in ipairs(N.LeftOutQuests()) do N.PutBackQuest(q.id) end
end
-- Quest `id` gone from the log (turned in or abandoned): its choices let go. Not pruning the player's data (the
-- project's rule: player data is kept forever, never capped or pruned by itself): a choice about a quest no longer in
-- the log is moot, and one picked up again is asked about afresh.
function N.ForgetQuest(id)
  local G = ns.GPS
  local had = false
  if G and G.groupChoice and G.groupChoice[id] ~= nil then G.groupChoice[id], had = nil, true end
  for i = #(N.questDropped or {}), 1, -1 do
    if N.questDropped[i].quest == id then
      table.remove(N.questDropped, i)
      had = true
    end
  end
  if had then N.SaveQuestChoices() end
end
-- The same for every quest not in `ids` (the quest log's questIDs, Layers.LogQuests), for quests turned in or
-- abandoned while the addon wasn't watching. An empty log isn't taken as one: the game may not have sent it yet.
function N.ForgetGoneQuests(ids)
  if not ids or #ids == 0 then return end
  local inLog = {}
  for _, id in ipairs(ids) do inLog[id] = true end
  local G = ns.GPS
  local gone = {}
  for id in pairs(G and G.groupChoice or {}) do
    if not inLog[id] then gone[#gone + 1] = id end
  end
  for _, e in ipairs(N.questDropped or {}) do
    if not inLog[e.quest] then gone[#gone + 1] = e.quest end
  end
  for _, id in ipairs(gone) do N.ForgetQuest(id) end
end

-- Remove stop i from the route (the route is recomputed).
function N.RemoveStop(i)
  local d = N.stops[i]
  if not d then return end
  if d.questRoute and d.quest and d.pickup then
    if not N.pickupDropped[d.quest] and ns.Print then
      ns.Print(Format(L["Quest Route: %s won't be offered to pick up again this session."], d.name or "?"))
    end
    N.pickupDropped[d.quest] = true
  elseif d.questRoute and d.quest and not N.QuestDropped(d) then
    N.questDropped = N.questDropped or {}
    local list = N.questDropped
    list[#list + 1] = { quest = d.quest, turnin = d.turnin or nil, name = d.name }
    -- (said, with where to put it back: it stays out of quest routes from now on)
    if ns.Print then
      ns.Print(Format(L["Quest Route: %s stays out of your quest routes. To put it back: Options > Routing > Quest Route."], d.name or "?"))
    end
  end
  table.remove(N.stops, i)
  N.PlayerEdit()
  N.reorderDue = true -- (a quest route: the rest in order again, N.MaybeReorder)
  Changed()
end

function N.SetDestination(x, y, cont, name)
  return N.SetStops({ { x = x, y = y, cont = cont, name = name, icon = 1 } })
end

-- Changes whenever the stops do (a new route, a stop added, removed or reached).
function N.Version() return version end

function N.Clear()
  if #N.stops > 0 then N.PlayerEdit() end
  N.stops, N.loop, N.keepOrder = {}, false, false
  if ns.Lifts and ns.Lifts.ResetCosts then ns.Lifts.ResetCosts() end
  N.paused, N.pauseWatch = nil, nil
  N.redOk, N.skipLearn, N.noWalk, N.walkKept, N.riskOk, N.riskQuestion, N.riskAsking = {}, {}, {}, {}, {}, nil, nil
  N.offGridBlocks = {}
  N.hostileSaid, N.noSwim, N.swimBans, N.hostileAsking = {}, nil, {}, nil
  N.avoidUndo = {} -- (N.UndoAvoid: the last route's avoids)
  N.ResetJumps()
  if N.DropCommit then N.DropCommit("cleared") end -- (no way committed to: N.HoldWay)
  if ns.Router and ns.Router.DropBackground then ns.Router.DropBackground() end -- (its searches with it: item 82h)
  N.trip = N.trip + 1
  N.ClearSkippedRides()
  Changed()
  N.PauseShown() -- (no route: no Resume button, and the Pause button's glow gone; cleared while paused, it stayed lit
  -- on the next route's button, 2026-11-18)
end
-- The buttons that show routing paused, laid out again: the quick bar's Pause button (its place and glow) and the
-- minimap square's Resume button. (N.SetPaused does it on a change; a route cleared or replaced while paused too.)
function N.PauseShown()
  local G = ns.GPS
  if not G then return end
  if G.LayoutQuick then G.LayoutQuick() end
  if G.RefreshQuick then G.RefreshQuick() end
  if G.RefreshMinimapResume then G.RefreshMinimapResume() end
end

-- Called at login: bring back the saved stops.
function N.Restore()
  local cdb = ns.CharDB()
  N.PruneFarmReached() -- (the farming loop's node timers run out: N.FarmReached)
  local list = cdb.stops or (cdb.dest and { cdb.dest }) or {}
  N.stops = {}
  -- (a zone's farming loop: as saved, the next few made ready below, N.PrepareLoopStops; not 1,000+ Copies at login)
  local big = cdb.loop and #list > N.LOOP_BACKGROUND_MIN
  for _, d in ipairs(list) do
    if d.x and d.y and d.cont then
      local c = d
      if big then
        c = {}
        for k, v in pairs(d) do c[k] = v end
      else
        c = Copy(d)
      end
      N.stops[#N.stops + 1] = c
    end
  end
  N.loop = cdb.loop and #N.stops > 1 or false
  if N.loop then N.PrepareLoopStops() end
  N.keepOrder = cdb.keepOrder and #N.stops > 0 or false
  N.keepOrder = N.ListedOrder() -- (or its stops say so)
  N.paused = (#N.stops > 0 and (cdb.paused == "auto" or cdb.paused == "manual" or cdb.paused == "perf")) and cdb.paused or nil
  N.pauseWatch = nil
  N.redOk = {}
  for _, z in ipairs(#N.stops > 0 and cdb.redOk or {}) do N.redOk[z] = true end
  N.riskOk = {}
  for k, v in pairs(#N.stops > 0 and type(cdb.riskOk) == "table" and cdb.riskOk or {}) do N.riskOk[k] = v end
  N.hostileSaid = {}
  for _, name in ipairs(#N.stops > 0 and type(cdb.hostileSaid) == "table" and cdb.hostileSaid or {}) do
    if type(name) == "string" then N.hostileSaid[name] = true end
  end
  N.RestoreQuestChoices(cdb) -- (with or without a route since 1.3.13)
  N.skipLearn = {}
  for _, node in ipairs(#N.stops > 0 and cdb.skipLearn or {}) do N.skipLearn[node] = true end
  N.skipRides = {}
  for _, key in ipairs(#N.stops > 0 and cdb.skipRides or {}) do N.skipRides[key] = true end
  N.noSwim = (#N.stops > 0 and cdb.noSwim == true) or nil
  N.swimBans = {}
  for _, b in ipairs(N.noSwim and type(cdb.swimBans) == "table" and cdb.swimBans or {}) do
    local ok = type(b) == "table" and type(b.cont) == "number" and type(b.rows) == "table" and #b.rows % 3 == 0
    for _, v in ipairs(ok and b.rows or {}) do ok = ok and type(v) == "number" end
    local pts = ok and type(b.pts) == "table" and #b.pts % 2 == 0 and b.pts or nil
    for _, v in ipairs(pts or {}) do if type(v) ~= "number" then pts = nil break end end
    if ok then
      N.swimBans[#N.swimBans + 1] = { cont = b.cont, rows = b.rows, n = b.n, pts = pts, lifted = b.lifted == true or nil }
    end
  end
  N.RestoreJumps(#N.stops > 0 and cdb or nil)
  if next(N.skipRides) then N.FlightsChanged() end
  N.dest = N.stops[1]
  N.route, N.arrivedAt = nil, nil
  version = version + 1
  N.SyncLoopNodes() -- (a farming loop brought back: only its nodes on the map)
  if ns.Farm then ns.Farm.Sync() end -- (and its session, kept in the saved data with the stops)
end

---------------------------------------------------------------------------
-- Planning across transports (zeppelins, boats)
---------------------------------------------------------------------------

N.KIND_TRANSPORT, N.KIND_PLANNED = 2, 3 -- route segment kinds beyond Router's road/offroad
N.WALK_FACTOR = 1.35 -- straight-line yards -> expected route yards, for planning only
N.DOCK_YD = 40 -- "at the dock" radius

-- Planning a walk from (x1, y1) to (x2, y2) on `cont`: its straight yards, plus what the router
-- charges for the yards in zones too high for the player (Router.LEVEL_FACTOR each: the way round
-- them, or through at a cost), but in the zones in `exempt` (the trip's own ends: where the player
-- starts and the stop is; not a dock walked past, which would let the walk through the zone it's
-- in). Else a flight over them lost to a walk that looked short in a straight line.
-- (Sampled every PLAN_ZONE_STEP yards; the yards in each zone remembered for every pair, the exact
-- points the key — 97% of a recalculation's pairs repeat, and only the ones from the player's own spot
-- are new (the 2026-10-07 router profile; `keep` is unused now, kept for the callers). `exempt` is
-- applied after the memo, so it may differ between calls.)
N.PLAN_ZONE_STEP = 64
N.PLAN_YARDS_MAX = 20000 -- remembered pairs, then started over
-- (zone looks between looks at the background slice's clock, 1.4.12: after landing at Undercity, the route's plan and
-- its ride checks weighed each pair's line through the zones too high, ~300 looks a pair, and one slice ran 20-22 ms on
-- the slow client with no pause in them; nil: none)
N.PLAN_ZONE_BREATHE = 64
N.planLooks = 0 -- (a field: the file's main chunk is at Lua's 200 locals)
local planYards = { red = nil, n = 0 } -- [key] = { [zone] = yards }, for the zones too high now (`red`)
function N.PlanYards(cont, x1, y1, x2, y2, keep, exempt)
  local d = math.sqrt((x2 - x1) ^ 2 + (y2 - y1) ^ 2)
  -- (the way round the player's no-go areas the line crosses, NoGo.Detour: 1.4.10, #1201, the plan weighed a walk
  -- through one by its line and took the nearest flight master, then walked 4k yd round)
  local round = ns.NoGo and ns.NoGo.Detour and ns.NoGo.AnyOn(cont) and ns.NoGo.Detour(cont, x1, y1, x2, y2) or 0
  local R = ns.Router
  local red = R and R.RedZones and R.RedZones()
  if not red or not (ns.Zones and ns.Zones[Geo.Base(cont)]) then return d + round, d + round end
  if planYards.red ~= red then planYards = { red = red, n = 0 } end
  local key = cont .. ":" .. x1 .. ":" .. y1 .. ":" .. x2 .. ":" .. y2
  local zy = planYards[key]
  if not zy then
    zy = {}
    local c = Geo.Base(cont)
    local n = math.max(1, math.ceil(d / N.PLAN_ZONE_STEP))
    local every = N.PLAN_ZONE_BREATHE
    for k = 0, n - 1 do
      if every then
        N.planLooks = N.planLooks + 1
        if N.planLooks % every == 0 and R.SliceOver and ns.CanYield and ns.CanYield() and R.SliceOver() then
          coroutine.yield()
        end
      end
      local t = (k + 0.5) / n
      local z = R.ZoneAt(c, x1 + (x2 - x1) * t, y1 + (y2 - y1) * t)
      if red[z] then zy[z] = (zy[z] or 0) + d / n end
    end
    if planYards.n >= N.PLAN_YARDS_MAX then planYards = { red = red, n = 0 } end
    planYards[key], planYards.n = zy, planYards.n + 1
  end
  local extra = 0
  for z, yd in pairs(zy) do
    if not (exempt and exempt[z]) then extra = extra + yd end
  end
  return d + round + extra * (R.LEVEL_FACTOR - 1), d + round -- (and the yards with no zone counted extra: N.Plan's walks in a town)
end

-- A walk inside a town of the player's own faction (both its ends within Router.TOWN_NEAR of the town's guards,
-- Router.HostileTownsNear on the other faction's list: the guards that would flag them) isn't a walk through a zone too
-- high for the player. Theramore is in Dustwallow Marsh (35-45): reported 2026-11-27 (1.4.2), level 30 Alliance with
-- every flight known, from Ironforge to Ratchet the route flew to Booty Bay and took the boat (769 s), not Menethil's
-- boat to Theramore and its flight (609 s): the 294 yd from Theramore's dock to its flight master was paid as a walk
-- through Dustwallow, four times its yards. The walk is free of the zone's extra cost, as the trip's own ends are
-- (N.TownExempt), and the route isn't asked about for it (N.RedOnRoute). Each place's towns remembered, by its spot.
N.ownTowns = { n = 0 }
N.OWN_TOWNS_MAX = 4000
function N.OwnTowns(cont, x, y)
  local f, R = N.Faction and N.Faction(), ns.Router
  if not (f and R and R.HostileTownsNear) then return nil end
  local side = f == "A" and "H" or "A"
  local c = Geo.Base(cont)
  local key = string.format("%s:%s:%.0f:%.0f", side, tostring(c), x, y)
  local memo = N.ownTowns
  local v = memo[key]
  if v == nil then
    -- (in a frame, the towns not worked out yet: none for now, not remembered; they're worked out in the background,
    -- R.HostileTownsNow. The Shopping list's town check built them in its timer's frame a few seconds after login, 245
    -- ms on the slow client's clock; the stutter sweep, 2026-12-09)
    if R.HostileTownsNow and not R.HostileTownsNow(c, side) then return nil end
    v = R.HostileTownsNear(c, side, x, y) or false
    if memo.n >= N.OWN_TOWNS_MAX then
      memo = { n = 0 }
      N.ownTowns = memo
    end
    memo[key], memo.n = v, memo.n + 1
  end
  return v or nil
end
-- (or two of its guards' groups OWN_TOWN_WALK_YD or less apart: a town's guards aren't one group, Router.TOWN_GAP;
-- Theramore's dock and its flight master are two, 294 yd apart)
N.OWN_TOWN_WALK_YD = 400
function N.InOwnTown(cont, x1, y1, x2, y2, a, b)
  a = a or N.OwnTowns(cont, x1, y1)
  b = a and (b or N.OwnTowns(cont, x2, y2))
  if not b then return false end
  local near = (x2 - x1) ^ 2 + (y2 - y1) ^ 2 <= N.OWN_TOWN_WALK_YD ^ 2
  for t, on in pairs(a) do
    if on == true and (b[t] == true or near) then return true end
  end
  return false
end
-- The zones exempt for walk `leg` ({ cont, x1, y1, x2, y2 }): `exempt`, and when the walk is inside one of the player's
-- own towns (N.InOwnTown) the zones its ends are in too (a new set; `exempt` itself is the trip's, shared).
function N.TownExempt(leg, exempt)
  local R = ns.Router
  if not (leg and leg.x1 and R and R.ZoneAt and R.RedZones and R.RedZones()) then return exempt end
  if not N.InOwnTown(leg.cont, leg.x1, leg.y1, leg.x2, leg.y2) then return exempt end
  local c, e = Geo.Base(leg.cont), {}
  for z, on in pairs(exempt or {}) do e[z] = on end
  e[R.ZoneAt(c, leg.x1, leg.y1)], e[R.ZoneAt(c, leg.x2, leg.y2)] = true, true
  return e
end

---------------------------------------------------------------------------
-- Flight paths (Data/Flights.lua) between the flight masters this character knows
---------------------------------------------------------------------------

N.FLIGHT_SPEED = 32 -- yd/s along the flight path
N.FLIGHT_OVERHEAD = 15 -- s: talking to the flight master, taking off and landing
-- Frequent Flier (item 109): WoW Forever's own hidden passive, spell 1225490, whose client data (SpellEffect, read
-- 2026-11-26) is aura 388, the taxi's speed +20%. With it the flights' estimates are 1.2 times as fast; a recorded
-- flight time keeps the speed it was flown at (`speed`, Taxi.lua) and is scaled by the speed now (one recorded before
-- this, with no `speed`, is taken as it is: it was flown as the character flies).
N.FREQUENT_FLIER, N.FREQUENT_FLIER_SPEED = 1225490, 1.2
N.flightSpeed = { at = -math.huge, factor = 1 } -- (looked at every 5 s at most; a table: the file's locals are full)
function N.FlightSpeedFactor()
  local ff, now = N.flightSpeed, GetTime()
  if now - ff.at < 5 and now >= ff.at then return ff.factor end
  ff.at = now
  local known = N.KnownSpell and N.KnownSpell(N.FREQUENT_FLIER) or N.AuraOn and N.AuraOn(N.FREQUENT_FLIER)
  ff.factor = known and N.FREQUENT_FLIER_SPEED or 1
  return ff.factor
end
function N.ForgetFlightSpeed() N.flightSpeed.at = -math.huge end -- (the tests)
-- A recorded flight's seconds at the speed the character flies now.
function N.RecordedFlightSecs(rec)
  local secs = rec and tonumber(rec.seconds)
  if not secs then return nil end
  local at = tonumber(rec.speed)
  if at and at > 0 then secs = secs * at / N.FlightSpeedFactor() end
  return secs
end

local flightCache -- { key, masters = { [node] = { cont, x, y, name } }, trips = { [from] = { [to] = row } } }

-- A flight master's height: its shipped NPC's (Layers.FlightMasterNear; Nighthaven's ship with no flight service, so
-- any NPC by the node), else the map's ground there (N.GroundAt: the Eastern Plaguelands' towers have no NPC shipped),
-- else nil. A flight's ends carry it (the row's
-- z1, z2), so the walks to and from it start and end at its floor, not the ground under it: Thunder Bluff's wind rider
-- master is up on the bluff, 100 yd over Mulgore. Without it the walk from that landing to a stop on the bluff was
-- searched from the ground below, found no way up within the side walk's cap and weighed as never arriving, and the
-- plan lost to a walk all the way (Kooki3z 2026-11-30: from Thousand Needles to Thunder Bluff "the fastest now is no
-- flight path", or a flight to Camp Taurajo and the run up through Mulgore).
-- (the shipped NPC's height kept per spot, false for none, N.masterNpcZ: the shipped NPCs don't change in a session.
-- Each look went through every shipped NPC; the flights' table made again (Flights) looked once per flight master,
-- about 100 ms in the frame a flight was boarded, and the flight's own route looked again every redraw. Hotfix 1.4.9.2,
-- Kooki3z 2026-12-08: stutters on a flight out of Orgrimmar. A field: Nav.lua's main chunk is at Lua's 200 locals.
-- Forgotten when Layers.ShippedNpcs reads the NPCs again (a new list: the tests' own NPCs), keyed by that list)
N.masterNpcZ = {}
function N.FlightMasterZ(m)
  if not m then return nil end
  local Lay = ns.Layers
  local npcs = Lay and Lay.ShippedNpcs and (Lay.ShippedNpcs()) or false
  if N.masterNpcZFrom ~= npcs then N.masterNpcZ, N.masterNpcZFrom = {}, npcs end
  local k = tostring(m[1]) .. ":" .. tostring(m[2]) .. ":" .. tostring(m[3])
  local z = N.masterNpcZ[k]
  if z == nil and Lay and Lay.FlightMasterNear then
    local n = Lay.FlightMasterNear(m[1], m[2], m[3]) or Lay.FlightMasterNear(m[1], m[2], m[3], true)
    z = n and n.z or false
    N.masterNpcZ[k] = z
  end
  if z then return z end
  return N.GroundAt and N.GroundAt(m[1], m[2], m[3]) or nil
end

-- Flight masters (Data/Pois.lua kind 1): { [nodeID] = { cont, x, y, name, faction, en = the data's English name } };
-- cont is the city level for one down in a city (Undercity's: p[7]). The name is the game's (ns.TaxiName: in its
-- language, as the flight map and Taxi.lua's recorded flights have it), else the data's.
-- (made once and kept: again only when the points of interest, the city levels or the game's names for the masters
-- change. Made again on every call, a redraw on a flight made it five or six times, about two thirds of the redraw on
-- a slow PC for the whole flight: the 1.4.12 perf sweep. `byName`: a name, the game's or the data's, to its node, for
-- MasterNamed. Read only: the callers never change a master's row. In a block of its own: Lua's 200 locals)
local Masters
do
local mastersKept
function Masters()
  local pois, levels = ns.Pois, ns.CityLevels
  local ver = ns.names and ns.names.taxiVer or 0
  local loc = ns.GameLocalized and ns.GameLocalized() or false
  local n = 0
  for _, list in pairs(pois or {}) do n = n + #list end
  local k = mastersKept
  if k and k.pois == pois and k.levels == levels and k.ver == ver and k.loc == loc and k.n == n then return k.m, k.byName end
  local m, byName = {}, {}
  for cont, list in pairs(pois or {}) do
    for _, p in ipairs(list) do
      if p[1] == 1 then
        local lvl = p[7] and levels and levels[p[7]] and p[7] -- (with the city's data)
        local row = { lvl or cont, p[2], p[3], ns.TaxiName and ns.TaxiName(p[5], p[4]) or p[4], p[6], en = p[4] }
        m[p[5]] = row
      end
    end
  end
  for node, row in pairs(m) do
    if row[4] ~= nil and byName[row[4]] == nil then byName[row[4]] = node end
    if row.en ~= nil and byName[row.en] == nil then byName[row.en] = node end
  end
  mastersKept = { pois = pois, levels = levels, ver = ver, loc = loc, n = n, m = m, byName = byName }
  return m, byName
end
end

-- Flight masters a character knows from the start, before any flight map is opened, by race (UnitRace's file name or
-- name, lower case) and faction (2026-11-08: Horde Skyborne know Thunder Bluff's and Orgrimmar's, so the flight
-- between them is theirs from level 1, never a detour to learn it). Nodes as Data/Pois.lua's.
N.STARTING_FLIGHTS = { { race = "skyborne", faction = "Horde", nodes = { 22, 23 } } } -- Thunder Bluff, Orgrimmar
function N.StartingFlightNodes()
  local out = {}
  local okR, name, file = pcall(function() return UnitRace("player") end)
  local okF, faction = pcall(function() return UnitFactionGroup("player") end)
  if not (okR and okF and faction) then return out end
  local race = string.lower(tostring(file or name or ""))
  local named = string.lower(tostring(name or ""))
  for _, s in ipairs(N.STARTING_FLIGHTS) do
    if s.faction == faction and (race == s.race or string.find(named, s.race, 1, true)) then
      for _, node in ipairs(s.nodes) do out[node] = true end
    end
  end
  return out
end

-- The flight master nodes this character knows (seen on a flight map: Taxi.lua; and those it starts with).
function N.KnownFlightNodes()
  local known, n = {}, 0
  for node in pairs(N.StartingFlightNodes()) do
    known[node] = true
    n = n + 1
  end
  local cdb = ns.CharDB and ns.CharDB()
  for _, entry in pairs(cdb and cdb.taxiNodes or {}) do
    for _, node in ipairs(entry.nodes or {}) do
      if node.known and node.nodeID and not known[node.nodeID] then
        known[node.nodeID] = true
        n = n + 1
      end
    end
  end
  return known, n
end

-- Rides the player left out of this route (right-click "Remove?" on a ride's pin: GPSFrame): not taken
-- again on it, rerouting or after a /reload (saved with the stops); a new route clears it. A flight's is
-- one connection between two flight masters (either way: "h:a:b"), so every flight over it goes too; a
-- boat's, a zeppelin's, the tram's, its row's; a teleport's, its item or spell.
N.skipRides = {}
local function HopKey(a, b)
  a, b = tostring(a), tostring(b)
  if b < a then a, b = b, a end
  return "h:" .. a .. ":" .. b
end
-- The key ride row `t` is left out by (`hop`: a flight's k-th connection, from its k-th flight master).
function N.RideKey(t, hop)
  if hop and t.hops and t.hops[hop + 1] then return HopKey(t.hops[hop], t.hops[hop + 1]) end
  if t.use then return "u:" .. (t.item and ("i" .. t.item) or ("s" .. tostring(t.spell or t[8]))) end
  if t.from and t.to then return "f:" .. tostring(t.from) .. ">" .. tostring(t.to) end
  return string.format("t:%s:%.0f,%.0f>%.0f,%.0f", tostring(t[8]), t[2], t[3], t[5], t[6])
end
N.skipNames = {} -- [key] = the ride's name (its pin's: "Boat to Auberdine"), for "Route not possible without"
function N.SkipRide(t, hop, name)
  local key = N.RideKey(t, hop)
  N.skipRides[key] = true
  N.skipNames[key] = name
  N.FlightsChanged() -- (the flights over a connection left out: worked out again without it)
  N.SaveStops()
end
function N.ClearSkippedRides()
  if next(N.skipRides or {}) then N.FlightsChanged() end
  N.skipRides, N.skipNames = {}, {}
end

-- Recompute the flights on the next plan (a flight map was opened, the option changed).
function N.FlightsChanged()
  flightCache = nil
  N.Invalidate(true, true) -- (also forgets the stop-to-stop times)
end

-- A route option the player changed (flight paths, the hearthstone, class teleports, the zones
-- and towns avoided): the whole trip worked out again at once, not compared with the one shown
-- (a longer one isn't held back), the stops put in the fastest order again under it (the order
-- was chosen with the old one: a flight since turned off), and the map redrawn now.
function N.OptionsChanged()
  flightCache = nil
  N.SyncSwim() -- ("Allow swimming")
  if ns.Teleports and ns.Teleports.Changed then ns.Teleports.Changed() end
  N.Invalidate(true, true)
  local st = ns.settings and ns.settings.gps
  if st and st.fastestOrder and #N.stops > 1 and not N.loop and not N.keepOrder and not N.KeepCityOrder() then
    N.OrderStops()
  end
  if ns.GPS and ns.GPS.Redraw then ns.GPS.Redraw() end
end

-- The character's faction as in Data/Pois.lua ("A" / "H"), or nil when unknown.
local function Faction()
  local f = ns.CharDB and ns.CharDB().faction
  return f == "Alliance" and "A" or f == "Horde" and "H" or nil
end
N.Faction = Faction
-- The enemy circles shown and warned about (Router.EnemyKey's key): the other faction's guards, avoided or not, and the
-- elite areas avoided now (item 91, Router.EliteMin). The faction's own key ("A", "H") when no elite area is avoided.
function N.EnemySide()
  local f, R = Faction(), ns.Router
  if not (f and R and R.EnemyKey and R.EliteMin) then return f end
  return R.EnemyKey(true, f, R.EliteMin())
end

-- Whether transport row t (a boat, a zeppelin, a lift, a dungeon's portal) is one the player's
-- faction can take: not with either end among the other faction's guards (Data/Hostile.lua:
-- within DOCK_GUARDS_YD of them; the ship waits off the quay). Worked out once per faction.
N.DOCK_GUARDS_YD = 100
-- Zeppelins, boats and the tram turned off (asked 2026-10-03: right-click a dock, or Options → Routing): never in a
-- route until turned on again, unlike a ride left out of one route (N.SkipRide). Account-wide (gps.ridesOff), by the
-- ride's kind and its two ends, so regenerated data keeps them.
N.RIDE_KINDS = { zeppelin = true, boat = true, tram = true }
function N.RideId(t)
  return string.format("%s:%s|%s", tostring(t[8]), tostring(t[9]), tostring(t[10]))
end
-- (1.4.10, item 12: each kind on or off as a whole too, Options > Routing: gps.useBoats, useZeppelins, useTram; on by
-- default. Off: none of that kind in a route, whatever each ride's own tick says. The teleporters, Undercity's lifts and
-- the dungeons' ways in have no switch: often the only way to a place, never a choice between ways)
N.RIDE_KIND_KEYS = { boat = "useBoats", zeppelin = "useZeppelins", tram = "useTram" }
function N.RideKindOn(kind)
  local key = N.RIDE_KIND_KEYS[kind]
  local st = ns.settings and ns.settings.gps
  return not (key and st and st[key] == false)
end
function N.RideAllowed(t)
  if not N.RideKindOn(t[8]) then return false end
  local off = ns.settings and ns.settings.gps and ns.settings.gps.ridesOff
  return not (off and N.RIDE_KINDS[t[8]] and off[N.RideId(t)])
end
function N.SetRideAllowed(t, on)
  local st = ns.settings and ns.settings.gps
  if not st then return end
  st.ridesOff = st.ridesOff or {}
  st.ridesOff[N.RideId(t)] = (not on) or nil
  N.OptionsChanged()
end

-- Whether the character can use ride row `t` at all, by what it asks (GATED_TELEPORTERS in addon_data.py): `item` in
-- the bags (C_Item.GetItemCount: bags only, not the bank) and `quest` done (C_QuestLog.IsQuestFlaggedCompleted; a client
-- without it, the item alone). Looked at each time (cheap), never kept: the item picked up or the quest handed in opens
-- it at the next plan. The Transpolyporter's Goblin Transponder and its quest.
-- (no locals of their own: Nav.lua's main chunk is at Lua's 200)
function N.RideGateOpen(t)
  if t.item then
    local get = (C_Item and C_Item.GetItemCount) or GetItemCount
    local ok, n = false, nil
    if get then ok, n = pcall(get, t.item) end
    if not (ok and type(n) == "number" and n > 0) then return false end
  end
  if t.quest then
    local done = (C_QuestLog and C_QuestLog.IsQuestFlaggedCompleted) or IsQuestFlaggedCompleted
    if done then
      local ok, v = pcall(done, t.quest)
      if not (ok and v == true) then return false end
    end
  end
  return true
end

-- What a way in asks that the character hasn't got (a row's `needs`: { item = | quest =, name = }), as a step: the item
-- by the game's own name for it (GetItemInfo, once the client has it), else the data's English one.
function N.NeedsText(n)
  if n.item then
    local ok, name = pcall(GetItemInfo or function() end, n.item)
    name = ok and type(name) == "string" and not (ns.IsSecret and ns.IsSecret(name)) and name or n.name or tostring(n.item)
    return Format(L["You need %s in your bags to go in"], name)
  end
  return Format(L["You need the quest %s done to go in"], n.name or tostring(n.quest))
end

local usable = {}
function N.TransportUsable(t)
  if (t.item or t.quest) and not N.RideGateOpen(t) then return false end
  local side = Faction()
  -- (a row's own `faction`, where the guards can't tell: Data/Transports.lua, addon_data.TRANSPORT_FACTIONS)
  if t.faction == "both" then return true end
  if (t.faction == "A" or t.faction == "H") and side then return t.faction == side end
  local R = ns.Router
  if not (side and R and R.HostileAt and ns.Hostile) then return true end
  usable[side] = usable[side] or {}
  local v = usable[side][t]
  if v == nil then
    local function guarded(c, x, y)
      for a = 0, 15 do
        for k = 0, 3 do
          local r = N.DOCK_GUARDS_YD * k / 3
          if R.HostileAt(c, x + math.cos(a * math.pi / 8) * r, y + math.sin(a * math.pi / 8) * r, side) then return true end
        end
      end
      return false
    end
    v = not (guarded(t[1], t[2], t[3]) or guarded(t[4], t[5], t[6]))
    usable[side][t] = v
  end
  return v
end
-- N.TransportUsable(t) for the map's dock icons: nil (not drawn yet) while it's still to be worked out in a frame of the
-- game's, then worked out for every transport in a background job (pausing between them), drawn at the map's next redraw. Each
-- one's guard check is 128 looks at the guards round its two docks, and the first asks the guards' buckets built: the
-- map's first draw at login was 17 ms of them on the slow client's clock (the stutter sweep, 2026-12-09).
function N.TransportUsableNow(t)
  if (t.item or t.quest) and not N.RideGateOpen(t) then return false end
  local side = Faction()
  local v = side and usable[side] and usable[side][t]
  if v ~= nil then return v end
  local R = ns.Router
  if not (R and R.Background and R.WARM and not R.SYNC_WALKS and R.SliceOver) or (ns.CanYield and ns.CanYield()) then
    return N.TransportUsable(t)
  end
  if t.faction == "both" or ((t.faction == "A" or t.faction == "H") and side) or not (side and R.HostileAt and ns.Hostile) then
    return N.TransportUsable(t) -- (no guards looked at)
  end
  R.Background("transportsusable", function()
    for i, row in ipairs(ns.Transports or {}) do
      N.TransportUsable(row)
      if i % 4 == 0 and R.SliceOver() then coroutine.yield() end
    end
    return true
  end, nil, true) -- (no redraw forced for them: the map's next one draws them; a whole redraw can be 40 ms)
  return nil
end

-- Every trip between two known flight masters, connecting through known ones like the
-- game does: rows in the transports' format { c, x1, y1, c, x2, y2, seconds, "flight",
-- fromName, toName, "flight master", pts = { x, y, ... } via the connecting stops }.
-- Seconds: learned ones (Taxi.lua records each flight taken) or the path length.
-- Also trips from flight masters of the character's faction not learned yet but with a
-- direct flight to a known one: talking to one learns it, and the flight leaves from there
-- (rows marked learn = true). Flights only ever land at known ones.
local function Flights()
  if ns.settings and ns.settings.gps.useFlights == false or not ns.Flights then return nil end
  if N.corpse then return nil end -- a ghost can't take a flight
  local known, count = N.KnownFlightNodes()
  if count < 1 then return nil end
  local fac = Faction()
  local speed = N.FlightSpeedFactor() * N.FLIGHT_SPEED -- (yd/s: Frequent Flier's speed when known)
  local key = count .. (fac or "") .. ":" .. (ns.names and ns.names.taxiVer or 0) -- (and the game's names for them)
    .. ":" .. speed
  if flightCache and flightCache.key == key then return flightCache end
  local masters = Masters()
  local adj, fresh = {}, {}
  for _, f in ipairs(ns.Flights) do
    local a, b = f[1], f[2]
    local ma, mb = masters[a], masters[b]
    if ma and mb and known[b] then
      if known[a] then
        adj[a] = adj[a] or {}
        adj[a][#adj[a] + 1] = { b, f[3] }
      elseif fac and ma[5] and string.find(ma[5], fac, 1, true) then
        fresh[a] = fresh[a] or {}
        fresh[a][#fresh[a] + 1] = { b, f[3] }
      end
    end
  end
  local learned = ns.CharDB and ns.CharDB().flights or {}
  local trips = {}
  local starts = {}
  for from in pairs(adj) do starts[from] = adj[from] end
  for from, edges in pairs(fresh) do starts[from] = edges end
  -- (issue #372) A trip's cost is its seconds in the air plus one FLIGHT_OVERHEAD, the air found by the fastest way
  -- over the network: a connection its recorded seconds when flown, else yards / FLIGHT_SPEED, and every recorded
  -- trip a shortcut too. Recorded seconds are on the taxi only (Taxi.lua), so mixing them with estimates that carry
  -- the overhead made landing and boarding again (A > B, B > C) cost less than the one flight A > C.
  local byName, recorded = {}, {}
  for node, m in pairs(masters) do
    -- (recorded flights are keyed by the game's names, in its language; older ones the English too)
    if m.en and known[node] then byName[m.en] = node end
    if m[4] and known[node] then byName[m[4]] = node end
  end
  local hopsSkipped = false
  for k in pairs(N.skipRides) do
    if string.sub(k, 1, 2) == "h:" then hopsSkipped = true end
  end
  if not hopsSkipped then -- (a recorded trip's path isn't known: none while a connection is left out)
    for key, rec in pairs(learned) do
      local an, bn = string.match(key, "^(.-) > (.+)$")
      local a, b = an and byName[an], bn and byName[bn]
      if a and b and a ~= b and type(rec) == "table" and tonumber(rec.seconds) then
        recorded[a] = recorded[a] or {}
        recorded[a][#recorded[a] + 1] = { b, N.RecordedFlightSecs(rec) }
      end
    end
  end
  local function Hop(u, v, yards)
    local mu, mv = masters[u], masters[v]
    local took = mu and mv and mu[4] and mv[4] and learned[mu[4] .. " > " .. mv[4]]
    return took and N.RecordedFlightSecs(took) or yards / speed
  end
  for from, first in pairs(starts) do
    -- shortest flight (yards) to every other known master
    local dist, prev, done = { [from] = 0 }, {}, {}
    while true do
      local u, best
      for v, dv in pairs(dist) do
        if not done[v] and (not best or dv < best) then u, best = v, dv end
      end
      if not u then break end
      done[u] = true
      for _, e in ipairs(u == from and first or adj[u] or {}) do
        local v, nd = e[1], best + e[2]
        if not N.skipRides[HopKey(u, v)] and (not dist[v] or nd < dist[v]) then dist[v], prev[v] = nd, u end
      end
    end
    -- seconds in the air to every other known master
    local air, airDone = { [from] = 0 }, {}
    while true do
      local u, best
      for v, dv in pairs(air) do
        if not airDone[v] and (not best or dv < best) then u, best = v, dv end
      end
      if not u then break end
      airDone[u] = true
      for _, e in ipairs(u == from and first or adj[u] or {}) do
        local v = e[1]
        if not N.skipRides[HopKey(u, v)] then
          local nd = best + Hop(u, v, e[2])
          if not air[v] or nd < air[v] then air[v] = nd end
        end
      end
      for _, e in ipairs(recorded[u] or {}) do
        local v, nd = e[1], best + e[2]
        if not air[v] or nd < air[v] then air[v] = nd end
      end
    end
    trips[from] = {}
    for to, yards in pairs(dist) do
      if to ~= from then
        local a, b = masters[from], masters[to]
        local pts, cur, stops = {}, to, {}
        while cur do
          table.insert(stops, 1, cur)
          cur = prev[cur]
        end
        for _, s in ipairs(stops) do
          pts[#pts + 1], pts[#pts + 2] = masters[s][2], masters[s][3]
        end
        local took = learned[a[4] .. " > " .. b[4]]
        local secs = (air[to] or took and N.RecordedFlightSecs(took) or yards / speed) + N.FLIGHT_OVERHEAD
        trips[from][to] = { a[1], a[2], a[3], b[1], b[2], b[3], secs, "flight", a[4], b[4],
          fresh[from] and "new flight master" or "flight master", pts = pts, learn = fresh[from] and true or nil,
          from = from, to = to, hops = stops, z1 = N.FlightMasterZ(a), z2 = N.FlightMasterZ(b) }
      end
    end
  end
  -- every landing is a place on the map too, with flights on from there or not
  local lands = {}
  for _, to in pairs(trips) do
    for node in pairs(to) do lands[node] = true end
  end
  for node in pairs(lands) do trips[node] = trips[node] or {} end
  flightCache = { key = key, masters = masters, trips = trips }
  return flightCache
end

-- The rides route `r` takes that the player can leave out of it (right-click on their pins: GPSFrame),
-- each once: { cont, x, y, title, kind, ride = row, hop = k, dock = { transport, side } } where it's
-- boarded: a flight's at each flight master it flies on from (a connection each), a teleport's where it
-- lands; none for the flight being flown or a dungeon's way in.
N.RIDE_NAMES = { zeppelin = "Zeppelin", boat = "Boat", tram = "Deeprun Tram", lift = "Lift", teleporter = "Teleporter" }
-- (a ride's pin's title by its kind, %s where it goes: "Zeppelin to Jaggedswine Farm, Durotar")
N.RIDE_TO = { zeppelin = L["Zeppelin to %s"], boat = L["Boat to %s"], tram = L["Deeprun Tram to %s"], lift = L["Lift to %s"],
  teleporter = L["Teleporter to %s"] }
local rowIndex = setmetatable({}, { __mode = "k" }) -- [transport row] = its index in ns.Transports
function N.RidePins(r)
  local out, seen = {}, {}
  if not r then return out end
  local masters = flightCache and flightCache.masters
  local function add(p)
    local key = N.RideKey(p.ride, p.hop)
    if seen[key] then return end
    seen[key] = true
    out[#out + 1] = p
  end
  local function legs(list)
    for _, leg in ipairs(list or {}) do
      local t = leg.ride
      if t and not t.flying and t[8] ~= "portal" then
        if t.hops then
          for k = 1, #t.hops - 1 do
            local a, b = masters and masters[t.hops[k]], masters and masters[t.hops[k + 1]]
            if a and b then
              -- (a flight from a flight master to learn first: its pin stays the not-learned icon, over the map's
              -- own; it was the known one, and Kargath looked known, issue #652)
              local learn = t.learn and k == 1 or nil
              add({ cont = a[1], x = a[2], y = a[3], kind = "flight", ride = t, hop = k, learn = learn,
                title = learn and Format(L["Learn the flight path, then take the flight to %s"], tostring(t[10]))
                  or Format(L["Flight: %s to %s"], tostring(a[4]), tostring(b[4])) })
            end
          end
        elseif t.use then
          add({ cont = t[4], x = t[5], y = t[6], kind = "teleport", ride = t,
            title = Format(L["%s to %s"], (tostring(t[8]):gsub("^%l", string.upper)), tostring(t[10] ~= "" and t[10] or "?")) })
        elseif t[8] ~= "flight" then
          local back = leg.from == 2
          if not next(rowIndex) then
            for i, row in ipairs(ns.Transports or {}) do rowIndex[row] = i end
          end
          local i = rowIndex[t]
          add({ cont = back and t[4] or t[1], x = back and t[5] or t[2], y = back and t[6] or t[3], kind = t[8], ride = t,
            title = t.called and Format(L["%s to %s"], t.called, tostring(ns.RideEndName(t, back and 1 or 2)))
              or Format(N.RIDE_TO[t[8]] or L["Ride to %s"], tostring(ns.RideEndName(t, back and 1 or 2))),
            dock = i and { i, back and 2 or 1 } or nil })
        end
      end
    end
  end
  local stretches = r.stretches
  legs(r.legs)
  for i = 2, stretches and N.PlannedStops() or 0 do
    if stretches[i] then legs(stretches[i].legs) end
  end
  return out
end

-- Fastest sequence of legs from (px, py) on `cont` to stop d (default: the next stop),
-- walking, taking transports (Data/Transports.lua) and flights between known flight
-- masters. Legs: { walk = true, cont, x1, y1, x2, y2 } or { ride = row, from = 1|2 }
-- (a transport row, or a flight row in the same format; from = which end we board at).
-- `teleports`: rows (Teleports.lua) usable right away from (px, py): hearthstone, etc.
-- `direct`: seconds the walk straight from (px, py) to the stop takes at least (routed: see Stretch).
-- Walks found not to be walks (Stretch's N.WithoutBlockedWalks: over ground the terrain blocks) are left out, by
-- both ends to NO_WALK_ROUND: [cont] = { [from cell] = { [to cell] = true } }; for this route (a new one, Clear) and
-- the roads as they are (Invalidate's `fresh`: an edit).
N.NO_WALK_ROUND = 200
N.noWalk = {}
function N.NoWalkCell(x, y) return math.floor(x / N.NO_WALK_ROUND) * 65536 + math.floor(y / N.NO_WALK_ROUND) end
function N.NoWalkBetween(cont, x1, y1, x2, y2)
  local c = N.noWalk[cont]
  local from = c and c[N.NoWalkCell(x1, y1)]
  return from and from[N.NoWalkCell(x2, y2)] or false
end
-- A lift ride's (transport row `t`, a "lift": Undercity's) seconds over its row's fixed ones, boarded from its side
-- `from` about `eta` seconds from now: the next car's wait and ride when a phase is known (Lifts.CostSeconds, item
-- 135a), else 0.
function N.LiftRideExtra(t, from, eta)
  local LT = ns.Lifts
  local f = t and t[8] == "lift" and LT and LT.RideLift and LT.RideLift(t, from)
  if not f then return 0 end
  return math.max(LT.CostSeconds(f.level, f.x, f.y, f.floor, eta), -(t[7] or 0))
end
N.BAKED_WALKS = true -- (the planner's walks between fixed places by their baked routes, BakedWalks.lua; false: the tests' live one)
-- A lower bound on the seconds from each of the plan's places to the stop (1.4.10, the ideas page's #14; SPF parity, the
-- idea from Shortest Path Forever, GPL-3, our own code): a search backward from the stop over the same places, each walk
-- its straight line's yards times WALK_FACTOR at `speed` (a plan's walk is never less: N.PlanYards adds to it), each
-- ride its own seconds (a lift's none: its wait may be less, N.LiftRideExtra), each flight its trip's, and none of the
-- plan's own rules (rooms, walks left out, walking on from a place walked to), which only take ways away. N.Plan's
-- search goes by it (A*: the seconds so far and this bound), so places that can't help, rides off the wrong way, are
-- never weighed; the plan found is the same. Kept per stop, speed and places (PLAN_BOUND_MAX of them), since the plans of
-- one trip (the ride checks, the stretches, the trip checked again) all go to the same stops.
N.PLAN_BOUND = true
N.PLAN_BOUND_MAX = 16
N.planBounds = { n = 0 }
function N.PlanBound(nodes, speed, fl, bakedOn)
  local skip = {}
  for k in pairs(N.skipRides) do skip[#skip + 1] = k end
  table.sort(skip)
  local g = nodes[2]
  local sig = {}
  for i = 3, #nodes do
    local n = nodes[i]
    sig[#sig + 1] = n.t and (n.t .. "." .. n.side) or n.fm and ("f" .. n.fm) or string.format("%s:%.0f:%.0f", n[1], n[2], n[3])
  end
  local key = string.format("%s:%.1f:%.1f:%.3f:%s:%s:%s|%s", tostring(g[1]), g[2], g[3], speed, tostring(fl),
    tostring(bakedOn and true or false), table.concat(skip, ","), table.concat(sig, ","))
  local memo = N.planBounds
  if memo[key] then return memo[key] end
  local n = #nodes
  local h, done = { [2] = 0 }, {}
  -- (with the baked walks on, a walk between fixed places costs its routed yards, never less than the straight line's
  -- (BW.Yards), not WALK_FACTOR times them: the straight line itself keeps the bound below every walk)
  local factor = (bakedOn and 1 or N.WALK_FACTOR) / speed
  local breathe = ns.Router and ns.Router.Breathe
  local steps = 0
  while true do
    local v, best
    for i, c in pairs(h) do
      if not done[i] and (not best or c < best) then v, best = i, c end
    end
    if not v then break end
    done[v] = true
    steps = steps + 1
    if breathe then breathe(steps, 4) end
    local b = nodes[v]
    local function relax(u, cost)
      if not done[u] and (not h[u] or best + cost < h[u]) then h[u] = best + cost end
    end
    for u = 1, n do
      if u ~= v and u ~= 2 then
        local a = nodes[u]
        if a[1] == b[1] then relax(u, math.sqrt((a[2] - b[2]) ^ 2 + (a[3] - b[3]) ^ 2) * factor) end
        if a.t and b.t == a.t and a.side ~= b.side and not (ns.Transports[a.t].oneway and a.side ~= 1) then
          local t = ns.Transports[a.t]
          relax(u, t[8] == "lift" and 0 or (t[7] or 0))
        end
        if a.fm and b.fm and fl and fl.trips[a.fm] then
          local row = fl.trips[a.fm][b.fm]
          if row then relax(u, row[7] or 0) end
        end
      end
    end
  end
  if memo.n >= N.PLAN_BOUND_MAX then
    memo = { n = 0 }
    N.planBounds = memo
  end
  memo[key], memo.n = h, memo.n + 1
  return h
end
function N.Plan(cont, px, py, speed, d, teleports, direct, avoid)
  d = d or N.dest
  -- (`avoid`: walks left out for this plan only, as N.noWalk's: the ride check's long ways round, CompareRide)
  local function Barred(c, x1, y1, x2, y2)
    if N.NoWalkBetween(c, x1, y1, x2, y2) then return true end
    local t = avoid and avoid[c]
    local from = t and t[N.NoWalkCell(x1, y1)]
    return from and from[N.NoWalkCell(x2, y2)] or false
  end
  local nodes = { { cont, px, py }, { d.cont, d.x, d.y } }
  -- (a room reached only through a teleporter, N.StopRoom: a place there is walked to and from only from that room)
  local stopRoom = N.StopRoom(d)
  local function RoomOf(n, i)
    if i == 1 then return N.roomIn end
    if i == 2 then return stopRoom end
    local t = n.t and ns.Transports[n.t]
    return t and t.room == n.side and n.t or nil
  end
  for _, row in ipairs(teleports or {}) do
    nodes[#nodes + 1] = { row[4], row[5], row[6], tp = row }
  end
  -- (a dungeon's way in only for a trip from or to inside it, never through one as a shortcut;
  -- and the dungeon one is entered from, Blackrock Spire's for Blackwing Lair)
  local inside = { [cont] = true, [d.cont] = true }
  for _ = 1, 2 do
    for _, t in ipairs(ns.Transports or {}) do
      if t[8] == "portal" and inside[t[4]] and ns.CityLevels and ns.CityLevels[t[1]] then inside[t[1]] = true end
    end
  end
  for i, t in ipairs(ns.Transports or {}) do
    if (t[8] ~= "portal" or inside[t[4]]) and N.TransportUsable(t) and N.RideAllowed(t) then
      nodes[#nodes + 1] = { t[1], t[2], t[3], t = i, side = 1 }
      nodes[#nodes + 1] = { t[4], t[5], t[6], t = i, side = 2 }
    end
  end
  local fl = Flights()
  if fl then
    for node in pairs(fl.trips) do
      local m = fl.masters[node]
      nodes[#nodes + 1] = { m[1], m[2], m[3], fm = node }
    end
  end
  -- (the trip's own ends: zones too high there are where the player is and the stop is)
  local Rt = ns.Router
  local exempt = Rt and Rt.ZoneAt and { [Rt.ZoneAt(Geo.Base(cont), px, py)] = true, [Rt.ZoneAt(Geo.Base(d.cont), d.x, d.y)] = true }
  -- (each place reached two ways apart, key = place * 2 + 1 when walking on from it is allowed: the start, a ride's
  -- end, or always without `direct`; + 0 when walked to with `direct` set, the way with a ride wanted: no walk on from a
  -- place walked to, which would only be the walk there in two, a flight master walked past. One label a place: the
  -- Rut'theran end of Darnassus's portal walked to (down the tree, as the crow flies) shut out the portal's arrival
  -- there, and from Dolanaar the way with a ride went up the portal and down again, 2026-10-07. Never back to a place
  -- the plan was at, either: its other label by a ride there and back was the same walk in two, and it won)
  local dist, prev, rode, done = { [3] = 0 }, {}, {}, {}
  local bakedYd = {} -- [label] = the baked walk's weighed yards it was reached by (BakedWalks), for the legs' `baked`
  -- (each place's own-faction towns, N.OwnTowns: worked out once a plan, only for a walk with zones too high on it)
  local towns = {}
  local function TownsOf(i, n)
    local t = towns[i]
    if t == nil then
      t = N.OwnTowns(n[1], n[2], n[3]) or false
      towns[i] = t
    end
    return t or nil
  end
  local breathe = ns.Router and ns.Router.Breathe
  local expanded = 0
  local goal
  -- (the walks between fixed places baked at build time, BakedWalks.lua (1.4.10, #9): their routed yards reweighted
  -- for the player, not the straight line's; none baked, or the options not the bake's: the straight line, as before)
  local BW = ns.BakedWalks
  local bakedSide = N.BAKED_WALKS and BW and Faction()
  local baked = bakedSide and BW.NodeIndex(nodes, d) or nil
  -- (the lower bound to the stop, N.PlanBound: the places in order of the seconds so far and it; one it can't reach
  -- the stop from never weighed. A teleport's landing and the start are reached once; theirs from the bound too)
  local hb = N.PLAN_BOUND and N.PlanBound(nodes, speed, fl, baked ~= nil) or nil
  while true do
    local k, best, bestF
    for i, c in pairs(dist) do
      if not done[i] then
        local f = c
        if hb then
          local u0 = math.floor(i / 2)
          local hv = u0 == 1 and 0 or hb[u0] -- (the start: left first anyway, its teleports not in the bound)
          f = hv and c + hv or math.huge
        end
        if not bestF or f < bestF or (f == bestF and c < best) then k, best, bestF = i, c, f end
      end
    end
    if not k or bestF == math.huge then break end
    local u, on = math.floor(k / 2), k % 2 == 1
    if u == 2 then
      goal = k
      break
    end
    done[k] = true
    expanded = expanded + 1
    if breathe then breathe(expanded, 1) end -- (in a background job: a pause after each place: each weighs them all)
    local a = nodes[u]
    local function relax(v, cost, ride, byd)
      local kv = v * 2 + ((ride or not direct) and 1 or 0)
      if not done[kv] and (not dist[kv] or dist[k] + cost < dist[kv]) then
        local p = k
        while p do
          if math.floor(p / 2) == v then return end
          p = prev[p]
        end
        dist[kv], prev[kv], rode[kv], bakedYd[kv] = dist[k] + cost, k, ride, byd
      end
    end
    for v, b in ipairs(nodes) do
      if v ~= u then
        -- (a baked walk, BakedWalks. One the bake found no way on foot for (false: mostly the dungeons' ways in down in
        -- caves, the grid's own gaps) is planned by its straight line as before: the live search says the same, and the
        -- route still shows its line, "No way found yet", where leaving it out would leave no route at all)
        local bw = baked and baked[u] and baked[v] and a[1] == b[1] and BW.Walk(a[1], baked[u], baked[v], bakedSide)
        if bw == false then
          N.bakedNoWay = (N.bakedNoWay or 0) + 1
          bw = nil
        end
        if a[1] == b[1] and on and RoomOf(a, u) == RoomOf(b, v) and not Barred(a[1], a[2], a[3], b[2], b[3]) then -- (zones too high on the way: as the router weighs them)
          local yd, plain
          if bw then
            yd, plain = BW.Yards(bw, a[1], exempt, a[2], a[3], b[2], b[3])
          else
            yd, plain = N.PlanYards(a[1], a[2], a[3], b[2], b[3], u ~= 1 and v ~= 2, exempt)
          end
          -- (a walk inside one of the player's own towns: not through the zone too high it's in, N.InOwnTown)
          local ta = yd > plain and TownsOf(u, a)
          local tb = ta and TownsOf(v, b)
          if tb and N.InOwnTown(a[1], a[2], a[3], b[2], b[3], ta, tb) then yd = plain end
          -- (a baked walk's yards are the routed walk's: no WALK_FACTOR on them)
          local cost = yd * (bw and 1 or N.WALK_FACTOR) / speed
          if u == 1 and v == 2 and direct then cost = math.max(cost, direct) end
          relax(v, cost, nil, bw and yd or nil)
        end
        -- (a one-way row, `oneway`: from its first end only; a data volunteers' portal, Data/VolunteerPlaces.lua)
        if a.t and b.t == a.t and a.side ~= b.side and not (ns.Transports[a.t].oneway and a.side ~= 1)
          and not N.skipRides[N.RideKey(ns.Transports[a.t])] then
          relax(v, ns.Transports[a.t][7] + N.LiftRideExtra(ns.Transports[a.t], a.side, dist[k]),
            { ns.Transports[a.t], a.side })
        end
        if u == 1 and b.tp and not N.skipRides[N.RideKey(b.tp)] then relax(v, b.tp[7], { b.tp, 1 }) end -- a teleport, from where we stand
        if a.fm and b.fm then
          local row = fl.trips[a.fm][b.fm]
          if row and not N.skipRides[N.RideKey(row)] then relax(v, row[7], { row, 1 }) end
        end
      end
    end
  end
  N.lastPlanExpanded = expanded -- (places weighed: the bound's work, for the tests)
  if not goal then return nil end
  local path, cur = {}, goal
  while cur do
    table.insert(path, 1, cur)
    cur = prev[cur]
  end
  local legs = {}
  for i = 2, #path do
    local a, b = nodes[math.floor(path[i - 1] / 2)], nodes[math.floor(path[i] / 2)]
    local r = rode[path[i]]
    local last = legs[#legs]
    if r then
      legs[#legs + 1] = { ride = r[1], from = r[2] }
    elseif last and last.walk and last.cont == a[1] and not Barred(a[1], last.x1, last.y1, b[2], b[3]) then
      -- (a dock or flight master only walked past: one walk, the router's own way; routed in
      -- two, each would be free in the zone of the point between, one too high for the player.
      -- Not a walk left out, N.noWalk: routed as one, it was the same walk again)
      last.x2, last.y2, last.baked = b[2], b[3], nil
    else
      -- (`baked`: the baked walk's weighed yards the plan put on it, BakedWalks; N.PlannedWalkYards)
      legs[#legs + 1] = { walk = true, cont = a[1], x1 = a[2], y1 = a[3], x2 = b[2], y2 = b[3], baked = bakedYd[path[i]] }
    end
  end
  return legs, dist[goal]
end

-- For a bug report (/agps debug): how the trip to the next stop is planned from here, and why:
-- the character's level and the zones too high for it, the flight masters known, the plan and
-- its time, the planned walk straight there, and the route as it stands.
function N.DescribePlan()
  local d = N.stops[1]
  if not d then return "no stop" end
  local px, py, cont = Geo.PlayerWorld()
  if not px then return "no position" end
  cont = N.PlayerLevel(cont)
  local _, walk = N.Speeds()
  local R = ns.Router
  local red = R and R.RedZones and R.RedZones()
  local names = {}
  for z in pairs(red or {}) do names[#names + 1] = ns.Maps and ns.Maps[z] and ns.ZoneName(z, ns.Maps[z].name) or tostring(z) end
  table.sort(names)
  local _, known = N.KnownFlightNodes()
  local legs, secs = N.Plan(cont, px, py, walk, d)
  local steps = {}
  for _, l in ipairs(legs or {}) do
    steps[#steps + 1] = l.ride and ("ride " .. tostring(l.ride[10] or l.ride[8]) .. string.format(" %.0fs", l.ride[7] or 0))
      or string.format("walk %.0f yd", math.sqrt((l.x2 - l.x1) ^ 2 + (l.y2 - l.y1) ^ 2))
  end
  local direct
  if Geo.Base(d.cont) == Geo.Base(cont) and R and R.ZoneAt then
    local exempt = { [R.ZoneAt(Geo.Base(cont), px, py)] = true, [R.ZoneAt(Geo.Base(d.cont), d.x, d.y)] = true }
    direct = N.PlanYards(cont, px, py, d.x, d.y, false, exempt) * N.WALK_FACTOR / walk
  end
  local lvl = UnitLevel and UnitLevel("player")
  local st = ns.settings and ns.settings.gps or {}
  local r = N.route
  return string.format("from (%d, %.0f, %.0f) to (%s, %.0f, %.0f) level=%s walk=%.1f avoidHigh=%s useFlights=%s "
    .. "flight masters known=%s | too high: %s | plan %.0fs: %s | walk straight there %.0fs | route %s yd, rides %s s | %s | %s",
    cont, px, py, tostring(d.cont), d.x, d.y, tostring(lvl), walk, tostring(st.avoidHighZones ~= false),
    tostring(st.useFlights ~= false), tostring(known), table.concat(names, ", "), secs or -1, table.concat(steps, " > "),
    direct or -1, r and string.format("%.0f", r.totalYards or 0) or "none", r and string.format("%.0f", r.totalRide or 0) or "-",
    N.lastRideCheck or "no ride check",
    ns.BakedWalks and (ns.BakedWalks.Describe() .. (ns.BakedWalks.Usable(cont, d) and "" or " (not usable now)")) or "")
end

-- One stretch of the route, from (sx, sy) on `cont` to stop `d`: every walking leg routed
-- over its own continent's roads, transport rides as straight dotted lines.
-- { parts = { { cont, pts, kinds }, ... }, legs, first = yards before any ride,
--   walk = walking yards, ride = seconds on transports, road = yards on roads }
-- opts.transient: (sx, sy) is the player's position (see Router's Walk).
-- Whether the player is indoors (a building, a cave: IsIndoors), or nil when unknown: over a
-- cave under walkable ground, whether they're up top or down in it (Router.CaveLevel).
-- Whether the player is swimming (IsSwimming), or nil when unknown: in a capital's water, its roads to the ways out
-- (Router.CaveDown; asked 2026-10-08, a fall into Stormwind's canal routed straight up its wall).
function N.Swimming()
  local o = ns.Geo.override -- (the dev tools' simulated player: as it says, when it says)
  if o and o.swimming ~= nil then return o.swimming end
  if not IsSwimming then return nil end
  local ok, v = pcall(IsSwimming)
  if not ok or (ns.IsSecret and ns.IsSecret(v)) then return nil end
  return v and true or false
end

-- Floor evidence (item 106, 1.4.1, SPF parity; the idea from Shortest Path Forever, GPL-3, our own code): the floor
-- trackers (N.TrackGridZ, CityGrid.TrackFloor) keep a floor the player may be on until the game gives evidence they left
-- it: a fall seen (IsFalling), swimming started or stopped (IsSwimming), a lift's or a teleporter's end (N.AtLift), a
-- jump across the map (a teleport, a hearth: the trackers' own JUMP_YD). Not because the grid has no way from it to the
-- new spot: beside a street the grid's cell may have only the ground under the city. A fall is noted every status
-- update (N.NoteFloorEvidence), so one between two samples still counts where the player lands.
function N.Falling()
  local o = ns.Geo.override -- (the dev tools' simulated player: as it says, when it says)
  if o and o.falling ~= nil then return o.falling end
  if not IsFalling then return false end
  local ok, v = pcall(IsFalling)
  return ok and not (ns.IsSecret and ns.IsSecret(v)) and v == true
end
N.fellAt = nil -- (GetTime of the last fall seen)
function N.NoteFloorEvidence()
  if N.Falling() then N.fellAt = GetTime() end
end
-- Whether a fall was seen since `since` (a tracker's last sample: one still under way then counts once more, at the
-- landing) or is under way now.
function N.FellSince(since)
  if N.Falling() then
    N.fellAt = GetTime()
    return true
  end
  return N.fellAt ~= nil and since ~= nil and N.fellAt >= since
end
-- The landing of a planned drop (1.4.11, Kooki3z 2026-12-11; an idea seen in another addon, our own code): the game
-- gives no height (UnitPosition's z is 0), so after a fall the floor trackers guess the floor fallen to (the highest
-- under the one followed). Where floors stack (Blackrock Mountain's rings over the Molten Span) the guess can be a
-- floor between. When the player takes a drop the route planned (stood near its top, a fall seen since, and then on the
-- ground within LAND_YD of its foot within its time window), the floor followed is the drop's landing at once: the
-- world grid's (N.TrackGridZ) and the city, building and patch grids' (CityGrid.lua's CG.TrackFloor), each its surface
-- nearest the landing's height. Only the player's floor: the stops (StopSnap) are never moved by it.
N.LAND_TOP_YD = 8 -- yards from a drop's top the player is taken as at it (the fall may start a step or two past)
N.LAND_YD = 5 -- yards from its foot the player has landed there
N.LAND_WINDOW_S = 8 -- seconds from leaving the top to landing, and a second more for each FALL_SLOW_YPS of the fall
N.FALL_SLOW_YPS = 7 -- (FallSpells.FALL_YPS: a slowed fall's yards a second; a plain fall is faster)
N.LAND_HOLD_S = 3 -- seconds the landing's floor is given to the trackers after it
N.LAND_FLOOR_Z = 3 -- yards: a tracker's surface this near the landing's height is its floor
-- The drops on route r: { { cont, x, y, z (the top), lx, ly, lz (the foot), fall } }, kept on the route.
function N.PlannedDrops(r)
  if not (r and r.parts) then return {} end
  if r.plannedDrops then return r.plannedDrops end
  local R = ns.Router
  local out = {}
  local KD = R and R.KIND_DROP or 4
  for _, part in ipairs(r.parts) do
    local pts, kinds, fz = part.pts, part.kinds, part.fz
    if pts and kinds and fz and part.cont then
      local n = #pts / 2
      local i = 1
      while i < n do
        if kinds[i] == KD then
          local j = i
          while j + 1 < n and kinds[j + 1] == KD do j = j + 1 end
          local tz, lz = fz[i], fz[j + 1]
          if tz and lz and tz > lz then
            out[#out + 1] = { cont = part.cont, x = pts[2 * i - 1], y = pts[2 * i], z = tz, lx = pts[2 * j + 1],
              ly = pts[2 * j + 2], lz = lz, fall = tz - lz }
          end
          i = j + 1
        else
          i = i + 1
        end
      end
    end
  end
  r.plannedDrops = out
  return out
end
N.dropArmed, N.landed = nil, nil
-- Each status update (N.Status): a planned drop's top reached arms it; its landing reached after a fall notes it.
function N.WatchDrops(level, px, py)
  if not (level and px) then return end
  local now = GetTime()
  local falling = N.Falling()
  -- (the one armed: landed at its foot after a fall seen since; a drop's foot may be a step from its top)
  local a = N.dropArmed
  if a then
    local d = a.drop
    if d.cont ~= level or now - a.at > N.LAND_WINDOW_S + d.fall / N.FALL_SLOW_YPS then
      N.dropArmed, a = nil, nil
    else
      if falling or (N.fellAt and N.fellAt >= a.at) then a.fell = true end
      if a.fell and not falling and (d.lx - px) ^ 2 + (d.ly - py) ^ 2 <= N.LAND_YD ^ 2 then
        N.landed = { cont = level, x = d.lx, y = d.ly, z = d.lz, at = now }
        N.dropArmed = nil
        N.gridSampledAt = -math.huge -- (the world grid's floor looked at again now)
        return
      end
    end
  end
  -- (armed again each look at a top while on it, not falling; the same drop's fall already seen kept)
  local r = N.route
  if r and not r.pending and not falling and not (a and a.fell) then
    for _, d in ipairs(N.PlannedDrops(r)) do
      if d.cont == level and (d.x - px) ^ 2 + (d.y - py) ^ 2 <= N.LAND_TOP_YD ^ 2 then
        N.dropArmed = { drop = d, at = now }
        break
      end
    end
  end
end
-- The landing's height when the player has just landed from a planned drop at (px, py) on `level` (N.WatchDrops), or nil.
function N.LandedZ(level, px, py)
  local t = N.landed
  if not (t and level == t.cont and px) then return nil end
  local now = GetTime()
  if now < t.at or now - t.at > N.LAND_HOLD_S or (t.x - px) ^ 2 + (t.y - py) ^ 2 > (N.LAND_YD + 3) ^ 2 then return nil end
  return t.z
end
function N.ResetLanding() N.dropArmed, N.landed = nil, nil end -- (the tests)

-- Whether (px, py) on `level` is at a lift or a teleporter, where the floor changes with no walk: a teleporter's end
-- (Data/Transports.lua), a lift's road (Router.HeightsNear's `lift`) or a city grid's lift (CityGrid.LiftNear) within
-- LIFT_EVIDENCE_YD.
N.LIFT_EVIDENCE_YD = 10
function N.AtLift(level, px, py)
  if not (level and px and py) then return false end
  local r2 = N.LIFT_EVIDENCE_YD ^ 2
  for _, t in ipairs(ns.Transports or {}) do
    if t[8] == "teleporter" then
      for e = 1, 2 do
        local c, x, y = t[e * 3 - 2], t[e * 3 - 1], t[e * 3]
        if c == level and x and (x - px) ^ 2 + (y - py) ^ 2 <= r2 then return true end
      end
    end
  end
  local R = ns.Router
  -- (the lifts' roads alone, Router.LiftRoadNear: not every road's height near, item 281)
  if R and R.LiftRoadNear and R.LiftRoadNear(level, px, py, N.LIFT_EVIDENCE_YD) then return true end
  local CG = ns.CityGrid
  return (CG and CG.LiftNear and CG.LiftNear(level, px, py, N.LIFT_EVIDENCE_YD)) and true or false
end

function N.Indoors()
  local o = ns.Geo.override -- (the dev tools' simulated player: as it says, when it says)
  if o and o.indoors ~= nil then return o.indoors end
  if not IsIndoors then return nil end
  local ok, v = pcall(IsIndoors)
  if not ok or (ns.IsSecret and ns.IsSecret(v)) then return nil end
  return v and true or false
end

-- The player's height (world z), or nil when unknown: under a capital's floor, whether they're
-- up on it or down under it (Router.CaveDown).
function N.PlayerZ()
  local x, _, _, z = Geo.PlayerWorld()
  if not x or not z or z == 0 then return nil end
  return z
end

-- The player's height down in a city with floors over floors (asked 2026-10-06: better ways to know the player's floor;
-- WoW Forever gives no height), followed along its roads: the floor changes only on stairs, a ramp or a lift, so each
-- look it's the height of the road near the player (TRACK_YD) closest to the last one, within a stair's step
-- (TRACK_STEP); with none that close, the last one kept. It starts at a lift's bottom (its `z1`) when the player is
-- there, else among the roads at the height of the rooms the minimap's zone text names (GPS.ZoneTextBand), else the
-- nearest road's. Routes start on that floor (Compute's `z`). Game heights (the roads' `z`); nil off such a level.
N.TRACK_YD = 8
N.TRACK_STEP = 4
N.TRACK_SAME_Z = 1.5 -- (in a building: a road this near the floor followed is that floor; another floor's, only
N.TRACK_ON_YD = 2 -- standing on it: N.TrackCityZ)
N.TRACK_EVERY = 0.25
N.TRACK_STILL_EVERY = 2 -- (motionless on the exact spot the roads give the same answer: searched this often instead)
N.TRACK_STALE = 5 -- (not followed for this long: the player left the level, or the map and arrow were closed)
N.TRACK_LIFT_YD = 15
N.TRACK_STAIR_OFF = 6 -- (in a building: off its stairs onto a floor stood on, this far up or down)
N.TRACK_OUT_YD = 4 -- (outdoors by a building: a road of the floor followed this near, else not on it: N.OutsideFloor)
N.TRACK_UNDER_YD = 16 -- (down in a city's level: no start on a floor with a lower floor's road this near; N.TrackCityZ)
N.TRACK_LEFT_YD = 16 -- (asked 2026-11-15: in a capital, no road of the floor followed this near: left; N.TrackCityZ)
-- (the road followed's own and those joined to it within this along the roads come first: Router.EdgesJoined. In
-- Undercity, walked down the stairs from the Cooking Trainer three yards off their middle, the walkway overhead was
-- nearer at about the height and the floor followed went up onto it: "Take the stairs down, 10 yd down" at the foot,
-- 2026-11-15, "this is a constant issue")
N.TRACK_JOINED_YD = 12
N.TRACK_RAMP_SLOPE = 0.7 -- (yards up a yard walked a ramp stood on may climb past TRACK_STEP in halls under the ground)
local track -- { level, z, at, look, x, y, ox, oy }
local raisedTrack -- (N.TrackRaisedZ's: { level, z, at, edge })
local trackLook = { at = -math.huge } -- (a building's or a city level's: when last looked for, no floor found)
-- (asked 2026-10-06, Brill's inn: the same in the buildings with insides, Data/Indoors.lua (ns.Indoors), on the
-- continent: entered by a door, on its ground floor, followed up its stairs. Looked for only near one of them, by a
-- grid of BUILDING_CELL yards made the first time per level: not every building on the continent each status update)
N.BUILDING_CELL = 64
local buildingGrid = {} -- level -> { list = ns.Indoors[level], cells = { [key] = { building, ... } } }
-- (`which`: "joined", only the buildings whose doors are joined into the land's roads; "attach", only those attached,
-- Router.AttachTrip's: the Router's own rules go by the joined ones, so the land's routes are as without the others)
function N.InBuilding(level, px, py, which)
  local list = ns.Indoors and ns.Indoors[level]
  if not list then return nil end
  local C = N.BUILDING_CELL
  local grid = buildingGrid[level]
  if not grid or grid.list ~= list then
    grid = { list = list, cells = {} }
    for _, b in ipairs(list) do
      local r = b.r + N.TRACK_YD
      for cx = math.floor((b.x - r) / C), math.floor((b.x + r) / C) do
        for cy = math.floor((b.y - r) / C), math.floor((b.y + r) / C) do
          local k = cx * 4096 + cy -- (a continent's cells are within 2048 of 0 either way)
          local c = grid.cells[k] or {}
          grid.cells[k] = c
          c[#c + 1] = b
        end
      end
    end
    buildingGrid[level] = grid
  end
  for _, b in ipairs(grid.cells[math.floor(px / C) * 4096 + math.floor(py / C)] or {}) do
    local r = b.r + N.TRACK_YD
    if math.abs(b.x - px) <= r and math.abs(b.y - py) <= r
        and (not which or (which == "attach") == (b.attach or false)) then return b end
  end
  return nil
end
-- (a /reload or a logout upstairs: the floor followed then, kept per character (N.SaveTrack), taken up again when the
-- player is where they were, as that's where they log in; once)
N.RESUME_YD, N.RESUME_DAYS = 3, 7
local function Resumed(level, px, py)
  local cdb = ns.CharDB and ns.CharDB()
  local s = cdb and cdb.floorTrack
  if not s then return nil end
  cdb.floorTrack = nil
  if s.level ~= level or (s.x - px) ^ 2 + (s.y - py) ^ 2 > N.RESUME_YD ^ 2 then return nil end
  if time and s.time and time() - s.time > N.RESUME_DAYS * 86400 then return nil end
  return s.z
end
function N.SaveTrack()
  local cdb = ns.CharDB and ns.CharDB()
  if not cdb then return end
  local fresh = track and track.x and GetTime() - track.at < N.TRACK_STALE and not Geo.Simulated()
  cdb.floorTrack = fresh and { level = track.level, x = track.x, y = track.y, z = track.z, time = time and time() } or nil
end
-- No floor followed from here on (the tests: one test's floor isn't the next one's).
function N.ResetTrack()
  track, raisedTrack = nil, nil
  if ns.CityGrid then ns.CityGrid.track = nil end -- (and the city grid's floor followed with it)
  if ns.TrailFloor then ns.TrailFloor.Reset() end -- (and the trail it's told by)
end
-- The floor followed (N.TrackCityZ) a moment ago, on `level` when given, or nil.
function N.FollowedZ(level)
  local now = GetTime()
  if track and track.z and now >= track.at and now - track.at < N.TRACK_STALE and (not level or track.level == level) then
    return track.z
  end
  local rt = raisedTrack -- (on a bridge over the land: N.TrackRaisedZ)
  if rt and now >= rt.at and now - rt.at < N.TRACK_STALE and (not level or rt.level == level) then return rt.z end
  return nil
end
-- The height of the NPC's spot at (x, y) on `level` (asked 2026-11-14: every NPC in the capitals and the caves, "any
-- path leading to those mapped to the appropriate height"): the nearest of the shipped spawns (Data/NpcFloors.lua,
-- `agps npc-floors`: heights only) within SPAWN_YD, else nil. The one lookup for a stop with no height of its own:
-- Copy's (a plain stop, a /way, Questie's), a quest stop's and a searched NPC's (before the floor learned there),
-- the guide routes' (RestedXP.lua's X.HeightXY, after their shipped waypoint heights). SPAWN_YD: the guides'
-- waypoints at an NPC over stacked floors are within 1 yd of its spawn (167 of 175 checked, 2026-11-14); from 3 yd
-- a spawn on another floor was picked.
N.SPAWN_YD, N.SPAWN_CELL = 2, 8
local spawnIx = {} -- [level] = { src = its list, [cell] = { x, y, z, ... } }
function N.SpawnZ(level, x, y, r)
  local t = level and x and y and ns.NpcFloors and ns.NpcFloors[level]
  if not t then return nil end
  local C = N.SPAWN_CELL
  local ix = spawnIx[level]
  if not ix or ix.src ~= t then -- (by cells, the first time: thousands of spots)
    ix = { src = t }
    for i = 1, #t - 2, 3 do
      local k = math.floor(t[i] / C) * 65536 + math.floor(t[i + 1] / C)
      local b = ix[k]
      if not b then b = {} ix[k] = b end
      b[#b + 1], b[#b + 2], b[#b + 3] = t[i], t[i + 1], t[i + 2]
    end
    spawnIx[level] = ix
  end
  local best, bd = nil, (r or N.SPAWN_YD) ^ 2
  local cx, cy = math.floor(x / C), math.floor(y / C)
  local k = r and math.ceil(r / C) or 1 -- (`r`: the nearest within it, N.GuessStopZ's)
  for dx = -k, k do
    for dy = -k, k do
      local b = ix[(cx + dx) * 65536 + cy + dy]
      for i = 1, b and #b - 2 or 0, 3 do
        local d = (b[i] - x) ^ 2 + (b[i + 1] - y) ^ 2
        if d <= bd then best, bd = b[i + 2], d end
      end
    end
  end
  return best
end
-- A stop's height when it's made (asked 2026-11-23, Thunder Bluff's east rim to the Mulgore ground below, placed on
-- the map with no height: the route went 126 yd straight off the cliff): its own; else an NPC's spot's there
-- (N.SpawnZ); else its town place's floor (N.StopHeight); else the grid's floor at the spot (N.GridFloorZ, a city
-- level's N.CityFloor); else the map's ground (N.GroundAt); else the nearest road's, shipped NPC's or town place's
-- within STOP_Z_YD. Beyond that the height's unknown: nil, never the player's. Returns z (or nil) and where it came
-- from: "own", "npc", "place", "grid", "building", "terrain", "near", "unknown". (N.StopZ reads it back: a stop's z.)
N.STOP_Z_YD = 35
-- Whether the map's ground's height z at (x, y) is far over a city grid's floors near it (the rock over them).
N.ROCK_OVER_Z = 20
function N.OverGridFloors(level, x, y, z)
  local CG = ns.CityGrid
  for name, d in pairs(ns.CityGridData or {}) do
    if (d.level or d.cont) == level and x >= d.x0 and y >= d.y0 and x < d.x0 + d.w * d.cell and y < d.y0 + d.h * d.cell then
      local c = CG and CG.City(name)
      local top
      for _, f in ipairs(c and CG.SurfacesAt(c, x, y) or {}) do top = math.max(top or f.z, f.z) end
      if top and z > top + N.ROCK_OVER_Z then return true end
    end
  end
  return false
end
-- Whether (x, y) on `level` is in a city grid's box (its margin round the city too: the ground under its cliffs).
function N.InGridBox(level, x, y)
  for _, d in pairs(ns.CityGridData or {}) do
    if (d.level or d.cont) == level and x >= d.x0 and y >= d.y0 and x < d.x0 + d.w * d.cell and y < d.y0 + d.h * d.cell then
      return true
    end
  end
  return false
end
N.STOP_GROUND_Z = 8 -- (a grid's floor this near the map's ground is the ground floor, N.GridFloorZ)
N.STOP_BUILDING_YD = 16 -- (a building's roads this near the spot: its floors, N.GuessStopZ)
N.STOP_OPEN_NEAR_CELLS = 8 -- (cells: 24 yd on a capital's 3-yd grid)
function N.GridFloorZ(level, x, y, mapZ)
  local CG = ns.CityGrid
  local name = CG and CG.GridCityAt and CG.GridCityAt(level, x, y)
  local c = name and CG.City(name)
  local ci = c and CG.CellAt(c, x, y)
  if not (ci and CG.Count(c, ci) > 0) then return nil end
  -- (never the land sealed under a floor, CityGrid.Buried, while the cell has another: a quest's spot a few yards off
  -- Ragefire Chasm's portal took the land under the Cleft of Shadow's floor, and no walk reached it, 1.4.9)
  local zs, buried = {}, {}
  for k = 0, CG.Count(c, ci) - 1 do
    local s = CG.First(c, ci) + k
    if CG.Buried and CG.Buried(c, s, ci) then buried[#buried + 1] = CG.Z(c, s) else zs[#zs + 1] = CG.Z(c, s) end
  end
  -- (the cell's only floor buried, a hole in the floor over it as by the Cleft's tunnel, or the land under the rock by
  -- it: the open floors round it within STOP_OPEN_NEAR_CELLS, the nearest ring with any)
  local i0, j0 = c.cell and math.floor((x - c.x0) / c.cell), c.cell and math.floor((y - c.y0) / c.cell)
  for r = 1, (#zs == 0 and i0 and N.STOP_OPEN_NEAR_CELLS or 0) do
    for di = -r, r do
      for dj = -r, r do
        local ii, jj = i0 + di, j0 + dj
        if math.max(math.abs(di), math.abs(dj)) == r and ii >= 0 and jj >= 0 and ii < c.w and jj < c.h then
          local cell = ii * c.h + jj
          for k = 0, CG.Count(c, cell) - 1 do
            local s = CG.First(c, cell) + k
            if not CG.Buried(c, s, cell) then zs[#zs + 1] = CG.Z(c, s) end
          end
        end
      end
    end
    if #zs > 0 then break end
  end
  if #zs == 0 then zs = buried end
  table.sort(zs)
  if #zs == 1 then return zs[1] end
  -- (several floors: placed on an interior map, its floor (`mapZ`, the map's height); on a zone's or the continent's,
  -- the ground's: the floor nearest the map's ground, else the lowest (a city under the rock, Ironforge))
  local near = mapZ
  if not near and not (ns.CityLevels and ns.CityLevels[level]) then
    local g = N.GroundAt(level, x, y)
    if g then
      local best
      for _, z in ipairs(zs) do
        if math.abs(z - g) <= N.STOP_GROUND_Z and (not best or math.abs(z - g) < math.abs(best - g)) then best = z end
      end
      if best then return best end
    end
  end
  if near then
    local best = zs[1]
    for _, z in ipairs(zs) do
      if math.abs(z - near) < math.abs(best - near) then best = z end
    end
    return best
  end
  return zs[1]
end
local function NearZ(level, x, y, r)
  local best, bd = nil, r * r
  local hs = ns.Router and ns.Router.HeightsNear and ns.Router.HeightsNear(level, x, y, r)
  for _, h in ipairs(hs or {}) do
    if h.d * h.d < bd then best, bd = h.z, h.d * h.d end
  end
  local sz = N.SpawnZ(level, x, y, math.sqrt(bd))
  if sz then best = sz end -- (nearer than the road: SpawnZ's within the road's distance)
  local base = Geo.Base and Geo.Base(level) or level
  for _, t in pairs(ns.TownPlaces or {}) do
    if t.cont == base then
      for _, p in ipairs(t) do
        if p.z and p.x then
          local d = (p.x - x) ^ 2 + (p.y - y) ^ 2
          if d < bd then best, bd = p.z, d end
        end
      end
    end
  end
  return best
end
function N.GuessStopZ(d)
  if not (d and d.x and d.y and d.cont) then return nil, "unknown" end
  if d.z ~= nil then return d.z, d.zSource or "own" end
  local cont, x, y = d.cont, d.x, d.y
  local z = N.SpawnZ(cont, x, y)
  if z then return z, "npc" end
  z = N.StopHeight(d)
  if z then return z, "place" end
  local l = ns.CityLevels and ns.CityLevels[cont]
  z = l and l.zoff and N.CityFloor and N.CityFloor(cont, x, y)
  if z then return z + l.zoff, "grid" end
  z = N.GridFloorZ(cont, x, y, d.mapZ)
  if z then return z, "grid" end
  -- (in a building with its inside (ns.Indoors), placed on the zone's map: its ground floor, the road in it nearest the
  -- ground under it (the map's ground reads none in a building, N.GroundAt); Brill's inn, its trainers upstairs)
  if not d.mapZ and N.InBuilding(cont, x, y) and ns.Router and ns.Router.HeightsNear then
    local GD = ns.Ground
    local was = GD and GD.force
    if GD then GD.force = true end
    local ok, gz = pcall(function() return GD and GD.At and GD.At(cont, x, y) end)
    if GD then GD.force = was end
    gz = ok and type(gz) == "number" and gz or nil
    if gz then
      local best
      for _, h in ipairs(ns.Router.HeightsNear(cont, x, y, N.STOP_BUILDING_YD) or {}) do
        if not best or math.abs(h.z - gz) < math.abs(best - gz) then best = h.z end
      end
      if best and math.abs(best - gz) <= N.STOP_GROUND_Z then return best, "building" end
    end
  end
  if not (ns.CityLevels and ns.CityLevels[cont]) then
    -- (the map's ground, else the shipped heights (Ground.Sample): never a road's under the hill nearby first. Item 82g:
    -- no map ground there, a stop north of Lushwater Oasis took the Wailing Caverns' road under the hill, 155 yd down)
    z = N.GroundAt(cont, x, y)
    if not z and ns.Ground and ns.Ground.Sample then
      local ok, h = pcall(ns.Ground.Sample, cont, x, y)
      z = ok and type(h) == "number" and h or nil
    end
    -- (not the rock over a city's floors: Ironforge's mountain 856 over the Hall of Thanes' way in, 2026-11-23)
    if z and not N.OverGridFloors(cont, x, y, z) then return z, "terrain" end
  end
  z = NearZ(cont, x, y, N.STOP_Z_YD)
  if z then return z, "near" end
  -- (none in range: unknown, said to a listening hook; same shape as the offline list,
  -- data/height_unknown.json)
  local hook = N.heightUnknownHook
  if hook then
    pcall(hook, { id = d.id or d.npcId or d.quest, name = d.name, cont = cont, map = d.map, x = x, y = y,
      source = d.source or (d.quest and "quest") or (d.npc and "npc") or "stop", why = "no height in range" })
  end
  return nil, "unknown"
end
-- The player followed on the stop's floor (N.StopFloor): the floor followed in a building or city, about the stop's
-- height (SAME_FLOOR_Z), near it (FLOOR_HINT_YD).
N.SAME_FLOOR_Z = 3
-- A stop's height: its own (a city place's, an NPC's), else that of the town place it's at (N.StopFloorOf's: a stop made
-- by a click on the map by Brill's Enchanting trainer, upstairs, had none, and was "arrived" under it on the ground floor
-- the player was followed on, the 1.1.5 test pass)
function N.StopHeight(d)
  if not d then return nil end
  if d.z then return d.z end
  N.StopFloorOf(d)
  return d.floorZ or nil
end
-- (`grid`: with no floor followed along the roads, the world grid's floor followed (N.GridTrackZ), for a stop in a
-- building only (N.StopInBuilding). Only ever to say "another floor" in CheckArrival, where the stop is still arrived
-- at within OFF_FLOOR_ARRIVE_YD, never "on its floor" (N.OnStopFloor) nor N.OffStopFloor's "not arrived at all": the
-- world grid's tracker doesn't follow a building grid's upper floor (it stays on the ground floor up there). Issue #1060, Dev#1355: with the
-- world grid on, the walk into Brill's inn passes 4-8 yd off its ground floor's roads, the roads' floor followed drops,
-- and the trainer upstairs was "arrived" by distance on the ground floor under it)
local function FloorNear(d, grid)
  local now = GetTime()
  if not (d and N.StopHeight(d)) then return nil end
  local px, py = N.playerX, N.playerY
  if not px or (px - d.x) ^ 2 + (py - d.y) ^ 2 > (N.FLOOR_HINT_YD or 60) ^ 2 then return nil end
  if track and track.z and now >= track.at and now - track.at < N.TRACK_STALE then
    if track.level ~= d.cont then return nil end
    return track.z
  end
  if grid then return N.FloorNearGrid(d) end
  return nil
end
-- Whether the stop stands in a building: on a building grid's floor (BuildingGrid.lua) or in one with its inside
-- (Data/Indoors.lua). Kept per stop while the building grids stay on or off.
N.stopInBuilding = setmetatable({}, { __mode = "k" })
function N.StopInBuilding(d)
  local BG = ns.BuildingGrid
  local bgOn = BG and BG.On and BG.On() or false
  local got = N.stopInBuilding[d]
  if got and got.on == bgOn then return got.v end
  local z = N.StopHeight(d)
  local on = bgOn and z and BG.At(d.cont, d.x, d.y, z) ~= nil
  local v = (on or N.InBuilding(d.cont, d.x, d.y) ~= nil) and true or false
  N.stopInBuilding[d] = { on = bgOn, v = v }
  return v
end
function N.FloorNearGrid(d)
  local z = N.GridTrackZ and N.GridTrackZ(d.cont)
  if not z or not N.StopInBuilding(d) then return nil end
  return z
end
function N.OnStopFloor(d)
  local z = FloorNear(d)
  return z ~= nil and math.abs(z - N.StopHeight(d)) <= N.SAME_FLOOR_Z
end
-- The player followed on another floor than the stop's (a building's: its roads' heights), near it: not arrived yet.
-- (down in an underground city, by its roads' heights too: as far apart as its hint says "above you" or "below you",
-- N.HEIGHT_HINT_YD; Undercity's ring under a walkway, indoor phase 2, 2026-10-06)
function N.OffStopFloor(d)
  local z = FloorNear(d)
  if z == nil then return false end
  local l = ns.CityLevels and ns.CityLevels[d.cont]
  -- (in a capital, by its roads' floors too: phase 3)
  if (l and l.zoff) or N.InCapital(d.cont, d.x, d.y) then return math.abs(z - N.StopHeight(d)) >= N.HEIGHT_HINT_YD end
  return math.abs(z - N.StopHeight(d)) > N.SAME_FLOOR_Z and N.StopFloorOf(d) ~= nil
end
-- A stop up a floor or down one with no road of its own floor near: "up" or "down" and how far, else nil (Kooki3z,
-- 2026-11-22: Acolyte Dellis stands upstairs in a library in Stormwind's Canals, and the route said "Arrived" at the
-- door; Stormwind's buildings off its streets have no insides, none in Data/Indoors.lua, and its streets' roads near
-- are 98 to 100 yd high, the NPC 104.8). Its height (N.StopHeight) against the floors near it: in a capital or a
-- building with its inside (Data/Indoors.lua), the roads with heights within OFF_FLOOR_ROAD_YD (one within OFF_FLOOR_Z
-- of its height is its floor's, and the floor followed tells the rest: N.OnStopFloor); out on the land, the ground at
-- and round it, up only and over OFF_FLOOR_LAND_Z (under the ground is a cave's, and the ground's height there is the
-- hill over it; the ground's bumps). Not down in an underground city (its own rules, N.OffStopFloor). Such a stop
-- isn't arrived at by x and y alone (CheckArrival); nor one whose roads aren't ready to tell yet (the third value,
-- `pending`: true).
N.OFF_FLOOR_Z = 4.5
N.OFF_FLOOR_ROAD_YD = 40
N.OFF_FLOOR_NEAR_YD = 10
N.OFF_FLOOR_LAND_ROAD_YD = 10
N.OFF_FLOOR_GROUND_YD = 4
N.OFF_FLOOR_ARRIVE_YD = 3
-- Whether the route followed to stop `d` (the next) still climbs (or goes down) to its floor ahead of the player: its
-- walk's heights (`fz`, else `zs`) where the player is along it (from r.followIdx, Follow's) a floor off the stop's
-- (OFF_FLOOR_Z), and a point further on within it. Then a stop a floor off isn't arrived by OFF_FLOOR_ARRIVE_YD (#1064:
-- with the world grid on, Brill inn's Mage Trainer upstairs stands 2.3 yd over the foot of its stairs, and was "arrived"
-- there on the ground floor before the climb). Past the climb, or no heights: the usual rules.
function N.ClimbAhead(d)
  local r = N.route
  local full = r and r.fullFirst
  local z = d and d == N.dest and N.StopHeight(d)
  if not (z and full and full.stop == 1 and full.cont == d.cont and full.pts) then return false end
  local floors = full.fz or full.zs
  if not floors then return false end
  local i0 = r.followIdx or 1
  local here = false
  for i = i0, math.min(i0 + 1, #full.pts / 2) do
    local f = floors[i]
    if type(f) == "number" then
      if math.abs(f - z) <= N.OFF_FLOOR_Z then return false end -- (on the climb, or on its floor: the usual rules)
      here = true
    end
  end
  if not here then return false end
  for i = i0 + 2, #full.pts / 2 do
    local f = floors[i]
    if type(f) == "number" and math.abs(f - z) <= N.OFF_FLOOR_Z then return true end
  end
  return false
end
N.NPC_BY_YD = 2
-- (an NPC serving across a counter, NPC_COUNTER_SERVICES (Data/Npcs.lua's letters: b a banker, a an auctioneer): the
-- player can't stand by it; Kooki3z 2026-11-23, "except for auctioneers and bankers, they are sometimes further away
-- like in orgrimmar". About the game's interact range across one)
N.NPC_COUNTER_YD, N.NPC_COUNTER_SERVICES = 7, "ba"
function N.NpcByYd(d)
  local Lay = ns.Layers
  if not (Lay and Lay.ShippedNpcs and d and d.npcId) then return N.NPC_BY_YD end
  local _, byId = Lay.ShippedNpcs()
  local n = byId and byId[d.npcId]
  if n and n.svc and n.svc:find("[" .. N.NPC_COUNTER_SERVICES .. "]") then return N.NPC_COUNTER_YD end
  return N.NPC_BY_YD
end
N.OFF_FLOOR_LAND_Z = 6
local offFloor = setmetatable({}, { __mode = "k" })
function N.StopOffGround(d)
  local h = d and d.x and d.y and d.cont and N.StopHeight(d)
  if not h then return nil end
  local l = ns.CityLevels and ns.CityLevels[d.cont]
  if l then return nil end
  local key = d.x .. ":" .. d.y .. ":" .. h .. ":" .. d.cont
  local c = offFloor[d]
  if c and c.key == key then
    N.lastOffFloor = { d = d, roads = c.roads }
    return c.way, c.dz
  end
  local best, limit, roads = nil, N.OFF_FLOOR_Z, nil
  local R = ns.Router
  local city = N.InCapital(d.cont, d.x, d.y) or N.InBuilding(d.cont, d.x, d.y)
  local hs = R and R.HeightsNear and R.HeightsNear(d.cont, d.x, d.y, N.OFF_FLOOR_ROAD_YD)
  -- (out of a capital's own cells and a building, roads with heights right by it (OFF_FLOOR_LAND_ROAD_YD) still tell
  -- its floor. Kooki3z 2026-11-22, Ironforge's First Aid trainer, Nissa Firestone, on a balcony at 512.5: her spot is
  -- off the city's cells, so the ground (759.8, the mountain over Ironforge) was taken, "off no", and the route said
  -- "Arrived" at 9.8 yd on the floor under her (505.5); the city's roads 2 yd from her are at 505.8 and stairs up)
  if hs and not city then
    local near = {}
    for _, e in ipairs(hs) do
      if e.d <= N.OFF_FLOOR_LAND_ROAD_YD then near[#near + 1] = e end
    end
    hs = near
  end
  if city and not hs then
    -- (the roads or their index not ready yet, made in the background in game: not known, `pending`, asked again.
    -- Taken as arrived it was "Arrived" at the door again in Kooki3z's test of #904, 2026-11-22)
    N.lastOffFloor = { d = d, roads = "not ready" }
    return nil, nil, true
  end
  if hs and hs[1] then
    -- (the floors' roads only, flat ones: a stairs road climbs past every height between its floors. Kooki3z
    -- 2026-11-22, Gelman Stonehand in Stormwind's Dwarven District, 103.4 yd up: a stairs road 2 yd off him reached
    -- 99.2, within OFF_FLOOR_Z, so he wasn't a floor off and the route said "Arrived" under him; the floor's roads are
    -- 96. None flat near: all of them, as before)
    -- (and only those about as near as the nearest: within OFF_FLOOR_NEAR_YD more. 38 yd from him a road of another
    -- level at 100 counted as his floor)
    local seen, flats, nearest = {}, false, nil
    for _, e in ipairs(hs) do
      if e.flat then flats = true break end
    end
    for _, e in ipairs(hs) do
      if (e.flat or not flats) and (not nearest or e.d < nearest) then nearest = e.d end
    end
    for _, e in ipairs(hs) do
      if (e.flat or not flats) and e.d <= nearest + N.OFF_FLOOR_NEAR_YD then
        local diff = h - e.z
        if not best or math.abs(diff) < math.abs(best) then best = diff end
      end
      if #seen < 6 then seen[#seen + 1] = string.format("%.1f@%.0f%s", e.z, e.d, e.flat and "" or "s") end
    end
    roads = table.concat(seen, " ")
  elseif city then
    -- (no road with a height near at all: not known either, never kept. A road network built without the capital's
    -- or building's roads yet would have said "not a floor off" for good)
    N.lastOffFloor = { d = d, roads = "none" }
    return nil, nil, true
  else -- (the land: its ground, up only; its bumps, OFF_FLOOR_LAND_Z)
    local r = N.OFF_FLOOR_GROUND_YD
    for _, o in ipairs({ { 0, 0 }, { r, 0 }, { -r, 0 }, { 0, r }, { 0, -r } }) do
      local g = N.GroundAt(d.cont, d.x + o[1], d.y + o[2])
      if g and (not best or math.abs(h - g) < math.abs(best)) then best = h - g end
    end
    roads = best and string.format("ground %.1f", h - best) or "no ground"
    -- (under the ground: a cave's or a city under a mountain, where the ground is the rock over it: not known)
    if best and best < 0 then best = nil end
    limit = N.OFF_FLOOR_LAND_Z
  end
  local way, dz
  if best and math.abs(best) > limit then way, dz = best > 0 and "up" or "down", math.abs(best) end
  offFloor[d] = { key = key, way = way, dz = dz, roads = roads }
  N.lastOffFloor = { d = d, roads = roads }
  return way, dz
end
-- How far the stop is over the player when that's more than UNDER_STOP_Z: by the ground under the player, out of the
-- capitals (their streets lie over the terrain, Stormwind's 40 yd), buildings, caves and the underground cities (the
-- ground there is the rock over the player); nil otherwise. A mesa's top or a tower over the ground the player is on.
N.UNDER_STOP_Z = 12
function N.PlayerUnderStop(d, px, py)
  local h = d and px and N.StopHeight(d)
  if not h or (ns.CityLevels and ns.CityLevels[d.cont]) then return nil end
  if N.InCapital(d.cont, px, py) or N.InBuilding(d.cont, px, py) then return nil end
  local R = ns.Router
  if R and R.InLayeredCave and R.InLayeredCave(d.cont, px, py) then return nil end
  local g = N.GroundAt(d.cont, px, py)
  if g and h - g > N.UNDER_STOP_Z then return h - g end
  return nil
end
-- An NPC's stop (`npcId`) whose NPC the player reached: its window opened (N.OnNpcWindow, from Layers.OnNpcWindow), or
-- it's the target and within the game's interact range (CheckInteractDistance on the target, index NPC_INTERACT: about
-- 10 yd; read only). The game gives no player height, so this is how an NPC upstairs is known reached.
N.NPC_INTERACT = 3
function N.NpcReached(d)
  local id = d and d.npcId
  if not id then return false end
  if d.npcMet then return true end
  if not (UnitGUID and CheckInteractDistance) then return false end
  local secret = ns.IsSecret or function() return false end
  local ok, guid = pcall(UnitGUID, "target")
  if not ok or secret(guid) or N.NpcOf(guid) ~= id then return false end
  -- (ns.InteractDistance: never in combat, where the game blocks the call; it's asked every redraw and arrow update
  -- here, so a fight by the quest giver raised the "blocked action" error; item 263)
  return ns.InteractDistance and ns.InteractDistance("target", N.NPC_INTERACT) == true or false
end
-- NPC `id`'s window opened (Layers.OnNpcWindow): the route's next stop at it is reached.
function N.OnNpcWindow(id)
  if not id then return end
  local d = N.dest
  if d and d.npcId == id then d.npcMet = true end
end
-- Why a stop with an NPC or a height was arrived at (Kooki3z, 2026-11-22: "still arrived too early", no video): one
-- line in the chat, once a stop, with the debug log on (Options > Help, ns.Debug) or `/agps debug arrival`
-- (N.debugArrival), and in the debug log: the rule (distance, floor, within 3 yd, npc reached, quest...), the yards,
-- the stop's height, N.StopOffGround's answer and the road heights it saw (z@yards, "not ready", "none"), the floor
-- followed, the target's creature id and whether it's in interact range.
N.debugArrival = false
function N.ArrivalWhy(d, px, py, cont, why, off, dz, pending)
  if not d or d.arrivalSaid or not (d.npcId or d.z) then return end
  local D = ns.Debug
  if not (N.debugArrival or (D and D.on)) then return end
  d.arrivalSaid = true
  local lo = N.lastOffFloor
  local roads = lo and lo.d == d and lo.roads or "-"
  local tid, near = nil, nil
  if UnitGUID then
    local ok, guid = pcall(UnitGUID, "target")
    if ok and not (ns.IsSecret and ns.IsSecret(guid)) then tid = N.NpcOf(guid) end
  end
  if tid and ns.InteractDistance then near = ns.InteractDistance("target", N.NPC_INTERACT) end
  local yd = px and d.x and math.sqrt((d.x - px) ^ 2 + (d.y - py) ^ 2) or -1
  local fz = N.FollowedZ(d.cont)
  local line = string.format("arrived %s (%s): %.1f yd, stop z %s, off %s%s, roads %s, floor %s, target %s%s, npc %s",
    tostring(d.name), why, yd, d.z and string.format("%.1f", d.z) or "-", tostring(off or (pending and "pending") or "no"),
    dz and string.format(" %.1f", dz) or "", roads, fz and string.format("%.1f", fz) or "-", tostring(tid or "-"),
    near == nil and "" or (near and " in range" or " out of range"), tostring(d.npcId or "-"))
  ns.Print(line)
  if D and D.Log then D.Log("arrival", { line = line }) end
end
-- Near a stop up or down a floor with no road there (N.StopOffGround), the way on in the directions: "Go into the
-- building, then up the stairs" (the route itself ends outside), within INTO_BUILDING_YD of it.
N.INTO_BUILDING_YD = 40
function N.IntoBuildingText(px, py, cont)
  local d = N.dest
  if not (d and px) or N.PlayerLevel(cont) ~= d.cont then return nil end
  if (d.x - px) ^ 2 + (d.y - py) ^ 2 > N.INTO_BUILDING_YD ^ 2 or N.NpcReached(d) then return nil end
  local way = N.StopOffGround(d)
  if not way then return nil end
  -- (only with the player known to be on another floor than the stop: standing by Nissa Firestone on her balcony it
  -- said "Go into the building, then up the stairs"; Kooki3z 2026-11-23)
  local zp, h = N.PlayerHeightNear(d.cont, px, py), N.StopHeight(d)
  if not (zp and h) or math.abs(h - zp) <= N.OFF_FLOOR_Z then return nil end
  way = h > zp and "up" or "down"
  if way == "down" then return "|cff80c0ff" .. L["Go into the building, then down the stairs"] .. "|r" end
  return "|cffffc080" .. L["Go into the building, then up the stairs"] .. "|r"
end
-- (in a capital's own cells too (indoor routes phase 3, 2026-10-06): its roads have their floors, `nz`)
-- The player's height, for the height hints: the floor followed, else the roads by the player when they're all one floor
-- (within TRACK_STEP: a floor and a stairs road up from it can't tell which the player is on), else out on the land the
-- ground under them; never the terrain in a capital, a building, a cave or an underground city, where it's the rock or
-- the land over them (Kooki3z 2026-11-23, by Nissa Firestone on her balcony in Ironforge: "Below you, 251 yd down",
-- the mountain's top at 760 over her 512.5). Nil when not known.
N.GRID_OVER_GROUND_Z = 3
function N.PlayerHeightNear(cont, px, py)
  if not (cont and px) then return nil end
  local fz = N.FollowedZ(cont)
  if fz then return fz end
  if ns.CityLevels and ns.CityLevels[cont] then return nil end
  -- (the world grid's floor followed where it stands over the ground: in the water, on a plank or a pier over the sea's
  -- bottom. Item 123, Kooki3z at Booty Bay's plank: "Above you, 26 yd up" by the sea's bottom 10 yd under him)
  local gt = N.GridTrackZ(cont)
  if gt then
    local g = N.GroundAt(cont, px, py)
    if g and gt > g + N.GRID_OVER_GROUND_Z then return gt end
  end
  local R = ns.Router
  local hs = R and R.HeightsNear and R.HeightsNear(cont, px, py, N.TRACK_YD)
  if hs and hs[1] then
    local lo, hi = hs[1].z, hs[1].z
    for _, e in ipairs(hs) do lo, hi = math.min(lo, e.z), math.max(hi, e.z) end
    if hi - lo <= N.TRACK_STEP then return hs[1].z end
    return nil
  end
  if N.InCapital(cont, px, py) or N.InBuilding(cont, px, py)
      or (R and R.InLayeredCave and R.InLayeredCave(cont, px, py)) then
    return nil
  end
  if not hs then return nil end -- (the roads not ready yet: no guess)
  return N.GroundAt(cont, px, py)
end

-- Rooms reached only through a teleporter (a Transports row's `room`, its end: Stormwind's mage trainers' room under the
-- city, by the Wizard's Sanctum's portal at the top of its tower; asked 2026-11-17, "Path here says below but the trainer
-- is actually at the top of the tower through a portal", issue #565). A stop with its height within ROOM_Z of the room
-- end's, within ROOM_YD of it, is in the room: the plan reaches it only through the teleporter (N.Plan), it's never
-- arrived at from the street over it, and no "Below you" is said for it.
N.ROOM_YD, N.ROOM_Z = 60, 15
-- (the player in the room: put exactly on its landing (ROOM_LAND_YD), facing the way the portal turns you (ROOM_FACE
-- radians). The game gives no height and the tower's stairs pass the portal at street level, so nothing else tells
-- the room from the street over it; out again by the portal back up, or ROOM_YD from its end)
N.ROOM_LAND_YD, N.ROOM_FACE = 1.5, 0.01
N.roomIn = nil -- (the row the player is in the room of, or nil)
-- (or a hop there: moved ROOM_HOP_YD or more faster than ROOM_HOP_SPEED yd/s (an epic mount runs 14; the text looks every
-- 0.25 s), onto within ROOM_HOP_LAND_YD of its landing.
-- 2026-11-17, the player through the portal and still told to take it: put 1.4 yd off the server's spot, and running
-- on, the landing's exact spot and facing were never seen)
N.ROOM_HOP_YD, N.ROOM_HOP_SPEED, N.ROOM_HOP_LAND_YD = 5, 25, 6
local roomLast -- ({ x, y, cont, time }: the player's spot when RoomWatch last looked)
local function RoomEnd(t)
  local s = t.room
  if s == 1 then return t[1], t[2], t[3], t.z1, t.land1, t.land2 end
  return t[4], t[5], t[6], t.z2, t.land2, t.land1
end
function N.StopRoom(d)
  if not (d and d.z and d.x) then return nil end
  for i, t in ipairs(ns.Transports or {}) do
    if t.room then
      local c, x, y, z = RoomEnd(t)
      if z and c == d.cont and (x - d.x) ^ 2 + (y - d.y) ^ 2 <= N.ROOM_YD ^ 2 and math.abs(d.z - z) <= N.ROOM_Z then
        return i
      end
    end
  end
  return nil
end
function N.RoomWatch(px, py, cont)
  if not px then return end
  local face
  local now = GetTime and GetTime() or 0
  local last = roomLast
  roomLast = { px, py, cont, now }
  local hop = last and last[3] == cont and now > last[4] and (px - last[1]) ^ 2 + (py - last[2]) ^ 2 >= N.ROOM_HOP_YD ^ 2
    and math.sqrt((px - last[1]) ^ 2 + (py - last[2]) ^ 2) >= N.ROOM_HOP_SPEED * (now - last[4])
  local hop2 = N.ROOM_HOP_LAND_YD ^ 2
  for i, t in ipairs(ns.Transports or {}) do
    if t.room and t.face then
      local c, x, y, _, inLand, outLand = RoomEnd(t)
      if c == cont and inLand and outLand and (x - px) ^ 2 + (y - py) ^ 2 <= (N.ROOM_YD * 2) ^ 2 then
        face = face or (Geo.Facing and Geo.Facing()) or false
        local faced = face and math.abs(face - t.face) <= N.ROOM_FACE
        local dIn, dOut = (px - inLand[1]) ^ 2 + (py - inLand[2]) ^ 2, (px - outLand[1]) ^ 2 + (py - outLand[2]) ^ 2
        if (faced and dIn <= N.ROOM_LAND_YD ^ 2) or (hop and dIn <= hop2) then
          if N.roomIn ~= i then N.roomIn = i Changed() end
        elseif N.roomIn == i and ((faced and dOut <= N.ROOM_LAND_YD ^ 2) or (hop and dOut <= hop2)) then
          N.roomIn = nil
          Changed()
        end
      end
      if N.roomIn == i and (c ~= cont or (x - px) ^ 2 + (y - py) ^ 2 > N.ROOM_YD ^ 2) then N.roomIn = nil end
    end
  end
end

-- In a city (an underground city's level, a capital's own cells) with the next stop outside it (asked 2026-11-15: "pause
-- recalculating routes while inside the city only for destinations outside the city to save on compute"): the route is
-- kept while the player is on it, never worked out again by time, distance walked or a finished terrain search; off it,
-- worked out again as anywhere (a route kept from another way would point them back). Out of the city, as before.
function N.CityHold(px, py, level)
  local d = N.dest
  if not (d and px and d.cont) or d.corpse then return false end
  local l = ns.CityLevels and ns.CityLevels[level]
  if l then return not l.instance and d.cont ~= level end
  local P = ns.Passability
  if not (P and P.OverlayRaw) then return false end
  local _, o = P.OverlayRaw(level, px, py)
  if not (o and o.capital) then return false end
  if Geo.Base(d.cont) ~= level then return true end
  if d.cont ~= level then return true end -- (down a city's level from a capital: another place)
  local _, od = P.OverlayRaw(level, d.x, d.y)
  return od ~= o
end
function N.InCapital(level, px, py)
  local R = ns.Router
  return px and R and R.CapitalAt and R.CapitalAt(level, px, py) or false
end
-- Whether the game's map for the player is a capital's (Data/Capitals.lua's uiMap), its edges too (Ironforge's Tinker
-- Town and the tram's end lie outside its city grid, N.InCapital). Under a mountain there with IsIndoors false (mounts
-- allowed), its streets are not the ground's (Router.OffUnderground; test_tram_ride, 2026-11-24).
function N.InCapitalMap()
  local map = C_Map and C_Map.GetBestMapForUnit and C_Map.GetBestMapForUnit("player")
  if not map then return false end
  for _, list in pairs(ns.Capitals or {}) do
    for _, c in ipairs(list) do
      if c[3] == map then return true end
    end
  end
  return false
end
-- (a hearthstone into an inn with its inside lands the player on the innkeeper's floor (the bind point): followed from
-- there. Its floor wasn't known in there till they walked out of a door, and a trainer upstairs was "arrived" under it,
-- the 1.1.5 test pass. Taken within HEARTH_TRACK_YD of where it landed, HEARTH_TRACK_SECONDS after; Teleports.lua)
N.HEARTH_TRACK_YD, N.HEARTH_TRACK_SECONDS = 6, 120
N.INN_PLACE_YD = 30 -- (the town's inn among its places, ns.TownPlaces: "Brill Inn", its innkeeper's height)
N.TRACK_JUMP_YD = 40 -- (moved this far since the last look: a teleport, a hearth; followed from scratch)
local hearthed -- { level, x, y, at }
function N.Hearthed(level, x, y)
  hearthed = level and x and y and { level = level, x = x, y = y, at = GetTime() } or nil
  trackLook.x = nil -- (a failed look's still-player backoff: the hearth changes its answer, look again)
end
-- The innkeeper's floor at (px, py): the height of the roads near (hs) nearest the town's inn place's, or nil.
local function InnFloor(level, px, py, hs)
  local base = Geo.Base(level)
  local inn
  for _, t in pairs(ns.TownPlaces or {}) do
    if t.cont == base then
      for _, p in ipairs(t) do
        if p.z and type(p[1]) == "string" and p[1]:find(" Inn$")
            and (p.x - px) ^ 2 + (p.y - py) ^ 2 <= N.INN_PLACE_YD ^ 2 then inn = p end
      end
    end
  end
  if not inn then return nil end
  local best
  for _, h in ipairs(hs) do
    if math.abs(h.z - inn.z) <= N.SAME_FLOOR_Z and (not best or math.abs(h.z - inn.z) < math.abs(best - inn.z)) then
      best = h.z
    end
  end
  return best
end
-- Outdoors by a building with its inside (the game says so: IsIndoors, which is true in its rooms) with no road of
-- floor `z` within TRACK_OUT_YD (`hs`: HeightsNear's): the player isn't on that floor, they're out on the land. The
-- floor followed is let go and taken again where it's clear (2026-11-05: outside Brill inn's door the floor followed
-- was still its upstairs, and the route went in, up and back down). Not in a capital (its streets are outdoors, on
-- floors over floors) or a city's level.
function N.OutsideFloor(level, px, py, hs, z)
  if (ns.CityLevels and ns.CityLevels[level]) or not (ns.Indoors and ns.Indoors[level] and N.InBuilding(level, px, py))
      or N.Indoors() ~= false or N.InCapital(level, px, py) then
    return false
  end
  for _, h in ipairs(hs or {}) do
    if h.d <= N.TRACK_OUT_YD and math.abs(h.z - z) <= N.TRACK_STEP then return false end
  end
  return true
end
-- The height of the route's own floor under (px, py) on `level`: its leg within TRACK_ROUTE_YD near where it's
-- followed, by the route's heights (`fz`, a city grid's), or nil. Taken by N.TrackCityZ while the player walks the
-- route at about that height: a ramp down under a road over it (Orgrimmar's way out to Razor Hill, 2026-11-23: the
-- floor followed stayed on the road overhead at 24 while the route went down to 16 under it, then jumped, and the
-- route was worked out again in the city).
N.TRACK_ROUTE_YD, N.TRACK_ROUTE_LEGS = 3, 8
function N.RouteFloorAt(level, px, py)
  local r = N.route
  local full = r and r.fullFirst
  local fz = full and full.fz
  if not (fz and full.cont == level and full.pts) then return nil end
  local pts = full.pts
  local i0 = math.max(1, (r.followIdx or 1) - 1)
  local best, bz = N.TRACK_ROUTE_YD ^ 2, nil
  for i = i0, math.min(#pts / 2 - 1, i0 + N.TRACK_ROUTE_LEGS) do
    local za, zb = fz[i], fz[i + 1]
    if za and zb then
      local ax, ay, bx, by = pts[2 * i - 1], pts[2 * i], pts[2 * i + 1], pts[2 * i + 2]
      local vx, vy = bx - ax, by - ay
      local L2 = vx * vx + vy * vy
      local t = L2 > 0 and math.max(0, math.min(1, ((px - ax) * vx + (py - ay) * vy) / L2)) or 0
      local dx, dy = ax + vx * t - px, ay + vy * t - py
      local d2 = dx * dx + dy * dy
      if d2 <= best then best, bz = d2, za + (zb - za) * t end
    end
  end
  return bz
end
-- Whether the player is indoors in halls under the ground with their roads' heights (the roads near UNDER_GROUND_Z or
-- more under the map's ground: Blackrock Mountain's halls by Blackrock Spire's and Blackrock Depths' doors, floors over
-- floors, 255 and 266 there under the mountain at 561): their floor followed as in a building (TrackCityZ), so the
-- route keeps to it and a stop's floor tells arrival, as an NPC's. Kooki3z 2026-11-23, by Blackrock Spire's door: the
-- route started on one floor and then the other as the nearest road changed, "said 3 yd up then went away", a U-turn.
function N.InHallsUnderGround(level, px, py)
  local R = ns.Router
  if N.Indoors() ~= true or not (px and R and R.HeightsNear and R.GroundZ) then return false end
  local hs = R.HeightsNear(level, px, py, N.TRACK_YD)
  local gz = hs and hs[1] and R.GroundZ(level, px, py)
  return gz ~= nil and hs[1].z < gz - N.UNDER_GROUND_Z
end
-- Whether the world grid has floors over floors at (px, py) on `level`: surfaces there more than TRACK_STEP apart in
-- height. In halls under the ground the roads near the player may all be one floor's while the player stands on
-- another with no road (item 89, Kooki3z 2026-11-25: on Blackrock Mountain's ring over the lava, 261, his recorded walk
-- on the Molten Span's floor, 182, passes under it; the start took the span's road as his floor and the route to
-- Blackrock Depths went from under him, not down the ring). There the start's floor is left to the grid's own
-- (N.TrackGridZ: followed, else the highest surface under the ground).
function N.GridStackedAt(level, px, py)
  local WG = ns.WorldGrid
  if not (px and WG and WG.On and WG.On() and WG.SurfacesAt and WG.Cont) then return false end
  local c = WG.Cont(level)
  if not c then return false end
  local ok, ss = pcall(WG.SurfacesAt, c, px, py)
  if not (ok and ss and ss[1]) then return false end
  local lo, hi = ss[1].z, ss[1].z
  for _, e in ipairs(ss) do
    if e.z < lo then lo = e.z elseif e.z > hi then hi = e.z end
  end
  return hi - lo > N.TRACK_STEP
end
-- The floor the height band (HeightBand.lua: range checks to NPCs standing still nearby) puts the player on among the
-- roads near (hs), when it rules out `z` (nil: none followed yet) and the roads near in it are all one floor (within
-- TRACK_STEP): z, flat, edge of the nearest of them. Nil when there's no band, it allows `z`, or it can't tell.
function N.BandFloor(level, px, py, hs, z, band)
  local HB = ns.HeightBand
  if not (HB and hs and hs[1]) then return nil end
  if band == nil then band = HB.Here(level, px, py) end
  if not band or (z and HB.InBand(band, z)) then return nil end
  local keep = HB.Keep(band, hs, "z")
  if not keep then return nil end
  for _, h in ipairs(keep) do
    if math.abs(h.z - keep[1].z) > N.TRACK_STEP then return nil end
  end
  HB.NotePick(keep[1].z, z and "band: not the floor followed" or "band")
  return keep[1].z, keep[1].flat, keep[1].edge
end
-- The city's grid's floor (CityGrid.lua, the option on) within TRACK_STEP of `z` in the player's cell at (px, py) on
-- `level`, nearest `z`, or nil (1.4.8; the data volunteers' route flips, Kooki3z approved 2026-12-05). The capitals'
-- roads don't run everywhere the player walks: down Orgrimmar's Drag the street (28) goes on under a bridge (44) with
-- only the bridge's road there, and the Cleft of Shadow's floor has none along it under the walkways over it (28, 51).
-- With no road at about the floor followed near, N.TrackCityZ took the player as off it, onto the road overhead, or
-- lost it and started again on the nearest road's floor up there; the route worked out again from up there went back
-- and round, and turned again further on. The grid has those floors: where it has the floor followed right here, it's
-- followed on it. (CITY_GRID_UNDER false: as before 1.4.8)
N.CITY_GRID_UNDER = true
function N.CityGridFloorAt(level, px, py, z)
  local CG = ns.CityGrid
  if not (N.CITY_GRID_UNDER and z and CG and CG.On and CG.On() and CG.GridCityAt and CG.CityNow and CG.SurfacesAt
      and CG.CellAt) then
    return nil
  end
  local name = CG.GridCityAt(level, px, py)
  local c = name and CG.CityNow(name)
  if not c then return nil end
  local ci = CG.CellAt(c, px, py)
  local best, bd
  for _, f in ipairs(ci and CG.SurfacesAt(c, px, py) or {}) do
    local d = math.abs(f.z - z)
    -- (never the land under a floor with no way out, CG.Buried: 1.4.9, the land under the Cleft of Shadow's floor held
    -- the floor followed, and no route came from it)
    if f.ci == ci and d <= N.TRACK_STEP and (not bd or d < bd) then
      -- (its flood not worked out yet, in a frame of the game's: in a background job first, CG.SealedLater, and no grid
      -- floor meanwhile, as CG.TrackFloor's own fresh pick. In the frame it was up to 45 ms on the slow client's clock
      -- walking onto a new patch of Orgrimmar's grid, item 281)
      if CG.SealedLater and CG.SealedLater(c, { f }, name) then return nil end
      if not (CG.Buried and CG.Buried(c, f.s, f.ci)) then best, bd = f.z, d end
    end
  end
  return best
end
function N.TrackCityZ(level, px, py)
  -- (on a flight: not walked, nothing followed; started again where it lands. Orgrimmar, 2026-11-15: flown in over the
  -- city, the floor followed was the streets' under the wind rider, kept on landing up on the tower (no road at that
  -- height up there): by Doras "Above you, 36 yd up", the route down and back up the tower)
  if UnitOnTaxi and UnitOnTaxi("player") then
    track = nil
    return nil
  end
  local l = ns.CityLevels and ns.CityLevels[level]
  -- (a cave with floors over floors only with the player indoors, IsIndoors: outdoors they're on the ground over it,
  -- not on its floor under them. Kooki3z 2026-11-23: over Wailing Caverns' door its floor 138 yd down was followed, and
  -- the walk to the door went straight down to it; Router.CaveDown's rule)
  local building = not l and px and ((ns.Indoors and ns.Indoors[level] and N.InBuilding(level, px, py))
    or N.InCapital(level, px, py) or (N.Indoors() ~= false and ns.Router and ns.Router.InLayeredCave
      and ns.Router.InLayeredCave(level, px, py)) or N.InHallsUnderGround(level, px, py))
  if not ((l and not l.instance) or building) or not (px and ns.Router and ns.Router.HeightsNear) then return nil end
  local now = GetTime()
  -- (followed a moment ago on this level; not since TRACK_STALE, or the clock went back: started again)
  local same = track and track.level == level and now >= track.at and now - track.at < N.TRACK_STALE
    and (px - track.x) ^ 2 + (py - track.y) ^ 2 <= N.TRACK_JUMP_YD ^ 2
  if same and now - track.at < N.TRACK_EVERY then return track.z end
  -- (standing still, the same roads give the same height: the last one kept, searched again only every
  -- TRACK_STILL_EVERY, so a road rebuilt under a still player is picked up within it; the idle sweep's
  -- biggest cost, 2026-10-07)
  if same and px == track.x and py == track.y and now - (track.look or track.at) < N.TRACK_STILL_EVERY then
    track.at = now
    return track.z
  end
  -- (and down in a city's level the same: Undercity, its floor not clear where the player stands (the roads near on
  -- several floors), was looked for again on every look of the arrow's and the map's, a few a second, standing still.
  -- Its roads' heights near (Router.HeightsNear) over Undercity's stacked roads, 26 ms and 4.4 MB on the slow client's
  -- clock each time: Kooki3z's StutterAlert, 2026-12-13, 1.4.11, with the map expanded in Undercity, a 35-100 ms frame
  -- every 5 s and the garbage collector's 50-215 MB sweeps. Item 1412-stutter)
  if (building or (l and not l.instance)) and not same and now >= trackLook.at
      and now - trackLook.at < (px == trackLook.x and py == trackLook.y and N.TRACK_STILL_EVERY or N.TRACK_EVERY) then
    return nil
  end
  trackLook.at, trackLook.x, trackLook.y = now, px, py
  local hs = ns.Router.HeightsNear(level, px, py, N.TRACK_YD)
  if same and track.z and N.OutsideFloor(level, px, py, hs, track.z) then same, track = false, nil end
  if not (hs and hs[1]) then return same and track.z or nil end
  local z, flat, edge
  if same and track.z then
    -- (the nearest road at about the last height: the one walked on. Not the one closest in height: at a stair's foot
    -- that was the floor it leaves, and the height never went up.) In a building with its inside, another floor's road
    -- (stairs too: a building's are narrow, walked on their middle) is taken only standing on it (TRACK_ON_YD): beside
    -- Brill inn's cellar stairwell its upper flight's middle, 2.7 yd off, was nearer than the ground floor's road, 6.1
    -- yd off, and the floor followed went down it to the cellar (QA, 2026-10-07: routes then planned
    -- from the cellar). Not in a capital or Undercity: their stairs are wide, walked anywhere across.
    -- Off stairs onto a floor stood on, up to TRACK_STAIR_OFF (2026-11-05): Brill inn's stairs end 3 yd over its
    -- ground floor, a yard from it, and its passage runs beside them. Walked a yard off their middle the floor followed
    -- stayed at their foot, over TRACK_STEP from the passage, went back up them beside it, and outside the door the
    -- route went in, up and back down. Not onto stairs (under them, the passage jumped up onto their middle) and never
    -- from one floor to another (floors over floors): TRACK_STEP.
    local indoor = N.InBuilding(level, px, py)
    -- (on the route, at about its height: its own floor, N.RouteFloorAt; not a road over or under it)
    -- (not in halls under the ground where the world grid's floors are stacked: there the route's heights are the
    -- grid's cells' along it, its turns over turns a few yards apart, and on Blackrock Mountain's switchback down to
    -- Blackrock Depths the floor followed slid down them to the turn under the player (1.4.2). The roads' own, below)
    local rz = not indoor and not (not l and N.InHallsUnderGround(level, px, py) and N.GridStackedAt(level, px, py))
      and N.RouteFloorAt(level, px, py)
    if rz and math.abs(rz - track.z) <= N.TRACK_STEP then z, flat, edge = rz, track.flat, nil end
    -- (first the roads joined to the one followed, N.TRACK_JOINED_YD)
    local joined = track.edge and track.graph == (ns.Router.DebugGraph and ns.Router.DebugGraph(level)) -- (the same build)
      and ns.Router.EdgesJoined and ns.Router.EdgesJoined(level, track.edge, N.TRACK_JOINED_YD)
    if joined and not indoor and not z then
      for _, h in ipairs(hs) do
        if joined[h.edge] and math.abs(h.z - track.z) <= N.TRACK_STEP then
          z, flat, edge = h.z, h.flat, h.edge
          break
        end
      end
    end
    -- (in halls under the ground: up or down a ramp stood on (TRACK_ON_YD), no road of the floor followed stood on, the
    -- ramp's height up to a ramp's climb for the way walked since the last look (TRACK_RAMP_SLOPE, at most TRACK_STEP
    -- past TRACK_STEP). 1.4.15: walked up from the door of Blackrock Depths, Forgewright's Tomb's coil leaves the Molten
    -- Span (181) at about 0.6 yd up a yard, on a road not joined to the span's; between two looks the walk was 4.1 yd
    -- up it, past TRACK_STEP, the span's road still near, and the span's 181 was kept the whole way up to the ring
    -- (264): every route worked out again started down on the span)
    -- (the way walked counted from where a road of the floor followed was last stood on, track.ox/oy, not from the last
    -- look: walked up from the span onto the coil's foot (3.5 yd over the span's road), the span's road joined to the one
    -- followed and within TRACK_JOINED_YD kept 181 for the first yards of the climb, and by the look after it the coil
    -- was more than one look's climb over it. The floor sweep's walks up every ramp, test_floor_sweep_1415)
    if not z and not indoor and not l and N.InHallsUnderGround(level, px, py) then
      local on, held = nil, false
      for _, h in ipairs(hs) do
        if h.d <= N.TRACK_ON_YD then
          if not on or h.d < on.d then on = h end
          if math.abs(h.z - track.z) <= N.TRACK_SAME_Z then held = true end
        end
      end
      local moved = math.sqrt((px - (track.ox or track.x)) ^ 2 + (py - (track.oy or track.y)) ^ 2)
      if on and not held
          and math.abs(on.z - track.z) <= N.TRACK_STEP + math.min(N.TRACK_STEP, moved * N.TRACK_RAMP_SLOPE) then
        z, flat, edge = on.z, on.flat, on.edge
      end
    end
    for _, h in ipairs(z and {} or hs) do
      local dz = math.abs(h.z - track.z)
      local step = indoor and h.d <= N.TRACK_ON_YD and h.flat and track.flat == false and N.TRACK_STAIR_OFF
        or N.TRACK_STEP
      if not z and dz <= step and (not indoor or dz <= N.TRACK_SAME_Z or h.d <= N.TRACK_ON_YD) then
        z, flat, edge = h.z, h.flat, h.edge
      end
    end
    -- (no road at about the floor followed near, but the city's grid has that floor right here: followed on the grid's
    -- floor, not taken as left or lost; N.CityGridFloorAt)
    if not z and not indoor then
      local gz = N.CityGridFloorAt(level, px, py, track.z)
      if gz then
        z, flat, edge = gz, track.flat, nil
        N.stats = N.stats or {}
        N.stats.trackOnCityGrid = (N.stats.trackOnCityGrid or 0) + 1
      end
    end
    -- (in a capital's streets, off the floor followed: no road of it within TRACK_LEFT_YD, the player on another's
    -- (TRACK_ON_YD) and the roads near all that one floor. Orgrimmar, 2026-11-15: down the slope from a road that ends
    -- at 24 by the inn's door (no road on to the inn's floor, 16) the floor followed stayed 24, and by Innkeeper
    -- Gryshka "Below you, 9 yd down", the route 116 yd out and round. Not in a building, a cave, Undercity: stacked)
    if not z and not indoor and not l and hs[1].d <= N.TRACK_ON_YD and N.InCapital(level, px, py)
        and not (ns.Router.InLayeredCave and ns.Router.InLayeredCave(level, px, py)) then
      local on, left = hs[1], true
      for _, h in ipairs(hs) do
        if math.abs(h.z - on.z) > N.TRACK_STEP then left = false end
      end
      for _, h in ipairs(left and ns.Router.HeightsNear(level, px, py, N.TRACK_LEFT_YD) or {}) do
        if math.abs(h.z - track.z) <= N.TRACK_STEP then left = false end
      end
      if left then z, flat, edge = on.z, on.flat, on.edge end
    end
    -- (down in a city's level, no road of the floor followed within TRACK_LEFT_YD: dropped off a ledge, or the floor
    -- followed was wrong. Taken again where the roads near are all one floor, else let go (unknown: the route starts on
    -- any floor). Undercity, 2026-11-15: dropped 17 yd into the Trade Quarter, "Below you, 17 yd down" stayed and the
    -- route said turn around, "never reconsidered after the player actually drops")
    if not z and l and not l.instance and not indoor then
      local onFloor = false
      for _, h in ipairs(ns.Router.HeightsNear(level, px, py, N.TRACK_LEFT_YD) or {}) do
        if math.abs(h.z - track.z) <= N.TRACK_STEP then onFloor = true break end
      end
      if not onFloor then
        local on, one = hs[1], true
        for _, h in ipairs(hs) do
          if math.abs(h.z - on.z) > N.TRACK_STEP then one = false end
        end
        if not one then
          track = nil
          return nil
        end
        z, flat, edge = on.z, on.flat, on.edge
      end
    end
    -- (lost by a stairs road out in the open: no road near at the floor followed, a stairs road's within
    -- TRACK_LEFT_YD. Let go: unknown, taken again where it's clear. Orgrimmar's Wind Rider tower, 2026-11-15: its stairs road coils
    -- tight, its turns stacked, and the ramp walked runs yards off it; a few yards off, the turn near was over
    -- TRACK_STEP from the last height and the floor followed stayed at its foot (24) the whole climb: by Doras "Above
    -- you, 36 yd up", never arrived)
    if not z and not indoor then
      for _, h in ipairs(ns.Router.HeightsNear(level, px, py, N.TRACK_LEFT_YD) or {}) do
        if h.stair then
          track = nil
          return nil
        end
      end
    end
    if not z then z, flat, edge = track.z, track.flat, track.edge end
    -- (item 104: the height band rules the floor followed out, the roads near in it all one floor: that one. A lift
    -- ridden, a drop, a floor followed wrong. Not near a floor told by an NPC's window, Nav.AnchorFloor)
    if not track.anchored then
      local bz, bflat, bedge = N.BandFloor(level, px, py, hs, z)
      if bz then z, flat, edge = bz, bflat, bedge end
    end
  else
    -- (the start: a lift's bottom, the zone text's rooms, the nearest road; in a building, the floor followed when the
    -- game was last left here (a /reload upstairs), else where its roads near are all one floor: at its door)
    -- (the Deeprun Tram's ways in only on coming out of it: the keep's road runs 25 yd over Stormwind's)
    local outOfTram = N.tramAt and now >= N.tramAt and now - N.tramAt < N.TRAM_OUT_SECONDS
    -- (a dungeon's portal: its floor only on coming out of that dungeon. Not standing over or under it: Molten Core's
    -- portal on Blackrock Mountain's span floor, 181, lies under the ring over the lava, 262, and walking the ring to
    -- Blackrock Depths (1.4.4, Kooki3z's run 2026-11-29) the floor followed started down on the span within TRACK_LIFT_YD
    -- of it, the route went from there, "Leave the road" off the ring, and on along the ring no route was worked out)
    local ia = N.instanceAt
    local outOf = ia and now >= ia.at and now - ia.at < N.TRAM_OUT_SECONDS and ia.level
    -- (item 104: the height band from range checks to NPCs standing still nearby, when there's one: a start it rules
    -- out (a lift's foot, the floor of a /reload, the innkeeper's) isn't taken, and the roads out of it don't count)
    local HB = ns.HeightBand
    local band = HB and HB.Here(level, px, py)
    local function Allowed(cz) return cz and (not band or HB.InBand(band, cz)) and cz or nil end
    for _, t in ipairs(ns.Transports or {}) do
      if t[8] ~= "tram" then
        if t[1] == level and t.z1 and (t[8] ~= "portal" or (outOf and t[4] == outOf))
            and (t[2] - px) ^ 2 + (t[3] - py) ^ 2 <= N.TRACK_LIFT_YD ^ 2 then z = t.z1 end
      elseif outOfTram then
        for e = 1, 2 do
          local c, x, y = t[e * 3 - 2], t[e * 3 - 1], t[e * 3]
          local ez = e == 1 and t.z1 or t.z2
          if c == level and ez and (x - px) ^ 2 + (y - py) ^ 2 <= N.TRACK_LIFT_YD ^ 2 then z = ez end
        end
      end
    end
    z = Allowed(z)
    if not z and building then z = Allowed(Resumed(level, px, py)) end
    if not z and building and hearthed and hearthed.level == level and now - hearthed.at < N.HEARTH_TRACK_SECONDS
        and (px - hearthed.x) ^ 2 + (py - hearthed.y) ^ 2 <= N.HEARTH_TRACK_YD ^ 2 then
      z = Allowed(InnFloor(level, px, py, hs))
      if z then hearthed = nil end -- (taken once)
    end
    -- (else only where it's clear: the roads near the player, of the zone text's rooms' heights, all on one floor.
    -- Under a walkway the nearest road is the walkway's: started up there, the route went the long way round; until
    -- the player reaches a clear spot, no height, and the route starts on any floor, as before)
    if not z then
      local zt = GetMinimapZoneText and GetMinimapZoneText()
      local lo, hi
      if l and ns.GPS and ns.GPS.ZoneTextBand then lo, hi = ns.GPS.ZoneTextBand(Geo.Base(level), px, py, zt, l.wmo) end
      -- (the band's roads only, when it leaves any: Brill inn by its innkeeper has roads near on every floor)
      local near = band and HB.Keep(band, hs, "z") or hs
      local first, clear = nil, true
      for _, h in ipairs(near) do
        if not lo or (h.z >= lo - 1 and h.z <= hi + 1) then
          if not first then first = h.z elseif math.abs(h.z - first) > N.TRACK_STEP then clear = false end
        end
      end
      if not (first and clear) and near ~= hs then
        -- (the zone text's rooms and the band disagree: the band's roads all one floor)
        first, clear = near[1].z, true
        for _, h in ipairs(near) do
          if math.abs(h.z - first) > N.TRACK_STEP then clear = false end
        end
      end
      if not (first and clear) then return nil end
      -- (in halls under the ground, not a city's level, a building or a capital: the roads all one floor but the grid's
      -- floors stacked there, unknown; N.GridStackedAt)
      if not l and not N.InBuilding(level, px, py) and not N.InCapital(level, px, py)
          and N.InHallsUnderGround(level, px, py) and N.GridStackedAt(level, px, py) then
        return nil
      end
      -- (down in a city's level, a floor with a lower one's road within TRACK_UNDER_YD: the player may be under it, on
      -- open floor below a walkway. Undercity, 2026-11-14: started on the walkways over the ring by the Rogues' Quarter,
      -- the player on the ring under them; "repair" went 559 yd round by the Trade Quarter, "14 yd down")
      if l then
        for _, h in ipairs(ns.Router.HeightsNear(level, px, py, N.TRACK_UNDER_YD) or {}) do
          if h.z < first - N.TRACK_STEP and (not lo or (h.z >= lo - 1 and h.z <= hi + 1))
              and (not band or HB.InBand(band, h.z)) then return nil end
        end
      end
      z = first
      if near ~= hs then HB.NotePick(z, "band") end
    end
  end
  -- (the road taken at the start: the nearest of its height)
  if not edge then
    for _, h in ipairs(hs) do
      if math.abs(h.z - z) <= 0.5 then edge = h.edge break end
    end
  end
  local anchored = same and track.anchored
  if anchored and (px - anchored[1]) ^ 2 + (py - anchored[2]) ^ 2 > N.ANCHOR_YD ^ 2 then anchored = nil end
  -- (where a road of the floor followed was last stood on: here when one is (hs nearest first), else where it was)
  local sameFloor = same and track.z and math.abs(track.z - z) <= N.TRACK_SAME_Z
  local ox, oy = sameFloor and track.ox, sameFloor and track.oy
  for _, h in ipairs(hs) do
    if h.d > N.TRACK_ON_YD then break end
    if math.abs(h.z - z) <= N.TRACK_SAME_Z then
      ox, oy = px, py
      break
    end
  end
  track = { level = level, z = z, at = now, look = now, x = px, y = py, flat = flat, edge = edge, anchored = anchored,
    graph = ns.Router.DebugGraph and ns.Router.DebugGraph(level), ox = ox or px, oy = oy or py }
  return z
end
function N.ResetCityTrack() track, trackLook.at = nil, -math.huge end -- (the tests; a level left and come back to)
function N.SetTrackForTests(level, x, y, z) track = { level = level, z = z, at = GetTime(), look = GetTime(), x = x, y = y } end

-- The floor followed onto a raised road out on the land (a bridge or a floor over the land, edited so with the road
-- tools' Edit Road; asked 2026-11-18 for 1.3.10): the game gives no height, so it's taken only by walking onto the
-- road at one of its ends, where it meets the land (within RAISED_END_YD of an end, RAISED_ON_YD of the road), and
-- followed while the player stays on it (within RAISED_LEFT_YD of a raised road at about that height, TRACK_STEP);
-- off it, the ground again (nil). Under a bridge, never: the route starts on the roads under it (Router.OffRaised).
-- (In a capital, a building, a layered cave: N.TrackCityZ follows the floors there.)
N.RAISED_ON_YD, N.RAISED_END_YD, N.RAISED_LEFT_YD = 4, 8, 5
function N.TrackRaisedZ(level, px, py)
  local R = ns.Router
  if not (px and R and R.RaisedNear) or (UnitOnTaxi and UnitOnTaxi("player")) then
    raisedTrack = nil
    return nil
  end
  local now = GetTime()
  local near = R.RaisedNear(level, px, py, math.max(N.RAISED_ON_YD, N.RAISED_LEFT_YD))
  if not (near and near[1]) then
    raisedTrack = nil
    return nil
  end
  local rt = raisedTrack
  if rt and rt.level == level and now >= rt.at and now - rt.at < N.TRACK_STALE then
    for _, h in ipairs(near) do
      if h.z and h.d <= N.RAISED_LEFT_YD and math.abs(h.z - rt.z) <= N.TRACK_STEP then
        rt.z, rt.at, rt.edge = h.z, now, h.edge
        return rt.z
      end
    end
    raisedTrack = nil -- (off it: the ground again)
    return nil
  end
  raisedTrack = nil
  for _, h in ipairs(near) do
    if h.z and h.d <= N.RAISED_ON_YD and h.endD <= N.RAISED_END_YD then
      raisedTrack = { level = level, z = h.z, at = now, edge = h.edge }
      return h.z
    end
  end
  return nil
end
function N.ResetRaisedTrack() raisedTrack = nil end -- (the tests)
-- The player's floor read off the world grid's route being followed (bake8, Blackrock Mountain 2026-11-23: the spire's
-- entrance halls are floors over floors under the mountain, Data/Heights.lua's ground is its top 300 yd up, and with no
-- height from the game a recalculation started on the hall's floor nearest that top: the directions flipped, a U-turn
-- back up the switchbacks). Within ROUTE_Z_YD of a piece of the route on the player's level with heights (`fz`), its
-- height there: the piece the route came over last time first (within TRACK_STEP of that height), else the earliest
-- piece along the route (the route starts at the player; it passes over itself on switchbacks). Only with world
-- routing on (the option off: as before).
N.ROUTE_Z_YD = 6
local routeTrack -- { route, z }
-- The floor followed over the world grid's surfaces where they're stacked (item 45, Kooki3z 2026-11-24: in
-- Maraudon's outer cave the route flipped and turned round where passages cross over and under each other; with no
-- floor followed there, each route started on whichever passage's surface the spot had first, and from the other
-- passage the way is long). Since item 106 (1.4.1, SPF parity) a set of candidates, the floors the player may be on
-- (each { z, x, y }: where it was last seen), not one guess:
-- - from scratch (nothing followed, a jump of GRID_TRACK_JUMP_YD, a lift or a teleporter, N.AtLift): the surfaces
--   there; swimming (IsSwimming), the water's; indoors (a cave under the hill), the highest under the ground (a guess
--   better than the cheapest there: item 89, Blackrock Mountain's ring over the Molten Span); else the dry
--   ones over the water's (a pier, a dock: WorldGrid.DrySplit); the height band's (HeightBand.lua) when it leaves any;
-- - then each steps to the surface at about its height (GRID_TRACK_STEP: a ramp walked, a step down). One with none
--   here is held where it was last seen (the grid lacks its floor here: a deck, a ledge), up to GRID_HOLD_YD from
--   there, and dropped once another candidate on its floor steps on. Only evidence moves it off its height: a fall seen
--   (N.FellSince: the highest surface under it, the floor fallen to), swimming started (the water's) or stopped (the
--   nearest dry one);
-- - the floor known when they're all one floor (within TRACK_STEP); else unsure (N.GridCandidates: a route starts from
--   each and keeps the cheapest, WorldGrid's Ends).
-- `decodedOnly`: the status updates' look, only where the grid's tiles are decoded already (WorldGrid.Decoded: never a load).
-- Returns the floor where it's stacked and the player is indoors, as before (out on the land a height given each time
-- moved the route's start off the sand south of Gadgetzan and its walk to Uldum never landed, test_world_grid's).
N.GRID_TRACK_STEP, N.GRID_TRACK_JUMP_YD = 6, 40
N.GRID_HOLD_YD = 25
N.GRID_NEAR_YD = 8 -- (N.GridCandidates: the candidates for a spot this near the last look)
N.GRID_SAMPLE_EVERY = 0.25 -- (the status updates' look: N.SampleGridFloor)
N.GRID_CAVE_UNDER_Z = 3 -- (indoors from scratch: the surfaces this far under the ground's height)
local gridTrack -- ({ level, x, y, at, cands = { { z, x, y, held } }, z, swam })
function N.GridSwims(e) return e.f ~= nil and e.f % 2 == 1 end -- (WorldGrid's F_SWIM)
-- The water's surfaces a swimming player at (px, py) on `level` is on (`ss`: the spot's surfaces): the cell's, else
-- the cells' round it (WorldGrid.SwimSurfacesNear, 1.4.5: under Darkcloud Pinnacle's rope bridge the cells have only the
-- bridge, 47 yd over the water, and the first route started up on it). Empty when there's none.
function N.GridWater(level, px, py, ss)
  local WG = ns.WorldGrid
  local c = WG and WG.Cont and WG.Cont(level)
  if c and WG.SwimSurfacesNear then
    local ok, w = pcall(WG.SwimSurfacesNear, c, px, py, ss)
    if ok and w then return w end
  end
  local water = {}
  for _, e in ipairs(ss or {}) do if N.GridSwims(e) then water[#water + 1] = e end end
  return water
end
-- The water's top a swimming player at (px, py) on `level` is at, by the world grid (N.GridWater: the nearest water
-- surface), or nil (the grid off, no water there).
function N.GridSwimZ(level, px, py)
  local WG = ns.WorldGrid
  if not (px and WG and WG.On and WG.On() and WG.SurfacesAt and WG.Cont and WG.Cont(level)) then return nil end
  local ok, ss = pcall(WG.SurfacesAt, WG.Cont(level), px, py)
  if not ok then return nil end
  local w = N.GridWater(level, px, py, ss or {})
  return w[1] and w[1].z or nil
end
-- A swimming player's floor: the water's top followed while swimming (N.GridTrackZ), else the one there now (1.4.5:
-- not a floor followed before the swim, a rope bridge's the player fell off: the route along it overhead was followed
-- from under it).
function N.SwimmingZ(level, px, py)
  return N.GridTrackZ(level, true) or N.GridSwimZ(level, px, py)
end
-- (N.TrackGridZ's candidates from scratch)
function N.GridStart(level, px, py, ss, swimming, indoors)
  local list = ss
  if swimming then
    local water = N.GridWater(level, px, py, ss)
    if water[1] then list = water end
  elseif indoors and #ss > 1 then
    local GS = ns.Ground and ns.Ground.Sample
    local gz = GS and GS(level, px, py)
    -- (the highest of them, as before item 106: item 89, on Blackrock Mountain's ring over the lava (261) the Molten
    -- Span's floor under it (182) was the cheapest start to Blackrock Depths and the route began under him; indoors
    -- and nothing followed, the floor under the ground nearest it is the better guess than the cheapest)
    -- (over a cave's grid (Data/Caves.lua), a floor in it: WorldGrid.InCave's depth first. Item 261, Roguefeather Den:
    -- the ground there is 110 and the land's own surfaces 104-106.5, a few yards under the ground's sampled height, so the
    -- highest under it was the land up top, not the cave's floor at 23.5, and the route went straight up through the rock)
    local WG = ns.WorldGrid
    -- (item 271, Splithoof Hold: by a cave's grid too, against its wall a few yards off its edge cells, and under the
    -- cave's own `under` first: its mesa's top lies 20 yd under the ground's samples. WorldGrid.CaveNear, CaveFloorTop)
    local cave = gz and WG and WG.CaveNear and WG.CaveNear(level, px, py)
    local top
    local bounds = cave and { WG.CaveFloorTop(cave, gz), gz - WG.CAVE_UNDER_YD, gz - N.GRID_CAVE_UNDER_Z }
      or { gz and gz - N.GRID_CAVE_UNDER_Z }
    for _, bound in ipairs(bounds) do
      for _, e in ipairs(gz and ss or {}) do
        if e.z < bound and (not top or e.z > top.z) then top = e end
      end
      if top then break end
    end
    if top then list = { top } end
  elseif #ss > 1 and ns.WorldGrid.DrySplit then
    -- (outdoors: the dry ones over the water's, then the one nearest the shipped ground's height and any as near (as
    -- WorldGrid's Ends), not every one: on a cliff's rim the cheapest start was the canyon's floor under it, and an
    -- unsure start there gave up the join onto the route kept, Tanaris' rim searched four times, test_no_spell_settle)
    local GS = ns.Ground and ns.Ground.Sample
    list = ns.WorldGrid.DrySplit(ss, GS and GS(level, px, py)) -- (a plank's foot in the water too: item 123)
    local gz = #list > 1 and GS and GS(level, px, py)
    if gz then
      local d0
      for _, e in ipairs(list) do d0 = math.min(d0 or math.huge, math.abs(e.z - gz)) end
      local near = {}
      for _, e in ipairs(list) do
        if math.abs(e.z - gz) <= d0 + (ns.WorldGrid.SAME_FLOOR_Z or 1.5) then near[#near + 1] = e end
      end
      list = near
    end
  end
  local cands = {}
  for _, e in ipairs(list) do cands[#cands + 1] = { z = e.z, x = px, y = py } end
  return cands
end
function N.TrackGridZ(level, px, py, decodedOnly)
  local WG = ns.WorldGrid
  if not (px and WG and WG.On and WG.On() and WG.SurfacesAt and WG.Cont) or (UnitOnTaxi and UnitOnTaxi("player")) then
    gridTrack = nil
    return nil
  end
  local c = WG.Cont(level)
  if not c then gridTrack = nil return nil end
  if decodedOnly and not (WG.Decoded and WG.Decoded(c, px, py)) then return nil end
  local ok, ss = pcall(WG.SurfacesAt, c, px, py)
  if not (ok and ss and ss[1]) then return nil end
  local stacked = #ss > 1
  local TFm = ns.TrailFloor
  if TFm then TFm.Note(level, px, py) end
  if TFm and not TFm.ON then TFm = nil end
  local all = ss -- (every surface here, the band's cut or not: the trail's replay, TrailFloor.lua)
  -- (item 104: where they're stacked, the height band from range checks to NPCs standing still nearby leaves out the
  -- surfaces out of it, when it leaves any: a cave's floor under the hill, or the hill)
  local HB = ns.HeightBand
  local inBand = stacked and HB and HB.Keep(HB.Here(level, px, py), ss, "z")
  local cut = false
  if inBand and #inBand < #ss then ss, cut = inBand, true end
  local now = GetTime()
  local t = gridTrack
  local swimming = N.Swimming()
  local indoors = N.Indoors and N.Indoors()
  local fresh = t and t.level == level and now >= t.at and now - t.at < N.TRACK_STALE and t.cands[1]
    and (t.x - px) ^ 2 + (t.y - py) ^ 2 <= N.GRID_TRACK_JUMP_YD ^ 2 and not (stacked and N.AtLift(level, px, py))
  local cands
  if fresh then
    local fell = N.FellSince(t.at)
    local water = swimming and N.GridWater(level, px, py, ss) or {}
    if water[1] then
      cands = {}
      for _, e in ipairs(water) do cands[#cands + 1] = { z = e.z, x = px, y = py } end
    else
      -- (swimming stopped: out onto a pier, a shore; evidence too)
      local evidence = fell or (t.swam and not swimming)
      -- (not swimming, nothing seen: never onto the water's surface, 5.5 yd under Menethil's deck where the grid lacks
      -- the deck; a fall into it is seen)
      local onto = ss
      if not fell then
        onto = {}
        for _, e in ipairs(ss) do if not N.GridSwims(e) then onto[#onto + 1] = e end end
      end
      local stepped, held = {}, {}
      for _, k in ipairs(t.cands) do
        local best, bd, below, nearest, nd
        for _, e in ipairs(onto) do
          local dz = math.abs(e.z - k.z)
          if dz <= N.GRID_TRACK_STEP and (not bd or dz < bd) then best, bd = e.z, dz end
          if e.z < k.z and (not below or e.z > below) then below = e.z end
          if not nd or dz < nd then nearest, nd = e.z, dz end
        end
        local z = best or (evidence and (fell and below or nearest)) or nil
        if z then
          stepped[#stepped + 1] = z
        elseif not evidence and (k.x - px) ^ 2 + (k.y - py) ^ 2 <= N.GRID_HOLD_YD ^ 2 then
          held[#held + 1] = k
        end
      end
      cands = {}
      local function Has(z)
        for _, k in ipairs(cands) do if math.abs(k.z - z) <= 0.5 then return true end end
        return false
      end
      for _, z in ipairs(stepped) do
        if not Has(z) then cands[#cands + 1] = { z = z, x = px, y = py } end
      end
      for _, k in ipairs(held) do
        local mine = false -- (its floor stepped on: not a floor of its own)
        for _, z in ipairs(stepped) do if math.abs(z - k.z) <= N.TRACK_STEP then mine = true break end end
        if not mine and not Has(k.z) then cands[#cands + 1] = { z = k.z, x = k.x, y = k.y, held = true } end
      end
      if not cands[1] then cands = nil end
    end
  end
  cands = cands or N.GridStart(level, px, py, ss, swimming, indoors)
  -- (1.4.11: just landed from a planned drop, N.LandedZ: its landing's floor, the surface here nearest it)
  local lz = N.LandedZ(level, px, py)
  if lz then
    local best, bd = lz, nil
    for _, e in ipairs(ss) do
      local dz = math.abs(e.z - lz)
      if dz <= N.LAND_FLOOR_Z and (not bd or dz < bd) then best, bd = e.z, dz end
    end
    cands = { { z = best, x = px, y = py } }
  end
  -- (the band, when it leaves any of them)
  if HB and stacked and #cands > 1 then
    local keep = HB.Keep(HB.Here(level, px, py), cands, "z")
    if keep and #keep < #cands then cands, cut = keep, true end
  end
  -- (the floor followed before: this tracker's a moment ago, else the last one while the trail went on unbroken)
  local prevZ, prevAt
  if fresh then prevZ, prevAt = t.z, t.at elseif TFm then prevZ, prevAt = TFm.Last("grid", level, px, py) end
  local evidence = (prevAt and N.FellSince(prevAt)) or swimming or (fresh and t.swam) or lz or false -- (a landing too)
  local z
  if cands[1] then
    local lo, hi = cands[1].z, cands[1].z
    for _, k in ipairs(cands) do lo, hi = math.min(lo, k.z), math.max(hi, k.z) end
    if hi - lo <= N.TRACK_STEP then
      -- (one floor: the candidate nearest the one known before, else the first stepped)
      local prev, bd = t and t.z, nil
      for _, k in ipairs(cands) do
        local d = prev and math.abs(k.z - prev) or (k.held and 1 or 0)
        if not bd or d < bd then z, bd = k.z, d end
      end
      if cut and HB.NotePick then HB.NotePick(z, "band: world grid") end
    end
  end
  -- (1.4.11, the route flips: where floors stack, the floor the player's trail walked on, TrailFloor.lua; the band's
  -- floors only, nothing seen (a fall, the water). Unsure: that one, after a login, a /reload or a teleport with no NPC
  -- near for the band. The floor followed changed at a stroke (a candidate lost, the band at its edge): the trail on the
  -- floor followed keeps it (the band's cut: until the change has held SWITCH_YD walked). The trail on another floor
  -- than the one followed: taken once it has held SWITCH_YD walked. The trail not telling: as before)
  -- (indoors only: out on the land a bridge's or a pier's deck has cells part covered, joined less than the ground or the
  -- water under it, and the trail would take the player off it)
  if TFm and stacked and indoors and not evidence then
    -- (never the land over the cave or the hall, N.GridStart's top floor under the ground the highest)
    do
      local function Under(list)
        local st = N.GridStart(level, px, py, list, false, true)
        local top = st and #st == 1 and #list > 1 and st[1].z
        if not top then return list end
        local out = {}
        for _, e in ipairs(list) do if e.z <= top + N.GRID_TRACK_STEP then out[#out + 1] = e end end
        return out
      end
      local cutAll = all ~= ss
      ss = Under(ss)
      all = cutAll and Under(all) or ss
    end
    local win = TFm.WorldWinner(c, level, px, py, ss, N.TRACK_STEP)
    local prev = prevZ
    local function Near(a, b) return a and b and math.abs(a - b) <= N.TRACK_STEP end
    local function Here(h)
      for _, e in ipairs(ss) do if Near(e.z, h) then return e.z end end
      return nil
    end
    local function On(h)
      for _, e in ipairs(all) do if Near(e.z, h) then return e.z end end
      return nil
    end
    local was, asked = z, false
    if not z then
      z = win
    elseif prev and not Near(z, prev) and On(prev) then
      -- (the band's cut too: a band flickering at its edge is held while the trail walks on the floor followed)
      local held = Here(prev) and win or (all ~= ss and TFm.WorldWinner(c, level, px, py, all, N.TRACK_STEP))
      if Near(held, prev) and Here(prev) then
        z = Here(prev)
      elseif Near(held, prev) then
        z, asked = TFm.Challenge("grid", On(prev), z, px, py), true
      end
    elseif win and not Near(win, z) then
      z, asked = TFm.Challenge("grid", z, win, px, py), true
    end
    if not asked then TFm.Settled("grid") end
    if z ~= was then cands = { { z = z, x = px, y = py } } end
  elseif TFm then
    TFm.Settled("grid")
  end
  if TFm then TFm.Remember("grid", level, z, px, py) end
  gridTrack = { level = level, x = px, y = py, at = now, cands = cands, z = z, swam = swimming or nil,
    indoors = indoors or nil, stacked = stacked or nil }
  return (stacked and indoors) and z or nil
end
-- The world grid's floor followed by the status updates (N.Status), every GRID_SAMPLE_EVERY at most, where its tiles
-- are decoded already: the candidates kept as the player moves, falls and swims, not only when a route is worked out.
N.gridSampledAt = -math.huge
function N.SampleGridFloor(level, px, py)
  local now = GetTime()
  if now >= N.gridSampledAt and now - N.gridSampledAt < N.GRID_SAMPLE_EVERY then return end
  N.gridSampledAt = now
  pcall(N.TrackGridZ, level, px, py, true)
end
-- The world grid's floors the player may be on at (px, py) on `level` while it's unsure which (N.TrackGridZ's
-- candidates on more than one floor, looked at a moment ago within GRID_NEAR_YD): a list of heights, else nil.
function N.GridCandidates(level, px, py)
  local t = gridTrack
  local now = GetTime()
  if not (t and t.level == level and t.z == nil and t.cands and #t.cands > 1 and now >= t.at
      and now - t.at < N.TRACK_STALE and (t.x - px) ^ 2 + (t.y - py) ^ 2 <= N.GRID_NEAR_YD ^ 2) then
    return nil
  end
  local zs = {}
  for _, k in ipairs(t.cands) do zs[#zs + 1] = k.z end
  table.sort(zs)
  zs.x, zs.y = px, py -- (where: WorldGrid.StartZs takes them for a walk from here only)
  return zs
end
function N.ResetGridTrack() -- (the tests)
  gridTrack, N.gridSampledAt = nil, -math.huge
  if ns.TrailFloor then ns.TrailFloor.Reset() end
end
function N.SetGridTrackForTests(level, x, y, zs, sure) -- (the tests: candidates followed on these floors; `sure`: one known)
  local cands = {}
  for _, z in ipairs(zs) do cands[#cands + 1] = { z = z, x = x, y = y } end
  gridTrack = { level = level, x = x, y = y, at = GetTime(), cands = cands, z = sure and cands[1] and cands[1].z or nil,
    stacked = true }
end
-- The world grid's floor the player is known to be on at (px, py) on `level`, where its surfaces lie over each other
-- (item 117b, 1.4.1: a reroute off the route starts on the floor the player is on, out on the land too: a bridge's
-- deck, a ledge over a cave, a cave's passage the game calls outdoors). Only the floor followed by the status updates a
-- moment ago within GRID_NEAR_YD (N.TrackGridZ's, no surface looked up here: a route's job calls it); nil when it
-- isn't known (unsure: N.GridCandidates), nothing is stacked there, or nothing was followed.
function N.GridStartZ(level, px, py)
  local t = gridTrack
  local now = GetTime()
  if not (t and t.z and t.stacked and t.level == level and px and now >= t.at and now - t.at < N.TRACK_STALE
      and (t.x - px) ^ 2 + (t.y - py) ^ 2 <= N.GRID_NEAR_YD ^ 2) then
    return nil
  end
  return t.z
end
-- The floor followed over the world grid's stacked surfaces (N.TrackGridZ) a moment ago on `level`, or nil.
-- Indoors only, as before item 106 (it's followed out on the land too now: the map's floor fade, G.FloorFade, stays
-- off outdoors; N.GridTrackZ: wherever).
function N.GridFollowedZ(level)
  return gridTrack and gridTrack.indoors and N.GridTrackZ(level) or nil
end
function N.GridTrackZ(level, swam) -- (`swam`: only one followed while swimming, the water's)
  local t = gridTrack
  local now = GetTime()
  if t and t.z and t.level == level and now >= t.at and now - t.at < N.TRACK_STALE and (t.swam or not swam) then
    return t.z
  end
  return nil
end
-- The player's floor on `level` for the map's route (G.FloorFade): the game's height, else the floor followed (a
-- building's, a capital's, Undercity's, a bridge's: N.FollowedZ), else the world grid's; nil when not known.
function N.PlayerFloorZ(level)
  return N.PlayerZ() or N.FollowedZ(level) or N.GridFollowedZ(level)
end
function N.TrackRouteZ(level, px, py)
  local WG = ns.WorldGrid
  local r = N.route or (N.KeptRoute and N.KeptRoute())
  if not (px and r and r.parts and WG and WG.On and WG.On()) then
    routeTrack = nil
    return nil
  end
  -- (not from a route still worked out, the stand-in meanwhile: its heights aren't a floor walked. The Deadmines' door,
  -- bake9 with #983's stop heights: the Router's own by the hideout's upper tunnel, 34.5 at the door for the floor's
  -- 27.5, set the player's floor, and the grid's walk to the portal started up there, 67 yd round for 22)
  if r.pending then return nil end
  local first, cont
  for _, p in ipairs(r.parts) do
    local pts, fz = p.pts, p.fz
    if p.cont == level and pts and fz and #pts >= 4 then
      for i = 1, #pts / 2 - 1 do
        local ax, ay, bx, by = pts[2 * i - 1], pts[2 * i], pts[2 * i + 1], pts[2 * i + 2]
        local za, zb = fz[i], fz[i + 1]
        if za and zb then
          local vx, vy = bx - ax, by - ay
          local L2 = vx * vx + vy * vy
          local t = L2 > 0 and math.max(0, math.min(1, ((px - ax) * vx + (py - ay) * vy) / L2)) or 0
          local dx, dy = ax + vx * t - px, ay + vy * t - py
          if dx * dx + dy * dy <= N.ROUTE_Z_YD * N.ROUTE_Z_YD then
            local z = za + (zb - za) * t
            if routeTrack and math.abs(z - routeTrack.z) <= N.TRACK_STEP then
              cont = z
              break
            end
            first = first or z
          end
        end
      end
      if cont then break end
    end
  end
  local z = cont or first
  routeTrack = z and { z = z } or nil
  return z
end
function N.ResetRouteTrack() routeTrack = nil end -- (the tests)
-- The player's floor a route's walk is measured against (Follow, N.OffRouteAt, Rejoin): the floor followed (a
-- building's, a capital's, a bridge's: N.FollowedZ), else, out on the land where the world grid's surfaces stack, its
-- floor followed when it's sure (N.GridStartZ). 1.4.8 (the data volunteers' route flips, Kooki3z approved 2026-12-05):
-- on Grom'gol's beach the route worked out from the zeppelin tower's top ran up its ramp right over the player, and
-- matched by x and y alone it was "followed" from the sand under it, the way shown the tower's; worked out again at
-- last, it turned round. Now a stretch more than SAME_FLOOR_Z off the grid's floor followed isn't the player's: the
-- route is worked out again from their floor. Out of doors only: indoors, as up a zeppelin tower's spiral, the world
-- grid's 8.33 yd cells don't hold the floors (test_zeppelin_spiral_147). (GRID_FOLLOW_FLOOR false: the floor followed
-- only, as before 1.4.8)
N.GRID_FOLLOW_FLOOR = true
function N.RouteFloorFollowed(level, px, py)
  local z = N.FollowedZ(level)
  if z or not N.GRID_FOLLOW_FLOOR or not px or (N.Indoors and N.Indoors()) then return z end
  return N.GridStartZ(level, px, py)
end
-- The route's own heights by the player don't win over the world grid's floor followed (1.4.8; the data volunteers'
-- route flips, Kooki3z approved 2026-12-05). On Grom'gol's beach under the zeppelin tower the world grid followed the
-- player on the sand (2.5) and was sure of it (N.GridStartZ), but the route worked out a moment before passed overhead,
-- up the tower's ramp at 32: N.TrackRouteZ read that, each recalculation started up on the tower, and the way and the
-- floor flipped as the player walked under it. Where the grid's floors stack and the player's is followed and sure, a
-- route height more than TRACK_STEP over it is another floor's, overhead: the grid's floor. (true: the route's height first, as
-- before 1.4.8)
N.ROUTE_Z_OVER_GRID = false
-- The player's floor known at (px, py) on `level`: the game height `z` of an NPC whose window just opened (they stand
-- by it; its shipped spawn's, Layers.OnNpcWindow). Down in a city's level or in a capital, followed from there: the
-- road near at about that height, else `z` itself. Whether it was taken.
N.ANCHOR_YD = 10
function N.TrackAnchored(level)
  return track ~= nil and track.anchored ~= nil and track.level == level
end
function N.AnchorFloor(level, px, py, z)
  local l = ns.CityLevels and ns.CityLevels[level]
  if not (z and px and ((l and not l.instance) or N.InCapital(level, px, py)) and ns.Router and ns.Router.HeightsNear) then
    return false
  end
  local best, flat
  for _, h in ipairs(ns.Router.HeightsNear(level, px, py, N.TRACK_YD) or {}) do
    if not best and math.abs(h.z - z) <= N.TRACK_STEP then best, flat = h.z, h.flat end
  end
  local now = GetTime()
  -- (`anchored`: the city grid's floor guess not taken over it within ANCHOR_YD, N.TrackAnchored; at Acolyte Dellis
  -- upstairs the grid has only the street's floor under her, and took the player back down to it)
  track = { level = level, z = best or z, at = now, look = now, x = px, y = py, flat = flat, anchored = { px, py } }
  if ns.CityGrid then ns.CityGrid.track = nil end
  return true
end

-- A walking leg's options: `base` with the heights it starts and ends at, when known (a
-- dungeon's floors over floors: Router takes the roads on those floors).
local function LegOpts(base, z, tz)
  if not z and not tz then return base end
  local o = {}
  for k, v in pairs(base) do o[k] = v end
  o.z, o.tz = z or base.z, tz
  return o
end

-- `sz`: the height the stretch starts at, when known (a stop's).
-- A walk planned the whole way (from the straight line) against the best way with a ride (a
-- flight, a boat), both as routed: the straight line's yards say little round a lake or over
-- mountains, and through zones too high for the player they count many times over (for either:
-- a walk from a flight master too). The walks are routed and weighed as planning does (the zones
-- too high on them, but the trip's own ends), the rides at their times. (Reported: level 14 from
-- Brill into Arathi Highlands: planned on foot over Lordamere Lake and Alterac, the walk went round
-- by Silverpine, 7.6k yd, past the Sepulcher's flight master, the flight there from Undercity not
-- taken.) Worked out once per stop from about here (RIDE_CHECK_YD), remembered.
N.RIDE_CHECK_MIN_YD = 800 -- (shorter walks: not worth a second look)
-- (a stop near as the crow flies, walked to all the way: the ride check too when the walk's route is this long, a canyon
-- or a mountain between; from Blackrock Stronghold to Tanner Camp at level 5, 520 yd apart, the walk was 9k yd round
-- and the flight from Thorium Point half its time, the overnight trip sweep, 2026-10-07)
N.RIDE_CHECK_FAR_YD = 1600
N.RIDE_CHECK_YD = 200
local rideCheck = {} -- [key] = whether the way with a ride won
-- [key] = the check's answer in yards, apart from the speed (item 128a): { speed, fixed (the rides' seconds), planYd (its
-- walks' weighed yards), walkYd (the walk all the way's), guard, walkGuard, legs, x, y }. Asked at another run speed
-- (RIDE_RESCALE off the one it was worked out at), the answer weighed again from these, no walk searched again.
N.rideScale = {}
N.RIDE_RESCALE = 0.05
local ridePlan = {} -- [key] = the ride check's own plan, when the ride won: the one taken
local rideLast = {} -- [stop] = the last answer for it (from wherever: used while this square's is worked out)
local rideFinal = {} -- [stop] = rideLast's answer is a final one (a provisional one doesn't replace it)
local ridePlanLast = {} -- [stop] = the last final plan with a ride kept for it (used from a square not checked yet)
local ridePending = {} -- ["ride:" .. key] = a ride check queued and not done (N.CheckRedRoute waits for it)
-- [key] = the spot a square's check is made from: its first (issue #652: checked from wherever the player stood at each
-- recalculation, each check of a square still searched its walks from a new spot, came out provisional, and was made
-- again at the next; walking by Dun Algaz, up to five checks a square, each planning the trip six times over)
local rideSpot = {}
-- [key] = the trip worked out again while the square's check was queued or running (a walk it waited on landed): a
-- provisional answer from it is asked for again once it's done. (1.4.5: as a Horde player from Thelsamar to Kharanos,
-- the check's walk from Grom'gol's dock (a walled town's patch since item 195) landed while the check still ran; its
-- recalculation found the check queued and asked nothing, the check came out provisional ("the safe way, asking") with
-- nothing left to work it out again, and the route stayed on a 28k yd walk by Undercity's lifts for good)
N.rideAgain = {} -- (a field, not a local: the file's main chunk is at Lua's 200 locals)
function N.RideChecking() return next(ridePending) ~= nil end
-- The ride checks queued dropped unanswered (N.GiveUpRefused): none waited on.
function N.DropRideChecks()
  local R = ns.Router
  if R and R.DropBackground then R.DropBackground(nil, function(key) return tostring(key):find("^ride:") ~= nil end) end
  for k in pairs(ridePending) do ridePending[k] = nil end
  for k in pairs(N.rideAgain) do N.rideAgain[k] = nil end
end
-- (for /agps debug route: what the ride checks remember, each answer and its plan's legs in short)
function N.RideDebug()
  local out = {}
  for k, v in pairs(rideCheck) do out[#out + 1] = "check " .. tostring(k) .. " = " .. tostring(v) end
  for k, v in pairs(rideLast) do out[#out + 1] = "last " .. tostring(k) .. " = " .. tostring(v) end
  for k, v in pairs(ridePlan) do
    local legs = {}
    for _, leg in ipairs(v and v.legs or {}) do
      legs[#legs + 1] = leg.ride and ("ride:" .. tostring(leg.ride[8]) .. (leg.ride.use and "(use)" or "")) or "walk"
    end
    out[#out + 1] = "plan " .. tostring(k) .. " = " .. table.concat(legs, ",")
  end
  for k in pairs(ridePending) do out[#out + 1] = "pending " .. tostring(k) end
  return out
end
-- The player's answer to "risk it?" (N.HostileRisk's popup): the route worked out again with it, the ride checks'
-- answers forgotten (they're remembered per square), and the zones too high on the way chosen not asked about again.
function N.AnswerRisk(q, yes)
  N.HostileSeen(q.towns) -- (its towns not asked about again this trip, item 132)
  N.riskOk[q.key] = yes and true or false
  N.riskOk.trip = yes and true or false -- (and the rest of the trip's stops: asked once a trip)
  if N.SaveStops then N.SaveStops() end -- (kept over a /reload while the route is on)
  if N.riskQuestion == q then N.riskQuestion = nil end
  for _, z in ipairs((yes and q.riskyRed or q.safeRed) or {}) do N.redOk[z.z] = true end
  rideCheck, ridePlan, rideLast, rideFinal, ridePlanLast, rideSpot, N.rideScale = {}, {}, {}, {}, {}, {}, {}
  N.rideWalkKnown = {}
  -- (the way answered meanwhile, while the check is worked out again: asked 2026-11-16, a "No" left the walk past Dun
  -- Algaz; the check, planning again past a long way round, ran for a while in the game and with nothing remembered
  -- the route was the walk all that time. No: the safe way; yes: the one past the guards)
  if q.stopKey then
    rideLast[q.stopKey] = (yes and not q.ridesSafe) or (not yes and q.ridesSafe) or false
    rideFinal[q.stopKey] = true -- (the player's answer: final till the check is)
    if rideLast[q.stopKey] and q.plan then ridePlanLast[q.stopKey] = q.plan end -- (the way with the ride itself)
  end
  -- (No: the legs worked out again too (their memo dropped), the grid's now round the guards only; kept, the leg
  -- through them came back. Item 63b, Kooki3z 2026-11-24: "No" and the route stayed through the enemy spot)
  if yes then N.Invalidate(false) else N.Invalidate(true, "costs") end
end
-- Seconds for a walk along `pts` as planning weighs it: the zones too high for the player (but
-- `exempt`) counted extra (PlanYards), and water at swimming's cost (Passability's: across the sea
-- to an island isn't a walk to take over the boat).
-- (item 128a, SPF parity: a walk's weighed yards kept with its points, apart from the speed, so a check at another run
-- speed (GetUnitSpeed: a speed buff, Travel Form, the Speed stat) divides the same yards again, never weighs the walk's
-- thousands of pieces again. Kept per the costs they're weighed by: the zones exempt, the ground blocked, the trip's
-- costs (WorldGrid.CostKey: the guards' side, the zones' level, swimming, the drop limit, the player's roads and walls))
N.weighedYards = setmetatable({}, { __mode = "k" })
N.weighedHits = 0
function N.WeighKey(exempt, blocked)
  local zs = {}
  for z, on in pairs(exempt or {}) do if on then zs[#zs + 1] = tostring(z) end end
  table.sort(zs)
  local WG = ns.WorldGrid
  local ck = WG and WG.CostKey and WG.CostKey(nil) or ""
  return string.format("%s|%.1f|%s", table.concat(zs, ","), blocked or 0, ck)
end
local function Weighed(cont, pts, walk, exempt, blocked)
  -- (and the points as they are: a route's points trimmed or joined onto in place are another walk)
  local n = #pts
  local key = N.WeighKey(exempt, blocked) .. "|" .. tostring(cont) .. string.format("|%d|%.1f|%.1f|%.1f|%.1f", n,
    pts[1] or 0, pts[2] or 0, pts[n - 1] or 0, pts[n] or 0)
  local got = N.weighedYards[pts]
  if got and got.key == key then
    N.weighedHits = N.weighedHits + 1
    return got.yards / walk
  end
  local yards = N.WeighedYards(cont, pts, exempt, blocked)
  N.weighedYards[pts] = { key = key, yards = yards }
  return yards / walk
end
function N.WeighedYards(cont, pts, exempt, blocked)
  local P = ns.Passability
  -- (a spell jumping route off a rim, Router.SpellJumpOwn: its cliff face is jumped, not walked; its ground weighed as
  -- the Router took it, not at the blocked ground's cost)
  local R = ns.Router
  if R and R.spellJumpPts and R.spellJumpPts[pts] then blocked, P = 0, nil end
  -- (yards straight over ground the terrain blocks, `blocked`: at the router's own cost for them,
  -- not ruled out: a bridge the terrain doesn't know, Thandol Span, was one on both ways)
  local yards = (blocked or 0) * ((ns.Router and ns.Router.BLOCKED_PENALTY or 12) - 1)
  for i = 1, #pts - 3, 2 do
    if ns.Router.Breathe then ns.Router.Breathe((i + 1) / 2, 25) end -- (a long walk is thousands of pieces: in a
    local x1, y1, x2, y2 = pts[i], pts[i + 1], pts[i + 2], pts[i + 3] -- background job, a pause along the way)
    yards = yards + N.PlanYards(cont, x1, y1, x2, y2, false, exempt)
    local c = P and P.SegmentCost and P.SegmentCost(cont, x1, y1, x2, y2, 0)
    if c then yards = yards + math.max(0, c - math.sqrt((x2 - x1) ^ 2 + (y2 - y1) ^ 2)) end
    -- (a city grid's swim across a capital's water, CityGrid.SwimPiece (1.4.4): at the swim's weight, not the ground's
    -- the capital's water grid reads it as)
    local CG = ns.CityGrid
    if CG and CG.SwimPiece and CG.SwimPiece(cont, x1, y1, x2, y2) then
      local WG = ns.WorldGrid
      local sw = WG and WG.SwimWeight and WG.SwimWeight() or 1.5
      yards = yards + math.max(0, sw - 1) * math.sqrt((x2 - x1) ^ 2 + (y2 - y1) ^ 2)
    end
  end
  return yards + N.SwimRoundYards(cont, pts)
end
-- The extra yards a world grid walk along `pts` is weighed for its long swim round a zone too high (issue #1046), as
-- RouteOne's SwimDetour prices the Router's own: with a zone too high on its ends' straight line or beside it
-- (WorldGrid.RedAbout) and the walk not through it (its yards in those zones at most Router.SWIM_DETOUR_THROUGH of the
-- straight line's), Router.SWIM_DETOUR_YD or more swum costs LEVEL_FACTOR a yard. Level 20 from Tarren Mill to the
-- Wetlands, the plan flew to the Sepulcher and swam 1.2k yd round Arathi: weighed at the swim's own price it beat the
-- road through, Kooki3z's answer of 2026-11-14. 0 with the world grid off (the Router's legs pay it in their search).
function N.SwimRoundYards(cont, pts)
  local WG, R, P = ns.WorldGrid, ns.Router, ns.Passability
  local n = #pts
  if n < 4 or not (WG and WG.On and WG.On() and WG.RedAbout and WG.SwimYards and R and R.RedZones and R.ZoneAt) then
    return 0
  end
  local red = R.RedZones()
  if not red then return 0 end
  local sw = P and P.SwimCost and P.SwimCost() or (P and P.SWIM_COST) or 1.5
  if sw <= 1 or sw >= R.LEVEL_FACTOR then return 0 end
  if not (ns.Zones and ns.Zones[Geo.Base(cont)]) then return 0 end
  cont = Geo.Base(cont)
  local sx, sy, tx, ty = pts[1], pts[2], pts[n - 1], pts[n]
  local exempt = { [R.ZoneAt(cont, sx, sy) or 0] = true, [R.ZoneAt(cont, tx, ty) or 0] = true }
  if not WG.RedAbout(cont, red, exempt, sx, sy, tx, ty) then return 0 end
  local wet = WG.SwimYards(cont, { pts = pts })
  if wet < R.SWIM_DETOUR_YD then return 0 end
  local function In(a, b, c, d)
    local yd = 0
    for z, y in pairs(R.ZoneYards(cont, a, b, c, d)) do
      if red[z] and not exempt[z] then yd = yd + y end
    end
    return yd
  end
  local straight = In(sx, sy, tx, ty)
  if straight > 0 then
    local through = 0
    for i = 1, n - 3, 2 do through = through + In(pts[i], pts[i + 1], pts[i + 2], pts[i + 3]) end
    if through > straight * R.SWIM_DETOUR_THROUGH then return 0 end
  end
  return wet * (R.LEVEL_FACTOR - sw)
end
N.WeighedWalk = Weighed -- (the trip sweep's checks weigh as this does)

-- A routed walk that isn't one: no way there found on foot (a line across): the roads' pieces not joined
-- (`unconnected`), or no way at all (`noWay`: the world grid's, WorldGrid.NoWay, or the Router's line through a wall).
-- (Yards over blocked ground are weighed, Weighed's `blocked`: the sea to an island costs a lot, a bridge a little.)
-- Item 138a (1.4.2): a "no way" line was weighed as a real walk of its yards in the ride check (CompareRide), and its
-- debug text said so (Rut'theran to Felwood, item 137's /agps debug: the straight line over the sea).
local function Unwalkable(r)
  return (r.unconnected or r.noWay) and true or false
end
N.Unwalkable = Unwalkable
-- Walks between fixed points (a lift to a flight master, a landing to the stop: not from the
-- player) routed once and kept: rerouting as the player moves redoes only the walk from them
-- (a long walk after a flight, routed again on every recalculation, was a lag spike each time).
-- Forgotten with the route's other cached parts (Invalidate), and never a provisional one.
N.LEG_MEMO_MAX = 64
local legMemo, legMemoN = {}, 0
local function LegRoute(cont, x1, y1, x2, y2, o, fixed)
  if not fixed then return ns.Router.Route(cont, x1, y1, x2, y2, o) end
  local key = string.format("%d:%.1f:%.1f:%.1f:%.1f:%s:%s:%s:%s:%s:%s", cont, x1, y1, x2, y2, tostring(o.z), tostring(o.tz),
    tostring(o.offroad), tostring(o.roads), tostring(o.maxDrop), tostring(o.noSwim))
  local r = legMemo[key]
  if r then return r end
  r = ns.Router.Route(cont, x1, y1, x2, y2, o)
  if not r.pending and not r.hopPending then -- (nor one with a hop whose way round is still searched, 2026-11-14)
    if legMemoN >= N.LEG_MEMO_MAX then legMemo, legMemoN = {}, 0 end
    legMemo[key], legMemoN = r, legMemoN + 1
  end
  return r
end

-- Each walking leg of `legs` routed (a list by leg index), with the heights they start and end
-- at (a ride's ends: into a dungeon, down a lift, the Deeprun Tram's ways in; the stop's).
local function EndZ(t, e) return e == 1 and t.z1 or e == 2 and (t.z2 or t.iz) or nil end
-- (`memo`: walks routed already, by their ends and heights: the plans of one N.WithoutBlockedWalks share the walk from
-- the player to the same place, routed again for each, 30 to 60 ms a time in the frame)
-- (a walk inside a room reached through a teleporter, N.StopRoom: from where it lands, or the player in it, to the stop
-- or back to it. Straight: the room is under the city's streets, which the roads over it are, and has none of its own)
local function RoomWalk(legs, li, d, sx, sy)
  local leg = legs[li]
  local function rowRoom(l, side)
    local t = l and l.ride
    if not (t and t.room) then return nil end
    for i, r in ipairs(ns.Transports or {}) do
      if r == t then return t.room == side and i or false end
    end
    return nil
  end
  local prev, nxt = legs[li - 1], legs[li + 1]
  local a = prev and prev.ride and rowRoom(prev, prev.from == 1 and 2 or 1)
  if a == nil and li == 1 and leg.x1 == sx and leg.y1 == sy then a = N.roomIn end
  local b = nxt and nxt.ride and rowRoom(nxt, nxt.from)
  if b == nil and leg.x2 == d.x and leg.y2 == d.y then b = N.StopRoom(d) end
  if not (a and a == b) then return nil end
  local R = ns.Router
  return { pts = { leg.x1, leg.y1, leg.x2, leg.y2 }, kinds = { R.KIND_OFFROAD }, -- (a kind per piece)
    length = math.sqrt((leg.x2 - leg.x1) ^ 2 + (leg.y2 - leg.y1) ^ 2), road = 0 }
end
local function WalkRoutes(legs, sx, sy, d, opts, sz, memo)
  local out, legZ = {}, sz
  for li, leg in ipairs(legs) do
    if ns.Router.Breathe then ns.Router.Breathe(1, 1) end -- (in a background job: a pause per leg routed)
    local inRoom = not leg.ride and RoomWalk(legs, li, d, sx, sy)
    if leg.ride then
      legZ = EndZ(leg.ride, leg.from == 1 and 2 or 1)
    elseif inRoom then
      out[li] = inRoom
      legZ = nil
    else
      local toStop = leg.x2 == d.x and leg.y2 == d.y
      local nxt = legs[li + 1]
      local endZ = toStop and N.StopZ(d) or (nxt and nxt.ride and EndZ(nxt.ride, nxt.from)) or nil
      local fromPlayer = opts.transient and leg.x1 == sx and leg.y1 == sy
      local key = memo and string.format("%d:%.1f:%.1f:%.1f:%.1f:%s:%s:%s", leg.cont, leg.x1, leg.y1, leg.x2, leg.y2,
        tostring(legZ), tostring(endZ), tostring(opts.maxDrop), tostring(opts.noSwim))
      out[li] = key and memo[key] or LegRoute(leg.cont, leg.x1, leg.y1, leg.x2, leg.y2,
        LegOpts(fromPlayer and opts or opts.fixed, legZ, endZ), not fromPlayer)
      if key then memo[key] = out[li] end
      legZ = toStop and endZ or nil
    end
  end
  return out
end

-- The walk the whole way against the best way with a ride, from about (sx, sy): { won, final },
-- with both walks routed from the spot rounded to RIDE_CHECK_ROUND (searches between fixed points,
-- remembered: a comparison from about here comes out the same, and final once they're done).
N.RIDE_CHECK_ROUND = 50
N.RIDE_CHECK_FAR_LOSS = 2
-- "Fly instead of a long walk" (1.4.10, item 4, Kooki3z approved): a way with a flight may be this much slower than the
-- walk all the way and still win the ride check (gps.flyAllowance minutes, 0 to FLY_ALLOW_MAX), but never more than
-- FLY_ALLOW_SHARE of the walk's own time: the allowance is for a long walk (a 20-minute walk lets a flight be up to 5
-- minutes slower; a 4-minute one, 1). It changes the choice only: the times shown are the way's own.
N.FLY_ALLOW_MAX, N.FLY_ALLOW_SHARE = 10, 0.25
function N.FlyAllowanceMinutes()
  local st = ns.settings and ns.settings.gps
  local m = tonumber(st and st.flyAllowance) or 0
  if st and st.useFlights == false then return 0 end
  return math.max(0, math.min(N.FLY_ALLOW_MAX, m))
end
-- The seconds a way (`legs`, the plan's) with a flight may lose by to a walk of `walkSecs`: 0 with no flight on it.
function N.FlyAllowance(legs, walkSecs)
  if not (walkSecs and walkSecs < math.huge) then return 0 end
  local flies = false
  for _, leg in ipairs(legs or {}) do flies = flies or (leg.ride ~= nil and leg.ride[8] == "flight") end
  if not flies then return 0 end
  return math.min(N.FlyAllowanceMinutes() * 60, walkSecs * N.FLY_ALLOW_SHARE)
end
-- A walk the plan took that's a long way round, a mountain between (the plan's walks are straight lines): routed, it
-- weighs NO_WALK_DETOUR times the yards the plan put on it and NO_WALK_DETOUR_YD more (both as planning weighs them,
-- the zones too high counted extra). The overnight trip sweep, 2026-10-07: at level 5 from Lakeridge Highway to
-- Kurzen's Compound the way with a ride walked to Stonard's flight master, 1.1k yd straight and 10k round, and lost to
-- the walk; by Rog'mar's flight it took half the walk's time.
N.NO_WALK_DETOUR, N.NO_WALK_DETOUR_YD = 2, 1000
-- The yards the plan put on walk `leg`: a baked walk's own (BakedWalks: its routed walk, already the long way round
-- where there is one, so not a detour to plan past), else its straight line's times WALK_FACTOR.
function N.PlannedWalkYards(leg, exempt)
  if leg.baked then return leg.baked end
  return N.PlanYards(leg.cont, leg.x1, leg.y1, leg.x2, leg.y2, false, exempt) * N.WALK_FACTOR
end
function N.WalkDetour(leg, r, exempt)
  if not (r and r.pts and #r.pts >= 4) or r.pending or Unwalkable(r) then return false end
  exempt = N.TownExempt(leg, exempt)
  local planned = N.PlannedWalkYards(leg, exempt)
  return Weighed(leg.cont, r.pts, 1, exempt, r.blocked) > planned * N.NO_WALK_DETOUR + N.NO_WALK_DETOUR_YD
end
-- The yards a walk the plan took came out longer than the plan put on it (as WalkDetour weighs them), 0 while searched.
-- One NO_WALK_LONGER_YD longer or more along the roads (NO_WALK_LONGER_ROAD of its yards on them: where the roads go,
-- which the plan's straight lines don't see), not a long way round, still gets the next plan looked at in the ride
-- check (the best kept). Issue #359: new Loch Modan roads made the walk from Ironforge's tram into southern Loch Modan
-- 13.8k yd -> 7.5k, no longer a long way round; the check stopped at the tram's plan and walked (1,318 s), never trying
-- Farholde Keep's flight (919 s). A walk round over the land is the walk search's and N.WithoutBlockedWalks': from Bough
-- Shadow to Lake Mennar the walk to Valormok's flight master, 773 yd straight and 2.2k round, half of it on roads, left
-- out flew there (649 s), and the way on foot by it (527 s) was lost. `offRoad`: off the roads too, for the plans after
-- the first (the check already looking past one: the best kept; #715, Thunder Bluff's rebuilt roads met the gap road's
-- loose end north of it, and from Desolace the plan past Camp Mojache's flight walked to Thunder Bluff's, 4.9k yd (2.4k
-- planned), a third of it off the roads: the check stopped there, at Camp Mojache's (1,187 s), never trying
-- Shadowprey's (1,023 s); the same past three zeppelins (2,318 s) to the Golden Plains, not Brackenwall's (1,985 s)).
N.NO_WALK_LONGER_YD, N.NO_WALK_LONGER_ROAD = 1000, 0.75
function N.WalkLonger(leg, r, exempt, offRoad)
  if not (r and r.pts and #r.pts >= 4) or r.pending or Unwalkable(r) then return 0 end
  -- (the world grid's walk, 1.4.0 test, as the roads: walked on the map's own ground, where it goes is real, not a terrain
  -- search's way round. A10 from the Lost Fleet to Crown Guard Tower, route-quality 2026-11-23: by its straight lines the
  -- plan flew to Aerie Peak, its walk on the grid 5,570 yd (2,330 straight), not a long way round, and the check stopped
  -- there (3,170 s), never trying Chillwind Camp's, its walk 3,102 yd (2,074 s with the grid off))
  if not (r.length and r.length > 0 and (offRoad or r.worldGrid or (r.road or 0) >= r.length * N.NO_WALK_LONGER_ROAD)) then
    return 0
  end
  local planned = N.PlannedWalkYards(leg, exempt)
  return math.max(0, Weighed(leg.cont, r.pts, 1, exempt, r.blocked) - planned)
end

-- The other faction's guards on the walks (asked 2026-11-14: a Horde player's walk from the Wetlands into Loch Modan
-- went through Dun Algaz, 1.3k yd past the Alliance's guards, and the flight round by Hammerfall and Kargath lost to it:
-- this check weighed the walks' time and the zones too high, never the guards the router keeps away from. "If there
-- is any other route with avoid enemy territory turned on we should use that instead even if higher level area walks
-- are needed to get there"). Yards of a walk along `pts` within their reach, the towns at its own ends left out as the
-- router leaves them (a stop in one); 0 with the option off (Router.HostileSide nil). A way HOSTILE_RIDE_YD or more
-- nearer them loses whatever its time (HostileBetter): the last resort. Closer than that, time decides, as before (and
-- as the route quality check weighs it: its `safer` is GUARD_YD, 100, fewer; at the router's HOSTILE_FACTOR a walk 89
-- yd nearer them lost to one 123 s slower).
N.HOSTILE_RIDE_YD = 100
N.HOSTILE_TRIES = 3
function N.HostileWalkYards(cont, pts)
  local R = ns.Router
  local side = R and R.HostileSide and R.HostileSide()
  local n = pts and #pts or 0
  if not (side and n >= 4 and ns.Hostile and ns.Hostile[cont] and R.HostileYards and R.HostileTownsNear) then return 0 end
  local exempt = R.EndsExempt(cont, side, pts[1], pts[2], pts[n - 1], pts[n])
  local yd = 0
  for i = 1, n - 3, 2 do
    if R.Breathe then R.Breathe((i + 1) / 2, 25) end -- (a long walk is thousands of pieces: a pause along the way)
    yd = yd + R.HostileYards(cont, pts[i], pts[i + 1], pts[i + 2], pts[i + 3], side, exempt)
  end
  return yd
end
-- Whether a way taking `s1` seconds (as weighed) past `g1` yards of the other faction's guards beats one of `s2`, `g2`.
-- (asked 2026-11-14, in place of the safer way always winning: "If a safe route would 30% longer or more, ask the
-- player if they want to risk going through enemy territory to save time." HOSTILE_SLOWER: that share; the safer way
-- wins up to it, past it time decides here and the ride check asks, N.HostileRisk)
N.HOSTILE_SLOWER = 0.3
function N.HostileBetter(s1, g1, s2, g2)
  if s1 < math.huge and g1 + N.HOSTILE_RIDE_YD <= g2 and s1 < s2 * (1 + N.HOSTILE_SLOWER) then return true end
  if s2 < math.huge and g2 + N.HOSTILE_RIDE_YD <= g1 and s2 < s1 * (1 + N.HOSTILE_SLOWER) then return false end
  return s1 < s2
end
-- The trip's answer to "risk it?" (N.riskOk[N.RiskKey(d)]: true the way past the guards, false the safe way), for the
-- stops as they are (SetStops' new route forgets them, as the zones too high said yes to).
N.riskOk = {}
function N.RiskKey(d)
  return string.format("%s:%.0f:%.0f", tostring(d.cont), d.x, d.y)
end
-- The answer for stop `d`: its own, else the trip's (`trip`: the first answer, for every later stop of the trip; asked
-- 2026-11-18, "they should only be asked once in a multi stop route"). nil: not asked yet.
function N.RiskAnswer(d)
  local a = d and N.riskOk[N.RiskKey(d)]
  if a == nil then a = N.riskOk.trip end
  return a
end
-- The walks of a plan as a route's parts (N.HostileOnRoute's, N.RedOnRoute's).
local function PlanParts(plan, routes)
  local parts = {}
  for li, leg in ipairs(plan) do
    local r = not leg.ride and routes[li]
    if r and r.pts and r.kinds then parts[#parts + 1] = { cont = leg.cont, pts = r.pts, kinds = r.kinds } end
  end
  return { parts = parts }
end

-- Whether a trip from `cont` to stop `d` starts down in a city (a city level, Undercity's) on the stop's continent.
-- (reported 2026-11-18, 1.3.9, Horde level 24 in Undercity to Loch Modan: "fly to The Sepulcher, walk 10.3k yd", away
-- from the stop, with the flight to Tarren Mill known. The plan's straight walk from The Sepulcher missed the Arathi
-- Highlands, too high, and from Tarren Mill crossed them; the road from either crosses them. The ride check, which
-- routes the plan's walks and plans again past a long way round, ran only from the stop's own continent, never down
-- in the city, so the plan's straight lines chose)
function N.CityStart(cont, d)
  return cont ~= d.cont and ns.CityLevels and ns.CityLevels[cont] ~= nil and Geo.Base(cont) == d.cont or false
end

-- A plan with a ride that is ahead of the walk on paper (the route-speed study, 2026-11-25): its rides' times and its
-- own walks straight come to no more than the walk all the way straight, which no routed walk beats. Its seconds, the
-- walk's at the least; nil otherwise (no ride, a stop on another level, a start down in a city, a short trip). Such a
-- trip takes its ride at once and its check never routes the walk all the way: with the flight known from the
-- Crossroads to Gadgetzan the route (a flight and 107 yd on foot) waited 9 s on the 8.5k yd walk's search, 38k nodes,
-- and its best way was searched after, 200k more; Orgrimmar to Silithus ran that walk to its cap.
N.RIDE_FIRST = true
local function RideAhead(cont, x, y, d, legs, walk)
  if not (N.RIDE_FIRST and legs) or d.cont ~= cont or N.CityStart(cont, d) then return nil end
  local straight = math.sqrt((d.x - x) ^ 2 + (d.y - y) ^ 2)
  if straight < N.RIDE_CHECK_MIN_YD then return nil end
  local least, rides = 0, false
  for _, leg in ipairs(legs) do
    rides = rides or leg.ride ~= nil
    least = least + (leg.ride and (leg.ride[7] or 0) or math.sqrt((leg.x2 - leg.x1) ^ 2 + (leg.y2 - leg.y1) ^ 2) / walk)
  end
  if not rides or least > straight / walk then return nil end
  return straight / walk
end
N.RideAhead = RideAhead -- (tests)

-- (`full`: the walk all the way routed whatever the plan looks like on paper, RideAhead's second look)
local function CompareRide(cont, sx, sy, d, walk, tps, opts, sz, full)
  -- (the player's spot rounded; a stop's as it is: it doesn't move, and 25 yd off Cliffspring Falls' was out of the
  -- cave it's down in, so the ride compared wasn't the one taken, the overnight trip sweep, 2026-10-07)
  local q = N.RIDE_CHECK_ROUND
  local qx, qy = sx, sy
  if opts.transient then qx, qy = math.floor(sx / q + 0.5) * q, math.floor(sy / q + 0.5) * q end
  local legs = N.Plan(cont, qx, qy, walk, d, tps, math.huge)
  -- (its plans' walks are side walks, `side`: to docks and flight masters, searched WorldGrid.SIDE_WALK_CAP nodes at
  -- most; the walks to the stop itself too once the walk all the way is known (`sideStop`, below); that walk, `lr`, as
  -- ever)
  local sideOpts = { side = true }
  for k, v in pairs(opts.fixed or {}) do sideOpts[k] = v end
  local fixed = { fixed = sideOpts }
  -- (down in a city on the stop's continent, N.CityStart: no walk there in one, the way out is the city's lift or
  -- tunnel, a ride of the plan's. Only the ways with a ride weighed against each other, the walk out among them; the
  -- walk all the way never wins here, `lr` none)
  local city = N.CityStart(cont, d)
  -- (the ride ahead on paper, RideAhead: its own walks routed first, the walk all the way not at all when the ride's
  -- routed time is still under the walk's least and it passes no guards; else the whole comparison, `full`)
  local ahead = not full and RideAhead(cont, qx, qy, d, legs, walk) or nil
  local noWalk = city or ahead ~= nil
  local lr = not noWalk and LegRoute(cont, qx, qy, d.x, d.y, LegOpts(opts.fixed, sz, N.StopZ(d)), true)
  if not legs then return { won = false, final = true } end
  if not noWalk and not (lr and lr.pts and lr.length and lr.length >= N.RIDE_CHECK_MIN_YD) then return { won = false, final = true } end
  local Rt = ns.Router
  local exempt = Rt and Rt.ZoneAt and { [Rt.ZoneAt(Geo.Base(cont), sx, sy)] = true, [Rt.ZoneAt(Geo.Base(d.cont), d.x, d.y)] = true }
  local walkGuard = (noWalk or Unwalkable(lr)) and 0 or N.HostileWalkYards(cont, lr.pts)
  local walkSecs = (noWalk or Unwalkable(lr)) and math.huge or Weighed(cont, lr.pts, walk, exempt, lr.blocked)
  -- (the walk all the way known (routed, a way found): the plans' walks to the stop itself are side walks too, `sideStop`
  -- (WorldGrid.SIDE_WALK_CAP). A plan is only weighed against that walk then, and one whose last walk needs more isn't
  -- better. 1.4.0's leftover, the route-speed study: from Thelsamar to Kharanos as a Horde player the route settled in
  -- about 25 s, but the plans' walks from Grom'gol's and Tirisfal's docks to Kharanos searched 150,000 nodes round the
  -- guards and 200,000 through them, one plan after another, none finding a way: over a million nodes, the background
  -- never quiet)
  if not noWalk and lr and not lr.pending and not Unwalkable(lr) then sideOpts.sideStop = true end
  -- (issue #348: as an Alliance player walking by Brill, every check was provisional, the ride's walks to far flight
  -- masters and docks, 6k to 30k yd, still searched: each check routed them all, 2 s of background work, and was queued
  -- again at the next recalculation, without a break, though the walk took 211 s and the rides alone thousands.) The
  -- way with a ride at the least: its rides' times and its walks straight, never longer routed (Weighed). Not under the
  -- walk's time, the walk not past the guards (a ride can't win by them, HostileBetter): the walk, with none of the
  -- ride's walks routed; final once the walk is, and while it's still searched only when the rides lose by
  -- RIDE_CHECK_FAR_LOSS times (its line meanwhile may be short of the walk found)
  if walkSecs < math.huge and walkGuard < N.HOSTILE_RIDE_YD then
    local least = 0
    for _, leg in ipairs(legs) do
      least = least + (leg.ride and (leg.ride[7] or 0) or math.sqrt((leg.x2 - leg.x1) ^ 2 + (leg.y2 - leg.y1) ^ 2) / walk)
    end
    if least - N.FlyAllowance(legs, walkSecs) >= walkSecs * (lr.pending and N.RIDE_CHECK_FAR_LOSS or 1) then
      N.lastRideCheck = string.format("walk routed %.0fs (%.0f yd, %.0f past guards) vs with rides at least %.0fs: walk%s",
        walkSecs, lr.length, walkGuard, least, lr.pending and " (provisional, not remembered)" or "")
      return { won = false, final = not lr.pending, legs = legs, x = qx, y = qy }
    end
  end
  -- (its seconds, whether a walk on it is still being searched, and its yards past the other faction's guards)
  local function Time(plan, routes)
    local secs, pending, guard = 0, false, 0
    for li, leg in ipairs(plan) do
      if leg.ride then
        secs = secs + (leg.ride[7] or 0)
      elseif routes[li] then
        local g = Unwalkable(routes[li]) and 0 or N.HostileWalkYards(leg.cont, routes[li].pts)
        secs = secs + (Unwalkable(routes[li]) and math.huge
          or Weighed(leg.cont, routes[li].pts, walk, N.TownExempt(leg, exempt), routes[li].blocked))
        guard = guard + g
        pending = pending or routes[li].pending
      end
    end
    return secs, pending, guard
  end
  -- (its seconds as the route shows them, N.TripSecs': the rides' times and the walks' own yards, none of the choosing
  -- costs Time weighs them by (zones too high, blocked ground, guards, camps). 1.4.10, SPF parity: the choosing cost
  -- picks the way, the time said is the real one; "saves 2 min" was the weighed difference)
  local function RealSecs(plan, routes)
    local secs = 0
    for li, leg in ipairs(plan) do
      if leg.ride then
        secs = secs + (leg.ride[7] or 0)
      elseif routes[li] then
        if Unwalkable(routes[li]) then return math.huge end
        secs = secs + (routes[li].length or 0) / walk
      end
    end
    return secs
  end
  local routes = WalkRoutes(legs, qx, qy, d, fixed, sz)
  local secs, pending, guard = Time(legs, routes)
  -- (a walk on it a long way round, N.WalkDetour, or past the other faction's guards (HOSTILE_RIDE_YD: the plan's walks
  -- are straight lines, and at level 20 the way with a ride walked through Dun Algaz to Thorium Point, 2026-11-14): left
  -- out of this plan, `avoid`, and the way with a ride planned again, up to NO_WALK_TRIES times and HOSTILE_TRIES more;
  -- the best kept. (With only NO_WALK_TRIES, the walks past guards used them up: at level 5 from Elwynn the plans past
  -- Dun Algaz and Stormwind were tried and the zeppelin from Grom'gol, 52 yd past them, never was; the route quality
  -- check, 2026-11-14)
  local avoid, try, tryRoutes, replanned = {}, legs, routes, false
  for _ = 1, N.NO_WALK_TRIES + N.HOSTILE_TRIES do
    local bad
    for li, leg in ipairs(try) do
      -- (or one that found no way at all, the search done: 1.4.10, #1201, Kooki3z 2026-12-08. A no-go area across the
      -- way from Brackenwall's flight master to a stop west of it left that walk no way, the plan with it no time
      -- (math.huge), and none past it was planned: the walk from Orgrimmar, 7.6k yd, won, or in the game the flight
      -- there and 4k yd round, where Camp Taurajo's flight was a short walk off. Only with an area on that continent:
      -- elsewhere a walk with no way is the ground's own, and planning past each one kept the background searching,
      -- test_route_speed_140's Thelsamar to Kharanos past the guards)
      local r = tryRoutes[li]
      local nogo = ns.NoGo and ns.NoGo.AnyOn(leg.cont)
      if not leg.ride and (N.WalkDetour(leg, r, exempt) or (nogo and r and not r.pending and Unwalkable(r))
          or (r and not Unwalkable(r) and N.HostileWalkYards(leg.cont, r.pts) >= N.HOSTILE_RIDE_YD)) then
        bad = leg
        break
      end
    end
    -- (none: the walk that came out longest past the plan's yards, NO_WALK_LONGER_YD or more, N.WalkLonger; off the
    -- roads too once past the first plan, `avoid` not empty)
    if not bad then
      local most = N.NO_WALK_LONGER_YD
      for li, leg in ipairs(try) do
        local extra = not leg.ride and N.WalkLonger(leg, tryRoutes[li], exempt, next(avoid) ~= nil) or 0
        if extra >= most then bad, most = leg, extra end
      end
    end
    if not bad then break end
    local c = avoid[bad.cont] or {}
    avoid[bad.cont] = c
    local from = N.NoWalkCell(bad.x1, bad.y1)
    c[from] = c[from] or {}
    c[from][N.NoWalkCell(bad.x2, bad.y2)] = true
    try = N.Plan(cont, qx, qy, walk, d, tps, math.huge, avoid)
    local rides = false
    for _, leg in ipairs(try or {}) do rides = rides or leg.ride ~= nil end
    if not rides then break end
    tryRoutes = WalkRoutes(try, qx, qy, d, fixed, sz)
    local s, p, g = Time(try, tryRoutes)
    pending = pending or p
    if N.HostileBetter(s, g, secs, guard) then legs, routes, secs, guard, replanned = try, tryRoutes, s, g, true end
  end
  if ahead then
    -- (its walks still searched: the ride for now; routed and no longer under the walk's least, or past guards: the
    -- walk all the way routed after all)
    if pending then
      N.lastRideCheck = string.format("with rides %.0fs (walks still searched) vs the walk at least %.0fs: rides (provisional, not remembered)",
        secs, ahead)
      return { won = true, final = false, legs = legs, x = qx, y = qy, replanned = replanned }
    end
    if not (secs <= ahead and guard < N.HOSTILE_RIDE_YD) then return CompareRide(cont, sx, sy, d, walk, tps, opts, sz, true) end
    N.lastRideCheck = string.format("walk at least %.0fs (not routed) vs with rides %.0fs (%.0f past guards)%s: rides",
      ahead, secs, guard, replanned and " (planned again past a long way round)" or "")
    return { won = true, final = true, legs = legs, x = qx, y = qy, replanned = replanned, ahead = true }
  end
  pending = pending or (lr and lr.pending)
  -- (a flight on the way: the allowance taken off its time for the choice only, N.FlyAllowance)
  local allow = N.FlyAllowance(legs, walkSecs)
  local won = N.HostileBetter(secs - allow, guard, walkSecs, walkGuard) or (secs == math.huge and walkSecs == math.huge) -- (neither: the plan's ride)
  -- (one way HOSTILE_RIDE_YD or more nearer the other faction's guards, and the safe one HOSTILE_SLOWER or more slower:
  -- the player's answer, N.riskOk; none yet, the safe way meanwhile and the question for the popup, `risk`)
  local risk
  local ridesSafe = secs < math.huge and guard + N.HOSTILE_RIDE_YD <= walkGuard
  local walkSafe = walkSecs < math.huge and walkGuard + N.HOSTILE_RIDE_YD <= guard
  if (ridesSafe or walkSafe) and won ~= ridesSafe then
    local ans = N.RiskAnswer(d)
    if ans == nil then
      won = ridesSafe
      local risky = ridesSafe and { parts = { { cont = cont, pts = lr.pts, kinds = lr.kinds } } } or PlanParts(legs, routes)
      local safe = ridesSafe and PlanParts(legs, routes) or { parts = { { cont = cont, pts = lr.pts, kinds = lr.kinds } } }
      local walkReal = (noWalk or Unwalkable(lr)) and math.huge or (lr.length or 0) / walk
      local saved = math.abs(RealSecs(legs, routes) - walkReal)
      if saved == math.huge or saved ~= saved then saved = math.abs(secs - walkSecs) end
      risk = { key = N.RiskKey(d), towns = N.HostileOnRoute(risky), saved = saved, ridesSafe = ridesSafe,
        safeRed = N.RedOnRoute(safe, sx, sy, cont), riskyRed = N.RedOnRoute(risky, sx, sy, cont) }
    else
      won = (ans and walkSafe) or (not ans and ridesSafe) or false
    end
  end
  local walkText = (lr and Unwalkable(lr)) and string.format("walk no way (%.0f yd straight%s)", lr.length or 0,
    lr.noWay and "" or ", roads not joined")
    or string.format("walk routed %.0fs (%.0f yd, %.0f past guards)", walkSecs, lr and lr.length or 0, walkGuard)
  N.lastRideCheck = string.format("%s vs with rides %.0fs (%.0f past guards)%s%s: %s%s%s",
    walkText, secs, guard, allow > 0 and string.format(" (fly allowance %.0fs)", allow) or "",
    replanned and " (planned again past a long way round)" or "",
    won and "rides" or "walk", risk and " (the safe way, asking)" or "", pending and " (provisional, not remembered)" or "")
  -- (the answer in yards, for another run speed: item 128a, RideInstead)
  local fixed = 0
  for _, leg in ipairs(legs) do if leg.ride then fixed = fixed + (leg.ride[7] or 0) end end
  local rescale = not risk and N.riskQuestion == nil and {
    speed = walk, fixed = fixed, planYd = secs < math.huge and math.max(0, secs - fixed) * walk or math.huge,
    walkYd = walkSecs < math.huge and walkSecs * walk or math.huge, guard = guard, walkGuard = walkGuard,
    legs = legs, x = qx, y = qy } or nil
  if rescale then rescale.flies = N.FlyAllowance(legs, 1) > 0 end -- (the allowance again at the new speed, RideInstead)
  return { won = won, final = not pending, legs = legs, x = qx, y = qy, replanned = replanned, risk = risk,
    rescale = rescale, walkKnown = (not noWalk and lr and not lr.pending) or nil }
end

-- The ride check's own plan (CompareRide's, from its rounded spot) from (sx, sy): its first walk from there. Kept when
-- the ride won, never one with a teleport (a row of where the player stood then, and maybe not ready now).
local function Kept(res)
  if not res.won then return nil end
  for _, leg in ipairs(res.legs) do
    if leg.ride and leg.ride.use then return nil end
  end
  return res
end
-- (a plan's rides and where its walks go, to tell two plans apart)
local function PlanKey(legs)
  local out = {}
  for _, leg in ipairs(legs or {}) do
    out[#out + 1] = leg.ride and (tostring(leg.ride) .. ":" .. tostring(leg.from)) or tostring(N.NoWalkCell(leg.x2, leg.y2))
  end
  return table.concat(out, " ")
end
local function PlanFrom(res, sx, sy)
  local legs = {}
  for i, leg in ipairs(res.legs) do
    local c = {}
    for k, v in pairs(leg) do c[k] = v end
    if i == 1 and c.walk and c.x1 == res.x and c.y1 == res.y then c.x1, c.y1 = sx, sy end
    legs[i] = c
  end
  return legs
end

-- The walk planned the whole way, or the best way with a ride: its legs and their routes, or nil
-- (the walk). Compared in the background (Router.Background: a long walk and the ride's walks
-- routed in full were a tenth of a second and more in one frame, on every recalculation while the
-- searches were still running); meanwhile the plan's walk, and the route worked out again once the
-- comparison says ride. Remembered once final (not on provisional routes: a straight line while a
-- terrain search runs makes the walk look short).
-- A ride check's provisional answer held off (1.4.8; the data volunteers' route flips, Kooki3z approved 2026-12-05).
-- From Thunder Bluff's central rise to a stop up in Thousand Needles the route went west on foot, then east by
-- Orgrimmar's zeppelin and Booty Bay's boat, then west again, at each recalculation: 7 turn-rounds in 15 minutes for
-- the reporter. The walk all the way has no way on the world grid ("No way found yet"); a check that searched it said
-- "rides" (provisional: the rides' own walks still searched), and the next check, finding that walk's search queued
-- again, weighed its stand-in line (a sketch, 4.6k yd) and said "walk"; the stop's answer (rideLast) took each in turn.
-- Now an answer whose walk all the way is still searched doesn't replace one for the stop whose walk was searched (a
-- way or none, `walkKnown`); a final answer replaces any, as ever. Whether held.
N.rideWalkKnown = {} -- [stop] = rideLast's answer came from a check whose walk all the way was searched
function N.RideWalkHeld(res, stopKey)
  if res.final or res.walkKnown or not N.rideWalkKnown[stopKey] then return false end
  N.stats = N.stats or {}
  N.stats.rideWalkHeld = (N.stats.rideWalkHeld or 0) + 1
  return true
end
local function RideInstead(cont, sx, sy, d, walk, tps, opts, sz, planRides)
  local legs = N.Plan(cont, sx, sy, walk, d, tps, math.huge)
  local rides = false
  for _, leg in ipairs(legs or {}) do rides = rides or leg.ride ~= nil end
  if not rides then return nil end
  local lvl = UnitLevel and UnitLevel("player")
  local key = string.format("%d:%d:%d:%s:%.0f:%.0f:%s", cont, math.floor(sx / N.RIDE_CHECK_YD), math.floor(sy / N.RIDE_CHECK_YD),
    tostring(d.cont), d.x, d.y, tostring(lvl))
  -- (meanwhile, crossing into another RIDE_CHECK_YD square: the last answer for this stop, not the
  -- plan's walk: that walked the whole way routed in the frame, then the ride again once compared)
  local stopKey = string.format("%s:%.0f:%.0f:%s", tostring(d.cont), d.x, d.y, tostring(lvl))
  local won = rideCheck[key]
  if won == nil then
    ridePending["ride:" .. key] = true
    local spot = rideSpot[key] or { sx, sy }
    rideSpot[key] = spot
    local queued = ns.Router.Background("ride:" .. key, function()
      return CompareRide(cont, spot[1], spot[2], d, walk, tps, opts, sz)
    end, function(res)
      ridePending["ride:" .. key] = nil
      local again = N.rideAgain[key]
      N.rideAgain[key] = nil
      if not res then return end
      -- (the safe way round the other faction's guards much slower: asked, N.CheckRedRoute)
      if res.risk and res.final and N.RiskAnswer(d) == nil then
        res.risk.stopKey = stopKey
        res.risk.plan = Kept({ won = true, legs = res.legs }) -- (the plan with the ride: kept for a "no" or a "yes")
        N.riskQuestion = res.risk
      end
      -- (the answer for now, provisional or not; remembered for this square only once final:
      -- else asked again on the next recalculation)
      local before = rideLast[stopKey] or false
      -- (a provisional answer, its walks still searched, never over a final one: asked 2026-11-16, the safe way shown
      -- with "Risk enemy territory?" up went to the walk past Dun Algaz a few seconds later, before any answer)
      -- (nor one whose walk all the way was still searched over one whose walk was searched, a way or none:
      -- N.RideWalkHeld)
      if N.RideWalkHeld(res, stopKey) then
        if again then N.Invalidate(false) end
        return
      end
      if res.final or not rideFinal[stopKey] then rideLast[stopKey] = res.won end
      if res.final then rideFinal[stopKey] = true end
      if res.walkKnown then N.rideWalkKnown[stopKey] = true end
      if res.final then rideCheck[key], ridePlan[key], N.rideScale[key] = res.won, Kept(res), res.rescale end
      if res.final and res.won and ridePlan[key] then ridePlanLast[stopKey] = ridePlan[key] end
      -- (the other way, or the ride that won isn't the one the route has: the route worked out again)
      if res.won ~= before or (ridePlan[key] and PlanKey(ridePlan[key].legs) ~= PlanKey(legs)) then
        N.Invalidate(false)
      elseif again and not res.final then
        N.Invalidate(false) -- (asked again meanwhile, N.rideAgain: provisional, so checked again with what landed)
      end
    end, nil, true) -- (`low`: it and its walks after the route's own searches, Router.Pump; 2026-11-23, the sand south
    -- of Gadgetzan to Uldum: the check's 90 walks between docks and flight masters queued ahead of the straight walk there,
    -- which was dropped half searched, and the route settled on walking round by Steamwheedle Port)
    if queued == false then N.rideAgain[key] = true end -- (already queued or running: asked again once it's done)
    won = rideCheck[key]
    -- (not for a ride's landing, `opts.landing` (RideOn): the stop's last answer came from where the ride was boarded, the
    -- far end of the flight. 1.4.13, Kooki3z 2026-12-15, flying to Freewind Post for the Great Lift's top: that answer,
    -- "rides" (the flight to Freewind), was taken at the landing, and its plan with a ride wanted flew on to Camp Taurajo
    -- and walked back south; with the boarding spot's plan kept, back to that flight master to fly to Freewind again.
    -- The landing's own check meanwhile, the plan's own way till it's in)
    if won == nil and not opts.landing then won = rideLast[stopKey] end
    -- (nothing said for this stop yet, the plan itself rides and is ahead of the walk on paper, RideAhead: the ride
    -- meanwhile, the walk all the way never asked for; the check, queued above, says so or routes the walk after all)
    if won == nil and planRides and RideAhead(cont, sx, sy, d, legs, walk) then won = true end
  else
    -- (asked at another run speed: weighed again from its yards, item 128a)
    local sc = N.rideScale[key]
    if sc and walk and walk > 0 and math.abs(walk - sc.speed) > sc.speed * N.RIDE_RESCALE then
      local s1 = sc.planYd < math.huge and sc.fixed + sc.planYd / walk or math.huge
      local s2 = sc.walkYd < math.huge and sc.walkYd / walk or math.huge
      local allow = sc.flies and N.FlyAllowance(sc.legs, s2) or 0
      local w2 = N.HostileBetter(s1 - allow, sc.guard, s2, sc.walkGuard) or (s1 == math.huge and s2 == math.huge)
      sc.speed = walk
      N.rideRescaled = (N.rideRescaled or 0) + 1
      if w2 ~= won then
        won, rideCheck[key], rideLast[stopKey] = w2, w2, w2
        ridePlan[key] = w2 and Kept({ won = true, legs = sc.legs, x = sc.x, y = sc.y }) or nil
        if ridePlan[key] then ridePlanLast[stopKey] = ridePlan[key] end
      end
    end
    -- (once: added on every recalculation, the 2026-11-18 capture's said it 60 times over)
    local said = N.lastRideCheck or ""
    if said:sub(-13) ~= " [remembered]" then N.lastRideCheck = said .. " [remembered]" end
  end
  -- (`open`: a landing's own check not in yet; RideOn works the way on out again till it is)
  local open = opts.landing and rideCheck[key] == nil or nil
  if not won then return nil, nil, won, open end
  -- (the ride that won the check is the one taken: planned again past a long way round, or from the check's spot)
  -- (a square not checked yet: the stop's last plan with a ride, not the plan's own guess, which may be the walk;
  -- 2026-11-16, a step indoors at Tarren Mill and the route past Dun Algaz while the safe way was the answer)
  local plan = ridePlan[key] or (not opts.landing and ridePlanLast[stopKey]) or nil
  if plan then legs = PlanFrom(plan, sx, sy) end
  return legs, WalkRoutes(legs, sx, sy, d, opts, sz), true, open
end

-- A walk the plan took that isn't one (asked 2026-10-07: from Dolanaar the route to the boat at Rut'theran Village
-- walked straight down the side of Teldrassil, not by Darnassus's teleporter; the plan's walks are straight lines):
-- routed, its straight pieces off the roads (NO_WALK_PIECE_YD and longer) over ground the terrain blocks come to
-- NO_WALK_YD, or there's no way at all (`noWay`). Left out of the plan (N.noWalk) and the stretch planned again, up to
-- NO_WALK_TRIES times (left out, a walk past a dock to the same place was the next try's); the plan weighing least
-- kept, those yards at the router's cost.
N.NO_WALK_YD, N.NO_WALK_PIECE_YD, N.NO_WALK_TRIES = 600, 100, 3
-- Yards of a walk's drawn line, its straight pieces off the roads (NO_WALK_PIECE_YD and longer), the terrain blocks,
-- whether its searches are done or not (BlockedYards: only once they are).
function N.LineBlockedYards(cont, r)
  local P, R = ns.Passability, ns.Router
  if not (r and r.pts and r.kinds and P and P.SegmentCost and R) then return 0 end
  -- (the world grid's walk, 1.4.0 test: walked on the map's own mesh, its straight pieces over ground the terrain grid
  -- calls steep or closed aren't blocked; WorldGrid.lua)
  if r.worldGrid then return 0 end
  local yd, pts, looked = 0, r.pts, 0
  for i, k in ipairs(r.kinds) do
    if k == R.KIND_OFFROAD then
      local x1, y1, x2, y2 = pts[2 * i - 1], pts[2 * i], pts[2 * i + 1], pts[2 * i + 2]
      local dd = math.sqrt((x2 - x1) ^ 2 + (y2 - y1) ^ 2)
      if dd >= N.NO_WALK_PIECE_YD then
        looked = looked + 1
        if R.Breathe then R.Breathe(looked, 25) end -- (in a background job: long routes have hundreds of pieces)
        if not P.SegmentCost(cont, x1, y1, x2, y2) then yd = yd + dd end
      end
    end
  end
  return yd
end
function N.BlockedYards(cont, r)
  if not r then return 0 end
  if r.noWay then return math.huge end
  if r.pending then return 0 end
  return N.LineBlockedYards(cont, r)
end
-- A walk still being searched, judged by the line it's drawn as for now: NO_WALK_YD or more of it over blocked ground
-- is as good as blocked (else 0). Counted as nothing, it made every walk down the side of Teldrassil look clear while
-- its search ran: the planner left out the one already known blocked, planned the next walk down (to Rut'theran's
-- flight master, still searched), weighed the known one a second lighter, kept it for good, and the teleporter never
-- came up (the user, 2026-10-07: to Darkshore from Dolanaar, the route walked straight down the tree's side). Only
-- for the planning call it's made in (WithoutBlockedWalks): searched by the next, the walk is judged by what was found.
function N.ProvisionalBlockedYards(cont, r)
  if not (r and r.pending) then return 0 end
  -- (the world grid's line meanwhile, Router.GridWaiting: not judged by the terrain grid; the grid's own answer decides
  -- once it lands, a way or no way. Kooki3z 2026-11-23: the old routing fighting the grid; the walk from Tanaris' sands
  -- to Uldum was left out for the flights while searched)
  if r.worldGrid then return 0 end
  local yd = N.LineBlockedYards(cont, r)
  return yd >= N.NO_WALK_YD and yd or 0
end
function N.PlanWeighed(legs, routes, walk, exempt)
  local secs = 0
  for li, leg in ipairs(legs) do
    if leg.ride then
      secs = secs + (leg.ride[7] or 0)
    elseif routes[li] then
      local b = math.max(N.BlockedYards(leg.cont, routes[li]), N.ProvisionalBlockedYards(leg.cont, routes[li]))
      if b == math.huge or Unwalkable(routes[li]) then return math.huge end
      secs = secs + Weighed(leg.cont, routes[li].pts, walk, N.TownExempt(leg, exempt), math.max(b, routes[li].blocked or 0))
    end
  end
  return secs
end
-- (a walk left out with no better way found is put back and kept, N.walkKept: no plan again for it. Each recalculation
-- tried every way again, a route's work three times in the frame: 250 ms redraws in the overnight trip sweep,
-- 2026-10-07; and the walk stayed left out, so the plans after it settled for a worse one)
-- (and a walk to the stretch's stop kept so, every walk to that stop: ["*"][stop's cell]. The way to a stop out in the
-- sea off Azshara crosses 1,600 yd of water from any road; from each new flight master on the plan, it was planned
-- again three times at a recalculation, 250 ms in the frame. Left out entirely, a stop in Lake Mennar lost the better
-- way the plan without its last walk had, the overnight trip sweep, 2026-10-07)
N.walkKept = {}
function N.WalkKept(cont, x1, y1, x2, y2)
  local c = N.walkKept[cont]
  if not c then return false end
  local to = N.NoWalkCell(x2, y2)
  local from = c[N.NoWalkCell(x1, y1)]
  return (from and from[to]) or (c["*"] and c["*"][to]) or false
end
-- Whether plan leg `leg` is a walk from (sx, sy) on `cont`, a spot off the floors of a city's grid (CityGrid.OffGridSpot,
-- the player swimming or not: IsSwimming).
function N.OffGridStart(cont, sx, sy, leg)
  local CG = ns.CityGrid
  if not (leg and not leg.ride and leg.cont == cont and leg.x1 == sx and leg.y1 == sy) then return false end
  if not (CG and CG.On and CG.On() and CG.OffGridSpot) then return false end
  return CG.OffGridSpot(cont, sx, sy, N.Swimming()) == true
end
-- The walks left out from the player's spot off a city's grid floors: { { cont, from cell, to cell }, ... } (N.noWalk's
-- keys). Once the player at (px, py) is on the grid's floors again: put back, and the route worked out again.
N.offGridBlocks = {}
function N.CheckOffGridBlocks(px, py, cont)
  if not N.offGridBlocks[1] or not px then return false end
  local CG = ns.CityGrid
  if CG and CG.OffGridSpot and CG.OffGridSpot(cont, px, py, N.Swimming()) then return false end
  -- (the planned costs again, N.Invalidate's "costs": the walks left out and kept, and the plan kept to compare the
  -- next with, the hearth's; with only the canal's walks put back, the plan stayed the hearth's)
  N.offGridBlocks = {}
  N.Invalidate(true, "costs")
  return true
end
function N.WithoutBlockedWalks(cont, sx, sy, d, walk, tps, opts, sz, legs, routes, memo)
  local best, bestLegs, bestRoutes, bestAt, exempt
  local tried = {} -- { cont, from cell, to cell }: the walks left out here, in order
  memo = memo or {} -- (the walks routed for the plans here, the stretch's first plan's too: WalkRoutes')
  -- (a stop on another continent: a walk before the last that's a long way round, N.WalkDetour, left out too. The ride
  -- check (CompareRide), which plans again past one, runs only for a stop on the player's continent; reported for
  -- 1.4.2, level 30 from Ironforge's bank to Ratchet the plan walked to Menethil's dock, 1,040 yd straight through the
  -- mountain and 8.3k round by Loch Modan, not to Ironforge's gryphon master 360 yd off)
  local overseas = Geo.Base(d.cont) ~= Geo.Base(cont)
  local Rt0 = ns.Router
  local detourExempt = overseas and Rt0 and Rt0.ZoneAt and { [Rt0.ZoneAt(Geo.Base(cont), sx, sy)] = true,
    [Rt0.ZoneAt(Geo.Base(d.cont), d.x, d.y)] = true } or nil
  for _ = 1, N.NO_WALK_TRIES do
    local bad, provisional
    for li, leg in ipairs(legs) do
      if not leg.ride and not N.WalkKept(leg.cont, leg.x1, leg.y1, leg.x2, leg.y2) then
        if N.BlockedYards(leg.cont, routes[li]) >= N.NO_WALK_YD then
          bad = leg
          break
        elseif N.ProvisionalBlockedYards(leg.cont, routes[li]) > 0 then
          bad, provisional = leg, true
          break
        elseif overseas and li < #legs and N.WalkDetour(leg, routes[li], detourExempt) then
          bad = leg
          break
        end
      end
    end
    if not bad then break end
    -- (the walk left out is to the stop, and the world grid can't reach the stop from round here (WorldGrid.Unreached):
    -- every other plan ends with a walk to it too, no way as well; none tried. Item 84c: Kooki3z's stop inside the
    -- Wailing Caverns, the plans by Ratchet's, Thunder Bluff's and Orgrimmar's flight masters searched for it, the
    -- route never settling)
    local WG = ns.WorldGrid
    if not bad.ride and bad.cont == d.cont and WG and WG.StopUnreached and WG.On and WG.On()
        and (bad.x2 - d.x) ^ 2 + (bad.y2 - d.y) ^ 2 <= 1 and WG.StopUnreached(d.cont, d.x, d.y) then
      break
    end
    if not best then
      local Rt = ns.Router
      exempt = Rt and Rt.ZoneAt and { [Rt.ZoneAt(Geo.Base(cont), sx, sy)] = true,
        [Rt.ZoneAt(Geo.Base(d.cont), d.x, d.y)] = true } or nil
      best, bestLegs, bestRoutes, bestAt = N.PlanWeighed(legs, routes, walk, exempt), legs, routes, 0
    end
    local c = N.noWalk[bad.cont] or {}
    N.noWalk[bad.cont] = c
    local from, to = N.NoWalkCell(bad.x1, bad.y1), N.NoWalkCell(bad.x2, bad.y2)
    c[from] = c[from] or {}
    c[from][to] = true
    -- (from the player's spot off a city's grid floors (in a canal): kept to the spot, put back once the player is on
    -- the grid again, N.CheckOffGridBlocks. For the trip, it barred every walk from that 200-yd round, and back on the
    -- street the plan still took the dock or the hearth; 1.4.3)
    if N.OffGridStart(cont, sx, sy, bad) then N.offGridBlocks[#N.offGridBlocks + 1] = { bad.cont, from, to } end
    tried[#tried + 1] = { bad.cont, from, to, provisional = provisional }
    legs = N.Plan(cont, sx, sy, walk, d, tps)
    if not legs then break end
    routes = WalkRoutes(legs, sx, sy, d, opts, sz, memo)
    local w = N.PlanWeighed(legs, routes, walk, exempt)
    if w < best then best, bestLegs, bestRoutes, bestAt = w, legs, routes, #tried end
  end
  if not best then return legs, routes end
  -- (the walks left out after the best plan was found: put back, and kept)
  local function Keep(c, from, to)
    local k = N.walkKept[c] or {}
    N.walkKept[c] = k
    k[from] = k[from] or {}
    k[from][to] = true
  end
  for i = bestAt + 1, #tried do
    local t = tried[i]
    N.noWalk[t[1]][t[2]][t[3]] = nil
    if not t.provisional then Keep(t[1], t[2], t[3]) end -- (a walk judged while searched: never kept)
  end
  -- (and those left out for the best plan only while searched: put back, judged again once found, N.ProvisionalBlockedYards)
  for i = 1, bestAt do
    local t = tried[i]
    if t.provisional then N.noWalk[t[1]][t[2]][t[3]] = nil end
  end
  -- (the best plan still walking to the stop over blocked ground, no plan tried got round it, or its walk there still
  -- searched after one that was: every walk to the stop kept. Searched in the background, the walk there looked clear
  -- until found, and the trip was planned again a second time)
  local stopCell, sawStop = N.NoWalkCell(d.x, d.y), false
  -- (only walks known blocked: one left out while still searched says nothing yet, and counted it kept every walk to
  -- the stop, so the next call couldn't leave the walk straight there out and never reached Teldrassil's teleporter)
  for _, t in ipairs(tried) do sawStop = sawStop or (not t.provisional and t[1] == d.cont and t[3] == stopCell) end
  for li, leg in ipairs(bestLegs) do
    local r = bestRoutes[li]
    if not leg.ride and leg.cont == d.cont and leg.x2 == d.x and leg.y2 == d.y
        and (N.BlockedYards(leg.cont, r) >= N.NO_WALK_YD or (sawStop and r and r.pending)) then
      Keep(leg.cont, "*", stopCell)
    end
  end
  return bestLegs, bestRoutes
end

-- The dungeon's or raid's portal (a row of ns.Transports) whose end out here is at (x, y) on `cont`'s continent, within
-- ENTRANCE_SPOT_YD (its icon's spot, G.InstanceEntrances), or nil.
N.ENTRANCE_SPOT_YD = 3
function N.EntrancePortalAt(cont, x, y)
  if not (cont and x and y) then return nil end
  local base = Geo.Base(cont)
  for _, t in ipairs(ns.Transports or {}) do
    if t[8] == "portal" and N.IsInstanceLevel(t[4]) and Geo.Base(t[1]) == base
        and (t[2] - x) ^ 2 + (t[3] - y) ^ 2 <= N.ENTRANCE_SPOT_YD ^ 2 then
      return t
    end
  end
  return nil
end

-- The height of a raid's way in through another instance at (x, y) on `cont` (Data/Instances.lua's `ghost`, with its
-- height: Blackwing Lair's Orb of Command over the lava; item 185), or nil.
function N.EntranceGhostZ(cont, x, y)
  if not (cont and x and y) then return nil end
  local base = Geo.Base(cont)
  for _, info in pairs(ns.Instances or {}) do
    local g = info.ghost
    if g and g[4] and Geo.Base(g[1]) == base and (g[2] - x) ^ 2 + (g[3] - y) ^ 2 <= N.ENTRANCE_SPOT_YD ^ 2 then
      return g[4]
    end
  end
  return nil
end
-- A stop at a dungeon's or raid's way in deep under the ground there (UNDER_GROUND_Z or more under the map's ground:
-- Blackrock Depths' door at 166 in the mountain, its side at 274): not reached by x and y from up top. The game gives
-- no height (UnitPosition's z is 0 here), so the player's IsIndoors tells: outdoors, they're over it (CheckArrival).
N.UNDER_GROUND_Z = 10
function N.EntranceUnderGround(d)
  local t = d and N.EntrancePortalAt(d.cont, d.x, d.y)
  local h = t and N.StopHeight(d)
  local R = ns.Router
  local gz = h and R and R.GroundZ and R.GroundZ(d.cont, d.x, d.y)
  return gz ~= nil and h < gz - N.UNDER_GROUND_Z
end

-- Whether level `lvl` is a dungeon's or a raid's (Data/Instances.lua), not a map between places (the Deeprun Tram's).
function N.IsInstanceLevel(lvl)
  local l = lvl and ns.CityLevels and ns.CityLevels[lvl]
  return (l and l.instance and not l.transit) and true or false
end

-- A stretch's legs without what's inside a dungeon or raid the player isn't in (`here`: the instance level they're in,
-- or nil): its walks and the portal in, the stretch ending at the portal (asked 2026-11-23, Kooki3z 11 yd from the
-- Deadmines' portal with a stop inside: "853 yd, 2m 17s" counted the walk inside; "routing to a spot in the dungeon
-- should only ever lead to the dungeon entrance". The position is hidden in there, so the walk inside is the dungeon's
-- map's, once in). The portal out of one stays: the way on from it. Returns legs, routes and, for a stop inside one,
-- { level, ride, from, needs } (the portal in, when it's this stretch's): Steps' "Then inside", the panel's "Board the
-- portal". `needs`: what a way in on the stretch asks that the character hasn't got (a row's `needs`, the instance's
-- own gate: Onyxia's Lair's Drakefire Amulet, Data/Instances.lua; the steps say it, N.NeedsText).
function N.OutsideInstances(legs, routes, d, here)
  local function Away(c) return c ~= here and N.IsInstanceLevel(c) end
  local keep, keepRoutes, ride, from, needs = {}, {}, nil, nil, nil
  for li, leg in ipairs(legs) do
    local drop
    if leg.ride then
      drop = Away(leg.from == 2 and leg.ride[1] or leg.ride[4])
      if drop and not ride then ride, from = leg.ride, leg.from end
      if drop and not needs and leg.ride.needs and not N.RideGateOpen(leg.ride.needs) then needs = leg.ride.needs end
    else
      drop = Away(leg.cont)
    end
    if not drop then
      keep[#keep + 1] = leg
      keepRoutes[#keep] = routes and routes[li]
      ride, from = nil, nil -- (only the portal after the last leg kept: the one into the stop's)
    end
  end
  local inside = Away(d.cont) and { level = d.cont, ride = ride, from = from, needs = needs } or nil
  if #keep == #legs then return legs, routes, inside end
  return keep, keepRoutes, inside
end

N.INTERIM_WALK_SHARE = 2
local function WithDrop(o, cap)
  if not o then return o end
  local c = {}
  for k, v in pairs(o) do c[k] = v end
  c.maxDrop = cap
  return c
end
-- Two walks meeting at a place, `a` ending there and `b` starting there (flat point lists): the way out and back along
-- the same line cut, while the two stay within SPUR_YD of each other going back along `a` and on along `b` (out along
-- Ratchet's pier to its dock and back, items 65/65b). Returns `a` and `b` trimmed and the yards cut (both sides), or
-- nil when the spur is under SPUR_MIN_YD.
N.SPUR_YD, N.SPUR_MIN_YD, N.SPUR_STEP = 12, 30, 4
function N.TrimSpur(a, b)
  if not (a and b and #a >= 4 and #b >= 4) then return nil end
  local function Walker(pts, back)
    local n = #pts / 2
    local i = back and n or 1
    local w = { x = pts[2 * i - 1], y = pts[2 * i], i = i, along = 0 }
    function w.Step(d)
      while d > 0 do
        local j = back and w.i - 1 or w.i + 1
        if j < 1 or j > n then return false end
        local qx, qy = pts[2 * j - 1], pts[2 * j]
        local seg = math.sqrt((qx - w.x) ^ 2 + (qy - w.y) ^ 2)
        if seg > d then
          w.x, w.y = w.x + (qx - w.x) * d / seg, w.y + (qy - w.y) * d / seg
          w.along = w.along + d
          return true
        end
        w.x, w.y, w.i, d = qx, qy, j, d - seg
        w.along = w.along + seg
      end
      return true
    end
    return w
  end
  local wa, wb = Walker(a, true), Walker(b, false)
  local spur = 0
  while true do
    local okA, okB = wa.Step(N.SPUR_STEP), wb.Step(N.SPUR_STEP)
    if not (okA and okB) then break end
    if (wa.x - wb.x) ^ 2 + (wa.y - wb.y) ^ 2 > N.SPUR_YD * N.SPUR_YD then break end
    spur = wa.along
  end
  if spur < N.SPUR_MIN_YD then return nil end
  -- (cut at `spur` yards back along `a` and on along `b`: the points past it dropped, the cut point added)
  local function Cut(pts, back, d)
    local n = #pts / 2
    local w = Walker(pts, back)
    w.Step(d)
    local out = {}
    if back then
      for k = 1, w.i do out[#out + 1], out[#out + 2] = pts[2 * k - 1], pts[2 * k] end
      if out[#out - 1] ~= w.x or out[#out] ~= w.y then out[#out + 1], out[#out + 2] = w.x, w.y end
    else
      out[1], out[2] = w.x, w.y
      for k = w.i + 1, n do out[#out + 1], out[#out + 2] = pts[2 * k - 1], pts[2 * k] end
      if #out < 4 then out[3], out[4] = pts[2 * n - 1], pts[2 * n] end
    end
    return out
  end
  local a2, b2 = Cut(a, true, spur), Cut(b, false, spur)
  b2[1], b2[2] = a2[#a2 - 1], a2[#a2] -- (the two joined where the first now ends: no gap between)
  return a2, b2, spur * 2
end

-- A stretch's walk options with stop d's own limits: its jumps avoided (N.LegMaxDrop: its walks searched with that drop
-- limit) and its swimming avoided (N.AvoidLegSwim). Stretch's, and the way back onto a walk's (Rejoin: the same costs).
function N.LegLimits(opts, d)
  local cap = N.LegMaxDrop(d)
  if cap then
    opts = WithDrop(opts, cap)
    opts.fixed = WithDrop(opts.fixed or {}, cap)
  end
  if d.avoidSwim then
    opts = WithDrop(opts, opts.maxDrop)
    opts.noSwim = true
    opts.fixed = WithDrop(opts.fixed or {}, opts.fixed and opts.fixed.maxDrop)
    opts.fixed.noSwim = true
  end
  return opts
end
local function Stretch(cont, sx, sy, d, walk, opts, sz)
  opts = N.LegLimits(opts, d)
  -- from the player's position: the teleports ready now may start the trip
  local tps = opts.teleports -- the teleports this stretch may start with (AssignTeleports)
  local legs, planSecs = N.Plan(cont, sx, sy, walk, d, tps)
  if not legs then return nil end
  local routes
  -- (walk vs ride, both routed: when the plan walks all the way, and when it rides, not a teleport,
  -- on this continent: its straight lines can pick a ride that's slower, a walk round to a flight
  -- master far off; reported, Winterspring to Aldrassil at level 14)
  local rides, rideOpen = false, nil
  for _, leg in ipairs(legs) do rides = rides or (leg.ride ~= nil and not leg.ride.use) end
  local check = math.sqrt((d.x - sx) ^ 2 + (d.y - sy) ^ 2) >= N.RIDE_CHECK_MIN_YD / N.WALK_FACTOR
  if not check and #legs == 1 and legs[1].walk and legs[1].cont == cont and d.cont == cont then
    routes = WalkRoutes(legs, sx, sy, d, opts, sz) -- (routed here, not later: RIDE_CHECK_FAR_YD)
    local r = routes[1]
    check = r and not r.pending and r.length >= N.RIDE_CHECK_FAR_YD or false
  end
  -- (a stop the world grid can't reach from round here (WorldGrid.Unreached: a short leg's whole budget searched in
  -- vain): no ride weighed, its last walk to the same stop no way too. Item 84c: Kooki3z's stop inside the Wailing
  -- Caverns; the ride check's walks to Ratchet's, Thunder Bluff's and Orgrimmar's flight masters were searched for it)
  local WG = ns.WorldGrid
  if check and WG and WG.On and WG.On() and WG.StopUnreached and WG.StopUnreached(d.cont, d.x, d.y) then check = false end
  -- (and from down in a city on the stop's continent with a ride, N.CityStart: the rides weighed, not the walk)
  local city = rides and N.CityStart(cont, d)
  if ((#legs == 1 and legs[1].walk) or rides) and legs[1].cont == cont and (d.cont == cont or city) and check then
    local ride, rideRoutes, won, open = RideInstead(cont, sx, sy, d, walk, tps, opts, sz, rides)
    rideOpen = open
    if ride then
      legs, routes = ride, rideRoutes
    elseif won == false and rides and not city then -- (walking all the way wins)
      legs, routes = { { walk = true, cont = cont, x1 = sx, y1 = sy, x2 = d.x, y2 = d.y } }, nil
    elseif won == nil and rides and not city then
      -- (the ride check not done yet, and nothing it said for this stop: meanwhile the walk, routed, where there's a way
      -- on foot and it weighs (as the check weighs it) no more than INTERIM_WALK_SHARE times the plan's time; the ride
      -- once the check says so. Not the plan's ride, chosen by straight lines: reported 2026-11-14, level 20 from Tarren
      -- Mill to the Wetlands showed "fly to The Sepulcher, walk 13.1k yd" for half a minute, the straight walk there
      -- crossing the Arathi Highlands, too high, and the road there through them the way it took. A walk far longer
      -- than the plan's ride, Undercity to Hammerfall, keeps the ride meanwhile)
      local wl = { { walk = true, cont = cont, x1 = sx, y1 = sy, x2 = d.x, y2 = d.y } }
      local wr = WalkRoutes(wl, sx, sy, d, opts, sz)
      local Rt = ns.Router
      local exempt = Rt and Rt.ZoneAt and { [Rt.ZoneAt(Geo.Base(cont), sx, sy)] = true, [Rt.ZoneAt(Geo.Base(d.cont), d.x, d.y)] = true }
      if wr[1] and not Unwalkable(wr[1]) and not wr[1].noWay and wr[1].pts and planSecs
          and Weighed(cont, wr[1].pts, walk, exempt, wr[1].blocked) <= planSecs * N.INTERIM_WALK_SHARE then
        legs, routes = wl, wr
      end
    end
  end
  local memo = {}
  routes = routes or WalkRoutes(legs, sx, sy, d, opts, sz, memo)
  legs, routes = N.WithoutBlockedWalks(cont, sx, sy, d, walk, tps, opts, sz, legs, routes, memo)
  local inside
  legs, routes, inside = N.OutsideInstances(legs, routes, d, opts.here)
  -- (a plan with rides or through a point (two walks), one of whose walks has no way: the plain walk instead, when it
  -- has one, never no route
  -- at all. Item 82h: a 550 yd trip in the Barrens planned by the Crossroads' flight master, whose walk there had no way
  -- on the grid; the whole trip came out "no way" though the walk round the hill is 723 yd)
  do
    local hasRide, bad = false, false
    for li, leg in ipairs(legs) do
      if leg.ride then hasRide = true elseif routes[li] and routes[li].noWay then bad = true end
    end
    if (hasRide or #legs > 1) and bad and d.cont == cont then
      local wl = { { walk = true, cont = cont, x1 = sx, y1 = sy, x2 = d.x, y2 = d.y } }
      local wr = WalkRoutes(wl, sx, sy, d, opts, sz)
      if wr[1] and not wr[1].noWay then legs, routes = wl, wr end
    end
  end
  -- (a walk with no way there, the Router's `noWay`: a line through a wall or over blocked ground with
  -- no roads or walk round: none, "No way there found", rather than that line drawn; a broken road
  -- network drew one over the mountains from Ironforge, 2026-10-01)
  for li, leg in ipairs(legs) do
    local r = routes[li]
    -- (no way with a removed swim's water banned, or only a hop over it: that water swum after all, N.LiftSwimBans;
    -- planned again)
    if not leg.ride and r and not r.pending and not opts.lifted and (r.noWay or (r.blocked and N.SwimBanYards(leg.cont, r) > 0))
        and N.LiftSwimBans(leg.cont, leg.x1, leg.y1, leg.x2, leg.y2) then
      local o = {}
      for k, v in pairs(opts) do o[k] = v end
      o.lifted = true
      return Stretch(cont, sx, sy, d, walk, o, sz)
    end
    if not leg.ride and r and r.noWay then
      -- (none but up or down a cliff, the Router's `cliff`: said so, N.CLIFF_TEXT)
      if r.cliff then N.noWayCliff = true end
      if r.gridGap then N.noWayGrid = true end -- (the world grid's: "No way found yet", WorldGrid.NoWay)
      return nil
    end
  end
  local st = { parts = {}, legs = legs, first = 0, walk = 0, ride = 0, road = 0, inside = inside, rideOpen = rideOpen }
  local rode = false
  for li, leg in ipairs(legs) do
    if leg.ride then
      local t = leg.ride
      local c1, x1, y1, c2, x2, y2 = t[1], t[2], t[3], t[4], t[5], t[6]
      if leg.from == 2 then c1, x1, y1, c2, x2, y2 = t[4], t[5], t[6], t[1], t[2], t[3] end
      local bx, by = Geo.IntoAny(c2, x2, y2, c1) -- (onto an isle shown as an inset too: Zephras Isle's)
      if t.use then -- a teleport: nothing to draw
      elseif t.pts then -- a flight: through its connecting stops (one continent)
        local kinds = {}
        for k = 1, #t.pts / 2 - 1 do kinds[k] = N.KIND_TRANSPORT end
        -- (in the air over the continent: not on a city's level, from its flight master down in
        -- it, Undercity's; the map doesn't draw what's down in a city while the player is up top)
        st.parts[#st.parts + 1] = { cont = Geo.Base(c1), pts = t.pts, kinds = kinds }
      elseif bx then
        st.parts[#st.parts + 1] = { cont = Geo.Base(c1) == Geo.Base(c2) and c1 or Geo.Base(c1), pts = { x1, y1, bx, by },
          kinds = { N.KIND_TRANSPORT } }
      end
      st.ride = st.ride + t[7]
      rode = true
    else
      local lr = routes[li]
      -- (two walks in a row, a dock or tower walked to and away from with no ride: the way out and back along the same
      -- line cut, N.TrimSpur. Items 65/65b)
      local prevPart = st.parts[#st.parts]
      local prevLeg = legs[li - 1]
      if prevPart and prevPart.leg == prevLeg and prevLeg and not prevLeg.ride and prevPart.cont == leg.cont then
        local a2, b2, cut = N.TrimSpur(prevPart.pts, lr.pts)
        if cut then
          prevPart.pts = a2
          prevPart.kinds = { unpack(prevPart.kinds or {}, 1, math.max(0, #a2 / 2 - 1)) }
          if prevPart.fz then prevPart.fz = { unpack(prevPart.fz, 1, #a2 / 2) } end
          if prevPart.zs then prevPart.zs = { unpack(prevPart.zs, 1, #a2 / 2) } end
          lr = setmetatable({ pts = b2, kinds = { unpack(lr.kinds or {}, #lr.kinds - (#b2 / 2 - 1) + 1) },
            fz = lr.fz and { unpack(lr.fz, #lr.fz - #b2 / 2 + 1) } or nil,
            zs = lr.zs and { unpack(lr.zs, #lr.zs - #b2 / 2 + 1) } or nil, length = math.max(0, (lr.length or 0) - cut / 2),
            road = lr.road, pending = lr.pending }, { __index = lr })
          st.walk = st.walk - cut / 2
          N.stats = N.stats or {}
          N.stats.spursTrimmed = (N.stats.spursTrimmed or 0) + 1
        end
      end
      -- (the world grid's stand-in while it works the walk out, Router.GridWaiting: its quick sketch, or the line with
      -- none, `unknown`: the map draws them so, GPSFrame's G.SketchLook)
      st.parts[#st.parts + 1] = { cont = leg.cont, pts = lr.sketchPts or lr.pts, kinds = lr.sketchKinds or lr.kinds,
        zs = lr.zs, fz = lr.fz, leg = leg, blocked = lr.blocked, unconnected = lr.unconnected, sketch = lr.sketch,
        unknown = lr.unknownLine }
      st.walk, st.road = st.walk + lr.length, st.road + lr.road
      if lr.pending then st.pending = true end
      leg.yards = lr.length
      if not rode then st.first = st.first + lr.length end
    end
  end
  return st
end

local later = {} -- the stretches between stops don't depend on the player: cached
local pairCosts, pairCount = {}, 0 -- OrderStops: planned seconds between two stops
N.ORDER_WALK_YD = 1200 -- OrderStops: stops closer than this are just walked (no plan needed)
local kept -- the last route, kept through Invalidate to compare a recalculation with
function N.KeptRoute() return kept end -- (N.TrackRouteZ's, the route followed while it's worked out again)

-- Following the route like a car GPS: while the player stays near the first part (the
-- walk from them), trim what's behind them and count the distances down, without
-- recalculating anything. False when they're off the route (then it's recalculated).
N.JOIN_REPICK_YD = 10 -- off the walk to the road by this much: it's worked out again
-- A jump down a ledge or across a gap ahead (Router.KIND_DROP, KIND_JUMP) holds the route at its top (Kooki3z 2026-11-22:
-- "when at a jump down location, don't clear until jump happens or rerouting is needed"): standing at the ledge, the
-- player is still before it, however near the foot is across, so "Jump down here" and the orange arrow stay. It's
-- passed when the player falls (IsFalling: readable, no secret returns in this client's API docs) within
-- JUMP_FALL_YD of its top, or is on the route past its foot (JUMP_PAST_YD along, JUMP_PAST_NEAR_YD off it) and away
-- from the top; walking off from the top (JUMP_LEAVE_YD, having been within JUMP_AT_YD of it): the route again.
N.JUMP_AT_YD, N.JUMP_LEAVE_YD, N.JUMP_FALL_YD = 6, 12, 10
N.JUMP_PAST_YD, N.JUMP_PAST_NEAR_YD = 3, 2.5
local function JumpKind(k)
  local R = ns.Router
  return k ~= nil and R and (k == R.KIND_DROP or k == R.KIND_JUMP)
end
-- (only a jump the directions call out: a small drop, under Router.JUMP_CALLOUT_YD, is part of the walk, no step said
-- and nothing to hold at. 1.4.7, Kooki3z's walk down Durotar's zeppelin tower: the world grid's way down its spiral
-- stepped from turn to turn by small drops; held at the first one's top, the route stayed there the whole way down,
-- "Stairs down in 6 yd" never counting, the arrow aiming past the drop's foot as he circled round it)
function N.HeldJump(pts, kinds, i)
  local R = ns.Router
  if not (JumpKind(kinds[i]) and not JumpKind(kinds[i - 1])) then return false end
  return not (R.JumpCalledOut and kinds[i] == R.KIND_DROP) or R.JumpCalledOut(pts, kinds, i)
end
local function Falling()
  if not IsFalling then return false end
  local ok, v = pcall(IsFalling)
  return ok and not (ns.IsSecret and ns.IsSecret(v)) and v == true
end
-- The next jump on route r not passed yet (its index in r.fullFirst), within `upTo` yards along; nil where none. A jump
-- the player falls at or comes down past is marked passed (r.jumpsPassed); `leave`: true when they walked off from it.
function N.JumpHold(r, px, py, upTo)
  local full = r.fullFirst
  if not (full and r.cum) then return nil end
  local pts, kinds, cum = full.pts, full.kinds, r.cum
  r.jumpsPassed = r.jumpsPassed or {}
  for i = r.followIdx or 1, #pts / 2 - 1 do
    if upTo and cum[i] > upTo then return nil end
    if N.HeldJump(pts, kinds, i) and not r.jumpsPassed[i] then
      local tx, ty = pts[2 * i - 1], pts[2 * i]
      local d = math.sqrt((px - tx) ^ 2 + (py - ty) ^ 2)
      -- (its foot: the end of the jump's pieces)
      local f = i
      while JumpKind(kinds[f + 1]) do f = f + 1 end
      if d <= N.JUMP_FALL_YD and Falling() then
        r.jumpsPassed[i], r.atJump = true, nil
      else
        -- (on the lower section, past the foot, and away from the top)
        local past = false
        for k = f + 1, #pts / 2 - 1 do
          if cum[k] > cum[f + 1] + N.JUMP_PAST_YD + 20 then break end
          local ax, ay, bx, by = pts[2 * k - 1], pts[2 * k], pts[2 * k + 1], pts[2 * k + 2]
          local vx, vy = bx - ax, by - ay
          local L2 = vx * vx + vy * vy
          local t = L2 > 0 and math.max(0, math.min(1, ((px - ax) * vx + (py - ay) * vy) / L2)) or 0
          local along = cum[k] + (cum[k + 1] - cum[k]) * t
          local off = math.sqrt((ax + vx * t - px) ^ 2 + (ay + vy * t - py) ^ 2)
          if off <= N.JUMP_PAST_NEAR_YD and along >= cum[f + 1] + N.JUMP_PAST_YD and d > N.JUMP_PAST_YD then
            past = true
            break
          end
        end
        if past then
          r.jumpsPassed[i], r.atJump = true, nil
        else
          if d <= N.JUMP_AT_YD then r.atJump = i end
          return i, r.atJump == i and d > N.JUMP_LEAVE_YD
        end
      end
    end
  end
  return nil
end

-- How far off the route at its piece `i` (`t` of the way along) the player may be and still follow it: OFF_ROUTE_YD,
-- scaled to the grid's cell size there (Turns.ScaleOnPart, item 144: a capital's 3 yd cells, 11 yd; Undercity's and
-- the caves' 2 yd, 7 yd)
function N.OffRouteYd(r, i, t)
  local T = ns.Turns
  local k = T and T.ScaleOnPart and r and r.fullFirst and T.ScaleOnPart(r.fullFirst, r.cum, i, t) or 1
  return (N.leashBaseYd or OFF_ROUTE_YD) * k
end
N.OFF_ROUTE_YD = OFF_ROUTE_YD

-- The route leash (API 26, 1.4.4: a companion addon's say in how easily straying off the route works it out again;
-- RouteApi.lua's SetOffRouteTolerance and SetRerouteHold, docs/api.md). Nothing saved: forgotten on /reload, or when
-- its owner lets go. Never moves the character or touches the stops.
-- 1. The yards off before an automatic recalculation: OFF_ROUTE_YD in place of 30 while an owner has set it, from
--    LEASH_MIN_YD to LEASH_MAX_YD; several owners: the most lenient. Still scaled per stretch (N.OffRouteYd).
N.LEASH_MIN_YD, N.LEASH_MAX_YD = 10, 150
N.leashYards = {} -- [owner] = yards
N.leashBaseYd = nil -- (the one in use: nil for OFF_ROUTE_YD)
function N.SetLeashYards(owner, yd)
  if owner == nil then return nil, "invalid" end
  if yd == nil then
    N.leashYards[owner] = nil
  else
    yd = tonumber(yd)
    if not yd or yd ~= yd then return nil, "invalid" end
    N.leashYards[owner] = math.max(N.LEASH_MIN_YD, math.min(N.LEASH_MAX_YD, yd))
  end
  local best
  for _, v in pairs(N.leashYards) do
    if not best or v > best then best = v end
  end
  N.leashBaseYd = best
  return N.leashYards[owner] or N.leashBaseYd or OFF_ROUTE_YD -- (owner's, clamped; let go: the one in use)
end

-- Where the player at (px, py) is against route `r`'s walk from them (r.fullFirst), measured as Follow does (the
-- pieces on the player's floor only) but nothing trimmed or noted: { yards (off it), tolerance (N.OffRouteYd there),
-- offRoute, piece, t (of the way along it), along (yards along the walk there), length (the walk's), x, y (the nearest
-- point), level }. Nil when there's no walk first (a flight, a ride) or none of it on the player's floor.
function N.OffRouteAt(r, px, py)
  local full = r and r.fullFirst
  local cum = r and r.cum
  if not (full and full.pts and #full.pts >= 4 and cum and px and py) then return nil end
  local pts = full.pts
  local floors = full.fz or full.zs
  local tz = floors and N.RouteFloorFollowed(full.cont, px, py)
  if floors and not tz and N.Swimming() then tz = N.SwimmingZ(full.cont, px, py) end
  local best, bi, bt
  for i = r.followIdx or 1, #pts / 2 - 1 do
    local ax, ay, bx, by = pts[2 * i - 1], pts[2 * i], pts[2 * i + 1], pts[2 * i + 2]
    local away = tz and floors[i] and floors[i + 1]
      and (tz < math.min(floors[i], floors[i + 1]) - N.SAME_FLOOR_Z or tz > math.max(floors[i], floors[i + 1]) + N.SAME_FLOOR_Z)
    if not away and cum[i] and cum[i + 1] then
      local vx, vy = bx - ax, by - ay
      local L2 = vx * vx + vy * vy
      local t = 0
      if L2 > 0 then t = math.max(0, math.min(1, ((px - ax) * vx + (py - ay) * vy) / L2)) end
      local d2 = (ax + vx * t - px) ^ 2 + (ay + vy * t - py) ^ 2
      if not best or d2 < best then best, bi, bt = d2, i, t end
    end
  end
  if not best then return nil end
  local ax, ay, bx, by = pts[2 * bi - 1], pts[2 * bi], pts[2 * bi + 1], pts[2 * bi + 2]
  local yards, tol = math.sqrt(best), N.OffRouteYd(r, bi, bt)
  return { yards = yards, tolerance = tol, offRoute = yards > tol, piece = bi, t = bt,
    along = cum[bi] + (cum[bi + 1] - cum[bi]) * bt, length = cum[#pts / 2] or 0,
    x = ax + (bx - ax) * bt, y = ay + (by - ay) * bt, level = full.cont }
end

-- 2. Holding an automatic recalculation off the route: an owner's fn(info) asked before the whole trip is worked out
--    again because the player left it (never for a way back on ahead, Rejoin, which goes on as ever; nor for stops set
--    by the player or an addon, arriving, another continent or instance, or a route dropped: those all bump `version`
--    or drop the route, and are routed as ever). fn returns "hold" (or true), a reason and the seconds to hold (default
--    HOLD_DEFAULT_SECONDS, at most HOLD_MAX_SECONDS); asked again once that runs out. A stray is held HOLD_TOTAL_SECONDS
--    in all, then worked out again whatever's said, till the player's back on the route. An error is an "allow" (pcall).
--    fn may be "combat": held while the player is in combat.
N.HOLD_DEFAULT_SECONDS, N.HOLD_MAX_SECONDS, N.HOLD_TOTAL_SECONDS = 10, 60, 180
N.rerouteHolds = {} -- [owner] = fn or "combat"
N.leashStray = nil -- (this stray's holds: { version, since, untilT, owner, reason, spent })
function N.SetRerouteHold(owner, fn)
  if owner == nil then return false, "invalid" end
  if fn ~= nil and type(fn) ~= "function" and fn ~= "combat" then return false, "invalid" end
  N.rerouteHolds[owner] = fn
  local s = N.leashStray
  if s and s.owner == owner and fn == nil then s.untilT, s.owner, s.reason = nil, nil, nil end -- (its hold let go)
  if not next(N.rerouteHolds) then N.leashStray = nil end
  return fn ~= nil
end
-- Back on the route (Follow kept it), or another trip: the next stray starts its holds afresh.
function N.LeashBack() N.leashStray, N.leashFresh = nil, nil end
-- Whether the whole trip's recalculation for the player off route `old` at (px, py) waits: an owner holds it (above).
-- Only for this trip's route (`old`: the one shown, or kept while a finished search asked for it again), not one dropped
-- afresh (N.Invalidate's `fresh`).
function N.RerouteHeld(old, px, py, cont, now)
  if not next(N.rerouteHolds) or N.leashAsking then return false end
  if not (old and old.version == version and old.fullFirst and px) then return false end
  if N.leashFresh then
    N.leashFresh, N.leashStray = nil, nil
    return false
  end
  now = now or GetTime()
  local s = N.leashStray
  if s and s.version ~= version then s = nil end
  if s and s.spent then return false end -- (held as long as a stray may be: worked out again)
  if s and s.untilT and now < s.untilT then return true end
  if not s then
    s = { version = version, since = now }
    N.leashStray = s
  end
  if now - s.since >= N.HOLD_TOTAL_SECONDS then
    s.spent, s.untilT, s.owner, s.reason = true, nil, nil, nil
    N.stats = N.stats or {}
    N.stats.leashSpent = (N.stats.leashSpent or 0) + 1
    if ns.Debug and ns.Debug.Log then pcall(ns.Debug.Log, "reroute hold ran out", { seconds = N.HOLD_TOTAL_SECONDS }) end
    return false
  end
  local at = N.OffRouteAt(old, px, py)
  local combat = InCombatLockdown and InCombatLockdown() and true or false
  local d = N.dest
  local info = { reason = "offroute", yards = at and at.yards, tolerance = at and at.tolerance, level = cont,
    x = px, y = py, combat = combat, heldSeconds = now - s.since, maxSeconds = N.HOLD_TOTAL_SECONDS - (now - s.since),
    stops = #N.stops, stop = d and { x = d.x, y = d.y, level = d.cont, name = d.name } or nil }
  local owner, reason, secs
  N.leashAsking = true -- (an owner's fn asking for the route again doesn't ask it again)
  for o, fn in pairs(N.rerouteHolds) do
    local ok, verdict, why, n
    if fn == "combat" then
      ok, verdict, why = true, combat and "hold" or nil, "combat"
    else
      ok, verdict, why, n = pcall(fn, info)
    end
    if ok and (verdict == "hold" or verdict == true) then
      owner, reason, secs = o, why, n
      break
    end
  end
  N.leashAsking = nil
  if owner == nil then
    s.untilT, s.owner, s.reason = nil, nil, nil
    return false
  end
  secs = tonumber(secs)
  if not secs or secs ~= secs then secs = N.HOLD_DEFAULT_SECONDS end
  secs = math.max(1, math.min(N.HOLD_MAX_SECONDS, secs))
  s.untilT = math.min(now + secs, s.since + N.HOLD_TOTAL_SECONDS)
  s.owner, s.reason = owner, type(reason) == "string" and reason or nil
  N.stats = N.stats or {}
  N.stats.leashHolds = (N.stats.leashHolds or 0) + 1
  if ns.Debug and ns.Debug.Log then
    pcall(ns.Debug.Log, "reroute held", { owner = tostring(owner), reason = s.reason, seconds = secs,
      off = at and math.floor(at.yards + 0.5) or nil })
  end
  return true
end
-- The hold on now, for the API: { owner, reason, secondsLeft, heldSeconds } or nil.
function N.RerouteHold(now)
  local s = N.leashStray
  now = now or GetTime()
  if not (s and s.version == version and s.untilT and now < s.untilT) then return nil end
  return { owner = s.owner, reason = s.reason, secondsLeft = s.untilT - now, heldSeconds = now - s.since }
end

-- Committed to the way (1.4.3, Kooki3z 2026-11-28: "for routing to prevent route flipping mid accent/decent, can we
-- assume when routing in buildings with floors the route cant change without evidence to do so? im thinking the hall
-- of thanes problem that cob web tunnel is 2 ways up or down"). Walking up Ironforge's cobwebbed switchback to the
-- Hall of Thanes, a sample where its upper turn lies over its lower one gave the floor followed as the lower turn's,
-- and the route worked out again from there went back down and round (the way the player had come up). Where floors
-- stack along the route by the player (its own turns over each other, the grids' floors over floors, a stair or
-- ramp: N.StackedHere), the way followed is kept: every recalculation starts on its floor at the player's spot
-- (N.StartFloor, N.CommitFloorAt), the route's following measures the player against that floor only (Follow), and
-- a recalculated route that leaves it (back the other way, or from another floor) isn't taken (Apply, N.HoldWay),
-- however much cheaper. Until there's evidence the player left it (N.CommitEvidence): the floor told by an NPC's
-- window, the height band (NPCs standing still nearby) or the place's name ruling its floor out, a fall or a lift with
-- the floor followed elsewhere; more than FLOOR_COMMIT_OFF_YD off its track on its floor; back along it
-- FLOOR_COMMIT_BACK_YD for FLOOR_COMMIT_SETTLE_SECONDS; the stops changed (its version). Then routed again as ever.
-- Only recalculations: a fresh route (a stop set) is worked out as before. The floor-side of the rejoin work (a stray
-- joined again ahead on the walk, not the whole trip again): the way is kept, and the player rejoins it on its floor.
-- Off for 1.4.3 (Kooki3z 2026-11-28, Orgrimmar: walking up the ramp by the Hall of Legends to the Rogue Trainer the
-- committed way kept the floor under the ramp, his height lost and the route not worked out again; "lets drop it").
-- The code stays for a rework; test_floor_commit_143.py switches it on for its own runs.
N.FLOOR_COMMIT = false -- (true: committed to the way where floors stack)
N.FLOOR_COMMIT_WINDOW_YD = 40 -- the route this far behind and ahead of the player looked at for floors that stack
N.FLOOR_COMMIT_AHEAD_YD = 40 -- followed on a committed stretch: the next this many yards of the way only
N.FLOOR_COMMIT_OFF_YD = 12 -- "well away": further than this across from the way's track (on its floor): left it
N.FLOOR_COMMIT_BACK_YD = 15 -- back along the way this far ...
N.FLOOR_COMMIT_SETTLE_SECONDS = 1.5 -- ... or a floor ruled out this long: evidence
N.FLOOR_COMMIT_PROBE_YD = 12 -- a recalculated route's first yards checked against the way (N.SameWay)
N.FLOOR_COMMIT_STEP_YD = 3 -- (the route's own turns over turns looked for at points this far apart)
N.FLOOR_COMMIT_LOOK_YD = 4 -- (the grids' floors at the player looked at again after moving this far)
-- (the floor followed this far off the way's: set back to it, N.NoteWay; nearer, it's the better height, N.StartFloor)
N.FLOOR_COMMIT_RESYNC, N.FLOOR_COMMIT_RESYNC_Z = false, 20
local Follow
N.FC = {} -- (the commit's state and helpers: a field, the main chunk's 200 locals all taken)
-- N.FC.commit: { full = the route's first part, route, cum, version, z, x, y, consumed, best, at, evSince, evWhy }
N.commitLog = {} -- (the tests: why each commit ended, the last few)
function N.FC.Note(what)
  local log = N.commitLog
  log[#log + 1] = what
  if #log > 20 then table.remove(log, 1) end
  local D = ns.Debug
  if D and D.Log then pcall(D.Log, "floor commit", { what = what }) end
end
function N.DropCommit(why)
  if N.FC.commit then
    N.FC.commit = nil
    N.FC.Note(why or "dropped")
  end
end
function N.Commit() return N.FC.commit end -- (the tests, /agps route)
-- The commit, while it's still for the route shown (the stops the same; none shown: the one kept): else dropped, nil.
-- (a flight, a ride, a route taken in its place that didn't go its way: N.HoldWay's)
function N.FC.Live()
  local cm = N.FC.commit
  if not cm then return nil end
  local r = N.route or kept
  if cm.version ~= version or (r and r.fullFirst ~= cm.full) then
    N.DropCommit(cm.version ~= version and "stops changed" or "replaced")
    return nil
  end
  return cm
end
-- The height of route part `full` at its piece i, t of the way along: its floors' (fz, a building's or a capital's; zs,
-- a dungeon's or the world grid's), or nil.
function N.FC.WayZ(full, i, t)
  local f = full.fz or full.zs
  local a, b = f and f[i], f and f[i + 1]
  if not (a and b) then return a or b end
  return a + (b - a) * t
end
-- The route's own turns over or under each other: { [piece] = true } for its pieces with a point over or under another
-- piece's (R.TRACK_OVER_YD across, R.TRACK_OVER_ALONG along, R.LAYER_Z in height; as Router.TurnsOver, by piece).
-- Kept with the part (worked out once).
-- In a background job it pauses as its slice runs out (and a route worked out in one has it worked out there, Assemble:
-- not in the frame the route is taken up in, 1.4.12's 18 ms slice at the end of a 21 km walk's trip check).
-- First the pieces that could: their boxes (B/2 wider) sharing an OVER_CELL_YD cell with another piece's, far enough
-- along and apart enough in height (N.FC.MayOver); only those are looked at every FLOOR_COMMIT_STEP_YD. 1.4.12: a
-- 21 km walk's first trim after each recalculation looked at all of its 7000 points, an 84 ms frame on a slow PC.
N.OVER_PREPASS = true
N.OVER_IN_JOB = true
N.OVER_CELL_YD = 24
-- { [piece] = true } for the pieces of `full` with a height whose box (B/2 wider) shares a cell with another such
-- piece's that could be ALONG on and LZ apart in height: the only pieces OverPieces can mark.
function N.FC.MayOver(full, cum, B, ALONG, LZ)
  local f = full.fz or full.zs
  local pts, C, h = full.pts, N.OVER_CELL_YD, B / 2
  local cells, may = {}, {}
  local lo, hi = {}, {}
  local pause = N.InJob() and ns.Router.SliceOver
  for i = 1, #pts / 2 - 1 do
    if pause and i % 8 == 0 and pause() then coroutine.yield() end
    local a, b = f and f[i], f and f[i + 1]
    if a or b then
      lo[i], hi[i] = math.min(a or b, b or a), math.max(a or b, b or a)
      local ax, ay, bx, by = pts[2 * i - 1], pts[2 * i], pts[2 * i + 1], pts[2 * i + 2]
      for cx = math.floor((math.min(ax, bx) - h) / C), math.floor((math.max(ax, bx) + h) / C) do
        for cy = math.floor((math.min(ay, by) - h) / C), math.floor((math.max(ay, by) + h) / C) do
          local k = cx * 65536 + cy
          local c = cells[k]
          if not c then
            cells[k] = { i }
          else
            for _, q in ipairs(c) do
              if not (may[i] and may[q]) and cum[i + 1] - cum[q] >= ALONG
                  and (hi[i] - lo[q] >= LZ or hi[q] - lo[i] >= LZ) then
                may[i], may[q] = true, true
              end
            end
            c[#c + 1] = i
          end
        end
      end
    end
  end
  return may
end
function N.FC.OverPieces(full, cum)
  if full.overPieces then return full.overPieces end
  local R = ns.Router
  local B, ALONG, LZ = R.TRACK_OVER_YD or 6, R.TRACK_OVER_ALONG or 20, R.LAYER_Z or 5
  local pts, cells, out = full.pts, {}, {}
  local n = #pts / 2
  local may = N.OVER_PREPASS and N.FC.MayOver(full, cum, B, ALONG, LZ)
  local pause = N.InJob() and R.SliceOver
  for i = 1, n - 1 do
    if pause and pause() then coroutine.yield() end
    if not may or may[i] then -- (else no piece it could lie over or under)
      local ax, ay, bx, by = pts[2 * i - 1], pts[2 * i], pts[2 * i + 1], pts[2 * i + 2]
      local len = cum[i + 1] - cum[i]
      local steps = math.max(1, math.ceil(len / N.FLOOR_COMMIT_STEP_YD))
      for s = 0, steps - 1 do
        local t = s / steps
        local z = N.FC.WayZ(full, i, t)
        if z then
          local x, y, al = ax + (bx - ax) * t, ay + (by - ay) * t, cum[i] + len * t
          local cx, cy = math.floor(x / B), math.floor(y / B)
          for ix = cx - 1, cx + 1 do
            for iy = cy - 1, cy + 1 do
              for _, q in ipairs(cells[ix * 65536 + iy] or {}) do
                if al - q[4] >= ALONG and math.abs(z - q[3]) >= LZ and (x - q[1]) ^ 2 + (y - q[2]) ^ 2 <= B * B then
                  out[i], out[q[5]] = true, true
                end
              end
            end
          end
          local k = cx * 65536 + cy
          local c = cells[k]
          if not c then
            c = {}
            cells[k] = c
          end
          c[#c + 1] = { x, y, z, al, i }
        end
      end
    end
  end
  full.overPieces = out
  return out
end
-- Whether the route's stretch by the player (its piece i, `along` yards on) is one where floors stack: its own turns
-- over or under each other, a climb or a descent on a building's or a capital's floors (a stair, a ramp: LAYER_Z or
-- more within FLOOR_COMMIT_WINDOW_YD), a building's or a layered cave's floors (Router.OnFloors), or the grids' floors
-- over floors at the player (a city's, a building's, the world grid's: MapExtras.FloorsAt). Only on a route with its
-- floors' heights (fz, zs).
function N.StackedHere(r, i, along, px, py)
  local full, cum = r.fullFirst, r.cum
  if not (full and cum and (full.fz or full.zs)) then return false end
  local W = N.FLOOR_COMMIT_WINDOW_YD
  local over = N.FC.OverPieces(full, cum)
  local lo, hi
  local n = #full.pts / 2
  local a = i
  while a > 1 and cum[a] > along - W do a = a - 1 end
  for k = a, n - 1 do
    if cum[k] > along + W then break end
    if over[k] then return true end
    -- (a climb only on a building's or a capital's floors, fz: out on the land the world grid's heights, zs, climb hills)
    local z = full.fz and full.fz[k]
    if z then
      lo, hi = math.min(lo or z, z), math.max(hi or z, z)
      if hi - lo >= (ns.Router.LAYER_Z or 5) then return true end
    end
  end
  -- (the floors at the player: looked at again only after moving FLOOR_COMMIT_LOOK_YD)
  local look = full.stackLook
  if look and (px - look.x) ^ 2 + (py - look.y) ^ 2 < N.FLOOR_COMMIT_LOOK_YD ^ 2 then return look.on end
  local R, MX = ns.Router, ns.MapExtras
  local on = (R.OnFloors and R.OnFloors(full.cont, px, py)) or false
  if not on and MX and MX.FloorsAt then
    local looks = MX.floorLooks -- (the map's own looks counted: its frame budget's, not these)
    local ok, fl = pcall(MX.FloorsAt, full.cont, px, py)
    MX.floorLooks = looks
    on = ok and fl and #fl >= 2 or false
  end
  full.stackLook = { x = px, y = py, on = on }
  return on
end
-- The evidence the player left the committed way's floor `cm.z` at (px, py) on `level`, `tz` the floor followed: why,
-- else nil. At once: an NPC's window told the floor (Nav.AnchorFloor), or a fall or a lift with the floor followed off
-- the way's. Held FLOOR_COMMIT_SETTLE_SECONDS: the height band (HeightBand: NPCs standing still nearby) or the place's
-- name (a city level's rooms, GPSFrame.ZoneTextBand) ruling the way's floor out. The floor followed alone (the trackers'
-- guess by the grid's surfaces and the roads near) is no evidence: where floors stack one sample over the other turn
-- takes it there.
function N.CommitEvidence(cm, level, px, py, tz)
  local LZ = ns.Router.LAYER_Z or 5
  local away = tz and math.abs(tz - cm.z) > LZ
  if away and N.TrackAnchored(level) then return "npc" end
  if away and N.FellSince(cm.at) then return "fall" end
  if away and N.AtLift(level, px, py) then return "lift" end
  local why
  local HB = ns.HeightBand
  local band = HB and HB.Here and HB.Here(level, px, py)
  if band and not HB.InBand(band, cm.z) then why = "height band" end
  local l = ns.CityLevels and ns.CityLevels[level]
  if not why and l and not l.instance and ns.GPS and ns.GPS.ZoneTextBand and GetMinimapZoneText then
    local lo, hi = ns.GPS.ZoneTextBand(Geo.Base(level), px, py, GetMinimapZoneText(), l.wmo)
    if lo and (cm.z < lo - 1 or cm.z > hi + 1) then why = "place name" end
  end
  local now = GetTime()
  if not why then
    cm.evSince, cm.evWhy = nil, nil
    return nil
  end
  if cm.evWhy ~= why then cm.evSince, cm.evWhy = now, why end
  if now - cm.evSince >= N.FLOOR_COMMIT_SETTLE_SECONDS then return why end
  return nil
end
-- The committed way's floor at (px, py) on `level`, while committed (the player within FLOOR_COMMIT_OFF_YD of where
-- they last were on it, its stops the same): N.StartFloor's, so a recalculation starts on it.
function N.CommitFloorAt(level, px, py)
  local cm = N.FLOOR_COMMIT and N.FC.Live()
  if not (cm and cm.z and cm.full.cont == level and px) then return nil end
  if (px - cm.x) ^ 2 + (py - cm.y) ^ 2 > N.FLOOR_COMMIT_OFF_YD ^ 2 then return nil end
  return cm.z
end
-- Where (x, y, z) is along the committed way, within FLOOR_COMMIT_OFF_YD across on its floor (SAME_FLOOR_Z and
-- LAYER_Z) between `from` and `to` yards along: its yards along, else nil.
function N.FC.AlongWay(cm, x, y, z, from, to)
  local full, cum = cm.full, cm.cum
  local pts = full.pts
  local best, bal
  for i = 1, #pts / 2 - 1 do
    if cum[i + 1] >= from and cum[i] <= to then
      local ax, ay, bx, by = pts[2 * i - 1], pts[2 * i], pts[2 * i + 1], pts[2 * i + 2]
      local vx, vy = bx - ax, by - ay
      local L2 = vx * vx + vy * vy
      local t = L2 > 0 and math.max(0, math.min(1, ((x - ax) * vx + (y - ay) * vy) / L2)) or 0
      local wz = N.FC.WayZ(full, i, t)
      if not (z and wz) or math.abs(z - wz) <= (ns.Router.LAYER_Z or 5) then
        local d2 = (ax + vx * t - x) ^ 2 + (ay + vy * t - y) ^ 2
        if d2 <= N.FLOOR_COMMIT_OFF_YD ^ 2 and (not best or d2 < best) then
          best, bal = d2, cum[i] + (cum[i + 1] - cum[i]) * t
        end
      end
    end
  end
  return bal
end
-- Whether route `new` goes the committed way from the player: its first FLOOR_COMMIT_PROBE_YD on the way's track, on
-- its floor, not back behind the player along it (a route arriving within them: yes). Its heights unknown: no.
function N.SameWay(cm, new)
  local full = new and new.fullFirst
  if not (full and full.pts and #full.pts >= 4) then return new ~= nil and (new.length or 0) < 3 end
  local pts = full.pts
  local n = #pts / 2
  if not (full.fz or full.zs) then return false end
  local z0 = N.FC.WayZ(full, 1, 0)
  if z0 and math.abs(z0 - cm.z) > (ns.Router.LAYER_Z or 5) then return false end
  local at = cm.consumed or 0
  local acc, prev = 0, nil
  for i = 1, n - 1 do
    local ax, ay, bx, by = pts[2 * i - 1], pts[2 * i], pts[2 * i + 1], pts[2 * i + 2]
    local len = math.sqrt((bx - ax) ^ 2 + (by - ay) ^ 2)
    local steps = math.max(1, math.ceil(len / N.FLOOR_COMMIT_STEP_YD))
    for s = 1, steps do
      local t = s / steps
      acc = acc + len / steps
      local al = N.FC.AlongWay(cm, ax + (bx - ax) * t, ay + (by - ay) * t, N.FC.WayZ(full, i, t),
        at - N.FLOOR_COMMIT_BACK_YD, at + N.FLOOR_COMMIT_AHEAD_YD + N.FLOOR_COMMIT_PROBE_YD)
      if not al then return false end
      if al < at - N.FLOOR_COMMIT_STEP_YD then return false end -- (back the way the player came)
      prev = al
      if acc >= N.FLOOR_COMMIT_PROBE_YD then return true end
    end
  end
  return prev ~= nil or acc < 3
end
-- Keep route `old` (or the route committed to) over the recalculated `new`? While committed to its way with no
-- evidence the player left it (Follow checks it) and `new` doesn't go the same way (N.SameWay). A provisional way (a
-- search still running: its straight line) isn't held. `new` going the same way takes the commit over.
function N.HoldWay(old, new, px, py)
  local cm = N.FC.commit
  if not (N.FLOOR_COMMIT and cm and new) then return nil end
  if cm.version ~= version or new.version ~= version then
    N.DropCommit("stops changed")
    return nil
  end
  if new.fullFirst == cm.full then return nil end -- (the same way, put together again)
  if not (old and old.fullFirst == cm.full) then old = cm.route end
  local hold = old and old ~= new and not old.pending and old.fullFirst == cm.full
  if hold and (not Follow(old, px, py) or N.FC.commit ~= cm) then return nil end -- (left it: Follow dropped the commit)
  if N.SameWay(cm, new) then
    -- (the same way, worked out again: followed on it from here, its yards along its own)
    cm.full, cm.route, cm.cum, cm.consumed, cm.best = new.fullFirst, new, new.cum, nil, nil
    return nil
  end
  if not hold then
    -- (the way committed to only a stand-in still worked out, or gone: the new route, routed as ever)
    N.DropCommit("replaced")
    return nil
  end
  N.FC.Note("held")
  return old
end

-- The route's own height where the player was matched last (route `r` followed to its piece `i`, `r.consumed` yards
-- on), where its turns lie over or under each other (N.FC.OverPieces): { over = those pieces, z, at = the yards on,
-- lz = how far off in height another turn is }. Nil where none stack, nothing was followed yet, or the player fell
-- since (the turn under them may be theirs now).
N.FOLLOW_TURN_YD = 10 -- (the route's next yards from the match are always theirs: another turn is TRACK_OVER_ALONG on)
function N.WayBand(r, i)
  local full, cum, c = r.fullFirst, r.cum, r.consumed
  if not (full and cum and c and i and cum[i + 1]) then return nil end
  if N.FellSince(r.followAt) then return nil end
  local over = N.FC.OverPieces(full, cum)
  if not next(over) then return nil end
  local len = cum[i + 1] - cum[i]
  local z = N.FC.WayZ(full, i, len > 0 and math.max(0, math.min(1, (c - cum[i]) / len)) or 0)
  if not z then return nil end
  return { over = over, z = z, at = c, lz = ns.Router.LAYER_Z or 5 }
end
function Follow(r, px, py, ahead)
  local full = r.fullFirst
  if not full then return false end
  local pts, kinds, cum = full.pts, full.kinds, r.cum
  local best, bi, bt
  local upTo = ahead and (r.consumed or 0) + ahead
  -- (a jump ahead not taken yet: the route held at its top; walked off from it, the route again)
  local hold, leave = N.JumpHold(r, px, py, (r.consumed or 0) + N.TRIM_AHEAD_YD)
  if leave then
    r.atJump = nil
    return false
  end
  -- (in a building, the player's floor followed (N.TrackCityZ): not a stretch of the route on another floor, over or
  -- under them; Brill's inn, 2026-10-06: under a trainer upstairs, the route was trimmed to its last yards up there.
  -- Down in Undercity by the route's own heights, `zs`: a walkway over the ring)
  local fz = full.fz
  local floors = fz or full.zs
  local tz = floors and N.RouteFloorFollowed(full.cont, px, py)
  -- (swimming: the water's top, the world grid's floor followed; a deck over the water isn't where the player is, and
  -- the route along it overhead was followed from under it, "Make a U-turn onto the road": item 123, Booty Bay)
  if floors and not tz and N.Swimming() then tz = N.SwimmingZ(full.cont, px, py) end
  -- (committed to this way where floors stack, N.HoldWay: measured against its floor, not the floor followed, the next
  -- FLOOR_COMMIT_AHEAD_YD of it and a little behind; the evidence the player left it drops the commit)
  local followedZ = tz
  local cm = floors and N.FLOOR_COMMIT and N.FC.commit or nil
  if cm and not (cm.full == full and cm.version == version) then cm = nil end
  if cm then
    local why = N.CommitEvidence(cm, full.cont, px, py, tz)
    if why then
      N.DropCommit(why)
      cm = nil
    end
  end
  local from, cmUpTo = r.followIdx, nil
  if cm then
    tz = cm.z
    if cm.consumed then
      cmUpTo = cm.consumed + N.FLOOR_COMMIT_AHEAD_YD
      local back = cm.consumed - N.FLOOR_COMMIT_BACK_YD - N.FLOOR_COMMIT_OFF_YD
      while from > 1 and cum[from] > back do from = from - 1 end
    end
  end
  -- (no floor followed, where the route's own turns lie over or under each other (a zeppelin tower's spiral stairs, a
  -- switchback): the player is on the turn they were matched on last, not one over or under it. Its height there, the
  -- way's own (N.WayBand); a stacked piece more than LAYER_Z off it, past FOLLOW_TURN_YD on, isn't theirs. 1.4.7,
  -- Kooki3z's walk down Durotar's zeppelin tower: matched by x/y alone, a step by the turn under him took the follow a
  -- whole turn on, "arrive in 138 yd" from the top. A fall lets it go: the lower turn may be theirs then)
  local band = floors and not tz and N.WayBand(r, from)
  for i = from, #pts / 2 - 1 do
    if upTo and cum[i] > upTo then break end -- (trimming only: the stretch just ahead)
    if cmUpTo and cum[i] > cmUpTo then break end
    if hold and i > hold then break end -- (nothing past a jump not taken: the foot is near across, not along)
    local ax, ay, bx, by = pts[2 * i - 1], pts[2 * i], pts[2 * i + 1], pts[2 * i + 2]
    if hold and i == hold then bx, by = ax, ay end -- (on the jump: at its top)
    local off = tz and floors[i] and floors[i + 1]
      and (tz < math.min(floors[i], floors[i + 1]) - N.SAME_FLOOR_Z or tz > math.max(floors[i], floors[i + 1]) + N.SAME_FLOOR_Z)
    if not off and band and band.over[i] and cum[i] > band.at + N.FOLLOW_TURN_YD and floors[i] and floors[i + 1] then
      off = band.z < math.min(floors[i], floors[i + 1]) - band.lz or band.z > math.max(floors[i], floors[i + 1]) + band.lz
    end
    if not off then
      local vx, vy = bx - ax, by - ay
      local L2 = vx * vx + vy * vy
      local t = 0
      if L2 > 0 then t = math.max(0, math.min(1, ((px - ax) * vx + (py - ay) * vy) / L2)) end
      local dx, dy = ax + vx * t - px, ay + vy * t - py
      local d2 = dx * dx + dy * dy
      if not best or d2 < best then best, bi, bt = d2, i, t end
    end
  end
  if not best then
    if cm then N.DropCommit("off its floor") end
    return false
  end
  local off = N.OffRouteYd(r, bi, bt)
  if cm then off = math.min(off, N.FLOOR_COMMIT_OFF_YD) end
  if best > off * off then
    if cm then N.DropCommit("away") end
    return false
  end
  -- (back along the committed way FLOOR_COMMIT_BACK_YD and more, for FLOOR_COMMIT_SETTLE_SECONDS: turned round)
  if cm and cm.best then
    local at = cum[bi] + (cum[bi + 1] - cum[bi]) * bt
    if at < cm.best - N.FLOOR_COMMIT_BACK_YD then
      local now = GetTime()
      cm.backSince = cm.backSince or now
      if now - cm.backSince >= N.FLOOR_COMMIT_SETTLE_SECONDS then
        N.DropCommit("back")
        return false
      end
    else
      cm.backSince = nil
    end
  end
  -- still walking to the road and off that walk: worked out again from here, joining the road
  -- where it's heading from where the player is now (a nearer point on it may be better)
  if best > N.JOIN_REPICK_YD * N.JOIN_REPICK_YD then
    local R = ns.Router
    local toRoad, road = true, false
    for i = 1, #kinds do
      if i <= bi and kinds[i] ~= R.KIND_OFFROAD then toRoad = false break end
      if i > bi and kinds[i] == R.KIND_ROAD then road = true break end
    end
    if toRoad and road then return false end
  end
  local ax, ay, bx, by = pts[2 * bi - 1], pts[2 * bi], pts[2 * bi + 1], pts[2 * bi + 2]
  local qx, qy = ax + (bx - ax) * bt, ay + (by - ay) * bt
  local consumed = cum[bi] + (cum[bi + 1] - cum[bi]) * bt
  local np, nk = { qx, qy }, {}
  for i = bi, #pts / 2 - 1 do
    np[#np + 1], np[#np + 2] = pts[2 * i + 1], pts[2 * i + 2]
    nk[#nk + 1] = kinds[i]
  end
  local nz -- (a dungeon's floors: the points' heights, trimmed alike)
  local zs = full.zs
  if zs and zs[bi] and zs[bi + 1] then
    nz = { zs[bi] + (zs[bi + 1] - zs[bi]) * bt }
    for i = bi, #pts / 2 - 1 do nz[#nz + 1] = zs[i + 1] end
  end
  local nf -- (and a building's floors, alike)
  if fz and fz[bi] and fz[bi + 1] then
    nf = { fz[bi] + (fz[bi + 1] - fz[bi]) * bt }
    for i = bi, #pts / 2 - 1 do nf[#nf + 1] = fz[i + 1] end
  end
  local trimmed = { cont = full.cont, pts = np, kinds = nk, stop = full.stop, zs = nz, fz = nf, leg = full.leg,
    sketch = full.sketch, unknown = full.unknown }
  N.trimmedOf[trimmed] = { full, bi - 1 } -- (its pieces after the first: the whole part's, N.HostileSpans)
  r.parts[1], r.pts, r.kinds = trimmed, np, nk
  r.followIdx, r.consumed = bi, consumed
  local b = r.base
  r.length = math.max(0, b.length - consumed)
  r.walkYards = math.max(0, b.walkYards - consumed)
  r.totalYards = math.max(0, b.totalYards - consumed)
  local swum = N.SwimYards(full, bi, bt) -- (the swims behind the player: N.TripSecs)
  r.swimYards = math.max(0, (b.swimYards or 0) - swum)
  r.totalSwim = math.max(0, (b.totalSwim or 0) - swum)
  if floors and N.FLOOR_COMMIT then N.NoteWay(r, cm, bi, bt, consumed, px, py, followedZ) end
  r.followAt = GetTime() -- (N.WayBand: a fall since)
  return true
end
-- Just past the route's edge (1.4.17, the same ask: "this happens often"): the reroutes Kooki3z's client kept
-- (ns.db.reroutes, 2026-12-18, Riverglades, mounted) were 155 "off the route" in 26 minutes, one every 4 s at the median,
-- half of them landing with him back within 30 yd of the route: a corner cut on a mount took him over OFF_ROUTE_YD for a
-- moment, and the leg was searched again each time. Off by no more than OFF_GRACE_SHARE of the tolerance there (N.OffRouteAt,
-- x and y alone: off by the floor or a jump is worked out again at once, as before), the route is kept OFF_GRACE_SECONDS
-- first; back within it meanwhile, nothing was worked out. Further off, or still off after that: as before. Looked at
-- again only once the player has moved TRIM_MOVED_YD (N.Route): no cost a frame.
N.OFF_GRACE_SHARE, N.OFF_GRACE_SECONDS = 1.5, 2.5
N.offGrace = nil -- { r = the route, at = GetTime() it began, x, y = where it was last looked at }
function N.OffGrace(r, px, py, now)
  if not (N.OFF_GRACE_SECONDS and N.OFF_GRACE_SECONDS > 0) then return false end
  local og = N.offGrace
  if og and og.r ~= r then og = nil end
  local at = N.OffRouteAt(r, px, py)
  if not (at and at.offRoute and at.yards <= at.tolerance * N.OFF_GRACE_SHARE) then
    N.offGrace = nil
    return false
  end
  if not og then
    og = { r = r, at = now }
    N.offGrace = og
  end
  og.x, og.y = px, py
  return now - og.at < N.OFF_GRACE_SECONDS
end
-- Steady while the route is worked out again (1.4.17, Kooki3z: "when recalculating a route, really need to minimize
-- dropping arrow direction and no longer showing the route line and going to a faded line while it recalculates this
-- happens often"). The last settled route shown (N.held.good, noted by N.Route) stays on the map, in the arrow and in
-- the directions, at full strength, while its stops' route is worked out again (N.route pending, or none yet with
-- N.warming: off it and a way back on or its leg searched again, a finished search's recalculation, a floor jump); the
-- directions say so in one small gray line (N.WorkingText). The new route is drawn in its place the frame it lands.
-- Only a route of these stops (its version): a stop reached or added is routed as ever, the stand-in unfaded and the
-- arrow at the stop meanwhile (Arrow.lua). Not held HOLD_FAR_YD off it, after HOLD_SECONDS, nor on another level. Off
-- it within that: drawn as it was, the arrow along its way ahead from the nearest point (Turns.Target). Looked at again
-- only once the player has moved TRIM_MOVED_YD: no cost a frame.
N.HOLD_SECONDS, N.HOLD_FAR_YD = 60, 150
N.held = {} -- { good = the route, trip, since = GetTime() the hold began, x, y = where it was last looked at, ok }
N.holding = nil -- (the route held now, N.Shown's: drawn and followed in N.route's place)
function N.NoteShown(r)
  if r and not r.pending and not r.flying then
    local h = N.held
    if h.good ~= r then h.good, h.ok = r, nil end
    h.trip, h.since, h.x = N.trip, nil, nil
  end
end
function N.Held(px, py, cont)
  local h, r = N.held, N.route
  local g = h.good
  if not (g and N.dest and px and py) or N.paused or g == r or h.trip ~= N.trip then return nil end
  if not ((r and r.pending) or (r == nil and N.warming)) then return nil end
  if g.version ~= version or g.flying or (cont and g.cont ~= N.PlayerLevel(cont)) then return nil end
  local now = GetTime()
  h.since = h.since or now
  if now - h.since >= N.HOLD_SECONDS then return nil end
  if not h.x or (px - h.x) ^ 2 + (py - h.y) ^ 2 >= N.TRIM_MOVED_YD ^ 2 then
    h.x, h.y = px, py
    local at = N.OffRouteAt(g, px, py)
    -- (looked at only, never followed: Follow would trim it and move its commit, and the stray's own Rejoin and
    -- KeepRejoin compare against it as it was)
    h.ok = at ~= nil and at.yards <= N.HOLD_FAR_YD
  end
  return h.ok and g or nil
end
-- The route to draw and follow: `r` (N.Route's), or the one held while it's worked out again (N.Held).
function N.Shown(r, px, py, cont)
  local h = N.Held(px or N.playerX, py or N.playerY, cont)
  N.holding = h
  return h or r
end
-- The route followed now without looking again: the one held (N.Shown's last), else N.route.
function N.ShownRoute()
  local h, r = N.holding, N.route
  if h and (h == r or (r and not r.pending)) then N.holding, h = nil, nil end -- (landed since: the new one)
  return h or r
end
-- The stand-in drawn faded (GPSFrame's G.RouteFaded): only a trip's first look, before any route of it was shown; a
-- recalculation's stand-in is drawn at full strength, and none while a route is held (N.Holding).
function N.StandInFaded()
  local h = N.held
  return N.StandIn() and not N.holding and (h.good == nil or h.trip ~= N.trip) or false
end
-- The stand-in in the directions and the arrow ("Working out the route...", no turns): not while a route is held.
function N.StandInShown()
  return N.StandIn() and not N.holding or false
end
-- After following route `r` at its piece bi (bt along, `consumed` yards on), the player at (px, py): the commit kept up
-- (`cm`: the way's floor here, how far along), dropped where floors no longer stack, or made where they start to: only
-- on the route shown (or kept) with its stops, and only where the match is the player's floor (`tz`, the floor followed,
-- on the piece matched; none followed: the match the only one near in x/y, no other floor of the route within
-- FLOOR_COMMIT_OFF_YD).
function N.NoteWay(r, cm, bi, bt, consumed, px, py, tz)
  local full = r.fullFirst
  local z = N.FC.WayZ(full, bi, bt)
  local now = GetTime()
  if cm then
    if not N.StackedHere(r, bi, consumed, px, py) then
      N.DropCommit("past the floors")
      return
    end
    cm.z, cm.x, cm.y, cm.at, cm.route, cm.cum = z or cm.z, px, py, now, r, r.cum
    cm.consumed = consumed
    cm.best = math.max(cm.best or consumed, consumed)
    -- (the floor followed set to the way's: a sample over another turn took it there, and from there the trackers'
    -- next guesses would follow that turn; the city grid's followed again from scratch, from it)
    if N.FLOOR_COMMIT_RESYNC and tz and z and math.abs(tz - z) > N.FLOOR_COMMIT_RESYNC_Z and N.SetTrackForTests then
      N.SetTrackForTests(full.cont, px, py, z)
      if ns.CityGrid then ns.CityGrid.track = nil end
    end
    return
  end
  if not z or version ~= r.version or not (r == N.route or r == kept) then return end
  if not N.StackedHere(r, bi, consumed, px, py) then return end
  local LZ = ns.Router.LAYER_Z or 5
  if tz then
    if math.abs(tz - z) > N.SAME_FLOOR_Z then return end
  else
    -- (no floor followed: only an unambiguous match)
    local pts = full.pts
    for i = 1, #pts / 2 - 1 do
      local ax, ay, bx, by = pts[2 * i - 1], pts[2 * i], pts[2 * i + 1], pts[2 * i + 2]
      local vx, vy = bx - ax, by - ay
      local L2 = vx * vx + vy * vy
      local t = L2 > 0 and math.max(0, math.min(1, ((px - ax) * vx + (py - ay) * vy) / L2)) or 0
      local wz = N.FC.WayZ(full, i, t)
      if wz and math.abs(wz - z) > LZ
          and (ax + vx * t - px) ^ 2 + (ay + vy * t - py) ^ 2 <= N.FLOOR_COMMIT_OFF_YD ^ 2 then return end
    end
  end
  N.FC.commit = { full = full, route = r, cum = r.cum, version = version, z = z, x = px, y = py, consumed = consumed,
    best = consumed, at = now }
  N.FC.Note("made")
end

-- On a flight: the route is the flight to where it lands, then on from there. Nothing is
-- recalculated until landing; the flight's line shrinks from the player to the landing and
-- its time counts down. Taxi.lua knows where the flight lands (the flight master picked).
local flyingRest -- { key, st, at }: the route on from the landing, worked out once per flight (again while provisional)
-- (the walk on from the landing still searched, or none yet: worked out again every FLYING_REST_EVERY s; once it was
-- for the whole flight, a straight line's guess kept, "Walk 33m" for a 10m walk)
N.FLYING_REST_EVERY = 2
-- (and while the landing's own ride check isn't in, Stretch's `rideOpen`: at most this many times a ride, so a check that
-- stays provisional doesn't make the route anew every FLYING_REST_EVERY the whole flight, 1.4.13's kept route)
N.FLYING_REST_OPEN_MAX = 10

local function MasterNamed(name, node)
  -- (by its node id first, when the flight map gave it: Taxi.lua's toNode)
  local byNode = node and Masters()[node]
  if byNode then return byNode, node end
  if not name then return nil end
  -- (the flight being flown names them as the game does, in its language: Taxi.lua's TaxiNodeName)
  local masters, byName = Masters()
  local node2 = byName[name]
  if node2 then return masters[node2], node2 end
end

-- The flight's seconds from boarding to landing: learned, or the flight network's estimate.
local function FlightSeconds(from, to, fromNode, toNode)
  local cdb = ns.CharDB and ns.CharDB()
  local took = from and to and cdb and cdb.flights and cdb.flights[from .. " > " .. to]
  if took then return N.RecordedFlightSecs(took) end
  local _, a = MasterNamed(from, fromNode)
  local _, b = MasterNamed(to, toNode)
  local fl = a and b and Flights()
  local row = fl and fl.trips[a] and fl.trips[a][b]
  return row and row[7] - N.FLIGHT_OVERHEAD
end

-- On a flight from `from` to `to` (names), at (px, py), landing at L: the yards left along its path
-- (through the flight masters it stops over, Flights()' trip), and that path from the player on
-- ({ x, y, ... }). Without the trip: the straight line to the landing.
function N.FlightLeft(from, to, px, py, L, fromNode, toNode)
  local _, a = MasterNamed(from, fromNode)
  local _, b = MasterNamed(to, toNode)
  local fl = a and b and Flights()
  local trip = fl and fl.trips[a] and fl.trips[a][b]
  local p = trip and trip.pts
  if not (p and #p >= 4) then
    return math.sqrt((L[2] - px) ^ 2 + (L[3] - py) ^ 2), { px, py, L[2], L[3] }
  end
  -- (the leg the player is on: the one nearest them)
  local bi, bx, by, bd
  for i = 1, #p - 3, 2 do
    local ax, ay, vx, vy = p[i], p[i + 1], p[i + 2] - p[i], p[i + 3] - p[i + 1]
    local L2 = vx * vx + vy * vy
    local t = L2 > 0 and math.max(0, math.min(1, ((px - ax) * vx + (py - ay) * vy) / L2)) or 0
    local qx, qy = ax + vx * t, ay + vy * t
    local d = (qx - px) ^ 2 + (qy - py) ^ 2
    if not bd or d < bd then bi, bx, by, bd = i, qx, qy, d end
  end
  local left = math.sqrt((bx - px) ^ 2 + (by - py) ^ 2) + math.sqrt((p[bi + 2] - bx) ^ 2 + (p[bi + 3] - by) ^ 2)
  local path = { px, py }
  for i = bi + 2, #p - 1, 2 do
    path[#path + 1], path[#path + 2] = p[i], p[i + 1]
    if i + 3 <= #p then left = left + math.sqrt((p[i + 2] - p[i]) ^ 2 + (p[i + 3] - p[i + 1]) ^ 2) end
  end
  return left, path
end

-- The ride's own leg, from the player along `path` to where it lands: a part of its own (`ride`: no inside/outside
-- places worked out for it, InsideFade).
function N.RideLeg(cont, path)
  local flight = { cont = cont, pts = path, kinds = {}, stop = 1, ride = true }
  for k = 1, #path / 2 - 1 do flight.kinds[k] = N.KIND_TRANSPORT end
  return flight
end
-- The route while riding (a flight, a zeppelin, a boat): its leg from the player to where it lands L ({ cont, x, y }),
-- `secs` left, drawn along `path` (on `cont`), as `row`; then on from there to the stop and the stops after it, as
-- usual (worked out once per ride: `key`). `info`: the route's `flying` ({ to, seconds, verb, when }).
local function RideOn(px, py, cont, walk, offroad, L, key, path, secs, row, info, landZ)
  local d = N.dest
  local now = GetTime()
  local fresh = not flyingRest or flyingRest.key ~= key
  local open = not fresh and flyingRest.st and flyingRest.st.rideOpen and not flyingRest.st.pending
    and (flyingRest.openRedos or 0) < N.FLYING_REST_OPEN_MAX
  if fresh or (not flyingRest.busy and (not flyingRest.st or flyingRest.st.pending or open)
      and now - flyingRest.at >= N.FLYING_REST_EVERY) then
    if open then flyingRest.openRedos = (flyingRest.openRedos or 0) + 1 end
    local fixed = { offroad = offroad }
    -- (the landing's roads not built yet, Undercity's down in the city: built in the background meanwhile, the flight
    -- alone shown; worked out in the frame they took 0.8 s on boarding a flight there, 2026-11-15)
    local R = ns.Router
    local warming = R and R.WarmUp and R.GraphReady and ((not R.GraphReady(L[1]) and R.WarmUp(L[1], L[2], L[3]))
      or (d and d.cont and not R.GraphReady(d.cont) and R.WarmUp(d.cont, d.x, d.y)))
    if fresh then flyingRest = { key = key, later = {}, at = now } else flyingRest.at = now end
    -- (the way on from the landing and the stops after it, worked out in the background, the flight alone shown
    -- meanwhile: worked out in the frame, a flight off the route's way was a 130 ms, 19 MB frame some seconds after
    -- boarding, its garbage collected over the frames after. Hotfix 1.4.9.2, Kooki3z 2026-12-08: stutters on a flight
    -- out of Orgrimmar to a place not on the route. With no background (the tests: Router.SYNC_WALKS, or no warm-up),
    -- at once as before)
    if not warming then
      local mine = flyingRest
      local function work()
        local rest = Stretch(L[1], L[2], L[3], d, walk, { offroad = offroad, fixed = fixed, landing = true }, landZ) or nil
        -- the stops after this one, as usual
        local laterSt = {}
        for i = 2, N.PlannedStops() do
          local a = N.stops[i - 1]
          laterSt[i] = Stretch(a.cont, a.x, a.y, N.stops[i], walk, { offroad = offroad, fixed = fixed }, N.StopZ(a))
            or false
        end
        return { rest, laterSt }
      end
      local function done(res)
        mine.busy = nil
        mine.at = GetTime()
        if type(res) == "table" then mine.st, mine.later = res[1], res[2] end
      end
      if R and R.Background and R.WARM and not R.SYNC_WALKS then
        mine.busy = true
        R.Background("flyingRest:" .. key, work, done, true, nil, function() mine.busy = nil end)
      else
        done(work())
      end
    end
  end
  -- (no way on from the landing worked out yet: the flight alone meanwhile, never the route as it was before boarding,
  -- its arrow pointing back along it)
  -- (1.4.13, Kooki3z's video 2026-12-15, a flight to Hammerfall with a 9.3k yd walk on: the route made anew at every
  -- look threw the map's kept lines away each redraw (the walk's far end never drawn zoomed out) and queued the new
  -- route's own background jobs each time, hundreds over a flight, the route on landing behind them all. Now the route
  -- is kept while the way on from where it lands is the same: only its ride leg, the line from the player and its
  -- seconds, made again)
  local nStops = N.PlannedStops()
  local kr = flyingRest.route
  if kr and kr.version == version and kr.offroad == offroad and kr.cont == cont and flyingRest.routeSt == flyingRest.st
      and flyingRest.routeLater == flyingRest.later and flyingRest.routeStops == nStops then
    local flight = N.RideLeg(cont, path)
    kr.parts[1], kr.pts, kr.kinds = flight, flight.pts, flight.kinds -- (kr.parts: its first stretch's parts too)
    kr.legs[1] = { ride = row, from = 1 }
    local restRide = flyingRest.routeRestRide
    kr.stretches[1].ride = secs + restRide
    kr.rideSeconds, kr.extraSeconds, kr.totalRide = secs + restRide, secs + restRide, secs + flyingRest.routeRide
    info.seconds = secs
    kr.flying = info
    return kr
  end
  local rest = flyingRest.st or { parts = {}, legs = {}, walk = 0, ride = 0 }
  local flight = N.RideLeg(cont, path)
  local parts = { flight }
  for _, p in ipairs(rest.parts) do
    p.stop = 1
    parts[#parts + 1] = p
  end
  local legs = { { ride = row, from = 1 } }
  for _, leg in ipairs(rest.legs) do legs[#legs + 1] = leg end
  local first = { parts = parts, legs = legs, first = 0, walk = rest.walk, ride = secs + rest.ride, road = rest.road,
    inside = rest.inside }
  local stretches = { first }
  local yards, ride = rest.walk, secs + rest.ride
  for i = 2, nStops do
    local st = flyingRest.later[i]
    stretches[i] = st
    if st then
      for _, p in ipairs(st.parts) do
        p.stop = i
        parts[#parts + 1] = p
      end
      yards, ride = yards + st.walk, ride + st.ride
    end
  end
  info.seconds = secs
  local r = {
    pts = flight.pts, kinds = flight.kinds, road = rest.road, length = 0,
    walkYards = rest.walk, rideSeconds = secs + rest.ride, extraSeconds = secs + rest.ride,
    totalYards = yards, totalRide = ride, parts = parts, legs = legs, stretches = stretches,
    flying = info, version = version, offroad = offroad, cont = cont,
  }
  SetSwim(r)
  flyingRest.route, flyingRest.routeSt, flyingRest.routeLater, flyingRest.routeStops = r, flyingRest.st, flyingRest.later,
    nStops
  flyingRest.routeRestRide, flyingRest.routeRide = rest.ride, ride - secs
  return r
end

-- The seconds left in the air on flight `f` (Taxi.Current's) landing at `land` (MasterNamed's), from (px, py): the
-- planned flight time counting down, at least the distance left along the flight's path at flight speed; and that
-- path from the player on.
function N.FlightSecsLeft(px, py, land, f)
  local left, path = N.FlightLeft(f.from, f.to, px, py, land, f.fromNode, f.toNode)
  local secs = left / (N.FLIGHT_SPEED * N.FlightSpeedFactor())
  local total = FlightSeconds(f.from, f.to, f.fromNode, f.toNode)
  if total then secs = math.max(secs, total - (GetTime() - f.start)) end
  return secs, path
end

function N.FlyingRoute(px, py, cont, walk, offroad, f)
  local land = MasterNamed(f.to, f.toNode)
  -- (a city's level counts as its continent: the bat out of Undercity flies through the city and its
  -- sewers on Undercity's map, and the route went back to the flight master there, a video 2026-10-02)
  cont = Geo.Base(cont)
  -- (landing on a city's level, Undercity's flight master down in the city: flown over its continent; reported
  -- 2026-11-15, a flight to Undercity off the route's way kept the route, its arrow pointing back along it)
  if not land or Geo.Base(land[1]) ~= cont then return nil end
  -- time left in the air: the planned flight time counting down, at least the distance left
  -- along the flight's path at flight speed (N.FlightLeft: through its stops on the way; a
  -- straight line to the landing held a flight with stops up, reported 2026-10-01)
  local secs, path = N.FlightSecsLeft(px, py, land, f)
  -- (the way on from where it lands, from the flight master's floor, N.FlightMasterZ: Thunder Bluff's Tal is up on the
  -- bluff, and searched from no height the walk on began on the ground under him; Kooki3z 2026-11-30, landing there)
  local landZ = N.FlightMasterZ(land)
  local row = { cont, px, py, land[1], land[2], land[3], secs, "flight", f.from or "?", f.to, "flight master", flying = true,
    z2 = landZ }
  return RideOn(px, py, cont, walk, offroad, land, version .. ":" .. f.to .. ":" .. tostring(offroad), path, secs, row,
    { to = f.to, kind = "flight" }, landZ)
end

-- Request Stop on a flight (Taxi.RequestStop, 1.4.4): the flight master it lands at instead, the next one on its way
-- from where the player is: along the flight's stops (`f.hops`, the game's flight map's; else the flight network's
-- trip, Flights()), the end of the leg nearest the player. Its node id and name, or nil when it can't be told.
function N.FlightNextStop(f, px, py, cont)
  if not (f and px) then return nil end
  local hops = f.hops
  if not (type(hops) == "table" and #hops >= 2) then
    local _, a = MasterNamed(f.from, f.fromNode)
    local _, b = MasterNamed(f.to, f.toNode)
    local fl = a and b and Flights()
    local trip = fl and fl.trips[a] and fl.trips[a][b]
    hops = trip and trip.hops
  end
  if not (hops and #hops >= 2) then return nil end
  local m = Masters()
  local base = cont and Geo.Base(cont)
  local bi, bd
  for i = 1, #hops - 1 do
    local A, B = m[hops[i]], m[hops[i + 1]]
    if not (A and B) or (base and (Geo.Base(A[1]) ~= base or Geo.Base(B[1]) ~= base)) then return nil end
    local vx, vy = B[2] - A[2], B[3] - A[3]
    local L2 = vx * vx + vy * vy
    local t = L2 > 0 and math.max(0, math.min(1, ((px - A[2]) * vx + (py - A[3]) * vy) / L2)) or 0
    local d = (A[2] + vx * t - px) ^ 2 + (A[3] + vy * t - py) ^ 2
    if not bd or d < bd then bi, bd = i, d end
  end
  local node = hops[bi + 1]
  return node, m[node][4]
end

-- Request Stop asked (Taxi's flight `early` "asked"): the flight master it lands at worked out from here and told
-- Taxi (T.LandEarly), the flight as it is then. Nothing else is worked out: a route's way on from that flight master is
-- the flight's own (N.FlyingRoute, once), and the route worked out again on landing as after any flight.
function N.SettleEarlyStop(f, px, py, cont)
  local T = ns.Taxi
  if not (f and f.early == "asked" and px and T and T.LandEarly) then return f end
  local ok, node, name = pcall(N.FlightNextStop, f, px, py, cont)
  if not ok then node, name = nil, nil end
  T.LandEarly(node, name)
  return T.Current() or f
end

-- On a flight with no route followed (cleared, paused, or none set; 1.4.4, Kooki3z: "when canceling or pausing route
-- on a flight, still show the rest of the flight duration, destination, and ETA with blue flight arrow until player
-- lands"): the flight's own { kind = "flight", to (its landing's name; nil after a Request Stop where it can't be told:
-- "Flying to the next stop"), seconds (left in the air, as a route's flight counts them: N.FlightSecsLeft; nil when
-- unknown) }, or nil when not on a flight or its landing isn't known (a quest's flight). Nothing is worked out again
-- for it.
function N.FlightInfo(px, py, cont)
  local f = ns.Taxi and ns.Taxi.Current and ns.Taxi.Current()
  if not f then return nil end
  f = N.SettleEarlyStop(f, px, py, cont)
  if not f.to then
    if f.early == "unknown" then return { kind = "flight" } end
    return nil
  end
  local land = MasterNamed(f.to, f.toNode)
  local secs
  if land and px and cont and Geo.Base(land[1]) == Geo.Base(cont) then
    secs = N.FlightSecsLeft(px, py, land, f)
  else -- (not flown over the continent the player's on, or not in the data: the planned time alone)
    local total = FlightSeconds(f.from, f.to, f.fromNode, f.toNode)
    secs = total and f.start and math.max(0, total - (GetTime() - f.start)) or nil
  end
  return { kind = "flight", to = f.to, seconds = secs }
end

-- The clock time `seconds` from now, as the game's clock shows it (24-hour or not, its own option): "Lands at 14:32".
function N.ClockIn(seconds)
  local at = (time and time() or 0) + math.floor((seconds or 0) + 0.5)
  local mil = GetCVarBool and GetCVarBool("timeMgrUseMilitaryTime")
  if mil == nil and GetCVar then mil = GetCVar("timeMgrUseMilitaryTime") == "1" end
  if mil then return date("%H:%M", at) end
  local h, m = tonumber(date("%H", at)), date("%M", at)
  -- (the game's own AM and PM, in its language)
  local am, pm = rawget(_G, "TIMEMANAGER_AM") or "AM", rawget(_G, "TIMEMANAGER_PM") or "PM"
  return string.format("%d:%s %s", (h + 11) % 12 + 1, m, h < 12 and am or pm)
end

-- The arrow window's lines for a flight with no route followed (N.FlightInfo): where it lands, when, at what time,
-- and "Routing is paused" (paused) under them.
function N.FlightLines(fi)
  local lines = { "|cffffd100" .. N.RidingText("flight", fi.to) .. "|r", N.RidingWhen("flight", fi.seconds) }
  lines[3] = fi.seconds and Format(L["|cffffffffLands at %s|r"], N.ClockIn(fi.seconds)) or ""
  lines[4] = N.paused and (N.PausedHead() or "") or ""
  return lines
end

-- The directions' head line for a flight with no route followed (N.FlightInfo), else nil: as a route's flight's.
function N.FlightHead(px, py, cont)
  local fi = N.FlightInfo(px, py, cont)
  if not fi then return nil end
  local head = "|cffffd100" .. N.RidingText("flight", fi.to) .. "|r  " .. N.RidingWhen("flight", fi.seconds)
  if fi.seconds then head = head .. "   " .. Format(L["|cffffffffLands at %s|r"], N.ClockIn(fi.seconds)) end
  return head
end

-- What the player is riding, for the directions (`kind`: the route's `flying.kind`): "Flying to %s", and when it lands
N.RIDING_TO = { flight = L["Flying to %s"], boat = L["Riding the boat to %s"], zeppelin = L["Riding the zeppelin to %s"],
  tram = L["Riding the Deeprun Tram to %s"] }
N.RIDING_WHEN = { flight = L["lands in %s"], boat = L["arrives in %s"], zeppelin = L["arrives in %s"], tram = L["arrives in %s"] }
function N.RidingText(kind, to)
  if to == nil and (kind == nil or kind == "flight") then return L["Flying to the next stop"] end
  return Format(N.RIDING_TO[kind] or N.RIDING_TO.flight, tostring(to))
end
function N.RidingWhen(kind, seconds)
  -- (a flight landing early at a flight master that can't be told: its time unknown, not a wrong one)
  if seconds == nil and (kind == nil or kind == "flight") then return L["landing time unknown"] end
  return Format(N.RIDING_WHEN[kind] or N.RIDING_WHEN.flight, N.FormatTime(seconds))
end

-- On a zeppelin or a boat (Taxi.CurrentRide, asked 2026-10-02: as on a flight): the ride to its other dock, the time
-- left by its timetable ("arrives in"), then on from the dock; the route isn't worked out again until off it. Across
-- continents (the zeppelin to Durotar) the line to the dock isn't drawn: the dock is on the other map.
function N.RidingRoute(px, py, cont, walk, offroad, ride)
  local dock = ride.dock
  if not (dock and dock[1]) then return nil end
  cont = Geo.Base(cont)
  local here = dock[1] == cont
  local path = here and { px, py, dock[2], dock[3] } or { dock[2], dock[3], dock[2], dock[3] }
  local secs = math.max(0, ride.left or 0)
  local row = { here and cont or dock[1], here and px or dock[2], here and py or dock[3], dock[1], dock[2], dock[3], secs,
    ride.kind, ride.from or "?", ride.to, ride.kind, flying = true }
  return RideOn(px, py, here and cont or dock[1], walk, offroad, dock,
    version .. ":ride:" .. tostring(ride.to) .. ":" .. tostring(offroad), path, secs, row,
    { to = ride.to, kind = ride.kind == "boat" and "boat" or "zeppelin" })
end

-- In the Deeprun Tram (asked 2026-11-15, a player's report: inside it the route was worked out again from the tram's
-- own map, where the only way out is a teleport: "Teleport: Ironforge, walk to the flight master, fly to Stormwind"):
-- followed as a flight is. Its map is a level of its own (Data/Transit.lua's 20369, base 369: N.PlayerLevel gives the
-- level, so the old `cont == N.TRAM_MAP` never matched). The ride to its other end (the end away from where the player
-- was last seen outside it, N.lastOutside; else the one nearer the stop), "arrives in" from Data/Transports.lua's time,
-- then on from there; nothing worked out again until out of it.
N.TRAM_ENTRY_SECONDS = 180 -- (seen outside this long before: the end walked in from)
N.TRAM_OUT_SECONDS = 30 -- (in it this long before: just come out at a way in, on its floor)
function N.InTram(level)
  local l = ns.CityLevels and ns.CityLevels[level]
  return level == N.TRAM_MAP or (l ~= nil and l.base == N.TRAM_MAP)
end
function N.TramRoute(px, py, offroad)
  local row
  for _, t in ipairs(ns.Transports or {}) do
    if t[8] == "tram" then row = t break end
  end
  local d = N.dest
  if not (row and d) then return nil end
  local now = GetTime()
  local ride = N.tramRide
  if not ride then
    local o, toEnd = N.lastOutside, nil
    if o and now - o.at < N.TRAM_ENTRY_SECONDS then
      local a = (o.x - row[2]) ^ 2 + (o.y - row[3]) ^ 2
      local b = (o.x - row[5]) ^ 2 + (o.y - row[6]) ^ 2
      toEnd = a < b and 2 or 1
    else -- (after a /reload in it: the end nearer the stop)
      local a = (d.x - row[2]) ^ 2 + (d.y - row[3]) ^ 2
      local b = (d.x - row[5]) ^ 2 + (d.y - row[6]) ^ 2
      toEnd = a <= b and 1 or 2
    end
    ride = { to = toEnd, at = now }
    N.tramRide = ride
  end
  local e = ride.to
  local dock = e == 1 and { row[1], row[2], row[3] } or { row[4], row[5], row[6] }
  local name, from = row[e == 1 and 9 or 10], row[e == 1 and 10 or 9]
  local secs = math.max(0, (row[7] or 0) - (now - ride.at))
  local _, walk = N.Speeds()
  local trip = { dock[1], dock[2], dock[3], dock[1], dock[2], dock[3], secs, "tram", from, name, "tram", flying = true }
  return RideOn(px, py, dock[1], walk, offroad, dock, version .. ":tram:" .. e .. ":" .. tostring(offroad),
    { dock[2], dock[3], dock[2], dock[3] }, secs, trip, { to = name, kind = "tram" }, EndZ(row, e))
end

-- The stretches between stops are worked out a few per call (N.LATER_PER_CALL), the rest on
-- the next frames: a new route with many stops doesn't stall one frame. Until then the
-- route shows the ones done (and after Invalidate, the previous ones: later.done is reset,
-- the stretches themselves stay until replaced).
N.LATER_PER_CALL = 1

-- A stretch worked out while its searches were still running (`pending`: provisional, a line straight across meanwhile)
-- is done again once the Router has no work left: the searches it waited on are in by then. Nav.SearchDone redoes them
-- too, when the pump reports a search between fixed points; this doesn't hang on that (issue #1008: a stretch stored
-- provisional stayed so, the trip's total by how fast the slices ran: 2106 yd straight across where the searches, once
-- in, said no way). Asked from Status, never from the `later:` job (its own job is work). At most LATER_REDOS times a
-- stretch till the stretches are invalidated: one still provisional with nothing to wait on stays as it is. (On N:
-- Nav.lua's main chunk is at Lua 5.1's 200 locals)
N.LATER_REDOS = 3
function N.RedoProvisional()
  local R = ns.Router
  if not later.key or not later.done or (R and R.HasWork and R.HasWork()) then return false end
  local any = false
  for i = 2, N.PlannedStops() do
    local st = later[i]
    if later.done[i] and st and st.pending then
      later.redos = later.redos or {}
      if (later.redos[i] or 0) < N.LATER_REDOS then
        later.redos[i] = (later.redos[i] or 0) + 1
        later.done[i], any = nil, true
      end
    end
  end
  return any
end

local function LaterMissing()
  if not later.key then return false end
  for i = 2, N.PlannedStops() do
    if not later.done or not later.done[i] then return true end
  end
  return false
end

-- Teleports (hearthstone, Astral Recall, mage teleports) ready now, from (x, y), limited
-- to the names in `only` ({ [name] = true }).
local function TeleportsFrom(cont, x, y, only)
  local out = {}
  if not only or not ns.Teleports then return out end
  for _, row in ipairs(ns.Teleports.Available(cont, x, y)) do
    if only[row[8]] then out[#out + 1] = row end
  end
  return out
end

-- The teleport the fastest plan from (x, y) to stop d starts with, and the seconds it
-- saves over the plan without teleports; nil when none helps.
local function TeleportGain(cont, x, y, d, walk, tps)
  if not tps or not tps[1] then return nil end
  local legs, with = N.Plan(cont, x, y, walk, d, tps)
  for _, leg in ipairs(legs or {}) do
    if leg.ride and leg.ride.use then
      local _, without = N.Plan(cont, x, y, walk, d)
      return leg.ride[8], (without or math.huge) - with
    end
  end
end

-- Each teleport is used once per trip, on the stretch where it saves the most: from the
-- player to the next stop, or from one stop to the next (e.g. hearthing from the last
-- stop but one when the trip ends near home). The gains between stops are worked out once
-- per route (and when the teleports ready change); the player's stretch every
-- recalculation. Sets later.tp[i] (the teleport stretch i may use; the stretch is redone
-- when that changes) and returns the teleports for the player's stretch.
-- (only when it saves more than TELEPORT_MIN_YD of walking: a hearthstone's hour-long cooldown
-- isn't worth a few hundred yards)
N.TELEPORT_MIN_YD = 800
local function AssignTeleports(cont, px, py, d, walk)
  local T = ns.Teleports
  if not T or N.loop or N.corpse then return nil end
  local tps = T.Available(cont, px, py)
  local names = {}
  for _, row in ipairs(tps) do names[#names + 1] = row[8] end
  local sig = table.concat(names, "|")
  if later.tpSig ~= sig and not (N.degraded and later.gains) then -- (cut back to the first stop: kept)
    later.tpSig, later.gains = sig, {}
    for i = 2, sig ~= "" and N.PlannedStops() or 1 do
      local a = N.stops[i - 1]
      local name, gain = TeleportGain(a.cont, a.x, a.y, N.stops[i], walk, T.Available(a.cont, a.x, a.y))
      later.gains[i] = name and { name, gain } or false
    end
  end
  local best = {} -- [name] = { stretch, seconds saved }
  local n1, g1 = TeleportGain(cont, px, py, d, walk, tps)
  local minGain = N.TELEPORT_MIN_YD / walk
  if n1 and g1 > minGain then best[n1] = { 1, g1 } end
  for i = 2, N.PlannedStops() do
    local g = later.gains[i]
    if g and g[2] > minGain and (not best[g[1]] or g[2] > best[g[1]][2]) then best[g[1]] = { i, g[2] } end
  end
  later.tp = later.tp or {}
  for i = 2, N.PlannedStops() do
    local want
    for name, b in pairs(best) do
      if b[1] == i then want = name end
    end
    if later.tp[i] ~= want then
      later.tp[i] = want
      if later.done then later.done[i] = nil end
    end
  end
  local out = {}
  for _, row in ipairs(tps) do
    if best[row[8]] and best[row[8]][1] == 1 then out[#out + 1] = row end
  end
  return out
end

-- Work out up to `budget` stretches between stops still to do (in order).
local function FillLater(walk, offroad, budget)
  later.done = later.done or {}
  for i = 2, N.PlannedStops() do
    if budget <= 0 then break end
    if not later.done[i] then
      local a = N.stops[i - 1]
      local opts = { offroad = offroad, here = later.here } -- (the instance the player's in: N.OutsideInstances)
      opts.fixed = { offroad = offroad }
      if later.tp and later.tp[i] then opts.teleports = TeleportsFrom(a.cont, a.x, a.y, { [later.tp[i]] = true }) end
      later[i] = Stretch(a.cont, a.x, a.y, N.stops[i], walk, opts, N.StopZ(a)) or false
      later.done[i] = true
      budget = budget - 1
    end
  end
end

-- The route from the player's stretch (`first`, worked out at (px, py)) and the stretches
-- between stops worked out so far.
local function Assemble(first, px, py, cont, walk, offroad)
  local parts, stretches = {}, { first }
  for i = 2, N.PlannedStops() do stretches[i] = later[i] end
  -- each part knows which stop it leads to (drawn in that stop's marker color)
  for _, p in ipairs(first.parts) do
    p.stop = 1
    parts[#parts + 1] = p
  end
  local yards, ride = first.walk, first.ride
  for i = 2, N.PlannedStops() do
    local st = later[i]
    if st then
      for _, p in ipairs(st.parts) do
        p.stop = i
        parts[#parts + 1] = p
      end
      yards, ride = yards + st.walk, ride + st.ride
    end
  end
  local p1 = first.parts[1]
  local r = {
    pts = p1 and p1.pts or { px, py }, kinds = p1 and p1.kinds or {}, road = first.road,
    length = first.first, walkYards = first.walk, rideSeconds = first.ride,
    extraSeconds = first.ride + (first.walk - first.first) / walk,
    totalYards = yards, totalRide = ride, parts = parts, legs = first.legs, stretches = stretches,
  }
  -- for following: the first part (the walk from the player) and its running lengths
  r.version, r.offroad, r.cont, r.pending, r.firstStretch = version, offroad, cont, first.pending, first
  SetSwim(r)
  r.base = { length = r.length, walkYards = r.walkYards, totalYards = r.totalYards, swimYards = r.swimYards,
    totalSwim = r.totalSwim }
  r.followIdx, r.consumed = 1, 0
  if p1 and first.legs[1] and first.legs[1].walk then
    r.fullFirst = p1
    local cum, pts = { 0 }, p1.pts
    for i = 2, #pts / 2 do
      cum[i] = cum[i - 1] + math.sqrt((pts[2 * i - 1] - pts[2 * i - 3]) ^ 2 + (pts[2 * i] - pts[2 * i - 2]) ^ 2)
    end
    r.cum = cum
    -- (in a background job: its turns over or under each other worked out here, pausing as it goes, not when the
    -- route is first followed, in the job's end in a frame; N.FC.OverPieces)
    if N.OVER_IN_JOB and (p1.fz or p1.zs) and N.InJob() then N.FC.OverPieces(p1, cum) end
  end
  return r
end

-- Current route from (px, py) through every stop, recomputed every few seconds or after
-- moving a bit. route.parts = { { cont, pts, kinds }, ... } in each part's own continent
-- coordinates (drawing converts them via the world map); route.pts/kinds are the first
-- part (from the player). To the next stop: route.length = yards before any transport,
-- route.walkYards, route.rideSeconds; to the last stop: route.totalYards, route.totalRide.
-- The level the player routes on: an underground city's (the game says we're on its map)
-- or the continent. Checked every half second.
local levelAt, levelCache = -math.huge, nil

-- The underground city the player is down in right now (its level id), or nil; false when
-- the game doesn't say where the player is (loading).
function N.CityHere()
  local o = ns.Geo.override -- (the dev tools' simulated player: the level it was put on)
  if o then
    local l = o.level and ns.CityLevels and ns.CityLevels[o.level]
    return (l and not l.instance) and o.level or nil
  end
  local map = C_Map and C_Map.GetBestMapForUnit and C_Map.GetBestMapForUnit("player")
  if not map then return false end
  -- (on a flight the player is up in the air, never down in an underground city: flying over the Ruins of Lordaeron the
  -- subzone went from "Ruins of Lordaeron" to the city's name and back, the game's map stayed Undercity's, and the map
  -- flipped between the city's whole map and one floor of it with that floor's icons, item 143's video)
  if UnitOnTaxi and UnitOnTaxi("player") then return nil end
  for id, l in pairs(ns.CityLevels or {}) do
    if l.map == map then
      -- (the halls at the lifts' tops report the city's map too, but they're up top)
      local sub = GetSubZoneText and GetSubZoneText()
      local mini = GetMinimapZoneText and GetMinimapZoneText()
      -- (the zone text is the client's language, "Ruinen von Lordaeron": `upper`'s names are the English ones)
      local up = false
      for en in pairs(l.upper or {}) do
        if ns.IsPlaceNamed(en, sub) or ns.IsPlaceNamed(en, mini) then up = true break end
      end
      if not up then return id end
    end
  end
  return nil
end

-- Boss kills (a dungeon's boss route: a boss's stop is done when it dies, not when you get
-- there). Kept per character for the instance they're in: { level, at = time(), npcs = { [npc]
-- = true } }, started over in another instance or BOSS_KILL_HOURS after the last kill.
N.BOSS_KILL_HOURS = 3
N.BOSS_NEAR_YD = 40 -- this close to a boss's stop: "Defeat <boss>"

local function Kills()
  local cdb = ns.CharDB and ns.db and ns.CharDB()
  if not cdb then
    N.kills = N.kills or {}
    return N.kills
  end
  cdb.bossKills = cdb.bossKills or {}
  return cdb.bossKills
end

-- The instance level the player is in (GetInstanceInfo's map), or nil.
function N.CurrentInstance()
  if not GetInstanceInfo then return nil end
  local ok, _, kind, _, _, _, _, _, mapID = pcall(GetInstanceInfo)
  if not ok or (kind ~= "party" and kind ~= "raid") then return nil end
  return N.InstanceLevel(mapID)
end

-- A boss's key in the kills: its NPC entry, or its name (WoW Forever's own dungeons: no entry).
function N.BossKey(b) return (b[2] and b[2] ~= 0) and b[2] or b[1] end

-- The bosses of instance level `lvl` matching a kill: by NPC entry, DungeonEncounter id or
-- name. Returns how many were marked dead.
function N.BossKilled(lvl, npc, encounter, name)
  local info = lvl and ns.Instances and ns.Instances[lvl]
  if not info then return 0 end
  local k = Kills()
  local now = time and time() or 0
  if k.level ~= lvl or (k.at and now - k.at > N.BOSS_KILL_HOURS * 3600) then
    k.level, k.npcs = lvl, {}
  end
  k.at = now
  local n = 0
  for _, b in ipairs(info.bosses or {}) do
    local hit = (npc and b[2] == npc) or (name and b[1] == name)
    for _, e in ipairs(encounter and b.enc or {}) do
      if e == encounter then hit = true end
    end
    local key = N.BossKey(b)
    if hit and not k.npcs[key] then
      k.npcs[key] = true
      n = n + 1
    end
  end
  return n
end

-- A boss of instance level `lvl` (its key, N.BossKey) marked defeated or not by hand (right-click its icon on the
-- dungeon's map): the game may not tell addons who died (asked 2026-10-01: Rhahk'Zor dead, looted, still "Next").
function N.SetBossDead(lvl, key, dead)
  local k = Kills()
  local now = time and time() or 0
  if k.level ~= lvl or (k.at and now - k.at > N.BOSS_KILL_HOURS * 3600) then
    k.level, k.npcs = lvl, {}
  end
  k.at = now
  k.npcs[key] = dead and true or nil
end

-- Whether boss stop `d` ({ cont = its level, boss = its NPC entry }) is dead.
function N.BossDead(d)
  local k = Kills()
  if not (d.boss and k.level == d.cont and k.npcs) then return false end
  if k.at and (time and time() or 0) - k.at > N.BOSS_KILL_HOURS * 3600 then return false end
  return k.npcs[d.boss] == true
end

-- A creature's NPC entry from its GUID ("Creature-0-server-instance-zone-npc-spawn").
function N.NpcOf(guid)
  if type(guid) ~= "string" then return nil end
  local kind, npc = guid:match("^(%a+)%-%d+%-%d+%-%d+%-%d+%-(%d+)%-")
  if kind ~= "Creature" and kind ~= "Vehicle" then return nil end
  return tonumber(npc)
end

-- The level of an instance map (Data/Instances.lua: LEVEL_BASE + its MapID, base = the map),
-- or nil: in a dungeon, the game reports its map as the player's continent.
local instanceOf
function N.InstanceLevel(cont)
  if not instanceOf then
    instanceOf = {}
    for id, l in pairs(ns.CityLevels or {}) do
      if l.instance then instanceOf[l.base] = id end
    end
  end
  return cont and instanceOf[cont]
end

-- (the player put somewhere else: Geo.SetOverride; the level worked out again at once)
function N.ForgetLevel() levelAt = -math.huge end
function N.PlayerLevel(cont)
  if not ns.CityLevels or not cont then return cont end
  local inst = N.InstanceLevel(cont)
  if inst then return inst end
  local now = GetTime()
  if now - levelAt > 0.5 or now < levelAt then -- (or the clock went back: a cache from the future never expired)
    levelAt, levelCache = now, N.CityHere() or nil
  end
  if levelCache and (levelCache == cont or ns.CityLevels[levelCache].base == cont) then return levelCache end
  return cont
end

-- The level of a new stop at (x, y) on `cont`: the city's when the player is down in it and
-- the spot is on its floors, else the continent. (Its floors: a height there, not only open
-- cells: a trainer at a ledge's edge or in a booth is a yard from closed ones.)
function N.StopLevel(cont, x, y)
  local lvl = N.PlayerLevel(cont)
  if lvl == cont then return cont end
  local P = ns.Passability
  if (P and P.IsOpen and P.IsOpen(lvl, x, y)) or (N.CityHeight and N.CityHeight(lvl, x, y)) then return lvl end
  return cont
end

local Apply, Rejoin
-- The floor a route from the player at (px, py) on `cont` starts on: z (a height), else zs (the floors they may be on,
-- N.GridCandidates), else nothing (the walk's own guess). Compute's and Rejoin's (item 117b: a reroute off the route, and
-- the short way back onto a long walk, from the cell and the floor the player is on).
function N.StartFloor(cont, px, py)
  -- (committed to the way where floors stack: its floor at the player's spot, not the trackers' guess; 1.4.3, the third
  -- value true so the grids' legs take it over their own floor followed, N.CommitFloorAt)
  local cz = N.CommitFloorAt(cont, px, py)
  if cz then
    local fz = N.FollowedZ(cont)
    if fz and math.abs(fz - cz) <= N.FLOOR_COMMIT_RESYNC_Z then return fz, nil, true end
    return cz, nil, true
  end
  -- (indoors: item 45, a cave's stacked floors, looked up. Out on the land only the floor the status updates followed,
  -- N.GridStartZ: there its surface look-ups in the route's job held the sand-to-Uldum walk back from landing)
  local gridZ = N.Indoors and N.Indoors() and N.TrackGridZ(cont, px, py) or nil
  -- (swimming: the water's top the world grid followed, before the route's own heights by the player: under a deck the
  -- route ran along, the walk began up on it, item 123)
  -- (1.4.5: nothing followed yet, the water's surface there or by it, from the first route: under Darkcloud
  -- Pinnacle's rope bridge it started up on the bridge till the floor followed caught up)
  local swimZ = N.Swimming() and N.SwimmingZ(cont, px, py) or nil
  local z = N.PlayerZ() or N.TrackCityZ(cont, px, py) or swimZ
  if not z then
    -- (the route's own heights by the player, but not where they're overhead, over the world grid's floor followed
    -- where its surfaces stack: N.ROUTE_Z_OVER_GRID. Under it, the route's heights are kept: in Blackrock Mountain the
    -- grid's floor followed can be a span or a ledge far over the walk the route is on)
    local rz = N.TrackRouteZ(cont, px, py)
    local gz = rz and N.ROUTE_Z_OVER_GRID == false and N.GridStartZ(cont, px, py)
    if gz and rz - gz > N.TRACK_STEP then
      N.stats = N.stats or {}
      N.stats.routeZOverGrid = (N.stats.routeZOverGrid or 0) + 1
      rz = nil
    end
    z = rz or N.TrackRaisedZ(cont, px, py) or gridZ or N.GridStartZ(cont, px, py)
  end
  -- (item 106: no floor known, the world grid's candidates followed (N.TrackGridZ): the walk starts from each of them
  -- and keeps the cheapest, WorldGrid's Ends)
  local zs = not z and N.GridCandidates(cont, px, py) or nil
  return z, zs
end
-- The options of a walk from the player at (px, py) on `cont` (Compute's stretch to the next stop, and the way back onto
-- its walk, Rejoin: the same costs, the floor the player is on). `here`: the instance the player's in (N.OutsideInstances).
-- `startZ`: the floor to start on (a way back on from a stretch where floors stack: the committed way's, N.HoldWay).
function N.PlayerWalkOpts(cont, px, py, offroad, here, startZ)
  local z, zs, committed = N.StartFloor(cont, px, py)
  if startZ then z, zs, committed = startZ, nil, true end
  return { offroad = offroad, transient = true, fixed = { offroad = offroad }, indoors = N.Indoors(),
    swimming = N.Swimming(), here = here, capitalMap = N.InCapitalMap(), z = z, zs = zs, floorCommit = committed }
end
-- The jobs of a reroute off the route (N.Route): while one is queued, the pump's bigger slices (GPS.PumpBudget), so the
-- route from where the player went lands in a few frames, not the 1 ms a frame of a route being kept up.
local hurried
function N.Rerouting()
  local R = ns.Router
  for _, key in ipairs(hurried or {}) do
    if R.Queued and R.Queued(key) then return true end
  end
  hurried = nil
  return false
end
-- The route from (px, py) worked out: the stretch to the next stop and those after it (a few more
-- each call), assembled; nil when there's no way. `firstOnly`: the stretch to the next stop alone (a trip's first route,
-- nothing shown yet: 1.4.0, Kooki3z: "on a multi stop route, go ahead and work out and plot the closest stop's route
-- then continue working out the rest in the background"; the stretches after it come in from the later jobs, N.Route,
-- appended as each is done. From Brill with five stops round Lordaeron the first route took 25 times as long, the
-- stretch to stop 2 worked out with it before anything was drawn).
N.FIRST_STOP_FIRST = true -- (false: the whole first route at once, the order with it, as before 1.4.0: the tests' yardstick)
-- `inline`: a reroute off the route's, its walk from the player searched in this job (its bigger slices, N.Rerouting), not
-- queued at a frame's 1 ms with the stand-in shown till it lands (1.4.3).
local function Compute(px, py, cont, d, offroad, firstOnly, inline)
  local _, walk = N.Speeds()
  -- (the dungeon or raid the player's in: its insides routed, the others' left out, N.OutsideInstances)
  local here = N.IsInstanceLevel(cont) and cont or nil
  local key = version .. ":" .. tostring(offroad) .. ":" .. tostring(here)
  if later.key ~= key then later = { key = key, done = {}, here = here } end
  local tps = AssignTeleports(cont, px, py, d, walk)
  -- (the walk to this stop searched before the planner's other walks: Router.SetFocus)
  if ns.Router.SetFocus and d then ns.Router.SetFocus(d.cont, d.x, d.y) end
  if ns.Router.Breathe then ns.Router.Breathe(1, 1) end -- (in a background job: a pause between the parts)
  local t1 = ns.PerfStart and ns.PerfStart()
  N.noWayCliff = nil -- (set again by the stretches: no way but a cliff)
  N.noWayGrid = nil -- (and no way on the world grid's data)
  local o = N.PlayerWalkOpts(cont, px, py, offroad, here)
  o.teleports, o.inline = tps, inline or nil
  local first = Stretch(cont, px, py, d, walk, o)
  if t1 then ns.PerfEnd("route calculation: next stop", t1) end
  if not first then return nil end
  if ns.Router.Breathe then ns.Router.Breathe(1, 1) end
  -- (routing cut back to the first stop, N.degraded: the stretches after it kept as they are)
  if not N.degraded and not firstOnly then
    local t2 = ns.PerfStart and ns.PerfStart()
    FillLater(walk, offroad, N.LATER_PER_CALL)
    if t2 then ns.PerfEnd("route calculation: later stops", t2) end
  end
  return Assemble(first, px, py, cont, walk, offroad)
end

-- `new` (worked out at (px, py)) as the route; but `old`, when the player is still on it and `new`
-- is clearly longer (KeepOld), or off it and `new` still provisional (STRAY_HOLD_SECONDS).
N.STRAY_HOLD_SECONDS = 60
-- A route found in a background job, taken up in a slice of its own: its `done` follows it from the player (Follow,
-- Apply), ~4.5 ms on the slow client for a 21 km trip, in the same slice as the job's end; with less than TAKEUP_MS of
-- the slice left, the job ends it first and is taken up in the next (1.4.12 perf sweep: the job's last slice and the
-- take-up together were over 9 ms)
N.TAKEUP_MS = 5
function N.TakeUpLater(res)
  local Rt = ns.Router
  if res and Rt and Rt.PauseUnlessLeft then Rt.PauseUnlessLeft(N.TAKEUP_MS) end
  return res
end
function Apply(new, old, px, py, cont, offroad, now, trim)
  local _, walk = N.Speeds()
  -- (committed to the way where floors stack, no evidence the player left it: kept unless `new` goes the same way, its
  -- cost no matter; N.HoldWay)
  local held = new and N.HoldWay(old, new, px, py)
  if held then
    new = held
  elseif old and new and old ~= new and not old.flying and N.KeepOld(old, new, walk, now) and Follow(old, px, py) then
    old.keptSince = old.keptSince or now
    new = old
  elseif old and new and old ~= new and new.pending and not old.pending and not old.flying
      and ns.WorldGrid and ns.WorldGrid.On and ns.WorldGrid.On() and N.Walked()
      and now - (old.heldSince or now) < N.STRAY_HOLD_SECONDS then
    -- (off it, the trip worked out again still provisional: the route shown kept, its steps and the arrow back onto it,
    -- not the stand-in's "Working out the route..." (world routing's, N.StandIn) while its searches land; for
    -- STRAY_HOLD_SECONDS at most. 1.4.3)
    old.heldSince = old.heldSince or now
    new = old
  elseif new then
    new.keptSince, new.heldSince = nil, nil
    if trim then Follow(new, px, py) end -- (worked out a moment ago, in the background: from where the player is now)
  end
  -- (the route shown replaced by another: why, N.NoteRouteChange; only here, as a reroute lands)
  -- (a provisional stand-in between: the settled route before it against the one after, N.rerouteFrom)
  -- (a way back on applies with no `old`: the route shown till now, of the same trip)
  local was = old or N.route or kept
  if was and new and (was == new or was.version ~= new.version) then was = nil end
  if was and new then
    if new.pending then
      N.rerouteFrom = N.rerouteFrom or (not was.pending and was) or nil
    else
      local base = was.pending and N.rerouteFrom or was
      N.rerouteFrom = nil
      if base and not base.pending and base ~= new then pcall(N.NoteRouteChange, base, new, px, py, cont, walk) end
    end
  end
  N.lastApplyAt = GetTime and GetTime() or 0
  N.route, kept = new, new
  if new and not new.pending and new.version == version then landedAt = version end -- (N.Landing: the first full answer)
  N.warming = nil
  N.routeX, N.routeY, N.routeTime, N.routeOffroad, N.routeCont = px, py, now, offroad, cont
  N.trimX, N.trimY = px, py
  N.CheckRedRoute(px, py, cont, now)
  if new and N.CheckSpellJumps then N.CheckSpellJumps(new) end -- (each spell jump survivable, the faster way: spell jumping)
  return new
end

-- Off the route a little (1.4.3, Kooki3z: "reduce what is recalculated when a player doesnt follow the route exactly.
-- Simply going around a building on the other side than the route suggests can trigger a reroute of the entire route
-- to take 10s of seconds before directions come back"): the plan kept, worked out again in steps, each only when the
-- one before doesn't do (Rejoin, from N.Route's reroute off the route):
--  1. a short way from the player back onto the walk they were on, joining it ahead: REJOIN_AHEAD_SHARE times how far
--     off it they are past the nearest point ahead of how far along it they'd got (a slant in, 1.4.3), else
--     REJOIN_AHEAD_YD past it, then twice and four times as far, searched round the player within
--     REJOIN_NODES of the world grid's nodes. The walk's rest, its rides, teleports, later stops and their walks as
--     they were;
--  2. the walk they were on worked out again from them to its end (a flight master, a dock, the stop), the rest kept;
--  3. the whole trip (Compute), as before 1.4.3: off by more than LEG_REPLAN_OFF_YD, or the walk again longer by more
--     than LEG_REPLAN_GROW_YD than what was left of it (heading elsewhere: the plan's rides may be another way now).
-- 1 and 2 have a walk's own costs (N.PlayerWalkOpts, N.LegLimits: the roads or shortcuts slider, the guards and elites,
-- zones too high, swims and drops, as Compute's walk from the player). Never back the way the player came (Kooki3z:
-- "rejoin should follow road preference rules so a rejoin cant tell a player to backtrack"): a way back on that meets
-- the walk behind the nearest point ahead (round a building, back round its near end), or whose first REJOIN_PROBE_YD
-- turn back against the way the player is going toward where they left the walk, is skipped for a join further on;
-- none: 2. Returns the route and "rejoin" or "leg", else nil and "full".
N.REJOIN_FIRST = true -- (false: off the route, the whole trip worked out again, as before 1.4.3)
N.REJOIN_OFF_YD = 80 -- off the walk by up to this: joined again ahead (1)
N.REJOIN_MIN_YD = 1500 -- a walk this long left: joined again from up to REJOIN_MAX_OFF_YD off
N.REJOIN_MAX_OFF_YD = 250
N.REJOIN_AHEAD_YD = 20
-- (and at least this times how far off the walk the player is: the join ahead of them by more than they're beside it,
-- so the way back on merges at under 45 degrees, never a leg straight across to the walk and a turn onto it. Kooki3z,
-- 1.4.3, at Road tolerance +0: "the line often suggests a 90 degree angle to get back on the path ... I'd expect a more
-- diagonal 45 degree-ish leg to merge up ahead". 20 yd ahead from 40-60 yd off was a line at 65-70 degrees, and the
-- grid's search, its 8 ways from a cell, went straight across first, then the last 20 yd at 45. With the join this far
-- ahead its cheapest way is diagonal pieces and pieces along the walk only, never one straight across; on a road, its
-- cheaper yards, it merges onto the road on the way when that's cheaper, by the same search: the walk to the join plus
-- the walk on from it at their least, the join further on being as cheap or dearer)
N.REJOIN_AHEAD_SHARE = 1.25
N.REJOIN_TRIES = 3
N.REJOIN_NODES = 20000 -- (the world grid's nodes for a way back on: a small area round the player)
N.REJOIN_DETOUR, N.REJOIN_DETOUR_YD = 2.5, 25 -- a way back on longer than this times the line to its join, plus this: 2
N.REJOIN_LONG_SHARE = 1.5 -- the walk with it longer than this times what was left of it (plus REJOIN_DETOUR_YD): 2
N.REJOIN_BACK_YD, N.REJOIN_BACK_SLACK_YD = 3, 5 -- this near the walk more than the slack behind the nearest point: back
N.REJOIN_PROBE_YD, N.REJOIN_REVERSE_COS = 10, -0.5 -- its first yards turned more than 120 degrees from the way going
N.REJOIN_ROAD_YD = 60 -- (walking to a road this near ahead: joined on the road)
N.REJOIN_AWAY_COS = -0.9 -- (going within 25 degrees of straight away from the walk: none looked for, the walk again)
N.REJOIN_RETRY_YD = 10 -- (none found: not looked for again till the player has moved this far)
N.LEG_REPLAN_OFF_YD = 300 -- off the walk further than this: the whole trip again (3)
-- (the walk again longer than what was left of it when the player left it by more than LEG_REPLAN_GROW_YD, or
-- LEG_REPLAN_GROW of it when that's more: heading elsewhere, the whole trip again (3))
N.LEG_REPLAN_GROW, N.LEG_REPLAN_GROW_YD = 0.1, 200
-- The way the player is going: the last few spots they were seen at (N.Route), TRAIL_STEP_YD apart, TRAIL_N of them.
N.TRAIL_STEP_YD, N.TRAIL_N = 3, 5
function N.Trail(px, py, cont)
  local tr = N.trail
  if not tr or tr.cont ~= cont then
    tr = { cont = cont }
    N.trail = tr
  end
  local last = tr[#tr]
  local d2 = last and (px - last[1]) ^ 2 + (py - last[2]) ^ 2
  if last and d2 > N.TRACK_JUMP_YD ^ 2 then -- (a teleport, a hearth: from scratch)
    for k = #tr, 1, -1 do tr[k] = nil end
    last = nil
  end
  if not last or d2 >= N.TRAIL_STEP_YD ^ 2 then
    tr[#tr + 1] = { px, py }
    if #tr > N.TRAIL_N then table.remove(tr, 1) end
  end
end
-- Whether the player walked here (N.Trail has more than the spot itself): not a spot reached at a stroke.
function N.Walked()
  local tr = N.trail
  return tr ~= nil and #tr >= 2
end
-- The way the player is going at (px, py): a unit vector, nil when they haven't gone anywhere.
function N.Heading(px, py)
  local tr = N.trail
  local o = tr and tr[1]
  if not o then return nil end
  local dx, dy = px - o[1], py - o[2]
  local l = math.sqrt(dx * dx + dy * dy)
  if l < N.TRAIL_STEP_YD then return nil end
  return dx / l, dy / l
end
function N.NoteRejoin(why)
  N.stats = N.stats or {}
  local k = why == "rejoin" and "rejoins" or why == "leg" and "legReplans" or why == "held" and "heldReplans"
    or "fullReplans"
  N.stats[k] = (N.stats[k] or 0) + 1
  N.NoteRebuild(why == "rejoin" and "off the route: a way back on" or why == "leg" and "off the route: the leg again"
    or why == "held" and "off the route: held by a guide" or "off the route: the whole trip again")
end
-- The last few times the route was worked out again, and why (1.4.6, the Report a Problem panel's capture, Volunteers'
-- V.Capture: a wrong route's report says what made it): { t = GetTime(), why, cont, x, y, n = times in a row }, the
-- last REBUILDS_KEPT. The same reason again within a second: counted on the last one, not a line more.
N.REBUILDS_KEPT = 8
N.rebuilds = {}
function N.NoteRebuild(why)
  local list = N.rebuilds
  local now = GetTime and GetTime() or 0
  local last = list[#list]
  if last and last.why == why and now - last.t < 1 then
    last.n, last.t = (last.n or 1) + 1, now
    return
  end
  local ok, x, y, cont = pcall(Geo.PlayerWorld)
  list[#list + 1] = { t = now, why = why, cont = ok and cont or nil, x = ok and x or nil, y = ok and y or nil, n = 1 }
  while #list > N.REBUILDS_KEPT do table.remove(list, 1) end
end
-- Why each reroute happened (1.4.11, Kooki3z: "record WHY each reroute happens", to find what turns the route round
-- on the same floor, 292 of the 496 flips the volunteers saw): one line each time the route shown is replaced by
-- another (Apply), the way to a stop is done (a stop reached, N.ArrivalWhy), or a flight takes over: its kind, a
-- detail, the spot, zone, subzone, a timestamp and how the player was going (foot, mount, swim, taxi). Kinds:
--   off (off the route by `yd`), floor (another floor: `dz` yards between the route's height and the player's),
--   faster (a cheaper way found: `eta0` -> `eta1` seconds), search (a terrain search done), settings (an option, the
--   rides or the roads changed: `detail` says which and from where), stop (a stop reached), mode (a flight, a swim,
--   mounting), zone (another continent or level, or a jump: a teleport), other (worked out again, nothing else
--   telling: `eta0`, `eta1` still said).
-- Only when a reroute fires, never per frame. The last REROUTES_KEPT in the saved variables (ns.db.reroutes, added
-- beside the rest: nothing else read or reset), for Export Debug Log and the volunteers' flips (VolunteersFlips.lua).
N.REROUTES_KEPT = 200
N.REROUTE_JUMP_YD = 150 -- (moved further than this since the route was worked out: a teleport)
N.REROUTE_FLOOR_Z = 4 -- (the route's height and the player's this far apart where they are: another floor)
N.REROUTE_FASTER_S = 2 -- (the new way this many seconds cheaper: a faster way found)
function N.RerouteList()
  local db = ns.db
  if type(db) == "table" then
    if type(db.reroutes) ~= "table" then db.reroutes = {} end
    return db.reroutes
  end
  N.reroutesMem = N.reroutesMem or {}
  return N.reroutesMem
end
function N.RerouteMode()
  if UnitOnTaxi and UnitOnTaxi("player") then return "taxi" end
  local ok, swim = pcall(function() return IsSwimming and IsSwimming() end)
  if ok and swim and not (ns.IsSecret and ns.IsSecret(swim)) then return "swim" end
  if IsMounted and IsMounted() then return "mount" end
  return "foot"
end
function N.NoteReroute(kind, f)
  f = f or {}
  local list = N.RerouteList()
  local ok, x, y, cont = pcall(Geo.PlayerWorld)
  local e = { t = time and time() or 0, kind = kind, mode = N.RerouteMode(),
    cont = ok and cont or nil, x = ok and x and math.floor(x * 10 + 0.5) / 10 or nil,
    y = ok and y and math.floor(y * 10 + 0.5) / 10 or nil,
    zone = GetRealZoneText and GetRealZoneText() or nil, sub = GetSubZoneText and GetSubZoneText() or nil }
  if e.zone == "" then e.zone = nil end
  if e.sub == "" then e.sub = nil end
  for k, v in pairs(f) do
    if type(v) == "number" then v = math.floor(v * 10 + 0.5) / 10 end
    if type(v) == "string" then v = v:sub(1, 120) end
    e[k] = v
  end
  list[#list + 1] = e
  while #list > N.REROUTES_KEPT do table.remove(list, 1) end
  N.lastReroute = { at = GetTime and GetTime() or 0, kind = kind }
  if ns.Debug and ns.Debug.Log then ns.Debug.Log("reroute", e) end
  return e
end
-- A route's cost in seconds (the whole trip, rides at their own time), nil when not known.
function N.RouteCostSeconds(r, walk)
  if not (r and walk and walk > 0) then return nil end
  if not (r.totalYards or r.totalRide) then return nil end
  return (r.totalYards or 0) / walk + (r.totalRide or 0)
end
-- Route `r`'s height at (px, py) (its nearest point on any floor, by x and y alone), or nil.
function N.RouteZNear(r, px, py)
  local full = r and (r.fullFirst or (r.parts and r.parts[1]))
  local pts, fz = full and full.pts, full and (full.fz or full.zs)
  if not (pts and fz and px) then return nil end
  local best, bz
  for i = 1, math.min(#pts / 2, 400) do
    local z = fz[i]
    if type(z) == "number" then
      local d2 = (pts[2 * i - 1] - px) ^ 2 + (pts[2 * i] - py) ^ 2
      if not best or d2 < best then best, bz = d2, z end
    end
  end
  return bz
end
-- Whether `new` goes the same way as `old` from the player on: each of new's points within REROUTE_SAME_YD of its
-- walk's start (along it) lies within REROUTE_SAME_OFF_YD of old's walk (not N.SameWay: the floor commit's own). A recalculation that lands the same way isn't a reroute
-- the player sees: counted (N.quietRecalcs, said on the next line as `same`), not a line of its own.
N.REROUTE_SAME_YD, N.REROUTE_SAME_OFF_YD = 80, 6
function N.RerouteSameWay(old, new)
  local a, b = old and old.fullFirst, new and new.fullFirst
  local pa, pb = a and a.pts, b and b.pts
  if not (pa and pb and #pa >= 4 and #pb >= 4) or a.cont ~= b.cont then return false end
  local i0 = math.max(1, (old.followIdx or 1) - 1)
  local na = #pa / 2
  local function off(x, y)
    local best = math.huge
    for i = i0, na - 1 do
      local ax, ay, bx, by = pa[2 * i - 1], pa[2 * i], pa[2 * i + 1], pa[2 * i + 2]
      local vx, vy = bx - ax, by - ay
      local L2 = vx * vx + vy * vy
      local t = L2 > 0 and math.max(0, math.min(1, ((x - ax) * vx + (y - ay) * vy) / L2)) or 0
      local d2 = (ax + vx * t - x) ^ 2 + (ay + vy * t - y) ^ 2
      if d2 < best then best = d2 end
      if best <= 0.01 then break end
    end
    return math.sqrt(best)
  end
  local along = 0
  local j0 = math.max(1, (new.followIdx or 1))
  for j = j0, #pb / 2 do
    if j > j0 then along = along + math.sqrt((pb[2 * j - 1] - pb[2 * j - 3]) ^ 2 + (pb[2 * j] - pb[2 * j - 2]) ^ 2) end
    if along > N.REROUTE_SAME_YD then break end
    if off(pb[2 * j - 1], pb[2 * j]) > N.REROUTE_SAME_OFF_YD then return false end
  end
  return true
end
-- The route shown, `old`, replaced by `new` at (px, py): why, noted (N.NoteReroute); the same way again only counted.
function N.NoteRouteChange(old, new, px, py, cont, walk)
  if N.RerouteSameWay(old, new) then
    N.quietRecalcs = (N.quietRecalcs or 0) + 1
    return nil
  end
  local f = { same = N.quietRecalcs }
  N.quietRecalcs = nil
  local eta0, eta1 = N.RouteCostSeconds(old, walk), N.RouteCostSeconds(new, walk)
  f.eta0, f.eta1 = eta0, eta1
  local since = N.lastApplyAt or 0
  local note = N.rebuilds[#N.rebuilds]
  local why = note and note.t >= since and tostring(note.why) or nil
  if why then f.detail = why end
  local pz = N.PlayerFloorZ and N.PlayerFloorZ(cont) or nil
  local oz = pz and N.RouteZNear(old, px, py)
  local nz = pz and N.RouteZNear(new, px, py)
  if pz and oz then f.dz = math.abs(pz - oz) end
  -- (how far off the route shown the player is, whatever the kind: a reroute while still within its tolerance says so)
  local at0 = N.OffRouteAt and N.OffRouteAt(old, px, py)
  if at0 then f.yd, f.tol = at0.yards, at0.tolerance end
  local kind
  local rx, ry = N.routeX, N.routeY
  if (old.cont and new.cont and old.cont ~= new.cont) or (N.routeCont and N.routeCont ~= cont) then
    kind = "zone"
  elseif rx and px and (px - rx) ^ 2 + (py - ry) ^ 2 > N.REROUTE_JUMP_YD ^ 2 then
    kind, f.yd = "zone", math.sqrt((px - rx) ^ 2 + (py - ry) ^ 2)
  elseif why and why:find("^off the route") then
    -- (off it by the floor: beside the route's line on the map, its height a floor from the player's)
    if f.dz and f.dz >= N.REROUTE_FLOOR_Z and (not at0 or at0.offRoute) then kind = "floor" else kind = "off" end
  elseif at0 and at0.offRoute then
    -- (off it, the reroute not told why: off by its own measure)
    if f.dz and f.dz >= N.REROUTE_FLOOR_Z then kind = "floor" else kind = "off" end
  elseif why and why:find("search") then
    kind = "search"
  elseif why and (why:find("afresh") or why:find("costs")) then
    kind = "settings"
  elseif pz and oz and nz and math.abs(oz - nz) >= N.REROUTE_FLOOR_Z then
    kind = "floor" -- (worked out again: the new way at the player on another floor than the old)
  elseif eta0 and eta1 and eta1 < eta0 - N.REROUTE_FASTER_S then
    kind = "faster"
  elseif N.lastRerouteMode and N.lastRerouteMode ~= N.RerouteMode() then
    kind = "mode"
  else
    kind = "other"
  end
  N.lastRerouteMode = N.RerouteMode()
  return N.NoteReroute(kind, f)
end
-- Where N.Invalidate was called from, in short ("GPSFrame.lua:1234 < Options.lua:88"), or nil without the game's
-- debugstack. (A field: Nav.lua's main chunk is at Lua's 200 locals.)
function N.InvalidateCaller()
  if not debugstack then return nil end
  local s = debugstack(3, 2, 0) -- (1: here, 2: N.Invalidate, 3: who called it)
  if type(s) ~= "string" then return nil end
  local at = {}
  for file, line in s:gmatch("([%w_]+%.lua)[^%d\n]-(%d+)") do at[#at + 1] = file .. ":" .. line end
  return #at > 0 and table.concat(at, " < ") or nil
end
-- None found from about here for this trip (N.rejoinFailed): not looked for again till REJOIN_RETRY_YD on, nor off
-- the same plan (`old`'s first stretch) till the whole trip worked out again for it is in.
function N.RejoinDue(px, py, old)
  -- (and only walked off it: not from a spot reached at a stroke, a teleport or a ride's end (N.Trail started again
  -- there), where the whole trip is worked out from the new spot as before)
  if not N.Walked() then return false end
  local f = N.rejoinFailed
  if not (f and f[1] == version) then return true end
  if old and f[4] and old.firstStretch == f[4] then return false end
  return (px - f[2]) ^ 2 + (py - f[3]) ^ 2 >= N.REJOIN_RETRY_YD ^ 2
end
-- A walk from the player at (px, py) on `cont` onto `wcont`'s walk: Compute's own options for it (its costs, the next
-- stop's limits, the player's floor: only on the walk's own level, a city's heights its own).
function N.RejoinOpts(cont, px, py, offroad, wcont, startZ)
  local here = N.IsInstanceLevel(cont) and cont or nil
  local o = N.PlayerWalkOpts(cont, px, py, offroad, here, startZ)
  if N.dest then o = N.LegLimits(o, N.dest) end
  if wcont ~= cont then o.z, o.zs = nil, nil end
  return o
end
-- The walk with options `base` (N.RejoinOpts) to (tx, ty), ending at height endZ: searched in the job asking (`inline`),
-- within `cap` of the world grid's nodes (nil: a walk's own budget). Nil when there's none.
function N.RejoinWalk(base, wcont, px, py, tx, ty, endZ, cap)
  local o = {}
  for k, v in pairs(base) do o[k] = v end
  o.tz, o.inline, o.crossCap = endZ, true, cap
  local lr = ns.Router.Route(wcont, px, py, tx, ty, o)
  -- (still provisional: not with world routing on, its stand-in would hide the steps; off, the Router's own terrain
  -- search's line meanwhile, as the whole trip's would be)
  local WG = ns.WorldGrid
  if not lr or (lr.pending and WG and WG.On and WG.On()) or Unwalkable(lr) or not lr.pts or #lr.pts < 4 then
    return nil
  end
  return lr
end
N.Rejoin = function(...) return Rejoin(...) end -- (the tests')
-- Whether the walk `lr` from the player at (px, py) to (tx, ty) sends them back: its first REJOIN_PROBE_YD turned more
-- than 120 degrees from the way they're going (N.Heading), or it's far round (FLOOR_RETRY_DETOUR times the line plus
-- FLOOR_RETRY_EXTRA_YD).
N.FLOOR_RETRY_DETOUR, N.FLOOR_RETRY_EXTRA_YD = 3, 40
function N.WalkBackward(lr, px, py, tx, ty)
  local line = math.sqrt((tx - px) ^ 2 + (ty - py) ^ 2)
  if lr.length > N.FLOOR_RETRY_DETOUR * line + N.FLOOR_RETRY_EXTRA_YD then return true end
  local hx, hy = N.Heading(px, py)
  if not hx then return false end
  local lp, walked = lr.pts, 0
  for k = 1, #lp / 2 - 1 do
    local ax, ay, bx, by = lp[2 * k - 1], lp[2 * k], lp[2 * k + 1], lp[2 * k + 2]
    local seg = math.sqrt((bx - ax) ^ 2 + (by - ay) ^ 2)
    if seg > 0 and walked + seg >= N.REJOIN_PROBE_YD then
      local u = (N.REJOIN_PROBE_YD - walked) / seg
      local vx, vy = ax + (bx - ax) * u - px, ay + (by - ay) * u - py
      local l = math.sqrt(vx * vx + vy * vy)
      return l > 1 and (vx * hx + vy * hy) / l < N.REJOIN_REVERSE_COS
    end
    walked = walked + seg
  end
  return false
end
-- The walk again from the player (Rejoin's 2) far round from the floor followed (FLOOR_RETRY_DETOUR times the line to
-- its end, plus FLOOR_RETRY_EXTRA_YD), where floors stack: the walk from each other floor of the roads within FLOOR_RETRY_NEAR_YD, and the shortest of those that goes on,
-- when it's under FLOOR_RETRY_SHARE of it, taken, and that floor followed from now on. Nil: the walk as it was. (1.4.3,
-- Kooki3z in Orgrimmar's Valley of Strength going to the bank: "took the green path now it wants me to merge backwards
-- on the path to jump down where it wants for me to get to the bank". The trip planned from the passage under the
-- Valley, up and off a ledge; he walked down the Valley's own way instead, the floor followed stayed the passage's under
-- him, and every walk again went back up to the ledge, 214 yd for a bank 24 yd off.) Not on a committed way (N.HoldWay:
-- its floor is kept on purpose).
N.FLOOR_RETRY_NEAR_YD, N.FLOOR_RETRY_SHARE, N.FLOOR_RETRY_MAX = 15, 0.6, 3
function N.OtherFloorWalk(lr, base, wcont, level, px, py, tx, ty, endZ)
  local R = ns.Router
  -- (only when it's far round, FLOOR_RETRY_DETOUR times the line and more: a walk that merely starts back the way the
  -- player came, weaving by Brill's buildings, never pays for the other floors' searches; test_frame_budget's)
  local line = math.sqrt((tx - px) ^ 2 + (ty - py) ^ 2)
  if not (lr and base.z and not base.floorCommit and R.HeightsNear)
      or lr.length <= N.FLOOR_RETRY_DETOUR * line + N.FLOOR_RETRY_EXTRA_YD then
    return nil
  end
  local tried, best, bestZ = {}, nil, nil
  for _, h in ipairs(R.HeightsNear(level, px, py, N.FLOOR_RETRY_NEAR_YD) or {}) do
    local other = math.abs(h.z - base.z) > N.TRACK_STEP
    for _, z in ipairs(tried) do
      if math.abs(h.z - z) <= N.TRACK_STEP then other = false end
    end
    if other and #tried < N.FLOOR_RETRY_MAX then
      tried[#tried + 1] = h.z
      local o = {}
      for k, v in pairs(base) do o[k] = v end
      o.z, o.zs, o.noReuse, o.floorCommit = h.z, nil, true, true -- (that floor, over the grids' own followed)
      local CG = ns.CityGrid
      if CG then CG.noReuse = true end
      local lr2 = N.RejoinWalk(o, wcont, px, py, tx, ty, endZ, nil) -- (no pcall: the search pauses, a coroutine)
      if CG then CG.noReuse = nil end
      if lr2 and not N.WalkBackward(lr2, px, py, tx, ty) and (not best or lr2.length < best.length) then
        best, bestZ = lr2, h.z
      end
    end
  end
  if not (best and best.length < N.FLOOR_RETRY_SHARE * lr.length) then return nil end
  N.stats = N.stats or {}
  N.stats.rejoinOtherFloor = (N.stats.rejoinOtherFloor or 0) + 1
  N.rejoinWhy = string.format("floor %.0f, not %.0f", bestZ, base.z)
  -- (that floor followed from here: the next recalculations start on it too)
  if N.SetTrackForTests and N.TrackCityZ(level, px, py) then
    N.SetTrackForTests(level, px, py, bestZ)
    if ns.CityGrid then ns.CityGrid.track = nil end
  end
  return best
end
-- The floor a way back on from `old`'s walk starts on where floors stack: the way committed to (N.HoldWay, `cm0` the
-- commit before Follow looked), while it holds, or dropped by Follow only for the player being off its track ("away");
-- not after evidence they left its floor (an NPC's window, a fall, a lift, the height band).
function N.RejoinFloor(cm0, old)
  if not (cm0 and cm0.z and old and cm0.full == old.fullFirst and cm0.version == version) then return nil end
  if N.FC.commit == cm0 then return cm0.z end
  local log = N.commitLog
  return log and log[#log] == "away" and cm0.z or nil
end
-- After a way back on (1.4.3, Kooki3z on the rejoin coming out up to ~3% longer than the whole trip worked out again:
-- "recalculate in the background"): the whole trip worked out again from there, in a low job (after everything else),
-- and taken only when it's clearly better (N.RejoinBetter), still from where the player is (on its walk within
-- REJOIN_SWAP_NEAR_YD of them), the route shown still the way back on, and never another way through a stretch where
-- floors stack the way is committed to (N.HoldWay, N.SameWay). Swapped in place, the directions never blank.
-- Clearly better: the trip REJOIN_SWAP_SHARE shorter (its walks, its rides at walking speed) or REJOIN_SWAP_SECS sooner;
-- or, its rides the same, the walk from the player (to the next ride or the stop) REJOIN_SWAP_YD and REJOIN_SWAP_SHARE
-- shorter (what a way back on changes).
N.REJOIN_RECHECK = true
N.REJOIN_FLOOR_SLACK_Z = 12 -- (Rejoin: the floor followed this near the walk's, none of it on its own: the walk's)
N.REJOIN_SWAP_SHARE, N.REJOIN_SWAP_SECS, N.REJOIN_SWAP_YD = 0.05, 20, 10
N.REJOIN_SWAP_NEAR_YD = 8
function N.RouteCost(r, walk) return (r.totalYards or 0) + (r.totalRide or 0) * walk end
function N.RidesOf(r) -- (the rides of route r, in order; a field: the main chunk's 200 locals all taken)
  local out = {}
  for _, l in ipairs(r.legs or {}) do
    if l.ride then out[#out + 1] = tostring(l.ride[10] or l.ride[8]) .. ">" .. tostring(l.ride[4]) end
  end
  return table.concat(out, "|")
end
function N.RejoinBetter(cur, new, walk)
  local a, b = N.RouteCost(cur, walk), N.RouteCost(new, walk)
  if a - b >= N.REJOIN_SWAP_SHARE * a or a - b >= N.REJOIN_SWAP_SECS * walk then return true end
  if N.RidesOf(cur) ~= N.RidesOf(new) or N.StretchesIn(new) ~= N.StretchesIn(cur) then return false end
  local wa, wb = cur.length or 0, new.length or 0
  return wa - wb >= N.REJOIN_SWAP_YD and wa - wb >= N.REJOIN_SWAP_SHARE * wa and b <= a
end
-- The check, once a way back on `rj` is shown (N.Route's reroute off the route).
function N.CheckRejoin(rj, cont, offroad)
  local d, px, py = N.dest, N.playerX, N.playerY
  if not (N.REJOIN_RECHECK and rj and rj.rejoined and d and px) then return end
  local R = ns.Router
  local v = version
  -- (one reroute job at a time: not beside a way back on or the whole trip being worked out already, which is the
  -- newer answer; N.DropRejoinCheck)
  local tail = version .. ":" .. tostring(offroad)
  if R.Queued and (R.Queued("route:" .. tail) or R.Queued("rejoin:" .. tail)) then return end
  R.Background("rejoin:check:" .. tail, function()
    return N.TakeUpLater(Compute(px, py, cont, d, offroad, nil, true)) or false
  end, function(res)
    N.stats = N.stats or {}
    local cur = N.route
    if v ~= version or type(res) ~= "table" or res.pending or not cur or cur.firstStretch ~= rj.firstStretch then return end
    local x, y = N.playerX, N.playerY
    -- (from where the player is now: on its walk, near them)
    if not (x and Follow(res, x, y)) or (res.pts[1] - x) ^ 2 + (res.pts[2] - y) ^ 2 > N.REJOIN_SWAP_NEAR_YD ^ 2 then
      N.stats.rejoinChecksMoved = (N.stats.rejoinChecksMoved or 0) + 1
      return
    end
    Follow(cur, x, y)
    local _, walk = N.Speeds()
    N.lastRejoinCheck = string.format("cost %.0f -> %.0f, walk %.0f -> %.0f, rides %s / %s, stretches %d / %d",
      N.RouteCost(cur, walk), N.RouteCost(res, walk), cur.length or 0, res.length or 0, N.RidesOf(cur), N.RidesOf(res),
      N.StretchesIn(cur), N.StretchesIn(res))
    if not N.RejoinBetter(cur, res, walk) then
      N.stats.rejoinChecksKept = (N.stats.rejoinChecksKept or 0) + 1
      return
    end
    -- (committed to the way through floors that stack: not another way through them)
    local cm = N.FC and N.FC.Live and N.FC.Live()
    if cm and cm.full == cur.fullFirst and not N.SameWay(cm, res) then
      N.stats.rejoinChecksHeld = (N.stats.rejoinChecksHeld or 0) + 1
      return
    end
    N.stats.rejoinSwaps = (N.stats.rejoinSwaps or 0) + 1
    Apply(res, nil, x, y, cont, offroad, GetTime())
  end, nil, true)
end
-- A way back on shown (`cur`), the player on it, and the trip worked out again in the meantime (a ride check's answer
-- changing for the square the stray reached, a search it queued landing: the background check's own plan queues
-- them): the way back on kept unless `res` is clearly better (N.RejoinBetter), the background check's own rule. Before,
-- such a recalculation replaced the way back on whenever it wasn't clearly longer (Apply), the check's bar bypassed.
-- Only `res` with the same rides and stretches (the later stops' stretches coming in, a ride taken or dropped: as
-- before); off it, or either still provisional: as before. Returns whether it was kept.
function N.KeepRejoin(cur, res)
  local x, y = N.playerX, N.playerY
  if not (cur and cur.rejoined and not cur.pending and res and not res.pending and x) then return false end
  if N.RidesOf(cur) ~= N.RidesOf(res) or N.StretchesIn(cur) ~= N.StretchesIn(res) then return false end
  if not (Follow(cur, x, y) and Follow(res, x, y)) then return false end
  local _, walk = N.Speeds()
  if N.RejoinBetter(cur, res, walk) then return false end
  N.stats = N.stats or {}
  N.stats.rejoinKeptOverReplan = (N.stats.rejoinKeptOverReplan or 0) + 1
  if N.route == nil then N.route = cur end
  return true
end
-- The check of a way back on (N.CheckRejoin) asked for once it has stood REJOIN_CHECK_SECONDS (`now`), the route
-- still that way back on and no other reroute job queued: a player weaving off the walk, a way back on every few
-- seconds, had the whole trip worked out again after each (and each dropped by the next, N.DropRejoinCheck), its ride
-- checks from every square they wove through queued with it. 1.4.3, one reroute job at a time.
N.REJOIN_CHECK_SECONDS = 3
function N.RejoinCheckDue(now)
  local due = N.rejoinCheckDue
  if not due then return end
  local cur = N.route
  if due.v ~= version or not (cur and cur.rejoined and cur.firstStretch == due.first) then
    N.rejoinCheckDue = nil
    return
  end
  if now < due.at then return end
  local R = ns.Router
  local tail = version .. ":" .. tostring(due.offroad)
  if R.Queued and (R.Queued("route:" .. tail) or R.Queued("rejoin:" .. tail)) then return end
  N.rejoinCheckDue = nil
  N.CheckRejoin(cur, due.cont, due.offroad)
end
-- The background check of a way back on (N.CheckRejoin) dropped, when queued: a newer reroute job (another stray's way
-- back on, the whole trip worked out again) supersedes it. One reroute job at a time (1.4.3, Kooki3z on the memory
-- climbing while testing the rejoins: "make sure only 1 reroute is being worked at a time"); each check is the whole
-- trip worked out again, and one for a way back on already left behind is work and garbage for nothing.
function N.DropRejoinCheck()
  local R = ns.Router
  if not (R and R.DropJobs) then return 0 end
  local n = R.DropJobs(function(key) return key:find("^rejoin:check:") ~= nil end)
  if n > 0 then
    N.stats = N.stats or {}
    N.stats.rejoinChecksDropped = (N.stats.rejoinChecksDropped or 0) + n
  end
  return n
end
-- The whole trip checked again on a timer (1.4.10, the ideas page's #11; SPF parity, the idea from Shortest Path Forever,
-- GPL-3, our own code): while the player follows a settled route (not a stand-in, not a way back on, whose own check is
-- N.CheckRejoin's; not on a flight, a boat or the tram), every TRIP_RECHECK_SECONDS the whole trip is worked out again
-- from where they are, in a low background job, only when no other reroute job is queued and the background work is
-- idle. The new one is taken only for a real saving (N.TripBetter): a tenth of the trip left (TRIP_RECHECK_SHARE) or
-- TRIP_RECHECK_SECS sooner, whichever is less, by the route's own yards and rides (N.RouteCost: real times, never the
-- choosing costs). A way back on (N.RejoinBetter) takes a smaller saving, REJOIN_SWAP_SHARE or REJOIN_SWAP_SECS: it
-- is the trip worked out again after a stray, this one a route already chosen. The same holds as the rejoin check's: from
-- where the player is (on its walk within REJOIN_SWAP_NEAR_YD), never another way through floors committed to; the
-- route is swapped in place, the directions never blank. Off in the tests' Router.SYNC_WALKS unless TRIP_RECHECK_SYNC.
N.TRIP_RECHECK = true
N.TRIP_RECHECK_SYNC = false
N.TRIP_RECHECK_SECONDS = 8
N.TRIP_RECHECK_SHARE, N.TRIP_RECHECK_SECS = 0.1, 30
N.tripRecheck = {} -- { v (the stops' version), first (the route's first stretch), at (due) }; a field: locals full
function N.TripBetter(cur, new, walk)
  local a, b = N.RouteCost(cur, walk), N.RouteCost(new, walk)
  return a - b > 0 and a - b >= math.min(N.TRIP_RECHECK_SHARE * a, N.TRIP_RECHECK_SECS * walk)
end
function N.TripRecheckDue(now, cont, offroad)
  local R = ns.Router
  local cur, d, tc = N.route, N.dest, N.tripRecheck
  if not N.TRIP_RECHECK or (R.SYNC_WALKS and not N.TRIP_RECHECK_SYNC) then return false end
  -- (and never while off the walk or a way back on is still to be checked: that's the rejoin's own work)
  if not (cur and d and N.playerX) or cur.pending or cur.rejoined or cur.flying or N.paused or N.rejoinCheckDue
      or N.Rerouting() then
    tc.v = nil
    return false
  end
  if tc.v ~= version or tc.first ~= cur.firstStretch then -- (a new route: its first check a while from now)
    tc.v, tc.first, tc.at = version, cur.firstStretch, now + N.TRIP_RECHECK_SECONDS
    return false
  end
  if now < tc.at then return false end
  local tail = version .. ":" .. tostring(offroad)
  if R.Queued and (R.Queued("route:" .. tail) or R.Queued("rejoin:" .. tail) or R.Queued("rejoin:check:" .. tail)
      or R.Queued("recheck:" .. tail)) then return false end
  if R.HasWork and R.HasWork() and not R.SYNC_WALKS then return false end -- (only with the background work idle)
  tc.at = now + N.TRIP_RECHECK_SECONDS
  local px, py, v, first = N.playerX, N.playerY, version, cur.firstStretch
  N.stats = N.stats or {}
  N.stats.tripRechecks = (N.stats.tripRechecks or 0) + 1
  R.Background("recheck:" .. tail, function()
    return N.TakeUpLater(Compute(px, py, cont, d, offroad, nil, true)) or false
  end, function(res)
    local now2 = N.route
    if v ~= version or type(res) ~= "table" or res.pending or not now2 or now2.firstStretch ~= first or now2.rejoined then
      return
    end
    local x, y = N.playerX, N.playerY
    if not (x and Follow(res, x, y)) or (res.pts[1] - x) ^ 2 + (res.pts[2] - y) ^ 2 > N.REJOIN_SWAP_NEAR_YD ^ 2 then
      N.stats.tripRechecksMoved = (N.stats.tripRechecksMoved or 0) + 1
      return
    end
    Follow(now2, x, y)
    local _, walk = N.Speeds()
    N.lastTripRecheck = string.format("cost %.0f -> %.0f, rides %s / %s", N.RouteCost(now2, walk), N.RouteCost(res, walk),
      N.RidesOf(now2), N.RidesOf(res))
    if not N.TripBetter(now2, res, walk) then
      N.stats.tripRechecksKept = (N.stats.tripRechecksKept or 0) + 1
      return
    end
    local cm = N.FC and N.FC.Live and N.FC.Live()
    if cm and cm.full == now2.fullFirst and not N.SameWay(cm, res) then
      N.stats.tripRechecksHeld = (N.stats.tripRechecksHeld or 0) + 1
      return
    end
    N.stats.tripRecheckSwaps = (N.stats.tripRecheckSwaps or 0) + 1
    Apply(res, nil, x, y, cont, offroad, GetTime())
    tc.v, tc.first, tc.at = version, res.firstStretch, GetTime() + N.TRIP_RECHECK_SECONDS
  end, nil, true)
  return true
end
-- A way back on taken: the commit on `old`'s walk carried onto its walk (the same way on, never "another way" N.HoldWay
-- would hold off), measured along it afresh.
function N.CarryCommit(old, rj)
  local cm = N.FC and N.FC.commit
  if cm and old and rj and cm.full == old.fullFirst and rj.fullFirst then
    cm.full, cm.route, cm.cum, cm.consumed, cm.best, cm.backSince = rj.fullFirst, rj, rj.cum, nil, nil, nil
  end
end
-- `startZ`: the committed way's floor where floors stack (N.RejoinFloor): the way back on starts on it, and is
-- measured against it.
-- `onCheck`: nil and "on" when the player is still on the walk (within N.OffRouteYd on their floor).
function Rejoin(old, px, py, cont, offroad, startZ, onCheck)
  local full, f0, cum, d = old.fullFirst, old.firstStretch, old.cum, N.dest
  local leg = f0 and f0.legs and f0.legs[1]
  if not (full and f0 and cum and d and leg and leg.walk and f0.parts[1] == full)
      or Geo.Base(full.cont) ~= Geo.Base(cont) then
    N.rejoinWhy = "no walk first"
    return nil, "full"
  end
  local pts, kinds = full.pts, full.kinds
  local n = #pts / 2
  if n < 2 then return nil, "full" end
  local total, s0 = cum[n], old.consumed or 0
  -- (what the plan's walk had left where the player left it: a walk worked out again by a way back on or 2 counts from
  -- the plan's own, `leftYards`, not from itself, so strays one after another don't each start the count again)
  local left = f0.leftYards and math.max(0, f0.leftYards - s0) or total - s0
  -- (on the player's floor, as Follow: not a stretch of the walk over or under them)
  local floors = full.fz or full.zs
  local tz = floors and (startZ or N.RouteFloorFollowed(full.cont, px, py))
  if floors and not tz and N.Swimming() then tz = N.SwimmingZ(full.cont, px, py) end
  -- The nearest point to (x, y) on the walk ahead of the player's progress (its pieces from followIdx, those starting
  -- before `upTo` along): its distance, how far along, its piece.
  local function Near(x, y, upTo, onFloor)
    local best, bi, bt
    for i = old.followIdx or 1, n - 1 do
      if upTo and cum[i] > upTo then break end
      local f1, f2 = floors and floors[i], floors and floors[i + 1]
      if not (onFloor and tz and f1 and f2
          and (tz < math.min(f1, f2) - N.SAME_FLOOR_Z or tz > math.max(f1, f2) + N.SAME_FLOOR_Z)) then
        local ax, ay, bx, by = pts[2 * i - 1], pts[2 * i], pts[2 * i + 1], pts[2 * i + 2]
        local vx, vy = bx - ax, by - ay
        local L2 = vx * vx + vy * vy
        local t = L2 > 0 and math.max(0, math.min(1, ((x - ax) * vx + (y - ay) * vy) / L2)) or 0
        local d2 = (ax + vx * t - x) ^ 2 + (ay + vy * t - y) ^ 2
        if not best or d2 < best then best, bi, bt = d2, i, t end
      end
    end
    if not best then return nil end
    return math.sqrt(best), math.max(s0, cum[bi] + (cum[bi + 1] - cum[bi]) * bt), bi
  end
  -- (none of it on the player's floor: the walk again, from the floor they're on)
  local off, sNear, bi = Near(px, py, nil, true)
  local offFloor = not off
  if offFloor then off, sNear, bi = Near(px, py, nil, false) end
  -- (off its floor by the floor followed, but no piece ahead on it and the nearest within REJOIN_FLOOR_SLACK_Z of it:
  -- the floor followed left behind off the roads (a cave's slope: the Wailing Caverns' spiral, 31 for the walk's 23 by
  -- the player), so the walk's floor there; the floor commit gave it before it was switched off for 1.4.3)
  if offFloor and off and tz and not startZ and floors and floors[bi] and floors[bi + 1] then
    local f = (sNear - cum[bi]) / math.max(cum[bi + 1] - cum[bi], 1e-6)
    local wz = floors[bi] + (floors[bi + 1] - floors[bi]) * math.max(0, math.min(1, f))
    if math.abs(wz - tz) <= N.REJOIN_FLOOR_SLACK_Z then startZ, offFloor = wz, false end
  end
  if onCheck and not offFloor and off and off <= N.OffRouteYd(old, bi, 0) then return nil, "on" end
  if not off or off > N.LEG_REPLAN_OFF_YD then
    N.rejoinWhy = off and string.format("%.0f yd off", off) or "no walk"
    return nil, "full"
  end
  N.rejoinWhy = nil
  local base = N.RejoinOpts(cont, px, py, offroad, full.cont, startZ)
  local function Walk(tx, ty, endZ, cap) return N.RejoinWalk(base, full.cont, px, py, tx, ty, endZ, cap) end
  -- The route with `np`/`nk` (and their floors) as its walk from the player, `newLen` yards.
  local function Build(np, nk, nf, nz, newLen, why, pending)
    local l1, legs = {}, {}
    for k, v in pairs(leg) do l1[k] = v end
    l1.yards = newLen
    for k, lg in ipairs(f0.legs) do legs[k] = k == 1 and l1 or lg end
    local part = { cont = full.cont, pts = np, kinds = nk, fz = nf, zs = nz, leg = l1, stop = full.stop }
    local parts = { part }
    for k = 2, #f0.parts do parts[k] = f0.parts[k] end
    local first = {}
    for k, v in pairs(f0) do first[k] = v end
    local was = leg.yards or total
    first.parts, first.legs = parts, legs
    first.first, first.walk = f0.first - was + newLen, f0.walk - was + newLen
    first.pending = f0.pending or pending or nil
    first.leftYards = left
    local _, walk = N.Speeds()
    local r = Assemble(first, px, py, cont, walk, offroad)
    r.rejoined = why
    return r
  end
  local remain = total - sNear
  -- 1. back onto the walk ahead. (Walking to the road, off that walk, Follow's JOIN_REPICK_YD: joined on the road, not
  -- the walk to it, when it's near ahead)
  local R = ns.Router
  local toRoad, roadAt = true, nil
  for i = 1, #kinds do
    if i <= bi and kinds[i] ~= R.KIND_OFFROAD then toRoad = false break end
    if i > bi and kinds[i] == R.KIND_ROAD then
      if cum[i] - sNear <= N.REJOIN_ROAD_YD then roadAt = cum[i] end
      break
    end
  end
  if not toRoad then roadAt = nil end
  local offMax = total - s0 >= N.REJOIN_MIN_YD and N.REJOIN_MAX_OFF_YD or N.REJOIN_OFF_YD
  -- (walking straight away from the walk: any way back on turns back, so none is looked for; the walk again)
  local hx, hy = N.Heading(px, py)
  local away = false
  if hx and off > 1 then
    local nj = bi
    local nf = (sNear - cum[nj]) / math.max(cum[nj + 1] - cum[nj], 1e-6)
    local qx = pts[2 * nj - 1] + (pts[2 * nj + 1] - pts[2 * nj - 1]) * nf
    local qy = pts[2 * nj] + (pts[2 * nj + 2] - pts[2 * nj]) * nf
    away = ((qx - px) * hx + (qy - py) * hy) / off < N.REJOIN_AWAY_COS
    if away then N.rejoinWhy = "walking away from it" end
  end
  if off <= offMax and not offFloor and not away then
    -- (where the player left the walk)
    local lj = 1
    while lj < n - 1 and cum[lj + 1] < s0 do lj = lj + 1 end
    local lf = (s0 - cum[lj]) / math.max(cum[lj + 1] - cum[lj], 1e-6)
    local lx = pts[2 * lj - 1] + (pts[2 * lj + 1] - pts[2 * lj - 1]) * lf
    local ly = pts[2 * lj] + (pts[2 * lj + 2] - pts[2 * lj]) * lf
    -- (back: within REJOIN_BACK_YD of the walk behind the nearest point, looked at every 2 yd along it; or its first
    -- yards turned back from the way the player's going, toward where they left)
    local function Back(lr)
      local lp = lr.pts
      local walked, qx, qy = 0, nil, nil
      for k = 1, #lp / 2 - 1 do
        local ax, ay, bx, by = lp[2 * k - 1], lp[2 * k], lp[2 * k + 1], lp[2 * k + 2]
        local seg = math.sqrt((bx - ax) ^ 2 + (by - ay) ^ 2)
        local steps = math.max(1, math.ceil(seg / 2))
        for st = 1, steps do
          local u = st / steps
          local x, y = ax + (bx - ax) * u, ay + (by - ay) * u
          local dd, a = Near(x, y, sNear, false)
          if dd and dd <= N.REJOIN_BACK_YD and a < sNear - N.REJOIN_BACK_SLACK_YD then return true end
          if not qx and walked + seg * u >= N.REJOIN_PROBE_YD then qx, qy = x, y end
        end
        walked = walked + seg
      end
      if hx and qx then
        local vx, vy = qx - px, qy - py
        local l = math.sqrt(vx * vx + vy * vy)
        if l > 1 and (vx * hx + vy * hy) / l < N.REJOIN_REVERSE_COS
            and (qx - lx) ^ 2 + (qy - ly) ^ 2 < (px - lx) ^ 2 + (py - ly) ^ 2 then
          return true
        end
      end
      return false
    end
    -- (the joins tried: the diagonal one first, REJOIN_AHEAD_SHARE times how far off the player is, when that's past
    -- REJOIN_AHEAD_YD; then, as before, REJOIN_AHEAD_YD on and twice and four times as far: a walk winding through a cave
    -- or round buildings, whose join further on is back round a bend. Only the diagonal one's failures go on to them)
    local aheads = {}
    local diag = N.REJOIN_AHEAD_SHARE * off
    if diag > N.REJOIN_AHEAD_YD then aheads[1] = diag end
    for k = 1, N.REJOIN_TRIES do aheads[#aheads + 1] = N.REJOIN_AHEAD_YD * 2 ^ (k - 1) end
    for k, ahead in ipairs(aheads) do
      local first = k == 1 and diag > N.REJOIN_AHEAD_YD
      local along = math.max(sNear + ahead, roadAt and roadAt + 1 or 0)
      if along >= total - 1 then
        if not first then break end
      else
        local j = bi
        while j < n - 1 and cum[j + 1] < along do j = j + 1 end
        local f = (along - cum[j]) / math.max(cum[j + 1] - cum[j], 1e-6)
        local tx = pts[2 * j - 1] + (pts[2 * j + 1] - pts[2 * j - 1]) * f
        local ty = pts[2 * j] + (pts[2 * j + 2] - pts[2 * j]) * f
        local f1, f2 = floors and floors[j], floors and floors[j + 1]
        local endZ = (f1 and f2 and (f1 + (f2 - f1) * f)) or f1 or nil
        local lr = Walk(tx, ty, endZ, N.REJOIN_NODES)
        local line = lr and math.sqrt((tx - px) ^ 2 + (ty - py) ^ 2)
        local newLen = lr and lr.length + (total - along)
        if not lr then -- (none within its budget: the walk again)
          N.rejoinWhy = "no way back on"
          if not first then break end
        elseif lr.length > N.REJOIN_DETOUR * line + N.REJOIN_DETOUR_YD
            or newLen > N.REJOIN_LONG_SHARE * remain + N.REJOIN_DETOUR_YD then
          N.rejoinWhy = string.format("way back on %.0f yd", lr.length)
          if not first then break end -- (much longer than the walk left: the walk again)
        elseif not Back(lr) then
          local np, nk = {}, {}
          for q = 1, #lr.pts do np[q] = lr.pts[q] end
          for q = 1, #lr.kinds do nk[q] = lr.kinds[q] end
          nk[#nk + 1] = kinds[j] -- (on from the way back on along the walk)
          -- (the floors: the way back on's own, else the walk's next)
          local function Floors(own, theirs)
            if not theirs then return nil end
            local out = {}
            for q = 1, #lr.pts / 2 do out[q] = own and own[q] or theirs[j + 1] end
            for q = j + 1, n do out[#out + 1] = theirs[q] end
            return out
          end
          local nf, nz = Floors(lr.fz, full.fz), Floors(lr.zs, full.zs)
          for q = j + 1, n do
            np[#np + 1], np[#np + 2] = pts[2 * q - 1], pts[2 * q]
            if q < n then nk[#nk + 1] = kinds[q] end
          end
          return Build(np, nk, nf, nz, newLen, "rejoin", lr.pending), "rejoin"
        else
          N.stats = N.stats or {}
          N.stats.rejoinsBack = (N.stats.rejoinsBack or 0) + 1
          N.rejoinWhy = "back the way they came"
        end
      end
    end
  end
  -- 2. the walk again, from the player to its end
  N.rejoinWhy = N.rejoinWhy or (offFloor and "off its floor") or string.format("%.0f yd off", off)
  local nxt = f0.legs[2]
  local endZ = (#f0.legs == 1 and N.StopZ(d)) or (nxt and nxt.ride and EndZ(nxt.ride, nxt.from)) or nil
  local lr = Walk(pts[2 * n - 1], pts[2 * n], endZ, nil)
  lr = N.OtherFloorWalk(lr, base, full.cont, cont, px, py, pts[2 * n - 1], pts[2 * n], endZ) or lr
  if not lr or lr.length - left > math.max(N.LEG_REPLAN_GROW_YD, N.LEG_REPLAN_GROW * left) then
    N.rejoinWhy = (N.rejoinWhy and N.rejoinWhy .. "; " or "") .. (lr and string.format("walk again %.0f yd", lr.length) or "no walk again")
    return nil, "full"
  end
  local np, nk = {}, {}
  for q = 1, #lr.pts do np[q] = lr.pts[q] end
  for q = 1, #lr.kinds do nk[q] = lr.kinds[q] end
  local function Copy(t)
    if not t then return nil end
    local out = {}
    for q = 1, #lr.pts / 2 do out[q] = t[q] end
    return out
  end
  return Build(np, nk, Copy(lr.fz), Copy(lr.zs), lr.length, "leg", lr.pending), "leg"
end

-- In a city, the floor under the player changing height at a stroke (jumped down, or
-- back up top): worked out again from there (a drop may be the way again).
N.FLOOR_JUMP = 5
N.FLOOR_JUMP_EVERY = 4 -- seconds, at most (walking along a ledge's foot flickers)
local lastFloor, floorJumpAt = nil, -math.huge
function N.Route(px, py, cont)
  if N.InstanceHold then N.InstanceHold() end -- (in a dungeon: held, N.InstanceHold; resumed on the way out)
  -- (routing paused, N.SetPaused: nothing worked out, nothing drawn; the stops kept)
  if N.paused then
    N.route = nil
    return nil
  end
  N.SyncSwim() -- (swimming allowed or left out: the option, the trip's)
  cont = N.PlayerLevel(cont)
  -- (in a dungeon or raid: when, so that coming out at its portal the portal's floor is the player's, N.TrackCityZ)
  if N.IsInstanceLevel(cont) then N.instanceAt = { level = cont, at = GetTime() } end
  N.playerX, N.playerY = px, py
  if px then N.Trail(px, py, cont) end -- (the way they're going: Rejoin's, never back the way they came)
  local d = N.dest
  if not d then return nil end
  if ns.CityLevels and ns.CityLevels[cont] and px and N.CityHeight then
    -- (the player's own height when the game gives it, else the floor followed along the roads (N.TrackCityZ): the
    -- floor's under them can be a walkway over their head, and they didn't jump up to it)
    local tz = N.TrackCityZ(cont, px, py)
    local zoff = ns.CityLevels[cont].zoff
    local h = N.PlayerCityZ(cont) or (tz and zoff and tz - zoff) or N.CityHeight(cont, px, py)
    if h and lastFloor and math.abs(h - lastFloor) >= N.FLOOR_JUMP and GetTime() - floorJumpAt >= N.FLOOR_JUMP_EVERY then
      floorJumpAt = GetTime()
      kept = nil
      N.Invalidate(false) -- (just the way to the next stop)
    end
    lastFloor = h or lastFloor
  else
    lastFloor = nil
  end
  if N.QuestPaused() then return N.route end -- in the stop's quest area, spot reached: waits
  local now = GetTime()
  N.RejoinCheckDue(now) -- (the background check of a way back on, once it has stood a moment)
  local r = N.route
  -- (roads always: the route joins them where they're heading, from wherever the player is;
  -- Router's JOIN_ALONG. The offroad option is gone from 1.0.8.)
  local offroad = false
  -- on a flight: the flight, then on from where it lands; no rerouting until then
  local f = ns.Taxi and ns.Taxi.Current and ns.Taxi.Current()
  if f then
    f = N.SettleEarlyStop(f, px, py, cont) -- (Request Stop: the flight lands at the next flight master on its way)
    if not f.to and f.early == "unknown" and r and r.flying and r.flying.kind == "flight" then
      -- (landing early where it can't be told: "the next stop", its time unknown, not the flight master picked's)
      r.flying = { kind = "flight" }
      return r
    end
    if f.to then
      local _, walkSpeed = N.Speeds()
      local fr = N.FlyingRoute(px, py, cont, walkSpeed, offroad, f)
      if fr then
        if not (r and r.flying) then pcall(N.NoteReroute, "mode", { detail = "flight" }) end -- (a flight takes over)
        N.route, kept = fr, fr
        N.routeX, N.routeY, N.routeTime, N.routeOffroad, N.routeCont = px, py, now, offroad, cont
        return fr
      end
    end
    if r then return r end -- flying somewhere we can't tell (e.g. after a reload): keep the route
    -- (and none to keep: none worked out from up in the air, its spot over the land under the flight; on landing the
    -- route's worked out from the flight master)
    return nil
  end
  -- in the Deeprun Tram (its own map): the ride to its other end, as a flight (N.TramRoute); nothing worked out again
  -- until out of it
  if N.InTram(cont) then
    N.tramAt = now
    local tr = N.TramRoute(px, py, offroad)
    if tr then
      N.route, kept = tr, tr
      N.routeX, N.routeY, N.routeTime, N.routeOffroad, N.routeCont = px, py, now, offroad, cont
      return tr
    end
    return r
  end
  N.tramRide = nil
  if px then N.lastOutside = { x = px, y = py, at = now } end
  -- on a boat or a zeppelin, its departure seen (Taxi.CurrentRide): the ride, then on from its other dock
  local ride = ns.Taxi and ns.Taxi.CurrentRide and ns.Taxi.CurrentRide()
  if ride then
    local _, walkSpeed = N.Speeds()
    local rr = N.RidingRoute(px, py, cont, walkSpeed, offroad, ride)
    if rr then
      N.route, kept = rr, rr
      N.routeX, N.routeY, N.routeTime, N.routeOffroad, N.routeCont = px, py, now, offroad, cont
      return rr
    end
  end
  N.TripRecheckDue(now, cont, offroad) -- (the whole trip again every few seconds, in the background)
  -- (on one whose departure wasn't seen, Taxi.Riding: the route as it is, not worked out again until off it)
  if ns.Taxi and ns.Taxi.Riding and ns.Taxi.Riding() then return r or kept end
  -- just landed: work the route out afresh. The flight's route gone at once (1.4.13: left as N.route it stayed "lands in
  -- 0s" till the new one landed, and a provisional new one kept it, N.KeepOld)
  if r and r.flying then
    r, kept, N.route, flyingRest = nil, nil, nil, nil
  end
  -- the continent's road data is still being built in the background (a moment)
  -- (and the level the next stop is on: a city's, down a lift. The later stops' levels are built by the stretches' own
  -- background jobs, after the way to the next stop is drawn: 1.4.0, the first leg first; a trip from Brill with stops
  -- in Kalimdor built Kalimdor's roads before anything was drawn)
  if not r and ns.Router.WarmUp then
    local busy = ns.Router.WarmUp(cont, px, py)
    for i, s in ipairs(N.stops) do
      if i > 1 and N.FIRST_STOP_FIRST then break end
      if s.cont and s.cont ~= cont then busy = ns.Router.WarmUp(s.cont, s.x, s.y) or busy end
    end
    -- (and the underground cities on this continent: a route through one's flight master or
    -- lift, Undercity's, built its roads in the frame, a third of a second and more)
    for lvl, l in pairs(ns.CityLevels or {}) do
      if not l.instance and lvl ~= cont and Geo.Base(lvl) == Geo.Base(cont) then
        busy = ns.Router.WarmUp(lvl, px, py) or busy
      end
    end
    if busy then
      N.warming, N.warmingGraph = true, true
      return nil
    end
  end
  N.warming, N.warmingGraph = nil, nil
  local moved = r and ((px - N.routeX) ^ 2 + (py - N.routeY) ^ 2) or math.huge
  -- stretches between stops still to work out: one more, same route from the player. In the game, in the
  -- background (they don't depend on the player; a far pair of stops was 40 to 85 ms in the frame, the
  -- overnight sweeps' replay); in the tests, in the frame as before.
  local laterOn = r and not r.flying and r.firstStretch and r.version == version and r.offroad == offroad
    and not N.degraded and later.key == version .. ":" .. tostring(offroad) .. ":" .. tostring(later.here)
  if laterOn then N.RedoProvisional() end -- (a stretch stored provisional, its searches since in: again, issue #1008)
  if laterOn and LaterMissing() then
    if ns.Router.WARM and not ns.Router.SYNC_WALKS then
      ns.Router.Background("later:" .. version .. ":" .. tostring(offroad), function()
        local _, walk = N.Speeds()
        FillLater(walk, offroad, N.LATER_PER_CALL)
        return version
      end, function(v)
        local rr = N.route
        if v ~= version or not (rr and rr.firstStretch and rr.version == version and rr.offroad == offroad) then return end
        local _, walk = N.Speeds()
        local nr = Assemble(rr.firstStretch, N.routeX, N.routeY, N.routeCont, walk, offroad)
        nr.keptSince = rr.keptSince
        Follow(nr, N.playerX or px, N.playerY or py)
        N.route, kept = nr, nr
      end)
    else
      local _, walk = N.Speeds()
      local t0 = ns.PerfStart and ns.PerfStart()
      FillLater(walk, offroad, N.LATER_PER_CALL)
      local nr = Assemble(r.firstStretch, N.routeX, N.routeY, cont, walk, offroad)
      nr.keptSince = r.keptSince
      Follow(nr, px, py)
      N.route, kept, r = nr, nr, nr
      if t0 then ns.PerfEnd("route calculation: stops", t0) end
    end
  end
  local rerouteSecs, rerouteYd, searchSecs = N.RerouteTiming()
  -- (in a city, the next stop outside it, on the route: kept as it is, N.CityHold)
  -- (not the route of the trip's order before, shown until this one's is in: N.OrderStops' "after")
  -- (committed to its way where floors stack, N.HoldWay: followed every step, so the evidence the player left it counts
  -- at once)
  local cm = N.FC.commit
  local committed = cm and r and r.fullFirst == cm.full
  if r and r.version == version and N.routeOffroad == offroad and N.routeCont == cont and N.CityHold(px, py, cont)
      and ((moved <= rerouteYd ^ 2 and not committed) or Follow(r, px, py)) then
    if moved > rerouteYd ^ 2 then N.routeX, N.routeY, N.trimX, N.trimY = px, py, px, py end
    return r
  end
  if searchDirty and r and r.version == version and now - searchRecalcAt >= searchSecs then
    r, N.route = nil, nil
    moved = math.huge
    searchDirty, searchRecalcAt = false, now
    N.NoteRebuild("a terrain search finished")
  end
  local age = r and now - N.routeTime or math.huge
  local same = r and N.routeOffroad == offroad and N.routeCont == cont
  if same and age < REROUTE_STALE and (age < rerouteSecs or moved <= rerouteYd ^ 2) then
    -- (not recalculated yet: the walked part behind the player trimmed off meanwhile. Past FOLLOW_MAX_AGE too, until the
    -- recalculation when the player has moved rerouteYd: its start stayed put for those yards, behind the player,
    -- every 20 s (1.4.4, in Blackrock Mountain's Grinding Quarry the route's way ahead pointed 5 yd back))
    local tx, ty = N.trimX or N.routeX, N.trimY or N.routeY
    if (px - tx) ^ 2 + (py - ty) ^ 2 >= N.TRIM_MOVED_YD ^ 2
        and Follow(r, px, py, N.TRIM_AHEAD_YD) then
      N.trimX, N.trimY = px, py
    end
    return r
  end
  -- (a little off it, waiting out its grace, not moved since: as it is, nothing looked at again; N.OffGrace)
  local og = N.offGrace
  if og and og.r == r and same and now - og.at < N.OFF_GRACE_SECONDS
      and (px - og.x) ^ 2 + (py - og.y) ^ 2 < N.TRIM_MOVED_YD ^ 2 then
    return r
  end
  -- moving along the route: just follow it (no recalculation)
  if same and age < FOLLOW_MAX_AGE and Follow(r, px, py) then
    N.routeX, N.routeY, N.trimX, N.trimY = px, py, px, py
    N.LeashBack() -- (back on it: a later stray's holds start afresh)
    N.offGrace = nil
    return r
  end
  -- (just past its edge: kept a moment, N.OffGrace)
  if same and age < FOLLOW_MAX_AGE and r.version == version and not r.pending and not r.flying
      and N.OffGrace(r, px, py, now) then
    return r
  end
  -- the route so far, to compare with (also after Invalidate)
  local old = r or kept
  if old and not (old.version == version and old.offroad == offroad and old.cont == cont) then old = nil end
  -- Worked out in the background (Router.Background: its searches pause, no frame waits on them):
  -- the first route (nothing to show yet: "Working out the route..."), a route whose walk from
  -- the player is long (off it: rejoined, a short way back onto it ahead), and any route the player
  -- is still on, `old` shown meanwhile (a finished search's recalculation routed the whole plan in
  -- the frame when the walk from the player was short: the 50 to 170 ms frames of the overnight trip
  -- sweeps, 2026-10-07). Off the route too (asked 2026-11-18, "long routes going off course is causing lag spikes for
  -- each route": off the route with a short walk from the player, the whole plan, a trip across continents and its
  -- rides, was worked out in the frame, 20 to 40 ms each time, again every REROUTE_SECONDS while off it; with a long
  -- walk, the way back on routed in the frame): first in the queue with the bigger slices (N.Rerouting), the route as
  -- it was shown for those few frames, then the one from where the player went.
  if ns.Router.WARM and not ns.Router.SYNC_WALKS then -- (as in game; tests: at once)
    local cm0 = N.FC.commit -- (the way committed to, before Follow looks: N.RejoinFloor)
    local off = old and not Follow(old, px, py)
    if old and not off then N.LeashBack() end
    -- (this trip's route, shown, or kept while it's asked for again: only its stray may be held, N.RerouteHeld)
    local shown = old ~= nil and (r == nil or r == old)
    -- (a provisional route's recalculation, a search it waited on done, first in the queue too: behind the ride check's
    -- walks, 80 of them from the Wetlands' western marsh, the swim to the bay below Stromgarde landed half a minute
    -- after its walk, the 5.4k yd road round by Thandol Span shown meanwhile, issue #742)
    local first = off or (old and old.pending) or false
    if old and N.route == nil then
      -- (still on it, the route dropped for a finished search's recalculation: shown meanwhile, not
      -- "Working out the route..." with no route every few seconds while riding past searched ground)
      N.route = old
    end
    local R = ns.Router
    local key = "route:" .. version .. ":" .. tostring(offroad)
    -- (nothing of this trip shown: the way to the next stop first)
    local firstOnly = N.FIRST_STOP_FIRST and old == nil and (N.route == nil or N.route.version ~= version)
    local asked = version
    local function Replan()
      if not (R.Queued and R.Queued(key)) then N.DropRejoinCheck() end
      R.Background(key, function()
        return N.TakeUpLater(Compute(px, py, cont, d, offroad, firstOnly, (off and N.Walked()) or nil))
      end, function(res)
        -- (no way, worked out for the trip still shown: its stand-in dropped, so it says so ("No way found yet",
        -- N.noWayGrid) instead of "Working out the route..." for good. Item 82g, Kooki3z on b84cff45: a 550 yd trip in
        -- the Barrens, its walk leg no way on the grid, pending for minutes with nothing left to wait on)
        if not res then
          if asked == version and N.route and N.route.pending then N.route, N.warming = nil, nil end
          return
        end
        -- (still this route's stops: in, unless the one shown is clearly shorter; from where the
        -- player is now)
        if res.version ~= version then return end
        local cur = N.route or kept
        if cur and not (cur.version == version and cur.cont == res.cont) then cur = nil end
        -- (a way back on shown, the player on it: kept unless this is clearly better, N.KeepRejoin)
        if N.KeepRejoin(cur, res) then return end
        Apply(res, cur, N.playerX or px, N.playerY or py, res.cont, offroad, GetTime(), true)
      end, first)
      if off then hurried = { key } end
    end
    -- (off the route: back onto it, or its walk again, in a job of its own first in the queue (Rejoin); the whole trip
    -- only when neither does. Not while the whole trip is being worked out already, nor again from about where none was)
    local rkey = "rejoin:" .. version .. ":" .. tostring(offroad)
    if off and R.Queued and R.Queued(rkey) then
      -- (a way back on being worked out already: that one job, never another beside it; a stray from further on is
      -- looked at once it lands, and its failure works the whole trip out, Failed)
      hurried = { rkey }
    elseif off and N.REJOIN_FIRST and old.fullFirst and not (R.Queued and R.Queued(key)) and N.RejoinDue(px, py, old) then
      local v = version
      local startZ = N.RejoinFloor(cm0, old)
      hurried = { rkey }
      N.DropRejoinCheck() -- (the check of the way back on before it: superseded)
      local function Failed()
        if v ~= version then return end
        -- (an owner holding the whole trip's recalculation, API 26: the route kept as it is; a way back on looked for
        -- again REJOIN_RETRY_YD on, as nothing else is being worked out meanwhile)
        if shown and (N.route == nil or N.route == old)
            and N.RerouteHeld(old, N.playerX or px, N.playerY or py, cont, GetTime()) then
          N.rejoinFailed = { v, px, py }
          N.NoteRejoin("held")
          return
        end
        N.rejoinFailed = { v, px, py, old.firstStretch }
        N.NoteRejoin("full")
        Replan()
      end
      R.Background(rkey, function()
        local rj, why = Rejoin(old, px, py, cont, offroad, startZ)
        return rj or why
      end, function(rj)
        if type(rj) ~= "table" then return Failed() end
        -- (still the route it was worked out from, or the same with more of its later stops in: N.Route's `laterOn`)
        local cur = N.route
        if v == version and (cur == nil or cur == old or cur.firstStretch == old.firstStretch) then
          N.NoteRejoin(rj.rejoined)
          N.rejoinFailed = nil
          N.CarryCommit(old, rj)
          Apply(rj, nil, N.playerX or px, N.playerY or py, cont, offroad, GetTime(), true)
          -- (the whole trip again, in the background: once the way back on has stood REJOIN_CHECK_SECONDS, N.RejoinCheckDue)
          if N.route == rj then
            N.rejoinCheckDue = { v = version, first = rj.firstStretch, at = GetTime() + N.REJOIN_CHECK_SECONDS,
              cont = cont, offroad = offroad }
          end
        end
      end, true, nil, Failed)
    elseif not (off and shown and N.RerouteHeld(old, px, py, cont, now)) then
      Replan()
    end
    -- (the trip put in a quick order when set, N.OrderNow: the fastest order worked out now, after the way to its first
    -- stop, before the stretches after it)
    if N.orderDue == version then
      N.orderDue = nil
      N.OrderAfter(px, py, cont)
    end
    -- (queued now, or already: what's shown meanwhile, never worked out in the frame as well)
    N.warming = N.route == nil or nil
    return N.route
  end
  -- (in the tests, at once: off the route, back onto it or its walk again first, as in the game)
  -- (whether they're off it asked of Rejoin itself, `onCheck`: Follow here would trim the route and note its floors
  -- before the whole trip's recalculation compares with it, which the tests' at-once path never did)
  local cm0 = N.FC.commit
  -- (this trip's route, shown or kept: only its stray may be held, API 26's N.RerouteHeld; as in the game)
  local shown = old ~= nil and (r == nil or r == old)
  if old and N.REJOIN_FIRST and old.fullFirst and N.RejoinDue(px, py, old) then
    local t0 = ns.PerfStart and ns.PerfStart()
    local rj, why = Rejoin(old, px, py, cont, offroad, N.RejoinFloor(cm0, old), true)
    if t0 and rj then ns.PerfEnd("route calculation", t0) end -- (a recalculation as the whole trip's is)
    local held = not rj and why ~= "on" and shown and N.RerouteHeld(old, px, py, cont, now)
    if why ~= "on" then N.NoteRejoin(rj and why or held and "held" or "full") end
    if rj then
      N.rejoinFailed = nil
      N.CarryCommit(old, rj)
      return Apply(rj, nil, px, py, cont, offroad, now)
    end
    if held then
      N.rejoinFailed = { version, px, py }
      N.route = old
      return old
    end
    if why ~= "on" then N.rejoinFailed = { version, px, py, old.firstStretch } end
    if why == "on" then N.LeashBack() end
  elseif shown and next(N.rerouteHolds) then
    local at = N.OffRouteAt(old, px, py)
    if (not at or at.offRoute) and N.RerouteHeld(old, px, py, cont, now) then
      N.route = old
      return old
    end
    if at and not at.offRoute then N.LeashBack() end
  end
  local t0 = ns.PerfStart and ns.PerfStart()
  local new = Compute(px, py, cont, d, offroad)
  if t0 then ns.PerfEnd("route calculation", t0) end
  return Apply(new, old, px, py, cont, offroad, now)
end
-- (the routing work done in the frame, outside the background's jobs: the stutter watch's, N.RouteWork)
local RouteNow = N.Route
-- A route still waiting on a grid search WorldGrid.WAIT_MAX_SECONDS after its stops were set: worked out again (at most
-- every WAIT_KICK_SECONDS), so the leg's wait is given up and the Router's own walk taken meanwhile (WorldGrid's
-- WaitedTooLong, the search put behind the others). Item 56: nothing asked for the leg again with the player standing
-- still, and the route stayed "Working out the route..." for as long as the search did.
N.WAIT_KICK_SECONDS = 5
-- A route left waiting on nothing: pending (or no route yet, "Working out the route...") with no background job queued
-- and no grid search running for ORPHAN_SECONDS: worked out again (item 80, Kooki3z on 1e503bf8: Orgrimmar to
-- north-west of Astranaar pending 8 minutes, the plan's legs waiting on a search no longer there; a /reload and the same
-- stop settled in seconds). Counted (WorldGrid.stats.orphans) and said in the debug log.
N.ORPHAN_SECONDS = 3
-- A route waiting (pending, or none yet with stops set and routing on) STALL_SECONDS with background work still queued
-- the whole time: the jobs started JOB_STALL_SECONDS or more ago and not done put behind the others (Router's
-- DemoteStalled), looked at again every STALL_SECONDS. Item 283 (1.4.11, Kooki3z 2026-12-10): Mulgore to Skywatcher
-- Plateau and on to Hgarth, "this route wont resolve", the ride check to the first stop done and no route drawn; a
-- /reload settled it, and offline it settles in seconds. The orphan check above never fired: the queue was never empty.
-- Counted (N.stalls), said in the debug log (`route stalled`) and kept for `/agps debug route` (N.lastStall).
N.STALL_SECONDS = 15
N.JOB_STALL_SECONDS = 10
N.stalls = 0
N.lastStall = nil -- { at, waited, moved = { "key", ... } }
N.stallSince = nil -- (the stall watch's: since when the route has waited with work queued)
local waitKickAt, orphanSince
-- Seconds the route has waited so far (pending, or none yet with stops set), or nil: `/agps debug route`'s.
N.waitingSince = nil
function N.RouteWaitSecs()
  return N.waitingSince and GetTime and GetTime() - N.waitingSince or nil
end
local function Idle()
  local R, WG = ns.Router, ns.WorldGrid
  return not (R and R.HasWork and R.HasWork()) and not (WG and (WG.jobCount or 0) > 0)
end
local function KickWait(r)
  local WG = ns.WorldGrid
  if not GetTime then return end
  local now = GetTime()
  -- (no route yet counts only once the roads are built: N.warmingGraph, their build's own frames, isn't waiting)
  local waiting = (r and r.pending) or (not r and N.dest and N.warming and not N.warmingGraph)
  -- (waiting on the background however it came to have no route: the stall watch's, below)
  local stuck = waiting or (not r and N.dest and #N.stops > 0 and not N.paused and not N.noWayGrid
    and not N.warmingGraph)
  if stuck then N.waitingSince = N.waitingSince or now else N.waitingSince = nil end
  if stuck and not Idle() then
    N.stallSince = N.stallSince or now
    local R = ns.Router
    if now - N.stallSince >= N.STALL_SECONDS and R and R.DemoteStalled then
      N.stallSince = now
      local moved = R.DemoteStalled(N.JOB_STALL_SECONDS)
      local keys = {}
      for i, m in ipairs(moved) do keys[i] = m.key end
      N.stalls = N.stalls + 1
      N.lastStall = { at = now, waited = N.RouteWaitSecs(), moved = keys }
      local D = ns.Debug
      if D and D.Log then
        pcall(D.Log, "route stalled", { waited = math.floor(N.RouteWaitSecs() or 0), moved = table.concat(keys, " "),
          jobs = R.JobCount and R.JobCount() or nil, pending = r and r.pending or nil })
      end
    end
  else
    N.stallSince = nil
  end
  if waiting and Idle() then
    orphanSince = orphanSince or now
    if now - orphanSince >= N.ORPHAN_SECONDS and not (waitKickAt and now - waitKickAt < N.WAIT_KICK_SECONDS) then
      waitKickAt, orphanSince = now, nil
      if WG and WG.stats then WG.stats.orphans = (WG.stats.orphans or 0) + 1 end
      local D = ns.Debug
      if D and D.Log then pcall(D.Log, "route orphaned", { pending = r and r.pending or nil, warming = N.warming }) end
      N.Invalidate(true)
      return
    end
  else
    orphanSince = nil
  end
  if not (r and r.pending and WG and WG.StaleWait) or not WG.StaleWait() then return end
  if waitKickAt and now - waitKickAt < N.WAIT_KICK_SECONDS then return end
  waitKickAt = now
  N.Invalidate(true)
end
-- What a route is waiting on, for `/agps route` (item 80c: what we keep asking for): its state, the grid's searches
-- queued (each one's leg, age and nodes), the background jobs, and the counts of waits given up and orphans.
function N.WaitReport()
  local out = {}
  local r, R, WG = N.route, ns.Router, ns.WorldGrid
  local now = GetTime and GetTime() or 0
  out[#out + 1] = string.format("route: %s, %s; stops %d, warming %s, no way %s", r and "shown" or "none",
    r and (r.pending and "pending" or "settled") or "-", #N.stops, tostring(N.warming and true or false),
    tostring(N.noWayGrid and true or false))
  local n = 0
  for key, j in pairs(WG and WG.jobs or {}) do
    n = n + 1
    if n <= 6 then
      out[#out + 1] = string.format("  grid search %s: %.0f s, %s%s", tostring(key), now - (j.since or now),
        j.rush and "fast" or "full", j.rushed and ", waited too long" or "")
    end
  end
  out[#out + 1] = string.format("grid searches: %d queued; background work: %s; waits given up %d, orphans %d",
    n, tostring(R and R.HasWork and R.HasWork() or false), WG and WG.stats and WG.stats.waitedOut or 0,
    WG and WG.stats and WG.stats.orphans or 0)
  return out
end
function N.Route(px, py, cont)
  -- (the next stop's walkable spot and height still looked up in the background (N.LookLater, a few frames): no route
  -- yet, as while one's worked out; then worked out to the stop where it is, as when it was looked up at once)
  local d0 = N.dest
  if d0 and d0.lookLater and not coroutine.running() then
    if not N.lookQueued then N.LookLater() end
    -- (the roads built meanwhile, as a route asked for would: the continent's warm-up, Router.WarmUp)
    local Rt = ns.Router
    local busy = false
    if px and cont and Rt and Rt.WarmUp then -- (as RouteNow's: the stop's continent and this one's underground cities)
      busy = Rt.WarmUp(cont, px, py) or busy
      if d0.cont and d0.cont ~= cont then busy = Rt.WarmUp(d0.cont, d0.x, d0.y) or busy end
      for lvl, l in pairs(ns.CityLevels or {}) do
        if not l.instance and lvl ~= cont and Geo.Base(lvl) == Geo.Base(cont) then busy = Rt.WarmUp(lvl, px, py) or busy end
      end
    end
    -- (said as being worked out meanwhile, "Loading roads 42%" while they build, else "Working out the route...": not
    -- "No way there found" for the few seconds the first stop after a login or /reload took to look up, its tile and
    -- region decoded cold. Kooki3z, 1.4.15: "should be saying its calculating, loading road data, something")
    N.warming, N.warmingGraph = true, busy and true or nil
    return nil
  end
  if coroutine.running() or not debugprofilestop then
    local r = RouteNow(px, py, cont)
    if not coroutine.running() then KickWait(r) end
    N.NoteShown(r) -- (the last settled route: held while the next is worked out, N.Held)
    return r
  end
  local t0 = debugprofilestop()
  local r = RouteNow(px, py, cont)
  N.RouteWork(debugprofilestop() - t0)
  KickWait(r)
  N.NoteShown(r)
  return r
end

-- Once a route is worked out (settled, or 3 s on): walking through a zone too high for the
-- player asks first (GPSFrame's ConfirmRedRoute); no clears the route.
local redChecked, redSeenAt = nil, nil
local redPartial -- (a route still coming in, looked at with this many stretches)
local redAsking -- (RedKey() while asked)
local redYes, redTrip -- (the question's yes, while it's up; the trip it's about, N.trip)
N.redAskBox = nil -- (the box "Keep this route?" was asked in: N.DropLetGoAsks; not a local, Lua's 200)
-- The route the check is about: the stops, and the rides left out of it (a ride removed is a route of its
-- own, checked again: the tram removed, the walk round through Loch Modan asked nothing, 2026-10-01).
local function RedKey()
  local n = 0
  for _ in pairs(N.skipRides or {}) do n = n + 1 end
  return version .. ":" .. n
end
-- Whether "keep this route?" is being asked about it: it isn't drawn or followed until the answer is
-- yes (asked 2026-10-01: the route through the zones showed while the popup asked about it).
function N.RedAsking() return redAsking ~= nil and redAsking == RedKey() end
function N.CheckRedRoute(px, py, cont, now)
  local r = N.route
  local d = N.dest
  local key = RedKey()
  if not r or not d or d.corpse then return end
  -- the way past the other faction's guards much quicker than the safe way (N.HostileSlower): asked first, in one popup
  -- with the zones too high on either way (GPSFrame's ConfirmRisk), the answer kept for the trip (N.AnswerRisk). Asked
  -- 2026-11-14: "If a safe route would 30% longer or more, ask the player if they want to risk going through enemy
  -- territory to save time"; "when routing through multiple higher level zones, just ask in 1 popup"
  local q = N.riskQuestion
  if q and q.key ~= N.RiskKey(d) then q, N.riskQuestion = nil, nil end
  if N.riskAsking and N.riskAsking.key ~= N.RiskKey(d) then N.riskAsking = nil end -- (another trip's, never answered)
  if q and not N.riskAsking and not N.hostileAsking and not N.guardsAsking and not N.ConfirmUp()
      and ns.GPS and ns.GPS.ConfirmRisk then
    N.riskAsking = q
    local asked = ns.GPS.ConfirmRisk(q, function()
      N.riskAsking = nil
      N.AnswerRisk(q, true)
    end, function()
      N.riskAsking = nil
      N.AnswerRisk(q, false)
    end)
    if not asked then N.riskAsking = nil elseif N.riskAsking == q then N.MarkAsked(q) end
    return
  end
  if N.riskAsking or redChecked == key then return end
  -- (the question still up, unanswered, from before a stop was reached or the route worked out again: the same trip's
  -- question, left up and not asked again; asked 2026-11-18, it came up again at every stop of a trip)
  if redAsking and redTrip == N.trip and N.RedAskUp() then
    redAsking, redChecked = key, key
    return
  end
  -- (another of the route's questions up: asked once it's answered, never in its place, N.ConfirmUp)
  if N.hostileAsking or N.guardsAsking or N.ConfirmUp() then return end
  -- (the ride check still running: it may change the route, asked about once it's done; N.Tick asks again)
  if N.RideChecking and N.RideChecking() then return end
  if redSeenAt == nil or redSeenAt[1] ~= key then redSeenAt = { key, now } end
  if r.pending and now - redSeenAt[2] < 3 then return end
  -- (the trip's stretches still coming in, N.StretchesPending: what's in asked about now, the rest once it's all in;
  -- looked at once for each stretch more, not every redraw)
  local partial = N.StretchesPending()
  local look = partial and (key .. ":" .. N.StretchesIn(r)) or nil
  if partial and redPartial == look then return end
  redPartial = look
  local zones = N.RedOnRoute(r, px, py, cont)
  if partial and not zones then return end
  redChecked = key
  if not (zones and ns.GPS and ns.GPS.ConfirmRedRoute) then return end
  redAsking = key
  local trip = N.trip
  redTrip = trip
  -- Yes: kept, and no zone too high is asked about again on this trip (`all`). No: the route cleared when it's the only
  -- stop; a trip of several is kept and not asked again (`no`; the planner still goes round those zones where it can)
  redYes = function()
    redAsking, redYes = nil, nil
    if trip ~= N.trip then return end -- (another trip set meanwhile: not its answer)
    for _, z in ipairs(zones) do N.redOk[z.z] = true end
    N.redOk.all = true
    N.SaveStops()
    if ns.GPS.Redraw then ns.GPS.Redraw() end
  end
  local asked = ns.GPS.ConfirmRedRoute(zones, redYes, function()
    redAsking, redYes = nil, nil
    if trip ~= N.trip then return end
    if #N.stops > 1 then
      N.redOk.no = true
      N.SaveStops()
      ns.Print(L["Trip kept: it goes round zones too high for you where it can, and won't ask again this trip."])
      if ns.GPS.Redraw then ns.GPS.Redraw() end
      return
    end
    N.Clear()
  end)
  if not asked then
    redAsking, redYes = nil, nil
  else
    local box = ns.GPS.confirmBox
    N.redAskBox = box and box.onYes == redYes and box or nil
    if N.redAskBox then N.MarkAsked(nil, trip) end
  end
end
-- Whether the "Keep this route?" question is still up on screen, unanswered (GPS.confirmBox: the yes / no box).
function N.RedAskUp()
  local box = redYes and ns.GPS and ns.GPS.confirmBox
  return (box and box.IsShown and box:IsShown() and box.onYes == redYes) and true or false
end
-- The route's questions let go unanswered (N.AskLetGo: another took their box) no longer waited on: nothing left
-- "asking" with no question to answer (the "?" over the logo, GPSFrame's G.PendingQuestion, goes), each asked again
-- by its own check (N.Tick) once nothing else is up. Returns whether any was dropped.
function N.DropLetGoAsks()
  local gone = false
  if N.AskLetGo(N.hostileAsking) then N.hostileAsking, gone = nil, true end
  if N.AskLetGo(N.riskAsking) then N.riskAsking, gone = nil, true end
  if N.AskLetGo(N.guardsAsking) then N.guardsAsking, gone = nil, true end -- (still paused: the "?" asks again)
  -- ("Keep this route?" taken over: not followed till answered, N.RedAsking; let go, it's asked again)
  local rb = redAsking and redYes and N.redAskBox
  if rb and (rb.answered or rb.onYes ~= redYes or not (rb.IsShown and rb:IsShown())) then
    redAsking, redYes, redChecked, N.redAskBox, gone = nil, nil, nil, nil, true
  end
  return gone
end

-- No route, with rides the player removed from it (N.SkipRide): "Route not possible without" them, put
-- back? (asked 2026-10-01) Yes: back in, the route worked out again; no: the route cleared. Once per change.
N.RED_ASK_TEXT = L["Waiting: keep the route through zones too high for you?"]
local skipAsked
function N.AskSkipped()
  local n = 0
  for _ in pairs(N.skipRides or {}) do n = n + 1 end
  local key = version .. ":" .. n
  if n == 0 or skipAsked == key or not N.dest or not (ns.GPS and ns.GPS.Confirm) then return false end
  skipAsked = key
  local names = {}
  for k in pairs(N.skipRides) do
    if N.skipNames[k] then names[#names + 1] = N.skipNames[k] end
  end
  table.sort(names)
  local what = #names > 0 and table.concat(names, ", ") or L["the rides you removed"]
  return ns.GPS.Confirm(Format(n == 1 and L["Route not possible without %s.\n\nPut it back?"]
    or L["Route not possible without %s.\n\nPut them back?"], what),
    function()
      N.ClearSkippedRides()
      N.SaveStops()
      if ns.GPS.RouteChanged then ns.GPS.RouteChanged() end
    end, function()
      N.Clear()
      if ns.GPS.Follow then ns.GPS.Follow() end
    end)
end

-- How many of the stretches between the stops planned route `r` has (worked out, a way or none).
function N.StretchesIn(r)
  local n = 0
  for i = 2, N.PlannedStops() do
    if r.stretches and r.stretches[i] ~= nil then n = n + 1 end
  end
  return n
end
-- Whether the trip's stretches after the first are still being worked out (the route shown has only some of them).
-- A farming loop's legs still being worked out on the ground (FarmLegs, drawn dashed meanwhile): how many are left and
-- how many the loop has, or nil once every one is in (Kooki3z 2026-12-11, 1/38 stops with half the legs dashed: "while
-- there are legs still being worked out, can we keep the calculating route notification up? this looks done"). The
-- directions keep "Working out the route... 12 of 38 nodes" up (Kooki3z: "nodes", players don't know legs; a node
-- counted once the way into it is in) and the loop's time as an estimate till the last is in;
-- a reroute's new legs bring it back. FarmLegs' FL.Unrouted: counted again only when a leg lands or the stops change.
function N.LoopLegsPending()
  local FL = ns.FarmLegs
  if not (N.loop and FL and FL.Unrouted and #N.stops > 1) then return nil end
  local left = FL.Unrouted(2)
  if not left or left <= 0 then return nil end
  return left, #N.stops
end

function N.StretchesPending()
  return not N.degraded and LaterMissing() and N.route ~= nil and N.route.version == version and not N.route.flying
end

-- Keep route `old` instead of the recalculated `new`? When `new` is clearly longer (the
-- whole trip, rides counted at walking speed) and either still provisional or `old` hasn't
-- been kept for KEEP_SECONDS yet. (The caller also checks the player is still on `old`.)
-- A provisional route (a terrain search still running: straight across meanwhile) never
-- stays over a worked-out one, nor replaces one: standing still, the refresh's search made
-- a straight line over the hills each time and kept it, shorter than the roads.
function N.KeepOld(old, new, walk, now)
  if old.pending and not new.pending then return false end
  if new.pending and not old.pending then return true end
  -- (both provisional, world routing's stand-ins: its quick sketch over the straight line with none, whatever their
  -- yards, and never the line back over a sketch; 1.4.3, Router.GridWaiting)
  if old.pending and new.pending then
    local oldLine, newLine = N.UnknownLine(old), N.UnknownLine(new)
    if oldLine and not newLine and N.Sketched(new) then return false end
    if newLine and not oldLine and N.Sketched(old) then return true end
  end
  -- (more of the trip's stretches in it than the one shown, the trip's first route coming in a stretch at a time: its
  -- yards aren't the same trip's)
  if N.StretchesIn(new) > N.StretchesIn(old) then return false end
  local function cost(r) return (r.totalYards or 0) + (r.totalRide or 0) * walk end
  if cost(new) <= cost(old) * LONGER_SHARE + LONGER_YD then return false end
  return new.pending or now - (old.keptSince or now) < KEEP_SECONDS
end

-- Whether route `r` shows world routing's straight line for a walk it has no sketch for yet (a part's `unknown`), or a
-- quick sketch (`sketch`): Router.GridWaiting.
function N.UnknownLine(r)
  for _, p in ipairs(r and r.parts or {}) do
    if p.unknown then return true end
  end
  return false
end
function N.Sketched(r)
  for _, p in ipairs(r and r.parts or {}) do
    if p.sketch then return true end
  end
  return false
end

-- Background terrain searches finished (GPSFrame pumps them): `fixed` when one was for a
-- leg between fixed points (the stops), else they were from the player's position.
function N.SearchDone(fixed)
  if fixed and not N.degraded then -- (cut back to the first stop: the stretches after it not redone, N.degraded)
    N.Invalidate(true)
  else
    searchDirty = true -- see SEARCH_RECALC_SECONDS
  end
end

-- Recompute the route on the next request (e.g. a background terrain search finished);
-- `all`: the legs between stops too (otherwise only the way from the player).
-- `fresh`: something the player changed (an option): the new route applies right away,
-- without comparing it with the current one (see KeepOld).
function N.Invalidate(all, fresh)
  local why = fresh == true and "worked out afresh (settings, rides or roads changed)"
    or fresh == "costs" and "the planned costs changed" or fresh and ("afresh: " .. tostring(fresh))
    or all == false and "the way from the player" or "the whole trip (a search done)"
  local at = N.InvalidateCaller()
  N.NoteRebuild(at and (why .. " at " .. at) or why)
  -- (afresh: the options, the flights or teleports known, the roads changed: that route is routed again even while an
  -- addon holds its stray's recalculation, API 26's N.RerouteHeld. A search done (no `fresh`) isn't that: held still)
  if fresh then N.leashFresh, N.leashStray = true, nil end
  N.route = nil -- (kept stays, to compare the recalculation with)
  if all ~= false then later.done, later.redos = {}, nil end -- redone a few a frame; shown until replaced
  if fresh then pairCosts, pairCount = {}, 0 end
  -- (fresh == "costs": the planned costs only, the ride check's answers kept: "Take it?" -> No, item 63b)
  if fresh == true then
    kept, rideCheck, ridePlan, rideLast, N.noWalk, N.walkKept, rideSpot, N.rideScale = nil, {}, {}, {}, {}, {}, {}, {}
    N.rideWalkKnown = {}
    N.weighedYards = setmetatable({}, { __mode = "k" }) -- (the walls or the water banned changed: weighed again)
  end
  if fresh == "costs" then kept, N.noWalk, N.walkKept = nil, {}, {} end
  if all ~= false then legMemo, legMemoN = {}, 0 end
end

-- Reorder the stops into the fastest order from (px, py) (default: the player's
-- position), by planned travel time (transports included): every order for up to 7
-- stops, nearest-first improved by 2-opt beyond that. `onlyIfFaster`: keep the current
-- order unless the best one is clearly faster (REORDER_GAIN). Returns whether it changed.
N.REORDER_GAIN_SECONDS, N.REORDER_GAIN_SHARE = 15, 0.10
-- A trip set in the game (1.4.0: the way to its first stop drawn first, N.Route): put in order at once by a quick
-- estimate (OrderStops' "quick": the times already known, else straight lines; every rule the same), then the fastest
-- order worked out in the background after the way to its first stop (N.OrderAfter, OrderStops' "after", pausing between
-- its plans). The same first stop: the order behind it changed in place, the stretches after it worked out again, the
-- route shown meanwhile. Another one: the trip set again in that order, the route shown kept on the map until the new
-- one's in (no "Working out the route..." between). In the tests (Router.SYNC_WALKS), the full order at once, as before.
N.QUICK_OTHER_LEVEL_YD = 6000 -- (quick estimate: a stop on another continent, about this far)
function N.OrderNow()
  local R = ns.Router
  if R.WARM and not R.SYNC_WALKS and N.FIRST_STOP_FIRST then
    N.OrderStops(nil, nil, nil, nil, "quick")
    N.orderDue = version
    return
  end
  N.OrderStops()
end
function N.OrderAfter(px, py, cont)
  local v = version
  ns.Router.Background("order:" .. v, function()
    if version ~= v then return false end
    return N.OrderStops(px, py, cont, nil, "after")
  end)
end
N.PART_ROUNDS = 3 -- a quest's area in parts: rounds of choosing the parts, then the order again
N.PART_GAIN_SECONDS = 5 -- ... another part only when it saves at least this much
-- The quest route ordered by level (players' request relayed by Kooki3z 2026-11-21: "Be able to prioritize quests by
-- level (i.e. prefer lower level or quests that are about to turn grey)"; `questLevelOrder`, Options > Routing > Quest
-- Route): each quest route stop gets a band, and N.OrderStops visits the bands in turn, the stops of each in the fastest
-- order (from where the band before ended). Bands, not a strict sort by level: a strict sort zigzags across the map for
-- a level's difference, while within a band the route is as fast as ever. "low": bands of LEVEL_BAND levels from the
-- lowest quest's up. (About to turn gray first, "gray": removed, item 197, Kooki3z 2026-12-01.)
-- A turn-in counts at its quest's level (its reward shrinks the same way). Stops with no level known (not a quest's,
-- or the log doesn't say) have no band and go wherever is fastest. Nil when the option is off or no stop has a band.
N.LEVEL_BAND = 3
-- (also the Quest Route button's right-click toggle: Lowest level first; QuestWays.lua)
function N.QuestLevelOrder()
  local st = ns.settings and ns.settings.gps
  local v = st and st.questLevelOrder
  return v == "low" and v or nil
end
function N.QuestBands(stops)
  local mode = N.QuestLevelOrder()
  local Lay = ns.Layers
  if not (mode and Lay and Lay.QuestLevel) then return nil end
  local levels, low = {}, nil
  for i, d in ipairs(stops) do
    -- (a quest to pick up: its level in Questie's data, Layers.PickupStops; the log hasn't it)
    local lvl = d.questRoute and d.quest and (d.questLevel or Lay.QuestLevel(d.quest))
    if lvl then
      levels[i] = lvl
      low = math.min(low or lvl, lvl)
    end
  end
  if not low then return nil end
  local bands = {}
  for i, lvl in pairs(levels) do
    bands[i] = math.floor((lvl - low) / N.LEVEL_BAND)
  end
  return bands
end

-- A level gained (Kooki3z 2026-11-21: a level-up should re-sort the quest route by level too): quests picked up or
-- finished at the new level change the bands, so a quest route ordered by level is put in order again
-- from here, the same way as after a turn-in (N.reorderDue, N.MaybeReorder). True when a reorder is due.
function N.OnLevelUp()
  -- (the next level's elite areas made ahead, Router's WarmNextElites: ready for the next level-up)
  if ns.Router and ns.Router.WarmNextElitesLater then ns.Router.WarmNextElitesLater() end
  if not N.QuestLevelOrder() or #N.stops < 2 or not N.OnQuestRoute() then return false end
  N.reorderDue = true
  return true
end

-- The fastest order of stops 2..n+1 from 1 (OrderStops' up to 7 stops): `cost[i][j]` the seconds from i to j (none
-- below 0), `ok(j, used)` whether j may come next. Returns the order (a list of the stops' indexes) and its seconds;
-- of orders as fast, the first trying them all in turn finds.
function N.BestOrder(n, cost, ok)
  local best, bestT
  -- (each order's time summed as it's made, `t` so far from `prev`, and the least the stops left can add, `rest`:
  -- each one's cheapest way in from anywhere. An order that can't beat the best found is dropped there, its rest
  -- never tried; before any is found, one that can't beat `bound`, the nearest stop each time (as the rules let it).
  -- The sums are total()'s, the same additions in the same order, no time is below 0, and a drop leaves a margin
  -- (`slack`), so the order chosen is the one trying them all chose (none found: tried again without the bound).
  -- Kooki3z 2026-12-13: a quest finished on a quest route of 7 stops tried all 5,040 orders in the frame, a hitch
  -- of tens of ms on a slow PC)
  local function slack(v) return v + math.abs(v) * 1e-9 + 1e-9 end
  local bound
  do
    local u, prev, t = {}, 1, 0
    for _ = 1, n do
      local pick
      for j = 2, n + 1 do
        if not u[j] and ok(j, u) and (not pick or cost[prev][j] < cost[prev][pick]) then
          pick = j
        end
      end
      if not pick then t = nil break end
      u[pick], t, prev = true, t + cost[prev][pick], pick
    end
    bound = t and slack(t)
  end
  local minIn, rest0 = {}, 0
  for j = 2, n + 1 do
    local m = math.huge
    for i = 1, n + 1 do
      if i ~= j and cost[i][j] < m then m = cost[i][j] end
    end
    minIn[j], rest0 = m, rest0 + m
  end
  local order, used = {}, {}
  local function perm(k, prev, t, rest)
    if k > n then
      if not bestT or t < bestT then best, bestT = { unpack(order) }, t end
      return
    end
    local cap = bestT and slack(bestT) or bound
    for j = 2, n + 1 do
      if not used[j] then
        local t2 = t + cost[prev][j]
        local r2 = rest - minIn[j]
        -- (`r2` NaN, a stop with no way in: dropped by `t2` alone)
        if not (cap and (t2 + r2 > cap or t2 > cap)) and ok(j, used) then
          used[j], order[k] = true, j
          perm(k + 1, j, t2, r2)
          used[j] = false
        end
      end
    end
  end
  perm(1, 1, 0, rest0)
  if not best then
    bound = nil
    perm(1, 1, 0, rest0)
  end
  return best, bestT
end

function N.OrderStops(px, py, cont, onlyIfFaster, mode)
  local n = #N.stops
  local v0 = version
  if n < 2 then return false end
  if N.ListedOrder() then return false end -- (a trip in its listed order: never, whoever asks)
  if N.stops[1].corpse then return false end -- your body stays first (corpse run)
  if not px then px, py, cont = Geo.PlayerWorld() end
  cont = N.PlayerLevel(cont)
  if not px then return end
  local _, walk = N.Speeds()
  local pts = { { x = px, y = py, cont = cont } }
  for i, d in ipairs(N.stops) do pts[i + 1] = d end
  -- seconds from a to b (`fromPlayer`: a is the player, not remembered)
  local function Secs(a, b, fromPlayer)
    local d = a.cont == b.cont and math.sqrt((a.x - b.x) ^ 2 + (a.y - b.y) ^ 2)
    if d and d <= N.ORDER_WALK_YD then
      return d * N.WALK_FACTOR / walk -- close by: walked (what the plan would say)
    end
    -- between two stops the time doesn't change: remembered (not from the player)
    local key = not fromPlayer and string.format("%d:%.0f:%.0f>%d:%.0f:%.0f@%.2f", a.cont, a.x, a.y, b.cont, b.x, b.y, walk)
    local secs = key and pairCosts[key]
    if not secs and mode == "quick" then -- (straight, another continent's stop about QUICK_OTHER_LEVEL_YD away)
      return (d or N.QUICK_OTHER_LEVEL_YD) * N.WALK_FACTOR / walk
    end
    if not secs then
      if mode == "after" and ns.Router.Breathe then ns.Router.Breathe(1, 1) end -- (a pause between its plans)
      secs = select(2, N.Plan(a.cont, a.x, a.y, walk, b)) or math.huge
      if key then
        if pairCount > 20000 then pairCosts, pairCount = {}, 0 end
        pairCosts[key], pairCount = secs, pairCount + 1
      end
    end
    return secs
  end
  -- (a quest stop whose area is in parts, Layers.QuestAreaSpots: at the part it was last given; N.ChooseParts)
  for i = 2, n + 1 do
    local d = pts[i]
    if d.parts and d.partAt then
      local q = d.parts[d.partAt]
      if q then pts[i] = setmetatable({ x = q.x, y = q.y, cont = q.cont }, { __index = d }) end
    end
  end
  local cost = {}
  local function Fill()
    for i = 1, n + 1 do
      cost[i] = {}
      for j = 2, n + 1 do
        cost[i][j] = i ~= j and Secs(pts[i], pts[j], i == 1) or 0
      end
    end
  end
  Fill()
  local function total(order)
    local t, prev = 0, 1
    for _, j in ipairs(order) do t, prev = t + cost[prev][j], j end
    return t
  end
  -- (stops down in a city keep their order among themselves: N.KeepCityOrder)
  local kept, keptList = {}, {}
  for j = 2, n + 1 do
    if N.CityKept(pts[j]) then
      kept[j] = true
      keptList[#keptList + 1] = j
    end
  end
  local function inTurn(j, used) -- (a kept stop only after the kept ones placed before it)
    if not kept[j] then return true end
    for _, e in ipairs(keptList) do
      if e == j then return true end
      if not used[e] then return false end
    end
    return true
  end
  -- (a quest's turn-in after its objectives' stops; the level bands in turn, N.QuestBands)
  local band = {}
  for i, b in pairs(N.QuestBands(N.stops) or {}) do band[i + 1] = b end
  local needs = {} -- [j] = { k, ... }: stops that must come before j
  for j = 2, n + 1 do
    local d = N.stops[j - 1]
    for k = 2, n + 1 do
      local e = N.stops[k - 1]
      if k ~= j and ((d.turnin and d.quest and e.quest == d.quest and not e.turnin)
          or (band[j] and band[k] and band[k] < band[j])) then
        needs[j] = needs[j] or {}
        needs[j][#needs[j] + 1] = k
      end
    end
  end
  local function ready(j, used)
    for _, k in ipairs(needs[j] or {}) do
      if not used[k] then return false end
    end
    return true
  end
  -- (a run of the order that can be turned round: none of its stops must come before another of them)
  local function canFlip(order, a, b)
    for x = a, b do
      for _, k in ipairs(needs[order[x]] or {}) do
        for y = a, b do
          if order[y] == k then return false end
        end
      end
    end
    return true
  end
  local best, bestT
  local function Order()
    if n <= 7 then
      best, bestT = N.BestOrder(n, cost, function(j, used) return inTurn(j, used) and ready(j, used) end)
    else
      best = {}
      local used, prev = {}, 1
      for k = 1, n do
        local pick
        for j = 2, n + 1 do
          if not used[j] and ready(j, used) and (not pick or cost[prev][j] < cost[prev][pick]) then pick = j end
        end
        for j = 2, n + 1 do -- (never: the rules have no loop; any stop left, should one)
          if not pick and not used[j] then pick = j end
        end
        used[pick], best[k], prev = true, pick, pick
      end
      -- 2-opt: reverse a run of stops where that shortens the trip. Times one way and back
      -- are about the same, so each try costs just the two ends (averaged both ways).
      local function S(i, j)
        if not j then return 0 end -- after the last stop: nothing
        if i == 1 then return cost[1][j] end -- from the player
        return (cost[i][j] + cost[j][i]) / 2
      end
      local improved, passes = true, 0
      while improved and passes < 50 do
        improved, passes = false, passes + 1
        for a = 1, n - 1 do
          for b = a + 1, n do
            local before = a > 1 and best[a - 1] or 1
            local after = best[b + 1]
            local delta = S(before, best[b]) + S(best[a], after) - S(before, best[a]) - S(best[b], after)
            if delta < -1e-6 and canFlip(best, a, b) then
              for k = 0, math.floor((b - a) / 2) do best[a + k], best[b - k] = best[b - k], best[a + k] end
              improved = true
            end
          end
        end
      end
      -- (the stops down in a city back in their order, in the places they got)
      local k = 0
      for i, j in ipairs(best) do
        if kept[j] then
          k = k + 1
          best[i] = keptList[k]
        end
      end
      bestT = total(best)
    end
  end
  Order()
  -- A quest's area in parts (asked 2026-11-07: led to its north part while another part was by the next quest's stop):
  -- each such stop at the part costing least put in where it fits best in that order, then the order
  -- again, until nothing changes (a few rounds at most)
  local moved, partWas = false, {}
  for j = 2, n + 1 do partWas[j] = N.stops[j - 1].partAt end
  for _ = 1, mode == "quick" and 0 or N.PART_ROUNDS do
    local changed = false
    for k, j in ipairs(best) do
      local d = N.stops[j - 1]
      if d.parts then
        -- (each part where it fits best in the order without this stop: the cheapest place to put it in, asked
        -- 2026-11-08: Fruit of the Sea's south part was by WANTED: Murkdeep! at the route's far end, but weighed only
        -- between its neighbors up north the north part won)
        local rest = {}
        for k2, j2 in ipairs(best) do if k2 ~= k then rest[#rest + 1] = j2 end end
        local function fit(p)
          local t
          for at = 0, #rest do
            local prev, nxt = at > 0 and rest[at] or 1, rest[at + 1]
            local c = Secs(pts[prev], p, prev == 1) + (nxt and Secs(p, pts[nxt]) - cost[prev][nxt] or 0)
            if not t or c < t then t = c end
          end
          return t
        end
        local pick, pickT = nil, fit(pts[j]) - N.PART_GAIN_SECONDS
        -- (the nearest few by straight line weighed, N.PartShortlist: each part from the player is a plan of its own)
        local function straight(p) -- (where it fits best in the order by straight line)
          local t
          for at = 0, #rest do
            local prev, nxt = at > 0 and pts[rest[at]] or pts[1], rest[at + 1] and pts[rest[at + 1]]
            local c = N.StraightYd(prev, p) + (nxt and N.StraightYd(p, nxt) - N.StraightYd(prev, nxt) or 0)
            if not t or c < t then t = c end
          end
          return t
        end
        for _, m in ipairs(N.PartShortlist(d.parts, nil, nil, straight)) do
          local q = d.parts[m]
          local t = fit(q)
          if t < pickT then pick, pickT = m, t end
        end
        if pick and pick ~= d.partAt then
          local q = d.parts[pick]
          pts[j] = setmetatable({ x = q.x, y = q.y, cont = q.cont }, { __index = d })
          d.partAt = pick
          changed, moved = true, true
        end
      end
    end
    if not changed then break end
    Fill()
    Order()
  end
  if mode == "after" and version ~= v0 then return false end -- (the stops changed while it was worked out)
  local same = true
  for k, j in ipairs(best) do if j ~= k + 1 then same = false end end
  if same and not moved then return false end
  if onlyIfFaster then
    local current = {}
    for k = 1, n do current[k] = k + 1 end
    local now = total(current)
    if bestT > now - math.max(N.REORDER_GAIN_SECONDS, now * N.REORDER_GAIN_SHARE) then
      for j = 2, n + 1 do N.stops[j - 1].partAt = partWas[j] end -- (the parts as they were too)
      return false
    end
  end
  local ordered = {}
  for k, j in ipairs(best) do
    local d = N.stops[j - 1]
    if d.parts and d.partAt then -- (at the part chosen: the stop itself moved there, its floor no longer known)
      local q = d.parts[d.partAt]
      if d.x ~= q.x or d.y ~= q.y then d.x, d.y, d.cont, d.z, d.inPart = q.x, q.y, q.cont, nil, true end
    end
    ordered[k] = d
  end
  if mode == "after" then
    if ordered[1] == N.stops[1] and not moved then
      -- (the same first stop: the order behind it changed, its stretches worked out again, the route shown meanwhile)
      N.stops = ordered
      later = { key = later.key, done = {} }
      N.Invalidate(true)
      Save()
      return true
    end
    local shown = N.route -- (OrderStops' own `kept` is the city's stops)
    N.stops = ordered
    Changed()
    if shown and not shown.flying then
      -- (another first stop: the route shown stays until the new trip's is in, worked out at once: N.Route)
      N.route, N.routeTime = shown, -math.huge
    end
    return true
  end
  N.stops = ordered
  Changed()
  return true
end

-- A quest's area in more than one part (1.4.12, Kooki3z, Stranglethorn Vale, one quest's areas west of Nesingwary's
-- Expedition and by Kurzen's Compound: "these 2 areas are the same quest but routing only goes to the quest icon, we
-- need to consider either area that is closest"): any stop for an open quest (the map's quest icon clicked, the quest
-- log's double-click, Quest Route, another addon's quest stop) goes to the part of its area that costs least from
-- where the route reaches it (the trip planner's seconds, N.Plan, as the stops' order weighs them), not to the icon.
-- * Its parts read from the traced areas (Layers.QuestAreaSpots, worked out once per change of them), so a route asked
--   for before the areas were traced, or one whose area changed (an objective done there), gets them once they are.
--   An area not traced yet (after a /reload, the map not drawn there) keeps the parts the stop had.
-- * Looked at again only when it matters: the stops or the areas changed, or the player went PART_REPICK_YD on since
--   the last look, and never more often than every PART_REPICK_GAP seconds (N.CheckQuestParts, every PART_LOOK_EVERY
--   seconds from N.Tick: no table made between). Another part only when it saves PART_GAIN_SECONDS, so no flip-flop.
-- * The nearest PART_SHORTLIST parts by straight line weighed (N.PartShortlist): a plan each, in the background.
-- * A stop moved into a part (`inPart`) whose part is gone, its quest still open: moved into what's left of the area.
-- * Several stops: the first PART_PICK_STOPS, each between the stops before and after it (the order kept; the order
--   itself and the parts together are N.OrderStops'). Not a farming loop's nodes, a turn-in, a dungeon's way in, a
--   guide's step (the guide says where), nor while flying.
N.PART_LOOK_EVERY = 1
N.PART_REPICK_YD = 120
N.PART_REPICK_GAP = 6
N.PART_SHORTLIST = 3
N.PART_PICK_STOPS = 3
N.partLook = { at = -math.huge } -- (the last look: when, the stops' version, Layers.areaGen, where the player was)
-- (a stop whose parts are its quest's area's: not a turn-in, a dungeon's way in, a guide's step or a corpse)
function N.PartsStop(d)
  return d and d.quest and not d.turnin and not d.pickup and not d.dungeon and not d.corpse and not d.guideStep
    and not d.areaFallback and true or false
end
-- Straight-line yards from p to q (another continent's: far, 1e7).
function N.StraightYd(p, q)
  if not (p and q) then return 0 end
  if p.cont ~= q.cont then return 1e7 end
  return math.sqrt((p.x - q.x) ^ 2 + (p.y - q.y) ^ 2)
end
-- The parts' indexes nearest by straight line (from `a`, on to `b` if given; or by `score(part)`), PART_SHORTLIST of
-- them at most.
function N.PartShortlist(parts, a, b, score)
  local n = #parts
  local out = {}
  for m = 1, n do out[m] = m end
  if n <= N.PART_SHORTLIST then return out end
  local far = {}
  for m = 1, n do far[m] = score and score(parts[m]) or (N.StraightYd(a, parts[m]) + N.StraightYd(parts[m], b)) end
  table.sort(out, function(i, j) return far[i] < far[j] end)
  for m = n, N.PART_SHORTLIST + 1, -1 do out[m] = nil end
  return out
end
-- Seconds from a to b by the trip planner (as N.OrderStops weighs them); math.huge with no way.
function N.PartSecs(a, b, walk)
  if not (a and b) then return 0 end
  local secs = select(2, N.Plan(a.cont, a.x, a.y, walk, b))
  return secs or math.huge
end
function N.SameParts(a, b)
  if a == b then return true end
  if not (a and b) or #a ~= #b then return false end
  for m = 1, #a do
    if a[m].x ~= b[m].x or a[m].y ~= b[m].y or a[m].cont ~= b[m].cont then return false end
  end
  return true
end
-- The stops' parts read again from the traced areas. True when any stop's parts changed (or it was moved).
function N.RefreshQuestParts()
  local Lay = ns.Layers
  if not (Lay and Lay.QuestAreaSpots and Lay.QuestAreaKnown) then return false end
  local changed, moved = false, false
  for _, d in ipairs(N.stops) do
    if N.PartsStop(d) and (Lay.QuestAreaKnown(d.quest) or Lay.QuestAreaHidden(d.quest)) then
      local parts = Lay.QuestAreaSpots(d.quest)
      if not N.SameParts(parts, d.parts) then
        changed = true
        d.parts, d.partAt = parts, nil
        for m, q in ipairs(parts or {}) do
          if q.cont == d.cont and q.x == d.x and q.y == d.y then d.partAt = m end
        end
      end
      -- (moved into a part that's gone, its objective done there: into what's left of its area, the biggest part)
      if d.inPart and not d.partAt and N.QuestActive(d.quest) and not Lay.AreaContains(d.quest, d.cont, d.x, d.y) then
        local left = Lay.QuestAreaSpots(d.quest, true)
        local q = left and left[1]
        if q then
          d.x, d.y, d.cont, d.z, d.zSource, d.guessZ, d.groundZ, d.snapped = q.x, q.y, q.cont, nil, nil, nil, nil, nil
          d.partAt = d.parts and 1 or nil
          moved = true
        end
      end
    end
  end
  if moved then
    Changed()
  elseif changed then
    Save()
  end
  return changed or moved
end
-- The first few stops with parts each at its part costing least from the stop before (the player for the first) and
-- on to the stop after. True when a stop moved (the route worked out again, the one shown kept meanwhile).
function N.PickParts(px, py, cont)
  local n = #N.stops
  if n == 0 or N.loop then return false end
  local _, walk = N.Speeds()
  local here = { x = px, y = py, cont = cont }
  local first
  for i = 1, math.min(n, N.PART_PICK_STOPS) do
    local d = N.stops[i]
    local parts = d.parts
    if N.PartsStop(d) and parts and #parts > 1 then
      local prev, nxt = i == 1 and here or N.stops[i - 1], N.stops[i + 1]
      local function Cost(p) return N.PartSecs(prev, p, walk) + (nxt and N.PartSecs(p, nxt, walk) or 0) end
      local pick, pickT = nil, Cost(d) - N.PART_GAIN_SECONDS
      for _, m in ipairs(N.PartShortlist(parts, prev, nxt)) do
        local q = parts[m]
        if q.x ~= d.x or q.y ~= d.y or q.cont ~= d.cont then
          local t = Cost(q)
          if t < pickT then pick, pickT = m, t end
        end
      end
      if pick then
        local q = parts[pick]
        d.x, d.y, d.cont, d.z, d.zSource, d.guessZ, d.groundZ, d.snapped = q.x, q.y, q.cont, nil, nil, nil, nil, nil
        d.partAt, d.inPart = pick, true
        first = first or i
      end
    end
  end
  if not first then return false end
  local shown = N.route
  Changed()
  if shown and not shown.flying then N.route, N.routeTime = shown, -math.huge end -- (shown till the new one's in)
  N.partLook.v = version -- (its own change: not looked at again for it)
  return true
end
-- Every PART_LOOK_EVERY seconds (N.Tick): the parts read again when the areas or the stops changed, and picked again
-- when that, or the player's PART_REPICK_YD on, and PART_REPICK_GAP seconds since the last pick.
function N.CheckQuestParts(now)
  now = now or GetTime()
  local pl = N.partLook
  if now - pl.at < N.PART_LOOK_EVERY then return false end
  pl.at = now
  if N.loop or N.paused or #N.stops == 0 or not ns.Layers then return false end
  local gen = ns.Layers.areaGen or 0
  local due = false
  if pl.gen ~= gen or pl.rv ~= version then
    pl.gen, pl.rv = gen, version
    due = N.RefreshQuestParts()
  end
  if pl.v ~= version then due = true end
  local px, py, pc = Geo.PlayerWorld()
  if not px then return false end
  pc = N.PlayerLevel(pc)
  if not due and pl.x and (pl.cont ~= pc or (px - pl.x) ^ 2 + (py - pl.y) ^ 2 >= N.PART_REPICK_YD ^ 2) then
    due = true
  end
  if not due or now - (pl.pickAt or -math.huge) < N.PART_REPICK_GAP then return false end
  local any = false
  for i = 1, math.min(#N.stops, N.PART_PICK_STOPS) do
    local d = N.stops[i]
    if N.PartsStop(d) and d.parts and #d.parts > 1 then any = true end
  end
  pl.v, pl.x, pl.y, pl.cont = version, px, py, pc
  if not any then return false end
  if (ns.Taxi and ns.Taxi.Current and ns.Taxi.Current()) or (UnitOnTaxi and UnitOnTaxi("player")) then return false end
  pl.pickAt = now
  pl.picks = (pl.picks or 0) + 1
  local R = ns.Router
  if R.WARM and not R.SYNC_WALKS and R.Background then
    local v = version
    R.Background("parts", function()
      if version ~= v then return false end
      return N.PickParts(px, py, pc)
    end)
    return true
  end
  N.PickParts(px, py, pc)
  return true
end

-- While traveling with several stops (fastest order on): every REORDER_EVERY seconds, and
-- after moving a bit, visit the stops in a new order if that has become clearly faster
-- (e.g. heading for stop 2 first). Not while flying.
local REORDER_EVERY, REORDER_MOVED_YD = 8, 30
local reorderAt, reorderX, reorderY = 0, nil, nil
-- A quest route's stop gone (reached, done, removed; asked 2026-11-07: "the route should be recalculated with that quest
-- removed and the next one and so on"): the stops left put in the fastest order again from here, and their quest
-- areas' parts chosen again (OrderStops), whatever their number, until the next Quest Route (N.reorderDue).
function N.MaybeReorder(px, py, cont)
  local due = N.reorderDue
  N.reorderDue = nil
  if N.degraded then -- (cut back to the first stop: the order kept, looked at again once recovered)
    N.reorderDue = due
    return false
  end
  if N.loop or N.keepOrder or #N.stops < 2 or not (ns.settings and ns.settings.gps.fastestOrder) or N.KeepCityOrder() then
    return false
  end
  if ns.Taxi and ns.Taxi.Current and ns.Taxi.Current() then
    N.reorderDue = due -- (after the flight)
    return false
  end
  if due and N.OnQuestRoute() then
    reorderAt, reorderX, reorderY = GetTime(), px, py
    if ns.Router.WARM and not ns.Router.SYNC_WALKS then
      local v = version
      ns.Router.Background("reorder", function()
        if version ~= v then return false end
        return N.OrderStops(px, py, cont)
      end)
      return false
    end
    return N.OrderStops(px, py, cont)
  end
  -- a long list (an imported guide) was put in order once, from where it was imported:
  -- redoing that on the way would be a long pause for little gain
  if #N.stops > N.PLAN_AHEAD then return false end
  if ns.Taxi and ns.Taxi.Current and ns.Taxi.Current() then return false end
  local now = GetTime()
  if now - reorderAt < REORDER_EVERY then return false end
  if reorderX and (px - reorderX) ^ 2 + (py - reorderY) ^ 2 < REORDER_MOVED_YD ^ 2 then return false end
  reorderAt, reorderX, reorderY = now, px, py
  -- In the game, in the background: the plans from the player aren't remembered (they move with them), and
  -- planning them in the frame on every reorder look was the sweeps' last 50 to 100 ms frames (2026-10-07).
  -- OrderStops reads the stops as they are when the job runs, and does nothing if they changed since.
  if ns.Router.WARM and not ns.Router.SYNC_WALKS then
    local v = version
    ns.Router.Background("reorder", function()
      if version ~= v then return false end
      return N.OrderStops(px, py, cont, true)
    end)
    return false
  end
  return N.OrderStops(px, py, cont, true)
end

-- The route's points converted into continent `view`'s coordinates:
-- calls fn(x1, y1, x2, y2, kind, stop) per segment (stop: index of the stop that part of
-- the route leads to). Returns the last point (the destination).
function N.EachSegment(route, view, fn)
  local lx, ly
  for _, part in ipairs(route.parts or {}) do
    local px, py
    for i = 1, #part.pts, 2 do
      local x, y = Geo.ToContinent(part.cont, part.pts[i], part.pts[i + 1], view)
      if not x then break end
      if px then fn(px, py, x, y, part.kinds[(i - 1) / 2], part.stop, part.cont) end
      px, py = x, y
    end
    lx, ly = px or lx, py or ly
  end
  return lx, ly
end

-- The next transport on the route: row, boarding side, and whether the player is at its dock.
local function NextRide(route, px, py)
  if not route or not route.legs then return nil end
  for i, leg in ipairs(route.legs) do
    if leg.ride then
      local t, from = leg.ride, leg.from
      local bx, by = from == 1 and t[2] or t[5], from == 1 and t[3] or t[6]
      local atDock = i <= 2 and math.sqrt((px - bx) ^ 2 + (py - by) ^ 2) <= N.DOCK_YD
      return t, from, atDock
    end
  end
  -- (a stop in a dungeon the player isn't in: the route ends at its portal, N.OutsideInstances)
  local inside = route.firstStretch and route.firstStretch.inside
  local t = inside and inside.ride
  if t then
    local bx, by = inside.from == 1 and t[2] or t[5], inside.from == 1 and t[3] or t[6]
    return t, inside.from, #route.legs <= 1 and math.sqrt((px - bx) ^ 2 + (py - by) ^ 2) <= N.DOCK_YD
  end
end

-- The teleport to use now: the route's first step (the hearthstone, a teleport, an engineer's
-- teleporter), from where the player stands; else nil. What GPSFrame's use button uses.
function N.UseNow()
  local r = N.route
  local leg = r and not r.flying and r.legs and r.legs[1]
  if leg and leg.ride and leg.ride.use and (leg.ride.item or leg.ride.spell) then return leg.ride end
end

---------------------------------------------------------------------------
-- Speeds
---------------------------------------------------------------------------

local lastRun = DEFAULT_RUN -- the plain run speed: on foot, no speed ability on (items and the Speed stat in it)
local plainSeen -- (lastRun was seen, not guessed)

-- Movement abilities (not items): the spell, the share of the run speed it adds, talents adding
-- more (their spells by rank, `per` rank), and whether it only works outdoors. A known one's
-- time is shown beside walking; while it's on, it's the walking speed. Its speed is learned
-- the first time it's seen on (the server's own numbers), else estimated from these.
N.MOVE_ABILITIES = {
  { spell = 783, add = 0.40, outdoors = true },   -- Travel Form (druid)
  { spell = 2645, add = 0.40, outdoors = true },  -- Ghost Wolf (shaman)
  { spell = 768, add = 0, talent = { 17002, 24866 }, per = 0.15, outdoors = true }, -- Cat Form, with Feline Swiftness
  { spell = 5118, add = 0.30, talent = { 19559, 19560 }, per = 0.03 },  -- Aspect of the Cheetah (Pathfinding)
  { spell = 13159, add = 0.30, talent = { 19559, 19560 }, per = 0.03 }, -- Aspect of the Pack (Pathfinding)
}

local function Known(spell)
  if IsPlayerSpell then
    local ok, v = pcall(IsPlayerSpell, spell)
    if ok and v then return true end
  end
  if IsSpellKnown then
    local ok, v = pcall(IsSpellKnown, spell)
    if ok and v then return true end
  end
  return false
end

-- A talent's rank: its rank spells known, else found by name in the talent tabs.
local function TalentRank(ids)
  for rank = #ids, 1, -1 do
    if Known(ids[rank]) then return rank end
  end
  local want = ns.SpellName and ns.SpellName(ids[1])
  if not (want and GetNumTalentTabs and GetNumTalents and GetTalentInfo) then return 0 end
  local ok, rank = pcall(function()
    for tab = 1, GetNumTalentTabs() do
      for i = 1, GetNumTalents(tab) do
        local name, _, _, _, r = GetTalentInfo(tab, i)
        if name == want then return r or 0 end
      end
    end
    return 0
  end)
  return ok and rank or 0
end

-- Whether a spell's aura (or shapeshift form) is on the player.
local function AuraOn(spell)
  local ok, on = pcall(function()
    if C_UnitAuras and C_UnitAuras.GetPlayerAuraBySpellID then
      local a = C_UnitAuras.GetPlayerAuraBySpellID(spell)
      if a then return true end
    end
    if GetNumShapeshiftForms and GetShapeshiftFormInfo then
      for i = 1, GetNumShapeshiftForms() do
        local _, active, _, id = GetShapeshiftFormInfo(i)
        if active and id == spell then return true end
      end
    end
    if UnitBuff then
      for i = 1, 40 do
        local name, _, _, _, _, _, _, _, _, id = UnitBuff("player", i)
        if not name then break end
        if id == spell then return true end
      end
    end
    return false
  end)
  return ok and on == true
end
N.KnownSpell, N.AuraOn = Known, AuraOn -- (N.WaterFast)

-- The movement ability to show: the one on, else the fastest known. { spell, name, icon,
-- speed, active } or nil. Checked at most every half second (the auras) and 10 s (the
-- spells and talents known).
local abilities, abilitiesAt, abilityNow, abilityAt
local function AbilitySpeed(a, cdb)
  local learned = cdb and cdb.moveSpeeds and cdb.moveSpeeds[a.spell]
  if learned then return learned end
  return lastRun * (1 + a.add + (a.rank or 0) * (a.per or 0))
end
function N.MoveAbility()
  local now = GetTime()
  if not abilities or now - abilitiesAt >= 10 then
    abilities, abilitiesAt = {}, now
    for _, a in ipairs(N.MOVE_ABILITIES) do
      if Known(a.spell) then
        local rank = a.talent and TalentRank(a.talent) or 0
        if a.add + rank * (a.per or 0) > 0 then
          abilities[#abilities + 1] = { spell = a.spell, add = a.add, per = a.per, rank = rank, outdoors = a.outdoors }
        end
      end
    end
    abilityAt = nil
  end
  if #abilities == 0 then return nil end
  if abilityNow and abilityAt and now - abilityAt < 0.5 then return abilityNow end
  local cdb = ns.CharDB and ns.CharDB()
  local best, on
  for _, a in ipairs(abilities) do
    a.speed = AbilitySpeed(a, cdb)
    if AuraOn(a.spell) then on = a end
    if not best or a.speed > best.speed then best = a end
  end
  local a = on or best
  if not a.name then
    local name = ns.SpellName and ns.SpellName(a.spell) or L["Ability"]
    a.name = name:gsub("^Aspect of the ", "")
    a.icon = ns.SpellIcon and ns.SpellIcon(a.spell)
  end
  a.active = on ~= nil
  abilityNow, abilityAt = a, now
  return a
end

-- "Ghost Wolf" with its icon, for the times line.
function N.AbilityLabel(a)
  return a.icon and string.format("|T%s:12|t %s", a.icon, a.name) or a.name
end

-- The times line: `yards` to go on foot plus `ride` seconds of rides. Mounted: just the mounted time. On foot:
-- walking (or the movement ability while it's on), then only the fastest other way the character has, a
-- movement ability or a mount (asked 2026-10-02: a shaman with Ghost Wolf and riding sees "Walk ... Mount ...",
-- not all three). The mount's speed is the riding skill's (60% at apprentice, 100% at journeyman) until it's
-- seen on a mount, then that (N.Speeds).
-- (`swim`: the yards of it swum, at the swim speed: N.TripSecs)
function N.TimesLine(yards, ride, walk, mount, mounted, ability, swim)
  local function T(speed) return N.FormatTime(N.TripSecs(yards, swim, ride, speed)) end
  if mount and mounted then return Format(L["Mount %s"], T(mount)) end
  local on = ability and ability.active
  local line = on and (N.AbilityLabel(ability) .. " " .. T(walk)) or Format(L["Walk %s"], T(walk))
  local other = ability and not on and ability.speed
  if mount and mount > (other or walk) then
    line = line .. "    " .. Format(L["Mount %s"], T(mount))
  elseif other and other > walk then
    line = line .. "    " .. N.AbilityLabel(ability) .. " " .. T(other)
  end
  return line
end

-- Riding skill rank (0 if not learned). Classic keeps riding as a skill line.
local riding, ridingAt -- cached: Speeds() runs every redraw
function N.RidingRank()
  local now = GetTime()
  if riding and now - ridingAt < 10 then return riding end
  local ok, rank = pcall(function()
    for i = 1, GetNumSkillLines() do
      local name, isHeader, _, skillRank = GetSkillLineInfo(i)
      if not isHeader and name == (RIDING or "Riding") then return skillRank end
    end
    return 0
  end)
  riding, ridingAt = ok and rank or 0, now
  return riding
end

-- current speed, walking (run) speed, mounted speed or nil if the player can't ride, mounted?,
-- and the movement ability (N.MoveAbility) or nil. The walking speed is the plain run speed
-- (the Speed stat and items in it), or the ability's while it's on.
-- GetUnitSpeed is secret in combat; the last values seen are used then.
local lastSwim = N.SWIM_SPEED -- the swim speed (GetUnitSpeed's fourth value: items and Aquatic Form in it)
-- (run / swim from one reading on foot: not mounted, on a flight, with a speed ability on or in a shapeshift form; the
-- two read at different moments gave a swim at GM speed 5 or Aquatic Form's against a plain run: run / swim under 1,
-- a yard swum as cheap as one walked. Item 62/63a, Kooki3z 2026-11-24 on the Southfury: 350 yd swum down the river)
N.swimRatio = nil
function N.SwimSpeed() return lastSwim end
function N.SwimRatio() return N.swimRatio end
function N.ResetSpeeds()
  lastSwim, N.swimRatio, lastRun, plainSeen = N.SWIM_SPEED, nil, DEFAULT_RUN, nil
  N.swimLand, N.swimLandPending, N.swimLandAt = nil, nil, nil
  local cdb = ns.CharDB and ns.CharDB()
  if cdb then cdb.moveSpeeds, cdb.mountSpeed = nil, nil end
end
function N.Speeds()
  local cur, run, sw
  local ok, a, b, _, s4 = pcall(GetUnitSpeed, "player")
  if ok and a and not ns.IsSecret(a) then cur, run = a, b end
  if ok and type(s4) == "number" and not ns.IsSecret(s4) and s4 > 0.5 then sw = s4 end
  -- a flight counts as mounted to the game: not here (and its speed isn't a mount's)
  local onTaxi = UnitOnTaxi and UnitOnTaxi("player") or false
  local mounted = not onTaxi and IsMounted and IsMounted() or false
  local cdb = ns.CharDB and ns.CharDB()
  local ability = N.MoveAbility()
  local form = GetShapeshiftForm and (GetShapeshiftForm() or 0) or 0
  if sw and run and run > 0 and not onTaxi and not mounted and not (ability and ability.active) and form == 0 then
    lastSwim, N.swimRatio = sw, run / sw
  end
  if run and run > 0 and not onTaxi and not mounted then
    if ability and ability.active then
      -- (its speed as the server has it, kept per character)
      -- (not a reading far past the plain run's: GM speed, a buff; the latest kept, never only the highest)
      if cdb and run > lastRun + 0.2 and run <= lastRun * N.SPEED_SANE then
        cdb.moveSpeeds = cdb.moveSpeeds or {}
        cdb.moveSpeeds[ability.spell] = run
      end
    else
      lastRun, plainSeen = run, true
    end
  end
  if not plainSeen and GetSpeed then
    -- (not seen on foot yet: the base run speed and the Speed stat, a percentage)
    local sok, pct = pcall(GetSpeed)
    if sok and type(pct) == "number" and not ns.IsSecret(pct) and pct >= 0 and pct < 100 then
      lastRun = DEFAULT_RUN * (1 + pct / 100)
    end
  end
  if ability then ability.speed = AbilitySpeed(ability, cdb) end
  -- a mounted time only for characters that have learned to ride
  local rank = N.RidingRank()
  if mounted then rank = math.max(rank, 75) end -- on a mount (the skill list may be collapsed)
  local mount
  if rank >= 75 then
    if mounted and cur and cur > lastRun + 0.5 and cur <= lastRun * 3 then
      if cdb then cdb.mountSpeed = cur end -- includes riding skill, items and buffs
    end
    if mounted and cur and cur > 0 then
      mount = cur
    elseif cdb and cdb.mountSpeed and cdb.mountSpeed <= lastRun * 3 then
      mount = cdb.mountSpeed
    else
      mount = lastRun * (rank >= 150 and 2.0 or 1.6)
    end
  end
  local walk = (ability and ability.active and not mounted) and ability.speed or lastRun
  return cur, walk, mount, mounted and mount ~= nil, ability
end
function N.PlainRun() return lastRun end

-- A yard swum, in yards of the way on land, for every swim a route weighs (the world grid's rivers, lakes and coasts,
-- the capitals' canals and lakes, the caves', the prepared blocks, the plan's walk against a ride: WorldGrid.SwimWeight,
-- Passability.SwimCost, Nav.WeighedYards): the speed the player moves at on land now, over the swim speed, which no run
-- speed buff raises (Kooki3z 2026-11-29: "if the player has Ghost Wolf the bridge might actually be faster because swim
-- speed doesn't get increased by movement speed buffs unless Aquatic Form"). On land: the plain run, a movement
-- ability's while it's on (Ghost Wolf, Travel Form, Cat Form, the Aspects: N.MoveAbility, its learned speed), a mount's
-- while mounted (the mount left at the water's edge, as N.TripSecs times it: each swim then costs REMOUNT_S more at
-- the mount's speed, N.SwimEnterYd). Over the plain run / swim read on foot (N.SwimRatio; none yet, the base 1.5).
-- Water walking and Aquatic Form: water as fast as land (N.WaterFast, Passability.waterFast), as before.
-- Kept as applied (N.swimLand): in the same state (on foot, the same ability on, mounted or not) it follows the readings
-- at once (a swim speed item, the run's Speed stat), as the weight always did; another state counts only once it has
-- held another value (SWIM_LAND_CHANGE or more, or mounted against not) for SWIM_LAND_HOLD_S (N.CheckSwimLand, from
-- N.Status): then the routes are worked out again in the background; a form toggled for a moment, a mount up and down,
-- changes nothing.
N.SWIM_LAND_CHANGE = 0.1
N.SWIM_LAND_HOLD_S = 2
N.SWIM_LAND_EVERY = 0.5
N.REMOUNT_S = 1.5 -- (seconds: back on the mount out of the water, its cast)
N.SWIM_LAND_MIN, N.SWIM_LAND_MAX = 1.3, 4 -- (a yard swum never as cheap as one walked but with water walking: item 62)
function N.SwimLandLive()
  local ok, _, walk, mount, mounted = pcall(N.Speeds)
  if not ok then return nil end
  local land = (mounted and mount) or walk or lastRun
  local r = (N.swimRatio or 1.5) * land / math.max(lastRun, 0.1)
  local ab = N.MoveAbility()
  local state = mounted and "m" or (ab and ab.active and not mounted and tostring(ab.spell)) or "-"
  return math.max(N.SWIM_LAND_MIN, math.min(N.SWIM_LAND_MAX, r)), mounted and true or false, land, state
end
function N.SwimLand()
  local r, m, land, state = N.SwimLandLive()
  local s = N.swimLand
  if not s then
    s = { ratio = r or 1.5, mounted = m or false, land = land or lastRun, state = state or "-" }
    N.swimLand = s
  elseif r and state == s.state then
    s.ratio, s.land = r, land -- (the same state: the readings at once)
  end
  return s
end
-- The swim weight (see above): a yard swum in yards on land, swimming allowed and not as fast as land.
function N.SwimLandWeight() return N.SwimLand().ratio end
-- Yards more each swim costs (into the water off a mount: the remount, at its speed); 0 on foot.
function N.SwimEnterYd()
  local s = N.SwimLand()
  return s.mounted and N.REMOUNT_S * s.land or 0
end
-- The speeds read again (every SWIM_LAND_EVERY s): a new swim weight held SWIM_LAND_HOLD_S applied and the routes
-- worked out again. Whether it changed.
function N.CheckSwimLand(now)
  now = now or GetTime()
  if N.swimLandAt and now - N.swimLandAt < N.SWIM_LAND_EVERY and now >= N.swimLandAt then return false end
  N.swimLandAt = now
  local cur = N.SwimLand()
  local r, m, land, state = N.SwimLandLive()
  if not r then return false end
  if state == cur.state or (math.abs(r - cur.ratio) < N.SWIM_LAND_CHANGE - 1e-9 and m == cur.mounted) then
    N.swimLandPending = nil
    return false
  end
  local p = N.swimLandPending
  if not p or math.abs(p.ratio - r) >= N.SWIM_LAND_CHANGE - 1e-9 or p.mounted ~= m then
    N.swimLandPending = { ratio = r, mounted = m, land = land, at = now }
    return false
  end
  if now - p.at < N.SWIM_LAND_HOLD_S then return false end
  N.swimLand, N.swimLandPending = { ratio = r, mounted = m, land = land, state = state }, nil
  local P = ns.Passability
  if P and P.ClearSegMemo then P.ClearSegMemo() end
  if ns.Router and ns.Router.WallsChanged then ns.Router.WallsChanged() end -- (the walks worked out again)
  N.Invalidate(true, true)
  return true
end

---------------------------------------------------------------------------
-- Formatting and status
---------------------------------------------------------------------------

function N.FormatTime(seconds)
  if not seconds or seconds ~= seconds or seconds == math.huge then return "--" end
  seconds = math.floor(seconds + 0.5)
  local h, m, s = math.floor(seconds / 3600), math.floor(seconds % 3600 / 60), seconds % 60
  if h > 0 then return Format(L["%dh %02dm %02ds"], h, m, s) end
  if m > 0 then return Format(L["%dm %02ds"], m, s) end
  return Format(L["%ds"], s)
end

-- A distance as the player picked (Options > General, `distanceUnits`; asked 2026-10-07: European distances): yards, the
-- game's own ("1.2k yd" past 1,000), "metric" (meters, kilometers past 1,000 m) or "imperial" (feet, miles from a tenth
-- of one). `short`: never the long unit (a height: "12 yd above you").
N.YD_M, N.YD_FT, N.YD_MI = 0.9144, 3, 1760
function N.FormatDistance(yd, short)
  local units = ns.settings and ns.settings.gps and ns.settings.gps.distanceUnits
  if units == "metric" then
    local m = yd * N.YD_M
    if m >= 1000 and not short then return string.format(L["%.1f km"], m / 1000) end
    return string.format(L["%d m"], math.floor(m + 0.5))
  elseif units == "imperial" then
    if yd >= N.YD_MI / 10 and not short then return string.format(L["%.1f mi"], yd / N.YD_MI) end
    return string.format(L["%d ft"], math.floor(yd * N.YD_FT + 0.5))
  end
  if yd >= 1000 and not short then return string.format(L["%.1fk yd"], yd / 1000) end
  return string.format(L["%d yd"], math.floor(yd + 0.5))
end

N.STEP_MIN_YD = 15 -- shorter walks (e.g. already at the dock) aren't listed as steps

-- A stop's floor in its building (asked 2026-10-06: Brill's trainers upstairs in the inn, Goldshire's Warlock trainer in
-- the cellar): 1 upstairs, -1 the cellar, nil the ground floor or unknown. From the town place at its spot
-- (ns.TownPlaces' `fl`, worked out offline from its NPC's height: townplaces.floors), however the stop was made (a
-- guard, the search, a double-click on the place's icon). Kept on the stop (`d.floor`, false: none).
N.FLOOR_SPOT_YD = 1.5
-- (asked 2026-10-06, Brill: with the player up on that floor, followed along the building's roads (N.TrackCityZ),
-- nil: no "(upstairs)", no stairs badge or color, no "Upstairs:" hint any more)
function N.StopFloor(d)
  local fl = N.StopFloorOf(d)
  if fl and N.OnStopFloor(d) then return nil end
  return fl
end
function N.StopFloorOf(d)
  if not d then return nil end
  if d.floor ~= nil then return d.floor or nil end
  -- (places at about the same spot can be on different floors, an inn's innkeeper under its trainers: the one at the
  -- stop's height, else of its name; by the spot alone only when they all agree)
  local near = {}
  local base = Geo.Base(d.cont)
  for _, t in pairs(ns.TownPlaces or {}) do
    if t.cont == base then
      for _, p in ipairs(t) do
        if math.abs(p.x - d.x) <= N.FLOOR_SPOT_YD and math.abs(p.y - d.y) <= N.FLOOR_SPOT_YD then near[#near + 1] = p end
      end
    end
  end
  local pick
  for _, p in ipairs(near) do
    if d.z and p.z and math.abs(p.z - d.z) < 1 then pick = p end
  end
  if not pick and d.name then
    for _, p in ipairs(near) do
      -- (or its name as shown in the addon's language: a stop picked from the map or the search, Layers.PlaceLabel)
      if p[1] == d.name or (ns.Layers and ns.Layers.PlaceLabel and ns.Layers.PlaceLabel(p[1]) == d.name) then pick = p end
    end
  end
  if not pick and not d.z and near[1] then
    pick = near[1]
    for _, p in ipairs(near) do
      if (p.fl or 0) ~= (pick.fl or 0) then pick = nil break end
    end
  end
  local fl = pick and pick.fl or false
  d.floor = fl
  d.floorZ = pick and pick.z or nil -- (the place's height: N.StopHeight, for a stop with none of its own)
  return fl or nil
end
local FLOOR_NAMED = { [1] = L["%s (upstairs)"], [-1] = L["%s (downstairs)"] }

-- How a stop is named in the steps: its marker and name (and its floor: "(upstairs)").
local function StopLabel(i, d, count)
  local icon = string.format("|T%s:12|t ", N.StopIcon(d))
  local fl = N.StopFloor(d)
  if d.name and fl then return icon .. Format(FLOOR_NAMED[fl], d.name) end
  if d.name then return icon .. d.name end
  if count > 1 then return icon .. Format(L["stop %d"], i) end
  return icon .. L["your destination"]
end

-- Taking a ride, in the steps (by its kind; %s: where to), and walking to one (by what's there: a row's 11th value,
-- else its kind; the first %s the distance, the last the place)
N.TAKE = {
  flight = L["Take the flight to %s"], zeppelin = L["Take the zeppelin to %s"], boat = L["Take the boat to %s"],
  tram = L["Take the tram to %s"], lift = L["Take the lift to %s"], portal = L["Take the portal to %s"],
  teleporter = L["Take the teleporter to %s"],
}
N.WALK_TO = {
  ["flight master"] = L["Walk %s to the flight master (%s)"], ["new flight master"] = L["Walk %s to the new flight master (%s)"],
  zeppelin = L["Walk %s to the zeppelin (%s)"], boat = L["Walk %s to the boat (%s)"], tram = L["Walk %s to the tram (%s)"],
  lift = L["Walk %s to the lift (%s)"], portal = L["Walk %s to the portal (%s)"],
  teleporter = L["Walk %s to the teleporter (%s)"],
}
-- (in the panel's first line, after the distance: "  to the zeppelin (then to Durotar)")
N.TO_RIDE = {
  ["flight master"] = L["to the flight master (then to %s)"], ["new flight master"] = L["to the new flight master (then to %s)"],
  zeppelin = L["to the zeppelin (then to %s)"], boat = L["to the boat (then to %s)"], tram = L["to the tram (then to %s)"],
  lift = L["to the lift (then to %s)"], portal = L["to the portal (then to %s)"],
  teleporter = L["to the teleporter (then to %s)"],
}
-- (boarding it, there: "Board the zeppelin to Durotar", as Turns' last maneuver)
N.BOARD = {
  flight = L["Board the flight to %s"], zeppelin = L["Board the zeppelin to %s"], boat = L["Board the boat to %s"],
  tram = L["Board the tram to %s"], lift = L["Board the lift to %s"], portal = L["Board the portal to %s"],
  teleporter = L["Take the teleporter to %s"],
}

-- The route as a list of steps (strings), from where the player is: walks to docks and
-- stops, rides on zeppelins and boats. Uses the last computed route (N.Route).
-- (1.4.12) Worked out once a frame (N.stepsMemo), not by each asker: a map redraw asked three times (the panel's
-- steps, how many, its size), with 10 stops ~11 ms of each redraw on the slow client's clock with Kooki3z's saved
-- data. Again for another route, its version, how far along it, the stops, the speed or the flight paths to learn;
-- only in the game's way of routing (the Router's background jobs).
-- The list is shared by the frame's askers: read it, don't change it.
N.stepsMemo = nil
function N.Steps()
  local r = N.ShownRoute()
  local R = ns.Router
  if not (R and R.WARM and not R.SYNC_WALKS) then return N.StepsWork() end -- (the tests' way: worked out each time)
  local m = N.stepsMemo
  local now = GetTime()
  local _, walk, mount, mounted = N.Speeds()
  if m and m.at == now and m.r == r and r and m.v == r.version and m.c == r.consumed and m.n == #N.stops
      and m.sp == (mounted and mount or walk) and m.lh == r.learnHint then
    return m.steps
  end
  local steps = N.StepsWork()
  N.stepsMemo = { at = now, r = r, v = r and r.version, c = r and r.consumed, n = #N.stops,
    sp = mounted and mount or walk, lh = r and r.learnHint, steps = steps }
  return steps
end
function N.StepsWork()
  local r = N.ShownRoute()
  if not r or not r.stretches then return {} end
  local steps = {}
  local count = #N.stops
  -- time for each stretch (from the previous stop, or from the player for the first):
  -- walking at mount speed while mounted, else run speed, plus transport rides
  local _, walk, mount, mounted = N.Speeds()
  local speed = mounted and mount or walk
  local learn = N.LearnOnRoute(r) or {}
  -- (a walk passing flight masters to learn: split where it passes each, the detour between;
  -- `yards` the walk's still to go: returns what's left after the detours)
  -- (a detour where the walk ends, the stop or a dock: after the walk's step, `after`)
  local function Detour(h)
    if h.off < N.LEARN_BY_YD then -- (right by the way)
      steps[#steps + 1] = Format(L["|cffc08040Learn the flight path at %s (on the way)|r"], h.name)
    else
      steps[#steps + 1] = Format(L["|cffc08040Detour %s to learn the flight path at %s|r"], N.FormatDistance(h.off), h.name)
    end
  end
  -- (a walk with swims, N.LegPieces: its pieces from `a` to `b` yards, each its own step with its own time; the last
  -- left out with `keepLast`, returned for the caller to word. A bit under STEP_MIN_YD cut off by a detour: its neighbor's)
  local function SwimTime(p) return string.format("  |cffffd100%s|r", N.FormatTime(N.TripSecs(p.yd, p.sw, 0, speed))) end
  local function PieceSteps(pieces, a, b, keepLast)
    local list = {}
    for _, p in ipairs(pieces) do
      local s0, s1 = math.max(p.s0, a), math.min(p.s1, b)
      if s1 > s0 then list[#list + 1] = { swim = p.swim, yd = s1 - s0, sw = p.sw * (s1 - s0) / (p.s1 - p.s0) } end
    end
    for j = #list, 1, -1 do
      local q = list[j]
      local into = #list > 1 and q.yd < N.STEP_MIN_YD and (list[j + 1] or list[j - 1])
      if into then
        into.yd, into.sw = into.yd + q.yd, into.sw + q.sw
        table.remove(list, j)
      end
    end
    local last = keepLast and table.remove(list) or nil
    for _, q in ipairs(list) do
      steps[#steps + 1] = Format(q.swim and L["Swim %s"] or L["Walk %s"], N.FormatDistance(q.yd)) .. SwimTime(q)
    end
    return last
  end
  local function Detours(leg, yards, pieces)
    local walked, after = 0, {}
    for _, h in ipairs(learn) do
      if h.leg == leg and h.along >= walked then
        if h.along > yards - N.STEP_MIN_YD then
          after[#after + 1] = h
        else
          if h.along - walked >= N.STEP_MIN_YD then
            if pieces then
              PieceSteps(pieces, walked, h.along)
            else
              steps[#steps + 1] = Format(L["Walk %s"], N.FormatDistance(h.along - walked))
            end
          end
          Detour(h)
          walked = h.along
        end
      end
    end
    return yards - walked, after, walked
  end
  for i, st in ipairs(r.stretches) do
    local d = N.stops[i]
    if st and d then
      local legs = st.legs
      local done = i == 1 and (r.consumed or 0) or 0 -- already walked (following the route)
      -- (its swims at the swim speed: the first's still to go, r.swimYards)
      local swim = i == 1 and (r.swimYards or 0) or N.StretchSwim(st)
      local took = string.format("  |cffffd100%s|r", N.FormatTime(N.TripSecs(math.max(0, st.walk - done), swim, st.ride, speed)))
      for k, leg in ipairs(legs) do
        if leg.ride then
          local t, from = leg.ride, leg.from
          steps[#steps + 1] = t.flying and N.RidingText(r.flying and r.flying.kind, t[10])
            or t.ask and Format(L["Ask %s for a portal (to %s)"], t.ask, t[10])
            or t.use and Format(L["Use %s (to %s)"], t[8], t[10])
            or t.learn and Format(L["Learn the flight path, then take the flight to %s"], t[10])
            or N.TAKE[t[8]] and not t.called and Format(N.TAKE[t[8]], ns.RideEndName(t, from == 1 and 2 or 1))
            or Format(L["Take the %s to %s"], t.called or t[8], ns.RideEndName(t, from == 1 and 2 or 1))
          -- (the hearthstone or a teleport kept for a later stop, AssignTeleports: N.TeleportAheadText)
          if t.use and not t.ask and i > 1 and not steps.teleportAt then
            steps.teleportAt = #steps
            steps.teleportText = Format(L["|cffffd100Use %s after %s|r (to %s)"], t[8], StopLabel(i - 1, N.stops[i - 1], count), t[10])
          end
        elseif (leg.yards or 0) - (k == 1 and done or 0) >= N.STEP_MIN_YD or k == #legs then
          local nxt = legs[k + 1]
          local yards = math.max(0, (leg.yards or 0) - (k == 1 and done or 0))
          -- (swum in places: a step for each piece walked and swum, N.LegPieces)
          local pieces = N.LegPieces(st, leg, k == 1 and done or 0)
          local left, after, walked = Detours(leg, yards, pieces)
          local last = pieces and PieceSteps(pieces, walked, yards, true)
          if last then left = last.yd end
          local dist = N.FormatDistance(left)
          local time = last and SwimTime(last) or (count > 1 and took or "")
          -- (a stop in a dungeon the player isn't in: the walk to its portal, N.OutsideInstances)
          -- (named by the dungeon: "to the portal (Deadmines)")
          local into = not nxt and st.inside and st.inside.ride
          if into then nxt = { ride = into, from = st.inside.from } end
          if nxt and nxt.ride then
            local t = nxt.ride
            local at = not t.called and N.WALK_TO[t[11] or t[8]]
            local e = nxt.from == 1 and 1 or 2
            if into then e = 3 - e end -- (its far end, the dungeon)
            local here = ns.RideEndName(t, e)
            steps[#steps + 1] = last and last.swim and Format(L["Swim %s to %s"], dist, here) .. time
              or (at and Format(at, dist, here) or Format(L["Walk %s to the %s (%s)"], dist, t.called or t[11] or t[8], here))
                .. (last and time or "")
          else
            local to = StopLabel(i, d, count)
            steps[#steps + 1] = (last and last.swim and Format(L["Swim %s to %s"], dist, to)
              or Format(L["Walk %s to %s"], dist, to)) .. time
          end
          for _, h in ipairs(after) do Detour(h) end
        end
      end
      -- (the way on inside a dungeon or raid: the dungeon's map's, once in; just what's next)
      if st.inside and st.inside.needs then steps[#steps + 1] = N.NeedsText(st.inside.needs) end
      if st.inside then steps[#steps + 1] = Format(L["Then inside: %s"], StopLabel(i, d, count)) end
    end
  end
  -- the stops after those routed (the option: stops routed and drawn ahead): listed too, not worked
  -- out yet (about: the straight line from the one before, as planning counts it)
  local planned = N.PlannedStops()
  local prev = N.stops[planned]
  -- (a zone's farming loop, hundreds of stops: the next STEPS_UNROUTED_MAX listed, then one line for the rest; every one
  -- was a line made on each update of the panel)
  local last = #N.stops
  if N.loop and last > N.LOOP_BACKGROUND_MIN and last - planned > N.STEPS_UNROUTED_MAX then
    last = planned + N.STEPS_UNROUTED_MAX
  end
  -- (a farming loop's leg routed in the background, FarmLegs.lua: its walk's yards, not "not routed yet". Till
  -- 2026-12-11 every stop past the route's own said so, its leg routed or not: Kooki3z's 41-stop Arathi loop read 36
  -- "not routed yet" a minute in)
  local FL = N.loop and ns.FarmLegs
  for i = planned + 1, last do
    local d = N.stops[i]
    local leg = FL and prev and FL.Get(prev, d)
    if N.StopCooling(d) then -- (reached, cooling down: not on the map, nor here, N.SyncLoopCooling)
      leg, d = nil, nil
    elseif leg and leg.len then
      steps[#steps + 1] = "|cff9d9d9d" .. Format(L["Walk %s to %s"], N.FormatDistance(leg.len), StopLabel(i, d, count)) .. "|r"
    else
      local far = prev and Geo.Base(prev.cont) == Geo.Base(d.cont)
        and math.sqrt((d.x - prev.x) ^ 2 + (d.y - prev.y) ^ 2) * N.WALK_FACTOR
      steps[#steps + 1] = far and Format(L["|cff9d9d9dAbout %s to %s (not routed yet)|r"], N.FormatDistance(far), StopLabel(i, d, count))
        or Format(L["|cff9d9d9dThen to %s (not routed yet)|r"], StopLabel(i, d, count))
    end
    prev = d or prev
  end
  -- (a farming loop with its progress bar: the bar says the place in the loop instead, N.FarmBarInSteps)
  if last < #N.stops and not N.FarmBarInSteps() then
    -- (their legs routed in the background, FarmLegs.lua: how many still aren't, counting down)
    local FL = ns.FarmLegs
    local left = FL and FL.Unrouted and FL.Unrouted(last + 1)
    if left == 0 then
      steps[#steps + 1] = Format(L["|cff9d9d9dThen %d more stops round the loop|r"], #N.stops - last)
    elseif left then
      steps[#steps + 1] = Format(L["|cff9d9d9dThen %d more stops round the loop (%d not routed yet)|r"], #N.stops - last, left)
    else
      steps[#steps + 1] = Format(L["|cff9d9d9dThen %d more stops round the loop (not routed yet)|r"], #N.stops - last)
    end
  end
  return steps
end
N.STEPS_UNROUTED_MAX = 20

-- A farming loop's one lap, in yards: every leg round it, stop to stop and the last back to the first (the stops cooling
-- down left out, as the steps leave them). A leg's own walk when routed (FarmLegs: the route's own legs are kept there
-- too, G.HarvestLoopLegs), else the straight line's times WALK_FACTOR (the status says "~" while any is:
-- N.LoopLegsPending). Worked out again only when the stops or the legs change, not as the player walks.
function N.LapYards()
  local FL = ns.FarmLegs
  local v, flv = N.Version(), FL and FL.v
  local m = N.lapMemo
  if m and m.v == v and m.flv == flv and m.cool == N.loopCoolSeq and m.first == N.stops[1] then return m.yd end
  local stops, count, yd = N.stops, #N.stops, 0
  local first, prev
  for k = 1, count do
    local d = stops[k]
    if not N.StopCooling(d) then
      if prev then
        yd = yd + (FL and FL.Len and FL.Len(prev, d) or N.LapGuess(prev, d))
      end
      first, prev = first or d, d
    end
  end
  if first and prev and prev ~= first then -- (and round to the first again)
    yd = yd + (FL and FL.Len and FL.Len(prev, first) or N.LapGuess(prev, first))
  end
  N.lapMemo = { v = v, flv = flv, cool = N.loopCoolSeq, first = stops[1], yd = yd }
  return yd
end
function N.LapGuess(a, b)
  if Geo.Base(a.cont) ~= Geo.Base(b.cont) then return 0 end
  return math.sqrt((b.x - a.x) ^ 2 + (b.y - a.y) ^ 2) * N.WALK_FACTOR
end

-- A farming loop with its progress bar (FarmSession's F.Row): the bar in the steps' "... N more steps" place.
function N.FarmBarInSteps()
  return N.loop and ns.Farm and ns.Farm.Row and ns.Farm.Row() ~= nil or false
end

-- Steps text for the nav panel: the first `shown` steps numbered, then "... N more".
-- Empty when the trip is a single walk.
function N.StepsText(shown)
  if N.questing then return "" end
  local steps = N.Steps()
  if #steps < 2 then return "" end
  shown = shown or 3
  local lines = {}
  for i = 1, math.min(shown, #steps) do
    lines[i] = string.format("%s%d. %s|r", i == 1 and "|cffffffff" or "|cffb0b0b0", i, steps[i])
  end
  if #steps > shown then
    -- (a farming loop: its progress bar in this line's place, GPSFrame's G.LayoutGroupRows)
    if not N.FarmBarInSteps() then
      lines[#lines + 1] = string.format(#steps - shown > 1 and L["|cff808080... %d more steps|r"] or L["|cff808080... %d more step|r"],
        #steps - shown)
    end
    if steps.teleportAt and steps.teleportAt > shown then lines[#lines + 1] = steps.teleportText end
  end
  return table.concat(lines, "\n")
end

-- The hearthstone (or a teleport) kept for a later stop, when its step isn't among the first `shown`
-- listed: "Use your Hearthstone after <stop> (to Brill)", or nil. (Asked 2026-11-05: with the steps
-- collapsed only the trip's times showed, and a hearthstone kept for after stop 1 looked not planned.)
function N.TeleportAheadText(shown)
  local steps = N.Steps()
  if steps.teleportAt and steps.teleportAt > (shown or 0) then return steps.teleportText end
  return nil
end

---------------------------------------------------------------------------
-- Corpse run: released as a ghost, your body becomes stop 1 (the skull marker, a red
-- route), ahead of whatever stops there are, whether there was a route or not. It stays
-- first: no reordering moves it. Alive again, it's taken off and the route goes on.
---------------------------------------------------------------------------

N.CORPSE_CHECK = 1 -- seconds between checks
N.CORPSE_ICON = 8 -- the skull
N.CORPSE_COLOR = { 1, 0.12, 0.08 }
local corpseCheckAt = -math.huge

-- Where your body is: cont, x, y (world), or nil. Asked on the map you're on, then on the
-- continents (the body can be in the next zone from the graveyard).
local function CorpseSpot()
  local D = C_DeathInfo
  if not (D and D.GetCorpseMapPosition) then return nil end
  local maps = {}
  local here = C_Map and C_Map.GetBestMapForUnit and C_Map.GetBestMapForUnit("player")
  if here then maps[1] = here end
  for id, m in pairs(ns.Maps or {}) do
    if m.type == 2 then maps[#maps + 1] = id end
  end
  for _, id in ipairs(maps) do
    local m = ns.Maps and ns.Maps[id]
    local pos = m and m.bounds and D.GetCorpseMapPosition(id)
    if pos and not (ns.IsSecret and ns.IsSecret(pos)) then
      local u, v
      if pos.GetXY then u, v = pos:GetXY() else u, v = pos.x, pos.y end
      if u and v and (u > 0 or v > 0) and u <= 1 and v <= 1 then
        local b = m.bounds
        return Geo.MapCont(id), b[3] - v * (b[3] - b[1]), b[4] - u * (b[4] - b[2])
      end
    end
  end
end

-- The floor the player died on (item 117c, 1.4.1): the game gives the body's spot on the map only, no height, and a
-- body in a cave under a hill, on a ledge or a bridge was walked to on whichever floor the walk's end guessed (the dry
-- ground nearest the shipped ground's height: the hill's top over the cave). At PLAYER_DEAD the floor followed there
-- (N.FollowedZ: a building's, a bridge's; else the world grid's, N.GridTrackZ: known, not merely a candidate) is noted
-- with the spot, kept in the character's saved stops' table (a /reload as a ghost) until alive again; the body's stop
-- takes it as its route's height (`guessZ`, N.StopZ; zSource "death") when its spot is within CORPSE_FLOOR_YD of where
-- they died. Arriving still goes by the yards alone, as for every corpse.
N.CORPSE_FLOOR_YD = 15
function N.NoteDeath()
  local px, py, cont = Geo.PlayerWorld()
  N.deathFloor = nil
  local cdb = ns.CharDB and ns.db and ns.CharDB()
  if cdb then cdb.deathFloor = nil end
  if not (px and cont) then return nil end
  local level = N.PlayerLevel(cont)
  if level ~= cont then return nil end -- (down in a city's level: its heights are its own, not the continent's)
  N.NoteFloorEvidence() -- (a fall to the death: its landing's floor)
  pcall(N.TrackCityZ, level, px, py)
  pcall(N.TrackGridZ, level, px, py, true)
  local z = N.PlayerZ() or N.FollowedZ(level) or N.GridTrackZ(level)
  if not z then return nil end
  N.deathFloor = { cont = cont, x = px, y = py, z = z }
  if cdb then cdb.deathFloor = N.deathFloor end
  return z
end
-- The floor noted at death for a body at (x, y) on `cont`, or nil.
function N.DeathFloor(cont, x, y)
  local df = N.deathFloor
  if not df then
    local cdb = ns.CharDB and ns.db and ns.CharDB()
    df = cdb and type(cdb.deathFloor) == "table" and cdb.deathFloor or nil
    N.deathFloor = df
  end
  if not (df and df.cont == cont and type(df.z) == "number" and df.x and x) then return nil end
  if (df.x - x) ^ 2 + (df.y - y) ^ 2 > N.CORPSE_FLOOR_YD ^ 2 then return nil end
  return df.z
end
do -- (the player died: their floor noted, N.NoteDeath)
  local ok, f = pcall(CreateFrame, "Frame")
  if ok and f then
    pcall(f.RegisterEvent, f, "PLAYER_DEAD")
    f:SetScript("OnEvent", function() pcall(N.NoteDeath) end)
  end
end

-- The corpse run's state (Router.GhostRun): a ghost with its body the first stop. Flipped (released, alive again), every
-- route and walk is worked out afresh with the other costs, the ones being worked out dropped and started again once
-- (Router.WallsChanged, as walls drawn), and water's speed looked at again (N.WaterFast, N.SyncSwim).
N.ghostRun = false
function N.GhostChanged()
  N.ForgetWaterFast()
  local P, R = ns.Passability, ns.Router
  if P and P.ClearSegMemo then P.ClearSegMemo() end
  if R and R.WallsChanged then R.WallsChanged() end
  if R and R.ClearSketches then R.ClearSketches() end
  N.SyncSwim()
  N.Invalidate(true, true)
end
-- (fields, not locals: Nav.lua's main chunk is at Lua's 200 locals)
function N.SetGhostRun(on)
  on = on and true or false
  if N.ghostRun == on then return false end
  N.ghostRun = on
  N.GhostChanged()
  return true
end
-- Swimming seen as a ghost (IsSwimming true on a corpse run): ghosts swim here, water swum again (N.GhostWalksOnWater).
function N.GhostSwimCheck()
  if N.ghostSwims or not N.ghostRun or not IsSwimming then return end
  local ok, sw = pcall(IsSwimming)
  if not ok or (ns.IsSecret and ns.IsSecret(sw)) or not sw then return end
  N.ghostSwims = true
  N.ForgetWaterFast()
  local P = ns.Passability
  if P and P.ClearSegMemo then P.ClearSegMemo() end
  N.SyncSwim()
  N.Invalidate(true, true)
end
function N.DeathCheck()
  local now = GetTime()
  if now - corpseCheckAt < N.CORPSE_CHECK then return end
  corpseCheckAt = now
  local ghost = UnitIsGhost and UnitIsGhost("player")
  if ns.IsSecret and ns.IsSecret(ghost) then return end
  N.GhostSwimCheck()
  local body
  if ghost then
    local cont, x, y = CorpseSpot()
    if cont then body = { x = x, y = y, cont = cont, name = L["Your body"], icon = N.CORPSE_ICON, corpse = true } end
    local fz = body and N.DeathFloor(cont, x, y)
    if fz then body.guessZ, body.zSource = fz, "death" end
  end
  local d = N.stops[1]
  if body and d and d.corpse and d.cont == body.cont and math.abs(d.x - body.x) < 1 and math.abs(d.y - body.y) < 1 then
    N.corpse = true
    N.SetGhostRun(true)
    return -- already first
  end
  -- take off any body stop (alive again, or it moved), then put it first
  local changed = false
  for i = #N.stops, 1, -1 do
    if N.stops[i].corpse then
      table.remove(N.stops, i)
      changed = true
    end
  end
  if body then
    table.insert(N.stops, 1, body)
    changed = true
  elseif changed and not ghost then -- (alive again: the floor died on forgotten)
    N.deathFloor = nil
    local cdb = ns.CharDB and ns.db and ns.CharDB()
    if cdb then cdb.deathFloor = nil end
  end
  N.corpse = body ~= nil or nil
  if changed then Changed() end
  N.SetGhostRun(body ~= nil)
end

-- Corpse run against the Spirit Healer (item 135e, 1.4.2; the idea from Polestar, GPL-3, our own code): as a ghost on
-- the way to the body, a line in the directions with the run's time and what resurrecting at the nearest Spirit Healer
-- (Data/Npcs.lua's spawns with the "h" service) would save, with its cost: "Corpse 2:10 · Spirit Healer saves 1:30
-- (sickness 10 min, 25% durability)". The run: the route to the body at the ghost's speed (N.Speeds). The Spirit
-- Healer: the walk to it (straight, N.WALK_FACTOR) at that speed, then, with a stop after the body, the walk on to it
-- from there alive against the one from the body (straight, N.WALK_FACTOR, at the run or mounted speed). Display only.
-- WoW Forever's rules, from its client (GlobalStrings' CONFIRM_XP_LOSS texts, the API docs' GetResSicknessDuration):
-- at the Spirit Healer the items take 25% durability damage and Resurrection Sickness for GetResSicknessDuration's
-- time; with no sickness 10% (CONFIRM_XP_LOSS_NO_SICKNESS); below level CORPSE_FREE_LEVEL no penalty at all
-- (CONFIRM_XP_LOSS_NO_SICKNESS_NO_DURABILITY). Where the game doesn't say the time (no API, an error): the classic
-- rule, assumed: none to level 10, a minute a level over 10 up to 19, 10 minutes from 20.
N.CORPSE_FREE_LEVEL = 10
N.HEALER_NEAR_YD = 2000 -- (a Spirit Healer this near the ghost, on its continent: else none)
N.HEALER_GAIN = 10 -- seconds: a saving under this is "no faster"
N.SICK_DURABILITY, N.PLAIN_DURABILITY = 25, 10
-- The Spirit Healer's cost at the player's `level`: its text ("sickness 10 min, 25% durability"; "no penalty").
function N.HealerCost(level)
  level = level or (UnitLevel and UnitLevel("player")) or 0
  if level < N.CORPSE_FREE_LEVEL then return L["no penalty"] end
  local sick, asked = nil, false
  if GetResSicknessDuration then
    local ok, v = pcall(GetResSicknessDuration)
    if ok and not (ns.IsSecret and ns.IsSecret(v)) then
      asked = true
      if type(v) == "string" and v ~= "" then sick = v end
    end
  end
  if not asked then
    local mins = level >= 20 and 10 or math.max(0, level - 10)
    if mins > 0 then sick = Format(L["%d min"], mins) end
  end
  if sick then return Format(L["sickness %s, %d%% durability"], sick, N.SICK_DURABILITY) end
  return Format(L["%d%% durability"], N.PLAIN_DURABILITY)
end
-- Seconds as "2:10" ("1:02:10" past an hour).
function N.FormatClock(secs)
  secs = math.max(0, math.floor((secs or 0) + 0.5))
  local h, m, s = math.floor(secs / 3600), math.floor(secs % 3600 / 60), secs % 60
  if h > 0 then return string.format("%d:%02d:%02d", h, m, s) end
  return string.format("%d:%02d", m, s)
end
-- The seconds: the run to the body, the run and on to the next stop, the Spirit Healer's way there (nil: no Spirit Healer
-- near), from the player at (px, py) on `cont` with the route `r` to the body. Pure: the tests call it.
function N.CorpseRunSecs(r, px, py, cont)
  local body = N.stops[1]
  if not (r and body and body.corpse and px) or r.pending then return nil end
  local cur, walk, mount = N.Speeds()
  local ghost = (cur and cur > 0.5) and cur or walk or DEFAULT_RUN
  local run = N.TripSecs(r.walkYards or r.length or 0, r.swimYards, 0, ghost)
  local corpse = run
  local HB = ns.HeightBand
  local level = N.PlayerLevel and N.PlayerLevel(cont) or cont
  local hx, hy, _, hd = nil, nil, nil, nil
  if HB and HB.NearestService then hx, hy, _, hd = HB.NearestService("h", level, px, py, N.HEALER_NEAR_YD) end
  if not hx then return run, corpse, nil end
  local healer = hd * (hd > N.DOCK_YD and N.WALK_FACTOR or 1) / ghost
  local nxt = N.stops[2]
  if nxt and nxt.x and nxt.cont == body.cont and Geo.Base(body.cont) == Geo.Base(cont) then
    local alive = mount or DEFAULT_RUN
    local function On(x, y) return math.sqrt((nxt.x - x) ^ 2 + (nxt.y - y) ^ 2) * N.WALK_FACTOR / alive end
    corpse, healer = corpse + On(body.x, body.y), healer + On(hx, hy)
  end
  return run, corpse, healer
end
-- The line, or nil (alive, no body to run to, its route not worked out).
function N.CorpseNote()
  if not (N.corpse and N.route and N.dest and N.dest.corpse) then return nil end
  local px, py, cont = Geo.PlayerWorld()
  if not px then return nil end
  local ok, secs, corpse, healer = pcall(N.CorpseRunSecs, N.route, px, py, cont)
  if not (ok and secs) then return nil end
  local run = N.FormatClock(secs)
  if healer and corpse - healer >= N.HEALER_GAIN then
    return Format(L["|cffbfbfbfCorpse %s · Spirit Healer saves %s (%s)|r"], run, N.FormatClock(corpse - healer),
      N.HealerCost())
  end
  return Format(L["|cffbfbfbfCorpse %s · the Spirit Healer is no faster|r"], run)
end

---------------------------------------------------------------------------
-- Questing (option, on by default): a stop inside the area of quests in the log (as the
-- map outlines them, overlapping ones too) is done when those quests' objectives are, not
-- when you get there. In one of those areas (N.questing = the quests there) the directions
-- show the objectives, and the arrow still leads to the stop's spot until you've been
-- there (d.spotReached); after that the route waits while you're in the area
-- (N.QuestPaused). Leave before they're done and the route leads back. Then on to the
-- next stop.
---------------------------------------------------------------------------

N.QUEST_CHECK = 0.5 -- seconds between checks
-- The stop's quests done while you're in their area (or after being at its spot): the stop
-- is done. Done outside the area: it's a plain stop again, reached by going there.
local questCheckAt, questCheckVersion = -math.huge, nil

local function QuestActive(id)
  local Q = C_QuestLog
  if not Q then return false end
  local secret = ns.IsSecret or function() return false end
  local complete = Q.IsComplete and Q.IsComplete(id)
  if complete and not secret(complete) then return false end
  local on = Q.IsOnQuest and Q.IsOnQuest(id)
  if Q.IsOnQuest and not secret(on) and not on then return false end -- abandoned or turned in
  return true -- (hidden in combat: still open, until known otherwise)
end
N.QuestActive = QuestActive

local function QuestingOn()
  return ns.settings and ns.settings.gps.questing ~= false and not N.loop and not N.corpse and ns.Layers
    and ns.Layers.QuestsAt
end

-- The quest route's stops (asked 2026-10-06): within this of a quest's spot (one with no area too), it's being done.
N.QUEST_SPOT_YD = 80
-- Quests turned in (QUEST_TURNED_IN) or dropped (QUEST_REMOVED) this session: their stops are done.
N.questsGone = {}
-- Whether quest `id` is in the log: true, false, or nil when the game hides it (in combat).
local function InLog(id)
  local Q = C_QuestLog
  if N.questsGone[id] then return false end
  if not (Q and Q.IsOnQuest) then return nil end
  local on = Q.IsOnQuest(id)
  if ns.IsSecret and ns.IsSecret(on) then return nil end
  return on and true or false
end
-- Whether a quest route stop's part is done: a turn-in's quest gone from the log (turned in), a quest's spot its
-- objectives done (or the quest gone). False for any other stop.
function N.QuestStopDone(d)
  local id = d and d.quest
  if not id then return false end
  -- (a quest to pick up, 1.4.17: done once it's in the log, accepted; or turned in already. Never by its absence)
  if d.pickup then
    local Q = C_QuestLog
    local on = Q and Q.IsOnQuest and Q.IsOnQuest(id) -- (not InLog: one dropped earlier this session, picked up again)
    if on and not (ns.IsSecret and ns.IsSecret(on)) then return true end
    local QZ = ns.QuestieData
    return QZ and QZ.QuestDone and QZ.QuestDone(id) or false
  end
  local on = InLog(id)
  if on == false then return true end
  if d.turnin then return false end
  local Q = C_QuestLog
  local complete = Q and Q.IsComplete and Q.IsComplete(id)
  if ns.IsSecret and ns.IsSecret(complete) then return false end
  return complete and true or false
end
-- Quest `id` turned in or dropped (`title`, its name, for stops saved before they carried their quest): every stop
-- of the route for it is done (asked 2026-10-06: "that matching stop name is complete"). The next stop's is left to
-- CheckArrival (it moves on as on arriving); later ones are taken out. Returns how many were.
function N.OnQuestGone(id, title)
  if not id then return 0 end
  N.questsGone[id] = true
  N.ForgetQuest(id) -- (left out of quest routes: moot now)
  local removed = 0
  for i = #N.stops, 1, -1 do
    local d = N.stops[i]
    local match = d.quest == id
      or (not d.quest and d.questRoute and title and (d.name == title or d.name == N.TurnInName(title)
        or d.name == "Turn in: " .. title))
    if match then
      if i == 1 then
        d.quest, d.questDone = id, true
      else
        table.remove(N.stops, i)
        removed = removed + 1
      end
    end
  end
  if removed > 0 then
    N.reorderDue = true
    Changed()
  end
  return removed
end
-- Quests finished since the quest route was made, their turn-in not on it (asked 2026-11-11 for 1.2.3: "show the
-- quest route glow button when quests are completed too so turn ins are added to the route just like new quests
-- suggest a re route"): the Sprint icon pulses in the directions (N.questRouteStale), and chat says so once a quest.
-- N.questsDoneSeen: the log's quests found finished at the last look (questID -> true). The first look of a session,
-- and the quest route made (`seed`), only note them: a quest already finished then is no news.
N.questsDoneSeen = {}
function N.HasTurnIn(id)
  for _, d in ipairs(N.stops) do
    if d.quest == id and d.turnin then return true end
  end
  return false
end
-- `ids`: the quest log's questIDs (Layers.LogQuests). Returns the first quest found newly finished whose turn-in
-- the quest route lacks, or nil.
function N.CheckQuestsDone(ids, seed)
  local Q = C_QuestLog
  if not (Q and Q.IsComplete and ids) then return nil end
  local secret = ns.IsSecret
  if seed or not N.questsDoneSeeded then
    N.questsDoneSeen, N.questsDoneSeeded = {}, true
    seed = true
  end
  local onRoute = not seed and N.OnWholeQuestRoute()
  -- (1.4.16, "Add turn-ins to the current quest route", `questAddTurnins`: on, the turn-in goes in by itself, put where it
  -- fits (G.QueueQuestAdd) or the whole route made again ("reroute by itself" on); off, only the Sprint icon pulses)
  local add, auto = N.QuestAddTurnins(), N.QuestAutoReroute()
  local found, stale
  for _, id in ipairs(ids) do
    local done = Q.IsComplete(id)
    if not (secret and secret(done)) then -- (hidden in combat: looked at again after it)
      if done and not N.questsDoneSeen[id] then
        N.questsDoneSeen[id] = true
        if onRoute and not N.HasTurnIn(id) and N.QuestRouteTakes(id) then
          found = found or id
          if add and not auto and ns.GPS and ns.GPS.QueueQuestAdd then
            ns.GPS.QueueQuestAdd(id, "turnin")
          else
            stale = true
            if not (add and auto) then
              ns.Print(L["Quest complete: click the quest route button (Sprint) again to add its turn-in to your route."])
            end
          end
        end
      elseif not done then
        N.questsDoneSeen[id] = nil
      end
    end
  end
  if stale then N.MarkQuestRouteStale(not add) end
  return found
end
-- Whether the quest route would take finished quest `id`'s turn-in: not one the player left out, and with "only tracked
-- quests" on (`questTrackedOnly`) one tracked. (Else the Sprint icon pulsed, and the route was made again, for a turn-in
-- it never takes.)
-- ("Objectives only" on, `questObjectivesOnly`: no turn-in; the Quest Route button's toggles, QuestWays.lua)
function N.QuestRouteTakes(id)
  if N.QuestDropped({ quest = id, turnin = true }) then return false end
  local st = ns.settings and ns.settings.gps
  if st and st.questObjectivesOnly then return false end
  local tracked = st and st.questTrackedOnly
  local Lay = ns.Layers
  if tracked and Lay and Lay.QuestTracked and not Lay.QuestTracked(id) then return false end
  return true
end
-- Whether the quest route would take a quest just picked up (its objectives): not with "Turn-ins only" on
-- (`questTurninsOnly`).
function N.QuestRouteTakesNew()
  local st = ns.settings and ns.settings.gps
  return not (st and st.questTurninsOnly)
end
-- (1.4.16, Kooki3z 2026-12-17: "add toggles to include new quests and/or turn ins in the current quest route"; the Quest
-- Route button's Objectives and Turn-ins menus, QuestWays.lua, and Options > Routing > Quest Route: one setting each)
-- Whether a quest picked up on a Quest Route goes into it by itself (`questAddNew`), and a finished quest's turn-in
-- (`questAddTurnins`). On (the default): put in where it fits best, the rest of the route kept (G.QueueQuestAdd), or
-- the whole route made again with "Quest route: reroute by itself" on, as before. Off: the Sprint icon pulses in the
-- directions till clicked, "reroute by itself" or not. Only ever inside a Quest Route the player made
-- (N.OnWholeQuestRoute): never one started.
function N.QuestAddNew()
  local st = ns.settings and ns.settings.gps
  return not (st and st.questAddNew == false)
end
function N.QuestAddTurnins()
  local st = ns.settings and ns.settings.gps
  return not (st and st.questAddTurnins == false)
end
-- A quest picked up (QUEST_ACCEPTED; `id` its questID, nil when the event hasn't it): on a Quest Route that takes new
-- quests, put in (G.QueueQuestAdd), the route made again ("reroute by itself"), or the Sprint icon pulsing. True when
-- the Quest Route was told.
function N.OnQuestPickedUp(id)
  if not (N.OnWholeQuestRoute() and N.QuestRouteTakesNew()) then return false end
  local add, auto = N.QuestAddNew(), N.QuestAutoReroute()
  if add and not auto and id and ns.GPS and ns.GPS.QueueQuestAdd then
    ns.GPS.QueueQuestAdd(id, "new")
    return true
  end
  -- (the arrow window shows the Sprint icon until rebuilt; or rebuilt by itself, both options on)
  N.MarkQuestRouteStale(not add)
  if not (add and auto) then
    ns.Print(L["New quest: click the quest route button (Sprint) again to add it to your route."])
  end
  return true
end
-- The quest route lacks a quest picked up or finished: the Sprint icon pulses in the directions, or with the option on
-- (asked 2026-11-12, `questAutoReroute`, Options > Routing; offered once at the icon's first click,
-- GPS.QuestRerouteClick) the quest route is made again by itself (GPS.AutoQuestRoute: after a moment, not in combat).
function N.QuestAutoReroute()
  local st = ns.settings and ns.settings.gps
  return st and st.questAutoReroute and true or false
end
-- (`noAuto`: only the Sprint icon, never made again by itself: "Add new quests" or "Add turn-ins" off)
function N.MarkQuestRouteStale(noAuto)
  if not N.OnWholeQuestRoute() then return end -- (a route to one quest: nothing to make again)
  N.questRouteStale = true
  if not noAuto and N.QuestAutoReroute() and ns.GPS and ns.GPS.AutoQuestRoute then ns.GPS.AutoQuestRoute() end
end
-- A quest's turn-in stop's name ("Turn in: <quest>"), and whether a name is one.
function N.TurnInName(title)
  return Format(L["Turn in: %s"], title)
end
function N.IsTurnInName(name)
  if type(name) ~= "string" then return false end
  if name:find("^Turn in: ") then return true end -- (a stop saved in English)
  local pre, post = L["Turn in: %s"]:match("^(.-)%%s(.*)$")
  return pre ~= nil and name:sub(1, #pre) == pre and (post == "" or name:sub(-#post) == post) and #name > #pre + #post
end
-- A quest's stop on the map (its objective's or turn-in's icon, double-clicked; asked 2026-10-08 in the live game: a
-- stop made so was a plain one, tied to its quest only through a traced area, and with the area not traced it showed
-- no objectives and wasn't done when the quest was): the stop carries its quest, as the Quest Route's do.
function N.QuestStop(stop, id)
  if not (stop and id) then return stop end
  stop.quest, stop.questRoute = id, true
  local Q = C_QuestLog
  local complete = Q and Q.IsComplete and Q.IsComplete(id)
  if complete and not (ns.IsSecret and ns.IsSecret(complete)) then
    stop.turnin = true
    if stop.name and not N.IsTurnInName(stop.name) then stop.name = N.TurnInName(stop.name) end
  end
  if ns.Layers and ns.Layers.AtQuestNpc then ns.Layers.AtQuestNpc(stop) end -- (a turn-in: at its NPC, with its height)
  return stop
end
-- Later quest route stops whose part is done already (an objective finished on the way): taken out. (Nothing is
-- added for a quest done: the route goes on to the stops left, or ends; the user, 2026-10-08: "I'd rather it just stop
-- routing after quest is complete".)
function N.PruneQuestStops()
  local removed = 0
  for i = #N.stops, 2, -1 do
    if N.QuestStopDone(N.stops[i]) then
      table.remove(N.stops, i)
      removed = removed + 1
    end
  end
  if removed > 0 then
    N.reorderDue = true
    Changed()
  end
  return removed
end

-- The stop's quests still to do, sorted. Remembers every quest whose area holds the stop
-- (d.quests): a quest finished drops out of the areas, but still counts as the stop's.
local function StopQuests(d)
  for _, id in ipairs(ns.Layers.QuestsAt(d.cont, d.x, d.y)) do
    d.quests = d.quests or {}
    d.quests[id] = true
  end
  local open = {}
  for id in pairs(d.quests or {}) do
    if QuestActive(id) then open[#open + 1] = id end
  end
  table.sort(open)
  return open
end

-- Every QUEST_CHECK seconds (Status): the next stop's quests, and whether the player is in
-- one of their areas. Sets N.questing, and d.questDone once its quests are all done.
function N.QuestCheck(px, py, cont)
  local d = N.dest
  if not QuestingOn() then
    N.questing, N.areaQuests = nil, nil
    return
  end
  local now = GetTime()
  if now - questCheckAt < N.QUEST_CHECK and questCheckVersion == version then return end
  questCheckAt, questCheckVersion = now, version
  local L = ns.Layers
  -- keep the areas around the player traced, even with the quest areas layer off
  if L.EachArea and C_Map and C_Map.GetBestMapForUnit then
    L.EachArea(cont, px, py, 0, { C_Map.GetBestMapForUnit("player") }, function() end)
  end
  -- the open quests whose areas the player is in (on the way anywhere: N.areaQuests)
  local at = L.QuestsAt(cont, px, py)
  if d and N.PruneQuestStops() > 0 then d = N.dest end -- (later quest stops done on the way: out)
  if not d then -- no route: just the areas you're in (the arrow window shows them)
    N.questing, N.areaQuests = nil, at[1] and at or nil
    return
  end
  -- in the quest area of a later stop: that stop first (already here: faster to do it now)
  local destHere = false
  for _, id in ipairs(L.AreaContains and at or {}) do
    if L.AreaContains(id, d.cont, d.x, d.y) then destHere = true end
  end
  if at[1] and #N.stops > 1 and L.AreaContains and not destHere and not N.keepOrder then -- (not a listed order's)
    for i = 2, #N.stops do
      local s = N.stops[i]
      local hit = false
      for _, id in ipairs(at) do
        if L.AreaContains(id, s.cont, s.x, s.y) then
          s.quests = s.quests or {}
          s.quests[id] = true
          hit = true
        end
      end
      if hit and not s.questDone then
        table.insert(N.stops, 1, table.remove(N.stops, i))
        Changed()
        d = N.dest
        questCheckVersion = version
        break
      end
    end
  end
  if d.quest then
    -- A quest route stop (its `quest`; asked 2026-10-06): done by the quest, never by getting there. Its objectives
    -- done (or the quest gone from the log) for a quest's spot, the quest turned in for a turn-in. Near it
    -- (QUEST_SPOT_YD, a quest with no area too) or in its area, it's what to do now: its objectives, or turning it in;
    -- once its spot's been reached the route waits there (QuestPaused), and leaving leads back.
    if N.QuestStopDone(d) then
      d.questDone = true
      N.questing, N.questTurnIn = nil, nil
      N.areaQuests = at[1] and at or nil
      return
    end
    -- (a quest to pick up: no objectives to show yet; at its giver the stop waits, CheckArrival, till it's accepted)
    if d.pickup then
      N.questing, N.questTurnIn = nil, nil
      N.areaQuests = at[1] and at or nil
      return
    end
    local near = d.cont == cont and (d.x - px) ^ 2 + (d.y - py) ^ 2 <= N.QUEST_SPOT_YD ^ 2
    local inArea = not d.turnin and L.AreaContains and L.AreaContains(d.quest, cont, px, py)
    local was = N.questing
    if near or inArea then
      N.questing, N.questTurnIn = { d.quest }, d.turnin and true or nil
    else
      N.questing, N.questTurnIn = nil, nil
    end
    if was and not N.questing then N.route = nil end -- left it: the route leads back
    local other = {}
    for _, id in ipairs(at) do
      if id ~= d.quest then other[#other + 1] = id end
    end
    N.areaQuests = other[1] and other or nil
    return
  end
  N.questTurnIn = nil
  local open = StopQuests(d)
  if d.quests and #open == 0 then
    -- all done: in the quest's area (or been at the spot), this stop is reached
    -- (CheckArrival moves on); outside it, it's reached by going there, like any stop
    local inArea = N.questing ~= nil -- in the area at the last check
    for id in pairs(d.quests) do
      if L.AreaContains and L.AreaContains(id, cont, px, py) then inArea = true end
    end
    if inArea or d.spotReached then d.questDone = true end
    N.questing = nil
    N.areaQuests = at[1] and at or nil
    return
  end
  local here, inside, stopQuest = {}, {}, {}
  for _, id in ipairs(at) do inside[id] = true end
  for _, id in ipairs(open) do
    stopQuest[id] = true
    if inside[id] then here[#here + 1] = id end
  end
  local was = N.questing
  N.questing = here[1] and here or nil
  if was and not N.questing then N.route = nil end -- left the area: the route leads back
  -- other quest areas the player is in (not the stop's): shown with the directions
  local other = {}
  for _, id in ipairs(at) do
    if not stopQuest[id] then other[#other + 1] = id end
  end
  N.areaQuests = other[1] and other or nil
end

-- A quest's area hidden or shown again by the player (Layers.ToggleQuestArea, item 215): the areas looked at again at
-- once (N.QuestCheck, N.GuideQuestHold), not at their next look.
function N.QuestAreasChanged()
  questCheckAt = -math.huge
  if N.questHoldLook then N.questHoldLook.at = -math.huge end
end
-- In the stop's quest area, and its spot already reached: the route waits, no arrow.
function N.QuestPaused()
  return N.questing ~= nil and N.dest ~= nil and N.dest.spotReached == true
end

-- The quests being done here (default: the stop's, N.questing), for the directions:
-- { { text, r, g, b }, ... } (titles in gold, objectives white, finished ones gray).
function N.QuestLines(ids)
  local out = {}
  for _, id in ipairs(ids or N.questing or {}) do
    local title, objectives = ns.Layers.QuestObjectives(id)
    out[#out + 1] = { title or string.format(L["Quest %d"], id), 1, 0.82, 0 }
    for _, o in ipairs(objectives) do
      if o.finished then out[#out + 1] = { o.text, 0.55, 0.55, 0.55 } else out[#out + 1] = { o.text, 1, 1, 1 } end
    end
  end
  return out
end

-- Whether the player, on level `cont`, is inside the dungeon or raid whose way in stop `d` is (the stop on its
-- continent within ENTRANCE_STOP_YD of one of its entrances).
N.ENTRANCE_STOP_YD = 30
function N.EnteredStopInstance(d, cont)
  local info = cont and cont ~= d.cont and ns.Instances and ns.Instances[cont]
  if not info then return false end
  for _, e in ipairs(info.entrances or {}) do
    if e[1] == d.cont and (e[2] - d.x) ^ 2 + (e[3] - d.y) ^ 2 <= N.ENTRANCE_STOP_YD ^ 2 then return true end
  end
  return false
end

-- Other addons told of each stop reached (API 14, OnArrive, asked 2026-10-05 for a companion's arrival
-- effects): owner -> fn(info), info = { x, y, cont, name, last (the trip's last stop), kind ("stop", "boss") }.
N.arriveHooks = {}
function N.TellArrived(d, last)
  if not next(N.arriveHooks) then return end
  local info = { x = d.x, y = d.y, cont = d.cont, name = d.name, last = last and true or false,
    kind = d.boss and "boss" or "stop" }
  for owner, fn in pairs(N.arriveHooks) do
    -- (the tutorial's demo trip: only AzerothGPS's own arrival effect, no companion or the tips told of it)
    if N.demoRoute and owner ~= "AzerothGPS" then fn = nil end
    local ok, err = true, nil
    if fn then ok, err = pcall(fn, info) end
    if not ok and ns.GPS and ns.GPS.LogError then ns.GPS.LogError("arrival hook " .. tostring(owner), err) end
  end
end

-- Reaching a stop that isn't the last one moves on to the next stop; reaching the last
-- one marks the trip as arrived (cleared a few seconds later by Tick). A questing stop
-- (see above) is reached when its quests are done, not by getting there.
-- Whether the route's walk to stop `d` (the next) is done where the player stands: what's left of it shows as 0 yd
-- (under ZERO_YD), no ride left on the way, and its end by the player (within ARRIVED_YD). Asked 2026-11-23, Kooki3z:
-- "if player gets to the entrance or anything and it says 0 yds 0 s then we arrived (assuming floor is correct)": a
-- route ending short of the stop (a dungeon's door for a stop inside it, N.OutsideInstances; the end of the roads near)
-- sat at "0 yd 0 s" never arriving. CheckArrival's floor checks still say no on a floor known to be another.
N.ZERO_YD = 0.5
function N.RouteDone(d, px, py)
  local r = N.route
  if not (r and d and d == N.dest and px) or r.flying or r.pending or (r.rideSeconds or 0) > 0 then return false end
  if (r.length or math.huge) >= N.ZERO_YD or (r.walkYards or math.huge) >= N.ZERO_YD then return false end
  local last
  for _, p in ipairs(r.parts or {}) do
    if p.stop == 1 then last = p end
  end
  local pts = last and last.pts
  if not (pts and #pts >= 2) then return false end
  return (pts[#pts - 1] - px) ^ 2 + (pts[#pts] - py) ^ 2 <= ARRIVED_YD ^ 2
end

local function CheckArrival(px, py, cont)
  local d = N.dest
  while d do
    if d.corpse then return false end -- at your body: it stays until you're alive (DeathCheck)
    local at = cont == d.cont and math.sqrt((d.x - px) ^ 2 + (d.y - py) ^ 2) <= ARRIVED_YD
    -- (or the route's walk to it done, "0 yd": N.RouteDone; the floor checks below still apply)
    local done = not at and d == N.dest and N.RouteDone(d, px, py)
    if done then at = true end
    -- (a stop on a floor of a building, the player's floor followed there and another: not there yet; Brill's inn,
    -- 2026-10-06: "arrived" on the ground floor under a trainer upstairs)
    if at and N.OffStopFloor(d) then at = false end
    -- (a dungeon's way in deep under the ground, the player outdoors: on the ground over it, N.EntranceUnderGround)
    if at and N.Indoors() == false and N.EntranceUnderGround(d) then at = false end
    -- (a stop in a room reached through a teleporter: only once the player came in by it, N.RoomWatch)
    if at then
      local room = N.StopRoom(d)
      if room and N.roomIn ~= room then at = false end
    end
    -- (and in it, the stop's room: there. Asked 2026-11-17: "once going through the portal technically the player has
    -- arrived", the trainers in sight from its landing)
    if not at and cont == d.cont and N.roomIn and N.StopRoom(d) == N.roomIn then at = true end
    -- (a dungeon's way in the stop, the player through it and inside: there. Item 44, Kooki3z 2026-11-24: no arrival
    -- confetti at a dungeon; the player walked into the portal before standing at its door, and in the dungeon's own
    -- map the stop's spot was never near)
    local entered = not at and N.EnteredStopInstance(d, cont)
    if entered then at = true end
    -- (a stop up or down a floor with no road of its floor near, N.StopOffGround: not by x and y alone. There once the
    -- floor followed is its own, within OFF_FLOOR_ARRIVE_YD of it, or its NPC reached: Kooki3z 2026-11-22, "Arrived"
    -- at the door under an NPC upstairs)
    local off, dz, pending, onFloor, why
    if at and entered then
      why = "entered the dungeon"
    elseif at then
      off, dz, pending = N.StopOffGround(d)
      onFloor = N.OnStopFloor(d)
      why = onFloor and "floor" or done and "route done" or "distance"
      -- (the floor followed here and the stop's height a floor apart: off, whatever the roads by it said. Ironforge,
      -- 2026-11-22: the floor followed 505.5 under Nissa Firestone at 512.5)
      -- (no floor followed on the roads: the world grid's, for a stop in a building, FloorNear's `grid`; #1060)
      local fz = not onFloor and not off and FloorNear(d, true)
      if fz and math.abs(fz - N.StopHeight(d)) > N.OFF_FLOOR_Z then
        off, dz = N.StopHeight(d) > fz and "up" or "down", math.abs(fz - N.StopHeight(d))
      end
      -- (no floor followed, out on the land: the ground under the player far under the stop. Kooki3z 2026-11-23,
      -- "Thunderbluff flight master says arrived 45yd under it")
      local under = not onFloor and not off and N.PlayerUnderStop(d, px, py)
      if under then off, dz = "up", under end
    end
    -- (an NPC's stop a floor off with no road of its floor (its floor never followed there): only its window opening, or
    -- its floor followed after all. Kooki3z 2026-11-22, the debug lines at the Canals library: "within 3 yd" at the door
    -- right under Acolyte Dellis (2.9 yd, the floor followed 99.0 against her 104.8), and before that "npc reached"
    -- from downstairs, targeted 7.4 yd across and 4.8 below: the game's interact range is 3D, about 10 yd, and reaches
    -- through a floor. Neither can tell the door from her side upstairs, and the floor followed goes stale a few
    -- seconds into a building with no inside roads (TRACK_STALE), so "unknown" can't tell them either. Other stops a
    -- floor off (no NPC, or the roads not ready yet, `pending`): within OFF_FLOOR_ARRIVE_YD, or the NPC in range)
    local npcOff = off ~= nil and d.npcId ~= nil
    if at and (off or pending) and not onFloor then
      local d2 = (d.x - px) ^ 2 + (d.y - py) ^ 2
      if npcOff then
        -- (right by it, NPC_BY_YD, with no floor followed known to be another: there. Kooki3z 2026-11-23, 1 yd from
        -- Nissa Firestone on her balcony, "this should count as arrived"; the Dellis door is 2.9 yd off her spot)
        local fz = FloorNear(d)
        local by = N.NpcByYd(d)
        if d2 <= by ^ 2 and not (fz and math.abs(fz - N.StopHeight(d)) > N.OFF_FLOOR_Z) then
          why = string.format("within %d yd", by)
        else
          at = false
        end
      elseif d2 > N.OFF_FLOOR_ARRIVE_YD ^ 2 or N.ClimbAhead(d) then
        -- (the route to it still climbing to its floor ahead: not by x and y under or beside it, N.ClimbAhead; #1064)
        at = false
      else
        why = "within 3 yd"
      end
    end
    if not at and cont == d.cont and N.NpcReached(d) then
      if d.npcMet then
        at, why = true, "npc window"
      elseif not N.OnStopFloor(d) and (N.StopOffGround(d)
          or (FloorNear(d) and math.abs(FloorNear(d) - N.StopHeight(d)) > N.OFF_FLOOR_Z)) then
        at = false -- (targeted in range, a floor off: through the floor, maybe)
      else
        at, why = true, "npc reached"
      end
    end
    if d.quest and QuestingOn() and not d.questDone then
      -- a quest route stop: done by its quest (QuestCheck), not by getting there; there, it waits
      if N.QuestStopDone(d) then
        d.questDone = true
      elseif at then
        d.spotReached = true
      end
      at = false
    end
    if not d.questDone and at and QuestingOn() and d.quests and StopQuests(d)[1] then
      d.spotReached = true -- at the spot, its quests still open: stay (see QuestCheck)
      at = false
    end
    -- a guide's step: done when its guide checks it off, not by getting there, nor by its place's quest done (QuestCheck's
    -- `questDone`) or a service's window opened by it (N.OnService's `served`) before the guide moves on (item 206: taken
    -- out, the guide turned itself off)
    -- (a Shopping List vendor's: there, it waits until what it's for is bought, its window shut or the player walks
    -- off; ShoppingRoute.lua's Sh.HoldStop)
    if d.shop and ns.Shopping and ns.Shopping.HoldStop then at = ns.Shopping.HoldStop(d, at) end
    if N.IsGuideStop(d) then break end
    if d.boss then -- a boss: done when it dies (wherever you are), not by getting there
      at = false
      if not d.bossDone and N.BossDead(d) then d.bossDone = true end
    end
    if not (d.questDone or d.served or d.bossDone or at) then break end
    -- (a farming loop's node still cooling down, every one is: not reached until it's ready, N.FarmSkipCooling)
    if N.loop and #N.stops > 1 and N.FarmCoolLeft(d) then break end
    N.ArrivalWhy(d, px, py, cont, why or (d.questDone and "quest") or (d.served and "served") or (d.bossDone and "boss")
      or "?", off, dz, pending)
    pcall(N.NoteReroute, "stop", { detail = why or (d.questDone and "quest") or (d.served and "served")
      or (d.bossDone and "boss") or nil, left = #N.stops - 1 })
    if ns.Feedback and not N.arrivedAt then ns.Feedback.Arrived(d) end
    if not N.arrivedAt then N.TellArrived(d, #N.stops <= 1) end -- (a loop of several never ends)
    if N.loop and #N.stops > 1 then
      -- a loop: this stop goes to the end, on to the next one (not cooling down, N.FarmSkipCooling)
      N.FarmReached(d)
      if ns.Farm then ns.Farm.OnLoopStop() end -- (the place in the loop: the progress bar)
      table.insert(N.stops, table.remove(N.stops, 1))
      N.FarmSkipCooling()
      Changed()
      return false
    end
    if #N.stops <= 1 then
      -- (the last one: the route goes at once; "Arrived" stays up a few seconds, N.Tick. Kept
      -- as the stop until then, running on out of its circle brought the route to it back.)
      N.ByCode(N.Clear) -- (reached: not the player's change, item 206)
      N.arrivedAt = GetTime()
      return true
    end
    table.remove(N.stops, 1)
    N.reorderDue = true
    Changed()
    d = N.dest
  end
  return false
end

-- A leveling guide's stop: the step it's on (its guide's field, N.GUIDE_FIELDS, its key), or one ahead (GuideAhead.lua).
N.GUIDE_FIELDS = { "rxp", "zygor", "polestar", "questify", "apr", "openxp", "flowup", "guidelime", "dugi" }
function N.IsGuideStop(d)
  if type(d) ~= "table" then return false end
  if d.guideAhead then return true end
  for _, f in ipairs(N.GUIDE_FIELDS) do
    if d[f] then return true end
  end
  return false
end

-- A guide's route stays on until the player changes the route (item 206, Kooki3z 2026-12-02: "if player didn't set
-- another route or turn it off themselves it should stay enabled"). Its look (RestedXP.lua's X.Tick and the others), its
-- stop not in the route, its step's place now `key` (nil: none to go to): what to do, for guide module `g` (its
-- `lastKey`, the place it last gave; its `edits`, N.playerEdits when its stop was last in the route) named `label`:
-- * "off": the player's own change since (another route set, the route cleared, its stop removed: N.playerEdits),
--   wherever the guide points now;
-- * "wait": no place to go now, or a route not the player's on (a dungeon's boss route, another addon's: N.ByCode's
--   stops); on, "Waiting for the guide's next step" with no route (N.Status, Arrow.lua), its stop back after;
-- * "put": put its stop in (again: AzerothGPS took it out, or it wasn't put in, the route full).
N.guideWaiting = nil -- (the guide waiting, its label: "RestedXP")
function N.GuideNoStop(g, key, label)
  -- (any of the player's own route changes since: off, whatever the guide points at now. Before, only while it still
  -- pointed at the same place: a player's Quest Route, RestedXP Route or map click with the guide moved on (or its arrow
  -- off) meanwhile had the guide's stop put back first over it, the guide on for good; a player's report on 1.4.4.2,
  -- Kooki3z 2026-12-02: "Zygor will get set to 'On' and I cant interact with any of the map options")
  if g.edits == nil then g.edits = N.playerEdits end -- (on since a /reload: from now)
  if g.edits ~= N.playerEdits then return "off" end
  N.guideWaiting = label
  if not key then return "wait" end
  for _, d in ipairs(N.stops) do
    -- (a TomTom waypoint the guide's own addon set, TomTomStandIn.lua: its own step again, never waited behind; item 241)
    local own = d.tomtomGuide and ns[d.tomtomGuide] == g
    if (d.byCode and not own) or d.boss then return "wait" end
  end
  N.guideWaiting = nil
  return "put"
end
-- The end of a guide's look: whether its stop is in the route now (N.GuideNoStop's `edits`; not waiting).
function N.GuideSeen(g, has)
  if not has then return end
  g.edits = N.playerEdits
  N.guideWaiting = nil
  N.guideStep = nil
end
-- A guide turned on or off: nothing seen yet, nor waited for.
function N.GuideReset(g)
  g.lastKey, g.edits = nil, N.playerEdits -- (the player's changes counted from here: N.GuideNoStop)
  N.guideWaiting = nil
  N.guideStep, g.hearthSeen = nil, nil
end

-- A guide's step with no place to go (item 262, Kooki3z 2026-12-09: RestedXP's "Hearth to Freewind Post" step and the
-- route still on the step before's "Talk to Tatternack"; a hearth, a train, a create, a use-item or a "fly to" step has
-- no waypoint). Never the step before's place kept: what the step says, as the directions (N.guideStep, N.Status and
-- Arrow.lua, with no route), or where it leads:
-- * a hearth: "Use your Hearthstone (to Freewind Post)" with its icon (no button: nothing protected from a guide's look,
--   item 263); on its cooldown (or with none in the bags), the route to where it lands (Teleports.Home) instead, the time
--   left said; taken (moved N.GUIDE_HEARTH_JUMP_YD or more between two looks, onto another level: a loading screen), or
--   that place reached, the guide's next step with a place (`ahead`) till the guide moves on itself;
-- * "Fly to X": the route to X's flight master (the route's flights take it, from the nearest flight master);
-- * the rest (train, create, use an item, ...): its text, no route.
-- For every guide's route (RestedXP, Zygor, ...): `g` its module, `step` its step's id (nil: the guide has a place now,
-- nothing said), `text` its text, `tag` its kind as the guide names it (RestedXP's element tags, Zygor's goal actions),
-- `ahead` a function giving the guide's next step with a place (an ahead row, GuideAhead.lua's), `cast` the spell or
-- item its step names ({ spell, item }: its icon said with it, N.GuideCastIcon). Returns a row
-- { x, y, cont, z, name, guide, npcText, key, step } to route to, or nil.
N.guideStep = nil -- { text, icon }: the directions for a guide's step with no place to go
N.GUIDE_HEARTH_JUMP_YD, N.GUIDE_HEARTH_HOME_YD = 300, 60
N.GUIDE_HEARTH_ICON = "Interface\\Icons\\INV_Misc_Rune_01"
N.GUIDE_KIND_TAGS = { hs = "hearth", hearth = "hearth", fly = "fly", train = "train", trainer = "train",
  create = "create", craft = "create", use = "use" }
function N.GuideStepKind(text, tag)
  local t = N.StepText(text, false, true)
  if not t then return nil end
  local low = t:lower()
  local function After(p)
    local _, e = low:find(p)
    if not e then return nil end
    local d = t:sub(e + 1):gsub("%s*%b()$", ""):gsub("[%.!]+$", ""):gsub(" +$", "")
    return d ~= "" and d or nil
  end
  local kind = tag and N.GUIDE_KIND_TAGS[tag]
  if kind == "hearth" or low:find("^hearth") or low:find("^use your hearthstone") then
    return "hearth", After("^hearth to ") or After("^hearthstone to ") or After("^use your hearthstone to "), t
  end
  if kind == "fly" or low:find("^fly to ") then return "fly", After("^fly to "), t end
  return kind or "text", nil, t
end

-- X's flight master (its name, English or the game's, as the guides write it): { cont, x, y, name }, or nil. The
-- player's faction's first.
function N.FlightMasterNamed(name)
  if type(name) ~= "string" or name == "" then return nil end
  local want = name:lower()
  local okF, fac = pcall(function() return UnitFactionGroup("player") end)
  local best
  for cont, list in pairs(ns.Pois or {}) do
    for _, p in ipairs(list) do
      if p[1] == 1 and type(p[4]) == "string" then
        local en = p[4]:lower()
        local shown = (ns.PoiName and ns.PoiName(p) or p[4]):lower()
        if en:find(want, 1, true) == 1 or shown:find(want, 1, true) == 1 then
          local spot = { cont = cont, x = p[2], y = p[3], name = name }
          if not (okF and fac) or not p[6] or string.find(p[6], fac, 1, true) then return spot end
          best = best or spot
        end
      end
    end
  end
  return best
end

-- A guide's step that casts a spell or uses an item (item 280, Kooki3z 2026-12-10: RestedXP's "Cast [Teleport:
-- Orgrimmar]" said as text alone; "should show the teleport icon if the step is to teleport", and 2026-12-11: any spell
-- or item a step casts or uses, a campfire, a quest item): its icon, the one the route's own teleport leg shows for a
-- teleport (GPSFrame's G.UseTexture of that spell or item), or nil. `spell`, `item`: the ids the step names (RestedXP's
-- `.cast`, `.use`, `.usespell`; Zygor's cast and use goals); else the spell or item the step's text says to cast or use
-- (Polestar's, Questify's and the other guides' steps give text alone): N.GuideCastNamed. Never a step that only names
-- one ("Train [Teleport: Orgrimmar]"), nor a plain step.
N.GUIDE_CAST_VERBS = { "cast ", "use " }
-- (a spell's or item's icon by its id: G.UseTexture's, the route's leg's; nil for the question mark: the game hasn't it)
function N.CastTexture(spell, item)
  local t = spell and { spell = tonumber(spell) } or item and { item = tonumber(item) }
  if not (t and (t.spell or t.item)) then return nil end
  local G = ns.GPS
  local tex
  if G and G.UseTexture then
    tex = G.UseTexture(t)
  elseif t.spell then
    tex = (C_Spell and C_Spell.GetSpellTexture and C_Spell.GetSpellTexture(t.spell))
      or (GetSpellTexture and GetSpellTexture(t.spell))
  else
    tex = (C_Item and C_Item.GetItemIconByID and C_Item.GetItemIconByID(t.item)) or (GetItemIcon and GetItemIcon(t.item))
  end
  if tex == 134400 then return nil end
  return tex
end
-- (a spell's or item's icon by its name, as the game knows it: a spell the character has, an item it has seen)
function N.CastTextureNamed(name)
  if type(name) ~= "string" or name == "" then return nil end
  local tex
  if C_Spell and C_Spell.GetSpellTexture then
    local ok, v = pcall(C_Spell.GetSpellTexture, name)
    if ok then tex = v end
  end
  if tex == 134400 or tex == "" then tex = nil end
  if not tex and GetSpellTexture then
    local ok, v = pcall(GetSpellTexture, name)
    if ok then tex = v end
  end
  if tex == 134400 or tex == "" then tex = nil end -- (the question mark: no such spell)
  for _, info in ipairs({ C_Item and C_Item.GetItemInfo or false, GetItemInfo or false }) do
    if tex then break end
    if info then
      local ok, v = pcall(function() return select(10, info(name)) end)
      if ok then tex = v end
    end
  end
  if tex == 134400 or tex == "" then return nil end
  return tex
end
-- The icon of the spell or item the text says to cast or use ("Cast Teleport: Orgrimmar", "Use the [Extra-Dimensional
-- Ghost Revealer] on ..."): a teleport of Teleports.lua's lists first (by the game's name or the English one: the
-- route's leg's icon), else the icon the guide's own text puts by it (RestedXP's `|T135805:0|t[Basic Campfire]`), else
-- the bracketed name's (or the words after the verb's) as the game knows it. Nil without the verb, or none known.
function N.GuideCastNamed(text)
  local t = N.StepText(text, true, true)
  if not t then return nil end
  local low = t:lower()
  local verb
  for _, v in ipairs(N.GUIDE_CAST_VERBS) do
    if low:sub(1, #v) == v then verb = v break end
  end
  if not verb then return nil end
  local function Has(name)
    return type(name) == "string" and name ~= "" and low:find(name:lower(), 1, true) ~= nil
  end
  local T = ns.Teleports
  if T then
    for _, r in ipairs(T.SPELLS or {}) do
      if Has(ns.SpellName and ns.SpellName(r[1])) or Has("Teleport: " .. r[5]) then return N.CastTexture(r[1]) end
    end
    for _, r in ipairs(T.PARTY_PORTALS or {}) do
      if Has(ns.SpellName and ns.SpellName(r[1])) or Has("Portal: " .. r[5]) then return N.CastTexture(r[1]) end
    end
    local recall = T.ASTRAL_RECALL
    if recall and (Has(ns.SpellName and ns.SpellName(recall)) or Has("Astral Recall")) then return N.CastTexture(recall) end
  end
  -- (the guide's own icon in its text: a file id or a path)
  local own = type(text) == "string" and text:match("|T([^:|]+)[:|]")
  if own and own ~= "" then return tonumber(own) or own end
  local name = t:match("%[(.-)%]")
  if not name then
    -- (the words after the verb, up to where the step says what to do with it: "Use Hearthstone", "Cast Frost Armor")
    name = t:sub(#verb + 1):gsub("^[Tt]he ", ""):gsub("^[Yy]our ", ""):gsub("^[Aa]n? ", "")
    name = name:gsub(" on .*$", ""):gsub(" to .*$", ""):gsub(" at .*$", ""):gsub(" in .*$", ""):gsub(" until .*$", "")
    name = name:gsub("[%.,!;]+.*$", ""):gsub(" +$", "")
  end
  return N.CastTextureNamed(name)
end
function N.GuideCastIcon(spell, item, text)
  return N.CastTexture(spell, nil) or N.CastTexture(nil, item) or N.GuideCastNamed(text) or nil
end

function N.GuideNoPlace(g, step, text, tag, ahead, cast)
  if step == nil then
    N.guideStep, g.hearthSeen = nil, nil
    return nil
  end
  local kind, dest, t = N.GuideStepKind(text, tag)
  if not t then
    N.guideStep = nil
    return nil
  end
  local T = ns.Teleports
  if kind == "hearth" then
    local px, py, pc = Geo.PlayerWorld()
    local home = T and T.Home and T.Home()
    local h = g.hearthSeen
    if not h or h.step ~= step then
      h = { step = step }
      g.hearthSeen = h
    end
    if not h.done and px and pc then
      if h.cont and (Geo.Base(pc) ~= Geo.Base(h.cont)
          or (px - h.x) ^ 2 + (py - h.y) ^ 2 > N.GUIDE_HEARTH_JUMP_YD ^ 2) then
        h.done = true -- (a loading screen since the last look: hearthed)
      elseif home and Geo.Base(home.cont) == Geo.Base(pc)
          and (px - home.x) ^ 2 + (py - home.y) ^ 2 <= N.GUIDE_HEARTH_HOME_YD ^ 2 then
        h.done = true -- (there already: walked, flown)
      end
      h.x, h.y, h.cont = px, py, pc
    end
    if h.done then
      N.guideStep = nil
      return ahead and ahead() or nil
    end
    local to = dest or (home and home.name)
    local item, ready = nil, false
    if T and T.Hearthstone then item, ready = T.Hearthstone() end
    if ready then
      N.guideStep = { text = to and Format(L["Use your Hearthstone (to %s)"], to) or Format(L["Use %s"], L["your Hearthstone"]),
        icon = N.GUIDE_HEARTH_ICON }
      return nil
    end
    -- (on its cooldown, or none in the bags: the way to where it lands instead)
    local spot = home or (dest and T and T.Place and T.Place(dest))
    local name
    if item then
      local left = T.CooldownLeft and T.CooldownLeft({ item = item }) or 0
      name = Format(L["Hearthstone ready in %s: going to %s"], Format(L["%d min"], math.max(1, math.ceil(left / 60))),
        to or "?")
    else
      name = Format(L["No Hearthstone in your bags: going to %s"], to or "?")
    end
    N.guideStep = { text = name, icon = N.GUIDE_HEARTH_ICON }
    if not spot then return nil end
    return { x = spot.x, y = spot.y, cont = spot.cont, name = name, npcText = name, key = "hearth:" .. tostring(step),
      step = tostring(step) }
  end
  g.hearthSeen = nil
  if kind == "fly" then
    local fm = N.FlightMasterNamed(dest)
    N.guideStep = { text = t }
    if fm then
      return { x = fm.x, y = fm.y, cont = fm.cont, name = N.StepText(t) or t, npcText = t,
        key = "fly:" .. tostring(step) .. ":" .. dest, step = tostring(step) }
    end
    return nil
  end
  -- (a spell cast, or an item used: its icon in the arrow's place, as a hearth's; item 280)
  N.guideStep = { text = N.StepText(t) or t,
    icon = N.GuideCastIcon(cast and cast.spell, cast and cast.item, text) or nil }
  return nil
end

-- A stop that stays when it's reached (CheckArrival keeps it): a leveling guide's step (done when its guide checks it
-- off), a boss not dead yet, a quest stop waiting on its quests. Your body (corpse run) has its own words.
function N.StaysOnArrival(d)
  if not d or d.corpse then return false end
  if N.IsGuideStop(d) then return true end
  if d.follow then return true end -- (a group member followed: the stop moves on with them, PartyFollow.lua)
  if d.boss and not d.bossDone then return true end
  if QuestingOn() and not d.questDone and (d.quest or (d.quests and StopQuests(d)[1])) then return true end
  return false
end
-- Standing on such a stop (1.4.4, Kooki3z: "when at a stop that doesn't clear like RestedXP stops and within 2 yards or
-- less ... hold turning the arrow and say "Arrived" under the arrow ... until player moves away more than 2 yds again.
-- The arrow switching back shouldn't require reroute and should be instant"): within HOLD_YD across (2D) of the stop
-- the route leads to, on its continent and not on another floor known (N.OffStopFloor); held until more than
-- HOLD_LEAVE_YD away (a half yard more, so standing right on the ring doesn't flicker it). Looked at every frame by the
-- arrow (Arrow.lua's Update); it reads only the stop and the player, never the route: no reroute.
N.HOLD_YD, N.HOLD_LEAVE_YD = 2, 2.5
N.heldAt = nil -- (the stop held at)
function N.ArrivedHold(px, py, cont)
  local d = N.dest
  if not (d and px and d.x and N.StaysOnArrival(d)) or N.paused then
    N.heldAt = nil
    return false
  end
  cont = N.PlayerLevel(cont)
  local r = N.heldAt == d and N.HOLD_LEAVE_YD or N.HOLD_YD
  local held = cont == d.cont and (d.x - px) ^ 2 + (d.y - py) ^ 2 <= r * r and not N.OffStopFloor(d)
  if not held and N.GuideQuestHold(px, py, cont) then held = true end -- (in its step's quest area: N.GuideQuestHold)
  N.heldAt = held and d or nil
  return held and true or false
end

-- A guide's quest step in its quest's area (1.4.5, Kooki3z: "in like restedXP, often times the location keeps updating
-- but in the quest area, if following restedXP and the step is the quest maybe arrow gets blue arrived look with quest
-- "!" indicator instead of rerouting in the same quest area over and over"). A kill or collect step's waypoint is moved
-- round its quest's area by the guide as the player goes; each move was a new stop, so a new route. Now:
-- * N.GuideStepMoved (the guide's Tick, its waypoint moved): the same step, the player in the area of one of its quests
--   (the quests the guide says the step is to do, `quests`, else the open ones whose area holds the stop) and the new
--   place in that area too: the stop is moved there quietly (no new route) and held (below).
-- * N.GuideQuestHold (every frame, by N.ArrivedHold, and by Status): the route's first stop a guide's step with quests
--   to do there (its `guideQuests`, or `guideMoved` once moved in their area), the player in one of their areas: held,
--   as standing on a stop that stays (the arrow blue, held, "!" by it; Arrow.lua's QuestHeldText), no route worked out.
--   Left only past QUEST_HOLD_LEAVE_YD out of the area (no flicker at its edge); then routed at once to where the
--   step's waypoint is now. Its quests done (or gone), routed again too. Another step: another stop, not held.
N.QUEST_HOLD_LEAVE_YD = 8
N.QUEST_HOLD_EVERY = 0.1 -- s between looks at the areas (the arrow looks every frame)
N.guideHeld = nil -- (the stop held in its quest's area)
N.questHoldLook = { at = -math.huge } -- (the last look: its stop, level and time)
-- Whether (x, y) is in quest `q`'s area, or (`reach`) within that many yards of it (its edge's eight ways round).
function N.InQuestAreaNear(q, cont, x, y, reach)
  local Lay = ns.Layers
  if not (Lay and Lay.AreaContains) then return false end
  if Lay.AreaContains(q, cont, x, y) then return true end
  if not reach then return false end
  for k = 0, 7 do
    local a = k * math.pi / 4
    if Lay.AreaContains(q, cont, x + reach * math.cos(a), y + reach * math.sin(a)) then return true end
  end
  return false
end
-- (the quests of a guide stop to be held for: those still open)
function N.GuideHoldQuests(d)
  local out = {}
  for _, q in ipairs(d.guideQuests or d.guideMoved or {}) do
    if QuestActive(q) then out[#out + 1] = q end
  end
  return out
end
function N.GuideQuestHold(px, py, cont)
  local d = N.dest
  if not (d and d.guideStep and px and d.x) or N.paused or not QuestingOn() or not (d.guideQuests or d.guideMoved) then
    if N.guideHeld then
      N.guideHeld = nil
      N.Invalidate()
    end
    return false
  end
  cont = N.PlayerLevel(cont)
  local now = GetTime()
  if N.questHoldLook.d == d and N.questHoldLook.cont == cont and now - N.questHoldLook.at < N.QUEST_HOLD_EVERY then
    return N.guideHeld == d
  end
  N.questHoldLook.d, N.questHoldLook.cont, N.questHoldLook.at = d, cont, now
  local was = N.guideHeld == d
  local held = false
  if cont == d.cont then
    for _, q in ipairs(N.GuideHoldQuests(d)) do
      if N.InQuestAreaNear(q, cont, px, py, was and N.QUEST_HOLD_LEAVE_YD or nil) then
        held = true
        break
      end
    end
  end
  if held then
    N.guideHeld = d
  elseif N.guideHeld then
    -- (left the area, or its quests done: routed at once to where the step's waypoint is now)
    N.guideHeld = nil
    N.Invalidate()
  end
  return held
end
-- Held in a guide step's quest area now (as last looked at): the stop, else nil.
function N.GuideQuestHeld()
  local d = N.dest
  return d ~= nil and N.guideHeld == d and d or nil
end
-- What to do there, for the directions: the step's name with the quest's "!", then its quests' objectives
-- ({ { text, r, g, b }, ... }; `plain`: the lines as text, colored).
N.QUEST_BANG = "Interface\\GossipFrame\\AvailableQuestIcon" --(the game's available quest "!")
function N.GuideQuestLines(plain)
  local d = N.dest
  local lines = { { L["|cffffd100In the quest area|r"], 1, 1, 1 } }
  if d and d.name then lines[#lines + 1] = { string.format("|T%s:14|t %s", N.QUEST_BANG, d.name), 1, 0.82, 0 } end
  for _, l in ipairs(d and N.QuestLines(N.GuideHoldQuests(d)) or {}) do lines[#lines + 1] = l end
  if not plain then return lines end
  local out = {}
  for _, l in ipairs(lines) do
    out[#out + 1] = string.format("|cff%02x%02x%02x%s|r", math.floor(l[2] * 255), math.floor(l[3] * 255),
      math.floor(l[4] * 255), l[1])
  end
  return out
end
-- A guide's step from its stop's key, its place taken off (the key's last "x,y" and what's after it): "60:" of
-- "60:330.0,2270.0@0". The guides whose key has the step before the place (Questify, Azeroth Pilot, OpenXP, FlowUp).
function N.GuideKeyStep(key)
  if type(key) ~= "string" then return nil end
  return (key:gsub("[%-%d%.]+,[%-%d%.]+[^,]*$", ""))
end
-- The guide's step `step` now at (x, y) on `cont` (height `z`), its key `key` (the stop's field `field`, "rxp"), the
-- quests it's to do there `quests` (nil: the guide doesn't say, the open quests whose area holds the stop; false: not
-- a quest step): moved quietly when it's the stop's step and in the area it's held in (or the player and both places
-- in an open quest's area). True when moved; false: a new stop, as before.
-- (1.4.9.1, a player's "STUTTER and STUTTER", 90% of a fast CPU) Not in a quest's area, the same step's waypoint moved
-- too: a guide's arrow that moves its waypoint about as the player goes (the nearest of a step's spots, a spot worked
-- out afresh each look) made a new stop and a whole new trip each time it moved, every look (RestedXP's every half a
-- second): in the game harness, 210-290 ms of route work a second while it did, peaks over a second, against 10 for
-- the same step held still. Within GUIDE_SAME_YD of the stop: kept where it is, the guide's new place taken as its
-- (nothing worked out again; the guide checks the step off, not the arrival). Farther: moved as before, but not until it
-- has been somewhere else for GUIDE_MOVE_HOLD seconds (a waypoint flipping between two spots routes at most that often).
N.GUIDE_SAME_YD = 25
N.GUIDE_MOVE_HOLD = 3
function N.GuideStepMoved(d, field, key, step, x, y, cont, z, quests)
  if N.GuideAreaMoved(d, field, key, step, x, y, cont, z, quests) then
    if d then d.guideAwaySince = nil end
    return true
  end
  if not (d and step ~= nil and d.guideStep == step and d.cont == cont and d.x and x and y) then return false end
  if (d.x - x) ^ 2 + (d.y - y) ^ 2 <= N.GUIDE_SAME_YD ^ 2 then
    d[field], d.guideAwaySince = key, nil -- (kept: nothing worked out again)
    return true
  end
  local now = GetTime()
  if not d.guideAwaySince or now < d.guideAwaySince then d.guideAwaySince = now end
  if now - d.guideAwaySince < N.GUIDE_MOVE_HOLD then return true end -- (held: looked at again next time)
  d.guideAwaySince = nil
  return false
end
-- (in an open quest's area, the player there too: moved quietly)
function N.GuideAreaMoved(d, field, key, step, x, y, cont, z, quests)
  if not (d and step ~= nil and d.guideStep == step and N.dest == d and d.cont == cont and x and y) then return false end
  if quests == false or d.guideQuests == false then return false end -- (not a quest step: as before)
  if N.paused or not QuestingOn() then return false end
  local Lay = ns.Layers
  local px, py, pc = ns.Geo.PlayerWorld()
  if not (px and Lay and Lay.AreaContains) then return false end
  pc = N.PlayerLevel(pc)
  if pc ~= cont then return false end
  local ids = {}
  for _, q in ipairs(quests or d.guideQuests or {}) do
    if QuestActive(q) then ids[#ids + 1] = q end
  end
  if not ids[1] then ids = Lay.QuestsAt(d.cont, d.x, d.y) end -- (the open quests whose area holds it)
  local was = N.guideHeld == d
  local hit = {}
  for _, q in ipairs(ids) do
    if N.InQuestAreaNear(q, cont, px, py, was and N.QUEST_HOLD_LEAVE_YD or nil)
      and N.InQuestAreaNear(q, cont, x, y, N.QUEST_HOLD_LEAVE_YD) then
      hit[#hit + 1] = q
    end
  end
  if not hit[1] then return false end
  d.x, d.y, d[field] = x, y, key
  if z ~= nil then d.z = z end
  if quests and quests[1] then d.guideQuests = quests end
  if not d.guideQuests then d.guideMoved = hit end
  N.guideHeld = d
  N.questHoldLook.d, N.questHoldLook.cont, N.questHoldLook.at = d, pc, GetTime()
  Save()
  return true
end

-- A guide's step in its quest's area that can't be reached (1.4.5, item 162, Kooki3z 2026-12-01: a RestedXP step inside
-- Hillsbrad's town hall "stuck routing": "if the destination is quest location and destination is in the quest area maybe
-- fall back to the quest location when can't find a path"): the route a stand-in for QUEST_FALLBACK_SECONDS, or no way
-- at all, the stop inside an open quest's area and the player outside it: the stop moved to that area's edge on the
-- player's side (the line from the stop to the player, its last yards inside), its own place kept (`areaFallback`).
-- Inside the area the quest's hold takes over (N.GuideQuestHold); the directions say so (N.Status). Once a stop.
N.QUEST_FALLBACK_SECONDS = 20
N.QUEST_FALLBACK_STEP = 2 -- yards: the walk out to the area's edge
N.questFallbackWait = {} -- (the stop and since when it's had no way: N.CheckQuestAreaFallback)
function N.CheckQuestAreaFallback()
  local d = N.dest
  if not (d and d.guideStep and d.x and d.cont) or d.areaFallback or N.paused then return false end
  -- (a stand-in, or no route and none being worked out, for QUEST_FALLBACK_SECONDS on end for this stop: not the moment
  -- a route's worked out again)
  local bad = N.StandIn() or (not N.route and not N.warming and N.routeX ~= nil)
  local w, now = N.questFallbackWait, GetTime()
  if not bad then
    w.d, w.since = nil, nil
    return false
  end
  if w.d ~= d or not w.since or now < w.since then w.d, w.since = d, now end
  if now - w.since < N.QUEST_FALLBACK_SECONDS then return false end
  local Lay = ns.Layers
  if not (Lay and Lay.AreaContains and Lay.QuestsAt) then return false end
  local px, py, pc = ns.Geo.PlayerWorld()
  if not px or N.PlayerLevel(pc) ~= d.cont then return false end
  local list = d.guideQuests or Lay.QuestsAt(d.cont, d.x, d.y) or {}
  local q
  for _, id in ipairs(list) do
    if QuestActive(id) and Lay.AreaContains(id, d.cont, d.x, d.y) and not Lay.AreaContains(id, d.cont, px, py) then
      q = id
      break
    end
  end
  if not q then return false end
  local dx, dy = px - d.x, py - d.y
  local len = math.sqrt(dx * dx + dy * dy)
  if len < N.QUEST_FALLBACK_STEP then return false end
  local ex, ey = d.x, d.y
  for t = N.QUEST_FALLBACK_STEP, len, N.QUEST_FALLBACK_STEP do
    local x, y = d.x + dx * t / len, d.y + dy * t / len
    if not Lay.AreaContains(q, d.cont, x, y) then break end
    ex, ey = x, y
  end
  d.areaFallback = { x = d.x, y = d.y, z = d.z, quest = q }
  d.x, d.y, d.z = ex, ey, nil
  if not d.guideQuests then d.guideMoved = { q } end
  Save()
  N.Invalidate()
  return true
end

-- "Working out the route...", and now and then said another way (asked, 2026-10-01): in Murloc one time
-- in twenty, gnome engineers at it one in five, goblin engineers another one in five (N.WORKING_FLAVORS:
-- each its share of the times and its lines). Picked once each time a
-- route is being worked out (not every redraw: it would flicker), until there's a route; and (1.4.0, Kooki3z: "have the
-- random message change every 5 seconds") another one every WORKING_SWAP_EVERY seconds, never the same one twice in a
-- row. N.FUN = false: always the plain one (the tests).
-- Its dots cycle meanwhile (1.4.0: "have the '...' cycle from 1 to 3 dots indicating its working"): N.WorkingDots, one,
-- two, three, every WORKING_DOTS_EVERY seconds; the text as laid out keeps its own dots (the most it shows: its width),
-- and the map's route panel sets only the dots between (GPSFrame's G.WorkingDotsTick).
N.WORKING_TEXT = L["Working out the route..."]
N.WORKING_FLAVORS = {
  { share = 0.05, lines = { "Mrglglglgl... mrrgll mrgl...", "Aaaaaughibbrgubugbugrguburgle!",
    "Mmmrrglllm... rrrgle mrgl?", "Mrrrggk! Mglrmglmglmgl..." } }, -- (Murloc: the same in every language)
  { share = 0.2, lines = { L["Recalibrating the gyro-o-matic..."], L["Consulting the Tinker Town schematics..."],
    L["Spinning up the Route-o-Tron 3000..."], L["Oiling the cogs of the navigation engine..."] } },
  { share = 0.2, lines = { L["Time is money, friend! Routing..."], L["Charging extra for the shortcut..."] } },
}
N.WORKING_SWAP_EVERY = 5
N.WORKING_DOTS_EVERY = 0.4
N.Random = math.random
local working, workingAt, workingSince -- (the text picked while the route is being worked out; when; shown since)
local function PickWorking()
  if N.FUN == false then return N.WORKING_TEXT end
  local roll, at = N.Random(), 0
  for _, f in ipairs(N.WORKING_FLAVORS) do
    at = at + f.share
    if roll < at then return f.lines[N.Random(#f.lines)] end
  end
  return N.WORKING_TEXT
end
-- The road data still loading for the route (N.warmingGraph: Router.WarmUp's background build), with how far it is:
-- "Loading roads 42%" (1.4.6, Kooki3z: "Show loading percentage if needed in directions and/or steps"); nil otherwise.
function N.LoadingText()
  local R = ns.Router
  local p = N.warmingGraph and not N.route and R and R.WarmProgress and R.WarmProgress()
  if not p then return nil end
  return Format(L["Loading roads %d%%"], math.floor(p * 100))
end
function N.WorkingText()
  local now = GetTime()
  if not working then
    working, workingAt, workingSince = PickWorking(), now, now
  elseif N.FUN ~= false and now - workingAt >= N.WORKING_SWAP_EVERY - 0.001 then -- (GetTime's float sums)
    local was, pick = working, nil
    for _ = 1, 8 do
      pick = PickWorking()
      if pick ~= was then break end
    end
    if pick == was then pick = was ~= N.WORKING_TEXT and N.WORKING_TEXT or N.WORKING_FLAVORS[2].lines[1] end
    working, workingAt = pick, now
  end
  return working
end
-- The text picked now (nil when none is), not picked again.
function N.WorkingShown() return working end
-- The text picked with its dots as they are now: its trailing "..." (or the ellipses, koKR's and the Chinese) cut to
-- one, two, three (as many as it has); text with none, as it is. The variants made once a text: no string a tick.
local dotted = {}
function N.WorkingDots(now)
  local text = working
  if not text then return nil end
  if dotted.text ~= text then
    local ell, base, dot, k = "\226\128\166", nil, ".", 3
    if text:sub(-3) == "..." then
      base = text:sub(1, -4)
    else
      local b = text
      while b:sub(-3) == ell do b = b:sub(1, -4) end
      if b ~= text then base, dot, k = b, ell, (#text - #b) / 3 end
    end
    dotted = { text = text }
    for n = 1, base and k or 1 do dotted[n] = base and base .. dot:rep(n) or text end
  end
  local n = math.floor(((now or GetTime()) - (workingSince or 0)) / N.WORKING_DOTS_EVERY) % #dotted + 1
  return dotted[n]
end

-- "Show it, marked" (asked 2026-10-08): a new route still being checked for a shorter way (within FRESH_SECONDS of the
-- stops changing, the background work it started still going: its searches, the walks across country, the ride check;
-- or r.pending) shows at once, faded on the map (GPSFrame's G.CHECKING_ALPHA), with a line in the directions saying so,
-- until it has settled: no such work for CHECK_QUIET (between a finished search and the recalculation it brings there is
-- none for a moment). Then not again for these stops: the searches a reroute starts as the player walks don't fade it.
-- (From Lakeshire's town hall to Darkshire the long way by the roads, 7.6k yd, shows first and the walk over the pass,
-- 1.8k, lands a few seconds on: QA v116-ov-a.) One line a check, picked at random from N.CHECKING_LINES (asked: funny
-- ones, the user's pick), else N.CHECKING_TEXT (N.FUN = false: always it).
N.CHECKING_TEXT = L["Checking for a shorter way..."]
N.CHECKING_LINES = { -- (the user's pick, all 16, 2026-10-08)
  L["Greasing the goblins for a shortcut..."],
  L["Asking the flight master for directions..."],
  L["Bribing a gnome engineer to check the tunnel..."],
  L["Checking whether the zeppelin is late again..."],
  L["Politely asking the murlocs to move..."],
  L["Haggling with a goblin over the toll road..."],
  L["Asking Hogger if he knows a back way..."],
  L["Sending a scout ahead (he'll be fine)..."],
  L["Polishing the Gnomish Shortcut-o-Tron..."],
  L["Checking behind the waterfall..."],
  L["Convincing the kodo to take the other path..."],
  L["Consulting a suspiciously old map..."],
  L["Measuring the Deeprun Tram with a ruler..."],
  L["Waiting for the goblin cartographer to sober up..."],
  L["Checking the shortcut for Defias..."],
  L["Counting the stairs in Ironforge..."],
}
N.CHECK_QUIET = 0.5
settledAt = -1
local checking, workSeen -- ({ version, the line }; { version, at })
function N.Checking()
  local r = N.route
  if not (r and N.dest) or settledAt == version then return false end
  local now, R = GetTime(), ns.Router
  if r.pending or (R and R.HasWork and R.HasWork()) then workSeen = { version, now } end
  local seen = workSeen and workSeen[1] == version and workSeen[2]
  if not N.Fresh() or not seen or now - seen >= N.CHECK_QUIET then
    settledAt = version
    return false
  end
  return true
end
function N.CheckingText()
  if not (checking and checking[1] == version) then
    local list, text = N.CHECKING_LINES, nil
    if N.FUN ~= false and type(list) == "table" and #list > 0 then text = list[N.Random(#list)] end
    checking = { version, type(text) == "string" and text ~= "" and text or N.CHECKING_TEXT }
  end
  return checking[2]
end

-- Rough first (1.4.15, WorldGrid's WG.RoughSearch): the route shown is usable now, and a faster one is still being looked
-- for in the background (a rough leg's full search, a long leg's refine: WG.improving, queued for these stops). Said on
-- the directions panel and the arrow's window, calm and gray, "Looking for a faster route..." (N.ImprovingText);
-- once a better way was swapped in, "Found a faster route" for WorldGrid's FASTER_NOTE_SECONDS (N.FasterText). Not
-- while the route is a stand-in ("Working out the route...") nor while it's checked ("Checking for a shorter way...",
-- N.Checking): one note at a time.
function N.Improving()
  local WG, Rt = ns.WorldGrid, ns.Router
  local list = WG and WG.improving
  if not (list and N.route and N.dest) or N.paused then return false end
  for k, v in pairs(list) do
    if Rt and Rt.Queued and not Rt.Queued(k) then
      list[k] = nil -- (gone from the queue without a word: not waited on)
    elseif v == version then
      return true
    end
  end
  return false
end
N.IMPROVING_TEXT = L["Looking for a faster route..."]
N.FASTER_TEXT = L["Found a faster route"]
function N.FasterText()
  local WG = ns.WorldGrid
  if not (WG and WG.fasterAt and WG.fasterV == version and N.route) then return nil end
  local age = GetTime() - WG.fasterAt
  if age < 0 or age >= (WG.FASTER_NOTE_SECONDS or 5) then return nil end
  return N.FASTER_TEXT
end
-- The note for now (nil: none), plain text; shown gray by the panel and the arrow.
function N.ImprovingText()
  if N.StandIn and N.StandIn() then return nil end
  if N.Checking() then return nil end
  if N.Improving() then return N.IMPROVING_TEXT end
  return N.FasterText()
end

-- Text for the nav panel, or nil when there is no destination.
-- Routing paused (asked 2026-11-16: "the ability for routing to be paused ... to save on compute when the player doesnt
-- plan to follow the route but they dont want to remove it just yet"): nothing worked out or drawn, the stops kept, the
-- arrow as on a flight, the directions only saying so. N.paused: "manual" (the Pause Routing button, /agps pause) or
-- "auto" (low performance, the route not followed: N.WatchFollowing). Resumed: worked out again from where you are.
function N.SetPaused(on, why)
  local was = N.paused
  if on and not N.dest then return false end
  -- (resumed by hand in a dungeon, the Resume button or /agps pause: routed in there from then on, N.InstanceHold
  -- leaving it be till the next instance)
  if was == "instance" and not on and N.InstanceHoldWanted() then N.instanceResumed = N.InstanceKey() end
  N.paused = on and (why or "manual") or nil
  N.pauseWatch = nil
  N.ResetStutter()
  if was ~= N.paused then
    N.route, kept = nil, nil
    -- (resumed: worked out again from where you are, the ride checks' answers kept, remembered by place: forgotten,
    -- each resume worked the whole trip out afresh, its rides and ways round the other faction's guards with it)
    if not N.paused then N.Invalidate(true) end
    Save()
    version = version + 1
    if ns.GPS then
      if ns.GPS.LayoutQuick then ns.GPS.LayoutQuick() end
      if ns.GPS.RefreshQuick then ns.GPS.RefreshQuick() end
      if ns.GPS.Redraw then ns.GPS.Redraw() end
      if ns.GPS.RefreshMinimapResume then ns.GPS.RefreshMinimapResume() end -- (the square's Resume button)
    end
  end
  return true
end
function N.TogglePaused()
  return N.SetPaused(not N.paused, "manual")
end

-- Routing held in a dungeon, raid, scenario, battleground or arena (hotfix 1.4.9.3, Kooki3z 2026-12-08: "routes are
-- paused during dungeons right?"; a player's FPS collapse in Gnomeregan out of combat): a route to a place outside
-- worked the way out again every couple of seconds as the party moved about inside ("off the route: the leg again"),
-- 44-139 ms of Lua a game second against 7 standing. Paused as the Pause Routing button does (N.paused "instance": the
-- stops kept, nothing worked out or drawn), the background's route jobs dropped; resumed on the way out, the route
-- worked out once from there. A stop inside that instance (its level, N.CurrentInstance) is routed to as before.
-- Looked at once a second (N.INSTANCE_HOLD_EVERY) from N.Route.
N.INSTANCE_HOLD_EVERY = 1
N.INSTANCE_HOLD_KINDS = { party = true, raid = true, scenario = true, pvp = true, arena = true }
function N.InstanceKey()
  if not GetInstanceInfo then return nil end
  local ok, name, kind, _, _, _, _, _, mapID = pcall(GetInstanceInfo)
  return ok and (tostring(mapID or name) .. ":" .. tostring(kind)) or nil
end
function N.InstanceHoldWanted()
  local f = rawget(_G, "IsInInstance")
  if not (f and N.dest) then return false end
  local ok, inside, kind = pcall(f)
  if not (ok and inside and N.INSTANCE_HOLD_KINDS[kind]) then return false end
  local lvl = N.CurrentInstance and N.CurrentInstance()
  if lvl and N.dest.cont == lvl then return false end -- (the stop is in this dungeon: routed in it as before)
  return true
end
function N.InstanceHold()
  if coroutine.running() then return end
  local now = GetTime()
  if N.instanceHoldAt and now >= N.instanceHoldAt and now - N.instanceHoldAt < N.INSTANCE_HOLD_EVERY then return end
  N.instanceHoldAt = now
  local want = N.InstanceHoldWanted()
  if want then
    if not N.paused and N.instanceResumed ~= N.InstanceKey() then
      N.SetPaused(true, "instance")
      local R = ns.Router
      if R and R.DropBackground then pcall(R.DropBackground) end
    end
  else
    if not (rawget(_G, "IsInInstance") and select(2, pcall(IsInInstance))) then N.instanceResumed = nil end
    if N.paused == "instance" then N.SetPaused(false) end
  end
end
-- why it's paused, one line (nil when it isn't): the directions' and the square's Resume button's tooltip
function N.PausedHead()
  if not N.paused then return nil end
  return N.paused == "auto" and L["|cffffd100Routing paused: you're not following the route|r"]
    or N.paused == "perf" and L["|cffffd100Routing paused: it was making your game stutter|r"]
    or N.paused == "guards" and L["|cffffd100Routing paused: no way around the guards found|r"]
    or L["|cffffd100Routing is paused|r"]
end
function N.PausedText()
  local head = N.PausedHead() or L["|cffffd100Routing is paused|r"]
  return head .. "\n" .. L["|cff9d9d9dResume Routing in the map menu, or /agps pause|r"]
end
-- Auto-pause (Options > Performance, its own option, off by default, usable with any settings; asked 2026-11-16: the
-- low-end settings turn it on, going back to the defaults leaves it as it is): the lowest time to the stop seen since
-- the route was set or resumed; past it by AUTO_PAUSE seconds (the option's slider, autoPauseSeconds) for AUTO_PAUSE_HOLD seconds on
-- end, the route isn't being followed: paused. Not in the air or on a boat, in a dungeon, or while its search is
-- still working out the way.
N.AUTO_PAUSE_HOLD = 5
function N.AutoPauseOn()
  local st = ns.settings and ns.settings.gps
  return st and st.autoPauseRouting == true or false
end
-- High compute: the addon's own measured work (ns.PerfTotal, what Options > Performance shows) sampled every
-- COMPUTE_EVERY seconds; over HIGH_COMPUTE_MS a second averaged over the last COMPUTE_WINDOW seconds (at least that
-- long measured) is a lot of work (15 ms a second: 1.5% of a CPU core, about three times a quiet route's).
N.HIGH_COMPUTE_MS, N.COMPUTE_WINDOW, N.COMPUTE_EVERY = 15, 60, 5
local computeSamples = {}
function N.ComputeHigh()
  local now = GetTime()
  local last = computeSamples[#computeSamples]
  if not last or now - last[1] >= N.COMPUTE_EVERY then
    computeSamples[#computeSamples + 1] = { now, ns.PerfTotal and ns.PerfTotal() or 0 }
    while #computeSamples > 2 and now - computeSamples[2][1] >= N.COMPUTE_WINDOW do table.remove(computeSamples, 1) end
  end
  local a, b = computeSamples[1], computeSamples[#computeSamples]
  if not (a and b) or b[1] - a[1] < N.COMPUTE_WINDOW then return false end
  return (b[2] - a[2]) / (b[1] - a[1]) >= N.HIGH_COMPUTE_MS
end
function N.ResetCompute() computeSamples = {} end
-- (asked 2026-11-16: "If high compute is detected for a user and pausing the route condition is detected, ask the
-- user if they would like this feature to be turned on (only outside of combat)") with auto-pause off, the route not
-- followed and the work high: asked once (a session; a No for good, autoPauseDeclined, till the settings are reset),
-- out of combat and with no other question up. Yes: the option on, and paused now (the performance settings as they
-- are).
function N.OfferAutoPause()
  local st = ns.settings and ns.settings.gps
  if not st or st.autoPauseDeclined or N.autoPauseOffered then return false end
  if (InCombatLockdown and InCombatLockdown()) or ns.inCombat then return false end
  if ns.AskShown and ns.AskShown() then return false end
  if not (ns.GPS and ns.GPS.Confirm and N.ComputeHigh()) then return false end
  N.autoPauseOffered = true
  ns.GPS.Confirm(L["AzerothGPS is doing a lot of route work for a route you don't seem to be following. Pause routing automatically when you're not following it?"],
    function()
      st.autoPauseRouting = true
      N.SetPaused(true, "auto")
      local O = ns.Options
      if O and O.Refresh then O.Refresh() end
    end, function(clicked)
      if clicked then st.autoPauseDeclined = true end
    end)
  return true
end
-- Stutter from routing (asked 2026-11-18, Kooki3z: lag spikes going off course on a long route, and nothing noticed
-- them; the auto-pause above is about a route not followed, off by default, and skips a route still searched, and
-- ComputeHigh averages a minute's work, never a frame's). The routing work in one frame, outside the background's jobs
-- (N.Route's, the pump's slice: N.RouteWork), over STUTTER_MS is a slow route frame. STUTTER_HITS of them within
-- STUTTER_WINDOW seconds: routing cut back to the first stop (N.degraded: the way there worked out as always, the
-- stretches after it kept as they are, no `later:` jobs, no reorder, a finished search between stops not redoing
-- them). STUTTER_HITS more within the window, past STUTTER_GRACE seconds of that (the jobs already queued finish):
-- routing paused ("perf"), said in chat and in the directions; resumed by the player. Cut back and no slow route frame
-- for STUTTER_RECOVER seconds: full routing again, quietly (longer than the window: no flapping).
N.STUTTER_MS, N.STUTTER_HITS, N.STUTTER_WINDOW, N.STUTTER_GRACE, N.STUTTER_RECOVER = 25, 3, 60, 5, 90
N.degraded = nil -- (GetTime() when routing was cut back to the first stop)
-- (started over, by a new trip, a pause or a resume, or full routing back: the first STUTTER_RESUME_GRACE seconds aren't
-- counted, the trip worked out again in them; asked 2026-11-18: resumed, a re-plan read as stutter paused it again)
N.STUTTER_RESUME_GRACE = 8
N.STUTTER_SAY_EVERY = 300 -- (the chat line at most this often; the directions say it all along)
local stutter = { hits = {} }
local stutterSaidAt = -math.huge
function N.ResetStutter()
  stutter = { hits = {}, quietUntil = GetTime and GetTime() + N.STUTTER_RESUME_GRACE or nil }
  N.degraded = nil
end
-- (watched as in the game, the route work in the background; the tests' and the route checks' work at once isn't,
-- but with STUTTER_WATCH set)
N.STUTTER_WATCH = false
-- Not while the game is in the background (asked 2026-11-18, Kooki3z: routing paused "due to stutter" with the game's
-- window not focused). What's counted is our own work, timed around it (N.Route's wrapper, the pump's slice), never the
-- time between frames; but that's the clock's time, and with the window in the background the client runs at its
-- background frame cap (maxFPSBk) at a lower priority, and the system can hold it in the middle of our work: a few
-- milliseconds of routing read as tens. There's no focus event in this client (SystemDocumentation, checked
-- 2026-11-18): the frame rate held at that cap (GetFramerate within BG_CAP_SHARE of it, the cap on, `useMaxFPSBk`)
-- is the background, and the first FOCUS_SETTLE seconds back from it don't count either (its average catching up).
-- (A client whose own frame rate sits at its background cap isn't watched there: no false pause, the safe side.)
N.FOCUS_SETTLE, N.BG_CAP_SHARE, N.BG_CAP_EVERY = 5, 0.8, 5
local bgFrames = { capAt = -math.huge }
function N.BackgroundCap()
  local now = GetTime()
  if now - bgFrames.capAt >= N.BG_CAP_EVERY or now < bgFrames.capAt then
    bgFrames.capAt = now
    local cap
    if GetCVar then
      local ok, use = pcall(GetCVar, "useMaxFPSBk")
      local ok2, v = pcall(GetCVar, "maxFPSBk")
      cap = ok2 and tonumber(v) or nil
      if (ok and use == "0") or not cap or cap <= 0 then cap = nil end
    end
    bgFrames.cap = cap
  end
  return bgFrames.cap
end
-- Whether the frames now tell nothing of routing's work: at the background cap, or just back from it.
function N.FramesInBackground(now)
  local cap = N.BackgroundCap()
  local fps = cap and GetFramerate and GetFramerate()
  if fps and fps <= cap + 1 and fps >= cap * N.BG_CAP_SHARE then
    bgFrames.until_ = now + N.FOCUS_SETTLE
    return true
  end
  return bgFrames.until_ ~= nil and now < bgFrames.until_
end
function N.RouteWork(ms)
  local R = ns.Router
  if N.paused or not ms or not ((R.WARM and not R.SYNC_WALKS) or N.STUTTER_WATCH) then return end
  local now = GetTime()
  -- (the option off, Options > Performance: never cut back or paused; cut back already, full again)
  local st = ns.settings and ns.settings.gps
  if st and st.stutterPause == false then
    if N.degraded then
      N.ResetStutter()
      N.Invalidate(true)
    end
    return
  end
  if N.FramesInBackground(now) then
    stutter.frame, stutter.ms, stutter.counted = now, 0, true -- (this frame not counted, whatever comes in it)
    return
  end
  local s = stutter
  if s.quietUntil and now < s.quietUntil then
    s.frame, s.ms, s.counted = now, 0, true
    return
  end
  if N.degraded and now - math.max(N.degraded, s.lastSlow or 0) >= N.STUTTER_RECOVER then
    N.ResetStutter()
    N.Invalidate(true) -- (the stretches after the first stop worked out again, in the background)
    s = stutter
  end
  if s.frame ~= now then s.frame, s.ms, s.counted = now, 0, false end
  s.ms = s.ms + ms
  if s.counted or s.ms < N.STUTTER_MS then return end
  s.counted = true
  if N.degraded and now - N.degraded < N.STUTTER_GRACE then return end
  s.lastSlow = now
  local hits = s.hits
  hits[#hits + 1] = now
  while hits[1] and now - hits[1] > N.STUTTER_WINDOW do table.remove(hits, 1) end
  if #hits < N.STUTTER_HITS then return end
  s.hits = {}
  if not N.degraded then
    N.degraded = now
    return
  end
  N.SetPaused(true, "perf")
  if ns.Print and now - stutterSaidAt >= N.STUTTER_SAY_EVERY then
    stutterSaidAt = now
    ns.Print(L["Routing paused: it was making your game stutter. Resume it with the Pause Routing button or /agps pause."])
  end
end

function N.WatchFollowing(r, cont)
  if N.paused then N.pauseWatch = nil return end
  local auto = N.AutoPauseOn()
  local st0 = ns.settings and ns.settings.gps
  if not auto and (not st0 or st0.autoPauseDeclined or N.autoPauseOffered) then N.pauseWatch = nil return end
  if not auto then N.ComputeHigh() end -- (sampled all along, to have its minute when the route stops being followed)
  if r.pending or r.flying or (UnitOnTaxi and UnitOnTaxi("player")) or (N.CurrentInstance and N.CurrentInstance()) then
    return
  end
  local _, walk, mount, mounted = N.Speeds()
  local speed = (mounted and mount or walk) or 7
  local secs = N.TripSecs(r.walkYards or r.length or 0, r.swimYards, r.rideSeconds, math.max(speed, 1))
  local w = N.pauseWatch
  if not w or w.dest ~= N.dest then
    w = { dest = N.dest, best = secs }
    N.pauseWatch = w
  end
  if secs < w.best then w.best = secs end
  local st = ns.settings.gps
  local over = secs - w.best > (tonumber(st.autoPauseSeconds) or 120)
  local now = GetTime()
  if not over then w.overAt = nil return end
  w.overAt = w.overAt or now
  if now - w.overAt < N.AUTO_PAUSE_HOLD then return end
  if auto then N.SetPaused(true, "auto") else N.OfferAutoPause() end
end

function N.Status(px, py, cont)
  cont = N.PlayerLevel(cont)
  N.WatchDrops(cont, px, py) -- (1.4.11: a planned drop taken, its landing's floor for the trackers)
  if ns.TrailFloor then ns.TrailFloor.Note(cont, px, py) end -- (the trail the floor's told by where floors stack)
  N.TrackCityZ(cont, px, py) -- (down in a city with floors: the player's floor followed as they move)
  N.CheckOffGridBlocks(px, py, cont) -- (out of a canal: the walks left out from it put back)
  N.CheckSwimLand() -- (a form, a speed ability or a mount on or off: the swims weighed again)
  N.TrackRaisedZ(cont, px, py) -- (and onto a bridge drawn over the land, from its end)
  N.NoteFloorEvidence() -- (item 106: a fall seen, for the floors followed)
  N.SampleGridFloor(cont, px, py) -- (and the world grid's floors the player may be on, where its tiles are decoded)
  N.RoomWatch(px, py, cont) -- (a room reached through a teleporter: the player put there by it)
  N.DeathCheck()
  if ns.Unstuck then ns.Unstuck.Watch(px, py, cont) end -- (item 117a: pushing into a wall the grids know)
  if not N.dest then
    N.QuestCheck(px, py, cont) -- (no route: the quest areas you're in, for the arrow window)
    if N.arrivedAt then return L["|cff40ff40Arrived|r"] end -- (the last stop just reached)
    local head = N.FlightHead(px, py, cont) -- (on a flight: where it lands and when, until landing)
    if head then return head end
    if N.guideWaiting then
      -- (a guide on: N.GuideNoStop; its step with no place to go said as itself, N.GuideNoPlace, item 262)
      if N.guideStep then return "|cffffd100" .. N.guideStep.text .. "|r" end
      return L["|cff9d9d9dWaiting for the guide's next step|r"]
    end
    return nil
  end
  N.QuestCheck(px, py, cont)
  if CheckArrival(px, py, cont) then return L["|cff40ff40Arrived|r"] end
  if N.paused then
    local head = N.FlightHead(px, py, cont)
    return head and head .. "\n" .. N.PausedText() or N.PausedText()
  end
  if N.GuideQuestHold(px, py, cont) then
    -- (in a guide's quest step's area, N.GuideQuestHold: what to do there; no route worked out as its waypoint moves)
    return table.concat(N.GuideQuestLines(true), "\n")
  end
  if N.questing then
    -- in the stop's quest area: the objectives instead of directions (and the way to the
    -- spot, until it's reached)
    if not N.QuestPaused() then N.Route(px, py, cont) end
    local lines = { N.questTurnIn and L["|cffffd100Turn in the quest|r"] or L["|cffffd100In the quest area|r"] }
    local ql = N.QuestLines()
    for _, l in ipairs(N.areaQuests and N.QuestLines(N.areaQuests) or {}) do ql[#ql + 1] = l end
    for _, l in ipairs(ql) do
      lines[#lines + 1] = string.format("|cff%02x%02x%02x%s|r", math.floor(l[2] * 255), math.floor(l[3] * 255), math.floor(l[4] * 255), l[1])
    end
    return table.concat(lines, "\n")
  end
  N.MaybeReorder(px, py, cont)
  local d = N.dest
  local r = N.Route(px, py, cont)
  -- (the route just worked out ends here, "0 yd": arrived now, not a tick later; N.RouteDone)
  if r and N.RouteDone(d, px, py) and CheckArrival(px, py, cont) then return L["|cff40ff40Arrived|r"] end
  if r then N.WatchFollowing(r, cont) end -- (low performance: paused when not followed, N.AUTO_PAUSE_*)
  if N.paused then return N.PausedText() end
  r = N.Shown(r, px, py, cont) -- (worked out again: the route shown till now, held, N.Held)
  local holding = N.holding ~= nil
  if not r then
    if not N.warming then N.AskSkipped() end -- (rides removed: put back?)
    -- (no way but up or down a cliff: the spot can't be walked to, said so, never a line up it. Kooki3z
    -- 2026-11-20: "If I picked a spot that actually isn't reachable then should've said too high or route not
    -- possible")
    if not N.warming and N.noWayCliff then return L["That spot can't be reached on foot from here (a cliff in the way)."] end
    if not N.warming and N.noWayGrid then return L["No way found yet"] end
    return N.warming and (N.LoadingText() or N.WorkingText()) or L["No way there found"]
  end
  if N.RedAsking() then return N.RED_ASK_TEXT end -- (not shown until kept)
  if d and d.areaFallback and not N.StandInShown() then -- (N.CheckQuestAreaFallback: the quest's area, not its spot)
    return L["Route to the quest area (the exact spot can't be reached)"] .. " - " .. N.FormatDistance(r.length)
  end
  -- (a stand-in while world routing's searches land, N.StandIn: no distances or turns from it, it's not the way. A route
  -- held meanwhile, N.Held: its own, "Working out the route..." under them)
  if not holding then
    if N.StandInGivenUp() then return L["No way found yet"] end -- (not the faded line for good: STAND_IN_MAX_SECONDS)
    if N.StandIn() then return N.WorkingText() end
    working, workingAt, workingSince = nil, nil, nil -- (the next time: picked again)
  end
  local cur, walk, mount, mounted, ability = N.Speeds()
  local head = N.FormatDistance(r.length)
  -- (at the route's end, not arrived (a floor off, known): the floor's hint, not "0 yd" (N.RouteDone). Or right under
  -- or over the stop, within ARRIVED_YD across: with city routing the route goes on up the stairs to it (Acolyte Dellis
  -- upstairs, 28 yd round by the stairs from under her), and "Above you" is said first, not the yards)
  local hint = N.HeightText(px, py, cont) or N.FloorText(px, py, cont)
  local over = hint and d and d.x and d.cont == N.PlayerLevel(cont) and (d.x - px) ^ 2 + (d.y - py) ^ 2 <= ARRIVED_YD ^ 2
  if hint and (r.length < N.ZERO_YD or over) then head, hint = hint, nil end
  local multi = #N.stops > 1
  if multi then head = string.format("|T%s:14|t 1/%d  %s", N.StopIcon(d), #N.stops, head) end
  local t, from, atDock = NextRide(r, px, py)
  if r.flying then
    head = "|cffffd100" .. N.RidingText(r.flying.kind, r.flying.to) .. "|r  " .. N.RidingWhen(r.flying.kind, r.flying.seconds)
  elseif t then
    local to = ns.RideEndName(t, from == 1 and 2 or 1)
    if t.ask then -- (a party mage's portal, Teleports.lua)
      head = Format(L["|cffffd100Ask %s for a portal|r (to %s)"], t.ask, to)
    elseif t.use then
      head = Format(L["|cffffd100Use %s|r (to %s)"], t[8], to)
    elseif atDock and t.learn then
      head = Format(L["|cffffd100Learn the flight path, then fly to %s|r"], to)
    elseif atDock then
      head = "|cffffd100" .. (t.called and Format(L["Take the %s to %s"], t.called, to)
        or N.BOARD[t[8]] and Format(N.BOARD[t[8]], to) or Format(L["Board the %s to %s"], t[8], to)) .. "|r"
      -- (a lift's: its next car there when known, item 118, Lifts.lua)
      local LT = t[8] == "lift" and ns.Lifts
      local lift = LT and LT.RideLift and LT.RideLift(t, from)
      local w = lift and LT.WaitWords(lift.level, lift.x, lift.y, lift.floor)
      if w then head = head .. "  " .. w end
    else
      local there = not t.called and N.TO_RIDE[t[11] or t[8]]
      head = head .. "  " .. (there and Format(there, to) or Format(L["to the %s (then to %s)"], t.called or t[11] or t[8], to))
    end
  end
  if cur and cur > 0.5 and not r.flying then
    head = head .. "   " .. Format(L["|cffffffffETA %s|r"], N.FormatTime(N.TripSecs(r.walkYards, r.swimYards, r.rideSeconds, cur)))
  end
  -- walking and mounted times: to the stop, or for the whole trip with several stops
  local yards, ride, line, swim = r.walkYards, r.rideSeconds, "", r.swimYards
  if multi then
    yards, ride, swim = r.totalYards, r.totalRide, r.totalSwim
    local planned = N.PlannedStops()
    line = (planned < #N.stops and not N.loop) and planned or "all"
    -- (a farming loop: one lap's walk, every leg round it, not the route's: that goes only LOOP_AHEAD stops ahead,
    -- Kooki3z's 134-node Arathi loop said "All stops: 1m 29s"; N.LapYards)
    if N.loop then yards, ride, swim, line = N.LapYards(), 0, 0, "lap" end
  end
  local times = N.TimesLine(yards, ride, walk, mount, mounted, ability, swim)
  -- (a farming loop's legs still being worked out: the notice on top, the whole loop's time only an estimate so far,
  -- N.LoopLegsPending)
  local legsLeft, legsAll = N.LoopLegsPending()
  -- (the trip's stretches still coming in: the times so far, "..." after them)
  if multi and not N.loop and N.StretchesPending() then times = times .. "..." end
  if line == "lap" then
    line = Format(legsLeft and L["Lap: ~%s"] or L["Lap: %s"], times)
  elseif line == "all" then
    line = Format(L["All stops: %s"], times)
  elseif line ~= "" then
    line = Format(L["Next %d stops: %s"], line, times)
  else
    line = times
  end
  -- in another quest's area on the way: its objectives first (the times line stays last:
  -- the collapsed panel shows just that)
  if N.areaQuests then
    local q = { L["|cffffd100! In a quest area|r"] }
    for _, l in ipairs(N.QuestLines(N.areaQuests)) do
      q[#q + 1] = string.format("|cff%02x%02x%02x%s|r", math.floor(l[2] * 255), math.floor(l[3] * 255), math.floor(l[4] * 255), l[1])
    end
    head = table.concat(q, "\n") .. "\n" .. head
  end
  if hint then head = head .. "\n" .. hint end
  -- (pushing into a wall: the nearest way round it, Unstuck.lua)
  local stuck = ns.Unstuck and ns.Unstuck.Text(px, py, cont)
  if stuck then head = head .. "\n|cffffd100" .. stuck .. "|r" end
  local into = N.IntoBuildingText(px, py, cont) -- (a stop up a floor with no road there: the way on, in words)
  if into then head = head .. "\n" .. into end
  if holding then
    head = head .. "\n|cff9d9d9d" .. N.WorkingText() .. "|r" -- (the route shown till now, held: N.Held)
  elseif N.Checking() then
    head = head .. "\n|cff9d9d9d" .. N.CheckingText() .. "|r" -- (the route drawn as ever meanwhile, 1.4.17)
  end
  local better = N.ImprovingText() -- (rough first: a faster route still looked for, or just found; N.Improving)
  if better then head = head .. "\n|cff9d9d9d" .. better .. "|r" end
  if legsLeft then
    head = "|cffffd100" .. Format(L["Working out the route... %d of %d nodes"], legsAll - legsLeft, legsAll) .. "|r\n" .. head
  end
  if d.boss and cont == d.cont and math.sqrt((d.x - px) ^ 2 + (d.y - py) ^ 2) <= N.BOSS_NEAR_YD then
    head = "|cffffd100" .. (d.name and Format(L["Defeat %s"], d.name) or L["Defeat the boss"]) .. "|r\n" .. head
  end
  return head .. "\n" .. line
end

-- The flight masters of the player's faction they haven't learned, by the route's walks still ahead
-- (within LEARN_NEAR_YD), in the order the route passes them: a list of { name, off = yards from the
-- route, leg = the walk passing it, along = yards along that walk (its part) to where it passes,
-- cont, x, y = the flight master, rx, ry = the nearest point of the route }, or nil. Each a detour:
-- a brown line on the map from the route to it and its pin (GPSFrame), and a step where that walk
-- passes it (Steps: the walk split there); the route itself isn't changed. Learned on the way, the next trips may fly from it (Taxi.lua sees it on the flight map:
-- the route is worked out again). Only once a flight map has been seen (else what's known isn't),
-- and not with flights turned off.
N.LEARN_NEAR_YD = 450 -- (Tarren Mill from the walk into Arathi: 390 yd off it)
N.LEARN_BY_YD = 40 -- ... this close: "on the way", not a detour
local mastersList
-- Flight masters whose detour the player removed (right-click on its pin: GPSFrame): not suggested
-- again on this route, rerouting or after a /reload (saved with the stops); a new route clears it.
N.skipLearn = {}
function N.SkipLearn(node)
  N.skipLearn[node] = true
  if N.route then N.route.learnAt = nil end
  N.SaveStops()
end
-- In the game it's looked at again in a background job (LEARN_IN_JOB), pausing as its slice runs out: the last look
-- shown meanwhile (the route's, or the trip's route before it), less any removed since. 1.4.12: every 50 yd walked it
-- went over every point of the route against every flight master in the frame, 14 ms on a slow PC in Thunder Bluff.
N.LEARN_IN_JOB = true
N.learnLast = nil -- { version, hint }: the last look, for a new route of the same trip till its own is in
function N.LearnShown(hint)
  if not hint then return nil end
  local out
  for k, h in ipairs(hint) do
    if N.skipLearn[h.node] then
      out = out or { unpack(hint, 1, k - 1) }
    elseif out then
      out[#out + 1] = h
    end
  end
  out = out or hint
  return out[1] and out or nil
end
function N.LearnOnRoute(r)
  local st = ns.settings and ns.settings.gps
  if not (r and r.parts) or r.flying or (st and st.useFlights == false) or N.corpse then return nil end
  local fac = Faction()
  -- (a character that knows no flight path yet gets them too: a new one, the user's Alliance character in
  -- Elwynn, 2026-10-01, walked past Lakeshire's with none suggested; one not seen yet, known already, goes when
  -- a flight map's opened, or with right-click, Remove?)
  local known = N.KnownFlightNodes()
  if not fac then return nil end
  local at = math.floor((r.consumed or 0) / 50)
  if r.learnAt == at then return r.learnHint or nil end
  local R = ns.Router
  if N.LEARN_IN_JOB and R and R.Background and not R.SYNC_WALKS and not N.InJob() then
    R.Background("learn:" .. tostring(r) .. ":" .. at, function()
      return N.LearnWork(r, at, fac, known) or false
    end, function(list)
      if type(list) == "table" then
        r.learnAt, r.learnHint = at, list
        N.learnLast = { version = r.version, hint = list }
      end
    end)
    local shown = r.learnHint
    if shown == nil then
      local last = N.learnLast
      shown = last and last.version == r.version and last.hint or nil
    end
    return N.LearnShown(shown or nil)
  end
  local list = N.LearnWork(r, at, fac, known)
  N.learnLast = { version = r.version, hint = list }
  return list[1] and list or nil
end
-- N.LearnOnRoute's look at route `r` (its `at`, the 50 yd walked), for faction `fac` knowing flight nodes `known`: the
-- flight masters near its walks, in the order it passes them (kept on r: learnAt, learnHint); in a background job
-- pausing as its slice runs out.
function N.LearnWork(r, at, fac, known)
  local pause = N.InJob() and ns.Router.SliceOver
  local namesVer = ns.names and ns.names.taxiVer or 0
  if not mastersList or mastersList.ver ~= namesVer then -- (again when the game's names for them came)
    mastersList = { ver = namesVer }
    for node, m in pairs(Masters()) do mastersList[#mastersList + 1] = { node, m } end
  end
  local cands = {}
  for _, e in ipairs(mastersList) do
    local m = e[2]
    -- (not the game's obsolete ones: "zzOLD..." names in its data)
    if not known[e[1]] and not N.skipLearn[e[1]] and m[5] and string.find(m[5], fac, 1, true)
        and not (m[4] or ""):find("^zz") then cands[#cands + 1] = e end
  end
  -- (each flight master: the nearest point of the route's walks to it, if within reach)
  local best = {}
  local near2 = N.LEARN_NEAR_YD * N.LEARN_NEAR_YD
  -- (each one's continent once, not again for every stretch of the route: a new route's first look was 10 ms of a
  -- frame on the slow client's clock, 1.4.6)
  local candBase = {}
  for k, e in ipairs(cands) do candBase[k] = Geo.Base(e[2][1]) end
  for pi, part in ipairs(r.parts) do
    local c, pts, kinds = Geo.Base(part.cont), part.pts, part.kinds
    -- (only those within reach of this part's box: a new route's first look ran every one of the faction's flight
    -- masters on the continent against every stretch, 8 ms of the frame the route landed in on the slow client's clock;
    -- the knobs lane's lead, 1.4.12. The same answer: one past the box's reach is past every stretch's)
    local x0, y0, x1, y1 = math.huge, math.huge, -math.huge, -math.huge
    for i = 1, #pts - 1, 2 do
      local x, y = pts[i], pts[i + 1]
      if x < x0 then x0 = x end
      if x > x1 then x1 = x end
      if y < y0 then y0 = y end
      if y > y1 then y1 = y end
    end
    local reach = N.LEARN_NEAR_YD
    x0, y0, x1, y1 = x0 - reach, y0 - reach, x1 + reach, y1 + reach
    local here = {}
    for k, e in ipairs(cands) do
      local m = e[2]
      if candBase[k] == c and m[2] >= x0 and m[2] <= x1 and m[3] >= y0 and m[3] <= y1 then here[#here + 1] = e end
    end
    local acc = 0
    for i = 1, #pts - 3, 2 do
      if pause and i % 32 == 1 and pause() then coroutine.yield() end
      local ax, ay, bx, by = pts[i], pts[i + 1], pts[i + 2], pts[i + 3]
      local vx, vy = bx - ax, by - ay
      local L2 = vx * vx + vy * vy
      if kinds[(i + 1) / 2] ~= N.KIND_TRANSPORT then
        for _, e in ipairs(here) do
          local m = e[2]
          do
            local t = L2 > 0 and math.max(0, math.min(1, ((m[2] - ax) * vx + (m[3] - ay) * vy) / L2)) or 0
            local d2 = (ax + vx * t - m[2]) ^ 2 + (ay + vy * t - m[3]) ^ 2
            local b = best[e[1]]
            if d2 <= near2 and (not b or d2 < b.d2) then
              best[e[1]] = { name = (m[4]:match("^([^,]+)") or m[4]), full = m[4], off = math.sqrt(d2), d2 = d2, node = e[1],
                leg = part.leg, cont = c, x = m[2], y = m[3], rx = ax + vx * t, ry = ay + vy * t,
                part = pi, along = acc + math.sqrt(L2) * t }
            end
          end
        end
      end
      acc = acc + math.sqrt(L2)
    end
  end
  -- (not one the route takes a flight from: learned there, "Learn the flight path, then...")
  local from = {}
  for _, leg in ipairs(r.legs or {}) do
    if leg.ride and leg.ride.pts then from[leg.ride[leg.from == 2 and 10 or 9] or ""] = true end
  end
  -- (in the order the route passes them)
  local list = {}
  for _, b in pairs(best) do
    if not from[b.full] then list[#list + 1] = b end
  end
  table.sort(list, function(a, b) return a.part < b.part or (a.part == b.part and a.along < b.along) end)
  r.learnAt, r.learnHint = at, list[1] and list or false
  return list
end

-- A flight master's detour (N.LearnOnRoute's `h`) as walked (asked 2026-11-08: "flight path detour suggestions don't
-- follow roads/paths, they should still do this if possible"): routed from where it leaves the route to the flight
-- master as any walk is, along the roads where they go there (kept with the route's fixed walks, LegRoute: its start
-- taken every DETOUR_SNAP_YD so it isn't routed again as the player moves). Flat { x1, y1, x2, y2, ... } on h.cont, or
-- nil while it's worked out, or with no way found (the straight line then).
-- In the game the walk is worked out in the background (Router.Background), the straight line drawn meanwhile: routed in
-- the redraw itself it was a whole walk search in one frame each time the route moved where the detour leaves it, about
-- 130 ms on a leveling character's routes, most of which pass a flight master not learned yet (reported for 1.2.5 and
-- 1.2.6: "spikes and stuttering of around 130 ms when a route is active").
N.DETOUR_SNAP_YD = 5
N.DETOUR_RETRY = 0.5 -- seconds: a detour still being worked out (or with no way) asked again no sooner (every redraw)
N.DETOUR_KEPT = 64 -- detours worked out kept (by where they leave the route; all let go past this many)
local detourTried = {} -- [key] = when it was last asked and came back with nothing to draw
local detourPaths, detourPathN = {}, 0 -- [key] = the walk's points, once worked out
function N.DetourPath(h)
  if not (h and h.rx and ns.Router and ns.Router.Route) then return nil end
  local k = N.DETOUR_SNAP_YD
  local rx, ry = math.floor(h.rx / k + 0.5) * k, math.floor(h.ry / k + 0.5) * k
  local key = string.format("%d:%d:%d:%s", h.cont, rx, ry, tostring(h.node))
  if detourPaths[key] then return detourPaths[key] end
  local now = GetTime()
  local t = detourTried[key]
  if t and now - t < N.DETOUR_RETRY then return nil end
  local function Keep(r)
    if not r or r.pending or Unwalkable(r) or not r.pts or #r.pts < 4 then
      detourTried[key] = GetTime()
      return nil
    end
    detourTried[key] = nil
    if detourPathN >= N.DETOUR_KEPT then detourPaths, detourPathN = {}, 0 end
    detourPaths[key], detourPathN = r.pts, detourPathN + 1
    return r.pts
  end
  local R = ns.Router
  if R.WARM and not R.SYNC_WALKS and R.Background then -- (as in the game; tests: at once)
    detourTried[key] = now -- (queued: not asked again until it's done or DETOUR_RETRY on)
    R.Background("detour:" .. key, function()
      return LegRoute(h.cont, rx, ry, h.x, h.y, { offroad = false, roads = true }, true)
    end, function(r)
      if Keep(r) and ns.GPS and ns.GPS.Redraw then ns.GPS.Redraw() end
    end)
    return nil
  end
  return Keep(LegRoute(h.cont, rx, ry, h.x, h.y, { offroad = false, roads = true }, true))
end

-- Called every redraw: "Arrived" goes a few seconds after reaching the last stop (the route
-- went at once).
N.ARRIVED_SHOWN = 5
function N.Tick()
  if ns.NoGo then ns.NoGo.Tick() end -- (the no-go areas a stop or the player is in: lifted, NoGo.lua)
  if N.arrivedAt and GetTime() - N.arrivedAt > N.ARRIVED_SHOWN then N.arrivedAt = nil end
  N.CheckQuestAreaFallback()
  N.DropLetGoAsks() -- (a question let go unanswered: asked again below, not waited on for ever)
  N.CheckQuestParts() -- (a quest's area in parts: the nearest part, looked at again only now and then)
  -- (the zones too high and the risk question, once a ride check that held them back is done)
  if N.route and N.routeX and (N.riskQuestion or not N.RideChecking()) then
    N.CheckRedRoute(N.routeX, N.routeY, N.routeCont, GetTime())
  end
  N.CheckHostileRoute() -- (the other faction's territory on a route settled since: said once)
  N.CheckRefused(GetTime())
  N.CheckLoopCooling() -- (a farming loop's node reached a while ago due again: back on the map)
end

-- Heights in an underground city: its floors' height at (x, y) on `level` (the model's
-- own, relative), or nil.
local HTILE = 1600 / 3
local RUN = {} -- (a run's length character: ALPHABET, 1 to 64)
do
  local chars = "0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz-_"
  for i = 1, #chars do RUN[chars:byte(i)] = i end
end
function N.CityHeight(level, x, y)
  local h, g = ns.CityHeights and ns.CityHeights[level], ns.Terrain and ns.Terrain[level]
  if not (h and g and x) then return nil end
  local k = HTILE / g.cell
  local col = math.floor(((32 - y / HTILE) - g.tx0) * k) + 1
  local row = math.floor(((32 - x / HTILE) - g.ty0) * k) + 1
  local s = h.rows[row]
  if s and h.runs then
    -- (an instance's rows, Data/Instances.lua: runs of a height character and its length;
    -- a row is spelled out the first time it's read)
    h.plain = h.plain or {}
    if not h.plain[row] then
      local out = {}
      for i = 1, #s - 1, 2 do out[#out + 1] = s:sub(i, i):rep(RUN[s:byte(i + 1)] or 1) end
      s = table.concat(out)
      h.rows[row], h.plain[row] = s, true
    end
  end
  local b = s and s:byte(col)
  if not b or b == 46 then return nil end -- (".": no floor)
  if b > 92 then b = b - 1 end -- (the backslash isn't used)
  return (b - 48) * h.step + h.z0
end

-- A stop's height, the game's: its own (a city place's, a boss's), else that of the town place it's at (N.StopHeight:
-- a map click by Brill's Enchanting trainer, upstairs, was routed to the floor under it, going down toward the cellar,
-- though not "arrived" there; the QA runner's dry run, 2026-10-07), or down in an underground city, the floor's under it
-- (the most common near it: N.CityFloor); nil when unknown.
function N.StopZ(d)
  if d.z then return d.z end
  local h = N.StopHeight(d)
  if h then return h end
  local l = ns.CityLevels and ns.CityLevels[d.cont]
  local h = l and l.zoff and N.CityFloor(d.cont, d.x, d.y)
  return h and h + l.zoff or d.guessZ -- (else its guess when made, N.GuessStopZ)
end

-- The player's height in an underground city's own terms (its heights are the model's: the
-- game's height less the level's zoff), or nil when unknown.
function N.PlayerCityZ(level)
  local l = ns.CityLevels and ns.CityLevels[level]
  -- (WoW Forever gives none: the floor followed along the roads, N.TrackCityZ)
  local z = l and l.zoff and (N.PlayerZ() or (N.playerX and N.TrackCityZ(level, N.playerX, N.playerY)))
  return z and z - l.zoff or nil
end

-- The floor a stop is on: the most common floor height within a few yards (a marker can
-- sit on a sliver of another floor, under or beside a counter).
N.FLOOR_AROUND_YD = 4
function N.CityFloor(level, x, y)
  local count, best, bestN = {}, nil, 0
  local r = N.FLOOR_AROUND_YD
  for dx = -r, r, 2 do
    for dy = -r, r, 2 do
      local h = N.CityHeight(level, x + dx, y + dy)
      if h then
        count[h] = (count[h] or 0) + 1
        if count[h] > bestN then best, bestN = h, count[h] end
      end
    end
  end
  return best
end

-- The player's floor unknown (not followed yet: N.TrackCityZ), the height the route starts at by them on `level`, in
-- its own terms (less zoff), or nil: the hint as the route goes. The top floor over them was a walkway: "Below you, 17 yd
-- down" by a merchant on the ring under it, the route 23 yd along the ring (Undercity, 2026-11-14).
N.ROUTE_START_YD = 8
function N.RouteStartCityZ(level, px, py)
  local l = ns.CityLevels and ns.CityLevels[level]
  local p = N.route and N.route.parts and N.route.parts[1]
  if not (l and l.zoff and p and p.cont == level and p.zs and p.zs[1] and p.pts and p.pts[2]) then return nil end
  if (p.pts[1] - px) ^ 2 + (p.pts[2] - py) ^ 2 > N.ROUTE_START_YD ^ 2 then return nil end
  return p.zs[1] - l.zoff
end

-- Where the stop is against the player, up or down: "down" / "up" and yards (nil when on
-- another level: down or up a lift), or nil when it's about level with them.
N.HEIGHT_HINT_YD = 6
function N.HeightHint(px, py, cont)
  local d = N.dest
  if not (d and px and ns.CityLevels) then return nil end
  if N.StopRoom(d) then return nil end -- (through a teleporter: the steps say so, not "Below you")
  -- (what's walked to now: the next stop, or where the next ride (a flight, a lift) is boarded)
  local tc, tx, ty = d.cont, d.x, d.y
  local legs = N.route and N.route.legs
  if legs and legs[1] and legs[1].walk and legs[2] and legs[2].ride then
    local t, from = legs[2].ride, legs[2].from
    tc, tx, ty = from == 1 and t[1] or t[4], from == 1 and t[2] or t[5], from == 1 and t[3] or t[6]
  end
  local lvl = N.PlayerLevel(cont)
  if Geo.Base(tc) ~= Geo.Base(lvl) then return nil end
  if tc ~= lvl then
    if ns.CityLevels[tc] then return "down" end
    if ns.CityLevels[lvl] then return "up" end
    return nil
  end
  -- (in a capital, near a stop with its height: the floor followed along its roads, phase 3; "23 yd below you" from
  -- the Drag for a trainer down in the Cleft)
  if not ns.CityLevels[lvl] then
    if not (tx == d.x and ty == d.y and d.z and N.InCapital(lvl, tx, ty) and N.InCapital(lvl, px, py)) then
      return N.LandHeightHint(lvl, px, py, tx, ty, d)
    end
    if (tx - px) ^ 2 + (ty - py) ^ 2 > N.FLOOR_HINT_YD ^ 2 then return nil end
    local zp = N.FollowedZ(lvl)
    zp = zp or N.PlayerHeightNear(lvl, px, py) -- (no floor followed: the roads by the player, one floor)
    if not zp then return N.StopOffGround(d) end -- (no floor followed: up or down from the roads by it, if a floor off)
    -- (a stop a floor off its roads (N.StopOffGround) said from OFF_FLOOR_Z: the city grid's floor followed at Acolyte
    -- Dellis's door is 99 against her 104.8, under HEIGHT_HINT_YD)
    local lim = N.StopOffGround(d) and N.OFF_FLOOR_Z or N.HEIGHT_HINT_YD
    if math.abs(d.z - zp) < lim then return nil end
    return d.z < zp and "down" or "up", math.abs(d.z - zp)
  end
  if not ns.CityLevels[lvl] then return nil end
  -- (the player's own height, and the stop's when it has one: not the top floor over them)
  local zoff = ns.CityLevels[lvl].zoff
  local zs = (tx == d.x and ty == d.y and d.z and zoff) and d.z - zoff or N.CityFloor(lvl, tx, ty)
  local zp = N.PlayerCityZ(lvl) or N.RouteStartCityZ(lvl, px, py) or N.CityHeight(lvl, px, py)
  if not (zs and zp) or math.abs(zs - zp) < N.HEIGHT_HINT_YD then return nil end
  return zs < zp and "down" or "up", math.abs(zs - zp)
end

-- Out on the land, near the stop (LAND_HINT_YD): its height against the player's from the map's ground (Ground.lua: the
-- game gives no player height), "Above you, 20 yd up" (Kooki3z 2026-11-20: "since we know on routing height changes, why
-- can't we say when we get closer to the destination how much higher/lower it is?"). The player's: the floor followed
-- (a bridge, N.FollowedZ), else the ground under them; the stop's: its own height, else the ground there. Not in caves
-- or buildings (the ground's height there is the hill over them), nor under LAND_HINT_Z apart (the ground's bumps).
N.LAND_HINT_YD = 80
N.LAND_HINT_Z = 8
function N.GroundAt(level, x, y)
  local GD = ns.Ground
  if not (GD and GD.PointHeight and x and y) then return nil end
  local was = GD.force
  GD.force = true -- (the map's ground data, the road tools open or not)
  local ok, h = pcall(GD.PointHeight, level, x, y)
  GD.force = was
  return ok and type(h) == "number" and h or nil
end
function N.LandHeightHint(lvl, px, py, tx, ty, d)
  if not (tx == d.x and ty == d.y) then return nil end -- (the stop itself, not a ride's dock)
  if (tx - px) ^ 2 + (ty - py) ^ 2 > N.LAND_HINT_YD ^ 2 then return nil end
  -- (a stop with no height of its own in a capital, a building or a city grid's box: its guess (N.GuessStopZ: the
  -- grid's floor there), never the map's ground, the rock under the city or the hill over it. Item 97: a guard's
  -- marker in Orgrimmar's Hunter's Hall, the ground 9 under the hall's floor at 59: "Below you, 50 yd down" in the hall)
  local zs = d.z
  if not zs then
    if N.InCapital(lvl, tx, ty) or N.InBuilding(lvl, tx, ty) or N.InGridBox(lvl, tx, ty) then
      zs = d.guessZ
    else
      zs = N.GroundAt(lvl, tx, ty)
    end
  end
  local zp = N.PlayerHeightNear(lvl, px, py)
  if not (zs and zp) or math.abs(zs - zp) < N.LAND_HINT_Z then return nil end
  return zs < zp and "down" or "up", math.abs(zs - zp)
end

-- Near a stop upstairs or in a cellar (N.FLOOR_HINT_YD): "Upstairs: <it>" / "Downstairs: <it>", for the directions.
N.FLOOR_HINT_YD = 60
function N.FloorText(px, py, cont)
  local d = N.dest
  local fl = d and px and N.StopFloor(d)
  if not fl or Geo.Base(d.cont) ~= Geo.Base(cont) or (d.x - px) ^ 2 + (d.y - py) ^ 2 > N.FLOOR_HINT_YD ^ 2 then return nil end
  return (fl > 0 and "|cffffc080" or "|cff80c0ff")
    .. Format(fl > 0 and L["Upstairs: %s"] or L["Downstairs: %s"], d.name or L["the stop"]) .. "|r"
end

-- On a road with its heights going up or down (stairs or a ramp set with Edit Road's Set Heights, a building's stairs:
-- the route's own heights, never the player's, which the game doesn't give; 1.3.10, issue #685): how far up or down the
-- climb the player is on goes, "12 yd up", from where they are on the route to where it levels off or turns back (within
-- SLOPE_AHEAD_YD). Nil off one, or when it's less than SLOPE_MIN_YD.
N.SLOPE_MIN_YD, N.SLOPE_AHEAD_YD, N.SLOPE_FLAT_Z = 2, 200, 0.05
function N.SlopeHint(part)
  local hs = part and (part.fz or part.zs)
  local pts = part and part.pts
  if not (hs and pts and hs[1] and hs[2]) then return nil end
  local h0 = hs[1]
  local sign = hs[2] > h0 + N.SLOPE_FLAT_Z and 1 or hs[2] < h0 - N.SLOPE_FLAT_Z and -1 or nil
  if not sign then return nil end
  local last, along = h0, 0
  for k = 2, #pts / 2 do
    local h = hs[k]
    if not h or (h - last) * sign <= N.SLOPE_FLAT_Z then break end
    along = along + math.sqrt((pts[2 * k - 1] - pts[2 * k - 3]) ^ 2 + (pts[2 * k] - pts[2 * k - 2]) ^ 2)
    last = h
    if along > N.SLOPE_AHEAD_YD then break end
  end
  local dz = math.abs(last - h0)
  if dz < N.SLOPE_MIN_YD then return nil end
  return sign > 0 and "up" or "down", dz
end
function N.SlopeText()
  local r = N.route
  local way, dz = N.SlopeHint(r and r.parts and r.parts[1])
  if not way then return nil end
  return (way == "down" and "|cff80c0ff" or "|cffffc080")
    .. Format(way == "down" and L["%s down"] or L["%s up"], N.FormatDistance(dz, true)) .. "|r"
end

-- "It's over the ridge" (1.4.1, item 113b): out on the land, a stop within RIDGE_YD the player can't see, the ground
-- between rising RIDGE_SHOW_Z or more over the line from the player's eye to it (the map's ground, Ground.lua; the
-- player's height as N.PlayerHeightNear has it, never the game's), and which way round the route goes: the side of the
-- line its farthest point is on, RIDGE_ROUND_YD or RIDGE_ROUND_SHARE of the way off it (else it goes up and over). On
-- the world grid, a stop on about the player's level (RIDGE_LEVEL_Z) the grid can't walk to straight (WorldGrid.Clear:
-- a wall's sides have no links) with the route RIDGE_DETOUR times as long is behind a wall. Said while it holds, down
-- to RIDGE_KEEP_Z (no flicking at the crest); worked out again RIDGE_STEP_YD on or after RIDGE_SECS.
-- "ridge" | "wall", "left" | "right" | nil; or nil.
N.RIDGE_YD, N.RIDGE_MIN_YD = 150, 20
N.RIDGE_EYE_Z = 2 -- (yards over the ground: the player's eye, and the stop's own middle)
N.RIDGE_SHOW_Z, N.RIDGE_KEEP_Z = 3, 1
N.RIDGE_SAMPLE_YD = 3
N.RIDGE_ROUND_YD, N.RIDGE_ROUND_SHARE = 15, 0.25
N.RIDGE_LEVEL_Z, N.RIDGE_DETOUR, N.RIDGE_WALL_YD = 6, 1.5, 80
N.RIDGE_STEP_YD, N.RIDGE_SECS = 3, 1
N.ridgeKept = nil -- { d, x, y, at, kind, side }
function N.RidgeSide(r, px, py, tx, ty, D)
  local part = r and r.parts and r.parts[1]
  local pts = part and part.pts
  if not pts then return nil end
  local vx, vy = tx - px, ty - py
  local best, bestAbs, along = 0, 0, 0
  for k = 1, #pts / 2 do
    if k > 1 then along = along + math.sqrt((pts[2 * k - 1] - pts[2 * k - 3]) ^ 2 + (pts[2 * k] - pts[2 * k - 2]) ^ 2) end
    if along > 4 * D then break end
    -- (X north, Y west: + is to the left of the line, as Turns.Bend's)
    local off = (vx * (pts[2 * k] - py) - vy * (pts[2 * k - 1] - px)) / D
    if math.abs(off) > bestAbs then best, bestAbs = off, math.abs(off) end
  end
  if bestAbs < math.max(N.RIDGE_ROUND_YD, N.RIDGE_ROUND_SHARE * D) then return nil end
  return best > 0 and "left" or "right"
end
function N.RidgeHint(px, py, cont)
  local d, r = N.dest, N.route
  if not (d and r and px and d.x and not r.flying) then N.ridgeKept = nil return nil, nil end
  local lvl = N.PlayerLevel(cont)
  if d.cont ~= lvl or (ns.CityLevels and ns.CityLevels[lvl]) then return nil, nil end
  local legs = r.legs
  if legs and legs[1] and legs[1].walk and legs[2] and legs[2].ride then return nil, nil end -- (a ride first: not the stop)
  local tx, ty = d.x, d.y
  local D = math.sqrt((tx - px) ^ 2 + (ty - py) ^ 2)
  if D > N.RIDGE_YD or D < N.RIDGE_MIN_YD then N.ridgeKept = nil return nil, nil end
  local now = GetTime and GetTime() or 0
  local k = N.ridgeKept
  if k and k.d == d and (k.x - px) ^ 2 + (k.y - py) ^ 2 < N.RIDGE_STEP_YD ^ 2 and now - k.at < N.RIDGE_SECS then
    return k.kind, k.side
  end
  local shown = k and k.d == d and k.kind or nil
  local kind
  -- (not in a capital, a building or over a cave: the ground there is the rock over the floor walked)
  if not (N.InCapital(lvl, px, py) or N.InCapital(lvl, tx, ty) or N.InBuilding(lvl, px, py) or N.InBuilding(lvl, tx, ty)
      or N.InGridBox(lvl, tx, ty) or N.InGridBox(lvl, px, py) or N.Indoors() == true) then
    local WG = ns.WorldGrid
    local over = WG and WG.CaveAt and (WG.CaveAt(lvl, px, py) or WG.CaveAt(lvl, tx, ty))
    local zp = not over and N.PlayerHeightNear(lvl, px, py)
    local zs = zp and (d.z or N.GroundAt(lvl, tx, ty))
    if zp and zs then
      local e0, e1 = zp + N.RIDGE_EYE_Z, zs + N.RIDGE_EYE_Z
      local n = math.floor(D / N.RIDGE_SAMPLE_YD)
      local top, seen = -math.huge, 0
      for q = 1, n - 1 do
        local t = q / n
        local g = N.GroundAt(lvl, px + (tx - px) * t, py + (ty - py) * t)
        if g then
          seen = seen + 1
          top = math.max(top, g - (e0 + (e1 - e0) * t))
        end
      end
      if seen >= (n - 1) / 2 and top >= (shown == "ridge" and N.RIDGE_KEEP_Z or N.RIDGE_SHOW_Z) then kind = "ridge" end
      -- (behind a wall, on the world grid: about level, not straight across on its floor, and well round)
      if not kind and D <= N.RIDGE_WALL_YD and math.abs(zs - zp) < N.RIDGE_LEVEL_Z and WG and WG.On and WG.On()
          and WG.Clear and (r.walkYards or 0) >= N.RIDGE_DETOUR * D then
        local c = WG.Cont(lvl)
        if c and not WG.Clear(c, px, py, zp, tx, ty, zs) then kind = "wall" end
      end
    end
  end
  local side = kind and N.RidgeSide(r, px, py, tx, ty, D) or nil
  N.ridgeKept = { d = d, x = px, y = py, at = now, kind = kind, side = side }
  return kind, side
end
N.RIDGE_WORDS = {
  ridge = { left = L["Over the ridge, round to the left"], right = L["Over the ridge, round to the right"],
    none = L["Over the ridge, up and over"] },
  wall = { left = L["Behind a wall, round to the left"], right = L["Behind a wall, round to the right"] },
}
function N.RidgeText(px, py, cont)
  local kind, side = N.RidgeHint(px, py, cont)
  local w = kind and N.RIDGE_WORDS[kind]
  local t = w and w[side or "none"]
  return t and ("|cffd8c8a0" .. t .. "|r") or nil
end

function N.HeightText(px, py, cont)
  local ridge = N.RidgeText(px, py, cont)
  local way, yd = N.HeightHint(px, py, cont)
  local h
  if not way then
    h = N.SlopeText()
  else
    local color = way == "down" and "|cff80c0ff" or "|cffffc080"
    if not yd then
      h = color .. (way == "down" and L["Below you (down a lift)"] or L["Above you (up a lift)"]) .. "|r"
    else
      h = color .. Format(way == "down" and L["Below you, %s down"] or L["Above you, %s up"], N.FormatDistance(yd, true)) .. "|r"
    end
  end
  if ridge and h then return ridge .. "  " .. h end
  return ridge or h
end

-- A stop that's a service (a guard's "Bank", "Auction House", a trainer...) is reached when
-- its window opens near it: any of the bankers, not only the spot the guard marked.
-- (event -> words in the stop's name)
N.SERVICES = {
  BANKFRAME_OPENED = { "bank" },
  AUCTION_HOUSE_SHOW = { "auction" },
  MAIL_SHOW = { "mailbox" },
  TAXIMAP_OPENED = { "flight master", "bat handler", "wind rider", "gryphon", "hippogryph" },
  TRAINER_SHOW = { "trainer" },
  MERCHANT_SHOW = { "vendor", "merchant", "supplies", "goods" },
}
N.SERVICE_YD = 60
function N.OnService(event, px, py, cont)
  local words, d = N.SERVICES[event], N.dest
  if not (words and d and d.name and px) or d.corpse then return false end
  if Geo.Base(d.cont) ~= Geo.Base(cont) or (d.x - px) ^ 2 + (d.y - py) ^ 2 > N.SERVICE_YD ^ 2 then return false end
  local name = d.name:lower()
  for _, w in ipairs(words) do
    if name:find(w, 1, true) then
      d.served = true
      return true
    end
  end
  return false
end

-- The highest drop off a ledge the player survives with health to spare: falls up to
-- FALL_FREE yards cost nothing, then about FALL_PER_YD of their health each yard. A ghost
-- takes no fall damage. In combat as out of it (Kooki3z 2026-11-23: "ignore the in combat jumping distance rule").
N.FALL_FREE = 14
N.FALL_PER_YD = 0.02
N.FALL_KEEP = 0.3 -- of their health left after the fall, at least
-- (this client hides the player's health from addons, out of combat too: out of combat it's taken as FALL_SECRET_HEALTH
-- of the most, health coming back out of combat, so the safe jumps down a capital's ledges are routed (Kooki3z
-- 2026-11-20 in Orgrimmar: "should be jumpable cliffside, you can safely jump down from areas in org"; 22 yd from
-- by the Hall of Legends to the Valley of Strength). Options > Routing's Safe drop sets it: N.SafeDropSetting.)
N.FALL_SECRET_HEALTH = 0.8
-- Jumps avoided (Kooki3z 2026-11-23: "allow right click to avoid the jump"): a jump down or across on the route,
-- right-clicked on the map, "Avoid This Jump" (GPSFrame's G.JumpClick): this trip finds another way, rerouting and after
-- a /reload (saved with the stops, as a removed swim); a new trip jumps again. Each is its top: no drop or running jump
-- whose top is within JUMP_BAN_YD of one is taken, whichever grid or road it's on (Router's road drops, the world
-- grid's ledges and drop links, the city grid's drop and jump links, the cliff walls' ways down and the ground's cliffs:
-- Passability.SetJumpBans). N.jumpBanStamp changes with them (WorldGrid.CostKey: the grids' walks kept by it).
N.JUMP_BAN_YD = 10
-- (the spell-jump planner's own bans, `auto`: a rim's whole stretch round the jump (`r`), not its spot. Kooki3z
-- 2026-11-23 in Tanaris, a warrior's Walk on Air: 20-60 s of "Working out the route..." while the planner banned the
-- rim spot by spot, the world grid's falls (WorldGrid.FarDrops) offering the next along it, a grid search each)
N.JUMP_BAN_AUTO_YD = 150
N.JUMP_BAN_AUTO_Z = 15 -- (... only along the rim: a top this near the banned one's height; asked without a height, the
-- old reach, JUMP_BAN_YD: two cliffs one over the other 100 yd apart stay told apart)
N.jumpBans = {}
N.jumpBanStamp = 0
function N.JumpBanned(cont, x, y, z)
  local list = N.jumpBans
  if not (list[1] and x and y) then return false end
  for i = 1, #list do
    local b = list[i]
    local r = N.JUMP_BAN_YD
    if b.r and z and b.z and math.abs(z - b.z) <= N.JUMP_BAN_AUTO_Z then r = b.r end
    if (cont == nil or b.cont == cont) and (b.x - x) ^ 2 + (b.y - y) ^ 2 <= r * r then return true end
  end
  return false
end
-- ... any within reach of the stretch from (ax, ay) to (bx, by) (a cliff wall's section, Passability.CliffSection).
-- `line` (that wall's points, x, y, ...): the planner's own bans (`auto`) on it reach their whole `r` along it, as
-- along a rim (JUMP_BAN_AUTO_YD); a ban's top within JUMP_BAN_YD of the line is on it. Its tops have no height there (a
-- drawn cliff's drop marked on a grid's walk, Router.MarkBigDrops), so not by height: another cliff wall under it stays
-- its own. With the world grid on, a 10 yd reach let its walk cross the same drawn cliff 23 yd over, and the planner
-- weighed that jump against itself: "walk", then the same cliff decided again.
function N.NearWallLine(line, x, y, r)
  for i = 1, #line - 3, 2 do
    local ax, ay, vx, vy = line[i], line[i + 1], line[i + 2] - line[i], line[i + 3] - line[i + 1]
    local L2 = vx * vx + vy * vy
    local t = L2 > 0 and math.max(0, math.min(1, ((x - ax) * vx + (y - ay) * vy) / L2)) or 0
    if (ax + vx * t - x) ^ 2 + (ay + vy * t - y) ^ 2 <= r * r then return true end
  end
  return false
end
function N.JumpBannedAlong(cont, ax, ay, bx, by, line)
  local list = N.jumpBans
  if not (list[1] and ax and bx) then return false end
  local vx, vy = bx - ax, by - ay
  local L2 = vx * vx + vy * vy
  for i = 1, #list do
    local b = list[i]
    if cont == nil or b.cont == cont then
      local r = N.JUMP_BAN_YD
      if b.auto and b.r and line and N.NearWallLine(line, b.x, b.y, N.JUMP_BAN_YD) then r = b.r end
      local t = L2 > 0 and math.max(0, math.min(1, ((b.x - ax) * vx + (b.y - ay) * vy) / L2)) or 0
      if (ax + vx * t - b.x) ^ 2 + (ay + vy * t - b.y) ^ 2 <= r * r then return true end
    end
  end
  return false
end
-- (the bans in force told to the terrain's cliffs, the routes and walks worked out again)
function N.SyncJumps()
  N.jumpBanStamp = N.jumpBanStamp + 1
  local P = ns.Passability
  if P and P.SetJumpBans then P.SetJumpBans(N.jumpBans) end
  if ns.Router and ns.Router.WallsChanged then ns.Router.WallsChanged() end
  N.Invalidate(true, true)
end
-- The jump whose top is (x, y) on `cont` left out of this trip.
function N.AvoidJump(cont, x, y)
  if not (cont and x and y) or N.JumpBanned(cont, x, y) then return false end
  N.jumpBans[#N.jumpBans + 1] = { cont = cont, x = x, y = y }
  N.SaveStops()
  N.SyncJumps()
  if ns.GPS and ns.GPS.Redraw then ns.GPS.Redraw() end
  return true
end
-- A leg's jumps avoided (item 26, Kooki3z 2026-11-24 on bbc4c8c4: "Avoid This Jump" changed nothing; its 10 yd spot
-- ban only moved the drop a few yards along the rim). A jump's right-click avoids for the leg to its stop (the stop's
-- `avoidJumps`, saved with it, gone with it when reached or the route is cleared): a spell jump's, the spell jumps
-- ("spell": the leg's drops within the player's own Safe drop, N.PlainSafeDrop); a plain jump's, every jump ("all": no
-- drop past about a step, AVOID_JUMPS_YD: the walk way). The leg's searches get it as their `maxDrop` (N.LegMaxDrop,
-- Stretch): the world grid's falls and baked drops, the city grid's drop links and the Router's own all read that.
N.AVOID_JUMPS_YD = 4
function N.LegMaxDrop(d)
  local a = d and d.avoidJumps
  if a == "all" then return N.AVOID_JUMPS_YD end
  if a == "spell" then return math.min(N.PlainSafeDrop(), N.SafeDrop()) end
  return nil
end
-- Swimming avoided for the way to one stop (item 42c, Kooki3z 2026-11-24: right-clicking a swim avoided it for every
-- stop in the route): the stop's `avoidSwim`, saved with it, gone with it or a cleared route; its stretch's searches get
-- `noSwim` (the world grid's water at the avoided swim's cost). With world routing off the Router's own searches weigh
-- water by one setting for all (Passability.avoidSwim): the trip's then, N.SkipSwim.
function N.AvoidLegSwim(i)
  local d = N.stops[i]
  if not d or d.avoidSwim then return false end
  N.NoteAvoid({ what = "swim", key = N.RiskKey(d) })
  d.avoidSwim = true
  N.SaveStops()
  N.Invalidate(true, true)
  if ns.GPS and ns.GPS.Redraw then ns.GPS.Redraw() end
  return true
end
-- The leg to stop `i` (its index in N.stops) avoiding `kind`'s jumps ("spell" or "all"; "all" kept over "spell").
function N.AvoidLegJumps(i, kind)
  local d = N.stops[i]
  if not (d and (kind == "spell" or kind == "all")) then return false end
  if d.avoidJumps == "all" or d.avoidJumps == kind then return false end
  N.NoteAvoid({ what = "jumps", key = N.RiskKey(d), old = d.avoidJumps })
  d.avoidJumps = kind
  N.SaveStops()
  N.Invalidate(true, true)
  if ns.GPS and ns.GPS.Redraw then ns.GPS.Redraw() end
  return true
end
-- Undo for the avoids above (item 96, 1.4.1: the controller's Undo while picking a jump or swim, Pad.lua; Kooki3z asked
-- for "avoid ... and undo"): each avoid made (a leg's jumps, a leg's swim, a trip's swim ban with world routing off) is
-- noted, the last one taken back first. One whose stop is gone (reached, removed, another trip) or whose trip's swim
-- bans were replaced is skipped. Not saved: a /reload starts with none.
N.avoidUndo = {}
N.AVOID_UNDO_MAX = 20
function N.NoteAvoid(e)
  local list = N.avoidUndo
  list[#list + 1] = e
  if #list > N.AVOID_UNDO_MAX then table.remove(list, 1) end
end
-- the stop an undo entry is for (by its spot, N.RiskKey: the stops are copied as they're set again), or nil
do -- (its locals in a block: the file's main chunk is at Lua 5.1's 200)
local function UndoStop(e)
  for _, d in ipairs(N.stops) do
    if d.x and N.RiskKey(d) == e.key then return d end
  end
  return nil
end
local function UndoValid(e)
  if e.what == "skipSwim" then return e.bans == N.swimBans and #N.swimBans >= e.n end
  local d = UndoStop(e)
  if not d then return false end
  if e.what == "swim" then return d.avoidSwim == true end
  return d.avoidJumps ~= nil and d.avoidJumps ~= e.old
end
-- Whether there's an avoid to take back now.
function N.CanUndoAvoid()
  for i = #N.avoidUndo, 1, -1 do
    if UndoValid(N.avoidUndo[i]) then return true end
  end
  return false
end
-- The last avoid taken back (the route worked out again); false with none.
function N.UndoAvoid()
  local list = N.avoidUndo
  while #list > 0 do
    local e = table.remove(list)
    if UndoValid(e) then
      if e.what == "skipSwim" then
        for k = #N.swimBans, e.n + 1, -1 do N.swimBans[k] = nil end
        N.noSwim = e.noSwim
        N.SaveStops()
        N.SyncSwim()
      else
        local d = UndoStop(e)
        if e.what == "swim" then d.avoidSwim = nil else d.avoidJumps = e.old end
        N.SaveStops()
      end
      N.Invalidate(true, true)
      if ns.GPS and ns.GPS.Redraw then ns.GPS.Redraw() end
      return true
    end
  end
  return false
end
end
-- The fall spell the trip's drops are planned with (Kooki3z 2026-11-23: "allow right click to avoid the jump using
-- spell or item"): a jump's right-click, "Use Slow Fall" (FallSpells.RowKey); FallSpells.Look takes it while it's
-- ready, else the one with the biggest reach. nil: back to that.
N.fallPick = nil
function N.PickFallSpell(name)
  if N.fallPick == name then return false end
  N.fallPick = name
  N.SaveStops()
  local FS = ns.FallSpells
  if FS and FS.Refresh then FS.Refresh() end -- (another reach: the route worked out again, N.OptionsChanged)
  return true
end
function N.ResetJumps()
  local had = N.jumpBans and N.jumpBans[1] or N.fallPick or N.spellJumpsOff or N.jumpPlan
  N.jumpBans, N.fallPick = {}, nil
  N.jumpPlan, N.spellJumpsOff = nil, nil
  if had then
    local P = ns.Passability
    N.jumpBanStamp = N.jumpBanStamp + 1
    if P and P.SetJumpBans then P.SetJumpBans(N.jumpBans) end
    local FS = ns.FallSpells
    if FS and FS.Refresh then FS.Refresh() end
  end
end
-- The trip's spell jumps, all survivable (Kooki3z 2026-11-23: "the thing to determine is how many jumps are needed for
-- the trip and if a cooldown on the spell prevents the rest of the jumps from being survivable thus making jumping not
-- faster"). Each route worked out (Apply) is looked at: its drops past the player's own safe drop, in order, each at
-- the time the player gets there (the walk at their speed, rides at RIDE_FACTOR times it: a rough clock, the cooldowns
-- being minutes), run through FallSpells.Budget. The first jump no source can take in time: left out (an automatic
-- avoid, `auto`, not saved) and the trip worked out again; that route compared with keeping the jump and waiting there
-- for the cooldown (this route's time and the wait): the faster kept (N.jumpPlan.decided[key] = "walk" or "wait"; a
-- wait keeps the jump, its step "Wait 0:40 for Gliding on Air, then jump down"). No source left at all (the last
-- Light Feather spent on an earlier jump): walked round. With waits in the trip, it's worked out once without any spell
-- jump (N.spellJumpsOff) and kept so when that's as fast (SPELL_JUMP_GAIN): jumping that isn't faster isn't taken.
-- Once a trip (N.trip); a new trip looks again.
N.RIDE_FACTOR = 3
N.SPELL_JUMP_GAIN = 2 -- seconds: jumping and waiting must win by this much over walking it
N.SPELL_JUMP_TRIES = 3 -- jumps left out a trip, at most (on the grid each a rim's stretch, JUMP_BAN_AUTO_YD); then none
N.jumpPlan = nil
N.spellJumpsOff = nil
-- (a jump's spot by JUMP_KEY_YD cells: the walk's way to the same rim shifts its top a few yards as the player moves on,
-- and keyed to the yard each was a new jump, a new try, till the planner gave up on the spell: Tanaris 2026-11-23, a
-- warrior walking to the rim with Walk on Air 45 s from ready flipped to the way round)
N.JUMP_KEY_YD = 25
local function JumpKey(cont, x, y)
  local g = N.JUMP_KEY_YD
  return string.format("%s:%d:%d", tostring(cont), math.floor(x / g), math.floor(y / g))
end
-- The drops on route r needing a fall spell: { { t, dz, cont, x, y, key }, ... } in order.
function N.SpellJumps(r)
  local R = ns.Router
  local out = {}
  if not (r and r.parts and R and R.KIND_DROP) then return out end
  local plain = N.PlainSafeDrop()
  local cur, walk, mount, mounted = N.Speeds()
  local speed = math.max((cur and cur > 0.5) and cur or (mounted and mount) or walk or 7, 1)
  local yards = 0
  for _, part in ipairs(r.parts) do
    local pts, kinds = part.pts, part.kinds or {}
    for i = 1, #pts / 2 - 1 do
      local k = kinds[i]
      if k == R.KIND_DROP and kinds[i - 1] ~= R.KIND_DROP then
        local x, y = pts[2 * i - 1], pts[2 * i]
        local dz, _, _, water = nil, nil, nil, false
        if R.DropFall then dz, _, _, water = R.DropFall(pts, kinds, i) end -- (as the steps find it, Turns.DROP_NOTE_YD)
        -- (one into deep water needs no spell: WorldGrid.lua's WATER_DROP_MAX, 1.4.11)
        if dz and dz > plain + 0.5 and not water then
          local hz = part.fz or part.zs
          out[#out + 1] = { t = yards / speed, dz = dz, cont = part.cont, x = x, y = y, key = JumpKey(part.cont, x, y),
            z = hz and tonumber(hz[i]) or nil }
        end
      end
      local seg = math.sqrt((pts[2 * i + 1] - pts[2 * i - 1]) ^ 2 + (pts[2 * i + 2] - pts[2 * i]) ^ 2)
      local ride = k == 2 or (R.KIND_LIFT_DOWN and k == R.KIND_LIFT_DOWN) or (R.KIND_LIFT_UP and k == R.KIND_LIFT_UP)
      yards = yards + (ride and seg / N.RIDE_FACTOR or seg)
    end
  end
  return out
end
-- (the trip's seconds as N.TripSecs counts them)
local function RouteSecs(r)
  local cur, walk, mount, mounted = N.Speeds()
  local speed = (cur and cur > 0.5) and cur or (mounted and mount) or walk
  return N.TripSecs(r.totalYards or r.length or 0, r.totalSwim, r.totalRide, speed)
end
local function DropAuto(key)
  for i = #N.jumpBans, 1, -1 do
    if N.jumpBans[i].auto == key then table.remove(N.jumpBans, i) end
  end
end
function N.CheckSpellJumps(r)
  local FS = ns.FallSpells
  if not (r and FS and FS.Budget) or r.pending or r.flying or #N.stops == 0 then return nil end
  local plan = N.jumpPlan
  if not plan or plan.trip ~= N.trip then
    plan = { trip = N.trip, decided = {}, waits = {} }
    N.jumpPlan = plan
  end
  local secs = RouteSecs(r)
  if plan.offTest then -- (worked out without spell jumps: as fast, kept so; else back)
    plan.offTest = nil
    plan.offDone = true
    if secs <= plan.withSecs + N.SPELL_JUMP_GAIN then return "off" end
    N.spellJumpsOff = nil
    FS.Refresh()
    return "on"
  end
  if plan.pending then -- (worked out with the jump left out: walked round, or back to waiting there)
    local pd = plan.pending
    plan.pending = nil
    -- (the way with the jump left out priced with its own spell jumps' waits: on a long rim it's the same rim jumped
    -- a little further on, the same spell's cooldown to wait out, not a walk round. Counted as walking, every spot was
    -- "walked" in turn till the planner gave up on the spell; Tanaris 2026-11-23, Walk on Air 45 s from ready)
    if FS.Current() then
      local js = N.SpellJumps(r)
      if #js > 0 then
        local k2, w2 = FS.Budget(js, N.PlainSafeDrop(), plan.waits)
        if k2 then secs = secs + w2 end
      end
    end
    if secs <= pd.alt then
      plan.decided[pd.key] = "walk"
    else
      plan.decided[pd.key], plan.waits[pd.key] = "wait", true
      DropAuto(pd.key)
      N.SyncJumps()
      return "wait"
    end
  end
  if not FS.Current() then return nil end -- (no fall spell or item: no spell jump on any route)
  local jumps = N.SpellJumps(r)
  if #jumps == 0 then return nil end
  local k, wait = FS.Budget(jumps, N.PlainSafeDrop(), plan.waits)
  if k then
    local j = jumps[k]
    if plan.decided[j.key] == "walk" then return nil end -- (left out already: the ban's reach missed it)
    plan.tries = (plan.tries or 0) + 1
    if plan.tries > N.SPELL_JUMP_TRIES then
      -- (still a jump no source takes in time after that: the trip without spell jumps, once; never a jump the
      -- player can't make kept, nor another search along the rim)
      if plan.offDone or N.spellJumpsOff then return nil end
      plan.offDone = true
      N.spellJumpsOff = true
      FS.Refresh()
      return "off"
    end
    if wait ~= math.huge then plan.pending = { key = j.key, alt = secs + wait } else plan.decided[j.key] = "walk" end
    N.jumpBans[#N.jumpBans + 1] = { cont = j.cont, x = j.x, y = j.y, auto = j.key, r = N.JUMP_BAN_AUTO_YD, z = j.z }
    N.SyncJumps()
    return "walk"
  end
  -- (waits in it: is jumping faster at all? Not when every jump waited at was weighed already against the way with it
  -- left out ("wait" decided): that's the same question, and the trip without spell jumps is the slow search, the
  -- world grid at the plain safe drop; Tanaris 2026-11-23, a minute of "Working out the route...")
  local weighed = true
  for _, j in ipairs(jumps) do
    if plan.waits[j.key] and plan.decided[j.key] ~= "wait" then weighed = false end
  end
  if next(plan.waits) == nil then weighed = false end
  if (wait or 0) > 0 and not weighed and not plan.offDone and not N.spellJumpsOff then
    plan.withSecs, plan.offTest = secs + wait, true
    N.spellJumpsOff = true
    FS.Refresh()
    return "test"
  end
  return nil
end

-- (from the saved stops, `cdb`; nil: none)
function N.RestoreJumps(cdb)
  N.jumpBans = {}
  for _, b in ipairs(cdb and type(cdb.jumpBans) == "table" and cdb.jumpBans or {}) do
    if type(b) == "table" and type(b.cont) == "number" and type(b.x) == "number" and type(b.y) == "number" then
      N.jumpBans[#N.jumpBans + 1] = { cont = b.cont, x = b.x, y = b.y }
    end
  end
  N.fallPick = cdb and type(cdb.fallPick) == "string" and cdb.fallPick or nil
  N.jumpBanStamp = N.jumpBanStamp + 1
  local P = ns.Passability
  if P and P.SetJumpBans then P.SetJumpBans(N.jumpBans) end
end

-- The safe drop the routes take: the player's own (PlainSafeDrop, the Safe drop slider), or bigger with a class spell
-- ready for it (FallSpells.lua, option `useClassSpells`).
function N.SafeDrop()
  if UnitIsGhost and UnitIsGhost("player") then return math.huge end
  return math.max(N.PlainSafeDrop(), N.FallSpellDrop() or 0)
end
-- The safe drop a fall spell ready gives (FallSpells.MaxDrop); nil with none. What the city grid's own cap reads
-- (CityGrid.MaxDrop) and SafeDrop takes: one number for both grids. (The full-health option, `bigDropsFullHealth`, was
-- removed: item 28, the Safe drop slider the one limit without a spell.)
function N.FallSpellDrop()
  local FS = ns.FallSpells
  local v = FS and FS.MaxDrop() or 0
  return v > 0 and v or nil
end
-- Options > Routing's Safe drop (Kooki3z 2026-11-23, `safeDropYd`, SAFE_DROP_MIN to MAX, 39 the default): the drop
-- with no fall spell, what FALL_SECRET_HEALTH's 39 yd was; in combat the same (no stricter combat limit since 2026-11-23).
N.SAFE_DROP_MIN, N.SAFE_DROP_MAX = 14, 60
function N.SafeDropSetting()
  local st = ns.settings and ns.settings.gps
  local v = st and tonumber(st.safeDropYd) or (ns.DEFAULTS and ns.DEFAULTS.gps and ns.DEFAULTS.gps.safeDropYd) or 39
  return math.max(N.SAFE_DROP_MIN, math.min(N.SAFE_DROP_MAX, v))
end
function N.PlainSafeDrop()
  if UnitIsGhost and UnitIsGhost("player") then return math.huge end
  local h = UnitHealth and UnitHealth("player")
  local m = UnitHealthMax and UnitHealthMax("player")
  local set = N.SafeDropSetting()
  if not h or not m or (ns.IsSecret and (ns.IsSecret(h) or ns.IsSecret(m))) or m <= 0 then return set end
  -- (health known: the setting at FALL_SECRET_HEALTH, scaled with the health; at 39 the old FALL_PER_YD formula)
  local share = math.max(0, h / m - N.FALL_KEEP) / (N.FALL_SECRET_HEALTH - N.FALL_KEEP)
  return N.FALL_FREE + (set - N.FALL_FREE) * share
end

do -- the bags or spells changed: water's speed looked at again (N.WaterChanged)
  local ok, f = pcall(CreateFrame, "Frame")
  if ok and f then
    for _, e in ipairs({ "BAG_UPDATE", "BAG_UPDATE_DELAYED", "SPELLS_CHANGED", "LEARNED_SPELL_IN_TAB" }) do
      pcall(f.RegisterEvent, f, e)
    end
    f:SetScript("OnEvent", function() N.WaterChanged() end)
  end
end

do -- a service's window opening (see N.SERVICES)
  local ok, f = pcall(CreateFrame, "Frame")
  if ok and f then
    for e in pairs(N.SERVICES) do pcall(f.RegisterEvent, f, e) end
    f:SetScript("OnEvent", function(_, e)
      local px, py, cont = Geo.PlayerWorld()
      if N.OnService(e, px, py, cont) and ns.GPS and ns.GPS.Redraw then ns.GPS.Redraw() end
    end)
    if ns.TimeScript then ns.TimeScript(f, "OnEvent", "events (routes)") end
  end
end
