-- Data volunteers, the hand-offs (1.4.6, items 187/194; docs/volunteers.md section 3). Addon messages only, under
-- our own prefix V.PREFIX, through Import.lua's paced queue (the client's limits). Nothing while Neither.
--
-- Collectors announce themselves every ANNOUNCE_EVERY seconds: "C\t<zone>" (Scanners "S\t<zone>", so other volunteers know) on the hidden volunteers' channel (joined by
-- volunteers only, Kooki3z 2026-12-01 "Yes: volunteers auto-join the hidden addon channel"), and on GUILD / PARTY /
-- RAID when in one. A Scanner (a Collector too, its own notes) that heard a Collector in its zone within HEARD_FOR
-- whispers it its notes not yet handed on: out of combat, never in an instance, never while AFK; at most BATCH records
-- a hand-off, a hand-off every HANDOFF_EVERY seconds. The notes go as "R\t<batch>\t<i>/<n>\t<chunk>", the batch's
-- records packed (V.Pack) and cut into chunks under the 255-byte limit. The Collector keeps them (V.Merge) and answers
-- "A\t<batch>"; only then are they marked handed on at the Scanner (a Scanner keeps nothing to submit: they go when
-- the cap needs room). A Collector takes at most PER_SENDER_HOUR records an hour from one sender; anything malformed
-- or out of range is dropped. Senders are never kept: each record keeps short tags of who reported it (V.Tag, a hash),
-- so the pipeline can count independent reports (3 before an NPC ships) without anyone's name.
--
-- Collectors share with each other (1.4.7, Kooki3z 2026-12-04: "we can't depend on all collectors to actually send the
-- data so it probably should be shared between collectors"). Only a Collector whose player runs the AzerothGPS
-- Collector app uploads, so a Collector hands on its own notes AND what it merged (their tags kept) to the other
-- Collectors it hears, as a Scanner does. Each record keeps `to`: the tags (V.Tag hashes, never names) of the
-- Collectors that have it, the one it came from among them, so nothing goes back where it came from or twice to the
-- same one; a record goes to at most SHARE_MAX Collectors from each holder, and stops once an uploading one has it
-- (`up`). A record that gains a new reporter's tag starts over (`to` and `up` cleared): bounded, as tags only grow
-- (TAGS_MAX). A Scanner's note, once with a Collector, goes again only to one that uploads. A Collector that uploads
-- (the setting `volunteerUploads`: the addon itself can't tell) says so,
-- "C\t<zone>\tu", and is handed to first. The hand-off's chunks carry the sender's zone and role at their end,
-- "R\t<batch>\t<i>/<n>\t<chunk>\t<zone>\t<s|c[u]>": 1.4.6 clients read the first four fields only.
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
V.SHARE_MAX = 4 -- (Collectors one holder hands a record to, at most: an uploading one besides)
V.MERGE_PER_FRAME = 20 -- (records merged from hand-offs a frame: the rest the frames after)
V.changed = V.changed or 0 -- (bumped whenever the store changes: a hand-off with nothing new isn't looked for again)
V.CHANNEL_WAIT = 6 -- (tries, a few seconds apart, for the volunteers' channel's join before saying it without it)
-- Every volunteer heard this session, for a viewer addon to show:
-- [sender] = { role = "collector" / "scanner", zone, at, records (handed to us) }. Names stay in memory only, never
-- saved and never in what's submitted.
V.heard = {}

V.collectors = {} -- [sender] = { zone, at, u (it uploads), last (handed to) } heard
local sentHour = {} -- [recipient] = { hour, count }: never more than its PER_SENDER_HOUR to one
local announceWait = 0
local incoming = {} -- [sender .. batch] = { n, got, parts, at }
local mergeQ, draining = {}, false -- (hand-offs received, merged a few records a frame: V.DrainIncoming)
local emptyAt = {} -- [recipient] = { v, up, role }: the store's V.changed when it last had nothing for it
local perSender = {} -- [sender] = { hour, count }
local lastAnnounce, lastHandoff, lastSweep = -math.huge, -math.huge, -math.huge
local pending = {} -- [batch] = { keys, who, tag, up, at } sent, waiting for its answer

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
-- The player's own tag, as a Collector hearing them tags them: the sender it's told, "First Surname" on WoW Forever
-- (UnitName's second value is a surname there, not a realm: ns.PlayerName), else "Name-Realm"; nil while unknown.
function V.MyTag()
  local name, second = nil, nil
  if UnitName then name, second = UnitName("player") end
  if type(name) ~= "string" or name == "" then return nil end
  if type(second) == "string" and second ~= "" and ns.PlayerName then return V.Tag(ns.PlayerName()) end
  local realm = GetNormalizedRealmName and GetNormalizedRealmName()
  if type(realm) ~= "string" or realm == "" then return nil end
  return V.Tag(name .. "-" .. realm)
end
-- Whether `sender` (an addon message's, a Collector's name) is the player: "Name-Realm", "First Surname" (WoW
-- Forever), or the first name alone.
function V.IsMe(sender)
  if type(sender) ~= "string" then return false end
  local first = UnitName and UnitName("player")
  local whole = ns.PlayerName and ns.PlayerName() or first
  local short = sender:match("^([^-]+)") or sender
  return short == whole or short == first or sender == whole
end
-- A record's `to` (the Collectors that have it): { [tag] = true } (looked up without making anything).
local function Has(set, tag)
  return type(set) == "table" and tag ~= nil and set[tag] == true
end
local function AddTo(set, tag)
  if not tag then return set end
  set = type(set) == "table" and set or {}
  set[tag] = true
  return set
end
local function CountTo(set)
  if type(set) ~= "table" then return 0 end
  local n = 0
  for _ in pairs(set) do n = n + 1 end
  return n
end
V.HasTo, V.AddTo, V.CountTo = Has, AddTo, CountTo
-- Whether every tag in `from` is in `have` already (the same reports, come round again: their count isn't added).
local function Known(from, have)
  if type(have) ~= "table" then return false end
  for _, t in ipairs(from) do
    local seen = false
    for _, x in ipairs(have) do if x == t then seen = true end end
    if not seen then return false end
  end
  return true
end
-- Tags `from` into record `have`'s; a new one starts its sharing over (`to`, `up`). True when one was new.
local function MergeTags(have, from)
  have.tags = have.tags or {}
  local new = false
  for _, t in ipairs(from) do
    if t and #have.tags < V.TAGS_MAX then
      local seen = false
      for _, x in ipairs(have.tags) do if x == t then seen = true end end
      if not seen then have.tags[#have.tags + 1], new = t, true end
    end
  end
  if new then have.to, have.up = nil, nil end
  return new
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
  V.changed = V.changed + 1
  local ty = V.TYPES[r.t]
  local store = V.Store()
  store[ty.tbl] = type(store[ty.tbl]) == "table" and store[ty.tbl] or {}
  local tbl = store[ty.tbl]
  local key = V.KeyOf(r.t, r)
  local have = tbl[key]
  if have then
    -- (the same reports come round again from another Collector: their count isn't added twice)
    local known = tags and Known(tags, have.tags)
    -- (the player's own record, untagged, gets their own tag before others' come in: they reported it too)
    if tags and not have.tags then
      local me = V.MyTag()
      if me then have.tags = { me } end
    end
    have.n = known and math.max(have.n or 1, r.n or 1) or ((have.n or 1) + (r.n or 1))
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
  if tags then MergeTags(have, tags) end
  if not noTrim then V.TrimTable(tbl, V.CAPS and V.CAPS[ty.tbl] or V.MAX_RECORDS) end
  return have
end

-- Everything collected as one text (a viewer's export, the pipeline's file): "AGPSC2" and every record packed.
function V.ExportText()
  local t = rawget(_G, "AzerothGPS_Collected")
  if type(t) ~= "table" then return V.HEADER2 end
  local list = {}
  -- (1.4.7: a regular-game NPC's old records, kept but not sent: Volunteers.lua's V.SkipRecord)
  for _, r in pairs(type(t.records) == "table" and t.records or {}) do
    if not V.SkipRecord(r) then list[#list + 1] = r end
  end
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

-- Records from `tag` into the store (a Collector's): one per NPC, cell and level, as V.Note keeps them. How many, and
-- the records kept (for their `to`).
function V.Merge(list, tag)
  local recs = V.Store().records
  local n, kept, touched = 0, {}, {}
  V.changed = V.changed + 1
  for _, r in ipairs(list) do
    -- (who reported it: the tags it came with (a Collector's merged ones), else the sender's own)
    local from = (type(r.tags) == "table" and r.tags[1]) and r.tags or { tag }
    if r.t then
      kept[#kept + 1] = V.MergeTyped(r, from, true) -- (each table trimmed once, below)
      touched[V.TYPES[r.t].tbl] = true
      n = n + 1
    else
    local key = string.format("%d:%d:%d:%d:%s", r.id, r.cont, math.floor(r.x / V.CELL_YD), math.floor(r.y / V.CELL_YD),
      tostring(r.level or "?"))
    local have = recs[key]
    if have then
      local known = Known(from, have.tags)
      if not have.tags then -- (the player's own: their tag first)
        local me = V.MyTag()
        have.tags = me and { me } or {}
      end
      have.n = known and math.max(have.n or 1, r.n) or ((have.n or 1) + r.n)
      if r.last > (have.last or 0) then have.last = r.last end
      if r.first < (have.first or math.huge) then have.first = r.first end
      if r.prec < (have.prec or math.huge) then have.x, have.y, have.z, have.prec = r.x, r.y, r.z, r.prec end
    else
      have = { id = r.id, name = r.name, cont = r.cont, x = r.x, y = r.y, z = r.z, prec = r.prec, react = r.react,
        level = r.level, first = r.first, last = r.last, n = r.n }
      recs[key] = have
    end
    MergeTags(have, from)
    kept[#kept + 1] = have
    n = n + 1
    end
  end
  -- (each table trimmed once for the whole batch)
  V.Trim(recs)
  local store = V.Store()
  for name in pairs(touched) do
    if name ~= "records" and type(store[name]) == "table" then
      V.TrimTable(store[name], V.CAPS and V.CAPS[name] or V.MAX_RECORDS)
    end
  end
  return n, kept
end

-- The messages of a batch: "R\t<batch>\t<i>/<n>\t<chunk>", and since 1.4.7 "\t<zone>\t<role>" after (`zone` and
-- `role` given: the sender's map and "s" a Scanner, "c" a Collector, "cu" one that uploads; 1.4.6 reads up to <chunk>).
function V.Chunks(batch, packed, zone, role)
  local parts = {}
  for i = 1, math.max(1, math.ceil(#packed / V.CHUNK)) do
    parts[i] = packed:sub((i - 1) * V.CHUNK + 1, i * V.CHUNK)
  end
  local tail = zone and string.format("\t%d\t%s", math.floor(tonumber(zone) or 0), tostring(role or "s")) or ""
  local out = {}
  for i, p in ipairs(parts) do out[i] = string.format("R\t%s\t%d/%d\t%s", batch, i, #parts, p) .. tail end
  return out
end

local function Send(msg, channel, target, onSent)
  local I = ns.Import
  if I and I.Queue then return I.Queue(V.PREFIX, msg, channel, target, onSent) end
end

-- A volunteer who logged off (1.4.7, Kooki3z 2026-12-04: his chat filled with "No player named '...' is currently
-- playing.", a Collector gone but still heard within HEARD_FOR, whispered every HANDOFF_EVERY): the game's
-- not-found answer to one of our whispers drops that name at once (V.WentOffline: from the Collectors, its batches
-- waiting for an answer, their chunks not sent yet) and nothing whispers it for OFFLINE_FOR, or until it's heard
-- again. That answer is hidden from the chat when it's about a name we whispered within WHISPERED_FOR; the player's
-- own whispers' answers still show. A batch's first chunk goes alone and the rest CHUNK_WAIT later, unless it's gone.
-- The minute counts from when the whisper went to the game (issue #1089): one held in the send queue (the game's
-- throttle) past WHISPERED_FOR is still ours when its answer comes.
V.OFFLINE_FOR = 600
V.WHISPERED_FOR = 60
V.CHUNK_WAIT = 1
V.offline = {} -- [name] = when the game said it isn't online
local whispered = {} -- [name] = when we last whispered it
local function Lower(name) return string.lower(tostring(name):match("^([^-]+)") or tostring(name)) end
-- Whether `name` is offline as far as we know.
function V.Offline(name)
  local t = name and V.offline[name]
  if t and GetTime() - t < V.OFFLINE_FOR then return true end
  if t then V.offline[name] = nil end
  return false
end
-- Our whisper to `to`, unless it's offline: true when queued.
function V.Whisper(msg, to)
  local I = ns.Import
  if not to or V.Offline(to) or (I and I.BadTarget and I.BadTarget(ns.WhisperTarget and ns.WhisperTarget(to) or to)) then
    return false
  end
  whispered[to] = GetTime()
  Send(msg, "WHISPER", to, function() whispered[to] = GetTime() end)
  return true
end
-- The name we whispered within WHISPERED_FOR that the game's `name` is (as we whispered it, or its short name), or nil.
function V.OurWhisper(name)
  if type(name) ~= "string" or name == "" then return nil end
  local now = GetTime()
  if whispered[name] and now - whispered[name] <= V.WHISPERED_FOR then return name end
  local short = Lower(name)
  for who, at in pairs(whispered) do
    if now - at <= V.WHISPERED_FOR and Lower(who) == short then return who end
  end
  return nil
end
-- The game's not-found answer's pattern, from its own (translated) text: nil when it has none.
function V.NotFoundPattern()
  local s = _G.ERR_CHAT_PLAYER_NOT_FOUND_S
  if type(s) ~= "string" or s == "" then return nil end
  s = s:gsub("%%%d%$s", "%%s") -- ("%1$s" in some languages)
  local i = s:find("%s", 1, true)
  if not i then return nil end
  local function Esc(t) return (t:gsub("([%^%$%(%)%.%[%]%*%+%-%?%%])", "%%%1")) end
  return "^" .. Esc(s:sub(1, i - 1)) .. "(.+)" .. Esc(s:sub(i + 2)) .. "$"
end
-- The name a system message `msg` says isn't online, when it's one we whispered: else nil.
function V.NotFoundOurs(msg)
  local pat = type(msg) == "string" and V.NotFoundPattern()
  local name = pat and msg:match(pat)
  return name and V.OurWhisper(name) or nil
end

-- The volunteers' hidden channel never takes a number the game's own channels use (1.4.7.1: a player's "/1 was
-- overwritten with the AGPS Volunteer channel"). The game gives a channel joined the lowest number free, and at login
-- its own (General, Trade, LocalDefense, LookingForGroup...) come in a few seconds after the player enters the world:
-- a join before them took /1 and pushed General down. So:
-- - nothing is joined before the game's channels are in: one of them joined (the game's notice for a zone channel,
--   CHANNEL_UI_UPDATE, or found in the channel list) and JOIN_SETTLE seconds more for the rest, or JOIN_DELAY seconds
--   after entering the world (or after volunteering started) when that never comes;
-- - nor while the number it would get is LOW_CHANNELS or below, or below one of the game's channels' numbers (the
--   game's, disabled ones too: Trade outside a city keeps its number). The player's own channels are never left or
--   moved: their numbers only count as taken;
-- - our channel already at such a number (a /reload after 1.4.7's join keeps it) is left: the game's own channels
--   get their numbers back at the next login, and it joins again after them then;
-- - never while Neither: the channel is left as Neither is picked (V.Refresh).
V.LOW_CHANNELS = 4
V.JOIN_SETTLE = 2
V.JOIN_DELAY = 20
V.MAX_CHANNELS = 20
local joinFrom, gameAt -- (when volunteering started or the world was entered; when a game channel was seen in)

-- The game's own channel names here (EnumerateServerChannels: General, Trade... as this client names them), as a set.
local function ServerNames()
  local set = {}
  if EnumerateServerChannels then
    local list = { pcall(EnumerateServerChannels) }
    if list[1] then
      for i = 2, #list do
        if type(list[i]) == "string" then set[list[i]] = true end
      end
    end
  end
  return set
end
-- Whether channel `name` (as the channel list gives it: "General" or "General - Durotar") is one of the game's own.
local function IsServerChannel(name, set)
  if type(name) ~= "string" then return false end
  local base = name:match("^(.-) %- ") or name
  return set[base] or set[name] or false
end
-- The channel list: { [number] = name } (ours included), whether the client gives it, and the highest number of the
-- game's own channels in it (0: none).
function V.ChannelList()
  if not GetChannelList then return {}, false, 0 end
  local raw = { pcall(GetChannelList) }
  if not raw[1] then return {}, false, 0 end
  local set, taken, top = ServerNames(), {}, 0
  local i = 2
  while raw[i] ~= nil do
    local id, name = raw[i], raw[i + 1]
    if type(id) == "number" then
      taken[id] = name or true
      if IsServerChannel(name, set) and id > top then top = id end
    end
    -- (triples: number, name, disabled)
    i = i + 3
  end
  return taken, true, top
end
-- Whether the game's own channels are in by now (one of them in the channel list).
function V.GameChannelsIn()
  local _, known, top = V.ChannelList()
  return known and top > 0 or false
end
-- The lowest number of the game's own and above which ours must be: LOW_CHANNELS, or the game's highest above it.
local function Floor(top) return math.max(V.LOW_CHANNELS, top or 0) end
-- Whether channel number `id` (ours) sits where the game's channels belong.
function V.ChannelTooLow(id)
  if not id or id == 0 then return false end
  local _, known, top = V.ChannelList()
  if not known then return false end -- (no channel list from this client: nothing to go by)
  return id <= Floor(top)
end
-- The number a join would get now (the lowest free one, ours counted free), or nil with no channel list.
function V.NextChannelNumber()
  local taken, known = V.ChannelList()
  if not known then return nil end
  for n = 1, V.MAX_CHANNELS do
    local name = taken[n]
    if name == nil or name == V.CHANNEL then return n end
  end
  return V.MAX_CHANNELS + 1
end
-- The game's channels in (or waited for long enough): a join may go now.
function V.ChannelReady(now)
  now = now or GetTime()
  joinFrom = joinFrom or now
  if not gameAt and V.GameChannelsIn() then gameAt = now end
  if gameAt and now - gameAt >= V.JOIN_SETTLE then return true end
  return now - joinFrom >= V.JOIN_DELAY
end
-- (the events: the world entered, the game's channel notices)
function V.OnChannelEvent(ev, text, ...)
  local now = GetTime()
  if ev == "PLAYER_ENTERING_WORLD" then
    if not V.enteredWorld then V.enteredWorld, joinFrom = true, now end
  elseif ev == "CHAT_MSG_CHANNEL_NOTICE" then
    -- (text, sender, language, channel, target, flags, zoneChannelID, number, base name)
    local zoneId, _, base = select(6, ...)
    if (text == "YOU_CHANGED" or text == "YOU_JOINED") and base ~= V.CHANNEL and (tonumber(zoneId) or 0) ~= 0 then
      gameAt = gameAt or now
    end
  elseif ev == "CHANNEL_UI_UPDATE" then
    if not gameAt and V.GameChannelsIn() then gameAt = now end
  end
end
-- (for the tests: a new session's clocks)
function V.ChannelReset()
  joinFrom, gameAt, V.enteredWorld = nil, nil, nil
end
-- Our channel left, when the player is in it (Neither, or at a number the game's channels need). True when left.
function V.LeaveChannel()
  local id = GetChannelName and GetChannelName(V.CHANNEL)
  if not id or id == 0 then return false end
  if LeaveChannelByName then pcall(LeaveChannelByName, V.CHANNEL) end
  return true
end

-- The volunteers' channel's number, joined (hidden from the chat frames) when not yet and it may be (above); nil when
-- it can't be yet.
function V.ChannelId()
  if not V.On() then return nil end
  if not V.ChannelReady() then return nil end
  local id = GetChannelName and GetChannelName(V.CHANNEL)
  if id and id ~= 0 and V.ChannelTooLow(id) then
    V.LeaveChannel()
    return nil
  end
  if (not id or id == 0) and JoinTemporaryChannel then
    local n = V.NextChannelNumber()
    if n then
      local _, _, top = V.ChannelList()
      if n <= Floor(top) then return nil end -- (it would take one of the game's numbers: not this session)
    end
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
-- Whether the player's Collector uploads (the setting `volunteerUploads`, for a player known to run the AzerothGPS
-- Collector app; the addon can't see the app, which never writes into the game's folder).
function V.Uploads()
  local st = ns.settings and ns.settings.gps
  return V.Role() == "collector" and st and st.volunteerUploads == true or false
end
local function RoleFlag()
  if V.Role() ~= "collector" then return "s" end
  return V.Uploads() and "cu" or "c"
end
local function Quiet()
  if (InCombatLockdown and InCombatLockdown()) or (UnitAffectingCombat and UnitAffectingCombat("player")) then return true end
  if IsInInstance and IsInInstance() then return true end
  if UnitIsAFK and UnitIsAFK("player") then return true end
  return false
end

-- The session's own tables let go of what's done with (in memory only; the saved store is never touched): a batch
-- never answered within HEARD_FOR (its records stay not handed on: they go again), a batch never finished, a past
-- hour's counts, old whispers, an offline mark run out, a Collector not heard for HEARD_FOR (and what was noted
-- about handing to it), a volunteer not heard for HEARD_KEEP. Without it a long session's tables only grew
-- (test_volunteers_soak.py).
V.SWEEP_EVERY, V.HEARD_KEEP, V.INCOMING_FOR = 60, 3600, 120
function V.Sweep(now)
  now = now or GetTime()
  for b, p in pairs(pending) do
    if now - (p.at or 0) > V.HEARD_FOR then pending[b] = nil end
  end
  for k, inc in pairs(incoming) do
    if now - inc.at > V.INCOMING_FOR then incoming[k] = nil end
  end
  local hour = math.floor(now / 3600)
  for who, ps in pairs(perSender) do
    if ps.hour ~= hour then perSender[who] = nil end
  end
  for who, sh in pairs(sentHour) do
    if sh.hour ~= hour then sentHour[who] = nil end
  end
  for who, at in pairs(whispered) do
    if now - at > V.WHISPERED_FOR then whispered[who] = nil end
  end
  for who, at in pairs(V.offline) do
    if now - at >= V.OFFLINE_FOR then V.offline[who] = nil end
  end
  for who, c in pairs(V.collectors) do
    if now - (c.at or 0) > V.HEARD_FOR then V.collectors[who] = nil end
  end
  for who in pairs(emptyAt) do
    if not V.collectors[who] then emptyAt[who] = nil end
  end
  for who, h in pairs(V.heard) do
    if now - (h.at or 0) > V.HEARD_KEEP then V.heard[who] = nil end
  end
end

-- Every few seconds while a volunteer (V.Tick): a Collector's announcement, a Scanner's hand-off; the sweep, every
-- SWEEP_EVERY, in combat and instances too.
function V.Tick()
  if not V.On() then return end
  local now = GetTime()
  if now - lastSweep >= V.SWEEP_EVERY then
    lastSweep = now
    V.Sweep(now)
  end
  if Quiet() then return end
  -- (a Scanner announces too, "S": no hand-offs come to it, but other volunteers know it's there)
  if now - lastAnnounce >= V.ANNOUNCE_EVERY then
    -- (the channel's join answers a moment later, at login most of all: the announcement waits for it a few ticks,
    -- else the first one went nowhere and nobody heard the player for ANNOUNCE_EVERY)
    local ch = V.ChannelId()
    if not ch and not V.ChannelReady(now) then
      -- (the game's channels not in yet: no join, and the tries wait too)
    elseif ch or announceWait >= V.CHANNEL_WAIT then
      lastAnnounce, announceWait = now, 0
      local msg = (V.Role() == "collector" and ("C\t" .. Zone() .. (V.Uploads() and "\tu" or ""))) or ("S\t" .. Zone())
      if ch then
        Send(msg, "CHANNEL", ch)
        if V.AskWho then V.AskWho(ch) end -- (who's here, once a session: VolunteersWho.lua)
      end
      if IsInGuild and IsInGuild() then Send(msg, "GUILD") end
      if IsInRaid and IsInRaid() then Send(msg, "RAID") elseif IsInGroup and IsInGroup() then Send(msg, "PARTY") end
    else
      announceWait = announceWait + 1
    end
  end
  if now - lastHandoff >= V.HANDOFF_EVERY then
    local list = V.CollectorsNear(now)
    if list[1] then lastHandoff = now end
    for _, to in ipairs(list) do
      if V.HandOff(to) then break end
    end
  end
end

-- The Collectors heard in the player's zone within HEARD_FOR, other than the player: the ones that upload first, then
-- the one handed to longest ago.
function V.CollectorsNear(now)
  local zone = Zone()
  local list = {}
  for who, c in pairs(V.collectors) do
    if not V.IsMe(who) and c.zone == zone and now - c.at <= V.HEARD_FOR and not V.Offline(who) then
      list[#list + 1] = who
    end
  end
  table.sort(list, function(a, b)
    local ca, cb = V.collectors[a], V.collectors[b]
    if (ca.u and 1 or 0) ~= (cb.u and 1 or 0) then return ca.u and true or false end
    if (ca.last or 0) ~= (cb.last or 0) then return (ca.last or 0) < (cb.last or 0) end
    return a < b
  end)
  return list
end
-- The best of them: its name, or nil.
function V.CollectorNear(now) return V.CollectorsNear(now)[1] end

-- Whether record `r` (of typed table `code`, nil the NPC records) goes to the Collector tagged `tag` (`up`: it uploads).
function V.ShareOk(r, code, tag, up)
  if type(r) ~= "table" or (code and not V.TypedOk(code, r)) then return false end
  if r.up or Has(r.to, tag) then return false end -- (an uploading Collector has it; this one has it, or gave it us)
  if V.Role() ~= "collector" then return not r.sent or up and true or false end -- (a Scanner's: then to an uploader)
  return up and true or CountTo(r.to) < V.SHARE_MAX
end

-- The records `to` (a Collector's name) hasn't had yet (V.ShareOk), up to BATCH and its hour's PER_SENDER_HOUR,
-- whispered to it. The batch's id, or nil (nothing to send).
function V.HandOff(to)
  local list, keys = {}, {}
  local store = V.Store()
  local tag, c = V.Tag(to), V.collectors[to]
  local up = c and c.u or false
  local now = GetTime()
  local hour = math.floor(now / 3600)
  local sh = sentHour[to]
  if not sh or sh.hour ~= hour then sh = { hour = hour, count = 0 } sentHour[to] = sh end
  local most = math.min(V.BATCH, V.PER_SENDER_HOUR - sh.count)
  if most <= 0 then return nil end
  -- (nothing changed since it last had nothing for this one: not looked through again)
  local e = emptyAt[to]
  if e and e.v == V.changed and e.up == up and e.role == V.Role() then return nil end
  local me = V.MyTag()
  -- (the NPC records, then the typed ones: objects, NPCs worth their own line, links, flips)
  local tables = { { "records", store.records } }
  for _, code in ipairs(V.TYPE_ORDER) do
    local tbl = store[V.TYPES[code].tbl]
    if type(tbl) == "table" then tables[#tables + 1] = { V.TYPES[code].tbl, tbl, code } end
  end
  for _, tt in ipairs(tables) do
    for k, r in pairs(tt[2]) do
      if V.ShareOk(r, tt[3], tag, up) and not V.SkipRecord(r, tt[3]) then -- (the player's own and, a Collector's, what it merged; 1.4.7: never a skipped NPC's)
        if tt[3] then r.t = r.t or tt[3] end
        -- (the player's own gets their tag as it goes: a Collector's upload then counts them once, by it)
        if not r.tags and me then r.tags = { me } end
        list[#list + 1], keys[#keys + 1] = r, { tt[1], k }
        if #list >= most then break end
      end
    end
    if #list >= most then break end
  end
  if c then c.last = now end
  if not list[1] then
    emptyAt[to] = { v = V.changed, up = up, role = V.Role() }
    return nil
  end
  sh.count = sh.count + #list
  local batch = To36(math.floor(now * 1000) % 2176782336)
  pending[batch] = { keys = keys, who = to, tag = tag, up = up, at = now }
  local chunks = V.Chunks(batch, V.Pack(list), Zone(), RoleFlag())
  V.Whisper(chunks[1], to)
  if chunks[2] then
    -- (the rest a moment later, when the first didn't come back as "not online": V.WentOffline drops the batch)
    local function Rest()
      if not pending[batch] or V.Offline(to) then return end
      for i = 2, #chunks do V.Whisper(chunks[i], to) end
    end
    if C_Timer and C_Timer.After then
      C_Timer.After(V.CHUNK_WAIT, function() pcall(Rest) end)
    else
      Rest()
    end
  end
  return batch
end

-- A volunteer heard (an announcement, a hand-off, an answer): in V.heard. `role` "collector" / "scanner"; `zone` its
-- map, when known.
-- Each one heard goes to V.OnHeard(sender, kind, zone) too (VolunteersHello.lua): "C" / "S" and its map.
local function Heard(sender, role, zone, now, uploads)
  local h = V.heard[sender] or {}
  h.role, h.at = role, now
  if zone then h.zone = zone end
  if uploads ~= nil then h.uploads = uploads or nil end
  V.heard[sender] = h
  if V.OnHeard then pcall(V.OnHeard, sender, role == "collector" and "C" or "S", zone) end
  return h
end

-- An addon message received.
function V.OnMessage(prefix, text, channel, sender)
  if prefix ~= V.PREFIX or type(text) ~= "string" then return end
  if V.IsMe(sender) then return end
  if sender and V.offline[sender] then V.offline[sender] = nil end -- (heard again: online)
  local kind, a, b, c, d, e = strsplit("\t", text)
  -- (everything only while a volunteer; 1.4.6's "H" is used for nothing here: passed on to V.OnHeard, else dropped)
  if not V.On() then return end
  if kind == "Q" then
    if V.AnswerWho then V.AnswerWho(sender, a) end -- (who's here: VolunteersWho.lua)
    return
  end
  if kind == "H" then
    if V.OnHeard then pcall(V.OnHeard, sender, kind, a) end
    return
  end
  local now = GetTime()
  if kind == "C" then
    local was = V.collectors[sender]
    V.collectors[sender] = { zone = tonumber(a) or 0, at = now, u = b == "u" or nil, last = was and was.last }
    local h = V.heard[sender] or {}
    h.role, h.zone, h.at, h.uploads = "collector", tonumber(a) or 0, now, b == "u" or nil
    V.heard[sender] = h
    if V.OnHeard then pcall(V.OnHeard, sender, "C", tonumber(a)) end
  elseif kind == "S" then -- (a Scanner: listed too, for a viewer; no hand-offs go to it)
    V.collectors[sender] = nil
    local h = V.heard[sender] or {}
    h.role, h.zone, h.at, h.uploads = "scanner", tonumber(a) or 0, now, nil
    V.heard[sender] = h
    if V.OnHeard then pcall(V.OnHeard, sender, "S", tonumber(a)) end
  elseif kind == "R" and channel == "WHISPER" and V.Role() == "collector" then
    local i, n = (b or ""):match("^(%d+)/(%d+)$")
    i, n = tonumber(i), tonumber(n)
    if not (a and i and n and n >= 1 and n <= 64 and i >= 1 and i <= n and c) then return end
    local key = sender .. "\t" .. a
    local inc = incoming[key]
    if not inc or now - inc.at > V.INCOMING_FOR then
      inc = { n = n, got = 0, parts = {}, at = now }
      incoming[key] = inc
    end
    if not inc.parts[i] then inc.parts[i], inc.got = c, inc.got + 1 end
    if inc.got < inc.n then return end
    incoming[key] = nil
    -- (who sent it, and as what: its chunks say since 1.4.7; a 1.4.6 sender's only whispers a Collector in its own
    -- zone, so it's in ours)
    local role = (e == "c" or e == "cu") and "collector" or (e == "s" and "scanner")
      or (V.heard[sender] and V.heard[sender].role) or "scanner"
    local h = Heard(sender, role, tonumber(d) or Zone(), now, e and (e == "cu") or nil)
    local list = V.Unpack(table.concat(inc.parts))
    local hour = math.floor(now / 3600)
    local ps = perSender[sender]
    if not ps or ps.hour ~= hour then ps = { hour = hour, count = 0 } perSender[sender] = ps end
    if ps.count + #list > V.PER_SENDER_HOUR then return end
    ps.count = ps.count + #list
    -- (merged a few records a frame, answered once all are in: V.DrainIncoming)
    mergeQ[#mergeQ + 1] = { list = list, i = 1, tag = V.Tag(sender), sender = sender, batch = a, h = h }
    V.DrainIncoming()
  elseif kind == "A" and channel == "WHISPER" then
    local p = pending[a]
    if not p or (p.who and p.who ~= sender) then return end
    pending[a] = nil
    Heard(sender, "collector", nil, now, p.up and true or nil)
    local store = V.Store()
    local stamp = time and time() or 0
    V.changed = V.changed + 1
    for _, k in ipairs(p.keys) do
      local tbl = store[k[1]]
      local r = type(tbl) == "table" and tbl[k[2]]
      if type(r) == "table" then
        r.sent = r.sent or stamp
        r.to = AddTo(r.to, p.tag)
        if p.up then r.up = stamp end
      end
    end
  end
end

-- The hand-offs received, merged at most `budget` (MERGE_PER_FRAME) records now and the rest a frame later, each
-- answered once all of it is in. How many hand-offs are left waiting.
function V.DrainIncoming(budget)
  budget = budget or V.MERGE_PER_FRAME
  while mergeQ[1] and budget > 0 do
    local job = mergeQ[1]
    local slice = {}
    while job.i <= #job.list and #slice < budget do
      slice[#slice + 1] = job.list[job.i]
      job.i = job.i + 1
    end
    budget = budget - #slice
    if slice[1] then
      local _, kept = V.Merge(slice, job.tag)
      -- (the sender has them: never handed back to it)
      for _, r in ipairs(kept or {}) do r.to = AddTo(r.to, job.tag) end
    end
    if job.i > #job.list then
      table.remove(mergeQ, 1)
      job.h.records = (job.h.records or 0) + #job.list
      V.Whisper("A\t" .. job.batch, job.sender)
    end
  end
  if mergeQ[1] and not draining and C_Timer and C_Timer.After then
    draining = true
    C_Timer.After(0, function()
      draining = false
      pcall(V.DrainIncoming)
    end)
  end
  return #mergeQ
end

-- `who` isn't online (the game said so to our whisper): dropped from the Collectors and the hand-offs at once; its
-- batches waiting for an answer dropped, their records not marked, so they go to another Collector later; nothing
-- whispered to it for OFFLINE_FOR. True when it was one of ours.
function V.WentOffline(who)
  if not who then return false end
  V.offline[who] = GetTime()
  V.collectors[who] = nil
  emptyAt[who] = nil
  for b, p in pairs(pending) do
    if p.who == who then pending[b] = nil end
  end
  -- (and whatever to it is still waiting in the send queue: Import.lua's, since 1.4.6.2)
  local I = ns.Import
  if I and I.Unqueue then I.Unqueue(V.PREFIX, "WHISPER", who) end
  return true
end

-- (the game's not-found answer to our whispers: hidden from the chat frames, as each frame would show it)
local filtered = false
function V.NotFoundFilter(_, _, msg, ...)
  if V.NotFoundOurs(msg) then return true end
  return false, msg, ...
end
local function FilterOn()
  if filtered then return end
  local add = (ChatFrameUtil and ChatFrameUtil.AddMessageEventFilter) or ChatFrame_AddMessageEventFilter
  if not add then return end
  filtered = true
  pcall(add, "CHAT_MSG_SYSTEM", V.NotFoundFilter)
end

-- (the timer and the messages: while a volunteer only, V.Refresh)
local ticker, listener, chanFrame
local refresh = V.Refresh
function V.Refresh()
  refresh()
  -- (the messages heard while a volunteer only)
  if V.On() then
    local register = C_ChatInfo and C_ChatInfo.RegisterAddonMessagePrefix or RegisterAddonMessagePrefix
    if register then pcall(register, V.PREFIX) end
    if not listener and CreateFrame then
      listener = CreateFrame("Frame")
      listener:RegisterEvent("CHAT_MSG_ADDON")
      pcall(listener.RegisterEvent, listener, "CHAT_MSG_SYSTEM")
      listener:SetScript("OnEvent", function(_, ev, prefix, text, channel, sender)
        if ev == "CHAT_MSG_SYSTEM" then -- (a not-found answer to our whisper: that name dropped)
          local who = V.NotFoundOurs(prefix)
          if who then pcall(V.WentOffline, who) end
          return
        end
        pcall(V.OnMessage, prefix, text, channel, sender)
      end)
    end
    FilterOn()
  end
  if not V.On() then
    if ticker then ticker:Cancel() ticker = nil end
    if chanFrame then chanFrame:UnregisterAllEvents() end
    V.LeaveChannel() -- (Neither: never in the channel, 1.4.7.1)
    return
  end
  if CreateFrame and not chanFrame then
    chanFrame = CreateFrame("Frame")
    chanFrame:SetScript("OnEvent", function(_, ev, ...) pcall(V.OnChannelEvent, ev, ...) end)
  end
  if chanFrame then
    for _, ev in ipairs({ "PLAYER_ENTERING_WORLD", "CHAT_MSG_CHANNEL_NOTICE", "CHANNEL_UI_UPDATE" }) do
      pcall(chanFrame.RegisterEvent, chanFrame, ev)
    end
  end
  joinFrom = joinFrom or GetTime()
  if not ticker and C_Timer and C_Timer.NewTicker then
    ticker = C_Timer.NewTicker(5, function() pcall(V.Tick) end)
  end
end
V.pending = function() return pending end
-- (a whisper the game's send raised an error for, Import.lua: that player let go as one gone offline)
do
  local I = ns.Import
  if I then
    local before = I.OnBadTarget
    I.OnBadTarget = function(prefix, target)
      if before then pcall(before, prefix, target) end
      if prefix ~= V.PREFIX then return end
      V.WentOffline(target)
      -- (and the name as it was heard, when the whisper's target was made from it: "First Surname-Realm")
      for who in pairs(V.collectors) do
        if who ~= target and ns.WhisperTarget and ns.WhisperTarget(who) == target then V.WentOffline(who) end
      end
    end
  end
end
