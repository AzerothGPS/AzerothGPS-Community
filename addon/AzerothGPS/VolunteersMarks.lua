-- Map marks in Report a Problem (1.4.10, Track C item 3, Kooki3z: "let players drop up to 20 marks on the map ...
-- that go with the report into the road watcher pipeline"). With the report window open, Mark the Map puts it aside
-- and the map takes marks: a left click (not a drag) on the map drops one of the kind picked in the bar ("Road
-- missing", "Wall here", "Can't pass", "Wrong floor", "Other") where it was clicked, on the level the map shows and the
-- floor it shows there (GPSFrame's G.ReportMarkSpot); a right-click on a mark takes it off; Undo the last; Done brings
-- the report back. A controller: A drops one at the crosshair, X takes the last off, Y the next kind, B done (Pad.lua's
-- Pad.MarkRun). At most M.MAX a report. The GPS window and the game's world map alike (the map's own frame, either way).
--
-- Drawn on our own map's layers only (G.keepLayer: plain buttons of ours, a colored dot and its number), never on the
-- game's map pins or data providers (taint). They go with the report as lines of its debug text, right under its
-- first line so the website's cut (V.REPORT_DEBUG_MAX) never takes them (M.WithMarks), each strictly
--   mark <n>: kind=<kind> cont=<level> x=<x> y=<y> z=<z or ->
-- (world yards, one decimal; app/azerothgps/volunteers.py's marks_of reads them back for the filed issue and the
-- road fixers' GeoJSON, `agps volunteers reports --marks-out`). Cleared when the report is sent, cancelled or opened
-- again. Volunteers only, as the Report button is.
local _, ns = ...
local L = ns.L or setmetatable({}, { __index = function(_, k) return k end })

local M = {}
ns.ReportMarks = M

M.MAX = 20
M.KINDS = { "road", "wall", "blocked", "floor", "other" }
M.COLORS = { road = { 1, 0.6, 0.1 }, wall = { 0.9, 0.15, 0.15 }, blocked = { 0.75, 0.3, 0.95 },
  floor = { 0.2, 0.65, 1 }, other = { 0.85, 0.85, 0.85 } }
M.PIN_UNITS = 16 -- (a mark's dot, UI units, grown with the map's icon size)
M.BAR_W, M.BAR_H = 640, 74
M.marks = {}
M.kind = "road"
M.on = false
local pins = {}
local bar

function M.Label(kind)
  return ({ road = L["Road missing"], wall = L["Wall here"], blocked = L["Can't pass"], floor = L["Wrong floor"],
    other = L["Other"] })[kind] or tostring(kind)
end
local function Known(kind)
  for _, k in ipairs(M.KINDS) do if k == kind then return true end end
  return false
end
local function Redraw()
  local G = ns.GPS
  if G and G.Redraw then G.Redraw() end
end

-- The bar's count and buttons as the marks are now, and the report window's line under its box.
function M.Refresh()
  if bar then
    bar.count:SetText(string.format("%d/%d", #M.marks, M.MAX))
    for _, b in ipairs(bar.kinds) do
      if b.SetSelected then b:SetSelected(b.kind == M.kind) end
    end
    if bar.undo.SetEnabled then bar.undo:SetEnabled(#M.marks > 0) end
    local P = ns.Pad
    local pad = P and P.used and P.ActionLabel
    bar.hint:SetText(pad and string.format(L["%s: Drop Mark   %s: Undo   %s: Next Kind   %s: Done"], P.ActionLabel("select"),
      P.ActionLabel("remove"), P.ActionLabel("menu"), P.ActionLabel("back"))
      or L["Click the map to drop a mark. Right-click a mark to remove it."])
  end
  local V = ns.Volunteers
  if V and V.MarksChanged then V.MarksChanged() end
end

-- A mark dropped: false when the report has its M.MAX already (said once), or the spot isn't one.
function M.Add(level, x, y, z, kind)
  if type(level) ~= "number" or type(x) ~= "number" or type(y) ~= "number" then return false end
  if #M.marks >= M.MAX then
    ns.Print(string.format(L["A report takes at most %d map marks."], M.MAX))
    return false
  end
  kind = Known(kind) and kind or M.kind
  M.marks[#M.marks + 1] = { cont = level, x = x, y = y, z = type(z) == "number" and z or nil, kind = kind }
  M.Refresh()
  Redraw()
  return true
end
function M.Remove(i)
  if not M.marks[i] then return false end
  table.remove(M.marks, i)
  M.Refresh()
  Redraw()
  return true
end
function M.Undo() return M.Remove(#M.marks) end
-- The next kind (the controller's Y), round at the end.
function M.NextKind()
  for i, k in ipairs(M.KINDS) do
    if k == M.kind then
      M.kind = M.KINDS[i % #M.KINDS + 1]
      break
    end
  end
  M.Refresh()
  return true
end
function M.SetKind(kind)
  if Known(kind) then M.kind = kind end
  M.Refresh()
end

-- Every mark gone and the marking over (a report sent, cancelled, closed, or opened afresh).
function M.Reset()
  local had = #M.marks > 0 or M.on
  M.marks = {}
  M.on = false
  if bar then bar:Hide() end
  if had then Redraw() end
  M.Refresh()
end

-- The marks as the report's lines (none: nothing).
function M.Lines()
  local out = {}
  if #M.marks == 0 then return out end
  out[1] = string.format("marks (%d):", #M.marks)
  for i, m in ipairs(M.marks) do
    out[#out + 1] = string.format("  mark %d: kind=%s cont=%d x=%.1f y=%.1f z=%s", i, m.kind, m.cont, m.x, m.y,
      m.z and string.format("%.1f", m.z) or "-")
  end
  return out
end
-- The report's text with the marks' lines under its first line, cut at a line to what the website keeps.
function M.WithMarks(debug)
  debug = tostring(debug or "")
  local lines = M.Lines()
  if #lines == 0 then return debug end
  local head, rest = debug:match("^([^\n]*)\n(.*)$")
  if not head then head, rest = debug, "" end
  local text = head .. "\n" .. table.concat(lines, "\n") .. (rest ~= "" and ("\n" .. rest) or "")
  local max = ns.Volunteers and ns.Volunteers.REPORT_DEBUG_MAX or 6000
  if #text > max then
    local cut = text:sub(1, max - 8)
    cut = cut:match("^(.*)\n") or cut
    text = cut .. "\n(cut)"
  end
  return text
end

-- Marking: the report window aside, the bar up. False with no report open.
function M.Start()
  local V = ns.Volunteers
  local panel = V and V.panel
  if not (panel and panel:IsShown()) then return false end
  local G = ns.GPS
  if G and G.drawMode and G.StopDrawing then G.StopDrawing() end -- (a farming area being drawn: not both at once)
  local K = ns.PadKeys
  if K and K.open and K.Close then K.Close() end
  M.on = true
  panel:Hide()
  M.Bar():Show()
  M.Refresh()
  local P = ns.Pad
  if P and P.bound and P.ShowMarks then pcall(P.ShowMarks, true) end -- (the controller's legend: the marking's)
  Redraw()
  return true
end
-- Done: the bar gone, the report window back (its marks said under its box).
function M.Done()
  if not M.on then return false end
  M.on = false
  if bar then bar:Hide() end
  local V = ns.Volunteers
  local panel = V and V.panel
  if panel then
    panel:Show()
    if panel.Raise then panel:Raise() end
  end
  M.Refresh()
  local P = ns.Pad
  if P and P.bound and P.ShowMarks then pcall(P.ShowMarks, true) end
  return true
end

-- A plain left click on the map while marking (GPSFrame's G.ReportMarkClick): a mark there. True when taken.
function M.MapClick(x, y, level, z)
  if not M.on then return false end
  M.Add(level, x, y, z, M.kind)
  return true -- (taken even when full: no stop or zone opened by it)
end

-- The bar: what to do, the kinds (one picked), the count, Undo and Done.
function M.Bar()
  if bar then return bar end
  local V = ns.Volunteers
  -- (an AzerothGPS window, ns.Window: the map's frame and its close X; closed (X, Escape): the marking done)
  local f = ns.Window("AzerothGPSReportMarksBar", M.BAR_W, M.BAR_H + 30, L["Mark the Map"],
    ns.POPUP_OVER_STRATA or (V and V.REPORT_STRATA) or "FULLSCREEN_DIALOG")
  f:ClearAllPoints()
  f:SetPoint("TOP", UIParent, "TOP", 0, -60)
  f:HookScript("OnHide", function() if M.on then M.Done() end end)
  local top = f.top or -28
  local hint = f:CreateFontString(nil, "ARTWORK", "GameFontHighlightSmall")
  hint:SetPoint("TOPLEFT", 12, top - 6)
  hint:SetPoint("RIGHT", -70, 0)
  hint:SetJustifyH("LEFT")
  f.hint = hint
  local count = f:CreateFontString(nil, "ARTWORK", "GameFontNormalSmall")
  count:SetPoint("TOPRIGHT", -12, top - 6)
  f.count = count
  local Gold = V and V.GoldButton
  f.kinds = {}
  local bw, gap = 88, 4
  for i, k in ipairs(M.KINDS) do
    local b = Gold(f, M.Label(k), bw, false, "GameFontNormalSmall")
    b:SetPoint("BOTTOMLEFT", 12 + (i - 1) * (bw + gap), 12)
    b.kind = k
    b:SetScript("OnClick", function(self) M.SetKind(self.kind) end)
    f.kinds[i] = b
  end
  local done = Gold(f, L["Done"], 70, true)
  done:SetPoint("BOTTOMRIGHT", -12, 12)
  done:SetScript("OnClick", function() M.Done() end)
  f.done = done
  local undo = Gold(f, L["Undo"], 70, false)
  undo:SetPoint("RIGHT", done, "LEFT", -6, 0)
  undo:SetScript("OnClick", function() M.Undo() end)
  f.undo = undo
  f:Hide()
  bar = f
  M.bar = f
  return f
end

-- A mark's pin: a dot of its kind's color in a white ring, its number on it; right-click takes it off.
local function Pin(i)
  local b = pins[i]
  if b then return b end
  local G = ns.GPS
  local parent = G.keepLayer
  b = CreateFrame("Button", nil, parent)
  b:SetFrameLevel(parent:GetFrameLevel() + 3)
  b.edge = b:CreateTexture(nil, "ARTWORK")
  b.edge:SetAllPoints()
  b.edge:SetColorTexture(1, 1, 1, 1)
  b.dot = b:CreateTexture(nil, "OVERLAY") -- (inset from the ring on whole pixels each redraw, M.Draw)
  if G.MakeRound then
    G.MakeRound(b, b.edge)
    G.MakeRound(b, b.dot)
  end
  b.num = b:CreateFontString(nil, "OVERLAY", "GameFontHighlightSmall")
  b.num:SetPoint("CENTER", 0, 0)
  b:RegisterForClicks("RightButtonUp")
  b:SetScript("OnClick", function(self, button)
    if button == "RightButton" then M.Remove(self.index) end
  end)
  b:SetScript("OnEnter", function(self)
    local m = M.marks[self.index]
    if not m then return end
    GameTooltip:SetOwner(self, "ANCHOR_RIGHT")
    GameTooltip:SetText(string.format(L["Map mark %d: %s"], self.index, M.Label(m.kind)), 1, 1, 1)
    GameTooltip:AddLine(L["Right-click: remove this mark"], 0.4, 0.8, 1)
    GameTooltip:Show()
  end)
  b:SetScript("OnLeave", GameTooltip_Hide)
  pins[i] = b
  return b
end
M.Pins = function() return pins end -- (for the tests)

-- Each redraw (GPSFrame's, after the stops' pins): the marks on the level in view, at their spots.
function M.Draw(cx, cy, rot, s, viewCont)
  local G, Geo = ns.GPS, ns.Geo
  local n = 0
  local canvas = G and G.Canvas and G.Canvas()
  if #M.marks > 0 and canvas and G.keepLayer and G.markLayer and not (G.Held and G.Held()) then
    local half = canvas:GetWidth() / 2
    local grow = G.IconGrow and G.IconGrow() or 1
    -- (on whole screen pixels, as the party's pins: the pin's size (even, so its middle is on one), its ring's inset
    -- and its spot. At a fraction of a pixel the round-masked dot and ring shimmered and dropped out as the map slid
    -- under them, the player moving or the map zooming: Kooki3z 2026-12-08, item 222, "the marks flash")
    local ppu = ns.PixelsPerUnit and ns.PixelsPerUnit(G.markLayer:GetEffectiveScale()) or 1
    local px = math.max(8, 2 * math.floor(M.PIN_UNITS * grow * ppu / 2 + 0.5))
    local size, inset = px / ppu, 2 / ppu
    for i, m in ipairs(M.marks) do
      local x, y = Geo.ToContinent(m.cont, m.x, m.y, viewCont)
      if x then
        local dx, dy = Geo.ScreenOffset(cx, cy, x, y)
        local sx, sy = Geo.Rotate(dx * s, dy * s, rot)
        if math.abs(sx) <= half and math.abs(sy) <= half then
          n = n + 1
          local b = Pin(n)
          if b.kind ~= m.kind then -- (the masked dot's color set again only when it changes)
            local c = M.COLORS[m.kind] or M.COLORS.other
            b.dot:SetColorTexture(c[1], c[2], c[3], 1)
            b.kind = m.kind
          end
          if b.index ~= i then
            b.num:SetText(tostring(i))
            b.index = i
          end
          if b.size ~= size then
            b:SetSize(size, size)
            b.size = size
          end
          if b.inset ~= inset then
            b.dot:ClearAllPoints()
            b.dot:SetPoint("TOPLEFT", inset, -inset)
            b.dot:SetPoint("BOTTOMRIGHT", -inset, inset)
            b.inset = inset
          end
          local ax, ay = sx, sy
          if G.SnapPoint then ax, ay = G.SnapPoint(G.markLayer, sx, sy) end
          b:SetPoint("CENTER", G.markLayer, "CENTER", ax, ay) -- (its one anchor: replaced, no ClearAllPoints first)
          b:Show()
        end
      end
    end
  end
  for i = n + 1, #pins do pins[i]:Hide() end
  return n
end
