"""A long walk's trip check doesn't run one long slice finding where the route comes into a city (1.4.12, frame cost).

Walking a 21 km route (Brill to Stormwind, flights and rides off), the trip is worked out again in the background every
N.TRIP_RECHECK_SECONDS. A leg into a capital is the Router's own route cut where it comes into the city's grid
(CityGrid's Leg, its Crossing): Crossing walked all 21 km every CG.SPLICE_STEP (2 yd) asking CityGrid.CityFor at each,
with no pause: one background slice of 50-55 ms on the slow client's clock, about every 12 s while walking. (The redraw
lane, #1417, found it under Router.Smooth's leg and the leg provider's Sched.PCall; the samples show CityGrid.Leg,
called directly, and its Crossing.) Now only the route's pieces that reach into the city's rectangle are looked at
yard by yard (CityFor is never the city outside it), with a pause between pieces in a background job.

The slices go by the slow client's instruction clock (test_frame_budget's _VM_CLOCK), the background work in PUMP_MS
slices between redraws as in game. A slice's time inside Crossing stays under PUMP_MS + MARGIN_MS (main: about 45 ms). The
crossings are the same with the pieces looked at all (CG.SPLICE_BOX false), and so are the legs."""

import math

import pytest

from test_frame_budget import VM_HOOK, VM_PER_MS

STEP_S = 0.2  # (a redraw while walking: GPS.GLIDE_HZ, 5 a second)
WALK_YD = 1.4  # (yards a step: 7 yd/s)
STEPS = 260
PUMP_MS, PUMPS = 6, 6  # (the background work between redraws: a slice in each of the frames between them)
MARGIN_MS = 3

# (test_frame_budget's _VM_CLOCK, and a stack sample of the running code every 4 counts: the instructions run inside
# Crossing, AGPS_CROSSING, each sample standing for the 4 counts before it)
_VM_CLOCK_SAMPLED = """(function(per_ms, every)
  AGPS_VM = 0
  AGPS_CROSSING = 0
  local sethook, create, clock = debug.sethook, coroutine.create, debugprofilestop
  local tb, find = debug.traceback, string.find
  local k = 0
  local function count()
    AGPS_VM = AGPS_VM + every
    k = k + 1
    if k % 4 == 0 and find(tb("", 2), "in function 'Crossing'", 1, true) then AGPS_CROSSING = AGPS_CROSSING + 4 * every end
  end
  sethook(count, "", every)
  coroutine.create = function(f)
    local co = create(f)
    sethook(co, count, "", every)
    return co
  end
  debugprofilestop = function() return AGPS_T * 1000 + AGPS_VM / per_ms end
  return function()
    sethook()
    coroutine.create, debugprofilestop = create, clock
  end
end)"""


@pytest.fixture(scope="module")
def walk():
    pytest.importorskip("lupa.lua51")
    from azerothgps.gameharness import start

    lua, ns = start()
    G, N = ns.GPS, ns.Nav
    N.FUN = False
    st = ns.settings.gps
    st.useFlights, st.avoidHighZones, st.avoidHostile = False, False, False
    for t in list((ns.Transports or lua.eval("{}")).values()):
        N.skipRides[N.RideKey(t)] = True
    lua.execute("AGPS_T = 1000")
    N.SetStops(lua.eval("{ { x = -8913, y = 554, cont = 0, name = 'Stormwind' } }"), False, "red")
    for _ in range(60):
        lua.execute("AGPS_T = AGPS_T + 3.5")
        G.Update()
    part = N.route.parts[1]
    pts = [(part.pts[i], part.pts[i + 1]) for i in range(1, len(part.pts), 2)]
    assert sum(math.dist(a, b) for a, b in zip(pts, pts[1:])) > 15000
    spots, cur, seg, left = [], pts[0], 0, 0.0
    while seg < len(pts) - 1 and len(spots) <= STEPS:
        while left > 0 and seg < len(pts) - 1:
            d = math.dist(cur, pts[seg + 1])
            if d <= left:
                cur, seg, left = pts[seg + 1], seg + 1, left - d
            else:
                f = left / d
                cur = (cur[0] + (pts[seg + 1][0] - cur[0]) * f, cur[1] + (pts[seg + 1][1] - cur[1]) * f)
                left = 0
        spots.append(cur)
        left += WALK_YD
    return lua, ns, spots[1:]


