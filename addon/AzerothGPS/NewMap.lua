-- API 27 (1.4.4, issue #1026): NewMap, a map of its own that another addon puts in its own window (a game where the
-- player places a guess on a map). AzerothGPS.NewMap(parent, opts) gives `m`: m.frame (a child of `parent`, the caller
-- anchors and sizes it) shows the seamless style's map alone, whatever the player's style: the terrain's tiles zoomed
-- in, the stitched art with its cities and place names further out, nothing of AzerothGPS's own map (no player arrow,
-- route, stops, pins, NPCs, finds, roads, inside maps, panels, buttons or tooltips). It zooms and pans as the GPS map
-- does in that style (Kooki3z 2026-11-29: "Should work the same way"): the wheel at the pointer by the GPS map's notch,
-- from the world view (Azeroth's whole map, locked in place) in to the terrain, the same stages where the terrain gives
-- way to the art, a drag never past the map's edge. A left click anywhere hands the caller the world point under it
-- (onClick), and nothing else: it never picks or opens anything, never makes a stop or routes.
-- Reused, never copied: the GPS map's own view helpers and stages (GPSFrame.lua's G.ArtBlend, G.WorldZoom,
-- G.ClampToWorld, G.LayoutMinimap and the rest, all read only: none of them keeps anything of a call), and the art
-- through an engine of its own (Atlas.lua's MakeAtlasClone, as the minimap square's second map has). AzerothGPS's own
-- map (ns.GPS's view, follow, style, holders, overlays, redraw rate), the route and the directions are never changed.
-- One map at a time: a second NewMap while one is out gives nil, "in_use" (the art's engine is a few thousand
-- textures; kept after Release for the next map, re-parented). Right-click does nothing. Nothing runs each frame while
-- the map sits still: it redraws on a view change, a size change or m:Redraw(); only a drag in progress has an OnUpdate.
-- The view is the GPS map's: a middle (x, y) in world yards (x north, y west, as UnitPosition) on a continent, north up,
-- and a zoom, the yards from the middle to the long side's edge (API.LookAt's).
local _, ns = ...
local L = ns.L or setmetatable({}, { __index = function(_, k) return k end }) -- (the game's language: Locales.lua)

local NM = {
  MIN_ZOOM = 60,        -- the closest zoom (yards to the long side's edge): the GPS map's own (GPSFrame's MIN_ZOOM)
  TERRAIN_MAX = 2500,   -- the GPS map's terrain zoom at the most, at the reference size (its MAX_ZOOM)
  CLICK_PX = 4,         -- a press moved less than this many screen pixels by its release: a click, else a pan
  CURSOR_STILL_PX = 6,  -- the wheel within this of the middle zooms about the middle (the GPS map's)
  FIT_PAD = 0.05,       -- a continent fitted (ShowContinent): this share of room round it on each side
  CITY_SHOWN = 0.5,     -- an underground city's level counts once its art is this far in (the art's share too)
  CITY_ZOOM = 600,      -- (... or, with no art of that city in the engine, zoomed in this close)
  REACH = 1.5,          -- overlay marks wholly this many half-sizes off the middle aren't drawn
  DASH = 6,             -- a dotted line's dash (UI units)
  GAP = 4,              -- ... and the gap after it
  MAX_DASHES = 400,     -- a dotted line's dashes at most (longer: drawn solid)
  REBASE_PROBE = 100,   -- yards a view's scale is measured over going from one continent's yards to another's
}
ns.NewMap = NM

local current -- the map out now (one at a time)
local art -- the stitched art's second engine (Atlas.lua's MakeAtlasClone), kept for the next map

local function GPS() return ns.GPS end -- (read only: its helpers and stages)
local Geo = ns.Geo

-- The art's own engine for this map, made the first time: nil when the stitched art isn't loaded this session (the
-- player's map style at login wasn't the seamless one, nor the minimap square, so its files were let go: a /reload with it).
local function Art()
  if art then return art end
  local real = ns.Atlas
  if not (real and real.Load and ns.MakeAtlasClone) then return nil end
  local ok, loaded = pcall(real.Load)
  if not (ok and loaded) then return nil end
  -- (a stand-in for the addon's table, as GPSFrame's MakeMapClone: what the art writes stays with it, all else is read
  -- through to the real one)
  local proxy = setmetatable({ isMapClone = true, mapCloneKind = "newmap", realAtlas = real }, { __index = ns })
  local made
  ok, made = pcall(ns.MakeAtlasClone, proxy)
  if not (ok and made and made.Load and made.Load()) then return nil end
  art = made
  return art
end
NM.Art = function() return art end -- (the tests)

local function Finite(v) return type(v) == "number" and v == v and v > -math.huge and v < math.huge end
local function Base(cont) return Geo.Base(cont) end

local M = {}
M.__index = M

-- the frame's size, half its long side, and the GPS map's zoom scale for it (G.ZoomScale: a bigger map shows more)
local function Sizes(m)
  local f = m.frame
  local w, h = f:GetWidth() or 0, f:GetHeight() or 0
  local zs = math.max(1, math.max(w, h) / (GPS().ZOOM_REF_SIZE or 450))
  return w, h, math.max(w, h) / 2, zs
end

-- the continent whose yards a world view is reckoned in: the view's, else 0 (an isle has no frame on Azeroth's map)
local function WorldCont(cont)
  if Geo.WorldArtBounds(Base(cont)) then return Base(cont) end
  return Geo.WorldArtBounds(0) and 0 or nil
end
local function WorldZoom(m, w, h)
  local c = WorldCont(m.cont)
  return c and GPS().WorldZoom(c, w, h) or nil
end
local function ZoomBounds(m, w, h, zs)
  local wz = WorldZoom(m, w, h)
  return NM.MIN_ZOOM, math.max(NM.TERRAIN_MAX * zs, wz or 0), wz
end
local function AtWorld(m, w, h)
  local wz = WorldZoom(m, w, h)
  return wz ~= nil and m.zoom >= wz * 0.999
end

-- The view put in another continent's yards (`c2`, its middle there `x2`, `y2`), the same on screen: its scale
-- measured over REBASE_PROBE yards east through the art (the continents' yards differ a little on Azeroth's map; an
-- isle's inset more).
local function Rebase(m, c2, x2, y2)
  local A, P = art, NM.REBASE_PROBE
  local u, v = A.ToAtlas(m.cont, m.x, m.y - P)
  local wf = u and A.Frames()[c2]
  local x3, y3
  if wf then
    if A.Projection() and not wf.isle then x3, y3 = A.E.UVToYards(c2, u, v) end
    if not x3 then x3, y3 = A.ToFrame(wf, u, v) end
  end
  local d = x3 and math.sqrt((x3 - x2) ^ 2 + (y3 - y2) ^ 2) or 0
  if d > 0 then m.zoom = m.zoom * d / P end
  m.cont, m.x, m.y = c2, x2, y2
end

-- The view kept as the GPS map keeps its own: the world view's middle Azeroth's map's (it can't be dragged), else no
-- edge past the map's (G.ClampToWorld); a middle over another continent (or the isle's inset) in that one's yards, as a
-- view dragged there on the GPS map (G.SeamRebase).
local function Settle(m)
  local w, h, half = Sizes(m)
  if w <= 0 or h <= 0 then return end
  local G = GPS()
  local least, most = ZoomBounds(m, w, h, select(4, Sizes(m)))
  m.zoom = math.max(least, math.min(most, m.zoom))
  if AtWorld(m, w, h) then
    local c = WorldCont(m.cont)
    if c ~= m.cont then -- (out of an isle's yards: the world's continent's, by its inset)
      local x, y = Geo.IntoAny(m.cont, m.x, m.y, c)
      if x then Rebase(m, c, x, y) end
    end
    local b = Geo.WorldArtBounds(m.cont)
    if b then m.x, m.y = (b[1] + b[3]) / 2, (b[2] + b[4]) / 2 end
    m.zoom = WorldZoom(m, w, h) or m.zoom
    return
  end
  -- (a view the caller asked for, LookAt or ShowContinent: centered exactly where asked, past the map's edge too, in
  -- the yards asked, so View() gives back what was set; the player's next pan or zoom keeps it on the map again)
  if m.asked then return end
  local s = half / m.zoom
  if Geo.WorldArtBounds(Base(m.cont)) then m.x, m.y = G.ClampToWorld(m.x, m.y, Base(m.cont), s, w, h) end
  local u, v = art.ToAtlas(m.cont, m.x, m.y)
  local c2, x2, y2 = nil, nil, nil
  if u then c2, x2, y2 = art.FromAtlas(u, v) end
  if c2 and c2 ~= Base(m.cont) then Rebase(m, c2, x2, y2) end
end

-- The level shown at (x, y) on `cont`: an underground city's own (Undercity: 10001) where its art is shown (the art's
-- share and the city's own fade in it, as the main map shows its level on its map), else `cont`.
local function LevelAt(m, cont, x, y)
  for id, l in pairs(ns.CityLevels or {}) do
    local b = not l.instance and l.base == cont and l.map and ns.Maps and ns.Maps[l.map] and ns.Maps[l.map].bounds
    if b and x >= b[1] and x <= b[3] and y >= b[2] and y <= b[4] and (m.artA or 0) >= NM.CITY_SHOWN then
      local shown
      for _, c in ipairs(art.E and art.E.cities or {}) do
        if c.map == l.map then shown = (c.alpha or 0) >= NM.CITY_SHOWN end
      end
      if shown == nil then shown = m.zoom <= NM.CITY_ZOOM * (m.zs or 1) end
      if shown then return id end
    end
  end
  return cont
end

-- The world point at (dx, dy) UI units from the middle: x, y, continent. On Azeroth's map, the continent under it
-- (Zephras Isle's inset: the isle, in its own yards), as the GPS map's world view gives it; in open sea, the view's.
local function WorldAt(m, dx, dy)
  local _, _, half = Sizes(m)
  local s = half / m.zoom
  local x, y = m.x + dy / s, m.y - dx / s -- (north up: up is north, +x; right is east, -y)
  local cont = Base(m.cont)
  local u, v = art.ToAtlas(cont, x, y)
  if u then
    local c2, x2, y2 = art.FromAtlas(u, v)
    if c2 and c2 ~= cont then return x2, y2, c2 end
  end
  return x, y, cont
end

-- the pointer's offset from m.frame's middle (UI units, +x right, +y up), or nil
local function CursorOffset(m)
  local f = m.frame
  local cx, cy = f:GetCenter()
  if not cx then return nil end
  local sc = f:GetEffectiveScale() or 1
  local mx, my = GetCursorPosition()
  return mx / sc - cx, my / sc - cy
end

--------------------------------------------------------------------------------
-- Drawing: the art, the terrain's tiles over it (the GPS map's blend), the caller's overlay on m.canvas over both
--------------------------------------------------------------------------------

-- The terrain's tiles (G.LayoutMinimap's quads), as the GPS map draws them (its DrawQuads), on m.tiles
local function DrawTiles(m, quads, alpha)
  local G, parent, pool = GPS(), m.tiles, m.tilePool
  for i, q in ipairs(quads) do
    local t = pool[i]
    if not t then
      t = parent:CreateTexture(nil, "ARTWORK")
      pool[i] = t
    end
    if q.color then
      if t.fid ~= "color" then
        t:SetColorTexture(q.color[1], q.color[2], q.color[3], 1)
        t.fid = "color"
      end
    elseif t.fid ~= q[1] then
      t:SetTexture(q[1])
      t.fid = q[1]
    end
    if q.grad then
      G.SetAlphaGradient(t, q.grad)
      t.grad = true
    elseif q.tint then
      t:SetVertexColor(q.tint[1], q.tint[2], q.tint[3], q.tint[4])
      t.grad = true
    elseif t.grad then
      t:SetVertexColor(1, 1, 1, 1)
      t.grad = nil
    end
    t:ClearAllPoints()
    t:SetPoint("CENTER", parent, "CENTER", q[2], q[3])
    t:SetSize(q[4], q[5])
    t:SetTexCoord(q[7], q[8], q[9], q[10])
    t:SetDrawLayer(q.layer or "ARTWORK", q[11])
    G.SetQuadMask(t, q.mask, parent, q)
    t:Show()
  end
  for i = #quads + 1, m.tilesUsed do pool[i]:Hide() end
  m.tilesUsed = #quads
  parent:SetAlpha(alpha)
end

local function Pool(m, kind)
  m.used[kind] = m.used[kind] + 1
  local list = m.pool[kind]
  local r = list[m.used[kind]]
  if not r then
    if kind == "line" then r = m.canvas:CreateLine(nil, "OVERLAY") else r = m.canvas:CreateTexture(nil, "OVERLAY") end
    list[m.used[kind]] = r
  end
  r:Show()
  return r
end

-- a color as the GPS map's overlays take it ({ r, g, b }), or { r =, g =, b = }; white else
local function RGB(c)
  if type(c) ~= "table" then return 1, 1, 1 end
  local r, g, b = tonumber(c[1] or c.r), tonumber(c[2] or c.g), tonumber(c[3] or c.b)
  return r or 1, g or 1, b or 1
end

local function Seg(m, ax, ay, bx, by, r, g, b, width, alpha)
  local l = Pool(m, "line")
  l:SetColorTexture(r, g, b, alpha)
  l:SetThickness(width)
  l:SetStartPoint("CENTER", m.canvas, ax, ay)
  l:SetEndPoint("CENTER", m.canvas, bx, by)
end

local function MakeCtx(m)
  local ctx = {}
  -- (x, y) yards on ctx.cont (or `cont`: through the world map, Geo.IntoAny) -> UI units from m.frame's middle (+x
  -- right, +y up), as the GPS map's ctx.ToScreen; nil where it can't be placed
  function ctx.ToScreen(x, y, cont)
    if not (Finite(x) and Finite(y)) then return nil end
    if cont ~= nil and Base(cont) ~= Base(ctx.cont) then
      x, y = Geo.IntoAny(Base(cont), x, y, Base(ctx.cont))
      if not x then return nil end
    end
    local dx, dy = Geo.ScreenOffset(ctx.x, ctx.y, x, y)
    return dx * ctx.scale, dy * ctx.scale
  end
  local function Off(ax, ay, bx, by)
    local rx, ry = ctx.rx, ctx.ry
    return (ax > rx and bx > rx) or (ax < -rx and bx < -rx) or (ay > ry and by > ry) or (ay < -ry and by < -ry)
  end
  -- (the GPS map's: color { r, g, b }, width UI units (3), alpha (1), dotted)
  function ctx.Line(x1, y1, x2, y2, color, width, alpha, dotted)
    local ax, ay = ctx.ToScreen(x1, y1)
    local bx, by = ctx.ToScreen(x2, y2)
    if not (ax and bx) or Off(ax, ay, bx, by) then return end
    local r, g, b = RGB(color)
    width, alpha = tonumber(width) or 3, tonumber(alpha) or 1
    local len = math.sqrt((bx - ax) ^ 2 + (by - ay) ^ 2)
    local step = NM.DASH + NM.GAP
    local n = (dotted and len > 0) and math.floor(len / step) or 0
    if n < 1 or n > NM.MAX_DASHES then return Seg(m, ax, ay, bx, by, r, g, b, width, alpha) end
    local ux, uy = (bx - ax) / len, (by - ay) / len
    for i = 0, n do
      local s0 = i * step
      local s1 = math.min(len, s0 + NM.DASH)
      if s1 > s0 then Seg(m, ax + ux * s0, ay + uy * s0, ax + ux * s1, ay + uy * s1, r, g, b, width, alpha) end
    end
  end
  function ctx.Dot(x, y, color, size, alpha) -- (a square dot `size` UI units across)
    local sx, sy = ctx.ToScreen(x, y)
    if not sx or Off(sx, sy, sx, sy) then return end
    local r, g, b = RGB(color)
    size = tonumber(size) or 6
    local t = Pool(m, "tex")
    t:SetColorTexture(r, g, b, tonumber(alpha) or 1)
    t:SetSize(size, size)
    t:ClearAllPoints()
    t:SetPoint("CENTER", m.canvas, "CENTER", sx, sy)
  end
  function ctx.Icon(x, y, texture, size, alpha) -- (a file id, a path or "atlas:<name>", `size` UI units across)
    local sx, sy = ctx.ToScreen(x, y)
    if not sx or Off(sx, sy, sx, sy) then return end
    size = tonumber(size) or 16
    local t = Pool(m, "tex")
    t:SetVertexColor(1, 1, 1, 1)
    if ns.SetIcon then ns.SetIcon(t, texture, "Interface\\Icons\\INV_Misc_QuestionMark") else t:SetTexture(texture) end
    t:SetSize(size, size)
    t:SetAlpha(tonumber(alpha) or 1)
    t:ClearAllPoints()
    t:SetPoint("CENTER", m.canvas, "CENTER", sx, sy)
  end
  return ctx
end

-- An overlay's error: kept on the map (m:LastError()) and, the first from each overlay function, in the debug log's
-- export (Options > Help > Debugging, Export Debug Log: "since login", whether the log is on or not) and its errors.
local function OverlayError(m, err)
  m.lastError = tostring(err)
  local fn = m.overlay
  if m.errorSaid[fn] then return end
  m.errorSaid[fn] = true
  local D = ns.Debug
  if D and D.Keep then pcall(D.Keep, "NewMap overlay error", { err = m.lastError }) end
  if ns.db then
    ns.db.errors = ns.db.errors or {}
    local list = ns.db.errors
    list[#list + 1] = { what = "NewMap overlay", err = m.lastError, time = time and time() or 0 }
    while #list > 20 do table.remove(list, 1) end
  end
end

local function RunOverlay(m, w, h, half)
  m.used.line, m.used.tex = 0, 0
  if m.overlay then
    local ctx = m.ctx
    ctx.cont, ctx.x, ctx.y, ctx.zoom = Base(m.cont), m.x, m.y, m.zoom
    ctx.level = LevelAt(m, Base(m.cont), m.x, m.y)
    ctx.scale, ctx.half = half / m.zoom, half
    ctx.rx, ctx.ry = w / 2 * NM.REACH, h / 2 * NM.REACH
    local ok, err = pcall(m.overlay, ctx)
    if not ok then OverlayError(m, err) end
  end
  for kind, list in pairs(m.pool) do
    for i = m.used[kind] + 1, #list do list[i]:Hide() end
  end
end

-- The map drawn at its view now, as the GPS map draws the seamless style north up (its G.Update): the art's share
-- and the tiles' by the zoom at the reference size (G.ArtBlend), the edge blend where the terrain has no tiles
-- (G.EdgeInView, G.LayoutMinimap's masks and feathers), the art alone past the tiles. Nothing when it has no size yet
-- (OnSizeChanged draws it once it has).
function M:Redraw()
  if self.released then return end
  local f, A, G = self.frame, art, GPS()
  local w, h, half, zs = Sizes(self)
  if w <= 0 or h <= 0 then return end
  self.zs = zs
  Settle(self)
  local cont, cx, cy, zoom = Base(self.cont), self.x, self.y, self.zoom
  local s = half / zoom
  local level = (f:GetFrameLevel() or 0) + 1
  if self.hostLevel ~= level then -- (the art at the frame's level, the tiles over it, the caller's layer over both)
    self.tiles:SetFrameLevel(level + A.ART_RANGE + 3)
    self.canvas:SetFrameLevel(level + A.ART_RANGE + 5)
    self.canvasLevel = level + A.ART_RANGE + 5
    if self.reticle then self.reticle:SetFrameLevel(level + A.ART_RANGE + 5 + NM.RETICLE_OVER) end
    if self.hints then self.hints:SetFrameLevel(level + A.ART_RANGE + 5 + NM.HINTS_OVER) end
    self.hostLevel = level
  end
  local artA, tileA = G.ArtBlend(zoom / zs)
  local near = G.CoastNear(artA)
  local tilesOut = G.SEAM_TILES_OUT[2] * zs
  local edge = tileA > 0 and zoom <= tilesOut and G.EdgeInView(cont, cx, cy, zoom, near) or false
  local artShown = (edge or artA > 0) and A.ShowOnMap(f, f, level, cont, cx, cy, s, edge and 1 or artA) or false
  if A.artHost and A.artBox == f and A.artHost:GetFrameLevel() ~= level then A.artHost:SetFrameLevel(level) end
  if not artShown then
    A.HideOnMap(f)
    tileA = 1
  end
  self.artA = artShown and artA or 0
  -- (the tiles laid again only when the view or the blend changed: an overlay's redraws alone, a result's line
  -- growing, keep them)
  local useEdge = artShown and edge or false
  local key = table.concat({ cont, cx, cy, zoom, w, h, tostring(useEdge), useEdge and near or "", tostring(artShown and
    tileA <= 0) }, "|")
  if key ~= self.tileKey then
    self.tileKey = key
    local quads
    if artShown and tileA <= 0 then
      quads = G.NO_QUADS or {}
    else
      quads = G.LayoutMinimap(cx, cy, cont, 0, zoom, half, useEdge, useEdge and near or nil)
    end
    DrawTiles(self, quads, tileA)
  end
  self.tiles:SetAlpha(tileA)
  RunOverlay(self, w, h, half)
end

--------------------------------------------------------------------------------
-- The view
--------------------------------------------------------------------------------

-- x, y, level, zoom: the view's middle in world yards on its continent (an underground city's level where its map
-- shows) and the yards from the middle to the long side's edge (LookAt's)
function M:View()
  if self.released then return nil end
  local cont = Base(self.cont)
  return self.x, self.y, LevelAt(self, cont, self.x, self.y), self.zoom
end

-- whether it's the world view: zoomed all the way out (ShowWorld's), Azeroth's whole map, locked in place
function M:IsWorld()
  if self.released then return false end
  local w, h = Sizes(self)
  return w > 0 and h > 0 and AtWorld(self, w, h) or false
