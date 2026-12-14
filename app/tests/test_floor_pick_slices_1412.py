"""Picking a floor's roads at a capital's stop doesn't run one long background slice (1.4.12, frame cost).

A route to or from a spot with a height in a capital (a stop's NPC, the player's own floor followed) takes the roads on
that floor, Router.OnFloor: each of the roads near (531 at Ironforge's Great Forge) moved to its stretch on the floor
(R.AtFloor, every point of a road that climbs), and with none near on the floor, the land's roads within
STOP_FLOOR_FAR by the ground under them (R.GroundEdges). None of it looked at the clock: 6.5-15 ms in one go on the slow
client, a background slice of 17-23 ms each time the route was worked out again walking to the Great Forge (the 1.4.12
sweep's Ironforge walk, Kooki3z's saved data). Now both look at the clock every R.FLOOR_BREATHE road points and every
R.FLOOR_BREATHE_ROADS roads, pausing past the slice's end.

The slices go by the slow client's instruction clock (test_frame_budget's _VM_CLOCK), the work in PUMP_MS slices as in
game. A slice's time inside OnFloor stays under PUMP_MS + MARGIN_MS (main: 8-15 ms). The roads picked are the same
worked out in slices as at once."""

import pytest

from test_frame_budget import VM_HOOK, VM_PER_MS

PUMP_MS = 4
MARGIN_MS = 2
SPOT = (-4893.0, -920.0)  # (by the Great Forge: the sweep's walk ends here)
# (heights there: the Hall of Thanes' way in at 400 with the stop's continent (no road near on it: the land's looked at
# too), and as the player's floor followed (no continent: the roads near alone))
CASES = [(400.0, 0), (400.0, None), (441.0, 0)]

# (test_frame_budget's _VM_CLOCK, and a stack sample every 4 counts: the instructions run inside OnFloor, AGPS_FLOOR)
_VM_CLOCK_SAMPLED = """(function(per_ms, every)
  AGPS_VM = 0
  AGPS_FLOOR = 0
  local sethook, create, clock = debug.sethook, coroutine.create, debugprofilestop
  local tb, find = debug.traceback, string.find
  local k = 0
  local function count()
    AGPS_VM = AGPS_VM + every
    k = k + 1
    if k % 4 == 0 and find(tb("", 2), "in function 'OnFloor'", 1, true) then AGPS_FLOOR = AGPS_FLOOR + 4 * every end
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

PICK = """function(R, x, y, z, cont)
  local list = R.NearestEdges(0, x, y)
  local out = R.OnFloor(R.DebugGraph(0), list, z, x, y, cont)
  local s = {}
  for _, c in ipairs(out) do
    s[#s + 1] = string.format("%d %.4f %.4f %.4f", c.edge, c.px or 0, c.py or 0, c.along or 0)
  end
  return #list .. ": " .. table.concat(s, "; ")
end"""

QUEUE = """function(R, pick, key, x, y, z, cont)
  AGPS_PICKED = nil
  R.Background(key, function() return pick(R, x, y, z, cont) end, function(r) AGPS_PICKED = r end)
end"""


@pytest.fixture(scope="module")
def ironforge():
    pytest.importorskip("lupa.lua51")
    from azerothgps.gameharness import start

    lua, ns = start(pre='UnitFactionGroup = function() return "Alliance", "Alliance" end')
    R = ns.Router
    lua.execute("AGPS_T = 1000")
    assert len(R.NearestEdges(0, *SPOT)) > 100  # (the road network built; a crowded spot)
    return lua, ns


@pytest.mark.parametrize("z,cont", CASES, ids=[f"z{int(z)}-{'stop' if c is not None else 'player'}" for z, c in CASES])
def test_a_floor_s_roads_are_picked_in_short_slices(ironforge, z, cont):
    lua, ns = ironforge
    R = ns.Router
    pick, queue = lua.eval(PICK), lua.eval(QUEUE)
    at_once = pick(R, SPOT[0], SPOT[1], z, cont)
    pump = lua.eval("function(R, ms) return R.Pump(debugprofilestop() + ms, debugprofilestop) end")
    undo = lua.eval(_VM_CLOCK_SAMPLED)(VM_PER_MS, VM_HOOK)
    R.WARM, R.SYNC_WALKS = True, False  # (the game's way)
    slices = []
    try:
        queue(R, pick, f"floorpick:{z}:{cont}", SPOT[0], SPOT[1], z, cont)
        for _ in range(3000):
            lua.execute("AGPS_FLOOR = 0; AGPS_T = AGPS_T + 1 / 60")
            pump(R, PUMP_MS)
            if lua.eval("AGPS_FLOOR") > 0:
                slices.append(lua.eval("AGPS_FLOOR") / VM_PER_MS)
            if lua.eval("AGPS_PICKED") is not None:
                break
    finally:
        undo()
        R.WARM, R.SYNC_WALKS = False, True
    picked = lua.eval("AGPS_PICKED")
    worst = max(slices, default=0)
    print(f"{len(slices)} slices ran OnFloor, the most of one inside it {worst:.1f} ms")
    assert picked is not None, "the floor pick never finished"
    assert slices, "OnFloor never ran"
    assert worst < PUMP_MS + MARGIN_MS, f"{worst:.1f} ms of one slice picking the floor's roads"
    assert picked == at_once  # (the same roads, worked out in slices)
