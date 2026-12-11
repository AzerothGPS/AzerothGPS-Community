"""Cave walls sweep (`agps cave-wall-sweep`, item 271, 1.4.11): routes into, out of and inside every cave and mine in
Data/Caves.lua, through the whole addon as in the game (gameharness, world and city routing on), each checked for a
piece through the cave's rock. Kooki3z 2026-12-10, Splithoof Hold: "need to make sure we can't route through walls in
caves this is a common issue".

Each cave: up to SPOTS spots on its floor (its grid's open cells, a floor of the world grid's under the ground there,
spread out: each the farthest from those picked), and a start outside, OUT_YD past its way in nearest the cave's
middle. Trips:
  * in      from the start outside to each spot (the stop's height its floor's)
  * out     from each spot (the player indoors, no height: the game gives none) to the start
  * across  from each spot to the next (the player indoors)
  * edge    from EDGES spots at its floor's edge, EDGE_OUT_YD past an open cell by its rock (the player against the
            wall, the game's spot a little off the grid's: Splithoof Hold's), to the start

A trip fails with:
  * wall    a piece of the route RUN_YD or more through rock at the cave's depth: CAVE_DOOR_Z or more under the ground,
            over a cell of a cave's grid that is closed (2), or DEEP_YD under the ground off every cave's open cells
            (its rectangle's rock, 1, or past it) between two points of which one is inside the cave; and so SLACK_YD
            round it (along a passage's side, its edge cells, isn't through the rock)
  * start   an `out`, `across` or `edge` trip whose walk starts over the cave's floors at the spot (more than START_Z
            over the highest they may be: CAVE_UNDER_YD under the ground, or the cave's own `under` where lower): up on
            the land over the cave, or the land outside its wall (Splithoof Hold's)
  * error   a failure in the addon's Lua
Not failures, counted: `noway` (no route), `noz` (pieces with no heights, not checked).

Writes data/debug/cave-wall-sweep/report.json and report.md. The fast test (test_cave_walls_271.py) runs a few caves'
trips; the whole sweep is heavy: run it with `--jobs` on a machine with cores to spare.
"""

from __future__ import annotations

import json
import math
import time
from pathlib import Path

SPOTS = 6  # spots on each cave's floor
OUT_YD = 120.0  # the start outside: this far past the way in
RUN_YD = 3.0  # a piece this long through rock fails (the grid's 2 yd cells: a corner clipped is a yard or two)
STEP_YD = 0.5
SLACK_YD = 1.5  # a spot this near open floor isn't in the rock (the passage's edge cells; a line along its side)  # the pieces are looked at every this many yards
DEEP_YD = 12.0  # off the caves' grids: this far under the ground is rock (the ground's 16.7 yd samples run 8 yd off)
START_Z = 1.0
CAVE_UNDER_YD = 8.0  # (WorldGrid's: a floor this far under the ground over a cave is in it)
NEAR_YD = 6.0  # (an edge spot's cave: its grid within this)
EDGES = 3  # spots at each cave's floor's edge ...
EDGE_OUT_YD = 3.0  # ... this far past an open cell by rock
LEVEL = 60

