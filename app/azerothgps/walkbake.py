"""Baked walks (`agps walk-bake`, 1.4.10, the ideas page's #9; the idea from Shortest Path Forever, GPL-3, our own code
and data): the walks between the trip planner's fixed places, routed by the addon's own router and written as numbers
to addon/AzerothGPS/Data/Walks.lua, which BakedWalks.lua reads for N.Plan.

The places are the ones N.Plan walks between: each flight master on a continent (not down in a city), each end of a
boat, zeppelin, the tram and a teleporter, and each dungeon's way in from outside (Data/Pois.lua kind 1 and
Data/Transports.lua, as the addon has them at run time: the volunteers' places too). A walk is baked from each place to
each other one on its continent at most MAX_YD apart in a straight line, for each faction that can use both (a
faction's flight master, a ride of one faction's: that faction's only), as a level 60 character of that faction with the
default options walks it (the world grid and the capitals' grids on, the other faction's guards kept away from): the
router's own walk (Router.Route, the plan's fixed walk's options: Nav's LegOpts, the heights at its ends as the rides'
ends have them), every walk searched from the router's caches as new (Router.WallsChanged: the same walk whatever was
searched before it, so a bake is the same bake in any order and any shard).

Each walk's line: its yards, the extra its swims and blocked ground cost at the bake's swim weight (Nav.WeighedYards'
Passability.SegmentCost and blocked yards), its yards in water (WorldGrid.SwimYards), its yards in each zone (sampled as
Nav.PlanYards samples, PLAN_ZONE_STEP) and within reach of each of the other faction's towns (Router.HostileYards, the
towns at its own ends left out: Router.EndsExempt). A pair with the same line for both factions is written once ("B").

Heavy: about 3 s a walk on one core. `--shard i/n --out part.json` bakes the walks k with k % n == i (a many-core PC runs
the shards in parallel), `--merge part.json ...` writes the file from them; with neither, all of it in this process.

The header records what the bake was made from: the world grid's own bake ids (`wg`, which the addon checks: a bake for
another world grid is never read) and `inputs`, a digest of the routing data (inputs_digest); app/azerothgps/data/
walk_inputs.json (MANIFEST, not shipped) keeps where the regional data was (the roads, walls, terrain blocks, buildings,
capitals and the world grid's tiles, by square). stale() tells from the files alone which baked walks a change since
reaches, and test_baked_walks.py fails only on those, naming `agps walk-bake --refresh --write`, which bakes only them
again (refresh). It keeps itself fresh: `agps watch-roads` (the road watcher's imports) runs it after each import, and
`agps world-grid bake --write` after each world grid bake (a new grid: all of that continent's walks)."""

from __future__ import annotations

import hashlib
import json
import math
import os
import re
import time
from pathlib import Path

from .paths import ADDON_DIR

OUT = ADDON_DIR / "Data" / "Walks.lua"
FORMAT = 1
MAX_YD = 5000  # (walks longer as the crow flies: the planner's straight line, as before)
CONTS = (0, 1, 2991)
SIDES = (("A", "Alliance"), ("H", "Horde"))

# The routing data a walk depends on (inputs_digest): any change to one of these is a stale bake.
INPUT_FILES = ("Roads.lua", "Caves.lua", "CityGrid.lua", "Capitals.lua", "WorldGrid0.lua", "WorldGrid1.lua",
               "WorldGrid2991.lua", "Terrain.lua", "TerrainDown.lua", "TerrainHPA.lua", "Bridges.lua", "ModelWalls.lua",
               "Buildings.lua", "FinePatches.lua", "Hostile.lua", "Zones.lua", "Pois.lua", "Transports.lua",
               "Flights.lua", "Indoors.lua", "Liquids.lua")
# (not Data/VolunteerPlaces.lua, the daily volunteer review's: it only adds places, portals, ways in and flight
# masters. A baked walk is between two places and routed on the data above, so a new one changes none of them: its own
# walks aren't baked yet, and the planner takes its straight line there until the next refresh bakes them)
# (nor Data/VolunteerGuards.lua, 1.4.16, the review's guarded places: the routes bend round a new one at once, the
# planner's weights for the walks near it take it at the next refresh; a stale bake each day would fail its PR)

