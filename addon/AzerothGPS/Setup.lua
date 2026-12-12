-- The first-run setup and the first route's tips (1.3.10, Kooki3z: "A one-time popup that lets users choose cards for
-- major options ... One popup for setup on initial install. Then tutorials would not be a popup, just a dialog panel
-- message where route directions go, until the player does their first route").
--
-- THE SETUP: one window (ns.Window, its corner logo), a page a choice, each a row of big cards (a picture, a title, a
-- line); the card picked is lit. Shown once to a first install only (Kooki3z, 2026-11-25: "From here on new install
-- is setup page only and updates are What's New only"), some seconds after the world is entered: due while
-- `db.setup.fresh` (set by InitDB when there was no saved data at all) and the saved stamp `db.setup.shown` is under
-- S.VERSION. The stamp is set as it opens, so a /reload meanwhile doesn't bring it back. Any time again: Options > Help's Run Setup
-- Again, or /agps setup. It opens on the player's own settings (the cards lit to what they have) and every pick is
-- applied at once (a live preview: the GPS map takes the minimap's corner at the size picked as it's clicked); Finish
-- keeps them, Skip, the X and Escape put back what was there when it opened (S.before, saved in `db.setup.before`
-- while it's open: a /reload or a crash meanwhile puts them back at the next login, S.RestoreSaved). A controller
-- (Pad.Device) moves through the cards with the D-pad, A picks, B goes back; override bindings of our own owner frame,
-- out of combat, as Pad.lua's (nothing of Blizzard's touched).
--
-- THE PICTURES: a card shows Media/Setup/<art>.tga (or .blp) when the client has the file (S.ImageKnown), else its
-- drawing of plain color boxes (S.ART). Exact size, never filtered above LINEAR: the picture is S.IMAGE_PX[cards on
-- the page] pixels (the top left of a power-of-two canvas, the rest clear, as Media's CornerLogo files; the screenshot
-- cut out of the game world with a gold glow, drawn straight on the card: no screen box behind it), shown pixel
-- for pixel on a 1440-high screen at UI scale 1 (S.REF_PPU) and at the same size in UI units on any other.
--
-- THE POPUPS (Kooki3z, 2026-11-25): one at login at most. A first install gets this setup (since 1.4.5 a guide through
-- the main options, its last page "change all of this in Options", no What's New page: item 167); a player updating gets What's New alone, once a version, never the setup. The tutorial is never
-- offered by a popup (Tutorial.lua): only Options > Help and /agps tutorial start it.
--
-- THE TIPS: until the first route is done (a trip's last stop reached, Nav's arrive hooks), a fresh install shows a
-- short tip at a time where the route's directions go (the map's route panel, on the map or detached: the same
-- place) while there's no route to show, Next / Got It and Hide Tips on it. A fresh install's only (`db.tips.due`):
-- a player who has done routes never sees them.
local _, ns = ...
local L = ns.L or setmetatable({}, { __index = function(_, k) return k end })
local Format = ns.Format or string.format

local S = {}
ns.Setup = S

S.VERSION = 1 -- the setup shown once to a first install whose `db.setup.shown` is lower
S.DELAY = 6 -- seconds after the world is entered before the setup shows
S.W, S.H = 600, 380 -- the window
S.CARD_H = 176
S.PAD_OWNER = "AzerothGPSSetupPadOwner" -- (the controller's bindings' owner: never UIParent's)
S.PAD_KEYS = { PADDUP = "up", PADDDOWN = "down", PADDLEFT = "left", PADDRIGHT = "right", PAD1 = "a", PAD2 = "b",
  PADLSHOULDER = "lb", PADRSHOULDER = "rb" }
S.TIP_OWNER = "AzerothGPS tips" -- (Nav.arriveHooks)
-- The settings the setup can change: taken as it opens, put back by Skip / closing.
S.KEYS = { "replaceMinimap", "replaceMinimapSize", "replaceMinimapSizePicked", "useWorldMap",
  "centerMapToggle", "centerMapToggleCombat", "centerMapArt", "arrowStyle",
  -- (1.4.5, item 167: the options guide's pages)
  "replaceMinimapLogo", "minimapRoute", "arrow", "arrowShown", "dirShown", "centerMapKeep", "allowSwim",
  "useClassSpells", "expertJumper", "questZoneOnly", "padControl", "hz",
  -- (item 172: the arrow's and directions' locks, the center map's page, the Quest Route page)
  "arrowLocked", "dirLocked", "centerMapSize", "centerMapAlpha", "centerMapZoom", "centerMapFade", "centerMapShape",
  "centerMapUnlocked", "questTrackedOnly", "questTurninsOnly", "questObjectivesOnly", "questLevelOrder",
  "questAutoReroute", "centerMapRotate", "volunteerRole",
  -- (1.4.11: the map's layers Minimal turns off, and the two it keeps on: S.MINIMAL_OFF)
  "layerRoute", "layerStops", "heightProfile", "floorPicker", "showAvoided", "poiTaxi", "layerDocks", "layerInstances",
  "showDungeonPaths", "layerCaves", "poiLabels", "poiPoi", "layerCityIcons", "layerCity", "layerNpcs", "layerMailboxes",
  "showCustomPins", "otherAddonPins", "showParty", "layerQuests", "layerQuestAreas", "layerHerbs", "layerOre",
  "showCrosshair" }
-- (and the character's: the leveling guides' follow switches, CharDB)
S.CHAR_KEYS = { "rxpFollow", "zygorFollow", "polestarFollow", "questifyFollow", "aprFollow", "openxpFollow", "flowupFollow", "guidelimeFollow",
  "dugiFollow", "guidePick" }
S.GUIDES = { RestedXP = "rxpFollow", Zygor = "zygorFollow", Polestar = "polestarFollow", Questify = "questifyFollow",
  AzerothPilot = "aprFollow", OpenXP = "openxpFollow", FlowUp = "flowupFollow",
  Guidelime = "guidelimeFollow", Dugi = "dugiFollow" }
S.LOW_HZ = 10 -- (the performance page's low-end PC: redraws a second)
S.SIZES = { { "small", L["Small"] }, { "medium", L["Medium"] }, { "large", L["Large"] } }

local function GPS() return ns.settings.gps end
local function DB() return ns.db end
local function InCombat() return (ns.inCombat or (InCombatLockdown and InCombatLockdown())) and true or false end
local function Call(f, script, ...)
  local fn = f and f.GetScript and f:GetScript(script)
  if fn then return pcall(fn, f, ...) end
  return false
end

---------------------------------------------------------------------------
-- The pages
---------------------------------------------------------------------------

-- A page: { id, title, key (the setting) or get() / set(v) (one made of several), cards = { { value, title, text, art,
-- enabled() } }, sizes (the minimap size row under the cards), rows (choice rows under the cards: { label, choices =
-- { { value, text } }, key or get / set, when() }), when() (false: left out), final (the last page: its text, no cards) }.
-- (1.4.5, item 167, Kooki3z 2026-12-01: "no longer have the whats new at the end but make it a complete options guide";
-- with his outline's changes: the minimap's follow-up on its own page, no map look, roads or rides pages)
local function CDB() return ns.CharDB and ns.CharDB() or nil end
function S.GuidesLoaded()
  local out = {}
  for mod, key in pairs(S.GUIDES) do
    local m = ns[mod]
    if m and m.Available then
      local ok, v = pcall(m.Available)
      if ok and v then out[#out + 1] = mod end
    end
  end
  table.sort(out)
  return out
end
-- Following a guide: any loaded one on (one guide at a time, each module's On()).
function S.GuideFollow()
  for _, mod in ipairs(S.GuidesLoaded()) do
    local m = ns[mod]
    if m.On then
      local ok, v = pcall(m.On)
      if ok and v then return true end
    end
  end
  return false
end
-- On: one loaded guide followed, picked here by the player (a guide is never on by itself since 1.4.5), the others off
-- (one guide at a time); off: all off. Which one: the character's own pick, else the one in use when the others aren't,
-- else the first in S.GUIDE_ORDER (GuidePicker.lua's GP.Default). Before 1.4.10 always the first in S.GUIDE_ORDER
-- loaded: RestedXP over Zygor with both installed (issue #1157).
S.GUIDE_ORDER = { "RestedXP", "Zygor", "Polestar", "Questify", "AzerothPilot", "OpenXP", "FlowUp", "Guidelime", "Dugi" }
function S.SetGuideFollow(v)
  local c = CDB()
  if not c then return end
  local loaded = {}
  for _, mod in ipairs(S.GuidesLoaded()) do loaded[mod] = true end
  local GP = ns.GuidePicker
  local pick = v and GP and GP.Default() or nil
  for _, mod in ipairs(S.GUIDE_ORDER) do
    if loaded[mod] then
      if v and not pick then pick = mod end
      c[S.GUIDES[mod]] = (v and mod == pick) and true or false
    end
  end
  if pick then c.guidePick = pick end
end
function S.DirMode()
  local st = GPS()
  if st.arrow == false then return "none" end
  local arrow, text = st.arrowShown ~= false, st.dirShown ~= false
  return (arrow and text) and "both" or (arrow and "arrow") or "text"
end
function S.SetDirMode(v)
  local st = GPS()
  st.arrow = v ~= "none"
  if v ~= "none" then st.arrowShown, st.dirShown = v ~= "text", v ~= "arrow" end
end
-- The first page's choice (1.4.11, Kooki3z: "rework setup popup to have a minimal, default, full suite options. Minimal
-- is game map, no change, default minimap, no directions panel or arrows. Default is GPS map on with directions. Full
-- suite asks more options but is default + minimap replace"); then: "change setup to just have Minimal and Recommended
-- with minimal the way it is now and Recommended being the way full suite is now". Minimal goes from it straight to the
-- volunteers' page and the last; Recommended walks every page after it, set to its values. Picked: applied at once, as
-- every card.
S.PRESETS = { "minimal", "recommended" }
-- The game's controller UI on: no route in the world map (as the map page's card), Minimal's in the GPS map window.
function S.WorldMapAllowed()
  return not (ns.GPS and ns.GPS.ControllerUI and ns.GPS.ControllerUI())
end
-- The settings `preset` sets: { replaceMinimap, useWorldMap, directions (S.SetDirMode) }.
-- (Kooki3z on 1.4.11's setup: "on minimal, only map layers on is route lines and the stop/destination icons": every
-- one of Map Layers' layers, GPSFrame's G.MAP_LAYERS, off but these two; their settings, kept the same as that list's)
S.MINIMAL_ON = { "layerRoute", "layerStops" }
S.MINIMAL_OFF = { "heightProfile", "floorPicker", "showAvoided", "poiTaxi", "layerDocks", "layerInstances",
  "showDungeonPaths", "layerCaves", "poiLabels", "poiPoi", "layerCityIcons", "layerCity", "layerNpcs", "layerMailboxes",
  "showCustomPins", "otherAddonPins", "layerQuests", "layerQuestAreas", "layerHerbs", "layerOre" }
-- (left as they are by Minimal, Kooki3z the same day: "keep Party members ON in Minimal")
S.MINIMAL_LEAVE = { party = "showParty" }
-- (and Options > Map's "Show the crosshair and Confirm Route button" off, Kooki3z the same day)
S.MINIMAL_ALSO_OFF = { "showCrosshair" }
-- Minimal's layers: on (only the route and the stops) or, `false`, as they were when the setup opened (S.before).
function S.SetMinimalLayers(on)
  local st = GPS()
  if on then
    for _, k in ipairs(S.MINIMAL_ON) do st[k] = true end
    for _, k in ipairs(S.MINIMAL_OFF) do st[k] = false end
    for _, k in ipairs(S.MINIMAL_ALSO_OFF) do st[k] = false end
  elseif S.before then
    for _, list in ipairs({ S.MINIMAL_ON, S.MINIMAL_OFF, S.MINIMAL_ALSO_OFF }) do
      for _, k in ipairs(list) do if S.before[k] then st[k] = S.before[k].v end end
    end
  end
  local G = ns.GPS
  if G and G.LayersChanged then pcall(G.LayersChanged) end
end
-- Whether the layers are Minimal's: the route and the stops drawn, nothing else (as the map reads them: G.LayerSet), and
-- no crosshair.
function S.MinimalLayers()
  local st = GPS()
  for _, k in ipairs(S.MINIMAL_ALSO_OFF) do if st[k] ~= false then return false end end
  local G = ns.GPS
  if not (G and G.MAP_LAYERS and G.LayerSet) then return true end
  for _, e in ipairs(G.MAP_LAYERS) do
    local want = e.id == "route" or e.id == "stops"
    if not S.MINIMAL_LEAVE[e.id] and G.LayerSet(e.id) ~= want then return false end
  end
  return true
end
function S.PresetValues(preset)
  if preset == "minimal" then return false, S.WorldMapAllowed(), "none" end
  return true, false, "both" -- (Recommended: the GPS map window and minimap, the arrow and the directions)
end
-- The preset the settings are now (Run Setup Again: the card lit as they have it), else nil.
function S.MatchPreset()
  local st = GPS()
  local rm, wm, dm = st.replaceMinimap == true, st.useWorldMap == true, S.DirMode()
  for _, p in ipairs(S.PRESETS) do
    local prm, pwm, pdm = S.PresetValues(p)
    if rm == prm and wm == pwm and dm == pdm and (p ~= "minimal" or S.MinimalLayers()) then return p end
  end
  return nil
end
-- The preset lit: the one picked, else Recommended (nothing applied until it's picked or the page is left: S.Go). A
-- player already on the game's world map whose settings are neither's: none lit, and Next changes nothing (Kooki3z:
-- Recommended by itself "only if they haven't set to use the in game map already"; S.noDefault, taken as it opens).
function S.PresetValue()
  if S.preset then return S.preset end
  if S.noDefault then return nil end
  return "recommended"
end
function S.SetPreset(preset)
  local st = GPS()
  local rm, wm, dm = S.PresetValues(preset)
  local wasWm = st.useWorldMap == true
  local was = S.preset
  S.preset = preset
  -- (Minimal: only the route and the stops on the map; another picked after it: the layers back as they were)
  if preset == "minimal" then S.SetMinimalLayers(true) elseif was == "minimal" then S.SetMinimalLayers(false) end
  st.replaceMinimap, st.useWorldMap = rm, wm
  S.SetDirMode(dm)
  -- (the world map's own switch, as its card: G.UseWorldMapPicked)
  if wasWm ~= wm and ns.GPS and ns.GPS.UseWorldMapPicked then pcall(ns.GPS.UseWorldMapPicked, wm) end
  -- (the pages after it: the detail pages with Recommended only; the step count with them)
  if S.open and not S.only then
    S.pages = S.Pages()
    S.StepText()
  end
end
function S.BuildPages()
  S.PAGES = {
    { id = "preset", title = L["Choose your setup"], get = S.PresetValue, set = S.SetPreset, cards = {
      { value = "minimal", title = L["Minimal"], art = "presetMinimal",
        text = L["Only the route and stops, in the game's world map (M). No arrow or directions."],
        -- (the game's controller UI on: no world map route, the GPS map window instead; said on the card)
        textFn = function()
          if S.WorldMapAllowed() then return nil end
          return L["Only the route and stops, in the GPS map window (controller UI on). No arrow or directions."]
        end },
      { value = "recommended", title = L["Recommended"], art = "presetRecommended",
        text = L["The GPS map window and minimap, the arrow and directions, then every option one page at a time."] } } },
    { id = "minimap", title = L["Your minimap"], key = "replaceMinimap", sizes = true, cards = {
      { value = true, title = L["GPS minimap"], art = "gpsMinimap",
        text = L["The GPS map takes the minimap's corner, with the game's icons still on it."] },
      { value = false, title = L["The game's minimap"], art = "gameMinimap",
        text = L["Keep the game's own minimap as it is."] } },
      -- (the follow-up that fits the pick, switching as it changes: Kooki3z, "When a player chooses to not replace the
      -- minimap, ask if they want route lines on this regular minimap. If they do replace their minimap with ours, ask
      -- if they want to hide the logo button")
      rows = {
        { label = L["Logo button"], key = "replaceMinimapLogo", choices = { { true, L["Show"] }, { false, L["Hide"] } },
          when = function() return GPS().replaceMinimap == true end },
        { label = L["Route on your minimap"], key = "minimapRoute",
          choices = { { true, L["Show"] }, { false, L["Don't Show"] } },
          when = function() return GPS().replaceMinimap ~= true end } } },
    { id = "map", title = L["Where the map opens"], key = "useWorldMap", cards = {
      { value = false, title = L["GPS map window"], art = "window",
        text = L["A window of its own that you can move and resize."] },
      { value = true, title = L["In the world map"], art = "worldMap",
        text = L["The GPS map shows inside the game's world map (M)."],
        -- (as Options' own: not with the game's controller UI on, GPSFrame's G.WorldMapWanted)
        enabled = function() return not (ns.GPS and ns.GPS.ControllerUI and ns.GPS.ControllerUI()) end } } },
    { id = "directions", title = L["Directions and arrow"], get = S.DirMode, set = S.SetDirMode, cards = {
      { value = "both", title = L["Arrow and directions"], art = "dirBoth",
        text = L["The arrow and the next turn's directions beside it."] },
      { value = "arrow", title = L["Arrow only"], art = "dirArrow", text = L["Just the arrow pointing the way."] },
      { value = "text", title = L["Directions only"], art = "dirText", text = L["Just the directions text, no arrow."] },
      { value = "none", title = L["Neither"], art = "dirNone", text = L["Only the map's route line."] } },
      -- (item 172, Kooki3z 2026-12-01: "a LIVE preview", an example route while there's none, the two unlocked to drag
      -- and resize while on this page with a Lock button each; locked as the page is left: S.EnterDirections)
      enter = function() S.EnterDirections() end, leave = function() S.LeaveDirections() end,
      rows = {
        { label = L["Arrow style"], choices = { { "3d", L["3D"] }, { "classic", L["Classic"] } },
          get = function() return GPS().arrowStyle or "3d" end, set = function(v) GPS().arrowStyle = v end,
          when = function() return S.DirMode() ~= "none" and S.DirMode() ~= "text" end },
        { label = L["Move them now: drag the arrow and the directions; drag the corner to resize the directions."],
          -- (item 189: says so when both are locked)
          labelFn = function()
            local st = GPS()
            if st.arrowLocked and st.dirLocked then return L["Locked: click Unlock to move them again."] end
            return L["Move them now: drag the arrow and the directions; drag the corner to resize the directions."]
          end,
          choices = {}, when = function() return S.DirMode() ~= "none" end },
        -- (item 189, Kooki3z 2026-12-01: "make these Lock/Unlock instead in case they want to move them again": each a
        -- toggle, locked in the primary look)
        { label = "", action = true, choices = { { "arrow", L["Lock Arrow"] }, { "dir", L["Lock Directions"] } },
          labelFor = function(v)
            local st = GPS()
            if v == "arrow" then return st.arrowLocked and L["Unlock Arrow"] or L["Lock Arrow"] end
            return st.dirLocked and L["Unlock Directions"] or L["Lock Directions"]
          end,
          selectedFor = function(v)
            local st = GPS()
            if v == "arrow" then return st.arrowLocked == true end
            return st.dirLocked == true
          end,
          set = function(v) S.LockPanel(v) end,
          enabled = function(v)
            local st = GPS()
            if v == "arrow" then return S.DirMode() == "both" or S.DirMode() == "arrow" end
            return S.DirMode() == "both" or S.DirMode() == "text"
          end,
          get = function() return nil end, when = function() return S.DirMode() ~= "none" end } } },
    -- (item 172: no cards; the center map set up right here, shown live while on this page: S.BuildCenterPanel)
    { id = "centerMap", title = L["The center map"], cards = {}, panel = function(f) return S.BuildCenterPanel(f) end,
      enter = function() S.EnterCenterMap() end, leave = function() S.LeaveCenterMap() end },
    { id = "swimming", title = L["Swimming"], key = "allowSwim", cards = {
      { value = true, title = L["Swim when faster"], art = "swimOn",
        text = L["Routes swim across lakes and rivers when that's quicker."] },
      { value = false, title = L["Stay on land"], art = "swimOff", text = L["Routes go round water."] } } },
    -- (item 180: the spell jumps with pictures of their own, the 1.4.0 spell jump shot, and a page of their own)
    { id = "jumping", title = L["Spell jumps"], key = "useClassSpells", cards = {
      { value = true, title = L["Use spells for big drops"], art = "spellOn",
        text = L["Slow Fall, Levitate or a racial cast at the edge, then jump: a much shorter way down."] },
      { value = false, title = L["Walk round"], art = "spellOff", text = L["Routes go round big drops."] } },
      rows = {
        { label = L["Expert jumper"], key = "expertJumper", choices = { { false, L["Off"] }, { true, L["On"] } },
          when = function() return GPS().useClassSpells ~= false end },
        -- (what it does, item 190, as Options' tooltip and FallSpells.lua's FS.ExpertJumper)
        { label = L["Any height: jump, then cast your fall spell just before you land (the directions say when)."],
          choices = {}, when = function() return GPS().useClassSpells ~= false end } } },
    { id = "guides", title = L["Leveling guides"], get = S.GuideFollow, set = S.SetGuideFollow,
      when = function() return S.GuidesLoaded()[1] ~= nil end, cards = {
      { value = true, title = L["Follow the guide"], art = "guideOn",
        text = L["Each step of your leveling guide becomes the route by itself."] },
      { value = false, title = L["Only when asked"], art = "guideOff",
        text = L["The guide's button on the map starts it when you want."] } } },
    -- (item 172: what Quest Route does and its settings, as Options > Routing has them: S.BuildQuestPanel; the
    -- controller's page taken out, "there is no harm in having controller support on")
    { id = "quests", title = L["Quest Route"], cards = {}, panel = function(f) return S.BuildQuestPanel(f) end },
    -- (item 180: no pictures here, just the choice and its text)
    { id = "performance", title = L["Performance"], noArt = true,
      get = function() return (tonumber(GPS().hz) or 20) <= S.LOW_HZ and "low" or "normal" end,
      set = function(v) GPS().hz = v == "low" and S.LOW_HZ or 20 end, cards = {
      { value = "normal", title = L["Normal"], text = L["The map redraws smoothly as you move."] },
      { value = "low", title = L["Low-end PC"],
        text = L["Fewer redraws a second: lighter on an older computer."] } } },
    -- (1.4.6, items 187/194: the data volunteers, Neither picked; what's collected said word for word, as
    -- docs/volunteers.md section 1. A player updating gets this page alone once at a login: S.VolunteerDue)
    -- (1.4.6, items 187/194: the data volunteers. A player updating gets this page alone once at a login:
    -- S.VolunteerDue. Kooki3z 2026-12-02: a radio list in place of the three cards, none picked until they choose (opt-in
    -- since 1.4.7.1), and what volunteering gives with the Copy Links, all wrapped in the window: S.BuildVolunteerPanel)
    { id = "volunteers", title = L["Help improve AzerothGPS"], noArt = true, cards = {},
      panel = function(f) return S.BuildVolunteerPanel(f) end },
    { id = "done", title = L["You're set"], final = true, cards = {},
      text = L["You can change all of this in Options, and run this setup again from Options > Help."] },
  }
end
-- The pages shown this time (a page's `when()` false: left out). The detail pages with Recommended picked only (1.4.11):
-- Minimal has the choice, the volunteers' page and the last.
S.SHORT_PAGES = { preset = true, volunteers = true, done = true }
function S.Pages()
  if not S.PAGES then S.BuildPages() end
  local full = S.PresetValue() == "recommended"
  local out = {}
  for _, p in ipairs(S.PAGES) do
    -- (S.only: the volunteers' page alone, and the last, for a player updating: S.OpenVolunteers)
    if (not p.when or p.when()) and (not S.only or p.id == S.only or p.final)
      and (S.only or full or S.SHORT_PAGES[p.id]) then
      out[#out + 1] = p
    end
  end
  return out
end

---------------------------------------------------------------------------
-- The cards' pictures: a screenshot file where the client has one, else a drawing of plain color boxes
---------------------------------------------------------------------------

S.IMAGE_DIR = "Interface\\AddOns\\AzerothGPS\\Media\\Setup\\"
-- A card's picture in pixels, by the cards on its page (2: the minimap, where the map opens; the route directions and
-- icon size pages were taken out 2026-11-19). Made from in-game screenshots by `agps setup-art` (setupart.py).
S.IMAGE_PX = { [2] = { 300, 180 }, [3] = { 300, 180 }, [4] = { 216, 130 } }
-- (1.4.5, item 167: the options guide's 3 and 4 card pages; a card's picture until Kooki3z's screenshot is in: the
-- plain screen box, S.ArtSize big)
S.REF_PPU = 1440 / 768 -- (screen pixels per UI unit the pictures are made for: ns.PixelsPerUnit, 1440 high, scale 1)
-- The picture's box on a card `w` wide with `n` on its page, in UI units (the drawing's too).
function S.ArtSize(n, w)
  local px = S.IMAGE_PX[n]
  if px then return px[1] / S.REF_PPU, px[2] / S.REF_PPU end
  local k = math.min((w - 16) / 100, 1.6)
  return 100 * k, 60 * k
end
-- Whether the client has the picture `art` (a file added since the last login hasn't: GetTextureFileID nil; anything
-- but a file's number: taken as not there, the drawing shown).
S.imageKnown = {}
function S.ImageKnown(art)
  local k = S.imageKnown[art]
  if k ~= nil then return k end
  if not S.probe then
    if not (UIParent and UIParent.CreateTexture) then return false end
    S.probe = UIParent:CreateTexture(nil, "BACKGROUND")
    S.probe:Hide()
  end
  S.probe:SetTexture(S.ImagePath(art))
  k = false
  if S.probe.GetTextureFileID then
    local ok, id = pcall(S.probe.GetTextureFileID, S.probe)
    k = (ok and type(id) == "number") and true or false
  end
  S.imageKnown[art] = k
  return k
end
-- Card art frame `a` (S.ArtSize big) showing picture `art` from its file, pixel for pixel at S.REF_PPU: the
-- picture's pixels in the top left of its power-of-two canvas. False: no file (the drawing instead).
-- (a "wn:" name: What's New's own picture, Media/WhatsNew/<name>: WN_PX big in the top left of a 512 x 512 canvas, cut to
-- the card's shape round its middle; Options' center map pictures, Kooki3z 2026-12-01: "add images from the whats new")
S.WN_DIR = "Interface\\AddOns\\AzerothGPS\\Media\\WhatsNew\\"
S.WN_PX, S.WN_CANVAS = { 512, 352 }, 512
-- (the center map's own part of What's New's pictures, its left 350 px: the 3D arrow at the right left out. Item 177,
-- Kooki3z 2026-12-01: "remove the arrow part in this, has nothing to do with this setting". Both pictures cut the same:
-- the swap doesn't jump)
S.WN_MAP_W = 350
function S.ImagePath(art)
  local wn = type(art) == "string" and art:match("^wn:(.+)$")
  return wn and (S.WN_DIR .. wn) or (S.IMAGE_DIR .. art)
end
function S.ShowImage(a, art, n)
  local px = S.IMAGE_PX[n]
  if not (px and art and S.ImageKnown(art)) then return false end
  local t = a:CreateTexture(nil, "ARTWORK")
  t:SetAllPoints()
  t:SetTexture(S.ImagePath(art))
  if art:find("^wn:") then
    local cw = S.WN_MAP_W
    local ch = cw * px[2] / px[1] -- (the card's shape, as wide as the center map)
    local y0 = (S.WN_PX[2] - ch) / 2
    t:SetTexCoord(0, cw / S.WN_CANVAS, y0 / S.WN_CANVAS, (y0 + ch) / S.WN_CANVAS)
    a.image = t
    return true
  end
  local pw, ph = 1, 1
  while pw < px[1] do pw = pw * 2 end
  while ph < px[2] do ph = ph * 2 end
  t:SetTexCoord(0, px[1] / pw, 0, px[2] / ph)
  if t.SetSnapToPixelGrid then t:SetSnapToPixelGrid(true) end
  a.image = t
  return true
end

local SCREEN = { 0.16, 0.17, 0.2, 1 }
local MAP = { 0.25, 0.42, 0.24, 1 }
local ROAD = { 0.95, 0.8, 0.25, 1 }
local DARK = { 0.03, 0.03, 0.04, 0.9 }
local FRAME = { 0.55, 0.5, 0.42, 1 }
local GAME = { 0.42, 0.45, 0.5, 1 }
local PARCH = { 0.62, 0.53, 0.36, 1 }
local WHITE = { 0.92, 0.92, 0.92, 1 }

-- a box at (x, y) from the drawing's top left, w x h, in a 100 x 60 drawing scaled to the card
local function Box(art, x, y, w, h, c)
  local t = art:CreateTexture(nil, "ARTWORK")
  local k = art.k
  t:SetPoint("TOPLEFT", art, "TOPLEFT", x * k, -y * k)
  t:SetSize(math.max(1, w * k), math.max(1, h * k))
  t:SetColorTexture(c[1], c[2], c[3], c[4] or 1)
  return t
end
S.ART = {
  gpsMinimap = function(a)
    Box(a, 72, 4, 24, 24, FRAME) Box(a, 73, 5, 22, 22, MAP)
    Box(a, 76, 15, 14, 2, ROAD) Box(a, 88, 9, 2, 8, ROAD)
  end,
  gameMinimap = function(a) Box(a, 74, 4, 22, 22, GAME) Box(a, 83, 13, 4, 4, WHITE) end,
  window = function(a)
    Box(a, 22, 8, 56, 44, FRAME) Box(a, 22, 8, 56, 5, DARK) Box(a, 24, 13, 52, 37, MAP)
    Box(a, 30, 30, 34, 2, ROAD) Box(a, 62, 20, 2, 12, ROAD)
  end,
  worldMap = function(a)
    Box(a, 4, 4, 92, 52, PARCH) Box(a, 4, 4, 92, 5, DARK) Box(a, 22, 14, 56, 36, MAP)
    Box(a, 30, 32, 34, 2, ROAD)
  end,
  -- (1.4.11, the first page's choice: the world map and the game's minimap; the map window and the GPS minimap with
  -- the arrow and the directions)
  presetMinimal = function(a)
    Box(a, 4, 4, 64, 52, PARCH) Box(a, 4, 4, 64, 5, DARK) Box(a, 14, 14, 44, 36, MAP) Box(a, 20, 32, 30, 2, ROAD)
    Box(a, 74, 4, 22, 22, GAME) Box(a, 83, 13, 4, 4, WHITE)
  end,
  presetRecommended = function(a)
    Box(a, 4, 8, 56, 44, FRAME) Box(a, 4, 8, 56, 5, DARK) Box(a, 6, 13, 52, 37, MAP)
    Box(a, 12, 30, 34, 2, ROAD) Box(a, 44, 20, 2, 12, ROAD)
    Box(a, 72, 4, 24, 24, FRAME) Box(a, 73, 5, 22, 22, MAP) Box(a, 76, 15, 14, 2, ROAD)
    Box(a, 70, 34, 26, 6, ROAD) Box(a, 66, 44, 30, 10, DARK)
  end,
}

---------------------------------------------------------------------------
-- The window
---------------------------------------------------------------------------

local function PanelButton(parent, label, onClick)
  local ok, b = pcall(CreateFrame, "Button", nil, parent, "UIPanelButtonTemplate")
  if not ok or not b then b = CreateFrame("Button", nil, parent) end
  b:SetHeight(22)
  b:SetScript("OnClick", onClick)
  function b.Label(self, text) -- (as wide as its text, longer in some languages)
    self:SetText(text)
    self:SetWidth(math.max(90, (self.GetTextWidth and self:GetTextWidth() or 0) + 24))
  end
  b:Label(label)
  return b
end
-- The setup pages' buttons, "Gold outline" (1.4.5, item 179, Kooki3z 2026-12-01, option 1 of 5 mockups): a dark fill,
-- a 1 px gold edge and gold text, square-ish; the forward one (Next / Done) and a picked toggle stronger; brighter
-- under the mouse, darker pushed, gray when off. Solid colors only (no game art); the game's font. The route panel's
-- tips keep the game's button (not a setup page).
S.GOLD = {
  normal = { fill = { 0.114, 0.098, 0.071 }, edge = { 0.788, 0.627, 0.243 }, text = { 0.953, 0.776, 0.294 } },
  primary = { fill = { 0.227, 0.180, 0.082 }, edge = { 0.953, 0.776, 0.294 }, text = { 1, 0.878, 0.541 } },
  hover = { fill = { 0.165, 0.133, 0.086 }, edge = { 0.953, 0.776, 0.294 }, text = { 1, 0.878, 0.541 } },
  off = { fill = { 0.10, 0.10, 0.10 }, edge = { 0.35, 0.35, 0.35 }, text = { 0.5, 0.5, 0.5 } },
}
S.GOLD_PUSHED = 0.75 -- (the fill this much as dark, pushed)
function S.GoldState(b)
  if b.IsEnabled and not b:IsEnabled() then return "off" end
  if b.agpsHover then return (b.agpsPrimary or b.agpsSelected) and "primary" or "hover" end
  return (b.agpsPrimary or b.agpsSelected) and "primary" or "normal"
end
function S.GoldLook(b)
  local state = S.GoldState(b)
  local c = S.GOLD[state]
  local k = b.agpsPushed and state ~= "off" and S.GOLD_PUSHED or 1
  b.agpsBg:SetColorTexture(c.fill[1] * k, c.fill[2] * k, c.fill[3] * k, 0.96)
  -- (under the mouse the edge brightens: the primary's own edge a touch whiter)
  local e = c.edge
  if b.agpsHover and state == "primary" then e = { 1, 0.88, 0.5 } end
  for _, t in ipairs(b.agpsEdge) do t:SetColorTexture(e[1], e[2], e[3], 1) end
  local fs = b.GetFontString and b:GetFontString()
  if fs and fs.SetTextColor then fs:SetTextColor(c.text[1], c.text[2], c.text[3]) end
  b.agpsGoldState = state
end
-- Button `b` (ours, or a game template's: its art taken off) in the gold style; `primary`: the forward one's look.
function S.SkinGold(b, primary)
  for _, k in ipairs({ "Left", "Middle", "Right", "LeftSeparator", "RightSeparator" }) do
    local r = b[k]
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
    b:HookScript("OnEnter", function(self) self.agpsHover = true S.GoldLook(self) end)
    b:HookScript("OnLeave", function(self) self.agpsHover, self.agpsPushed = nil, nil S.GoldLook(self) end)
    b:HookScript("OnMouseDown", function(self) self.agpsPushed = true S.GoldLook(self) end)
    b:HookScript("OnMouseUp", function(self) self.agpsPushed = nil S.GoldLook(self) end)
    for _, m in ipairs({ "SetEnabled", "Enable", "Disable" }) do
      local orig = b[m]
      if orig then
        b[m] = function(self, ...)
          orig(self, ...)
          S.GoldLook(self)
        end
      end
    end
    function b.SetSelected(self, on)
      self.agpsSelected = on and true or nil
      S.GoldLook(self)
    end
  end
  b.agpsGold = true
  b.agpsPrimary = primary and true or nil
  S.GoldLook(b)
  return b
end
local function GoldButton(parent, label, onClick, primary)
  local b = CreateFrame("Button", nil, parent)
  b:SetHeight(22)
  local fs = b:CreateFontString(nil, "ARTWORK", "GameFontNormal")
  fs:SetPoint("LEFT", 8, 0)
  fs:SetPoint("RIGHT", -8, 0)
  fs:SetJustifyH("CENTER")
  if fs.SetWordWrap then fs:SetWordWrap(false) end
  if b.SetFontString then b:SetFontString(fs) end
  b.agpsText = fs
  if not b.GetFontString or b:GetFontString() == nil then b.GetFontString = function() return fs end end
  b:SetScript("OnClick", onClick)
  function b.Label(self, text) -- (as wide as its text, longer in some languages)
    self:SetText(text)
    if fs.GetText and fs:GetText() ~= text then fs:SetText(text) end
    local w = (fs.GetStringWidth and fs:GetStringWidth()) or (self.GetTextWidth and self:GetTextWidth()) or 0
    self:SetWidth(math.max(90, w + 24))
  end
  b:Label(label)
  S.SkinGold(b, primary)
  return b
end
S.GoldButton = GoldButton -- (the same button elsewhere: Arrow.lua's Play on a flight's offer, item 218)
-- an outline of four lines round `f` (a card lit, the controller's focus)
local function Outline(parent, c, thick)
  local o = CreateFrame("Frame", nil, parent)
  o.lines = {}
  for i, p in ipairs({ { "TOPLEFT", "TOPRIGHT" }, { "BOTTOMLEFT", "BOTTOMRIGHT" }, { "TOPLEFT", "BOTTOMLEFT" },
    { "TOPRIGHT", "BOTTOMRIGHT" } }) do
    local t = o:CreateTexture(nil, "OVERLAY")
    t:SetPoint(p[1])
    t:SetPoint(p[2])
    if i <= 2 then t:SetHeight(thick) else t:SetWidth(thick) end
    t:SetColorTexture(c[1], c[2], c[3], c[4] or 1)
    o.lines[i] = t
  end
  o:Hide()
  return o
end

local function Card(parent)
  local b = CreateFrame("Button", nil, parent)
  b.bg = b:CreateTexture(nil, "BACKGROUND")
  b.bg:SetAllPoints()
  b.bg:SetColorTexture(0, 0, 0, 0.45)
  b.hover = b:CreateTexture(nil, "BORDER")
  b.hover:SetAllPoints()
  b.hover:SetColorTexture(1, 1, 1, 0.06)
  b.hover:Hide()
  b.art = CreateFrame("Frame", nil, b)
  b.art:SetPoint("TOP", 0, -8)
  b.title = b:CreateFontString(nil, "ARTWORK", "GameFontNormal")
  b.title:SetPoint("TOPLEFT", b.art, "BOTTOMLEFT", 0, -6)
  b.title:SetPoint("TOPRIGHT", b.art, "BOTTOMRIGHT", 0, -6)
  b.title:SetJustifyH("CENTER")
  b.text = b:CreateFontString(nil, "ARTWORK", "GameFontHighlightSmall")
  b.text:SetPoint("TOPLEFT", b.title, "BOTTOMLEFT", 0, -4)
  b.text:SetPoint("TOPRIGHT", b.title, "BOTTOMRIGHT", 0, -4)
  b.text:SetJustifyH("CENTER")
  b.text:SetWordWrap(true)
  b.lit = Outline(b, { 1, 0.82, 0, 1 }, 2)
  b.lit:SetAllPoints()
  b:SetScript("OnEnter", function(self) self.hover:Show() end)
  b:SetScript("OnLeave", function(self) self.hover:Hide() end)
  b:SetScript("OnClick", function(self)
    if self.agpsOn == false then return end
    S.PickCard(self.page, self.card.value)
  end)
  return b
end

function S.Window()
  if S.window then return S.window end
  local f = ns.Window("AzerothGPSSetup", S.W, S.H, L["Welcome to AzerothGPS"], "DIALOG")
  f.step = f:CreateFontString(nil, "ARTWORK", "GameFontDisableSmall")
  f.step:SetPoint("TOPLEFT", 18, f.top - 6)
  f.heading = f:CreateFontString(nil, "ARTWORK", "GameFontNormalLarge")
  f.heading:SetPoint("TOPLEFT", f.step, "BOTTOMLEFT", 0, -4)
  f.heading:SetPoint("RIGHT", f, "RIGHT", -18, 0)
  f.heading:SetJustifyH("LEFT")
  f.cards = {}
  f.sizeLabel = f:CreateFontString(nil, "ARTWORK", "GameFontHighlight")
  f.sizes = {}
  for i, s in ipairs(S.SIZES) do
    local b = GoldButton(f, s[2], function() S.Pick("replaceMinimapSize", s[1]) end)
    b.value = s[1]
    b.lit = Outline(b, { 1, 0.82, 0, 0 }, 2) -- (the picked one: its primary look, S.MarkPicked; this the state)
    b.lit:SetPoint("TOPLEFT", -2, 2)
    b.lit:SetPoint("BOTTOMRIGHT", 2, -2)
    f.sizes[i] = b
  end
  f.rows = {} -- (the pages' choice rows, item 167: a label and its buttons; S.LayRows)
  f.finalText = f:CreateFontString(nil, "ARTWORK", "GameFontHighlight")
  f.finalText:SetPoint("TOPLEFT", f, "TOPLEFT", 18, f.top - 60)
  f.finalText:SetPoint("RIGHT", f, "RIGHT", -18, 0)
  f.finalText:SetJustifyH("LEFT")
  f.finalText:SetWordWrap(true)
  f.skip = GoldButton(f, L["Skip"], function() S.Close(false) end)
  f.back = GoldButton(f, L["Back"], function() S.Go(-1) end)
  f.next = GoldButton(f, L["Next"], function() S.Go(1) end, true) -- (the forward one: Next, Done)
  f.skip:SetPoint("BOTTOMLEFT", 16, 14)
  f.next:SetPoint("BOTTOMRIGHT", -16, 14)
  f.back:SetPoint("RIGHT", f.next, "LEFT", -6, 0)
  f.hint = f:CreateFontString(nil, "ARTWORK", "GameFontDisableSmall")
  f.hint:SetPoint("BOTTOM", 0, 40)
  f.focus = Outline(f, { 1, 1, 1, 0.9 }, 1)
  -- (closed any other way than Finish, the X and Escape too: what it found put back)
  f:SetScript("OnHide", function()
    if S.open then S.Close(false) end
  end)
  f:HookScript("OnShow", function() S.PadApply() end)
  S.window = f
  return f
end

-- The page `i` laid out: its cards in a row, the size row under the minimap's.
function S.ShowPage(i)
  local f = S.Window()
  local pages = S.pages
  i = math.max(1, math.min(#pages, i))
  -- (item 172: a page's own leave() as another is shown: the directions locked, the center map as it was)
  S.LeavePage()
  S.at = i
  local page = pages[i]
  f.heading:SetText(page.title)
  -- (the last step's button says Done, set first; every other page's widgets hidden before this one's are laid out:
  -- item 64, Kooki3z on 1173b42f, step 3 of 3 with step 2's cards and the focus box over it and "Next")
  f.back:SetEnabled(i > 1)
  S.StepText()
  f.focus:Hide()
  for _, b in ipairs(f.cards) do b:Hide() end
  local n = #page.cards
  local x0, gap = 18, 12
  local w = n > 0 and math.floor((S.W - 2 * x0 - (n - 1) * gap) / n) or 0
  for ci = 1, math.max(n, #f.cards) do
    local b = f.cards[ci]
    if ci <= n then
      b = b or Card(f)
      f.cards[ci] = b
      local card = page.cards[ci]
      b.page, b.card = page, card
      b:ClearAllPoints()
      b:SetPoint("TOPLEFT", f, "TOPLEFT", x0 + (ci - 1) * (w + gap), f.top - 50)
      b:SetSize(w, S.CARD_H)
      -- the picture: made again for the page (its file, else the drawing: 100 x 60 scaled to the box)
      if b.drawn ~= card and page.noArt then
        -- (a card with no picture: its title at the top, item 180's Performance)
        if b.art then b.art:Hide() end
        b.art = CreateFrame("Frame", nil, b)
        b.art:SetSize(w - 16, 1)
        b.art:SetPoint("TOP", 0, -8)
        b.title:ClearAllPoints()
        b.title:SetPoint("TOPLEFT", b.art, "BOTTOMLEFT", -4, -6)
        b.title:SetPoint("TOPRIGHT", b.art, "BOTTOMRIGHT", 4, -6)
        b.drawn = card
      elseif b.drawn ~= card then
        local old = b.art
        if old then old:Hide() end
        b.art = CreateFrame("Frame", nil, b)
        local aw, ah = S.ArtSize(n, w)
        b.art.k = aw / 100
        b.art:SetSize(aw, ah)
        b.art:SetPoint("TOP", 0, -8)
        local bg = b.art:CreateTexture(nil, "BACKGROUND")
        bg:SetAllPoints()
        bg:SetColorTexture(SCREEN[1], SCREEN[2], SCREEN[3], SCREEN[4])
        b.art.screen = bg
        -- (a picture is cut out with a glow round it: on the card's own background, no screen box behind it)
        if S.ShowImage(b.art, card.art, n) then bg:Hide() elseif S.ART[card.art] then S.ART[card.art](b.art) end
        b.title:ClearAllPoints()
        b.title:SetPoint("TOPLEFT", b.art, "BOTTOMLEFT", -4, -6)
        b.title:SetPoint("TOPRIGHT", b.art, "BOTTOMRIGHT", 4, -6)
        b.drawn = card
      end
      b.title:SetText(card.title)
      b.text:SetText(card.textFn and card.textFn() or card.text)
      b.agpsOn = not card.enabled or card.enabled() and true or false
      b:SetAlpha(b.agpsOn and 1 or 0.4)
      b:Show()
    elseif b then
      b:Hide()
    end
  end
  f.sizeLabel:ClearAllPoints()
  f.sizeLabel:SetPoint("TOPLEFT", f, "TOPLEFT", x0, f.top - 50 - S.CARD_H - 16)
  f.sizeLabel:SetText(L["Minimap size"])
  local prev
  for _, b in ipairs(f.sizes) do
    b:ClearAllPoints()
    if prev then b:SetPoint("LEFT", prev, "RIGHT", 6, 0) else b:SetPoint("LEFT", f.sizeLabel, "RIGHT", 12, 0) end
    prev = b
  end
  S.LayRows(page)
  f.finalText:SetText(page.final and page.text or "")
  f.finalText:SetShown(page.final and true or false)
  -- (item 172: a page of its own controls in place of the cards, made once: page.panel(f))
  f.panels = f.panels or {}
  for id, pn in pairs(f.panels) do if id ~= page.id then pn:Hide() end end
  if page.panel then
    local pn = f.panels[page.id]
    if not pn then
      pn = page.panel(f)
      pn:SetPoint("TOPLEFT", f, "TOPLEFT", 18, f.top - 44)
      f.panels[page.id] = pn
    end
    pn:Show()
  end
  if page.enter then
    local ok, err = pcall(page.enter)
    if not ok and ns.GPS and ns.GPS.LogError then ns.GPS.LogError("setup page " .. tostring(page.id), err) end
  end
  S.entered = page
  S.Refresh()
  S.FocusFirst()
end
-- "Step 2 of 12" and Next / Done, as the page list is now (it changes with the first page's choice, S.SetPreset).
function S.StepText()
  local f, pages, i = S.window, S.pages, S.at
  if not (f and pages and i) then return end
  f.step:SetText(Format(L["Step %d of %d"], i, #pages))
  f.next:Label(i == #pages and L["Done"] or L["Next"])
end
-- The page shown left (another shown, or the setup closed): its leave(), once.
function S.LeavePage()
  local page = S.entered
  S.entered = nil
  if page and page.leave then
    local ok, err = pcall(page.leave)
    if not ok and ns.GPS and ns.GPS.LogError then ns.GPS.LogError("setup page " .. tostring(page.id), err) end
  end
end
-- A page's choice rows (item 167) under its cards (and the minimap's size row): a label, its buttons, each lit when
-- its value is the setting's; shown as their `when()` says (S.Refresh: the minimap's follow-up switches as it's picked).
S.ROW_H = 28
local function RowButton(f, row, i)
  local b = row.buttons[i]
  if b then return b end
  b = GoldButton(row, "", function(self) S.PickRow(self.spec, self.value) end)
  b.lit = Outline(b, { 1, 0.82, 0, 0 }, 2) -- (the picked one: its primary look; this the state)
  b.lit:SetPoint("TOPLEFT", -2, 2)
  b.lit:SetPoint("BOTTOMRIGHT", 2, -2)
  row.buttons[i] = b
  return b
end
function S.LayRows(page)
  local f = S.window
  local specs = page.rows or {}
  for ri = 1, math.max(#specs, #f.rows) do
    local row = f.rows[ri]
    local spec = specs[ri]
    if spec then
      if not row then
        row = CreateFrame("Frame", nil, f)
        row:SetSize(S.W - 36, S.ROW_H)
        row.label = row:CreateFontString(nil, "ARTWORK", "GameFontHighlight")
        row.label:SetPoint("LEFT", 0, 0)
        row.buttons = {}
        f.rows[ri] = row
      end
      row.spec = spec
      -- (a row with no buttons: a line of help, smaller; item 172)
      row.label:SetFontObject(#spec.choices == 0 and "GameFontHighlightSmall" or "GameFontHighlight")
      -- (a line of help wraps in the window's width, its row as tall as its lines; Kooki3z 2026-12-02's volunteers'
      -- page has several)
      if #spec.choices == 0 then
        row.label:SetWidth(S.W - 40)
        row.label:SetJustifyH("LEFT")
        if row.label.SetWordWrap then row.label:SetWordWrap(true) end
      else
        row.label:SetWidth(0)
      end
      row.label:SetText(spec.label)
      local th = #spec.choices == 0 and row.label.GetStringHeight and row.label:GetStringHeight() or 0
      row:SetHeight(math.max(S.ROW_H, (tonumber(th) or 0) + 8))
      local prev
      for bi = 1, math.max(#spec.choices, #row.buttons) do
        local c = spec.choices[bi]
        local b = row.buttons[bi]
        if c then
          b = RowButton(f, row, bi)
          b.spec, b.value = spec, c[1]
          b:Label(c[2])
          b:ClearAllPoints()
          if prev then b:SetPoint("LEFT", prev, "RIGHT", 6, 0) else b:SetPoint("LEFT", row.label, "RIGHT", 12, 0) end
          prev = b
          b:Show()
        elseif b then
          b:Hide()
        end
      end
    elseif row then
      row:Hide()
      row.spec = nil
    end
  end
end
-- A row's value: its setting's, or its own get().
function S.RowValue(spec)
  if spec.get then return spec.get() end
  local v = GPS()[spec.key]
  if v == nil and ns.DEFAULTS and ns.DEFAULTS.gps then v = ns.DEFAULTS.gps[spec.key] end
  return v
end
function S.PickRow(spec, value)
  if not S.open then return false end
  if spec.set then spec.set(value) else GPS()[spec.key] = value end
  S.ApplyAll()
  S.Refresh()
  return true
end
-- A page's value: its setting's (S.Value), or its own get() (one made of several settings).
function S.PageValue(page)
  if page.get then return page.get() end
  return S.Value(page.key)
end
function S.PickCard(page, value)
  if page.set then
    if not S.open then return false end
    page.set(value)
    S.ApplyAll()
    S.Refresh()
    return true
  end
  return S.Pick(page.key, value)
end

-- The cards lit by the settings now, the size row shown with the GPS minimap picked.
function S.Refresh()
  local f, page = S.window, S.pages and S.pages[S.at]
  if not (f and page) then return end
  local st = GPS()
  for _, b in ipairs(f.cards) do
    if b:IsShown() then
      local on = b.page == page and S.PageValue(page) == b.card.value
      b.lit:SetShown(on)
      b.title:SetTextColor(on and 1 or 0.85, on and 0.82 or 0.85, on and 0 or 0.85)
    end
  end
  local sizes = page.sizes and st.replaceMinimap == true
  f.sizeLabel:SetShown(sizes and true or false)
  local cur = st.replaceMinimapSize or "small"
  for _, b in ipairs(f.sizes) do
    b:SetShown(sizes and true or false)
    b.lit:SetShown(sizes and b.value == cur or false)
    if b.SetSelected then b:SetSelected(b.lit:IsShown()) end
  end
  -- (the choice rows shown as their when() says, stacked under the cards and the size row; the window as tall as they
  -- need)
  local y = f.top - 50 - S.CARD_H - 16 - (sizes and S.ROW_H or 0)
  local shown, extra = 0, 0
  for _, row in ipairs(f.rows) do
    local spec = row.spec
    local on = spec ~= nil and (not spec.when or spec.when()) and true or false
    row:SetShown(on)
    if on then
      row:ClearAllPoints()
      row:SetPoint("TOPLEFT", f, "TOPLEFT", 18, y)
      y = y - (row:GetHeight() or S.ROW_H)
      shown = shown + 1
      extra = extra + math.max(0, (row:GetHeight() or S.ROW_H) - S.ROW_H)
      local v = S.RowValue(spec)
      if spec.labelFn then row.label:SetText(spec.labelFn()) end
      for _, b in ipairs(row.buttons) do
        if b:IsShown() then
          if spec.labelFor then b:Label(spec.labelFor(b.value)) end
          b.lit:SetShown(not spec.action and b.value == v)
          if b.SetSelected then b:SetSelected(b.lit:IsShown() or (spec.selectedFor and spec.selectedFor(b.value)) or false) end
          local en = not spec.enabled or spec.enabled(b.value)
          b.agpsOn = en and true or false
          b:SetEnabled(en and true or false)
        end
      end
    end
  end
  f:SetHeight(S.H + math.max(0, shown + (sizes and 1 or 0) - 1) * S.ROW_H + extra)
  local pn = page.panel and f.panels and f.panels[page.id]
  if pn then
    if pn.Sync then pn.Sync() end
    f:SetHeight(math.max(S.H, -f.top + 44 + pn:GetHeight() + 16 + 22 + 14 + 8))
  end
  f.hint:SetText(S.padBound and Format(L["%s: Move   %s: Pick   %s: Back"], L["D-pad"], ns.Pad.KeyLabel("PAD1"),
    ns.Pad.KeyLabel("PAD2")) or "")
end

-- A setting as the setup reads it (its default where unset: Core's DEFAULTS).
function S.Value(key)
  local v = GPS()[key]
  if v == nil and ns.DEFAULTS and ns.DEFAULTS.gps then v = ns.DEFAULTS.gps[key] end
  if key == "replaceMinimapSize" then return v or "small" end
  return v == true
end

-- A card picked: applied at once (the live preview).
function S.Pick(key, value)
  if not S.open then return false end
  local was = GPS()[key]
  GPS()[key] = value
  -- (a size picked: the player's from now on, also under another UI's minimap, GPSFrame's G.SquareFitSide)
  if key == "replaceMinimapSize" then GPS().replaceMinimapSizePicked = true end
  S.ApplyAll()
  -- (the world map card: the No Map switch, GPSFrame's G.UseWorldMapPicked)
  if key == "useWorldMap" and (was == true) ~= (value == true) and ns.GPS and ns.GPS.UseWorldMapPicked then
    ns.GPS.UseWorldMapPicked(value == true)
  end
  S.Refresh()
  return true
end
function S.ApplyAll()
  local O = ns.Options
  if O and O.Apply then pcall(O.Apply) elseif ns.GPS and ns.GPS.ApplySettings then pcall(ns.GPS.ApplySettings) end
  if ns.Pad and ns.Pad.Apply then pcall(ns.Pad.Apply) end
  if ns.Volunteers and ns.Volunteers.Refresh then pcall(ns.Volunteers.Refresh) end
end

-- Open it (Options' Run Setup Again, /agps setup, once by itself). Not in combat (the minimap can't be moved then).
function S.Open()
  if S.open then
    S.window:Raise()
    return true
  end
  if InCombat() then
    ns.Print(L["The setup can't open in combat. Try again after the fight."])
    return false
  end
  if ns.Tutorial and ns.Tutorial.run then
    ns.Print(L["The setup can't open while the tutorial runs."])
    return false
  end
  local st = GPS()
  S.before = {}
  for _, k in ipairs(S.KEYS) do S.before[k] = { v = st[k] } end
  local c = CDB()
  S.beforeChar = {}
  for _, k in ipairs(S.CHAR_KEYS) do S.beforeChar[k] = { v = c and c[k] } end
  local db = DB()
  if db and db.setup then
    db.setup.shown = math.max(tonumber(db.setup.shown) or 0, S.VERSION) -- (not by itself again, a /reload or not)
    db.setup.before = S.before -- (put back at the next login if it's never closed: S.RestoreSaved)
  end
  -- (a first install has nothing new to read: What's New never shown on its own for this version, WhatsNew.lua)
  if db and ns.WhatsNew then db.whatsNewSeen = ns.WhatsNew.VERSION end
  -- (the first page's card lit as the settings are: Run Setup Again on a player's own; none of them, Recommended lit)
  S.preset = not S.only and S.MatchPreset() or nil
  S.noDefault = not S.only and not S.preset and GPS().useWorldMap == true or nil
  S.pages = S.Pages()
  S.open = true
  local f = S.Window()
  -- (Options shut: its own controller bindings and its window aren't over the setup)
  local ow = rawget(_G, "AzerothGPSOptions")
  if ow and ow:IsShown() then ow:Hide() end
  f:ClearAllPoints()
  f:SetPoint("CENTER", 0, 60)
  S.ShowPage(1)
  f:Show()
  f:Raise()
  S.PadApply()
  S.FocusFirst()
  return true
end
-- Shut it: kept (Finish) or put back as it was (Skip, the X, Escape). Never shown by itself again either way.
function S.Close(keep)
  if not S.open then return false end
  S.LeavePage()
  S.open = false
  S.preset, S.noDefault = nil, nil
  if not keep and S.before then
    local st = GPS()
    local W = ns.WhatsNew
    for k, was in pairs(S.before) do
      local changed = st[k] ~= was.v
      st[k] = was.v
      if changed and W and W.Applied then W.Applied(k) end -- (the grids on or off again, rerouted: WhatsNew.lua)
    end
    local G = ns.GPS
    if G and G.LayersChanged then pcall(G.LayersChanged) end -- (the map's layers as they were: Minimal's put back)
    local c = CDB()
    if c and S.beforeChar then
      for k, was in pairs(S.beforeChar) do c[k] = was.v end
    end
  end
  S.before, S.beforeChar = nil, nil
  local db = DB()
  if db then db.volunteerAsked = true end -- (the volunteers' page seen: never asked by itself again)
  if S.only then
    S.only = nil
    S.PAGES = nil
    -- (closed: nothing to put back at the next login. Left saved, S.RestoreSaved undid a pick made on the page alone)
    if db and db.setup then db.setup.before = nil end
    S.ApplyAll()
    if S.window and S.window:IsShown() then S.window:Hide() end
    S.PadApply()
    return true
  end
  if db and db.setup then
    db.setup.shown = math.max(tonumber(db.setup.shown) or 0, S.VERSION)
    db.setup.done = ns.VERSION or true
    db.setup.before = nil
  end
  S.ApplyAll()
  if S.window and S.window:IsShown() then S.window:Hide() end
  S.PadApply()
  if keep then ns.Print(L["Setup done. Options > Help runs it again any time."]) end
  return true
end
-- At login (InitDB), before anything is applied: a setup left open by a /reload or a crash has its live preview
-- saved over the player's settings; put back what they had.
function S.RestoreSaved(db)
  local su = db and db.setup
  local before = su and su.before
  if type(before) ~= "table" then return false end
  su.before = nil
  local st = db.settings and db.settings.gps
  if type(st) ~= "table" then return false end
  for _, k in ipairs(S.KEYS) do
    local was = before[k]
    if type(was) == "table" then st[k] = was.v end
  end
  return true
end
function S.Go(dir)
  if not S.open then return false end
  -- (left forward with no card picked on the first page: the one lit, Recommended, is what's set)
  local page = S.pages[S.at or 1]
  if dir > 0 and page and page.id == "preset" and not S.preset and S.PresetValue() then S.SetPreset(S.PresetValue()) end
  local i = (S.at or 1) + dir
  if i > #S.pages then return S.Close(true) end
  if i < 1 then return false end
  S.ShowPage(i)
  return true
end
function S.Shown() return (S.open and S.window and S.window:IsShown()) and true or false end

-- Once, a first install's only (`fresh`; the stamp under S.VERSION), some seconds after the world is entered, out of
-- combat (else when the fight ends). A player updating never gets it by itself (What's New instead).
function S.Due()
  local db = DB()
  local su = db and db.setup
  return (su and su.fresh and (tonumber(su.shown) or 0) < S.VERSION) and true or false
end
function S.MaybeShow()
  if not S.Due() or S.open then return false end
  if InCombat() or (ns.Tutorial and ns.Tutorial.run) then
    S.waiting = true
    return false
  end
  S.waiting = nil
  return S.Open()
end
-- The volunteers' page alone (1.4.6, item 194, Kooki3z: "the prompt once at login, ever (never again once seen or
-- answered; changeable in Options)"): a player who had AzerothGPS before, never asked yet, at a login with no other
-- popup (no setup, no What's New: one popup at a login at most).
function S.VolunteerDue()
  local db = DB()
  if not db or db.volunteerAsked or S.Due() then return false end
  local W = ns.WhatsNew
  if W and W.Due and W.Due() then return false end
  return true
end
function S.OpenVolunteers()
  if S.open then return false end
  S.only, S.PAGES = "volunteers", nil
  local db = DB()
  if db then db.volunteerAsked = true end -- (as it opens: a /reload meanwhile doesn't bring it back)
  local ok = S.Open()
  if not ok then S.only, S.PAGES = nil, nil end
  return ok
end
function S.OnEnteringWorld(_initial, reloading)
  -- (decided at the session's first entering only, and never at a /reload: a login's, with What's New not shown)
  local first = not S.enteredOnce and not reloading
  S.enteredOnce = true
  if first and not S.asked and S.VolunteerDue() and C_Timer and C_Timer.After then
    S.asked = true
    C_Timer.After(S.DELAY, function()
      if not InCombat() and S.VolunteerDue() then pcall(S.OpenVolunteers) end
    end)
    return
  end
  if S.asked or not S.Due() or not (C_Timer and C_Timer.After) then return end
  S.asked = true
  C_Timer.After(S.DELAY, function() pcall(S.MaybeShow) end)
end


---------------------------------------------------------------------------
-- Item 172 (Kooki3z 2026-12-01, after his look at steps 3, 4 and 6): the directions page live with an example route,
-- the center map set up on its own page and shown while there, the Quest Route page
---------------------------------------------------------------------------

-- The directions page: the arrow and the directions shown as picked (S.ApplyAll at each pick); with no route, one to
-- the nearest flight master (else innkeeper) as an example, taken away as the page is left if it's still the only
-- one; both unlocked to drag and resize while here (Arrow.lua shows them with no route then: A.Placing).
S.EXAMPLE_KINDS = { "flight master", "innkeeper" }
function S.OnDirections()
  local page = S.open and S.pages and S.pages[S.at]
  return page ~= nil and page.id == "directions"
end
function S.EnterDirections()
  local st, N, G = GPS(), ns.Nav, ns.GPS
  S.example = nil
  if N and #N.stops == 0 and G and G.QuickFindNearest then
    for _, kind in ipairs(S.EXAMPLE_KINDS) do
      local e = G.QuickFindNearest(kind)
      if e and e.x and e.cont then
        N.SetStops({ { x = e.x, y = e.y, z = e.z, cont = e.cont, name = e.name or kind } }, false, true)
        S.example = N.stops[1]
        break
      end
    end
  end
  st.arrowLocked, st.dirLocked = false, false
  S.ApplyAll()
end
function S.LeaveDirections()
  local st, N = GPS(), ns.Nav
  st.arrowLocked, st.dirLocked = true, true
  if S.example and N and #N.stops == 1 and N.stops[1] == S.example then N.Clear() end
  S.example = nil
  S.ApplyAll()
end
-- (a toggle since item 189: locked, unlocked again)
function S.LockPanel(which)
  local st = GPS()
  if which == "arrow" then st.arrowLocked = not st.arrowLocked else st.dirLocked = not st.dirLocked end
end

-- Small controls of the setup's own pages: a check box, a slider, each with Sync().
local function PCheck(parent, label, tip, get, set, enabled)
  local cb = CreateFrame("CheckButton", nil, parent, "UICheckButtonTemplate")
  cb:SetSize(24, 24)
  cb.label = cb:CreateFontString(nil, "ARTWORK", "GameFontHighlight")
  cb.label:SetPoint("LEFT", cb, "RIGHT", 2, 0)
  cb.label:SetText(label)
  cb:SetScript("OnClick", function(self)
    if self.agpsOn == false then return end
    set(self:GetChecked() and true or false)
    S.ApplyAll()
    S.Refresh()
  end)
  if tip then
    cb:SetScript("OnEnter", function(self)
      GameTooltip:SetOwner(self, "ANCHOR_RIGHT")
      GameTooltip:SetText(label, 1, 1, 1)
      GameTooltip:AddLine(tip, nil, nil, nil, true)
      GameTooltip:Show()
    end)
    cb:SetScript("OnLeave", GameTooltip_Hide)
  end
  cb.Sync = function()
    cb:SetChecked(get() and true or false)
    local on = not enabled or enabled()
    cb.agpsOn = on and true or false
    cb:SetEnabled(on and true or false)
    cb.label:SetFontObject(on and "GameFontHighlight" or "GameFontDisable")
  end
  return cb
end
local function PSlider(parent, label, lo, hi, step, fmt, get, set)
  local h = CreateFrame("Frame", nil, parent)
  h:SetSize(250, 40)
  h.title = h:CreateFontString(nil, "ARTWORK", "GameFontNormalSmall")
  h.title:SetPoint("TOPLEFT")
  h.title:SetText(label)
  h.valueText = h:CreateFontString(nil, "ARTWORK", "GameFontHighlightSmall")
  h.valueText:SetPoint("TOPRIGHT")
  local sl = CreateFrame("Slider", nil, h, "BackdropTemplate")
  sl:SetOrientation("HORIZONTAL")
  sl:SetPoint("TOPLEFT", 0, -16)
  sl:SetPoint("TOPRIGHT", 0, -16)
  sl:SetHeight(16)
  if sl.SetBackdrop then
    sl:SetBackdrop({ bgFile = "Interface\\Buttons\\UI-SliderBar-Background",
      edgeFile = "Interface\\Buttons\\UI-SliderBar-Border", tile = true, tileSize = 8, edgeSize = 8,
      insets = { left = 3, right = 3, top = 6, bottom = 6 } })
  end
  sl:SetThumbTexture("Interface\\Buttons\\UI-SliderBar-Button-Horizontal")
  sl:SetMinMaxValues(lo, hi)
  sl:SetValueStep(step)
  if sl.SetObeyStepOnDrag then sl:SetObeyStepOnDrag(true) end
  h.slider = sl
  local syncing = false
  sl:SetScript("OnValueChanged", function(_, v)
    v = math.floor(v / step + 0.5) * step
    h.valueText:SetText(fmt(v))
    if syncing then return end
    set(v)
    S.ApplyAll()
  end)
  h.Sync = function()
    syncing = true
    local v = get()
    sl:SetValue(v)
    h.valueText:SetText(fmt(v))
    syncing = false
  end
  return h
end
local function Para(parent, text, font, w)
  local t = parent:CreateFontString(nil, "ARTWORK", font or "GameFontHighlightSmall")
  t:SetWidth(w or (S.W - 36))
  t:SetJustifyH("LEFT")
  if t.SetWordWrap then t:SetWordWrap(true) end
  t:SetText(text)
  return t
end

-- The volunteers' page (Kooki3z 2026-12-02): the three roles as a radio list, each its name and a line under it (as
-- Options' list), then what volunteering gives, where a Collector sends its data with a Copy Link each (Options'
-- O.VolunteerLinks, O.CopyLink: the copy window, as the game can't open links), and what's collected. Every line wraps
-- within the panel (S.W - 36 wide), the panel as tall as its lines; the window grows to it (S.Refresh).
S.VOLUNTEER_ROLES = { "none", "scanner", "collector" }
function S.VolunteerChoices()
  return {
    none = { L["Neither"], L["Nothing is scanned, sent or kept."] },
    scanner = { L["Scanner"], L["Notes the NPCs and places you see and hands them to a Collector nearby, in game."] },
    collector = { L["Collector"], L["Also keeps nearby Scanners' notes, to send to us from the website or the Collector app."] },
  }
end
-- A role picked (here or in Options): the player's own choice from now on (Core's 1.4.7.1 move to Neither leaves it be).
function S.PickVolunteer(role)
  GPS().volunteerRole = role
  local db = DB()
  if db then db.volunteerPicked = true end
  S.ApplyAll()
  S.Refresh()
  return true
end
function S.BuildVolunteerPanel(f)
  local W = S.W - 36
  local pn = CreateFrame("Frame", nil, f)
  pn:SetSize(W, 300)
  pn.focusRows, pn.radios, pn.texts = {}, {}, {}
  local choices = S.VolunteerChoices()
  local lines = {} -- (top to bottom: { region, gap above })
  for _, role in ipairs(S.VOLUNTEER_ROLES) do
    local b = CreateFrame("Button", nil, pn)
    b:SetSize(W, 34)
    b.role = role
    b.dot = CreateFrame("CheckButton", nil, b, "UIRadioButtonTemplate")
    b.dot:SetPoint("TOPLEFT", 0, -2)
    b.dot:EnableMouse(false)
    b.name = b:CreateFontString(nil, "ARTWORK", "GameFontNormal")
    b.name:SetPoint("TOPLEFT", 24, -2)
    b.name:SetText(choices[role][1])
    b.desc = b:CreateFontString(nil, "ARTWORK", "GameFontHighlightSmall")
    b.desc:SetPoint("TOPLEFT", b.name, "BOTTOMLEFT", 0, -2)
    b.desc:SetWidth(W - 24)
    b.desc:SetJustifyH("LEFT")
    if b.desc.SetWordWrap then b.desc:SetWordWrap(true) end
    b.desc:SetText(choices[role][2])
    pn.texts[#pn.texts + 1] = b.desc
    b:SetScript("OnClick", function(self) S.PickVolunteer(self.role) end)
    pn.radios[#pn.radios + 1] = b
    pn.focusRows[#pn.focusRows + 1] = { b }
    lines[#lines + 1] = { b, #lines == 0 and 0 or 2 }
  end
  local function Text(text, gap)
    local t = Para(pn, text, nil, W)
    pn.texts[#pn.texts + 1] = t
    lines[#lines + 1] = { t, gap }
    return t
  end
  Text(L["As a Scanner or Collector you can report problems right in the game: the map menu's \"?\" Report a Problem button sends us debug information about the exact issue you're seeing, to help improve AzerothGPS for everyone."], 10)
  Text(L["Collectors send their collected data by uploading their saved file on our website, or with the AzerothGPS Collector app, which sends it by itself:"], 6)
  local O = ns.Options
  local copies = {}
  for _, link in ipairs(O and O.VolunteerLinks and O.VolunteerLinks() or {}) do
    local row = CreateFrame("Frame", nil, pn)
    row:SetSize(W, 26)
    row.label = row:CreateFontString(nil, "ARTWORK", "GameFontHighlightSmall")
    row.label:SetPoint("LEFT", 12, 0)
    row.label:SetText(link.label .. ": |cffffd100" .. link.short .. "|r")
    local copy = GoldButton(row, L["Copy Link"], function() if O.CopyLink then O.CopyLink(link.url) end end)
    copy:SetPoint("RIGHT", 0, 0)
    copy.link = link
    copies[#copies + 1] = copy
    pn["copy_" .. link.id] = copy
    lines[#lines + 1] = { row, 2 }
  end
  if copies[1] then pn.focusRows[#pn.focusRows + 1] = copies end
  Text(L["Collected: the NPCs you see (rares and bosses too), crafting stations, mailboxes, meeting stones, portals and where they take you, and spots where your route suddenly turned back: what, where and when, and what an NPC's windows show when you open them. Never players, chat, your names, guild, realm, your items or finds."], 8)
  Text(L["Nothing is scanned or sent unless you pick Scanner or Collector. Change it any time in Options > General."], 6)
  -- (stacked, each under the one before; the panel as tall as they are, measured as they wrap)
  local function Lay()
    local y = 0
    for _, l in ipairs(lines) do
      local r, gap = l[1], l[2]
      y = y + gap
      r:ClearAllPoints()
      r:SetPoint("TOPLEFT", pn, "TOPLEFT", 0, -y)
      if r.desc then
        local h = r.desc.GetStringHeight and tonumber(r.desc:GetStringHeight()) or 12
        r:SetHeight(math.max(30, 18 + (h or 12)))
      end
      local h = r.GetStringHeight and tonumber(r:GetStringHeight()) or r:GetHeight()
      y = y + (h or 12)
    end
    pn:SetHeight(y + 4)
  end
  pn.Sync = function()
    local role = ns.Volunteers and ns.Volunteers.Role() or GPS().volunteerRole or "none"
    -- (1.4.7.1, opt-in: the page asks; nothing is picked on it until the player picks, db.volunteerPicked)
    local db = DB()
    if not (db and db.volunteerPicked) then role = nil end
    for _, b in ipairs(pn.radios) do
      local on = b.role == role
      b.dot:SetChecked(on)
      b.name:SetTextColor(on and 1 or 0.85, on and 0.82 or 0.85, on and 0 or 0.85)
    end
    Lay()
  end
  pn.Picked = function() -- (the radio of the role on: the controller's focus as the page opens, S.FocusFirst)
    for _, b in ipairs(pn.radios) do if b.dot:GetChecked() then return b end end
  end
  pn.Sync()
  return pn
end

-- The center map's page: the tap-to-toggle box and how the key works, Hide when combat starts, its key; beside them
-- all of its look (shape, size, opacity, zoom, edge fade), faint map art, and Unlock to move or resize it with Lock.
-- It's shown (Keep) while on this page so each change is seen; as it was, and locked, when the page is left.
function S.EnterCenterMap()
  local st = GPS()
  S.centerKeepWas = { v = st.centerMapKeep }
  st.centerMapKeep = true
  S.ApplyAll()
  local G = ns.GPS
  if G and G.SyncCenterMap then pcall(G.SyncCenterMap) end
end
function S.LeaveCenterMap()
  local st = GPS()
  if S.centerKeepWas then st.centerMapKeep = S.centerKeepWas.v end
  S.centerKeepWas = nil
  st.centerMapUnlocked = false
  S.ApplyAll()
  local G = ns.GPS
  if G and G.SyncCenterMap then pcall(G.SyncCenterMap) end
end
function S.BuildCenterPanel(f)
  local pn = CreateFrame("Frame", nil, f)
  pn:SetSize(S.W - 36, 290)
  local st = GPS
  local G = ns.GPS
  local O = ns.Options
  local controls = {}
  local function add(c) controls[#controls + 1] = c return c end
  local intro = Para(pn, L["A see-through map in the middle of the screen: the route, stops and icons around you. It's shown now so you can see each change."])
  intro:SetPoint("TOPLEFT", 0, 0)
  local y = -32
  -- the left column: how it's shown
  local tap = add(PCheck(pn, L["Tap the key to toggle the center map"],
    L["On: a quick tap of the center map key shows it and leaves it shown; tap it again to hide it. Held 2 seconds or longer, the key works as before: shown while held, hidden when you let go. Keep the center map shown wins over this, and going into a dungeon or raid turns it off."],
    function() return st().centerMapToggle == true end, function(v) st().centerMapToggle = v end))
  tap:SetPoint("TOPLEFT", 0, y)
  local rule = Para(pn, L["A tap under 2 seconds shows it until the next tap; holding 2 seconds or more shows it only while held."], "GameFontDisableSmall", 250)
  rule:SetPoint("TOPLEFT", 26, y - 24)
  pn.rule = rule
  local combat = add(PCheck(pn, L["Hide when combat starts"],
    L["A center map you tapped on hides as combat starts; tap the key again to show it. Holding the key in combat still shows it."],
    function() return st().centerMapToggleCombat ~= false end, function(v) st().centerMapToggleCombat = v end,
    function() return st().centerMapToggle == true end))
  combat:SetPoint("TOPLEFT", 20, y - 54)
  local kb
  if O and O.KeyBind then
    kb = O.KeyBind(pn, L["Center map key"], "AZEROTHGPS_CENTERMAP",
      L["Click, then press a key (Shift, Ctrl or Alt with it if you like). Hold it to show the center map; let go to hide it. Escape cancels, right-click clears it. Also in the game's Key Bindings, under AddOns."],
      { own = true, changed = function() if O.Refresh then pcall(O.Refresh) end end })
    kb:SetPoint("TOPLEFT", 0, y - 86)
    kb.Sync = kb.Refresh
    if kb.button then S.SkinGold(kb.button) end -- (Options' Set Key button, in the setup's look here: item 179)
    add(kb)
  end
  local art = add(PCheck(pn, L["Faint map art under the center map"],
    L["The terrain map's own art faintly under the center map's route and icons (on by default). Off: no map art, the game world shows through."],
    function() return st().centerMapArt ~= false end, function(v) st().centerMapArt = v end))
  art:SetPoint("TOPLEFT", 0, y - 124)
  local unlock = add(PCheck(pn, L["Unlock the center map to move it"],
    L["While unlocked the center map shows with a faint frame: drag it to move it, or drag its bottom-right corner to resize it. Lock it again to make it click-through."],
    function() return st().centerMapUnlocked == true end, function(v) st().centerMapUnlocked = v end))
  unlock:SetPoint("TOPLEFT", 0, y - 154)
  local lock = GoldButton(pn, L["Lock"], function()
    st().centerMapUnlocked = false
    S.ApplyAll()
    S.Refresh()
  end)
  lock:SetPoint("TOPLEFT", 26, y - 182)
  lock.Sync = function()
    local on = st().centerMapUnlocked == true
    lock.agpsOn = on
    lock:SetEnabled(on)
  end
  add(lock)
  -- the right column: its look
  local rx = 300
  local shapeTitle = pn:CreateFontString(nil, "ARTWORK", "GameFontNormalSmall")
  shapeTitle:SetPoint("TOPLEFT", rx, y)
  shapeTitle:SetText(L["Center map shape"])
  local shapes = {
    { value = "circle", text = L["Circle"] }, { value = "square", text = L["Square"] },
    { value = "tl", text = L["Top left corner"] }, { value = "tr", text = L["Top right corner"] },
    { value = "bl", text = L["Bottom left corner"] }, { value = "br", text = L["Bottom right corner"] } }
  local shape
  if O and O.OwnDropdown then
    shape = O.OwnDropdown(pn, 250, function() return shapes end,
      function() return G and G.CenterShape and G.CenterShape() or (st().centerMapShape or "circle") end,
      function(v)
        st().centerMapShape = v
        S.ApplyAll()
        S.Refresh()
      end)
    shape:SetPoint("TOPLEFT", rx, y - 16)
    shape.Sync = function() if shape.Update then shape:Update(true) end end
    add(shape)
  end
  local function Pct(v) return ("%d%%"):format(v) end
  local sy = y - 50
  if G and G.CENTER_SIZE_RANGE then
    for _, d in ipairs({
      { L["Center map size"], "centerMapSize", G.CENTER_SIZE_RANGE, 5, Pct, 45 },
      { L["Center map opacity"], "centerMapAlpha", G.CENTER_ALPHA_RANGE, 5, Pct, 50 },
      { L["Center map zoom"], "centerMapZoom", G.CENTER_ZOOM_RANGE, 10,
        function(v) return ns.Nav.FormatDistance(v) end, 120 },
      { L["Center map edge fade"], "centerMapFade", G.CENTER_FADE_RANGE, 5, Pct, 40 } }) do
      local key, range, def = d[2], d[3], d[6]
      local get
      if key == "centerMapFade" and G.CenterFadePct then
        get = function() return G.CenterFadePct() end
      else
        get = function() return G.CenterNum and G.CenterNum(st()[key], range, def) or (st()[key] or def) end
      end
      local sl = add(PSlider(pn, d[1], range[1], range[2], d[4], d[5], get, function(v) st()[key] = v end))
      sl:SetPoint("TOPLEFT", rx, sy)
      sy = sy - 46
      pn["slider_" .. key] = sl
    end
  end
  -- (item 180: Keep the center map shown, the player's own choice: on this page it's shown either way, S.centerKeepWas
  -- holds what it is after the page; and Turn the center map with me, live as the others)
  local keep = add(PCheck(pn, L["Keep the center map shown"],
    L["The center map stays on screen without holding its key (the key then changes nothing). It hides while the world map or the flight map is open."],
    function() return S.centerKeepWas and S.centerKeepWas.v == true or false end,
    function(v) S.centerKeepWas = { v = v and true or false } end))
  keep:SetPoint("TOPLEFT", 0, y - 214)
  local keepNote = Para(pn, L["Mainly for a center map you've moved into a corner and want shown all the time."],
    "GameFontDisableSmall", 270)
  keepNote:SetPoint("TOPLEFT", 26, y - 238)
  local rotate = add(PCheck(pn, L["Turn the center map with me"],
    L["On: where you face is up on the center map (heading-up), you in its middle. Off: north stays up and your arrow turns."],
    function() return st().centerMapRotate ~= false end, function(v) st().centerMapRotate = v end))
  rotate:SetPoint("TOPLEFT", rx, y - 236)
  pn:SetHeight(320)
  pn.tap, pn.combat, pn.key, pn.art, pn.unlock, pn.lock, pn.shape = tap, combat, kb, art, unlock, lock, shape
  pn.keep, pn.rotate = keep, rotate
  pn.focusRows = { { tap }, { combat } }
  if kb and kb.button then pn.focusRows[#pn.focusRows + 1] = { kb.button } end
  for _, c in ipairs({ art, unlock, lock, keep, rotate }) do pn.focusRows[#pn.focusRows + 1] = { c } end
  pn.Sync = function()
    for _, c in ipairs(controls) do if c.Sync then c.Sync() end end
  end
  return pn
end

-- The Quest Route page (item 180, Kooki3z 2026-12-01: "must match the Quest Route buttons in the map menu exactly"):
-- the button's own tooltip shot and what it does, then the toggles of its right-click menu, in its order with its names
-- (GPSFrame's G.QUEST_WAYS, those with an icon there), each his screenshot of it with its tooltip: in color while on,
-- gray while off, swapped as it's clicked (G.SetQuestToggle: the others of its group off, as the menu does).
S.QR_ART = { fastest = "qrFastest", low = "qrLow", turnins = "qrTurnins", objectives = "qrObjectives",
  tracked = "qrTracked", zone = "qrZone" }
-- The page's pictures, their sizes in pixels (Media/Setup: setupart.py's `wh`), drawn as the cards' are.
-- (item 191, Kooki3z 2026-12-01: "too small to read the tooltips": each cut to its tooltip at its own pixels)
S.PANEL_ART = { qrButton = { 369, 219 }, qrFastest = { 255, 108 }, qrLow = { 275, 88 }, qrTurnins = { 291, 100 },
  qrObjectives = { 268, 100 }, qrTracked = { 244, 98 }, qrZone = { 252, 102 } }
-- A page's picture `art` in a new frame on `parent`: one screen pixel a picture pixel at the screen's own size and UI
-- scale (ns.PixelsPerUnit: a tooltip's text as readable as in the game, at 1080p and a small UI scale too), no wider
-- than `maxW` units (then a little smaller); the plain box without its file.
function S.PanelPicture(parent, art, maxW)
  local px = S.PANEL_ART[art]
  local a = CreateFrame("Frame", nil, parent)
  local eff = parent.GetEffectiveScale and parent:GetEffectiveScale() or 1
  local ppu = ns.PixelsPerUnit and ns.PixelsPerUnit(eff) or S.REF_PPU
  if not (ppu and ppu > 0) then ppu = S.REF_PPU end
  local w, h = px[1] / ppu, px[2] / ppu
  if maxW and w > maxW then w, h = maxW, h * maxW / w end
  a:SetSize(w, h)
  local t = a:CreateTexture(nil, "ARTWORK")
  t:SetAllPoints()
  a.image = t
  if S.ImageKnown(art) then
    t:SetTexture(S.IMAGE_DIR .. art)
    local pw, ph = 1, 1
    while pw < px[1] do pw = pw * 2 end
    while ph < px[2] do ph = ph * 2 end
    t:SetTexCoord(0, px[1] / pw, 0, px[2] / ph)
    if t.SetSnapToPixelGrid then t:SetSnapToPixelGrid(true) end
  else
    t:SetColorTexture(0.16, 0.17, 0.2, 1)
  end
  return a
end
function S.QuestWays()
  local out = {}
  local G = ns.GPS
  for _, e in ipairs(G and G.QUEST_WAYS or {}) do
    if not e.noIcon and S.QR_ART[e.id] then out[#out + 1] = e end
  end
  return out
end
function S.BuildQuestPanel(f)
  local pn = CreateFrame("Frame", nil, f)
  pn:SetSize(S.W - 36, 330)
  local G = ns.GPS
  local head = S.PanelPicture(pn, "qrButton", 290)
  head:SetPoint("TOPLEFT", 0, 0)
  local intro = Para(pn, L["The Quest Route button on the map makes one route through your quests' objectives and turn-ins. Right-click it for these: each on or off here works the same as there. Quests you leave out stay out until you put them back (Options > Routing > Quest Route)."],
    nil, S.W - 36 - head:GetWidth() - 12)
  intro:SetPoint("TOPLEFT", head, "TOPRIGHT", 12, -2)
  local controls = {}
  pn.tiles = {}
  pn.focusRows = {}
  local COLS, TW, TH = 2, math.floor((S.W - 36 - 10) / 2), 0
  local y0 = -(head:GetHeight() + 12)
  for i, e in ipairs(S.QuestWays()) do
    local b = CreateFrame("Button", nil, pn)
    local pic = S.PanelPicture(b, S.QR_ART[e.id], TW - 8)
    pic:SetPoint("TOP", 0, -4)
    b.pic = pic
    b.label = b:CreateFontString(nil, "ARTWORK", "GameFontHighlightSmall")
    b.label:SetPoint("TOP", pic, "BOTTOM", 0, -3)
    b.lit = b:CreateTexture(nil, "BACKGROUND")
    b.lit:SetAllPoints()
    b.lit:SetColorTexture(1, 0.82, 0, 0.12)
    TH = pic:GetHeight() + 26
    b:SetSize(TW, TH)
    local c = (i - 1) % COLS
    local r = math.floor((i - 1) / COLS)
    b:SetPoint("TOPLEFT", c * (TW + 10), y0 - r * (TH + 8))
    b.way = e
    b:SetScript("OnClick", function(self)
      local on = G.QuestToggleOn(self.way.id)
      G.SetQuestToggle(self.way.id, not on)
      if G.RefreshQuestWays then G.RefreshQuestWays() end
      S.Refresh()
    end)
    b.Sync = function()
      local on = G.QuestToggleOn(e.id)
      b.on = on
      if pic.image.SetDesaturated then pic.image:SetDesaturated(not on) end
      pic.image:SetAlpha(on and 1 or 0.6)
      b.lit:SetShown(on)
      b.label:SetText((on and "|cffffd100" or "|cff9d9d9d") .. e.label .. "|r  " ..
        (on and ("|cff20ff20" .. L["On"] .. "|r") or ("|cff9d9d9d" .. L["Off"] .. "|r")))
    end
    controls[#controls + 1] = b
    pn.tiles[#pn.tiles + 1] = b
    local row = pn.focusRows[r + 1] or {}
    row[#row + 1] = b
    pn.focusRows[r + 1] = row
  end
  pn:SetHeight(-y0 + math.ceil(#pn.tiles / COLS) * (TH + 8))
  pn.head = head
  pn.Sync = function()
    for _, c in ipairs(controls) do if c.Sync then c.Sync() end end
  end
  return pn
end

---------------------------------------------------------------------------
-- The controller in the setup: the D-pad through the cards and buttons, A picks, B back (first page: closes)
---------------------------------------------------------------------------

-- What can take the focus, row by row: the cards, the size row (when shown), the buttons.
function S.Rows()
  local f = S.window
  local rows = {}
  if not f then return rows end
  local cards = {}
  for _, b in ipairs(f.cards) do
    if b:IsShown() and b.agpsOn ~= false then cards[#cards + 1] = b end
  end
  if #cards > 0 then rows[#rows + 1] = cards end
  local sizes = {}
  for _, b in ipairs(f.sizes) do
    if b:IsShown() then sizes[#sizes + 1] = b end
  end
  if #sizes > 0 then rows[#rows + 1] = sizes end
  for _, row in ipairs(f.rows or {}) do -- (the page's choice rows, item 167)
    if row:IsShown() then
      local bs = {}
      for _, b in ipairs(row.buttons) do if b:IsShown() and b.agpsOn ~= false then bs[#bs + 1] = b end end
      if #bs > 0 then rows[#rows + 1] = bs end
    end
  end
  -- (a page's own controls, item 172: its panel's rows, the ones that can be clicked)
  local page = S.pages and S.pages[S.at]
  local pn = page and page.panel and f.panels and f.panels[page.id]
  if pn and pn:IsShown() then
    for _, r in ipairs(pn.focusRows or {}) do
      local bs = {}
      for _, b in ipairs(r) do if b:IsShown() and b.agpsOn ~= false then bs[#bs + 1] = b end end
      if #bs > 0 then rows[#rows + 1] = bs end
    end
  end
  local btns = { f.skip }
  if f.back:IsEnabled() then btns[#btns + 1] = f.back end
  btns[#btns + 1] = f.next
  rows[#rows + 1] = btns
  return rows
end
function S.SetFocus(ri, ci)
  local rows = S.Rows()
  local f = S.window
  ri = math.max(1, math.min(#rows, ri or 1))
  local row = rows[ri]
  if not row then return nil end
  ci = math.max(1, math.min(#row, ci or 1))
  S.focusRow, S.focusCol, S.focus = ri, ci, row[ci]
  local o = f.focus
  o:SetParent(S.focus)
  o:ClearAllPoints()
  o:SetPoint("TOPLEFT", S.focus, "TOPLEFT", -4, 4)
  o:SetPoint("BOTTOMRIGHT", S.focus, "BOTTOMRIGHT", 4, -4)
  o:SetFrameLevel((S.focus:GetFrameLevel() or 1) + 5)
  o:SetShown(S.padBound and true or false)
  return S.focus
end
-- the focus on the card picked (else the first), as a page opens
function S.FocusFirst()
  local f = S.window
  local ci = 1
  local n = 0
  for _, b in ipairs(f.cards) do
    if b:IsShown() and b.agpsOn ~= false then
      n = n + 1
      if b.lit:IsShown() then ci = n end
    end
  end
  -- (no cards, a panel with a pick of its own, the volunteers' radios: the focus on the one picked)
  local page = n == 0 and S.pages and S.pages[S.at]
  local pn = page and page.panel and f.panels and f.panels[page.id]
  local want = pn and pn.Picked and pn.Picked()
  if want then
    for ri, row in ipairs(S.Rows()) do
      if row[1] == want then return S.SetFocus(ri, 1) end
    end
  end
  S.SetFocus(1, ci)
end
function S.PadDo(what)
  if not S.Shown() then return false end
  local ri, ci = S.focusRow or 1, S.focusCol or 1
  if what == "left" then S.SetFocus(ri, ci - 1)
  elseif what == "right" then S.SetFocus(ri, ci + 1)
  elseif what == "up" or what == "down" then
    local rows = S.Rows()
    local nr = ri + (what == "down" and 1 or -1)
    if rows[nr] then
      -- (to the next row's control nearest across: the cards' row is wider than the buttons')
      local nci = math.max(1, math.min(#rows[nr], math.floor((ci - 0.5) * #rows[nr] / math.max(1, #rows[ri]) + 0.5)))
      if what == "down" and nr == #rows then nci = #rows[nr] end -- (onto Next / Finish)
      S.SetFocus(nr, nci)
    end
  elseif what == "a" then
    local b = S.focus
    if b and b:IsShown() then
      local onPage = S.at
      Call(b, "OnClick", "LeftButton")
      if S.Shown() and S.at ~= onPage then return true end -- (Next / Back: the new page's own focus)
      if S.Shown() then S.SetFocus(S.focusRow, S.focusCol) end
    end
  elseif what == "b" then
    if (S.at or 1) > 1 then S.Go(-1) else S.Close(false) end
  elseif what == "lb" then S.Go(-1)
  elseif what == "rb" then S.Go(1)
  end
  return true
end

local owner
local padButtons = {}
local function Owner()
  if not owner then
    owner = CreateFrame("Frame", S.PAD_OWNER, UIParent)
    owner:Hide()
  end
  return owner
end
local function PadButton(key)
  local b = padButtons[key]
  if b then return b end
  b = CreateFrame("Button", "AzerothGPSSetupPad_" .. key, Owner())
  b:RegisterForClicks("AnyDown")
  b:SetScript("OnClick", function()
    if ns.Pad and ns.Pad.SawInput then pcall(ns.Pad.SawInput, true) end
    local ok, err = pcall(S.PadDo, S.PAD_KEYS[key])
    if not ok and ns.GPS and ns.GPS.LogError then ns.GPS.LogError("setup controller", err) end
  end)
  padButtons[key] = b
  return b
end
-- Bound while the setup shows with a controller detected (whatever the controller option says), out of combat: a
-- device there and its input seen, the mouse not used since (Pad.Detected, as the map's own pad hints). The hints
-- ("D-pad: Move   A: Pick   B: Back") and the focus box with them; a client reporting a device with none in use shows
-- none (Kooki3z 2026-12-03: the setup showed them with no controller in use). Live: Pad.SawInput.
function S.PadWanted()
  local P = ns.Pad
  return S.Shown() and P ~= nil and (P.Detected and P.Detected() or false) and not InCombat()
end
S.padBound = false
function S.PadApply()
  if InCombatLockdown and InCombatLockdown() then return false end
  local want = S.PadWanted() and true or false
  if want ~= S.padBound then
    local o = Owner()
    if want then
      for key in pairs(S.PAD_KEYS) do
        PadButton(key)
        pcall(SetOverrideBindingClick, o, true, key, "AzerothGPSSetupPad_" .. key, "LeftButton")
      end
    else
      pcall(ClearOverrideBindings, o)
    end
    S.padBound = want
    -- (the map's and Options' own bindings off meanwhile, back after: Pad.Wanted, PadOptions' PO.Wanted)
    if ns.Pad and ns.Pad.Apply and not S.inPadApply then
      S.inPadApply = true
      pcall(ns.Pad.Apply)
      S.inPadApply = nil
    end
  end
  if S.window then
    S.window.focus:SetShown(want and S.focus ~= nil)
    if S.open then S.Refresh() end
  end
  return want
end
-- before combat's lockdown (Pad.Clear: PLAYER_REGEN_DISABLED, logout)
function S.PadClear()
  if owner and not (InCombatLockdown and InCombatLockdown()) then pcall(ClearOverrideBindings, owner) end
  S.padBound = false
  if S.window then S.window.focus:Hide() end
end

---------------------------------------------------------------------------
-- The first route's tips, in the route panel's place
---------------------------------------------------------------------------

function S.BuildTips()
  S.TIPS = {
    { L["Place a stop"], L["Double-click anywhere on the map to place a stop."] },
    { L["Start the route"], L["Click Confirm Route. It also starts by itself after 2 seconds of no further map activity."] },
    { L["Open the search"], L["Click the magnifier, Search Places, in the map menu."] },
    { L["Quest Route"], L["Click Quest Route in the map menu."] },
    { L["Create a pin"], L["Hold Shift and click a spot on the map, then click Create Pin."] },
  }
end
local function Tips() local db = DB() return db and db.tips end
-- The tips still to be shown: a fresh install's, until its first route is done or they're hidden.
function S.TipsOn()
  local t = Tips()
  return (t and t.due) and true or false
end
-- Shown now: on, no route in the panel, the map showing as a map (not the minimap square), nothing holding it, not
-- during the setup or the tutorial.
function S.TipsWanted(G)
  if not S.TipsOn() or not G or G.clone then return false end
  local nav = G.navPanel
  if not nav or nav:IsShown() then return false end
  if not (G.IsVisible and G.IsVisible()) then return false end
  if G.MinimapMode and G.MinimapMode() then return false end
  if G.Held and G.Held() then return false end
  if S.Shown() or (ns.Tutorial and ns.Tutorial.run) then return false end
  return true
end
function S.TipPanel()
  if S.tipPanel then return S.tipPanel end
  local p = CreateFrame("Frame", nil, UIParent, BackdropTemplateMixin and "BackdropTemplate" or nil)
  if p.SetBackdrop then
    p:SetBackdrop({ bgFile = "Interface\\Buttons\\WHITE8X8" })
    p:SetBackdropColor(0, 0, 0, 0.75)
  end
  p:EnableMouse(true)
  p.head = p:CreateFontString(nil, "ARTWORK", "GameFontNormal")
  p.head:SetPoint("TOPLEFT", 8, -6)
  p.head:SetPoint("TOPRIGHT", -8, -6)
  p.head:SetJustifyH("LEFT")
  p.text = p:CreateFontString(nil, "ARTWORK", "GameFontHighlightSmall")
  p.text:SetPoint("TOPLEFT", p.head, "BOTTOMLEFT", 0, -3)
  p.text:SetPoint("TOPRIGHT", p.head, "BOTTOMRIGHT", 0, -3)
  p.text:SetJustifyH("LEFT")
  p.text:SetWordWrap(true)
  p.next = PanelButton(p, L["Next"], function() S.NextTip() end)
  p.hide = PanelButton(p, L["Hide Tips"], function() S.HideTips() end)
  for _, b in ipairs({ p.next, p.hide }) do b:SetHeight(20) end
  p.next:SetPoint("BOTTOMRIGHT", -6, 6)
  p.hide:SetPoint("RIGHT", p.next, "LEFT", -4, 0)
  -- (the map hidden, a detached panel's place on the screen: gone with it)
  p:SetScript("OnUpdate", function(self)
    local G = ns.GPS
    if not S.TipsWanted(G) then self:Hide() end
  end)
  p:Hide()
  S.tipPanel = p
  return p
end
function S.FillTip()
  local p = S.tipPanel
  if not p then return end
  if not S.TIPS then S.BuildTips() end
  local t = Tips()
  local n = #S.TIPS
  local i = math.max(1, math.min(n, tonumber(t.at) or 1))
  p.head:SetText(Format(L["Tip %d of %d: %s"], i, n, S.TIPS[i][1]))
  p.text:SetText(S.TIPS[i][2])
  p.next:Label(i >= n and L["Got It"] or L["Next"])
  p:SetHeight(6 + (p.head:GetStringHeight() or 14) + 3 + (p.text:GetStringHeight() or 24) + 34)
end
-- From the map's route panel's update (GPSFrame's G.UpdateNavPanel): shown in the panel's place when wanted.
function S.RefreshTips(G)
  local want = S.TipsWanted(G)
  local p = S.tipPanel
  if not want then
    if p and p:IsShown() then p:Hide() end
    return false
  end
  p = S.TipPanel()
  local nav = G.navPanel
  local parent = nav:GetParent() or UIParent
  if p:GetParent() ~= parent then p:SetParent(parent) end
  p:SetFrameStrata(nav:GetFrameStrata() or "MEDIUM")
  local level = (nav:GetFrameLevel() or 1) + 2
  p:SetFrameLevel(level)
  -- (its buttons above it: made while it was on UIParent, they kept that low level when it was raised, and the
  -- panel's own mouse took their clicks: "Next" and "Hide Tips" did nothing, on the map and detached, 1.3.10)
  for _, b in ipairs({ p.next, p.hide }) do b:SetFrameLevel(level + 2) end
  p:ClearAllPoints()
  p:SetPoint("TOPLEFT", nav, "TOPLEFT", 0, 0)
  p:SetWidth(math.max(240, nav:GetWidth() or 0))
  S.FillTip()
  p:Show()
  return true
end
function S.NextTip()
  local t = Tips()
  if not t then return end
  if not S.TIPS then S.BuildTips() end
  local i = tonumber(t.at) or 1
  if i >= #S.TIPS then return S.HideTips() end -- (Got It on the last one)
  t.at = i + 1
  S.FillTip()
end
-- No more tips (Hide Tips, Got It on the last one, the first route done).
function S.HideTips()
  local t = Tips()
  if t then t.due, t.at = nil, nil end
  if S.tipPanel then S.tipPanel:Hide() end
end
-- A trip's last stop reached: the first route done, the tips with it.
function S.OnArrive(info)
  if info and info.last and S.TipsOn() then S.HideTips() end
end

function S.Init()
  if S.inited then return end
  S.inited = true
  S.BuildPages()
  S.BuildTips()
  if ns.Nav and ns.Nav.arriveHooks then ns.Nav.arriveHooks[S.TIP_OWNER] = S.OnArrive end
  local ev = CreateFrame("Frame")
  ev:RegisterEvent("PLAYER_REGEN_ENABLED")
  ev:SetScript("OnEvent", function()
    if S.waiting then pcall(S.MaybeShow) end
  end)
  S.events = ev
end
