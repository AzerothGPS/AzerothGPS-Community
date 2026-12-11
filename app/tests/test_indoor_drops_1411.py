"""1.4.11: drop links in the fine patches and the building grids, and the floor snapped to a planned drop's landing
(Kooki3z 2026-12-11, from a look at how another addon does spell jumps in Blackrock Mountain: the idea only, our own
data and code).

Before, a fine patch or a building's grid was walked only (finepatch.box_grid: "walked links only, never a drop"), so a
leg handed to one never took a drop or a spell jump: at Thorium Point (Searing Gorge, next to Blackrock Mountain) the
patch's 60 yd ledge was walked round, 886 yd. Now each shipped patch and building grid has its drops (griddrops.py),
each fall checked clear of walls and floors (the Forgewright's Tomb lesson, WorldGrid.lua's NO_DROP_IN checked again
in the game), taken as the world grid's are: only within the player's safe drop, a fall spell's when one is ready.

After a planned drop is taken (stood at its top, a fall seen, landed at its foot in its time window) the floor
followed is the landing's at once (Nav.WatchDrops, Nav.LandedZ; the world grid's and the city grids' trackers)."""

from __future__ import annotations

from pathlib import Path

import numpy as np
import pytest

from azerothgps import buildinggrid as BGP
from azerothgps import citygrid as CGP
from azerothgps import finepatch as FP
from azerothgps import griddrops as GD

ROOT = Path(__file__).resolve().parents[2]
ADDONS = ROOT / "addon"

MAGE = "IsPlayerSpell = function(id) return id == 130 end GetItemCount = function(id) return id == 17056 and 5 or 0 end"
NONE = "IsPlayerSpell = function(id) return false end GetItemCount = function(id) return 0 end"

# (Thorium Point's patch, cluster 1049: its ledge at 246 over the yard at 186)
TP_TOP = (-6738.7, -1117.6, 246.0)
TP_YARD = (-6711.6, -1153.0, 186.0)
# (Blackrock Mountain: the ring over the Molten Span, and down by the span)
BRM_RING = (-7494.7, -1073.4, 264.0)
BRM_SPAN = (-7533.8, -1068.5, 213.0)


# --- the bake's rule (no game) ------------------------------------------------------------------------------------------

def _two_cells(top_z=20.0, low_z=0.0):
    """A decoded grid (buildinggrid.decode's) of two cells side by side: a ledge at top_z, the floor east at low_z."""
    return {"x0": 0.0, "y0": 0.0, "w": 2, "h": 1, "cells": {
        (0, 0): [(top_z, 0, 4, 4, [0] * 8)],
        (1, 0): [(low_z, 0, 4, 4, [0] * 8)],
    }, "drops": []}


def _quad(x0, y0, z0, x1, y1, z1):
    """Two triangles: the rectangle (x0, y0, z0)-(x1, y1, z1) standing up (x0 == x1: a wall across x) or lying flat."""
    if x0 == x1:
        a, b, c, d = (x0, y0, z0), (x0, y1, z0), (x0, y1, z1), (x0, y0, z1)
    else:
        a, b, c, d = (x0, y0, z0), (x1, y0, z0), (x1, y1, z0), (x0, y1, z0)
    return np.array([[a, b, c], [a, c, d]], float)


def test_a_ledge_over_open_air_is_a_drop_with_its_fall():
    d = _two_cells()
    drops = GD.find(d, 2.0, GD.Tris(np.zeros((0, 3, 3))))
    assert [(q[0], q[1], q[2], CGP.DIRS[q[3]], q[4]) for q in drops] == [(0, 0, 0, (1, 0), 0)]
    assert drops[0][5] == 20.0


