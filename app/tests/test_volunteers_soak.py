"""Data volunteers over a long session (Kooki3z 2026-12-04: "if a player plays for hours and scanner collects data, is
that going to cause stutter if they don't reload?"). Six hours of play in the harness, a Scanner's and a Collector's:
a new NPC about every second (thousands of ids, so the store passes its 5,000 cap), objects, notable NPCs, links and
flips past their caps, hand-offs every 30 s (some never answered), batches received (some missing a chunk), ~50
players' announcements every 5 minutes from a changing crowd, and Collectors logging off. Bounded here:
- the worst single call (time and garbage) of V.Note (V.Sight), V.HandOff, the merge, V.Tick and the export, and
  that the last hour's worst is no slower than the first's by more than noise;
- the memory the session keeps outside the saved store: lastLook, knownSpots, perSender, incoming, pending,
  whispered, the offline list, V.heard and V.collectors stop growing (only in-memory caches are let go; the player's
  saved data is never pruned).

`python tests/test_volunteers_soak.py` prints the numbers (6 hours for both roles)."""

import pytest

pytest.importorskip("lupa.lua51")

HOURS = 6

SOAK = r"""
local role, hours = ...
local V, I = AGPS_NS.Volunteers, AGPS_NS.Import
local T0 = 1764600000
time = function() return T0 + math.floor(AGPS_T) end
AGPS_NS.settings.gps.volunteerRole = role
V.Refresh()

-- (the player: walking a long road, so each NPC is seen in its own cell)
local px, py = 0, 0
local function W() return { x = px, y = py, cont = 0, map = 1429, zone = "Elwynn Forest", sub = "Goldshire",
  z = 60, zsrc = "ground", io = "out" } end
V.Here, V.Where = W, W

-- (the NPC in front of the player: a unit token answered from this table)
local npc = { guid = nil, name = nil, level = 10 }
UnitExists = function(u) return u == "target" and npc.guid ~= nil end
UnitIsPlayer = function(u) return u == "player" end
UnitPlayerControlled = function() return false end
UnitGUID = function(u) if u == "target" then return npc.guid end return "Player-1-00000001" end
UnitName = function(u) if u == "player" then return "Me" end if u == "target" then return npc.name end end
UnitLevel = function() return npc.level end
UnitReaction = function() return 4 end
UnitClassification = function() return "normal" end
CheckInteractDistance = function() return false end

-- (each call measured: ms and KB of garbage, the collector stopped while it runs; the worst per hour)
local stats, depth = {}, 0
local hour = 1
local function Wrap(name, fn)
  return function(...)
    local top = depth == 0
    if top then collectgarbage("stop") end
    depth = depth + 1
    local m0, t0 = collectgarbage("count"), debugprofilestop()
    local a, b, c = fn(...)
    local ms, kb = debugprofilestop() - t0, collectgarbage("count") - m0
    depth = depth - 1
    if top then collectgarbage("restart") end
    local s = stats[name] or { calls = 0, ms = {}, kb = {}, sum = {}, n = {} }
    stats[name] = s
    s.calls = s.calls + 1
    s.sum[hour], s.n[hour] = (s.sum[hour] or 0) + ms, (s.n[hour] or 0) + 1
    if ms > (s.ms[hour] or 0) then s.ms[hour] = ms end
    if kb > (s.kb[hour] or 0) then s.kb[hour] = kb end
    return a, b, c
  end
end
V.Note = Wrap("note", V.Note)
V.HandOff = Wrap("handoff", V.HandOff)
V.Merge = Wrap("merge", V.Merge)
V.Tick = Wrap("tick", V.Tick)
V.ExportText = Wrap("export", V.ExportText)
if V.DrainIncoming then V.DrainIncoming = Wrap("drain", V.DrainIncoming) end -- (1.4.7: hand-offs merged a few a frame)
local OnMessage = V.OnMessage

-- (the module's own tables, by name, from the functions that hold them)
local function Up(fn, want)
  for i = 1, 200 do
    local n, v = debug.getupvalue(fn, i)
    if not n then return nil end
    if n == want then return v end
  end
end
local function Count(t)
  local n = 0
  for _ in pairs(t or {}) do n = n + 1 end
  return n
end
local raw = {}
for i = 1, 200 do
  local n, v = debug.getupvalue(V.Note, i)
  if not n then break end
  if n == "fn" then raw.note = v end
end
-- (each table by its name, from whichever function holds it: 1.4.6.2's and 1.4.7's code alike)
local holders = { raw.note, V.KnownSpots, OnMessage, V.HandOff, V.DrainIncoming, V.WhisperedAs, V.PlayerOffline,
  V.OurWhisper, V.Whisper, V.WentOffline, V.Tick, V.Sweep, V.CollectorsNear }
local function Held(want)
  for _, fn in pairs(holders) do
    local v = type(fn) == "function" and Up(fn, want)
    if type(v) == "table" then return v end
  end
end
local function Tables()
  local out = { pending = V.pending(), offline = V.offline, heard = V.heard, collectors = V.collectors,
    rangeSolved = V.rangeLastSolved }
  for _, k in ipairs({ "lastLook", "knownSpots", "perSender", "incoming", "whispered", "sentHour", "emptyAt",
    "mergeQ" }) do
    out[k] = Held(k)
  end
  return out
end

local mem, sizes = {}, {}
local function Snapshot(h)
  collectgarbage("collect")
  collectgarbage("collect")
  mem[h] = collectgarbage("count")
  local s = {}
  for k, t in pairs(Tables()) do s[k] = Count(t) end
  local st = V.Store()
  for _, k in ipairs({ "records", "objects", "notable", "links", "flips", "npcs" }) do s["saved_" .. k] = Count(st[k]) end
  sizes[h] = s
end

local spawn, seen = 0, {}
local crowd = 50
local lost = 0
local function Rng(n) return math.random(n) end
math.randomseed(7)
local scanners = {}
for i = 1, 200 do scanners[i] = "Scan" .. i .. "-Realm" end
local rec = function(i, t)
  return { id = 300000 + (i % 6000), cont = 0, x = (i * 37) % 20000, y = (i * 53) % 20000, z = 10, prec = 28,
    react = 4, level = 20, first = T0 + t - 100, last = T0 + t, n = 1, name = "Npc " .. (i % 6000) }
end
local batchNo = 0

Snapshot(0)
for sec = 1, hours * 3600 do
  hour = math.floor((sec - 1) / 3600) + 1
  AGPS_T = AGPS_T + 1
  px, py = px + 13, py + 7
  if px > 20000 then px = 0 end
  if py > 20000 then py = 0 end
  -- (a new NPC every second: its spawn a new GUID; a third of the time one seen a moment ago, looked at again)
  if sec % 3 == 0 and seen[1] then
    npc.guid = seen[Rng(#seen)]
  else
    spawn = spawn + 1
    local id = 1 + Rng(4000) * 7
    npc.guid = string.format("Creature-0-1-0-1-%d-%08X", id, spawn)
    npc.name = "Npc " .. id
    seen[#seen + 1] = npc.guid
    if #seen > 30 then table.remove(seen, 1) end
  end
  V.Note("target")
  npc.guid = nil
  -- (objects, notable NPCs, links and flips: past their caps over the session)
  if sec % 2 == 0 and V.NoteObject then V.NoteObject("mailbox", "Mailbox", 10) end
  if sec % 3 == 0 and V.NoteKind then V.NoteKind("elite", 500000 + sec, "Elite " .. sec, 30, 28, "elite") end
  if sec % 20 == 0 then
    V.MergeTyped({ t = "l", kind = "portal", c1 = 0, x1 = px, y1 = py, c2 = 1, x2 = py, y2 = px, first = T0 + sec,
      last = T0 + sec, n = 1, name = "Portal" })
  end
  if sec % 40 == 0 then
    V.MergeTyped({ t = "f", cont = 0, x = px, y = py, why = "turn", first = T0 + sec, last = T0 + sec, n = 1 })
  end
  -- (~50 players announce every 5 minutes; the crowd changes every half hour)
  if sec % 300 == 0 then
    local gen = math.floor(sec / 1800)
    for i = 1, crowd do
      local who = "P" .. (gen * crowd + i) .. "-Realm"
      local kind = (i % 5 == 0) and "C" or (i % 7 == 0) and "H" or "S"
      OnMessage("AGPSv1", kind .. "\t1429", "CHANNEL", who)
    end
  end
  if V.Tick and sec % 5 == 0 then V.Tick() end
  if role == "scanner" then
    -- (a hand-off answered most of the time; a Collector gone now and then: the game's "not playing" for it)
    if sec % 30 == 1 then
      local sent = AGPS_LAST_WHISPER
      if sent and Rng(10) <= 7 then OnMessage("AGPSv1", "A\t" .. sent.batch, "WHISPER", sent.to) end
      local filter = V.OfflineFilter or V.NotFoundFilter
      if sent and Rng(10) == 1 and filter then
        local msg = string.format(ERR_CHAT_PLAYER_NOT_FOUND_S, sent.to)
        local who = V.NotFoundOurs and V.NotFoundOurs(msg)
        filter(nil, "CHAT_MSG_SYSTEM", msg)
        if who and V.WentOffline then V.WentOffline(who) end -- (1.4.7: the system message's own handler)
      end
      AGPS_LAST_WHISPER = nil
    end
  else
    -- (a Collector: a batch of 50 every 30 s from one of 200 Scanners; one in ten misses a chunk)
    if sec % 30 == 0 then
      batchNo = batchNo + 1
      local list = {}
      for j = 1, 50 do list[j] = rec(batchNo * 50 + j, sec) end
      local from = scanners[1 + (batchNo % #scanners)]
      local chunks = V.Chunks("b" .. batchNo, V.Pack(list))
      local skip = (Rng(10) == 1) and 1 or nil
      for i, m in ipairs(chunks) do
        if i ~= skip then OnMessage("AGPSv1", m, "WHISPER", from) end
      end
    end
  end
  if V.DrainIncoming then V.DrainIncoming() end -- (a frame's merge)
  I.Pump()
  if sec % 3600 == 0 then
    V.ExportText()
    Snapshot(hour)
  end
end

local out = { stats = {}, mem = mem, sizes = sizes }
for k, s in pairs(stats) do out.stats[k] = s end
return out
"""


