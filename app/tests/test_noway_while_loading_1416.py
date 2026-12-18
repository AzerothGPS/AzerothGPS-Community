"""1.4.16: never "No way there found" while the stop is still being looked up.

Kooki3z (1.4.15, Powderfuse Port): "first route after login/reload is always this for a few seconds, should be saying
its calculating, loading road data, something". A stop set (or a saved stop not yet on walkable ground) is looked up
in the background since 1.4.12 (Nav's N.StopCopy, `lookLater`); meanwhile N.Route answered no route and left
N.warming as it was, nil after a login, so the directions said "No way there found" until the look-up was in (a few
seconds the first time: the stop's world grid tile and its region decoded cold). Now that wait is said as the route
being worked out ("Loading roads 42%" while the roads build, else "Working out the route..."), and the route comes
on its own once the stop is looked up, nothing clicked again."""

import pytest

from test_stop_lookups_background_1412 import _game, _stops, _waiting

NOWAY = "No way there found"
PLAYER = (-440.0, -2650.0, 1)


def _frames(lua, ns, until, n=60 * 120):
    N = ns.Nav
    frame = lua.eval("AGPS_FRAME")
    t = float(lua.eval("AGPS_T"))
    said = []
    for _ in range(n):
        t += 1 / 60
        lua.execute(f"AGPS_T = {t}")
        frame(1 / 60)
        said.append(str(N.Status(*PLAYER)))
        if until():
            break
    return said


def test_stop_looked_up_in_the_background_never_says_no_way():
    lua, ns = _game()
    N, R = ns.Nav, ns.Router
    R.WARM, R.SYNC_WALKS = True, False
    try:
        N.SetStops(_stops(lua, [(-900.0, -3700.0)]), False, "red")
        assert _waiting(ns) == 1, "the stop wasn't looked up in the background (the case this is about)"
        first = str(N.Status(*PLAYER))
        assert NOWAY not in first, f"said {first!r} while the stop was still being looked up"
        assert N.warming, "no route and not said as being worked out"
        said = _frames(lua, ns, lambda: N.route is not None and not N.route.pending)
    finally:
        R.WARM, R.SYNC_WALKS = False, True
    bad = [s for s in said if NOWAY in s]
    assert not bad, f"said {NOWAY!r} {len(bad)} times before the route came"
    # (the route on its own once the stop's looked up: nothing set again)
    assert _waiting(ns) == 0
    assert N.route is not None, "the route never came after the look-up"
