"""The center map (1.4.3, Kooki3z: a key held down shows a see-through map in the middle of the screen, the route, the
stops, the icons and the player's arrow on it, turning with the player; let go, it's gone): a third copy of the GPS map
(GPSFrame's G.center), made the first time the key is pressed. Its key is Bindings.xml's AZEROTHGPS_CENTERMAP (runOnUp:
Core.lua's AzerothGPS_CenterMap gets "down" and "up"); its options are on Options > Map ("Center map"). It never takes
the mouse, shows in combat, draws no ground art unless asked (`centerMapArt`), and Map Layers hide the same things on
it as on the map."""

import math
import re
from pathlib import Path

import pytest

ADDON = Path(__file__).resolve().parents[2] / "addon" / "AzerothGPS"
# (the game's world map and flight maps closed, as at login: the stand-in's are shown)
HIDE_MAPS = "for _, n in ipairs({ 'WorldMapFrame', 'TaxiFrame', 'FlightMapFrame' }) do if _G[n] then _G[n]:Hide() end end"
FAR = "{ { x = 2254, y = 900, cont = 0, name = 'Far' } }"  # (a stop south of Brill: a route with a line)


@pytest.fixture(scope="module")
def game():
    pytest.importorskip("lupa.lua51")
    from azerothgps.gameharness import start
    lua, ns = start()
    ns.Nav.FUN = False
    lua.execute(HIDE_MAPS)
    return lua, ns


@pytest.fixture
def center(game):
    lua, ns = game
    st = ns.settings.gps
    keys = ["centerMapSize", "centerMapAlpha", "centerMapZoom", "centerMapRotate", "centerMapArt", "centerMapOutlines",
            "layerRoute", "layerStops", "worldGrid", "centerMapFade", "centerMapShapeAuto"]
    was = {k: st[k] for k in keys}
    st.centerMapFade = 20  # (the checks' numbers at a 20% edge; the default is 40)
    st.centerMapArt = False  # (the checks start with no ground art, ticked where they need it; on by default since 1.4.4)
    lua.execute("AzerothGPS_CenterMap('down')")
    c = ns.centerMap
    yield lua, ns, c
    lua.execute("AzerothGPS_CenterMap('up')")
    lua.execute("GetPlayerFacing = function() return 0 end InCombatLockdown = function() return false end")
    lua.execute("AGPS_NS.Geo.override = nil")
    ns.inCombat = False
    for k, v in was.items():
        st[k] = v
    ns.GPS.ApplySettings()
    ns.Nav.Clear()


def _frame(c):
    cv = c.Canvas()
    return cv.GetParent(cv)


def _draw(lua, c):
    lua.execute("AGPS_T = AGPS_T + 5")
    c.Redraw()
    c.Update()


def _mine(lua, c):
    """The shown widgets on the center map's canvas (theirs, not the first map's)."""
    under = lua.eval("""function(w, c)
      local p = w
      while p do
        if rawequal(p, c) then return true end
        if p._shown == false then return false end
        p = p.GetParent and p:GetParent() or nil
      end
      return false
    end""")
    cv = c.Canvas()
    return [w for w in lua.eval("AGPS_WIDGETS").values() if w._shown and under(w, cv)]


def test_the_key_is_bound_by_name_and_runs_on_release_too(game):
    lua, ns = game
    xml = (ADDON / "Bindings.xml").read_text(encoding="utf-8")
    m = re.search(r'<Binding name="AZEROTHGPS_CENTERMAP"([^>]*)>\s*AzerothGPS_CenterMap\(keystate\)', xml)
    assert m and 'runOnUp="true"' in m.group(1)
    assert lua.globals().BINDING_NAME_AZEROTHGPS_CENTERMAP == "Show the center map"  # (no "(hold)" since 1.4.4)


def test_held_it_shows_let_go_it_hides(center):
    lua, ns, c = center
    G = ns.GPS
    f = _frame(c)
    assert c.center is True and c.clone is True and not c.square and not c.extra
    assert f._shown and G.CenterMapShown()
    lua.execute("AzerothGPS_CenterMap('up')")
    assert f._shown is False and not G.CenterMapShown()
    lua.execute("AzerothGPS_CenterMap('down')")
    assert f._shown and lua.eval("rawequal")(ns.centerMap, c)  # (made once, shown again)
    # (the first map is left as it was: not the minimap, not hidden or moved)
    assert not lua.eval("rawequal")(f, lua.eval("AzerothGPSFrame"))


def test_it_is_centered_see_through_sized_and_click_through(center):
    lua, ns, c = center
    st = ns.settings.gps
    f = _frame(c)
    w, h = c.Screen()
    assert f._w == f._h == math.floor(h * 0.45 + 0.5)  # (45% of the screen's height by default)
    assert f._alpha == pytest.approx(0.5)
    assert f._pt[1] == "CENTER" and f._pt[3] == "CENTER" and (f._pt[4], f._pt[5]) == (0, 0)
    assert f._strata == "LOW"
    # (no mouse at all: the frame and everything on it)
    assert c.ClickThroughWanted(st, False, False) is True and c.clickThrough is True
    assert f.agpsMouse is not None  # (G.SetMouse's: its mouse off, what it was kept)
    # (no window, buttons or text: the button layer hidden; no dark ground)
    assert c.hudLayer._shown is False and c.topLayer._shown is False
    assert not c.MinimapMode() and not c.mmState.on
    st.centerMapSize, st.centerMapAlpha = 60, 30
    ns.GPS.ApplySettings()  # (the options changed while it's held: at once)
    assert f._w == math.floor(h * 0.6 + 0.5) and f._alpha == pytest.approx(0.3)


def test_it_shows_in_combat(center):
    lua, ns, c = center
    lua.execute("AzerothGPS_CenterMap('up')")
    lua.execute("InCombatLockdown = function() return true end")
    ns.inCombat = True
    ns.settings.gps.combatHideMap = True  # (the map window's own option: not the center map's)
    try:
        lua.execute("AzerothGPS_CenterMap('down')")
        assert _frame(c)._shown and _frame(c)._alpha == pytest.approx(0.5)
    finally:
        ns.settings.gps.combatHideMap = False


def _near(lua):
    """Stops 60 and 2,000 yd from the player: the first in the center map's view, a route line to it."""
    return lua.eval("""function()
      local x, y = AGPS_NS.Geo.PlayerWorld()
      return { { x = x + 60, y = y, cont = 0, name = 'Near' }, { x = 2254, y = 900, cont = 0, name = 'Far' } }
    end""")()


def test_the_route_stops_and_arrow_are_drawn_and_no_ground_art(center):
    lua, ns, c = center
    N = ns.Nav
    N.SetStops(_near(lua), True)
    _draw(lua, c)
    ws = _mine(lua, c)
    assert len([w for w in ws if w._kind == "Line"]) > 0  # (the route)
    assert len([w for w in ws if w.stopIndex is not None]) > 0  # (its stop's marker, in view or on the edge)
    assert [w for w in ws if w.agpsTex is not None and w._kind == "Texture"]  # (the player's arrow)
    # (no ground art: none of the map's tiles)
    assert not [w for w in ws if w._kind == "Texture" and w.fid is not None]
    ns.settings.gps.centerMapArt = True
    ns.GPS.ApplySettings()
    _draw(lua, c)
    assert [w for w in _mine(lua, c) if w._kind == "Texture" and w.fid is not None]  # (the terrain's, faint)


def test_heading_up_turns_with_the_player_in_the_middle_and_north_up_does_not(center):
    lua, ns, c = center
    st = ns.settings.gps
    lua.execute("GetPlayerFacing = function() return 1.2 end")
    _draw(lua, c)
    v = c.markView
    assert v.rot == pytest.approx(-1.2)
    x, y = lua.eval("function() local x, y = AGPS_NS.Geo.PlayerWorld() return x, y end")()
    assert (v.x, v.y) == (pytest.approx(x), pytest.approx(y))  # (the player in the middle, not low as on the map)
    half = c.Canvas().GetWidth(c.Canvas()) / 2
    assert v.s == pytest.approx(half / 120, rel=0.05)  # (120 yd to its edge)
    st.centerMapRotate = False
    ns.GPS.ApplySettings()
    _draw(lua, c)
    assert c.markView.rot == 0
    st.centerMapZoom = 200
    _draw(lua, c)
    assert c.markView.s == pytest.approx(half / 200, rel=0.05)


def test_map_layers_hide_the_same_things_on_it(center):
    lua, ns, c = center
    N, st = ns.Nav, ns.settings.gps
    N.SetStops(lua.eval(FAR), False)
    _draw(lua, c)
    assert [w for w in _mine(lua, c) if w._kind == "Line"]
    ns.GPS.SetLayer("route", False)
    ns.GPS.SetLayer("stops", False)
    _draw(lua, c)
    ws = _mine(lua, c)
    assert not [w for w in ws if w._kind == "Line"] and not [w for w in ws if w.stopIndex is not None]
    ns.GPS.SetLayer("route", True)
    ns.GPS.SetLayer("stops", True)


