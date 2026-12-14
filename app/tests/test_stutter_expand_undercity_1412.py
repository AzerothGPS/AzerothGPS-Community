"""The map grown into the window and back in Undercity, no frame over budget (1.4.12, item 1412-stutter).

Kooki3z's StutterAlert, 2026-12-13, on 1.4.11: with the map as the minimap (replaceMinimap) a hitch on each press of the
expand key in Undercity, and on clicks on the map grown out. Undercity's map is its art and the thin black edge round it
(G.InteriorOutline): some 1,550 textures. A grow or a shrink changes the map's scale, so the art is laid out again and
every one of them placed again (DrawQuads), and with the square kept out while the window's grown
(replaceMinimapKeepSquare) the second map did the same in the same frame: 70 ms on the slow client's clock with
Kooki3z's settings. And with both maps shown, the background work (the roads, the routes) got two slices a frame.

Now a fresh lay's textures are placed within G.QUAD_SLICE_MS a frame, the art first and the rest (hidden till then) on
the frames after (not the center map's: its own budget); the two maps never both redraw in one frame (G.STAGGER_MAPS,
a map waiting one frame at most); and only the first map pumps the background work. Here, with the arrow off and the
floor clear (test_stutter_undercity_floor_1412 has that part), the worst frame of the grow and the shrink was 34 ms on
main and is 22 now.

The frames go by the slow client's instruction clock (test_frame_budget's _VM_CLOCK, VM_PER_MS). The arrow is off here:
its own cost standing in Undercity is test_stutter_undercity_floor_1412's."""

import pytest

from test_frame_budget import _VM_CLOCK, VM_HOOK, VM_PER_MS

pytest.importorskip("lupa.lua51")

UNDERCITY = (1546.0, 239.0)  # (the Trade Quarter's upper ring, its floor clear: the arrow's looks cheap here)
FPS = 60
CAP_MS = 30  # (main: 34 ms here)


@pytest.fixture(scope="module")
def game():
    from azerothgps.gameharness import start
    lua, ns = start(pre='UnitFactionGroup = function() return "Horde", "Horde" end; AGPS_LEVEL = 31')
    ns.CharDB().faction = "Horde"
    ns.Nav.FUN = False
    st = ns.settings.gps
    st.cityGrid, st.buildingGrid = True, True
    ns.CityGrid.Set(True)
    st.shown, st.minimized, st.arrow, st.arrowShown = True, None, False, False
    # (Kooki3z's map: the minimap's, its square kept out while grown, the seamless style, the insides' art)
    st.replaceMinimap, st.replaceMinimapKeepSquare, st.replaceMinimapSize = True, True, "large"
    st.style, st.interiors, st.texturedInteriors, st.zoom = "seamless", True, True, 500
    st.replaceMinimapCollapseOnMove = False
    lua.execute(f"AGPS_MAP = 1458; AGPS_POS = {{ {UNDERCITY[0]}, {UNDERCITY[1]}, 0 }}; AGPS_T = 1000")
    lua.execute("""
      AGPS_TIMERS = {}
      C_Timer.After = function(s, f) AGPS_TIMERS[#AGPS_TIMERS + 1] = { AGPS_T + s, f } end
      AGPS_WORK = 0
      AGPS_FRAME = function(dt)
        local due = {}
        for i = #AGPS_TIMERS, 1, -1 do
          if AGPS_TIMERS[i][1] <= AGPS_T then due[#due + 1] = table.remove(AGPS_TIMERS, i)[2] end
        end
        -- (the work timed: the scripts' and timers' own, not this loop's walk over the widgets)
        local a = AGPS_VM
        for _, f in ipairs(due) do f() end
        AGPS_WORK = AGPS_WORK + AGPS_VM - a
        local function shown(w)
          local n = 0
          while w and n < 40 do
            if w._shown == false then return false end
            w, n = w._parent, n + 1
          end
          return true
        end
        for i = 1, #AGPS_WIDGETS do
          local w = AGPS_WIDGETS[i]
          local f = w._scripts.OnUpdate
          if f and shown(w) then
            a = AGPS_VM
            f(w, dt)
            AGPS_WORK = AGPS_WORK + AGPS_VM - a
          end
        end
      end
    """)
    ns.GPS.ApplySettings()
    return lua, ns


def _frames(lua, ns, n, expanded=None):
    """n frames the game's way; the worst, in the slow client's ms."""
    frame = lua.eval("AGPS_FRAME")
    worst = 0.0
    for _ in range(n):
        lua.execute(f"AGPS_T = AGPS_T + {1 / FPS}")
        if expanded:
            ns.GPS.mmState.activeAt = lua.eval("AGPS_T")  # (the mouse over it: not gone back to the square)
        a = lua.eval("AGPS_WORK")
        frame(1 / FPS)
        worst = max(worst, (lua.eval("AGPS_WORK") - a) / VM_PER_MS)
    return worst


