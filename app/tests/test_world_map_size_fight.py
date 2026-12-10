"""The world map window's saved size (`worldMapSize`, world-map mode) never fights another addon, or the game, that
sizes that window. A player's report relayed by Kooki3z (2026-12-10, 1.4.9.3, Spoken_Places installed): "the route
didn't show on map". The debug log: with the world map open, its size flipped between two sizes every frame (~0.12 s
at 10 fps), each flip a forced redraw, and it ended in "world map C stack overflow" through G.WorldMapChanged and our
OnSizeChanged hook on the map, with Spoken_Places' UI/MapPanel.lua:345 (a GetLeft in its own OnSizeChanged) in the
stack. G.SetUpWorldMap put the saved size back on every size change, so whatever else set a size was answered at once,
for good; and a size read in another addon's OnSizeChanged brings the next change back into ours at once, one call
deeper each time, till the stack ran out.

Now the saved size goes on as the map opens and as it's put back from maximized, met again only a few times in the
first second (the game's own layout as it opens), and G.WorldMapChanged never runs inside itself."""

import pytest

from test_hud_on_top import PRE
from test_world_map_host import SETUP as WM_SETUP
from test_world_map_resize_grip import GEOMETRY, WINDOW, WINDOW_UNDO

# Each size change as the game does it: the window's size set, then the OnSizeChanged scripts at once (our hook on
# its map first, G.HookWorldMap, then other addons' on the window), as a GetLeft in one of them makes the game do: a
# change made inside one comes straight back in, nested. Our own puts of the saved size counted (AGPS_APPLIES), and
# every size set (AGPS_SETS), with how deep the size changes went (AGPS_DEPTH_MAX).
SIZE_HOOKS = """
  local wm, G = WorldMapFrame, AGPS_NS.GPS
  AGPS_SIZE_HOOKS, AGPS_SETS, AGPS_DEPTH, AGPS_DEPTH_MAX, AGPS_APPLIES = {}, 0, 0, 0, 0
  wm.SetSize = function(s, w, h)
    AGPS_SETS = AGPS_SETS + 1
    if AGPS_SETS > 400 then error("C stack overflow") end -- (the game's own end to it, sooner)
    s._w, s._h = w, h
    AGPS_DEPTH = AGPS_DEPTH + 1
    AGPS_DEPTH_MAX = math.max(AGPS_DEPTH_MAX, AGPS_DEPTH)
    local ok, err = pcall(function()
      G.WorldMapChanged()
      for _, fn in ipairs(AGPS_SIZE_HOOKS) do fn(s) end
    end)
    AGPS_DEPTH = AGPS_DEPTH - 1
    if not ok then error(err, 0) end
  end
  AGPS_APPLY_WAS = G.ApplyWorldMapSize
  G.ApplyWorldMapSize = function(...)
    AGPS_APPLIES = AGPS_APPLIES + 1
    return AGPS_APPLY_WAS(...)
  end
"""
SIZE_HOOKS_UNDO = """
  AGPS_NS.GPS.ApplyWorldMapSize = AGPS_APPLY_WAS or AGPS_NS.GPS.ApplyWorldMapSize
  AGPS_SIZE_HOOKS, AGPS_APPLY_WAS = nil, nil
"""


@pytest.fixture(scope="module")
def game():
    pytest.importorskip("lupa.lua51")
    from azerothgps.gameharness import start
    lua, ns = start(pre=PRE + GEOMETRY)
    ns.Nav.FUN = False
    return lua, ns


@pytest.fixture
def window(game):
    """The world map closed, world-map mode on, a size saved from an earlier drag (705 x 464), our counters on."""
    lua, ns = game
    G, st = ns.GPS, ns.settings.gps
    lua.execute(WM_SETUP)
    lua.execute(WINDOW)
    lua.execute(SIZE_HOOKS)
    was = {k: st[k] for k in ("useWorldMap", "shown", "minimized", "worldMapSize")}
    st.shown, st.minimized, st.useWorldMap = True, None, True
    st.worldMapSize = lua.table_from([705, 464])
    lua.execute("WorldMapFrame._w, WorldMapFrame._h = 640, 420 AGPS_T = (AGPS_T or 0) + 2")
    G.lastError = None
    G.ApplySettings()
    yield lua, ns
    lua.execute("WorldMapFrame:Hide()")
    G.WorldMapChanged()
    lua.execute(SIZE_HOOKS_UNDO)
    lua.execute(WINDOW_UNDO)
    for k, v in was.items():
        st[k] = v
    G.WorldMapChanged()
    G.ApplySettings()


def _open(lua, ns):
    lua.globals().AzerothGPS_ToggleMap()  # (the show/hide key: the world map, ours in it)
    assert ns.GPS.WorldMapHosted()


def _size(lua):
    wm = lua.eval("WorldMapFrame")
    return round(wm.GetWidth(wm)), round(wm.GetHeight(wm))


def _ticks(lua, ns, n, dt=0.1, each=None):
    G = ns.GPS
    for _ in range(n):
        lua.execute(f"AGPS_T = AGPS_T + {dt}")
        if each:
            lua.execute(each)
        G.WorldMapTick()


