"""Frame budget: the GPS map opening out of the minimap square (and the window it grows into) never hitches.

Kooki3z, 2026-11-30, a recording: "a slight stutter when opening the gps map". Frame-stepped, the square's first frame
out held for two frames and the last one of the growing for another. By the slow client's instruction clock
(test_frame_budget's _VM_CLOCK) the frames as it opened, the square kept as the window grows (the default):

* the first opening after a login: the square's second map made in the key's frame (MakeMapClone, 75 ms), with the
  rest of G.ApplySettings and the first redraw 200 ms;
* every opening: the round buttons all fitted again at every size the window passed through (G.LayoutQuick from the
  top layer's OnSizeChanged: 8 ms a frame), and G.ApplySettings again in the animation's last frame, the second map's
  settings and its redraw with it (35-47 ms).

The game's own sizes here as the game has them: the frame's and the canvas's follow SetSize, and a size changed fires
OnSizeChanged (the stand-in's GetWidth is always 400, and it fires none); a frame's level is the one set.
"""

import pytest

from test_frame_budget import _VM_CLOCK, VM_PER_MS, VM_HOOK
from test_map_redraw import MM_SETUP

SIZES = """
  local f, top = AzerothGPSFrame, AGPS_TOP
  local WMT = getmetatable(f)
  local old = WMT.__index
  local set = old(f, 'SetSize')
  local own = {}
  WMT.__index = function(s, k) local m = own[k] if m then return m end return old(s, k) end
  -- (a level as set: the HUD's levels aren't walked again each time when they're where they were, as in the game)
  own.GetFrameLevel = function(s) return s._level or 5 end
  local function fire(w)
    local h = w._scripts.OnSizeChanged
    if h then h(w, w:GetWidth(), w:GetHeight()) end
  end
  own.SetSize = function(s, w, h)
    local was1, was2 = s._w, s._h
    set(s, w, h)
    if was1 ~= w or was2 ~= h then
      fire(s)
      if s == f then -- (what's laid on it: the canvas, the top layer)
        for _, k in ipairs(AGPS_WIDGETS) do
          if k._parent == f and k ~= f and not k._w then fire(k) end
        end
        fire(top)
      end
    end
  end
  f.GetWidth = function(s) return s._w or 400 end
  f.GetHeight = function(s) return s._h or 400 end
  f.GetSize = function(s) return s:GetWidth(), s:GetHeight() end
  f.GetRect = function(s) local p = s._pt or {} return p[4] or 100, p[5] or 100, s:GetWidth(), s:GetHeight() end
  for _, w in ipairs(AGPS_WIDGETS) do
    if w._parent == f and w ~= f then
      w.GetWidth = function(s) if s._w then return s._w end return f:GetWidth() - 6 end
      w.GetHeight = function(s) if s._h then return s._h end return f:GetHeight() - 6 end
    end
  end
  top.GetWidth = function() return f:GetWidth() - 6 end
  top.GetHeight = function() return f:GetHeight() - 6 end
"""

# (the game's timers, run as their time comes at the end of each frame; every shown frame's OnUpdate before)
FRAMES = """
  AGPS_TIMERS = {}
  C_Timer.After = function(d, fn) AGPS_TIMERS[#AGPS_TIMERS + 1] = { AGPS_T + (d or 0), fn } end
  AGPS_FRAME = function(dt)
    AGPS_T = AGPS_T + dt
    for i = 1, #AGPS_WIDGETS do
      local w = AGPS_WIDGETS[i]
      local f = w._scripts.OnUpdate
      if f and w._shown then f(w, dt) end
    end
    local due, keep = {}, {}
    for _, e in ipairs(AGPS_TIMERS) do if e[1] <= AGPS_T then due[#due + 1] = e else keep[#keep + 1] = e end end
    AGPS_TIMERS = keep
    for _, e in ipairs(due) do e[2]() end
  end
  AGPS_FITS = 0
  local G = AGPS_NS.GPS
  local fit = G.FitRoundButton
  G.FitRoundButton = function(...) AGPS_FITS = AGPS_FITS + 1 return fit(...) end
"""

KEY_FRAME_MS = 60  # the key's frame: the opening's own work and the first redraw (80 every time, 200 the first, before)
GROWING_MS = 8  # a frame of the growing with no redraw in it (12)
LAST_FRAME_MS = 25  # the animation's last frame, a redraw at the window's size in it (35-47)
DT = 1 / 60


