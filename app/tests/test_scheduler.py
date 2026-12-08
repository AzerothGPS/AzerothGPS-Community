"""The shared background scheduler (Scheduler.lua, 1.4.10 Track B item 10): one total a frame shared by priority, the
decoded map data's linger and memory cap, and no pause (coroutine.yield) inside a C call.

A background job is a coroutine. Lua 5.1, the game's, can't pause one inside a pcall, a sort's comparator, a gsub's
function or any other C call: "attempt to yield across metamethod/C-call boundary" (SPF's #717 and #803 were this). The
Router drops such a job without a word, so it shows only as a route that never comes. The last tests run background
routes in the whole addon under Lua 5.1 with every pcall, xpcall, sort and gsub watched, and fail on a pause inside one.
"""

from __future__ import annotations

import pytest

from azerothgps.paths import ADDON_DIR


def _sched_alone():
    from lupa import lua51

    lua = lua51.LuaRuntime()
    lua.execute("AGPS_T = 100 GetTime = function() return AGPS_T end")
    ns = lua.table()
    ns.settings = lua.eval("{ gps = {} }")
    src = (ADDON_DIR / "Scheduler.lua").read_text(encoding="utf-8")
    lua.eval("function(src) return assert(loadstring(src, '@Scheduler.lua')) end")(src)("AzerothGPS", ns)
    return lua, ns


def test_the_route_searches_keep_their_slice_and_the_rest_share_what_is_left():
    lua, ns = _sched_alone()
    S = ns.Sched
    assert S.Grant("routes", 1) == 1
    S.Spent("routes", 1, True)
    assert S.Grant("edges", 2) == 2
    S.Spent("edges", 2, True)
    assert S.Grant("center", 2) == 2  # (6 total: 1 + 2 + 2 spent, 1 left for the next)
    S.Spent("center", 2, True)
    assert S.Grant("areas", 2) == pytest.approx(1)
    S.Spent("areas", 1, True)
    assert S.Grant("gm2", 3) == S.FLOOR_MS  # (nothing left: the floor, never stopped)


def test_a_lower_job_running_first_leaves_the_higher_ones_their_slices():
    lua, ns = _sched_alone()
    S = ns.Sched
    # (a frame where every job said it has more work)
    for name, ms in (("routes", 5), ("center", 2), ("edges", 2), ("areas", 2), ("gm2", 3)):
        S.Grant(name, ms)
        S.Spent(name, 0.01, True)
    lua.execute("AGPS_T = AGPS_T + 0.016")
    # (next frame, GatherMate2's check runs first: the routes' 5, the center map's and the outline's 2 reserved)
    assert S.Grant("gm2", 3) == S.FLOOR_MS
    S.Spent("gm2", S.FLOOR_MS, True)
    assert S.Grant("routes", 5) == 5


def test_a_job_with_no_work_left_reserves_nothing():
    lua, ns = _sched_alone()
    S = ns.Sched
    S.Grant("routes", 5)
    S.Spent("routes", 0.1, False)  # (its queue emptied)
    lua.execute("AGPS_T = AGPS_T + 0.016")
    assert S.Grant("areas", 2) == 2


def test_a_job_asking_twice_without_the_clock_moving_starts_a_new_frame():
    # (the tests pump in a loop without moving GetTime: each pump a frame of its own, not one frame's budget shared)
    lua, ns = _sched_alone()
    S = ns.Sched
    for _ in range(20):
        assert S.Grant("routes", 1) == 1
        S.Spent("routes", 1, True)


def test_gentle_background_work_has_a_smaller_total():
    lua, ns = _sched_alone()
    S = ns.Sched
    ns.settings.gps.gentleBackground = True
    assert S.Total() == S.GENTLE_TOTAL_MS < S.TOTAL_MS
    S.Grant("routes", 2)
    S.Spent("routes", 2, True)
    assert S.Grant("edges", 2) == pytest.approx(S.GENTLE_TOTAL_MS - 2)


def _cache(lua, ns, name, nbytes):
    lua.execute(f"AGPS_CACHE_{name} = {nbytes}")
    ns.Sched.Cache(name, lua.eval(f"function() return AGPS_CACHE_{name} end"),
                   lua.eval(f"function(t) if AGPS_CACHE_{name} > t then AGPS_CACHE_{name} = t end end"))


def test_decoded_data_lingers_after_the_last_search_then_is_given_back():
    lua, ns = _sched_alone()
    S = ns.Sched
    _cache(lua, ns, "a", 3 * 1048576)
    S.Grant("routes", 1)
    S.Spent("routes", 1, False)  # (a search ran at 100)
    lua.execute("AGPS_T = 110")
    assert S.Sweep(True) == 0 and lua.eval("AGPS_CACHE_a") == 3 * 1048576  # (10 s after: kept)
    lua.execute(f"AGPS_T = {100 + S.LINGER_S + 1}")
    assert S.Sweep(True) == 3 * 1048576 and lua.eval("AGPS_CACHE_a") == 0
    assert S.stats.lingerFreed == 1


