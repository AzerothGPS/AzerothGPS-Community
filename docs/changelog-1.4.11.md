# 1.4.11 release notes, held

The Shopping List was held from 1.4.10 (item 264, `ns.FEATURE_SHOPPING` off in Core.lua), and so were 1.4.10's farming route changes (item 246, `ns.FEATURE_FARMING` off). These lines go back into CHANGELOG.md as the first `## 1.4.11 (in progress)` section once 1.4.10 is released and the features are turned on.

## 1.4.11

### New

- Shopping list: keep a list of items to stock up on (food, water, ammo, reagents and more), with a Shopping List button in town.
- Shopping List button: routes to the fewest, nearest vendors that sell what your list is missing; click again to take them off.
- Shopping list: optional auto buy at vendors you open (off by default, within a spending limit) and a repair stop when your gear is worn.
- Leaving town with your shopping list short: the directions say so, with a Shop First button.
- Shopping list: "highest for my level" water, food, arrows and bullets, moving up as you level.
- Shopping list: edit your list in its own window (Edit List in Options > Routing, Shift-click the Shopping List button, or /agps shop), with a search of what vendors sell.
- Farming routes: choose how long nodes you reached are skipped (5 to 30 minutes), and while a farming route runs the map shows only its nodes (idea from Gathering Guide Forever by cjber).
- Farming routes: a progress bar in the directions shows your place in the loop, the nodes you gathered and how many an hour.
- Farming routes: the map draws the whole loop, not just the next few stops (Show the whole farming loop, in Map icons).
- Farming routes: farming a whole zone (right-click Draw a Farming Area) first lets you pick the items and how many of each, All by default (every node in the zone, no 60 cap); the loop is sized for them, grows when nodes are gone, and offers to end when you have them.
- The tutorial (Options > Help) covers farming: the progress bar, farming a whole zone and the respawn time.

### Fixed

- Shopping List: Route to Vendors works with only the food and water lines on the list, Clear List clears it (after asking), and the food and water move up right after a level-up.
- Shopping List: auto buy buys a whole bundle when you need less than one (reagents sold in 20s).
- Shopping List: Route to Vendors stays in the town you're in; items only sold elsewhere get a red note, and clicking it routes there.
