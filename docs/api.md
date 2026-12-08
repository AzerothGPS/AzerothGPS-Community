# Public API for plugin addons

`Api.lua` publishes a global table `AzerothGPS` (version 28; `AzerothGPS.API` is the same table) so other addons, such as
AzerothGPS-StreetView, can read the map's geometry and draw on the map. It stays display
only, like the rest of AzerothGPS. Declare `## Dependencies: AzerothGPS` in your toc.

World coordinates are yards on a continent: **x points north, y points west**, in the order
`UnitPosition` returns them (see `coordinates.md`). Map offsets are UI units from the map's
center, +x right and +y up.

## Geometry

| Function | Returns |
|---|---|
| `PlayerWorld()` | x, y, continent, z; nil in instances or when the game hides it. Always where the game says the player is, even while AzerothGPS's developer tools show the map from a simulated spot |
| `Facing()` | radians, counter-clockwise from north (the game's, like `PlayerWorld`) |
| `PlayerLevel()` | the level the player is on (API 16): an underground city's own (Undercity: 10001) when the game reports its map, a dungeon's level inside one, else the continent. From where the game says the player is, like `PlayerWorld` |
| `ShownLevel()` | the underground city level whose art the map is showing (API 16), else nil |
| `BaseContinent(cont)` | the continent an underground city level is drawn on |
| `ToContinent(from, x, y, to)` | (x, y) on continent `from` in continent `to`'s coordinates, by where both sit on the world map (a spot on one continent drawn over the other's world map); nil when either has no world frame. A map shown as an inset on the world map (Zephras Isle, continent 2991) lands on its inset (version 7) |
| `LocateWorld(cont, x, y)` | uiMapID, zone name, u (east), v (south) of the smallest zone there |
| `MapToWorld(uiMapID, u, v)` | x, y, continent |
| `Roads(cont)` | the shipped road network, read only (`Data/Roads.lua` format) |
| `NearestRoad(cont, x, y)` | x, y, distance, edge index of the closest road point routing uses; nil while that continent's roads are still being built in the background (a moment after a /reload) |
| `RoadEdge(cont, edge)` | that edge's table, read only; its points start at index 5 |

## The map window

