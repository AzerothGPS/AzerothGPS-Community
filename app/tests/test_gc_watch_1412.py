"""The addon's garbage given back without a tile decoded, in small steps (1.4.12, item 1412-stutter).

Kooki3z's StutterAlert on 1.4.11: the addon's memory at 556 MB, 71 MB after. The addon's only push on the collector
(WorldGrid's WG.GcStep, and its growth check that runs a whole cycle in the background past WG.GC_GROWTH_MB, item 59)
ran only after a world grid tile was decoded. The garbage of the redraws, of searches with no tile decoded, of the
quests' and farming's updates was left to the game's own steps. Now the growth check is looked at once every
WG.GC_CHECK_S too (WG.gcWatch), its cycle still in small steps in the background's slices, none in a fight.

Here the game's own collector is stopped (its steps lagging, as on the live client) and 64 MB of garbage made with no
tile decoded. The frames go by the slow client's instruction clock (test_frame_budget's _VM_CLOCK); a collector step,
C work the clock can't see, is counted as WorldGrid's own measure of it: a step of 256 was 7-9 ms on the slow client."""

import pytest

from test_frame_budget import _VM_CLOCK, VM_HOOK, VM_PER_MS

pytest.importorskip("lupa.lua51")

FPS = 60
CAP_MS = 8  # (a frame's whole work while the cycle runs)
STEP_MS_PER_KB = 9 / 256  # (WorldGrid's GC_STEP note: 256 was 7-9 ms on the slow client)


@pytest.fixture(scope="module")
def game():
    from azerothgps.gameharness import start
    lua, ns = start()
    lua.execute(f"""
      AGPS_COMBAT = false
      InCombatLockdown = function() return AGPS_COMBAT end
      local cg = collectgarbage
      AGPS_REALCG = cg
      collectgarbage = function(opt, arg)
        if opt == "step" then -- (its C work counted on the clock)
          AGPS_VM = (AGPS_VM or 0) + (arg or 0) * {STEP_MS_PER_KB * VM_PER_MS}
        end
        if opt == "collect" then AGPS_FULL = (AGPS_FULL or 0) + 1 end
        return cg(opt, arg)
      end
      AGPS_WORK, AGPS_WATCH = 0, 0
      AGPS_FRAME = function(dt)
        for i = 1, #AGPS_WIDGETS do
          local w = AGPS_WIDGETS[i]
          local f = w._scripts.OnUpdate
          if f and w._shown ~= false then
            local a = AGPS_VM
            f(w, dt)
            AGPS_WORK = AGPS_WORK + AGPS_VM - a
            if w == AGPS_NS.WorldGrid.gcWatch then AGPS_WATCH = AGPS_WATCH + AGPS_VM - a end
          end
        end
      end
    """)
    return lua, ns


def _frames(lua, n):
    frame = lua.eval("AGPS_FRAME")
    worst = 0.0
    for _ in range(n):
        lua.execute(f"AGPS_T = AGPS_T + {1 / FPS}")
        a = lua.eval("AGPS_WORK")
        frame(1 / FPS)
        worst = max(worst, (lua.eval("AGPS_WORK") - a) / VM_PER_MS)
    return worst


def _kb(lua):
    return lua.eval('AGPS_REALCG("count")')


@pytest.fixture()
def slow(game):
    lua, ns = game
    R, WG = ns.Router, ns.WorldGrid
    lua.execute('AGPS_REALCG("collect"); AGPS_REALCG("stop")')  # (the game's own steps lagging: none)
    R.WARM, R.SYNC_WALKS = True, False
    undo = lua.eval(_VM_CLOCK)(VM_PER_MS, VM_HOOK)
    _frames(lua, FPS)
    while R.HasWork():
        _frames(lua, FPS)
    WG.gcBase = _kb(lua)
    try:
        yield lua, ns
    finally:
        undo()
        R.WARM, R.SYNC_WALKS = False, True
        lua.execute('AGPS_COMBAT = false; AGPS_REALCG("restart"); AGPS_REALCG("collect")')


def _garbage(lua, mb):
    """mb MB of tables let go, no tile decoded (a redraw's, a search's)."""
    lua.execute(f"""
      local keep = {{}}
      for i = 1, {mb} * 1024 * 1024 / 72 do keep[i % 4096 + 1] = {{ i, i + 1 }} end
    """)


def test_garbage_with_no_tile_decoded_is_given_back_in_small_steps(slow):
    lua, ns = slow
    WG = ns.WorldGrid
    base = WG.gcBase
    _garbage(lua, 64)
    grown = (_kb(lua) - base) / 1024
    assert grown > WG.GC_GROWTH_MB, grown
    full = lua.eval("AGPS_FULL or 0")
    worst = _frames(lua, FPS * 20)
    left = (_kb(lua) - base) / 1024
    print(f"64 MB of garbage: {grown:.0f} MB grown, {left:.1f} MB left after 20 s, worst frame {worst:.1f} ms")
    assert left < WG.GC_GROWTH_MB, f"{left:.0f} MB still held 20 s on"
    assert worst < CAP_MS, f"a frame of {worst:.1f} ms giving it back"
    assert lua.eval("AGPS_FULL or 0") == full, "a whole collect in one frame"


def test_none_of_it_in_a_fight(slow):
    lua, ns = slow
    WG = ns.WorldGrid
    base = WG.gcBase
    lua.execute("AGPS_COMBAT = true")
    _garbage(lua, 64)
    held = _kb(lua)
    _frames(lua, FPS * 5)
    assert _kb(lua) >= held - 1024, "the collector stepped in a fight"
    lua.execute("AGPS_COMBAT = false")
    _frames(lua, FPS * 20)
    assert (_kb(lua) - base) / 1024 < WG.GC_GROWTH_MB


def test_the_once_a_second_look_costs_next_to_nothing(slow):
    lua, ns = slow
    lua.execute("AGPS_WATCH = 0")
    n = FPS * 10
    _frames(lua, n)
    per_frame = lua.eval("AGPS_WATCH") / VM_PER_MS / n
    print(f"the growth check: {per_frame * 1000:.2f} us a frame on the slow client")
    assert per_frame < 0.005  # (ms a frame)
