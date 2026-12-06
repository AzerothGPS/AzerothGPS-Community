"""Hammerfall's walls (1.4.5, item 193, Kooki3z 2026-12-01: "seems we missed some walls": from outside the west palisade
(72.2, 31.9) the route to Drum Fel went straight through the stakes; by the south-west iron fence (73.6, 37.2) the one to
Tor'gan through the fence). The 8.33 yd world grid's cells straddle such thin walls. Hammerfall is a fine 2 yd patch now
(finepatch.WALLED, its fence closed, doors at its gates); it was baked in item 164's batch 3 and held then for its longer
routes, which are these walks round to the gates."""

import math

import pytest

from azerothgps import finepatch as FP

pytest.importorskip("lupa.lua51")

WEST = (72.2, 31.9)  # (his first screenshot: outside the west palisade)
FENCE = (73.6, 37.2)  # (his second: by the iron fence)


@pytest.fixture(scope="module")
def game():
    from azerothgps import worldcoverage as WC
    lua, ns = WC._game()
    ns.Nav.FUN = False
    ns.settings.gps.avoidHostile, ns.settings.gps.avoidHighZones = False, False
    yield lua, ns
    ns.settings.gps.finePatches = None


def _world(lua, ns, m):
    s = ns.Import.ToStop(lua.eval("{ mapID = 1417, x = %f, y = %f }" % m))
    s = s[0] if isinstance(s, tuple) else s
    return (s.x, s.y)


def _npc(ns, name):
    for n in ns.Layers.ShippedNpcs()[0].values():
        if str(n.name) == name:
            return (n.spawns[2], n.spawns[3], n.spawns[4])
    raise AssertionError(name)


def _route(lua, ns, a, b, bz):
    R = ns.Router
    R.SYNC_WALKS = True
    R.Reset()
    R.ClearSegMemo()
    r = R.Route(0, a[0], a[1], b[0], b[1], lua.table_from({"offroad": True, "tz": bz}))
    assert r is not None and r != "pending" and not r.noWay
    return r


def test_hammerfall_is_a_closed_fine_patch():
    names = [w[1] for w in FP.WALLED]
    assert "Hammerfall" in names and "Hammerfall" not in FP.WALLED_OPEN
    assert "Hammerfall" not in [w[1] for w in FP.WALLED_HELD]


@pytest.mark.parametrize("spot, who", [(WEST, "Drum Fel"), (FENCE, "Tor'gan"), (WEST, "Innkeeper Adegwa")])
def test_from_outside_the_walls_round_to_a_gate_not_through_them(game, spot, who):
    lua, ns = game
    a, b = _world(lua, ns, spot), _npc(ns, who)
    ns.settings.gps.finePatches = None
    r = _route(lua, ns, a, b[:2], b[2])
    assert r.finePatch
    # (through the wall it was barely longer than the straight line; round to a gate it can't be)
    assert r.length > 1.3 * math.dist(a, b[:2]), (who, r.length)
    ns.settings.gps.finePatches = False
    r0 = _route(lua, ns, a, b[:2], b[2])
    ns.settings.gps.finePatches = None
    # (or the coarse grid's way already goes round: since the 1.4.9 rebake, no link climbs Hammerfall's wall)
    assert r.length > r0.length + 10 or r0.length > 1.3 * math.dist(a, b[:2]), (who, r.length, r0.length)
