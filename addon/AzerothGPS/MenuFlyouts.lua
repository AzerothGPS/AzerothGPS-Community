-- The map menu's right-click settings (the map menu redesign, Option A, Kooki3z 2026-12-06: "Every map-menu button gets
-- a RIGHT-CLICK flyout"). Right-click any button of the map menu: a small dark panel in a gold frame opens beside it
-- with that button's most-used settings as live check boxes, sliders and choices, and a last line, "All settings for
-- this...", that opens Options at the page and section they're on (O.ShowSettingsAt). A left-click does what it did.
-- The Quest Route button keeps its own right-click (QuestWays.lua's icons, their "Quest Route options...").
--
-- Each control here is a second control for a setting the Options window has (O.SettingSpec: the window's own control
-- for that key, its own reading and setting, then Options' Apply), never a copy of how it's set; Quick Find's list is
-- the searches' own places (Searches.lua: "quickFind" listed, "hidden" not). No setting's key is new or renamed.
--
-- The map menu button's own right-click opens Map View's (the map's style and following, which had no button; Kooki3z
-- 2026-12-06, in place of a Map View button), and a new button goes with it: All Options (the Options window; last in
-- the row going right). And the first time the map menu opens,
-- a hint says "Right-click any button for its settings." once for the account (ns.db.menuFlyoutHinted).
--
-- A flyout shuts with the map menu (G.CloseMapMenus, its 20 seconds, a click on the map), the button it's out of going
-- (the map closed, the menu shut), a click anywhere else, starting to move, 20 seconds untouched, Escape (only it: not
-- the map nor the game's menu, as Quest Route's icons), and combat (never opened in combat). With a controller, X on
-- the button in the map menu's focus opens it (the button's `agpsRightClick`, Pad.MenuRun); then up and down pick a
-- line, A toggles or takes it, left and right move a slider or a choice, B (or X) shuts it.
local _, ns = ...
local L = ns.L
local G = ns.GPS
local Format = ns.Format or string.format

local function Opt() return ns.Options end
local function Combat() return (InCombatLockdown and InCombatLockdown()) and true or false end

-- The flyouts: `title`; `keys`, the settings shown (each its Options control's, O.SettingSpec); `list`, rows made as
-- it opens instead (Quick Find's places); `page` and `section`, where "All settings for this..." opens Options.
G.MENU_FLYOUTS = {
  search = { title = L["Search Places"], keys = { "searchEnemies", "useQuestieData", "searchCommonNpcs" },
    page = "General", section = L["Search"] },
  quickFind = { title = L["Quick Find"], list = "quickFind", page = "Quick buttons", section = L["Search buttons"] },
  -- (Map Layers' own: what every icon on the map shares; each layer group and each layer has its own below. Kooki3z
  -- 2026-12-06: "some of these mini menus are the same when really they could be more specific to the setting right
  -- clicked")
  mapLayers = { title = L["Map Layers"], keys = { "iconSize", "roundIcons", "iconStack" }, page = "Layers",
    section = L["Icon size and shape"] },
  -- (Route color's two under it as in Options > Map, 1.4.9: For all stops, gray under Match raid icon; First stop's
  -- raid icon)
  layersRoute = { title = L["Route"], keys = { "layerRoute", "layerStops", "routeColor", "routeColorAllStops",
    "firstStopMarker", "heightProfile", "floorPicker", "showAvoided" }, page = "Map", section = L["Map style"] },
  layersTravel = { title = L["Travel"], keys = { "poiTaxi", "layerDocks", "layerInstances", "layerCaves", "useFlights" },
    page = "Layers", section = L["What the map shows"] },
  layersPlaces = { title = L["Places"], keys = { "poiLabels", "poiPoi", "layerCityIcons", "layerCity", "layerMailboxes",
    "showCustomPins", "showParty" }, page = "Layers", section = L["What the map shows"] },
  -- (each layer's button its own, only that layer's settings: Kooki3z 2026-12-06, "clicked the top one for party
  -- members, got options for pins, we can continue to filter more per button, only show relevant settings for that
  -- option". Its group's button keeps them all)
  layer_route = { title = L["Route line"], keys = { "layerRoute", "routeColor", "routeColorAllStops", "firstStopMarker",
    "routeSlopeShade" }, page = "Map", section = L["Map style"] },
  layer_stops = { title = L["Stops and destination"], keys = { "layerStops" },
    page = "Layers", section = L["What the map shows"] },
  layer_heightProfile = { title = L["Height profile"], keys = { "heightProfile" }, page = "Map",
    section = L["Map style"] },
  layer_floorPicker = { title = L["Floor picker where floors stack"], keys = { "floorPicker" }, page = "Map",
    section = L["Map style"] },
  layer_avoided = { title = L["Enemy areas"], keys = { "showAvoided", "avoidHostile" }, page = "Routing",
    section = L["Ways to travel"] },
  layer_taxi = { title = L["Flight masters"], keys = { "poiTaxi", "taxiIconSize", "iconYdTaxi", "useFlights",
    "flyAllowance", "flightMapRing" }, page = "Layers", section = L["What the map shows"] },
  layer_docks = { title = L["Boats, zeppelins and the tram"], keys = { "layerDocks" },
    page = "Layers", section = L["What the map shows"] },
  layer_instances = { title = L["Dungeons and raids"], keys = { "layerInstances", "iconYdInstances" },
    page = "Layers", section = L["What the map shows"] },
  -- (Routes through dungeons: no Options control of its own; its line the layer's own button's setting, G.SetLayer)
  layer_dungeonPaths = { title = L["Routes through dungeons"], layers = { "dungeonPaths" }, keys = {}, page = "Layers",
    section = L["What the map shows"] },
  layer_caves = { title = L["Cave entrances"], keys = { "layerCaves", "iconYdCaves" },
    page = "Layers", section = L["What the map shows"] },
  layer_labels = { title = L["Place names"], keys = { "poiLabels" },
    page = "Layers", section = L["What the map shows"] },
  layer_poi = { title = L["Points of interest"], keys = { "poiPoi", "iconYdPoi" },
    page = "Layers", section = L["What the map shows"] },
  layer_cityIcons = { title = L["City icons"], keys = { "layerCityIcons", "cityIconSize" },
    page = "Layers", section = L["What the map shows"] },
  layer_city = { title = L["City locations"], keys = { "layerCity", "iconYdCity" },
    page = "Layers", section = L["What the map shows"] },
  layer_npcs = { title = L["NPCs in buildings"], keys = { "layerNpcs" },
    page = "Layers", section = L["What the map shows"] },
  layer_mailboxes = { title = L["Mailboxes"], keys = { "layerMailboxes", "iconYdMailboxes" },
    page = "Layers", section = L["What the map shows"] },
  layer_pins = { title = L["Pins"], keys = { "showCustomPins", "iconYdPins" },
    page = "Layers", section = L["What the map shows"] },
  layer_otherPins = { title = L["Other addons' icons"], keys = { "otherAddonPins" },
    page = "Layers", section = L["What the map shows"] },
  layer_party = { title = L["Party members"], keys = { "showParty" },
    page = "Layers", section = L["What the map shows"] },
  layer_quests = { title = L["Quests"], keys = { "layerQuests", "iconYdQuests" },
    page = "Layers", section = L["What the map shows"] },
  layer_questAreas = { title = L["Quest areas on the map"], keys = { "layerQuestAreas", "layerQuestAreasMinimap",
    "questAreaShiftClick", "questAreaFillOpacity" }, page = "Layers", section = L["What the map shows"] },
  -- (1.4.15: Quest turn-ins (?), Layers' Lay.TurnInsSet)
  layer_questTurnins = { title = L["Quest turn-ins (?)"], keys = { "layerQuestTurnins" },
    page = "Layers", section = L["What the map shows"] },
  layersQuestsGather = { title = L["Quests and gathering"], keys = { "layerQuests", "layerQuestAreas", "layerQuestTurnins", "layerHerbs",
    "layerOre", "herbIconOpacity", "oreIconOpacity" }, page = "Layers", section = L["What the map shows"] },
  gather = { title = L["Herbs, Ore and Farming"], keys = { "layerHerbs", "herbIconOpacity", "layerOre", "oreIconOpacity",
    "farmNodeCooldown", "farmRespawnMin", "farmLoopNodesOnly" }, -- (1.4.9: Skip nodes reached recently, Nav's
    -- N.FarmSkipCooling; 1.4.10, item 246: how long, and only the loop's nodes while farming)
    page = "Layers", section = L["What the map shows"] },
  -- (Herbs' and Ore's own buttons, each only its own: Kooki3z 2026-12-06, "right clicking for herb should just be
  -- settings for herbs, same for ores"; the group keeps both)
  herbs = { title = L["Herbs"], keys = { "layerHerbs", "herbIconOpacity", "iconYdHerbs", "farmNodeCooldown", "farmRespawnMin",
    "farmLoopNodesOnly" },
    page = "Layers", section = L["What the map shows"] },
  ore = { title = L["Ore"], keys = { "layerOre", "oreIconOpacity", "iconYdOre", "farmNodeCooldown", "farmRespawnMin",
    "farmLoopNodesOnly" }, page = "Layers",
    section = L["What the map shows"] },
  mapView = { title = L["Map View"], keys = { "style", "rotate", "approachZoom", "seamExploredOnly", "useWorldMap" },
    page = "Map", section = L["Map style"] },
  hearth = { title = L["Ways to travel"], keys = { "useHearthstone", "useFlights", "useTeleports", "teleportsPermanentOnly",
    "usePartyPortals", "useBoats", "useZeppelins", "useTram" }, -- (1.4.10: the kinds of ride and permanent items only)
    page = "Routing", section = L["Ways to travel"] },
  nogo = { title = L["No-go areas"], keys = { "avoidNoGo" }, page = "Routing", section = L["Ways to travel"] },
  pauseRoute = { title = L["Pause Routing"], keys = { "autoPauseRouting", "autoPauseSeconds", "stutterPause" },
    page = "Performance", section = L["Working out routes"] },
  import = { title = L["Import and Share"], keys = { "acceptWay", "acceptMapPins", "acceptShared", "shareRouteSpf" },
    page = "Routing", section = L["Waypoints and sharing"] },
  guides = { title = L["Leveling guides"], keys = { "guideStepsAhead" }, page = "Routing", section = L["Leveling guides"] },
  city = { title = L["City Locations"], keys = { "layerCity", "layerNpcs", "layerCityIcons", "cityIconSize", "iconYdCity" },
    page = "Layers",
    section = L["What the map shows"] },
  report = { title = L["Help improve AzerothGPS"], keys = { "volunteerRole" }, page = "General",
    section = L["Help improve AzerothGPS"] },
  -- (1.4.11, item 277: Switch Map Layout, the map's two saved layouts: GPSFrame's G.SwitchMapLayout)
  allOptions = { title = L["All Options"], action = { label = L["Switch Map Layout"],
    run = function() if G.SwitchMapLayout then G.SwitchMapLayout() end end }, keys = { "locked", "alpha", "showCoords" },
    page = "Window", section = L["Position and size"] },
  customSearch = { title = L["Search buttons"], keys = {}, page = "Quick buttons", section = L["Search buttons"] },
  -- (1.4.10: the Shopping List button's, Shopping.lua)
  shopList = { title = L["Shopping List"], action = { label = L["Edit List"],
    run = function() if ns.Shopping then ns.Shopping.ShowWindow() end end }, keys = { "shopButton", "shopBank", "shopAutoBuy", "shopRepair", "shopReminder" }, page = "Routing",
    section = L["Shopping list"] },
}
-- (the Shopping List held for 1.4.11, item 264: no button, no flyout while ns.FEATURE_SHOPPING is off, Core.lua)
if not ns.FEATURE_SHOPPING then G.MENU_FLYOUTS.shopList = nil end
-- (and 1.4.10's farming settings, held for 1.4.11 too: ns.FEATURE_FARMING, Core.lua; Skip nodes reached recently stays)
if not ns.FEATURE_FARMING then
  for _, id in ipairs({ "gather", "herbs", "ore" }) do
    local f, keys = G.MENU_FLYOUTS[id], {}
    for _, k in ipairs(f and f.keys or {}) do
      if k ~= "farmRespawnMin" and k ~= "farmLoopNodesOnly" and k ~= "farmWholeLoop" then keys[#keys + 1] = k end
    end
    if f then f.keys = keys end
  end
end
-- (buttons sharing another's flyout: the Map Style group is Map View's; the leveling guides' routes, Leveling guides)
G.FLYOUT_ALIAS = { styles = "mapView", savedRoutes = "import", rxpRoute = "guides", zygorRoute = "guides", polestarRoute = "guides",
  questifyRoute = "guides", aprRoute = "guides", openxpRoute = "guides", flowupRoute = "guides",
  guidelimeRoute = "guides", dugiRoute = "guides" }
-- Map Layers' buttons: each group's own flyout, and each layer's (G.MAP_LAYERS' ids) its kind's. None falls back on
-- Map Layers' own (only its group, Show All and Hide All have that one).
G.LAYER_GROUP_FLYOUT = { route = "layersRoute", travel = "layersTravel", places = "layersPlaces",
  questsGather = "layersQuestsGather" }
-- (each layer's button: its own, "layer_<id>" above; Herbs' and Ore's the Herbs and Ore buttons' own)
G.LAYER_FLYOUT = { herbs = "herbs", ore = "ore" }
G.FLYOUT_W = 250
G.FLYOUT_IDLE = 20 -- seconds untouched (the map menu's own, MENU_IDLE)
G.FLYOUT_HINT_SECONDS = 12
G.FLYOUT_LEVEL_MAX = 9990 -- (the game's frame levels end at 10000)
G.FLYOUT_GOLD = { 0.78, 0.63, 0.29 } -- (its frame: the map menu art's gold)

-- The flyout for a map menu button's id (a quick slot's, a group's, a group member's), or nil: the Quest Route button
-- (its own icons), companions' and the map editing tools' buttons have none.
function G.FlyoutFor(id)
  if type(id) ~= "string" then return nil end
  id = G.FLYOUT_ALIAS[id] or id
  if G.MENU_FLYOUTS[id] then return id end
  if id:find("^cs:") then return "customSearch" end -- (a search's own button, Searches.lua)
  if id == "layersShowAll" or id == "layersHideAll" then return "mapLayers" end
  local lg = id:match("^layers_(.+)$")
  if lg then return G.LAYER_GROUP_FLYOUT[lg] end
  local lid = id:match("^layer_(.+)$")
  if lid then return G.LAYER_FLYOUT[lid] end -- (one of its own, "layer_<id>", was found above)
  if id:find("^style_") then return "mapView" end
  local grp = G.QuickGroupSlotOf and G.QuickGroupSlotOf(id)
  if grp and grp.id ~= id then return G.FlyoutFor(grp.id) end
  return nil
end

-- The rows of flyout `fid`: { kind = "check" | "slider" | "choice", label, tip, get, set, enabled, ... } each, the
-- Options control's spec for a key (`key` kept), then nothing for a key Options hasn't (another class's).
function G.FlyoutRows(fid)
  local def = G.MENU_FLYOUTS[fid]
  local out = {}
  if not def then return out end
  if def.list == "quickFind" then
    local Sx = ns.Searches
    for _, r in ipairs(Sx and Sx.List() or {}) do
      local p = Sx.Place(r)
      if Sx.Shown(r) and (p == "quickFind" or p == "hidden") then
        local id = r.id
        out[#out + 1] = { kind = "check", label = Sx.Name(r), tip = Sx.Desc(r), search = id,
          get = function()
            local row = Sx.Get(id)
            return row ~= nil and Sx.Place(row) == "quickFind"
          end,
          set = function(v) Sx.SetPlace(id, v and "quickFind" or "hidden") end }
      end
    end
    return out
  end
  -- (a layer with no Options control: its own button's setting, as its button sets it)
  for _, lid in ipairs(def.layers or {}) do
    local e = G.layerById and G.layerById[lid]
    if e then
      local need = e.needs
      out[#out + 1] = { kind = "check", label = e.label, tip = e.tip, key = e.key, layer = lid,
        get = function() return G.LayerSet(lid) end,
        set = function(v) G.SetLayer(lid, v and true or false) end,
        enabled = need and function() return G.LayerOn(need) end or nil }
    end
  end
  local O = Opt()
  for _, key in ipairs(def.keys or {}) do
    local ok, c = pcall(function() return O and O.SettingSpec and O.SettingSpec(key) or nil end)
    if ok and c and c.spec then
      local r = {}
      for k, v in pairs(c.spec) do r[k] = v end
      r.key = key
      -- (how far out a kind of icon shows: its slider's name is the kind's, the same as its check box's beside it)
      if key:find("^iconYd") then r.label = Format(L["%s: how far out"], r.label or "") end
      out[#out + 1] = r
    end
  end
  return out
end

-- The panel ---------------------------------------------------------------------------------------------------------

local function Over(f) return (f and f.IsShown and f:IsShown() and f.IsMouseOver and f:IsMouseOver()) and true or false end
-- Whether the mouse is on the flyout or the button it's out of.
function G.MenuFlyoutMouseOver()
  local f = G.menuFlyout
  if not (f and f:IsShown()) then return false end
  return Over(f) or Over(f.owner)
end
-- (open: shown and seen. Left shown under a hidden parent, its OnUpdate never runs to shut it, and a right-click would
-- take that for open and shut it, the next one opening it: one right-click always opens it. Kooki3z 2026-12-06, Search
-- Places "requires 2 right clicks")
function G.MenuFlyoutOpen()
  local f = G.menuFlyout
  return (f and f:IsShown() and f:IsVisible()) and true or false
end

local function Moving()
  local mv = rawget(_G, "IsPlayerMoving")
  if not mv then return false end
  local ok, m = pcall(mv)
  return ok and m and true or false
end

-- A line's tooltip: its label and what it does; why it's gray, while it is.
local function Tip(self)
  local r = self.agpsRow
  if not (r and r.spec) then return end
  GameTooltip:SetOwner(self, "ANCHOR_RIGHT")
  GameTooltip:SetText(r.spec.label or "", 1, 1, 1)
  if r.spec.tip then GameTooltip:AddLine(r.spec.tip, nil, nil, nil, true) end
  GameTooltip:Show()
end

-- A setting changed here: set as its Options control sets it, then what Options does after (the map, the menu's
-- buttons, the window's controls), then this flyout's lines again (one may turn gray).
local function Changed(f)
  local O = Opt()
  if O and O.Apply then pcall(O.Apply) end
  if G.RefreshQuick then pcall(G.RefreshQuick) end
  if f and f.Refresh then f:Refresh() end
end
G.FlyoutChanged = Changed

-- The lines, made the first time they're needed and used again (`f.pool[kind]`).
local function CheckLine(f)
  local r = CreateFrame("Frame", nil, f)
  r:SetSize(G.FLYOUT_W - 16, 22)
  local cb = CreateFrame("CheckButton", nil, r, "UICheckButtonTemplate")
  cb:SetSize(22, 22)
  cb:SetPoint("LEFT", 0, 0)
  cb.agpsRow = r
  r.box = cb
  r.text = r:CreateFontString(nil, "ARTWORK", "GameFontHighlightSmall")
  r.text:SetPoint("LEFT", cb, "RIGHT", 2, 0)
  r.text:SetPoint("RIGHT", r, "RIGHT", -2, 0)
  r.text:SetJustifyH("LEFT")
  r.text:SetWordWrap(false)
  cb:SetScript("OnClick", function(self) G.FlyoutActivate(self.agpsRow, self:GetChecked() and true or false) end)
  cb:SetScript("OnEnter", Tip)
  cb:SetScript("OnLeave", GameTooltip_Hide)
  if cb.SetMotionScriptsWhileDisabled then cb:SetMotionScriptsWhileDisabled(true) end
  r.Refresh = function(self)
    local s = self.spec
    local on = not s.enabled or (s.enabled() and true or false)
    self.agpsOn = on
    self.box:SetChecked(s.get() and true or false)
    self.box:SetEnabled(on)
    self.text:SetText(s.label or "")
    self.text:SetFontObject(on and "GameFontHighlightSmall" or "GameFontDisableSmall")
  end
  r.h = 22
  return r
end
local function SliderLine(f)
  local r = CreateFrame("Frame", nil, f)
  r:SetSize(G.FLYOUT_W - 16, 36)
  r.text = r:CreateFontString(nil, "ARTWORK", "GameFontNormalSmall")
  r.text:SetPoint("TOPLEFT", 4, 0)
  r.text:SetPoint("TOPRIGHT", -50, 0)
  r.text:SetJustifyH("LEFT")
  r.text:SetWordWrap(false)
  r.value = r:CreateFontString(nil, "ARTWORK", "GameFontHighlightSmall")
  r.value:SetPoint("TOPRIGHT", -4, 0)
  local s = CreateFrame("Slider", nil, r, "BackdropTemplate")
  s:SetOrientation("HORIZONTAL")
  s:SetPoint("TOPLEFT", 4, -14)
  s:SetPoint("TOPRIGHT", -4, -14)
  s:SetHeight(16)
  if s.SetBackdrop then
    s:SetBackdrop({
      bgFile = "Interface\\Buttons\\UI-SliderBar-Background",
      edgeFile = "Interface\\Buttons\\UI-SliderBar-Border",
      tile = true, tileSize = 8, edgeSize = 8,
      insets = { left = 3, right = 3, top = 6, bottom = 6 },
    })
  end
  s:SetThumbTexture("Interface\\Buttons\\UI-SliderBar-Button-Horizontal")
  s:SetObeyStepOnDrag(true)
  s.agpsRow = r
  r.slider = s
  s:SetScript("OnValueChanged", function(self, v)
    local row = self.agpsRow
    if row.updating or not row.spec then return end
    row.value:SetText(row.spec.text and row.spec.text(v) or tostring(v))
    G.FlyoutActivate(row, v)
  end)
  s:EnableMouseWheel(true)
  s:SetScript("OnMouseWheel", function(self, d)
    local row = self.agpsRow
    if self:IsEnabled() and row.spec then self:SetValue(self:GetValue() + d * (row.spec.step or 1)) end
  end)
  s:SetScript("OnEnter", Tip)
  s:SetScript("OnLeave", GameTooltip_Hide)
  r.Refresh = function(self)
    local sp = self.spec
    local on = not sp.enabled or (sp.enabled() and true or false)
    self.agpsOn = on
    self.updating = true
    self.slider:SetMinMaxValues(sp.min, sp.max)
    self.slider:SetValueStep(sp.step or 1)
    local v = tonumber(sp.get()) or sp.min
    self.slider:SetValue(v)
    self.updating = false
    self.text:SetText(sp.label or "")
    self.value:SetText(sp.text and sp.text(v) or tostring(v))
    if on then self.slider:Enable() else self.slider:Disable() end
    self.slider:SetAlpha(on and 1 or 0.4)
    self.text:SetFontObject(on and "GameFontNormalSmall" or "GameFontDisableSmall")
  end
  r.h = 38
  return r
end
-- A choice (Options' dropdowns and radio buttons): its name, and the one picked between < and >; a click picks the
-- next, a right-click the one before (no menu of the game's: with its controller UI on, an addon's menu is blocked).
local function ChoiceLine(f)
  local r = CreateFrame("Frame", nil, f)
  r:SetSize(G.FLYOUT_W - 16, 22)
  r.text = r:CreateFontString(nil, "ARTWORK", "GameFontNormalSmall")
  r.text:SetPoint("LEFT", 4, 0)
  r.text:SetWidth(math.floor((G.FLYOUT_W - 16) * 0.45))
  r.text:SetJustifyH("LEFT")
  r.text:SetWordWrap(false)
  local b = CreateFrame("Button", nil, r)
  b:SetPoint("TOPLEFT", r.text, "TOPRIGHT", 4, 4)
  b:SetPoint("BOTTOMRIGHT", r, "BOTTOMRIGHT", -2, 1)
  local bg = b:CreateTexture(nil, "BACKGROUND")
  bg:SetAllPoints()
  bg:SetColorTexture(0.12, 0.12, 0.12, 0.9)
  local hl = b:CreateTexture(nil, "HIGHLIGHT")
  hl:SetAllPoints()
  hl:SetColorTexture(1, 1, 1, 0.08)
  b.label = b:CreateFontString(nil, "ARTWORK", "GameFontHighlightSmall")
  b.label:SetPoint("LEFT", 4, 0)
  b.label:SetPoint("RIGHT", -4, 0)
  b.label:SetWordWrap(false)
  b:RegisterForClicks("LeftButtonUp", "RightButtonUp")
  b.agpsRow = r
  r.pick = b
  b:SetScript("OnClick", function(self, mouse) G.FlyoutStep(self.agpsRow, mouse == "RightButton" and -1 or 1) end)
  b:SetScript("OnEnter", Tip)
  b:SetScript("OnLeave", GameTooltip_Hide)
  if b.SetMotionScriptsWhileDisabled then b:SetMotionScriptsWhileDisabled(true) end
  r.Refresh = function(self)
    local sp = self.spec
    local on = not sp.enabled or (sp.enabled() and true or false)
    self.agpsOn = on
    local v, shown = sp.get(), nil
    for _, o in ipairs(sp.options or {}) do
      if o.value == v then shown = o.text or tostring(o.value) end
    end
    self.text:SetText(sp.label or "")
    self.pick.label:SetText("|cffffd100<|r " .. tostring(shown or v or "") .. " |cffffd100>|r")
    self.pick:SetEnabled(on)
    self.text:SetFontObject(on and "GameFontNormalSmall" or "GameFontDisableSmall")
    self.pick.label:SetFontObject(on and "GameFontHighlightSmall" or "GameFontDisableSmall")
  end
  r.h = 24
  return r
end
local function LinkLine(f)
  local r = CreateFrame("Button", nil, f)
  r:SetSize(G.FLYOUT_W - 16, 20)
  r.text = r:CreateFontString(nil, "ARTWORK", "GameFontNormalSmall")
  r.text:SetPoint("LEFT", 4, 0)
  r.text:SetPoint("RIGHT", -4, 0)
  r.text:SetJustifyH("LEFT")
  r.text:SetText(L["All settings for this..."])
  r.text:SetTextColor(0.25, 0.6, 1)
  local hl = r:CreateTexture(nil, "HIGHLIGHT")
  hl:SetAllPoints()
  hl:SetColorTexture(1, 1, 1, 0.08)
  r:SetScript("OnClick", function(self) G.FlyoutLink(self) end)
  r.Refresh = function() end
  r.h = 22
  return r
end
local MAKE = { check = CheckLine, slider = SliderLine, choice = ChoiceLine, link = LinkLine }

-- `fn(...)` run with the Options controls' layer switches reading and setting the layers of the window the flyout was
-- opened from (1.4.16, each map window its own: Options' O.WithLayerWindow; `f.win`, G.LayerWindow as it opened)
local function InWindow(f, fn, ...)
  local O = Opt()
  if f and f.win and O and O.WithLayerWindow then return O.WithLayerWindow(f.win, fn, ...) end
  return fn(...)
end
G.FlyoutInWindow = InWindow
-- A line's own action: a check box set to `v` (nil: flipped), a slider to `v`, a choice stepped, the link taken.
function G.FlyoutActivate(r, v)
  return InWindow(G.menuFlyout, G.FlyoutActivateHere, r, v)
end
function G.FlyoutActivateHere(r, v)
  local f = G.menuFlyout
  if not (r and r.spec) then return false end
  local s = r.spec
  if r.agpsOn == false then
    if r.Refresh then r:Refresh() end
    return false
  end
  if s.kind == "check" then
    if v == nil then v = not (s.get() and true or false) end
    s.set(v and true or false)
  elseif s.kind == "slider" then
    v = math.max(s.min, math.min(s.max, tonumber(v) or s.min))
    s.set(v)
  elseif s.kind == "choice" then
    return G.FlyoutStep(r, 1)
  end
  if f then f.idle = 0 end
  Changed(f)
  return true
end
-- A choice's next (`d` 1) or previous (-1) option, round at the ends; a slider's step.
function G.FlyoutStep(r, d)
  return InWindow(G.menuFlyout, G.FlyoutStepHere, r, d)
end
function G.FlyoutStepHere(r, d)
  local f = G.menuFlyout
  local s = r and r.spec
  if not s or r.agpsOn == false then return false end
  if s.kind == "slider" then
    return G.FlyoutActivate(r, (tonumber(s.get()) or s.min) + d * (s.step or 1))
  end
  if s.kind ~= "choice" then return false end
  local list = s.options or {}
  if #list == 0 then return false end
  local at = 0
  for i, o in ipairs(list) do
    if o.value == s.get() then at = i end
  end
  local n = ((at - 1 + d) % #list) + 1
  if at == 0 then n = d > 0 and 1 or #list end
  s.set(list[n].value)
  if f then f.idle = 0 end
  Changed(f)
  return true
end
-- A link line taken: its own action (the flyout shut first), else "All settings for this...".
function G.FlyoutLink(r)
  if r and r.run then
    G.CloseMenuFlyout()
    r.run()
    return true
  end
  return G.FlyoutOpenOptions()
end
-- "All settings for this...": the flyout shut, Options at its page's section.
function G.FlyoutOpenOptions()
  local f = G.menuFlyout
  local def = f and G.MENU_FLYOUTS[f.fid or ""]
  G.CloseMenuFlyout()
  local O = Opt()
  if def and O and O.ShowSettingsAt then return O.ShowSettingsAt(def.page, def.section) end
  return false
end

-- The highest level of the frames shown in `f`'s tree, a few deep (the flyout itself not counted).
local function TreeTop(skip, f, depth, best)
  best = math.max(best or 0, f.GetFrameLevel and f:GetFrameLevel() or 0)
  if depth > 0 and f.GetChildren then
    for _, kid in ipairs({ f:GetChildren() }) do
      if type(kid) == "table" and kid ~= skip and not kid.agpsFlyoutPart and (not kid.IsShown or kid:IsShown()) then
        best = TreeTop(skip, kid, depth - 1, best)
      end
    end
  end
  return best
end
-- Over everything of the map's buttons where it is: in the game's map canvas a strata means nothing, all of it drawn
-- by level (Quest Route's icons, G.PlaceQuestWaysLevels).
function G.PlaceFlyoutLevels(f)
  local parent = f:GetParent() or UIParent
  local lv = math.min(G.FLYOUT_LEVEL_MAX, TreeTop(f, parent, 4) + 1)
  f:SetFrameLevel(lv)
  for _, r in ipairs(f.lines or {}) do
    r:SetFrameLevel(lv + 1)
    for _, k in ipairs({ r.box or false, r.slider or false, r.pick or false }) do
      if k then k:SetFrameLevel(lv + 2) end
    end
  end
end

local function Build()
  local f = CreateFrame("Frame", nil, UIParent, "BackdropTemplate")
  f.agpsFlyoutPart = true
  f:SetSize(G.FLYOUT_W, 60)
  if f.SetBackdrop then
    f:SetBackdrop({ bgFile = "Interface\\Buttons\\WHITE8X8", edgeFile = "Interface\\Buttons\\WHITE8X8", edgeSize = 1 })
    f:SetBackdropColor(0.04, 0.04, 0.05, 0.95)
    local c = G.FLYOUT_GOLD
    f:SetBackdropBorderColor(c[1], c[2], c[3], 1)
  end
  f:EnableMouse(true)
  f:SetClampedToScreen(true)
  f.title = f:CreateFontString(nil, "ARTWORK", "GameFontNormal")
  f.title:SetPoint("TOPLEFT", 10, -8)
  f.title:SetPoint("TOPRIGHT", -10, -8)
  f.title:SetJustifyH("LEFT")
  f.title:SetWordWrap(false)
  local line = f:CreateTexture(nil, "ARTWORK")
  line:SetColorTexture(1, 0.82, 0, 0.25)
  line:SetHeight(1)
  line:SetPoint("TOPLEFT", 8, -26)
  line:SetPoint("TOPRIGHT", -8, -26)
  -- (the controller's line: a gold band behind it)
  f.selTex = f:CreateTexture(nil, "BACKGROUND", nil, 1)
  f.selTex:SetColorTexture(1, 0.82, 0, 0.18)
  f.selTex:Hide()
  f.pool, f.lines = {}, {}
  f.Refresh = function(self)
    InWindow(self, function()
      for _, r in ipairs(self.lines) do
        if r.spec then pcall(r.Refresh, r) end
      end
    end)
  end
  if f.RegisterEvent then
    f:RegisterEvent("PLAYER_REGEN_DISABLED")
    pcall(f.RegisterEvent, f, "GLOBAL_MOUSE_DOWN")
  end
  -- (a mouse button down anywhere off it shuts it; a left one on its own button too, which goes on to do its own job:
  -- Kooki3z 2026-12-06, "it only closes on right click. Also close it if any button is left clicked". A right one on
  -- its button is the right-click's own: shut or opened again by it, G.ToggleMenuFlyout. Nothing caught: the click
  -- goes on to what's under it, the map's own included)
  f:SetScript("OnEvent", function(self, event, button)
    if not self:IsShown() then return end
    if event == "PLAYER_REGEN_DISABLED" then G.CloseMenuFlyout() return end
    if event == "GLOBAL_MOUSE_DOWN" then
      if button == "LeftButton" then
        if not Over(self) then G.CloseMenuFlyout() end
      elseif not G.MenuFlyoutMouseOver() then
        G.CloseMenuFlyout()
      end
    end
  end)
  f:SetScript("OnUpdate", function(self, dt)
    local owner = self.owner
    if not (owner and owner:IsVisible()) then G.CloseMenuFlyout() return end
    local moving = Moving()
    if moving and not self.wasMoving then G.CloseMenuFlyout() return end -- (starting to move)
    self.wasMoving = moving
    self.levelWait = (self.levelWait or 0) - (dt or 0)
    if self.levelWait <= 0 then -- (the map's levels set again meanwhile: kept over them)
      self.levelWait = 0.5
      if (self:GetFrameLevel() or 0) <= (owner:GetFrameLevel() or 0) then G.PlaceFlyoutLevels(self) end
    end
    local over = G.MenuFlyoutMouseOver() or self.sel ~= nil
    self.idle = over and 0 or (self.idle or 0) + (dt or 0)
    if self.idle >= G.FLYOUT_IDLE then G.CloseMenuFlyout() return end
    if over and G.mapMenu then G.mapMenu.idle = 0 end
  end)
  if ns.TimeScript then ns.TimeScript(f, "OnUpdate", "map buttons") end
  -- (Escape shuts only it, taken from the game out of combat; every other key goes on to the game)
  f:SetScript("OnKeyDown", function(self, key)
    local eat = key == "ESCAPE" and not Combat()
    if self.SetPropagateKeyboardInput then pcall(self.SetPropagateKeyboardInput, self, not eat) end
    if key == "ESCAPE" then G.CloseMenuFlyout() end
  end)
  f:Hide()
  return f
end

-- A Map Layers group's button that button `id` is out of (a layer's, in its group's own column or row), or nil.
local function SubParent(id)
  for _, t in pairs(G.QUICK or {}) do
    if type(t) == "table" and t.subMembers then
      for _, sid in ipairs(t.subMembers) do
        if sid == id then return t end
      end
    end
  end
  return nil
end
-- The map menu group button `id` is in, a layer's button its group button's (kept out while its flyout is).
local function GroupOf(id)
  local grp = G.QuickGroupSlotOf and G.QuickGroupSlotOf(id)
  if grp then return grp end
  local sub = SubParent(id)
  return sub and G.QuickGroupSlotOf and G.QuickGroupSlotOf(sub.id) or nil
end
G.FlyoutGroupOf = GroupOf

-- Where its button is: in a column (going up) the flyout opens to its right, in a row (going right) above it. A
-- group's member is in the other way from its group.
local function Column(id)
  local t = G.QuickById and G.QuickById(id)
  local where = t and t.where
  if not where and G.groupOf and G.groupOf[id] then where = G.groupOf[id].where end
  if not where then
    local grp = G.QuickGroupSlotOf and G.QuickGroupSlotOf(id)
    if grp then return not (grp.where == "barUp" or grp.where == "menuUp") end
    -- (a layer's, out from its group's button the other way again: a column from a row; beside it, not over the next)
    grp = GroupOf(id)
    if grp then return grp.where == "barUp" or grp.where == "menuUp" end
  end
  return where == "barUp" or where == "menuUp"
end

-- The button of slot `id` (a quick button's, a group's).
local function OwnerOf(id)
  if id == "mapView" then return G.mapButton end -- (the map menu button's right-click)
  local t = G.QuickById and G.QuickById(id)
  if t and t.button then return t.button end
  local grp = G.groupOf and G.groupOf[id]
  return grp and grp.button or nil
end

function G.CloseMenuFlyout()
  local f = G.menuFlyout
  if not (f and f:IsShown()) then return false end
  f:Hide()
  f.sel = nil
  f.selTex:Hide()
  if f.EnableKeyboard then f:EnableKeyboard(false) end
  for _, r in ipairs(f.lines) do
    for _, k in ipairs({ r, r.box or false, r.slider or false, r.pick or false }) do
      if k and GameTooltip:GetOwner() == k then GameTooltip:Hide() end
    end
  end
  f.owner = nil
  return true
end

-- A flyout's title: Map Layers' own and its buttons' say whose layers they are (1.4.16, each map window its own:
-- "Map layers: GPS map", "Route (world map)")
function G.LayerFlyoutId(id)
  return type(id) == "string" and (id == "mapLayers" or id:find("^layers") ~= nil or id:find("^layer_") ~= nil)
end
function G.FlyoutTitle(id, def)
  local title = def and def.title or ""
  if not (G.LayerFlyoutId(id) and G.LayerWindowName) then return title end
  if id == "mapLayers" or id == "layersShowAll" or id == "layersHideAll" then return G.LayersTitle() end
  return Format(L["%s (%s)"], title, G.LayerWindowName())
end
-- Open button `id`'s flyout beside `owner` (its button when not given). Nil in combat or with none.
function G.OpenMenuFlyout(id, owner)
  local fid = G.FlyoutFor(id)
  if not fid or Combat() then return nil end
  owner = owner or OwnerOf(id)
  if not owner then return nil end
  local def = G.MENU_FLYOUTS[fid]
  G.menuFlyout = G.menuFlyout or Build()
  local f = G.menuFlyout
  G.CloseMenuFlyout()
  G.HideFlyoutHint()
  -- (the other pop-outs shut: they'd lie over it. A group's own member keeps its group out: it's on it)
  if G.CloseQuestWays then G.CloseQuestWays() end
  if G.quickFindOpen and G.SetQuickFindOpen and id ~= "quickFind" then G.SetQuickFindOpen(false) end
  -- (the search: it opens beside its button where this does, its box holding the keys)
  local sp = G.searchPanel
  if sp and sp:IsShown() then
    if sp.box and sp.box.ClearFocus then sp.box:ClearFocus() end
    sp:Hide()
  end
  -- (a layer's button in Map Layers' column: its group, and its column with it, stay out. Kooki3z 2026-12-06: right-click
  -- on one shut the menu's group, its button gone with it, so no flyout)
  local grp = GroupOf(id)
  local open = G.OpenGroupSlot and G.OpenGroupSlot()
  if open and open ~= grp and G.CloseOpenGroup then G.CloseOpenGroup() end
  if GameTooltip:GetOwner() == owner then GameTooltip:Hide() end
  local parent = owner:GetParent() or UIParent
  if f:GetParent() ~= parent then f:SetParent(parent) end
  f:SetFrameStrata("FULLSCREEN_DIALOG")
  f.owner, f.fid, f.id = owner, fid, id
  f.win = G.LayerWindow and G.LayerWindow() or nil -- (whose layers its switches change, 1.4.16)
  f.title:SetText(G.FlyoutTitle(id, def))
  -- the lines: its settings, then the link
  for _, r in ipairs(f.lines) do r:Hide() end
  f.lines = {}
  local used = {}
  local y = -32
  local rows = G.FlyoutRows(fid)
  -- (a flyout's own action first, the Shopping List's Edit List: a line as the link's, its text its own)
  if def.action then rows[#rows + 1] = { kind = "link", text = def.action.label, run = def.action.run } end
  rows[#rows + 1] = { kind = "link" }
  for _, spec in ipairs(rows) do
    local kind = spec.kind
    if MAKE[kind] then
      f.pool[kind] = f.pool[kind] or {}
      used[kind] = (used[kind] or 0) + 1
      local r = f.pool[kind][used[kind]]
      if not r then
        r = MAKE[kind](f)
        r.agpsFlyoutPart = true
        f.pool[kind][used[kind]] = r
      end
      r.spec = kind ~= "link" and spec or nil
      r.kind = kind
      if kind == "link" then
        r.run = spec.run
        r.text:SetText(spec.text or L["All settings for this..."])
      end
      r:ClearAllPoints()
      r:SetPoint("TOPLEFT", 8, y)
      r.y = y
      r:Show()
      y = y - r.h
      f.lines[#f.lines + 1] = r
    end
  end
  f:SetHeight(-y + 6)
  f:ClearAllPoints()
  if owner == G.mapButton then -- (the map menu button's, Map View's: up and right of it, clear of the column and row)
    f:SetPoint("BOTTOMLEFT", owner, "TOPRIGHT", 6, 6)
  elseif Column(id) then
    f:SetPoint("BOTTOMLEFT", owner, "BOTTOMRIGHT", 6, -4)
  else
    f:SetPoint("BOTTOMLEFT", owner, "TOPLEFT", -4, 6)
  end
  f.idle, f.sel, f.wasMoving, f.levelWait = 0, nil, Moving(), 0.5
  f.selTex:Hide()
  f:Refresh()
  f:Show()
  G.PlaceFlyoutLevels(f)
  -- (Escape: the keys taken only out of combat; in it a keyboard-taking frame couldn't let the others through)
  if f.EnableKeyboard then
    local on = not Combat()
    if on and f.SetPropagateKeyboardInput then on = pcall(f.SetPropagateKeyboardInput, f, true) end
    f:EnableKeyboard(on and true or false)
  end
  if G.mapMenu then G.mapMenu.idle = 0 end
  -- (with the controller: the first line picked)
  local P = ns.Pad
  if P and P.bound and P.used then G.FlyoutSelect(1) end
  return f
end
-- Open, or shut when it's out of the same button already. True when it's open after.
function G.ToggleMenuFlyout(id, owner)
  local f = G.menuFlyout
  if G.MenuFlyoutOpen() and f.id == id then
    G.CloseMenuFlyout()
    return false
  end
  return G.OpenMenuFlyout(id, owner) ~= nil
end

-- The controller ------------------------------------------------------------------------------------------------------

-- The line picked: `n` (round at the ends), its gold band behind it.
function G.FlyoutSelect(n)
  local f = G.menuFlyout
  if not (f and f:IsShown() and #f.lines > 0) then return false end
  n = ((n - 1) % #f.lines) + 1
  f.sel = n
  local r = f.lines[n]
  f.selTex:ClearAllPoints()
  f.selTex:SetPoint("TOPLEFT", r, "TOPLEFT", -4, 1)
  f.selTex:SetPoint("BOTTOMRIGHT", r, "BOTTOMRIGHT", 4, -1)
  f.selTex:Show()
  f.idle = 0
  return true
end
function G.FlyoutSelected()
  local f = G.menuFlyout
  return f and f:IsShown() and f.sel and f.lines[f.sel] or nil
end
-- A pad's controls while it's out (`has`: the pressed controls' ids, Pad.Run's): true when taken, nil to leave them
-- to the map menu's. Up and down a line, left and right a slider's or a choice's step, A takes the line, B or X shuts it
-- (the focus stays on its button), the menu button shuts it and the menu.
function G.MenuFlyoutPad(has)
  if not G.MenuFlyoutOpen() then return nil end
  local f = G.menuFlyout
  if has.panUp then return G.FlyoutSelect((f.sel or 1) - 1) end
  if has.panDown then return G.FlyoutSelect((f.sel or 0) + 1) end
  local r = G.FlyoutSelected()
  if has.panLeft or has.panRight then
    if r and r.spec then G.FlyoutStep(r, has.panRight and 1 or -1) end
    return true
  end
  if has.select or has.yes or has.click then
    if not r then return G.FlyoutSelect(1) end
    if r.kind == "link" then G.FlyoutLink(r) return true end
    G.FlyoutActivate(r)
    return true
  end
  if has.back or has.remove then
    G.CloseMenuFlyout()
    return true
  end
  if has.menu then
    G.CloseMenuFlyout()
    return nil
  end
  return true
end

-- The first-time hint ---------------------------------------------------------------------------------------------

-- "Right-click any button for its settings.": the first time the map menu opens, once for the account, beside the map
-- button for a few seconds (or until a flyout opens, the menu shuts).
function G.FlyoutHint()
  local db = ns.db
  if not db or db.menuFlyoutHinted then return false end
  local mb = G.mapButton
  if not (mb and mb:IsVisible()) then return false end
  db.menuFlyoutHinted = true
  local h = G.flyoutHint
  if not h then
    h = CreateFrame("Frame", nil, mb:GetParent() or UIParent, "BackdropTemplate")
    h.agpsFlyoutPart = true
    if h.SetBackdrop then
      h:SetBackdrop({ bgFile = "Interface\\Buttons\\WHITE8X8", edgeFile = "Interface\\Buttons\\WHITE8X8", edgeSize = 1 })
      h:SetBackdropColor(0.04, 0.04, 0.05, 0.92)
      local c = G.FLYOUT_GOLD
      h:SetBackdropBorderColor(c[1], c[2], c[3], 1)
    end
    h.text = h:CreateFontString(nil, "ARTWORK", "GameFontHighlightSmall")
    h.text:SetPoint("CENTER")
    h.text:SetText(L["Right-click any button for its settings."])
    h:SetScript("OnUpdate", function(self, dt)
      self.left = (self.left or 0) - (dt or 0)
      if self.left <= 0 then self:Hide() end
    end)
    G.flyoutHint = h
  end
  if h:GetParent() ~= (mb:GetParent() or UIParent) then h:SetParent(mb:GetParent() or UIParent) end
  local w = (h.text:GetStringWidth() or 200) + 20
  h:SetSize(w, 24)
  h:ClearAllPoints()
  h:SetPoint("BOTTOMLEFT", mb, "TOPRIGHT", 8, 8)
  h:SetFrameStrata("FULLSCREEN_DIALOG")
  h.left = G.FLYOUT_HINT_SECONDS
  h:Show()
  h:SetFrameLevel(math.min(G.FLYOUT_LEVEL_MAX, TreeTop(h, h:GetParent() or UIParent, 4) + 1))
  return true
end
function G.HideFlyoutHint()
  if G.flyoutHint then G.flyoutHint:Hide() end
end
