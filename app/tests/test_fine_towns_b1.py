"""1.4.5, item 164 batch 1 (Kooki3z 2026-12-01: every complex town and building to 2 yd, kept only where the routes to
its NPCs change for the better). Ten places baked as open walled patches (finepatch.WALLED_OPEN) and checked, each NPC
in them from two starts outside, the patches on and off: Thelsamar's changed for the better (to Vyrin Swiftwind up the
inn, ~10 yd shorter on her floor), Razor Hill's not at all (dropped), the eight others somewhere for the worse
(finepatch.WALLED_HELD: held for Kooki3z's look)."""

import math

import pytest

from azerothgps import finepatch as FP

lupa = pytest.importorskip("lupa.lua51")


def test_the_held_places_are_neither_baked_nor_shipped():
    walled = {name for _c, name, *_ in FP.WALLED}
    held = {name for _c, name, *_ in FP.WALLED_HELD}
    assert "Thelsamar" in walled and "Razor Hill" in held | set(FP.TOWNS_149) and not walled & held
    shipped = FP.shipped()
    assert all(i < FP.WALLED_ID0 + len(FP.WALLED) + 1 for v in shipped.values() for i in v["m"] if i > FP.WALLED_ID0)


@pytest.fixture(scope="module")
def game():
    from azerothgps import worldcoverage as WC
    lua, ns = WC._game()
    ns.Nav.FUN = False
    ns.settings.gps.avoidHostile, ns.settings.gps.avoidHighZones = False, False
    return lua, ns


def test_thelsamar_s_inn_is_walked_to_on_vyrin_s_floor(game):
    lua, ns = game
    R = ns.Router
    VYRIN = (-5667.5, -4248.2, 407.2)
    assert ns.FinePatch.FenceAt(0, VYRIN[0], VYRIN[1])
    for start in ((-5552.0, -4272.0), (-5657.0, -4178.0)):
        R.SYNC_WALKS = True
        R.Reset()
        r = R.Route(0, start[0], start[1], VYRIN[0], VYRIN[1], lua.table_from({"offroad": True, "tz": VYRIN[2]}))
        assert r and not r.noWay
        pts = [(r.pts[i], r.pts[i + 1]) for i in range(1, len(r.pts) + 1, 2)]
        assert math.dist(pts[-1], VYRIN[:2]) < 3 and abs(r.fz[len(r.fz)] - VYRIN[2]) < 2
