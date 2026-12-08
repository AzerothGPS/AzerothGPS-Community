-- The center map's outlines (1.4.3, Kooki3z: the see-through map in the middle of the screen, GPSFrame's G.center, draws
-- the edges of the ground the player can walk on as thin light lines, as on his video: Ironforge's halls and streets).
--
-- Traced from our own routing grids, the one under the player: a cave's grid in a cave (Data/Caves.lua, 2 yd), a
-- capital's city grid (Data/CityGrid.lua, 2-3 yd), a building's grid indoors (BuildingGrid.lua, 2 yd), a fine patch
-- (FinePatch.lua, 2 yd) where one is loaded, else the open world's grid (WorldGrid.lua, 8.33 yd; only its tiles already
-- decoded: nothing is loaded for it). The walkable cells: those whose surfaces the grid walks to from the player's own
-- (its links, CM.Flood), within the map's radius, on the player's floor (a band round its height, CM.Z_BAND; outdoors
-- the links alone, so a hill's slope is one floor), water swum across but never marked (its shores are edges). Their
-- edges are traced with marching squares through the cells' middles (CM.March), joined into lines (CM.Chain), rounded
-- once (Chaikin's corner cutting, CM.Smooth: the world grid's 8.33 yd cells came out as steps) and thinned
-- (Douglas-Peucker, CM.Simplify) under CM.MAX_LINES; past that the shortest go.
--
-- Traced in the background (a job a frame, CM.SLICE_MS, pumped by the center map's own frame while it shows), again only
-- once the player has moved CM.RETRACE_YD, changed floor (CM.RETRACE_Z) or grid, or the zoom changed; the lines from
-- the last trace stay meanwhile. Each redraw only places their ends (the turn and the scale): pooled Line objects on the
-- center map's own layer, under the route and the icons.
local _, ns = ...
local CM = {}
ns.CenterMap = CM

local floor, ceil, sqrt, abs, max, min = math.floor, math.ceil, math.sqrt, math.abs, math.max, math.min

CM.COLOR = { 1, 0.9, 0.66, 0.85 } -- (the outlines' color token: a light, faint gold, as the video's)
CM.THICKNESS = 1.5
CM.MAX_LINES = 400 -- (Line objects at most: a few hundred; a few more for the pieces at the soft edge)
CM.EDGE_PIECE_PX, CM.EDGE_PIECES = 24, 4 -- (a line reaching the soft edge: cut into pieces this long at most, each at its fade)
CM.RETRACE_YD = 6 -- (moved this far from where the outlines were traced: traced again)
CM.RETRACE_Z = 3 -- (the floor's height changed this much: again)
-- (a trace under way is let finish unless the player has gone this far from where it started: started again on every
-- RETRACE_YD, a slow client's trace never finished at a ride's pace)
CM.RESTART_YD = 40
CM.SOURCE_EVERY = 0.5 -- (seconds: the grid under the player looked at again this often, moving)
CM.SLICE_MS = 2 -- (the tracing's share of a frame)
CM.CHECK_EVERY = 32 -- (cells or squares between looks at the clock; a cave's cells: a quarter of it)
CM.SIMPLIFY = 0.45 -- (Douglas-Peucker's tolerance, in cells)
CM.SIMPLIFY_MORE, CM.SIMPLIFY_TRIES = 1.6, 4 -- (over MAX_LINES: the tolerance this much more, this many times)
CM.MIN_LEN = 2.5 -- (cells: a line shorter than this, a speck, left out)
-- the floor's band round the player's height, by grid (a building's floors are 4-5 yd apart; a city's streets climb)
CM.Z_BAND = { city = 14, building = 3.5, patch = 5, world = math.huge }
local DX = { 1, 0, -1, 0, 1, -1, -1, 1 }
local DY = { 0, 1, 0, -1, 1, 1, -1, -1 }

CM.stats = { traces = 0, lines = 0, cells = 0, kind = nil }

local function Clock() return debugprofilestop and debugprofilestop() or 0 end
local function Geo_TILE() return (ns.Geo and ns.Geo.TILE) or 1600 / 3 end

---------------------------------------------------------------------------------------------------- the grid there
-- The grid under the player at (x, y) on `level` (`cont` its continent): { kind, ... } or nil. `z` the floor's height
-- when known, `indoors` the game's IsIndoors.
function CM.Source(cont, level, x, y, z, indoors)
  local WG, CG, BG, FP = ns.WorldGrid, ns.CityGrid, ns.BuildingGrid, ns.FinePatch
  if WG and WG.CaveAt and level == cont then
    local key = WG.CaveAt(cont, x, y)
    if key and (indoors or (z and WG.InCave and WG.InCave(cont, x, y, z))) then
      local g = ns.Terrain and ns.Terrain[key]
      if g and g.cell then return { kind = "cave", g = g, id = key, cell = g.cell, cont = cont } end
    end
  end
  -- (a capital's grid only once it's read: the floor tracker reads it as the player comes in; read here, its links'
  -- parsing was a 60 ms frame on a slow client)
  local c = CM.CityAt(level, x, y)
  if c then return { kind = "city", c = c, id = c.name, cell = c.cell } end
  if indoors and BG and BG.Under then
    local p, bc = BG.Under(cont, x, y, nil, true)
    if p and bc then return { kind = "building", c = bc, p = p, id = bc.name, cell = bc.cell } end
  end
  -- (a fine patch: only once its folder is loaded, by a route's walk; never loaded here)
  if z and FP and FP.store and type(FP.store[cont]) == "table" and FP.At then
    local p, fc = FP.At(cont, x, y, z)
    if p and fc then return { kind = "patch", c = fc, p = p, id = fc.name, cell = fc.cell } end
  end
  local wc = WG and WG.Cont and level == cont and WG.Cont(cont)
  if wc then return { kind = "world", wc = wc, id = "world" .. cont, cell = wc.cell } end
  return nil
end

-- The capital's grid read already (CityGrid.lua's CG.City) with a floor at (x, y) on `level` (or a cell beside), else nil. Never read here:
-- the floor tracker reads it as the player comes in (its links' parsing was a 60 ms frame on a slow client).
function CM.CityAt(level, x, y)
  local CG, data = ns.CityGrid, ns.CityGridData
  if not (CG and CG.cities and data) then return nil end
  for name, d in pairs(data) do
    if (d.level or d.cont) == level and x >= d.x0 and y >= d.y0 and x < d.x0 + d.w * d.cell and y < d.y0 + d.h * d.cell then
      local c = CG.cities[name]
      if c and c.d == d then -- (a floor in its cell or one beside it: a cell's edge between two has none)
        for dx = -1, 1 do
          for dy = -1, 1 do
            local ci = CG.CellAt(c, x + dx * c.cell, y + dy * c.cell)
            if ci and CG.Count(c, ci) > 0 then return c end
          end
        end
      end
    end
  end
  return nil
end

---------------------------------------------------------------------------------------------------- the walkable cells
-- A source's lattice: its cells (i, j) and their middles in the world. `fr`: the frame of a building or a patch.
local function Lattice(src, x, y)
  local kind = src.kind
  if kind == "world" then
    return x / src.cell - 0.5, y / src.cell - 0.5
  elseif kind == "cave" then
    local g, k = src.g, Geo_TILE() / src.g.cell
    -- (rows run south from its north-west corner, columns east: Passability's ToCell, its middles CellCentre)
    return ((32 - g.ty0) - x / Geo_TILE()) * k + 0.5, ((32 - g.tx0) - y / Geo_TILE()) * k + 0.5
  end
  local c = src.c
  local lx, ly = x, y
  if src.p then lx, ly = ns.BuildingGrid.ToFrame(src.p, x, y) end
  return (lx - c.x0) / c.cell - 0.5, (ly - c.y0) / c.cell - 0.5
end
-- A lattice point (fractional cell coordinates, the middles at whole numbers) in the world.
local function ToWorld(src, u, v)
  local kind = src.kind
  if kind == "world" then
    return (u + 0.5) * src.cell, (v + 0.5) * src.cell
  elseif kind == "cave" then
    local g, k = src.g, Geo_TILE() / src.g.cell
    return (32 - g.ty0 - (u - 0.5) / k) * Geo_TILE(), (32 - g.tx0 - (v - 0.5) / k) * Geo_TILE()
  end
  local c = src.c
  local lx, ly = c.x0 + (u + 0.5) * c.cell, c.y0 + (v + 0.5) * c.cell
  if src.p then return ns.BuildingGrid.ToWorld(src.p, lx, ly) end
  return lx, ly
end
CM.Lattice, CM.ToWorld = Lattice, ToWorld

-- The walkable cells round (x, y) within `r` yards: { [key] = true } by Key(i, j), the lattice's box (i0, j0: the cell
-- under the player, rc its reach in cells), and Known(i, j) (false: off the grid's data, never an edge there).
-- `Breathe()` is called every CHECK_EVERY cells (a job's pause).
function CM.Flood(src, x, y, z, r, Breathe)
  local fu, fv = Lattice(src, x, y)
  local i0, j0 = floor(fu + 0.5), floor(fv + 0.5)
  local rc = ceil(r / src.cell) + 1
  local W = 2 * rc + 3
  local function Key(i, j) return (i - i0 + rc + 1) * W + (j - j0 + rc + 1) end
  local r2 = (r / src.cell) ^ 2
  local function Near(i, j) return (i - fu) ^ 2 + (j - fv) ^ 2 <= r2 end
  local inn, n = {}, 0
  local out = { inn = inn, Key = Key, i0 = i0, j0 = j0, rc = rc, fu = fu, fv = fv, r2 = r2, Near = Near }
  local kind = src.kind
  if kind == "cave" then
    -- (a cave's grid: no floors or links, a value a cell: 0 open, 3 its floor under walkable ground; Passability's)
    local P, g = ns.Passability, src.g
    local k = 0
    for i = i0 - rc, i0 + rc do
      for j = j0 - rc, j0 + rc do
        if Near(i, j) then
          local wx, wy = ToWorld(src, i, j)
          local v, o = P.OverlayRaw(src.cont, wx, wy, true)
          if (v == 0 or v == 3) and o == g then
            inn[Key(i, j)] = true
            n = n + 1
          end
          k = k + 1
          if k % 8 == 0 and Breathe then Breathe() end
        end
      end
    end
    out.n = n
    out.Known = function(i, j) return i >= 1 and j >= 1 and i <= g.h and j <= g.w end
    return out
  end
  local band = CM.Z_BAND[kind] or math.huge
  local qa, qb, qc, head, tail = {}, {}, {}, 1, 0 -- (the queue: surface, i, j)
  local seen = {}
  if kind == "world" then
    local WG, wc = ns.WorldGrid, src.wc
    local Count, First, Z, Link, Flags, CellKey = WG.Count, WG.First, WG.Z, WG.Link, WG.Flags, WG.CellKey
    local SHIFT = WG.SHIFT
    local function Cell(i, j) -- (its tile, decoded already, and cell; nil: not decoded; false: none)
      local key, ci = CellKey(wc, i, j)
      if not key then return false end
      local t = wc.tiles[key]
      if t then return t, ci, key end
      if wc.none[key] then return false end
      return nil
    end
    -- the start: the player's cell's surface nearest the floor, else the ground a player reaches (F_REACH), dry first
    local t, ci, key = Cell(i0, j0)
    if not t then
      out.n = 0
      out.Known = function() return false end
      return out
    end
    local best, bd
    local f0 = First(t, ci)
    for kk = 0, Count(t, ci) - 1 do
      local s = f0 + kk
      local fl = Flags(t, s)
      local d
      if z then d = abs(Z(wc, t, s) - z) else d = (fl % 2 == 1 and 1000 or 0) + (floor(fl / 4) % 2 == 1 and 0 or 100) end
      if fl % 2 == 1 then d = d + 50 end -- (the water's own surface last)
      if not bd or d < bd then best, bd = s, d end
    end
    if not best then
      out.n = 0
      out.Known = function(i, j) return Cell(i, j) ~= nil end
      return out
    end
    tail = 1
    qa[1], qb[1], qc[1] = best, i0, j0
    seen[key * SHIFT + best] = true
    local tiles = {} -- (each cell's tile and ci, looked up once)
    while head <= tail do
      local s, i, j = qa[head], qb[head], qc[head]
      head = head + 1
      local ti, cii = Cell(i, j)
      if ti then
        if Flags(ti, s) % 2 == 0 then -- (dry ground: marked; the water's swum across, never marked)
          local kk = Key(i, j)
          if not inn[kk] then
            inn[kk] = true
            n = n + 1
          end
        end
        for d = 1, 8 do
          local lk = Link(ti, s, d)
          if lk > 0 then
            local ni, nj = i + DX[d], j + DY[d]
            if Near(ni, nj) then
              local nt, nci, nkey = Cell(ni, nj)
              if nt then
                local s2 = First(nt, nci) + lk - 1
                local id = nkey * SHIFT + s2
                if not seen[id] then
                  seen[id] = true
                  tail = tail + 1
                  qa[tail], qb[tail], qc[tail] = s2, ni, nj
                end
              end
            end
          end
        end
      end
      if head % CM.CHECK_EVERY == 0 and Breathe then Breathe() end
    end
    out.n = n
    out.Known = function(i, j) return Cell(i, j) ~= nil end
    return out
  end
  -- the city grid's layout (a capital's, a building's, a patch's: CityGrid.lua's own reads)
  local CG = ns.CityGrid
  local c = src.c
  local Count, First, Z, Link = CG.Count, CG.First, CG.Z, CG.Link
  local zoff = src.p and src.p.z or 0
  local w, h = c.w, c.h
  local function In(i, j) return i >= 0 and j >= 0 and i < w and j < h end
  local best, bd, bz
  local function Look(i, j)
    if not In(i, j) then return end
    local ci = i * h + j
    local f0 = First(c, ci)
    for kk = 0, Count(c, ci) - 1 do
      local sz = Z(c, f0 + kk) + zoff
      local d = z and abs(sz - z) or -sz -- (no height: the top floor)
      d = d + ((i - fu) ^ 2 + (j - fv) ^ 2) * 0.01
      if not bd or d < bd then best, bd, bz = f0 + kk, d, sz end
    end
  end
  Look(i0, j0)
  for rr = 1, 3 do -- (none in its cell: the nearest few round it)
    if best then break end
    for di = -rr, rr do
      for dj = -rr, rr do
        if max(abs(di), abs(dj)) == rr then Look(i0 + di, j0 + dj) end
      end
    end
  end
  -- (a building's or a patch's grid ends at its walls: off it is no floor; a city's ends where the land's grid goes on)
  local closed = kind ~= "city"
  out.Known = function(i, j) return closed or In(i, j) end
  if not best then
    out.n = 0
    return out
  end
  local zref = z or bz
  out.z = bz
  -- (the start's cell: the one its surface is in)
  tail = 1
  local sc = best
  do -- (its cell: searched back from the surface's index)
    local found
    for i = i0 - 3, i0 + 3 do
      for j = j0 - 3, j0 + 3 do
        if not found and In(i, j) then
          local ci = i * h + j
          local f0 = First(c, ci)
          if sc >= f0 and sc < f0 + Count(c, ci) then found = { i, j } end
        end
      end
    end
    if not found then
      out.n = 0
      return out
    end
    qa[1], qb[1], qc[1] = sc, found[1], found[2]
  end
  seen[sc] = true
  while head <= tail do
    local s, i, j = qa[head], qb[head], qc[head]
    head = head + 1
    local kk = Key(i, j)
    if not inn[kk] then
      inn[kk] = true
      n = n + 1
    end
    for d = 1, 8 do
      local lk = Link(c, s, d)
      if lk > 0 then
        local ni, nj = i + DX[d], j + DY[d]
        if Near(ni, nj) and In(ni, nj) then
          local s2 = First(c, ni * h + nj) + lk - 1
          if not seen[s2] then
            seen[s2] = true
            if abs(Z(c, s2) + zoff - zref) <= band then
              tail = tail + 1
              qa[tail], qb[tail], qc[tail] = s2, ni, nj
            end
          end
        end
      end
    end
    if head % CM.CHECK_EVERY == 0 and Breathe then Breathe() end
  end
  out.n = n
  return out
end

---------------------------------------------------------------------------------------------------- the edges
-- Marching squares over the cells' middles: each square of four whose corners are all within the radius and known, its
-- edge through the middles of its sides between a walkable corner and one that isn't. Segments as point keys (twice the
-- lattice: whole numbers) in `segs` (a, b, a, b, ...).
-- (corners: 1 (i, j), 2 (i+1, j), 4 (i+1, j+1), 8 (i, j+1); sides: 1 bottom, 2 right, 3 top, 4 left)
local CASES = {
  [1] = { 4, 1 }, [2] = { 1, 2 }, [3] = { 4, 2 }, [4] = { 2, 3 }, [5] = { 4, 1, 2, 3 }, [6] = { 1, 3 }, [7] = { 4, 3 },
  [8] = { 3, 4 }, [9] = { 1, 3 }, [10] = { 1, 2, 3, 4 }, [11] = { 2, 3 }, [12] = { 2, 4 }, [13] = { 1, 2 },
  [14] = { 4, 1 },
}
local SIDE_U = { 1, 2, 1, 0 } -- (a side's middle, from the square's corner (i, j), in half cells)
local SIDE_V = { 0, 1, 2, 1 }
CM.PK = 4096 -- (a point's key: (2u + PK) * 2 * PK + 2v + PK)
function CM.March(fl, Breathe)
  local inn, Key, Known, Near = fl.inn, fl.Key, fl.Known, fl.Near
  local i0, j0, rc = fl.i0, fl.j0, fl.rc
  local PK = CM.PK
  local segs = {}
  local k = 0
  local function Val(i, j)
    if not Near(i, j) then return nil end
    if inn[Key(i, j)] then return 1 end
    if not Known(i, j) then return nil end
    return 0
  end
  for i = i0 - rc, i0 + rc - 1 do
    local below = {}
    for j = j0 - rc, j0 + rc do below[j] = Val(i, j) end
    local above = {}
    for j = j0 - rc, j0 + rc do above[j] = Val(i + 1, j) end
    for j = j0 - rc, j0 + rc - 1 do
      local a, b, c, d = below[j], above[j], above[j + 1], below[j + 1]
      if a and b and c and d then
        local case = a + 2 * b + 4 * c + 8 * d
        local sides = CASES[case]
        if sides then
          for q = 1, #sides, 2 do
            local s1, s2 = sides[q], sides[q + 1]
            segs[#segs + 1] = (2 * i + SIDE_U[s1] + PK) * 2 * PK + 2 * j + SIDE_V[s1] + PK
            segs[#segs + 1] = (2 * i + SIDE_U[s2] + PK) * 2 * PK + 2 * j + SIDE_V[s2] + PK
          end
        end
      end
      k = k + 1
      if k % CM.CHECK_EVERY == 0 and Breathe then Breathe() end
    end
  end
  return segs
end
local function KeyUV(key)
  local PK = CM.PK
  local a = floor(key / (2 * PK))
  return (a - PK) / 2, (key - a * 2 * PK - PK) / 2
end
CM.KeyUV = KeyUV

-- The segments joined end to end into lines: { { u1, v1, u2, v2, ... closed = true/nil }, ... } (lattice units).
function CM.Chain(segs, Breathe)
  local at = {} -- (a point's key: the segments ending there)
  local nseg = #segs / 2
  for q = 1, nseg do
    for e = 0, 1 do
      local p = segs[2 * q - 1 + e]
      local l = at[p]
      if not l then
        l = {}
        at[p] = l
      end
      l[#l + 1] = q
    end
    if q % CM.CHECK_EVERY == 0 and Breathe then Breathe() end
  end
  local used, lines = {}, {}
  local function Other(q, p)
    local a, b = segs[2 * q - 1], segs[2 * q]
    if a == p then return b end
    return a
  end
  local function Next(p)
    for _, q in ipairs(at[p]) do
      if not used[q] then return q end
    end
    return nil
  end
  for q0 = 1, nseg do
    if not used[q0] then
      used[q0] = true
      -- (out from one end as far as it goes, then from the other)
      local fwd = { segs[2 * q0 - 1], segs[2 * q0] }
      local p = fwd[2]
      local q = Next(p)
      while q do
        used[q] = true
        p = Other(q, p)
        fwd[#fwd + 1] = p
        q = Next(p)
        if #fwd % CM.CHECK_EVERY == 0 and Breathe then Breathe() end
      end
      local back = {}
      p = fwd[1]
      q = Next(p)
      while q do
        used[q] = true
        p = Other(q, p)
        back[#back + 1] = p
        q = Next(p)
        if #back % CM.CHECK_EVERY == 0 and Breathe then Breathe() end
      end
      local line = {}
      for x = #back, 1, -1 do
        local u, v = KeyUV(back[x])
        line[#line + 1], line[#line + 2] = u, v
      end
      for x = 1, #fwd do
        local u, v = KeyUV(fwd[x])
        line[#line + 1], line[#line + 2] = u, v
      end
      local n = #line
      if n >= 6 and line[1] == line[n - 1] and line[2] == line[n] then line.closed = true end
      lines[#lines + 1] = line
      if Breathe then Breathe() end
    end
  end
  return lines
end

-- One round of Chaikin's corner cutting (a quarter in from each end of every piece); a closed line stays closed, an
-- open one keeps its ends.
function CM.Smooth(line, Breathe)
  local n = #line / 2
  if n < 3 then return line end
  local out = { closed = line.closed }
  local function Add(x, y) out[#out + 1], out[#out + 2] = x, y end
  if not line.closed then Add(line[1], line[2]) end
  for k = 1, n - 1 do
    local ax, ay, bx, by = line[2 * k - 1], line[2 * k], line[2 * k + 1], line[2 * k + 2]
    if line.closed or k > 1 then Add(ax * 0.75 + bx * 0.25, ay * 0.75 + by * 0.25) end
    if line.closed or k < n - 1 then Add(ax * 0.25 + bx * 0.75, ay * 0.25 + by * 0.75) end
    if k % 128 == 0 and Breathe then Breathe() end
  end
  if line.closed then Add(out[1], out[2]) else Add(line[2 * n - 1], line[2 * n]) end
  return out
end

-- Douglas-Peucker: the points of `line` within `eps` of the straight piece between those kept dropped (a stack, no
-- recursion).
function CM.Simplify(line, eps, Breathe)
  local n = #line / 2
  if n <= 2 then return line end
  local keep = { [1] = true, [n] = true }
  local stack = { 1, n }
  local e2 = eps * eps
  while #stack > 0 do
    local b = table.remove(stack)
    local a = table.remove(stack)
    local ax, ay, bx, by = line[2 * a - 1], line[2 * a], line[2 * b - 1], line[2 * b]
    local vx, vy = bx - ax, by - ay
    local L2 = vx * vx + vy * vy
    local worst, wi = -1, nil
    for k = a + 1, b - 1 do
      local px, py = line[2 * k - 1] - ax, line[2 * k] - ay
      local d2
      if L2 == 0 then
        d2 = px * px + py * py
      else
        local cr = px * vy - py * vx
        d2 = cr * cr / L2
      end
      if d2 > worst then worst, wi = d2, k end
      if k % 256 == 0 and Breathe then Breathe() end
    end
    if wi and worst > e2 then
      keep[wi] = true
      stack[#stack + 1], stack[#stack + 2] = a, wi
      stack[#stack + 1], stack[#stack + 2] = wi, b
    end
  end
  local out = { closed = line.closed }
  for k = 1, n do
    if keep[k] then out[#out + 1], out[#out + 2] = line[2 * k - 1], line[2 * k] end
  end
  return out
end

local function Length(line)
  if line.len then return line.len end
  local L = 0
  for k = 1, #line / 2 - 1 do
    L = L + sqrt((line[2 * k + 1] - line[2 * k - 1]) ^ 2 + (line[2 * k + 2] - line[2 * k]) ^ 2)
  end
  return L
end
local function Pieces(lines)
  local n = 0
  for _, l in ipairs(lines) do n = n + max(0, #l / 2 - 1) end
  return n
end
CM.Pieces = Pieces

-- The traced lines rounded, thinned and capped at MAX_LINES pieces: in the world's yards, { { x1, y1, x2, y2, ... } }.
function CM.Finish(src, raw, Breathe)
  local smooth = {}
  for _, l in ipairs(raw) do
    if Length(l) >= CM.MIN_LEN then smooth[#smooth + 1] = CM.Smooth(l, Breathe) end
    if Breathe then Breathe() end
  end
  local eps, lines = CM.SIMPLIFY, nil
  for _ = 1, CM.SIMPLIFY_TRIES do
    lines = {}
    for _, l in ipairs(smooth) do
      lines[#lines + 1] = CM.Simplify(l, eps, Breathe)
      if Breathe then Breathe() end
    end
    if Pieces(lines) <= CM.MAX_LINES then break end
    eps = eps * CM.SIMPLIFY_MORE
  end
  if Pieces(lines) > CM.MAX_LINES then -- (still too many: the longest kept)
    if Breathe then Breathe() end
    for _, l in ipairs(lines) do l.len = Length(l) end
    table.sort(lines, function(a, b) return a.len > b.len end)
    local kept, n = {}, 0
    for _, l in ipairs(lines) do
      local p = #l / 2 - 1
      if n + p <= CM.MAX_LINES then
        kept[#kept + 1] = l
        n = n + p
      end
    end
    lines = kept
  end
  local out = {}
  for _, l in ipairs(lines) do
    local w = {}
    for k = 1, #l / 2 do w[2 * k - 1], w[2 * k] = ToWorld(src, l[2 * k - 1], l[2 * k]) end
    out[#out + 1] = w
    if Breathe then Breathe() end
  end
  return out
end

-- The whole trace (a job's body, or at once with no Breathe): the lines in the world round (x, y), its source's kind,
-- and the cells marked.
function CM.Trace(src, x, y, z, r, Breathe)
  local fl = CM.Flood(src, x, y, z, r, Breathe)
  if CM.ArtOn() then fl.strips = CM.WalkRects(src, fl, Breathe) end -- (only for the faint art)
  local segs = CM.March(fl, Breathe)
  local raw = CM.Chain(segs, Breathe)
  return CM.Finish(src, raw, Breathe), fl
end

-- The walkable ground as world rectangles (Kooki3z: "for the faint map, I want it to really just show the walkable areas
-- drawn with the outline with the rest at about a quarter of the opacity"; then "why is it drawn in strips? edges look
-- blocky"): { x0, x1, y0, y1, ... } for GPSFrame's G.CenterWalkableQuads. On a lattice of half cells, each inside where
-- the cells' field (1 walkable, 0 not) at its middle, bilinear from the four cells round it, is at least a half: the
-- marching squares' own edge (the outlines'), its diagonals in half-cell steps the outline covers. Greedy meshing: a
-- row's runs, merged with the rows under them where they're the same, so the inside is a few big rectangles meeting
-- edge to edge. Over MAX_RECTS: the whole cells, meshed the same. Only the grids square to the world (the land's, a
-- capital's, a cave's; a building's or a patch's turn with it: nil, none dimmed).
CM.MAX_RECTS = 300 -- (pieces laid with the tiles: a slow client's frame has room for about this many)
-- (a run's key: its first and last columns from J0, as one number; no string or table a run, 1.4.5)
CM.MESH_SPAN = 65536
function CM.Mesh(on, I0, I1, J0, J1, Breathe)
  local rects = {}
  local open = {} -- (by its run's key: the row the rectangle growing down those columns started on)
  local SPAN = CM.MESH_SPAN
  local floor = floor
  for I = I0, I1 + 1 do
    local runs, run = {}, nil -- (this row's runs, by key)
    if I <= I1 then
      for J = J0, J1 + 1 do
        local v = J <= J1 and on(I, J)
        if v and not run then
          run = J
        elseif not v and run then
          runs[(run - J0) * SPAN + (J - 1 - J0)] = true
          run = nil
        end
      end
    end
    for k, i0 in pairs(open) do
      if runs[k] then
        runs[k] = nil -- (the same run: the rectangle grows)
      else -- (closed: rows i0..I-1, its columns)
        rects[#rects + 1] = { i0, I - 1, floor(k / SPAN) + J0, k % SPAN + J0 }
        open[k] = nil
      end
    end
    for k in pairs(runs) do open[k] = I end
    if Breathe then Breathe() end
  end
  table.sort(rects, function(p, q) return p[1] < q[1] or (p[1] == q[1] and p[3] < q[3]) end)
  return rects
end
function CM.WalkRects(src, fl, Breathe)
  if src.p then return nil end
  local inn, Key, Known, Near, i0, j0, rc = fl.inn, fl.Key, fl.Known, fl.Near, fl.i0, fl.j0, fl.rc
  -- half cells: (I, J) the half cell whose middle is at lattice (I / 2 - 0.25, J / 2 - 0.25). Inside where the cells'
  -- bilinear field there is at least a half: its corners' weights are 9/16, 3/16, 3/16 and 1/16 (the middle a quarter
  -- cell from the nearest), so that's where the nearest cell, (floor(I / 2), floor(J / 2)), is walkable (the three
  -- others make 7/16 at most). Looked up so, the same rectangles, a quarter of the work (1.4.5: the field worked out
  -- for every half cell was most of a trace with the faint art on)
  local fu0, fv0, r2 = fl.fu, fl.fv, fl.r2
  local W = 2 * rc + 3
  local base = (rc + 1 - i0) * W + (rc + 1 - j0) -- (Key(i, j) = i * W + j + base)
  local function Half(I, J)
    local u, v = I / 2 - 0.25, J / 2 - 0.25
    if (u - fu0) ^ 2 + (v - fv0) ^ 2 > r2 then return false end -- (fl.Near)
    return inn[floor(I / 2) * W + floor(J / 2) + base] ~= nil
  end
  local out = {}
  local rects = CM.Mesh(Half, 2 * (i0 - rc), 2 * (i0 + rc) + 1, 2 * (j0 - rc), 2 * (j0 + rc) + 1, Breathe)
  local scale = 0.5
  if #rects > CM.MAX_RECTS then -- (too many: the whole cells)
    rects = CM.Mesh(function(i, j) return Near(i, j) and inn[Key(i, j)] ~= nil end, i0 - rc, i0 + rc, j0 - rc,
      j0 + rc, Breathe)
    scale = 1
  end
  for _, r in ipairs(rects) do
    -- (its lattice box: half cells (I, J) span [I / 2 - 0.5, I / 2]; whole cells [i - 0.5, i + 0.5])
    local u0, u1, v0, v1
    if scale == 0.5 then
      u0, u1, v0, v1 = r[1] / 2 - 0.5, r[2] / 2, r[3] / 2 - 0.5, r[4] / 2
    else
      u0, u1, v0, v1 = r[1] - 0.5, r[2] + 0.5, r[3] - 0.5, r[4] + 0.5
    end
    local ax, ay = ToWorld(src, u0, v0)
    local bx, by = ToWorld(src, u1, v1)
    out[#out + 1], out[#out + 2], out[#out + 3], out[#out + 4] = min(ax, bx), max(ax, bx), min(ay, by), max(ay, by)
  end
  out.half = scale == 0.5 or nil
  out.cell = src.cell * scale
  return out
end

---------------------------------------------------------------------------------------------------- on the center map
-- The state of the center map's outlines (one center map): the lines shown and what they were traced for, the job.
CM.state = { lines = {}, pool = {}, used = 0 }

function CM.On()
  local st = ns.settings and ns.settings.gps
  return st ~= nil and (st.centerMapOutlines ~= false or st.centerMapArt ~= false)
end
function CM.ArtOn()
  local st = ns.settings and ns.settings.gps
  return st ~= nil and st.centerMapArt ~= false -- (on by default since 1.4.4)
end
-- (traced for the faint art's walkable ground too; the lines drawn only with the outlines on)
function CM.LinesOn()
  local st = ns.settings and ns.settings.gps
  return st ~= nil and st.centerMapOutlines ~= false
end

-- What the player's spot asks for: its source and the floor's height, (level, x, y) and the trace's radius.
local function Want(G, cont, level, x, y, zoom)
  local N = ns.Nav
  local z = N and N.PlayerFloorZ and N.PlayerFloorZ(level)
  local CG = ns.CityGrid
  if not z and CG and CG.PlayerFloorZ then z = CG.PlayerFloorZ(level, x, y) end
  local indoors = N and N.Indoors and N.Indoors() or false
  return z, indoors
end

-- A new trace wanted: moved, another floor or grid, another zoom, or none yet.
function CM.Stale(t, level, x, y, z, src, r, far)
  if not t then return true end
  if (t.art or false) ~= CM.ArtOn() then return true end -- (the faint art turned on or off: its strips)
  if t.level ~= level or t.r ~= r then return true end
  if (t.id or "") ~= (src and src.id or "") then return true end
  if sqrt((t.x - x) ^ 2 + (t.y - y) ^ 2) >= (far or CM.RETRACE_YD) then return true end
  if z and t.z and abs(t.z - z) >= CM.RETRACE_Z then return true end
  -- (the floor known or not: a building's or a city's floor band; out on the land the links alone, z only its start)
  if (z == nil) ~= (t.z == nil) and src and src.kind ~= "world" then return true end
  return false
end

-- Each redraw of the center map (GPSFrame's G.Update): a trace started when one's wanted, the lines placed.
function CM.Update(G, cont, level, x, y)
  local S = CM.state
  if not CM.On() or not (cont and x) then
    CM.Hide(G)
    S.job, S.want = nil, nil
    return
  end
  local v = G.markView
  local zoom = v and v.half and v.s and v.s > 0 and v.half / v.s or 120
  -- (square or a corner's shape: out to its corners)
  local r = floor(zoom * ((G.CenterRound and not G.CenterRound()) and 1.42 or 1) + 0.5)
  local now = GetTime and GetTime() or 0
  local z, indoors = Want(G, cont, level, x, y, zoom)
  local moved = not S.lookAt or sqrt((S.lookX - x) ^ 2 + (S.lookY - y) ^ 2) >= 2 or now - S.lookAt >= CM.SOURCE_EVERY
  if moved or S.src == nil then
    S.src = CM.Source(cont, level, x, y, z, indoors) or false
    S.lookAt, S.lookX, S.lookY = now, x, y
  end
  local src = S.src or nil
  if src and src.kind == "world" then CM.WantTiles(src.wc, x, y, r) end
  local stale
  if src and S.job and S.want then -- (one under way: let finish, unless gone far or another grid; then looked at again)
    stale = CM.Stale(S.want, level, x, y, z, src, r, CM.RESTART_YD)
  elseif src then
    stale = CM.Stale(S.traced, level, x, y, z, src, r)
  end
  if stale then
    CM.Start(level, x, y, z, src, r)
  elseif not src and S.traced then
    S.lines, S.traced, S.job, S.want = {}, nil, nil, nil
  end
  CM.Draw(G)
end

-- The world grid's tiles within `r` of (x, y) not decoded yet: decoded by a low background job of the Router's (as a
-- route's walk decodes them, its region's folder loaded with it, in its slices), never in the frame; once they're in,
-- the outlines are traced again with them.
function CM.WantTiles(wc, x, y, r)
  local WG, Rt = ns.WorldGrid, ns.Router
  if not (WG and Rt and Rt.Background and WG.Tile) then return end
  local keys, seen = {}, {}
  for dx = -1, 1 do
    for dy = -1, 1 do
      local key = WG.CellKey(wc, floor((x + dx * r) / wc.cell), floor((y + dy * r) / wc.cell))
      if key and not seen[key] and not wc.tiles[key] and not wc.none[key] then
        seen[key] = true
        keys[#keys + 1] = key
      end
    end
  end
  if not keys[1] then return end
  table.sort(keys)
  local id = "centermap:tiles:" .. wc.cont .. ":" .. table.concat(keys, ",")
  if CM.tilesAsked == id then return end
  CM.tilesAsked = id
  Rt.Background(id, function()
    for _, key in ipairs(keys) do WG.Tile(wc, key) end
    return true
  end, function()
    CM.tilesAsked = nil
    CM.state.traced = nil -- (traced again with them)
  end, nil, true, function() CM.tilesAsked = nil end) -- (dropped with a new trip's: asked again)
end

-- A trace as a job (pumped by CM.Pump, CM.SLICE_MS a frame).
function CM.Start(level, x, y, z, src, r)
  local S = CM.state
  local want = { level = level, x = x, y = y, z = z, id = src.id, r = r, kind = src.kind, art = CM.ArtOn() }
  S.want = want
  local deadline = 0
  local function Breathe()
    if Clock() > deadline then coroutine.yield() end
  end
  S.job = coroutine.create(function()
    local lines, fl = CM.Trace(src, x, y, z, r, Breathe)
    return lines, fl
  end)
  S.jobDeadline = function(d) deadline = d end
  S.jobMs = 0
end

-- A frame's share of the trace; true when it's done (the lines in, drawn on the next placing).
function CM.Pump(G, budget)
  local S = CM.state
  local co = S.job
  if not co then return false end
  local a = Clock()
  S.jobDeadline(a + (budget or CM.SLICE_MS))
  local ok, lines, fl = coroutine.resume(co)
  S.jobMs = (S.jobMs or 0) + (Clock() - a)
  CM.stats.lastSlice = Clock() - a
  if not ok then
    S.job, S.want = nil, nil
    if G and G.LogError then G.LogError("center map outlines", lines) end
    return false
  end
  if coroutine.status(co) ~= "dead" then return false end
  S.job = nil
  S.traced, S.want = S.want, nil
  S.lines = lines or {}
  S.strips = fl and fl.strips or nil
  S.stripsLevel = S.traced.level
  S.stripsVersion = (S.stripsVersion or 0) + 1
  if G and G.Redraw then pcall(G.Redraw) end -- (the faint art laid again with them: G.CenterWalkableQuads)
  S.need = floor(Pieces(S.lines) * 1.25) -- (and room for the soft edge's pieces: CM.Draw)
  local st = CM.stats
  st.traces, st.lines, st.cells, st.kind, st.ms = st.traces + 1, Pieces(S.lines), fl and fl.n or 0, S.traced.kind,
    S.jobMs
  S.drawnFor = nil
  return true
end

-- The lines placed on the center map's layer (its view: G.markView), each end once per redraw; the pool's spares
-- hidden.
function CM.Layer(G)
  local L = G.outlineLayer
  if L then return L end
  local canvas = G.Canvas and G.Canvas()
  if not canvas then return nil end
  L = CreateFrame("Frame", nil, canvas)
  L:SetAllPoints(canvas)
  L:SetFrameLevel((canvas:GetFrameLevel() or 0) + 1) -- (over the tiles (the canvas's own level on the center map), under the route)
  L.agpsNoLook = true
  G.outlineLayer = L
  return L
end
function CM.Draw(G)
  local S = CM.state
  local v = G.markView
  local L = CM.Layer(G)
  if not (v and L and G.markLayer) then return end
  if S.growing then return end -- (its lines' Line objects still being made: the last ones drawn stay)
  if not CM.LinesOn() then
    CM.Hide(G)
    return
  end
  local d = S.drawnFor
  if d and d.lines == S.lines and d.x == v.x and d.y == v.y and d.rot == v.rot and d.s == v.s then return end
  S.drawnFor = { lines = S.lines, x = v.x, y = v.y, rot = v.rot, s = v.s }
  local pool, k = S.pool, 0
  local cx, cy, rot, s = v.x, v.y, v.rot, v.s
  local cr, sr = math.cos(rot), math.sin(rot)
  local col = CM.COLOR
  local Fade = G.CenterFade or function() return 1 end
  -- (inside the soft edge's inner ring, the most of them: 1 without a call; G.cf, GPSFrame's, this redraw's)
  local cf = G.cf
  local inner = cf and cf.R > 0 and (cf.R - cf.w) or math.huge
  local inner2, round = inner * inner, not cf or cf.round
  local corner = cf and cf.sx
  local function F(x, y)
    if corner then return Fade(x, y) end
    if round then
      if x * x + y * y <= inner2 then return 1 end
    elseif abs(x) <= inner and abs(y) <= inner then
      return 1
    end
    return Fade(x, y)
  end
  for _, w in ipairs(S.lines or {}) do
    local px, py, pf
    for q = 1, #w / 2 do
      -- (Geo.ScreenOffset then Geo.Rotate: east right, north up, turned by the view's rot)
      local dx, dy = (cy - w[2 * q]) * s, (w[2 * q - 1] - cx) * s
      local sx, sy = dx * cr - dy * sr, dx * sr + dy * cr
      local f2 = F(sx, sy)
      if q > 1 then
        -- (faded to the map's soft edge, GPSFrame's G.CenterFade: a piece inside its inner ring whole; one reaching the
        -- ring cut into pieces, each at its middle's fade, none past the edge)
        local fa, fb = pf, f2
        local n = 1
        if fa < 1 or fb < 1 then
          local len = sqrt((sx - px) ^ 2 + (sy - py) ^ 2)
          n = max(1, min(CM.EDGE_PIECES, ceil(len / CM.EDGE_PIECE_PX)))
        end
        for e = 1, n do
          local a0, a1 = (e - 1) / n, e / n
          local ax, ay = px + (sx - px) * a0, py + (sy - py) * a0
          local bx, by = px + (sx - px) * a1, py + (sy - py) * a1
          local f = (fa == 1 and fb == 1) and 1 or Fade((ax + bx) / 2, (ay + by) / 2)
          if f > 0.02 then
            k = k + 1
            local l = pool[k]
            if not l then -- (made ahead by CM.Grow; more only for the edge's pieces or lines changed meanwhile)
              l = L:CreateLine(nil, "ARTWORK")
              l:SetThickness(CM.THICKNESS)
              l:SetColorTexture(col[1], col[2], col[3], col[4])
              l.agpsOutline, l.agpsA = true, 1
              pool[k] = l
            end
            l:SetStartPoint("CENTER", G.markLayer, ax, ay)
            l:SetEndPoint("CENTER", G.markLayer, bx, by)
            if l.agpsA ~= f then -- (full till faded: no call for the most)
              l:SetAlpha(f)
              l.agpsA = f
            end
            if not l.agpsShown then
              l:Show()
              l.agpsShown = true
            end
          end
        end
      end
      px, py = sx, sy
      pf = f2
    end
  end
  for q = k + 1, S.used or 0 do
    local l = pool[q]
    if l and l.agpsShown then
      l:Hide()
      l.agpsShown = false
    end
  end
  S.used = k
  CM.stats.shown = k
end
function CM.Hide(G)
  local S = CM.state
  for q = 1, S.used or 0 do
    local l = S.pool[q]
    if l and l.agpsShown then
      l:Hide()
      l.agpsShown = false
    end
  end
  S.used = 0
  S.drawnFor = nil
end
-- Line objects made ahead for the lines in (CM.state.need), a frame's share at a time (a few hundred made at once were
-- a hitch on a slow client); true once there are enough, and they're drawn on the next frame.
function CM.Grow(G)
  local S = CM.state
  local need = S.need or 0
  local pool = S.pool
  if #pool >= need then return true end
  local L = CM.Layer(G)
  if not L then return false end
  local col, until_ = CM.COLOR, Clock() + CM.SLICE_MS
  while #pool < need do
    local l = L:CreateLine(nil, "ARTWORK")
    l:SetThickness(CM.THICKNESS)
    l:SetColorTexture(col[1], col[2], col[3], col[4])
    l:Hide()
    l.agpsOutline, l.agpsShown, l.agpsA = true, false, 1
    pool[#pool + 1] = l
    if #pool % 16 == 0 and Clock() > until_ then return #pool >= need end
  end
  return true
end
-- The center map's frame each frame (while it shows): the trace's share of the frame, then its lines' Line objects;
-- drawn once they're all there.
function CM.Frame(G)
  local S = CM.state
  if S.drawNext then -- (the frame after: drawn, none of the trace's or the pool's work in the same frame)
    S.drawNext = nil
    CM.Draw(G)
    return
  end
  -- (its share of the frame's total for every background job, Scheduler.lua)
  local Sched = S.job and ns.Sched
  local a = Sched and Clock()
  local budget = Sched and Sched.Grant("center", CM.SLICE_MS) or nil
  if CM.Pump(G, budget) then S.growing = true end
  if Sched then Sched.Spent("center", Clock() - a, S.job ~= nil) end
  if S.growing and CM.Grow(G) then
    S.growing = nil
    S.drawNext = true
  end
end

---------------------------------------------------------------------------------------------------- moved and sized
-- The center map's mover (Kooki3z: "add option to move it", "also change its size"): a frame of its own the center map
-- hangs on (its point, GPSFrame's MakeMapClone), at the screen's middle moved by `centerMapX`/`centerMapY` (the
-- profile's settings), its side the center map's (`centerMapSize`). Unlocked (`centerMapUnlocked`) it shows: a faint
-- gold frame over the center map that takes the mouse only to be dragged, a size grip in its bottom-right corner (the
-- map window's grabber) sizing it about its middle, kept square (round inside), live, within the size slider's range.
-- Locked: hidden, the center map click-through as ever.
CM.MOVER = "AzerothGPSCenterMover"
CM.FRAME_COLOR = { 1, 0.82, 0, 0.6 } -- (its frame while unlocked; its inside CM.FILL_ALPHA)
CM.FILL_ALPHA = 0.08
local function GPS() return ns.settings and ns.settings.gps end
function CM.Place(m)
  local st = GPS() or {}
  m:ClearAllPoints()
  m:SetPoint("CENTER", UIParent, "CENTER", tonumber(st.centerMapX) or 0, tonumber(st.centerMapY) or 0)
end
-- Its spot as dragged: kept as an offset from the screen's middle, whole units.
function CM.SavePlace(m)
  local st = GPS()
  local mx, my = m:GetCenter()
  local ux, uy = UIParent:GetCenter()
  if not (st and mx and ux) then return end
  st.centerMapX, st.centerMapY = floor(mx - ux + 0.5), floor(my - uy + 0.5)
  if st.centerMapShapeAuto ~= false then CM.MatchCorner(st, m) end -- (on by default: Kooki3z)
  CM.Place(m)
  if ns.GPS and ns.GPS.ApplySettings then ns.GPS.ApplySettings() end -- (its shape: the center map's fade and mask)
end
-- "Match the corner I move it to" (`centerMapShapeAuto`; Kooki3z: "support all corners"): dropped within CORNER_SNAP of
-- a screen corner (both its sides), it's put flush in that corner and takes that corner's shape; dropped anywhere
-- else, a corner's shape goes back to the circle (a square stays square).
CM.CORNER_SNAP = 48
function CM.MatchCorner(st, m)
  local w, h = UIParent:GetWidth() or 0, UIParent:GetHeight() or 0
  local side = m:GetWidth() or 0
  if w <= 0 or h <= 0 or side <= 0 then return end
  local half = side / 2
  local x, y = st.centerMapX or 0, st.centerMapY or 0
  local left, right = x - half + w / 2, w / 2 - (x + half)
  local bottom, top = y - half + h / 2, h / 2 - (y + half)
  local snap = CM.CORNER_SNAP
  local hx = (left <= snap and "l") or (right <= snap and "r") or nil
  local hy = (top <= snap and "t") or (bottom <= snap and "b") or nil
  if hx and hy then
    st.centerMapShape = hy .. hx
    st.centerMapX = floor((hx == "l" and (half - w / 2) or (w / 2 - half)) + 0.5)
    st.centerMapY = floor((hy == "b" and (half - h / 2) or (h / 2 - half)) + 0.5)
  elseif ns.GPS and ns.GPS.CENTER_CORNERS and ns.GPS.CENTER_CORNERS[st.centerMapShape] then
    st.centerMapShape = "circle"
  end
end
-- The size from the grip under the cursor: twice the cursor's farther offset from the middle, as a share of the
-- screen's height, within the size slider's range (GPSFrame's G.CENTER_SIZE_RANGE).
function CM.SizeFromCursor(m, G)
  local mx, my = m:GetCenter()
  local cx, cy = GetCursorPosition()
  local es = UIParent:GetEffectiveScale() or 1
  if not (mx and cx) then return nil end
  cx, cy = cx / es, cy / es
  local side = 2 * max(abs(cx - mx), abs(cy - my))
  local _, h = G.Screen()
  local range = G.CENTER_SIZE_RANGE
  return max(range[1], min(range[2], floor(side / h * 100 + 0.5)))
end
function CM.GripUpdate(grip)
  if not grip.sizing then return end
  local G = ns.GPS
  local st = GPS()
  local v = G and CM.SizeFromCursor(CM.mover, G)
  if not (v and st) or v == st.centerMapSize then return end
  st.centerMapSize = v
  G.ApplySettings()
  if ns.Options and ns.Options.Refresh then pcall(ns.Options.Refresh) end -- (the size slider with it)
end
function CM.Mover(G)
  local m = CM.mover
  if not m then
    m = CreateFrame("Frame", CM.MOVER, UIParent)
    m:SetFrameStrata("MEDIUM")
    m:SetClampedToScreen(true)
    m:SetMovable(true)
    m:EnableMouse(true)
    m:RegisterForDrag("LeftButton")
    local col = CM.FRAME_COLOR
    local fill = m:CreateTexture(nil, "BACKGROUND")
    fill:SetAllPoints()
    fill:SetColorTexture(col[1], col[2], col[3], CM.FILL_ALPHA)
    for k, p in ipairs({ { "TOPLEFT", "TOPRIGHT" }, { "BOTTOMLEFT", "BOTTOMRIGHT" }, { "TOPLEFT", "BOTTOMLEFT" },
      { "TOPRIGHT", "BOTTOMRIGHT" } }) do
      local t = m:CreateTexture(nil, "BORDER")
      t:SetPoint(p[1])
      t:SetPoint(p[2])
      if k <= 2 then t:SetHeight(1) else t:SetWidth(1) end
      t:SetColorTexture(col[1], col[2], col[3], col[4])
    end
    local label = m:CreateFontString(nil, "OVERLAY", "GameFontNormal")
    label:SetPoint("TOP", 0, -6)
    local L = ns.L or setmetatable({}, { __index = function(_, k) return k end })
    label:SetText(L["Center map: drag to move, corner to resize"])
    m:SetScript("OnDragStart", function(self) self:StartMoving() end)
    m:SetScript("OnDragStop", function(self)
      self:StopMovingOrSizing()
      CM.SavePlace(self)
    end)
    local grip = CreateFrame("Button", nil, m)
    grip:SetSize(16, 16)
    grip:SetPoint("BOTTOMRIGHT", -2, 2)
    local gbg = grip:CreateTexture(nil, "BACKGROUND")
    gbg:SetPoint("BOTTOMRIGHT")
    gbg:SetSize(8, 8)
    gbg:SetColorTexture(0.6, 0.5, 0.25, 0.6)
    grip:SetNormalTexture("Interface\\ChatFrame\\UI-ChatIM-SizeGrabber-Up")
    grip:SetHighlightTexture("Interface\\ChatFrame\\UI-ChatIM-SizeGrabber-Highlight")
    grip:SetScript("OnMouseDown", function(self, button) if button == "LeftButton" then self.sizing = true end end)
    grip:SetScript("OnMouseUp", function(self) self.sizing = nil end)
    grip:SetScript("OnUpdate", CM.GripUpdate)
    m.grip = grip
    CM.mover = m
  end
  local side = G.CenterSide()
  m:SetSize(side, side)
  if not m.agpsDragging then CM.Place(m) end
  local st = GPS() or {}
  m:SetShown(st.centerMapUnlocked == true and not (G.CenterInInstance and G.CenterInInstance()))
  return m
end
-- Options > Map's Reset Position and Reset Size.
function CM.ResetPlace()
  local st = GPS()
  if not st then return end
  st.centerMapX, st.centerMapY = 0, 0
  if ns.GPS and ns.GPS.ApplySettings then ns.GPS.ApplySettings() end
end
function CM.ResetSize()
  local st = GPS()
  if not st then return end
  st.centerMapSize = ns.DEFAULTS and ns.DEFAULTS.gps.centerMapSize or 45
  if ns.GPS and ns.GPS.ApplySettings then ns.GPS.ApplySettings() end
end
