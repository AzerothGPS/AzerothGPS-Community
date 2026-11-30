"""API 27 (1.4.4, issue #1026): AzerothGPS.NewMap(parent, opts), a map of its own that another addon puts in its own
window: the seamless style's map alone (the terrain zoomed in, the stitched art out to the world), zoomed and panned as
the GPS map is (Kooki3z 2026-11-29: "Should work the same way"), a left click anywhere handing the caller the world
point under it, an overlay over the map; AzerothGPS's own map, the route and the directions never touched. One map at
a time; right-click does nothing."""

import math
import re
from pathlib import Path

import pytest

from test_atlas import _seamless


ADDON = Path(__file__).resolve().parents[2] / "addon" / "AzerothGPS"
DOCS = Path(__file__).resolve().parents[2] / "docs" / "api.md"

STORMWIND = (0, -8840.6, 489.7)
UNDERCITY = (0, 1557.0, 393.0)  # (inside Undercity's map's bounds, Data/Maps.lua 1458)


@pytest.fixture(scope="module")
def game():
    lua, ns = _seamless()
    assert ns.Atlas.Load()
    lua.execute("""
      AGPS_CURSOR = { 300, 300 }
      GetCursorPosition = function() return AGPS_CURSOR[1], AGPS_CURSOR[2] end
      AGPS_CLICKS = {}
      AGPS_ONCLICK = function(x, y, cont) AGPS_CLICKS[#AGPS_CLICKS + 1] = { x, y, cont } end
      -- (the regions made on `parent`: how many, how many shown, the shown kinds and line thicknesses)
      AGPS_REGIONS = function(parent)
        local n, shown, kinds = 0, 0, {}
        for _, w in ipairs(AGPS_WIDGETS) do
          if rawequal(w._parent, parent) and w._kind ~= "Frame" then
            n = n + 1
            if w._shown then shown = shown + 1 kinds[#kinds + 1] = w._kind .. ":" .. tostring(w._thick) end
          end
        end
        table.sort(kinds)
        return n, shown, table.concat(kinds, ",")
      end
      -- (the frames made on `parent`, shown or not, and whether `a` and `b` are among them)
      AGPS_KIDS = function(parent, a, b)
        local n, hasA, hasB = 0, false, false
        for _, w in ipairs(parent._kids or {}) do
          n = n + 1
          if rawequal(w, a) then hasA = true end
          if rawequal(w, b) then hasB = true end
        end
        return n, hasA, hasB
      end
    """)
    return lua, ns


@pytest.fixture
def m(game):
    lua, ns = game
    lua.execute("AGPS_CLICKS = {} AGPS_CURSOR = { 300, 300 }")
    parent = lua.eval("CreateFrame('Frame', nil, UIParent)")
    made, why = ns.API.NewMap(parent, lua.eval("{ onClick = AGPS_ONCLICK }"))
    assert made is not None, why
    yield made
    made.Release(made)


def _clicks(lua):
    t = lua.eval("AGPS_CLICKS")
    return [(t[i][1], t[i][2], t[i][3]) for i in range(1, len(t) + 1)]


def _press(lua, m, at=(300, 300), to=None):
    """A left press at `at` (screen pixels; the stand-in frame's center is 300, 300 at scale 1), moved to `to`, let go."""
    f = m.frame
    lua.execute(f"AGPS_CURSOR = {{ {at[0]}, {at[1]} }}")
    f._scripts.OnMouseDown(f, "LeftButton")
    to = to or at
    lua.execute(f"AGPS_CURSOR = {{ {to[0]}, {to[1]} }}")
    if f._scripts.OnUpdate:
        f._scripts.OnUpdate(f, 0.02)
    f._scripts.OnMouseUp(f, "LeftButton")
    assert f._scripts.OnUpdate is None  # (nothing runs each frame once the button is up)


def _screen(lua, m, cont, x, y):
    """Where world (cont, x, y) is on the map now, as the overlay's ctx.ToScreen says: screen pixels."""
    lua.globals().AGPS_SCREEN = lua.table()
    m.SetOverlay(m, lua.eval(f"function(ctx) AGPS_SCREEN.x, AGPS_SCREEN.y = ctx.ToScreen({x}, {y}, {cont}) end"))
    m.SetOverlay(m, None)
    s = lua.eval("AGPS_SCREEN")
    return 300 + s.x, 300 + s.y