end

-- centered on (x, y) of `cont` (a level: Undercity's 10001 is in its continent's yards), `zoom` yards from the middle
-- to the long side's edge (kept within the zoom's bounds). True when it's a place on the map.
function M:LookAt(cont, x, y, zoom)
  if self.released or not (Finite(cont) and Finite(x) and Finite(y)) then return false end
  if not art.ToAtlas(cont, x, y) then return false end
  self.cont, self.x, self.y = Base(cont), x, y
  self.zoom = Finite(zoom) and zoom > 0 and zoom or 1000
  self.asked = true
  self:Redraw()
  return true
end

-- the whole continent fitted (a level: its continent; Zephras Isle, 2991: the isle). True when there's such a one.
function M:ShowContinent(cont)
  if self.released or not Finite(cont) then return false end
  cont = Base(cont)
  local wf = art.Frames()[cont]
  if not wf then return false end
  local w, h, half = Sizes(self)
  local dx, dy = wf[3] - wf[1], wf[4] - wf[2] -- (yards north-south, east-west)
  local k = 1 + 2 * NM.FIT_PAD
  local s = (w > 0 and h > 0) and math.min(w / (dy * k), h / (dx * k)) or nil
  self.cont, self.x, self.y = cont, (wf[1] + wf[3]) / 2, (wf[2] + wf[4]) / 2
  self.asked = true
  self.zoom = s and half / s or math.max(dx, dy) / 2 * k
  self:Redraw()
  return true
