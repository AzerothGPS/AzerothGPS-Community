"""The floor followed keeps to the player's own floor where the roads don't show it (1.4.8; the data volunteers' route
flips, Kooki3z approved 2026-12-05). The world grid and city grid on (AGPS_TEST_WORLD_GRID=1's routing).

Grom'gol: on the beach by the zeppelin tower the grid was sure of the sand's floor (2.5), but a recalculation started on
the route's own heights by the player, the tower's ramp overhead (32): the route went up the tower and back, and turned
again once past it (Nav.StartFloor, N.ROUTE_Z_OVER_GRID). Out of the cities the following measured the player on no
floor at all, the route's nearest piece by x and y (N.RouteFloorFollowed).

Orgrimmar's Drag: the street (28) runs on under a bridge (44) with only the bridge's road there, and the Cleft of
Shadow's floor (3 down to -3) has none along it under the walkways over it. With no road at about the floor followed
near, N.TrackCityZ took the player as off it, onto the road overhead, or lost it and started again up there; the route
worked out again from up there went back and round. The city's grid has those floors (N.CityGridFloorAt)."""

import math

import pytest

pytest.importorskip("lupa")

GROMGOL = dict(cont=0, x=-12420.7, y=178.4, stop=(-10622.7, 1641.1, None), a=(-12428.0, 189.5),
               b=(-12432.5, 195.1), side="Horde")
DRAG = dict(cont=1, x=1786.5, y=-4511.5, stop=(1955.5, -4735.5, 49.7), a=(1775.0, -4506.7), b=(1771.6, -4504.4),
            side="Horde", back=True)
CLEFT = dict(cont=1, x=1685.0, y=-4281.7, stop=(-232.7, -3208.9, None), a=(1680.2, -4276.3), b=(1672.6, -4276.0),
             side="Horde")


@pytest.fixture(scope="module")
def game():
    from azerothgps.gameharness import start
    lua, ns = start()
    st = ns.settings.gps
    st.worldGrid, st.cityGrid = True, True
    ns.WorldGrid.Set(True)
    ns.CityGrid.Set(True)
    ns.Nav.FUN = False
    lua.execute("AGPS_LEVEL = 60; IsIndoors = function() return false end")
    return lua, ns


def _route(lua, ns, x, y, cont):
    N, R = ns.Nav, ns.Router
    now = lua.eval("function() return os.clock() * 1000 end")
    R.SYNC_WALKS = False
    r = None
    try:
        for _ in range(600):
            lua.execute("AGPS_T = AGPS_T + 0.05")
            r = N.Route(x, y, cont)
            t1 = now()
            while R.HasWork() and now() - t1 < 8:
                res = R.Pump(now() + 4, now)
                done, fixed = res if isinstance(res, tuple) else (res, None)
                if done:
                    N.SearchDone(fixed)
            if (r and not r.pending) or (r is None and N.noWayGrid and not N.warming):
                break
    finally:
        while R.HasWork():
            R.Pump(now() + 50, now)
        R.SYNC_WALKS = True
    return r


def _followed_piece_z(r, px, py):
    """The height of the route's piece the player is followed on (from r.followIdx), by (px, py)."""
    full = r and r.fullFirst
    if not full or not full.pts or not full.fz:
        return None
    pts = [full.pts[i] for i in range(1, len(full.pts) + 1)]
    for i in range(int(r.followIdx or 1) - 1, len(pts) // 2 - 1):
        ax, ay, bx, by = pts[2 * i:2 * i + 4]
        vx, vy = bx - ax, by - ay
        n2 = vx * vx + vy * vy
        if n2 <= 0.01:
            continue
        t = max(0.0, min(1.0, ((px - ax) * vx + (py - ay) * vy) / n2))
        za, zb = full.fz[i + 1], full.fz[i + 2]
        if isinstance(za, (int, float)) and isinstance(zb, (int, float)):
            return za + (zb - za) * t
        return za
    return None


def _walk(lua, ns, c, k0, k1, seed=None):
    """Walk the line through the case's spot from k0 to k1 yd (2 yd a step, the floor trackers updated 4 times a step,
    the route worked out again at each step); yields (k, route, player x, y)."""
    N, R = ns.Nav, ns.Router
    ns.CharDB().faction = c["side"]
    lua.execute(f"UnitFactionGroup = function() return '{c['side']}', '{c['side']}' end")
    ang = math.atan2(c["b"][1] - c["a"][1], c["b"][0] - c["a"][0]) + (0 if c.get("back") else math.pi)
    ns.WorldGrid.Reset()
    R.Reset()
    N.Clear()
    N.ResetTrack()
    N.ResetGridTrack()
    sx, sy = c["x"] + k0 * math.cos(ang), c["y"] + k0 * math.sin(ang)
    lua.execute(f"AGPS_T = (AGPS_T or 0) + 1000; AGPS_POS = {{ {sx}, {sy}, {c['cont']} }}")
    s = c["stop"]
    z = f", z = {s[2]}" if s[2] is not None else ""
    N.SetStops(lua.eval(f"{{ {{ x = {s[0]}, y = {s[1]}, cont = {c['cont']}{z}, name = 'stop' }} }}"), False, "red")
    if seed is not None:
        N.SetTrackForTests(c["cont"], sx, sy, seed)
    for k in range(k0, k1 + 1, 2):
        px, py = c["x"] + k * math.cos(ang), c["y"] + k * math.sin(ang)
        for q in range(4):
            qx, qy = px - (3 - q) * 0.5 * math.cos(ang), py - (3 - q) * 0.5 * math.sin(ang)
            lua.execute(f"AGPS_T = AGPS_T + 0.075; AGPS_POS = {{ {qx}, {qy}, {c['cont']} }}")
            N.Status(qx, qy, c["cont"])
        N.Invalidate(False)
        yield k, _route(lua, ns, px, py, c["cont"]), px, py


def test_gromgol_beach_route_starts_on_the_sand_not_the_tower_ramp_overhead(game):
    lua, ns = game
    N = ns.Nav
    seen = []
    for k, r, px, py in _walk(lua, ns, GROMGOL, -32, -20):
        gz = N.GridStartZ(0, px, py)
        rz = _followed_piece_z(r, px, py)
        if gz is not None and rz is not None:
            seen.append((k, round(gz, 1), round(rz, 1)))
    assert seen, "the grid had no floor on the beach"
    assert all(abs(rz - gz) <= 8 for _, gz, rz in seen), seen  # (main: the ramp's 31.8 over the sand's 2.5)


def test_drag_street_under_the_bridge_stays_on_the_street(game):
    lua, ns = game
    N = ns.Nav
    zs = [(k, N.FollowedZ(1)) for k, r, px, py in _walk(lua, ns, DRAG, 8, 24, seed=27.8)]
    assert all(z is not None and z < 34 for _, z in zs), zs  # (main: the bridge's 44)


def test_cleft_of_shadow_floor_is_kept_under_the_walkways(game):
    lua, ns = game
    N = ns.Nav
    zs = [(k, N.FollowedZ(1)) for k, r, px, py in _walk(lua, ns, CLEFT, -30, -14, seed=3.2)]
    assert all(z is not None and z < 10 for _, z in zs), zs  # (main: lost, then 27.9 and 50.6 overhead)
