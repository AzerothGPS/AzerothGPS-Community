-- AzerothGPS players seen (1.4.6, items 212 and 217; docs/volunteers.md section 9). Separate from volunteering: every
-- player with `helloShare` on (Options > General, "Let other AzerothGPS players see I use it", on by default, Kooki3z
-- 2026-12-03) says a tiny hello, the version only ("H\t<version>"), on the volunteers' hidden channel and on GUILD /
-- PARTY / RAID: at login and on entering a new zone, at most once every HELLO_EVERY seconds, never in combat. A player
-- who picked Neither joins the channel for the hellos only: no world data is sent or taken (VolunteersComm.lua still
-- does nothing else while Neither). The volunteers' own announcements (VolunteersComm.lua's "C" and "S") tell which
-- kind of volunteer a player is.
--
-- With `playerIcons` on (Options > General, "Show AzerothGPS icons on players", on by default), a player heard shows an
-- icon left of the name: a Collector the AzerothGPS logo, a Scanner the GPS device, a player who uses AzerothGPS and
-- isn't a volunteer the device in gray; a player not heard (or with the hello off) none. Where: on the player's
-- nameplate (the base plate from NAME_PLATE_UNIT_ADDED / C_NamePlate, so Plater's and Platynator's plates get it too)
-- when the game gives one (friendly players' plates are the player's own setting, and in dungeons, raids and
-- battlegrounds the game keeps friendly plates from addons), and always on the target frame and the mouseover
-- tooltip, which every player has.
--
-- A hello heard with a newer released version (three numbers: a test build's extra fourth is never a release) says
-- once a session "a newer AzerothGPS is out" in the chat (ns.Print: never with Quiet chat on). Names stay in memory
-- only, never saved.
local _, ns = ...
local V = ns.Volunteers
if not V then return end

V.HELLO_EVERY = 300
V.ROLE_FOR = 2 * 300 + 60 -- (a volunteer's role kept this long after its last announcement: two missed, then a user)
V.ICON_SIZE = 16 -- (UI units: about the name text's height)
V.MEDIA = "Interface\\AddOns\\AzerothGPS\\Media\\"
V.users = {} -- [short name] = { ver, role, roleAt, at }: every AzerothGPS player heard this session
local lastHello = -math.huge
local noticed = false

local function S() return ns.settings and ns.settings.gps or {} end
function V.HelloOn() return S().helloShare ~= false end
function V.IconsOn() return S().playerIcons ~= false end
-- Hearing others: while a volunteer (the hand-offs), saying hello, or showing the icons.
function V.Listening() return V.On() or V.HelloOn() or V.IconsOn() end

local function Short(name)
  if type(name) ~= "string" or (ns.IsSecret and ns.IsSecret(name)) then return nil end
  return name:match("^([^-]+)") or name
end

-- The release a version is, as three numbers: nil for a test build's ("1.4.5.3") or anything else when `exact`; the
-- first three numbers otherwise (the player's own, a test build counting as its release).
function V.ReleaseOf(v, exact)
  v = tostring(v or "")
  local a, b, c = v:match(exact and "^(%d+)%.(%d+)%.(%d+)$" or "^(%d+)%.(%d+)%.(%d+)")
  if not a then return nil end
  return { tonumber(a), tonumber(b), tonumber(c) }
end
-- Is heard version `v` a release newer than the player's own?
function V.NewerRelease(v)
  local them, mine = V.ReleaseOf(v, true), V.ReleaseOf(ns.VERSION)
  if not them or not mine then return false end
  for i = 1, 3 do
    if them[i] ~= mine[i] then return them[i] > mine[i] end
  end
  return false
end

-- A message from another AzerothGPS player (VolunteersComm.lua's V.OnMessage, whatever the role): "H" a hello,
-- "C" / "S" a Collector's / Scanner's announcement.
function V.HeardUser(sender, kind, a)
  local who = Short(sender)
  if not who or who == "" then return end
  local now = GetTime()
  local before = V.UserKind(who)
  local u = V.users[who] or {}
  if kind == "H" then
    local ver = type(a) == "string" and a:match("^%d+[%d%.]*$") and #a <= 20 and a or nil
    if not ver then return end
    u.ver = ver
    if not noticed and V.NewerRelease(ver) then
      noticed = true
      local L = ns.L or setmetatable({}, { __index = function(_, k) return k end })
      local fmt = ns.Format or string.format
      if ns.Print then ns.Print(fmt(L["A newer AzerothGPS is out (%s). You have %s."], ver, tostring(ns.VERSION))) end
    end
  elseif kind == "C" or kind == "S" then
    u.role, u.roleAt = kind == "C" and "collector" or "scanner", now
  else
    return
  end
  u.at = now
  V.users[who] = u
  -- (the icons again only when what this player shows changed: every plate redone on each hello heard was part of a
  -- player's stutters, a channel's burst of hellos in one frame; 1.4.6.1)
  if V.UserKind(who) ~= before then V.RefreshIcons() end
end

-- What player `name` is, heard: "collector", "scanner", "user" (AzerothGPS, not a volunteer), or nil (not heard).
function V.UserKind(name)
  local u = V.users[Short(name) or ""]
  if not u then return nil end
  if u.role and GetTime() - (u.roleAt or 0) <= V.ROLE_FOR then return u.role end
  return "user"
end
-- Unit `unit`'s kind: a player other than us, heard; nil else.
function V.UnitKind(unit)
  if not (UnitIsPlayer and UnitIsPlayer(unit)) then return nil end
  if UnitIsUnit and UnitIsUnit(unit, "player") then return nil end
  local ok, name = pcall(UnitName, unit)
  if not ok then return nil end
  return V.UserKind(name)
end

-- Texture `tex` showing kind `kind` (a Collector's logo pixel for pixel: ns.ShowCornerLogo).
function V.ShowKind(tex, kind, size)
  if kind == "collector" and ns.ShowCornerLogo then
    ns.ShowCornerLogo(tex, size or V.ICON_SIZE, tex.GetEffectiveScale and tex:GetEffectiveScale() or 1)
    tex:SetDesaturated(false)
    tex:SetVertexColor(1, 1, 1)
  else
    tex:SetTexture(V.MEDIA .. "Device")
    tex:SetTexCoord(0, 1, 0, 1)
    tex:SetDesaturated(kind == "user")
    if kind == "user" then tex:SetVertexColor(0.75, 0.75, 0.75) else tex:SetVertexColor(1, 1, 1) end
  end
end
-- The text a tooltip gets for `kind`, its icon first.
function V.KindLine(kind)
  local L = ns.L or setmetatable({}, { __index = function(_, k) return k end })
  if kind == "collector" then
    return "|T" .. V.MEDIA .. "CornerLogo16:14:14|t " .. L["AzerothGPS Collector"]
  elseif kind == "scanner" then
    return "|T" .. V.MEDIA .. "Device:14:14|t " .. L["AzerothGPS Scanner"]
  end
  return "|T" .. V.MEDIA .. "Device:14:14:0:0:64:64:0:64:0:64:150:150:150|t " .. L["Uses AzerothGPS"]
end

-- An icon frame on `parent`, kept on it (`parent.agpsUser`).
local function IconOn(parent)
  local f = parent.agpsUser
  if not f then
    f = CreateFrame("Frame", nil, parent)
    f:SetSize(V.ICON_SIZE, V.ICON_SIZE)
    f.tex = f:CreateTexture(nil, "OVERLAY")
    f.tex:SetAllPoints(f)
    parent.agpsUser = f
  end
  return f
end

-- The nameplate of `unit` an addon may use, or nil (none, or one the game keeps from addons).
local function PlateOf(unit)
  if not (C_NamePlate and C_NamePlate.GetNamePlateForUnit) then return nil end
  local ok, plate = pcall(C_NamePlate.GetNamePlateForUnit, unit, issecure and issecure() or false)
  if not ok or not plate then return nil end
  if plate.IsForbidden and plate:IsForbidden() then return nil end
  return plate
end
-- Unit `unit`'s plate's icon, shown or hidden: the plate it's on, or nil.
function V.PlateIcon(unit)
  local plate = PlateOf(unit)
  if not plate then return nil end
  local kind = V.IconsOn() and V.UnitKind(unit) or nil
  if not kind then
    if plate.agpsUser then plate.agpsUser:Hide() end
    return plate
  end
  local f = IconOn(plate)
  V.ShowKind(f.tex, kind)
  -- (left of the name: the name centered over the plate's top, about its half width from the middle)
  local ok, name = pcall(UnitName, unit)
  local half = (ok and type(name) == "string" and not (ns.IsSecret and ns.IsSecret(name))) and (#name * 3.5) or 30
  f:ClearAllPoints()
  f:SetPoint("RIGHT", plate, "TOP", -half - 3, 0)
  f.kind = kind
  f:Show()
  return plate
end

-- The target frame's icon, left of the target's name.
function V.TargetIcon()
  local tf = _G.TargetFrame
  if not tf then return nil end
  local kind = V.IconsOn() and V.UnitKind("target") or nil
  if not kind then
    if tf.agpsUser then tf.agpsUser:Hide() end
    return nil
  end
  local f = IconOn(tf)
  V.ShowKind(f.tex, kind)
  local main = tf.TargetFrameContent and tf.TargetFrameContent.TargetFrameContentMain
  local name = (main and main.Name) or tf.name
  f:ClearAllPoints()
  if name then f:SetPoint("RIGHT", name, "LEFT", -2, 0) else f:SetPoint("BOTTOMLEFT", tf, "TOPLEFT", 4, -4) end
  f:SetFrameLevel((tf.GetFrameLevel and tf:GetFrameLevel() or 0) + 10)
  f.kind = kind
  f:Show()
  return f
end

-- Every icon again (a hello heard, the option changed).
function V.RefreshIcons()
  if C_NamePlate and C_NamePlate.GetNamePlates then
    local ok, plates = pcall(C_NamePlate.GetNamePlates, issecure and issecure() or false)
    if ok and type(plates) == "table" then
      for _, plate in ipairs(plates) do
        local unit = plate.namePlateUnitToken or (plate.UnitFrame and plate.UnitFrame.unit)
        if unit then pcall(V.PlateIcon, unit) elseif plate.agpsUser then plate.agpsUser:Hide() end
      end
    end
  end
  pcall(V.TargetIcon)
end

-- The mouseover tooltip's line for a heard player.
function V.TooltipUnit(tip)
  if not V.IconsOn() or not tip or not tip.GetUnit then return false end
  local ok, _, unit = pcall(tip.GetUnit, tip)
  if not ok or not unit then return false end
  local kind = V.UnitKind(unit)
  if not kind then return false end
  tip:AddLine(V.KindLine(kind), 1, 1, 1)
  if tip.Show then tip:Show() end
  return true
end

-- The hello, when it's due: true when sent.
function V.SayHello()
  if not V.HelloOn() then return false end
  if (InCombatLockdown and InCombatLockdown()) or (UnitAffectingCombat and UnitAffectingCombat("player")) then return false end
  local now = GetTime()
  if now - lastHello < V.HELLO_EVERY then return false end
  local I = ns.Import
  if not (I and I.Queue) then return false end
  lastHello = now
  local msg = "H\t" .. tostring(ns.VERSION or "?")
  local ch = V.ChannelId and V.ChannelId()
  if ch then I.Queue(V.PREFIX, msg, "CHANNEL", ch) end
  if IsInGuild and IsInGuild() then I.Queue(V.PREFIX, msg, "GUILD") end
  if IsInRaid and IsInRaid() then I.Queue(V.PREFIX, msg, "RAID")
  elseif IsInGroup and IsInGroup() then I.Queue(V.PREFIX, msg, "PARTY") end
  return true
end
-- (for the tests: the clocks back to a new session)
function V.HelloReset()
  lastHello, noticed = -math.huge, false
  V.users = {}
end

-- (the events: the hello's moments, the plates, the target, the tooltip hook once)
local frame, hooked
local refresh = V.Refresh
function V.Refresh()
  refresh()
  if not CreateFrame then return end
  frame = frame or CreateFrame("Frame")
  frame:UnregisterAllEvents()
  if not V.Listening() then
    V.RefreshIcons()
    return
  end
  for _, ev in ipairs({ "PLAYER_ENTERING_WORLD", "ZONE_CHANGED_NEW_AREA", "NAME_PLATE_UNIT_ADDED",
    "NAME_PLATE_UNIT_REMOVED", "PLAYER_TARGET_CHANGED" }) do
    pcall(frame.RegisterEvent, frame, ev)
  end
  frame:SetScript("OnEvent", function(_, ev, unit)
    if ev == "PLAYER_ENTERING_WORLD" or ev == "ZONE_CHANGED_NEW_AREA" then
      pcall(V.SayHello)
    elseif ev == "NAME_PLATE_UNIT_ADDED" and type(unit) == "string" then
      pcall(V.PlateIcon, unit)
    elseif ev == "NAME_PLATE_UNIT_REMOVED" and type(unit) == "string" then
      local plate = PlateOf(unit)
      if plate and plate.agpsUser then plate.agpsUser:Hide() end
    elseif ev == "PLAYER_TARGET_CHANGED" then
      pcall(V.TargetIcon)
    end
  end)
  if not hooked then
    hooked = true
    if TooltipDataProcessor and TooltipDataProcessor.AddTooltipPostCall and Enum and Enum.TooltipDataType then
      TooltipDataProcessor.AddTooltipPostCall(Enum.TooltipDataType.Unit, function(tip)
        if tip == GameTooltip then pcall(V.TooltipUnit, tip) end
      end)
    elseif GameTooltip and GameTooltip.HookScript then
      GameTooltip:HookScript("OnTooltipSetUnit", function(tip) pcall(V.TooltipUnit, tip) end)
    end
  end
  V.RefreshIcons()
end