# Lua: the caves of continent `cont`, each { key, name, ways, spots = { { x, y, z }, ... }, start = { x, y } }.
PICK = r"""
function(cont, nspots, outYd, nedges, edgeYd)
  local WG, P, G = AGPS_NS.WorldGrid, AGPS_NS.Passability, AGPS_NS.GPS
  local TILE = 1600 / 3
  local out = {}
  for _, cv in ipairs(AGPS_NS.Caves[cont] or {}) do
    local key, ways = cv[2], cv[5]
    local o = AGPS_NS.Terrain and AGPS_NS.Terrain[key]
    local e = { key = key, name = cv[1], ways = ways, spots = {} }
    if o and ways and #ways >= 2 then
      -- (its open cells with a floor under the ground: candidates, every other cell)
      local cands = {}
      local k = TILE / o.cell
      for row = 1, o.h, 2 do
        for col = 1, o.w, 2 do
          local x = (32 - o.ty0 - (row - 0.5) / k) * TILE
          local y = (32 - o.tx0 - (col - 0.5) / k) * TILE
          local v = P.OverlayRaw(cont, x, y)
          if (v == 0 or v == 3) and WG.CaveAt(cont, x, y) == key then
            local g = WG.GroundZ(cont, x, y)
            local z = g and G.CaveFloorZ(cont, x, y, g)
            if z and WG.InCave(cont, x, y, z) == key then cands[#cands + 1] = { x, y, z } end
          end
        end
      end
      -- (spread out: the first the farthest from the cave's ways in, each next the farthest from those picked)
      local dmin = {}
      for i, c in ipairs(cands) do
        local d = math.huge
        for w = 1, #ways - 1, 2 do d = math.min(d, (c[1] - ways[w]) ^ 2 + (c[2] - ways[w + 1]) ^ 2) end
        dmin[i] = d
      end
      for _ = 1, nspots do
        local bi, bd
        for i = 1, #cands do
          if dmin[i] > 1 and (not bd or dmin[i] > bd) then bi, bd = i, dmin[i] end
        end
        if not bi then break end
        local p = cands[bi]
        e.spots[#e.spots + 1] = p
        for i, c in ipairs(cands) do dmin[i] = math.min(dmin[i], (c[1] - p[1]) ^ 2 + (c[2] - p[2]) ^ 2) end
      end
      -- (spots at its floor's edge, EDGE_OUT_YD past an open cell by rock or the grid's end, on that cell's floor: the
      -- player against the cave's wall, the game's spot a little off the grid's (Splithoof Hold's))
      local ecands = {}
      local DIRS = { { 1, 0 }, { -1, 0 }, { 0, 1 }, { 0, -1 } }
      for _, c in ipairs(cands) do
        for _, d in ipairs(DIRS) do
          local qx, qy = c[1] + d[1] * o.cell * 2, c[2] + d[2] * o.cell * 2
          local v = P.OverlayRaw(cont, qx, qy)
          if not (v == 0 or v == 3) then
            ecands[#ecands + 1] = { c[1] + d[1] * edgeYd, c[2] + d[2] * edgeYd, c[3] }
            break
          end
        end
      end
      e.edges = {}
      local emin = {}
      for i = 1, #ecands do emin[i] = math.huge end
      for _ = 1, nedges do
        local bi, bd
        for i = 1, #ecands do
          if emin[i] > 1 and (not bd or emin[i] > bd) then bi, bd = i, emin[i] end
        end
        if not bi then break end
        local p = ecands[bi]
        e.edges[#e.edges + 1] = p
        for i, c in ipairs(ecands) do emin[i] = math.min(emin[i], (c[1] - p[1]) ^ 2 + (c[2] - p[2]) ^ 2) end
      end
      -- (the start: past the way in nearest the cave's middle, away from it)
      local mx, my = cv[3], cv[4]
      local wx, wy, wd
      for w = 1, #ways - 1, 2 do
        local d = (ways[w] - mx) ^ 2 + (ways[w + 1] - my) ^ 2
        if not wd or d < wd then wx, wy, wd = ways[w], ways[w + 1], d end
      end
      local dx, dy = wx - mx, wy - my
      local L = math.sqrt(dx * dx + dy * dy)
      if L < 1 then dx, dy, L = 1, 0, 1 end
      e.start = { wx + dx / L * outYd, wy + dy / L * outYd }
    end
    out[#out + 1] = e
  end
  return out
end
"""

# Lua: the highest a floor of the cave at or by (x, y) is at (the sweep's own, not the addon's: the same before a fix)
TOP = r"""
function(cont, x, y, underYd, nearYd)
  local WG = AGPS_NS.WorldGrid
  local key = WG.CaveAt(cont, x, y)
  for r = 3, nearYd, 3 do
    for k = 0, 7 do
      if key then break end
      key = WG.CaveAt(cont, x + r * math.cos(k * math.pi / 4), y + r * math.sin(k * math.pi / 4))
    end
  end
  local g = WG.GroundZ(cont, x, y)
  if not (key and g) then return nil end
  local top = g - underYd
  local o = AGPS_NS.Terrain[key]
  if o and o.under and o.under < top then top = o.under end
  return top
end
"""

