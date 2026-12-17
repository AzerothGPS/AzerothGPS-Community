"""Fine walk-grid patches where the world grid's 8.33 yd cells fail (1.4.3, item 146; Kooki3z 2026-11-27: "queue it for
1.4.3"). Not a world-wide fine grid (about 17 times the cells, ~400 MB): small boxes of the world grid's own recipe
(worldgrid.py over our own Recast meshes of the map tiles, worldmesh.py) at PER cells a tile's side (2.08 yd: four to
a world grid cell's side, aligned to it), picked from the data where the coarse grid has no floor a player walks to:

1. **Candidates** (`candidates`, repeatable from the data, no hand placing): every shipped stop (an NPC's spawn, a town
   place, a dungeon's door; worldcoverage.stops) and every cave's way in (Data/Caves.lua) whose spot the world grid has
   no floor reached on foot (F_REACH) within FLOOR_Z of its height, every recorded walk with heights (the overrides'
   roads, `zs`) where the grid has none within FLOOR_Z of the walk for WALK_OFF_YD or more, and NAMED (the backstop:
   the cases item 146 names, each with why). Each is a spot and a height.
2. **Boxes** (`patch_for`): round each candidate, BOXES yards a side in turn (clipped to its map tile and EDGE_PAD round
   it: the tile's mesh is built PAD yards past its edge), the first whose fine grid joins the spot's floor to a
   **door**: a fine surface over a world grid surface reached on foot within DOOR_Z of its height (where the coarse
   grid's walk takes over). None joins: no patch (the mesh itself has no way there: a recorded walk's work).
   Candidates whose boxes overlap in one tile are merged into one box first (`merge_boxes`).
3. **Grid** (`box_grid`): worldgrid.build_tile_grid's steps over the box (the tile's mesh rasterized at CELL, the cells'
   surfaces merged as the world grid's, links walked on the mesh, drops one way, the models' walls cut), no water (a
   patch is walked; the world grid swims). Only the pieces with a door are kept; doors flagged F_DOOR.
4. **Encoding**: buildinggrid.encode's (the building grids' string, read by BuildingGrid.lua's BG.Decode), each patch a
   placement of its own grid at its box's corner (frame = the world's, turned by 0: yaw 180, BuildingGrid's frames).

Format: one load-on-demand folder, AzerothGPS_WGFP, a file a continent (Patches<cont>.lua:
`AzerothGPS_FinePatches[cont] = { bake, cell, zq, z0, implied, m = { [id] = "0,0,w,h|counts|recs|zs|links" },
p = "id,x,y,z,180;..." }`, as Buildings.lua's), and the patches' boxes in the addon's own Data/FinePatches.lua
(`ns.FinePatchBoxes[cont] = { bake, x0, y0, x1, y1, ... }`): the folder is loaded the first time a leg's end is in a
box, so a trip near no patch is worked out as before (the folder's data in the regions' folders shifted the router's
background work on trips with no patch at all: the hpa-bench's trip 8 planned three rides for one). The addon's side:
FinePatch.lua (a leg whose end is in a patch on a floor the world grid doesn't serve, or one the world grid finds no way
for: through the patch's doors).
"""

from __future__ import annotations

import hashlib
import json
import math
import re
from collections import defaultdict
from pathlib import Path

import numpy as np

from . import citygrid as CGP
from . import worldmesh as WM
from .paths import ADDON_DIR, data_dir

PER = 256  # fine cells a map tile's side: 2.083 yd (the world grid's 64: 4 fine cells to a coarse cell's side)
CELL = WM.T / PER
COARSE_PER = 64
ZQ = 0.25  # (buildinggrid's: the encoding's)
Z0 = -256.0
IMPLIED_Q = 8
EDGE_PAD = 20.0  # yards a patch may reach past its map tile's edge (worldmesh.PAD: the tile's mesh is built 24 past it)
BOXES = (96.0, 192.0, 320.0)  # yards a side of a candidate's box, tried in turn (the first that serves its spot kept)
BIG_BOX = 520.0  # yards: the named spots' last try (the Kalimdor cave at 1832, 277: its way up 250 yd round)
FLOOR_Z = 3.0  # yards: the coarse grid's floor this near a spot's height is its floor (WorldGrid.lua's WG.FLOOR_Z)
DOOR_Z = 1.5  # yards: a fine surface this near a coarse floor the coarse grid serves (in its cell) is a door
SPOT_Z = 3.0  # yards: the fine grid's floor this near a candidate's height is its spot's
RING_YD = 8.0  # yards in from a box's edge its outer doors are (the coarse grid's way in to the patch starts there)
MAIN_MIN = 3000  # coarse surfaces: a floor joined (both ways) to this many is the land players walk, not a ledge's island
OK_FACTOR, OK_SLACK = 1.5, 25.0  # a fine surface the coarse grid walks to from the box's outer doors within this many
# times the fine grid's way and this many yards more (its coarse floor there) is the coarse grid's: no patch needed
COARSE_MARGIN = 60.0  # yards round a box the coarse grid's way in to it is searched within
CLUSTER_YD = 48.0  # yards: candidates this near are one patch's spots
FORCE_YD = 6.0  # yards round a spot the data says the coarse grid fails (named, KNOWN_GAPS) its floor is the patch's
F_DOOR, F_OK = 1, 2  # (records' flags: a door (BuildingGrid.lua's F_DOOR: the coarse grid's walk ends there), a surface
# the coarse grid serves (no patch needed for a leg ending on it))
F_SWIM, F_REACH = 1, 4  # (the world grid's records' flags, worldbake.F_*)

# The backstop: the spots item 146 names, picked from the data too where it can; each a patch whatever the data says.
# (cont, x, y, z, why)
NAMED = [
    (1, -4831.0, 851.0, 139.0, "Woodpaw Den's mouth on its ledge (cave337455, KNOWN_NO_WAY)"),
    (1, 1822.0, 646.0, 229.0, "the Kalimdor cave at 1832, 277's walked mouth (cave70612836, KNOWN_NO_WAY)"),
    (0, -4979.0, -4068.0, 320.6, "Mo'grosh Stronghold's west way in to its upper floor (cave83293, KNOWN_NO_WAY)"),
    (1, 7122.5, -3977.7, 745.7, "Syurana's spot over the floor below hers (KNOWN_GAPS)"),
    (0, -4822.3, -932.4, 399.0, "the Hall of Thanes' way in (KNOWN_GAPS; under Ironforge: the city grid's if it's there)"),
]
# (recorded walks named: every point of the walk a spot. Blackrock Mountain's switchback down to Blackrock Depths, #927)
NAMED_WALKS = [(0, 1795410740, "Blackrock Mountain's switchback to Blackrock Depths (#927)")]

