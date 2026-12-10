# 1.4.11 release notes, held

The Shopping List was held from 1.4.10 (item 264, `ns.FEATURE_SHOPPING` off in Core.lua). These lines go back into CHANGELOG.md as the first `## 1.4.11 (in progress)` section once 1.4.10 is released and the feature is turned on.

## 1.4.11

### New

- Shopping list: keep a list of items to stock up on (food, water, ammo, reagents and more), with a Shopping List button in town.
- Shopping List button: routes to the fewest, nearest vendors that sell what your list is missing; click again to take them off.
- Shopping list: optional auto buy at vendors you open (off by default, within a spending limit) and a repair stop when your gear is worn.
- Leaving town with your shopping list short: the directions say so, with a Shop First button.
- Shopping list: "highest for my level" water, food, arrows and bullets, moving up as you level.
- Shopping list: edit your list in its own window (Edit List in Options > Routing, Shift-click the Shopping List button, or /agps shop), with a search of what vendors sell.

### Fixed

- Shopping List: Route to Vendors works with only the food and water lines on the list, Clear List clears it (after asking), and the food and water move up right after a level-up.
- Shopping List: auto buy buys a whole bundle when you need less than one (reagents sold in 20s).
- Shopping List: Route to Vendors stays in the town you're in; items only sold elsewhere get a red note, and clicking it routes there.
