"""Brill's inn with the world grid on (issue #1060, QA v115-r-down):the walk in is a building grid
walk (BuildingGrid.lua), string-pulled, so its pieces cross the inn's flights diagonally.

- The trainer upstairs isn't "arrived" by distance on the ground floor under it: with no floor followed on the inn's
  roads (the walk passes 4-8 yd off them), the world grid's floor followed tells it's another floor (Nav's FloorNear
  `grid`).
- Nor 2.3 yd from it at the foot of the stairs before the climb (#1064, Nav.ClimbAhead), and the arrow aims along the
  ground floor's way to the stairs, not over it at the flight above (Turns.InBuildingGrid: the corner rule).
- The directions say "Take the stairs up" / "Take the stairs down" and the map has the "Stairs down" icon: a building
  grid piece along the inn's stairs road is stairs, and its other flight across the landing too (Turns.BuildingFlights).

test_map_redraw.py's Brill tests are the same trips with the world grid off (the inn's indoor roads)."""

import pytest

pytest.importorskip("lupa.lua51")

START = (2235.0, 260.0)
MAGE = "{ cont = 0, x = 2259.0, y = 235.9, z = 41.2, name = 'Brill Mage Trainer' }"
FIRST_AID = "{ cont = 0, x = 2247.0, y = 242.8, z = 34.3, name = 'Brill First Aid Trainer' }"


def _start():
    from azerothgps.gameharness import start
    lua, ns = start()
    st = ns.settings.gps
    st.cityGrid, st.worldGrid = True, True
    ns.WorldGrid.Set(True)
    ns.CityGrid.Set(True)
    ns.Nav.FUN = False
    ns.Router.SYNC_WALKS = True
    return lua, ns


@pytest.fixture(scope="module")
def game():
    lua, ns = _start()
    st = ns.settings.gps
    yield lua, ns
    st.cityGrid, st.worldGrid = False, False
    ns.WorldGrid.Set(False)
    ns.CityGrid.Set(False)


def _settle(lua, ns):
    N, G = ns.Nav, ns.GPS
    for _ in range(40):
        lua.execute("AGPS_T = AGPS_T + 0.5")
        G.Update()
        if N.route and not N.route.pending:
            break
    assert N.route and not N.route.pending


def _said(ns):
    T = ns.Turns
    ms = T.Maneuvers(T.Path(ns.Nav.route), "the trainer")
    return [str(ms[i].text) for i in range(1, len(ms) + 1)]


def _icons(lua, ns, x, y):
    pois = lua.table()
    ns.GPS.AddRouteStairs(pois, ns.Nav.route, 0, x, y, 0, 1, 1000)
    return [str(pois[i][4]) for i in range(1, len(pois) + 1)]


def _walk(lua, ns):
    """The route walked by x and y alone (as the game gives) until its stop is arrived: where."""
    N, G, T = ns.Nav, ns.GPS, ns.Turns
    path, s, x, y = T.Path(N.route), 0.0, None, None
    while len(N.stops) > 0 and s <= path.total + 2:
        x, y = T.PointAt(path, min(s, path.total))
        lua.execute(f"AGPS_POS[1], AGPS_POS[2] = {x}, {y}; AGPS_T = AGPS_T + 0.3")
        G.Update()
        s += 1.0
    return s, x, y, path.total


def test_up_the_inn_s_stairs_and_not_arrived_on_the_ground_floor_then_down(game):
    lua, ns = game
    N = ns.Nav
    lua.execute(f"AGPS_LEVEL = 60; AGPS_T = 1000; AGPS_MAP = 1420; AGPS_POS = {{ {START[0]}, {START[1]}, 0 }}")
    N.SetStops(lua.eval("{ " + MAGE + " }"), True, "red")
    _settle(lua, ns)
    assert ns.Nav.route.parts[1].fz, "not a grid walk"
    said = _said(ns)
    assert any("stairs up" in s.lower() for s in said), said
    assert "Stairs up" in _icons(lua, ns, *START)
    path = ns.Turns.Path(N.route)
    s, x, y, total = _walk(lua, ns)
    assert len(N.stops) == 0, "never arrived"
    # (not on the ground floor under the trainer, where it was arrived at 52 yd, 2250.8, 230.4: on its floor, the
    # route's height where it was arrived within N.SAME_FLOOR_Z of the stop's; #1066's 54 yd route there is arrived at
    # the stairs' top, 2 yd under the landing)
    z = _floor_at(path, min(s - 1, total))
    assert z > 41.2 - N.SAME_FLOOR_Z, f"arrived after {s:.0f} of {total:.0f} yd, at {x:.1f}, {y:.1f}, the route at {z:.1f}"
    # from up there, down to the First Aid trainer on the ground floor
    N.SetStops(lua.eval("{ " + FIRST_AID + " }"), True, "red")
    _settle(lua, ns)
    said = _said(ns)
    assert any("stairs down" in s.lower() for s in said), said
    assert "Stairs down" in _icons(lua, ns, x, y)
    N.Clear()


