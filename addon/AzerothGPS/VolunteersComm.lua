-- Data volunteers, the hand-offs (1.4.6, items 187/194; docs/volunteers.md section 3). Addon messages only, under
-- our own prefix V.PREFIX, through Import.lua's paced queue (the client's limits). Nothing while Neither.
--
-- Collectors announce themselves every ANNOUNCE_EVERY seconds: "C\t<zone>" (Scanners "S\t<zone>", for the icons) on the hidden volunteers' channel (joined by
-- volunteers only, Kooki3z 2026-12-01 "Yes: volunteers auto-join the hidden addon channel"), and on GUILD / PARTY /
-- RAID when in one. A Scanner (a Collector too, its own notes) that heard a Collector in its zone within HEARD_FOR
-- whispers it its notes not yet handed on: out of combat, never in an instance, never while AFK; at most BATCH records
-- a hand-off, a hand-off every HANDOFF_EVERY seconds. The notes go as "R\t<batch>\t<i>/<n>\t<chunk>", the batch's
-- records packed (V.Pack) and cut into chunks under the 255-byte limit. The Collector keeps them (V.Merge) and answers
-- "A\t<batch>"; only then are they marked handed on at the Scanner (a Scanner keeps nothing to submit: they go when
-- the cap needs room). A Collector takes at most PER_SENDER_HOUR records an hour from one sender; anything malformed
-- or out of range is dropped. Senders are never kept: each record keeps short tags of who reported it (V.Tag, a hash),
-- so the pipeline can count independent reports (3 before an NPC ships) without anyone's name.
local _, ns = ...
local V = ns.Volunteers
if not V then return end

