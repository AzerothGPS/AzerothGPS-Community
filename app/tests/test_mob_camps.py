"""Mob camps weigh on the walks (1.4.10, the ideas page's #6, Kooki3z 2026-12-07): routes go round ordinary (not elite)
enemy camps far above the player's level (Router.CAMP_HIGH_OVER: red to them), and give a little weight to camps about
their level too, without asking. That weight shrinks as the shortcut preference ("Roads or shortcuts", the Road
tolerance) grows: twice Router.CAMP_SAME_EXTRA at -10, none at +10. The camps are Data/Mobs.lua's own (each camp with its
levels; the elites are the elite areas'), read the first time a search asks (Router.CampIndex). Choosing costs only: the
route's yards and its time are its own (ETAs honest)."""
import math

import pytest

# (open ground in the Barrens, south of the Crossroads: a walk straight down x = -1500)
A, B = (-1500.0, -2300.0), (-1500.0, -2900.0)
CAMP = (-1500.0, -2600.0)  # (a camp right on that line)


@pytest.fixture(scope="module")
def game():
    pytest.importorskip("lupa.lua51")
    from azerothgps.gameharness import start

    lua, ns = start()
    ns.Nav.FUN = False
    return lua, ns


@pytest.fixture
def horde(game):
    lua, ns = game
    st = ns.settings.gps
    lua.execute("AGPS_C_UFG = UnitFactionGroup AGPS_C_LVL = AGPS_LEVEL")
    saved = (ns.CharDB().faction, st.roadTolerance, st.avoidHighZones, st.useFlights, st.worldGrid, ns.MobsPacked)
    st.useFlights = False
    lua.execute("UnitFactionGroup = function() return 'Horde' end")
    ns.CharDB().faction = "Horde"
    yield lua, ns
    ns.Nav.Clear()
    ns.Nav.route = None
    (ns.CharDB().faction, st.roadTolerance, st.avoidHighZones, st.useFlights, st.worldGrid, ns.MobsPacked) = saved
    lua.execute("UnitFactionGroup = AGPS_C_UFG AGPS_LEVEL = AGPS_C_LVL")
    ns.Router.Reset()


def _packed(*camps):
    """A Data/Mobs.lua string of camps (name, lo, hi, rank, x, y), each its own mob, the enemy of both sides."""
    return "\n".join(f"{i + 1}|{name}|{lo}|{hi}|B|{rank}|1 {x:.0f} {y:.0f} 0"
                     for i, (name, lo, hi, rank, x, y) in enumerate(camps))


def _route(lua, ns, a=A, b=B):
    N, R, WG = ns.Nav, ns.Router, ns.WorldGrid
    N.Clear()
    R.Reset()
    WG.routes, WG.order = lua.table(), lua.table()
    lua.execute(f"AGPS_POS = {{ {a[0]}, {a[1]}, 1 }}")
    N.SetStops(lua.eval(f"{{ {{ x = {b[0]}, y = {b[1]}, cont = 1, name = 'stop' }} }}"), False, "red")
    N.Invalidate(True, True)
    r = N.Route(a[0], a[1], 1)
    assert r and not r.pending
    return r


def _pts(r):
    out = []
    for part in r.parts.values():
        p = part.pts
        out += [(p[i], p[i + 1]) for i in range(1, len(p), 2)]
    return out


def _nearest(r, x, y):
    best = math.inf
    for (x1, y1), (x2, y2) in zip(_pts(r), _pts(r)[1:]):
        dx, dy = x2 - x1, y2 - y1
        t = 0.0 if dx == dy == 0 else max(0.0, min(1.0, ((x - x1) * dx + (y - y1) * dy) / (dx * dx + dy * dy)))
        best = min(best, math.hypot(x1 + dx * t - x, y1 + dy * t - y))
    return best


def _length(r):
    return sum(math.hypot(x2 - x1, y2 - y1) for (x1, y1), (x2, y2) in zip(_pts(r), _pts(r)[1:]))


def test_the_camps_are_read_from_the_mobs_data_without_the_elites(horde):
    lua, ns = horde
    R = ns.Router
    ns.MobsPacked = _packed(("Raptor", 20, 21, 0, 100, 200), ("Elite Ogre", 30, 31, 1, 400, 200),
                            ("Rare Boar", 12, 12, 4, 700, 200)) + "\n4|Camps|5|9|A|0|5,6:1 1000 0 0 50 0 0;8,9:1 2000 0 0"
    idx = R.CampIndex()
    camps = set()
    # (each camp once, in the bucket it stands in: five bytes, its x and y in the bucket, its levels and side)
    for k, b in idx[1].items():
        bx, by = int(k) // 65536, int(k) % 65536
        raw = b.encode("latin-1") if isinstance(b, str) else bytes(b)
        for i in range(0, len(raw), 5):
            cx, cy, lo, hi, sd = raw[i:i + 5]
            camps.add((bx * R.CAMP_BUCKET + cx, by * R.CAMP_BUCKET + cy, lo, hi, sd))
    # (no elites: the elite areas have them; a rare is a camp; each camp its own levels; side A: the Alliance's enemy)
    assert camps == {(100, 200, 20, 21, 3), (700, 200, 12, 12, 3), (1000, 0, 5, 6, 1), (1050, 0, 5, 6, 1),
                     (2000, 0, 8, 9, 1)}
    assert lua.eval("function(a, b) return rawequal(a, b) end")(R.CampIndex(), idx)  # (read once)


