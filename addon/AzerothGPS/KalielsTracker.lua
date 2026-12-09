-- Kaliel's Tracker (1.4.10, item 13, Kooki3z 2026-12-07: "Guide/tracker bridges for Guidelime, Dugi and Kaliel's
-- Tracker"): Kaliel's Tracker (folder !KalielsTracker) replaces the game's objective tracker with its own, so the
-- game's tracker menu, where AzerothGPS puts Route Here (GPSFrame's G.HookQuestMenus), never opens. Its own quest menu
-- (an MSA-DropDownMenu-1.0 dropdown) ends with a signal for other addons, published in the game's EventRegistry under
-- "!KalielsTracker.CONTEXT_MENU_UPDATE" (info, kind, questID): there Route Here is added, after one separator shared with
-- its other extensions (`info.KTmenuExtended`), and goes the same way as the game's menus (G.RouteToQuest). Taken a
-- frame after Kaliel's Tracker loads (its own handlers first), or at login when it loaded before us. Never with the
-- controller UI on (G.ControllerUI, as the game's menus). Without Kaliel's Tracker nothing is registered.
local _, ns = ...
local L = ns.L or setmetatable({}, { __index = function(_, k) return k end }) -- (the game's language: Locales.lua)

local K = {}
ns.KalielsTracker = K

K.ADDON = "!KalielsTracker"
K.SIGNAL = K.ADDON .. ".CONTEXT_MENU_UPDATE"
K.registered = false

local function Loaded()
  local A = rawget(_G, "C_AddOns")
  local f = (type(A) == "table" and A.IsAddOnLoaded) or rawget(_G, "IsAddOnLoaded")
  if type(f) ~= "function" then return false end
  local ok, v = pcall(f, K.ADDON)
  return ok and v and true or false
end

-- One entry in the dropdown being built.
local function AddButton(text, onClick, title)
  local create, add = rawget(_G, "MSA_DropDownMenu_CreateInfo"), rawget(_G, "MSA_DropDownMenu_AddButton")
  if type(create) ~= "function" or type(add) ~= "function" then return false end
  local info = create()
  if type(info) ~= "table" then return false end
  info.text, info.isTitle, info.notCheckable = text, title, true
  info.func = onClick
  add(info, rawget(_G, "MSA_DROPDOWNMENU_MENU_LEVEL"))
  return true
end

-- Its quest menu being built: Route Here for quest `questID`.
function K.OnMenu(_, info, kind, questID)
  questID = tonumber(questID)
  if kind ~= "quest" or not questID or questID <= 0 then return end
  local G = ns.GPS
  if not (G and G.RouteToQuest) or (G.ControllerUI and G.ControllerUI()) then return end
  if type(info) == "table" and not info.KTmenuExtended then
    info.KTmenuExtended = true
    local sep = rawget(_G, "MSA_DropDownMenu_AddSeparator")
    if type(sep) == "function" then pcall(sep, rawget(_G, "MSA_DROPDOWNMENU_MENU_LEVEL")) end
  end
  pcall(AddButton, L["Route Here"], function() G.RouteToQuest(questID) end)
end

-- Take its menus' signal, once, with Kaliel's Tracker loaded. True when registered.
function K.Register()
  if K.registered then return true end
  if not Loaded() then return false end
  local R = rawget(_G, "EventRegistry")
  if type(R) ~= "table" or type(R.RegisterCallback) ~= "function" then return false end
  local ok = pcall(R.RegisterCallback, R, K.SIGNAL, K.OnMenu, K)
  K.registered = ok and true or false
  return K.registered
end

if CreateFrame then
  local f = CreateFrame("Frame")
  f:RegisterEvent("PLAYER_LOGIN")
  f:RegisterEvent("ADDON_LOADED")
  local loggedIn = false
  f:SetScript("OnEvent", function(_, event, name)
    if event == "PLAYER_LOGIN" then
      loggedIn = true
    elseif name ~= K.ADDON or not loggedIn then
      return
    end
    -- (its own handlers are registered as it starts: ours a frame later, after them)
    if C_Timer and C_Timer.After then C_Timer.After(0, function() pcall(K.Register) end) else pcall(K.Register) end
  end)
end
