"""Item 240 (Kooki3z 2026-12-09, a video by Razorfen Kraul): the elite and enemy-faction areas "shift on the minimap
as I move": their outline grew, shrank and wobbled while the ground slid by smoothly.

Two causes: the circles near the player were picked one by one (walking 300 yd there changed the set 31 times, the
union's outline with it), and the union's 2 px rows started at the lowest circle's bottom or the view's edge, so each
layout cut the circles into other rows. Now a group (an elite area, a town's guards) shows whole, held till it's
ENEMY_NEAR_HOLD_YD past the near distance, and the rows sit on a grid fixed to the world.
"""
import math

import pytest

from test_map_redraw import game  # noqa: F401

pytest.importorskip("lupa.lua51")


def _as(lua, ns, faction):
    lua.execute("UnitFactionGroup = function() return '%s' end" % faction)
    ns.CharDB().faction = faction


def _shown_ids(ns, cont, box, px, py):
    zs = ns.Nav.EnemyZonesShown(cont, *box, px, py, None)
    return sorted(int(zs[i][4]) for i in range(1, len(zs) + 1))


@pytest.mark.parametrize("faction", ["Horde", "Alliance"])
def test_walking_past_razorfen_kraul_keeps_the_same_areas(game, faction):  # noqa: F811
    lua, ns = game
    lua.execute("AGPS_UFG = UnitFactionGroup")
    saved = ns.CharDB().faction
    N = ns.Nav
    try:
        _as(lua, ns, faction)
        N.zoneNear = None
        x, y, c = ns.Layers.MapToWorld(1413, 0.445, 0.889)  # (the video's spot, The Barrens 44.5, 88.9)
        cont = ns.Geo.Base(c)
        box = (x - 1000, y - 1000, x + 1000, y + 1300)  # (one box over the whole walk: only the filter changes)
        first = _shown_ids(ns, cont, box, x, y)
        assert first, "no enemy areas by Razorfen Kraul"
        for step in range(1, 151):  # (300 yd in 2 yd steps: 31 changes of the set before)
            assert _shown_ids(ns, cont, box, x, y + 2 * step) == first, f"the areas changed {2 * step} yd on"
        # (a group shown whole: every circle of an elite area in the box, or none)
        side = N.EnemySide()
        lst = ns.Hostile[cont][side]
        shown = set(first)
        areas = {}
        for i in range(1, len(lst) - 1, 3):
            a = lst.area[i] if lst.area is not None else None
            if a is not None and box[0] - lst[i + 2] <= lst[i] <= box[2] + lst[i + 2] \
                    and box[1] - lst[i + 2] <= lst[i + 1] <= box[3] + lst[i + 2]:
                areas.setdefault(a, set()).add(i)
        for a, ids in areas.items():
            assert ids <= shown or not (ids & shown), f"elite area {a} shown in part"
    finally:
        N.zoneNear = None
        ns.CharDB().faction = saved
        lua.execute("UnitFactionGroup = AGPS_UFG")


def test_an_area_held_till_well_past_the_near_distance(game):  # noqa: F811
    lua, ns = game
    lua.execute("AGPS_UFG = UnitFactionGroup")
    saved = ns.CharDB().faction
    N = ns.Nav
    try:
        _as(lua, ns, "Horde")
        N.zoneNear = None
        x, y, c = ns.Layers.MapToWorld(1413, 0.445, 0.889)
        cont = ns.Geo.Base(c)
        box = (x - 3000, y - 3000, x + 3000, y + 3000)
        near = _shown_ids(ns, cont, box, x, y)
        side = N.EnemySide()
        lst = ns.Hostile[cont][side]
        i = near[0]
        gap = lambda px, py: math.hypot(lst[i] - px, lst[i + 1] - py) - lst[i + 2]  # noqa: E731
        # (straight away from that circle: shown till past the near distance and the hold, then gone)
        ux, uy = x - lst[i], y - lst[i + 1]
        n = math.hypot(ux, uy) or 1
        ux, uy = ux / n, uy / n
        P, H = N.ENEMY_NEAR_PLAYER_YD, N.ENEMY_NEAR_HOLD_YD
        d, last_shown = 0, None
        while d < 2000:
            d += 10
            px, py = x + ux * d, y + uy * d
            ids = _shown_ids(ns, cont, box, px, py)
            if i in ids:
                last_shown = px, py
            else:
                break
        assert last_shown is not None
        assert i not in _shown_ids(ns, cont, box, px, py)
        # (held past P, never past P + H of every circle of its group; this one's own gap at least P)
        assert gap(*last_shown) >= min(P, gap(x, y)) - 10
    finally:
        N.zoneNear = None
        ns.CharDB().faction = saved
        lua.execute("UnitFactionGroup = AGPS_UFG")