def test_the_weights_by_level_and_the_shortcut_preference(horde):
    lua, ns = horde
    R, st = ns.Router, ns.settings.gps
    ns.MobsPacked = _packed(("Raptor", 20, 21, 0, 100, 200), ("Boar", 10, 11, 0, 400, 200), ("Rat", 3, 4, 0, 700, 200))
    lua.execute("AGPS_LEVEL = 10")
    st.roadTolerance, st.avoidHighZones = 0, None
    assert R.CampExtraAt(1, 100, 200) == R.CAMP_HIGH_FACTOR - 1  # (10 levels over: red, gone round)
    assert R.CampExtraAt(1, 100 + R.CAMP_HIGH_REACH_YD - 1, 200) > 0 and R.CampExtraAt(1, 100 + R.CAMP_HIGH_REACH_YD + 1, 200) == 0
    assert R.CampExtraAt(1, 400, 200) == pytest.approx(R.CAMP_SAME_EXTRA)  # (its level: a little, at 0)
    assert R.CampExtraAt(1, 700, 200) == 0  # (gray to them: nothing)
    st.roadTolerance = -10  # ("Stick to roads": twice that)
    assert R.CampExtraAt(1, 400, 200) == pytest.approx(2 * R.CAMP_SAME_EXTRA)
    st.roadTolerance = 5
    assert R.CampExtraAt(1, 400, 200) == pytest.approx(R.CAMP_SAME_EXTRA / 2)
    st.roadTolerance = 10  # ("Cut across": none)
    assert R.CampExtraAt(1, 400, 200) == 0 and R.CampExtraAt(1, 100, 200) == R.CAMP_HIGH_FACTOR - 1
    st.avoidHighZones = False  # (and the zones too high not avoided: nothing weighed at all)
    assert R.CampSetup() is None and R.CampExtraAt(1, 100, 200) == 0
    st.avoidHighZones, st.roadTolerance = None, 0
    lua.execute("AGPS_LEVEL = 19")  # (the raptors its level now)
    assert R.CampExtraAt(1, 100, 200) == pytest.approx(R.CAMP_SAME_EXTRA)
    k19 = R.CampKey()
    lua.execute("AGPS_LEVEL = 20")
    assert R.CampKey() != k19  # (a level up: the road network built again for it, Router's GraphKey)


def test_a_walk_goes_round_a_camp_far_above_the_players_level(horde):
    lua, ns = horde
    st = ns.settings.gps
    st.worldGrid, st.roadTolerance = True, 10
    lua.execute("AGPS_LEVEL = 10")
    ns.MobsPacked = _packed(("Nobody", 1, 1, 0, 0, 0))
    plain = _route(lua, ns)
    assert _nearest(plain, *CAMP) < 15  # (straight past the spot with no camp there)
    ns.MobsPacked = _packed(("Test Raptor", 20, 21, 0, *CAMP))
    r = _route(lua, ns)
    assert _nearest(r, *CAMP) > ns.Router.CAMP_HIGH_REACH_YD - 2, _pts(r)
    assert r.totalYards < plain.totalYards * 1.15  # (round it, not far)
    # (the yards and the time are the route's own: the camp's cost chose the way, it isn't in them)
    assert r.walkYards == pytest.approx(_length(r), abs=1)
    lua.execute("AGPS_LEVEL = 25")  # (gray now: straight through)
    r = _route(lua, ns)
    assert _nearest(r, *CAMP) < 15


def test_an_elite_camp_is_left_to_the_elite_areas(horde):
    lua, ns = horde
    st = ns.settings.gps
    st.worldGrid, st.roadTolerance = True, 10
    lua.execute("AGPS_LEVEL = 10")
    ns.MobsPacked = _packed(("Test Ogre", 20, 21, 1, *CAMP))
    assert ns.Router.CampExtraAt(1, *CAMP) == 0
    r = _route(lua, ns)
    assert _nearest(r, *CAMP) < 15


def test_a_stop_in_a_camp_is_reached(horde):
    """A quest's camp is often the stop: within Router.LIGHT_END_YD of a walk's ends nothing is weighed."""
    lua, ns = horde
    st = ns.settings.gps
    st.worldGrid, st.roadTolerance = True, 10
    lua.execute("AGPS_LEVEL = 10")
    ns.MobsPacked = _packed(("Test Raptor", 20, 21, 0, *CAMP))
    r = _route(lua, ns, A, CAMP)
    x, y = _pts(r)[-1]
    assert math.hypot(x - CAMP[0], y - CAMP[1]) < 5 and r.totalYards < 330


def test_a_ghost_weighs_no_camps(horde):
    lua, ns = horde
    lua.execute("AGPS_LEVEL = 10")
    ns.MobsPacked = _packed(("Test Raptor", 20, 21, 0, *CAMP))
    N = ns.Nav
    N.ghostRun = True
    try:
        assert ns.Router.CampSetup() is None and ns.Router.CampExtraAt(1, *CAMP) == 0
    finally:
        N.ghostRun = None