def soak(role, hours=HOURS):
    from azerothgps.gameharness import start
    lua, ns = start()
    lua.execute("""
      AGPS_SENT_N, AGPS_LAST_WHISPER = 0, nil
      AGPS_NS.Import.io.send = function(prefix, msg, channel, target)
        AGPS_SENT_N = AGPS_SENT_N + 1
        if channel == "WHISPER" then
          local batch = msg:match("^R\\t([^\\t]+)\\t")
          if batch then AGPS_LAST_WHISPER = { batch = batch, to = target } end
        end
        return 0
      end
      ERR_CHAT_PLAYER_NOT_FOUND_S = ERR_CHAT_PLAYER_NOT_FOUND_S or "No player named '%s' is currently playing."
      AzerothGPS_Collected = nil
      C_Map = C_Map or {}
      C_Map.GetBestMapForUnit = function() return 1429 end
      IsInInstance = function() return false end
      InCombatLockdown = function() return false end
      UnitAffectingCombat = function() return false end
      UnitIsAFK = function() return false end
      IsInGuild = function() return true end
      GetChannelName = function() return 5 end
    """)
    out = lua.execute(SOAK, role, hours)

    def lua_list(t, n):
        return [t[h] if t[h] is not None else 0.0 for h in range(1, n + 1)]

    stats = {}
    for name, s in out.stats.items():
        mean = [(s.sum[h] or 0) / (s.n[h] or 1) for h in range(1, hours + 1)]
        stats[str(name)] = {"calls": s.calls, "ms": lua_list(s.ms, hours), "kb": lua_list(s.kb, hours), "mean": mean}
    mem = [out.mem[h] for h in range(0, hours + 1)]
    sizes = [{str(k): v for k, v in out.sizes[h].items()} for h in range(0, hours + 1)]
    ns.settings.gps.volunteerRole = "none"
    return stats, mem, sizes


