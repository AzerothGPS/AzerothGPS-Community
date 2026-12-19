-- "What's new in v1.4.11": NO POPUP this release (Kooki3z 2026-12-12: "no What's New panel this time"). W.POPUP is
-- false, so nobody updating to 1.4.11 gets a popup at login, whatever their stamp says (an older stamp never brings
-- back 1.4.10's), and W.Open (Options > Help's What's New, /agps whatsnew) shows Options > Help instead, where the
-- release's text lines are (Options.lua's O.WHATS_NEW). The popup itself is kept for a release that has one again: set
-- W.POPUP, W.LINE (its line, an L key), W.IMAGE and its sizes, and W.SETTINGS if it lists settings. As 1.4.10's had:
-- the line, the picture in a gold glow, and Close, in the setup's gold-outline look (Buttons.lua's UI.GoldButton);
-- a release with settings gets the block (its heading, the boxes, Reset Defaults by Close: lit only while one of them
-- differs from its default; resets only those), as 1.4.9's had.
--
-- WHO SEES IT: a player updating gets this popup once, some seconds after the world is entered (the saved stamp
-- `db.whatsNewSeen` under W.VERSION; set as it opens, so a /reload meanwhile doesn't bring it back), and nothing else:
-- never the setup, never a tutorial offer (Kooki3z, 2026-11-25: "updates are What's New only"). A first install gets
-- the first-run setup (Setup.lua) instead (no What's New page since 1.4.5, item 167); the setup opening sets the stamp
-- too: nobody sees it twice. Any time again: Options > Help's What's New, or /agps whatsnew. Options > Help's What's
-- new list (Options.lua's O.WHATS_NEW) is separate: the latest release's lines.
--
-- 1.4.16's popup (Kooki3z 2026-12-18: "make it a whatsnew question off by default if the user would rather have ctrl+s
-- do a quick search", "allow setting another binding on that page as well"): its line, no picture, and Quick Search's
-- key row (W.ROWS: QuickSearchKey.lua's, the same as Options'): the Ctrl+S box, off by default, and Set Key / Clear.
-- Skipped for a player whose CTRL-S is already on Quick Search (W.Skip): nothing to ask them, no stamp set.
local _, ns = ...
local L = ns.L or setmetatable({}, { __index = function(_, k) return k end })

local W = {}
ns.WhatsNew = W

W.VERSION = "1.4.16"
W.POPUP = true -- (1.4.11 to 1.4.15: no popup; 1.4.16's: Quick Search's key)
W.LINE = "Quick Search opens the map with its search box ready to type in. Give it Ctrl+S, or any key you like." -- (an L key)
W.LINE_TEXT = L["Quick Search opens the map with its search box ready to type in. Give it Ctrl+S, or any key you like."] -- (W.LINE named for the translations; Build reads L[W.LINE])
W.STRATA = "FULLSCREEN_DIALOG" -- (over Options and the map: W.Window)
W.DELAY = 6 -- seconds after the world is entered (as the setup's)
W.W, W.H = 580, 300 -- (the least; grown to the content, W.Window: wide enough for the picture at its own pixels)
-- The picture: Media/WhatsNew/<name> (whatsnewart.py's), its pixels in the top left of a power-of-two canvas. None in
-- 1.4.11 (1.4.10's panels1410 is gone).
W.IMAGE = nil
W.IMAGE_PX = { 512, 352 } -- (the picture's pixels, the top left of its W.IMAGE_CANVAS)
W.IMAGE_CANVAS = { 512, 512 } -- (whatsnewart.py's canvas)
-- The new settings shown live, in order: { key, label, tip } (tick boxes, Options' own labels and tips); Reset
-- Defaults resets these. None in 1.4.11.
W.SETTINGS = {}
-- Things to type, under the line (1.4.16, Kooki3z: "add a bullet list of examples for search items to this", "a vendor,
-- a enemy, an anvil, etc"): { the kind's line (an L key with the example's %s), the example (its name in the client's
-- language where the game gives one) }. Each found by the search (test_whatsnew.py checks them).
W.EXAMPLES = {
  { L["An NPC by name: \"%s\""], function() return ns.NpcName(3391, "Gazlowe") end },
  { L["A vendor, by what they sell: \"%s\""], function() return ns.ItemName(159, "Refreshing Spring Water") end },
  { L["An enemy: \"%s\""], function() return ns.NpcName(116, "Defias Bandit") end },
  { L["An object: \"%s\""], function() return L["Anvil"] end },
  { L["A service: \"%s\""], function() return L["Flight master"] end },
  { L["A place: \"%s\""], function() return ns.PlaceName("Booty Bay") end },
}
W.EXAMPLE_LINE_H = 16 -- (a bullet's height)
-- The examples' lines, "- " each.
function W.ExampleLines()
  local out = {}
  for _, ex in ipairs(W.EXAMPLES) do
    local ok, name = pcall(ex[2])
    out[#out + 1] = "- " .. (ns.Format or string.format)(ex[1], ok and name or "")
  end
  return out
end
-- Rows of their own under the settings, in order: { name, builder(parent) -> frame with .Refresh } (1.4.16: Quick
-- Search's key, QuickSearchKey.lua's QK.Row).
W.ROWS = {
  { "quickSearchKey", function(parent) return ns.QuickSearchKey and ns.QuickSearchKey.Row(parent) end },
}
-- The popup not wanted by this player (1.4.16: CTRL-S already Quick Search's).
function W.Skip()
  local SK = ns.SearchKey
  return (SK and SK.CtrlSOn and SK.CtrlSOn()) and true or false
end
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
-- Whether the game knows the picture's file (new files: not until a relog after updating; GPSFrame's ArtFileKnown).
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
-- A button in the standard gold-outline look (Buttons.lua's UI.GoldButton, the setup's and the newer windows').
local function Button(parent, label, onClick)
  return ns.UI.GoldButton(parent, label, onClick)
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
  c.line:SetText(W.LINE and L[W.LINE] or "")
  local iw = math.min(W.IMAGE_W, w - 24)
  local ih = math.floor(iw * W.IMAGE_PX[2] / W.IMAGE_PX[1] + 0.5)
  if not W.IMAGE then iw, ih = 0, 0 end -- (no picture: 1.4.16's)
  local lineH = (c.line.GetStringHeight and c.line:GetStringHeight()) or 0
  -- (at least the lines its length needs at about 6 pixels a letter: the client may not have laid it out yet)
  local text = c.line.GetText and c.line:GetText() or ""
  local need = math.ceil((#text * 6) / math.max(100, w)) * 14
  if lineH < need then lineH = need end
  if lineH < 28 then lineH = 28 end
  local glow = W.IMAGE and W.GLOW[#W.GLOW][1] or 0
  local top = lineH + 10 + glow
  c.controls = {}
  c.rows = {}
  if not W.IMAGE then
    -- (no picture: the examples, then the rows, straight under the line)
    c.height = lineH
    local yy = -(lineH + 8)
    if #W.EXAMPLES > 0 then
      c.tryHead = c:CreateFontString(nil, "ARTWORK", "GameFontNormal")
      c.tryHead:SetPoint("TOPLEFT", c, "TOPLEFT", 0, yy)
      c.tryHead:SetText(L["Try typing:"])
      yy = yy - 18
      local lines = W.ExampleLines()
      c.examples = c:CreateFontString(nil, "ARTWORK", "GameFontHighlight")
      c.examples:SetPoint("TOPLEFT", c, "TOPLEFT", 12, yy)
      c.examples:SetWidth(w - 12)
      c.examples:SetJustifyH("LEFT")
      if c.examples.SetSpacing then c.examples:SetSpacing(2) end
      c.examples:SetText(table.concat(lines, "\n"))
      yy = yy - #lines * W.EXAMPLE_LINE_H - 12
    end
    for _, row in ipairs(W.ROWS) do
      local ok, r = pcall(row[2], c)
      if ok and r then
        r:SetPoint("TOPLEFT", c, "TOPLEFT", 0, yy)
        r.agpsRow = row[1]
        c.rows[#c.rows + 1] = r
        yy = yy - (r:GetHeight() or 0) - 8
      end
    end
    c.height = -yy
    c:SetHeight(c.height)
    W.contents[#W.contents + 1] = c
    W.SyncContent(c)
    return c
  end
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
  for _, r in ipairs(c.rows or {}) do if r.Refresh then pcall(r.Refresh) end end
  if not c.image then return end
  local want = W.ImageFor()
  local known = want ~= nil and W.ImageKnown(want)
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
  -- (over Options, which it's opened from: the same strata had Options' own frames, levels up to its border's 500, drawn
  -- through it; Kooki3z 2026-12-18's screenshot, "Sections" and check boxes showing through the text)
  local f = ns.Window("AzerothGPSWhatsNew", W.W, W.H, string.format(L["What's new in v%s"], W.VERSION),
    W.STRATA)
  f.content = W.Build(f, 18, f.top - 8, W.W - 36)
  -- (tall enough for the content and the buttons under it, in every language: item 37)
  f:SetHeight(math.max(W.H, -f.top + 8 + f.content.height + 16 + 22 + 14))
  local b = Button(f, L["Close"], function() f:Hide() end)
  b:SetPoint("BOTTOMRIGHT", -16, 14)
  f.close = b
  local r = f.content.reset -- (only with settings)
  if r then
    r:ClearAllPoints()
    r:SetPoint("RIGHT", b, "LEFT", -6, 0)
  end
  f:SetScript("OnHide", function() W.open = nil end)
  W.window = f
  return f
end
-- Shown (by hand, or once to a player updating); the stamp set as it opens. A release without a popup (W.POPUP
-- false, 1.4.11) shows Options > Help instead, its What's new lines at the top; no stamp set.
function W.Open()
  if not W.POPUP then
    local O = ns.Options
    if O and O.Show and O.ShowPage then
      O.Show()
      O.ShowPage("Help")
    end
    return false
  end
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
  if not W.POPUP then return false end -- (no popup this release: never at login, nor an older release's)
  local db = DB()
  if not db or db.whatsNewSeen == W.VERSION then return false end
  if ns.Setup and ns.Setup.Due and ns.Setup.Due() then return false end
  if W.Skip and W.Skip() then return false end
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
