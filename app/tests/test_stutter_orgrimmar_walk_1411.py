"""Walking a route in Orgrimmar never does a frame's worth of work in one go (item 281, 1.4.11; Kooki3z 2026-12-10 on
the live client, the test build of 1.4.10, a guide's stop "Talk to Keldran near the Western exit of..." in Orgrimmar with
the city grid on: "getting heavy stuttering on this route". StutterAlert saw 54 frames of 50-77 ms in Orgrimmar walking,
34-66 ms of each AzerothGPS's, one every 0.5-1.5 s, no event in them: OnUpdate and timer work).

Walked offline on the slow client's instruction clock (test_frame_budget's), with the world grid and the city grid on:

- the floor followed (CityGrid.TrackFloor, through Nav.TrackCityZ, from the arrow's and the map's Nav.Status a few times
  a second): its walk over the grid from the last floors, a call a direction a surface, up to 29 ms a step with a floor
  held; Nav.AtLift's look for a lift near, every road's height within 10 yd (Router.HeightsNear) for one flag, 2-4 ms of
  each step; and Nav.CityGridFloorAt's flood of a new patch (CG.Buried), 45 ms, in the frame;
- a new route's swims job (Nav.GridWaterSpans in a background job): it looked at the slice's clock every 32 samples of a
  piece, and a city grid route's pieces are a few yards each, so never: 70-95 ms slices, one per route worked out again;
- the stairs on the route (Router.StairAt, CityGrid.StairAt): asked again of every piece, every 2 yd, by the arrow's stairs
  ahead on each new path and by the map's stairs icons on each icon refresh, 10-20 ms each time.

Now: the floor's walk the same walk, cheaper (CG.TrackFloor's answers unchanged); the lifts' roads alone; the flood in
a background job; the swims job pausing every 4 samples, across pieces; each piece's stairs kept."""

import math
import random

import pytest

from test_frame_budget import _VM_CLOCK, VM_HOOK, VM_PER_MS

pytest.importorskip("lupa.lua51")

VALLEY_OF_STRENGTH = (1630.0, -4380.0)
KELDRAN = (1781.5, -3997.1)  # (RestedXP's stop, AzerothGPS.lua's routeDebug)
STEP_MS = 10  # (a step of the floor followed: was up to 29 ms, and 45 with a new patch's flood)


@pytest.fixture(scope="module")
def game():
    from azerothgps.gameharness import start
    lua, ns = start(pre='UnitFactionGroup = function() return "Horde", "Horde" end; AGPS_LEVEL = 30')
    ns.CharDB().faction = "Horde"
    st = ns.settings.gps
    st.worldGrid, st.cityGrid = True, True
    ns.WorldGrid.Set(True)
    ns.CityGrid.Set(True)
    ns.Nav.FUN = False
    lua.execute(f"AGPS_MAP = 1454; AGPS_POS = {{ {VALLEY_OF_STRENGTH[0]}, {VALLEY_OF_STRENGTH[1]}, 1 }}; AGPS_T = 1000")
    return lua, ns


def _drain(lua, ns):
    lua.eval("function(R) while R.HasWork() do R.Pump(math.huge, function() return 0 end) end end")(ns.Router)


def _vm_ms(lua, fn, *args):
    undo = lua.eval(_VM_CLOCK)(VM_PER_MS, VM_HOOK)
    try:
        a = lua.eval("AGPS_VM")
        out = fn(*args)
        return (lua.eval("AGPS_VM") - a) / VM_PER_MS, out
    finally:
        undo()


def test_following_the_floor_walking_in_orgrimmar_takes_a_few_ms_a_step(game):
    """Walks round the Valley of Strength, up past the Cleft and along the east side (seeded), a step every 0.25 s as
    the game's looks come, each step measured as the game runs it (background jobs on, drained between steps)."""
    lua, ns = game
    N, CG, R = ns.Nav, ns.CityGrid, ns.Router
    rnd = random.Random(7)
    worst = (0, None)
    for sx, sy in ((1630.0, -4380.0), (1660.0, -4330.0), (1900.0, -4400.0)):
        CG.track = None
        N.ResetCityTrack()
        x, y, ang = sx, sy, rnd.random() * 6.28
        for step in range(70):
            ang += (rnd.random() - 0.5) * 0.8
            d = rnd.choice([0.3, 1.0, 1.5, 3.0])
            x, y = x + math.cos(ang) * d, y + math.sin(ang) * d
            lua.execute(f"AGPS_T = AGPS_T + 0.25; AGPS_POS[1], AGPS_POS[2] = {x}, {y}")
            R.WARM, R.SYNC_WALKS = True, False
            try:
                ms, _ = _vm_ms(lua, N.TrackCityZ, 1, x, y)
            finally:
                _drain(lua, ns)
                R.WARM, R.SYNC_WALKS = False, True
            if ms > worst[0]:
                worst = (ms, (sx, sy, step, round(x, 1), round(y, 1)))
    assert worst[0] <= STEP_MS, f"a step of the floor followed took {worst[0]:.1f} ms (start, step, spot: {worst[1]})"


