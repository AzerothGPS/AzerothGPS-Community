-- Boat and zeppelin timers shared between data volunteers (1.4.8, Kooki3z: "could scanners/collectors that recently
-- rode these communicate their timers?"; docs/volunteers.md section 13). A volunteer who sees a zeppelin or boat leave
-- a dock (Taxi.lua's ride detector, the player aboard) says so on the volunteers' channel: "D\t<row>\t<side>\t<at>"
-- and "\t<cycle>" when its cycle was sharpened there. <row> is the transport's short tag (V.Tag of its two docks'
-- names: the same in every version of the data), <at> the server time and <cycle> in hundredths of a second (both base
-- 36): about 30 bytes. Server time is the realm's, so another volunteer's departure sets the
-- timetable as well as one's own; Taxi.lua's T.SharedDeparture decides what of it is taken (the rules there).
--
-- Only volunteers (V.On) send or listen, and only departures the player saw themselves this session, live: never the
-- saved ones (nothing at login), never one heard from someone else. Each departure goes at most once, one message every
-- TIMER_GAP at most (a later one waits, the latest kept), and not in combat or an instance (it waits, TIMER_FRESH at
-- most). Heard ones: at most TIMER_PER_SENDER_HOUR from one sender. Who sent one is never kept or shown: a sender is a
-- tag (V.Tag, a hash) in memory, only to tell two senders apart. 1.4.7 and older clients ignore "D".
local _, ns = ...
local V = ns.Volunteers
local T = ns.Taxi
if not (V and T) then return end

V.TIMER_GAP = 60
V.TIMER_FRESH = 600
V.TIMER_PER_SENDER_HOUR = 30

local sentDep = {} -- [row tag .. side] = at: each departure once
local lastSent = -math.huge
local waiting -- { row, side, at, cycle, seen } the departure not sent yet
local heardHour = {} -- [sender tag] = { hour, count }

local function Row(t) return (t[9] or "?") .. " | " .. (t[10] or "?") end
-- Transport i's tag, and the transport of a tag (nil when not one of ours).
function V.TransportTag(i)
  local t = ns.Transports and ns.Transports[i]
  return t and V.Tag(Row(t)) or nil
end
local byTag
function V.TransportOf(tag)
  if not byTag then
    byTag = {}
    for i, t in ipairs(ns.Transports or {}) do
      if t[8] == "zeppelin" or t[8] == "boat" then byTag[V.Tag(Row(t))] = i end
    end
  end
  return byTag[tag]
end

local function Quiet()
  if (InCombatLockdown and InCombatLockdown()) or (UnitAffectingCombat and UnitAffectingCombat("player")) then return true end
  if IsInInstance and IsInInstance() then return true end
  return false
end
local function ServerNow() return (GetServerTime and GetServerTime()) or time() end

-- The message for a departure.
function V.TimerMessage(row, side, at, cycle)
  local msg = string.format("D\t%s\t%d\t%s", row, side, V.To36(at))
  if cycle then msg = msg .. "\t" .. V.To36(cycle * 100 + 0.5) end
  return msg
end

-- Sent now when it can be: true when it went.
function V.TimerSend(now)
  if not (waiting and V.On()) then return false end
  now = now or GetTime()
  if now - waiting.seen > V.TIMER_FRESH then
    waiting = nil
    return false
  end
  if now - lastSent < V.TIMER_GAP or Quiet() then return false end
  local key = waiting.row .. waiting.side
  if sentDep[key] == waiting.at then
    waiting = nil
    return false
  end
  local ch = V.ChannelId()
  local I = ns.Import
  if not (ch and I and I.Queue) then return false end
  I.Queue(V.PREFIX, V.TimerMessage(waiting.row, waiting.side, waiting.at, waiting.cycle), "CHANNEL", ch)
  sentDep[key], lastSent, waiting = waiting.at, now, nil
  return true
end

-- The player saw transport i leave dock `side` at server time `at` (Taxi.lua's detector): to go to the others.
function V.TimerOwnDeparture(i, side, at)
  if not V.On() then return end
  local t = ns.Transports and ns.Transports[i]
  if not (t and (t[8] == "zeppelin" or t[8] == "boat") and type(at) == "number") then return end
  local row = V.TransportTag(i)
  if sentDep[row .. side] == at then return end
  local s = T.Sightings()[Row(t)]
  waiting = { row = row, side = side, at = at, cycle = s and s.cycle or nil, seen = GetTime() }
  V.TimerSend()
end
T.OnOwnDeparture = function(i, side, at) return V.TimerOwnDeparture(i, side, at) end

-- "D" heard from `sender` (VolunteersComm.lua's V.OnMessage, while a volunteer): to T.SharedDeparture. What became of
-- it, or nil when dropped here.
function V.TimerHeard(sender, row, side, at, cycle)
  if not V.On() or type(sender) ~= "string" then return nil end
  local i = V.TransportOf(row)
  side, at = tonumber(side), V.From36(at)
  local c = cycle and cycle ~= "" and V.From36(cycle) or nil
  if not (i and (side == 1 or side == 2) and at and at > 0) then return nil end
  local tag = V.Tag(sender)
  local hour = math.floor(GetTime() / 3600)
  local h = heardHour[tag]
  if not h or h.hour ~= hour then
    h = { hour = hour, count = 0 }
    heardHour[tag] = h
  end
  if h.count >= V.TIMER_PER_SENDER_HOUR then return nil end
  h.count = h.count + 1
  return T.SharedDeparture(i, side, at, c and c / 100 or nil, tag, ServerNow())
end

-- (every tick of VolunteersComm.lua's: a departure waiting goes when it can)
local tick = V.Tick
function V.Tick()
  tick()
  if V.On() then pcall(V.TimerSend) end
end

-- (for the tests: a new session)
function V.TimerReset()
  sentDep, lastSent, waiting, heardHour, byTag = {}, -math.huge, nil, {}, nil
  if T.SharedReset then T.SharedReset() end
end
