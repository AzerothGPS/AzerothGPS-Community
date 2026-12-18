"""Mob camps weigh on the walks (1.4.10, the ideas page's #6, Kooki3z 2026-12-07): routes go round ordinary (not elite)
enemy camps far above the player's level (Router.CAMP_HIGH_OVER: red to them), and keep out of the aggro reach of camps
about their level too (1.4.16, Kooki3z 2026-12-17: "routing on +3 still goes right into their aggro range"), without
asking: Router.CAMP_SAME_EXTRA a yard within the game's aggro reach (Router.CampReach: 20 yd a mob of the player's level,
a yard more a level over), lower camps a little (CAMP_LOW_EXTRA), gray ones nothing. That weight shrinks as the shortcut
preference ("Roads or shortcuts", the Road tolerance) grows (Router.CampLean): twice it at -10, most of it at +3, none at
+10. The camps are Data/Mobs.lua's own (each camp with its levels; the elites are the elite areas'), read the first time
a search asks (Router.CampIndex). Choosing costs only: the route's yards and its time are its own (ETAs honest)."""
import math
import re
from pathlib import Path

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
    assert R.CampExtraAt(1, 400, 200) == pytest.approx(R.CAMP_SAME_EXTRA)  # (its level: within its aggro reach, at 0)
    # (a level over: the game's 20 yd and one more, and its mobs' wander)
    reach = R.CAMP_AGGRO_YD + 1 + R.CAMP_WANDER_YD
    assert R.CampReach(11, 10) == reach
    assert R.CampExtraAt(1, 400 + reach - 1, 200) > 0 and R.CampExtraAt(1, 400 + reach + 1, 200) == 0
    assert R.CampExtraAt(1, 700, 200) == 0  # (gray to them: nothing)
    st.roadTolerance = -10  # ("Stick to roads": twice that)
    assert R.CampExtraAt(1, 400, 200) == pytest.approx(2 * R.CAMP_SAME_EXTRA)
    st.roadTolerance = 3  # (Kooki3z's +3: most of it still, 1.4.10's was 0.18 a yard)
    assert R.CampExtraAt(1, 400, 200) == pytest.approx(0.91 * R.CAMP_SAME_EXTRA)
    assert R.CampExtraAt(1, 400, 200) > 0.75
    st.roadTolerance = 5
    assert R.CampExtraAt(1, 400, 200) == pytest.approx(0.75 * R.CAMP_SAME_EXTRA)
    st.roadTolerance = 9  # (never none before "Cut across")
    assert R.CampExtraAt(1, 400, 200) > 0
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


def test_reach_and_gray_by_level(horde):
    """The game's rules, as Router.CampReach and Router.CampGray have them."""
    lua, ns = horde
    R = ns.Router
    w = R.CAMP_WANDER_YD
    assert R.CampReach(41, 41) == 20 + w and R.CampReach(45, 41) == 24 + w and R.CampReach(37, 41) == 16 + w
    assert R.CampReach(80, 10) == R.CAMP_AGGRO_MAX_YD + w and R.CampReach(1, 30) == R.CAMP_AGGRO_MIN_YD + w
    # (gray: at most level - 5 - level / 10 under 40, level - 1 - level / 5 from 40 to 59)
    assert R.CampGray(5) == 0 and R.CampGray(10) == 4 and R.CampGray(25) == 18 and R.CampGray(41) == 32
    assert R.CampGray(59) == 47


def test_a_lower_camp_weighs_a_little_and_a_gray_one_nothing(horde):
    lua, ns = horde
    R, st = ns.Router, ns.settings.gps
    lua.execute("AGPS_LEVEL = 41")
    st.roadTolerance, st.avoidHighZones = 0, None
    ns.MobsPacked = _packed(("Glade Viper", 37, 38, 0, 100, 200), ("Rat", 31, 32, 0, 400, 200),
                            ("Mauler", 39, 39, 0, 700, 200))
    assert R.CampExtraAt(1, 100, 200) == pytest.approx(R.CAMP_LOW_EXTRA)  # (green to a 41: a little)
    assert R.CampExtraAt(1, 400, 200) == 0  # (gray)
    assert R.CampExtraAt(1, 700, 200) == pytest.approx(R.CAMP_SAME_EXTRA)  # (two under: about their level)


@pytest.mark.parametrize("tol", [0, 3, 5])
def test_a_walk_keeps_out_of_the_aggro_reach_of_a_camp_about_the_players_level(horde, tol):
    """Kooki3z 2026-12-17: "routing on +3 still goes right into their aggro range". A camp 3 levels over the player's,
    right on the line, at Roads or shortcuts +3: round it, out of its mobs' reach, and not far round."""
    lua, ns = horde
    R, st = ns.Router, ns.settings.gps
    st.worldGrid, st.roadTolerance = True, tol
    lua.execute("AGPS_LEVEL = 10")
    ns.MobsPacked = _packed(("Nobody", 1, 1, 0, 0, 0))
    plain = _route(lua, ns)
    assert _nearest(plain, *CAMP) < 15
    ns.MobsPacked = _packed(("Test Boar", 12, 13, 0, *CAMP))
    r = _route(lua, ns)
    # (the game's aggro reach for a mob 3 levels over: 23 yd)
    assert _nearest(r, *CAMP) > R.CAMP_AGGRO_YD + 3, (tol, _pts(r))
    assert r.totalYards < plain.totalYards * 1.1  # (a bend round, never a long detour)
    assert r.walkYards == pytest.approx(_length(r), abs=1)


