-- Map menu tips (item 252, Kooki3z 2026-12-09): each time the map menu opens, a one-line tip about a feature the player
-- may not know shows just over the bottom row of map menu buttons, right of the column going up, on a see-through black
-- strip in the GPS window's style. It stays MT.SHOW_SECONDS, then fades out over MT.FADE_SECONDS; the mouse over it keeps
-- it from fading. One tip each time the menu opens, in turn through MT.TIPS (never the one shown last), the place in the
-- list kept for the account (ns.db.mapTipLast). Not the first time the menu opens, when "Right-click any button for its
-- settings." shows there (MenuFlyouts.lua's G.FlyoutHint). Shut with the menu.
--
-- Its small yellow X (top right, as the height profile strip's X, MapExtras.lua) turns tips off: the option `mapTips`
-- (Options > Map, "Show tips when the map menu opens") turns them back on. A left-click on the tip opens a popup centered
-- on the map (ns.CenterOnMap; the popup window style, ns.Window) with a few sentences more about that feature and where
-- to find it; it closes with the map (ns.MAP_POPUPS). With a controller, the View Controls button (RB unless changed)
-- opens it while the tip shows, and B closes it (MT.PadRun, ahead of Pad.Run's own controls). Its Open Settings button
-- (a tip with a `setting` or `section`, item 274) opens Options there and closes the popup; A presses it (A closes a
-- popup without one).
--
-- The strip sits at the button layer's own level, as the height profile strip (item 134): every map menu button (the
-- column, the bottom row, a group's flyout) is over it, drawn over it and taking the mouse where they overlap (Kooki3z's
-- addendum: "buttons always goes on top of the tooltip preview until they click it for the more information"). Only the
-- popup goes over everything.
--
-- Every tip says only what the addon does now (checked against the code and CHANGELOG when written).
local _, ns = ...
local L = ns.L or setmetatable({}, { __index = function(_, k) return k end })
local Format = ns.Format or string.format

local MT = {}
ns.MapTips = MT

MT.SHOW_SECONDS = 10 -- (shown in full this long)
MT.FADE_SECONDS = 1 -- (then fades out over this)
MT.H = 22 -- UI units: the strip's height
MT.PAD = 8 -- (the text's margin on the left)
MT.GAP = 6 -- (between the strip and the map menu button on its left, and what's under it)
MT.RIGHT_CLEAR = 44 -- (off the map's right edge: the round buttons in its corner, as the height strip's ends)
MT.MIN_W = 120 -- (narrower than this: no tip)
MT.H2 = 34 -- (two lines: its text wrapped, the strip growing upward; item 1.4.11)
MT.CLEAR_GAP = 6 -- (short of the bottom controls on its right: Confirm Route, the coordinates line)
MT.REPLACE_EVERY = 0.25 -- (seconds: placed again while shown, as those come and go and the map is sized)
MT.BG_ALPHA = 0.6
MT.CLOSE_SIZE = 14 -- (the X, as the height strip's: MapExtras' CLOSE_SIZE)
MT.CLOSE_ALPHA, MT.CLOSE_LIT_ALPHA = 0.6, 1
MT.POPUP = "AzerothGPSMapTip"
MT.POPUP_W = 360
MT.OPEN_W = 130 -- (the popup's Open Settings button, item 274: its width, wider for a longer label)
MT.OPEN_ROOM = 10 -- (and the popup that much taller with it)
MT.ROW_GAP = 6 -- (between the popup's bottom-row buttons, and the foot's count)
MT.PAD_ACTION = "viewControls" -- (the controller's button for the popup: View Controls, a no-op in the open menu)

-- The tips: `title` (the popup's), `text` (the strip's one line) and `more` (the popup's few sentences, where to find
-- it last). A tip about something set in Options names no path there: its popup has an Open Settings button instead
-- (item 274, Kooki3z 2026-12-10, "instead of telling them where the setting is in options provide a button that goes
-- there for them"), to `setting` (a setting's key: Options at its page's section, O.SettingSpec) or `section` ({ page
-- id, section title }, O.ShowSettingsAt). A tip with neither has no button.
MT.TIPS = {
  { id = "questHide", title = L["Hide a quest's area"],
    text = L["Shift-click a quest's area on the map to hide it."],
    more = L["Shift-click a quest's area on the map, or one of its objective icons, to hide that quest's area. Shift-click the objective icon again to show it. Other quests' areas stay as they are."],
    setting = "questAreaShiftClick" },
  { id = "questText", title = L["Quest details"],
    text = L["Right-click a quest's area or objective icon for its quest text."],
    more = L["A small panel shows the quest's title and level, its objectives with your progress, and its description. Scroll it with the mouse wheel, drag it where you like, and close it with its X, Escape, or another right-click on the same quest.\n\nOn the GPS map and in the game's world map."] },
  { id = "questStop", title = L["Quest stops"],
    text = L["Double-click a quest icon on the map to add it as a stop."],
    more = L["Double-click a quest's objective or turn-in icon on the map, or a cave entrance, to add a stop there. Add several and the route goes through them all.\n\nHover an icon to see what its clicks do."] },
  { id = "stops", title = L["Stops"],
    text = L["Double-click the map to add a stop; right-click its marker to remove it."],
    more = L["Double-click anywhere on the map to add a stop there; each stop gets its own marker. Right-click a stop's marker to remove just that one, or click Clear Route to remove them all."] },
  { id = "nogo", title = L["Draw a No-Go Area"],
    text = L["Draw a No-Go Area to keep your routes out of a place."],
    more = L["Drag a loop around a place on the map: routes keep out of it, on every character, until you remove it by right-clicking its edge. A route still goes in when you or a stop are inside it.\n\nIn the map menu: Map Layers > Route > Draw a No-Go Area."] },
  { id = "savedRoutes", title = L["Saved Routes"],
    text = L["Save your route under a name and load it again later."],
    more = L["Save the route you have under a name, then load, rename or delete your saved routes from the list.\n\nIn the map menu: Map Layers > Route > Saved Routes. Also /agps routes."] },
  { id = "markMap", title = L["Mark the Map"],
    text = L["Report a Problem: Mark the Map shows us exactly where it went wrong."],
    more = L["In Report a Problem, click Mark the Map to drop up to 20 marks on the map (a road missing, a wall here, and more). They go with your report, so we see the exact spot.\n\nIn the map menu: Report a Problem."] },
  { id = "shopping", feature = "FEATURE_SHOPPING", title = L["Shopping list"],
    text = L["Keep a shopping list of food, water, ammo and reagents: /agps shop."],
    more = L["Add the items you keep stocked and how many of each. In town, AzerothGPS can route you to the fewest, nearest vendors that sell what's missing, and the directions say so when you leave town short.\n\nAlso /agps shop."],
    section = { "Routing", L["Shopping list"] } },
  { id = "party", title = L["Route to a party member"],
    text = L["Right-click a party member's icon on the map to route to them."],
    more = L["Right-click or double-click a party member's icon on the map: the route follows them as they move.\n\nAlso /agps routeto and their name."] },
  { id = "flyouts", title = L["Map menu settings"],
    text = L["Right-click any map menu button for its own settings."],
    more = L["Each map menu button's right-click opens a small panel with its most-used settings, and a link to all of them in Options. Right-click the map menu button itself for the map's style and following."] },
  { id = "farm", title = L["Draw a Farming Area"],
    text = L["Right-click Draw a Farming Area to route every herb or ore node in the zone."],
    more = L["Click Draw a Farming Area and drag a loop around the nodes you want: the route visits every known node inside, round and round. Right-click it instead to route every node in the zone.\n\nIn the map menu: Herbs, Ore and Farming."] },
  { id = "jumps", title = L["Jumps and swims"],
    text = L["Hover a jump on the route to see where it lands."],
    more = L["Hover a planned jump on the map: a ring shows where it lands and how far you drop. Right-click a jump or a swim on the route to avoid them for this stop."],
    section = { "Routing", L["Jumping"] } },
  { id = "rides", title = L["Boats, zeppelins and the tram"],
    text = L["Right-click a boat, zeppelin or tram icon so routes don't use it."],
    more = L["Right-click a dock's icon on the map and routes no longer use that ride. Turn it back on, or turn all boats, zeppelins or the Deeprun Tram off at once, in the settings."],
    section = { "Routing", L["Zeppelins, boats and the tram"] } },
  { id = "centerMap", title = L["Center map"],
    text = L["Hold the Center map key for a see-through map in the middle of your screen."],
    more = L["While you hold its key, a see-through map with the route, stops and icons shows in the middle of the screen, turning with you; let go and it's gone. It works in combat too."],
    section = { "Map", L["Center map"] } },
  { id = "extraWindow", title = L["Extra map window"],
    text = L["A second GPS map window can stay open on another monitor."],
    more = L["Tick Extra map window for a second GPS map window you can leave open. Escape never closes it, and the route, stops and settings are the same in both."],
    setting = "extraWindow" },
  { id = "logo", title = L["Minimize the map"],
    text = L["Double-click the AzerothGPS logo to shrink the map to just the logo."],
    more = L["Double-click the logo on the map window's corner to minimize the map to the logo; double-click it again to bring the map back. Right-click the logo for the options."] },
  { id = "dungeons", title = L["Dungeons and raids"],
    text = L["Click a dungeon entrance on the map to see its map and bosses."],
    more = L["Click a dungeon's or raid's entrance icon on the map to open its map, with its bosses in the usual order; right-click goes back out. Some don't have a map yet."] },
  { id = "quickFind", title = L["Quick Find"],
    text = L["Quick Find takes you to the nearest repair, vendor or innkeeper."],
    more = L["Click Quick Find in the map menu for the common places: repair, vendor, innkeeper and more. Pick one for a stop at the nearest, by travel time."] },
  { id = "search", title = L["Search Places"],
    text = L["Search Places finds NPCs, trainers and enemies by name."],
    more = L["Type a name, or a word like \"repair\" or \"mage trainer\", in Search Places (the magnifier in the map menu). Pick a result for a stop there, or click its Pin button to keep a pin on the map."] },
  -- (1.4.16: Quick Search's key, named as it's bound now; its words set as it shows, MT.Fill and MT.SearchKeyWords)
  { id = "searchKey", title = L["Quick Search"], fill = function(tip) MT.SearchKeyWords(tip) end,
    section = { "Quick buttons", L["Keys"] } },
  { id = "import", title = L["Import and Share"],
    text = L["Paste TomTom /way lines into Import and Share to make them stops."],
    more = L["Paste TomTom /way lines to make them the route's stops, or copy or send your route to someone else. Copy your map data (herbs, ore, NPCs, pins, roads, walls) for other players, and import theirs.\n\nIn the map menu: Import and Share."] },
  { id = "questRoute", title = L["Quest Route"],
    text = L["Quest Route takes you through your quests; right-click it to choose how."],
    more = L["Click Quest Route in the map menu for one trip through your quests' objectives and turn-ins. Right-click it to choose how it routes."],
    section = { "Routing", L["Quest Route"] } },
  { id = "pause", title = L["Pause Routing"],
    text = L["Pause Routing keeps your stops while you aren't following the route."],
    more = L["Pause Routing stops working out and drawing the route, the stops kept: less work while you aren't following it. Click it again to resume, worked out from where you are.\n\nIn the map menu, or /agps pause."] },
  { id = "routeColor", title = L["Route color"],
    text = L["Pick your route's color and your first stop's raid icon."],
    more = L["The route can match each stop's raid icon, or be pink, black or rainbow for the first stop or all of them. You can also choose which raid icon your first stop gets."],
    setting = "routeColor" },
  { id = "tattoo", title = L["Arrow tattoo"],
    text = L["Ink a Horde or Alliance emblem on the 3D arrow."],
    more = L["Pick a tattoo for the 3D direction arrow: the Horde's or the Alliance's emblem in faded ink."],
    setting = "arrowTattoo" },
  { id = "controller", title = L["Controller"],
    text = L["Playing with a controller? AzerothGPS works with one too."],
    more = L["Pan, zoom, set stops and open the map menu without the mouse. The controller settings show each button on a drawing: click one to choose what it does. View Controls shows them all over the screen."],
    section = { "Controller", L["Buttons"] } },
  { id = "fly", title = L["Fly instead of a long walk"],
    text = L["Let a flight win over a long walk in Options > Routing."],
    more = L["Fly instead of a long walk lets a flight win when it's only a few minutes slower than walking. Set how many minutes in the settings, under Use flight paths."],
    setting = "flyAllowance" },
}
-- Quick Search's tip (1.4.16, Kooki3z: Ctrl+S "as a tip when opening map menu"): the key the player has on it now
-- (Core.lua's ns.SearchKey, given once at login when free), or where to set one.
function MT.SearchKeyWords(tip)
  local SK = ns.SearchKey
  local key = SK and SK.KeyText and SK.KeyText()
  if key then
    tip.text = Format(L["Tip: Press %s to search."], key)
    tip.more = Format(L["Press %s anywhere to open the map with its search box ready to type in. Change the key in the game's Key Bindings, under AddOns."], key)
  else
    tip.text = L["Tip: Set a Quick Search key in Key Bindings > AddOns."]
    tip.more = L["Set a key for Quick Search in the game's Key Bindings, under AddOns: it opens the map with its search box ready to type in."]
  end
end
-- A tip's words brought up to date (a tip with `fill`), before it shows.
function MT.Fill(tip)
  if tip and tip.fill then pcall(tip.fill, tip) end
  return tip
end
-- (a tip about a feature held back, its ns.FEATURE_* flag off (Core.lua): left out, the Shopping list until 1.4.11)
for i = #MT.TIPS, 1, -1 do
  local f = MT.TIPS[i].feature
  if f and not ns[f] then table.remove(MT.TIPS, i) end
end

for _, tip in ipairs(MT.TIPS) do MT.Fill(tip) end

local function S() return ns.settings and ns.settings.gps or {} end
-- Tips on: the option, on by default.
function MT.On() return S().mapTips ~= false end
function MT.Count() return #MT.TIPS end

-- The next tip: the one after the last shown (round at the end), the place kept for the account. Its index.
function MT.Next()
  local n = #MT.TIPS
  if n == 0 then return nil end
  local db = ns.db
  local last = db and tonumber(db.mapTipLast) or 0
  local i = (math.floor(last) % n) + 1
  if db then db.mapTipLast = i end
  return i
end

local function LightClose(b, lit)
  b:SetAlpha(lit and MT.CLOSE_LIT_ALPHA or MT.CLOSE_ALPHA)
  if lit then b.x:SetTextColor(1, 0.95, 0.45) else b.x:SetTextColor(1, 0.82, 0) end
end

-- The controller's button for the popup, as the pad's labels say it ("RB"), or nil: no controller in use, or the
-- control on no button.
function MT.PadLabel()
  local P = ns.Pad
  if not (P and P.used and P.Key and P.ActionLabel) then return nil end
  if not P.Key(MT.PAD_ACTION) then return nil end
  return P.ActionLabel(MT.PAD_ACTION)
end

-- Map G's strip, made once on its button layer (G.topLayer), at the layer's own level: under every button on it.
function MT.Make(G)
  if not G or G.tips or G.square or G.center then return G and G.tips end
  local top, mb = G.topLayer, G.mapButton
  if not (top and mb) then return nil end
  local f = CreateFrame("Frame", nil, top, "BackdropTemplate")
  f.agpsMapTip = true
  f:SetFrameLevel(top:GetFrameLevel())
  f:SetHeight(MT.H)
  f:Hide()
  f:EnableMouse(true)
  if f.SetBackdrop then
    f:SetBackdrop({ bgFile = "Interface\\Buttons\\WHITE8X8", edgeFile = "Interface\\Buttons\\WHITE8X8", edgeSize = 1 })
    f:SetBackdropColor(0, 0, 0, MT.BG_ALPHA)
    f:SetBackdropBorderColor(0.15, 0.15, 0.15, 1) -- (the GPS window's own border, as the quest panel's)
  end
  -- (the X: the height profile strip's look, MapExtras.lua; its whole button the letter's)
  local close = CreateFrame("Button", nil, f)
  close:SetSize(MT.CLOSE_SIZE, MT.CLOSE_SIZE)
  close:SetPoint("TOPRIGHT", f, "TOPRIGHT", -1, 0)
  if close.SetHitRectInsets then close:SetHitRectInsets(0, 0, 0, 0) end
  close:RegisterForClicks("LeftButtonUp")
  local x = close:CreateFontString(nil, "OVERLAY", "GameFontNormalSmall") -- (the game's own yellow)
  x:SetPoint("CENTER", 0, 0)
  x:SetShadowOffset(1, -1)
  x:SetText("X")
  close.x = x
  LightClose(close, false)
  close:SetScript("OnClick", function() MT.TurnOff(G) end)
  close:SetScript("OnEnter", function(self)
    LightClose(self, true)
    GameTooltip:SetOwner(self, "ANCHOR_TOP")
    GameTooltip:SetText(L["Tips"], 1, 1, 1)
    ns.TipAction(GameTooltip, L["Click: turn tips off (Options > Map)."], true)
    GameTooltip:Show()
  end)
  close:SetScript("OnLeave", function(self)
    LightClose(self, false)
    GameTooltip_Hide()
  end)
  f.close = close
  -- (the controller's button for more, left of the X while a controller is in use)
  local hint = f:CreateFontString(nil, "OVERLAY", "GameFontDisableSmall")
  hint:SetPoint("RIGHT", close, "LEFT", -4, 0)
  hint:SetJustifyH("RIGHT")
  hint:SetWordWrap(false)
  f.hint = hint
  local text = f:CreateFontString(nil, "OVERLAY", "GameFontHighlightSmall")
  text:SetPoint("LEFT", f, "LEFT", MT.PAD, 0)
  text:SetPoint("RIGHT", hint, "LEFT", -4, 0)
  text:SetJustifyH("LEFT")
  text:SetWordWrap(false)
  text:SetShadowOffset(1, -1)
  f.text = text
  f.G = G -- (placed again from its clock, MT.Tick)
  if ns.UIFont then ns.UIFont.Register(text) end
  f:SetScript("OnMouseUp", function(_, button)
    if button == nil or button == "LeftButton" then MT.OpenMore(G) end
  end)
  f:SetScript("OnEnter", function(self)
    GameTooltip:SetOwner(self, "ANCHOR_TOP")
    GameTooltip:SetText(self.tip and self.tip.title or L["Tips"], 1, 1, 1)
    if self.tip then GameTooltip:AddLine(self.tip.text, nil, nil, nil, true) end
    ns.TipAction(GameTooltip, L["Click for more about it."], true)
    GameTooltip:Show()
  end)
  f:SetScript("OnLeave", GameTooltip_Hide)
  -- (only while shown: a few numbers a frame, its alpha set only while it fades)
  f:SetScript("OnUpdate", function(self, dt) MT.Tick(self, dt) end)
  if ns.TimeScript then ns.TimeScript(f, "OnUpdate", "map buttons") end
  f:SetScript("OnHide", function(self) self.tip, self.t = nil, nil end)
  G.tips = f
  return f
end

-- One frame of the strip's clock: shown in full SHOW_SECONDS (the mouse over it holds it there, in full), then faded
-- out and hidden.
function MT.Tick(f, dt)
  if not f.t then return end
  -- (placed again now and then: Confirm Route shown or hidden, the map sized; no room left: hidden)
  f.since = (f.since or 0) + (dt or 0)
  if f.G and f.since >= MT.REPLACE_EVERY then
    f.since = 0
    if not MT.Place(f.G, f) then
      f:Hide()
      return
    end
  end
  if f:IsMouseOver() then
    if f.t > MT.SHOW_SECONDS then
      f.t = MT.SHOW_SECONDS
      f:SetAlpha(1)
    end
    return
  end
  f.t = f.t + (dt or 0)
  if f.t >= MT.SHOW_SECONDS + MT.FADE_SECONDS then
    f:Hide()
  elseif f.t > MT.SHOW_SECONDS then
    f:SetAlpha(1 - (f.t - MT.SHOW_SECONDS) / MT.FADE_SECONDS)
  end
end

-- Where the strip goes on map G: just right of the map menu button and over the bottom row's top (it is the button's),
-- over the height profile strip when that shows there; as wide as its text, short of the bottom-right column of round
-- buttons. Its width, or nil without room.
local function Num(v) return type(v) == "number" and v or nil end
-- A shown frame or text's { left, bottom, right, top } on the button layer `top`, from its bottom left; nil when it's
-- hidden or not laid out.
function MT.RectOn(top, r)
  if not (r and r.IsShown and r:IsShown() and r.GetRect) then return nil end
  local l, b, w, h = r:GetRect()
  local tl, tb = Num(top:GetLeft()), Num(top:GetBottom())
  if not (Num(l) and Num(b) and Num(w) and Num(h) and tl and tb) then return nil end
  local ts = Num(top:GetEffectiveScale()) or 1
  local rs = r.GetEffectiveScale and Num(r:GetEffectiveScale()) or ts
  local function X(v) return (v * rs - tl * ts) / ts end
  local function Y(v) return (v * rs - tb * ts) / ts end
  return { X(l), Y(b), X(l + w), Y(b + h) }
end
-- The strip's right edge kept short of what sits on its right at its height (`y0` to `y1` on the layer), starting
-- right of `x0`: Confirm Route / Clear Route, the coordinates line, other addons' frames over the world map's bottom
-- (Kooki3z 2026-12-11 for 1.4.11, "can we make sure the tips window doesn't go past this green line?": it ran up to
-- Confirm Route). `edge`: as far as it may go without them.
function MT.ClearOfRight(G, x0, y0, y1, edge)
  local top = G.topLayer
  local rects = {}
  for _, r in ipairs({ G.routeButton or false, G.infoText or false }) do
    rects[#rects + 1] = r and MT.RectOn(top, r) or nil
  end
  for _, o in ipairs(G.wmCoverRects or {}) do rects[#rects + 1] = o end
  for _, o in ipairs(rects) do
    if o[4] > y0 and o[2] < y1 and o[1] > x0 then edge = math.min(edge, o[1] - MT.CLEAR_GAP) end
  end
  return edge
end
function MT.Place(G, f)
  local top, mb = G.topLayer, G.mapButton
  local W = Num(top:GetWidth()) or 0
  -- (the map menu button: BOTTOMLEFT of the layer, G.MAP_BUTTON_INSET in, G.MAP_BUTTON across, in every map mode)
  local inset, size = G.MAP_BUTTON_INSET or 3, G.MAP_BUTTON or 32
  local right, mbTop = inset + size, inset + size
  local dy = MT.GAP
  local st = G.mx
  local strip = st and st.strip
  if strip and strip:IsShown() and Num(st.stripTop) then
    dy = math.max(dy, st.stripTop + MT.GAP - mbTop)
  end
  local rightEdge = W - MT.RIGHT_CLEAR
  local col = G.CornerColumnRect and G.CornerColumnRect()
  if col and Num(col[1]) then rightEdge = math.min(rightEdge, col[1] - MT.GAP) end
  local x0, y0 = right + MT.GAP, mbTop + math.floor(dy + 0.5)
  local wide = rightEdge
  rightEdge = MT.ClearOfRight(G, x0, y0, y0 + MT.H, wide)
  local hintW = (f.hint:IsShown() and (Num(f.hint:GetStringWidth()) or 0) + 4) or 0
  local chrome = MT.PAD + 4 + hintW + MT.CLOSE_SIZE + 4
  -- (the text's whole width, not as cut short by the strip's last width)
  local t = f.text
  local tw = Num(t.GetUnboundedStringWidth and t:GetUnboundedStringWidth()) or Num(t:GetStringWidth()) or 200
  -- (too long for one line there: two, the strip growing upward, its room checked at that height; past two lines the
  -- client's "..." and the whole tip on the mouse over, its tooltip)
  local two = tw > rightEdge - x0 - chrome
  if two then rightEdge = MT.ClearOfRight(G, x0, y0, y0 + MT.H2, wide) end
  local room = rightEdge - x0
  if room < MT.MIN_W then return nil end
  local w = math.floor(math.min(room, tw + chrome) + 0.5)
  if (f.two or false) ~= two then
    f.two = two
    t:SetWordWrap(two)
    if t.SetMaxLines then t:SetMaxLines(two and 2 or 0) end
  end
  f:SetHeight(two and MT.H2 or MT.H)
  f:ClearAllPoints()
  f:SetPoint("BOTTOMLEFT", mb, "TOPRIGHT", MT.GAP, math.floor(dy + 0.5))
  f:SetWidth(w)
  return w
end

-- The map menu of map G opened: the next tip, unless tips are off, the menu's first-time hint shows instead, or there's
-- no room. The tip's index, or nil.
function MT.OnMenuShow(G, hinted)
  if hinted or not MT.On() then return nil end
  local f = MT.Make(G)
  if not f then return nil end
  local mb = G.mapButton
  if not (mb and mb:IsVisible()) then return nil end
  local i = MT.Next()
  local tip = i and MT.Fill(MT.TIPS[i])
  if not tip then return nil end
  f.tip, f.index = tip, i
  f.text:SetText(tip.text)
  local pad = MT.PadLabel()
  f.hint:SetText(pad and Format(L["%s: more"], pad) or "")
  f.hint:SetShown(pad ~= nil)
  if not MT.Place(G, f) then
    f:Hide()
    return nil
  end
  -- (at the button layer's own level each time: under every button made on it, in the world map's levels too)
  local top = G.topLayer
  if top and f:GetFrameLevel() ~= top:GetFrameLevel() then f:SetFrameLevel(top:GetFrameLevel()) end
  f.t, f.since = 0, 0
  f:SetAlpha(1)
  f:Show()
  return i
end
-- The map menu shut: the tip with it.
function MT.OnMenuHide(G)
  if G and G.tips then G.tips:Hide() end
end
function MT.Shown(G)
  G = G or ns.GPS
  return (G and G.tips and G.tips:IsShown()) and true or false
end

-- The X: tips off (Options > Map's "Show tips when the map menu opens", shown so if open).
function MT.TurnOff(G)
  local s = ns.settings and ns.settings.gps
  if s then s.mapTips = false end
  if G and G.tips then G.tips:Hide() end
  if GameTooltip_Hide then GameTooltip_Hide() end
  if ns.Options and ns.Options.Refresh then ns.Options.Refresh() end
end

-- The more-information popup (ns.Window: the GPS frame and the corner logo), made once, centered on the map each time.
local popup
local function Popup()
  if popup then return popup end
  local f = ns.Window("AzerothGPSMapTip", MT.POPUP_W, 160, L["Tips"]) -- (MT.POPUP; ns.MAP_POPUPS)
  local body = f:CreateFontString(nil, "OVERLAY", "GameFontHighlight")
  body:SetPoint("TOPLEFT", f, "TOPLEFT", 18, f.top - 10)
  body:SetPoint("TOPRIGHT", f, "TOPRIGHT", -18, f.top - 10)
  body:SetJustifyH("LEFT")
  body:SetSpacing(2)
  f.body = body
  local foot = f:CreateFontString(nil, "OVERLAY", "GameFontDisableSmall")
  foot:SetPoint("BOTTOMLEFT", f, "BOTTOMLEFT", 18, 14)
  f.foot = foot
  -- (Open Settings: the tip's setting in Options, item 274; the controller's A presses it, MT.PadRun)
  local open = ns.UI.NewButton(f)
  open:SetSize(MT.OPEN_W, 22)
  open:SetPoint("BOTTOMRIGHT", f, "BOTTOMRIGHT", -14, 10)
  open:SetText(L["Open Settings"])
  if ns.Import and ns.Import.FitButton then ns.Import.FitButton(open, MT.OPEN_W) end
  open:SetScript("OnClick", function() MT.OpenSettings() end)
  open:Hide()
  f.open = open
  -- (Next Tip, the bottom row's rightmost, Open Settings left of it; 1.4.11, Kooki3z: "add button that says Next Tip
  -- here". The standard gold button, Buttons.lua; the controller's D-pad right presses it, MT.PadRun)
  local nx = ns.UI.GoldButton(f, L["Next Tip"], function() MT.NextTip() end)
  nx:SetPoint("BOTTOMRIGHT", f, "BOTTOMRIGHT", -14, 10)
  f.nextTip = nx
  popup = f
  return f
end
function MT.Popup() return popup end
-- Where tip `tip`'s Open Settings goes: its built-in Options page's id and section title (nil: the page's top), or nil
-- without one. A `setting` is read off its control where Options made it (the window made if it isn't yet: only on the
-- click, never as the popup opens).
function MT.Target(tip)
  if not tip then return nil end
  if tip.section then return tip.section[1], tip.section[2] end
  local O = ns.Options
  if tip.setting and O and O.SettingSpec then
    local c = O.SettingSpec(tip.setting)
    if c and c.page then return c.page, c.section end
  end
  return nil
end
function MT.HasTarget(tip) return tip ~= nil and (tip.setting ~= nil or tip.section ~= nil) end
-- The popup's Open Settings: the popup shut, Options opened at the tip's setting, its row lit (O.ShowSettingAt), or its
-- section (O.ShowSettingsAt). True when shown.
function MT.OpenSettings(tip)
  tip = tip or (popup and popup.index and MT.TIPS[popup.index])
  if not MT.HasTarget(tip) then return false end
  if popup then popup:Hide() end
  if GameTooltip_Hide then GameTooltip_Hide() end
  local O = ns.Options
  -- (a tip's own setting: its row too, lit a moment so it's seen; Kooki3z 2026-12-11. A section alone: its title)
  if tip.setting and O and O.ShowSettingAt and O.ShowSettingAt(tip.setting) then return true end
  local page, section = MT.Target(tip)
  if not (page and O and O.ShowSettingsAt) then return false end
  return O.ShowSettingsAt(page, section) and true or false
end
-- The popup's Next Tip: the tip after the one it shows (after the last, the first) in the same popup where it is, kept
-- as the last one shown (ns.db.mapTipLast: the strip's next is the one after it, as a tip the menu showed). The popup.
function MT.NextTip()
  local n = #MT.TIPS
  if not (popup and popup:IsShown() and n > 0) then return nil end
  local i = (math.floor(tonumber(popup.index) or 0) % n) + 1
  if ns.db then ns.db.mapTipLast = i end
  return MT.OpenMore(nil, i, true)
end
-- Opens the popup for the tip map G's strip shows (or tip `i`), over everything, centered on the map (`keep`: where it
-- is, Next Tip's). The popup.
function MT.OpenMore(G, i, keep)
  local f0 = G and G.tips
  i = i or (f0 and f0.index)
  local tip = i and MT.Fill(MT.TIPS[i])
  if not tip then return nil end
  local f = Popup()
  f:SetWindowTitle(tip.title)
  f.body:SetText(tip.more)
  f.foot:SetText(Format(L["Tip %d of %d"], i, #MT.TIPS))
  local btn = MT.HasTarget(tip)
  f.open:SetShown(btn)
  -- (the bottom row: Next Tip rightmost, Open Settings left of it, the count on the left; wider for a longer label)
  local nx = f.nextTip
  f.open:ClearAllPoints()
  f.open:SetPoint("BOTTOMRIGHT", nx, "BOTTOMLEFT", -MT.ROW_GAP, 0)
  local row = 18 + (Num(f.foot:GetStringWidth()) or 0) + 2 * MT.ROW_GAP + (Num(nx:GetWidth()) or 110) + 14
    + (btn and (Num(f.open:GetWidth()) or MT.OPEN_W) + MT.ROW_GAP or 0)
  f:SetWidth(math.floor(math.max(MT.POPUP_W, row) + 0.5))
  local h = Num(f.body:GetStringHeight()) or 60
  f:SetHeight(math.floor(-f.top + 10 + h + 44 + MT.OPEN_ROOM + 0.5))
  f.index = i
  if f0 then f0:Hide() end
  if GameTooltip_Hide then GameTooltip_Hide() end
  if not (keep and f:IsShown()) then ns.CenterOnMap(f) end
  f:Show()
  if f.Raise then f:Raise() end
  return f
end

-- The controller (Pad.Run asks first): the popup up, A presses its Open Settings (none: closes it), the D-pad's right
-- its Next Tip, B or the View Controls button closes it; else the tip showing, the View Controls button opens its popup. nil: not ours.
function MT.PadRun(has)
  if popup and popup:IsShown() then
    if has.panRight then return MT.NextTip() ~= nil end -- (the D-pad's right: Next Tip)
    if (has.select or has.yes) and popup.open:IsShown() then
      MT.OpenSettings()
      return true
    end
    if has.back or has.select or has.yes or has[MT.PAD_ACTION] then
      popup:Hide()
      return true
    end
    return nil
  end
  local G = ns.GPS
  if has[MT.PAD_ACTION] and MT.Shown(G) then
    return MT.OpenMore(G) ~= nil
  end
  return nil
end

-- The window's map, made before this file: its strip now (a clone's when its menu first opens).
if ns.GPS then MT.Make(ns.GPS) end
