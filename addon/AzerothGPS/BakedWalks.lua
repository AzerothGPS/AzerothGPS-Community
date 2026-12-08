-- Baked walks (1.4.10, the ideas page's #9; the idea from Shortest Path Forever, GPL-3, our own code and data): the
-- walks between the trip planner's fixed places (flight masters, docks, the tram's and the teleporters' ends, the
-- dungeons' ways in), routed at build time by the addon's own router (`agps walk-bake`, app/azerothgps/walkbake.py: the
-- world grid and the capitals' grids, as a level 60 player of each faction with the default options walks them) and
-- shipped as numbers in Data/Walks.lua: each walk's yards, the extra its swims and blocked ground cost, its yards in
-- water, its yards in each zone and its yards within reach of each of the other faction's towns (the towns at its own
-- ends left out, as the router leaves them).
-- N.Plan weighs a walk between two such places by these, reweighted for the player now (the zones too high counted
-- extra, the other faction's guards when they're avoided, the swims at the player's own swim weight) with no search:
-- before, it was the straight line's yards times WALK_FACTOR, which said little round a lake or over a mountain. A walk
-- the bake found no way for on foot isn't planned at all. Read at the first plan that needs a continent's (never at
-- login), and only while the bake is the one for the world grid's data (its `bake` id) and the player's options are the
-- bake's (BW.Usable): otherwise the planner's straight lines, as before, and the walks searched live.
local _, ns = ...

local BW = {}
ns.BakedWalks = BW

BW.ON = true
BW.FORMAT = 1 -- (Data/Walks.lua's layout: a file of another one is not read)
BW.stats = { parsed = 0, records = 0, hits = 0, misses = 0, parseMs = 0 }

local floor = math.floor

-- A fixed place's key (both the bake's and the planner's: its spot to the yard).
function BW.Key(x, y) return string.format("%.0f:%.0f", x, y) end

-- The continent's baked walks, parsed on first use: { keys = { [place key] = index }, walks = { [i] = { [j] = line } } }
-- (each line decoded only when looked up, BW.Record), or false when there are none.
local byCont = {}
local decoded = { A = {}, H = {} } -- [side][line] = its record, or false (no way), BW.Record
function BW.Data() return ns.BakedWalksData end
local function Parse(cont)
  local p = byCont[cont]
  if p ~= nil then return p end
  local data = BW.Data()
  local c = data and data.format == BW.FORMAT and data[cont]
  if not (c and c.nodes and c.walks) then
    byCont[cont] = false
    return false
  end
  local t0 = debugprofilestop and debugprofilestop()
  p = { keys = {}, walks = {} }
  local i = 0
  for key in c.nodes:gmatch("[^,]+") do
    i = i + 1
    p.keys[key] = i
  end
  local n = 0
  for sa, sb, rest in c.walks:gmatch("(%d+)>(%d+)|([^\n]*)") do
    local a, b = tonumber(sa), tonumber(sb)
    local row = p.walks[a]
    if not row then
      row = {}
      p.walks[a] = row
    end
    row[b] = rest
    n = n + 1
  end
  byCont[cont] = p
  BW.stats.parsed, BW.stats.records = BW.stats.parsed + 1, BW.stats.records + n
  if t0 then BW.stats.parseMs = BW.stats.parseMs + (debugprofilestop() - t0) end
  return p
end
BW.Parse = Parse
function BW.Forget() byCont = {} end -- (the tests: data swapped)

-- A line's walk for `side` ("A" / "H"): { yards, extra, water, town (its yards in the other faction's towns' reach),
-- then its zones' yards as pairs: zone, yd, zone, yd... } (BW.YD, EXTRA, WET, TOWN, ZONES: one array a walk, the whole
-- bake decoded for a side under 1 MB), false where the bake found no way on foot,
-- nil where there's none for the side. A line is "S|yd|extra|wet|zones|towns" or "S|x" (S: A, H or B, both; a pair
-- with a walk of each side's has two, "A...;H..." apart by a tab).
BW.YD, BW.EXTRA, BW.WET, BW.TOWN, BW.ZONES = 1, 2, 3, 4, 5
local function Record(line, side)
  local d = decoded[side]
  if not d then return nil end
  local got = d[line]
  if got == nil then
    BW.Decode(line)
    got = d[line]
  end
  if got == 0 then return false end
  if got == -1 then return nil end
  return got
end
-- A line decoded into both sides' records (BW.Record's cache: 0 no way, -1 none for the side).
function BW.Decode(line)
  for part in line:gmatch("[^	]+") do
    local s, rest = part:match("^([ABH])|(.*)$")
    if s then
      local rec = false
      if rest ~= "x" then
        local yd, extra, wet, zones, towns = rest:match("^(%d+)|(%d+)|(%d+)|([^|]*)|([^|]*)$")
        if yd then
          rec = { tonumber(yd), tonumber(extra), tonumber(wet), 0 }
          for _, y in towns:gmatch("(%d+):(%d+)") do rec[4] = rec[4] + tonumber(y) end
          for id, y in zones:gmatch("(%d+):(%d+)") do rec[#rec + 1], rec[#rec + 2] = tonumber(id), tonumber(y) end
        end
      end
      -- (false kept as `0`: "no way" apart from "not decoded yet")
      if s == "B" or s == "A" then decoded.A[line] = rec == false and 0 or rec end
      if s == "B" or s == "H" then decoded.H[line] = rec == false and 0 or rec end
    end
  end
  if decoded.A[line] == nil then decoded.A[line] = -1 end -- (none for this side)
  if decoded.H[line] == nil then decoded.H[line] = -1 end
end
BW.Record = Record

-- The planner's places as keys into the continent's baked walks: { [node index] = place index } for N.Plan's `nodes`
-- (a flight master, a ride's end), nil for the others (the player, the stop, a teleport's landing) and on a continent
-- whose baked walks don't hold now (BW.Usable, for the trip to stop d). Nil when none is baked.
function BW.NodeIndex(nodes, d)
  local out, usable, any = {}, {}, false
  for i, n in ipairs(nodes) do
    local c = n[1]
    if usable[c] == nil then usable[c] = BW.Usable(c, d) end
    if i > 2 and usable[c] and not n.tp and (n.fm or n.t) then
      local p = Parse(c)
      local k = p and p.keys[BW.Key(n[2], n[3])]
      if k then out[i], any = k, true end
    end
  end
  return any and out or nil
end

-- Whether the baked walks hold for the player now on `cont` (to stop d): the bake made for the world grid's data as it
-- is (its bake id), the world grid on, and the options the walks were searched with: the safe drop, no Expert jumper, no
-- spell jumps (the jump shortcuts), the Road tolerance, no water walking and swimming not avoided, no jumps avoided on
-- this trip, no corpse run, no no-go area on the continent, and the stop's own limits none (its jumps or swims avoided).
-- (A player's own roads not yet in the data, ns.db.tracks, only make some walk shorter: the baked one still a way.)
function BW.Usable(cont, d)
  local data = BW.Data()
  if not (BW.ON and data and data.format == BW.FORMAT and data[cont]) then return false end
  local WG, R, N, P = ns.WorldGrid, ns.Router, ns.Nav, ns.Passability
  if not (WG and WG.On and WG.On() and R and N) then return false end
  local wgd = ns.WorldGridData and ns.WorldGridData[cont]
  if not (wgd and data.wg and data.wg[cont] == wgd.bake) then return false end
  if P and (P.avoidSwim or P.waterFast) then return false end
  if N.noSwim or (N.jumpBans and N.jumpBans[1]) then return false end
  if N.ghostRun or (R.GhostRun and R.GhostRun()) then return false end
  if R.ExpertJumper and R.ExpertJumper() then return false end
  if R.JumpDrops and R.JumpDrops(nil) then return false end
  if N.SafeDrop and data.drop and math.abs(N.SafeDrop() - data.drop) > 0.5 then return false end
  local tol = R.RoadTolerance and R.RoadTolerance() or 0
  if (tonumber(tol) or 0) ~= (data.tol or 0) then return false end
  local NG = ns.NoGo
  if NG and NG.AnyOn and NG.AnyOn(cont) then return false end
  if d and (d.avoidSwim or (N.LegMaxDrop and N.LegMaxDrop(d))) then return false end
  return true
end

-- The baked walk from place index `i` to `j` on `cont` for the player's side, as N.Plan's `nodes` index them
-- (BW.NodeIndex): a record (BW.Record), false (no way on foot), or nil (none baked: the planner's straight line).
function BW.Walk(cont, i, j, side)
  local p = byCont[cont]
  local row = p and i and j and p.walks[i]
  local line = row and row[j]
  if not line then
    BW.stats.misses = BW.stats.misses + 1
    return nil
  end
  local rec = Record(line, side)
  if rec == nil then
    BW.stats.misses = BW.stats.misses + 1
  else
    BW.stats.hits = BW.stats.hits + 1
  end
  return rec
end

-- A baked walk's yards as planning weighs a routed walk (Nav.WeighedYards: its yards, the zones too high for the player
-- counted LEVEL_FACTOR a yard but those in `exempt`, its swims at the swim weight now and its blocked ground at the
-- router's cost, the long swim round a zone too high, Nav.SwimRoundYards), and the other faction's guards' reach at
-- the router's HOSTILE_FACTOR while they're avoided (and not said yes to). From (sx, sy) to (tx, ty), its ends.
-- Returns the weighed yards and the same without the zones too high (a walk inside the player's own town, N.InOwnTown).
function BW.Yards(rec, cont, exempt, sx, sy, tx, ty)
  local R, WG, N = ns.Router, ns.WorldGrid, ns.Nav
  local data = BW.Data()
  local yd = rec[1] + rec[2]
  -- (the swims at the swim weight now: the bake's at its own, data.swim)
  local sw = WG and WG.SwimWeight and WG.SwimWeight() or data.swim or 1.5
  local wet = rec[3]
  if wet > 0 and data.swim then yd = yd + wet * (sw - data.swim) end
  local towns = 0
  -- (the guards' towns only: the bake's town shares are the plain faction's, R.HostileTowns; the elite areas, which
  -- go by the player's level, are left to the walks searched live)
  local side = rec[4] > 0 and R.HostileSide and R.HostileSide()
  local _, guards
  if side and R.KeyFaction then _, guards = R.KeyFaction(side) end
  if guards and not (N.riskOk and N.riskOk.trip == true) then
    towns = rec[4] * (R.HOSTILE_FACTOR - 1)
  end
  -- (never under the straight line's yards: a swim weight now under the bake's takes a little off its water, and the
  -- planner's lower bound counts on no walk being shorter than its line)
  yd = math.max(yd, math.sqrt((tx - sx) ^ 2 + (ty - sy) ^ 2))
  local plain = yd + towns
  local red = R.RedZones and R.RedZones()
  if not red then return plain, plain end
  local z = rec
  local extra = 0
  for k = BW.ZONES, #z - 1, 2 do
    if red[z[k]] and not (exempt and exempt[z[k]]) then extra = extra + z[k + 1] end
  end
  -- (the long swim round a zone too high, as Nav.SwimRoundYards prices a routed one: its "through" by the zones' yards)
  local round = 0
  local lf = R.LEVEL_FACTOR
  if wet >= (R.SWIM_DETOUR_YD or math.huge) and sw > 1 and sw < lf and WG.RedAbout and R.ZoneAt then
    local ends = { [R.ZoneAt(cont, sx, sy) or 0] = true, [R.ZoneAt(cont, tx, ty) or 0] = true }
    if WG.RedAbout(cont, red, ends, sx, sy, tx, ty) then
      local straight = 0
      for zz, y in pairs(R.ZoneYards(cont, sx, sy, tx, ty)) do
        if red[zz] and not ends[zz] then straight = straight + y end
      end
      local through = 0
      for k = BW.ZONES, #z - 1, 2 do
        if red[z[k]] and not ends[z[k]] then through = through + z[k + 1] end
      end
      if not (straight > 0 and through > straight * R.SWIM_DETOUR_THROUGH) then round = wet * (lf - sw) end
    end
  end
  return plain + extra * (lf - 1) + round, plain
end

-- (for /agps debug and the tests: how much is baked and read)
function BW.Describe()
  local data = BW.Data()
  if not data then return "baked walks: none" end
  local s = BW.stats
  return string.format("baked walks: %d continents read, %d walks, %.1f ms; %d looked up, %d not baked", s.parsed,
    s.records, s.parseMs, s.hits, s.misses)
end