| Function | Returns |
|---|---|
| `MapFrame()` | `AzerothGPSFrame` |
| `MapCanvas()` | the clipped map area |
| `MapButtonParent()` | a frame above the map for your buttons (anchor inside it) |
| `MapShown()` | whether the map is visible |
| `MapButton(name)` | the map's `"recenter"` button (Back to your position; shown only while panned away) or `"import"` button (always shown), to place your buttons around them; or (version 13) `"toppanel"`, the directions panel at the map's top (shown while there's a route; the player may make it narrower or detach it into its own window, 1.3.9: then its parent is UIParent): hook its `OnShow`, `OnHide` and `OnSizeChanged` to keep a panel of yours under it; or (version 14) `"logo"`, the window frame's logo plate (hidden with the frame while it's off, `TopPanelInset()` 4; nil where the client has no window frame template), over every part of the frame. The frame's border is at frame level 500 (the client's template): a frame of yours over the border goes above that, under the plate's level to go behind the logo |
| `View()` | center x, y, continent, rotation, scale (UI units per yard), half width |
| `SaveView()` | the whole map view, to put back later (version 8): following the player, or the map browsed (a continent's, the world's, a zone's, a dungeon's and its floor) with its zoom and middle, or the terrain view looked around. An opaque table |
| `RestoreView(state)` | puts back a view from `SaveView` (right-click still goes back where it did); nil, following, or no longer valid: follows the player (version 8) |
| `CursorWorld()` | x, y, continent under the mouse pointer; nil unless it's over the map. On a dungeon's map: its level as the continent, and a 4th value, z: the height there on the floor shown |
| `Instance()` | the dungeon or raid whose map is in view: level (20000 + MapID: its coordinates' "continent"), MapID, name, the floor shown (0: all, else counted from the top), how many floors; nil when none is. The game hides the player's position inside, so pick spots here by browsing its map (its entrance's icon, or it's shown while the player is in it) with the `+` / `-` floor buttons |
| `InstanceFloors(level)` | its floors, lowest first: `{ { lowest z, highest z }, ... }` |
| `WorldToMap(x, y)` | the point's offset from the map's center as drawn now |

## Drawing on the map

- `SetOverlay(name, fn)`: `fn(ctx)` runs on every redraw inside a `pcall`. `ctx.cont` is the
  continent in view and `ctx.zoom` the yards from center to edge. Draw with
  `ctx.Line(x1, y1, x2, y2, {r, g, b}, width, alpha, dotted)` and
  `ctx.Dot(x, y, {r, g, b}, size, alpha)` in world yards; `ctx.ToScreen(x, y)` converts.
  `ctx.Icon(x, y, texture, size, alpha)` (version 10) puts an icon there: a file id, a path or
  `"atlas:<name>"`, `size` UI units across.
  `ctx.level` (version 21) is the level the map shows: an underground city's own on its map
  (Undercity: 10001, in the continent's coordinates), else `ctx.cont`.
  The lines join the map's own: clipped, rotated with the map, drawn above the route, never
  faded. Pass `nil` to remove the overlay. Errors are logged like the map's own.
- `ShowRoads(owner, on, {r, g, b})`: shows the road network in that color while any owner
  asks. The player's own road option wins.
- `HoldMap(owner, on, onDoubleClick)`: while any owner holds the map (a game on it), the
  route (still followed; the arrow window is unchanged), the stops' pins, the crosshair with
  Confirm Route and the top panel aren't shown, and a double-click on the map or one of its
  icons calls `onDoubleClick(x, y, continent)` instead of making a stop. `on = false` lets go.
- `HoldMap(owner, on, onDoubleClick, opts)` (version 9): `opts.style` draws the map in that style
  while it's held, at every zoom as for a player who picked it, whatever the player's own setting
  (which isn't changed, and is back on release): `"minimap"` (the terrain view), `"zone"` (the
  world map's art, every area shown), `"unrevealed"` (the world map's art with no area shown at
  all: the same for every character), or `"nospoiler"` (the areas this character explored).
  Holding again with another style updates it. Meanwhile the Map Style buttons and `/agps style`
  don't change it (they say the game on the map sets it). No `opts`, or no style: as before.
  An older AzerothGPS ignores the 4th argument: check `AzerothGPS.version >= 9`.
  The player's own styles (the `style` setting, since 1.1.9): `"seamless"` (OpenMap, as the player sees it named; the default: the terrain,
  and the wheel on out past the land onto a stitched world map), `"minimap"` (Terrain) and `"none"` (No Change, in the
  game's world map only); `"seamless"` isn't a held style. `"zone"` and `"nospoiler"` were the player's World Map and
  No Spoiler Map till 1.4.7; they're held styles only now, unchanged here.
  While any owner holds the map, the seamless map is set aside: the held style (or the player's) draws as it
  always did, with the zoom limits it always had, and the player's setting is back on release. Nothing changed in the API (still version 17).
- `LookAt(cont, x, y, zoom)`: centers the map on that spot, north up, `zoom` yards from the
  middle to the edge. "Back to your position" or `Follow()` returns to the player.
- `ShowWorld()`: the world map, as right-clicking out to the top level (from the terrain view, a
  click on a continent and then on a spot comes back to the terrain view there).
- `Follow()`: back to following the player.
- `Window(name, width, height, title, strata)` (version 11): a popup window in AzerothGPS's style, the
  map window's frame without the logo (the game's metal border, title bar and close button, a dark
  inside, the title centered), movable and closed by Escape; a plain dark box with a border where the
  client lacks the template. It starts hidden; put its content from `f.top` (negative) down, and
  change the title with `f:SetWindowTitle(text)`.
- `RegisterPopup(frame, strata)` (version 20): a window of your own making (not from `Window`) goes over the map
  while the player has it opened out of the minimap square, as `Window`'s do, and back to its own strata after
  (`strata`, default: its strata when registered).
- `OnIconShiftClick(owner, fn, hint)` (version 12): a Shift-click on a boss icon in a dungeon's map is offered to `fn(info)` first (`info`: `kind = "boss"`, `name`, `x`, `y`, `z`, `cont` = the dungeon's level); `fn` returns true when it used it. `hint` (a string, or `hint(info)`) says what it does: the boss's tooltip shows "Shift-click: <hint>" and, inside the dungeon, the map's top line "Shift-click a boss: <hint>". `fn = nil` removes it.
  Version 20 offers Shift-clicks on NPCs too, so check `info.kind`: an NPC in a building's or cave's inside map, an
  NPC's row in Search Places, and a pin made from one with its Pin button give `info` = `kind = "npc"`, `id` (the
  creature id, `Data/Npcs.lua`'s), `name`, `title`, `x`, `y`, `z` (its height), `cont` (the continent) and `floor` (the
  level when it isn't the continent: Undercity's 10001; else nil). A click `fn` doesn't use does what it did before (a
  search row: a stop; a pin: shared in chat). `hint(info)` returning nil for an NPC leaves its tooltip without a
  "Shift-click: ..." line (a search row then has no tooltip). Both maps alike: the window and the map in the world map.
- `ShowMap()`: shows the map window when the player has it hidden.
- `TopPanelInset()`: the left inset (pixels) the top panel starts at: past the window frame's
  portrait when the frame is on, else 4. Line up a panel of your own there with it.
- `OnLayout(owner, fn)`: `fn(inset)` is called when that inset changes (the window frame turned
  on or off); `fn = nil` stops.
- `Redraw()`: the map redraws soon: at its next redraw its rate allows (while the player walks, within a fifth of a
  second). The map skips redraws when nothing it knows about changed, so call this after changing what your overlay
  draws. Only the overlays and lines are drawn afresh: the map's tiles and icons stay as they were laid.

## The road recorder (version 22, gone in 1.3.14)

`ShowRecorder()`, `Recording()` and `RecordedWalks(since)` went with Record in 1.3.14: AzerothGPS no longer records or
draws roads. The table no longer has them; check with `AzerothGPS.ShowRecorder ~= nil` before calling.

## Setting the route, and previewing a recorded walk (version 23)

For a companion that reviews routes with the player: the live route set to a place, and to a walk the player just
recorded, so the directions panel and the arrow show what AzerothGPS does there. Nothing moves the character.

- `RouteTo(level, x, y, z, name)`: replaces the route with one stop at `x, y` on `level` (as `PlayerLevel()` gives:
  Undercity's 10001 down there), `z` its height (picks its floor; nil when unknown), `name` its label, as a stop the
  player made on the map. The route is worked out from wherever the player is. True when set; false when not (with a
  second value true while AzerothGPS first asks about a zone too high for the player).
- `PreviewWalk(times, done)`: routes take the player's recorded walks with those times (their `time`s, the keys of the saved roads: a
  list, or one) as the way, far ahead of any other road, as they will once the walk replaces the route there in the
  road data. The roads are built again and the route worked out again at once. Only the walks on the oldest one's
  level count. True and how many walks are previewed; false, `"none"` when none of those times is a recorded walk.
  `done(share, along, total)`, when given, is called once the route from the walks' start to their end has been
  worked out with the preview on (in the background, a moment later): `share` is the part of it along the walks (0 to
  1; nil when there's no way), `along` and `total` its yards. It isn't called if the preview was changed or ended
  first. `PreviewWalk(nil)` ends the preview. Never saved: a /reload ends it too.
- `Previewing()`: whether a walk is being previewed.

## Reading the route (version 24)

For a companion that shows the player's route somewhere else, such as a second-screen map. Read only: every answer is
a new table, and nothing a caller does changes the route or moves the character. `RouteApi.lua` has the code.

The calls are shaped like Shortest Path Forever's route API (`ShortestPathForever.API`, its version 2, minor 4), so an
addon written for it can read AzerothGPS by changing that one name to `AzerothGPS.API`.

- `Journey()`: the route, or nil and a reason: `"none"` (no route), `"loading"` (the first route is still being worked
  out) or `"unreachable"` (no way found yet). Poll it every couple of seconds or use `OnRouteChanged`.
  - `goal`: the trip's last stop, a place (below) with `title`, its name.
  - `legs`: in order from where the player is, the legs already behind the player left out. Each has `mode` (`"walk"`,
    `"flight"`, `"boat"`, `"zeppelin"`, `"tram"`, `"lift"`, `"portal"` or `"teleport"`), `kind` (more detail: `"hearth"`
    for the hearthstone or Astral Recall, `"party portal"` for a party mage's portal, `"teleporter"`, else the same as
    `mode`), `text` (the step in the player's language, no color codes), `seconds` (whole seconds, a ride's wait
    included), `from` and `to` (places), `stop` (which of `stops` the leg leads to) and, for a walk, `yards`.
  - `secondsLeft`: the legs' seconds added up. `index` is always 1 and `guided` true.
  - `settling`: true while the route is still being worked out (walks searched, later stops coming in); the legs can
    change once it settles.
  - `stops`: every stop of the trip in order, as places with `title`. `provider` is `"AzerothGPS"`.
- `Route()`: the same as `Journey()`.
- A place is `{ map, x, y, z, level, worldX, worldY }`: `map` the uiMapID of the zone (or city) it's in, `x` east and `y`
  south from 0 to 1 on that map; `z` the height in yards, only where AzerothGPS knows the real one (a stop's own, a
  dock's, a dungeon or city floor's); `level`, `worldX`, `worldY` in AzerothGPS's own world coordinates (`level` as
  `PlayerLevel()` gives it). `map`, `x` and `y` are nil where no zone map holds the place (inside a dungeon).
- `Guidance()`: the walk ahead: `{ leg = 1, waypoints, point, index }`, the waypoints the route's line from the player
  (at most 200), `point` the next one ahead and `index` its place in `waypoints`. Nil and a reason as `Journey()`.
- `JourneyState()`: `{ busy, pending, settling, blocked ("combat" or "corpse"), index, legs = { { mode, measured }, ...
  } }`, always a table.
- `Active()`: whether there's a route (stops set and routing not paused).
- `OnRouteChanged(owner, fn)`: `fn(what, status)` when the route changes: `"replanned"` (worked out again, or its stops
  changed), `"settled"` (worked out in full; it may have changed too) or `"cleared"`. Since version 28 `status` is
  `RouteStatus()` (below), and a change of the stops is told the next frame instead of at the next half-second look.
  At most once a frame, from a timer of AzerothGPS's own (never inside the game's secure code), each call in a `pcall`.
  `fn = nil` stops.
- `Subscribe(callback)`: as Shortest Path's: `callback(changes)`, with any of `started`, `changed` (the goal changed),
  `ended`, `stop`, `leg`, `replan` and `active` set to true. Returns a function that stops it.

### Standing in for Shortest Path Forever

While Shortest Path Forever isn't loaded, `ShortestPathForever.API` is AzerothGPS's own answer, so an addon made for it
works unchanged: `Journey()`, `Guidance()`, `JourneyState()`, `Active()` and `Subscribe()` as above (a place there always
has a `map`: a goal off every zone map answers `nil, "none"`), `version = 2`, `minor = 4`, and `provider = "AzerothGPS"`
to tell it apart. Every other call (planning, steering, estimates) answers `nil, "none"`. The player can turn this off
(Options > Routing, "Share my route with addons made for Shortest Path"): the global goes, and a table kept from before
answers `nil, "disabled"`. When Shortest Path Forever is loaded, its global is never touched. An addon that checks
`C_AddOns.IsAddOnLoaded("ShortestPathForever")` before reading it won't see the stand-in: read `AzerothGPS.API` instead.

## A route from a list of stops, and your quests' stops (version 25)

For a companion that picks places or quests and wants AzerothGPS to route them (asked for by a quest companion's
developer, 1.4.4). Nothing about how AzerothGPS plans routes is different: `RouteToStops` sets the stops exactly as the
Quest Route button does, in the same fastest order and with the same checks, and `QuestStopsFor` finds the stops the
button would. Both read your tables and never keep them (every answer is a new table), never raise an error (they
answer `false` and a reason code instead), and never move the character or do anything protected. Check
`AzerothGPS.version >= 25` before calling them.

### Stops

A stop is a table in one of two coordinate forms:

- **World coordinates** (the default, as `PlayerWorld()` gives): `{ continent, x, y }`. `continent` is the level, as
  `PlayerLevel()` gives it (0 the Eastern Kingdoms, 1 Kalimdor, an underground city's own level such as Undercity's
  10001, a dungeon's 20000 + its MapID); `x` points north and `y` points west, in yards.
- **Zone map coordinates**: `{ map, x, y }`. `map` is a uiMapID AzerothGPS has (as `LocateWorld()` gives), and `x` east
  and `y` south run from 0 to 1 on that map, as the game's own map pins do. An underground city's own map (Undercity's)
  gives a stop down in the city. A `continent` given as well must be that map's continent (or its city level).

Either form can also have:

- `z`: the height in yards, when you know it (picks the floor in a city or a building). Leave it out otherwise.
- `name`: the stop's label, plain text. Color codes, links (their text is kept), textures and line breaks are taken
  out, and it's cut to 100 bytes (`AzerothGPS.STOP_NAME_MAX`). A quest stop without a name takes the quest's title
  ("Turn in: <title>" for a turn-in).
- `quest`: a questID. The stop is then a quest stop, as the Quest Route button's are: it's done when its quest is
  (objectives complete, or the quest turned in or dropped), not when the player gets there.
- `turnin`: true for the quest's turn-in (needs `quest`).

Any other field is ignored. Every field is checked: numbers must be finite, `continent` (or `map`) one AzerothGPS
knows, map coordinates within 0 to 1, `quest` a whole number above 0, `turnin` a boolean.

### RouteToStops(stops, opts)

Replaces the route with `stops`, a list of 1 to 100 stops (`Nav.MAX_STOPS`). `opts` is optional: `opts.fastest`
(true unless false) puts them in the fastest order, as the Quest Route button does; false keeps the order given.
`opts.owner` (version 28): your addon's name, a non-empty string of at most 64 bytes. The route is then yours:
`RouteStatus().owner` says so and `ClearRoute(owner)` clears it, and your calls have their own rate limit (below).
A leveling guide's route the player has on (RestedXP Route and the others) stays on: it waits while this route (or
`RouteTo`'s) is set, and its step is the stop again once that route is done.

Returns `true` and how many stops the route has, or `false` and a reason code. Since version 28 two more values
follow `true`: the route's yards (see `RouteStatus()`), and `RouteStatus()` itself. The route is worked out in the
background, so the yards are usually `nil` here: they come with `OnRouteChanged`'s `"settled"`, or from
`RouteStatus()` once `pending` is false. The same stops set again (the same places, names and quests, the same owner,
and with `fastest = false` the same order) are the route already: nothing is worked out again, and the yards are there
at once.

| Reason | What it means |
|---|---|
| `"not_ready"` | AzerothGPS hasn't finished loading. Try again after `PLAYER_ENTERING_WORLD`. |
| `"bad_options"` | `opts` isn't a table, or `opts.fastest` isn't a boolean. |
| `"bad_stops"` | `stops` isn't a list (not a table, or has holes or keys other than 1 to n). |
| `"no_stops"` | `stops` is empty. |
| `"too_many_stops"` | More than 100 stops. |
| `"bad_stop"` | A stop is wrong. A third value is its index and a fourth the field: `"stop"` (not a table), `"continent"`, `"map"`, `"x"`, `"y"`, `"z"`, `"name"`, `"quest"` or `"turnin"`. |
| `"dungeon_locked"` | The player is in a dungeon with its boss route on: other routes wait until its bosses are down (AzerothGPS says so in chat, as it does for the button). |
| `"in_combat"` | In combat. Try again after `PLAYER_REGEN_ENABLED`. |
| `"prompt_pending"` | AzerothGPS is already asking the player something. Nothing changed and nothing is queued: try again once it's answered. |
| `"asking"` | AzerothGPS is asking the player first, as the Quest Route button does: whether to keep a group or red quest, or whether to route to a zone too high for them. The route is set (or not) when they answer; `OnRouteChanged` tells you. |
| `"left_out"` | Every stop is for a quest the player left out of quest routes (see below). |
| `"bad_owner"` | `opts.owner` isn't a non-empty string of at most 64 bytes (version 28). |
| `"rate_limited"` | Too many calls (version 28): a third value is the seconds to wait. See "Rate limits" below. |
| `"refused"` | AzerothGPS didn't take the route for another reason. |
| `"error"` | Something failed inside AzerothGPS. Nothing is raised to your addon. |

The same checks as the Quest Route button:

- Quest stops whose quest the player left out of quest routes (Leave Out on the group quest question, or a quest
  route stop of it removed; Options > Routing > Quest Route lists them) are dropped, as the button drops them.
- A quest stop given within 10 yards (`AzerothGPS.QUEST_MATCH_YD`) of where AzerothGPS finds that quest is the
  button's own stop (the quest's whole area, its NPC's spot and floor), so the order is the button's. Elsewhere it's
  the spot you gave, still done by its quest.
- A route with quest stops is a quest route: the directions show the group quest rows and the pulsing Sprint icon
  when a quest is picked up or finished, and with the player's "reroute by itself" option on, AzerothGPS makes its
  own quest route again then (from the whole quest log).

### QuestStopsFor(questIDs)

The stops the Quest Route button would make for those quests: `questIDs` is a list of up to 100 questIDs, or one
questID. `QuestStopsFor(questIDs, owner)` (version 28): `owner` your addon's name, for its own rate limit. Each quest in the log gets one stop: its objectives' spot, or its turn-in (at the NPC who takes it) once
it's complete. Returns the stops, in the order asked and each quest once, in `RouteToStops`' shape (world
coordinates: `{ continent, x, y, z, name, quest, turnin }`, `z` only where known), and a table of counts:

- `located`: how many quests have a stop, `todo` and `turnin` how many of those are objectives and turn-ins.
- `missing`: how many have none; `notInLog` (questIDs not in the player's quest log) and `noLocation` (in the log, but
  the game gives no place for them) list which.

The button's own filters (this zone only, tracked quests only, turn-ins or objectives only) aren't applied: you get
the quests you asked for. The quests the player left out are still returned; `RouteToStops` leaves them out.

Or `false` and a reason code: `"not_ready"`, `"bad_quests"` (not a list or a questID), `"no_quests"` (an empty list),
`"too_many_quests"` (more than 100), `"bad_quest"` (a third value is its index: not a whole number above 0),
`"in_combat"` (the game hides quest locations then), `"bad_owner"`, `"rate_limited"` (a third value: the seconds to
wait) or `"error"`.

```lua
local A = AzerothGPS
if A and (A.version or 0) >= 25 then
  local stops, info = A.QuestStopsFor({ 783, 7, 33 })
  if stops then
    -- info.missing quests have no stop: info.notInLog, info.noLocation
    local ok, why = A.RouteToStops(stops, { fastest = true })
    if not ok and why ~= "asking" then print("Not routed: " .. why) end
  end
end
```
## The route leash (version 26)

For a companion whose player strays off the route on purpose (a mob, a herb, a quest's objectives) and wants a say in how
easily that works the route out again. Per owner (any non-nil key, your addon's name), never saved: a /reload forgets
it all, as does `ReleaseLeash(owner)`. Nothing here moves the character or changes the stops, and nothing new shows in
AzerothGPS's own UI (a hold is noted in the debug log: Options > Help > Debugging). `RouteApi.lua` has the code; check
`AzerothGPS.version >= 26` before calling.

**A stop the player picks, or one an addon sets (`RouteTo` and the rest), is always routed at once**: none of this
applies to it, nor to arriving at a stop, to the player reaching another continent, a dungeon or a city level, nor to a
route worked out afresh because the options, the flights or the teleports known changed.

- `OffRoute()`: where the player is against the route's walk from them, read only (where routing last saw them):
  `{ yards, tolerance, offRoute, along, length, yardsLeft, piece, x, y, level, held, holdOwner, holdSecondsLeft }`.
  `yards`: how far off the walk the player is; `tolerance`: the yards allowed there before it's worked out again
  (see below); `offRoute`: `yards > tolerance`; `along`: yards along the walk to its nearest point (`x`, `y` on
  `level`, in world coordinates), `length` the walk's yards and `yardsLeft` what's left of it; `piece`: the walk's
  segment nearest. `held`: a hold's reason (or true) while one is on, else false. Measured on the player's floor, as
  routing does. Nil and `"none"` (no route), `"loading"`, or `"riding"` (on a flight, boat, zeppelin or tram: no walk
  to be off).
- `LeashLimits()`: the bounds below, `{ defaultYards = 30, minYards = 10, maxYards = 150, holdDefaultSeconds = 10,
  holdMaxSeconds = 60, holdTotalSeconds = 180, roadMin = -10, roadMax = 10, roadDefault }`.
- `SetOffRouteTolerance(owner, yards)`: the yards off the route before an automatic recalculation (30 by default),
  raised or lowered, from 10 to 150 (outside: the nearer bound). Returns the yards set; nil and `"invalid"` when `yards`
  isn't a number. `yards = nil` lets go (returns the yards in use after). With several owners the most lenient counts.
  It's still scaled per stretch as AzerothGPS's own is: in a capital's or a cave's finer grid about a third or a quarter
  of it. While the player is still walking to the first road, more than 10 yd off that walk works out again where it
  joins the road, whatever the tolerance (use a hold for that). A small stray past it is still joined back onto the
  route ahead first (1.4.3's rejoin), the trip kept, before the whole trip is worked out again.
- `OffRouteTolerance(owner)`: the yards in use, and `owner`'s own (nil when it set none).
- `SetRoadTolerance(owner, value)`: Options > Routing's "Roads or shortcuts" (Road tolerance) for this session: a whole
  number from -10 (stick to roads) to 10 (cut across), outside: the nearer bound, rounded. The player's own option is
  never changed; while any owner holds one, the latest set is used, and routes are worked out again when it changes (as
  when the option does). Returns the value in use; nil and `"invalid"`. `value = nil` lets go.
- `RoadTolerance()`: the value in use, and the player's option.
- `SetRerouteHold(owner, fn)`: `fn(info)` is asked before the whole trip is worked out again because the player left the
  route (never for 1.4.3's short way back on ahead, which goes on as ever, nor for a route refreshed while followed).
  `fn` returns `"hold"` (or true), a reason (a string) and the seconds to hold (default 10, at most 60, at least 1) to
  keep the route as it is; anything else, or an error (it's called in a `pcall`), lets it be worked out again. Asked
  again once a hold runs out, while the player is still off. One stray is held 180 seconds at most in all; then it's
  worked out again whatever `fn` says, until the player is back on the route. `fn = "combat"` instead of a function:
  held while the player is in combat. `fn = nil` lets go and ends its hold. True when set, false when let go; false
  and `"invalid"` for a bad owner or `fn`.
  `info`: `{ reason = "offroute", yards, tolerance, x, y, level, combat, heldSeconds (this stray's so far),
  maxSeconds (left of its 180), stops (how many), stop = { x, y, level, name } (the next) }`.
- `RerouteHold()`: the hold on now, `{ owner, reason, secondsLeft, heldSeconds }`, or nil.
- `ReleaseLeash(owner)`: everything `owner` set, let go. True.

## A map of your own: NewMap (version 27)

For a companion that wants a map in its own window (a game where the player places a guess), separate from the
player's GPS map: the player keeps driving with their map while yours is open. `NewMap.lua` has the code; check
`AzerothGPS.version >= 27` before calling.

- `m, why = AzerothGPS.NewMap(parent, opts)`: a new map, or nil and why: `"in_use"` (one map at a time: `Release` the
  one you have first), `"bad_parent"`, `"bad_options"`, `"not_ready"` or `"no_art"` (the OpenMap art isn't loaded this
  session: the player's map style at login wasn't OpenMap, nor the map in the minimap's place; it is after a /reload
  with OpenMap). `opts.onClick(x, y, cont)`: a left click (see below). Never an error.
- `m.frame` is a child of `parent`: anchor and size it yourself; it redraws when its size changes and clips what's on
  it. `m.canvas` is a frame over the map, the same size and in the same units (over the art and the terrain from the moment
  `NewMap` returns): put your own textures and frames on `m.canvas` (anchored to
  its `CENTER` at `ctx.ToScreen`'s offsets), not on `m.frame`, whose levels the map's art and terrain use.
- What it shows: the OpenMap style as the GPS map draws it north up, whatever the player's own style: the terrain's
  tiles zoomed in, giving way to the stitched art (its terrain, cities and place names) at the same zooms as on the GPS
  map, out to the whole world. Nothing else: no player arrow, route, stops, pins, NPCs, finds, roads, inside maps, top
  panel, buttons or tooltips.
- The mouse, as on the GPS map: the wheel zooms at the pointer by the GPS map's own notch, from 60 yards in all the way
  out to the world view (Azeroth's whole map); dragging pans, never past the map's edge, and the world view can't be
  dragged. A press that moves less than 4 pixels before its release is a click; more is a pan, never a click.
  Right-click does nothing. Nothing ever makes a stop, starts a route or routes.
- Every left click is a guess: `onClick(x, y, cont)` with the world yards under the pointer, `cont` as the GPS map's
  world view gives it: the continent under the pointer (Kalimdor's yards over Kalimdor even on the world view;
  Zephras Isle's inset: 2991, in the isle's own yards), or Undercity's own level, 10001 (in its continent's yards),
  where its map shows on the art. A click never just picks a continent or zooms.
- `m:ShowWorld()`: the world view, the furthest the wheel goes (a new map starts there). `m:IsWorld()`: whether it's
  showing.
- `m:LookAt(cont, x, y, halfYd)`: centered there, `halfYd` yards from the middle to the edge of the frame's **long
  side**, the same as `LookAt`'s (on an 800 x 400 `m.frame`, `halfYd` 500 puts the left and right edges 500 yards from
  the middle, the top and bottom 250). This is final: it never means the nearer edge. The middle is exactly (x, y), in `cont`'s yards,
  even by the map's edge (the player's own next pan or zoom keeps the view on the map again, as the GPS map's), and
  `m:View()` gives back what was set, through a resize too.
  True when it's a place on the map. `m:ShowContinent(cont)`: the whole continent fitted (a level: its continent; 2991:
  the isle); true when there's such a one.
- `m:View()`: x, y, level, halfYd of the view now (`halfYd` as `m:LookAt`'s: to the long side's edge) (the continent the middle is over: a view panned over the other
  continent is in its yards, as on the GPS map; level as `onClick`'s).
- `m:SetLocked(true)`: the player's drag and wheel stop (while you pan the view yourself to show a result); clicks
  still reach `onClick`. `m:SetLocked(false)` lets them go again.
- `m:SetPad(on, opts)`, `opts = { onClose = fn, onSubmit = fn }`: the controller on this map (`on` true) or off. While it's on, the map
  shows and a controller is in use (Options > Controller's support on), out of combat, the pad drives this map instead
  of the player's GPS map, with the GPS map's own controls as the player has them bound in Options > Controller: Pan
  up / down / left / right (the D-pad by default) pan, Zoom in / out (RT / LT) zoom about the middle, at the GPS map's
  pace; Set a Stop's button (A) is a guess at the crosshair in the middle (`onClick`, a click's rules); LB + B calls
  `onClose()` (end the game, close your window); with `opts.onSubmit`, Remove a Stop's button (X by default; the
  player's own from Options > Controller, else Map Menu's, Y, when that one's taken here) calls `onSubmit()` (the
  game's Submit Guess; not Confirm Route's LB, which is LB + B's half). The GPS map's crosshair shows in the middle, over `m.canvas`, and the
  game's controls in the GPS map's box of them on the map's lower left (the player's own buttons as icons: Guess,
  Submit Guess (with `onSubmit`), Zoom, Pan, Close; with Options > Controller's box off, one line at the bottom), over `m.canvas` too; both only while
  the controller is in use (the mouse used on the map drops them, as on the GPS map).
- `m:PadHint(frame, action)` (`action` `"guess"`, `"submit"` or `"close"`; `nil` takes it off): the player's button
  for that action drawn on a frame of yours (your Submit Guess button), as the GPS map's own hints sit on its buttons:
  over its middle, fading in and out every few seconds, or at a wide button's right edge, steady; only while the pad
  drives this map, the controller is in use and the frame shows. True when set, false for a bad frame or action. It stays
  on until `SetPad(false)`, `Release`, or `m.frame` hiding (shown again: on again); the GPS map's own pad comes back
  exactly as it was. Combat lets it go before the lockdown and takes it back after; a `Choices` menu with the focus,
  the first-run setup and Options have the pad while they want it. False for a bad `opts`; `m:PadActive()` whether the
  pad drives this map now.
- `m:SetOverlay(fn)`: `fn(ctx)` on every redraw of this map, in a `pcall`, with the same `ctx` as `SetOverlay`'s on the
  GPS map: `ctx.Line(x1, y1, x2, y2, {r, g, b}, width, alpha, dotted)`, `ctx.Dot`, `ctx.Icon`, `ctx.ToScreen(x, y)` (UI
  units of `m.frame` from its center, +x right, +y up: `(m.frame:GetWidth() / 2, m.frame:GetHeight() / 2)` is its
  top-right corner, at any scale), `ctx.zoom`, `ctx.cont` (the continent whose yards the view is
  in: use `BaseContinent(ctx.cont)` and `ToContinent` for spots on another, as on the GPS map; a spot on Zephras Isle
  lands on its inset) and `ctx.level`; or pass the continent as a third argument, `ctx.ToScreen(x, y, cont)`. Drawn on
  `m.canvas`. `fn = nil` removes it.
- An overlay's error: `m:LastError()` gives the last one's text. The first from each overlay function is also in the
  debug log's export (Options > Help > Debugging, Export Debug Log: under "since login", whether the debug log was on
  or not, and in its errors).
- `m:Redraw()`: drawn again now (after changing what your overlay draws). It redraws only when its view or size changes
  or you call this: nothing runs each frame while it sits still.
- `m:Release()`: the map let go: `m.frame` hidden and taken off `parent`, its overlay dropped; its calls do nothing
  after. The next `NewMap` may come.
- AzerothGPS's own map is never touched: not its view, follow, style, holders, overlays or redraw rate, nor the route
  or the directions, in the GPS window and with the map in the game's world map alike. `HoldMap`, `SetOverlay` and
  `opts.style` are as they were, for older companion versions.

## A choice menu: Choices (version 27)

For a companion that asks the player to pick one of a few options, a step at a time (a game's mode, then its
opponents, then its rounds), in its own window, as the map menu's round icon buttons that a controller can work.
`Choices.lua` has the code; check `AzerothGPS.version >= 27` and that `AzerothGPS.Choices` is there.

- `menu, why = AzerothGPS.Choices(parent, opts)`: a new menu on `parent` (your frame), hidden until `menu:Show()`; or
  nil and why: `"bad_parent"`, `"bad_options"`, `"not_ready"` (the map's buttons aren't built yet: ask again after
  PLAYER_LOGIN) or `"error"`. Never an error.
  - `opts.items`: `{ { id = ..., label = "...", tip = "..."?, icon = "..."?, count = "..."?, disabled = true? }, ... }`
    (or `{ id, label, tip, disabled }`), at most 12; an item with no id (a string, number or boolean) or no label is
    left off. The tables are copied: changing yours later changes nothing.
    - `icon`: a texture path (`"Interface\\Icons\\INV_Misc_Spyglass_02"`), `"atlas:<name>"` or a file ID. Left out:
      the question-mark icon (the item is still shown, its label on its tooltip).
    - `count`: a short string (up to 4 letters, plain text) drawn over the icon's bottom-right like an item count
      (`"3"`).
  - `opts.title`: the step's name, the last line of each button's tooltip (as a flyout's name is its button's).
  - `opts.onPick = function(id)`: an item picked (a click, or A). Required.
  - `opts.onBack = function()`: Back pressed. Leave it out and Back hides the menu.
  - `opts.onClose = function()`: optional; the menu was closed by AzerothGPS rather than by you: Back with no
    `onBack`, the map menu's key (Y), or its parent hidden. Use it to forget that your menu is open.
  - `opts.layout`: laid out as the map menu's Map Layers flyout: `"row"` (the default: going right, 30 apart, the
    first at the left) or `"column"` (going up, 28 apart, the first at the bottom). The menu's frame is sized round the
    buttons.
  - `opts.anchor`: `{ point, relativeTo, relativePoint, x, y }` (relativeTo nil: `parent`), or a frame: out from it as a
    flyout from its button, 4 apart: a column stacked up from its top, centered on it and never over it, a row to its left (room that way from the map's
    right-hand column). Left out: centered on `parent`.
- Each item is a quick button: the map menu's round frame, the icon masked round at the quick buttons' size (16 of 26
  units, drawn at whole pixels), the same highlight on hover. No text on the buttons: the label (plain text in Title
  Case: color codes, textures and link codes taken out, "against bots" is "Against Bots") and the tip are its tooltip.
  A disabled item is grayed and can't be picked; its tooltip still shows.
- The mouse: a click picks; hovering shows the tooltip.
- `menu:SetItems(items, title)`: the next step's items (and title, if given); the controller's focus goes to the first
  that can be picked. Returns how many are shown.
- `menu:Show()`, `menu:Hide()`, `menu:IsShown()`.
- `menu:Focus()`: the controller's focus to this menu (one menu has it at a time; another's `Focus()` takes it). While
  it's shown, has the focus and a controller is in use (Options > Controller's support on), out of combat, the pad is
  the menu's: the D-pad moves the map menu's gold ring between its buttons as in a flyout (up and right the next, down
  and left the one before, round at the ends, disabled ones skipped; in a column up and down only) and shows each one's
  tooltip, Select picks, Back calls `onBack` (or hides it), and the map menu's key closes the menu and the map menu
  together, as from a Map Layers flyout (the pad the map's again). Select, Back and the map menu's key are the player's
  own (Options > Controller: A, B and Y unless changed, a pair such as LB + A too), the same buttons the map menu
  answers to and the hints show. The focus looks as on the map menu's own buttons: its gold ring, and
  the controller's A icon fading in and out over the item (Back's over the anchor button), shown only while the
  controller is in use: hovering or clicking an item with the mouse takes them off, and the next controller press brings
  them back. The map's own controller buttons are off meanwhile and come back when the menu hides, is released or loses
  the focus. The focus is kept while you hide it with `menu:Hide()`: shown again, it takes the pad again. `menu:HasFocus()`. Combat lets
  the pad go and takes it back after; the first-run setup and the options window keep the pad while they show. The
  bindings are our own frame's override bindings, clicked on the key's down; nothing of the game's own controller UI is
  touched.
- Its parent hidden (your window closed), the menu hides too and lets the focus go (the map menu's ring back on the
  anchor button); call `Focus()` again when you show it.
- `menu:Release()`: the menu let go: hidden, taken off `parent`, its callbacks dropped and the pad given back; its
  calls do nothing (and return false) after. Release menus you're done with; AzerothGPS reuses their frames and
  buttons.
- The callbacks run in a `pcall`: an error in yours never breaks the menu or the controller.

### Your own map button with a controller: PadButton (version 27)

A button of yours on the map (made on `AzerothGPS.MapButtonParent()` and placed by you, not a `MapMenuButton`), reached
by a controller like the map's own buttons.

- `ok, why = AzerothGPS.PadButton(button, label, tip)`: with the map menu open (Y), the D-pad reaches `button` along
  with the map's corner and quick buttons, in their on-screen order (on the column if it's nearer the column, else on
  the row), with the same gold ring; A clicks it (its `OnClick`, with "LeftButton"). `label` and `tip` (plain text) are
  its controller tooltip when the button has no `OnEnter` of its own. While it's hidden it's skipped. False and why:
  `"bad_button"`, or `"secure"` for a protected (secure template) button, which AzerothGPS's code can't click.
- `AzerothGPS.PadButton(button, nil)`: let go.
- A choice menu opened from its click with `opts.anchor = button` and `menu:Focus()` takes the pad at once; when B
  hides it (no `onBack`, or an `onBack` that hides it), the map menu's ring goes back to `button`.

## Route status, clearing your route, and the quest filter (version 28)

Asked for by a quest companion's developer (1.4.10). Check `AzerothGPS.version >= 28` first. Every call here takes
`owner`, your addon's name: a non-empty string of at most 64 bytes. None of them raises an error into your code: a
problem answers `nil` and a reason code (`"bad_owner"`, `"not_ready"`, `"error"`...). The quest filter is never
saved; a route's owner is saved with its stops, so a /reload keeps it.

### RouteStatus()

The route in numbers, a new table every call, always a table (with no route `active` is false and `stops` 0):

| Field | What it is |
|---|---|
| `active` | There's a route: stops set and routing not paused. |
| `paused` | The player paused routing. |
| `stops` | The stops left. A stop reached is gone from the route. |
| `stopsSet` | The most stops the route has had since it was set (the count you set, unless the player added more). |
| `yards` | The route's length from the player through the stops worked out, walking and riding the ground, in whole yards; `nil` while it's being worked out. Flights, boats and the other rides are in `rideSeconds`. |
| `complete` | `yards` counts every stop. False while it's pending, and with more stops than AzerothGPS works out ahead (Options > Routing, "Stops ahead", 3 by default): then `yards` reaches only that far, and grows as stops are reached. |
| `rideSeconds` | The rides' seconds (flights, boats, zeppelins, portals), waits included. |
| `seconds` | The whole trip's time, estimated at the player's speed now. |
| `pending` | Still being worked out: `yards` and `seconds` can still change. |
| `owner` | The `opts.owner` given to `RouteToStops`, while every stop is still one it set; `nil` for the player's own route, a leveling guide's, one set without an owner, or once the player added a stop or set another route. |
| `trip` | A number that changes with every new route: tell routes apart by it. |

```lua
local st = AzerothGPS.RouteStatus()
if st.active and st.yards then
  print(("%d stops left of %d, %d yards"):format(st.stops, st.stopsSet, st.yards))
end
```

### Knowing when it changes: OnRouteChanged

`OnRouteChanged(owner, fn)` (version 24) calls `fn(what, status)`, `status` being `RouteStatus()`: no need to poll.
`what` is `"replanned"` (the stops changed, or it was worked out again), `"settled"` (worked out in full: the yards are
final) or `"cleared"`. A change is told once, the next frame at most (several changes in one frame: one call), and
otherwise the route is looked at every half second while anyone listens. Your `fn` is called from AzerothGPS's own timer,
never inside the game's secure code, and in a `pcall`: an error in it doesn't reach AzerothGPS or the other listeners.
`OnRouteChanged(owner, nil)` stops.

```lua
local ok, n, yards = AzerothGPS.RouteToStops(stops, { owner = "MyAddon" })
-- yards is usually nil here: the route is worked out in the background
AzerothGPS.OnRouteChanged("MyAddon", function(what, status)
  if what == "settled" and status.owner == "MyAddon" then
    MyAddon:ShowDistance(status.yards, status.complete)
  elseif what == "cleared" then
    MyAddon:ShowDistance(nil)
  end
end)
```

### ClearRoute(owner, force)

Clears the route when it's yours (`RouteStatus().owner == owner`): `true`. Any other route (the player's own, a
guide's, another addon's) answers `nil, "not_owner"` and stays. With `force = true` AzerothGPS asks the player first,
"<owner> wants to clear your route. Clear it?" with Clear Route and Keep: the answer is `nil, "asking"`, and the
route is cleared only if the player clicks Clear Route (and only if it's still the route it was when asked; a route set
since is never cleared by an old question). `OnRouteChanged` tells you `"cleared"`. A route is never cleared silently
unless it's yours.

Other answers: `nil` and `"no_route"`, `"bad_owner"`, `"bad_options"` (`force` not a boolean), `"prompt_pending"`
(AzerothGPS is already asking the player something: nothing is queued) or `"not_ready"`.

```lua
local ok, why = AzerothGPS.ClearRoute("MyAddon")
if not ok and why == "not_owner" then
  AzerothGPS.ClearRoute("MyAddon", true) -- asks the player
end
```

### The quest filter: ShowOnlyQuests(owner, questIDs), ReleaseFilter(owner), QuestFilter()

`ShowOnlyQuests(owner, questIDs)`: the map shows only those quests' icons and objective areas (and the areas' hover
tooltips), on the GPS map, as the minimap, and in the world map's mode alike. `questIDs` is a list of up to 200
questIDs or one questID; an empty list shows no quests. Called again, it replaces your list. `true` and how many
quests; `nil` and `"bad_owner"`, `"bad_quests"`, `"bad_quest"` (a third value: its index), `"too_many_quests"` or
`"too_many_owners"` (20 owners at once at most).

- **The player's settings win.** Nothing is written to them, and they're applied first: quest icons or quest areas the
  player turned off stay off, and an area the player hid (Shift-click) stays hidden.
- **Only the map.** The route, the Quest Route button, the directions and what counts as being in a quest area are
  as they were.
- **Several owners:** a quest shows when any owner's list has it (their lists are joined). One owner can't hide what
  another one shows.
- `ReleaseFilter(owner)`: your filter gone, the map as the player's settings (and the other owners' filters) say.
  `true` and whether you had one. A /reload ends every filter too.
