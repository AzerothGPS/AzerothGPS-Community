-- The player's floor from their trail (1.4.11; Kooki3z 2026-12-11, "will fix a lot of the route flipping"). The game
-- gives no height (UnitPosition's z is always 0), so where floors stack (a capital's walkways, a building's stories, a
-- cave's passages over passages, the world grid's stacked cells) the floor is a guess: the height band (HeightBand.lua,
-- range checks to NPCs standing still), the floor followed along the roads and the grids (Nav.TrackGridZ,
-- CityGrid's CG.TrackFloor). Those follow from one look to the next; after a login, a /reload or a teleport there's
-- nothing to follow from, and a band at its edge can say one floor, then the other.
-- Here the last TF.N spots the player was seen at, TF.STEP_YD apart, are kept (cheap: a few numbers each), and where
-- the world grid's floors stack indoors (caves, halls under the ground) the walk is played back on each floor: from the
-- floor at the player's spot, back along the trail cell by cell by the grid's own links (a wall or a gap between two
-- cells has none), never up a climb the player couldn't make (TF.MAX_CLIMB_Z a cell). The floor the walk stays on the
-- longest, by TF.MARGIN_YD or more and at least TF.AGREE_YD, is the floor walked on. Only a tie-breaker and a
-- stabilizer (Nav.TrackGridZ): a fall, a lift, the water go first, as ever; a floor changed with no evidence is kept
-- back while the trail stays on the floor followed, and the trail on another floor is taken only once it has held
-- TF.SWITCH_YD of walking (TF.Challenge).
-- Not the city grid (its 3 yd cells miss a ramp's or a ledge's links, and the floor under them runs on unbroken:
-- Orgrimmar's Wind Rider ramp and its bank ledge, the Cleft of Shadow under both), nor out on the land (a bridge's
-- deck is joined less than the water under it): there CityGrid's own following by its links, as before.
local _, ns = ...
local TF = {}
ns.TrailFloor = TF

local floor, abs, sqrt = math.floor, math.abs, math.sqrt

TF.ON = true
TF.N = 32 -- spots kept
TF.STEP_YD = 2.5 -- a spot kept every this many yards walked
TF.JUMP_YD = 40 -- moved this far at a stroke (a teleport, a hearth): the trail started again
TF.GAP_YD = 15 -- moved this far since the last look (a short teleport, a blink, a knock-back): started again too
TF.AGREE_YD = 8 -- the floor picked: the walk stays on it this far back at least ...
TF.MARGIN_YD = 5 -- ... and this much further than on any other floor
TF.SWITCH_YD = 6 -- a floor changed with no evidence: walked this far with the change before it's taken
TF.MAX_CLIMB_Z = 3 -- yards up from one cell to the next, or a cell's width when more: more is no walk (a drop down is)
TF.SAME_Z = 3 -- (a change asked for again within this of the last: the same floor, a slope's)
TF.SPLIT_Z = 1.5 -- (a cell's surfaces this near in height: one floor, split by a wall's corner in the cell)
TF.MAX_CELLS = 8 -- cells stepped between two spots of the trail at most (more: the trail is broken there)

local DX = { 1, 0, -1, 0, 1, -1, -1, 1 }
local DY = { 0, 1, 0, -1, 1, 1, -1, -1 }
local OPP = { 3, 4, 1, 2, 7, 8, 5, 6 }
local DIR = {} -- DIR[ix][iy]: the direction d stepping (ix, iy)
for d = 1, 8 do
  DIR[DX[d]] = DIR[DX[d]] or {}
  DIR[DX[d]][DY[d]] = d
end

TF.stats = { notes = 0, replays = 0, picks = 0, holds = 0, cells = 0 }

---------------------------------------------------------------------------------------------------- the trail
local trail = { n = 0 }
TF.trail = trail
TF.gen = 0 -- (the trail's: one more each time it starts again)
function TF.Reset()
  trail = { n = 0 }
  TF.trail = trail
  TF.pending, TF.last = {}, {}
  TF.gen = TF.gen + 1
end
TF.pending, TF.last = {}, {}
-- The floor followed (`kind`: "grid") at height z on `level`, kept while the trail goes on unbroken: the floor
-- known before when the tracker itself started again (its last look a while ago: a route's job, the map closed).
function TF.Remember(kind, level, z, px, py)
  if z then TF.last[kind] = { z = z, level = level, gen = TF.gen, at = GetTime(), x = px, y = py } end
end
-- (only near where it was followed: within the trail's own length, TF.N spots TF.STEP_YD apart)
function TF.Last(kind, level, px, py)
  local l = TF.last[kind]
  if l and l.level == level and l.gen == TF.gen and trail.n >= 1 and px
      and (px - l.x) ^ 2 + (py - l.y) ^ 2 <= (TF.N * TF.STEP_YD) ^ 2 then
    return l.z, l.at
  end
  return nil
end

-- The player seen at (px, py) on `level`: kept when TF.STEP_YD or more from the last spot kept. A level changed, a
-- jump of TF.JUMP_YD or more, a flight: started again.
function TF.Note(level, px, py)
  if not (level and px and py) then return end
  -- (from the last look, kept or not: a step this long wasn't walked, and the trail before it says nothing here)
  local seen = TF.seen
  TF.seen = { px, py }
  if seen and trail.n > 0 and (px - seen[1]) ^ 2 + (py - seen[2]) ^ 2 > TF.GAP_YD ^ 2 then TF.Reset() end
  if UnitOnTaxi and UnitOnTaxi("player") then
    if trail.n > 0 then TF.Reset() end
    return
  end
  local n = trail.n
  if n > 0 then
    if trail.level ~= level then
      TF.Reset()
      n = 0
    else
      local last = trail[n]
      local d2 = (px - last[1]) ^ 2 + (py - last[2]) ^ 2
      if d2 > TF.JUMP_YD ^ 2 then
        TF.Reset()
        n = 0
      elseif d2 < TF.STEP_YD ^ 2 then
        return
      end
    end
  end
  trail.level = level
  if n >= TF.N then
    -- (the oldest dropped: shifted down in place, TF.N numbers pairs)
    for k = 1, n - 1 do trail[k] = trail[k + 1] end
    trail[n] = { px, py }
  else
    trail[n + 1] = { px, py }
    trail.n = n + 1
  end
  TF.stats.notes = TF.stats.notes + 1
end

-- The yards of trail kept on `level` (the tests, /agps floor).
function TF.Length(level)
  if trail.n < 2 or (level and trail.level ~= level) then return 0 end
  local yd = 0
  for k = 2, trail.n do
    yd = yd + sqrt((trail[k][1] - trail[k - 1][1]) ^ 2 + (trail[k][2] - trail[k - 1][2]) ^ 2)
  end
  return yd
end

---------------------------------------------------------------------------------------------------- the replay
-- A grid's walk for the replay, `g`: g.IJ(x, y) -> the cell's column and row of a spot; g.Next(node, d, out, seen) ->
-- adds to list `out` the nodes of the next cell in direction d joined to `node` (walked from them onto it by their link,
-- or onto them by its), each once (`seen`, by g.Key); returns false when that cell's tile isn't read yet (unknown).

-- The nodes `nodes` in cell (gi, gj) walked to cell (ti, tj) by the links, the diagonal first; every way kept (two
-- surfaces of a cell at about one height: the walk on from either), at most TF.MAX_CELLS cells. The nodes there (an
-- empty list: no way), or false when the grid there isn't read yet.
local function Walk(g, nodes, gi, gj, ti, tj)
  local steps = 0
  while gi ~= ti or gj ~= tj do
    steps = steps + 1
    if steps > TF.MAX_CELLS then return {} end
    local ix = ti > gi and 1 or ti < gi and -1 or 0
    local iy = tj > gj and 1 or tj < gj and -1 or 0
    local out, seen, known = {}, {}, true
    for _, nd in ipairs(nodes) do
      if g.Next(nd, DIR[ix][iy], out, seen) == false then known = false end
      TF.stats.cells = TF.stats.cells + 1
    end
    if not out[1] and ix ~= 0 and iy ~= 0 then
      -- (a diagonal with no link of its own: round by its two sides, either way)
      for _, first in ipairs({ { ix, 0, 0, iy }, { 0, iy, ix, 0 } }) do
        local mid, ms = {}, {}
        for _, nd in ipairs(nodes) do
          if g.Next(nd, DIR[first[1]][first[2]], mid, ms) == false then known = false end
        end
        for _, nd in ipairs(mid) do
          if g.Next(nd, DIR[first[3]][first[4]], out, seen) == false then known = false end
        end
        TF.stats.cells = TF.stats.cells + #nodes + #mid
      end
    end
    if not out[1] then return known and out or false end
    nodes, gi, gj = out, gi + ix, gj + iy
  end
  return nodes
end

-- The yards of the trail walked back from `node` (the player's spot (px, py), on one floor) on grid `g`, and whether
-- the walk went all the way back (or to where the grid isn't read yet: as far as can be told).
function TF.Replay(g, node, px, py)
  TF.stats.replays = TF.stats.replays + 1
  local gi, gj = g.IJ(px, py)
  local nodes = { node }
  local yd, lx, ly = 0, px, py
  for k = trail.n, 1, -1 do
    local p = trail[k]
    local d = sqrt((p[1] - lx) ^ 2 + (p[2] - ly) ^ 2)
    if d >= 0.5 then
      local ti, tj = g.IJ(p[1], p[2])
      local n2 = Walk(g, nodes, gi, gj, ti, tj)
      if not (n2 and n2[1]) then return yd, n2 == false end
      nodes, gi, gj = n2, ti, tj
      yd, lx, ly = yd + d, p[1], p[2]
    end
  end
  return yd, true
end

-- Of `scores` (yards walked back on each floor), the one the walk stays on: its index, else nil (none far enough, or
-- another as far within TF.MARGIN_YD).
function TF.Winner(scores)
  local best, bi
  for i, s in ipairs(scores) do
    if not best or s > best then best, bi = s, i end
  end
  if not best or best < TF.AGREE_YD then return nil end
  for i, s in ipairs(scores) do
    if i ~= bi and s > best - TF.MARGIN_YD then return nil end
  end
  return bi
end

---------------------------------------------------------------------------------------------------- the grids
-- The world grid's (WorldGrid.lua): its tiles decoded already only, none decoded here (the status updates' frame).
-- A node: { key, ci, s, t }.
function TF.WorldGrid(c)
  local WG = ns.WorldGrid
  local Link, First, Count, Z, Step = WG.Link, WG.First, WG.Count, WG.Z, WG.Step
  local cell = c.cell
  local climb = math.max(TF.MAX_CLIMB_Z, cell)
  local g = {}
  function g.IJ(x, y) return floor(x / cell), floor(y / cell) end
  function g.Z(nd) return Z(c, nd[4], nd[3]) end
  function g.Next(nd, d, out, seen)
    local key, ci, s, t = nd[1], nd[2], nd[3], nd[4]
    local nkey, nci = Step(c, key, ci, d)
    if not nkey then return nil end
    local nt = c.tiles and c.tiles[nkey]
    if not nt then return false end
    local z, f = Z(c, t, s), First(nt, nci)
    local mine, k = s - First(t, ci) + 1, Link(t, s, d)
    for q = 0, Count(nt, nci) - 1 do
      local s2 = f + q
      local id = nkey .. ":" .. s2
      if (q + 1 == k or Link(nt, s2, OPP[d]) == mine) and not seen[id] and z - Z(c, nt, s2) <= climb then
        seen[id] = true
        out[#out + 1] = { nkey, nci, s2, nt }
        -- (and the cell's other surfaces at about its height: one floor split by the cell's corner of a wall)
        local z2 = Z(c, nt, s2)
        for q2 = 0, Count(nt, nci) - 1 do
          local s3 = f + q2
          local id3 = nkey .. ":" .. s3
          if not seen[id3] and abs(Z(c, nt, s3) - z2) <= TF.SPLIT_Z then
            seen[id3] = true
            out[#out + 1] = { nkey, nci, s3, nt }
          end
        end
      end
    end
    return true
  end
  return g
end

---------------------------------------------------------------------------------------------------- the picks
-- The yards walked back on each of `nodes` (the surfaces at the player's spot, one a floor) on grid `g`.
local function Scores(g, nodes, px, py)
  local scores = {}
  for i, nd in ipairs(nodes) do
    local ok, yd = pcall(TF.Replay, g, nd, px, py)
    scores[i] = ok and yd or 0
  end
  return scores
end
TF.Scores = Scores

-- The world grid's floors at (px, py) on `level` and the one the trail walked on: of surfaces `ss` (WG.SurfacesAt's,
-- the band's cut), one a floor (those within `step` of each other one floor: the nearest the spot's own cell's first),
-- each { z, key, ci, s, t } on a tile decoded already. Returns the winner's height (nil: none) and the floors. Worked
-- out again only when the trail has a new spot or the player moved a cell.
local memo = {}
function TF.WorldWinner(c, level, px, py, ss, step)
  if not (TF.ON and c and ss and ss[2] and trail.n >= 2 and trail.level == level) then return nil end
  local floors = {}
  for _, e in ipairs(ss) do
    local t = c.tiles and c.tiles[e.key]
    local same = false
    for _, f in ipairs(floors) do if abs(f.z - e.z) <= step then same = true break end end
    if t and not same then floors[#floors + 1] = { z = e.z, key = e.key, ci = e.ci, s = e.s, t = t } end
  end
  if not floors[2] then return nil, floors end
  local cx, cy = floor(px / c.cell), floor(py / c.cell)
  local k = {}
  for _, f in ipairs(floors) do k[#k + 1] = f.key .. ":" .. f.s end
  local key = table.concat(k, ",")
  if not (memo.c == c and memo.n == TF.stats.notes and memo.cx == cx and memo.cy == cy) then
    memo = { c = c, n = TF.stats.notes, cx = cx, cy = cy, wins = {} }
  end
  local m = memo.wins[key]
  if m ~= nil then return m or nil, floors end
  local nodes = {}
  for i, f in ipairs(floors) do nodes[i] = { f.key, f.ci, f.s, f.t } end
  local i = TF.Winner(Scores(TF.WorldGrid(c), nodes, px, py))
  local win = i and floors[i].z or nil
  if win then TF.stats.picks = TF.stats.picks + 1 end
  memo.wins[key] = win or false
  return win, floors
end

-- A floor change with no evidence (`kind`: "grid"): from `cur` to `new` at (px, py), taken once it has been
-- asked for over TF.SWITCH_YD walked (the trail agreeing for a short way, not one look); `cur` till then.
function TF.Challenge(kind, cur, new, px, py)
  local p = TF.pending[kind]
  if not (p and abs(p.z - new) <= TF.SAME_Z) then
    p = { z = new, x = px, y = py }
    TF.pending[kind] = p
  end
  p.z = new
  if (px - p.x) ^ 2 + (py - p.y) ^ 2 >= TF.SWITCH_YD ^ 2 then
    TF.pending[kind] = nil
    return new
  end
  TF.stats.holds = TF.stats.holds + 1
  return cur
end
-- The floor followed kept (no change pending).
function TF.Settled(kind) TF.pending[kind] = nil end