def test_decoded_data_is_kept_while_the_router_has_work():
    lua, ns = _sched_alone()
    S = ns.Sched
    _cache(lua, ns, "a", 1048576)
    ns.Router = lua.eval("{ HasWork = function() return true end }")
    lua.execute("AGPS_T = 1000")
    assert S.Sweep(True) == 0 and lua.eval("AGPS_CACHE_a") == 1048576


def test_the_caches_together_are_kept_under_the_cap_largest_first():
    lua, ns = _sched_alone()
    S = ns.Sched
    S.MEM_CAP_MB = 10
    _cache(lua, ns, "big", 9 * 1048576)
    _cache(lua, ns, "small", 3 * 1048576)
    S.SetLastBusy(100)  # (searching: not idle, the cap alone)
    S.Sweep(True)
    assert lua.eval("AGPS_CACHE_big") == 7 * 1048576
    assert lua.eval("AGPS_CACHE_small") == 3 * 1048576


def test_sched_pcall_marks_the_job_unable_to_pause_and_unmarks_it():
    lua, ns = _sched_alone()
    out = lua.eval("""function(S, ns)
      local seen = {}
      local co = coroutine.create(function()
        seen[#seen + 1] = ns.CanYield()
        S.PCall(function()
          seen[#seen + 1] = ns.CanYield()
          S.PCall(function() seen[#seen + 1] = ns.CanYield() end)
          seen[#seen + 1] = ns.CanYield()
        end)
        seen[#seen + 1] = ns.CanYield()
        local ok, a, b = S.PCall(function() return 1, nil end)
        seen[#seen + 1] = ok and a == 1 and b == nil
        local bad = S.PCall(function() error("x") end)
        seen[#seen + 1] = not bad and ns.CanYield()
      end)
      assert(coroutine.resume(co))
      seen[#seen + 1] = ns.CanYield() -- (the main thread)
      return seen
    end""")(ns.Sched, ns)
    assert [out[i] for i in range(1, len(out) + 1)] == [True, False, False, False, True, True, True, False]


def test_the_world_grids_tiles_are_a_registered_cache():
    src = (ADDON_DIR / "WorldGrid.lua").read_text(encoding="utf-8")
    assert 'Sched.Cache("world grid tiles", WG.TileBytesKept, WG.TrimTiles)' in src
    toc = (ADDON_DIR / "AzerothGPS.toc").read_text(encoding="utf-8").split()
    assert toc.index("Scheduler.lua") == toc.index("Core.lua") + 1  # (before every file that pauses)


def test_every_background_pump_asks_the_scheduler_for_its_slice():
    for name, job in (("GPSFrame.lua", '"routes"'), ("GPSFrame.lua", '"edges"'), ("CenterMap.lua", '"center"'),
                      ("Layers.lua", '"areas"'), ("Layers.lua", '"gm2"')):
        src = (ADDON_DIR / name).read_text(encoding="utf-8")
        assert f"Sched.Grant({job}" in src and f"Sched.Spent({job}" in src, (name, job)


# ------------------------------------------------------------------------------------------------ no pause in a C call
WATCH = r"""
AGPS_CDEPTH = setmetatable({}, { __mode = "k" })
AGPS_VIOLATIONS = {}
AGPS_RESUME_ERRORS = {}
local MAIN = {}
local function Key() return coroutine.running() or MAIN end
local function Enter() local k = Key() AGPS_CDEPTH[k] = (AGPS_CDEPTH[k] or 0) + 1 return k end
local function Leave(k) AGPS_CDEPTH[k] = AGPS_CDEPTH[k] - 1 end
local function Pass(k, ...) Leave(k) return ... end
local realPcall, realXpcall, realSort, realGsub = pcall, xpcall, table.sort, string.gsub
local realYield, realResume = coroutine.yield, coroutine.resume
pcall = function(f, ...) local k = Enter() return Pass(k, realPcall(f, ...)) end
xpcall = function(f, h) local k = Enter() return Pass(k, realXpcall(f, h)) end
table.sort = function(t, cmp)
  if not cmp then return realSort(t) end
  local k = Enter()
  realSort(t, cmp)
  Leave(k)
end
string.gsub = function(s, p, r, n)
  if type(r) ~= "function" then return realGsub(s, p, r, n) end
  local k = Enter()
  return Pass(k, realGsub(s, p, r, n))
end
coroutine.yield = function(...)
  local co = coroutine.running()
  if co and (AGPS_CDEPTH[co] or 0) > 0 then
    AGPS_VIOLATIONS[#AGPS_VIOLATIONS + 1] = debug.traceback("a pause inside a C call", 2)
  end
  return realYield(...)
end
coroutine.resume = function(co, ...)
  local function Check(ok, ...)
    if not ok then
      local err = tostring((...))
      if err:find("yield across", 1, true) or err:find("attempt to yield", 1, true) then
        AGPS_RESUME_ERRORS[#AGPS_RESUME_ERRORS + 1] = err
      end
    end
    return ok, ...
  end
  return Check(realResume(co, ...))
end
"""


