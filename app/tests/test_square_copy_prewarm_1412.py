"""The square's second map made ahead after a login without a hitch (1.4.12, the load hitches; the whole addon,
gameharness).

With the map replacing the minimap and the square kept as the window grows (the default), the square's second map
is made ahead after the login (G.PrewarmSquareCopy), so the window's first growing out of it doesn't make it. Replayed
offline on the slow client's instruction clock that was one frame of ~19 ms half a second after the login (its
G.Init: every button, panel and layer of a whole map, made at once) and its first redraw, hidden, the frame after.
Now its making is spread over frames (G.InitBreathe: a pause between the parts of G.Init when it is made ahead,
G.SQUARE_COPY_PART_MS a frame), and it is drawn the frame after it is done, as before.

The frames go by the slow client's instruction clock (test_frame_budget's _VM_CLOCK, VM_PER_MS)."""

import pytest

from test_frame_budget import _VM_CLOCK, VM_PER_MS, VM_HOOK
from test_map_redraw import MM_SETUP
from test_map_open_budget import FRAMES, SIZES

CAP_MS = 17  # (a frame of its making; on main 27 ms, its G.Init in one go. Its hidden first redraw, the frame after it is
# made, ~16 ms, the same as on main: the map's redraw, not its making)
DT = 1 / 60


def _game():
    pytest.importorskip("lupa.lua51")
    from azerothgps.gameharness import start

    lua, ns = start()
    G, st = ns.GPS, ns.settings.gps
    lua.execute(MM_SETUP)
    lua.execute("AzerothGPSFrame.SetFrameStrata = function(s, v) s._strata = v end "
                "Minimap.SetAlpha = function(s, a) s._alpha = a end")
    lua.globals().AGPS_TOP = G.topLayer
    lua.execute(SIZES)
    lua.execute(FRAMES)
    lua.execute("AGPS_POS[1], AGPS_POS[2], AGPS_POS[3] = 1630.0, -4420.0, 0")
    # (the square on, first without its copy made ahead: the square's own first frames' work done before)
    st.replaceMinimap, st.replaceMinimapKeepSquare, st.shown = True, False, True
    G.ApplySettings()
    frame = lua.eval("AGPS_FRAME")
    for _ in range(90):
        frame(DT)
    assert G.mmState.on and not ns.mapClone
    lua.execute("AGPS_NS.Router.WARM = false")
    st.replaceMinimapKeepSquare = True
    return lua, ns, frame


def test_the_square_copy_is_made_ahead_over_frames_none_over_the_cap():
    lua, ns, frame = _game()
    G = ns.GPS
    undo = lua.eval(_VM_CLOCK)(VM_PER_MS, VM_HOOK)
    vm = lua.eval("function() return AGPS_VM end")
    frames = []
    try:
        G.ApplySettings()  # (the copy made ahead from here: G.PrewarmSquareCopy)
        for _ in range(40):
            a = vm()
            frame(DT)
            frames.append((vm() - a) / VM_PER_MS)
    finally:
        undo()
    c = ns.mapClone
    assert c, "the second map wasn't made ahead"
    assert not c.cloneActive
    worst = max(frames)
    print(f"the worst frame {worst:.1f} ms: {', '.join(f'{m:.1f}' for m in frames[:12])}")
    assert worst < CAP_MS, f"a frame of the second map's making ran {worst:.1f} ms"
    G.SetCloneActive(True)  # (whole: it shows as the window grows out of the square, as before)
    assert c.cloneActive


def test_asked_for_while_it_is_being_made_it_is_finished_at_once():
    lua, ns, frame = _game()
    G = ns.GPS
    undo = lua.eval(_VM_CLOCK)(VM_PER_MS, VM_HOOK)  # (with a clock: made in parts)
    try:
        G.ApplySettings()
        frame(DT)
        frame(DT)
        c = G.MakeSquareCopy()  # (the window grows out of the square now)
    finally:
        undo()
    same = lua.eval("function(c) return rawequal(AGPS_NS.mapClone, c) end")
    assert c and same(c)
    G.SetCloneActive(True)
    assert c.cloneActive
    for _ in range(10):  # (its parts' timer, still due, does nothing now)
        frame(DT)
    assert same(c)