def test_a_drop_through_a_wall_is_never_made():
    """A wall on the ledge's edge (a railing, the tomb's walls): no drop; nor through a floor between (a fall must
    land on the first floor under it)."""
    d = _two_cells()
    wall = _quad(2.0, -5.0, 15.0, 2.0, 5.0, 30.0)  # (across the way off, at the top's body heights)
    assert GD.find(d, 2.0, GD.Tris(wall)) == []
    shelf = _quad(2.5, -5.0, 10.0, 4.5, 5.0, 10.0)  # (a floor between, over the landing)
    assert GD.find(d, 2.0, GD.Tris(shelf)) == []
    low_wall = _quad(2.0, -5.0, -5.0, 2.0, 5.0, 15.0)  # (the cliff's face under the edge: no wall to the fall)
    assert len(GD.find(d, 2.0, GD.Tris(low_wall))) == 1


def test_a_step_or_a_walked_way_is_no_drop():
    assert GD.find(_two_cells(2.0, 0.0), 2.0, GD.Tris(np.zeros((0, 3, 3)))) == []
    d = _two_cells()
    d["cells"][(0, 0)][0][4][0] = 1  # (linked east onto the floor: walked down)
    assert GD.find(d, 2.0, GD.Tris(np.zeros((0, 3, 3)))) == []


def test_the_drops_part_reads_back():
    d = _two_cells()
    drops = GD.find(d, 2.0, GD.Tris(np.zeros((0, 3, 3))))
    part = GD.encode(d, drops)
    assert GD.decode_part(part) == [(0, 0, 0)]
    assert GD.with_drops("a|b|c|d|e|old", part) == "a|b|c|d|e|" + part
    assert GD.with_drops("a|b|c|d|e", "") == "a|b|c|d|e"


def test_the_shipped_drops_read_back_and_never_land_in_a_no_drop_box():
    """Every shipped patch's drops point at real surfaces, their tops higher than their landings by DROP_MIN or more,
    and no landing is in WorldGrid.lua's NO_DROP_IN (Forgewright's Tomb)."""
    boxes = GD.no_drop_boxes()
    assert boxes.get(0), "WorldGrid.lua's NO_DROP_IN not read"
    n = spell = 0
    for r in FP.shipped_results(ADDONS):
        d = BGP.decode(r["enc"])
        idx = {v: k for k, v in GD.order(d).items()}
        pts = GD.points(d, FP.CELL)
        ox, oy, oz = r["origin"]
        for s, di, k in d["drops"]:
            a, b, kk = idx[s]
            dx, dy = CGP.DIRS[di]
            top, land = pts[(a, b, kk)], pts[(a + dx, b + dy, k)]
            fall = top[2] - land[2]
            assert fall >= GD.DROP_MIN - 0.01, (r["id"], top, land)
            assert not GD.in_boxes(boxes.get(r["cont"], []), land[0] + ox, land[1] + oy, land[2] + oz), r["id"]
            n += 1
            spell += fall > GD.spell_z()
    assert n > 10000 and spell > 100, (n, spell)


def test_the_building_grids_have_drops():
    n = 0
    for reg in BGP.shipped(ADDONS).values():
        for s in reg["m"].values():
            n += len(BGP.decode(s)["drops"])
    assert n > 10000, n


# --- the game -----------------------------------------------------------------------------------------------------------

@pytest.fixture(scope="module")
def game():
    pytest.importorskip("lupa")
    from azerothgps.gameharness import start
    lua, ns = start()
    st = ns.settings.gps
    st.cityGrid, st.worldGrid = True, True
    ns.WorldGrid.Set(True)
    ns.CityGrid.Set(True)
    ns.Nav.FUN = False
    ns.CharDB().faction = "Horde"
    lua.execute('UnitFactionGroup = function() return "Horde", "Horde" end')
    lua.execute("IsIndoors = function() return true end")
    lua.execute("AGPS_LEVEL = 60")
    lua.execute("AGPS_IDS = { IsPlayerSpell, GetItemCount, IsFalling }")
    yield lua, ns
    lua.execute("IsPlayerSpell, GetItemCount, IsFalling = AGPS_IDS[1], AGPS_IDS[2], AGPS_IDS[3]")
    lua.execute("IsIndoors = function() return false end")
    ns.settings.gps.expertJumper = False
    ns.FallSpells.Refresh()


