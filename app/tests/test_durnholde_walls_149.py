"""Over Durnholde Keep's outer wall (1.4.9, Kooki3z 2026-12-05, Hillsbrad 76.2, 46.2: "this isn't climbable").

From the ring between the keep's curtain walls (west side) to the road west of the keep, the route went south-east to
the outer wall, zigged at a tower and crossed it to the road outside: through the tower's arch and 9 yd up in a yard
(the ring's floor is at 54, the ground outside at 65). That step was a road link the world grid baked from a road of
the Router's graph: the barracks' door walk (Data/Indoors.lua's join, worldbake.mark_roads), drawn straight through
the keep's walls onto the road's end outside. Durnholde Keep ships now as a walled town (finepatch.WALLED): the coarse
grid keeps out of it, and a leg with an end inside walks the keep's 2 yd patch, built from the walls' own collision.
"""

from __future__ import annotations

import math

import pytest

pytest.importorskip("lupa.lua51")

from test_cave_inside_routes import points, settle  # noqa: E402

RING = [(-526.0, -1387.0), (-517.0, -1395.0), (-525.0, -1405.0)]  # (the ring's west side: Kooki3z's spot first)
WEST = (-600.0, -1200.0)  # (on the road west of the keep, the way the route went)
CLIMB_YD = 1.5  # yards up a step may climb more than its yards (a slope past 45 degrees and a step past Recast's)


@pytest.fixture(scope="module")
def game():
    from azerothgps.gameharness import start
    lua, ns = start()
    ns.Nav.FUN = False
    st = ns.settings.gps
    st.worldGrid, st.cityGrid = True, True
    ns.WorldGrid.Set(True)
    ns.CityGrid.Set(True)
    lua.execute("AGPS_LEVEL = 22; UnitFactionGroup = function() return 'Horde' end")
    ns.CharDB().faction = "Horde"
    yield lua, ns
    st.worldGrid, st.cityGrid = False, False


@pytest.mark.parametrize("start", RING)
def test_out_of_durnholde_keeps_ring_never_up_its_outer_wall(game, start):
    lua, ns = game
    ticks, r, nodes = settle(lua, ns, start, WEST, "nil", cont=0)
    assert ticks is not None, nodes
    assert r is not None and not r.noWay, "no route"
    pts = points(r)
    for (x1, y1, z1), (x2, y2, z2) in zip(pts, pts[1:]):
        if z1 is None or z2 is None:
            continue
        d = math.hypot(x2 - x1, y2 - y1)
        assert z2 - z1 <= CLIMB_YD + d, f"up {z2 - z1:.0f} yd in {d:.0f} at {x1:.0f}, {y1:.0f} to {x2:.0f}, {y2:.0f}"


def test_durnholde_keep_is_a_walled_town_no_npc_lost(game):
    """Its patch ships (finepatch.WALLED, fenced over the keep), and no NPC of the keep loses its floor with it."""
    from azerothgps import finepatch as FP
    lua, ns = game
    assert "Durnholde Keep" in [w[1] for w in FP.WALLED]
    assert all(ns.FinePatch.FenceAt(0, *p) for p in RING)
    R = ns.Router
    c, _n, x0, y0, x1, y1 = next(w for w in FP.WALLED if w[1] == "Durnholde Keep")
    npcs = []
    for n in ns.Layers.ShippedNpcs()[0].values():
        sp = n.spawns
        for i in range(1, len(sp) - 2, 4):
            if sp[i] == c and x0 <= sp[i + 1] <= x1 and y0 <= sp[i + 2] <= y1:
                npcs.append((sp[i + 1], sp[i + 2], sp[i + 3]))
    assert npcs
    start = WEST

    def reached(on):
        ns.settings.gps.finePatches = None if on else False
        n = 0
        for q in npcs[:8]:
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
    assert on >= off, (on, off)
