"""1.4.5, item 164 batch 2 (the ranked list's places 11-20): an Ashenvale hub kept (its NPCs' routes changed a little,
none worse); Theramore and Splintertree Post held too (their patches broke the buildings' tests: Janene's "Take the
stairs up", Jaina's tower by its door, Astranaar to Splintertree settling in its budget), Caer Darrow dropped
(identical), six more held for Kooki3z's look (finepatch.WALLED_HELD). Each kept place's patch shipped with its fence, its NPCs reached on their floors."""

import math

import pytest

from azerothgps import finepatch as FP

lupa = pytest.importorskip("lupa.lua51")

KEPT = {"Ashenvale hub 2086": 1}


def test_the_kept_are_walled_the_rest_held():
    walled = {name for _c, name, *_ in FP.WALLED}
    held = {name for _c, name, *_ in FP.WALLED_HELD}
    assert set(KEPT) <= walled and {"Caer Darrow", "Theramore", "Splintertree Post"} <= held | set(FP.TOWNS_149) and not walled & held  # (1.4.9: test_fine_towns_149.py)


@pytest.fixture(scope="module")
def game():
    from azerothgps import worldcoverage as WC
    lua, ns = WC._game()
    ns.Nav.FUN = False
    ns.settings.gps.avoidHostile, ns.settings.gps.avoidHighZones = False, False
    return lua, ns


@pytest.mark.parametrize("name", sorted(KEPT))
def test_each_kept_place_s_npcs_are_reached_on_their_floors(game, name):
    lua, ns = game
    R = ns.Router
    c, _n, x0, y0, x1, y1 = next(w for w in FP.WALLED if w[1] == name)
    npcs = []
    for n in ns.Layers.ShippedNpcs()[0].values():
        sp = n.spawns
        for i in range(1, len(sp) - 2, 4):
            if sp[i] == c and x0 <= sp[i + 1] <= x1 and y0 <= sp[i + 2] <= y1:
                npcs.append((sp[i + 1], sp[i + 2], sp[i + 3]))
    assert npcs
    start = ((x0 + x1) / 2 + (x1 - x0) / 2 + 40, (y0 + y1) / 2)
    reached = 0
    for q in npcs[:6]:
        R.SYNC_WALKS = True
        R.Reset()
        r = R.Route(c, start[0], start[1], q[0], q[1], lua.table_from({"offroad": True, "tz": q[2]}))
        if not r or r.noWay:
            continue
        pts = [(r.pts[i], r.pts[i + 1]) for i in range(1, len(r.pts) + 1, 2)]
        if math.dist(pts[-1], q[:2]) < 5 and r.fz and abs(r.fz[len(r.fz)] - q[2]) < 3:
            reached += 1
    assert reached >= min(4, len(npcs)), (name, reached)