@pytest.mark.parametrize("x, y, route", [(-5440.0, -2420.0, (-4800.0, -1100.0)),  # (Thousand Needles, the recording's)
                                         (1630.0, -4420.0, None)])  # (Orgrimmar)
def test_the_map_grows_out_of_the_square_without_a_hitch(x, y, route):
    pytest.importorskip("lupa.lua51")
    from azerothgps.gameharness import start
    lua, ns = start()
    G, st = ns.GPS, ns.settings.gps
    lua.execute(MM_SETUP)
    lua.execute("AzerothGPSFrame.SetFrameStrata = function(s, v) s._strata = v end "
                "Minimap.SetAlpha = function(s, a) s._alpha = a end")
    lua.globals().AGPS_TOP = G.topLayer
    lua.execute(SIZES)
    lua.execute(FRAMES)
    lua.execute(f"AGPS_POS[1], AGPS_POS[2], AGPS_POS[3] = {x}, {y}, 0")
    st.worldGrid = True  # (the players' default: the routes by the world grid)
    st.replaceMinimap, st.replaceMinimapKeepSquare, st.shown = True, True, True
    G.ApplySettings()
    if route:
        ns.Nav.SetStops(lua.eval(f"{{ {{ x = {route[0]}, y = {route[1]}, cont = 1, name = 'there' }} }}"), False, "red")
    frame = lua.eval("AGPS_FRAME")
    for _ in range(40):  # (the square drawn, the route worked out, a login's timers run)
        for _ in range(30):
            frame(DT)
        if not ns.Router.HasWork():
            break
    assert G.MinimapMode() and not G.mmState.expanded
    # the square's second map made ahead, a frame after the settings (not as the window first grows out of it)
    assert ns.mapClone, "the second map wasn't made ahead"
    undo = lua.eval(_VM_CLOCK)(VM_PER_MS, VM_HOOK)
    vm = lua.eval("function() return AGPS_VM end")
    try:
        lua.execute("AGPS_FITS = 0")
        a = vm()
        G.SetMinimapExpanded(True)
        frame(DT)
        key = (vm() - a) / VM_PER_MS
        frames, redraws = [], []
        while G.mmState.tween is not None and len(frames) < 120:
            n, a = ns.perf.redraw and ns.perf.redraw.n or 0, vm()
            frame(DT)
            frames.append((vm() - a) / VM_PER_MS)
            redraws.append((ns.perf.redraw.n or 0) > n)
        assert G.mmState.expanded and G.mmState.tween is None and not G.MinimapMode()
        quiet = [ms for ms, r in zip(frames, redraws) if not r]
        seen = f"the key's frame {key:.0f} ms; the growing's {', '.join(f'{ms:.0f}' for ms in frames)} ms"
        print(seen)
        assert key < KEY_FRAME_MS, seen
        assert quiet and max(quiet) < GROWING_MS, seen
        assert frames[-1] < LAST_FRAME_MS, seen
        # the round buttons as they were: the scale didn't change
        assert lua.eval("AGPS_FITS") == 0
        # and at their own anchors and size at the end, as G.ApplySettings puts them
        p = lua.eval("AzerothGPSFrame._pt")
        assert [p[i] for i in (1, 3, 4, 5)] == [st.point[i] for i in (1, 3, 4, 5)]
        assert (lua.eval("AzerothGPSFrame._w"), lua.eval("AzerothGPSFrame._h")) == tuple(G.MapSize())
    finally:
        undo()
    # and back into the square, as ever
    G.SetMinimapExpanded(False)
    for _ in range(40):
        frame(DT)
    assert G.MinimapMode() and lua.eval("AzerothGPSFrame._pt[1]") == "TOPRIGHT"



MARKS_MS = 5  # a redraw's marks with a player's years of saved nodes (37 ms before Layers.NodesNear)


