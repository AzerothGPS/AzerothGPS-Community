"""The world map window's size grip (world-map mode: the GPS map laid over the game's world map, its corner grip asked
2026-11-10) can be grabbed. Kooki3z 2026-12-10: "looks like game map resizing from bottom right corner is blocked when
azerothgps is on". The grip was made on our button layer at the map's bottom-right corner, right where the game's own
quest log button is (WorldMapFrame.SidePanelToggle: 32 square, (-2, 1) from the map's corner, Blizzard_WorldMap.lua's
AddOverlayFrames), and G.RaiseWorldMapOverlays keeps the game's buttons over ours: the button covered the whole grip,
so the window couldn't be sized. Now the grip is on the window's own outer corner, clear of that button, and the
topmost frame taking the mouse there; the button stays the topmost at its own place. With the frames' levels and
stratas as the game's (a frame's level from its parent's, a strata passed down) and their places on the screen worked
out from their anchors."""

import pytest

from test_hud_on_top import PRE
from test_world_map_host import SETUP as WM_SETUP

# Screen places (left, bottom, right, top) from anchors: a few frames' places given (UIParent, the world map window and
# its map), every other one's from its first anchor and its size, or its relative's place (SetAllPoints). Hit rects
# with their insets. The topmost frame taking the mouse at a point: of every shown one there, the highest by the
# game's order (AGPS_ORDER: strata, then level; the canvas's frames as one layer at the scroll frame's level).
GEOMETRY = """
  AGPS_FIXED = {}
  local PT = { BOTTOMLEFT = { 0, 0 }, BOTTOM = { 0.5, 0 }, BOTTOMRIGHT = { 1, 0 }, LEFT = { 0, 0.5 },
    CENTER = { 0.5, 0.5 }, RIGHT = { 1, 0.5 }, TOPLEFT = { 0, 1 }, TOP = { 0.5, 1 }, TOPRIGHT = { 1, 1 } }
  local ORDER = { "TOPLEFT", "BOTTOMLEFT", "BOTTOMRIGHT", "TOPRIGHT", "CENTER", "LEFT", "RIGHT", "TOP", "BOTTOM" }
  function AGPS_SCREEN(w, n)
    n = n or 0
    if type(w) ~= "table" or n > 40 then return nil end
    local fixed = AGPS_FIXED[w]
    if fixed then return fixed[1], fixed[2], fixed[3], fixed[4] end
    local all = rawget(w, "_all")
    if all then return AGPS_SCREEN(all == true and w._parent or all, n + 1) end
    local pts = rawget(w, "_pts")
    if not (pts and w._w and w._h) then return nil end
    for _, p in ipairs(ORDER) do
      local a = pts[p]
      if a then
        local rel, rp, x, y = a[2], a[3], a[4], a[5]
        if type(rel) == "number" then rel, rp, x, y = nil, nil, a[2], a[3] end
        if type(rel) == "string" then rel = _G[rel] end
        rel, rp, x, y = rel or w._parent, rp or p, x or 0, y or 0
        local l, b, r, t = AGPS_SCREEN(rel, n + 1)
        if not l then return nil end
        local f, g = PT[rp], PT[p]
        local L = l + (r - l) * f[1] + x - w._w * g[1]
        local B = b + (t - b) * f[2] + y - w._h * g[2]
        return L, B, L + w._w, B + w._h
      end
    end
    return nil
  end
  function AGPS_HIT(w)
    local l, b, r, t = AGPS_SCREEN(w)
    if not l then return nil end
    local h = rawget(w, "_hitInsets") or {}
    return l + (h[1] or 0), b + (h[4] or 0), r - (h[2] or 0), t - (h[3] or 0)
  end
  local function Seen(w)
    local n = 0
    while w and n < 60 do
      if w._shown == false then return false end
      w, n = w._parent, n + 1
    end
    return true
  end
  -- The topmost shown frame taking the mouse at (x, y), and its name for a message.
  function AGPS_TOP_AT(x, y)
    local best, bo
    for _, w in ipairs(AGPS_WIDGETS) do
      if w._kind ~= "Texture" and w._kind ~= "FontString" and AGPS_MOUSE_OF(w) and Seen(w) then
        local l, b, r, t = AGPS_HIT(w)
        if l and x >= l and x <= r and y >= b and y <= t then
          local o = AGPS_ORDER(w, true)
          if not bo or o > bo then best, bo = w, o end
        end
      end
    end
    return best, best and string.format("%s %q %s/%d", best._kind, tostring(best._text), AGPS_STRATA_OF(best),
      AGPS_LEVEL_OF(best)) or "nothing"
  end
"""

