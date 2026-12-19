# Changelog

Each version's section is its release notes (GitHub and CurseForge).

## 1.4.17

This one brings new files, so restart the game fully after updating instead of just doing a /reload.

### New

- Quest Route can also take you to quests you can pick up now: turn on "Include quests to pick up" in its menu (needs Questie).
- Routes keep away from more of the other faction's guards: data volunteers now find the guards that would flag you for PvP where our maps had none.

### Changed

- Walking routes steer around packs of enemies and no longer bend for a single enemy at your level.

### Fixed

- While a route is recalculated, the arrow keeps pointing and the route line stays bright instead of fading, and cutting a corner no longer recalculates it.

## 1.4.16

This one brings a new file, so restart the game fully after updating instead of just doing a /reload.

### New

- Quest Route menu: Turn-ins and Objectives open their own options, with "Add new quests to the current quest route" and "Add turn-ins to the current quest route" (on by default): new quests and turn-ins slot into the route you're on.
- Quick Search gets Ctrl+S when nothing else uses it. What's New and Options can put it on Ctrl+S instead of Toggle Sound, or on any key, and a map menu tip names the key.
- Each map window (the GPS map, the extra map window and the minimap) keeps its own map layers.
- Data volunteers now spot cave entrances the map doesn't know yet, and new ones are added in later updates.

### Added

- Data volunteers found 62 more enemies for the search, 2 dungeon ways in and 6 other-faction NPCs where routes now keep off.
- Search knows 102 more spots of known NPCs and 12 more places found by data volunteers.

### Changed

- The quest turn-in "?" on the map looks like the game's own: bolder and rounder, bright yellow-gold in a thin dark outline.

### Fixed

- Walking routes keep out of the aggro range of enemy camps near your level, going round them when that's only a little longer.
- Other addons' map icons, like Questie's, now show on the extra map window too.
- Riverglades: standing on the ground above the cave by the Twilight camp no longer shows the cave's map as if you were inside it.
- With a fall spell (Slow Fall, Levitate) or expert jumping on, the quick route shows up first too, instead of half a minute of "Working out the route...".
- Finishing a quest you're routing to (Route Here, a quest double-clicked) no longer starts a whole Quest Route with "Quest route: reroute by itself" on; that only remakes a Quest Route you started.
- Talking to an NPC in a dungeon and picking a choice, like starting the Disciple of Naralex's escort in Wailing Caverns, no longer causes a Lua error.

## 1.4.15.1

### Fixed

- Questie's map icons show on the GPS map again with Questie 12.21.
- The first route after a login or /reload no longer says "No way there found" while it loads; it says it's working out the route and starts on its own.

## 1.4.15

### New

- Routes show up sooner: a quick route appears first and the arrow follows it while the map looks for a faster one, which takes over only when it's clearly faster.
- Map Layers: "Quest turn-ins (?)" shows or hides our "?" marks, with Questie installed or not (off by default with Questie).

### Added

- Data volunteers found 76 more enemies for the search, 1 dungeon way in and 21 other-faction NPCs where routes now keep off.
- Search knows 4 more NPCs, 221 more spots of known NPCs and 21 more places found by data volunteers.

### Fixed

- Blackrock Mountain: walking up from Blackrock Depths through Forgewright's Tomb, the route keeps your floor instead of staying on the Molten Span below and turning you back.
- Blackrock Mountain: stepping from the Molten Span straight onto Forgewright's Tomb's ramp, the route now follows you up it too.
- Ironforge: walking back up from the way down to the Hall of Thanes, the route follows the winding path instead of a shortcut straight up through the rock.
- The quest turn-in "?" on the map is sharp at every icon size instead of blurry (log out and back in after updating to see it).

## 1.4.14

### Added

- Data volunteers found one more dungeon way in.

### Fixed

- Smoother map: the enemy and elite areas make far less work for the game's memory cleanup each frame.
- No stutter the first time you talk to an NPC in a capital each session.
- No hitch the first time the map's search looks through what vendors sell.
- On a first install, the map's tips wait until the setup is done or skipped.
- With the Collector app and more than one game account, each account's upload reminder goes by its own uploads.
- The boat timer from Steamwheedle Port to Riverglades is no longer way off, and the Stormwind Harbor and Zephras Isle timers are closer too.
- An elite seen in many places along its patrol, like Ghostmaw in Riverglades, is now one area to avoid instead of a string of circles.

## 1.4.13.1

### Fixed

- With DaylightUI, the GPS minimap sits centered in its minimap panel, and its buttons stay on top.
- A new character's first login shows the setup after the intro cinematic, and closing the setup no longer causes an arrow error.

## 1.4.13

This one brings a new file, so restart the game fully after updating instead of just doing a /reload.

### New

- Raid maps: Onyxia's Lair, Zul'Gurub, Molten Core, Blackwing Lair, both Ahn'Qiraj raids and Naxxramas show the game's own map inside.
- Options > Map icons: a "Quest area fill opacity" slider (20% by default).
- Routes take the Transpolyporter between Booty Bay and Gnomeregan when you carry the Goblin Transponder and it's faster.
- Routes into Blackwing Lair take the Orb of Command once you've done Blackhand's Command.
- Routes use WoW Forever's Gnomish Transporter trinket to Gadgetzan when you wear it and it has charges.

### Added

- Data volunteers found 715 more enemies for the search, 5 dungeon ways in and 44 other-faction NPCs where routes now keep off.
- Search knows 62 more NPCs, 1457 more spots of known NPCs and 172 more places found by data volunteers.

### Changed

- With Colorized Quest Areas installed, it draws the quest areas and AzerothGPS draws none of its own; right-click one for the quest's details or Shift-click to hide it.
- Quest areas are filled at 20% opacity (was 10%), so they're easier to see.
- Routes also keep out of elite enemy areas that players found in the game.
- Inside a dungeon or raid, right-click the map to see the zone outside with its entrance; Back to Your Position returns.
- Smoother first map draw near buildings and capitals.

### Fixed

- Routes into Molten Core go through Blackrock Depths until you're attuned, instead of to the window that won't let you in.
- Routes into Onyxia's Lair, Blackwing Lair and Naxxramas say when you're missing the item or quest the way in asks for.
- Flying to Freewind Post for the top of the Great Lift no longer says to fly back to Camp Taurajo.
- Smoother opening of the world map with enemy and elite areas on it.
- Data volunteers: walking through a dungeon's or raid's door, underwater ones too, is noted even after casting a spell on the way in.
- Inside a dungeon, the elite and enemy areas from outside no longer stay stuck on the screen while you pan its map.
- The map no longer flickers black for a frame around a cave's map (such as the Defias Hideout's) while you stand or walk slowly.
- Find Herbs and Ore on a non-English client lists each herb and vein once, by its name in your language, with the right skill for each.
- A dungeon's dotted way no longer goes back to a boss fought earlier with another (Uldaman, Blackrock Depths, Scholomance and others).
- Searching "food", "drink" or "water" lists every friendly innkeeper and vendor selling them, nearest first.
- On a flight, boat or zeppelin the route on from where it lands draws without flickering, and the directions move straight on when you land.
- Yes/No questions with a long list of towns grow to fit their text instead of running behind the buttons.
- With Slow Fall or Levitate, routes off Thunder Bluff's rises jump off the nearest edge instead of going back to a lift.

## 1.4.12

### New

- Options > Performance: Smooth, Balanced and Fast presets at the top, replacing Use Low-End Settings (Balanced is the same as before).
- Options > Performance: new sliders for how much of each frame route work, road loading and map outlines may take, and how often the map and minimap refresh, each saying what it trades.
- Options > Performance: "Ease off when the frame rate drops" (off by default) gives background work smaller slices while the game runs slowly.

### Changed

- Smoother frames with the map as the minimap: the square's second map no longer works out routes alongside the first, which doubled the route work in each frame.
- Route parts on another level (outside while you're underground or in a city level, or the other way round) are drawn solid and faded instead of thin and dotted.
- Smoother first map draw after logging in or opening a list: the road and enemy-area data it needs is loaded between frames.
- Smoother frames: the map's icons no longer do work every frame unless a dock's countdown tooltip is up.
- Smoother frames: standing still, the map no longer moves its layers into the place they already are every frame.
- Quest areas: every quest's areas get a color of their own (the same colors as Colorized Quest Areas; a quest on your route takes its raid icon's color), and for a quest with more than one area the route goes to whichever is nearest, not the quest icon.
- Smoother frames while a route is worked out: checking a route for water no longer makes throwaway data at every step, so the game pauses less often to clean up.
- Smoother frames while a route is worked out: finding the roads nearest each stop makes about a third less throwaway data.
- Smoother frames after a level up or a death: rebuilding the road network in the background makes about half as much throwaway data.
- Smoother frames while a route is worked out: reading the world grid for a new area makes far less throwaway data.
- Smoother frames while a route is worked out: reading the ground's heights for a new area, and setting up walls, now pause between frames instead of running in one go.
- Smoother walking on long routes into a capital: the regular route check no longer causes a hitch every few seconds.
- Smoother walking on long routes: when the route is checked again, its longest steps now pause between frames.
- Smoother walking in Ironforge and other capitals: working out a route to a stop on another floor no longer causes a hitch.
- No stutter when the map's outline is redrawn, such as after leaving a dungeon.
- Smoother flying and riding with enemy and elite areas on the map: the areas ahead are worked out between frames.
- No hitch after landing from a flight while the route ahead is worked out again past zones too high for you.
- No hitch the first time a route is worked out through a detailed spot like a camp or town with ledges to drop from.

### Fixed

- Setting several stops at once (a saved route or an import) no longer freezes the game for a second or more.
- Smoother frames after a death or a level-up while the routes are worked out again for your new side.
- Undercity: no more stutter every few seconds standing still with the map open where the floors overlap.
- No stutter after login while the lava on the map is read.
- No stutter a few seconds after login while the size of your saved data is checked.
- Smoother login and /reload: the map no longer stutters on its first draw while walls and wall erasers load.
- No stutter on entering a dungeon while its usual way through is worked out.
- Quest areas no longer come out cut off by a straight edge when found late (traced only near you).
- Fewer hitches while a route is worked out to or from an elite area.
- No more hitch the moment a new route appears; its slope shading and height profile fill in over the next moments.
- No stutter after login or after gathering a node while your saved herbs and ore are sorted for the map.
- No stutter just after login while the map's square is readied for opening.
- Options opens without a stutter the first time: it is readied in the background after login.
- Less stutter just after login while the map's square is drawn ahead for opening.
- Smoother walking on a long route: the map's redraws spend less time on the route's red stretches through enemy towns.
- Quest routes: no more CPU spike after each kill, and no hitch when a quest area is redrawn after an objective is done.
- Smoother walking on a long route: the map no longer re-reads the whole route each time you take a step along it.
- Smoother walking on a long route: the next turns in the map's directions and the arrow window are kept up without redoing the whole walk every few steps.
- Growing the map out of the minimap and back with a route is smoother: the route line no longer gets rebuilt in the same frames.
- Undercity: no more hitch when the map that replaces your minimap grows or shrinks; big city maps now draw over a few frames.
- No stutter every several seconds while walking a long route, as the route is checked again.
- Fewer hitches walking in Ironforge and other big indoor maps.
- Undercity: the map no longer flickers black around the city when it grows, shrinks or redraws as you walk.
- Smoother walking on a long route while it is checked again in the background.
- The route line costs less to draw while you walk a long route.
- Smoother flights: the map no longer stutters on every redraw while you're on a flight path.
- Memory use no longer climbs to hundreds of MB over a long session; unused memory is given back in small steps (not during fights).
- Fewer hitches while the road network is rebuilt after you die or level up, for example on a corpse run.
- No hitch every 50 yards while the route checks for flight paths to learn along the way (seen in Thunder Bluff).
- While you walk, the route line already drawn is moved with the map instead of drawn again.
- No hitch stepping off a boat when the next stretch of the route crosses water.
- No hitch on the map right after a level-up.
- Smoother farming loops and vendor routes: checking for enemy towns along the way is much quicker.
- No hitch when a route worked out in the background is taken up: it waits for a frame with time to spare.
- Fewer hitches while routes are rebuilt after you die or level up.
- Smoother map panning with herbs or ore picked in Find Herbs and Ore: the map no longer looks through every node each time it's drawn.
- Smoother walking into Ironforge and other cities under a mountain while a route is worked out.
- No hitch on the first map draw after logging in or picking herbs or ore in Find Herbs and Ore.
- Smoother opening of the GPS in the world map: city locations are no longer worked out again on every redraw.
- Smoother first map draw of a new route: cave entrances are worked out in the background.
- A new route's line is drawn in over a few frames instead of all at once, so opening the world map with a route doesn't hitch.
- Walking a route with many stops is smoother: the directions' steps are worked out once a frame, not three times.
- Smoother flying and riding with enemy and elite areas on the map, and on opening the world map: the areas are worked out between frames.

## 1.4.11

This one brings new files, so restart the game fully after updating instead of just doing a /reload.

### New