def test_its_options_are_on_the_map_page_and_found_by_the_search(game):
    lua, ns = game
    O = ns.Options
    O.Show()
    found = {c.key: c.page for c in O.settingControls.values() if str(c.key).startswith("centerMap")}
    assert found == {k: "Map" for k in ("centerMapSize", "centerMapAlpha", "centerMapZoom", "centerMapRotate",
                                         "centerMapArt", "centerMapArtOutside", "centerMapOutlines", "centerMapShape", "centerMapShapeAuto", "centerMapFade",
                                         "centerMapKeep", "centerMapUnlocked", "centerMapToggle",
                                         "centerMapToggleCombat")}
    assert O.keyBinds[O.CENTER_MAP_BINDING] is not None
    d = ns.DEFAULTS.gps
    assert (d.centerMapSize, d.centerMapAlpha, d.centerMapZoom, d.centerMapRotate, d.centerMapArt,
            d.centerMapOutlines) == (45, 50, 120, True, True, True)  # (faint art on by default since 1.4.4)
    # (the search finds them)
    by_key = {c.key: c for c in O.settingControls.values() if not c.mirror}
    try:
        assert O.Search("center map") is True
        assert by_key["centerMapZoom"].control._shown is not False and by_key["rotate"].control._shown is False
        assert O.Search("outline") is True and by_key["centerMapOutlines"].control._shown is not False
    finally:
        O.Search("")


# ---------------------------------------------------------------------------------------------------- the outlines
# Spots: Ironforge by the Great Forge, Stormwind's Trade District, Brill's two-storey building at a cell with both
# floors (indoors: its building grid), Jangolode Mine and the Defias Hideout (caves).
IRONFORGE = (0, -4880.0, -1000.0)
STORMWIND = (0, -8840.0, 630.0)
BRILL_TWO_FLOORS = (0, 2269.2, 251.1)  # (Brill's inn over its taproom: floors at about 35 and 41.5; #1066: the
# stable's "loft" this used, at 2243, 320, was an island of its mesh kept only by a fake door: its roof, open sky
# over all of it, #1068)
JANGOLODE = (0, -9948.6, 1452.9)
DEFIAS = (0, -11098.7, 1528.2)


def _stand(lua, ns, spot, z=None, indoors=None, facing=0.0):
    cont, x, y = spot
    lua.execute(f"AGPS_NS.Geo.override = {{ x = {x}, y = {y}, cont = {cont}, facing = {facing}, "
                f"indoors = {'true' if indoors else 'nil'} }}")
    # (the floor the game would have followed there)
    lua.execute(f"AGPS_NS.Nav.PlayerZ = function() return {z if z is not None else 'nil'} end")
    # (in a capital the game's floor tracking has read its grid as the player came in, CityGrid's TrackFloor: the center
    # map never reads it itself)
    for name, d in ns.CityGridData.items():
        if (d.level or d.cont) == cont and d.x0 <= x < d.x0 + d.w * d.cell and d.y0 <= y < d.y0 + d.h * d.cell:
            ns.CityGrid.City(name)


