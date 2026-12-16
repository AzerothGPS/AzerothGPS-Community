local _, ns = ...
-- Inside and outside (1.4.11, Kooki3z 2026-12-11: "make it clear the route either goes inside a place (cave/building/
-- etc)"): during any route, a farming loop's too, the part of it on the other side of an entrance from the player draws
-- at ALPHA. Out in the open air, the stretches in a cave or a building are faded; inside one, the open air's are, "until
-- actually outside". The herbs and ore alike (Layers' Lay.CaveNodeAlpha): a node down in a cave at half while the player
-- is out of it, and the open air's at half while they're in it.
--
-- Each stretch's place is the directions' own (Turns' T.Places, the words "Enter the cave" and "Go into the building"
-- come from): a cave's or a building's inside road (Router.PlaceAt), a walk under the ground over a cave's grid
-- (WorldGrid.InCave), a building's floors in its town (BuildingGrid.At), and a level of its own (Undercity's, a
-- dungeon's). Only places walked into: a roof or an archway the game calls indoors has none of these. Worked out once
-- for each part of a route (kept with its points, weak), in the background (Router.Background: until then, full
-- alpha), never per frame; the first part as followed reads the whole first part's (as GPSFrame's G.FloorFade).
--
-- The player's side: inside when the game says indoors (IsIndoors, Nav.Indoors) and the spot is one of those places at
-- the floor followed (Nav.PlayerFloorZ: the trail's and the landing's floor, so a wrong guess of a floor alone doesn't
-- turn it), or anywhere on a level of its own. At a doorway it turns only once the other side has held for HOLD_S and
-- the player is PAST_YD past where it first did: no flicker in the door. Looked at most every LOOK_S or LOOK_YD walked.
-- IF.gen counts the turns (the minimap's and the loop's redraw keys).
local IF = {}
ns.InsideFade = IF

