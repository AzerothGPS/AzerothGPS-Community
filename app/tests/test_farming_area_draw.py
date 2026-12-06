"""Drawing a farming area, end to end (players' report for 1.4.9: "the farming drawing feature doesn't work").

The whole way a player goes, through the addon as the game runs it (gameharness): the map menu, its Herbs, Ore and
Farming group, Draw a Farming Area, then the area drawn
- with the mouse: pressed on the map, dragged round the nodes (the frame's OnUpdate takes the pointer's spots), let go;
- with a controller: A at each corner (the crosshair, the map's middle), Y to finish; the pad's real default bindings;
and the loop's route worked out. In the GPS window and in the game's world map (`useWorldMap`), with the world and city
grids off and on. Only the player's own gathered nodes inside the area are visited (none outside it), round and round.
"""

import math

import pytest

pytest.importorskip("lupa.lua51")

from test_controller import PAD_STUBS  # noqa: E402
from test_world_map_host import SETUP as WM_SETUP  # noqa: E402

LASSO = (1, 0.82, 0)  # (GPSFrame's LASSO_COLOR)
# the player's own gathered nodes round the start: (dx, dy, name, kind); the last one well outside the area drawn
INSIDE = [(60, 40, "Peacebloom", "herb"), (-50, 70, "Silverleaf", "herb"), (30, -80, "Copper Vein", "ore"),
          (-70, -30, "Earthroot", "herb")]
OUTSIDE = (900, 900, "Tin Vein", "ore")


def _start(grids, world_map):
    from azerothgps.gameharness import start
    lua, ns = start()
    G, st = ns.GPS, ns.settings.gps
    if grids:
        st.cityGrid, st.worldGrid = True, True
        ns.WorldGrid.Set(True)
        ns.CityGrid.Set(True)
    ns.Router.SYNC_WALKS = True
    if world_map:
        lua.execute(WM_SETUP)
        st.shown, st.minimized = True, None
        st.useWorldMap = True
        G.ApplySettings()
        lua.globals().ToggleWorldMap()
        assert G.WorldMapHosted()
    st.layerHerbs, st.layerOre = True, True
    x, y, level = ns.Tutorial.Here()
    add = lua.eval("function(cont, x, y, name, kind) return AGPS_NS.Layers.AddNode(cont, x, y, name, kind) end")
    for dx, dy, name, kind in INSIDE + [OUTSIDE]:
        assert add(level, x + dx, y + dy, name, kind)
    _tick(lua, ns)
    return lua, ns


def _tick(lua, ns, dt=0.05):
    lua.execute(f"AGPS_T = AGPS_T + {dt}")
    ns.GPS.Update()


# The map menu's buttons, their drawer and flyouts as their own frames' OnUpdates move them.
def _menu_frames(lua, dt):
    lua.execute(f"""
      for _, k in ipairs({{ AGPS_NS.GPS.topLayer:GetChildren() }}) do
        local f = k:GetScript("OnUpdate")
        if f then f(k, {dt}) end
      end
    """)


def _click(lua, button, mouse="LeftButton"):
    lua.eval("function(b, m) b:GetScript('OnClick')(b, m) end")(button, mouse)


def _start_drawing(lua, ns):
    """Map menu > Herbs, Ore and Farming > Draw a Farming Area, each one clicked as shown."""
    G = ns.GPS
    _click(lua, G.mapButton)
    assert G.mapMenu.IsShown(G.mapMenu)
    # (the game runs a frame's OnShow as it's shown; the stand-in doesn't: its hooks, the drawer's layout)
    lua.eval("function(m) local f = m:GetScript('OnShow') if f then f(m) end end")(G.mapMenu)
    _menu_frames(lua, 1)  # (the drawer open)
    gather = G.groupOf["gather"]
    assert gather.button.IsShown(gather.button), "the Herbs, Ore and Farming button isn't in the open map menu"
    farm = next(m for m in gather.members.values() if m.id == "farm")
    if not farm.button.IsShown(farm.button):  # (still out from the last time: the stand-in runs no OnHide)
        _click(lua, gather.button)
        _menu_frames(lua, 0.01)
    assert farm.button.IsShown(farm.button), "Draw a Farming Area isn't in the group's flyout"
    _click(lua, farm.button)
    assert G.drawMode and G.drawKind == "farm"
    assert G.drawHint.IsShown(G.drawHint)
    assert not G.mapMenu.IsShown(G.mapMenu)