def test_thousands_of_saved_nodes_don_t_slow_the_map_s_marks():
    # (Kooki3z 2026-11-30: "map opening stutter still happens on forever live ... tested
    # with all other addons off". Live's saved data held 7,291 herb and ore nodes on Kalimdor with Find Herbs and Ore's
    # Available on: every redraw of the marks walked them all, each one's skill checked before its place. With live's
    # saved data the opening's key frame was 100 ms on the slow client and the two redraws as the window grew 47 ms
    # each (24 and 9 now). Layers.NodesNear: only the nodes near, from a grid of cells, in the saved order.)
    pytest.importorskip("lupa.lua51")
    from azerothgps.gameharness import start
    lua, ns = start()
    lua.execute("""
      local list, seed = {}, 7
      local function rnd() seed = (seed * 1103515245 + 12345) % 2147483648 return seed / 2147483648 end
      for i = 1, 7300 do
        local herb = i % 2 == 0
        list[i] = { -9000 + rnd() * 17000, -7000 + rnd() * 10000, herb and "Peacebloom" or "Copper Vein",
          herb and "herb" or "ore", 1 }
      end
      for i = 1, 6 do list[#list + 1] = { 1630 + i * 20, -4420 - i * 15, "Peacebloom", "herb", 1 } end
      AGPS_NS.db.nodes = { [1] = list }
    """)
    st, L = ns.settings.gps, ns.Layers
    st.layerHerbs, st.layerOre = True, True
    nodes = ns.db.nodes[1]
    # (the same nodes as walking every one: those near, in the saved order; the whole continent in reach too)
    for cx, cy, reach in ((1630.0, -4420.0, 300.0), (0.0, 0.0, 2500.0), (-500.0, -2000.0, 20000.0)):
        got = [(n[1], n[2]) for n in L.NodesNear(nodes, cx, cy, reach).values()]
        want = [(n[1], n[2]) for n in nodes.values() if abs(n[1] - cx) <= reach and abs(n[2] - cy) <= reach]
        assert got == want, (cx, cy, reach)
    # (a node gathered: the grid built again, it found)
    lua.execute("local l = AGPS_NS.db.nodes[1] l[#l + 1] = { 1700, -4500, 'Silverleaf', 'herb', 1 }")
    assert any(n[3] == "Silverleaf" for n in L.NodesNear(nodes, 1630.0, -4420.0, 300.0).values())
    maps = lua.eval("{}")
    for avail in (True, False):
        st.nodeAvailable = avail
        L.Marks(1, 1630.0, -4420.0, 600.0, maps, None)  # (its caches made: the first one after a login)
        undo = lua.eval(_VM_CLOCK)(VM_PER_MS, VM_HOOK)
        vm = lua.eval("function() return AGPS_VM end")
        try:
            a = vm()
            marks = L.Marks(1, 1630.0, -4420.0, 600.0, maps, None)
            ms = (vm() - a) / VM_PER_MS
        finally:
            undo()
        assert ms < MARKS_MS, (avail, ms)
        names = [str(m[4]) for m in marks.values()]
        near = sum(1 for n in nodes.values() if abs(n[1] - 1630) <= 600 and abs(n[2] + 4420) <= 600)
        herbs = sum(1 for nm in names if nm in ("Peacebloom", "Copper Vein", "Silverleaf"))
        assert herbs == (0 if avail else near), (avail, herbs, near)  # (no skill: Available hides them all)


def test_an_opening_s_frames_are_in_debug_perf():
    # (Kooki3z 2026-12-01: the opening still hitched on the live client with the addon's own redraw parts short in his
    # /agps debug perf. Each opening's frames as the whole game took them, its drawing too, so the next capture tells
    # the game's own work from ours: "map opening" the longest per opening, its frames, and the key's frame of ours.)
    pytest.importorskip("lupa.lua51")
    from azerothgps.gameharness import start
    lua, ns = start()
    G, st = ns.GPS, ns.settings.gps
    lua.execute(MM_SETUP)
    lua.execute("AzerothGPSFrame.SetFrameStrata = function(s, v) s._strata = v end "
                "Minimap.SetAlpha = function(s, a) s._alpha = a end")
    lua.globals().AGPS_TOP = G.topLayer
    lua.execute(SIZES)
    lua.execute(FRAMES)
    st.replaceMinimap, st.replaceMinimapKeepSquare, st.shown = True, True, True
    G.ApplySettings()
    frame = lua.eval("AGPS_FRAME")
    for _ in range(60):
        frame(DT)
    for k in range(2):
        G.SetMinimapExpanded(True)
        while G.mmState.tween is not None:
            frame(DT)
        G.SetMinimapExpanded(False)
        for _ in range(60):
            frame(DT)
    p = ns.perf
    assert p["map opening"].n == 2 and p["map opening"].max == pytest.approx(DT * 1000)
    assert p["map opening: frames (whole game)"].n >= 2 * 10
    assert p["map opening: key frame (AzerothGPS)"].n == 2


