"""A farming loop through a whole zone's nodes, no area drawn (1.4.9; GPSFrame's G.FarmWholeZone).

Kooki3z 2026-12-06: "for farming route drawing tool, add right or shift right click to auto route all nodes in zone based
on filter set". Through the whole addon as the game runs it (gameharness):
- right-click (or Shift+right-click) on Draw a Farming Area in the map menu;
- Shift+right-click on the map while drawing (a plain right-click still cancels);
- a controller's X on the button in the map menu's focus (its right-click, Pad.MenuRun);
each a loop through every node in the zone that Find Herbs and Ore shows (its names picked, Available), none of another
zone's, its route worked out. In the GPS window and the game's world map, grids off and on. Over MAX_LOOP_STOPS: the
nearest that many, said as "the nearest N of M".
"""

import pytest

pytest.importorskip("lupa.lua51")

from test_farming_area_draw import (AVAILABLE_HIDES, INSIDE, OUTSIDE, _click, _menu_frames, _pad, _prints,  # noqa: E402
                                    _start, _start_drawing, _tap, _tick)

SAME_ZONE_FAR = ("Mageroyal", "herb")  # (well away from the start, the same zone: no area drawn round it)
OTHER_ZONE = ("Tin Vein", "ore")  # (over the zone's edge: never in the loop)


def _zone_at(lua):
    return lua.eval("function(c, x, y) return AGPS_NS.Router.ZoneAt(c, x, y) end")


def _add(lua):
    return lua.eval("function(cont, x, y, name, kind) return AGPS_NS.Layers.AddNode(cont, x, y, name, kind) end")


def _start_zone(grids=False, world_map=False):
    """The drawing tests' nodes, plus one far off in the same zone and one in the zone next door. Returns lua, ns and
    the names expected in the zone's loop."""
    lua, ns = _start(grids, world_map)
    x, y, level = ns.Tutorial.Here()
    zat = _zone_at(lua)
    z0 = zat(level, x, y)
    assert z0 and z0 != 0, "the start's zone isn't known"
    far = other = None
    for step in range(2, 80):
        for dx, dy in ((step * 100, 0), (-step * 100, 0), (0, step * 100), (0, -step * 100)):
            z = zat(level, x + dx, y + dy)
            if far is None and step >= 4 and z == z0:
                far = (dx, dy)
            if other is None and z not in (0, z0):
                other = (dx, dy)
        if far and other:
            break
    assert far and other, (far, other)
    add = _add(lua)
    assert add(level, x + far[0], y + far[1], *SAME_ZONE_FAR)
    assert add(level, x + other[0], y + other[1], *OTHER_ZONE)
    want = [n[2] for n in INSIDE] + [SAME_ZONE_FAR[0]]
    if zat(level, x + OUTSIDE[0], y + OUTSIDE[1]) == z0:
        want.append(OUTSIDE[2])
    _tick(lua, ns)
    return lua, ns, sorted(want)


def _open_farm_button(lua, ns):
    """The map menu open, its Herbs, Ore and Farming group out: Draw a Farming Area's button."""
    G = ns.GPS
    if not G.mapMenu.IsShown(G.mapMenu):
        _click(lua, G.mapButton)
    lua.eval("function(m) local f = m:GetScript('OnShow') if f then f(m) end end")(G.mapMenu)
    _menu_frames(lua, 1)
    gather = G.groupOf["gather"]
    farm = next(m for m in gather.members.values() if m.id == "farm")
    if not farm.button.IsShown(farm.button):
        _click(lua, gather.button)
        _menu_frames(lua, 0.01)
    assert farm.button.IsShown(farm.button)
    return farm


def _start_farming(ns):
    """The zone's window (1.4.10: the items and how many, FarmTarget.lua) up: Start Farming, every item on All."""
    w = ns.Farm.TargetWindow()
    if w and w.IsShown(w):
        assert len(list(ns.Nav.stops.values())) == 0  # (not before Start Farming)
        w.start._scripts.OnClick(w.start)


def _check_zone_loop(lua, ns, want):
    G, N = ns.GPS, ns.Nav
    _start_farming(ns)
    assert not G.drawMode and not G.lasso
    names = sorted(str(d.name) for d in N.stops.values())
    assert names == want, names
    assert N.loop
    for _ in range(60):
        _tick(lua, ns, 0.5)
        if N.route and not N.route.pending:
            break
    assert N.route and not N.route.pending and N.route.parts and len(list(N.route.parts.values())) > 0