@pytest.fixture(scope="module")
def watched():
    from azerothgps import gameharness

    lua, ns = gameharness.start(pre=WATCH)
    return lua, ns


def _found(lua):
    v = [lua.eval(f"AGPS_VIOLATIONS[{i}]") for i in range(1, int(lua.eval("#AGPS_VIOLATIONS")) + 1)]
    e = [lua.eval(f"AGPS_RESUME_ERRORS[{i}]") for i in range(1, int(lua.eval("#AGPS_RESUME_ERRORS")) + 1)]
    return v, e


def _pump_all(lua, ns, frames=4000):
    G, R = ns.GPS, ns.Router
    for _ in range(frames):
        if not R.HasWork():
            return True
        lua.execute("AGPS_T = AGPS_T + 0.02")
        G.PumpSearches()
    return not R.HasWork()


def test_a_leg_provider_that_routes_itself_no_longer_pauses_inside_the_routers_pcall(watched):
    # (Router.Route asks another addon's leg provider under a pcall. One that routes, or otherwise pauses, inside it
    # was "attempt to yield across metamethod/C-call boundary" in Lua 5.1: the leg dropped to the Router's own, said to
    # no one. Sched.PCall: no pause in there; the work goes on in the frame)
    lua, ns = watched
    R = ns.Router
    lua.execute("AGPS_PROVIDED = 0")
    R.SetLegProvider(lua.eval("""function()
      for i = 1, 4 do AGPS_NS.Router.Breathe(i, 1) end -- (a pause each step, were it able to)
      AGPS_PROVIDED = AGPS_PROVIDED + 1
      return nil
    end"""))
    R.WARM, R.SYNC_WALKS = True, False
    try:
        lua.execute("AGPS_VIOLATIONS = {} AGPS_RESUME_ERRORS = {}")
        R.Background("test:provider", lua.eval(
            "function() return AGPS_NS.Router.Route(0, 2254, 293, 2290, 330, {}) end"))
        assert _pump_all(lua, ns)
        v, e = _found(lua)
        assert not v and not e, (v[:2], e[:2])
        assert lua.eval("AGPS_PROVIDED") >= 1  # (it ran to its end)
    finally:
        R.SetLegProvider(None)
        R.WARM, R.SYNC_WALKS = False, True
        R.Reset()


@pytest.mark.parametrize("grid", [False, True], ids=["router", "world-grid"])
@pytest.mark.parametrize("stops", [
    [(2254.0, 293.0, 0), (1830.0, 1580.0, 0)],  # (Brill to Undercity's ruins and the roads round)
    [(2254.0, 293.0, 0), (2620.0, -540.0, 0)],  # (Brill into the hills, off the roads)
])
def test_background_routes_never_pause_inside_a_c_call(watched, stops, grid):
    lua, ns = watched
    N, R = ns.Nav, ns.Router
    R.WARM, R.SYNC_WALKS = True, False
    was = ns.settings.gps.worldGrid
    ns.settings.gps.worldGrid = grid
    ns.WorldGrid.Reset()
    try:
        lua.execute("AGPS_VIOLATIONS = {} AGPS_RESUME_ERRORS = {}")
        (x0, y0, c0), (x1, y1, c1) = stops
        lua.execute(f"AGPS_POS[1], AGPS_POS[2], AGPS_POS[3] = {x0}, {y0}, {c0}")
        N.SetStops(lua.eval(f"{{ {{ x = {x1}, y = {y1}, cont = {c1}, name = 'test' }} }}"))
        for _ in range(6):
            _pump_all(lua, ns)
            N.Status(x0, y0, c0)
        v, e = _found(lua)
        assert not v and not e, (v[:2], e[:2])
        if grid:
            assert ns.WorldGrid.stats.searches > 0  # (the grid's own searches ran, in the background)
            # (its decoded tiles given back once the searches have been idle LINGER_S)
            S = ns.Sched
            assert ns.WorldGrid.TileBytesKept() > 0
            S.SetLastBusy(float(lua.eval("AGPS_T")) - S.LINGER_S - 1)
            S.Sweep(True)
            assert ns.WorldGrid.TileBytesKept() == 0
    finally:
        N.Clear()
        ns.settings.gps.worldGrid = was
        ns.WorldGrid.Reset()
        R.WARM, R.SYNC_WALKS = False, True
        R.Reset()