# (the worst single call after the first hour: ms and KB of garbage; the harness's Lua, about as fast as the game's.
# The first hour's own: once-a-session lookups built (the roam table, the channel), up to FIRST_HOUR_KB. The export is
# a viewer's or the pipeline's, never during play. A note's most, ~170 KB, is a table growing its hash once (the saved
# store's, toward its cap); after that 10-20 KB.)
WORST_MS = {"note": 25, "handoff": 25, "merge": 25, "drain": 25, "tick": 30, "export": 500}
WORST_KB = {"note": 256, "handoff": 256, "merge": 256, "drain": 256, "tick": 256, "export": 24576}
FIRST_HOUR_KB = 2048
# (the in-memory tables: their most, whatever the session's length)
MOST = {"lastLook": 1000, "perSender": 200, "incoming": 20, "pending": 30, "whispered": 20, "offline": 30,
        "heard": 300, "collectors": 50, "sentHour": 200, "emptyAt": 50, "mergeQ": 5}
# (the shipped spots looked up, one per NPC id seen: as many as the game has ids, not more with time)
KNOWN_SPOTS_MOST = 4000


@pytest.fixture(scope="module", params=["scanner", "collector"])
def run(request):
    return request.param, soak(request.param)


SAVED_RECORDS_CAP = 5000