@pytest.mark.parametrize("world_map", [False, True], ids=["window", "world-map"])
@pytest.mark.parametrize("grids", [False, True], ids=["grids-off", "grids-on"])
def test_right_click_on_draw_a_farming_area_routes_the_whole_zone(grids, world_map):
    lua, ns, want = _start_zone(grids, world_map)
    farm = _open_farm_button(lua, ns)
    said = _prints(lua)
    _click(lua, farm.button, "RightButton")
    assert not ns.GPS.mapMenu.IsShown(ns.GPS.mapMenu)
    _check_zone_loop(lua, ns, want)
    assert said() == [f"farming route: {len(want)} nodes, round and round. Clear Route (or /agps clear) ends it."]


def test_shift_right_click_on_the_button_does_the_same():
    lua, ns, want = _start_zone()
    farm = _open_farm_button(lua, ns)
    lua.execute("IsShiftKeyDown = function() return true end")
    _click(lua, farm.button, "RightButton")
    lua.execute("IsShiftKeyDown = function() return false end")
    _check_zone_loop(lua, ns, want)


def test_a_left_click_still_starts_drawing():
    lua, ns, _ = _start_zone()
    farm = _open_farm_button(lua, ns)
    _click(lua, farm.button)
    assert ns.GPS.drawMode and len(list(ns.Nav.stops.values())) == 0


@pytest.mark.parametrize("world_map", [False, True], ids=["window", "world-map"])
def test_shift_right_click_on_the_map_while_drawing_routes_the_whole_zone(world_map):
    lua, ns, want = _start_zone(False, world_map)
    _start_drawing(lua, ns)
    f = lua.eval("AzerothGPSFrame")
    lua.execute("IsShiftKeyDown = function() return true end")
    f._scripts.OnMouseDown(f, "RightButton")
    f._scripts.OnMouseUp(f, "RightButton")
    lua.execute("IsShiftKeyDown = function() return false end")
    _check_zone_loop(lua, ns, want)


def test_a_plain_right_click_while_drawing_still_cancels():
    lua, ns, _ = _start_zone()
    _start_drawing(lua, ns)
    f = lua.eval("AzerothGPSFrame")
    f._scripts.OnMouseDown(f, "RightButton")
    assert not ns.GPS.drawMode and len(list(ns.Nav.stops.values())) == 0


@pytest.mark.parametrize("grids", [False, True], ids=["grids-off", "grids-on"])
def test_the_controllers_x_on_the_button_routes_the_whole_zone(grids):
    lua, ns, want = _start_zone(grids, False)
    _pad(lua, ns)
    P, G = ns.Pad, ns.GPS
    _tap(lua, "PAD4")  # Y: the map menu
    assert P.MenuOpen()
    farm = _open_farm_button(lua, ns)
    assert farm.button.agpsRightClick
    P.SetFocus(farm.button)
    _tap(lua, "PAD3")  # X: its right-click
    _check_zone_loop(lua, ns, want)
    assert not G.drawMode


def test_the_tooltip_says_so_in_the_mouses_and_the_pads_words():
    lua, ns, _ = _start_zone()
    farm = _open_farm_button(lua, ns)
    lines = lua.eval("""function(b)
      local out = {}
      local add = GameTooltip.AddLine
      GameTooltip.AddLine = function(self, t, ...) out[#out + 1] = tostring(t) return add(self, t, ...) end
      b:GetScript("OnEnter")(b)
      GameTooltip.AddLine = add
      return out
    end""")
    assert "Right-click: route every node in this zone." in list(lines(farm.button).values())
    _pad(lua, ns)
    pad_lines = list(lines(farm.button).values())
    assert any(t.endswith(": route every node in this zone.") and not t.startswith("Right-click") for t in pad_lines), \
        pad_lines


def test_the_filter_narrows_the_zones_nodes():
    """Find Herbs and Ore with names picked: only those."""
    lua, ns, want = _start_zone()
    lua.execute("AGPS_NS.settings.gps.nodeFilter = { Peacebloom = true, Mageroyal = true }")
    assert ns.Layers.NodeFilter()
    farm = _open_farm_button(lua, ns)
    _click(lua, farm.button, "RightButton")
    _check_zone_loop(lua, ns, ["Mageroyal", "Peacebloom"])


