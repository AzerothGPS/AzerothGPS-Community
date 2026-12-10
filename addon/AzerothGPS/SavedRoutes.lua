-- Saved Routes (item 8, 1.4.10, approved by Kooki3z): the current route saved under a name and brought back later from
-- a list in game (Copy Route as /way and pasting it back, Import.lua, was the only way before). An entry in the map
-- menu's Map Layers > Route flyout (item 257) and /agps routes open the window: a name box with Save Route, the saved
-- routes listed (name, stops), and Load, Rename and Delete for the one picked (Delete asks first).
-- Account-wide, kept for good (`ns.db.savedRoutes`: nothing is ever
-- pruned; only the player's Delete takes one out). Each is data only: { name, made (time()), stops = { { x, y, cont,
-- z, name, npcId, npcName }, ... }, order (the route went in its listed order), loop (a farming loop) }, every field
-- checked as it's read (R.Entry), never run. A stop's guide keys, corpse runs and the like aren't saved: a saved route
-- is plain places. Loaded, it replaces the route as an import does (in the listed order with "Route in the listed
-- order", or when it was saved that way; else the fastest order as set), a loop as a farming loop again.
-- With a controller (the map open, Pad.lua's bindings): the D-pad picks a route, A loads it (nothing saved yet: A
-- saves), Y saves the route under its suggested name, X deletes the one picked (asked first), B closes. Typing a name
-- or renaming takes a keyboard.
local _, ns = ...
local L = ns.L or setmetatable({}, { __index = function(_, k) return k end }) -- (the game's language: Locales.lua)
local Format = ns.Format or string.format

local R = {}
ns.SavedRoutes = R

R.NAME_MAX = 60 -- letters in a name
R.ROWS = 8 -- rows shown at once (the mouse wheel scrolls the rest)
R.ROW_H = 20

local function Trim(s) return ((s or ""):gsub("[\r\n|]", " "):gsub("^%s+", ""):gsub("%s+$", "")) end
local function Num(v) return type(v) == "number" and v == v and v > -1e9 and v < 1e9 end

-- A name as kept: one line, no markup, at most NAME_MAX letters ("" when there's nothing).
function R.CleanName(s)
  if type(s) ~= "string" then return "" end
  s = Trim(s)
  if #s > R.NAME_MAX then s = s:sub(1, R.NAME_MAX):gsub("[\128-\191]+$", ""):gsub("[\192-\255]$", "") end
  return s
end

-- A stop as saved: its place and name, and its NPC's (the Target button's); nil when it has no place.
function R.CleanStop(d)
  if type(d) ~= "table" or not (Num(d.x) and Num(d.y) and Num(d.cont)) then return nil end
  local s = { x = d.x, y = d.y, cont = d.cont }
  if Num(d.z) then s.z = d.z end
  if type(d.name) == "string" and d.name ~= "" then s.name = d.name:sub(1, 200) end
  if Num(d.npcId) then s.npcId = d.npcId end
  if type(d.npcName) == "string" then s.npcName = d.npcName:sub(1, 200) end
  return s
end

-- A saved entry as read (nil when it isn't one: a hand-edited or broken saved file is passed over, never fixed or
-- dropped): { name, made, stops, order, loop } with only the good stops.
function R.Entry(e)
  if type(e) ~= "table" then return nil end
  local name = R.CleanName(e.name)
  if name == "" or type(e.stops) ~= "table" then return nil end
  local stops = {}
  for _, d in ipairs(e.stops) do
    local s = R.CleanStop(d)
    if s then stops[#stops + 1] = s end
  end
  if #stops == 0 then return nil end
  return { name = name, made = Num(e.made) and e.made or 0, stops = stops, order = e.order == true,
    loop = e.loop == true and #stops > 1 }
end

local function DB()
  local db = ns.db
  if not db then return nil end
  if type(db.savedRoutes) ~= "table" then db.savedRoutes = {} end
  return db.savedRoutes
end

-- The saved routes as listed: { { i = its place in the saved table, e = R.Entry }, ... }, by name.
function R.List()
  local out = {}
  for i, raw in ipairs(DB() or {}) do
    local e = R.Entry(raw)
    if e then out[#out + 1] = { i = i, e = e } end
  end
  table.sort(out, function(a, b)
    local x, y = a.e.name:lower(), b.e.name:lower()
    if x ~= y then return x < y end
    return a.i < b.i
  end)
  return out
end

-- The saved table's index of the route named `name` (case ignored), or nil.
function R.Find(name)
  name = R.CleanName(name):lower()
  if name == "" then return nil end
  for i, raw in ipairs(DB() or {}) do
    local e = R.Entry(raw)
    if e and e.name:lower() == name then return i end
  end
  return nil
end

-- The route's saveable stops (a corpse run's left out).
function R.CurrentStops()
  local out = {}
  for _, d in ipairs(ns.Nav and ns.Nav.stops or {}) do
    local s = not d.corpse and R.CleanStop(d)
    if s then out[#out + 1] = s end
  end
  return out
end

-- The zone's name at a stop (the game's own, in its language; else Data/Maps.lua's), or "".
local function ZoneName(d)
  local Ro = ns.Router
  local id = Ro and Ro.ZoneAt and d.cont and Ro.ZoneAt(d.cont, d.x, d.y)
  if not id or id == 0 then return "" end
  local ok, info = pcall(function() return C_Map and C_Map.GetMapInfo and C_Map.GetMapInfo(id) end)
  local name = ok and type(info) == "table" and info.name or (ns.Maps and ns.Maps[id] and ns.Maps[id].name)
  return R.CleanName(name)
end

-- A route stop's place name for the name offered: its own; a leveling guide's stop is named by its step's text
-- ("Enter the SFK Instance portal. Zone in": item 266, Kooki3z 2026-12-09), so its NPC's name, else its zone's,
-- else "".
function R.PlaceName(d)
  if type(d) ~= "table" then return "" end
  local N = ns.Nav
  if not (N and N.IsGuideStop and N.IsGuideStop(d)) then return R.CleanName(d.name) end
  local npc = R.CleanName(d.npcName)
  if npc ~= "" then return npc end
  return ZoneName(d)
end

-- The name offered in the name box: the route's last stop's place ("Razor Hill"; R.PlaceName), " (2)" and on when it's
-- taken; "" when it has none.
function R.SuggestedName()
  local last
  for _, d in ipairs(ns.Nav and ns.Nav.stops or {}) do
    if not d.corpse and R.CleanStop(d) then last = d end
  end
  local base = R.PlaceName(last)
  if base == "" then return "" end
  return R.Unique(base)
end

-- The name a route's saved under with none typed: the one offered, else "Route" (" (2)" and on when it's taken).
function R.DefaultName()
  local name = R.SuggestedName()
  if name ~= "" then return name end
  return R.Unique(L["Route"])
end

-- `base`, or `base` " (2)" and on when it's taken.
function R.Unique(base)
  local name, n = base, 1
  while R.Find(name) do
    n = n + 1
    name = R.CleanName(base:sub(1, R.NAME_MAX - 5)) .. " (" .. n .. ")"
  end
  return name
end

-- Save the current route as `name` (nil or "": the suggested one). `replace`: one of that name already is overwritten.
-- Returns the name saved, or nil and why: "empty" (no route), "exists" (that name taken, not `replace`).
function R.Save(name, replace)
  local stops = R.CurrentStops()
  if #stops == 0 then return nil, "empty" end
  name = R.CleanName(name)
  if name == "" then name = R.DefaultName() end
  local list = DB()
  if not list then return nil, "empty" end
  local N = ns.Nav
  local entry = { name = name, made = time and time() or 0, stops = stops,
    order = (N.keepOrder and true) or nil, loop = (N.loop and #stops > 1) or nil }
  local at = R.Find(name)
  if at and not replace then return nil, "exists" end
  if at then list[at] = entry else list[#list + 1] = entry end
  if ns.MarkUnsaved then ns.MarkUnsaved("savedRoute:" .. name:lower(), "add") end
  return name
end

-- Bring saved route `i` (the saved table's index) back as the route, replacing it. Returns the number of stops, or
-- nil and why: "missing", "held" (the route is held: Nav's lock).
function R.Load(i)
  local e = R.Entry((DB() or {})[i])
  if not e then return nil, "missing" end
  local N = ns.Nav
  local stops = {}
  for k, s in ipairs(e.stops) do
    local d = {}
    for key, v in pairs(s) do d[key] = v end
    stops[k] = d
  end
  local ok
  if e.loop and N.SetLoop then
    local px, py
    if ns.Geo then px, py = ns.Geo.PlayerWorld() end -- (both values: never through and/or)
    ok = N.SetLoop(stops, px, py) ~= false
  else
    local I = ns.Import
    local keep = e.order or (I and I.KeepsOrder and I.KeepsOrder(false)) or false
    while #stops > N.MAX_STOPS do table.remove(stops) end
    for k, d in ipairs(stops) do d.icon = N.MarkerFor(k) end
    local st = ns.settings and ns.settings.gps
    ok = N.SetStops(stops, st and st.fastestOrder and not keep, nil, keep) ~= false
  end
  if not ok then return nil, "held" end
  local G = ns.GPS
  if G then
    if G.Follow then G.Follow() end
    if G.Redraw then G.Redraw() end
  end
  return #N.stops
end

-- Rename saved route `i`. Returns the new name, or nil and why: "missing", "empty", "exists".
function R.Rename(i, name)
  local list = DB() or {}
  local raw = list[i]
  if not R.Entry(raw) then return nil, "missing" end
  name = R.CleanName(name)
  if name == "" then return nil, "empty" end
  local at = R.Find(name)
  if at and at ~= i then return nil, "exists" end
  raw.name = name
  if ns.MarkUnsaved then ns.MarkUnsaved("savedRoute:" .. name:lower(), "add") end
  return name
end

-- Delete saved route `i` (the player's own choice, asked first in the window).
function R.Delete(i)
  local list = DB() or {}
  if type(list[i]) ~= "table" then return false end
  local name = type(list[i].name) == "string" and list[i].name:lower() or tostring(i)
  table.remove(list, i)
  if ns.MarkUnsaved then ns.MarkUnsaved("savedRoute:" .. name, "remove") end
  return true
end

---------------------------------------------------------------------------
-- The window
---------------------------------------------------------------------------

local win

local function Tip(frame, title, text)
  frame:SetScript("OnEnter", function(self)
    GameTooltip:SetOwner(self, "ANCHOR_TOP")
    GameTooltip:SetText(title, 1, 1, 1)
    GameTooltip:AddLine(text, nil, nil, nil, true)
    GameTooltip:Show()
  end)
  frame:SetScript("OnLeave", GameTooltip_Hide)
end

local function Button(f, text, w)
  local b = CreateFrame("Button", nil, f, "UIPanelButtonTemplate")
  b:SetSize(w, 22)
  b:SetText(text)
  if ns.Import and ns.Import.FitButton then ns.Import.FitButton(b, w) end
  return b
end

local function Say(text)
  if win then win.status:SetText(text or "") end
end

-- The picked route's saved index (nil with none).
function R.Selected()
  if not win or not win.sel then return nil end
  for _, it in ipairs(R.List()) do
    if it.i == win.sel then return it.i, it.e end
  end
  return nil
end

function R.Refresh()
  local f = win
  if not f then return end
  local list = R.List()
  f.items = list
  local found = false
  for _, it in ipairs(list) do if it.i == f.sel then found = true end end
  if not found then f.sel = list[1] and list[1].i or nil end
  local maxOff = math.max(0, #list - R.ROWS)
  f.offset = math.max(0, math.min(f.offset or 0, maxOff))
  -- (the picked one in view)
  for k, it in ipairs(list) do
    if it.i == f.sel then
      if k <= f.offset then f.offset = k - 1 elseif k > f.offset + R.ROWS then f.offset = k - R.ROWS end
    end
  end
  for r = 1, R.ROWS do
    local row, it = f.rows[r], list[f.offset + r]
    if it then
      row.index = it.i
      local n = #it.e.stops
      row.text:SetText(it.e.name)
      row.count:SetText(it.e.loop and Format(L["%d stops, loop"], n) or n == 1 and L["1 stop"] or Format(L["%d stops"], n))
      row.lit:SetShown(it.i == f.sel)
      row:Show()
    else
      row.index = nil
      row:Hide()
    end
  end
  f.empty:SetShown(#list == 0)
  local has = f.sel ~= nil
  f.load:SetEnabled(has)
  f.rename:SetEnabled(has)
  f.delete:SetEnabled(has)
  f.save:SetText(f.renaming and L["Save Name"] or L["Save Route"])
  if ns.Pad and ns.Pad.used and ns.Pad.bound then
    local P = ns.Pad
    f.padHint:SetText(Format(L["Controller: D-pad picks, %s loads, %s saves, %s deletes, %s closes."],
      P.ActionIcon("select"), P.ActionIcon("menu"), P.ActionIcon("remove"), P.ActionIcon("back")))
    f.padHint:Show()
  else
    f.padHint:Hide()
  end
end

function R.Pick(i)
  if not win then return end
  win.sel = i
  win.renaming = nil
  R.Refresh()
end

-- Step the pick `step` rows (the D-pad), round at the ends.
function R.Step(step)
  if not win then return false end
  local list = win.items or R.List()
  if #list == 0 then return false end
  local at = 0
  for k, it in ipairs(list) do if it.i == win.sel then at = k end end
  at = ((at - 1 + step) % #list) + 1
  if at < 1 then at = 1 end
  R.Pick(list[at].i)
  return true
end

-- Save Route (or, renaming, Save Name) clicked, or Enter in the box.
function R.OnSave(replace)
  local f = win
  if not f then return end
  local text = f.box:GetText()
  if f.renaming then
    local i = f.renaming
    local name, why = R.Rename(i, text)
    if name then
      f.renaming = nil
      f.box:SetText("")
      f.box:ClearFocus()
      Say(Format(L["Renamed to %s."], name))
    else
      Say(why == "exists" and Format(L["|cffff6060A saved route is already named %s.|r"], R.CleanName(text))
        or L["|cffff6060Type a name first.|r"])
    end
    R.Refresh()
    return
  end
  local name, why = R.Save(text, replace)
  if why == "exists" then
    local Ask = ns.GPS and ns.GPS.Ask or ns.Ask
    local had = R.Entry((DB() or {})[R.Find(text)])
    Ask("AzerothGPSSavedRouteReplace", Format(L["A saved route is already named %s. Replace it with your current route?"],
      had and had.name or R.CleanName(text)), L["Replace"], L["Cancel"], function() R.OnSave(true) end, nil)
    return
  end
  if not name then
    Say(L["|cffff6060No route to save.|r Set one first (double-click the map)."])
    return
  end
  f.box:SetText("")
  f.box:ClearFocus()
  f.sel = R.Find(name)
  Say(Format(L["Saved as %s."], name))
  R.Refresh()
end

function R.OnLoad()
  local i, e = R.Selected()
  if not i then return end
  local n, why = R.Load(i)
  if n then
    ns.Print(Format(L["Saved route %s loaded (%d stops)."], e.name, n))
    if win then win:Hide() end
  else
    Say(why == "held" and L["|cffff6060Your route is held right now|r, so it can't be replaced."]
      or L["|cffff6060That saved route can't be read.|r"])
  end
end

function R.OnRename()
  local i, e = R.Selected()
  if not (i and win) then return end
  win.renaming = i
  win.box:SetText(e.name)
  win.box:SetFocus()
  win.box:HighlightText()
  Say(L["Type the new name, then Save Name (or Enter)."])
  R.Refresh()
end

function R.OnDelete()
  local i, e = R.Selected()
  if not i then return end
  local Ask = ns.GPS and ns.GPS.Ask or ns.Ask
  return Ask("AzerothGPSSavedRouteDelete", Format(L["Delete the saved route %s? This can't be undone."], e.name),
    L["Delete"], L["Cancel"], function()
      local now = R.Entry((DB() or {})[i])
      if now and now.name == e.name and R.Delete(i) then Say(Format(L["Deleted %s."], e.name)) end
      R.Refresh()
    end, nil)
end

local function Build()
  local f = ns.Window("AzerothGPSSavedRoutes", 380, 120 + R.ROWS * R.ROW_H + 60, L["Saved Routes"])
  local TOP = -f.top
  local box = CreateFrame("EditBox", nil, f, "InputBoxTemplate")
  box:SetPoint("TOPLEFT", 20, -TOP - 8)
  box:SetSize(220, 22)
  box:SetAutoFocus(false)
  box:SetMaxLetters(R.NAME_MAX)
  box:SetScript("OnEscapePressed", function(self)
    if f.renaming then
      f.renaming = nil
      self:SetText("")
      R.Refresh()
    end
    self:ClearFocus()
  end)
  box:SetScript("OnEnterPressed", function() R.OnSave() end)
  f.box = box
  local save = Button(f, L["Save Route"], 110)
  save:SetPoint("LEFT", box, "RIGHT", 8, 0)
  save:SetScript("OnClick", function() R.OnSave() end)
  Tip(save, L["Save Route"], L["Saves your current route's stops under the name in the box (empty: the name shown faded). Load it again any time from this list."])
  f.save = save
  local ph = box:CreateFontString(nil, "ARTWORK", "GameFontDisableSmall") -- (the suggested name, faded)
  ph:SetPoint("LEFT", 2, 0)
  f.placeholder = ph
  box:HookScript("OnTextChanged", function(self) ph:SetShown((self:GetText() or "") == "") end)

  local listTop = -TOP - 40
  local bg = f:CreateTexture(nil, "BACKGROUND", nil, 1)
  bg:SetPoint("TOPLEFT", 12, listTop + 2)
  bg:SetPoint("TOPRIGHT", -12, listTop + 2)
  bg:SetHeight(R.ROWS * R.ROW_H + 4)
  bg:SetColorTexture(0, 0, 0, 0.5)
  f.rows = {}
  for r = 1, R.ROWS do
    local row = CreateFrame("Button", nil, f)
    row:SetPoint("TOPLEFT", 14, listTop - (r - 1) * R.ROW_H)
    row:SetPoint("TOPRIGHT", -14, listTop - (r - 1) * R.ROW_H)
    row:SetHeight(R.ROW_H)
    row:RegisterForClicks("LeftButtonUp")
    local lit = row:CreateTexture(nil, "BACKGROUND", nil, 2)
    lit:SetAllPoints()
    lit:SetColorTexture(1, 0.82, 0.1, 0.25)
    lit:Hide()
    row.lit = lit
    local hl = row:CreateTexture(nil, "HIGHLIGHT")
    hl:SetAllPoints()
    hl:SetColorTexture(1, 1, 1, 0.1)
    local count = row:CreateFontString(nil, "ARTWORK", "GameFontDisableSmall")
    count:SetPoint("RIGHT", -4, 0)
    row.count = count
    local text = row:CreateFontString(nil, "ARTWORK", "GameFontHighlight")
    text:SetPoint("LEFT", 4, 0)
    text:SetPoint("RIGHT", count, "LEFT", -6, 0)
    text:SetJustifyH("LEFT")
    text:SetWordWrap(false)
    row.text = text
    row:SetScript("OnClick", function(self) if self.index then R.Pick(self.index) end end)
    row:SetScript("OnDoubleClick", function(self)
      if self.index then
        R.Pick(self.index)
        R.OnLoad()
      end
    end)
    f.rows[r] = row
  end
  f:EnableMouseWheel(true)
  f:SetScript("OnMouseWheel", function(_, delta)
    f.offset = (f.offset or 0) - delta
    local list = R.List()
    f.offset = math.max(0, math.min(f.offset, math.max(0, #list - R.ROWS)))
    -- (the pick stays where it was: only the view scrolls)
    local keep = f.sel
    R.Refresh()
    f.sel = keep
  end)
  local empty = f:CreateFontString(nil, "ARTWORK", "GameFontDisable")
  empty:SetPoint("TOPLEFT", 20, listTop - 8)
  empty:SetPoint("RIGHT", -20, 0)
  empty:SetJustifyH("LEFT")
  empty:SetWordWrap(true)
  empty:SetText(L["No saved routes yet. Set a route, type a name above and click Save Route."])
  f.empty = empty

  local load = Button(f, L["Load"], 80)
  load:SetPoint("TOPLEFT", 12, listTop - R.ROWS * R.ROW_H - 10)
  load:SetScript("OnClick", R.OnLoad)
  Tip(load, L["Load"], L["Makes the saved route picked above your route, in place of the one you have. Double-click a route to load it too."])
  local rename = Button(f, L["Rename"], 80)
  rename:SetPoint("LEFT", load, "RIGHT", 6, 0)
  rename:SetScript("OnClick", R.OnRename)
  local delete = Button(f, L["Delete"], 80)
  delete:SetPoint("LEFT", rename, "RIGHT", 6, 0)
  delete:SetScript("OnClick", R.OnDelete)
  f.load, f.rename, f.delete = load, rename, delete

  local status = f:CreateFontString(nil, "ARTWORK", "GameFontHighlightSmall")
  status:SetPoint("TOPLEFT", load, "BOTTOMLEFT", 0, -8)
  status:SetPoint("RIGHT", -12, 0)
  status:SetJustifyH("LEFT")
  status:SetWordWrap(true)
  f.status = status
  local padHint = f:CreateFontString(nil, "ARTWORK", "GameFontDisableSmall")
  padHint:SetPoint("BOTTOMLEFT", 12, 10)
  padHint:SetPoint("RIGHT", -12, 0)
  padHint:SetJustifyH("LEFT")
  padHint:SetWordWrap(true)
  padHint:Hide()
  f.padHint = padHint
  -- (as wide as its buttons in a long language)
  local need = 12 + load:GetWidth() + 6 + rename:GetWidth() + 6 + delete:GetWidth() + 12
  local need2 = 20 + box:GetWidth() + 8 + save:GetWidth() + 14
  if math.max(need, need2) > f:GetWidth() then f:SetWidth(math.ceil(math.max(need, need2))) end

  f:SetScript("OnShow", function() ns.LiftPopup(f) end)
  -- (made ready as it's opened, R.Toggle)
  function f.Ready()
    f.renaming = nil
    box:SetText("")
    ph:SetText(#R.CurrentStops() > 0 and R.SuggestedName() or "")
    ph:Show()
    save:SetEnabled(true)
    Say(#R.CurrentStops() == 0 and L["Set a route to save it here."] or "")
    R.Refresh()
  end
  f:Hide()
  return f
end

function R.Window() return win end

function R.Toggle(show)
  win = win or Build()
  if show == nil then show = not win:IsShown() end
  if show and not win:IsShown() then
    win.Ready()
    ns.CenterOnMap(win) -- (over the map it was opened from, each time)
  end
  if show then win:Show() else win:Hide() end
  return win
end

-- The controller, the window up over the map (Pad.Run asks first): D-pad up and down pick, A loads (none saved: A
-- saves), Y saves under the suggested name, X deletes the picked one (asked first), B closes. A question up (Delete's,
-- Replace's) is the pad's own as ever (nil: not ours).
function R.PadRun(has)
  if not (win and win:IsShown()) then return nil end
  local P = ns.Pad
  if P and P.Question and P.Question() then return nil end
  if has.panUp then return R.Step(-1) or true end
  if has.panDown then return R.Step(1) or true end
  if has.back then
    win:Hide()
    return true
  end
  if has.menu then
    win.box:SetText("")
    R.OnSave()
    return true
  end
  if has.select or has.yes or has.click then
    if R.Selected() then R.OnLoad() else R.OnSave() end
    return true
  end
  if has.remove then
    R.OnDelete()
    return true
  end
  return true -- (the map's own controls wait while it's up)
end

-- /agps routes | saveroute [name] | loadroute <name>
function R.Command(word, msg)
  local rest = R.CleanName(((msg or ""):gsub("^%s*%S+%s*", "")))
  if word == "saveroute" then
    local name, why = R.Save(rest, false)
    if why == "exists" then
      ns.Print(Format(L["A saved route is already named %s: pick another name, or replace it in the Saved Routes window."], rest))
    elseif not name then
      ns.Print(L["No route to save."])
    else
      ns.Print(Format(L["Saved as %s."], name))
    end
    if win and win:IsShown() then R.Refresh() end
    return
  end
  if word == "loadroute" then
    local i = R.Find(rest)
    if not i then
      ns.Print(Format(L["No saved route is named %s (/agps routes lists them)."], rest))
      return
    end
    local n = R.Load(i)
    if n then ns.Print(Format(L["Saved route %s loaded (%d stops)."], R.Entry(DB()[i]).name, n))
    else ns.Print(L["Your route is held right now, so it can't be replaced."]) end
    return
  end
  R.Toggle(true)
end
