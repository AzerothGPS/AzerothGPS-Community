-- The direction arrow (TomTom style), two panels (asked 2026-10-30): the arrow (AzerothGPSArrow, a big arrow along the
-- route) and the directions (AzerothGPSDirections: the next maneuver, "Turn left in 120 yd", "toward Razor Hill", the
-- stop it leads to with its distance and ETA, the maneuver after and the later stops; or the stops alone,
-- `dirStopsOnly`). Snapped (`arrowSnap`) the arrow sits on a side of the directions (`arrowSide`) and the two move as
-- one; apart, each is placed on its own (`arrowFreePoint`, `dirPoint`). Dragged, the arrow comes off the directions, and
-- dropped against a side of them it snaps there (A.SnapSide; asked 2026-10-30: "support snapping and detaching").
-- Sizes: `arrowPx`, `dirTextScale`. Toggles: `arrowShown` the arrow, `dirShown` the directions text, each on its own
-- (Kooki3z 2026-11-24); gps.arrow either of them (both off: no window). The arrow alone hidden while the directions show
-- (A.Hidden).
local _, ns = ...
local L = ns.L or setmetatable({}, { __index = function(_, k) return k end }) -- (the game's language: Locales.lua)
local Format = ns.Format or string.format
local Geo = ns.Geo

local A = {}
ns.Arrow = A

local ARROW_ATLAS = "ui-hud-minimap-arrow-questtracking-2x"
local ARROW_FILE = "Interface\\Minimap\\MinimapArrow"
local TEXT_EVERY = 0.25 -- seconds between text updates (the arrow itself turns every frame)

local frame, dir, arrow, ink, slot, bang, dist, line1, line2, line3, line4, grip, stale
-- the route's first step a hearthstone or teleport: its icon where the arrow is, glowing (pulsing like
-- the quest route's remake button), and over it its button, clear (GPSFrame's NewUseButton: a click uses it)
local useBtn, useIcon, useGlow
local SPRINT_ICON = "Interface\\Icons\\Ability_Rogue_Sprint" -- the quest route button's
local QUEST_ICON = "Interface\\GossipFrame\\AvailableQuestIcon" -- the "!" in a quest area
local rows = {} -- the later stops, as many as fit the directions' height
local rowsUnder -- the text line the rows go under (line4; line1 with the stops alone)
local ROW_H = 14 -- a row's height at text size 100%
local path, maneuvers, textWait = nil, nil, 0
local svBtn -- (the Play button of StreetView's offer on a flight: A.SvOffer)
local lastSet = {} -- (the rotation, color and jump icon as last set: not set again while unchanged)
A.BUSY_REDRAW_MS = 25 -- (a redraw of the map this long: the text waits a frame, once)
A.SET_ROT = 0.005 -- radians the facing turns before the arrow is set again (about a third of a degree)
local jumpIcon

A.ARROW_PX = 58 -- the arrow's size by default (arrowPx; Options > Directions, ARROW_PX_MIN to ARROW_PX_MAX)
A.ARROW_PX_MIN, A.ARROW_PX_MAX = 32, 128
A.PAD = 8 -- the arrow panel's margin round the arrow
A.SIDES = { left = true, right = true, top = true, bottom = true }
-- (the one window before the two panels, 1.1.9: its arrow column, 8 + 58 + 8, left of the text)
A.OLD_COLUMN = 74

local function S() return ns.settings.gps end
-- opacity: full, or the combat setting in combat
-- (and Hide the direction arrow in combat's fade, item 276: A.CombatFade's share)
local function Alpha()
  return (ns.inCombat and (S().arrowCombatAlpha or 1) or 1) * (A.combatFade and A.combatFade.k or 1)
end
local function Px() return math.max(A.ARROW_PX_MIN, math.min(A.ARROW_PX_MAX, S().arrowPx or A.ARROW_PX)) end
local function K(n) return n * Px() / A.ARROW_PX end -- (a size in the arrow panel at the default arrow, scaled)
local function TextScale() return math.max(0.5, math.min(2, S().dirTextScale or 1)) end
local function RowH() return ROW_H * TextScale() end
local function IconPx(n) return math.floor(n * TextScale() + 0.5) end
local function Side()
  local s = S().arrowSide
  return A.SIDES[s] and s or "left"
end
-- snapped: with the directions hidden, the arrow is placed on its own
local function Snapped() return S().arrowSnap ~= false and S().dirShown ~= false end
A.Snapped = Snapped
-- The arrow hidden, the directions alone (Arrow side "Hide", asked 2026-11-17: "a fifth option that is 'Hide' that
-- hides the arrow"). Only while the directions show: with them hidden too the arrow shows, never an empty window (the
-- whole of it off is "Show direction arrow"). Its panel stays shown (its OnUpdate keeps the text going) at alpha 0 and
-- click-through, and shows anyway while the route's first step is a hearthstone or teleport: its button is there.
local function Hidden() return S().arrowShown == false and S().dirShown ~= false end
A.Hidden = Hidden
-- The directions' least height: snapped on its left or right, the arrow's column
local function MinHeight()
  local side = Side()
  return (Snapped() and not Hidden() and (side == "left" or side == "right")) and Px() + 2 * A.PAD or 40
end

local function PointOf(f)
  local p, rel, rp, x, y = f:GetPoint(1)
  return { p, rel and rel:GetName() or "UIParent", rp, x, y }
end
local function SavePositions()
  S().dirPoint = PointOf(dir)
  if not Snapped() then S().arrowFreePoint = PointOf(frame) end
end

-- The side of the directions the arrow was dropped against: within SNAP_PX of it and beside it along that side; nil
-- for none. a, d: { left, right, top, bottom } of the arrow and the directions on the screen (y up).
A.SNAP_PX = 24
function A.SnapSide(a, d)
  local best, gap = nil, A.SNAP_PX
  local beside = a.bottom < d.top and a.top > d.bottom -- (overlapping up and down: left or right of it)
  local over = a.left < d.right and a.right > d.left -- (overlapping across: above or below it)
  for _, c in ipairs({ { "left", a.right - d.left, beside }, { "right", a.left - d.right, beside },
    { "top", a.bottom - d.top, over }, { "bottom", a.top - d.bottom, over } }) do
    if c[3] and math.abs(c[2]) <= gap then best, gap = c[1], math.abs(c[2]) end
  end
  return best
end
local function Rect(f)
  local l, r, t, b = f:GetLeft(), f:GetRight(), f:GetTop(), f:GetBottom()
  if not (l and r and t and b) then return nil end
  return { left = l, right = r, top = t, bottom = b }
end
local function RefreshOptions()
  if ns.Options and ns.Options.Refresh then ns.Options.Refresh() end
end

-- The old one window's place and size (arrowPoint, arrowSize) as the directions panel's: the text's part of it, so the
-- two snapped on the left are where the window was.
function A.FromOld(point, size)
  local p = type(point) == "table" and point or { "CENTER", "UIParent", "CENTER", 0, 0 }
  local w = type(size) == "table" and tonumber(size[1]) or 250
  local h = type(size) == "table" and tonumber(size[2]) or 86
  local at = tostring(p[1] or "CENTER")
  local shift = at:find("LEFT") and A.OLD_COLUMN or at:find("RIGHT") and 0 or A.OLD_COLUMN / 2
  return { p[1] or "CENTER", p[2] or "UIParent", p[3] or p[1] or "CENTER", (p[4] or 0) + shift, p[5] or 0 },
    { math.max(120, w - A.OLD_COLUMN), h }
end

-- A font string's size times k (its own size kept from the first time). SetTextScale where the client has it: SetFont
-- with the font object's file loses the font family's other alphabets, and Korean, Chinese and Russian text showed as
-- squares on an English client (the languages' screenshots, 2026-11-09).
local function ScaleText(fs, k)
  if fs.SetTextScale then
    fs:SetTextScale(k)
    return
  end
  if not fs.agpsFont then fs.agpsFont = { fs:GetFont() } end
  local f = fs.agpsFont
  if f[1] and f[2] then fs:SetFont(f[1], f[2] * k, f[3] or "") end
end

local function StopLabel(d, count)
  local icon = string.format("|T%s:%d|t ", ns.Nav.StopIcon(d), IconPx(14))
  -- (a guide's step that casts a spell or uses an item there: its icon by its name too, item 280; Nav's N.GuideCastIcon)
  if d.guideIcon then icon = icon .. string.format("|T%s:%d|t ", tostring(d.guideIcon), IconPx(14)) end
  if d.name then return icon .. d.name end
  return icon .. (count > 1 and string.format(L["stop %d"], 1) or L["destination"])
end
A.StopLabel = StopLabel -- (the tests)

local function Colored(l)
  if type(l) == "string" then return l end
  return string.format("|cff%02x%02x%02x%s|r", math.floor(l[2] * 255), math.floor(l[3] * 255), math.floor(l[4] * 255), l[1])
end

-- Make room for `want` rows under the text: the directions grow down past their saved size while needed (quest
-- objectives), and go back to it after. Kept in place by the top left corner meanwhile.
local function FitRows(want)
  -- (not while the player sizes it: set back to the saved height 4 times a second, the corner stuck, asked 2026-10-30)
  if A.sizing then return end
  local base = math.max((S().dirSize or { 296, 97 })[2], MinHeight())
  local top, lb = dir:GetTop(), rowsUnder:GetBottom()
  if not top or not lb then return end
  local h = want > 0 and math.max(base, (top - lb) + 8 + want * RowH()) or base
  if math.abs(dir:GetHeight() - h) < 0.5 then return end
  local p = dir:GetPoint(1)
  if p ~= "TOPLEFT" then
    local left = dir:GetLeft()
    dir:ClearAllPoints()
    dir:SetPoint("TOPLEFT", UIParent, "BOTTOMLEFT", left, top)
  end
  dir:SetHeight(h)
end

local function PlaceRow(i)
  local row = rows[i]
  row:ClearAllPoints()
  row:SetPoint("TOPLEFT", rowsUnder, "BOTTOMLEFT", 0, -4 - (i - 1) * RowH())
  row:SetPoint("RIGHT", dir, "RIGHT", -18, 0)
end
local function SetRowsUnder(fs)
  if rowsUnder == fs then return end
  rowsUnder = fs
  for i in ipairs(rows) do PlaceRow(i) end
end
local function Row(i)
  local row = rows[i]
  if not row then
    row = dir:CreateFontString(nil, "OVERLAY", "GameFontHighlightSmall")
    row:SetJustifyH("LEFT")
    row:SetWordWrap(false)
    ScaleText(row, TextScale())
    if ns.UIFont then ns.UIFont.Register(row) end -- (the UI's text style, UIFont.lua)
    rows[i] = row
    PlaceRow(i)
  end
  row:Show()
  return row
end

local function MoreStops(k)
  return string.format(k > 1 and L["|cff9d9d9d... %d more stops|r"] or L["|cff9d9d9d... %d more stop|r"], k)
end

-- Rows under the text line `under`: lines[from] on, as many as fit. `grow`: the directions grow to fit them all (quest
-- objectives); else they fill the height it has, the last saying how many more there are (`more(k)`).
-- (a farming loop with its progress bar, Nav's N.FarmBarInSteps: the bar in the "... N more stops" line's place, under
-- the last stop listed, as in the route panel; Kooki3z 2026-12-12, his screenshot: the panel had the bar, the directions
-- still "... 40 more stops". `more` given only for the stops' lists; the bar's height fixed, so nothing moves as it fills)
local function FarmBarRows()
  local G = ns.GPS
  return math.ceil(((G and G.FARM_BAR_H or 34) + 2) / RowH())
end
local function FillRows(lines, from, under, grow, more)
  SetRowsUnder(under)
  FitRows(grow and math.max(0, #lines - from + 1) or 0)
  local lb, fb = under:GetBottom(), dir:GetBottom()
  local fit = (lb and fb) and math.max(0, math.floor((lb - fb - 6) / RowH())) or 0
  local farm = more and ns.Nav.FarmBarInSteps and ns.Nav.FarmBarInSteps() and fit >= FarmBarRows()
  if farm then fit, more = fit - FarmBarRows(), nil end
  local n = 0
  for i = from, #lines do
    if n >= fit then break end
    n = n + 1
    local left = #lines - i + 1
    Row(n):SetText(more and n == fit and left > 1 and more(left) or Colored(lines[i]))
  end
  for k = n + 1, #rows do rows[k]:Hide() end
  if farm then A.farmUnder, A.farmN = under, n end -- (placed by A.SyncFarmBar, after the text)
  return true
end

-- The farming bar in the directions (FillRows left it room): G.MakeFarmBar's, filled by G.FillFarmBar (its text set
-- only when FarmSession's row is a new one, a count or a minute), placed again only when the rows above it change.
-- Hidden with no room left for it (A.farmUnder nil: every other look of the text). `mouse`: as the directions'.
function A.SyncFarmBar(mouse)
  local G, under, bar = ns.GPS, A.farmUnder, A.farmBar
  local row = under and ns.Farm and ns.Farm.Row and ns.Farm.Row()
  if not (row and G and G.MakeFarmBar and G.FillFarmBar) then
    if bar then bar:Hide() end
    return
  end
  if not bar then
    bar = G.MakeFarmBar(dir)
    A.farmBar = bar
  end
  local h = RowH()
  if bar.under ~= under or bar.n ~= A.farmN or bar.rowH ~= h then
    bar.under, bar.n, bar.rowH = under, A.farmN, h
    bar:ClearAllPoints()
    bar:SetPoint("TOPLEFT", under, "BOTTOMLEFT", 0, -6 - A.farmN * h)
    bar:SetPoint("RIGHT", dir, "RIGHT", -18, 0)
  end
  bar:EnableMouse(mouse and true or false)
  G.FillFarmBar(bar, row)
  bar:Show()
end

-- Lines { { text, r, g, b }, ... } into the four text lines, then rows below (the directions grow to fit them).
local function RenderLines(lines)
  for i, fs in ipairs({ line1, line2, line3, line4 }) do
    fs:SetText(lines[i] and Colored(lines[i]) or "")
  end
  return FillRows(lines, 5, line4, true)
end

-- The stops after the first, each with its distance and time from the stop before it
local function LaterStops(r, speed)
  local N, out = ns.Nav, {}
  for i = 2, #N.stops do
    local d, st = N.stops[i], r.stretches and r.stretches[i]
    local label = string.format("|T%s:%d|t %s", N.StopIcon(d), IconPx(12), d.name or string.format(L["stop %d"], i))
    out[#out + 1] = st and string.format("%d. %s  |cffffffff%s|r  |cffffd100%s|r", i, label, N.FormatDistance(st.walk),
      N.FormatTime(st.walk / speed + st.ride)) or string.format("%d. %s", i, label)
  end
  return out
end

-- In the stop's quest area (Nav's questing): a "!" and the objectives, one per line. Until
-- the stop's spot is reached the arrow still leads there (the "!" small beside it, the
-- distance small under it); after that just a big "!".
local function QuestText(px, py, cont)
  local N = ns.Nav
  local paused, r, d = N.QuestPaused(), N.route, N.dest
  local lines = N.QuestLines()
  for _, l in ipairs(N.areaQuests and N.QuestLines(N.areaQuests) or {}) do lines[#lines + 1] = l end
  -- where to after this: the next stop, with its distance from this one
  local nxt, st = N.stops[2], r and r.stretches and r.stretches[2]
  if nxt then
    local label = string.format("|T%s:%d|t %s", N.StopIcon(nxt), IconPx(12), nxt.name or string.format(L["stop %d"], 2))
    lines[#lines + 1] = { st and Format(L["Then: |cffffffff%s|r  %s"], N.FormatDistance(st.walk), label)
      or Format(L["Then: %s"], label), 0.75, 0.75, 0.75 }
  end
  bang:ClearAllPoints()
  bang:Show()
  bang:SetAlpha(1)
  if paused or not r or r.flying then
    -- (the spot reached, the route waiting: the small faded "!" at the arrow's top right, as with no route; asked
    -- 2026-11-15, "still shows a large one as well")
    path, maneuvers = nil, nil
    arrow:Hide()
    dist:Hide()
    bang:SetSize(K(22), K(22))
    bang:SetPoint("CENTER", arrow, "TOPRIGHT", -K(4), -K(4))
    bang:SetAlpha(0.5)
  else
    -- still leading to the spot: a smaller, fainter arrow (a little higher), "In quest
    -- area" and the yards to the spot under it; the "!" goes by the quest's title instead
    path = ns.Turns.Path(r)
    A.SmallArrow()
    arrow:ClearAllPoints()
    arrow:SetPoint("CENTER", slot, "CENTER", 0, K(10))
    dist:SetText(L["|cffbfbfbfIn quest area|r"] .. "\n" .. N.FormatDistance(r.walkYards))
    dist:Show()
    bang:Hide()
    if lines[1] then lines[1][1] = string.format("|T%s:%d|t %s", QUEST_ICON, IconPx(14), lines[1][1]) end
  end
  return RenderLines(lines)
end

-- (the arrow's use button, in the arrow's place: anchored to the arrow panel itself, as the map's to its panel,
-- not to the texture there: in the game it wasn't over the icon to click, 2026-10-01)
A.USE_PX = 28
local function PlaceUse(b)
  b:SetSize(A.USE_PX, A.USE_PX)
  -- (the slot's middle; anchored to UIParent there, following the panel: a protected frame can't be anchored to it)
  ns.AnchorSecure(b, frame, { { "CENTER", "CENTER" } })
end
-- (a fall spell's or item's, FallSpells.CastNow: placed and sized as the hearthstone's and the teleports', the one rule
-- for every use button (Kooki3z 2026-11-23: "should be rendered at scale and the same size as the hearthstone and portal
-- buttons", "for all these spells"), the arrow small above it as in a quest area (A.SmallArrow; "replace the arrow with
-- the button and show the arrow tiny above it")
local PlaceCast = PlaceUse
-- The arrow small and faint: a quest area's (its spot round the slot set by the caller), and above a fall spell's button.
A.SMALL_ARROW_ALPHA = 0.5
function A.SmallArrow()
  arrow:Show()
  arrow:SetSize(Px() / 2, Px() / 2)
  arrow:SetAlpha(A.SMALL_ARROW_ALPHA)
end
-- (the button's own icon is clear for a hearthstone or teleport, useIcon in the arrow's place being its picture; a fall
-- spell's button beside the arrow has no picture under it, so its own icon shows. Kooki3z 2026-11-23: "it says cast
-- slow fall, but I still don't have a spell button to click": it was there, clickable, and clear)
local function SetUse(t)
  local G = ns.GPS
  if not (useBtn and G and G.SetUseButton) then return end
  useBtn.clearIcon = not (t and t.fall) or nil
  G.SetUseButton(useBtn, t, t and t.fall and PlaceCast or PlaceUse)
  if G.UseIconAlpha then G.UseIconAlpha(useBtn) end
end
A.SetUse = SetUse

-- Standing on a stop that stays when reached (a guide's step, a boss, a quest stop waiting: Nav's N.StaysOnArrival), within
-- N.HOLD_YD of it (N.ArrivedHold, looked at every frame by Update; 1.4.4, Kooki3z: "switch to grey or blue flight arrow
-- and hold turning the arrow and say "Arrived" under the arrow in text until player moves away more than 2 yds again"):
-- the arrow the flight's blue, a little smaller and higher in its panel, held where it last pointed (Update turns it no
-- more), "Arrived" under it. Walked off the ring, the next look is as before, that frame: nothing about the route changes.
A.HELD_SCALE = 0.7
local function ShowArrived()
  A.heldShown = true
  arrow:SetVertexColor(0.6, 0.8, 1)
  arrow:SetSize(Px() * A.HELD_SCALE, Px() * A.HELD_SCALE)
  arrow:ClearAllPoints()
  arrow:SetPoint("CENTER", slot, "CENTER", 0, K(7))
  dist:SetText(L["|cff40ff40Arrived|r"])
  dist:Show()
  jumpIcon:Hide()
  lastSet.rot, lastSet.color, lastSet.jump = nil, nil, nil -- (off the ring: set again at once)
end

-- In a guide's quest step's area (Nav's N.GuideQuestHold; 1.4.5, Kooki3z: "arrow gets blue arrived look with quest "!"
-- indicator instead of rerouting in the same quest area over and over"): the Arrived look (ShowArrived: the flight's
-- blue, smaller, held where it last pointed) with the game's available quest "!" at its top right, "In the quest area"
-- in the same blue under it; the directions the step's name and its quests' objectives (N.GuideQuestLines). The guide
-- moving its waypoint round the area changes nothing here; walked out of the area, the next look routes again.
A.QUEST_HELD_TEXT = L["|cffffd100In the quest area|r"]:gsub("|cffffd100", "|cff99ccff")
local function QuestHeldText()
  local N = ns.Nav
  path, maneuvers = nil, nil
  arrow:SetAlpha(1)
  arrow:Show()
  ShowArrived()
  dist:SetText(A.QUEST_HELD_TEXT)
  bang:ClearAllPoints()
  bang:SetSize(K(22), K(22))
  bang:SetPoint("CENTER", arrow, "TOPRIGHT", -K(2), -K(2))
  bang:SetAlpha(1)
  bang:Show()
  A.questHeldShown = true
  local lines = N.GuideQuestLines()
  table.remove(lines, 1) -- (its "In the quest area": under the arrow already)
  return RenderLines(lines)
end

-- At a ride's boarding with the walk there done (1.4.6, item 216, Kooki3z 2026-12-03: "do the same thing with the
-- arrived paused blue arrow for routes boarding a flight at the flight master, arrow still spins within 2yds of the
-- flight master"): the walk ahead ending at a flight, zeppelin, boat or tram (the path's `ride`) and the player within
-- BOARD_HOLD_YD of its end (the flight master, the dock), on its level: the Arrived look (held, the flight's blue), what
-- to do there under it ("Talk to the flight master", "Board the boat"), instead of the arrow turning round and round
-- as the yards left go to 0. Held until BOARD_HOLD_LEAVE_YD away. Not a lift, portal or teleporter (walked onto or
-- into, just so: the arrow leads there), nor a hearthstone's or a mage's (their own). Looked at every frame (Update),
-- from the path as last worked out: no reroute.
A.BOARD_HOLD_YD, A.BOARD_HOLD_LEAVE_YD = 5, 6
A.BOARD_HOLD_TEXT = {
  flight = L["Talk to the flight master"],
  zeppelin = L["Board the zeppelin"],
  boat = L["Board the boat"],
  tram = L["Board the tram"],
}
function A.BoardHold(px, py, cont)
  local p = path
  local t = p and p.ends == "ride" and p.ride
  if not (t and px and A.BOARD_HOLD_TEXT[t[8]]) or t.use or t.ask then return nil end
  local N = ns.Nav
  if (N.PlayerLevel and N.PlayerLevel(cont) or cont) ~= p.cont then return nil end
  local n = #p.pts
  if n < 2 then return nil end
  local r = A.boardHeld and A.BOARD_HOLD_LEAVE_YD or A.BOARD_HOLD_YD
  if (p.pts[n - 1] - px) ^ 2 + (p.pts[n] - py) ^ 2 > r * r then return nil end
  return t[8]
end

-- StreetView's Is This Elwynn? offered on a flight (1.4.6, item 218, Kooki3z 2026-12-03: "When boarding a flight, if
-- player has Streetview installed, take over directions or route steps with a 10 sec countdown question to play a round
-- of Is this Elwynn with a play button. If pressed start 1 round with bots normal difficulty"). As a flight takes off
-- (Taxi.Current, its take-off `start`: once a flight), StreetView's public API there (AzerothGPS_StreetView.StartRound,
-- StreetView 1.0.10; an older one, or none: nothing offered) and able to start one now (CanStartRound), not in combat,
-- the option on (`svFlightOffer`): the directions say "Play a round of Is This Elwynn?" for SV_OFFER_SECONDS with its
-- seconds left and a Play button, the arrow up and blue as on the flight. Play: one round against bots, Normal. Over at
-- 0, landed, combat, or a route change of the player's: the directions as before.
A.SV_OFFER_SECONDS = 10
A.svOffer, A.svOfferedFor = nil, nil
function A.StreetViewGame()
  local sv = rawget(_G, "AzerothGPS_StreetView")
  if type(sv) ~= "table" or type(sv.StartRound) ~= "function" or type(sv.CanStartRound) ~= "function" then return nil end
  return sv
end
local function InCombat() return (InCombatLockdown and InCombatLockdown()) or ns.inCombat and true or false end
-- A controller (1.4.6, Kooki3z 2026-12-03: the Play button "the same button theme we use for setup", and so a pad's A
-- as the setup's): while the offer shows with a pad in use, out of combat, A plays. The map open with its own bindings
-- (Pad.lua): its Yes does it (A.SvPadPlay); else an override binding of ours on A (PAD1), as the setup's own
-- (Setup.lua's S.PadApply), cleared as the offer ends and before combat's lockdown (Pad.Clear). The button shows A.
A.SV_PAD_KEY = "PAD1"
A.SV_PAD_OWNER = "AzerothGPSSvOfferPadOwner"
A.SV_PAD_BUTTON = "AzerothGPSSvOfferPad"
A.svPadBound = false
local svPadOwner
local function SvPadOwner()
  if svPadOwner then return svPadOwner end
  svPadOwner = CreateFrame("Frame", A.SV_PAD_OWNER, UIParent)
  svPadOwner:Hide() -- (never shown: only the binding's owner)
  local b = CreateFrame("Button", A.SV_PAD_BUTTON, svPadOwner)
  b:RegisterForClicks("AnyDown")
  b:SetScript("OnClick", function()
    if ns.Pad and ns.Pad.SawInput then pcall(ns.Pad.SawInput, true) end
    local ok, err = pcall(A.SvPadPlay)
    if not ok and ns.GPS and ns.GPS.LogError then ns.GPS.LogError("streetview offer controller", err) end
  end)
  return svPadOwner
end
local function SvPadOthers() -- (the pad another's now: the map's, Options', the setup's, a companion's)
  local P = ns.Pad
  return (P and P.bound) or (P and P.Opt and P.Opt.Open and P.Opt.Open())
    or (ns.Setup and ns.Setup.padBound) or (ns.Choices and ns.Choices.padBound) or (ns.NewMap and ns.NewMap.padBound)
end
-- A controller detected (Kooki3z 2026-12-03: "the controller icon should only be displayed if a controller is
-- detected"): a device there and its input seen, the mouse not used since, as the map's own pad hints (Pad.Detected,
-- Pad.used); a client reporting a device with none in use shows "Play" and leaves A alone.
function A.SvPadDetected()
  local P = ns.Pad
  if not P then return false end
  if P.Detected then return P.Detected() end
  return (P.used and P.Device and P.Device() ~= nil) and true or false
end
function A.SvPadWanted()
  local P = ns.Pad
  return A.svOffer ~= nil and svBtn ~= nil and svBtn:IsShown() and A.SvPadDetected()
    and not InCombat() and not SvPadOthers()
end
-- the button's text: "Play", with the pad's A before it while A plays
local function SvLabel()
  if not svBtn then return end
  local text = L["Play"]
  local P = ns.Pad
  local bind = A.svPadBound and A.SV_PAD_KEY or (P and P.bound and P.Key and P.Key("yes")) or nil -- (the map's Yes)
  if A.svOffer and bind and A.SvPadDetected() then
    local key = (not bind:find("+", 1, true) and P.KeyIcon and P.KeyIcon(bind, 14))
      or (P.BindLabel and P.BindLabel(bind)) or "A"
    text = key .. " " .. text
  end
  if svBtn.agpsLabel ~= text then
    svBtn.agpsLabel = text
    if svBtn.Label then svBtn:Label(text) else svBtn:SetText(text) end
  end
end
function A.SvPadApply()
  if InCombatLockdown and InCombatLockdown() then return false end -- (cleared as the fight began: Pad.Clear)
  local want = A.SvPadWanted() and true or false
  if want ~= A.svPadBound then
    local o = SvPadOwner()
    if want then
      pcall(SetOverrideBindingClick, o, true, A.SV_PAD_KEY, A.SV_PAD_BUTTON, "LeftButton")
    else
      pcall(ClearOverrideBindings, o)
    end
    A.svPadBound = want
  end
  SvLabel()
  return want
end
function A.SvPadClear()
  if svPadOwner and not (InCombatLockdown and InCombatLockdown()) then pcall(ClearOverrideBindings, svPadOwner) end
  A.svPadBound = false
end
-- A pressed: Play, while the offer and its button show
function A.SvPadPlay()
  if not (A.svOffer and svBtn and svBtn:IsShown()) then return false end
  A.SvPlay()
  return true
end
local function SvOfferEnd()
  A.svOffer = nil
  if svBtn then svBtn:Hide() end
  A.SvPadApply()
end
function A.SvOfferNow()
  local N, o = ns.Nav, A.svOffer
  local f = ns.Taxi and ns.Taxi.Current and ns.Taxi.Current()
  if o then
    if not f or f.start ~= o.start or GetTime() >= o.ends or InCombat() or N.playerEdits ~= o.edits
      or S().svFlightOffer == false then
      SvOfferEnd()
      return nil
    end
    return o
  end
  if svBtn then svBtn:Hide() end
  if A.svPadBound then A.SvPadApply() end
  if not (f and f.start) or A.svOfferedFor == f.start or S().svFlightOffer == false or InCombat() then return nil end
  local sv = A.StreetViewGame()
  if not sv then return nil end
  local ok, can = pcall(sv.CanStartRound)
  if not (ok and can) then return nil end
  A.svOfferedFor = f.start
  A.svOffer = { start = f.start, ends = GetTime() + A.SV_OFFER_SECONDS, edits = N.playerEdits }
  return A.svOffer
end
-- Play: one round against bots at Normal (StreetView's own game window takes it from there).
function A.SvPlay()
  SvOfferEnd()
  textWait = 0
  local sv = A.StreetViewGame()
  if not sv or InCombat() then return false end
  local ok, started = pcall(sv.StartRound, { rounds = 1, bots = true, difficulty = "normal" })
  return (ok and started) and true or false
end
local function SvOfferText(o)
  path, maneuvers = nil, {}
  A.Turn(0, 0)
  arrow:SetVertexColor(0.6, 0.8, 1)
  lastSet.rot, lastSet.color = nil, nil
  local left = math.max(1, math.ceil(o.ends - GetTime()))
  line1:SetText(L["|cffffd100Play a round of Is This Elwynn?|r"])
  line2:SetText(Format(L["One round against bots, Normal (%d s)"], left))
  line3:SetText("")
  line4:SetText("")
  for _, row in ipairs(rows) do row:Hide() end
  if not svBtn then
    -- (the standard gold button, the forward one's look as the setup's Next: Buttons.lua's UI.GoldButton, as wide as
    -- its text in each language, 22 high; Kooki3z 2026-12-03, "make it the same button theme we use for setup")
    local b = ns.UI.GoldButton(dir, L["Play"], function() A.SvPlay() end, true)
    b.agpsLabel = L["Play"]
    b:SetPoint("TOPLEFT", line2, "BOTTOMLEFT", 0, -4)
    svBtn = b
    A.svPlayButton = b -- (the tests)
  end
  svBtn:SetFrameLevel(dir:GetFrameLevel() + 5)
  svBtn:EnableMouse(true)
  svBtn:Show()
  A.SvPadApply()
  return true
end

local function UpdateText(px, py, cont)
  local N = ns.Nav
  A.heldShown = nil
  A.shore = nil -- (swimming with no route: the shore to get out at, set below)
  ns.Nav.Status(px, py, cont) -- keeps the route current and advances stops, even with the GPS hidden
  A.questHeldShown = nil
  if A.held and N.GuideQuestHeld and N.GuideQuestHeld() then -- (in a guide's quest step's area: QuestHeldText)
    SetUse(nil)
    useIcon:Hide()
    useGlow:Hide()
    return QuestHeldText()
  end
  -- the route starting with a hearthstone or teleport from here (its step 1): said as that, with its
  -- button where the arrow is (asked, 2026-10-01: the turns of the walk after it were shown instead,
  -- out of step with the steps), the walk after it next
  local use = N.route and N.dest and not N.route.flying and not (N.questing and N.dest) and N.UseNow and N.UseNow() or nil
  -- (else a fall spell to cast now for a big drop ahead, FallSpells.CastNow: its button, the arrow kept)
  local cast = not use and N.route and N.dest and not N.route.flying and ns.FallSpells and ns.FallSpells.CastNow() or nil
  SetUse(use or cast)
  if not use then
    useIcon:Hide()
    useGlow:Hide()
  end
  if N.questing and N.dest then return QuestText(px, py, cont) end
  arrow:SetSize(Px(), Px())
  arrow:SetAlpha(1)
  bang:SetAlpha(1)
  arrow:ClearAllPoints()
  arrow:SetPoint("CENTER", slot, "CENTER")
  arrow:Show()
  if cast and useBtn and (ns.GPS.UseShown and ns.GPS.UseShown(useBtn) or useBtn:IsShown()) then -- (a fall spell's button in the arrow's place: the arrow small above it,
    -- in the slot's top half, inside the window: anchored to the button over the window's edge it wasn't seen)
    A.SmallArrow()
    arrow:ClearAllPoints()
    arrow:SetPoint("BOTTOM", slot, "CENTER", 0, A.USE_PX / 2 + K(1))
  end
  useIcon:Hide()
  useGlow:Hide()
  bang:Hide()
  dist:Hide()
  local offer = A.SvOfferNow()
  if offer then return SvOfferText(offer) end
  -- (worked out again: the route shown till now, held, its turns and the arrow along it till the new one lands; Nav.Held)
  local r, d = N.Shown(N.route, px, py, cont), N.dest
  -- (on a flight, the route cleared or paused: the flight's own, the arrow up and blue, until landing; Nav.FlightInfo)
  local flight = (not d or N.paused) and N.FlightInfo and N.FlightInfo(px, py, cont)
  if flight then
    path, maneuvers = nil, {}
    A.Turn(0, 0)
    arrow:SetVertexColor(0.6, 0.8, 1)
    lastSet.rot, lastSet.color = nil, nil
    return RenderLines(N.FlightLines(flight))
  end
  if d and N.paused then
    -- routing paused (Nav.SetPaused): the arrow as on a flight, up and blue, no turns; "Routing is paused" (or why it
    -- was paused) and how to resume, then the stop as the crow flies
    path, maneuvers = nil, {}
    A.Turn(0, 0)
    arrow:SetVertexColor(0.6, 0.8, 1)
    lastSet.rot, lastSet.color = nil, nil
    line1:SetText(N.PausedHead and N.PausedHead() or L["|cffffd100Routing is paused|r"])
    line2:SetText(L["|cff9d9d9dResume Routing in the map menu, or /agps pause|r"])
    local dd = d.cont == cont and math.sqrt((d.x - px) ^ 2 + (d.y - py) ^ 2) or nil
    line3:SetText(dd and string.format("%s  |cffffffff%s|r", StopLabel(d, #N.stops), N.FormatDistance(dd))
      or StopLabel(d, #N.stops))
    line4:SetText("")
    for _, row in ipairs(rows) do row:Hide() end
    return true
  end
  if r and N.RedAsking and N.RedAsking() then r = nil end -- (asked "keep this route?": not followed yet)
  if d and ((r and not r.flying and N.StandInShown and N.StandInShown()) or (not r and N.warming)) then
    -- world routing's stand-in while its searches land (Nav.StandIn; Kooki3z 2026-11-23: a straight line through a
    -- ridge followed for a minute): "Working out the route...", no turns, the arrow gray and up as when paused, the
    -- stop as the crow flies. A workable way first (1.4.10, the ideas page's #11; SPF parity, our own code): with the
    -- stand-in's first walk a rough path along the ways walkable now (the faded sketch since 1.4.3, Router.GridWaiting's
    -- `sketch`; never its straight line, `unknown`), the arrow follows that sketch meanwhile, still "Working out the
    -- route...", no turns; the route that lands refines it.
    -- (1.4.17, Kooki3z: "really need to minimize dropping arrow direction ... while it recalculates": never up and idle.
    -- With no sketch, or no route yet while it's worked out (N.warming), the arrow points straight at the stop, as the
    -- last resort; the sketch as a path the arrow can follow, Turns.Path: its raw points never turned it)
    path, maneuvers = (r and A.RoughPath(r) and ns.Turns.Path(r)) or A.StraightPath(px, py, cont, d), {}
    if not path then A.Turn(0, 0) end
    arrow:SetVertexColor(0.6, 0.6, 0.6)
    lastSet.rot, lastSet.color = nil, nil
    line1:SetText("|cff9d9d9d" .. (not r and N.LoadingText and N.LoadingText() or N.WorkingText()) .. "|r")
    line2:SetText("")
    local dd = d.cont == cont and math.sqrt((d.x - px) ^ 2 + (d.y - py) ^ 2) or nil
    line3:SetText(dd and string.format("%s  |cffffffff%s|r", StopLabel(d, #N.stops), N.FormatDistance(dd))
      or StopLabel(d, #N.stops))
    line4:SetText("")
    for _, row in ipairs(rows) do row:Hide() end
    return true
  end
  if not d and N.guideWaiting then
    -- (a leveling guide's route on, its step with no place to go now: waiting for its next one, Nav's N.GuideNoStop;
    -- item 206: the guide's route stays on, said so instead of no route)
    path, maneuvers = nil, nil
    arrow:Hide()
    -- (its step with no place to go said as itself, a hearth's with the hearthstone's icon in the arrow's place; just
    -- the picture, no button: nothing protected from here, item 262/263. Nav's N.GuideNoPlace)
    local gs = N.guideStep
    line1:SetText(gs and ("|cffffd100" .. gs.text .. "|r") or L["|cff9d9d9dWaiting for the guide's next step|r"])
    if gs and gs.icon then
      useIcon:SetTexture(gs.icon)
      useIcon:Show()
    end
    line2:SetText(N.guideWaiting)
    line3:SetText("")
    line4:SetText("")
    for _, row in ipairs(rows) do row:Hide() end
    return true
  end
  if not d and N.areaQuests then
    -- no route, in a quest's area: its objectives, with the small "!" at the arrow's top right, as beside the arrow on
    -- a route (asked 2026-11-15: "change it to the same one we show when there is an arrow, the small one in the top
    -- right only"), no arrow
    path, maneuvers = nil, nil
    arrow:Hide()
    bang:ClearAllPoints()
    bang:SetSize(K(22), K(22))
    bang:SetPoint("CENTER", arrow, "TOPRIGHT", -K(4), -K(4))
    bang:SetAlpha(0.5) -- (faded, as the arrow in a quest's area on the way there; asked 2026-11-15)
    bang:Show()
    return RenderLines(N.QuestLines(N.areaQuests))
  end
  if not r or not d then
    path, maneuvers = nil, nil
    -- (swimming with no route: the arrow at the nearest shore they can walk up onto, and its yards; Shore.lua, item
    -- 116a. A route's own way out wins: none of it with one)
    local sh = not d and ns.Shore and ns.Shore.Current()
    if not sh then return false end
    A.shore = sh
    line1:SetText(ns.Shore.Text(sh))
    line2:SetText("")
    line3:SetText("")
    line4:SetText("")
    for _, row in ipairs(rows) do row:Hide() end
    return true
  end
  if r.flying or use then -- in the air: where it lands and when; turns resume after landing (or the teleport)
    path, maneuvers = nil, {}
  else
    path, maneuvers = ns.Turns.Ahead(r, StopLabel(d, #N.stops)) -- (the next ones, once per route as it is now)
  end
  -- (the 3D arrow's tilt: a floor change ahead first (A.FloorTilt), else the route's slope just ahead, A.SlopeAhead;
  -- level on a ride, or with Tilt the arrow for stairs and floors off; and pointing straight at the stop, the route's
  -- slope isn't the arrow's way: the floors alone)
  A.floorTilt = path and A.FloorTilt(path, px, py, cont, A.floorTilt) or 0
  A.slopeTilt = (path and A.styleShown == "3d" and S().arrowTilt ~= false and not A.StopAim(px, py, cont))
    and A.TiltFor(A.SlopeAhead(r), A.slopeTilt) or 0
  -- (a floor's steeply, 2 or -2, where the game knows the steep frames: A.SteepKnown; each tilt held A.TILT_HOLD at
  -- least, a new one taken once it's lasted A.TILT_DWELL: no blink between level and steep frames)
  local want = A.styleShown == "3d" and (A.floorTilt ~= 0 and A.floorTilt * (A.SteepKnown() and 2 or 1) or A.slopeTilt) or 0
  if S().arrowTilt == false then A.tiltHold = {} end -- (off: level at once)
  A.tilt = A.Hold(A.tiltHold, want, GetTime(), A.TILT_DWELL, A.TILT_HOLD)
  local m = maneuvers[1]
  local stopsOnly = S().dirStopsOnly
  local cur, walk, mount, mounted = N.Speeds()
  local held = A.held and not r.flying and not use and not cast
  if N.areaQuests and not r.flying then
    if held then ShowArrived() end
    -- in a quest's area on the way (not the stop's): its objectives first with a small
    -- "!" by the arrow, then the next turn and the stop, the arrow still leading on
    bang:ClearAllPoints()
    bang:SetSize(K(22), K(22))
    bang:SetPoint("CENTER", arrow, "TOPRIGHT", -K(4), -K(4))
    bang:Show()
    local speed = (cur and cur > 0.5) and cur or (mounted and mount or walk)
    local lines = N.QuestLines(N.areaQuests)
    if use then
      -- (the route's step 1 a hearthstone or teleport: its icon in the arrow's place here too, the arrow hidden; it
      -- returned before the icon was shown and the arrow stuck pointing up with nothing to turn it, issue #733)
      arrow:Hide()
      useIcon:SetTexture(ns.GPS and ns.GPS.UseTexture and ns.GPS.UseTexture(use) or 134400)
      useIcon:Show()
      useGlow:Show()
      lines[#lines + 1] = { Format(L["Use %s"], tostring(use[8])) .. (use[10] and use[10] ~= ""
        and "  " .. Format(L["to %s"], use[10]) or ""), 1, 0.82, 0 }
    elseif m and not stopsOnly then lines[#lines + 1] = { string.format("%s  |cffffffff%s|r", m.text, N.FormatDistance(m.dist)), 1, 0.82, 0 } end
    lines[#lines + 1] = { string.format("%s  |cffffffff%s|r  |cffffd100%s|r", StopLabel(d, #N.stops),
      N.FormatDistance(r.walkYards), N.FormatTime(N.TripSecs(r.walkYards, r.swimYards, r.rideSeconds, speed))), 1, 1, 1 }
    return RenderLines(lines)
  end
  if r.flying then
    A.Turn(0, 0)
    arrow:SetVertexColor(0.6, 0.8, 1)
  elseif use then
    arrow:Hide() -- (its icon there instead, glowing: click it)
    useIcon:SetTexture(ns.GPS and ns.GPS.UseTexture and ns.GPS.UseTexture(use) or 134400)
    useIcon:Show()
    useGlow:Show()
  end
  if held then ShowArrived() end
  local boarding = held and A.boardHeld and A.BOARD_HOLD_TEXT[A.boardHeld]
  if boarding then dist:SetText("|cff99ccff" .. boarding .. "|r") end -- (at the ride's boarding: what to do there)
  -- the stop: its marker and name, distance and ETA
  local speed = (cur and cur > 0.5 and not r.flying) and cur or (mounted and mount or walk)
  local yards, eta = N.FormatDistance(r.walkYards), N.FormatTime(N.TripSecs(r.walkYards, r.swimYards, r.rideSeconds, speed))
  if stopsOnly then
    -- (dirStopsOnly, asked 2026-10-30: the stops alone, no turns) the first on the top line, the later ones under it
    line1:SetText(string.format("%s%s  |cffffffff%s|r  |cffffd100%s|r", #N.stops > 1 and "1. " or "", StopLabel(d, #N.stops),
      yards, eta))
    line2:SetText("")
    line3:SetText("")
    line4:SetText("")
    return FillRows(LaterStops(r, speed), 1, line1, false, MoreStops)
  end
  if boarding then -- (at the ride's boarding: its words, "Board the flight to Orgrimmar")
    local last = maneuvers[#maneuvers]
    line1:SetText(last and last.kind == "board" and last.text or boarding)
    line2:SetText("")
  elseif held then -- (standing on it: "Arrived", as the map's route panel says at a stop reached)
    line1:SetText(L["|cff40ff40Arrived|r"])
    line2:SetText("")
  elseif r.flying then
    line1:SetText(N.RidingText(r.flying.kind, r.flying.to))
    line2:SetText(N.RidingWhen(r.flying.kind, r.flying.seconds))
  elseif use then
    line1:SetText(Format(L["Use %s"], tostring(use[8])))
    line2:SetText(use[10] and use[10] ~= "" and Format(L["to %s"], use[10]) or "")
  elseif m then
    -- what to do now, then the maneuver: "Continue straight, then slight right in 13 yd" (shorter when
    -- the panel is too narrow for it on one line)
    local function yd(v) return "|cffffffff" .. N.FormatDistance(v) .. "|r" end
    -- (the shorter words, once needed for a maneuver, kept for it: the distance's digits changing as the player goes
    -- on swapped "Continue straight, then" and "Straight, then" back and forth, 1.4.1)
    local key = tostring(m.words or m.kind) .. ":" .. tostring(m.x or m.dist)
    local short = A.shortFor == key
    line1:SetText(ns.Turns.NowText(m, yd, short))
    if not short and line1:GetStringWidth() > line1:GetWidth() + 1 then
      line1:SetText(ns.Turns.NowText(m, yd, true))
      A.shortFor = key
    end
    -- (and the stop's height against yours, in a city: "Below you, 12 yd down"; at a jump, its fall, not the slope's
    -- few yards before it: Kooki3z 2026-11-23, "Cast Slow Fall, then jump down / 3 yd down")
    local hint
    if m.kind == "drop" or m.kind == "jump" then
      -- (not again when the line says it: "Jump down here (12 yd)", item 113a)
      local fall = m.dropYd and N.FormatDistance(m.dropYd, true)
      local said = fall and (line1:GetText() or ""):find("(" .. fall .. ")", 1, true)
      hint = fall and not said and ("|cff80c0ff" .. Format(L["%s down"], fall) .. "|r") or nil
    else
      hint = N.HeightText(px, py, cont)
    end
    local toward = m.toward and Format(L["toward %s"], m.toward) or ""
    line2:SetText(hint and (toward ~= "" and toward .. "  " .. hint or hint) or toward)
  else
    line1:SetText("")
    line2:SetText("")
  end
  line3:SetText(string.format("%s  |cffffffff%s|r  |cffffd100%s|r%s", StopLabel(d, #N.stops), yards, eta,
    #N.stops > 1 and string.format("  |cff9d9d9d(1/%d)|r", #N.stops) or ""))
  local nxt = maneuvers[2]
  line4:SetText(nxt and Format(L["Then: %s in %s"], nxt.text, N.FormatDistance(nxt.dist - (m and m.dist or 0))) or "")
  if use then -- (then the steps' second: the walk from where it lands)
    local steps = N.Steps()
    line4:SetText(steps[2] and Format(L["Then: %s"], steps[2]) or "")
  end
  -- (rough first, 1.4.15: "Looking for a faster route..." / "Found a faster route", gray, where no turn is said)
  local better = (line4:GetText() or "") == "" and N.ImprovingText and N.ImprovingText()
  if better then line4:SetText("|cff9d9d9d" .. better .. "|r") end
  -- the later stops, each with its distance and time from the stop before it
  return FillRows(LaterStops(r, speed), 1, line4, false, MoreStops)
end

-- The corner let go: the size it was left at is the directions' own
local function EndSizing()
  dir:StopMovingOrSizing()
  A.sizing = nil
  S().dirSize = { math.floor(dir:GetWidth() + 0.5), math.floor(dir:GetHeight() + 0.5) }
  SavePositions()
  textWait = 0 -- relist the stops for the new size
end

-- Smooth turns (Kooki3z 2026-11-20: "every direction arrow change starts slow, speeds up, then slows down again to its
-- final position ... sudden jumps on direction change like approaching stairs aren't so violent"; option `arrowEase`, on
-- by default): a jump of EASE_JUMP or more between two looks is eased over EASE_TIME for a half turn (shorter for less,
-- EASE_MIN at least), smoothstep (slow, fast, slow); while it eases the way it heads for follows the route (the player
-- turning meanwhile), not started again. Smaller changes, the player turning, are followed at once: never lagging.
-- (a jump down or across coming up: the arrow orange this near it, the jump icon pulsing a little sooner)
A.JUMP_ORANGE_YD, A.JUMP_ICON_YD = 12, 15
-- The arrow's color for the next maneuver `m1` and the way's angle from the facing `rel` (radians): 1 green heading the
-- right way, 2 white for a turn, 3 red when it's behind you, 4 orange at a jump coming up (a drop off a ledge, "Jump
-- down here", or a running jump across a gap, "Jump across here": the city grid's); and whether the jump icon shows:
-- never now (Kooki3z 2026-11-22: "remove the pulsing jump down here icon from directions, might confuse with spell casting
-- slow fall"; the step's text and the orange arrow say it).
-- (with a margin, A.COLOR_HOLD: a color holds till the angle is that far past its threshold, so a few yards beside the
-- route don't flip it frame to frame; item 69)
A.COLOR_HOLD = math.rad(10)
-- The stand-in route `r`'s rough way to follow while the route's worked out (its first part a sketch along the ways
-- walkable now, not its straight line), its points, or nil.
-- The way straight from (px, py) to stop `d` as a path the arrow follows (Turns.Path), or nil with the stop on another
-- map or right here: the arrow's last resort while a route's worked out (1.4.17).
function A.StraightPath(px, py, cont, d)
  if not (d and d.x and d.y and px and py and cont) then return nil end
  local N = ns.Nav
  if d.cont ~= cont and not (N.PlayerLevel and N.PlayerLevel(cont) == d.cont) then return nil end
  if (d.x - px) ^ 2 + (d.y - py) ^ 2 < 1 then return nil end
  return ns.Turns.Path({ parts = { { pts = { px, py, d.x, d.y }, kinds = { 1 }, cont = d.cont, stop = 1 } } })
end
function A.RoughPath(r)
  local p = r and r.parts and r.parts[1]
  if not (p and p.sketch and not p.unknown and p.pts and #p.pts >= 4) then return nil end
  return p.pts
end
function A.ColorFor(m1, rel, last)
  local hopping = m1 and (m1.kind == "drop" or m1.kind == "jump")
  local a = math.abs(rel or 0)
  if hopping and m1.dist <= A.JUMP_ORANGE_YD then return 4, false end
  local green, red = math.rad(20), math.rad(100)
  if last == 1 then green = green + A.COLOR_HOLD end
  if last == 3 then red = red - A.COLOR_HOLD end
  local color = a < green and 1 or a < red and 2 or 3
  return color, false
end
A.EASE_JUMP = math.rad(25)
A.EASE_TIME = 0.45
A.EASE_MIN = 0.2
local function Wrap(a)
  while a > math.pi do a = a - 2 * math.pi end
  while a < -math.pi do a = a + 2 * math.pi end
  return a
end
-- The angle to show for the route's `rel` after `dt` seconds, eased from `st.shown` (state kept in `st`: shown, ease).
function A.EaseStep(st, rel, dt)
  if st.shown == nil or S().arrowEase == false then
    st.shown, st.ease = rel, nil
    return rel
  end
  local e = st.ease
  if e then
    e.to = e.to + Wrap(rel - e.to) -- (the way it heads for, as the route turns meanwhile)
  elseif math.abs(Wrap(rel - st.shown)) >= A.EASE_JUMP then
    local d = Wrap(rel - st.shown)
    e = { from = st.shown, to = st.shown + d, t = 0, dur = math.max(A.EASE_MIN, A.EASE_TIME * math.abs(d) / math.pi) }
    st.ease = e
  else
    st.shown = rel
    return rel
  end
  e.t = e.t + (dt or 0)
  local f = math.min(1, e.t / e.dur)
  local s = f * f * (3 - 2 * f) -- (slow, fast, slow)
  local a = e.from + (e.to - e.from) * s
  if f >= 1 then st.ease = nil end
  st.shown = Wrap(a)
  return st.shown
end
A.easeState = {}
function A.Easing() return A.easeState.ease ~= nil end

-- The 3D look (Arrow style "3D", `arrowStyle`; Kooki3z for 1.4.3: "a 3D arrow like it", keeping the arrow's colors): our
-- own faceted arrowhead drawn offline (app/azerothgps/arrow3d.py, `agps arrow3d`) in ARROW3D_YAWS turns of 10 degrees
-- (counterclockwise from pointing straight ahead, as SetRotation turns the classic one) times three tilts (the nose
-- 30 degrees up, level, 30 down), seen from behind and above as the game's camera is; one atlas,
-- Media/Arrow3D/Arrow3D.tga, its ARROW3D_COLS x ARROW3D_ROWS cells. The nearest turn's frame is shown and SetRotation
-- turns it the rest of the way (within half a step, 5 degrees). Light gray, tinted by the same SetVertexColor as the
-- classic arrow: green on course, white for a turn, red behind you, orange at a jump, gray while a route is worked out,
-- blue on a flight or paused, or standing on a stop that stays (ShowArrived). The file is new in 1.4.3: until the game
-- knows it (a relog after updating) the classic arrow shows.
A.ARROW3D_FILE = "Interface\\AddOns\\AzerothGPS\\Media\\Arrow3D\\Arrow3D"
A.ARROW3D_YAWS, A.ARROW3D_COLS, A.ARROW3D_ROWS = 36, 16, 8
A.ARROW3D_STEP = 2 * math.pi / A.ARROW3D_YAWS
-- The steep tilts (1.4.7, tilt 2 and -2: a floor up or down, A.FloorTilt): the nose 70 degrees up or down, every turn,
-- in their own atlas (arrow3d.py's STEEP_TILTS; up frames 0..35, down 36..71, the same cells), so a stop above and
-- behind shows the arrow's underside pointing up. Loaded only when shown; until the game knows the file (a relog after
-- updating) the 30-degree frames stand in.
A.ARROW3D_STEEP_FILE = "Interface\\AddOns\\AzerothGPS\\Media\\Arrow3D\\Arrow3DSteep"
function A.SteepKnown()
  local G = ns.GPS
  return not (G and G.ArtFileKnown) or G.ArtFileKnown(A.ARROW3D_STEEP_FILE) == true
end
function A.Style()
  return S().arrowStyle == "3d" and "3d" or "classic"
end
-- (the 3D frames shown: chosen and the file known to the game)
function A.Showing3D()
  if A.Style() ~= "3d" then return false end
  local G = ns.GPS
  return not (G and G.ArtFileKnown) or G.ArtFileKnown(A.ARROW3D_FILE) == true
end
-- The atlas frame (0-based) for the way `rel` (radians, counterclockwise from straight ahead) and tilt (1 up, 0 level,
-- -1 down; 2 and -2 steeply, a floor's: in the steep atlas), the rest of the turn for SetRotation (within half a step),
-- and whether it's the steep atlas'. Halfway between two turns: the one counterclockwise.
function A.Arrow3DFrame(rel, tilt)
  local step = A.ARROW3D_STEP
  local k = math.floor((rel or 0) / step + 0.5)
  local rest = (rel or 0) - k * step
  k = k % A.ARROW3D_YAWS
  if tilt == 2 or tilt == -2 then return (tilt == 2 and 0 or 1) * A.ARROW3D_YAWS + k, rest, true end
  local row = tilt == 1 and 0 or tilt == -1 and 2 or 1
  return row * A.ARROW3D_YAWS + k, rest, false
end
-- Frame i's texture coordinates: left, right, top, bottom.
function A.Arrow3DCoords(i)
  local c, r = i % A.ARROW3D_COLS, math.floor(i / A.ARROW3D_COLS)
  return c / A.ARROW3D_COLS, (c + 1) / A.ARROW3D_COLS, r / A.ARROW3D_ROWS, (r + 1) / A.ARROW3D_ROWS
end
-- The arrow's art for the style picked (from Apply; the frame and rotation set again on the next look).
function A.ApplyStyle()
  if not arrow then return end
  local want = A.Showing3D() and "3d" or "classic"
  if A.styleShown == want then return end
  A.styleShown, A.frame3D, A.steepShown = want, nil, false
  if want == "3d" then
    arrow:SetTexture(A.ARROW3D_FILE, nil, nil, "LINEAR")
  else
    ns.SetIcon(arrow, "atlas:" .. ARROW_ATLAS, ARROW_FILE)
  end
  lastSet.rot = nil
  A.SyncInk()
end
-- The arrow tattoo (1.4.9, Kooki3z: "a dropdown for the directions arrow that puts a faction tattoo on it", `arrowTattoo`:
-- nil none, "horde", "alliance"; a free pick, never from the character's own faction): the faction's emblem in faded
-- black ink on the arrow's face, the 3D arrow only (Kooki3z: "no need for classic arrow, no tattoo option for that":
-- Options grays it out with Classic picked). Its own texture over the arrow (`ink`, the same size and place:
-- SetAllPoints), never tinted, so the ink reads the same over every state color and the arrow's own color is untouched
-- round it: an overlay atlas matching the arrow's frame for frame (Media/ArrowTattoo/<Faction>.tga and
-- <Faction>Steep.tga, app/azerothgps/arrowtattoo.py: the ink drawn on the arrowhead's top in each frame's perspective,
-- the arrow's own resolution, the same texture coordinates; the client's own faction logos as the emblems), the
-- same frame and SetRotation as the arrow. New files in
-- 1.4.9: until the game knows the one needed (a relog after updating) no tattoo shows (A.TattooShown).
A.TATTOOS = { horde = "Horde", alliance = "Alliance" }
A.TATTOO_DIR = "Interface\\AddOns\\AzerothGPS\\Media\\ArrowTattoo\\"
function A.Tattoo()
  local t = S().arrowTattoo
  return A.TATTOOS[t] and t or nil
end
-- The overlay file of tattoo `t` for the 3D arrow's atlas, or its steep atlas' (`steep`).
function A.TattooFile(t, steep)
  local name = A.TATTOOS[t]
  if not name then return nil end
  return A.TATTOO_DIR .. name .. (steep and "Steep" or "")
end
-- The overlay the arrow shown takes now, or nil: none picked, not the 3D arrow shown (Classic picked, or the 3D art not
-- known yet), or the overlay's file not known to the game yet.
function A.TattooShown()
  local t = A.Tattoo()
  if not t or A.styleShown ~= "3d" then return nil end
  local file = A.TattooFile(t, A.steepShown)
  local G = ns.GPS
  if G and G.ArtFileKnown and G.ArtFileKnown(file) ~= true then return nil end
  return file
end
-- The ink kept on the arrow: its file, the arrow's frame, rotation, alpha and shown, each set only when changed.
-- From A.Turn, A.ApplyStyle, A.Apply and after each text update (where the arrow is shown, hidden, made small).
local inkSet = {}
function A.SyncInk()
  if not ink then return end
  local file = arrow:IsShown() and A.frame3D and A.TattooShown() or nil
  if not file then
    if inkSet.shown ~= false then ink:Hide() inkSet.shown = false end
    return
  end
  if inkSet.file ~= file then
    ink:SetTexture(file, nil, nil, "LINEAR")
    inkSet.file, inkSet.frame = file, nil
  end
  local i = A.frame3D
  if inkSet.frame ~= i then
    ink:SetTexCoord(A.Arrow3DCoords(i))
    inkSet.frame = i
  end
  local rot = A.rotShown or 0
  if inkSet.rot ~= rot then
    ink:SetRotation(rot)
    inkSet.rot = rot
  end
  local a = arrow:GetAlpha() or 1
  if inkSet.alpha ~= a then
    ink:SetAlpha(a)
    inkSet.alpha = a
  end
  if inkSet.shown ~= true then ink:Show() inkSet.shown = true end
end
A.inkSet = inkSet -- (the tests)

-- The arrow turned to `rot` (radians, counterclockwise from up): the classic arrow by SetRotation; the 3D one by its
-- nearest frame at `tilt` (else the slope's, A.tilt) and SetRotation for the rest. The tattoo follows (A.SyncInk).
function A.Turn(rot, tilt)
  if A.styleShown == "3d" then
    local i, rest, steep = A.Arrow3DFrame(rot, tilt or A.tilt)
    if (A.steepShown or false) ~= steep then -- (the steep atlas or back: A.ARROW3D_STEEP_FILE)
      arrow:SetTexture(steep and A.ARROW3D_STEEP_FILE or A.ARROW3D_FILE, nil, nil, "LINEAR")
      A.steepShown, A.frame3D = steep, nil
    end
    if A.frame3D ~= i then
      arrow:SetTexCoord(A.Arrow3DCoords(i))
      A.frame3D = i
    end
    arrow:SetRotation(rest)
    A.rotShown = rest
  else
    arrow:SetRotation(rot)
    A.rotShown = rot
  end
  A.SyncInk()
end
-- The tilt from the route's slope ahead (we can't read the player's height, but the route's is known): the grade
-- (rise over run) of the net climb or drop over the next TILT_AHEAD_YD of the walk, from the route's own heights first
-- (its floors, `fz`, else `zs`: what the directions' "6 yd down" reads, Nav's N.SlopeHint), else, where those don't
-- change, the heights "Shade the route by slope" reads (GPSFrame's G.SlopeEntry / G.SlopeHeightAt: the map's ground);
-- under TILT_MIN_Z either way it's level (a bump, not a climb), and never against the directions' own "up" or "down"
-- (Kooki3z, 1.4.3 test build in Orgrimmar: "the 3d arrow seems to point up ... but the directions are correct in saying
-- the trainer is down": a short rise of the ground over the Cleft of Shadow's floors, read over 16 yd). nil where
-- there are no heights or the piece ahead is a ride. Nose up from TILT_ON, back to level only under TILT_OFF (and the
-- same downhill), so a grade near the line doesn't flip it to and fro.
A.TILT_AHEAD_YD = 40
A.TILT_MIN_Z = 2 -- (N.SLOPE_MIN_YD: the directions say no "up" or "down" under it either)
A.TILT_ON, A.TILT_OFF = 0.12, 0.06
A.tilt = 0
-- Height `s` yards along a part with cumulative lengths `cum` from its own heights `hs` (nil where either end has none).
local function OwnHeightAt(hs, cum, s)
  if not hs then return nil end
  local i = 1
  while cum[i + 1] and cum[i + 1] < s do i = i + 1 end
  local a, b = hs[i], hs[i + 1]
  if type(a) ~= "number" then return nil end
  if type(b) ~= "number" or not cum[i + 1] then return a end
  local len = cum[i + 1] - cum[i]
  local t = len > 0 and math.max(0, math.min(1, (s - cum[i]) / len)) or 0
  return a + (b - a) * t
end
function A.SlopeAhead(r)
  local G = ns.GPS
  local full = r and r.fullFirst
  if not (G and G.SlopeEntry and G.SlopeHeightAt and full and full.pts and #full.pts >= 4) then return nil end
  local e = G.SlopeEntry(full)
  local cum = e.cum
  local total = cum[#cum] or 0
  local s1 = math.max(0, math.min(r.consumed or 0, total))
  local s2 = math.min(total, s1 + A.TILT_AHEAD_YD)
  if s2 - s1 < A.TILT_AHEAD_YD / 4 then return nil end
  local i = 1
  while cum[i + 1] and cum[i + 1] <= s1 do i = i + 1 end
  local kind = full.kinds and full.kinds[i]
  if G.SLOPE_KINDS and kind ~= nil and not G.SLOPE_KINDS[kind] then return nil end
  local hs = full.fz or full.zs
  local h1, h2 = OwnHeightAt(hs, cum, s1), OwnHeightAt(hs, cum, s2)
  if not (h1 and h2) or math.abs(h2 - h1) < A.TILT_MIN_Z then
    local g1 = G.SlopeHeightAt(full, e, s1)
    local g2 = g1 and G.SlopeHeightAt(full, e, s2)
    if g2 then h1, h2 = g1, g2 end
  end
  if not (h1 and h2) then return nil end
  if math.abs(h2 - h1) < A.TILT_MIN_Z then return 0 end
  local grade = (h2 - h1) / (s2 - s1)
  local N = ns.Nav
  local way = N and N.SlopeHint and r.parts and N.SlopeHint(r.parts[1])
  if (way == "down" and grade > 0) or (way == "up" and grade < 0) then return 0 end
  return grade
end
function A.TiltFor(grade, last)
  if not grade then return 0 end
  if last == 1 and grade >= A.TILT_OFF then return 1 end
  if last == -1 and grade <= -A.TILT_OFF then return -1 end
  if grade >= A.TILT_ON then return 1 end
  if grade <= -A.TILT_ON then return -1 end
  return 0
end

A.TARGET_STILL_YD = 0.5
A.targetMemo = {}
-- Tilt the arrow for stairs and floors (`arrowTilt`, on by default; Kooki3z for 1.4.7, "floor tilt"). The game gives
-- no player height, so it's the addon's own floors: following the route, stairs or a ramp to another floor starting
-- within FLOOR_TILT_AHEAD_YD (or under the player), the way the directions say "Stairs up" (Turns.Stairs: the route's
-- floors and heights, a capital's stairs roads, a building's grid); with Arrow points straight at the next stop, the
-- stop's height (`d.z`) against the floor the player is followed on (Nav's N.PlayerFloorZ), FLOOR_TILT_Z apart. 1 up,
-- -1 down, 0 level: also wherever either floor is unknown (never a guess), on a ride, or with the option off. Shown as
-- the 3D arrow's nose steeply up or down (A.tilt 2 and -2: the steep atlas, its underside seen pointing back up at a stop
-- above and behind); no badge (Kooki3z: "lets remove the stairs icon"); the classic arrow stays flat.
-- With a margin (`last`, the tilt shown; Kooki3z's 1.4.7 test video, "reduce the jitteryness of the arrow"): stairs
-- tilt it from FLOOR_TILT_AHEAD_YD, and it stays till they're FLOOR_TILT_LEAVE_YD off or passed; a stop's floor from
-- FLOOR_TILT_Z apart, staying till under FLOOR_TILT_LEAVE_Z.
A.FLOOR_TILT_AHEAD_YD, A.FLOOR_TILT_LEAVE_YD = 20, 25
A.FLOOR_TILT_Z, A.FLOOR_TILT_LEAVE_Z = 3, 2
A.floorTilt, A.slopeTilt = 0, 0
function A.FloorTilt(fpath, px, py, cont, last)
  if S().arrowTilt == false or not px then return 0 end
  local N = ns.Nav
  if A.StopAim(px, py, cont) then
    local d = N.dest
    local level = N.PlayerLevel and N.PlayerLevel(cont) or cont
    local pz = N.PlayerFloorZ and N.PlayerFloorZ(level)
    if type(d.z) ~= "number" or type(pz) ~= "number" then return 0 end
    local dz = d.z - pz
    local way = dz > 0 and 1 or -1
    if math.abs(dz) < (last == way and A.FLOOR_TILT_LEAVE_Z or A.FLOOR_TILT_Z) then return 0 end
    return way
  end
  if not (fpath and fpath.pts and ns.Turns and ns.Turns.Stairs) then return 0 end
  local f = ns.Turns.Stairs(fpath, A.FLOOR_TILT_LEAVE_YD)[1]
  if not (f and (f.dir == 1 or f.dir == -1) and f.s1 >= 0) then return 0 end
  if f.s0 <= (last == f.dir and A.FLOOR_TILT_LEAVE_YD or A.FLOOR_TILT_AHEAD_YD) then return f.dir end
  return 0
end
-- A state that changes only once the new one has lasted `dwell` seconds and the old one was shown `hold` at least
-- (state in `st`: v, at, pend, pendAt). The first value is taken at once.
A.TILT_DWELL, A.TILT_HOLD = 0.3, 0.6
A.COLOR_DWELL, A.COLOR_HOLD_S = 0.2, 0.3
A.tiltHold, A.colorHold = {}, {}
function A.Hold(st, want, now, dwell, hold)
  if st.v == nil or not now then
    st.v, st.at, st.pend = want, now or 0, nil
    return want
  end
  if want == st.v then
    st.pend = nil
    return st.v
  end
  if st.pend ~= want then st.pend, st.pendAt = want, now end
  if now - st.pendAt >= dwell and now - st.at >= hold then st.v, st.at, st.pend = want, now, nil end
  return st.v
end
-- The way to the aim point (radians, as Turns.RelativeAngle at facing 0) smoothed (state in `st`): small jumps of the
-- aim (near stairs, a corner of the path a few yards off) eased out over AIM_TAU, at most AIM_RATE a second; a new way
-- AIM_SNAP or more off (a real turn) taken at once, for A.EaseStep's swing. The player's own turning isn't in it: the
-- arrow follows that at once.
A.AIM_TAU, A.AIM_RATE, A.AIM_SNAP = 0.18, math.rad(400), math.rad(60)
A.aimState = {}
function A.AimStep(st, b, dt)
  if st.b == nil or not dt or dt <= 0 then
    st.b = b
    return b
  end
  local d = Wrap(b - st.b)
  if math.abs(d) >= A.AIM_SNAP then
    st.b = b
    return b
  end
  local step = d * (1 - math.exp(-dt / A.AIM_TAU))
  local lim = A.AIM_RATE * dt
  step = math.max(-lim, math.min(lim, step))
  st.b = Wrap(st.b + step)
  return st.b
end
-- Arrow points straight at the next stop (`arrowToStop`, off by default; Kooki3z for 1.4.7: "an option for the arrow
-- to point to the destination instead of following the route"): the spot of the stop being headed to (Nav's N.dest),
-- as the crow flies, ignoring the route's turns. Nil (the arrow along the route, as without it) with the option off, no
-- stop, or the stop on another map (a boat or zeppelin between). The distance text and the map's route are unchanged.
-- (`cont` the game's; the player's level of it, Nav's N.PlayerLevel: down in Undercity a stop there is on 10001)
function A.StopAim(px, py, cont)
  if not S().arrowToStop then return nil end
  local N = ns.Nav
  local d = N and N.dest
  if not (d and d.x and d.y and px and cont) then return nil end
  if d.cont ~= cont and not (N.PlayerLevel and N.PlayerLevel(cont) == d.cont) then return nil end
  return d.x, d.y
end

local function Update(dt)
  -- (the mouse let go where the corner didn't hear it: hidden meanwhile)
  if A.sizing and IsMouseButtonDown and not IsMouseButtonDown("LeftButton") then EndSizing() end
  local px, py, cont = Geo.PlayerWorld()
  -- (the player and their facing as at the last look, nothing pulsing: OnUpdate's idle rate, A.IDLE_HZ)
  local facing = Geo.Facing()
  A.still = px ~= nil and px == A.lastX and py == A.lastY and facing == A.lastFacing and not A.sizing
  A.lastX, A.lastY, A.lastFacing = px, py, facing
  -- a quest picked up or finished since the quest route was made: the Sprint icon pulses in the corner
  local N = ns.Nav
  -- (on a stop that stays, within N.HOLD_YD: the arrow held, "Arrived" under it; on or off the ring, the text and look
  -- are set this frame, not at the next text update)
  local held = (px and N.ArrivedHold and N.ArrivedHold(px, py, cont)) or false
  -- (else at a ride's boarding, the walk there done: A.BoardHold)
  local board = not held and px and A.BoardHold(px, py, cont) or nil
  if board then held = true end
  if held ~= (A.held or false) or board ~= A.boardHeld then
    A.held, A.boardHeld = held, board
    textWait = 0
  end
  if N.questRouteStale and not N.OnWholeQuestRoute() then N.questRouteStale = nil end
  if N.questRouteStale then
    stale:SetAlpha(0.55 + 0.45 * math.sin(GetTime() * 4))
    stale:Show()
    A.still = false
  else
    stale:Hide()
  end
  A.ReserveCorner()
  if useIcon:IsShown() then -- (the hearthstone's icon in the arrow's place: glowing, as the remake button pulses)
    local a = 0.55 + 0.45 * math.sin(GetTime() * 4)
    useIcon:SetAlpha(0.75 + 0.25 * a)
    useGlow:SetAlpha(a)
    A.still = false
  end
  textWait = textWait - dt
  -- (not in the frame of a heavy redraw of the map (a new route's first: its directions, its swims, 37 ms on the slow
  -- client's clock), once: the text's own first look at the new route, 22 ms more, was in the same frame about one
  -- time in three, a 60 ms frame; 1.4.6)
  local G = ns.GPS
  if textWait <= 0 and not A.textHeld and G and G.redrawAt == GetTime() and (G.redrawMs or 0) >= A.BUSY_REDRAW_MS then
    A.textHeld = true
  elseif textWait <= 0 then
    A.textHeld = nil
    textWait = TEXT_EVERY
    A.farmUnder = nil -- (FillRows sets it when the text has the farming bar)
    local active = px and UpdateText(px, py, cont)
    A.SyncInk() -- (the arrow shown, hidden or made small there: the tattoo with it)
    -- no route: hidden and click-through (kept shown so this keeps checking), except while either is unlocked and
    -- Options or the tutorial is open (to place and size them). Not always while unlocked (the default): a player,
    -- 1.3.10, couldn't find how to turn off the arrow with no route.
    local placing = not active and not (S().arrowLocked and S().dirLocked) and A.Placing()
    if placing then
      line1:SetText(L["|cff9d9d9dNo route|r"])
      line2:SetText(L["Set one on the map: double-click a spot, or pan and Confirm Route."])
      line3:SetText(L["|cff9d9d9dDrag to move, corner to resize, right-click to lock.|r"])
      line4:SetText("")
      for _, row in ipairs(rows) do row:Hide() end
      A.Turn(0, 0)
      arrow:SetVertexColor(0.5, 0.5, 0.5)
      lastSet.rot = nil -- (set outside the cache: the next route sets the arrow again)
    end
    local show = active or placing
    -- (the arrow hidden: its panel unseen and click-through, but for a hearthstone's or teleport's button there)
    local arrowShow = show and (not Hidden() or useIcon:IsShown())
    -- click-through (options): in combat, and/or while moving
    local st = S()
    local moving = ns.GPS and ns.GPS.PlayerMoving and ns.GPS.PlayerMoving()
    -- locked: always click-through (nothing to click on it then; unlocked it's dragged). Each by its own lock (asked
    -- 2026-11-18: the directions text locked apart from the arrow)
    local through = (st.clickThroughCombat and ns.inCombat) or (st.clickThroughMoving and moving)
      or (A.combatFade and A.combatFade.hide) -- (Hide the arrow in combat: no clicks while it fades out either)
    for _, f in ipairs({ frame, dir }) do
      local on = f == dir and show or f == frame and arrowShow
      A.alphaOn[f] = on and true or nil -- (A.CombatFade's steps between these looks)
      f:SetAlpha(on and Alpha() or 0)
      f:EnableMouse(on and not through and not A.Locked(f))
    end
    A.SyncFarmBar(show and not through and not A.Locked(dir))
    grip:SetShown(show and not st.dirLocked)
    if not active then return end
  end
  local sh = A.shore
  if sh and px and not path and not Hidden() then -- (the shore to get out at: Shore.lua)
    local shown = A.EaseStep(A.easeState, ns.Turns.RelativeAngle(px, py, Geo.Facing(), sh.x, sh.y), dt)
    if A.Easing() then A.still = false end
    A.Turn(shown, 0)
    arrow:SetVertexColor(0.35, 0.75, 1)
    jumpIcon:Hide()
    lastSet.rot, lastSet.color, lastSet.jump = nil, nil, nil
    return
  end
  if not px or not path or Hidden() then return end
  if A.heldShown then return end -- (standing on a stop that stays: held where it last pointed, ShowArrived)
  -- (the point aimed at, OPEN_LOOKAHEAD along the path: looked for again once the player has moved TARGET_STILL_YD or the
  -- path is new (each text update), the turn toward it every frame; issue #1048: a search along the path every frame
  -- was most of the arrow's cost walking)
  local tm = A.targetMemo
  local tx, ty = A.StopAim(px, py, cont)
  if tx then -- (Arrow points straight at the next stop: the stop itself, no search along the path)
  elseif tm.path == path and tm.x and (px - tm.x) ^ 2 + (py - tm.y) ^ 2 < A.TARGET_STILL_YD ^ 2 then
    tx, ty = tm.tx, tm.ty
  else
    tx, ty = ns.Turns.Target(path, px, py)
    tm.path, tm.x, tm.y, tm.tx, tm.ty = path, px, py, tx, ty
  end
  if not tx then return end
  -- (a new stop's way taken at once, not eased from the last stop's: AimStep smooths the aim's small jumps along one
  -- way, and a still player's arrow went on easing toward a new stop's aim for a second, no idle rate meanwhile)
  local dest = ns.Nav and ns.Nav.dest
  if dest ~= A.aimDest then A.aimState, A.aimDest = {}, dest end
  local aim = A.AimStep(A.aimState, ns.Turns.RelativeAngle(px, py, 0, tx, ty), dt)
  if math.abs(Wrap(ns.Turns.RelativeAngle(px, py, 0, tx, ty) - aim)) > 1e-3 then A.still = false end
  local rel = Wrap(aim - Geo.Facing())
  local shown = A.EaseStep(A.easeState, rel, dt)
  if A.Easing() then A.still = false end -- (turning: every frame till it's there)
  -- (the color held too: a new one once it's lasted A.COLOR_DWELL, an orange jump at once; another look's color set
  -- meanwhile (gray, blue: lastSet.color cleared) starts it afresh)
  if lastSet.color == nil then A.colorHold = {} end
  local color, jump = A.ColorFor(maneuvers and maneuvers[1], rel, A.colorHold.v)
  if color ~= 4 then
    color = A.Hold(A.colorHold, color, GetTime(), A.COLOR_DWELL, A.COLOR_HOLD_S)
    if A.colorHold.pend then A.still = false end
  else
    A.colorHold.v, A.colorHold.at, A.colorHold.pend = 4, GetTime(), nil
  end
  -- (running straight, nothing changes: the rotation, color and jump icon aren't set again every
  -- frame — they were most of the arrow's cost with arrowHz 0, the 2026-10-07 idle profile)
  if math.abs(shown - (lastSet.rot or 99)) > A.SET_ROT or color ~= lastSet.color or jump ~= lastSet.jump
    or A.tilt ~= lastSet.tilt then
    A.Turn(shown)
    if color == 1 then arrow:SetVertexColor(0.45, 1, 0.45)
    elseif color == 2 then arrow:SetVertexColor(1, 1, 1)
    elseif color == 3 then arrow:SetVertexColor(1, 0.45, 0.35)
    else arrow:SetVertexColor(1, 0.55, 0.1) end
    jumpIcon:SetShown(jump)
    lastSet.rot, lastSet.color, lastSet.jump, lastSet.tilt = shown, color, jump, A.tilt
  end
  if jump then
    jumpIcon:SetAlpha(0.55 + 0.45 * math.sin(GetTime() * 7))
    A.still = false
  end
end

-- Errors are reported once (else the window would just stay invisible).
local sinceUpdate = 0
A.IDLE_HZ, A.IDLE_HZ_LIMITED = 10, 5
local function OnUpdate(_, dt)
  -- (the route's background searches are pumped by the map's OnUpdate, or its pump frame while it's
  -- hidden — not here: hidden frames get no OnUpdate, and with the arrow off nothing pumped, 2026-10-07)
  -- (Options > Performance: the arrow turned at most arrowHz times a second; 0: every frame)
  sinceUpdate = sinceUpdate + dt
  local hz = S().arrowHz or 0
  if hz > 0 and sinceUpdate < 1 / hz then return end
  -- (standing still, facing the same way, nothing pulsing: A.IDLE_HZ, A.IDLE_HZ_LIMITED with arrowHz set; issue #191:
  -- the arrow was most of a still player's cost. A turn or a step is looked at at once: two of the game's calls)
  if A.still and sinceUpdate < 1 / (hz > 0 and A.IDLE_HZ_LIMITED or A.IDLE_HZ) then
    local px, py = Geo.PlayerWorld()
    if px == A.lastX and py == A.lastY and Geo.Facing() == A.lastFacing then return end
  end
  dt, sinceUpdate = sinceUpdate, 0
  local t0 = ns.PerfStart and ns.PerfStart()
  local ok, err = pcall(Update, dt)
  if t0 then ns.PerfEnd("arrow window", t0) end
  if not ok then
    A.lastError = tostring(err)
    if not A.errorShown then
      A.errorShown = true
      ns.Print(string.format(L["direction arrow error: %s"], tostring(A.lastError)))
    end
  end
end

function A.Describe()
  if not frame then return "not created" end
  return string.format("shown=%s visible=%s alpha=%.2f route=%s arrow=%.0fx%.0f directions=%s %.0fx%.0f snap=%s%s",
    tostring(frame:IsShown()), tostring(frame:IsVisible()), frame:GetAlpha(), tostring(ns.Nav.route ~= nil),
    frame:GetWidth(), frame:GetHeight(), tostring(dir:IsShown()), dir:GetWidth(), dir:GetHeight(),
    Snapped() and Side() or "off", A.lastError and (" error: " .. A.lastError) or "")
end

-- The arrow panel's size and place: snapped, against the directions' side (as tall as them on the left or right, as
-- wide above or below), the two kept on the screen as one; apart, a box round the arrow at its own spot.
local function Layout()
  local st, px = S(), Px()
  local col = px + 2 * A.PAD
  slot:SetSize(px, px)
  arrow:SetSize(px, px) -- (questing, half that: from the next text update)
  jumpIcon:SetSize(K(24), K(24))
  jumpIcon:ClearAllPoints()
  jumpIcon:SetPoint("CENTER", arrow, "BOTTOMLEFT", K(6), K(6))
  dist:SetWidth(px + 12) -- (within the arrow's column: wraps there)
  if Snapped() then
    st.arrowFreePoint = nil -- (unsnapped again, it starts where it is then)
    local side = Side()
    frame:ClearAllPoints()
    if side == "left" or side == "right" then
      local a, b = side == "left" and "RIGHT" or "LEFT", side == "left" and "LEFT" or "RIGHT"
      frame:SetPoint("TOP" .. a, dir, "TOP" .. b)
      frame:SetPoint("BOTTOM" .. a, dir, "BOTTOM" .. b)
      frame:SetWidth(col)
    else
      local a, b = side == "top" and "BOTTOM" or "TOP", side == "top" and "TOP" or "BOTTOM"
      frame:SetPoint(a .. "LEFT", dir, b .. "LEFT")
      frame:SetPoint(a .. "RIGHT", dir, b .. "RIGHT")
      frame:SetHeight(col)
    end
    frame:SetClampedToScreen(false)
    if Hidden() then col = 0 end -- (no arrow to keep on the screen with them)
    dir:SetClampRectInsets(side == "left" and -col or 0, side == "right" and col or 0, side == "top" and col or 0,
      side == "bottom" and -col or 0)
  else
    local p = st.arrowFreePoint
    if type(p) ~= "table" then -- (just unsnapped: where it is now)
      local left, top = frame:GetLeft(), frame:GetTop()
      p = left and top and { "TOPLEFT", "UIParent", "BOTTOMLEFT", left, top } or { "CENTER", "UIParent", "CENTER", 0, 200 }
      st.arrowFreePoint = p
    end
    frame:ClearAllPoints()
    frame:SetPoint(p[1], _G[p[2]] or UIParent, p[3], p[4], p[5])
    frame:SetSize(col, col)
    frame:SetClampedToScreen(true)
    dir:SetClampRectInsets(0, 0, 0, 0)
  end
end

-- Hide the direction arrow in combat (`combatHideArrow`), faded as the map is (item 276, 1.4.11; Core.lua's
-- ns.NewCombatFade): the arrow and the directions eased out as the fight starts, then hidden; shown after it and eased
-- back in. Each frame of it only sets their opacity (the update's own look may be a few frames apart, arrowHz).
A.alphaOn = {}
function A.CombatFade()
  if not A.combatFade then
    A.combatFade = ns.NewCombatFade(function()
      for _, f in ipairs({ frame, dir }) do
        if f then f:SetAlpha(A.alphaOn[f] and Alpha() or 0) end
      end
    end, function(hide)
      if hide then A.Apply() end -- (faded out: hidden now)
    end)
  end
  return A.combatFade
end

-- Whether a fight starting or ending changes the arrow (Core's CombatChanged): Hide the direction arrow in combat, its
-- own opacity in combat, or its combat fade under way or done. (Click-through in combat is the update's.)
function A.CombatNeedsApply()
  local st = S()
  local cf = A.combatFade
  if st.combatHideArrow or (cf and (cf.hide or cf.k < 1)) then return true end
  return (st.arrowCombatAlpha or 1) ~= 1
end

function A.Apply()
  if not frame then return end
  local st = S()
  if type(st.dirPoint) ~= "table" then st.dirPoint, st.dirSize = A.FromOld(st.arrowPoint, st.arrowSize) end
  local p = st.dirPoint
  dir:ClearAllPoints()
  dir:SetPoint(p[1], _G[p[2]] or UIParent, p[3], p[4], p[5])
  local minH = MinHeight()
  if dir.SetResizeBounds then dir:SetResizeBounds(120, minH, 900, 700)
  elseif dir.SetMinResize then dir:SetMinResize(120, minH) end
  local size = st.dirSize or { 296, 97 }
  dir:SetSize(size[1], math.max(size[2], minH))
  frame:SetMovable(not st.arrowLocked)
  dir:SetMovable(not st.dirLocked)
  -- (each its own background, asked 2026-10-30: the directions' is the arrow's until it's set)
  frame:SetBackdropColor(0, 0, 0, st.arrowBg or 0.55)
  dir:SetBackdropColor(0, 0, 0, st.dirBg or st.arrowBg or 0.55)
  dir:SetResizable(not st.dirLocked)
  Layout()
  local k = TextScale()
  for _, fs in ipairs({ line1, line2, line3, line4, dist }) do ScaleText(fs, k) end
  for i, row in ipairs(rows) do
    ScaleText(row, k)
    PlaceRow(i)
  end
  grip:SetShown(not st.dirLocked)
  -- (none in a battleground or an arena: asked 2026-11-10, GPSFrame.lua's ns.InBattleground)
  local cf = A.CombatFade()
  cf.Want(ns.inCombat and st.combatHideArrow, frame:IsShown())
  if cf.hide then -- (no clicks from the fight's start, not after the fade: asked 2026-12-11; the update gives them back)
    frame:EnableMouse(false)
    dir:EnableMouse(false)
  end
  local on = st.arrow and not cf.Hidden() and not (ns.InBattleground and ns.InBattleground())
  frame:SetShown(on)
  dir:SetShown(on and st.dirShown ~= false)
  A.ApplyStyle() -- (Arrow style: classic or 3D)
  A.SyncInk() -- (Arrow tattoo: none, Horde, Alliance)
  lastSet.rot = nil -- (its size may have changed: set again)
  textWait = 0 -- refresh now
end

-- A right-click on the arrow or the directions, unlocked (asked 2026-11-11: "support right clicking either one with a
-- popup next to the mouse to confirm locking its position, then after locking it another popup telling them where in
-- options to unlock it in the future"): "Lock ... here?" by the mouse, then where the lock is. Not in the tutorial,
-- which unlocks them for its own steps and puts the player's setting back after. Each has its own lock since 1.3.9
-- (asked 2026-11-18, "a separate lock option for the directions text than the arrow"): `arrowLocked` the arrow's,
-- `dirLocked` the directions text's (Core.lua's InitDB: the old shared lock's value at first).
-- The panel's lock: the directions' `dirLocked`, the arrow's `arrowLocked`.
-- With no route, the placeholder shows (unlocked) only while there's a reason to place them: Options open, the tutorial.
function A.Placing()
  if ns.Tutorial and ns.Tutorial.run then return true end
  if ns.Setup and ns.Setup.OnDirections and ns.Setup.OnDirections() then return true end -- (the setup's directions page, item 172)
  return (ns.Options and ns.Options.IsShown and ns.Options.IsShown()) and true or false
end
function A.Locked(f)
  local st = S()
  if f ~= nil and f == dir then return st.dirLocked == true end
  return st.arrowLocked == true
end
local function ByMouse(f)
  local x, y = 0, 0
  if GetCursorPosition then x, y = GetCursorPosition() end
  local s = UIParent and UIParent.GetEffectiveScale and UIParent:GetEffectiveScale() or 1
  if not s or s <= 0 then s = 1 end
  f:SetPoint("BOTTOMLEFT", UIParent, "BOTTOMLEFT", (x or 0) / s + 12, (y or 0) / s + 12)
end
-- `f`: the panel (A.dir: the directions text; anything else: the arrow).
function A.Lock(f)
  local isDir = f ~= nil and f == dir
  if isDir then S().dirLocked = true else S().arrowLocked = true end
  A.Apply()
  RefreshOptions()
  if ns.Ask then
    local text = isDir and L["Locked. To unlock it later: Options > Directions > Lock directions text position."]
      or L["Locked. To unlock it later: Options > Directions > Lock arrow position."]
    A.lockTold = ns.Ask("AzerothGPSArrowLock", text, OKAY or "OK", nil, nil, nil,
      { place = ByMouse, single = true, strata = "DIALOG" })
  end
end
function A.AskLock(f)
  if A.Locked(f) or (ns.Tutorial and ns.Tutorial.run) or not ns.Ask then return nil end
  local isDir = f ~= nil and f == dir
  local text = isDir and L["Lock the directions text in place here?"] or L["Lock the arrow in place here?"]
  A.lockAsk = ns.Ask("AzerothGPSArrowLock", text, nil, nil, function() A.Lock(f) end, nil, { place = ByMouse, strata = "DIALOG" })
  return A.lockAsk
end

-- Told once, to a player who had them locked before unlocked became the default (asked 2026-11-11: "One time pop up
-- for existing users to ask if they want to unlock the arrow and directions and how they can lock it back", then
-- "preemptively set them to unlocked ... [Leave Unlocked] [Lock]"): they're unlocked first, then the popup says so
-- and how to lock them again; Lock puts the lock back, anything else leaves them unlocked. A few seconds after
-- login. A new install, or a player who has them unlocked already: never. Put off to a later login while the
-- tutorial runs, in a fight, or with the arrow turned off. Once for the account (db.arrowUnlockOffered).
A.UNLOCK_OFFER_WAIT = 6
function A.OfferUnlock()
  local db = ns.db
  if not db or db.arrowUnlockOffered or not ns.Ask then return nil end
  local st = S()
  if not st.arrowLocked and not st.dirLocked then
    db.arrowUnlockOffered = true
    return nil
  end
  if not st.arrow or (ns.Tutorial and ns.Tutorial.run) or ns.inCombat then return nil end
  db.arrowUnlockOffered = true
  st.arrowLocked, st.dirLocked = false, false -- (both: the lock was one when this was asked)
  A.Apply()
  RefreshOptions()
  A.unlockAsk = ns.Ask("AzerothGPSArrowUnlock", L["Directions and the arrow are now unlocked by default. You can move them now if you wish.\n\nTo lock them again: right-click either one, or Options > Directions > Lock arrow position and Lock directions text position."], L["Leave Unlocked"], L["Lock"], nil, function(clicked)
    if not clicked then return end -- (Escape, the close button: left unlocked)
    S().arrowLocked, S().dirLocked = true, true
    A.Apply()
    RefreshOptions()
  end, { strata = "DIALOG" })
  return A.unlockAsk
end

-- A panel: dragged while unlocked. The directions snapped carry the arrow; the arrow dragged comes off them (from where
-- it is), and dropped against a side of them snaps there.
local function Panel(name)
  local f = CreateFrame("Frame", name, UIParent, "BackdropTemplate")
  f:SetFrameStrata("MEDIUM")
  f:SetClampedToScreen(true)
  f:EnableMouse(true)
  f:RegisterForDrag("LeftButton")
  f:SetScript("OnDragStart", function(self)
    local st = S()
    if A.Locked(self) then return end -- (each by its own lock; the directions dragged carry a snapped arrow, locked or not)
    if self == frame and Snapped() then
      local left, top = frame:GetLeft(), frame:GetTop()
      st.arrowSnap = false
      st.arrowFreePoint = left and top and { "TOPLEFT", "UIParent", "BOTTOMLEFT", left, top } or nil
      A.Apply()
      RefreshOptions()
    end
    A.moving = self
    self:StartMoving()
  end)
  f:SetScript("OnDragStop", function(self)
    if A.moving then A.moving:StopMovingOrSizing() end
    A.moving = nil
    SavePositions()
    if self == frame and not Snapped() and S().dirShown ~= false then
      local a, d = Rect(frame), Rect(dir)
      local side = a and d and A.SnapSide(a, d)
      if side then
        S().arrowSnap, S().arrowSide = true, side
        A.Apply()
        RefreshOptions()
      end
    end
  end)
  f:SetScript("OnMouseUp", function(_, button)
    if button == "RightButton" and not A.moving then A.AskLock(f) end
  end)
  f:SetBackdrop({ bgFile = "Interface\\Buttons\\WHITE8X8" })
  f:SetBackdropColor(0, 0, 0, 0.55)
  return f
end

-- The first line kept clear of the icons in the panel's top right corner (Kooki3z, 2026-11-22: the Target button
-- covered "yd" at the end of "Continue straight, then make a U-turn in 40 yd"): the Quest Route (Sprint) icon and the
-- Target button (GPSFrame's, its spot "sprint" or "corner": G.TargetNpcSpot), their width and CORNER_GAP more off its
-- right end; the line then shortens as for a narrow panel (UpdateText's short form). Set again only on a change.
A.LINE_RIGHT, A.CORNER_GAP = 8, 3
function A.ReserveCorner()
  if not (line1 and dir) then return end
  local reserve = 0
  if stale and stale:IsShown() then reserve = 3 + (stale.GetWidth and stale:GetWidth() or 18) end
  local G = ns.GPS
  local b = G and G.targetBtn
  if b and b:IsShown() and b.host == dir then
    reserve = (reserve > 0 and reserve + 2 or 3) + (b.GetWidth and b:GetWidth() or 18)
  end
  local right = reserve > 0 and math.max(A.LINE_RIGHT, reserve + A.CORNER_GAP) or A.LINE_RIGHT
  if A.lineRight == right then return end
  A.lineRight = right
  line1:ClearAllPoints()
  line1:SetPoint("TOPLEFT", 8, -8)
  line1:SetPoint("RIGHT", -right, 0)
end

function A.Init()
  if frame then return end
  dir = Panel("AzerothGPSDirections")
  dir:SetSize(296, 97)
  frame = Panel("AzerothGPSArrow")
  frame:SetSize(A.ARROW_PX + 2 * A.PAD, A.ARROW_PX + 2 * A.PAD)
  A.frame, A.dir = frame, dir -- (the tests)

  -- the quest route is missing a new quest (see Update): click it to remake the route. Its
  -- own button, so it takes clicks even while the panel is click-through (locked)
  stale = CreateFrame("Button", nil, dir)
  stale:SetSize(18, 18)
  stale:SetPoint("TOPRIGHT", -3, -3)
  stale:SetFrameLevel(dir:GetFrameLevel() + 5)
  local sicon = stale:CreateTexture(nil, "ARTWORK")
  sicon:SetAllPoints()
  sicon:SetTexture(SPRINT_ICON)
  sicon:SetTexCoord(0.08, 0.92, 0.08, 0.92)
  local shl = stale:CreateTexture(nil, "HIGHLIGHT")
  shl:SetAllPoints()
  shl:SetColorTexture(1, 1, 1, 0.25)
  stale:SetScript("OnClick", function()
    if ns.GPS and ns.GPS.QuestRerouteClick then ns.GPS.QuestRerouteClick() end
  end)
  stale:SetScript("OnEnter", function(self)
    GameTooltip:SetOwner(self, "ANCHOR_LEFT")
    GameTooltip:SetText(L["Quest Route"], 1, 1, 1)
    GameTooltip:AddLine(L["You picked up or finished a quest since this quest route was made. Click to make it again with new quests and turn-ins."], nil, nil, nil, true)
    GameTooltip:Show()
  end)
  stale:SetScript("OnLeave", GameTooltip_Hide)
  stale:Hide()
  A.stale = stale -- (the Target button goes left of it: GPSFrame's G.TargetNpcSpot)

  -- resize grip (the directions' bottom-right), while unlocked
  grip = CreateFrame("Button", nil, dir)
  grip:SetSize(14, 14)
  grip:SetPoint("BOTTOMRIGHT", -2, 2)
  grip:SetNormalTexture("Interface\\ChatFrame\\UI-ChatIM-SizeGrabber-Up")
  grip:SetHighlightTexture("Interface\\ChatFrame\\UI-ChatIM-SizeGrabber-Highlight")
  grip:SetPushedTexture("Interface\\ChatFrame\\UI-ChatIM-SizeGrabber-Down")
  grip:SetScript("OnMouseDown", function()
    if S().dirLocked then return end
    A.sizing = true
    dir:StartSizing("BOTTOMRIGHT")
  end)
  grip:SetScript("OnMouseUp", function() if A.sizing then EndSizing() end end)
  A.grip = grip

  -- the arrow's spot: fixed in the middle of its panel, so a smaller arrow (questing) stays centered in it
  slot = frame:CreateTexture(nil, "BACKGROUND")
  slot:SetSize(A.ARROW_PX, A.ARROW_PX)
  slot:SetPoint("CENTER")
  arrow = frame:CreateTexture(nil, "ARTWORK")
  arrow:SetSize(A.ARROW_PX, A.ARROW_PX)
  arrow:SetPoint("CENTER", slot, "CENTER")
  ns.SetIcon(arrow, "atlas:" .. ARROW_ATLAS, ARROW_FILE)
  A.styleShown = "classic"
  A.arrowTex = arrow -- (the tests: the unchanged-skip counts its Sets)
  -- the arrow tattoo's ink over it, never tinted (A.SyncInk)
  ink = frame:CreateTexture(nil, "ARTWORK", nil, 1)
  ink:SetAllPoints(arrow)
  ink:Hide()
  A.inkTex = ink -- (the tests)
  -- a drop off a ledge coming up: a flashing jump icon by the arrow
  jumpIcon = frame:CreateTexture(nil, "OVERLAY")
  jumpIcon:SetTexture("Interface\\Icons\\Spell_Magic_FeatherFall")
  jumpIcon:Hide()
  -- (the route's first step a hearthstone or teleport: its icon in the arrow's place, glowing, and its
  -- button over it: the panel's own texture shows it whatever the secure button does)
  useIcon = frame:CreateTexture(nil, "ARTWORK")
  useIcon:SetSize(A.USE_PX, A.USE_PX)
  useIcon:SetPoint("CENTER", slot, "CENTER")
  useIcon:Hide()
  useGlow = frame:CreateTexture(nil, "OVERLAY")
  useGlow:SetTexture("Interface\\Buttons\\UI-ActionButton-Border")
  useGlow:SetBlendMode("ADD")
  useGlow:SetVertexColor(1, 0.85, 0.3)
  useGlow:SetSize(A.USE_PX * 1.9, A.USE_PX * 1.9)
  useGlow:SetPoint("CENTER", useIcon, "CENTER")
  useGlow:Hide()
  if ns.GPS and ns.GPS.NewUseButton then
    useBtn = ns.GPS.NewUseButton("AzerothGPSArrowUseButton", frame, A.USE_PX)
    if useBtn then useBtn.icon:SetAlpha(0) end -- (clear: the icon under it is the panel's)
  end
  bang = frame:CreateTexture(nil, "ARTWORK")
  bang:SetSize(40, 40)
  bang:SetPoint("CENTER", arrow, "CENTER")
  bang:SetTexture(QUEST_ICON)
  bang:Hide()
  dist = frame:CreateFontString(nil, "OVERLAY", "GameFontHighlightSmall") -- questing: yards to the spot
  dist:SetPoint("TOP", arrow, "BOTTOM", 0, -2)
  dist:SetJustifyH("CENTER")
  dist:Hide()

  line1 = dir:CreateFontString(nil, "OVERLAY", "GameFontNormal")
  line1:SetPoint("TOPLEFT", 8, -8)
  line1:SetPoint("RIGHT", -8, 0)
  line1:SetJustifyH("LEFT")
  A.line1, A.rows = line1, rows -- (the tests)
  A.distText = dist -- (the tests: "Arrived" under the arrow)
  A.bangTex = bang -- (the tests: the quest "!" by the arrow)
  line2 = dir:CreateFontString(nil, "OVERLAY", "GameFontHighlightSmall")
  A.line2 = line2 -- (the tests: the countdown of StreetView's offer)
  line2:SetPoint("TOPLEFT", line1, "BOTTOMLEFT", 0, -2)
  line2:SetPoint("RIGHT", -8, 0)
  line2:SetJustifyH("LEFT")
  line3 = dir:CreateFontString(nil, "OVERLAY", "GameFontHighlightSmall")
  line3:SetPoint("TOPLEFT", line2, "BOTTOMLEFT", 0, -4)
  line3:SetPoint("RIGHT", -8, 0)
  line3:SetJustifyH("LEFT")
  line4 = dir:CreateFontString(nil, "OVERLAY", "GameFontDisableSmall")
  line4:SetPoint("TOPLEFT", line3, "BOTTOMLEFT", 0, -3)
  line4:SetPoint("RIGHT", -8, 0)
  line4:SetJustifyH("LEFT")
  rowsUnder = line4
  -- (a supported UI's font, outline and shadow on the directions, our sizes and colors kept: UIFont.lua)
  if ns.UIFont then ns.UIFont.Register(line1, line2, line3, line4, dist) end

  frame:SetScript("OnUpdate", OnUpdate)
  for _, f in ipairs({ frame, dir }) do
    f:SetAlpha(0)
    f:EnableMouse(false)
  end
  A.Apply()
end