def test_a_building_grid_walk_down_the_inn_s_stairs_is_one_flight_down(game):
    """The Router's own leg from the trainer's floor upstairs to the First Aid trainer: one flight down, its pieces
    (gentle, steep, gentle) joined, rising STAIR_RISE in all."""
    lua, ns = game
    r = ns.Router.Route(0, 2259.0, 235.9, 2247.0, 242.8, lua.table(z=41.2, tz=34.3))
    assert r and r.buildingGrid and not r.pending
    part = lua.table(cont=0, pts=r.pts, kinds=r.kinds, stop=1, fz=r.fz, zs=r.zs)
    path = ns.Turns.Path(lua.table(parts=lua.table(part), legs=lua.table(lua.table(walk=True))))
    st = ns.Turns.Stairs(path)
    flights = [st[i] for i in range(1, len(st) + 1)]
    assert len(flights) == 1 and flights[0].dir == -1, [(f.dir, f.dz) for f in flights]
    assert flights[0].dz <= -ns.Turns.STAIR_RISE


def _floor_at(path, s):
    """The path's height (fz) s yards along it."""
    cum = [path.cum[i] for i in range(1, len(path.cum) + 1)]
    fz = [path.fz[i] for i in range(1, len(path.fz) + 1)]
    for i in range(len(cum) - 1):
        if cum[i + 1] >= s:
            t = (s - cum[i]) / (cum[i + 1] - cum[i]) if cum[i + 1] > cum[i] else 0
            return fz[i] + (fz[i + 1] - fz[i]) * t
    return fz[-1]


def _off_ground_route(path, s, x, y, top):
    """How far (x, y) is from the route ahead of s yards along it whose heights are at most `top`."""
    pts = [path.pts[i] for i in range(1, len(path.pts) + 1)]
    cum = [path.cum[i] for i in range(1, len(path.cum) + 1)]
    fz = [path.fz[i] for i in range(1, len(path.fz) + 1)]
    best = float("inf")
    for i in range(len(cum) - 1):
        if cum[i + 1] < s - 2 or max(fz[i], fz[i + 1]) > top:
            continue
        ax, ay, bx, by = pts[2 * i], pts[2 * i + 1], pts[2 * i + 2], pts[2 * i + 3]
        vx, vy = bx - ax, by - ay
        L2 = vx * vx + vy * vy
        t = max(0.0, min(1.0, ((x - ax) * vx + (y - ay) * vy) / L2)) if L2 > 0 else 0.0
        best = min(best, ((ax + vx * t - x) ** 2 + (ay + vy * t - y) ** 2) ** 0.5)
    return best


@pytest.mark.parametrize("start", [(2243.3, 246.7), START])
def test_the_upstairs_trainer_is_arrived_up_the_stairs_and_the_arrow_keeps_to_the_ground_floor(start):
    """Issue #1064: walked by x and y from in the inn (where the QA character stood) and from the square, the Mage
    Trainer upstairs, 2.3 yd over the foot of its stairs, isn't arrived there on the ground floor before the climb
    (Nav.ClimbAhead); and the arrow (Turns.Target) aims along the ground floor's way to the stairs, never west over it
    at the flight above (the two flights are one across the landing: a building grid's floor takes the corner rule)."""
    lua, ns = _start()  # (a game of its own: after the trips above, the walks kept gave another way in)
    N, G, T = ns.Nav, ns.GPS, ns.Turns
    lua.execute(f"AGPS_LEVEL = 60; AGPS_T = 1000; AGPS_MAP = 1420; AGPS_POS = {{ {start[0]}, {start[1]}, 0 }}")
    N.SetStops(lua.eval("{ " + MAGE + " }"), True, "red")
    _settle(lua, ns)
    path = T.Path(N.route)
    assert path.fz[1], "not a grid walk"
    s, x, y, far = 0.0, None, None, []
    while len(N.stops) > 0 and s <= path.total + 2:
        x, y = T.PointAt(path, min(s, path.total))
        lua.execute(f"AGPS_POS[1], AGPS_POS[2] = {x}, {y}; AGPS_T = AGPS_T + 0.3")
        G.Update()
        if len(N.stops) == 0:
            break
        if _floor_at(path, s) < 37:  # (downstairs, before the landing)
            ax, ay = T.Target(T.Path(N.route), x, y)
            off = _off_ground_route(path, s, ax, ay, 38.5)
            if off > 5:
                far.append((round(s), round(ax, 1), round(ay, 1), round(off, 1)))
        s += 1.0
    assert len(N.stops) == 0, "never arrived"
    z = _floor_at(path, min(s, path.total))
    assert z >= 37, f"arrived on the ground floor ({z:.1f}) at {x:.1f}, {y:.1f}, {s:.0f} of {path.total:.0f} yd"
    assert not far, f"the arrow aimed off the ground floor's way (s, aim x, y, yd off): {far}"
    N.Clear()
