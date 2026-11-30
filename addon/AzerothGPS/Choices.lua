-- A choice menu for companion addons (API 27, 1.4.4; Kooki3z: "buttons to keep the theme like the rest of the menu and
-- so its selectable using a controller", then "the buttons need to be the same as quick buttons, this is a map menu
-- standard all items are icon menus"): AzerothGPS.Choices(parent, opts), a row or column of the map menu's round icon
-- buttons in the companion's own window, one step of its options at a time (SetItems for the next). docs/api.md has the
-- calls.
-- Each item is a quick button (G.NewRoundButton: the round frame, G.MAP_MENU_ART, the icon masked round at the quick
-- buttons' 16 of 26 units, the same hover highlight), an item count over its icon's bottom-right if given; no text on
-- it: its label and tip are its tooltip, on hover and on the controller's focus. Laid out as Map Layers' flyout (a
-- row going right, QUICK_STEP_BAR apart; a column going up, QUICK_STEP_MENU apart; a title only in the tooltip, as a
-- flyout's name is its button's).
-- A controller: the menu given the focus (menu:Focus()) and shown takes the pad as the first-run setup does
-- (Setup.lua): override bindings of our own frame (Choices.PAD_OWNER), the D-pad, A and B only, clicked on the key's
-- down, set only out of combat and cleared before combat's lockdown (Pad.Clear), the map's and Options' own bindings
-- off meanwhile (Pad.Wanted). The focus shows the map menu's own ring (Pad.SetFocus's look: the round frame's art in
-- gold, ADD) on a frame of ours; nothing of Blizzard's is shown, hidden, moved or focused (the game's controller UI
-- blocks anything an addon touched in its panels).
-- Never an error: the caller's callbacks in a pcall, every item table copied, labels made plain text.
local _, ns = ...

local C = {}
ns.Choices = C