def test_the_rows_sit_on_a_grid_fixed_to_the_world(game):  # noqa: F811
    lua, ns = game
    G = ns.GPS
    circles = [(0.0, 0.0, 40.0), (30.0, 10.0, 35.0), (120.0, 0.0, 20.0)]

    def rows(cs, phase, lim=1000):
        t = lua.eval("{}")
        for k, (x, y, r) in enumerate(cs, 1):
            t[k] = lua.table(x, y, r)
        out = G.AvoidedRows(t, 2, lim, None, None, phase)
        return [(out[k][1], out[k][2], out[k][3]) for k in range(1, len(out) + 1)]

    base = rows(circles, 0.3)
    for d in (0.25, 0.7, 1.1, 1.9, 3.6):  # (the view panned by a part of a row: the rows go with the circles)
        moved = rows([(x, y + d, r) for x, y, r in circles], (0.3 + d) % 2)
        assert len(moved) == len(base)
        for (y0, a0, b0), (y1, a1, b1) in zip(base, moved):
            assert y1 - y0 == pytest.approx(d, abs=1e-9) or y1 - y0 == pytest.approx(d - 2, abs=1e-9) \
                or y1 - y0 == pytest.approx(d - 4, abs=1e-9)
        assert sorted((round(a, 6), round(b, 6)) for _, a, b in moved) == \
            sorted((round(a, 6), round(b, 6)) for _, a, b in base)
    # (another circle far below, or the view's edge cutting them: the others' rows where they were)
    more = rows(circles + [(0.0, 400.0, 15.0)], 0.3)
    assert set(base) <= set(more)
    cut = rows(circles, 0.3, lim=25)
    assert cut and {r[0] for r in cut} <= {r[0] for r in base}  # (its rows at the same heights; their spans clipped too)


def test_panning_the_map_by_yards_keeps_the_rows_on_the_ground(game):  # noqa: F811
    # (the GPS map by Brill, as Alliance: zoomed in, walked east a yard or a few at a time past several layouts; every
    # strip's row, measured from where the continent's origin is on the screen, on the same 2 px grid throughout)
    lua, ns = game
    N, G, Geo, st = ns.Nav, ns.GPS, ns.Geo, ns.settings.gps
    lua.execute("AGPS_UFG = UnitFactionGroup AGPS_POS_WAS = AGPS_POS")
    saved, zoom = ns.CharDB().faction, st.zoom
    st.showAvoided = True
    try:
        _as(lua, ns, "Alliance")
        N.Clear()
        N.zoneNear = None
        x, y = 2300.0, 300.0
        lua.execute(f"AGPS_POS = {{ {x}, {y}, 0 }}")
        lua.execute("AGPS_T = AGPS_T + 1")
        G.Follow()
        G.SetZoom(60)
        G.Redraw()
        G.Update()
        phases, sets = set(), set()
        for step in range(40):
            x += 1 + (step % 5)  # (1-5 yd a redraw)
            lua.execute(f"AGPS_POS = {{ {x}, {y}, 0 }}")
            lua.execute("AGPS_T = AGPS_T + 0.3")
            G.Update()
            mv, a = G.markView, G.avoidedAnchor
            assert G.avoidedStripN > 0
            wx, wy = Geo.ScreenOffset(mv.x, mv.y, 0, 0)
            _, oy = Geo.Rotate(wx * mv.s, wy * mv.s, mv.rot)
            for k in range(1, G.avoidedStripN + 1):
                t = G.avoidedStrips[k]
                if t._shown:
                    phases.add(round(((a._pt[5] + t._pt[5]) - oy) % 2, 3) % 2)
            sets.add(tuple(_shown_ids(ns, 0, (x - 800, y - 800, x + 800, y + 800), x, y)))
        assert len(phases) == 1, f"the rows moved against the ground: {sorted(phases)}"
    finally:
        st.zoom = zoom
        N.zoneNear = None
        ns.CharDB().faction = saved
        lua.execute("UnitFactionGroup = AGPS_UFG AGPS_POS = AGPS_POS_WAS")