def _snapshot(lua, ns):
    """AzerothGPS's own map, the route and the directions, as text to compare."""
    ser = lua.eval("""function(ns)
      local seen = {}
      local function S(v, d)
        if type(v) ~= "table" then return tostring(type(v) == "function" and "fn" or v) end
        if seen[v] or d > 3 then return "<t>" end
        seen[v] = true
        local keys = {}
        for k in pairs(v) do keys[#keys + 1] = tostring(k) end
        table.sort(keys)
        local out = {}
        for _, k in ipairs(keys) do
          local val = v[k]
          if val == nil then val = v[tonumber(k)] end
          out[#out + 1] = k .. "=" .. S(val, d + 1)
        end
        seen[v] = nil
        return "{" .. table.concat(out, ",") .. "}"
      end
      local G, N = ns.GPS, ns.Nav
      local vs = { G.ViewState() }
      return table.concat({ S(G.SaveView(), 0), S(vs, 0), S(G.holders, 0), S(G.overlays, 0), S(G.roadOwners, 0),
        tostring(G.Style()), tostring(G.shownLevel), S(N.stops, 0), tostring(N.route), S(ns.settings.gps, 0),
        tostring(G.Held()) }, "|")
    end""")
    return ser(ns)


def _shown_lines(lua, m):
    _, _, kinds = lua.eval("AGPS_REGIONS")(m.canvas)
    return sum(1 for k in kinds.split(",") if k.startswith("Line:")) if kinds else 0


def test_new_map_returns_a_map_of_its_own_one_at_a_time(game, m):
    lua, ns = game
    assert ns.API.version == 27
    A, real = ns.NewMap.Art(), ns.Atlas
    assert A is not None and not lua.eval("rawequal")(A, real)  # (an engine and art of its own)
    assert m.frame.GetParent(m.frame) is not None and m.canvas is not None
    other, why = ns.API.NewMap(lua.eval("CreateFrame('Frame', nil, UIParent)"), None)
    assert other is None and why == "in_use"
    assert m.IsWorld(m)  # (it starts on the world view)


def test_a_click_gives_the_world_point_under_it(game, m):
    lua, ns = game
    cont, x, y = STORMWIND
    assert m.LookAt(m, cont, x, y, 500)
    vx, vy, vc, zoom = m.View(m)
    assert vc == 0 and (vx, vy) == pytest.approx((x, y), abs=0.5) and zoom == pytest.approx(500)
    _press(lua, m)
    (cx, cy, cc), = _clicks(lua)
    assert cc == 0 and (cx, cy) == pytest.approx((x, y), abs=0.5)
    # 100 yd north of the middle: up on the frame by the view's scale (400 x 400: 0.4 UI units a yard at 500 yd)
    sx, sy = _screen(lua, m, 0, x + 100, y)
    assert (sx - 300, sy - 300) == pytest.approx((0, 40), abs=0.01)
    lua.execute("AGPS_CLICKS = {}")
    _press(lua, m, at=(sx, sy))
    (cx, cy, cc), = _clicks(lua)
    assert cc == 0 and (cx, cy) == pytest.approx((x + 100, y), abs=0.01)


def test_a_click_on_undercitys_map_gives_its_level(game, m):
    lua, ns = game
    cont, x, y = UNDERCITY
    m.LookAt(m, cont, x, y, 500)  # (the art's stage, zoomed in: its map shows)
    _press(lua, m)
    (cx, cy, cc), = _clicks(lua)
    assert cc == 10001 and (cx, cy) == pytest.approx((x, y), abs=0.5)  # (in its continent's yards, as CursorWorld)
    assert m.View(m)[2] == 10001
    for zoom in (200, 5000):  # (the terrain over it; far out, the land round it)
        lua.execute("AGPS_CLICKS = {}")
        m.LookAt(m, cont, x, y, zoom)
        _press(lua, m)
        assert _clicks(lua)[0][2] == 0, zoom