- `QuestFilter()`: the filter on now, `{ quests = { questID, ... }, owners = { owner, ... } }`, or `nil`.

```lua
AzerothGPS.ShowOnlyQuests("MyAddon", { 783, 7, 33 })
-- later, when your addon's "only these" is turned off:
AzerothGPS.ReleaseFilter("MyAddon")
```

### Rate limits

`RouteToStops` works the whole route out again, so asking every frame (on every `QUEST_LOG_UPDATE`, say) keeps the
game busy. Each owner has its own allowance (calls without an owner share one):

- `RouteToStops`: 5 at once, then one more every 2 seconds.
- `QuestStopsFor`: 10 at once, then one more every half second.

Past it, the call answers `false, "rate_limited", seconds` (the seconds until the next is let through), and nothing
changes. Calls refused for a bad argument, combat or a question already up don't count, nor the same stops asked for
again while they're still the route (answered at once, nothing worked out again; see `RouteToStops`). Wait for `OnRouteChanged` rather than asking again.

## Your options page and Save Now (version 13)

- `AddOptionsPage(owner, title, build)`: a page called `title` in AzerothGPS's options window. After AzerothGPS's own
  pages, each addon gets a section of its own in the list, headed with its name less "AzerothGPS" (`owner`
  "AzerothGPS_Example" or "AzerothGPS Example" -> **Example**), its pages under it in the order added ("General",
  "History"...); the page itself is headed "Example: General".
  `build(ui)` runs once when the window is built, or at once if it's built already; calling again with the same
  `owner` and `title` replaces that page. It runs in `pcall`: an error stays in your page (the window says so in chat). Returns true
  when added. `ui` has the helpers AzerothGPS's own pages use, each placing its control under the last:
  - `ui.header(text, note)`, `ui.note(text)`
  - `ui.check(label, tip, get, set)`
  - `ui.slider(label, min, max, step, fmt, get, set, enabled)`: `fmt` a format (`"%d"`) or a `function(v)` returning
    the text ("7 days", "Always")
  - `ui.button(label, width, onClick)`: returns the button
  - `ui.choice(label, options, get, set, enabled)`: radio buttons, `options = { { value =, text =, tip = }, ... }`
  - `ui.dropdown(label, options, get, set, enabled)` (version 15): the same arguments as `ui.choice`, as a box showing
    the one picked; a click opens the list under it (12 rows at most, the mouse wheel scrolls the rest, each option's
    `tip` on its row), a click on a row picks it, a click anywhere else closes it. Returns the box. For more than a
    few choices, where radio buttons take a row each.
  - `ui.text(getText)`: a line whose text is read again on every refresh
  - `ui.place(frame, height, indent)`: a frame of your own, placed like the rest; `ui.page`: the page's frame

  `get()`, `enabled()` and `getText()` are read again whenever the window refreshes (it opens, a setting changes,
  `RefreshOptions()`), each in `pcall`.