# The world map window and its map as the game lays them out (Blizzard_WorldMap.xml: the map 2 in from the window's
# left, 2 up from its bottom, 3 in from its right), and its quest log button at the map's corner, one of the window's
# overlay frames, at the window's own level and strata.
WINDOW = """
  local wm, box = WorldMapFrame, WorldMapFrame.ScrollContainer
  AGPS_FIXED[UIParent] = { 0, 0, 1920, 1080 }
  AGPS_FIXED[wm] = { 100, 100, 805, 564 }
  AGPS_FIXED[box] = { 102, 102, 802, 562 }
  wm._level = 20
  wm.GetWidth = function() return wm._w or 705 end
  wm.GetHeight = function() return wm._h or 464 end
  -- (sized: its map with it, 5 narrower and 4 lower as its anchors have it, and the map's OnSizeChanged, which
  -- G.HookWorldMap hooks in the game: G.WorldMapChanged)
  box.GetWidth = function() return wm:GetWidth() - 5 end
  box.GetHeight = function() return wm:GetHeight() - 4 end
  wm.SetSize = function(s, w, h)
    s._w, s._h = w, h
    AGPS_NS.GPS.WorldMapChanged()
  end
  local toggle = CreateFrame("Button", nil, wm)
  toggle:SetSize(32, 32)
  toggle:SetPoint("BOTTOMRIGHT", box, "BOTTOMRIGHT", -2, 1)
  toggle:SetFrameLevel(25)
  wm.SidePanelToggle = toggle
  wm.overlayFrames = { toggle }
  AGPS_TOGGLE = toggle
"""
WINDOW_UNDO = """
  local wm = WorldMapFrame
  if AGPS_TOGGLE then AGPS_TOGGLE:SetParent(UIParent) AGPS_TOGGLE:Hide() end
  wm.SidePanelToggle, wm.overlayFrames, wm.GetWidth, wm.GetHeight, wm.IsMaximized = nil, nil, nil, nil, nil
  wm.SetSize, wm._w, wm._h = nil, nil, nil
  AGPS_TOGGLE = nil
"""


@pytest.fixture(scope="module")
def game():
    pytest.importorskip("lupa.lua51")
    from azerothgps.gameharness import start
    lua, ns = start(pre=PRE + GEOMETRY)
    ns.Nav.FUN = False
    return lua, ns


@pytest.fixture
def hosted(game):
    lua, ns = game
    G, st = ns.GPS, ns.settings.gps
    lua.execute(WM_SETUP)
    lua.execute(WINDOW)
    was = {k: st[k] for k in ("useWorldMap", "shown", "minimized", "worldMapSize")}
    st.shown, st.minimized, st.useWorldMap = True, None, True
    # (a size saved from an earlier drag, as Kooki3z has: put back as the map opens)
    st.worldMapSize = lua.table_from([705, 464])
    G.ApplySettings()
    lua.globals().AzerothGPS_ToggleMap()  # (the show/hide key: the world map, ours in it)
    assert G.WorldMapHosted()
    lua.execute("AGPS_T = (AGPS_T or 0) + 2")
    G.WorldMapTick()  # (its levels: ours over the map, the game's own buttons over ours)
    G.Update()
    yield lua, ns
    lua.execute("WorldMapFrame:Hide()")
    lua.execute(WINDOW_UNDO)
    for k, v in was.items():
        st[k] = v
    G.WorldMapChanged()
    G.ApplySettings()


def _center(lua, w):
    l, b, r, t = lua.globals().AGPS_SCREEN(w)
    return (l + r) / 2, (b + t) / 2


def _top_at(lua, x, y):
    return lua.globals().AGPS_TOP_AT(x, y)


def test_the_world_map_grip_is_the_topmost_frame_at_the_windows_corner(hosted):
    """Before: the grip under the game's quest log button, the button's the click at every spot of the grip."""
    lua, ns = hosted
    G = ns.GPS
    same = lua.eval("rawequal")
    grip, toggle = G.wmGrip, lua.eval("AGPS_TOGGLE")
    assert grip is not None and grip._shown
    hit = lua.globals().AGPS_HIT
    gl, gb, gr, gt = hit(grip)
    tl, tb, tr, tt = lua.globals().AGPS_SCREEN(toggle)
    # (clear of the button: never over it, whatever its level)
    assert gl >= tr or gt <= tb, ((gl, gb, gr, gt), (tl, tb, tr, tt))
    # (on the window's corner)
    wl, wb, wr, wt = lua.globals().AGPS_SCREEN(lua.eval("WorldMapFrame"))
    assert gl <= wr <= gr and gb <= wb <= gt
    # (the grip takes the mouse at its middle and out along its catch)
    for x, y in (_center(lua, grip), (gr - 1, gb + 1), (wr, wb)):
        top, name = _top_at(lua, x, y)
        assert same(top, grip), (x, y, name)
    # (and the game's button still takes its own clicks)
    top, name = _top_at(lua, *_center(lua, toggle))
    assert same(top, toggle), name
    # (through the world map's level pass each second too)
    for _ in range(3):
        lua.execute("AGPS_T = AGPS_T + 1.5")
        G.WorldMapTick()
        G.Update()
        top, name = _top_at(lua, *_center(lua, grip))
        assert same(top, grip), name


