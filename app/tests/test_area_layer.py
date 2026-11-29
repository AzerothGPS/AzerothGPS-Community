"""The route over the enemy and elite areas (Kooki3z 2026-11-28 for 1.4.3, a jump's coil inside a gold elite area: "when
a jump overlaps enemy circles like this its not clickable, need to have the route lines on top of the elite and enemy
faction areas"). The areas' fill is on the route's layer's BACKGROUND, the route's lines and coils on its OVERLAY, in
every map mode; the areas' circles, frames over that layer, took the hover for their tooltip, so the jump showed theirs
and not its own. They take no mouse now: at a jump inside an area the jump's tooltip and right-click menu, away from
the route the area's "Elite enemies (level 33-36): avoided" (G.EnemyAreaHover)."""

import pytest

from test_world_map_host import SETUP as WM_SETUP

RFD = (-4498.0, -2241.0)  # (among the Razorfen Downs elites, 33-36: test_elite_areas)

# (the draw layer each texture and line is made on, and the mouse as the game's: a button takes it unless told not to, a
# frame only when told to)
PRE = """
  local made = NewWidget
  local function Layered(kind)
    return function(s, name, layer, _, sub)
      local w = NewWidget(kind, name, s)
      w._layer, w._sub = layer, sub
      return w
    end
  end
  NewWidget = function(...)
    local w = made(...)
    w.CreateTexture, w.CreateLine = Layered("Texture"), Layered("Line")
    w.EnableMouse = function(s, on) s._click, s._motion = on and true or false, on and true or false end
    w.SetMouseClickEnabled = function(s, on) s._click = on and true or false end
    w.SetMouseMotionEnabled = function(s, on) s._motion = on and true or false end
    w.IsMouseEnabled = function(s)
      local def = s._kind == "Button" or s._kind == "CheckButton"
      local c, m = s._click, s._motion
      if c == nil then c = def end
      if m == nil then m = def end
      return c or m
    end
    return w
  end
"""

RANK = {"BACKGROUND": 1, "BORDER": 2, "ARTWORK": 3, "OVERLAY": 4, "HIGHLIGHT": 5}


@pytest.fixture(scope="module")
def game():
    pytest.importorskip("lupa.lua51")
    from azerothgps.gameharness import start
    lua, ns = start(pre=PRE)
    ns.Nav.FUN = False
    return lua, ns


@pytest.fixture
def jump_in_elites(game):
    """A Horde player of 45 at Razorfen Downs (its elites avoided), a route across the area with a jump in its middle."""
    lua, ns = game
    st, N, R = ns.settings.gps, ns.Nav, ns.Router
    was = {k: st[k] for k in ("showAvoided", "avoidElites", "eliteOffset", "extraWindow", "useWorldMap", "shown",
                              "minimized")}
    lua.execute("AGPS_AL = { UnitFactionGroup, AGPS_POS, AGPS_LEVEL, AGPS_NS.Nav.Route, GetCursorPosition }")
    saved_faction = ns.CharDB().faction
    lua.execute("UnitFactionGroup = function() return 'Horde' end AGPS_LEVEL = 45")
    ns.CharDB().faction = "Horde"
    st.showAvoided, st.avoidElites, st.eliteOffset, st.shown, st.minimized = True, None, None, True, None
    x, y = RFD
    lua.execute(f"AGPS_POS = {{ {x}, {y}, 1 }}")
    # (the area's circle at the player: the route east across its middle, the jump at its center)
    spot = None
    for a in ns.EliteAreas[1].values():
        c = a[4]
        for k in range(1, len(c) + 1, 3):
            if a[1] == 33 and a[2] == 36 and abs(c[k] - x) < 60 and abs(c[k + 1] - y) < 60:
                spot = (c[k], c[k + 1])
                break
        if spot:
            break
    assert spot is not None
    cx, cy = spot
    pts = [cx - 40, cy, cx - 6, cy, cx + 6, cy, cx + 40, cy]
    lua.execute(f"""
      local part = {{ cont = 1, stop = 1, pts = {{ {", ".join(map(str, pts))} }}, kinds = {{ 1, {R.KIND_JUMP}, 1 }} }}
      AGPS_AL_ROUTE = {{ parts = {{ part }}, length = 80 }}
      AGPS_NS.Nav.Route = function() return AGPS_AL_ROUTE end
    """)
    N.SetStops(lua.eval(f"{{ {{ x = {cx + 40}, y = {cy}, cont = 1, name = 'Past the elites' }} }}"), False)
    yield lua, ns
    lua.execute("""
      UnitFactionGroup, AGPS_POS, AGPS_LEVEL, AGPS_NS.Nav.Route, GetCursorPosition =
        AGPS_AL[1], AGPS_AL[2], AGPS_AL[3], AGPS_AL[4], AGPS_AL[5]
      if WorldMapFrame then WorldMapFrame:Hide() end
      ToggleWorldMap = nil
    """)
    N.Clear()
    N.route = None
    ns.CharDB().faction = saved_faction
    for k, v in was.items():
        st[k] = v
    ns.GPS.WorldMapChanged()
    ns.GPS.ApplySettings()
    R.Reset()


