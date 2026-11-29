"""1.4.3: Orgrimmar, up the ramp by the Hall of Legends to the Rogue Trainers (Kooki3z 2026-11-28, level 60 Horde, 453 yd:
"seems buggy, got confused here, seems like its losing my height and doesn't revalidate the route again"; the route
looped up the west side, made a U-turn at the top and came back down across the Valley of Strength).

With the floor commit on (Nav.FLOOR_COMMIT, off for 1.4.3), the way committed to along the floor under the ramp was
kept while he walked up it. Walked up the way the route itself shows from the ramp's foot, the route is worked out from
the floor he's on at every step: it goes on ahead, never back the way he came, and what's left of it only shrinks.
"""

import math

import pytest

pytest.importorskip("lupa")

ORMOK = (1762.9, -4296.4, 7.5)  # (Rogue Trainer, the Cleft of Shadow: Data/Npcs.lua's spawn)
STARTS = [(1637.0, -4273.0, 26.0), (1637.0, -4273.0, 2.0)]  # (by the Hall of Legends: the ramp's floor, the floor under)


@pytest.fixture(scope="module")
def game():
    from azerothgps.gameharness import start
    lua, ns = start()
    st = ns.settings.gps
    st.cityGrid, st.worldGrid = True, True
    ns.WorldGrid.Set(True)
    ns.CityGrid.Set(True)
    ns.Nav.FUN = False
    ns.CharDB().faction = "Horde"
    lua.execute('UnitFactionGroup = function() return "Horde", "Horde" end; AGPS_LEVEL = 60')
    return lua, ns


def _dense(pts, step=2.0):
    out = []
    for a, b in zip(pts, pts[1:]):
        n = max(1, int(math.dist(a[:2], b[:2]) / step))
        out += [tuple(a[j] + (b[j] - a[j]) * k / n for j in range(3)) for k in range(n)]
    return out + [pts[-1]]


def _along(path):
    out = [0.0]
    for a, b in zip(path, path[1:]):
        out.append(out[-1] + math.dist(a[:2], b[:2]))
    return out


def _where(path, al, x, y, z, lo=0.0):
    best = None
    for a, b, la, lb in zip(path, path[1:], al, al[1:]):
        if lb < lo:
            continue
        dx, dy = b[0] - a[0], b[1] - a[1]
        L2 = dx * dx + dy * dy or 1e-9
        f = max(0.0, min(1.0, ((x - a[0]) * dx + (y - a[1]) * dy) / L2))
        if z is not None and abs(a[2] + (b[2] - a[2]) * f - z) > 6:
            continue
        d = math.hypot(a[0] + dx * f - x, a[1] + dy * f - y)
        if best is None or d < best[0]:
            best = (d, la + (lb - la) * f)
    return best


@pytest.mark.parametrize("start", STARTS, ids=["on-the-ramp", "under-it"])
def test_up_the_ramp_by_the_hall_of_legends_the_route_goes_on_ahead(game, start):
    lua, ns = game
    N, G = ns.Nav, ns.GPS
    x0, y0, z0 = start
    N.Clear()
    N.ResetGridTrack()
    N.ResetRouteTrack()
    N.ResetTrack()
    lua.execute(f"AGPS_T = (AGPS_T or 1000) + 60; AGPS_MAP = 1454; AGPS_POS = {{ {x0}, {y0}, 1 }}")
    N.SetTrackForTests(1, x0, y0, z0)  # (the floor he's on, followed there)
    try:
        assert G.AddStopAt(ORMOK[0], ORMOK[1], "Ormok", 1, None, ORMOK[2])
        G.ConfirmRoute()
        for _ in range(10):
            lua.execute("AGPS_T = AGPS_T + 0.5")
            G.Update()
        r = N.route
        assert r is not None and not r.pending and r.fullFirst is not None and r.fullFirst.fz is not None
        full = r.fullFirst
        n = len(full.pts) // 2
        way = [(full.pts[2 * i - 1], full.pts[2 * i], full.fz[i]) for i in range(1, n + 1)]
        assert abs(way[0][2] - z0) < 6, (way[0], z0)  # (from his floor)
        first_len = r.length
        path = _dense(way)
        al = _along(path)
        back, grew, prev = [], [], None
        for i, (x, y, z) in enumerate(path[:-15]):
            lua.execute(f"AGPS_T = AGPS_T + 0.3; AGPS_POS[1], AGPS_POS[2] = {x}, {y}")
            G.Update()
            r = N.route
            if r is None or r.pending:
                continue
            left = al[-1] - al[i]
            if prev is not None and r.length > prev + 25:
                grew.append((i, round(x), round(y), round(z), round(prev), round(r.length)))
            prev = r.length
            if r.length > left * 1.3 + 40:  # (round by a loop: much more than the way left)
                grew.append((i, round(left), round(r.length)))
            # (its next 6 to 25 yd: on along the way walked, not back)
            pts, fz, k0 = r.pts, r.fullFirst.fz, r.followIdx
            acc, last = 0.0, None
            for k in range(2, len(pts) // 2 + 1):
                acc += math.hypot(pts[2 * k - 1] - pts[2 * k - 3], pts[2 * k] - pts[2 * k - 2])
                if acc > 25:
                    break
                zk = fz[k0 + k - 1] if fz is not None and k0 + k - 1 <= len(fz) else None
                w = _where(path, al, pts[2 * k - 1], pts[2 * k], zk)
                if acc >= 6 and w and w[0] < 4:
                    last = w[1]
            if last is not None and last < al[i] - 3:
                back.append((i, round(x), round(y), round(z), round(last - al[i])))
        assert not back, back[:8]
        assert not grew, grew[:8]
        assert first_len < 600, first_len
    finally:
        N.Clear()