def test_dragging_the_grip_sizes_the_world_map_and_keeps_its_shape(hosted):
    """Kooki3z on #1299 (2026-12-10): "resize doesn't actually work though". Each step of the drag sized the window, its
    map's OnSizeChanged ran G.WorldMapChanged, and that put the saved size straight back: the window never changed.
    Mid-drag the saved size is left alone; at the mouse-up the new size is the saved one, and opening the map again
    puts it back."""
    lua, ns = hosted
    G, st = ns.GPS, ns.settings.gps
    grip = G.wmGrip
    wm = lua.eval("WorldMapFrame")
    lua.execute("""
      AGPS_CX, AGPS_DOWN = 500, true
      GetCursorPosition = function() return AGPS_CX, 300 end
      IsMouseButtonDown = function() return AGPS_DOWN end
    """)
    try:
        assert wm.GetWidth(wm) == 705
        grip._scripts.OnMouseDown(grip, "LeftButton")
        for cx in (550, 600):
            lua.execute(f"AGPS_CX = {cx}")
            grip._scripts.OnUpdate(grip, 0.016)
            w = 705 + cx - 500
            assert wm.GetWidth(wm) == pytest.approx(w) and wm.GetHeight(wm) == pytest.approx(w * 464 / 705), cx
            assert tuple(G.MapSize()) == (w - 5, round(w * 464 / 705) - 4)  # (ours at the map's new size)
        grip._scripts.OnMouseUp(grip, "LeftButton")
        assert list(st.worldMapSize.values()) == [805, round(805 * 464 / 705)]
        assert not G.WorldMapSizing()
        # (closed and opened again: the dragged size)
        lua.globals().ToggleWorldMap()
        lua.execute("WorldMapFrame._w, WorldMapFrame._h = 705, 464")
        lua.globals().ToggleWorldMap()
        assert G.WorldMapHosted() and wm.GetWidth(wm) == 805
        # (the button let go with no mouse-up on the grip: the drag ends there, the size kept)
        lua.execute("AGPS_CX = 500")
        grip._scripts.OnMouseDown(grip, "LeftButton")
        lua.execute("AGPS_CX = 450")
        grip._scripts.OnUpdate(grip, 0.016)
        lua.execute("AGPS_DOWN = false")
        grip._scripts.OnUpdate(grip, 0.016)
        assert not G.WorldMapSizing() and list(st.worldMapSize.values())[0] == 755
        # (the map closed mid-drag: ended too, never holding back the saved size after)
        lua.execute("AGPS_DOWN = true")
        grip._scripts.OnMouseDown(grip, "LeftButton")
        grip._scripts.OnHide(grip)
        assert not G.WorldMapSizing()
    finally:
        lua.execute("GetCursorPosition = function() return 0, 0 end IsMouseButtonDown = function() return false end")


def test_the_grip_shows_only_while_the_world_map_holds_ours_and_is_windowed(hosted):
    lua, ns = hosted
    G = ns.GPS
    grip = G.wmGrip
    assert grip._shown
    # (maximized: the game's own size, no grip)
    lua.execute("WorldMapFrame.IsMaximized = function() return true end")
    G.ApplySettings()
    assert not grip._shown
    lua.execute("WorldMapFrame.IsMaximized = nil")
    G.ApplySettings()
    assert grip._shown
    # (the OpenMap addon's own corner grips size that window: ours stands aside, never over them)
    lua.execute("""
      AGPS_CADDONS = C_AddOns
      C_AddOns = setmetatable({ IsAddOnLoaded = function(n) return n == "OpenMap" end }, { __index = AGPS_CADDONS })
    """)
    try:
        G.ApplySettings()
        assert not grip._shown
    finally:
        lua.execute("C_AddOns = AGPS_CADDONS AGPS_CADDONS = nil")
    G.ApplySettings()
    assert grip._shown
    # (the world map closed: gone with it)
    lua.globals().ToggleWorldMap()
    G.ApplySettings()
    assert not G.WorldMapHosted() and not grip._shown