def _decode_round(ns, spot, r=160):
    """The world grid's tiles round the spot decoded, as a route's walk there would have (nothing loaded by the map)."""
    cont, x, y = spot
    WG = ns.WorldGrid
    wc = WG.Cont(cont)
    for dx in range(-r, r + 1, 8):
        for dy in range(-r, r + 1, 8):
            k, _ = WG.CellKey(wc, int((x + dx) // wc.cell), int((y + dy) // wc.cell))
            if k is not None:
                WG.Tile(wc, k)


def _outlines(lua, c):
    return [w for w in _mine(lua, c) if w.agpsOutline]


def _settle(lua, ns, c, frames=400):
    """A redraw, then frames till the trace is in (its job a slice a frame, as the center map's frame pumps it)."""
    CM = ns.CenterMap
    _draw(lua, c)
    for _ in range(frames):
        if not (CM.state.job or CM.state.growing or CM.state.drawNext):
            break
        CM.Frame(c)
    assert not CM.state.job
    _draw(lua, c)


@pytest.fixture
def outlined(center):
    lua, ns, c = center
    ns.settings.gps.worldGrid = True
    lua.execute("AGPS_WAS_PZ = AGPS_NS.Nav.PlayerZ")
    yield lua, ns, c
    lua.execute("AGPS_NS.Nav.PlayerZ = AGPS_WAS_PZ")


def test_outlines_in_ironforge_under_the_cap_traced_again_only_after_moving(outlined):
    lua, ns, c = outlined
    CM = ns.CenterMap
    _stand(lua, ns, IRONFORGE)
    _settle(lua, ns, c)
    lines = _outlines(lua, c)
    assert CM.stats.kind == "city" and 50 < CM.stats.lines <= CM.MAX_LINES
    # (drawn: those lines, the ones reaching the soft edge in a few pieces each, none past it)
    assert len(lines) == CM.stats.shown and CM.stats.lines * 0.8 < len(lines) <= CM.stats.lines * 1.25
    n = CM.stats.traces
    # (a few yards: the same lines, only placed again; past RETRACE_YD: traced again)
    cont, x, y = IRONFORGE
    _stand(lua, ns, (cont, x + 3, y))
    _settle(lua, ns, c)
    assert CM.stats.traces == n
    _stand(lua, ns, (cont, x + CM.RETRACE_YD + 1, y))
    _settle(lua, ns, c)
    assert CM.stats.traces == n + 1
    # (a turn only moves their ends: no trace)
    _stand(lua, ns, (cont, x + CM.RETRACE_YD + 1, y), facing=1.0)
    _settle(lua, ns, c)
    assert CM.stats.traces == n + 1
    # (another zoom: again)
    ns.settings.gps.centerMapZoom = 200
    _settle(lua, ns, c)
    assert CM.stats.traces == n + 2


def test_a_trace_under_way_finishes_while_the_player_rides_on(outlined):
    # (started again every RETRACE_YD, a slow client's trace never finished at a ride's pace)
    lua, ns, c = outlined
    CM = ns.CenterMap
    cont, x, y = IRONFORGE
    _stand(lua, ns, IRONFORGE)
    _settle(lua, ns, c)
    n = CM.stats.traces
    _stand(lua, ns, (cont, x + 10, y))
    _draw(lua, c)  # (a trace for here started)
    want = CM.state.want
    assert CM.state.job is not None and want.x == x + 10
    for k in range(1, 4):  # (a few frames, the player riding on a few yards a redraw)
        CM.Frame(c)
        _stand(lua, ns, (cont, x + 10 + 4 * k, y))
        _draw(lua, c)
        # (the same trace on its way, not started again from here)
        assert CM.state.job is None or lua.eval("rawequal")(CM.state.want, want)
    _settle(lua, ns, c)
    assert CM.stats.traces >= n + 1 and CM.state.traced.x != x


def test_outlines_turn_with_the_map_and_sit_under_the_route(outlined):
    lua, ns, c = outlined
    CM = ns.CenterMap
    _stand(lua, ns, IRONFORGE)
    _settle(lua, ns, c)
    w = CM.state.lines[1]
    # (the first line's start: the world point turned and scaled as the route's are, round the view's middle)
    lua.globals().AGPS_OL = _outlines(lua, c)[0]
    lua.execute("AGPS_OL_PT = nil AGPS_OL.SetStartPoint = function(_, ...) AGPS_OL_PT = { ... } end")
    for facing in (0.5, 1.0):  # (turned: its ends placed again)
        _stand(lua, ns, IRONFORGE, facing=facing)
        _draw(lua, c)
        v = c.markView
        assert v.rot == pytest.approx(-facing)
        dx, dy = (v.y - w[2]) * v.s, (w[1] - v.x) * v.s
        ex, ey = dx * math.cos(v.rot) - dy * math.sin(v.rot), dx * math.sin(v.rot) + dy * math.cos(v.rot)
        pt = lua.eval("AGPS_OL_PT")
        assert pt[1] == "CENTER" and lua.eval("rawequal")(pt[2], c.markLayer)
        assert (pt[3], pt[4]) == (pytest.approx(ex), pytest.approx(ey))
    # (under the route and the icons: their layer between the tiles and the route's)
    # (the mock's levels as set: SetFrameLevel's, GetFrameLevel the stand-in's for the canvas)
    cv = c.Canvas()
    base = cv.GetFrameLevel(cv)
    assert c.outlineLayer._level == base + 1 < c.lineLayer._level < c.poiLayer._level
    tiles = c.quadLayer.GetParent(c.quadLayer)
    assert tiles._level == base  # (the tiles, faint art if asked for, under them)
    assert tuple(CM.COLOR[i] for i in range(1, 5)) == (1, 0.9, 0.66, 0.85)
    # (off: none)
    ns.settings.gps.centerMapOutlines = False
    _draw(lua, c)
    assert not _outlines(lua, c)


def test_a_buildings_floors_each_its_own_outline(outlined):
    lua, ns, c = outlined
    CM = ns.CenterMap
    _decode_round(ns, BRILL_TWO_FLOORS)  # (its region's buildings with the tiles)
    _stand(lua, ns, BRILL_TWO_FLOORS, z=35, indoors=True)
    _settle(lua, ns, c)
    low = (CM.stats.kind, CM.stats.cells, [tuple(w.values()) for w in CM.state.lines.values()])
    _stand(lua, ns, BRILL_TWO_FLOORS, z=41.5, indoors=True)
    _settle(lua, ns, c)
    high = (CM.stats.kind, CM.stats.cells, [tuple(w.values()) for w in CM.state.lines.values()])
    assert low[0] == high[0] == "building"
    assert low[1] > 0 and high[1] > 0 and low[2] and high[2] and low[2] != high[2]


def test_a_caves_outline_is_its_own_grids(outlined):
    lua, ns, c = outlined
    CM = ns.CenterMap
    _stand(lua, ns, JANGOLODE, indoors=True)
    _settle(lua, ns, c)
    assert CM.stats.kind == "cave" and 0 < len(_outlines(lua, c)) <= CM.MAX_LINES


def test_out_on_the_land_the_world_grids_smoothed_edges(outlined):
    lua, ns, c = outlined
    CM = ns.CenterMap
    _decode_round(ns, (0, 2254.0, 293.0))
    _stand(lua, ns, (0, 2254.0, 293.0))  # (Brill: its buildings outlined on the open ground)
    _settle(lua, ns, c)
    assert CM.stats.kind == "world" and 0 < len(_outlines(lua, c)) <= CM.MAX_LINES


def test_the_world_grids_tiles_are_decoded_in_the_background_never_in_the_frame(outlined):
    lua, ns, c = outlined
    WG, R, CM = ns.WorldGrid, ns.Router, ns.CenterMap
    _stand(lua, ns, (1, -2900.0, -150.0))  # (Mulgore: no tile decoded there yet)
    loads = WG.stats.tiles
    R.SYNC_WALKS = False
    try:
        _settle(lua, ns, c)
        assert WG.stats.tiles == loads and not _outlines(lua, c)  # (nothing decoded in the redraw)
        assert R.HasWork()  # (the Router's background job for them)
        while R.HasWork():
            R.Pump(1e18, lua.eval("function() return 0 end"))
        assert WG.stats.tiles > loads
        _settle(lua, ns, c)  # (traced again with them)
        assert CM.stats.kind == "world" and _outlines(lua, c)
    finally:
        R.SYNC_WALKS = True


def test_chaikin_keeps_the_ends_and_douglas_peucker_thins(game):
    lua, ns = game
    CM = ns.CenterMap
    line = lua.eval("{ 0, 0, 1, 0, 1, 1, 2, 1, 2, 2, 3, 2 }")
    vals = list(CM.Smooth(line).values())
    assert vals[:2] == [0, 0] and vals[-2:] == [3, 2] and len(vals) > 12
    th = CM.Simplify(lua.eval("{ 0, 0, 1, 0.1, 2, -0.1, 3, 0, 4, 0 }"), 0.45)
    assert list(th.values()) == [0, 0, 4, 0]


# (the outline pass's cost, by the slow client's instruction clock: test_frame_budget's _VM_CLOCK and VM_PER_MS)
@pytest.mark.parametrize("where, spot, indoors", [("Ironforge", IRONFORGE, None), ("Stormwind", STORMWIND, None),
                                                  ("the Defias Hideout", DEFIAS, True)])
def test_the_outline_pass_stays_in_its_slices(where, spot, indoors):
    pytest.importorskip("lupa.lua51")
    from azerothgps.gameharness import start
    from test_frame_budget import _VM_CLOCK, VM_PER_MS, VM_HOOK
    lua, ns = start()
    lua.execute(HIDE_MAPS)
    ns.settings.gps.centerMapArt = False  # (the outlines' own pass: faint art, on by default since 1.4.4, off here)
    CM = ns.CenterMap
    lua.execute("AzerothGPS_CenterMap('down')")
    c = ns.centerMap
    _stand(lua, ns, spot, indoors=indoors)
    undo = lua.eval(_VM_CLOCK)(VM_PER_MS, VM_HOOK)
    try:
        clock = lua.eval("function() return debugprofilestop() end")
        lua.execute("AGPS_T = AGPS_T + 5")
        a = clock()
        c.Redraw()
        c.Update()  # (the redraw that starts the trace: none of it traced in the frame)
        first_ms = clock() - a
        worst, frames, total = 0.0, 0, 0.0
        first_draw = 0.0
        while CM.state.job or CM.state.growing or CM.state.drawNext:  # (traced, its lines made and drawn)
            drawing = CM.state.drawNext
            a = clock()
            CM.Frame(c)
            d = clock() - a
            if drawing:  # (the frame placing them all the first time: a frame of its own)
                first_draw = d
                continue
            worst, frames, total = max(worst, d), frames + 1, total + d
            assert frames < 2000
        v = c.markView
        v.rot = v.rot + 0.3  # (turned: every line's ends placed again)
        a = clock()
        CM.Draw(c)
        redraw_ms = clock() - a
        n = CM.stats.lines
        print(f"{where}: {n} lines, {frames} frames, worst slice {worst:.1f} ms, trace {total:.0f} ms, "
              f"placing them {redraw_ms:.1f} ms, the first time {first_draw:.1f} ms")
        assert 0 < n <= CM.MAX_LINES
        assert worst < CM.SLICE_MS + 3, f"a slice of the outline pass ran {worst:.1f} ms"
        assert redraw_ms < 5, f"placing the lines ran {redraw_ms:.1f} ms"  # (a 40% edge: more pieces at it)
        assert first_draw < 8, f"placing the lines the first time ran {first_draw:.1f} ms"
        assert frames <= 160, f"the trace took {frames} frames"  # (under three seconds at 60 fps)
    finally:
        undo()


# ---------------------------------------------------------------------------------------------------- round, faded
# (Kooki3z, in testing: "map should have faded edges and round": GPSFrame's G.CenterFade, G.CenterMask,
# G.CenterSplitSegs)
def test_round_by_default_its_art_masked_and_its_route_faded_to_the_edge(center):
    lua, ns, c = center
    st = ns.settings.gps
    # (Kooki3z: the edge faded over 40% of the radius and the corner matched by default; these checks at 20%)
    assert ns.DEFAULTS.gps.centerMapShape == "circle" and ns.DEFAULTS.gps.centerMapFade == 40
    assert ns.DEFAULTS.gps.centerMapShapeAuto is True
    st.centerMapFade = 20
    st.centerMapArt = True
    ns.GPS.ApplySettings()
    ns.Nav.SetStops(lua.eval(FAR), False)  # (a long route: out past the edge)
    _draw(lua, c)
    ws = _mine(lua, c)
    # (the art: every tile under the round soft-edge mask, our own Media/CenterFade/Round20)
    tiles = [w for w in ws if w._kind == "Texture" and w.fid is not None]
    assert tiles and all(lua.eval("rawequal")(t.agpsCenterMask, c.centerMask) for t in tiles)
    assert str(c.centerMask.agpsFile).endswith("CenterFade\\Round20")
    R = c.Canvas().GetWidth(c.Canvas()) / 2
    # (the fade: whole inside the inner ring, down to nothing at the edge and past it)
    for x, y, f in ((0, 0, 1), (R * 0.79, 0, 1), (R * 0.9, 0, 0.5), (R, 0, 0), (R * 2, 0, 0), (0, -R * 0.95, 0.25)):
        assert c.CenterFade(x, y) == pytest.approx(f, abs=0.01)
    # (the route's lines: one inside whole, one out past the edge in pieces at their fades, none past it)
    pool = lua.eval(f"{{ {{ 0, 0, {R * 0.5}, 0 }}, {{ 0, 0, {R * 1.5}, 0 }} }}")
    n = c.CenterSplitSegs(pool, 2)
    segs = [pool[i] for i in range(1, n + 1)]
    assert segs[0].centerFade is None and (segs[0][3], segs[0][4]) == (R * 0.5, 0)
    assert all(max(abs(s[1]), abs(s[3])) <= R + 1e-6 for s in segs[1:])
    fades = [s.centerFade or 1 for s in segs[1:]]
    assert fades[0] == 1 and fades[-1] < 0.2 and fades == sorted(fades, reverse=True)
    # (drawn: the route's lines on the map none past the edge at full alpha)
    lines = [w for w in _mine(lua, c) if w._kind == "Line" and not w.agpsOutline]
    assert lines


def test_the_square_option_fades_its_edge_too(center):
    lua, ns, c = center
    st = ns.settings.gps
    st.centerMapShape, st.centerMapArt = "square", True
    ns.GPS.ApplySettings()
    _draw(lua, c)
    R = c.Canvas().GetWidth(c.Canvas()) / 2
    # (square: a corner inside the inner square whole, the edge's ring faded; the round map's corner gone)
    assert c.CenterFade(R * 0.75, R * 0.75) == 1 and c.CenterFade(R * 0.9, 0) == pytest.approx(0.5, abs=0.01)
    assert str(c.centerMask.agpsFile).endswith("CenterFade\\Square20")
    st.centerMapShape = "circle"
    ns.GPS.ApplySettings()
    _draw(lua, c)
    assert c.CenterFade(R * 0.75, R * 0.75) < 0.5


def test_the_outlines_fade_to_the_edge(outlined):
    lua, ns, c = outlined
    CM = ns.CenterMap
    _stand(lua, ns, IRONFORGE)
    _settle(lua, ns, c)
    shown = [CM.state.pool[k] for k in range(1, CM.state.used + 1) if CM.state.pool[k].agpsShown]
    assert len(shown) == CM.stats.shown and all(0 < l.agpsA <= 1 for l in shown)
    assert any(l.agpsA < 1 for l in shown) and sum(l.agpsA == 1 for l in shown) > len(shown) / 2


def test_the_fade_masks_are_current():
    from azerothgps import centerfade
    for name, data in centerfade.files().items():
        assert (centerfade.OUT / name).read_bytes() == data, name


# ---------------------------------------------------------------------------------------------------- moved, sized, kept
# (Kooki3z: "add option to move it and option to leave it on", "also change its size": CenterMap.lua's CM.Mover)
def _mover(ns):
    return ns.CenterMap.mover


def test_locked_its_mover_hides_and_it_takes_no_mouse(center):
    lua, ns, c = center
    m = _mover(ns)
    assert m is not None and m._shown is False and c.clickThrough is True
    assert _frame(c)._pt[2] == "AzerothGPSCenterMover" or lua.eval("rawequal")(_frame(c)._pt[2], m)


def test_unlocked_it_shows_without_the_key_and_drags_to_a_saved_spot(center):
    lua, ns, c = center
    st = ns.settings.gps
    lua.execute("AzerothGPS_CenterMap('up')")
    assert _frame(c)._shown is False
    st.centerMapUnlocked = True
    ns.GPS.ApplySettings()
    m = _mover(ns)
    try:
        assert _frame(c)._shown and m._shown and c.clickThrough is True  # (the mover takes the mouse, not the map)
        lua.globals().AGPS_M = m
        lua.execute("AGPS_M.GetCenter = function() return 260, 170 end UIParent.GetCenter = function() return 200, 200 end")
        m._scripts.OnDragStart(m)
        m._scripts.OnDragStop(m)
        assert (st.centerMapX, st.centerMapY) == (60, -30)
        assert m._pt[1] == "CENTER" and (m._pt[4], m._pt[5]) == (60, -30)
        # (made again, as after a /reload: from the profile's settings)
        ns.CenterMap.mover = None
        ns.GPS.ApplySettings()
        m2 = _mover(ns)
        assert (m2._pt[4], m2._pt[5]) == (60, -30)
        ns.Options.Show()
        ns.Options.centerResetPlace._scripts.OnClick(ns.Options.centerResetPlace)
        assert (st.centerMapX, st.centerMapY) == (0, 0) and (m2._pt[4], m2._pt[5]) == (0, 0)
        # (locked again: hidden without the key, click-through)
        st.centerMapUnlocked = False
        ns.GPS.ApplySettings()
        assert _frame(c)._shown is False and m2._shown is False
    finally:
        lua.execute("UIParent.GetCenter = nil")
        st.centerMapUnlocked, st.centerMapX, st.centerMapY = False, 0, 0


def test_its_corner_grip_sizes_it_kept_within_the_sliders_range(center):
    lua, ns, c = center
    st = ns.settings.gps
    st.centerMapUnlocked = True
    ns.GPS.ApplySettings()
    m = _mover(ns)
    lua.execute("AGPS_REFRESHED = 0 AGPS_WAS_REFRESH = AGPS_NS.Options.Refresh "
                "AGPS_NS.Options.Refresh = function() AGPS_REFRESHED = AGPS_REFRESHED + 1 end")
    try:
        lua.globals().AGPS_M = m
        lua.execute("AGPS_M.GetCenter = function() return 200, 200 end")
        grip = m.grip
        grip._scripts.OnMouseDown(grip, "LeftButton")
        _, h = c.Screen()
        for cursor, want in ((200 + h * 0.3, 60), (200 + h * 0.02, 20), (200 + h * 2, 100)):
            lua.execute(f"GetCursorPosition = function() return {cursor}, 200 end")
            ns.CenterMap.GripUpdate(grip)
            assert st.centerMapSize == want
            assert _frame(c)._w == math.floor(h * want / 100 + 0.5) == m._w
        assert lua.eval("AGPS_REFRESHED") > 0  # (the size slider shown again with it)
        grip._scripts.OnMouseUp(grip)
        lua.execute("AGPS_NS.Options.Refresh = AGPS_WAS_REFRESH")
        ns.Options.Show()
        ns.Options.centerResetSize._scripts.OnClick(ns.Options.centerResetSize)
        assert st.centerMapSize == 45
    finally:
        lua.execute("AGPS_NS.Options.Refresh = AGPS_WAS_REFRESH GetCursorPosition = function() return 0, 0 end")
        st.centerMapUnlocked = False
        ns.GPS.ApplySettings()


def test_kept_shown_it_needs_no_key_and_hides_under_the_world_and_flight_maps(center):
    lua, ns, c = center
    st = ns.settings.gps
    G = ns.GPS
    lua.execute("AzerothGPS_CenterMap('up')")
    st.centerMapKeep = True
    G.ApplySettings()
    try:
        assert _frame(c)._shown and c.clickThrough is True and G.centerWatch._shown
        lua.execute("AzerothGPS_CenterMap('down') AzerothGPS_CenterMap('up')")  # (the key: nothing changes)
        assert _frame(c)._shown
        for name in ("WorldMapFrame", "TaxiFrame", "FlightMapFrame"):
            lua.execute(f"if not _G.{name} then _G.{name} = CreateFrame('Frame', '{name}') end _G.{name}:Show()")
            G.centerWatch._scripts.OnUpdate(G.centerWatch, 1)
            assert _frame(c)._shown is False, name
            lua.execute(f"_G.{name}:Hide()")
            G.centerWatch._scripts.OnUpdate(G.centerWatch, 1)
            assert _frame(c)._shown, name
        # (the same center map: it turns with the player)
        lua.execute("GetPlayerFacing = function() return 0.7 end")
        _draw(lua, c)
        assert c.markView.rot == pytest.approx(-0.7)
    finally:
        st.centerMapKeep = False
        G.ApplySettings()
    assert _frame(c)._shown is False


# ---------------------------------------------------------------------------------------------------- the roof raised
# (Kooki3z: "if going into an interior it should do the raise the roof effect like our minimap does": the center map is
# the GPS map's own code, its inside maps the same; with the faint art off, the inside map alone, the land round it
# not drawn, and gone again outside)
GOLDSHIRE_INN = ("AGPS_POS[1], AGPS_POS[2], AGPS_POS[3], AGPS_POS[4] = -9466.0, 16.0, 0, 63.0 "
                 "IsIndoors = function() return true end")  # (the Lion's Pride Inn, downstairs: test_atlas's)
OUTSIDE = ("AGPS_POS[1], AGPS_POS[2], AGPS_POS[3], AGPS_POS[4] = -9400.0, 300.0, 0, nil "
           "IsIndoors = function() return false end")


def test_in_a_building_its_inside_map_shows_as_the_gps_maps_and_goes_outside(center):
    lua, ns, c = center
    G, st = ns.GPS, ns.settings.gps
    was_zoom = st.zoom
    try:
        st.zoom = 100.0  # (the GPS map zoomed in as the center map is: its inside map up there too)
        lua.execute(GOLDSHIRE_INN + " AGPS_T = (AGPS_T or 0) + 1000")
        G.Follow()
        G.Update()
        _draw(lua, c)
        assert G.shownInside is not None and c.shownInside == G.shownInside  # (the same building, in step)
        assert c.insideShown
        # (the faint art off: no art, the inside map's neither: Kooki3z, "raise the roof view should only be available
        # if using the faint map art"; its NPCs and the outlines as ever)
        art = lambda: [w for w in _mine(lua, c) if w._kind == "Texture" and w.fid is not None]  # noqa: E731
        assert not art()
        # (the faint art on: the inside map, the roof raised, under the shape's mask)
        st.centerMapArt = True
        G.ApplySettings()
        _draw(lua, c)
        drawn = art()
        assert drawn and all(lua.eval("rawequal")(t.agpsCenterMask, c.centerMask) for t in drawn)
        assert str(c.laidTiles.laidSig).startswith("in:")
        # (back outside: the roof back on, the land's art)
        lua.execute(OUTSIDE + " AGPS_T = AGPS_T + 1000")
        G.Update()
        _draw(lua, c)
        assert c.shownInside is None and G.shownInside is None and not c.insideShown
        assert not str(c.laidTiles.laidSig).startswith("in:")
    finally:
        st.zoom = was_zoom
        lua.execute("AGPS_POS[1], AGPS_POS[2], AGPS_POS[3], AGPS_POS[4] = 2254, 293, 0, nil "
                    "IsIndoors = function() return false end")


# ---------------------------------------------------------------------------------------------------- corner shapes
# (Kooki3z: "if a player wanted to put the center map in the bottom right of their screen it would be lightly faded
# bottom and right side and the rest would fade the circle like normal, support all corners")
CORNERS = {"tl": (-1, 1), "tr": (1, 1), "bl": (-1, -1), "br": (1, -1)}


@pytest.mark.parametrize("shape", list(CORNERS))
def test_a_corner_shape_is_lightly_faded_on_its_outer_sides_and_round_on_the_inner(center, shape):
    lua, ns, c = center
    st = ns.settings.gps
    sx, sy = CORNERS[shape]
    st.centerMapShape, st.centerMapArt = shape, True
    ns.GPS.ApplySettings()
    _draw(lua, c)
    R = c.Canvas().GetWidth(c.Canvas()) / 2
    F = c.CenterFade
    assert str(c.centerMask.agpsFile).endswith("CenterFade\\" + shape.upper() + "20")
    # (its outer corner and the middles of its outer sides: whole up to a light fade right at the edge)
    assert F(sx * R * 0.9, sy * R * 0.9) == 1
    assert F(sx * R * 0.95, 0) == 1 and F(0, sy * R * 0.95) == 1
    assert 0 < F(sx * R * 0.98, 0) < 1 and F(sx * R, 0) == 0
    # (the arc round the docked corner, through the two corners beside it (Kooki3z: "make the fade in corners more like
    # this so corners ... blend more"): those two faded out, the far corner gone, the middle whole)
    assert F(-sx * R * 0.97, sy * R * 0.97) < 0.2 and F(sx * R * 0.97, -sy * R * 0.97) < 0.2
    assert F(-sx * R, sy * R) == 0 and F(sx * R, -sy * R) == 0
    assert F(-sx * R * 0.9, -sy * R * 0.9) == 0 and F(-sx * R * 0.2, -sy * R * 0.2) == 1 and F(0, 0) == 1
    assert 0 < F(-sx * R * 0.35, -sy * R * 0.35) < 1
    assert F(-sx * R * 0.9, 0) == 0 and F(0, -sy * R * 0.9) == 0
    # (nothing past its shape at full alpha: a line out through its inner corner faded in pieces, none past the edge)
    pool = lua.eval(f"{{ {{ 0, 0, {-sx * R * 1.2}, {-sy * R * 1.2} }} }}")
    n = c.CenterSplitSegs(pool, 1)
    for i in range(1, n + 1):
        sg = pool[i]
        mx, my = (sg[1] + sg[3]) / 2, (sg[2] + sg[4]) / 2
        assert (sg.centerFade or 1) == pytest.approx(F(mx, my), abs=1e-9) and F(mx, my) > 0.02
    st.centerMapShape = "circle"
    ns.GPS.ApplySettings()


def test_the_shape_is_saved_and_dragged_into_a_corner_it_matches_it(center):
    lua, ns, c = center
    st = ns.settings.gps
    st.centerMapUnlocked, st.centerMapShapeAuto = True, True
    ns.GPS.ApplySettings()
    m = _mover(ns)
    lua.globals().AGPS_M = m
    try:
        w = lua.eval("UIParent:GetWidth()")
        h = lua.eval("UIParent:GetHeight()")
        side = m._w
        lua.execute("AGPS_M.GetWidth = function() return %f end UIParent.GetCenter = function() return %f, %f end"
                    % (side, w / 2, h / 2))
        # (dropped near the bottom right: flush there, its shape the corner's)
        lua.execute("AGPS_M.GetCenter = function() return %f, %f end" % (w - side / 2 - 20, side / 2 + 30))
        m._scripts.OnDragStop(m)
        assert st.centerMapShape == "br"
        assert (st.centerMapX, st.centerMapY) == (round(w / 2 - side / 2), round(side / 2 - h / 2))
        assert c.CenterShape() == "br" and str(c.centerMask.agpsFile).endswith("BR20")
        # (the profile's setting: kept, read back as it is)
        assert ns.settings.gps.centerMapShape == "br"
        # (dropped in the middle: a circle again)
        lua.execute("AGPS_M.GetCenter = function() return %f, %f end" % (w / 2, h / 2))
        m._scripts.OnDragStop(m)
        assert st.centerMapShape == "circle"
        # (a square stays square)
        st.centerMapShape = "square"
        m._scripts.OnDragStop(m)
        assert st.centerMapShape == "square"
    finally:
        lua.execute("UIParent.GetCenter = nil")
        st.centerMapUnlocked, st.centerMapShapeAuto, st.centerMapShape = False, False, "circle"
        st.centerMapX, st.centerMapY = 0, 0
        ns.GPS.ApplySettings()


# ---------------------------------------------------------------------------------------------------- the walkable art
# (Kooki3z: "for the faint map, I want it to really just show the walkable areas drawn with the outline with the rest at
# about a quarter of the opacity of the walkable area": GPSFrame's G.CenterWalkableQuads, CenterMap.lua's CM.Strips)
def test_the_faint_art_is_whole_on_the_walkable_ground_and_a_quarter_off_it(outlined):
    lua, ns, c = outlined
    CM, st = ns.CenterMap, ns.settings.gps
    st.centerMapArt = True
    ns.GPS.ApplySettings()
    _stand(lua, ns, STORMWIND)
    _settle(lua, ns, c)
    strips = CM.state.strips
    assert strips is not None and 0 < len(strips) / 4 <= CM.MAX_RECTS and strips.half  # (half cells)
    # (no seams: the rectangles never overlap, the edges of those that meet the same)
    rects = [tuple(strips[k + i] for i in range(4)) for k in range(1, len(strips) + 1, 4)]
    for a in range(len(rects)):
        for b in range(a + 1, len(rects)):
            p, q = rects[a], rects[b]
            assert min(p[1], q[1]) - max(p[0], q[0]) <= 1e-6 or min(p[3], q[3]) - max(p[2], q[2]) <= 1e-6, (p, q)
    # (their edge the outlines': every outline point within a cell of a rectangle's edge)
    cell = 3.0

    def near_edge(x, y):
        for x0, x1, y0, y1 in rects:
            dx = max(x0 - x, 0, x - x1)
            dy = max(y0 - y, 0, y - y1)
            if dx <= cell and dy <= cell and (min(abs(x - x0), abs(x - x1)) <= cell or min(abs(y - y0), abs(y - y1)) <= cell):
                return True
        return False
    pts = [(w[2 * q - 1], w[2 * q]) for w in CM.state.lines.values() for q in range(1, len(w) // 2 + 1)]
    far = [pt for pt in pts if not near_edge(*pt)]
    assert len(far) <= len(pts) * 0.05, far[:5]
    version = CM.state.stripsVersion
    # (the land's tiles at a quarter, the walkable ground's strips cut from them whole, over them)
    tile = lua.eval("{ 123, 0, 0, 100, 100, 0, 0, 1, 0, 1, 0 }")
    out = list(c.CenterWalkableQuads(lua.eval("function(t) return { t } end")(tile)).values())
    dimmed = [q for q in out if not q.walkable]
    walk = [q for q in out if q.walkable]
    assert len(dimmed) == 1 and dimmed[0].tint[4] == pytest.approx(0.25)
    assert walk and all(q.tint is None and q[11] == 1 for q in walk)
    # (exact sizes: the pieces' own, no pixel over; one source quad's pieces fill its rectangles exactly)
    s_ = c.markView.s
    for q in walk:
        assert q[4] > 0 and q[5] > 0
    assert ns.DEFAULTS.gps.centerMapArtOutside == 25
    st.centerMapArtOutside = 40
    assert list(c.CenterWalkableQuads(lua.eval("function(t) return { t } end")(tile)).values())[0].tint[4] \
        == pytest.approx(0.4)
    st.centerMapArtOutside = 25
    # (drawn: the strips' textures under the shape's mask too)
    _draw(lua, c)
    drawn = [w for w in _mine(lua, c) if w._kind == "Texture" and w.fid is not None]
    assert len(drawn) > len(walk) // 2 and all(lua.eval("rawequal")(t.agpsCenterMask, c.centerMask) for t in drawn)
    # (laid again only with a new trace: a turn or a few yards keep them)
    cont, x, y = STORMWIND
    _stand(lua, ns, (cont, x + 2, y), facing=0.5)
    _settle(lua, ns, c)
    assert CM.state.stripsVersion == version
    _stand(lua, ns, (cont, x + CM.RETRACE_YD + 1, y))
    _settle(lua, ns, c)
    assert CM.state.stripsVersion == version + 1


def test_laying_the_walkable_art_out_fits_a_frame():
    pytest.importorskip("lupa.lua51")
    from azerothgps.gameharness import start
    from test_frame_budget import _VM_CLOCK, VM_PER_MS, VM_HOOK
    lua, ns = start()
    lua.execute(HIDE_MAPS)
    ns.settings.gps.centerMapArt = True
    CM = ns.CenterMap
    lua.execute("AzerothGPS_CenterMap('down')")
    c = ns.centerMap
    _stand(lua, ns, STORMWIND)
    _settle(lua, ns, c)
    undo = lua.eval(_VM_CLOCK)(VM_PER_MS, VM_HOOK)
    try:
        clock = lua.eval("function() return debugprofilestop() end")

        def redraw():
            lua.execute("AGPS_T = AGPS_T + 5")
            c.Redraw()
            a = clock()
            c.Update()  # (the tiles laid again: the redraw after a trace)
            return clock() - a
        n = len(CM.state.strips) / 4
        strips = CM.state.strips
        with_strips = min(redraw(), redraw())
        CM.state.strips = None  # (the same redraw with the art whole: no strips)
        without = min(redraw(), redraw())
        CM.state.strips = strips
        took = with_strips - without
        print(f"{n:.0f} strips: laying them {took:.1f} ms more ({with_strips:.1f} ms the redraw)")
        assert n > 0 and took < 25, f"{took:.1f} ms"  # (once a trace or a tile re-lay, not a frame)
    finally:
        undo()


# (Kooki3z, in testing: "seems the bank hover got changed? needs to be what it was before": in Orgrimmar's Valley of
# Strength the center map drew the open city's whole model, its art in a dark tilted square, over the GPS map's own
# hover of the bank. Its inside map is the player's own building or cave only, indoors; the GPS map's hover drawn the
# same with the center map up or not)
def _orgrimmar_spot(ns, u=49.5, v=70.8):
    b = ns.Maps[1454].bounds
    return b[3] - v / 100 * (b[3] - b[1]), b[4] - u / 100 * (b[4] - b[2])


def _gps_hover_quads(lua, ns, x, y):
    G = ns.GPS
    lua.execute(f"AGPS_NS.GPS.CursorWorld = function() return {x}, {y}, 1 end")
    for _ in range(3):
        lua.execute("AGPS_T = (AGPS_T or 1000) + 0.5")
        G.BuildingHover()
        G.Update()
    under = lua.eval("""function(w, c)
      local p = w
      while p do
        if rawequal(p, c) then return true end
        if p._shown == false then return false end
        p = p.GetParent and p:GetParent() or nil
      end
      return false
    end""")
    cv = G.Canvas()
    out = []
    for w in lua.eval("AGPS_WIDGETS").values():
        if w._shown and w._kind == "Texture" and w.fid is not None and under(w, cv):
            pt = w._pt
            out.append((str(w.fid), round(w._w or 0, 2), round(w._h or 0, 2),
                        (round(pt[4], 2), round(pt[5], 2)) if pt else None, str(w._rot), w.agpsCenterMask is None))
    return sorted(out), G.zoomedInside


def test_in_orgrimmar_the_gps_maps_bank_hover_is_as_before_and_the_center_map_draws_no_city_square(center):
    lua, ns, c = center
    G, st = ns.GPS, ns.settings.gps
    px, py = _orgrimmar_spot(ns)
    was_zoom, was_rot = st.zoom, st.rotate
    lua.execute(f"AGPS_MAP = 1454; AGPS_POS[1], AGPS_POS[2], AGPS_POS[3] = {px}, {py}, 1; "
                "IsIndoors = function() return false end")
    try:
        st.zoom, st.rotate = 120.0, True
        G.Follow()
        # (a building under the mouse by the player: the bank's hall)
        hx, hy = next((x, y) for du in range(-6, 7) for dv in range(-6, 7)
                      for x, y in [_orgrimmar_spot(ns, 49.5 + du * 0.5, 70.8 + dv * 0.5)]
                      if G.InteriorUnder(x, y, 1)[0] is not None)
        lua.execute("AzerothGPS_CenterMap('up')")
        before = _gps_hover_quads(lua, ns, hx, hy)
        assert before[1] is not None and before[0]  # (its inside map up on the GPS map)
        # (the center map up, its faint art on, heading-up: the GPS map's hover the same, nothing of the center map's
        # under the GPS map's canvas)
        st.centerMapArt, st.centerMapKeep = True, True
        G.ApplySettings()
        _draw(lua, c)
        after = _gps_hover_quads(lua, ns, hx, hy)
        assert after == before  # (the same quads, places, sizes and turns: nothing of the center map's on them)
        assert all(q[5] for q in after[0])  # (none under the center map's mask)
        gps_canvas = G.Canvas()
        ours = [w for w in lua.eval("AGPS_WIDGETS").values()
                if (w.agpsOutline or w.agpsCenterMask is not None or w.walkable) and w._shown]
        assert ours and not [w for w in ours if lua.eval("""function(w, c)
          local p = w
          while p do
            if rawequal(p, c) then return true end
            p = p.GetParent and p:GetParent() or nil
          end
          return false
        end""")(w, gps_canvas)]
        st.centerMapArt, st.centerMapKeep = False, False
        G.ApplySettings()
        # (the center map, outdoors in the city, the faint art off: no art at all, not the city's model in a square)
        _draw(lua, c)
        assert not [w for w in _mine(lua, c) if w._kind == "Texture" and w.fid is not None]
    finally:
        st.zoom, st.rotate = was_zoom, was_rot
        lua.execute("AGPS_NS.GPS.CursorWorld = nil AGPS_MAP = nil "
                    "AGPS_POS[1], AGPS_POS[2], AGPS_POS[3] = 2254, 293, 0")
        G.hoverInside, G.heldInside = None, None


# (Kooki3z: "seems the raise the roof function isnt working on the center map", in a small building of Orgrimmar's
# Cleft of Shadow: the GPS map's inside map up, the center map's not. One trigger, the GPS map's own code: the same
# building on both, its art with the faint art on, none with it off but the city grid's outlines; hidden and shown
# again while inside, the same)
def test_in_a_cleft_of_shadow_building_the_center_map_raises_the_roof_as_the_gps_map(center):
    lua, ns, c = center
    G, st = ns.GPS, ns.settings.gps
    CM = ns.CenterMap
    x0, y0, x1, y1 = 1740, -4400, 1880, -4320  # (the Cleft of Shadow: CityGrid's CG.SUNKEN box)
    spot = next(((x, y) for x in range(x0, x1, 4) for y in range(y0, y1, 4)
                 if G.InteriorUnder(x, y, 1)[0] is not None and G.InteriorUnder(x, y, 1)[0][1] not in G.OPEN_CITY_MODELS),
                None) or next((x, y) for x in range(x0, x1, 4) for y in range(y0, y1, 4)
                              if G.InteriorUnder(x, y, 1)[0] is not None)
    was_zoom = st.zoom
    lua.execute(f"AGPS_MAP = 1454; AGPS_POS[1], AGPS_POS[2], AGPS_POS[3], AGPS_POS[4] = {spot[0]}, {spot[1]}, 1, nil; "
                "IsIndoors = function() return true end")
    try:
        st.zoom = 100.0
        G.Follow()
        lua.execute("AGPS_T = AGPS_T + 1000")
        G.Update()
        assert G.shownInside is not None  # (the GPS map: its inside map up)
        art = lambda: [w for w in _mine(lua, c) if w._kind == "Texture" and w.fid is not None]  # noqa: E731
        _draw(lua, c)
        assert c.shownInside == G.shownInside and c.insideShown  # (the same trigger, the same building)
        assert not art()  # (the faint art off: none)
        st.centerMapArt = True
        G.ApplySettings()
        _draw(lua, c)
        assert art() and str(c.laidTiles.laidSig).startswith("in:")  # (on: the roof raised)
        # (hidden and shown again while inside: up again at once)
        lua.execute("AzerothGPS_CenterMap('up') AzerothGPS_CenterMap('down')")
        _draw(lua, c)
        assert c.insideShown and art()
        # (the outlines with the art off: the city grid's, its floor's)
        st.centerMapArt = False
        G.ApplySettings()
        ns.CityGrid.City("Orgrimmar")
        lua.execute(f"AGPS_NS.Geo.override = {{ x = {spot[0]}, y = {spot[1]}, cont = 1, facing = 0, indoors = true }}")
        _settle(lua, ns, c)
        assert CM.stats.kind == "city" and _outlines(lua, c) and not art()
    finally:
        st.zoom = was_zoom
        lua.execute("AGPS_NS.Geo.override = nil AGPS_MAP = nil "
                    "AGPS_POS[1], AGPS_POS[2], AGPS_POS[3], AGPS_POS[4] = 2254, 293, 0, nil "
                    "IsIndoors = function() return false end")


# (Kooki3z: "roof lift still not working though", in a small building between Orgrimmar's gate towers (50.2, 89.9): the
# GPS map the land round the building with its inside map raised in place; the center map only the inside map, a lone
# card. The art on: the land round it too (G.InteriorTerrain, the center map's own art), its walkable ground whole and
# the rest at a quarter, the inside map whole on top; off: no art, the floor's outlines)
def test_in_orgrimmars_gate_building_the_center_map_lifts_the_roof_over_the_land(center):
    lua, ns, c = center
    G, st = ns.GPS, ns.settings.gps
    CM = ns.CenterMap
    x, y = _orgrimmar_spot(ns, 50.2, 89.9)
    was_zoom = st.zoom
    lua.execute(f"AGPS_MAP = 1454; AGPS_POS[1], AGPS_POS[2], AGPS_POS[3], AGPS_POS[4] = {x}, {y}, 1, nil; "
                "IsIndoors = function() return true end")
    ns.CityGrid.City("Orgrimmar")
    try:
        st.zoom = 120.0
        G.Follow()
        lua.execute("AGPS_T = AGPS_T + 1000")
        G.Update()
        gps_sig = str(G.laidTiles.laidSig)
        assert G.shownInside is not None and gps_sig.endswith(":terrain")  # (the GPS map: the land round it)
        art = lambda: [w for w in _mine(lua, c) if w._kind == "Texture" and w.fid is not None]  # noqa: E731
        _settle(lua, ns, c)
        assert c.shownInside == G.shownInside and not art() and _outlines(lua, c)  # (off: outlines, no art)
        st.centerMapArt = True
        G.ApplySettings()
        _settle(lua, ns, c)
        assert str(c.laidTiles.laidSig).endswith(":terrain")  # (on: the land round it as on the GPS map)
        quads = list(c.CenterWalkableQuads(lua.eval("{}")).values())  # (none in: none out)
        assert quads == []
        drawn = art()
        assert len(drawn) > 10 and all(lua.eval("rawequal")(t.agpsCenterMask, c.centerMask) for t in drawn)
        assert _outlines(lua, c)
    finally:
        st.zoom = was_zoom
        lua.execute("AGPS_MAP = nil AGPS_POS[1], AGPS_POS[2], AGPS_POS[3], AGPS_POS[4] = 2254, 293, 0, nil "
                    "IsIndoors = function() return false end")


# (Kooki3z at Orgrimmar's auction house (54.8, 64.0): "seems too dark and the opacity for the black boarder and the
# floor should match the map's opacity setting". On the center map an inside map's dark ground, border and shadows are
# lifted and see-through (G.CenterLiftDark); its art at the faint art's own strength, all of it on the one layer that
# takes the center map's opacity; the GPS map's own ground as dark as ever)
def test_the_raised_roofs_dark_ground_matches_the_center_maps_opacity(center):
    lua, ns, c = center
    G, st = ns.GPS, ns.settings.gps
    x, y = _orgrimmar_spot(ns, 54.8, 64.0)
    was_zoom = st.zoom
    lua.execute(f"AGPS_MAP = 1454; AGPS_POS[1], AGPS_POS[2], AGPS_POS[3], AGPS_POS[4] = {x}, {y}, 1, nil; "
                "IsIndoors = function() return true end")
    ns.CityGrid.City("Orgrimmar")
    try:
        st.zoom, st.centerMapArt = 120.0, True
        G.ApplySettings()
        G.Follow()
        lua.execute("AGPS_T = AGPS_T + 1000")
        G.Update()
        _settle(lua, ns, c)
        # (the GPS map: its dark ground as before, near black, 0.95)
        gps_dark = [q for q in G.laidTiles.quads.values() if q.tint and not q.terrain
                    and q.tint[1] + q.tint[2] + q.tint[3] < 0.6]
        assert gps_dark and max(q.tint[4] for q in gps_dark) >= 0.85
        gps_alphas = [(q.tint[1], q.tint[4]) for q in gps_dark]
        # (the center map: the same quads lifted, see-through)
        out = list(c.CenterWalkableQuads(G.laidTiles.quads).values())
        lifted = [q for q in out if q.tint and not q.terrain and not q.walkable and q.tint[1] >= c.CENTER_DARK_LIFT]
        assert len(lifted) >= len(gps_dark)
        assert all(q.tint[4] <= 0.95 * c.CENTER_DARK_ALPHA + 1e-9 for q in lifted)
        assert max(q.tint[4] for q in lifted) < 0.5
        # (all on the art's one layer: the center map's opacity and the faint art's factor over every piece)
        for alpha in (30, 50, 80):
            st.centerMapAlpha = alpha
            G.ApplySettings()
            _draw(lua, c)
            frame = _frame(c)
            assert frame._alpha == pytest.approx(alpha / 100)
            tiles = c.quadLayer.GetParent(c.quadLayer)
            assert tiles._alpha == pytest.approx(c.CENTER_ART_ALPHA)
        # (the GPS map's own quads untouched by the center map's lift)
        assert [(q.tint[1], q.tint[4]) for q in gps_dark] == gps_alphas
    finally:
        st.zoom, st.centerMapArt, st.centerMapAlpha = was_zoom, False, 50
        G.ApplySettings()
        lua.execute("AGPS_MAP = nil AGPS_POS[1], AGPS_POS[2], AGPS_POS[3], AGPS_POS[4] = 2254, 293, 0, nil "
                    "IsIndoors = function() return false end")


# (Kooki3z: "in dungeons/raids hide the center map": in an instance (dungeon, raid, and as the arrow is battlegrounds,
# arenas, scenarios) it never shows, held, kept or unlocked; out again, as set)
@pytest.mark.parametrize("kind", ["party", "raid", "pvp", "arena", "scenario"])
def test_in_an_instance_the_center_map_stays_hidden_and_comes_back_after(center, kind):
    lua, ns, c = center
    G, st = ns.GPS, ns.settings.gps
    lua.execute("AGPS_WAS_INST = IsInInstance")
    try:
        lua.execute(f"IsInInstance = function() return true, '{kind}' end")
        G.centerEvents._scripts.OnEvent(G.centerEvents, "PLAYER_ENTERING_WORLD")
        assert _frame(c)._shown is False  # (the key held: hidden)
        lua.execute("AzerothGPS_CenterMap('up') AzerothGPS_CenterMap('down')")
        assert _frame(c)._shown is False
        st.centerMapKeep = True
        G.ApplySettings()
        assert _frame(c)._shown is False  # (kept shown: hidden all the same)
        st.centerMapUnlocked = True
        G.ApplySettings()
        assert _frame(c)._shown is False and ns.CenterMap.mover._shown is False
        st.centerMapUnlocked = False
        G.ApplySettings()
        # (out: the zone's change, back as set)
        lua.execute("IsInInstance = function() return false, 'none' end")
        G.centerEvents._scripts.OnEvent(G.centerEvents, "ZONE_CHANGED_NEW_AREA")
        assert _frame(c)._shown
        st.centerMapKeep = False
        G.ApplySettings()
        assert _frame(c)._shown  # (the key still held)
    finally:
        lua.execute("IsInInstance = AGPS_WAS_INST")
        st.centerMapKeep, st.centerMapUnlocked = False, False
        G.ApplySettings()


# (Kooki3z: "after exiting the instance the center map remains on the dungeon map view, need to make sure it resets
# the same as the agps map does": in a dungeon whose map is put up (the game gives no position there), and out again,
# the center map back on the player, its view the GPS map's)
def test_out_of_a_dungeon_the_center_map_is_back_on_the_player_as_the_gps_map(center):
    lua, ns, c = center
    G = ns.GPS
    lua.execute("AGPS_WAS_UP, AGPS_WAS_CI, AGPS_WAS_INST = UnitPosition, AGPS_NS.Nav.CurrentInstance, IsInInstance")
    try:
        # (in Shadowfang Keep: no position, its map put up on both maps while they draw)
        lua.execute("UnitPosition = function() return nil end "
                    "AGPS_NS.Nav.CurrentInstance = function() return 20033 end")
        _draw(lua, c)
        lua.execute("AGPS_T = AGPS_T + 5")
        G.Update()
        vs = lua.eval("function(g) local x, y, c = g.ViewState() return c end")
        assert vs(c) == 20033  # (the dungeon's map)
        # (out: the position back, the zone's events)
        lua.execute("UnitPosition = AGPS_WAS_UP AGPS_NS.Nav.CurrentInstance = AGPS_WAS_CI")
        G.centerEvents._scripts.OnEvent(G.centerEvents, "ZONE_CHANGED_NEW_AREA")
        _draw(lua, c)
        G.Follow()
        lua.execute("AGPS_T = AGPS_T + 5")
        G.Update()
        vx, vy, vcont = lua.eval("function(g) local x, y, c = g.ViewState() return x, y, c end")(c)
        gx, gy, gcont = lua.eval("function(g) local x, y, c = g.ViewState() return x, y, c end")(G)
        px, py = lua.eval("function() local x, y = AGPS_NS.Geo.PlayerWorld() return x, y end")()
        assert vcont == gcont and vcont != 20033
        assert (vx, vy) == (pytest.approx(px), pytest.approx(py))  # (on the player, in its middle)
        assert c.markView.x == pytest.approx(px)
    finally:
        lua.execute("UnitPosition = AGPS_WAS_UP AGPS_NS.Nav.CurrentInstance = AGPS_WAS_CI IsInInstance = AGPS_WAS_INST")


# (Kooki3z: "Match the corner I move it to" on and "Center map edge fade" 40% by default: unset (a fresh install, never
# changed) takes them; a choice made stays)
def test_corner_matching_and_a_40_percent_edge_are_the_defaults_a_choice_made_stays(center):
    lua, ns, c = center
    st = ns.settings.gps
    G = ns.GPS
    st.centerMapFade = None
    assert c.CenterFadePct() == 40
    st.centerMapFade = 15
    assert c.CenterFadePct() == 15
    st.centerMapUnlocked = True
    G.ApplySettings()
    m = _mover(ns)
    lua.globals().AGPS_M = m
    try:
        w, h = lua.eval("UIParent:GetWidth()"), lua.eval("UIParent:GetHeight()")
        side = m._w
        lua.execute("AGPS_M.GetWidth = function() return %f end UIParent.GetCenter = function() return %f, %f end "
                    "AGPS_M.GetCenter = function() return %f, %f end"
                    % (side, w / 2, h / 2, side / 2 + 10, h - side / 2 - 10))  # (dropped by the top left)
        for auto, shape in ((None, "tl"), (False, "circle")):
            st.centerMapShapeAuto, st.centerMapShape = auto, "circle"
            m._scripts.OnDragStop(m)
            assert st.centerMapShape == shape, auto
    finally:
        lua.execute("UIParent.GetCenter = nil")
        st.centerMapUnlocked, st.centerMapShape, st.centerMapX, st.centerMapY = False, "circle", 0, 0
        G.ApplySettings()


# (Kooki3z: "Any shape" on by default: a fresh map square till its corner is first dragged, then any shape; a choice
# made (off) stays)
def test_any_shape_is_on_by_default_square_till_the_corner_is_dragged(game):
    lua, ns = game
    G, st = ns.GPS, ns.settings.gps
    assert ns.DEFAULTS.gps.freeSize is True
    was = (st.size, st.width, st.freeSize, st.point, st.locked, st.lockSize)
    lua.execute("AGPS_OLD_CUR = GetCursorPosition GetCursorPosition = function() return AGPS_CX, AGPS_CY end "
                "UIParent.GetWidth = function() return 3840 end UIParent.GetHeight = function() return 2160 end")
    try:
        st.freeSize, st.width, st.size, st.locked, st.lockSize = None, None, 450, False, False
        G.ApplySettings()
        w0, h0 = tuple(G.MapSize())
        assert w0 == h0  # (unset: on, square till dragged)
        grip = G.sizeGrip
        lua.execute("AGPS_CX, AGPS_CY = 1700, 0")
        grip._scripts.OnMouseDown(grip, "LeftButton")
        grip._scripts.OnUpdate(grip, 0.02)
        grip._scripts.OnMouseUp(grip, "LeftButton")
        assert st.width is not None and st.width != st.size  # (dragged: its own width and height)
        st.freeSize, st.width, st.size = False, None, 450  # (a choice made: off, square)
        grip._scripts.OnMouseDown(grip, "LeftButton")
        grip._scripts.OnUpdate(grip, 0.02)
        grip._scripts.OnMouseUp(grip, "LeftButton")
        assert st.width is None and tuple(G.MapSize())[0] == tuple(G.MapSize())[1]
    finally:
        lua.execute("GetCursorPosition = AGPS_OLD_CUR UIParent.GetWidth = nil UIParent.GetHeight = nil")
        st.size, st.width, st.freeSize, st.point, st.locked, st.lockSize = was
        G.ApplySettings()


# (Kooki3z, in Blackrock Depths: "the elite/enemy-area circles don't respect the circle (and corner) edge fade": their
# fill's rows (G.LayAvoidedStrips) on the center map cut at its soft edge, each piece at its fade, none past it; the GPS
# map's whole as before)
@pytest.mark.parametrize("shape", ["circle", "square", "br"])
def test_the_enemy_and_elite_areas_fade_with_the_center_maps_edge(center, shape):
    lua, ns, c = center
    G, st = ns.GPS, ns.settings.gps
    st.centerMapShape = shape
    G.ApplySettings()
    _draw(lua, c)
    R = c.Canvas().GetWidth(c.Canvas()) / 2
    pool = lua.eval("{}")
    circles = lua.eval(f"{{ {{ 0, 0, {R * 1.6} }} }}")  # (an area over the whole map)
    n = c.LayAvoidedStrips(pool, 0, circles, c.AVOIDED_COLOR, R + 10, 1)
    assert n > 0
    F = c.CenterFade
    full = 0
    for i in range(1, n + 1):
        t = pool[i]
        x, y = t._pt[4], t._pt[5]
        f = t.agpsFade
        a_, b_ = F(x - t._w / 2, y), F(x + t._w / 2, y)
        assert f is not None and f > 0.02 and f == pytest.approx((a_ + 2 * F(x, y) + b_) / 4, abs=1e-9)
        assert f <= max(a_, b_, F(x, y)) + 1e-9  # (never more than the shape gives it: nothing whole past the edge)
        if f == 1:
            full += 1
            assert a_ >= 1 and b_ >= 1  # (whole only wholly inside the inner ring)
    assert full > 0
    # (the GPS map's own: whole rows, no fade)
    gp = lua.eval("{}")
    m = G.LayAvoidedStrips(gp, 0, circles, G.AVOIDED_COLOR, R + 10, 1)
    assert m > 0 and all(gp[i].agpsFade is None for i in range(1, m + 1))
    st.centerMapShape = "circle"
    G.ApplySettings()


def test_quest_areas_are_never_drawn_on_it(center):
    # (Kooki3z 2026-12-01 in Tanaris by the Tahonda Ruins, a screenshot: the quest areas' outlines and shading drew as
    # big tinted shapes and blue lines over the whole center map, "ignore quest areas for the center map". The GPS map
    # keeps them; the quest icons stay on both)
    lua, ns, c = center
    G, L, st = ns.GPS, ns.Layers, ns.settings.gps
    real = L.EachArea
    keep = (st.layerQuests, st.layerQuestAreas, st.layerQuestAreasMinimap)
    try:
        lua.execute("""
          local px, py = AGPS_NS.Geo.PlayerWorld()
          AGPS_AREA_AT = { px - 40, py - 20, px + 40, py + 20 }
        """)
        L.EachArea = lua.eval("""function(cont, cx, cy, reach, maps, fn, fillFn)
          local a = AGPS_AREA_AT
          fn(a[1], a[2], a[3], a[2])
          fn(a[3], a[2], a[3], a[4])
          if fillFn then fillFn(a[1], a[2], a[3], a[4]) end
        end""")
        st.layerQuests, st.layerQuestAreas, st.layerQuestAreasMinimap = True, True, True
        # (the GPS map: its outline and fill)
        G.Redraw()
        lua.execute("AGPS_T = AGPS_T + 3")
        G.Update()
        assert G.QuestAreasOn() and G.areaFillUsed >= 1
        # (the center map: none of either)
        assert not c.QuestAreasOn()
        _draw(lua, c)
        assert c.areaFillUsed == 0
        assert not any(f._shown for f in (c.areaFills or {}).values())
    finally:
        L.EachArea = real
        st.layerQuests, st.layerQuestAreas, st.layerQuestAreasMinimap = keep