- Farming routes: right-click Draw a Farming Area to farm a whole zone; pick the items and how many of each (All by default, every node in the zone); only what you gather counts, an item's nodes leave the loop once you have enough, and it offers to end when you have them all.
- Farming routes: a progress bar under the listed stops (in the arrow's directions too) shows your place in the loop, the nodes you gathered, how many an hour and the time for one whole lap.
- Farming routes: the map draws the whole loop (Show the whole farming loop, in Map icons) and, while you farm, only the loop's nodes, each with its icon and a gold ring; nodes you reached leave the map until they respawn.
- Farming routes: paths follow the ground round cliffs, walls and water and into and out of caves, never a straight line over a cliff; a path still being worked out is dashed, then turns solid.
- Farming routes: the loop backtracks less, leaves out nodes in the other faction's towns, avoided elite areas and zones too high for you, and swaps a node found gone for another; a node you gather early goes to the end of the lap.
- Farming routes: choose how long nodes you gathered are skipped (5 to 30 minutes) (idea from Gathering Guide Forever by cjber).
- Farming routes: starting a loop and reaching a node don't hitch; while paths are worked out, the directions say "Working out the route... 12 of 38 nodes".
- The tutorial (Options > Help) covers farming: the progress bar, farming a whole zone and the respawn time.
- Route parts inside caves and buildings fade until you go in (and outside parts fade while you're inside); herbs and ore follow the same rule.
- Mailboxes: search "mailbox" to route to the nearest one, and show them on the map and minimap (Mailboxes in Map Layers, Places).
- Banks in Booty Bay, Ratchet, Gadgetzan, Everlook and Powderfuse Port show on the map with the City locations, and the search finds them.
- Map tips: a tip's more popup has an Open Settings button that takes you to that setting in Options.
- Map tips: a Next Tip button in a tip's more popup goes on to the next tip.
- Map layouts: save two sizes and places for the map (a big one and a small one in a corner, say) and swap with Switch Map Layout: a key binding, right-click All Options in the map menu, a controller button, or /agps layout.
- Leveling guides: a step to cast a teleport or portal (or use a teleport item) shows its icon with the step.
- Leveling guides: steps to cast any spell or use any item (a campfire, a quest item) show its icon too.
- Search Places: Up and Down (or the D-pad) go on past the shown rows to further matches, nearest first; the mouse wheel scrolls the list, and "9 of 30" shows where you are.
- Setup now starts with a choice: Minimal or Recommended.
- Spell jumps work inside the small walk grids too: towns like Thorium Point, Dalaran and Shadowglen, and building interiors, take a ledge with Slow Fall or Levitate instead of the long way round.

### Changed

- Export Debug Log lists why the route was last worked out again (off the route, another floor, a faster way, a stop reached and more), up to 200 times, kept between sessions.
- Hide the map and Hide the direction arrow in combat fade them out as a fight starts and back in after it, instead of a sudden blink.
- Buttons and +/- toggles share one look across every window: the gold buttons from the setup, and a plain yellow + or - that turns white under the mouse.
- Map tips stay clear of Confirm Route, wrapping a long tip to two lines instead of cutting it off.
- Long stop lists scroll with the mouse wheel instead of running off the map.
- Routes can jump into deep water from a height, with no fall damage and no Slow Fall needed ("Jump into the water"); not while you walk on water.
- Routes go around lava (Searing Gorge, Burning Steppes, Blackrock Mountain and anywhere else) instead of walking through it.
- Floors in buildings, caves and capitals: more height readings from range-check items you don't carry, where the game allows it, and none in combat.
- Setup: real pictures for Minimal and Recommended, no more empty picture boxes, shorter cards, plainer leveling guide choices (worded the same in Options > Routing), and no Quest Route step (its settings stay in Options > Routing).
- NPC spots from volunteers are more precise.
- Herbs and ore down in caves show at half opacity on the map, world map and minimap, so you can tell them from the ones up top.

### Fixed

- The "?" over the minimap logo no longer stays lit with no question to answer, and clicking the logo while it shows brings the question up.
- The map's hover labels (elite areas, enemy towns, quest areas, zones, jumps and swims) no longer show on top of popups and other windows.
- Guide steps that say to target an NPC with nothing to say (a Lazy Peon, Narm Faulk, a Deathguard or Mountaineer) now find that NPC for the Target button.
- RestedXP steps that name an NPC to target now target that NPC, not whoever stands nearest the step (Craven Drok, not Mirket, in Orgrimmar), and use NPCs you have talked to.
- Booty Bay: the faint line shown while a route is worked out no longer draws a swim across the town or a height strip.
- Caves: routes no longer cut through cave walls, a route from inside a cave leaves by its entrance, and a stop on a cave wall moves onto the floor.
- Debug log and /agps debug perf: background work now shows its time across frames, with the frame count and longest slice, so it no longer reads like a freeze.
- A route that stayed on "Working out the route..." behind stuck background work now settles without a /reload.
- After a jump the route planned, your floor is the one you landed on right away (Blackrock Mountain's floors over floors), no more guessing a floor in between.
- Sharing a map pin or a stop in chat sends its zone and coordinates too, so it's never just "Map Pin Location"; AzerothGPS users can click them to add a stop.
- A character the game gave no realm name for keeps its flight paths, flight times and options, saved with your other characters (nothing old is removed).
- Fewer route flips in caves with passages over passages: your floor is now told by the path you just walked, also right after a login, a /reload or a teleport.
- On a bridge or cliff over the water, the steps start with the walk to the jump, not "Swim" before you've jumped.
- Quest routes: finishing a quest no longer drops your frame rate while the route is made again with its turn-in.

## 1.4.10.1

### Fixed

- Walking a route in a capital (Orgrimmar and the others with the city grid) no longer stutters every second or so.
- "Reopen following me" works without a route: a map you panned or browsed reopens following you.

## 1.4.10

For WoW Forever client 1.60.1 (interface 16001), build 71346: the map data is updated for it. This one brings new files, so restart the game fully after updating instead of just doing a /reload.

### New

- Right-click a quest's area or objective icon on the map for its quest text in a small panel you can scroll and move; Shift-click the area to hide it.
- Data volunteers found 451 more enemies for the search, 2 portals, 1 dungeon way in and 49 other-faction NPCs where routes now keep off.
- Search knows 60 more NPCs, 661 more spots of known NPCs and 62 more places found by data volunteers.
- Draw a No-Go Area (map menu, Map Layers, Route): routes keep out of the places you draw; right-click an area's edge to remove it.
- Without TomTom installed, guides and addons that set TomTom waypoints add stops to your route.
- Saved Routes: save your route under a name, then load, rename or delete it from a list (Map Layers > Route, or /agps routes).
- Guidelime Route and Dugi Route: follow each step of your Guidelime or Dugi guide, as with the other leveling guides.
- With more than one guide addon installed, pick which one the route follows: its button on the map menu, or Options > Routing.
- Kaliel's Tracker: right-click a quest for Route Here.
- Report a Problem: Mark the Map drops up to 20 marks (road missing, wall here, and more) that go with your report.
- Report a Problem is open to everyone: a volunteer online passes your report on, or copy it to our feedback page.
- Turn boats, zeppelins or the Deeprun Tram off for all routes, and a "Permanent items only" option for teleports (Options > Routing).
- New option: Fly instead of a long walk lets a flight win when it is a few minutes slower than walking (Options > Routing).
- Companion addons can show your route's length, clear a route they set (yours only after asking you), and show only their quests on the map.
- Route to a party member: right-click or double-click their icon on the map (or /agps routeto), and the route follows them as they move.
- The tutorial (Options > Help) covers Saved Routes, No-Go Areas, the quest info panel, routing to a party member, map menu tips and Icon stack.
- Tips: opening the map menu shows a one-line tip about a feature; click it for more, or its X to turn tips off (Options > Map).

### Changed

- Tooltips show every click, drag and controller hint (Shift-click, Right-click, Double-click and more) in the same light blue as the map's quest tooltips.
- Find Herbs and Ore lists node variants that give the same thing at the same skill (like Ooze Covered Rich Thorium Vein) under one name, with their counts added up.
- Quick Find and Search Places pick the nearest service by travel time, not straight-line distance, and point out a better trainer or a vendor that also repairs close by.
- Routes go round enemy camps far above your level, and lean a little away from camps at your level (less the more you favor shortcuts).
- While you follow a route, the whole trip is checked again every few seconds and switches only when another way is clearly faster (a tenth of the trip left, or 30 seconds).
- While a route is still being worked out, the arrow already follows the rough path along the ways you can walk, instead of waiting.
- Report a Problem now includes AzerothGPS's memory and CPU use, and its errors from earlier sessions.
- Routes use mage teleports, spell jumps and water walking without the reagent when the game doesn't ask for one (Legacy System).
- Smoother frames while routes, map outlines and quest areas are worked out at the same time, and less memory kept once routing is idle.
- Trips with flights, boats and portals are worked out faster.
- Trip planning knows the real walking distance between flight masters, docks and portals, so it picks better flights and boats.
- New Map Layers option "Icon stack" (off by default): icons that would cover each other stack into one icon with a count in its corner (hover lists them, click zooms in), and a few close together in a town spread apart.
- The Eastern Plaguelands towers and a few other places no longer show their map icon several times over.
- A placed destination's route starts by itself after 2 seconds instead of 5.

### Fixed

- Guide routes no longer stay on the last step's target for a step with no place: a hearth step says "Use your Hearthstone" (or routes home while it's on cooldown), "Fly to" goes to the flight master, and train or craft steps show their text.
- The route line stays smooth when you zoom out on a long route: no gaps at turns, even dashes, crisp width.
- No more "AzerothGPS tried to call the protected function" error when turning in a quest during a fight with a route to the quest giver.
- Typing in Search Places no longer stutters the game while a route is running.
- No more stutter at login, when routes start, entering capitals, or opening the map.
- Windows opened from the map now close with the map instead of jumping to the screen's corner.
- The quest panel and quest areas show on the game's world map too, with or without the GPS map in it.
- RestedXP Route (and the other guide routes) no longer stays on an old step when the guide also sets TomTom waypoints.
- Elite and enemy areas stay put on the map as you move, instead of changing shape.
- Better German wording in the herb and ore finder, and counts grouped the way your language writes them (2.155).
- Enemy territory follows where other-faction NPCs really stand on WoW Forever (Talen at the Zoram Strand, and more as players find them).
- From the west side of Orgrimmar, routes to Ashenvale leave by the west gate, not round by the main gate.
- "Risk enemy territory?" says the real time the shortcut saves, not the route planner's weighted estimate.
- Camp Taurajo: routes leave the tents by their doors, not through the walls.
- Booty Bay: routes to Gringer and Krazek climb to their platform instead of ending on the floor under them.
- Roguefeather Den (Thousand Needles): routes out follow the tunnel to its opening instead of going straight through the rock.
- Russian, Brazilian Portuguese, Traditional Chinese, Mexican Spanish and Korean text now uses the game's own words for banker, stable master, auctioneer and innkeeper.
- A steep hillside walked down is no longer drawn as a jump coil or called "Jump down here" (Silverpine and elsewhere).
- Saved Routes offers the last stop's place or NPC name, not a leveling guide step's text.
- Collectors using the AzerothGPS Collector app no longer get the upload reminder at login after the app has sent their data.
- With the GPS map in the game's world map, that window can be resized from its bottom-right corner again (the grip no longer hides under the quest log button).
- With the GPS map in the game's world map, its window no longer flickers between two sizes or slows the game when another addon (such as Spoken Places) or the game sizes it.

## 1.4.9.3

### Fixed

- Routing pauses in dungeons and raids when your stop is outside, and resumes when you leave.

## 1.4.9.2

### Fixed

- Fewer stutters on a flight, and when learning a new flight path.

## 1.4.9.1

### Fixed

- Fewer stutters while following a leveling guide (RestedXP, Zygor and others).
- Fewer stutters when another addon asks for the same route over and over.

## 1.4.9

### New

- Arrow tattoo: ink a Horde or Alliance emblem on the 3D arrow (Options > Directions).
- Route color can match each stop's raid icon (the new default), or be pink, black or rainbow for the first stop or all stops.
- Choose which raid icon your first stop gets.
- Right-click any map menu button for just its own settings, and a new All Options button in the menu.
- With a controller, the map menu button can be picked in the open menu: X on it opens the map view settings.
- Right-click Draw a Farming Area to route every herb or ore node in the zone.
- New option: farming routes skip nodes you reached in the last 10 minutes.
- Collectors get a reminder to upload their data before it expires.
- Players not volunteering get a short login reminder that they can opt in any time.
- Data volunteers found 592 more enemies for the search.
- Search knows 8 more NPCs, 691 more spots of known NPCs and 61 more places found by data volunteers.

### Changed

- Stops keep their map icon, with a small green check in the corner.
- Collected data is now kept 14 days before it expires.
- Map icon size is now on Map Layers.

### Fixed

- A map menu button's settings close on a left-click anywhere on the map or its buttons, and with the map.
- Right-clicking a button in a map layer group opens its settings instead of closing the group.
- No more Lua error from the map menu when a button group closed as the map was laid out again.
- Routes now go around buildings and in by the doors in Tarren Mill, Goldshire, Cenarion Hold, Everlook, Ratchet and three Mulgore and Barrens camps.
- Routes no longer cut through walls out of walled keeps and forts, such as Durnholde Keep.
- Routes no longer climb a wall, cliff or ledge in one step; they take the ramp or the path.
- Wildhammer Keep: the directions now say "Take the stairs up" on the keep's stairs.
- Orgrimmar's Cleft of Shadow: routes from there show again, as a solid line.
- Quest areas on the GPS map show in the right place as soon as it opens.
- Dungeon quests now route to the dungeon entrance.
- Drawing a farming area now says when Available hides every node in it.
- Search results can always be clicked again (no /reload needed).
- The Target button no longer errors when clicked in combat.

## 1.4.8

### New

- Search finds 314 more WoW Forever enemies and the City of Dalaran dungeon's entrance, found by data volunteers.
- Options > Map icons: show or hide the city icons, and set the size of the city and flight master icons.
- Options > Map icons: set the opacity of the herb and ore icons.
- Data volunteers' finds can now add WoW Forever's own enemies, Zephras Isle crafting stations, portals, dungeon entrances and flight masters.
- Search knows 325 more spots of known NPCs and 88 more places found by data volunteers.
- Data volunteers also note an NPC's title, faction and services, what a vendor sells, and the quests it offers, so new NPCs arrive with their services and vendors' wares can be searched.
- A Scanner's problem reports now reach us through a Collector nearby.
- Data volunteers share the boat and zeppelin departures they see, so everyone's timers stay on time without riding.

### Fixed

- Search shows each enemy camp's own levels: Riverglades' Murloc Warriors no longer read 15-41.
- The Reload UI, Target and hearthstone/teleport buttons no longer fail with "Cannot anchor protected frames to regions" on the current client.
- Routes such as Thunder Bluff to Thousand Needles no longer flip between walking and taking boats at each update.
- Routes no longer turn around when you walk under a bridge or walkway, such as Orgrimmar's Drag and Cleft of Shadow, or beside the Grom'gol zeppelin tower.
- Data volunteers whose chat channels moved down in 1.4.7 join the volunteers' channel again, and General is back at /1.
- With the GPS map in the game's world map, the Quest Route button's right-click icons now light up and can be clicked again.

## 1.4.7.1

### Fixed

- Data volunteering is now off until you choose to join, and its hidden chat channel no longer takes /1.
- No more Lua error when a route update is sent to a player with a surname.

## 1.4.7

### New

- Options > Directions: the arrow can point straight at the next stop instead of along the route (off by default).
- The 3D arrow tilts up or down when stairs or another floor are just ahead (Options > Directions).
- With Slow Fall or a similar spell, routes can jump down sheer drops like Stonewrought Dam's north face.

### Changed

- Map styles: World Map and No Spoiler Map are gone (a map set to either uses OpenMap), and No Map is now No Change.
- No Change shows the inside map of the building or cave you're in or hovering over; turn it off with "Show building insides" (Options > Map).
- No Change leaves the game's own world map as it is, with its own zoom and clicks; double-click still sets a stop.
- Caves, city icons, docks, dungeon entrances and place names show from a zone's view out to a few zones across, not on continent or world views.
- In the game's world map, Confirm Route and Clear Route sit just above the coordinates line, as in the GPS window.
- Data volunteers: Collectors share what they collect with each other, and NPCs AzerothGPS already knows are skipped.
- Data volunteers' notes are cleared after a week or once handed on.

### Fixed

- Data volunteers nearby are heard within seconds of a login or reload.
- Long play sessions as a data volunteer no longer use more and more memory.
- Smoother frame rate while you move with the world map open and zoomed out.
- Routes into and out of buildings like Goldshire's inn say "Go into the building" and "Leave the building" again.
- Zeppelin towers: routes take the spiral stairs, and "Take the stairs down" counts down until the bottom.
- On a steep slope, routes no longer start by climbing the cliff above you (Sun Rock Retreat).
- Boat and zeppelin timers stay on time: each round trip fine-tunes them.
- Routes to Dalaran's skyship dock go up to the platform, not to the ground under it.
- Some long routes, like Stonewrought Dam to Menethil Harbor, are found again.

## 1.4.6.2

### Fixed

- Fixed chat filling with "No player named ... is currently playing" when a volunteer logs off.

### Removed

- Removed the player icons and the option to let other players see you use AzerothGPS.

## 1.4.6.1

### Fixed

- Fixed stutters when other AzerothGPS players hand you their finds.

## 1.4.6

### Added

- Help improve AzerothGPS (optional, chosen in the setup or Options > General): as a Scanner or Collector, AzerothGPS notes the NPCs, objects, rares, bosses and portals you see, so new spots reach everyone in later versions. Never players, chat or your finds.
- Report a Problem: a "?" button opens AzerothGPS's own window to describe a wrong route or place, and shows exactly what is sent.
- With Questie installed, NPCs our data lacks are found from Questie's.
- A small AzerothGPS icon shows beside other AzerothGPS players' names on nameplates, the target frame and tooltips (Options > General), and a notice once a session when a newer AzerothGPS is out.
- With Is This Elwynn? installed, taking off on a flight offers a round for 10 seconds: Play starts one round with bots on normal (Options > Keys and buttons).
- Search finds libraries, nearest first: where to turn in library books in Undercity and Stormwind.

### Changed

- A quest area hidden with Shift-click no longer counts as being in the quest area: routes and directions carry on as if you were outside it, and it shows no tooltip on the map or minimap.
- Arriving at a flight master or a boat's dock, the arrow stays blue and still instead of spinning while you stand next to it.

### Fixed

- Palisades with gaps between their stakes and low fences (iron railings, low stone walls) are walls everywhere: routes go round to a gate.
- Inside Hammerfall and the other towns mapped in fine detail, routes go round palisades and fences to a gate instead of through them.
- Walks where a road ends by a wall, or into a building, go round the wall too (Lakeshire, Zoram'gar Outpost, Shadowprey Village, Razor Hill).
- Routes no longer climb over palisades that wind round a whole town, such as Hammerfall's from the west; they go round to a gate.
- No more CPU spikes and freezes after logging in: road data loads a little each frame, and the directions show "Loading roads 42%" until it is ready.
- No more hitches the first time a route goes into a town or building, such as Hammerfall or Thandol Span.
- Routes no longer swim across the open sea, such as from Menethil Harbor to Southshore.
- Path Color's list can be clicked again.
- A stop at an NPC upstairs in a town's building (Brill's and Goldshire's inns) stays upstairs instead of moving outside.
- A stop at Orgrimmar's west gate from outside the city goes in by the west gate, not round by the main gate and through the city.

## 1.4.5

### Changed

- Leveling guide routes (RestedXP, Zygor and the others) no longer turn on by themselves: click the guide's button on the map, or pick it in the setup.
- Shift-click a quest objective icon on the map to hide that quest's area, and again to show it (Options > Map icons).
- Options > Map: "Show the crosshair and Confirm Route button"; in the world map the crosshair now shows only after you drag the map.
- Search finds anvils, forges, cooking fires (campfires too) and moonwells, nearest first; crafters get Anvil, Forge and Cooking Fire in Quick Find.
- Choose Icon: search by a spell's or item's name ("water shield") or part of an icon's name, and see each icon's name.
- Options > Routing > Leveling guides: route up to 3 guide steps ahead (RestedXP, Zygor; OpenXP one ahead). Off by default.
- The first-run setup is now a short guide through the main options, set up live: the arrow and directions to place, the center map to set up while it shows, and Quest Route's settings. Its buttons have a new gold look.
- Options > Map > Center map: pick its look from two pictures, no map art or faint map art.
- Spell jumps can now use the Ultralight Goblin Glider from your bags (Engineering 250), like Gliding on Air.
- A bigger center map now shows more of the map around you at the same scale, like resizing the GPS map, instead of zooming in; Center map zoom sets the scale, and the size goes up to 100%.
- As a ghost, the run back to your body now always takes the shortest way, ignoring roads and enemy areas.
- Following a leveling guide on a kill or collect step, inside the quest's area the arrow turns blue with the quest "!" and says "In the quest area" instead of rerouting each time the guide moves its waypoint; leaving the area routes again at once.

### Fixed

- Picking Quest Route, another guide's route or a place on the map always takes over from a leveling guide's route, such as Zygor's.
- Quest Route: "About to turn gray first" removed; Lowest level first stays.
- Leveling guide routes (RestedXP, Zygor and the others) no longer turn themselves off: they stay on until you set another route or turn them off, and say "Waiting for the guide's next step" when a step has no place to go.
- 31 more towns' fences and gates are followed (Northshire, Stonard, Auberdine, Aerie Peak, Grom'gol, Feathermoon and others): routes go round to their gates.
- Brill: routes go round its town hall, inn and houses instead of through their walls, and in by their doors.
- Blackwing Lair's stop is at the Orb of Command's height, not far below it.
- Removing a swim from the route now works in cities too (Stormwind's canals, Darnassus's lake): the route goes round.
- Search Places opens over the map and takes your typing, also with other addons (like Leatrix Plus) loaded.
- Options > Keys and buttons: a search moved onto the map shows in Where each one goes, and the page below moves to fit.
- Dropdown lists (like a search button's Where) open over their whole window, border included, also with the map opened out.
- The map menu closes again after 20 seconds untouched when a controller is connected but you use the mouse.
- With the GPS map in the game's world map, the game's and other addons' icons no longer stay shifted off the map after standing still.
- With Questie installed, our quest turn-in "?" no longer shows twice beside Questie's on the world map and minimap.
- Stepping off a lift down into Undercity, routes start on the floor you're on at once, not the lower ring.
- Routes in Booty Bay now take its stairs and walkways, such as from the inn up to the flight master, instead of looping round the docks.
- Routes into many towns and camps (such as Thelsamar, Southshore, Menethil Harbor, Camp Taurajo, Astranaar, Darkshire, Kharanos and Kargath) follow their buildings and paths more closely.
- Routes to the Deadmines follow the way down from Moonbrook to its entrance more closely.
- After a level up or a death, routes no longer wait on "Working out the route..." while the roads are worked out again.
- A leveling guide's step inside its quest's area that no way can reach (such as a building's inside) now routes to the edge of the quest area instead of staying on "No way found yet".
- Opening the GPS map out of the minimap square no longer stutters.
- Opening and redrawing the GPS map no longer stutters when you've saved thousands of herb and ore spots.
- The GPS map's herb, ore and other icons are no longer set up again on every redraw, so opening and moving the map stutters less with many icons in view.
- Swimming under a bridge, such as the rope bridges at Darkcloud Pinnacle in Thousand Needles, routes now start in the water instead of up on the bridge.
- Routes to and from Highperch in Thousand Needles now take the slope up from the canyon and settle, and a route that still can't be worked out says "No way found yet" instead of a faded line for good.
- After landing on a high flight master, such as Thunder Bluff's, the route walks across from the tower instead of heading down off the bluff and around.
- Leveling guide steps at an NPC now route to that NPC's spot and floor.
- In Options, a collapsed section's dropdowns no longer show over the sections below it.
- The center map no longer draws quest areas over the whole map; quest icons still show on it.
- Turning with a big center map no longer stutters every couple of seconds.
- The center map turns more smoothly, at any size.
- The map no longer freezes for a moment while you walk with the floor picker, the height profile or a swim on your route, such as in the Defias Hideout.
- A road you recorded that ends beside a building no longer sends the route to an NPC inside straight through its wall.
- Roads: new roads in Burning Steppes.

## 1.4.4.2

### Fixed

- Routes to Thunder Bluff (and other high flight masters) take the direct flight again, instead of walking the whole way or flying somewhere nearby and running.

## 1.4.4.1

### Fixed

- The center map no longer lowers your frame rate.

### Changed

- Following a leveling guide, the destination is now the step's own text, such as "Talk to Kanati", instead of "RestedXP: Step 89".

## 1.4.4

### New

- For addon authors: other addons can now ask AzerothGPS to route a list of stops or quests, in the same fastest order as Quest Route.
- For addon authors: companion addons can read how far off the route you are and choose how far you may stray, or pause rerouting for a while, before the route is worked out again; picking a new destination always reroutes at once.
- For addon authors: companion addons can show a separate OpenMap-style map in their own window, with its own panning and zooming by mouse or controller, without touching your GPS map or route.
- For addon authors: companion addons can show a menu of choices as map menu icon buttons that a controller can work, and let a controller reach their own buttons on the map.
- Standing on a stop that stays until done, such as a RestedXP or Zygor step, the direction arrow turns blue, stops turning and says "Arrived" until you walk away.
- On a flight, clearing or pausing the route keeps showing where it lands, the time left and the landing time with the blue arrow until you land; Request Stop switches it to the next flight master.
- Center map: an option to tap its key to show it until the next tap, hiding it when combat starts (Options > Map).

### Changed

- The 3D direction arrow is now the default; the classic arrow is still one click away (Options > Directions: Arrow style).
- In Stormwind, Darnassus, Orgrimmar and Thunder Bluff, routes now swim straight across a canal or lake when that's faster than walking round over a bridge, climbing out only at steps, docks and low banks.
- Swims everywhere are now weighed against how fast you really move on land: with Ghost Wolf, Travel Form, an Aspect or on a mount, routes take the bridge or the way round more often, since those don't speed up swimming.
- Routes now go down slopes too steep to climb when the drop is within your safe drop, such as the ridge from Deathknell toward Brill, and never back up them.
- With a controller, opening Search Places or Find Herbs and Ore, or pressing A on the Options search box, opens the on-screen keyboard right away.

### Fixed

- Routes from Plaguewood to the Western Plaguelands take the tunnel to the Thondroril River when it's the shorter way, instead of going far round by Darrowshire.
- Routes into Dalaran follow its streets and come in by the south gate, instead of crossing its walls and buildings.
- Blackrock Mountain: walking the ring over the lava to Blackrock Depths, the route no longer thinks you're on the Molten Span's floor below and stops updating.
- Blackrock Mountain: down round Forgewright's Tomb the route follows the ramp's turns instead of a way through the floor, so the distance no longer stalls and then jumps.
- Blackrock Mountain: in the Masonary the route no longer says to turn left and then right again on the way to Blackrock Depths.
- Blackrock Mountain: the elite areas on the way to Blackrock Depths are named the Grinding Quarry and the Masonary, not Blackchar Cave.
- With OpenMap in the game's world map, the Back to Your Position button sits just left of OpenMap's corner button instead of hidden under it.
- The map's center crosshair is drawn over map icons again, on our map and on the world map, instead of hiding under them.

## 1.4.3

### New

- Addons made for Shortest Path's route, such as second-screen maps, can show your AzerothGPS route (Options > Routing).
- Center map: hold a key to see a see-through map in the middle of the screen with your route, stops, icons and the outlines of the ground you can walk on, turning with you; round with a soft edge, and it can be moved, resized or kept shown (Options > Map).
- Caves and buildings the game has no map for now show the game's own floor art, with dark walls and soft shadows (Options > Map: Textured interior maps).
- Options: a small "New" tag marks new and changed settings, their sections and pages, and goes once you hover or highlight it (Options > Help: Clear New Tags).
- While a route is still being worked out, the map shows a faded rough path along the ways you can walk right away, instead of a straight line, until the route is ready.
- Direction arrow: a new 3D arrow style in the same colors, tipping up or down where the route climbs or drops (Options > Directions: Arrow style).

### Changed

- Straying a little off the route, like going round the other side of a building, now finds the way back onto it ahead in a moment, merging in at a slant rather than straight across, keeping your directions and the rest of the trip, instead of working out the whole trip again.
- Roads: a new way down the ridge from Deathknell toward Brill in Tirisfal Glades (taken downhill only).

### Fixed

- No Map over the OpenMap addon's map: a controller pans and zooms the map, and the route and icons stay in place as you move.
- Zephras Isle: routes swim across its rivers and lakes where that's shorter, instead of walking far round to a bridge (by Shen'dar Highlands).
- Stormwind's mage trainers: the route walks up the Wizard's Sanctum to its portal, not out to the harbor and back or by hearthstone.
- Swimming in a city's canal or lake, such as Stormwind's canals or Darnassus's lake, the route swims you to the nearest steps out and walks on from there, instead of using your hearthstone or going by the docks.
- Routes now find their way into caves on ledges, onto upper floors and up narrow paths the map's coarser grid missed, such as Woodpaw Den in Feralas.
- Jumps and swims on the route inside the map's red and gold enemy areas can be hovered and right-clicked.
- Taking another way down than the route's drop, the route no longer sends you back up to it, such as Orgrimmar's Valley of Strength to the bank.
- Orgrimmar: walking down toward the Cleft of Shadow, the route no longer loses your height and sends you back the way you came.
- An "Any shape" map with quick buttons going right can be much narrower: the row uses the whole bottom edge, with Clear Route and the coordinates moving aside.
- Blackrock Mountain: the way down past Forgewright's Tomb goes round the walled turns; no more "Jump down here (27 yd)" through the tomb's wall.

## 1.4.2

### New

- Map Layers in the map menu: show or hide each thing the map draws (the route, stops, flight masters, dungeons, caves, quests, herbs and more), with Show All and Hide All. It replaces the Quests and Caves/Dungeons/Raids buttons.
- FlowUp Route: follows each step of your FlowUp guide, like the other guide routes.
- Waypoint UI: your route's next stop becomes its waypoint, with its map pin and distance; a waypoint you set yourself is never replaced (Options > Directions).
- Waypoint UI: a pin you set with Ctrl-click becomes a stop on your route, or starts one (Options > Directions).
- DaylightUI's square minimap is supported like EllesmereUI's: the route, icons and the GPS minimap line up with it.
- With DaylightUI or EllesmereUI, the directions and the map's text use your UI's font (Options > Directions > Directions text style).
- The GPS minimap's logo can be hidden, or unlocked and dragged anywhere along the minimap's edge (Options > Minimap).
- As a ghost, the directions show the run to your body and what the Spirit Healer would cost you.
- Building routing (test): in some towns, routes walk inside inns and towers, floor by floor, through their doors (Options > Routing).
- The new building and cave floor maps show the NPCs on each floor, with their icons and names on mouseover.
- New roads in Feralas and Stonetalon Mountains.

### Changed

- Long walks are worked out much faster.
- A stop no walk reaches is said at once instead of after a long search.
- A change of running speed (a speed buff, Travel Form) reweighs walks against flights and boats at once.
- In cities, caves and buildings, the direction arrow looks less far ahead and the route is recalculated sooner when you stray.
- Once you've ridden a lift, routes count the wait for its next car instead of a guess.
- A lift nearby is taken over a fall spell jump unless the lift is much slower.
- Corpse runs jump straight off cliffs.
- Avoid zones too high for your level: a zone only a little too high now costs more instead of being avoided outright (Deadwind Pass).
- A trip that starts or ends inside the other faction's town uses the town's own gate and road.
- Where floors stack, your floor is also told by the NPCs indoors near you, the minimap's place name and the flight master you land at.
- With DaylightUI's or EllesmereUI's minimap, the GPS minimap's border and the GPS window's frame are off until you set them yourself.
- With OpenMap, turning on the GPS map in the game's world map switches to the No Map style, and back when you turn it off.
- With OpenMap installed, Options > Map says to pick the No Map style so your route draws on OpenMap's map.
- Options > Map: shorter map style notes, and a notice under No Map saying what it can't show.
- Routes through elite areas say "Through elite territory" in orange; a route through both elite and enemy areas says both.
- Import and Share and StreetView's buttons are now in the map menu's bottom row, like the other quick buttons (Options > Keys and buttons).
- The detached route panel, when locked, lets clicks through to the game world, like the locked directions (Options > Map window).
- Search Places lists the nearest matches first, with the distance to each one nearby; places on other continents come last.

### Fixed

- Walks inside your own faction's towns no longer count as walks through a zone too high for you.
- OpenMap zoomed in shows only the terrain; a city's map over the land comes in as you zoom out.
- Flying over Undercity no longer flips the map between the whole city and one of its floors.
- In the world map, its own icons and other addons' (Questie's) no longer jump while you fly or ride.
- In the world map, the player arrow no longer flashes when zooming in and out.
- City routing (test): routes reach X'yera and Zayus upstairs in Orgrimmar.
- Routes to a stop just over a ridge, with the only way far round, settle quickly instead of searching for minutes.
- Enemy areas near the route no longer flash on and off while the route is worked out.
- Thunder Bluff: routes ride the north lift, and both cars of the southwest lift.
- Ironforge: routes from the cobwebbed switchback under the High Seat go on down to the Hall of Thanes.
- Blackrock Mountain: walking down the switchback to Blackrock Depths keeps your floor.
- Auberdine: the walk off the boat follows the pier instead of swimming to the beach.
- Eastern Plaguelands: routes into Plaguewood's cave go in by its mouth.
- A walk with no way there is no longer weighed against a flight or boat as if it were one.
- A stop at the edge of an elite enemy area is reached round the outside, not across the whole area.
- Answering No to "Take it?" inside an elite enemy area now looks for a way round it, or says there's none.
- Trips to another continent no longer walk a long way round to the boat when a flight there is faster.
- Shamans: the directions and the hearth button use Astral Recall instead of the Hearthstone when it's ready.
- DaylightUI and EllesmereUI: the GPS minimap sits over their minimap at its size with you in its middle, under their map text and clear of their panels and buttons.
- EllesmereUI: the GPS minimap follows its minimap at once as it's resized or scaled, and its logo no longer jumps when the world map opens or closes.
- OpenMap: the map's bottom-right buttons in the world map move clear of OpenMap's coordinates and tabs.
- No Map in the world map: Confirm Route and Back to Your Position show again after you drag OpenMap's map, and the height profile stays clear of the buttons.
- The directions, the height profile and the map's buttons stay on top of map icons in every map mode.
- Player-made camp vendors such as the Reagent Bot are no longer listed as vendors.

### Known issues

- In a few spots, such as Stormwind's Valley of Heroes, the route can pick a Hearthstone trip that's slower than walking. Fixed in 1.4.3.

## 1.4.1

### New

- Expert jumper: paladins can land big drops with Divine Shield, Divine Protection or Blessing of Protection, and mages with Ice Block, each with its own toggle, off by default (Options > Routing, shown to paladins and mages); used only when Slow Fall or Levitate can't be.
- Controller: LB + A picks the route's jumps and swims one by one; X avoids the one picked for that stop, Y undoes it.
- Controller: the crosshair over a jump or swim on the route shows it like a stop; X avoids it for that stop, Y undoes it.
- Routes go around elite enemy areas near your level, shown in gold on the map (Options > Routing: Avoid elite enemy areas).
- The GPS minimap square can hide its border so only the map shows (Options > Minimap: Hide the minimap square's border).
- OpenXP Route: follows each step of your OpenXP 2.0 guide, like the other guide routes.
- Routes can ask a mage in your group for a portal (Options > Routing: Use a party mage's portals).
- Routes count Frequent Flier's faster flights.
- Routes use WoW Forever's own Hearthstone and learn your hearth spot when you bind.
- Routes can start with WoW Forever's Everlook Transporter trinket while you wear it (Options > Routing: Use class teleports and teleport items).
- Water walking has its own toggle (Options > Routing: Use water walking).
- Maps for caves, tunnels and buildings the game has no map for (the Terrorweb Tunnel, the Talondeep Path, the night elves' inns), floor by floor.
- Directions from the ground: "Take the ramp down", "Enter the cave" off the roads and "Leave the cave, then mount up".
- Jumps in the directions say how far down they go ("Jump down here (34 yd)").
- A nearby stop you can't see gets directions like "Over the ridge, round to the left".
- Height profile: a strip along the bottom of the map shows the climbs, drops and jumps to your next stop, with you as a dot (Options > Map).
- Height profile: a yellow X hides it for this route; Shift-click turns it off (Options > Map).
- Hover a jump on the route to see where you land, how far it drops and whether it hurts at your Safe drop.
- Floor picker: where floors stack (Undercity, capitals, inns, towers), + and - on the map pick the floor shown; a stop you double-click goes on that floor (Options > Map).
- Stuck against a wall: the directions say which way around it is open.
- Swimming with no route: an arrow and a line point to the nearest shore you can walk up onto.
- Lifts: once you've ridden one, the directions say when its next car arrives in Undercity, Thunder Bluff, the Great Lift and Freewind Post.

### Changed

- A stop or /way point placed in rock, a wall or on a roof moves to the nearest walkable ground on its floor.
- Roads or shortcuts also sets when routes join a road: early toward "Stick to roads", later toward "Cut across" (Options > Routing).
- Calmer directions: fewer road join and leave messages, and the line no longer flips back and forth as you walk.
- Smoother frames while a long route is worked out, most of all on slower PCs.
- Where floors stack (Undercity, capitals, caves), routes find your floor sooner after a login, teleport or lift.
- Your floor is kept until you fall, swim or take a lift; when it's unclear, the route starts from the quickest one.
- On a pier or dock, routes start on the deck, not the water below.
- Going off the route, the new one starts on the floor you're on (a bridge, a ledge, a cave under a hill).
- A corpse run leads to the floor you died on.
- Walks off the roads go down short banks too steep to climb, never far enough to hurt.
- Ironforge: a walked road down to the Hall of Thanes.
- Roads: new walked roads in Feralas, Stonetalon Mountains, Eastern Plaguelands, Riverglades and Loch Modan.

### Fixed

- A route that crosses an elite area now asks "Take it?", also to a stop at its edge (Hearthglen) and when it's worked out again in the background.
- Outdoor ramps, like the road down Red Cloud Mesa, are no longer called stairs.
- Caves: no "Join the road" along with "Enter the cave" at a mouth, and no "Leave the cave", "Enter the cave" flicker deep inside.
- A place a capital's guard points out goes to its NPC, with its height and the Target button (Orgrimmar's Hunter's Hall no longer says it's below you).
- Ironforge: routes into the shops and rooms off its halls (Nissa Firestone's First Aid room, the Mystic Ward's trainers) walk the city's floors to the NPC.
- Routes past the other faction's guards (Thelsamar to Kharanos as Horde) no longer keep working in the background for minutes.
- Caves: a stop clicked inside a cave goes on its floor, not a ledge in the rock above it.
- Controller: a stop set inside a cave or building goes on the floor the map shows and the route goes in, as a double-click does.
- A stop set on a cave's or building's map with one floor picked goes on that floor.
- Caves: routes go in by the cave's mouth instead of through the hill (Dun Algaz, Dreadmaul Rock, Mo'grosh Stronghold, Loch Modan's cave and more).
- Orgrimmar's Wind Rider tower: on its spiral ramp the arrow stays steady and "yd up" counts down as you climb to the flight master.
- Swimming: routes leave the water only where you can climb out (Booty Bay's piers).
- OpenMap: with a route into a cave (Ban'ethil Barrow Den from Darnassus), zooming out keeps the map art round the cave instead of going black.

## 1.4.0

### New

- Grid routing: routes walk the map's own ground in the open world and inside the six capitals (every floor, stairs, ramps and bridges), not just the roads. Always on.
- Spell jumping: with Slow Fall, Levitate, Walk on Air, Gliding on Air, a parachute cloak or another fall item ready, routes jump down cliffs too high to survive without it; the step says when to cast and a button beside the directions casts it (Options > Routing: Use class spells).
- Spell jumping: routes walk to a cliff's edge and jump whenever your fall spell or Safe drop covers the drop, and only take as many spell jumps as your cooldowns and reagents allow.
- Options > Routing: Expert jumper, under Use class spells: jump down any ledge and cast your fall spell just before you land.
- Options > Routing: Safe drop sets how far routes drop without a fall spell, in combat too; only drops of 25 yd or more say "Jump down here".
- Jumps on the route are drawn as a coil on the map, the world map and the minimap; right-click one to avoid spell jumps (or all jumps) on the way to that stop.
- Inside buildings and caves, the route fades the further its floor is from yours (down to half), so a route winding floors below isn't mistaken for your floor.
- A stop inside a cave or mine is reached through its mouth along the cave's own path, and its inside map stays shown at any zoom until you get there.
- Routes into buildings outside the capitals go in through the door, and say the stairs up and down.
- Dungeons and raids: every entrance knows its height, so the walk there ends on the right floor (Blackrock Mountain, caves).
- When there's no way on foot, the directions say "No way found yet" instead of drawing a straight line through walls.
- The other faction's guard areas near you or your route are shown in red, route or not (Options > Routing: Show enemy areas).
- Search: enemy mobs by name, each at its camp nearest you; orange or red ones show their levels (Options: Include enemies).
- Search: NPCs that were missing, like the junior profession trainers in Northshire and the PvP quartermasters in Stormwind.
- Roads: new roads in Ironforge (down to the Hall of Thanes' way in), Burning Steppes, Tanaris, Feralas, The Barrens (from the Great Lift to Razorfen Downs) and The Hinterlands; a road fixed in Stonetalon Mountains.
- The direction arrow and the directions text turn on and off on their own (Options > Directions).
- What's New window: the new routing and jumping options in one place (Options > Help, /agps whatsnew).
- FAQ window: answers to common questions (Options > Help, /agps faq).
- Tutorial: the spell jumping step shows a live example on your map, with the cast button to try (nothing is cast).
- A "?" by the minimap's logo when a question is waiting and the map is closed; click it to answer.
- The map's ground data comes as region add-ons, listed under AzerothGPS in the AddOn List; keep them enabled.
- /agps debug speeds: your run and swim speeds as routing uses them, and a reset.

### Changed

- Long walks round cliffs and ridges are worked out much faster, and settle on their best way sooner.
- Trips with a flight path you know no longer wait for the whole walk to be worked out first.
- Road tolerance is now "Roads or shortcuts", its ends labeled "Stick to roads" and "Cut across"; it steers grid routes too.
- Saying "No" to "Take it?" now finds a way round the other faction's guards, however long; with no way round, it says so within seconds and asks whether to go past them.
- A spell jump far ahead reads like any other step, with its distance; "Jump, then cast" only near the edge.
- AzerothGPS uses much less memory on long sessions of cross-zone routes.
- Options > Help and Copy Map Data no longer mention the road tools: report map problems through the report form; roads you drew still guide your routes.
- The tutorial is now only in Options > Help; no more popups offering it.
- The Deeprun Tram's icons are round and drawn to scale like the map's other icons.
- Stranglethorn's arena is labeled Gurubashi Arena only (no separate Battle Ring).

### Fixed

- Routes no longer stay on "Working out the route..." for minutes on long or cross-zone trips.
- Routes no longer pass through fences, palisades and thin walls, or jump off a ledge through one (Red Cloud Mesa).
- Routes no longer drop through the rock into Orgrimmar's Cleft of Shadow with Expert jumper on, and a drop is never called stairs.
- A cliff that needs your fall spell is a spell jump with its cast step from the start, not a walk down that turns into a jump near the edge.
- In Maraudon and other caves with passages over passages, the route follows the floor you're on.
- With "Avoid the other faction's towns" on, a route that can't go round their guards (or into their capital) asks "Take it?" once a trip.
- A flight master picked on the map is its NPC's stop, and a stop high over the ground you're on is no longer "Arrived" from under it.
- Right next to an NPC up a floor now counts as arrived (bankers and auctioneers from across their counter), and the height hint no longer guesses from the land over a city.
- Blackrock Mountain: the route keeps to your floor to Blackrock Spire's and Blackrock Depths' doors, and starts on the ring over the lava when you're on it.
- A dungeon's or raid's entrance stop (Blackrock Depths) is its door at its height: no more "Arrived" on the ground above it; the route goes in.
- A stop inside a dungeon or raid routes to its entrance: the distance and time are to the portal, not the walk inside.
- Clicking a dungeon or raid with no map yet (Nightmare Grove) does nothing; its tooltip says the map is coming soon.
- At the end of a route ("0 yd") you've arrived; a floor off, it says which way instead of "0 yd".
- Routes no longer swim along a river or beside a bridge when walking the bank is the way.
- Routes no longer walk out to a dock or zeppelin tower and back without taking the ride.
- A Horde trip near Alliance towns no longer settles on a hearthstone-and-zeppelin detour when a walk exists.
- Horde routes no longer take the Dalaran skycutter to Zephras Isle (Dalaran's guards are hostile to the Horde); they use Camp Gev'rek's.
- The hearthstone step names the place you're bound to, and the route goes on from there.
- A city's class trainer place (Undercity Mage Trainer) routes to that class's trainer, not a portal trainer nearby.
- Through the other faction's guards only the route's color turns red: jumps stay coils and swims stay wavy.
- The direction arrow no longer flickers when you walk a few yards beside the route.
- Setting a route, the map zooms out to show it only once the route is drawn, not while it's still being worked out.
- A new stop's marker no longer shows as a gray cog for a moment.
- The Target button now marks the NPC with the stop's route marker too; it only targeted it.
- World map mode: your map style stays on every zone at every zoom; the game's own map art no longer shows through it, blurry or with black holes.
- Yes and No on AzerothGPS's questions (a zone too high, "Take it?", "Keep this route?") always work, in the map window and the world map; Enter answers Yes, Escape No.
- With the GPS map as the minimap, a question shows on the map, not in the middle of the screen; with the map closed, the "?" over the logo waits for you.
- The welcome setup's last page shows only its own options, with a gold frame and a Done button.
- Options: hovering the grayed world map option (controller UI on) shows its tooltip and why it's gray.

### Known issues

- A few caves say "No way found yet" from outside their entrance, and a few routes enter a cave by a different opening.
- Ironforge: routes near the High Seat can lead into the tunnel under the Great Forge on the way to the Hall of Thanes.
- Orgrimmar's Hunter's Hall: its trainers can show as far below you, so the Target button doesn't appear.
- The directions text can switch often between "Join the road" and "Leave the road" messages.
- Routes don't go round elite mobs yet.
- On a controller, jumps and swims can't be avoided yet (that still needs a right-click).
- Some long routes in Dun Morogh past the guards keep working in the background after the route shows.

## 1.3.14

### New

- Quest Route: right-click the button and toggle icons pop out, like Quick Find's: fastest order, lowest level first, turn-ins only, objectives only, tracked quests only, this zone only. Lit means on. A quest route remakes itself as you change them; /agps questroute <way> sets one from a macro.
- Quest Route: with a controller, the button's hint switches between A (route) and X (the toggle icons); move along them with the D-pad, A turns one on or off.
- Near an NPC that's your next stop (picked in the search or on the map, by Quick Find, a city place or a /way), a pulsing Target button (Hunter's Mark's icon) in the directions targets it with your click and marks it with the stop's route marker (also a key; Options > Directions).
- The GPS map window shows over the game's windows (quest log, bags, world map), as the map opened out of the minimap does; AzerothGPS's own windows stay on top.
- Options > Keys and buttons: Set Key for the show/hide key also takes a controller button (with the game's controller UI off; with it on, use a /agps toggle macro).
- Zephras Isle: its vendors, trainers, innkeepers and other NPCs are in the search and Quick Find before you've talked to them.
- Roads: new roads on Theramore Isle in Dustwallow Marsh, at Stormwind City's gate, in Thunder Bluff and in Ironforge (with its stairs), and the trail up from Cragpool Lake in Stonetalon Mountains.
- For plugin addons (API 23): set the route to a place, and preview a recorded walk as the route. See docs/api.md.

### Changed

- Road and wall drawing and Record are no longer part of AzerothGPS; roads you drew still guide your routes.
- A city location (First Aid Trainer, Bank, Inn...) routes to its NPC, the nearest one when there are several.
- Options: the grayed-out "Show the GPS map in the game's world map" now says why when you hover it (the game's controller UI is on).

### Fixed

- Controller UI: abandoning quests no longer gets AzerothGPS blocked (Route Here stays out of the quest menus there, also when you turn the controller UI on after logging in).
- An NPC upstairs or in a cellar is no longer "Arrived" at the door below, wherever the stop came from: the directions say to go in and up or down the stairs, and quest turn-ins go to their NPC.
- Quick Find and search buttons no longer route you off Zephras Isle (or any continent) to a vendor, trainer or innkeeper elsewhere; they say none is known there instead.
- The Hall of Thanes: its entrance is where it really is, under Ironforge.

## 1.3.13

### New

- Quest Route: order by level, lowest level first or about to turn gray first (Options > Routing > Quest Route).
- Quest Route: ordered by level, it sorts itself again when you level up.
- Quest Route: Options lists the quests you left out, with Put Back All.
- Roads: new roads and walls in Stonetalon Mountains.
- Orgrimmar: straighter routes through the city's streets, with fewer turns.
- Brill: the inn's stairs are routed up the stairs, not over the landing's side.
- For plugin addons (API 22): open Record and read back the walks recorded. See docs/api.md.

### Fixed

- Questie: quest turn-ins no longer show twice on the map.
- Quest Route: a quest you leave out stays out, rerouted or after a /reload, until you put it back.
- Quest Route: a group quest is asked about once, not every time the route is made.
- Quest Route: with only tracked quests on, finishing an untracked quest no longer asks for a reroute.
- Alliance routes no longer take the Zephras Isle zeppelin to Camp Gev'rek in Mulgore.
- Routes to an NPC inside a building go round to its door and in, not through its walls.
- Less stutter while a route is worked out on slower PCs.

## 1.3.12.1

### Fixed

- Flight paths: no longer forgotten when the game gives no realm name at login; ones lost that way come back.

## 1.3.12

### New

- Options > Map: Escape closes the map can be turned off, to keep the GPS map in the world map open.
- Options > Map: an extra GPS map window you can keep open (on a second monitor); Escape never closes it.
- Options > Map: No Map style, our route and icons over the world map, or over OpenMap's map when it's installed.
- Options > Map: follow me again when I move, after looking around the map.
- The route is shaded by slope: lighter uphill, darker downhill (Options > Map).
- Near your stop, the directions say how far above or below you it is.
- The direction arrow swings smoothly on big turns (Options > Directions).
- Routes keep off cliffs: no more walking off a mesa or up a canyon wall; safe jumps down a ledge are taken.
- Out of combat, routes take jumps down a ledge (or a cliff wall) of up to 39 yd; in combat, up to 14 yd.
- A stop only a cliff leads to says it can't be reached on foot.
- Controller: an on-screen keyboard (X) for Search Places and the Options search, in your language's layout (Chinese: Latin keys for now).
- Controller: the D-pad picks results in Search Places, and left and right switch Find Herbs and Ore's buttons.
- Keyboard: the arrow keys pick results in Find Herbs and Ore, as in Search Places.
- Controller: starting to walk closes the search and the on-screen keyboard.
- Record: pick the road type you're walking (Ground, Floor, Bridge, Stairs, Lift); heights come from the map.
- Road tools: click a road's end, then Shift + drag from it to go on with that road at its height.
- Road tools: Edit Road's Flip Lift swaps which end of a lift is its top.
- Roads: new roads, stairs, lifts and bridges in Thousand Needles, walls in Dustwallow Marsh, walks in The Barrens.

### Fixed

- Minimap: a node's name no longer draws on top of the game's own tooltip; both show in one.
- Road tools: a bridge saves without a height, and Edit Road's buttons show the road's kind lit instead of grayed out.
- Lifts: up or down follows their heights, "Take the lift" stays while you ride, and each lift is one ride.
- Bridges', floors' and lifts' ends join only what touches them.
- Directions say "Cross the bridge" on bridges you drew or recorded.
- Road tools: an edited road isn't drawn twice, and roads you erased can't be clicked where they're gone.
- Road tools: hovering a road names its kind and the ground's height.
- The detached route panel's resize corner works again.
- Edit Wall: a cliff's two side heights fill in from the top and the foot of the ledge.
- Edit Wall: a wall you deleted can't be clicked anymore, and Delete removes the wall you clicked.

## 1.3.11

### Fixed

- Ironforge routes keep out of the Great Forge's lava pits.
- A trip with a flight tries other flight masters when the walk to the first one is much longer than it looks.
- The map's tips: Next and Hide Tips can be clicked again.
- With no route, the direction arrow and directions stay hidden unless Options is open.

## 1.3.10

### New

- Options: sections collapse and expand with the + or - at the right of their title; the search still finds what's collapsed.
- Options: a Minimap page for the GPS map as your minimap and the game's own minimap.
- Options: Keys and buttons has the map's keys with its quick buttons; Map window is now GPS Map, Opacity and combat is Opacity.
- Options: pictures show the map in its window or the world map, and the game's minimap or the GPS one; click a picture to pick it.
- Options: map redraws, rerouting and stops ahead are picked from a few choices.
- Options > Help: What's new lists the biggest changes of 1.3.
- A one-time setup after this update: pick your minimap (with a live preview and its size) and where the map opens, from big cards with in-game pictures. Works with a controller.
- Run it again any time: Options > Help > Run Setup Again, or /agps setup.
- On a new install, tips show where the route's directions go until your first route is done, instead of the tutorial popup.
- Edit Road: change a road you drew or recorded into ground, a floor, a bridge, stairs or a lift, with its height and stairs on part of it.
- With the road tools on, roads show their kind in color, with smooth corners and their connection points.
- With the road tools on, stairs show stair icons from foot to top pointing uphill, in a color of their own (ramps too).
- A road under a bridge stays apart from it: routes from under the bridge go round to its end.
- Routes can jump off a bridge onto a road below when the fall is safe.
- With the road or wall tools on, the pointer shows the ground's height from the map's data.
- New drawn roads start with the ground's height at each point.
- Edit Road: Set Heights gives a stretch of a road a start and an end height, as stairs or a ramp.
- Walking up or down a road with heights says how far it goes, "12 yd up".
- Edit Wall: make a wall you drew a cliff, with the ground's height on each side. Routes go round it from below and jump down when the drop is safe.
- Over a building's inside map, its roads and walls show for editing, the rest faded.
- With the road or wall tools on, the pointer shows a building's floor heights, and roads drawn there start at the floor's height.
- Roads: new roads and walls in Arathi Highlands, and new roads in Loch Modan.
- Roads: new road to Tarren Mill's flight master.
- Roads: more new roads in Stranglethorn Vale.
- Quest Route can take only the quests you track: the ones Questie's tracker shows, or the ones ticked in the quest log without Questie (Options > Routing). (thanks, DarkByteZero)
- Roads: the way up Grom'gol's zeppelin tower in Stranglethorn Vale.
- Walls: a wall moved in the Wetlands.
- Roads: new road in Desolace, by Shadowprey Village.
- NPCs: the search finds Captain Stoutfist where they stand in the Wetlands.
- Swims on a route show as a wavy line on the map and the minimap; hover one to see why, right-click it to go round by land for that trip.
- Trip times count swimming at swimming speed, or as land with water walking, levitation or Aquatic Form.
- New option, Routing > Allow swimming: off, routes go round by land wherever there's a way.
- The route's directions list swims as their own steps (Walk, Swim, Walk), each with its own time, and the arrow says when to swim.
- With GatherMate2 installed, Import From GatherMate2 in the map menu's herbs and ore group adds its herbs and mines to yours, and every one GatherMate2_Data lists when that's installed; it glows when there's new data to import.
- Options > Map icons: Remove Unconfirmed Herbs and Ore takes out imported ones you haven't gathered, after asking.
- Herbs and veins your skill is too low for say so in red when you point at them, "Requires Mining 125".
- Find Herbs and Ore: Available shows only the herbs and veins your skill can gather, on the map and in its list, and follows your skill as it goes up. Show All turns it off.
- Find Herbs and Ore: the list goes by the skill needed, lowest first; names your skill is too low for show that number in red, and its herb and ore buttons (top right) list only herbs or only ore.
- The road and wall tools' hints are now a list on the map's left, one action a row with a small picture of its mouse button or key; the pointer's tooltip keeps clear of it.
- With the road or wall tools on, click a road or wall to change its kind and heights; the map's own lines show their details.
- The road and wall tools always draw with Shift held (Shift + left-drag draws, Shift + right-drag erases); a plain drag pans the map. The Shift-click drawing option is gone.
- Edit Road and Edit Wall: Delete takes out the highlighted section, the map's own roads and walls too, after asking.
- Search Places: Up and Down pick a result, Enter takes it.
- Search Places: the Pin button is a map pin picture (log out and back in after updating to see it).
- Over a building with the road or wall tools on, its floors stay listed by the tools' hints; Shift + mouse wheel picks one and shows that floor's inside map, remembered for that building.

### Fixed

- In a quest's area, the arrow shows your Hearthstone to click when it's the route's next step, instead of pointing straight up.
- Ironforge: routes go round the Great Forge's lava pits on the walkway, not through the lava. (thanks, DarkByteZero)
- On a client in another language than English, places are found by the name the game gives them: Gnomeregan's Train Depot shows its inside map, not Dun Morogh's terrain; up top in the Ruins of Lordaeron counts as up top; the hearthstone's inn is found; rooms' labels on inside maps are in your language. (thanks, DarkByteZero)
- On a client in another language than English, the herbs and veins you gather are saved: their names are learned from the tooltip's profession line in your language ("Bergbau", "Kräuterkunde"). (thanks, DarkByteZero)
- A farming area's route starts at the node nearest you, and with more than 60 nodes it takes the 60 nearest.
- With Find Herbs and Ore open, the map opened from the minimap no longer closes by itself, and the window closes when that map goes back to the minimap. Its search box no longer sits on the text above it.
- Walks from Tarren Mill's flight master head south-east again, not round by the town.
- Routes no longer swim far out to sea where fatigue sets in, such as from the Wetlands across to Southshore; they keep near the shore.
- A swim you removed, or left out with Allow swimming off, no longer comes back along the shore when the route is worked out again.
- Removing a swim now keeps the route out of that whole bay or lake for the trip; an island with no way by land is still swum to.
- Routes walk round a pond or lake shore when that's quicker than swimming across; with Water Walking (and its Fish Oil), Levitate (and a Light Feather), an Elixir of Water Walking or Aquatic Form, they cross water as if it were land.
- A short swim straight to your stop is no longer passed over for a long way round by road, such as from the Wetlands' marsh to the bay below Stromgarde.
- With several stops, the way to your next stop is drawn over the rest of the route, not hidden under a later stop's way back over the same road. (thanks, DarkByteZero)
- /way lines take the zone in your game's language too ("/way Silberwald 63.4 64.3" on a German client), not only the English name. (thanks, DarkByteZero)
- Clear Route leaves the map where you were looking instead of jumping back to your position.
- The seamless map zoomed in: the sea along the coast shows the terrain, not the blurry world map art (such as off Menethil Harbor).

## 1.3.9

### New

- The route panel at the top of the map can be narrower and sit left, in the middle or right (Options > Map window, or drag its edge).
- Detach the route panel into its own window that stays open while the map is closed (its button on the panel, or Options > Map window).
- The detached route panel can hide its buttons and show only the route's text, and its background can be see-through (Options > Map window).
- Resize the detached route panel by its corner; steps that don't fit show as "... 3 more steps", and long lines are cut short or wrap (Options > Map window).
- Lock the detached route panel in place (its lock button, or Options > Map window).
- The directions text has its own lock, apart from the arrow (Options > Directions, or right-click it).
- Imported routes now visit their stops in the order listed, on by default; untick "Route in the listed order" in Import and Share (or Options > Routing) for the fastest order.
- Roads: new roads in Stonetalon Mountains.
- Roads: a new road in Stranglethorn Vale.
- Extra large map icons (Options > Map icons > Icon size); stops, your arrow and minimap icons grow with it too.
- While routing is paused, the Pause Routing button glows, and a glowing Resume button shows by the logo on the GPS minimap (Options > Map to turn it off). On a controller, Start pauses and resumes.
- The mouse wheel zooms toward the spot under the cursor, on the map window and in the world map.
- Zooming all the way out on the OpenMap style shows Kalimdor and the Eastern Kingdoms together, with both continents' flight masters and docks, and no panning needed.
- Map buttons are drawn sharp at every size, not blurry or jagged.

### Fixed

- Going off course on a long route no longer causes a hitch.
- Jumping off a boat or zeppelin picks the route up again from where you land.
- Messages with one button (like "Got It") no longer show a "No" button when they pop up over the map.
- If routing still makes your game stutter, it works out only the way to your next stop until things are smooth again, and pauses with a message if that isn't enough (resume with Pause Routing or /agps pause); turn this off in Options > Performance.
- Routing no longer pauses for stutter while the game is in the background, or again right after you resume it.
- A trip of several stops asks about zones too high for you, enemy territory and group quests once, not again at each stop, after rerouting or after a /reload.
- Road tools: a recorded walk or drawn road that isn't in the road data yet no longer says it's on the ground; it shows flat until it's added, which works out its heights and stairs.
- Routes from inside Undercity now pick the best flight (Tarren Mill toward Hillsbrad and Arathi, not The Sepulcher and a long walk back).
- The "Enemy territory" message shows once a trip, not again at each stop, pause or /reload, and walking near it off the road reroutes with less work.
- A flight path you haven't learned no longer looks learned on the map while you fly, and only a flight master marks one learned.

## 1.3.8

### New

- Azeroth Pilot Route: follow your Azeroth Pilot Reloaded guide, each step your next stop (shown with Azeroth Pilot Reloaded installed).
- The flight map rings the flight master your route flies to (Options > Routing to turn it off).
- Options > Directions: Arrow side Hide shows the directions text without the arrow.
- Options > Map: Route on the minimap square can leave the route line off the GPS map in the minimap corner.

### Changed

- Options > Directions: "Show the directions" is now "Show the directions text" (off: the arrow alone).
- For plugin addons (API 21): map overlays are told the level the map shows (Undercity's own down there). See docs/api.md.

### Fixed

- Fewer hitches in the first seconds after logging in, while the roads load (smoother on G-Sync and FreeSync screens).
- Routes to Excavation Leader Whelgar in the Wetlands come in from the north through the dig site to his cave, not round the hills.
- Flight masters, zones, cities, places, docks, items and NPCs you've met are shown in your game's language; the search finds them in English too.
- Roads: a new road in Stormwind City.
- Dungeon and raid names are shown in your game's language too, on the map, in the search and in directions.
- Search finds NPCs by their name in your game's language, also ones you haven't met yet.
- Party and raid members show on the GPS map when it replaces the minimap.
- Roads: new roads in the Wetlands.
- A /reload or relog on a flight keeps the route paused and "lands in" counting down; the flight's time is still learned.


## 1.3.7

### New

- Options > General: Show the coordinates (X, Y) turns off the X, Y line at the bottom of the map.

### Changed

- Undo in the road and wall tools takes back only what you changed since your last /reload or login.
- Roads: new and fixed roads in Stormwind City, and the way up the Wizard's Sanctum to the mage trainers.

### Fixed

- Stormwind's mage trainers: the route climbs the Wizard's Sanctum's stairs and goes through its portal, not "below you", and you've arrived once through it.
- Roads drawn or recorded in a city with no floor picked now take the height of the roads they join, rising evenly between them, so routes use them.
- Stormwind: routes from Cut-Throat Alley leave by its west door and cross the plaza to the bridge, not round the canals.
- The No Spoiler Map's explored areas no longer flicker or drop out, and the world map's inset maps no longer show unexplored areas.

## 1.3.6

### New

- Controller support: with a controller active, the open map works from the controller. A sets a stop at the crosshair, X removes one, B goes back, the triggers zoom, the D-pad pans, the left stick press recenters and Y opens the map menu.
- More controller controls: LB selects what's under the crosshair (a dungeon's or cave's map, Confirm Route), RB shows the controls over the map, and LB with X, Y or B clears the route, makes a quest route or pauses routing.
- Options > Controller draws the controller in gold: click a button to choose what it does on its own, held, or with LT, RT, LB or RB.
- The map lists your controller buttons on its left, and each button's icon pulses over what it acts on.
- The controller's marks show only while you use it; touching the mouse hides them.
- The map menu works with the D-pad: up and down the column, left and right along the row, into groups and Quick Find and back out with B.
- Options works with a controller: the D-pad moves, A selects, B goes back, LB and RB change the page, and up reaches the search box.
- With the controller, the crosshair shows the inside of a building or cave, the tooltips of icons (other addons' too) and quest areas, and draws farming areas; B leaves a dungeon's, cave's or city's map before it closes the map.
- Every controller control also works as a macro (/agps pad ...); Options shows each one's line.
- With the game's controller UI on, Show/Hide GPS can't go on a controller button: Options says so and offers the /agps toggle macro instead.
- Pause Routing: keep your stops without working out or drawing the route; the arrow points up as on a flight. It's in the map menu (bottom row, right), shows beside the map button while paused, and /agps pause.
- Options > Performance: "Pause routing when you're not following it" pauses the route on its own when the time to your stop keeps growing. The low-end settings turn it on.

### Changed

- The map's Save and Dismiss buttons and their setting are gone; your changes still save at logout, quitting and /reload.

### Fixed

- The Pause routing slider's title no longer runs into its value.
- Search buttons: the editor's labels are no longer cut off, icons are picked in their own window with a search box, and the rows in Options fit, with a dropdown for where each goes.
- With the map in the world map and Replace minimap on, a dungeon's map is no longer black.
- The minimap moves smoothly down in Undercity and over building maps, no more stutter.
- In Ironforge, the map zooms out twice as far before its city map gives way to the land.
- No more Lua error on every spell cast in combat.
- In the game's world map, inside Ironforge or Undercity the map shows the city's own map, not the land over it.
- In Ironforge, routes to NPCs inside houses (Gerrig Bonegrip in The Forlorn Cavern and others) follow the city's paths instead of ending in a straight line through the rock.
- Up top at the Ruins of Lordaeron, the minimap shows the land, not Undercity; its map shows once you're down the lift.
- Routes to the Deeprun Tram from Stormwind's Dwarven District take the short way inside the district, not round by Stormwind Keep.

## 1.3.5

### New
- Search buttons: make your own searches ("repair", a vendor, an NPC's name) with an icon, name and description; each sets the nearest match as your destination, from Quick Find or as a map menu button. Quick Find's own entries can be edited, removed and restored (Options > Quick buttons).

### Changed

- RestedXP, Zygor, Polestar and Questify Route buttons show on the bar to the right of the map button by default (when that addon is loaded).
- The opened map has its arrow back into the minimap's corner again, beside its bottom-left corner.
- In the game's addon list, AzerothGPS is under Map.

### Fixed

- A stop made from a round icon is round on the map too.
- Removing the only stop leaves the map where you were looking.
- The questing addons' route buttons go gray when off again.
- Saying No to "Risk enemy territory?" keeps the safe way, and it no longer switches to the way through enemy territory while the question is up. It's asked once a route, a /reload too.
- With the game's Gamepad UI on, joining a dungeon no longer gets AzerothGPS blocked (it leaves the group finder's eye where the game puts it).

## 1.3.4

### New

- A route that's one walk lists its turns in the directions, numbered with their distances down to the arrival (the first 3, or all with +).
- Find Herbs and Ore glows while a filter is on (its group's button too), and its tooltip says so.
- Shift-click a stop's marker on the map to link it in chat as a map pin anyone can click.

### Changed

- The map menu's Boss Route button is now Show Routes: off hides a dungeon's dotted way through (on by default). /agps bosses still starts a boss route.
- Map icons stay crisp at every size: the game's icons the map uses are drawn to scale, like the round icons' rings.
- Avoid enemy territory goes by the NPCs that would flag you for PvP: the other faction's guards as before, and their quest givers, vendors and flight masters lightly (a route bends round them when it's cheap). Posts that flag no one, like Hillsbrad Fields' Footmen, aren't enemy territory any more.
- Roads: new road in Dun Morogh, in the North Gate Pass.

### Fixed

- Options > Map: Reset to defaults resets the inside-map sliders too, and is no longer gray when only they were changed.
- Roads: new roads and walls in Hillsbrad Foothills, by Thoradin's Wall too.
- The North Gate Pass tunnel, Dun Morogh to Loch Modan, is a way through again: no detour by the South Gate Pass.
- With Avoid enemy territory on, a walk goes round the other faction's towns even through zones too high for you (they're asked about as before).

## 1.3.3

### Fixed

- The map in the game's world map: its questions (keep this route?) take clicks again.
- Walls you draw no longer cut roads: a road through one is still a way (a wall stops walking only).

## 1.3.2

### Changed

- Quest areas: on the map and on the minimap are two options (Options > Show on the map).
- The Map Style quick button is hidden by default (Options > Quick buttons puts it back; the style is in Options > Map too).
- Dungeon and raid maps sit on the terrain round their way in, as caves' do; panned or zoomed well away, the map closes.
- In a city with your next stop outside it, the route isn't worked out again while you're on it: less lag in cities.
- The arrow doesn't look past stairs until you reach them, then points along them to their other end.
- In a quest's area, the arrow's "!" is the small faded one at its top right, never a big one in its place.
- Options > Directions: the questing objective tracker is first.
- Roads: new road in Teldrassil, by Wellspring Lake (shared by a player).

### Fixed

- OpenMap in a building, zoomed far out: the map shows the land, not the building's map over a continent of terrain tiles.
- The map's zoom no longer drifts out at each /reload until it opens on the whole continent: it follows only your own resizing.
- Undercity: your floor is followed along the roads you walk, not onto a walkway overhead, and taken again after you drop down a floor: no more "Take the stairs down" or "17 yd down" where you already are.
- The GPS map as the minimap: the game's quest area circle no longer comes back over it; with Quest Areas off, the game's show instead.
- In the Deeprun Tram the route is followed like a flight ("Riding the Deeprun Tram to Stormwind City"), not worked out again from inside it.
- A flight to Undercity off the route's way is followed as a flight: where it lands, when, the arrow paused.
- "Close the map when I start moving" closes it with the search open too, and the map menu and search with it.
- Standing in a building in Stormwind, Orgrimmar or Darnassus shows its inside map, as hovering it does.
- The Deeprun Tram's map is drawn on its world map, not on black.
- Hovering a big cave or cavern shows its inside map (Blackrock Mountain, Feralas's and Tanaris's caverns), and Ironforge's.
- Zoomed in over Undercity or Ironforge from outside, the whole city's map shows.
- Routes from Thunder Bluff to the Camp Gev'rek zeppelin no longer go round the Barrens for the first few seconds.
- Ironforge's inside map on clients in other languages (the mountain's terrain showed instead).
- Flight times are learned on flights taken with no route set.
- OpenMap: Reset to defaults now puts the continent-to-world stage back to the shipped one.

## 1.3.1

### Fixed

- Stutter in Undercity and on flight paths with the map open.
- Routes no longer land and take a second flight mid-way when one flight goes straight there.
- /agps show, hide and toggle open and close the map in minimap mode and in the world map, as the key does.

### Changed

- Roads: new road in Mulgore, east of Thunder Bluff.
- Routes use a road's loose end across open ground when the roads go far round (Thunder Bluff to the Camp Gev'rek zeppelin).

## 1.3.0

### New

- OpenMap: zoomed in, hover any building or cave on the map to see its inside map; a slider in Options > Map sets how close.
- Stormwind's buildings have inside maps too, as Orgrimmar's; its streets show the terrain.
- Hover any cave, zoomed in, to see its whole map, as opened from its icon; its edge a thin black outline as buildings'.
- OpenMap: a cave's or building's inside map shows over the terrain with its black outline, never on its world map's parchment.
- Click a building's inside map to hold it for a while (Options > Map), shown with any other you hover; right-click to put it away until the mouse leaves.
- Inside maps show the NPCs who offer something there: trainers, vendors, repair and more by their icon, others as a dot; hover for the name.
- Round icons on the map and minimap, in a gold ring or a class trainer's class color (Options > Map icons, on by default).
- Icon size: small, medium or large map icons, party and raid members' too (Options > Map icons).
- Sliders in Options > Map icons for how far out each kind of icon still shows: herbs, ore, city locations, pins, caves and more.
- Opening the GPS map from the minimap square keeps the square as it is, both shown (Options > Map, on by default).
- A Quick Search key (Options > General) opens the map with the search box ready to type in.
- Search for an item a vendor sells ("sharp arrow", "ice cold milk") to find the nearest vendor that has it; opening a vendor's window learns its real stock.
- Quick Find: a quick button above Search Places for a stop at the nearest repair, vendor, innkeeper, flight master and more (hunters: arrows or bullets); right-click lists them all.
- Hover our icons on the minimap for their name: an NPC as "Karus (Banker)", a city place by its NPC, pins, herbs and more.
- Double-click a quest in the quest log, the objective tracker or Questie's tracker to route to it, or add it to your route.
- Closing the map with stops picked but not confirmed starts the route.
- Search: type what and where together, "tailor tarren mill", "repair undercity", "brill innkeeper".
- Search: the start of a kind is enough, "rep", "vend", "inn" (three letters or more).
- OpenMap: sliders in Options > Map for how far out the terrain gives way to the zone map, the zone map to the continent map, and the continent map to the world map, each with a transition slider for how long it blends.
- Road and wall tools: a Magic Eraser puts the map's own roads or walls back wherever you drag it (Ctrl + mouse wheel sizes it).
- Road and wall tools: Restore Zone and Restore Continent put a whole zone or continent back as the map has it, after asking.
- Road and wall tools: Shift-Click Drawing (on by default), so the tools draw only with Shift held and a plain drag pans the map.
- Routes through the other faction's territory are drawn red on the map and minimap, and you're told where in chat and the directions.
- OpenMap: inside a building the terrain shows round its rooms, on the map, the minimap and the world map.
- Search: "repair" and "vendor" list the vendors you've talked to, nearest first; "class trainer" finds trainers you've talked to as well.
- Search finds every NPC of your faction (and neutral ones) without talking to them first: by name, title, "repair", "innkeeper", "banker" and more, nearest first.
- Search: a Pin button beside each NPC and city place pins it on the map for good, with an icon for what it is.
- Other addons can now act on Shift-clicks on NPCs.

### Changed

- Search Places: its hover is just the how-to; what it finds and the Pin button are explained in Options > Help.
- Orgrimmar and Darnassus: out in their streets the map shows the terrain, not the city's model art; inside one of their buildings, that building's map alone with the terrain round it.
- A building's inside map over the terrain has a thin black edge round its own shape, not dark squares.
- The road and wall tools are one Map Editing button (Options > Tools: Map editing tools). Open, the roads and walls show; it closes by itself after 2 minutes unused (adjustable).
- Road Tools and Wall Tools glow in the open Map Editing menu until one is turned on.
- The Magic Eraser shows its whole circle filled, and its stroke as wide as the circle.
- The tutorial's list marks sections (new) or (updated) since you played them; the road section covers Map Editing and the Magic Eraser.
- A cave's or city's map you opened closes by itself, right where you are, once you pan far away or zoom well out.
- Inside maps show NPCs of both factions; the other faction's city guards are hidden.
- A whole city's inside map (Undercity, Ironforge) doesn't show its NPCs: only a building's own inside map does.
- "Key doesn't show the map in combat" is on by default, and covers the Quick Search key too.
- OpenMap: the terrain slider's transition is gentler and goes further in.
- Smaller stairs icons on the route.

### Fixed

- Orgrimmar: walked down into the inn, Innkeeper Gryshka is no longer shown "below you" with the route going out and round.
- A stop off the roads is reached from the nearest road on its other side too, not the long way round (Duskwood's river below Elwynn).
- Other addons' own windows (StreetView's viewer) can show over the map opened out of the minimap square.
- Inside maps in Orgrimmar, Stormwind and a few other places no longer draw a big box of the street's art askew round a building (its bank, the Hall of Legends).
- Orgrimmar: flown in or up the Wind Rider tower's ramp, the Wind Rider Master on top is no longer "above you", and you arrive.
- With the GPS map as your minimap, the map grown out into its window takes Map opacity again.
- Avoid the other faction's towns: a stop just outside one no longer counts as in it, so the route goes round it (Southshore as Horde).
- The directions' "Through enemy territory" line goes away once the route shown no longer passes the guards.
- Leaving a capital on foot, the walk goes straight across the land past its gate (Orgrimmar across the Southfury River), not round by the roads or a flight.
- OpenMap: Undercity and caves show the terrain round them too, like buildings.
- Flights, zeppelins and boats keep their light blue dotted line when the trip has several stops.
- Avoid zones too high: the road through one (with the usual warning) wins over a long swim round it.
- Avoid the other faction's towns: routes bend round single guard posts, and a safe way round is taken unless it's 30% slower; then you're asked whether to risk it.
- Zones too high for your level are asked about once per trip, in one popup.
- No more straight-line swims down the coast in place of the road (Tarren Mill to the Wetlands as Horde).
- While a new route is still being checked, it shows the walk instead of a far-off flight it may not take.
- Less CPU while walking with the map zoomed in on a route.
- Less CPU and fewer hitches while walking off the route among a town's buildings.
- Roads: new roads in Ashenvale.
- Roads: new roads in the Badlands, Loch Modan and the Swamp of Sorrows.
- Roads: stray roads removed by the Southfury River in Durotar.
- Questie's icons show on the GPS map again with Questie 12.9.0.
- Quest areas in the world map view are no longer drawn twice (too dark).
- Seamless map: roads and walls stay shown a little past the terrain, and are left out further out (also with the road and wall tools on) to save performance.
- Every addon's icons on the game's world map now show on the GPS map too, not just those of the common map libraries.
- A stop at an NPC in a capital city or a cave is routed to that NPC's floor (the Cleft of Shadow, Undercity's rings, upstairs shops), guide steps included.
- Routes in caves and mines with floors over floors (Fargodeep Mine, the Wailing Caverns' cave and more) take their ramps to the right floor, and a stop on the ground over a mine stays on the ground.
- Routes no longer hop over a cliff or wall to a road (the dotted line) when a road can be reached over open ground.
- Undercity: standing on the ring under a walkway, a nearby stop is no longer routed up and round the Trade Quarter or shown "below you"; talking to an NPC there sets your floor.

## 1.2.8

### Fixed

- Stuttering while running through a city with a route on.
- A flight path learned by talking to the flight master (without opening the flight map) is no longer forgotten after logging out.
- Roads: better roads at Splintertree Post in Ashenvale.
- Routes out of Undercity's Sewers follow the tunnels and stairs out into the city.

## 1.2.7

### New

- Option to route to the quest you pick in your quest log or objective tracker (Options > Routing).
- Route Here: a button in the world map's quest details, and in the quest log's and objective tracker's right-click menus.
- Debug log in Options > Help: tick it, do what goes wrong, then export it to send with your report.
- A herb or vein you gather that the map hides (its layer off, or not picked in Find Herbs and Ore) now says so in chat.

### Changed

- The road and wall tools, and the roads and walls shown, turn off after 2 minutes without using the map (it says so in chat).

### Fixed

- Less CPU use with the GPS map in the game's world map, and zoomed far out.
- Short stutters while a route is active, when it passes a flight master you haven't learned yet.
- Roads: new and better roads in The Barrens.
- Roads: new road in Ashenvale.
- Roads: new roads in Stonetalon Mountains.
- Herbs and ore you hover on the minimap are saved again, with the GPS map as your minimap too.
- The map in the game's world map is right on the first open after a /reload (it was zoomed in, with no route).

## 1.2.6

### New

- Polestar Route: follows your Polestar guide, each step your next stop; on by itself with Polestar installed, its quick button turns it off.
- Questify Route: the same for your Questify guide.

### Fixed

- Stutters with the map in the game's world map, when the view was near a zone's edge.
- RestedXP Route: already at the place a "travel to" step leads to (Apothecary Zamah in Thunder Bluff's Pools of Vision), the route goes there, not back to the way in.
- Walks off the roads can swim across the sea over a steep seabed (Alterac's coast to Silverpine), instead of going the long way round.

## 1.2.5

### Changed

- Options: "Show the GPS map in the game's world map" is at the top of the Map page.
- Options: the settings for the game's minimap, and the map window's opacity, fading and turning, say where they apply and are grayed out where they don't.

### Fixed

- In the game's world map, the map no longer fades or lets clicks through while you move; it fades with that window.
- With the map as your minimap, opening it from the square in a fight no longer leaves it the square's size, and sending it back no longer leaves it big without its buttons (asked for mid-fight, it goes back once the fight ends).
- With the map as your minimap, the game's minimap shows in its corner while you open the map during a fight.
- With the map in the game's world map, the logo, the minimap button and the key no longer fail in combat ("Interface action failed because of an AddOn"): during a fight the map opens in its own window instead.
- Fewer short stutters while a long route is being worked out.
- Questie's and other addons' icons on the map show their own tooltip when hovered, not "Another addon's map icon".
- Other addons' icons no longer jump out of place for a moment when zooming the map in the game's world map.

## 1.2.4

### New

- Directions say when to enter or leave a cave, go into or leave a building, and cross a bridge.
- The map's search finds the cities' and towns' trainers and services by their names in the addon's language ("Bergbau"), and the map shows those names.
- Option to remake the quest route by itself when you pick up or finish a quest (Options > Routing); the first click on the pulsing Sprint icon offers it.
- Quest stops you remove stay out of the quest route when it's remade.
- Option to keep AzerothGPS's messages out of the chat window (Options > General); /agps commands still answer.

### Changed

- Roads: better roads in Stonetalon Mountains.

### Fixed

- Thunder Bluff: the route to the lower bridge to Elder Rise goes through the tent at its end, not around it.
- Orgrimmar: routes from the Valley of Strength to the Valley of Spirits and the Cleft of Shadow go up the Wind Rider tower's spiral, not around by the Drag.
- With the map closed or as the minimap, questions like Keep / Leave Out for an elite quest pop up next to the directions.

## 1.2.3

### Changed

- On a quest route, finishing a quest makes the Sprint icon pulse too: click it to add the turn-in to your route.
- Roads: new roads in The Barrens.

### Fixed

- In the game's world map on Zephras Isle, the game's own map no longer shows as a small picture over the GPS map.

## 1.2.2

### New

- Profiles: save all your options under a name, and choose which profile each character uses (Options > Profiles).
- As the minimap, you choose how long the opened map waits before it goes back to its corner, or never (Options > Map).

### Changed

- Reset to defaults in the options asks first.
- The direction arrow and the directions are unlocked on a new install: drag them into place, then right-click either one to lock them.
- If yours were locked, they're unlocked once, with a popup that says so and offers to lock them again.
- Question popups have the AzerothGPS title bar and logo, like every other window.
- The map's bottom-left button is named Map Menu.
- Roads you draw or record show green and your walls yellow, so you can tell them from the map's own.
- The route updates as soon as you draw a road or a wall, not when the tools are turned off.
- As the minimap, a left-click on the AzerothGPS minimap button opens the map and sends it back, like the square's logo.
- The minimap square follows the game's controller UI when it is switched on or off.

### Fixed

- In the game's world map, the map's buttons are no longer covered by map icons, other addons' included.
- With the game's controller UI on, no more "blocked from an action" errors: the GPS map opens in its own window there, not in the game's world map.

## 1.2.1

### Fixed

- As the minimap, the square no longer shows a dungeon's map: not on the way in, not after leaving, not after a /reload, not when the opened map is sent back.
- As the minimap, the square is no longer black on the way into a dungeon until you move.

## 1.2.0

### New

- RestedXP Route: follows your RestedXP guide, each step your next stop; on by itself with RestedXP Guides installed, its quick button turns it off.
- Zygor Route: follows your Zygor guide the same way; on by itself with Zygor Guides installed.
- The GPS map can replace the minimap: a square in the minimap's corner in three sizes, opened to the whole map with a click or the show/hide key (Options > Map, or /agps replace).
- As the minimap, the opened map goes back to its corner after 5 quiet seconds; options send it back when you move or when combat starts.
- The GPS map can show in the game's own world map window instead of its own, with its route, buttons and map styles (Options > Map).
- Other addons' world map icons (quest helpers, guides, waypoints) show on the GPS map too; double-click one for a stop there.
- In the game's world map, double-click any icon (quests, other addons' icons) for a stop there.
- AzerothGPS shows its text in your game's language (all WoW languages); Options > General or /agps language picks another.
- A Help page in the options: what's new, the commands, the website and Discord, and sharing map data.
- A short tutorial shows the main features on your own map, offered at first install and after big updates; replay any part in Options > Help or with /agps tutorial.

### Changed

- Options reorganized: one page for the map (its style, the minimap, its window) and one for its icons; dependent options are indented and grayed out.
- Every AzerothGPS popup window has the AzerothGPS logo on its corner.
- Double-click the GPS map's logo to minimize the map to just the logo; double-click the logo again to bring the map back.
- Right-click the GPS map's logo to open the options.
- Less CPU while standing still, most of all with a route set.
- As the minimap, the square always shows the OpenMap map, whatever map style is picked.
- Options: a search box at the top filters the settings as you type.
- As the minimap, the square shows the game's own minimap inside dungeons, raids, battlegrounds and arenas, so it still follows you there.
- No direction arrow or directions in battlegrounds and arenas.
- As the minimap, the game's zoom buttons sit in the square's bottom right corner and its day and night button on the top right corner.
- Picking another language shows an Apply button that reloads the UI.

### Fixed

- Roads: new roads in The Barrens.
- Roads: new road in Stonetalon Mountains.
- Roads: new road in Searing Gorge.
- Routes between Ashenvale and Stonetalon Mountains go through the Talondeep Path instead of around by the Barrens.
- Routes between the Western and Eastern Plaguelands can go through the Terrorweb Tunnel.
- Talking to a flight master no longer works the route out again unless you learned a new flight path.
- A newly discovered flight path is used in routes right away, without opening the flight map.
- Routes into Un'Goro Crater go through the pass from Tanaris, not over the crater's wall.
- The route to Orgrimmar's transmogrifier goes down into the Cleft of Shadow.
- In Darnassus, a route from partway down the spiral stairs carries on down instead of climbing back up.
- The arrival confetti and fireworks now play, on arriving and on Try It.
- The map no longer stops redrawing when the game hides a teleport's cooldown.

## 1.1.16

### New

- Questie's "Set TomTom Target" (right-click a tracked quest) adds that spot to your route, with or without TomTom.
- Ctrl + left-click a stop on the map to copy it as a /way line.

### Changed

- Horde Skyborne start out knowing the Thunder Bluff and Orgrimmar flight masters, so routes fly between them.
- A route to another continent stays on the seamless map: it zooms out to show both ends instead of switching to the world map.

### Fixed

- Roads: a new wall in Darkshore.

## 1.1.15

### Fixed

- OpenMap shows Zephras Isle's revealed map, not its blank parchment.

## 1.1.14

### Changed

- Quest Route: a quest with its area in more than one place goes to the place that fits the route best.
- Quest Route: when a quest leaves the route (done or removed), the rest are put in the best order again.
- Quest Route: red quests (5 or more levels above you) are offered to leave out, as group quests are.
- The detour to a flight master you haven't learned follows the roads where it can.

### Fixed

- The Discord invite link works again.
- A wall drawn with the wall tools changes the route right away, not only after the tools are turned off.
- "Turn the map with me" turns the OpenMap map again at the usual zooms.

## 1.1.13

### New

- Find Herbs and Ore (map menu) shows only the herbs and veins you pick, and each node on the map shows the icon of what it gives.

### Fixed

- Routes to a stop deep in a cave, like Ban'ethil Barrow Den, go round to its way in instead of straight over the hill.
- The route on the game's minimap no longer flickers off and on while you walk.
- Roads: a new road and walls in Teldrassil.

## 1.1.12

### New

- The Ruins of Lordaeron and the Hall of Thanes show their bosses, the usual way through and the boss route on the dungeon map.

### Fixed

- Zoomed out on the OpenMap map, your quests' objectives and turn-ins stay on the map.
- The minimap shows only the way to your next stop, not later stops' paths or the one on the land over Undercity.
- The direction arrow no longer swings toward the route when you head the right way a little beside it, in cities or out on the roads.
- WoW Forever's own herbs and ore veins, like Stunted Silverleaf, are saved on the map when you gather them.

## 1.1.11

### Fixed

- Characters with the same first name no longer share their route, flight paths and hearthstone home.
- Search Places finds the weapon masters for "weapons trainer", and generic searches work in the plural ("flight masters").
- Coming down a building's stairs and walking out, routes no longer send you back in and up the stairs first.
- Routes that save your hearthstone for after a stop now say so, even with the steps collapsed.
- Only real herbs and ore veins are saved on the map: no more quest creatures or ground pickups as herbs.

## 1.1.10

### New

- Options > Window: confetti or fireworks when you reach your trip's last stop (or none).
- Options > Window: a color for the map window's frame, its buttons and its X.
- Options > Window: the route in blue or a rainbow.
- Options > Window: a legendary weapon charm hanging from the AzerothGPS logo, swinging as you go (off by default).
- Options > Routing: Road tolerance, to keep routes on the roads more or cut across open ground more.
- Every dropdown in the options is the game's own.

### Fixed

- The window frame's button colors change only the map window, not the options window or popups.

## 1.1.9

### New

- Search Places finds your faction's trainers and services in the capitals and starting towns without talking to a guard first ("Rogue Trainer", "Skinning Trainer", "Bank").
- Search Places understands "Class Trainer", "Profession Trainer" and "Flight master", and lists the nearest first with how far each is.
- Caves and mines such as Fargodeep Mine and the Burning Blade Coven show a full map of their own, inside them and when opened from the map.
- The teleport button shows the time left while the hearthstone or teleport is on cooldown, and says when it's ready if clicked.
- When your hearthstone or a teleport comes off cooldown, the route is worked out again to see if it's quicker with it.
- For the released WoW Forever: install into `World of Warcraft\_forever_\Interface\AddOns`.
- The map zooms seamlessly out to the whole world: past the land, the mouse wheel goes on through zones and continents on a stitched world map, and back in to the roads.
- Four map styles: OpenMap (the new default), Terrain, World Map and No Spoiler Map, in the Map Style buttons, Options > Map and /agps style.
- Maps on the old default Terrain style move to OpenMap; Terrain is one click away in Map Style.
- Past the coast and the edge of the land, the zoomed-in map shows the world map's sea and coast instead of black, fading in right along the shoreline.
- City, dungeon and cave maps zoom out to the world too, and back in to them.
- Dungeon, cave and building maps show the world map around their rooms instead of black, with a soft edge.
- Point at a zone on the zoomed-out map for its name and levels.
- Zephras Isle shows on the zoomed-out world map as an island in the sea, and zooms back in to its terrain.
- Zooming in, the zoomed-out map goes from the world to the zone maps, then to the terrain close in.
- New option (Map): Show Only Explored Areas, for the zoomed-out map.
- Right-click on the map zooms out a few steps on the same spot, up to the whole world.
- /agps follow puts the map back on you.
- The direction arrow and its directions are two windows: drag the arrow off to move it on its own, or drop it against any side of the directions to snap it there.
- New options (Directions): Arrow size, Text size, Directions background, Show the directions and List the stops only. Arrow background is the arrow's alone.
- Thanks to jigrobbulus, creator of [OpenMap](https://www.curseforge.com/wow/addons/openmap), for making it open source so its stitched map could be built into AzerothGPS (credited in Options > Help improve).

### Fixed

- Resizing the directions from their corner no longer sticks.
- On a square minimap from another addon (such as EllesmereUI), the route and icons reach its corners. Options > Map has a Minimap shape setting too.
- The minimap button stays in another addon's button drawer instead of jumping back over the minimap.

## 1.1.8

### New

- Pick the color of a dungeon's dotted path with the Path Color button at the top right of its map.
- New option (General): the show/hide key doesn't show the map in combat.

### Changed

- Icons on the minimap is off by default (Options → Map → Icons on the minimap to turn it on).
- Roads: new roads in Orgrimmar.
- Roads: a new road up the stairs in Ironforge.

### Fixed

- In Darnassus, the route to the Rogue Trainer goes down the spiral stairs to his floor and back up.

## 1.1.7

### New

- Quest areas are tinted inside, so you can tell you're in one at any zoom.
- Starting to draw a road by hand suggests Record instead, which keeps the floors and stairs (Options → Tools to turn it off).
- Fall into a capital's canal or lake and the route swims you to the nearest way out, not up the wall.
- The map's icons show on the game's minimap too: pins, herbs and ore, party members, city places, docks and entrances (Options → Map → Icons on the minimap).
- 16 dungeons have their world map: under the dungeon's own map in the terrain view, on its own in the world map styles.
- **For plugin addons (API 17):** button colors in the window frame look, on every AzerothGPS window and on their own, shown true. See docs/api.md.

### Fixed

- Right after logging in with a route, the arrow no longer hitches.
- Inside buildings the arrow points at the next corner, not through the wall.
- A new route's shortcut across country is found sooner.
- Beside a building's stairs, your floor is no longer taken for the one below.
- Routes no longer climb a cliff to reach a road on a mountain ledge (the way up to Ironforge's gate).
- On spiral stairs in cities, the arrow keeps following your floor to the top.
- In Stormwind, the street along the canal by the rowboats no longer leads you off the walkway into the water.
- In Ironforge, routes from the Mining Trainer's door no longer go out over the mountain.
- In Orgrimmar, the way to the Leatherworking Trainer goes in by the hut's door, not through its wall.
- A new route shows at once, faded, while a shorter way is still being looked for.
- In the capitals, routes no longer tell you to jump out of a window or over a railing.
- Search no longer offers the other faction's zeppelins.

## 1.1.6.1

### Fixed

- Quest areas no longer go missing after a fight.
- A stop made from a quest's map icon shows its objectives and counts as done when the quest is complete.

## 1.1.6

### New

- Distances in yards, meters or feet (Options → General → Show distances in).
- Cave maps: click a cave or its entrance icon to open its map; right-click to go back.
- Routes inside the buildings of six more towns: Goldshire, Kharanos, Dolanaar, Bloodhoof Village, Razor Hill and the Crossroads.
- Routes up or down the stairs to NPCs upstairs or in cellars, in about 80 more buildings across the world.
- NPCs you talk to are remembered on their floor; routes and quest stops for them go there.
- In capitals, AzerothGPS follows your floor and says when a stop is above or below you.
- Road tools: point at a road to see its height.
- Road tools: draw on a building's floors (Shift + mouse wheel) and draw stairs with the new Stairs button.
- Road tools: Record draws a road as you walk it.
- Nothing you've built up is dropped anymore: drawn roads, trips and the places you met NPCs are kept.
- Search can find NPCs met in several places (Options → General → Search).
- Quest Route: each group quest shows as kept or left out in the directions, with a button to change it.
- Herbs, ore and city places a guard showed you now count for Save Now.
- A notice when your saved data gets large; imports too large for it are turned down.
- Less memory used.

### Fixed

- Routes go into buildings by the door, not through the walls.
- Routes into or out of a building take a shorter way outside.
- Shorter walks across country where the roads go the long way around.
- Fewer flights that save time are passed over.
- Routes off Teldrassil take the Darnassus teleporter, never a walk down the tree's side.
- Routes out of more caves.
- Fewer stutters while following a long trip.
- Less CPU on long walks off the roads.
- Less CPU drawing a large map while moving.
- Less CPU standing still, with the map idle and from the direction arrow.
- Recalculations on long trips cost less CPU.
- Routes keep being worked out with the map hidden and the arrow off.
- Map icons slide smoothly with the map while moving, not in little hops.
- Undercity: standing under a stop on a walkway no longer counts as arriving.
- Search no longer offers NPCs of the other faction (met on another character).
- Retired flight masters no longer show on the map or in routes.

### Changed

- Reports go to azerothgps.com (Options → Help improve).

## 1.1.5

### New

- **Save Now.** The game only saves addon data when you log out, quit or /reload, so if WoW crashes, the pins you made or removed, the roads and walls you drew and the dungeon entrances learned since then are lost. While there's something unsaved, **Save** and **Dismiss** buttons show over Clear Route. Point at Save to see what's waiting; click it to save right away (it reloads the interface, only when you click it). Dismiss hides them until your next change, if you'd rather take the risk; right-click Dismiss and they stay hidden until you /reload or log out, or Shift-right-click it and they stay hidden until you log out, even after a /reload. To never see them, untick **Remind me to save** (Options > General > Saving). Both are hidden in combat. The pin window also says when a pin is saved.
- **Search finds NPCs you've talked to.** The game doesn't tell addons where NPCs are, but when you talk to one (to chat, buy, train, take or hand in a quest, fly, bank), you're standing by it, so AzerothGPS remembers it by its name and title ("Innkeeper Renee  Innkeeper, Brill"). Search for it later to make it a stop. Only one-of-a-kind NPCs: guards and anyone you've met in two far-apart places (a supplier in every town) are left out. NPCs aren't drawn on the map. You can import a list of them too: tick **Import as NPCs** in the waypoint window and paste `/way` lines with their names; talking to one confirms where it is.
- **Quest route: group quests ask first.** An elite quest, or one that suggests more than one player, asks whether to keep it in the route (Keep or Leave Out), once per quest until you /reload or log out.
- **Quest route stops are done by the quest.** Reaching a quest's spot no longer finishes it. Within 80 yards its objectives show and the route waits until they're done, quests with no area too, and a turn-in is done when you turn the quest in, not when you walk up. A quest turned in, finished or dropped on the way comes off the route.
- **Sharing in a group.** In a party or raid, the directions panel has a **Share** button that puts your route's link (the quest route too) in party or raid chat for you to send. Right-click a group member's icon on the map to ask them for their route: they're asked whether to send it, and you're asked before it replaces yours.
- **Share a pin in chat.** Shift-click a pin and a line for it goes in your chat box for you to send. Players with AzerothGPS click it to add the pin to their map, icon and floor included (they're asked first).
- **Your route on the game's minimap.** The way around you and the next stop's marker show on the minimap too (on its edge while the stop is further away), turning with it if yours rotates. Options → Map: **Route on the minimap**.
- **Less redrawing.** The minimap's route is drawn again only when something on it changed, and on the map, lines that haven't moved since the last redraw are left where they are.
- **Upstairs and downstairs.** Brill's and Goldshire's trainers upstairs in the inns, and Goldshire's Warlock trainer down in the cellar, say so: "(upstairs)" in the steps, "Upstairs: ..." once you're close, a stairs badge on the stop's marker, and the route's last yards into the building dotted in purple.
- **Share your map data with other players.** The **+** window is now **Import and Share**, and it has **Copy My Map Data**: the herbs and ore you've gathered, the NPCs you've talked to, your pins, and the roads and walls you've drawn, as lines to paste anywhere (tick what to include). Players with AzerothGPS paste them into the same window and press **Import** to add them to their own map: herbs, ore and NPCs show as unconfirmed until they find them themselves, and roads and walls work for routes right away. The window says what was added, what they had already, and which lines it couldn't read and why. Pins shared in chat can be pasted in too, many at once. Everything pasted is only read as data, never run, and it only ever goes into your own map. The boxes for /way lines are now **/way as herb/ore nodes** and **/way as NPCs**.
- **An import inbox.** A tool on your PC can leave map data for AzerothGPS (herbs, ore, NPCs, pins, roads and walls, the same lines as the Import and Share window). At login AzerothGPS says what's waiting and asks before adding it to your map; say no and it's not asked again. It's only ever read as data, and it never changes your route.
- **Routes inside buildings, starting with Brill.** Brill's inn, town hall, blacksmith and farmhouse have their insides mapped, floors and stairs included. A route to a trainer upstairs in the inn goes in by the door, along the ground floor and up the stairs ("Take the stairs up"), and the stairs icon sits on the stairs, not by the trainer. WoW Forever doesn't tell addons your height, so AzerothGPS follows your floor along the building's roads as you walk: once you're upstairs, "(upstairs)", the purple stairs color and the hint go away for every stop up there, and standing under a trainer on the ground floor no longer counts as arriving. If you /reload or log out upstairs, it remembers you're up there.
- **Stairs in Undercity.** Down in Undercity, where the route goes up or down a floor, a stairs icon marks the spot on the map, as in dungeons.
- **Undercity knows which floor you're on.** WoW Forever doesn't tell addons your height, so AzerothGPS follows your floor along Undercity's roads from the lift you came down (it only changes on stairs, a ramp or a lift). Routes start on your floor, not on a walkway over your head, and "12 yd above you" works down there.
- **Darnassus's teleporter to Rut'theran Village.** The portal in Darnassus's Temple Gardens down to Rut'theran Village, and the one there back up, are part of routes now, like a lift. A route from Darnassus or Dolanaar to Rut'theran Village, or on to the boat to Auberdine there, walks to the portal and says "Take the teleporter to Rut'theran Village". Before, routes had no way down and went straight down the side of the tree.
- **Your finds stay yours.** Pins, the NPCs you've talked to, and the herbs and ore you've found are never put into AzerothGPS's own data: they're yours to share with other players.
- **No combat log in dungeons.** Entering a dungeon or raid, AzerothGPS listened to the combat log for boss deaths; this client keeps the combat log from addons, and asking for it can bring up a "tried to call a protected function" error. It's gone: a boss's kill still counts from the game's encounter events, from a dead boss you target or point at, and from right-clicking it on the dungeon's map.
- **For companion addons (API 13):** a page of their own in AzerothGPS's options window, the same Save Now button for what they keep, and a place under the map's directions panel. See docs/api.md.
- **For companion addons (API 14):** looks for the map: the player's arrow, the route's color, width, glow or a rainbow, and a tint for the window frame; and a call when a stop is reached. Only how the map looks, never what it does. See docs/api.md.
- **For companion addons (API 15):** a dropdown for their options pages, and a place on the map window's title bar, left of the close button. While one is used, the place's name sits between the logo and it, shortened on a narrow map instead of running under it. See docs/api.md.

### Fixed

- **Upstairs in Brill's inn.** A route from upstairs down to a trainer on the ground floor went straight down through the floor; now it takes the stairs down, and the directions and the map's stairs icon say "down" (they said "up"). A stop you set with a click on the map by a trainer upstairs no longer counts as reached when you stand under it on the ground floor. And after a hearthstone into the inn, AzerothGPS knows you're on the innkeeper's floor (until you walked in by a door, it couldn't tell).
- **Pasting your own map data back in.** Your herbs, ore and NPCs on Zephras Isle came back as "unknown level '2991'"; they're taken in now, like the rest.
- **The Import window's boxes tick by their words too.** Clicking "/way as herb/ore nodes" or "/way as NPCs" now ticks the box (only the box itself did, and the /way lines became stops).
- **The place name with a companion's meter in the title bar** sits in the middle between the logo and the meter, not up against the logo.
- **Flights from Undercity: the arrow window says to board.** At Undercity's flight master, the direction arrow window skipped the flight and showed the walk after it ("Arrive at" the next stop), while the map said to board the flight. It now says "Board the flight to …" too, then the walk from where it lands.
- **A /way line with no name is no longer a herb or ore node.** With **/way as herb/ore nodes** ticked, a line with only a zone and coordinates was named after its zone, and a zone with "ore" or "thorn" in its name (Elwynn Forest, Darkshore, Stranglethorn Vale) made it an ore or herb node. Such a line now says it needs a name.
- **Long routes no longer cost CPU when zoomed in.** On a long route the next turns were worked out over the whole route six times a second (for the direction arrow and the map's directions), and every redraw went over every bit of the route, near or not, so a long route cost about as much zoomed all the way in as zoomed out, around 10 to 15% of a CPU core while moving. Now the next turns are worked out once each time the route changes, only for the next stretch ahead. Each redraw, the map and the minimap only look at the parts of the route near what they show. About a tenth of the work. **Options > Performance** shows AzerothGPS's own share as you play; `/agps debug perf` lists its parts in chat, with what other addons draw on the map (such as a companion's paths) as its own line.
- **A narrow map no longer fills the screen's height.** With **Any shape**, dragging the map narrower than its quick buttons along the bottom need made it taller instead, up to the whole screen, with its title bar off the top where it couldn't be grabbed. Now the width and the height each have their own smallest size: the map stops getting narrower there and its height stays as you set it. The map is also never taller than the screen less its title bar, and the title bar and logo stay on the screen, so it can always be moved. A map already stuck that way fixes itself.
- **The Shadowvale Tomb has roads and an entrance marker.** WoW Forever's new tomb under Shadowvale, in Tirisfal's Whispering Forest, is mapped like a cave: routes go in by its way in and along its halls, and its entrance shows on the map.
- **A walk that can't be walked is planned again.** AzerothGPS plans a trip's walks to a boat or a flight master as straight lines first. When the walk it then works out still crosses a long way of ground the map data marks as blocked (straight down a cliff), the trip is planned again without that walk, and the better way is kept.
- **Off the roads, the route no longer runs back to the road and down again.** Walking across open ground toward a stop (Shadowvale in Tirisfal), the route kept going back up to the road first while the way from where you were was still being worked out, again on every reroute. A way already found from a few steps back is now picked up ahead of you, instead of only at the spot where its search started.
- **Undercity's quests are down in Undercity.** A quest route made up in Tirisfal (from Brill, say) put the stops for Undercity's quest givers on the surface above them, and the route led there, outside the city. The city's own map is now checked first.
- **More buildings are walked around, not through.** Buildings with wide doorways or open sides (most of Brill's) only had their walls traced, and routes off the roads cut straight through them. Wider openings are now closed when working out a building's ground, so they're mapped like the rest: about a quarter more ground in towns is kept clear of, and a stop inside a building (an innkeeper) is still reached.
- **Long dotted route lines no longer stop the map from drawing.** Zoomed in on a long off-road leg, its dashes ran past what the game allows ("TexCoord out of range"), and the rest of the map wasn't drawn. Lines are now cut to the map's edges first.

## 1.1.4

### New

- **Any size and shape, up to your whole screen.** The map is still square by default, and its **Size** now goes up to your screen (a 4K one too), not 800. Options, General: tick **Any shape** and the Size slider splits into **Height** and **Width**, set separately, and dragging the map's corner sets them too, to any shape (a wide map on a wide screen, say).

### Fixed

- **Zeppelin timers, timed again.** 1.1.3 added a few seconds to every zeppelin's and boat's trip, which was right for Brill and Grom'gol but put others off (Orgrimmar and Brill's ran 4 seconds late each trip). Now each keeps its own trip time, Grom'gol and Brill's as timed in game, and every one waits at the dock the 62-63 seconds they really do.

### Changed

- **Lighter on big maps.** A big map zoomed out was placing every tile and icon again on every redraw, the same ones, even when it had hardly moved. Now they stay as drawn until the view really moves (and are refreshed a couple of times a second anyway), and a map over 800 across redraws at most 10 times a second. Routes and directions are unaffected.
- **A wider direction window** by default, so "Continue straight, then slight right in 180 yd" fits on one line. If you never resized it, it gets the new width; a size you chose stays.

## 1.1.3

### New

- **Starting towns' guards give you the whole town.** Talk to a guard in Goldshire, Kharanos, Dolanaar, Brill, Bloodhoof Village or Razor Hill and every trainer, the inn and the stable master they know show on the map, as a capital's places do once you've talked to its guard. That includes the trainers they send you to outside town, named where they really are ("Sen'jin Village Mage Trainer"). Search finds them, for your faction's towns.

### Fixed

- **Questions show over the map.** "Don't use this zeppelin in routes?" and a route someone shares with you popped up in the middle of the screen; every AzerothGPS question now shows over the map while it's open (mid-screen only when the map is hidden).
- **Zeppelin and boat timers no longer fall behind.** The live server keeps each one at the dock about 2 seconds longer than the timetable had it, so a timer lost a few seconds every trip and was a minute or more off within the hour. Timed in game from Brill's tower; every zeppelin's and boat's timetable is corrected.
- **Roads on Zephras Isle:** 16 roads drawn in game, so routes there follow them.

## 1.1.2

### Fixed

- **Zeppelin and boat timers stay right.** Coming in to the far dock, a ride was taken for that dock's departure, so every ride moved its timer on by the wait there, and it kept needing to be put right. Now the ride's arrival is just that, and the time each ride really takes is learned from your rides and used in place of the estimate (the "arrives in" on board too). Timers saved by earlier versions are cleared once: a dock shows its times again after your next ride on it.
- **Group members who log out leave the map.** A party or raid member who went offline stayed on the map where they logged out; now their icon goes. In a raid, pointing at an icon says "Raid member".

## 1.1.1

For WoW Forever client 1.60.1 (interface 16001), build 70205: the map data (caves, dungeons and raids, building interiors, points of interest, terrain) is updated for it.

### New

- **Search finds your pins and city places.** Your pins show up with where they are ("Auction House  Stormwind City"), and so do the city places you know from the guards, for your faction's capitals ("Inn  Ironforge"). Pick one and it's a stop there, on the right floor. Older pins work too: where they are is worked out the first time you search. A pin made where you're standing also remembers whether you were indoors and the subzone, for telling floors apart later.
- **Search by several words:** "Inn Ir" finds Ironforge's inn, "auction iron" your Ironforge auction house pin. Each word just has to start a word of the place's name or where it is.
- **Turn off a zeppelin, boat or the tram for good.** Right-click its dock on the map, **Don't Use**, and routes never take it until you turn it back on (right-click again, **Use It**). It stays on the map, faded. Options → Routing has a **Zeppelins, boats and the tram** section listing each one your faction can take, by kind, all on by default. The Deeprun Tram's two ends have dock icons now too.

### Changed

- **Resize the map from its corner, on by default.** Drag the map window's bottom-right corner to make it bigger or smaller. The option is now **Resize from the corner** (Options → General, under the Size slider), on for everyone, including if you had 1.1.0's "Lock map size" on. While **Lock map position** is on, the corner doesn't resize either; unlock the map and it does again.

### Fixed

- A road drawn in game on the Eastern Kingdoms.
- **Route links in a raid or dungeon:** when several people clicked your route link at once inside an instance, the game's limit on addon messages could cut the end off their routes. AzerothGPS now paces what it sends to stay under that limit and resends anything the game refuses, so everyone gets the whole route.

## 1.1.0

For WoW Forever client 1.60.1 (interface 16001). This one brings new data files, so restart the game fully after updating instead of just doing a /reload.

### New

**Getting there**

- **Joining the road where it's heading.** Off the road, a route now joins it where you're going (across open ground, around fences and buildings), not back at the closest bit and round. Wander off the line and it's worked out again from where you are, so the join point moves with you. A short hop over open ground just goes straight. This replaces the old experimental off-road shortcuts, and their option is gone.
- **Buildings are in the way now.** Routes go around buildings (Goldshire's inn, farmhouses, towers) instead of through them. A stop inside one, like an innkeeper, is still reached.
- **Lifts.** Routes ride the Great Lift between the Barrens and Thousand Needles, Freewind Post's lift and Gnomeregan's, and the directions say "Take the lift down" (or up), like Thunder Bluff's and Undercity's.
- **Stairs in the directions.** In the capitals, Undercity and dungeons, the directions call out the stairs and ramps between levels, with the turn after them: "Stairs up in 10 yd, then turn left". The bends of a spiral stair don't count as turns.
- **Flight paths to pick up on the way.** When your walk passes a flight master of your faction you haven't learned, a brown line shows the little detour and the steps mention it ("Detour 388 yd to learn the flight path at Tarren Mill"). Right-click the flight master's icon, **Remove?**, to skip it.
- **Leave a ride out.** Every flight, boat, zeppelin, tram and teleport a route takes has its icon where you board it. Right-click it, **Remove?**, and the route is worked out without it, and stays that way for this route (rerouting and /reload too). For a flight, each flight master it passes over has its own icon, so you can drop just one hop. If leaving rides out means there's no way there at all, you'll see **Route not possible without** that ride, with the option to put it back.
- **Hearth or teleport from the directions.** When a route starts with your hearthstone or a teleport, a button with its icon sits in the directions panel and glows in the arrow window, right where the arrow usually is. Your click uses it; nothing ever gets used without one, and it hides in combat. New teleports: the engineers' **Dimensional Ripper - Everlook** and **Ultrasafe Transporter: Gadgetzan**. One is only suggested when it saves more than 800 yd.
- **The Deeprun Tram** between Stormwind and Ironforge, for Alliance characters.
- **Movement abilities in travel times.** Ghost Wolf, Travel Form, Cat Form with Feline Swiftness, and Aspect of the Cheetah or the Pack count in travel times, and become the walking time while they're on. The panel shows your walking time and your fastest other way to travel: a movement ability, or your mount once you can ride (faster with journeyman riding).
- **Undercity, floor by floor.** Routes follow every floor (walkways over the bank's level, the canal walks under the bridges, the Magic Quarter's rooms), picked by your height and the stop's. Trips across town are shorter and no longer cut through floors, over the canals' rims or out over the Ruins' walls.
- **A route to another continent** is shown on the world map first, then the map follows you again.
- **City places** a guard showed you can be double-clicked into stops, and a stop down in a city takes the lift.
- **More roads** on Eastern Kingdoms, drawn in game.
- While a route is being worked out, now and then a Murloc does the thinking (Mrglglglgl), or the gnome engineers ("Spinning up the Route-o-Tron 3000...") or a goblin ("Time is money, friend! Routing...").

**Dungeons and raids**

- **Wings get their own icons.** Scarlet Monastery's Graveyard, Library, Armory and Cathedral, Dire Maul's East, West and North, Stratholme's Main Gate and Service Entrance, and Maraudon's Orange and Purple each have an icon, named so you know which door is which. A wing's map shows just its bosses, its usual way through from its own door, and its own boss route; inside, the map goes with the wing you walked in through. Maraudon's inner bosses belong to both sides. Uldaman's back way in and Gnomeregan's Train Depot get named icons too, and show the whole dungeon.
- **Mark where you are in a dungeon.** The game hides your position inside, so double-click the dungeon's map where you are and your class icon goes there (right-click it to clear). The panel at the top shows the controls, with right-click a boss to mark it defeated.
- **A stop picked in a dungeon's map** (a spot, a boss or a pin) goes on the dungeon's entrance out in the world, since that's where you're actually heading.
- **Blackwing Lair** (through Upper Blackrock Spire) and **WoW Forever's own dungeons and raids**: their maps, bosses and entrances. Entrances we don't know yet are learned when you go in; share them with **Copy Map Data...**.
- **Cave and mine entrances on the map** (double-click one for a stop), in the map menu's new **Caves/Dungeons/Raids** group.
- **The Defias Hideout** under Moonbrook has its roads, down the spiral stairs and the ramps to the Deadmines' door, and the dungeon's entrance shows on its map. A route to the Deadmines from outside takes you to the Hideout's way in, and its map shows the way down from there.

**The map**

- **Pins.** Shift + left-click the map, **Create Pin**, give it a name and any icon in the game (the same list a macro uses). Where floors stack up (a dungeon, Undercity, a cave), pick its floor too. Double-click a pin for a stop, right-click to remove it. Pins are kept for all your characters and can go out with your map data. Options → Tools: **Pinning**; Options → Map: **Pins**.
- **A bigger map shows more.** Resizing the window keeps the scale, so you see more of the world instead of the same bit bigger, and past 450 wide you can zoom out further too.
- **Resize from the corner.** Turn off **Lock map size** (Options → General, under the Size slider) and drag the map window's bottom-right corner to make it bigger or smaller.
- **On a zeppelin or boat, like on a flight:** once AzerothGPS sees it leave the dock, the panel and the arrow say "Riding the zeppelin to Brill, arrives in 1m 15s", counting down by its timetable, with the walk on from the other dock after it (it used to keep showing the way to the zeppelin you were already on).
- **Share a zeppelin's or boat's times.** Shift + left-click its dock (or the route's ride icon there) once AzerothGPS knows its timetable, and a line like "Zeppelin from Brill to Grom'gol Base Camp: arrives in 2:10, leaves in 3:10" goes in your chat box for you to send.
- **Map pins, as on the game's world map.** Ctrl + left-click the map to drop the map pin (a diamond, the game's own waypoint), Shift + left-click it to link it in chat, Ctrl + left-click it again to remove it. It stays through reloads and logouts and isn't shared with your map data. Click a map pin someone posted in chat ("[Map Pin Location]") and it's a stop (Options → Routing: **Map pin links add stops**).
- **Your group on the map,** as round class icons in their class color (Options → Map, Party members). They don't need AzerothGPS themselves.
- **Heading-up:** with "Turn the map with me" on, your arrow sits low on the map, so more of the road ahead shows.
- **Right-click inside a building** shows the outside first; the next right-click, the continent's map.
- **Right-click in Undercity or Ironforge** shows the terrain around the city, zoomed out, and you can drag and zoom it anywhere (it used to jump to the continent's map, and the land past the city stayed black). Recenter for the city's map again.
- **The capitals' districts** are named on the map when zoomed in, like Undercity's: Stormwind's Trade District and Old Town, Orgrimmar's Valleys and The Drag, Ironforge's Wards, Thunder Bluff's Rises, Darnassus's Terraces.
- **Zephras Isle on the world map,** as a framed picture at the top; click it to open the island. On a continent's map, the zone under your pointer lights up.

**Settings and sharing**

- **Performance options** (Options → Performance) for older PCs, with a live readout of how much time AzerothGPS is taking:
  - **Map redraws per second** (5 to 30, default 20), the biggest saving: at 10 the map needs about half the work.
  - **Work out a route you've left at most every** 2 to 10 seconds.
  - **Stops routed and drawn ahead** (1 to 8, default 3). Every stop keeps its marker and its place in the fastest order; the ones further on show an estimated distance until they're routed.
  - **Gentle background work:** fewer stutters, routes take a moment longer to appear.
  - **Turn the arrow every frame,** or 20 times a second.
  - **Use Low-End Settings** turns them all down at once; **Restore Defaults** puts them back.
- **Pick what Copy Map Data... includes:** Roads, Walls, Routes and Pins, each with how many you've got, all ticked unless you untick one. **Routes** are the ways you went when you beat the estimate, kept as you play (on your PC). Dungeon entrances you found always go along. The old **Share drawn roads and walls** and **Share faster trips** options are gone; these checkboxes decide now.
- **New defaults:** the map is 450 wide, Quest Route and Use Hearthstone live in the map button's menu, and in combat the map stays shown, fully opaque and clickable (Options → Opacity). Your own settings stay as they are; Reset to defaults takes these.
- **Road and wall tools:** the road tools show the road network while they're on, "Show extracted roads" and "Show extracted walls" are one button now (**Show Roads and Walls**, under Undo), and Undo takes back your last road or wall change, whichever came last.
- **Fixing floors over floors** (Undercity, under Orgrimmar's Drag and Stormwind's bridges, caves and mines): with the road or wall tools on, **Shift + mouse wheel** picks the floor you're editing. The hint under the map says which one ("Editing: floor 2 of 3 here"), and what you draw or erase changes only that floor.
- **For other addons:** API versions 3 to 12 (HoldMap with a map style held while it's on, icons in overlays, popup windows in AzerothGPS's style, Shift-click on a dungeon boss handed to another addon (OnIconShiftClick), LookAt, Follow, ShowMap, ShowWorld, ToContinent, SaveView and RestoreView, TopPanelInset). See docs/api.md.

### Changed

- **Sharing a route in game is a link now.** "Link To" a player or your group (Import and share waypoints) puts a short line in the chat box, "[AzerothGPS Route: 3 stops]", for you to send like a map pin. Players without AzerothGPS only see that line. AzerothGPS users click it to get your route, and are still asked before it replaces theirs. Nothing arrives unless you click a link, so no more surprise popups in the middle of a run.
- **Zones way above your level:** "Keep this route?" now comes before the route is drawn or followed, and it's asked again if you leave a ride out and the new way runs through one. A quicker safe way, like the tram, always comes first.
- **No more straight lines over mountains.** When there's genuinely no way to walk somewhere (no roads join up and a wall or a mountain's in the way), you get "No way there found" instead of a line over the top. Across open ground or water, a straight line still counts.
- **Flights at a low level** are weighed against the walk as it's really routed, so you'll fly when walking would go the long way round zones too high for you (like Brill into Arathi Highlands at level 14).
- **The directions** say what to do now and then the next turn: "Continue straight, then slight right in 13 yd" ("Slight right now" at the turn).
- **In Ironforge and Undercity** the city's own map stays up while you're in town, wherever you pan or drag, and zooming out stops at the city. Right-click for the outside. Coming into town zoomed way out, the map zooms in to it.
- With the window frame on, the place you're in ("Undercity") is in the title bar instead of "AzerothGPS"; the coordinates stay at the bottom.
- Every popup (Create Pin, Your Map Data, the waypoint windows) has the map window's frame now, and the yes/no questions have it without a title bar.
- Changing a route option (flight paths, the hearthstone, teleports, the zones or towns avoided) works the trip out again right away.
- A shaman with Astral Recall ready gets that instead of the hearthstone (same trip home), so the hearthstone stays ready for later.
- "Route there anyway?" is remembered for the route, even after a /reload.
- The last stop clears as soon as you reach it.
- With a stop down in Undercity, only the city's stops keep the order you placed them; the rest go in the fastest order.
- The map window sits under other windows.

### Fixed

- **Zeppelin and boat timers after a server restart:** riding one again resets its timer, and the restart's shift no longer bends the timetable for the rides after.
- **Brill to Grom'gol takes the direct zeppelin** again, not two zeppelins by way of Durotar. Zeppelin and boat times now come from the server's timetable.
- **The bat out of Undercity:** while it flies you through the city and its sewers, the route is the flight ("Flying to The Sepulcher, lands in..."), not a walk back to the flight master that kept getting longer.
- **Lag:** the first route after a /reload and very long walks are worked out in the background (no more freeze); recalculating a route with a flight in it; riding a zeppelin or boat no longer reworks the whole route; the first road display after a /reload, and each road or wall edit.
- **The capitals' roads are their streets now.** Stormwind's (and Ironforge's, Orgrimmar's, Thunder Bluff's and Darnassus's) roads were a jumble over every floor, some running out over the water. They now follow the streets the guards walk, with ways to every trainer, bank, inn and flight master.
- In the capitals, routes no longer climb onto a ledge or balcony and jump back down to a trainer underneath (Ironforge's Mystic Ward and Hall of Mysteries).
- Talking to a guard in Stormwind, Ironforge or Darnassus only showed the place you asked for; now all of that city's places show, like in the Horde capitals.
- In Ironforge, routes cut straight across the Great Forge and the Forlorn Cavern's pool instead of following the halls.
- **Thunder Bluff's lifts:** routes into and out of the city take them now, and two ways out that ran straight down the mesa's cliff are gone.
- Routes out of Stormwind went straight through the city wall: a road drawn in through its gate went missing once it was in the data. Drawn roads always stay now.
- **Dungeon routes** jump between floors much less: 16 of the boss routes that used to are fixed.
- **On a road, routes keep to it** unless a cross-country way onto another road saves a fair bit (on Mulgore's road the route kept flipping between the road and a shortcut).
- While riding or walking past ground the addon was still checking, the route vanished every few seconds behind "Working out the route...". It stays up now while it's reworked.
- When a route started with your hearthstone, the direction arrow gave the turns of the walk after it. It now says "Use your Hearthstone" like the route's first step, with the button.
- Stormwind's map flipped between the city's own map and the terrain as you zoomed; Stormwind keeps the terrain map now.
- A route out of Ironforge zoomed its overview out over the city's map into the black; it shows the land around now.
- The map stayed on Ironforge's outside after making or canceling a route out of the city.
- The map's title says the city you're in (Ironforge, not Dun Morogh), and it's centered.
- The corner logo stands on its own without the circle, and it's sharp.
- City places, pins, stops made from them and party members' class icons looked grainy; they're drawn at a size the game shrinks cleanly now, and sharp. Place names and city labels on the map are crisp too (they sat between screen pixels and looked smeared).
- The Deeprun Tram's map was blank.
- A zeppelin to Zephras Isle had no line on the map.
- A dock that was a stop lost its countdown.
- A straight line over the hills could replace the roads after standing still for a while.
- A flight could stop being suggested after adding a stop elsewhere and taking it back.
- Roads vanished from the map when zoomed out (road and wall tools).
- Ironforge's roads, and road tool edits there, didn't show on the city's map.
- Clicking the open sea on a continent's map opened a black terrain view.
- The "lands in" countdown on a flight stayed stuck at the flight's full time, and flight times were never learned. It counts down now, along the flight's path through any stops, which the map draws too.
- A character that knew no flight paths yet got no detour to learn one it walked past.
- A stop in the other faction's town (Dun Garok, from Tarren Mill) was reached by a straight walk over the hills instead of the road in: the guards of the town you're heading to (or leaving) no longer push the route off the road. Passing other towns still bends the route around them.
- A boss's kill sometimes didn't count, so the boss route kept sending you back to it (no kill reported by the server). A boss you see dead, targeted, moused over or looted, counts now, and where the game hides who died, right-click a boss on the dungeon's map to mark it defeated (or not).
- Right after logging in (a new character above all), your flight paths and faction could be saved under "Unknown" instead of your character.

### Known limits

- Party members show only where the game gives their position, so not inside dungeons.
- In some dungeons with floors stacked on floors (Blackrock Spire and Depths, Temple of Ahn'Qiraj, Scholomance) the gold line can still jump between floors in places.
- Zeppelin and boat countdowns start once you've ridden that one, since the game doesn't tell addons where they are.

## 1.0.7

For WoW Forever client 1.60.1 (interface 16001). New data and image files are included, so fully restart the game after updating, rather than just /reload.

### New

- **Dungeons and raids:** 25 of them (from Ragefire Chasm to Naxxramas) have entrance icons on every map style (the map menu's "Dungeons and raids" group turns them on and off). Click one for its map:
  - the game's own map of it, floor by floor with the **+** and **-** buttons at the top left (the mouse wheel still zooms);
  - its bosses, numbered in the usual kill order (optional ones marked);
  - a gold line for the usual way through, boss by boss, with stairs icons where it goes up or down a floor.

  Right-click goes back to the map you came from.
- **Boss route** (map menu): a route through a dungeon's bosses in the usual order. Each stop is done when its boss dies, not when you get there, and a boss already down is left out.
- **Inside a dungeon** the game hides your position from addons, so the map shows the dungeon itself: the bosses you've killed fade, the stretch of the gold line to the next boss lights up, and the panel says which boss is next ("Next: Sneed (2 of 6)").
- **Zones too high for your level** (Options → Routing, on by default): routes go around zones whose levels are red for you, when there's another way. Routing to a stop in one, or along the only way there through one, asks first, on the map.
- **Zeppelin and boat docks** show on the map with points of interest (double-click one for a stop). After you've ridden one once, its icon counts down to its next arrival, from its timetable and when you saw it leave.
- **Boats, zeppelins, lifts and dungeon portals** are only used when your faction can take them.
- **City icons on the terrain view:** Undercity's and Ironforge's open their inside maps.
- **For other addons:** a public `AzerothGPS` API (map geometry, the point under the mouse, drawing on the map; dungeons' maps too). See docs/api.md.

### Fixed

- Long routes without flight paths froze the game for seconds (off-road shortcuts are now worked out in the background).
- A route could turn back to a road the other way (a U-turn) while the way around a rock or a steep patch was still being searched, and kept doing it as you walked.
- Right-clicking out of a city's or dungeon's map went to the wrong place.
- An error inside dungeons (a tooltip the game hides from addons).

### Known limits

- Blackwing Lair and WoW Forever's new dungeons and raids aren't in yet.
- In some dungeons with floors over floors (Blackrock Spire and Depths, Temple of Ahn'Qiraj) the gold line can still jump between floors in places.
- Zeppelin and boat countdowns start once you've ridden that one (the game doesn't tell addons where they are).

## 1.0.6

For WoW Forever client 1.60.1 (interface 16001). New data files are included, so fully restart the game after updating, rather than just /reload.

### New

- **Undercity:** routes follow the city's own floors, stairs and lifts, with "above you" and "below you" hints, and use a safe jump down a ledge when it saves time (only when your health allows it). Off-road shortcuts turn themselves off in cities and the Ruins of Lordaeron, and back on after. Its flight master, trainers and quest givers are reached down in the city, not up top.

  ![Undercity's map with its districts and places](https://i.imgur.com/AZzfqTs.png)

- **The capitals:** Orgrimmar, Ironforge, Stormwind, Thunder Bluff and Darnassus have their own streets now: routes go in through the gates and follow them to the banks, trainers, flight masters and docks. That includes the Cleft of Shadow under Orgrimmar, the halls under Ironforge's mountain, Stormwind's canal bridges, and Thunder Bluff's bridges and elevators. Off-road shortcuts turn themselves off inside.
- **Caves and mines:** 351 of them on both continents are mapped: routes go in at the mouth and follow the tunnels.
- **More roads:** many roads the map was missing (Dun Morogh, Desolace, Badlands, Winterspring and more) are part of the network now.
- **The other faction's towns:** routes keep away from their guards and go around their towns when there's a way (Options → Routing).
- **Continent map:** right-click from the terrain view goes to the continent's map, then the world map. Hover a zone for its name and level range; click a capital's icon to open the city (Ironforge and Undercity show their inside).

  ![A continent's map: hovering a zone shows its name and level range](https://i.imgur.com/HHVpQsL.png)

- **City locations:** after talking to a guard in a capital, its banks, trainers and other places show on the map. Asking a guard again routes there again, and any banker, auctioneer or trainer of the kind finishes that stop.
- **Quick buttons** are grouped (map styles; quests; herbs, ore and farming) and slide out beside their button, in the order you set in Options.

  ![Quick button groups sliding out](https://i.imgur.com/DG6utoK.gif)

- **Road tools** (Options → Road tools): draw a road the routes miss, or erase a false one (or circle an area).

  ![Road tools: circling a false road to erase it, then drawing the real one](https://i.imgur.com/WjwnjW1.gif)

- **Wall tools** (Options → Wall tools): draw walls routes can't walk through (roads crossing them are cut; leave a gap for a gate), or erase a mountain edge the map has wrong. **Show extracted walls** draws everything routes won't cross.

  ![Stormwind's roads](https://i.imgur.com/woSLg9m.png)
  ![The walls routes won't cross, over the roads](https://i.imgur.com/oH1dYxZ.png)

- **Share your fixes:** Options → Help improve → **Copy map data...**, then paste it in a [Road data issue](https://github.com/AzerothGPS/AzerothGPS/issues/new?template=road-data.yml) on GitHub.
- **Quest route:** an option to use only the quests in the zone you're in; a quest route always goes in the fastest order, in cities too.
- **Smoother directions:** short jogs in a route are straightened (not on hilly ground, where winding is the way up), and a turn that just jogs back onto the same line reads as straight on. Parts of a route on another floor are drawn faint and dotted.
- The map keeps where you panned it across a /reload, and switching map style keeps the spot you're looking at.

### Fixed

- Routes through walls, off ledges and into water in Undercity and the Ruins of Lordaeron.
- A freeze when the first route after logging in was worked out, and the road network builds several times faster.
- "Turn around" when the way on was a lift down or up.

## 1.0.5

For WoW Forever client 1.60.1 (interface 16001). A new key binding file is included, so fully restart the game after updating, rather than just /reload.

### New

- **Questing** (on by default, Options → Routing). A stop inside a quest's area is done when that quest's objectives are, not when you get there:
  - **In the stop's quest area,** the arrow window shows the objective counters. A smaller arrow still points to the stop's spot, with "In quest area" and the distance under it, and the stop after this one listed below.
  - **At the spot,** a big **!** replaces the arrow and the route waits while you quest. Leave the area early and the route leads you back.
  - **Objectives done** anywhere in the area: on to the next stop.
  - **Other quest areas** you walk through (even with no route) show their objectives in the arrow window, with a **!**.
  - **In the area of a stop further down your list?** That stop moves to the front.
- **Quest route.** The new **Sprint button** next to the Hearthstone button makes a route through your quest log: every quest's objectives and every finished quest's turn-in, in the fastest order.
  - Pick up a new quest while on a quest route and a Sprint icon pulses in the arrow window's corner. Click it to make the route again with the new quest.
- **Corpse runs.** Released as a ghost, your body (the skull marker) becomes stop 1 with a red route, ahead of any stops you had. Once you're alive, it's taken off and your route carries on.
- **Long lists.** Import up to 100 stops (a quest guide, say). With fastest order on, the whole list is ordered from where you are; the route shows the next 8 stops and brings in the next one as you arrive.
- **Show/hide key.** Set a key for the map in Options → General, or in the game's Key Bindings under AddOns ("Show/Hide AzerothGPS").
- **Reopen following me** (Options → General, off by default): with a route set, a map you hid while looking around reopens centered on you.

### Improved

- **Quest areas** are found more reliably:
  - Small areas (a few dozen yards) are found by looking closely around you.
  - Quests with no map icon on your current map are traced too.
  - Tracing waits until combat is over (the game hides the answers in combat), so areas no longer come out empty.
  - All of it works with the map closed.
- **Hidden map:** routing and the arrow keep going with the map closed. Stops placed but not confirmed are confirmed when you close it.
- **The direction arrow** is click-through while locked.
- **The route animation** frames every stop, not just the first few.

### Fixed

- The route animation could stop the map from updating after making a quest route.

## 1.0.4

For WoW Forever client 1.60.1 (interface 16001). A new texture is included, so fully restart the game after updating, rather than just /reload.

### Improved

- **Much lower CPU use.** In testing with a 5-stop off-road route and quest areas shown, AzerothGPS uses about 40% less CPU than 1.0.3, with far fewer frame hitches:
  - **Routing** no longer recalculates several times a second while you're off-road. Background terrain searches refresh the route at most every 3 seconds.
  - **Recalculations are cheaper.** Terrain checks and stop-to-stop times are remembered instead of worked out again.
  - **Multi-stop routes** work out the legs between stops one per frame, so adding stops no longer stalls the game.
  - **The map** redraws at most 20 times a second, and dotted route lines are drawn as one line per leg.
  - **The first route** after logging in builds its road data in the background (the route panel briefly says "Working out the route...") instead of freezing the game for a moment.
- **Hearthstone and teleports on any leg.** On a multi-stop trip, your Hearthstone (or Astral Recall, or a mage teleport) is now used on the leg where it saves the most time, not only from where you stand. A trip that ends near home hearths from the last stop instead of running back. Each is used once per trip.

### Fixed

- **Routes stay up to date while the map is hidden** (for example in combat). The direction arrow keeps the route's background work going.

## 1.0.3

For WoW Forever client 1.60.1 (interface 16001). New files are included, so fully restart the game after updating, rather than just /reload.

### New

- **Search.** The magnifier at the bottom-left of the map finds towns, zones, landmarks, flight masters and boat and zeppelin docks. Pick one and it becomes a stop. NPCs can't be searched: the game doesn't tell addons where they are.
- **Farming routes.** Open the round map button, choose **Draw a farming area**, and drag around the herbs or ore you want. The route loops through every known node inside, round and round.
- **Herbs and ore:**
  - **Separate layers:** Herbs and Ore are now separate map layers, and a farming area uses the ones you show.
  - **Right-click to save:** right-click a herb or ore node without the profession ("Requires Herbalism/Mining") and it's saved for your characters who have it.
  - **Import node lists:** in the waypoint window (+), choose "Import as herb/ore nodes". They show faded until you gather there.
- **Hearthstone and teleports.** When it's faster, a route can start with your Hearthstone, Astral Recall, a mage's teleport or Teleport: Moonglade. The directions say "Use your Hearthstone (to …)"; the addon never uses anything for you.
  - **Two options** under Routing: "Use hearthstone" and "Use class teleports" (both on by default).
  - **Hearthstone button** next to the round map button: one click turns the hearthstone on or off for routes (grayed when off).
  - **Knows your inn:** the hearthstone lands at your inn's building, and the exact spot is learned when you're inside it.
- **New flight masters on the way.** If a flight master of your faction you haven't learned yet has a flight to one you know, and going there is faster, the route says "Learn the flight path, then take the flight to …".
- **Zephras Isle.** WoW Forever's island has its terrain map, roads and place names, and routes take the zeppelins there from Alterac Mountains and Mulgore.
- **Click-through.** Options → Opacity: while moving and/or in combat, clicks pass through the map and the arrow to the game world (combat on by default).

### Improved

- **Off-road routes:**
  - They walk around ridges on longer trips (up to 3,000 yards) instead of making long road detours.
  - They walk off rocks you're standing on.
  - They no longer cut through cliffs from walled-in spots.
  - Checked with a new all-zones route test: 0 bad routes in 711 random trips.
- **Route options apply right away.** Turning flights, the hearthstone or teleports on or off changes the route at once, instead of keeping the old one for a while.
- **Quest areas:**
  - Much lower CPU use while moving with quest areas shown.
  - They no longer disappear for a while when an outline is updated or you cross into another zone.
- **Gathering** is recognized at every rank of Mining and Herb Gathering, so gathered nodes show up.
- **Adding a stop to a route** shows the whole route again after 5 seconds, then follows you. Drawing a farming area plays the route animation.
- **The map menu** closes after 6 idle seconds or a click on the map, and the search panel after 20 seconds.
- **Stop markers** skip the cross and skull, and start over after six.
- **Buttons:** the import + button and the back-to-you button swapped places.
- **The direction arrow** has no tooltip anymore. How it works is explained under Options → Directions.
- **Close buttons** on AzerothGPS windows work in combat.
- **The addon list** shows the AzerothGPS icon instead of a "?".

### Fixed

- **Hearthstone** wasn't suggested in routes.
- **Flights** with only one known flight master at the far end couldn't be used.

### Removed

- **Quests to pick up.** This client only shows them on its own minimap, where addons can't read them.

## 1.0.2

For WoW Forever client 1.60.1 (interface 16001). Extract the `AzerothGPS` folder into `World of Warcraft\_classic_beta_\Interface\AddOns`. New image files are included, so fully restart the game after updating (not just /reload).

### New
- **Flight paths:** routes take flights between the flight masters your character knows, including connecting flights (option "Use flight paths", on by default). Open the flight map at any flight master once so the addon learns which ones you know.
- **Flying:** while on a flight, the route stays put and nothing is recalculated. The flight's line shrinks as you fly, and the time left counts into your ETA.
- **Stop order on the way:** with "Visit stops in the fastest order", stops are reordered as you travel when another order becomes clearly faster.
- **Fade while moving:** the map can fade while you move, leaving the route, the stop markers and your arrow visible (Options → Opacity).
- **Window frame:** the map has a game-style frame with a title bar, logo and close button, and it's its own option. The map and the direction arrow have separate lock options.
- **Options:** the options window has pages like the game's settings (General, Map, Routing, Directions, Opacity, Road tools, Help improve).
- **Map menu:** one round button at the bottom-left opens the map type and the map layers.
- **Route panel:** a -/+ button collapses the steps to the trip's times. The ✕ now closes the panel without canceling the route; an option restores the old behavior.

### Improved
- **Off-road:** routes join and leave roads partway along, so they cut straight across to where the road is heading.
- **Rerouting:** routes no longer jump to a longer path for a moment near obstacles while you're still on the route.
- **Times line:** only the mount time shows while mounted, and a mount time only appears once the character has learned Riding. Flights no longer count as mounted.

### License
All rights reserved (see LICENSE.txt).

## 1.0.1

For WoW Forever client 1.60.1 (interface 16001). Extract the `AzerothGPS` folder into `World of Warcraft\_classic_beta_\Interface\AddOns`.

### New
- **Share routes.** The + button's window can copy your route as TomTom `/way` lines (paste them anywhere), or send it in game to a player or your group. Receivers need AzerothGPS and are asked before it's used. Shift+click a name in chat to fill in "Send to". Option: "Accept routes shared by players".
- **Points of interest as stops.** Double-click a flight master, town or quest icon to add it as a stop; its name is used in the directions.
- **In combat options.** Hide the map and/or the direction arrow during fights, or give each its own combat opacity (the map's follows its usual opacity by default). The arrow no longer catches clicks in combat.

### Fixed
- Clicking a point of interest replaced the whole route; it now adds a stop like a double-click, and Confirm Route starts it.
- Routes on the other side of a boat or zeppelin (and anywhere the road data had gaps) could fall back to a straight line; the pieces of the road network are now joined, so routes follow the roads.
- "Show extracted roads" is off by default for new installs.

## 1.0.0

First release of **AzerothGPS**, car-GPS style navigation for World of Warcraft (Classic / WoW Forever client, interface 16001). Display only: it never moves your character, clicks, or automates anything.

**Install:** unzip `AzerothGPS-1.0.0.zip` into `World of Warcraft\_classic_beta_\Interface\AddOns\` (so you get `AddOns\AzerothGPS\AzerothGPS.toc`), then start the game or `/reload`. `/agps` opens the options.

### Features
- **Map window:** terrain view, world map, and a No Spoiler map (only explored parts); building interiors; zoom, pan, right-click to browse Azeroth and continents; coordinates under the mouse.
- **Routing:** along the extracted road network, optional off-road shortcuts that respect mountains and cliffs, zeppelins and boats between continents; follows the route like a car GPS and reroutes when you leave it.
- **Multi-stop trips:** double-click to place stops (raid markers), fastest order option, per-stop times, add/remove stops on a live route, color per leg.
- **Turn-by-turn:** a TomTom-style arrow with the next turn, "toward <place>", the stop's distance and ETA, and later stops when made taller.
- **TomTom compatible:** import `/way` lines (the + button), `/way` in chat, pasted lists of `/way` lines.
- **Layers:** quest objectives and turn-ins, quest areas with hover tooltips, quests to pick up, flight masters, points of interest, place names, herbs and ore you've gathered or hovered.
- **Road fixes:** record missing or false roads in game; they're used right away.

### Privacy
Nothing is sent anywhere; addons can't use the network. The optional "Help improve AzerothGPS" settings (off by default) only keep data in your saved variables on your PC.

AzerothGPS is a fan-made addon and is not affiliated with or endorsed by Blizzard Entertainment.
