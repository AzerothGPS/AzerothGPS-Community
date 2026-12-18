"""Rough first for a fall spell's trips too (1.4.16, Kooki3z 2026-12-17, video 20:40: "check latest video for bug, took
way too long to route"). A Horde mage (Slow Fall) on a mount in Riverglades, map 57.5, 58.1, a stop at the quest The
Monster Surfaces (map 74.0, 73.6, 946 yd south-east, past a creek onto the swamp's islands): "Recalibrating the
gyro-o-matic...", "Working out the route...", "Oiling the cogs..." for 28 s before any route.

#1519's quick route skipped a leg whenever a fall spell was known (WG.JumpsMatter): the rough way never jumps, and a
jumper's way off a rim (Tanaris to Un'Goro, test_stand_in) is the full search's jump, never the loop round shown first.
Now the rough way is searched for a jumper too and shown when it's nearly straight (WG.ROUGH_JUMPER_DETOUR); a longer
one is dropped, the full search as before.

Click to the first followed route on the slow client's instruction clock, 30 frames a second, roads built first:
standing 25.4 s -> 7.5 s (riding on as in the video, 33.7 s -> 9.5 s)."""

import pytest

import test_rough_route_first_1415 as T

pytest.importorskip("lupa.lua51")

FPS = T.FPS
START = (-8345.2, -4680.4)  # (Riverglades, map 57.5, 58.1: the video's first frame)
MONSTER_SURFACES = (-8846.6, -5482.4)  # (map 74.0, 73.6: from the distances read on the way)
SLOW_FALL = "IsPlayerSpell = function(id) return id == 130 end"


def _mage_trip(start, stop, cap_s=120):
    game = T._game

    def mage(*a, **k):
        lua, ns = game(*a, **k)
        lua.execute(SLOW_FALL)
        assert ns.WorldGrid.JumpsMatter()
        return lua, ns

    T._game = mage
    try:
        return T._trip("Horde", 41, 0, start, stop, cap_s=cap_s)
    finally:
        T._game = game


@pytest.fixture(scope="module")
def monster():
    return _mage_trip(START, MONSTER_SURFACES)


def test_a_mage_s_route_to_the_monster_surfaces_is_followed_within_12_s(monster):
    assert monster["first"] is not None and monster["first"] <= FPS * 12, monster["first"]  # (main: 25.4 s)


def test_the_full_search_still_runs_behind_it_in_its_slices(monster):
    seq = [v for _, v in sorted(monster["notes"].items())]
    assert "Looking for a faster route..." in seq
    assert seq[-1] in (None, "Found a faster route")
    assert max(monster["slice_ms"]) < T.SLICE_CAP_MS, max(monster["slice_ms"])


def test_a_jumper_s_rough_way_round_is_dropped(monster):
    # (a rough way much longer than the line: a jump may be the way, the full search's to say, test_stand_in)
    lua, ns = monster["lua"], monster["ns"]
    WG = ns.WorldGrid
    c = WG.Cont(0)
    r = WG.RoughSearch(c, START[0], START[1], None, MONSTER_SURFACES[0], MONSTER_SURFACES[1], None, None)
    assert r is not None and r.rough
    was = WG.ROUGH_JUMPER_DETOUR
    WG.ROUGH_JUMPER_DETOUR = 1.0
    try:
        assert WG.RoughSearch(c, START[0], START[1], None, MONSTER_SURFACES[0], MONSTER_SURFACES[1], None, None) is None
        assert WG.lastRoughUnsafe == "jumper"
        lua.execute("IsPlayerSpell = function() return false end")
        assert WG.RoughSearch(c, START[0], START[1], None, MONSTER_SURFACES[0], MONSTER_SURFACES[1], None, None)
    finally:
        WG.ROUGH_JUMPER_DETOUR = was
        lua.execute(SLOW_FALL)