# Lua: route r's pieces through rock (see the module's doc): { worst = yards, hits = { { x, y, yd, z, src }, ... },
# noz = pieces with no heights }, and the first walk's first height.
CHECK = r"""
function(r, runYd, step, deepYd, slack)
  local WG, P = AGPS_NS.WorldGrid, AGPS_NS.Passability
  local door = WG.CAVE_DOOR_Z
  local res = { worst = 0, hits = {}, noz = 0 }
  local function RockAt(cont, x, y, z, inCave)
    local g = WG.GroundZ(cont, x, y)
    if not g or z > g - door then return false end
    local v, o = P.OverlayRaw(cont, x, y)
    if o and o.cave then
      if v == 0 or v == 3 then return false end
      if o.under and z > o.under + door then return false end -- (up top, over a cave with floors over floors)
      if v == 2 then return true end
    end
    if not (inCave and z <= g - deepYd) then return false end
    -- (off the caves' grids, only where the world grid has no floor at that height: steep land's own surfaces lie
    -- 10-15 yd under the ground's coarse samples, Splithoof Hold's mesa top)
    local c = WG.Cont(cont)
    for _, f in ipairs(c and WG.SurfacesAt(c, x, y) or {}) do
      if math.abs(f.z - z) <= 4 then return false end
    end
    return true
  end
  -- (in a cave: WG.InCave's, under the cave's `under` too where it has floors over floors: the land up top lies 20 yd
  -- under the ground's samples on Splithoof Hold's mesa)
  local function InCave(cont, x, y, z)
    local key = WG.InCave(cont, x, y, z, door)
    local o = key and AGPS_NS.Terrain[key]
    if o and o.under and z > o.under + door then return nil end
    return key
  end
  -- (and SLACK_YD round it: a line along a passage's side, a yard into its edge cells, isn't through the rock)
  local OFF = { { 1, 0 }, { -1, 0 }, { 0, 1 }, { 0, -1 }, { 0.7, 0.7 }, { 0.7, -0.7 }, { -0.7, 0.7 }, { -0.7, -0.7 } }
  local function Rock(cont, x, y, z, inCave)
    if not RockAt(cont, x, y, z, inCave) then return false end
    for _, o in ipairs(OFF) do
      if not RockAt(cont, x + o[1] * slack, y + o[2] * slack, z, inCave) then return false end
    end
    return true
  end
  for pi = 1, #(r.parts or {}) do
    local p = r.parts[pi]
    local cont = p.cont
    if p.leg and p.pts and #p.pts >= 4 and (cont == 0 or cont == 1) then
      local pts, fz = p.pts, p.fz or p.zs
      local src = AGPS_SOURCE and AGPS_SOURCE[p.pts] or "?"
      if pi == 1 or not res.firstZ then
        local z1 = fz and fz[1]
        if res.firstZ == nil and type(z1) == "number" then res.firstZ = z1 end
      end
      local n = #pts / 2
      for i = 1, n - 1 do
        local x0, y0, x1, y1 = pts[2 * i - 1], pts[2 * i], pts[2 * i + 1], pts[2 * i + 2]
        local z0, z1 = fz and fz[i], fz and fz[i + 1]
        local kind = p.kinds and p.kinds[i]
        if type(z0) ~= "number" or type(z1) ~= "number" then
          res.noz = res.noz + 1
        elseif kind ~= 4 and kind ~= 5 and kind ~= 6 and kind ~= 8 then -- (not a drop, a lift, a jump)
          local L = math.sqrt((x1 - x0) ^ 2 + (y1 - y0) ^ 2)
          local inCave = InCave(cont, x0, y0, z0) or InCave(cont, x1, y1, z1)
          if inCave or WG.CaveAt(cont, x0, y0) or WG.CaveAt(cont, x1, y1) then
            local ns_ = math.max(1, math.ceil(L / step))
            local run, rx, ry, rz = 0, nil, nil, nil
            for s = 0, ns_ do
              local t = s / ns_
              local x, y, z = x0 + (x1 - x0) * t, y0 + (y1 - y0) * t, z0 + (z1 - z0) * t
              if Rock(cont, x, y, z, inCave) then
                if run == 0 then rx, ry, rz = x, y, z end
                run = run + L / ns_
                if run > res.worst then res.worst = run end
              else
                if run >= runYd then res.hits[#res.hits + 1] = { rx, ry, run, rz, src, i } end
                run = 0
              end
            end
            if run >= runYd then res.hits[#res.hits + 1] = { rx, ry, run, rz, src, i } end
          end
        end
      end
    end
  end
  return res
end
"""


