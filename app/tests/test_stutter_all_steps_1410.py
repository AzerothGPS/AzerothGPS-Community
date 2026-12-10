"""Every turn to the stop (the map's steps list with "all steps" on: G.WalkTurnsText's `all`, Turns.Maneuvers to the
route's end) is never worked out in a frame of the game's (the stutter sweep, 2026-12-09, Kooki3z: "not having fps drop
for players is more important"). In the game it's a background job (Turns.Later), the few turns ahead shown meanwhile;
the tests' way (synchronous) as before."""

import pytest

from test_stutter_turns_1410 import _drain, _timed, game  # noqa: F401 (the fixture: a 1.9k yd walk from Brill)

FRAME_MS = 16


def test_all_steps_are_worked_out_in_the_background(game):  # noqa: F811
    lua, ns = game
    R, G, T = ns.Router, ns.GPS, ns.Turns
    route = ns.Nav.route
    G.walkTurnsAll, G.turnRoute = None, None
    want, _ = _timed(lua, G.WalkTurnsText, route, "there", True)  # (the tests' way: at once)
    assert "more step" not in str(want)
    G.walkTurnsAll, G.turnRoute = None, None
    T.Forget()
    R.WARM, R.SYNC_WALKS = True, False
    try:
        _timed(lua, G.WalkTurnsText, route, "there", False)  # (the few ahead first, as the panel shows them)
        _drain(lua, ns)
        first, ms = _timed(lua, G.WalkTurnsText, route, "there", True)
        assert ms < FRAME_MS, f"every turn to the stop took {ms:.0f} ms of the frame"
        assert G.walkTurnsAll is None, "worked out in the frame"
        _drain(lua, ns)
        got, _ = _timed(lua, G.WalkTurnsText, route, "there", True)
    finally:
        R.WARM, R.SYNC_WALKS = False, True
    assert str(got) == str(want)
