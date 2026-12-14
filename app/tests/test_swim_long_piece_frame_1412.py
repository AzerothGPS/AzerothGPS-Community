"""1.4.12 perf sweep: a long piece's swims looked at in the frame stop at the frame's share partway along.

Nav.GridWaterSpans looks at a world grid piece's water every GRID_SWIM_STEP (2) yards. In the frame it stopped at
SWIM_FRAME_MS only between pieces, so one long piece was all looked at there: stepping off the boat at Rut'theran the
route's piece across the water cost 25-35 ms of the slow client's frame (Kooki3z's settings). Now partway along a piece
too: the rest, as past the share between pieces, in a background job, nothing kept meanwhile; once it's done, the same
swims as the at-once answer.

The frame check failed on main (6.6 ms for this 600 yd piece)."""

import pytest

from test_frame_budget import VM_HOOK, VM_PER_MS, _VM_CLOCK

FRAME_MS = 3.5  # the frame's look at this piece (SWIM_FRAME_MS 2, and up to 4 samples to the next look at the clock)
PIECE = (-5100.0, -3440.0, -5100.0, -2840.0)  # (600 yd up Loch Modan from its water: surface at 297.5)


def test_a_long_pieces_swims_in_the_frame_stop_at_the_frames_share():
    pytest.importorskip("lupa.lua51")
    from azerothgps.gameharness import start
    lua, ns = start()
    N, R = ns.Nav, ns.Router
    ns.settings.gps.worldGrid = True
    x1, y1, x2, y2 = PIECE
    piece = (f"{{ cont = 0, pts = {{ {x1}, {y1}, {x2}, {y2} }}, kinds = {{ {R.KIND_OFFROAD} }}, "
             "fz = { 297.5, 297.5 } }")
    try:
        want = N.SwimSpans(lua.eval(piece), 1)  # (the tests' way: at once; its tiles decoded here)
        assert want
        R.WARM, R.SYNC_WALKS = True, False
        lua.execute("AGPS_T = AGPS_T + 1")  # (a new frame: its share of the swims' looks unused)
        part = lua.eval(piece)
        undo = lua.eval(_VM_CLOCK)(VM_PER_MS, VM_HOOK)
        try:
            clock = lua.eval("function() return debugprofilestop() end")
            a = clock()
            first = N.SwimSpans(part, 1)
            took = clock() - a
        finally:
            undo()
        print(f"in the frame: {took:.1f} ms")
        assert took < FRAME_MS, f"a long piece's swims took {took:.1f} ms of the frame on the slow client"
        assert first is False and R.HasWork()  # (not yet: the rest in the background, nothing kept)
        clock = lua.eval("function() return debugprofilestop() end")
        while R.HasWork():
            R.Pump(clock() + 1, clock)
        got = N.SwimSpans(part, 1)
        assert got and [got[i] for i in range(1, len(got) + 1)] == [want[i] for i in range(1, len(want) + 1)]
    finally:
        R.WARM, R.SYNC_WALKS = False, True
        ns.settings.gps.worldGrid = False