def _game():
    from .gameharness import start

    lua, ns = start()
    ns.Nav.FUN = False
    st = ns.settings.gps
    st.cityGrid, st.worldGrid = True, True
    st.fastestOrder = False
    st.useFlights = False
    ns.WorldGrid.Set(True)
    ns.CityGrid.Set(True)
    ns.Nav.FlightsChanged()
    lua.execute(f"AGPS_LEVEL = {LEVEL}; UnitFactionGroup = function() return 'Horde' end")
    ns.CharDB().faction = "Horde"
    lua.execute("AGPS_T = AGPS_T or 0; AGPS_INDOORS = false; IsIndoors = function() return AGPS_INDOORS end")
    lua.execute("""
      AGPS_SOURCE = setmetatable({}, { __mode = "k" })
      local R = AGPS_NS.Router
      local route = R.Route
      R.Route = function(...)
        local r = route(...)
        if type(r) == "table" and r.pts then
          AGPS_SOURCE[r.pts] = r.worldGrid and (r.cave and "cave" or "wg") or r.cityGrid and "cg" or "own"
        end
        return r
      end
    """)
    return lua, ns


def caves(lua, ns, only: str | None = None, spots: int = SPOTS) -> list[dict]:
    pick = lua.eval(PICK)
    out = []
    for cont in (0, 1):
        t = pick(cont, spots, OUT_YD, EDGES, EDGE_OUT_YD)
        for i in range(1, len(t) + 1):
            e = t[i]
            name = e.name or ""
            if only and only.lower() not in name.lower() and only != e.key:
                continue
            sp = [(float(e.spots[k][1]), float(e.spots[k][2]), float(e.spots[k][3])) for k in range(1, len(e.spots) + 1)]
            ed = [(float(e.edges[k][1]), float(e.edges[k][2]), float(e.edges[k][3]))
                  for k in range(1, len(e.edges) + 1)] if e.edges else []
            out.append({"cont": cont, "key": e.key, "name": name, "spots": sp, "edges": ed,
                        "start": (float(e.start[1]), float(e.start[2])) if e.start else None})
    return out


def trips_for(cv: dict) -> list[dict]:
    out = []
    if not cv["start"] or not cv["spots"]:
        return out
    sp = cv["spots"]
    for i, s in enumerate(sp):
        out.append({"kind": "in", "from": (*cv["start"], None), "to": s, "indoors": False})
        out.append({"kind": "out", "from": (s[0], s[1], s[2]), "to": (*cv["start"], None), "indoors": True})
        if len(sp) > 1:
            out.append({"kind": "across", "from": s, "to": sp[(i + 1) % len(sp)], "indoors": True})
    for s in cv.get("edges", []):
        out.append({"kind": "edge", "from": s, "to": (*cv["start"], None), "indoors": True})
    return out


def route_one(lua, ns, cv: dict, trip: dict) -> dict:
    N = ns.Nav
    cont = cv["cont"]
    fx, fy, fz = trip["from"]
    tx, ty, tz = trip["to"]
    # (the game's clock on: the floor followed before is stale, a new player's spot)
    lua.execute(f"AGPS_T = (AGPS_T or 0) + 600; AGPS_INDOORS = {'true' if trip['indoors'] else 'false'}")
    N.Clear()
    lua.execute(f"AGPS_POS = {{ {fx}, {fy}, {cont} }}")
    zpart = f", z = {tz}" if tz is not None else ""
    N.SetStops(lua.eval(f"{{ {{ x = {tx}, y = {ty}, cont = {cont}{zpart}, name = 'stop' }} }}"), False, "red")
    N.Invalidate(True, True)
    row = {"cave": cv["key"], "name": cv["name"], "cont": cont, "kind": trip["kind"],
           "from": [round(fx, 1), round(fy, 1), None if fz is None else round(fz, 1)],
           "to": [round(tx, 1), round(ty, 1), None if tz is None else round(tz, 1)]}
    t0 = time.perf_counter()
    try:
        r = N.Route(fx, fy, cont)
        route_one.last = r  # (the route itself, for the tests)
        row["secs"] = round(time.perf_counter() - t0, 2)
        if not r or r.noWay:
            row["noway"] = True
            row["issues"] = []
            return row
        row["yd"] = round(float(r.totalYards or 0))
        res = lua.eval(CHECK)(r, RUN_YD, STEP_YD, DEEP_YD, SLACK_YD)
        issues = []
        for k in range(1, len(res.hits) + 1):
            h = res.hits[k]
            issues.append({"kind": "wall", "at": [round(float(h[1]), 1), round(float(h[2]), 1)],
                           "yd": round(float(h[3]), 1), "z": round(float(h[4]), 1), "src": str(h[5])})
        row["worst"] = round(float(res.worst), 1)
        row["noz"] = int(res.noz)
        if trip["kind"] in ("out", "across", "edge") and fz is not None:
            z1 = res.firstZ
            top = lua.eval(TOP)(cont, fx, fy, CAVE_UNDER_YD, NEAR_YD)
            # (no height at all: no walk, the stop where the player stands, or a route of the Router's own)
            if z1 is not None and top is not None and float(z1) > float(top) + START_Z:
                issues.append({"kind": "start", "z": round(float(z1), 1), "floor": round(fz, 1),
                               "top": None if top is None else round(float(top), 1)})
        row["issues"] = issues
    except Exception as e:  # (a failure in the addon's Lua: a finding too)
        row["issues"] = [{"kind": "error", "error": str(e)[:300]}]
    return row