def _baseline(sizes, hours=HOURS):
    """The hour the drift check compares with (0-based, into the per-hour lists): the first full hour after the saved
    store reached its cap (a note into a full store costs more, ~1.1 ms flat, from then on; when that is depends on
    what the store keeps: hour 2 on 1.4.6.2, hour 3 with 1.4.7's store sweep), else hour 2."""
    for h in range(1, hours - 1):
        if sizes[h].get("saved_records", 0) >= SAVED_RECORDS_CAP:
            return h  # (sizes[h] is the end of hour h: the hour after it, h + 1, is index h)
    return 1


def test_no_call_is_a_stutter_and_none_slows_down(run):
    role, (stats, mem, sizes) = run
    base = _baseline(sizes)
    for name, s in stats.items():
        if name not in WORST_MS:
            continue
        assert max(s["ms"]) <= WORST_MS[name], (role, name, s["ms"])
        assert max(s["kb"][1:]) <= WORST_KB[name], (role, name, s["kb"])
        assert s["kb"][0] <= max(FIRST_HOUR_KB, WORST_KB[name]), (role, name, s["kb"])
        # (the last hour's calls no slower on average than the first full hour with the store at its cap (_baseline),
        # give or take noise: nothing grows with the session; the worst single call's ms is too coarse for this, the
        # clock's 1 ms steps and the PC's load). Not the export: one call an hour, never during play, its single
        # timing too noisy for a ratio; its worst-call bound above stays.
        if name != "export":
            assert s["mean"][-1] <= 1.5 * s["mean"][base] + 0.25, (role, name, base + 1, s["mean"])


def test_memory_outside_the_saved_store_stops_growing(run):
    role, (stats, mem, sizes) = run
    last = sizes[-1]
    for name, most in MOST.items():
        each = [s.get(name, 0) for s in sizes]
        assert last.get(name, 0) <= most, (role, name, each)
        assert each[-1] <= max(each[3], 10) * 1.25, (role, name, each)  # (hours 3 to 6: no more)
    assert last["knownSpots"] <= KNOWN_SPOTS_MOST
    # (the saved store at its caps, nothing pruned below them)
    assert last["saved_records"] == SAVED_RECORDS_CAP
    # (the whole Lua heap: hour 6 within 10% (and 2 MB) of hour 2, once the caps are reached)
    assert mem[-1] <= mem[2] * 1.10 + 2048, (role, mem)


if __name__ == "__main__":
    import json
    for role in ("scanner", "collector"):
        stats, mem, sizes = soak(role)
        print(f"== {role}")
        for name, s in sorted(stats.items()):
            print(f"  {name:8s} calls {s['calls']:6d}  mean ms/h {[round(x, 2) for x in s['mean']]}"
                  f"  worst ms/h {[round(x, 1) for x in s['ms']]}"
                  f"  worst KB/h {[round(x) for x in s['kb']]}")
        print("  heap KB/h", [round(m) for m in mem])
        for k in sorted(sizes[-1]):
            print(f"  {k:16s}", [s.get(k) for s in sizes])
        print(json.dumps({"role": role}))