def test_terrain_tiles_zoomed_in_as_the_gps_map_the_art_further_out(game, m):
    lua, ns = game
    G, A = ns.GPS, ns.NewMap.Art()
    tiles = lua.eval("function(m) local n = 0 for _, t in ipairs(m.tilePool) do if t._shown and type(t.fid) == 'number' "
                     "and t.fid > 0 then n = n + 1 end end return n end")
    cont, x, y = (0, 2254.0, 293.0)  # (Brill)
    m.LookAt(m, cont, x, y, 200)  # (the result view's zoom: the terrain alone)
    art_a, tile_a = G.ArtBlend(200)
    assert tile_a == 1 and art_a == 0
    assert tiles(m) > 0 and m.tiles._alpha == 1
    # past the GPS map's terrain stage: the art alone, no tiles (the same stages: G.SEAM_TILES_OUT)
    far = G.SEAM_TILES_OUT[2] * 1.5
    m.LookAt(m, cont, x, y, far)
    assert tiles(m) == 0 and A.artHost._shown and lua.eval("rawequal")(A.artBox, m.frame)
    # in between: both, the tiles fading over the art as on the GPS map
    mid = (G.SEAM_TILES_OUT[1] + G.SEAM_TILES_OUT[2]) / 2
    m.LookAt(m, cont, x, y, mid)
    assert tiles(m) > 0 and 0 < m.tiles._alpha < 1 and A.artHost._shown


def test_halfyd_is_to_the_long_sides_edge_on_a_frame_that_isnt_square(game, m):
    # (final, as API.LookAt's: the companion's result views rely on it)
    lua, ns = game
    f = m.frame
    f.GetWidth = lua.eval("function() return 800 end")
    f.GetHeight = lua.eval("function() return 400 end")
    try:
        cont, x, y = STORMWIND
        assert m.LookAt(m, cont, x, y, 500)
        assert m.View(m)[3] == pytest.approx(500)
        sx, sy = _screen(lua, m, 0, x, y - 500)  # (500 yd east: the right edge, 400 UI units from the middle)
        assert (sx - 300, sy - 300) == pytest.approx((400, 0), abs=1e-6)
        sx, sy = _screen(lua, m, 0, x + 250, y)  # (250 yd north: the top edge, 200 UI units up)
        assert (sx - 300, sy - 300) == pytest.approx((0, 200), abs=1e-6)
        # the same the other way up: the long side down
        f.GetWidth = lua.eval("function() return 300 end")
        f.GetHeight = lua.eval("function() return 600 end")
        assert m.LookAt(m, cont, x, y, 500)
        sx, sy = _screen(lua, m, 0, x + 500, y)
        assert (sx - 300, sy - 300) == pytest.approx((0, 300), abs=1e-6) and m.View(m)[3] == pytest.approx(500)
    finally:
        f.GetWidth, f.GetHeight = None, None


def test_to_screen_is_in_m_frames_units_from_its_center_at_any_scale(game, m):
    # ctx.ToScreen's (w / 2, h / 2) is the top-right visible corner exactly: m.frame's own units (its GetWidth and
    # GetHeight), whatever its scale on the screen; a click there (the pointer in screen pixels) gives that same spot
    lua, ns = game
    f = m.frame
    f.GetWidth = lua.eval("function() return 640 end")
    f.GetHeight = lua.eval("function() return 360 end")
    try:
        for scale in (1, 0.75, 2):
            f.GetEffectiveScale = lua.eval(f"function() return {scale} end")
            f._scripts.OnSizeChanged(f)  # (the companion resizing its window)
            cont, x, y = STORMWIND
            m.LookAt(m, cont, x, y, 800)
            s = 320 / 800  # (UI units a yard: half the long side over halfYd)
            cx, cy = x + 180 / s, y - 320 / s  # (the top-right corner: 180 up (north), 320 right (east, -y))
            lua.globals().AGPS_C = lua.table()
            m.SetOverlay(m, lua.eval(f"function(ctx) AGPS_C.x, AGPS_C.y = ctx.ToScreen({cx!r}, {cy!r}) end"))
            m.SetOverlay(m, None)
            c = lua.eval("AGPS_C")
            assert (c.x, c.y) == pytest.approx((320, 180), abs=1e-6), scale
            lua.execute("AGPS_CLICKS = {}")
            # (the frame's middle at 300, 300 in its own units: the pointer there and over, in screen pixels)
            _press(lua, m, at=((300 + 320) * scale, (300 + 180) * scale))
            (px, py, pc), = _clicks(lua)
            assert pc == 0 and (px, py) == pytest.approx((cx, cy), abs=1e-6), scale
    finally:
        f.GetWidth, f.GetHeight, f.GetEffectiveScale = None, None, None
        f._scripts.OnSizeChanged(f)


