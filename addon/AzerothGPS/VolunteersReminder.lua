-- The Collector's upload reminder (1.4.9, Kooki3z 2026-12-06: "add a notification for collectors that if they still
-- have 2 weeks of data they didn't upload thats its going to be lost and provide links to the website and the
-- collector app, thank them again for participating"; and "make it 14 days": V.KEEP_DAYS).
--
-- The addon can't see uploads (the website's, or the desktop Collector app's), so the sweep (Volunteers.lua's
-- V.SweepDrops) drops a Collector's records V.KEEP_DAYS after they were first seen, uploaded or not. Once a login (a
-- real one: never a /reload or a loading screen), some seconds in and out of combat, a Collector whose oldest record is
-- R.REMIND_SHARE of that old or older is told how much they hold, when the next of it goes, where to upload it (the
-- website, the Collector app: Options' O.VolunteerLinks, each with a Copy Link) and thanked.
--
-- What's counted is the store as saved, read as this file loads (the toc's LoadSavedVariablesFirst): before the sweep's
-- first pass at login has dropped anything, so records already past V.KEEP_DAYS are counted too (the saved file keeps
-- them until the next logout or reload writes it, so an upload now still sends them).
--
-- Never for a Scanner, for Neither, with nothing held, or in combat (it waits for the fight to end). Don't Show Again
-- turns off `collectorReminder` (Options > General, under Data volunteer, turns it back on). It stays off: as the
-- addon can't tell an upload happened, "new data after an upload" would be every login's new sightings, and the
-- reminder would come back every time. `/agps upload` opens it any time.
-- (1.4.10, item 267: the Collector app says when it last uploaded, CollectorSeen.lua read by V.AppSeen: no reminder
-- within APP_FRESH_DAYS of one, and the records it uploaded aren't counted. 1.4.14: the app's upload of this
-- account's store, read from CollectorSeen.lua's per-store `stores` when it has one, so another account's
-- upload never hides or brings back this one's reminder.)
-- Below it, Neither's login line (NR): one chat line inviting a player who isn't volunteering to opt in.
local _, ns = ...
local L = ns.L or setmetatable({}, { __index = function(_, k) return k end })

local R = {}
ns.CollectorReminder = R

R.DELAY = 8 -- (seconds after the world is entered: after What's New's 6)
R.REMIND_SHARE = 0.5 -- (shown once the oldest record is this share of V.KEEP_DAYS old: a week's warning at 14 days)
R.RETRY = 5 -- (seconds between looks while the setup, a tutorial or What's New is up)
R.RETRIES = 60
R.W = 480
R.DAY = 86400
R.APP_FRESH_DAYS = 3 -- (days after the Collector app's last upload with no reminder)

local function V() return ns.Volunteers end
local function GPS() return ns.settings and ns.settings.gps end
local function Now() return time and time() or 0 end
local function InCombat()
  return (ns.inCombat or (InCombatLockdown and InCombatLockdown()) or (UnitAffectingCombat and UnitAffectingCombat("player")))
    and true or false
end
local function KeepDays() return (V() and V().KEEP_DAYS) or 14 end

-- What the store holds: { n (records in the swept tables), oldest (the earliest first seen, or nil), full (a table at
-- its cap: V.TrimTable replaces its oldest with each new one, before KEEP_DAYS) }. One pass over the store (at its caps,
-- 14,800 records: ~193,000 Lua instructions, ~11 ms on the slow client's clock), as the file loads: a loading screen.
function R.Snapshot()
  local t = rawget(_G, "AzerothGPS_Collected")
  local n, oldest, full = 0, nil, false
  local Vol = V()
  local swept = Vol and Vol.SWEPT or {}
  if type(t) ~= "table" then return { n = 0 } end
  for _, name in ipairs(swept) do
    local tbl = t[name]
    if type(tbl) == "table" then
      local here = 0
      for _, r in pairs(tbl) do
        if type(r) == "table" and not (Vol and Vol.Uploaded and Vol.Uploaded(r)) then
          here = here + 1
          local first = tonumber(r.first) or tonumber(r.last)
          if first and (not oldest or first < oldest) then oldest = first end
        end
      end
      n = n + here
      local cap = Vol and (name == "records" and Vol.MAX_RECORDS or (Vol.CAPS and Vol.CAPS[name]))
      if cap and here >= cap then full = true end
    end
  end
  return { n = n, oldest = oldest, full = full }
end
R.atLoad = R.Snapshot() -- (the saved store, before the login's sweep)

function R.Collector() return V() and V().Role() == "collector" or false end
function R.Enabled()
  local g = GPS()
  return not (g and g.collectorReminder == false)
end
-- Whether the login's reminder is due for `snap` (a Collector, reminders on, records held, the oldest old enough).
function R.Due(snap, now)
  snap, now = snap or R.atLoad, now or Now()
  if not (R.Collector() and R.Enabled()) then return false end
  local app = V() and V().AppSeen and V().AppSeen(now)
  if app and now - app.lastUpload < R.APP_FRESH_DAYS * R.DAY then return false end -- (the app sends it)
  if not snap or (snap.n or 0) <= 0 or not snap.oldest then return false end
  return now - snap.oldest >= KeepDays() * R.DAY * R.REMIND_SHARE
end

-- The popup's lines for `snap` at `now`: { count, age, rule, next, full (or nil), how, thanks }.
function R.Lines(snap, now)
  now = now or Now()
  local n, keep = snap.n or 0, KeepDays()
  local out = {}
  out.count = n == 1 and L["You're holding 1 collected record."]
    or string.format(L["You're holding %d collected records."], n)
  local age = snap.oldest and math.max(0, now - snap.oldest) or 0
  local days = math.floor(age / R.DAY)
  if days >= 2 then
    out.age = string.format(L["The oldest was first seen %d days ago."], days)
  elseif days == 1 then
    out.age = L["The oldest was first seen a day ago."]
  else
    out.age = L["The oldest was first seen today."]
  end
  out.rule = string.format(L["AzerothGPS can't see what you've uploaded, so every record is removed %d days after it was first seen. Any you haven't uploaded by then are lost."], keep)
  local left = keep * R.DAY - age
  if left <= 0 then
    out.next = string.format(L["Your oldest records are past %d days and are being removed now. Your saved file still has them until you log out or reload, so upload it before then."], keep)
  elseif left >= 2 * R.DAY then
    out.next = string.format(L["The next records go in about %d days."], math.floor(left / R.DAY))
  elseif left >= R.DAY then
    out.next = L["The next records go in about a day."]
  else
    out.next = L["The next records go in less than a day."]
  end
  if snap.full then
    out.full = L["Some of your collected data has reached its limit, so its oldest records are already being replaced by new ones."]
  end
  out.how = L["Upload your saved file on the website, or let the AzerothGPS Collector app send it for you:"]
  out.thanks = L["Thank you again for collecting. Every record you send helps improve AzerothGPS for everyone."]
  return out
end

local function Text(f, font)
  local fs = f:CreateFontString(nil, "ARTWORK", font or "GameFontHighlight")
  fs:SetPoint("TOPLEFT", 18, f.top or -30)
  fs:SetWidth(R.W - 36)
  fs:SetJustifyH("LEFT")
  return fs
end
local function Button(f, text, w, primary, font)
  local V_ = V()
  if V_ and V_.GoldButton then return V_.GoldButton(f, text, w, primary, font) end
  local b = CreateFrame("Button", nil, f)
  b:SetSize(w, 22)
  b:SetText(text)
  return b
end
local function Height(fs)
  local h = fs.GetStringHeight and fs:GetStringHeight() or 0
  return (type(h) == "number" and h > 0) and h or 14
end

function R.Window()
  if R.window then return R.window end
  local f = ns.Window("AzerothGPSCollectorReminder", R.W, 300, L["Upload your collected data"], "DIALOG")
  f.count = Text(f, "GameFontNormal")
  f.age = Text(f)
  f.rule = Text(f)
  f.next = Text(f)
  f.full = Text(f, "GameFontNormalSmall")
  f.how = Text(f)
  f.links = {}
  local O = ns.Options
  for _, link in ipairs(O and O.VolunteerLinks and O.VolunteerLinks() or {}) do
    local line = Text(f, "GameFontHighlightSmall")
    line:SetWidth(R.W - 36 - 120)
    line:SetText(link.label .. ": |cffffd100" .. link.short .. "|r")
    local copy = Button(f, L["Copy Link"], 110, false, "GameFontNormalSmall")
    copy:SetPoint("LEFT", line, "RIGHT", 8, 0)
    copy:SetScript("OnClick", function() if O.CopyLink then O.CopyLink(link.url) end end)
    copy.url = link.url
    f.links[#f.links + 1] = { id = link.id, line = line, copy = copy }
    f["copy_" .. link.id] = copy
  end
  f.thanks = Text(f, "GameFontNormal")
  local close = Button(f, L["Close"], 110, true)
  close:SetPoint("BOTTOMRIGHT", -16, 14)
  close:SetScript("OnClick", function() f:Hide() end)
  f.close = close
  local never = Button(f, L["Don't Show Again"], 150, false)
  never:SetPoint("RIGHT", close, "LEFT", -8, 0)
  never:SetScript("OnClick", function() R.DontShowAgain() end)
  f.never = never
  R.window = f
  return f
end
-- Its lines set for `snap`, top to bottom, and its height to fit them.
function R.Fill(f, snap, now)
  local lines = R.Lines(snap, now)
  f.lines = lines
  local y = f.top - 10
  local function Put(fs, text, gap)
    fs:ClearAllPoints()
    fs:SetPoint("TOPLEFT", 18, y)
    if text then fs:SetText(text) end
    y = y - Height(fs) - (gap or 6)
  end
  Put(f.count, lines.count, 2)
  Put(f.age, lines.age, 10)
  Put(f.rule, lines.rule, 6)
  Put(f.next, lines.next, 10)
  if lines.full then
    f.full:Show()
    Put(f.full, lines.full, 10)
  else
    f.full:Hide()
  end
  Put(f.how, lines.how, 6)
  for _, l in ipairs(f.links) do
    l.line:ClearAllPoints()
    l.line:SetPoint("TOPLEFT", 30, y - 4)
    y = y - 28
  end
  y = y - 6
  Put(f.thanks, lines.thanks, 0)
  f:SetHeight(math.max(200, -y + 14 + 22 + 16))
end

-- Shown now for `snap` (the login's, else the store as it is): true when it opened.
function R.Open(snap, now)
  if InCombat() then
    R.waiting = true
    return false
  end
  local f = R.Window()
  R.Fill(f, snap or R.Snapshot(), now)
  f:ClearAllPoints()
  f:SetPoint("CENTER", 0, 60)
  f:Show()
  if f.Raise then f:Raise() end
  R.shown = true
  return true
end
function R.Shown() return (R.window and R.window:IsShown()) and true or false end

function R.DontShowAgain()
  local g = GPS()
  if g then g.collectorReminder = false end
  if R.window then R.window:Hide() end
  if ns.Print then ns.Print(L["Upload reminders off. Turn them back on in Options > General, under Data volunteer."]) end
end

-- Another first-login window up (the setup, a tutorial, What's New): not yet.
local function Busy()
  return (ns.Setup and ns.Setup.open) or (ns.Tutorial and ns.Tutorial.run)
    or (ns.WhatsNew and ns.WhatsNew.Shown and ns.WhatsNew.Shown()) or false
end
function R.MaybeShow(now)
  if R.shown or not R.Due(R.atLoad, now) then
    R.waiting = nil
    return false
  end
  if InCombat() then
    R.waiting = true
    return false
  end
  if Busy() then
    R.tries = (R.tries or 0) + 1
    if R.tries <= R.RETRIES and C_Timer and C_Timer.After then
      C_Timer.After(R.RETRY, function() pcall(R.MaybeShow) end)
    end
    return false
  end
  R.waiting = nil
  return R.Open(R.atLoad, now)
end

-- PLAYER_ENTERING_WORLD: a real login (both payload values nil counts as one, as Core's ns.OnEnteringWorld).
function R.OnEnteringWorld(isInitialLogin, isReloadingUi)
  if R.asked then return end
  if not (isInitialLogin or (isInitialLogin == nil and isReloadingUi == nil)) then return end
  R.asked = true
  if not R.Due() then return end
  if C_Timer and C_Timer.After then
    C_Timer.After(R.DELAY, function() pcall(R.MaybeShow) end)
  else
    R.MaybeShow()
  end
end
function R.OnCombatEnded()
  if R.waiting then return R.MaybeShow() end
  return false
end

-- `/agps upload`: shown now to a Collector (Don't Show Again or not, however old the records), with the store as it is.
function R.Slash()
  if not R.Collector() then
    if ns.Print then ns.Print(L["Only Collectors upload collected data. Scanners hand theirs to a Collector nearby."]) end
    return false
  end
  local snap = R.Snapshot()
  if (snap.n or 0) <= 0 then
    if ns.Print then ns.Print(L["You have no collected data to upload."]) end
    return false
  end
  if InCombat() then
    if ns.Print then ns.Print(L["The upload reminder can't open in combat. Try again after the fight."]) end
    return false
  end
  return R.Open(snap)
end

---------------------------------------------------------------------------
-- Neither's login line (1.4.9, Kooki3z 2026-12-06: "For players that picked neither, add a reminder (shows in chat
-- only even if quiet chat is on) when logging in only, they can opt in at anytime in general > help improve")
---------------------------------------------------------------------------
-- One chat line, a real login only (never a /reload or a loading screen), some seconds in and out of combat (it waits
-- for the fight to end), for a player whose role is Neither ("none": picked, or the default never changed). Never a
-- popup or a sound; it never changes the role or joins anything. Its path is a link (addon:AzerothGPS:options:
-- volunteer, as Import.lua's route and pin links) opening Options > General at Help improve AzerothGPS.
local NR = {}
ns.NeitherReminder = NR
NR.DELAY = 10 -- (seconds after the world is entered: after What's New's and the Collector's)
NR.LINK = "addon:AzerothGPS:options:volunteer"

function NR.Due()
  return V() ~= nil and V().Role() == "none"
end
-- The line: "AzerothGPS: want to help ... in <Options > General > Help improve AzerothGPS>." (the path a link)
function NR.Path()
  return L["Options"] .. " > " .. L["General"] .. " > " .. L["Help improve AzerothGPS"]
end
function NR.Text()
  local link = "|cff33ff99|H" .. NR.LINK .. "|h" .. NR.Path() .. "|h|r"
  return "|cff33ccffAzerothGPS|r: "
    .. string.format(L["want to help improve the maps/routing? You can opt in any time in %s."], link)
end
function NR.Say()
  if NR.said or not NR.Due() then
    NR.waiting = nil
    return false
  end
  if InCombat() then
    NR.waiting = true
    return false
  end
  NR.waiting, NR.said = nil, true
  -- (an exception to Quiet chat, ns.ChatQuiet: Kooki3z asked for this line to show with it on, so it goes to the chat
  -- frame itself, not through ns.Print)
  local cf = DEFAULT_CHAT_FRAME
  if cf and cf.AddMessage then cf:AddMessage(NR.Text()) end
  return true
end
function NR.OnEnteringWorld(isInitialLogin, isReloadingUi)
  if NR.asked then return end
  if not (isInitialLogin or (isInitialLogin == nil and isReloadingUi == nil)) then return end
  NR.asked = true
  if not NR.Due() then return end
  if C_Timer and C_Timer.After then
    C_Timer.After(NR.DELAY, function() pcall(NR.Say) end)
  else
    NR.Say()
  end
end
function NR.OnCombatEnded()
  if NR.waiting then return NR.Say() end
  return false
end
-- A click on the line's link: Options > General at Help improve AzerothGPS (true when it was ours).
local lastClick
function NR.OnLink(link)
  if link ~= NR.LINK then return false end
  local now = GetTime and GetTime() or 0
  if lastClick and now - lastClick < 0.5 then return true end -- (EventRegistry's call and SetItemRef's hook: one)
  lastClick = now
  local O = ns.Options
  if O and O.ShowSettingsAt then O.ShowSettingsAt("General", L["Help improve AzerothGPS"]) end
  return true
end
if EventRegistry and EventRegistry.RegisterCallback then
  EventRegistry:RegisterCallback("SetItemRef", function(_, link) pcall(NR.OnLink, link) end, NR)
end
if hooksecurefunc and SetItemRef then
  hooksecurefunc("SetItemRef", function(link) pcall(NR.OnLink, link) end)
end

if CreateFrame then
  local ev = CreateFrame("Frame")
  ev:RegisterEvent("PLAYER_ENTERING_WORLD")
  ev:RegisterEvent("PLAYER_REGEN_ENABLED")
  ev:SetScript("OnEvent", function(_, event, a, b)
    if event == "PLAYER_ENTERING_WORLD" then
      pcall(R.OnEnteringWorld, a, b)
      pcall(NR.OnEnteringWorld, a, b)
    elseif event == "PLAYER_REGEN_ENABLED" then
      pcall(R.OnCombatEnded)
      pcall(NR.OnCombatEnded)
    end
  end)
  if ns.TimeScript then ns.TimeScript(ev, "OnEvent", "events (volunteer reminders)") end
  R.events = ev
end
