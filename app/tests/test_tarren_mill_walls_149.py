"""Routes through walls in Tarren Mill and out of caves' rock (1.4.9, Kooki3z 2026-12-05).

- Tarren Mill's two-story house (Hillsbrad 62.5, 19.5): from inside, "only way out is the door here", the south door.
  The route left by the house's north-west side instead, on the world grid's 8.33 yd cells, which straddle its walls.
- Just east of the town (63.6, 20.2) to a stop at 63.9, 21.7: the route ran straight through the chapel's walls, not
  round its east side.

Tarren Mill was baked as a walled town for 1.4.5 (item 164 batch 6, "Hillsbrad Foothills -22,-927") but held; it ships
now as a town on the ground whose buildings are fenced (finepatch.WALLED_ROOFED, as Brill): the coarse grid keeps out
of its buildings, and a leg with an end in one walks the town's 2 yd patch, in and out by the doors.

- Beren's Peril (Silverpine 58.9, 71.7) has one way in, in the south-east: a route from its west chamber leaves by it.
"""

from __future__ import annotations

import math

import pytest

pytest.importorskip("lupa.lua51")

from test_cave_inside_routes import points, settle  # noqa: E402

HOUSE_IN = (-5.0, -940.0)  # (the two-story house's main room, its floor 57.7)
SOUTH_DOOR = (-19.0, -932.0)  # (outside its one door, the south one)
WEST_STOPS = [(-40.0, -880.0), (-10.0, -860.0)]  # (stops west of the house, round the corner from the door)
CHAPEL_START = (-31.0, -968.5)  # (Hillsbrad 63.6, 20.2: just north-east of the chapel)
CHAPEL_STOP = (-63.0, -978.0)  # (Hillsbrad 63.9, 21.7)
CHAPEL_INSIDE = (-40.0, -975.0)  # (in the chapel's east end, by its candles: the old line's way through)
BERENS = "cave127585"
BERENS_WAY_IN = (-369.0, 898.0)  # (Data/Caves.lua: its one way in)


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
    lua.execute("AGPS_IND_WAS = IsIndoors")
    yield lua, ns
    lua.execute("IsIndoors = AGPS_IND_WAS")
    st.worldGrid, st.cityGrid = False, False


def _route(lua, ns, start, stop, indoors):
    lua.execute(f"IsIndoors = function() return {'true' if indoors else 'false'} end")
    ticks, r, nodes = settle(lua, ns, start, stop, "nil", cont=0)
    assert ticks is not None, nodes
    assert r is not None and not r.noWay, "no route"
    return points(r)


def _along(pts, step=0.5):
    """The route's line sampled every `step` yards."""
    out = []
    for (x1, y1, _), (x2, y2, _) in zip(pts, pts[1:]):
        n = max(1, int(math.hypot(x2 - x1, y2 - y1) / step))
        out += [(x1 + (x2 - x1) * k / n, y1 + (y2 - y1) * k / n) for k in range(n + 1)]
    return out


@pytest.mark.parametrize("stop", WEST_STOPS)
def test_out_of_the_tarren_mill_house_by_its_south_door(game, stop):
    lua, ns = game
    line = _along(_route(lua, ns, HOUSE_IN, stop, True))
    assert min(math.dist(p, SOUTH_DOOR) for p in line) <= 4, "not out by the south door"
    # (never across the house's north-west side, the old way out toward the stop)
    assert not any(-2 <= x <= 6 and -932 <= y <= -918 for x, y in line), "out through the north-west wall"


def test_round_the_tarren_mill_chapel_not_through_it(game):
    lua, ns = game
    line = _along(_route(lua, ns, CHAPEL_START, CHAPEL_STOP, False))
    assert min(math.dist(p, CHAPEL_INSIDE) for p in line) >= 3, "through the chapel"
    assert min(y for _, y in line) <= -984, "not round the chapel's east side"


@pytest.mark.parametrize("start", [(-300.0, 1055.0), (-290.0, 1030.0), (-320.0, 1045.0)])
def test_out_of_berens_peril_by_its_one_way_in(game, start):
    lua, ns = game
    WG = ns.WorldGrid
    assert WG.CaveAt(0, *start) == BERENS
    pts = _route(lua, ns, start, (-383.0, 1550.0), True)  # (to Pyrewood Village, north-west of the cave)
    out = next(p for p in pts if WG.CaveAt(0, p[0], p[1]) is None)
    assert math.dist(out[:2], BERENS_WAY_IN) <= 30, f"left the cave at {out[0]:.0f}, {out[1]:.0f}"


def test_tarren_mill_is_a_ground_town_with_fenced_buildings_no_npc_lost(game):
    """Its patch ships as Brill's (finepatch.WALLED_ROOFED), and no NPC of the town loses its floor with it."""
    from azerothgps import finepatch as FP
    lua, ns = game
    assert "Tarren Mill" in [w[1] for w in FP.WALLED] and "Tarren Mill" in FP.WALLED_ROOFED
    assert "Hillsbrad Foothills -22,-927" not in [w[1] for w in FP.WALLED_HELD]
    assert ns.FinePatch.GroundFenceAt(0, *HOUSE_IN) and ns.FinePatch.GroundFenceAt(0, -46.0, -968.0)
    R = ns.Router
    c, _n, x0, y0, x1, y1 = next(w for w in FP.WALLED if w[1] == "Tarren Mill")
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


def test_a_bake_of_a_few_patches_keeps_the_others_as_shipped():
    """`agps fine-patch bake --only <id> --write` (Tarren Mill's, 1.4.9) writes the shipped patches back unchanged."""
    from azerothgps import finepatch as FP
    from azerothgps import worldbake as WB
    tx = FP.texts(FP.shipped_results())
    root = WB.addons_root()
    for k, t in tx.items():
        p = (root / "AzerothGPS" / "Data" / k) if k == FP.INDEX else (root / FP.FOLDER / k)
        assert p.read_text(encoding="utf-8").replace("\r\n", "\n") == t, k
