"""A steady arrow near stairs (Kooki3z's 1.4.7 test video: "reduce the jitteryness of the arrow"): Arrow.lua's floor
tilt with a margin (A.FloorTilt's `last`) and held (A.Hold), the color held, and the aim's way smoothed (A.AimStep)
while the player's own turning stays at once."""

import math

import pytest

from test_arrow_floor_tilt import _path, _player_floor, _real_player_floor
from test_arrow_to_stop import STOP, _route, _shown, game  # noqa: F401


def _stairs_at(lua, ns, yd):
    """A walk east from (100, 100) with stairs down starting `yd` ahead (rounded down to 5 yd: a point every 5)."""
    n = int(yd // 5) + 1
    return _path(lua, ns, [10] * n + [6, 2, 2, 2])


def test_the_floor_tilt_has_a_margin(game):  # noqa: F811
    lua, ns = game
    A = ns.Arrow
    assert A.FloorTilt(_stairs_at(lua, ns, 20), 100.0, 100.0, 0, 0) == -1  # (from 20 yd)
    far = _stairs_at(lua, ns, 25)
    assert A.FloorTilt(far, 100.0, 100.0, 0, 0) == 0  # (not yet: level)
    assert A.FloorTilt(far, 100.0, 100.0, 0, -1) == -1  # (shown already: kept to 25 yd)
    assert A.FloorTilt(far, 100.0, 100.0, 0, 1) == 0  # (only the way it was)
    assert A.FloorTilt(_stairs_at(lua, ns, 30), 100.0, 100.0, 0, -1) == 0  # (past the margin)


def test_a_stops_floor_has_a_margin(game):  # noqa: F811
    lua, ns = game
    A, N, st = ns.Arrow, ns.Nav, ns.settings.gps
    st.arrowToStop = True
    try:
        px, py = _route(lua, ns)  # (the stop at z -62)
        flat = _path(lua, ns, [10] * 8)
        _player_floor(lua, -59.5)  # (2.5 yd over it)
        assert A.FloorTilt(flat, px, py, 0, 0) == 0
        assert A.FloorTilt(flat, px, py, 0, -1) == -1
        _player_floor(lua, -60.5)  # (1.5: off either way)
        assert A.FloorTilt(flat, px, py, 0, -1) == 0
    finally:
        st.arrowToStop = False
        _real_player_floor(lua)
        N.Clear()


def test_hold_needs_the_new_state_to_last_and_keeps_each_a_while(game):  # noqa: F811
    lua, ns = game
    A = ns.Arrow
    st = lua.table()
    assert A.Hold(st, 0, 10.0, 0.3, 0.6) == 0  # (the first at once)
    assert A.Hold(st, -2, 10.7, 0.3, 0.6) == 0  # (a new one: not yet)
    assert A.Hold(st, 0, 10.8, 0.3, 0.6) == 0  # (a blip: forgotten)
    assert A.Hold(st, -2, 10.875, 0.3, 0.6) == 0
    assert A.Hold(st, -2, 11.125, 0.3, 0.6) == 0  # (0.25 s)
    assert A.Hold(st, -2, 11.25, 0.3, 0.6) == -2  # (0.375 s)
    assert A.Hold(st, 0, 11.375, 0.3, 0.6) == -2
    assert A.Hold(st, 0, 11.75, 0.3, 0.6) == -2  # (lasted 0.375 s, but -2 shown only 0.5)
    assert A.Hold(st, 0, 11.875, 0.3, 0.6) == 0


def test_a_steady_stairs_distance_never_toggles_the_tilt(game):  # noqa: F811
    lua, ns = game
    A = ns.Arrow
    # the player wandering 18 to 22 yd from the stairs, 4 looks a second (the text's rate), for 10 s
    st, last, shown = lua.table(), 0, []
    for i in range(40):
        yd = 20 + 2 * math.sin(i * 1.7)
        raw = A.FloorTilt(_stairs_at(lua, ns, yd), 100.0, 100.0, 0, last)
        last = A.Hold(st, raw, 100 + i * 0.25, A.TILT_DWELL, A.TILT_HOLD)
        shown.append(last)
    changes = sum(1 for a, b in zip(shown, shown[1:]) if a != b)
    assert changes <= 1, shown
    # and stood 6 yd off them (the video's "Stairs down in 6 yd"), the whole arrow window, its position a little off
    # each look: one tilt throughout
    st2 = ns.settings.gps
    st2.arrowStyle = "3d"
    A.Apply()
    try:
        px, py = _route(lua, ns)
        _shown(lua, ns)
        tilts = set()
        af = lua.globals().AzerothGPSArrow
        for i in range(60):
            lua.execute(f"AGPS_POS[1], AGPS_POS[2] = {px + 0.3 * math.sin(i)}, {py + 0.3 * math.cos(i * 1.3)} "
                        "AGPS_T = AGPS_T + 0.1")
            af._scripts.OnUpdate(af, 0.1)
            tilts.add(A.tilt)
        assert len(tilts) == 1 and A.floorTilt == -1, tilts
    finally:
        ns.Nav.Clear()


def test_a_single_odd_color_sample_never_shows(game):  # noqa: F811
    lua, ns = game
    A = ns.Arrow
    st = lua.table()
    seen = []
    for i, deg in enumerate([5, 8, 4, 130, 6, 5, 25, 3, 7, 6]):  # (one behind, one just over the line)
        c = A.ColorFor(None, math.radians(deg), st.v)[0]
        seen.append(A.Hold(st, c, 50 + i / 30, A.COLOR_DWELL, A.COLOR_HOLD_S))
    assert set(seen) == {1}, seen  # (green throughout)
    # a real change shows once it's lasted
    for i in range(10):
        c = A.ColorFor(None, math.radians(150), st.v)[0]
        got = A.Hold(st, c, 51 + i / 30, A.COLOR_DWELL, A.COLOR_HOLD_S)
    assert got == 3


def test_the_aim_is_smoothed_and_rate_limited_but_real_turns_go_through(game):  # noqa: F811
    lua, ns = game
    A = ns.Arrow
    dt = 1 / 30
    # the aim point jittering 8 degrees either way, frame to frame: the arrow moves a little
    st = lua.table()
    A.AimStep(st, 0.0, dt)
    out = [A.AimStep(st, math.radians(8 if i % 2 else -8), dt) for i in range(60)]
    assert max(out) - min(out) < math.radians(4)
    # a 40-degree change: never faster than AIM_RATE, there within a second
    st = lua.table()
    A.AimStep(st, 0.0, dt)
    prev, t = 0.0, 0.0
    while t < 1.0:
        v = A.AimStep(st, math.radians(40), dt)
        assert v - prev <= A.AIM_RATE * dt + 1e-9
        prev, t = v, t + dt
    assert math.degrees(prev) == pytest.approx(40, abs=1)
    # a real turn (a corner passed, 90 degrees): at once (A.EaseStep swings the arrow round)
    assert A.AimStep(st, math.radians(130), dt) == pytest.approx(math.radians(130))


def test_turning_yourself_moves_the_arrow_at_once(game):  # noqa: F811
    lua, ns = game
    A = ns.Arrow
    st = ns.settings.gps
    was = st.arrowEase
    st.arrowEase = False
    try:
        px, py = _route(lua, ns)
        lua.execute("GetPlayerFacing = function() return 0.7 end")
        a = _shown(lua, ns)
        lua.execute("GetPlayerFacing = function() return 0.9 end")
        af = lua.globals().AzerothGPSArrow
        af._scripts.OnUpdate(af, 1 / 30)  # (one frame)
        assert A.easeState.shown == pytest.approx(math.remainder(a - 0.2, 2 * math.pi), abs=1e-6)
    finally:
        st.arrowEase = was
        ns.Nav.Clear()
