"""Standing still in Undercity with the floor not clear: no frame over budget, little garbage (1.4.12, item 1412-stutter).

Kooki3z's StutterAlert, 2026-12-13, 11 h of play on 1.4.11: AzerothGPS the top stutter source. Its 1.4.11 hitches were
all in Undercity with the map expanded, standing still: a 35-100 ms frame every 5 s, each 2-6 MB of Lua memory, and the
garbage collector's 50-215 MB sweeps (AzerothGPS's memory peaked at 556 MB, back to 71 MB after a sweep).

Undercity is a city level (ns.CityLevels) whose roads are stacked floor over floor. Where the roads near the player are
on several floors, Nav.TrackCityZ can't tell the floor and says nil. A building had a back-off for that (a failed look
not tried again for TRACK_EVERY, TRACK_STILL_EVERY standing still); a city level didn't. So every look of the arrow's
and the map's, a few a second, looked again: Router.HeightsNear over the 3 x 3 buckets round the player, 3,348 stretches
and a `seen` table of them, 12 ms on the slow client's clock. The city grid's floor walk (CityGrid.TrackFloor) ran
again on each look too. Now:

- a city level backs off like a building (Nav.TrackCityZ);
- Router.HeightsNear looks only at the buckets the circle reaches, leaves a stretch plainly out of reach before its
  distance, and needs no `seen` table (each stretch looked at in the first of the buckets it lies in): the same answer;
- CityGrid.TrackFloor keeps the floors of a player standing still for TRACK_STILL_EVERY, as Nav does (a fall, a swim or
  a landing looks again at once).

The frames go by the slow client's instruction clock (test_frame_budget's _VM_CLOCK, VM_PER_MS). On main the worst frame
standing there was 16 ms, and every frame averaged 1.35 ms and 12 KB; here 5.7 ms, 0.74 ms and 2.4 KB."""

import pytest

from test_frame_budget import _VM_CLOCK, VM_HOOK, VM_PER_MS

pytest.importorskip("lupa.lua51")

UNDERCITY = (1586.0, 239.0)  # (the Trade Quarter's ring, its roads on three floors: Kooki3z's spot, 12-13 01:58-02:04)
FPS = 60
CAP_MS = 8  # (main: 16 ms, a frame of 12-13 ms every 0.35 s)
AVG_MS = 1.0  # (main: 1.35 ms every frame)
AVG_KB = 6  # (main: 12 KB every frame, the collector's sweeps after)


@pytest.fixture(scope="module")
def game():
    from azerothgps.gameharness import start
    lua, ns = start(pre='UnitFactionGroup = function() return "Horde", "Horde" end; AGPS_LEVEL = 31')
    ns.CharDB().faction = "Horde"
    ns.Nav.FUN = False
    st = ns.settings.gps
    st.cityGrid = True
    ns.CityGrid.Set(True)
    st.shown, st.minimized, st.arrow, st.arrowShown = True, None, True, True
    lua.execute(f"AGPS_MAP = 1458; AGPS_POS = {{ {UNDERCITY[0]}, {UNDERCITY[1]}, 0 }}; AGPS_T = 1000")
    lua.execute("""
      AGPS_TIMERS = {}
      C_Timer.After = function(s, f) AGPS_TIMERS[#AGPS_TIMERS + 1] = { AGPS_T + s, f } end
      -- (a frame: the timers due, then every shown frame's OnUpdate, as the game runs them)
      AGPS_FRAME = function(dt)
        local due = {}
        for i = #AGPS_TIMERS, 1, -1 do
          if AGPS_TIMERS[i][1] <= AGPS_T then due[#due + 1] = table.remove(AGPS_TIMERS, i)[2] end
        end
        for _, f in ipairs(due) do f() end
        -- (only the widgets with an OnUpdate, the harness's own list where it keeps one: a map's thousands of tile
        -- textures walked each frame were counted on the slow client's clock as the addon's own time)
        if AGPS_RUN_ONUPDATES then AGPS_RUN_ONUPDATES(dt) return end
        for _, w in ipairs(AGPS_WIDGETS) do
          local f = w._scripts.OnUpdate
          if f and w._shown then f(w, dt) end
        end
      end
    """)
    ns.GPS.ApplySettings()
    return lua, ns


def _run(lua, ns, secs):
    """`secs` of frames standing still, the game's way: (worst ms, average ms, average KB) on the slow client's clock."""
    R = ns.Router
    R.WARM, R.SYNC_WALKS = True, False
    frame = lua.eval("AGPS_FRAME")
    undo = lua.eval(_VM_CLOCK)(VM_PER_MS, VM_HOOK)
    gc = lua.eval("collectgarbage")
    try:
        worst, total, kb = 0.0, 0.0, 0.0
        n = int(secs * FPS)
        for _ in range(n):
            lua.execute(f"AGPS_T = AGPS_T + {1 / FPS}")
            gc("stop")
            m0, a = gc("count"), lua.eval("AGPS_VM")
            frame(1 / FPS)
            ms = (lua.eval("AGPS_VM") - a) / VM_PER_MS
            kb += gc("count") - m0
            gc("restart")
            worst, total = max(worst, ms), total + ms
        return worst, total / n, kb / n
    finally:
        undo()
        lua.eval("function(R) while R.HasWork() do R.Pump(math.huge, function() return 0 end) end end")(R)
        R.WARM, R.SYNC_WALKS = False, True


