"""The ground round a cave's map never goes black for a frame while its tiles are laid again (1.4.13).

Kooki3z's video 2026-12-15 (1.4.13 rollup on main 64527346): the map as the minimap, walking slowly at the Defias
Hideout's way in by Moonbrook (41.2, 79.1), the cave's art over the terrain. Every 1-4 s one frame had the terrain
round it black, some frames the cave's art gone too, only the route and the icons left.

A forced redraw (G.Redraw: a job done, an event) lays the tiles again. A lay for the same view (G.BeginBackLay: its
middle moved under G.STILL_PX) is placed on the tile layer shown, not the hidden one (#1455's "Same-view re-lay stays
on the visible tile layer", in 1.4.12). Past the frame's slice every tile not placed exactly as the new lay has it was
hidden till its turn, and a middle moved by a fraction of a pixel moves every tile: all of them hidden for a frame. Now
the rest of a same-view lay are left as the lay before had them for that view till their slice places them.

The frames go by the slow client's instruction clock (test_frame_budget's _VM_CLOCK), as in the game: sliced."""

import pytest

from test_frame_budget import _VM_CLOCK, VM_HOOK, VM_PER_MS
from test_stutter_expand_undercity_1412 import _visible_ground

pytest.importorskip("lupa.lua51")

FPS = 60
WAY_IN = (-11079.0, 1490.0)  # (the Defias Hideout's way in by Moonbrook, Westfall: Data/Caves.lua's cave35530)
INSIDE = (-11098.0, 1528.0)  # (a stop in the cave: its map shown over the terrain, G.RouteCave)


@pytest.fixture(scope="module")
def game():
    from azerothgps.gameharness import start
    lua, ns = start(pre='UnitFactionGroup = function() return "Alliance", "Alliance" end; AGPS_LEVEL = 20')
    ns.CharDB().faction = "Alliance"
    ns.Nav.FUN = False
    st = ns.settings.gps
    st.shown, st.minimized, st.arrow, st.arrowShown = True, None, False, False
    # (Kooki3z's: the map as the minimap, the seamless style, the insides' art)
    st.replaceMinimap, st.replaceMinimapKeepSquare, st.replaceMinimapSize = True, True, "large"
    st.style, st.interiors, st.texturedInteriors, st.zoom = "seamless", True, True, 300
    st.replaceMinimapCollapseOnMove = False
    lua.execute(f"AGPS_MAP = 1436; AGPS_POS = {{ {WAY_IN[0]}, {WAY_IN[1]}, 0 }}; AGPS_T = 1000; AGPS_VM = 0")
    lua.execute("""
      AGPS_TIMERS = {}
      C_Timer.After = function(s, f) AGPS_TIMERS[#AGPS_TIMERS + 1] = { AGPS_T + s, f } end
      AGPS_FRAME = function(dt)
        local due = {}
        for i = #AGPS_TIMERS, 1, -1 do
          if AGPS_TIMERS[i][1] <= AGPS_T then due[#due + 1] = table.remove(AGPS_TIMERS, i)[2] end
        end
        for _, f in ipairs(due) do f() end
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
          if f and shown(w) then f(w, dt) end
        end
      end
    """)
    ns.GPS.ApplySettings()
    return lua, ns


def _frame(lua):
    lua.execute(f"AGPS_T = AGPS_T + {1 / FPS}")
    lua.eval("AGPS_FRAME")(1 / FPS)


def _walk(lua, ns, yd_per_s, seconds, redraw_every):
    """Walks (yards a second, along y), G.Redraw every `redraw_every` frames; the frames where a shown map's visible
    ground tiles drop below both the frame before and the new lay's count, and how many same-view lays were sliced."""
    G = ns.GPS
    maps = [("the map", G), ("the square", ns.mapClone)]
    prev = {name: _visible_ground(lua, g) for name, g in maps if g and g.laidTiles}
    drops, same = [], 0
    for f in range(int(seconds * FPS)):
        if yd_per_s:
            lua.execute(f"AGPS_POS[2] = AGPS_POS[2] + {yd_per_s / FPS}")
        if f % redraw_every == 0:
            G.Redraw()
        _frame(lua)
        for name, g in maps:
            if not (g and g.laidTiles):
                continue
            if g.quadsPending and not g.quadLayerOld:  # (sliced on the layer shown: a same-view lay)
                same += 1
            n, want = _visible_ground(lua, g), len(g.laidTiles.quads)
            if n < min(prev.get(name, n), want):
                drops.append(f"frame {f}: {name} {prev.get(name)} -> {n} of {want} ({g.laidTiles.laidSig})")
            prev[name] = n
    return drops, same


def test_ground_round_a_cave_map_never_blank_walking_slowly(game):
    lua, ns = game
    G, R, N = ns.GPS, ns.Router, ns.Nav
    N.SetStops(lua.eval(f"{{ {{ x = {INSIDE[0]}, y = {INSIDE[1]}, z = 15, cont = 0, name = 'cave' }} }}"), False, "red")
    for _ in range(600):  # (the tests' way, at once: the route's own search isn't this test's)
        _frame(lua)
        if N.route:
            break
    assert N.route, "no route"
    R.WARM, R.SYNC_WALKS = True, False
    undo = lua.eval(_VM_CLOCK)(VM_PER_MS, VM_HOOK)
    try:
        for _ in range(60):
            for _ in range(FPS // 2):
                _frame(lua)
            if not R.HasWork():
                break
        for _ in range(3 * FPS):
            _frame(lua)
        lt = G.laidTiles
        assert lt and lt.laidSig.startswith("cave:cave35530:") and lt.laidSig.endswith(":terrain"), \
            f"not the Defias Hideout's map over the terrain: {lt and lt.laidSig}"
        assert len(lt.quads) > 500
        # (standing, and walking slowly: 0.3 yd/s moves the middle under G.STILL_PX between the redraws 1.5 s apart)
        drops, same = [], 0
        for speed in (0, 0.3):
            d, n = _walk(lua, ns, speed, 12, FPS * 3 // 2)
            drops += [f"{speed} yd/s, {x}" for x in d]
            same += n
        assert same > 0, "no same-view lay was sliced: not the case this is about"
        assert not drops, f"{len(drops)} frames with the ground blanked: " + "; ".join(drops[:6])
        # (and all of it placed in the end: every tile of the lay shown, none of the lay before's left)
        for _ in range(FPS):
            _frame(lua)
        assert not G.quadsPending
        assert _visible_ground(lua, G) == len(G.laidTiles.quads)
    finally:
        undo()
        R.WARM, R.SYNC_WALKS = False, True
        N.SetStops(lua.eval("{}"), False, "red")