def test_the_map_s_icons_aren_t_set_again_when_they_show_the_same():
    # (Kooki3z 2026-12-01: the opening still hitched on the live client, its "redraw: icons" up to 79 ms with the
    # addon's own Lua short in the harness. Each redraw set every map icon again: ns.SetIcon put the game icon back over
    # its sharp copy at its size, G.ScaledIcon loaded that again and G.RoundIcon anchored its mask and ring again, set
    # its crop and color: two texture changes and a dozen of the client's calls per icon, a hundred herbs and ore near
    # Orgrimmar on live. Now only what changed.)
    pytest.importorskip("lupa.lua51")
    from azerothgps.gameharness import start
    lua, ns = start()
    G, st = ns.GPS, ns.settings.gps
    lua.execute(MM_SETUP)
    lua.execute("AzerothGPSFrame.SetFrameStrata = function(s, v) s._strata = v end "
                "Minimap.SetAlpha = function(s, a) s._alpha = a end")
    lua.globals().AGPS_TOP = G.topLayer
    lua.execute(SIZES)
    lua.execute(FRAMES)
    lua.execute("AGPS_POS[1], AGPS_POS[2], AGPS_POS[3] = 1630.0, -4420.0, 0")
    lua.execute("""
      local list = {}
      for i = 1, 60 do
        local herb = i % 2 == 0
        list[i] = { 1500 + (i % 10) * 25, -4550 + math.floor(i / 10) * 40, herb and "Peacebloom" or "Copper Vein",
          herb and "herb" or "ore", 1 }
      end
      AGPS_NS.db.nodes = { [0] = list } -- (the harness's player: continent 0 there)
      AGPS_NS.Layers.SkillRanks = function() return { herb = 300, ore = 300 } end
    """)
    st.layerHerbs, st.layerOre, st.nodeAvailable = True, True, True
    st.replaceMinimap, st.replaceMinimapKeepSquare, st.shown = True, True, True
    G.ApplySettings()
    frame = lua.eval("AGPS_FRAME")
    for _ in range(60):
        frame(DT)
    G.SetMinimapExpanded(True)
    for _ in range(60):
        frame(DT)

    def icons():
        return list(lua.eval("""(function() local out = {}
          for _, w in ipairs(AGPS_WIDGETS) do
            if w._parent == AGPS_NS.GPS.poiLayer and w._shown and w.icon and w.icon.ring then out[#out + 1] = w.icon end
          end return out end)()""").values())

    first = icons()
    assert len(first) >= 30, len(first)  # (the nodes' game icons, round)
    lua.execute("""
      AGPS_CALLS = 0
      local function count(o, k)
        local f = o[k]
        o[k] = function(...) AGPS_CALLS = AGPS_CALLS + 1 return f(...) end
      end
      AGPS_COUNT = function(t)
        for _, k in ipairs({ "SetTexture", "SetTexCoord", "SetAtlas", "SetVertexColor", "ClearAllPoints",
                             "SetAllPoints", "GetTextureFileID" }) do count(t, k) end
        if t.ring then for _, k in ipairs({ "SetTexture", "SetVertexColor", "ClearAllPoints", "SetAllPoints",
                                             "GetTextureFileID" }) do count(t.ring, k) end end
        if t.roundMask then for _, k in ipairs({ "ClearAllPoints", "SetAllPoints" }) do count(t.roundMask, k) end end
      end
    """)
    for t in first:
        lua.globals().AGPS_COUNT(t)
    # (the icons gathered and placed again, the same ones showing: a layer's version moved on)
    n = ns.perf["redraw: icons"].n
    ns.Layers.version = ns.Layers.version + 1
    for _ in range(30):
        frame(DT)
    assert ns.perf["redraw: icons"].n > n  # (gathered and placed again)
    assert len(icons()) == len(first)
    assert lua.eval("AGPS_CALLS") == 0