def test_a_wide_camp_is_walked_through_not_far_round(horde):
    """Never far round: a yard within reach costs at most 1 + CAMP_SAME_EXTRA (at 0), so a camp across the whole way is
    walked through when going round it would be more than that many times longer."""
    lua, ns = horde
    st = ns.settings.gps
    st.worldGrid, st.roadTolerance = True, 3
    lua.execute("AGPS_LEVEL = 10")
    ns.MobsPacked = _packed(("Nobody", 1, 1, 0, 0, 0))
    plain = _route(lua, ns)
    wall = [("Test Boar", 12, 13, 0, -1500 + dx, -2600) for dx in range(-600, 601, 30)]
    ns.MobsPacked = _packed(*wall)
    r = _route(lua, ns)
    assert r.totalYards < plain.totalYards * 1.15, r.totalYards


# (Kooki3z's own: a level 41 Horde mage in Riverglades, Roads or shortcuts +3, past the Twilight camp's Maulers (41-42)
# and Instigators (39-40) and the Plains Prowlers (39-40): 1.4.15 walked 109 yd within their mobs' aggro reach)
RIVERGLADES = ((-7550.0, -5150.0), (-7450.0, -5800.0))


def _shipped_camps(lvl, box):
    """Data/Mobs.lua's camps (x, y, lo, hi) on Eastern Kingdoms within `box`, the Horde's enemies, no elites."""
    src = (Path(__file__).resolve().parents[2] / "addon/AzerothGPS/Data/Mobs.lua").read_text(encoding="utf-8")
    body = src.split("[==[", 1)[1].split("]==]", 1)[0]
    out = []
    for line in body.strip().split("\n"):
        p = line.split("|")
        lo0, hi0, side, rank = int(p[2]), int(p[3]), p[4], int(p[5])
        if side not in "BH" or rank in (1, 2, 3):
            continue
        for g in p[6].split(";"):
            lo, hi = lo0, hi0
            m = re.match(r"^(\d+),(\d+):(.*)$", g)
            if m:
                lo, hi, g = int(m[1]), int(m[2]), m[3]
            nums = [int(t) for t in re.findall(r"-?\d+", g)]
            cont, x, y = nums[0], nums[1], nums[2]
            spots = [(x, y)]
            for k in range(4, len(nums) - 1, 3):
                x, y = x + nums[k], y + nums[k + 1]
                spots.append((x, y))
            if cont == 0:
                out += [(x, y, lo, hi) for x, y in spots if box[0] <= x <= box[1] and box[2] <= y <= box[3]]
    return out


def _aggro_yards(r, camps, lvl):
    """Yards of route `r` within the game's aggro reach (20 yd at the player's level, a yard a level, 5..45) of a camp
    from two levels under theirs up."""
    near = [(x, y, max(5, min(45, 20 + hi - lvl)) ** 2) for x, y, lo, hi in camps if hi >= lvl - 2]
    yards = 0.0
    pts = _pts(r)
    for (x1, y1), (x2, y2) in zip(pts, pts[1:]):
        d = math.hypot(x2 - x1, y2 - y1)
        n = max(1, int(d / 2))
        for k in range(n):
            t = (k + 0.5) / n
            x, y = x1 + (x2 - x1) * t, y1 + (y2 - y1) * t
            if any((cx - x) ** 2 + (cy - y) ** 2 <= r2 for cx, cy, r2 in near):
                yards += d / n
    return yards


def _route_ek(lua, ns, a, b):
    N, R, WG = ns.Nav, ns.Router, ns.WorldGrid
    N.Clear()
    R.Reset()
    WG.routes, WG.order = lua.table(), lua.table()
    lua.execute(f"AGPS_POS = {{ {a[0]}, {a[1]}, 0 }}")
    N.SetStops(lua.eval(f"{{ {{ x = {b[0]}, y = {b[1]}, cont = 0, name = 'stop' }} }}"), False, "red")
    N.Invalidate(True, True)
    r = N.Route(a[0], a[1], 0)
    assert r and not r.pending
    return r


def test_riverglades_at_plus_3_keeps_out_of_the_twilight_camps_reach(horde):
    lua, ns = horde
    st = ns.settings.gps
    st.worldGrid, st.roadTolerance = True, 3
    lua.execute("AGPS_LEVEL = 41")
    camps = _shipped_camps(41, (-8000, -7000, -6200, -4700))
    assert camps
    saved = ns.MobsPacked  # (the shipped data, as loaded)
    ns.MobsPacked = ""
    plain = _route_ek(lua, ns, *RIVERGLADES)
    ns.MobsPacked = saved
    r = _route_ek(lua, ns, *RIVERGLADES)
    before, after = _aggro_yards(plain, camps, 41), _aggro_yards(r, camps, 41)
    assert before > 80, before  # (the way with no camps weighed goes through them)
    assert after < 40, (after, _pts(r))  # (1.4.15: 109 yd; the rest are the trip's own ends, LIGHT_END_YD)
    assert r.totalYards < plain.totalYards * 1.05, (r.totalYards, plain.totalYards)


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
