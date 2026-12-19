-- Options window, minimap button, and the entry in the game's AddOns options.
local _, ns = ...
local L = ns.L or setmetatable({}, { __index = function(_, k) return k end }) -- (the game's language: Locales.lua)
local Format = ns.Format or string.format

local O = {}
ns.Options = O

local window
local controls = {} -- refresh functions, run when the window opens or settings change

local function GPS() return ns.settings.gps end
-- Each map window's own layers (1.4.16, Core.lua's ns.LayerView): Options > Map icons' layer switches change the
-- window picked at their top (`O.layerWindow`: "map", the GPS map's, every time the options open; "extra", "minimap").
-- A map menu's right-click flyout reads and sets them for the window it was opened from (O.WithLayerWindow).
-- The layers on other pages (Map's height profile and floor picker, Routing's enemy areas): the GPS map's, or the
-- flyout's window.
O.layerWindow = "map"
local function LGPS() return ns.LayerView(GPS(), O.layerWindowNow or O.layerWindow) end
local function FGPS() return ns.LayerView(GPS(), O.layerWindowNow or "map") end
O.LGPS = LGPS
-- `fn(...)` run with the layer switches reading and setting window `win`'s layers: its result (one value)
function O.WithLayerWindow(win, fn, ...)
  if O.layerSig == nil and ns.LayerSetsSig then O.layerSig = ns.LayerSetsSig(GPS()) end
  local was = O.layerWindowNow
  O.layerWindowNow = win
  local ok, v = pcall(fn, ...)
  O.layerWindowNow = was
  if not ok then error(v, 0) end
  return v
end
-- A Quest Route toggle set here (QuestWays.lua): the others of its group off, the button's menu shown again.
local function QuestToggle(id, on)
  local G = ns.GPS
  if G and G.SetQuestToggle then G.SetQuestToggle(id, on) end
  if G and G.RefreshQuestWays then G.RefreshQuestWays() end
end

local function Apply()
  if O.ApplyKnobs then O.ApplyKnobs() end -- (Options > Performance's knobs onto their constants)
  ns.GPS.ApplySettings()
  if ns.GPS.RefreshQuick then ns.GPS.RefreshQuick() end -- (Map Layers' buttons: lit or gray as the options say)
  if ns.Arrow then ns.Arrow.Apply() end
  if ns.Looks then ns.Looks.Apply() end
  if O.button then O.UpdateButton() end
  -- (the extra window's or the minimap's own layers changed here, 1.4.16: every map drawn again, its quick buttons too)
  local sig = ns.LayerSetsSig and ns.LayerSetsSig(GPS())
  if sig and O.layerSig and sig ~= O.layerSig and ns.GPS.LayersChanged then
    O.layerSig = sig
    ns.GPS.LayersChanged()
  end
  O.layerSig = sig
  O.RefreshControls()
  if O.EnforceFolds then O.EnforceFolds() end
end
O.Apply = Apply
-- The window's controls refreshed, its layer switches by the window picked in it (not a map menu flyout's, run meanwhile)
function O.RefreshControls()
  local was = O.layerWindowNow
  O.layerWindowNow = nil
  local ok, err = pcall(function() for _, refresh in ipairs(controls) do refresh() end end)
  O.layerWindowNow = was
  if not ok then error(err, 0) end
end
-- refresh the window's controls (a setting changed elsewhere, e.g. a quick button)
function O.Refresh()
  if ns.LayerSetsSig and ns.settings then O.layerSig = ns.LayerSetsSig(GPS()) end
  O.RefreshControls()
  if O.EnforceFolds then O.EnforceFolds() end
end

---------------------------------------------------------------------------
-- Widgets (built from basic textures so they work on any client version)
---------------------------------------------------------------------------

-- Which setting each control changes (1.2.0): `Key("locked")` before making a control names it, and the control made
-- next is listed in O.settingControls as { key, page (the page's id), control, mirror }. The tests read it: every
-- setting has one control, on one page (a `mirror` is a second one kept on purpose: the Quick buttons' "On" column).
-- A control with an `enabled` function is gray while it returns false, and says so in `control.agpsOn`.
O.settingControls = {}
local trackKey, trackPage, trackSection
local StartGroup -- (the search's groups: made in BuildWindow)
local function Key(key)
  trackKey = key
  if StartGroup then StartGroup("setting") end
end
local NewTagTrack -- ("New" tags on the controls made: BuildWindow's)
local function Track(control, mirror)
  if not trackKey then return end
  -- (`spec`: how the control reads and sets its setting, the map menu's flyouts' second control for it, MenuFlyouts.lua;
  -- `section`: the title of the section it's in)
  O.settingControls[#O.settingControls + 1] = { key = trackKey, page = trackPage, control = control, mirror = mirror,
    spec = type(control) == "table" and control.agpsSpec or nil, section = trackSection }
  if NewTagTrack and not mirror then NewTagTrack(trackKey, control) end
  trackKey = nil
end
local INDENT = 20 -- a dependent option, under its parent

-- `enabled` (optional): a function; the checkbox is grayed out while it returns false.
local function Checkbox(parent, label, tooltip, get, set, enabled)
  local cb = CreateFrame("CheckButton", nil, parent, "UICheckButtonTemplate")
  cb:SetSize(24, 24)
  local text = cb:CreateFontString(nil, "ARTWORK", "GameFontHighlight")
  text:SetPoint("LEFT", cb, "RIGHT", 2, 0)
  text:SetText(label)
  cb.label = text
  cb:SetScript("OnClick", function(self)
    set(self:GetChecked() and true or false)
    Apply()
  end)
  if tooltip then
    cb:SetScript("OnEnter", function(self)
      GameTooltip:SetOwner(self, "ANCHOR_RIGHT")
      GameTooltip:SetText(label, 1, 1, 1)
      GameTooltip:AddLine(tooltip, nil, nil, nil, true)
      -- (`agpsOffTip`: why it's gray, shown only while it is)
      if self.agpsOn == false and self.agpsOffTip then
        GameTooltip:AddLine(" ")
        GameTooltip:AddLine(self.agpsOffTip, 1, 0.5, 0.25, true)
      end
      GameTooltip:Show()
    end)
    cb:SetScript("OnLeave", GameTooltip_Hide)
    -- (grayed, the game sends a disabled button no OnEnter, so its tooltip and the reason it's gray never showed:
    -- QA #888/#889, the world map option with the controller UI on)
    if cb.SetMotionScriptsWhileDisabled then cb:SetMotionScriptsWhileDisabled(true) end
  end
  controls[#controls + 1] = function()
    cb:SetChecked(get())
    if enabled then
      local on = enabled() and true or false
      cb.agpsOn = on
      cb:SetEnabled(on)
      text:SetFontObject(on and "GameFontHighlight" or "GameFontDisable")
    end
  end
  cb.agpsSpec = { kind = "check", label = label, tip = tooltip, get = get, set = set, enabled = enabled }
  Track(cb)
  return cb
end

-- The key that shows and hides the map (Bindings.xml): click, then press a key (with
-- Shift/Ctrl/Alt if wanted); Escape cancels, right-click clears it. Saved like any other
-- key binding (also in the game's Key Bindings, under AddOns). Not in combat: the game
-- doesn't allow changing key bindings then.
O.BINDING = "AZEROTHGPS_TOGGLE"
local MODIFIER_KEYS = { LSHIFT = true, RSHIFT = true, LCTRL = true, RCTRL = true, LALT = true, RALT = true,
  LMETA = true, RMETA = true, UNKNOWN = true }

local function SaveKeys()
  if SaveBindings then SaveBindings(GetCurrentBindingSet and GetCurrentBindingSet() or 1) end
end

-- The show/hide key's Set Key takes a controller button too (a player's report for 1.3.14: "no way to bind opening the
-- map to a controller button through the menus"; addon frames get no gamepad events of their own, so Options >
-- Controller's capture, Pad.BeginCapture, waits for it alongside the keyboard): a pad active, the next button (or the
-- game's Gamepad Shift/Ctrl/Alt with one, "SHIFT-PADBACK") is the key, saved with SetBinding and SaveBindings by
-- Pad.SetBind; a button the game uses is asked about first. Escape, or B held, cancels. With the game's controller UI
-- on, a button press can't open it (Pad.ToggleBlocked): said there, with the macro, and only a keyboard key taken.
local function PadOn(binding)
  local P = ns.Pad
  return binding == O.BINDING and P and P.BeginCapture and P.Device and P.Device() ~= nil and P or nil
end
-- `opts` (optional): { own = true } a copy elsewhere (What's New's, WhatsNew.lua): not the one O.keyBinds names, not
-- in this window's controls (holder.Refresh its own); `changed` called when its key is set or cleared.
local function KeyBind(parent, label, binding, tip, opts)
  binding = binding or O.BINDING
  local own = opts and opts.own
  local function Changed() if opts and opts.changed then pcall(opts.changed) end end
  local holder = CreateFrame("Frame", nil, parent)
  holder:SetSize(360, 26)
  local text = holder:CreateFontString(nil, "ARTWORK", "GameFontHighlight")
  text:SetPoint("LEFT", 4, 0)
  text:SetText(label)
  local b = ns.UI.NewButton(holder)
  b:SetSize(130, 22)
  b:SetPoint("LEFT", text, "RIGHT", 10, 0)
  local msg = holder:CreateFontString(nil, "ARTWORK", "GameFontDisableSmall")
  msg:SetPoint("LEFT", b, "RIGHT", 8, 0)
  holder.button, holder.msg, holder.label = b, msg, text -- (the tests; the label: a "New" tag's hover)
  if not own then
    O.keyBinds = O.keyBinds or {}
    O.keyBinds[binding] = holder
  end
  local waiting, padWait = false, nil
  local function Refresh()
    local shown = {}
    for _, key in ipairs({ GetBindingKey and GetBindingKey(binding) }) do
      if type(key) == "string" then
        local P = ns.Pad
        local k = P and P.GameSplit and select(2, P.GameSplit(key))
        if k and k:find("^PAD") and P.BindLabel then
          shown[#shown + 1] = P.BindLabel(key) -- (a controller button: as Options > Controller names it, "LT + Back")
        else
          shown[#shown + 1] = GetBindingText and GetBindingText(key) or key
        end
      end
    end
    b:SetText(waiting and (padWait and L["Press a key or button..."] or L["Press a key..."])
      or (#shown > 0 and table.concat(shown, ", ") or L["Not bound"]))
  end
  local function Stop()
    waiting = false
    b:EnableKeyboard(false)
    local P = padWait
    padWait = nil
    if P and P.Capturing() == "toggle" then P.CancelCapture() end
    Refresh()
  end
  -- (waiting for a key: a controller button too, Pad's capture, when a pad's active)
  local function WaitPad()
    local P = PadOn(binding)
    if not P then return end
    if P.ToggleBlocked and P.ToggleBlocked() then
      msg:SetText(L["|cffff6060Controller UI on: a keyboard key only (its tooltip says why).|r"])
      return
    end
    local token = {}
    padWait = P
    holder.padToken = token
    P.BeginCapture("toggle", function(r, key, why)
      if holder.padToken ~= token then return end
      holder.padToken = nil
      padWait = nil -- (done: Stop doesn't cancel it again)
      if r == true then
        msg:SetText(string.format(L["Controller: %s opens and closes the map."], P.BindLabel(key)))
      elseif r == "wait" or r == false then
        msg:SetText("|cffff6060" .. tostring(why or "") .. "|r")
      end
      if waiting then Stop() end
    end)
  end
  b:RegisterForClicks("LeftButtonUp", "RightButtonUp")
  b:SetScript("OnClick", function(_, button)
    msg:SetText("")
    if InCombatLockdown and InCombatLockdown() then
      msg:SetText(L["|cffff6060Not in combat.|r"])
      return
    end
    if button == "RightButton" then
      local key = GetBindingKey and GetBindingKey(binding)
      while key do
        SetBinding(key)
        key = GetBindingKey(binding)
      end
      SaveKeys()
      Stop()
      Changed()
      return
    end
    if waiting then Stop() return end
    waiting = true
    b:EnableKeyboard(true)
    WaitPad()
    Refresh()
  end)
  b:SetScript("OnKeyDown", function(self, key)
    if not waiting then return end
    if key == "ESCAPE" then Stop() return end
    if MODIFIER_KEYS[key] then return end -- wait for the key itself
    if InCombatLockdown and InCombatLockdown() then Stop() return end
    local full = (IsAltKeyDown() and "ALT-" or "") .. (IsControlKeyDown() and "CTRL-" or "")
      .. (IsShiftKeyDown() and "SHIFT-" or "") .. key
    local before = GetBindingAction and GetBindingAction(full)
    local keep = {} -- (a controller button it's on stays: a key and a button can both show and hide it)
    local old = GetBindingKey and GetBindingKey(binding)
    while old do -- one key for it
      SetBinding(old)
      if ns.Pad and ns.Pad.GameSplit and select(2, ns.Pad.GameSplit(old)):find("^PAD") then keep[#keep + 1] = old end
      old = GetBindingKey(binding)
    end
    for _, k in ipairs(keep) do SetBinding(k, binding) end
    if SetBinding(full, binding) then
      SaveKeys()
      if before and before ~= "" and before ~= binding then
        msg:SetText(string.format(L["Was: %s"], GetBindingName and GetBindingName(before) or before))
      end
    else
      msg:SetText(L["|cffff6060That key can't be used.|r"])
    end
    Stop()
    Changed()
  end)
  b:SetScript("OnHide", function() if waiting then Stop() end end)
  -- setting OnKeyDown turns keyboard capture on: off until it's waiting for a key, or
  -- the character can't be moved while this page shows
  b:EnableKeyboard(false)
  b:SetScript("OnEnter", function(self)
    GameTooltip:SetOwner(self, "ANCHOR_RIGHT")
    GameTooltip:SetText(label, 1, 1, 1)
    GameTooltip:AddLine(tip or L["Click, then press a key (Shift, Ctrl or Alt with it if you like) or a controller button. The same key shows and hides the map. Escape cancels, right-click clears it. Also in the game's Key Bindings, under AddOns, and in Options > Controller."], nil, nil, nil, true)
    local P = binding == O.BINDING and ns.Pad
    if P and P.ToggleBlocked and P.ToggleBlocked() then
      GameTooltip:AddLine(" ")
      GameTooltip:AddLine(P.TOGGLE_UI_NOTE, nil, nil, nil, true)
    end
    GameTooltip:Show()
  end)
  b:SetScript("OnLeave", GameTooltip_Hide)
  holder.Refresh = Refresh
  if not own then controls[#controls + 1] = Refresh end
  return holder
end
O.KeyBind = KeyBind

-- `enabled` (optional): a function; the slider is grayed out while it returns false. `tip` (optional): its tooltip.
local function Slider(parent, label, minV, maxV, step, fmt, get, set, enabled, tip)
  local holder = CreateFrame("Frame", nil, parent)
  holder:SetSize(260, 40)
  local title = holder:CreateFontString(nil, "ARTWORK", "GameFontNormalSmall")
  title:SetPoint("TOPLEFT")
  title:SetText(label)
  holder.title = title
  local value = holder:CreateFontString(nil, "ARTWORK", "GameFontHighlightSmall")
  value:SetPoint("TOPRIGHT")
  holder.valueText = value -- (the tests)

  local s = CreateFrame("Slider", nil, holder, "BackdropTemplate")
  s:SetOrientation("HORIZONTAL")
  s:SetPoint("TOPLEFT", 0, -16)
  s:SetPoint("TOPRIGHT", 0, -16)
  s:SetHeight(16)
  s:SetBackdrop({
    bgFile = "Interface\\Buttons\\UI-SliderBar-Background",
    edgeFile = "Interface\\Buttons\\UI-SliderBar-Border",
    tile = true, tileSize = 8, edgeSize = 8,
    insets = { left = 3, right = 3, top = 6, bottom = 6 },
  })
  s:SetThumbTexture("Interface\\Buttons\\UI-SliderBar-Button-Horizontal")
  s:SetMinMaxValues(minV, maxV)
  holder.slider = s
  s:SetValueStep(step)
  s:SetObeyStepOnDrag(true)
  local updating = false
  local function Text(v) return type(fmt) == "function" and tostring(fmt(v)) or fmt:format(v) end
  s:SetScript("OnValueChanged", function(_, v)
    value:SetText(Text(v))
    if updating then return end
    set(v)
    Apply() -- other controls may follow this one (e.g. combat opacity follows opacity)
  end)
  -- (a controller's left and right: a step, PadOptions.lua)
  s.padStep = function(d)
    if s.IsEnabled and not s:IsEnabled() then return end
    set(math.max(minV, math.min(maxV, (tonumber(get()) or minV) + d * step)))
    Apply()
  end
  s:EnableMouseWheel(true)
  s:SetScript("OnMouseWheel", function(self, d)
    if self:IsEnabled() then self:SetValue(self:GetValue() + d * step) end
  end)
  if tip then
    s:SetScript("OnEnter", function(self)
      GameTooltip:SetOwner(self, "ANCHOR_RIGHT")
      GameTooltip:SetText(label, 1, 1, 1)
      GameTooltip:AddLine(tip, nil, nil, nil, true)
      GameTooltip:Show()
    end)
    s:SetScript("OnLeave", GameTooltip_Hide)
  end
  controls[#controls + 1] = function()
    updating = true
    s:SetValue(get())
    value:SetText(Text(get()))
    updating = false
    local on = not enabled or enabled()
    holder.agpsOn = on and true or false
    if on then s:Enable() else s:Disable() end
    s:SetAlpha(on and 1 or 0.4)
    title:SetFontObject(on and "GameFontNormalSmall" or "GameFontDisableSmall")
    value:SetFontObject(on and "GameFontHighlightSmall" or "GameFontDisableSmall")
  end
  holder.agpsSpec = { kind = "slider", label = label, tip = tip, min = minV, max = maxV, step = step, text = Text, get = get,
    set = set, enabled = enabled }
  Track(holder)
  return holder
end

local function Button(parent, label, width, onClick)
  local b = ns.UI.NewButton(parent)
  b:SetSize(width, 22)
  b:SetText(label)
  -- (a longer language's label: the button grows to fit it)
  local tw = b.GetTextWidth and b:GetTextWidth()
  if tw and tw + 24 > width then b:SetWidth(tw + 24) end
  b:SetScript("OnClick", function() onClick(); Apply() end)
  return b
end

---------------------------------------------------------------------------
-- "New" tags
---------------------------------------------------------------------------

-- (1.4.3, Kooki3z 2026-11-28: "a "New" tiny text ... when new settings are added/changed and once player mouses over
-- it or controller highlights it it goes away") Each id here, a setting's key (or "bind:" and a key binding's name,
-- for a Set key button), is tagged with the release that added it or changed it a lot. A tag shows only while that
-- release is the one running or a later one (ns.VERSION: an older release's tags never show) and the player hasn't
-- seen it at that release: a small "New" after its label, after its section's title while any of the section's is
-- unseen, and after its page's name in the list while any of the page's is. Hovering the control, or a controller's
-- highlight on it (PadOptions' PO.SetFocus), marks it seen: ns.db.newSeen[id] = that release, account-wide
-- (AzerothGPSDB, as the sections' folds are), so the same id tagged again with a later release shows again.
-- Options > Help's Clear New Tags marks them all. A release's new or changed options: a line each here, its version
-- the release they ship in.
O.NEW_TAGS = {
  -- 1.4.3
  texturedInteriors = "1.4.3", -- (Map: Textured interior maps)
  ["bind:AZEROTHGPS_CENTERMAP"] = "1.4.3", -- (Map, Center map: its key)
  centerMapSize = "1.4.3", centerMapAlpha = "1.4.3", centerMapZoom = "1.4.3",
  centerMapRotate = "1.4.3", centerMapOutlines = "1.4.3", centerMapArt = "1.4.3",
  centerMapShape = "1.4.3", centerMapShapeAuto = "1.4.3", centerMapFade = "1.4.3", centerMapKeep = "1.4.3",
  centerMapUnlocked = "1.4.3", centerMapArtOutside = "1.4.3",
  -- (not shareRouteSpf, Routing's Share my route with addons made for Shortest Path: on by default, no tag; Kooki3z
  -- 2026-11-29, kept off What's New too)
  -- 1.4.4
  arrowStyle = "1.4.4", -- (Directions: Arrow style: new in 1.4.3, the 3D arrow its default since 1.4.4, Kooki3z)
  centerMapToggle = "1.4.4", centerMapToggleCombat = "1.4.4", -- (Map, Center map: tap its key to toggle it)
  -- 1.4.5 (item 196, Kooki3z 2026-12-01: every new or changed option gets its tag; test_new_tags.py checks the defaults,
  -- ranges and choices against the last release's, tests/data/options_release.json)
  showCrosshair = "1.4.5", -- (Map: Show the crosshair and Confirm Route button, item 192)
  guideStepsAhead = "1.4.5", -- (Routing, Leveling guides: Route this many guide steps ahead, item 169)
  centerMapSize = "1.4.5", -- (up to 100% now, and a bigger center map shows more ground at the same scale, item 177)
  centerMapZoom = "1.4.5", -- (its scale at the default size now)
  centerMapArt = "1.4.5", -- (No map art / Faint map art as pictures, item 168)
  questLevelOrder = "1.4.5", -- (About to turn gray first removed, item 197)
  questAreaShiftClick = "1.4.5", -- (Map: Shift-click a quest icon to hide its area, item 202)
  -- 1.4.6
  volunteerRole = "1.4.6", -- (General: Data volunteer, items 187/194)
  useQuestieData = "1.4.6", -- (General, Search: Use Questie's NPC data when installed, QuestieData.lua)
  svFlightOffer = "1.4.6", -- (Map Menu: Offer Is This Elwynn? on flights, item 218)
  -- 1.4.7
  style = "1.4.7", -- (Map: Map style: World Map and No Spoiler Map gone, No Map named No change; Kooki3z 2026-12-04)
  noMapInsides = "1.4.7", -- (Map: Show building insides, with No change)
  arrowToStop = "1.4.7", -- (Directions: Arrow points straight at the next stop)
  arrowTilt = "1.4.7", -- (Directions: Tilt the arrow for stairs and floors)
  -- 1.4.8
  layerCityIcons = "1.4.8", -- (Map icons: Show city icons, the capitals' tower icons; Kooki3z)
  cityIconSize = "1.4.8", taxiIconSize = "1.4.8", -- (Map icons: City icon size, Flight master icon size)
  herbIconOpacity = "1.4.8", oreIconOpacity = "1.4.8", -- (Map icons: Herb icon opacity, Ore icon opacity; Kooki3z)
  -- 1.4.9
  farmNodeCooldown = "1.4.9", -- (Map icons, after Ore: Skip nodes reached recently, 10 minutes then; Kooki3z)
  collectorReminder = "1.4.9", -- (General, Data volunteer: Remind me to upload my collected data; VolunteersReminder.lua)
  arrowTattoo = "1.4.9", -- (Directions: Arrow tattoo, after Arrow style; Kooki3z)
  routeColor = "1.4.9", -- (Map: Route color: Match raid icon (the default), Pink, Black or Rainbow; Blue gone; Kooki3z)
  firstStopMarker = "1.4.9", -- (Map: First stop's raid icon; Kooki3z)
  routeColorAllStops = "1.4.9", -- (Map: For all stops, under Route color; Kooki3z)
  -- 1.4.10
  avoidNoGo = "1.4.10", -- (Routing, after Avoid elite enemy areas: Avoid my no-go areas; NoGo.lua, Track C item 17)
  useBoats = "1.4.10", useZeppelins = "1.4.10", useTram = "1.4.10", -- (Routing, Ways to travel: each kind on or off; item 12)
  teleportsPermanentOnly = "1.4.10", -- (Routing, under Use class teleports and teleport items: Permanent items only)
  flyAllowance = "1.4.10", -- (Routing, under Use flight paths: Fly instead of a long walk; item 4)
  mapTips = "1.4.10", -- (Map, after Floor picker: Show tips when the map menu opens; item 252)
  iconStack = "1.4.10", -- (Map icons, after Round icons: Icon stack; IconSpread.lua, item 253)
  guidePick = "1.4.10", -- (Routing, Leveling guides: Route follows this guide; GuidePicker.lua, issue #1157)
  -- 1.4.11
  farmRespawnMin = "1.4.11", farmLoopNodesOnly = "1.4.11", -- (Map icons, under Skip nodes reached recently: item 246)
  farmWholeLoop = "1.4.11", -- (Map icons, after Only the loop's nodes while farming: item 246)
  layerMailboxes = "1.4.11", iconYdMailboxes = "1.4.11", -- (Map icons: Mailboxes, after NPCs in buildings, and its slider; item 273)
  shopButton = "1.4.11", shopBank = "1.4.11", shopAutoBuy = "1.4.11", shopSpendPct = "1.4.11", shopRepair = "1.4.11", shopReminder = "1.4.11", -- (Shopping list: the button in town, the bank counted; Kooki3z)
  -- 1.4.12
  perfAuto = "1.4.12", -- (Performance, under the presets: Ease off when the frame rate drops)
  -- (Performance: the knobs, O.KNOBS; Kooki3z: "more tweakable knobs")
  perfBackgroundMs = "1.4.12", perfRouteMs = "1.4.12", perfLoadMs = "1.4.12", perfLinkMs = "1.4.12",
  perfWaterMs = "1.4.12", perfOutlineMs = "1.4.12", perfGlideHz = "1.4.12", perfMinimapHz = "1.4.12",
  perfLoopAhead = "1.4.12", perfStillSeconds = "1.4.12", perfLoadLater = "1.4.12",
  -- 1.4.13
  questAreaFillOpacity = "1.4.13", -- (Map icons: Quest area fill opacity; Kooki3z)
  -- 1.4.15
  layerQuestTurnins = "1.4.15", -- (Map icons: Quest turn-ins (?), under Quests; Kooki3z)
  roughFirst = "1.4.15", -- (Performance, Working out routes: Show a quick route first; WorldGrid's WG.RoughFirst)
  -- 1.4.16
  questAddNew = "1.4.16", questAddTurnins = "1.4.16", -- (Routing, Quest Route: Add new quests / Add turn-ins to the current quest route; Kooki3z)
  -- 1.4.17
  questIncludePickups = "1.4.17", -- (Routing, Quest Route: Include quests to pick up, Questie's; Kooki3z)
}
-- (the Shopping list held for 1.4.11, item 264: its settings have no rows while ns.FEATURE_SHOPPING is off, Core.lua,
-- so no tags)
if not ns.FEATURE_SHOPPING then
  for _, k in ipairs({ "shopButton", "shopBank", "shopAutoBuy", "shopSpendPct", "shopRepair", "shopReminder" }) do O.NEW_TAGS[k] = nil end
end
-- (and 1.4.10's farming rows, held for 1.4.11 too: ns.FEATURE_FARMING, Core.lua)
if not ns.FEATURE_FARMING then
  for _, k in ipairs({ "farmRespawnMin", "farmLoopNodesOnly", "farmWholeLoop" }) do O.NEW_TAGS[k] = nil end
end
O.NEW_TAG_SIZE = 9 -- (the tag's font size: tiny, the game's own font for the language)
O.NEW_TAG_COLOR = { 1, 0.93, 0.2 } -- (bright yellow, over the gold of the titles)
-- The Arrow tattoo dropdown's tooltip while it's grayed out (Classic picked: the 3D arrow only), on the dropdown and
-- the controller UI's own (`own`); hovered while disabled too, so the mouse and a controller's focus both say why.
function O.TattooOffTip(dd, on)
  for _, w in ipairs({ dd, dd and dd.own or false }) do
    if w and w.HookScript then
      if w.SetMotionScriptsWhileDisabled then w:SetMotionScriptsWhileDisabled(true) end
      w:HookScript("OnEnter", function(self)
        if on() or not GameTooltip then return end
        GameTooltip:SetOwner(self, "ANCHOR_RIGHT")
        GameTooltip:SetText(L["Arrow tattoo"], 1, 1, 1)
        GameTooltip:AddLine(L["Only for the 3D arrow."], nil, nil, nil, true)
        GameTooltip:Show()
      end)
      w:HookScript("OnLeave", function() if not on() and GameTooltip_Hide then GameTooltip_Hide() end end)
    end
  end
end
local function VersionNums(v)
  local t = {}
  for d in tostring(v or ""):gmatch("%d+") do t[#t + 1] = tonumber(d) end
  return t
end
-- true when version `a` is `b` or later ("1.4.10" after "1.4.9")
function O.VersionAtLeast(a, b)
  local x, y = VersionNums(a), VersionNums(b)
  for i = 1, math.max(#x, #y) do
    local p, q = x[i] or 0, y[i] or 0
    if p ~= q then return p > q end
  end
  return true
end
-- the release `id` is tagged with, while it shows at all (this release's or a later one's); nil otherwise
function O.NewTagVersion(id)
  local v = id and O.NEW_TAGS[id]
  if type(v) ~= "string" then return nil end
  local running = O.RUNNING_VERSION or ns.VERSION -- (RUNNING_VERSION: the tests')
  if type(running) == "string" and running:match("^%d") and not O.VersionAtLeast(v, running) then return nil end
  return v
end
local function Seen() return ns.db and type(ns.db.newSeen) == "table" and ns.db.newSeen or nil end
function O.IsNew(id)
  local v = O.NewTagVersion(id)
  if not v then return false end
  local seen = Seen()
  return not (seen and seen[id] == v)
end
-- (the tag `id` seen: its "New" goes, and its section's and page's when it was their last)
function O.MarkSeen(id)
  if not (ns.db and O.IsNew(id)) then return false end
  if type(ns.db.newSeen) ~= "table" then ns.db.newSeen = {} end
  ns.db.newSeen[id] = O.NewTagVersion(id)
  O.RefreshNewTags()
  return true
end
-- Options > Help's Clear New Tags: every tag showing marked seen
function O.ClearNewTags()
  if not ns.db then return end
  if type(ns.db.newSeen) ~= "table" then ns.db.newSeen = {} end
  for id in pairs(O.NEW_TAGS) do
    local v = O.NewTagVersion(id)
    if v then ns.db.newSeen[id] = v end
  end
  O.RefreshNewTags()
end
-- (the frame a controller's highlight is on, PadOptions: its tag's, or the tag of the control it's part of)
function O.SeenFrame(f)
  for _ = 1, 6 do
    if type(f) ~= "table" then return false end
    if f.agpsNewId then return O.MarkSeen(f.agpsNewId) end
    f = f.GetParent and f:GetParent() or nil
  end
  return false
end
-- The tags made with the window (BuildWindow): `items` { id, label, badge, page, section }; `sections` a section's
-- { label, badge } by its search group; `tabs` the page list's badges by the page's number.
O.newTags = { items = {}, sections = {}, tabs = {} }
function O.NewBadge(parent)
  local b = parent:CreateFontString(nil, "OVERLAY", "GameFontNormalSmall")
  local ok, file, _, flags = pcall(b.GetFont, b)
  if ok and type(file) == "string" then b:SetFont(file, O.NEW_TAG_SIZE, flags) end
  b:SetTextColor(O.NEW_TAG_COLOR[1], O.NEW_TAG_COLOR[2], O.NEW_TAG_COLOR[3])
  b:SetText(L["New"])
  b.agpsNewTag = true
  b:Hide()
  return b
end
-- A hover area over `region` (a label's text, a tag): its OnEnter marks `id` seen. Motion only where the client
-- can (SetMouseClickEnabled false): a click goes through to what's under it.
function O.NewHover(parent, region, id)
  local h = CreateFrame("Frame", nil, parent)
  h:SetPoint("TOPLEFT", region, "TOPLEFT", -2, 2)
  h:SetPoint("BOTTOMRIGHT", region, "BOTTOMRIGHT", 2, -2)
  if h.SetMouseMotionEnabled and h.SetMouseClickEnabled then
    h:SetMouseMotionEnabled(true)
    h:SetMouseClickEnabled(false)
  else
    h:EnableMouse(true)
  end
  h.agpsNewId = id
  h.agpsNoPad = true -- (not a control a controller moves to: PadOptions' Collect)
  h:SetScript("OnEnter", function() O.MarkSeen(id) end)
  h:Hide()
  return h
end
-- (a badge after a label: on the label's frame, wherever the search has moved it; shown with it, its hover areas too)
local function ShowBadge(b, label, on, hovers)
  local parent = label.GetParent and label:GetParent()
  if parent and b:GetParent() ~= parent then b:SetParent(parent) end
  local shown = (on and (not label.IsShown or label:IsShown())) and true or false
  b:SetShown(shown)
  for _, h in ipairs(hovers or {}) do
    if parent and h:GetParent() ~= parent then h:SetParent(parent) end
    h:SetShown(shown)
  end
end
function O.RefreshNewTags()
  local reg = O.newTags
  local sections, pages = {}, {}
  for _, it in ipairs(reg.items) do
    local on = O.IsNew(it.id)
    if on then
      if it.section then sections[it.section] = true end
      if it.page then pages[it.page] = true end
    end
    ShowBadge(it.badge, it.label, on, it.hovers)
  end
  for g, s in pairs(reg.sections) do ShowBadge(s.badge, s.label, sections[g]) end
  local tabs = O.tabs or {}
  for n in pairs(pages) do
    local t = tabs[n]
    if t and t.text and not reg.tabs[n] then reg.tabs[n] = O.NewBadge(t) end
  end
  for n, b in pairs(reg.tabs) do
    local t = tabs[n]
    if t and pages[n] then
      -- (after the page's name: its width as shown, kept inside the list)
      local w = t.text:GetStringWidth() or 0
      b:ClearAllPoints()
      b:SetPoint("BOTTOMLEFT", t, "LEFT", math.min(10 + w + 2, (O.LIST_W or 150) - 8 - 24), -1)
    end
    b:SetShown(pages[n] and true or false)
  end
end

---------------------------------------------------------------------------
-- Window
---------------------------------------------------------------------------

-- "How to share": what's kept, where, and how to send it (the report form on azerothgps.com with the
-- map data pasted in; or the AzerothGPS Discord).
O.SHARE_URL = "https://azerothgps.com/report"
O.DISCORD_URL = "https://discord.gg/hHEguxVQFb"
-- Help improve's Thanks (issue #91): the OpenMap style's stitched map, built from an open-source addon
O.OPENMAP_URL = "https://www.curseforge.com/wow/addons/openmap"
O.FEEDBACK_URL = "https://azerothgps.com/feedback/#report" -- (Help > Debugging: the report form, to paste the log in)
O.SITE_URL = "https://azerothgps.com" -- (Options > Help: the website, with the guide and the report form)
-- (General > Help improve AzerothGPS, and the setup's page: where a Collector sends its data)
O.CONTRIBUTE_URL = "https://azerothgps.com/contribute/"
O.COLLECTOR_URL = "https://azerothgps.com/collector/"
function O.VolunteerLinks()
  return {
    { id = "contribute", label = L["Upload on the website"], short = "azerothgps.com/contribute", url = O.CONTRIBUTE_URL },
    { id = "collector", label = L["The AzerothGPS Collector app"], short = "azerothgps.com/collector",
      url = O.COLLECTOR_URL },
  }
end
-- A link shown selected in the copy window (the game can't open links, and an addon can't copy: Import.lua's
-- I.ShowCopyLine, Ctrl+C there).
function O.CopyLink(url)
  local I = ns.Import
  if I and I.ShowCopyLine then return I.ShowCopyLine(url, L["Copy Link"]) end
end
-- Options > General's language list (`/agps language`'s codes, ns.LOCALES; names every client's font can draw)
O.LANGUAGES = { { "enUS", "English" }, { "deDE", "Deutsch" }, { "esES", "Espa\195\177ol (Espa\195\177a)" },
  { "esMX", "Espa\195\177ol (Latinoam\195\169rica)" }, { "frFR", "Fran\195\167ais" }, { "itIT", "Italiano" },
  { "koKR", "Korean (koKR)" }, { "ptBR", "Portugu\195\170s (Brasil)" }, { "ruRU", "Russian (ruRU)" },
  { "zhCN", "Chinese, Simplified (zhCN)" }, { "zhTW", "Chinese, Traditional (zhTW)" } }
-- Options > Help's "What's new": the release it's for, and its biggest changes in short. Part of every release's
-- prep, like the toc's version (Kooki3z 2026-11-20: "part of release prep like how we update the version number in
-- the addon in game should be the What's New section in help"): test_options checks it's never older than the toc,
-- release.yml that it's the tag's.
-- An entry is a line, or { text = line, set = action } with a button that changes a setting at once (1.4.3, Kooki3z:
-- "make a whatsnew item for the new arrow with option to turn it on right then"; O.NewsAction): action = { key, value
-- (what the button sets), back (what its second click puts back), useLabel, backLabel (the button's text either way),
-- onText (said beside it while set), ready (optional: false while set but not working yet, e.g. new art before a
-- relog), waitText (said then, and in the button's tooltip) }.
-- (the What's New popup, WhatsNew.lua, has its own settings and art: it reads no entry here)
O.WHATS_NEW_VERSION = "1.4.17"
O.WHATS_NEW = {
  -- (1.4.17: quests to pick up first; text only, the popup is still 1.4.16's Quick Search key)
  L["- Quest Route can also take you to quests you can pick up now: Include quests to pick up (needs Questie)."],
  L["- Walking routes steer around packs of enemies and no longer bend for a single enemy at your level."],
  L["- Routes keep away from more of the other faction's guards, found by data volunteers."],
  L["- While a route is worked out again, the arrow keeps pointing and the route line stays bright."],
}
-- An entry's text (a line, or a table's `text`).
function O.NewsText(e) return type(e) == "table" and e.text or e end
-- An action's state: whether its setting has its value now, the button's text, the line beside it and the tooltip.
function O.NewsAction(a)
  local st = ns.settings.gps
  local on = st[a.key] == a.value
  local waiting = on and a.ready ~= nil and not a.ready()
  local status = on and (waiting and (a.onText .. " " .. a.waitText) or a.onText) or ""
  return on, on and a.backLabel or a.useLabel, status, waiting and a.waitText or nil
end
-- Its button clicked: the value set, or (already set) put back.
function O.NewsClick(a)
  local st = ns.settings.gps
  st[a.key] = st[a.key] == a.value and a.back or a.value
end
-- A page's old id, still asked for by other code and addons (API.ShowOptions): the page it's on now.
O.PAGE_ALIASES = { ["Help improve"] = "Help", Shopping = "Routing" }
O.CREDIT_TEXT = L["Thanks to |cffffd100jigrobbulus|r, creator of OpenMap, for making it open source, so its stitched world map could be built into AzerothGPS as the OpenMap map style. Click the address to select it, then Ctrl+C to copy it:"]
O.SHARE_INFO = {
  L["|cffffd100What is kept|r"],
  L["Roads and walls you drew or erased in earlier versions (they still guide your routes), your pins, and the way you went when you reached a stop clearly faster than estimated. Positions, and your pins' names and icons: no character or realm names. Copy Map Data... includes what you tick there."],
  " ",
  L["|cffffd100Where it is kept|r"],
  L["On your PC, in this addon's saved variables (WTF\\Account\\<account>\\SavedVariables\\AzerothGPS.lua). Addons can't send anything from the game."],
  " ",
  L["|cffffd100How to report a map problem or share your map data|r"],
  L["1. Type |cffffd100/reload|r (it saves all your edits, so every one is copied), then click |cffffd100Copy Map Data...|r and press |cffffd100Ctrl+C|r."],
  L["2. Paste it in either place (click an address below, Ctrl+C, and open it in your browser):"],
  L["    |cffffd100Report form|r: the first address is the report form on azerothgps.com."],
  L["    |cffffd100Discord|r: the second is the AzerothGPS Discord."],
  L["3. Name the zone and say what's wrong with the map there."],
  " ",
  L["Map problems that check out are fixed in a later version, for everyone. Your pins stay yours, to share with"],
  L["other players as you like: they're never put into AzerothGPS's own data."],
}

local shareInfo
-- Your drawn roads as text, selected, to copy (Ctrl+C) and send.
local roadsCopy
-- (the text again, with the kinds picked: a checkbox in the window changed)
local function FillRoadsText()
  local f = roadsCopy
  local text, n = ns.Feedback.RoadsText()
  local counts = ns.Feedback.KindCounts()
  for _, cb in ipairs(f.kinds) do
    cb:SetChecked(ns.Feedback.Included(cb.kind))
    cb.text:SetText(string.format("%s (%d)", cb.label, counts[cb.kind] or 0))
  end
  f.text = text
  if n == 0 then
    f.hint:SetText(L["Nothing picked to copy: tick what to include above."])
  else
    f.hint:SetText(string.format(n == 1 and L["%d line of map data. Press |cffffd100Ctrl+C|r to copy (it's all selected), then paste it in the report form on azerothgps.com or on the AzerothGPS Discord (see How to share). Missing an edit? Type |cffffd100/reload|r and copy again."]
      or L["%d lines of map data. Press |cffffd100Ctrl+C|r to copy (it's all selected), then paste it in the report form on azerothgps.com or on the AzerothGPS Discord (see How to share). Missing an edit? Type |cffffd100/reload|r and copy again."], n))
  end
  f.edit:SetText(text)
  f.edit:SetFocus()
  f.edit:HighlightText()
end
local function ShowRoadsText()
  local total = 0
  for _, c in pairs(ns.Feedback.KindCounts()) do total = total + c end
  if total == 0 then
    ns.Print(L["no map data to share yet: roads or walls you drew or erased, faster trips, pins"])
    return
  end
  if not roadsCopy then
    local f = ns.Window("AzerothGPSRoadsCopy", 460, 360, L["Your Map Data"], "FULLSCREEN_DIALOG")
    local top = f.top
    local hint = f:CreateFontString(nil, "ARTWORK", "GameFontHighlightSmall")
    hint:SetPoint("TOPLEFT", 14, top - 8)
    hint:SetPoint("RIGHT", -14, 0)
    hint:SetJustifyH("LEFT")
    f.hint = hint
    -- what goes in the text (Feedback.KINDS: all ticked unless the player unticked one; saved)
    f.kinds = {}
    for i, k in ipairs(ns.Feedback.KINDS) do
      local cb = CreateFrame("CheckButton", nil, f, "UICheckButtonTemplate")
      cb:SetSize(22, 22)
      cb:SetPoint("TOPLEFT", 10 + (i - 1) * 110, top - 36)
      cb.text = cb:CreateFontString(nil, "ARTWORK", "GameFontHighlightSmall")
      cb.text:SetPoint("LEFT", cb, "RIGHT", 1, 0)
      cb.kind, cb.label = k.kind, k.label
      cb:SetScript("OnClick", function(self)
        ns.settings.gps[k.key] = self:GetChecked() and true or false
        FillRoadsText()
        O.Refresh()
      end)
      cb:SetScript("OnEnter", function(self)
        GameTooltip:SetOwner(self, "ANCHOR_RIGHT")
        GameTooltip:SetText(k.label, 1, 1, 1)
        GameTooltip:AddLine(k.tip, nil, nil, nil, true)
        GameTooltip:AddLine(L["Unticked: left out of the copy."], 0.7, 0.7, 0.7, true)
        GameTooltip:Show()
      end)
      cb:SetScript("OnLeave", GameTooltip_Hide)
      f.kinds[#f.kinds + 1] = cb
    end
    local scroll = CreateFrame("ScrollFrame", "AzerothGPSRoadsCopyScroll", f, "UIPanelScrollFrameTemplate")
    scroll:SetPoint("TOPLEFT", 14, top - 64)
    scroll:SetPoint("BOTTOMRIGHT", -34, 14)
    local bg = f:CreateTexture(nil, "BACKGROUND", nil, 1)
    bg:SetPoint("TOPLEFT", scroll, -4, 4)
    bg:SetPoint("BOTTOMRIGHT", scroll, 4, -4)
    bg:SetColorTexture(0, 0, 0, 1)
    local edit = CreateFrame("EditBox", nil, scroll)
    edit:SetMultiLine(true)
    edit:SetAutoFocus(false)
    edit:SetFontObject(ChatFontNormal)
    edit:SetWidth(400)
    edit:SetScript("OnEscapePressed", function() f:Hide() end)
    -- (read only: typing puts the text back; a click selects it all again)
    edit:SetScript("OnTextChanged", function(self, user)
      if user then
        self:SetText(f.text or "")
        self:HighlightText()
      end
    end)
    edit:SetScript("OnMouseUp", function(self) self:HighlightText() end)
    scroll:SetScrollChild(edit)
    scroll:SetScript("OnMouseDown", function() edit:SetFocus() end)
    f.edit = edit
    roadsCopy = f
  end
  if shareInfo then shareInfo:Hide() end -- (one window at a time: it was on top of this one)
  roadsCopy:Show()
  roadsCopy:Raise()
  FillRoadsText()
end
O.ShowRoadsText = ShowRoadsText

local function ShowShareInfo()
  if not shareInfo then
    local f = ns.Window("AzerothGPSShareInfo", 380, 260, L["Sharing Your Map Data"], "FULLSCREEN_DIALOG")
    local text = f:CreateFontString(nil, "ARTWORK", "GameFontHighlightSmall")
    text:SetPoint("TOPLEFT", 16, f.top - 12)
    text:SetPoint("RIGHT", -16, 0)
    text:SetJustifyH("LEFT")
    text:SetSpacing(2)
    f.text = text
    -- the addresses, to copy (the game can't open links): selected when clicked, not editable
    local function Address(value, below, gap)
      local url = CreateFrame("EditBox", nil, f, "InputBoxTemplate")
      url:SetHeight(20)
      url:SetPoint("TOPLEFT", below, "BOTTOMLEFT", gap, -8)
      url:SetPoint("RIGHT", -16, 0)
      url:SetAutoFocus(false)
      url:SetScript("OnEditFocusGained", function(self) self:HighlightText() end)
      url:SetScript("OnMouseUp", function(self) self:HighlightText() end)
      url:SetScript("OnTextChanged", function(self, user)
        if user then
          self:SetText(value)
          self:HighlightText()
        end
      end)
      url:SetScript("OnEscapePressed", function() f:Hide() end)
      return url
    end
    f.url = Address(O.SHARE_URL, text, 6)
    f.discord = Address(O.DISCORD_URL, f.url, 0)
    local copy = ns.UI.NewButton(f)
    copy:SetSize(150, 22)
    copy:SetPoint("TOPLEFT", f.discord, "BOTTOMLEFT", -6, -8)
    copy:SetText(L["Copy Map Data..."])
    copy:SetWidth(math.max(150, (copy:GetTextWidth() or 0) + 24))
    copy:SetScript("OnClick", function() O.ShowRoadsText() end)
    shareInfo = f
  end
  shareInfo.text:SetText(table.concat(O.SHARE_INFO, "\n"))
  shareInfo.url:SetText(O.SHARE_URL)
  shareInfo.url:SetCursorPosition(0)
  shareInfo.discord:SetText(O.DISCORD_URL)
  shareInfo.discord:SetCursorPosition(0)
  shareInfo:SetHeight(shareInfo.text:GetStringHeight() + 64 + 92)
  shareInfo:Show()
end
O.ShowShareInfo = ShowShareInfo

-- Stops routed ahead (the Performance page): the trip worked out again with it.
function O.SetStopsAhead(v)
  GPS().stopsAhead = v
  ns.Nav.Invalidate(true)
  if ns.GPS and ns.GPS.Redraw then ns.GPS.Redraw() end
end

-- Options > Performance. The Smooth preset sets these as the low-end settings did; Balanced and Fast put them back.
O.PERF_KEYS = { "hz", "rerouteSeconds", "stopsAhead", "gentleBackground", "arrowHz" }
O.LOW_END = { hz = 10, rerouteSeconds = 6, stopsAhead = 1, gentleBackground = true, arrowHz = 20 }
local function SetPerf(values)
  local before = GPS().stopsAhead
  for _, k in ipairs(O.PERF_KEYS) do GPS()[k] = values[k] end
  if GPS().stopsAhead ~= before then O.SetStopsAhead(GPS().stopsAhead) end
end

-- Options > Performance's knobs (1.4.12, Kooki3z: "more tweakable knobs ... so players on weaker PCs can choose
-- smoothness over speed"). Each knob is a constant of the code (a frame's work budget, a refresh rate, a look-ahead)
-- with a slider. Its setting (`key`, in ns.DEFAULTS.gps) is false to follow the preset, or the player's own number.
-- The presets: Balanced is the code's own value (read at load: `base`, so a change to the constant elsewhere is
-- Balanced's at once), Smooth `smooth` (never over the base) and Fast `fast` (never under it). Lower is smoother
-- (a knob with `inverse`, seconds between looks: higher, Smooth never under the base). A knob's constant is only written once its value differs from the base (O.ApplyKnobs): with Balanced
-- nothing is touched, exactly as before the knobs.
-- To wire in another constant: O.AddKnob{ key = "perfSomething", label = L["..."], tip = L["..."], min, max, step,
-- fmt = O.KNOB_MS (or O.KNOB_HZ, O.KNOB_N), smooth = v, fast = v, section = "work" / "redraw" / "routes",
-- targets = { { ns.Module, "CONSTANT" }, ... } } (the first is the knob's value, the others are scaled with it: their
-- own value times v / base, kept within the target's own `lo` and `hi` if it has them), its key in ns.DEFAULTS.gps (false), Options' NEW_TAGS and test_options' NEW and HOME, and
-- its label and tip in every locale. Added before the options window is first built, it gets its slider there.
O.KNOBS = {}
O.KNOB_BY_KEY = {}
O.KNOB_SECTIONS = { "work", "redraw", "routes" }
O.PRESETS = { "smooth", "balanced", "fast" }
O.PRESET_NAMES = { smooth = L["Smooth"], balanced = L["Balanced"], fast = L["Fast"], custom = L["Custom"] }
function O.KNOB_MS(v) return Format(L["%g ms"], v) end
function O.KNOB_HZ(v) return Format(L["%g a second"], v) end
function O.KNOB_N(v) return tostring(v) end
function O.KNOB_S(v) return Format(L["%d s"], v) end
local knobApplied = {} -- key -> true while its constants hold another value than the base
function O.AddKnob(k)
  -- (a knob is a number's, or an on/off's: `bool`, its targets true or false, a checkbox; the player's own then "on" or
  -- "off", false still following the preset)
  local live, want = {}, k.bool and "boolean" or "number"
  for _, t in ipairs(k.targets or {}) do
    if type(t[1]) == "table" and type(t[1][t[2]]) == want then
      live[#live + 1] = { tbl = t[1], field = t[2], orig = t[1][t[2]], lo = t.lo, hi = t.hi }
    end
  end
  if #live == 0 then return nil end -- (its module or constant isn't there: no knob)
  k.live, k.base = live, live[1].orig
  if O.KNOB_BY_KEY[k.key] then -- (added again: the new one in its place)
    for i, old in ipairs(O.KNOBS) do
      if old.key == k.key then table.remove(O.KNOBS, i) break end
    end
  end
  O.KNOBS[#O.KNOBS + 1] = k
  O.KNOB_BY_KEY[k.key] = k
  return k
end
local function Clamp(k, v)
  if k.bool then return v end
  return math.max(k.min, math.min(k.max, v))
end
-- The knob's value under preset `p` ("smooth", "balanced", "fast"; another: Balanced).
function O.KnobPresetValue(k, p)
  if k.bool then
    if p == "smooth" and k.smooth ~= nil then return k.smooth end
    if p == "fast" and k.fast ~= nil then return k.fast end
    return k.base
  end
  local lo, hi = math.min, math.max
  if k.inverse then lo, hi = math.max, math.min end -- (a knob where higher is smoother: seconds between looks)
  if p == "smooth" then return lo(k.smooth or k.base, k.base) end
  if p == "fast" then return hi(k.fast or k.base, k.base) end
  return k.base
end
-- The knob's value now: the player's own, else the preset's.
function O.KnobValue(k)
  if type(k) == "string" then k = O.KNOB_BY_KEY[k] end
  if not k then return nil end
  local v = GPS()[k.key]
  if k.bool then
    if v == "on" or v == "off" then return v == "on" end
  elseif type(v) == "number" then return Clamp(k, v) end
  return O.KnobPresetValue(k, GPS().perfPreset)
end
-- Every knob's value onto its constants (at login, on a profile change, after any change in the options).
function O.ApplyKnobs()
  if not (ns.settings and ns.settings.gps) then return end
  for _, k in ipairs(O.KNOBS) do
    local v = O.KnobValue(k)
    if v ~= k.base or knobApplied[k.key] then
      for i, t in ipairs(k.live) do
        if v == k.base then t.tbl[t.field] = t.orig
        elseif i == 1 or k.bool then t.tbl[t.field] = v
        else t.tbl[t.field] = math.max(t.lo or -math.huge, math.min(t.hi or math.huge, t.orig * v / k.base)) end
      end
      knobApplied[k.key] = v ~= k.base or nil
    end
  end
end
function O.SetKnob(key, v)
  local k = O.KNOB_BY_KEY[key]
  if not k then return end
  -- (nil, or false for a number's: following the preset again)
  if k.bool then
    if v == nil then GPS()[key] = false else GPS()[key] = v and "on" or "off" end
  else
    GPS()[key] = type(v) == "number" and Clamp(k, v) or false
  end
  O.ApplyKnobs()
  if key == "perfLoopAhead" and ns.Nav and ns.Nav.Invalidate then ns.Nav.Invalidate(true) end
end
-- The preset's own values of the settings before the knobs (O.PERF_KEYS).
function O.PresetSettings(p)
  return p == "smooth" and O.LOW_END or ns.DEFAULTS.gps
end
-- The preset row's Smooth / Balanced / Fast: every knob following it, and the older settings as it has them. Smooth
-- also turns on pausing routing when you're not following it (as the low-end settings did, asked 2026-11-16,
-- Nav.WatchFollowing); left as it is by the others.
function O.UsePreset(p)
  if p ~= "smooth" and p ~= "fast" then p = "balanced" end
  local st = GPS()
  st.perfPreset = p
  for _, k in ipairs(O.KNOBS) do st[k.key] = false end
  SetPerf(O.PresetSettings(p))
  if p == "smooth" then st.autoPauseRouting = true end
  O.ApplyKnobs()
end
-- The preset in use: "smooth", "balanced", "fast", or "custom" once a knob or one of the older settings moved off it.
function O.PresetNow()
  local st = GPS()
  local p = st.perfPreset
  if p ~= "smooth" and p ~= "fast" then p = "balanced" end
  for _, k in ipairs(O.KNOBS) do
    if st[k.key] ~= false and st[k.key] ~= nil then return "custom" end
  end
  local want = O.PresetSettings(p)
  for _, key in ipairs(O.PERF_KEYS) do
    if st[key] ~= want[key] then return "custom" end
  end
  return p
end
-- (the names kept for other code and the tests: the low-end settings are the Smooth preset now)
function O.UseLowEnd() O.UsePreset("smooth") end
function O.PerfDefaults() O.UsePreset("balanced") end
function O.IsLowEnd()
  for _, k in ipairs(O.PERF_KEYS) do
    if GPS()[k] ~= O.LOW_END[k] then return false end
  end
  return true
end

-- The knobs (lower: smoother, the work takes longer; higher: quicker, more FPS drop). Smooth, Balanced (the code's
-- constant), Fast. Measured on the slow client's clock (test_perf_knobs.py): Smooth's worst frame under Fast's.
-- O.RegisterKnobs: run as the file loads; again only with every knob at Balanced (it reads the bases afresh).
function O.RegisterKnobs()
  local S, G, R, N = ns.Sched, ns.GPS, ns.Router, ns.Nav
  -- Background work per frame: every background job together (Scheduler.lua's S.TOTAL_MS, 6)
  O.AddKnob({ key = "perfBackgroundMs", section = "work", min = 2, max = 10, step = 1, fmt = O.KNOB_MS,
    smooth = 3, fast = 9, targets = { { S, "TOTAL_MS" } },
    label = L["Background work per frame"],
    tip = L["All of AzerothGPS's background work in one frame: routes, road loading and map outlines together. Lower: smoother, routes take longer. Higher: faster routes, more FPS drop."] })
  -- Route upkeep per frame: the searches keeping a route up (GPSFrame's G.KEEP_MS 1, its share of a 16 ms frame with it)
  O.AddKnob({ key = "perfRouteMs", section = "work", min = 0.25, max = 3, step = 0.25, fmt = O.KNOB_MS,
    smooth = 0.5, fast = 2, targets = { { G, "KEEP_MS" }, { G, "KEEP_SHARE" } },
    label = L["Route upkeep per frame"],
    tip = L["Searches that keep your route up to date as you go: walks around obstacles and the stretches between stops. Lower: smoother, routes take longer. Higher: faster routes, more FPS drop."] })
  -- New routes and loading per frame: the bigger slice (G.WARM_MS 5, its share of the frame with it), and once in, the
  -- whole frame the bigger slices fill up to (G.FRAME_CAP_MS 12, #1438): Smooth 8 ms, Fast 14 (a little more), never past those
  O.AddKnob({ key = "perfLoadMs", section = "work", min = 1, max = 10, step = 1, fmt = O.KNOB_MS,
    smooth = 2, fast = 8, targets = { { G, "WARM_MS" }, { G, "WARM_SHARE" }, { G, "FRAME_CAP_MS", lo = 8, hi = 14 } },
    label = L["New routes and road loading per frame"],
    tip = L["The bigger slice used while a new route or a reroute is worked out, and while the road data loads after a /reload. Lower: smoother, routes take longer. Higher: faster routes, more FPS drop."] })
  -- Links off the roads at once: Router's R.NODE_LINK_MS (12), worked out in the frame of a route calculation
  O.AddKnob({ key = "perfLinkMs", section = "work", min = 2, max = 20, step = 2, fmt = O.KNOB_MS,
    smooth = 4, fast = 16, targets = { { R, "NODE_LINK_MS" } },
    label = L["Shortcuts off the roads at once"],
    tip = L["Time a route calculation spends at once on straight walks between roads; the rest is done in the background. Lower: smoother, routes take longer. Higher: faster routes, more FPS drop."] })
  -- Water checks per frame: Nav's N.SWIM_FRAME_MS (2), a new route's first look at where it swims
  O.AddKnob({ key = "perfWaterMs", section = "work", min = 0.5, max = 4, step = 0.5, fmt = O.KNOB_MS,
    smooth = 1, fast = 3, targets = { { N, "SWIM_FRAME_MS" } },
    label = L["Water checks per frame"],
    tip = L["Time a new route's first drawing spends finding where it swims; the rest is done in the background. Lower: smoother, routes take longer. Higher: faster routes, more FPS drop."] })
  -- Map outlines per frame: the center map's, the quest areas' and the walls' tracing (2 ms each)
  O.AddKnob({ key = "perfOutlineMs", section = "work", min = 0.5, max = 4, step = 0.5, fmt = O.KNOB_MS,
    smooth = 1, fast = 3,
    -- (and the stutter lane's: a new route's slopes and profile look-ups in a redraw, G.ROUTE_LOOK_MS, PR #1401; the
    -- tiles' slices, G.QUAD_SLICE_MS, its next: scaled with it once they're in)
    targets = { { ns.CenterMap, "SLICE_MS" }, { ns.Layers, "AREA_BUDGET_MS" }, { G, "EDGE_MS" }, { G, "ROUTE_LOOK_MS" },
      { G, "QUAD_SLICE_MS" } },
    label = L["Map outlines per frame"],
    tip = L["Tracing quest areas, walls and the center map's outlines, and looking up a new route's slopes and heights. Lower: smoother, outlines and slopes show up later. Higher: faster, more FPS drop."] })
  -- Map refreshes while walking: GPSFrame's G.GLIDE_HZ (5); the map slides every frame between them
  O.AddKnob({ key = "perfGlideHz", section = "redraw", min = 2, max = 10, step = 1, fmt = O.KNOB_HZ,
    smooth = 3, fast = 5, targets = { { G, "GLIDE_HZ" } },
    label = L["Full map redraws while walking"],
    tip = L["While you walk, the map slides along every frame and is fully redrawn this often. Lower: smoother, icons and lines catch up a little later. Higher: fresher map, more FPS drop."] })
  -- Minimap route updates: GPSFrame's G.MINIMAP_ROUTE_HZ (20)
  O.AddKnob({ key = "perfMinimapHz", section = "redraw", min = 5, max = 30, step = 5, fmt = O.KNOB_HZ,
    smooth = 10, fast = 20, targets = { { G, "MINIMAP_ROUTE_HZ" } },
    label = L["Minimap route updates"],
    tip = L["How often the route on the minimap is drawn again. Lower: smoother, the line follows you a little later. Higher: fresher line, more FPS drop."] })
  -- Floor checks standing still: Nav's N.TRACK_STILL_EVERY and CityGrid's CG.TRACK_STILL_EVERY (2 s; the stutter lane,
  -- PR #1387: the floor and height tracking's look while the player stands still, a city's level too). Seconds
  -- between looks: higher is smoother (`inverse`). CG's joins once its constant is in.
  O.AddKnob({ key = "perfStillSeconds", section = "routes", min = 1, max = 6, step = 1, fmt = O.KNOB_S, inverse = true,
    smooth = 4, fast = 1, targets = { { N, "TRACK_STILL_EVERY" }, { ns.CityGrid, "TRACK_STILL_EVERY" } },
    label = L["Floor checks while standing still, every"],
    tip = L["How often the floor you're on is looked up again while you stand still. Higher: smoother, a floor change is noticed later. Lower: noticed sooner, more FPS drop."] })
  -- Farming loop stops routed ahead: Nav's N.LOOP_AHEAD (4)
  O.AddKnob({ key = "perfLoopAhead", section = "routes", min = 2, max = 8, step = 1, fmt = O.KNOB_N,
    smooth = 2, fast = 6, targets = { { N, "LOOP_AHEAD" } },
    label = L["Farming loop stops routed ahead"],
    tip = L["How many of a farming loop's stops are worked out ahead as it goes round. Lower: smoother, the next stops are routed later. Higher: faster routes, more FPS drop."] })
  -- Load map data in the background (the load-hitch lane, PRs #1396, #1390, #1391): the walls (Passability's
  -- P.WALLS_LATER), the lava (P.LAVA_LATER) and a dungeon's usual way through (G.SUGGESTED_LATER) worked out in the
  -- background's slices, never in a frame. On by every preset (no FPS drop is worth a faster load, Kooki3z); off is
  -- the player's own, as before 1.4.12. Their pauses' counts (P.LAVA_PACE, R.VOID_BREATHE, ns.SAVED_COUNT_PACE) aren't
  -- knobs: the slice's own clock ends a slice (the work per frame above sets it); they only say how often it's looked at.
  O.AddKnob({ key = "perfLoadLater", section = "work", bool = true,
    targets = { { ns.Passability, "WALLS_LATER" }, { ns.Passability, "LAVA_LATER" }, { G, "SUGGESTED_LATER" },
      { ns.Layers, "NODES_LATER" }, { O, "PREBUILD" } },
    label = L["Load map data in the background"],
    tip = L["Walls, lava, a dungeon's usual way through, herb and ore spots and this window are worked out in small slices after login or on entering, never in one frame. On: smoother. Off: faster routes, more FPS drop."] })
end
-- The addon's share of the time, from its work (ms) over `secs` seconds of play.
function O.UsageText(ms, secs)
  if not ms or not secs or secs <= 0 then return L["AzerothGPS's work: measuring..."] end
  local perSec = math.max(0, ms / secs)
  return string.format(L["AzerothGPS's work: %.1f ms a second, %.1f%% of the time"], perSec, perSec / 10)
end

-- The options window, laid out like the game's Settings: categories on the left, one page
-- of settings at a time on the right. New settings go on the page they belong to (or a new
-- page: one more entry in the list).
local PAGE_W, LIST_W = 440, 150
O.LIST_W = LIST_W
-- Options > Quick buttons' search rows: each part's { x, width } in a row as wide as the page leaves (the page is
-- PAGE_W - 26 wide, the rows start 16 in); the name gets what's left between the icon and the dropdown.
do
  local w = PAGE_W - 26 - 16 - 6
  local remove = { w - 22, 22 }
  local edit = { remove[1] - 6 - 22, 22 }
  local where = { edit[1] - 8 - 150, 150 }
  local icon = { 2, 20 }
  local label = { icon[1] + icon[2] + 6, 0 }
  label[2] = where[1] - 8 - label[1]
  O.PAGE_W = PAGE_W
  O.SEARCH_ROW = { w = w, x = 16, icon = icon, label = label, where = where, edit = edit, remove = remove }
end
local SEARCH_H = 26 -- (the search box's row, over the pages)
local currentPage = 1

-- Options > Controller's diagram (asked 2026-11-16 with a picture of a controller's line drawing, each button's line
-- out to its name: "convert the Controller option page to look something like this but more AzerothGPS options themed.
-- Like transparent background with gold controller drawn lines"): the controller in gold lines on the page's own dark
-- (Pad.DIAGRAM's texture, drawn at the scale nearest the screen's pixels a unit and shown 1:1), each button's map
-- controls at the end of its line, as bound now; a button that does nothing on the map is left unlabeled. A long
-- label is cut short; its tooltip has the controls in full.
O.PAD_LABEL_MIN = 80 -- (UI units left for each side's labels, at least)
O.PAD_ICON_UNITS = 16 -- (the labels' button icons, about: drawn pixel for pixel, Pad.ICON_PX's nearest)
-- Pad button `key`'s icon on texture `tex`, pixel for pixel (asked 2026-11-16, "buttons needs better scaling where
-- used"): the drawn size nearest `units` UI units, shown at exactly its pixels. Its size in units, or 0 (none: hidden).
function O.PadIcon(tex, key, units, effScale)
  local P = ns.Pad
  local px = P.IconPx(units, effScale)
  local file = key and P.IconFile(key, px)
  if not file then
    tex:Hide()
    return 0
  end
  tex:SetTexture(file)
  tex:SetTexCoord(0, 1, 0, 1)
  if tex.SetSnapToPixelGrid then tex:SetSnapToPixelGrid(true) end
  local size = px / ns.PixelsPerUnit(effScale)
  tex:SetSize(size, size)
  tex:Show()
  return size
end
-- The controller drawn with each button's controls on its line (Options > Controller's page, and the map's overlay,
-- Pad.ShowControls): a frame `w` x `h` on `parent`, its labels clickable (a button's window) when `clickable`; laid out
-- by O.LayoutPadDiagram.
function O.MakePadDiagram(parent, w, h, clickable)
  local D = ns.Pad.DIAGRAM
  local diag = CreateFrame("Frame", nil, parent)
  diag:SetSize(w, h)
  diag.tex = diag:CreateTexture(nil, "ARTWORK")
  diag.labels = {}
  for _, side in ipairs({ "left", "right" }) do
    for i, key in ipairs(D[side]) do
      local b = CreateFrame("Button", nil, diag)
      b:SetHeight(18)
      b.text = b:CreateFontString(nil, "ARTWORK", "GameFontHighlightSmall")
      b.text:SetHeight(18)
      b.text:SetJustifyH(side == "left" and "RIGHT" or "LEFT")
      b.text:SetWordWrap(false)
      b.icon = b:CreateTexture(nil, "ARTWORK") -- (the button's icon, pixel for pixel: O.LayoutPadDiagram)
      b.key, b.side, b.row = key, side, i
      if clickable then
        -- (clicked: the button's own window, O.PadButton)
        b:SetScript("OnClick", function(self) O.PadButton(self.key) end)
        b:SetScript("OnEnter", function(self)
          GameTooltip:SetOwner(self, "ANCHOR_RIGHT")
          GameTooltip:SetText(ns.Pad.KeyLabel(self.key), 1, 0.82, 0)
          for _, line in ipairs(self.tip or {}) do GameTooltip:AddLine(line, 1, 1, 1, true) end
          ns.TipAction(GameTooltip, L["Click to change its action."])
          GameTooltip:Show()
        end)
        b:SetScript("OnLeave", GameTooltip_Hide)
      else
        b:EnableMouse(false)
      end
      diag.labels[#diag.labels + 1] = b
    end
  end
  return diag
end
function O.LayoutPadDiagram(diag)
  local P = ns.Pad
  local D = P and P.DIAGRAM
  if not D then return end
  local eff = diag.GetEffectiveScale and diag:GetEffectiveScale() or 1
  local ppu = ns.PixelsPerUnit(eff)
  local W, H = diag:GetWidth(), diag:GetHeight()
  local room = W - 2 * O.PAD_LABEL_MIN
  local best, bd
  for _, sc in ipairs(D.scales) do
    local k = sc / ppu
    if D.h * k <= H and D.w * k <= room then
      local d = math.abs(sc - ppu)
      if not bd or d < bd then best, bd = sc, d end
    end
  end
  local k
  if best then
    k = best / ppu
  else -- (a screen with fewer pixels a unit than the smallest drawn: that one, shrunk to fit)
    best = D.scales[1]
    k = math.min(H / D.h, room / D.w)
  end
  local tw, th = D.w * k, D.h * k
  local file = P.ICON_DIR .. "Diagram_" .. math.floor(best * 10 + 0.5) .. ".tga"
  local t = diag.tex
  if diag.file ~= file then
    t:SetTexture(file)
    t:SetTexCoord(0, 1, 0, 1)
    if t.SetSnapToPixelGrid then t:SetSnapToPixelGrid(true) end
    diag.file = file
  end
  t:SetSize(tw, th)
  t:ClearAllPoints()
  t:SetPoint("TOP", diag, "TOP", 0, -math.floor((H - th) / 2))
  local known = true
  if t.GetTextureFileID then -- (a file added since login: nothing till a /reload, the labels still listed)
    local ok, id = pcall(t.GetTextureFileID, t)
    known = not ok or id ~= nil
  end
  t:SetShown(known)
  diag.scale, diag.k = best, k
  local lw = math.max(20, (W - tw) / 2 - 6)
  for _, b in ipairs(diag.labels) do
    local y = -(D.row0 + (b.row - 1) * D.step) * k
    b:ClearAllPoints()
    b:SetWidth(lw)
    if b.side == "left" then
      b:SetPoint("RIGHT", t, "TOPLEFT", -3, y)
    else
      b:SetPoint("LEFT", t, "TOPRIGHT", 3, y)
    end
    local text, tip, ids = P.DiagramLabel(b.key, O.PAD_ICON_UNITS, eff)
    -- (a button with nothing on it: listed greyed, a click gives it a control)
    b.text:SetText(text or ("|cff808080" .. L["Not bound"] .. "|r"))
    b.tip, b.ids, b.empty = tip, ids, text == nil
    -- (the button's icon first, then its controls: on the left side the two right against the line)
    local iw = O.PadIcon(b.icon, b.key, O.PAD_ICON_UNITS, eff)
    local room = math.max(10, lw - iw - (iw > 0 and 3 or 0))
    local sw = b.text.GetUnboundedStringWidth and b.text:GetUnboundedStringWidth() or b.text:GetStringWidth()
    local tw = math.min(sw or room, room)
    b.text:ClearAllPoints()
    b.icon:ClearAllPoints()
    b.text:SetWidth(tw)
    if b.side == "left" then
      b.text:SetPoint("RIGHT", b, "RIGHT", 0, 0)
      b.icon:SetPoint("RIGHT", b.text, "LEFT", -3, 0)
    else
      b.icon:SetPoint("LEFT", b, "LEFT", 0, 0)
      b.text:SetPoint("LEFT", b, "LEFT", iw > 0 and iw + 3 or 0, 0)
    end
  end
end

-- A pad button's own window (asked 2026-11-16, with dropdowns: the button's own control first, then lines greyed
-- till toggled on, each needing a trigger or bumper and/or Hold, one more as each is filled, till all are used; the
-- window half again the old one's size, scrolling instead of growing): the control on the button pressed alone, then
-- a line a combination: its toggle, its modifier, its Hold and its control. A control is on one button: picking it
-- here moves it here. Hovering a control in a list says what it does.
O.BUTTON_W, O.BUTTON_H = 510, 300 -- (half again the 340 x 200 window it replaced)
O.BUTTON_LINE = 34
O.BUTTON_NOTE_H = 54 -- (the note's room over Apply and Done: four lines, a NOTICE: line and three)
O.BUTTON_MODS = { "PADLTRIGGER", "PADRTRIGGER", "PADLSHOULDER", "PADRSHOULDER" }
-- (each line's control list, under the button's own; inside the lines' scroll, not cut off at its edge: asked
-- 2026-11-16, "dropdowns cutoff")
O.BUTTON_ACTION_X, O.BUTTON_ACTION_W = 220, 232
-- (laid out as asked 2026-11-16 with a sketch: the first line always, "Pressed" and its control, Not bound at the top
-- of the list doing nothing; then a line a combination: the modifier's icons, "+", the button's own icon, a Hold box
-- (off at first, "Hold" in yellow) and its control; the left side greyed while the control is Not bound, and a new
-- line once one is picked)

function O.IsModifier(key)
  for _, m in ipairs(O.BUTTON_MODS) do if m == key then return true end end
  return false
end
local function ComboKey(mod, hold) return (mod or "") .. "|" .. (hold and "h" or "") end
local function SlotBind(mod, key) return mod and (mod .. "+" .. key) or key end

-- the combinations a button `key` can have besides itself pressed alone, in the order new lines take them: each
-- trigger and bumper (not itself), held alone, then each trigger and bumper held
function O.ButtonCombos(key)
  local out = {}
  -- (a trigger or bumper itself: no combinations, its first line only; asked 2026-11-16, "Shouldn't allow LT itself to
  -- + with a modifier. All modifiers only show the top row")
  if O.IsModifier(key) then return out end
  for _, m in ipairs(O.BUTTON_MODS) do
    if m ~= key then out[#out + 1] = { mod = m, hold = false } end
  end
  out[#out + 1] = { hold = true }
  for _, m in ipairs(O.BUTTON_MODS) do
    if m ~= key then out[#out + 1] = { mod = m, hold = true } end
  end
  return out
end
-- the controls on `key` now, by combination: { [ComboKey] = { ids... } }
function O.ButtonUses(key)
  local P = ns.Pad
  local by = {}
  for _, a in ipairs(P.ACTIONS) do
    local b = P.Key(a[1])
    if b then
      local parts = P.BindParts(b)
      if parts[#parts] == key then
        local c = ComboKey(#parts > 1 and parts[1] or nil, P.IsHold(a[1]))
        by[c] = by[c] or {}
        table.insert(by[c], a[1])
      end
    end
  end
  return by
end
-- a dropdown in the window (the options' look: Blizzard_Menu's; a controller's through padGet / padSet / options).
-- `list()`: { { value, text, tip = { lines }, off = true }, ... }
-- An option's `short` (optional): its text on the dropdown while closed (a narrow one: Options' search rows).
-- A dropdown of ours (a box with the one picked and an arrow; a click opens PadOptions' list under it, the mouse's and
-- the pad's alike): the button window's with the game's controller UI on, where the game's menu can't be used
-- (O.PadDropdown).
function O.OwnDropdown(parent, width, list, get, set)
  -- (our own, not the game's Menu: touched to show over the window, the game's menu got the addon blocked with the
  -- controller UI on, asked 2026-11-16. A box with the one picked and an arrow; a click opens PadOptions' list under
  -- it, the mouse's and the pad's alike)
  local dd = CreateFrame("Button", nil, parent)
  dd:SetSize(width, 24)
  local edge = dd:CreateTexture(nil, "BACKGROUND", nil, -1)
  edge:SetPoint("TOPLEFT", -1, 1)
  edge:SetPoint("BOTTOMRIGHT", 1, -1)
  edge:SetColorTexture(0.55, 0.45, 0.2, 0.9)
  local bg = dd:CreateTexture(nil, "BACKGROUND")
  bg:SetAllPoints()
  bg:SetColorTexture(0.06, 0.06, 0.06, 0.95)
  local hl = dd:CreateTexture(nil, "HIGHLIGHT")
  hl:SetAllPoints()
  hl:SetColorTexture(1, 0.82, 0, 0.08)
  dd.text = dd:CreateFontString(nil, "ARTWORK", "GameFontHighlightSmall")
  dd.text:SetPoint("LEFT", 8, 0)
  dd.text:SetPoint("RIGHT", -24, 0)
  dd.text:SetJustifyH("LEFT")
  dd.text:SetWordWrap(false)
  dd.arrow = dd:CreateTexture(nil, "ARTWORK")
  dd.arrow:SetSize(16, 16)
  dd.arrow:SetPoint("RIGHT", -5, 0)
  dd.arrow:SetTexture("Interface\\ChatFrame\\ChatFrameExpandArrow")
  dd.arrow:SetRotation(-math.pi / 2)
  dd.padGet, dd.padSet, dd.padList = get, set, list
  dd.options = list()
  dd:SetScript("OnClick", function(self)
    local PO = ns.Pad and ns.Pad.Opt
    if not PO then return end
    if PO.listOpen and PO.list and PO.list.drop == self then PO.CloseList() return end
    self.options = list()
    PO.OpenList(self)
  end)
  dd:SetScript("OnHide", function(self)
    local PO = ns.Pad and ns.Pad.Opt
    if PO and PO.listOpen and PO.list and PO.list.drop == self then PO.CloseList() end
  end)
  function dd.Update(self, on)
    self.options = list()
    self.agpsOn = on and true or false
    local t = ""
    for _, o in ipairs(self.options) do if o.value == get() then t = o.text or tostring(o.value) end end
    self.text:SetText(t)
    self.text:SetFontObject(on and "GameFontHighlightSmall" or "GameFontDisableSmall")
    self.arrow:SetDesaturated(not on)
    self:SetEnabled(on and true or false)
  end
  return dd
end
function O.PadDropdown(parent, width, list, get, set)
  local ok, dd = pcall(CreateFrame, "DropdownButton", nil, parent, O.DROPDOWN_TEMPLATE or "WowStyle1DropdownTemplate")
  if ok and dd and dd.SetupMenu then
    dd:SetWidth(width)
    if dd.SetSelectionText then
      pcall(dd.SetSelectionText, dd, function()
        for _, o in ipairs(list()) do
          if o.value == get() then return o.short or o.text end
        end
        return ""
      end)
    end
    ns.MenuOver(dd) -- (its menu over the popup it's in: item 173)
    dd:SetupMenu(function(_, root)
      if root.SetScrollMode then root:SetScrollMode(12 * 20) end
      ns.MenuOver(dd, root)
      for _, o in ipairs(list()) do
        local r = root:CreateRadio(o.text, function() return get() == o.value end, function() set(o.value) end)
        if o.off and r and r.SetEnabled then r:SetEnabled(false) end
        if o.tip and r and r.SetTooltip and GameTooltip_SetTitle and GameTooltip_AddNormalLine then
          r:SetTooltip(function(t)
            GameTooltip_SetTitle(t, o.text)
            for _, line in ipairs(o.tip) do GameTooltip_AddNormalLine(t, line) end
          end)
        end
      end
    end)
  else -- (no menus on this client: a button stepping to the next choice)
    dd = ns.UI.NewButton(parent)
    dd:SetSize(width, 22)
    dd:SetScript("OnClick", function()
      local l, at = list(), 0
      for i, o in ipairs(l) do if o.value == get() then at = i end end
      for step = 1, #l do
        local o = l[(at + step - 1) % #l + 1]
        if not o.off then set(o.value) return end
      end
    end)
  end
  dd.padGet, dd.padSet, dd.padList = get, set, list
  dd.options = list()
  -- (with the game's controller UI on, ours in its place: the game's menu shown or hidden there runs its controller
  -- code, which is blocked for a menu an addon's code filled, "blocked from an action only available to the Blizzard
  -- UI" each time, asked 2026-11-16)
  if dd.SetupMenu then
    dd.own = O.OwnDropdown(parent, width, list, get, set)
    dd.own:SetPoint("TOPLEFT", dd, "TOPLEFT", 0, 0)
    dd.own:Hide()
  end
  function dd.Update(self, on)
    if self.own then
      local ui = ns.GPS and ns.GPS.ControllerUI and ns.GPS.ControllerUI() or false
      self:SetShown(not ui)
      self.own:SetShown(ui)
      self.own:Update(on)
    end
    self.options = list()
    self.agpsOn = on and true or false
    if self.GenerateMenu then self:GenerateMenu() end
    if self.SetupMenu == nil and self.SetText then
      local t = ""
      for _, o in ipairs(self.options) do if o.value == get() then t = o.short or o.text end end
      self:SetText(t)
    end
    if self.SetEnabled then self:SetEnabled(on and true or false) end
  end
  return dd
end
-- the controls' list: Not bound first (nothing), then each control (what it does and its macro on hover). The stop
-- and Yes on a question are one, Select (asked 2026-11-16: "combine Set a stop and yes on a question into the same key
-- and its just Select"): picked, both go on the line.
function O.ActionChoices()
  local P = ns.Pad
  local out = { { value = "none", text = L["Not bound"], tip = { L["Does nothing."] } } }
  for _, a in ipairs(P.ACTIONS) do
    if a[1] ~= "yes" then
      local tip = { P.ABOUT and P.ABOUT[a[1]] or a[3] }
      if a[1] == "select" then tip[#tip + 1] = P.ABOUT and P.ABOUT.yes end
      local blocked = a[1] == "toggle" and P.ToggleBlocked and P.ToggleBlocked()
      if blocked then tip[#tip + 1] = P.TOGGLE_UI_NOTE end
      local m = P.MacroTip(a[1])
      if m then tip[#tip + 1] = m[1] end
      out[#out + 1] = { value = a[1], text = a[1] == "select" and L["Set Stop"] or a[3], tip = tip, off = blocked or nil }
    end
  end
  return out
end
-- a line's control as its list shows it (Yes alone on a line: Select's)
local function Shown(ids)
  local id = ids and ids[1]
  if id == "yes" then return "select" end
  return id or "none"
end

-- (changes wait for Apply, grayed till there's one; Done closes, leaving any not applied: asked 2026-11-16, "Have 2
-- buttons here, one is Apply one is Done. Apply is grey until change is made and that change is only applied when this
-- is clicked to prevent accidentally unassigning another key". f.draft: { [ComboKey] = { mod, hold, id } }, the
-- button's lines as they'd be; the line pressed alone always there, "none" for Not bound.)
local BASE = ComboKey(nil, false)
-- the draft as the button's controls are now
local function LiveDraft(key)
  local d = { [BASE] = { id = "none" } }
  for ck, ids in pairs(O.ButtonUses(key)) do
    local m, h = ck:match("^(.-)|(h?)$")
    d[ck] = { mod = m ~= "" and m or nil, hold = h == "h", id = Shown(ids) }
  end
  return d
end
local function DraftSig(d)
  local t = {}
  for ck, e in pairs(d) do t[#t + 1] = ck .. "=" .. e.id end
  table.sort(t)
  return table.concat(t, ",")
end
function O.PadButton(key)
  local P = ns.Pad
  if not (P and key) then return nil end
  local f = O.padButton
  if not f then
    -- (at DIALOG, Options' own strata, raised over it as it opens: the game's menus open at FULLSCREEN_DIALOG, over
    -- it then, with nothing of theirs touched; asked 2026-11-16, the menu behind the window, and the game's menu
    -- touched to be over it got the addon blocked with the controller UI on)
    f = ns.Window("AzerothGPSPadButton", O.BUTTON_W, O.BUTTON_H, "", "DIALOG")
    local top = f.top or -30
    -- the first line, always: the button's icon, "Pressed", its control
    f.icon = f:CreateTexture(nil, "ARTWORK")
    f.icon:SetPoint("TOPLEFT", 18, top - 14)
    f.baseLabel = f:CreateFontString(nil, "ARTWORK", "GameFontNormal")
    f.baseLabel:SetPoint("TOPLEFT", 46, top - 16)
    f.baseLabel:SetText(L["Pressed"])
    f.base = O.PadDropdown(f, O.BUTTON_ACTION_W, O.ActionChoices,
      function() return f.draft and f.draft[BASE] and f.draft[BASE].id or "none" end,
      function(v) O.ButtonPick(nil, false, v) end)
    f.base:SetPoint("TOPLEFT", 16 + O.BUTTON_ACTION_X, top - 10)
    -- the combinations' lines, scrolling when long
    local scroll = CreateFrame("ScrollFrame", nil, f, "UIPanelScrollFrameTemplate")
    scroll:SetPoint("TOPLEFT", 12, top - 44)
    scroll:SetPoint("BOTTOMRIGHT", -30, 44 + O.BUTTON_NOTE_H)
    local child = CreateFrame("Frame", nil, scroll)
    child:SetSize(O.BUTTON_W - 44, 10)
    scroll:SetScrollChild(child)
    f.scroll, f.child = scroll, child
    -- (what Apply will move, or a refusal, or why Show/Hide GPS can't be set: the whole width over Apply and Done, three
    -- lines; at their left, two, it was cut off: asked 2026-11-16, "this text is cut off")
    f.note = f:CreateFontString(nil, "ARTWORK", "GameFontHighlightSmall")
    f.note:SetPoint("BOTTOMLEFT", 18, 42)
    f.note:SetPoint("TOPRIGHT", f, "BOTTOMRIGHT", -18, 42 + O.BUTTON_NOTE_H)
    f.note:SetJustifyH("LEFT")
    f.note:SetJustifyV("BOTTOM")
    f.done = Button(f, L["Done"], 90, function() f:Hide() end)
    f.done:SetPoint("BOTTOMRIGHT", -14, 12)
    f.apply = Button(f, L["Apply"], 90, function() O.ButtonApply() end)
    f.apply:SetPoint("RIGHT", f.done, "LEFT", -8, 0)
    f.lines = {}
    O.padButton = f
  end
  f.key = key
  f.draft = LiveDraft(key)
  f:SetWindowTitle(P.KeyLabel(key))
  f.said = nil
  f:Show()
  if f.Raise then f:Raise() end
  O.PadButtonRefresh()
  return f
end
-- a combination's choices: no modifier (with Hold only), each trigger and bumper (not the button itself) as its icon;
-- one another line has, greyed
function O.ModChoices(ln)
  local f, P = O.padButton, ns.Pad
  local hold = ln.combo and ln.combo.hold
  local out = { { value = "", text = L["No modifier"], off = not hold or nil } }
  for _, m in ipairs(O.BUTTON_MODS) do
    if m ~= f.key then
      local c = ComboKey(m, hold)
      local used = f.used and f.used[c] and c ~= ComboKey(ln.combo and ln.combo.mod, hold)
      local icon = P.KeyIcon(m, 16, f.GetEffectiveScale and f:GetEffectiveScale() or 1)
      out[#out + 1] = { value = m, text = (icon and icon .. " " or "") .. P.KeyLabel(m), off = used or nil }
    end
  end
  return out
end
-- a line of the window (made the first time it's needed)
local function ButtonLine(f, i)
  local ln = f.lines[i]
  if ln then return ln end
  ln = CreateFrame("Frame", nil, f.child)
  ln:SetSize(O.BUTTON_W - 48, O.BUTTON_LINE)
  ln.mod = O.PadDropdown(ln, 100, function() return O.ModChoices(ln) end,
    function() return ln.combo and ln.combo.mod or "" end,
    function(v) O.ButtonCombo(ln, v ~= "" and v or nil, ln.combo and ln.combo.hold) end)
  ln.mod:SetPoint("LEFT", 0, 0)
  ln.plus = ln:CreateFontString(nil, "ARTWORK", "GameFontHighlight")
  ln.plus:SetPoint("LEFT", 106, 0)
  ln.plus:SetText("+")
  ln.icon = ln:CreateTexture(nil, "ARTWORK") -- (the button's own: O.PadIcon)
  ln.icon:SetPoint("LEFT", 118, 0)
  ln.hold = CreateFrame("CheckButton", nil, ln, "UICheckButtonTemplate")
  ln.hold:SetSize(24, 24)
  ln.hold:SetPoint("LEFT", 144, 0)
  ln.hold.label = ln.hold:CreateFontString(nil, "ARTWORK", "GameFontNormal")
  ln.hold.label:SetPoint("LEFT", ln.hold, "RIGHT", 1, 0)
  ln.hold.label:SetText(L["Hold"])
  ln.hold:SetScript("OnClick", function(self)
    O.ButtonCombo(ln, ln.combo and ln.combo.mod, self:GetChecked() and true or false)
  end)
  ln.hold:SetScript("OnEnter", function(self)
    GameTooltip:SetOwner(self, "ANCHOR_RIGHT")
    GameTooltip:SetText(L["Hold"], 1, 1, 1)
    GameTooltip:AddLine(L["Held for 2 seconds: the same button (or pair) can do another control when it's only pressed. A button with a held control does its other one as it's let go."], nil, nil, nil, true)
    GameTooltip:Show()
  end)
  ln.hold:SetScript("OnLeave", GameTooltip_Hide)
  ln.action = O.PadDropdown(ln, O.BUTTON_ACTION_W, O.ActionChoices,
    function() return ln.id or "none" end,
    function(v) if ln.combo then O.ButtonPick(ln.combo.mod, ln.combo.hold, v) end end)
  ln.action:SetPoint("LEFT", O.BUTTON_ACTION_X, 0)
  f.lines[i] = ln
  return ln
end
local function Say(r, why)
  local f = O.padButton
  if f then f.said = r ~= true and (why or "") or nil end
  return r == true
end
-- control `id` (or "none", Not bound) on the combination, in the draft: off any other line it was on here
function O.ButtonPick(mod, hold, id)
  local f, P = O.padButton, ns.Pad
  local ck = ComboKey(mod, hold)
  if id ~= "none" then
    if id == "toggle" and P.ToggleBlocked() then
      Say(false, P.TOGGLE_UI_NOTE)
      return O.PadButtonRefresh()
    end
    if hold and not P.CanHold(id) then
      Say(false, L["Done while held: it can't be a hold."])
      return O.PadButtonRefresh()
    end
    local a = P.Action(id)
    if mod and a and a.game then
      Say(false, L["This one takes a single button."])
      return O.PadButtonRefresh()
    end
    for k, e in pairs(f.draft) do
      if e.id == id and k ~= ck then
        if k == BASE then e.id = "none" else f.draft[k] = nil end
      end
    end
  end
  if ck == BASE then f.draft[BASE].id = id
  elseif id == "none" then f.draft[ck] = nil
  else f.draft[ck] = { mod = mod, hold = hold, id = id } end
  Say(true)
  O.PadButtonRefresh()
  return true
end
-- a line's modifier or Hold changed, in the draft
function O.ButtonCombo(ln, mod, hold)
  local f, P = O.padButton, ns.Pad
  hold = hold and true or false
  if not ln.id then O.PadButtonRefresh() return false end -- (Not bound: greyed, nothing to move)
  local fail
  if not mod and not hold then fail = L["Pick LT, RT, LB or RB, or Hold."]
  elseif ComboKey(mod, hold) ~= ComboKey(ln.combo.mod, ln.combo.hold) and f.used[ComboKey(mod, hold)] then
    fail = L["Another line has that one."]
  elseif hold and not P.CanHold(ln.id) then fail = L["Done while held: it can't be a hold."]
  elseif mod and P.Action(ln.id) and P.Action(ln.id).game then fail = L["This one takes a single button."] end
  if fail then
    Say(false, fail)
    O.PadButtonRefresh()
    return false
  end
  f.draft[ComboKey(ln.combo.mod, ln.combo.hold)] = nil
  f.draft[ComboKey(mod, hold)] = { mod = mod, hold = hold, id = ln.id }
  Say(true)
  O.PadButtonRefresh()
  return true
end
-- the draft's changes from the controls as they are: lines for the note ("Zoom out comes off LT."), and whether any
function O.ButtonChanges()
  local f, P = O.padButton, ns.Pad
  local lines = {}
  if DraftSig(f.draft) == DraftSig(LiveDraft(f.key)) then return lines, false end
  local wanted = {}
  for _, e in pairs(f.draft) do
    if e.id ~= "none" then
      wanted[e.id] = true
      local k = P.Key(e.id)
      local parts = k and P.BindParts(k)
      if parts and parts[#parts] ~= f.key then
        lines[#lines + 1] = string.format(L["%s comes off %s."], P.ShortName(e.id), P.BindLabel(k))
      end
    end
  end
  for _, ids in pairs(O.ButtonUses(f.key)) do
    for _, o in ipairs(ids) do
      if not wanted[o] and not (o == "yes" and wanted.select) then
        lines[#lines + 1] = string.format(L["%s will have no button."], P.ShortName(o))
      end
    end
  end
  return lines, true
end
-- Apply: the draft made so (the controls not wanted here off it first, then each one on its line; one moved here
-- comes off its other button), and the window again as things are now
function O.ButtonApply()
  local f, P = O.padButton, ns.Pad
  local key = f.key
  local want = {}
  for _, e in pairs(f.draft) do
    if e.id ~= "none" then
      want[e.id] = { SlotBind(e.mod, key), e.hold }
      if e.id == "select" then want.yes = want.select end
    end
  end
  local errs = {}
  local function name(id) return P.ShortName(id) end
  for _, ids in pairs(O.ButtonUses(key)) do
    for _, o in ipairs(ids) do
      local w = want[o]
      local k = P.Key(o)
      if not w or k ~= w[1] or P.IsHold(o) ~= w[2] then -- (off here first: a swap between two lines works)
        if o ~= "back" or not w then
          local r, why = P.Unbind(o)
          if r ~= true then errs[#errs + 1] = name(o) .. ": " .. (why or "") end
        end
      end
    end
  end
  for id, w in pairs(want) do
    if P.Key(id) ~= w[1] or P.IsHold(id) ~= w[2] then
      local r, why = P.Assign(id, w[1], w[2])
      if r ~= true then errs[#errs + 1] = name(id) .. ": " .. (why or "") end
    end
  end
  f.draft = LiveDraft(key)
  f.said = #errs > 0 and table.concat(errs, " ") or nil
  O.Refresh()
  O.PadButtonRefresh()
  return #errs == 0
end
-- the window as the draft has it: a line each combination in it, then one Not bound (on the next combination free,
-- its left side greyed) while any are left; Apply lit while it differs from the controls as they are
function O.PadButtonRefresh()
  local f, P = O.padButton, ns.Pad
  if not (f and f.key and f:IsShown()) then return end
  local eff = f.GetEffectiveScale and f:GetEffectiveScale() or 1
  O.PadIcon(f.icon, f.key, 20, eff)
  f.used = {}
  for c in pairs(f.draft) do f.used[c] = true end
  f.base:Update(true)
  local shown = {}
  for _, c in ipairs(O.ButtonCombos(f.key)) do
    local e = f.draft[ComboKey(c.mod, c.hold)]
    if e then shown[#shown + 1] = { combo = c, id = e.id } end
  end
  -- (a combination not among them, a game modifier's: as it is)
  for ck, e in pairs(f.draft) do
    local known = ck == BASE
    for _, c in ipairs(O.ButtonCombos(f.key)) do if ComboKey(c.mod, c.hold) == ck then known = true end end
    if not known then shown[#shown + 1] = { combo = { mod = e.mod, hold = e.hold }, id = e.id } end
  end
  for _, c in ipairs(O.ButtonCombos(f.key)) do
    if not f.used[ComboKey(c.mod, c.hold)] then
      shown[#shown + 1] = { combo = c, empty = true }
      break
    end
  end
  local y = -4
  for i, info in ipairs(shown) do
    local ln = ButtonLine(f, i)
    ln.combo, ln.id, ln.empty = info.combo, info.id, info.empty
    ln:ClearAllPoints()
    ln:SetPoint("TOPLEFT", 4, y)
    ln:Show()
    local on = not info.empty -- (the left side: greyed while Not bound)
    ln.mod:Update(on)
    O.PadIcon(ln.icon, f.key, 20, eff)
    ln.icon:SetAlpha(on and 1 or 0.4)
    ln.plus:SetFontObject(on and "GameFontHighlight" or "GameFontDisable")
    ln.hold:SetChecked(info.combo.hold and true or false)
    ln.hold:SetEnabled(on)
    ln.hold.agpsOn = on
    ln.hold.label:SetFontObject(on and "GameFontNormal" or "GameFontDisable")
    ln.action:Update(true)
    y = y - O.BUTTON_LINE
  end
  for i = #shown + 1, #f.lines do f.lines[i]:Hide() end
  f.shown = shown
  local h = -y + 8
  f.child:SetHeight(h)
  local room = f.scroll.GetHeight and f.scroll:GetHeight() or 0
  local bar = f.scroll.ScrollBar
  if bar then bar:SetShown(h > room + 1) end
  local moves, dirty = O.ButtonChanges()
  f.dirty = dirty
  f.apply:SetEnabled(dirty)
  f.apply.agpsOn = dirty
  if f.said then f.note:SetText(f.said:find("|c", 1, true) and f.said or ("|cffff6060" .. f.said .. "|r")) -- (colored itself)
  elseif #moves == 0 and P.ToggleBlocked() then -- (Show/Hide GPS here with the controller UI on: why it won't run)
    local has = false
    for _, e in pairs(f.draft) do if e.id == "toggle" then has = true end end
    f.note:SetText(has and P.TOGGLE_UI_NOTE or "")
  else f.note:SetText(table.concat(moves, " ")) end
end

-- The page list's order (the map menu redesign, Option A): the pages whose settings a map menu button has first, in
-- the menu's order (Search Places: General's Search; Map Layers and Herbs and Ore: Map icons; Quest Route, Use
-- Hearthstone and Import and Share: Routing; the map menu button's Map View: Map), then the rest. Only where each
-- shows in the list: the pages are made (and numbered, O.pages) in their own order, every setting where it was. The
-- list shows the page names only, no icons (Kooki3z, 2026-12-06).
O.PAGE_ORDER = { "General", "Layers", "Routing", "Map", "Minimap", "Window", "Opacity", "Directions", "Quick buttons",
  "Controller", "Performance", "Profiles", "Tools", "Help" }
-- The built-in pages' places in the list, top to bottom (their numbers, O.pages' index): O.PAGE_ORDER's, then any not
-- in it. A controller's up and down go this way too (PadOptions.lua).
function O.TabOrder()
  local out, seen = {}, {}
  for _, id in ipairs(O.PAGE_ORDER) do
    local pg = O.pages and O.pages[id]
    if pg and not seen[pg.index] then
      out[#out + 1] = pg.index
      seen[pg.index] = true
    end
  end
  for i = 1, O.builtInPages or 0 do
    if not seen[i] then
      out[#out + 1] = i
      seen[i] = true
    end
  end
  for i = (O.builtInPages or 0) + 1, #(O.tabs or {}) do
    if not seen[i] then out[#out + 1] = i end
  end
  return out
end

local function BuildWindow()
  if O.prebuild and coroutine.running() ~= O.prebuild.co then return O.FinishPrebuild() end -- (being built ahead: the rest now)
  O.settingControls, O.pages = {}, {}
  O.newTags = { items = {}, sections = {}, tabs = {} }
  trackKey = nil
  local ok, f = pcall(CreateFrame, "Frame", "AzerothGPSOptions", UIParent, "PortraitFrameTemplate")
  local framed = ok and f and f.NineSlice
  if framed then
    -- the game's metal window frame, the AzerothGPS logo top left (on its plate or in the round
    -- portrait: ns.ApplyLogoLook; dragging the plate moves the window)
    if f.SetTitle then f:SetTitle(L["AzerothGPS Options"])
    elseif f.TitleContainer and f.TitleContainer.TitleText then f.TitleContainer.TitleText:SetText(L["AzerothGPS Options"]) end
    ns.SetLogoPortrait(f, nil, function(starting)
      local fn = f:GetScript(starting and "OnDragStart" or "OnDragStop")
      if fn then fn(f) end
    end)
    -- close with a plain Hide: the template's own close goes through the game's panel
    -- manager, which can refuse during combat
    if f.CloseButton then f.CloseButton:SetScript("OnClick", function() f:Hide() end) end
  else
    f = CreateFrame("Frame", "AzerothGPSOptions", UIParent, "BackdropTemplate")
    f:SetBackdrop({ bgFile = "Interface\\Buttons\\WHITE8X8", edgeFile = "Interface\\Buttons\\WHITE8X8", edgeSize = 1 })
    f:SetBackdropColor(0.06, 0.06, 0.07, 0.95)
    f:SetBackdropBorderColor(0.3, 0.3, 0.3, 1)
    local title = f:CreateFontString(nil, "ARTWORK", "GameFontNormalLarge")
    title:SetPoint("TOP", 0, -8)
    title:SetText(L["AzerothGPS Options"])
    local close = CreateFrame("Button", nil, f, "UIPanelCloseButton")
    close:SetScript("OnClick", function() f:Hide() end) -- works in combat too
    close:SetPoint("TOPRIGHT", 2, 2)
    f.closeButton = close
  end
  f:SetSize(LIST_W + PAGE_W + 36, 560 + SEARCH_H)
  f:SetPoint("CENTER")
  f:SetFrameStrata("DIALOG")
  ns.RegisterPopup(f, "DIALOG") -- (over the map opened out of the minimap square)
  f.agpsBusy = true -- (open over it: the map stays out, ns.PopupOverShown)
  f:SetClampedToScreen(true)
  f:SetMovable(true)
  f:EnableMouse(true)
  f:RegisterForDrag("LeftButton")
  f:SetScript("OnDragStart", f.StartMoving)
  f:SetScript("OnDragStop", f.StopMovingOrSizing)
  tinsert(UISpecialFrames, "AzerothGPSOptions") -- Escape closes it

  -- category list (left) and page area (right)
  local list = CreateFrame("Frame", nil, f, "BackdropTemplate")
  list:SetPoint("TOPLEFT", 10, framed and -62 or -30) -- below the portrait
  list:SetPoint("BOTTOMLEFT", 10, 44)
  list:SetWidth(LIST_W)
  list:SetBackdrop({ bgFile = "Interface\\Buttons\\WHITE8X8" })
  list:SetBackdropColor(0, 0, 0, 0.35)
  -- (asked 2026-10-05: with companions' pages the list ran off the window) it scrolls, a scroll bar only when it's
  -- longer than the window; the tabs and section headers are in `listChild`
  local listScroll = CreateFrame("ScrollFrame", nil, list, "UIPanelScrollFrameTemplate")
  listScroll:SetPoint("TOPLEFT", 0, 0)
  listScroll:SetPoint("BOTTOMRIGHT", 0, 0)
  local listChild = CreateFrame("Frame", nil, listScroll)
  listChild:SetSize(LIST_W, 10)
  listScroll:SetScrollChild(listChild)
  if listScroll.ScrollBar then listScroll.ScrollBar:Hide() end
  O.listScroll, O.listChild = listScroll, listChild
  local area = CreateFrame("Frame", nil, f, "BackdropTemplate")
  area:SetPoint("TOPLEFT", LIST_W + 18, -30 - SEARCH_H)
  area:SetPoint("BOTTOMRIGHT", -10, 44)
  area:SetBackdrop({ bgFile = "Interface\\Buttons\\WHITE8X8" })
  area:SetBackdropColor(0, 0, 0, 0.2)

  -- The search (asked 2026-11-11: "a search function for settings like how the game's options work that would filter
  -- instantly as the player types"): a box over the pages; while there's text in it, one list shows every page's
  -- settings that match (O.Search below), and a page with none has its name dim in the list. A setting matches by its label, its tooltip, its choices, its section's or its page's name:
  -- every word typed, anywhere in those. Everything laid out by `place` is a row of a group (a setting from its
  -- `Key`, a section's header, a note); a page laid out by hand (`whole`) shows as it is or not at all.
  local search = { pages = {} }
  O.search = search
  local pinfo, group, section, lastRow
  local function AddText(g, ...)
    if not g then return end
    for i = 1, select("#", ...) do
      local s = select(i, ...)
      if type(s) == "string" then s = s:gsub("|T.-|t", "") end -- (a choice's icon: not searched)
      if type(s) == "string" and s ~= "" then g.text = g.text .. " " .. s:lower() end
    end
  end
  StartGroup = function(kind, ...)
    if not pinfo then return nil end
    group = { kind = kind, text = "", rows = {}, section = kind ~= "header" and section or nil }
    if kind == "header" then section = group end
    pinfo.groups[#pinfo.groups + 1] = group
    AddText(group, ...)
    return group
  end
  -- (something hung on the row placed last, not placed itself: shown and hidden with it)
  local function also(w, row)
    row = row or lastRow
    if not (row and w) then return end
    w.padRow, w.padY = row.w, row.y
    row.extras = row.extras or {}
    row.extras[#row.extras + 1] = w
  end
  -- "New" tags (O.NEW_TAGS): a control's after its label (`label`; hovering one of `frames` marks it seen), and its
  -- section's after the section's title. Each control made with a Key is offered its tag (Track: NewTagTrack).
  local function NewTag(id, label, frames, text)
    if not (O.NEW_TAGS[id] and label and label.GetParent) then return nil end
    local sec = group and (group.kind == "header" and group or group.section) or nil
    if sec and not sec.fs then sec = nil end
    local it = { id = id, label = label, page = pinfo and pinfo.index, section = sec, frames = frames or {} }
    it.badge = O.NewBadge(label:GetParent())
    it.badge:SetPoint("BOTTOMLEFT", label, "RIGHT", 2, -1)
    for _, fr in ipairs(it.frames) do
      if type(fr) == "table" and fr.HookScript then
        fr.agpsNewId = id -- (a controller's highlight: O.SeenFrame)
        fr:HookScript("OnEnter", function() O.MarkSeen(id) end)
      end
    end
    -- (Kooki3z, 2026-11-28: hovering the label's text and the tag itself counts too. A label is a font string, no
    -- mouse of its own, and a checkbox's box is only 24 wide: a frame over the text and one over the tag, motion
    -- only (clicks go through), shown only while the tag is: O.RefreshNewTags)
    -- (a font string only: over a button, the area would take the button's own hover and tooltip. `text`: a label
    -- of its own when the tag hangs on something else, the key's Set button)
    it.hovers = { O.NewHover(label:GetParent(), it.badge, id) }
    for _, r in ipairs({ label, text or false }) do
      if r and r.GetObjectType and r:GetObjectType() == "FontString" then
        it.hovers[#it.hovers + 1] = O.NewHover(r:GetParent(), r, id)
      end
    end
    O.newTags.items[#O.newTags.items + 1] = it
    if sec and not O.newTags.sections[sec] then
      local b = O.NewBadge(sec.fs:GetParent())
      b:SetPoint("BOTTOMLEFT", sec.fs, "RIGHT", 3, -1)
      O.newTags.sections[sec] = { label = sec.fs, badge = b }
    end
    return it
  end
  NewTagTrack = function(key, control)
    local frames = {}
    if control.GetObjectType then
      frames[1] = control
      if control.slider then frames[#frames + 1] = control.slider end
      if control.own then frames[#frames + 1] = control.own end
    else
      for _, b in ipairs(control) do frames[#frames + 1] = b end -- (a choice's radio buttons)
    end
    NewTag(key, control.label or control.title, frames)
  end

  local pages, tabs = {}, {}
  O.tabs = tabs -- (the page list: a controller's, PadOptions.lua)
  local function ShowPage(n)
    currentPage = n
    if search.none then search.none:Hide() end
    if search.results then search.results:Hide() end
    for i, pg in ipairs(pages) do
      pg:SetShown(i == n)
      if i == n and pg.ScrollBar then -- a scroll bar only when the page is longer than the window
        local child = pg:GetScrollChild()
        pg.ScrollBar:SetShown(child and child:GetHeight() > pg:GetHeight() + 1)
        if not pg.ScrollBar:IsShown() then pg:SetVerticalScroll(0) end
      end
    end
    for i, t in ipairs(tabs) do
      t.selected:SetShown(i == n)
      t.text:SetFontObject(i == n and (t.small and "GameFontHighlightSmall" or "GameFontHighlight")
        or (t.small and "GameFontNormalSmall" or "GameFontNormal"))
    end
    -- (the page's tab scrolled into view: ShowOptions opening a page further down)
    local t = tabs[n]
    if t and t.listY and listScroll.ScrollBar and listScroll.ScrollBar:IsShown() then
      local top, h = -t.listY, listScroll:GetHeight() or 0
      local cur = listScroll:GetVerticalScroll() or 0
      local range = math.max(0, (O.listFull or 0) - h)
      if top < cur then
        listScroll:SetVerticalScroll(math.max(0, top - 6))
      elseif top + 24 > cur + h then
        listScroll:SetVerticalScroll(math.min(range, top + 30 - h))
      end
    end
  end

  -- A page: its category button, and a layout that fills it top to bottom.
  local page, col
  -- (the page before gets its height, for scrolling)
  local function FinishPage()
    if page and col and not page.agpsOwnHeight then
      page.agpsFullH = math.max(10, -col.y + 16) -- (with every section open: O.ApplyFolds)
      page:SetHeight(page.agpsFullH)
    end
  end
  -- (`id`: a built-in page's English name, what O.ShowPage asks for in every language; `name` as shown)
  local function Page(name, heading, id)
    O.BuildBreathe(f)
    FinishPage()
    local sf = CreateFrame("ScrollFrame", nil, area, "UIPanelScrollFrameTemplate")
    sf:SetPoint("TOPLEFT", area, "TOPLEFT", 0, -2)
    sf:SetPoint("BOTTOMRIGHT", area, "BOTTOMRIGHT", -26, 4)
    sf:Hide()
    page = CreateFrame("Frame", nil, sf)
    page:SetSize(PAGE_W - 26, 10)
    sf:SetScrollChild(page)
    local n = #pages + 1
    pages[n] = sf
    trackPage, trackSection = id, nil
    if id then O.pages[id] = { index = n, scroll = sf, child = page } end -- (a built-in page, by its id)
    pinfo = { index = n, child = page, scroll = sf, groups = {}, rows = {}, top = -44, name = heading or name,
      text = (tostring(name) .. " " .. tostring(heading or "")):lower() }
    search.pages[n] = pinfo
    section, lastRow = nil, nil
    StartGroup("page")
    local t = CreateFrame("Button", nil, listChild)
    t:SetSize(LIST_W - 8, 24)
    t:SetPoint("TOPLEFT", 4, -6 - (n - 1) * 26)
    t.selected = t:CreateTexture(nil, "BACKGROUND")
    t.selected:SetAllPoints()
    t.selected:SetColorTexture(1, 0.82, 0, 0.18)
    local hl = t:CreateTexture(nil, "HIGHLIGHT")
    hl:SetAllPoints()
    hl:SetColorTexture(1, 1, 1, 0.08)
    t.text = t:CreateFontString(nil, "ARTWORK", "GameFontNormal")
    t.text:SetPoint("LEFT", 10, 0)
    t.text:SetText(name)
    t.id = id
    -- (a longer language's page name: a smaller font, then cut short at the list's edge)
    t.text:SetPoint("RIGHT", -4, 0)
    t.text:SetJustifyH("LEFT")
    t.text:SetWordWrap(false)
    t.small = (t.text:GetStringWidth() or 0) > LIST_W - 22
    if t.small then t.text:SetFontObject("GameFontNormalSmall") end
    t:SetScript("OnClick", function()
      if search.on and search.Pick then search.Pick(n) else ShowPage(n) end
    end)
    tabs[n] = t
    pinfo.tab = t
    local title = page:CreateFontString(nil, "ARTWORK", "GameFontHighlightLarge")
    title:SetPoint("TOPLEFT", 16, -12)
    title:SetText(heading or name)
    col = { x = 16, y = -44 }
  end
  local function place(w, h, indent)
    w:SetPoint("TOPLEFT", col.x + (indent or 0), col.y)
    w.padY, w.padH = col.y, h or 26
    if group then -- (the search: its row, and what it reads)
      if pinfo and page == pinfo.child then
        lastRow = { w = w, x = col.x + (indent or 0), y = col.y, h = h or 26, group = group }
        pinfo.rows[#pinfo.rows + 1] = lastRow
        group.rows[#group.rows + 1] = lastRow
      end
      for _, r in ipairs({ w, w.label or false, w.title or false, w.text or false }) do
        if type(r) == "table" and r.GetText then
          local ok, s = pcall(r.GetText, r)
          if ok then AddText(group, s) end
        end
      end
    end
    col.y = col.y - (h or 26)
  end
  -- (`folded`: the section starts collapsed. A built-in page's sections collapse and expand by the yellow +/- at their
  -- title, asked 2026-11-19; kept account-wide in ns.db.optFold by page id and the section's number: O.ApplyFolds)
  local function header(text, note, folded)
    if col.y < -44 then col.y = col.y - 10 end -- space above a new section
    local hg = StartGroup("header", text, note)
    trackSection = text -- (the section of the controls made next: O.settingControls' `section`)
    local fs = page:CreateFontString(nil, "ARTWORK", "GameFontNormal")
    fs:SetText(text)
    if hg then hg.fs = fs end -- (its "New" tag after it: O.RefreshNewTags)
    local p = pinfo
    local foldable = p and page == p.child and not p.whole and trackPage and true or false
    place(fs, 18)
    local line = page:CreateTexture(nil, "ARTWORK")
    line:SetColorTexture(1, 0.82, 0, 0.25)
    line:SetHeight(1)
    line:SetPoint("TOPLEFT", fs, "BOTTOMLEFT", 0, -2)
    line:SetWidth(PAGE_W - 40)
    if lastRow and lastRow.w == fs then
      lastRow.header = true
      also(line)
      if foldable then
        local row = lastRow
        p.folds = (p.folds or 0) + 1
        row.foldKey, row.foldDefault = trackPage .. ":" .. p.folds, folded and true or false
        local b = CreateFrame("Button", nil, page)
        b:SetSize(PAGE_W - 40, 18)
        b:SetPoint("TOPLEFT", fs, "TOPLEFT", 0, 2)
        b.sign = b:CreateFontString(nil, "ARTWORK", "GameFontNormalLarge")
        b.sign:SetPoint("RIGHT", -4, 0) -- (at the line's right end; no highlight on the row: asked 2026-11-19)
        b.sign:SetText("-")
        b:SetScript("OnClick", function() O.ToggleFold(p, row) end)
        ns.UI.SkinSign(b, b.sign) -- (the standard +/-, Buttons.lua: yellow, white under the mouse or the controller)
        row.foldButton = b

        also(b)
      end
    end
    if note then -- (wrapped to the page: a long one ran off it, seen 2026-10-03)
      local nt = page:CreateFontString(nil, "ARTWORK", "GameFontDisableSmall")
      nt:SetWidth(PAGE_W - 48)
      nt:SetJustifyH("LEFT")
      nt:SetText(note)
      place(nt, math.max(16, (nt:GetStringHeight() or 0) + 4), 4)
    end
    col.y = col.y - 2
  end
  -- (`shown`: a note only some players need, Kooki3z 2026-11-27 for the OpenMap addon's: in the gold of a warning, it
  -- stands out. No room is kept for it: while `shown` returns true, O.ApplyFolds shows it and moves what's under it
  -- down (each time the window opens, and when the controls see it change); hidden otherwise, the search too)
  local function note(text, shown)
    StartGroup("note", text)
    local nt = page:CreateFontString(nil, "ARTWORK", shown and "GameFontNormalSmall" or "GameFontDisableSmall")
    nt:SetWidth(PAGE_W - 48)
    nt:SetJustifyH("LEFT")
    nt:SetText(text)
    local h = nt:GetStringHeight() + 8
    place(nt, h, 4)
    if shown and lastRow and lastRow.w == nt then
      local p, row = pinfo, lastRow
      col.y = col.y + h
      row.when, row.whenH, p.whens = shown, h, true
      nt.agpsFoldHid = true -- (hidden until O.ApplyFolds shows it)
      nt:Hide()
      controls[#controls + 1] = function()
        local on, was = shown() and true or false, row.whenOn
        row.whenOn = on
        if was ~= nil and was ~= on and O.ApplyFolds and not search.on then O.ApplyFolds(p) end
      end
    elseif shown then -- (not a page the search knows: shown or hidden where it is)
      controls[#controls + 1] = function() nt:SetShown(shown() and true or false) end
    end
    return nt
  end
  -- (`enabled`: gray while it returns false; `indent`: under its parent)
  local function check(label, tip, get, set, enabled, indent)
    local cb = Checkbox(page, label, tip, get, set, enabled)
    AddText(group, tip)
    place(cb, 26, indent)
    return cb
  end
  -- Two pictures under an on/off option, what each choice looks like (asked 2026-11-19: "put pictures directly in the
  -- options to visualize what the change would do"): the first-run setup's own (Setup.lua's S.ShowImage, its drawing
  -- where the client hasn't the file yet), the one in use outlined gold; a click picks it. `off`, `on`: { art, caption }.
  local function pictures(off, on, get, set, enabled)
    local S = ns.Setup
    if not (S and S.ArtSize and S.ShowImage) then return end
    local aw, ah = S.ArtSize(2, 200)
    local row = CreateFrame("Frame", nil, page)
    row:SetSize(aw * 2 + 12, ah + 18)
    row.cards = {}
    for i, c in ipairs({ off, on }) do
      local b = CreateFrame("Button", nil, row)
      b:SetSize(aw, ah + 18)
      b:SetPoint("TOPLEFT", (i - 1) * (aw + 12), 0)
      b.art = CreateFrame("Frame", nil, b)
      b.art:SetSize(aw, ah)
      b.art:SetPoint("TOP")
      b.art.k = aw / 100
      local bg = b.art:CreateTexture(nil, "BACKGROUND")
      bg:SetAllPoints()
      bg:SetColorTexture(0.16, 0.17, 0.2, 1)
      if S.ShowImage(b.art, c[1], 2) then bg:Hide() elseif S.ART and S.ART[c[1]] then S.ART[c[1]](b.art) end
      b.label = b:CreateFontString(nil, "ARTWORK", "GameFontHighlightSmall")
      b.label:SetPoint("TOP", b.art, "BOTTOM", 0, -3)
      b.label:SetText(c[2])
      AddText(group, c[2])
      b.lit = {}
      for k, p in ipairs({ { "TOPLEFT", "TOPRIGHT" }, { "BOTTOMLEFT", "BOTTOMRIGHT" }, { "TOPLEFT", "BOTTOMLEFT" },
        { "TOPRIGHT", "BOTTOMRIGHT" } }) do
        local t = b.art:CreateTexture(nil, "OVERLAY")
        t:SetPoint(p[1])
        t:SetPoint(p[2])
        if k <= 2 then t:SetHeight(2) else t:SetWidth(2) end
        t:SetColorTexture(1, 0.82, 0, 1)
        b.lit[k] = t
      end
      local hl = b:CreateTexture(nil, "HIGHLIGHT")
      hl:SetAllPoints(b.art)
      hl:SetColorTexture(1, 1, 1, 0.06)
      b.value = i == 2
      b:SetScript("OnClick", function(self)
        if row.agpsOn == false or (get() and true or false) == self.value then return end
        set(self.value)
        Apply()
      end)
      row.cards[i] = b
    end
    controls[#controls + 1] = function()
      local v = get() and true or false
      local usable = not enabled or (enabled() and true or false)
      row.agpsOn = usable
      for _, b in ipairs(row.cards) do
        for _, t in ipairs(b.lit) do t:SetShown(b.value == v) end
        b:SetAlpha(usable and (b.value == v and 1 or 0.7) or 0.4)
      end
    end
    place(row, ah + 26, INDENT + 4)
    return row
  end
  local function slider(...)
    local s = Slider(page, ...)
    AddText(group, (select(9, ...)))
    place(s, 44)
    return s
  end
  local function Choice(label, options, get, set, enabled, indent)
    for _, o in ipairs(options or {}) do AddText(group, o.text, o.tip) end
    local title = page:CreateFontString(nil, "ARTWORK", "GameFontNormalSmall")
    title:SetText(label)
    place(title, 18, indent and indent + 4)
    local buttons = {}
    for _, o in ipairs(options or {}) do
      local ok, b = pcall(CreateFrame, "CheckButton", nil, page, "UIRadioButtonTemplate")
      if not ok then b = CreateFrame("CheckButton", nil, page, "UICheckButtonTemplate") end
      b:SetSize(16, 16)
      b.text = b.text or b:CreateFontString(nil, "ARTWORK", "GameFontHighlightSmall")
      b.text:ClearAllPoints()
      b.text:SetPoint("LEFT", b, "RIGHT", 4, 0)
      b.text:SetText(o.text or tostring(o.value))
      b.value = o.value
      b:SetScript("OnClick", function()
        set(o.value)
        Apply()
      end)
      if o.tip then
        b:SetScript("OnEnter", function(self)
          GameTooltip:SetOwner(self, "ANCHOR_RIGHT")
          GameTooltip:SetText(o.text or tostring(o.value), 1, 1, 1)
          GameTooltip:AddLine(o.tip, nil, nil, nil, true)
          GameTooltip:Show()
        end)
        b:SetScript("OnLeave", GameTooltip_Hide)
      end
      place(b, 20, 8 + (indent or 0))
      buttons[#buttons + 1] = b
    end
    controls[#controls + 1] = function()
      local v = get()
      local on = not enabled or enabled()
      buttons.agpsOn = on and true or false
      title:SetFontObject(on and "GameFontNormalSmall" or "GameFontDisableSmall")
      for _, b in ipairs(buttons) do
        b:SetChecked(b.value == v)
        b:SetEnabled(on)
        b.text:SetFontObject(on and "GameFontHighlightSmall" or "GameFontDisableSmall")
      end
    end
    buttons.title = title -- (its label: a "New" tag after it)
    buttons.agpsSpec = { kind = "choice", label = label, options = options, get = get, set = set, enabled = enabled }
    Track(buttons)
    return buttons
  end
  -- A dropdown (asked 2026-10-06, API 15: for companions' pages): ui.choice's arguments and refresh. The client's own
  -- (asked 2026-11-04, "I'd rather all dropdowns look like this one": Blizzard_Menu's WowStyle1DropdownTemplate, as a
  -- companion's pages had): a radio each, the one picked checked and shown, a scroll past DROP_ROWS; its menu made
  -- again each time it opens and at each refresh, so options added to the list since show (another addon's charm).
  -- Where the client has none, a box of our own with the one picked and an arrow; a click opens its list under it (a
  -- dark box with a gray edge, a row each, the picked one marked; DROP_ROWS at most, the mouse wheel scrolls the rest),
  -- a click on a row picks it, a click anywhere else closes it (and the window going, Escape).
  local DROP_W, DROP_ROW, DROP_ROWS = 220, 18, 12
  O.DROPDOWN_TEMPLATE = "WowStyle1DropdownTemplate"
  local function GameDropdown(label, options, get, set, enabled)
    local ok, dd = pcall(CreateFrame, "DropdownButton", nil, page, O.DROPDOWN_TEMPLATE)
    if not (ok and dd and dd.SetupMenu) then return nil end
    local title = page:CreateFontString(nil, "ARTWORK", "GameFontNormalSmall")
    title:SetText(label)
    place(title, 18)
    dd:SetWidth(DROP_W)
    ns.MenuOver(dd) -- (its menu over Options lifted over the map: item 173)
    dd:SetupMenu(function(_, root)
      if root.SetScrollMode then root:SetScrollMode(DROP_ROWS * 20) end
      ns.MenuOver(dd, root)
      for _, o in ipairs(options) do
        local value, text, tip = o.value, o.text or tostring(o.value), o.tip
        local r = root:CreateRadio(text, function() return get() == value end, function()
          set(value)
          Apply()
        end)
        if tip and r and r.SetTooltip and GameTooltip_SetTitle and GameTooltip_AddNormalLine then
          r:SetTooltip(function(t)
            GameTooltip_SetTitle(t, text)
            GameTooltip_AddNormalLine(t, tip)
          end)
        end
      end
    end)
    place(dd, 32, 4)
    dd.options = options
    dd.padGet, dd.padSet = get, function(v) set(v) Apply() end -- (a controller's: PadOptions.lua, never the game's menu)
    -- (with the game's controller UI on, ours in its place, for the mouse and the pad: the game's menu shown or hidden
    -- there runs its controller code, blocked for a menu an addon filled; asked 2026-11-16, "swap all dropdowns to this
    -- when controller UI is enabled and the use the other dropdown style when its not")
    local own = O.OwnDropdown(page, DROP_W, function() return options end, get, function(v) set(v) Apply() end)
    own:SetPoint("TOPLEFT", dd, "TOPLEFT", 0, 0)
    own:Hide()
    also(own)
    dd.own = own
    controls[#controls + 1] = function()
      local on = not enabled or enabled()
      dd.agpsOn = on and true or false
      local ui = ns.GPS and ns.GPS.ControllerUI and ns.GPS.ControllerUI() or false
      if not dd.agpsSearchHid then dd:SetShown(not ui) end
      if not own.agpsSearchHid then own:SetShown(ui) end
      own:Update(on)
      dd:GenerateMenu() -- (the one picked shown; a list grown since)
      if dd.SetEnabled then dd:SetEnabled(on) end
      title:SetFontObject(on and "GameFontNormalSmall" or "GameFontDisableSmall")
    end
    dd.title = title -- (its label: a "New" tag after it)
    dd.agpsSpec = { kind = "choice", label = label, options = options, get = get, set = set, enabled = enabled }
    Track(dd)
    return dd
  end
  local function Dropdown(label, options, get, set, enabled)
    options = options or {}
    AddText(group, label)
    for _, o in ipairs(options) do AddText(group, o.text, o.tip) end
    local game = GameDropdown(label, options, get, set, enabled)
    if game then return game end
    local title = page:CreateFontString(nil, "ARTWORK", "GameFontNormalSmall")
    title:SetText(label)
    place(title, 18)
    local box = CreateFrame("Button", nil, page)
    box:SetSize(DROP_W, 22)
    local edge = box:CreateTexture(nil, "BACKGROUND", nil, -1)
    edge:SetPoint("TOPLEFT", -1, 1)
    edge:SetPoint("BOTTOMRIGHT", 1, -1)
    edge:SetColorTexture(0.45, 0.45, 0.45, 0.9)
    local bg = box:CreateTexture(nil, "BACKGROUND")
    bg:SetAllPoints()
    bg:SetColorTexture(0.06, 0.06, 0.06, 0.95)
    local hl = box:CreateTexture(nil, "HIGHLIGHT")
    hl:SetAllPoints()
    hl:SetColorTexture(1, 1, 1, 0.08)
    local text = box:CreateFontString(nil, "ARTWORK", "GameFontHighlightSmall")
    text:SetPoint("LEFT", 8, 0)
    text:SetPoint("RIGHT", -24, 0)
    text:SetJustifyH("LEFT")
    text:SetWordWrap(false)
    box.text = text
    -- (the arrow: a "v" of two short bars, drawn: the old button art is missing in this client)
    for i, a in ipairs({ -math.pi / 4, math.pi / 4 }) do
      local bar = box:CreateTexture(nil, "ARTWORK")
      bar:SetSize(7, 2)
      bar:SetColorTexture(1, 0.82, 0, 1)
      bar:SetPoint("CENTER", box, "RIGHT", i == 1 and -14 or -9.5, 0)
      pcall(bar.SetRotation, bar, a)
    end
    place(box, 28, 4)
    box.options = options
    box.padGet, box.padSet = get, function(v) set(v) Apply() end -- (a controller's: PadOptions.lua)
    local list, catch
    local function Fill()
      local v = get()
      for r, row in ipairs(list.rows) do
        local o = options[list.top + r]
        row.value, row.option = o and o.value, o
        row.text:SetText(o and (o.text or tostring(o.value)) or "")
        row.mark:SetShown(o ~= nil and o.value == v)
      end
    end
    local function Pick(value)
      set(value)
      list:Hide()
      Apply()
    end
    local function Open()
      if not list then
        list = CreateFrame("Frame", nil, box)
        list:SetFrameStrata("FULLSCREEN_DIALOG")
        list:SetFrameLevel(10)
        list:SetWidth(DROP_W)
        list:SetPoint("TOPLEFT", box, "BOTTOMLEFT", 0, -2)
        list:EnableMouse(true)
        list:EnableMouseWheel(true)
        local le = list:CreateTexture(nil, "BACKGROUND", nil, -1)
        le:SetPoint("TOPLEFT", -1, 1)
        le:SetPoint("BOTTOMRIGHT", 1, -1)
        le:SetColorTexture(0.45, 0.45, 0.45, 0.95)
        local lb = list:CreateTexture(nil, "BACKGROUND")
        lb:SetAllPoints()
        lb:SetColorTexture(0.04, 0.04, 0.04, 0.97)
        -- (a click anywhere else: closed; under the list, over everything else)
        catch = CreateFrame("Button", nil, box)
        catch:SetFrameStrata("FULLSCREEN_DIALOG")
        catch:SetFrameLevel(1)
        catch:SetAllPoints(UIParent)
        catch:SetScript("OnClick", function() list:Hide() end)
        catch:Hide()
        list:SetScript("OnShow", function() catch:Show() end)
        list:SetScript("OnHide", function() catch:Hide() end)
        list.rows, list.top = {}, 0
        local n = math.min(#options, DROP_ROWS)
        for r = 1, n do
          local row = CreateFrame("Button", nil, list)
          row:SetSize(DROP_W - 2, DROP_ROW)
          row:SetPoint("TOPLEFT", 1, -1 - (r - 1) * DROP_ROW)
          local rh = row:CreateTexture(nil, "HIGHLIGHT")
          rh:SetAllPoints()
          rh:SetColorTexture(1, 1, 1, 0.1)
          row.mark = row:CreateTexture(nil, "ARTWORK")
          row.mark:SetSize(6, 6)
          row.mark:SetPoint("LEFT", 7, 0)
          row.mark:SetColorTexture(1, 0.82, 0, 1)
          row.text = row:CreateFontString(nil, "ARTWORK", "GameFontHighlightSmall")
          row.text:SetPoint("LEFT", 19, 0)
          row.text:SetPoint("RIGHT", -4, 0)
          row.text:SetJustifyH("LEFT")
          row.text:SetWordWrap(false)
          row:SetScript("OnClick", function(self) if self.option then Pick(self.value) end end)
          row:SetScript("OnEnter", function(self)
            local o = self.option
            if not (o and o.tip) then return end
            GameTooltip:SetOwner(self, "ANCHOR_RIGHT")
            GameTooltip:SetText(o.text or tostring(o.value), 1, 1, 1)
            GameTooltip:AddLine(o.tip, nil, nil, nil, true)
            GameTooltip:Show()
          end)
          row:SetScript("OnLeave", GameTooltip_Hide)
          list.rows[r] = row
        end
        list:SetHeight(n * DROP_ROW + 2)
        list:SetScript("OnMouseWheel", function(_, delta)
          list.top = math.max(0, math.min(#options - #list.rows, list.top - delta))
          Fill()
        end)
      end
      -- (opened on the one picked: a long list scrolled to it)
      local v, at = get(), 1
      for i, o in ipairs(options) do
        if o.value == v then at = i end
      end
      list.top = math.max(0, math.min(#options - #list.rows, at - math.ceil(#list.rows / 2)))
      Fill()
      list:Show()
      if ns.ListOver then ns.ListOver(list, box) end -- (over all of Options, its border too: item 173)
    end
    box:SetScript("OnClick", function()
      if list and list:IsShown() then list:Hide() else Open() end
    end)
    controls[#controls + 1] = function()
      local v = get()
      local on = not enabled or enabled()
      local shown = v ~= nil and tostring(v) or ""
      for _, o in ipairs(options) do
        if o.value == v then shown = o.text or tostring(o.value) end
      end
      text:SetText(shown)
      text:SetFontObject(on and "GameFontHighlightSmall" or "GameFontDisableSmall")
      title:SetFontObject(on and "GameFontNormalSmall" or "GameFontDisableSmall")
      box.agpsOn = on and true or false
      box:SetEnabled(on)
      if list and list:IsShown() then
        if on then Fill() else list:Hide() end
      end
    end
    box.title = title -- (its label: a "New" tag after it)
    box.agpsSpec = { kind = "choice", label = label, options = options, get = get, set = set, enabled = enabled }
    Track(box)
    return box
  end

  -- Lay something out in another frame with the page's helpers (header, note, check...), from `y` down: its height.
  local function Into(frame, y, build)
    local p, c = page, col
    page, col = frame, { x = 16, y = y or 0 }
    local ok, err = pcall(build)
    local h = -col.y
    page, col = p, c
    if not ok then error(err, 0) end
    return h
  end
  -- The Help page (below): its tutorial host's sections stacked, the rest hung under them, the page's height.
  local help = {}
  O.help = help
  local function LayoutHelp()
    local y, any = -help.headH, false
    for _, sec in ipairs(O.helpSections) do
      if sec.frame then
        sec.frame:ClearAllPoints()
        sec.frame:SetPoint("TOPLEFT", help.host, "TOPLEFT", 0, y)
        sec.frame.padY = y
        y = y - sec.height
        any = true
      end
    end
    local hostH = any and -y or 0
    help.host:SetShown(any)
    help.host:SetHeight(math.max(1, hostH))
    help.rest:ClearAllPoints()
    help.rest:SetPoint("TOPLEFT", help.page, "TOPLEFT", 0, help.top - hostH)
    help.rest.padY, help.host.padY = help.top - hostH, help.top
    help.rest:SetHeight(math.max(10, help.restH))
    help.height = hostH - help.top + help.restH + 16
    help.page:SetHeight(help.height)
    if help.built then ShowPage(currentPage) end -- (its scroll bar, when it's the page showing)
  end

  -- The pages (1.2.0, asked 2026-11-10: laid out by what a player wants to do, docs/options-1.2.0.md): each option in
  -- one place, the most used first, a dependent one indented under its parent and gray while that's off. `Key` names
  -- the setting the next control changes (O.settingControls: the tests check none is lost or doubled).
  ---------------------------------------------------------------- General
  Page(L["General"], nil, "General")
  header(L["Showing the map"])
  Key("shown")
  check(L["Show the GPS map"], L["The GPS map window. Also: left-click the minimap button, a key (at the end of this section), or /agps toggle."],
    function() return GPS().shown end, function(v) GPS().shown = v end)
  -- (asked 2026-10-07: European distances. Nav.FormatDistance: the directions, the arrow window, the steps, the hints)
  -- (asked 2026-11-17: "add option to general to hide X,Y display on pop out map"; GPSFrame's G.PlaceInfo)
  Key("showCoords")
  check(L["Show the coordinates (X, Y)"], L["The X, Y line at the bottom of the map: the spot under the mouse pointer, the crosshair while panning, else you. Off: hidden."],
    function() return GPS().showCoords ~= false end, function(v)
      GPS().showCoords = v
      if ns.GPS and ns.GPS.PlaceInfo then ns.GPS.PlaceInfo() end
    end)
  header(L["Language and units"])
  Key("distanceUnits")
  Dropdown(L["Show distances in"], {
    { value = "yards", text = L["Yards (the game's)"] },
    { value = "metric", text = L["Meters and kilometers"] },
    { value = "imperial", text = L["Feet and miles"] },
  }, function() return GPS().distanceUnits or "yards" end, function(v) GPS().distanceUnits = v end)
  -- (1.2.0: /agps language's setting, AzerothGPSDB.language; read as the files load, so a /reload applies it)
  local languages = { { value = "auto", text = L["The game's language"] } }
  for _, l in ipairs(O.LANGUAGES) do languages[#languages + 1] = { value = l[1], text = l[2] } end
  Key("language")
  Dropdown(L["Show AzerothGPS in"], languages, function() return ns.db and ns.db.language or "auto" end, function(v)
    local want = v ~= "auto" and v or nil
    if not ns.db or ns.db.language == want then return end
    ns.db.language = want
    ns.Print(string.format(L["AzerothGPS's language: %s. Type /reload to apply it."], want or L["the game's"]))
  end)
  note(L["A change of language shows after a /reload."])
  -- (asked 2026-11-10: "if changed add a Apply button to pop up if a /reload is required": there while the language
  -- picked isn't the one loaded; the reload itself is a secure button over it, ns.SecureReloadButton, since an addon's
  -- own click can't reload in this client)
  do
    local apply = Button(page, L["Apply (Reload UI)"], 150, function()
      if not (ns.SaveNow and ns.SaveNow()) then ns.Print(L["Type /reload to apply it."]) end
    end)
    place(apply, 26, 4)
    apply:Hide()
    O.languageApply = apply
    function O.LanguagePending()
      return ((ns.db and ns.db.language) or "auto") ~= (ns.loadedLanguage or "auto")
    end
    local function Sync()
      if O.languageReload then pcall(O.languageReload.Sync) end
    end
    apply:HookScript("OnShow", Sync)
    apply:HookScript("OnHide", Sync)
    controls[#controls + 1] = function()
      local need = O.LanguagePending()
      apply:SetShown(need)
      if need and not O.languageReload and ns.SecureReloadButton then
        O.languageReload = ns.SecureReloadButton(apply, _G.AzerothGPSOptions)
      end
      Sync()
    end
  end
  header(L["Chat"])
  Key("quietChat")
  check(L["Quiet chat: no AzerothGPS messages"], L["AzerothGPS puts none of its messages in the chat window (routes made, quest reminders, tips). The answers to the /agps commands you type still show."],
    function() return GPS().quietChat end, function(v) GPS().quietChat = v end)
  -- (asked 2026-10-06: every place an NPC was met is kept; the ones met in several are left out of the search by default)
  header(L["Search"])
  Key("searchCommonNpcs")
  check(L["Find NPCs met in several places"], L["NPCs you've talked to in places far apart (a guard, a supplier in every town) are left out of the search. On: they're found too, at the place you met them nearest you."],
    function() return GPS().searchCommonNpcs == true end, function(v) GPS().searchCommonNpcs = v end)
  -- (1.4.0, Kooki3z 2026-11-22: "add all enemy mobs to the search function")
  Key("searchEnemies")
  check(L["Include enemies"], L["Enemy mobs are found by name too, each once at its camp nearest you. Ones orange or red to you show their level range before the name."],
    function() return GPS().searchEnemies ~= false end, function(v) GPS().searchEnemies = v end)
  -- (1.4.6, Kooki3z 2026-12-02: Questie's own database read while the game runs, to find NPCs ours hasn't; QuestieData.lua)
  Key("useQuestieData")
  check(L["Use Questie's NPC data when installed"], L["With Questie installed, NPCs and quest turn-ins our own data doesn't have are looked up in Questie's database (read only, nothing is copied or saved). Its spots have no height, so routes there go by the ground."],
    function() return GPS().useQuestieData ~= false end, function(v) GPS().useQuestieData = v end)

  -- (1.4.6, items 187/194: the data volunteers, Volunteers.lua; the setup's page asks once, here it's changed. At
  -- the bottom of General, Kooki3z 2026-12-02, with what volunteering gives: the in-game reports, and the two ways a
  -- Collector sends its data, each with a Copy Link: O.VolunteerLinks)
  header(L["Help improve AzerothGPS"])
  Key("volunteerRole")
  Choice(L["Data volunteer"], {
    { value = "none", text = L["Neither"], tip = L["Nothing is scanned, sent or kept."] },
    { value = "scanner", text = L["Scanner"],
      tip = L["Notes the NPCs and places you see and hands them to a Collector nearby, in game."] },
    { value = "collector", text = L["Collector"],
      tip = L["Also keeps nearby Scanners' notes, to send to us from the website or the Collector app."] },
  }, function() return ns.Volunteers and ns.Volunteers.Role() or "scanner" end, function(v)
    GPS().volunteerRole = v
    -- (the player's own choice: Core's default-to-Scanner leaves it be, and the setup's page needn't ask)
    if ns.db then ns.db.volunteerPicked, ns.db.volunteerAsked = true, true end
    if ns.Volunteers then ns.Volunteers.Refresh() end
  end)
  note(L["As a Scanner or Collector you can report problems right in the game: the map menu's \"?\" Report a Problem button sends us debug information about the exact issue you're seeing, to help improve AzerothGPS for everyone."])
  note(L["Collectors send their collected data by uploading their saved file on our website, or with the AzerothGPS Collector app, which sends it by itself:"])
  for _, link in ipairs(O.VolunteerLinks()) do
    local line = page:CreateFontString(nil, "ARTWORK", "GameFontHighlightSmall")
    place(line, 26, 8)
    line:SetText(link.label .. ": |cffffd100" .. link.short .. "|r")
    local copy = Button(page, L["Copy Link"], 110, function() O.CopyLink(link.url) end)
    copy:SetPoint("LEFT", line, "RIGHT", 10, 0)
    O["copyLink_" .. link.id] = copy
  end
  -- (1.4.9, Kooki3z 2026-12-06: a Collector reminded at login to upload before the sweep drops the records,
  -- VolunteersReminder.lua; its Don't Show Again turns this off)
  Key("collectorReminder")
  check(L["Remind me to upload my collected data"],
    string.format(L["As a Collector, once your oldest record is %d days old you're reminded at login to upload your data: records are removed %d days after they were first seen, uploaded or not. (Use the AzerothGPS Collector app for Windows to do this automatically.)"],
      math.floor(((ns.Volunteers and ns.Volunteers.KEEP_DAYS) or 14) * ((ns.CollectorReminder and ns.CollectorReminder.REMIND_SHARE) or 0.5)),
      (ns.Volunteers and ns.Volunteers.KEEP_DAYS) or 14),
    function() return GPS().collectorReminder ~= false end, function(v) GPS().collectorReminder = v and true or false end,
    function() return ns.Volunteers and ns.Volunteers.Role() == "collector" or false end, INDENT)
  note(L["Collected: the NPCs you see (rares and bosses too), crafting stations, mailboxes, meeting stones, portals and where they take you, and spots where your route suddenly turned back: what, where and when, and what an NPC's windows show when you open them. Never players, chat, your names, guild, realm, your items or finds."])
  do
    local del = Button(page, L["Delete My Data"], 150, function()
      if ns.Volunteers then
        local n = ns.Volunteers.Counts()
        ns.Volunteers.DeleteAll()
        ns.Print(string.format(L["Deleted %d records."], n))
      end
    end)
    place(del, 26, 4)
  end

  -- (asked 2026-11-10: "4 different map pages... maybe reduce to 2": three. The map itself (how it looks, and where it
  -- shows: the minimap's place, the game's world map), its icons (on it, and on the game's minimap), and its window
  -- (size and looks). Two would put the map and its window on one page three screens long. "Minimap" still opens the
  -- first: O.PAGE_ALIASES.)
  -- (the GPS map in its own window: not in the game's world map, GPSFrame's G.WorldMapWanted; its opacity, fading,
  -- hiding and turning are that window's. And the game's own minimap, not the GPS map in its place.)
  local function OwnWindow()
    return not (GPS().useWorldMap == true and not (ns.GPS and ns.GPS.ControllerUI and ns.GPS.ControllerUI()))
  end
  local function NotReplacing() return GPS().replaceMinimap ~= true end
  ---------------------------------------------------------------- Map
  Page(L["Map"], nil, "Map")
  -- (the world map first, asked 2026-11-12: "move the Show the GPS map in the game's world map to the top of the Map
  -- section")
  header(L["Where the map shows"])
  -- (asked 2026-11-10: the GPS map in the game's own world map window, GPSFrame's G.WorldMapHosted)
  Key("useWorldMap")
  local worldMapBox = check(L["Show the GPS map in the game's world map"], L["The GPS map shows in the game's own world map window (M) instead of a window of its own, with its route, buttons and map styles. The show/hide key, and the logo on the minimap square, open the world map."],
    function() return GPS().useWorldMap == true end, function(v)
      local was = GPS().useWorldMap == true
      GPS().useWorldMap = v and true or false
      if was ~= GPS().useWorldMap then ns.GPS.UseWorldMapPicked(GPS().useWorldMap) end -- (OpenMap: No Map)
    end,
    -- (gray with the game's controller UI on: GPSFrame's G.WorldMapWanted)
    function() return not (ns.GPS and ns.GPS.ControllerUI and ns.GPS.ControllerUI()) end)
  -- (asked 2026-11-22: say why it's gray. With the controller UI on, the game blames an addon that touched its world
  -- map for its own protected calls on every open and close: "AzerothGPS has been blocked from an action", 1.2.2)
  worldMapBox.agpsOffTip = L["Not available with the game's controller UI on: the game blocks addons that change its world map then. The GPS map opens in its own window instead."]
  -- (asked 2026-11-20: "Esc by default closes the map, add an option for disabling this")
  -- (item 192, a player's feedback #1036: "the crosshair and Confirm Route button are almost always showing" with the
  -- map in the world map; GPSFrame's showCross)
  Key("showCrosshair")
  check(L["Show the crosshair and Confirm Route button"], L["When you drag or look around the map, a crosshair marks its middle and Confirm Route routes there. Off: no crosshair; Confirm Route shows only for stops you've set (double-click the map, or the controller's A)."],
    function() return GPS().showCrosshair ~= false end, function(v) GPS().showCrosshair = v and true or false end)
  Key("escClosesMap")
  check(L["Escape closes the map"], L["In the game's world map, Escape closes it with the GPS map, as the game's own map does. Off: Escape leaves it open; close it with its key or button. In combat, Escape always closes it. The GPS map in its own window never closes on Escape."],
    function() return GPS().escClosesMap ~= false end, function(v) GPS().escClosesMap = v and true or false end,
    function() return GPS().useWorldMap == true end, INDENT)
  -- (Kooki3z 2026-11-20: "another option for someone to create an additional GPS window they can leave open on (like on
  -- a second monitor) and esc key wouldn't close it": GPSFrame's G.extra; whatever "Escape closes the map" says)
  Key("extraWindow")
  check(L["Extra map window"], L["A second GPS map window you can leave open, on a second monitor for one. Escape never closes it. Route from either window: the route, stops and settings are the same in both; its place, size and zoom are its own. Double-click its logo to minimize it."],
    function() return GPS().extraWindow == true end, function(v) GPS().extraWindow = v and true or false end)
  O.worldMapPictures = pictures({ "window", L["GPS map window"] }, { "worldMap", L["In the world map"] },
    function() return GPS().useWorldMap == true end, function(v)
      local was = GPS().useWorldMap == true
      GPS().useWorldMap = v and true or false
      if was ~= GPS().useWorldMap then ns.GPS.UseWorldMapPicked(GPS().useWorldMap) end -- (OpenMap: No Map)
    end,
    function() return not (ns.GPS and ns.GPS.ControllerUI and ns.GPS.ControllerUI()) end)
  header(L["Map style"])
  -- (Kooki3z 2026-11-27: "make it more clear that No Map is what players want to use when using openmap": the OpenMap
  -- addon's players told so first, only when it's installed; our own style is named OpenMap too)
  O.openMapNote = note(L["Using the OpenMap addon? Pick No change so your route draws on its map. No change needs \"Show the GPS map in the game's world map\" above."],
    function() return ns.GPS and ns.GPS.OpenMapInstalled and ns.GPS.OpenMapInstalled() or false end)
  -- (issue #75: the map styles, as the Map Style buttons; the OpenMap style (issue #91, Seamless before) once the seamless
  -- map's option. 1.4.7, Kooki3z 2026-12-04: World Map and No Spoiler Map gone, No Map named No change)
  Key("style")
  -- (No Map, Kooki3z 2026-11-20: "a No Map option ... using the world map": listed only while the GPS map is in the
  -- game's world map; picked and then that option turned off, the style it stands in for is the one shown)
  local styles = {
    { value = "seamless", text = "OpenMap" },
    { value = "minimap", text = L["Terrain"] },
  }
  local noMapStyle = { value = "none", text = L["No change"], tip = L["The game's world map, or the map another addon like OpenMap puts there, left as it is, with the route, stops and icons over it (and the inside map of a building or cave you're in: Options > Map). The one to use with OpenMap. Only with the GPS map in the game's world map."] }
  local function WorldMapOn() return ns.GPS and ns.GPS.WorldMapWanted and ns.GPS.WorldMapWanted() or false end
  local function SyncStyles()
    local on = WorldMapOn()
    if on and styles[#styles] ~= noMapStyle then styles[#styles + 1] = noMapStyle end
    if not on and styles[#styles] == noMapStyle then styles[#styles] = nil end
  end
  SyncStyles()
  controls[#controls + 1] = SyncStyles -- (before the list's own refresh, below)
  O.styleChoices = styles
  Dropdown(L["Map style"], styles, function()
    local v = GPS().style or "seamless"
    if v == "none" and not WorldMapOn() then v = ns.GPS.NoMapFallback() end
    return v
  end, function(v) ns.GPS.SetStyle(v) end)
  -- (Kooki3z 2026-11-27 for 1.4.2: "add a red notice when no map is selected and using game map that the viewing NPCs in
  -- buildings and routing to places inside caves are not supported"; checked in GPSFrame: G.Update drops the inside,
  -- city and cave maps on No Map (their NPCs and floors with them), G.BuildingHover needs the OpenMap style, so a
  -- double-click over a cave is the ground's (G.ClickFloorZ). Over OpenMap's map (G.NoMapView) the view is OpenMap's:
  -- not following, no zoom near a stop (a controller's pan moves OpenMap's view: G.PadPan). Shown only while No Map
  -- is picked with the GPS map in the world map, its OpenMap line only with the OpenMap addon too. Then "For the No Map
  -- notice section just put "NOTICE:" in red the rest of the info can be in grey": "NOTICE:" once, at the first line's
  -- start, in the warnings' red (`O.WARN_RED`), the rest in the other notes' gray (GameFontDisableSmall))
  O.WARN_RED = "|cffff4040" -- (the red of Options' other warnings: the size's and the quick buttons')
  local function NoMapPicked() return GPS().style == "none" and WorldMapOn() end
  -- (1.4.7, Kooki3z 2026-12-04: "add a checkbox to still show indoor buildings or not with that": GPSFrame's
  -- G.NoMapInsides, on by default. On: the inside map of the building, underground city or cave the player is in, and
  -- the route's cave, drawn alone over the map under it; never one under the mouse, the OpenMap style's hover. Off: none,
  -- as No Map was. Caves count as insides. Only with No change picked: gray otherwise, as "Show only explored areas")
  Key("noMapInsides")
  check(L["Show building insides"], L["With No change, the inside map of the building, city or cave you're in, and of the cave your route goes into, still shows over the map; without the OpenMap addon, the one under the mouse too, zoomed all the way in. Off: none of ours, only the route, stops and icons."],
    function() return GPS().noMapInsides ~= false end, function(v)
      GPS().noMapInsides = v and true or false
      if ns.GPS and ns.GPS.Redraw then ns.GPS.Redraw() end
    end,
    function() return GPS().style == "none" end, INDENT)
  local function NoInsides() return NoMapPicked() and not (ns.GPS and ns.GPS.NoMapInsides and ns.GPS.NoMapInsides()) end
  O.noMapNotice = note(O.WARN_RED .. L["NOTICE:"] .. "|r " .. L["No change with Show building insides off can't show building and cave maps and their floors, the NPCs inside them, or stops placed inside caves."],
    NoInsides)
  O.noMapInsidesNotice = note(O.WARN_RED .. L["NOTICE:"] .. "|r " .. L["No change shows only the inside map you're in and your route's cave, never one under the mouse."],
    function() -- (without the OpenMap addon a hovered one shows too: GPSFrame's G.NoMapHoverInsides, nothing to say)
      return NoMapPicked() and not NoInsides() and ns.GPS.OpenMapInstalled and ns.GPS.OpenMapInstalled() or false
    end)
  -- (Kooki3z 2026-12-04: no pan on the game's own map, "since the original map doesn't either": G.NoMapPanBlocked)
  O.noMapPanNotice = note(L["On the game's own map No change can't be dragged or panned, as that map can't."],
    function() return NoMapPicked() and not (ns.GPS.OpenMapInstalled and ns.GPS.OpenMapInstalled()) end)
  O.noMapPanNotice:SetFontObject("GameFontDisableSmall")
  O.noMapOpenMapNotice = note(L["Over the OpenMap addon's map, it also can't follow you or zoom in near a stop."],
    function() return NoMapPicked() and ns.GPS.OpenMapInstalled and ns.GPS.OpenMapInstalled() or false end)
  O.noMapNotice:SetFontObject("GameFontDisableSmall")
  O.noMapInsidesNotice:SetFontObject("GameFontDisableSmall")
  O.noMapOpenMapNotice:SetFontObject("GameFontDisableSmall")
  Key("seamExploredOnly")
  check(L["Show only explored areas"], L["The OpenMap style's zone art shows only the areas this character has explored, as the game's own world map does; the rest is the zone's blank parchment. The terrain close in is never changed."],
    function() return GPS().seamExploredOnly == true end, function(v) ns.Atlas.SetExploredOnly(v) end,
    function() return (GPS().style or "seamless") == "seamless" end, INDENT)
  note(L["OpenMap (the default, AzerothGPS's own style, not the OpenMap addon): the ground from above, and the wheel zooms out to the whole world. Picked again after another style, it needs a /reload."])
  note(L["Terrain: the ground alone, zoomed out only as far as the land."])
  note(L["No change (with the GPS map in the game's world map): the game's world map or the OpenMap addon's left as it is, with the route, stops and icons over it. The one to use with the OpenMap addon."])
  -- (1.4.9, Kooki3z 2026-12-06: "Remove blue from the dropdown. So 3 options, Raid icon color, pink, or rainbow";
  -- Nav.RouteColorMode. Blue saved by 1.4.8 reads as Match raid icon, whose lone square stop is as blue as before)
  Key("routeColor")
  Dropdown(L["Route color"], {
    { value = "marker", text = L["Match raid icon"],
      tip = L["Each part of the route takes the color of the raid icon on the stop it leads to. A single stop with the square keeps the usual blue."] },
    { value = "pink", text = L["Pink"], tip = L["The way to your first stop is pink, or the whole route with \"For all stops\"."] },
    { value = "black", text = L["Black"], tip = L["The way to your first stop is black, or the whole route with \"For all stops\"."] },
    { value = "rainbow", text = L["Rainbow"], tip = L["The colors of the rainbow along the route."] } },
    function() return ns.Nav.RouteColorMode() end, function(v) GPS().routeColor = v end)
  -- (Kooki3z 2026-12-06: "add a tick box under this thats off by default and says "For all stops"": Nav.RouteAllStops)
  Key("routeColorAllStops")
  check(L["For all stops"], L["Use this color for every part of the route. Unticked, only the way to your first stop takes it, and the rest match their raid icons."],
    function() return GPS().routeColorAllStops == true end, function(v) GPS().routeColorAllStops = v and true or false end,
    function() return ns.Nav.RouteColorMode() ~= "marker" end, INDENT)
  -- (and "add a new section to allow players to start with another raid icon and its route color in the raid icon
  -- rotation instead of square": Nav.FirstMarker. Stops already placed keep theirs)
  Key("firstStopMarker")
  local markers = {}
  for _, m in ipairs({ 1, 2, 3, 4, 5, 6 }) do -- (star to square; never cross or skull, Kooki3z 2026-12-06)
    markers[#markers + 1] = { value = m,
      text = string.format("|T%s:14|t %s", ns.Nav.ICON:format(m), ns.Nav.MarkerName(m)) }
  end
  Dropdown(L["First stop's raid icon"], markers, function() return ns.Nav.FirstMarker() end,
    function(v) GPS().firstStopMarker = v end)
  note(L["The raid icon your first stop gets. The next stops take the icons after it in the usual order, and with \"Match raid icon\" the route takes their colors. Stops already placed keep theirs."])
  -- (Kooki3z 2026-11-20: "since we have height indication now, can we use shades of lighter or darker path colors to
  -- indicate elevation or de-elevation of a route?": GPSFrame's G.SlopeColor; both maps drawn again at once)
  Key("routeSlopeShade")
  check(L["Shade the route by slope"], L["The route is drawn lighter where it goes uphill and darker where it goes downhill, more for a steeper slope; flat ground keeps the route's color. Where the map has no heights, the route is drawn as usual. Boats, zeppelins, flights and swims keep their color."],
    function() return GPS().routeSlopeShade ~= false end, function(v)
      GPS().routeSlopeShade = v and true or false
      for _, g in ipairs({ ns.GPS or false, ns.mapClone or false }) do
        if g and g.Redraw then g.Redraw() end
      end
    end)
  -- (item 114, the grid ideas: MapExtras.lua's height profile strip and floor picker)
  Key("heightProfile")
  check(L["Show the route's height profile"], L["A strip along the bottom of the map shows the way to your next stop from the side: green where it climbs, orange where it drops, the jumps marked, and a dot for you. It shows only when the way goes up or down. Not on the minimap square."],
    function() return FGPS().heightProfile ~= false end, function(v)
      FGPS().heightProfile = v and true or false
      for _, g in ipairs({ ns.GPS or false, ns.mapClone or false, ns.extraMap or false }) do
        if g and g.Redraw then g.Redraw() end
      end
    end)
  Key("floorPicker")
  check(L["Floor picker where floors stack"], L["Where floors lie over each other (Undercity, the capitals, inns, towers, caves under hills), \"+\" and \"-\" buttons on the map pick the floor you look at, starting on yours. The route on the floor picked shows full, and a stop you double-click there goes on that floor."],
    function() return FGPS().floorPicker ~= false end, function(v)
      FGPS().floorPicker = v and true or false
      for _, g in ipairs({ ns.GPS or false, ns.mapClone or false, ns.extraMap or false }) do
        if g and g.Redraw then g.Redraw() end
      end
    end)
  -- (item 252, MapTips.lua: a tip each time the map menu opens; the tip's X turns it off)
  Key("mapTips")
  check(L["Show tips when the map menu opens"], L["Each time you open the map menu, a one-line tip about a feature shows over its bottom row for 10 seconds. Click the tip for more about it; its X turns tips off."],
    function() return GPS().mapTips ~= false end, function(v)
      GPS().mapTips = v and true or false
      if not v and ns.MapTips then ns.MapTips.OnMenuHide(ns.GPS) end
    end)
  header(L["Following and zooming"])
  Key("rotate")
  check(L["Turn the map with me"], L["On: the map turns so that where you face is up (heading-up). Off: north stays up and the arrow turns. Not in the game's world map: north stays up there, as on the game's map."],
    function() return GPS().rotate end, function(v) GPS().rotate = v end, OwnWindow)
  Key("approachZoom")
  check(L["Zoom in near a stop"], L["Within 50 yards of your next stop, the map zooms in smoothly so you can see exactly where it is, and back out to your zoom once you're there. Zooming yourself keeps your zoom for that stop."],
    function() return GPS().approachZoom ~= false end, function(v) GPS().approachZoom = v end)
  Key("reopenFollow")
  check(L["Reopen following me"], L["If you hid the map while looking around it (dragged or zoomed out to the world map), it opens again centered on you, following your position. Off: it opens where you left it (the button at the bottom right brings it back to you)."],
    function() return GPS().reopenFollow end, function(v) GPS().reopenFollow = v end)
  -- (asked 2026-11-20: "add an option to auto follow on when you start moving again")
  Key("followOnMove")
  check(L["Follow me again when I move"], L["After you pan or look around the map, it goes back to following you as soon as you start moving, as Back to Your Position does. Not while stops you placed wait to be confirmed, or while drawing roads or walls."],
    function() return GPS().followOnMove == true end, function(v) GPS().followOnMove = v end)
  Key("terrainZoomOut")
  check(L["Right-click opens the world map"], L["In the OpenMap style, right-click zooms out a few steps on the same spot (each right-click a few more, up to the whole world). In the Terrain style, it shows Azeroth: click a continent, then a spot on it, to come back to the terrain view there. Right-click again goes back."],
    function() return GPS().terrainZoomOut ~= false end, function(v) GPS().terrainZoomOut = v end)
  Key("interiors")
  check(L["Building interiors"], L["Inside buildings and caves (e.g. Undercity), the terrain view shows the building's own map, like the minimap."],
    function() return GPS().interiors end, function(v) GPS().interiors = v end)
  -- (1.4.3, Kooki3z 2026-11-28: look (b) of the mock-ups; GPSFrame's G.LayoutAutoArt, both maps drawn again at once)
  Key("texturedInteriors")
  check(L["Textured interior maps"], L["Caves and buildings the game has no map for are drawn from their floors. On: filled with the game's own floor art from a nearby cave or a building of the same style, with dark walls and soft shadows along them. Off: a plain color."],
    function() return GPS().texturedInteriors ~= false end, function(v)
      GPS().texturedInteriors = v and true or false
      for _, g in ipairs({ ns.GPS or false, ns.mapClone or false }) do
        if g and g.Redraw then g.Redraw() end
      end
    end)



  -- (2026-11-18: the OpenMap stages and the inside maps' sliders, fine-tuning, under the everyday options: before, they
  -- filled the page's first screen and the View section came after them)
  header(L["Zoom levels"], nil, true)
  -- (asked 2026-11-14: "sliders for adjusting the distance the map transitions from terrain to zone to world map like
  -- we did in the dev addon", then: "zone map to world map doesn't change the distance the map fades between these 2.
  -- Also should be a third one for the fade to world view ... Also want a transition setting for each level":
  -- GPSFrame's G.ApplySeamPlayer turns them into the dev tools' knobs and the art engine's own fades. Where: in the
  -- wheel's notches, shown as the zoom in yards (the distance from the map's middle to its edge); each stage's least
  -- follows the one before, so their order can't turn round. Transition: the blend's length, times the shipped.)
  do
    local G = ns.GPS
    local R = G.SEAM_PLAYER_RANGE
    local function OpenMap() return (GPS().style or "seamless") == "seamless" end
    local function stageSlider(label, range, step, fmt, get, set, tip)
      local s = Slider(page, label, range[1], range[2], step, fmt, get, set, OpenMap, tip)
      AddText(group, tip)
      place(s, 44, INDENT)
      return s
    end
    local function Pct(v) return ("%d%%"):format(math.floor(v * 100 + 0.5)) end
    local function blendSlider(key, label, set, tip)
      Key(key)
      stageSlider(label, R.blend, 0.25, Pct, function() return G.SeamNum(GPS()[key], R.blend[1], R.blend[2], 1) end,
        set, tip)
    end
    Key("seamTerrainYd")
    stageSlider(L["Terrain to zone map"], R.terrain, 0.5, function(n) return ns.Nav.FormatDistance(G.SeamNotchYards(n)) end,
      function() return (G.SeamPlayerStages()) end, function(v) GPS().seamTerrainYd = G.SeamNotchYards(v) end,
      L["How far out the map zooms before the terrain gives way to the zone map. Further out: the terrain stays longer as you zoom out."])
    blendSlider("seamTerrainBlend", L["Terrain transition"], function(v) GPS().seamTerrainBlend = v end,
      L["How long the terrain takes to fade into the zone map as you zoom: the least switches at once, more blends over more of the zoom."])
    Key("seamContinentAt")
    local continent = stageSlider(L["Zone map to continent map"], R.continent, 0.5,
      function(n) return ns.Nav.FormatDistance(G.SeamFadeYards("zone", n)) end,
      function() return select(2, G.SeamPlayerStages()) end, function(v) GPS().seamContinentAt = v end,
      L["How far out the map zooms before the zone map fades into the continent map. Further out: the zone map stays longer as you zoom out."])
    blendSlider("seamContinentBlend", L["Zone map transition"], function(v) GPS().seamContinentBlend = v end,
      L["How long the zone map takes to fade into the continent map as you zoom: the least switches at once, more blends over more of the zoom."])
    Key("seamWorldAt")
    local world = stageSlider(L["Continent map to world map"], R.world, 0.5,
      function(n) return ns.Nav.FormatDistance(G.SeamFadeYards("world", n)) end,
      function() return select(3, G.SeamPlayerStages()) end, function(v) GPS().seamWorldAt = v end,
      L["How far out the map zooms before the continent map fades into the whole world. It's never closer than where the zone map fades."])
    blendSlider("seamWorldBlend", L["Continent map transition"], function(v) GPS().seamWorldBlend = v end,
      L["How long the continent map takes to fade into the world map as you zoom: the least switches at once, more blends over more of the zoom."])
    -- (their least: where the stage before them is now, before their own refresh)
    table.insert(controls, #controls, function()
      local _, _, _, cLeast, wLeast = G.SeamPlayerStages()
      -- (a range change clamps the slider and the client fires OnValueChanged, which would save the clamped value:
      -- Reset to defaults left the world's at -0.17, #367; the settings are the player's alone to change)
      local st = GPS()
      local c, w = st.seamContinentAt, st.seamWorldAt
      continent.slider:SetMinMaxValues(cLeast, R.continent[2])
      world.slider:SetMinMaxValues(wLeast, R.world[2])
      st.seamContinentAt, st.seamWorldAt = c, w
    end)
    -- (asked 2026-11-14: "another slider additional to the open map sliders, set a toleration on how far zooming in on
    -- a building or cave it transitions to the interior view of that building": GPSFrame's G.ZoomedInterior; the
    -- inside maps belong to the terrain view, so every style but the world map ones)
    Key("interiorZoomYd")
    local range = G.INTERIOR_ZOOM_RANGE
    local inside = Slider(page, L["Inside maps when zoomed in"], range[1], range[2], 25,
      function(v) return v <= 0 and L["Off"] or ns.Nav.FormatDistance(v) end,
      function() return G.InteriorZoomYd() end, function(v) GPS().interiorZoomYd = v end,
      function() return not G.IsMapStyle(GPS().style or "seamless") end,
      L["Zoomed in this close over a building or cave, its inside map shows, with a dot for each NPC who offers something there. Off: only when you're inside."])
    AddText(group, L["Zoomed in this close over a building or cave, its inside map shows, with a dot for each NPC who offers something there. Off: only when you're inside."])
    place(inside, 44, INDENT)
    Key("interiorHoldSec")
    local hr = G.INTERIOR_HOLD_RANGE
    local hold = Slider(page, L["Hold an inside map for"], hr[1], hr[2], 5,
      function(v) return v <= 0 and L["Off"] or ("%d s"):format(v) end,
      function() return G.InteriorHoldSec() end, function(v) GPS().interiorHoldSec = v end,
      function() return not G.IsMapStyle(GPS().style or "seamless") and G.InteriorZoomYd() > 0 end,
      L["A left click on a building whose inside map shows keeps it up this long, wherever the mouse goes. Right-click lets it go."])
    AddText(group, L["A left click on a building whose inside map shows keeps it up this long, wherever the mouse goes. Right-click lets it go."])
    place(hold, 44, INDENT)
    -- (the inside maps' two sliders too: asked 2026-11-16, a screenshot, the button grey with Hold at 120 s of 30)
    local KEYS = { "seamContinentAt", "seamWorldAt", "seamTerrainBlend", "seamContinentBlend", "seamWorldBlend",
      "interiorZoomYd", "interiorHoldSec" }
    local reset = Button(page, L["Reset to defaults"], 140, function()
      GPS().seamTerrainYd = nil
      for _, k in ipairs(KEYS) do GPS()[k] = ns.DEFAULTS.gps[k] end
    end)
    place(reset, 30, INDENT + 4)
    O.seamStagesReset = reset -- (the tests)
    controls[#controls + 1] = function()
      local moved = GPS().seamTerrainYd ~= nil
      for _, k in ipairs(KEYS) do moved = moved or GPS()[k] ~= ns.DEFAULTS.gps[k] end
      reset:SetEnabled(OpenMap() and moved)
    end
  end

  -- (1.4.3, Kooki3z: a see-through map in the middle of the screen while a key is held: GPSFrame's G.center, its key
  -- Bindings.xml's AZEROTHGPS_CENTERMAP)
  header(L["Center map"], L["Hold its key to see a see-through map in the middle of the screen, turning with you: the route, stops and icons. Let go and it's gone. It never takes the mouse, and works in combat."] .. " " .. L["Hidden in dungeons and raids."])
  O.CENTER_MAP_BINDING = "AZEROTHGPS_CENTERMAP"
  AddText(group, L["Center map key"])
  do
    local kb = KeyBind(page, L["Center map key"], O.CENTER_MAP_BINDING,
      L["Click, then press a key (Shift, Ctrl or Alt with it if you like). Hold it to show the center map; let go to hide it. Escape cancels, right-click clears it. Also in the game's Key Bindings, under AddOns."])
    place(kb)
    NewTag("bind:" .. O.CENTER_MAP_BINDING, kb.button, { kb.button }, kb.label) -- (after its button: no room by the label)
  end
  -- (1.4.4, Kooki3z: "tick a box for toggle option to display the center map with the same hold button, if they hold
  -- the button for 2 or more seconds then its a hold, less is a toggle", and "auto hide when entering combat as a sub
  -- choice to enabling toggle": GPSFrame's G.CenterMapHeld and G.CenterCombatStarted)
  Key("centerMapToggle")
  check(L["Tap the key to toggle the center map"], L["On: a quick tap of the center map key shows it and leaves it shown; tap it again to hide it. Held 2 seconds or longer, the key works as before: shown while held, hidden when you let go. Keep the center map shown wins over this, and going into a dungeon or raid turns it off."],
    function() return GPS().centerMapToggle == true end, function(v) GPS().centerMapToggle = v and true or false end)
  Key("centerMapToggleCombat")
  check(L["Hide when combat starts"], L["A center map you tapped on hides as combat starts; tap the key again to show it. Holding the key in combat still shows it."],
    function() return GPS().centerMapToggleCombat ~= false end,
    function(v) GPS().centerMapToggleCombat = v and true or false end,
    function() return GPS().centerMapToggle == true end, INDENT)
  do
    local G = ns.GPS
    local function Pct(v) return ("%d%%"):format(v) end
    Key("centerMapSize")
    slider(L["Center map size"], G.CENTER_SIZE_RANGE[1], G.CENTER_SIZE_RANGE[2], 5, Pct,
      function() return G.CenterNum(GPS().centerMapSize, G.CENTER_SIZE_RANGE, 45) end,
      function(v) GPS().centerMapSize = v end, nil,
      L["How big the center map is, as a share of your screen's height. A bigger center map shows more of the map around you at the same scale."])
    Key("centerMapAlpha")
    slider(L["Center map opacity"], G.CENTER_ALPHA_RANGE[1], G.CENTER_ALPHA_RANGE[2], 5, Pct,
      function() return G.CenterNum(GPS().centerMapAlpha, G.CENTER_ALPHA_RANGE, 50) end,
      function(v) GPS().centerMapAlpha = v end, nil,
      L["How solid the center map is: lower shows more of the game world through it."])
    Key("centerMapZoom")
    slider(L["Center map zoom"], G.CENTER_ZOOM_RANGE[1], G.CENTER_ZOOM_RANGE[2], 10,
      function(v) return ns.Nav.FormatDistance(v) end,
      function() return G.CenterNum(GPS().centerMapZoom, G.CENTER_ZOOM_RANGE, 120) end,
      function(v) GPS().centerMapZoom = v end, nil,
      L["The center map's scale: how far it reaches from you to its edge at the default size (45%). Bigger sizes show more around you at this scale."])
  end
  Key("centerMapRotate")
  check(L["Turn the center map with me"], L["On: where you face is up on the center map (heading-up), you in its middle. Off: north stays up and your arrow turns."],
    function() return GPS().centerMapRotate ~= false end, function(v) GPS().centerMapRotate = v and true or false end)
  Key("centerMapOutlines")
  check(L["Outline the ground you can walk on"], L["Thin light lines along the edges of the ground you can walk on around you, on your own floor: halls, streets, buildings and caves, and outdoors cliffs, water and buildings."],
    function() return GPS().centerMapOutlines ~= false end, function(v) GPS().centerMapOutlines = v and true or false end)
  Key("centerMapArt")
  check(L["Faint map art under the center map"], L["The terrain map's own art faintly under the center map's route and icons (on by default). Off: no map art, the game world shows through."],
    function() return GPS().centerMapArt ~= false end, function(v) GPS().centerMapArt = v and true or false end)
  -- (its two looks to pick from, as the map's own window and world map choice; Kooki3z 2026-12-01, "add images from the
  -- whats new like we did for players to choose between gps map or in game map setting": What's New's center map shots,
  -- shown cut to the setup's card shape: Setup.lua's "wn:" pictures)
  O.centerMapPictures = pictures({ "wn:centerMap", L["No map art"] }, { "wn:centerMapArt", L["Faint map art"] },
    function() return GPS().centerMapArt ~= false end, function(v) GPS().centerMapArt = v and true or false end)
  -- (Kooki3z: "the rest at about a quarter of the opacity of the walkable area": GPSFrame's G.CenterWalkableQuads)
  Key("centerMapArtOutside")
  do
    local G = ns.GPS
    local s = Slider(page, L["Faint art outside the walkable ground"], G.CENTER_ART_OUTSIDE_RANGE[1],
      G.CENTER_ART_OUTSIDE_RANGE[2], 5, function(v) return ("%d%%"):format(v) end,
      function() return math.floor(G.CenterArtOutside() * 100 + 0.5) end, function(v) GPS().centerMapArtOutside = v end,
      function() return GPS().centerMapArt ~= false end,
      L["The faint map art away from the ground you can walk on, as a share of the walkable ground's: lower makes the walkable ground stand out."])
    AddText(group, L["The faint map art away from the ground you can walk on, as a share of the walkable ground's: lower makes the walkable ground stand out."])
    place(s, 44, INDENT)
  end
  -- (Kooki3z, in testing: "map should have faded edges and round"; GPSFrame's G.CenterFade)
  Key("centerMapShape")
  local cornerTip = L["For a center map moved into a screen corner: the two sides against the screen's edges square with only a light fade, the rest faded round like the circle."]
  Dropdown(L["Center map shape"], {
    { value = "circle", text = L["Circle"] },
    { value = "square", text = L["Square"] },
    { value = "tl", text = L["Top left corner"], tip = cornerTip },
    { value = "tr", text = L["Top right corner"], tip = cornerTip },
    { value = "bl", text = L["Bottom left corner"], tip = cornerTip },
    { value = "br", text = L["Bottom right corner"], tip = cornerTip },
  }, function() return ns.GPS.CenterShape() end, function(v) GPS().centerMapShape = v end)
  Key("centerMapShapeAuto")
  check(L["Match the corner I move it to"], L["Dragged into a screen corner while unlocked, the center map fits flush into it and takes that corner's shape; dragged out again, it's a circle."],
    function() return GPS().centerMapShapeAuto ~= false end, function(v) GPS().centerMapShapeAuto = v and true or false end, nil, INDENT)
  do
    local G = ns.GPS
    Key("centerMapFade")
    slider(L["Center map edge fade"], G.CENTER_FADE_RANGE[1], G.CENTER_FADE_RANGE[2], 5,
      function(v) return ("%d%%"):format(v) end,
      function() return G.CenterFadePct() end, function(v) GPS().centerMapFade = v end, nil,
      L["How much of the center map's edge fades away, as a share of its radius."])
  end
  -- (Kooki3z: "add option to move it and option to leave it on", "also change its size": CenterMap.lua's CM.Mover)
  Key("centerMapKeep")
  check(L["Keep the center map shown"], L["The center map stays on screen without holding its key (the key then changes nothing). It hides while the world map or the flight map is open."] .. " " .. L["Hidden in dungeons and raids."],
    function() return GPS().centerMapKeep == true end, function(v) GPS().centerMapKeep = v and true or false end)
  Key("centerMapUnlocked")
  check(L["Unlock the center map to move it"], L["While unlocked the center map shows with a faint frame: drag it to move it, or drag its bottom-right corner to resize it. Lock it again to make it click-through."],
    function() return GPS().centerMapUnlocked == true end, function(v) GPS().centerMapUnlocked = v and true or false end)
  do
    local CMod = ns.CenterMap
    local resetPlace = Button(page, L["Reset Position"], 140, function() CMod.ResetPlace() end)
    place(resetPlace, 30, INDENT + 4)
    O.centerResetPlace = resetPlace -- (the tests)
    local resetSize = Button(page, L["Reset Size"], 140, function() CMod.ResetSize() end)
    place(resetSize, 30, INDENT + 4)
    O.centerResetSize = resetSize
  end
  ---------------------------------------------------------------- Show on the map
  Page(L["Map icons"], nil, "Layers")
  -- (asked 2026-11-14: the icons' size, "render them in multiple sizes, current is small, make a medium, and large. put
  -- this under the map icon options", and round icons moved here, "put these in their own section above the other
  -- options": GPSFrame's G.ICON_SIZES and G.RoundIcon)
  header(L["Icon size and shape"])
  Key("iconSize")
  -- (a dropdown again: the radio buttons under pictures, 2026-11-19, were taken back the same day, Kooki3z)
  Dropdown(L["Icon size"], {
    { value = "small", text = L["Small"] },
    { value = "medium", text = L["Medium"] },
    { value = "large", text = L["Large"] },
    { value = "xlarge", text = L["Extra large"] }, -- (asked 2026-11-18 for 1.3.9: twice Small, G.ICON_SIZES)
  }, function() return GPS().iconSize or "medium" end, function(v) GPS().iconSize = v end)
  Key("roundIcons")
  check(L["Round icons"], L["The map's and minimap's icons are round, in a gold ring, or a class trainer's in its class's color. Off: square, as the game's."],
    function() return GPS().roundIcons ~= false end, function(v) GPS().roundIcons = v end)
  -- (item 253, Kooki3z 2026-12-10: "add this as a toggle option off by default to map layers row called 'Icon stack'";
  -- IconSpread.lua, also in the Map Layers button's right-click)
  Key("iconStack")
  check(L["Icon stack"], L["Icons close together become one icon with a number; zoom in to split them."],
    function() return GPS().iconStack and true or false end, function(v) GPS().iconStack = v and true or false end)
  header(L["What the map shows"])
  -- (1.4.16: each map window's own layers; the switches below change the one picked, O.layerWindow)
  Dropdown(L["Map layers of"], {
    { value = "map", text = L["GPS map"] },
    { value = "extra", text = L["Extra map window"] },
    { value = "minimap", text = L["Minimap"] },
  }, function() return O.layerWindow end, function(v) O.layerWindow = v or "map" end)
  note(L["Each map window keeps its own layers: the GPS map (its window and in the world map), the extra map window and the minimap. These change the one picked; its map menu's Map Layers changes its own."])
  note(L["Map style and layers: the round button at the map's bottom-left."])
  note(L["Double-click one to add it as a stop."])
  -- (1.4.2: the map's layers one by one, also the Map Layers button's menu, GPSFrame's G.MAP_LAYERS; these four had no
  -- switch before)
  Key("layerRoute")
  check(L["Route line"], L["The route's line on the map. Off: you're still routed and the directions go on as ever; the line just isn't drawn."],
    function() return LGPS().layerRoute ~= false end, function(v) LGPS().layerRoute = v end)
  Key("layerStops")
  check(L["Stops and destination"], L["The markers of your stops and destination on the map."],
    function() return LGPS().layerStops ~= false end, function(v) LGPS().layerStops = v end)
  Key("layerQuests")
  check(L["Quests"], L["Your quests' objectives and turn-ins."],
    function() return LGPS().layerQuests end, function(v) LGPS().layerQuests = v end)
  Key("layerQuestAreas")
  check(L["Quest areas on the map"], L["Outlines of your quests' objective areas, like on the minimap. Hover one to see the quest's objectives."],
    function() return LGPS().layerQuestAreas end, function(v) LGPS().layerQuestAreas = v end,
    function() return LGPS().layerQuests and true or false end, INDENT)
  -- (1.4.15, Kooki3z: our "?" shown with Questie installed or not; "auto" reads as on without Questie, Layers'
  -- Lay.TurnInsSet; a click makes it the player's own)
  Key("layerQuestTurnins")
  check(L["Quest turn-ins (?)"], L["The \"?\" over the NPC a finished quest goes back to, on the map and the minimap. Off by default with Questie installed (it shows its own); turned on, ours show with Questie too."],
    function() return ns.Layers and ns.Layers.TurnInsSet and ns.Layers.TurnInsSet(LGPS()) or false end,
    function(v) LGPS().layerQuestTurnins = v and true or false end,
    function() return LGPS().layerQuests and true or false end, INDENT)
  Key("layerQuestAreasMinimap")
  check(L["Quest areas on the minimap"], L["Our outlines of your quests' objective areas on the GPS map as your minimap. Off: the game's own quest areas there instead."],
    -- (1.4.16: the minimap's own Quest areas layer, whichever window is picked above; the old key kept the same)
    function() return ns.LayerView(GPS(), "minimap").layerQuestAreas and true or false end, function(v)
      GPS().layerQuestAreasMinimap = v and true or false -- (the minimap's Quest areas: Core.lua's ns.LAYER_ALIAS)
    end,
    function() return LGPS().layerQuests and true or false end, INDENT) -- (gray under the Quests box above it)
  -- (item 202, Kooki3z 2026-12-01: one quest's area off or on by Shift-clicking its objective icon)
  Key("questAreaShiftClick")
  check(L["Shift-click a quest icon to hide its area"], L["Shift-click a quest's objective icon on the map to hide that quest's area, and again to show it. Other quests' areas stay as they are. While hidden, that area no longer counts: routes go on as if you weren't in it."],
    function() return GPS().questAreaShiftClick ~= false end, function(v)
      GPS().questAreaShiftClick = v
      if ns.Layers then ns.Layers.version = ns.Layers.version + 1 end
    end,
    function() return LGPS().layerQuests and true or false end, INDENT)
  -- (1.4.13, Kooki3z: "add option to change the opacity settings in AzerothGPS for the quest areas too": the areas'
  -- insides we draw, percent opaque; GPSFrame's G.QuestAreaFillAlpha. Drawn again at the areas' next look, no frame work)
  local QF = ns.GPS.QUEST_FILL_RANGE
  Key("questAreaFillOpacity")
  slider(L["Quest area fill opacity"], QF[1], QF[2], QF[3], "%d%%",
    function() return ns.GPS.QuestAreaFillPct() end, function(v) GPS().questAreaFillOpacity = v end,
    -- (grayed while Colorized Quest Areas is on: it draws the areas, its own Fill opacity is theirs; Layers.CQA)
    function() return LGPS().layerQuests and not (ns.Layers and ns.Layers.CQA and ns.Layers.CQA()) and true or false end,
    L["How solid the inside of each quest area is on the map, the minimap square and the game's world map. The outlines stay as they are. With Colorized Quest Areas on, it draws the quest areas and controls their opacity: this is grayed out then, use its own Fill opacity."])
  Key("poiTaxi")
  check(L["Flight masters"], L["Green: known. Gray: not learned. Yellow: open a flight map once so the addon can tell."],
    function() return LGPS().poiTaxi end, function(v) LGPS().poiTaxi = v end)
  -- (1.4.8, Kooki3z: "adjust their size, as well as the size of the flight master icons": percent of their usual size,
  -- on top of Icon size; GPSFrame's G.IconPct, G.PoiSizePct)
  local PCT = ns.GPS.ICON_PCT_RANGE
  Key("taxiIconSize")
  slider(L["Flight master icon size"], PCT[1], PCT[2], PCT[3], "%d%%",
    function() return ns.GPS.IconPct("taxiIconSize") end, function(v) GPS().taxiIconSize = v end,
    function() return LGPS().poiTaxi and true or false end,
    L["The flight masters' icons' size on the map, in the GPS window and in the game's world map, against their usual size."])
  Key("poiPoi")
  check(L["Points of interest"], L["Places marked on the world map."],
    function() return LGPS().poiPoi end, function(v) LGPS().poiPoi = v end)
  -- (1.4.8, Kooki3z: "toggle the tower icons that mark cities on the map and adjust their size"; GPSFrame's POI kind 5,
  -- Map Layers' City icons too)
  Key("layerCityIcons")
  check(L["Show city icons"], L["The tower icons that mark the capitals on the map. Click one to show the city."],
    function() return LGPS().layerCityIcons ~= false end, function(v) LGPS().layerCityIcons = v end)
  Key("cityIconSize")
  slider(L["City icon size"], PCT[1], PCT[2], PCT[3], "%d%%",
    function() return ns.GPS.IconPct("cityIconSize") end, function(v) GPS().cityIconSize = v end,
    function() return LGPS().layerCityIcons ~= false end,
    L["The city icons' size on the map, in the GPS window and in the game's world map, against their usual size."])
  Key("layerDocks")
  check(L["Boats, zeppelins and the tram"], L["Their docks on the map, with the next departure. Double-click one for a stop there."],
    function() return LGPS().layerDocks ~= false end, function(v) LGPS().layerDocks = v end)
  Key("poiLabels")
  check(L["Place names"], L["Town and area names, when zoomed in."],
    function() return LGPS().poiLabels end, function(v) LGPS().poiLabels = v end)
  -- (1.2.0: only on the Quick buttons page's "On" column before)
  Key("layerCity")
  check(L["City locations"], L["Places guards pointed out to you (trainers, bank, ...), for all your characters."],
    function() return LGPS().layerCity ~= false end, function(v) LGPS().layerCity = v end)
  Key("layerNpcs")
  check(L["NPCs in buildings"], L["Trainers, vendors and other NPCs drawn in a building's inside map when you zoom in on it."],
    function() return LGPS().layerNpcs ~= false end, function(v) LGPS().layerNpcs = v end)
  -- (1.4.11, item 273, Kooki3z 2026-12-10: "add mailbox locations"; Layers' Lay.Mailboxes, off by default)
  Key("layerMailboxes")
  check(L["Mailboxes"], L["Mailboxes on the map and the minimap. Double-click one for a stop there, or search for a mailbox to go to the nearest."],
    function() return LGPS().layerMailboxes == true end, function(v) LGPS().layerMailboxes = v and true or false end)
  Key("layerInstances")
  check(L["Dungeons and raids"], L["Their entrances, on every map style. Click one for its map, with its bosses in the usual order; right-click goes back out."],
    function() return LGPS().layerInstances ~= false end, function(v) LGPS().layerInstances = v end)
  Key("layerCaves")
  check(L["Cave entrances"], L["The ways into caves and mines (not on a continent's map). Double-click one for a stop there."],
    function() return LGPS().layerCaves ~= false end, function(v) LGPS().layerCaves = v end)
  Key("layerHerbs")
  check(L["Herbs"], L["Herbs you've gathered, hovered on the game minimap, right-clicked (without Herbalism) or imported. Saved for all your characters. A farming area (map menu) uses the kinds shown."],
    function() return LGPS().layerHerbs ~= false end, function(v) LGPS().layerHerbs = v end)
  -- (1.4.8, Kooki3z 2026-12-05: the herb and ore icons fainter, percent opaque; GPSFrame's G.NodeAlpha)
  local NA = ns.GPS.NODE_ALPHA_RANGE
  Key("herbIconOpacity")
  slider(L["Herb icon opacity"], NA[1], NA[2], NA[3], "%d%%",
    function() return ns.GPS.NodeAlphaPct("herbIconOpacity") end, function(v) GPS().herbIconOpacity = v end,
    function() return LGPS().layerHerbs ~= false end,
    L["How solid the herb icons are on the map, in the GPS window and in the game's world map. Lower it to see the map through them."])
  Key("layerOre")
  check(L["Ore"], L["Mining nodes you've gathered, hovered on the game minimap, right-clicked (without Mining) or imported. Saved for all your characters. A farming area (map menu) uses the kinds shown."],
    function() return LGPS().layerOre ~= false end, function(v) LGPS().layerOre = v end)
  Key("oreIconOpacity")
  slider(L["Ore icon opacity"], NA[1], NA[2], NA[3], "%d%%",
    function() return ns.GPS.NodeAlphaPct("oreIconOpacity") end, function(v) GPS().oreIconOpacity = v end,
    function() return LGPS().layerOre ~= false end,
    L["How solid the ore icons are on the map, in the GPS window and in the game's world map. Lower it to see the map through them."])
  -- (1.4.9, Kooki3z 2026-12-06: a farming loop passes by the nodes reached in the last 10 minutes; Nav's
  -- N.FarmSkipCooling. Turned on mid-loop: on from the next node ready at once)
  -- (1.4.10, item 246: how long is a choice, "Node respawn time" under it; the label says "recently")
  Key("farmNodeCooldown")
  check(L["Skip nodes reached recently"], L["Farming routes pass by herbs and ore you reached recently, while they respawn. Set how long under Node respawn time."],
    function() return GPS().farmNodeCooldown == true end,
    function(v)
      GPS().farmNodeCooldown = v
      if v then ns.Nav.FarmCooldownTurnedOn() end
    end)
  -- (1.4.10's farming rows held for 1.4.11 behind Core.lua's ns.FEATURE_FARMING: none while it's off)
  if ns.FEATURE_FARMING then
    Key("farmRespawnMin")
    local respawn = {}
    for _, m in ipairs(ns.Nav.FARM_RESPAWN_CHOICES) do
      respawn[#respawn + 1] = { value = m, text = Format(L["%d min"], m) }
    end
    Dropdown(L["Node respawn time"], respawn, function() return ns.Nav.FarmRespawnMin() end,
      function(v)
        GPS().farmRespawnMin = v
        ns.Nav.FarmCooldownTurnedOn() -- (shorter: a node may be ready now; longer: one may be cooling again)
      end, function() return GPS().farmNodeCooldown == true end)
    note(L["How long a farming route passes by a node you reached, while Skip nodes reached recently is on."])
    -- (1.4.10, item 246: while a farming loop runs, only its nodes on the map; Nav's N.LoopNodeKeys)
    Key("farmLoopNodesOnly")
    check(L["Only the loop's nodes while farming"], L["While a farming route runs, the map shows only the herbs and ore it visits. The others come back when it ends."],
      function() return GPS().farmLoopNodesOnly ~= false end,
      function(v)
        GPS().farmLoopNodesOnly = v and true or false
        ns.Nav.FarmLoopNodesChanged()
      end)
    -- (1.4.10, item 246: the legs past the next few drawn too, faintly; GPSFrame's DrawLoopLegs)
    Key("farmWholeLoop")
    check(L["Show the whole farming loop"], L["Draws the whole loop of a farming route, the part past the next few stops fainter. Paths still being worked out show as faint dashes."],
      function() return GPS().farmWholeLoop ~= false end,
      function(v)
        GPS().farmWholeLoop = v and true or false
        if ns.GPS and ns.GPS.Redraw then pcall(ns.GPS.Redraw) end
      end)
  end
  -- (asked 2026-11-19: undo an import, GatherMate2's or a list's; asked first, O.AskRemoveUnconfirmed)
  do
    local tip = L["Removes the herbs and ore you imported (from GatherMate2 or a list) and haven't gathered yet. The ones you gathered stay. You're asked first."]
    AddText(group, tip)
    local rm = Button(page, L["Remove Unconfirmed Herbs and Ore"], 240, function() O.AskRemoveUnconfirmed() end)
    rm:SetScript("OnEnter", function(self)
      GameTooltip:SetOwner(self, "ANCHOR_RIGHT")
      GameTooltip:SetText(L["Remove Unconfirmed Herbs and Ore"], 1, 1, 1)
      GameTooltip:AddLine(tip, nil, nil, nil, true)
      GameTooltip:Show()
    end)
    rm:SetScript("OnLeave", GameTooltip_Hide)
    place(rm, 30, 4)
    O.removeUnconfirmedButton = rm -- (the tests)
    controls[#controls + 1] = function() rm:SetEnabled(ns.Layers.UnconfirmedCount() > 0) end
  end
  Key("showCustomPins")
  check(L["Pins"], L["Your pins (Shift + left-click on the map: Options > Tools) and the ones shared with everyone. Double-click one for a stop there; right-click to remove it."],
    function() return LGPS().showCustomPins ~= false end, function(v) LGPS().showCustomPins = v end)
  -- (asked 2026-11-09: OtherPins.lua)
  Key("otherAddonPins")
  check(L["Show other addons' map icons"], L["Icons other addons put on the game's world map (quest helpers, guides, waypoints) show on this map too, at the same places. Point at one for its own tooltip; double-click for a stop there."],
    function() return LGPS().otherAddonPins ~= false end, function(v) LGPS().otherAddonPins = v end)
  Key("showParty")
  check(L["Party members"], L["Your party's or raid's members, as round icons of their class in their class's color (their name when you point at one), where the game gives their position. They don't need AzerothGPS themselves."],
    function() return LGPS().showParty ~= false end, function(v) LGPS().showParty = v end)
  -- (asked 2026-11-14: "sliders for Map icons for how far out their icons are rendered like ore/herbs, city locations,
  -- custom pins, cave entrances, etc": GPSFrame's G.IconShown; yards at the reference size, the top notch always)
  do
    local G = ns.GPS
    local R = G.ICON_YD_RANGE
    local tip = L["Each kind's icons show while the map is zoomed in at least this close (the distance from its middle to its edge), on any map size and in the game's world map. Always: at every zoom."]
    header(L["How far out icons show"], tip, true)
    local function Yd(v) return v >= G.ICON_YD_ALWAYS and L["Always"] or ns.Nav.FormatDistance(v) end
    local function iconSlider(kind, label, set, on)
      Key(G.ICON_YD_KEYS[kind])
      slider(label, R[1], R[2], R[3], Yd, function() return G.IconYd(kind) end, set, on, tip)
    end
    iconSlider("quests", L["Quests"], function(v) GPS().iconYdQuests = v end, function() return LGPS().layerQuests and true or false end)
    iconSlider("taxi", L["Flight masters"], function(v) GPS().iconYdTaxi = v end, function() return LGPS().poiTaxi and true or false end)
    iconSlider("poi", L["Points of interest"], function(v) GPS().iconYdPoi = v end, function() return LGPS().poiPoi and true or false end)
    iconSlider("city", L["City locations"], function(v) GPS().iconYdCity = v end, function() return LGPS().layerCity ~= false end)
    iconSlider("instances", L["Dungeons and raids"], function(v) GPS().iconYdInstances = v end,
      function() return LGPS().layerInstances ~= false end)
    iconSlider("caves", L["Cave entrances"], function(v) GPS().iconYdCaves = v end, function() return LGPS().layerCaves ~= false end)
    iconSlider("mailboxes", L["Mailboxes"], function(v) GPS().iconYdMailboxes = v end,
      function() return LGPS().layerMailboxes == true end)
    iconSlider("herbs", L["Herbs"], function(v) GPS().iconYdHerbs = v end, function() return LGPS().layerHerbs ~= false end)
    iconSlider("ore", L["Ore"], function(v) GPS().iconYdOre = v end, function() return LGPS().layerOre ~= false end)
    iconSlider("pins", L["Pins"], function(v) GPS().iconYdPins = v end, function() return LGPS().showCustomPins ~= false end)
    local reset = Button(page, L["Reset to defaults"], 140, function()
      for _, k in pairs(G.ICON_YD_KEYS) do GPS()[k] = ns.DEFAULTS.gps[k] end
    end)
    place(reset, 30, 4)
    O.iconYdReset = reset -- (the tests)
    controls[#controls + 1] = function()
      local moved = false
      for _, k in pairs(G.ICON_YD_KEYS) do moved = moved or (GPS()[k] ~= nil and GPS()[k] ~= ns.DEFAULTS.gps[k]) end
      reset:SetEnabled(moved)
    end
  end

  -- (asked 2026-11-12: these came before the GPS map could take the minimap's place, "clarify those are for the game's
  -- minimap not ours when it is shown": with it there, the route and icons are the square's own, and the game's
  -- minimap standing in (dungeons) gets the route and icons whatever these say; the button goes round the square)
  ---------------------------------------------------------------- Minimap
  -- (everything about the game's minimap: the GPS map in its place, 1.2.0, asked 2026-11-08, GPSFrame's G.MinimapMode;
  -- and what AzerothGPS puts on the game's own)
  -- (a page of its own again, 2026-11-19: Map and Map icons were each over two screens with these on them)
  Page(L["Minimap"], nil, "Minimap")
  header(L["The GPS map as your minimap"])
  local function Replacing() return GPS().replaceMinimap == true end
  Key("replaceMinimap")
  check(L["Replace the minimap with the GPS map"], L["The GPS map takes the minimap's place in its corner, a square with the minimap's own icons on it (herbs and ore you track, mailboxes, party members, quests). It follows the minimap's zoom and turn. Changed in combat, it waits until the fight ends."],
    Replacing, function(v) GPS().replaceMinimap = v end)
  O.minimapPictures = pictures({ "gameMinimap", L["The game's minimap"] }, { "gpsMinimap", L["GPS minimap"] },
    Replacing, function(v) GPS().replaceMinimap = v end)
  Key("replaceMinimapSize")
  Choice(L["Minimap size"], {
    { value = "small", text = L["Small"] },
    { value = "medium", text = L["Medium"] },
    { value = "large", text = L["Large"] },
  }, function() return GPS().replaceMinimapSize or "small" end, function(v)
    GPS().replaceMinimapSize = v
    ns.GPS.SquareSizePicked() -- (under another UI's minimap too: GPSFrame's G.SquareFitSide)
  end, function() return Replacing() and ns.GPS.SquareSizeOwner() == nil end, INDENT)
  -- (gray under DaylightUI's minimap, with a note: the square is its map's size there, centered on it, whatever is
  -- picked; the player's own pick kept for without it. A player's report 2026-12-16, GPSFrame's G.SquareFitSide)
  local sizeNote
  sizeNote = note(Format(L["Matches %s's minimap size while it's in use."], "DaylightUI"), function()
    local ui = ns.GPS.SquareSizeOwner()
    if ui and sizeNote then sizeNote:SetText(Format(L["Matches %s's minimap size while it's in use."], ui)) end
    return ui ~= nil and Replacing()
  end)
  -- (Kooki3z 2026-11-26 for 1.4.1: the square without its border; GPSFrame's G.SquareHidesBorder)
  Key("replaceMinimapNoBorder")
  check(L["Hide the minimap square's border"], L["Only the map shows in the minimap corner, with no metal border around it. The map keeps its size and place. The GPS map opened out of it keeps its usual border."],
    -- (always off under DaylightUI's or EllesmereUI's minimap, grayed with a note: theirs is the border; the player's
    -- own setting untouched meanwhile, GPSFrame's G.SquareHidesBorder)
    function() return ns.GPS.SquareHidesBorder() end, function(v) GPS().replaceMinimapNoBorder = v end,
    function() return Replacing() and ns.GPS.SupportedMinimapUI() == nil end, INDENT)
  local borderNote
  borderNote = note(Format(L["Off while %s's minimap is in use."], "DaylightUI"), function()
    local ui = ns.GPS.SupportedMinimapUI()
    if ui and borderNote then borderNote:SetText(Format(L["Off while %s's minimap is in use."], ui)) end
    return ui ~= nil and Replacing()
  end)
  -- (Kooki3z 2026-11-27 for 1.4.2: "add option to hide minimap logo button"; GPSFrame's G.SquareLogoShown)
  Key("replaceMinimapLogo")
  check(L["Show the AzerothGPS logo on the minimap"], L["The logo button in the minimap square's corner: click it to open the GPS map, right-click for options. Off: open the map with your Show/Hide GPS key or /agps show, and the options with /agps."],
    function() return GPS().replaceMinimapLogo ~= false end, function(v) GPS().replaceMinimapLogo = v and true or false end,
    Replacing, INDENT)
  -- (Kooki3z 2026-11-27 for 1.4.2: "make the AzerothGPS logo on the minimap movable around the minimap like the buttons
  -- do", "locked by default"; GPSFrame's G.LogoDragStart)
  Key("replaceMinimapLogoUnlocked")
  check(L["Unlock the minimap logo"], L["Drag the logo along the minimap's edge to move it. It stays where you drop it. Lock it again to keep it in place."],
    function() return GPS().replaceMinimapLogoUnlocked == true end,
    function(v) GPS().replaceMinimapLogoUnlocked = v and true or false end,
    function() return Replacing() and GPS().replaceMinimapLogo ~= false end, INDENT)
  -- (Kooki3z 2026-11-28: its original spot over the corner, on by default, unticked by a drag, gray while unlocked;
  -- GPSFrame's G.LogoKept)
  Key("replaceMinimapLogoKeep")
  check(L["Keep the logo in its original spot"], L["The logo sits over the minimap's bottom-left corner. Dragging it while it's unlocked unticks this; lock it, then tick this to put it back."],
    function() return ns.GPS.LogoKept() end,
    function(v) GPS().replaceMinimapLogoKeep = v and true or false end,
    -- (gray while unlocked, and under DaylightUI's or EllesmereUI's minimap, off there with a note: Kooki3z 2026-11-28)
    function() return Replacing() and GPS().replaceMinimapLogo ~= false and GPS().replaceMinimapLogoUnlocked ~= true
      and ns.GPS.SupportedMinimapUI() == nil end,
    INDENT)
  local keepNote
  keepNote = note(Format(L["Off while %s's minimap is in use."], "DaylightUI"), function()
    local ui = ns.GPS.SupportedMinimapUI()
    if ui and keepNote then keepNote:SetText(Format(L["Off while %s's minimap is in use."], ui)) end
    return ui ~= nil and Replacing() and GPS().replaceMinimapLogo ~= false
  end)
  -- (asked 2026-11-17: "add option to not show the route on our minimap replacement"; GPSFrame's G.SquareHidesRoute)
  Key("replaceMinimapRoute")
  check(L["Route on the minimap square"], L["Your route's line on the GPS map in the minimap corner. Off: only the stops' markers there. The GPS map opened out of it, and the one in the world map, still show the route."],
    function() return GPS().replaceMinimapRoute ~= false end, function(v) GPS().replaceMinimapRoute = v end, Replacing, INDENT)
  -- (asked 2026-11-18 for 1.3.9: "(enabled by default) I'd like the unpause button to also show in the minimap glowing
  -- here", by the logo; GPSFrame's G.PlaceMinimapResume)
  Key("replaceMinimapResume")
  check(L["Show a Resume button on the minimap square while paused"], L["While routing is paused, a glowing Resume Routing button shows next to the logo in the minimap square's corner. Click it to resume."],
    function() return GPS().replaceMinimapResume ~= false end, function(v)
      GPS().replaceMinimapResume = v and true or false
      if ns.GPS and ns.GPS.RefreshMinimapResume then ns.GPS.RefreshMinimapResume() end
    end, Replacing, INDENT)
  -- (asked 2026-11-15: the square left as it is while the map is open out of it, both shown)
  Key("replaceMinimapKeepSquare")
  check(L["Keep the minimap while the map is open"], L["The opened GPS map grows out of the minimap corner while the minimap stays as it is, so both show. Off: the game's own minimap goes back to its usual place and shape while the GPS map is open."],
    function() return GPS().replaceMinimapKeepSquare ~= false end, function(v) GPS().replaceMinimapKeepSquare = v end,
    Replacing, INDENT)
  -- (asked 2026-11-09: the map opened from the square goes back by itself as you move, or as a fight starts)
  Key("replaceMinimapCollapseOnMove")
  check(L["Back to the minimap when you move"], L["The opened GPS map goes back to the minimap corner as soon as you start moving."],
    function() return GPS().replaceMinimapCollapseOnMove == true end, function(v) GPS().replaceMinimapCollapseOnMove = v end,
    Replacing, INDENT)
  Key("replaceMinimapCollapseOnCombat")
  check(L["Back to the minimap when combat starts"], L["The opened GPS map goes back to the minimap corner as soon as a fight starts."],
    function() return GPS().replaceMinimapCollapseOnCombat == true end, function(v) GPS().replaceMinimapCollapseOnCombat = v end,
    Replacing, INDENT)
  -- (asked 2026-11-11: how long the opened map waits, or never)
  Key("replaceMinimapIdle")
  slider(L["Back to the minimap after"], 0, 60, 1,
    function(v) return v <= 0 and L["Never"] or Format(L["%d s"], v) end,
    function() return tonumber(GPS().replaceMinimapIdle) or 5 end,
    function(v) GPS().replaceMinimapIdle = math.floor(v + 0.5) end, Replacing,
    L["How long the opened GPS map waits, with nothing done on it, before it goes back to the minimap corner. Never: it stays open until you send it back."])
  header(L["The game's own minimap"], L["For the game's own minimap. With the GPS map in its place, only the minimap button is used: the GPS map shows your route and its icons itself."])
  Key("minimap.hide")
  check(L["Minimap button"], L["The AzerothGPS button on the game's minimap. Without it, /agps opens this window."],
    function() return not ns.settings.minimap.hide end, function(v) ns.settings.minimap.hide = not v end)
  -- (asked 2026-10-06)
  Key("minimapRoute")
  check(L["Route on the minimap"], L["Your route on the game's minimap too, around you, and the next stop's marker (on the minimap's edge while it's further). It's drawn again only when something on it changes."],
    function() return GPS().minimapRoute ~= false end, function(v) GPS().minimapRoute = v end, NotReplacing)
  Key("minimapIcons")
  check(L["Icons on the minimap"], L["The map's icons on the game's minimap too: your pins, the herbs and ore you know, city places, party members, docks and entrances, each when it's shown on the map. Off by default."],
    function() return GPS().minimapIcons == true end, function(v) GPS().minimapIcons = v end, NotReplacing)
  -- (a bug report, 2026-10-30: EllesmereUI's square minimap, the route cut off at a circle)
  Key("minimapShape")
  Choice(L["Minimap shape"], {
    { value = "auto", text = L["Automatic"], tip = L["What your minimap addon says, or the shape it gives the minimap."] },
    { value = "round", text = L["Round"] },
    { value = "square", text = L["Square"] },
  }, function() return GPS().minimapShape or "auto" end, function(v) GPS().minimapShape = v end, NotReplacing)

  ---------------------------------------------------------------- Map window
  -- (where the window is, its size and frame, and its own looks, asked 2026-11-04: Looks.lua)
  Page(L["GPS Map"], nil, "Window")
  local LK = ns.Looks
  local function Tints(first)
    local out = first
    for _, t in ipairs(LK.TINTS) do out[#out + 1] = { value = t.key, text = t.name, tip = t.tip } end
    return out
  end
  -- (off by itself under DaylightUI or EllesmereUI until set here, GPSFrame's G.WindowFramed)
  local function Framed() return ns.GPS.WindowFramed() end
  header(L["Position and size"])
  Key("locked")
  check(L["Lock map position"], L["Locks the map in place. Unlocked: drag the window frame's title bar (or the Move tab without the frame, or Shift+drag the map) to move it."],
    function() return GPS().locked end, function(v) GPS().locked = v end)
  local sizeWarn
  local function SizeWarn(text)
    sizeWarn:SetText("|cffff4040" .. text .. "|r")
    local shown = sizeWarn:GetText()
    C_Timer.After(6, function() if sizeWarn:GetText() == shown then sizeWarn:SetText("") end end)
  end
  -- (the sliders show the map as it shows: G.MapSize keeps a saved size between the quick buttons' need and the screen)
  Key("size")
  local sizeSlider = slider(L["Size"], 120, 800, 10, "%d", function() return select(2, ns.GPS.MapSize(nil, true)) end, function(v)
    local nv = ns.GPS.ClampSize and ns.GPS.ClampSize(v, true) or v -- not too small for the quick buttons
    GPS().size = nv -- (any shape: the height; the width has its own slider)
    if nv > v then
      SizeWarn(string.format(L["Can't be smaller than %d with your quick buttons: move some to the menu or hide them (Quick buttons page)."], nv))
    end
  end, nil, L["The map's size on the screen. Dragging the map's bottom-right corner sets it too."])
  -- (up to the screen, less the title bar: a 4K one's whole height too, not 800)
  table.insert(controls, #controls, function() sizeSlider.slider:SetMinMaxValues(120, ns.GPS.SizeMax()) end)
  -- With "Any shape" on (asked 2026-10-04): "Size" splits in two, the height and beside it the width, each set by hand.
  Key("width")
  local widthSlider = Slider(page, L["Width"], 120, 800, 10, "%d",
    function() return (ns.GPS.MapSize(nil, true)) end,
    function(v)
      if not ns.GPS.FreeSize() then return end
      v = math.min(ns.GPS.WidthMax(), v)
      local nv = ns.GPS.ClampWidth and ns.GPS.ClampWidth(v, true) or v -- not too narrow for the buttons going right
      GPS().width = nv
      if nv > v then
        SizeWarn(string.format(L["Can't be narrower than %d with your quick buttons going right: put some going up or hide them (Quick buttons page)."], nv))
      end
    end)
  widthSlider:SetPoint("TOPLEFT", sizeSlider, "TOPRIGHT", 20, 0)
  also(widthSlider) -- (the search: beside the size's slider, with it)
  if lastRow then AddText(lastRow.group, L["Width"]) end
  table.insert(controls, #controls, function() widthSlider.slider:SetMinMaxValues(120, ns.GPS.WidthMax()) end)
  controls[#controls + 1] = function()
    local free = ns.GPS.FreeSize()
    sizeSlider:SetWidth(free and 190 or 260)
    sizeSlider.title:SetText(free and L["Height"] or L["Size"])
    widthSlider:SetWidth(190)
    widthSlider:SetShown(free)
  end
  sizeWarn = page:CreateFontString(nil, "ARTWORK", "GameFontNormalSmall")
  sizeWarn:SetWidth(PAGE_W - 60)
  sizeWarn:SetJustifyH("LEFT")
  place(sizeWarn, 26, 4)
  -- (on by default, asked 2026-10-03; off while the map's position is locked, back on when it's unlocked)
  Key("lockSize")
  check(L["Resize from the corner"], L["Drag the map window's bottom-right corner to resize it (on by default). While Lock map position is on, the corner doesn't resize; unlock the map and it does again. Off: the size only changes with the slider above."],
    function() return GPS().lockSize == false end, function(v) GPS().lockSize = not v end,
    function() return not GPS().locked end)
  -- (asked 2026-10-04: "make square default and have a check box ... to freely size the map however")
  Key("freeSize")
  check(L["Any shape"], L["Dragging the corner sets the map's width and height separately, to any shape (a wide map on a wide or 4K screen, say). Off: the map stays square."],
    function() return GPS().freeSize ~= false end, function(v)
      GPS().freeSize = v and true or false
      GPS().width = v and GPS().size or nil -- (on: from square; off: square again at its height)
    end, function() return not GPS().locked and GPS().lockSize == false end, INDENT)
  -- (asked 2026-10-04: with it on, a note that the corner on the map sizes it too, while the map isn't locked)
  local anyNote = page:CreateFontString(nil, "ARTWORK", "GameFontDisableSmall")
  anyNote:SetWidth(PAGE_W - 90)
  anyNote:SetJustifyH("LEFT")
  anyNote:SetText(L["While Lock map position is off, you can also drag the map's bottom-right corner to any width and height."])
  place(anyNote, 28, 46)
  controls[#controls + 1] = function() anyNote:SetShown(ns.GPS.FreeSize() == true) end
  -- (1.3.9, asked 2026-11-18: the route panel at the map's top, in its own window and in the game's world map alike:
  -- its width, its side, or detached in a window of its own; GPSFrame's G.PlaceNavPanel)
  header(L["Route panel"], L["The bar across the top of the map with the route's distance and times."])
  local function Attached() return GPS().navPanelDetached ~= true end
  Key("navPanelWidth")
  slider(L["Panel width"], ns.GPS.NAV_MIN_PCT, ns.GPS.NAV_MAX_PCT, 5, "%d%%",
    function() return ns.GPS.NavWidthPct() end, function(v) GPS().navPanelWidth = v end, Attached,
    L["How much of the map's width the panel takes. Dragging its edge on the map sets it too."])
  Key("navPanelAlign")
  Choice(L["Panel position"], {
    { value = "left", text = L["Left"] },
    { value = "center", text = L["Middle"] },
    { value = "right", text = L["Right"] },
  }, function() return ns.GPS.NavAlign() end, function(v) GPS().navPanelAlign = v end,
    function() return Attached() and ns.GPS.NavWidthPct() < ns.GPS.NAV_MAX_PCT end)
  Key("navPanelDetached")
  check(L["Detach the route panel"], L["Shows the panel in its own window you can drag anywhere and resize by its edge. It stays open while the map is closed or minimized (the world map too), as long as you have a route. The button on the panel detaches and attaches it too."],
    function() return GPS().navPanelDetached == true end, function(v) GPS().navPanelDetached = v and true or false end)
  -- (1.3.9, asked 2026-11-18: "for the detached route panel, add options to hide all buttons in it and set the opacity
  -- of the background": only while it's detached, gray else; G.NavBare, G.ApplyNavLook)
  local function Detached() return GPS().navPanelDetached == true end
  Key("navPanelHideButtons")
  check(L["Hide the buttons"], L["While the panel is detached, it shows only the route's text: no close, Attach, steps or other buttons. Drag it to move it, and right-click it to put it back on the map."],
    function() return GPS().navPanelHideButtons == true end, function(v) GPS().navPanelHideButtons = v and true or false end,
    Detached, 20)
  Key("navPanelAlpha")
  slider(L["Background opacity"], 0, 100, 5, "%d%%",
    function() return ns.GPS.NavAlphaPct() end, function(v) GPS().navPanelAlpha = v end, Detached,
    L["How dark the detached panel's background is. All the way down, only the text shows. The text always stays fully visible."])
  Key("navPanelWrap")
  check(L["Wrap the text"], L["While the panel is detached, a line too long for it goes on to the next line instead of being cut short with \"...\". Steps that don't fit still show as \"... N more steps\"."],
    function() return GPS().navPanelWrap == true end, function(v) GPS().navPanelWrap = v and true or false end,
    Detached, 20)
  Key("navPanelLocked")
  check(L["Lock the panel"], L["While the panel is detached, it stays where it is and ignores the mouse: clicks go through it to the game world, as with the locked directions text. Its use and target buttons still work. Turn this off to drag, resize, or click it again. The lock button on the panel locks it too."],
    function() return GPS().navPanelLocked == true end, function(v) GPS().navPanelLocked = v and true or false end,
    Detached, 20)
  header(L["Frame and buttons"], L["Other windows keep the game's own look."])
  Key("windowFrame")
  check(L["Window frame"], L["The game-style window frame around the map: title bar, logo and close button. Off: just the map."],
    Framed, function(v)
      GPS().windowFrame = v
      ns.GPS.WindowFramePicked()
    end)
  Key("windowTint")
  Dropdown(L["Frame color"], Tints({ { value = "default", text = L["AzerothGPS's own"] } }),
    function() return GPS().windowTint or "default" end, function(v) GPS().windowTint = v end, Framed)
  Key("windowClose")
  Dropdown(L["Close button (X)"], Tints({ { value = "buttons", text = L["Same as the buttons"] },
    { value = "default", text = L["The game's own"] }, { value = "frame", text = L["Match the frame"] } }),
    function() return GPS().windowClose or "buttons" end, function(v) GPS().windowClose = v end, Framed)
  Key("windowButtons")
  Dropdown(L["Buttons"], Tints({ { value = "default", text = L["The game's own"] },
    { value = "frame", text = L["Match the frame"], tip = L["The frame color's (above)."] } }),
    function() return GPS().windowButtons or "default" end, function(v) GPS().windowButtons = v end)
  header(L["Charm"], L["A legendary weapon hanging on a string from the AzerothGPS logo."])
  -- (one list: a charm another addon adds later goes on it, Looks.AddCharm)
  LK.charmOptions = { { value = "none", text = L["None"] } }
  for _, c in ipairs(LK.Charms()) do LK.charmOptions[#LK.charmOptions + 1] = { value = c.key, text = c.name, tip = c.tip } end
  local function Charmed() return LK.Charm(GPS().charm) and GPS().charm or "none" end
  Key("charm")
  Dropdown(L["Charm"], LK.charmOptions, Charmed, function(v) GPS().charm = v end, Framed)
  Key("charmSwing")
  check(L["Swings while you move"], L["Turning swings it out of the turn and the road jostles it; it twists on its string and settles when you stop. Off: it hangs still, facing you."],
    function() return GPS().charmSwing ~= false end, function(v) GPS().charmSwing = v end,
    function() return Framed() and Charmed() ~= "none" end, INDENT)
  header(L["Arrival celebration"], L["A little celebration over the map when you reach your trip's last stop."])
  local effects = {}
  for _, e in ipairs(LK.EFFECTS) do effects[#effects + 1] = { value = e.key, text = e.name } end
  effects[#effects + 1] = { value = "none", text = L["None"] }
  Key("arrivalEffect")
  Dropdown(L["Celebration"], effects, function() return GPS().arrivalEffect or "confetti" end,
    function(v) GPS().arrivalEffect = v end)
  place(Button(page, L["Try It"], 100, function()
    local e = GPS().arrivalEffect or "confetti"
    if e ~= "none" then LK.Play(e) end
  end), 30, 4)

  ---------------------------------------------------------------- Opacity and combat
  Page(L["Opacity"], nil, "Opacity")
  -- (asked 2026-11-12: "the opacity settings, turn with me, etc is for the GPS map only not if using the in game map":
  -- in the world map the map is that window's child, fading and hiding with it, GPSFrame's G.MapFades)
  header(L["Map"], L["For the GPS map's own window. In the game's world map, the map fades and hides with that window instead and always takes clicks (click-through still works for the direction arrow)."])
  Key("alpha")
  slider(L["Map opacity"], 5, 100, 5, "%d%%",
    function() return math.floor(GPS().alpha * 100 + 0.5) end, function(v) GPS().alpha = v / 100 end, OwnWindow,
    L["How solid the whole map window is: lower shows the game world through it."])
  Key("fadeMoving")
  check(L["Fade the map while moving"], L["While you move, the map fades to the opacity below, leaving the route, the stop markers and your arrow as they are. It comes back a moment after you stop, or right away when you point at the map."],
    function() return GPS().fadeMoving end, function(v) GPS().fadeMoving = v end, OwnWindow)
  Key("movingAlpha")
  slider(L["Map opacity while moving"], 0, 100, 5, "%d%%",
    function() return math.floor((GPS().movingAlpha or 0.4) * 100 + 0.5) end, function(v) GPS().movingAlpha = v / 100 end,
    function() return GPS().fadeMoving and OwnWindow() end)
  header(L["In combat"])
  Key("combatHideMap")
  check(L["Hide the map"], L["Hidden while you're in combat, so nothing on it gets clicked by mistake mid-fight. It comes back when combat ends."],
    function() return GPS().combatHideMap end, function(v) GPS().combatHideMap = v end, OwnWindow)
  Key("combatAlpha")
  slider(L["Map opacity in combat"], 0, 100, 5, "%d%%",
    function() return math.floor((GPS().combatAlpha or GPS().alpha) * 100 + 0.5) end, function(v) GPS().combatAlpha = v / 100 end,
    function() return not GPS().combatHideMap and OwnWindow() end)
  Key("combatHideArrow")
  check(L["Hide the direction arrow"], L["Hidden while you're in combat. It comes back when combat ends."],
    function() return GPS().combatHideArrow end, function(v) GPS().combatHideArrow = v end)
  Key("arrowCombatAlpha")
  slider(L["Arrow opacity in combat"], 0, 100, 5, "%d%%",
    function() return math.floor((GPS().arrowCombatAlpha or 1) * 100 + 0.5) end, function(v) GPS().arrowCombatAlpha = v / 100 end,
    function() return not GPS().combatHideArrow end)
  header(L["Click-through"], L["Clicks go to the game world (targeting, the camera), not the map or arrow."])
  Key("clickThroughMoving")
  check(L["Click-through while moving"], L["While you move, the map and the direction arrow ignore the mouse, so a click there targets or turns the camera instead. They take clicks again a moment after you stop."],
    function() return GPS().clickThroughMoving end, function(v) GPS().clickThroughMoving = v end)
  Key("clickThroughCombat")
  check(L["Click-through in combat"], L["In combat, the map and the direction arrow ignore the mouse, so a click there targets or turns the camera instead."],
    function() return GPS().clickThroughCombat end, function(v) GPS().clickThroughCombat = v end)

  ---------------------------------------------------------------- Routing
  Page(L["Routing"], nil, "Routing")
  header(L["Ways to travel"])
  Key("useFlights")
  check(L["Use flight paths"], L["Routes take flights (connecting ones too) between the flight masters this character knows, when that's faster. The addon learns which ones you know from the flight map: open it once at any flight master."],
    function() return GPS().useFlights ~= false end, function(v)
      GPS().useFlights = v
      ns.Nav.OptionsChanged()
    end)
  -- (1.4.10, item 4, Kooki3z approved: a flight may be a few minutes slower than a long walk and still be taken; the
  -- times shown stay the way's own. Nav.FlyAllowance: never more than a quarter of the walk's time)
  Key("flyAllowance")
  slider(L["Fly instead of a long walk"], 0, ns.Nav.FLY_ALLOW_MAX, 1,
    function(v) return v <= 0 and L["Off"] or ns.Format(L["%d min"], v) end,
    function() return tonumber(GPS().flyAllowance) or 0 end, function(v)
      GPS().flyAllowance = v
      ns.Nav.OptionsChanged()
    end, function() return GPS().useFlights ~= false end,
    L["A flight is taken even when it's up to this many minutes slower than walking the whole way, for a long walk (at most a quarter of the walk's time). The times shown stay the real ones."])
  Key("flightMapRing")
  check(L["Ring the flight on the flight map"], L["When the route takes a flight, the flight master it flies to has a ring round it on the flight map, so you can click it straight away."],
    function() return GPS().flightMapRing ~= false end, function(v) GPS().flightMapRing = v end,
    function() return GPS().useFlights ~= false end, INDENT)
  Key("useHearthstone")
  check(L["Use hearthstone"], L["Routes may start with your Hearthstone (or a shaman's Astral Recall) when it's in your bags, off cooldown, and faster. Home is your inn's town; the exact spot is learned when you bind there or after your first hearth. The directions say when; click the button beside them to use it."],
    function() return GPS().useHearthstone ~= false end, function(v)
      GPS().useHearthstone = v
      ns.Nav.OptionsChanged()
    end)
  Key("useTeleports")
  check(L["Use class teleports and teleport items"], L["Routes may start with a mage's teleport (with a Rune of Teleportation, or without one when the game doesn't ask for it, as with the Legacy System's Reagent Economy), Teleport: Moonglade, or an engineer's Dimensional Ripper - Everlook or Ultrasafe Transporter: Gadgetzan (with the specialization it needs) when it's known or in your bags, off cooldown, and faster. Click the button beside the directions to use it."],
    function() return GPS().useTeleports ~= false end, function(v)
      GPS().useTeleports = v
      ns.Nav.OptionsChanged()
    end)
  -- (1.4.10, item 12: teleport items that get used up left out; Teleports.ITEMS' `charges`)
  Key("teleportsPermanentOnly")
  check(L["Permanent items only"], L["Routes leave out teleport items that get used up (ones with charges). Spells, the Hearthstone and teleport items you keep are still used."],
    function() return GPS().teleportsPermanentOnly == true end, function(v)
      GPS().teleportsPermanentOnly = v
      ns.Nav.OptionsChanged()
    end, function() return GPS().useTeleports ~= false end, INDENT)
  -- (item 109, SPF parity: a party mage's portals, off: the route then asks another player for something; Teleports.lua)
  Key("usePartyPortals")
  check(L["Use a party mage's portals"], L["Routes may start with a portal from a mage in your group who's standing near you, to your faction's cities their level allows (40, or 50 for Darnassus and Thunder Bluff), when that's faster. The directions say to ask them; they need a Rune of Portals."],
    function() return GPS().usePartyPortals == true end, function(v)
      GPS().usePartyPortals = v
      ns.Nav.OptionsChanged()
    end)
  -- (1.4.10, item 12: boats, zeppelins and the tram each on or off as a whole; Nav.RideKindOn. Each ride's own tick is in
  -- the list at the end of this page)
  Key("useBoats")
  check(L["Use boats"], L["Routes may take boats when that's faster. Unticked: no boat in any route. Single boats can be turned off in the list at the end of this page."],
    function() return GPS().useBoats ~= false end, function(v)
      GPS().useBoats = v
      ns.Nav.OptionsChanged()
    end)
  Key("useZeppelins")
  check(L["Use zeppelins"], L["Routes may take zeppelins when that's faster. Unticked: no zeppelin in any route. Single zeppelins can be turned off in the list at the end of this page."],
    function() return GPS().useZeppelins ~= false end, function(v)
      GPS().useZeppelins = v
      ns.Nav.OptionsChanged()
    end)
  Key("useTram")
  check(L["Use the Deeprun Tram"], L["Routes may take the Deeprun Tram when that's faster. Unticked: never."],
    function() return GPS().useTram ~= false end, function(v)
      GPS().useTram = v
      ns.Nav.OptionsChanged()
    end)
  Key("avoidHighZones")
  check(L["Avoid zones too high for your level"], L["Routes go around zones whose levels are red for your character (their lowest level more than 4 above yours) when there's another way, like the other faction's towns. The zones you start and end in don't count."],
    function() return GPS().avoidHighZones ~= false end, function(v) GPS().avoidHighZones = v ns.Nav.OptionsChanged() end)
  Key("avoidHostile")
  check(L["Avoid the other faction's towns"], L["Routes keep away from the other faction's guards (their towns and camps, and where their guards patrol), going around when there's a way. A stop inside one is still reached, the shortest way in."],
    function() return GPS().avoidHostile ~= false end, function(v)
      GPS().avoidHostile = v
      ns.Nav.OptionsChanged()
    end)
  -- (item 91, Kooki3z 2026-11-26: elite enemy areas, avoided as the guards are, on by default; the slider: from which
  -- level, relative to the player's, Router.EliteMin)
  Key("avoidElites")
  check(L["Avoid elite enemy areas"], L["Routes keep away from areas where elite enemies stand (gold on the map), going around when there's a reasonable way, like the other faction's towns. A stop inside one is still reached."],
    function() return GPS().avoidElites ~= false end, function(v)
      GPS().avoidElites = v
      ns.Nav.OptionsChanged()
    end)
  Key("eliteOffset")
  local eliteSlider = slider(L["Avoid elites this many levels relative to your level:"], ns.Router.ELITE_OFFSET_MIN,
    ns.Router.ELITE_OFFSET_MAX, 1, function(v) return string.format("%+d", v) end,
    function() return ns.Router.EliteOffset() end, function(v)
      GPS().eliteOffset = v
      ns.Nav.OptionsChanged()
    end, function() return GPS().avoidElites ~= false end,
    L["An area is avoided when its elites are at least your level plus this many: at -10, a level 45 character avoids elites of level 35 and up."])
  eliteSlider:SetWidth(330) -- (its long name and the value beside it)
  O.eliteSlider = eliteSlider
  -- (1.4.10, Track C item 17: the player's own no-go areas, drawn from the map menu's Draw a No-Go Area; NoGo.lua.
  -- Off: kept, drawn faint, not avoided. The button: every one removed, asked first)
  Key("avoidNoGo")
  check(L["Avoid my no-go areas"], L["Routes keep out of the areas you drew with Draw a No-Go Area in the map menu (on every character), going around them. A route still goes in when you or a stop are inside one. Right-click an area's edge on the map to remove it."],
    function() return GPS().avoidNoGo ~= false end, function(v)
      GPS().avoidNoGo = v
      if ns.NoGo then ns.NoGo.Changed() end
    end)
  do
    local rmTip = L["Removes every no-go area you drew. You're asked first."]
    local rm = Button(page, L["Remove All No-Go Areas"], 200, function() if ns.NoGo then ns.NoGo.AskClear() end end)
    rm:SetScript("OnEnter", function(self)
      GameTooltip:SetOwner(self, "ANCHOR_RIGHT")
      GameTooltip:SetText(L["Remove All No-Go Areas"], 1, 1, 1)
      GameTooltip:AddLine(rmTip, nil, nil, nil, true)
      GameTooltip:Show()
    end)
    rm:SetScript("OnLeave", GameTooltip_Hide)
    place(rm, 30, 4)
    O.removeNoGoButton = rm -- (the tests)
    controls[#controls + 1] = function() rm:SetEnabled(ns.db.noGo ~= nil and ns.db.noGo[1] ~= nil) end
  end
  -- (item 63c, Kooki3z 2026-11-24: the guard zones the route goes around, drawn; on by default. Item 98, 2026-11-25: every
  -- enemy zone in view, with or without a route, so not under "avoid" any more; the saved key kept. Item 91: the elite
  -- areas avoided too, gold)
  Key("showAvoided")
  check(L["Show enemy areas"], L["Red areas on the map where the other faction's guards stand, gold where elite enemies routes avoid are."],
    function() return FGPS().showAvoided ~= false end, function(v) FGPS().showAvoided = v end, nil, INDENT)
  -- (item 119, 1.4.2: the buildings' own grids, being tested in a few towns; BuildingGrid.lua)
  Key("buildingGrid")
  check(L["Building routing (test)"], L["Routes walk inside buildings on their own floors and stairs, in and out through their doors. Being tested in a few towns first: Brill, Goldshire, Kharanos, Sentinel Hill, Booty Bay, Lakeshire, Darkshire, Theramore, the Crossroads and Astranaar."],
    function() return GPS().buildingGrid ~= false end, function(v)
      GPS().buildingGrid = v
      ns.Nav.OptionsChanged()
    end)
  Key("allowSwim")
  check(L["Allow swimming"], L["Routes may swim across rivers, lakes and the sea near the shore when that's faster, timed at swimming speed. Swims show as a wavy line; right-click one to go round by land on that trip. Off: routes go round by land wherever there's a way (an island is still swum to)."],
    function() return GPS().allowSwim ~= false end, function(v)
      GPS().allowSwim = v
      ns.Nav.OptionsChanged()
    end)
  -- (item 109, SPF parity: water walking was always on; Nav.WaterFast)
  Key("useWaterWalking")
  check(L["Use water walking"], L["With Water Walking, Levitate, an Elixir of Water Walking or Aquatic Form known or in your bags (and its reagent, where the game asks for one), routes cross water as fast as land. Off: water is swum."],
    function() return GPS().useWaterWalking ~= false end, function(v)
      GPS().useWaterWalking = v
      ns.Nav.OptionsChanged()
    end)
  -- (asked 2026-11-04: how much the roads are kept; Router.RoadFactor)
  Key("roadTolerance")
  -- (item 61, Kooki3z read +10 as "most road": the name and its ends' labels say which way, the values as they were)
  local roadSlider = slider(L["Roads or shortcuts"], ns.Router.ROAD_TOLERANCE_MIN, ns.Router.ROAD_TOLERANCE_MAX, 1,
    function(v) return v == ns.DEFAULTS.gps.roadTolerance and string.format(L["%+d (as AzerothGPS chooses)"], v) or string.format("%+d", v) end,
    function() return GPS().roadTolerance or ns.DEFAULTS.gps.roadTolerance end, function(v)
      GPS().roadTolerance = v
      ns.Nav.OptionsChanged()
    end)
  -- (under the slider's two ends: which way is which; the old name still found by the search)
  O.roadSlider = roadSlider
  roadSlider.leftEnd = roadSlider:CreateFontString(nil, "ARTWORK", "GameFontDisableSmall")
  roadSlider.leftEnd:SetPoint("TOPLEFT", roadSlider.slider, "BOTTOMLEFT", 2, -1)
  roadSlider.leftEnd:SetText(L["Stick to roads"])
  roadSlider.rightEnd = roadSlider:CreateFontString(nil, "ARTWORK", "GameFontDisableSmall")
  roadSlider.rightEnd:SetPoint("TOPRIGHT", roadSlider.slider, "BOTTOMRIGHT", -2, -1)
  roadSlider.rightEnd:SetText(L["Cut across"])
  AddText(group, "road tolerance", L["Stick to roads"], L["Cut across"])
  note(L["Left: routes keep to the roads more. Right: they cut across open ground more; at the far right as if there were no roads."])
  header(L["Jumping"])
  -- (Kooki3z 2026-11-22: FallSpells.lua)
  Key("useClassSpells")
  check(L["Use class spells"], L["Spell jumping: with a spell or item that slows your fall ready (a mage's or priest's with its reagent in your bags, or without one when the game doesn't ask for it, your race's own, a parachute cloak), routes may jump down drops too high to survive without it, as many as your cooldowns and reagents allow on the trip. The step before says to cast it, and a button beside the directions casts it when you click it."],
    function() return GPS().useClassSpells ~= false end, function(v)
      GPS().useClassSpells = v
      if ns.FallSpells then ns.FallSpells.Refresh() end
      ns.Nav.OptionsChanged()
    end)
  -- (Kooki3z 2026-11-23: spell jumping with no height limit, nested under it, off by default)
  Key("expertJumper")
  check(L["Expert jumper"], L["Spell jumping off any ledge, however high: jump, fall, and cast your fall spell just before you land (the directions say when, and the button shows then). Casting it too early can run out before you land."] .. " " .. L["Can make routes take much longer to work out on long trips."],
    function() return GPS().expertJumper == true end, function(v)
      GPS().expertJumper = v and true or false
      if ns.FallSpells then ns.FallSpells.Refresh() end
      ns.Nav.OptionsChanged()
    end, function() return GPS().useClassSpells ~= false end, 20)
  -- (item 102, Kooki3z: immunities that survive the landing, an Expert jumper's, each its own option under it, off by
  -- default (item 125b; nil is off, FallSpells.RowAllowed); FallSpells.SPELLS' `immune` rows. Named as the game names the spell.)
  local function expertOn() return GPS().useClassSpells ~= false and GPS().expertJumper == true end
  local function immune(id, english)
    local name = ns.SpellName and ns.SpellName(id) or english
    if type(name) ~= "string" or name == "" then name = english end
    return name, Format(L["Expert jumper may jump off any ledge with %s ready: cast it just before you land and the fall does no harm."], name)
  end
  local function immuneChanged()
    if ns.FallSpells then ns.FallSpells.Refresh() end
    ns.Nav.OptionsChanged()
  end
  -- (item 125, Kooki3z 2026-11-27: "show only for their class": a toggle only for its own class, made only then, so the
  -- rows below close up; another class's keeps its saved value, and the router passes over spells not known anyway)
  local class = UnitClass and select(2, UnitClass("player"))
  if class == "PALADIN" then
    Key("jumpDivineShield")
    local dsName, dsTip = immune(642, "Divine Shield")
    check(dsName, dsTip, function() return GPS().jumpDivineShield == true end, function(v)
      GPS().jumpDivineShield = v and true or false
      immuneChanged()
    end, expertOn, 40)
    Key("jumpDivineProtection")
    local dpName, dpTip = immune(498, "Divine Protection")
    check(dpName, dpTip, function() return GPS().jumpDivineProtection == true end, function(v)
      GPS().jumpDivineProtection = v and true or false
      immuneChanged()
    end, expertOn, 40)
    Key("jumpBlessingOfProtection")
    local bopName, bopTip = immune(1022, "Blessing of Protection")
    check(bopName, bopTip .. " " .. L["Cast on yourself, whatever you have targeted."],
      function() return GPS().jumpBlessingOfProtection == true end, function(v)
        GPS().jumpBlessingOfProtection = v and true or false
        immuneChanged()
      end, expertOn, 40)
  end
  if class == "MAGE" then
    Key("jumpIceBlock")
    local ibName, ibTip = immune(11958, "Ice Block")
    check(ibName, ibTip .. " " .. L["Always cast in the air: it holds you in place."],
      function() return GPS().jumpIceBlock == true end, function(v)
        GPS().jumpIceBlock = v and true or false
        immuneChanged()
      end, expertOn, 40)
  end
  -- (Kooki3z 2026-11-23: the plain drop limit, Nav.PlainSafeDrop)
  Key("safeDropYd")
  slider(L["Safe drop"], ns.Nav.SAFE_DROP_MIN, ns.Nav.SAFE_DROP_MAX, 1, function(v) return ns.Nav.FormatDistance(v) end,
    function() return ns.Nav.SafeDropSetting() end, function(v)
      GPS().safeDropYd = v
      ns.Nav.OptionsChanged()
    end, nil, L["How far routes may drop without a fall spell. Above about 39 yd a fall can kill a low-level character."])
  -- (the grid system, CityGrid.lua and WorldGrid.lua: always on, no option since item 74, Kooki3z 2026-11-25: "it's much
  -- more reliable than the previous system". Core's load forces both settings on.)
  header(L["Trips with several stops"])
  Key("fastestOrder")
  check(L["Visit stops in the fastest order"], L["Routes with several stops visit them in the fastest order instead of the order you placed them. (Double-click the map to place stops.)"],
    function() return GPS().fastestOrder end, function(v)
      GPS().fastestOrder = v
      if v and #ns.Nav.stops > 1 and not ns.Nav.keepOrder and not ns.Nav.KeepCityOrder() then ns.Nav.OrderStops() end
    end)
  Key("cityKeepOrder")
  check(L["Except in cities"], L["Stops down in a city (Undercity) are visited in the order you placed them among themselves: how you want to go around a city is up to you. Stops outside the city still go in the fastest order. (A quest route is always put in the fastest order.)"],
    function() return GPS().cityKeepOrder ~= false end, function(v) GPS().cityKeepOrder = v end,
    function() return GPS().fastestOrder and true or false end, INDENT)
  -- (asked for 1.3.9: also the Import and Share window's box, Import.lua)
  Key("importKeepOrder")
  check(L["Imported routes in the listed order"], L["Stops you import (pasted in Import and Share, /way lines, or a route another player sends) are visited in the order they're listed, not the fastest order. Stops added to that route later go at the end."],
    function() return GPS().importKeepOrder and true or false end, function(v)
      GPS().importKeepOrder = v
      if ns.db then ns.db.importOrderTold = true end -- (chosen: Import.TellOrder not needed)
    end,
    function() return GPS().fastestOrder and true or false end, INDENT)
  Key("navCloseClears")
  check(L["X on the route panel cancels the route"], L["The X at the top right of the map's route panel (the steps) cancels the whole route. Off: it only closes the panel until the route changes, and the route goes on."],
    function() return GPS().navCloseClears end, function(v) GPS().navCloseClears = v end)
  -- (1.4.5, item 169, Kooki3z 2026-12-01: "add option for leveling guides to create stops up to 3 total"; 1 by default,
  -- item 170: the step you're on alone, as before. GuideAhead.lua)
  header(L["Leveling guides"])
  -- (1.4.10, issue #1157: which guide the route follows, one at a time; the map menu's guide buttons are the same
  -- choice. 1.4.11: worded as the setup's Leveling guides page, Kooki3z "wording here is confusing". Per character: GuidePicker.lua. The guides loaded as the window is made, and Off)
  Key("guidePick")
  do
    local GP = ns.GuidePicker
    local opts = {}
    for _, mod in ipairs(GP and GP.Loaded() or {}) do
      opts[#opts + 1] = { value = mod, text = GP.NAMES[mod],
        tip = Format(L["Each step of your %s guide gets a route as soon as you reach it. The other guides are turned off."], GP.NAMES[mod]) }
    end
    opts[#opts + 1] = { value = "off", text = L["Only when I click"],
      tip = L["Nothing routes on its own. Click a guide's button in the map menu (like RestedXP Route) to route its steps, and again to stop."] }
    Choice(L["Route follows this guide"], opts, function() return GP and GP.Get() or "off" end,
      function(v) if GP then GP.Set(v) end end)
  end
  Key("guideStepsAhead")
  Choice(L["Route this many guide steps ahead"], {
    { value = 1, text = L["1 (the step you're on)"] },
    { value = 2, text = "2" },
    { value = 3, text = "3" },
  }, function() return ns.GuideAhead and ns.GuideAhead.Count() or 1 end, function(v) GPS().guideStepsAhead = v end)
  note(L["RestedXP and Zygor: the guide's next steps with a place become stops after the one you're on, in the guide's order. OpenXP: the next step only. Polestar, Questify, FlowUp, Azeroth Pilot, Guidelime and Dugi share only the step you're on."])
  -- (2026-11-18: the Quest Route button's own options under its name, apart from the stops' order)
  header(L["Quest Route"])
  Key("questZoneOnly")
  check(L["Quest route: only this zone"], L["The Quest Route button takes only the quests whose objective or turn-in is in the zone you're in (a city counts as its zone). Off: every quest in your log, anywhere."],
    function() return GPS().questZoneOnly end, function(v)
      GPS().questZoneOnly = v
      QuestToggle("zone", v)
    end)
  Key("questTrackedOnly")
  check(L["Quest route: only tracked quests"], L["The Quest Route button takes only the quests you track: the ones Questie's tracker shows when it's on, else the ones ticked to track in the quest log. Off: every quest in your log."],
    function() return GPS().questTrackedOnly end, function(v)
      GPS().questTrackedOnly = v
      QuestToggle("tracked", v)
    end)
  -- (1.3.14, Kooki3z: the Quest Route button's right-click toggles, QuestWays.lua: this page is their home, the menu a
  -- second control; turn-ins only, objectives only and tracked quests only: one on at most, G.SetQuestToggle)
  Key("questTurninsOnly")
  check(L["Quest route: only turn-ins"], L["The Quest Route button takes only the finished quests' turn-ins. Turns off \"only objectives\" and \"only tracked quests\"."],
    function() return GPS().questTurninsOnly end, function(v)
      GPS().questTurninsOnly = v
      QuestToggle("turnins", v)
    end)
  Key("questObjectivesOnly")
  check(L["Quest route: only objectives"], L["The Quest Route button takes only your quests' objectives, no turn-ins. Turns off \"only turn-ins\" and \"only tracked quests\"."],
    function() return GPS().questObjectivesOnly end, function(v)
      GPS().questObjectivesOnly = v
      QuestToggle("objectives", v)
    end)
  -- (1.4.17, Kooki3z 2026-12-18: the quests you can pick up now, Questie's (QuestieData.lua's QZ.Available,
  -- Layers.PickupStops); one of the group above, G.SetQuestToggle. Grayed without Questie: never on, G.QuestWayWhyNot)
  Key("questIncludePickups")
  check(L["Include quests to pick up"], L["The Quest Route button also goes to the quest givers of quests you can pick up now, as Questie shows them: not done or in your log yet, for your faction, race and class, the quests before them done, and at your level (not gray). Each is a \"Pick up\" stop, done once you accept its quest. Only on your continent, the nearest few (with \"only this zone\", in this zone). Turns off \"only turn-ins\", \"only objectives\" and \"only tracked quests\". Needs Questie installed: it knows which quests you can pick up."],
    function() return ns.GPS.QuestToggleOn and ns.GPS.QuestToggleOn("pickups") end, function(v)
      GPS().questIncludePickups = (v and not ns.GPS.QuestWayWhyNot("pickups")) and true or false
      QuestToggle("pickups", v)
    end, function() return not (ns.GPS.QuestWayWhyNot and ns.GPS.QuestWayWhyNot("pickups")) end)
  -- (players' request relayed by Kooki3z 2026-11-21: "Be able to prioritize quests by level (i.e. prefer lower level or
  -- quests that are about to turn grey)": Nav.QuestBands, the stops in level bands, the fastest order within each)
  Key("questLevelOrder")
  Choice(L["Quest route: order by level"], {
    { value = "off", text = L["Off (the fastest order)"] },
    { value = "low", text = L["Lowest level first"],
      tip = L["The lowest level quests first, a few levels at a time, each few in the fastest order."] },
    -- (About to turn gray first: removed, item 197, Kooki3z 2026-12-01; a saved "gray" is "off" once, Core's InitDB)
  }, function() return GPS().questLevelOrder or "off" end, function(v)
    GPS().questLevelOrder = v
    if ns.GPS.RefreshQuestWays then ns.GPS.RefreshQuestWays() end
    if ns.Nav.OnQuestRoute() and #ns.Nav.stops > 1 and not ns.Nav.keepOrder then ns.Nav.OrderStops() end
  end)
  Key("questAutoReroute")
  check(L["Quest route: reroute by itself"], L["When you pick up or finish a quest on a quest route, the route is made again with it by itself, as clicking the pulsing Sprint icon in the directions does. Off: the icon pulses until you click it. (Either way, quests you left out stay out until you put them back.)"],
    function() return GPS().questAutoReroute end, function(v) GPS().questAutoReroute = v end)
  -- (1.4.16, Kooki3z 2026-12-17: "add toggles to include new quests and/or turn ins in the current quest route"; the
  -- Quest Route button's Objectives and Turn-ins menus are a second control, QuestWays.lua. Inside a Quest Route only:
  -- Nav.OnQuestPickedUp, Nav.CheckQuestsDone)
  Key("questAddNew")
  check(L["Add new quests to the current quest route"], L["While you're on a Quest Route, a quest you've just picked up has its objectives put into the route where they fit best, the rest of the route kept as it is (with \"Quest route: reroute by itself\" on, the whole route is made again instead). Off: the Sprint icon in the directions pulses until you click it. It never starts a Quest Route. For quests you haven't picked up yet: \"Include quests to pick up\"."],
    function() return GPS().questAddNew ~= false end, function(v)
      GPS().questAddNew = v
      QuestToggle("addNew", v)
    end)
  Key("questAddTurnins")
  check(L["Add turn-ins to the current quest route"], L["While you're on a Quest Route, a quest whose objectives you finish has its turn-in put into the route where it fits best, the rest of the route kept as it is (with \"Quest route: reroute by itself\" on, the whole route is made again instead). Off: the Sprint icon in the directions pulses until you click it. It never starts a Quest Route."],
    function() return GPS().questAddTurnins ~= false end, function(v)
      GPS().questAddTurnins = v
      QuestToggle("addTurnins", v)
    end)
  Key("questPickRoute")
  check(L["Quest route: the quest you pick"], L["Pick a quest in your quest log or in the objective tracker (click it to focus it) and the route goes to that quest's objectives and turn-in. Off: only the Quest Route button makes a quest route."],
    function() return GPS().questPickRoute end, function(v) GPS().questPickRoute = v end)
  -- The quests left out of quest routes (Leave Out on the group quest question, or a quest's stop removed; players'
  -- request relayed by Kooki3z 2026-11-21: they stay out until put back, Nav.QuestLeftOut), and Put Back All. One at a
  -- time: the Put Back beside each in the directions on a quest route.
  do
    local tip = L["Quests you left out (Leave Out when asked, or a quest's stop removed) stay out of every quest route until you put them back. One at a time: Put Back beside it in the directions on a quest route."]
    StartGroup("setting", L["Left out of quest routes"])
    AddText(group, tip)
    local list = page:CreateFontString(nil, "ARTWORK", "GameFontHighlightSmall")
    list:SetWidth(PAGE_W - 48)
    list:SetJustifyH("LEFT")
    list:SetWordWrap(true)
    list:SetHeight(40) -- (a long list cut short at three lines)
    place(list, 42, 4)
    local back = Button(page, L["Put Back All"], 140, function()
      ns.Nav.PutBackAllQuests()
      if ns.Nav.OnWholeQuestRoute() then ns.Nav.MarkQuestRouteStale() end -- (the Sprint icon pulses, or remade by itself)
    end)
    back:SetScript("OnEnter", function(self)
      GameTooltip:SetOwner(self, "ANCHOR_RIGHT")
      GameTooltip:SetText(L["Put Back All"], 1, 1, 1)
      GameTooltip:AddLine(tip, nil, nil, nil, true)
      GameTooltip:Show()
    end)
    back:SetScript("OnLeave", GameTooltip_Hide)
    place(back, 30, 4)
    O.questLeftOutText, O.questPutBackAll = list, back -- (the tests)
    controls[#controls + 1] = function()
      local names = {}
      for _, q in ipairs(ns.Nav.LeftOutQuests()) do names[#names + 1] = q.name end
      list:SetText(#names > 0 and Format(L["Left out of quest routes: %s"], table.concat(names, L[", "]))
        or L["No quests are left out of your quest routes."])
      back:SetEnabled(#names > 0)
    end
  end
  header(L["Waypoints and sharing"])
  Key("acceptWay")
  check(L["Accept TomTom /way commands"], L["/way lines typed or pasted in chat add stops to the route (several pasted lines at once become several stops). With TomTom installed, its waypoint is set too. Questie's \"Set TomTom Target\" adds a stop the same way. Without TomTom, addons and guides that set TomTom waypoints add stops too."],
    function() return GPS().acceptWay ~= false end, function(v) GPS().acceptWay = v end)
  Key("acceptMapPins")
  check(L["Map pin links add stops"], L["Clicking a map pin someone posted in chat (\"[Map Pin Location]\") adds a stop there. To share a spot yourself, Ctrl + left-click it on the map for the map pin (a diamond, the game's own waypoint), then Shift + left-click the pin; Ctrl + left-click it again removes it."],
    function() return GPS().acceptMapPins ~= false end, function(v) GPS().acceptMapPins = v end)
  Key("acceptShared")
  check(L["Accept routes shared by players"], L["Route links other AzerothGPS users post in chat (\"[AzerothGPS Route: 3 stops]\", from the Import and Share window) can be clicked to get their route. Nothing comes in unless you click one, and you're asked before it replaces yours."],
    function() return GPS().acceptShared ~= false end, function(v) GPS().acceptShared = v end)
  -- (issue #1017, 1.4.3: companions made for Shortest Path Forever's route API read ours; RouteApi.lua)
  Key("shareRouteSpf")
  check(L["Share my route with addons made for Shortest Path"], L["While Shortest Path Forever isn't loaded, addons that read its route (a second-screen map, for one) read your AzerothGPS route instead. They can only read it: nothing they do changes your route."],
    function() return GPS().shareRouteSpf ~= false end, function(v)
      GPS().shareRouteSpf = v
      if ns.RouteApi then ns.RouteApi.SyncStandIn() end
    end)
  place(Button(page, L["Import and Share..."], 200, function() ns.Import.Toggle() end), 30, 4)
  -- (asked 2026-10-03) each zeppelin, boat and the tram, on by default: unticked, never in a route (also: right-click
  -- its dock on the map). Only your faction's (Nav.TransportUsable). Last on the page: the list is long.
  header(L["Zeppelins, boats and the tram"], L["Unticked ones are never used in routes. Right-clicking a dock on the map does the same."], true)
  local function Town(name) return ((name or "?"):match("^[^,]+")) end
  for _, kind in ipairs({ { "zeppelin", L["Zeppelins"], L["Routes may take the zeppelin between %s and %s. Unticked: never."] },
    { "boat", L["Boats"], L["Routes may take the boat between %s and %s. Unticked: never."] },
    { "tram", L["The Deeprun Tram"], L["Routes may take the Deeprun Tram between %s and %s. Unticked: never."] } }) do
    local rows = {}
    for _, t in ipairs(ns.Transports or {}) do
      if t[8] == kind[1] and ns.Nav.TransportUsable(t) then rows[#rows + 1] = t end
      O.BuildBreathe(f)
    end
    if #rows > 0 then
      local sub = page:CreateFontString(nil, "ARTWORK", "GameFontHighlight")
      sub:SetText(kind[2])
      place(sub, 20, 4)
      table.sort(rows, function(a, b) return Town(a[9]) .. Town(a[10]) < Town(b[9]) .. Town(b[10]) end)
      for _, t in ipairs(rows) do
        local n1, n2 = ns.RideEndName(t, 1), ns.RideEndName(t, 2) -- (in the game's language)
        local label = Town(n1) .. " - " .. Town(n2)
        place(Checkbox(page, label, Format(kind[3], n1 or "?", n2 or "?"),
          function() return ns.Nav.RideAllowed(t) end, function(v) ns.Nav.SetRideAllowed(t, v) end,
          function() return ns.Nav.RideKindOn(t[8]) end), 26, 20)
      end
    end
  end

  ---------------------------------------------------------------- Directions
  ---------------------------------------------------------------- Routing: Shopping list
  -- (1.4.10, Kooki3z 2026-12-07: the shopping list, Shopping.lua: its settings and Edit List, built there with this
  -- window's own helpers; the last section of Routing since 2026-12-08, its own page before: O.PAGE_ALIASES)
  if ns.Shopping and ns.Shopping.BuildOptions then
    ns.Shopping.BuildOptions({ page = page, place = place, header = header, note = note, check = check, slider = slider,
      Key = Key, Button = Button, controls = controls, also = also, indent = INDENT, width = PAGE_W })
  end

  Page(L["Directions"], nil, "Directions")
  -- (the arrow and the directions text on or off each on its own, Kooki3z 2026-11-24; `arrow`, the window, either)
  local function ArrowOn() return GPS().arrow ~= false and GPS().arrowShown ~= false end
  local function DirOn() return GPS().arrow ~= false and GPS().dirShown ~= false end
  local function ArrowShown() return ArrowOn() end
  local function SyncArrow() GPS().arrow = GPS().arrowShown ~= false or GPS().dirShown ~= false end
  header(L["Quests"])
  -- Questing objective tracker, with the ! the arrow shows in a quest's area (on this page since 2026-10-16; at its top since 2026-11-15, asked)
  local qholder = CreateFrame("Frame", nil, page)
  qholder:SetSize(360, 24)
  StartGroup("setting", L["Questing objective tracker"])
  place(qholder, 24)
  local qmarker = qholder:CreateFontString(nil, "ARTWORK", "GameFontHighlight")
  qmarker:SetText("|cffffd100!|r")
  qmarker:SetPoint("LEFT", 12, 0)
  local qcb = CreateFrame("CheckButton", nil, qholder, "UICheckButtonTemplate")
  qcb:SetSize(20, 20)
  qcb:SetPoint("LEFT", qmarker, "RIGHT", 6, 0)
  local qtext = qcb:CreateFontString(nil, "ARTWORK", "GameFontHighlightSmall")
  qtext:SetPoint("LEFT", qcb, "RIGHT", 2, 0)
  qtext:SetText(L["Questing objective tracker"])
  qcb:SetScript("OnClick", function(self)
    GPS().questing = self:GetChecked()
    ns.Nav.Invalidate(true, true)
    Apply()
  end)
  qcb:SetScript("OnEnter", function(self)
    GameTooltip:SetOwner(self, "ANCHOR_RIGHT")
    GameTooltip:SetText(L["Questing objective tracker"], 1, 1, 1)
    GameTooltip:AddLine(L["A stop inside a quest's area (the blue outlines, for quests in your log) is done when that quest's objectives are, not when you get there. In the area, the route waits and the arrow shows a ! and the objective counters. Leave before they're done and the route leads back; then it goes on to the next stop."], nil, nil, nil, true)
    GameTooltip:Show()
  end)
  qcb:SetScript("OnLeave", GameTooltip_Hide)
  controls[#controls + 1] = function() qcb:SetChecked(GPS().questing ~= false) end
  Key("questing")
  qcb.label = qtext -- (its label: a "New" tag after it)
  Track(qcb)
  header(L["Direction arrow"])
  Key("arrowShown")
  check(L["Show direction arrow"], L["Two small panels (TomTom style): an arrow along the route, and beside it the directions: the next turn (\"Turn left 120 yd, toward Razor Hill\"), the stop's distance and ETA, and the stops after it when made taller."],
    function() return ArrowOn() end, function(v) GPS().arrowShown = v and true or false SyncArrow() end)
  Key("arrowLocked")
  check(L["Lock arrow position"], L["Locks the arrow in place. Unlocked: drag it to move it. Snapped to the directions text, it still moves with the text while the text is unlocked. With no route it shows a placeholder while unlocked, so you can place it. Locked, clicks pass through it to the game world."],
    function() return GPS().arrowLocked end, function(v) GPS().arrowLocked = v end, ArrowOn, INDENT)
  -- (asked 2026-11-20: "Add a gentle arrow turning change")
  Key("arrowEase")
  check(L["Smooth arrow turns"], L["A big change of direction (a turn coming up, stairs) swings the arrow round smoothly: slow, then faster, then slow again. Turning yourself, it follows at once."],
    function() return GPS().arrowEase ~= false end, function(v) GPS().arrowEase = v and true or false end, ArrowOn, INDENT)
  -- (Kooki3z for 1.4.7: "an option (off by default) for the arrow to point to the destination instead of following the
  -- route": Arrow.lua's A.StopAim)
  Key("arrowToStop")
  check(L["Arrow points straight at the next stop"], L["The arrow points in a straight line at the stop you're heading to, as the crow flies, instead of along the route's turns. The distance and the route on the map stay the same."],
    function() return GPS().arrowToStop == true end, function(v) GPS().arrowToStop = v and true or false end, ArrowOn, INDENT)
  -- (Kooki3z for 1.4.7, "floor tilt": Arrow.lua's A.FloorTilt)
  Key("arrowTilt")
  check(L["Tilt the arrow for stairs and floors"], L["When stairs or a ramp to another floor are just ahead, the 3D arrow tips its nose up or down. Pointing straight at the next stop, it does so when the stop is on a floor above or below yours. Where the floor isn't known, the arrow stays level."],
    function() return GPS().arrowTilt ~= false end, function(v) GPS().arrowTilt = v and true or false end, ArrowOn, INDENT)
  -- (Kooki3z for 1.4.3: "a 3D arrow like it", keeping the arrow's colors: Arrow.lua's A.Style; the default since 1.4.4,
  -- Kooki3z: "make the 3d arrow default")
  Key("arrowStyle")
  Choice(L["Arrow style"], {
    { value = "classic", text = L["Classic"], tip = L["The flat arrow, as before."] },
    { value = "3d", text = L["3D"],
      tip = L["A faceted 3D arrowhead seen from behind you, in the same colors. It tips its nose up or down where the route ahead climbs or drops. New after an update: log out and back in to see it."] },
  }, function() return GPS().arrowStyle == "3d" and "3d" or "classic" end, function(v) GPS().arrowStyle = v end, ArrowShown)
  -- (Kooki3z for 1.4.9: "a dropdown for the directions arrow that puts a faction tattoo on it", Horde or Alliance only,
  -- whatever the character's faction: Arrow.lua's A.Tattoo. The 3D arrow only, Kooki3z: "no need for classic arrow, no
  -- tattoo option for that": grayed out with Classic picked, its tooltip saying why, the mouse's and the controller's)
  Key("arrowTattoo")
  local function TattooOn() return ArrowShown() and ns.Arrow.Style() == "3d" end
  local tattoo = Dropdown(L["Arrow tattoo"], {
    { value = "none", text = L["None"], tip = L["The arrow without a tattoo."] },
    { value = "horde", text = L["Horde"],
      tip = L["The Horde's emblem in faded ink on the arrow, in every arrow color. New after an update: log out and back in to see it."] },
    { value = "alliance", text = L["Alliance"],
      tip = L["The Alliance's emblem in faded ink on the arrow, in every arrow color. New after an update: log out and back in to see it."] },
  }, function() return ns.Arrow.Tattoo() or "none" end, function(v) GPS().arrowTattoo = v end, TattooOn)
  O.TattooOffTip(tattoo, TattooOn)
  Key("arrowPx")
  slider(L["Arrow size"], ns.Arrow.ARROW_PX_MIN, ns.Arrow.ARROW_PX_MAX, 2, L["%d px"],
    function() return GPS().arrowPx or ns.Arrow.ARROW_PX end, function(v) GPS().arrowPx = v end, ArrowShown)
  Key("arrowBg")
  slider(L["Arrow background"], 0, 100, 5, "%d%%",
    function() return math.floor((GPS().arrowBg or 0.55) * 100 + 0.5) end, function(v) GPS().arrowBg = v / 100 end, ArrowShown,
    L["How dark the panel behind the arrow is. At 0, the arrow alone."])
  -- (the arrow and the directions two panels, asked 2026-10-30)
  header(L["Directions text"])
  Key("dirShown")
  -- (asked 2026-11-17, "hide the text separately and only show the arrow": this one, named for the text; gray while the
  -- arrow is hidden, so the two are never both hidden)
  check(L["Show the directions text"], L["The panel beside the arrow with the next turn, the stop's distance and ETA and the stops after it. Off: the arrow alone, without the text."],
    function() return DirOn() end, function(v) GPS().dirShown = v and true or false SyncArrow() end)
  -- (asked 2026-11-18: "a separate lock option for the directions text than the arrow")
  Key("dirLocked")
  check(L["Lock directions text position"], L["Locks the directions text in place, apart from the arrow. Unlocked: drag it to move it and its bottom-right corner to resize it (taller lists the later stops). With no route it shows a placeholder while unlocked, so you can place it. Locked, clicks pass through it to the game world."],
    function() return GPS().dirLocked == true end, function(v) GPS().dirLocked = v end, DirOn, INDENT)
  Key("dirStopsOnly")
  check(L["List the stops only"], L["The directions list the route's stops, each with its distance and ETA, without the turns (\"Continue straight, then turn left in 280 yd\")."],
    function() return GPS().dirStopsOnly == true end, function(v) GPS().dirStopsOnly = v end, DirOn, INDENT)
  Key("arrowSnap")
  check(L["Snap the arrow to the directions"], L["The arrow sits against a side of the directions and the two move as one: drag the directions to move both. Unlocked, drag the arrow away to move it on its own, and drop it against a side of the directions to snap it there again."],
    function() return GPS().arrowSnap ~= false end, function(v) GPS().arrowSnap = v end,
    function() return DirOn() and ArrowOn() end, INDENT)
  -- (a side picked snaps the arrow there, as dropping it against that side does; Hide hides it, snapped or not, so it's
  -- there with the arrow on its own too: asked 2026-11-17)
  Key("arrowSide")
  Choice(L["Arrow side"], {
    { value = "left", text = L["Left"] },
    { value = "right", text = L["Right"] },
    { value = "top", text = L["Above"] },
    { value = "bottom", text = L["Below"] },
  }, function() return GPS().arrowSide or "left" end, function(v)
    GPS().arrowSide = v
    GPS().arrowSnap = true
  end, function() return DirOn() and ArrowOn() end, INDENT * 2)
  Key("dirTextScale")
  slider(L["Text size"], 70, 160, 5, "%d%%",
    function() return math.floor((GPS().dirTextScale or 1) * 100 + 0.5) end, function(v) GPS().dirTextScale = v / 100 end, DirOn)
  -- (Kooki3z for 1.4.2: "can we by default for directions use the UI's themed text style?": UIFont.lua; gray without
  -- DaylightUI or EllesmereUI, and the map's route panel, info line and height strip follow it too)
  Key("dirTextStyle")
  Choice(L["Directions text style"], {
    { value = "ui", text = L["Match my UI (DaylightUI/EllesmereUI)"],
      tip = L["The directions, the map's route panel, its info line and the height strip use your UI's font with its outline or shadow. Their size and colors stay AzerothGPS's."] },
    { value = "agps", text = L["AzerothGPS default"], tip = L["The game's font, as without that UI."] },
  }, function() return GPS().dirTextStyle == "agps" and "agps" or "ui" end, function(v)
    if ns.UIFont then ns.UIFont.SetStyle(v) else GPS().dirTextStyle = v end
  end, function() return ns.UIFont ~= nil and ns.UIFont.Source() ~= nil end)
  Key("dirBg")
  slider(L["Directions background"], 0, 100, 5, "%d%%",
    function() return math.floor((GPS().dirBg or GPS().arrowBg or 0) * 100 + 0.5) end, function(v) GPS().dirBg = v / 100 end, DirOn,
    L["How dark the panel behind the directions is. At 0, the text alone."])
  -- (1.3.14, asked by Kooki3z: the Target button, GPSFrame's G.UpdateTargetButton)
  header(L["NPC stops"])
  Key("targetNpcButton")
  check(L["Show a Target button near an NPC stop"], L["When your route's next stop is an NPC you picked in the search (or a pin made from one) and you're near it, a button under the map's directions targets it when you click it. It also has a key: Key Bindings > AddOns > AzerothGPS."],
    function() return GPS().targetNpcButton ~= false end, function(v) GPS().targetNpcButton = v and true or false end)
  local function TargetOn() return GPS().targetNpcButton ~= false end
  Key("targetNpcMarkSolo")
  check(L["Mark the NPC when solo"], L["Clicking the Target button also puts your route's marker for that stop (the star, square, moon...) over the NPC. It never replaces a mark the NPC already has, and the mark stays until you or the game clears it."],
    function() return GPS().targetNpcMarkSolo ~= false end, function(v) GPS().targetNpcMarkSolo = v and true or false end, TargetOn, INDENT)
  Key("targetNpcMarkGroup")
  check(L["Mark the NPC in a party or raid"], L["The same in a group. Everyone in it sees the mark, so it's off by default. In a raid it marks only while you're the leader or an assistant."],
    function() return GPS().targetNpcMarkGroup == true end, function(v) GPS().targetNpcMarkGroup = v and true or false end, TargetOn, INDENT)
  -- (Kooki3z for 1.4.2: "do WaypointUI too": WaypointUI.lua; gray without that addon)
  Key("waypointUI")
  check(L["Send the next stop to Waypoint UI"], L["With the Waypoint UI addon: your route's next stop is its waypoint, with its map pin and distance, and it moves on to each stop in turn. A waypoint you set yourself, or a quest you're tracking, is never replaced."],
    function() return GPS().waypointUI ~= false end, function(v) GPS().waypointUI = v and true or false end,
    function() return ns.WaypointUI ~= nil and ns.WaypointUI.Available() end)
  -- (Kooki3z for 1.4.2: "when user uses ctrl-click and sets a pin, auto add that as a stop": WaypointUI.lua's
  -- W.OnUserWaypoint; its own, not the next stop's sending, so not grayed with that one off)
  Key("waypointUIPins")
  check(L["Add my Waypoint UI pins as stops"], L["With the Waypoint UI addon: a pin you set with Ctrl-click is added to your route as its last stop, or starts a route to it. Clearing the pin leaves the stop."],
    function() return GPS().waypointUIPins ~= false end, function(v) GPS().waypointUIPins = v and true or false end,
    function() return ns.WaypointUI ~= nil and ns.WaypointUI.Available() end, INDENT)
  header(L["How it works"], nil, true)
  note(L["The arrow points along the route: |cff73ff73green|r straight ahead, |cffffffffwhite|r for a turn coming up, |cffff7359red|r when the route is behind you. On a flight it shows where you land and when."])
  note(L["The directions' lines: the next turn and its distance, the road or place you're heading toward, the stop with its distance and ETA, then the turn after that. With List the stops only, just the stops."])
  note(L["Each has its own lock: untick Lock arrow position or Lock directions text position, then drag that one; drag the directions' bottom-right corner to resize them. Made taller, they list the later stops too. Unlocked with no route, they show a placeholder so you can place them."])
  note(L["Drag the arrow off the directions to move it on its own; drop it against any side of them and it snaps there. Dragging the directions takes a snapped arrow along."])
  note(L["Only the text: pick Hide under Arrow side. Only the arrow: untick Show the directions text."])
  note(L["In a quest's area the arrow shows a ! and the directions the quest's objectives. A small Sprint icon pulsing in the directions' top-right corner means you picked up or finished a quest after making your quest route: click it (or the quest route button on the map) to make the route again with it or its turn-in."])

  ---------------------------------------------------------------- Quick buttons
  -- (2026-11-19: "Keys and buttons": the map's keys, once on General, with the buttons; the id as it was)
  Page(L["Keys and buttons"], nil, "Quick buttons")
  pinfo.whole = true -- (laid out by hand: the search shows all of it or none)
  header(L["Keys"])
  place(KeyBind(page, L["Show/hide key"]))
  -- (asked 2026-11-14: Quick Search, the map open and its search box ready: Core.lua's AzerothGPS_QuickSearch)
  O.QUICK_SEARCH_BINDING = "AZEROTHGPS_SEARCH"
  -- (1.4.16: the Ctrl+S box, Set Key and Clear, a key another action has asked about first: QuickSearchKey.lua's row,
  -- the same as What's New's)
  local qk = ns.QuickSearchKey and ns.QuickSearchKey.Row(page)
  if qk then
    AddText(group, qk.ctrlS.label:GetText())
    place(qk, ns.QuickSearchKey.H)
    O.quickSearchRow = qk
  end
  -- (issue #20: an accidental press mid-fight can't pop the map up)
  -- (1.4.2, Kooki3z 2026-11-27: StreetView's buttons and other companions' in the map menu, GPSFrame's G.SyncCompanions)
  Key("companionsInMenu")
  check(L["Show StreetView's buttons in the Map Menu pop-out"], L["StreetView's buttons (and other companion addons' map buttons) at the end of the Map Menu's pop-out column instead of always shown on its row going right."],
    function() return GPS().companionsInMenu == true end, function(v) GPS().companionsInMenu = v end)
  -- (1.4.6, item 218, Kooki3z 2026-12-03: a round of Is This Elwynn? offered as a flight takes off; Arrow.lua A.SvOffer)
  Key("svFlightOffer")
  check(L["Offer Is This Elwynn? on flights"], L["With StreetView installed, as a flight takes off the directions offer a round of Is This Elwynn? against bots for 10 seconds. Play starts it; otherwise the directions come back. Never in combat, once a flight."],
    function() return GPS().svFlightOffer ~= false end, function(v) GPS().svFlightOffer = v end)
  Key("keyBlockedInCombat")
  check(L["Key doesn't show the map in combat"], L["In combat, pressing the show/hide key doesn't show the map, so a press by mistake can't pop it up mid-fight. It can still hide the map, and a map already showing stays. The minimap button and /agps toggle work as usual."],
    function() return GPS().keyBlockedInCombat ~= false end, function(v) GPS().keyBlockedInCombat = v end)
  header(L["Where each one goes"])
  note(L["Always shown: next to the map button, going up or to the right. In the menu: slides out past those when you click the map button (it closes after 20 seconds untouched). Hidden: not on the map (the setting still works). A group (map style, quests, herbs and ore) is one button: click it and its buttons slide out beside it. ^ and v set the order."])
  local fit = page:CreateFontString(nil, "ARTWORK", "GameFontDisableSmall")
  fit:SetWidth(PAGE_W - 60)
  fit:SetJustifyH("LEFT")
  place(fit, 18, 4)
  local qwarn = page:CreateFontString(nil, "ARTWORK", "GameFontNormalSmall")
  qwarn:SetWidth(PAGE_W - 60)
  qwarn:SetJustifyH("LEFT")
  place(qwarn, 28, 4)
  controls[#controls + 1] = function()
    local up, right = 0, 0
    if ns.GPS.QuickCapacity then up, right = ns.GPS.QuickCapacity() end
    fit:SetText(Format(L["At the map's size: %d fit going up and %d going right (always shown and in the menu together)."], up, right))
  end
  local function Warn(text)
    qwarn:SetText(text and ("|cffff4040" .. text .. "|r") or "")
    if text then
      local shown = qwarn:GetText()
      C_Timer.After(8, function() if qwarn:GetText() == shown then qwarn:SetText("") end end)
    end
  end
  -- the columns: place, x, heading
  local COLS = { { "barUp", 168 }, { "barRight", 204 }, { "menuUp", 252 }, { "menuRight", 288 }, { "hidden", 336 } }
  local ON_X = 380
  local heads = CreateFrame("Frame", nil, page)
  heads:SetSize(PAGE_W - 40, 30)
  local function Head(text, x, y, w)
    local fs = heads:CreateFontString(nil, "ARTWORK", "GameFontNormalSmall")
    fs:SetPoint("TOP", heads, "TOPLEFT", x, y)
    if w then fs:SetWidth(w) end
    fs:SetText(text)
  end
  Head(L["Always shown"], 186 + 12, 0, 90)
  Head(L["In the menu"], 270 + 12, 0, 90)
  Head(L["Up"], 168 + 12, -14)
  Head(L["Right"], 204 + 12, -14)
  Head(L["Up"], 252 + 12, -14)
  Head(L["Right"], 288 + 12, -14)
  Head(L["Hidden"], 336 + 12, -14)
  Head(L["On"], ON_X + 12, -14)
  place(heads, 32)
  -- one row per button or group, in their order (^ / v move one). (1.4.5, item 175, Kooki3z 2026-12-01: a search set
  -- to "Menu, up" took a place in the order with no row, an empty gap, and the last row went over the Search buttons
  -- title: the rows in one frame the page's layout knows, a row too for each search on the map, made as it gets there,
  -- and the frame as tall as its rows, what's under it moved with it: its row's `grow`, O.ApplyFolds.)
  local rowById = {}
  local tbl = CreateFrame("Frame", nil, page)
  tbl:SetSize(PAGE_W - 40, 24)
  O.quickTable = tbl -- (the tests)
  local tablePage, tableShown = pinfo, nil
  local MakeRow
  local function TableSlots()
    local out = {}
    for _, t in ipairs(ns.GPS.QuickSlots and ns.GPS.QuickSlots() or {}) do
      if not t.companion then out[#out + 1] = t end -- (the companions' buttons: by the option above)
    end
    return out
  end
  local function OrderRows()
    local n = 0
    local want = {}
    for _, t in ipairs(TableSlots()) do
      local row = rowById[t.id] or (t.custom and MakeRow(t)) or nil
      if row then
        n = n + 1
        want[t.id] = true
        row:ClearAllPoints()
        row:SetPoint("TOPLEFT", tbl, "TOPLEFT", 0, -(n - 1) * 24)
        row.padY, row.padH = (tbl.padY or 0) - (n - 1) * 24, 24
        if row.label and t.label then row.label:SetText(t.label) end
        if row.icon and t.custom and t.icon then ns.SetIcon(row.icon, t.icon, "Interface\\Icons\\INV_Misc_QuestionMark") end
        if not row.agpsFoldHid and not tbl.agpsFoldHid then row:Show() end
      end
    end
    for id, row in pairs(rowById) do
      if not want[id] then row:Hide() end -- (a search no longer on the map)
    end
    tbl:SetHeight(math.max(24, n * 24))
    tbl.rowsShown = n
    -- (as many rows as when the page was laid out, or not: everything under the table moved to fit)
    if tableShown ~= n then
      tableShown = n
      if tablePage and tablePage.whole then
        O.ShiftRowsAfter(tablePage, tbl, math.max(0, n - (tbl.laidOut or n)) * 24)
      elseif tablePage and O.ApplyFolds then
        O.ApplyFolds(tablePage, search.on)
      end
      for _, row in pairs(rowById) do -- (the controller's places: the table's, moved)
        local _, _, _, _, y = row:GetPoint(1)
        if y then row.padY = (tbl.padY or 0) + y end
      end
    end
  end
  local function Arrow(row, text, x, id, delta, tip)
    local b = CreateFrame("Button", nil, row)
    b:SetSize(14, 16)
    b:SetPoint("LEFT", row, "LEFT", x, 0)
    local fill = b:CreateTexture(nil, "BACKGROUND")
    fill:SetAllPoints()
    fill:SetColorTexture(0.3, 0.25, 0.1, 0.8)
    local hl = b:CreateTexture(nil, "HIGHLIGHT")
    hl:SetAllPoints()
    hl:SetColorTexture(1, 1, 1, 0.2)
    local fs = b:CreateFontString(nil, "OVERLAY", "GameFontNormalSmall")
    fs:SetPoint("CENTER", 0, 0)
    fs:SetText(text)
    b:SetScript("OnClick", function()
      ns.GPS.MoveSlot(id, delta)
      OrderRows()
    end)
    b:SetScript("OnEnter", function(self)
      GameTooltip:SetOwner(self, "ANCHOR_RIGHT")
      GameTooltip:SetText(tip, 1, 1, 1)
      GameTooltip:Show()
    end)
    b:SetScript("OnLeave", GameTooltip_Hide)
  end
  local slots = {}
  if ns.GPS.SyncHearthQuick then ns.GPS.SyncHearthQuick() end -- (a shaman's Use Astral Recall, its name and icon)
  for _, t in ipairs(ns.GPS.QuickSlots and ns.GPS.QuickSlots() or {}) do
    if not t.custom and not t.companion then slots[#slots + 1] = t end -- (the searches: their own section, below; the
    -- companions' buttons: by the option above)
  end
  function MakeRow(t)
    local row = CreateFrame("Frame", nil, tbl)
    row:SetSize(PAGE_W - 40, 24)
    rowById[t.id] = row
    Arrow(row, "^", 0, t.id, -1, L["Earlier (nearer the map button)"])
    Arrow(row, "v", 16, t.id, 1, L["Later (further from the map button)"])
    local icon = row:CreateTexture(nil, "ARTWORK")
    icon:SetSize(18, 18)
    icon:SetPoint("LEFT", 34, 0)
    if t.icon then
      ns.SetIcon(icon, t.icon, "Interface\\Icons\\INV_Misc_QuestionMark")
    elseif t.id == "search" then
      ns.SetIcon(icon, "atlas:common-search-magnifyingglass", "Interface\\Icons\\INV_Misc_Spyglass_03")
    else
      icon:SetTexture("Interface\\Icons\\Ability_Rogue_Sprint")
    end
    local label = row:CreateFontString(nil, "ARTWORK", "GameFontHighlightSmall")
    label:SetPoint("LEFT", icon, "RIGHT", 4, 0)
    label:SetWidth(108)
    label:SetJustifyH("LEFT")
    label:SetText(t.label)
    row.icon, row.label, row.id = icon, label, t.id
    if t.group then
      row:SetScript("OnEnter", function(self)
        GameTooltip:SetOwner(self, "ANCHOR_RIGHT")
        GameTooltip:SetText(t.label, 1, 1, 1)
        local names = {}
        for _, m in ipairs(t.members) do
          if not m.when or m.when() then names[#names + 1] = m.label end -- (Import From GatherMate2: with it only)
        end
        GameTooltip:AddLine(string.format(L["A group: %s."], table.concat(names, L[", "])), nil, nil, nil, true)
        GameTooltip:Show()
      end)
      row:SetScript("OnLeave", GameTooltip_Hide)
    end
    local boxes = {}
    for _, c in ipairs(COLS) do
      local cb = CreateFrame("CheckButton", nil, row, "UICheckButtonTemplate")
      cb:SetSize(22, 22)
      cb:SetPoint("LEFT", row, "LEFT", c[2] + 1, 0)
      cb:SetScript("OnClick", function()
        local q = GPS().quick or {}
        GPS().quick = q
        if not ns.GPS.QuickFits({ t.id, c[1] }) then
          Warn(Format(L["No room for %s there at this map size (it would need %s). Make the map bigger (Map window: %s), or move or hide another one."],
            t.label, ns.GPS.QuickNeedText({ t.id, c[1] }), ns.GPS.FreeSize() and L["Height and Width"] or L["Size"]))
        elseif t.custom then
          -- (a search's: where its own row in Search buttons says; Hidden is back in Quick Find, item 175)
          Warn(nil)
          local Sx = ns.Searches
          local r = Sx and Sx.FromQuickId(t.id)
          if r then Sx.SetPlace(r.id, c[1] == "hidden" and "quickFind" or c[1]) end
        else
          Warn(nil)
          q[t.id] = c[1]
        end
        Apply()
      end)
      boxes[c[1]] = cb
    end
    local on
    if t.key then
      on = CreateFrame("CheckButton", nil, row, "UICheckButtonTemplate")
      on:SetSize(22, 22)
      on:SetPoint("LEFT", row, "LEFT", ON_X + 1, 0)
      on:SetScript("OnClick", function(self)
        GPS()[t.key] = self:GetChecked() and true or false
        if t.route then ns.Nav.OptionsChanged() end
        Apply()
      end)
      on:SetScript("OnEnter", function(self)
        GameTooltip:SetOwner(self, "ANCHOR_RIGHT")
        GameTooltip:SetText(t.label, 1, 1, 1)
        GameTooltip:AddLine(t.tip, nil, nil, nil, true)
        GameTooltip:Show()
      end)
      on:SetScript("OnLeave", GameTooltip_Hide)
      Key(t.key) -- (its own checkbox is on its page: this one a second, kept beside the button's place)
      Track(on, true)
    end
    row.Refresh = function()
      local where = ns.GPS.QuickPlace(t.id)
      for id, cb in pairs(boxes) do cb:SetChecked(id == where) end
      if on then
        on:SetChecked(ns.GPS.QuickOn(t))
        on:SetEnabled(not t.needs or GPS()[t.needs] and true or false)
      end
    end
    row.boxes = boxes
    return row
  end
  for _, t in ipairs(slots) do MakeRow(t) O.BuildBreathe(f) end
  tbl.laidOut = #slots -- (the rows the page was laid out with: the built-in buttons')
  place(tbl, #slots * 24)
  -- (the rows past the ones laid out now: the searches on the map, as many more as there are)
  if lastRow and lastRow.w == tbl then
    lastRow.grow = function() return math.max(0, ((tbl.rowsShown or #slots) - #slots) * 24) end
  end
  controls[#controls + 1] = function()
    OrderRows()
    for _, row in pairs(rowById) do if row.Refresh and row:IsShown() then row.Refresh() end end
  end
  -- Searches (1.3.5, asked 2026-11-16): the account's, Quick Find's own among them (ns.Searches): a row each, its icon
  -- and name, where it goes (a dropdown) and small Edit and Remove buttons; Add Search and Restore Defaults above them.
  -- (asked 2026-11-16, "Buttons are cutoff, look terrible": every part of a row inside the page, O.SEARCH_ROW's)
  local Sx = ns.Searches
  header(L["Search buttons"], L["Each finds the nearest place for what it searches, from where you are, and makes it your destination: in Quick Find, or a button of its own in the map menu. For every character on this account."])
  local addBtn = Button(page, L["Add Search"], 120, function() Sx.Edit(nil) end)
  place(addBtn, 30, 4)
  local restoreBtn = Button(page, L["Restore Defaults"], 140, function() Sx.RestoreDefaults() end)
  restoreBtn:SetPoint("LEFT", addBtn, "RIGHT", 6, 0)
  also(restoreBtn)
  AddText(group, L["Add Search"], L["Restore Defaults"])
  O.searchRows = {}
  local R = O.SEARCH_ROW
  local function Tip(w, title, line)
    w:HookScript("OnEnter", function(self)
      GameTooltip:SetOwner(self, "ANCHOR_RIGHT")
      GameTooltip:SetText(title, 1, 1, 1)
      GameTooltip:AddLine(line, nil, nil, nil, true)
      GameTooltip:Show()
    end)
    w:HookScript("OnLeave", GameTooltip_Hide)
  end
  local function Small(row, part, up, down, disabled, highlight)
    local b = CreateFrame("Button", nil, row)
    b:SetSize(R[part][2], R[part][2])
    b:SetPoint("LEFT", row, "LEFT", R[part][1], 0)
    b:SetNormalTexture(up)
    b:SetPushedTexture(down)
    if disabled then b:SetDisabledTexture(disabled) end
    b:SetHighlightTexture(highlight, "ADD")
    return b
  end
  for i = 1, Sx.MAX do
    local row = CreateFrame("Frame", nil, page)
    row:SetSize(R.w, 26)
    row.icon = row:CreateTexture(nil, "ARTWORK")
    row.icon:SetSize(R.icon[2], R.icon[2])
    row.icon:SetPoint("LEFT", R.icon[1], 0)
    row.label = row:CreateFontString(nil, "ARTWORK", "GameFontHighlightSmall")
    row.label:SetPoint("LEFT", R.label[1], 0)
    row.label:SetWidth(R.label[2])
    row.label:SetJustifyH("LEFT")
    row.label:SetWordWrap(false)
    row.where = O.PadDropdown(row, R.where[2], Sx.PlaceOptions, function()
      local r = Sx.Get(row.id)
      return r and Sx.Place(r) or nil
    end, function(v)
      if row.id then Sx.SetPlace(row.id, v) end
    end)
    row.where:SetPoint("LEFT", row, "LEFT", R.where[1], 0)
    Tip(row.where, L["Where it goes"], L["In Quick Find, or a button in the map menu: in the menu or always shown, going up or right."])
    row.edit = Small(row, "edit", "Interface\\Buttons\\UI-GuildButton-PublicNote-Up",
      "Interface\\Buttons\\UI-GuildButton-PublicNote-Up", "Interface\\Buttons\\UI-GuildButton-PublicNote-Disabled",
      "Interface\\Buttons\\ButtonHilight-Square")
    row.edit:SetScript("OnClick", function(self) Sx.Edit(self:GetParent().id) end)
    Tip(row.edit, L["Edit"], L["Change its name, what it searches for, its description, icon or place."])
    row.remove = Small(row, "remove", "Interface\\Buttons\\UI-GroupLoot-Pass-Up",
      "Interface\\Buttons\\UI-GroupLoot-Pass-Down", nil, "Interface\\Buttons\\UI-GroupLoot-Pass-Highlight")
    row.remove:SetScript("OnClick", function(self) Sx.Remove(self:GetParent().id) end)
    Tip(row.remove, L["Remove"], L["Remove it from the list. Restore Defaults brings Quick Find's own back."])
    row:EnableMouse(true)
    row:SetScript("OnEnter", function(self)
      local r = Sx.Get(self.id)
      if not r then return end
      GameTooltip:SetOwner(self, "ANCHOR_RIGHT")
      GameTooltip:SetText(Sx.Name(r), 1, 1, 1)
      GameTooltip:AddLine(Format(L["Searches for: %s"], Sx.Text(r)), 0.8, 0.8, 0.8, true)
      GameTooltip:AddLine(Sx.Desc(r), nil, nil, nil, true)
      GameTooltip:Show()
    end)
    row:SetScript("OnLeave", GameTooltip_Hide)
    place(row, 26)
    O.searchRows[i] = row
  end
  controls[#controls + 1] = function()
    local list = Sx.List()
    for i, row in ipairs(O.searchRows) do
      local r = list[i]
      row:SetShown(r ~= nil)
      if r then
        row.id = r.id
        local on = Sx.Shown(r) -- (another class's built-in: dimmed)
        ns.SetIcon(row.icon, Sx.Icon(r), Sx.DEFAULT_ICON)
        if row.icon.SetDesaturated then row.icon:SetDesaturated(not on) end
        row.icon:SetAlpha(on and 1 or 0.5)
        row.label:SetText(on and Sx.Name(r) or ("|cff808080" .. Sx.Name(r) .. "|r"))
        row.where:Update(true)
      end
    end
    addBtn:SetEnabled(#list < Sx.MAX)
  end

  ---------------------------------------------------------------- Performance
  -- Controller (Pad.lua; asked 2026-11-16, "add a new Controller section and make a keybinding list for each map
  -- control for the controller there"): controller support, the right stick, and each of the map's pad buttons
  Page(L["Controller"], nil, "Controller")
  Key("padControl")
  check(L["Controller support"], L["With a controller active, the map's own buttons are on it while the map is open: A sets a stop at the crosshair (or routes to the icon under it), X removes the stop there, B goes back, the triggers zoom, the D-pad pans and the left stick press recenters on you. Out of combat only: in a fight the controller is the game's again."],
    function() return GPS().padControl ~= false end, function(v) GPS().padControl = v if ns.Pad then ns.Pad.Apply() end end)
  -- (asked 2026-11-16: "Have a option to show gamepad controls on the map and show them with a light tinted background")
  Key("padLegend")
  check(L["Show the controller's buttons on the map"], L["Lists the map's controller buttons on a dark box at the map's left, under the directions and above the map menu's buttons. Hidden while the map menu is open; with no room for it, they're on a line at the map's bottom instead."],
    function() return GPS().padLegend ~= false end, function(v) GPS().padLegend = v if ns.Pad then ns.Pad.ShowMarks(ns.Pad.marksOn) end end,
    function() return GPS().padControl ~= false end, INDENT)
  header(L["Buttons"], L["Click a button on the drawing to choose what it does: pressed, held, or with LT, RT, LB or RB."])
  -- (the controller drawn, each button's controls on its line: O.LayoutPadDiagram; the rows to change them under it)
  if ns.Pad and ns.Pad.DIAGRAM then
    local diag = O.MakePadDiagram(page, PAGE_W - 44, math.floor(ns.Pad.DIAGRAM.h * 1.15), true)
    place(diag, diag:GetHeight() + 6, 0)
    O.padDiagram = diag
    controls[#controls + 1] = function() O.LayoutPadDiagram(diag) end
  end
  -- (the list of controls under the drawing taken out: asked 2026-11-16, "with new layout don't need this bottom
  -- section"; each button's window sets them)
  -- (Options itself with a controller, PadOptions.lua: its buttons fixed)
  -- (the map's part in yellow: asked 2026-11-16, "Make the part here ... Bold and yellow"; a line can't be part bold)
  note(L["In Options a controller moves with the D-pad, A selects, B goes back and LB and RB change the page. These buttons are fixed: the buttons assigned above are for the |cffffd100GPS map view only|r."])
  local padReset = Button(page, L["Reset to defaults"], 140, function()
    local r, why = ns.Pad.ResetBinds()
    O.padResetNote:SetText(r == true and "" or (why or ""))
  end)
  place(padReset, 30, 4)
  O.padReset = padReset
  O.padResetNote = page:CreateFontString(nil, "ARTWORK", "GameFontDisableSmall")
  O.padResetNote:SetPoint("LEFT", padReset, "RIGHT", 8, 0)

  Page(L["Performance"], nil, "Performance")
  header(L["Presets"], L["For a slower PC: the same routes, worked out and drawn less often."])
  -- the addon's work over the last few seconds, while this page is open
  local usage = page:CreateFontString(nil, "ARTWORK", "GameFontHighlightSmall")
  place(usage, 20, 4)
  local ticker = CreateFrame("Frame", nil, page)
  local lastMs, lastT, wait = nil, nil, 0
  ticker:SetScript("OnShow", function() lastMs, lastT, wait = nil, nil, 0 usage:SetText(O.UsageText()) end)
  ticker:SetScript("OnUpdate", function(_, dt)
    wait = wait - dt
    if wait > 0 then return end
    wait = 2
    local ms, t = ns.PerfTotal(), GetTime()
    if lastMs and ms >= lastMs then usage:SetText(O.UsageText(ms - lastMs, t - lastT)) end
    lastMs, lastT = ms, t
  end)
  if ns.TimeScript then ns.TimeScript(ticker, "OnUpdate", "options window") end
  -- (1.4.12: the preset row, Smooth / Balanced / Fast, and what's in use: Custom once a knob or a setting below moved)
  O.presetButtons = {}
  local prev
  for _, p in ipairs(O.PRESETS) do
    local b = Button(page, O.PRESET_NAMES[p], 100, function() O.UsePreset(p) end)
    if prev then
      b:SetPoint("LEFT", prev, "RIGHT", 6, 0)
      also(b)
    else
      place(b, 30, 4)
    end
    AddText(group, O.PRESET_NAMES[p])
    O.presetButtons[p] = b
    prev = b
  end
  -- (what's in use on its own line under the buttons: beside them "In use: Balanced" ran past the page's right edge,
  -- Kooki3z 2026-12-13; the full page's width here, wrapping in a long language, never cut off)
  local presetNow = page:CreateFontString(nil, "ARTWORK", "GameFontHighlightSmall")
  presetNow:SetWidth(PAGE_W - 48)
  presetNow:SetJustifyH("LEFT")
  if presetNow.SetWordWrap then presetNow:SetWordWrap(true) end
  place(presetNow, 18, 4)
  O.presetNowText = presetNow
  controls[#controls + 1] = function()
    local now = O.PresetNow()
    presetNow:SetText(Format(L["In use: %s"], O.PRESET_NAMES[now]))
    for p, b in pairs(O.presetButtons) do b:SetEnabled(p ~= now) end
  end
  note(L["Smooth: smaller slices of each frame, fewer redraws; routes take longer to appear. Balanced: the defaults. Fast: bigger slices; routes come quicker, with more FPS drops on a slow PC."])
  Key("perfAuto")
  check(L["Ease off when the frame rate drops"], L["While the game runs under 40 frames a second, AzerothGPS's background work gets a smaller slice of each frame, down to a quarter. Smoother when the game is busy; routes take longer then."],
    function() return GPS().perfAuto == true end, function(v) GPS().perfAuto = v and true or false end)
  -- A knob's slider (O.KNOBS): the value in use (the preset's until moved), set as the player's own.
  local function KnobSlider(k)
    Key(k.key)
    if k.bool then
      check(k.label, k.tip, function() return O.KnobValue(k) end, function(v) O.SetKnob(k.key, v and true or false) end)
      return
    end
    slider(k.label, k.min, k.max, k.step, k.fmt, function() return O.KnobValue(k) end,
      function(v) O.SetKnob(k.key, v) end, nil, k.tip)
  end
  local function KnobSection(name)
    for _, k in ipairs(O.KNOBS) do
      if k.section == name then KnobSlider(k) end
    end
  end
  header(L["Map redraws"])
  local function Nearest(v, list)
    local best = list[1]
    for _, n in ipairs(list) do
      if math.abs(n - v) < math.abs(best - v) then best = n end
    end
    return best
  end
  local function Steps(list, fmt)
    local out = {}
    for i, n in ipairs(list) do out[i] = { value = n, text = fmt and Format(fmt, n) or tostring(n) } end
    return out
  end
  Key("hz")
  O.HZ_STEPS = { 5, 10, 15, 20, 30 }
  Choice(L["Map redraws per second"], Steps(O.HZ_STEPS), function() return Nearest(GPS().hz or 20, O.HZ_STEPS) end,
    function(v) GPS().hz = v end)
  note(L["The setting that saves the most: at 10 the map needs about half the work it does at 20, and still follows you smoothly. Standing still, it only redraws when something changes."])
  KnobSection("redraw")
  header(L["Working out routes"])
  Key("rerouteSeconds")
  O.REROUTE_STEPS = { 2, 4, 6, 10 }
  Choice(L["Work out a route you've left at most every"], Steps(O.REROUTE_STEPS, L["%d s"]),
    function() return Nearest(GPS().rerouteSeconds or 2, O.REROUTE_STEPS) end, function(v) GPS().rerouteSeconds = v end)
  note(L["Off the route (fighting, gathering, or going your own way), it's worked out again from where you are. Less often is less work; the route catches up with you a little later."])
  Key("stopsAhead")
  O.STOPS_STEPS = { 1, 2, 3, 5, 8 }
  Choice(L["Stops routed and drawn ahead"], Steps(O.STOPS_STEPS),
    function() return Nearest(GPS().stopsAhead or 3, O.STOPS_STEPS) end, O.SetStopsAhead)
  note(L["How many of the route's stops are worked out and drawn at a time; the next come in as you reach them. Every stop is still in the fastest order and on the map, and the ones further on are listed with an estimated distance until they're routed."])
  -- (asked 2026-11-16: routing paused when you're not following it; its own option, the low-end settings turn it on)
  Key("autoPauseRouting")
  check(L["Pause routing when you're not following it"], L["When the time to your stop keeps growing (you're going somewhere else), the route is paused: nothing worked out or drawn, the stops kept, the arrow as on a flight. Resume Routing in the map menu, or /agps pause. The low-end settings turn this on."],
    function() return GPS().autoPauseRouting == true end, function(v) GPS().autoPauseRouting = v and true or false end)
  Key("autoPauseSeconds")
  -- (a short title: the long one ran into its value, a screenshot 2026-11-16)
  slider(L["Pause when longer by"], 30, 900, 30, function(v) return ns.Nav.FormatTime(v) end,
    function() return GPS().autoPauseSeconds or 120 end, function(v) GPS().autoPauseSeconds = v end)
  note(L["Paused once the time to your stop has grown by this much."])
  -- (asked 2026-11-18: the stutter watch, Nav.RouteWork, its own option, on by default)
  Key("stutterPause")
  check(L["Pause routing when it makes the game stutter"], L["When working out the route keeps slowing frames down, only the way to your next stop is worked out until things are smooth again; if that isn't enough, routing is paused and the chat says so. Resume Routing in the map menu, or /agps pause. Not while the game is in the background."],
    function() return GPS().stutterPause ~= false end, function(v) GPS().stutterPause = v and true or false end)
  -- (1.4.15, Kooki3z: "show an initial rough path sooner": WorldGrid's WG.RoughFirst, on by default)
  Key("roughFirst")
  check(L["Show a quick route first"], L["A route that's quick to work out is shown and followed at once, while a faster one is looked for in the background; it takes over only when it's clearly faster. The quick route keeps to the same rules: never past the other faction's guards or through zones too high for you. Off: the route waits until the full search is done."],
    function() return GPS().roughFirst ~= false end, function(v) GPS().roughFirst = v and true or false end)
  Key("gentleBackground")
  check(L["Gentle background work"], L["Walks around obstacles and the road data (after a /reload) are worked out in smaller slices of each frame: fewer stutters on a slow PC. The first route after a /reload, and walks off the roads, take a little longer to appear."],
    function() return GPS().gentleBackground end, function(v) GPS().gentleBackground = v end)
  KnobSection("routes")
  header(L["Background work per frame"], L["How much of each frame AzerothGPS's work may take. Lower: smoother, routes take longer. Higher: faster routes, more FPS drop."])
  KnobSection("work")
  -- (a knob of another section: shown here)
  for _, k in ipairs(O.KNOBS) do
    local known = false
    for _, sec in ipairs(O.KNOB_SECTIONS) do known = known or k.section == sec end
    if not known then KnobSlider(k) end
  end
  header(L["Direction arrow"])
  Key("arrowHz")
  check(L["Turn the arrow every frame"], L["On: the arrow turns with every frame, as smoothly as the game runs. Off: 20 times a second, less work at high frame rates."],
    function() return (GPS().arrowHz or 0) == 0 end, function(v) GPS().arrowHz = v and 0 or 20 end)
  header(L["Other settings to improve performance"])
  note(L["Fewer icons on the map (Map icons, or the round button at the map's bottom-left): herbs, ore, quests and points of interest; quest areas' outlines off; and a smaller map."])

  ---------------------------------------------------------------- Profiles
  -- (asked 2026-11-11: profiles, each character on the one picked for it; Core.lua's ns.UseProfile)
  Page(L["Profiles"], nil, "Profiles")
  note(L["A profile is a set of all the options. Every character uses Default until you pick another for it; changes are saved to the profile in use."])
  do
    local all, others = {}, {}
    local function Fill()
      for i = #all, 1, -1 do all[i] = nil end
      for i = #others, 1, -1 do others[i] = nil end
      local cur = ns.ProfileName() or ""
      all[1] = { value = "", text = L["Default"] }
      for _, n in ipairs(ns.ProfileNames()) do all[#all + 1] = { value = n, text = n } end
      for _, o in ipairs(all) do
        if o.value ~= cur then others[#others + 1] = o end
      end
    end
    Fill()
    controls[#controls + 1] = Fill -- (before the lists' own refresh: a profile made or deleted since)
    local function Free() return not O.ProfilesHeld() end
    O.profileOptions = all
    O.profileList = Dropdown(L["This character's profile"], all, function() return ns.ProfileName() or "" end,
      function(v) ns.UseProfile(v ~= "" and v or nil) end, Free)
    O.profileCopy = Dropdown(L["Copy from"], others, function() return nil end,
      function(v) O.AskCopyProfile(v ~= "" and v or nil) end, function() return Free() and #others > 0 end)
    note(L["Type a name, then click New Profile: a copy of the options as they are now, used by this character."])
    local box = CreateFrame("EditBox", nil, page, "InputBoxTemplate")
    box:SetSize(200, 20)
    place(box, 26, 10)
    box:SetAutoFocus(false)
    local function Make()
      if O.NewProfile(box:GetText()) then
        box:SetText("")
        if box.ClearFocus then box:ClearFocus() end
      end
    end
    box:SetScript("OnEscapePressed", function(self) self:ClearFocus() end)
    box:SetScript("OnEnterPressed", Make)
    O.profileBox = box
    place(Button(page, L["New Profile"], 150, Make), 28, 4)
    local del = Button(page, L["Delete Profile"], 150, function() O.AskDeleteProfile() end)
    place(del, 28, 4)
    controls[#controls + 1] = function()
      if del.SetEnabled then del:SetEnabled(ns.ProfileName() ~= nil and Free()) end
    end
    O.profileDelete = del
  end

  ---------------------------------------------------------------- Tools
  Page(L["Tools"], nil, "Tools")
  -- (1.2.0: /agps roads on|off's setting)
  Key("showRoads")
  check(L["Show the roads on the map"], L["Draws the road network the routes use on the map. Also /agps roads."],
    function() return GPS().showRoads and true or false end, function(v) GPS().showRoads = v end)
  -- (1.2.0: /agps walls on|off's setting)
  Key("showWalls")
  check(L["Show the walls on the map"], L["Draws the walls routes go around on the map (blood red). Also /agps walls."],
    function() return GPS().showWalls and true or false end, function(v) GPS().showWalls = v end)
  -- (other addons' controls on this page: the dev addon's map editor, O.AddToolsSection)
  for _, build in ipairs(O.toolsSections) do
    local ok, err = pcall(build, { page = page, header = header, note = note, check = check, slider = slider,
      place = place, Button = Button, Key = Key, also = also, AddText = AddText, group = group, controls = controls })
    if not ok and ns.Print then ns.Print("Options > Tools: " .. tostring(err)) end
  end
  header(L["Pins"], L["Your own marks on the map: a name and an icon."])
  note(L["Shift + left-click on the map, then |cffffd100Create Pin|r: name it, pick an icon (any the game has, as for a macro) and, where floors lie over each other (a dungeon, Undercity, a cave), its floor. Double-click a pin for a stop there; right-click it to remove it. Pins are shared with your map data (Copy Map Data..., Help improve)."])
  Key("pinning")
  check(L["Pinning"], L["Shift + left-click on the map asks to create a pin there. Off: Shift + left-drag only moves the map's window."],
    function() return GPS().pinning ~= false end, function(v) GPS().pinning = v end)

  ---------------------------------------------------------------- Help
  -- (1.2.0: what's new, the tutorial's own sections (O.RegisterHelpSection), where to get help, and what the Help
  -- improve page had; "Help improve" still opens it, O.PAGE_ALIASES.) Top to bottom: the news, `help.host` (the
  -- "Tutorial" header and a frame per registered section; hidden, no height, with none), then `help.rest` (all the
  -- rest, one frame hung under the host so sections can come, go and change height: LayoutHelp).
  Page(L["Help"], nil, "Help")
  pinfo.whole = true
  header(string.format(L["What's new in %s"], O.WHATS_NEW_VERSION))
  O.newsButtons = {}
  for _, e in ipairs(O.WHATS_NEW) do
    note(O.NewsText(e))
    local a = type(e) == "table" and e.set
    if a then -- (its button, and what it did beside it: kept up by every refresh)
      local b = Button(page, a.useLabel, 150, function() O.NewsClick(a) end)
      local status = page:CreateFontString(nil, "ARTWORK", "GameFontHighlightSmall")
      status:SetPoint("LEFT", b, "RIGHT", 8, 0)
      status:SetWidth(PAGE_W - 220)
      status:SetJustifyH("LEFT")
      b.status, b.action = status, a
      b:SetScript("OnEnter", function(self)
        local _, label, _, tip = O.NewsAction(a)
        GameTooltip:SetOwner(self, "ANCHOR_RIGHT")
        GameTooltip:SetText(label, 1, 1, 1)
        if tip then GameTooltip:AddLine(tip, nil, nil, nil, true) end
        GameTooltip:Show()
      end)
      b:SetScript("OnLeave", GameTooltip_Hide)
      local function Sync()
        local _, label, text = O.NewsAction(a)
        b:SetText(label)
        local tw = b.GetTextWidth and b:GetTextWidth()
        b:SetWidth(math.max(150, (tw or 0) + 24))
        status:SetText(text)
      end
      Sync()
      controls[#controls + 1] = Sync
      place(b, 28, 12)
      O.newsButtons[#O.newsButtons + 1] = b
    end
  end
  help.page, help.top = page, col.y
  page.agpsOwnHeight = true -- (LayoutHelp sets it, not FinishPage)
  help.host = CreateFrame("Frame", nil, page)
  help.host:SetPoint("TOPLEFT", 0, col.y)
  help.host:SetSize(PAGE_W - 26, 1)
  help.headH = Into(help.host, -10, function() header(L["Tutorial"]) end)
  help.rest = CreateFrame("Frame", nil, page)
  help.rest:SetSize(PAGE_W - 26, 10)
  -- An address to copy (the game can't open links): selected when clicked, not editable.
  local function CopyBox(value)
    local box = CreateFrame("EditBox", nil, page, "InputBoxTemplate")
    box:SetSize(PAGE_W - 60, 20)
    place(box, 26, 10)
    box:SetAutoFocus(false)
    box:SetText(value)
    box:SetCursorPosition(0)
    box:SetScript("OnEditFocusGained", function(self) self:HighlightText() end)
    box:SetScript("OnMouseUp", function(self) self:HighlightText() end)
    box:SetScript("OnTextChanged", function(self, user)
      if user then
        self:SetText(value)
        self:HighlightText()
      end
    end)
    box:SetScript("OnEscapePressed", function(self) self:ClearFocus() end)
    return box
  end
  help.restH = Into(help.rest, -10, function()
    -- (1.3.10: the first-run setup's cards again, Setup.lua)
    header(L["First-time setup"])
    note(L["The first-time setup: your minimap, where the map opens, the route's directions and the icons' size."])
    O.setupButton = Button(page, L["Run Setup Again"], 170, function() if ns.Setup then ns.Setup.Open() end end)
    place(O.setupButton, 28, 4)
    -- (item 34: the What's New popup again, WhatsNew.lua)
    O.whatsNewButton = Button(page, L["What's New"], 170, function() if ns.WhatsNew then ns.WhatsNew.Open() end end)
    place(O.whatsNewButton, 28, 4)
    -- (item 48: the FAQ window, Faq.lua; beside What's New)
    O.faqButton = Button(page, L["FAQ"], 120, function() if ns.Faq then ns.Faq.Open() end end)
    O.faqButton:SetPoint("LEFT", O.whatsNewButton, "RIGHT", 6, 0)
    -- (1.4.3, Kooki3z 2026-11-28: every "New" tag in the options gone at once, O.ClearNewTags)
    O.clearNewButton = Button(page, L["Clear New Tags"], 170, function() O.ClearNewTags() end)
    place(O.clearNewButton, 28, 4)
    -- (the map's Search Places help, moved here from its button's tooltip: asked 2026-11-14, "too much text for a
    -- button hover"; not on General, which fits without scrolling)
    header(L["Search Places"])
    note(L["Type 2+ letters, then pick a place to add it as a stop (Up and Down choose one, Enter takes it or the first)."])
    note(L["Finds: towns and places, zones, landmarks, flight masters, boat and zeppelin docks, your faction's trainers and services in the capitals and starting towns, every NPC of your faction or neutral by name, title or what they do (\"class trainer\", \"profession trainer\", \"weapon trainer\", \"flight master\", \"vendor\", \"repair\", \"innkeeper\", \"banker\": the nearest first), and your pins."])
    note(L["Pin beside an NPC or a city place pins it for good. A zone's result is the middle of the zone."])
    header(L["Commands and links"])
    place(Button(page, L["Show Commands"], 150, function() SlashCmdList.AZEROTHGPS("help") end), 28, 4)
    note(L["Lists the /agps commands in the chat window."])
    note(L["The AzerothGPS website and Discord. Click an address to select it, then Ctrl+C to copy it:"])
    O.siteBox = CopyBox(O.SITE_URL)
    O.discordBox = CopyBox(O.DISCORD_URL)
    -- (asked 2026-11-13: a player's own log of what went wrong, to send; ns.Debug, this session's only: no /reload)
    header(L["Debugging"], L["For a problem to report: a log of what AzerothGPS does while you show it."])
    note(L["Send the log on the website's feedback page. Click the address to select it, then Ctrl+C to copy it:"])
    O.feedbackBox = CopyBox(O.FEEDBACK_URL)
    note(L["1. Tick |cffffd100Debug log|r.\n2. Do what goes wrong (no /reload: it would clear the log).\n3. Click |cffffd100Export Debug Log...|r, press |cffffd100Ctrl+C|r and paste it in the Discord or the website's report form, with what went wrong."])
    O.debugCheck = check(L["Debug log"], L["Notes what AzerothGPS does from now until you untick it or /reload. Kept in memory only, never saved; no character or realm names."],
      function() return ns.Debug.On() end, function(v) ns.Debug.SetOn(v) end)
    place(Button(page, L["Export Debug Log..."], 170, function() ns.Debug.ShowExport() end), 28, 4)
    header(L["Help improve AzerothGPS"], L["Kept on your PC only; sharing it is a separate step."])
    local counts = page:CreateFontString(nil, "ARTWORK", "GameFontDisableSmall")
    place(counts, 18, 4)
    local howBtn = Button(page, L["How to share..."], 150, ShowShareInfo)
    place(howBtn, 28, 4)
    local copyBtn = Button(page, L["Copy Map Data..."], 150, ShowRoadsText)
    copyBtn:SetPoint("LEFT", howBtn, "RIGHT", 6, 0)
    note(L["Type |cffffd100/reload|r before |cffffd100Copy Map Data...|r: it saves all your road and wall edits and pins, so every one of them is in the copy."])
    header(L["What Copy Map Data... includes"], L["Untick what you'd rather keep to yourself: it's left out of the copy."])
    for _, k in ipairs(ns.Feedback.KINDS) do
      Key(k.key)
      check(k.label, string.format(L["%s Unticked: left out of the copy."], k.tip),
        function() return GPS()[k.key] ~= false end, function(v) GPS()[k.key] = v end)
    end
    controls[#controls + 1] = function()
      local _, t = ns.Feedback.Counts()
      local r, w = ns.Feedback.DrawnCounts()
      local pn = ns.Pins and #ns.Pins.ShareLines() or 0
      counts:SetText(Format(L["Waiting to be shared: %s, %s, %s, %s"],
        string.format(r == 1 and L["%d road"] or L["%d roads"], r), string.format(w == 1 and L["%d wall"] or L["%d walls"], w),
        string.format(pn == 1 and L["%d pin"] or L["%d pins"], pn), string.format(t == 1 and L["%d trip"] or L["%d trips"], t)))
    end
    -- (issue #91, 2026-10-17: the OpenMap style's credit, its link to copy)
    header(L["Thanks"])
    note(O.CREDIT_TEXT)
    O.creditBox = CopyBox(O.OPENMAP_URL)
  end)
  LayoutHelp()

  FinishPage()

  -- Companion addons' pages (AzerothGPS.AddOptionsPage, asked 2026-10-05 for a companion): after the built-in ones,
  -- each addon's under a section header of its own named after it (O.SectionName: "AzerothGPS_Example" -> "Example"),
  -- its pages ("General", ...) under it. Built with the same helpers (`ui`), in pcall (a plugin's error stays in its
  -- page); the same owner and title again replaces that page. Their controls refresh with the built-in ones, in pcall.
  local builtIn = #pages
  O.sectionHeaders = {}
  local function SectionHeader(owner)
    local h = O.sectionHeaders[owner]
    if not h then
      h = listChild:CreateFontString(nil, "ARTWORK", "GameFontNormalSmall")
      h:SetTextColor(1, 0.82, 0)
      h.line = listChild:CreateTexture(nil, "ARTWORK")
      h.line:SetColorTexture(1, 0.82, 0, 0.25)
      h.line:SetHeight(1)
      h.line:SetPoint("TOPLEFT", h, "BOTTOMLEFT", 0, -2)
      h.line:SetWidth(LIST_W - 20)
      O.sectionHeaders[owner] = h
    end
    h:SetText(O.SectionName(owner))
    return h
  end
  local function PlaceTab(t, y)
    t:ClearAllPoints()
    t:SetPoint("TOPLEFT", 4, y)
    t.listY = y
  end
  -- The list's length; longer than the window: the scroll bar, inside the list (the tabs narrowed for it).
  local function FitList(y)
    local full = -y + 6
    O.listFull = full
    listChild:SetHeight(full)
    local over = full > (listScroll:GetHeight() or 0) + 1
    local barW = over and listScroll.ScrollBar and 24 or 0
    listScroll:SetPoint("BOTTOMRIGHT", -barW, 0)
    listChild:SetWidth(LIST_W - barW)
    for _, t in ipairs(tabs) do t:SetWidth(LIST_W - 8 - barW) end
    for _, h in pairs(O.sectionHeaders) do h.line:SetWidth(LIST_W - 20 - barW) end
    if listScroll.ScrollBar then listScroll.ScrollBar:SetShown(over) end
    if not over then listScroll:SetVerticalScroll(0) end
  end
  local listEnd = -6
  local function LayoutTabs()
    local y = -6
    for _, i in ipairs(O.TabOrder()) do
      if i <= builtIn then
        PlaceTab(tabs[i], y)
        y = y - 26
      end
    end
    for _, h in pairs(O.sectionHeaders) do
      h:Hide()
      h.line:Hide()
    end
    local owners, seen = {}, {}
    for _, e in ipairs(O.plugins) do
      if e.tab and not seen[e.owner] then
        seen[e.owner] = true
        owners[#owners + 1] = e.owner
      end
    end
    for _, owner in ipairs(owners) do
      local h = SectionHeader(owner)
      y = y - 8
      h:ClearAllPoints()
      h:SetPoint("TOPLEFT", 10, y)
      h:Show()
      h.line:Show()
      y = y - 20
      for _, e in ipairs(O.plugins) do
        if e.owner == owner and e.tab then
          PlaceTab(e.tab, y)
          y = y - 26
        end
      end
    end
    listEnd = y
    FitList(y)
  end
  LayoutTabs()
  local function LiveText(getText)
    local fs = page:CreateFontString(nil, "ARTWORK", "GameFontHighlightSmall")
    fs:SetWidth(PAGE_W - 48)
    fs:SetJustifyH("LEFT")
    place(fs, 18, 4)
    controls[#controls + 1] = function() fs:SetText(tostring(getText() or "")) end
    return fs
  end
  -- The helpers a companion's page (API.AddOptionsPage) and a Help section (O.RegisterHelpSection) are built with,
  -- for the page or frame being laid out now.
  local function MakeUI()
    return {
      page = page,
      place = function(frame, h, indent) place(frame, h, indent) end,
      header = header, note = note, check = check,
      slider = function(...) return slider(...) end,
      button = function(label, width, onClick)
        local b = Button(page, label, width or 150, onClick)
        place(b, 28, 4)
        return b
      end,
      choice = Choice, dropdown = Dropdown, text = LiveText,
    }
  end
  -- A section of the Help page's tutorial host (O.RegisterHelpSection): a frame of its own under the "Tutorial"
  -- header, laid out from its top with `ui` (as a companion's page; ui.page is the section's frame), as tall as what
  -- it placed. In pcall: an error stays in the section. The same id again builds it again (a list that changed).
  function O.BuildHelpSection(entry)
    if entry.frame then -- (built before: replaced)
      entry.frame:Hide()
      for i = #controls, 1, -1 do
        if entry.controls[controls[i]] then table.remove(controls, i) end
      end
    end
    local sec = CreateFrame("Frame", nil, help.host)
    sec:SetSize(PAGE_W - 26, 1)
    entry.frame = sec
    local first = #controls + 1
    local p, c = page, col
    page, col = sec, { x = 16, y = 0 }
    local ok, err = pcall(entry.build, MakeUI())
    entry.height = math.max(1, -col.y)
    page, col = p, c
    if not ok and ns.Print then ns.Print("|cffff6060" .. string.format(L["%s options failed:"], tostring(entry.id)) .. "|r " .. tostring(err)) end
    sec:SetHeight(entry.height)
    entry.controls = {}
    for i = first, #controls do
      local fn = controls[i]
      local safe = function() pcall(fn) end
      controls[i] = safe
      entry.controls[safe] = true
    end
    for fn in pairs(entry.controls) do fn() end
    LayoutHelp()
  end
  -- (the tutorial host's frame and whether it shows, for whoever fills it)
  function O.HelpHost() return help.host, help.page end
  function O.BuildPluginPage(entry)
    if entry.tab then -- (built before: replaced)
      entry.tab:Hide()
      entry.scroll:Hide()
      for i = #controls, 1, -1 do
        if entry.controls[controls[i]] then table.remove(controls, i) end
      end
    end
    Page(entry.title, O.SectionName(entry.owner) .. ": " .. entry.title)
    pinfo.whole = true
    local n = #pages
    entry.tab, entry.scroll, entry.index = tabs[n], pages[n], n
    local first = #controls + 1
    local ok, err = pcall(entry.build, MakeUI())
    if not ok and ns.Print then ns.Print("|cffff6060" .. string.format(L["%s options failed:"], tostring(entry.title)) .. "|r " .. tostring(err)) end
    FinishPage()
    -- (its controls' refreshes, each in pcall: a plugin's get() failing doesn't stop the others)
    entry.controls = {}
    for i = first, #controls do
      local fn = controls[i]
      local safe = function() pcall(fn) end
      controls[i] = safe
      entry.controls[safe] = true
    end
    for fn in pairs(entry.controls) do fn() end
    LayoutTabs()
  end
  -- The page titled `title`: a plugin's (`owner`'s) when given, else AzerothGPS's own, else the first plugin's.
  function O.ShowPageNamed(title, owner)
    if owner == nil then
      title = O.PAGE_ALIASES[title] or title -- (a page since merged into another)
      for i = 1, builtIn do
        if tabs[i].id == title or tabs[i].text:GetText() == title then
          ShowPage(i)
          return true
        end
      end
    end
    for _, e in ipairs(O.plugins) do
      if e.index and e.title == title and (owner == nil or e.owner == owner) then
        ShowPage(e.index)
        return true
      end
    end
    return false
  end
  O.builtInPages = builtIn
  LayoutTabs()
  for _, entry in ipairs(O.plugins) do O.BuildPluginPage(entry) O.BuildBreathe(f) end
  help.built = true
  for _, entry in ipairs(O.helpSections) do O.BuildHelpSection(entry) O.BuildBreathe(f) end

  -- footer
  -- (asked first, 2026-11-11: "add a confirm ... popup for resetting all options to defaults")
  local reset = Button(f, L["Reset to defaults"], 160, function() O.AskReset() end)
  reset:SetPoint("BOTTOMRIGHT", -12, 12)
  O.footerReset = reset
  local version = f:CreateFontString(nil, "ARTWORK", "GameFontDisableSmall")
  version:SetPoint("BOTTOMLEFT", 14, 18)
  version:SetText("AzerothGPS " .. (ns.VERSION or ""))
  O.versionText = version -- (hidden while a controller's hint shows there, PadOptions.lua)

  -- The search: which rows show, where, and which pages have any (O.search above).
  -- (a term is found however it's written: "mini-map", "mini map" and "minimap" all find the minimap's settings, and
  -- "worldmap" the world map's; asked 2026-11-11, "users may not know exact term ... Do this for all terms". Spaces,
  -- hyphens and other punctuation count for nothing on either side: the text is read without them, and so is each
  -- word typed.)
  local squashed = setmetatable({}, { __mode = "k" })
  local function Squash(text)
    local sq = squashed[text]
    if not sq then
      sq = text:gsub("|c%x%x%x%x%x%x%x%x", ""):gsub("|r", ""):gsub("[%s%p]+", "")
      squashed[text] = sq
    end
    return sq
  end
  local function Matches(text, words)
    local sq = Squash(text)
    for _, w in ipairs(words) do
      if not sq:find(w, 1, true) then return false end
    end
    return true
  end
  local function SetShownFor(w, on) -- (only what the search hid is shown again: not something hidden for its own reason)
    if on then
      if w.agpsSearchHid then
        w.agpsSearchHid = nil
        w:Show()
      end
    elseif not w.agpsSearchHid and (not w.IsShown or w:IsShown()) then
      w.agpsSearchHid = true
      w:Hide()
    end
  end
  -- The results: one list of every page's matches, whichever page was showing (asked 2026-11-11: "it should consider
  -- all tabs ... shouldn't matter the tab when searching"). The matching rows themselves are moved into it, under
  -- their page's name and their section's header, and put back in their pages when the box is emptied.
  local results = CreateFrame("ScrollFrame", nil, area, "UIPanelScrollFrameTemplate")
  results:SetPoint("TOPLEFT", area, "TOPLEFT", 0, -2)
  results:SetPoint("BOTTOMRIGHT", area, "BOTTOMRIGHT", -26, 4)
  results:Hide()
  local resultsChild = CreateFrame("Frame", nil, results)
  resultsChild:SetSize(PAGE_W - 26, 10)
  results:SetScrollChild(resultsChild)
  search.results, search.resultsChild = results, resultsChild
  local function MoveTo(w, parent)
    if w.SetParent then w:SetParent(parent) end
  end
  local function ShowResults(y)
    for _, pg in ipairs(pages) do pg:Hide() end
    for _, t in ipairs(tabs) do
      t.selected:Hide()
      t.text:SetFontObject(t.small and "GameFontNormalSmall" or "GameFontNormal")
    end
    search.none:Hide()
    results:Show()
    if results.ScrollBar then
      results.ScrollBar:SetShown(resultsChild:GetHeight() > results:GetHeight() + 1)
    end
    if results.SetVerticalScroll then
      local range = math.max(0, (search.height or 0) - (results:GetHeight() or 0))
      results:SetVerticalScroll(math.max(0, math.min(range, y or 0)))
    end
  end
  -- (a page's name clicked in the list while searching: the results at that page's part; a page laid out by hand,
  -- itself)
  function search.Pick(n)
    local p = search.pages[n]
    if p and p.whole then
      if p.hit then ShowPage(n) end
    elseif search.any then
      ShowResults(p and p.resY and -p.resY - 8 or 0)
    end
  end
  -- Collapsed sections: a section's rows under its title hidden and everything after moved up (the rows the search
  -- knows, their places as laid out in row.y). `open`: every section shown (while the search is on).
  function O.Folded(row)
    local saved = ns.db and ns.db.optFold and ns.db.optFold[row.foldKey]
    if saved == nil then return row.foldDefault end
    return saved
  end
  function O.ApplyFolds(p, open)
    if not (p and (p.folds or p.whens)) or p.whole then return end
    local shift, folded = 0, false
    local rows = p.rows
    for i, row in ipairs(rows) do
      if row.header then
        folded = not open and row.foldKey ~= nil and O.Folded(row) or false
        if row.foldButton then row.foldButton.sign:SetText(folded and "+" or "-") end
      end
      local hide = (folded and not row.header) or (row.when ~= nil and not row.when())
      row.foldHid = hide or nil -- (O.EnforceFolds: kept hidden whatever its own refresh shows)
      local y = row.y + shift
      for k = 0, #(row.extras or {}) do
        local w = k == 0 and row.w or row.extras[k]
        if hide then
          if not w.agpsFoldHid and (not w.IsShown or w:IsShown()) then
            w.agpsFoldHid = true
            w:Hide()
          elseif w.agpsFoldHid and w.IsShown and w:IsShown() then
            w:Hide() -- (shown again by its own refresh: a dropdown's, a slider's)
          end
        else
          if w.agpsFoldHid then
            w.agpsFoldHid = nil
            w:Show()
          end
          if w.padY then w.padY = y end
        end
      end
      if hide then
        local nxt = rows[i + 1]
        if not row.whenH then shift = shift + math.max(0, nxt and (row.y - nxt.y) or row.h) end
      else
        row.w:SetPoint("TOPLEFT", row.x, y)
        if row.whenH then shift = shift - row.whenH end -- (a note `shown` lets in: no room was kept for it)
        if row.grow then shift = shift - row.grow() end -- (a table grown past its laid-out rows: item 175)
      end
    end
    if p.child.agpsFullH then p.child:SetHeight(math.max(10, p.child.agpsFullH - shift)) end
  end
  -- A page laid out by hand (`whole`, no folds): every row after the one of widget `w` moved down `delta` from where it
  -- was laid out, the page as much taller (item 175: the quick buttons' table grown by the searches on the map).
  function O.ShiftRowsAfter(p, w, delta)
    if not (p and p.rows) then return false end
    local after = false
    for _, row in ipairs(p.rows) do
      if after then
        local y = row.y - delta
        row.w:SetPoint("TOPLEFT", row.x, y)
        for k = 0, #(row.extras or {}) do
          local x = k == 0 and row.w or row.extras[k]
          if x and x.padY then x.padY = y end
        end
      elseif row.w == w then
        after = true
      end
    end
    local child = p.child
    if child and child.agpsFullH then
      child.agpsBaseH = child.agpsBaseH or child.agpsFullH
      child:SetHeight(math.max(10, child.agpsBaseH + delta))
    end
    return after
  end
  function O.ApplyAllFolds(open)
    for n = 1, #pages do O.ApplyFolds(search.pages[n], open) end
  end
  -- A collapsed section's rows kept hidden after the controls' refreshes (O.Apply, O.Refresh): those show or hide
  -- their own widgets by their settings (a dropdown by the controller UI, the width slider by Any shape), which put a
  -- collapsed section's dropdowns back over the open section under it (Kooki3z 2026-11-30, Options > Map: the map
  -- style's "OpenMap" over Center map opacity, a "Blue" color under Faint art). Not while searching: every row is open.
  function O.EnforceFolds()
    if search.on then return end
    for n = 1, #pages do
      local p = search.pages[n]
      if p and p.rows and not p.whole then
        for _, row in ipairs(p.rows) do
          if row.foldHid then
            for k = 0, #(row.extras or {}) do
              local w = k == 0 and row.w or row.extras[k]
              if w and w.IsShown and w:IsShown() then
                w.agpsFoldHid = true -- (shown again when its section opens; its refresh then says if it stays)
                w:Hide()
              end
            end
          end
        end
      end
    end
  end
  function O.ToggleFold(p, row)
    if search.on or not ns.db then return end
    ns.db.optFold = ns.db.optFold or {}
    ns.db.optFold[row.foldKey] = not O.Folded(row)
    O.ApplyFolds(p)
    O.Refresh() -- (a section opened: its rows shown or hidden by their settings again)
    ShowPage(currentPage)
  end
  -- The built-in page `id` shown at its section titled `title` (opened if collapsed, scrolled to its title): the
  -- Quest Route button's "Quest Route options...". The page alone when there's no such section; false with no page.
  function O.ShowSection(id, title)
    local pg = O.pages[id]
    local p = pg and search.pages[pg.index]
    if not p then return false end
    local at
    for _, row in ipairs(p.rows) do
      if not at and row.header and row.w.GetText and row.w:GetText() == title then at = row end
    end
    if at and at.foldKey and O.Folded(at) and ns.db and not search.on then
      ns.db.optFold = ns.db.optFold or {}
      ns.db.optFold[at.foldKey] = false
      O.ApplyFolds(p)
    end
    ShowPage(pg.index)
    if at and pg.scroll.SetVerticalScroll then
      local y = -(at.w.padY or at.y) - 8
      local range = math.max(0, (p.child:GetHeight() or 0) - (pg.scroll:GetHeight() or 0))
      pg.scroll:SetVerticalScroll(math.max(0, math.min(range, y)))
    end
    return true
  end
  -- Setting `key`'s row on its built-in page (its control the row's own or one of its extras): the page's search info,
  -- O.pages' entry and the row, or nil.
  function O.SettingRow(key)
    for _, c in ipairs(O.settingControls) do
      if c.key == key and not c.mirror and c.page then
        local pg = O.pages[c.page]
        local p = pg and search.pages[pg.index]
        if p then
          for _, row in ipairs(p.rows) do
            local hit = row.w == c.control
            for _, x in ipairs(row.extras or {}) do hit = hit or x == c.control end
            if hit then return p, pg, row, c end
          end
        end
      end
    end
    return nil
  end
  -- The options at setting `key`'s section (O.ShowSection), scrolled to show its row, and the row lit a moment
  -- (O.GlowRow): a map tip's Open Settings (MapTips.lua, item 274, Kooki3z 2026-12-11). False with no such row.
  function O.ShowSettingRow(key)
    local p, pg, row, c = O.SettingRow(key)
    if not row then return false end
    O.ShowSection(c.page, c.section)
    local y = -(row.w.padY or row.y)
    if pg.scroll.SetVerticalScroll and pg.scroll.GetVerticalScroll then
      local view = pg.scroll:GetHeight() or 0
      local at = pg.scroll:GetVerticalScroll() or 0
      if y < at or y + (row.h or 26) > at + view then -- (out of view: a third of the way down)
        local range = math.max(0, (p.child:GetHeight() or 0) - view)
        pg.scroll:SetVerticalScroll(math.max(0, math.min(range, y - view / 3)))
      end
    end
    O.GlowRow(p.child, row)
    return true
  end
  -- Whether built-in page `id` has a section titled `title` (the map menu's flyouts' "All settings for this..." links,
  -- MenuFlyouts.lua: the tests check each one lands on a real section).
  function O.HasSection(id, title)
    local pg = O.pages[id]
    local p = pg and search.pages[pg.index]
    if not p then return false end
    for _, row in ipairs(p.rows) do
      if row.header and row.w.GetText and row.w:GetText() == title then return true end
    end
    return false
  end
  function O.Search(text)
    local words = {}
    for w in tostring(text or ""):lower():gmatch("%S+") do
      local word = w:gsub("%p+", "") -- (the loop's own variable is never set: an error under a newer Lua)
      if word ~= "" then words[#words + 1] = word end
    end
    local on = #words > 0
    search.on = on or nil
    if on then O.ApplyAllFolds(true) end -- (every section open: the search finds what's collapsed)
    local y, any, firstWhole = -12, false, nil
    for n = 1, #pages do
      local p = search.pages[n]
      if p then
        local pageHit = on and Matches(p.text, words)
        local hit = not on or pageHit
        p.resY = nil
        if p.heading then p.heading:Hide() end
        if p.whole then
          if on and not pageHit then
            local all = { p.text }
            for _, g in ipairs(p.groups) do all[#all + 1] = g.text end
            hit = Matches(table.concat(all, " "), words)
          end
          if on and hit and not firstWhole then firstWhole = n end
        else
          for _, g in ipairs(p.groups) do
            g.show = not on or pageHit or Matches(g.text, words) or (g.section ~= nil and Matches(g.section.text, words))
            g.some = nil
          end
          hit = not on
          for _, g in ipairs(p.groups) do
            if g.show and #g.rows > 0 then
              hit = true
              if g.section then g.section.some = true end
            end
          end
          if on and hit then -- (the page's name over its matches)
            if not p.heading then
              p.heading = resultsChild:CreateFontString(nil, "ARTWORK", "GameFontHighlightLarge")
              p.heading:SetText(p.name)
            end
            if any then y = y - 14 end
            p.heading:SetPoint("TOPLEFT", 16, y)
            p.heading:Show()
            p.resY = y
            y = y - 30
            any = true
          end
          local top = y
          for _, row in ipairs(p.rows) do
            local g = row.group
            local vis = g.show or (row.header and g.some) or false
            if row.when and not row.when() then vis = false end
            SetShownFor(row.w, vis)
            for _, e in ipairs(row.extras or {}) do SetShownFor(e, vis) end
            local to = on and vis and resultsChild or p.child
            if row.at ~= to then
              row.at = to
              MoveTo(row.w, to)
              for _, e in ipairs(row.extras or {}) do MoveTo(e, to) end
            end
            if not (on and vis) then
              row.w:SetPoint("TOPLEFT", row.x, row.y)
              row.w.padResY = nil
            else
              if row.header and y < top then y = y - 10 end
              row.w:SetPoint("TOPLEFT", row.x, y)
              row.w.padResY = y -- (its place in the results, for a controller: PadOptions' PO.Area)
              y = y - row.h
              if row.header then y = y - 2 end
            end
          end
        end
        p.hit = hit
        if p.tab and p.tab.SetAlpha then p.tab:SetAlpha(hit and 1 or 0.35) end
      end
    end
    search.any = on and any or nil
    search.height = -y + 16
    resultsChild:SetHeight(math.max(10, search.height))
    if not on then
      results:Hide()
      O.ApplyAllFolds()
      ShowPage(currentPage)
    elseif any then
      ShowResults(0)
    elseif firstWhole then
      results:Hide()
      ShowPage(firstWhole)
    else -- (nothing matches: no page, and a line saying so)
      results:Hide()
      for _, pg in ipairs(pages) do pg:Hide() end
      search.none:Show()
    end
    return not on or any or firstWhole ~= nil
  end
  search.none = area:CreateFontString(nil, "ARTWORK", "GameFontDisable")
  search.none:SetPoint("TOP", 0, -40)
  search.none:SetText(L["No settings found."])
  search.none:Hide()
  do -- (the box: the game's search box where the client has it, its "Search" in it while it's empty)
    local okB, box = pcall(CreateFrame, "EditBox", "AzerothGPSOptionsSearch", f, "SearchBoxTemplate")
    if not (okB and box) then box = CreateFrame("EditBox", "AzerothGPSOptionsSearch", f, "InputBoxTemplate") end
    box:SetSize(200, 20)
    box:SetPoint("TOPRIGHT", f, "TOPRIGHT", -14, -32)
    if box.SetAutoFocus then box:SetAutoFocus(false) end
    local function Changed(self)
      search.changes = (search.changes or 0) + 1 -- (seen run: the controller's keyboard, PadOptions' PO.KeysTarget)
      local ok, err = pcall(O.Search, self:GetText())
      if not ok and ns.Print then ns.Print(tostring(err)) end
    end
    if box.HookScript and box.GetScript and box:GetScript("OnTextChanged") then
      box:HookScript("OnTextChanged", Changed) -- (the template's own keeps its "Search" and its clear button right)
    else
      box:SetScript("OnTextChanged", Changed)
    end
    box:SetScript("OnEscapePressed", function(self)
      self:SetText("")
      self:ClearFocus()
    end)
    box:SetScript("OnEnterPressed", function(self) self:ClearFocus() end)
    search.box = box
  end

  f:SetScript("OnShow", function()
    ns.LiftPopup(f) -- (over the map opened out of the minimap square; this script replaced RegisterPopup's hook)
    O.layerWindow = "map" -- (Map icons' switches: the GPS map's layers each time the options open, 1.4.16)
    O.layerSig = ns.LayerSetsSig and ns.LayerSetsSig(GPS()) or nil
    FitList(listEnd) -- (the list's height is known once the window is laid out)
    if search.on then -- (opened again: everything, the box empty)
      if search.box.SetText then search.box:SetText("") end
      O.Search("")
    end
    for _, refresh in ipairs(controls) do refresh() end
    O.ApplyAllFolds()
    O.EnforceFolds()
    ShowPage(currentPage)
    O.RefreshNewTags()
  end)
  -- ("New" tags follow their rows: a section folded or opened, the search's results)
  for _, name in ipairs({ "ApplyFolds", "Search" }) do
    local fn = O[name]
    local function After(...)
      O.RefreshNewTags()
      return ...
    end
    O[name] = function(...) return After(fn(...)) end
  end
  O.BuildBreathe(f)
  ShowPage(currentPage)
  O.BuildBreathe(f)
  O.RefreshNewTags()
  f:Hide()
  return f
end

-- Companion addons' option pages (API.AddOptionsPage): { owner, title, build }, in the order added; a page is its
-- owner's and title's (an addon can have several: "General", "History"...).
O.plugins = {}
-- An addon's section name: its name less "AzerothGPS" ("AzerothGPS_Example", "AzerothGPS Example" -> "Example").
function O.SectionName(owner)
  local s = tostring(owner or "?")
  local short = s:gsub("^AzerothGPS[%s_%-%.:]*", "")
  return short ~= "" and short or s
end
-- A section of controls another addon puts on the Tools page (the dev addon's map editor), before Pins: build(ui), ui
-- the page's own helpers (header, note, check, slider, place, Button, Key, also, AddText, controls). Added before the
-- window is built (it's built once).
O.toolsSections = O.toolsSections or {}
function O.AddToolsSection(build)
  O.toolsSections[#O.toolsSections + 1] = build
end

function O.AddPage(owner, title, build)
  if type(build) ~= "function" then return false end
  title = tostring(title or "General")
  local entry
  for _, e in ipairs(O.plugins) do
    if e.owner == owner and e.title == title then entry = e end
  end
  if entry then
    entry.build = build
  else
    entry = { owner = owner, title = title, build = build }
    O.plugins[#O.plugins + 1] = entry
  end
  if O.prebuild then O.FinishPrebuild() end -- (being built ahead: finished first, its pages then whole)
  if window and O.BuildPluginPage then O.BuildPluginPage(entry) end -- (the window built already: added now)
  return true
end
-- A section on the Help page, under its "Tutorial" header (1.2.0: the in-game tutorial's replay list): `id` a name of
-- your own ("tutorial"), build(ui) as a companion page's (ui.header, note, check, slider, button, choice, dropdown,
-- text, place; ui.page the section's own frame, laid out from its top). Built with the window, or at once when it's
-- built already; the same id again builds that section again. Sections show in the order first registered; the
-- "Tutorial" header shows while there's at least one.
O.helpSections = {}
function O.RegisterHelpSection(id, build)
  if type(build) ~= "function" then return false end
  id = tostring(id or "tutorial")
  local entry
  for _, e in ipairs(O.helpSections) do
    if e.id == id then entry = e end
  end
  if entry then
    entry.build = build
  else
    entry = { id = id, build = build }
    O.helpSections[#O.helpSections + 1] = entry
  end
  if window and O.BuildHelpSection then O.BuildHelpSection(entry) end -- (the window built already: added now)
  return true
end
-- Open the options at the page titled `title`: `owner`'s when given, else AzerothGPS's own, else a plugin's. False
-- when there's none.
function O.ShowPage(title, owner)
  window = window or BuildWindow()
  window:Show()
  return title == nil or O.ShowPageNamed(title, owner)
end
-- The options window made (hidden) if it isn't yet: the map menu's flyouts read its controls (O.SettingSpec).
function O.EnsureBuilt()
  window = window or BuildWindow()
  return window
end
-- Setting `key`'s control on its options page: { key, page, section, spec } (spec: { kind = "check" | "slider" |
-- "choice", label, tip, get, set, enabled, ... }, the control's own reading and setting), or nil. The map menu's
-- flyouts (MenuFlyouts.lua) are a second control for it this way, never a copy of how it's set.
function O.SettingSpec(key)
  O.EnsureBuilt()
  for _, c in ipairs(O.settingControls) do
    if c.key == key and not c.mirror and c.spec then return c end
  end
  return nil
end
-- Open the options at built-in page `id`'s section titled `title` (O.ShowSection).
function O.ShowSettingsAt(id, title)
  window = window or BuildWindow()
  window:Show()
  return O.ShowSection(id, title)
end
-- Open the options at setting `key`'s own row, lit a moment (O.ShowSettingRow). False with no such setting.
function O.ShowSettingAt(key)
  window = window or BuildWindow()
  window:Show()
  return O.ShowSettingRow(key)
end
-- A row lit (a soft gold band behind it) and faded in and out O.GLOW_PULSES times over O.GLOW_SECONDS, then hidden. One
-- band, moved to the row each time; while it shows, only its alpha changes each frame (no layout).
O.GLOW_SECONDS, O.GLOW_PULSES, O.GLOW_ALPHA = 1.5, 2, 0.35
function O.GlowRow(child, row)
  local g = O.rowGlow
  if not g then
    g = CreateFrame("Frame", nil, child)
    g.tex = g:CreateTexture(nil, "BACKGROUND")
    g.tex:SetAllPoints(g)
    g.tex:SetColorTexture(1, 0.82, 0, 1)
    g:EnableMouse(false)
    g:SetScript("OnUpdate", function(self, dt)
      self.t = (self.t or 0) + (dt or 0)
      if self.t >= O.GLOW_SECONDS then
        self:Hide()
        return
      end
      local ph = (self.t / O.GLOW_SECONDS) * O.GLOW_PULSES % 1 -- (each pulse: up then down)
      self:SetAlpha(O.GLOW_ALPHA * (ph < 0.5 and ph * 2 or (1 - ph) * 2))
    end)
    O.rowGlow = g
  end
  if g:GetParent() ~= child then g:SetParent(child) end
  g:ClearAllPoints()
  g:SetPoint("TOPLEFT", child, "TOPLEFT", 8, (row.w.padY or row.y) + 3)
  g:SetSize((O.PAGE_W or 520) - 50, (row.h or 26) + 2)
  g:SetFrameLevel(child:GetFrameLevel() or 1) -- (the page's own level: under its controls)
  g.row, g.t = row, 0
  g:SetAlpha(0)
  g:Show()
  return g
end

-- Every option back to its default (the window's Reset to defaults, once its question is answered Yes).
function O.ResetToDefaults()
  ns.settings.gps = CopyTable(ns.DEFAULTS.gps)
  Apply()
end
-- Profiles (Options > Profiles; Core.lua's ns.UseProfile). Not while the tutorial runs: it holds the options it found
-- to put them back after.
function O.ProfilesHeld()
  return ns.Tutorial ~= nil and ns.Tutorial.run ~= nil
end
-- A new profile from the options as they are, this character on it. False (and why, in chat) when the name is taken.
function O.NewProfile(name)
  name = (tostring(name or ""):gsub("^%s+", ""):gsub("%s+$", ""))
  if name == "" or O.ProfilesHeld() then return false end
  if name == "Default" or name == L["Default"] or (type(ns.db.profiles) == "table" and ns.db.profiles[name] ~= nil) then
    ns.Print(L["There's already a profile with that name."])
    return false
  end
  if not ns.NewProfile(name) then return false end
  Apply()
  return true
end
local function AskProfile(text, onYes)
  if not ns.Ask then onYes() return nil end
  O.profileAsk = ns.Ask("AzerothGPSProfileConfirm", text, nil, nil, onYes, nil, { strata = "FULLSCREEN_DIALOG" })
  return O.profileAsk
end
-- "Copy every option from <name> into this profile?" (`from` nil: Default)
function O.AskCopyProfile(from)
  if O.ProfilesHeld() then return nil end
  return AskProfile(Format(L["Copy every option from |cffffd100%s|r into this profile?"], from or L["Default"]), function()
    if ns.CopyProfile(from) then Apply() end
  end)
end
-- "Delete the profile <name>?": the one in use (never Default)
function O.AskDeleteProfile()
  local name = ns.ProfileName()
  if not name or O.ProfilesHeld() then return nil end
  return AskProfile(Format(L["Delete the profile |cffffd100%s|r? Characters using it go back to Default."], name), function()
    if ns.DeleteProfile(name) then Apply() end
  end)
end

-- "Reset all options to their defaults?" first: a click on the button alone changes nothing.
function O.AskReset()
  if not ns.Ask then return O.ResetToDefaults() end
  O.resetAsk = ns.Ask("AzerothGPSResetConfirm", L["Reset all options to their defaults?"], nil, nil,
    O.ResetToDefaults, nil, { strata = "FULLSCREEN_DIALOG" })
  return O.resetAsk
end

-- "Remove 1,234 unconfirmed herbs and ore?" first (Options > Map icons' button): a click alone removes nothing.
function O.AskRemoveUnconfirmed()
  local Lay = ns.Layers
  local n = Lay.UnconfirmedCount()
  local function Done(removed)
    if removed and ns.Print then ns.Print(Format(L["Removed %s unconfirmed herbs and ore."], Lay.GM2Thousands(removed))) end
    if O.Refresh then O.Refresh() end
  end
  if n == 0 then return nil end
  if not ns.Ask then return Done(Lay.RemoveUnconfirmed()) end
  O.removeAsk = ns.Ask("AzerothGPSRemoveUnconfirmed",
    Format(L["Remove %s unconfirmed herbs and ore? These are the ones imported that you haven't gathered yet; the ones you gathered stay. This can't be undone."], Lay.GM2Thousands(n)),
    nil, nil, function() Done(Lay.RemoveUnconfirmed()) end, nil, { strata = "FULLSCREEN_DIALOG" })
  return O.removeAsk
end

function O.CurrentPage() return currentPage end -- (the page showing, by its place in the list)
-- (1.4.12, the load hitches) The window built ahead, a while after the login and out of a fight, a part a frame
-- (O.PREBUILD_MS each: O.BuildBreathe between its pages and rows), hidden; opened meanwhile, the rest is built at once.
-- Built in its first opening's frame it was 47 ms on the slow client.
O.PREBUILD = true
O.PREBUILD_AFTER = 10 -- s after the login
O.PREBUILD_MS = 4 -- ms of a frame
function O.BuildBreathe(f)
  local pb = O.prebuild
  if not (pb and pb.stop and coroutine.running() == pb.co) then return end
  if f and f:IsShown() then f:Hide() end -- (not seen till it's whole and opened)
  local clock = debugprofilestop
  if clock and clock() >= pb.stop then coroutine.yield() end
end
function O.FinishPrebuild()
  local pb = O.prebuild
  if not pb then return window end
  O.prebuild = nil
  pb.stop = nil -- (no more pauses)
  local ok, res = true, nil
  while ok and coroutine.status(pb.co) ~= "dead" do ok, res = coroutine.resume(pb.co) end
  if ok and res then window = res
  elseif not ok and geterrorhandler then geterrorhandler()(res) end
  return window or BuildWindow()
end
function O.Prebuild()
  if window or O.prebuild or not O.PREBUILD or not (C_Timer and C_Timer.After and debugprofilestop) then return false end
  if InCombatLockdown and InCombatLockdown() then -- (later: never in a fight)
    C_Timer.After(O.PREBUILD_AFTER, O.Prebuild)
    return false
  end
  local pb = { co = coroutine.create(BuildWindow) }
  O.prebuild = pb
  local function step()
    if O.prebuild ~= pb then return end -- (finished at once meanwhile: opened)
    if InCombatLockdown and InCombatLockdown() then return C_Timer.After(1, step) end
    pb.stop = debugprofilestop() + O.PREBUILD_MS
    local ok, res = coroutine.resume(pb.co)
    pb.stop = nil
    if not ok then
      O.prebuild = nil
      if geterrorhandler then geterrorhandler()(res) end
      return
    end
    if coroutine.status(pb.co) == "dead" then
      O.prebuild = nil
      if not window then window = res end
      return
    end
    C_Timer.After(0, step)
  end
  step()
  return true
end

function O.Toggle()
  window = window or BuildWindow()
  window:SetShown(not window:IsShown())
end

function O.Show()
  window = window or BuildWindow()
  window:Show()
end
function O.IsShown() return (window and window:IsShown()) and true or false end

---------------------------------------------------------------------------
-- Minimap button
---------------------------------------------------------------------------

-- Round the minimap's edge at its angle, or a square minimap's (GPS.MinimapSquare). Only while it's the minimap's own:
-- a button drawer that took it (EllesmereUI's, a bug report 2026-10-30: it came back out over the map at every
-- options change, and was dragged round in front of it) places it itself.
function O.ButtonOwned()
  return O.button and O.button:GetParent() == Minimap
end
local function PlaceButton()
  if not O.ButtonOwned() then return end
  local a = math.rad(ns.settings.minimap.angle)
  local r = (Minimap:GetWidth() / 2) + 5
  local x, y = math.cos(a), math.sin(a)
  if ns.GPS and ns.GPS.MinimapSquare and ns.GPS.MinimapSquare() then -- (on the square's edge)
    local q = math.max(math.abs(x), math.abs(y))
    x, y = x / q, y / q
  end
  O.button:ClearAllPoints()
  O.button:SetPoint("CENTER", Minimap, "CENTER", x * r, y * r)
end

function O.UpdateButton()
  -- (shown or hidden only when the setting changes: a drawer shows and hides it as it opens and closes)
  local hide = ns.settings.minimap.hide and true or false
  if O.buttonHide ~= hide then
    O.buttonHide = hide
    O.button:SetShown(not hide)
  end
  PlaceButton()
end

local function BuildButton()
  local b = CreateFrame("Button", "AzerothGPSMinimapButton", Minimap)
  b:SetSize(31, 31)
  b:SetFrameStrata("MEDIUM")
  b:SetFrameLevel(8)
  b:RegisterForClicks("LeftButtonUp", "RightButtonUp")
  b:RegisterForDrag("LeftButton")
  b:SetHighlightTexture("Interface\\Minimap\\UI-Minimap-ZoomButton-Highlight")

  local bg = b:CreateTexture(nil, "BACKGROUND")
  bg:SetTexture("Interface\\Minimap\\UI-Minimap-Background")
  bg:SetSize(20, 20)
  bg:SetPoint("CENTER")
  local icon = b:CreateTexture(nil, "ARTWORK")
  icon:SetTexture("Interface\\AddOns\\AzerothGPS\\Media\\Device") -- the device from the logo
  icon:SetSize(20, 20)
  icon:SetPoint("CENTER")
  local border = b:CreateTexture(nil, "OVERLAY")
  border:SetTexture("Interface\\Minimap\\MiniMap-TrackingBorder")
  border:SetSize(52, 52)
  border:SetPoint("TOPLEFT")

  b:SetScript("OnClick", function(_, mouse)
    if mouse == "RightButton" then
      O.Toggle()
    else
      -- (the map as the minimap: the click opens the map out and sends it back, as the square's logo does; asked
      -- 2026-11-11, "add back the left click to open map function to the minimap AzerothGPS icon in addition to the
      -- logo". It hid the square before.)
      local G = ns.GPS
      -- (a question waiting, the "?" by this button: the map opened with it up, as the "?" does)
      if G and G.AskWanted and G.AskWanted() and G.BringUpQuestion then G.BringUpQuestion() return end
      if GPS().shown and G and G.mmState and G.mmState.on and G.SetMinimapExpanded then
        if G.WorldMapWanted and G.WorldMapWanted() then G.ToggleMapView()
        else G.SetMinimapExpanded(not G.mmState.expanded) end
        return
      end
      GPS().shown = not GPS().shown
      Apply()
    end
  end)
  b:SetScript("OnDragStart", function(self)
    if not O.ButtonOwned() then return end
    self:SetScript("OnUpdate", function()
      local mx, my = Minimap:GetCenter()
      local cx, cy = GetCursorPosition()
      local scale = Minimap:GetEffectiveScale()
      ns.settings.minimap.angle = math.deg(math.atan2(cy / scale - my, cx / scale - mx))
      PlaceButton()
    end)
  end)
  b:SetScript("OnDragStop", function(self) self:SetScript("OnUpdate", nil) end)
  b:SetScript("OnEnter", function(self)
    GameTooltip:SetOwner(self, "ANCHOR_LEFT")
    GameTooltip:SetText("AzerothGPS", 1, 1, 1)
    local G = ns.GPS
    if G and G.AskWanted and G.AskWanted() then
      ns.TipAction(GameTooltip, L["A question is waiting: click to answer"], true)
    elseif GPS().shown and G and G.mmState and G.mmState.on then
      ns.TipAction(GameTooltip, G.WorldMapWanted and G.WorldMapWanted()
        and L["Left-click: the game's world map, with the GPS map in it."]
        or L["Left-click: the whole map window, to set a route."], true)
    else
      ns.TipAction(GameTooltip, L["Left-click: show/hide the GPS"])
    end
    ns.TipAction(GameTooltip, L["Right-click: options"])
    if O.ButtonOwned() then ns.TipAction(GameTooltip, L["Drag: move this button"]) end
    GameTooltip:Show()
  end)
  b:SetScript("OnLeave", GameTooltip_Hide)
  return b
end

---------------------------------------------------------------------------
-- Game options (Esc > Options > AddOns)
---------------------------------------------------------------------------

local function RegisterGameOptions()
  if not (Settings and Settings.RegisterCanvasLayoutCategory and Settings.RegisterAddOnCategory) then return end
  local panel = CreateFrame("Frame")
  panel.name = "AzerothGPS"
  local t = panel:CreateFontString(nil, "ARTWORK", "GameFontNormalLarge")
  t:SetPoint("TOPLEFT", 16, -16)
  t:SetText("AzerothGPS")
  local d = panel:CreateFontString(nil, "ARTWORK", "GameFontHighlight")
  d:SetPoint("TOPLEFT", t, "BOTTOMLEFT", 0, -8)
  d:SetText(L["Car-GPS style map and navigation. Settings are in the AzerothGPS window."])
  local open = ns.UI.NewButton(panel)
  open:SetSize(200, 24)
  open:SetPoint("TOPLEFT", d, "BOTTOMLEFT", 0, -12)
  open:SetText(L["Open AzerothGPS options"])
  open:SetWidth(math.max(200, (open:GetTextWidth() or 0) + 24))
  open:SetScript("OnClick", function()
    -- (not with the game's controller UI on: a game panel hidden by an addon is forbidden there, GPS.PanelsHeld)
    local held = ns.GPS and ns.GPS.PanelsHeld and ns.GPS.PanelsHeld(true)
    if not held and SettingsPanel and SettingsPanel:IsShown() then HideUIPanel(SettingsPanel) end
    O.Show()
  end)
  local category = Settings.RegisterCanvasLayoutCategory(panel, "AzerothGPS")
  Settings.RegisterAddOnCategory(category)
end

function O.Init()
  O.button = BuildButton()
  O.UpdateButton()
  pcall(RegisterGameOptions)
  if C_Timer and C_Timer.After then C_Timer.After(O.PREBUILD_AFTER, O.Prebuild) end
end

-- The performance knobs, registered at the file's end: their constants are all in by now, this file's own too
-- (O.PREBUILD, above).
O.RegisterKnobs()
-- (a knob whose constants aren't there has no row, so no New tag)
for _, key in ipairs({ "perfLoadLater" }) do
  if not O.KNOB_BY_KEY[key] then O.NEW_TAGS[key] = nil end
end
