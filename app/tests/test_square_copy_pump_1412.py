"""One slice of route work a frame, with the minimap square's copy made (1.4.12, frame cost; the whole addon, gameharness).

Kooki3z's StutterAlert on 1.4.11: AzerothGPS 1.19 ms every frame over 11 hours of play, the top addon by far. With the
map as the minimap and the square kept (replaceMinimap, replaceMinimapKeepSquare: Kooki3z's own), the square's second
map (G.MakeSquareCopy) is made ahead after login. It is a whole map of its own, and its bare pump frame (G.pumpFrame,
for the searches while a map is hidden) was hidden only for the extra window and the center map: the copy, hidden
itself, pumped the route's searches every frame the first map pumped them from its own, two slices of route work a
frame (and the route's upkeep twice): a fresh route's frames ran 10-12 ms of route work, 5 here. Now no second map pumps (G.clone); the first map's frames do, as before.

The frames go by the slow client's instruction clock (test_frame_budget's _VM_CLOCK, VM_PER_MS)."""

import pytest

from test_frame_budget import _VM_CLOCK, VM_HOOK, VM_PER_MS

FPS = 60
SLICE_CAP_MS = 7  # (a fresh route's bigger slice, G.WARM_MS 5, and the pump's own; main: 10-12 ms, two slices)
FRAMES = """
  AGPS_PUMPS, AGPS_PUMP_VM = 0, 0
  AGPS_FRAME = function(dt)
    AGPS_T = AGPS_T + dt
    AGPS_PUMPS, AGPS_PUMP_VM = 0, 0
    for i = 1, #AGPS_WIDGETS do
      local w = AGPS_WIDGETS[i]
      local f = w._scripts.OnUpdate
      if f and w._shown then f(w, dt) end
    end
  end
"""


@pytest.fixture(scope="module")
def square():
    pytest.importorskip("lupa.lua51")
    from azerothgps.gameharness import start

    lua, ns = start(pre='UnitFactionGroup = function() return "Horde", "Horde" end; AGPS_LEVEL = 30')
    ns.Nav.FUN = False
    ns.CharDB().faction = "Horde"
    G = ns.GPS
    lua.execute(FRAMES)
    lua.execute("AGPS_MAP = 1441; AGPS_POS = { -5440.0, -2420.0, 1 }")  # (Thousand Needles)
    c = G.MakeSquareCopy()
    assert c is not None and c.clone and lua.eval("rawequal")(ns.mapClone, c)
    # (each run of the Router's pump counted, and its time on the slow client's clock)
    R = ns.Router
    lua.eval("""function(R)
      local pump = R.Pump
      R.Pump = function(...)
        AGPS_PUMPS = AGPS_PUMPS + 1
        local a = AGPS_VM or 0
        local x, y = pump(...)
        AGPS_PUMP_VM = AGPS_PUMP_VM + (AGPS_VM or 0) - a
        return x, y
      end
    end""")(R)
    return lua, ns, c


def test_the_square_copys_pump_frame_is_hidden(square):
    lua, ns, c = square
    assert ns.GPS.pumpFrame._shown is not False  # (the first map's: always shown)
    assert c.pumpFrame._shown is False, "the minimap square's copy pumps the route's searches too"


@pytest.mark.parametrize("shown", [True, False])
def test_one_slice_of_route_work_a_frame_with_the_square_copy_made(square, shown):
    lua, ns, c = square
    G, N, R = ns.GPS, ns.Nav, ns.Router
    st = ns.settings.gps
    st.shown, st.minimized = shown, None
    G.ApplySettings()
    frame = lua.eval("AGPS_FRAME")
    R.WARM, R.SYNC_WALKS = True, False  # (the game's way: the searches in the background)
    undo = lua.eval(_VM_CLOCK)(VM_PER_MS, VM_HOOK)
    try:
        for _ in range(FPS * 20):  # (the login's road data out of the way: its bigger slices aren't this test's)
            frame(1 / FPS)
            if not R.HasWork():
                break
        N.SetStops(lua.eval("{ { x = -4800.0, y = -1100.0, cont = 1, name = 'there' } }"), False, "red")
        most, worked, slices = 0, 0, []
        for _ in range(FPS * 4):
            frame(1 / FPS)
            n = int(lua.eval("AGPS_PUMPS"))
            most = max(most, n)
            if n:
                worked += 1
                slices.append(float(lua.eval("AGPS_PUMP_VM")) / VM_PER_MS)
        assert worked > FPS, "no route work to measure"
        slices.sort()
        median = slices[len(slices) // 2]
        print(f"map shown={shown}: pumps a frame at most {most}, route work a frame median {median:.2f} ms")
        assert most == 1, f"the route's searches pumped {most} times in one frame"
        assert median < SLICE_CAP_MS, f"route work {median:.1f} ms a frame (the fresh route's slice is G.WARM_MS)"
    finally:
        undo()
        R.WARM, R.SYNC_WALKS = False, True
        N.Clear()
