"""Walking in Ironforge: a lay's next slice and a fresh lay never both in one frame (1.4.12, item 1412-stutter).

Ironforge's inside map is laid out again every ~14 yd walked at the minimap's zoom. With #1409 a big lay's tiles are
placed over frames, a slice a frame within G.QUAD_SLICE_MS; the slice ran first in the map's frame, used the frame's
tile share, and the redraw's fresh lay came on top of it in the same frame: 17.6 ms frames on the slow client's clock
with Kooki3z's settings (the frame-cost lane's sweep, test/private-1412). Now in a frame the map may redraw in, the
slice waits till after the redraw (G.PUMP_QUADS_AFTER), which counts its lay against the share.

And past a frame's slice a texture isn't made only to be hidden: the first lay on a layer made all its ~900 in its first
slice's frame, 19.7 ms."""

import pytest

from test_frame_budget import _VM_CLOCK, VM_HOOK, VM_PER_MS

pytest.importorskip("lupa.lua51")

IRONFORGE = (-4918.0, -952.0)  # (the Great Forge's ring)
FPS = 60
SPEED = 21.0  # (yards a second: riding, a lay every ~0.7 s, the last one's slices still under way at the next)


@pytest.fixture(scope="module")
def game():
    from azerothgps.gameharness import start
    lua, ns = start(pre='UnitFactionGroup = function() return "Alliance", "Alliance" end; AGPS_LEVEL = 31')
    ns.CharDB().faction = "Alliance"
    ns.Nav.FUN = False
    st = ns.settings.gps
    st.cityGrid, st.buildingGrid = True, True
    ns.CityGrid.Set(True)
    st.shown, st.minimized, st.arrow, st.arrowShown = True, None, True, True
    # (Kooki3z's map: the minimap's, the seamless style, the insides' art)
    st.replaceMinimap, st.replaceMinimapKeepSquare, st.replaceMinimapSize = True, True, "large"
    st.style, st.interiors, st.texturedInteriors, st.zoom = "seamless", True, True, 500
    st.replaceMinimapCollapseOnMove = False
    lua.execute(f"AGPS_MAP = 1455; AGPS_POS = {{ {IRONFORGE[0]}, {IRONFORGE[1]}, 0 }}; AGPS_T = 1000")
    lua.execute("""
      AGPS_TIMERS = {}
      C_Timer.After = function(s, f) AGPS_TIMERS[#AGPS_TIMERS + 1] = { AGPS_T + s, f } end
      AGPS_FRAME = function(dt)
        local due = {}
        for i = #AGPS_TIMERS, 1, -1 do
          if AGPS_TIMERS[i][1] <= AGPS_T then due[#due + 1] = table.remove(AGPS_TIMERS, i)[2] end
        end
        for _, f in ipairs(due) do f() end
        if AGPS_RUN_ONUPDATES then AGPS_RUN_ONUPDATES(dt) return end
        for _, w in ipairs(AGPS_WIDGETS) do
          local f = w._scripts.OnUpdate
          if f and w._shown then f(w, dt) end
        end
      end
    """)
    # (the game's way from the first draw: big lays sliced, the searches in the background)
    ns.Router.WARM, ns.Router.SYNC_WALKS = True, False
    ns.GPS.ApplySettings()
    # (each frame's order: a slice that placed tiles ("slice"), a redraw that laid out afresh ("lay"))
    lua.eval("""function(G)
      AGPS_LOG = {}
      local pump, update = G.PumpQuads, G.Update
      G.PumpQuads = function(...)
        local p, from, lt = G.quadsPending, G.quadsPendingFrom, G.laidTiles
        local r = pump(...)
        if p and rawequal(G.laidTiles, lt) and lt and lt.quads == p
            and (G.quadsPending ~= p or G.quadsPendingFrom ~= from) then
          AGPS_LOG[#AGPS_LOG + 1] = "slice"
        end
        return r
      end
      G.Update = function(...)
        local lt = G.laidTiles
        local a, b, c = update(...)
        if not rawequal(G.laidTiles, lt) then AGPS_LOG[#AGPS_LOG + 1] = "lay" end
        return a, b, c
      end
    end""")(ns.GPS)
    return lua, ns


def _frame(lua, ns):
    lua.execute(f"AGPS_T = AGPS_T + {1 / FPS}; AGPS_LOG = {{}}")
    ns.GPS.mmState.activeAt = lua.eval("AGPS_T")
    lua.eval("AGPS_FRAME")(1 / FPS)
    return list(lua.eval("AGPS_LOG").values())


def _unplaced(lua, G):
    """Textures on either tile layer never placed (made, and only hidden)."""
    return lua.eval("""function(G)
      local n = 0
      for _, L in ipairs({ G.quadLayer or false, G.quadLayerB or false }) do
        for _, t in pairs(L and L.agpsPool or {}) do
          if t.qx == nil then n = n + 1 end
        end
      end
      return n
    end""")(G)


def test_walking_in_ironforge_no_slice_and_fresh_lay_in_one_frame(game):
    lua, ns = game
    G = ns.GPS
    undo = lua.eval(_VM_CLOCK)(VM_PER_MS, VM_HOOK)
    both, lays, sliced, unplaced = [], 0, 0, []
    # (a slice of the fewest tiles, G.QUAD_SLICE_CHECK: a lay under way for many frames, as with Kooki3z's ~1,500 tiles
    # and the square's lays sharing the frame's tile share, so the next fresh lay comes while one is still placed)
    slice_ms = G.QUAD_SLICE_MS
    G.QUAD_SLICE_MS = 0.01
    try:
        for i in range(FPS * 3):  # (the first lay, placed over frames)
            _frame(lua, ns)
            n = _unplaced(lua, G)
            if n:
                unplaced.append(f"settle frame {i}: {n}")
        for i in range(FPS * 24):
            step = SPEED / FPS * (1 if (i // (FPS * 3)) % 2 == 0 else -1)
            lua.execute(f"AGPS_POS[1] = AGPS_POS[1] + {step}")
            log = _frame(lua, ns)
            lays += log.count("lay")
            sliced += log.count("slice")
            if "lay" in log and "slice" in log[:log.index("lay")]:
                both.append(i)
            n = _unplaced(lua, G)
            if n:
                unplaced.append(f"walk frame {i}: {n}")
    finally:
        G.QUAD_SLICE_MS = slice_ms
        undo()
    print(f"Ironforge walked 24 s: {lays} fresh lays, {sliced} slices, {len(both)} frames with both")
    assert lays >= 4 and sliced, "no lays placed over frames walking: not the case this is about"
    assert not both, f"{len(both)} frames with a lay's slice placed and then a fresh lay on top (frames {both[:8]})"
    assert not unplaced, "textures made only to be hidden: " + "; ".join(unplaced[:6])