def test_look_at_centers_exactly_where_asked_and_view_gives_it_back(game, m):
    # (Kooki3z's video: a result fitted round the guess and the answer showed neither) LookAt's middle and halfYd are
    # kept as asked: near Azeroth's map's edge (no clamp moving the middle), through a resize, at the terrain's zoom
    lua, ns = game
    b = ns.Geo.WorldArtBounds(0)
    gx, gy = b[3] - 600, b[2] + 400  # (a guess and an answer by the map's north-east corner)
    ax, ay = b[3] - 1600, b[2] + 1400
    mx, my, half = (gx + ax) / 2, (gy + ay) / 2, 1500
    assert m.LookAt(m, 0, mx, my, half)
    assert m.View(m) == pytest.approx((mx, my, 0, half))
    for px, py in ((gx, gy), (ax, ay)):
        sx, sy = _screen(lua, m, 0, px, py)
        assert abs(sx - 300) <= 200 and abs(sy - 300) <= 200, (px, py)  # (both on the 400 x 400 frame)
    f = m.frame
    f.GetWidth = lua.eval("function() return 700 end")  # (resized right after)
    f._scripts.OnSizeChanged(f)
    assert m.View(m) == pytest.approx((mx, my, 0, half))
    f.GetWidth = None
    f._scripts.OnSizeChanged(f)
    m.LookAt(m, 0, ax, ay, 200)  # (in to the answer, the terrain's zoom)
    assert m.View(m) == pytest.approx((ax, ay, 0, 200))
    assert _screen(lua, m, 0, ax, ay) == pytest.approx((300, 300), abs=1e-6)
    # the player's own pan then keeps the view on the map again (the GPS map's clamp)
    _press(lua, m, to=(290, 290))
    vx, vy, _, z = m.View(m)
    assert vx + z <= b[3] + 1e-6 and vy - z >= b[2] - 1e-6


def test_the_callers_layer_is_over_the_art_from_the_start(game):
    # (a companion's frame made on m.canvas at once, at its level and up, before the map has a size: over the art and the
    # terrain's tiles, never under them)
    lua, ns = game
    lua.execute("""
      AGPS_REAL_CF = CreateFrame
      CreateFrame = function(kind, name, parent, template)
        local w = AGPS_REAL_CF(kind, name, parent, template)
        if parent == AGPS_ZERO then w.GetWidth = function() return 0 end w.GetHeight = function() return 0 end end
        return w
      end
      AGPS_ZERO = AGPS_REAL_CF("Frame", nil, UIParent)
    """)
    try:
        m, why = ns.API.NewMap(lua.eval("AGPS_ZERO"), None)
        assert m is not None, why
        A = ns.NewMap.Art()
        level = 5 + 1  # (the stand-in's frame level, and the art's over it)
        assert m.canvas._level == level + A.ART_RANGE + 5 and m.tiles._level == level + A.ART_RANGE + 3
        m.Release(m)
    finally:
        lua.execute("CreateFrame = AGPS_REAL_CF")


