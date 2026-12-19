-- A controller on the map (asked 2026-11-16: "for the next AzerothGPS version lets plan on full controller support";
-- docs/controller-plan.md, phase 1). The client lets an addon's frames have no gamepad events of their own
-- (EnableGamePadButton / EnableGamePadStick are protected), so: the pad's buttons are override bindings of ours, owned
-- by a frame of ours, set only while the map is open and out of combat, and cleared before combat's lockdown
-- (PLAYER_REGEN_DISABLED), on close and on logout; the right stick, when it pans, is read by polling
-- (C_GamePad.GetDeviceMappedState). Nothing of Blizzard's is shown, hidden, moved or marked, ever: the game's
-- controller UI runs its own protected code as its panels show, and anything an addon touched there gets blocked
-- (1.2.2's world map, AzerothGPS#508's group finder eye).
--
-- While bound: A sets a stop at the reticle (the map's middle), or routes to the icon under it; X removes the stop
-- under it ("Remove?", then A); B backs out (a question's No, "Remove?", a menu, then the map); LT / RT zoom out and in;
-- the D-pad pans; the left stick press recenters on you. A question up:
-- A is its Yes, B its No. A legend of these on the map. The player's own "Show/Hide AzerothGPS" key opens the map; once,
-- with a pad first active, the player is offered a pad button for it (and any time with /agps pad). Drawing a farming
-- area: A marks a corner at the reticle, X takes the last one off, Y finishes (A on the first corner too), B cancels.
-- The route's jumps and swims (item 96, 1.4.1): LB + A picks them one at a time (the view on each, a ring and its
-- tooltip); the D-pad or LB + A again the next, X (or A) the right-click's avoid, Y takes the last avoid back, B done.
local _, ns = ...
local L = ns.L
local Pad = {}
ns.Pad = Pad

Pad.OWNER = "AzerothGPSPadOwner" -- our own frame: the override bindings' owner (never UIParent)
-- The map's controls a pad drives, and their buttons (the pad's keys, GamepadConstants.lua): Options > Controller lists
-- them, each one changeable, saved per profile (settings.gps.padBinds: [action] = key, the defaults left out; asked
-- 2026-11-16, "add a new Controller section and make a keybinding list for each map control for the controller there").
-- `game`: a binding of the game's own (the player's key for Show/Hide AzerothGPS), not one of the map's overrides.
-- The defaults (asked 2026-11-16: "update the default controller settings to what you think would be most optimal"):
-- the face buttons for the map's own (A a stop, B back, X remove, Y the map menu), the triggers zoom, the D-pad pans,
-- the stick presses recenter and open Options; LB alone Select (an entrance's map, Confirm Route), RB alone View
-- Controls; LB with a face button the route's own (+ X Clear Route, + Y Quest Route), so the one that loses a route is
-- never a single press. Back: Show/Hide GPS (the game's binding). Start: Pause/Unpause (1.3.9, asked 2026-11-18: "Make
-- a new controller action 'Pause/Unpause' default keybind to Start button"; it was Pause Routing on LB + B: the same
-- control, id "pause", renamed and moved, so a button the player gave it is kept, and Start given to another control
-- by the player keeps it, Pause/Unpause then on none: Pad.Key's step-aside).
Pad.ACTIONS = {
  { "select", "PAD1", L["Set a stop, or route to the icon"] },
  { "yes", "PAD1", L["Yes on a question"] },
  { "remove", "PAD3", L["Remove a stop"] },
  { "back", "PAD2", L["Back"] }, -- (asked 2026-11-16: "Back, close the map, No is now Back")
  -- (asked 2026-11-16: "Need a clear route key binding for controller": the map's Clear Route, no button by default)
  { "clear", "PADLSHOULDER+PAD3", L["Clear Route"] },
  -- (asked 2026-11-16: "I want quest route and pause route to allow be assignable actions"; no button by default)
  { "questRoute", "PADLSHOULDER+PAD4", L["Quest Route"] },
  { "pause", "PADFORWARD", L["Pause/Unpause"] },
  -- (asked 2026-11-16: "Need another action to do the same action as left click to open dungeon maps for example")
  -- (named Select, the stop's control Set Stop again: asked 2026-11-16, "Change the name of Open to Select and the
  -- existing Select to Set Stop")
  { "click", "PADLSHOULDER", L["Select"] },
  -- (asked 2026-11-16: "a controller action button (if bound) that opens a overlay ... show the controller image over a
  -- black faded background ... stays visible for 10 secs and fades away over the next 5 secs ... called View Controls")
  { "viewControls", "PADRSHOULDER", L["View Controls"] },
  { "zoomIn", "PADRTRIGGER", L["Zoom in"] },
  { "zoomOut", "PADLTRIGGER", L["Zoom out"] },
  { "panUp", "PADDUP", L["Pan up"] },
  { "panDown", "PADDDOWN", L["Pan down"] },
  { "panLeft", "PADDLEFT", L["Pan left"] },
  { "panRight", "PADDRIGHT", L["Pan right"] },
  { "recenter", "PADLSTICK", L["Recenter on you"] },
  { "toggle", "PADBACK", L["Show/Hide GPS"], game = true },
  -- (asked 2026-11-16: "need a map menu button and when it opens the map pan controls navigate the buttons, Set a stop
  -- button selects the map icon. Pressing the map menu controller button again closes it")
  { "menu", "PAD4", L["Map menu"] },
  -- (asked 2026-11-16: "Need a way to open options page with a controller"; Options then moves with the pad itself,
  -- PadOptions.lua)
  { "options", "PADRSTICK", L["Options"] },
  -- (item 96, Kooki3z for 1.4.1: "controller support for the right-click avoids on jumps and swims"; a route's own
  -- control, so LB with a face button as Clear Route and Quest Route are: Pad.StartPick)
  { "avoids", "PADLSHOULDER+PAD1", L["Pick a jump or swim on the route"] },
  -- (1.4.11, item 277: the map's two saved layouts, GPSFrame's G.SwitchMapLayout; no button by default)
  { "mapLayout", nil, L["Switch Map Layout"] },
}
-- Pairs (asked 2026-11-16: "need to support 2 selections like LT + A"): a binding is a key, or a modifier and a key
-- ("PADLTRIGGER+PAD1"). The modifier is read from the pad's state as the key is pressed (C_GamePad; nothing of the
-- game's own modifier emulation changed). A modifier that has a hold of its own (LT zooms out) starts it only after
-- it's held MOD_HOLD_DELAY alone; a pair pressed meanwhile cancels it till it's let go.
Pad.MODIFIERS = { PADLTRIGGER = true, PADRTRIGGER = true, PADLSHOULDER = true, PADRSHOULDER = true }
Pad.MOD_HOLD_DELAY = 0.3 -- seconds
-- Held bindings (asked 2026-11-16: "support a 'hold' keybinding, holding a key more than 2 seconds. This is allows the
-- same key to do 2 different actions so A could be 1 control and A (hold) would be another. Defined by a check box
-- next to the controller key binding"): settings.gps.padHold[action] = true. Such a control fires once its button (or
-- pair) has been held HOLD_SECONDS, once; a button with a held control does its other one when let go sooner (a button
-- with none still acts as it's pressed). The pan and zoom controls, done while held, can't be held ones.
Pad.HOLD_SECONDS = 2
function Pad.IsHold(id)
  local h = ns.settings and ns.settings.gps and ns.settings.gps.padHold
  return h and h[id] and true or false
end
-- a control's binding in the pad's own labels, "(hold)" after a held one
function Pad.ActionLabel(id)
  local t = Pad.BindLabel(Pad.Key(id))
  if Pad.IsHold(id) then t = t .. " " .. L["(hold)"] end
  return t
end
-- The game's own gamepad modifiers (asked 2026-11-16: "Back is already taken by default controller controls though"):
-- the client's cvars GamePadEmulateShift / Ctrl / Alt (in Wow.exe's cvar list, "GamePad button that should emulate the
-- Shift key", "none" when unset), read and never changed. A button set as one makes a true game binding with the next
-- button ("SHIFT-PADBACK", shown "LT + Back"): the Show/Hide key, working with the map closed and taking no button
-- from the game's own play.
Pad.EMULATE = { SHIFT = "GamePadEmulateShift", CTRL = "GamePadEmulateCtrl", ALT = "GamePadEmulateAlt" }
-- { [pad key] = "SHIFT" | "CTRL" | "ALT" } as set in the game's Gamepad settings now
function Pad.GameMods()
  local out = {}
  local C = rawget(_G, "C_CVar")
  local get = (type(C) == "table" and C.GetCVar) or rawget(_G, "GetCVar")
  if not get then return out end
  for mod, cvar in pairs(Pad.EMULATE) do
    local ok, v = pcall(get, cvar)
    if ok and type(v) == "string" and v:find("^PAD") then out[v] = mod end
  end
  return out
end
-- a game binding's modifiers ({ "SHIFT", ... }) and its pad key: "SHIFT-PADBACK" -> { "SHIFT" }, "PADBACK"
function Pad.GameSplit(bind)
  local mods = {}
  if type(bind) ~= "string" then return mods, bind end
  local rest = bind
  while true do
    local m, r = rest:match("^(%u+)%-(.+)$")
    if not (m and (m == "SHIFT" or m == "CTRL" or m == "ALT")) then break end
    mods[#mods + 1] = m
    rest = r
  end
  return mods, rest
end
-- a binding's modifier (or nil) and its key
function Pad.Split(bind)
  if type(bind) ~= "string" then return nil, bind end
  local m, k = bind:match("^(PAD%w+)%+(PAD%w+)$")
  if m then return m, k end
  return nil, bind
end
-- the modifiers some pair uses now: { [key] = true }
function Pad.ChordMods()
  local out = {}
  for _, a in ipairs(Pad.ACTIONS) do
    local m = Pad.Split(Pad.Key(a[1]))
    if m and not a.game then out[m] = true end
  end
  return out
end
Pad.SHARED = { select = "yes", yes = "select" } -- (one button for both: a question up, its Yes; else the stop)
Pad.HELD = { panUp = true, panDown = true, panLeft = true, panRight = true, zoomIn = true, zoomOut = true }
-- (the MVP's names for its buttons, Pad.Press's)
Pad.LEGACY = { A = { "yes", "select" }, B = { "back" }, X = { "remove" }, Up = { "panUp" }, Down = { "panDown" },
  Left = { "panLeft" }, Right = { "panRight" }, LT = { "zoomOut" }, RT = { "zoomIn" }, LS = { "recenter" } }
Pad.CAPTURE_SECONDS = 8 -- Change: waits this long for a button
Pad.CANCEL_KEY = "PAD2" -- (B held CANCEL_HOLD: cancels a Change, as Escape does; a tap is B, bound)
Pad.CANCEL_HOLD = 1
Pad.PAN_UI = 320 -- UI units a second the D-pad pans at, held (and the right stick at full tilt)
Pad.ZOOM_TIMES = 2.2 -- the triggers zoom this many times a second, held
Pad.NEAR_UI = 14 -- the reticle is on an icon or a stop this near its middle (UI units)
Pad.CHECK_SECONDS = 0.25 -- how often whether the pad's buttons are wanted is looked at
Pad.PAN_STEP = 80 -- UI units a macro's pan moves the view, once a press
-- Each control as a macro line (asked 2026-11-16: "if the Player could make a macro instead and put that as a
-- controller binding to do the same function, add it as a indicator tool tip"): Options > Controller's "Macro" tag
-- shows it. The pan and zoom controls, done while held, are one step a press as a macro.
Pad.MACROS = {
  select = "/agps pad select", yes = "/agps pad yes", remove = "/agps pad remove", back = "/agps pad back",
  clear = "/agps clear", questRoute = "/agps questroute", pause = "/agps pause", click = "/agps pad click", viewControls = "/agps pad viewcontrols", recenter = "/agps pad recenter", toggle = "/agps toggle", menu = "/agps menu",
  options = "/agps options", avoids = "/agps pad avoids", mapLayout = "/agps layout",
  zoomIn = "/agps zoom in", zoomOut = "/agps zoom out",
  panUp = "/agps pan up", panDown = "/agps pan down", panLeft = "/agps pan left", panRight = "/agps pan right",
}
-- the "Macro" tag's tooltip: its lines (the first the title)
function Pad.MacroTip(id)
  local m = Pad.MACROS[id]
  if not m then return nil end
  local out = { string.format(L["Macro: %s"], m),
    L["Does the same as this control. Make a macro with that line, put it on an action bar, and bind that slot to a controller button in the game's Key Bindings."] }
  if Pad.HELD[id] then out[#out + 1] = L["As a macro it's one step a press."] end
  return out
end
-- a control by its name in a macro (/agps pad <name>, any case), or nil
function Pad.MacroId(name)
  name = type(name) == "string" and name:lower() or ""
  for _, a in ipairs(Pad.ACTIONS) do
    if a[1]:lower() == name then return a[1] end
  end
  return nil
end

local function S() return ns.settings and ns.settings.gps or {} end
local function G() return ns.GPS end

-- The pad active: the client's gamepad on and a device in use.
function Pad.Device()
  local C = rawget(_G, "C_GamePad")
  if type(C) ~= "table" or not C.GetActiveDeviceID then return nil end
  if C.IsEnabled then
    local ok, on = pcall(C.IsEnabled)
    if not ok or not on then return nil end
  end
  local ok, id = pcall(C.GetActiveDeviceID)
  if ok and id ~= nil and id ~= -1 then return id end
  return nil
end
-- Controller support on: the option (on by default) and a pad active.
function Pad.Active()
  return S().padControl ~= false and Pad.Device() ~= nil
end
local function InCombat()
  return (ns.inCombat or (InCombatLockdown and InCombatLockdown())) and true or false
end
-- The map open as a window (not only the minimap square), out of combat, with controller support on.
function Pad.MapOpen()
  local f = rawget(_G, "AzerothGPSFrame")
  local g = G()
  if not (f and f:IsShown() and g) then return false end
  if g.MinimapMode and g.MinimapMode() then return false end
  return true
end
function Pad.Wanted()
  -- (Options open: the pad is its, PadOptions.lua)
  -- (the first-run setup showing: the pad is its, Setup.lua)
  return Pad.Active() and Pad.MapOpen() and not InCombat() and not (Pad.Opt and Pad.Opt.Open())
    and not (ns.Setup and (ns.Setup.padBound or (ns.Setup.Shown and ns.Setup.Shown()))) -- (its own, or none: Setup.lua)
    and not (ns.Choices and ns.Choices.padBound) -- (a companion's choice menu with the focus: the pad is its, Choices.lua)
    and not (ns.NewMap and ns.NewMap.padBound) -- (a companion's own map with its controller on: the pad is its, NewMap.lua)
end

-- Our buttons the bindings click: "AnyDown" and "AnyUp", so a held D-pad or trigger is known.
Pad.held = {}
Pad.buttons = {}
local owner
local function Owner()
  if owner then return owner end
  owner = CreateFrame("Frame", Pad.OWNER, UIParent)
  owner:Hide() -- (never shown: only the bindings' owner and the events' listener)
  return owner
end
-- our button a key's binding clicks ("AzerothGPSPad_" .. key), made the first time it's bound
local function KeyButton(key)
  local b = Pad.buttons[key]
  if b then return b end
  b = CreateFrame("Button", "AzerothGPSPad_" .. key, Owner())
  b:RegisterForClicks("AnyDown", "AnyUp")
  b:SetScript("OnClick", function(_, _, down)
    if down ~= false then Pad.SawInput(true) end
    local g = G()
    if g and g.MarkActivity then g.MarkActivity() end -- (the map in use: its quiet clock, G.MinimapIdle)
    -- (a search brought up by this press, the map menu's Search or Find Herbs and Ore: its on-screen keyboard open on
    -- it at once, PadKeys.AfterPress; Kooki3z for 1.4.4: "if search or other text boxes that support the pop up
    -- keyboard are selected using a controller, automatically open the keyboard". Only a pad press here: the mouse's
    -- click and the keyboard's Quick Search never come this way)
    local PK = ns.PadKeys
    local before = PK and PK.ShownNow and PK.ShownNow()
    Pad.PressKey(key, down ~= false)
    if before then PK.AfterPress(before) end
  end)
  Pad.buttons[key] = b
  return b
end

-- An action's entry, and its button now (the saved one, else its default).
function Pad.Action(id)
  for _, a in ipairs(Pad.ACTIONS) do
    if a[1] == id then return a end
  end
  return nil
end
function Pad.Key(id)
  local a = Pad.Action(id)
  if not a then return nil end
  if a.game then -- (the game's own binding: the pad key it's on, if any)
    if Pad.IsHold(id) then return (S().padBinds or {})[id] end -- (held: watched by us, Pad.ToggleHoldTick)
    if GetBindingKey then
      local keys = { GetBindingKey("AZEROTHGPS_TOGGLE") }
      for _, k in ipairs(keys) do
        if type(k) == "string" and select(2, Pad.GameSplit(k)):find("^PAD") then return k end
      end
    end
    return (S().padBinds or {})[id]
  end
  local saved = S().padBinds
  local v = saved and saved[id]
  if v == Pad.UNBOUND then return nil end -- (a control with a button by default, taken off it: Pad.Unbind)
  if v then return v end
  -- (a default on a button the player gave another control the same way: that one's, this one on none; asked
  -- 2026-11-16, View Controls' new default RB where Pause Routing already was)
  if a[2] and saved then
    local hold = Pad.IsHold(id)
    for _, o in ipairs(Pad.ACTIONS) do
      if o[1] ~= id and Pad.SHARED[id] ~= o[1] and saved[o[1]] == a[2] and Pad.IsHold(o[1]) == hold then return nil end
    end
  end
  return a[2]
end
-- [key] = { { id, mod }, ... } for the map's own actions (not the game's binding), by the key pressed (a pair's own
-- key; its modifier `mod`), Yes before the stop
function Pad.KeyActions()
  local out = {}
  for _, a in ipairs(Pad.ACTIONS) do
    if not a.game then
      local m, k = Pad.Split(Pad.Key(a[1]))
      if k then
        out[k] = out[k] or {}
        local e = { id = a[1], mod = m, hold = Pad.IsHold(a[1]) or nil }
        if a[1] == "yes" then table.insert(out[k], 1, e) else out[k][#out[k] + 1] = e end
      end
    end
  end
  return out
end
-- a binding in the pad's own labels: "A", or "LT + A" for a pair
function Pad.BindLabel(bind)
  local gm, gk = Pad.GameSplit(bind)
  if #gm > 0 then -- (a game binding with the game's modifiers: "LT + Back", by the button set as Shift there)
    local by = {}
    for key, mod in pairs(Pad.GameMods()) do by[mod] = key end
    local parts = {}
    for _, mod in ipairs(gm) do
      parts[#parts + 1] = by[mod] and Pad.KeyLabel(by[mod]) or ({ SHIFT = L["Shift"], CTRL = L["Ctrl"], ALT = L["Alt"] })[mod]
    end
    parts[#parts + 1] = Pad.KeyLabel(gk)
    return table.concat(parts, " + ")
  end
  local m, k = Pad.Split(bind)
  if not k then return L["Not bound"] end
  if m then return Pad.KeyLabel(m) .. " + " .. Pad.KeyLabel(k) end
  return Pad.KeyLabel(k)
end

-- The bindings on or off as wanted; the reticle and the legend with them. Safe to call any time: in combat it only
-- clears (ClearOverrideBindings before the lockdown, PLAYER_REGEN_DISABLED).
Pad.bound = false
local function Locked() return InCombatLockdown and InCombatLockdown() and true or false end
-- With the game's controller UI on, the game keeps the controller's buttons for its own panels: a binding of ours
-- for Show/Hide GPS on one never runs ("No interface frame to focus!" on Back). Options says so and offers the macro
-- (asked 2026-11-16: "for Show/Hide GPS we need to explain why this won't work in controller UI mode but they can
-- create a macro and assign that to a button to open the map. Other functions are expected to work").
function Pad.ToggleBlocked()
  local g = G()
  return (g and g.ControllerUI and g.ControllerUI()) and true or false
end
-- (a red NOTICE: over it, the macro's line in yellow; asked 2026-11-16: "Add NOTICE: in red bold above that message and
-- make the /agps toggle part bold and yellow" (a line can't be part bold: the colors only))
Pad.TOGGLE_UI_NOTE = "|cffff4040" .. L["NOTICE:"] .. "|r\n"
  .. (L["With the game's controller UI on, the game keeps its buttons for its own panels: Show/Hide GPS can't be set on one. Make a macro with /agps toggle and put it on a controller button to open/close the map."]:gsub("/agps toggle", "|cffffd100/agps toggle|r"))
function Pad.Apply()
  if Pad.Opt then Pad.Opt.Apply() end -- (Options' own: PadOptions.lua)
  if ns.Setup and ns.Setup.PadApply and not ns.Setup.inPadApply then ns.Setup.PadApply() end -- (the setup's: Setup.lua)
  if ns.Choices and ns.Choices.PadApply and not ns.Choices.inPadApply then ns.Choices.PadApply() end -- (Choices.lua)
  if ns.NewMap and ns.NewMap.PadApply and not ns.NewMap.inPadApply then ns.NewMap.PadApply() end -- (NewMap.lua)
  -- (in the lockdown no binding call at all, not even a pcall'd one: it would be blocked and reported; they were
  -- cleared as the fight began)
  if Locked() then
    Pad.ShowMarks(false)
    return false
  end
  local want = Pad.Wanted()
  if want == Pad.bound then
    Pad.ShowMarks(want)
    return want
  end
  local o = Owner()
  if want then
    for key in pairs(Pad.KeyActions()) do
      KeyButton(key)
      pcall(SetOverrideBindingClick, o, true, key, "AzerothGPSPad_" .. key, "LeftButton")
    end
  else
    pcall(ClearOverrideBindings, o)
    Pad.held = {}
    Pad.raw, Pad.boundAt = {}, {}
    if Pad.pick then Pad.EndPick(true) end
  end
  Pad.bound = want
  if want then Pad.raw, Pad.rawFresh = {}, true end -- (what's down already isn't a press: Pad.RawScan)
  Pad.ShowMarks(want)
  if want then Pad.MaybeOffer() end
  return want
end
function Pad.Clear()
  if Pad.Opt then Pad.Opt.Clear() end
  if ns.Setup and ns.Setup.PadClear then ns.Setup.PadClear() end
  if ns.Choices and ns.Choices.PadClear then ns.Choices.PadClear() end
  if ns.NewMap and ns.NewMap.PadClear then ns.NewMap.PadClear() end
  if ns.Arrow and ns.Arrow.SvPadClear then ns.Arrow.SvPadClear() end -- (a flight's Is This Elwynn? offer: Arrow.lua)
  if owner and not Locked() then pcall(ClearOverrideBindings, owner) end
  Pad.bound, Pad.held, Pad.holds = false, {}, {}
  if Pad.pick then Pad.EndPick(true) end
  if Pad.WatchHolds then Pad.WatchHolds() end
  Pad.ShowMarks(false)
end

-- Controller input seen (asked 2026-11-16: "Only show the gamepad controls if controller input is detected"): a pad
-- button or the stick used; the mouse clicked or the game back on the keyboard (GAME_PAD_ACTIVE_CHANGED) hides them
-- again. The bindings stay on either way, so the first press works.
Pad.used = false
function Pad.SawInput(used)
  used = used and true or false
  if used == Pad.used then return end
  Pad.used = used
  if not used and Pad.focus then Pad.SetFocus(nil) end -- (the map menu's ring and its tooltip: the mouse's now)
  if not used and Pad.pick then Pad.EndPick(true) end -- (picking a jump or swim: the mouse's right-click now)
  Pad.ShowMarks(Pad.bound)
  if ns.PadKeys then ns.PadKeys.Refresh() end -- (the search's legend and keyboard: the controller's only)
  if Pad.Opt and Pad.Opt.UpdateLook then Pad.Opt.UpdateLook() end -- (Options' look too)
  if ns.Choices and ns.Choices.OnPadUsed then pcall(ns.Choices.OnPadUsed, used) end -- (a choice menu's ring too)
  local g = G()
  if g and g.RefreshDrawHint then g.RefreshDrawHint() end -- (drawing an area: its hint in the pad's or the mouse's words)
  -- (a flight's Is This Elwynn? offer: its Play button's A, and A itself, with the controller only; Arrow.lua)
  if ns.Arrow and ns.Arrow.SvPadApply and ns.Arrow.svOffer then pcall(ns.Arrow.SvPadApply) end
  -- (the first-run setup's hints and its A / B: the controller detected only; Setup.lua)
  if ns.Setup and ns.Setup.PadApply and ns.Setup.Shown and ns.Setup.Shown() and not ns.Setup.inPadApply then
    pcall(ns.Setup.PadApply)
  end
end
-- A controller detected: a device there and its input seen (the mouse not used since), as the map's marks show.
function Pad.Detected()
  return (Pad.used and Pad.Device() ~= nil) and true or false
end
-- A button going down on the pad, read from its state (C_GamePad), counts as its input seen: a press the game kept
-- (nothing of ours bound then: the setup's and the offer's A wait for the controller detected) still finds it. Looked
-- at with the bindings' check (CHECK_SECONDS) while a device is there and no input seen; a button down already as it's
-- first looked at (or held since) is not a press.
Pad.pollDown = nil
function Pad.DetectPoll()
  if Pad.used or Pad.Device() == nil then
    Pad.pollDown = nil
    return false
  end
  local downs = Pad.KeysDown()
  local before = Pad.pollDown
  Pad.pollDown = downs
  if not before then return false end
  for k in pairs(downs) do
    if not before[k] then
      Pad.pollDown = nil
      Pad.SawInput(true)
      return true
    end
  end
  return false
end

-- The reticle (the map's middle, where A acts) and the legend, both of ours.
local reticle, legend
function Pad.ShowMarks(on)
  on = on and Pad.used
  if not on and Pad.hovered then Pad.SetHovered(nil) end
  if not on and (Pad.routeHover or Pad.routeTip) then Pad.SetRouteHover(nil) end
  local g = G()
  local canvas = g and g.Canvas and g.Canvas()
  local f = rawget(_G, "AzerothGPSFrame")
  if on and canvas and not reticle then
    -- (the map's own crosshair's look, white, not a color of its own: asked 2026-11-16, "when controller support is on,
    -- the crosshair is changed to yellow, lets not do that"; hidden while the map's own is shown, G.crossShown)
    -- (on the map's crosshair's own layer, GPSFrame's G.crossLayer: over every map icon in every map mode, the world
    -- map's and other map addons' pins too, under the map's menus; on the canvas it was under them there. Kooki3z
    -- 2026-11-29: "this should always be on top")
    local host = g.crossLayer or canvas
    reticle = CreateFrame("Frame", nil, host)
    reticle:SetSize(20, 20)
    reticle:SetPoint("CENTER", host, "CENTER", 0, 0)
    reticle:SetFrameLevel((host:GetFrameLevel() or 1) + (host == canvas and 50 or 0))
    reticle:EnableMouse(false)
    reticle.agpsNoLook = true
    local h = reticle:CreateTexture(nil, "OVERLAY")
    h:SetColorTexture(1, 1, 1, 0.85)
    h:SetSize(18, 2)
    h:SetPoint("CENTER")
    local v = reticle:CreateTexture(nil, "OVERLAY")
    v:SetColorTexture(1, 1, 1, 0.85)
    v:SetSize(2, 18)
    v:SetPoint("CENTER")
    reticle.h, reticle.v = h, v
  end
  if on and f and not legend then
    legend = f:CreateFontString(nil, "OVERLAY", "GameFontHighlightSmall")
    legend:SetPoint("BOTTOM", f, "BOTTOM", 0, 48)
  end
  Pad.marksOn = on and true or false
  if reticle then reticle:SetShown(on and not (g and g.crossShown) and not Pad.MenuOpen() and true or false) end
  if not (on and Pad.MenuOpen()) then Pad.SetFocus(nil) end
  -- (the box on the map's left lists them instead, when it's on and fits; the line at the bottom otherwise, and with
  -- the map menu open: the box is hidden then)
  local boxed = Pad.UpdateBox(on)
  if legend then
    if on then legend:SetText(Pad.LegendText(true)) end
    legend:SetShown(on and not boxed and true or false)
  end
  Pad.reticle, Pad.legend = reticle, legend
end

-- The controller's buttons in a box on the map's left (asked 2026-11-16: "Have a option to show gamepad controls on the
-- map and show them with a light tinted background in this box area, map menu buttons would open on top of them or
-- maybe hide them when map menu is expanded"): one control a line, the most used first, on a dark see-through
-- panel, under the directions and over the map menu's buttons (GPSFrame's G.PadBoxRoom). Hidden while the map menu is
-- open (its own controls on the line at the bottom then). Fewer lines and "..." where they don't all fit; none at all
-- (the line at the bottom) without room for two.
Pad.BOX_PAD, Pad.BOX_LINE, Pad.BOX_TINT = 6, 14, 0.35
function Pad.BoxOn() return S().padLegend ~= false end
-- (`icons`: the buttons as their pictures, Pad.ActionIcon; the text of each where it has none)
function Pad.BoxLines(icons)
  local K = icons and Pad.ActionIcon or Pad.ActionLabel
  local out = {}
  local function add(id, name)
    if Pad.Key(id) then out[#out + 1] = K(id) .. ": " .. name end
  end
  if Pad.Marking() then -- (Report a Problem's Mark the Map: its own controls, Pad.MarkRun)
    add("select", L["Drop Mark"])
    add("remove", L["Undo"])
    add("menu", L["Next Kind"])
    add("back", L["Done"])
    if Pad.Key("zoomOut") or Pad.Key("zoomIn") then out[#out + 1] = K("zoomOut") .. "/" .. K("zoomIn") .. ": " .. L["Zoom"] end
    out[#out + 1] = Pad.PanLabel(icons) .. ": " .. L["Pan"]
    return out
  end
  if Pad.Drawing() then -- (drawing an area: its own controls)
    add("select", L["Add Corner"])
    add("remove", L["Undo Corner"])
    add("menu", L["Finish Area"])
    add("back", L["Cancel"])
    if Pad.Key("zoomOut") or Pad.Key("zoomIn") then out[#out + 1] = K("zoomOut") .. "/" .. K("zoomIn") .. ": " .. L["Zoom"] end
    out[#out + 1] = Pad.PanLabel(icons) .. ": " .. L["Pan"]
    return out
  end
  if Pad.Picking() then -- (picking a jump or swim: its own controls, Pad.PickRun)
    out[#out + 1] = Pad.PanLabel(icons) .. ": " .. L["Next/Previous"]
    add("remove", L["Avoid"])
    add("menu", L["Undo"])
    add("back", L["Done"])
    if Pad.Key("zoomOut") or Pad.Key("zoomIn") then out[#out + 1] = K("zoomOut") .. "/" .. K("zoomIn") .. ": " .. L["Zoom"] end
    return out
  end
  -- (Remove, Map Menu and Clear Route off it, View Controls last: asked 2026-11-16 with the box struck through)
  add("select", L["Set Stop"])
  add("back", L["Back"])
  if Pad.Key("zoomOut") or Pad.Key("zoomIn") then out[#out + 1] = K("zoomOut") .. "/" .. K("zoomIn") .. ": " .. L["Zoom"] end
  out[#out + 1] = Pad.PanLabel(icons) .. ": " .. L["Pan"]
  add("recenter", L["Recenter"])
  add("click", L["Select"]) -- (on the map's controls too, once it has a button: asked 2026-11-16)
  add("avoids", L["Jumps and Swims"]) -- (item 96: the route's jumps and swims, Pad.StartPick)
  add("mapLayout", L["Switch Map Layout"]) -- (1.4.11, item 277: once it has a button)
  if Pad.Key("yes") ~= Pad.Key("select") or Pad.IsHold("yes") ~= Pad.IsHold("select") then add("yes", L["Yes"]) end
  add("viewControls", L["View Controls"])
  return out
end
local box
-- the box as it should be now (`on`: the controller's marks shown); true when it shows
function Pad.UpdateBox(on)
  local g = G()
  -- (the road or wall tools' legend in its room: the box gives way, the line at the bottom instead)
  local want = on and Pad.BoxOn() and g and g.PadBoxRoom and not (g.mapMenu and g.mapMenu:IsShown())
    and not (g.ToolLegendShown and g.ToolLegendShown())
  local parent, x, y, w, h
  if want then parent, x, y, w, h = g.PadBoxRoom() end
  local fit = parent and h and math.floor((h - 2 * Pad.BOX_PAD) / Pad.BOX_LINE) or 0
  if fit < 2 then
    if box then box:Hide() end
    Pad.box = box
    return false
  end
  if not box then
    box = CreateFrame("Frame", nil, parent)
    box.bg = box:CreateTexture(nil, "BACKGROUND")
    box.bg:SetAllPoints()
    box.bg:SetColorTexture(0, 0, 0, Pad.BOX_TINT)
    box.lines = {}
  end
  if box:GetParent() ~= parent then box:SetParent(parent) end
  box:SetFrameLevel((parent:GetFrameLevel() or 1) + 20)
  local lines = Pad.BoxLines(true)
  if #lines > fit then
    local cut = {}
    for i = 1, fit - 1 do cut[i] = lines[i] end
    cut[fit] = "..."
    lines = cut
  end
  for i, text in ipairs(lines) do
    local fs = box.lines[i]
    if not fs then
      fs = box:CreateFontString(nil, "ARTWORK", "GameFontHighlightSmall")
      fs:SetJustifyH("LEFT")
      fs:SetWordWrap(false)
      box.lines[i] = fs
    end
    fs:ClearAllPoints()
    fs:SetPoint("TOPLEFT", box, "TOPLEFT", Pad.BOX_PAD, -Pad.BOX_PAD - (i - 1) * Pad.BOX_LINE)
    fs:SetWidth(w - 2 * Pad.BOX_PAD)
    fs:SetText(text)
    fs:Show()
  end
  for i = #lines + 1, #box.lines do box.lines[i]:Hide() end
  box.shownLines = lines
  box:ClearAllPoints()
  box:SetPoint("TOPLEFT", parent, "TOPLEFT", x, y)
  box:SetSize(w, #lines * Pad.BOX_LINE + 2 * Pad.BOX_PAD)
  box:Show()
  Pad.box = box
  return true
end
-- A key's name in the pad's own labels (PlayStation's shapes, else letters).
function Pad.Shapes()
  local C = rawget(_G, "C_GamePad")
  if type(C) == "table" and C.GetDeviceMappedState then
    local ok, st = pcall(C.GetDeviceMappedState, Pad.Device())
    local style = ok and type(st) == "table" and st.labelStyle or nil
    return style == "Shapes" or style == 2
  end
  return false
end
function Pad.KeyLabel(key)
  if not key then return L["Not bound"] end
  local names = Pad.Shapes() and {
    PAD1 = L["Cross"], PAD2 = L["Circle"], PAD3 = L["Square"], PAD4 = L["Triangle"],
    PADLSHOULDER = "L1", PADRSHOULDER = "R1", PADLTRIGGER = "L2", PADRTRIGGER = "R2", PADLSTICK = "L3", PADRSTICK = "R3",
  } or {
    PAD1 = "A", PAD2 = "B", PAD3 = "X", PAD4 = "Y",
    PADLSHOULDER = "LB", PADRSHOULDER = "RB", PADLTRIGGER = "LT", PADRTRIGGER = "RT",
    PADLSTICK = L["Left stick press"], PADRSTICK = L["Right stick press"],
  }
  local any = { PADDUP = L["D-pad up"], PADDDOWN = L["D-pad down"], PADDLEFT = L["D-pad left"],
    PADDRIGHT = L["D-pad right"], PADBACK = L["Back"], PADFORWARD = L["Start"] }
  local p = key:match("^PADPADDLE(%d)$")
  if p then return string.format(L["Paddle %s"], p) end
  return names[key] or any[key] or key
end
-- The buttons as pixel-art icons (asked 2026-11-16: "generate a set of pixel like controller icons to use on the map
-- for controls instead of just using the letter"): our own, padicons.py's (`agps padicons`), Media\Pad\<name>_<px>.tga,
-- each drawn at each of ICON_PX pixel for pixel; shown at ICON_UNITS UI units, the size nearest its pixels on the
-- screen (shrunk by the game's filter it would blur, and nothing above LINEAR may be asked). A key with no icon (a
-- paddle), or icons the client doesn't know yet (new files: a /reload), keep their text.
Pad.ICON_DIR = "Interface\\AddOns\\AzerothGPS\\Media\\Pad\\"
Pad.ICON_PX = { 12, 14, 16, 18, 20, 24, 28, 32, 40 } -- (padicons.py's ICON_PX)
Pad.ICON_UNITS = 14 -- (a line of the box on the map: Pad.BOX_LINE)
Pad.ICONS = { PAD1 = "A", PAD2 = "B", PAD3 = "X", PAD4 = "Y", PADLSHOULDER = "LB", PADRSHOULDER = "RB",
  PADLTRIGGER = "LT", PADRTRIGGER = "RT", PADLSTICK = "LStickPress", PADRSTICK = "RStickPress", PADDUP = "DPadUp",
  PADDDOWN = "DPadDown", PADDLEFT = "DPadLeft", PADDRIGHT = "DPadRight", PADBACK = "View", PADFORWARD = "Menu",
  DPAD = "DPad" }
-- (a pad labeled with shapes: PlayStation's; its other buttons as the Xbox set's)
Pad.SHAPE_ICONS = { PAD1 = "Cross", PAD2 = "Circle", PAD3 = "Square", PAD4 = "Triangle", PADLSHOULDER = "L1",
  PADRSHOULDER = "R1", PADLTRIGGER = "L2", PADRTRIGGER = "R2" }
-- the drawn size nearest `units` UI units on a frame of effective scale `effScale`
function Pad.IconPx(units, effScale)
  local want = (units or Pad.ICON_UNITS) * (ns.PixelsPerUnit and ns.PixelsPerUnit(effScale or 1) or 1)
  local best, bd = Pad.ICON_PX[1], math.huge
  for _, n in ipairs(Pad.ICON_PX) do
    local d = math.abs(n - want)
    if d < bd then best, bd = n, d end
  end
  return best
end
local probe
Pad.iconKnown = {}
-- the client knows the file (it was there at login): a hidden texture of ours set to it has a file id
local function Known(file)
  local k = Pad.iconKnown[file]
  if k ~= nil then return k end
  if not probe then
    probe = CreateFrame("Frame"):CreateTexture(nil, "BACKGROUND") -- (a frame of our own, never shown)
    probe:Hide()
  end
  probe:SetTexture(file)
  k = true
  if probe.GetTextureFileID then
    local ok, id = pcall(probe.GetTextureFileID, probe)
    k = not ok or id ~= nil
  end
  Pad.iconKnown[file] = k
  return k
end
-- a key's icon file at `px` pixels, or nil
function Pad.IconFile(key, px)
  local name = (Pad.Shapes() and Pad.SHAPE_ICONS[key]) or Pad.ICONS[key]
  if not name then return nil end
  local file = Pad.ICON_DIR .. name .. "_" .. (px or Pad.IconPx()) .. ".tga"
  if not Known(file) then return nil end
  return file
end
-- the map's own scale (its icons' size on the screen)
local function MapScale()
  local f = rawget(_G, "AzerothGPSFrame")
  return f and f.GetEffectiveScale and f:GetEffectiveScale() or 1
end
-- a key's icon inline in text ("|T...|t", `units` big, default ICON_UNITS), or nil
function Pad.KeyIcon(key, units, effScale)
  units = units or Pad.ICON_UNITS
  local file = key and Pad.IconFile(key, Pad.IconPx(units, effScale or MapScale()))
  if not file then return nil end
  return "|T" .. file .. ":" .. units .. ":" .. units .. "|t"
end
-- a binding's parts, the modifiers first: "PADLTRIGGER+PAD1" -> { "PADLTRIGGER", "PAD1" }; a game binding's
-- modifiers as the pad's buttons set as them ("SHIFT-PADBACK" -> { "PADLTRIGGER", "PADBACK" }), else "SHIFT"
function Pad.BindParts(bind)
  local gm, gk = Pad.GameSplit(bind)
  if #gm > 0 then
    local by = {}
    for key, mod in pairs(Pad.GameMods()) do by[mod] = key end
    local parts = {}
    for _, mod in ipairs(gm) do parts[#parts + 1] = by[mod] or mod end
    parts[#parts + 1] = gk
    return parts
  end
  local m, k = Pad.Split(bind)
  if not k then return {} end
  return m and { m, k } or { k }
end
local MOD_NAMES = { SHIFT = "Shift", CTRL = "Ctrl", ALT = "Alt" }
local function PartText(p) return MOD_NAMES[p] and L[MOD_NAMES[p]] or Pad.KeyLabel(p) end
-- a binding as icons ("[LT]+[A]"), each part without one as its text (Pad.BindLabel's)
function Pad.IconLabel(bind, units, effScale)
  local parts = Pad.BindParts(bind)
  if #parts == 0 then return L["Not bound"] end
  for i, p in ipairs(parts) do parts[i] = Pad.KeyIcon(p, units, effScale) or PartText(p) end
  return table.concat(parts, "+")
end
-- a control's binding as icons, "(hold)" after a held one
function Pad.ActionIcon(id)
  local t = Pad.IconLabel(Pad.Key(id))
  if Pad.IsHold(id) then t = t .. " " .. L["(hold)"] end
  return t
end

-- Hints (asked 2026-11-16: "use the assigned button icon and overlay fade it where that control would "click" and it
-- fades in and out in 1sec every 3sec. So controller opens map, currently "Y" button icon would fade over the map menu
-- button ... When over other menu item it'd fade the A button"): while the controller's marks show (in use, the map
-- open, out of combat), a control's button icons (a pair's both, "(hold)" after a held one) pulse over what it acts
-- on: the map menu's button (menu), the menu's button in focus (select), a question's Yes and No (yes, back), the stop
-- under the crosshair (remove) and the icon under it (select). Each fades in and out over HINT_FADE seconds, once every
-- HINT_PERIOD; clear the rest of the time. Frames of our own on our own buttons, never the game's.
Pad.HINT_PERIOD, Pad.HINT_FADE, Pad.HINT_UNITS = 3, 1, 20
Pad.HINT_LOOK = 0.1 -- (what's under the crosshair looked at this often, seconds)
Pad.hints, Pad.hintT = {}, 0
-- A button with two controls (the Quest Route button: A presses it, X its right-click, the menu of its toggles; asked
-- 2026-11-22 for 1.3.14, "just fade between the 2 buttons for activating and opening the submenu"): its two hints over
-- it in turn, each shown SWAP_SECONDS, cross-fading over SWAP_FADE at each change; steady, not the pulse.
Pad.SWAP_SECONDS, Pad.SWAP_FADE = 1, 0.4
-- hint `which` (1, 2) of a pair's alpha `t` seconds in: the first from 0 to SWAP_SECONDS, the second the next as long
function Pad.SwapAlpha(t, which)
  local S, F = Pad.SWAP_SECONDS, Pad.SWAP_FADE
  local p = (t or 0) % (2 * S)
  local function ramp(x) return math.min(1, math.max(0, (x + F / 2) / F)) end -- (x: seconds past a change)
  local first
  if p < S / 2 then
    first = ramp(p)
  elseif p < S * 3 / 2 then
    first = 1 - ramp(p - S)
  else
    first = ramp(p - 2 * S)
  end
  return which == 2 and 1 - first or first
end
-- the hints' alpha `t` seconds into the pulse: up and back down in the first HINT_FADE of each HINT_PERIOD
function Pad.HintAlpha(t)
  local p = (t or 0) % Pad.HINT_PERIOD
  if p >= Pad.HINT_FADE then return 0 end
  local half = Pad.HINT_FADE / 2
  return p < half and p / half or (Pad.HINT_FADE - p) / half
end
-- a control's hint: its binding's icons only (a held one's too: asked 2026-11-16, "with hold its off don't show
-- (hold) here"; the text pushed the icon off what it acts on)
function Pad.HintText(id)
  return Pad.IconLabel(Pad.Key(id), Pad.HINT_UNITS)
end
-- { { frame, control id }, ... } as things are now
function Pad.HintTargets()
  local out = {}
  local function add(b, id, swap)
    if b and b.IsShown and b:IsShown() and Pad.Key(id) then out[#out + 1] = { b, id, swap } end
  end
  -- (a companion's choice menu with the pad, Choices.lua: A's icon over its item in focus, Back's over the button it
  -- was opened from, as the map menu's flyouts; the controller in use only)
  local CH = ns.Choices
  if CH and CH.padBound then
    if Pad.used and not (InCombatLockdown and InCombatLockdown()) and CH.HintTargets then
      for _, e in ipairs(CH.HintTargets()) do add(e[1], e[2]) end
    end
    return out
  end
  -- (a companion's own map with the pad: its buttons the companion asked hints on, m:PadHint, NewMap.lua; each with its
  -- binding, `e[4]`: LB + B's close is no control of the GPS map's)
  local NMm = ns.NewMap
  if NMm and NMm.padBound then
    if Pad.used and not (InCombatLockdown and InCombatLockdown()) and NMm.HintTargets then
      for _, e in ipairs(NMm.HintTargets()) do
        if e[1] and e[1].IsShown and e[1]:IsShown() and e[4] then out[#out + 1] = { e[1], e[2], nil, e[4] } end
      end
    end
    return out
  end
  if not (Pad.bound and Pad.marksOn) or (InCombatLockdown and InCombatLockdown()) then return out end
  -- (a map tip's popup up with its Open Settings button, MapTips.lua, item 274: A's icon over the button)
  local tp = ns.MapTips and ns.MapTips.Popup and ns.MapTips.Popup()
  if tp and tp:IsShown() and tp.open then
    add(tp.open, Pad.Key("yes") and "yes" or "select")
    return out
  end
  local q = Pad.Question()
  -- (asked on the map with the map closed: the "?" by the minimap's logo, item 54, Menu's icon over it)
  if q and q.IsVisible and not q:IsVisible() then
    local g0 = G()
    add(g0 and g0.mmAsk, "menu")
    return out
  end
  if q then
    add(q.yes, "yes")
    add(q.no, "back")
    return out
  end
  local g = G()
  -- (the Quest Route button's toggle icons out, QuestWays.lua: A's over the one in focus, Back's over the button it
  -- goes back to)
  if g and g.QuestWaysOpen and g.QuestWaysOpen() then
    add(g.QuestWaysSel(), "select")
    -- (on a menu's toggle, Turn-ins' or Objectives': Back's over its menu's icon, 1.4.16)
    add(g.QuestWaySubSel and g.QuestWaySubSel() and g.QuestWayMenuIcon() or g.questWays.owner, "back")
    return out
  end
  -- (a map menu button's settings flyout out, MenuFlyouts.lua: A's over the line picked, Back's over its button)
  if g and g.MenuFlyoutOpen and g.MenuFlyoutOpen() then
    add(g.FlyoutSelected(), "select")
    add(g.menuFlyout.owner, "back")
    return out
  end
  -- (picking a jump or swim: X's icon over its ring, A's over the avoid's question once asked; Pad.PickRun)
  if Pad.Picking() then
    local ja = g and g.jumpAsk
    if ja and ja:IsShown() then
      add(ja.buttons and ja.buttons[1], Pad.Key("yes") and "yes" or "select")
    elseif g and g.removeAsk and g.removeAsk:IsShown() then
      add(g.removeAsk, Pad.Key("yes") and "yes" or "select")
    else
      add(Pad.pickMark, Pad.Key("remove") and "remove" or "select")
    end
    return out
  end
  -- (the focus on the map menu button itself in the open menu: A's and X's icons over it instead, below)
  if not (Pad.MenuOpen() and g and Pad.focus == g.mapButton) then add(g and g.mapButton, "menu") end
  -- (routing paused: Pause/Unpause's button over the glowing Resume Routing buttons, the quick bar's and the minimap
  -- square's while it's kept beside the map; asked 2026-11-18 for 1.3.9, "when map is open and controller in use and
  -- pause is active the button needed to unpause the route fades like the others")
  if g and ns.Nav and ns.Nav.paused then
    add(g.PauseButton and g.PauseButton(), "pause")
    add(g.mmResume, "pause")
  end
  if Pad.MenuOpen() then
    local f = Pad.focus
    if f and f.agpsRightClick and Pad.Key("remove") then
      -- (a button with a right-click of its own: Set Stop's and Remove's in turn, Pad.SwapAlpha)
      add(f, "select", 1)
      add(f, "remove", 2)
    else
      add(f, "select")
    end
    -- (a group or Quick Find open: Back's icon over the button that opened it, where Back goes; asked 2026-11-16, "we
    -- should fade the button to go back when in a map menu sub menu")
    add(Pad.MenuParent(), "back")
  elseif g and g.jumpAsk and g.jumpAsk:IsShown() then -- (a jump's Avoid asked, its right-click: A's icon over it)
    add(g.jumpAsk.buttons and g.jumpAsk.buttons[1], Pad.Key("yes") and "yes" or "select")
  elseif g and g.removeAsk and g.removeAsk:IsShown() then
    -- (a stop's Remove? up: the confirm's icon over it, not X over the stop; asked 2026-11-16, "when Remove? is up, we
    -- should fade the select icon instead to signify a confirm")
    add(g.removeAsk, Pad.Key("yes") and "yes" or "select")
  else
    add(Pad.StopAt(), "remove")
    add(Pad.IconAt(), "select")
    -- (the crosshair on a jump or swim: X's icon over its ring, as over a stop; an avoid just taken there: Y's, its
    -- undo; item 121)
    if Pad.routeHover then
      add(Pad.pickMark, "remove")
    elseif Pad.UndoHere() then
      add(Pad.pickMark, "menu")
    end
    add(g and g.DemoUseShown and g.DemoUseShown(), "select") -- (the tutorial's demo cast button, Pad.Run)
    -- (the map's bottom button by what it does now, one icon (asked 2026-11-16, "stop not set should only be the set
    -- stop button, if 1 or more stops are marked then its LB only"): stops marked, Confirm Route, Select's; none yet,
    -- Set Stop's, the way to mark one; a route up, Clear Route, its own buttons)
    if g and g.PendingStop and g.PendingStop(1) then
      add(g.confirmRouteBtn, "click")
    elseif g and #ns.Nav.stops > 0 then
      add(g.confirmRouteBtn, "clear")
    elseif g then
      add(g.confirmRouteBtn, "select")
    end
  end
  return out
end
-- a hint's target a wide button (a red one, its text across it), not a round icon
function Pad.HintWide(b)
  local w, h = b.GetWidth and b:GetWidth() or 0, b.GetHeight and b:GetHeight() or 0
  return (h > 0 and w >= h * 2.5) and true or false
end
local function HintFrame(i)
  local h = Pad.hints[i]
  if h then return h end
  h = CreateFrame("Frame", nil, Pad.driver or rawget(_G, "AzerothGPSFrame"))
  h:SetSize(Pad.HINT_UNITS, Pad.HINT_UNITS)
  h.text = h:CreateFontString(nil, "OVERLAY", "GameFontHighlight")
  h.text:SetPoint("CENTER")
  h:Hide()
  Pad.hints[i] = h
  return h
end
-- every frame: the hints placed (each HINT_LOOK) and faded
Pad.hintLook = 0
function Pad.HintTick(dt)
  Pad.hintLook = Pad.hintLook - (dt or 0)
  local was = Pad.hintTargets
  if Pad.hintLook <= 0 or not was then
    Pad.hintLook = Pad.HINT_LOOK
    Pad.hintTargets = Pad.HintTargets()
  end
  local list = Pad.hintTargets
  if #list == 0 then
    Pad.hintT = 0
  else
    Pad.hintT = Pad.hintT + (dt or 0)
  end
  local a = Pad.HintAlpha(Pad.hintT)
  local along = {} -- (a wide button with more than one: each after the one before, `along[b]` units out)
  for i, e in ipairs(list) do
    local h = HintFrame(i)
    local b, id = e[1], e[2]
    -- (a wide button, the game's red ones: Confirm Route, a question's Yes and No, Remove?: its icon at its right end,
    -- steady, not over its text and not faded; asked 2026-11-16, "Anytime there is a red button being used on the
    -- map, including zone too high level popups lets move the button to press to this pink area and not fade")
    local wide = Pad.HintWide(b) and not e[3]
    local out = wide and (along[b] or 0) or 0
    if h.target ~= b or h.wide ~= wide or h.out ~= out then
      h.out = out
      h:SetParent(b)
      h:ClearAllPoints()
      -- (a wide button: from just inside its right end outward, so a pair's two icons (LB + A) both show past its text;
      -- asked 2026-11-16, "Allow for button + button to show for the red buttons as well")
      h.text:ClearAllPoints()
      if wide then
        h:SetPoint("LEFT", b, "RIGHT", -Pad.HINT_UNITS / 2 + out, 0)
        h.text:SetPoint("LEFT", h, "LEFT", 0, 0)
      else
        h:SetPoint("CENTER", b, "CENTER")
        h.text:SetPoint("CENTER")
      end
      h.target, h.wide = b, wide
    end
    h:SetFrameLevel((b:GetFrameLevel() or 1) + 8)
    local text = e[4] and Pad.IconLabel(e[4], Pad.HINT_UNITS) or Pad.HintText(id)
    if h.id ~= id or h.shown ~= text then
      h.text:SetText(text)
      h.id, h.shown = id, text
    end
    if wide then along[b] = out + (h.text:GetStringWidth() or Pad.HINT_UNITS) + 4 end
    local ha = wide and 1 or (e[3] and Pad.SwapAlpha(Pad.hintT, e[3])) or a
    h:SetAlpha(ha)
    h.alpha = ha
    h:Show()
  end
  for i = #list + 1, #Pad.hints do
    local h = Pad.hints[i]
    h:Hide()
    h.target, h.id = nil, nil
  end
end

-- Options > Controller's diagram (asked 2026-11-16: "convert the Controller option page to look something like this ...
-- transparent background with gold controller drawn lines"): the controller in gold lines (padicons.py's diagram,
-- Media\Pad\Diagram_<s * 10>.tga at `scales` pixels a unit, `w` x `h` units), each button's leader line out to the
-- left or right edge at its row (`row0` + (i - 1) * `step` units from its top), the button's controls labeled there.
Pad.DIAGRAM = { w = 200, h = 186, row0 = 14, step = 22, scales = { 1, 1.5, 2, 2.5, 3 },
  left = { "PADLTRIGGER", "PADLSHOULDER", "PADBACK", "PADLSTICK", "PADDUP", "PADDLEFT", "PADDDOWN", "PADDRIGHT" },
  right = { "PADRTRIGGER", "PADRSHOULDER", "PADFORWARD", "PAD4", "PAD2", "PAD1", "PAD3", "PADRSTICK" } }
-- the controls' short names there (the map box's)
-- (Select, as Options lists it: asked 2026-11-16, "the controller still says Set Stop not Select")
Pad.SHORT = { select = L["Set Stop"], yes = L["Yes"], remove = L["Remove"], back = L["Back"], clear = L["Clear Route"],
  zoomIn = L["Zoom in"], zoomOut = L["Zoom out"], panUp = L["Pan up"], panDown = L["Pan down"], panLeft = L["Pan left"],
  panRight = L["Pan right"], recenter = L["Recenter"], toggle = L["Show/Hide GPS"], menu = L["Map Menu"],
  options = L["Options"], questRoute = L["Quest Route"], pause = L["Pause/Unpause"], click = L["Select"], viewControls = L["View Controls"],
  avoids = L["Jumps and Swims"], mapLayout = L["Switch Map Layout"] }
-- What `key` does on the map now: its label (its icon, then each control on it: "Set Stop", "Clear Route (hold)", a
-- pair's "[LT]+ Zoom in") and the tooltip's lines (each in full: "LT + A: Clear Route"), or nil when it does nothing.
-- Options > Controller's label for pad button `key`: its controls pressed, then " : " and the held ones, each after a
-- yellow "(H)" (asked 2026-11-16: "(A [the icon]) Set Stop : (H) Remove Stop. The (H) in yellow to show its the hold
-- alternative"); the button's own icon isn't in it (Options draws it beside, pixel for pixel), a pair's other button
-- is. Returns the text, the tooltip's lines and the controls' ids (pressed first), or nil for a button with none.
Pad.HOLD_MARK = "|cffffd100(H)|r"
-- (a pair as "+LB Pause Routing", the other button first with a +: asked 2026-11-16, "not LB + Pause Routing that
-- doesn't make sense"; one line, "don't like the 2 line per button revert that"; its icon the same picture as the
-- button's own, "be consistent on the buttons")
Pad.PAIR_ICON_TIMES = 1
function Pad.DiagramLabel(key, units, effScale)
  local parts, held, tip, ids, heldIds = {}, {}, {}, {}, {}
  local sel = Pad.Key("select")
  for _, a in ipairs(Pad.ACTIONS) do
    local id = a[1]
    local bind = Pad.Key(id)
    local p = bind and Pad.BindParts(bind)
    -- (Yes on the stop's button the same way: one entry, as in the box)
    local same = id == "yes" and bind == sel and Pad.IsHold("yes") == Pad.IsHold("select")
    if p and p[#p] == key and not same then
      local t = Pad.SHORT[id] or a[3]
      -- (Show/Hide GPS with the game's controller UI on, where it can't run: red, its button's window says why;
      -- asked 2026-11-16)
      if id == "toggle" and Pad.ToggleBlocked() then t = "|cffff4040" .. t .. "|r" end
      local pair = #p > 1
      if pair then
        local mods = {}
        -- (a pair's other button as big as the label's own icon looks: asked 2026-11-16, "don't like the smaller
        -- buttons here just use the size" of the button's own; in a line of text it shows smaller at the same size)
        local big = units and math.floor(units * Pad.PAIR_ICON_TIMES + 0.5) or nil
        for i = 1, #p - 1 do mods[i] = "+" .. (Pad.KeyIcon(p[i], big, effScale) or PartText(p[i])) end
        t = table.concat(mods, " ") .. " " .. t
      end
      if Pad.IsHold(id) then
        t = Pad.HOLD_MARK .. " " .. t
        held[#held + 1] = t
        heldIds[#heldIds + 1] = id
      else
        parts[#parts + 1] = t
        ids[#ids + 1] = id
      end
      tip[#tip + 1] = Pad.ActionLabel(id) .. ": " .. a[3]
    end
  end
  if #parts + #held == 0 then return nil, nil, nil end
  for _, id in ipairs(heldIds) do ids[#ids + 1] = id end
  local text = table.concat(parts, ", ")
  if #held > 0 then text = (text ~= "" and text .. " : " or "") .. table.concat(held, ", ") end
  return text, tip, ids
end
-- a control's name, short (Options' lists: Select for the stop and Yes)
function Pad.ShortName(id)
  if id == "yes" or id == "select" then return L["Set Stop"] end
  local a = Pad.Action(id)
  return a and a[3] or tostring(id)
end
function Pad.Labels()
  return { A = Pad.ActionLabel("select"), B = Pad.ActionLabel("back"), X = Pad.ActionLabel("remove") }
end
-- the pan controls' buttons: the D-pad (its picture with `icons`), or each one's
function Pad.PanLabel(icons)
  local K = icons and Pad.ActionIcon or Pad.ActionLabel
  if Pad.Key("panUp") == "PADDUP" and Pad.Key("panDown") == "PADDDOWN" and Pad.Key("panLeft") == "PADDLEFT"
      and Pad.Key("panRight") == "PADDRIGHT" then
    return icons and Pad.KeyIcon("DPAD") or L["D-pad"]
  end
  return table.concat({ K("panUp"), K("panDown"), K("panLeft"), K("panRight") }, "/")
end
-- Drawing an area on the map now (GPSFrame's G.StartDrawing: the farming area), the pad's buttons its (Pad.DrawRun).
function Pad.Drawing()
  local g = G()
  return (g and g.drawMode and not (g.Held and g.Held())) and true or false
end
-- Report a Problem's Mark the Map on (VolunteersMarks.lua, 1.4.10): the pad's buttons its (Pad.MarkRun).
function Pad.Marking()
  local M = ns.ReportMarks
  local g = G()
  return (M and M.on and not (g and g.Held and g.Held())) and true or false
end
-- the legend on the map: the buttons as bound now (the map menu open: its own; drawing: the drawing's); `icons`: as
-- their pictures
function Pad.LegendText(icons)
  local K = icons and Pad.ActionIcon or Pad.ActionLabel
  local dpad = icons and Pad.KeyIcon("DPAD") or L["D-pad"]
  if Pad.MenuOpen() then
    return string.format(L["%s: Press   %s: Back   %s: Move   %s: Close Menu"], K("select"), K("back"),
      Pad.Key("panUp") == "PADDUP" and dpad or (K("panUp") .. "/" .. K("panDown")), K("menu"))
  end
  if Pad.Picking() then
    return (ns.Format or string.format)(L["%s: Next   %s: Avoid   %s: Undo   %s: Done   %s: Zoom"], Pad.PanLabel(icons),
      K("remove"), K("menu"), K("back"), K("zoomOut") .. "/" .. K("zoomIn"))
  end
  if Pad.Marking() then
    return (ns.Format or string.format)(L["%s: Drop Mark   %s: Undo   %s: Next Kind   %s: Done"], K("select"), K("remove"),
      K("menu"), K("back"))
  end
  if Pad.Drawing() then
    return (ns.Format or string.format)(L["%s: Add Corner   %s: Undo Corner   %s: Finish Area   %s: Cancel   %s: Zoom   %s: Pan"],
      K("select"), K("remove"), K("menu"), K("back"), K("zoomOut") .. "/" .. K("zoomIn"), Pad.PanLabel(icons))
  end
  return string.format(L["%s: Set Stop   %s: Remove   %s: Back   %s: Zoom   %s: Pan   %s: Recenter"],
    K("select"), K("remove"), K("back"), K("zoomOut") .. "/" .. K("zoomIn"), Pad.PanLabel(icons), K("recenter"))
end

-- What's under the reticle: the nearest icon (a map point a double-click routes to) and the nearest stop's pin, each
-- within NEAR_UI of the map's middle, or nil.
local function Near(list, pos)
  local g = G()
  local vx, vy, _, s = g.PadView()
  if not vx or not s then return nil end
  local best, bd
  for _, b in pairs(list or {}) do
    if b and b.IsShown and b:IsShown() then
      local x, y = pos(b)
      if x then
        local d = math.sqrt((x - vx) ^ 2 + (y - vy) ^ 2) * s
        if d <= Pad.NEAR_UI and (not bd or d < bd) then best, bd = b, d end
      end
    end
  end
  return best
end
function Pad.IconAt()
  local g = G()
  local mine = Near(g.poiButtons, function(b)
    if b.cityMap or b.exit or not b.wx then return nil end
    return b.wx, b.wy
  end)
  if mine then return mine end
  -- (other addons' icons copied onto the map, OtherPins.lua: routed to as their double-click does; asked 2026-11-16,
  -- "if crosshairs are over an icon and route is selected, consider that the same as double click to route to it")
  local OP = ns.OtherPins
  local other = OP and Near(OP.copies, function(b)
    if not b.wx or (b.cont and b.cont ~= (select(3, g.PadView()))) then return nil end
    return b.wx, b.wy
  end) or nil
  if other then return other end
  -- (a group member's icon: A routes to them as they move, as its double-click; item 15, 1.4.10)
  return Near(g.partyPins, function(b) return b.wx, b.wy end)
end
-- Select at the crosshair: a route's Confirm Route first, while it shows (asked 2026-11-16: "After a route is set, allow
-- the Select button to be used to Confirm Route"); else the icon under it clicked as the mouse would (a dungeon's entrance: its map), else the
-- map itself there (a cave with a map: that map, G.CaveClick). True when something took it.
function Pad.ClickAt()
  local g = G()
  -- (stops waiting: confirmed, as the map's Confirm Route; never that button's other job, Clear Route with a route, which
  -- cleared it and went back to the player: asked 2026-11-16, "clear route still jumped back to player position")
  if g.PendingStop and g.PendingStop(1) and g.ConfirmRoute then
    g.ConfirmRoute()
    return true
  end
  g.padClickAt = GetTime and GetTime() or 0 -- (a double-click meanwhile: not a stop, G.PadClickedJustNow)
  local b = Near(g.poiButtons, function(x) return x.wx, x.wy end)
  if b then
    for _, sc in ipairs({ "OnClick", "OnMouseUp" }) do
      local fn = b.GetScript and b:GetScript(sc)
      if fn then
        pcall(fn, b, "LeftButton", false)
        return true
      end
    end
  end
  if g.CaveClick and g.CaveClick(0, 0) then return true end
  -- (a quest's area at the crosshair: its info panel, as the mouse's right-click; item 226)
  return ns.QuestPanel and ns.QuestPanel.ClickArea(true) or false
end
-- View Controls: the controller drawn with its controls (Options' diagram, O.MakePadDiagram) over the map's middle on
-- the box's dark tint, SHOW_SECONDS then faded out over FADE_SECONDS; again: from the start.
Pad.CONTROLS_SHOW, Pad.CONTROLS_FADE = 10, 5
Pad.CONTROLS_W, Pad.CONTROLS_H = 480, 320 -- (the size marked on a screenshot, 2026-11-16)
-- (smaller, at the map's left middle: asked 2026-11-16, "its dead center needs to be moved the left center and reduce size
-- by 60%": 60% of its size, so its labels stay readable)
Pad.CONTROLS_SCALE, Pad.CONTROLS_INSET = 1, 10 -- (0.6 was too small, asked 2026-11-16)
-- (smaller with a smaller map window, asked 2026-11-16: at most this part of the map's width and height)
Pad.CONTROLS_MAX_W, Pad.CONTROLS_MAX_H = 0.45, 0.6
function Pad.ControlsScale(map)
  local w, h = map and map:GetWidth() or 0, map and map:GetHeight() or 0
  if w <= 0 or h <= 0 then return Pad.CONTROLS_SCALE end
  return math.min(Pad.CONTROLS_SCALE, w * Pad.CONTROLS_MAX_W / Pad.CONTROLS_W, h * Pad.CONTROLS_MAX_H / Pad.CONTROLS_H)
end
-- the map back in the minimap square (View Controls: on the opened map only, asked 2026-11-16); or Options or another
-- window of ours open, which it would sit over (at TOOLTIP: asked 2026-11-16, "shouldn't show on top on the options
-- page")
function Pad.MapInSquare()
  local g = G()
  if g and g.MinimapMode and g.MinimapMode() then return true end
  for f in pairs(ns.popups or {}) do
    if f.IsShown and f:IsShown() then return true end
  end
  return false
end
function Pad.ShowControls()
  local O = ns.Options
  local parent = rawget(_G, "AzerothGPSFrame")
  if not (parent and O and O.MakePadDiagram and Pad.DIAGRAM) or Pad.MapInSquare() then return false end
  local ov = Pad.controls
  if not ov then
    -- (on the screen, not the map: the zoomed-in land's own frames drew over it inside the map's; kept to the map's
    -- left middle, gone with the map)
    ov = CreateFrame("Frame", nil, UIParent)
    ov.bg = ov:CreateTexture(nil, "BACKGROUND")
    ov.bg:SetAllPoints()
    ov.bg:SetColorTexture(0, 0, 0, Pad.BOX_TINT) -- (the map's controls box's own)
    ov.diag = O.MakePadDiagram(ov, Pad.CONTROLS_W - 16, Pad.CONTROLS_H - 16, false)
    ov.diag:SetPoint("CENTER")
    ov:EnableMouse(false)
    ov:SetScript("OnUpdate", function(self, dt)
      self.t = (self.t or 0) + (dt or 0)
      local map = rawget(_G, "AzerothGPSFrame")
      if not (map and map:IsVisible()) or Pad.MapInSquare() or self.t >= Pad.CONTROLS_SHOW + Pad.CONTROLS_FADE then
        self:Hide()
        return
      end
      self:SetAlpha(self.t <= Pad.CONTROLS_SHOW and 1 or 1 - (self.t - Pad.CONTROLS_SHOW) / Pad.CONTROLS_FADE)
    end)
    Pad.controls = ov
  end
  local k = Pad.ControlsScale(parent)
  ov:SetScale(k)
  ov:SetSize(Pad.CONTROLS_W, Pad.CONTROLS_H)
  ov:ClearAllPoints()
  ov:SetPoint("LEFT", parent, "LEFT", Pad.CONTROLS_INSET / k, 0)
  -- (over everything of the map's, the land zoomed in too: asked 2026-11-16, "zoomed in on terrain it didn't show")
  ov:SetFrameStrata("TOOLTIP")
  ov:SetFrameLevel(50)
  if ov.Raise then ov:Raise() end
  ov.t = 0
  ov:SetAlpha(1)
  ov:Show()
  O.LayoutPadDiagram(ov.diag)
  return true
end
function Pad.StopAt()
  local g = G()
  return Near(g.stopPins, function(b)
    local d = (b.stopIndex and ns.Nav.stops[b.stopIndex]) or (b.pendingIndex and g.PendingStop(b.pendingIndex))
    if not d then return nil end
    return d.x, d.y
  end)
end

-- A question up (AzerothGPS's own popups: ns.Ask, G.Confirm).
function Pad.Question()
  local f = ns.lastAsk
  if f and f.IsShown and f:IsShown() then return f end
  return nil
end
local function Click(b)
  local on = b and b.GetScript and b:GetScript("OnClick")
  if on then on(b, "LeftButton") return true end
  return false
end

-- A key pressed (down) or let go (up): its actions (Pad.KeyActions), a pair's when its modifier is held, else its own.
-- With a held control among them: those wait (Pad.holds, HOLD_SECONDS), the others are done as it's let go sooner.
Pad.pressed, Pad.chordUsed, Pad.holds = {}, {}, {}
function Pad.PressKey(key, down)
  if Pad.Capturing() then return true end -- (Change waiting for a button: the press is its, read from the pad)
  local entries = Pad.KeyActions()[key]
  if not entries then return false end
  if not down then
    local acts = Pad.pressed[key]
    Pad.pressed[key] = nil
    Pad.chordUsed[key] = nil -- (a modifier let go: its own hold may start again)
    local h = Pad.holds[key]
    if h then
      Pad.holds[key] = nil
      if not h.fired and #h.tap > 0 then
        Pad.Run(h.tap, true) -- (let go before the hold: its other control)
        return Pad.Run(h.tap, false)
      end
      return true
    end
    if not acts then
      acts = {}
      for _, e in ipairs(entries) do
        if not e.mod and not e.hold then acts[#acts + 1] = e.id end
      end
    end
    return Pad.Run(acts, false)
  end
  Pad.boundAt[key] = GetTime and GetTime() or 0 -- (our binding's press: Pad.RawScan)
  local downs = Pad.KeysDown()
  local chord, plain = {}, {}
  for _, e in ipairs(entries) do
    if e.mod then
      if e.mod ~= key and downs[e.mod] then
        chord[#chord + 1] = e
        Pad.chordUsed[e.mod] = true
      end
    else
      plain[#plain + 1] = e
    end
  end
  local group = #chord > 0 and chord or plain
  local tap, hold, now = {}, {}, {}
  for _, e in ipairs(group) do
    if e.hold then hold[#hold + 1] = e.id
    elseif Pad.HELD[e.id] then now[#now + 1] = e.id -- (done while held: at once, as ever)
    else tap[#tap + 1] = e.id end
  end
  if #hold == 0 then
    local acts = {}
    for _, e in ipairs(group) do acts[#acts + 1] = e.id end
    Pad.pressed[key] = acts
    return Pad.Run(acts, true)
  end
  Pad.pressed[key] = now
  if #now > 0 then Pad.Run(now, true) end
  Pad.holds[key] = { at = GetTime and GetTime() or 0, tap = tap, hold = hold }
  Pad.WatchHolds()
  return true
end
-- the held buttons watched (an OnUpdate of ours, only while one is down): a held control done at HOLD_SECONDS, once;
-- one let go without its "up" reaching us (the pad's state, C_GamePad) taken as let go
local holdWatch
function Pad.WatchHolds()
  if not holdWatch then
    holdWatch = CreateFrame("Frame", nil, UIParent)
    holdWatch:SetScript("OnUpdate", function() Pad.HoldTick() end)
    Pad.holdWatch = holdWatch
  end
  holdWatch:SetShown(next(Pad.holds) ~= nil)
end
function Pad.HoldTick()
  local now = GetTime and GetTime() or 0
  local downs
  for key, h in pairs(Pad.holds) do
    if not h.fired then
      downs = downs or Pad.KeysDown()
      if next(downs) ~= nil and not downs[key] then
        Pad.PressKey(key, false)
      elseif now - h.at >= Pad.HOLD_SECONDS then
        h.fired = true
        Pad.Run(h.hold, true)
      end
    end
  end
  Pad.WatchHolds()
end
-- (the MVP's names: "A", "B", "X", ...; Pad.LEGACY)
function Pad.Press(name, down)
  local acts = Pad.LEGACY[name]
  if not acts then return false end
  return Pad.Run(acts, down)
end
function Pad.Run(acts, down)
  local has = {}
  for _, id in ipairs(acts) do has[id] = true end
  -- (Report a Problem's Mark the Map: a mark at the crosshair, Pad.MarkRun; the pan and zoom as ever)
  if down and Pad.Marking() and not Pad.MenuOpen() then
    local r = Pad.MarkRun(has)
    if r ~= nil then return r end
  end
  -- (drawing an area: its corners, Pad.DrawRun; the pan and zoom as ever, to move the reticle)
  if down and Pad.Drawing() and not Pad.MenuOpen() then
    local r = Pad.DrawRun(has)
    if r ~= nil then return r end
  end
  -- (picking a jump or swim: its own controls, Pad.PickRun; the zoom as ever)
  if down and Pad.Picking() and not Pad.MenuOpen() then
    local r = Pad.PickRun(has)
    if r ~= nil then return r end
  end
  -- (searching with the controller: the search's own controls first, its keyboard's too, PadKeys.lua; over the map
  -- menu's, which stays open behind a search opened from it. Kooki3z 2026-11-20: "A fading on highlighted letter,
  -- D-Pad also closes keyboard and navigates the list")
  -- (the Quest Route button's menu of toggles open: its own controls, QuestWays.lua's G.QuestWaysPad)
  local g0 = G()
  -- (a map menu button's settings flyout out: its own controls, MenuFlyouts.lua's G.MenuFlyoutPad)
  if down and g0 and g0.MenuFlyoutPad then
    local r = g0.MenuFlyoutPad(has)
    if r ~= nil then return r end
  end
  -- (the Saved Routes window up: its own controls, SavedRoutes.lua's R.PadRun)
  if down and ns.SavedRoutes and ns.SavedRoutes.PadRun then
    local r = ns.SavedRoutes.PadRun(has)
    if r ~= nil then return r end
  end
  -- (the farming target's window up: its own controls, FarmTarget.lua's F.PadRun)
  if down and ns.Farm and ns.Farm.PadRun then
    local r = ns.Farm.PadRun(has)
    if r ~= nil then return r end
  end
  -- (a map menu tip showing: View Controls opens its more; its popup up: A its Open Settings, B or View Controls closes
  -- it. MapTips.lua)
  if down and ns.MapTips and ns.MapTips.PadRun then
    local r = ns.MapTips.PadRun(has)
    if r ~= nil then return r end
  end
  if down and g0 and g0.QuestWaysPad then
    local r = g0.QuestWaysPad(has)
    if r ~= nil then return r end
  end
  local PK = ns.PadKeys
  local searching = PK and PK.Wants()
  if searching then
    local r = PK.Run(has, down)
    if r ~= nil then return r end
  end
  -- (an avoid just taken at the crosshair, the crosshair still there: Y takes it back, as while picking; item 121)
  if has.menu and down and not searching and not Pad.MenuOpen() and Pad.UndoHere() then
    Pad.routeUndo = nil
    return Pad.PickUndo()
  end
  -- (the map menu open, or opened: its own controls, Pad.MenuRun)
  if (Pad.MenuOpen() and not searching) or (has.menu and down) then return Pad.MenuRun(has, down) end
  local held = false
  for _, id in ipairs(acts) do
    if Pad.HELD[id] then
      Pad.held[id] = down and (GetTime and GetTime() or 0) or nil
      held = true
    end
  end
  if held or not down then return nil end
  local g = G()
  if not g then return end
  if has.avoids then return Pad.StartPick() end
  -- (a jump's Avoid asked by its right-click: A takes it, B lets it go, as a stop's Remove?)
  local jumpAsk = g.jumpAsk and g.jumpAsk:IsShown() and g.jumpAsk.buttons and g.jumpAsk.buttons[1]
  if has.yes then
    local q = Pad.Question()
    if q then return Click(q.yes) end
    -- (a flight's Is This Elwynn? offer up, its Play button shown: A plays; Arrow.lua)
    if ns.Arrow and ns.Arrow.SvPadPlay and ns.Arrow.SvPadPlay() then return true end
    if jumpAsk then return Pad.TakeAsk(jumpAsk) end
    -- (a stop's "Remove?" is a yes too, wherever the crosshair is; asked 2026-11-16: "if player removes a stop and
    -- doesn't move crosshair to the remove? button but presses the "Yes on a question" key consider that still a yes")
    if g.removeAsk and g.removeAsk:IsShown() then return Pad.TakeAsk(g.removeAsk) end
  end
  if has.select then
    if g.removeAsk and g.removeAsk:IsShown() then return Pad.TakeAsk(g.removeAsk) end
    if jumpAsk then return Pad.TakeAsk(jumpAsk) end
    -- (the tutorial's spell-jump demo: its look-alike cast button, A as its click; Tutorial.lua)
    local demo = g.DemoUseShown and g.DemoUseShown()
    if demo then return Click(demo) end
    -- (searching: the row highlighted with the D-pad, as Enter; Kooki3z 2026-11-20)
    if g.SearchOpen and g.SearchOpen() then
      g.SearchPick()
      return true
    end
    local icon = Pad.IconAt()
    if icon then
      local dbl = icon:GetScript("OnDoubleClick")
      if dbl then dbl(icon, "LeftButton") end
      return true
    end
    g.AddPending(0, 0) -- (the map's middle: as a double-click there)
    return true
  end
  if has.back then
    local q = Pad.Question()
    if q then return Click(q.no) end
    if g.removeAsk and g.removeAsk:IsShown() then
      Pad.routeAsk = nil
      g.removeAsk:Hide()
      return true
    end
    if jumpAsk then
      Pad.routeAsk = nil
      g.jumpAsk:Hide()
      return true
    end
    local menu = (g.mapMenu and g.mapMenu:IsShown()) or (g.searchPanel and g.searchPanel:IsShown())
    if menu then g.CloseMapMenus() return true end
    if g.quickFindOpen and g.SetQuickFindOpen then g.SetQuickFindOpen(false) return true end
    if g.CloseOpenGroup and g.CloseOpenGroup() then return true end
    -- (a dungeon's, cave's or city's map opened: out of it first, as a right-click; the map closed by the next Back)
    if g.LeaveOpenedView and g.LeaveOpenedView() then
      if g.Redraw then g.Redraw() end
      return true
    end
    if AzerothGPS_ToggleMap then AzerothGPS_ToggleMap() end -- (the map: closed, or back into the minimap square)
    Pad.Apply()
    return true
  end
  if has.remove then
    local pin = Pad.StopAt()
    if pin then
      Pad.routeAsk = nil
      g.AskRemove(pin)
      return true
    end
    -- (a jump or swim on the route under the crosshair: the mouse's right-click question there; item 121)
    local h = Pad.RouteAt()
    if h then return Pad.AskRouteAvoid(h) end
    -- (the crosshair in a no-go area, or on its edge: "Remove this no-go area?", NoGo.lua)
    if g.NoGoAt and g.CrosshairSpot then
      local cx, cy = g.CrosshairSpot()
      local a = g.NoGoAt(cx, cy, true)
      if a and ns.NoGo then return ns.NoGo.AskRemove(a) end
    end
    return false
  end
  if has.clear then
    return g.ClearRoute and g.ClearRoute() or false -- (as the map's Clear Route: the view left where it is)
  end
  if has.questRoute then -- (as the map menu's Quest Route)
    if g.QuestRoute then g.QuestRoute() end
    return true
  end
  if has.mapLayout then -- (as the All Options button's Switch Map Layout)
    if g.SwitchMapLayout then g.SwitchMapLayout() end
    return true
  end
  if has.click then return Pad.ClickAt() end
  if has.viewControls then return Pad.ShowControls() end
  if has.pause then -- (as the map menu's Pause / Resume Routing: a route only)
    if not ns.Nav.dest then return false end
    ns.Nav.TogglePaused()
    if g.Redraw then g.Redraw() end
    return true
  end
  if has.options then
    if g.OpenOptions then g.OpenOptions() end
    Pad.Apply() -- (Options' own buttons now)
    return true
  end
  if has.recenter then
    g.Follow()
    if g.Redraw then g.Redraw() end
    return true
  end
  return false
end

-- Drawing an area with the pad (asked 2026-11-16: "add controller support for drawing areas too like for drawing
-- farming area"): a question's Yes and No first; then A a corner at the reticle (on the first one again: done), X the
-- last one off, Y (the map menu's button) done, B cancels the drawing. nil: not the drawing's (pan, zoom, ...).
function Pad.DrawRun(has)
  local g = G()
  local q = Pad.Question()
  if q and has.yes then return Click(q.yes) end
  if q and has.back then return Click(q.no) end
  if has.select then return g.PadDrawCorner() end
  if has.remove then return g.PadDrawUndo() end
  if has.menu then return g.PadDrawFinish() end
  if has.back then
    g.StopDrawing()
    return true
  end
  return nil
end

-- Marking the map for a report with the pad (VolunteersMarks.lua, 1.4.10): A a mark at the crosshair (the map's middle),
-- X the last one off, Y the next kind, B done (the report back). nil: not the marking's (pan, zoom, ...).
function Pad.MarkRun(has)
  local g, M = G(), ns.ReportMarks
  if has.select then
    local x, y, level, z = g.ReportMarkSpot(0, 0)
    if x then M.MapClick(x, y, level, z) end
    return true
  end
  if has.remove then
    M.Undo()
    return true
  end
  if has.menu then return M.NextKind() end
  if has.back then return M.Done() end
  return nil
end

-- Each frame while bound: the held D-pad and triggers. A held action whose button is a pair's modifier waits
-- MOD_HOLD_DELAY, and none while a pair used it. The map menu open: none of them.
function Pad.HeldNow(id)
  local t = Pad.held[id]
  -- (a button the game's Gamepad settings make a Shift, Ctrl or Alt (LT as Shift, its usual): the game takes it as that
  -- and no binding of ours on it is pressed or held, so it's read from the pad itself; asked 2026-11-16, "When not in
  -- controller UI, LT zoom out doesn't work when holding but zooming in does")
  -- Any other held control's button too, when its press never reached our binding (Kooki3z's test 2026-11-28 in the
  -- world map over another map addon: "Zoom out works, zoom in doesn't get recognized as control input": LT, the game's Shift,
  -- was read from the pad; RT went to the game's own world map controls). Only such a press of its own (Pad.RawScan);
  -- read from the pad as down whenever it was, the D-pad's right panned with every D-pad press: "no matter the D
  -- direction the map always pans right ... in addition to the direction being pressed" (his next test, the same day).
  if not t and Pad.HELD[id] then
    local key = Pad.Key(id)
    if key and not Pad.Split(key) then
      if Pad.GameMods()[key] then
        if Pad.KeysDown()[key] then
          Pad.SawInput(true)
          return true
        end
      elseif not Pad.ChordMods()[key] and Pad.RawHeld(key) then
        Pad.SawInput(true)
        return true
      end
    end
  end
  if not t then return false end
  local _, k = Pad.Split(Pad.Key(id))
  if k and Pad.ChordMods()[k] then
    if Pad.chordUsed[k] then return false end
    local now = GetTime and GetTime() or 0
    if now - (tonumber(t) or now) < Pad.MOD_HOLD_DELAY then return false end
  end
  return true
end
-- The held controls' buttons on the pad itself (C_GamePad's state, Pad.KeysDown), looked at once a tick (Pad.Tick), for
-- a press that doesn't reach our binding (the game's own controls keep it: RT on the world map with its controller UI).
-- One counts only when it went down by itself: down already as the pad was bound, at the moment another of our buttons
-- was pressed (a pad or client that reports a button with another's press), or with its own binding's press (then that
-- one has it) never. Pad.raw[key] = { at, bad }; Pad.boundAt[key]: our binding's last press of it.
Pad.RAW_WITH_S = 0.1 -- (seconds: a press this close to another of ours is that one's)
Pad.raw, Pad.boundAt = {}, {}
function Pad.RawScan()
  local downs = Pad.KeysDown()
  local now = GetTime and GetTime() or 0
  local keys = {}
  for id in pairs(Pad.HELD) do
    local k = Pad.Key(id)
    if k and not Pad.Split(k) then keys[k] = true end
  end
  for k in pairs(keys) do
    local r = Pad.raw[k]
    if not downs[k] then
      Pad.raw[k] = nil
    elseif not r then
      Pad.raw[k] = { at = now, bad = Pad.rawFresh or nil } -- (down as the pad was bound: not a press we saw)
    else
      r.seen = true -- (from the next tick on: a binding's press in the same frame, after our tick, heard first)
    end
  end
  Pad.rawFresh = nil
  for k, r in pairs(Pad.raw) do
    if not r.bad then
      for bk, at in pairs(Pad.boundAt) do
        if math.abs(at - r.at) <= Pad.RAW_WITH_S or (bk == k and at >= r.at - Pad.RAW_WITH_S) then r.bad = true end
      end
    end
  end
end
function Pad.RawHeld(key)
  local r = Pad.raw[key]
  return r ~= nil and r.seen == true and not r.bad
end
-- The icon or stop under the crosshair: its tooltip, as the mouse over it shows (asked 2026-11-16: "crosshair on an icon
-- should show its tool tip when using a controller"). Looked at every HOVER_EVERY; the controller in use only.
Pad.HOVER_EVERY = 0.1
function Pad.HoverTick(dt)
  Pad.hoverWait = (Pad.hoverWait or 0) - (dt or 0)
  if Pad.hoverWait > 0 then return end
  Pad.hoverWait = Pad.HOVER_EVERY
  local on = Pad.bound and Pad.used and not Pad.MenuOpen() and not Pad.pick
  local want = on and (Pad.StopAt() or Pad.IconAt()) or nil
  Pad.SetHovered(want)
  -- (none of those: a jump or swim on the route under it, item 121)
  Pad.SetRouteHover(on and not want and not Pad.Drawing() and Pad.RouteAt() or nil)
end
function Pad.SetHovered(b)
  local old = Pad.hovered
  if b == old then return end
  Pad.hovered = b
  if old then
    local leave = old.GetScript and old:GetScript("OnLeave")
    if leave then pcall(leave, old) end
  end
  if b then
    local enter = b.GetScript and b:GetScript("OnEnter")
    if enter then pcall(enter, b) end
  end
end
-- The crosshair on a jump or swim of the route (Kooki3z 2026-11-26, item 121: "add crosshair hover for spell jumps and
-- swimming to press X like how we do with stops to remove them for controller"): the mouse's own hit-tests at the
-- crosshair (G.SwimAt, G.JumpAt at G.CrosshairSpot, the swim first as the right-click looks), shown as picking
-- shows one (Pad.PickMark's ring, its tooltip with the pad's X for the avoid, a jump's landing ring), X asks the
-- right-click's question there (G.SwimClick, G.JumpClick), A takes it; Y then takes it back (Nav.UndoAvoid) while the
-- crosshair stays where it was taken. Picking (LB + A) is as it was.
Pad.routeHover, Pad.routeAsk, Pad.routeUndo = nil, nil, nil
-- { kind = "swim" | "jump", x, y (round G.markLayer's middle), sg } at the crosshair, or nil
function Pad.RouteAt()
  local g = G()
  if not (g and g.CrosshairSpot and g.SwimAt and g.JumpAt) then return nil end
  local cx, cy = g.CrosshairSpot()
  if not cx then return nil end
  local x, y, sg = g.SwimAt(cx, cy)
  if sg then return { kind = "swim", x = x, y = y, sg = sg } end
  x, y, sg = g.JumpAt(cx, cy)
  if sg then return { kind = "jump", x = x, y = y, sg = sg } end
  return nil
end
-- what a route hover is on: the same one again in another redraw (the segs are reused, their pieces aren't)
local function RouteKey(h)
  local sg = h and h.sg
  if not sg then return nil end
  return h.kind .. tostring(sg.part) .. ":" .. tostring(sg.i) .. ":" .. tostring(sg.t1)
end
-- X on it: the right-click's question there; a swim with no way round by land stays (said)
function Pad.AskRouteAvoid(h)
  local g = G()
  local vx, vy, vc = g.PadView()
  local ok
  if h.kind == "swim" then
    if g.SwimSegStays(h.sg) then
      if ns.Print then ns.Print(L["No way round by land: this swim stays."]) end
      return true
    end
    ok = g.SwimClick(h.x, h.y, h.sg)
  else
    ok = g.JumpClick(h.x, h.y, h.sg)
  end
  Pad.routeAsk = ok and vx and { cont = vc, x = vx, y = vy } or nil
  return ok and true or false
end
-- A question up taken (A, or Yes): one asked at the crosshair for a jump or swim marks the spot for Y's undo
function Pad.TakeAsk(b)
  local ok = Click(b)
  if ok and Pad.routeAsk then Pad.routeUndo = Pad.routeAsk end
  Pad.routeAsk = nil
  return ok
end
-- an avoid taken at the crosshair, the crosshair still on its spot (NEAR_UI) and it can still be taken back
function Pad.UndoHere()
  local u = Pad.routeUndo
  if not u then return false end
  local N = ns.Nav
  if not (N and N.CanUndoAvoid and N.CanUndoAvoid()) then
    Pad.routeUndo = nil
    return false
  end
  local g = G()
  local vx, vy, vc, s = g.PadView()
  if not (vx and s) or vc ~= u.cont then return false end
  return math.sqrt((vx - u.x) ^ 2 + (vy - u.y) ^ 2) * s <= Pad.NEAR_UI
end
-- the hover's tooltip, owned by the ring: as the mouse's hover (G.JumpTip, G.SwimTip), the avoid by the pad's X in the
-- stop hover's color (G.PadTipLine); the undo's, Y's
function Pad.RouteTip(m, h)
  local g = G()
  GameTooltip:SetOwner(m, "ANCHOR_RIGHT")
  if not h then
    ns.TipActionTitle(GameTooltip, (ns.Format or string.format)(L["%s: %s"], Pad.ActionIcon("menu"), L["Undo"]))
    GameTooltip:Show()
    return
  end
  local key = Pad.Key("remove") and Pad.ActionIcon("remove") or nil
  local tip = h.kind == "jump" and g.JumpTip(h.info or g.JumpInfo(h.sg), key) or g.SwimTip(h.sg, key)
  GameTooltip:SetText(tip.title, 1, 1, 1)
  g.AddTipLines(GameTooltip, tip)
  GameTooltip:Show()
end
-- each hover look: the jump or swim under the crosshair (or none), its ring, tooltip and landing; while picking,
-- picking's own (Pad.PickTick)
function Pad.SetRouteHover(h)
  local g = G()
  local old = Pad.routeHover
  Pad.routeHover = h
  local MX = ns.MapExtras
  if h and h.kind == "jump" then
    h.info = g.JumpInfo(h.sg)
    if MX and MX.ShowLanding then MX.ShowLanding(g, h.sg, h.info) end -- (the map may have moved: each look)
  elseif old and old.kind == "jump" and MX and MX.ShowLanding then
    MX.ShowLanding(g, nil)
  end
  if Pad.pick then
    Pad.routeTip = nil
    return
  end
  local undo = not h and Pad.UndoHere()
  local m = (h or undo) and Pad.PickMark() or Pad.pickMark
  if m then
    m:SetShown((h or undo) and true or false)
    m:SetAlpha(1)
  end
  local asked = (g.jumpAsk and g.jumpAsk:IsShown()) or (g.removeAsk and g.removeAsk:IsShown())
  local want = not asked and (h and RouteKey(h) or undo and "undo") or nil
  local own = m and GameTooltip and GameTooltip:IsShown() and GameTooltip:GetOwner() == m
  if want and (want ~= Pad.routeTip or not own) then
    Pad.RouteTip(m, h)
  elseif not want and Pad.routeTip and own then
    GameTooltip:Hide()
  end
  Pad.routeTip = want
end
Pad.SEARCH_REPEAT_FIRST, Pad.SEARCH_REPEAT = 0.35, 0.1 -- (seconds: held, the search's next row after these)
-- The player moving their character (the game's own movement, the left stick or the keys; never the D-pad panning the
-- map, which moves only the view): the controller's map menu and the search, its keyboard with it, closed as they start
-- (Kooki3z 2026-11-20: "it moves the character, which btw would and should close map menu"). The controller in use
-- only: a mouse player's menu keeps its own timer.
function Pad.MoveTick()
  local g = G()
  local moving = g.PlayerMoving and g.PlayerMoving() or false
  local started = moving and not Pad.wasMoving
  Pad.wasMoving = moving
  if not (started and Pad.used) then return false end
  local closed = false
  if Pad.MenuOpen() then
    Pad.CloseMenu()
    closed = true
  end
  if g.searchPanel and g.searchPanel:IsShown() then
    g.searchPanel:Hide()
    closed = true
  end
  return closed
end
function Pad.Tick(dt)
  if not Pad.bound or not dt or dt <= 0 then return end
  Pad.RawScan()
  local g = G()
  Pad.HoverTick(dt)
  Pad.PickTick(dt)
  Pad.MoveTick()
  local PK = ns.PadKeys
  if PK then PK.Refresh() end -- (the search's legend and keyboard: shown while the controller has the search)
  local searching = PK and (PK.Wants() or (g.SearchOpen and g.SearchOpen())) or false
  if searching and Pad.focus then Pad.SetFocus(nil) end -- (the map menu's ring: the search's turn)
  if Pad.MenuOpen() and not searching then
    -- (held open while the controller's in use only: with one connected and the mouse in use, the menu keeps its own
    -- MENU_IDLE timer; Kooki3z 2026-12-02, "map menu is suppose to close after 20s untouched and it doesn't now")
    if g.mapMenu and Pad.used then g.mapMenu.idle = 0 end
    if Pad.focus and not Pad.focus:IsShown() then Pad.SetFocus(nil) end
    -- (just opened: the focus on the first of the drawer's as it slides out, not on the row's always-shown buttons
    -- that were there first (Import and Share's since 1.4.2), till a control is pressed or a moment's gone)
    if Pad.menuFresh then
      local first = Pad.MenuButtons()[1]
      if first and Pad.focus ~= first and Pad.used then Pad.SetFocus(first) end
      Pad.menuFresh = Pad.menuFresh - (dt or 0)
      if Pad.menuFresh <= 0 then Pad.menuFresh = nil end
    end
    -- (the drawer slid out: its first button; not with the mouse in use, asked 2026-11-16: "if the player starts using
    -- the mouse again stop the map menu highlighting for a selection, its fighting the mouse selection and shows
    -- tooltips")
    if not Pad.focus and Pad.used then Pad.Move(0) end
    if g.NoMapPadStop then g.NoMapPadStop() end -- (the map's controls let go meanwhile: the other map addon's view stopped)
    return
  end
  local H = Pad.HeldNow
  local dx = ((H("panRight") and 1 or 0) - (H("panLeft") and 1 or 0))
  local dy = ((H("panUp") and 1 or 0) - (H("panDown") and 1 or 0))
  -- (searching: up and down step through the results as the arrow keys do, a step a press and then repeating while
  -- held; the map isn't panned up or down meanwhile. Kooki3z 2026-11-20: "When search is active and controller is on,
  -- support D-pad for selecting line like arrow keys do". The keyboard open: all four move on its keys, PadKeys.Tick)
  if searching then
    if not PK.Tick(dt, dx, dy) then dx = 0 end
    dy = 0
  else
    Pad.searchDir = nil
  end
  local zIn, zOut = H("zoomIn"), H("zoomOut")
  -- (held: a frame's worth, `dt`; over another map addon's map each moves its view a frame's step, G.NoMapPadMove)
  if dx ~= 0 or dy ~= 0 then g.PadPan(dx * Pad.PAN_UI * dt, dy * Pad.PAN_UI * dt, dt) end
  if zOut and not zIn then g.PadZoom(Pad.ZOOM_TIMES ^ dt, dt) end -- (out: more yards in view)
  if zIn and not zOut then g.PadZoom(Pad.ZOOM_TIMES ^ -dt, dt) end
  if (dx ~= 0 or dy ~= 0 or zIn or zOut) and g.Redraw then
    g.Redraw()
  elseif g.NoMapPadStop then
    g.NoMapPadStop() -- (let go: the other map addon's view stays where it is)
  end
end

-- The route's jumps and swims with the pad (item 96, Kooki3z for 1.4.1: "controller support for the right-click avoids
-- on jumps and swims ... cycling through the route's jumps/swims ... a highlight on the selected one with its tooltip,
-- and a button ... for the same action as right-click ... and undo"). Picking (the "avoids" control, LB + A): the view's
-- middle on each in turn (G.PadLookAt), a ring of our own round it and its tooltip, as the mouse's hover shows (the
-- avoid's line naming the pad's button); the D-pad (right/down the next, left/up the one before) or the control again
-- moves along them in the route's order; X (Remove's button) or A asks the right-click's question there (G.AskJump:
-- "Avoid Spell Jumps" / "Avoid Jumps" for the stop; a swim's "Remove?": avoid swimming for the stop), A takes it, B
-- lets it go; Y (the map menu's button) takes the last avoid back (Nav.UndoAvoid); B again, done. The triggers zoom
-- about it; the left stick press is done picking and follows the player. The legend and box name these meanwhile.
-- Nothing of Blizzard's: our map, our ring, the tooltip owned by our frame.
Pad.PICK_RING = 34 -- (UI units: the ring round the one picked)
Pad.PICK_SAME_YD = 15 -- (the route worked out again: the one picked kept when one of its kind is this near its spot)
Pad.pick = nil -- { list, at, cur = { kind, cont, x, y }, sig, t, tipFor }
function Pad.Picking() return (Pad.pick ~= nil and Pad.bound) and true or false end
-- a flat point list's spot halfway along it
local function Halfway(pts)
  local total = 0
  for k = 1, #pts - 3, 2 do total = total + math.sqrt((pts[k + 2] - pts[k]) ^ 2 + (pts[k + 3] - pts[k + 1]) ^ 2) end
  local half, run = total / 2, 0
  for k = 1, #pts - 3, 2 do
    local d = math.sqrt((pts[k + 2] - pts[k]) ^ 2 + (pts[k + 3] - pts[k + 1]) ^ 2)
    if d > 0 and run + d >= half then
      local t = (half - run) / d
      return pts[k] + (pts[k + 2] - pts[k]) * t, pts[k + 1] + (pts[k + 3] - pts[k + 1]) * t
    end
    run = run + d
  end
  return pts[1], pts[2]
end
-- The route's jumps (a run of drop or jump pieces: one) and swims (Nav.SwimSpans, on through the pieces while in the
-- water: one), in the route's order: { kind = "jump" | "swim", part, i (its first piece), t1, t2 (a swim's on it),
-- cont, x, y (halfway along it), stop }.
function Pad.AvoidItems()
  local N, R = ns.Nav, ns.Router
  local route = N and N.route
  local out = {}
  if not (route and route.parts and R) then return out end
  for p = 1, #route.parts do
    local part = route.parts[p]
    local pts, kinds = part.pts, part.kinds
    local n = pts and kinds and (#pts / 2 - 1) or 0
    local swim
    local i = 1
    while i <= n do
      local k = kinds[i]
      if k == R.KIND_DROP or k == R.KIND_JUMP then
        swim = nil
        local j = i
        while j < n and kinds[j + 1] == k do j = j + 1 end
        local seg = {}
        for q = i, j + 1 do seg[#seg + 1], seg[#seg + 2] = pts[2 * q - 1], pts[2 * q] end
        local x, y = Halfway(seg)
        out[#out + 1] = { kind = "jump", part = part, i = i, cont = part.cont, x = x, y = y, stop = part.stop or 1 }
        i = j + 1
      else
        local sp = N.SwimSpans and N.SwimSpans(part, i)
        if sp then
          local x1, y1, x2, y2 = pts[2 * i - 1], pts[2 * i], pts[2 * i + 1], pts[2 * i + 2]
          for s = 1, #sp - 1, 2 do
            local t1, t2 = sp[s], sp[s + 1]
            local bx, by = x1 + (x2 - x1) * t2, y1 + (y2 - y1) * t2
            if swim and swim.open and t1 <= 1e-6 then -- (on from the piece before)
              swim.pts[#swim.pts + 1], swim.pts[#swim.pts + 2] = bx, by
            else
              swim = { kind = "swim", part = part, i = i, t1 = t1, t2 = t2, cont = part.cont, stop = part.stop or 1,
                pts = { x1 + (x2 - x1) * t1, y1 + (y2 - y1) * t1, bx, by } }
              out[#out + 1] = swim
            end
            swim.open = t2 >= 1 - 1e-6
          end
        else
          swim = nil
        end
        i = i + 1
      end
    end
  end
  for _, it in ipairs(out) do
    if it.pts then
      it.x, it.y = Halfway(it.pts)
      it.pts, it.open = nil, nil
    end
  end
  return out
end
-- the route as it is now, to tell when it was worked out again (or walked along: its first part cut)
local function RouteSig()
  local r = ns.Nav and ns.Nav.route
  local parts = r and r.parts
  if not parts then return "" end
  return tostring(r) .. tostring(parts[1]) .. #parts
end
function Pad.PickItem()
  local p = Pad.pick
  return p and p.at and p.list[p.at] or nil
end
-- the ring round the one picked: at the map's middle, where the view puts it
function Pad.PickMark()
  local m = Pad.pickMark
  if m then return m end
  local g = G()
  local canvas = g and g.Canvas and g.Canvas()
  if not canvas then return nil end
  m = CreateFrame("Frame", nil, canvas)
  m:SetPoint("CENTER", canvas, "CENTER", 0, 0)
  m:SetFrameLevel((canvas:GetFrameLevel() or 1) + 49)
  m.agpsOverHud = true -- (no map icon: over the map's buttons and text too, GPSFrame's G.ApplyHud)
  local t = m:CreateTexture(nil, "OVERLAY")
  t:SetAllPoints()
  t:SetBlendMode("ADD")
  t:SetVertexColor(1, 0.82, 0.1)
  m.tex = t
  local u = Pad.PICK_RING
  if g.FitFrameArt then
    u = g.FitFrameArt(t, m, Pad.PICK_RING)
  else
    t:SetTexture("Interface\\AddOns\\AzerothGPS\\Media\\MapMenu")
  end
  m:SetSize(u, u)
  m:Hide()
  Pad.pickMark = m
  return m
end
-- the one at `k` picked: the view's middle on it
function Pad.PickAt(k)
  local p = Pad.pick
  local it = p and p.list[k]
  if not it then return false end
  p.at, p.cur, p.tipFor = k, { kind = it.kind, cont = it.cont, x = it.x, y = it.y }, nil
  local g = G()
  local mark = Pad.PickMark()
  if mark then mark:Show() end -- (shown at once: its hint, Pad.HintTargets)
  if g.removeAsk then g.removeAsk:Hide() end
  if g.jumpAsk then g.jumpAsk:Hide() end
  g.PadLookAt(it.cont, it.x, it.y)
  if g.Redraw then g.Redraw() end
  return true
end
function Pad.StartPick()
  local g = G()
  if not (g and Pad.bound and g.PadLookAt) or Pad.Drawing() then return false end -- (the pad's map only)
  local list = Pad.AvoidItems()
  local N = ns.Nav
  if #list == 0 and not (N.CanUndoAvoid and N.CanUndoAvoid()) then
    if ns.Print then ns.Print(L["No jumps or swims on the route."]) end
    return false
  end
  Pad.SetHovered(nil)
  Pad.pick = { list = list, sig = RouteSig(), t = 0 }
  if #list > 0 then Pad.PickAt(1) end
  Pad.ShowMarks(Pad.bound)
  return true
end
-- Done picking (`quiet`: the marks left as they are, the caller lays them out)
function Pad.EndPick(quiet)
  local p = Pad.pick
  Pad.pick = nil
  local m = Pad.pickMark
  if m then
    m:Hide()
    if GameTooltip and GameTooltip.GetOwner and GameTooltip:GetOwner() == m then GameTooltip:Hide() end
  end
  if p and not quiet then Pad.ShowMarks(Pad.bound) end
  return true
end
-- the list made again when the route changed: the one picked kept where one of its kind is still there, else none
-- (the next press picks the one nearest it)
function Pad.PickRefresh()
  local p = Pad.pick
  if not p then return end
  local sig = RouteSig()
  if sig == p.sig then return end
  p.sig = sig
  p.list = Pad.AvoidItems()
  p.at, p.tipFor = nil, nil
  local cur = p.cur
  if not cur then return end
  local best, bd
  for k, it in ipairs(p.list) do
    if it.kind == cur.kind and it.cont == cur.cont then
      local d = (it.x - cur.x) ^ 2 + (it.y - cur.y) ^ 2
      if d <= Pad.PICK_SAME_YD ^ 2 and (not bd or d < bd) then best, bd = k, d end
    end
  end
  p.at = best
end
-- the next one along the route (`step` 1) or the one before (-1), round at the ends; none picked: the nearest the last
function Pad.PickStep(step)
  local p = Pad.pick
  if not p then return false end
  Pad.PickRefresh()
  local n = #p.list
  if n == 0 then
    if ns.Print then ns.Print(L["No jumps or swims on the route."]) end
    return true
  end
  local k = 1
  if p.at then
    k = ((p.at - 1 + step) % n) + 1
  elseif p.cur then
    local bd
    for j, it in ipairs(p.list) do
      local d = it.cont == p.cur.cont and (it.x - p.cur.x) ^ 2 + (it.y - p.cur.y) ^ 2 or math.huge
      if not bd or d < bd then k, bd = j, d end
    end
  end
  return Pad.PickAt(k)
end
-- the right-click's question for the one picked, over it
function Pad.PickAvoid()
  Pad.PickRefresh()
  local it = Pad.PickItem()
  local g = G()
  if not it then return false end
  if it.kind == "jump" then
    local info = g.JumpInfo({ part = it.part, i = it.i })
    if not info then return false end
    g.AskJump(info, 0, 0)
    return true
  end
  if g.SwimSegStays({ part = it.part, i = it.i, t1 = it.t1, t2 = it.t2 }) then -- (no way round by land: it stays)
    if ns.Print then ns.Print(L["No way round by land: this swim stays."]) end
    return true
  end
  g.AskRemove({ swim = true, swimX = 0, swimY = 0, swimPart = it.part, swimI = it.i, swimT1 = it.t1, swimT2 = it.t2 })
  return true
end
-- the last avoid taken back (Nav.UndoAvoid: the mouse's too)
function Pad.PickUndo()
  if ns.Nav.UndoAvoid and ns.Nav.UndoAvoid() then
    if Pad.pick then Pad.pick.sig = nil end -- (looked at again as the route comes back)
    return true
  end
  if ns.Print then ns.Print(L["Nothing to undo."]) end
  return false
end
-- the controls while picking; nil: not its (the zoom)
function Pad.PickRun(has)
  local g = G()
  local q = Pad.Question()
  if q then
    if has.yes then return Click(q.yes) end
    if has.back then return Click(q.no) end
    return true
  end
  local ja = g.jumpAsk and g.jumpAsk:IsShown() and g.jumpAsk
  local ra = g.removeAsk and g.removeAsk:IsShown() and g.removeAsk
  if ja or ra then -- (the avoid asked: A takes it, B lets it go)
    if has.yes or has.select then return Click(ja and ja.buttons[1] or ra) end
    if has.back then
      (ja or ra):Hide()
      return true
    end
  end
  if has.avoids or has.panRight or has.panDown then return Pad.PickStep(1) end
  if has.panLeft or has.panUp then return Pad.PickStep(-1) end
  if has.remove or has.select or has.yes then return Pad.PickAvoid() end
  if has.menu then return Pad.PickUndo() end
  if has.back then return Pad.EndPick() end
  if has.recenter then
    Pad.EndPick()
    return nil -- (and back on the player, as ever)
  end
  if has.click then return true end -- (LB, the pair's own button: nothing under the ring clicked)
  return nil
end
-- the one picked shown: its tooltip, as the mouse's hover shows it, the avoid by the pad's button
function Pad.PickTip(it)
  local g = G()
  local m = Pad.PickMark()
  local p = Pad.pick
  if not (m and it and p and GameTooltip) then return end
  local key = Pad.Key("remove") and Pad.ActionIcon("remove") or Pad.ActionIcon("select")
  local tip
  if it.kind == "jump" then
    tip = g.JumpTip(g.JumpInfo({ part = it.part, i = it.i }), key)
  else
    tip = g.SwimTip({ part = it.part, i = it.i, t1 = it.t1, t2 = it.t2 }, key)
  end
  GameTooltip:SetOwner(m, "ANCHOR_RIGHT")
  GameTooltip:SetText(string.format("%s  |cff9d9d9d%d/%d|r", tip.title, p.at, #p.list), 1, 1, 1)
  g.AddTipLines(GameTooltip, tip)
  GameTooltip:Show()
  p.tipFor = it
end
-- every frame while picking: the list looked at again (HOVER_EVERY), the ring pulsing, the tooltip kept up (not while
-- its question is)
function Pad.PickTick(dt)
  local p = Pad.pick
  if not p then return end
  p.t = (p.t or 0) + (dt or 0)
  Pad.pickWait = (Pad.pickWait or 0) - (dt or 0)
  local look = Pad.pickWait <= 0
  if look then
    Pad.pickWait = Pad.HOVER_EVERY
    Pad.PickRefresh()
  end
  local it = Pad.PickItem()
  local m = Pad.PickMark()
  if not m then return end
  m:SetShown(it ~= nil)
  if it then m:SetAlpha(0.55 + 0.45 * math.abs(math.cos(p.t * math.pi))) end
  local g = G()
  local asked = (g.jumpAsk and g.jumpAsk:IsShown()) or (g.removeAsk and g.removeAsk:IsShown())
  local own = GameTooltip and GameTooltip:IsShown() and GameTooltip:GetOwner() == m
  if it and not asked then
    if (own and p.tipFor ~= it) or (not own and look) then Pad.PickTip(it) end
  elseif own then
    GameTooltip:Hide()
    p.tipFor = nil
  end
end

-- The map menu with the pad (asked 2026-11-16): its button ("menu", Y) opens and closes it; open, the pan controls move
-- a focus ring of ours over its buttons in their order (the column going up, then the row going right; up and right
-- the next, down and left the one before), the stop's button presses the one in focus (a group's opens its buttons,
-- the focus on its first), Back shuts an open group or Quick Find first, then the menu. Its tooltip shows as on hover.
-- Nothing of Blizzard's gamepad focus: a ring of our own.
-- A companion addon's own button on the map (API 27, AzerothGPS.PadButton: one it places itself on
-- API.MapButtonParent(), not a map menu button): with the map menu open the D-pad reaches it in with our buttons, by
-- where it is on the screen (the column's if it's nearer the column, else the row's), and A clicks it (its OnClick, as
-- for ours). Hidden: skipped. Never a protected (secure) button: our insecure code can't click one, so it's refused.
Pad.companionButtons, Pad.companionList = {}, {}
local function Plain(s)
  if type(s) == "number" then s = tostring(s) end
  if type(s) ~= "string" then return nil end
  s = s:gsub("|c%x%x%x%x%x%x%x%x", ""):gsub("|r", ""):gsub("|T.-|t", ""):gsub("|A.-|a", ""):gsub("[\r\n]+", " ")
  s = s:gsub("|", "||")
  return s ~= "" and s or nil
end
-- true when registered (or, `label` nil, let go); false and why ("bad_button", "secure")
function Pad.RegisterButton(b, label, tip)
  if type(b) ~= "table" or type(b.GetScript) ~= "function" or type(b.IsShown) ~= "function" then
    return false, "bad_button"
  end
  if label == nil then
    if Pad.companionButtons[b] then
      Pad.companionButtons[b] = nil
      for i = #Pad.companionList, 1, -1 do
        if Pad.companionList[i] == b then table.remove(Pad.companionList, i) end
      end
      if Pad.focus == b then Pad.SetFocus(nil) end
    end
    return true
  end
  local okP, prot = pcall(function() return b.IsProtected and b:IsProtected() end)
  if okP and prot then return false, "secure" end
  if not Pad.companionButtons[b] then Pad.companionList[#Pad.companionList + 1] = b end
  Pad.companionButtons[b] = { label = Plain(label), tip = Plain(tip) }
  return true
end
-- the registered buttons shown now, in the order registered
function Pad.PadButtonsShown()
  local out = {}
  for _, b in ipairs(Pad.companionList) do
    local ok, on = pcall(function() return b:IsVisible() end)
    if ok and on then out[#out + 1] = b end
  end
  return out
end
local function Mid(b)
  local ok, x, y = pcall(function() return b:GetCenter() end)
  if ok and type(x) == "number" and type(y) == "number" then return x, y end
  return nil
end
-- each shown registered button into the column (going up: by its height) or the row (going right: by its x), after
-- the last of ours below or left of it; on the column when it's nearer it
function Pad.PlaceCompanions(col, row)
  -- (one the map already has, a companion's button taken in as a quick slot (the one under its figure, GPSFrame's
  -- G.SyncCompanions): left where it is, never listed twice: twice, the D-pad's left found it again and stayed on it)
  local have = {}
  for _, b in ipairs(col) do have[b] = true end
  for _, b in ipairs(row) do have[b] = true end
  for _, b in ipairs(Pad.PadButtonsShown()) do
    if not have[b] then
    have[b] = true
    local x, y = Mid(b)
    local dc, dr = math.huge, math.huge
    if x then
      for _, o in ipairs(col) do local ox = Mid(o) if ox then dc = math.min(dc, math.abs(ox - x)) end end
      for _, o in ipairs(row) do local _, oy = Mid(o) if oy then dr = math.min(dr, math.abs(oy - y)) end end
    end
    local onCol = (#row == 0) or (#col > 0 and dc <= dr)
    local list = onCol and col or row
    local at = #list + 1
    if x then
      for i, o in ipairs(list) do
        local ox, oy = Mid(o)
        if ox and ((onCol and oy > y) or (not onCol and ox > x)) then at = i break end
      end
    end
    table.insert(list, at, b)
    end
  end
end
-- The map menu's ring back on a button of the menu's (a companion's choice menu let go: Choices.lua), the menu opened
-- for it if it closed meanwhile. True when it's there.
function Pad.FocusButton(b)
  if not (b and Pad.bound) then return false end
  if not Pad.MenuOpen() then Pad.OpenMenu() end
  for _, x in ipairs(Pad.MenuButtons()) do
    if x == b then
      Pad.SetFocus(b)
      return true
    end
  end
  return false
end
function Pad.MenuOpen()
  local g = G()
  return (g and g.mapMenu and g.mapMenu:IsShown() and Pad.bound) and true or false
end
function Pad.MenuButtons()
  local g = G()
  local out = {}
  local function add(b)
    if b and b.IsShown and b:IsShown() then out[#out + 1] = b end
  end
  -- (the Quest Route button's toggle icons out, QuestWays.lua: theirs, as Quick Find's)
  if g.QuestWaysOpen and g.QuestWaysOpen() then
    for _, b in ipairs(g.QuestWaysAllButtons and g.QuestWaysAllButtons() or g.QuestWaysButtons()) do add(b) end
    if #out > 0 then return out end
  end
  -- (a flyout in Quick Find's open, Ammo's arrows and bullets: its buttons)
  local sub = g.quickFindOpen and g.quickFindSub
  if sub then
    for _, e in ipairs(sub.sub or {}) do add(g.quickFindButtons and g.quickFindButtons[e.kind]) end
    if #out > 0 then return out end
  end
  if g.quickFindOpen and g.QuickFindEntries then
    for _, e in ipairs(g.QuickFindEntries()) do add(g.quickFindButtons and g.quickFindButtons[e.kind]) end
    if #out > 0 then return out end
  end
  -- (a flyout in a group's open, Map Layers' Route, Travel...: its buttons, GPSFrame's G.ToggleSubGroup)
  if g.OpenSubSlot and g.OpenSubSlot() then
    for _, b in ipairs(g.SubButtons()) do add(b) end
    if #out > 0 then return out end
  end
  local open = g.OpenGroupSlot and g.OpenGroupSlot()
  if open then
    for _, m in ipairs(open.members or {}) do add(m.button) end
    if #out > 0 then return out end
  end
  local order = { barUp = 1, menuUp = 2, barRight = 3, menuRight = 4 }
  local slots = {}
  for i, t in ipairs(g.QuickSlots and g.QuickSlots() or {}) do
    if t.button and t.button:IsShown() and order[t.where or ""] then slots[#slots + 1] = { t, i } end
  end
  table.sort(slots, function(a, b)
    local wa, wb = order[a[1].where], order[b[1].where]
    if wa ~= wb then return wa < wb end
    return a[2] < b[2]
  end)
  for _, s in ipairs(slots) do out[#out + 1] = s[1].button end
  -- (a companion's own buttons on the map, API.PadButton: in with the column and the row, by where they are)
  if Pad.PadButtonsShown()[1] then
    local col, row = Pad.MenuParts()
    if col then
      out = {}
      for _, b in ipairs(col) do out[#out + 1] = b end
      for _, b in ipairs(row) do out[#out + 1] = b end
    end
  end
  return out
end
Pad.RING_SHARE = 1.5 -- (the focus ring round a button, its size by the button's)
-- The focus ring's frame (the map menu's, and a companion's choice menu's: Choices.lua), and it put round button `b`.
function Pad.NewRing(parent)
  local r = CreateFrame("Frame", nil, parent)
  local t = r:CreateTexture(nil, "OVERLAY")
  t:SetAllPoints()
  t:SetTexture("Interface\\AddOns\\AzerothGPS\\Media\\MapMenu")
  t:SetBlendMode("ADD")
  t:SetVertexColor(1, 0.82, 0.1)
  r.tex = t
  if r.EnableMouse then r:EnableMouse(false) end
  r:Hide()
  return r
end
function Pad.PlaceRing(r, b)
  r:SetParent(b)
  r:ClearAllPoints()
  r:SetPoint("CENTER", b, "CENTER")
  -- (the round frame's art drawn at its size, pixel for pixel: GPSFrame's G.FitFrameArt; a round button's by its size in
  -- whole pixels)
  local a = b.agpsArt
  local GPS = ns.GPS
  local want = (a and a.F and a.F / a.ppu or b:GetWidth() or 26) * Pad.RING_SHARE
  if GPS and GPS.FitFrameArt then
    local u = GPS.FitFrameArt(r.tex, b, want)
    r:SetSize(u, u)
  else
    r:SetSize(want, want)
  end
  r:SetFrameLevel((b:GetFrameLevel() or 1) + 5)
  r:Show()
end
local ring
function Pad.SetFocus(b)
  local old = Pad.focus
  if old == b then return end
  if old then
    local leave = old:GetScript("OnLeave")
    if leave then pcall(leave, old) end
  end
  Pad.focus = b
  if Pad.companionTip and Pad.companionTip ~= b then
    if GameTooltip and GameTooltip.GetOwner and GameTooltip:GetOwner() == Pad.companionTip and GameTooltip_Hide then
      GameTooltip_Hide()
    end
    Pad.companionTip = nil
  end
  if not b then
    if ring then ring:Hide() end
    return
  end
  if not ring then ring = Pad.NewRing(b) end
  Pad.PlaceRing(ring, b)
  Pad.ring = ring
  local enter = b:GetScript("OnEnter")
  if enter then
    pcall(enter, b)
  else
    local e = Pad.companionButtons[b] -- (a companion's API.PadButton: its label and tip)
    if e and e.label and GameTooltip then
      GameTooltip:SetOwner(b, "ANCHOR_LEFT")
      GameTooltip:SetText(e.label, 1, 1, 1)
      if e.tip then GameTooltip:AddLine(e.tip, nil, nil, nil, true) end
      GameTooltip:Show()
      Pad.companionTip = b
    end
  end
end
-- the focus `step` along the menu's buttons (0: the first, if none yet), wrapping round
function Pad.Move(step)
  local list = Pad.MenuButtons()
  if #list == 0 then Pad.SetFocus(nil) return false end
  local at
  for i, b in ipairs(list) do
    if b == Pad.focus then at = i end
  end
  if not at then Pad.SetFocus(list[1]) return true end
  Pad.SetFocus(list[((at - 1 + step) % #list) + 1])
  return true
end
-- The map menu's own buttons as laid out: the column going up and the row going right (nil while a group or Quick
-- Find is open: one list then)
function Pad.MenuParts()
  local g = G()
  if not g or g.quickFindOpen or (g.OpenGroupSlot and g.OpenGroupSlot()) then return nil end
  if g.QuestWaysOpen and g.QuestWaysOpen() then return nil end
  local col, row = {}, {}
  local order = { barUp = 1, menuUp = 2, barRight = 3, menuRight = 4 }
  local slots = {}
  for i, t in ipairs(g.QuickSlots and g.QuickSlots() or {}) do
    if t.button and t.button:IsShown() and order[t.where or ""] then slots[#slots + 1] = { t, i } end
  end
  table.sort(slots, function(a, b)
    local wa, wb = order[a[1].where], order[b[1].where]
    if wa ~= wb then return wa < wb end
    return a[2] < b[2]
  end)
  for _, sl in ipairs(slots) do
    local w = sl[1].where
    local list = (w == "barUp" or w == "menuUp") and col or row
    list[#list + 1] = sl[1].button
  end
  Pad.PlaceCompanions(col, row)
  return col, row
end
-- The D-pad in the map menu (asked 2026-11-16: "Up/Down is only the vertical column and left/right is only the bottom
-- right row. Halfway up vertical D pad right would jump to first item on horizontal row and vise versa"): up and down
-- move along the column (from the row: the column's first), right and left along the row (from the column: the row's
-- first), each round at its end. A group or Quick Find open: its list, up and right on, down and left back.
-- The map menu button itself is the corner where the two meet (Kooki3z's rule, 2026-12-06: X on a button opens its
-- settings, its own the Map View settings): down from the column's first, left from the row's first, and from it up
-- the column and right along the row. Never the focus as the menu opens (Pad.Move: the drawer's first).
function Pad.MoveDir(dir)
  local col, row = Pad.MenuParts()
  if not col then return Pad.Move((dir == "up" or dir == "right") and 1 or -1) end
  local vertical = dir == "up" or dir == "down"
  local list = {}
  local g = G()
  local mb = g and g.mapButton
  if mb and mb:IsShown() then list[1] = mb end
  for _, b in ipairs(vertical and col or row) do list[#list + 1] = b end
  if #list == 0 or (#list == 1 and list[1] == mb) then return false end
  local at
  for i, b in ipairs(list) do if b == Pad.focus then at = i end end
  if not at then Pad.SetFocus(list[list[1] == mb and 2 or 1]) return true end -- (from the other one: its first)
  local step = (dir == "up" or dir == "right") and 1 or -1
  Pad.SetFocus(list[((at - 1 + step) % #list) + 1])
  return true
end
function Pad.OpenMenu()
  local g = G()
  if not (g and g.mapMenu) then return false end
  g.mapMenu:Show()
  g.mapMenu.idle = 0
  Pad.SetFocus(nil)
  Pad.Move(0)
  Pad.menuFresh = Pad.MENU_FRESH_SECONDS
  Pad.ShowMarks(true)
  return true
end
function Pad.CloseMenu()
  local g = G()
  Pad.SetFocus(nil)
  if g.CloseQuestWays then g.CloseQuestWays() end
  if g.quickFindOpen and g.SetQuickFindOpen then g.SetQuickFindOpen(false) end
  if g.CloseOpenGroup then g.CloseOpenGroup() end
  if g.mapMenu then g.mapMenu:Hide() end
  Pad.ShowMarks(Pad.bound)
  return true
end
-- The button whose group (or Quick Find) is open in the map menu: Back's way out of it; nil with none open.
function Pad.MenuParent()
  local g = G()
  if not g then return nil end
  if g.QuestWaysOpen and g.QuestWaysOpen() and g.questWays.owner and g.questWays.owner:IsShown() then
    return g.questWays.owner
  end
  local sub = g.quickFindOpen and g.quickFindSub
  if sub then
    local pb = g.quickFindButtons and g.quickFindButtons[sub.kind]
    if pb and pb:IsShown() then return pb end
  end
  if g.quickFindOpen then
    for _, t in ipairs(g.QuickSlots and g.QuickSlots() or {}) do
      if t.id == "quickFind" and t.button and t.button:IsShown() then return t.button end
    end
  end
  local inner = g.OpenSubSlot and g.OpenSubSlot()
  if inner and inner.button and inner.button:IsShown() then return inner.button end
  local open = g.OpenGroupSlot and g.OpenGroupSlot()
  return open and open.button or nil
end
-- the focus on a quick slot by its id, if shown (back from its flyout)
function Pad.FocusSlot(id)
  local g = G()
  for _, t in ipairs(g.QuickSlots and g.QuickSlots() or {}) do
    if t.id == id and t.button and t.button:IsShown() then Pad.SetFocus(t.button) return true end
  end
  return Pad.Move(0)
end
Pad.MENU_FRESH_SECONDS = 1
function Pad.MenuRun(has, down)
  if not down then return nil end
  if not has.menu then Pad.menuFresh = nil end -- (a control pressed: the focus the player's from now)
  local g = G()
  if g.mapMenu then g.mapMenu.idle = 0 end
  local q = Pad.Question()
  if q and has.yes then return Click(q.yes) end
  if q and has.back then return Click(q.no) end
  if has.menu then
    if Pad.MenuOpen() then return Pad.CloseMenu() end
    return Pad.OpenMenu()
  end
  if has.back then
    -- (a flyout in a flyout, Quick Find's Ammo: back to its button; asked 2026-11-16, "we need to support sub menu
    -- nesting navigation")
    local sub = g.quickFindOpen and g.quickFindSub
    if sub and g.SetQuickFindOpen then
      g.SetQuickFindOpen(true, nil)
      Pad.SetFocus(nil)
      local pb = g.quickFindButtons and g.quickFindButtons[sub.kind]
      if pb and pb:IsShown() then Pad.SetFocus(pb) else Pad.Move(0) end
      return true
    end
    if g.quickFindOpen and g.SetQuickFindOpen then
      g.SetQuickFindOpen(false)
      Pad.SetFocus(nil)
      return Pad.FocusSlot("quickFind")
    end
    -- (a flyout in a group's, Map Layers' Route...: back to its button, its group still out)
    local inner = g.OpenSubSlot and g.OpenSubSlot()
    if inner and g.CloseOpenSub and g.CloseOpenSub() then
      Pad.SetFocus(nil)
      if inner.button and inner.button:IsShown() then Pad.SetFocus(inner.button) else Pad.Move(0) end
      return true
    end
    local open = g.OpenGroupSlot and g.OpenGroupSlot()
    if open and g.CloseOpenGroup and g.CloseOpenGroup() then
      Pad.SetFocus(nil)
      if open.button and open.button:IsShown() then Pad.SetFocus(open.button) else Pad.Move(0) end
      return true
    end
    return Pad.CloseMenu()
  end
  -- (Select alone on the Shopping List button: its Shift-click, the list's window; Kooki3z 2026-12-08)
  local alt = has.click and not (has.select or has.yes) and Pad.focus and g.MENU_ALT_CLICK
    and g.MENU_ALT_CLICK[Pad.focus.agpsMenuId or ""]
  if alt then
    alt()
    return true
  end
  if has.select or has.yes or has.click then -- (Select too: it presses what's under it)
    local b = Pad.focus
    if not b then return Pad.Move(0) end
    local was = Pad.MenuButtons()
    Click(b)
    if not Pad.MenuOpen() then
      Pad.SetFocus(nil)
      Pad.ShowMarks(Pad.bound)
      return true
    end
    -- (a group or Quick Find opened: the focus on its first button)
    local now = Pad.MenuButtons()
    if now[1] and now[1] ~= was[1] then
      Pad.SetFocus(nil)
      Pad.Move(0)
    end
    return true
  end
  -- (a button with a right-click of its own, the Quest Route button's menu of toggles: Remove's button, X, as its
  -- right-click; asked 2026-11-22 for 1.3.14)
  if has.remove and Pad.focus and Pad.focus.agpsRightClick then
    local on = Pad.focus:GetScript("OnClick")
    if on then on(Pad.focus, "RightButton") end
    return true
  end
  if has.panUp then return Pad.MoveDir("up") end
  if has.panDown then return Pad.MoveDir("down") end
  if has.panRight then return Pad.MoveDir("right") end
  if has.panLeft then return Pad.MoveDir("left") end
  return true -- (the map's own controls: not while the menu is open)
end

-- A control done once, as from its macro (Pad.MACROS): as its button pressed and let go; the pan and zoom controls one
-- step (the map menu open: the focus moved, as the pad's). The map menu opened or closed with no pad in use too.
function Pad.MacroRun(id)
  local a = Pad.Action(id)
  local g = G()
  if not (a and g) then return false end
  if a.game then
    if AzerothGPS_ToggleMap then AzerothGPS_ToggleMap() end
    return true
  end
  if id == "menu" then
    if g.mapMenu and g.mapMenu:IsShown() then return Pad.CloseMenu() end
    if Pad.bound then return Pad.OpenMenu() end
    if not g.mapMenu then return false end
    g.mapMenu:Show()
    g.mapMenu.idle = 0
    return true
  end
  if Pad.HELD[id] and not Pad.MenuOpen() then
    if id == "zoomIn" or id == "zoomOut" then
      g.WheelZoom(id == "zoomIn" and 1 / g.ZOOM_STEP or g.ZOOM_STEP)
    else
      local s = Pad.PAN_STEP
      g.PadPan(id == "panRight" and s or id == "panLeft" and -s or 0, id == "panUp" and s or id == "panDown" and -s or 0)
    end
    if g.Redraw then g.Redraw() end
    return true
  end
  local r = Pad.Run({ id }, true)
  Pad.Run({ id }, false)
  if Pad.HELD[id] then Pad.held[id] = nil end
  return r
end

-- Offered once (a pad first active), and with /agps pad: "Show/Hide AzerothGPS" on the button the player presses (no
-- button assumed: Back is the game's own; asked 2026-11-16, "Back is already taken by default controller controls
-- though"). The capture Change uses, B or Escape canceling; a button the game has a binding on is asked about first.
function Pad.Offer()
  local g = G()
  if not (g and g.Ask) then return false end
  if InCombat() then
    if ns.Print then ns.Print(L["Controller: try again after the fight."]) end
    return false
  end
  if ns.db then ns.db.padOffered = true end
  return Pad.BeginCapture("toggle", function(r, key)
    if r == true and ns.Print then
      ns.Print(string.format(L["Controller: %s opens and closes the map."], Pad.BindLabel(key)))
    end
  end, true)
end
-- The game's binding on `key` now ("" or nil: none), and its name as the game's Key Bindings shows it.
function Pad.GameBinding(key)
  local act = GetBindingAction and GetBindingAction(key) or nil
  if act == "" then act = nil end
  return act
end
function Pad.BindingName(act)
  if not act then return L["nothing"] end
  if GetBindingName then
    local ok, n = pcall(GetBindingName, act)
    if ok and type(n) == "string" and n ~= "" and n ~= act then return n end
  end
  local n = rawget(_G, "BINDING_NAME_" .. act)
  return type(n) == "string" and n or act
end
-- What a capture of the game's Show/Hide key says: press a button, and how a pair is made (or that none can be).
function Pad.CaptureHint()
  local list = {}
  for key, mod in pairs(Pad.GameMods()) do
    list[#list + 1] = Pad.KeyLabel(key) .. " (" .. ({ SHIFT = L["Shift"], CTRL = L["Ctrl"], ALT = L["Alt"] })[mod] .. ")"
  end
  table.sort(list)
  if #list == 0 then
    return L["No trigger or bumper is a Shift, Ctrl or Alt in the game's Gamepad settings, so holding one makes no pair here. Set one there to use a pair such as LT + Back."]
  end
  return string.format(L["For a pair, hold %s, then press the other button."], table.concat(list, L[", "]))
end
function Pad.MaybeOffer()
  if ns.db and not ns.db.padOffered and Pad.Active() then return Pad.Offer() end
  return false
end

-- Changing a button (Options > Controller's list). Out of combat; in a fight it waits for the fight's end (Pad.pending).
-- Refused: a button another action has (but the stop's and Yes's, which share one), and none at all for Back (the way
-- out of the map). The game's own Show/Hide AzerothGPS binding is set with SetBinding and saved, the key it had let go.
-- Returns true; "wait" (in a fight); or false and why.
Pad.pending = {}
function Pad.Rebind()
  if not Pad.bound or Locked() then return end
  pcall(ClearOverrideBindings, Owner())
  Pad.bound, Pad.held = false, {}
  Pad.Apply()
end
local function Relegend()
  if Pad.legend and Pad.legend:IsShown() then Pad.legend:SetText(Pad.LegendText(true)) end
  if Pad.marksOn then Pad.ShowMarks(true) end -- (the box: its lines as bound now)
end
function Pad.SetBind(id, key)
  local a = Pad.Action(id)
  if not a then return false, "?" end
  if not key then
    if id == "back" then return false, L["Back can't be left without a button."] end
    return false, L["Not bound"]
  end
  local m, k = Pad.Split(key)
  if m and (a.game or m == k) then return false, L["This one takes a single button."] end
  local why = Pad.Taken(id, key, Pad.IsHold(id))
  if why then return false, why end
  if InCombat() then
    Pad.pending[id] = key
    return "wait", L["Changes after the fight."]
  end
  local saved = S().padBinds or {}
  if a.game and Pad.IsHold(id) then
    saved[id] = key -- (held: no game binding; the game's own on the button stays, a tap does that)
  elseif a.game then
    local old = Pad.Key(id)
    if old and old ~= key and SetBinding then pcall(SetBinding, old) end
    if SetBinding then pcall(SetBinding, key, "AZEROTHGPS_TOGGLE") end
    if SaveBindings and GetCurrentBindingSet then pcall(SaveBindings, GetCurrentBindingSet()) end
    saved[id] = key
  else
    saved[id] = key ~= a[2] and key or nil
  end
  S().padBinds = next(saved) and saved or nil
  if not a.game then Pad.Rebind() end
  Pad.pending[id] = nil
  Relegend()
  return true
end
-- Another control on `key` held the same way (`hold`): its "Already used" line, or nil. (A and A (hold) are two.)
function Pad.Taken(id, key, hold)
  for _, o in ipairs(Pad.ACTIONS) do
    if o[1] ~= id and Pad.SHARED[id] ~= o[1] and Pad.Key(o[1]) == key and Pad.IsHold(o[1]) == (hold and true or false) then
      return string.format(L["Already used: %s"], o[3] .. (hold and " " .. L["(hold)"] or ""))
    end
  end
  return nil
end
-- A control held or not (Options > Controller's Hold box). Not the pan and zoom controls (done while held), nor the
-- game's own Show/Hide key; refused when another control has its button that way. Returns true, "wait" or false, why.
-- Show/Hide held (asked 2026-11-16 with Gamepad UI's Back: "No interface frame to focus!", "Ideally Back (hold) would
-- be an option here"): no game binding then, its button watched while held (Pad.ToggleHoldTick), the game's own tap
-- left as it is.
function Pad.CanHold(id)
  local a = Pad.Action(id)
  return a and (not a.game or id == "toggle") and not Pad.HELD[id] and true or false
end
function Pad.SetHold(id, on)
  on = on and true or false
  if not Pad.CanHold(id) then return false, L["Done while held: it can't be a hold."] end
  local why = Pad.Taken(id, Pad.Key(id), on)
  if why then return false, why end
  if InCombat() then
    Pad.pending["hold:" .. id] = on
    return "wait", L["Changes after the fight."]
  end
  local a = Pad.Action(id)
  if a and a.game and on ~= Pad.IsHold(id) then
    local key = Pad.Key(id)
    local saved = S().padBinds or {}
    if on then -- (the game's binding of ours off; the button kept as ours, held)
      if key and SetBinding then
        pcall(SetBinding, key)
        if SaveBindings and GetCurrentBindingSet then pcall(SaveBindings, GetCurrentBindingSet()) end
      end
      saved[id] = key
    elseif key and Pad.GameBinding(key) == nil and SetBinding then -- (a tap again: the game's, when nothing's on it)
      pcall(SetBinding, key, "AZEROTHGPS_TOGGLE")
      if SaveBindings and GetCurrentBindingSet then pcall(SaveBindings, GetCurrentBindingSet()) end
    elseif key then
      saved[id] = nil -- (the game has the button: no tap of ours there, Change for another)
    end
    S().padBinds = next(saved) and saved or nil
  end
  local h = S().padHold or {}
  h[id] = on or nil
  S().padHold = next(h) and h or nil
  Pad.Rebind()
  Relegend()
  return true
end
-- A control on no button (Options' button window: its toggle off, or None): true, or false and why. Back always has one.
Pad.UNBOUND = "NONE"
function Pad.Unbind(id)
  local a = Pad.Action(id)
  if not a then return false, "?" end
  if id == "back" then return false, L["Back can't be left without a button."] end
  if not Pad.Key(id) then return true end
  if InCombat() then return false, L["Not during a fight."] end
  local saved = S().padBinds or {}
  if a.game then
    local old = Pad.Key(id)
    if not Pad.IsHold(id) and old and SetBinding then
      pcall(SetBinding, old)
      if SaveBindings and GetCurrentBindingSet then pcall(SaveBindings, GetCurrentBindingSet()) end
    end
    saved[id] = nil
  else
    saved[id] = a[2] and Pad.UNBOUND or nil
  end
  S().padBinds = next(saved) and saved or nil
  local h = S().padHold
  if h then
    h[id] = nil
    S().padHold = next(h) and h or nil
  end
  Pad.pending[id] = nil
  if not a.game then Pad.Rebind() end
  Relegend()
  return true
end
-- Control `id` on binding `bind` ("PAD1", "PADLTRIGGER+PAD1"), held or not, in one step (Options' button window: no
-- in-between state refused as taken). True, or false and why.
function Pad.Assign(id, bind, hold)
  hold = hold and true or false
  local a = Pad.Action(id)
  if not a or not bind then return false, "?" end
  if hold and not Pad.CanHold(id) then return false, L["Done while held: it can't be a hold."] end
  local m, k = Pad.Split(bind)
  if m and (a.game or m == k) then return false, L["This one takes a single button."] end
  local why = Pad.Taken(id, bind, hold)
  if why then return false, why end
  if InCombat() then return false, L["Not during a fight."] end
  if a.game then
    if hold ~= Pad.IsHold(id) then
      local r, w = Pad.SetHold(id, hold)
      if r ~= true then return r, w end
    end
    return Pad.SetBind(id, bind)
  end
  local saved = S().padBinds or {}
  saved[id] = bind ~= a[2] and bind or nil
  S().padBinds = next(saved) and saved or nil
  local h = S().padHold or {}
  h[id] = hold or nil
  S().padHold = next(h) and h or nil
  Pad.pending[id] = nil
  Pad.Rebind()
  Relegend()
  return true
end
-- What each control does, for its entry in Options' lists (asked 2026-11-16: "hovering this in the dropdown explains
-- the action")
Pad.ABOUT = {
  viewControls = L["Shows the controller's buttons over the map for a while, as Options draws them."],
  click = L["Clicks what's under the crosshair, as a left-click does: a dungeon's or cave's entrance opens its map, for example."],
  questRoute = L["Routes through your quest log's objectives and turn-ins, in the fastest order."],
  mapLayout = L["Switches the map between its two saved layouts: size, place and zoom."],
  pause = L["Pauses or resumes routing, the stops kept."],
  select = L["Sets a stop at the crosshair, or routes to the map icon under it."],
  yes = L["Answers Yes to a question the map asks, such as removing a stop."],
  remove = L["Removes the stop under the crosshair (it asks first)."],
  back = L["Goes back: closes the map menu or a question (No), else the map."],
  clear = L["Clears the whole route."],
  zoomIn = L["Zooms the map in while held."],
  zoomOut = L["Zooms the map out while held."],
  panUp = L["Pans the map up while held."],
  panDown = L["Pans the map down while held."],
  panLeft = L["Pans the map left while held."],
  panRight = L["Pans the map right while held."],
  recenter = L["Moves the map back to you."],
  toggle = L["Shows or hides AzerothGPS, with the map open or not."],
  menu = L["Opens and closes the map menu."],
  options = L["Opens AzerothGPS Options."],
}
-- the map's buttons back to the defaults (the game's own Show/Hide key left as the player set it)
function Pad.ResetBinds()
  if InCombat() then
    Pad.pending.reset = true
    return "wait", L["Changes after the fight."]
  end
  local keep = S().padBinds and S().padBinds.toggle
  S().padBinds = keep and { toggle = keep } or nil
  S().padHold = nil
  Pad.pending = {}
  Pad.Rebind()
  Relegend()
  return true
end
function Pad.ApplyPending()
  if InCombat() then return end
  local p = Pad.pending
  Pad.pending = {}
  if p.reset then Pad.ResetBinds() end
  for id, key in pairs(p) do
    local hold = type(id) == "string" and id:match("^hold:(.+)$")
    if hold then Pad.SetHold(hold, key)
    elseif id ~= "reset" then Pad.SetBind(id, key) end
  end
end

-- The keys held on the pad now: { [key] = true } (C_GamePad's state; ButtonIndexToBinding names each button's key).
function Pad.KeysDown()
  local C = rawget(_G, "C_GamePad")
  local out = {}
  if type(C) ~= "table" or not C.GetDeviceMappedState then return out end
  local ok, st = pcall(C.GetDeviceMappedState, Pad.Device())
  if not ok or type(st) ~= "table" or type(st.buttons) ~= "table" then return out end
  for i, on in ipairs(st.buttons) do
    if on and C.ButtonIndexToBinding then
      local okK, k = pcall(C.ButtonIndexToBinding, i - 1)
      if okK and type(k) == "string" then out[k] = true end
    end
  end
  return out
end
-- Change: the next button pressed on the pad becomes `id`'s, B too (tapped); Escape or B held cancels;
-- CAPTURE_SECONDS without one, too. (asked 2026-11-16: "can't bind B because it cancels the input")
-- `done(result, key, why)`: result true, "wait", false (refused), or nil (canceled / timed out).
local capture
function Pad.Capturing() return capture and capture.id or nil end
local function HidePrompt(c)
  local f = c and c.prompt
  if f and f:IsShown() then
    f.answered = true -- (not its No: done here)
    f:Hide()
  end
end
function Pad.CancelCapture()
  local c = capture
  capture = nil
  if Pad.captureFrame then Pad.captureFrame:Hide() end
  HidePrompt(c)
  if c and c.done then c.done(nil, nil, L["Canceled"]) end
end
-- `prompt`: a window says to press a button (the offer, from the map); Options' row says it itself. The game's own
-- binding (Show/Hide AzerothGPS): its pairs are the game's modifiers (Pad.GameMods), and a button the game has a
-- binding on is asked about (Yes takes it, No waits for another press).
function Pad.BeginCapture(id, done, prompt)
  if capture then Pad.CancelCapture() end
  if InCombat() then
    if done then done("wait", nil, L["Changes after the fight."]) end
    return false
  end
  local a = Pad.Action(id)
  capture = { id = id, done = done, at = GetTime and GetTime() or 0, was = Pad.KeysDown(), game = a and a.game,
    wantPrompt = prompt }
  if prompt and G() and G().Ask then
    local c = capture
    c.prompt = G().Ask("AzerothGPSPadCapture",
      L["Press the controller button for Show/Hide GPS. Hold B or press Escape to cancel."] .. "\n\n" .. Pad.CaptureHint(),
      CANCEL or L["Cancel"], nil, function() if capture == c then Pad.CancelCapture() end end,
      function() if capture == c then Pad.CancelCapture() end end, { single = true })
    Pad.captureHint = nil
  else
    Pad.captureHint = capture.game and Pad.CaptureHint() or nil
  end
  local f = Pad.captureFrame
  if not f then
    f = CreateFrame("Frame", nil, UIParent)
    if f.EnableKeyboard then f:EnableKeyboard(true) end
    f:SetScript("OnKeyDown", function(self, k)
      if k == "ESCAPE" then
        if self.SetPropagateKeyboardInput then pcall(self.SetPropagateKeyboardInput, self, false) end
        Pad.CancelCapture()
      elseif self.SetPropagateKeyboardInput then
        pcall(self.SetPropagateKeyboardInput, self, true)
      end
    end)
    f:SetScript("OnUpdate", function() Pad.CaptureTick() end)
    Pad.captureFrame = f
  end
  f:Show()
  return true
end
function Pad.CaptureTick()
  local c = capture
  if not c then return end
  if GetTime and GetTime() - c.at > Pad.CAPTURE_SECONDS then return Pad.CancelCapture() end
  local now = Pad.KeysDown()
  for k in pairs(c.was) do
    if not now[k] and k ~= c.mod then c.was[k] = nil end -- (let go: a press of it again counts)
  end
  -- (a trigger or bumper held: a pair with the next button pressed, or itself alone when let go first. The game's own
  -- binding: only a button the game's Gamepad settings make a Shift, Ctrl or Alt, and the pair a game binding)
  local gameKey = c.game and not Pad.IsHold(c.id) -- (held: ours, any pair, no game binding asked about)
  local mods = gameKey and Pad.GameMods() or Pad.MODIFIERS
  local function finish(bind)
    capture = nil
    if Pad.captureFrame then Pad.captureFrame:Hide() end
    HidePrompt(c)
    local act = gameKey and Pad.GameBinding(bind)
    if act and act ~= "AZEROTHGPS_TOGGLE" then -- (the game's on it: asked, never taken unasked)
      local g = G()
      local q = string.format(L["%s is %s: use it for Show/Hide GPS instead?"], Pad.BindLabel(bind),
        Pad.BindingName(act))
      if g and g.Confirm and g.Confirm(q, function()
        local r, why = Pad.SetBind(c.id, bind)
        if c.done then c.done(r, bind, why) end
      end, function(clicked)
        if clicked then Pad.BeginCapture(c.id, c.done, c.wantPrompt) -- (No: another button)
        elseif c.done then c.done(nil, nil, L["Canceled"]) end
      end) then return end
    end
    local r, why = Pad.SetBind(c.id, bind)
    if c.done then c.done(r, bind, why) end
  end
  if c.mod and not now[c.mod] then return finish(c.mod) end
  local B = Pad.CANCEL_KEY
  if c.cancelAt then -- (B down: held, a cancel; let go first, B itself)
    if not now[B] then return finish(B) end
    if GetTime and GetTime() - c.cancelAt >= Pad.CANCEL_HOLD then return Pad.CancelCapture() end
    return
  end
  for k in pairs(now) do
    if not c.was[k] then
      if mods[k] and not c.mod then
        c.mod = k
        c.was[k] = true
      elseif k == B and not c.mod then
        c.cancelAt = GetTime and GetTime() or 0
        c.was[k] = true
        return
      elseif gameKey then
        return finish(c.mod and (mods[c.mod] .. "-" .. k) or k)
      else
        return finish(c.mod and (c.mod .. "+" .. k) or k)
      end
    end
  end
end

-- Show/Hide held: its button (or pair) down HOLD_SECONDS toggles the map, once a press; never while a Change waits.
function Pad.ToggleHoldTick(dt)
  local key = Pad.IsHold("toggle") and Pad.Key("toggle")
  if not key or Pad.Capturing() or not Pad.Device() then Pad.toggleHeld = nil return end
  local m, k = Pad.Split(key)
  local now = Pad.KeysDown()
  if not (now[k] and (not m or now[m])) then Pad.toggleHeld = nil return end
  local t = GetTime and GetTime() or 0
  if not Pad.toggleHeld then Pad.toggleHeld = { at = t } return end
  if not Pad.toggleHeld.done and t - Pad.toggleHeld.at >= Pad.HOLD_SECONDS then
    Pad.toggleHeld.done = true
    local f = rawget(_G, "AzerothGPS_ToggleMap")
    if f then f() end
  end
end

-- The listener: combat, logout, a pad coming and going, and the check twice a second (a watchdog too: the map closed
-- however it was, the bindings go).
do
  local o = Owner()
  local function Reg(e) pcall(o.RegisterEvent, o, e) end
  for _, e in ipairs({ "PLAYER_REGEN_DISABLED", "PLAYER_REGEN_ENABLED", "PLAYER_LOGOUT", "GAME_PAD_ACTIVE_CHANGED",
    "GAME_PAD_CONNECTED", "GAME_PAD_DISCONNECTED", "GLOBAL_MOUSE_DOWN" }) do
    Reg(e)
  end
  o:SetScript("OnEvent", function(_, e, a)
    if e == "GLOBAL_MOUSE_DOWN" then -- (the mouse in use: the controller's marks go)
      if Pad.used then Pad.SawInput(false) end
      return
    end
    if e == "GAME_PAD_ACTIVE_CHANGED" then Pad.SawInput(a == true) end
    if e == "GAME_PAD_DISCONNECTED" then Pad.SawInput(false) end
    if e == "PLAYER_REGEN_DISABLED" or e == "PLAYER_LOGOUT" then
      Pad.Clear() -- (before the lockdown: allowed, and a pad mid-fight is the game's)
      if capture then Pad.CancelCapture() end
    else
      if e == "PLAYER_REGEN_ENABLED" then Pad.ApplyPending() end
      Pad.Apply()
    end
  end)
  local driver = CreateFrame("Frame", nil, UIParent)
  local since = 0
  driver:SetScript("OnUpdate", function(_, dt)
    if Pad.IsHold("toggle") then
      local ok, err = pcall(Pad.ToggleHoldTick, dt)
      if not ok and ns.GPS and ns.GPS.LogError then ns.GPS.LogError("controller", err) end
    end
    since = since + (dt or 0)
    if since >= Pad.CHECK_SECONDS then
      since = 0
      if not Pad.used then pcall(Pad.DetectPoll) end -- (a controller's press the game kept: Pad.DetectPoll)
      local ok, err = pcall(Pad.Apply)
      if not ok and ns.GPS and ns.GPS.LogError then ns.GPS.LogError("controller", err) end
      if ns.GPS and ns.GPS.SyncRouteHere then pcall(ns.GPS.SyncRouteHere) end -- (the controller UI on: Route Here hidden)
    end
    if Pad.bound then
      local ok, err = pcall(Pad.Tick, dt)
      if not ok and ns.GPS and ns.GPS.LogError then ns.GPS.LogError("controller", err) end
    end
    if Pad.bound or #Pad.hints > 0 or (ns.Choices and ns.Choices.padBound) or (ns.NewMap and ns.NewMap.padBound) then -- (the buttons' hints: placed and faded,
      -- hidden once not wanted; a companion's choice menu's too)
      local ok, err = pcall(Pad.HintTick, dt)
      if not ok and ns.GPS and ns.GPS.LogError then ns.GPS.LogError("controller", err) end
    end
  end)
  Pad.driver = driver
end