BAKE_LUA = r"""
local ns = AGPS_NS
local N, R, P, WG, Geo = ns.Nav, ns.Router, ns.Passability, ns.WorldGrid, ns.Geo
AGPS_BAKE = {}
local function Side(f)
  f = f and tostring(f) or ""
  local a, h = f:find("A") ~= nil, f:find("H") ~= nil
  if not a and not h then a, h = true, true end
  return (a and "A" or "") .. (h and "H" or "")
end
-- The planner's fixed places on `cont`: { x, y, z, sides, what } each (Nav's Masters and N.Plan's ride ends).
function AGPS_BAKE.Places(cont)
  local out = {}
  for c, list in pairs(ns.Pois or {}) do
    for _, p in ipairs(list) do
      local lvl = p[7] and ns.CityLevels and ns.CityLevels[p[7]] and p[7]
      if p[1] == 1 and c == cont and not lvl and not tostring(p[4]):find("^zz") then
        out[#out + 1] = { x = p[2], y = p[3], z = N.FlightMasterZ({ cont, p[2], p[3] }), sides = Side(p[6]),
          what = "fm " .. tostring(p[5]) .. " " .. tostring(p[4]) }
      end
    end
  end
  for i, t in ipairs(ns.Transports or {}) do
    for e = 1, 2 do
      local c = e == 1 and t[1] or t[4]
      -- (a room reached only through a teleporter, Transports' `room`: walked to only from that room, not baked)
      if c == cont and not t.room then
        local z = e == 1 and t.z1 or (t.z2 or t.iz)
        out[#out + 1] = { x = e == 1 and t[2] or t[5], y = e == 1 and t[3] or t[6], z = z, sides = Side(t.faction),
          what = tostring(t[8]) .. " " .. tostring(e == 1 and t[9] or t[10]) }
      end
    end
  end
  return out
end
local function Round(v) return math.floor(v + 0.5) end
local function Shares(t)
  local ids = {}
  for id, yd in pairs(t) do if yd >= 0.5 then ids[#ids + 1] = id end end
  table.sort(ids)
  local out = {}
  for _, id in ipairs(ids) do out[#out + 1] = string.format("%d:%d", id, Round(t[id])) end
  return table.concat(out, ";")
end
-- A walk's line for `side` (the faction letter), as Nav.WeighedYards weighs its points with no zone too high.
function AGPS_BAKE.Measure(cont, r, side)
  if not (r and r.pts and #r.pts >= 4) or r.pending or N.Unwalkable(r) then return "x" end
  local pts, base = r.pts, Geo.Base(cont)
  local yd, extra, zones = 0, (r.blocked or 0) * ((R.BLOCKED_PENALTY or 12) - 1), {}
  local CG = ns.CityGrid
  local sw = WG and WG.SwimWeight and WG.SwimWeight() or 1.5
  for i = 1, #pts - 3, 2 do
    local x1, y1, x2, y2 = pts[i], pts[i + 1], pts[i + 2], pts[i + 3]
    local d = math.sqrt((x2 - x1) ^ 2 + (y2 - y1) ^ 2)
    yd = yd + d
    local n = math.max(1, math.ceil(d / N.PLAN_ZONE_STEP))
    for k = 0, n - 1 do
      local t = (k + 0.5) / n
      local z = R.ZoneAt(base, x1 + (x2 - x1) * t, y1 + (y2 - y1) * t)
      if z and z ~= 0 then zones[z] = (zones[z] or 0) + d / n end
    end
    local c = P and P.SegmentCost and P.SegmentCost(cont, x1, y1, x2, y2, 0)
    if c then extra = extra + math.max(0, c - d) end
    if CG and CG.SwimPiece and CG.SwimPiece(cont, x1, y1, x2, y2) then extra = extra + math.max(0, sw - 1) * d end
  end
  local wet = WG and WG.SwimYards and WG.SwimYards(cont, { pts = pts }) or 0
  local towns = {}
  local n = #pts
  if ns.Hostile and ns.Hostile[cont] and ns.Hostile[cont][side] and R.HostileYards then
    local ex = R.EndsExempt(cont, side, pts[1], pts[2], pts[n - 1], pts[n])
    for i = 1, n - 3, 2 do R.HostileYards(cont, pts[i], pts[i + 1], pts[i + 2], pts[i + 3], side, ex, towns) end
  end
  return string.format("%d|%d|%d|%s|%s", Round(yd), Round(extra), Round(wet), Shares(zones), Shares(towns))
end
-- The walk from (ax, ay) to (bx, by) on `cont` routed as the plan's fixed walk is (LegRoute's options: offroad false,
-- the heights at its ends), from the router's caches as new; its line for `side`. Searched again till two searches
-- find the same way (at most STABLE_TRIES; "no way" only when every one says so): the world grid's searches go on from
-- where the last one stopped (the game's recalculations every few seconds do the same), so a walk into a capital from a
-- cold start can come out "no way outside" (gridGap) where the next search finds it.
AGPS_BAKE.STABLE_TRIES = 6
function AGPS_BAKE.Walk(cont, ax, ay, az, bx, by, bz, side)
  local last
  for _ = 1, AGPS_BAKE.STABLE_TRIES do
    R.WallsChanged()
    local o = { offroad = false }
    if az or bz then o.z, o.tz = az, bz end
    local line = AGPS_BAKE.Measure(cont, R.Route(cont, ax, ay, bx, by, o), side)
    if line ~= "x" and line == last then return line end
    last = line
  end
  return last
end
"""


def _start():
    os.environ["AGPS_TEST_WORLD_GRID"] = "1"
    from .gameharness import start

    lua, ns = start()
    ns.Nav.FUN = False
    ns.settings.gps.worldGrid = True
    ns.settings.gps.cityGrid = True
    lua.execute("AGPS_LEVEL = 60")
    lua.execute(BAKE_LUA)
    return lua, ns


def _side(lua, ns, name: str) -> None:
    lua.execute(f"UnitFactionGroup = function() return '{name}' end")
    ns.CharDB().faction = name
    ns.Router.WallsChanged()


def key(x: float, y: float) -> str:
    """A place's key, as BakedWalks.lua's BW.Key ("%.0f:%.0f")."""
    return f"{_lua_round(x)}:{_lua_round(y)}"


def _lua_round(v: float) -> str:
    # (Lua's %.0f is C's printf: round half to even, as Python's own format)
    s = f"{v:.0f}"
    return "0" if s == "-0" else s


def places(lua, ns, cont: int) -> list[dict]:
    """The continent's fixed places, one per key (the first data row's height and name; the sides of all of them)."""
    got = {}
    for p in lua.eval("AGPS_BAKE.Places")(cont).values():
        k = key(float(p.x), float(p.y))
        if k in got:
            got[k]["sides"] = "".join(s for s in "AH" if s in got[k]["sides"] or s in str(p.sides))
            continue
        got[k] = {"key": k, "x": float(p.x), "y": float(p.y), "z": None if p.z is None else float(p.z),
                  "sides": str(p.sides), "what": str(p.what)}
    return sorted(got.values(), key=lambda p: (float(p["x"]), float(p["y"])))


