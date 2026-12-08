-- Public API for companion addons (AzerothGPS-StreetView and others): read the map's
-- geometry and draw on the map. Display only, like the rest of AzerothGPS. See docs/api.md.
-- World coordinates are yards on a continent: x points north, y points west (UnitPosition's
-- order). Everything here is safe to call before the map exists; it returns nil then.
local _, ns = ...

local API = { version = 28 } -- (28, 1.4.10: RouteStatus, ClearRoute, ShowOnlyQuests / ReleaseFilter, RouteToStops'
-- owner, yards and rate limit; 27, 1.4.4: NewMap, a map of its own in another addon's window, NewMap.lua; 26 the
-- route leash, RouteApi.lua; 25 the stops' RouteToStops)
_G.AzerothGPS = API
-- (API 24) The same table as AzerothGPS.API too, as Shortest Path Forever's is ShortestPathForever.API: a companion made
-- for that one reads ours by changing one name. The route's read calls (Journey, Route...) are RouteApi.lua's.
API.API = API
ns.API = API

local function GPS() return ns.GPS end

-- The player: x, y, continent, z (nil in instances or when the game hides it).
-- (always the game's own: the dev tools' simulated player, Geo.override, isn't passed on, so a companion that records
-- where the player goes never counts a simulated drive)
function API.PlayerWorld() return ns.Geo.RealPlayerWorld() end
-- Facing in radians, counter-clockwise from north (0 when unavailable).
function API.Facing() return ns.Geo.RealFacing() end -- (the game's own, as PlayerWorld)

-- The level the player is on (API 16, for AzerothGPS-StreetView's Undercity views): an underground
-- city's own level (Undercity: 10001) when the game reports its map, a dungeon's inside one, else the
-- continent. From where the game says the player is, like PlayerWorld.
function API.PlayerLevel()
  local _, _, cont = ns.Geo.RealPlayerWorld()
  if not cont then return nil end
  return ns.Nav and ns.Nav.PlayerLevel and ns.Nav.PlayerLevel(cont) or cont
end

-- The underground city level whose art the map is showing (API 16), or nil: the player seeing
-- Undercity's map gets 10001 here while CursorWorld still speaks in its world coordinates.
function API.ShownLevel()
  local g = GPS()
  local lvl = g and g.shownLevel
  local l = lvl and ns.CityLevels and ns.CityLevels[lvl]
  if l and not l.instance then return lvl end
  return nil
end
-- The continent an underground city level (a pseudo-continent) is drawn on; others unchanged.
function API.BaseContinent(cont) return ns.Geo.Base(cont) end
-- (x, y) on continent `from` in continent `to`'s coordinates, by where both sit on the world map
-- (to draw a spot on one continent over the other's on the world map); nil when either has none.
-- (Version 7: a map shown as an inset on the world map, Zephras Isle, lands on its inset.)
function API.ToContinent(from, x, y, to) return ns.Geo.ToContinent(from, x, y, to) end
-- (Version 8) The whole map view, to put back later (a game on the map ending): following the
-- player, or the map browsed (a continent's, the world's, a zone's, a dungeon's and its floor)
-- with its zoom and middle, or the terrain view looked around. An opaque table.
function API.SaveView()
  local G = GPS()
  if not G then return nil end
  return G.SaveView() or { follow = true }
end
-- Put back a view from SaveView; nil, following, or one no longer valid: following the player.
function API.RestoreView(state)
  local G = GPS()
  if not G then return end
  if type(state) ~= "table" or state.follow or not state.x then return G.Follow() end
  G.ApplyView(state)
end
-- The smallest zone on continent `cont` containing (x, y): uiMapID, name, u (east), v (south).
-- (not `GPS() and GPS().f()`: `and` keeps only a call's first value)
function API.LocateWorld(cont, x, y)
  if GPS() then return GPS().LocateWorld(cont, x, y) end
end
-- uiMap point (u east, v south, 0-1) -> world x, y and the map's continent.
function API.MapToWorld(mapID, u, v)
  local m = ns.Maps and ns.Maps[mapID]
  local b = m and m.bounds
  if not b then return nil end
  return b[3] - v * (b[3] - b[1]), b[4] - u * (b[4] - b[2]), m.continent
end

-- The shipped road network of `cont` (read only!): { n = { x1, y1, ... }, e = { { a, b, len,
-- source, x, y, x, y, ... }, ... } }. Data/Roads.lua has the details.
function API.Roads(cont) return ns.Roads and ns.Roads[cont] end
-- The nearest point on the road network routing uses: x, y, distance (yards), edge index.
function API.NearestRoad(cont, x, y)
  local R = ns.Router
  -- (the continent's roads not built yet, after a /reload: built in the background, nil meanwhile,
  -- rather than all at once in this frame)
  if R and R.WARM and not R.SYNC_WALKS and R.GraphReady and (not R.GraphReady(cont) or (R.Warming and R.Warming())) then
    R.WarmUp(cont, x, y)
    return nil
  end
  local n = R and R.Nearest and R.Nearest(cont, x, y)
  if not n then return nil end
  return n.px, n.py, n.dist, n.edge
end
-- That edge's points (read only!), as in API.Roads: e[5], e[6] is its first point.
function API.RoadEdge(cont, edge)
  local R = ns.Router
  local edges = R and R.Edges and R.Edges(cont)
  return edges and edges[edge]
end

-- The map window (AzerothGPSFrame), its clipped map area, and a frame above the map for
-- buttons (anchor to it; it isn't clipped).
function API.MapFrame() return _G.AzerothGPSFrame end
function API.MapCanvas() return GPS() and GPS().Canvas() end
function API.MapButtonParent() return GPS() and GPS().TopLayer() end
-- One of the map's own buttons, to place yours around it: "recenter" (Back to your
-- position: shown only while the map is panned away from you) or "import" (always shown); or (API 13) "toppanel",
-- the directions panel at the map's top (shown while there's a route): hook its OnShow, OnHide and OnSizeChanged to
-- put a panel of yours under it; or (API 14) "logo", the window frame's logo plate (hidden with the frame when it's off; nil where the client has no window
-- frame template), over every
-- part of the frame: the frame's border is at frame level 500, the plate above it.
function API.MapButton(name)
  local b = GPS() and GPS().mapButtons
  return b and b[name] or nil
end
-- (1.4.2) A button of yours in the map menu, on its row going right after Import and Share (or at the end of its
-- column with the player's option, Options > Keys and buttons): made on API.MapButtonParent(), any size near 28; the map
-- places it, shows it with the menu's buttons and lets the controller press it. `label`, `tip`: its name and line for
-- the controller's tooltip (its own OnEnter shows as ever). Returns true once it's in.
function API.MapMenuButton(button, label, tip)
  local g = GPS()
  if not (g and g.AddCompanionButton and button) then return false end
  return g.AddCompanionButton(button, label, tip) ~= nil
end
-- (1.4.2) Your map menu button shown with the menu's buttons (`shown` true, as it starts) or not at all: the map shows and
-- hides the buttons it places, so hide yours through this, not with :Hide().
function API.MapMenuButtonShown(button, shown)
  local g = GPS()
  return (g and g.SetCompanionShown and g.SetCompanionShown(button, shown)) or false
end
function API.MapShown() return GPS() and GPS().IsVisible() or false end
-- The last drawn view: center x, y, continent, rotation (radians), scale (UI units per
-- yard), half the map's width (UI units).
function API.View()
  if not GPS() then return nil end
  return GPS().ViewState()
end
-- The world point under the mouse pointer: x, y, continent (on a dungeon's map: its level,
-- and z, the height there on the floor shown); nil unless it's over the map.
function API.CursorWorld()
  if GPS() then return GPS().CursorWorld() end
end

-- The dungeon or raid whose map is in view (browsed from its entrance's icon, or the one the
-- player is in: the game hides their position there): level (20000 + its MapID, the
-- "continent" its coordinates are in), MapID, name, the floor shown (0: all of them, else
-- counted from the top; the map's "+" / "-" buttons), how many floors. nil when none is.
function API.Instance()
  local G = GPS()
  if not (G and G.ViewInstance) then return nil end
  local lvl, floor = G.ViewInstance()
  local info = lvl and ns.Instances and ns.Instances[lvl]
  if not info then return nil end
  return lvl, info.map, info.name, floor or 0, #G.InstanceFloors(lvl)
end
-- A dungeon's floors, lowest first: { { lowest height, highest }, ... } (world z).
function API.InstanceFloors(level)
  local G = GPS()
  return G and G.InstanceFloors and G.InstanceFloors(level) or {}
end
-- A world point's offset from the map's center in UI units (+x right, +y up), as drawn now.
function API.WorldToMap(x, y)
  if not GPS() then return nil end
  local cx, cy, _, rot, s = GPS().ViewState()
  local dx, dy = ns.Geo.ScreenOffset(cx, cy, x, y)
  return ns.Geo.Rotate(dx * s, dy * s, rot)
end

-- Draw on the map: fn(ctx) runs on every redraw (in a pcall). ctx.cont is the continent in
-- view; ctx.Line(x1, y1, x2, y2, { r, g, b }, width, alpha, dotted) and
-- ctx.Dot(x, y, { r, g, b }, size, alpha) take world yards; ctx.ToScreen(x, y) gives UI units
-- from the center; ctx.zoom is yards from center to edge. fn = nil removes it.
-- (Version 10) ctx.Icon(x, y, texture, size, alpha): an icon there (a file id, a path, or
-- "atlas:<name>"), `size` UI units across.
-- (Version 21) ctx.level: the level the map shows, an underground city's own (Undercity: 10001)
-- on its map, else ctx.cont.
function API.SetOverlay(name, fn)
  if not GPS() then return end
  GPS().overlays[name] = fn
  GPS().Redraw()
end
-- Show the road network (in color { r, g, b }) while `owner` wants it; on = false stops.
function API.ShowRoads(owner, on, color)
  if not GPS() then return end
  GPS().roadOwners[owner] = on and (color or { 0.25, 0.6, 1 }) or nil
  GPS().Redraw()
end
-- Hold the map for a while (a game on it): while any owner holds it, the route (still followed,
-- and the arrow window unchanged), the stops' pins, the crosshair with Confirm Route and the top
-- panel aren't shown, and a double-click on the map (or on one of its icons) calls
-- onDoubleClick(x, y, continent) instead of making a stop. on = false lets go.
-- (Version 9) `opts.style`: the map drawn in that style while held, whatever the player's own setting
-- (not changed; back on release): "minimap" (the terrain view), "zone" (the world map's art, every area
-- shown), "unrevealed" (the world map's art with no area shown: the same for every character), or
-- "nospoiler". The style buttons and /agps style don't change it meanwhile. Holding again updates it. Never
-- "seamless" (the player's default style, issue #75): held, the map draws as it always did, no seamless zoom.
function API.HoldMap(owner, on, onDoubleClick, opts)
  local G = GPS()
  if not G then return end
  local style = type(opts) == "table" and G.HOLD_STYLES[opts.style] and opts.style or nil
  G.SetHolder(owner, on and { click = onDoubleClick, style = style } or nil)
end
-- Look at a spot: the map centered on (x, y) of `cont`, north up, `zoom` yards from the middle
-- to the edge. "Back to your position" (or API.Follow) returns to the player.
function API.LookAt(cont, x, y, zoom)
  if GPS() then GPS().LookAt(cont, x, y, zoom) end
end
-- The world map (both continents), as right-clicking out to the top level.
function API.ShowWorld()
  if GPS() then GPS().ShowWorld() end
end
-- (Version 11) A popup window in AzerothGPS's style: the map window's frame without the logo (the
-- game's metal border, title bar and close button, a dark inside, the title centered), movable, closed
-- by Escape. Hidden; its content goes from f.top (negative) down; f:SetWindowTitle(text).
function API.Window(name, width, height, title, strata)
  return ns.Window(name, width, height, title, strata, { noLogo = true }) -- (another addon's window: no AzerothGPS logo)
end
-- (Version 20) A window of another addon's own making (not API.Window), lifted over the map opened out of the minimap
-- square while it shows, as AzerothGPS's own popups are (asked 2026-11-15: "Streetview windows should show on top of
-- AzerothGPS pop out window in minimap mode"); `strata` its own (default: its strata now).
function API.RegisterPopup(frame, strata)
  if frame then ns.RegisterPopup(frame, strata) end
end
-- (Version 12) Shift-click on a boss icon in a dungeon's map: fn(info) is offered it first, info =
-- { kind = "boss", name, x, y, z, cont } (cont: the dungeon's level, 20000 + its MapID); fn returns true when
-- it used the click. `hint` (a string, or hint(info) giving one or nil) says what the click does, e.g.
-- "its street view": the boss's tooltip shows "Shift-click: <hint>", and inside the dungeon the map's top
-- line "Shift-click a boss: <hint>" (info has no x, y there). fn = nil removes it.
-- (Version 20, issue #383) NPCs too: a Shift-click on an inside map's NPC, an NPC's row in Search Places or a pin made
-- from one is offered as info = { kind = "npc", id (Data/Npcs.lua's creature id), name, title, x, y, z, cont (the
-- continent), floor (the level when not the continent: Undercity's 10001) }. Check info.kind. Not used: AzerothGPS's own
-- Shift-click (a pin shared in chat). hint(info) nil for an NPC: no "Shift-click: ..." line in its tooltip.
function API.OnIconShiftClick(owner, fn, hint)
  local G = GPS()
  if not G then return end
  G.iconClicks[owner] = fn and { click = fn, hint = hint } or nil
  G.Redraw()
end
-- Back to following the player.
function API.Follow()
  if GPS() then GPS().Follow() end
end
-- Show the map window (when the player has it hidden).
function API.ShowMap()
  if not (ns.settings and ns.settings.gps) then return end
  ns.settings.gps.shown = true
  if ns.Options and ns.Options.Apply then ns.Options.Apply() elseif GPS() then GPS().ApplySettings() end
end

-- The left inset (pixels from the map's left edge) the top panel starts at now: past the window
-- frame's portrait when the frame is on, else 4. A panel of your own there can line up with it.
function API.TopPanelInset()
  local G = GPS()
  return G and G.topInset or 4
end
-- fn(inset) is called when that inset changes (the window frame turned on or off); fn = nil stops.
function API.OnLayout(owner, fn)
  local G = GPS()
  if G then G.layoutHooks[owner] = fn end
end

-- Redraw the map soon (after changing what an overlay draws): at its next redraw the rate allows, its kept tiles and
-- icons as they are (G.RedrawOverlays; issue #1048: a full redraw each time, asked every few yards walked, was most of a
-- walk's map work).
function API.Redraw()
  local G = GPS()
  if G then (G.RedrawOverlays or G.Redraw)() end
end

-- (API 22's ShowRecorder, Recording and RecordedWalks went in 1.3.14, with the recorder: no longer in this table.)

-- The same route asked for again (1.4.9.1): another addon calling RouteTo or RouteToStops over and over with the stops
-- it set last time (each frame, on a timer, on every event it gets) worked the whole route out again each time, the
-- map redrawn with it: some 85 ms of work a second at 4 calls a second, ten times a route being followed, and the
-- route never settled (Shortest Path Forever's lag: an addon asking it for routes again and again). Kept: the call's
-- signature and the stops it made (Nav's own tables). Asked again while those are still the route's stops, all of them
-- and no others (in any order: the fastest order may have moved them since), the answer it got, nothing worked out
-- again. Any change to the stops (the player's own, a stop reached, the route cleared, another's) asks afresh.
local lastAsk -- { sig, stops = { [stop] = true }, count, n, ... the answer }
local function AskedBefore(sig)
  local N = ns.Nav
  local a = lastAsk
  if not (a and a.sig == sig and N and N.stops and #N.stops == a.count and a.count > 0) then return nil end
  for _, d in ipairs(N.stops) do
    if not a.stops[d] then return nil end
  end
  return a
end
local function Asked(sig, ...)
  local N = ns.Nav
  local made = {}
  for _, d in ipairs(N and N.stops or {}) do made[d] = true end
  lastAsk = { sig = sig, stops = made, count = #(N and N.stops or {}), n = select("#", ...), ... }
end
local function Num(v) return v == nil and "-" or string.format("%.2f", v) end
-- (API 23, for a companion reviewing routes: the live route set to a place, and to a recorded walk being checked)
-- RouteTo(level, x, y, z, name): the route replaced by one stop there (`level` as PlayerLevel's, `z` its height, for its
-- floor, or nil), as a stop the player made on the map; the route is worked out from wherever the player is. True when
-- set; false (and true while a zone too high is asked about first) when not. Nothing moves the character.
function API.RouteTo(level, x, y, z, name)
  level, x, y = tonumber(level), tonumber(x), tonumber(y)
  if not (level and x and y and ns.Nav and ns.Nav.SetStops) then return false end
  local sig = "to|" .. level .. "|" .. Num(x) .. "|" .. Num(y) .. "|" .. Num(tonumber(z)) .. "|" .. tostring(name)
  if AskedBefore(sig) then return true, nil end
  -- (another addon's route, not the player's own: a leveling guide's route waits behind it, Nav's N.ByCode, item 206)
  local ok, asking = ns.Nav.ByCode(ns.Nav.SetStops,
    { { x = x, y = y, cont = level, z = tonumber(z), name = name, icon = 1 } })
  if ok then Asked(sig, true) end
  if ok and GPS() then GPS().Redraw() end
  return ok and true or false, asking and true or nil
end
-- PreviewWalk(times, done): routes take the player's recorded walks with those times (their `time`s in the saved roads) as the
-- way, far ahead of any other road, as they will once the walk replaces the route there in the data; the roads built
-- again and the route worked out again at once. PreviewWalk(nil) ends it. Never saved (a /reload ends it too). True
-- and how many walks (on the oldest one's level) are previewed; false, "none" when none of those times is a recorded
-- walk. done(share, along, total), when given: once the route from the walks' start to their end is worked out with
-- the preview on, `share` the part of it along them (0 to 1; nil: no way there), `along` and `total` its yards; never
-- called once the preview was changed or ended. Previewing() is whether one is on.
function API.PreviewWalk(times, done)
  local R = ns.Router
  if not (R and R.SetPreview) then return false, "none" end
  if times == nil then return R.SetPreview(nil) end
  local want = {}
  for _, t in ipairs(type(times) == "table" and times or { times }) do
    if tonumber(t) then want[tonumber(t)] = true end
  end
  local walks = {}
  for _, t in ipairs(ns.db and type(ns.db.tracks) == "table" and ns.db.tracks or {}) do
    if type(t) == "table" and t.recorded and (t.op == nil or t.op == "add") and want[tonumber(t.time) or false] then
      walks[#walks + 1] = t
    end
  end
  if not walks[1] then return false, "none" end
  return R.SetPreview(walks, type(done) == "function" and done or nil)
end
function API.Previewing()
  return (ns.Router and ns.Router.preview ~= nil) and true or false
end

-- ==== (API 25, 1.4.4) A route from a list of stops, and the quest log's stops: RouteToStops, QuestStopsFor ====
-- (asked 2026-11-29 by a companion's developer who marks quests and routes them, approved by Kooki3z; their addon
-- reached into Nav.SetStops, Layers.QuestStops and GPS.QuestRoute, which change with every update.) Nothing about how
-- routes are planned is new here: RouteToStops sets the stops as the Quest Route button does (Nav.SetStops, the fastest
-- order), with the button's checks (combat, the dungeon route, the questions it asks, the most stops), and QuestStopsFor
-- finds the stops the button would (Layers.QuestStops), for the quests asked. Every answer is a new table; the caller's
-- tables are read and never kept. Neither raises an error: false and a reason code instead (docs/api.md lists them).
-- Never moves the character, never anything protected. A stop: { continent, x, y, z, name, quest, turnin } in world
-- coordinates (as PlayerWorld: x north, y west, yards; `continent` the level, as PlayerLevel), or { map, x, y, ... }
-- with x east and y south from 0 to 1 on uiMap `map` (as LocateWorld / MapToWorld).
API.STOP_NAME_MAX = 100 -- a stop's name, in bytes, at most (longer is cut, at a whole character)
API.QUEST_MATCH_YD = 10 -- a quest's stop given this near where Layers.QuestStops finds it: that one (its area, its NPC)
local STOPS_WORLD_MAX = 100000 -- (world coordinates beyond any map: not a place)
local StopsL = ns.L or setmetatable({}, { __index = function(_, k) return k end }) -- (the game's language: Locales.lua)

local function StopsFinite(v)
  return type(v) == "number" and v == v and v > -math.huge and v < math.huge
end
local function StopsQuestID(v)
  return StopsFinite(v) and v > 0 and v % 1 == 0 and v < 2147483648
end
-- A name as plain text: the game's color codes, links (their text kept), textures and escapes out, on one line,
-- trimmed and cut to STOP_NAME_MAX bytes. nil when nothing is left.
local function StopsPlain(s)
  if type(s) ~= "string" then return nil end
  s = s:gsub("|c%x%x%x%x%x%x%x%x", ""):gsub("|r", ""):gsub("|H.-|h(.-)|h", "%1"):gsub("|T.-|t", "")
    :gsub("|A.-|a", ""):gsub("|n", " "):gsub("|", ""):gsub("%c", " "):gsub("%s+", " ")
  s = s:gsub("^ ", ""):gsub(" $", "")
  if #s > API.STOP_NAME_MAX then
    s = s:sub(1, API.STOP_NAME_MAX)
    -- (not halfway through a character: a lead byte at the end without all its bytes dropped)
    local lead = s:find("[\192-\255][\128-\191]*$")
    if lead then
      local b, need = s:byte(lead), 1
      if b >= 240 then need = 4 elseif b >= 224 then need = 3 elseif b >= 192 then need = 2 end
      if #s - lead + 1 < need then s = s:sub(1, lead - 1) end
    end
    s = s:gsub(" $", "")
  end
  return s ~= "" and s or nil
end
-- Whether `level` is one routes know: a continent of a zone map, an underground city's level, a dungeon's.
local stopsLevels
local function StopsKnownLevel(level)
  if not (StopsFinite(level) and level % 1 == 0) then return false end
  if (ns.CityLevels and ns.CityLevels[level]) or (ns.Instances and ns.Instances[level]) then return true end
  if not stopsLevels then
    local known = {}
    for _, m in pairs(ns.Maps or {}) do
      if type(m) == "table" and m.bounds and StopsFinite(m.continent) and m.continent >= 0 then known[m.continent] = true end
    end
    if next(known) then stopsLevels = known else return false end -- (the maps not loaded yet: looked at again)
  end
  return stopsLevels[level] == true
end
-- A caller's stop read into a new one of Nav's ({ x, y, cont, z, name, quest, turnin, questRoute }), or nil and the
-- field that's wrong.
local function StopsRead(s)
  if type(s) ~= "table" then return nil, "stop" end
  local x, y, level, map = s.x, s.y, s.continent, s.map
  if map ~= nil then
    local m = StopsFinite(map) and ns.Maps and ns.Maps[map]
    local b = type(m) == "table" and m.bounds
    if not b then return nil, "map" end
    if not (StopsFinite(x) and x >= 0 and x <= 1) then return nil, "x" end
    if not (StopsFinite(y) and y >= 0 and y <= 1) then return nil, "y" end
    -- (as Layers.MapToWorld: an underground city's own map gives its level)
    local lc = ns.Geo.MapCont(map)
    if not StopsKnownLevel(lc) then return nil, "map" end
    if level ~= nil and level ~= lc and level ~= ns.Geo.Base(lc) then return nil, "continent" end
    x, y, level = b[3] - y * (b[3] - b[1]), b[4] - x * (b[4] - b[2]), lc
  else
    if not StopsKnownLevel(level) then return nil, "continent" end
    if not (StopsFinite(x) and math.abs(x) <= STOPS_WORLD_MAX) then return nil, "x" end
    if not (StopsFinite(y) and math.abs(y) <= STOPS_WORLD_MAX) then return nil, "y" end
  end
  if s.z ~= nil and not (StopsFinite(s.z) and math.abs(s.z) <= STOPS_WORLD_MAX) then return nil, "z" end
  if s.name ~= nil and type(s.name) ~= "string" then return nil, "name" end
  if s.quest ~= nil and not StopsQuestID(s.quest) then return nil, "quest" end
  if s.turnin ~= nil and type(s.turnin) ~= "boolean" then return nil, "turnin" end
  if s.turnin and s.quest == nil then return nil, "turnin" end
  -- (a quest's stop as Layers.QuestStops makes one, and Nav.QuestStop a quest's icon double-clicked: done by its quest)
  return { x = x, y = y, cont = level, z = s.z, name = StopsPlain(s.name), quest = s.quest,
    turnin = s.turnin or nil, questRoute = s.quest and true or nil }
end
-- Whether AzerothGPS is asking the player something now (a zone too high, a group quest...): its question box shown.
local function StopsAsking()
  local box = GPS() and GPS().askBox
  return box and box.IsShown and box:IsShown() and true or false
end

-- (API 28) Whether the stops `kept` are the route already: the same places (where they were given, before StopSnap moved
-- them onto walkable ground), names and quests, the same owner, and with `fastest` false the same order too. Set again,
-- the whole trip would be worked out again for nothing: a companion asking every frame kept AzerothGPS busy.
local function StopsKey(d)
  local from = type(d.snapFrom) == "table" and d.snapFrom
  local x, y = from and from[1] or d.x, from and from[2] or d.y
  return string.format("%s:%.0f:%.0f:%s:%s:%s", tostring(d.cont), x, y, tostring(d.name), tostring(d.quest),
    tostring(d.turnin and true or false))
end
local function StopsAlready(kept, fastest, owner)
  local N, RA = ns.Nav, ns.RouteApi
  if #kept ~= #N.stops or #kept == 0 or N.loop or N.keepOrder ~= (not fastest) then return false end
  if RA and RA.RouteOwner() ~= owner then return false end
  if not fastest then
    for i, d in ipairs(kept) do
      if StopsKey(d) ~= StopsKey(N.stops[i]) then return false end
    end
    return true
  end
  local want = {}
  for _, d in ipairs(kept) do
    local k = StopsKey(d)
    want[k] = (want[k] or 0) + 1
  end
  for _, d in ipairs(N.stops) do
    local k = StopsKey(d)
    if not want[k] or want[k] == 0 then return false end
    want[k] = want[k] - 1
  end
  return true
end
-- (API 28) A route set: true, its stops, its yards (nil while being worked out: RouteStatus / OnRouteChanged give them
-- once known) and RouteStatus().
local function StopsDone()
  local RA = ns.RouteApi
  local st = RA and RA.RouteStatus() or nil
  return true, #ns.Nav.stops, st and st.yards, st
end

local function RouteToStops(stops, opts)
  local N, G, Lay = ns.Nav, GPS(), ns.Layers
  if not (N and N.SetStops and G and G.Ask and Lay and Lay.QuestStops) then return false, "not_ready" end
  if opts ~= nil and type(opts) ~= "table" then return false, "bad_options" end
  local fastest = true
  if opts and opts.fastest ~= nil then
    if type(opts.fastest) ~= "boolean" then return false, "bad_options" end
    fastest = opts.fastest
  end
  local owner = opts and opts.owner -- (API 28: who sets it, for ClearRoute and RouteStatus' owner, and its own allowance)
  if owner ~= nil and not (ns.RouteApi and ns.RouteApi.ValidOwner(owner)) then return false, "bad_owner" end
  if type(stops) ~= "table" then return false, "bad_stops" end
  local n = #stops
  if n > (N.MAX_STOPS or 100) then return false, "too_many_stops" end
  if n == 0 and next(stops) == nil then return false, "no_stops" end
  local keys = 0
  for k in pairs(stops) do -- (a list 1 to n, nothing else: not a map of stops, nor one with holes)
    if not (type(k) == "number" and k >= 1 and k <= n and k % 1 == 0) then return false, "bad_stops" end
    keys = keys + 1
  end
  if keys ~= n then return false, "bad_stops" end
  local list, quests = {}, nil
  local sig = { "stops", tostring(fastest), tostring(owner) } -- (API 28: another owner's call is another ask)
  for i = 1, n do
    local d, field = StopsRead(stops[i])
    if not d then return false, "bad_stop", i, field end
    list[i] = d
    sig[#sig + 1] = table.concat({ d.cont, Num(d.x), Num(d.y), Num(d.z), tostring(d.name), tostring(d.quest),
      tostring(d.turnin) }, ",")
    if d.quest then
      quests = quests or {}
      quests[d.quest] = true
    end
  end
  sig = table.concat(sig, "|")
  -- (the same stops as last time, nothing changed since: the answer it got, nothing worked out again; see RouteTo)
  local before = AskedBefore(sig)
  if before then return StopsDone() end -- (API 28: its yards and status as they are now)
  -- (the Quest Route button's checks, in its order: the dungeon route first (said in chat, as it does), then combat)
  if N.DungeonLocked() then
    if N.SayLocked then N.SayLocked() end
    return false, "dungeon_locked"
  end
  if InCombatLockdown and InCombatLockdown() then return false, "in_combat" end
  if StopsAsking() then return false, "prompt_pending" end
  -- (API 28: at most RA.RATES' calls a while, per owner; the checks above cost nothing, what's below can)
  local allowed, wait = true, nil
  if ns.RouteApi then allowed, wait = ns.RouteApi.Allow("RouteToStops", owner) end
  if not allowed then return false, "rate_limited", wait end
  if quests then
    -- (a quest's stop where the button finds it: the button's own, with its area's other parts, its NPC's spot and
    -- height, so the order is the button's; elsewhere, the stop as given, still done by its quest)
    local found = Lay.QuestStops(false, false, quests)
    for i, d in ipairs(list) do
      if d.quest then
        for k, q in ipairs(found) do
          if q.quest == d.quest and (q.turnin or false) == (d.turnin or false) and ns.Geo.Base(q.cont) == ns.Geo.Base(d.cont)
              and (q.x - d.x) ^ 2 + (q.y - d.y) ^ 2 <= API.QUEST_MATCH_YD ^ 2 then
            q.name = d.name or q.name
            list[i] = q
            table.remove(found, k) -- (each found once: the same quest given twice is two stops, the second as given)
            break
          end
        end
        if not list[i].name then
          local title = StopsPlain(Lay.QuestTitle and Lay.QuestTitle(d.quest)) or string.format(StopsL["Quest %d"], d.quest)
          list[i].name = d.turnin and N.TurnInName and N.TurnInName(title) or title
        end
      end
    end
    -- (as the button: the choices of quests no longer in the log let go, and its directions' rows for group quests)
    if N.ForgetGoneQuests and Lay.LogQuests then N.ForgetGoneQuests(Lay.LogQuests()) end
    if G.GroupQuestsOf then G.groupQuests = G.GroupQuestsOf(list) end
  end
  -- The route set: less the quests the player left out (Leave Out, or a stop of it removed), as GPS.SetQuestRoute.
  local function Set()
    local kept = {}
    for _, d in ipairs(list) do
      local left = d.quest and ((not d.turnin and G.groupChoice and G.groupChoice[d.quest] == "leave")
        or (N.QuestDropped and N.QuestDropped(d)))
      if not left then
        d.apiOwner = owner -- (API 28: its owner's, kept by Nav's stops: RA.RouteOwner)
        kept[#kept + 1] = d
      end
    end
    if quests and N.SaveQuestChoices then N.SaveQuestChoices() end
    if #kept == 0 then return false, "left_out" end
    if StopsAlready(kept, fastest, owner) then return StopsDone() end -- (the route already: not worked out again)
    local ok, asking = N.ByCode(N.SetStops, kept, fastest, nil, (not fastest) or nil) -- (another addon's: item 206)
    if not ok then return false, asking and "asking" or "refused" end
    if quests then
      N.questRouteStale = nil
      if N.CheckQuestsDone and Lay.LogQuests then N.CheckQuestsDone(Lay.LogQuests(), true) end
    end
    if G.RouteChanged then G.RouteChanged() end
    Asked(sig, true, #N.stops)
    return StopsDone()
  end
  -- (a group or red quest not decided yet: asked first, one after another, as the button asks; the route on the answers)
  local ask = quests and G.GroupQuestsToAsk and G.GroupQuestsToAsk(list) or {}
  if not ask[1] then return Set() end
  local function Next(i)
    local q = ask[i]
    if not q then return Set() end
    G.Ask("AzerothGPSGroupQuest", G.GroupQuestText(q), StopsL["Keep"], StopsL["Leave Out"],
      function() G.groupChoice[q.id] = "keep" Next(i + 1) end,
      function() G.groupChoice[q.id] = "leave" Next(i + 1) end)
  end
  Next(1)
  return false, "asking"
end
-- RouteToStops(stops, opts): the route replaced by `stops` (1 to Nav.MAX_STOPS), in the fastest order (opts.fastest,
-- true unless false: false keeps them in the order given); opts.owner (API 28) the caller's name. True, how many stops
-- the route has, its yards (nil until worked out) and RouteStatus(); false, a reason code (and for "bad_stop" the stop's
-- index and the field, for "rate_limited" the seconds to wait). In a pcall: never an error.
local function StopsAnswer(ok, ...)
  if not ok then return false, "error" end
  return ...
end
function API.RouteToStops(stops, opts) return StopsAnswer(pcall(RouteToStops, stops, opts)) end

local function QuestStopsFor(ids, owner)
  local Lay = ns.Layers
  if not (Lay and Lay.QuestStops and Lay.LogQuests and C_QuestLog) then return false, "not_ready" end
  if owner ~= nil and not (ns.RouteApi and ns.RouteApi.ValidOwner(owner)) then return false, "bad_owner" end
  if StopsQuestID(ids) then ids = { ids } end
  if type(ids) ~= "table" then return false, "bad_quests" end
  local n = #ids
  if n > ((ns.Nav and ns.Nav.MAX_STOPS) or 100) then return false, "too_many_quests" end
  if n == 0 and next(ids) == nil then return false, "no_quests" end
  local keys = 0
  for k in pairs(ids) do
    if not (type(k) == "number" and k >= 1 and k <= n and k % 1 == 0) then return false, "bad_quests" end
    keys = keys + 1
  end
  if keys ~= n then return false, "bad_quests" end
  local order, want = {}, {}
  for i = 1, n do
    local id = ids[i]
    if not StopsQuestID(id) then return false, "bad_quest", i end
    if not want[id] then
      want[id] = true
      order[#order + 1] = id
    end
  end
  if InCombatLockdown and InCombatLockdown() then return false, "in_combat" end -- (the game hides quest places then)
  local allowed, wait = true, nil -- (API 28: per owner, RA.RATES)
  if ns.RouteApi then allowed, wait = ns.RouteApi.Allow("QuestStopsFor", owner) end
  if not allowed then return false, "rate_limited", wait end
  local found = Lay.QuestStops(false, false, want)
  local byQuest = {}
  for _, d in ipairs(found) do byQuest[d.quest] = byQuest[d.quest] or d end
  local inLog = {}
  for _, id in ipairs(Lay.LogQuests()) do inLog[id] = true end
  local out = {}
  local info = { located = 0, todo = 0, turnin = 0, missing = 0, notInLog = {}, noLocation = {} }
  for _, id in ipairs(order) do
    local d = byQuest[id]
    if d then
      out[#out + 1] = { continent = d.cont, x = d.x, y = d.y, z = StopsFinite(d.z) and d.z or nil,
        name = StopsPlain(d.name), quest = id, turnin = d.turnin and true or nil }
      info.located = info.located + 1
      if d.turnin then info.turnin = info.turnin + 1 else info.todo = info.todo + 1 end
    else
      local missing = inLog[id] and info.noLocation or info.notInLog
      missing[#missing + 1] = id
      info.missing = info.missing + 1
    end
  end
  return out, info
end
-- QuestStopsFor(questIDs): the stops the Quest Route button would make for those quests (a list, or one questID), in
-- the order asked, each { continent, x, y, z, name, quest, turnin } (RouteToStops' shape, new tables), and
-- { located, todo, turnin, missing, notInLog = { questID, ... }, noLocation = { questID, ... } }; false and a reason
-- code (and for "bad_quest" its index). The button's own filters (this zone only, tracked only, turn-ins only...) and
-- the quests the player left out aren't applied here: RouteToStops leaves those out.
function API.QuestStopsFor(ids, owner) return StopsAnswer(pcall(QuestStopsFor, ids, owner)) end
-- ==== (end of API 25's RouteToStops / QuestStopsFor) ====

-- ==== (API 28, 1.4.10) The map's quests filtered by an addon: ShowOnlyQuests, ReleaseFilter, QuestFilter ====
-- (asked by a quest companion's developer, approved by Kooki3z: their own "only these quests" on the map.) Only what the
-- map draws: the quest icons, the quest areas and their tooltips (Layers' Lay.QuestShown), on the GPS map, as the
-- minimap and in the world map's mode alike. Never the player's settings (nothing saved: a /reload ends it), never the
-- route, the Quest Route button or the quests counted for the directions. The player's own settings still win: quest
-- icons or areas they turned off stay off. Several owners: a quest shows when any owner's list has it.
API.QUEST_FILTER_MAX = 200 -- questIDs in one owner's list, at most
API.QUEST_FILTER_OWNERS_MAX = 20 -- owners with a filter at once, at most
local function ShowOnlyQuests(owner, ids)
  local RA, Lay = ns.RouteApi, ns.Layers
  if not (RA and Lay and Lay.SetQuestFilter) then return nil, "not_ready" end
  if not RA.ValidOwner(owner) then return nil, "bad_owner" end
  if StopsQuestID(ids) then ids = { ids } end
  if type(ids) ~= "table" then return nil, "bad_quests" end
  local n = #ids
  if n > API.QUEST_FILTER_MAX then return nil, "too_many_quests" end
  local keys = 0
  for k in pairs(ids) do
    if not (type(k) == "number" and k >= 1 and k <= n and k % 1 == 0) then return nil, "bad_quests" end
    keys = keys + 1
  end
  if keys ~= n then return nil, "bad_quests" end
  local set, count = {}, 0
  for i = 1, n do
    local id = ids[i]
    if not StopsQuestID(id) then return nil, "bad_quest", i end
    if not set[id] then
      set[id] = true
      count = count + 1
    end
  end
  if not Lay.questFilters[owner] then
    local owners = 0
    for _ in pairs(Lay.questFilters) do owners = owners + 1 end
    if owners >= API.QUEST_FILTER_OWNERS_MAX then return nil, "too_many_owners" end
  end
  Lay.SetQuestFilter(owner, set)
  return true, count
end
-- ShowOnlyQuests(owner, questIDs): the map shows only those quests' icons and areas (a list, or one questID; an empty
-- list: none), while `owner`'s filter is on. True and how many quests; nil and a reason code.
local function FilterAnswer(ok, ...)
  if ok then return ... end
  return nil, "error"
end
function API.ShowOnlyQuests(owner, ids) return FilterAnswer(pcall(ShowOnlyQuests, owner, ids)) end
-- ReleaseFilter(owner): `owner`'s filter gone (the map as the player's settings and the other owners' filters say).
-- True, and whether it had one; nil and "bad_owner".
function API.ReleaseFilter(owner)
  local RA, Lay = ns.RouteApi, ns.Layers
  if not (RA and Lay and Lay.SetQuestFilter) then return nil, "not_ready" end
  if not RA.ValidOwner(owner) then return nil, "bad_owner" end
  local had = Lay.questFilters[owner] ~= nil
  if had then Lay.SetQuestFilter(owner, nil) end
  return true, had
end
-- QuestFilter(): the filter on now, { quests = { questID, ... } (every owner's, sorted), owners = { owner, ... } }, a new
-- table; nil when none is.
function API.QuestFilter()
  local Lay = ns.Layers
  if not (Lay and Lay.questFilters and next(Lay.questFilters)) then return nil end
  local out, all = { quests = {}, owners = {} }, {}
  for owner, set in pairs(Lay.questFilters) do
    out.owners[#out.owners + 1] = owner
    for id in pairs(set) do all[id] = true end
  end
  for id in pairs(all) do out.quests[#out.quests + 1] = id end
  table.sort(out.quests)
  table.sort(out.owners)
  return out
end
-- ==== (end of API 28's quest filter) ====

-- (API 27, 1.4.4, issue #1026) NewMap(parent, opts): a map of its own in another addon's frame, the seamless style's
-- stitched art alone with its own view and clicks, never AzerothGPS's own map, the route or the directions (NewMap.lua;
-- docs/api.md). m, or nil and why ("in_use": one at a time). In a pcall: never an error.
function API.NewMap(parent, opts)
  local NM = ns.NewMap
  if not (NM and NM.New) then return nil, "not_ready" end
  local ok, m, why = pcall(NM.New, parent, opts)
  if not ok then return nil, "error" end
  return m, why
end

-- ==== (API 27, 1.4.4) Choices(parent, opts): a choice menu in a companion's own window ====
-- Buttons in the map window's look, picked with the mouse or a controller (the D-pad, A, B: Choices.lua; docs/api.md).
-- menu, or nil and why ("bad_parent", "bad_options", "not_ready", "error"). In a pcall: never an error.
function API.Choices(parent, opts)
  local C = ns.Choices
  if not (C and C.New) then return nil, "not_ready" end
  local ok, m, why = pcall(C.New, parent, opts)
  if not ok then return nil, "error" end
  return m, why
end
-- (API 27) PadButton(button, label, tip): a button of yours on the map (on API.MapButtonParent(), placed by you, not a
-- map menu button) reached by the controller in the map menu with our own buttons, where A clicks it; label nil lets it
-- go. True, or false and why ("bad_button", "secure", "not_ready"). Pad.lua's Pad.RegisterButton.
function API.PadButton(button, label, tip)
  local P = ns.Pad
  if not (P and P.RegisterButton) then return false, "not_ready" end
  local ok, done, why = pcall(P.RegisterButton, button, label, tip)
  if not ok then return false, "error" end
  return done, why
end
-- ==== (end of API 27's Choices) ====

-- (API 13, asked 2026-10-05 for a companion) A page of your own in AzerothGPS's options window, after the built-in
-- pages, under a section named after your addon (`owner` less "AzerothGPS": "AzerothGPS_Example" -> "Example"); add
-- several (titles "General", "History"...) and they're listed under it in that order. build(ui) runs once when the
-- window is built, or at once if it's built already; the same `owner` and `title` again replaces that page. In pcall: an error stays in your page. `ui`: header(text, note), note(text), check(label, tip, get,
-- set), slider(label, min, max, step, fmt, get, set, enabled) (fmt a format or a function(v) giving the text),
-- button(label, width, onClick), choice(label, { { value, text, tip }, ... }, get, set, enabled) (radio buttons),
-- text(getText) (re-read on every refresh), place(frame, height, indent), page (the page's frame). get() and enabled()
-- are read again whenever the window refreshes. True when added.
function API.AddOptionsPage(owner, title, build)
  return ns.Options and ns.Options.AddPage and ns.Options.AddPage(owner, title, build) or false
end
-- Read every page's get() and enabled() again (your own state changed).
function API.RefreshOptions()
  if ns.Options and ns.Options.Refresh then ns.Options.Refresh() end
end
-- Open the options window at the page titled `title`: `owner`'s page when given (yours: "General" is AzerothGPS's own
-- otherwise), or a built-in one. False when there's no such page.
function API.ShowOptions(title, owner)
  return ns.Options and ns.Options.ShowPage and ns.Options.ShowPage(title, owner) or false
end
-- Things of yours a crash would lose, waiting for the game to save: `count` (0 clears it) and `text`, your line for
-- the map's Save Now button's tooltip ("Example: 6.2 mi of paths"). The button shows while anyone has some.
function API.SetUnsaved(owner, count, text)
  ns.SetUnsavedOwner(owner, count, text)
end
-- Save now, as clicking Save Now: a /reload, never in combat. False when it can't (in combat).
function API.SaveNow() return ns.SaveNow() end

-- (API 14, asked 2026-10-05 for a companion) Looks for the map: each owner sets its own (nil takes it away);
-- the look set last shows, AzerothGPS's own without any. Only how things look, never what the map does.
-- The player's arrow: { texture (path or file id, pointing up), width, height (UI units), coords = { l, r, t, b },
-- color = { r, g, b } }.
function API.SetPlayerArrow(owner, look)
  if GPS() then GPS().SetArrowLook(owner, look) end
end
-- The route: { color = { r, g, b }, rainbow, width (times the usual, 0.5 to 3), glow, dotted }.
function API.SetRouteLook(owner, look)
  if GPS() then GPS().SetRouteLook(owner, look) end
end
-- The window frame: { border = { r, g, b } (a tint over its metal), title = { r, g, b } (the title bar), text = { r,
-- g, b } (the title) }.
function API.SetFrameLook(owner, look)
  if GPS() then GPS().SetFrameLook(owner, look) end
end
-- (API 17) Your own window: the frame look's button colors on its panel and close buttons, now and at every change
-- and each time it's shown. Kept weakly: a window you let go isn't held.
function API.RegisterLookFrame(frame)
  return GPS() and GPS().RegisterLookFrame(frame) or false
end
-- (API 17) The frame look shown: { border, title, text, buttons, close } (each { r, g, b } or nil), a copy; nil: none.
function API.FrameLook()
  return GPS() and GPS().FrameLook() or nil
end
-- (API 19, 2026-11-04) A charm of yours in Options > Window's list (the map window's own looks: Looks.lua), after
-- AzerothGPS's: def = { key, name, tip, file (your textures' path, without the "_<k>x" each ends in), art = { w, h
-- (art pixels), frames (a half turn on its string, left to right then down), cols (frames a row), ax, ay (the point
-- it hangs by, from the cell's top left), tex = { [k] = { width, height } } (k = 1 to 3 screen pixels an art pixel,
-- the frames 1 art pixel apart), or smooth = k (one texture, tex[k]: scaled) }, scale (its size, times its art
-- pixels': 0.25 to 4, 1 unless given) }. Checked as data; false when it isn't
-- well made or its key is one of AzerothGPS's. The player picks it there.
function API.AddCharm(owner, def)
  return ns.Looks and ns.Looks.AddCharm(owner, def) or false
end
-- fn(info) when a stop is reached: { x, y, cont, name, last (the trip's last stop), kind ("stop" or "boss") }, in
-- pcall; fn = nil stops.
function API.OnArrive(owner, fn)
  if owner ~= nil and ns.Nav then ns.Nav.arriveHooks[owner] = type(fn) == "function" and fn or nil end
end

-- (API 15, asked 2026-10-06 for a companion's meter) A slot on the window frame's title bar: `width` UI units at its
-- right, left of the close button, the title bar's height (20), over the frame's border. Returns the slot's frame
-- (`owner`'s: called again, resized; `width` nil lets it go and returns nil). It shows only while the window frame does
-- and the title bar has room for it (a narrow map: not); hook its OnShow / OnHide. While one shows, the title (the
-- place's name) sits left, after the logo, cut short before the slots.
function API.TitleBarSlot(owner, width)
  if not GPS() then return nil end
  return GPS().TitleBarSlot(owner, width)
end

-- (API 18, issue #72: for the developer tools, never shipped; nothing changes unless they call it) The seamless map's
-- transition levels, turned live: the map redraws at once, nothing saved (a /reload is back to the shipped values).
-- Returns a table:
--   List()           { { name, value, default, min, max } } (a boolean knob's min is "boolean"); the close-up's three
--                    only once the stitched map is loaded
--   Get(name)        the value now
--   Set(name, value) true when set (kept in its range; nil: the shipped value), false for an unknown name or a wrong
--                    kind of value
--   Reset()          every knob back to the shipped value
--   Stages()         { artIn = { from, to }, tilesOut = { from, to }, iconsFew, worldZoom } in yards at the reference size
--   Reading()        the blend as last drawn (zoom, ref, notch, art, tiles, artOnly, seamFar, cont, x, y), or nil
--   Report()         all of it as one block of text, to copy and send back
function API.SeamKnobs()
  local G, A = GPS(), ns.Atlas
  if not (G and G.SEAM_KNOBS) then return nil end
  local K = {}
  local function Close(name)
    for _, k in ipairs(A and A.CLOSE_KNOBS or {}) do
      if k[1] == name then return k end
    end
  end
  function K.List()
    local out = {}
    for _, k in ipairs(G.SEAM_KNOBS) do
      out[#out + 1] = { name = k[1], value = G[k[1]], default = G.SEAM_DEFAULTS[k[1]], min = k[2], max = k[3] }
    end
    if A and A.loaded then
      for _, k in ipairs(A.CLOSE_KNOBS) do
        out[#out + 1] = { name = k[1], value = A.CloseKnob(k[1]), default = A.CLOSE_DEFAULTS[k[1]], min = k[2], max = k[3] }
      end
    end
    return out
  end
  function K.Get(name)
    if G.SEAM_DEFAULTS[name] ~= nil then return G[name] end
    if A and Close(name) then return A.CloseKnob(name) end
  end
  function K.Set(name, value)
    if G.SEAM_DEFAULTS[name] ~= nil then return G.SetSeamKnob(name, value) end
    if not (A and Close(name) and A.SetCloseKnob(name, value)) then return false end
    G.Redraw()
    return true
  end
  function K.Reset()
    for _, k in ipairs(K.List()) do K.Set(k.name, nil) end
  end
  function K.Stages()
    return { artIn = { G.SEAM_ART_IN[1], G.SEAM_ART_IN[2] }, tilesOut = { G.SEAM_TILES_OUT[1], G.SEAM_TILES_OUT[2] },
      iconsFew = G.SEAM_ICONS_FEW, worldZoom = G.WorldZoom() / G.ZoomScale() }
  end
  function K.Reading() return G.SeamReading() end
  function K.Report()
    local lines = { "AzerothGPS seamless zoom knobs" }
    local meta = C_AddOns and C_AddOns.GetAddOnMetadata or GetAddOnMetadata
    local version = meta and meta("AzerothGPS", "Version")
    local bv, bb = nil, nil
    if GetBuildInfo then bv, bb = GetBuildInfo() end
    lines[#lines + 1] = "version: " .. tostring(version or "?") .. ", build " .. tostring(bv or "?") .. " " .. tostring(bb or "")
    for _, k in ipairs(K.List()) do
      local v = k.value
      lines[#lines + 1] = string.format("%s = %s%s", k.name, tostring(v), v == k.default and "" or
        " (shipped " .. tostring(k.default) .. ")")
    end
    local s = K.Stages()
    lines[#lines + 1] = string.format("stages (yd at the reference size): art in %.0f-%.0f, tiles out %.0f-%.0f, "
      .. "icons few %.0f, world %.0f", s.artIn[1], s.artIn[2], s.tilesOut[1], s.tilesOut[2], s.iconsFew, s.worldZoom)
    local w, h = G.MapSize()
    lines[#lines + 1] = string.format("map %d x %d (zoom scale %.2f)", math.floor(w + 0.5), math.floor(h + 0.5),
      G.ZoomScale())
    local r = G.SeamReading()
    if r then
      lines[#lines + 1] = string.format("now: %.0f yd (%.0f at the reference size), notch %+.2f, art %.2f, tiles %.2f%s%s",
        r.zoom, r.ref, r.notch, r.art, r.tiles, r.artOnly and ", art alone" or "", r.seamFar and ", world stage" or "")
      local _, zone = G.LocateWorld(r.cont, r.x, r.y)
      lines[#lines + 1] = string.format("at continent %s, %d, %d (%s)", tostring(r.cont), r.x, r.y, tostring(zone or "?"))
    else
      lines[#lines + 1] = "now: the map hasn't been drawn"
    end
    return table.concat(lines, "\n")
  end
  return K
end