def test_overlay_ctx_as_the_gps_maps_and_its_layer_over_the_map(game, m):
    lua, ns = game
    cont, x, y = STORMWIND
    m.LookAt(m, cont, x, y, 500)
    lua.globals().AGPS_CTX = lua.table()
    m.SetOverlay(m, lua.eval("""function(ctx)
      AGPS_CTX.cx, AGPS_CTX.cy = ctx.ToScreen(%r, %r)
      AGPS_CTX.ex, AGPS_CTX.ey = ctx.ToScreen(%r, %r)
      AGPS_CTX.cont, AGPS_CTX.level, AGPS_CTX.zoom = ctx.cont, ctx.level, ctx.zoom
      ctx.Line(%r, %r, %r, %r, { 1, 0, 0 }, 3, 1)
      ctx.Dot(%r, %r, { 0, 1, 0 }, 8, 1)
      ctx.Icon(%r, %r, 136235, 16, 1)
    end""" % (x, y, x, y - 100, x, y, x + 50, y, x, y, x, y)))
    c = lua.eval("AGPS_CTX")
    assert (c.cx, c.cy) == pytest.approx((0, 0), abs=1e-9)  # (the middle of m.frame)
    assert (c.ex, c.ey) == pytest.approx((40, 0), abs=1e-6)  # (100 yd east: right)
    assert c.cont == 0 and c.level == 0 and c.zoom == pytest.approx(500)
    # drawn on m.canvas, a frame over the art's levels and the tiles'
    A = ns.NewMap.Art()
    assert m.canvas._level > m.tiles._level > A.artHost._level + A.ART_RANGE + 1
    _, shown, kinds = lua.eval("AGPS_REGIONS")(m.canvas)
    assert shown == 3 and kinds == "Line:3,Texture:nil,Texture:nil"
    assert lua.eval("AGPS_KIDS")(m.canvas, None, None)[0] == 0
    m.SetOverlay(m, None)
    assert lua.eval("AGPS_REGIONS")(m.canvas)[1] == 0


COMPANION_DRAW = """
  AGPS_GAME = { guess = { cont = 0, x = -9460, y = 60 }, spot = { cont = 0, x = -9460 + 1000, y = 60 + 750 }, t = 0 }
  local m = AGPS_NM
  local layer = CreateFrame("Frame", nil, m.canvas)
  layer:SetAllPoints()
  layer:SetFrameLevel(m.canvas:GetFrameLevel() + 25)
  local star = layer:CreateTexture(nil, "OVERLAY")
  star:SetTexture("Interface\\\\TargetingFrame\\\\UI-RaidTargetingIcon_1")
  star:SetSize(22, 22)
  star:Hide()
  AGPS_STAR = star
  AGPS_DRAW = function(ctx)
    local API = _G.AzerothGPS
    local base = API.BaseContinent(ctx.cont)
    local function At(cont, x, y)
      if cont == base then return x, y end
      return API.ToContinent(cont, x, y, ctx.cont)
    end
    local g, s = AGPS_GAME.guess, AGPS_GAME.spot
    local sx, sy = At(s.cont, s.x, s.y)
    local gx, gy = At(g.cont, g.x, g.y)
    local t = AGPS_GAME.t
    ctx.Line(gx, gy, gx + (sx - gx) * t, gy + (sy - gy) * t, { 1, 0.35, 0.3 }, 3, 0.95, true)
    ctx.Dot(gx, gy, { 0, 0, 0 }, 15, 0.8)
    star:Hide()
    if t >= 1 then
      local px, py = ctx.ToScreen(sx, sy)
      star:ClearAllPoints()
      star:SetPoint("CENTER", layer, "CENTER", px, py)
      star:Show()
    end
  end
"""


def test_the_companions_result_draws_its_dotted_line_and_star(game, m):
    # The companion game's calls on a result, exactly (its Gm.Draw): a guess 1,250 yd off, the map panned to show both
    # with m:LookAt every frame, then the line growing from the guess to the answer (dotted, { r, g, b }, width 3,
    # alpha 0.95) and the answer's star, a texture of its own on a child layer of m.canvas placed at ctx.ToScreen; its
    # spots put in the view's yards through API.BaseContinent(ctx.cont) and API.ToContinent. (1.4.4's first NewMap
    # drew no dotted line at all: its dash length was nil, every dotted Line an error, the overlay stopped there.)
    lua, ns = game
    lua.globals().AGPS_NM = m
    lua.execute(COMPANION_DRAW)
    m.SetOverlay(m, lua.eval("AGPS_DRAW"))
    game_t = lua.eval("AGPS_GAME")
    g, s = game_t.guess, game_t.spot
    m.ShowWorld(m)
    for k in range(0, 31):  # (the pan from the world view to both, a frame at a time)
        e = k / 30
        z = math.exp(math.log(20000) + (math.log(1600) - math.log(20000)) * e)
        m.LookAt(m, 0, g.x + (s.x - g.x) / 2 * e, g.y + (s.y - g.y) / 2 * e, z)
    for k in range(0, 11):  # (the reveal: the line grows)
        game_t.t = k / 10
        m.Redraw(m)
        if k > 0:
            assert _shown_lines(lua, m) > 1, k  # (dotted: its dashes)
    assert m.LastError(m) is None
    assert _shown_lines(lua, m) > 10  # (about 1,250 yd at 0.125 UI units a yard, in dashes of 10)
    star = lua.eval("AGPS_STAR")
    assert star._shown
    sx, sy = _screen(lua, m, 0, s.x, s.y)
    assert (star._pt[4], star._pt[5]) == pytest.approx((sx - 300, sy - 300), abs=1e-6)


