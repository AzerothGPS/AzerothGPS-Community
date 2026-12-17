-- City routing on layered walk grids (1.4.0, being tested: Options > Routing "City routing: new (test)", off by
-- default, and /agps citygrid on|off; docs/city-rework-1.4.0.md). Asked 2026-11-21: inside the capitals the routes went
-- along roads traced from the floors' faces, which zig-zag, and the player's floor was a guess.
--
-- The grids (Data/CityGrid.lua, `agps city-grid --write`, citygrid.py): baked from our own navigation meshes of the
-- cities' collision, a square grid each (3 yd cells in Orgrimmar, Stormwind, Ironforge and Darnassus, 2 in Undercity and
-- Thunder Bluff), every cell with each
-- walkable surface there and its height (floors over floors: Undercity's rings, the Drag over the Cleft of Shadow), each
-- surface linked to the surface it walks onto in each of its 8 neighbor cells, and road links (stairs, ledges and decks
-- the mesh lacks, from the city's own roads; a drop one way; Thunder Bluff's lifts, their ride costing the wait and
-- the ride as the Router's own lift roads do).
--
-- Routing: a leg with both ends in one city's grid (its own cells: Router.CapitalAt; Undercity's level) is searched on
-- it (A*, in the background, a slice at a time under the frame budget) and drawn string-pulled (straight wherever the
-- grid walks the straight line on one floor), each point's height in the route (`zs` on a level, `fz` on a continent:
-- the directions' stairs, the map's floors). A leg with one end in the city: the Router's own route outside, cut where it
-- comes into the city's grid, the grid's from there. Anything the grid can't walk, and every leg elsewhere: the Router's
-- own, as before.
--
-- The player's floor (CG.TrackFloor, the game gives no height: UnitPosition's z is 0): the grid's surfaces under the
-- player, kept to those the grid walks to from the last ones (a floor stays a candidate while there's a way from it, or
-- held where it was last seen until the game shows the player left it: item 106, Nav.FellSince, Nav.AtLift), and
-- the height band (CG.Band): the game checks ranges in 3D, so an NPC the player has named (target, mouseover, the soft
-- interact target, the NPC whose window is open) standing at a known spawn (Data/Npcs.lua) bounds the player's height:
-- in range R at d yards across, |z - zNPC| <= sqrt(R^2 - d^2); out of it, more. Read-only range checks
-- (CheckInteractDistance, C_Spell.IsSpellInRange, C_Item.IsItemInRange); nothing is targeted, cast or used.
local _, ns = ...
local CG = {}
ns.CityGrid = CG

local floor, sqrt, abs, huge, max, min = math.floor, math.sqrt, math.abs, math.huge, math.max, math.min
local byte = string.byte

