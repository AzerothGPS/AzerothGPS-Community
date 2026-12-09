"""No-go areas drawn on the map (1.4.10, Track C item 17; NoGo.lua).

"Let players paint an area for routes to avoid, not only a line." Through the whole addon as the game runs it
(gameharness): the map menu's Draw a No-Go Area, a loop dragged with the mouse or a controller's corners, and then
- the route that went through the place goes round it (its outline a closed wall: walks, roads, the world grid);
- a stop inside, or the player inside, lifts the area for that route (else there'd be no way in or out);
- right-click on its edge (a controller's X with the crosshair in it) asks, and Remove takes it away: the route as before;
- kept account-wide over a /reload (ns.db.noGo), drawn on the map, in the GPS window and in the game's world map;
- Options > Routing's Avoid my no-go areas off: kept and drawn, not avoided; its map menu flyout has that option.
"""

import math

import pytest

pytest.importorskip("lupa.lua51")

from test_controller import PAD_STUBS  # noqa: E402
from test_farming_area_draw import _click, _menu_frames, _tap  # noqa: E402
from test_flight_reload import DUMP  # noqa: E402
from test_world_map_host import SETUP as WM_SETUP  # noqa: E402

STOP_DX = 400  # (the stop: this far east of the start, Brill; the route between them runs about along y)
BOX = 60  # (the area's half size, round the route's middle)


def _start(grids=False, world_map=False, saved=None):
    from azerothgps.gameharness import start
    lua, ns = start(saved=saved)
    G, st = ns.GPS, ns.settings.gps
    st.cityGrid, st.worldGrid = bool(grids), bool(grids)
    ns.WorldGrid.Set(bool(grids))
    ns.CityGrid.Set(bool(grids))
    ns.Router.SYNC_WALKS = True
    if world_map:
        lua.execute(WM_SETUP)
        st.shown, st.minimized = True, None
        st.useWorldMap = True
        G.ApplySettings()
        lua.globals().ToggleWorldMap()
        assert G.WorldMapHosted()
    _tick(lua, ns)
    return lua, ns


def _tick(lua, ns, dt=0.05):
    lua.execute(f"AGPS_T = AGPS_T + {dt}")
    ns.GPS.Update()


def _settle(lua, ns):
    for _ in range(80):
        _tick(lua, ns, 0.5)
        if ns.Nav.route and not ns.Nav.route.pending:
            return ns.Nav.route
    raise AssertionError("the route wasn't worked out")


def _stop_at(lua, ns, x, y):
    _, _, level = ns.Tutorial.Here()
    lua.eval("function(c, x, y) return AGPS_NS.Nav.SetStops({ { cont = c, x = x, y = y, name = 'T' } }) end")(level, x, y)


def _route_pts(ns):
    out = []
    for p in ns.Nav.route.parts.values():
        v = list(p.pts.values())
        out += [(v[i], v[i + 1]) for i in range(0, len(v) - 1, 2)]
    return out


def _samples(pts, step=2.0):
    """Points every `step` yards along the route's lines (a line across the area, its ends outside, is caught)."""
    out = []
    for (ax, ay), (bx, by) in zip(pts, pts[1:]):
        n = max(1, int(math.hypot(bx - ax, by - ay) / step))
        out += [(ax + (bx - ax) * k / n, ay + (by - ay) * k / n) for k in range(n + 1)]
    return out


def _inside(box, pts):
    x1, y1, x2, y2 = box
    return [p for p in _samples(pts) if x1 < p[0] < x2 and y1 < p[1] < y2]


