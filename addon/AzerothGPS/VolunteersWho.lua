-- "Who's here" between data volunteers (1.4.7; docs/volunteers.md section 9). After a login or /reload a volunteer
-- heard nobody for up to ANNOUNCE_EVERY, the announcements' interval: its first announcement on the volunteers' channel
-- asks "Q\t<map>" once a session, and the volunteers in that same map answer the asker alone, by whisper, with their
-- own announcement ("C" / "S", the role only), a few seconds apart at random, each asker at most once in WHO_EVERY,
-- at most WHO_PER_MINUTE answers a minute. Only volunteers ask or answer; a player who isn't one sends nothing at all.
-- 1.4.6 clients ignore "Q".
local _, ns = ...
local V = ns.Volunteers
if not V then return end

V.WHO_EVERY = 300
V.WHO_PER_MINUTE = 20
local asked = false
local answered, answerMinute, answerCount = {}, -1, 0

local function Short(name)
  if type(name) ~= "string" or (ns.IsSecret and ns.IsSecret(name)) then return nil end
  return name:match("^([^-]+)") or name
end
local function Map()
  return C_Map and C_Map.GetBestMapForUnit and C_Map.GetBestMapForUnit("player")
end

-- Who's here, asked once a session on channel `ch` (VolunteersComm.lua's V.Tick, with the first announcement there):
-- true when asked now.
function V.AskWho(ch)
  if asked or not ch or not V.On() then return false end
  local I = ns.Import
  local m = Map()
  if not (I and I.Queue and m) then return false end
  asked = true
  I.Queue(V.PREFIX, "Q\t" .. m, "CHANNEL", ch)
  return true
end

-- "Who's here" heard from `sender`, asking from map `a`: answered by whisper when the player's a volunteer in that map
-- too, once per asker in WHO_EVERY, WHO_PER_MINUTE a minute at most, a moment later at random. True when an answer is
-- on its way.
function V.AnswerWho(sender, a)
  local zone = tonumber(a)
  local who = Short(sender)
  if not (zone and who and type(sender) == "string") or not V.On() then return false end
  if (InCombatLockdown and InCombatLockdown()) or (IsInInstance and IsInInstance()) then return false end
  local m = Map()
  if m ~= zone then return false end
  local now = GetTime()
  if answered[who] and now - answered[who] < V.WHO_EVERY then return false end
  local minute = math.floor(now / 60)
  if minute ~= answerMinute then answerMinute, answerCount = minute, 0 end
  if answerCount >= V.WHO_PER_MINUTE then return false end
  answered[who], answerCount = now, answerCount + 1
  local function Answer()
    if not V.On() then return end
    local msg = V.Role() == "collector" and ("C\t" .. m .. ((V.Uploads and V.Uploads()) and "\tu" or "")) or ("S\t" .. m)
    V.Whisper(msg, sender) -- (nothing to a player the game said is offline)
  end
  if C_Timer and C_Timer.After then
    C_Timer.After(1 + math.random() * 4, function() pcall(Answer) end)
  else
    Answer()
  end
  return true
end

-- (for the tests: the clocks back to a new session)
function V.WhoReset()
  asked, answered, answerMinute, answerCount = false, {}, -1, 0
end
