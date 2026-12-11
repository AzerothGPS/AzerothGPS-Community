"""1.4.11 (Kooki3z 2026-12-10, on the 1.4.10 test build: "booty bay routing doesn't seem to work"). His map showed a
straight line from the auction house's low walkway to the inn, half of it a wavy swim across the town's walkways and
roofs, and the height strip said "Up 19 yd, down 5 yd".

That line was world routing's stand-in while the walk is worked out (Router.GridWaiting: no sketch over the map tiles'
ways inside one town, so the straight line marked `unknownLine`, Nav's part `unknown`, meant as a dashed, faded
direction only). But its swims came from the terrain's 8 yd water cells (Passability.WaterSpans), and Booty Bay's
walkways stand over the bay's water: the line was drawn as a solid wavy swim, timed as one, and the strip showed the
ground under it. A direction only has no swims and no height profile now; the walk that lands is the town's own (the
fine patch's, up the stairs, no swim)."""

from __future__ import annotations

import math

import pytest

pytest.importorskip("lupa.lua51")

START = (-14461.7, 441.7)  # (his spot from the screenshot: the auction house's low walkway, Stranglethorn 27.6, 77.9)
INN = (-14459.8, 492.4)  # (the stop in the screenshot, by Innkeeper Skindle)


@pytest.fixture(scope="module")
def game():
    from azerothgps.gameharness import start
    lua, ns = start()
    st = ns.settings.gps
    st.cityGrid, st.worldGrid = True, True
    st.avoidHostile, st.avoidHighZones = False, False
    ns.WorldGrid.Set(True)
    ns.CityGrid.Set(True)
    ns.Nav.FUN = False
    yield lua, ns
    ns.Router.SYNC_WALKS = True
    st.cityGrid, st.worldGrid = False, False
    ns.WorldGrid.Set(False)
    ns.CityGrid.Set(False)


def _ask(lua, ns):
    R, N = ns.Router, ns.Nav
    R.Reset()
    R.SYNC_WALKS = False
    N.Clear()
    lua.execute(f"AGPS_LEVEL = 30; AGPS_MAP = 1434; AGPS_T = 1000; AGPS_POS = {{ {START[0]}, {START[1]}, 0 }}")
    N.SetStops(lua.eval(f"{{ {{ cont = 0, x = {INN[0]}, y = {INN[1]}, z = 15.2, name = 'Innkeeper Skindle' }} }}"),
               False, "red")
    return N.Route(START[0], START[1], 0)


def _land(lua, ns, ticks=600):
    R, N = ns.Router, ns.Nav
    now = lua.eval("function() return os.clock() * 1000 end")
    r = None
    try:
        for tick in range(ticks):
            lua.execute(f"AGPS_T = {1000 + tick * 0.05}")
            r = N.Route(START[0], START[1], 0)
            if r is not None and not r.pending:
                return r
            t0 = now()
            while R.HasWork() and now() - t0 < 8:
                res = R.Pump(now() + 4, now)
                done, fixed = res if isinstance(res, tuple) else (res, None)
                if done:
                    N.SearchDone(fixed)
    finally:
        while R.HasWork():
            R.Pump(now() + 50, now)
        R.SYNC_WALKS = True
    return r


def test_the_stand_in_line_across_booty_bay_is_no_swim_and_has_no_height_strip(game):
    lua, ns = game
    N, MX = ns.Nav, ns.MapExtras
    r = _ask(lua, ns)
    try:
        assert r is not None and r.pending and N.UnknownLine(r), "not the stand-in line"
        part = r.parts[1]
        assert len(part.pts) == 4  # (the straight line: a direction only)
        # (the terrain's water cells under the walkways: it was 31 yd swum, drawn wavy over the town)
        assert ns.Passability.WaterSpans(0, START[0], START[1], INN[0], INN[1])
        assert not N.SwimSpans(part, 1)
        assert (r.swimYards or 0) == 0
        ns.settings.gps.heightProfile = True
        assert MX.StripWanted(lua.eval("{}"), r) is None  # ("Up 19 yd, down 5 yd": the ground under a guess)
    finally:
        _land(lua, ns)


def test_the_walk_that_lands_is_the_town_s_own_up_to_the_inn(game):
    lua, ns = game
    N = ns.Nav
    _ask(lua, ns)
    r = _land(lua, ns)
    assert r is not None and not r.pending and not r.noWay
    part = r.parts[1]
    pts = [(part.pts[i], part.pts[i + 1]) for i in range(1, len(part.pts) + 1, 2)]
    fz = [part.fz[i] for i in range(1, len(part.fz) + 1)]
    assert len(pts) > 2 and not N.UnknownLine(r)
    assert math.dist(pts[-1], INN) < 3 and abs(fz[-1] - 15.2) < 2  # (on the inn's floor)
    assert (r.swimYards or 0) == 0  # (up the walkways, not through the bay under them)
    length = sum(math.dist(pts[i], pts[i + 1]) for i in range(len(pts) - 1))
    assert length < 120, length