def _route_and_box(lua, ns):
    """The route east from the start, and a box round its middle point the route goes through."""
    x, y, level = ns.Tutorial.Here()
    _stop_at(lua, ns, x + STOP_DX, y)
    _settle(lua, ns)
    pts = _route_pts(ns)
    s = _samples(pts)
    mx, my = s[len(s) // 2]
    box = (mx - BOX, my - BOX, mx + BOX, my + BOX)
    assert _inside(box, pts), "the route doesn't go through the box to begin with"
    return box, pts


def _add(lua, ns, box):
    _, _, level = ns.Tutorial.Here()
    x1, y1, x2, y2 = box
    return lua.eval("function(c, x1, y1, x2, y2) return AGPS_NS.NoGo.Add(c, { x1, y1, x2, y1, x2, y2, x1, y2 }) end")(
        level, x1, y1, x2, y2)


def _menu_button(lua, ns):
    """The map menu opened and its Draw a No-Go Area button, shown."""
    G = ns.GPS
    _click(lua, G.mapButton)
    assert G.mapMenu.IsShown(G.mapMenu)
    lua.eval("function(m) local f = m:GetScript('OnShow') if f then f(m) end end")(G.mapMenu)
    _menu_frames(lua, 1)
    # (in Map Layers' Route flyout, Kooki3z 2026-12-08: was in Herbs, Ore and Farming; not in that group any more)
    assert "nogo" not in [str(m.id) for m in G.groupOf["gather"].members.values()]
    layers = G.groupOf["mapLayers"]
    assert layers.button.IsShown(layers.button), "the Map Layers button isn't in the open map menu"
    route = G.QuickById("layers_route")
    assert "nogo" in [str(x) for x in route.subMembers.values()]
    if not route.button.IsShown(route.button):
        _click(lua, layers.button)
        _menu_frames(lua, 0.01)
    assert route.button.IsShown(route.button), "Map Layers' Route isn't in its flyout"
    t = G.QuickById("nogo")
    if not t.button.IsShown(t.button):
        _click(lua, route.button)
        _menu_frames(lua, 0.01)
    assert t.button.IsShown(t.button), "Draw a No-Go Area isn't in Route's flyout"
    # (a controller's focus goes along them: Pad.lua)
    assert lua.eval("function(b) for _, x in ipairs(AGPS_NS.GPS.SubButtons()) do if x == b then return true end end return false end")(t.button)
    return t.button


def _start_drawing(lua, ns):
    _click(lua, _menu_button(lua, ns))
    G = ns.GPS
    assert G.drawMode and G.drawKind == "nogo"
    assert "avoid" in str(G.drawHint.GetText(G.drawHint))


def _view_world(lua, ns, wx, wy):
    """The UI spot (round the canvas' middle) of world (wx, wy), as the map shows it."""
    G = ns.GPS
    v = G.view
    dx, dy = lua.eval("function(a, b, c, d) return AGPS_NS.Geo.ScreenOffset(a, b, c, d) end")(v.x, v.y, wx, wy)
    return lua.eval("function(a, b, r) return AGPS_NS.Geo.Rotate(a, b, r) end")(dx * v.s, dy * v.s, v.rot or 0)


def _draw_box_with_mouse(lua, ns, box):
    """Pressed on the map at the box's corner, dragged round it, let go."""
    G = ns.GPS
    x1, y1, x2, y2 = box
    G.LookAt(ns.Tutorial.Here()[2], (x1 + x2) / 2, (y1 + y2) / 2)
    _tick(lua, ns)
    f = lua.eval("AzerothGPSFrame")
    c = G.Canvas()
    cx, cy = lua.eval("function(c) return c:GetCenter() end")(c)
    sc = lua.eval("function(c) return c:GetEffectiveScale() end")(c)
    cursor = lua.eval("function(a, b) GetCursorPosition = function() return a, b end end")
    update = lua.eval("function(f, dt) f:GetScript('OnUpdate')(f, dt) end")
    corners = [(x1, y1), (x2, y1), (x2, y2), (x1, y2), (x1, y1)]
    first = True
    for (ax, ay), (bx, by) in zip(corners, corners[1:]):
        for k in range(10):
            wx, wy = ax + (bx - ax) * k / 10, ay + (by - ay) * k / 10
            ux, uy = _view_world(lua, ns, wx, wy)
            cursor((cx + ux) * sc, (cy + uy) * sc)
            if first:
                f._scripts.OnMouseDown(f, "LeftButton")
                assert G.lasso
                first = False
            lua.execute("AGPS_T = AGPS_T + 0.05")
            update(f, 0.05)
    f._scripts.OnMouseUp(f, "LeftButton")
    assert not G.drawMode


def _nogo_segs(lua):
    return lua.eval("""function()
      local p, n = AGPS_NS.GPS.DrawnSegs()
      local c0 = AGPS_NS.GPS.NOGO_COLOR
      local k = 0
      for i = 1, n do
        if p[i][5] == c0 then k = k + 1 end
      end
      return k
    end""")()


@pytest.mark.parametrize("world_map", [False, True], ids=["window", "world-map"])
@pytest.mark.parametrize("grids", [False, True], ids=["grids-off", "grids-on"])
def test_an_area_drawn_with_the_mouse_keeps_the_route_out_and_removing_it_restores_it(grids, world_map):
    lua, ns = _start(grids, world_map)
    box, before = _route_and_box(lua, ns)
    _start_drawing(lua, ns)
    _draw_box_with_mouse(lua, ns, box)
    areas = list(ns.db.noGo.values())
    assert len(areas) == 1 and ns.NoGo.Active(areas[0])
    pts = _route_pts(_settle(lua, ns) and ns)
    assert not _inside(box, pts), "the route still goes through the no-go area"
    assert pts[-1] == before[-1]  # (the same stop, reached round it)
    # drawn on the map (its outline and hatching)
    ns.GPS.Redraw()
    _tick(lua, ns)
    assert _nogo_segs(lua) >= 4
    # right-click on its edge: asked, Remove: gone, the route through the place again
    x1, y1, x2, y2 = box
    ux, uy = _view_world(lua, ns, x1, (y1 + y2) / 2)
    lua.eval("function(x, y) AGPS_NS.GPS.CursorSpot = function() return x, y end end")(ux, uy)
    assert ns.GPS.NoGoClick()
    ask = lua.eval("AGPS_NS.GPS.askBox")
    assert ask and ask.IsShown(ask)
    lua.eval("function(f) f.yes:GetScript('OnClick')(f.yes, 'LeftButton') end")(ask)
    assert len(list(ns.db.noGo.values())) == 0
    assert _inside(box, _route_pts(_settle(lua, ns) and ns))


@pytest.mark.parametrize("world_map", [False, True], ids=["window", "world-map"])
def test_an_area_drawn_with_a_controller_and_removed_with_x(world_map):
    lua, ns = _start(False, world_map)
    box, _ = _route_and_box(lua, ns)
    lua.execute(PAD_STUBS)
    ns.db.padOffered = True
    ns.settings.gps.padControl = True
    ns.Pad.used = True
    _tick(lua, ns)
    assert ns.Pad.Apply()
    _start_drawing(lua, ns)
    G = ns.GPS
    assert "crosshair" in str(G.drawHint.GetText(G.drawHint))
    _, _, level = ns.Tutorial.Here()
    x1, y1, x2, y2 = box
    for wx, wy in [(x1, y1), (x2, y1), (x2, y2), (x1, y2)]:
        G.LookAt(level, wx, wy)
        _tick(lua, ns)
        _tap(lua, "PAD1")  # A: a corner at the crosshair
    _tap(lua, "PAD4")  # Y: done
    assert not G.drawMode and len(list(ns.db.noGo.values())) == 1
    assert not _inside(box, _route_pts(_settle(lua, ns) and ns))
    # X with the crosshair in it: the question, A takes it
    G.LookAt(level, (x1 + x2) / 2, (y1 + y2) / 2)
    G.Redraw()
    _tick(lua, ns)
    _tap(lua, "PAD3")
    ask = lua.eval("AGPS_NS.GPS.askBox")
    assert ask and ask.IsShown(ask)
    _tap(lua, "PAD1")
    assert len(list(ns.db.noGo.values())) == 0


@pytest.mark.parametrize("grids", [False, True], ids=["grids-off", "grids-on"])
def test_a_stop_inside_is_still_reached_and_the_area_is_back_for_the_next(grids):
    lua, ns = _start(grids)
    box, _ = _route_and_box(lua, ns)
    a = _add(lua, ns, box)
    assert ns.NoGo.Active(a)
    x1, y1, x2, y2 = box
    mx, my = (x1 + x2) / 2, (y1 + y2) / 2
    _stop_at(lua, ns, mx, my)
    assert not ns.NoGo.Active(a), "a stop inside: the area lifted for that route"
    r = _settle(lua, ns)
    assert not r.noWay
    end = _route_pts(ns)[-1]
    assert math.hypot(end[0] - mx, end[1] - my) < 3
    # a stop elsewhere: avoided again
    x, y, _ = ns.Tutorial.Here()
    _stop_at(lua, ns, x + STOP_DX, y)
    assert ns.NoGo.Active(a)
    assert not _inside(box, _route_pts(_settle(lua, ns) and ns))


def test_the_player_inside_lifts_it_till_well_out():
    lua, ns = _start()
    box, _ = _route_and_box(lua, ns)
    a = _add(lua, ns, box)
    assert ns.NoGo.Active(a)
    x1, y1, x2, y2 = box
    _, _, level = ns.Tutorial.Here()
    lua.execute(f"AGPS_POS = {{ {(x1 + x2) / 2}, {(y1 + y2) / 2}, {level} }}")
    _tick(lua, ns, 1)
    assert not ns.NoGo.Active(a) and ns.NoGo.lifted[a]
    # just out (inside RELIFT_YD): still lifted; well out: avoided again
    lua.execute(f"AGPS_POS = {{ {x2 + ns.NoGo.LIFT_YD + 5}, {(y1 + y2) / 2}, {level} }}")
    _tick(lua, ns, 1)
    assert not ns.NoGo.Active(a)
    lua.execute(f"AGPS_POS = {{ {x2 + ns.NoGo.RELIFT_YD + 30}, {(y1 + y2) / 2}, {level} }}")
    _tick(lua, ns, 1)
    assert ns.NoGo.Active(a)


def test_kept_over_a_reload_and_the_option_off_keeps_but_doesnt_avoid():
    lua, ns = _start()
    box, _ = _route_and_box(lua, ns)
    _add(lua, ns, box)
    saved = lua.execute(DUMP)()
    lua2, ns2 = _start(saved=saved)
    areas = list(ns2.db.noGo.values())
    assert len(areas) == 1
    box2, _ = box, None
    x, y, _ = ns2.Tutorial.Here()
    _stop_at(lua2, ns2, x + STOP_DX, y)
    assert not _inside(box2, _route_pts(_settle(lua2, ns2) and ns2))
    # Options > Routing's Avoid my no-go areas off: kept and drawn, the route through again
    ns2.Options.Show()
    keys = [str(c.key) for c in ns2.Options.settingControls.values()]
    assert keys.count("avoidNoGo") == 1
    assert str(ns2.Options.NEW_TAGS.avoidNoGo) == "1.4.10"
    ns2.settings.gps.avoidNoGo = False
    ns2.NoGo.Changed()
    assert not ns2.NoGo.Active(areas[0]) and len(list(ns2.db.noGo.values())) == 1
    assert _inside(box2, _route_pts(_settle(lua2, ns2) and ns2))


def test_remove_all_is_asked_first_and_the_flyout_has_the_option():
    lua, ns = _start()
    box, _ = _route_and_box(lua, ns)
    _add(lua, ns, box)
    x1, y1, x2, y2 = box
    _add(lua, ns, (x1 - 300, y1 - 300, x1 - 200, y1 - 200))
    assert len(list(ns.db.noGo.values())) == 2
    assert ns.NoGo.AskClear()
    ask = lua.eval("AGPS_NS.GPS.askBox")
    assert ask and ask.IsShown(ask) and "2" in str(ask.text.GetText(ask.text))
    lua.eval("function(f) f.yes:GetScript('OnClick')(f.yes, 'LeftButton') end")(ask)
    assert len(list(ns.db.noGo.values())) == 0
    assert str(ns.GPS.FlyoutFor("nogo")) == "nogo"
    assert [str(k) for k in ns.GPS.MENU_FLYOUTS.nogo["keys"].values()] == ["avoidNoGo"]


def test_too_small_too_big_too_many_and_thinned():
    lua, ns = _start()
    _, _, level = ns.Tutorial.Here()
    NG = ns.NoGo
    add = lua.eval("function(c, pts) return AGPS_NS.NoGo.Add(c, pts) end")
    tbl = lua.eval("function(...) return { ... } end")
    assert add(level, tbl(0, 0, 3, 0, 3, 3)) is None  # (too small)
    assert add(level, tbl(0, 0, 5000, 0, 5000, 5000)) is None  # (too big)
    # a long drawn loop thinned to MAX_POINTS
    pts = []
    for k in range(400):
        a = 2 * math.pi * k / 400
        pts += [1000 + 200 * math.cos(a), 1000 + 200 * math.sin(a)]
    a = add(level, tbl(*pts))
    assert a and len(list(a.pts.values())) // 2 <= NG.MAX_POINTS
    for i in range(NG.MAX_AREAS - 1):
        assert add(level, tbl(i * 50, 3000, i * 50 + 20, 3000, i * 50 + 20, 3020))
    assert add(level, tbl(0, 4000, 30, 4000, 30, 4030)) is None  # (MAX_AREAS)
    assert len(list(ns.db.noGo.values())) == NG.MAX_AREAS
