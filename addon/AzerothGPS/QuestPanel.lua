-- AzerothGPS: the quest info panel (item 226, Kooki3z 2026-12-08, for 1.4.10): right-click a quest's area or one of its
-- objective icons on the map (the GPS map's window, the map out of the square, and the GPS map in the game's world map
-- alike: one map frame) and a small panel at the map's top-left shows the quest's own text: title and level, its
-- objectives with progress, and its description (the quest log's, for a quest in the log; else Questie's objectives text
-- with it installed). A dark see-through panel with a thin border, as the GPS window. The wheel over it scrolls it, never
-- zooming the map; dragged with the left button anywhere inside the map, kept there per map mode (the GPS map, or in the
-- game's world map) account-wide; closed by its X, Escape, or right-clicking the same quest again (another quest: its
-- text instead). With a controller: Select (the map's "click" control, LB by default) over a quest's area at the
-- crosshair opens it, and while it's open the D-pad's up and down scroll it.
-- In the game's world map (Kooki3z 2026-12-10 for 1.4.10: "the popup quest details and quest areas dont show on the
-- world map on any map mode"): with the GPS map in it (`useWorldMap`) the panel was on our map's canvas, which is in
-- the game's map canvas there, drawn as one layer under the game's icons and under our own HUD (the directions panel
-- right at its top-left spot): out of sight. There it goes on the world map's scroll frame instead, over the icons and
-- the HUD (QP.Level), clear of the game's quest log button and the window's size grip in the map's bottom-right corner
-- (QP.CORNER). With that option on but the GPS map kept out of it (the controller UI; never in GPS map mode since
-- 1.4.12, QP.MapOn), the game's own world map gets our quest areas on its canvas, following its zoom
-- and pan (QP.MapDraw, Quest areas on the map's layer toggle), their tooltip on hover and the panel on right-click
-- there too (a canvas click handler: the right-click the panel's, not the map's step out). The panel closes with the
-- map it was opened on (as item 243's popups).
local _, ns = ...
local L = ns.L or setmetatable({}, { __index = function(_, k) return k end })
local Format = ns.Format or string.format

local QP = {}
ns.QuestPanel = QP

QP.W, QP.H = 270, 230 -- (its size: about the red box marked on the screenshot)
QP.INSET = 6 -- (its first spot: this far in from the map's top-left)
QP.PAD = 8 -- (the text's margin inside it)
QP.HEADER = 22 -- (the title's row, over the scrolled text)
QP.WHEEL_STEP = 36 -- (one wheel notch's scroll)
QP.PAD_STEP = 12 -- (one D-pad step's scroll)
QP.BG_ALPHA = 0.6
QP.CORNER = 40 -- (UI units: the world map's bottom-right corner kept clear, its quest log button and the size grip)
QP.LEVEL_MAX = 9900 -- (over the world map's icons and our HUD there; the game's frame levels end at 10000)
QP.CHECK_EVERY = 0.5 -- (seconds: its map still up, its level still over the HUD, while it's open)

local function G() return ns.GPS end
local function S() return ns.settings and ns.settings.gps end
local function Known(v) return v ~= nil and not (ns.IsSecret and ns.IsSecret(v)) end

-- A top-left offset (`x` right, `y` down from the map's top-left) kept so a `w` x `h` panel stays inside a `cw` x `ch` map,
-- and (`corner`, UI units) off the map's bottom-right corner: over it, lifted clear of it.
function QP.Clamp(x, y, w, h, cw, ch, corner)
  x = math.max(0, math.min(x, math.max(0, cw - w)))
  y = math.max(0, math.min(y, math.max(0, ch - h)))
  if corner and corner > 0 and x + w > cw - corner and y + h > ch - corner then y = math.max(0, ch - corner - h) end
  return x, y
end

-- The map it opens on now: "worldmap" (the GPS map in the game's world map) or "gps" (its own window). The game's own
-- world map, with that option off, is "gamemap" (opened from there: QP.MapClick).
function QP.Mode()
  local g = G()
  return g and g.WorldMapHosted and g.WorldMapHosted() and "worldmap" or "gps"
end
-- Its spot is kept per map: the GPS map's window, or the world map (with ours in it or not).
local function SpotKey(mode) return mode == "gps" and "gps" or "worldmap" end
local function WorldMap() return rawget(_G, "WorldMapFrame") end

-- Where it goes in map mode `mode`: (its parent, the box it's placed and kept in, the corner kept clear), or nil. On
-- the GPS window, its map's canvas; in the world map, that window's scroll frame (the game draws its canvas as one
-- layer at the scroll frame's level: in the canvas it was under every icon whatever its own level).
function QP.Host(mode)
  local g = G()
  if mode == "gps" then
    local c = g and g.Canvas and g.Canvas()
    if not c then return nil end
    return c, c, 0
  end
  local box = g and g.WorldMapBox and g.WorldMapBox()
  if not (box and box.GetFrameLevel) then return nil end
  return box, box, QP.CORNER
end

-- Its frame level in map mode `mode`: over the map's icons (on the GPS window: the canvas's layers; in the world map:
-- the game's and other addons' icons, and our HUD layer with everything on it).
function QP.Level(mode)
  local g = G()
  local host = QP.canvas
  if mode == "gps" or not host then return math.min(65000, ((host and host:GetFrameLevel()) or 1) + 300) end
  local top = g and g.WorldMapIconTop and g.WorldMapIconTop() or 0
  local hud = g and g.hudLayer
  if hud and hud.GetParent and hud:GetParent() == host and g.HudRel then
    local _, span = g.HudRel()
    top = math.max(top, (hud:GetFrameLevel() or 0) + (span or 0))
  end
  return math.min(QP.LEVEL_MAX, math.max(top, host:GetFrameLevel() or 0) + 1)
end
function QP.Raise()
  local f = QP.frame
  if not (f and QP.mode) then return end
  local l = QP.Level(QP.mode)
  if f:GetFrameLevel() ~= l then f:SetFrameLevel(l) end
end

-- Whether the map it was opened on (`QP.mode`) is still up: closed with it otherwise (item 243's map popups).
function QP.StillUp()
  local g, mode = G(), QP.mode
  if not (g and mode) then return false end
  if mode == "worldmap" then return g.WorldMapHosted and g.WorldMapHosted() or false end
  if mode == "gamemap" then
    local wm = WorldMap()
    return wm ~= nil and wm:IsShown() and not (g.WorldMapHosted and g.WorldMapHosted()) or false
  end
  -- (the GPS map's window as a map: not put away, nor back to the minimap square, nor into the world map)
  local host = g.MapHost and g.MapHost()
  return host ~= nil and g.Frame and host == g.Frame() or false
end

-- The quest log's own text for a quest in it: (description, objectives summary), either nil. The classic log reads the
-- selected entry: selected for it and the player's selection put back.
function QP.LogText(id)
  local Q = C_QuestLog
  if not (Q and Q.GetLogIndexForQuestID and GetQuestLogQuestText) then return nil end
  local ok, i = pcall(Q.GetLogIndexForQuestID, id)
  if not (ok and Known(i) and type(i) == "number" and i > 0) then return nil end
  local sel = GetQuestLogSelection and GetQuestLogSelection()
  if SelectQuestLogEntry then pcall(SelectQuestLogEntry, i) end
  local ok2, desc, obj = pcall(GetQuestLogQuestText, i)
  if SelectQuestLogEntry and sel and sel ~= i then pcall(SelectQuestLogEntry, sel) end
  if not ok2 then return nil end
  local function text(v) return Known(v) and type(v) == "string" and v ~= "" and v or nil end
  return text(desc), text(obj)
end

-- What the panel shows for quest `id`: { title, level (or nil), body } (body: one string, the game's color codes in it).
function QP.Content(id)
  local Lay = ns.Layers
  local QZ = ns.QuestieData
  local qz = QZ and QZ.QuestText and QZ.QuestText(id) or nil
  local title = Lay and Lay.QuestTitle and Lay.QuestTitle(id)
  if not (Known(title) and title and title ~= "") then title = qz and qz.name or Format(L["Quest %d"], id) end
  local level = Lay and Lay.QuestLevel and Lay.QuestLevel(id) or (qz and qz.level) or nil
  local lines = {}
  local _, objectives = nil, {}
  if Lay and Lay.QuestObjectives then _, objectives = Lay.QuestObjectives(id) end
  if objectives and #objectives > 0 then
    lines[#lines + 1] = "|cffffd100" .. L["Objectives"] .. "|r"
    for _, o in ipairs(objectives) do
      lines[#lines + 1] = (o.finished and "|cff808080- " or "|cffffffff- ") .. o.text .. "|r"
    end
  end
  local desc, summary = QP.LogText(id)
  if not (desc or summary) and qz and qz.text and #qz.text > 0 then summary = table.concat(qz.text, "\n") end
  if summary then
    if #lines > 0 then lines[#lines + 1] = " " end
    lines[#lines + 1] = "|cffd8d8d8" .. summary .. "|r"
  end
  if desc then
    if #lines > 0 then lines[#lines + 1] = " " end
    lines[#lines + 1] = "|cffffd100" .. L["Description"] .. "|r"
    lines[#lines + 1] = "|cffd8d8d8" .. desc .. "|r"
  end
  if #lines == 0 then lines[1] = "|cff9d9d9d" .. L["No text for this quest yet."] .. "|r" end
  return { title = title, level = level, body = table.concat(lines, "\n") }
end

-- The panel's spot: the one kept for this map mode, else the map's top-left; inside the map either way.
local function Spot(f, canvas)
  local st = S()
  local kept = st and st.questPanelPos and st.questPanelPos[SpotKey(QP.mode)]
  local x, y = QP.INSET, QP.INSET
  if type(kept) == "table" and tonumber(kept[1]) and tonumber(kept[2]) then x, y = kept[1], kept[2] end
  return QP.Clamp(x, y, f:GetWidth(), f:GetHeight(), canvas:GetWidth(), canvas:GetHeight(), QP.corner)
end
local function Place(f, canvas, x, y)
  f.ox, f.oy = x, y
  f:ClearAllPoints()
  f:SetPoint("TOPLEFT", canvas, "TOPLEFT", x, -y)
end
local function Keep(x, y)
  local st = S()
  if not st then return end
  st.questPanelPos = type(st.questPanelPos) == "table" and st.questPanelPos or {}
  st.questPanelPos[SpotKey(QP.mode)] = { math.floor(x + 0.5), math.floor(y + 0.5) }
end

-- The panel made (once, on the map's canvas), or nil without a map yet.
function QP.Frame()
  if QP.frame then return QP.frame end
  local g = G()
  local canvas = g and g.Canvas and g.Canvas()
  if not canvas then return nil end
  local f = CreateFrame("Frame", "AzerothGPSQuestPanel", canvas, "BackdropTemplate")
  f:SetSize(QP.W, QP.H)
  f:SetFrameLevel(math.min(65000, (canvas:GetFrameLevel() or 1) + 300)) -- (over the map's icons and lines)
  f.agpsNotIcon = true -- (not one of the world map's icons our HUD goes over there: G.WorldMapIconTop)
  if f.SetBackdrop then
    f:SetBackdrop({ bgFile = "Interface\\Buttons\\WHITE8X8", edgeFile = "Interface\\Buttons\\WHITE8X8", edgeSize = 1 })
    f:SetBackdropColor(0, 0, 0, QP.BG_ALPHA)
    f:SetBackdropBorderColor(0.15, 0.15, 0.15, 1) -- (the GPS window's own border)
  end
  f.title = f:CreateFontString(nil, "OVERLAY", "GameFontNormal")
  f.title:SetPoint("TOPLEFT", f, "TOPLEFT", QP.PAD, -QP.PAD + 2)
  f.title:SetPoint("RIGHT", f, "RIGHT", -24, 0)
  f.title:SetJustifyH("LEFT")
  f.title:SetWordWrap(false)
  f.close = CreateFrame("Button", nil, f, "UIPanelCloseButton")
  f.close:SetSize(22, 22)
  f.close:SetPoint("TOPRIGHT", f, "TOPRIGHT", 1, 1)
  f.close:SetScript("OnClick", function() QP.Hide() end)
  -- (the text, scrolled inside a clipped part under the title)
  f.clip = CreateFrame("Frame", nil, f)
  f.clip:SetPoint("TOPLEFT", f, "TOPLEFT", QP.PAD, -QP.HEADER - 4)
  f.clip:SetPoint("BOTTOMRIGHT", f, "BOTTOMRIGHT", -QP.PAD, QP.PAD)
  f.clip:SetClipsChildren(true)
  f.body = f.clip:CreateFontString(nil, "OVERLAY", "GameFontHighlightSmall")
  f.body:SetPoint("TOPLEFT", f.clip, "TOPLEFT", 0, 0)
  f.body:SetWidth(QP.W - 2 * QP.PAD)
  f.body:SetJustifyH("LEFT")
  f.body:SetJustifyV("TOP")
  f.body:SetSpacing(2)
  f.scroll = 0
  f:EnableMouse(true)
  f:EnableMouseWheel(true)
  -- (the wheel over it: its text, never the map's zoom; the map frame's own wheel never sees it)
  f:SetScript("OnMouseWheel", function(_, delta) QP.Scroll(-delta * QP.WHEEL_STEP) end)
  f:SetScript("OnMouseDown", function(_, button)
    if button ~= "LeftButton" then return end
    local mx, my = GetCursorPosition()
    local sc = f:GetEffectiveScale()
    QP.drag = { mx = mx / sc, my = my / sc, x = f.ox or 0, y = f.oy or 0 }
  end)
  f:SetScript("OnMouseUp", function(_, button)
    if button == "RightButton" then QP.Hide() return end -- (right-click on it: closed, as on its quest)
    if button ~= "LeftButton" or not QP.drag then return end
    QP.DragTo()
    QP.drag = nil
    Keep(f.ox or 0, f.oy or 0)
  end)
  f:SetScript("OnUpdate", function(_, dt) QP.OnUpdate(dt) end)
  if ns.TimeScript then ns.TimeScript(f, "OnUpdate", "quest panel") end
  -- (its objectives' progress as it changes: a kill fires QUEST_LOG_UPDATE two or three times, filled once, at the
  -- frame's end, QP.OnUpdate)
  f:SetScript("OnEvent", function() if f:IsShown() and QP.id then QP.fillDue = true end end)
  f:RegisterEvent("QUEST_LOG_UPDATE")
  -- (unseen with the map it's on: closed with it, never back as the map opens again)
  f:SetScript("OnHide", function(self)
    QP.id, QP.drag = nil, nil
    if self:IsShown() then self:Hide() end
  end)
  f:Hide()
  if UISpecialFrames then table.insert(UISpecialFrames, "AzerothGPSQuestPanel") end -- (Escape closes it)
  QP.frame, QP.canvas, QP.corner = f, canvas, 0
  return f
end

-- Each frame while it's open: dragged; every CHECK_EVERY its map still up (closed with it) and its level kept over the
-- world map's icons and our HUD, which the world map's tick moves.
function QP.OnUpdate(dt)
  if QP.fillDue then
    QP.fillDue = nil
    if QP.id then QP.Fill(QP.id, true) end
  end
  if QP.drag then QP.DragTo() end
  QP.since = (QP.since or 0) + (dt or 0)
  if QP.since < QP.CHECK_EVERY then return end
  QP.since = 0
  if not QP.StillUp() then
    QP.Hide()
    return
  end
  if QP.mode ~= "gps" then QP.Raise() end
end

-- Put on map mode `mode`'s host (QP.Host) at its level there. False with no such map.
function QP.Attach(mode)
  local f = QP.frame
  local parent, box, corner = QP.Host(mode)
  if not (f and parent) then return false end
  if f:GetParent() ~= parent then f:SetParent(parent) end
  QP.canvas, QP.corner, QP.mode = box, corner, mode
  if f.SetToplevel then f:SetToplevel(mode == "gps") end -- (in the world map its level is QP.Level's alone)
  QP.Raise()
  return true
end

-- While dragged: to the cursor, kept inside the map. `mx`, `my` (optional, for the tests): the cursor in UI units.
function QP.DragTo(mx, my)
  local f, d = QP.frame, QP.drag
  if not (f and d) then return end
  if not mx then
    local cx, cy = GetCursorPosition()
    local sc = f:GetEffectiveScale()
    mx, my = cx / sc, cy / sc
  end
  local canvas = QP.canvas
  local x, y = QP.Clamp(d.x + (mx - d.mx), d.y - (my - d.my), f:GetWidth(), f:GetHeight(), canvas:GetWidth(),
    canvas:GetHeight(), QP.corner)
  Place(f, canvas, x, y)
end

-- The text scrolled by `dy` (down positive), kept between its top and its end.
function QP.Scroll(dy)
  local f = QP.frame
  if not (f and f:IsShown()) then return false end
  local max = math.max(0, (f.body:GetStringHeight() or 0) - (f.clip:GetHeight() or 0))
  f.scroll = math.max(0, math.min(max, (f.scroll or 0) + dy))
  f.body:ClearAllPoints()
  f.body:SetPoint("TOPLEFT", f.clip, "TOPLEFT", 0, f.scroll)
  return true
end

-- Quest `id`'s text in the panel; `keepScroll`: where it was (its progress changing), else from the top.
function QP.Fill(id, keepScroll)
  local f = QP.Frame()
  if not f then return false end
  local c = QP.Content(id)
  f.title:SetText(c.level and Format("%s |cffd8d8d8(%s)|r", c.title, Format(L["Level %d"], c.level)) or c.title)
  f.body:SetText(c.body)
  QP.id = id
  if not keepScroll then f.scroll = 0 end
  QP.Scroll(0)
  return true
end

-- Quest `id`'s panel on map mode `mode`'s map (default: the map it opens on now, QP.Mode).
function QP.Show(id, mode)
  local f = QP.Frame()
  if not (f and id) then return false end
  mode = mode or QP.Mode()
  if f:IsShown() and QP.mode ~= mode then QP.Hide() end -- (open on another map: moved here, at this map's spot)
  local was = f:IsShown()
  if not QP.Attach(mode) then return false end
  QP.Fill(id)
  if not was then
    Place(f, QP.canvas, Spot(f, QP.canvas))
    QP.since = 0
    f:Show()
  end
  return true
end
function QP.Hide()
  if QP.frame then QP.frame:Hide() end
  QP.id, QP.drag = nil, nil
end
function QP.IsShown() return QP.frame ~= nil and QP.frame:IsShown() end
-- Right-click on a quest (its area or its icon): the same quest's panel closed, another's text shown, else opened.
function QP.Toggle(id, mode)
  if not id then return false end
  mode = mode or QP.Mode()
  if QP.IsShown() and QP.id == id and QP.mode == mode then
    QP.Hide()
    return true
  end
  return QP.Show(id, mode)
end

-- The quest areas under the mouse (or, `pad`, the crosshair): the first one's panel toggled. True when one was there.
function QP.ClickArea(pad)
  local g = G()
  local quests = g and g.AreaQuestsUnder and g.AreaQuestsUnder(pad) or {}
  if #quests == 0 then return false end
  return QP.Toggle(quests[1])
end

-- The D-pad's up and down (G.PadPan's `dyUI`) while it's open with the controller: its text scrolled, not the map.
function QP.PadScroll(dxUI, dyUI)
  local P = ns.Pad
  if not (QP.IsShown() and P and P.used) or dyUI == 0 or dxUI ~= 0 then return false end
  return QP.Scroll(dyUI > 0 and -QP.PAD_STEP or QP.PAD_STEP)
end

-- The game's own world map, the world map option off: our quest areas on its canvas (the scroll frame's child, which
-- the game zooms and pans: what's drawn on it in its own units follows both), outlined and faintly filled in the GPS
-- map's blue, over the map's art and under its icons. Drawn again only when the map shown, the areas (Layers.version),
-- the canvas's size or the toggle change, or every MAP_REFRESH (areas traced since); the lines' width alone as the map
-- zooms (kept MAP_LINE_PX on the screen). Its tooltip on hover, the panel on right-click. Not with the GPS map in the
-- world map (drawn on ours there), nor with Quest areas on the map off (the Map Layers toggle, `layerQuestAreas`).
QP.MAP_TICK = 0.1 -- (seconds between looks: the hover, what's drawn)
QP.MAP_REFRESH = 2
QP.MAP_LINE_PX = 3
QP.MAP_FILL_ALPHA = 0.2 -- (1.4.13, Kooki3z: "make fill opacity 20% as default for quest areas"; was 0.14. The default:
-- drawn at Options' Quest area fill opacity, GPSFrame's G.QuestAreaFillAlpha)
function QP.FillAlpha()
  local g = G()
  return g and g.QuestAreaFillAlpha and g.QuestAreaFillAlpha() or QP.MAP_FILL_ALPHA
end
QP.MAP_COLOR = { 0.45, 0.6, 1 } -- (the GPS map's quest-area blue)
QP.MAP_ZONE_TYPE = 3 -- (a zone's map or smaller: its own quests' areas traced; a continent's shows what's traced)
QP.MAP_CLICK_PRIORITY = 100
QP.BLOB_PINS = { "QuestBlobPinTemplate" } -- (the game's own filled areas: unseen while ours are drawn, as in the GPS map)

local function GameCanvas()
  local g = G()
  local box = g and g.WorldMapBox and g.WorldMapBox()
  local child = box and rawget(box, "Child")
  if type(child) == "table" and child.GetFrameLevel then return child, box end
  return nil, box
end

-- Our quest areas go on the game's own world map now. Only in world-map mode (`useWorldMap`) with the GPS map not in it
-- (the game's controller UI on: G.WorldMapWanted). In GPS map mode the game's map is the game's alone (1.4.12, Kooki3z,
-- the world map in Stranglethorn: "when on GPS map mode these still are showing on the game's map, shouldn't be"):
-- nothing of ours there, the game's own areas back, cleared at once on switching (QP.MapTick).
function QP.MapOn()
  local g, st, wm = G(), S(), WorldMap()
  if not (g and st and wm and wm.IsShown and wm:IsShown()) or g.clone then return false end
  if st.useWorldMap ~= true then return false end -- (GPS map mode: the game's map left alone)
  if g.WorldMapHosted and g.WorldMapHosted() then return false end -- (the GPS map in it: drawn on ours there)
  return st.layerQuests and st.layerQuestAreas and true or false
end
-- Colorized Quest Areas draws the areas on the game's own world map now (1.4.13, Layers.CQA): its API while it's on and
-- the GPS map isn't in the world map, else nil. Ours aren't drawn there then (in GPS map mode as in world-map mode); our
-- extras go on its areas: the hover's action lines in its tooltip (QP.CQATooltip), the right-click's panel and the
-- Shift-click's hide (QP.MapClick), asked of its own hit test so they match what it draws. With the GPS map in the world
-- map, it's asked to step aside there (QP.CQAPause): ours are drawn on the GPS map, in its colors.
QP.CQA_OWNER = "AzerothGPS"
function QP.MapCQA()
  local g, wm = G(), WorldMap()
  if not (g and wm and wm.IsShown and wm:IsShown()) or g.clone then return nil end
  if g.WorldMapHosted and g.WorldMapHosted() then return nil end
  local c = ns.Layers and ns.Layers.CQA and ns.Layers.CQA()
  if c and not QP.cqaTipHooked and type(c.RegisterCallback) == "function" then
    QP.cqaTipHooked = pcall(c.RegisterCallback, "Tooltip", function(tip, quests) QP.CQATooltip(tip, quests) end)
  end
  return c
end
-- Colorized Quest Areas stepping aside on the world map while the GPS map is in it (or back once it's not).
function QP.CQAPause()
  local g = G()
  local c = rawget(_G, "ColorizedQuestAreas")
  if type(c) ~= "table" or type(c.SetWorldMapPaused) ~= "function" or (g and g.clone) then return end
  local want = g and g.WorldMapHosted and g.WorldMapHosted() and true or false
  if QP.cqaPaused == want then return end
  QP.cqaPaused = want
  pcall(c.SetWorldMapPaused, QP.CQA_OWNER, want)
end
-- Our action lines in its hover tooltip on the game's map (the GPS map's: Right-click for the panel, Shift-click to
-- hide), in the tooltip actions' blue (ns.TipAction). Not with the game's controller UI on (no clicks of ours there).
function QP.CQATooltip(tip, quests)
  local g, st = G(), S()
  if not (tip and quests and #quests > 0 and st and QP.MapCQA()) then return end
  if g and g.ControllerUI and g.ControllerUI() then return end
  if not ns.TipAction then return end
  ns.TipAction(tip, L["Right-click: quest details"])
  if st.questAreaShiftClick ~= false then ns.TipAction(tip, L["Shift-click: hide this quest's area"]) end
end

-- The map the world map shows, and its bounds (world yards), or nil.
function QP.MapShown()
  local wm = WorldMap()
  local ok, id = pcall(function() return wm and wm.GetMapID and wm:GetMapID() end)
  local m = ok and id and ns.Maps and ns.Maps[id]
  if not (m and m.bounds) then return nil end
  return id, m.bounds, m
end
-- World spot (x, y) as the map's (u, v), 0-1 from its top-left (Layers.MapToWorld's other way).
function QP.WorldToUV(b, x, y)
  return (b[4] - y) / (b[4] - b[2]), (b[3] - x) / (b[3] - b[1])
end

-- Made once the world map is there (GPSFrame's G.HookWorldMap): our layer on its canvas, its tick, the right-click.
function QP.HookGameMap()
  if QP.map then return true end
  local g = G()
  if not CreateFrame or (g and g.clone) then return false end
  local child = GameCanvas()
  if not child then return false end
  local layer = CreateFrame("Frame", nil, child)
  layer:SetAllPoints(child)
  layer:EnableMouse(false) -- (the map's own clicks and drags stay the map's)
  layer.agpsNotIcon = true
  QP.map = { layer = layer, lines = {}, fills = {}, nl = 0, nf = 0, wait = 0 }
  layer:SetScript("OnUpdate", function(_, dt) QP.MapTick(dt) end) -- (only while the world map is open)
  if ns.TimeScript then ns.TimeScript(layer, "OnUpdate", "quest areas on the world map") end
  return true
end

-- Each frame while the world map is open, every MAP_TICK: drawn, cleared or kept; the hover's tooltip; the click.
function QP.MapTick(dt)
  local m = QP.map
  if not m then return end
  m.wait = m.wait - (dt or 0)
  if m.wait > 0 then return end
  m.wait = QP.MAP_TICK
  QP.CQAPause()
  local cqa = QP.MapCQA()
  local on = not cqa and QP.MapOn()
  QP.MapClicks(on or cqa ~= nil)
  if not on then
    if m.nl > 0 or m.nf > 0 then QP.MapClear() end
    if cqa then m.blobsHidden = nil else QP.MapBlobs(false) end -- (with it on, the game's own areas are its to hide)
    QP.MapHover(false)
    return
  end
  local id, b = QP.MapShown()
  local child = GameCanvas()
  if not (id and child) then
    QP.MapClear()
    return
  end
  -- (over the map's art and its explored areas, another map addon's stitched art too; under its icons)
  local g = G()
  local level = (child:GetFrameLevel() or 0) + 2
  if g and g.NoMapArtTop then
    local ok, v = pcall(g.NoMapArtTop)
    if ok and type(v) == "number" and v > level then level = v end
  end
  if m.layer:GetFrameLevel() ~= level then m.layer:SetFrameLevel(level) end
  local w, h = child:GetWidth() or 0, child:GetHeight() or 0
  local now = GetTime()
  local sig = table.concat({ id, ns.Layers and ns.Layers.version or 0, math.floor(w), math.floor(h), QP.FillAlpha() }, ":")
  if sig ~= m.sig or not m.t or now - m.t > QP.MAP_REFRESH then
    m.sig, m.t = sig, now
    QP.MapDraw(id, b, w, h)
  end
  QP.MapWidth()
  QP.MapBlobs(m.nl > 0)
  QP.MapHover(true)
end

-- The lines' width for the canvas's zoom now (the canvas is scaled as the map zooms; the lines on it with it).
function QP.MapWidth()
  local m = QP.map
  local wm = WorldMap()
  local ok, sc = pcall(function() return wm.GetCanvasScale and wm:GetCanvasScale() end)
  sc = ok and type(sc) == "number" and sc > 0 and sc or 1
  if m.scale == sc then return end
  m.scale = sc
  for i = 1, m.nl do m.lines[i]:SetThickness(QP.MAP_LINE_PX / sc) end
end

function QP.MapClear()
  local m = QP.map
  if not m then return end
  for i = 1, m.nl do m.lines[i]:Hide() end
  for i = 1, m.nf do m.fills[i]:Hide() end
  m.nl, m.nf, m.sig = 0, 0, nil
end

-- Map `id`'s areas (bounds `b`) on a `w` x `h` canvas: the zone's own and the player's zone's quests, as the GPS map has
-- them (hidden ones and an addon's filtered ones left out: Layers.EachArea).
function QP.MapDraw(id, b, w, h)
  local m, Lay = QP.map, ns.Layers
  if not (Lay and Lay.EachArea and w > 0 and h > 0) then return QP.MapClear() end
  local Geo = ns.Geo
  local cont = Geo and Geo.MapCont and Geo.MapCont(id)
  local maps = {}
  local o = ns.Maps[id]
  if (o.type or QP.MAP_ZONE_TYPE) >= QP.MAP_ZONE_TYPE then maps[1] = id end
  local pm = Geo and Geo.PlayerMap and Geo.PlayerMap()
  if pm and pm ~= id then maps[#maps + 1] = pm end
  local c = QP.MAP_COLOR
  local fa = QP.FillAlpha()
  local nl, nf = 0, 0
  local layer = m.layer
  local sc = m.scale or 1
  local function line(x1, y1, x2, y2)
    local u1, v1 = QP.WorldToUV(b, x1, y1)
    local u2, v2 = QP.WorldToUV(b, x2, y2)
    nl = nl + 1
    local l = m.lines[nl]
    if not l then
      l = layer:CreateLine(nil, "OVERLAY")
      l:SetColorTexture(c[1], c[2], c[3], 0.9)
      m.lines[nl] = l
    end
    l:SetThickness(QP.MAP_LINE_PX / sc)
    l:SetStartPoint("TOPLEFT", layer, u1 * w, -v1 * h)
    l:SetEndPoint("TOPLEFT", layer, u2 * w, -v2 * h)
    l:Show()
  end
  local function fill(x1, y1, x2, y2)
    local u1, v1 = QP.WorldToUV(b, x2, y2)
    local u2, v2 = QP.WorldToUV(b, x1, y1)
    nf = nf + 1
    local t = m.fills[nf]
    if not t then
      t = layer:CreateTexture(nil, "BACKGROUND")
      m.fills[nf] = t
    end
    if t.agpsFill ~= fa then
      t:SetColorTexture(c[1], c[2], c[3], fa)
      t.agpsFill = fa
    end
    t:ClearAllPoints()
    t:SetPoint("TOPLEFT", layer, "TOPLEFT", math.min(u1, u2) * w, -math.min(v1, v2) * h)
    t:SetSize(math.abs(u2 - u1) * w, math.abs(v2 - v1) * h)
    t:Show()
  end
  if cont and #maps > 0 then
    local cx, cy = (b[1] + b[3]) / 2, (b[2] + b[4]) / 2
    local reach = math.max(b[3] - b[1], b[4] - b[2])
    local ok, err = pcall(Lay.EachArea, cont, cx, cy, reach, maps, line, fill)
    if not ok and G() and G().LogError then G().LogError("quest areas on the world map", err) end
  end
  for i = nl + 1, m.nl do m.lines[i]:Hide() end
  for i = nf + 1, m.nf do m.fills[i]:Hide() end
  m.nl, m.nf = nl, nf
end

-- The game's own filled areas unseen while ours are drawn on its map (`hide`), seen again after.
function QP.MapBlobs(hide)
  local m, wm = QP.map, WorldMap()
  if not (m and wm and wm.EnumeratePinsByTemplate) or (not hide and not m.blobsHidden) then return end
  m.blobsHidden = hide or nil
  local a = hide and 0 or 1
  for _, tmpl in ipairs(QP.BLOB_PINS) do
    pcall(function()
      for pin in wm:EnumeratePinsByTemplate(tmpl) do
        if pin:GetAlpha() ~= a then pin:SetAlpha(a) end
      end
    end)
  end
end

-- The pointer's spot on the shown map (u, v), or nil.
function QP.MapCursor()
  local wm = WorldMap()
  if wm and wm.GetNormalizedCursorPosition then
    local ok, u, v = pcall(wm.GetNormalizedCursorPosition, wm)
    if ok and type(u) == "number" and type(v) == "number" then return u, v end
  end
  local child = GameCanvas()
  if not child then return nil end
  local l, t, s = child:GetLeft(), child:GetTop(), child:GetEffectiveScale()
  local w, h = child:GetWidth(), child:GetHeight()
  if not (l and t and s and s > 0 and w and w > 0 and h and h > 0) then return nil end
  local mx, my = GetCursorPosition()
  return (mx / s - l) / w, (t - my / s) / h
end
-- The open quests whose (shown) areas hold spot (u, v) of the shown map; sorted.
function QP.MapQuestsAt(u, v)
  local Lay, quests = ns.Layers, {}
  local id = QP.MapShown()
  if not (id and u and v and Lay and Lay.QuestsAt and u >= 0 and u <= 1 and v >= 0 and v <= 1) then return quests end
  local x, y, cont = Lay.MapToWorld(id, u, v)
  if not x then return quests end
  local filtered = Lay.QuestShown and next(Lay.questFilters or {})
  for _, q in ipairs(Lay.QuestsAt(cont, x, y) or {}) do
    if not filtered or Lay.QuestShown(q) then quests[#quests + 1] = q end
  end
  table.sort(quests)
  return quests
end

-- Hovering one of our areas on the game's map: its quests, as on the GPS map, and that a right-click opens the panel.
function QP.MapHover(on)
  local m = QP.map
  local tip = rawget(_G, "GameTooltip")
  if not (m and tip) then return end
  local owned = tip:IsShown() and tip:GetOwner() == m.layer
  local _, box = GameCanvas()
  local over = on and box and box:IsMouseOver() and not (QP.IsShown() and QP.frame:IsMouseOver())
  if over and tip:IsShown() and not owned then return end -- (another tooltip has it: a pin's)
  local quests = over and QP.MapQuestsAt(QP.MapCursor()) or {}
  if #quests == 0 then
    if owned and m.tipKey then tip:Hide() end
    m.tipKey = nil
    return
  end
  local key = table.concat(quests, ",")
  if owned and key == m.tipKey then return end
  m.tipKey = key
  tip:SetOwner(m.layer, "ANCHOR_CURSOR")
  for i, q in ipairs(quests) do
    if i > 1 then tip:AddLine(" ") end
    ns.Layers.AddQuestToTooltip(tip, q)
  end
  if ns.TipAction then ns.TipAction(tip, L["Right-click: quest details"]) end
  tip:Show()
end

-- The world map's canvas click handler (the game asks it before its own click: true, the click was ours). Only while
-- our areas are drawn there, and never with the game's controller UI on (anything of ours in the map's own code there
-- ends in a forbidden action, GPSFrame's G.WorldMapWanted).
function QP.MapClicks(on)
  local m, wm, g = QP.map, WorldMap(), G()
  on = on and not (g and g.ControllerUI and g.ControllerUI()) and true or false
  if not (m and wm) or m.clicks == on then return end
  if on and type(wm.AddCanvasClickHandler) == "function" then
    -- (the game calls it with the button and the pointer's spot on the map, 0-1: no map first; taken either way)
    m.onClick = m.onClick or function(a, b, c, d)
      if type(a) ~= "string" then a, b, c = b, c, d end
      local ok, r = pcall(QP.MapClick, a, b, c)
      return ok and r == true
    end
    m.clicks = pcall(wm.AddCanvasClickHandler, wm, m.onClick, QP.MAP_CLICK_PRIORITY) and true or false
  elseif not on and m.onClick and type(wm.RemoveCanvasClickHandler) == "function" then
    pcall(wm.RemoveCanvasClickHandler, wm, m.onClick, QP.MAP_CLICK_PRIORITY)
    m.clicks = false
  end
end
-- A click on the game's map at (u, v) (the canvas's own, or the pointer's): a right-click over our areas toggles the
-- panel there (its first quest's), the map's step out not taken. True when it was ours.
-- On Colorized Quest Areas' areas (QP.MapCQA): its quests there, and a Shift + left-click hides their areas (here and
-- there, Layers.ToggleQuestArea; Options > Map's `questAreaShiftClick`), as on the GPS map.
function QP.MapClick(button, u, v)
  local cqa = QP.MapCQA()
  if not (cqa or QP.MapOn()) then return false end
  local shift = cqa and button == "LeftButton" and IsShiftKeyDown and IsShiftKeyDown()
  if button ~= "RightButton" and not shift then return false end
  if type(u) ~= "number" or type(v) ~= "number" then u, v = QP.MapCursor() end
  local quests
  if cqa then
    local wm = WorldMap()
    local okm, id = pcall(function() return wm:GetMapID() end)
    local ok, got = pcall(cqa.QuestsAt, okm and id or nil, u, v)
    quests = ok and type(got) == "table" and got or {}
  else
    quests = QP.MapQuestsAt(u, v)
  end
  if #quests == 0 then return false end
  if shift then
    local st, Lay = S(), ns.Layers
    if (st and st.questAreaShiftClick == false) or not (Lay and Lay.ToggleQuestArea) then return false end
    for _, id in ipairs(quests) do
      if not Lay.QuestAreaHidden(id) then Lay.ToggleQuestArea(id) end
    end
    local g = G()
    if g and g.Redraw then g.Redraw() end
    local tip = rawget(_G, "GameTooltip")
    if tip and tip.Hide then tip:Hide() end -- (its quests' tooltip: their areas are gone)
    return true
  end
  return QP.Toggle(quests[1], "gamemap")
end

-- (the world map there already as this file loads: hooked now; else as GPSFrame hooks it, G.HookWorldMap)
if ns.GPS and ns.GPS.wmHooked then pcall(QP.HookGameMap) end