# Walled towns on a platform over the ground (1.4.4; Kooki3z 2026-11-28, Misty Shore to Eclipse with Shears in Dalaran:
# "Ours fails once inside of Dalaran, tries to go over walls"; "Seems like Dalaran needs smaller grid or something to
# detect the walls better"). WoW Forever's Dalaran is one model whose streets lie 40-60 yd over the old crater's ground;
# the world grid walked that ground under the city (reached by drops off the bank into the gap round the platform), and
# a shop's map label, with no height of its own, took the ground's (Data/Heights.lua's) and ended down there, under the
# buildings. Each box is one patch over the whole town, baked whatever the candidates say (walled_clusters):
# - its **fence**: the coarse cells over which the town lies on the ground (the patch's reached floors UNDER_Z or more
#   apart in the cell: the streets over the ground under the platform; or the coarse grid's reached floor that far under
#   the patch's with no patch floor near it), and the cells they shut in. The coarse grid never steps into the fence from
#   outside it (WorldGrid.lua's search, FinePatch.lua's FP.FenceAt),
#   so a walk past the town goes round it;
# - every patch floor in the fence is the patch's (no F_OK, no door): a leg ending in it walks the coarse grid to a door
#   outside the fence and the patch's 2 yd grid from there, in by the town's real gates; an end there with no height
#   (or one no patch floor is near) takes the patch's lowest floor there (FP.FenceZ), the streets, not the ground below.
# (cont, name, x0, y0, x1, y1): the box over the town and its approaches (its outer doors on the land round it).
WALLED = [
    (0, "Dalaran", -175.0, 0.0, 580.0, 650.0),
    # (Booty Bay, 1.4.5, Kooki3z 2026-12-01: "are we using 2yd cells for booty bay? this routing is very confused here,
    # should be going up the steps": its buildings, stairs, walkways and docks stacked round the bay, the inn's floors
    # over each other, Gringer's tower; the box over the town, its docks and the tunnel road in from the north)
    (0, "Booty Bay", -14750.0, 150.0, -14050.0, 700.0),
    # (1.4.5, item 164 batch 1: the most complex towns outside the city grids, their NPCs' boxes and 30 yd round; kept
    # only where routes to its NPCs change for the better, the rest in WALLED_HELD)
    (0, "Thelsamar", -5722.0, -4326.0, -5592.0, -4218.0),
    # (item 164 batch 2: kept where its NPCs' routes changed for the better)
    (1, "Ashenvale hub 2086", 2031.0, -1262.5, 2141.0, -1123.5),
    # (item 164 batch 3: kept where its NPCs' routes changed for the better, its buildings' tests passing)
    (1, "Dolanaar", 9653.0, 845.5, 9935.0, 1062.5),
    (0, "Darkshire", -10647.0, -1351.5, -10469.0, -1078.5),
    (1, "Astranaar", 2639.5, -472.0, 2858.5, -254.0),
    (1, "Nijel's Point", 68.0, 1202.5, 286.0, 1313.5),
    # (item 164 batch 4: kept where its NPCs' routes changed for the better, its buildings' tests passing)
    (0, "Menethil Harbor", -3889.0, -918.5, -3615.0, -669.5),
    (1, "Stonetalon Peak", 2313.5, 1734.0, 2598.5, 2036.0),
    (2991, "Zephras Isle 3295", 3205.5, 1676.0, 3384.5, 1870.0),
    (0, "Lakeshire", -9381.5, -2328.0, -9140.5, -1998.0),
    # (item 164 batch 5: kept where its NPCs' routes changed for the better, its buildings' tests passing)
    (0, "Loch Modan -5841,-2614", -5923.0, -2676.5, -5759.0, -2551.5),
    (0, "Hillsbrad Foothills -823,-542", -961.0, -640.5, -685.0, -443.5),
    (1, "Desolace -1682,3160", -1801.0, 3027.5, -1563.0, 3292.5),
    (1, "The Barrens -2376,-1938", -2434.5, -2025.5, -2317.5, -1850.5),
    # (item 164 batch 6: kept where its NPCs' routes changed for the better, the existing tests passing)
    (0, "Badlands -6661,-2190", -6720.0, -2270.5, -6602.0, -2109.5),
    (0, "Dun Morogh -5620,-484", -5700.5, -576.0, -5539.5, -392.0),
    (1, "Un'Goro Crater -6181,-1104", -6282.0, -1182.0, -6080.0, -1026.0),
    (0, "Stranglethorn Vale -11819,1291", -11885.0, 1212.5, -11753.0, 1369.5),
    # (item 164 batch 7: kept where its NPCs' routes changed for the better, the existing tests passing)
    (1, "Durotar -805,-4935", -888.5, -5018.0, -721.5, -4852.0),
    (0, "Silverpine Forest 524,1574", 423.0, 1465.5, 625.0, 1682.5),
    (1, "Thousand Needles -6205,-3903", -6281.5, -4001.0, -6128.5, -3805.0),
    # (item 164 batch 8: kept where its NPCs' routes changed for the better, the existing tests passing)

    # (item 164/165 batch 9: kept where its NPCs' routes changed for the better, the existing tests passing)
    (0, "Deadmines entrance", -11320.0, 1450.0, -10950.0, 1760.0),
    # (item 193, Kooki3z 2026-12-01: "seems we missed some walls": the palisade and the iron fence; held in 164 batch 3
    # for its longer routes, which are the walks round to its gates)
    (0, "Hammerfall", -1049.0, -3590.5, -881.0, -3447.5),
    # (item 195, Kooki3z 2026-12-01: "consider all held back 35 towns accepted because it's likely routes were going
    # through walls making them shorter": every town 164 held, the caves and the unchanged left as they were)
    (1, "Dustwallow Marsh -3139,-2878", -3221.5, -2966.5, -3056.5, -2789.5),
    (0, "Arathi Highlands -1249,-2518", -1309.5, -2576.5, -1188.5, -2459.5),
    (1, "Ashenvale 3355,1035", 3301.0, 964.5, 3409.0, 1105.5),
    (1, "Mount Hyjal 5091,-1423", 5010.0, -1501.5, 5172.0, -1344.5),
    (0, "Dun Morogh -5696,-1583", -5756.0, -1642.0, -5636.0, -1524.0),
    (0, "Tirisfal Glades 1722,-703", 1629.0, -764.0, 1815.0, -642.0),
    (0, "Western Plaguelands 950,-1438", 898.5, -1488.5, 1001.5, -1387.5),
    (1, "Stonetalon Mountains 919,880", 864.0, 788.5, 974.0, 971.5),
    (0, "Dun Morogh -5491,-650", -5561.0, -712.5, -5421.0, -587.5),
    (0, "Riverglades -8177,-5670", -8275.0, -5792.0, -8079.0, -5548.0),
    (1, "Stonetalon Mountains 971,989", 889.5, 879.5, 1052.5, 1098.5),
    (0, "Riverglades -7951,-4760", -8042.5, -4855.5, -7859.5, -4664.5),
    (0, "Loch Modan -4832,-2668", -4890.5, -2730.5, -4773.5, -2605.5),
    (1, "Camp Mojache", -4515.0, 84.5, -4271.0, 339.5),
    (1, "Auberdine", 6295.0, 319.5, 6611.0, 630.5),
    (0, "Aerie Peak west", 212.0, -2235.0, 430.0, -2057.0),
    (0, "Grom'gol", -12471.0, 104.0, -12305.0, 266.0),
    (1, "Feathermoon", -4539.5, 3197.0, -4286.5, 3381.0),
    (0, "Northshire", -8963.5, -272.0, -8820.5, -64.0),
    (2991, "Zephras Isle 2145", 2100.0, 886.0, 2190.0, 1046.0),
    (0, "Ravenholdt Manor", -34.5, -1658.5, 60.5, -1551.5),
    (0, "Zone 2548 keep", -9245.0, -5055.0, -9039.0, -4937.0),
    (1, "Razor Hill center", 238.0, -4801.0, 412.0, -4621.0),
    (0, "Thorium Point", -6796.0, -1350.5, -6376.0, -1057.5),
    (0, "Searing Gorge cauldron", -6948.5, -1371.5, -6835.5, -1120.5),
    (0, "Stonard", -10536.5, -3369.0, -10361.5, -3209.0),
    (0, "Anvilmar", -6151.0, 335.0, -6019.0, 435.0),
    (1, "Shadowglen", 10359.5, 683.5, 10556.5, 900.5),
    (1, "Zone 2482 hub", 5082.5, -3418.5, 5255.5, -3271.5),
    (2991, "Zephras Isle hub", 3993.5, 1765.0, 4120.5, 1951.0),
    (0, "Aerie Peak", 173.5, -2073.0, 326.5, -1969.0),
    (0, "Brill", 2199.5, 202.5, 2360.5, 377.5),
    # (1.4.9, Kooki3z 2026-12-05 in Tarren Mill: the world grid's 8.33 yd cells walked out of the two-story house
    # through its back door, which crates outside shut (ADT doodads), and straight through the chapel's walls. Held
    # in item 164 batch 6 as "Hillsbrad Foothills -22,-927"; now a ground town with its buildings fenced, as Brill)
    (0, "Tarren Mill", -77.0, -1026.0, 33.0, -828.0),
    # (1.4.9, Kooki3z 2026-12-05 at Durnholde Keep, map 76.2, 46.2: "this isn't climbable". From the ring between the
    # curtain walls the world grid's way out went over the outer wall's top, 9 yd up in a yard, on road links baked from
    # the barracks' door walk (Data/Indoors.lua), drawn straight through the keep's walls; the way out is the gate)
    (0, "Durnholde Keep", -670.0, -1670.0, -350.0, -1275.0),
    # (1.4.9, Kooki3z 2026-12-06: every town held back from its 2 yd grid switched on, its buildings fenced as
    # Brill's (WALLED_ROOFED): the world grid's 8.33 yd cells walk through their walls. Checked by routes into, out of
    # and round their buildings (test_fine_towns_149.py); a town whose check failed is back in WALLED_HELD with why)
    (1, "Cenarion Hold", -6910.0, 679.0, -6710.0, 923.0),
    (0, "Elwynn Forest -9476,50", -9526.0, -39.0, -9426.0, 139.0),
    (1, "Mulgore -2278,-390", -2427.0, -525.5, -2129.0, -254.5),
    (1, "The Barrens 1044,-2129", 996.0, -2195.5, 1092.0, -2062.5),
    (1, "Winterspring 6740,-4673", 6649.5, -4772.0, 6830.5, -4574.0),
    (1, "Mulgore -2903,-246", -2970.5, -309.0, -2835.5, -183.0),
    (1, "Ratchet", -1080.0, -3803.0, -738.0, -3605.0),
]
# (item 164's places baked and checked whose routes changed for the worse somewhere: held for Kooki3z's look, not baked
# or shipped; their ids as they were in WALLED then, the batch's report in worker-status.md)
# (1.4.9: the towns switched on, fenced as Brill: WALLED_ROOFED, WALLED_OPEN)
TOWNS_149 = ["Cenarion Hold", "Elwynn Forest -9476,50", "Mulgore -2278,-390", "The Barrens 1044,-2129", "Winterspring 6740,-4673", "Mulgore -2903,-246", "Ratchet"]
WALLED_HELD = [
    # (1.4.9: switched on with the rest of TOWNS_149 and checked (routes into, out of and round their buildings, the
    # patch on and off): held again, each with why)
    (0, "Loch Modan -5340,-2972", -5464.0, -3098.5, -5216.0, -2845.5),  # (1.4.9 held: a route ending in Thelsamar still searches over its slice budget (test_frame_budget), its old reason)
    (1, "The Barrens -446,-2631", -581.0, -2739.5, -311.0, -2522.5),  # (1.4.9 held: the reroute test fails with it (test_rejoin_143), its old reason)
    (0, "Tower of Azora", -9607.0, -764.5, -9493.0, -655.5),  # (1.4.9 held: its patch took more routes through walls than it saved (9 worse, 6 better), run149 towns check)
    (1, "Theramore", -3926.5, -4586.5, -3583.5, -4337.5),  # (1.4.9 held: an NPC's route in lost with it (10 of 11 reached, 11 without) and 15 s to settle, run149 towns check)
    (1, "Splintertree Post", 2221.0, -2603.5, 2423.0, -2472.5),  # (1.4.9 held: no route into its buildings (0 of 9 reached, 5 no way) and 39 s to settle, run149 towns check)
    (0, "Burning Steppes -8377,-2757", -8429.0, -2810.0, -8325.0, -2704.0),  # (1.4.9 held: more routes through walls with it (2 worse, none better), run149 towns check)
    (1, "Thousand Needles -5443,-2432", -5514.0, -2496.5, -5372.0, -2367.5),  # (1.4.9 held: more routes through walls with it (12 worse, 3 better), run149 towns check)
    (0, "Eastern Plaguelands 2290,-5318", 2221.5, -5382.0, 2358.5, -5254.0),  # (1.4.9 held: more routes through walls with it (17 worse, none better), run149 towns check)
    (1, "Tanaris -7161,-3773", -7269.5, -3893.0, -7052.5, -3653.0),  # (1.4.9 held: no better with it (12 routes worse, 11 better; every route still through a wall), run149 towns check)
    (1, "Felwood 5123,-346", 5034.5, -396.5, 5211.5, -295.5),  # (1.4.9 held: more routes through walls with it (3 worse, none better) and 37 s to settle, run149 towns check)
    (0, "Deathknell", 1804.0, 1526.5, 1912.0, 1671.5),  # (1.4.9 held: two NPCs' routes in lost with it (8 of 10 reached, 10 without), run149 towns check)
    (0, "Flame Crest", -7534.5, -2231.5, -7429.5, -2114.5),  # (1.4.9 held: more routes through walls with it (3 worse, 1 better) and 29 s to settle, run149 towns check)
    (1, "Valley of Trials", -675.5, -4352.0, -530.5, -4072.0),  # (1.4.9 held: more routes through walls with it (10 worse, 3 better), run149 towns check)
    (0, "Caer Darrow", 1026.5, -2619.5, 1181.5, -2482.5),  # (1.4.9 held: no route into its buildings with it (0 of 5 reached, 5 without) and 24 s to settle, run149 towns check)
    (1, "Razor Hill", 265.5, -4885.0, 386.5, -4797.0),  # (1.4.9 held: an NPC's route in lost with it (7 of 8 reached, 8 without) and 15 s to settle, run149 towns check)
    # (item 195: still held, more)
    # (item 195: still held, more)
    # (item 195: still held, more)
    # (item 195: still held)
    # (batch 9)
    # (1.4.15, Kooki3z 2026-12-17, "consider the same fix for blackrock mountain" as Booty Bay's: baked again over
    # -7750, -1350 to -7100, -750 as cluster 1067 (48,907 surfaces, 136 KB, 1,966 drops) and held again: the BRD tests
    # failed with it (9 of them: routes over the mountain's top at 380-850, no route from the Burning Steppes way in or the
    # Orb of Command, Blackrock Depths' door to Molten Core 401 -> 1029 yd), and the floor followed up the tomb's coil, the
    # bug walked, isn't the patch's: Nav.TRACK_RAMP_SLOPE)
    (0, "Blackrock Mountain", -7750.0, -1250.0, -7100.0, -750.0),
    (1, "Wailing Caverns mouth", -900.0, -2320.0, -600.0, -2000.0),
    (1, "Woodpaw Den", -4950.0, 720.0, -4720.0, 960.0),
    (1, "Darkmist Cavern", -2900.0, -2700.0, -2600.0, -2450.0),
    (0, "Plaguewood tunnel", 2900.0, -2900.0, 3160.0, -2640.0),
    (1, "Darkcloud Pinnacle", -5100.0, -2130.0, -4800.0, -1830.0),
    (1, "Highperch", -5200.0, -1180.0, -4780.0, -850.0),
    # (batch 8)







    # (batch 7)



    # (batch 6)



    # (batch 5)




    # (batch 4; Brill: its patch put the First Aid trainer's way through a wall, overhead)



    # (batch 3)




    # (batch 2)
















]
WALLED_ID0 = 1000  # (the walled towns' cluster ids: WALLED_ID0 + their place in WALLED, 1-based)
# (the towns whose fence isn't filled: closed over its gaps but what the town rings round left out: Booty Bay's bay)
WALLED_OPEN = {"Booty Bay", "Thelsamar", "Ashenvale hub 2086", "Dolanaar", "Darkshire", "Astranaar", "Nijel's Point", "Menethil Harbor", "Stonetalon Peak", "Zephras Isle 3295", "Lakeshire", "Loch Modan -5841,-2614", "Hillsbrad Foothills -823,-542", "Desolace -1682,3160", "The Barrens -2376,-1938", "Badlands -6661,-2190", "Dun Morogh -5620,-484", "Un'Goro Crater -6181,-1104", "Stranglethorn Vale -11819,1291", "Durotar -805,-4935", "Silverpine Forest 524,1574", "Thousand Needles -6205,-3903", "Deadmines entrance", "Dustwallow Marsh -3139,-2878", "Arathi Highlands -1249,-2518", "Ashenvale 3355,1035", "Mount Hyjal 5091,-1423", "Dun Morogh -5696,-1583", "Tirisfal Glades 1722,-703", "Western Plaguelands 950,-1438", "Stonetalon Mountains 919,880", "Dun Morogh -5491,-650", "Riverglades -8177,-5670", "Stonetalon Mountains 971,989", "Riverglades -7951,-4760", "Loch Modan -4832,-2668", "Camp Mojache", "Auberdine", "Aerie Peak west", "Grom'gol", "Feathermoon", "Northshire", "Zephras Isle 2145", "Ravenholdt Manor", "Zone 2548 keep", "Razor Hill center", "Thorium Point", "Searing Gorge cauldron", "Stonard", "Anvilmar", "Shadowglen", "Zone 2482 hub", "Zephras Isle hub", "Aerie Peak", "Brill", "Tarren Mill"} | set(TOWNS_149)
UNDER_Z = 8.0  # yards a coarse floor lies under the patch's floors in its cell to be ground under the town
CLOSE_CELLS = 2  # coarse cells: the fence closed over gaps this wide on each side (grown, filled, shrunk back)
# Towns on the ground whose buildings are fenced too (1.4.5, item 205, Kooki3z 2026-12-02 in Brill: "here routing tries
# to go through the building, might be resolved by 2yd grid for brill though"). An open town's fence (UNDER_Z) holds
# only the cells with a walked floor over another (Brill's inn and its upstairs); the world grid's 8.33 yd cells walked
# through the town hall's and the houses' walls, straddling them. Here every coarse cell ROOF_MIN or more of whose fine
# cells have a roof over their floor (a model's face ROOF_Z or more over it: the town hall's pitched roof is no floor
# of the grid's) is the fence's too, and the cells those shut in (not grown: the streets between the buildings stay the
# world grid's); and a floor under a roof is never a door nor the coarse grid's, whatever its cell. A walk past the
# buildings goes round them; a leg ending in one walks the patch, in by its door. Their fences are marked `ground`
# (FinePatch.lua's FP.FenceZ: the ground's height there is the ground floor's, not "no height" as on Dalaran's platform).
# (1.4.10, Kooki3z 2026-12-06 in Camp Taurajo's long tent, "The Barrens -2376,-1938": "sends me out the side wall
# here, only way out of the building is green"; its fence held only the tent's upstairs: test_camp_taurajo_walls_1410)
WALLED_ROOFED = {"Brill", "Tarren Mill", "The Barrens -2376,-1938"} | set(TOWNS_149)
ROOF_Z = 4.0  # yards: a model's face this far over a floor is a roof (or a ceiling) over it (a cart or a fence is less)
CRAWL_Z = 4.5  # yards: a floor under a roof with another this near over it is under that one (no one stands there)
ROOF_MIN = 4  # fine cells of a coarse cell's 16 with a roof: the cell is a building's (its edge too: 8 left the walls' cells out)