V.PREFIX = "AGPSv1"
V.CHANNEL = "AGPSVolunteers"
V.ANNOUNCE_EVERY = 300
V.HEARD_FOR = 600
V.HANDOFF_EVERY = 30
V.BATCH = 50
V.CHUNK = 220 -- (characters of a message's packed part: the whole message under 255 bytes)
V.PER_SENDER_HOUR = 500
V.TAGS_MAX = 8
-- Every volunteer heard this session, for a viewer addon to show:
-- [sender] = { role = "collector" / "scanner", zone, at, records (handed to us) }. Names stay in memory only, never
-- saved and never in what's submitted.
V.heard = {}

V.collectors = {} -- [sender] = { zone, at } heard
local incoming = {} -- [sender .. batch] = { n, got, parts, at }
local perSender = {} -- [sender] = { hour, count }
local lastAnnounce, lastHandoff = -math.huge, -math.huge
local pending = {} -- [batch] = { keys } sent, waiting for its answer
local pendingTo = {} -- [batch] = the name it was whispered to
-- A Collector logged off (1.4.6.2, Kooki3z 2026-12-04: "No player named 'X' is currently playing." filled his chat, 11
-- lines and more): whispered names kept WHISPERED_FOR seconds, the game's error for one of them hidden, and that name
-- left alone OFFLINE_FOR seconds (no hand-off, not a Collector near; its batch waiting for an answer dropped, its
-- records left to go again).
V.WHISPERED_FOR, V.OFFLINE_FOR = 60, 600
local whispered = {} -- [name as whispered] = when
V.offline = {} -- [name as whispered] = till when

local B36 = "0123456789abcdefghijklmnopqrstuvwxyz"
local function To36(n)
  n = math.floor(n)
  local neg = n < 0
  if neg then n = -n end
  local s = ""
  repeat
    local d = n % 36
    s = B36:sub(d + 1, d + 1) .. s
    n = math.floor(n / 36)
  until n == 0
  return (neg and "-" or "") .. s
end
local function From36(s)
  if type(s) ~= "string" or s == "" then return nil end
  local neg = s:sub(1, 1) == "-"
  if neg then s = s:sub(2) end
  if s == "" or s:find("[^0-9a-z]") then return nil end
  local v = tonumber(s, 36)
  return v and (neg and -v or v) or nil
end
V.To36, V.From36 = To36, From36

-- A short tag of who reported (a hash of the name, never the name): independent reports counted by the pipeline.
function V.Tag(name)
  local h = 5381
  for i = 1, #tostring(name or "") do h = (h * 33 + tostring(name):byte(i)) % 4294967296 end
  return To36(h % 2176782336) -- (6 base-36 characters)
end

-- Records packed: per record "id,cont,x,y,z,prec,react,level,first,last,n,name[,tags]" in base 36 (x, y, z in tenths
-- of a yard; react/level/z empty when unknown; the name with its separators taken out; tags: who reported it, V.Tag's
-- hashes joined by "+", when it has any: the pipeline counts independent reports by them), records split by ";".
function V.Pack(list)
  local out = {}
  for _, r in ipairs(list) do
    if r.t and V.TYPES and V.TYPES[r.t] then
      out[#out + 1] = V.PackTyped(r.t, r)
    else
      local name = tostring(r.name or ""):gsub("[;,\t|]", " ")
      out[#out + 1] = table.concat({ To36(r.id), To36(r.cont), To36(r.x * 10), To36(r.y * 10),
        r.z and To36(r.z * 10) or "", To36(r.prec or 40), r.react and To36(r.react) or "",
        r.level and To36(r.level) or "", To36(r.first or 0), To36(r.last or 0), To36(r.n or 1), name }, ",")
        .. ((type(r.tags) == "table" and r.tags[1])
          and ("," .. table.concat(r.tags, "+", 1, math.min(#r.tags, V.TAGS_MAX))) or "")
    end
  end
  return table.concat(out, ";")
end
-- And back: a list of records, malformed or out-of-range ones left out.
function V.Unpack(text)
  local out = {}
  for item in tostring(text or ""):gmatch("[^;]+") do
    local f = { strsplit(",", item) }
    if item:sub(1, 1) == "!" then
      local r = V.UnpackTyped(f)
      if r then out[#out + 1] = r end
    elseif #f == 12 or #f == 13 then
      local r = { id = From36(f[1]), cont = From36(f[2]), x = From36(f[3]), y = From36(f[4]),
        z = f[5] ~= "" and From36(f[5]) or nil, prec = From36(f[6]), react = f[7] ~= "" and From36(f[7]) or nil,
        level = f[8] ~= "" and From36(f[8]) or nil, first = From36(f[9]), last = From36(f[10]), n = From36(f[11]),
        name = f[12] }
      if f[13] then
        r.tags = {}
        for t in f[13]:gmatch("[0-9a-z]+") do
          if #r.tags < V.TAGS_MAX then r.tags[#r.tags + 1] = t end
        end
      end
      local ok = r.id and r.id > 0 and r.id < 10000000 and r.cont and r.x and r.y and r.prec and r.prec > 0
        and r.prec <= 100 and r.first and r.last and r.n and r.n > 0 and r.name ~= "" and #r.name <= 64
        and math.abs(r.x) <= 200000 and math.abs(r.y) <= 200000 and (not r.level or r.level <= 200)
        and (not r.react or (r.react >= 1 and r.react <= 8))
      if ok then
        r.x, r.y = r.x / 10, r.y / 10
        if r.z then r.z = r.z / 10 end
        out[#out + 1] = r
      end
    end
  end
  return out
end

-- Typed records (1.4.6, Kooki3z 2026-12-02: "Just say data volunteer because we need to expand this to cooking fires,
-- anvils, moonwells, anytime a path seems to flip direction while being followed"; and "Portals, bosses, rare spawns,
-- etc"). Packed beside the NPC records above, each starting "!" and its type's letter, then its fields in V.TYPES'
-- order, then (as an NPC record) its tags when it has any. An older reader drops them (its first field isn't base 36):
-- the uploads carrying them say "AGPSC2" (V.HEADER2) and the website's /api/collect and `agps volunteers import`
-- check them field by field as here. Field kinds: k a word ([a-z], at most 12), n a whole number >= 0, i a whole
-- number, c a coordinate or height (tenths of a yard), p a precision (yards, 1 to 100), l a level (-1 for a skull to
-- 200), s a name (separators taken out, at most 64), g a route's first legs ("x:y:z/..." in tenths). "?": may be empty.
V.HEADER, V.HEADER2 = "AGPSC1\n", "AGPSC2\n"
V.TYPES = {
  -- an NPC's sighting (Volunteers.lua's V.Sight, 1.4.6's spots, Kooki3z 2026-12-02): as the plain records above with
  -- the place (the game's map id, the zone and subzone: Dalaran is its own map with instance 0 on WoW Forever), the
  -- height AzerothGPS believes the player was at and its source (zsrc: floor, grid, ground; never UnitPosition's 0),
  -- indoors or out, and a precision from the range checks or the rings walked past (VolunteersRange.lua). In the
  -- records table beside the plain ones (an older build's), one key for both (V.SightKey)
  n = { tbl = "records", fields = { "id:n", "cont:i", "x:c", "y:c", "z:c?", "zsrc:k?", "io:k?", "prec:p", "map:n?",
    "react:n?", "level:l?", "first:n", "last:n", "n:n", "name:s", "zone:s?", "sub:s?" } },
  -- an object: a crafting station, a mailbox, a meeting stone, a portal, a moonwell, a brazier, a barber chair, a guild
  -- vault (VolunteersPlaces.lua)
  o = { tbl = "objects", fields = { "kind:k", "oid:n?", "cont:i", "x:c?", "y:c?", "z:c?", "prec:p", "map:n?",
    "first:n", "last:n", "n:n", "name:s", "sub:s?" } },
  -- an NPC worth its own line: a rare, a boss (seen, or its kill), an elite out in the world, a flight master (ex: its
  -- taxi node), a spirit healer, an innkeeper, a guard, a librarian (kind "library"), a barber
  u = { tbl = "notable", fields = { "kind:k", "id:n", "cont:i", "x:c?", "y:c?", "z:c?", "prec:p", "map:n?",
    "level:l?", "cls:k?", "ex:n?", "first:n", "last:n", "n:n", "name:s", "sub:s?" } },
  -- a link: a portal or an instance's door taken, from where to where
  l = { tbl = "links", fields = { "kind:k", "c1:i", "x1:c?", "y1:c?", "z1:c?", "m1:n?", "c2:i", "x2:c?", "y2:c?",
    "z2:c?", "m2:n?", "first:n", "last:n", "n:n", "name:s?" } },
  -- a route that turned back on the player following it (a wrong floor's sign: VolunteersFlips.lua)
  f = { tbl = "flips", fields = { "cont:i", "x:c", "y:c", "z:c?", "map:n?", "zb:c?", "za:c?", "dc:i?", "dx:c?",
    "dy:c?", "dz:c?", "why:k", "first:n", "last:n", "n:n", "legs:g?", "sub:s?" } },
}
V.TYPE_ORDER = { "o", "u", "l", "f" }
for _, t in pairs(V.TYPES) do
  t.spec = {}
  for i, f in ipairs(t.fields) do
    local name, kind, opt = f:match("^(%w+):(%a)(%??)$")
    t.spec[i] = { name = name, kind = kind, opt = opt == "?" }
  end
end

local function Clean(s) return (tostring(s or ""):gsub("[;,\t|]", " "):sub(1, 64)) end
local function Enc(kind, v)
  if v == nil then return "" end
  if kind == "k" then return type(v) == "string" and v:lower():gsub("[^a-z]", ""):sub(1, 12) or "" end
  if kind == "s" then return Clean(v) end
  if kind == "g" then return type(v) == "string" and v:gsub("[^0-9a-z:/%-]", ""):sub(1, 160) or "" end
  if type(v) ~= "number" then return "" end
  if kind == "c" then return To36(v * 10) end
  return To36(v)
end
local function Dec(kind, s)
  if kind == "k" then return s:find("^[a-z]+$") and #s <= 12 and s or false end
  if kind == "s" then return #s <= 64 and not s:find("[;,\t|]") and s or false end
  if kind == "g" then return #s <= 160 and not s:find("[^0-9a-z:/%-]") and s or false end
  local v = From36(s)
  if not v then return false end
  if kind == "n" then return v >= 0 and v or false end
  if kind == "c" then return math.abs(v) <= 200000 and v / 10 or false end
  if kind == "p" then return v >= 1 and v <= 100 and v or false end
  if kind == "l" then return v >= -1 and v <= 200 and v or false end
  return v -- (i)
end

-- Whether typed record `r` has every field it can't go without (an older build's mailbox has no precision or name:
-- kept, never sent, till noted again fills them in).
function V.TypedOk(t, r)
  local ty = V.TYPES[t]
  if not ty or type(r) ~= "table" then return false end
  for _, sp in ipairs(ty.spec) do
    if not sp.opt and r[sp.name] == nil then return false end
  end
  return true
end
-- One typed record (`t` its type's letter) packed.
function V.PackTyped(t, r)
  local ty = V.TYPES[t]
  local out = { "!" .. t }
  for i, sp in ipairs(ty.spec) do out[i + 1] = Enc(sp.kind, r[sp.name]) end
  local tags = (type(r.tags) == "table" and r.tags[1]) and ("," .. table.concat(r.tags, "+", 1, math.min(#r.tags,
    V.TAGS_MAX))) or ""
  return table.concat(out, ",") .. tags
end
-- And back (its fields split): the record with `t`, or nil when anything in it is off.
function V.UnpackTyped(f)
  local t = type(f[1]) == "string" and f[1]:match("^!(%a)$")
  local ty = t and V.TYPES[t]
  if not ty then return nil end
  local nf = #ty.spec
  if #f ~= nf + 1 and #f ~= nf + 2 then return nil end
  local r = { t = t }
  for i, sp in ipairs(ty.spec) do
    local s = f[i + 1]
    if s == "" then
      if not sp.opt then return nil end
    else
      local v = Dec(sp.kind, s)
      if v == false then return nil end
      r[sp.name] = v
    end
  end
  if r.n and r.n < 1 then return nil end
  if f[nf + 2] then
    r.tags = {}
    for tag in f[nf + 2]:gmatch("[^+]+") do
      if not tag:find("^[0-9a-z]+$") or #tag > 8 then return nil end
      if #r.tags < V.TAGS_MAX then r.tags[#r.tags + 1] = tag end
    end
  end
  return r
end

-- A typed record's key in its table: one per kind and 20 yd cell (an object, an NPC worth its own line), per both ends'
-- cells (a link), per V.FLIP_CELL cell (a flip). No spot (in an instance): by its name instead.
local function Cell(v, size) return v and tostring(math.floor(v / size)) or "?" end
function V.KeyOf(t, r)
  local C = V.CELL_YD
  if t == "n" then return V.SightKey(r.id, r.cont, r.x, r.y, r.level) end
  if t == "o" then
    return string.format("%s:%s:%s:%s", r.kind, tostring(r.cont), r.x and Cell(r.x, C) or Clean(r.name), Cell(r.y, C))
  elseif t == "u" then
    return string.format("%s:%s:%s:%s:%s", r.kind, tostring(r.id), tostring(r.cont), Cell(r.x, C), Cell(r.y, C))
  elseif t == "l" then
    return string.format("%s:%s:%s:%s:%s:%s:%s", r.kind, tostring(r.c1), Cell(r.x1, C), Cell(r.y1, C), tostring(r.c2),
      Cell(r.x2, C), Cell(r.y2, C))
  end
  local F = V.FLIP_CELL or 10
  return string.format("%s:%s:%s", tostring(r.cont), Cell(r.x, F), Cell(r.y, F))
end
-- A typed record into its table: a new one, or its count, times, best spot and tags into the one there. The record kept.
-- `noTrim`: the caller trims the table once after many (V.Merge: a trim per record was a hand-off's stutter, 1.4.6.1).
function V.MergeTyped(r, tags, noTrim)
  local ty = V.TYPES[r.t]
  local store = V.Store()
  store[ty.tbl] = type(store[ty.tbl]) == "table" and store[ty.tbl] or {}
  local tbl = store[ty.tbl]
  local key = V.KeyOf(r.t, r)
  local have = tbl[key]
  if have then
    have.n = (have.n or 1) + (r.n or 1)
    if (r.last or 0) > (have.last or 0) then have.last = r.last end
    if (r.first or math.huge) < (have.first or math.huge) then have.first = r.first end
    if r.prec and r.prec < (have.prec or math.huge) then
      have.x, have.y, have.z, have.prec = r.x, r.y, r.z, r.prec
      if r.t == "n" then have.zsrc, have.io = r.zsrc, r.io end
    end
    -- (a field the one kept lacks: an older build's mailbox had no precision or name)
    for _, sp in ipairs(ty.spec) do
      if have[sp.name] == nil then have[sp.name] = r[sp.name] end
    end
    have.t = r.t
  else
    have = {}
    for _, sp in ipairs(ty.spec) do have[sp.name] = r[sp.name] end
    have.t = r.t
    tbl[key] = have
  end
  if tags then
    have.tags = have.tags or {}
    for _, tg in ipairs(tags) do
      local seen = false
      for _, x in ipairs(have.tags) do if x == tg then seen = true end end
      if tg and not seen and #have.tags < V.TAGS_MAX then have.tags[#have.tags + 1] = tg end
    end
  end
  if not noTrim then V.TrimTable(tbl, V.CAPS and V.CAPS[ty.tbl] or V.MAX_RECORDS) end
  return have
end

-- Everything collected as one text (a viewer's export, the pipeline's file): "AGPSC2" and every record packed.
function V.ExportText()
  local t = rawget(_G, "AzerothGPS_Collected")
  if type(t) ~= "table" then return V.HEADER2 end
  local list = {}
  for _, r in pairs(type(t.records) == "table" and t.records or {}) do list[#list + 1] = r end
  for _, code in ipairs(V.TYPE_ORDER) do
    for _, r in pairs(type(t[V.TYPES[code].tbl]) == "table" and t[V.TYPES[code].tbl] or {}) do
      if type(r) == "table" and V.TypedOk(code, r) then
        r.t = r.t or code
        list[#list + 1] = r
      end
    end
  end
  return V.HEADER2 .. V.Pack(list)
end

-- Records from `tag` into the store (a Collector's): one per NPC, cell and level, as V.Note keeps them.
function V.Merge(list, tag)
  local recs = V.Store().records
  local n, touched = 0, {}
  for _, r in ipairs(list) do
    if r.t then
      V.MergeTyped(r, (type(r.tags) == "table" and r.tags[1]) and r.tags or { tag }, true)
      touched[r.t] = true
      n = n + 1
    else
    local key = string.format("%d:%d:%d:%d:%s", r.id, r.cont, math.floor(r.x / V.CELL_YD), math.floor(r.y / V.CELL_YD),
      tostring(r.level or "?"))
    local have = recs[key]
    if have then
      have.n = (have.n or 1) + r.n
      if r.last > (have.last or 0) then have.last = r.last end
      if r.first < (have.first or math.huge) then have.first = r.first end
      if r.prec < (have.prec or math.huge) then have.x, have.y, have.z, have.prec = r.x, r.y, r.z, r.prec end
    else
      have = { id = r.id, name = r.name, cont = r.cont, x = r.x, y = r.y, z = r.z, prec = r.prec, react = r.react,
        level = r.level, first = r.first, last = r.last, n = r.n }
      recs[key] = have
    end
    have.tags = have.tags or {}
    -- (who reported it: the tags it came with (a Collector's merged ones), else the sender's own)
    local from = (type(r.tags) == "table" and r.tags[1]) and r.tags or { tag }
    for _, t in ipairs(from) do
      if t and #have.tags < V.TAGS_MAX then
        local seen = false
        for _, x in ipairs(have.tags) do if x == t then seen = true end end
        if not seen then have.tags[#have.tags + 1] = t end
      end
    end
    n = n + 1
    end
  end
  -- (each table trimmed once for the whole batch)
  V.Trim(recs)
  local store = V.Store()
  for t in pairs(touched) do
    local ty = V.TYPES[t]
    if ty and ty.tbl ~= "records" and type(store[ty.tbl]) == "table" then
      V.TrimTable(store[ty.tbl], V.CAPS and V.CAPS[ty.tbl] or V.MAX_RECORDS)
    end
  end
  return n
end

-- The messages of a batch: "R\t<batch>\t<i>/<n>\t<chunk>".
function V.Chunks(batch, packed)
  local parts = {}
  for i = 1, math.max(1, math.ceil(#packed / V.CHUNK)) do
    parts[i] = packed:sub((i - 1) * V.CHUNK + 1, i * V.CHUNK)
  end
  local out = {}
  for i, p in ipairs(parts) do out[i] = string.format("R\t%s\t%d/%d\t%s", batch, i, #parts, p) end
  return out
end

local function Send(msg, channel, target)
  local I = ns.Import
  if channel == "WHISPER" and target then whispered[target] = GetTime() end
  if I and I.Queue then return I.Queue(V.PREFIX, msg, channel, target) end
end

-- The volunteers' channel's number, joined (hidden from the chat frames) when not yet; nil when it can't be.
function V.ChannelId()
  local id = GetChannelName and GetChannelName(V.CHANNEL)
  if (not id or id == 0) and JoinTemporaryChannel then
    pcall(JoinTemporaryChannel, V.CHANNEL)
    id = GetChannelName and GetChannelName(V.CHANNEL)
    for i = 1, (NUM_CHAT_WINDOWS or 0) do
      local cf = _G["ChatFrame" .. i]
      if cf and ChatFrame_RemoveChannel then pcall(ChatFrame_RemoveChannel, cf, V.CHANNEL) end
    end
  end
  return (id and id ~= 0) and id or nil
end

local function Zone()
  local m = C_Map and C_Map.GetBestMapForUnit and C_Map.GetBestMapForUnit("player")
  return m or 0
end
local function Quiet()
  if (InCombatLockdown and InCombatLockdown()) or (UnitAffectingCombat and UnitAffectingCombat("player")) then return true end
  if IsInInstance and IsInInstance() then return true end
  if UnitIsAFK and UnitIsAFK("player") then return true end
  return false
end

-- Every few seconds while a volunteer (V.Tick): a Collector's announcement, a Scanner's hand-off.
function V.Tick()
  if not V.On() or Quiet() then return end
  local now = GetTime()
  -- (a Scanner announces too, "S": no hand-offs come to it)
  if now - lastAnnounce >= V.ANNOUNCE_EVERY then
    lastAnnounce = now
    local msg = (V.Role() == "collector" and "C\t" or "S\t") .. Zone()
    local ch = V.ChannelId()
    if ch then Send(msg, "CHANNEL", ch) end
    if IsInGuild and IsInGuild() then Send(msg, "GUILD") end
    if IsInRaid and IsInRaid() then Send(msg, "RAID") elseif IsInGroup and IsInGroup() then Send(msg, "PARTY") end
  end
  if now - lastHandoff >= V.HANDOFF_EVERY then
    local to = V.CollectorNear(now)
    if to then
      lastHandoff = now
      V.HandOff(to)
    end
  end
end

-- A Collector heard in the player's zone within HEARD_FOR, other than the player: its name, or nil.
function V.CollectorNear(now)
  local zone, me = Zone(), UnitName and UnitName("player")
  for who, c in pairs(V.collectors) do
    if who ~= me and c.zone == zone and now - c.at <= V.HEARD_FOR and not V.IsOffline(who, now) then return who end
  end
  return nil
end

-- The player's notes not handed on yet, up to BATCH, whispered to `to`. The batch's id, or nil (nothing to send).
function V.HandOff(to)
  if V.IsOffline(to) then return nil end
  local list, keys = {}, {}
  local store = V.Store()
  -- (the NPC records, then the typed ones: objects, NPCs worth their own line, links, flips)
  local tables = { { "records", store.records } }
  for _, code in ipairs(V.TYPE_ORDER) do
    local tbl = store[V.TYPES[code].tbl]
    if type(tbl) == "table" then tables[#tables + 1] = { V.TYPES[code].tbl, tbl, code } end
  end
  for _, tt in ipairs(tables) do
    for k, r in pairs(tt[2]) do
      if type(r) == "table" and not r.sent and not r.tags and (not tt[3] or V.TypedOk(tt[3], r)) then -- (the player's own: a Collector's merged ones are its to submit)
        if tt[3] then r.t = r.t or tt[3] end
        list[#list + 1], keys[#keys + 1] = r, { tt[1], k }
        if #list >= V.BATCH then break end
      end
    end
    if #list >= V.BATCH then break end
  end
  if not list[1] then return nil end
  local batch = To36(math.floor(GetTime() * 1000) % 2176782336)
  pending[batch], pendingTo[batch] = keys, to
  for _, msg in ipairs(V.Chunks(batch, V.Pack(list))) do Send(msg, "WHISPER", to) end
  return batch
end

-- An addon message received.
function V.OnMessage(prefix, text, channel, sender)
  if prefix ~= V.PREFIX or type(text) ~= "string" then return end
  local me = UnitName and UnitName("player")
  local short = sender and tostring(sender):match("^([^-]+)") or sender
  if short == me then return end
  local kind, a, b, c = strsplit("\t", text)
  -- (V.OnHeard: VolunteersHello.lua's hook; an "H" from an older build goes nowhere else)
  if (kind == "H" or kind == "C" or kind == "S") and V.OnHeard then pcall(V.OnHeard, sender, kind, a) end
  if not V.On() then return end
  local now = GetTime()
  if kind == "C" then
    V.collectors[sender] = { zone = tonumber(a) or 0, at = now }
    local h = V.heard[sender] or {}
    h.role, h.zone, h.at = "collector", tonumber(a) or 0, now
    V.heard[sender] = h
  elseif kind == "R" and channel == "WHISPER" and V.Role() == "collector" then
    local i, n = (b or ""):match("^(%d+)/(%d+)$")
    i, n = tonumber(i), tonumber(n)
    if not (a and i and n and n >= 1 and n <= 64 and i >= 1 and i <= n and c) then return end
    local key = sender .. "\t" .. a
    local inc = incoming[key]
    if not inc or now - inc.at > 120 then
      inc = { n = n, got = 0, parts = {}, at = now }
      incoming[key] = inc
    end
    if not inc.parts[i] then inc.parts[i], inc.got = c, inc.got + 1 end
    if inc.got < inc.n then return end
    incoming[key] = nil
    local list = V.Unpack(table.concat(inc.parts))
    local hour = math.floor(now / 3600)
    local ps = perSender[sender]
    if not ps or ps.hour ~= hour then ps = { hour = hour, count = 0 } perSender[sender] = ps end
    if ps.count + #list > V.PER_SENDER_HOUR then return end
    ps.count = ps.count + #list
    V.Merge(list, V.Tag(sender))
    local h = V.heard[sender] or { role = "scanner" }
    h.at, h.records = now, (h.records or 0) + #list
    V.heard[sender] = h
    Send("A\t" .. a, "WHISPER", sender)
  elseif kind == "A" and channel == "WHISPER" then
    local keys = pending[a]
    if not keys then return end
    pending[a], pendingTo[a] = nil, nil
    local store = V.Store()
    local stamp = time and time() or 0
    for _, k in ipairs(keys) do
      local tbl = store[k[1]]
      if type(tbl) == "table" and tbl[k[2]] then tbl[k[2]].sent = stamp end
    end
  end
end

-- (the timer and the messages: while a volunteer only, V.Refresh)
local ticker, listener
local refresh = V.Refresh
function V.Refresh()
  refresh()
  V.WatchOffline() -- (a hand-off's whisper to a player gone: its error hidden, V.OfflineFilter)
  -- (the messages heard while a volunteer: VolunteersHello.lua's V.Listening)
  if V.On() or (V.Listening and V.Listening()) then
    local register = C_ChatInfo and C_ChatInfo.RegisterAddonMessagePrefix or RegisterAddonMessagePrefix
    if register then pcall(register, V.PREFIX) end
    if not listener and CreateFrame then
      listener = CreateFrame("Frame")
      listener:RegisterEvent("CHAT_MSG_ADDON")
      listener:SetScript("OnEvent", function(_, _, prefix, text, channel, sender)
        pcall(V.OnMessage, prefix, text, channel, sender)
      end)
    end
  end
  if not V.On() then
    if ticker then ticker:Cancel() ticker = nil end
    return
  end
  if not ticker and C_Timer and C_Timer.NewTicker then
    ticker = C_Timer.NewTicker(5, function() pcall(V.Tick) end)
  end
end
V.pending = function() return pending end

-- Whether `name` (as whispered, or heard: "Name-Realm") is marked offline now.
local function Short(name) return type(name) == "string" and (name:match("^([^-]+)") or name):lower() or nil end
function V.IsOffline(name, now)
  local till = V.offline[name]
  return till ~= nil and (now or GetTime()) < till
end
-- The names whispered within WHISPERED_FOR that `name` (as the game's error gives it: "Name" or "Name-Realm") is.
function V.WhisperedAs(name, now)
  now = now or GetTime()
  local out, want, full = {}, Short(name), type(name) == "string" and name:find("-", 1, true)
  for who, at in pairs(whispered) do
    if now - at > V.WHISPERED_FOR then
      whispered[who] = nil
    elseif who == name or (not full and Short(who) == want) then
      out[#out + 1] = who
    end
  end
  return out
end
-- The game said `name` isn't playing: left alone OFFLINE_FOR, no longer a Collector near, its batch waiting for an
-- answer dropped (its records go again later) and its chunks still queued not sent. The names it was.
function V.PlayerOffline(name, now)
  now = now or GetTime()
  local list = V.WhisperedAs(name, now)
  for _, who in ipairs(list) do
    V.offline[who] = now + V.OFFLINE_FOR
    V.collectors[who] = nil
    for batch, to in pairs(pendingTo) do
      if to == who then pending[batch], pendingTo[batch] = nil, nil end
    end
    local I = ns.Import
    if I and I.Unqueue then I.Unqueue(V.PREFIX, "WHISPER", who) end
  end
  return list
end
-- The game's "No player named '%s' is currently playing." (ERR_CHAT_PLAYER_NOT_FOUND_S, in the game's language) as a
-- pattern: the name, or nil when the text isn't it.
function V.NotPlayingName(msg)
  local fmt = rawget(_G, "ERR_CHAT_PLAYER_NOT_FOUND_S")
  if type(fmt) ~= "string" or type(msg) ~= "string" or not fmt:find("%s", 1, true) then return nil end
  local pat = (fmt:gsub("([%^%$%(%)%.%[%]%*%+%-%?])", "%%%1"))
  pat = "^" .. (pat:gsub("%%s", "(.+)", 1)) .. "$"
  return msg:match(pat)
end
-- The chat filter: the error hidden only for a name we whispered (a hand-off's) within WHISPERED_FOR.
function V.OfflineFilter(_, _, msg, ...)
  local name = V.NotPlayingName(msg)
  if not name then return false, msg, ... end
  local ok, list = pcall(V.PlayerOffline, name)
  if ok and list and list[1] then return true end
  return false, msg, ...
end
local watching = false
function V.WatchOffline()
  if watching then return end
  local add = (ChatFrameUtil and ChatFrameUtil.AddMessageEventFilter) or rawget(_G, "ChatFrame_AddMessageEventFilter")
  if not add then return end
  watching = true
  add("CHAT_MSG_SYSTEM", V.OfflineFilter)
end