def _settle(lua, ns, n=120):
    for _ in range(n):
        lua.execute("AGPS_T = AGPS_T + 0.5")
        ns.GPS.Update()
        if ns.Nav.route and not ns.Nav.route.pending:
            return


def _route(lua, ns, a, b, setup, uimap):
    N, R = ns.Nav, ns.Router
    ns.settings.gps.expertJumper = False
    N.Clear()
    N.ResetGridTrack()
    N.ResetRouteTrack()
    N.ResetTrack()
    N.ResetLanding()
    N.instanceAt = None
    lua.execute(setup)
    ns.FallSpells.Refresh()
    R.Reset()
    lua.execute(f"AGPS_T = (AGPS_T or 1000) + 60; AGPS_MAP = {uimap}; AGPS_POS = {{ {a[0]}, {a[1]}, 0, {a[2]} }}")
    N.SetStops(lua.eval(f"{{ {{ x = {b[0]}, y = {b[1]}, z = {b[2]}, cont = 0, name = 'stop' }} }}"), False, "red")
    N.Invalidate(True, True)
    ns.GPS.Follow()
    _settle(lua, ns)
    r = N.route
    assert r is not None and not r.pending
    return r


def _drops(ns, r):
    """Each drop on route r: (top x, y, z, foot z)."""
    R = ns.Router
    out = []
    for p in range(1, len(r.parts) + 1):
        part = r.parts[p]
        if not part.kinds:
            continue
        for i in range(1, len(part.pts) // 2):
            if part.kinds[i] == R.KIND_DROP and part.fz and part.fz[i] and part.fz[i + 1]:
                out.append((part.pts[2 * i - 1], part.pts[2 * i], part.fz[i], part.fz[i + 1]))
    return out


def test_thorium_point_slow_fall_takes_the_patch_s_ledge_and_spells_off_walk_round(game):
    """The patch's 60 yd ledge with Slow Fall ready (Expert jumper off: the spell's reach is enough), about 50 yd; with
    no fall spell the way round, over 800 yd. Before 1.4.11 both walked round."""
    lua, ns = game
    r = _route(lua, ns, TP_TOP, TP_YARD, MAGE, 1427)
    big = [q for q in _drops(ns, r) if q[2] - q[3] > 50]
    assert big and r.totalYards < 200, (r.totalYards, _drops(ns, r))
    assert len(ns.Nav.SpellJumps(r)) >= 1  # (its cast step and button: FallSpells, as the world grid's)
    walk = _route(lua, ns, TP_TOP, TP_YARD, NONE, 1427)
    assert not [q for q in _drops(ns, walk) if q[2] - q[3] > ns.Nav.PlainSafeDrop()], _drops(ns, walk)
    assert walk.totalYards > 4 * r.totalYards, (walk.totalYards, r.totalYards)


def test_a_patch_s_drop_landing_in_a_no_drop_box_is_never_taken(game):
    """WorldGrid.lua's NO_DROP_IN (Forgewright's Tomb's box) holds for the patches' drops too: a box over the yard
    under Thorium Point's ledge, and the route walks round with Slow Fall ready."""
    lua, ns = game
    forget = ("AGPS_NS.CityGrid.routes, AGPS_NS.CityGrid.order = {}, {} AGPS_NS.BuildingGrid.Reset() "
              "AGPS_NS.WorldGrid.Reset()")
    lua.execute("AGPS_NDI = AGPS_NS.WorldGrid.NO_DROP_IN[0]")
    try:
        lua.execute("local t = {} for i, b in ipairs(AGPS_NDI) do t[i] = b end "
                    "t[#t + 1] = { -6760, -1140, -6720, -1100, 150, 200 } AGPS_NS.WorldGrid.NO_DROP_IN[0] = t")
        lua.execute(forget)
        r = _route(lua, ns, TP_TOP, TP_YARD, MAGE, 1427)
        # (no drop off the ledge over the box: the route goes round to another ledge or walks)
        near = [q for q in _drops(ns, r) if abs(q[0] - TP_TOP[0]) < 15 and abs(q[1] - TP_TOP[1]) < 15]
        assert not near, _drops(ns, r)
    finally:
        lua.execute("AGPS_NS.WorldGrid.NO_DROP_IN[0] = AGPS_NDI")
        lua.execute(forget)
    assert lua.eval("#AGPS_NS.WorldGrid.NO_DROP_IN[0]") == 1


def test_blackrock_mountain_slow_fall_drops_from_the_ring_and_spells_off_walk(game):
    """Blackrock Mountain, the ring over the Molten Span down to the span: with Slow Fall a drop, shorter than the walk;
    with no fall spell the ramps."""
    lua, ns = game
    r = _route(lua, ns, BRM_RING, BRM_SPAN, MAGE, 1428)
    assert [q for q in _drops(ns, r) if q[2] - q[3] > ns.Nav.PlainSafeDrop()], _drops(ns, r)
    walk = _route(lua, ns, BRM_RING, BRM_SPAN, NONE, 1428)
    assert not [q for q in _drops(ns, walk) if q[2] - q[3] > ns.Nav.PlainSafeDrop()], _drops(ns, walk)
    assert r.totalYards < walk.totalYards, (r.totalYards, walk.totalYards)


@pytest.mark.parametrize("where", ["brm", "thorium"])
def test_the_floor_after_a_planned_drop_is_the_landing_s(game, where):
    """Stood at the drop's top, a fall seen, landed at its foot: the floor followed is the landing's (the world grid's
    tracker, and Nav.LandedZ for the city and patch grids'), at once."""
    lua, ns = game
    N = ns.Nav
    a, b, m = (BRM_RING, BRM_SPAN, 1428) if where == "brm" else (TP_TOP, TP_YARD, 1427)
    r = _route(lua, ns, a, b, MAGE, m)
    drops = N.PlannedDrops(r)
    big = [drops[i] for i in range(1, len(drops) + 1) if drops[i].fall > N.PlainSafeDrop()]
    assert big, [(drops[i].z, drops[i].lz) for i in range(1, len(drops) + 1)]
    d = big[0]

    def at(x, y, falling):
        lua.execute(f"IsFalling = function() return {'true' if falling else 'false'} end")
        lua.execute(f"AGPS_T = AGPS_T + 0.5; AGPS_POS = {{ {x}, {y}, 0 }}")
        ns.GPS.Update()
        N.Status(x, y, 0)

    try:
        at(d.x, d.y, False)
        assert N.dropArmed is not None
        at((d.x + d.lx) / 2, (d.y + d.ly) / 2, True)
        at(d.lx, d.ly, True)
        at(d.lx, d.ly, False)
        assert N.LandedZ(0, d.lx, d.ly) == pytest.approx(d.lz)
        N.TrackGridZ(0, d.lx, d.ly)
        z = N.GridTrackZ(0)
        assert z is not None and abs(z - d.lz) <= N.LAND_FLOOR_Z, (z, d.lz)
    finally:
        lua.execute("IsFalling = AGPS_IDS[3]")
        N.ResetLanding()


def test_no_snap_without_a_fall(game):
    """Walked to the foot the long way (no fall seen): no landing, the trackers as before."""
    lua, ns = game
    N = ns.Nav
    r = _route(lua, ns, TP_TOP, TP_YARD, MAGE, 1427)
    drops = N.PlannedDrops(r)
    d = drops[1]
    lua.execute("IsFalling = function() return false end")
    try:
        for x, y in ((d.x, d.y), (d.lx, d.ly)):
            lua.execute(f"AGPS_T = AGPS_T + 0.5; AGPS_POS = {{ {x}, {y}, 0 }}")
            N.Status(x, y, 0)
        assert N.LandedZ(0, d.lx, d.ly) is None
    finally:
        lua.execute("IsFalling = AGPS_IDS[3]")
        N.ResetLanding()
