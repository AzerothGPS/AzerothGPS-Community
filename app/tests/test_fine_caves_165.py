"""1.4.5, item 165 (Kooki3z 2026-12-01: "Consider this for complex caves and places like Blackrock Mountain as well"):
eight caves and multi-level places baked as open walled 2 yd patches and checked as item 164's towns (each NPC and named
target in them from starts outside, the patches on and off; then the Blackrock Depths', caves', Highperch's, swims' and
Plaguewood's tests with them in). The Deadmines entrance kept; Blackrock Mountain (the BRD door 1386 -> 3191 yd, a
floor off), Darkmist Cavern and the Plaguewood tunnel (off their floors) held; the Wailing Caverns' mouth and Highperch
dropped (identical); Woodpaw Den and Darkcloud Pinnacle had no trip from outside (held, to look at)."""

import math

import pytest

from azerothgps import finepatch as FP

lupa = pytest.importorskip("lupa.lua51")

DOORS = [(-11208.4, 1672.5), (-11213.27, 1654.5)]  # (the Deadmines' portal and door, test_dungeon_arrival's)


def test_the_deadmines_entrance_is_walled_the_rest_held():
    walled = {name for _c, name, *_ in FP.WALLED}
    held = {name for _c, name, *_ in FP.WALLED_HELD}
    assert "Deadmines entrance" in walled and "Deadmines entrance" in FP.WALLED_OPEN
    assert {"Blackrock Mountain", "Darkmist Cavern", "Plaguewood tunnel", "Highperch"} <= held and not walled & held


@pytest.fixture(scope="module")
def game():
    from azerothgps import worldcoverage as WC
    lua, ns = WC._game()
    ns.Nav.FUN = False
    ns.settings.gps.avoidHostile, ns.settings.gps.avoidHighZones = False, False
    return lua, ns


def test_the_deadmines_doors_are_reached_with_the_patch_as_without(game):
    lua, ns = game
    R, st = ns.Router, ns.settings.gps
    start = (-10900.0, 1605.0)  # (Moonbrook, east of the entrance)

    def ends(on):
        st.finePatches = None if on else False
        out = []
        for d in DOORS:
            R.SYNC_WALKS = True
            R.Reset()
            r = R.Route(0, start[0], start[1], d[0], d[1], lua.table_from({"offroad": True}))
            assert r and not r.noWay
            out.append(math.dist((r.pts[len(r.pts) - 1], r.pts[len(r.pts)]), d))
        return out

    try:
        on, off = ends(True), ends(False)
    finally:
        st.finePatches = None
    assert all(e < 5 for e in on), on