def _lasso_drawn(lua):
    return lua.eval("""function()
      local p, n = AGPS_NS.GPS.DrawnSegs()
      local k = 0
      for i = 1, n do
        local c = p[i][5]
        if type(c) == "table" and c[1] == 1 and c[2] == 0.82 and c[3] == 0 then k = k + 1 end
      end
      return k
    end""")()


def _draw_with_mouse(lua, ns, radius_yd=150):
    """Pressed on the map, dragged once round the start `radius_yd` out, let go."""
    G = ns.GPS
    f = lua.eval("AzerothGPSFrame")
    c = G.Canvas()
    cx, cy = lua.eval("function(c) return c:GetCenter() end")(c)
    sc = lua.eval("function(c) return c:GetEffectiveScale() end")(c)
    view = G.view
    r = radius_yd * view.s  # (UI units)
    cursor = lua.eval("function(a, b) GetCursorPosition = function() return a, b end end")
    update = lua.eval("function(f, dt) f:GetScript('OnUpdate')(f, dt) end")
    cursor((cx + r) * sc, cy * sc)
    f._scripts.OnMouseDown(f, "LeftButton")
    assert G.lasso and not G.lasso.pad
    for i in range(37):
        a = i * 2 * math.pi / 36
        cursor((cx + r * math.cos(a)) * sc, (cy + r * math.sin(a)) * sc)
        lua.execute("AGPS_T = AGPS_T + 0.05")
        update(f, 0.05)
    assert len(list(G.lasso.pts.values())) >= 2 * 30  # (the pointer's spots as it went round)
    assert _lasso_drawn(lua) > 20  # (and the stroke drawn on the map as it's drawn)
    f._scripts.OnMouseUp(f, "LeftButton")


def _pad(lua, ns):
    lua.execute(PAD_STUBS)
    ns.db.padOffered = True
    ns.settings.gps.padControl = True
    ns.Pad.used = True
    _tick(lua, ns)
    assert ns.Pad.Apply()


def _tap(lua, key):
    press = lua.eval("AGPS_PRESS")
    assert press(key, True), key
    press(key, False)


def _draw_with_pad(lua, ns, radius_yd=150):
    """A at four corners round the start (the map looked at there: the crosshair), then Y."""
    G = ns.GPS
    x, y, level = ns.Tutorial.Here()
    for dx, dy in [(radius_yd, radius_yd), (radius_yd, -radius_yd), (-radius_yd, -radius_yd), (-radius_yd, radius_yd)]:
        G.LookAt(level, x + dx, y + dy)
        _tick(lua, ns)
        _tap(lua, "PAD1")  # A: a corner at the crosshair
    assert G.lasso and G.lasso.pad and len(list(G.lasso.pts.values())) == 8
    assert _lasso_drawn(lua) >= 3
    _tap(lua, "PAD4")  # Y: done


def _check_loop(lua, ns):
    """The loop: the nodes inside and none outside, round and round, its route worked out."""
    G, N = ns.GPS, ns.Nav
    assert not G.drawMode and not G.lasso
    names = sorted(str(d.name) for d in N.stops.values())
    assert names == sorted(n[2] for n in INSIDE), names
    assert N.loop
    for _ in range(40):
        _tick(lua, ns, 0.5)
        if N.route and not N.route.pending:
            break
    assert N.route and not N.route.pending and N.route.parts and len(list(N.route.parts.values())) > 0


@pytest.mark.parametrize("world_map", [False, True], ids=["window", "world-map"])
@pytest.mark.parametrize("grids", [False, True], ids=["grids-off", "grids-on"])
def test_a_farming_area_drawn_with_the_mouse_routes_a_loop(grids, world_map):
    lua, ns = _start(grids, world_map)
    _start_drawing(lua, ns)
    _draw_with_mouse(lua, ns)
    _check_loop(lua, ns)


