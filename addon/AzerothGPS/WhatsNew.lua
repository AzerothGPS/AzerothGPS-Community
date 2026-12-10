-- "What's new in v1.4.10" (Kooki3z 2026-12-10): a line on what changed, a picture made from his own screenshots (the
-- quest panel, No-Go Areas and Saved Routes as three framed panels with a dark gap between them, whatsnewart.py's
-- PANELS_SHOTS), and Close, in the setup's gold-outline look (Setup.lua's S.GoldButton). No settings this time
-- (Kooki3z 2026-12-10, seeing 1.4.10's with three: "we actually don't need to have these options available to choose
-- from this time around for whats new"): W.SETTINGS is empty, so no New settings block and no Reset Defaults; the
-- popup ends under the picture. A release that lists settings again gets the block (its heading, the boxes, Reset
-- Defaults by Close: lit only while one of them differs from its default; resets only those), as 1.4.9's had.
--
-- WHO SEES IT: a player updating gets this popup once, some seconds after the world is entered (the saved stamp
-- `db.whatsNewSeen` under W.VERSION; set as it opens, so a /reload meanwhile doesn't bring it back), and nothing else:
-- never the setup, never a tutorial offer (Kooki3z, 2026-11-25: "updates are What's New only"). A first install gets
-- the first-run setup (Setup.lua) instead (no What's New page since 1.4.5, item 167); the setup opening sets the stamp
-- too: nobody sees it twice. Any time again: Options > Help's What's New, or /agps whatsnew. Options > Help's What's
-- new list (Options.lua's O.WHATS_NEW) is separate: the latest release's lines.
local _, ns = ...
local L = ns.L or setmetatable({}, { __index = function(_, k) return k end })

local W = {}
ns.WhatsNew = W

W.VERSION = "1.4.10"
W.DELAY = 6 -- seconds after the world is entered (as the setup's)
W.W, W.H = 580, 300 -- (the least; grown to the content, W.Window: wide enough for the picture at its own pixels)
-- The picture (1.4.10, Kooki3z 2026-12-10): three framed panels from his screenshots, the quest panel, No-Go Areas and
-- Saved Routes, with a dark gap between them (whatsnewart.py's PANELS_SHOTS). One picture for everyone (1.4.9's
-- tattooHorde/tattooAlliance pictures, one per faction, are gone).
W.IMAGE = "Interface\\AddOns\\AzerothGPS\\Media\\WhatsNew\\panels1410"
W.IMAGE_PX = { 512, 352 } -- (the picture's pixels, the top left of its W.IMAGE_CANVAS)
W.IMAGE_CANVAS = { 512, 512 } -- (whatsnewart.py's write_panels)
-- The new settings shown live, in order: { key, label, tip } (tick boxes, Options' own labels and tips); Reset
-- Defaults resets these. None in 1.4.10.
W.SETTINGS = {}
W.KEYS = {}
for i, s in ipairs(W.SETTINGS) do W.KEYS[i] = s[1] end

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
-- A setting's value as the options read it.
function W.Value(key)
  local st = GPS()
  if Default(key) == true then return st[key] ~= false end
  if Default(key) == false then return st[key] == true end
  local v = st[key]
  if v == nil then return Default(key) end
  return v
end
-- A setting's side effects as Options' own, for the value it has now: the arrow's art and tattoo, the route drawn
-- again in its colors, no-go areas and farming loops applied again, the center map shown or hidden again (the setup's keys too, Setup.lua's S.Close); false for a
-- key not of these.
function W.Applied(key)
  local G = ns.GPS
  if key == "arrowStyle" or key == "arrowTattoo" then
    if ns.Arrow and ns.Arrow.Apply then pcall(ns.Arrow.Apply) end
  elseif key == "routeColor" or key == "routeColorAllStops" or key == "firstStopMarker" then
    if G and G.ApplySettings then pcall(G.ApplySettings) end
  elseif key == "avoidNoGo" then -- (rerouted round the areas, or through them: Options' own)
    if ns.NoGo and ns.NoGo.Changed then pcall(ns.NoGo.Changed) end
  elseif key == "farmLoopNodesOnly" then
    if ns.Nav and ns.Nav.FarmLoopNodesChanged then pcall(ns.Nav.FarmLoopNodesChanged) end
  elseif key == "farmWholeLoop" then
    if G and G.Redraw then pcall(G.Redraw) end
  elseif key == "centerMapArt" then -- (the center map reads it as it draws)
  elseif key == "centerMapToggle" or key == "centerMapToggleCombat" then
    if ns.centerMap and G and G.SyncCenterMap then pcall(G.SyncCenterMap) end
  else
    return false
  end
  return true
end
-- Set as Options sets it, applied at once.
function W.Set(key, v)
  if not Known(key) then return false end
  if type(Default(key)) == "boolean" then v = v and true or false end
  GPS()[key] = v
  W.Applied(key)
  W.Refresh()
  if ns.Options and ns.Options.Refresh then pcall(ns.Options.Refresh) end
  return true
end
-- Whether one of these differs from its default (Reset Defaults lit then).
function W.Changed()
  for _, key in ipairs(W.KEYS) do
    if W.Value(key) ~= Default(key) then return true end
  end
  return false
end
-- These back to their defaults (only these).
function W.Reset()
  for _, key in ipairs(W.KEYS) do
    if W.Value(key) ~= Default(key) then W.Set(key, Default(key)) end
  end
  W.Refresh()
end
function W.ImageFor() return W.IMAGE end
-- Whether the game knows the picture's file (new in 1.4.10: not until a relog after updating; GPSFrame's ArtFileKnown).
function W.ImageKnown(path)
  local G = ns.GPS
  if not (G and G.ArtFileKnown) then return true end
  return G.ArtFileKnown(path) == true
end

---------------------------------------------------------------------------
-- The content: the line, the picture, the options and Reset Defaults
---------------------------------------------------------------------------
W.contents = {}
local function Tip(self, label, tip)
  GameTooltip:SetOwner(self, "ANCHOR_RIGHT")
  GameTooltip:SetText(label, 1, 1, 1)
  if tip then GameTooltip:AddLine(tip, nil, nil, nil, true) end
  GameTooltip:Show()
end
local function Check(parent, key, label, tip, enabled)
  local cb = CreateFrame("CheckButton", nil, parent, "UICheckButtonTemplate")
  cb:SetSize(24, 24)
  cb.key = key
  cb.label = cb:CreateFontString(nil, "ARTWORK", "GameFontHighlight")
  cb.label:SetPoint("LEFT", cb, "RIGHT", 2, 0)
  cb.label:SetText(label)
  cb:SetScript("OnClick", function(self) W.Set(key, self:GetChecked() and true or false) end)
  cb:SetScript("OnEnter", function(self) Tip(self, label, tip) end)
  cb:SetScript("OnLeave", GameTooltip_Hide)
  if cb.SetMotionScriptsWhileDisabled then cb:SetMotionScriptsWhileDisabled(true) end
  cb.Sync = function()
    cb:SetChecked(W.Value(key) and true or false)
    local on = not enabled or enabled()
    cb.agpsOn = on and true or false
    cb:SetEnabled(on and true or false)
    cb.label:SetFontObject(on and "GameFontHighlight" or "GameFontDisable")
  end
  return cb
end
-- A button in the setup's gold-outline look (Setup.lua's S.GoldButton, as the newer windows'); the game's where it's
-- missing.
local function Button(parent, label, onClick)
  local S = ns.Setup
  if S and S.GoldButton then return S.GoldButton(parent, label, onClick) end
  local ok, b = pcall(CreateFrame, "Button", nil, parent, "UIPanelButtonTemplate")
  if not ok or not b then b = CreateFrame("Button", nil, parent) end
  b:SetHeight(22)
  b:SetText(label)
  b:SetWidth(math.max(90, (b.GetTextWidth and b:GetTextWidth() or 0) + 24))
  b:SetScript("OnClick", onClick)
  return b
end
-- The content in `parent`, from (x, y) (TOPLEFT offsets) `w` wide: { frame, controls, reset }. Item 37 (Kooki3z's
-- screenshot on 3c85cf49): the line, the picture centered under it in a gold edge and a soft glow (color textures,
-- no game art), the settings one centered block under it (the heading, then the options; none when W.SETTINGS is
-- empty); c.height the content's
-- height for its window (W.Window).
W.IMAGE_W = 512 -- (its own pixels where the content is wide enough)
W.BLOCK_W = 380 -- (the settings' block, centered)
-- ({ pad, r, g, b, a }: the gold edge, then the glow. Its red was missing, { 1, 0.82, 0.25, 0.95 } read as magenta:
-- item 64, Kooki3z, "the picture's border is pink")
W.GLOW = { { 1, 1, 0.82, 0.25, 0.95 }, { 3, 0.95, 0.7, 0.2, 0.28 }, { 6, 0.95, 0.7, 0.2, 0.14 }, { 10, 0.95, 0.7, 0.2, 0.06 } }
W.BLANK = { 0.06, 0.06, 0.07, 1 } -- (the picture's place before a relog: the window's own dark, the note on it)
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
  c.line:SetText(L["New: right-click a quest on the map to read it, draw No-Go Areas that routes keep out of, and save routes by name in Saved Routes:"])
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
  -- (before a relog the game doesn't know the new file: the window's dark in its place, the relog note on it)
  c.blank = Rect(c, "BORDER", 0, W.BLANK[1], W.BLANK[2], W.BLANK[3], W.BLANK[4])
  c.blank:SetAllPoints(c.image)
  c.wait = c:CreateFontString(nil, "OVERLAY", "GameFontHighlight")
  c.wait:SetPoint("CENTER", c.image, "CENTER", 0, 0)
  c.wait:SetText(L["Log out and back in to load the new art."])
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
  c.controls = {}
  c.height = top + ih + glow -- (the line, the picture in its glow: no gap under it without settings)
  if #W.SETTINGS > 0 then
    -- (the settings: one block, centered under the picture)
    local blk = CreateFrame("Frame", nil, c)
    blk:SetWidth(W.BLOCK_W)
    blk:SetPoint("TOP", c.image, "BOTTOM", 0, -(glow + 14))
    c.blockAt = { x = 0, y = -(top + ih + glow + 14) }
    c.block = blk
    c.heading = blk:CreateFontString(nil, "ARTWORK", "GameFontNormal")
    c.heading:SetPoint("TOPLEFT")
    c.heading:SetText(L["New settings"])
    local yy = -20
    for _, st in ipairs(W.SETTINGS) do
      local ctl = Check(blk, st[1], st[2], st[3])
      ctl:SetPoint("TOPLEFT", blk, "TOPLEFT", 0, yy)
      c.controls[#c.controls + 1] = ctl
      yy = yy - 26
    end
    blk:SetHeight(-yy)
    local b = Button(c, L["Reset Defaults"], function() W.Reset() end)
    b:SetPoint("TOPRIGHT", blk, "BOTTOMRIGHT", 0, -8) -- (the popup puts it by Close)
    c.reset = b
    c.height = c.height + 14 + (-yy)
  end
  c:SetHeight(c.height + (c.reset and 30 or 0))
  W.contents[#W.contents + 1] = c
  W.SyncContent(c)
  return c
end
function W.SyncContent(c)
  for _, ctl in ipairs(c.controls) do ctl.Sync() end
  local want = W.ImageFor()
  local known = W.ImageKnown(want)
  if c.image and c.imagePath ~= want and known then -- (never filtered above LINEAR)
    c.image:SetTexture(want, nil, nil, "LINEAR")
    c.image:SetTexCoord(0, W.IMAGE_PX[1] / W.IMAGE_CANVAS[1], 0, W.IMAGE_PX[2] / W.IMAGE_CANVAS[2])
    c.imagePath = want
  end
  c.image:SetShown(known)
  c.blank:SetShown(not known)
  c.wait:SetShown(not known)
  if c.reset then
    local on = W.Changed()
    c.reset:SetEnabled(on)
    c.reset.agpsLit = on
  end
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
  local b = Button(f, L["Close"], function() f:Hide() end)
  b:SetPoint("BOTTOMRIGHT", -16, 14)
  f.close = b
  local r = f.content.reset -- (only with settings: none in 1.4.10)
  if r then
    r:ClearAllPoints()
    r:SetPoint("RIGHT", b, "LEFT", -6, 0)
  end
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
-- Due: a player updating who hasn't seen it (a first install gets the setup instead).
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