def walk_list(lua, ns, conts=CONTS, max_yd: float = MAX_YD) -> list[tuple]:
    """Every walk to bake, in a fixed order: (cont, i, j, side letter) with i, j the places' indexes (from 0)."""
    out = []
    for cont in conts:
        ps = places(lua, ns, cont)
        for i, a in enumerate(ps):
            for j, b in enumerate(ps):
                if i == j or math.hypot(a["x"] - b["x"], a["y"] - b["y"]) > max_yd:
                    continue
                for s, _ in SIDES:
                    if s in a["sides"] and s in b["sides"]:
                        out.append((cont, i, j, s))
    return out


def bake(shard: tuple[int, int] = (0, 1), conts=CONTS, max_yd: float = MAX_YD, log=None, limit: int | None = None,
         only: list | None = None, started=None) -> dict:
    """The walks of shard (i, n): { "places": { cont: [place] }, "lines": { "cont:i:j:S": line } }. `only`: these
    walks (walk_list's) instead."""
    log = log or (lambda m: print(m, flush=True))
    lua, ns = started or _start()
    todo = only if only is not None else walk_list(lua, ns, conts, max_yd)
    mine = [w for k, w in enumerate(todo) if k % shard[1] == shard[0]]
    conts = CONTS if only is not None else conts
    if limit is not None:
        mine = mine[:limit]
    ps = {cont: places(lua, ns, cont) for cont in conts}
    walk = lua.eval("AGPS_BAKE.Walk")
    lines = {}
    t0 = time.time()
    for s, name in SIDES:
        _side(lua, ns, name)
        for n, (cont, i, j, side) in enumerate(w for w in mine if w[3] == s):
            a, b = ps[cont][i], ps[cont][j]
            lines[f"{cont}:{i}:{j}:{side}"] = str(walk(cont, a["x"], a["y"], a["z"], b["x"], b["y"], b["z"], side))
            if (len(lines)) % 25 == 0:
                log(f"  {len(lines)} of {len(mine)} walks, {time.time() - t0:.0f} s")
    return {"places": {str(c): v for c, v in ps.items()}, "lines": lines, "max_yd": max_yd,
            "header": header(lua, ns)}


def header(lua, ns) -> dict:
    """What the bake was made with: the world grid's bake ids, the safe drop, the Road tolerance, the swim weight."""
    wgd = ns.WorldGridData
    wg = {c: str(wgd[c].bake) for c in CONTS if wgd[c] is not None and wgd[c].bake is not None}
    tol = ns.Router.RoadTolerance()
    return {"wg": wg, "drop": float(ns.Nav.SafeDrop()), "tol": float(tol or 0), "swim": float(ns.WorldGrid.SwimWeight())}


# --- what a bake was made from, and which walks a change makes stale ---------------------------------------------------
# The routing data falls in three: the world grid's own bake ids (`wg`: a new one is a new grid, all of that continent's
# walks again, `agps world-grid bake --write` does it), the regional data (REGIONAL: a change there is somewhere, and
# only the walks that could pass near it are baked again) and the rest (OTHER_FILES: the places, the zones, the towns,
# the grids' code... all of the walks again). The regional data's state is kept beside the bake, out of the addon, in
# MANIFEST: per source and continent, a digest per square of CELL yards (the world grid: per map tile, and per region
# for a region folder's own files), so a checkout with no history can tell which walks a change reaches (stale).
MANIFEST = Path(__file__).resolve().parent / "data" / "walk_inputs.json"
REGIONAL = ("Roads.lua", "TerrainHPA.lua", "Buildings.lua", "Capitals.lua", "Liquids.lua")
OTHER_FILES = tuple(f for f in INPUT_FILES if f not in REGIONAL and not f.startswith("WorldGrid"))
CELL = 200.0  # yards: a regional change is known to the square it's in
TILE = 1600 / 3
REGION_TILES = 8  # (worldbake.REGION: a region folder's map tiles a side)
NEAR_YD = 100  # (a change this near a walk's ellipse: the walk baked again; the router weighs roads, not only yards)
CELL_PAD = CELL * 0.7072  # (a square's center to its corners)
REACH_PAD = {"hpa": 190, "buildings": 30, "liquids": 100}  # (and past them: half a terrain block's diagonal, a run of
# building cells, a far drop's reach into deep water: WorldGrid.FAR_DROP_CELLS)
TILE_PAD = TILE * 0.7072
CAPITAL_PAD = 900  # (a capital's labels to its walls and gates)
_NUM = re.compile(r"-?\d+(?:\.\d+)?")


def _norm(f: Path) -> bytes:
    return f.read_bytes().replace(b"\r\n", b"\n") if f.is_file() else b""


# What of Data/Transports.lua a walk can depend on: its places, not its timetables. A boat's or zeppelin's cycle, rides
# and waits (and the planner's seconds, the row's 7th field), and the generated header's client build and date, reach
# no walk (the bake walks between the docks, on foot), so they're left out of its digest: a timetable timed again
# (1.4.14: Riverglades' boat) isn't all of the walks baked again.
_TIMETABLE = re.compile(r", (?:cycle|ride1|ride2|wait1|wait2) = [\d.]+|, server = true")
_ROW_SECONDS = re.compile(r"^(\s*\{(?: [^,]+,){6} )\d+(, \")", re.M)


def _walk_input(name: str, f: Path) -> bytes:
    """A routing data file's bytes as its digest takes them (_norm; Transports.lua's timetables left out)."""
    b = _norm(f)
    if name != "Transports.lua":
        return b
    text = "\n".join(line for line in b.decode("utf-8").split("\n") if not line.startswith("--"))
    return _ROW_SECONDS.sub(r"\g<1>0\g<2>", _TIMETABLE.sub("", text)).encode("utf-8")


