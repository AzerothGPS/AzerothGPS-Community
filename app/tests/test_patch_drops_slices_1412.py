"""A fine patch's drop links are added round the background job's pauses (1.4.12, frame cost).

A fine patch's grid (FinePatch's FP.Grid, built in BuildingGrid's BG.Later job the first time a walk reads it) is
decoded and its model walls cut with pauses, but its drop links (BG.AddDrops, 1.4.11) were added in one go: the
Barrens patch's 701 drops were most of a 20 ms background slice of a multi-stop route's first search on the slow
client (sweep round 2's multi-stop, Kooki3z's saved data). Now BG.AddDrops pauses every BG.DROPS_BREATHE drops.

The slices go by the slow client's instruction clock (test_frame_budget's _VM_CLOCK), the work in PUMP_MS slices as in
game: each stays under PUMP_MS + MARGIN_MS (main: the drops ran past it in one). The links are the same built in slices
as at once."""

import pytest

from test_frame_budget import VM_HOOK, VM_PER_MS, _VM_CLOCK

PUMP_MS = 4
MARGIN_MS = 2
PLACE = 59  # (Kalimdor's patch with the most drops: 701, by the Crossroads' road south)

LINKS = """function(g)
  local s = {}
  for i, L in ipairs(g.links) do
    s[i] = string.format("%d %d %d %.4f %.4f", L.a, L.b, L.kind, L.cost, L.drop or 0)
  end
  return g.drops .. "/" .. #g.links .. ": " .. table.concat(s, ";")
end"""

SETUP = """function(place)
  local FP = AGPS_NS.FinePatch
  local b = AGPS_NS.FinePatchBoxes[1]
  local reg = FP.Region(1, b[1] + 1, b[2] + 1)
  local p = reg.places[place]
  local g = FP.Grid(p, function() end) -- (decoded: the drops and walls are what's built again)
  return p, g
end"""

QUEUE = """function(R, FP, p)
  AGPS_BUILT = nil
  p.grid = nil
  R.Background("patchdrops", function() return FP.Grid(p, R.Breathe) end, function(g) AGPS_BUILT = g end)
end"""


@pytest.fixture(scope="module")
def game():
    pytest.importorskip("lupa.lua51")
    from azerothgps.gameharness import start

    lua, ns = start()
    lua.execute("AGPS_T = 1000")
    return lua, ns


def test_a_patch_s_drops_are_added_in_short_slices(game):
    lua, ns = game
    R = ns.Router
    p, at_once = lua.eval(SETUP)(PLACE)
    links = lua.eval(LINKS)
    want = links(at_once)
    assert at_once.drops > 500
    pump = lua.eval("function(R, ms) local t = debugprofilestop() R.Pump(t + ms, debugprofilestop) "
                    "return debugprofilestop() - t end")
    undo = lua.eval(_VM_CLOCK)(VM_PER_MS, VM_HOOK)
    R.WARM, R.SYNC_WALKS = True, False  # (the game's way)
    slices = []
    try:
        lua.eval(QUEUE)(R, ns.FinePatch, p)
        for _ in range(3000):
            lua.execute("AGPS_T = AGPS_T + 1 / 60")
            slices.append(pump(R, PUMP_MS))
            if lua.eval("AGPS_BUILT") is not None:
                break
    finally:
        undo()
        R.WARM, R.SYNC_WALKS = False, True
    built = lua.eval("AGPS_BUILT")
    assert built is not None
    print(f"{len(slices)} slices, longest {max(slices):.1f} ms (cap {PUMP_MS + MARGIN_MS})")
    assert max(slices) < PUMP_MS + MARGIN_MS
    assert links(built) == want