CG.HURT_DROP_COST = 12 -- yards of walking each yard of a drop past the free one costs (the fall's hurt; CG.Search)
-- (Expert jumper with a fall spell ready (FallSpells.MaxDrop): no hurt, one cast's flat cost a drop past the free one;
-- #948)
CG.CAST_DROP_COST = 30
CG.CITY_STEP_DOWN = 4 -- yards: a drop link a city walk takes without Expert jumper (CG.Search)
CG.START_ROAD_YD = 8 -- yards: a start with no height takes the nearest road's this near (CG.Leg)
CG.SUNKEN_Z, CG.SUNKEN_ROAD_YD = 20, 32 -- (... a road that far over the terrain: a sunken place under it, the roads this near looked at)
-- The capitals' sunken places, by name: { x0, y0, x1, y1 } boxes (world yards). Only in them a stop with no height takes
-- the road nearest the terrain's (CG.Leg's RoadZ): in general the heights can't tell a sunken place under a road from a
-- tower's foot under its top (the capitals' sweep, 2026-11-24: the rule everywhere fixed 21 stops and put 11 on the
-- wrong floor, Tyrande's temple balcony and Doras's tower among them). The Cleft of Shadow, Orgrimmar: from its NPCs,
-- Kor'jus to Zevrost, with a margin.
CG.SUNKEN = {
  Orgrimmar = { { 1740, -4400, 1880, -4320 } }, -- (the Cleft of Shadow)
}
-- The places a drop never lands in, by city: { x0, y0, x1, y1 } boxes. A drop past a step down (CITY_STEP_DOWN) ending
-- in one isn't taken, Expert jumper or not. The Cleft of Shadow's ways in are its tunnel from the Valley of Strength
-- and the Drag's (Kooki3z 2026-11-24, item 55b/c): with Expert jumper on, the grid's drops off the rock by the Valley
-- (28 yd down to 6, then to the Cleft's floor, -8) were "Stairs down in 103 yd" through the wall.
CG.NO_DROP_IN = {
  -- (the Cleft of Shadow: CG.SUNKEN's box, and north to its ramp up to the Drag, whose foot a drop off the rock by the
  -- Valley of Strength reached next, 36 yd down to 7.6 at (1756, -4303))
  Orgrimmar = { { 1720, -4400, 1880, -4280 } },
}
function CG.NoDropAt(name, x, y)
  for _, b in ipairs(CG.NO_DROP_IN[name] or {}) do
    if x >= b[1] and x <= b[3] and y >= b[2] and y <= b[4] then return true end
  end
  return false
end
local function InSunken(name, x, y)
  for _, b in ipairs(CG.SUNKEN[name] or {}) do
    if x >= b[1] and x <= b[3] and y >= b[2] and y <= b[4] then return true end
  end
  return false
end
CG.FLOOR_Z = 4 -- yards: a spot's height takes the surfaces this near it (else the nearest, dearer)
CG.Z_COST = 6 -- (a yard between a spot's height and the surface taken, past FLOOR_Z, costs this many)
CG.NEAR_CELLS = 2 -- cells round a spot looked at when its own has no surface (a spot against a wall)
-- (a spot with a height whose own cell has no floor near it, the cells this many round looked at for one: the Wizard's
-- Sanctum's portal, Stormwind, 2026-11-28, its trigger at 151.6 over a hole in the tower top's floor (149.2) 2 yd off,
-- its cell's floors the rooms under it, 112.8 and down. Its end was "off the grid" and, with the grids on, every walk to it
-- from inside the city "no way": the route walked out to the harbor's dock and back, or hearthed to Northshire)
CG.END_NEAR_CELLS = 1
CG.SLICE = 150 -- nodes settled between pauses in the background
CG.MAX_NODES = 300000 -- (a search giving up: no way)
CG.CLIMB_COST = 0.5 -- each yard up or down costs this many more (the flatter way, when about as short)
CG.CACHE = 24 -- routes kept (a trip's legs, the ride check's)
CG.REUSE_YD = 25 -- a route to the same stop from this near: joined straight onto it, no search
CG.LINE_TOL = 0.75 -- a straight line keeps within this many cells of each crossed surface's own point ...
CG.LINE_TOL_EDGE = 0.4 -- ... this many where the point isn't the cell's middle (the floor covers only that side of the
-- cell: a corridor's edge, a walkway's; at 0.75 a line along Ironforge's Tinker Town hall ran 15 yd past the floor's edge)
CG.LINE_RISE = 2.5 -- yards: a straight line's ground this far off the climb between its ends isn't one line (CG.Line)
CG.Z_BEND = 1.5 -- yards: a straight stretch's ground bending this far from a straight climb gets a point there
CG.SPLICE_STEP = 2 -- yards: the Router's own route walked this often to find where it comes into the city

CG.stats = { grid = 0, spliced = 0, own = 0, pending = 0, searches = 0, nodes = 0, ms = 0 }

-- (the data's characters, ALPHA in citygrid.py, and the 8 directions in its order)
local ALPHA = "0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz-_"
local DEC = {}
for i = 1, #ALPHA do DEC[byte(ALPHA, i)] = i - 1 end
CG.DEC = DEC
local DX = { 1, 0, -1, 0, 1, -1, -1, 1 }
local DY = { 0, 1, 0, -1, 1, 1, -1, -1 }
local SURF = 7

function CG.On()
  local s = ns.settings and ns.settings.gps
  -- (the world grid's option takes the capitals' grids with it: inside them only the city grid routes)
  return s ~= nil and (s.cityGrid == true or s.worldGrid == true)
end

local function R() return ns.Router end
local function Dist(x1, y1, x2, y2) return sqrt((x2 - x1) ^ 2 + (y2 - y1) ^ 2) end

---------------------------------------------------------------------------------------------------- the data
CG.cities = {}
-- The city's grid, read once: its strings kept as they are (looked up character by character), the block starts and
-- the road links unpacked. `breathe` (Router.Breathe): read in a background job's slices (CG.CityNow's, the warm-up's),
-- never under a pcall (a pause there fails it).
function CG.City(name, breathe)
  local c = CG.cities[name]
  local d = ns.CityGridData and ns.CityGridData[name]
  if c and c.d == d then return c end
  if not d then return nil end
  breathe = breathe or CG.NoBreathe
  c = { name = name, d = d, cont = d.cont, level = d.level, lv = d.level or d.cont, cell = d.cell, x0 = d.x0, y0 = d.y0,
    w = d.w, h = d.h, zmin = d.zmin, zq = d.zq, offs = d.offs, block = d.block, n = d.n, cells = d.cells, s = d.s,
    base = {}, links = {}, out = {}, first = {}, firstN = 0 }
  local n = 0
  for v in d.base:gmatch("%d+") do
    c.base[#c.base + 1] = tonumber(v)
    n = n + 1
    breathe(n, 4000)
  end
  for item in d.links:gmatch("[^;]+") do
    n = n + 1
    breathe(n, 200)
    local nums = {}
    for v in item:gmatch("[^,]+") do nums[#nums + 1] = tonumber(v) end
    local L = { a = nums[1] - 1, b = nums[2] - 1, cost = nums[3], kind = nums[4], pts = {} }
    for k = 5, #nums - 2, 3 do L.pts[#L.pts + 1] = { nums[k], nums[k + 1], nums[k + 2] } end
    local last = L.pts[#L.pts]
    L.bci = last and CG.CellAt(c, last[1], last[2])
    -- (a drop's fall: its first point's height less its last's; taken only within the player's safe drop, CG.Search)
    if L.kind == 4 and last then L.drop = L.pts[1][3] - last[3] end
    c.links[#c.links + 1] = L
    local o = c.out[L.a]
    if not o then o = {} c.out[L.a] = o end
    o[#o + 1] = #c.links
  end
  -- (the walled cells: a wall at body height through them, a tent's canvas over Thunder Bluff's polys; navfeatures:
  -- each its index, then its wall's way through it, its ends' shares of the cell (0-63 each), or all 0: walled whole;
  -- then the surface it stands over (its index in the cell): the cell's other floors walk on under or over it)
  if d.walls then
    c.walls = {}
    for p = 1, #d.walls - 8, 9 do
      breathe(p, 9 * 500)
      local v = 0
      for q = p, p + 3 do v = v * 64 + DEC[byte(d.walls, q)] end
      local a, b, e, f = DEC[byte(d.walls, p + 4)], DEC[byte(d.walls, p + 5)], DEC[byte(d.walls, p + 6)],
        DEC[byte(d.walls, p + 7)]
      if a + b + e + f == 0 then
        c.walls[v] = true
      else
        local i, j = floor(v / d.h), v % d.h
        local ox, oy, k = d.x0 + i * d.cell, d.y0 + j * d.cell, d.cell / 63
        local list = c.walls[v]
        if list ~= true then
          list = list or {}
          list[#list + 1] = { ox + a * k, oy + b * k, ox + e * k, oy + f * k, DEC[byte(d.walls, p + 8)] }
          c.walls[v] = list
        end
      end
    end
  end
  c.xmax, c.ymax = c.x0 + c.w * c.cell, c.y0 + c.h * c.cell
  CG.FixLinkEnds(c)
  c.nBaked = #c.links
  -- (read by another meanwhile, while this one paused: that one kept)
  local had = CG.cities[name]
  if had and had.d == d then return had end
  CG.cities[name] = c
  return c
end
function CG.NoBreathe() end
-- The city's grid when it's read already. Not yet, in the game's frame (not a background job; the Router's background
-- work on): read in a background job (`citygrid:<name>`, its loops pausing), nil now (1.4.6: the floor followed read
-- Stormwind's in the first frame after login, 115 ms on the slow client's clock). For the per-frame callers only (the
-- floor followed, the map's heights): a route's own work reads it where it runs, as before.
function CG.CityNow(name)
  local c = CG.cities[name]
  local d = ns.CityGridData and ns.CityGridData[name]
  if c and c.d == d then return c end
  if not d then return nil end
  local R0 = R()
  local co, main = coroutine.running()
  if R0 and R0.WARM and not R0.SYNC_WALKS and R0.Background and not (co and not main) then
    R0.Background("citygrid:" .. name, function() CG.City(name, R0.Breathe) end, nil, true)
    return nil
  end
  return CG.City(name)
end
-- The city grids on `level` whose boxes are within `yd` of (x, y), read (Router.WarmUp's job: in its slices).
function CG.WarmNear(level, x, y, yd)
  local R0 = R()
  for nm, d in pairs(ns.CityGridData or {}) do
    if (d.level or d.cont) == level and x >= d.x0 - yd and y >= d.y0 - yd and x < d.x0 + d.w * d.cell + yd
        and y < d.y0 + d.h * d.cell + yd then
      CG.City(nm, R0 and R0.Breathe)
    end
  end
end

-- The stairs and bridges found in the city's mesh (navfeatures.py; `feat`: "kind,half width,x,y,z,...;..." kind 1
-- stairs, bottom to top, 2 a bridge's deck), read at the first look and kept by FEAT_CELL buckets: what Turns says
-- ("Take the stairs up", "Cross the bridge") and the map's stairs icon along the grid's walks (CG.StairAt, CG.BridgeAt).
CG.FEAT_CELL = 16
CG.FEAT_Z = 4 -- yards: a route's point is on a feature this near its height (when the point has one)
function CG.Features(c)
  if c.feat then return c.feat end
  local f = { cells = {} }
  local C = CG.FEAT_CELL
  for item in (c.d.feat or ""):gmatch("[^;]+") do
    local nums = {}
    for v in item:gmatch("[^,]+") do nums[#nums + 1] = tonumber(v) end
    local F = { kind = nums[1], w = nums[2], pts = {} }
    for k = 3, #nums - 2, 3 do F.pts[#F.pts + 1] = { nums[k], nums[k + 1], nums[k + 2] } end
    local seen = {}
    for _, p in ipairs(F.pts) do
      for dx = -1, 1 do
        for dy = -1, 1 do
          local key = (floor(p[1] / C) + dx) * 65536 + floor(p[2] / C) + dy
          if not seen[key] then
            seen[key] = true
            local b = f.cells[key] or {}
            f.cells[key] = b
            b[#b + 1] = F
          end
        end
      end
    end
  end
  c.feat = f
  return f
end

-- The feature of `kind` (1 stairs, 2 a bridge) under (x, y) (and z, when known) in the city there: the feature, and how
-- far along its line (0 its first point, 1 its last); nil where none.
function CG.FeatureAt(cont, kind, x, y, z)
  if not CG.On() then return nil end
  local name = CG.GridCityAt and CG.GridCityAt(cont, x, y)
  local c = name and CG.City(name)
  if not (c and c.d.feat) then return nil end
  local f = CG.Features(c)
  local C = CG.FEAT_CELL
  for _, F in ipairs(f.cells[floor(x / C) * 65536 + floor(y / C)] or {}) do
    if F.kind == kind then
      local total, best, bestT = 0, nil, nil
      local lens = {}
      for k = 1, #F.pts - 1 do
        lens[k] = Dist(F.pts[k][1], F.pts[k][2], F.pts[k + 1][1], F.pts[k + 1][2])
        total = total + lens[k]
      end
      local along = 0
      for k = 1, math.max(1, #F.pts - 1) do
        local a, b = F.pts[k], F.pts[k + 1] or F.pts[k]
        local vx, vy = b[1] - a[1], b[2] - a[2]
        local L2 = vx * vx + vy * vy
        local t = L2 > 0 and math.max(0, math.min(1, ((x - a[1]) * vx + (y - a[2]) * vy) / L2)) or 0
        local d = Dist(x, y, a[1] + vx * t, a[2] + vy * t)
        local fz = a[3] + (b[3] - a[3]) * t
        if d <= F.w and (not z or math.abs(z - fz) <= CG.FEAT_Z) and (not best or d < best) then
          best, bestT = d, total > 0 and (along + (lens[k] or 0) * t) / total or 0
        end
        along = along + (lens[k] or 0)
      end
      if best then return F, bestT end
    end
  end
  return nil
end

-- Whether the walk (x1, y1)-(x2, y2) goes up (1) or down (-1) stairs the city's mesh has (its middle on them, the way by
-- the stairs' own, bottom to top), else nil. As Router.StairAt for its stairs roads.
-- (each piece's answer kept, CG.stairMemo, while the grids' data is the same table: the arrow's stairs ahead on each
-- new path and the map's stairs icons on each icon refresh asked the same pieces again, each a city lookup three
-- times over, walking in Orgrimmar a few times a second, item 281)
CG.STAIR_MEMO_MAX = 20000
CG.stairMemo, CG.stairMemoN, CG.stairMemoData = {}, 0, nil
local function StairAtNow(cont, x1, y1, x2, y2, z)
  local mx, my = (x1 + x2) / 2, (y1 + y2) / 2
  local F = CG.FeatureAt(cont, 1, mx, my, z)
  if not F then return nil end
  local _, t1 = CG.FeatureAt(cont, 1, x1, y1)
  local _, t2 = CG.FeatureAt(cont, 1, x2, y2)
  if t1 and t2 and math.abs(t2 - t1) > 0.001 then return t2 > t1 and 1 or -1 end
  -- (along its line: the way of the walk against its first and last points)
  local a, b = F.pts[1], F.pts[#F.pts]
  return ((x2 - x1) * (b[1] - a[1]) + (y2 - y1) * (b[2] - a[2]) >= 0) and 1 or -1
end
function CG.StairAt(cont, x1, y1, x2, y2, z)
  if not CG.On() then return nil end -- (as CG.FeatureAt's own: nothing kept)
  if CG.stairMemoData ~= ns.CityGridData or CG.stairMemoN > CG.STAIR_MEMO_MAX then
    CG.stairMemo, CG.stairMemoN, CG.stairMemoData = {}, 0, ns.CityGridData
  end
  local key = string.format("%s:%.3f:%.3f:%.3f:%.3f:%s", tostring(cont), x1, y1, x2, y2, z and string.format("%.3f", z) or "-")
  local v = CG.stairMemo[key]
  if v == nil then
    v = StairAtNow(cont, x1, y1, x2, y2, z) or false
    CG.stairMemo[key], CG.stairMemoN = v, CG.stairMemoN + 1
  end
  return v or nil
end

-- Whether (x, y) is on a bridge or walkway deck the city's mesh has.
function CG.BridgeAt(cont, x, y, z)
  return CG.FeatureAt(cont, 2, x, y, z) ~= nil
end

-- The cell at (x, y) (0-based, i * h + j), or nil off the grid.
function CG.CellAt(c, x, y)
  local i, j = floor((x - c.x0) / c.cell), floor((y - c.y0) / c.cell)
  if i < 0 or j < 0 or i >= c.w or j >= c.h then return nil end
  return i * c.h + j
end
local function Count(c, ci) return DEC[byte(c.cells, ci + 1)] end
-- The cell's first surface (0-based). (each cell's kept once looked up: a search looks at the same cells again and again)
local function First(c, ci)
  local f = c.first[ci]
  if f then return f end
  local b = floor(ci / c.block)
  f = c.base[b + 1]
  local cells = c.cells
  for k = b * c.block + 1, ci do f = f + DEC[byte(cells, k)] end
  if c.firstN > 200000 then c.first, c.firstN = {}, 0 end
  c.first[ci], c.firstN = f, c.firstN + 1
  return f
end
CG.First, CG.Count = First, Count
local function Z(c, s)
  local p = s * SURF
  local str = c.s
  return (DEC[byte(str, p + 1)] * 64 + DEC[byte(str, p + 2)]) * c.zq + c.zmin
end
CG.Z = Z
-- The surface's point (its spot in its cell).
local function Pt(c, s, ci)
  local v = DEC[byte(c.s, s * SURF + 3)]
  local i, j = floor(ci / c.h), ci % c.h
  local o = c.offs
  return c.x0 + (i + (floor(v / o) + 0.5) / o) * c.cell, c.y0 + (j + (v % o + 0.5) / o) * c.cell
end
CG.Pt = Pt
-- The surface it walks onto in direction d (1-8): 1-7 in that cell, 0 none.
local function Link(c, s, d)
  local v = DEC[byte(c.s, s * SURF + 3 + floor((d + 1) / 2))]
  if d % 2 == 1 then return floor(v / 8) end
  return v % 8
end
CG.Link = Link

-- The cell of a road link's end surface (L.b): the cell its last point is in, or one round it (WorldGrid's
-- LinkEndCell, 1.4.15). A link's last point can lie in the next cell over from its surface's: the search then read the
-- surface as that cell's and took its neighbors by the wrong cell's links, steps to unrelated floors. Ironforge's way
-- down to the Hall of Thanes: from a turn of the walk at 471.5 the next step was the turn 20 yd over it, 4 yd across,
-- and every route back up from the way down went straight up through the rock there. nil: not found.
function CG.LinkEndCell(c, s, x, y)
  local i0, j0 = floor((x - c.x0) / c.cell), floor((y - c.y0) / c.cell)
  for r = 0, 2 do
    for di = -r, r do
      for dj = -r, r do
        if max(abs(di), abs(dj)) == r then
          local i, j = i0 + di, j0 + dj
          if i >= 0 and j >= 0 and i < c.w and j < c.h then
            local ci = i * c.h + j
            local n = Count(c, ci)
            if n > 0 then
              local f = First(c, ci)
              if s >= f and s < f + n then return ci end
            end
          end
        end
      end
    end
  end
  return nil
end
function CG.FixLinkEnds(c)
  for _, L in ipairs(c.links) do
    local p = L.pts and L.pts[#L.pts]
    if p then L.bci = CG.LinkEndCell(c, L.b, p[1], p[2]) end
  end
end

-- The surfaces at (x, y) (its cell's; none there: the nearest cell's within NEAR_CELLS that has some), each
-- { s, ci, z, x, y } (the surface's point), nearest the spot's height first when `z` is given.
function CG.SurfacesAt(c, x, y, z)
  local ci = CG.CellAt(c, x, y)
  local out = {}
  local function Add(cell)
    for k = 0, Count(c, cell) - 1 do
      local s = First(c, cell) + k
      local px, py = Pt(c, s, cell)
      out[#out + 1] = { s = s, ci = cell, z = Z(c, s), x = px, y = py }
    end
  end
  if ci and Count(c, ci) > 0 then
    Add(ci)
  else
    local i, j = floor((x - c.x0) / c.cell), floor((y - c.y0) / c.cell)
    for r = 1, CG.NEAR_CELLS do
      local best, bd
      for di = -r, r do
        for dj = -r, r do
          if max(abs(di), abs(dj)) == r then
            local ii, jj = i + di, j + dj
            if ii >= 0 and jj >= 0 and ii < c.w and jj < c.h and Count(c, ii * c.h + jj) > 0 then
              local d2 = di * di + dj * dj
              if not bd or d2 < bd then best, bd = ii * c.h + jj, d2 end
            end
          end
        end
      end
      if best then Add(best) break end
    end
  end
  if z then table.sort(out, function(a, b) return abs(a.z - z) < abs(b.z - z) or (abs(a.z - z) == abs(b.z - z) and a.s < b.s) end) end
  return out
end

-- The floors within FLOOR_Z of height z at (x, y): its cell's, else those of the cells END_NEAR_CELLS round it, nearest
-- (x, y) first (as SurfacesAt's, { s, ci, z, x, y }); none: {}. In a cell with two floors within FLOOR_Z of z (a
-- story over another, 4 yd up), only those within OTHER_FLOOR_Z of the nearest: the other is another floor. 1.4.10,
-- Booty Bay's tower: Gringer's platform 26.75 yd and the room under it 22.75 yd were both "his" floor (26.4) and every
-- route ended in the room under him; Krazek's, the floor under his, the route never climbed
CG.OTHER_FLOOR_Z = 2
local function NearestFloors(out, z)
  local best = {}
  for _, f in ipairs(out) do
    local d = abs(f.z - z)
    if not best[f.ci] or d < best[f.ci] then best[f.ci] = d end
  end
  local kept = {}
  for _, f in ipairs(out) do
    if abs(f.z - z) <= best[f.ci] + CG.OTHER_FLOOR_Z then kept[#kept + 1] = f end
  end
  return kept
end
function CG.FloorsNear(c, x, y, z)
  local out = {}
  for _, f in ipairs(CG.SurfacesAt(c, x, y, z)) do
    if abs(f.z - z) <= CG.FLOOR_Z then out[#out + 1] = f end
  end
  if out[1] then return NearestFloors(out, z) end
  local i, j = floor((x - c.x0) / c.cell), floor((y - c.y0) / c.cell)
  for di = -CG.END_NEAR_CELLS, CG.END_NEAR_CELLS do
    for dj = -CG.END_NEAR_CELLS, CG.END_NEAR_CELLS do
      local ii, jj = i + di, j + dj
      if (di ~= 0 or dj ~= 0) and ii >= 0 and jj >= 0 and ii < c.w and jj < c.h then
        local cell = ii * c.h + jj
        for k = 0, Count(c, cell) - 1 do
          local s = First(c, cell) + k
          local sz = Z(c, s)
          if abs(sz - z) <= CG.FLOOR_Z then
            local px, py = Pt(c, s, cell)
            out[#out + 1] = { s = s, ci = cell, z = sz, x = px, y = py }
          end
        end
      end
    end
  end
  out = NearestFloors(out, z)
  table.sort(out, function(a, b)
    local da, db = Dist(x, y, a.x, a.y), Dist(x, y, b.x, b.y)
    return da < db or (da == db and a.s < b.s)
  end)
  return out
end

-- The city whose grid (x, y) on level `cont` is in: a capital's own cells (Router.CapitalAt), Undercity's level, and
-- in a city whose grid is all its own (`whole`) any spot over a floor of its grid within the capital's rectangle
-- (Passability.CapitalGridAt): Darnassus, on Teldrassil's crown, where the capital's cells are its ground's top floor
-- reached from the gates and the Cenarion Enclave's treetops aren't among them (the Arch Druid's routes were the
-- Router's own up to his tree and a straight line from its foot); Ironforge, whose cells are its halls and leave out
-- the shops and rooms off them (34 of the shipped NPC spawns in its rectangle: Nissa Firestone's First Aid room by the
-- Great Forge, the trainers in the Mystic Ward. Since 1.4.0 the world grid's no-way handed most of them to the city's
-- grid (WorldGrid.CityWalk), but Olthran Craghelm from the inn was "no way" and Braenna Flintcrag's and Outfitter
-- Eric's walks ended a floor off). Not the grid's floors outside that rectangle: Dun Morogh's slope before the gate.
function CG.CityFor(cont, x, y)
  if not (cont and x and y and ns.CityGridData) then return nil end
  for name, d in pairs(ns.CityGridData) do
    if (d.level or d.cont) == cont and x >= d.x0 and y >= d.y0 and x < d.x0 + d.w * d.cell and y < d.y0 + d.h * d.cell then
      if d.level or (R().CapitalAt and R().CapitalAt(cont, x, y)) then return name end
      local P = ns.Passability
      if d.whole and P and P.CapitalGridAt and P.CapitalGridAt(cont, x, y) then
        local c = CG.City(name)
        local ci = c and CG.CellAt(c, x, y)
        if ci and Count(c, ci) > 0 then return name end
      end
    end
  end
  return nil
end

-- Whether (x, y) on `cont` (a level's id for an underground city) is over a floor of a city's grid: CityFor's, or any
-- surface of a grid round it (a gate's ground, the margin round a capital's own cells). Turns: a walk there is the
-- grid's, its stairs only those found with risers.
function CG.InGrid(cont, x, y)
  return CG.GridCityAt(cont, x, y) ~= nil
end
-- The city whose grid has a floor at (x, y): CityFor's, else any grid with a surface in that cell.
function CG.GridCityAt(cont, x, y)
  local name = CG.CityFor(cont, x, y)
  if name then return name end
  if not (cont and x and y and ns.CityGridData) then return nil end
  for nm, d in pairs(ns.CityGridData) do
    if (d.level or d.cont) == cont and x >= d.x0 and y >= d.y0 and x < d.x0 + d.w * d.cell and y < d.y0 + d.h * d.cell then
      local c = CG.City(nm)
      local ci = c and CG.CellAt(c, x, y)
      if ci and Count(c, ci) > 0 then return nm end
    end
  end
  return nil
end

---------------------------------------------------------------------------------------------------- the search
-- (a binary heap of node ids by cost)
local function Push(hk, hv, k, v)
  local i = #hk + 1
  hk[i], hv[i] = k, v
  while i > 1 do
    local p = floor(i / 2)
    if hk[p] <= hk[i] then break end
    hk[p], hk[i], hv[p], hv[i] = hk[i], hk[p], hv[i], hv[p]
    i = p
  end
end
local function Pop(hk, hv)
  local n = #hk
  local k0, v0 = hk[1], hv[1]
  hk[1], hv[1] = hk[n], hv[n]
  hk[n], hv[n] = nil, nil
  n = n - 1
  local i = 1
  while true do
    local l, r, s = 2 * i, 2 * i + 1, i
    if l <= n and hk[l] < hk[s] then s = l end
    if r <= n and hk[r] < hk[s] then s = r end
    if s == i then break end
    hk[s], hk[i], hv[s], hv[i] = hk[i], hk[s], hv[i], hv[s]
    i = s
  end
  return k0, v0
end

-- The player's own roads and recorded walks (ns.db.tracks, Router.ExpandTracks; not yet in the data) as the grid's links
-- along their whole length (asked 2026-11-22: "use my fixed routing ... on city grid routing"; drawn and recorded roads
-- are truth): each TRACK_CHUNK yards of one between two points on the grid's floors (at the road's own heights where
-- it has them, else the floor nearest the one before) is a link costing TRACK_FACTOR a yard, cheaper than the grid's
-- own ground, so routes keep to them where they go the same way; down a drop steeper than a walk, one way. Kept in
-- c.links after the baked ones, worked out again when the tracks change (c.trackKey).
CG.TRACK_STEP, CG.TRACK_CHUNK, CG.TRACK_FACTOR, CG.TRACK_ON_Z, CG.TRACK_DROP_DZ = 2, 6, 0.7, 2.5, 1.5
local function TrackKey()
  local tracks = ns.db and ns.db.tracks
  local tol = ns.Router and ns.Router.RoadTolerance and ns.Router.RoadTolerance()
  local ghost = ns.Router and ns.Router.GhostRun and ns.Router.GhostRun() -- (a corpse run: the tracks at no bonus)
  return (tracks and #tracks or 0) .. ":" .. tostring(tol or 0) .. (ghost and ":g" or "")
end
function CG.TrackLinks(c)
  local key = TrackKey()
  if c.trackKey == key then return end
  c.trackKey = key
  for i = #c.links, (c.nBaked or #c.links) + 1, -1 do c.links[i] = nil end
  c.tout, c.trackF = {}, nil
  local tracks = ns.db and ns.db.tracks
  if not (tracks and tracks[1]) then return end
  local Rt = R()
  local list = Rt.ExpandTracks and Rt.ExpandTracks(tracks) or tracks
  local shipped = ns.RoadTracksIn or {}
  for _, t in ipairs(list) do
    local pts = t.pts
    if (t.continent == c.lv) and pts and #pts >= 4 and t.op ~= "wall" and t.op ~= "remove" and t.op ~= "unwall"
        and not (t.time and shipped[t.time] and not t.shipped) then
      local zs = type(t.zs) == "table" and #t.zs == #pts / 2 and t.zs or nil
      -- (its points every TRACK_STEP with a height and the grid's surface there)
      local smp, prevZ = {}, nil
      for i = 1, #pts - 3, 2 do
        local ax, ay, bx, by = pts[i], pts[i + 1], pts[i + 2], pts[i + 3]
        local m = max(1, floor(Dist(ax, ay, bx, by) / CG.TRACK_STEP))
        for k = 0, (i + 3 >= #pts) and m or m - 1 do
          local f = k / m
          local x, y = ax + (bx - ax) * f, ay + (by - ay) * f
          local z = zs and (zs[(i + 1) / 2] + (zs[(i + 3) / 2] - zs[(i + 1) / 2]) * f) or nil
          local fs = CG.SurfacesAt(c, x, y, z or prevZ)
          local best
          for _, sf in ipairs(fs) do
            local dz = abs(sf.z - (z or prevZ or sf.z))
            if dz <= CG.TRACK_ON_Z and (not best or dz < abs(best.z - (z or prevZ or best.z))) then best = sf end
          end
          if best then prevZ = z or best.z end
          smp[#smp + 1] = { x, y, z or (best and best.z) or prevZ, best }
        end
      end
      -- (links between on-grid points about TRACK_CHUNK apart along it)
      local a, along = nil, 0
      for q = 1, #smp do
        if q > 1 then along = along + Dist(smp[q - 1][1], smp[q - 1][2], smp[q][1], smp[q][2]) end
        local p = smp[q]
        if p[4] then
          if a and (along >= CG.TRACK_CHUNK or q == #smp) and smp[a][4].s ~= p[4].s then
            local lp = {}
            for k = a, q do lp[#lp + 1] = { smp[k][1], smp[k][2], smp[k][3] or p[4].z } end
            -- (scaled by Options > Routing's Road tolerance, as the Router's road preference is)
            local f = Rt.RoadFactor and 1 / Rt.RoadFactor(1 / CG.TRACK_FACTOR) or CG.TRACK_FACTOR
            local cost = max(1, along) * f
            c.trackF = f
            local dz = (lp[#lp][3] or 0) - (lp[1][3] or 0)
            local down = dz < 0 and -dz > CG.TRACK_DROP_DZ + along -- (a drop off a ledge: one way down)
            local function Add(sa, sb, pp, ci)
              local L = { a = sa, b = sb, cost = cost, kind = 0, pts = pp, bci = ci, track = true }
              c.links[#c.links + 1] = L
              local o = c.tout[sa]
              if not o then o = {} c.tout[sa] = o end
              o[#o + 1] = #c.links
            end
            Add(smp[a][4].s, p[4].s, lp, p[4].ci)
            if not down then
              local rp = {}
              for k = #lp, 1, -1 do rp[#rp + 1] = lp[k] end
              Add(p[4].s, smp[a][4].s, rp, smp[a][4].ci)
            end
          end
          if not a or along >= CG.TRACK_CHUNK then a, along = q, 0 end
        end
      end
    end
  end
end

-- A* over the grid from `starts` ({ s, ci, cost }) to any of `goals` ({ [s] = extra cost }), toward (tx, ty). The way as
-- a list of steps { s, ci, link (the road link taken onto it, or nil) }, or nil. Pauses in the background (Breathe).
-- The city's streets (the Router's own roads in it: Data/Capitals.lua's, the player's) as its cells: { [ci] = true },
-- worked out once a city (in the background's slices). A step between two of them costs the costs' `road` (the world
-- grid's: Road tolerance; asked 2026-11-22 in Orgrimmar's Valley of Honor, the route went over the raised ground beside
-- the street instead of along it).
CG.STREET_HALF_YD = 2.5
function CG.Streets(c)
  if c.streets then return c.streets end
  local Rt = R()
  if c.level or not (Rt.NearestEdges and Rt.DebugGraph) then return nil end
  Rt.NearestEdges(c.cont, c.x0 + c.w * c.cell / 2, c.y0 + c.h * c.cell / 2)
  local g = Rt.DebugGraph(c.cont)
  if not (g and g.e) then return nil end
  local set, k, w = {}, 0, 0
  local pad = CG.STREET_HALF_YD
  -- (pausing by the cells marked too, and the clock looked at between: a city's roads in one go were 37-43 ms slices of
  -- a route's job on the slow client's clock, 1.4.6)
  local breathe = Rt.Breathe or CG.NoBreathe
  for _, e in ipairs(g.e) do
    k = k + 1
    breathe(k, 200)
    for i = 5, #e - 3, 2 do
      local ax, ay, bx, by = e[i], e[i + 1], e[i + 2], e[i + 3]
      if ax and bx and max(ax, bx) >= c.x0 and min(ax, bx) <= c.xmax and max(ay, by) >= c.y0 and min(ay, by) <= c.ymax then
        local m = max(1, math.ceil(Dist(ax, ay, bx, by) / (c.cell / 2)))
        for q = 0, m do
          w = w + 1
          breathe(w, 2000)
          local x, y = ax + (bx - ax) * q / m, ay + (by - ay) * q / m
          for _, o in ipairs({ { 0, 0 }, { pad, 0 }, { -pad, 0 }, { 0, pad }, { 0, -pad } }) do
            local ci = CG.CellAt(c, x + o[1], y + o[2])
            if ci then set[ci] = true end
          end
        end
      end
    end
  end
  c.streets = set
  return set
end

-- The costs of a search in city `c` (WorldGrid.lua's WG.Costs: the other faction's guards and lighter NPCs, zones too
-- high, the Road tolerance; one cost function for both grids), its streets, or nil on a level (Undercity) or with the
-- world grid's code missing.
function CG.Costs(c, sx, sy, tx, ty, opts)
  -- (a building's grid, BuildingGrid.lua: in its own frame, no streets or guards of the world's: the drops only)
  if c.building then return { maxDrop = CG.MaxDrop() } end
  local WG = ns.WorldGrid
  if c.level or not (WG and WG.Costs) then return nil end
  local x = WG.Costs({ cont = c.cont, cell = c.cell, road = CG.ROAD_PREF, swim = 1.5 }, sx, sy, tx, ty, opts or {})
  x.streets = CG.Streets(c)
  x.maxDrop = CG.MaxDrop()
  -- (swims across its water: run over swim, WorldGrid.SwimWeight; none while swimming is left out, Passability.avoidSwim)
  local P = ns.Passability
  if not (P and P.avoidSwim) and WG.SwimWeight then
    x.swimW = WG.SwimWeight({ swim = 1.5 })
    -- (the leg's swimming avoided: its swims as dear as the world grid's then, taken only with no way round; item 183)
    if opts and opts.noSwim then x.swimW = math.max(x.swimW, P.AVOID_SWIM_COST or 10) end
    -- (a swim removed on the map: its water closed here too, Passability's bans; item 181)
    x.swimBans = P.AnySwimBans and P.AnySwimBans(c.cont) or false
    -- (off a mount: each swim its remount more, Nav.SwimEnterYd)
    local N = ns.Nav
    x.swimEnter = N and N.SwimEnterYd and N.SwimEnterYd() or 0
  end
  return x
end
-- Whether swim link `L` (its points) goes through water banned now (a swim removed: Passability.SwimBanned).
function CG.SwimLinkBanned(c, L)
  local P = ns.Passability
  if not (P and P.SwimBanned) then return false end
  local pts = L.pts
  for i = 1, #pts do
    if P.SwimBanned(c.cont, pts[i][1], pts[i][2]) then return true end
  end
  if #pts >= 2 then
    local a, b = pts[1], pts[#pts]
    if P.SwimBanned(c.cont, (a[1] + b[1]) / 2, (a[2] + b[2]) / 2) then return true end
  end
  return false
end
CG.ROAD_PREF = 0.85 -- a yard along a street costs this many (the capitals' streets; the open world's is worldgrid.ROAD_PREF), the Road tolerance's scaling on it

-- A lift link's yards over its own cost: its wait by the cars' phase when known (Lifts.CostYards, item 135a), else 0.
function CG.LiftYards(c, L)
  local LT = ns.Lifts
  if L.kind ~= 5 or not (LT and LT.CostYards) then return 0 end
  local a, b = L.pts[1], L.pts[#L.pts]
  return LT.CostYards(c.lv, a[1], a[2], ((b[3] or 0) > (a[3] or 0)) and "bottom" or "top", L.cost - 1)
end

---------------------------------------------------------------------------------------------------- swims
-- Swims across a capital's water (1.4.4; Kooki3z 2026-11-29 in Stormwind by the fishing dock between the Mage Quarter's
-- and the Trade District's canals: the walk went round over a bridge where swimming straight across to the dock looked
-- faster). Swimming is about 2/3 of a run, so a crossing wins when the walk round is more than about 1.5 times as long.
-- The grid's walks may now go into the water anywhere a floor of the grid is at its edge (stepped or jumped in, from no
-- more than SWIM_IN_Z over its surface, never from the bed under it), swim straight across, and climb out only at a
-- way out of the water: Data/Capitals.lua's (capitals.py's build_water, from the city's collision: the floor beside the
-- water at most 1 yd over its surface, steps down into it, a dock, a low bank; one spot each), never up a canal's wall.
-- A swim is a link of the search (kind SWIM_KIND, its pts: the floor it starts on, into the water, out of it, the way
-- out's floor), costing its wet yards at the costs' swim weight (WorldGrid.SwimWeight: the player's run over swim, 1.5
-- by default; none while swimming is left out, Options' "Allow swimming" or a swim removed from the trip). Its wet piece
-- is noted (CG.NoteSwim) and drawn, timed and said as a swim (Nav.SwimSpans, CG.SwimPiece). Bridges are walked: a
-- straight walk over one is cheaper than any swim under it.
CG.SWIM_KIND = 7
CG.SWIM_MAX_YD = 100 -- yards: the longest swim's straight line
CG.SWIM_IN_YD = 2.5 -- yards: a swim's floor is this near the water (its edge; a dock over it)
CG.SWIM_OUT_YD = 4.5 -- yards: ... and the way out's floor this near where it leaves the water
CG.SWIM_IN_Z = 8 -- yards: the highest over the water's surface a swim is jumped into from (no fall hurts; a bridge's deck)
CG.SWIM_UNDER_Z = 1.5 -- yards: a floor this far under the surface is the bed (under the water), no swim's start
CG.SWIM_MIN_YD = 4 -- wet yards a swim has at least
CG.SWIM_EXTRA = 4 -- yards a swim costs more than its own: in and out
CG.CLIMB_R = 4.5 -- yards: the grid's floors this near a way out are where a swim climbs out ...
CG.CLIMB_Z = 1.5 -- ... within this of the way out's height (the grid's floors and the bake's differ by a yard) ...
CG.CLIMB_UNDER_Z = 0.5 -- ... and no more than this under the water's surface (the steps out of it, not the bed by them)
CG.SWIM_STEP = 2 -- yards: a swim's line looked at this often (after a look every SWIM_COARSE_YD)
CG.SWIM_COARSE_YD = 6
CG.SWIM_FLOORS = 2 -- a way out's floors swum to from one spot, at most
local SWIM_TILE = 1600 / 3
local PtSeg2 -- (CG.Crosses')
-- The ways out of the water in city `c`'s level (Data/Capitals.lua's water roads, Router.SOURCE_SWIM: a node of a swum
-- road that is also the end of a road on to the streets): { x, y, z, lvl (the water's surface there: the lowest of the
-- swum roads' other ends in the water, else that of the ways out it's swum to from, in turn) }, in the data's order.
-- Not one whose floor is more than SWIM_UNDER_Z under that surface (Thunder Bluff's by the pool over it at the bluff's
-- foot; Stormwind's harbor's two at 90-92, the harbor at 94).
function CG.WaysOut(c)
  local out = {}
  for _, o in ipairs(ns.RoadOverlays and ns.RoadOverlays[c.cont] or {}) do
    local swim, walk = {}, {}
    local n, nz = o.n, o.nz
    local SW = R().SOURCE_SWIM or 7
    for _, e in ipairs(o.e or {}) do
      if e[4] == SW then swim[e[1]], swim[e[2]] = true, true else walk[e[1]], walk[e[2]] = true, true end
    end
    if n and nz then
      -- (the water's own nodes' heights first, then on from one way out to the next while that gives any more)
      local wet = {}
      for pass = 1, 8 do
        local more = false
        for _, e in ipairs(o.e or {}) do
          if e[4] == SW then
            for q = 1, 2 do
              local a, b = e[q], e[3 - q]
              local v = walk[b] and wet[b] or (not walk[b] and nz[b]) or nil
              if v and walk[a] and (not wet[a] or v < wet[a]) then wet[a], more = v, true end
            end
          end
        end
        if not more then break end
      end
      for k = 1, #n / 2 do
        local x, y = n[2 * k - 1], n[2 * k]
        local lvl = wet[k]
        if swim[k] and walk[k] and lvl and nz[k] >= lvl - CG.SWIM_UNDER_Z
            and x >= c.x0 and y >= c.y0 and x < c.xmax and y < c.ymax then
          out[#out + 1] = { x = x, y = y, z = nz[k], lvl = lvl }
        end
      end
    end
  end
  return out
end
-- City `c`'s water for its swims, worked out once (in the background's slices): { g (its water grid, Data/Capitals.lua's
-- `<key>_water`), exits ({ x, y, z, lvl, floors = { { s, ci, z, x, y }, ... } }: the ways out with the grid's floors at
-- them), wet ([row * 65536 + col] = true: the water grid's cells in the water, near a way out), shore ([ci] = true: the
-- grid's cells within SWIM_IN_YD of them), links (the swims found, by number), out ([s] = the swims from surface s, or
-- false) }; false when it has none (Undercity, Ironforge, a building's grid).
function CG.Water(c)
  local w = c.water
  if w == false or (w and w.ready) then return w end
  if not w then
    c.water = false
    if c.building or c.level then return false end
    local key
    for _, e in ipairs(ns.Capitals and ns.Capitals[c.cont] or {}) do
      if e[1] == c.name then key = e[2] end
    end
    local g = key and ns.Terrain and ns.Terrain[key .. "_water"]
    local P = ns.Passability
    if not (g and P and P.Rows and P.DecodeRow) then return false end
    w = { g = g, exits = {}, links = {}, out = {}, shore = {}, wet = {}, cells = {}, row = 1, cell = 1 }
    for _, e in ipairs(CG.WaysOut(c)) do
      e.floors = {}
      local i0, j0 = floor((e.x - c.x0) / c.cell), floor((e.y - c.y0) / c.cell)
      local r = math.ceil(CG.CLIMB_R / c.cell)
      for di = -r, r do
        for dj = -r, r do
          local ii, jj = i0 + di, j0 + dj
          if ii >= 0 and jj >= 0 and ii < c.w and jj < c.h then
            local ci = ii * c.h + jj
            for k = 0, Count(c, ci) - 1 do
              local s = First(c, ci) + k
              local px, py = Pt(c, s, ci)
              local sz = Z(c, s)
              if Dist(px, py, e.x, e.y) <= CG.CLIMB_R and abs(sz - e.z) <= CG.CLIMB_Z and sz >= e.lvl - CG.CLIMB_UNDER_Z then
                e.floors[#e.floors + 1] = { s = s, ci = ci, z = sz, x = px, y = py }
              end
            end
          end
        end
      end
      if e.floors[1] then w.exits[#w.exits + 1] = e end
    end
    if not w.exits[1] then return false end
    -- (the 16-yd squares a swim may be in: within SWIM_MAX_YD of a way out)
    local B, reach = 16, CG.SWIM_MAX_YD + CG.SWIM_IN_YD + CG.CLIMB_R
    w.B, w.near = B, {}
    for _, e in ipairs(w.exits) do
      for bx = floor((e.x - reach) / B), floor((e.x + reach) / B) do
        for by = floor((e.y - reach) / B), floor((e.y + reach) / B) do w.near[bx * 65536 + by] = true end
      end
    end
    c.water = w
  end
  -- (the water's cells there, from its grid's rows (0: in the water); each one's grid cell a shore's, and at its edge the
  -- grid's cells within SWIM_IN_YD of it too. A row or a cell at a time, the next one taken from w: a search paused in
  -- the middle (past its slice's end, Router.SliceOver) and another one asking meanwhile go on with the same work, never
  -- over it again)
  local P, Rt = ns.Passability, R()
  local g, B, near = w.g, w.B, w.near
  local rows, k = P.Rows(g), SWIM_TILE / g.cell
  while w.row <= g.h do
    local row = w.row
    w.row = row + 1
    local runs = rows[row] and P.DecodeRow(rows[row], g.short, g.long) or {}
    local col = 1
    for q = 1, #runs - 1, 2 do
      if runs[q + 1] == 0 then
        for cc = col, runs[q] do
          local x, y = (32 - g.ty0 - (row - 0.5) / k) * SWIM_TILE, (32 - g.tx0 - (cc - 0.5) / k) * SWIM_TILE
          if near[floor(x / B) * 65536 + floor(y / B)] then
            w.wet[row * 65536 + cc] = true
            w.cells[#w.cells + 1] = row * 65536 + cc
          end
        end
      end
      col = runs[q] + 1
    end
    if Rt.SliceOver and Rt.SliceOver() then coroutine.yield() end
  end
  local r = CG.SWIM_IN_YD + c.cell / 2
  local wet, cells = w.wet, w.cells or {}
  while w.cell <= #cells do
    local q = w.cell
    w.cell = q + 1
    local key = cells[q]
    local row, cc = floor(key / 65536), key % 65536
    local x, y = (32 - g.ty0 - (row - 0.5) / k) * SWIM_TILE, (32 - g.tx0 - (cc - 0.5) / k) * SWIM_TILE
    local edge = not (wet[key + 1] and wet[key - 1] and wet[key + 65536] and wet[key - 65536])
    local d = edge and r or 0
    for i = floor((x - d - c.x0) / c.cell), floor((x + d - c.x0) / c.cell) do
      for j = floor((y - d - c.y0) / c.cell), floor((y + d - c.y0) / c.cell) do
        if i >= 0 and j >= 0 and i < c.w and j < c.h
            and (d == 0 or Dist(x, y, c.x0 + (i + 0.5) * c.cell, c.y0 + (j + 0.5) * c.cell) <= r) then
          w.shore[i * c.h + j] = true
        end
      end
    end
    if q % 64 == 0 and Rt.SliceOver and Rt.SliceOver() then coroutine.yield() end
  end
  w.cells, w.ready = nil, true
  return w
end
-- Whether (x, y) is in city `c`'s water near a way out (w.wet, its water grid's cell: CG.InWater's there).
function CG.WetAt(c, w, x, y)
  local g = w.g
  local k = SWIM_TILE / g.cell
  return w.wet[(floor(((32 - x / SWIM_TILE) - g.ty0) * k) + 1) * 65536 + floor(((32 - y / SWIM_TILE) - g.tx0) * k) + 1]
    or false
end
-- The swim from (ax, ay) to the way out's floor (bx, by): where it goes into the water and out of it (its line wet all
-- the way between, SWIM_STEP apart), or nil: not into it within SWIM_IN_YD, not out within SWIM_OUT_YD, land between.
function CG.SwimLine(c, w, ax, ay, bx, by)
  local L = Dist(ax, ay, bx, by)
  -- (first every SWIM_COARSE_YD between its ends' dry yards: most lines from a shore cross land, found in a few looks)
  local d = CG.SWIM_IN_YD + 0.5
  while d < L - CG.SWIM_OUT_YD - 0.5 do
    local t = d / L
    if not CG.WetAt(c, w, ax + (bx - ax) * t, ay + (by - ay) * t) then return nil end
    d = d + CG.SWIM_COARSE_YD
  end
  local n = max(1, math.ceil(L / CG.SWIM_STEP))
  local first, last
  for k = 0, n do
    local t = k / n
    local wet = CG.WetAt(c, w, ax + (bx - ax) * t, ay + (by - ay) * t)
    if wet then
      if last and last < k - 1 then return nil end -- (land between: out and in again)
      first, last = first or k, k
    elseif not first and t * L > CG.SWIM_IN_YD then
      return nil
    end
  end
  if not first or (1 - last / n) * L > CG.SWIM_OUT_YD or (last - first) / n * L < CG.SWIM_MIN_YD then return nil end
  local t1, t2 = first / n, last / n
  return ax + (bx - ax) * t1, ay + (by - ay) * t1, ax + (bx - ax) * t2, ay + (by - ay) * t2
end
-- Whether the dry way from (ax, ay) at height z into the water (or out of it) at (bx, by) runs through a wall at body
-- height (the bake's `walls`, from the city's collision: navfeatures.walled_cells, 1.2 and 1.8 yd over a floor; a
-- parapet, a building's side; a railing under that is jumped over) on a floor about at z, or a cell walled whole past
-- its first.
function CG.SwimWallCut(c, z, ax, ay, bx, by)
  local walls = c.walls
  if not walls then return false end
  local L = Dist(ax, ay, bx, by)
  local n = max(1, math.ceil(L / 0.5))
  local seen, first = {}, CG.CellAt(c, ax, ay)
  for k = 0, n do
    local ci = CG.CellAt(c, ax + (bx - ax) * k / n, ay + (by - ay) * k / n)
    if ci and not seen[ci] then
      seen[ci] = true
      local wl = walls[ci]
      if wl == true then
        if ci ~= first then return true end
      elseif wl then
        local f = First(c, ci)
        for _, wall in ipairs(wl) do
          if abs(Z(c, f + wall[5]) - z) <= CG.WALL_FLOOR_Z and CG.Crosses(ax, ay, bx, by, wall[1], wall[2], wall[3], wall[4]) then
            return true
          end
        end
      end
    end
  end
  return false
end
-- The swims from surface s (cell ci) of city `c`: a list of numbers into w.links, or false. Each way out's nearest floor
-- with a straight swim to it (CG.SwimLine), from a floor no lower than the bed and no higher than SWIM_IN_Z over it.
function CG.SwimOut(c, w, s, ci)
  local got = w.out[s]
  if got ~= nil then return got end
  if not w.shore[ci] then return false end
  local list = false
  local px, py = Pt(c, s, ci)
  local z = Z(c, s)
  local function Try(e, f)
    local x1, y1, x2, y2 = CG.SwimLine(c, w, px, py, f.x, f.y)
    if not x1 or CG.SwimWallCut(c, z, px, py, x1, y1) or CG.SwimWallCut(c, f.z, f.x, f.y, x2, y2) then return false end
    w.links[#w.links + 1] = { a = s, b = f.s, bci = f.ci, kind = CG.SWIM_KIND, swim = true, wet = Dist(x1, y1, x2, y2),
      dry = Dist(px, py, x1, y1) + Dist(x2, y2, f.x, f.y),
      pts = { { px, py, z }, { x1, y1, e.lvl }, { x2, y2, e.lvl }, { f.x, f.y, f.z } } }
    list = list or {}
    list[#list + 1] = #w.links
    return true
  end
  do
    for _, e in ipairs(w.exits) do
      if z >= e.lvl - CG.SWIM_UNDER_Z and z <= e.lvl + CG.SWIM_IN_Z
          and Dist(px, py, e.x, e.y) <= CG.SWIM_MAX_YD + CG.CLIMB_R then
        -- (its nearest floor first; a swim to it, then to the next nearest it swims straight to, up to SWIM_FLOORS: the
        -- walk on from the best of them, not a step back up the steps from the nearest)
        local f0, d0
        for _, f in ipairs(e.floors) do
          local d = Dist(px, py, f.x, f.y)
          if f.s ~= s and (not d0 or d < d0 or (d == d0 and f.s < f0.s)) then f0, d0 = f, d end
        end
        if f0 and d0 <= CG.SWIM_MAX_YD and Try(e, f0) and CG.SWIM_FLOORS > 1 then
          local fl = {}
          for _, f in ipairs(e.floors) do
            if f.s ~= s and f ~= f0 then fl[#fl + 1] = { f = f, d = Dist(px, py, f.x, f.y) } end
          end
          table.sort(fl, function(p, q) return p.d < q.d or (p.d == q.d and p.f.s < q.f.s) end)
          local got = 1
          for q = 1, min(#fl, CG.SWIM_FLOORS) do
            if got >= CG.SWIM_FLOORS or fl[q].d > CG.SWIM_MAX_YD then break end
            if Try(e, fl[q].f) then got = got + 1 end
          end
        end
      end
    end
  end
  w.out[s] = list
  return list
end
-- The swims' wet pieces drawn on routes, by their end: [cont][x2:y2] = { x1, y1, x2, y2 } (CG.SwimPiece).
CG.swims = {}
function CG.NoteSwim(cont, x1, y1, x2, y2)
  local t = CG.swims[cont]
  if not t then
    t = {}
    CG.swims[cont] = t
  end
  t[string.format("%.1f:%.1f", x2, y2)] = { x1, y1, x2, y2 }
end
-- Whether a route's piece from (x1, y1) to (x2, y2) on `cont` is a grid's swim (CG.NoteSwim): it ends where one does and
-- starts on its line (the player's way along it cuts a piece's start).
function CG.SwimPiece(cont, x1, y1, x2, y2)
  local t = cont and x2 and CG.swims[cont]
  local p = t and t[string.format("%.1f:%.1f", x2, y2)]
  if not p then return false end
  if abs(p[3] - x2) > 0.05 or abs(p[4] - y2) > 0.05 then return false end
  return PtSeg2(x1, y1, p[1], p[2], p[3], p[4]) <= 0.25
end

-- Whether a fine patch's or a building's drop link L (BG.AddDrops: in the placement's frame) is never taken: its
-- landing in WorldGrid.lua's NO_DROP_IN (Forgewright's Tomb), or its top by a jump avoided on this trip (Nav.AvoidJump),
-- both in the world's frame.
function CG.IndoorDropBanned(c, L, WGd, ToWorld, jumpBanned)
  local p = c.place
  if not (p and ToWorld) then return false end
  local a, b = L.pts[1], L.pts[#L.pts]
  if WGd and WGd.NoDropAt then
    local bx, by = ToWorld(p, b[1], b[2])
    if WGd.NoDropAt(c.cont, bx, by, b[3] + p.z) then return true end
  end
  if jumpBanned then
    local ax, ay = ToWorld(p, a[1], a[2])
    if jumpBanned(c.cont, ax, ay, a[3] + p.z) then return true end
  end
  return false
end

-- A fine patch's lava (1.4.11, Passability.lua's InLava, Data/Liquids.lua): whether its surface s (cell ci) is a floor in
-- lava, kept on the patch (c.lavaMemo); nil for any other grid or a patch with no lava in its box (the capitals' own
-- navmesh weighs their magma; a building has none).
function CG.PatchLava(c)
  local p = c.patch and c.place
  if not p then return nil end
  local memo = c.lavaMemo
  if memo == nil then
    local P, BG = ns.Passability, ns.BuildingGrid
    memo = false
    if P and P.LavaIn and BG and BG.ToWorld then
      local x0, y0, x1, y1
      for _, q in ipairs({ { c.x0, c.y0 }, { c.xmax, c.y0 }, { c.x0, c.ymax }, { c.xmax, c.ymax } }) do
        local wx, wy = BG.ToWorld(p, q[1], q[2])
        x0, y0 = math.min(x0 or wx, wx), math.min(y0 or wy, wy)
        x1, y1 = math.max(x1 or wx, wx), math.max(y1 or wy, wy)
      end
      if x0 and P.LavaIn(c.cont, x0, y0, x1, y1) then memo = {} end
    end
    c.lavaMemo = memo
  end
  if not memo then return nil end
  return function(s, ci)
    local v = memo[s]
    if v == nil then
      local px, py = Pt(c, s, ci)
      local wx, wy = ns.BuildingGrid.ToWorld(p, px, py)
      v = ns.Passability.InLava(c.cont, wx, wy, Z(c, s) + (p.z or 0))
      memo[s] = v
    end
    return v
  end
end

function CG.Search(c, starts, goals, tx, ty, x)
  local Rt = R()
  local maxDrop = x and x.maxDrop or CG.MaxDrop()
  -- (the jumps avoided on this trip, Nav.AvoidJump: no drop or jump link from within reach of one's top)
  local N = ns.Nav
  local jumpBanned = N and N.jumpBans and N.jumpBans[1] and N.JumpBanned or nil
  local FREE_FALL = (ns.Nav and ns.Nav.FALL_FREE) or 14
  -- (a step down's walked off on the walk's first try, as the open world's are, but only a curb's: a city's ledges are
  -- its structures' levels, walked (Orgrimmar's by the bank, 5.9 yd off a walk already 2 down, a 10 yd ledge))
  local stepDown = CG.CITY_STEP_DOWN
  local noDropIn = CG.NO_DROP_IN[c.name] ~= nil
  local FS = ns.FallSpells
  local castDrop = Rt.ExpertJumper and Rt.ExpertJumper() and FS and FS.MaxDrop and FS.MaxDrop() > FREE_FALL
    and FS.MaxDrop() or nil
  -- (1.4.11: a fine patch's or a building's drops (BuildingGrid.lua's BG.AddDrops) as the world grid's: with a fall spell
  -- ready (the player's spell settings: FallSpells) a drop within its reach is a cast one, Expert jumper or not)
  local place = c.place
  if place and not castDrop and FS and FS.MaxDrop and FS.MaxDrop() > FREE_FALL then castDrop = FS.MaxDrop() end
  local WGd = place and ns.WorldGrid
  local ToWorld = place and ns.BuildingGrid and ns.BuildingGrid.ToWorld
  -- (a ghost: no fall hurts, any drop as a cast one; item 126)
  if Rt.Ghost and Rt.Ghost() then castDrop = math.huge end
  -- (a spell jump with a lift near for the same climb: Router.LiftFirstYards; nil, none to weigh)
  local liftFloor = Rt.LiftFirstFloor and Rt.LiftFirstFloor(c.lv, maxDrop) or nil
  -- (swims across the city's water, CG.SwimOut: each wet yard at the costs' swim weight; none when it has none)
  local swimW = x and x.swimW
  local water = swimW and CG.Water(c) or nil
  CG.TrackLinks(c)
  local t0 = debugprofilestop and debugprofilestop()
  local g, prev, via, cellOf, closed = {}, {}, {}, {}, {}
  local hk, hv = {}, {}
  local cell = c.cell
  local diag = cell * sqrt(2)
  local h = c.h
  local WG = ns.WorldGrid
  local Extra = x and x.any and WG and WG.Extra
  -- (a fine patch's lava: a step onto a floor in it costs Passability.LAVA_COST times, as the world grid's)
  local lavaAt = CG.PatchLava(c)
  local lavaCost = ns.Passability and ns.Passability.LAVA_COST or 50
  local streets = x and x.streets
  local road = x and x.road or 1
  local hw = streets and min(1, road) or 1
  -- (no more than the player's walks cost a yard either (c.trackF): weighed at the streets' or the ground's, the search
  -- cut across past a walk's corner, its cheaper way never looked at; Ironforge's by the bank, a quarter of it off)
  if c.trackF then hw = min(hw, c.trackF) end
  -- (rough first, 1.4.15: the heuristic weighed, a way found in a fraction of the nodes; CG.Walk's `rough`)
  if x and x.roughHeur then hw = hw * x.roughHeur end
  for _, st in ipairs(starts) do
    if not g[st.s] or st.cost < g[st.s] then
      g[st.s], cellOf[st.s] = st.cost, st.ci
      local px, py = Pt(c, st.s, st.ci)
      Push(hk, hv, st.cost + hw * Dist(px, py, tx, ty), st.s)
    end
  end
  local found, k = nil, 0
  local bestEnd
  while hk[1] do
    local f, s = Pop(hk, hv)
    if not closed[s] then
      closed[s] = true
      k = k + 1
      if Rt.Breathe then Rt.Breathe(k, CG.SLICE) end
      if k > (x and x.nodeCap or CG.MAX_NODES) then break end
      local extra = goals[s]
      if extra then
        -- (a goal settled: the best end, its own last stretch counted)
        local tot = g[s] + extra
        if not bestEnd or tot < bestEnd then bestEnd, found = tot, s end
      end
      if found and f >= bestEnd then break end
      local ci, gs = cellOf[s], g[s]
      local zs = Z(c, s)
      local i, j = floor(ci / h), ci % h
      local ea = 0
      if Extra then
        local sx_, sy_ = Pt(c, s, ci)
        ea = Extra(x, s, sx_, sy_)
      end
      local onStreet = streets and streets[ci]
      for d = 1, 8 do
        local kk = Link(c, s, d)
        if kk > 0 then
          local ni, nj = i + DX[d], j + DY[d]
          local nci = ni * h + nj
          local ns2 = First(c, nci) + kk - 1
          if not closed[ns2] then
            local dz = Z(c, ns2) - zs
            local step = (d > 4 and diag or cell)
            local sc = sqrt(step * step + dz * dz) + abs(dz) * CG.CLIMB_COST
            if onStreet and streets[nci] then sc = sc * road end
            if lavaAt and lavaAt(ns2, nci) then sc = sc * lavaCost end
            if Extra then
              local px2, py2 = Pt(c, ns2, nci)
              sc = sc + step * (ea + Extra(x, ns2, px2, py2)) / 2
            end
            local cost = gs + sc
            if not g[ns2] or cost < g[ns2] then
              g[ns2], prev[ns2], via[ns2], cellOf[ns2] = cost, s, nil, nci
              local px, py = c.x0 + (ni + 0.5) * cell, c.y0 + (nj + 0.5) * cell
              Push(hk, hv, cost + hw * Dist(px, py, tx, ty), ns2)
            end
          end
        end
      end
      local out = c.out[s]
      local tout = c.tout and c.tout[s]
      if tout then
        for _, li in ipairs(tout) do
          local L = c.links[li]
          if not closed[L.b] and L.bci then
            local cost = gs + L.cost + (L.kind == 5 and CG.LiftYards(c, L) or 0)
            if not g[L.b] or cost < g[L.b] then
              g[L.b], prev[L.b], via[L.b], cellOf[L.b] = cost, s, li, L.bci
              local p = L.pts[#L.pts]
              Push(hk, hv, cost + hw * Dist(p[1], p[2], tx, ty), L.b)
            end
          end
        end
      end
      if out then
        for _, li in ipairs(out) do
          local L = c.links[li]
          -- (a drop only within the player's safe drop: the costs' maxDrop, CG.Walk's; FallSpells; none past a step down
          -- on the walk's first try without Expert jumper, CG.Walk; a baked indoor drop none at all on it, BG.DoorWalk: a
          -- zeppelin tower's spiral walked, not dropped from turn to turn)
          -- (and a step down right after another, a ledge in two: walked round as the open world's chains are)
          -- (and none from within reach of a jump avoided on this trip, Nav.AvoidJump)
          local chain = L.drop and x and x.noDrops and via[s] and via[s] > 0 and c.links[via[s]].drop
          if not closed[L.b] and L.bci and not chain
              and not (L.drop and (L.drop > maxDrop or (x and x.noDrops and (L.drop > stepDown or L.indoorDrop))))
              and not (L.drop and L.drop > stepDown and noDropIn and CG.NoDropAt(c.name, L.pts[#L.pts][1], L.pts[#L.pts][2]))
              and not (jumpBanned and (L.drop or L.kind == 9) and not place and jumpBanned(c.lv, L.pts[1][1], L.pts[1][2]))
              and not (L.indoorDrop and CG.IndoorDropBanned(c, L, WGd, ToWorld, jumpBanned)) then
            local cost = gs + L.cost + (L.kind == 5 and CG.LiftYards(c, L) or 0)
            -- (a drop past the free one dearer by the yard: the hurt fall taken only where it saves a long way round.
            -- Orgrimmar's 26 yd ledge saves about 90 yd; Darnassus's 34 yd fall into the Enclave's hollow saved 64 yd on
            -- its spiral stairs, and landed 11 yd under the Rogue Trainer's floor)
            if L.drop and L.drop > FREE_FALL then
              if castDrop and L.drop <= castDrop then cost = cost + CG.CAST_DROP_COST
              else cost = cost + (L.drop - FREE_FALL) * CG.HURT_DROP_COST end
              -- (a spell jump with a lift near for the same climb: LIFT_FIRST_S more, Router.LiftFirstYards)
              if liftFloor and L.drop > liftFloor then
                cost = cost + Rt.LiftFirstYards(c.lv, L.pts[1][1], L.pts[1][2], L.drop, L.pts[1][3], liftFloor)
              end
            end
            if not g[L.b] or cost < g[L.b] then
              g[L.b], prev[L.b], via[L.b], cellOf[L.b] = cost, s, li, L.bci
              local p = L.pts[#L.pts]
              Push(hk, hv, cost + hw * Dist(p[1], p[2], tx, ty), L.b)
            end
          end
        end
      end
      -- (a swim: its link's number negative in `via`, w.links')
      local so = water and CG.SwimOut(c, water, s, ci)
      if so then
        for _, li in ipairs(so) do
          local L = water.links[li]
          if not closed[L.b] and not (x.swimBans and CG.SwimLinkBanned(c, L)) then
            local cost = gs + L.dry + L.wet * swimW + CG.SWIM_EXTRA + (x.swimEnter or 0)
            if not g[L.b] or cost < g[L.b] then
              g[L.b], prev[L.b], via[L.b], cellOf[L.b] = cost, s, -li, L.bci
              local p = L.pts[#L.pts]
              Push(hk, hv, cost + hw * Dist(p[1], p[2], tx, ty), L.b)
            end
          end
        end
      end
    end
  end
  CG.stats.searches, CG.stats.nodes = CG.stats.searches + 1, CG.stats.nodes + k
  if t0 then CG.stats.ms = CG.stats.ms + (debugprofilestop() - t0) end
  CG.lastNodes = k
  if not found then return nil end
  local steps, s = {}, found
  while s do
    table.insert(steps, 1, { s = s, ci = cellOf[s], link = via[s] })
    s = prev[s]
  end
  return steps
end

-- Whether the grid walks the straight line from surface s0 (in cell c0) at (x0, y0) to (x1, y1), arriving on surface
-- `s1` (or any, nil): cell to cell along it, one axis at a time (never a corner's cut), always by a link. The surfaces
-- crossed { s, ci } when it does.
-- Whether the segment (ax, ay)-(bx, by) crosses a cell's wall (cx, cy)-(dx, dy) or passes within WALL_NEAR of it
-- (the wall's way is a straight line between its crossings of the cell: a tent's corner bends off it).
CG.WALL_NEAR = 0.45
CG.WALL_FLOOR_Z = 3 -- (a cell's wall stands over its floors this near the one it was found over)
function PtSeg2(px, py, ax, ay, bx, by)
  local vx, vy = bx - ax, by - ay
  local L2 = vx * vx + vy * vy
  local t = L2 > 0 and max(0, min(1, ((px - ax) * vx + (py - ay) * vy) / L2)) or 0
  local qx, qy = ax + vx * t - px, ay + vy * t - py
  return qx * qx + qy * qy
end
function CG.Crosses(ax, ay, bx, by, cx, cy, dx, dy)
  local function Side(px, py, qx, qy, rx, ry) return (qx - px) * (ry - py) - (qy - py) * (rx - px) end
  local d1, d2 = Side(cx, cy, dx, dy, ax, ay), Side(cx, cy, dx, dy, bx, by)
  local d3, d4 = Side(ax, ay, bx, by, cx, cy), Side(ax, ay, bx, by, dx, dy)
  if ((d1 > 0) ~= (d2 > 0)) and ((d3 > 0) ~= (d4 > 0)) then return true end
  local n2 = CG.WALL_NEAR * CG.WALL_NEAR
  return PtSeg2(cx, cy, ax, ay, bx, by) < n2 or PtSeg2(dx, dy, ax, ay, bx, by) < n2
    or PtSeg2(ax, ay, cx, cy, dx, dy) < n2 or PtSeg2(bx, by, cx, cy, dx, dy) < n2
end
-- Whether the line (x0, y0)-(x1, y1) on surface s of cell ci crosses one of the cell's walls `list` on about its floor.
function CG.WallCut(c, list, ci, s, x0, y0, x1, y1)
  local z, f = Z(c, s), First(c, ci)
  for _, w in ipairs(list) do
    if abs(Z(c, f + w[5]) - z) <= CG.WALL_FLOOR_Z and CG.Crosses(x0, y0, x1, y1, w[1], w[2], w[3], w[4]) then return true end
  end
  return false
end
function CG.Line(c, s0, c0, x0, y0, x1, y1, s1)
  local cell, h = c.cell, c.h
  local i, j = floor(c0 / h), c0 % h
  local i1, j1 = floor((x1 - c.x0) / cell), floor((y1 - c.y0) / cell)
  local dx, dy = x1 - x0, y1 - y0
  local si, sj = dx > 0 and 1 or -1, dy > 0 and 1 or -1
  local tdx = dx ~= 0 and abs(cell / dx) or huge
  local tdy = dy ~= 0 and abs(cell / dy) or huge
  local fx = (x0 - c.x0) / cell - i
  local fy = (y0 - c.y0) / cell - j
  local tmx = dx ~= 0 and (si > 0 and (1 - fx) or fx) * tdx or huge
  local tmy = dy ~= 0 and (sj > 0 and (1 - fy) or fy) * tdy or huge
  local s = s0
  local crossed = { { s = s0, ci = c0 } }
  local w0 = c.walls and c.walls[c0] -- (and across its own cell's wall)
  if type(w0) == "table" and CG.WallCut(c, w0, c0, s0, x0, y0, x1, y1) then return nil end
  -- (a fine patch's: never across a model wall's outline, its links across them cut too: FinePatch.lua's FP.Grid)
  if c.modelWalls and c.place then
    local BG = ns.BuildingGrid
    local ax, ay = BG.ToWorld(c.place, x0, y0)
    local bx, by = BG.ToWorld(c.place, x1, y1)
    if ns.Passability.CrossesModelWall(c.cont, ax, ay, bx, by) then return nil end
  end
  local tol2 = (CG.LINE_TOL * cell) ^ 2
  local tolEdge2 = (CG.LINE_TOL_EDGE * cell) ^ 2
  local mid = floor(c.offs / 2) * (c.offs + 1) -- (the middle's point code: its x step * offs + its y step)
  local guard = 0
  while i ~= i1 or j ~= j1 do
    guard = guard + 1
    if guard > 4000 then return nil end
    local d
    local dxs, dys = si > 0 and 1 or 3, sj > 0 and 2 or 4
    local xFirst = tmx < tmy
    -- (the line about through a cell's corner (the other axis's crossing before this one's next): the other way round
    -- the corner when this one has no link; still within LINE_TOL of the surfaces)
    if xFirst and Link(c, s, dxs) == 0 and tmy < tmx + tdx and Link(c, s, dys) > 0 then xFirst = false
    elseif not xFirst and Link(c, s, dys) == 0 and tmx < tmy + tdy and Link(c, s, dxs) > 0 then xFirst = true end
    if xFirst then
      i, tmx, d = i + si, tmx + tdx, dxs
    else
      j, tmy, d = j + sj, tmy + tdy, dys
    end
    if i < 0 or j < 0 or i >= c.w or j >= c.h then return nil end
    local kk = Link(c, s, d)
    if kk == 0 then return nil end
    local ci = i * h + j
    -- (never straight across a wall through a cell on the way: a corner cut by a tent's door would clip its canvas;
    -- a cell walled whole not at all but at the line's end)
    local wl = c.walls and c.walls[ci]
    if wl then
      if wl == true then
        if i ~= i1 or j ~= j1 then return nil end
      elseif CG.WallCut(c, wl, ci, First(c, ci) + kk - 1, x0, y0, x1, y1) then
        return nil
      end
    end
    s = First(c, ci) + kk - 1
    -- (and near the surface's own point: a cell's surface may cover only a corner of it, a walkway's edge or a ledge,
    -- and the line through the rest of the cell is over nothing)
    if i ~= i1 or j ~= j1 then
      local px, py = Pt(c, s, ci)
      local L2 = dx * dx + dy * dy
      local t = L2 > 0 and max(0, min(1, ((px - x0) * dx + (py - y0) * dy) / L2)) or 0
      local qx, qy = x0 + dx * t - px, y0 + dy * t - py
      local tl2 = DEC[byte(c.s, s * SURF + 3)] == mid and tol2 or tolEdge2
      if qx * qx + qy * qy > tl2 then return nil end
    end
    crossed[#crossed + 1] = { s = s, ci = ci }
  end
  if s1 and s ~= s1 then return nil end
  -- (no straight line over a rise or a dip off the climb between its ends: a rock or a ledge beside the street is a
  -- floor's edge, never cut across; Orgrimmar's Valley of Honor, 2026-11-22)
  local n = #crossed
  if n > 2 then
    local z0, z1 = Z(c, crossed[1].s), Z(c, crossed[n].s)
    for m = 2, n - 1 do
      if abs(Z(c, crossed[m].s) - (z0 + (z1 - z0) * (m - 1) / (n - 1))) > CG.LINE_RISE then return nil end
    end
  end
  return crossed
end

-- The steps (CG.Search's) as a route: string-pulled along each run between road links, from (sx, sy) to (tx, ty).
-- { pts, kinds, length, road, zs or fz, cityGrid }.
function CG.Pull(c, steps, sx, sy, tx, ty)
  local Rt = R()
  local WALK = Rt.KIND_OFFROAD or 1
  local pts, kinds, hs, onLink, bends = {}, {}, {}, {}, {}
  local function Put(x, y, z, kind)
    local n = #pts
    if n >= 2 and abs(pts[n - 1] - x) < 0.05 and abs(pts[n] - y) < 0.05 then return end
    if n >= 2 then kinds[#kinds + 1] = kind end
    pts[n + 1], pts[n + 2] = x, y
    hs[#hs + 1] = z
  end
  -- (the steps' points: the first and last the leg's own ends)
  local P = {}
  for idx, st in ipairs(steps) do
    local x, y = Pt(c, st.s, st.ci)
    P[idx] = { s = st.s, ci = st.ci, x = x, y = y, z = Z(c, st.s), link = st.link }
  end
  P[1].x, P[1].y = sx, sy
  P[#P].x, P[#P].y = tx, ty
  -- (runs: between road links)
  local a = 1
  Put(P[1].x, P[1].y, P[1].z, WALK)
  local k = 0
  while a < #P do
    -- the farthest step b in this run the grid walks straight to from a (a few past the first that fails: a corner)
    local b, misses = a + 1, 0
    local best = a + 1
    while b <= #P and not P[b].link do
      k = k + 1
      if Rt.Breathe and k % 20 == 0 then Rt.Breathe(k, 20) end
      local line = CG.Line(c, P[a].s, P[a].ci, P[a].x, P[a].y, P[b].x, P[b].y, P[b].s)
      if line then
        best, misses = b, 0
      else
        misses = misses + 1
        if misses > 6 then break end
      end
      b = b + 1
    end
    if P[a + 1].link then best = a + 1 end
    local nb = P[best]
    if nb.link then
      -- (a road link: its points, as the road went)
      local L = nb.link > 0 and c.links[nb.link] or c.water.links[-nb.link]
      local kind = WALK
      if L.kind == 4 then kind = Rt.KIND_DROP or 4
      elseif L.kind == 9 then kind = Rt.KIND_JUMP or 8 -- (a running jump across a gap: navfeatures)
      elseif L.kind == 5 then kind = (L.pts[#L.pts][3] > L.pts[1][3]) and (Rt.KIND_LIFT_UP or 6) or (Rt.KIND_LIFT_DOWN or 5) end
      -- (a drop's fall noted by its top, the point its first piece starts at: FallSpells' steps)
      if L.drop and Rt.NoteDrop and #pts >= 2 then
        local nx, ny = pts[#pts - 1], pts[#pts]
        -- (a fine patch's or a building's: its frame's point, noted in the world's, BG.InWorld's)
        if c.place and ns.BuildingGrid then nx, ny = ns.BuildingGrid.ToWorld(c.place, nx, ny) end
        Rt.NoteDrop(nx, ny, L.drop)
      end
      local k0 = #kinds
      for _, p in ipairs(L.pts) do Put(p[1], p[2], p[3], kind) end
      -- (a swim: its wet piece noted, drawn and said as one, Nav.SwimSpans)
      if L.swim then CG.NoteSwim(c.lv, L.pts[2][1], L.pts[2][2], L.pts[3][1], L.pts[3][2]) end
      -- (on to the cell's own point, unless another link goes on from it: a recorded walk's links one after another,
      -- each out to its cell's point and back made a spur every few yards down Darnassus's spiral)
      local nx = P[best + 1]
      if not (nx and nx.link and best + 1 < #P) then Put(nb.x, nb.y, nb.z, kind) end
      for m = k0 + 1, #kinds do onLink[m] = true end -- (its pieces, and the step onto it in the cell it leaves)
    else
      -- (a straight stretch: the ground's heights along it kept where they bend from a straight climb by more than
      -- Z_BEND: stairs, a ramp's foot, a rise and fall; the directions say stairs by them, the map its floors)
      local line = CG.Line(c, P[a].s, P[a].ci, P[a].x, P[a].y, nb.x, nb.y, nb.s)
      if line and #line > 2 then
        local ax, ay, vx, vy = P[a].x, P[a].y, nb.x - P[a].x, nb.y - P[a].y
        local L2 = vx * vx + vy * vy
        local ts, zs = {}, {}
        for m = 1, #line do
          local px, py = Pt(c, line[m].s, line[m].ci)
          ts[m] = L2 > 0 and max(0, min(1, ((px - ax) * vx + (py - ay) * vy) / L2)) or 0
          zs[m] = Z(c, line[m].s)
        end
        ts[1], zs[1], ts[#line], zs[#line] = 0, P[a].z, 1, nb.z
        local keep = {}
        local function Split(i0, i1)
          local worst, wi = CG.Z_BEND, nil
          for m = i0 + 1, i1 - 1 do
            local f = ts[i1] > ts[i0] and (ts[m] - ts[i0]) / (ts[i1] - ts[i0]) or 0
            local dev = abs(zs[m] - (zs[i0] + (zs[i1] - zs[i0]) * f))
            if dev > worst then worst, wi = dev, m end
          end
          if wi then
            Split(i0, wi)
            keep[#keep + 1] = wi
            Split(wi, i1)
          end
        end
        Split(1, #line)
        for _, m in ipairs(keep) do
          Put(ax + vx * ts[m], ay + vy * ts[m], zs[m], WALK)
          bends[#pts / 2] = true -- (a point on a straight line: its heights, not a corner)
        end
      end
      Put(nb.x, nb.y, nb.z, WALK)
    end
    a = best
  end
  if #pts < 4 then Put(tx + 0.01, ty, P[#P].z, WALK) end
  local length = 0
  for m = 1, #kinds do length = length + Dist(pts[2 * m - 1], pts[2 * m], pts[2 * m + 1], pts[2 * m + 2]) end
  local r = { pts = pts, kinds = kinds, length = length, road = length, cityGrid = c.name, onLink = onLink, bends = bends }
  if c.level then r.zs = hs else r.fz = hs end
  return r
end

---------------------------------------------------------------------------------------------------- legs
-- The surfaces a leg's end may start or end on, by its height when known: { s, ci, cost }. `zs` (no height: the floors
-- the player may be on, CG.PlayerFloorZs, item 106): the surfaces on them only, when there are any, at their yards
-- alone, so the search keeps the cheapest.
-- (a walk's start (`start`) never on a floor with no way out, CG.Sealed: 1.4.9, by the Cleft of Shadow's tunnel the
-- only floor of the grid in the player's cell was the land under the Cleft's, and every walk from there was no way; the
-- floors round it within OPEN_NEAR_CELLS then, nearest first, dearer the further off the height. A walk's end may be on
-- one: a drop may go in)
CG.OPEN_NEAR_CELLS = 4
local function Ends(c, x, y, z, zs, start)
  local out, skipped = {}, false
  local function Add(f, cost)
    if start and CG.Sealed(c, f.s, f.ci) then
      skipped = true
    else
      out[#out + 1] = { s = f.s, ci = f.ci, z = f.z, cost = cost }
    end
  end
  if not z and zs and zs[1] then
    for _, f in ipairs(CG.SurfacesAt(c, x, y)) do
      for _, cz in ipairs(zs) do
        if abs(f.z - cz) <= CG.FLOOR_Z then
          Add(f, Dist(x, y, f.x, f.y))
          break
        end
      end
    end
    if out[1] then return out end
  end
  -- (a height with no floor near it in its own cell, but one in a cell next to it: those, by their yards; CG.FloorsNear)
  if z then
    for _, f in ipairs(CG.FloorsNear(c, x, y, z)) do Add(f, Dist(x, y, f.x, f.y)) end
    if out[1] then return out end
  end
  for _, f in ipairs(CG.SurfacesAt(c, x, y, z)) do
    local dz = z and abs(f.z - z) or 0
    if not z or dz <= CG.FLOOR_Z or not out[1] then
      Add(f, Dist(x, y, f.x, f.y) + max(0, dz - CG.FLOOR_Z) * CG.Z_COST)
    end
  end
  if out[1] or not skipped then return out end -- (no floor at all here: as before, CG.WayOut's)
  local i0, j0 = floor((x - c.x0) / c.cell), floor((y - c.y0) / c.cell)
  for r = 1, CG.OPEN_NEAR_CELLS do
    for di = -r, r do
      for dj = -r, r do
        local ii, jj = i0 + di, j0 + dj
        if max(abs(di), abs(dj)) == r and ii >= 0 and jj >= 0 and ii < c.w and jj < c.h then
          local cell = ii * c.h + jj
          for k = 0, Count(c, cell) - 1 do
            local f = { s = First(c, cell) + k, ci = cell }
            f.z = Z(c, f.s)
            f.x, f.y = Pt(c, f.s, cell)
            local dz = z and abs(f.z - z) or 0
            Add(f, Dist(x, y, f.x, f.y) + max(0, dz - CG.FLOOR_Z) * CG.Z_COST)
          end
        end
      end
    end
    if out[1] then return out end
  end
  return out
end
CG.Ends = Ends

CG.routes, CG.order = {}, {}
local function Remember(key, r)
  if not CG.routes[key] then CG.order[#CG.order + 1] = key end
  CG.routes[key] = r
  while #CG.order > CG.CACHE do CG.routes[table.remove(CG.order, 1)] = nil end
end
local function ZKey(z) return z and string.format("%.0f", z) or "-" end

-- A route found to the same stop from near (sx, sy): from here straight onto it (the grid walks that line), then along
-- it. (The player moves on: each reroute would search again.)
function CG.Reuse(c, sx, sy, sz, tkey)
  local starts = Ends(c, sx, sy, sz, nil, true)
  if not starts[1] then return nil end
  for key, r in pairs(CG.routes) do
    if r.tkey == tkey and r.c == c and r.route then
      local pts, hs = r.route.pts, r.route.zs or r.route.fz
      local best, bi, bx, by
      for i = 1, #pts / 2 - 1 do
        local ax, ay, qx, qy = pts[2 * i - 1], pts[2 * i], pts[2 * i + 1], pts[2 * i + 2]
        local vx, vy = qx - ax, qy - ay
        local L2 = vx * vx + vy * vy
        local t = L2 > 0 and max(0, min(1, ((sx - ax) * vx + (sy - ay) * vy) / L2)) or 0
        local px, py = ax + vx * t, ay + vy * t
        local d = Dist(sx, sy, px, py)
        -- (never onto a swim's wet piece, CG.SwimPiece: no floor of the grid there)
        if d <= CG.REUSE_YD and (not best or d < best) and r.route.kinds[i] == (R().KIND_OFFROAD or 1)
            and not CG.SwimPiece(c.lv, ax, ay, qx, qy) then
          local z = hs and hs[i] and hs[i + 1] and hs[i] + (hs[i + 1] - hs[i]) * t
          local tgt = CG.SurfacesAt(c, px, py, z)[1]
          if tgt and (not z or abs(tgt.z - z) <= CG.FLOOR_Z) then
            for _, st in ipairs(starts) do
              if CG.Line(c, st.s, st.ci, sx, sy, px, py, tgt.s) then
                best, bi, bx, by = d, i, px, py
                break
              end
            end
          end
        end
      end
      if bi then
        local out, kinds, zs, onLink, bends = { sx, sy }, {}, { starts[1].z }, {}, {}
        local rl, rb = r.route.onLink or {}, r.route.bends or {}
        local WALK = R().KIND_OFFROAD or 1
        local function Put(x, y, z, kind, link, bend)
          if abs(out[#out - 1] - x) < 0.05 and abs(out[#out] - y) < 0.05 then return end
          out[#out + 1], out[#out + 2] = x, y
          kinds[#kinds + 1] = kind
          zs[#zs + 1] = z
          if link then onLink[#kinds] = true end -- (its road links' pieces and bends kept: the old walk's own)
          if bend then bends[#zs] = true end
        end
        local z1 = hs and hs[bi] or nil
        Put(bx, by, z1, WALK)
        for i = bi + 1, #pts / 2 do Put(pts[2 * i - 1], pts[2 * i], hs and hs[i], r.route.kinds[i - 1], rl[i - 1], rb[i]) end
        if #out < 4 then return nil end
        local length = 0
        for m = 1, #kinds do length = length + Dist(out[2 * m - 1], out[2 * m], out[2 * m + 1], out[2 * m + 2]) end
        local nr = { pts = out, kinds = kinds, length = length, road = length, cityGrid = c.name, reused = true,
          onLink = onLink, bends = bends }
        if c.level then nr.zs = zs else nr.fz = zs end
        return nr
      end
    end
  end
  return nil
end

-- The grid's walk for a leg in city `c`: a route, false (no way on the grid: the Router's own), or "pending" (being
-- searched in the background; the route is worked out again when it's found).
CG.jobs = {}
-- The biggest drop a grid walk takes (its drop links' heights): the player's safe drop (Nav.SafeDrop: Options' Safe
-- drop, 39 yd by default, in combat too; a fall spell's while one is ready);
-- the bake keeps drops up to navfeatures.BIG_DROP, each checked for a clear take-off and landing.
function CG.MaxDrop()
  local N = ns.Nav
  if N and N.SafeDrop then return N.SafeDrop() end -- (the player's safe drop, a fall spell's when one is ready)
  return N and N.FALL_FREE or 14
end

-- A level lift's way off at its foot (navfeatures.lift_exits; `exits`: "x,y,z,...;..." from the lift's end over the mesh to
-- the grid's first floor, through the landing's arch): the one whose lift end is within LIFT_EXIT_R of (x, y), or nil.
-- A walk from (or to) a lift's end goes by it, not by a straight line to the nearest floor across the landing's wall
-- (Kooki3z 2026-11-22, Undercity's east lift: "Slight left now" into the wall).
CG.LIFT_EXIT_R = 4
function CG.LiftExit(c, x, y)
  if not c.d.exits then return nil end
  if not c.exits then
    c.exits = {}
    for item in c.d.exits:gmatch("[^;]+") do
      local nums, e = {}, {}
      for v in item:gmatch("[^,]+") do nums[#nums + 1] = tonumber(v) end
      for k = 1, #nums - 2, 3 do e[#e + 1] = { nums[k], nums[k + 1], nums[k + 2] } end
      if #e >= 2 then c.exits[#c.exits + 1] = e end
    end
  end
  for _, e in ipairs(c.exits) do
    if Dist(x, y, e[1][1], e[1][2]) <= CG.LIFT_EXIT_R then return e end
  end
  return nil
end

-- Route r with `pre` (points from the walk's own start) before it and `post` after it (to its own end).
local function Splice(r, pre, post)
  local WALK = R().KIND_OFFROAD or 1
  local pts, kinds, hs, onLink, bends = {}, {}, {}, {}, {}
  local rh, rl, rb = r.zs or r.fz or {}, r.onLink or {}, r.bends or {}
  local function Put(x, y, z, kind, link, bend)
    local n = #pts
    if n >= 2 and abs(pts[n - 1] - x) < 0.05 and abs(pts[n] - y) < 0.05 then return end
    if n >= 2 then
      kinds[#kinds + 1] = kind
      if link then onLink[#kinds] = true end -- (the walk's road links' pieces kept marked as theirs)
    end
    pts[n + 1], pts[n + 2] = x, y
    hs[#hs + 1] = z or false
    if bend then bends[#hs] = true end
  end
  for _, p in ipairs(pre or {}) do Put(p[1], p[2], p[3], WALK) end
  for k = 1, #r.pts / 2 do Put(r.pts[2 * k - 1], r.pts[2 * k], rh[k], r.kinds[k - 1] or WALK, rl[k - 1], rb[k]) end
  for _, p in ipairs(post or {}) do Put(p[1], p[2], p[3], WALK) end
  local length = 0
  for m = 1, #kinds do length = length + Dist(pts[2 * m - 1], pts[2 * m], pts[2 * m + 1], pts[2 * m + 2]) end
  local out = { pts = pts, kinds = kinds, length = length, road = length, cityGrid = r.cityGrid, bends = bends,
    onLink = onLink }
  if r.zs then out.zs = hs else out.fz = hs end
  return out
end

-- (`noSwim`: the leg's swimming avoided, a swim removed on the map with world routing on: Nav.AvoidLegSwim; item 183)
-- Rough first (1.4.15; WorldGrid's WG.RoughSearch, the same for the open world): a capital's walk of ROUGH_MIN_YD or
-- more searched first with the heuristic weighed HEUR_ROUGH, its way shown and followed at once, the full search queued
-- `low` after it and swapped in only when clearly shorter (WG.RoughBeaten). Not a building's grid, a dungeon's level,
-- the tests' all-at-once walks, nor with the option off (`roughFirst`).
CG.HEUR_ROUGH = 3
CG.ROUGH_MIN_YD = 150
CG.ROUGH_NO_DROP_NODES = 6000
-- Whether the full search's walk replaces the rough one: clearly shorter (WG.RoughBeaten), or the walkway's where the
-- rough one hops down a level (Kooki3z 2026-11-23: in a city a drop only where there's no walkable way at all).
function CG.RoughBeaten(rough, full, cont)
  if not full then return false end
  if full.noDrops and not rough.noDrops then return true end
  return ns.WorldGrid.RoughBeaten(rough, full, cont)
end
function CG.RoughFirst(c, sx, sy, tx, ty)
  local WG = ns.WorldGrid
  if not (WG and WG.ROUGH_FIRST and WG.RoughUnsafe) or c.building or c.level or c.place then return false end
  local st = ns.settings and ns.settings.gps
  if st and st.roughFirst == false then return false end
  -- (a walk to one of the trip's stops only, as the world grid's: WG.RoughFirst)
  return Dist(sx, sy, tx, ty) >= CG.ROUGH_MIN_YD and WG.ToAStop ~= nil and WG.ToAStop(tx, ty)
end
function CG.Walk(c, sx, sy, sz, tx, ty, tz, maxDrop, zs, noSwim)
  local WG = ns.WorldGrid
  -- (the drops taken: within the player's safe drop, Nav.SafeDrop; another limit, another walk)
  maxDrop = maxDrop or CG.MaxDrop()
  local tkey = string.format("%s:%.0f:%.0f:%s:%s|%s%s", c.name, tx, ty, ZKey(tz),
    maxDrop and string.format("%.0f", math.min(maxDrop, 9999)) or "-", WG and WG.CostKey and WG.CostKey() or "",
    (R().ExpertJumper and R().ExpertJumper()) and "|x" or "") .. (noSwim and "|ns" or "")
  if sz then zs = nil end
  -- (`zs`: the floors the player may be on, no height: item 106, another start)
  local key = string.format("%.0f:%.0f:%s%s>%s|%s", sx, sy, ZKey(sz), zs and ("~" .. table.concat(zs, ",")) or "",
    tkey, TrackKey())
  local got = CG.routes[key]
  if got then return got.route or false end
  -- (CG.noReuse: a walk searched from its own start floor, Nav.OtherFloorWalk; a reused one may be another floor's)
  local reused = not zs and not CG.noReuse and CG.Reuse(c, sx, sy, sz, tkey)
  if reused then return reused end
  local function Work(mode)
    -- (`mode`: "rough", the weighed search's way or nil (CG.RoughFirst); "full", a rough walk's full search, not kept)
    local xr
    -- (from or to a lift's end: by its way off, from where it reaches the grid)
    local ex, gx = CG.LiftExit(c, sx, sy), CG.LiftExit(c, tx, ty)
    local ax, ay, az, bx, by, bz = sx, sy, sz, tx, ty, tz
    if ex then ax, ay, az = ex[#ex][1], ex[#ex][2], ex[#ex][3] end
    if gx then bx, by, bz = gx[#gx][1], gx[#gx][2], gx[#gx][3] end
    local starts = Ends(c, ax, ay, az, not ex and zs or nil, true)
    local goals = {}
    for _, e in ipairs(Ends(c, bx, by, bz)) do goals[e.s] = e.cost end
    local route = false
    if starts[1] and next(goals) then
      local x = CG.Costs(c, ax, ay, bx, by, noSwim and { noSwim = true } or nil) or {}
      if maxDrop then x.maxDrop = maxDrop end
      if mode == "rough" then x.roughHeur = CG.HEUR_ROUGH end
      xr = x
      -- (Kooki3z 2026-11-23: in a city, no hops from one level of a structure to another, Darnassus's spiral, Thunder
      -- Bluff's mesa paths, Undercity's ramps, a tower's stairs: the walkway walked, a drop only where there's no
      -- walkable way at all; an Expert jumper (option expertJumper) hops, within the safe drop)
      local Rt = R()
      local expert = Rt.ExpertJumper and Rt.ExpertJumper()
      -- (1.4.11: in a fine patch or a building, a fall spell ready is enough, as the world grid's drops: BG.AddDrops)
      if not expert and c.place and ns.BuildingGrid and ns.BuildingGrid.JumpsFreely then
        expert = ns.BuildingGrid.JumpsFreely()
      end
      local steps, walked
      if not expert then
        x.noDrops = true
        -- (rough: the walkway's search within ROUGH_NO_DROP_NODES; a city with no walkway there floods all of it first,
        -- 5 s on the slow client's clock for Orgrimmar's gate to the Valley of Strength)
        if mode == "rough" then x.nodeCap = CG.ROUGH_NO_DROP_NODES end
        steps = CG.Search(c, starts, goals, bx, by, x)
        x.noDrops, x.nodeCap = nil, nil
        walked = steps ~= nil
      end
      if not steps then steps = CG.Search(c, starts, goals, bx, by, x) end
      if steps then route = CG.Pull(c, steps, ax, ay, bx, by) end
      if route and walked then route.noDrops = true end -- (the walkway's: CG.RoughBeaten)
    end
    if route and (ex or gx) then
      local pre, post = nil, nil
      if ex then
        pre = { { sx, sy, ex[1][3] } }
        for k = 2, #ex - 1 do pre[#pre + 1] = ex[k] end
      end
      if gx then
        post = {}
        for k = #gx - 1, 2, -1 do post[#post + 1] = gx[k] end
        post[#post + 1] = { tx, ty, gx[1][3] }
      end
      route = Splice(route, pre, post)
    end
    if mode == "full" then return route end
    if mode == "rough" then
      -- (never past the guards or into a zone too high, away from the ends: WorldGrid's WG.RoughUnsafe)
      if not route or (xr and xr.cont and WG and WG.RoughUnsafe(xr, route, sx, sy, tx, ty)) then
        if route then CG.stats.roughUnsafe = (CG.stats.roughUnsafe or 0) + 1
        else CG.stats.roughNone = (CG.stats.roughNone or 0) + 1 end
        return nil
      end
      route.rough = true
      CG.stats.rough = (CG.stats.rough or 0) + 1
    end
    Remember(key, { c = c, tkey = tkey, route = route })
    return route
  end
  local Rt = R()
  -- (rough first: its way kept and shown, the full search queued `low` after it, swapped in when clearly shorter)
  local function RoughThenFull()
    local got = Work("rough")
    if not got then return Work() end
    local qkey = "citygrid-full:" .. key
    if WG and WG.improving then WG.improving[qkey] = WG.ImproveStamp() end
    local function Settle()
      if WG and WG.improving then WG.improving[qkey] = nil end
      local kept = CG.routes[key]
      local rough = kept and kept.route
      if rough and rough.rough then
        rough.rough = nil
        return kept, rough
      end
    end
    local queued = Rt.Background(qkey, function() return Work("full") end, function(full)
      local kept, rough = Settle()
      if not rough then return end
      if full and CG.RoughBeaten(rough, full, c.cont) then
        kept.route = full
        CG.stats.roughSwapped = (CG.stats.roughSwapped or 0) + 1
        WG.NoteFaster()
        local N = ns.Nav
        if N and N.Invalidate and CG.On() then N.Invalidate(true) end
      end
    end, nil, true, Settle)
    if queued == false and WG and WG.improving then WG.improving[qkey] = nil end
    return got
  end
  local rough = not Rt.SYNC_WALKS and CG.RoughFirst(c, sx, sy, tx, ty)
  local co, main = coroutine.running()
  if Rt.SYNC_WALKS or (co and not main) then
    if rough then return RoughThenFull() end
    return Work()
  end
  if not CG.jobs[key] then
    CG.jobs[key] = true
    CG.stats.pending = CG.stats.pending + 1
    Rt.Background("citygrid:" .. key, rough and RoughThenFull or Work, function()
      CG.jobs[key] = nil
      local N = ns.Nav
      if N and N.Invalidate and CG.On() then N.Invalidate(true) end -- (the route again, with the grid's walk)
    end, nil, nil, function()
      CG.jobs[key] = nil -- (dropped unfinished, R.Reset: searched again when asked)
      local N = ns.Nav
      if N and N.Invalidate and CG.On() then N.Invalidate(true) end
    end)
  end
  return "pending"
end

-- Routes `a` then `b` as one (b from where a ends); heights as `fz` (a continent) or `zs` (a level), false where unknown.
local function Concat(a, b, useZs)
  local pts, kinds, hs, onLink, bends = {}, {}, {}, {}, {}
  local gpts = {} -- (each point's height a grid's own: the world grid's or a city grid's walk, not the Router's road)
  local function Add(r)
    local p, rh = r.pts, r.zs or r.fz
    local whole = r.gpts == nil and (r.worldGrid or r.cityGrid) and true or false
    for k = 1, #p / 2 do
      local n = #pts
      local x, y = p[2 * k - 1], p[2 * k]
      if not (n >= 2 and abs(pts[n - 1] - x) < 0.05 and abs(pts[n] - y) < 0.05) then
        if n >= 2 then
          kinds[#kinds + 1] = r.kinds[k - 1] or (R().KIND_OFFROAD or 1)
          if r.onLink and r.onLink[k - 1] then onLink[#kinds] = true end
        end
        pts[n + 1], pts[n + 2] = x, y
        hs[#hs + 1] = (rh and rh[k]) or false
        gpts[#hs] = whole or (r.gpts and r.gpts[k]) or false
        if r.bends and r.bends[k] then bends[#hs] = true end
      end
    end
  end
  Add(a)
  Add(b)
  local length, road = 0, 0
  for m = 1, #kinds do
    local d = Dist(pts[2 * m - 1], pts[2 * m], pts[2 * m + 1], pts[2 * m + 2])
    length = length + d
    if kinds[m] == R().KIND_ROAD then road = road + d end
  end
  local r = { pts = pts, kinds = kinds, length = length, road = road, cityGrid = a.cityGrid or b.cityGrid,
    blocked = a.blocked or b.blocked, pending = a.pending or b.pending, onLink = onLink, bends = bends, gpts = gpts }
  if useZs then r.zs = hs else r.fz = hs end
  return r
end

-- The first (or, `last`, the last) spot along route r inside city `name`'s grid with a surface: x, y, the route's
-- height there, and the index of the route's point before it.
-- (only the pieces of the route that reach into the city's rectangle looked at yard by yard: CityFor is never `name`
-- outside it. A walk from Brill to Stormwind's 21 km were looked at every SPLICE_STEP, CityFor at each, in one slice
-- of 50 ms on the slow client's clock as the trip was checked again, every 8 s walking it; 1.4.12 frame cost. And in a
-- background job, a pause between pieces past its slice)
CG.SPLICE_BOX = true -- (false: every piece looked at yard by yard, as before 1.4.12: the tests)
local function Crossing(r, cont, name, c, last)
  local pts, hs = r.pts, r.zs or r.fz
  local n = #pts / 2
  local a, b, step = 1, n - 1, 1
  if last then a, b, step = n - 1, 1, -1 end
  local d = ns.CityGridData and ns.CityGridData[name]
  local x0, y0, x1, y1
  if CG.SPLICE_BOX and d and (d.level or d.cont) == cont then x0, y0, x1, y1 = d.x0, d.y0, d.x0 + d.w * d.cell, d.y0 + d.h * d.cell end
  local Rt = R()
  for i = a, b, step do
    local ax, ay, bx, by = pts[2 * i - 1], pts[2 * i], pts[2 * i + 1], pts[2 * i + 2]
    if Rt.SliceOver and ns.CanYield and ns.CanYield() and Rt.SliceOver() then coroutine.yield() end
    if not x0 or (max(ax, bx) >= x0 - 1e-6 and max(ay, by) >= y0 - 1e-6 and min(ax, bx) < x1 + 1e-6 and min(ay, by) < y1 + 1e-6) then
    local L = Dist(ax, ay, bx, by)
    local m = max(1, floor(L / CG.SPLICE_STEP))
    for q = 0, m do
      local t = last and (1 - q / m) or q / m
      local x, y = ax + (bx - ax) * t, ay + (by - ay) * t
      if CG.CityFor(cont, x, y) == name then
        local za, zb = hs and hs[i], hs and hs[i + 1]
        if not (za and zb and za > -9000 and zb > -9000) then za, zb = nil, nil end -- (-10000: a road with no height)
        local z = za and (za + (zb - za) * t) or nil
        local f = CG.SurfacesAt(c, x, y, z)[1]
        if f and (not z or abs(f.z - z) <= CG.FLOOR_Z) then return x, y, z, i end
      end
    end
    end
  end
  return nil
end

-- The leg (Router.Route's): the grid's walk where it applies (see the top), else nil for the Router's own. "pending"
-- while the grid's walk is searched (the Router's own meanwhile, marked pending).
CG.OFF_GRID_Z = 5 -- yards: a stop (or a start) this far from every floor of the grid round it is off the grid (CG.Leg):
-- Ironforge's First Aid trainer, 6 yd over the landing under him on a floor the mesh lacks; Stormwind's Cooking Trainer
local function OffGrid(c, x, y, z, start)
  local here = CG.SurfacesAt(c, x, y, z)
  for _, f in ipairs(here) do
    if abs(f.z - z) <= CG.OFF_GRID_Z and not (start and CG.Sealed(c, f.s, f.ci)) then return false end
  end
  -- (a floor at its height in a cell next to it: on the grid, CG.FloorsNear; the Wizard's Sanctum's portal)
  for _, f in ipairs(CG.FloorsNear(c, x, y, z)) do
    if not (start and CG.Sealed(c, f.s, f.ci)) then return false end
  end
  -- (1.4.9: a start with only a floor with no way out here, CG.Sealed, a hole in the floor over it, as by the Cleft of
  -- Shadow's tunnel: on the grid when a floor at its height is within OPEN_NEAR_CELLS, as CG.Ends starts from)
  local sealedOnly = start and here[1] ~= nil
  for _, f in ipairs(sealedOnly and here or {}) do
    if not CG.Sealed(c, f.s, f.ci) then sealedOnly = false break end
  end
  if sealedOnly then
    local i0, j0 = floor((x - c.x0) / c.cell), floor((y - c.y0) / c.cell)
    for di = -CG.OPEN_NEAR_CELLS, CG.OPEN_NEAR_CELLS do
      for dj = -CG.OPEN_NEAR_CELLS, CG.OPEN_NEAR_CELLS do
        local ii, jj = i0 + di, j0 + dj
        if ii >= 0 and jj >= 0 and ii < c.w and jj < c.h then
          local cell = ii * c.h + jj
          for k = 0, Count(c, cell) - 1 do
            local s = First(c, cell) + k
            if abs(Z(c, s) - z) <= CG.FLOOR_Z and not CG.Sealed(c, s, cell) then return false end
          end
        end
      end
    end
  end
  return true
end
CG.OffGrid = OffGrid

-- The player off the grid's floors (1.4.3, Kooki3z 2026-11-28: "guide the player out of the canal"): swimming in a
-- capital's water (Stormwind's canals, Orgrimmar's, Thunder Bluff's and Darnassus's pools: Data/Capitals.lua's
-- `<city>_water`), or at a spot with no surface of the grid within NEAR_CELLS (a canal too wide for it, a gap the bake
-- left). Every walk from there was "no way on the city grid" (Ends had nothing to start on), the plan left those walks
-- out (N.noWalk, for the whole 200-yd round) and hearthed or walked to a dock. Now the walk goes out first (CG.WayOut):
-- the Router's own water roads to the nearest way out (the canal's steps and banks, swum), else straight to the nearest
-- floor of the grid; then on along the grid.
CG.EXIT_CELLS = 12 -- cells round a spot off the grid looked at for the nearest floor (CG.WayOut's fallback)
local function InWater(cont, x, y)
  local P = ns.Passability
  if not (P and P.OverlayRaw) then return false end
  local _, o = P.OverlayRaw(cont, x, y)
  return (o and o.water) and true or false
end
CG.InWater = InWater
-- Whether a walk from the player at (x, y) on `cont` starts off the city grid's floors (see above): `swimming` the game's
-- IsSwimming (Nav.Swimming). Nil outside every city's grid.
function CG.OffGridSpot(cont, x, y, swimming)
  local name = CG.CityFor(cont, x, y)
  local c = name and CG.City(name)
  if not c then return nil end
  if swimming and InWater(cont, x, y) then return true end
  return CG.SurfacesAt(c, x, y)[1] == nil
end
-- The first spot along route r, from its start, out of the water and over a floor of the grid at the route's height: x,
-- y, z (the floor's), the index of the route's point before it. Nil: none.
local function ExitCrossing(r, cont, name, c)
  local pts, hs = r.pts, r.zs or r.fz
  for i = 1, #pts / 2 - 1 do
    local ax, ay, bx, by = pts[2 * i - 1], pts[2 * i], pts[2 * i + 1], pts[2 * i + 2]
    local m = max(1, floor(Dist(ax, ay, bx, by) / CG.SPLICE_STEP))
    for q = 0, m do
      local t = q / m
      local x, y = ax + (bx - ax) * t, ay + (by - ay) * t
      if not InWater(cont, x, y) and CG.CityFor(cont, x, y) == name then
        local za, zb = hs and hs[i], hs and hs[i + 1]
        if not (za and zb and za > -9000 and zb > -9000) then za, zb = nil, nil end
        local z = za and (za + (zb - za) * t) or nil
        local f = CG.SurfacesAt(c, x, y, z)[1]
        if f and (not z or abs(f.z - z) <= CG.FLOOR_Z) then return x, y, f.z, i end
      end
    end
  end
  return nil
end
-- A way out's swim (`head`, the water roads' 2-yd steps) string-pulled: straight wherever the line keeps in the water
-- (sampled each SWIM_PULL_STEP yards), its last point (on the grid's floor) kept. One piece a swim, not hundreds of 2-yd
-- ones, each under Nav's SWIM_MIN_YD and so never drawn or said as a swim.
CG.SWIM_PULL_STEP = 1
local function WetLine(cont, ax, ay, bx, by)
  local m = max(1, floor(Dist(ax, ay, bx, by) / CG.SWIM_PULL_STEP))
  for q = 1, m do
    local t = q / m
    if not InWater(cont, ax + (bx - ax) * t, ay + (by - ay) * t) then return false end
  end
  return true
end
function CG.PullSwim(cont, head)
  local p, hs, n = head.pts, head.zs, #head.pts / 2
  if n < 3 then return head end
  local out = { pts = { p[1], p[2] }, kinds = {}, zs = { hs[1] } }
  local WALK = R().KIND_OFFROAD or 1
  local a = 1
  while a < n - 1 do
    local b = a + 1
    for j = n - 1, a + 2, -1 do
      if WetLine(cont, p[2 * a - 1], p[2 * a], p[2 * j - 1], p[2 * j]) then b = j break end
    end
    out.pts[#out.pts + 1], out.pts[#out.pts + 2] = p[2 * b - 1], p[2 * b]
    out.kinds[#out.kinds + 1] = WALK
    out.zs[#out.zs + 1] = hs[b]
    a = b
  end
  out.pts[#out.pts + 1], out.pts[#out.pts + 2] = p[2 * n - 1], p[2 * n]
  out.kinds[#out.kinds + 1] = WALK
  out.zs[#out.zs + 1] = hs[n]
  return out
end

-- The nearest floor of the grid to (x, y) within EXIT_CELLS (its height nearest `z` when known, each yard off past
-- FLOOR_Z at Z_COST): { s, ci, z, x, y } or nil.
function CG.NearestFloor(c, x, y, z)
  local i, j = floor((x - c.x0) / c.cell), floor((y - c.y0) / c.cell)
  local best, bc
  for di = -CG.EXIT_CELLS, CG.EXIT_CELLS do
    for dj = -CG.EXIT_CELLS, CG.EXIT_CELLS do
      local ii, jj = i + di, j + dj
      if ii >= 0 and jj >= 0 and ii < c.w and jj < c.h then
        local cell = ii * c.h + jj
        for k = 0, Count(c, cell) - 1 do
          local s = First(c, cell) + k
          local px, py = Pt(c, s, cell)
          local sz = Z(c, s)
          local cost = Dist(x, y, px, py) + (z and max(0, abs(sz - z) - CG.FLOOR_Z) * CG.Z_COST or 0)
          if not bc or cost < bc or (cost == bc and s < best.s) then
            best, bc = { s = s, ci = cell, z = sz, x = px, y = py }, cost
          end
        end
      end
    end
  end
  return best
end
-- The way out from the player at (sx, sy) off the grid in city `c` (CG.OffGridSpot) toward (tx, ty): the route's head,
-- { pts, kinds, zs, fz }, ending on a floor of the grid, and that end's x, y, z; "pending" while the Router's own is
-- searched; nil when there's none.
function CG.WayOut(c, cont, sx, sy, sz, tx, ty, opts)
  local Rt = R()
  if opts.swimming and InWater(cont, sx, sy) and Rt.RouteOwn then
    -- (in the water: the Router's own, whose water roads go swum to the nearest way out, R.SOURCE_SWIM, cut where it
    -- comes out onto the grid's floor)
    local o = {}
    for k, v in pairs(opts) do o[k] = v end
    o.swimming = true
    local own = Rt.RouteOwn(cont, sx, sy, tx, ty, o)
    if own and own.pending then return "pending" end
    if own and own.pts and #own.pts >= 4 and not own.noWay and not own.unconnected then
      local x, y, z, i = ExitCrossing(own, cont, c.name, c)
      if x then
        local hh = own.zs or own.fz
        local head = { pts = {}, kinds = {}, zs = {} }
        for k = 1, i do
          head.pts[#head.pts + 1], head.pts[#head.pts + 2] = own.pts[2 * k - 1], own.pts[2 * k]
          -- (off the roads: the swim drawn and said as one, N.SwimSpans: "Swim", then "Walk")
          if k > 1 then head.kinds[#head.kinds + 1] = Rt.KIND_OFFROAD or 1 end
          head.zs[#head.zs + 1] = hh and hh[k] or false
        end
        head.pts[#head.pts + 1], head.pts[#head.pts + 2] = x, y
        head.kinds[#head.kinds + 1] = Rt.KIND_OFFROAD or 1
        head.zs[#head.zs + 1] = z
        head = CG.PullSwim(cont, head)
        head.fz = head.zs
        return x, y, z, head
      end
    end
  end
  -- (else: straight to the nearest floor of the grid)
  local f = CG.NearestFloor(c, sx, sy, sz)
  if not f then return nil end
  local head = { pts = { sx, sy, f.x, f.y }, kinds = { Rt.KIND_OFFROAD or 1 }, zs = { sz or f.z, f.z } }
  head.fz = head.zs
  return f.x, f.y, f.z, head
end

function CG.Leg(cont, sx, sy, tx, ty, opts)
  if not CG.On() then return nil end
  local a, b = CG.CityFor(cont, sx, sy), CG.CityFor(cont, tx, ty)
  if not (a or b) or (a and b and a ~= b) then return nil end
  local name = a or b
  local c = CG.City(name)
  if not c then return nil end
  -- (a stop at a height the city's grid has no floor near, under it: Ironforge's Hall of Thanes' portal at 399, the halls
  -- at 500: the Router's own, which follows the player's walks down there; Kooki3z 2026-11-22, "still wrong")
  if opts.tz and tx >= c.x0 and ty >= c.y0 and tx < c.xmax and ty < c.ymax and OffGrid(c, tx, ty, opts.tz) then
    return nil
  end
  local sz = opts.z
  -- (the floor of the way the player is committed to, Nav.CommitFloorAt: over the grid's floor followed, 1.4.3)
  if a and CG.PlayerStart(cont, sx, sy) and not (opts.floorCommit and sz) then sz = CG.PlayerFloorZ(cont, sx, sy) or sz
  elseif a and sz and OffGrid(c, sx, sy, sz, true) then return nil end -- (from such a floor the same: the Router's own)
  -- (no height for the start, not the player's: the nearest road's there, as the Router's own takes it, else the
  -- ground's, where the grid has a floor at it; not every floor at once, the lowest winning: from Orgrimmar's Hall of
  -- Legends the walk began on the Valley's floor under its ledge)
  local function RoadZ(x, y)
    if c.level then return nil end
    local Rt = R()
    local near = Rt.HeightsNear and Rt.HeightsNear(cont, x, y, CG.START_ROAD_YD)
    local ground = Rt.GroundZ and Rt.GroundZ(cont, x, y)
    -- (roads on two levels near it, a sunken place's and the one over it: the one nearest the terrain's height with a
    -- floor of the grid at it, the floor reached through the place's entrance. The coordinator 2026-11-24, Orgrimmar's
    -- Cleft of Shadow: the Drag's road over it, 46, was taken first and the trainer's stop put on the rock top, the
    -- Cleft's road at -12, its floor -14, the terrain -25. One road level: as before (Darnassus's Enclave road, not the
    -- hollow under it, which has none))
    -- (the road near it SUNKEN_Z or more over the terrain: a sunken place under it, the roads further round looked at
    -- too, SUNKEN_ROAD_YD: the Cleft's own are 10-40 yd from its trainers, the Drag's 46 within 8)
    local sunken = ground and near and near[1] and near[1].z > ground + CG.SUNKEN_Z and InSunken(name, x, y)
    if sunken then near = Rt.HeightsNear(cont, x, y, CG.SUNKEN_ROAD_YD) or near end
    local cands = {}
    if sunken then
      for _, h in ipairs(near) do cands[#cands + 1] = h.z end
      table.sort(cands, function(p, q) return abs(p - ground) < abs(q - ground) end)
    else
      -- (elsewhere the nearest road's, else the terrain's, as before: the terrain's nearest everywhere put Darnassus's
      -- stops on the hollows under its roads, the capitals' sweep: 48 off their floor before, 58)
      cands[1] = (near and near[1] and near[1].z) or ground
    end
    for _, gz in ipairs(cands) do
      for _, f in ipairs(CG.SurfacesAt(c, x, y, gz)) do
        if abs(f.z - gz) <= CG.FLOOR_Z then return gz end
      end
    end
    return nil
  end
  -- (item 106: the player's start with no floor picked, the floors they may be on followed (CG.PlayerFloorZs): the walk
  -- starts from each and keeps the cheapest, not the nearest road's)
  local zs = a and sz == nil and CG.PlayerStart(cont, sx, sy) and CG.PlayerFloorZs(cont, sx, sy) or nil
  if a and sz == nil and not zs then sz = RoadZ(sx, sy) end
  -- (and a stop with none the same: back up from the Rogue Trainer to Darnassus's Enclave road, not the hollow's floor
  -- under it)
  local tz = opts.tz
  if b and tz == nil then tz = RoadZ(tx, ty) end
  local md = opts.maxDrop or (ns.Nav and ns.Nav.SafeDrop and ns.Nav.SafeDrop()) or nil
  -- (the player off the grid's floors, in a canal: out first, CG.WayOut, then the grid's walk from there; never "no
  -- way", and the plan never leaves the walk out for a hearth or a dock)
  if a and b and (opts.transient or CG.PlayerStart(cont, sx, sy)) and CG.OffGridSpot(cont, sx, sy, opts.swimming) then
    local x, y, z, head = CG.WayOut(c, cont, sx, sy, sz, tx, ty, opts)
    if x == "pending" then return "pending" end
    if x then
      local inside = CG.Walk(c, x, y, z, tx, ty, tz, md, nil, opts.noSwim)
      if inside == "pending" then return "pending" end
      if inside then
        CG.stats.grid = CG.stats.grid + 1
        local r = Concat(head, inside, c.level ~= nil)
        r.wayOut = true
        return r
      end
    end
  end
  if a and b then
    local r = CG.Walk(c, sx, sy, sz, tx, ty, tz, md, zs, opts.noSwim)
    if r == "pending" then return "pending" end
    if not r then
      CG.stats.own = CG.stats.own + 1
      return nil
    end
    CG.stats.grid = CG.stats.grid + 1
    return r
  end
  -- (one end in the city: the Router's own route, cut where it comes into the city's grid)
  local own = R().RouteOwn(cont, sx, sy, tx, ty, opts)
  if not (own and own.pts and #own.pts >= 4) or own.pending or own.noWay or own.unconnected then return own end
  if a then
    local x, y, z, i = Crossing(own, cont, name, c, true)
    if not x then return own end
    local inside = CG.Walk(c, sx, sy, sz, x, y, z, md, zs, opts.noSwim)
    if inside == "pending" then
      own.pending = true
      return own
    end
    if not inside then return own end
    -- (the join's height the grid's floor there, not the Router's road's: Concat keeps the first of the two points,
    -- and a road's height a few yards off the floor made a step in the route's heights)
    local ih = inside.zs or inside.fz
    z = (ih and ih[#ih]) or z
    local rest = { pts = { x, y }, kinds = {}, zs = { z or false }, fz = { z or false } }
    for k = i + 1, #own.pts / 2 do
      rest.pts[#rest.pts + 1], rest.pts[#rest.pts + 2] = own.pts[2 * k - 1], own.pts[2 * k]
      rest.kinds[#rest.kinds + 1] = own.kinds[k - 1]
      local hh = own.zs or own.fz
      rest.zs[#rest.zs + 1] = hh and hh[k] or false
    end
    rest.fz = rest.zs
    CG.stats.spliced = CG.stats.spliced + 1
    return Concat(inside, rest, c.level ~= nil)
  end
  local x, y, z, i = Crossing(own, cont, name, c, false)
  if not x then return own end
  local inside = CG.Walk(c, x, y, z, tx, ty, tz, md, nil, opts.noSwim)
  if inside == "pending" then
    own.pending = true
    return own
  end
  if not inside then return own end
  local head = { pts = {}, kinds = {}, zs = {} }
  local hh = own.zs or own.fz
  for k = 1, i do
    head.pts[#head.pts + 1], head.pts[#head.pts + 2] = own.pts[2 * k - 1], own.pts[2 * k]
    if k > 1 then head.kinds[#head.kinds + 1] = own.kinds[k - 1] end
    head.zs[#head.zs + 1] = hh and hh[k] or false
  end
  head.pts[#head.pts + 1], head.pts[#head.pts + 2] = x, y
  head.kinds[#head.kinds + 1] = own.kinds[i]
  local ih = inside.zs or inside.fz
  head.zs[#head.zs + 1] = (ih and ih[1]) or z or false
  head.fz = head.zs
  CG.stats.spliced = CG.stats.spliced + 1
  local r = Concat(head, inside, c.level ~= nil)
  r.blocked = own.blocked
  return r
end

CG.Crossing = Crossing -- (the tests)

-- Whether a leg's start is where the player stands (their floor, CG.TrackFloor's, is its height).
CG.PLAYER_YD = 3
function CG.PlayerStart(cont, x, y)
  local t = CG.track
  return t ~= nil and t.level == cont and Dist(t.x, t.y, x, y) <= CG.PLAYER_YD
end

---------------------------------------------------------------------------------------------------- the player's floor
-- The height band (see the top): HeightBand.lua's since item 104 (1.4.1: the band for every floor followed, not only the
-- grid's; NPCs only that stand still, ns.NpcsStill). Its names kept here for the grid's own and the tests.
local HB = ns.HeightBand
CG.RANGE_SLACK, CG.WANDER_YD = HB.RANGE_SLACK, HB.WANDER_YD
CG.Band, CG.InBand = HB.Band, HB.InBand
function CG.Look(level, px, py) return HB.Look(level, px, py) end
local InBand = HB.InBand

-- The player's floor at (px, py) on `level`: the grid's surfaces there, those the grid walks to from the last ones
-- (CG.track.set) within the yards moved, then those in the band; one left: its height. `navZ`: the floor Nav followed
-- along the roads (the pick among several when one is near it). Nil when it can't tell.
CG.TRACK_EVERY = 0.2 -- seconds
CG.TRACK_STILL_EVERY = 2 -- (standing still on the very spot: its floors kept this long; Nav's own is the same)
CG.ROAD_ON_YD, CG.ROAD_OVER_GRID_Z = 2, 2 -- (Nav's hook: on a road this near, the grid's floor this far off it and no road there)
CG.TRACK_JUMP_YD = 40 -- moved this far: from scratch
CG.TRACK_REACH = 1.5 -- the grid's way from the last surfaces may be this many times the yards moved (and two cells)
-- (item 106, 1.4.1, SPF parity: a floor the grid has no way from to the new spot is held where it was last seen, not
-- dropped, up to HOLD_YD from there, unless the game gives evidence the player left it (Nav.FellSince, Nav.AtLift,
-- swimming started or stopped). Beside a street the grid's cell may hold only the ground under the city; dropping the
-- street there settled the floor on the ground. A held floor whose own floor stepped on (its root: the surface it was
-- followed from) isn't one of its own: dropped)
CG.HOLD_YD = 12
-- The floor followed is held (item 18, the coordinator 2026-11-24: Ironforge's Forge to the Hall of Thanes flipped
-- between a 100 yd and a 640 yd way as the start's floor was guessed again and again): the city's grid followed where
-- it has floors even outside the capital's outline (the Great Forge's edge: the track was dropped there, every route a
-- new guess); with the walk from the last floors finding none here, the floors near the one followed (FLOOR_Z) before
-- all of them; and of several, the one followed before.
-- Whether a lift of the city's grid (its baked lift links, kind 5) has an end within `r` of (px, py) on `level`
-- (Nav.AtLift: the floor may change there with no walk).
function CG.LiftNear(level, px, py, r)
  for nm, d in pairs(ns.CityGridData or {}) do
    if (d.level or d.cont) == level and px >= d.x0 - r and py >= d.y0 - r and px < d.x0 + d.w * d.cell + r
        and py < d.y0 + d.h * d.cell + r then
      local c = CG.CityNow(nm)
      if c and not c.liftEnds then
        c.liftEnds = {}
        for k = 1, c.nBaked or #c.links do
          local L = c.links[k]
          if L.kind == 5 and L.pts[1] then
            c.liftEnds[#c.liftEnds + 1] = L.pts[1]
            c.liftEnds[#c.liftEnds + 1] = L.pts[#L.pts]
          end
        end
      end
      for _, p in ipairs(c and c.liftEnds or {}) do
        if Dist(p[1], p[2], px, py) <= r then return true end
      end
    end
  end
  return false
end
CG.LIFT_ARRIVE_Z = 6 -- yards: a floor this near a lift car's arrival height is the one stepped onto
-- A patch of the grid's floor with no way out (1.4.9; a player's report on 1.4.8, Orgrimmar: from the Cleft of Shadow
-- no route came, "Working out the route..." the whole time, a faint straight line out to the zeppelin towers and the
-- frame rate down). Under the Cleft's floor (-17) the grid has the land under it too (-25), patches of about 1,100 and
-- 450 surfaces walked to from nowhere and walking nowhere. Where the Cleft's own floor has none in a cell (by its tunnel
-- from the Valley of Strength) the floor followed (CG.TrackFloor) took that land, the only floor there, and 1.4.8's
-- N.CityGridFloorAt kept it with no road near; every walk from it was no way, and the plan searched the whole continent
-- for another, each frame. Whether surface `s` (in cell `ci`) is on such a patch: its flood over the grid's steps and
-- links (drops too: a way out) ends within SEALED_MAX surfaces; and whether the patch is buried, BURIED_SHARE of its
-- surfaces or more under another floor of their cell (the land under a floor; not a room the bake left closed, nor a
-- spot stepped into one way). Not in a building's own grid, closed by design. Remembered for every surface the flood
-- reached.
CG.SEALED_MAX, CG.BURIED_SHARE, CG.BURIED_Z = 1500, 0.25, 3
-- (in a background job past its slice: a pause, CG.SealedLater's floods)
local function SealedPause()
  local R = ns.Router
  if R and R.SliceOver and R.SliceOver() then coroutine.yield() end
end
-- Whether CG.Sealed of the surfaces `here` (CG.SurfacesAt's) is still to be worked out, and in a frame of the game's:
-- then it's worked out in a background job, and true meanwhile (CG.TrackFloor: none picked yet, Nav's floor meanwhile).
-- The stutter sweep (2026-12-09): the floods of a fresh pick (into a city, after a jump) were 100-200 ms and 17-33 MB
-- of a frame in Orgrimmar on the slow client's clock. In a background job or the tests' way: false, worked out at once.
function CG.SealedLater(c, here, name)
  if not c or c.building then return false end -- (a building's: none flooded, CG.Sealed answers at once)
  local memo = c.sealedMemo
  local todo
  for _, f in ipairs(here) do
    if f.s and f.ci and not (memo and memo[f.s] ~= nil) then
      todo = todo or {}
      todo[#todo + 1] = f
    end
  end
  if not todo then return false end
  local R = ns.Router
  if not (R and R.Background and R.WARM and not R.SYNC_WALKS) or (ns.CanYield and ns.CanYield()) then return false end
  R.Background("citysealed:" .. tostring(name), function()
    for _, f in ipairs(todo) do CG.Sealed(c, f.s, f.ci) end
    return true
  end, nil, "now")
  return true
end
function CG.Sealed(c, s, ci)
  if not (c and s and ci) or c.building then return false, false end
  local memo, bmemo = c.sealedMemo, c.buriedMemo
  if not memo then
    memo, bmemo = {}, {}
    c.sealedMemo, c.buriedMemo = memo, bmemo
  end
  local v = memo[s]
  if v ~= nil then return v, bmemo[s] or false end
  local seen, open, qi, n, out = { [s] = ci }, { s, ci }, 1, 1, false
  local function Add(s2, c2)
    if seen[s2] or memo[s2] == true then return end -- (a patch known sealed: no way out through it)
    if memo[s2] == false then out = true return end -- (a floor known to go on: so does this one)
    seen[s2], n = c2, n + 1
    open[#open + 1], open[#open + 2] = s2, c2
    if n > CG.SEALED_MAX then out = true end
  end
  while open[qi] and not out do
    if qi % 128 == 1 then SealedPause() end
    local s1, c1 = open[qi], open[qi + 1]
    qi = qi + 2
    local i, j = floor(c1 / c.h), c1 % c.h
    for d = 1, 8 do
      local kk = Link(c, s1, d)
      if kk > 0 then Add(First(c, (i + DX[d]) * c.h + j + DY[d]) + kk - 1, (i + DX[d]) * c.h + j + DY[d]) end
    end
    for _, li in ipairs(c.out[s1] or {}) do
      local L = c.links[li]
      if L.bci then Add(L.b, L.bci) end
    end
    for _, li in ipairs(c.tout and c.tout[s1] or {}) do
      local L = c.links[li]
      if L.bci then Add(L.b, L.bci) end
    end
  end
  local sealed, buried = not out, false
  if sealed then
    local under, looked = 0, 0
    for s2, c2 in pairs(seen) do
      looked = looked + 1
      if looked % 128 == 0 then SealedPause() end
      local z2, f2 = Z(c, s2), First(c, c2)
      for k = 0, Count(c, c2) - 1 do
        local s3 = f2 + k
        if not seen[s3] and Z(c, s3) > z2 + CG.BURIED_Z then
          under = under + 1
          break
        end
      end
    end
    buried = under >= n * CG.BURIED_SHARE
  end
  for s2 in pairs(seen) do memo[s2], bmemo[s2] = sealed, buried end
  return sealed, buried
end
-- Whether surface `s` is on a buried patch with no way out (CG.Sealed): never the player's floor.
function CG.Buried(c, s, ci)
  local _, buried = CG.Sealed(c, s, ci)
  return buried
end
function CG.TrackFloor(level, px, py, navZ)
  local name = CG.GridCityAt(level, px, py)
  local t = CG.track
  if not name and ns.CityGridData then
    -- (a city's grid box with its floors round the spot, SurfacesAt's as the following below: the Great Forge's edge,
    -- its own 3 yd cell bare, the hall's floor a cell off)
    for nm, d in pairs(ns.CityGridData) do
      if (d.level or d.cont) == level and px >= d.x0 and py >= d.y0 and px < d.x0 + d.w * d.cell
          and py < d.y0 + d.h * d.cell then
        local c0 = CG.CityNow(nm)
        if c0 and (CG.SurfacesAt(c0, px, py)[1] or (t and t.name == nm and t.level == level)) then name = nm break end
      end
    end
  end
  -- (1.4.2, item 119 step 5: inside one of the open world's buildings with a grid of its own (BuildingGrid.lua; the
  -- game says indoors), its floors followed the same way: in its frame, its heights the placement's z more)
  local c, fx, fy, zoff
  if not name then
    local BGm = ns.BuildingGrid
    local N0 = ns.Nav
    if BGm and BGm.Under and N0 and N0.Indoors and N0.Indoors() == true then
      local keep = t and t.place and t.level == level and t.place or nil
      local p, bc, _ci, lx, ly = BGm.Under(level, px, py, keep)
      if p then name, c, fx, fy, zoff = bc.name, bc, lx, ly, p.z end
    end
  end
  if not name then
    CG.track = nil
    return nil
  end
  local now = GetTime()
  if t and t.name == name and t.x == px and t.y == py and now - t.at < CG.TRACK_EVERY then return t.z end
  -- (standing still on the very spot: the same floors, kept TRACK_STILL_EVERY, as Nav's own (N.TRACK_STILL_EVERY); a
  -- fall, a swim or a planned drop's landing since looks again at once. In Undercity with the floor not clear, this walk
  -- and the band after it ran on every look of the arrow's and the map's, standing still: about 1 ms and 230 KB each on
  -- the slow client's clock, a few times a second, the garbage collector's sweeps after. Item 1412-stutter)
  if t and t.name == name and t.level == level and t.x == px and t.y == py and now >= t.at
      and now - (t.look or t.at) < CG.TRACK_STILL_EVERY then
    local N0 = ns.Nav
    local swim = N0 and N0.Swimming and N0.Swimming() or false
    if (t.swam or false) == swim and not (N0 and N0.FellSince and N0.FellSince(t.at))
        and not (N0 and N0.LandedZ and N0.LandedZ(level, px, py)) then
      t.at = now
      return t.z
    end
  end
  c = c or CG.CityNow(name)
  if not c then return nil end -- (its grid being read in the background: the Router's floor meanwhile)
  fx, fy, zoff = fx or px, fy or py, zoff or 0
  local function Z(c_, s) return CG.Z(c_, s) + zoff end
  local here = CG.SurfacesAt(c, fx, fy)
  if not here[1] then
    -- (no floor of the grid here, a bare stretch (round the Great Forge's pit): the floor followed held, its surfaces
    -- kept to walk on from when there are floors again)
    if t and t.name == name and (t.z or t.pick) then return t.z or t.pick end
    CG.track = { name = name, level = level, x = px, y = py, at = now, set = {}, n = 0, c = c.building and c or nil,
      place = c.building and c.place or nil, zoff = zoff }
    return nil
  end
  local N = ns.Nav
  local set, roots, held = {}, {}, {}
  local moved = t and t.name == name and Dist(t.x, t.y, px, py)
  local follow = moved and moved <= CG.TRACK_JUMP_YD and t.set and true or false
  -- (item 106: the game's evidence the floor changed with no walk on the grid: a fall, a lift, into or out of water)
  local swim = N and N.Swimming and N.Swimming() or false
  local fell = follow and N and N.FellSince and N.FellSince(t.at) or false
  local lift = follow and N and N.AtLift and N.AtLift(level, px, py) or false
  local evidence = fell or lift or (follow and (t.swam or false) ~= swim)
  local prev = t and t.name == name and (t.z or t.pick) or nil
  -- (into a building's grid fresh: from the floor followed outside (Nav's, the land's), never a guess: its grid has
  -- no land, so under a balcony the only surface of a cell may be the floor over the player)
  if not prev and c.building then prev = navZ or (N and N.FollowedZ and N.FollowedZ(level)) or nil end
  if follow and (next(t.set) or next(t.held or {})) then
    -- (the grid's way from the last surfaces, within the yards moved; a held one's from where it was last seen)
    local want = {}
    for _, f in ipairs(here) do want[f.s] = f end
    local far = moved
    for _, h in pairs(t.held or {}) do far = max(far, Dist(h.x, h.y, px, py)) end
    local reach = far * CG.TRACK_REACH + 2 * c.cell + 1
    -- (item 281, Kooki3z 2026-12-10, "heavy stuttering" walking a route in Orgrimmar: this walk runs on each step the
    -- floor is followed, a few times a second, and with a floor held its reach grew to some 400 surfaces, 26 ms on the
    -- slow client's clock. The same walk in the same order, cheaper: a surface's four link bytes read at once, not a
    -- call a direction (Link), and the queue in two lists, not a table a surface)
    local dist, root, openS, openC, nOpen = {}, {}, {}, {}, 0
    local tr = t.roots or {}
    for s, ci in pairs(t.set) do
      dist[s] = 0 root[s] = tr[s] or s
      nOpen = nOpen + 1
      openS[nOpen], openC[nOpen] = s, ci
    end
    for s, h in pairs(t.held or {}) do
      if not dist[s] then
        dist[s] = 0 root[s] = h.root
        nOpen = nOpen + 1
        openS[nOpen], openC[nOpen] = s, h.ci
      end
    end
    local stepped = {} -- (the roots with a way here)
    local qi = 1
    local str, ch, cell, diag, links, outs = c.s, c.h, c.cell, c.cell * 1.4142, c.links, c.out
    local kks = {}
    while qi <= nOpen do
      local s, ci = openS[qi], openC[qi]
      qi = qi + 1
      if want[s] then
        set[s], roots[s] = ci, root[s]
        stepped[root[s]] = true
      end
      local i, j = floor(ci / ch), ci % ch
      local p = s * SURF
      local b1, b2, b3, b4 = byte(str, p + 4, p + 7)
      local v1, v2, v3, v4 = DEC[b1], DEC[b2], DEC[b3], DEC[b4]
      kks[1], kks[2], kks[3], kks[4] = floor(v1 / 8), v1 % 8, floor(v2 / 8), v2 % 8
      kks[5], kks[6], kks[7], kks[8] = floor(v3 / 8), v3 % 8, floor(v4 / 8), v4 % 8
      local ds, rs = dist[s], root[s]
      for d = 1, 8 do
        local kk = kks[d]
        if kk > 0 then
          local nd = ds + (d > 4 and diag or cell)
          if nd <= reach then
            local nci = (i + DX[d]) * ch + j + DY[d]
            local s2 = First(c, nci) + kk - 1
            local d2 = dist[s2]
            if not d2 or nd < d2 then
              dist[s2], root[s2] = nd, rs
              nOpen = nOpen + 1
              openS[nOpen], openC[nOpen] = s2, nci
            end
          end
        end
      end
      local o = outs[s]
      if o then
        for k = 1, #o do
          local L = links[o[k]]
          local nd = ds + L.cost
          if L.bci and nd <= reach and (not dist[L.b] or nd < dist[L.b]) then
            dist[L.b], root[L.b] = nd, rs
            nOpen = nOpen + 1
            openS[nOpen], openC[nOpen] = L.b, L.bci
          end
        end
      end
      if qi > 5000 then break end
    end
    -- (item 106: the last floors with no way here, on a floor of their own, held where they were last seen; no evidence)
    if not evidence then
      local function Hold(s, h)
        if stepped[h.root] or held[s] or Dist(h.x, h.y, px, py) > CG.HOLD_YD then return end
        for s2 in pairs(set) do
          if abs(Z(c, s2) - h.z) <= CG.FLOOR_Z then return end -- (its floor stepped on from another: the same floor)
        end
        held[s] = h
      end
      for s, ci in pairs(t.set) do Hold(s, { ci = ci, z = Z(c, s), x = t.x, y = t.y, root = tr[s] or s }) end
      for s, h in pairs(t.held or {}) do Hold(s, h) end
    end
  end
  if lift then
    -- (at a lift: any of its landings, every floor here)
    for _, f in ipairs(here) do
      if not set[f.s] then set[f.s], roots[f.s] = f.ci, f.s end
    end
  end
  -- (a fresh pick below asks which floors here have no way out, CG.Sealed: worked out in the background first in the game)
  if not next(set) and not next(held) and (prev or not c.building) and CG.SealedLater(c, here, name) then return nil end
  if not next(set) and not next(held) and prev then
    -- (no way here from the last floors: after a fall, the floors under the one followed; else the floors near it)
    -- (never the land under a floor with no way out, CG.Buried, in these two: a floor with no way here from the last)
    for _, f in ipairs(here) do
      local dz = Z(c, f.s) - prev
      if ((fell and dz < -CG.FLOOR_Z) or (not fell and abs(dz) <= CG.FLOOR_Z)) and not CG.Buried(c, f.s, f.ci) then
        set[f.s], roots[f.s] = f.ci, f.s
      end
    end
  end
  if not next(set) and not next(held) and not c.building then
    for _, f in ipairs(here) do
      if not CG.Buried(c, f.s, f.ci) then set[f.s], roots[f.s] = f.ci, f.s end
    end
  end
  -- (the band, when there's a reading: the held floors too; HeightBand.Here's, with a landing's and the place name's
  -- evidence, item 135d)
  local band = CG.Band(CG.Look(level, px, py), px, py)
  if HB.WithExtras then band = HB.WithExtras(band, level, px, py) end
  local inBand, cut = {}, false
  for s, ci in pairs(set) do
    if InBand(band, Z(c, s), 1) then inBand[s] = ci else cut = true end
  end
  local heldIn = {}
  for s, h in pairs(held) do
    if InBand(band, h.z, 1) then heldIn[s] = h else cut = true end
  end
  if next(inBand) or next(heldIn) then set, held = inBand, heldIn else cut = false end
  -- (1.4.11: just landed from a planned drop, Nav.LandedZ: its landing's floor, the surface here nearest it)
  local landZ = N and N.LandedZ and N.LandedZ(level, px, py)
  if landZ then
    local ls, lci, ld
    for _, f in ipairs(here) do
      local dz = abs(Z(c, f.s) - landZ)
      if dz <= ((N and N.LAND_FLOOR_Z) or 3) and (not ld or dz < ld) then ls, lci, ld = f.s, f.ci, dz end
    end
    if ls then
      set, held, cut = { [ls] = lci }, {}, false
      roots[ls] = roots[ls] or ls
    end
  end
  local n, only = 0, nil
  for s in pairs(set) do n, only = n + 1, s end
  local z
  if n == 1 and not next(held) then
    z = Z(c, only)
  elseif n == 0 and next(held) then
    -- (only held floors: the floor followed kept while they're one floor)
    local lo, hi, near, nd
    for _, h in pairs(held) do
      lo, hi = min(lo or h.z, h.z), max(hi or h.z, h.z)
      local d = prev and abs(h.z - prev) or 0
      if not nd or d < nd then near, nd = h.z, d end
    end
    if hi - lo <= CG.FLOOR_Z then z = near end
  end
  -- (off a lift car: the floor it arrives at, its bottom down in Undercity, its top up in the ruins; not the floor
  -- followed before the ride, nor the ring under the lift's exit. Kooki3z 2026-12-01: "when getting off the lift at UC,
  -- the route to an npc is on the wrong floor until walking out to the upper floor's ring")
  -- (and arrived on this level by it: no floor followed here yet, at a lift's shaft)
  local LTm = ns.Lifts
  local car = (lift or not follow) and not z and next(set) and LTm and LTm.CarAt
    and LTm.CarAt(level, px, py, (N and N.LIFT_EVIDENCE_YD) or 10) or nil
  if car then
    -- (a city's lift only, Undercity's: the level says which end. Thunder Bluff's ends are one level, and walking past a
    -- shaft up top isn't a ride down)
    if car.lo and car.hi and car.city ~= nil then
      local az = (car.city ~= nil and level == car.city) and car.lo or car.hi
      local best
      for s2 in pairs(set) do
        local dz = abs(Z(c, s2) - az)
        if dz <= CG.LIFT_ARRIVE_Z and (not best or dz < best) then best, z = dz, Z(c, s2) end
      end
    end
  end
  if z and cut then HB.NotePick(z, "city grid") end
  local pick = z
  if not pick and prev then
    local best
    for s2 in pairs(set) do
      local dz = abs(Z(c, s2) - prev)
      if dz <= CG.FLOOR_Z and (not best or dz < best) then best, pick = dz, Z(c, s2) end
    end
    for _, h in pairs(held) do
      local dz = abs(h.z - prev)
      if dz <= CG.FLOOR_Z and (not best or dz < best) then best, pick = dz, h.z end
    end
  end
  if not pick and navZ then
    local best
    for s in pairs(set) do
      local dz = abs(Z(c, s) - navZ)
      if dz <= CG.FLOOR_Z and (not best or dz < best) then best, pick = dz, Z(c, s) end
    end
  end
  CG.track = { name = name, level = level, x = px, y = py, at = now, look = now, set = set, roots = roots, held = held,
    n = n, z = z,
    pick = pick, band = band, swam = swim, readings = #HB.readings, c = c.building and c or nil,
    place = c.building and c.place or nil, zoff = zoff }
  return z
end

-- The player's floor for a leg starting where they stand: CG.TrackFloor's, else its pick by Nav's floor.
function CG.PlayerFloorZ(level, x, y)
  local t = CG.track
  if not (t and t.level == level and Dist(t.x, t.y, x, y) <= CG.PLAYER_YD) then return nil end
  return t.z or t.pick
end
-- The floors the player may be on, for a leg starting where they stand with no floor picked (item 106: the walk starts
-- from each of them and keeps the cheapest, CG.Ends): CG.TrackFloor's candidates' heights, else nil.
function CG.PlayerFloorZs(level, x, y)
  local t = CG.track
  if not (t and t.level == level and not (t.z or t.pick) and Dist(t.x, t.y, x, y) <= CG.PLAYER_YD and t.set) then
    return nil
  end
  local c = t.c or CG.City(t.name)
  if not c then return nil end
  local zs = {}
  for s in pairs(t.set) do zs[#zs + 1] = Z(c, s) + (t.zoff or 0) end
  for _, h in pairs(t.held or {}) do zs[#zs + 1] = h.z end
  if not zs[1] then return nil end
  table.sort(zs)
  return zs
end

-- Nav's floor following, with the grid's: N.TrackCityZ's answer, or the grid's floor when it knows it (and Nav's
-- followed floor set to it).
function CG.HookNav()
  local N = ns.Nav
  if not N or CG.hooked or not N.TrackCityZ then return end
  CG.hooked = true
  local own = N.TrackCityZ
  N.TrackCityZ = function(level, px, py)
    local z = own(level, px, py)
    if not CG.On() or not px then return z end
    -- (on a flight: nothing followed, the Router's own rule; the grid's floor under the wind rider was the streets',
    -- kept on landing up on Orgrimmar's tower)
    if UnitOnTaxi and UnitOnTaxi("player") then return z end
    -- (a floor told (Nav.AnchorFloor: an NPC's window, the player's own) kept near where it was told)
    if N.TrackAnchored and N.TrackAnchored(level) then return z end
    local ok, gz = pcall(CG.TrackFloor, level, px, py, z)
    -- (standing on a road at the floor followed along the roads, none at the grid's: the road's. 1.4.3, Kooki3z
    -- 2026-11-28 by the Hall of Legends, Orgrimmar: where the grid's cells hold only a surface a few yards under the road
    -- (the way down to the Cleft of Shadow), the grid's floor slid down it half a yard a step, onto the floor under the
    -- road where the floors stack, and the route was worked out again from down there: "losing my height")
    if ok and gz and z and abs(gz - z) > CG.ROAD_OVER_GRID_Z and ns.Router.HeightsNear then
      local onRoad, onGrid = false, false
      for _, h in ipairs(ns.Router.HeightsNear(level, px, py, CG.ROAD_ON_YD) or {}) do
        if abs(h.z - z) <= 1 then onRoad = true end
        if abs(h.z - gz) <= CG.ROAD_OVER_GRID_Z then onGrid = true end
      end
      if onRoad and not onGrid then
        CG.track = nil -- (followed again from the road's floor)
        CG.UpdateDebug()
        return z
      end
    end
    if ok and gz then
      if not z or abs(gz - z) > 1 then N.SetTrackForTests(level, px, py, gz) end
      CG.UpdateDebug()
      return gz
    end
    CG.UpdateDebug()
    return z
  end
end

---------------------------------------------------------------------------------------------------- testing aids
-- What the floor estimate says now: lines for /agps floor.
function CG.FloorReport()
  local x, y, cont = ns.Geo.PlayerWorld()
  local N = ns.Nav
  local level = cont and N.PlayerLevel and N.PlayerLevel(cont) or cont
  local lines = {}
  local name = CG.CityFor(level, x, y)
  if not name then
    lines[1] = "city grid: not in a city with a grid here (the six capitals)"
    return lines
  end
  local navZ = N.FollowedZ and N.FollowedZ(level)
  CG.track = nil -- (from scratch: the band and the surfaces here only)
  local readings = CG.Look(level, x, y)
  local band = CG.Band(readings, x, y)
  local c = CG.City(name)
  local here = CG.SurfacesAt(c, x, y)
  lines[#lines + 1] = string.format("city grid: %s, at %.1f, %.1f; floors here: %d", name, x, y, #here)
  for _, f in ipairs(here) do
    lines[#lines + 1] = string.format("  floor %.1f%s", f.z, InBand(band, f.z, 1) and (band and "  (in the band)" or "") or "  (out of the band)")
  end
  for _, rd in ipairs(readings) do
    lines[#lines + 1] = string.format("  %s (%s): %s %s %.1f yd, %.1f yd across, at %.1f", tostring(rd.npc), rd.unit,
      rd.src, rd.inside and "in" or "out of", rd.r, Dist(rd.x, rd.y, x, y), rd.z)
  end
  if band then
    local parts = {}
    for _, iv in ipairs(band) do parts[#parts + 1] = string.format("%.1f to %.1f", iv[1], iv[2]) end
    lines[#lines + 1] = "  band: " .. (parts[1] and table.concat(parts, ", ") or "none (the readings disagree)")
  else
    lines[#lines + 1] = "  band: no reading (target, mouse over or face an NPC that stands still nearby)"
  end
  local z = CG.TrackFloor(level, x, y, navZ)
  lines[#lines + 1] = string.format("  floor picked: %s (followed along the roads: %s)", z and string.format("%.1f", z) or "can't tell",
    navZ and string.format("%.1f", navZ) or "none")
  return lines
end

-- The small line on the map while the option is on: the floor estimate.
function CG.UpdateDebug()
  local f = _G.AzerothGPSFrame
  if not (f and f.CreateFontString) then return end
  local fs = CG.debugText
  if not fs then
    fs = f:CreateFontString(nil, "OVERLAY", "GameFontHighlightSmall")
    fs:SetPoint("BOTTOMLEFT", f, "BOTTOMLEFT", 6, 6)
    CG.debugText = fs
  end
  local t = CG.track
  if not (CG.On() and t) then
    fs:SetText("")
    return
  end
  local z = t.z or t.pick
  fs:SetText(string.format("grid: %s floors %d%s, band %s", z and string.format("%.0f", z) or "?", t.n or 0,
    t.z and "" or " (guess)", t.band and (t.band[1] and string.format("%.0f-%.0f", t.band[1][1], t.band[#t.band][2]) or "x") or "-"))
end

function CG.Set(on)
  ns.settings.gps.cityGrid = on and true or false
  CG.routes, CG.order, CG.track = {}, {}, nil
  CG.stats = { grid = 0, spliced = 0, own = 0, pending = 0, searches = 0, nodes = 0, ms = 0 }
  local N = ns.Nav
  if N and N.Invalidate then N.Invalidate(true, true) end
  CG.UpdateDebug()
end

function CG.Slash(a, b)
  if a == "floor" then
    for _, line in ipairs(CG.FloorReport()) do ns.Print(line) end
    return
  end
  do -- (debug: its stats; no switch for players since item 74)
    local s = CG.stats
    ns.Print(string.format("city grid %s: legs on the grid %d, cut in at a gate %d, the Router's own %d, searched %d (%d nodes, %.0f ms), waited %d",
      CG.On() and "on" or "off", s.grid, s.spliced, s.own, s.searches, s.nodes, s.ms, s.pending))
  end
end

-- (for the world grid, WorldGrid.lua: a leg with one end in a capital)
CG.Crossing, CG.Concat = Crossing, Concat

CG.HookNav()
