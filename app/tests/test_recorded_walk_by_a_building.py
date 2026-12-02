"""Issue #1040: a player's own recorded walk that ends by a building with an inside (Data/Indoors.lua) never joins its
inside's roads through the wall. Found in QA: from Razor Hill's road, a stop at the Warrior trainer in the barracks.
With the walk below in the saved variables (a player's recording, Orgrimmar to Razor Hill, ending by the barracks),
Router.WithTracks joined its end (a road with no floor) onto the barracks' doorway roads through the wall; an
Alliance character's route (the Horde's guards all round) then went straight through the wall to the trainer, 125.8
yd, its last 53.9 off the roads (by the door: 217 yd). A road with no floor now never joins, cuts, splits or replaces
a building's inside roads: in only by its doors."""

import math
from pathlib import Path

import pytest

from azerothgps import buildings as BL
from azerothgps import indoors as D

WALK = Path(__file__).parent / "data" / "razor_hill_walk_1040.txt"
START = (300.0, -4700.0)  # (Razor Hill's road)
TRAINER = (312.0, -4824.7, 9.7)  # (Razor Hill Warrior Trainer, TownPlaces' spot and height)
LAST_YD = 12  # (the QA check's: in by a door, a few yards off the roads at most)


def _walk_points():
    return [float(v) for v in WALK.read_text(encoding="utf-8").split()]


@pytest.fixture(scope="module")
def game():
    pytest.importorskip("lupa.lua51")
    from azerothgps.gameharness import start
    return start()


def _route(lua, ns, side, with_walk):
    """The route Nav settles on with the stop set as a guard's directions give it (N.SetStops), the player standing at
    START; its points, its last stretch off the roads and that stretch's yards."""
    lua.execute(f"UnitFactionGroup = function() return '{side}', '{side}' end; AGPS_LEVEL = 20; "
                f"AGPS_POS = {{ {START[0]}, {START[1]}, 1 }}")
    ns.CharDB().faction = side
    ns.db.tracks = lua.table()
    if with_walk:
        ns.db.tracks[1] = lua.table_from(dict(op="add", continent=1, zone="Orgrimmar", recorded=True, drawn=True,
                                              time=1794216173, pts=lua.table(*_walk_points())))
    ns.Record.Changed()
    N, R = ns.Nav, ns.Router
    d = lua.table_from(dict(cont=1, x=TRAINER[0], y=TRAINER[1], z=TRAINER[2], name="Razor Hill Warrior Trainer"))
    N.SetStops(lua.table(d), True, "red")
    for _ in range(30):
        N.Status(START[0], START[1], 1)
        if N.route and not N.route.pending and not R.HasWork():
            break
    r = N.route
    assert r and not r.pending, "no settled route"
    pts, kinds = [], []
    for p in r.parts.values():
        m = len(p.pts) // 2
        if pts:
            kinds.append(-1)
        for k in range(1, m + 1):
            pts.append((float(p.pts[2 * k - 1]), float(p.pts[2 * k])))
            if k < m:
                kinds.append(p.kinds[k] if p.kinds else R.KIND_ROAD)
    i = len(pts) - 1
    while i >= 1 and kinds[i - 1] == R.KIND_OFFROAD:
        i -= 1
    last = pts[i:]
    return pts, last, sum(math.dist(a, b) for a, b in zip(last, last[1:]))


def _over_cells(pts) -> float:
    """Yards of the polyline `pts` over the buildings' blocked cells (Data/Buildings.lua) on Kalimdor."""
    cells, frame = D.blocked_building_cells()[1], BL.grid_frames()[1]
    yd = 0.0
    for (ax, ay), (bx, by) in zip(pts, pts[1:]):
        seg = math.hypot(bx - ax, by - ay)
        m = max(1, int(seg))
        for j in range(m):
            t = (j + 0.5) / m
            r, c = BL.to_cell(frame, ax + (bx - ax) * t, ay + (by - ay) * t)
            if int(r) * 65536 + int(c) in cells:
                yd += seg / m
    return yd


@pytest.mark.parametrize("side", ["Alliance", "Horde"])
@pytest.mark.parametrize("with_walk", [False, True], ids=["clean", "walk"])
def test_a_route_to_the_barracks_trainer_goes_in_by_a_door_whatever_walk_ends_beside_it(game, side, with_walk):
    lua, ns = game
    try:
        pts, last, last_yd = _route(lua, ns, side, with_walk)
        assert last_yd <= LAST_YD, f"{side}: {last_yd:.1f} yd off the roads at the end: {last}"
        assert _over_cells(last) <= LAST_YD, f"{side}: the last stretch goes through the barracks: {last}"
    finally:
        ns.Nav.Clear()
        ns.db.tracks = lua.table()
        ns.Record.Changed()