def _draw(lua, M):
    lua.execute("AGPS_T = AGPS_T + 5")
    M.Redraw()
    M.Update()


def _route_over_areas(lua, M):
    """The jump's coil and the route's lines on the route's layer's OVERLAY, the areas' fill on its BACKGROUND (the same
    frame, so the same frame level: the draw layer orders them); the areas' circles take no mouse."""
    assert M.jumpSegN > 0, "no jump drawn"
    assert M.eliteStripN > 0, "no elite area drawn"
    layer = M.lineLayer
    is_ = lua.eval("rawequal")
    strips = [M.eliteStrips[i] for i in range(1, M.eliteStripN + 1)]
    strips += [M.avoidedStrips[i] for i in range(1, M.avoidedStripN + 1)]
    lines = [w for w in lua.eval("AGPS_WIDGETS").values()
             if w._kind == "Line" and w._shown and is_(w._parent, layer)]
    assert lines, "no route lines"
    for t in strips:
        assert is_(t._parent, layer) and t._layer == "BACKGROUND"
    top_area = max(RANK[t._layer] * 100 + (t._sub or 0) for t in strips)
    for ln in lines:
        assert RANK[ln._layer or "OVERLAY"] * 100 + (ln._sub or 0) > top_area, (ln._layer, ln._sub)
    for i in range(1, M.avoidedUsed + 1):
        f = M.avoidedPool[i]
        assert not f.IsMouseEnabled(f), "an area's circle takes the mouse"


GEOMETRY = """
  return function(M, x, y)
    -- (the cursor at (x, y) round the marks' layer's middle; each area circle's frame where it was put)
    local lx, ly = M.markLayer:GetCenter()
    GetCursorPosition = function() return lx + x, ly + y end
    local cv = M.Canvas()
    cv.IsMouseOver = function() return true end
    for i = 1, M.avoidedUsed do
      local f = M.avoidedPool[i]
      local p = f._pt
      f.GetCenter = function() return lx + p[4], ly + p[5] end
      f.GetWidth = function() return f._w end
      f.IsMouseOver = function()
        return math.abs(x - p[4]) <= f._w / 2 and math.abs(y - p[5]) <= f._h / 2
      end
    end
    GameTooltip:Hide()
    GameTooltip._owner, GameTooltip._text = nil, nil
  end
"""


def _hover(M):
    for _ in range(2):
        M.AreaTooltip(1)
        M.SwimHover(1)
        M.JumpHover(1)
        M.EnemyAreaHover(1)