def work_dir() -> Path:
    return data_dir() / "debug" / "finepatch"


# --- the world grid's surfaces, with their flags (gridcheck.WorldGrid's heights and the records' flags) ---------------

class Coarse:
    """The shipped world grid of a continent: each cell's surfaces [(z, flags)] (WorldGrid.lua's WG.SurfacesAt)."""

    def __init__(self, cont: int, root: Path | None = None):
        from . import gridcheck as GC
        root = root or ADDON_DIR.parent
        txt = (root / "AzerothGPS" / "Data" / f"WorldGrid{cont}.lua").read_text(encoding="utf-8")
        m = re.search(r"per = (\d+), cell = ([\d.]+), zq = ([\d.]+), z0 = (-?[\d.]+)", txt)
        self.cont = cont
        self.per, self.cell, self.zq, self.z0 = int(m.group(1)), float(m.group(2)), float(m.group(3)), float(m.group(4))
        self.raw = {}
        for folder in sorted(root.glob(f"AzerothGPS_WG{cont}_*")):
            body = (folder / "Data.lua").read_text(encoding="utf-8")
            self.raw.update({int(k): v for k, v in re.findall(r'\n  \[(\d+)\] = "([^"]*)",', body)})
        self.tiles = {}
        self._tok = GC.WorldGrid._tokens

    def tile(self, key: int):
        if key in self.tiles:
            return self.tiles[key]
        from .gridcheck import DEC, WG_ZESC
        raw = self.raw.get(key)
        t = None
        if raw is not None:
            counts_s, recs_s, hs_s, _lks = raw.split("|")
            counts = [DEC[c] for c in self._tok(counts_s, lambda ch: 1)]
            recs = self._tok(recs_s, lambda ch: 2)
            hs = self._tok(hs_s, lambda ch: 4 if DEC[ch] == WG_ZESC else 1)
            per, q, last, prev, t = self.per, 0, None, [], {}
            for ci in range(per * per):
                n = counts[ci] if ci < len(counts) else 0
                if ci % per == 0:
                    prev = []
                if not n:
                    prev = []
                    continue
                cur, fl = [], []
                for k in range(n):
                    h = hs[q]
                    fl.append(DEC[recs[q][0]])
                    q += 1
                    if len(h) == 4:
                        v = (DEC[h[1]] * 64 + DEC[h[2]]) * 64 + DEC[h[3]]
                    else:
                        pred = prev[k] if k < len(prev) else (prev[-1] if prev else (last or 0))
                        v = pred + DEC[h] - 31
                    last = v
                    cur.append(v)
                t[ci] = [(v * self.zq + self.z0, f) for v, f in zip(cur, fl)]
                prev = cur
        self.tiles[key] = t
        return t

    def cell_at(self, gx: int, gy: int) -> list:
        per = self.per
        ty, tx = 31 - gx // per, 31 - gy // per
        if not (0 <= tx <= 63 and 0 <= ty <= 63):
            return []
        gx0, gy0 = (31 - ty) * per, (31 - tx) * per
        t = self.tile(tx * 64 + ty)
        return (t or {}).get((gx - gx0) * per + (gy - gy0), [])

    def at(self, x: float, y: float) -> list:
        return self.cell_at(math.floor(x / self.cell), math.floor(y / self.cell))

    def reached_near(self, x: float, y: float, z: float, dz: float) -> bool:
        """Whether the coarse cell at (x, y) has a land floor reached on foot within dz of z."""
        return any(f & F_REACH and not f & F_SWIM and abs(sz - z) <= dz for sz, f in self.at(x, y))


_COARSE: dict = {}


def coarse(cont: int) -> Coarse:
    got = _COARSE.get(cont)
    if got is None:
        got = _COARSE[cont] = Coarse(cont)
    return got


# --- one box's fine grid -----------------------------------------------------------------------------------------------

class FineGrid:
    """A box's fine grid: surf {(i, j): [[z, polys, px, py], ...]} (box cells, i along x), links {(i, j, k): [k' per
    DIRS direction, -1 none]}, the box's corner (x0, y0) world, its cell; flags {(i, j, k): F_*} once doors are found."""

    def __init__(self, cont, tile, x0, y0, w, h, surf, links):
        self.cont, self.tile, self.x0, self.y0, self.w, self.h = cont, tile, x0, y0, w, h
        self.cell = CELL
        self.surf, self.links = surf, links
        self.flags: dict = {}

    def nodes(self):
        for (i, j), ss in self.surf.items():
            for k in range(len(ss)):
                yield (i, j, k)

    def z(self, n) -> float:
        return self.surf[(n[0], n[1])][n[2]][0]

    def point(self, n) -> tuple:
        s = self.surf[(n[0], n[1])][n[2]]
        return s[2], s[3]

    def out(self, n):
        row = self.links.get(n)
        if not row:
            return
        i, j, _k = n
        for d, (dx, dy) in enumerate(CGP.DIRS):
            t = row[d]
            if t >= 0 and (i + dx, j + dy) in self.surf and t < len(self.surf[(i + dx, j + dy)]):
                yield (i + dx, j + dy, t)

    def at(self, x: float, y: float, z: float, dz: float = SPOT_Z):
        """The surface nearest z within dz at (x, y), or None."""
        i, j = int(math.floor((x - self.x0) / self.cell)), int(math.floor((y - self.y0) / self.cell))
        best, bd = None, None
        for k, s in enumerate(self.surf.get((i, j), ())):
            d = abs(s[0] - z)
            if d <= dz and (bd is None or d < bd):
                best, bd = (i, j, k), d
        return best

    def reach_from(self, starts) -> set:
        seen, front = set(starts), list(starts)
        while front:
            n = front.pop()
            for m in self.out(n):
                if m not in seen:
                    seen.add(m)
                    front.append(m)
        return seen

    def reach_to(self, goals) -> set:
        """The surfaces with a way (the links, drops one way) to one of `goals`."""
        back = defaultdict(list)
        for n in self.nodes():
            for m in self.out(n):
                back[m].append(n)
        seen, front = set(goals), list(goals)
        while front:
            n = front.pop()
            for m in back.get(n, ()):
                if m not in seen:
                    seen.add(m)
                    front.append(m)
        return seen


_MESH: dict = {}


def _tile_mesh(cont: int, tx: int, ty: int):
    from . import worldgrid as WG
    key = (cont, tx, ty)
    got = _MESH.get(key)
    if got is None:
        if len(_MESH) > 4:
            _MESH.clear()
        t = WM.load_tile(cont, tx, ty)
        got = _MESH[key] = WG._mesh(*t) if t is not None else None
    return got


def tile_box(cont: int, tx: int, ty: int) -> tuple:
    """The box a patch of tile (tx, ty) may cover: the tile's and EDGE_PAD round it, world (x0, y0, x1, y1)."""
    x0, y0, x1, y1 = WM.tile_box(tx, ty)
    return x0 - EDGE_PAD, y0 - EDGE_PAD, x1 + EDGE_PAD, y1 + EDGE_PAD


def snap_box(cont: int, tx: int, ty: int, box: tuple) -> tuple:
    """The box clipped to the tile's (tile_box) and snapped out to whole fine cells: (gx0, gy0, w, h), global fine cells."""
    bx0, by0, bx1, by1 = tile_box(cont, tx, ty)
    x0, y0 = max(box[0], bx0), max(box[1], by0)
    x1, y1 = min(box[2], bx1), min(box[3], by1)
    gx0, gy0 = math.floor(x0 / CELL), math.floor(y0 / CELL)
    gx1, gy1 = math.ceil(x1 / CELL), math.ceil(y1 / CELL)
    # (inside the tile's mesh: its PAD less a cell)
    lo = math.ceil((bx0 + CELL) / CELL), math.ceil((by0 + CELL) / CELL)
    hi = math.floor((bx1 - CELL) / CELL), math.floor((by1 - CELL) / CELL)
    gx0, gy0, gx1, gy1 = max(gx0, lo[0]), max(gy0, lo[1]), min(gx1, hi[0]), min(gy1, hi[1])
    return gx0, gy0, max(0, gx1 - gx0), max(0, gy1 - gy0)