def test_the_saved_size_goes_on_once_as_the_map_opens(window):
    lua, ns = window
    G = ns.GPS
    _open(lua, ns)
    assert _size(lua) == (705, 464)
    assert lua.eval("AGPS_APPLIES") == 1
    _ticks(lua, ns, 20)
    assert lua.eval("AGPS_APPLIES") == 1 and _size(lua) == (705, 464)
    assert tuple(G.MapSize()) == (700, 460)  # (ours at the map's size)
    assert G.lastError is None


def test_another_addon_sizing_the_window_in_its_own_on_size_changed_is_not_fought(window):
    """Spoken_Places' kind: its OnSizeChanged on the window reads the window's place (MapPanel.lua:345, a GetLeft), so a
    size change made meanwhile is in ours at once, nested. Here the other addon also wants a size of its own and puts
    it on in its OnSizeChanged: before, the saved size and its size went on in turn, each one call deeper, till the
    stack ran out ("C stack overflow", the player's log)."""
    lua, ns = window
    G = ns.GPS
    lua.execute("""
      table.insert(AGPS_SIZE_HOOKS, function(wm)
        local w, h = wm:GetWidth(), wm:GetHeight()
        if math.abs(w - 600) > 0.5 or math.abs(h - 500) > 0.5 then wm:SetSize(600, 500) end
      end)
    """)
    _open(lua, ns)
    _ticks(lua, ns, 30)
    assert G.lastError is None, G.lastError
    applies, sets, depth = lua.eval("AGPS_APPLIES"), lua.eval("AGPS_SETS"), lua.eval("AGPS_DEPTH_MAX")
    assert applies <= G.WORLD_MAP_SIZE_TRIES, (applies, sets)
    assert sets <= 2 * G.WORLD_MAP_SIZE_TRIES, sets
    assert depth <= 3, depth  # (never one call deeper per change)
    # (left at the other addon's size, ours laid over it)
    assert _size(lua) == (600, 500)
    assert tuple(G.MapSize()) == (595, 496)
    # (and nothing more once it's settled)
    lua.execute("AGPS_APPLIES, AGPS_SETS = 0, 0")
    _ticks(lua, ns, 30)
    assert lua.eval("AGPS_APPLIES") == 0 and lua.eval("AGPS_SETS") == 0


def test_another_addon_sizing_the_window_on_a_timer_is_not_fought(window):
    """An addon that puts its own size on the window from a timer, each frame: before, every one of its sizes was
    answered with the saved size, the window flipped between the two every frame, a forced redraw each time (the
    player's log: 364x465 and 475x4xx every ~0.12 s). Now the saved size is put on at most WORLD_MAP_SIZE_TRIES times
    as the map opens, then the window is the other addon's."""
    lua, ns = window
    G = ns.GPS
    _open(lua, ns)
    timer = "WorldMapFrame:SetSize(620, 470)"
    _ticks(lua, ns, 40, each=timer)
    assert G.lastError is None, G.lastError
    assert lua.eval("AGPS_APPLIES") <= (G.WORLD_MAP_SIZE_TRIES or 3) + 1  # (the open's, and its tries)
    lua.execute("AGPS_APPLIES = 0")
    _ticks(lua, ns, 40, each=timer)
    assert lua.eval("AGPS_APPLIES") == 0
    assert _size(lua) == (620, 470)
    assert tuple(G.MapSize()) == (615, 466)


def test_the_games_own_size_as_the_map_opens_is_met_and_maximized_and_back_puts_it_on_again(window):
    """The game laying its window out a frame after it opens (its own size put on after our OnShow): the saved size goes
    on again then, within the first second. Maximized and back: the saved size again."""
    lua, ns = window
    G = ns.GPS
    _open(lua, ns)
    lua.execute("AGPS_T = AGPS_T + 0.05 WorldMapFrame:SetSize(640, 420)")
    assert _size(lua) == (705, 464)
    assert lua.eval("AGPS_APPLIES") == 2
    # (maximized: the game's size, ours left alone; back to the window: the saved size)
    lua.execute("AGPS_T = AGPS_T + 3 WorldMapFrame.IsMaximized = function() return true end")
    lua.execute("WorldMapFrame:SetSize(1900, 1000)")
    assert _size(lua) == (1900, 1000) and lua.eval("AGPS_APPLIES") == 2
    lua.execute("WorldMapFrame.IsMaximized = function() return false end")
    lua.execute("WorldMapFrame:SetSize(640, 420)")
    assert _size(lua) == (705, 464) and lua.eval("AGPS_APPLIES") == 3
    # (a size change much later, by anyone: left as it is)
    lua.execute("AGPS_T = AGPS_T + 5 WorldMapFrame:SetSize(660, 430)")
    assert _size(lua) == (660, 430) and lua.eval("AGPS_APPLIES") == 3
    lua.execute("WorldMapFrame.IsMaximized = nil")
    assert G.lastError is None, G.lastError
