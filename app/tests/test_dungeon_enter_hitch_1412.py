"""Entering a dungeon without a hitch: the usual way through worked out in the background (1.4.12, the load hitches;
the whole addon, gameharness).

Replayed offline, the first frame inside Ragefire Chasm ran 202 ms on the slow client's clock: the map's first redraw
of the dungeon drew its usual way through (G.SuggestedPath), and that built the dungeon's roads (the Router's
BuildGraph) and routed to each boss in turn, in the frame. Now, in a frame of the game's, the way is worked out in a
background job (the Router's slices, pausing) and drawn when it lands (G.SUGGESTED_LATER); none meanwhile.

The frames go by the slow client's instruction clock (test_frame_budget's _VM_CLOCK, VM_PER_MS), the same on every
machine and run."""

import pytest

from test_frame_budget import _VM_CLOCK, VM_HOOK, VM_PER_MS

DM = 20036  # the Deadmines' level (test_instances')
RFC = 20389  # Ragefire Chasm's
ASK_MS = 5  # (the redraw's ask: on main 100-200 ms, the dungeon's roads built in it)
SLICE_MS = 5  # (a background slice's end, R.Pump's)
OVER_MS = 6  # (how far past its end a slice may run)


def _game():
    pytest.importorskip("lupa.lua51")
    from azerothgps.gameharness import start

    lua, ns = start()
    ns.Nav.FUN = False
    return lua, ns


def _flat(t):
    return [t[i] for i in range(1, len(t) + 1)] if t else []


@pytest.fixture(scope="module")
def wanted():
    """The ways through, worked out at once (the tests' way)."""
    lua, ns = _game()
    return {inst: _flat(ns.GPS.SuggestedPath(inst)[0]) for inst in (DM, RFC)}


@pytest.mark.parametrize("inst", [DM, RFC])
def test_a_dungeons_way_through_is_worked_out_in_slices_not_in_the_redraws_frame(inst, wanted):
    lua, ns = _game()
    G, R = ns.GPS, ns.Router
    assert len(wanted[inst]) > 20
    undo = lua.eval(_VM_CLOCK)(VM_PER_MS, VM_HOOK)
    R.WARM, R.SYNC_WALKS = True, False  # (the game's way)
    try:
        a = lua.eval("AGPS_VM")
        first = _flat(G.SuggestedPath(inst)[0])
        asked = (lua.eval("AGPS_VM") - a) / VM_PER_MS
        pump = lua.eval("""function(R, ms)
          local a = AGPS_VM
          R.Pump(debugprofilestop() + ms, debugprofilestop)
          return AGPS_VM - a
        end""")
        worst, n = 0, 0
        for _ in range(40):  # (a few rounds: a search still out is asked again 2 s on)
            while R.HasWork() and n < 20000:
                worst = max(worst, pump(R, SLICE_MS) / VM_PER_MS)
                n += 1
            lua.execute("AGPS_T = AGPS_T + 2.1")
            got = _flat(G.SuggestedPath(inst)[0])
            if not R.HasWork():
                break
        print(f"the redraw's ask {asked:.1f} ms; {n} slices, the worst {worst:.1f} ms")
        assert asked < ASK_MS, f"the redraw's ask ran {asked:.1f} ms (the way through worked out in its frame)"
        assert first == [] or first == wanted[inst]
        assert got == wanted[inst]
        assert worst < SLICE_MS + OVER_MS, f"a slice of {worst:.1f} ms as the way through was worked out"
    finally:
        undo()
        R.WARM, R.SYNC_WALKS = False, True


def test_with_the_knob_off_its_worked_out_in_the_frame(wanted):
    lua, ns = _game()
    G, R = ns.GPS, ns.Router
    R.WARM, R.SYNC_WALKS = True, False
    try:
        G.SUGGESTED_LATER = False
        assert len(_flat(G.SuggestedPath(DM)[0])) > 20
    finally:
        G.SUGGESTED_LATER = True
        R.WARM, R.SYNC_WALKS = False, True