def fine_terrain(world, box) -> tuple:
    """The terrain's triangles over `box` at the game's own detail: each quad (4.17 yd) four triangles round its middle
    vertex (the ADT's inner heights, MCVT's 8 x 8 between the 9 x 9; worldmesh.terrain_triangles takes the outer ones
    only, two triangles a quad: a path up a slope narrower than a quad, a ramp's turn, came out a cliff), not its holes,
    a quad under deep water not walked. (N, 3, 3), walkable (N)."""
    from .extract import adt
    import struct
    x0, y0, x1, y1 = box
    T, Q = WM.T, WM.Q
    tris, walk = [], []
    t0, t1 = WM.tile_of(x1 - 1e-6, y1 - 1e-6), WM.tile_of(x0, y0)
    for tx in range(t0[0], t1[0] + 1):
        for ty in range(t0[1], t1[1] + 1):
            root = world.root(tx, ty)
            if root is None:
                continue
            V, holes, top = WM.terrain(root)
            M = np.full((128, 128), np.nan)  # (the quads' middles)
            for magic, a, b in adt.iter_chunks(root):
                if magic != "MCNK":
                    continue
                ix, iy = struct.unpack_from("<II", root, a + 4)
                if ix >= 16 or iy >= 16:
                    continue
                base = struct.unpack_from("<f", root, a + 0x68 + 8)[0]
                for m2, a2, b2 in adt.iter_chunks(root, a + 128, b):
                    if m2 == "MCVT" and b2 - a2 >= 145 * 4:
                        mcvt = np.frombuffer(root[a2:a2 + 145 * 4], np.float32)
                        M[iy * 8:iy * 8 + 8, ix * 8:ix * 8 + 8] = np.array([mcvt[i * 17 + 9:i * 17 + 17] for i in range(8)]) + base
                        break
            X0, Y0 = (32 - ty) * T, (32 - tx) * T
            i0, i1 = max(0, int((X0 - x1) // Q)), min(127, int((X0 - x0) // Q))
            j0, j1 = max(0, int((Y0 - y1) // Q)), min(127, int((Y0 - y0) // Q))
            if i0 > i1 or j0 > j1:
                continue
            I, J = np.meshgrid(np.arange(i0, i1 + 1), np.arange(j0, j1 + 1), indexing="ij")
            I, J = I.ravel(), J.ravel()
            ok = (~holes[I, J] & np.isfinite(V[I, J]) & np.isfinite(V[I + 1, J]) & np.isfinite(V[I, J + 1])
                  & np.isfinite(V[I + 1, J + 1]) & np.isfinite(M[I, J]))
            I, J = I[ok], J[ok]

            def P(a, b):
                return np.stack([X0 - a * Q, Y0 - b * Q, V[a, b]], -1)
            A, B, C, D = P(I, J), P(I + 1, J), P(I, J + 1), P(I + 1, J + 1)
            E = np.stack([X0 - (I + 0.5) * Q, Y0 - (J + 0.5) * Q, M[I, J]], -1)
            g = (V[I, J] + V[I + 1, J] + V[I, J + 1] + V[I + 1, J + 1]) / 4
            wt = top[I, J]
            ok_w = ~(np.isfinite(wt) & (wt - g > WM.WADE))
            for a_, b_ in ((A, B), (B, D), (D, C), (C, A)):
                tris.append(np.stack([a_, b_, E], 1))
                walk.append(ok_w)
    if not tris:
        return np.zeros((0, 3, 3)), np.zeros(0, bool)
    return np.concatenate(tris), np.concatenate(walk)


MESH_PAD = 12.0  # yards round a patch's box its own mesh is built over (Recast erodes its edge by the agent's radius)


def patch_mesh(world, box) -> tuple:
    """A patch's own Recast mesh (worldmesh.navbuild, the world meshes' agent) over `box` and MESH_PAD round it, from the
    game's terrain at its own detail (fine_terrain) and the models' and doodads' faces (worldmesh.model_triangles):
    (the mesh as worldgrid's, the models' triangles (the walls' cut))."""
    from . import recastmesh as RM
    from . import worldgrid as WG
    b = (box[0] - MESH_PAD, box[1] - MESH_PAD, box[2] + MESH_PAD, box[3] + MESH_PAD)
    Tt, wt = fine_terrain(world, b)
    Mt = WM.model_triangles(world, b)
    T_ = np.concatenate([Tt, Mt]) if len(Mt) else Tt
    walk = np.concatenate([wt, RM._walkable(Mt)]) if len(Mt) else wt
    if len(Tt):
        walk[:len(Tt)] &= RM._walkable(Tt)
    if not len(T_) or not walk.any():
        return None, Mt
    polys = WM.parse(WM.navbuild(T_, walk, b))
    if not polys:
        return None, Mt
    return WG._mesh(polys, WM.join_sides(polys)), Mt


def box_grid(cont: int, tx: int, ty: int, gx0: int, gy0: int, w: int, h: int, mesh=None, models=None) -> FineGrid | None:
    """worldgrid.build_tile_grid's surfaces and links over a box of global fine cells (gx0, gy0, w x h) of `mesh` (a
    patch's own, patch_mesh; else tile (tx, ty)'s world mesh), without the water's surfaces; links into the ring round
    the box dropped. `models`: the model triangles for the walls' cut (else the tile's)."""
    import tempfile
    from . import worldgrid as WG
    if mesh is None:
        mesh = _tile_mesh(cont, tx, ty)
    if mesh is None or not mesh.vs:
        return None
    c = CELL
    x0, y0 = (gx0 - 1) * c, (gy0 - 1) * c  # (with a ring)
    nx, ny = w + 2, h + 2
    samples = CGP.rasterize(mesh, x0, y0, nx, ny, c)
    if not samples:
        return None
    surf = {k: WG.merge_cell(s, mesh, (x0 + (k[0] + 0.5) * c, y0 + (k[1] + 0.5) * c)) for k, s in samples.items()}
    links = WG.walked_links(surf, mesh, c, samples, x0, y0)
    rim: set = set()
    if models is None:
        WG.cut_wall_links(surf, links, WM.models_path(cont, tx, ty), mesh, rim, c, cont)
    else:
        with tempfile.TemporaryDirectory() as td:
            mp = Path(td) / "models.npy"
            np.save(mp, np.asarray(models, np.float32).reshape(-1, 3, 3))
            WG.cut_wall_links(surf, links, mp, mesh, rim, c, cont)
    # (the box's own cells, renumbered from its corner; MAX_IN_CELL a cell at most)
    out_s, out_l = {}, {}
    for (i, j), ss in surf.items():
        if 1 <= i <= w and 1 <= j <= h:
            out_s[(i - 1, j - 1)] = [list(s) for s in ss[:CGP.MAX_IN_CELL]]
    for (i, j, k), row in links.items():
        if (i - 1, j - 1) not in out_s or k >= CGP.MAX_IN_CELL:
            continue
        r2 = []
        z0 = out_s[(i - 1, j - 1)][k][0]
        for d, (dx, dy) in enumerate(CGP.DIRS):
            t = row[d]
            ni, nj = i - 1 + dx, j - 1 + dy
            ok = 0 <= t < CGP.MAX_IN_CELL and (ni, nj) in out_s and t < len(out_s[(ni, nj)])
            # (walked links only, never a drop: the city grid's layout has no drop to weigh against the player's safe
            # drop (its drops are links of their own), and a patch's 95 yd fall through Blackrock Mountain's floors
            # was a step to its search)
            if ok and abs(out_s[(ni, nj)][t][0] - z0) > CGP.dz_max(c * (math.sqrt(2) if dx and dy else 1)):
                ok = False
            r2.append(t if ok else -1)
        out_l[(i - 1, j - 1, k)] = r2
    return FineGrid(cont, (tx, ty), gx0 * c, gy0 * c, w, h, out_s, out_l)




def coarse_cell_of(g: FineGrid, n) -> tuple:
    x, y = g.point(n)
    return math.floor(x / WM.T * COARSE_PER), math.floor(y / WM.T * COARSE_PER)


# --- the coarse grid's side, asked of WorldGrid.lua itself (the harness: its links as the router reads them) -----------

# AGPS_FP_MAIN(cont, pts {x, y, z, ...}, dz, cap): for each point, 1 when the coarse cell there has a land floor within dz
# joined both ways to `cap` surfaces or more (the land players walk, not a ledge's island), else 0. Those found are
# remembered (AGPS_FP_MAINS), those apart too.
# AGPS_FP_DIST(cont, seeds {x, y, z, ...}, x0, y0, x1, y1, qs {x, y, z, ...}, dz1, dz2, cap): the coarse grid's way
# (yards, its links walked both ways only, within the box) from the seeds' main floors within dz1 to each query point's
# floors in its cell within dz1 and dz2: two lists, -1 for none.
LUA_BAKE = r"""
local WG = AGPS_NS.WorldGrid
local OPP = { 3, 4, 1, 2, 7, 8, 5, 6 }
AGPS_FP_MAINS = AGPS_FP_MAINS or {}
local function Floors(c, x, y, z, dz)
  local out = {}
  local gx, gy = math.floor(x / c.cell), math.floor(y / c.cell)
  for _, f in ipairs(WG.SurfacesAt(c, x, y)) do
    if f.f % 2 == 0 and math.floor(f.x / c.cell) == gx and math.floor(f.y / c.cell) == gy and math.abs(f.z - z) <= dz then
      out[#out + 1] = f
    end
  end
  return out
end
local function Each(c, key, ci, s, fn)
  local t = WG.Tile(c, key)
  for d = 1, 8 do
    local k = WG.Link(t, s, d)
    if k > 0 then
      local nk, nci = WG.Step(c, key, ci, d)
      local nt = nk and WG.Tile(c, nk)
      if nt and WG.Count(nt, nci) >= k then
        local s2 = WG.First(nt, nci) + k - 1
        local kb = WG.Link(nt, s2, OPP[d])
        if kb > 0 and WG.First(t, ci) + kb - 1 == s then fn(nk, nci, s2, nt) end
      end
    end
  end
end
-- (and the road links out of it, the bake's (worldbake.encode_links: a bridge's deck, a ledge's road, a recorded
-- walk's stretch the cells don't join), as the router's search takes them: fn(key, ci, s, t, yards))
local function Roads(c, id, fn)
  local out = c.out and c.out[id]
  if not out then return end
  for _, li in ipairs(out) do
    local L = c.links[li]
    local p = L and L.pts and L.pts[#L.pts]
    if p then
      for _, f in ipairs(WG.SurfacesAt(c, p[1], p[2])) do
        if f.id == L.b then fn(f.key, f.ci, f.s, WG.Tile(c, f.key), L.yd or 0) break end
      end
    end
  end
end
local function Main(c, f, cap)
  local M = AGPS_FP_MAINS
  if M[f.id] ~= nil then return M[f.id] end
  local seen, q, head, n = { [f.id] = true }, { { f.key, f.ci, f.s } }, 1, 1
  while head <= #q and n < cap do
    local e = q[head]
    head = head + 1
    local function Add(nk, nci, s2)
      local id = nk * WG.SHIFT + s2
      if not seen[id] then
        if M[id] == true then n = cap end
        seen[id] = true
        n = n + 1
        q[#q + 1] = { nk, nci, s2 }
      end
    end
    Each(c, e[1], e[2], e[3], Add)
    Roads(c, e[1] * WG.SHIFT + e[3], Add)
  end
  local main = n >= cap
  for id in pairs(seen) do if M[id] == nil then M[id] = main end end
  return main
end
function AGPS_FP_MAIN(cont, pts, dz, cap)
  local c = WG.Cont(cont)
  local out = {}
  for i = 1, #pts, 3 do
    local ok = 0
    for _, f in ipairs(Floors(c, pts[i], pts[i + 1], pts[i + 2], dz)) do
      if Main(c, f, cap) then ok = 1 break end
    end
    out[#out + 1] = ok
  end
  return out
end
function AGPS_FP_DIST(cont, seeds, x0, y0, x1, y1, qs, dz1, dz2, cap, fence)
  local c = WG.Cont(cont)
  local dist, hk, hv = {}, {}, {}
  local function Push(k, v)
    local i = #hk + 1
    hk[i], hv[i] = k, v
    while i > 1 do
      local p = math.floor(i / 2)
      if hv[p] <= hv[i] then break end
      hk[p], hk[i], hv[p], hv[i] = hk[i], hk[p], hv[i], hv[p]
      i = p
    end
  end
  local function Pop()
    local k, v = hk[1], hv[1]
    local n = #hk
    hk[1], hv[1] = hk[n], hv[n]
    hk[n], hv[n] = nil, nil
    n = n - 1
    local i = 1
    while true do
      local l, r, m = 2 * i, 2 * i + 1, i
      if l <= n and hv[l] < hv[m] then m = l end
      if r <= n and hv[r] < hv[m] then m = r end
      if m == i then break end
      hk[m], hk[i], hv[m], hv[i] = hk[i], hk[m], hv[i], hv[m]
      i = m
    end
    return k, v
  end
  local where = {}
  for i = 1, #seeds, 3 do
    for _, f in ipairs(Floors(c, seeds[i], seeds[i + 1], seeds[i + 2], dz1)) do
      if dist[f.id] == nil and Main(c, f, cap) then
        dist[f.id] = 0
        where[f.id] = { f.key, f.ci, f.s, f.x, f.y, f.z }
        Push(f.id, 0)
      end
    end
  end
  while hk[1] do
    local id, d = Pop()
    if d <= dist[id] then
      local e = where[id]
      local function Relax(nk, nci, s2, nt, yd)
        local id2 = nk * WG.SHIFT + s2
        local px, py = WG.Pt(c, nt, s2, nci)
        if px >= x0 and px <= x1 and py >= y0 and py <= y1
            and not (fence and fence[math.floor(px / c.cell) * 65536 + math.floor(py / c.cell)]) then
          local pz = WG.Z(c, nt, s2)
          local nd = d + (yd or math.sqrt((px - e[4]) ^ 2 + (py - e[5]) ^ 2 + (pz - e[6]) ^ 2))
          if dist[id2] == nil or nd < dist[id2] then
            dist[id2] = nd
            where[id2] = { nk, nci, s2, px, py, pz }
            Push(id2, nd)
          end
        end
      end
      Each(c, e[1], e[2], e[3], function(nk, nci, s2, nt) Relax(nk, nci, s2, nt) end)
      Roads(c, id, Relax)
    end
  end
  local o1, o2 = {}, {}
  for i = 1, #qs, 3 do
    local b1, b2 = -1, -1
    for _, f in ipairs(Floors(c, qs[i], qs[i + 1], qs[i + 2], math.max(dz1, dz2))) do
      local d = dist[f.id]
      if d then
        local dz = math.abs(f.z - qs[i + 2])
        if dz <= dz1 and (b1 < 0 or d < b1) then b1 = d end
        if dz <= dz2 and (b2 < 0 or d < b2) then b2 = d end
      end
    end
    o1[#o1 + 1], o2[#o2 + 1] = b1, b2
  end
  return o1, o2
end
"""


class Game:
    """The addon run offline (worldcoverage's harness) with the bake's Lua helpers."""

    def __init__(self):
        from . import worldcoverage as WC
        self.lua, self.ns = WC._game()
        self.lua.execute(LUA_BAKE)
        self._main = self.lua.eval("AGPS_FP_MAIN")
        self._dist = self.lua.eval("AGPS_FP_DIST")

    def _flat(self, pts):
        return self.lua.table_from([float(v) for p in pts for v in p[:3]])

    def main(self, cont, pts, dz=FLOOR_Z) -> list:
        if not pts:
            return []
        r = self._main(cont, self._flat(pts), dz, MAIN_MIN)
        return [bool(r[i + 1]) for i in range(len(pts))]

    def dist(self, cont, seeds, box, qs, dz1, dz2, fence=None) -> tuple:
        """(fence: coarse cells {(gx, gy)} the walk never steps into, a walled town's)"""
        if not seeds or not qs:
            return [-1.0] * len(qs), [-1.0] * len(qs)
        m = COARSE_MARGIN
        f = self.lua.table_from({gx * 65536 + gy: True for gx, gy in fence}) if fence else None
        a, b = self._dist(cont, self._flat(seeds), box[0] - m, box[1] - m, box[2] + m, box[3] + m, self._flat(qs),
                          dz1, dz2, MAIN_MIN, f)
        return [float(a[i + 1]) for i in range(len(qs))], [float(b[i + 1]) for i in range(len(qs))]

    def in_city(self, cont, x, y) -> bool:
        CG, WG = self.ns.CityGrid, self.ns.WorldGrid
        return bool(CG.CityFor(cont, x, y) or CG.GridCityAt(cont, x, y) or WG.NotMeshed(cont, x, y))


# --- the candidates (repeatable from the data) --------------------------------------------------------------------------

def candidates(game: Game, log=print) -> list:
    """[{cont, x, y, z, why}]: the spots the coarse grid doesn't serve (the module's doc, step 1). Stops in a capital's
    city grid (or a hall the world grid has no mesh for) are the city grid's: left out."""
    from . import gridcheck as GC
    from . import worldcoverage as WC
    out = []

    def add(cont, x, y, z, why, force=False):
        if cont not in (0, 1) or game.in_city(cont, x, y):
            return
        out.append({"cont": cont, "x": round(float(x), 1), "y": round(float(y), 1),
                    "z": None if z is None else round(float(z), 1), "why": why, "force": force})
    # (the named ones: the backstop)
    for cont, x, y, z, why in NAMED:
        add(cont, x, y, z, "named: " + why, True)
    feats = {}
    for cont, t, why in NAMED_WALKS:
        if cont not in feats:
            feats[cont] = json.loads((ADDON_DIR.parents[1] / "overrides" / f"roads_{cont}.geojson").read_text(
                encoding="utf-8"))["features"]
        for f in feats[cont]:
            if f["properties"].get("time") == t and f["properties"].get("zs"):
                cs, zs = f["geometry"]["coordinates"], f["properties"]["zs"]
                for k in range(0, len(cs), 3):
                    add(cont, cs[k][0], cs[k][1], zs[k], "named walk: " + why)
    # (the stops: no coarse floor within FLOOR_Z of the stop's height joined to the land players walk)
    stops = [d for d in WC.stops(game.ns) if d["z"] is not None and d["cont"] in (0, 1)]
    for cont in (0, 1):
        sel = [d for d in stops if d["cont"] == cont and not game.in_city(cont, d["x"], d["y"])]
        ok = game.main(cont, [(d["x"], d["y"], d["z"]) for d in sel])
        for d, good in zip(sel, ok):
            if not good:
                add(cont, d["x"], d["y"], d["z"], f"stop {d['kind']} {d['name']}: no coarse floor on the land walked")
    # (the listed gaps: the coverage sweep's own, worldcoverage.KNOWN_GAPS, where the floor is there but no walk is)
    by_key = {WC.exception_key(d): d for d in stops}
    for key, why in WC.KNOWN_GAPS.items():
        d = by_key.get(key)
        if d:
            add(d["cont"], d["x"], d["y"], d["z"], f"KNOWN_GAPS {key[0]}: {why}", True)
    # (every cave's ways in: a mouth whose coarse floors are all a ledge's island)
    caves = game.ns.Caves
    WG = game.ns.WorldGrid
    for cont in (0, 1):
        lst = caves[cont]
        if not lst:
            continue
        c = WG.Cont(cont)
        pts = []
        for i in range(1, len(lst) + 1):
            cv = lst[i]
            ways = cv[5]
            if not ways:
                continue
            for k in range(1, len(ways) + 1, 2):
                x, y = float(ways[k]), float(ways[k + 1])
                fs = WG.SurfacesAt(c, x, y) or {}
                for q in range(1, len(fs) + 1):
                    f = fs[q]
                    if int(f.f) % 2 == 0 and math.floor(f.x / c.cell) == math.floor(x / c.cell) \
                            and math.floor(f.y / c.cell) == math.floor(y / c.cell):
                        pts.append((x, y, float(f.z), str(cv[2])))
        ok = game.main(cont, pts, 1.0)
        for p, good in zip(pts, ok):
            if not good:
                add(cont, p[0], p[1], p[2], f"cave {p[3]}: its way in on an island of the coarse grid")
    # (the recorded walks the coarse grid can't follow: gridcheck's stretches off its floors)
    try:
        offs = GC.track_offenders()
    except Exception as e:  # noqa: BLE001
        log(f"  recorded walks not read: {e}")
        offs = {}
    for tid, bad in offs.items():
        cont = int(tid.split(":")[0])
        for b in bad:
            if b.get("kind") == "off" and b.get("grid") == "world" and b.get("at"):
                x, y, z = b["at"]
                add(cont, x, y, z, f"recorded walk {tid}: {b['yd']} yd off the coarse grid's floors")
    log(f"  {len(out)} candidates")
    return out


def clusters(cands: list) -> list:
    """[{id, cont, x, y, spread, spots [cand], named}]: the candidates within CLUSTER_YD of a cluster's first spot one
    patch's (the named first)."""
    out = []
    for c in sorted(cands, key=lambda c: (not c["why"].startswith("named"), c["cont"], c["x"], c["y"])):
        for k in out:
            if k["cont"] == c["cont"] and math.hypot(k["x0"] - c["x"], k["y0"] - c["y"]) <= CLUSTER_YD:
                k["spots"].append(c)
                k["named"] = k["named"] or c["why"].startswith("named")
                break
        else:
            out.append({"cont": c["cont"], "x0": c["x"], "y0": c["y"], "spots": [c],
                        "named": c["why"].startswith("named")})
    for i, k in enumerate(out, 1):
        k["id"] = i
        xs, ys = [s["x"] for s in k["spots"]], [s["y"] for s in k["spots"]]
        k["x"], k["y"] = (min(xs) + max(xs)) / 2, (min(ys) + max(ys)) / 2
        k["spread"] = max(max(xs) - min(xs), max(ys) - min(ys))
    return out


def walled_clusters() -> list:
    """The walled towns (WALLED) as clusters of their own: {id, cont, x, y, box, walled, spots: [], named: True}."""
    out = []
    for i, (cont, name, x0, y0, x1, y1) in enumerate(WALLED, 1):
        out.append({"id": WALLED_ID0 + i, "cont": cont, "x": (x0 + x1) / 2, "y": (y0 + y1) / 2, "x0": x0, "y0": y0,
                    "box": [x0, y0, x1, y1], "walled": name, "spots": [], "named": True, "spread": 0.0})
    return out


def sizes_for(k: dict) -> list:
    if k.get("walled"):
        x0, y0, x1, y1 = k["box"]
        return [max(x1 - x0, y1 - y0)]
    s = [b + k["spread"] for b in BOXES]
    if k["named"]:
        s.append(BIG_BOX + k["spread"])
    return s


# --- the triangles (needs the client) ------------------------------------------------------------------------------------

def tris_dir() -> Path:
    return data_dir() / "finepatch" / "tris"


def extract(cd, game: Game | None = None, log=print, only=None) -> list:
    """The candidates, their clusters, and each cluster's triangles over its biggest box (fine_terrain and the models')
    into data/finepatch/ (needs the client). The walled towns' (WALLED) too, over their boxes; `only` naming walled
    towns alone: theirs only, the candidates and clusters.json left as they are."""
    d = tris_dir()
    d.mkdir(parents=True, exist_ok=True)
    if only and all(i > WALLED_ID0 for i in only):
        ks = []
    else:
        game = game or Game()
        cands = candidates(game, log)
        ks = clusters(cands)
        (d.parent / "clusters.json").write_text(json.dumps(ks, indent=0), encoding="utf-8")
    worlds = {}
    n = 0
    for k in ks + walled_clusters():
        if only and k["id"] not in only:
            continue
        p = d / f"{k['id']}.npz"
        if p.exists():
            continue
        w = worlds.get(k["cont"]) or worlds.setdefault(k["cont"], WM.World(cd, k["cont"]))
        half = max(sizes_for(k)) / 2 + MESH_PAD
        box = (k["x"] - half, k["y"] - half, k["x"] + half, k["y"] + half)
        if k.get("walled"):
            x0, y0, x1, y1 = k["box"]
            box = (x0 - MESH_PAD, y0 - MESH_PAD, x1 + MESH_PAD, y1 + MESH_PAD)
        Tt, wt = fine_terrain(w, box)
        Mt = WM.model_triangles(w, box)
        np.savez_compressed(p, terrain=Tt.astype(np.float32), twalk=wt,
                            models=np.asarray(Mt, np.float32).reshape(-1, 3, 3), box=np.array(box))
        n += 1
        if n % 25 == 0:
            log(f"  {n} clusters' triangles")
    log(f"  {len(ks)} clusters' triangles in {d}")
    return ks


# --- the bake (no client: the triangles, navbuild, the harness) ----------------------------------------------------------

def _clip(T: np.ndarray, box) -> np.ndarray:
    if not len(T):
        return np.zeros(len(T), bool)
    lo, hi = T.min(axis=1), T.max(axis=1)
    return (hi[:, 0] >= box[0]) & (lo[:, 0] <= box[2]) & (hi[:, 1] >= box[1]) & (lo[:, 1] <= box[3])


def mesh_from(src: dict, box):
    """patch_mesh's mesh from a cluster's saved triangles, over `box` and MESH_PAD round it."""
    from . import recastmesh as RM
    from . import worldgrid as WG
    b = (box[0] - MESH_PAD, box[1] - MESH_PAD, box[2] + MESH_PAD, box[3] + MESH_PAD)
    Tt, wt = np.asarray(src["terrain"], float).reshape(-1, 3, 3), np.asarray(src["twalk"], bool)
    Mt = np.asarray(src["models"], float).reshape(-1, 3, 3)
    st, sm = _clip(Tt, b), _clip(Mt, b)
    Tt, wt, M2 = Tt[st], wt[st], Mt[sm]
    if len(Tt):
        wt = wt & RM._walkable(Tt)
    T_ = np.concatenate([Tt, M2]) if len(M2) else Tt
    walk = np.concatenate([wt, RM._walkable(M2)]) if len(M2) else wt
    if not len(T_) or not walk.any():
        return None, M2
    polys = WM.parse(WM.navbuild(T_, walk, b))
    if not polys:
        return None, M2
    return WG._mesh(polys, WM.join_sides(polys)), M2


def step_cost(g: FineGrid, a, b) -> float:
    (ax, ay), (bx, by) = g.point(a), g.point(b)
    dz = g.z(b) - g.z(a)
    return math.sqrt((bx - ax) ** 2 + (by - ay) ** 2 + dz * dz)


def fine_dist(g: FineGrid, seeds) -> dict:
    import heapq
    dist = {n: 0.0 for n in seeds}
    h = [(0.0, n) for n in seeds]
    heapq.heapify(h)
    while h:
        d, n = heapq.heappop(h)
        if d > dist.get(n, math.inf):
            continue
        for m in g.out(n):
            nd = d + step_cost(g, n, m)
            if nd < dist.get(m, math.inf):
                dist[m] = nd
                heapq.heappush(h, (nd, m))
    return dist


def judge(g: FineGrid, game: Game, cont: int) -> dict:
    """The patch's flags (F_DOOR, F_OK) from the fine and coarse ways in from its outer doors (the fine surfaces within
    RING_YD of its edge over a coarse floor of the land walked, DOOR_Z): {flags, fd (the fine way's yards), seeds}."""
    nodes = list(g.nodes())
    pts = [(*g.point(n), g.z(n)) for n in nodes]
    x1, y1 = g.x0 + g.w * g.cell, g.y0 + g.h * g.cell
    box = (g.x0, g.y0, x1, y1)
    ring = [i for i, (x, y, _z) in enumerate(pts) if min(x - g.x0, y - g.y0, x1 - x, y1 - y) <= RING_YD]
    main = game.main(cont, [pts[i] for i in ring], DOOR_Z)
    seeds = [ring[k] for k, ok in enumerate(main) if ok]
    fd = fine_dist(g, [nodes[i] for i in seeds])
    # (and from each side of the box apart: the coarse grid may walk in from one side and not another, Syurana's from
    # the west onto the floor under hers)
    def side(i):
        x, y, _z = pts[i]
        return min(((x - g.x0, 0), (x1 - x, 1), (y - g.y0, 2), (y1 - y, 3)))[1]
    by_side = defaultdict(list)
    for i in seeds:
        by_side[side(i)].append(i)
    ok = {n: True for n in nodes}
    door = {n: True for n in nodes}
    seen = {n: False for n in nodes}
    for _sd, ss in sorted(by_side.items()):
        fs = fine_dist(g, [nodes[i] for i in ss])
        cd_ok, cd_door = game.dist(cont, [pts[i] for i in ss], box, pts, FLOOR_Z, DOOR_Z)
        for i, n in enumerate(nodes):
            f = fs.get(n)
            if f is None:
                continue  # (not walked in from this side on the fine grid either)
            seen[n] = True
            lim = OK_FACTOR * f + OK_SLACK
            if not (0 <= cd_ok[i] <= lim):
                ok[n] = False
            if not (0 <= cd_door[i] <= lim):
                door[n] = False
    flags = {}
    for n in nodes:
        o = seen[n] and ok[n]
        flags[n] = (F_DOOR if o and door[n] else 0) | (F_OK if o else 0)
    # (the outer doors themselves: the coarse grid's land walked, where the fine grid's ways in start; a spot reached
    # only from them had no door its patch's door walk starts from, Timothy Clark's in the Wetlands)
    for i in seeds:
        flags[nodes[i]] = F_DOOR | F_OK
    return {"flags": flags, "fd": fd, "seeds": len(seeds)}


def spot_nodes(g: FineGrid, spot: dict) -> list:
    i, j = int(math.floor((spot["x"] - g.x0) / g.cell)), int(math.floor((spot["y"] - g.y0) / g.cell))
    if spot["z"] is None:
        return [(i, j, k) for k in range(len(g.surf.get((i, j), ())))]
    n = g.at(spot["x"], spot["y"], spot["z"], SPOT_Z)
    return [n] if n else []


def prune(g: FineGrid, keep: set) -> FineGrid:
    """Only the surfaces `keep` (each cell's renumbered in height order, links to the others dropped)."""
    remap, surf = {}, {}
    for (i, j), ss in g.surf.items():
        new = []
        for k, s in enumerate(ss):
            if (i, j, k) in keep:
                remap[(i, j, k)] = (i, j, len(new))
                new.append(s)
        if new:
            surf[(i, j)] = new
    links = {}
    for n, m in remap.items():
        row = g.links.get(n, [-1] * 8)
        r2 = []
        for d, (dx, dy) in enumerate(CGP.DIRS):
            t = row[d]
            tgt = remap.get((n[0] + dx, n[1] + dy, t)) if t >= 0 else None
            r2.append(tgt[2] if tgt else -1)
        links[m] = r2
    out = FineGrid(g.cont, g.tile, g.x0, g.y0, g.w, g.h, surf, links)
    out.flags = {remap[n]: f for n, f in g.flags.items() if n in remap}
    return out


def bake_cluster(k: dict, game: Game, log=print) -> dict:
    """One cluster's patch: the first box (sizes_for) whose fine grid serves one of its spots the coarse grid doesn't
    (the spot's floor not F_OK, reached from the outer doors); its grid pruned to what the doors join. {id, ok, why,
    side, grid (a FineGrid) ...}."""
    p = tris_dir() / f"{k['id']}.npz"
    if not p.exists():
        return {"id": k["id"], "ok": False, "why": "no triangles"}
    with np.load(p) as d:
        src = {q: d[q] for q in d.files}
    tx, ty = WM.tile_of(k["x"], k["y"])
    why = "no mesh"
    for side in sizes_for(k):
        half = side / 2
        box = (k["x"] - half, k["y"] - half, k["x"] + half, k["y"] + half)
        mesh, models = mesh_from(src, box)
        if mesh is None:
            continue
        gx0, gy0 = math.floor(box[0] / CELL), math.floor(box[1] / CELL)
        w, h = math.ceil(box[2] / CELL) - gx0, math.ceil(box[3] / CELL) - gy0
        g = box_grid(k["cont"], tx, ty, gx0, gy0, w, h, mesh=mesh, models=models)
        if g is None or not g.surf:
            continue
        j = judge(g, game, k["cont"])
        g.flags = j["flags"]
        # (a spot the data says the coarse grid fails, whatever its links say (the named, the coverage sweep's own
        # KNOWN_GAPS: Syurana's floor is linked from every side, yet the walk from the west ends on the floor under
        # hers): the patch's round it, FORCE_YD)
        for s in k["spots"]:
            if s.get("force") and s["z"] is not None:
                for n in g.nodes():
                    (px, py), pz = g.point(n), g.z(n)
                    if math.hypot(px - s["x"], py - s["y"]) <= FORCE_YD and abs(pz - s["z"]) <= SPOT_Z:
                        g.flags[n] &= ~(F_OK | F_DOOR)
        served, coarse_ok, unreached = [], 0, 0
        for s in k["spots"]:
            for n in spot_nodes(g, s):
                if g.flags[n] & F_OK:
                    coarse_ok += 1
                elif n in j["fd"]:
                    served.append((s, n))
                else:
                    unreached += 1
        if not served:
            if coarse_ok and not unreached:
                why = f"the coarse grid serves its spots ({coarse_ok})"
                break
            why = f"{unreached} spots not reached from the outer doors ({j['seeds']} of them) at {side:.0f} yd"
            continue
        # (kept: the surfaces the outer doors reach, and those with a way to a door)
        doors = {n for n, f in g.flags.items() if f & F_DOOR}
        keep = set(j["fd"]) | g.reach_to(doors)
        g2 = prune(g, keep)
        return {"id": k["id"], "ok": True, "side": side, "grid": g2, "served": sorted({s["why"] for s, _n in served}),
                "spots": len(k["spots"]), "surfaces": sum(len(v) for v in g2.surf.values()),
                "doors": sum(1 for f in g2.flags.values() if f & F_DOOR)}
    return {"id": k["id"], "ok": False, "why": why}


def roof_tops(g: FineGrid, models) -> dict:
    """{(i, j): the highest of the models' faces (WMOs' and doodads', walkable or not: a pitched roof too) over each
    fine cell's middle} (WALLED_ROOFED)."""
    tops = {}
    M = np.asarray(models, float).reshape(-1, 3, 3)
    if not len(M) or not g.surf:
        return tops
    cx = g.x0 + (np.arange(g.w) + 0.5) * g.cell
    cy = g.y0 + (np.arange(g.h) + 0.5) * g.cell
    top = np.full((g.w, g.h), -np.inf)
    for t in M:
        a, b, c = t
        i0, i1 = max(0, int((t[:, 0].min() - g.x0) / g.cell)), min(g.w - 1, int((t[:, 0].max() - g.x0) / g.cell))
        j0, j1 = max(0, int((t[:, 1].min() - g.y0) / g.cell)), min(g.h - 1, int((t[:, 1].max() - g.y0) / g.cell))
        den = (b[0] - a[0]) * (c[1] - a[1]) - (c[0] - a[0]) * (b[1] - a[1])
        if i0 > i1 or j0 > j1 or abs(den) < 1e-9:
            continue
        qx, qy = np.meshgrid(cx[i0:i1 + 1] - a[0], cy[j0:j1 + 1] - a[1], indexing="ij")
        u = (qx * (c[1] - a[1]) - (c[0] - a[0]) * qy) / den
        v = ((b[0] - a[0]) * qy - qx * (b[1] - a[1])) / den
        z = np.where((u >= 0) & (v >= 0) & (u + v <= 1), a[2] + u * (b[2] - a[2]) + v * (c[2] - a[2]), -np.inf)
        sub = top[i0:i1 + 1, j0:j1 + 1]
        np.maximum(sub, z, out=sub)
    for (i, j) in g.surf:
        if np.isfinite(top[i, j]):
            tops[(i, j)] = float(top[i, j])
    return tops


def roofed_nodes(g: FineGrid, tops: dict) -> set:
    """The surfaces {(i, j, k)} under a roof: a model's face (roof_tops) or another floor ROOF_Z or more over them (a
    cellar under the ground: Brill's Captured Scarlet Zealot, 6 yd under the yard by the inn, in by the inn's stair)."""
    out = set()
    for (i, j), ss in g.surf.items():
        t = max([s[0] for s in ss] + [tops.get((i, j), -math.inf)])
        out.update((i, j, k) for k, s in enumerate(ss) if t - s[0] >= ROOF_Z)
    return out


def crawl_nodes(g: FineGrid, tops: dict) -> set:
    """The surfaces under a roof with another surface over them less than CRAWL_Z higher, under the roof too: the
    ground under a building's floor (WALLED_ROOFED)."""
    out = set()
    for (i, j), ss in g.surf.items():
        t = tops.get((i, j))
        if t is None:
            continue
        for k, s in enumerate(ss):
            if t - s[0] >= ROOF_Z and any(0 < o[0] - s[0] < CRAWL_Z and o[0] < t for o in ss):
                out.add((i, j, k))
    return out


def roofed_cells(g: FineGrid, tops: dict) -> set:
    """The coarse cells {(gx, gy)} ROOF_MIN or more of whose fine cells have their lowest floor under a roof
    (roof_tops; WALLED_ROOFED)."""
    k = WM.T / COARSE_PER
    n = defaultdict(int)
    for (i, j), ss in g.surf.items():
        t = tops.get((i, j))
        if t is not None and t - min(s[0] for s in ss) >= ROOF_Z:
            x, y = g.x0 + (i + 0.5) * g.cell, g.y0 + (j + 0.5) * g.cell
            n[(math.floor(x / k), math.floor(y / k))] += 1
    return {c for c, v in n.items() if v >= ROOF_MIN}


def fence_cells(g: FineGrid, reached: set, coarse_cells, fill: bool = True, roofed: set | None = None) -> set:
    """A walled town's fence (WALLED): the coarse cells {(gx, gy)} where the town lies over the ground: the patch's
    reached floors there UNDER_Z or more apart (a street over the ground under the platform), or a reached land floor of
    the coarse grid UNDER_Z or more under the patch's with no patch floor within FLOOR_Z of it (ground only the coarse
    grid walks); and every cell they shut in (not joined to the box's rim by cells outside the fence, side to side).
    `coarse_cells(gx, gy)`: [(z, flags)]. `roofed` (WALLED_ROOFED: roofed_cells): buildings' cells, fenced too with
    the cells they shut in, not grown."""
    k = WM.T / COARSE_PER
    fine = defaultdict(list)
    for n in reached:
        x, y = g.point(n)
        fine[(math.floor(x / k), math.floor(y / k))].append(g.z(n))
    under = set()
    for (gx, gy), zs in fine.items():
        top = max(zs)
        if top - min(zs) >= UNDER_Z:
            under.add((gx, gy))
            continue
        for cz, f in coarse_cells(gx, gy):
            if not f & F_REACH or f & F_SWIM:
                continue
            if top - cz >= UNDER_Z and not any(abs(z - cz) <= FLOOR_Z for z in zs):
                under.add((gx, gy))
                break
    gx0, gy0 = math.floor(g.x0 / k), math.floor(g.y0 / k)
    gx1, gy1 = math.floor((g.x0 + g.w * g.cell) / k), math.floor((g.y0 + g.h * g.cell) / k)
    # (closed over its gaps, CLOSE_CELLS: grown, its holes filled, shrunk back; a courtyard walled in on the ground,
    # one floor, is the town's too)
    r = CLOSE_CELLS
    grown = {(gx + dx, gy + dy) for gx, gy in under for dx in range(-r, r + 1) for dy in range(-r, r + 1)}
    filled = _filled(grown, gx0, gy0, gx1, gy1) if fill else grown
    out = {(gx, gy) for gx, gy in filled
           if all((gx + dx, gy + dy) in filled for dx in range(-r, r + 1) for dy in range(-r, r + 1))} | (under & filled)
    if roofed:
        out |= _filled(set(roofed), gx0, gy0, gx1, gy1)
    return out


def gate_cells(cont: int, box) -> set:
    """The coarse cells {(gx, gy)} a reviewed town gate's passage (modelwalls.GATES) through the box touches: never the
    fence's. An arch over a gate stands UNDER_Z or more over the street under it, and its cells were the fence's: the
    world grid never stepped into them from outside the fence, so no walk left the town by that gate (1.4.6, Hammerfall's
    south gate: from inside, every walk out went round by the north gate, Stromgarde Keep 353 s to 2114 s by a
    flight)."""
    from .modelwalls import GATES
    k = WM.T / COARSE_PER
    out = set()
    for c, ax, ay, bx, by, _why in GATES:
        if c != cont or not (box[0] <= (ax + bx) / 2 <= box[2] and box[1] <= (ay + by) / 2 <= box[3]):
            continue  # (its middle in the box: Hammerfall's gate line runs out past the box's west side)
        n = max(1, math.ceil(math.dist((ax, ay), (bx, by)) / 0.5))
        for q in range(n + 1):
            x, y = ax + (bx - ax) * q / n, ay + (by - ay) * q / n
            # (a point on a cell's side touches both cells)
            for gx in {math.floor((x - 1e-6) / k), math.floor((x + 1e-6) / k)}:
                for gy in {math.floor((y - 1e-6) / k), math.floor((y + 1e-6) / k)}:
                    out.add((gx, gy))
    return out


def _filled(under: set, gx0: int, gy0: int, gx1: int, gy1: int) -> set:
    """The cells of the box (gx0..gx1, gy0..gy1) in `under` or shut in by it (the box's rim not reached from them side to
    side through cells outside it)."""
    out, front = set(), []
    for gx in range(gx0, gx1 + 1):
        for gy in range(gy0, gy1 + 1):
            if (gx in (gx0, gx1) or gy in (gy0, gy1)) and (gx, gy) not in under:
                out.add((gx, gy))
                front.append((gx, gy))
    while front:
        gx, gy = front.pop()
        for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)):
            q = (gx + dx, gy + dy)
            if gx0 <= q[0] <= gx1 and gy0 <= q[1] <= gy1 and q not in out and q not in under:
                out.add(q)
                front.append(q)
    return {(gx, gy) for gx in range(gx0, gx1 + 1) for gy in range(gy0, gy1 + 1) if (gx, gy) not in out}


def bake_walled(k: dict, game: Game, log=print) -> dict:
    """A walled town's patch (WALLED): its whole box's fine grid, judged as any patch's (judge), its fence
    (fence_cells), every floor in the fence the patch's alone (no F_OK, no door), and only what the doors outside the
    fence reach kept. {id, ok, why, side, grid, fence: [(gx, gy)] ...}."""
    p = tris_dir() / f"{k['id']}.npz"
    if not p.exists():
        return {"id": k["id"], "ok": False, "why": "no triangles"}
    with np.load(p) as d:
        src = {q: d[q] for q in d.files}
    box = tuple(k["box"])
    tx, ty = WM.tile_of(k["x"], k["y"])
    mesh, models = mesh_from(src, box)
    if mesh is None:
        return {"id": k["id"], "ok": False, "why": "no mesh"}
    gx0, gy0 = math.floor(box[0] / CELL), math.floor(box[1] / CELL)
    w, h = math.ceil(box[2] / CELL) - gx0, math.ceil(box[3] / CELL) - gy0
    g = box_grid(k["cont"], tx, ty, gx0, gy0, w, h, mesh=mesh, models=models)
    if g is None or not g.surf:
        return {"id": k["id"], "ok": False, "why": "no grid"}
    roofed = k["walled"] in WALLED_ROOFED
    tops = roof_tops(g, models) if roofed else {}
    if roofed:
        # (the ground under a building's floor is no floor: Brill's town hall stands 2-4 yd over it, and the patch's walk
        # went in along the ground under the floor to Magistrate Sevren's spot, 3.5 yd under him)
        under = crawl_nodes(g, tops)
        g = prune(g, {n for n in g.nodes() if n not in under})
    j = judge(g, game, k["cont"])
    g.flags = j["flags"]
    C = coarse(k["cont"])
    fence = fence_cells(g, set(j["fd"]), C.cell_at, fill=k["walled"] not in WALLED_OPEN,
                        roofed=roofed_cells(g, tops) if roofed else None)
    fence -= gate_cells(k["cont"], box)
    kc = WM.T / COARSE_PER
    inside = 0
    # (an open town's (WALLED_OPEN) water's edge in the fence: a patch floor DOOR_Z or less over the coarse grid's
    # reached water there is a door, the swim in the bay to Booty Bay's landings; the coarse grid swims to it)
    open_town = k["walled"] in WALLED_OPEN
    water_doors = set()
    for n in g.nodes():
        x, y = g.point(n)
        cell = (math.floor(x / kc), math.floor(y / kc))
        if cell in fence:
            g.flags[n] = 0
            inside += 1
            if open_town and any(f & F_SWIM and f & F_REACH and 0 <= g.z(n) - cz <= DOOR_Z
                                 for cz, f in C.cell_at(*cell)):
                g.flags[n] = F_DOOR
                water_doors.add(n)
    # (a roofed town's floor under a roof, WALLED_ROOFED, is the patch's wherever its coarse cell is: no door, not the
    # coarse grid's (F_OK). Indoors in a cell the fence left to the coarse grid (a building's edge), the coarse walk to a
    # door there crossed the building's wall: Brill's town hall's west wall)
    if roofed:
        for n in roofed_nodes(g, tops):
            if n in g.flags:
                g.flags[n] &= ~(F_DOOR | F_OK)
    # (a door only where the coarse grid walks to it from the box's outer doors round the fence: a bank shut in by the
    # fence was a door no walk outside reached, and the leg had no way)
    doors = [n for n, f in g.flags.items() if f & F_DOOR]
    if doors:
        nodes = list(g.nodes())
        pts = [(*g.point(n), g.z(n)) for n in nodes]
        x1, y1 = g.x0 + g.w * g.cell, g.y0 + g.h * g.cell
        ring = [i for i, (x, y, _z) in enumerate(pts) if min(x - g.x0, y - g.y0, x1 - x, y1 - y) <= RING_YD]
        main = game.main(k["cont"], [pts[i] for i in ring], DOOR_Z)
        seeds = [pts[i] for i, ok in zip(ring, main) if ok]
        _cd, cd = game.dist(k["cont"], seeds, (g.x0, g.y0, x1, y1), [(*g.point(n), g.z(n)) for n in doors], FLOOR_Z,
                            DOOR_Z, fence)
        for n, v in zip(doors, cd):
            if v < 0 and n not in water_doors:
                g.flags[n] &= ~F_DOOR
    doors = {n for n, f in g.flags.items() if f & F_DOOR}
    if not doors:
        return {"id": k["id"], "ok": False, "why": "no door outside the fence"}
    keep = g.reach_from(doors) | g.reach_to(doors)
    g2 = prune(g, keep)
    return {"id": k["id"], "ok": True, "side": max(box[2] - box[0], box[3] - box[1]), "grid": g2,
            "fence": sorted(fence), "walled": k["walled"], "ground": k["walled"] in WALLED_ROOFED,
            "served": [f"walled: {k['walled']}"], "spots": 0,
            "surfaces": sum(len(v) for v in g2.surf.values()), "inside": inside, "water_doors": len(water_doors),
            "doors": sum(1 for f in g2.flags.values() if f & F_DOOR)}


def fence_text(cells) -> str:
    """A fence's cells as text: "gx0,gy0,w,h|" then each row of the box (gx from gx0) its runs of cells along gy, "a-b"
    from gy0, joined by ",", the rows by ";" (FinePatch.lua's FP.Fences reads it)."""
    cells = sorted(set(map(tuple, cells)))
    if not cells:
        return ""
    gxs, gys = [c[0] for c in cells], [c[1] for c in cells]
    gx0, gy0 = min(gxs), min(gys)
    w, h = max(gxs) - gx0 + 1, max(gys) - gy0 + 1
    rows = defaultdict(list)
    for gx, gy in cells:
        rows[gx - gx0].append(gy - gy0)
    parts = []
    for i in range(w):
        ys, runs, s = sorted(rows.get(i, ())), [], None
        for q, v in enumerate(ys):
            if s is None:
                s = v
            if q + 1 == len(ys) or ys[q + 1] != v + 1:
                runs.append(f"{s}-{v}")
                s = None
        parts.append(",".join(runs))
    return f"{gx0},{gy0},{w},{h}|" + ";".join(parts)


def fence_cells_of(text: str) -> set:
    """fence_text's cells back."""
    if not text:
        return set()
    head, body = text.split("|", 1)
    gx0, gy0, _w, _h = (int(v) for v in head.split(","))
    out = set()
    for i, row in enumerate(body.split(";")):
        for run in filter(None, row.split(",")):
            a, b = (int(v) for v in run.split("-"))
            out.update((gx0 + i, gy0 + q) for q in range(a, b + 1))
    return out


# --- the encoding and the files --------------------------------------------------------------------------------------------

class _Enc:
    """A patch's grid in buildinggrid.encode's frame: its occupied box's corner the origin, heights over oz."""

    def __init__(self, g: FineGrid):
        ii = [c[0] for c in g.surf]
        jj = [c[1] for c in g.surf]
        i0, j0 = min(ii), min(jj)
        self.ox, self.oy = g.x0 + i0 * g.cell, g.y0 + j0 * g.cell
        self.oz = math.floor(min(s[0] for ss in g.surf.values() for s in ss)) - 2.0
        self.cell, self.x0, self.y0 = g.cell, 0.0, 0.0
        self.surf = {(i - i0, j - j0): [[s[0] - self.oz, s[1], s[2] - self.ox, s[3] - self.oy] for s in ss]
                     for (i, j), ss in g.surf.items()}
        self.links = {(i - i0, j - j0, kk): row for (i, j, kk), row in g.links.items()}
        self.flags = {(i - i0, j - j0, kk): f for (i, j, kk), f in g.flags.items()}


def encode(g: FineGrid) -> tuple:
    """(string, (x, y, z) its frame's origin in the world): buildinggrid.encode's string of the patch."""
    from . import buildinggrid as BG
    e = _Enc(g)
    return BG.encode(e), (e.ox, e.oy, e.oz)


BAKE_VERSION = 3  # (the recipe's own changes: 2, no drops in a patch, the outer doors doors; 3, the coarse grid's road
# links walked in its judging, as the router walks them)
BAKE_PARAMS = ("BAKE_VERSION", "PER", "ZQ", "Z0", "IMPLIED_Q", "BOXES", "BIG_BOX", "FLOOR_Z", "DOOR_Z", "SPOT_Z", "RING_YD", "MAIN_MIN",
               "OK_FACTOR", "OK_SLACK", "COARSE_MARGIN", "CLUSTER_YD", "FORCE_YD", "MESH_PAD", "UNDER_Z", "CLOSE_CELLS")


def bake_stamp() -> str:
    g = globals()
    return hashlib.sha1("|".join(f"{k}={g[k]!r}" for k in BAKE_PARAMS).encode()).hexdigest()[:12]


NL = chr(10)
FOLDER = "AzerothGPS_WGFP"  # (one load-on-demand folder, a file a continent: loaded the first time a leg ends in a patch's box)
INDEX = "FinePatches.lua"  # (the patches' boxes, in the addon's Data: no patch's leg loads the folder)


def _box_of(r) -> tuple:
    if r.get("box"):
        return tuple(r["box"])
    ox, oy, _oz = r["origin"]
    w, h = (int(v) for v in r["enc"].split("|")[0].split(",")[2:4])
    return ox, oy, ox + w * CELL, oy + h * CELL


def texts(res: list) -> dict:
    """{file name: text}: the folder's Patches<cont>.lua, its toc, and the addon's Data/FinePatches.lua (the module's
    doc): each continent's patches `{ bake, cell, zq, z0, implied, m = { [id] = string }, p = "id,x,y,z,180;..." }`, and
    their boxes `ns.FinePatchBoxes[cont] = { bake, x0, y0, x1, y1, ... }`."""
    from . import worldbake as WB
    stamp = bake_stamp()
    by = defaultdict(list)
    for r in res:
        if r.get("ok"):
            by[r["cont"]].append(r)
    out = {}
    head = "-- GENERATED by `agps fine-patch bake --write` (app/azerothgps/finepatch.py). Do not edit by hand."
    idx = [head, "-- AzerothGPS's fine walk-grid patches' boxes (item 146): a leg ending in one loads the patches (AzerothGPS_WGFP).",
           "local _, ns = ...", "ns.FinePatchBoxes = {"]
    for cont in sorted(by):
        rs = sorted(by[cont], key=lambda r: r["id"])
        lines = [head, "-- AzerothGPS's fine walk-grid patches (item 146): 2 yd grids where the world grid's cells miss the way.",
                 "local all = AzerothGPS_FinePatches or {}", "AzerothGPS_FinePatches = all",
                 f'all[{cont}] = {{ bake = "{stamp}", cell = {CELL:.7f}, zq = {ZQ:g}, z0 = {Z0:g}, implied = {IMPLIED_Q}, m = {{']
        for r in rs:
            lines.append(f'  [{r["id"]}] = "{r["enc"]}",')
        lines.append("  },")
        p = ";".join(f"{r['id']},{r['origin'][0]:.4f},{r['origin'][1]:.4f},{r['origin'][2]:.2f},180" for r in rs)
        lines.append(f'  p = "{p}",')
        lines.append("}")
        out[f"Patches{cont}.lua"] = NL.join(lines) + NL
        boxes = ", ".join(f"{v:.1f}" for r in rs for v in _box_of(r))
        idx.append(f'  [{cont}] = {{ bake = "{stamp}", {boxes} }},')
    idx.append("}")
    # (the walled towns' fences, WALLED: the coarse cells the world grid's walks never step into from outside)
    fences = [(cont, r) for cont in sorted(by) for r in sorted(by[cont], key=lambda r: r["id"]) if r.get("fence")]
    idx.append("ns.FinePatchFences = {")
    for cont in sorted({c for c, _r in fences}):
        rows = ", ".join(f'{{ id = {r["id"]}, name = "{r["walled"]}", cells = "{fence_text(r["fence"])}"'
                         + (", ground = true" if r.get("ground") else "") + " }"
                         for c, r in fences if c == cont)
        idx.append(f"  [{cont}] = {{ {rows} }},")
    idx.append("}")
    out[INDEX] = NL.join(idx) + NL
    files = sorted(k for k in out if k.startswith("Patches"))
    out[f"{FOLDER}.toc"] = NL.join([f"## Interface: {WB.toc_interface()}",
                                      "## Title: |cff2680ffAzerothGPS map data: fine walk grids|r",
                                      f"## Notes: {WB.REGION_NOTES}", "## Author: AzerothGPS", "## Group: AzerothGPS",
                                      f"## IconTexture: {WB.REGION_ICON}", "## LoadOnDemand: 1",
                                      "## Dependencies: AzerothGPS", ""] + files + [""])
    return out


def sizes(tx: dict) -> dict:
    """The patches' bytes (the folder's), unpacked and in a zip (deflate, as the release's); the index's apart."""
    import io
    import zipfile
    fold = {k: v for k, v in tx.items() if k.startswith("Patches")}
    raw = sum(len(t.encode("utf-8")) for t in fold.values())
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        for k, t in fold.items():
            z.writestr(f"{FOLDER}/{k}", t)
    return {"unpacked": raw, "zip": len(buf.getvalue()), "files": len(fold), "index": len(tx.get(INDEX, "").encode())}


def write(tx: dict, log=print) -> list:
    """The folder (its files and toc, old ones removed) and the addon's Data/FinePatches.lua."""
    from . import worldbake as WB
    root = WB.addons_root()
    d = root / FOLDER
    d.mkdir(parents=True, exist_ok=True)
    for f in d.glob("Patches*.lua"):
        if f.name not in tx:
            f.unlink()
    out = []
    for k, t in tx.items():
        p = (root / "AzerothGPS" / "Data" / k) if k == INDEX else (d / k)
        p.write_text(t, encoding="utf-8", newline=NL)
        out.append(p)
    log(f"wrote {len(out)} files ({FOLDER}, Data/{INDEX})")
    return out


def bake(write_files: bool = False, log=print, only=None, shard: tuple = (0, 1)) -> dict:
    """`agps fine-patch bake`: every cluster's patch from its triangles (extract's), their sizes; `write_files`: the
    regions' Patches.lua. `shard` (i, n): only every n-th cluster from the i-th (its own report, `merge` joins them).
    The report: data/debug/finepatch/report[-i].json."""
    import time
    # (only walled towns, `only`: no candidates' clusters needed, as extract's)
    walled_only = bool(only) and all(i > WALLED_ID0 for i in only)
    cj = tris_dir().parent / "clusters.json"
    ks = ([] if walled_only and not cj.exists() else json.loads(cj.read_text(encoding="utf-8"))) + walled_clusters()
    game = Game()
    res = []
    t0 = time.time()
    for n, k in enumerate(ks, 1):
        if only and k["id"] not in only:
            continue
        if (n - 1) % shard[1] != shard[0]:
            continue
        t = time.time()
        try:
            r = bake_walled(k, game, log) if k.get("walled") else bake_cluster(k, game, log)
        except Exception:  # noqa: BLE001
            import traceback
            r = {"id": k["id"], "ok": False, "why": "error: " + traceback.format_exc()[-600:]}
        r.update(cont=k["cont"], x=k["x"], y=k["y"], s=round(time.time() - t, 1), named=k["named"],
                 spot_whys=sorted({s["why"] for s in k["spots"]})[:6])
        if r.get("ok"):
            r["enc"], r["origin"] = encode(r.pop("grid"))
            r["bytes"] = len(r["enc"])
        log(f"  [{n}/{len(ks)}] cluster {k['id']} ({k['cont']}, {k['x']:.0f}, {k['y']:.0f}): "
            + (f"patch {r['side']:.0f} yd, {r['surfaces']} surfaces, {r['doors']} doors, {r['bytes']} bytes"
               if r.get("ok") else r["why"]) + f" ({r['s']} s, {time.time() - t0:.0f} s in all)")
        res.append(r)
    suffix = f"-{shard[0]}" if shard[1] > 1 else ""
    work_dir().mkdir(parents=True, exist_ok=True)
    (work_dir() / f"results{suffix}.json").write_text(json.dumps(res), encoding="utf-8")
    if only:
        # (a few clusters baked again: the other shipped patches kept as they are, not dropped from the files)
        done = {r["id"] for r in res}
        res = sorted([r for r in shipped_results() if r["id"] not in done] + res, key=lambda r: r["id"])
    return report(res, write_files, log)


def merge(write_files: bool = False, log=print) -> dict:
    """`agps fine-patch merge`: the shards' results (bake --shard) as one bake: the report, the sizes, the files."""
    res = []
    for p in sorted(work_dir().glob("results-*.json")):
        res += json.loads(p.read_text(encoding="utf-8"))
    res.sort(key=lambda r: r["id"])
    return report(res, write_files, log)


def report(res: list, write_files: bool, log=print) -> dict:
    tx = texts(res)
    st = sizes(tx)
    st.update(patches=sum(1 for r in res if r.get("ok")), clusters=len(res), bake=bake_stamp())
    work_dir().mkdir(parents=True, exist_ok=True)
    (work_dir() / "report.json").write_text(json.dumps({"stats": st, "patches": [
        {k: v for k, v in r.items() if k != "enc"} for r in res]}, indent=1), encoding="utf-8")
    log(f"  {st['patches']} patches of {len(res)} clusters: {st['unpacked'] / 1e6:.2f} MB, zip {st['zip'] / 1e6:.2f} MB "
        f"in {FOLDER}")
    if write_files:
        write(tx, log)
    return st


# --- reading the shipped files (the tests') -----------------------------------------------------------------------------

def shipped(root: Path | None = None) -> dict:
    """{cont: {bake, m: {id: string}, p: [(id, x, y, z, yaw)]}} of the shipped folder's Patches<cont>.lua."""
    from . import worldbake as WB
    root = root or WB.addons_root()
    out = {}
    for f in sorted((root / FOLDER).glob("Patches*.lua")):
        txt = f.read_text(encoding="utf-8")
        m = re.search(r'all\[(\d+)\] = \{ bake = "(\w+)"', txt)
        if not m:
            continue
        ms = {int(k): v for k, v in re.findall(r'\n  \[(\d+)\] = "([^"]*)",', txt)}
        p = re.search(r'\n  p = "([^"]*)",', txt).group(1)
        ps = [(int(a), float(b), float(c), float(d), float(e)) for a, b, c, d, e in
              (q.split(",") for q in p.split(";") if q)]
        out[int(m.group(1))] = {"bake": m.group(2), "m": ms, "p": ps}
    return out


def shipped_results(root: Path | None = None) -> list:
    """The shipped patches as bake results (texts' records: id, cont, enc, origin, and a walled town's fence): what a
    bake of a few clusters (`bake --only`) keeps of the others."""
    from . import worldbake as WB
    root = root or WB.addons_root()
    fences = {}
    p = root / "AzerothGPS" / "Data" / INDEX
    if p.exists():
        for body in re.findall(r'\{ id = (\d+), name = "([^"]*)", cells = "([^"]*)"(, ground = true)?',
                               p.read_text(encoding="utf-8")):
            fences[int(body[0])] = {"walled": body[1], "fence": sorted(fence_cells_of(body[2])), "ground": bool(body[3])}
    out = []
    boxes = shipped_boxes(root)
    for cont, d in shipped(root).items():
        bx = boxes.get(cont, (None, []))[1]
        for n, (i, x, y, z, _yaw) in enumerate(sorted(d["p"])):
            r = {"id": i, "cont": cont, "ok": True, "enc": d["m"][i], "origin": (x, y, z)}
            if n < len(bx):
                r["box"] = bx[n]  # (as shipped: the origin read back is rounded)
            r.update(fences.get(i, {}))
            out.append(r)
    return out


def shipped_boxes(root: Path | None = None) -> dict:
    """{cont: (bake, [(x0, y0, x1, y1)])} of the addon's Data/FinePatches.lua."""
    from . import worldbake as WB
    root = root or WB.addons_root()
    p = root / "AzerothGPS" / "Data" / INDEX
    if not p.exists():
        return {}
    out = {}
    for cont, bake, nums in re.findall(r'\[(\d+)\] = \{ bake = "(\w+)", ([^}]*) \}', p.read_text(encoding="utf-8")):
        v = [float(q) for q in nums.split(",")]
        out[int(cont)] = (bake, [tuple(v[i:i + 4]) for i in range(0, len(v), 4)])
    return out