def test_a_lift_near_is_the_same_answer_without_every_roads_height(game):
    """(Nav.AtLift: Router.LiftRoadNear, the lifts' roads alone, says what HeightsNear's `lift` said, at and round every
    lift road there is, and it never asks every road's height)"""
    lua, ns = game
    got = lua.eval("""function(ns)
      local R = ns.Router
      local n, lifts, diff = 0, 0, 0
      for _, cont in ipairs({ 0, 1, 10001 }) do
        R.HeightsNear(cont, 0, 0, 1)
        local g = R.DebugGraph and R.DebugGraph(cont)
        for _, e in pairs(g and g.e or {}) do
          if e[4] == R.SOURCE_LIFT then
            for i = 5, #e - 1, 2 do
              for dx = -12, 12, 4 do
                for dy = -12, 12, 4 do
                  local x, y = e[i] + dx, e[i + 1] + dy
                  local was = false
                  for _, h in ipairs(R.HeightsNear(cont, x, y, 10) or {}) do if h.lift then was = true end end
                  n = n + 1
                  if was then lifts = lifts + 1 end
                  if was ~= R.LiftRoadNear(cont, x, y, 10) then diff = diff + 1 end
                end
              end
            end
          end
        end
      end
      local real, asked = R.HeightsNear, 0
      R.HeightsNear = function(...) asked = asked + 1 return real(...) end
      local ok, err = pcall(ns.Nav.AtLift, 1, 1630.0, -4380.0)
      R.HeightsNear = real
      assert(ok, err)
      return n, lifts, diff, asked
    end""")(ns)
    n, lifts, diff, asked = got
    assert lifts > 50, f"only {lifts} spots by a lift of {n}: nothing tested"
    assert diff == 0, f"{diff} of {n} spots answered otherwise"
    assert asked == 0, "Nav.AtLift asked every road's height near"


def _keldran_route(lua, ns):
    N = ns.Nav
    lua.execute(f"AGPS_POS[1], AGPS_POS[2] = {VALLEY_OF_STRENGTH[0]}, {VALLEY_OF_STRENGTH[1]}")
    N.SetStops(lua.eval(f"{{ {{ x = {KELDRAN[0]}, y = {KELDRAN[1]}, cont = 1, name = 'Talk to Keldran' }} }}"), False,
               "red")
    r = N.Route(VALLEY_OF_STRENGTH[0], VALLEY_OF_STRENGTH[1], 1)
    assert r and r.parts and r.parts[1], "no route to Keldran"
    return r


def test_a_city_routes_swims_job_pauses_between_short_pieces(game):
    """(the swims of a part in a job, each piece a few yards: a look at the slice's clock every few samples across
    pieces, so a job past its slice pauses at once, not after the whole part)"""
    lua, ns = game
    r = _keldran_route(lua, ns)
    part = None
    for p in r.parts.values():
        if p.fz and p.pts and len(p.pts) >= 12:
            part = p
            break
    assert part is not None, "no grid part with floors on the route"
    got = lua.eval("""function(ns, part)
      local N, R = ns.Nav, ns.Router
      local fresh = {}
      for k, v in pairs(part) do fresh[k] = v end -- (its swims not kept yet)
      local longest, yd = 0, 0
      for j = 1, #fresh.pts / 2 - 1 do
        local d = math.sqrt((fresh.pts[2 * j + 1] - fresh.pts[2 * j - 1]) ^ 2 + (fresh.pts[2 * j + 2] - fresh.pts[2 * j]) ^ 2)
        if d > longest then longest = d end
        yd = yd + d
      end
      local over = R.SliceOver
      R.SliceOver = function() return true end -- (the slice always over: each look pauses)
      local pauses = 0
      local co = coroutine.create(function()
        for j = 1, #fresh.pts / 2 - 1 do N.SwimSpans(fresh, j) end
      end)
      local ok, err
      while true do
        ok, err = coroutine.resume(co)
        if not ok or coroutine.status(co) == "dead" then break end
        pauses = pauses + 1
      end
      R.SliceOver = over
      assert(ok, err)
      return pauses, longest, yd
    end""")(ns, part)
    pauses, longest, yd = got
    assert longest < 60, f"a piece {longest:.0f} yd long: not the short pieces this is about"
    assert yd > 40, f"only {yd:.0f} yd of grid walk"
    assert pauses >= yd / 2 / 8, f"{pauses} pauses over {yd:.0f} yd of short pieces (a sample every 2 yd)"


def test_the_routes_stairs_asked_again_on_a_new_path_are_kept(game):
    """(the arrow's stairs ahead, Turns.Stairs, worked out again on each new path, the map's stairs icons on each icon
    refresh: each piece's stairs kept, so the second look at the same pieces costs little and says the same)"""
    lua, ns = game
    T = ns.Turns
    r = _keldran_route(lua, ns)
    stairs = lua.eval("""function(T, r)
      local out = {}
      for _, f in ipairs(T.Stairs(T.Path(r), T.STAIR_CAP_HORIZON)) do
        out[#out + 1] = string.format("%.2f:%.2f:%d", f.s0, f.s1, f.dir)
      end
      return table.concat(out, " ")
    end""")
    first_ms, first = _vm_ms(lua, stairs, T, r)
    again_ms, again = _vm_ms(lua, stairs, T, r)
    assert again == first
    assert again_ms <= max(2.0, first_ms / 4), f"the stairs asked again took {again_ms:.1f} ms (first {first_ms:.1f})"