@pytest.mark.parametrize("world_map", [False, True], ids=["window", "world-map"])
@pytest.mark.parametrize("grids", [False, True], ids=["grids-off", "grids-on"])
def test_a_farming_area_drawn_with_the_pad_routes_a_loop(grids, world_map):
    lua, ns = _start(grids, world_map)
    _pad(lua, ns)
    _start_drawing(lua, ns)
    _draw_with_pad(lua, ns)
    _check_loop(lua, ns)


def test_a_click_without_a_drag_leaves_the_route_alone():
    """Too short to be an area: nothing routed, the route as it was."""
    lua, ns = _start(False, False)
    _start_drawing(lua, ns)
    G = ns.GPS
    f = lua.eval("AzerothGPSFrame")
    f._scripts.OnMouseDown(f, "LeftButton")
    f._scripts.OnMouseUp(f, "LeftButton")
    assert not G.drawMode and len(list(ns.Nav.stops.values())) == 0


AVAILABLE_HIDES = ("No herbs or ore you can gather in that area. Turn off Available in Find Herbs and Ore to include all of "
                   "them.")


def _prints(lua):
    lua.execute("AGPS_PRINTS = {} AGPS_NS.Print = function(m) AGPS_PRINTS[#AGPS_PRINTS + 1] = tostring(m) end")
    return lambda: [str(m) for m in lua.eval("AGPS_PRINTS").values()]


def test_available_hiding_every_node_in_the_area_says_so():
    """Available on (Find Herbs and Ore) and a character with neither skill: nodes in the area, none gatherable. Said
    plainly, not "no known nodes" (read as the drawing broken, players' report for 1.4.9); no route."""
    lua, ns = _start(False, False)
    ns.Layers.SetAvailableOnly(True)
    assert not ns.Layers.CanGather("Peacebloom", "herb")  # (the stand-in's character: no Herbalism, no Mining)
    said = _prints(lua)
    _start_drawing(lua, ns)
    _draw_with_mouse(lua, ns)
    assert said() == [AVAILABLE_HIDES]
    assert not ns.GPS.drawMode and len(list(ns.Nav.stops.values())) == 0
    # (Available off again: the same area routes them all)
    ns.Layers.SetAvailableOnly(False)
    _start_drawing(lua, ns)
    _draw_with_mouse(lua, ns)
    _check_loop(lua, ns)


@pytest.mark.parametrize("available", [False, True], ids=["available-off", "available-on"])
def test_an_area_with_no_nodes_at_all_still_says_none_are_known(available):
    lua, ns = _start(False, False)
    ns.Layers.SetAvailableOnly(available)
    x, y, level = ns.Tutorial.Here()
    ns.GPS.LookAt(level, x + 2000, y + 2000)  # (empty ground: no node within the area drawn there)
    _tick(lua, ns)
    said = _prints(lua)
    _start_drawing(lua, ns)
    _draw_with_mouse(lua, ns, 100)
    assert len(said()) == 1 and said()[0].startswith("no known herb or ore nodes in that area.")
    assert len(list(ns.Nav.stops.values())) == 0


def test_the_new_message_is_in_every_language():
    from pathlib import Path
    loc = Path(__file__).resolve().parents[2] / "addon" / "AzerothGPS" / "Locales"
    for code in ("deDE", "esES", "esMX", "frFR", "itIT", "koKR", "ptBR", "ruRU", "zhCN", "zhTW"):
        assert f'L["{AVAILABLE_HIDES}"] = "' in (loc / f"{code}.lua").read_text(encoding="utf-8"), code


def test_right_click_cancels_the_drawing():
    lua, ns = _start(False, False)
    _start_drawing(lua, ns)
    G = ns.GPS
    f = lua.eval("AzerothGPSFrame")
    f._scripts.OnMouseDown(f, "RightButton")
    assert not G.drawMode and not G.lasso and len(list(ns.Nav.stops.values())) == 0