def _dig(*parts) -> str:
    h = hashlib.sha1()
    for p in parts:
        h.update(p if isinstance(p, bytes) else str(p).encode())
        h.update(b"\0")
    return h.hexdigest()[:8]


def _cell(x: float, y: float) -> str:
    return f"{math.floor(x / CELL)}:{math.floor(y / CELL)}"


def _line_cells(pts: list) -> set:
    """The squares a line (x, y pairs) passes through, sampled every quarter square along it."""
    out = set()
    for k in range(0, len(pts) - 1, 2):
        x, y = pts[k], pts[k + 1]
        out.add(_cell(x, y))
        if k + 3 < len(pts):
            nx, ny = pts[k + 2], pts[k + 3]
            n = int(math.hypot(nx - x, ny - y) // (CELL / 4))
            for s in range(1, n + 1):
                out.add(_cell(x + (nx - x) * s / (n + 1), y + (ny - y) * s / (n + 1)))
    return out


def _pairs_sections(text: str, names: tuple) -> dict:
    """ns.<name> sections' lines of x, y pairs ({...} of numbers only, or `pts = {...}`): {cont: {(x, y, ...)}}."""
    out, cont, inside = {}, None, False
    for line in text.splitlines():
        if line.startswith("ns."):
            inside = any(line.startswith(f"ns.{n} ") for n in names)
            cont = None
            continue
        if not inside:
            continue
        m = re.match(r"^  \[(\d+)\] = \{", line)
        if m:
            cont = int(m.group(1))
            continue
        m = re.search(r"pts = \{([-\d.,]+)\}", line) or re.match(r"^\s*\{([-\d.,]+)\},?\s*$", line)
        if m and cont is not None:
            vals = tuple(float(v) for v in m.group(1).split(","))
            out.setdefault(cont, set()).add(vals[: len(vals) // 2 * 2])
    return out


def _lines_source(sets: list) -> dict:
    """Lines (as routequality's readers give them) into {cont: {square: digest}}: each square's lines' digest."""
    by = {}
    for lines in sets:
        for cont, ls in lines.items():
            for line in ls:
                d = _dig(",".join(f"{v:.1f}" for v in line))
                for c in _line_cells(list(line)):
                    by.setdefault(str(cont), {}).setdefault(c, []).append(d)
    return {cont: {c: _dig(*sorted(v)) for c, v in cells.items()} for cont, cells in by.items()}


def _terrain_grids() -> dict:
    """Data/Terrain.lua's grids' placing: {cont: (tx0, ty0, cell)} (the cells of TerrainHPA's blocks and the buildings')."""
    head = _norm(ADDON_DIR / "Data" / "Terrain.lua").decode("utf-8", "replace").split("\nns.Hills", 1)[0]
    out = {}
    for c, a, b, s in re.findall(r"\[(\d+)\] = \{ tx0 = (-?\d+), ty0 = (-?\d+), cell = ([\d.]+),", head):
        out.setdefault(int(c), (int(a), int(b), float(s)))  # (ns.Terrain's own: the first; ns.Hills' coarser after it)
    return out


def _cell_xy(g: tuple, row: float, col: float) -> tuple:
    """A terrain cell's (row, col, from 1) center in world coordinates (Passability's CellCentre)."""
    tx0, ty0, cell = g
    k = TILE / cell
    return (32 - ty0 - (row - 0.5) / k) * TILE, (32 - tx0 - (col - 0.5) / k) * TILE


def _roads_source() -> dict:
    from . import routequality as rq

    text = _norm(ADDON_DIR / "Data" / "Roads.lua").decode("utf-8")
    return _lines_source([rq.road_lines(text), rq.floor_track_lines(text), rq.wall_lines(text),
                          _pairs_sections(text, ("WallOpens", "RoadOneWay"))])


def _hpa_source() -> dict:
    """TerrainHPA.lua's blocks: each one's text, by the square its center is in."""
    grids = _terrain_grids()
    text = _norm(ADDON_DIR / "Data" / "TerrainHPA.lua").decode("utf-8")
    by = {}
    for m in re.finditer(r"ns\.TerrainHPA\[(\d+)\] = \{ K = (\d+), nx = (\d+),[^\n]*?c = \{(.*?)\n\} \}", text, re.S):
        cont, K, nx = int(m.group(1)), int(m.group(2)), int(m.group(3))
        if cont not in CONTS or cont not in grids:
            continue
        for b, s in re.findall(r'\[(\d+)\]="([^"]*)"', m.group(4)):
            b = int(b)
            x, y = _cell_xy(grids[cont], (b // nx) * K + K / 2 + 0.5, (b % nx) * K + K / 2 + 0.5)
            by.setdefault(str(cont), {}).setdefault(_cell(x, y), []).append(f"{b}={s}")
    return {cont: {c: _dig(*sorted(v)) for c, v in cells.items()} for cont, cells in by.items()}


def _buildings_source() -> dict:
    """Buildings.lua's runs of closed cells (row, first column, count), by the square each run's middle is in."""
    grids = _terrain_grids()
    text = _norm(ADDON_DIR / "Data" / "Buildings.lua").decode("utf-8")
    by = {}
    for cont, body in re.findall(r"^  \[(\d+)\] = \{\n(.*?)\n  \},", text, re.S | re.M):
        cont = int(cont)
        if cont not in CONTS or cont not in grids:
            continue
        nums = [int(v) for v in _NUM.findall(body)]
        for k in range(0, len(nums) - 2, 3):
            row, col, n = nums[k], nums[k + 1], nums[k + 2]
            x, y = _cell_xy(grids[cont], row, col + (n - 1) / 2)
            by.setdefault(str(cont), {}).setdefault(_cell(x, y), []).append(f"{row},{col},{n}")
    return {cont: {c: _dig(*sorted(v)) for c, v in cells.items()} for cont, cells in by.items()}


def _liquids_source() -> dict:
    """Liquids.lua's lava cells (their runs) and deep water's cells, by the square each is in (1.4.11)."""
    from .roads.terrain import decode_row

    text = _norm(ADDON_DIR / "Data" / "Liquids.lua").decode("utf-8")
    cell = TILE / 64
    by = {}
    for m in re.finditer(r'\[(\d+)\] = \{ tx0 = (\d+), ty0 = (\d+), cell = [\d.]+, w = \d+, h = \d+, deepYd = [\d.]+, '
                         r'deepRow0 = (\d+),\s*lava = "([^"]*)",\s*deep = "([^"]*)"', text):
        cont, tx0, ty0, r0 = (int(v) for v in m.group(1, 2, 3, 4))
        if cont not in CONTS:
            continue
        got = by.setdefault(str(cont), {})
        for run in m.group(5).split(";"):
            if run:
                gx, gy = (int(v) for v in run.split(",")[:2])
                got.setdefault(_cell((gx + 0.5) * cell, (gy + 0.5) * cell), []).append("l" + run)
        for i, row in enumerate(m.group(6).split("/") if m.group(6) else []):
            gx = (32 - ty0) * 64 - (r0 + i)
            for col, v in enumerate(decode_row(row), 1):
                if v == 1:
                    gy = (32 - tx0) * 64 - col
                    got.setdefault(_cell((gx + 0.5) * cell, (gy + 0.5) * cell), []).append(f"d{gx},{gy}")
    return {cont: {c: _dig(*sorted(v)) for c, v in cells.items()} for cont, cells in by.items()}


def _capitals_source() -> dict:
    """Capitals.lua as a whole (its grids and gates are made together, `agps capitals --write`), at the squares of the
    capitals' labels: a change there bakes again the walks near any capital."""
    text = _norm(ADDON_DIR / "Data" / "Capitals.lua")
    d = _dig(text)
    out = {}
    for cont, body in re.findall(r"ns\.CityLabels\[(\d+)\] = \{\n(.*?)\n\}", text.decode("utf-8"), re.S):
        for x, y in re.findall(r"\{ (-?[\d.]+), (-?[\d.]+), \"", body):
            out.setdefault(cont, {})[_cell(float(x), float(y))] = d
    return out


def _wg_source() -> dict:
    """The world grid's region folders (AzerothGPS_WG<cont>_<rx>_<ry>): each map tile's own text and the road links
    from it ("t<key>"), and each folder's other files ("r<rx>:<ry>": the region's landmarks, buildings, toc)."""
    root = ADDON_DIR.parent
    out = {}
    for folder in sorted(root.glob("AzerothGPS_WG*_*_*")):
        m = re.match(r"AzerothGPS_WG(\d+)_(\d+)_(\d+)$", folder.name)
        if not m or int(m.group(1)) not in CONTS:
            continue
        cont, rx, ry = m.group(1), m.group(2), m.group(3)
        got = out.setdefault(cont, {})
        rest = []
        for f in sorted(p for p in folder.rglob("*") if p.is_file()):
            text = _norm(f).decode("utf-8", "replace")
            if f.name == "Data.lua":
                for k, s in re.findall(r'\n  \[(\d+)\] = "([^"]*)",', text):
                    got[f"t{k}"] = _dig(s)
                lm = re.search(r'links = "([^"]*)"', text)
                links = {}
                for link in (lm.group(1).split(";") if lm and lm.group(1) else []):
                    links.setdefault(link.split(":", 1)[0], []).append(link)
                for k, ls in links.items():
                    got[f"t{k}"] = _dig(got.get(f"t{k}", ""), *ls)
                text = re.sub(r'\n  \[\d+\] = "[^"]*",', "", text)
                text = re.sub(r'links = "[^"]*"', "", text)
            rest.append(f.relative_to(folder).as_posix())
            rest.append(text)
        got[f"r{rx}:{ry}"] = _dig(*rest)
    return out


SOURCES = {"roads": _roads_source, "hpa": _hpa_source, "buildings": _buildings_source, "capitals": _capitals_source,
           "liquids": _liquids_source, "wg": _wg_source}


def regions() -> dict:
    """The regional data as it is: {source: {cont: {key: digest}}} (MANIFEST's `sources`)."""
    return {name: fn() for name, fn in SOURCES.items()}


def _key_points(source: str, key: str) -> list:
    """Where a changed key is: [(x, y, pad)]: the walks whose ellipse comes within pad + NEAR_YD of one bake again."""
    if source == "wg":
        if key.startswith("r"):
            rx, ry = (int(v) for v in key[1:].split(":"))
            keys = [a * 64 + b for a in range(rx * REGION_TILES, rx * REGION_TILES + REGION_TILES)
                    for b in range(ry * REGION_TILES, ry * REGION_TILES + REGION_TILES)]
        else:
            keys = [int(key[1:])]
        # (a tile key is tx * 64 + ty, tx = floor(32 - y / TILE), ty = floor(32 - x / TILE): worldbake.tile_index)
        return [((31.5 - k % 64) * TILE, (31.5 - k // 64) * TILE, TILE_PAD) for k in keys]
    cx, cy = (int(v) for v in key.split(":"))
    pad = CAPITAL_PAD if source == "capitals" else CELL_PAD + REACH_PAD.get(source, 0)
    return [((cx + 0.5) * CELL, (cy + 0.5) * CELL, pad)]


def changed_points(old: dict, new: dict) -> dict:
    """The places the regional data differs between two of regions(): {cont: [(x, y, pad)]}."""
    out = {}
    for source in set(old) | set(new):
        o, n = old.get(source, {}), new.get(source, {})
        for cont in set(o) | set(n):
            oc, nc = o.get(cont, {}), n.get(cont, {})
            for key in set(oc) | set(nc):
                if oc.get(key) != nc.get(key):
                    out.setdefault(int(cont), []).extend(_key_points(source, key))
    return out


def input_parts() -> dict:
    """Digests of the routing data, apart: `other` (OTHER_FILES: all of the walks again) and each regional source's
    (the header's `parts`; which walks a regional change reaches comes from MANIFEST). Line endings left out."""
    parts = {}
    h = hashlib.sha256()
    for name in OTHER_FILES:
        f = ADDON_DIR / "Data" / name
        if f.is_file():
            h.update(name.encode())
            h.update(_walk_input(name, f))
    parts["other"] = h.hexdigest()[:12]
    for name, src in regions().items():
        parts[name] = hashlib.sha256(json.dumps(src, sort_keys=True).encode()).hexdigest()[:12]
    return parts


def inputs_digest(parts: dict | None = None) -> str:
    """One digest of input_parts: the header's `inputs` (and MANIFEST's: the pair belongs together)."""
    parts = parts or input_parts()
    return hashlib.sha256(",".join(f"{k}:{parts[k]}" for k in sorted(parts)).encode()).hexdigest()[:16]


def world_grid_ids() -> dict:
    """The world grid's bake ids as Data/WorldGrid<cont>.lua have them now: {cont: id}."""
    out = {}
    for cont in CONTS:
        m = re.search(r'bake = "([0-9a-f]+)"', _norm(ADDON_DIR / "Data" / f"WorldGrid{cont}.lua").decode("utf-8"))
        if m:
            out[cont] = m.group(1)
    return out


def merge(parts: list[dict]) -> dict:
    out = {"places": parts[0]["places"], "lines": {}, "max_yd": parts[0]["max_yd"], "header": parts[0]["header"]}
    for p in parts:
        if p["places"] != out["places"] or p["header"] != out["header"]:
            raise ValueError("the shards were baked from different data")
        out["lines"].update(p["lines"])
    return out


def render(res: dict, inputs: str | None = None, parts: dict | None = None) -> str:
    """Data/Walks.lua's text from a bake (its header's digests: `parts`, or the data as it is now, input_parts;
    `inputs` given: that digest and no parts, a test's)."""
    hd = res["header"]
    if inputs is not None:
        parts = {}
    elif parts is None:
        parts = input_parts()
    by = {}
    for k, line in res["lines"].items():
        cont, i, j, s = k.split(":")
        by.setdefault(int(cont), {}).setdefault((int(i), int(j)), {})[s] = line
    out = [
        "-- GENERATED by `agps walk-bake --write` (app/azerothgps/walkbake.py). Do not edit by hand.",
        "-- The trip planner's walks between fixed places (flight masters, docks, the tram's and teleporters' ends, the",
        "-- dungeons' ways in), routed by the addon's own router at build time (BakedWalks.lua reads them for N.Plan).",
        "-- Each continent: `nodes`, the places (\"x:y\"); `walks`, one line a walk from place i to j (from 1):",
        "-- \"i>j|S|yards|extra|water|zone:yd;...|town:yd;...\" (S: A, H, or B for both; \"S|x\": no way on foot),",
        "-- a pair with a walk of each faction's two, apart by a tab.",
        "local _, ns = ...",
        "ns.BakedWalksData = {",
        f"  format = {FORMAT}, drop = {hd['drop']:g}, tol = {hd['tol']:g}, swim = {hd['swim']:g}, max = {res['max_yd']:g},",
        "  wg = { " + ", ".join(f"[{c}] = \"{v}\"" for c, v in sorted((int(c), v) for c, v in hd["wg"].items())) + " },",
        f"  inputs = \"{inputs or inputs_digest(parts)}\",",
        "  parts = \"" + ",".join(f"{k}:{v}" for k, v in sorted(parts.items())) + "\",",
    ]
    for cont in sorted(by):
        ps = res["places"][str(cont)]
        rows = []
        for (i, j) in sorted(by[cont]):
            sides = by[cont][(i, j)]
            a, h = sides.get("A"), sides.get("H")
            if a is not None and a == h:
                cell = [f"B|{a}"]
            else:
                cell = [f"{s}|{sides[s]}" for s in ("A", "H") if s in sides]
            rows.append(f"{i + 1}>{j + 1}|" + "\t".join(cell))
        out.append(f"  [{cont}] = {{ nodes = \"{','.join(p['key'] for p in ps)}\",")
        out.append("    walks = [[")
        out.extend(rows)
        out.append("]] },")
    out.append("}")
    return "\n".join(out) + "\n"


def write(res: dict) -> Path:
    """Data/Walks.lua and MANIFEST, both of the data as it is now (the pair stale() reads)."""
    src = regions()
    parts = input_parts()
    OUT.write_text(render(res, parts=parts), encoding="utf-8", newline="\n")
    write_manifest(inputs_digest(parts), src)
    return OUT


def baked_header(text: str | None = None) -> dict:
    """Data/Walks.lua's header as written: { format, wg: {cont: id}, inputs, parts: {k: digest}, max_yd }."""
    text = text if text is not None else OUT.read_text(encoding="utf-8")
    head = text.split("walks = [[", 1)[0]
    wg = {int(c): v for c, v in re.findall(r"\[(\d+)\] = \"([0-9a-f]+)\"", head.split("inputs", 1)[0])}
    m = re.search(r'inputs = "([0-9a-f]+)"', head)
    f = re.search(r"format = (\d+)", head)
    mx = re.search(r"max = ([\d.]+)", head)

    def kv(name):
        m2 = re.search(name + r' = "([^"]*)"', head)
        return dict(v.split(":", 1) for v in m2.group(1).split(",") if ":" in v) if m2 else {}

    return {"format": int(f.group(1)) if f else None, "wg": wg, "inputs": m.group(1) if m else None,
            "parts": kv("parts"), "max_yd": float(mx.group(1)) if mx else MAX_YD}


def parse(text: str) -> dict:
    """Data/Walks.lua's walks back: { cont: { "nodes": [key], "lines": { (i, j, side): line } } } (i, j from 0)."""
    out = {}
    for cont, nodes, walks in re.findall(r"\[(\d+)\] = \{ nodes = \"([^\"]*)\",\s*walks = \[\[\n(.*?)\]\]", text, re.S):
        lines = {}
        for row in walks.splitlines():
            m = re.match(r"^(\d+)>(\d+)\|(.*)$", row)
            if not m:
                continue
            i, j = int(m.group(1)) - 1, int(m.group(2)) - 1
            for cell in m.group(3).split("\t"):
                s, line = cell.split("|", 1)
                for side in (("A", "H") if s == "B" else (s,)):
                    lines[(i, j, side)] = line
        out[int(cont)] = {"nodes": nodes.split(",") if nodes else [], "lines": lines}
    return out


REFRESH_CMD = "agps walk-bake --refresh --write"


def load_manifest() -> dict | None:
    try:
        return json.loads(MANIFEST.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


def write_manifest(inputs: str, sources: dict | None = None) -> Path:
    MANIFEST.parent.mkdir(parents=True, exist_ok=True)
    body = {"format": FORMAT, "inputs": inputs, "cell": CELL, "sources": sources if sources is not None else regions()}
    MANIFEST.write_text(json.dumps(body, sort_keys=True, separators=(",", ":")) + "\n", encoding="utf-8", newline="\n")
    return MANIFEST


def _near_walk(a, b, length: float, pts: list) -> bool:
    """Whether any of `pts` (x, y, pad) could be on a walk from a to b of at most `length` yards: within pad + NEAR_YD
    of the ellipse of those foci. The walk's route lies inside it, and a new one no longer than it does too."""
    for x, y, pad in pts:
        if math.hypot(x - a[0], y - a[1]) + math.hypot(x - b[0], y - b[1]) <= length + 2 * (NEAR_YD + pad):
            return True
    return False


def _walk_length(line: str, a, b) -> float:
    straight = math.hypot(a[0] - b[0], a[1] - b[1])
    return float(line.split("|", 1)[0]) if line != "x" else straight * 2 + 500


def stale(text: str | None = None) -> dict:
    """What the data as it is makes stale in Data/Walks.lua, from the files alone (no Lua, no history): { "full": {cont:
    why} (all of a continent's walks), "walks": [(cont, i, j, side)] (the baked walks a regional change reaches),
    "changed": {cont: [(x, y, pad)]}, "parts": [the header's parts that differ] }. Nothing in either: fresh."""
    text = text if text is not None else OUT.read_text(encoding="utf-8")
    hd = baked_header(text)
    old = parse(text)
    full, why = {}, []
    now_ids = world_grid_ids()
    for cont in CONTS:
        if hd["wg"].get(cont) != now_ids.get(cont):
            full[cont] = "the world grid was baked again (`agps world-grid bake --write` bakes the walks too)"
    man = load_manifest()
    now = input_parts()
    why = sorted(k for k in now if hd["parts"].get(k) != now[k])
    if hd["format"] != FORMAT:
        reason = "the bake's format changed"
    elif not man or man.get("inputs") != hd["inputs"] or man.get("cell") != CELL:
        reason = (f"{MANIFEST.name} isn't the one Data/Walks.lua was written with (a merge took one of the two: take both "
                  "from the same side)")
    elif hd["parts"].get("other") != now["other"]:
        reason = "the places, zones, towns or other routing data changed (" + ", ".join(OTHER_FILES) + ")"
    else:
        reason = None
    if reason:
        for cont in CONTS:
            full.setdefault(cont, reason)
    changed = {} if reason else changed_points(man["sources"], regions())
    walks = []
    for cont, w in old.items():
        if cont in full or not changed.get(cont):
            continue
        nodes = [tuple(float(v) for v in k.split(":")) for k in w["nodes"]]
        for (i, j, side), line in sorted(w["lines"].items()):
            a, b = nodes[i], nodes[j]
            if _near_walk(a, b, _walk_length(line, a, b), changed[cont]):
                walks.append((cont, i, j, side))
    return {"full": full, "walks": walks, "changed": changed, "parts": why}


def stale_message(st: dict) -> str | None:
    """What the freshness test says for stale(): None when the bake is fresh."""
    if st["full"]:
        whys = sorted(set(st["full"].values()))
        return (f"Data/Walks.lua is stale on continent(s) {', '.join(map(str, sorted(st['full'])))}: {'; '.join(whys)}. "
                f"Run `{REFRESH_CMD} --workers N` (all of those walks again: heavy, about 3 s a walk on a core; "
                "a many-core PC), and commit Data/Walks.lua and app/azerothgps/data/walk_inputs.json together")
    if st["walks"]:
        some = ", ".join(f"{c}:{i + 1}>{j + 1}{s}" for c, i, j, s in st["walks"][:5])
        what = f"{', '.join(st['parts'])}; " if st["parts"] else ""
        return (f"{len(st['walks'])} baked walks pass near data changed since the bake ({what}{some}...): run `{REFRESH_CMD}` (only those walks; `agps watch-roads` and `agps world-grid bake "
                "--write` do it themselves) and commit Data/Walks.lua and app/azerothgps/data/walk_inputs.json together")
    return None


def refresh(log=print, dry: bool = False, workers: int = 1, low: bool = False) -> tuple[dict, int]:
    """Data/Walks.lua made fresh again with the fewest walks searched: stale()'s, any walk whose places changed (all
    of that continent's) or that isn't baked yet. (the bake, walks searched); the bake always carries the header and
    MANIFEST of the data as it is now (written with write(), even with no walk searched). `low`: the walks baked in
    their own processes at below-normal priority (a PC someone plays on: the road import's, cli._walks_after_import)."""
    text = OUT.read_text(encoding="utf-8")
    hd = baked_header(text)
    st = stale(text)
    old = parse(text)
    lua, ns = _start()
    full = set(st["full"])
    redo = set(st["walks"])
    # (the places by their keys: one added or gone, a data volunteer's portal, way in or flight master, moves the
    # others' indexes but not their walks; only the walks to and from a new place are baked)
    keys = {cont: [p["key"] for p in places(lua, ns, cont)] for cont in CONTS}
    was = {cont: {k: i for i, k in enumerate(old[cont]["nodes"])} for cont in old}
    keep, todo = {}, []
    for w in walk_list(lua, ns, CONTS, hd["max_yd"]):
        cont, i, j, side = w
        oi, oj = was.get(cont, {}).get(keys[cont][i]), was.get(cont, {}).get(keys[cont][j])
        line = old[cont]["lines"].get((oi, oj, side)) if oi is not None and oj is not None else None
        if cont in full or line is None or (cont, oi, oj, side) in redo:
            todo.append(w)
        else:
            keep[f"{cont}:{i}:{j}:{side}"] = line
    log(f"{len(todo)} walks to bake again, {len(keep)} kept"
        + (f" (all of continent(s) {', '.join(map(str, sorted(full)))})" if full else ""))
    if dry:
        return {}, len(todo)
    if todo and (low or (workers > 1 and len(todo) > workers * 4)):
        lines = _bake_parallel(todo, max(1, min(workers, len(todo))), log, low=low)
    else:
        lines = bake(only=todo, log=log, started=(lua, ns))["lines"] if todo else {}
    lines.update(keep)
    res = {"places": {str(c): places(lua, ns, c) for c in CONTS}, "lines": lines, "max_yd": hd["max_yd"],
           "header": header(lua, ns)}
    return res, len(todo)


def _low_priority(low: bool) -> dict:
    """subprocess.Popen's arguments for a process at below-normal priority (none when not `low`)."""
    import subprocess
    import sys

    if not low:
        return {}
    if sys.platform == "win32":
        return {"creationflags": subprocess.BELOW_NORMAL_PRIORITY_CLASS}
    import os as _os

    return {"preexec_fn": lambda: _os.nice(10)}


def _bake_parallel(todo: list, workers: int, log, low: bool = False) -> dict:
    """`todo` baked by `workers` processes (`agps walk-bake --only FILE --shard i/n --out part`): their lines. `low`: at
    below-normal priority (Windows' BELOW_NORMAL_PRIORITY_CLASS; elsewhere nice 10), so a game on the same PC keeps
    the CPU it asks for."""
    import subprocess
    import sys
    import tempfile

    with tempfile.TemporaryDirectory(prefix="walkbake-") as tmp:
        only = Path(tmp) / "only.json"
        only.write_text(json.dumps(todo), encoding="utf-8")
        procs = []
        for i in range(workers):
            out = Path(tmp) / f"part{i}.json"
            cmd = [sys.executable, "-m", "azerothgps", "walk-bake", "--only", str(only), "--shard", f"{i}/{workers}",
                   "--out", str(out)]
            procs.append((subprocess.Popen(cmd, stdout=subprocess.DEVNULL if i else None, **_low_priority(low)), out))
        log(f"{len(todo)} walks in {workers} processes" + (" (below-normal priority)" if low else ""))
        lines = {}
        for p, out in procs:
            if p.wait() != 0:
                raise RuntimeError(f"a walk-bake process failed ({p.args})")
            lines.update(json.loads(out.read_text(encoding="utf-8"))["lines"])
        return lines


def run_cli(args) -> int:
    workers = getattr(args, "workers", 1) or 1
    if args.merge:
        res = merge([json.loads(Path(p).read_text(encoding="utf-8")) for p in args.merge])
        print(f"merged {len(res['lines'])} walks from {len(args.merge)} shards")
    elif args.refresh:
        res, n = refresh(dry=not args.write, workers=workers)
        if not args.write:
            print(f"{n} walks would be baked again (--write to do it)")
            return 0
    else:
        i, n = (int(v) for v in (args.shard or "0/1").split("/"))
        conts = tuple(int(c) for c in args.conts.split(",")) if args.conts else CONTS
        only = [tuple(w) for w in json.loads(Path(args.only).read_text(encoding="utf-8"))] if args.only else None
        res = bake((i, n), conts=conts, max_yd=args.max_yd, limit=args.limit, only=only)
        if args.out:
            Path(args.out).write_text(json.dumps(res), encoding="utf-8")
            print(f"{len(res['lines'])} walks -> {args.out}")
    if args.write:
        out = write(res)
        print(f"wrote {out} ({out.stat().st_size} bytes, {len(res['lines'])} walks) and {MANIFEST.name}")
    return 0