def test_walking_a_long_route_finds_where_it_comes_into_the_city_in_short_slices(walk):
    lua, ns, spots = walk
    G, R = ns.GPS, ns.Router
    pump = lua.eval("function(R, ms) return R.Pump(debugprofilestop() + ms, debugprofilestop) end")
    undo = lua.eval(_VM_CLOCK_SAMPLED)(VM_PER_MS, VM_HOOK)
    R.WARM, R.SYNC_WALKS = True, False  # (the game's way)
    crossing = []
    try:
        for x, y in spots:
            lua.execute(f"AGPS_T = AGPS_T + {STEP_S}; AGPS_POS[1], AGPS_POS[2] = {x}, {y}")
            G.Update()
            for _ in range(PUMPS):
                lua.execute("AGPS_CROSSING = 0")
                pump(R, PUMP_MS)
                if lua.eval("AGPS_CROSSING") > 0:
                    crossing.append(lua.eval("AGPS_CROSSING") / VM_PER_MS)
    finally:
        undo()
        R.WARM, R.SYNC_WALKS = False, True
    worst = max(crossing, default=0)
    print(f"{len(crossing)} slices ran Crossing, the most of one inside it {worst:.1f} ms")
    assert len(crossing) >= 2  # (the trip checked again on the way, its leg into Stormwind cut at the city)
    assert worst < PUMP_MS + MARGIN_MS, f"{worst:.1f} ms of one slice finding where the route comes into the city"


CROSS = """function(CG, R, cont, name, sx, sy, tx, ty)
  local own = R.RouteOwn(cont, sx, sy, tx, ty, {})
  local c = CG.City(name)
  local out = {}
  for _, box in ipairs({ false, true }) do
    CG.SPLICE_BOX = box
    for _, last in ipairs({ false, true }) do
      local x, y, z, i = CG.Crossing(own, cont, name, c, last)
      out[#out + 1] = string.format("%s %s %s %s", tostring(x), tostring(y), tostring(z), tostring(i))
    end
  end
  CG.SPLICE_BOX = true
  return out[1] .. " | " .. out[2], out[3] .. " | " .. out[4], #own.pts / 2
end"""

LEG = """function(CG, cont, sx, sy, tx, ty)
  local out = {}
  for _, box in ipairs({ false, true }) do
    CG.SPLICE_BOX = box
    local r = CG.Leg(cont, sx, sy, tx, ty, {})
    local s = {}
    for i = 1, type(r) == "table" and #r.pts or 0 do s[#s + 1] = string.format("%.6f", r.pts[i]) end
    for i = 1, type(r) == "table" and #r.kinds or 0 do s[#s + 1] = tostring(r.kinds[i]) end
    out[#out + 1] = type(r) == "table" and table.concat(s, ",") or tostring(r)
  end
  CG.SPLICE_BOX = true
  return out[1], out[2]
end"""

# (into and out of the capitals from their land round them: Stormwind from Goldshire and from Brill's way, Orgrimmar
# from Razor Hill, Ironforge from Kharanos, Thunder Bluff from Bloodhoof Village)
LEGS = [
    (0, "Stormwind City", -9460.0, 60.0, -8913.0, 554.0),
    (1, "Orgrimmar", 271.0, -4650.0, 1630.0, -4380.0),
    (0, "Ironforge", -5600.0, -480.0, -4900.0, -960.0),
    (1, "Thunder Bluff", -2300.0, -380.0, -1280.0, 120.0),
]


@pytest.mark.parametrize("leg", LEGS, ids=[l[1] for l in LEGS])
def test_the_crossings_and_legs_are_the_same(walk, leg):
    lua, ns, _ = walk
    CG, R = ns.CityGrid, ns.Router
    cont, name, sx, sy, tx, ty = leg
    full, boxed, n = lua.eval(CROSS)(CG, R, cont, name, sx, sy, tx, ty)
    assert n >= 2
    assert boxed == full, name
    full, boxed, _ = lua.eval(CROSS)(CG, R, cont, name, tx, ty, sx, sy)
    assert boxed == full, name
    if not CG.On():
        pytest.skip("city grid off")
    a, b = lua.eval(LEG)(CG, cont, sx, sy, tx, ty)
    assert a == b, name
    a, b = lua.eval(LEG)(CG, cont, tx, ty, sx, sy)
    assert a == b, name


def test_the_walk_s_own_crossing_is_the_same(walk):
    lua, ns, spots = walk
    sx, sy = spots[0]
    full, boxed, n = lua.eval(CROSS)(ns.CityGrid, ns.Router, 0, "Stormwind City", sx, sy, -8913.0, 554.0)
    assert n > 100
    assert "nil" not in boxed.split(" | ")[0]  # (it comes into the city)
    assert boxed == full
