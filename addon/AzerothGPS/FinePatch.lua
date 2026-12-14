-- Fine walk-grid patches where the world grid's 8.33 yd cells miss the way (1.4.3, item 146): a cave's mouth on a ledge
-- the coarse grid has as an island, a floor over a floor, a stair, a path up a slope narrower than a cell.
--
-- The patches (the load-on-demand folder AzerothGPS_WGFP, `agps fine-patch bake`, finepatch.py): small boxes of the
-- world grid's own recipe at 2.08 yd cells over a Recast mesh of the game's terrain at its own detail and the models,
-- picked by the bake where the coarse grid doesn't serve a stop, a cave's way in or a recorded walk. Encoded as the
-- building grids (BuildingGrid.lua's BG.Decode reads them), each patch a placement of its own grid in the world's frame.
-- Each surface's flags: F_DOOR, a door (the coarse grid serves it from every side the patch is walked in from: its walk
-- takes over there); F_OK, a surface the coarse grid serves (a leg ending on it is the coarse grid's, as before).
--
-- Routing (WorldGrid.lua's WG.FineWalk, the open world's legs and a cave's walk to its mouth): a leg whose stop (or
-- start, with its height) is on a patch's floor the coarse grid doesn't serve walks the coarse grid to the patch's
-- door and the patch from there; both ends in one patch: the patch alone. The door is the patch's own choice, as a
-- building's (BG.DoorWalk). Anything the patch can't do: the coarse grid's walk, as before.
local _, ns = ...
local FP = {}
ns.FinePatch = FP

local abs, floor = math.abs, math.floor

FP.F_DOOR, FP.F_OK = 1, 2
FP.SPOT_Z = 3 -- yards: a patch's floor this near an end's height is its floor (finepatch.SPOT_Z)

function FP.On()
  local s = ns.settings and ns.settings.gps
  if s and s.finePatches == false then return false end
  local WG = ns.WorldGrid
  return WG ~= nil and WG.On ~= nil and WG.On() and ns.CityGrid ~= nil and ns.BuildingGrid ~= nil
end

-- A continent's patches (the load-on-demand folder AzerothGPS_WGFP, loaded the first time an end is in one of their
-- boxes, Data/FinePatches.lua's: a trip that comes near none never loads it, its searches as before): { e, places,
-- grids }; nil where (x, y) is in no patch's box; false: none (the folder missing, or another bake's).
FP.FOLDER = "AzerothGPS_WGFP"
FP.store = {}
local function InBox(cont, x, y)
  local b = ns.FinePatchBoxes and ns.FinePatchBoxes[cont]
  if not b then return false end
  for i = 1, #b, 4 do
    if x >= b[i] and y >= b[i + 1] and x < b[i + 2] and y < b[i + 3] then return true end
  end
  return false