def test_an_overlays_first_error_goes_to_the_debug_log_once(game, m):
    lua, ns = game
    D = ns.Debug

    def kept():
        return [e for e in D.kept.values() if e.what == "NewMap overlay error"]

    before = len(kept())
    m.SetOverlay(m, lua.eval("function(ctx) error('boom') end"))
    m.Redraw(m)
    m.Redraw(m)
    assert "boom" in m.LastError(m)
    assert len(kept()) == before + 1 and "boom" in kept()[-1].fields.err
    errs = [e for e in ns.db.errors.values() if e.what == "NewMap overlay"]
    assert errs and "boom" in errs[-1].err
    m.SetOverlay(m, lua.eval("function(ctx) error('again') end"))  # (another overlay function: its first too)
    assert len(kept()) == before + 2
    m.SetOverlay(m, None)


def test_a_drag_pans_and_never_clicks_a_small_move_is_a_click(game, m):
    lua, ns = game
    cont, x, y = STORMWIND
    m.LookAt(m, cont, x, y, 500)
    _press(lua, m, to=(303, 300))  # (3 px: a click)
    assert len(_clicks(lua)) == 1 and m.View(m)[0:2] == pytest.approx((x, y), abs=0.5)
    lua.execute("AGPS_CLICKS = {}")
    _press(lua, m, to=(340, 300))  # (40 px right: a pan, the map following the pointer)
    assert _clicks(lua) == []
    vx, vy, vc, zoom = m.View(m)
    assert vc == 0 and (vx, vy) == pytest.approx((x, y + 100), abs=0.5) and zoom == pytest.approx(500)


def test_panning_is_bounded_as_the_gps_maps(game, m):
    lua, ns = game
    # the world view: locked in place, a drag doesn't move it
    m.ShowWorld(m)
    before = m.View(m)
    _press(lua, m, to=(380, 260))
    assert m.View(m) == before and _clicks(lua) == []
    # zoomed in: never past Azeroth's map's edge (G.ClampToWorld)
    b = ns.Geo.WorldArtBounds(0)
    m.LookAt(m, 0, b[3] - 10, b[2] + 10, 3000)  # (the map's north-east corner, over the Eastern Kingdoms' side)
    assert m.View(m)[0:2] == pytest.approx((b[3] - 10, b[2] + 10))  # (as asked: LookAt centers exactly)
    _press(lua, m, to=(296, 300))  # (the player's own pan, 4 px: back on the map)
    vx, vy, vc, zoom = m.View(m)
    r = zoom  # (yards from the middle to each edge: the frame is square)
    assert vc == 0 and vx + r <= b[3] + 1e-6 and vy - r >= b[2] - 1e-6
    assert vx + r == pytest.approx(b[3]) and vy - r == pytest.approx(b[2])  # (moved in to the edge)
    for _ in range(5):  # (dragged further that way, the pointer down and left: held at the edge)
        _press(lua, m, to=(220, 220))
    vx2, vy2, vc2, _ = m.View(m)
    assert vc2 == 0 and (vx2, vy2) == pytest.approx((vx, vy))
    _press(lua, m, to=(380, 380))  # (back the other way: it moves)
    assert m.View(m)[0] < vx


def test_right_click_does_nothing(game, m):
    lua, ns = game
    m.LookAt(m, *STORMWIND, 500)
    before = m.View(m)
    f = m.frame
    f._scripts.OnMouseDown(f, "RightButton")
    f._scripts.OnMouseUp(f, "RightButton")
    assert m.View(m) == before and _clicks(lua) == [] and f._scripts.OnUpdate is None