end

-- the world view: zoomed all the way out, Azeroth's whole map in view (the GPS map's world view)
function M:ShowWorld()
  if self.released then return false end
  self.zoom = math.huge
  self.asked = nil
  self:Redraw()
  return true
end

-- the player's drag and wheel stopped, or (false) back; clicks still reach onClick, the caller's view calls work
function M:SetLocked(on) self.locked = on and true or false end

-- fn(ctx) on every redraw (in a pcall), as API.SetOverlay's: ctx.Line, ctx.Dot, ctx.Icon, ctx.ToScreen, ctx.zoom,
-- ctx.cont, ctx.level; drawn on m.canvas, over the map. nil removes it.
function M:SetOverlay(fn)
  if self.released then return end
  self.overlay = type(fn) == "function" and fn or nil
  self:Redraw()
end

-- the last error an overlay function raised (text), or nil
function M:LastError() return self.lastError end

-- The map let go: its frame hidden and off its parent, its scripts gone, the overlay dropped; another NewMap may come.
function M:Release()
  if self.released then return end
  local f = self.frame
  for _, k in ipairs({ "OnMouseDown", "OnMouseUp", "OnMouseWheel", "OnUpdate", "OnSizeChanged", "OnHide", "OnShow" }) do
    f:SetScript(k, nil)
  end
  self.overlay, self.press = nil, nil
  self.padOn, self.onClose, self.onSubmit = false, nil, nil
  if self.reticle then self.reticle:Hide() end
  if self.hints then self.hints:Hide() end
  for _, list in pairs(self.pool) do
    for _, r in ipairs(list) do r:Hide() end
  end
  for _, t in ipairs(self.tilePool) do t:Hide() end
  self.tilesUsed, self.tileKey = 0, nil
  if art then art.HideOnMap(f) end
  f:Hide()
  f:ClearAllPoints()
  f:SetParent(nil)
  self.released = true
  if current == self then current = nil end
  NM.PadApply() -- (the controller the GPS map's again)
end

--------------------------------------------------------------------------------
-- The mouse
--------------------------------------------------------------------------------

-- A notch of the wheel (delta > 0: in), at the pointer as the GPS map's (G.WheelAt): by its notch (G.ZOOM_STEP), the
-- spot under the pointer kept under it (within CURSOR_STILL_PX of the middle: about the middle), out to the world view.
function M:Wheel(delta)
  if self.released or self.locked or not delta or delta == 0 then return end
  local w, h, half = Sizes(self)
  if w <= 0 or h <= 0 then return end
  local step = GPS().ZOOM_STEP or 1.16
  local least, most = ZoomBounds(self, w, h, select(4, Sizes(self)))
  local z0 = math.max(least, math.min(most, self.zoom))
  local z = math.max(least, math.min(most, z0 * (delta > 0 and 1 / step or step)))
  if math.abs(z - z0) <= z0 * 1e-9 then return end
  local dx, dy = CursorOffset(self)
  if dx and dx * dx + dy * dy > NM.CURSOR_STILL_PX ^ 2 then
    local s0 = half / z0
    local wx, wy = self.x + dy / s0, self.y - dx / s0
    local k = z / z0
    self.x, self.y = wx + (self.x - wx) * k, wy + (self.y - wy) * k
  end
  self.zoom = z
  self.asked = nil
  self:Redraw()
end

-- A left click at (dx, dy) from the middle: onClick(x, y, level), anywhere, the world view's too.
local function Click(m, dx, dy)
  if not (dx and m.onClick) then return end
  local x, y, cont = WorldAt(m, dx, dy)
  pcall(m.onClick, x, y, LevelAt(m, cont, x, y))
end

local function DragTick(m)
  local p = m.press
  if not p then return end
  local mx, my = GetCursorPosition()
  local ddx, ddy = mx - p.mx, my - p.my
  if not p.moved and ddx * ddx + ddy * ddy >= NM.CLICK_PX * NM.CLICK_PX then p.moved = true end
  if not p.moved or m.locked then return end
  local w, h, half = Sizes(m)
  if w <= 0 or h <= 0 or AtWorld(m, w, h) then return end -- (the world view: locked in place, as the GPS map's)
  local sc = m.frame:GetEffectiveScale() or 1
  local s = half / m.zoom
  -- (from where the press was, in its continent's yards: the map follows the pointer)
  local x, y = p.x - ddy / sc / s, p.y + ddx / sc / s
  if p.cont ~= m.cont then
    local x2, y2 = Geo.IntoAny(p.cont, x, y, m.cont)
    if not x2 then return end
    x, y = x2, y2
  end
  if x ~= m.x or y ~= m.y then
    m.x, m.y = x, y
    m.asked = nil
    m:Redraw()
  end
end

local function Hook(m)
  local f = m.frame
  f:SetScript("OnMouseDown", function(_, button)
    NM.MouseUsed()
    if button ~= "LeftButton" then return end -- (right-click: nothing)
    local mx, my = GetCursorPosition()
    local dx, dy = CursorOffset(m)
    m.press = { mx = mx, my = my, x = m.x, y = m.y, cont = m.cont, dx = dx, dy = dy }
    f:SetScript("OnUpdate", function() DragTick(m) end) -- (only while the button is down)
  end)
  f:SetScript("OnMouseUp", function(_, button)
    if button ~= "LeftButton" or not m.press then return end
    DragTick(m)
    local p = m.press
    m.press = nil
    f:SetScript("OnUpdate", nil)
    if not p.moved then Click(m, p.dx, p.dy) end
  end)
  f:SetScript("OnMouseWheel", function(_, delta)
    NM.MouseUsed()
    m:Wheel(delta)
  end)
  f:SetScript("OnSizeChanged", function() m:Redraw() end)
  f:SetScript("OnHide", function()
    m.press = nil
    f:SetScript("OnUpdate", nil)
    if m.padOn then NM.PadApply() end -- (the controller back to the GPS map while it's hidden)
  end)
  f:SetScript("OnShow", function() if m.padOn then NM.PadApply() end end)
end

--------------------------------------------------------------------------------
-- The controller (Kooki3z 2026-11-29: "When playing ... from street view, the controller controls should be active on
-- that map now until that window is closed. Support LB + B or something to end the game and close the window.")
--------------------------------------------------------------------------------
-- m:SetPad(true, { onClose = fn }): while it's on, the map shows and a controller is in use (Options > Controller's
-- support on), out of combat, the pad drives this map instead of the GPS map, with the GPS map's own controls
-- (Pad.lua's, as the player has them bound in Options > Controller: Pan up / down / left / right, Zoom in / out, and Set
-- a Stop's button for a guess): held, they pan at Pad.PAN_UI and zoom about the middle at Pad.ZOOM_TIMES a second, as on
-- the GPS map; Set a Stop's button (A) is a guess at the crosshair (onClick, the map's middle: a mouse click's rules);
-- LB + B (NM.PAD_CLOSE: free among the pad's defaults since Pause/Unpause moved to Start) calls onClose. A crosshair in the
-- middle, the GPS map's own (Pad.ShowMarks: white, over everything on the map), while the controller is in use.
-- Done as Choices.lua takes the pad: override bindings of our own frame (NM.PAD_OWNER), set only out of combat, cleared
-- before combat's lockdown (Pad.Clear) and taken back after (Pad.Apply), the GPS map's own off meanwhile (Pad.Wanted) and
-- back exactly as they were after (Pad.Apply again). A companion's choice menu with the focus (Choices.lua), the
-- first-run setup and Options win: the pad is theirs while they want it.
NM.PAD_OWNER = "AzerothGPSNewMapPadOwner"
NM.PAD_CLOSE = "PADLSHOULDER+PAD2" -- (LB + B)
NM.PAD_ACTIONS = { "panUp", "panDown", "panLeft", "panRight", "zoomIn", "zoomOut", "select" }
-- Submit Guess (opts.onSubmit; Kooki3z 2026-11-29: "also need a submit guess button binding for controller"): on the
-- button of the GPS map's Remove a Stop (X by default, as the player has it in Options > Controller), else its Map Menu
-- (Y) when that one's taken here. Not Confirm Route's own (Select, LB alone): LB is LB + B's half, so a close would
-- submit first.
NM.PAD_SUBMIT_FROM = { "remove", "menu" }
NM.RETICLE_OVER = 60 -- (the crosshair this many levels over m.canvas: over the caller's own layers on it)
NM.HINTS_OVER = 62 -- (the controls' box over it too)
NM.padBound = false
NM.padHeld = {}

local padOwner, padDriver
local padButtons = {}
local function PadOwner()
  if not padOwner then
    padOwner = CreateFrame("Frame", NM.PAD_OWNER, UIParent)
    padOwner:Hide() -- (never shown: only the bindings' owner)
  end
  return padOwner
end
local function Locked() return InCombatLockdown and InCombatLockdown() and true or false end
local function InCombat() return (ns.inCombat or Locked()) and true or false end

-- [key] = { { id, mod }, ... }: the GPS map's controls this map takes (Pad.Key: as the player has them), and LB + B's
-- close; a pair before a plain press of its key (as Pad.PressKey reads them)
function NM.PadKeys()
  local P, out = ns.Pad, {}
  local function Add(id, bind)
    local mod, key = P.Split(bind)
    if not key then return end
    out[key] = out[key] or {}
    table.insert(out[key], mod and 1 or #out[key] + 1, { id = id, mod = mod })
    if mod then out[mod] = out[mod] or {} end -- (the pair's modifier bound too, to nothing: the game's own action off it)
  end
  local used = { [NM.PAD_CLOSE] = true }
  for _, id in ipairs(NM.PAD_ACTIONS) do
    local bind = P.Key(id)
    if bind and bind ~= NM.PAD_CLOSE then -- (LB + B is the close's, whatever else was on it)
      Add(id, bind)
      used[bind] = true
    end
  end
  Add("close", NM.PAD_CLOSE)
  local bind = NM.SubmitKey(used)
  if bind then Add("submit", bind) end
  return out
end
-- Submit Guess's button: the first of NM.PAD_SUBMIT_FROM's free here, while the map out has an onSubmit; else nil
function NM.SubmitKey(used)
  local m, P = current, ns.Pad
  if not (m and m.onSubmit) then return nil end
  if not used then
    used = { [NM.PAD_CLOSE] = true }
    for _, id in ipairs(NM.PAD_ACTIONS) do
      local b = P.Key(id)
      if b then used[b] = true end
    end
  end
  for _, id in ipairs(NM.PAD_SUBMIT_FROM) do
    local b = P.Key(id)
    if b and not used[b] then return b end
  end
  return nil
end

-- the map the pad drives: the one out, its controller mode on, shown, a controller in use, out of combat, not wanted by
-- a choice menu with the focus, the first-run setup or Options
function NM.PadWanted()
  local m = current
  if not (m and m.padOn and not m.released and m.frame:IsVisible()) then return false end
  local P = ns.Pad
  if not (P and P.Active and P.Active()) then return false end
  if InCombat() then return false end
  if ns.Setup and ns.Setup.Shown and ns.Setup.Shown() then return false end
  if P.Opt and P.Opt.Open and P.Opt.Open() then return false end
  local C = ns.Choices
  if C and (C.padBound or (C.PadWanted and C.PadWanted())) then return false end
  return true
end

local function PadHeld(id)
  if NM.padHeld[id] then return true end
  -- (a trigger the game's Gamepad settings make a Shift, Ctrl or Alt: no binding of ours hears it, read from the pad,
  -- as Pad.HeldNow does)
  local P = ns.Pad
  local mod, key = P.Split(P.Key(id))
  if key and not mod and P.GameMods()[key] then return P.KeysDown()[key] and true or false end
  return false
end

-- A frame of the held controls: the pan by the screen (Pad.PAN_UI UI units a second), the zoom about the middle
-- (Pad.ZOOM_TIMES a second), as the GPS map's Pad.Tick; the crosshair shown while the controller's in use.
function NM.PadTick(dt)
  local m = current
  if not (NM.padBound and m and not m.released) or not dt or dt <= 0 then return end
  local P = ns.Pad
  NM.ShowMarks(m)
  if m.locked then return end
  local dx = (PadHeld("panRight") and 1 or 0) - (PadHeld("panLeft") and 1 or 0)
  local dy = (PadHeld("panUp") and 1 or 0) - (PadHeld("panDown") and 1 or 0)
  local zIn, zOut = PadHeld("zoomIn"), PadHeld("zoomOut")
  local moved = false
  local w, h, half = Sizes(m)
  if w <= 0 or h <= 0 then return end
  if (dx ~= 0 or dy ~= 0) and not AtWorld(m, w, h) then -- (the world view: locked in place, as the GPS map's)
    local s = half / m.zoom
    local ux, uy = dx * P.PAN_UI * dt, dy * P.PAN_UI * dt
    m.x, m.y = m.x + uy / s, m.y - ux / s -- (north up: up is north, +x; right is east, -y)
    moved = true
  end
  if zIn ~= zOut then
    local least, most = ZoomBounds(m, w, h, select(4, Sizes(m)))
    local z = math.max(least, math.min(most, m.zoom * P.ZOOM_TIMES ^ (zOut and dt or -dt)))
    if z ~= m.zoom then
      m.zoom = z
      moved = true
    end
  end
  if moved then
    m.asked = nil
    m:Redraw()
  end
end

-- a key of ours pressed (down) or let go
function NM.PadPress(key, down)
  local m = current
  local entries = NM.PadKeys()[key]
  if not (m and entries and NM.padBound) then return false end
  local P = ns.Pad
  if down then
    if P.SawInput then pcall(P.SawInput, true) end
    NM.ShowMarks(m)
    local downs = P.KeysDown()
    local chord, plain = {}, {}
    for _, e in ipairs(entries) do
      if e.mod then
        if e.mod ~= key and downs[e.mod] then chord[#chord + 1] = e end
      else
        plain[#plain + 1] = e
      end
    end
    local group = #chord > 0 and chord or plain
    NM.padPressed[key] = group
    for _, e in ipairs(group) do
      if e.id == "close" then
        if m.onClose then pcall(m.onClose) end
      elseif e.id == "submit" then
        if m.onSubmit then pcall(m.onSubmit) end
      elseif e.id == "select" then
        Click(m, 0, 0) -- (a guess at the crosshair: the map's middle)
      else
        NM.padHeld[e.id] = true
      end
    end
  else
    for _, e in ipairs(NM.padPressed[key] or entries) do NM.padHeld[e.id] = nil end
    NM.padPressed[key] = nil
  end
  return true
end
NM.padPressed = {}

local function PadButton(key)
  local b = padButtons[key]
  if b then return b end
  b = CreateFrame("Button", "AzerothGPSNewMapPad_" .. key, PadOwner())
  b:RegisterForClicks("AnyDown", "AnyUp")
  b:SetScript("OnClick", function(_, _, down) pcall(NM.PadPress, key, down ~= false) end)
  padButtons[key] = b
  return b
end

-- The crosshair: the GPS map's own (Pad.ShowMarks), on a frame of ours over m.canvas
local function Reticle(m)
  if m.reticle then return m.reticle end
  local r = CreateFrame("Frame", nil, m.frame)
  r:SetSize(20, 20)
  r:SetPoint("CENTER", m.frame, "CENTER", 0, 0)
  r:SetFrameLevel((m.canvasLevel or m.canvas:GetFrameLevel() or 1) + NM.RETICLE_OVER)
  r:EnableMouse(false)
  local hl = r:CreateTexture(nil, "OVERLAY")
  hl:SetColorTexture(1, 1, 1, 0.85)
  hl:SetSize(18, 2)
  hl:SetPoint("CENTER")
  local vl = r:CreateTexture(nil, "OVERLAY")
  vl:SetColorTexture(1, 1, 1, 0.85)
  vl:SetSize(2, 18)
  vl:SetPoint("CENTER")
  r:Hide()
  m.reticle = r
  return r
end

-- The bindings on or off as wanted (any time: in combat it does nothing; they were cleared as the fight began). The
-- GPS map's own off while they're on and back after (Pad.Apply). True while bound.
function NM.PadApply()
  if Locked() or not CreateFrame then return false end
  local want = NM.PadWanted() and true or false
  local m = current
  -- (bound already, its buttons changed (SetPad's opts, a control rebound): bound again, the GPS map left as it is)
  if want and NM.padBound then
    local sig = {}
    for key in pairs(NM.PadKeys()) do sig[#sig + 1] = key end
    table.sort(sig)
    sig = table.concat(sig, ",")
    if sig ~= NM.boundSig then
      local o = PadOwner()
      pcall(ClearOverrideBindings, o)
      for key in pairs(NM.PadKeys()) do
        PadButton(key)
        pcall(SetOverrideBindingClick, o, true, key, "AzerothGPSNewMapPad_" .. key, "LeftButton")
      end
      NM.boundSig, NM.padHeld, NM.padPressed = sig, {}, {}
    end
  end
  if want ~= NM.padBound then
    local o = PadOwner()
    if want then
      local sig = {}
      for key in pairs(NM.PadKeys()) do
        PadButton(key)
        pcall(SetOverrideBindingClick, o, true, key, "AzerothGPSNewMapPad_" .. key, "LeftButton")
        sig[#sig + 1] = key
      end
      table.sort(sig)
      NM.boundSig = table.concat(sig, ",")
      if not padDriver then
        padDriver = CreateFrame("Frame")
        padDriver:SetScript("OnUpdate", function(_, dt) pcall(NM.PadTick, dt) end)
      end
    else
      pcall(ClearOverrideBindings, o)
    end
    NM.padBound, NM.padHeld, NM.padPressed = want, {}, {}
    if padDriver then padDriver:SetShown(want) end
    -- (the GPS map's own bindings off meanwhile, back after: Pad.Wanted)
    local P = ns.Pad
    if P and P.Apply and not NM.inPadApply then
      NM.inPadApply = true
      pcall(P.Apply)
      NM.inPadApply = nil
    end
  end
  if m and not m.released then NM.ShowMarks(m) end
  return want
end
-- before combat's lockdown and at logout (Pad.Clear)
function NM.PadClear()
  if padOwner and not Locked() then pcall(ClearOverrideBindings, padOwner) end
  NM.padBound, NM.padHeld, NM.padPressed = false, {}, {}
  if padDriver then padDriver:Hide() end
  if current and current.reticle then current.reticle:Hide() end
  if current and current.hints then current.hints:Hide() end
end

-- The game's controls on the map (Kooki3z 2026-11-29: "the map controls don't show on the map, show those for the game
-- if using controller"): the GPS map's own box of them (Pad.UpdateBox: the player's buttons as their icons and a short
-- name, on a light dark tint, Pad.BOX_PAD / BOX_LINE / BOX_TINT), on this map's lower left over the art, m.canvas and
-- the crosshair; or, with Options > Controller's box off (Pad.BoxOn), one line at the bottom as the GPS map's legend.
-- While the pad drives this map and the controller is in use (Pad.used: the mouse used drops them, NM.MouseUsed).
function NM.HintLines()
  local P = ns.Pad
  local K = P.ActionIcon
  local out = {}
  if P.Key("select") then out[#out + 1] = K("select") .. ": " .. L["Guess"] end
  local submit = NM.SubmitKey()
  if submit then out[#out + 1] = P.IconLabel(submit) .. ": " .. L["Submit Guess"] end
  if P.Key("zoomOut") or P.Key("zoomIn") then out[#out + 1] = K("zoomOut") .. "/" .. K("zoomIn") .. ": " .. L["Zoom"] end
  out[#out + 1] = P.PanLabel(true) .. ": " .. L["Pan"]
  out[#out + 1] = P.IconLabel(NM.PAD_CLOSE) .. ": " .. L["Close"]
  return out
end
local function Hints(m)
  if m.hints then return m.hints end
  local P = ns.Pad
  local b = CreateFrame("Frame", nil, m.frame)
  b:SetFrameLevel((m.canvasLevel or m.canvas:GetFrameLevel() or 1) + NM.HINTS_OVER)
  b:EnableMouse(false)
  b.bg = b:CreateTexture(nil, "BACKGROUND")
  b.bg:SetAllPoints()
  b.bg:SetColorTexture(0, 0, 0, P.BOX_TINT or 0.35)
  b.lines = {}
  b:Hide()
  m.hints = b
  return b
end
function NM.UpdateHints(m, on)
  if not on and not m.hints then return false end
  local P, b = ns.Pad, Hints(m)
  if not on then
    b:Hide()
    return false
  end
  local lines = NM.HintLines()
  local boxed = not (P.BoxOn and not P.BoxOn())
  if not boxed then lines = { table.concat(lines, "   ") } end -- (the box off: the legend's one line)
  local pad, step = P.BOX_PAD or 6, P.BOX_LINE or 14
  local w = 0
  for i, text in ipairs(lines) do
    local fs = b.lines[i]
    if not fs then
      fs = b:CreateFontString(nil, "ARTWORK", "GameFontHighlightSmall")
      fs:SetJustifyH("LEFT")
      fs:SetWordWrap(false)
      b.lines[i] = fs
    end
    fs:ClearAllPoints()
    fs:SetPoint("TOPLEFT", b, "TOPLEFT", pad, -pad - (i - 1) * step)
    fs:SetText(text)
    fs:Show()
    w = math.max(w, (fs.GetUnboundedStringWidth and fs:GetUnboundedStringWidth()) or fs:GetStringWidth() or 0)
  end
  for i = #lines + 1, #b.lines do b.lines[i]:Hide() end
  b.shownLines = lines
  b:ClearAllPoints()
  if boxed then
    b:SetPoint("BOTTOMLEFT", m.frame, "BOTTOMLEFT", 4, 4)
  else
    b:SetPoint("BOTTOM", m.frame, "BOTTOM", 0, 4)
  end
  b:SetSize(w + 2 * pad, #lines * step + 2 * pad)
  b:Show()
  return true
end
-- The crosshair and the controls shown while the pad drives this map and the controller's in use; else hidden.
function NM.ShowMarks(m)
  if not m or m.released then return end
  local on = NM.padBound and current == m and m.padOn and ns.Pad and ns.Pad.used and true or false
  if on or m.reticle then Reticle(m):SetShown(on) end
  if on ~= m.marksOn then
    m.marksOn = on
    NM.UpdateHints(m, on)
  end
end
-- The mouse used on the map: the controller's marks dropped, as on the GPS map (Pad.SawInput(false): its own drop too)
function NM.MouseUsed()
  local P = ns.Pad
  if not (P and P.used and NM.padBound) then return end
  if P.SawInput then pcall(P.SawInput, false) end
  NM.ShowMarks(current)
end

-- The controller on this map (above) or off. opts.onClose: fn() on LB + B (the game ended, its window closed);
-- opts.onSubmit: fn() on Submit Guess's button (NM.SubmitKey: X by default). True when taken (on: driven now or as soon
-- as a controller's in use and the map shows); false for a bad opts.
function M:SetPad(on, opts)
  if self.released then return false end
  if opts ~= nil and type(opts) ~= "table" then return false end
  local onClose = opts and opts.onClose
  if onClose ~= nil and type(onClose) ~= "function" then return false end
  local onSubmit = opts and opts.onSubmit
  if onSubmit ~= nil and type(onSubmit) ~= "function" then return false end
  self.padOn = on and true or false
  self.onClose = self.padOn and onClose or nil
  self.onSubmit = self.padOn and onSubmit or nil
  self.marksOn = nil -- (the controls laid out again: the bindings may have changed)
  NM.PadApply()
  return true
end
-- A hint on a frame of the caller's (Kooki3z 2026-11-29: the game's own Submit Guess button "should have the button
-- here"): the player's button for one of this map's pad actions ("guess", "submit" or "close") drawn on it as the GPS
-- map's own hints sit on its buttons (Pad.HintTick: the icon over the button's middle fading in and out every
-- Pad.HINT_PERIOD, or at a wide button's right edge, steady), only while the pad drives this map and the controller's in
-- use, the frame shown. PadHint(frame, nil) takes it off. True when set; false for a bad frame or action.
NM.HINT_ACTIONS = { guess = true, submit = true, close = true }
function M:PadHint(frame, action)
  if self.released or type(frame) ~= "table" or type(frame.GetObjectType) ~= "function" then return false end
  if action ~= nil and not NM.HINT_ACTIONS[action] then return false end
  self.padHints = self.padHints or setmetatable({}, { __mode = "k" })
  self.padHints[frame] = action
  return true
end
-- { frame, id, nil, binding } for Pad.HintTargets: the caller's hinted frames with their actions' buttons now
function NM.HintTargets()
  local m, out = current, {}
  if not (m and not m.released and m.padOn and NM.padBound and m.padHints) then return out end
  local P = ns.Pad
  local binds = { guess = P.Key("select"), submit = NM.SubmitKey(), close = NM.PAD_CLOSE }
  for frame, action in pairs(m.padHints) do
    local bind = binds[action]
    if bind then out[#out + 1] = { frame, "newmap:" .. action, nil, bind } end
  end
  return out
end

-- whether the controller drives this map now
function M:PadActive() return (not self.released and self.padOn and NM.padBound and current == self) and true or false end

--------------------------------------------------------------------------------
-- NewMap
--------------------------------------------------------------------------------

-- m, or nil and why: "in_use" (another is out: Release it first), "bad_parent", "bad_options", "not_ready" (no UI),
-- "no_art" (the stitched art isn't loaded this session).
function NM.New(parent, opts)
  if current then return nil, "in_use" end
  if type(parent) ~= "table" or type(parent.GetObjectType) ~= "function" then return nil, "bad_parent" end
  if opts ~= nil and type(opts) ~= "table" then return nil, "bad_options" end
  local onClick = opts and opts.onClick
  if onClick ~= nil and type(onClick) ~= "function" then return nil, "bad_options" end
  local G = GPS()
  if not (CreateFrame and GetCursorPosition and G and G.LayoutMinimap and G.ArtBlend) then return nil, "not_ready" end
  if not Art() then return nil, "no_art" end
  local f = CreateFrame("Frame", nil, parent)
  if f.SetClipsChildren then f:SetClipsChildren(true) end
  f:EnableMouse(true)
  if f.EnableMouseWheel then f:EnableMouseWheel(true) end
  local ground = f:CreateTexture(nil, "BACKGROUND") -- (the GPS map's dark ground, under a tile still loading)
  ground:SetAllPoints(f)
  ground:SetColorTexture(0.05, 0.05, 0.05, 1)
  local tiles = CreateFrame("Frame", nil, f) -- (the terrain's tiles, over the art)
  tiles:SetAllPoints(f)
  local canvas = CreateFrame("Frame", nil, f) -- (the caller's layer over the map: the overlay's marks, its own frames)
  canvas:SetAllPoints(f)
  -- (their levels over the art's from the start, before the map has a size or its art: a caller's frame made on m.canvas
  -- at once, at m.canvas's level and up, is over the art and the tiles. Made at the first redraw, a game's markers made
  -- at the canvas's level then went under the tiles and the art: a result showed its line, not its markers)
  local level = (f:GetFrameLevel() or 0) + 1
  tiles:SetFrameLevel(level + Art().ART_RANGE + 3)
  canvas:SetFrameLevel(level + Art().ART_RANGE + 5)
  local m = setmetatable({ frame = f, canvas = canvas, tiles = tiles, onClick = onClick, cont = 0, x = 0, y = 0,
    zoom = math.huge, locked = false, pool = { line = {}, tex = {} }, used = { line = 0, tex = 0 }, tilePool = {},
    tilesUsed = 0, errorSaid = setmetatable({}, { __mode = "k" }), hostLevel = level,
    canvasLevel = level + Art().ART_RANGE + 5 }, M)
  local b = Geo.WorldArtBounds(0)
  if b then m.x, m.y = (b[1] + b[3]) / 2, (b[2] + b[4]) / 2 end
  m.ctx = MakeCtx(m)
  Hook(m)
  current = m
  m:Redraw() -- (the world view, once it has a size)
  return m
end
function NM.Current() return current end
