"""The square's second map's first redraw, drawn once hidden after the login, without a hitch (1.4.12, the load
hitches; the whole addon, gameharness).

The square's second map is made ahead after the login (G.PrewarmSquareCopy) and drawn once, hidden, the frame after
(so the window's first growing out of the square doesn't lay it all out). Replayed offline on the slow client's
instruction clock that redraw was 14 ms of a 16 ms frame: most of it the copy building again its own caches of the
game's data the first map had built long before (the buildings' buckets, the capitals with inside maps, the caves'
ways in). Now the second maps share the first's (G.SharedMemo).

The frames go by the slow client's instruction clock (test_frame_budget's _VM_CLOCK, VM_PER_MS)."""

import pytest

from test_frame_budget import _VM_CLOCK, VM_PER_MS, VM_HOOK
from test_map_redraw import MM_SETUP
from test_map_open_budget import FRAMES, SIZES

DRAW_MS = 9  # (the hidden first redraw; on main 14 ms)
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


def test_the_square_copys_hidden_first_redraw_reuses_the_first_maps_caches():
    lua, ns, frame = _game()
    G = ns.GPS
    undo = lua.eval(_VM_CLOCK)(VM_PER_MS, VM_HOOK)
    timed = lua.eval("""function(c)
      local up = c.Update
      c.Update = function(...)
        local a = AGPS_VM
        up(...)
        AGPS_DRAWN = (AGPS_VM - a) / %d
        c.Update = up
      end
    end""" % VM_PER_MS)
    try:
        G.ApplySettings()  # (the copy made ahead from here: G.PrewarmSquareCopy)
        for _ in range(40):
            frame(DT)
            if ns.mapClone and not lua.eval("AGPS_WRAPPED"):
                timed(ns.mapClone)
                lua.execute("AGPS_WRAPPED = true")
    finally:
        undo()
    drawn = lua.eval("AGPS_DRAWN")
    assert drawn is not None, "the second map wasn't drawn once ahead"
    print(f"the hidden first redraw {drawn:.1f} ms")
    assert drawn < DRAW_MS, f"the square copy's hidden first redraw ran {drawn:.1f} ms"
    # the caches are the first map's own tables
    same = lua.eval("function(c) return rawequal(c.interiorBuckets, AGPS_NS.GPS.interiorBuckets) end")
    assert same(ns.mapClone)
    G.SetCloneActive(True)
    assert ns.mapClone.cloneActive