- `RefreshOptions()`: read them all again (your own state changed).
- `ShowOptions(title, owner)`: open the options window at the page `title`: `owner`'s when given (pass yours: "General"
  without an owner is AzerothGPS's own), else one of AzerothGPS's. False when there's no such page.
- `SetUnsaved(owner, count, text)`: the game saves addons' data only at logout, quitting and `/reload`; a crash loses
  what came since. Tell AzerothGPS how many of your things are waiting (`count`; 0 clears it) and your line for the
  tooltip (`text`, e.g. "Example: 3 notes"). Counted only since the map's Save and Dismiss buttons were removed
  (2026-11-17); kept so plugins calling it keep working.
- `SaveNow()`: a `/reload`, which saves every addon's data. Never in combat: false then.

## Looks and arrivals (version 14)

Only how the map looks, never what it does. Each `owner` sets its own look (`nil` takes it away); the look set last
shows, and AzerothGPS's own without any.

- `SetPlayerArrow(owner, look)`: the player's arrow on the map. `look.texture` (a path or file id) pointing up; it's
  turned with the facing as the game's arrow is. `width`, `height` (UI units; 32 by default), `coords = { left, right,
  top, bottom }` (texture coordinates: one frame of a sheet; call again with others to animate), `color = { r, g, b }`
  (a tint).
- `SetRouteLook(owner, look)`: the route. `color = { r, g, b }` (the roads and the legs off them; rides a darker
  shade; a trip of several stops keeps its stops' colors), `rainbow = true` (the rainbow's colors along it, every
  stop's legs), `width` (times the usual, 0.5 to 3), `glow = true` (a wide faint line under it), `dotted = true`
  (every leg dotted). The way back to your body stays red.
- `SetFrameLook(owner, look)`: the window frame (while it's on). `border = { r, g, b }` (a tint over its metal),
  `title = { r, g, b }` (the title bar's color), `text = { r, g, b }` (the title's).
  Version 17: `buttons = { r, g, b }` (the panel buttons') and `close = { r, g, b }` (the close buttons', the X;
  without it, `buttons`): on the map window, and on yours registered with `RegisterLookFrame` (below); not on
  AzerothGPS's options window or popups (since version 19: the player's window options are the map window's). Only panel buttons (UIPanelButtonTemplate: their Left, Middle or
  Center and Right pieces, and their normal, pushed and disabled textures) and close buttons (the frame's
  `CloseButton` or `closeButton`); never icon buttons, nor anything on the map's own layers. Highlights and text
  stay as they are. A color AzerothGPS gives a button by its state is multiplied by yours, not replaced.
  Your colors come out true: each button texture, and the border's pieces for `border`, is grayed first
  (`SetDesaturated(true)`) and then colored, so a green is green over the game's red button art; with no look, the
  game's own art again. A preview of yours matches when it grays the same way.
- `OnArrive(owner, fn)`: `fn(info)` when a stop is reached, in `pcall`: `info = { x, y, cont, name, last, kind }`,
  `last` true for the trip's last stop, `kind` "stop" or "boss" (a boss stop is reached when it dies). `fn = nil`
  stops.

## The title bar (version 15)

- `TitleBarSlot(owner, width)`: a place for a widget of yours on the map window frame's title bar, at its right, left
  of the close button. Returns the slot, a frame `width` UI units wide and 20 high (the title bar's middle is its
  middle), above every part of the frame (its border is at frame level 500), under the logo: parent your widget to it,
  at its level + 1 or more. Calling it again with the same `owner` resizes the same frame; `width = nil` lets it go (it's hidden)
  and returns nil. Several owners' slots go right to left in the order asked.
- The slot shows only while the window frame does and the title bar has room for it: hidden while the frame is off
  (Options > Map window > Window frame), on a map too narrow for it and 50 units of the title, and until the map is built
  (a slot asked for before is placed then), and wherever the client has no window frame. Hook its `OnShow` and `OnHide`
  to put your widget elsewhere meanwhile, and check `IsShown()` when you first place it.
- While a slot shows, the title (the place's name) sits left, right after the logo, and stops before the slots: one
  line, cut short with "..." on a narrow map, never under them. With none, it's centered as before.
- The slot doesn't take the mouse, so dragging the title bar still moves the map; a widget of yours that takes the
  mouse covers that part. It fades with the map's frame while the player moves (the window frame's opacity).
- Also in version 15: `ui.dropdown` for your options pages (above).

## Button colors on your windows (version 17)

- `RegisterLookFrame(frame)`: your own window takes the frame look's `buttons` and `close` colors (above) on its
  panel and close buttons: at once, again at every look change, and each time it's shown (buttons you make after
  registering it are covered then). Kept weakly: a window you let go isn't held. Returns true. Name its X
  `frame.CloseButton` (as PortraitFrameTemplate does) or `frame.closeButton` for the close color.
- `FrameLook()`: the frame look shown, `{ border, title, text, buttons, close }` (each `{ r, g, b }` or nil), a
  copy; nil when there's none.

## Options > Map window's looks and your charms (version 19)

- The player picks the map window's own looks in Options > Map window (the route's color: Options > Map): a celebration on reaching the trip's last stop
  (confetti, fireworks or none), the frame's tint and its buttons' and X's colors, the route in blue or a rainbow, and a
  charm hanging from the logo. A look you set (`SetFrameLook`, `SetRouteLook`) shows over theirs while it's set;
  `FrameLook()` gives the one shown, theirs too. Arrivals (`OnArrive`) still reach you as before.
- `AddCharm(owner, def)`: a charm of yours in that list, after AzerothGPS's own, for the player to pick there. `def =
  { key, name, tip, file, art }`: `file` is your textures' path without the `_<k>x` each ends in (`..._1x`, `_2x`,
  `_3x`: k screen pixels an art pixel, picked by the screen); `art = { w, h, frames, cols, ax, ay, tex }`: the picture's
  cell in art pixels, its frames (a half turn on its string, left to right then down, 1 art pixel apart; drawn mirrored
  for the other half), `cols` frames a row, the point it hangs by (`ax`, `ay` from the cell's top left), and `tex = {
  [1] = { width, height }, [2] = ..., [3] = ... }` your textures' sizes. Or `smooth = k`: one texture, `tex[k]` only,
  scaled to the screen. `scale`: its size, times its art pixels' (0.25 to 4; 1 unless given). Checked as data: false when it isn't well made or its key is one of AzerothGPS's. Called again
  with the same key, it's replaced.

## An import inbox (map data from a tool on the player's PC)

Not a function: a global any loaded file may define, for a tool on the player's PC that has map data for them:

```lua
AzerothGPS_ImportInbox = {
  { made = 1791234567, text = [==[
H 0 2100.0,400.0 name=Peacebloom
P add 0 1790000003 2250.5,230.0 icon=134400 name=Old Tree
]==] },
}
```

- `made`: a whole number of the entry's own (the time it was made works); `text`: AzerothGPS map data, the lines its
  Import and Share window reads (`MapText.lua`'s: roads, walls, pins, herbs, ore, NPCs). `/way` lines aren't taken
  from an inbox: it never changes the route.
- AzerothGPS reads it once every addon is loaded (at login, a `/reload` too), as data only: up to 50 entries, each
  text within the window's limits; anything else is passed over. The entries it hasn't handled are offered to the
  player once, with what they hold; Yes takes them in as the window's Import does (the player's own data, never
  AzerothGPS's), No declines them; unanswered, they're offered again next time.
- Each entry handled is acknowledged in AzerothGPS's saved data (`AzerothGPSDB.importInbox[made] = { at, added =
  { roads, walls, pins, herbs, ore, npcs }, had, rejected, declined }`), written at the next `/reload` or logout: read
  it there and drop those entries from your file.

## The seamless zoom's knobs (version 18, for developer tools)

`SeamKnobs()` returns a table to turn the seamless map's transition levels live (issue #72, for AzerothGPS's private
developer tools, which are never shipped). Nothing changes unless it's called; values aren't saved (a `/reload` is
back to the shipped ones), and the map redraws at once after each change.

- `List()`: `{ { name, value, default, min, max } }`. The names: `SEAM_TERRAIN_ZOOM` (yards: where the
  notches are counted from), `SEAM_SHARP_NOTCHES` (may be negative: the transition starts that many notches sooner),
  `SEAM_ART_NOTCHES`, `SEAM_TILES_NOTCHES`, `SEAM_WORLD_NOTCHES` (wheel notches, fractions too), `ZOOM_STEP` (the
  wheel's notch), `SEAM_WORLD_MARGIN`, `INTERIOR_FEATHER_YD` (yards: the soft edge round a dungeon's or cave's rooms
  over the world art, issue #85); and once the stitched map is loaded its close-up's `minimapFrom`,
  `minimapDeep`, `soften` (a boolean: its `min` is `"boolean"`) and `closeUpFrom` (the most detail zoom the art is
  told on the map: 8, the zones' map whole and sharp; raise it to let the close-up show, issue #90).
- `Get(name)`, `Set(name, value)`: true when set (kept in its range; `nil` sets the shipped value), false for an
  unknown name or the wrong kind of value. `Reset()`: every knob back to the shipped value.
- `Stages()`: `{ artIn = { from, to }, tilesOut = { from, to }, iconsFew, worldZoom }`, yards at the reference size.
- `Reading()`: the blend as last drawn (`zoom`, `ref`, `notch`, `art`, `tiles`, `artOnly`, `seamFar`, `cont`, `x`,
  `y`), or nil before a redraw.
- `Report()`: all of it (the knobs, the stages, the map's size, the reading, the place, the version and build) as one
  block of text to copy.