def test_only_the_kinds_shown_ore_hidden():
    lua, ns, want = _start_zone()
    ns.settings.gps.layerOre = False
    farm = _open_farm_button(lua, ns)
    _click(lua, farm.button, "RightButton")
    _check_zone_loop(lua, ns, sorted(n for n in want if n not in ("Copper Vein", "Tin Vein")))


def test_available_hiding_every_node_in_the_zone_says_so():
    lua, ns, want = _start_zone()
    ns.Layers.SetAvailableOnly(True)
    said = _prints(lua)
    farm = _open_farm_button(lua, ns)
    _click(lua, farm.button, "RightButton")
    assert said() == [AVAILABLE_HIDES]
    assert len(list(ns.Nav.stops.values())) == 0


def test_a_zone_with_no_nodes_says_none_are_known():
    lua, ns = _start(False, False)
    lua.execute("for k in pairs(AGPS_NS.db.nodes) do AGPS_NS.db.nodes[k] = {} end")
    said = _prints(lua)
    farm = _open_farm_button(lua, ns)
    _click(lua, farm.button, "RightButton")
    assert len(said()) == 1 and said()[0].startswith("no known herb or ore nodes in that area."), said()
    assert len(list(ns.Nav.stops.values())) == 0


def test_every_node_of_the_zone_past_the_old_60():
    # (1.4.10, Kooki3z: "yes raise the cap for all nodes in the zone": 90 nodes, every one in the loop; till then the
    # nearest 60 and "(the nearest 60 of 90)")
    lua, ns, want = _start_zone()
    x, y, level = ns.Tutorial.Here()
    zat, add = _zone_at(lua), _add(lua)
    z0 = zat(level, x, y)
    n = len(want)
    for i in range(-12, 13):
        for j in range(-12, 13):
            px, py = x + 300 + i * 15, y + 300 + j * 15
            if n < 90 and zat(level, px, py) == z0 and add(level, px, py, "Silverleaf", "herb"):
                n += 1
    assert n > 60
    said = _prints(lua)
    farm = _open_farm_button(lua, ns)
    _click(lua, farm.button, "RightButton")
    _start_farming(ns)
    assert len(list(ns.Nav.stops.values())) == n and ns.Nav.loop
    assert said()[0] == f"farming route: {n} nodes, round and round. Clear Route (or /agps clear) ends it."


def test_a_continents_view_takes_the_players_zone():
    """Zoomed out to a continent's view: the player's zone, not the map middle's."""
    lua, ns, want = _start_zone()
    G = ns.GPS
    x, y, level = ns.Tutorial.Here()
    lua.execute("AGPS_NS.GPS.ZoneView = function() return false end")
    G.LookAt(level, x + 6000, y + 6000)
    cont, zid, mine = G.FarmZone()
    assert mine and zid == _zone_at(lua)(level, x, y)


def test_a_zones_view_takes_the_zone_shown():
    lua, ns, want = _start_zone()
    G = ns.GPS
    x, y, level = ns.Tutorial.Here()
    zat = _zone_at(lua)
    spot = next((dx, dy) for step in range(2, 80)
                for dx, dy in ((step * 100, 0), (-step * 100, 0), (0, step * 100), (0, -step * 100))
                if zat(level, x + dx, y + dy) not in (0, zat(level, x, y)))
    z = zat(level, x + spot[0], y + spot[1])
    G.LookAt(level, x + spot[0], y + spot[1])
    _tick(lua, ns)
    lua.execute("AGPS_NS.GPS.ZoneView = function() return true end")
    cont, zid, mine = G.FarmZone()
    assert not mine and zid == z


def test_the_new_strings_are_in_every_language():
    from pathlib import Path
    loc = Path(__file__).resolve().parents[2] / "addon" / "AzerothGPS" / "Locales"
    keys = ["Right-click: route every node in this zone.", "%s: route every node in this zone.",
            "Can't tell which zone to farm. Open a zone's map and try again.",
            "Drag around the nodes to farm  |cff9d9d9d(right-click cancels, Shift+right-click: every node in the zone)|r"]
    for code in ("deDE", "esES", "esMX", "frFR", "itIT", "koKR", "ptBR", "ruRU", "zhCN", "zhTW"):
        text = (loc / f"{code}.lua").read_text(encoding="utf-8")
        for k in keys:
            assert f'L["{k}"] = "' in text, (code, k)
