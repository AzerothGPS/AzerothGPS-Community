-- The addon's buttons, one look in every window (Kooki3z 2026-12-11 for 1.4.11: "anywhere we are using default red
-- buttons, I want to update these to the new button style, this should be standard just like the template used for
-- windows with the AzerothGPS logos. Also anywhere "+/-" buttons are used I want these to simply be yellow + or - that
-- highlight white when hovered, this is also a new standard").
--   UI.GoldButton / UI.NewButton / UI.SkinGold: THE STANDARD BUTTON for new UI. The first-run setup's "Gold outline"
--     (1.4.5, item 179, Kooki3z 2026-12-01): a dark fill, a 1 px gold edge and gold text; the forward one (Next, Done,
--     Play) and a picked toggle stronger; brighter under the mouse or the controller's focus, darker pushed, gray when
--     off. Solid colors only (no game art), the game's font. Never the game's red UIPanelButtonTemplate (a test checks).
--   UI.SignButton / UI.SkinSign: THE STANDARD +/- for new UI (expand/collapse, more/fewer, up/down a floor): a plain "+"
--     or "-" in the game's yellow, no frame or background, white under the mouse or the controller's focus, gray when
--     off. Never the game's PlusButton/MinusButton art (a test checks).
-- (Loaded right after Core.lua and Scheduler.lua: before every file that makes a button.)
-- Both keep their look through the caller's own OnEnter/OnLeave (set before or after: UI.KeepLook), so a tooltip
-- handler set later doesn't drop the hover look; Options' controller focus (PadOptions' OnEnter/OnLeave) shows it too.
local _, ns = ...

local UI = ns.UI or {}
ns.UI = UI

-- `looks[script]` (OnEnter, OnLeave, OnMouseDown, OnMouseUp) run before whatever handler `b` has or is given later:
-- SetScript on `b` keeps them in front of the new handler (a plain HookScript would be dropped by a later SetScript).
function UI.KeepLook(b, looks)
  if b.agpsLooks then
    for name, fn in pairs(looks) do
      local had = b.agpsLooks[name]
      b.agpsLooks[name] = fn
      if not had then b:SetScript(name, b.agpsOwn and b.agpsOwn[name] or nil) end
    end
    return
  end
  b.agpsLooks, b.agpsOwn = looks, {}
  local set, get = b.SetScript, b.GetScript
  b.SetScript = function(self, name, fn)
    local look = self.agpsLooks and self.agpsLooks[name]
    if not look then return set(self, name, fn) end
    self.agpsOwn[name] = fn
    return set(self, name, function(...)
      look(...)
      if fn then return fn(...) end
    end)
  end
  for name in pairs(looks) do b:SetScript(name, get and get(b, name) or nil) end
end

-- Enable/Disable/SetEnabled on `b` followed by `after(b)` (the look gray when off, back when on).
local function AfterEnable(b, after)
  for _, m in ipairs({ "SetEnabled", "Enable", "Disable" }) do
    local orig = b[m]
    if orig then
      b[m] = function(self, ...)
        orig(self, ...)
        after(self)
      end
    end
  end
end

---------------------------------------------------------------------------
-- The gold button (the standard)
---------------------------------------------------------------------------

UI.GOLD = {
  normal = { fill = { 0.114, 0.098, 0.071 }, edge = { 0.788, 0.627, 0.243 }, text = { 0.953, 0.776, 0.294 } },
  primary = { fill = { 0.227, 0.180, 0.082 }, edge = { 0.953, 0.776, 0.294 }, text = { 1, 0.878, 0.541 } },
  hover = { fill = { 0.165, 0.133, 0.086 }, edge = { 0.953, 0.776, 0.294 }, text = { 1, 0.878, 0.541 } },
  off = { fill = { 0.10, 0.10, 0.10 }, edge = { 0.35, 0.35, 0.35 }, text = { 0.5, 0.5, 0.5 } },
}
UI.GOLD_PUSHED = 0.75 -- (the fill this much as dark, pushed)
UI.GOLD_PRIMARY_HOVER_EDGE = { 1, 0.88, 0.5 } -- (the primary's own edge a touch whiter under the mouse)
-- The game template's own pieces, hidden on a skinned one (its art taken off).
UI.TEMPLATE_PIECES = { "Left", "Middle", "Right", "LeftSeparator", "RightSeparator", "TopLeft", "TopRight",
  "BottomLeft", "BottomRight", "TopMiddle", "MiddleLeft", "MiddleRight", "BottomMiddle", "MiddleMiddle" }

function UI.GoldState(b)
  if b.IsEnabled and not b:IsEnabled() then return "off" end
  local lit = b.agpsHover or b.agpsFocus
  if lit then return (b.agpsPrimary or b.agpsSelected) and "primary" or "hover" end
  return (b.agpsPrimary or b.agpsSelected) and "primary" or "normal"
end
function UI.GoldLook(b)
  if not b.agpsBg then return end
  local state = UI.GoldState(b)
  local c = UI.GOLD[state]
  local k = b.agpsPushed and state ~= "off" and UI.GOLD_PUSHED or 1
  b.agpsBg:SetColorTexture(c.fill[1] * k, c.fill[2] * k, c.fill[3] * k, 0.96)
  local e = c.edge
  if (b.agpsHover or b.agpsFocus) and state == "primary" then e = UI.GOLD_PRIMARY_HOVER_EDGE end
  for _, t in ipairs(b.agpsEdge) do t:SetColorTexture(e[1], e[2], e[3], 1) end
  local fs = b.GetFontString and b:GetFontString()
  if fs and fs.SetTextColor then fs:SetTextColor(c.text[1], c.text[2], c.text[3]) end
  b.agpsGoldState = state
end
-- Button `b` (ours, or a game template's: its art taken off) in the gold look; `primary`: the forward one's look.
function UI.SkinGold(b, primary)
  for _, k in ipairs(UI.TEMPLATE_PIECES) do
    local r = rawget(b, k)
    if r and r.Hide then r:Hide() end
  end
  for _, get in ipairs({ "GetNormalTexture", "GetPushedTexture", "GetHighlightTexture", "GetDisabledTexture" }) do
    local t = b[get] and b[get](b)
    if t and t.SetAlpha then t:SetAlpha(0) end
  end
  if not b.agpsBg then
    local bg = b:CreateTexture(nil, "BACKGROUND", nil, -7)
    bg:SetAllPoints()
    b.agpsBg = bg
    b.agpsEdge = {}
    for i, p in ipairs({ { "TOPLEFT", "TOPRIGHT" }, { "BOTTOMLEFT", "BOTTOMRIGHT" }, { "TOPLEFT", "BOTTOMLEFT" },
      { "TOPRIGHT", "BOTTOMRIGHT" } }) do
      local t = b:CreateTexture(nil, "BORDER", nil, 7)
      t:SetPoint(p[1])
      t:SetPoint(p[2])
      if i <= 2 then t:SetHeight(1) else t:SetWidth(1) end
      b.agpsEdge[i] = t
    end
    UI.KeepLook(b, {
      OnEnter = function(self) self.agpsHover = true UI.GoldLook(self) end,
      OnLeave = function(self) self.agpsHover, self.agpsPushed = nil, nil UI.GoldLook(self) end,
      OnMouseDown = function(self) self.agpsPushed = true UI.GoldLook(self) end,
      OnMouseUp = function(self) self.agpsPushed = nil UI.GoldLook(self) end,
    })
    AfterEnable(b, UI.GoldLook)
    function b.SetSelected(self, on)
      self.agpsSelected = on and true or nil
      UI.GoldLook(self)
    end
    function b.SetFocused(self, on) -- (a controller's focus on it: lit as under the mouse)
      self.agpsFocus = on and true or nil
      UI.GoldLook(self)
    end
  end
  b.agpsGold = true
  b.agpsPrimary = primary and true or nil
  UI.GoldLook(b)
  return b
end
-- A gold button with no label work done: `template` another one mixed in (SecureActionButtonTemplate: nil when the
-- client won't make it), text set with SetText as on the game's button, sized by the caller (22 high till then).
function UI.NewButton(parent, name, template, primary)
  local ok, b = pcall(CreateFrame, "Button", name, parent, template)
  if not ok or not b then
    if template then return nil end
    b = CreateFrame("Button", name, parent)
  end
  b:SetHeight(22)
  local fs = b:CreateFontString(nil, "ARTWORK", "GameFontNormal")
  fs:SetPoint("CENTER", 0, 0)
  fs:SetJustifyH("CENTER")
  if fs.SetWordWrap then fs:SetWordWrap(false) end
  if b.SetFontString then b:SetFontString(fs) end
  b.agpsText, b.Text = fs, fs
  if not b.GetFontString or b:GetFontString() == nil then b.GetFontString = function() return fs end end
  return UI.SkinGold(b, primary)
end
-- THE STANDARD BUTTON: a gold button saying `label` (b:Label(text) again: as wide as its text, 90 at least, longer in
-- some languages), `onClick` on a click; `primary`: the forward one's look.
function UI.GoldButton(parent, label, onClick, primary)
  local b = UI.NewButton(parent, nil, nil, primary)
  local fs = b.agpsText
  fs:ClearAllPoints()
  fs:SetPoint("LEFT", 8, 0)
  fs:SetPoint("RIGHT", -8, 0)
  if onClick then b:SetScript("OnClick", onClick) end
  function b.Label(self, text)
    self:SetText(text)
    if fs.GetText and fs:GetText() ~= text then fs:SetText(text) end
    local w = (fs.GetStringWidth and fs:GetStringWidth()) or (self.GetTextWidth and self:GetTextWidth()) or 0
    self:SetWidth(math.max(90, w + 24))
  end
  b:Label(label or "")
  return b
end

---------------------------------------------------------------------------
-- The +/- glyph (the standard)
---------------------------------------------------------------------------

UI.SIGN = {
  normal = { 1, 0.82, 0 }, -- (the game's NORMAL_FONT_COLOR, its gold-yellow)
  hover = { 1, 1, 1 }, -- (HIGHLIGHT_FONT_COLOR: under the mouse, or a controller's focus)
  off = { 0.5, 0.5, 0.5 }, -- (GRAY_FONT_COLOR: nothing to do)
}
local function FontColor(name, fallback)
  local c = rawget(_G, name)
  if type(c) == "table" and c.r then return { c.r, c.g, c.b } end
  return fallback
end
function UI.SignState(b)
  if b.IsEnabled and not b:IsEnabled() then return "off" end
  return (b.agpsHover or b.agpsFocus) and "hover" or "normal"
end
function UI.SignLook(b)
  local fs = b.sign
  if not fs then return end
  local state = UI.SignState(b)
  local c = (state == "hover" and FontColor("HIGHLIGHT_FONT_COLOR", UI.SIGN.hover))
    or (state == "off" and FontColor("GRAY_FONT_COLOR", UI.SIGN.off)) or FontColor("NORMAL_FONT_COLOR", UI.SIGN.normal)
  if fs.SetTextColor then fs:SetTextColor(c[1], c[2], c[3]) end
  b.agpsSignState = state
end
-- Button `b` with its glyph font string `fs` ("+" or "-") in the standard look: yellow, white lit, gray off.
function UI.SkinSign(b, fs)
  b.sign = fs
  if not b.agpsSign then
    b.agpsSign = true
    UI.KeepLook(b, {
      OnEnter = function(self) self.agpsHover = true UI.SignLook(self) end,
      OnLeave = function(self) self.agpsHover = nil UI.SignLook(self) end,
    })
    AfterEnable(b, UI.SignLook)
    function b.SetFocused(self, on) -- (a controller's focus on it: white, as under the mouse)
      self.agpsFocus = on and true or nil
      UI.SignLook(self)
    end
    function b.SetSign(self, text) self.sign:SetText(text) end
  end
  UI.SignLook(b)
  return b
end
-- THE STANDARD +/-: a button `w` x `h` (16 x 16 by default) showing `text` ("+" or "-") in the game's large font, no
-- frame or background; `onClick` on a click. b:SetSign(text) changes it; b.sign (b.label) is its font string.

function UI.SignButton(parent, text, w, h, onClick, font)
  local b = CreateFrame("Button", nil, parent)
  b:SetSize(w or 16, h or w or 16)
  local fs = b:CreateFontString(nil, "OVERLAY", font or "GameFontNormalLarge")
  fs:SetPoint("CENTER", 0, 1)
  if fs.SetShadowOffset then fs:SetShadowOffset(1, -1) end -- (readable over the map too)
  fs:SetText(text or "")
  if onClick then b:SetScript("OnClick", onClick) end
  b.label = fs -- (b.sign's other name, as the route panel's boxes called it)
  return UI.SkinSign(b, fs)
end
