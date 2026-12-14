"""Weighing a plan's walks through the zones too high doesn't run one long background slice (1.4.12, frame cost).

The route's plan and its ride checks weigh each walk's straight line by the yards in zones too high for the player
(N.PlanYards: a look at the zone every N.PLAN_ZONE_STEP yards, Router.ZoneAt), remembering each pair. None of it looked
at the clock: after landing at Undercity (the 1.4.12 sweep's flight, Kooki3z's saved data) the route worked out again
and its ride checks ran background slices of 20-22 ms on the slow client, most of it in these looks. Now every
N.PLAN_ZONE_BREATHE looks it pauses past the slice's end, as the rest of the job does.

The slices go by the slow client's instruction clock (test_frame_budget's _VM_CLOCK), the work in PUMP_MS slices as in
game: each stays under PUMP_MS + MARGIN_MS (main: the one place's 195 walks ran in one slice). The yards are the same worked out
in slices as at once."""

import pytest

from test_frame_budget import VM_HOOK, VM_PER_MS, _VM_CLOCK

PUMP_MS = 4
MARGIN_MS = 2
# (one place's walks to the others, as the plan weighs them each place it looks from (N.Plan, a pause after each):
# Elwynn to spots all over the Eastern Kingdoms, through zones far too high for a level 1)
PAIRS = [(-9000.0, 500.0, -11000.0 + 1000.0 * i, -4000.0 + 500.0 * j) for i in range(15) for j in range(13)]

WEIGH = """function(N, pairs, shift)
  local out = {}
  for i, p in ipairs(pairs) do
    local yd, plain = N.PlanYards(0, p[1] + shift, p[2], p[3], p[4] + shift, false)
    out[i] = string.format("%.4f %.4f", yd, plain)
  end
  return table.concat(out, "; ")
end"""

QUEUE = """function(R, N, weigh, pairs, shift)
  AGPS_WEIGHED = nil
  R.Background("planweigh:" .. shift, function() return weigh(N, pairs, shift) end, function(r) AGPS_WEIGHED = r end)
end"""


@pytest.fixture(scope="module")
def game():
    pytest.importorskip("lupa.lua51")
    from azerothgps.gameharness import start

    lua, ns = start(pre='UnitFactionGroup = function() return "Alliance", "Alliance" end; AGPS_LVL = 1; '
                        'UnitLevel = function() return AGPS_LVL end')
    lua.execute("AGPS_T = 1000")
    assert ns.Router.RedZones()  # (zones too high for a level 1)
    return lua, ns


@pytest.mark.parametrize("shift", [0.5, 7.25])
def test_a_plan_s_walks_are_weighed_in_short_slices(game, shift):
    lua, ns = game
    R, N = ns.Router, ns.Nav
    weigh, queue = lua.eval(WEIGH), lua.eval(QUEUE)
    pairs = lua.eval("{" + ", ".join("{ %r, %r, %r, %r }" % p for p in PAIRS) + "}")
    pump = lua.eval("function(R, ms) local t = debugprofilestop() R.Pump(t + ms, debugprofilestop) "
                    "return debugprofilestop() - t end")
    undo = lua.eval(_VM_CLOCK)(VM_PER_MS, VM_HOOK)
    R.WARM, R.SYNC_WALKS = True, False  # (the game's way)
    at_once = weigh(N, pairs, shift)  # (outside a job: no pauses)
    # (the remembered pairs forgotten: they're kept for one set of zones too high, so another level's set and back)
    lua.execute("AGPS_LVL = 2")
    N.PlanYards(0, 0.0, 0.0, 10.0, 10.0, False)
    lua.execute("AGPS_LVL = 1")
    slices = []
    try:
        queue(R, N, weigh, pairs, shift)
        for _ in range(3000):
            lua.execute("AGPS_T = AGPS_T + 1 / 60")
            slices.append(pump(R, PUMP_MS))
            if lua.eval("AGPS_WEIGHED") is not None:
                break
    finally:
        undo()
        R.WARM, R.SYNC_WALKS = False, True
    weighed = lua.eval("AGPS_WEIGHED")
    assert weighed is not None
    print(f"{len(slices)} slices, longest {max(slices):.1f} ms (cap {PUMP_MS + MARGIN_MS})")
    assert max(slices) < PUMP_MS + MARGIN_MS
    assert weighed == at_once
