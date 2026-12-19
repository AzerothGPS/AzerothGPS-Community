"""Road tolerance in the world grid (item 30, Kooki3z on bbc4c8c4: at +10, Use class spells off, Safe drop 60, from just
east of Camp Taurajo to Bluefen the route ran down the Southern Gold Road to Shady Rest and back up the marsh, 2.6k yd).
The grid's road preference follows Router.RoadFactor (WorldGrid's x.road, in its cost key): +10 a small road bonus
(item 57), -10 the roads strongly. Here it still goes round: the straight way (900 yd) climbs the ridge between (92 to 216 yd up) and
falls about 180 yd to the marsh; its far side needs a drop of about 100 yd (1.15k yd at 100, 1.6k at 70-80, 1.08k from
130), past Safe drop 60. So the trip is round at any tolerance without a fall spell, the shortest at +10."""

import math

import pytest

from test_map_redraw import game  # noqa: F401

TAURAJO_EAST, BLUEFEN = (-2268.0, -2058.0), (-2800.0, -2780.0)


@pytest.fixture
def no_spells_60(game):  # noqa: F811
    lua, ns = game
    st, WG = ns.settings.gps, ns.WorldGrid
    saved = (st.worldGrid, st.safeDropYd, st.useClassSpells, st.roadTolerance, ns.MobAreasPacked, st.avoidElites)
    st.worldGrid, st.safeDropYd, st.useClassSpells = True, 60, False
    # (no elite areas either: 1.4.13's gathered Outraged Pillagers (level 23, (-3648, -2403)) stand on the Southern Gold
    # Road by Shady Rest, 0's way round, and at level 14 their area sent 0's way off the road (2,498 yd for 2,805). The
    # numbers with them off are main's own, every tolerance)
    st.avoidElites = False
    # (no mob camps: at the harness's level 14 the Gold Road's camps past Camp Taurajo are red, and 1.4.10's camp weight
    # (Router.CampExtra, test_mob_camps.py) sends 0's way off the road round them; this is the road preference alone)
    ns.MobAreasPacked = ""
    WG.Set(True)
    lua.execute("AGPS_RT_SPELL = IsPlayerSpell; IsPlayerSpell = function() return false end")
    ns.FallSpells.Refresh()
    yield
    st.worldGrid, st.safeDropYd, st.useClassSpells, st.roadTolerance, ns.MobAreasPacked, st.avoidElites = saved
    WG.Set(bool(saved[0]))
    lua.execute("IsPlayerSpell = AGPS_RT_SPELL")
    ns.FallSpells.Refresh()
    ns.Router.Reset()


def _route(lua, ns, tol, **opts):
    R, WG = ns.Router, ns.WorldGrid
    ns.settings.gps.roadTolerance = tol
    R.Reset()
    WG.routes, WG.order, WG.targets = lua.table(), lua.table(), lua.table()
    r = R.Route(1, TAURAJO_EAST[0], TAURAJO_EAST[1], BLUEFEN[0], BLUEFEN[1], lua.table(**opts))
    ks = [r.kinds[i] for i in range(1, len(r.pts) // 2)]
    road = sum(math.dist((r.pts[2 * i - 1], r.pts[2 * i]), (r.pts[2 * i + 1], r.pts[2 * i + 2]))
               for i in range(1, len(ks) + 1) if ks[i - 1] == R.KIND_ROAD)
    return r.length, road, r.pending


def test_road_tolerance_steers_the_world_grid(game, no_spells_60):  # noqa: F811
    lua, ns = game
    at0, road0, p0 = _route(lua, ns, 0)
    at10, road10, p10 = _route(lua, ns, 10)
    atm10, roadm10, pm10 = _route(lua, ns, -10)
    assert not (p0 or p10 or pm10)
    # (+10: shorter, little road (under a tenth of it); not none since item 57's small road bonus there, ROAD_PRICE_TOP:
    # the straight way's few yards beside a road that runs its way are taken on it, which 0's way round never passes)
    assert at10 < at0 - 200 and road10 < 0.1 * at10, (at10, at0, road10, road0)
    assert atm10 > at0 and roadm10 > road0, (atm10, at0, roadm10, road0)  # (-10: onto the roads)


def test_the_straight_way_needs_a_drop_past_safe_drop_60(game, no_spells_60):  # noqa: F811
    lua, ns = game
    at60, _, _ = _route(lua, ns, 10)
    at130, _, _ = _route(lua, ns, 10, maxDrop=130)
    assert at60 > 2000 and at130 < 1200, (at60, at130)