IF.ON = true
IF.ALPHA = 0.5 -- (the other side's alpha)
IF.HOLD_S = 0.5 -- seconds the other side holds before the player's side turns
IF.PAST_YD = 3 -- yards past where it first turned
IF.LOOK_S, IF.LOOK_YD = 0.1, 1 -- (looked at again after this long, or this far walked)
IF.JUMP_YD = 40 -- (moved further than this between looks, a teleport, a login, another level: taken at once)
IF.side = nil -- (true inside, false outside, nil not known yet)
IF.gen = 0
IF.cache = setmetatable({}, { __mode = "k" }) -- [part.pts] = { cont = , n = , sides = { [i] = place } or nil (pending) }
IF.stats = { tagged = 0, looks = 0, turns = 0, jobs = 0 }

local sqrt, abs, floor = math.sqrt, math.abs, math.floor

-- A part's stretches' places (sides[i]: "cave", "building", "level", or false out in the open). `later`: not the
-- route's first part (no "the player starts in a building" there).
function IF.Tag(part, later)
  IF.stats.tagged = IF.stats.tagged + 1
  local pts, sides = part.pts, {}
  local n = floor(#pts / 2)
  if ns.CityLevels and ns.CityLevels[part.cont] then
    for i = 1, n - 1 do sides[i] = "level" end
    return sides
  end
  local T = ns.Turns
  if not (T and T.Places and part.kinds) or n < 2 then return sides end
  local cum = { 0 }
  for i = 2, n do
    local dx, dy = pts[2 * i - 1] - pts[2 * i - 3], pts[2 * i] - pts[2 * i - 2]
    cum[i] = cum[i - 1] + sqrt(dx * dx + dy * dy)
  end
  local path = { pts = pts, kinds = part.kinds, zs = part.zs, fz = part.fz, cont = part.cont, cum = cum,
    total = cum[n], laterPart = later or nil }
  T.Places(path, nil, sides) -- (no pcall: it pauses in the background job, and Lua 5.1 can't pause across one)
  return sides
end

-- `part`'s entry: its places once worked out (e.sides), else nil while its job runs.
function IF.Entry(part, later)
  local pts = part and part.pts
  if not pts then return nil end
  local e = IF.cache[pts]
  if e and e.cont == part.cont and e.n == #pts then return e end
  e = { cont = part.cont, n = #pts }
  IF.cache[pts] = e
  local R = ns.Router
  if R and R.Background and not R.SYNC_WALKS then
    IF.stats.jobs = IF.stats.jobs + 1
    R.Background("inside-fade:" .. tostring(pts), function() return IF.Tag(part, later) end, function(sides)
      e.sides = sides or {}
      IF.gen = IF.gen + 1 -- (the minimap's lines and the loop's layer drawn again with them)
    end)
  else
    e.sides = IF.Tag(part, later)
  end
  return e
end

-- Stretch `i` of `part`'s place, or nil while not known; `route` (optional): the first part as followed reads the
-- whole first part's (route.fullFirst, from route.followIdx).
function IF.Place(route, part, i)
  if not (part and part.pts and i) or part.ride then return nil end -- (a ride's own leg, Nav's RideLeg: in the air)
  local full = route and route.fullFirst
  local later = route and route.parts and route.parts[1] ~= part or nil
  if full and full ~= part and full.pts and route.parts and route.parts[1] == part and full.cont == part.cont then
    local off = (route.followIdx or 1) - 1
    if #full.pts - #part.pts == 2 * off then part, i = full, i + off end
  end
  local e = IF.Entry(part, later)
  local s = e and e.sides
  if not s then return nil end
  return s[i]
end

-- The alpha for something inside (`inside` true) or outside against the player's side: ALPHA on the other side, else 1
-- (the player's side not known: 1).
function IF.SideAlpha(inside)
  local me = IF.side
  if not IF.ON or me == nil or inside == nil then return 1 end
  if (inside and true or false) ~= me then return IF.ALPHA end
  return 1
end

-- Stretch `i` of `route`'s `part`: its alpha by its side (1 while its place isn't known).
function IF.PartAlpha(route, part, i)
  if not IF.ON or IF.side == nil then return 1 end
  local p = IF.Place(route, part, i)
  if p == nil then return 1 end
  return IF.SideAlpha(p and true or false)
end

-- Whether the player at (x, y) on `level` is in one of the places by the spot alone (no doorway hold).
function IF.InsideAt(level, x, y)
  if ns.CityLevels and ns.CityLevels[level] then return true end
  local N = ns.Nav
  if not (N and N.Indoors and N.Indoors() == true) then return false end -- (the game says outdoors: out)
  local z = N.PlayerFloorZ and N.PlayerFloorZ(level) or nil
  local R = ns.Router
  -- (the roads': to the yard, so the router's memo of spots isn't filled by every step)
  local p = R and R.PlaceAt and R.PlaceAt(level, floor(x + 0.5), floor(y + 0.5))
  if p == "cave" or p == "building" then return true end
  local WG = ns.WorldGrid
  -- (a cave's grid under the ground, at the floor followed; against its wall, a few yards off its edge cells)
  if R and R.InCaveGrid and R.CaveDown and R.InCaveGrid(level, x, y) then
    if R.CaveDown(level, x, y, true, z) then return true end
  elseif WG and WG.CaveNear and WG.CaveNear(level, x, y) then
    return true
  end
  if WG and WG.BuildingAt and WG.BuildingAt(level, x, y, z, true) then return true end -- (Data/Indoors.lua's)
  local BG = ns.BuildingGrid
  if BG and BG.At and BG.At(level, x, y, z, true) then return true end
  return false
end

-- The player's side (true inside, false outside, nil not known), looked at again as it's due; IF.gen counts its turns.
function IF.Update(now)
  if not IF.ON then return nil end
  local Geo = ns.Geo
  if not Geo then return IF.side end
  local x, y, cont = Geo.PlayerWorld()
  if not (x and y) then return IF.side end
  now = now or GetTime()
  local lx, ly = IF.lookX, IF.lookY
  if IF.side ~= nil and lx and now - (IF.lookT or 0) < IF.LOOK_S and abs(x - lx) < IF.LOOK_YD and abs(y - ly) < IF.LOOK_YD
      and IF.cont == cont then
    return IF.side
  end
  local N = ns.Nav
  local level = (N and N.PlayerLevel and N.PlayerLevel(cont)) or cont
  IF.stats.looks = IF.stats.looks + 1
  local raw = IF.InsideAt(level, x, y)
  local jumped = IF.side == nil or level ~= IF.level or not lx or (x - lx) ^ 2 + (y - ly) ^ 2 > IF.JUMP_YD ^ 2
  IF.lookX, IF.lookY, IF.lookT, IF.cont, IF.level = x, y, now, cont, level
  local turn = false
  if jumped then
    turn = raw ~= IF.side
    IF.cand = nil
  elseif raw == IF.side then
    IF.cand = nil
  else
    local c = IF.cand
    if not c or c.v ~= raw then
      IF.cand = { v = raw, t = now, x = x, y = y }
    elseif now - c.t >= IF.HOLD_S and (x - c.x) ^ 2 + (y - c.y) ^ 2 >= IF.PAST_YD ^ 2 then
      turn = true
      IF.cand = nil
    end
  end
  if turn then
    IF.side = raw
    IF.gen = IF.gen + 1
    IF.stats.turns = IF.stats.turns + 1
  end
  return IF.side
end
function IF.Gen() return IF.gen end

-- (the tests: from the start)
function IF.Reset()
  IF.side, IF.cand, IF.lookX, IF.lookY, IF.lookT, IF.cont, IF.level = nil, nil, nil, nil, nil, nil, nil
  IF.cache = setmetatable({}, { __mode = "k" })
  IF.gen = IF.gen + 1
end
