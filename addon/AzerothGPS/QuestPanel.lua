-- AzerothGPS: the quest info panel (item 226, Kooki3z 2026-12-08, for 1.4.10): right-click a quest's area or one of its
-- objective icons on the map (the GPS map's window, the map out of the square, and the GPS map in the game's world map
-- alike: one map frame) and a small panel at the map's top-left shows the quest's own text: title and level, its
-- objectives with progress, and its description (the quest log's, for a quest in the log; else Questie's objectives text
-- with it installed). A dark see-through panel with a thin border, as the GPS window. The wheel over it scrolls it, never
-- zooming the map; dragged with the left button anywhere inside the map, kept there per map mode (the GPS map, or in the
-- game's world map) account-wide; closed by its X, Escape, or right-clicking the same quest again (another quest: its
-- text instead). With a controller: Select (the map's "click" control, LB by default) over a quest's area at the
-- crosshair opens it, and while it's open the D-pad's up and down scroll it.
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

local function G() return ns.GPS end
local function S() return ns.settings and ns.settings.gps end
local function Known(v) return v ~= nil and not (ns.IsSecret and ns.IsSecret(v)) end

-- A top-left offset (`x` right, `y` down from the map's top-left) kept so a `w` x `h` panel stays inside a `cw` x `ch` map.
function QP.Clamp(x, y, w, h, cw, ch)
  x = math.max(0, math.min(x, math.max(0, cw - w)))
  y = math.max(0, math.min(y, math.max(0, ch - h)))
  return x, y
end

-- The map mode its spot is kept for: "worldmap" (the GPS map in the game's world map) or "gps" (its own window).
function QP.Mode()
  local g = G()
  return g and g.WorldMapHosted and g.WorldMapHosted() and "worldmap" or "gps"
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
  local kept = st and st.questPanelPos and st.questPanelPos[QP.Mode()]
  local x, y = QP.INSET, QP.INSET
  if type(kept) == "table" and tonumber(kept[1]) and tonumber(kept[2]) then x, y = kept[1], kept[2] end
  return QP.Clamp(x, y, f:GetWidth(), f:GetHeight(), canvas:GetWidth(), canvas:GetHeight())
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
  st.questPanelPos[QP.Mode()] = { math.floor(x + 0.5), math.floor(y + 0.5) }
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
  f:SetToplevel(true)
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
  f:SetScript("OnUpdate", function() if QP.drag then QP.DragTo() end end)
  if ns.TimeScript then ns.TimeScript(f, "OnUpdate", "quest panel") end
  f:SetScript("OnEvent", function() if f:IsShown() and QP.id then QP.Fill(QP.id, true) end end)
  f:RegisterEvent("QUEST_LOG_UPDATE") -- (its objectives' progress as it changes)
  f:SetScript("OnHide", function() QP.id, QP.drag = nil, nil end)
  f:Hide()
  if UISpecialFrames then table.insert(UISpecialFrames, "AzerothGPSQuestPanel") end -- (Escape closes it)
  QP.frame, QP.canvas = f, canvas
  return f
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
    canvas:GetHeight())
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

function QP.Show(id)
  local f = QP.Frame()
  if not (f and id) then return false end
  local was = f:IsShown()
  QP.Fill(id)
  if not was then
    Place(f, QP.canvas, Spot(f, QP.canvas))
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
function QP.Toggle(id)
  if not id then return false end
  if QP.IsShown() and QP.id == id then
    QP.Hide()
    return true
  end
  return QP.Show(id)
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