end
FP.InBox = InBox
function FP.Region(cont, x, y)
  if not InBox(cont, x, y) then return nil end
  local got = FP.store[cont]
  if got ~= nil then return got end
  local all = rawget(_G, "AzerothGPS_FinePatches")
  if not (type(all) == "table" and all[cont]) and not FP.loaded then
    FP.loaded = true -- (once a session: missing or turned off, the coarse grid's walks, as before)
    local load = (C_AddOns and C_AddOns.LoadAddOn) or LoadAddOn
    if load then pcall(load, FP.FOLDER) end
    all = rawget(_G, "AzerothGPS_FinePatches")
  end
  local e = type(all) == "table" and all[cont] or nil
  if type(e) ~= "table" or type(e.m) ~= "table" or type(e.p) ~= "string" or e.bake ~= ns.FinePatchBoxes[cont].bake then
    FP.store[cont] = false
    return false
  end
  local reg = { e = e, places = {}, grids = {} }
  for item in e.p:gmatch("[^;]+") do
    local v, px, py, pz, yaw = item:match("^(%d+),([^,]+),([^,]+),([^,]+),([^,]+)$")
    v = tonumber(v)
    local str = v and e.m[v]
    if str then
      local _hx, _hy, hw, hh = str:match("^(-?%d+),(-?%d+),(%d+),(%d+)|")
      local t = math.rad(tonumber(yaw) + 180)
      px, py = tonumber(px), tonumber(py)
      reg.places[#reg.places + 1] = { v = v, x = px, y = py, z = tonumber(pz), yaw = tonumber(yaw), c = math.cos(t),
        s = math.sin(t), bx0 = 0, by0 = 0, bx1 = tonumber(hw) * e.cell, by1 = tonumber(hh) * e.cell, cont = cont,
        i = #reg.places + 1, wx0 = px, wy0 = py, wx1 = px + tonumber(hw) * e.cell, wy1 = py + tonumber(hh) * e.cell }
    end
  end
  FP.store[cont] = reg
  return reg
end

-- A patch's grid: the city grid's `c` (CityGrid.lua reads it as a building's), in the patch's frame (its box's corner
-- the origin, its heights over the placement's z).
-- (1.4.6: made at the first look, decoding and its walls cut, 100 ms in one slice at Hammerfall on the slow client's
-- clock: in the game, in BuildingGrid's BG.Later job, `breathe` its pauses)
function FP.Grid(p, breathe)
  if p.grid then return p.grid end
  local reg = FP.store[p.cont]
  if not reg then return nil end
  local BG = ns.BuildingGrid
  if not breathe and BG.Later("fp:" .. p.cont .. ":" .. p.i, function(b) FP.Grid(p, b) end) then return nil end
  local d = reg.grids[p.v]
  if d == nil then
    local e = reg.e
    d = BG.Decode(e.m[p.v], e.cell, e.zq, e.z0, e.implied or 8, breathe) or false
    if reg.grids[p.v] == nil then reg.grids[p.v] = d end
    d = reg.grids[p.v]
  end
  if p.grid then return p.grid end -- (made by another meanwhile)
  if not d then return nil end
  local c = { name = "fp:" .. p.v, d = {}, cont = p.cont, lv = -1, cell = d.cell, x0 = d.x0, y0 = d.y0, w = d.w, h = d.h,
    zmin = d.zmin, zq = d.zq, offs = d.offs, block = d.block, n = d.n, cells = d.cells, s = d.s, base = d.base,
    flags = d.flags, links = {}, out = {}, first = {}, firstN = 0, nBaked = 0, place = p, building = true,
    patch = true }
  c.xmax, c.ymax = c.x0 + c.w * c.cell, c.y0 + c.h * c.cell
  BG.AddDrops(c, d, breathe) -- (1.4.11: its drop links, griddrops.py)
  FP.CutModelWalls(c, p, breathe)
  if p.grid then return p.grid end
  p.grid = c
  return c
end

-- (1.4.6, Kooki3z 2026-12-01 at Hammerfall: "seems we missed some walls") The model walls (Data/ModelWalls.lua,
-- Passability.lua's: palisades, fences, railings) are walls in a patch too: the bake's mesh has the thin ones as no
-- obstacle at 2 yd, and the routes in Hammerfall's patch went through its west palisade and its iron fence. Each of the
-- patch's links (one surface's point to its neighbor's) crossing a wall's outline is cut when the patch is first used,
-- and a straight line (CityGrid.lua's CG.Line, pulling the steps) never crosses one (c.modelWalls). The outlines are
-- open at gates and doors, and where the roads and recorded walks go through (modelwalls.OPEN and its passes): those
-- links stay. The links cut: FP.stats.cut.
local SURF = 7
local ALPHA = "0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz-_"
local LDX = { 1, 0, -1, 0, 1, -1, -1, 1 }
local LDY = { 0, 1, 0, -1, 1, 1, -1, -1 }
-- Whether (ax, ay)-(bx, by) crosses or touches (cx, cy)-(dx, dy) (as Passability.lua's P.CrossesModelWall).
local function Cross(ax, ay, bx, by, cx, cy, dx, dy)
  local ux, uy = bx - ax, by - ay
  local d1 = ux * (cy - ay) - uy * (cx - ax)
  local d2 = ux * (dy - ay) - uy * (dx - ax)
  if (d1 > 0 and d2 > 0) or (d1 < 0 and d2 < 0) or (d1 == 0 and d2 == 0) then return false end
  local ex, ey = dx - cx, dy - cy
  local d3 = ex * (ay - cy) - ey * (ax - cx)
  local d4 = ex * (by - cy) - ey * (bx - cx)
  return not ((d3 > 0 and d4 > 0) or (d3 < 0 and d4 < 0))
end
function FP.CutModelWalls(c, p, breathe)
  breathe = breathe or ns.BuildingGrid.NoBreathe
  local P, CG, BG = ns.Passability, ns.CityGrid, ns.BuildingGrid
  if not (P and P.ModelWallPieces and P.HasModelWalls and P.HasModelWalls(p.cont)) then return 0 end
  local pad = 2 * c.cell
  local w = P.ModelWallPieces(p.cont, p.wx0 - pad, p.wy0 - pad, p.wx1 + pad, p.wy1 + pad)
  if not w[1] then return 0 end
  c.modelWalls = true
  -- (the pieces in the patch's frame, listed by the cells within a cell of their box)
  local byCell, cell, h = {}, c.cell, c.h
  for i = 1, #w, 4 do
    breathe(i, 4 * 100)
    local ax, ay = BG.ToFrame(p, w[i], w[i + 1])
    local bx, by = BG.ToFrame(p, w[i + 2], w[i + 3])
    local i0 = math.max(0, floor((math.min(ax, bx) - c.x0) / cell) - 1)
    local i1 = math.min(c.w - 1, floor((math.max(ax, bx) - c.x0) / cell) + 1)
    local j0 = math.max(0, floor((math.min(ay, by) - c.y0) / cell) - 1)
    local j1 = math.min(h - 1, floor((math.max(ay, by) - c.y0) / cell) + 1)
    local q = { ax, ay, bx, by }
    for a = i0, i1 do
      for b = j0, j1 do
        local ci = a * h + b
        local list = byCell[ci]
        if not list then list = {}; byCell[ci] = list end
        list[#list + 1] = q
      end
    end
  end
  -- (each surface's links in those cells: the ones crossing a piece listed there cut)
  local Link, Pt, First, Count = CG.Link, CG.Pt, CG.First, CG.Count
  local new, n = {}, 0
  local seen = 0
  for ci, list in pairs(byCell) do
    seen = seen + 1
    breathe(seen, 50)
    local i, j = floor(ci / h), ci % h
    local f = First(c, ci)
    for k = 0, Count(c, ci) - 1 do
      local s = f + k
      local L, cut = {}, false
      local sx, sy = Pt(c, s, ci)
      for d = 1, 8 do
        L[d] = Link(c, s, d)
        if L[d] > 0 then
          local nci = (i + LDX[d]) * h + j + LDY[d]
          local tx, ty = Pt(c, First(c, nci) + L[d] - 1, nci)
          for _, q in ipairs(list) do
            if Cross(sx, sy, tx, ty, q[1], q[2], q[3], q[4]) then
              L[d], cut = 0, true
              n = n + 1
              break
            end
          end
        end
      end
      if cut then new[s] = L end
    end
  end
  if n == 0 then return 0 end
  -- (the surfaces' string again, the cut ones' four link characters new)
  local keys = {}
  for s in pairs(new) do keys[#keys + 1] = s end
  table.sort(keys)
  local parts, at, str = {}, 1, c.s
  for _, s in ipairs(keys) do
    local L, pos = new[s], s * SURF + 4
    parts[#parts + 1] = str:sub(at, pos - 1)
    for m = 1, 4 do
      local v = L[2 * m - 1] * 8 + L[2 * m] + 1
      parts[#parts + 1] = ALPHA:sub(v, v)
    end
    at = pos + 4
  end
  parts[#parts + 1] = str:sub(at)
  c.s = table.concat(parts)
  FP.stats.cut = (FP.stats.cut or 0) + n
  return n
end

-- The patch with a floor at (x, y) within SPOT_Z of z, the nearest (`need`: among the floors the coarse grid doesn't
-- serve only, not F_OK): the placement, its grid and the floor's surface and flags; nil where none.
function FP.At(cont, x, y, z, need)
  if not (z and FP.On()) then return nil end
  local CG, BG = ns.CityGrid, ns.BuildingGrid
  local reg = FP.Region(cont, x, y)
  if not reg then return nil end
  local best, bc, bs, bd
  for _, p in ipairs(reg.places) do
    if x >= p.wx0 and y >= p.wy0 and x < p.wx1 and y < p.wy1 then
      local c = FP.Grid(p)
      local lx, ly = BG.ToFrame(p, x, y)
      local ci = c and CG.CellAt(c, lx, ly)
      if ci then
        local f = CG.First(c, ci)
        for k = 0, CG.Count(c, ci) - 1 do
          local dz = abs(CG.Z(c, f + k) + p.z - z)
          if dz <= FP.SPOT_Z and (not bd or dz < bd)
              and not (need and floor(BG.Flags(c, f + k) / FP.F_OK) % 2 == 1) then
            best, bc, bs, bd = p, c, f + k, dz
          end
        end
      end
    end
  end
  if not best then return nil end
  return best, bc, bs, BG.Flags(bc, bs)
end

-- Whether placement p's grid has a floor at (x, y) within SPOT_Z of z.
function FP.FloorIn(p, x, y, z)
  local CG, BG = ns.CityGrid, ns.BuildingGrid
  if not (x >= p.wx0 and y >= p.wy0 and x < p.wx1 and y < p.wy1) then return false end
  local c = FP.Grid(p)
  local lx, ly = BG.ToFrame(p, x, y)
  local ci = c and CG.CellAt(c, lx, ly)
  if not ci then return false end
  local f = CG.First(c, ci)
  for k = 0, CG.Count(c, ci) - 1 do
    if abs(CG.Z(c, f + k) + p.z - z) <= FP.SPOT_Z then return true end
  end
  return false
end

-- The patch an end at (x, y, z) needs: a patch's floor there the coarse grid doesn't serve (not F_OK). Patches
-- overlap; one whose bake judged the spot the coarse grid's own (from its box's sides) doesn't overrule one whose
-- bake was told otherwise (a stop the coverage sweep lists, Auctioneer O'reely's in Booty Bay). p, c or nil.
function FP.Need(cont, x, y, z)
  local p, c = FP.At(cont, x, y, z, true)
  if not p then return nil end
  return p, c
end

-- Every patch whose floor at (x, y) within SPOT_Z of z the coarse grid doesn't serve, the nearest in height first:
-- { { p, c }, ... } (a stop's patch that has no way to it from its doors: the next one over it tried, FP.Walk).
function FP.Needs(cont, x, y, z)
  local out = {}
  if not (z and FP.On()) then return out end
  local CG, BG = ns.CityGrid, ns.BuildingGrid
  local reg = FP.Region(cont, x, y)
  if not reg then return out end
  for _, p in ipairs(reg.places) do
    if x >= p.wx0 and y >= p.wy0 and x < p.wx1 and y < p.wy1 then
      local c = FP.Grid(p)
      local lx, ly = BG.ToFrame(p, x, y)
      local ci = c and CG.CellAt(c, lx, ly)
      if ci then
        local f, bd = CG.First(c, ci), nil
        for k = 0, CG.Count(c, ci) - 1 do
          local dz = abs(CG.Z(c, f + k) + p.z - z)
          if dz <= FP.SPOT_Z and floor(BG.Flags(c, f + k) / FP.F_OK) % 2 == 0 and (not bd or dz < bd) then bd = dz end
        end
        if bd then out[#out + 1] = { p, c, bd } end
      end
    end
  end
  table.sort(out, function(a, b) return a[3] < b[3] end)
  return out
end

---------------------------------------------------------------------------------------------------- walled towns
-- (1.4.4, Kooki3z 2026-11-28 in Dalaran: "tries to go over walls"; finepatch.WALLED) A walled town on a platform over
-- the ground is one patch over the whole town, and its fence (Data/FinePatches.lua's ns.FinePatchFences, the coarse
-- cells over ground only the world grid walks: under the platform) keeps the world grid out: its walks never step into
-- the fence from outside (WorldGrid.lua's search, by FP.FenceFor), so a walk past the town goes round it, and a leg
-- ending in it is the patch's (every floor in the fence is the patch's: no F_OK, no door), in by the town's gates.
FP.WALL_CELL = 533.3333333 / 64 -- (the world grid's cell: finepatch.COARSE_PER to a map tile)
FP.FENCE_NEAR_YD = 300 -- yards round a leg's straight line (and half its length) a fence counts for its search
FP.FENCE_SNAP_CELLS = 3 -- fine cells round an end with no patch floor of its own its floor is looked for in
FP.fences = {}
-- A continent's fences: { set = { [gx * 65536 + gy] = id }, boxes = { { id, x0, y0, x1, y1 } }, ground = { [id] =
-- true } } or false (`ground`: a town on the ground whose buildings are fenced, finepatch.WALLED_ROOFED: Brill's).
function FP.Fences(cont)
  local got = FP.fences[cont]
  if got ~= nil then return got end
  local list = ns.FinePatchFences and ns.FinePatchFences[cont]
  if type(list) ~= "table" or not list[1] then
    FP.fences[cont] = false
    return false
  end
  local K = FP.WALL_CELL
  local set, boxes, ground = {}, {}, {}
  for _, f in ipairs(list) do
    local gx0, gy0, w, h, body = tostring(f.cells or ""):match("^(-?%d+),(-?%d+),(%d+),(%d+)|(.*)$")
    if gx0 then
      gx0, gy0, w, h = tonumber(gx0), tonumber(gy0), tonumber(w), tonumber(h)
      local i = 0
      for row in (body .. ";"):gmatch("([^;]*);") do
        for a, b in row:gmatch("(%d+)%-(%d+)") do
          for q = tonumber(a), tonumber(b) do set[(gx0 + i) * 65536 + gy0 + q] = f.id end
        end
        i = i + 1
      end
      boxes[#boxes + 1] = { f.id, gx0 * K, gy0 * K, (gx0 + w) * K, (gy0 + h) * K, name = f.name }
      if f.ground then ground[f.id] = true end
    end
  end
  got = boxes[1] and { set = set, boxes = boxes, ground = ground } or false
  FP.fences[cont] = got
  return got
end

-- The walled town's patch id whose fence holds (x, y), or nil.
function FP.FenceAt(cont, x, y)
  if not FP.On() then return nil end
  local F = FP.Fences(cont)
  if not F then return nil end
  local K = FP.WALL_CELL
  return F.set[floor(x / K) * 65536 + floor(y / K)]
end

-- Whether (x, y) is in the fence of a town on the ground (its fence's `ground`: Brill's buildings, item 205).
function FP.GroundFenceAt(cont, x, y)
  local fid = FP.FenceAt(cont, x, y)
  local F = fid and FP.Fences(cont)
  return F and F.ground and F.ground[fid] and true or false
end

-- The fence set the world grid's search keeps out of on a leg from (sx, sy) to (tx, ty) (WorldGrid.lua's WG.Costs:
-- `x.fence`), or nil: none near the leg, or an end in one (that leg is the patch's, FP.Walk; when the patch can't, the
-- world grid's own walk as before).
function FP.FenceFor(cont, sx, sy, tx, ty)
  if not (cont and sx and tx and FP.On()) then return nil end
  local F = FP.Fences(cont)
  if not F then return nil end
  local set = F.set
  local fs, ft = FP.FenceAt(cont, sx, sy), FP.FenceAt(cont, tx, ty)
  if fs or ft then
    -- (an end in a building of a town on the ground, Brill's (item 205): the leg to its door keeps out of the town's
    -- other buildings, its own building's cells open; else the leg is the patch's, no fence)
    if (fs and not F.ground[fs]) or (ft and not F.ground[ft]) then return nil end
    set = FP.FenceWithout(cont, F, fs and { sx, sy }, ft and { tx, ty })
  end
  local pad = FP.FENCE_NEAR_YD + 0.5 * math.sqrt((tx - sx) ^ 2 + (ty - sy) ^ 2)
  local x0, x1 = math.min(sx, tx) - pad, math.max(sx, tx) + pad
  local y0, y1 = math.min(sy, ty) - pad, math.max(sy, ty) + pad
  for _, b in ipairs(F.boxes) do
    if b[2] <= x1 and b[4] >= x0 and b[3] <= y1 and b[5] >= y0 then return set end
  end
  return nil
end

-- The continent's fence set without the buildings (fence cells joined side to side or corner to corner) holding the
-- spots `a` and `b` ({ x, y } or nil), kept for the next leg to the same building.
FP.fenceWithout = {}
function FP.FenceWithout(cont, F, a, b)
  local K = FP.WALL_CELL
  local seeds, keys = {}, {}
  for _, p in ipairs({ a or false, b or false }) do
    if p then
      local gx, gy = floor(p[1] / K), floor(p[2] / K)
      seeds[#seeds + 1] = { gx, gy }
      keys[#keys + 1] = gx .. "," .. gy
    end
  end
  table.sort(keys)
  local key = cont .. ":" .. table.concat(keys, ";")
  local got = FP.fenceWithout[key]
  if got then return got end
  local out = {}
  for k, v in pairs(F.set) do out[k] = v end
  local front = {}
  for _, c in ipairs(seeds) do
    local k = c[1] * 65536 + c[2]
    if out[k] then out[k] = nil; front[#front + 1] = c end
  end
  while front[1] do
    local c = table.remove(front)
    for dx = -1, 1 do
      for dy = -1, 1 do
        local gx, gy = c[1] + dx, c[2] + dy
        local q = gx * 65536 + gy
        if out[q] then out[q] = nil; front[#front + 1] = { gx, gy } end
      end
    end
  end
  FP.fenceWithout[key] = out
  return out
end

-- Whether the straight line from (ax, ay) to (bx, by) passes a fence cell of `set` (sampled every 2 yd).
function FP.LineFenced(set, ax, ay, bx, by)
  if not set then return false end
  local K = FP.WALL_CELL
  local n = math.max(1, math.ceil(math.sqrt((bx - ax) ^ 2 + (by - ay) ^ 2) / 2))
  for q = 0, n do
    local px, py = ax + (bx - ax) * q / n, ay + (by - ay) * q / n
    if set[floor(px / K) * 65536 + floor(py / K)] then return true end
  end
  return false
end

-- An end in a walled town's fence: the patch's floor there nearest z within SPOT_Z; with no height (or the ground's,
-- Router.GroundZ: a map label's, Dalaran's shops 55 yd over it), the town's: the lowest floor there over the ground
-- (FENCE_UNDER_Z or more over the lowest, that one is the ground under the platform), from the end's fine cell or the
-- nearest with floors within FENCE_SNAP_CELLS (a label over a wall). The height, or nil (not in a fence, no patch floor).
-- A town on the ground (its fence's `ground`, Brill's buildings: item 205) has no platform: the ground's height is its
-- ground floor's (Brill's First Aid trainer, downstairs in the inn at the ground's height, was put upstairs), and with
-- no height its lowest floor.
FP.FENCE_UNDER_Z = 8 -- (finepatch.UNDER_Z)
-- Whether the world grid has water (its F_SWIM surface, bit 1) within SPOT_Z of z at (x, y).
function FP.SwimAt(cont, x, y, z)
  local WG = ns.WorldGrid
  local wc = WG and WG.Cont and WG.Cont(cont)
  if not (wc and WG.SurfacesAt) then return false end
  for _, f in ipairs(WG.SurfacesAt(wc, x, y, z) or {}) do
    if f.f and f.f % 2 == 1 and abs(f.z - z) <= FP.SPOT_Z then return true end
  end
  return false
end
-- Whether fence `fid`'s own patch (in region `reg`) has a floor within SPOT_Z of z in (x, y)'s cell.
function FP.FloorNear(fid, reg, x, y, z)
  local CG, BG = ns.CityGrid, ns.BuildingGrid
  for _, p in ipairs(reg.places) do
    if (p.v == nil or p.v == fid) and x >= p.wx0 and y >= p.wy0 and x < p.wx1 and y < p.wy1 then
      local c = FP.Grid(p)
      local ci = c and CG.CellAt(c, BG.ToFrame(p, x, y))
      if ci then
        local f = CG.First(c, ci)
        for k = 0, CG.Count(c, ci) - 1 do
          if abs(CG.Z(c, f + k) + p.z - z) <= FP.SPOT_Z then return true end
        end
      end
    end
  end
  return false
end
FP.GROUND_SAME_Z = 2 -- yards: a height this near the ground's (Router.GroundZ) is taken for none
function FP.FenceZ(cont, x, y, z)
  local fid = FP.FenceAt(cont, x, y)
  if not fid then return nil end
  local reg = FP.Region(cont, x, y)
  if not reg then return nil end
  local CG, BG = ns.CityGrid, ns.BuildingGrid
  local Rt = ns.Router
  local F = FP.Fences(cont)
  local onGround = F and F.ground and F.ground[fid]
  if z and not onGround and Rt and Rt.GroundZ then
    local gz = Rt.GroundZ(cont, x, y)
    if gz and abs(gz - z) <= FP.GROUND_SAME_Z then z = nil end
  end
  -- (an end swimming there, no patch floor near its height: the world grid's water, not snapped to a floor over it.
  -- Booty Bay's docks and houses stand over its bay; a swim in the bay was put on the docks over it and walked round)
  if z and FP.SwimAt(cont, x, y, z) and not FP.FloorNear(fid, reg, x, y, z) then return nil end
  -- (the fence's own patch only: a smaller 1.4.3 patch over the same spot has other floors, Booty Bay's inn's roof's)
  for _, p in ipairs(reg.places) do
    if (p.v == nil or p.v == fid) and x >= p.wx0 and y >= p.wy0 and x < p.wx1 and y < p.wy1 then
      local c = FP.Grid(p)
      if c then
        local lx, ly = BG.ToFrame(p, x, y)
        for ring = 0, FP.FENCE_SNAP_CELLS do
          local zs, near, nd = {}, nil, nil
          for di = -ring, ring do
            for dj = -ring, ring do
              if math.max(abs(di), abs(dj)) == ring then
                local ci = CG.CellAt(c, lx + di * c.cell, ly + dj * c.cell)
                if ci then
                  local f = CG.First(c, ci)
                  for k = 0, CG.Count(c, ci) - 1 do
                    local sz = CG.Z(c, f + k) + p.z
                    zs[#zs + 1] = sz
                    if z and abs(sz - z) <= FP.SPOT_Z and (not nd or abs(sz - z) < nd) then near, nd = sz, abs(sz - z) end
                  end
                end
              end
            end
          end
          if near then return near end
          if zs[1] then
            table.sort(zs)
            if onGround then return zs[1] end
            for i = 2, #zs do
              if zs[i] - zs[1] >= FP.FENCE_UNDER_Z then return zs[i] end
            end
            return zs[1]
          end
        end
      end
    end
  end
  return nil
end

FP.stats = { legs = 0, inside = 0, doors = 0, noWay = 0 }

-- The leg through a patch (WorldGrid.lua's WG.FineWalk): a route, "pending", or false (not a patch's leg, or the
-- patch has no way: the coarse grid's walk as before).
function FP.Walk(wc, cont, sx, sy, sz, tx, ty, tz, opts)
  if not FP.On() then return false end
  -- (an end in a walled town's fence: on the patch's floor there, FP.FenceZ; a shop's map label in Dalaran has the
  -- ground's height, 55 yd under its street)
  tz = FP.FenceZ(cont, tx, ty, tz) or tz
  if FP.FenceAt(cont, sx, sy) then sz = FP.FenceZ(cont, sx, sy, sz) or sz end
  local pt, ct = FP.Need(cont, tx, ty, tz)
  local ps, cs = nil, nil
  if sz then ps, cs = FP.Need(cont, sx, sy, sz) end
  if not (pt or ps) then return false end
  local CG, WG, BG = ns.CityGrid, ns.WorldGrid, ns.BuildingGrid
  -- (a start in the stop's patch, on a floor of it: the patch's walk alone, its height the start's or, with none, the
  -- coarse grid's floor there the patch has. Woodpaw Den's recorded walk from its mouth's ledge went down to the
  -- valley's door and back up; a step off the way up to Blackrock Spire's door went round by a door 40 yd back)
  if pt and sx >= pt.wx0 and sy >= pt.wy0 and sx < pt.wx1 and sy < pt.wy1 then
    local zs = {}
    if sz then zs[1] = sz else
      for _, f in ipairs(WG.SurfacesAt(wc, sx, sy) or {}) do if f.f % 2 == 0 then zs[#zs + 1] = f.z end end
    end
    for _, z0 in ipairs(zs) do
      if FP.FloorIn(pt, sx, sy, z0) then
        local fsx, fsy = BG.ToFrame(pt, sx, sy)
        local ftx, fty = BG.ToFrame(pt, tx, ty)
        local r = CG.Walk(ct, fsx, fsy, z0 - pt.z, ftx, fty, tz - pt.z, opts and opts.maxDrop or nil)
        if r == "pending" then return "pending" end
        if r then
          FP.stats.legs, FP.stats.inside = FP.stats.legs + 1, FP.stats.inside + 1
          local out = BG.InWorld(pt, r)
          out.finePatch, out.buildingGrid = true, nil
          return out
        end
        break
      end
    end
  end
  FP.stats.legs = FP.stats.legs + 1
  local head, fromX, fromY, fromZ = nil, sx, sy, sz
  if ps then
    local fsx, fsy = BG.ToFrame(ps, sx, sy)
    local w = BG.DoorWalk(cs, fsx, fsy, sz - ps.z, true, tx, ty)
    if w == "pending" then return "pending" end
    if w then
      head = BG.InWorld(ps, w.route)
      fromX, fromY = BG.ToWorld(ps, w.door.x, w.door.y)
      fromZ = w.door.z + ps.z
    end
  end
  local tail, toX, toY, toZ = nil, tx, ty, tz
  if pt then
    for _, q in ipairs(FP.Needs(cont, tx, ty, tz)) do
      local qp, qc = q[1], q[2]
      local ftx, fty = BG.ToFrame(qp, tx, ty)
      local w = BG.DoorWalk(qc, ftx, fty, tz - qp.z, false, fromX, fromY)
      if w == "pending" then return "pending" end
      if w then
        tail = BG.InWorld(qp, w.route)
        toX, toY = BG.ToWorld(qp, w.door.x, w.door.y)
        toZ = w.door.z + qp.z
        break
      end
    end
  end
  if not (head or tail) then
    FP.stats.noWay = FP.stats.noWay + 1
    return false
  end
  local o2 = {}
  for k, v in pairs(opts or {}) do o2[k] = v end
  o2.indoors = nil
  local mid = WG.Walk(wc, fromX, fromY, fromZ, toX, toY, toZ, o2)
  if mid == "pending" or mid == nil then return "pending" end
  if not mid then
    FP.stats.noWay = FP.stats.noWay + 1
    return false
  end
  local r = mid
  if head then r = CG.Concat(head, r, false) end
  if tail then r = CG.Concat(r, tail, false) end
  r.worldGrid, r.finePatch, r.buildingGrid = true, true, nil
  FP.stats.doors = FP.stats.doors + 1
  return r
end

function FP.Reset()
  -- (the regions read stay: their data's loaded once; the decoded grids too)
end