def test_the_floor_is_not_clear_here(game):
    """(the case this is about: the roads near on several floors, no floor picked)"""
    lua, ns = game
    N = ns.Nav
    assert N.PlayerLevel(0) == 10001
    hs = ns.Router.HeightsNear(10001, *UNDERCITY, N.TRACK_YD)
    zs = sorted({round(float(h.z)) for h in hs.values()})
    assert len(zs) >= 2 and zs[-1] - zs[0] > N.TRACK_STEP, zs


def test_standing_still_in_undercity_no_frame_over_budget_and_little_garbage(game):
    lua, ns = game
    _run(lua, ns, 4)  # (settled: the roads, the city's grid read, the first looks)
    worst, avg, kb = _run(lua, ns, 8)
    print(f"standing still in Undercity: worst {worst:.1f} ms, every frame {avg:.2f} ms and {kb:.1f} KB")
    assert worst < CAP_MS, f"a frame of {worst:.1f} ms standing still"
    assert avg < AVG_MS, f"{avg:.2f} ms every frame standing still"
    assert kb < AVG_KB, f"{kb:.1f} KB of garbage every frame standing still"


def test_standing_still_the_roads_heights_are_looked_up_every_two_seconds_at_most(game):
    lua, ns = game
    lua.execute("""
      AGPS_HN_N = 0
      local R = AGPS_NS.Router
      AGPS_HN_REAL = R.HeightsNear
      R.HeightsNear = function(...) AGPS_HN_N = AGPS_HN_N + 1 return AGPS_HN_REAL(...) end
    """)
    try:
        _run(lua, ns, 10)
        n = lua.eval("AGPS_HN_N")
    finally:
        lua.execute("AGPS_NS.Router.HeightsNear = AGPS_HN_REAL")
    assert n <= 10 / ns.Nav.TRACK_STILL_EVERY + 2, f"the roads' heights looked up {n} times in 10 s standing still"


# (the old look, word for word but its results' order: every stretch of the 3 x 3 buckets round the spot)
_OLD = """function(R, cont, x, y, r)
  local g = R.DebugGraph(cont)
  local idx, B = g.segIndex, 50
  local out, seen = {}, {}
  local bx, by, reach = math.floor(x / B), math.floor(y / B), math.ceil(r / B)
  for kx = bx - reach, bx + reach do
    for ky = by - reach, by + reach do
      local b = idx[kx * 65536 + ky]
      for j = 1, b and #b - 2 or 0, 3 do
        local ei, i = b[j], b[j + 1]
        local sk = ei * 100000 + i
        if not seen[sk] then
          seen[sk] = true
          local e = g.e[ei]
          local ax, ay, cx, cy = e[i], e[i + 1], e[i + 2], e[i + 3]
          local vx, vy = cx - ax, cy - ay
          local L2 = vx * vx + vy * vy
          local t = L2 > 0 and math.max(0, math.min(1, ((x - ax) * vx + (y - ay) * vy) / L2)) or 0
          local dx, dy = ax + vx * t - x, ay + vy * t - y
          if dx * dx + dy * dy <= r * r then
            local at = b[j + 2] + math.sqrt(L2) * t
            local z
            if g.z then z = R.EdgeZ(g, ei, at) else z = R.RoadFloor(g, { edge = ei, along = at }) end
            if z then out[#out + 1] = ei * 100000 + i end
          end
        end
      end
    end
  end
  return out
end"""


@pytest.mark.parametrize("cont, x0, y0", [(10001, 1586.0, 239.0), (10001, 1620.0, 260.0), (1, 1630.0, -4380.0),
                                         (0, 1600.0, 240.0)])
def test_the_roads_heights_near_are_the_same_answer(game, cont, x0, y0):
    """(each stretch within r once, the same set as the old look's, round each spot and across bucket edges)"""
    lua, ns = game
    got = lua.eval("""function(R, old, cont, x0, y0)
      local g = R.DebugGraph and R.DebugGraph(cont)
      R.HeightsNear(cont, x0, y0, 8) -- (its index built)
      g = R.DebugGraph(cont)
      if not (g and g.segIndex and (g.z or g.nz)) then return -1, 0 end
      local spots, diff = 0, 0
      for dx = -60, 60, 7.5 do
        for dy = -60, 60, 7.5 do
          for _, r in ipairs({ 3, 8, 20, 49.9, 51 }) do
            local x, y = x0 + dx, y0 + dy
            local want = {}
            for _, k in ipairs(old(R, cont, x, y, r)) do want[k] = (want[k] or 0) + 1 end
            local n = 0
            for k in pairs(want) do n = n + 1 end
            -- (the new look's stretches: each result's edge, by its distance, counted against the old's)
            local hs = R.HeightsNear(cont, x, y, r) or {}
            local edges = {}
            for _, h in ipairs(hs) do edges[h.edge] = (edges[h.edge] or 0) + 1 end
            local wantEdges = {}
            for k in pairs(want) do
              local ei = math.floor(k / 100000)
              wantEdges[ei] = (wantEdges[ei] or 0) + 1
            end
            for ei, c in pairs(wantEdges) do if edges[ei] ~= c then diff = diff + 1 end end
            for ei, c in pairs(edges) do if wantEdges[ei] ~= c then diff = diff + 1 end end
            spots = spots + 1
          end
        end
      end
      return spots, diff
    end""")(ns.Router, lua.eval(_OLD), cont, x0, y0)
    spots, diff = got
    if spots == -1:
        pytest.skip(f"no road heights on level {cont} here")
    assert diff == 0, f"{diff} answers otherwise over {spots} looks"