C.PAD_OWNER = "AzerothGPSChoicesPadOwner" -- (the bindings' owner: never UIParent)
-- The D-pad moves (fixed, as the map menu's flyouts); A and B are the player's own Select and Back (Options >
-- Controller: Pad.Key("select"), Pad.Key("back"), a pair's modifier held too), the same the pad's hints show and the
-- map menu answers to; unbound, A and B (C.DEFAULT_KEYS).
C.MOVE_KEYS = { PADDUP = "up", PADDDOWN = "down", PADDLEFT = "left", PADDRIGHT = "right" }
C.DEFAULT_KEYS = { select = "PAD1", back = "PAD2" }
C.MAX_ITEMS = 12 -- (more are left off)
C.MAX_LABEL = 40 -- letters a label keeps
C.MAX_COUNT = 4 -- letters a count keeps
C.BUTTON_UNITS = 26 -- a quick button's
C.FLYOUT_GAP = 4 -- (from the anchor to the first, as a flyout's from its button)
C.QUESTION_ICON = "Interface\\Icons\\INV_Misc_QuestionMark"
-- words kept small in Title Case unless first or last
C.SMALL_WORDS = { a = true, an = true, ["and"] = true, as = true, at = true, but = true, by = true, ["for"] = true,
  ["in"] = true, nor = true, of = true, on = true, ["or"] = true, the = true, to = true, vs = true }

C.menus = {} -- the live menus, by their frame
C.free = {} -- released menus' frames, for the next
C.freeButtons = {}
C.focused = nil -- the menu with the controller's focus
C.padBound = false

local function G() return ns.GPS end
local function Locked() return InCombatLockdown and InCombatLockdown() and true or false end
local function InCombat() return (ns.inCombat or Locked()) and true or false end
local function LogError(where, err)
  local g = G()
  if g and g.LogError then pcall(g.LogError, where, err) end
end
-- the flyout's steps (Map Layers': GPSFrame's G.QUICK_STEP_BAR, G.QUICK_STEP_MENU)
local function Steps()
  local g = G()
  return (g and g.QUICK_STEP_BAR) or 30, (g and g.QUICK_STEP_MENU) or 28
end

---------------------------------------------------------------------------
-- Labels
---------------------------------------------------------------------------

-- Plain text: color codes, textures, atlases and links' codes out (a link's own text kept), lines joined, any other
-- escape shown as written, trimmed to `max` (C.MAX_LABEL) letters.
function C.Plain(s, max)
  if type(s) == "number" then s = tostring(s) end
  if type(s) ~= "string" then return "" end
  s = s:gsub("|c%x%x%x%x%x%x%x%x", ""):gsub("|r", "")
  s = s:gsub("|T.-|t", ""):gsub("|A.-|a", ""):gsub("|K.-|k", "")
  s = s:gsub("|H.-|h(.-)|h", "%1")
  s = s:gsub("[\r\n\t]+", " ")
  s = s:gsub("|", "||") -- (whatever escape is left: as text)
  s = s:gsub("^%s+", ""):gsub("%s+$", ""):gsub("%s%s+", " ")
  -- (cut on a letter's start: never through a UTF-8 letter)
  local n, cut = 0, nil
  max = max or C.MAX_LABEL
  for i = 1, #s do
    local b = s:byte(i)
    if b < 0x80 or b >= 0xC0 then
      n = n + 1
      if n > max then cut = i break end
    end
  end
  if cut then s = s:sub(1, cut - 1):gsub("|+$", ""):gsub("%s+$", "") end
  return s
end
-- Title Case: each word's first letter a capital, the small words kept small unless first or last; the rest as given.
function C.TitleCase(s)
  local words = {}
  for w in s:gmatch("%S+") do words[#words + 1] = w end
  for i, w in ipairs(words) do
    local lower = w:lower()
    if i > 1 and i < #words and C.SMALL_WORDS[lower] then
      words[i] = lower
    else
      words[i] = w:gsub("^(%p*)(%l)", function(p, l) return p .. l:upper() end)
    end
  end
  return table.concat(words, " ")
end
function C.Label(s) return C.TitleCase(C.Plain(s)) end
-- an icon as given (a texture path, "atlas:<name>", or a file id), else nil
local function Icon(v)
  if type(v) == "number" and v > 0 then return v end
  if type(v) == "string" and v ~= "" and not v:find("|", 1, true) then return v end
  return nil
end

-- The items as given, copied: { id, label, tip, icon, count, disabled } each, those with no id or label left off, at
-- most C.MAX_ITEMS. No icon: the question mark (the label on its tooltip as ever).
function C.CopyItems(items)
  local out = {}
  if type(items) ~= "table" then return out end
  for _, it in ipairs(items) do
    if #out >= C.MAX_ITEMS then break end
    if type(it) == "table" then
      local id = it.id
      if id == nil then id = it[1] end
      local label = it.label
      if label == nil then label = it[2] end
      local tip = it.tip
      if tip == nil then tip = it[3] end
      local text = C.Label(label)
      if id ~= nil and (type(id) == "string" or type(id) == "number" or type(id) == "boolean") and text ~= "" then
        local t = C.Plain(tip, 300)
        local count = C.Plain(it.count, C.MAX_COUNT)
        out[#out + 1] = { id = id, label = text, tip = t ~= "" and t or nil, icon = Icon(it.icon) or C.QUESTION_ICON,
          count = count ~= "" and count or nil, disabled = (it.disabled == true or it[4] == true) or nil }
      end
    end
  end
  return out
end

---------------------------------------------------------------------------
-- The buttons: the map menu's quick buttons
---------------------------------------------------------------------------

local holder -- (hidden: released buttons and frames wait on it)
local function Holder()
  if not holder then
    holder = CreateFrame("Frame", nil, UIParent)
    holder:Hide()
  end
  return holder
end

local function Tip(b)
  local it = b.item
  if not (it and GameTooltip) then return end
  GameTooltip:SetOwner(b, "ANCHOR_RIGHT") -- (as a quick button's)
  if it.disabled then GameTooltip:SetText(it.label, 0.6, 0.6, 0.6) else GameTooltip:SetText(it.label, 1, 1, 1) end
  if it.tip then GameTooltip:AddLine(it.tip, nil, nil, nil, true) end
  local m = b.menu
  if m and m.title then GameTooltip:AddLine(m.title, 0.6, 0.6, 0.6, true) end -- (the step's name, as a flyout's)
  GameTooltip:Show()
end
local function Untip(b)
  if GameTooltip and GameTooltip.GetOwner and GameTooltip:GetOwner() == b then
    if GameTooltip_Hide then GameTooltip_Hide() else GameTooltip:Hide() end
  end
end

-- A quick button (GPSFrame's G.NewRoundButton, the map menu's builder: round frame, icon, mask, hover highlight), with
-- a count over its icon. nil before the map is built.
function C.NewButton(parent)
  local g = G()
  if not (g and g.NewRoundButton) then return nil end
  local b, icon = g.NewRoundButton(parent, C.BUTTON_UNITS, C.QUESTION_ICON)
  b.iconTex = icon
  b:RegisterForClicks("LeftButtonUp")
  if b.SetMotionScriptsWhileDisabled then b:SetMotionScriptsWhileDisabled(true) end -- (a disabled one's tip too)
  -- (the mouse on it: the pad's ring and hints go, as on the map's own buttons, till the next pad press; the pad's own
  -- picks and moves don't come this way: C.PadDo)
  b:SetScript("OnClick", function(self)
    C.MouseUsed()
    local m = self.menu
    if m and self.item then C.Pick(m, self.index) end
  end)
  b:SetScript("OnEnter", function(self)
    C.MouseUsed()
    Tip(self)
  end)
  b:SetScript("OnLeave", Untip)
  -- (an item count, as the game's on a bag slot: over the icon's bottom-right)
  local cnt = b:CreateFontString(nil, "OVERLAY", "NumberFontNormal")
  cnt:SetPoint("BOTTOMRIGHT", icon, "BOTTOMRIGHT", 2, -1)
  cnt:SetJustifyH("RIGHT")
  cnt:Hide()
  b.countText = cnt
  return b
end
local function TakeButton(parent)
  local b = table.remove(C.freeButtons)
  if b then
    b:SetParent(parent)
    return b
  end
  return C.NewButton(parent)
end
local function GiveButton(b)
  Untip(b)
  b.menu, b.item, b.index = nil, nil, nil
  b:Hide()
  b:ClearAllPoints()
  b:SetParent(Holder())
  C.freeButtons[#C.freeButtons + 1] = b
end
-- an item on its button: its icon (gray while disabled, as a quick button that's off), its count
local function Dress(b, it)
  local g = G()
  local icon = b.iconTex
  if g and g.SetButtonIcon then g.SetButtonIcon(icon, it.icon, C.QUESTION_ICON) else icon:SetTexture(it.icon) end
  if icon.SetDesaturated then icon:SetDesaturated(it.disabled and true or false) end
  icon:SetVertexColor(it.disabled and 0.6 or 1, it.disabled and 0.6 or 1, it.disabled and 0.6 or 1)
  if it.count then
    b.countText:SetText(it.count)
    b.countText:Show()
  else
    b.countText:SetText("")
    b.countText:Hide()
  end
  if it.disabled then b:Disable() else b:Enable() end
end

---------------------------------------------------------------------------
-- The focus (the controller's): the map menu's own ring (Pad.NewRing, Pad.PlaceRing, as Pad.SetFocus puts it on the
-- map's buttons) and its fading hints (Pad.HintTargets: A's icon over the item, Back's over the button it was opened
-- from, pulsing as over the map menu's), only while the pad is in use (Pad.used: the mouse used since, they go)
---------------------------------------------------------------------------

local function NewRing(f)
  if ns.Pad and ns.Pad.NewRing then return ns.Pad.NewRing(f) end
  local r = CreateFrame("Frame", nil, f)
  local t = r:CreateTexture(nil, "OVERLAY")
  t:SetAllPoints()
  local g = G()
  t:SetTexture((g and g.MAP_MENU_ART) or "Interface\\AddOns\\AzerothGPS\\Media\\MapMenu")
  t:SetBlendMode("ADD")
  t:SetVertexColor(1, 0.82, 0.1)
  r.tex = t
  r:EnableMouse(false)
  r:Hide()
  return r
end
local function PlaceRing(r, b)
  if ns.Pad and ns.Pad.PlaceRing then return ns.Pad.PlaceRing(r, b) end
  r:SetParent(b)
  r:ClearAllPoints()
  r:SetPoint("CENTER", b, "CENTER")
  local a = b.agpsArt
  local share = (ns.Pad and ns.Pad.RING_SHARE) or 1.5
  local want = (a and a.F and a.ppu and a.F / a.ppu or C.BUTTON_UNITS) * share
  local g = G()
  local u = want
  if g and g.FitFrameArt then
    local ok, got = pcall(g.FitFrameArt, r.tex, b, want)
    if ok and got then u = got end
  end
  r:SetSize(u, u)
  r:SetFrameLevel((b:GetFrameLevel() or 1) + 5)
  r:Show()
end

---------------------------------------------------------------------------
-- A menu
---------------------------------------------------------------------------

local Menu = {}
local function Live(m) return type(m) == "table" and m.frame ~= nil and not m.released end

local function Place(m)
  local f = m.frame
  local a = m.anchor
  f:ClearAllPoints()
  if a then
    local ok = pcall(f.SetPoint, f, a[1], a[2] or m.parent, a[3] or a[1], a[4] or 0, a[5] or 0)
    if ok then return end
    f:ClearAllPoints()
  end
  f:SetPoint("CENTER", m.parent, "CENTER", 0, 0)
end

-- The buttons laid out for the items as Map Layers' flyout: a row going right (QUICK_STEP_BAR apart) or a column
-- going up (QUICK_STEP_MENU apart), the first nearest the anchor; the frame sized round them.
local function Layout(m)
  local f = m.frame
  m.ring:Hide()
  m.ring:SetParent(f) -- (off the buttons: they go back to the pool)
  for _, b in ipairs(m.buttons) do GiveButton(b) end
  m.buttons = {}
  local bar, menu = Steps()
  local side = C.BUTTON_UNITS
  local n = 0
  for i, it in ipairs(m.items) do
    local b = TakeButton(f)
    if not b then break end
    b.menu, b.item, b.index = m, it, i
    Dress(b, it)
    b:ClearAllPoints()
    if m.layout == "column" then
      b:SetPoint("BOTTOM", f, "BOTTOM", 0, (i - 1) * menu)
    else
      b:SetPoint("LEFT", f, "LEFT", (i - 1) * bar, 0)
    end
    b:SetFrameLevel((f:GetFrameLevel() or 1) + 2)
    b:SetAlpha(1)
    b:Show()
    m.buttons[i] = b
    n = i
  end
  if m.layout == "column" then
    f:SetSize(side, n > 0 and side + (n - 1) * menu or side)
  else
    f:SetSize(n > 0 and side + (n - 1) * bar or side, side)
  end
end

-- the next button `step` along that can be picked, from `from` (wrapping round), else nil
local function Next(m, from, step)
  local n = #m.buttons
  if n == 0 then return nil end
  for k = 1, n do
    local i = ((from - 1 + step * k) % n) + 1
    local it = m.items[i]
    if it and not it.disabled then return i end
  end
  return nil
end

function C.SetFocusIndex(m, i)
  local old = m.buttons[m.focus or 0]
  if old and old ~= m.buttons[i or 0] then Untip(old) end
  m.focus = i
  local r = m.ring
  local b = m.buttons[i or 0]
  if not (b and C.padBound and C.focused == m and C.PadInUse()) then
    r:Hide()
    return
  end
  PlaceRing(r, b)
  if old ~= b or not (GameTooltip and GameTooltip.GetOwner and GameTooltip:GetOwner() == b) then Tip(b) end
end
-- the controller in use now (its last input the pad's, not the mouse's: Pad.used)
function C.PadInUse() return (ns.Pad and ns.Pad.used) and true or false end
-- The mouse on a menu's button: the pad's ring and hints go (Pad.SawInput(false), as the map's buttons; back on the
-- next pad press, C.OnPadUsed).
function C.MouseUsed()
  if ns.Pad and ns.Pad.SawInput and ns.Pad.used then
    pcall(ns.Pad.SawInput, false)
  else
    C.OnPadUsed(false)
  end
end
-- (Pad.SawInput: the pad in use or not) the ring on the focused item again, its tooltip; or off
function C.OnPadUsed(used)
  local m = C.focused
  for _, x in pairs(C.menus) do
    if x ~= m or not used then x.ring:Hide() end
  end
  if used and Live(m) then C.SetFocusIndex(m, m.focus) end
end
-- the pad's hints while the menu has it (Pad.HintTargets): A's over the item in focus, Back's over its anchor button
function C.HintTargets()
  local out = {}
  local m = C.focused
  if not (C.padBound and Live(m) and C.PadInUse()) then return out end
  local b = m.buttons[m.focus or 0]
  if b then out[#out + 1] = { b, "select" } end
  if m.anchorButton then out[#out + 1] = { m.anchorButton, "back" } end
  return out
end
-- the focus on the first that can be picked (as items change or the controller comes)
local function FocusFirst(m)
  local old = m.buttons[m.focus or 0]
  m.focus = nil
  if old then Untip(old) end
  C.SetFocusIndex(m, Next(m, 0, 1))
end

function C.Pick(m, i)
  if not Live(m) then return false end
  local it = m.items[i or 0]
  if not it or it.disabled then return false end
  local fn = m.onPick
  if fn then
    local ok, err = pcall(fn, it.id)
    if not ok then LogError("choices onPick", err) end
  end
  return true
end
-- the caller told the menu was closed by AzerothGPS (B with no onBack, the map menu's key, its parent hidden)
local function Closed(m)
  local fn = m.onClose
  if fn then
    local ok, err = pcall(fn)
    if not ok then LogError("choices onClose", err) end
  end
end
-- The map menu's key (Y) with the pad on the menu: the menu closed, its focus dropped, the pad the map's again and its
-- map menu closed too, as Y does from a Map Layers flyout (Pad.MenuRun's menu: Pad.CloseMenu).
function C.CloseAll(m)
  if not Live(m) then return false end
  if m.buttons[m.focus or 0] then Untip(m.buttons[m.focus]) end
  if C.focused == m then C.focused = nil end
  m.ring:Hide()
  m.frame:Hide()
  C.PadApply()
  Closed(m)
  local P = ns.Pad
  if P and P.MenuOpen and P.MenuOpen() and P.CloseMenu then pcall(P.CloseMenu) end
  return true
end
function C.Back(m)
  if not Live(m) then return false end
  if m.onBack then
    local ok, err = pcall(m.onBack)
    if not ok then LogError("choices onBack", err) end
  else
    Menu.Hide(m)
    Closed(m)
  end
  -- (the pad the map's again: its ring back on the button the menu was opened from, if it's one the pad reaches)
  if not C.padBound and m.anchorButton and ns.Pad and ns.Pad.FocusButton then pcall(ns.Pad.FocusButton, m.anchorButton) end
  return true
end

function Menu.SetItems(m, items, title)
  if not Live(m) then return false end
  m.items = C.CopyItems(items)
  if title ~= nil then
    local t = C.Plain(title)
    m.title = t ~= "" and t or nil
  end
  Layout(m)
  FocusFirst(m)
  return #m.buttons
end
function Menu.Show(m)
  if not Live(m) then return false end
  m.frame:Show()
  C.PadApply()
  return true
end
function Menu.Hide(m)
  if not Live(m) then return false end
  if m.buttons[m.focus or 0] then Untip(m.buttons[m.focus]) end
  m.frame:Hide()
  C.PadApply()
  return true
end
function Menu.IsShown(m) return Live(m) and m.frame:IsShown() and true or false end
-- The controller's focus to this menu (another menu's taken off); it works the pad while shown. True when given.
function Menu.Focus(m)
  if not Live(m) then return false end
  local old = C.focused
  C.focused = m
  if old and old ~= m and Live(old) then C.SetFocusIndex(old, old.focus) end
  if not (m.items[m.focus or 0] and not m.items[m.focus].disabled) then m.focus = Next(m, 0, 1) end
  C.PadApply()
  C.SetFocusIndex(m, m.focus)
  return true
end
function Menu.HasFocus(m) return Live(m) and C.focused == m or false end
function Menu.Release(m)
  if not Live(m) then return false end
  for _, b in ipairs(m.buttons) do GiveButton(b) end
  m.buttons, m.items = {}, {}
  m.onPick, m.onBack, m.onClose = nil, nil, nil
  m.released = true
  local f = m.frame
  C.menus[f] = nil
  if C.focused == m then C.focused = nil end
  m.ring:Hide()
  m.ring:SetParent(f)
  f:Hide()
  f:ClearAllPoints()
  f:SetParent(Holder())
  C.free[#C.free + 1] = { frame = f, ring = m.ring }
  C.PadApply()
  return true
end

local function IsFrame(p)
  if type(p) ~= "table" then return false end
  local ok, kind = pcall(function() return p:GetObjectType() end)
  return ok and type(kind) == "string" and type(p.CreateTexture) == "function"
end

-- AzerothGPS.Choices(parent, opts): the menu, or nil and why ("bad_parent", "bad_options", "not_ready": the map's
-- buttons not built yet).
function C.New(parent, opts)
  if not IsFrame(parent) then return nil, "bad_parent" end
  if opts ~= nil and type(opts) ~= "table" then return nil, "bad_options" end
  opts = opts or {}
  if type(opts.onPick) ~= "function" then return nil, "bad_options" end
  if opts.onBack ~= nil and type(opts.onBack) ~= "function" then return nil, "bad_options" end
  if opts.onClose ~= nil and type(opts.onClose) ~= "function" then return nil, "bad_options" end
  local g = G()
  if not (g and g.NewRoundButton) and #C.freeButtons == 0 then return nil, "not_ready" end
  local layout = opts.layout == "column" and "column" or "row"
  local anchor
  if IsFrame(opts.anchor) then
    -- (a frame, the companion's own map button: out from it as a flyout from its button, a row to its left (the map's
    -- right-hand column: room that way), its last nearest; a column up from it)
    if layout == "column" then
      anchor = { "BOTTOM", opts.anchor, "TOP", 0, C.FLYOUT_GAP }
    else
      anchor = { "RIGHT", opts.anchor, "LEFT", -C.FLYOUT_GAP, 0 }
    end
  elseif type(opts.anchor) == "table" and type(opts.anchor[1]) == "string" then
    local a = opts.anchor
    anchor = { a[1], (type(a[2]) == "table" or type(a[2]) == "string") and a[2] or nil,
      type(a[3]) == "string" and a[3] or nil, tonumber(a[4]) or 0, tonumber(a[5]) or 0 }
  end
  local m = setmetatable({}, { __index = Menu })
  local reuse = table.remove(C.free)
  local f
  if reuse then
    f, m.ring = reuse.frame, reuse.ring
    f:SetParent(parent)
  else
    f = CreateFrame("Frame", nil, parent)
    m.ring = NewRing(f)
    -- (hidden with its window too: the controller let go; shown again, taken back if it has the focus)
    f:SetScript("OnShow", function(self) if C.menus[self] then C.PadApply() end end)
    f:SetScript("OnHide", function(self)
      local mm = C.menus[self]
      if not mm then return end
      -- (its parent hidden, the companion's window closed: the menu hidden too and its pad focus dropped, the map's
      -- ring back on its anchor button if the pad reaches it)
      if self:IsShown() then
        if mm.buttons[mm.focus or 0] then Untip(mm.buttons[mm.focus]) end
        self:Hide()
        if C.focused == mm then C.focused = nil end
        mm.ring:Hide()
        C.PadApply()
        Closed(mm)
        if not C.padBound and mm.anchorButton and ns.Pad and ns.Pad.FocusButton then
          pcall(ns.Pad.FocusButton, mm.anchorButton)
        end
        return
      end
      C.PadApply()
    end)
  end
  if parent.GetFrameLevel then pcall(f.SetFrameLevel, f, (parent:GetFrameLevel() or 1) + 2) end
  m.frame, m.parent, m.anchor = f, parent, anchor
  m.anchorButton = anchor and IsFrame(anchor[2]) and anchor[2] or nil
  m.layout = layout
  m.onPick = opts.onPick
  m.onBack = opts.onBack
  m.onClose = opts.onClose
  m.buttons, m.items = {}, {}
  m.released = nil
  C.menus[f] = m
  Place(m)
  f:Hide()
  Menu.SetItems(m, opts.items, opts.title)
  return m, nil
end

---------------------------------------------------------------------------
-- The controller
---------------------------------------------------------------------------

-- The D-pad as in the map menu's flyouts: up and right the next, down and left the one before, round at the ends (a
-- column: up and down only).
function C.PadDo(what)
  local m = C.focused
  if not (Live(m) and m.frame:IsVisible()) then return false end
  if what == "a" then
    return C.Pick(m, m.focus)
  elseif what == "b" then
    return C.Back(m)
  elseif what == "y" then
    return C.CloseAll(m)
  end
  -- (a column: up and down only, as the map menu's column; left and right do nothing there)
  if m.layout == "column" and (what == "left" or what == "right") then return true end
  local step = (what == "up" or what == "right") and 1 or -1
  local i
  if m.focus then i = Next(m, m.focus, step) else i = step > 0 and Next(m, 0, 1) or Next(m, 1, -1) end
  if i then C.SetFocusIndex(m, i) end
  return true
end

local owner
local padButtons = {}
local function Owner()
  if not owner then
    owner = CreateFrame("Frame", C.PAD_OWNER, UIParent)
    owner:Hide()
  end
  return owner
end
-- { [pad key] = { { what, mod }, ... } } now: the D-pad's moves, Select's "a" and Back's "b" by the player's bindings
-- (a pair: its key, with its modifier to be held)
function C.Keys()
  local out = {}
  local function add(key, what, mod)
    if type(key) ~= "string" or key == "" then return end
    out[key] = out[key] or {}
    table.insert(out[key], { what = what, mod = mod })
  end
  for key, what in pairs(C.MOVE_KEYS) do add(key, what) end
  local P = ns.Pad
  for id, what in pairs({ select = "a", back = "b" }) do
    local bind = P and P.Key and P.Key(id) or nil
    local mod, key
    if P and P.Split then mod, key = P.Split(bind) else key = bind end
    if not key then mod, key = nil, C.DEFAULT_KEYS[id] end
    add(key, what, mod)
  end
  -- (the player's map menu key, Y by default: the menu and the map menu closed together, as from Map Layers' flyout)
  local mm = P and P.Key and P.Key("menu") or nil
  local mmod, mkey
  if P and P.Split then mmod, mkey = P.Split(mm) else mkey = mm end
  if mkey then add(mkey, "y", mmod) end
  return out
end
-- what a press of `key` does now: a pair whose modifier is held first, else the key's own
function C.KeyAction(key)
  local list = (C.boundKeys or {})[key]
  if not list then return nil end
  local downs = ns.Pad and ns.Pad.KeysDown and ns.Pad.KeysDown() or {}
  local plain
  for _, e in ipairs(list) do
    if e.mod then
      if downs[e.mod] then return e.what end
    elseif not plain then
      plain = e.what
    end
  end
  return plain
end
local function PadButton(key)
  local b = padButtons[key]
  if b then return b end
  b = CreateFrame("Button", "AzerothGPSChoicesPad_" .. key, Owner())
  b:RegisterForClicks("AnyDown") -- (on the key's down: an up-only button does nothing on a pad)
  b:SetScript("OnClick", function()
    if ns.Pad and ns.Pad.SawInput then pcall(ns.Pad.SawInput, true) end
    local what = C.KeyAction(key)
    if not what then return end
    local ok, err = pcall(C.PadDo, what)
    if not ok then LogError("choices controller", err) end
  end)
  padButtons[key] = b
  return b
end
local function KeysSig(keys)
  local parts = {}
  for key, list in pairs(keys) do
    for _, e in ipairs(list) do parts[#parts + 1] = key .. "=" .. e.what .. ":" .. tostring(e.mod) end
  end
  table.sort(parts)
  return table.concat(parts, ",")
end

-- Bound while the menu with the focus shows, a controller in use (Options > Controller's support on), out of combat;
-- not while the first-run setup or Options has the pad.
function C.PadWanted()
  local m = C.focused
  if not (Live(m) and m.frame:IsVisible() and #m.buttons > 0) then return false end
  local P = ns.Pad
  if not (P and P.Active and P.Active()) then return false end
  if InCombat() then return false end
  if ns.Setup and ns.Setup.Shown and ns.Setup.Shown() then return false end
  if P.Opt and P.Opt.Open and P.Opt.Open() then return false end
  return true
end
function C.PadApply()
  if Locked() then return false end
  local want = C.PadWanted() and true or false
  local keys = want and C.Keys() or nil
  local sig = keys and KeysSig(keys) or nil
  if want and C.padBound and sig ~= C.boundSig then -- (the player's Select or Back changed meanwhile: bound again)
    pcall(ClearOverrideBindings, Owner())
    for key in pairs(keys) do
      PadButton(key)
      pcall(SetOverrideBindingClick, Owner(), true, key, "AzerothGPSChoicesPad_" .. key, "LeftButton")
    end
    C.boundKeys, C.boundSig = keys, sig
  end
  if want ~= C.padBound then
    local o = Owner()
    if want then
      for key in pairs(keys) do
        PadButton(key)
        pcall(SetOverrideBindingClick, o, true, key, "AzerothGPSChoicesPad_" .. key, "LeftButton")
      end
      C.boundKeys, C.boundSig = keys, sig
    else
      pcall(ClearOverrideBindings, o)
      C.boundKeys, C.boundSig = nil, nil
    end
    C.padBound = want
    -- (the map's own bindings off meanwhile, back after: Pad.Wanted)
    if ns.Pad and ns.Pad.Apply and not C.inPadApply then
      C.inPadApply = true
      pcall(ns.Pad.Apply)
      C.inPadApply = nil
    end
    local m = C.focused
    if Live(m) then
      if want and not m.focus then m.focus = Next(m, 0, 1) end
      C.SetFocusIndex(m, m.focus)
    end
  end
  return want
end
-- before combat's lockdown (Pad.Clear: PLAYER_REGEN_DISABLED, logout)
function C.PadClear()
  if owner and not Locked() then pcall(ClearOverrideBindings, owner) end
  C.padBound = false
  C.boundKeys, C.boundSig = nil, nil
  for _, m in pairs(C.menus) do
    m.ring:Hide()
    if m.buttons[m.focus or 0] then Untip(m.buttons[m.focus]) end
  end
end
