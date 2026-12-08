"""A choosing cost apart from the time shown (1.4.10, SPF parity; the idea from Shortest Path Forever, GPL-3, our own
code): what a route is chosen by (the Road tolerance, the other faction's guards, zones too high, blocked ground, mob
camps) picks the way and never changes the time said. The route's yards are its own (walkYards: its points' length) and
its ETA N.TripSecs of them and the rides' own seconds; the "risk it?" question's "saves 2 min" is the two ways' real
times apart, not their weighed costs (it was the weighed difference: the zones too high on the safe way counted 4 times
their yards)."""
import math

import pytest

from test_enemy_territory import LOCH_MODAN, WETLANDS, _asks, _rides, game, trip  # noqa: F401


def _length(r):
    yd = 0.0
    for part in r.parts.values():
        kinds = part.kinds
        p = part.pts
        for i in range(1, len(p) - 2, 2):
            k = (i + 1) // 2
            if kinds[k] != 2:  # (N.KIND_TRANSPORT: a ride's line)
                yd += math.hypot(p[i + 2] - p[i], p[i + 3] - p[i + 1])
    return yd


def _real_secs(ns, r):
    _, walk = ns.Nav.Speeds()[0], ns.Nav.Speeds()[1]
    return ns.Nav.TripSecs(r.walkYards, r.swimYards, r.rideSeconds, walk)


def test_the_saved_time_asked_about_is_the_real_one(game, trip):  # noqa: F811
    lua, ns = game
    N = ns.Nav
    trip(WETLANDS, LOCH_MODAN, "Horde", 30)
    asks = _asks(lua)
    assert len(asks) == 1
    q = N.riskQuestion
    saved = q.saved
    asks[0].yes()
    trip.settle()
    risky = _real_secs(ns, N.route)
    assert not _rides(N.route)
    N.riskOk = lua.eval("{}")
    N.riskQuestion = None
    trip(WETLANDS, LOCH_MODAN, "Horde", 30)
    _asks(lua)[0].no()
    trip.settle()
    safe = _real_secs(ns, N.route)
    assert _rides(N.route) == ["Kargath, Badlands"]
    assert saved == pytest.approx(safe - risky, rel=0.1, abs=20), (saved, safe, risky)


def test_the_eta_is_the_routes_own_yards_and_rides(game, trip):  # noqa: F811
    # (level 20: Arathi too high on the way, its yards weighed 4 times in choosing, never in the time said)
    lua, ns = game
    N = ns.Nav
    r, _ = trip(WETLANDS, LOCH_MODAN, "Horde", 20)
    assert r.walkYards == pytest.approx(_length(r), rel=0.02)
    rides = sum(r.legs[i].ride[7] for i in range(1, len(r.legs) + 1) if r.legs[i].ride)
    assert r.rideSeconds == pytest.approx(rides, abs=1)