def _settle(lua, ns):
    """Frames till the background work's done (the roads, the city's grid): its own slices aren't this test's."""
    for _ in range(120):
        _frames(lua, ns, FPS // 2)
        if not ns.Router.HasWork():
            break
    _frames(lua, ns, FPS)


def _shown_quads(lua, ns):
    return lua.eval("""function(layer)
      local n = 0
      for i = 1, #AGPS_WIDGETS do
        local w = AGPS_WIDGETS[i]
        if w._parent == layer and w._kind == "Texture" and w._shown then n = n + 1 end
      end
      return n
    end""")(ns.GPS.quadLayer)


def test_growing_and_shrinking_the_map_in_undercity_no_frame_over_budget(game):
    lua, ns = game
    G, R = ns.GPS, ns.Router
    R.WARM, R.SYNC_WALKS = True, False
    undo = lua.eval(_VM_CLOCK)(VM_PER_MS, VM_HOOK)
    try:
        _settle(lua, ns)
        assert G.mmState.on, "the map isn't the minimap"
        worst = 0.0
        for on in (True, False, True, False):
            a = lua.eval("AGPS_VM")
            G.SetMinimapExpanded(on, True)  # (the key press, in its own frame)
            worst = max(worst, (lua.eval("AGPS_VM") - a) / VM_PER_MS)
            worst = max(worst, _frames(lua, ns, FPS * 2, on))
        print(f"the map grown and shrunk 4 times in Undercity: worst frame {worst:.1f} ms")
        assert worst < CAP_MS, f"a frame of {worst:.1f} ms growing or shrinking the map"
    finally:
        undo()
        R.WARM, R.SYNC_WALKS = False, True


def test_a_big_lay_is_placed_over_frames_and_all_of_it_shown(game):
    """(the art first; the rest within a few frames; then every texture laid out shown, none left hidden)"""
    lua, ns = game
    G, R = ns.GPS, ns.Router
    R.WARM, R.SYNC_WALKS = True, False
    undo = lua.eval(_VM_CLOCK)(VM_PER_MS, VM_HOOK)
    try:
        _settle(lua, ns)
        G.SetMinimapExpanded(True, True)
        sliced = False
        for _ in range(FPS):
            _frames(lua, ns, 1, True)
            if G.quadsPending:
                sliced = True
            elif sliced:
                break
        assert sliced, "Undercity's lay placed in one frame: not the case this is about"
        _frames(lua, ns, 5, True)
        assert not G.quadsPending, "textures still waiting a second on"
        want = len(G.laidTiles.quads)
        assert want > 500
        assert _shown_quads(lua, ns) == want
        G.SetMinimapExpanded(False, True)
        _frames(lua, ns, FPS)
    finally:
        undo()
        R.WARM, R.SYNC_WALKS = False, True


def test_the_tests_way_places_them_all_at_once(game):
    """(Router.SYNC_WALKS, the tests' default: one redraw places the whole lay, as before)"""
    lua, ns = game
    G = ns.GPS
    G.SetMinimapExpanded(True, True)
    G.Redraw()
    G.Update()
    assert not G.quadsPending
    assert _shown_quads(lua, ns) == len(G.laidTiles.quads)
    G.SetMinimapExpanded(False, True)


ROUTE_CAP_MS = 20  # (#1409's head: 31 ms here)


def _count_layouts(lua, ns):
    """Wraps both maps' G.LayoutUnderMap: a table of calls per map ("main", "clone"), and the undo."""
    return lua.eval("""function(G, C)
      local n, undo = { main = 0, clone = 0 }, {}
      for name, g in pairs({ main = G, clone = C or false }) do
        if g then
          local f = g.LayoutUnderMap
          g.LayoutUnderMap = function(...) n[name] = n[name] + 1 return f(...) end
          undo[#undo + 1] = function() g.LayoutUnderMap = f end
        end
      end
      return n, function() for _, u in ipairs(undo) do u() end end
    end""")(ns.GPS, ns.mapClone)


def test_with_a_route_growing_and_shrinking_stays_under_budget(game):
    """(Kooki3z 2026-12-13, with #1409: still a hitch on the expand key with a route. Both maps' tiles now share one
    frame's G.QUAD_SLICE_MS, their lay worked out counted in, and the two views' lays are drawn again, not laid out
    again: the second map's on being shown or put away, the first map's lay before (G.TilesForView))"""
    lua, ns = game
    G, R, N = ns.GPS, ns.Router, ns.Nav
    lua.execute("AGPS_VM = 0")
    N.SetStops(lua.eval("{ { x = 1780, y = 50, cont = 0, name = 'uc' } }"), False, "red")
    for _ in range(600):  # (the tests' way, at once: the route's own search isn't this test's)
        _frames(lua, ns, 1)
        if N.route:
            break
    assert N.route, "no route"
    R.WARM, R.SYNC_WALKS = True, False
    undo = lua.eval(_VM_CLOCK)(VM_PER_MS, VM_HOOK)
    try:
        _settle(lua, ns)
        worst = 0.0
        for on in (True, False, True, False):
            a = lua.eval("AGPS_VM")
            G.SetMinimapExpanded(on, True)
            worst = max(worst, (lua.eval("AGPS_VM") - a) / VM_PER_MS)
            worst = max(worst, _frames(lua, ns, FPS, on))
        print(f"with a route, the map grown and shrunk 4 times in Undercity: worst frame {worst:.1f} ms")
        assert worst < ROUTE_CAP_MS, f"a frame of {worst:.1f} ms growing or shrinking the map with a route"
        # (the same two views again: nothing laid out afresh, by either map, and all of the window's lay shown)
        n, undo_n = _count_layouts(lua, ns)
        try:
            for on in (True, False):
                G.SetMinimapExpanded(on, True)
                _frames(lua, ns, FPS, on)
        finally:
            undo_n()
        assert (n["main"], n["clone"]) == (0, 0), f"laid out again: {n['main']} by the map, {n['clone']} by the square's"
        G.SetMinimapExpanded(True, True)
        _frames(lua, ns, FPS, True)
        assert not G.quadsPending
        assert _shown_quads(lua, ns) == len(G.laidTiles.quads)
        G.SetMinimapExpanded(False, True)
        _frames(lua, ns, FPS)
    finally:
        undo()
        R.WARM, R.SYNC_WALKS = False, True
        N.SetStops(lua.eval("{}"), False, "red")


def test_moved_off_the_view_the_lay_is_worked_out_again(game):
    """(G.TilesForView only for the very view laid: walked off it, the window's map laid out afresh)"""
    lua, ns = game
    G = ns.GPS
    G.SetMinimapExpanded(True, True)
    G.Redraw()
    G.Update()
    G.SetMinimapExpanded(False, True)
    G.Redraw()
    G.Update()
    lua.execute("AGPS_POS[1] = AGPS_POS[1] + 40")
    n, undo_n = _count_layouts(lua, ns)
    try:
        G.SetMinimapExpanded(True, True)
        G.Redraw()
        G.Update()
    finally:
        undo_n()
        lua.execute("AGPS_POS[1] = AGPS_POS[1] - 40")
        G.SetMinimapExpanded(False, True)
    assert n["main"] >= 1


def _visible_ground(lua, g):
    """(the map's tiles a player sees: shown, on a tile layer that's shown, either of the two)"""
    return lua.eval("""function(g)
      local layers = {}
      for _, L in ipairs({ g.quadLayer or false, g.quadLayerB or false }) do
        if L and L._shown ~= false then layers[L] = true end
      end
      local n = 0
      for i = 1, #AGPS_WIDGETS do
        local w = AGPS_WIDGETS[i]
        if layers[w._parent] and w._kind == "Texture" and w._shown then n = n + 1 end
      end
      return n
    end""")(g)


def test_ground_tiles_never_blank_while_a_lay_is_placed(game):
    """(Kooki3z's video 2026-12-13 20:29, with #1409: in Undercity the ground round the city went black for 2-3 frames
    on each grow and shrink and every few steps walked, the city's art alone on black, and the window's first frame
    after the grow was empty. A sliced lay's tiles were hidden on the layer shown till their slice: now it's placed on
    the second layer, hidden, the first shown as it was, scaled to the view, till the new one is whole)"""
    lua, ns = game
    G, R, N = ns.GPS, ns.Router, ns.Nav
    lua.execute("AGPS_VM = 0")
    N.SetStops(lua.eval("{ { x = 1780, y = 50, cont = 0, name = 'uc' } }"), False, "red")
    for _ in range(600):
        _frames(lua, ns, 1)
        if N.route:
            break
    assert N.route, "no route"
    R.WARM, R.SYNC_WALKS = True, False
    undo = lua.eval(_VM_CLOCK)(VM_PER_MS, VM_HOOK)
    G.MakeSquareCopy()  # (made ahead or in parts where it is: whole now)
    maps = [("the map", G), ("the square", ns.mapClone)]
    drops, sliced = [], 0
    try:
        _settle(lua, ns)
        prev = {name: _visible_ground(lua, g) for name, g in maps}

        def frame(tag, on):
            nonlocal sliced
            _frames(lua, ns, 1, on)
            for name, g in maps:
                if not g.laidTiles:
                    continue
                if g.quadsPending:
                    sliced += 1
                n, want = _visible_ground(lua, g), len(g.laidTiles.quads)
                # (fewer than before is only the new lay, all of it placed: a smaller one)
                if n < min(prev[name], want):
                    drops.append(f"{tag}: {name} {prev[name]} -> {n} of {want}")
                old = g.quadLayerOld
                if old and old._shown is not False:
                    assert g.oldLaid.floor == g.laidTiles.floor, f"{tag}: {name} shows another floor's tiles"
                prev[name] = n

        for k, on in enumerate((True, False, True, False)):
            G.SetMinimapExpanded(on, True)
            for i in range(20):
                frame(f"toggle {k} frame {i}", on)
        G.SetMinimapExpanded(True, True)
        for i in range(150):
            if i % 10 == 0:
                lua.execute("AGPS_POS[1] = AGPS_POS[1] + 3")
            frame(f"walk frame {i}", True)
        # (the walk's last steps laid and placed: a map that keeps its tiles a little way past its view lays the last
        # step only when asked, so both are asked once; then on till neither has a lay under way)
        G.Redraw()
        ns.mapClone.Redraw()
        for i in range(FPS * 4):
            frame(f"stop frame {i}", True)
            if i >= FPS and not any(g.quadsPending or g.quadLayerOld is not None for _, g in maps):
                break
        backs = 0
        for i in range(FPS * 3):  # (standing still: the tiles laid again for the same view, a redraw asked for)
            if i % FPS == 0:
                G.Redraw()
                ns.mapClone.Redraw()
            frame(f"still frame {i}", True)
            backs += any(g.quadLayerOld is not None for _, g in maps)
        # (laid again for the same view: on the layer shown, the tiles placed alike left as they are, not all of them
        # placed again on the other one)
        assert backs == 0, f"{backs} frames standing still with a lay placed on the hidden layer"
        assert sliced, "no lay placed over frames: not the case this is about"
        assert not drops, f"{len(drops)} frames with ground tiles gone: " + "; ".join(drops[:6])
        for name, g in maps:
            for _ in range(FPS * 2):  # (a lay of its own now and then standing still: the one under way placed)
                _frames(lua, ns, 1, True)
                if not g.quadsPending and not g.quadLayerOld:
                    break
            assert not g.quadsPending and not g.quadLayerOld, f"{name}: a lay still being placed"
            assert _visible_ground(lua, g) == len(g.laidTiles.quads), f"{name}: not all of its lay shown"
        G.SetMinimapExpanded(False, True)
        _frames(lua, ns, FPS)
    finally:
        undo()
        lua.execute("AGPS_POS[1] = AGPS_POS[1] - 45")
        R.WARM, R.SYNC_WALKS = False, True
        N.SetStops(lua.eval("{}"), False, "red")


def test_another_floors_lay_is_never_kept_shown(game):
    """(the layer kept shown while a lay is placed is only ever the same place's and floor's, G.BeginBackLay: for
    another one it goes at once. An inside lay's floor is its laidSig but for the room, which changes every few steps
    along one of Undercity's rings with the same art laid)"""
    lua, ns = game
    G, R = ns.GPS, ns.Router
    R.WARM, R.SYNC_WALKS = True, False
    undo = lua.eval(_VM_CLOCK)(VM_PER_MS, VM_HOOK)
    try:
        _settle(lua, ns)
        G.SetMinimapExpanded(True, True)
        _frames(lua, ns, FPS, True)
        lua.execute("AGPS_POS[1] = AGPS_POS[1] + 30")  # (off the view laid: a fresh lay)
        for _ in range(FPS):
            _frames(lua, ns, 1, True)
            if G.quadLayerOld:
                break
        assert G.quadLayerOld, "no lay placed behind the one shown"
        same = lua.eval("function(a, b) return rawequal(a, b) end")
        old = G.quadLayerOld
        sig = G.oldLaid.floor
        assert sig and sig == G.laidTiles.floor
        G.BeginBackLay(sig)  # (the same one again: kept)
        assert same(G.quadLayerOld, old)
        G.BeginBackLay(sig + ":another floor")
        assert G.quadLayerOld is None and old._shown is False
        assert G.quadLayer._shown is not False
        _frames(lua, ns, FPS, True)
        assert _visible_ground(lua, G) == len(G.laidTiles.quads)
        G.SetMinimapExpanded(False, True)
        _frames(lua, ns, FPS)
    finally:
        undo()
        lua.execute("AGPS_POS[1] = AGPS_POS[1] - 30")
        R.WARM, R.SYNC_WALKS = False, True
