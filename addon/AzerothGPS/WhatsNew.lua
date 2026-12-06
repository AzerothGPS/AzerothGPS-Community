-- "What's new in v1.4.4" (item 34, Kooki3z 2026-11-24; 1.4.4's content 2026-11-29): a picture of the center map over
-- Stormwind's Trade District with the 3D arrow beside it (cropped from Kooki3z's own screenshots, whatsnewart.py, kept
-- from 1.4.3), a line on what changed, and 1.4.4's new settings live (the same settings as Options, applied at once):
-- the 3D arrow, everyone's arrow since 1.4.4 (Core.lua's arrowStyle144; Help's own entry, its button Use Classic Arrow
-- the way back), the center map's key, and its two new options: Tap the key to toggle the center map and, under it,
-- Hide when combat starts. Reset Defaults (lit only while one of the settings differs from its default; resets only
-- these, never the key: a key binding has no default to go back to) and Close.
--
-- WHO SEES IT: a player updating gets this popup once, some seconds after the world is entered (the saved stamp
-- `db.whatsNewSeen` under W.VERSION; set as it opens, so a /reload meanwhile doesn't bring it back), and nothing else:
-- never the setup, never a tutorial offer (Kooki3z, 2026-11-25: "updates are What's New only"). A first install gets
-- the first-run setup (Setup.lua) instead, this as its last page (Kooki3z: "new installs get the welcome only, and the
-- What's New content becomes the welcome's last page"); the setup opening sets the stamp too: nobody sees it twice.
-- Any time again: Options > Help's What's New, or /agps whatsnew. Options > Help's What's new list (Options.lua's
-- O.WHATS_NEW) is the latest release's (1.4.5, 1.4.6, 1.4.7 and 1.4.8 have no popup of their own: this stays 1.4.4's, its arrow action its own).
local _, ns = ...
local L = ns.L or setmetatable({}, { __index = function(_, k) return k end })

local W = {}
ns.WhatsNew = W

W.VERSION = "1.4.4"
W.DELAY = 6 -- seconds after the world is entered (as the setup's)
W.W, W.H = 580, 300 -- (the least; grown to the content, W.Window: wide enough for the picture at its own pixels)
W.IMAGE = "Interface\\AddOns\\AzerothGPS\\Media\\WhatsNew\\centerMap"
-- (with "Faint map art under the center map" ticked, the same picture with the faint art under it: Kooki3z
-- 2026-11-29; his other screenshot, the same ground, scale, pixels and canvas: the swap doesn't jump)
W.IMAGE_ART = "Interface\\AddOns\\AzerothGPS\\Media\\WhatsNew\\centerMapArt"
W.IMAGE_PX = { 512, 352 } -- (the picture's pixels, the top left of its W.IMAGE_CANVAS)
W.IMAGE_CANVAS = { 512, 512 } -- (whatsnewart.py: Kooki3z's screenshots of the center map over Stormwind's Trade District)
-- The center map's key (Bindings.xml), first, as Options > Map's Set Key button (Options.lua's KeyBind).
W.BINDING = "AZEROTHGPS_CENTERMAP"
-- The new settings shown after it, in order (the toggle off by default, its combat choice on), then Faint map art (on
-- by default since 1.4.4; Kooki3z: back in the popup "to select between the 2", the picture swapping with it);
-- Reset Defaults resets these.
W.KEYS = { "centerMapToggle", "centerMapToggleCombat", "centerMapArt" }
-- The 3D arrow first of all (Kooki3z, 1.4.3; 1.4.4: the default, the button the way back): Options > Help's own
-- one-click entry (Options.lua's O.WHATS_NEW, an entry with `set`: Use 3D Arrow / Use Classic Arrow, O.NewsAction /
-- O.NewsClick), its button and what it says beside it
-- (the new art needs a relog after updating: "Log out and back in to load the new art." until Arrow.Showing3D).
W.ARROW_KEY = "arrowStyle"

local function GPS() return ns.settings.gps end
local function DB() return ns.db end
local function InCombat() return (ns.inCombat or (InCombatLockdown and InCombatLockdown())) and true or false end
local function Default(key)
  local d = ns.DEFAULTS and ns.DEFAULTS.gps
  return d and d[key]
end
local function Known(key)
  for _, k in ipairs(W.KEYS) do if k == key then return true end end
  return false
end
-- The popup's own arrow action, kept with it (1.4.5: Options > Help's list is 1.4.5's and has no arrow entry, while
-- the popup stays 1.4.4's, Kooki3z 2026-12-02, and in 1.4.6 too, 2026-12-03); O.NewsAction / O.NewsClick read it as Help's.
W.ARROW_ACTION = { key = W.ARROW_KEY, value = "3d", back = "classic", useLabel = L["Use 3D Arrow"],
  backLabel = L["Use Classic Arrow"], onText = L["3D arrow on."], waitText = L["Log out and back in to load the new art."],
  ready = function() return ns.Arrow and ns.Arrow.Showing3D and ns.Arrow.Showing3D() end }
-- The arrow's action: Options > Help's when its list has one, else the popup's own (nil without Options' buttons).
function W.ArrowAction()
  local O = ns.Options
  if not (O and O.NewsAction and O.NewsClick) then return nil end
  for _, e in ipairs(O.WHATS_NEW or {}) do
    if type(e) == "table" and e.set and e.set.key == W.ARROW_KEY then return e.set end
  end
  return W.ARROW_ACTION
end
local function ArrowChanged()
  local d = Default(W.ARROW_KEY)
  return W.ArrowAction() ~= nil and d ~= nil and (GPS()[W.ARROW_KEY] or d) ~= d
end
-- A setting's value as the options read it (on by default: anything but false is on).
function W.Value(key)
  local st = GPS()
  if Default(key) == true then return st[key] ~= false end
  return st[key] == true
end
-- A setting's side effects as Options' own, for the value it has now: the arrow's art, the center map shown or hidden
-- again (a toggled-on one gone with the toggle); false for a key not of these.
function W.Applied(key)
  if key == W.ARROW_KEY then
    if ns.Arrow and ns.Arrow.Apply then pcall(ns.Arrow.Apply) end
  elseif key == "centerMapArt" then -- (the center map reads it as it draws; the picture swaps, W.SyncContent)
  elseif key == "centerMapToggle" or key == "centerMapToggleCombat" then
    local G = ns.GPS
    if ns.centerMap and G and G.SyncCenterMap then pcall(G.SyncCenterMap) end
  else
    return false
  end
  return true
end
-- The arrow's button clicked: as Help's (O.NewsClick, then Options' Apply: the arrow's art swapped at once).
function W.ArrowClick()
  local a, O = W.ArrowAction(), ns.Options
  if not a then return false end
  O.NewsClick(a)
  if O.Apply then pcall(O.Apply) else W.Applied(W.ARROW_KEY) end
  W.Refresh()
  return true
end
-- Set as Options sets it, applied at once.
function W.Set(key, v)
  if not Known(key) then return false end
  GPS()[key] = v and true or false
  W.Applied(key)
  W.Refresh()
  if ns.Options and ns.Options.Refresh then pcall(ns.Options.Refresh) end
  return true
end
-- Whether one of these differs from its default (Reset Defaults lit then).
function W.Changed()
  for _, key in ipairs(W.KEYS) do
    if W.Value(key) ~= (Default(key) == true) then return true end
  end
  return ArrowChanged()
end
-- These back to their defaults (only these).
function W.Reset()
  for _, key in ipairs(W.KEYS) do
    local d = Default(key) == true
    if W.Value(key) ~= d then W.Set(key, d) end
  end
  if ArrowChanged() then
    GPS()[W.ARROW_KEY] = Default(W.ARROW_KEY)
    local O = ns.Options
    if O and O.Apply then pcall(O.Apply) else W.Applied(W.ARROW_KEY) end
  end
  W.Refresh()
end

---------------------------------------------------------------------------
-- The content: the line, the picture, the options and Reset Defaults; in the popup and on the setup's last page
---------------------------------------------------------------------------
W.contents = {}
local function Check(parent, key, label, tip, enabled)
  local cb = CreateFrame("CheckButton", nil, parent, "UICheckButtonTemplate")
  cb:SetSize(24, 24)
  cb.key = key
  cb.label = cb:CreateFontString(nil, "ARTWORK", "GameFontHighlight")
  cb.label:SetPoint("LEFT", cb, "RIGHT", 2, 0)
  cb.label:SetText(label)
  cb:SetScript("OnClick", function(self) W.Set(key, self:GetChecked() and true or false) end)
  cb:SetScript("OnEnter", function(self)
    GameTooltip:SetOwner(self, "ANCHOR_RIGHT")
    GameTooltip:SetText(label, 1, 1, 1)
    GameTooltip:AddLine(tip, nil, nil, nil, true)
    GameTooltip:Show()
  end)
  cb:SetScript("OnLeave", GameTooltip_Hide)
  if cb.SetMotionScriptsWhileDisabled then cb:SetMotionScriptsWhileDisabled(true) end
  cb.Sync = function()
    cb:SetChecked(W.Value(key))
    local on = not enabled or enabled()
    cb.agpsOn = on and true or false
    cb:SetEnabled(on and true or false)
    cb.label:SetFontObject(on and "GameFontHighlight" or "GameFontDisable")
  end
  return cb
end
-- The 3D arrow's button (Help's entry's), what it did beside it (the relog note while the art isn't loaded yet), its
-- tooltip the same note.
local function ArrowButton(parent)
  local a = W.ArrowAction()
  if not a then return nil end
  local O = ns.Options
  local holder = CreateFrame("Frame", nil, parent)
  holder:SetSize(W.BLOCK_W, 26)
  holder.key = W.ARROW_KEY
  local ok, b = pcall(CreateFrame, "Button", nil, holder, "UIPanelButtonTemplate")
  if not ok or not b then b = CreateFrame("Button", nil, holder) end
  b:SetHeight(22)
  b:SetPoint("LEFT", 0, 0)
  b:SetScript("OnClick", function() W.ArrowClick() end)
  b:SetScript("OnEnter", function(self)
    local _, label, _, tip = O.NewsAction(a)
    GameTooltip:SetOwner(self, "ANCHOR_RIGHT")
    GameTooltip:SetText(label, 1, 1, 1)
    GameTooltip:AddLine(L["A faceted 3D arrowhead seen from behind you, in the same colors. It tips its nose up or down where the route ahead climbs or drops. New after an update: log out and back in to see it."], nil, nil, nil, true)
    if tip then GameTooltip:AddLine(tip, 1, 0.82, 0, true) end
    GameTooltip:Show()
  end)
  b:SetScript("OnLeave", GameTooltip_Hide)
  local status = holder:CreateFontString(nil, "ARTWORK", "GameFontHighlightSmall")
  status:SetPoint("LEFT", b, "RIGHT", 8, 0)
  status:SetPoint("RIGHT", holder, "RIGHT", 0, 0)
  status:SetJustifyH("LEFT")
  if status.SetWordWrap then status:SetWordWrap(true) end
  holder.button, holder.status = b, status
  holder.Sync = function()
    local on, label, text = O.NewsAction(a)
    b:SetText(label)
    b:SetWidth(math.max(140, (b.GetTextWidth and b:GetTextWidth() or 0) + 24))
    status:SetText(text)
    holder.on = on and true or false
  end
  return holder
end
-- The center map's key: Options > Map's own Set Key button (Options.lua's KeyBind: click, then press a key; Escape
-- cancels, right-click clears it; never in combat), its own copy here (O.KeyBind's `own`: Options' button stays the
-- one O.keyBinds names), Options' controls refreshed when it's changed here.
local function KeyButton(parent)
  local O = ns.Options
  if not (O and O.KeyBind) then return nil end
  local holder = O.KeyBind(parent, L["Center map key"], W.BINDING,
    L["Click, then press a key (Shift, Ctrl or Alt with it if you like). Hold it to show the center map; let go to hide it. Escape cancels, right-click clears it. Also in the game's Key Bindings, under AddOns."],
    { own = true, changed = function() if O.Refresh then pcall(O.Refresh) end end })
  holder.key = "bind:" .. W.BINDING
  holder.Sync = holder.Refresh
  return holder
end
-- The content in `parent`, from (x, y) (TOPLEFT offsets) `w` wide: { frame, controls, reset }. Item 37 (Kooki3z's
-- screenshot on 3c85cf49): the line, the picture centered under it in a gold edge and a soft glow (color textures,
-- no game art), the settings one centered block under it (the heading, then the options); c.height the content's
-- height for its window (W.Window, the setup's last page), Reset Defaults under it on the setup's page.
W.IMAGE_W = 512 -- (its own pixels where the content is wide enough: the tooltip's text stays sharp)
W.BLOCK_W = 340 -- (the settings' block, centered: the key's label and its button side by side)
-- ({ pad, r, g, b, a }: the gold edge, then the glow. Its red was missing, { 1, 0.82, 0.25, 0.95 } read as magenta:
-- item 64, Kooki3z, "the picture's border is pink")
W.GLOW = { { 1, 1, 0.82, 0.25, 0.95 }, { 3, 0.95, 0.7, 0.2, 0.28 }, { 6, 0.95, 0.7, 0.2, 0.14 }, { 10, 0.95, 0.7, 0.2, 0.06 } }
local function Rect(f, layer, sub, r, g, b, a)
  local t = f:CreateTexture(nil, layer, nil, sub)
  t:SetColorTexture(r, g, b, a)
  return t
end
function W.Build(parent, x, y, w)
  local c = CreateFrame("Frame", nil, parent)
  c:SetPoint("TOPLEFT", parent, "TOPLEFT", x, y)
  c:SetWidth(w)
  c.line = c:CreateFontString(nil, "ARTWORK", "GameFontHighlight")
  c.line:SetPoint("TOPLEFT")
  c.line:SetPoint("TOPRIGHT")
  c.line:SetJustifyH("LEFT")
  c.line:SetWidth(w) -- (wrapped at the content's width, measured so: item 64, "...and can j..." cut off)
  if c.line.SetWordWrap then c.line:SetWordWrap(true) end
  c.line:SetText(L["New: the 3D direction arrow is now everyone's arrow (Use Classic Arrow switches back), and a tap of the center map's key can now leave it shown:"])
  local iw = math.min(W.IMAGE_W, w - 24)
  local ih = math.floor(iw * W.IMAGE_PX[2] / W.IMAGE_PX[1] + 0.5)
  local lineH = (c.line.GetStringHeight and c.line:GetStringHeight()) or 0
  -- (at least the lines its length needs at about 6 pixels a letter: the client may not have laid it out yet)
  local text = c.line.GetText and c.line:GetText() or ""
  local need = math.ceil((#text * 6) / math.max(100, w)) * 14
  if lineH < need then lineH = need end
  if lineH < 28 then lineH = 28 end
  local glow = W.GLOW[#W.GLOW][1]
  local top = lineH + 10 + glow
  c.image = c:CreateTexture(nil, "ARTWORK")
  c.image:SetSize(iw, ih)
  c.image:SetPoint("TOP", c, "TOP", 0, -top)
  c.imageAt = { x = 0, y = -top, w = iw, h = ih } -- (the layout's numbers, for the tests)
  -- (the picture's own pixels of the canvas: exact, never filtered above LINEAR, the crash memory)
  c.image:SetTexture(W.ImageFor(), nil, nil, "LINEAR")
  c.imagePath = W.ImageFor()
  c.image:SetTexCoord(0, W.IMAGE_PX[1] / W.IMAGE_CANVAS[1], 0, W.IMAGE_PX[2] / W.IMAGE_CANVAS[2])
  -- (the gold edge, then the glow fading out round it: plain colored rectangles behind the picture, widest first)
  c.glow = {}
  for k = #W.GLOW, 1, -1 do
    local gl = W.GLOW[k]
    local pad = gl[1]
    local t = Rect(c, "BACKGROUND", k == 1 and 2 or 1, gl[2], gl[3], gl[4], gl[5])
    t:SetPoint("TOPLEFT", c.image, "TOPLEFT", -pad, pad)
    t:SetPoint("BOTTOMRIGHT", c.image, "BOTTOMRIGHT", pad, -pad)
    c.glow[#c.glow + 1] = t
  end
  -- (the settings: one block, centered under the picture)
  local blk = CreateFrame("Frame", nil, c)
  blk:SetWidth(W.BLOCK_W)
  blk:SetPoint("TOP", c.image, "BOTTOM", 0, -(glow + 14))
  c.blockAt = { x = 0, y = -(top + ih + glow + 14) }
  c.block = blk
  c.heading = blk:CreateFontString(nil, "ARTWORK", "GameFontNormal")
  c.heading:SetPoint("TOPLEFT")
  c.heading:SetText(L["New settings"])
  c.controls = {}
  local function Add(ctl) if ctl then c.controls[#c.controls + 1] = ctl end end
  Add(ArrowButton(blk))
  Add(KeyButton(blk))
  Add(Check(blk, "centerMapToggle", L["Tap the key to toggle the center map"], L["On: a quick tap of the center map key shows it and leaves it shown; tap it again to hide it. Held 2 seconds or longer, the key works as before: shown while held, hidden when you let go. Keep the center map shown wins over this, and going into a dungeon or raid turns it off."]))
  -- (under it, gray while the toggle is off: as Options')
  Add(Check(blk, "centerMapToggleCombat", L["Hide when combat starts"], L["A center map you tapped on hides as combat starts; tap the key again to show it. Holding the key in combat still shows it."],
    function() return W.Value("centerMapToggle") end))
  Add(Check(blk, "centerMapArt", L["Faint map art under the center map"], L["The terrain map's own art faintly under the center map's route and icons (on by default). Off: no map art, the game world shows through."]))
  local yy = -20
  for _, ctl in ipairs(c.controls) do
    ctl:ClearAllPoints()
    -- (the key's label lines up with the checkboxes' labels; its button needs a little more height)
    local bind = ctl.key == "bind:" .. W.BINDING
    local sub = ctl.key == "centerMapToggleCombat" -- (indented under the toggle, as in Options)
    ctl:SetPoint("TOPLEFT", blk, "TOPLEFT", (bind and 22) or (sub and 20) or 0, yy)
    yy = yy - ((bind or ctl.key == W.ARROW_KEY) and 30 or 26)
  end
  blk:SetHeight(-yy)
  local ok, b = pcall(CreateFrame, "Button", nil, c, "UIPanelButtonTemplate")
  if not ok or not b then b = CreateFrame("Button", nil, c) end
  b:SetHeight(22)
  b:SetText(L["Reset Defaults"])
  b:SetWidth(math.max(120, (b.GetTextWidth and b:GetTextWidth() or 0) + 24))
  b:SetScript("OnClick", function() W.Reset() end)
  b:SetPoint("TOPRIGHT", blk, "BOTTOMRIGHT", 0, -8) -- (the setup's page: under the settings; the popup's by Close)
  c.reset = b
  -- (the content's height: the line, the picture in its glow, the block; and Reset Defaults under it on the setup's)
  c.height = top + ih + glow + 14 + (-yy)
  c:SetHeight(c.height + 30)
  W.contents[#W.contents + 1] = c
  W.SyncContent(c)
  return c
end
-- The picture for the settings now: the center map with its faint art while that's ticked, else without.
function W.ImageFor()
  return W.Value("centerMapArt") and W.IMAGE_ART or W.IMAGE
end
function W.SyncContent(c)
  for _, ctl in ipairs(c.controls) do ctl.Sync() end
  local want = W.ImageFor()
  if c.image and c.imagePath ~= want then -- (the picture follows Faint map art)
    c.image:SetTexture(want, nil, nil, "LINEAR")
    c.imagePath = want
  end
  local on = W.Changed()
  c.reset:SetEnabled(on)
  c.reset.agpsLit = on
end
-- Every content shown, its controls as the settings are (a change here or in Options).
function W.Refresh()
  for _, c in ipairs(W.contents) do W.SyncContent(c) end
end

---------------------------------------------------------------------------
-- The popup
---------------------------------------------------------------------------
function W.Window()
  if W.window then return W.window end
  local f = ns.Window("AzerothGPSWhatsNew", W.W, W.H, string.format(L["What's new in v%s"], W.VERSION), "DIALOG")
  f.content = W.Build(f, 18, f.top - 8, W.W - 36)
  -- (tall enough for the content and the buttons under it, in every language: item 37)
  f:SetHeight(math.max(W.H, -f.top + 8 + f.content.height + 16 + 22 + 14))
  local ok, b = pcall(CreateFrame, "Button", nil, f, "UIPanelButtonTemplate")
  if not ok or not b then b = CreateFrame("Button", nil, f) end
  b:SetHeight(22)
  b:SetText(L["Close"])
  b:SetWidth(math.max(90, (b.GetTextWidth and b:GetTextWidth() or 0) + 24))
  b:SetScript("OnClick", function() f:Hide() end)
  b:SetPoint("BOTTOMRIGHT", -16, 14)
  f.close = b
  local r = f.content.reset
  r:ClearAllPoints()
  r:SetPoint("RIGHT", b, "LEFT", -6, 0)
  f:SetScript("OnHide", function() W.open = nil end)
  W.window = f
  return f
end
-- Shown (by hand, or once to a player updating); the stamp set as it opens.
function W.Open()
  if InCombat() then
    ns.Print(L["What's New can't open in combat. Try again after the fight."])
    return false
  end
  local db = DB()
  if db then db.whatsNewSeen = W.VERSION end
  local f = W.Window()
  W.open = true
  W.Refresh()
  f:ClearAllPoints()
  f:SetPoint("CENTER", 0, 60)
  f:Show()
  f:Raise()
  return true
end
function W.Shown() return (W.window and W.window:IsShown()) and true or false end
-- Due: a player updating who hasn't seen it (a first install's setup shows it as its last page instead).
function W.Due()
  local db = DB()
  if not db or db.whatsNewSeen == W.VERSION then return false end
  if ns.Setup and ns.Setup.Due and ns.Setup.Due() then return false end
  return true
end
function W.MaybeShow()
  if not W.Due() or W.Shown() then return false end
  if InCombat() or (ns.Tutorial and ns.Tutorial.run) or (ns.Setup and ns.Setup.open) then
    W.waiting = true
    return false
  end
  W.waiting = nil
  return W.Open()
end
function W.OnEnteringWorld()
  if W.asked or not W.Due() or not (C_Timer and C_Timer.After) then return end
  W.asked = true
  C_Timer.After(W.DELAY, function() pcall(W.MaybeShow) end)
end
function W.Init()
  if W.inited then return end
  W.inited = true
  local ev = CreateFrame("Frame")
  ev:RegisterEvent("PLAYER_REGEN_ENABLED")
  ev:SetScript("OnEvent", function()
    if W.waiting then pcall(W.MaybeShow) end
  end)
  W.events = ev
end