def test_the_wheel_zooms_as_the_gps_maps_from_the_terrain_out_to_the_world(game, m):
    lua, ns = game
    G = ns.GPS
    m.LookAt(m, *STORMWIND, 2000)
    for _ in range(60):  # (in: to the GPS map's closest)
        m.Wheel(m, 1)
    assert m.View(m)[3] == pytest.approx(ns.NewMap.MIN_ZOOM)
    zooms = [m.View(m)[3]]
    for _ in range(200):  # (out: by the GPS map's notch, all the way to the world view)
        m.Wheel(m, -1)
        zooms.append(m.View(m)[3])
        if m.IsWorld(m):
            break
    assert m.IsWorld(m)
    steps = [b / a for a, b in zip(zooms, zooms[1:-1])]
    assert all(k == pytest.approx(G.ZOOM_STEP) for k in steps)  # (no jump: no continent picked on the way)
    assert zooms[-1] == pytest.approx(G.WorldZoom(0, 400, 400))
    m.Wheel(m, -1)  # (past the world view: nothing further)
    assert m.View(m)[3] == pytest.approx(zooms[-1])
    # the wheel in at the pointer: the spot under it stays under it
    sx, sy = _screen(lua, m, 1, 1676.0, -4315.0)  # (Orgrimmar)
    lua.execute(f"AGPS_CURSOR = {{ {sx}, {sy} }}")
    m.Wheel(m, 1)
    assert not m.IsWorld(m)
    assert _screen(lua, m, 1, 1676.0, -4315.0) == pytest.approx((sx, sy), abs=2)
    assert _clicks(lua) == []


def test_show_world_and_every_click_there_is_a_guess(game, m):
    lua, ns = game
    m.LookAt(m, *STORMWIND, 500)
    assert m.ShowWorld(m) and m.IsWorld(m)
    sx, sy = _screen(lua, m, *STORMWIND)
    _press(lua, m, at=(sx, sy))
    (cx, cy, cc), = _clicks(lua)  # (a guess, at once: no continent picked first)
    assert cc == 0 and (cx, cy) == pytest.approx(STORMWIND[1:], abs=1)
    assert m.IsWorld(m)  # (the view stays)
    # on the other continent: its own yards, as the GPS map's world view
    lua.execute("AGPS_CLICKS = {}")
    sx, sy = _screen(lua, m, 1, 1676.0, -4315.0)
    _press(lua, m, at=(sx, sy))
    (cx, cy, cc), = _clicks(lua)
    assert cc == 1 and (cx, cy) == pytest.approx((1676.0, -4315.0), abs=60)


def test_zephras_isle_on_the_world_view_gives_its_own_coordinates(game, m):
    lua, ns = game
    m.ShowWorld(m)
    it = ns.GPS.WORLD_INSETS[1]
    b = ns.Maps[it.map].bounds
    ix, iy = (b[1] + b[3]) / 2, (b[2] + b[4]) / 2
    sx, sy = _screen(lua, m, 2991, ix, iy)
    _press(lua, m, at=(sx, sy))
    (cx, cy, cc), = _clicks(lua)
    assert cc == 2991 and (cx, cy) == pytest.approx((ix, iy), rel=0.05, abs=60)
    # its overlays as on the main map (version 7): a spot of the isle in a continent's yards lands on its inset
    mx, my = ns.Geo.IntoAny(2991, ix, iy, 0)
    assert _screen(lua, m, 0, mx, my) == pytest.approx((sx, sy), abs=1)
    # the isle fitted: clicks in its own yards
    assert m.ShowContinent(m, 2991)
    lua.execute("AGPS_CLICKS = {}")
    _press(lua, m)
    (cx, cy, cc), = _clicks(lua)
    assert cc == 2991 and (cx, cy) == pytest.approx((ix, iy), abs=1)