def _jump_wins_the_mouse(lua, M):
    """At the jump's middle (inside the elite area): no frame of the area's takes the mouse there, the map's own frame
    has it: hovered, the jump's tooltip; right-clicked, its menu. Away from the route in the area: the area's tooltip."""
    sg = M.jumpSegs[1]
    jx, jy = (sg[1] + sg[3]) / 2, (sg[2] + sg[4]) / 2
    place = lua.execute(GEOMETRY)
    place(M, jx, jy)
    z = M.AvoidedAt()
    assert z is not None and z.agpsElite, "the jump isn't inside the elite area"
    # (the topmost mouse-taking frame at the jump: none of the area's, so the map's frame, which hit-tests the route)
    takers = [M.avoidedPool[i] for i in range(1, M.avoidedUsed + 1)
              if M.avoidedPool[i].IsMouseOver(M.avoidedPool[i]) and M.avoidedPool[i].IsMouseEnabled(M.avoidedPool[i])]
    assert takers == []
    _hover(M)
    tip = lua.eval("GameTooltip")
    assert tip._shown and str(tip._text) == "Jump across", tip._text
    assert lua.eval("rawequal")(tip._owner, M.Frame())
    f = M.Frame()
    f._scripts.OnMouseDown(f, "RightButton")
    assert M.jumpAsk is not None and M.jumpAsk._shown, "the jump's right-click menu didn't open"
    M.jumpAsk.Hide(M.jumpAsk)
    # (in the area, off the route: its own tooltip, as before)
    r = z._w / 2
    place(M, z._pt[4], z._pt[5] + r * 0.6)
    if M.JumpAtCursor():  # (the circle's top half on the route's coil: its bottom half then)
        place(M, z._pt[4], z._pt[5] - r * 0.6)
    assert not M.JumpAtCursor()
    _hover(M)
    assert tip._shown and str(tip._text).startswith("Elite enemies (level "), tip._text
    # (and back on the jump: the jump's again)
    place(M, jx, jy)
    _hover(M)
    assert str(tip._text) == "Jump across", tip._text
    place(M, 5000, 5000)  # (off everything: nothing of ours left up)
    _hover(M)
    assert not tip._shown


def test_the_jump_is_over_the_elite_area_in_the_gps_window(jump_in_elites):
    lua, ns = jump_in_elites
    G = ns.GPS
    _draw(lua, G)
    _route_over_areas(lua, G)
    _jump_wins_the_mouse(lua, G)


def test_the_jump_is_over_the_elite_area_in_the_extra_window(jump_in_elites):
    lua, ns = jump_in_elites
    ns.settings.gps.extraWindow = True
    ns.GPS.ApplySettings()
    e = ns.extraMap
    assert e is not None
    _draw(lua, e)
    _route_over_areas(lua, e)
    _jump_wins_the_mouse(lua, e)


def test_the_jump_is_over_the_elite_area_in_the_world_map_and_with_no_map(jump_in_elites):
    lua, ns = jump_in_elites
    G, st = ns.GPS, ns.settings.gps
    lua.execute(WM_SETUP)
    style = st.style
    st.useWorldMap = True
    G.ApplySettings()
    lua.globals().ToggleWorldMap()
    assert G.WorldMapHosted()
    _draw(lua, G)
    _route_over_areas(lua, G)
    _jump_wins_the_mouse(lua, G)
    # (No Map: only on the world map)
    assert G.SetStyle("none")
    try:
        assert G.NoMapOn()
        _draw(lua, G)
        _route_over_areas(lua, G)
        _jump_wins_the_mouse(lua, G)
    finally:
        st.style = style
        G.ApplySettings()


def test_the_route_is_over_the_elite_area_on_the_center_map(jump_in_elites):
    """The center map takes no mouse at all: the route drawn over the areas there too."""
    lua, ns = jump_in_elites
    lua.execute("AzerothGPS_CenterMap('down')")
    try:
        c = ns.centerMap
        _draw(lua, c)
        _route_over_areas(lua, c)
    finally:
        lua.execute("AzerothGPS_CenterMap('up')")