def _run_shard(args):
    i, n, only, limit, spots = args
    lua, ns = _game()
    out = []
    cvs = caves(lua, ns, only, spots)
    if limit:
        cvs = cvs[:limit]
    for k, cv in enumerate(cvs):
        if k % n != i:
            continue
        for trip in trips_for(cv):
            out.append(route_one(lua, ns, cv, trip))
    return out


def sweep(jobs: int = 1, only: str | None = None, limit: int | None = None, spots: int = SPOTS) -> dict:
    t0 = time.time()
    if jobs > 1:
        import multiprocessing as mp

        with mp.get_context("spawn").Pool(jobs) as pool:
            rows = [r for part in pool.map(_run_shard, [(i, jobs, only, limit, spots) for i in range(jobs)]) for r in part]
    else:
        rows = _run_shard((0, 1, only, limit, spots))
    return summarize(rows, time.time() - t0)


FAIL_KINDS = ("wall", "start", "error")


def summarize(rows: list[dict], secs: float = 0.0) -> dict:
    counts = {k: 0 for k in FAIL_KINDS}
    by_kind = {}
    failed = []
    for r in rows:
        ks = {i["kind"] for i in r.get("issues", [])}
        for k in ks:
            counts[k] = counts.get(k, 0) + 1
        if ks:
            failed.append(r)
        b = by_kind.setdefault(r["kind"], {"trips": 0, "failed": 0, "noway": 0})
        b["trips"] += 1
        b["failed"] += 1 if ks else 0
        b["noway"] += 1 if r.get("noway") else 0
    caves_all = {r["cave"] for r in rows}
    caves_bad = {r["cave"] for r in failed}
    return {"trips": len(rows), "caves": len(caves_all), "failed_trips": len(failed), "failed_caves": len(caves_bad),
            "noway": sum(1 for r in rows if r.get("noway")), "counts": counts, "by_kind": by_kind,
            "noz": sum(r.get("noz", 0) for r in rows), "secs": round(secs), "rows": rows}


def write_report(result: dict, out_dir: Path) -> Path:
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / "report.json").write_text(json.dumps(result, indent=1), encoding="utf-8")
    lines = ["# Cave walls sweep", "",
             f"{result['trips']} trips in {result['caves']} caves, {result['secs']} s.",
             f"Failed: {result['failed_trips']} trips, {result['failed_caves']} caves. No way: {result['noway']} trips.",
             "", "| Failure | Trips |", "|---|---|"]
    lines += [f"| {k} | {v} |" for k, v in result["counts"].items()]
    lines += ["", "| Trip | Trips | Failed | No way |", "|---|---|---|---|"]
    lines += [f"| {k} | {v['trips']} | {v['failed']} | {v['noway']} |" for k, v in sorted(result["by_kind"].items())]
    lines += ["", "## Failed trips", ""]
    bad = sorted((r for r in result["rows"] if r.get("issues")),
                 key=lambda r: -max([i.get("yd", 0) for i in r["issues"]] + [0]))
    for r in bad[:150]:
        what = "; ".join(f"{i['kind']} " + json.dumps({k: v for k, v in i.items() if k != 'kind'}) for i in r["issues"][:3])
        lines.append(f"- {r['name']} {r['cave']} ({r['cont']}) {r['kind']} {r['from']} -> {r['to']}: {what}")
    p = out_dir / "report.md"
    p.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return p
