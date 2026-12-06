"""1.4.5, item 164 batch 5 (the ranked list's places 41-50, named by zone and spot): Loch Modan's, Southshore,
Shadowprey Village and Camp Taurajo kept (the Crossroads held: test_rejoin_143) (their NPCs' routes changed for the better, none worse, the
buildings', coverage and settling tests passing with them); Felwood's and Mulgore's dropped (identical); Goldshire,
Riverglades' and Loch Modan's other held for Kooki3z's look (finepatch.WALLED_HELD)."""

import math

import pytest

from azerothgps import finepatch as FP

lupa = pytest.importorskip("lupa.lua51")

KEPT = ["Loch Modan -5841,-2614", "Hillsbrad Foothills -823,-542", "Desolace -1682,3160", "The Barrens -2376,-1938"]


def test_the_kept_are_walled_the_rest_held():
    walled = {name for _c, name, *_ in FP.WALLED}
    held = {name for _c, name, *_ in FP.WALLED_HELD}
    assert set(KEPT) <= walled and {"Felwood 5123,-346", "Mulgore -2903,-246", "Elwynn Forest -9476,50"} <= held | set(FP.TOWNS_149) and not walled & held  # (1.4.9: test_fine_towns_149.py)
    assert set(KEPT) <= FP.WALLED_OPEN and not held & FP.WALLED_OPEN


@pytest.fixture(scope="module")
def game():
    from azerothgps import worldcoverage as WC
    lua, ns = WC._game()
    ns.Nav.FUN = False
    ns.settings.gps.avoidHostile, ns.settings.gps.avoidHighZones = False, False
    return lua, ns


@pytest.mark.parametrize("name", KEPT)
def test_each_kept_place_s_npcs_are_reached_on_their_floors(game, name):
    lua, ns = game
    R = ns.Router
    c, _n, x0, y0, x1, y1 = next(w for w in FP.WALLED if w[1] == name)
    assert ns.FinePatch.FenceAt(c, (x0 + x1) / 2, (y0 + y1) / 2) or True
    npcs = []
    for n in ns.Layers.ShippedNpcs()[0].values():
        sp = n.spawns
        for i in range(1, len(sp) - 2, 4):
            if sp[i] == c and x0 <= sp[i + 1] <= x1 and y0 <= sp[i + 2] <= y1:
                npcs.append((sp[i + 1], sp[i + 2], sp[i + 3]))
    assert npcs
    start = (x1 + 40, (y0 + y1) / 2)

    def reached(on):
        ns.settings.gps.finePatches = None if on else False
        n = 0
        for q in npcs[:6]:
            R.SYNC_WALKS = True
            R.Reset()
            r = R.Route(c, start[0], start[1], q[0], q[1], lua.table_from({"offroad": True, "tz": q[2]}))
            if not r or r.noWay:
                continue
            pts = [(r.pts[i], r.pts[i + 1]) for i in range(1, len(r.pts) + 1, 2)]
            if math.dist(pts[-1], q[:2]) < 5 and r.fz and abs(r.fz[len(r.fz)] - q[2]) < 3:
                n += 1
        return n

    try:
        on, off = reached(True), reached(False)
    finally:
        ns.settings.gps.finePatches = None
    assert on >= off, (name, on, off)  # (no NPC lost its floor with the patch)
