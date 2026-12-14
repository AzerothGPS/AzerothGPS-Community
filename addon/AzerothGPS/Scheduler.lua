-- AzerothGPS's background work under one scheduler (1.4.10, Track B item 10).
--
-- Before it, each kind of background work took its own slice of every frame: the route searches (Router.Pump, by
-- GPSFrame's G.PumpSearches: 1 ms, 5 while the road data is built), the walls' outline (G.EDGE_MS 2), the center map's
-- outlines (CenterMap's CM.SLICE_MS 2), the quest areas' tracing (Layers' AREA_BUDGET_MS 2) and GatherMate2's check
-- (Layers' GM2_SLICE_MS 3): up to 10-14 ms of one frame when they all had work. Now each asks Sched.Grant for its
-- slice: one total a frame (TOTAL_MS) shared by priority (PRIO, lower first). A job's slice is what it wants less what
-- the frame has spent and what the higher jobs with work still to do this frame want, never under FLOOR_MS (nothing
-- starves). The route searches come first and keep the slices they had. Each job still runs from its own frame (the
-- map's, the center map's, the tracing's), so the order the game runs them in doesn't matter: the reservation does.
--
-- Memory: the decoded map data (the world grid's tiles, WorldGrid.lua) is registered with Sched.Cache. Kept while the
-- searches run and for LINGER_S after the last one (a reroute every few seconds would otherwise decode the same tiles
-- from nothing again), then given back; and every cache together kept under MEM_CAP_MB.
--
-- Yields: a background job is a coroutine, and Lua 5.1 (the game's) can't pause one inside a pcall, a sort's
-- comparator, a gsub's function or any other C call ("attempt to yield across metamethod/C-call boundary"; SPF's #717
-- and #803 were this). Sched.PCall is a pcall that marks the running job as unable to pause till it returns: the
-- Router's, the grids' and Passability's pauses (their CanYield) look at it and go on in the frame instead.
-- test_scheduler.py runs background routes with every pcall, sort and gsub watched and fails on a pause inside one.
local _, ns = ...

local S = ns.Sched or {}
ns.Sched = S

S.TOTAL_MS = 6 -- every background job's time in one frame, together (the route searches' 5 ms warm-up slice fits)
S.GENTLE_TOTAL_MS = 2.5 -- ... with Options > Performance's "Gentle background work"
S.FLOOR_MS = 0.25 -- the least a job with work gets in a frame (a low one is slowed, never stopped)
S.WAITING_S = 0.5 -- a job that said it had more work, this recently: still waiting (its slice reserved)
S.LINGER_S = 30 -- decoded map data kept this long after the last search, then given back
S.MEM_CAP_MB = 24 -- the registered caches together, at most (the largest trimmed first)
S.SWEEP_EVERY = 1 -- seconds between looks at the caches

-- The jobs, in priority order (lower first), and the slice each wants by default (ms).
S.PRIO = { routes = 1, center = 2, edges = 3, areas = 4, gm2 = 5 }
S.WANT = { routes = 1, center = 2, edges = 2, areas = 2, gm2 = 3 }

-- Coroutines that can't pause now (inside Sched.PCall), shared with the files that pause (Router's CanYield, ns.CanYield):
-- [co] = depth. Weak keys: a job's coroutine dropped is forgotten.
ns.noYield = ns.noYield or setmetatable({}, { __mode = "k" })
local noYield = ns.noYield

local floor, max, min = math.floor, math.max, math.min
local unpack = unpack or table.unpack
local function Pack(...) return { n = select("#", ...), ... } end

S.stats = { frames = 0, ms = {}, cut = {}, lingerFreed = 0, capTrimmed = 0, pcalls = 0 }

local jobs = {} -- name -> { prio, want, waitingAt }
local frame = { at = nil, spent = 0, ran = {} }
local caches = {} -- name -> { bytes = fn() -> bytes, free = fn(targetBytes) }
local lastSweep, lastBusy

local function Now() return GetTime and GetTime() or 0 end
local function Settings() return ns.settings and ns.settings.gps end

-- Whether the running coroutine may pause (coroutine.yield) now: in one, not the main thread, and not inside a
-- Sched.PCall.
function ns.CanYield()
  local co, main = coroutine.running()
  if co == nil or main then return false end
  return not noYield[co]
end
S.CanYield = ns.CanYield

-- pcall, with the running job unable to pause till it returns (see the top).
function S.PCall(fn, ...)
  local co = coroutine.running()
  if co then noYield[co] = (noYield[co] or 0) + 1 end
  S.stats.pcalls = S.stats.pcalls + 1
  local r = Pack(pcall(fn, ...))
  if co then
    local d = (noYield[co] or 1) - 1
    noYield[co] = d > 0 and d or nil
  end
  return unpack(r, 1, r.n)
end

function S.Register(name, prio, want)
  local j = jobs[name] or {}
  j.prio, j.want = prio or S.PRIO[name] or 9, want or S.WANT[name] or 1
  jobs[name] = j
  return j
end
for name, prio in pairs(S.PRIO) do S.Register(name, prio) end

-- The total of a frame (Options > Performance's Background work per frame sets TOTAL_MS; gentle never more).
function S.Total()
  local st = Settings()
  local total = st and st.gentleBackground and min(S.GENTLE_TOTAL_MS, S.TOTAL_MS) or S.TOTAL_MS
  return total * S.AutoScale()
end

-- Options > Performance's "Ease off when the frame rate drops" (perfAuto, 1.4.12; off by default): every background
-- job's slice and the frame's total scaled down while frames are slow. The frames' time is smoothed (AUTO_SMOOTH of
-- each new frame's); at AUTO_SLOW_MS or under, full slices; slower, AUTO_SLOW_MS over the frame's time, never under
-- AUTO_MIN. Off: always 1, nothing else changes.
S.AUTO_SLOW_MS = 25 -- (40 frames a second)
S.AUTO_MIN = 0.25
S.AUTO_SMOOTH = 0.2
S.AUTO_MAX_GAP_MS = 250 -- (a gap longer than this between frames, a loading screen or a pause: not a frame's time)
S.auto = { ms = nil, at = nil }
-- A frame seen at time `t` (seconds, the game's GetTime): its time taken into the smoothed one.
function S.AutoFrame(t)
  local a = S.auto
  if a.at and t > a.at then
    local ms = (t - a.at) * 1000
    if ms <= S.AUTO_MAX_GAP_MS then a.ms = a.ms and (a.ms + (ms - a.ms) * S.AUTO_SMOOTH) or ms end
  end
  a.at = t
end
function S.AutoScale()
  local st = Settings()
  local ms = S.auto.ms
  if not (st and st.perfAuto) or not ms or ms <= S.AUTO_SLOW_MS then return 1 end
  return max(S.AUTO_MIN, S.AUTO_SLOW_MS / ms)
end

-- A frame starts when the game's time moves (GetTime is the frame's), or when a job asks again in the same frame (a
-- job pumps once a frame; the tests call the pumps in a loop without moving the clock).
local function FrameFor(name)
  local t = Now()
  if frame.at ~= t or frame.ran[name] then
    if frame.at ~= t then S.AutoFrame(t) end
    frame.at, frame.spent = t, 0
    for k in pairs(frame.ran) do frame.ran[k] = nil end
    S.stats.frames = S.stats.frames + 1
  end
end

-- What the higher jobs still to run this frame, with work waiting, want.
local function Reserved(prio, name, t)
  local n = 0
  for other, j in pairs(jobs) do
    if other ~= name and j.prio < prio and not frame.ran[other] and j.waitingAt and t - j.waitingAt <= S.WAITING_S then
      n = n + j.want
    end
  end
  return n
end

-- The slice (ms) job `name` may run this frame; `want` its own wish (its own budget: the route searches' changes with
-- the warm-up), else the job's default.
function S.Grant(name, want)
  local j = jobs[name] or S.Register(name)
  FrameFor(name)
  want = want or j.want
  j.want = want
  want = want * S.AutoScale() -- (1 unless frames are slow with perfAuto on)
  local t = Now()
  local left = S.Total() - frame.spent - Reserved(j.prio, name, t)
  local ms = min(want, left)
  if ms < S.FLOOR_MS then ms = min(want, S.FLOOR_MS) end
  if ms < want then S.stats.cut[name] = (S.stats.cut[name] or 0) + 1 end
  return ms
end

-- Job `name` ran `ms` this frame; `more`: it has work left (its slice reserved from the lower jobs for a while).
function S.Spent(name, ms, more)
  local j = jobs[name] or S.Register(name)
  FrameFor(name) -- (no-op unless it ran already this frame)
  ms = ms or 0
  frame.spent = frame.spent + ms
  frame.ran[name] = true
  S.stats.ms[name] = (S.stats.ms[name] or 0) + ms
  local t = Now()
  j.waitingAt = more and t or nil
  if j.prio == S.PRIO.routes and (more or ms > 0) then lastBusy = t end
end

-- The frame's spend so far (the tests', /agps debug).
function S.FrameSpent() return frame.spent end
function S.Jobs() return jobs end

---------------------------------------------------------------------------------------------------- memory
-- A cache of decoded data: `bytes()` its size now, `free(target)` trims it to at most `target` bytes (0: all of it).
function S.Cache(name, bytes, free)
  caches[name] = { bytes = bytes, free = free }
end
function S.Caches() return caches end

-- The searches are working now (the Router's queue), or ran within LINGER_S.
function S.Busy(t)
  t = t or Now()
  local R = ns.Router
  if R and R.HasWork and R.HasWork() then
    lastBusy = t
    return true
  end
  return lastBusy ~= nil and t - lastBusy < S.LINGER_S
end
-- (the tests: the last search's time set, nil = none)
function S.SetLastBusy(t) lastBusy = t end

local function Bytes(c)
  local ok, n = pcall(c.bytes)
  return ok and tonumber(n) or 0
end

-- A look at the caches, at most every SWEEP_EVERY seconds (`force`: now): idle past LINGER_S, every cache given back;
-- over MEM_CAP_MB together, the largest trimmed to its share. Returns the bytes given back.
function S.Sweep(force)
  local t = Now()
  if not force and lastSweep and t - lastSweep < S.SWEEP_EVERY and t >= lastSweep then return 0 end
  lastSweep = t
  local freed = 0
  if not S.Busy(t) then
    for _, c in pairs(caches) do
      local b = Bytes(c)
      if b > 0 then
        pcall(c.free, 0)
        freed = freed + b - Bytes(c)
        S.stats.lingerFreed = S.stats.lingerFreed + 1
      end
    end
    return freed
  end
  local cap = S.MEM_CAP_MB * 1048576
  for _ = 1, 8 do
    local total, big, bigB = 0, nil, 0
    for _, c in pairs(caches) do
      local b = Bytes(c)
      total = total + b
      if b > bigB then big, bigB = c, b end
    end
    if total <= cap or not big then break end
    local target = max(0, floor(bigB - (total - cap)))
    pcall(big.free, target)
    local after = Bytes(big)
    S.stats.capTrimmed = S.stats.capTrimmed + 1
    freed = freed + bigB - after
    if after >= bigB then break end -- (it couldn't give any back)
  end
  return freed
end

-- Every frame (GPSFrame's G.PumpSearches, the map's or the hidden map's pump frame): the caches' look.
function S.Tick()
  S.Sweep()
end

-- `/agps debug sched`: the jobs' time so far and the caches.
function S.Report()
  local parts = {}
  for name, j in pairs(jobs) do
    parts[#parts + 1] = string.format("%s p%d %.0f ms (cut %d)", name, j.prio, S.stats.ms[name] or 0, S.stats.cut[name] or 0)
  end
  table.sort(parts)
  local mem = {}
  for name, c in pairs(caches) do mem[#mem + 1] = string.format("%s %.1f MB", name, Bytes(c) / 1048576) end
  table.sort(mem)
  return string.format("scheduler: %s; caches: %s; freed idle %d, trimmed %d", table.concat(parts, ", "),
    #mem > 0 and table.concat(mem, ", ") or "none", S.stats.lingerFreed, S.stats.capTrimmed)
end