def test_the_main_map_is_untouched(game):
    lua, ns = game
    G, N = ns.GPS, ns.Nav
    N.SetStops(lua.eval("{ { x = 2254, y = 900, cont = 0, name = 'Far' } }"), False)
    G.Update()
    before = _snapshot(lua, ns)
    lua.execute("AGPS_CLICKS = {}")
    m, _ = ns.API.NewMap(lua.eval("CreateFrame('Frame', nil, UIParent)"), lua.eval("{ onClick = AGPS_ONCLICK }"))
    try:
        m.LookAt(m, *STORMWIND, 800)
        _press(lua, m, to=(360, 320))
        m.Wheel(m, 1)
        m.Wheel(m, -1)
        _press(lua, m)
        m.SetLocked(m, True)
        _press(lua, m, to=(360, 320))
        m.SetOverlay(m, lua.eval("function(ctx) ctx.Dot(ctx.x, ctx.y, { 1, 1, 1 }, 4, 1) "
                                 "ctx.Line(ctx.x, ctx.y, ctx.x + 100, ctx.y, { 1, 1, 1 }, 3, 1, true) end"))
        m.ShowContinent(m, 1)
        m.LookAt(m, 0, 2254.0, 293.0, 150)
        m.ShowWorld(m)
        m.Redraw(m)
        assert len(_clicks(lua)) == 1  # (the press that didn't move: a guess, never a stop; locked, no pan)
        assert len(N.stops) == 1
    finally:
        m.Release(m)
    G.Update()
    assert _snapshot(lua, ns) == before
    N.Clear()


def test_only_the_seamless_map_and_its_names_are_drawn(game, m):
    lua, ns = game
    m.LookAt(m, *STORMWIND, 3000)
    A = ns.NewMap.Art()
    # (on its frame: the art's host, the tiles' layer and the caller's layer, nothing else: no arrow, pins, route,
    # panels, buttons)
    kids = lua.eval("AGPS_KIDS")
    assert tuple(kids(m.frame, A.artHost, m.canvas)) == (3, True, True)
    assert kids(m.frame, m.tiles, None)[1]
    # (on the frame itself only its dark ground, the GPS map's, under a tile still loading)
    assert lua.eval("AGPS_REGIONS")(m.frame)[0] == 1 and lua.eval("AGPS_REGIONS")(m.canvas)[0] == 0
    assert A.E.IsBuilt() and A.E.names is not None and A.E.layer.names is not None  # (the art's place names)
    src = re.sub(r"--[^\n]*", "", (ADDON / "NewMap.lua").read_text(encoding="utf-8"))
    for name in ("ns.Nav", "ns.Router", "ns.Layers", "ns.Turns", "ns.Pins", "SetStops", "HoldMap", "SetZoom",
                 "G.Follow", "G.LookAt", "settings"):
        assert name not in src, name
    # the map follows the frame's size
    m.frame.GetWidth = lua.eval("function() return 800 end")
    m.frame._scripts.OnSizeChanged(m.frame)
    assert A.applied[4] == 800
    m.frame.GetWidth = None


def test_release_frees_it(game):
    lua, ns = game
    parent = lua.eval("CreateFrame('Frame', nil, UIParent)")
    m, _ = ns.API.NewMap(parent, None)
    f = m.frame
    m.LookAt(m, 0, 2254.0, 293.0, 200)
    m.Release(m)
    assert not f._shown and f._parent is None and not ns.NewMap.Art().artHost._shown
    assert lua.eval("AGPS_REGIONS")(m.canvas)[1] == 0 and lua.eval("AGPS_REGIONS")(m.tiles)[1] == 0
    assert not f._scripts.OnMouseDown and not f._scripts.OnMouseWheel and ns.NewMap.Current() is None
    assert m.View(m) is None and m.LookAt(m, *STORMWIND, 500) is False
    assert ns.API.NewMap(None) == (None, "bad_parent")
    again, why = ns.API.NewMap(parent, None)  # (the slot free again: the same art, re-parented)
    assert again is not None, why
    again.LookAt(again, *STORMWIND, 3000)
    assert lua.eval("rawequal")(ns.NewMap.Art().artHost._parent, again.frame)
    again.Release(again)


def test_no_art_this_session_no_map():
    lua, ns = _seamless(on=False)
    made, why = ns.API.NewMap(lua.eval("CreateFrame('Frame', nil, UIParent)"), None)
    assert made is None and why == "no_art"


def test_docs_list_api_27():
    text = DOCS.read_text(encoding="utf-8")
    assert "version 27" in text and "NewMap(parent, opts)" in text
    for name in ("LookAt", "View", "ShowContinent", "ShowWorld", "SetLocked", "SetOverlay", "Redraw", "Release",
                 "m.canvas", "in_use", "LastError", "Export Debug Log", "SetPad", "onClose", "LB + B", "PadActive", "PadHint", "onSubmit"):
        assert name in text.split("version 27", 1)[1], name
