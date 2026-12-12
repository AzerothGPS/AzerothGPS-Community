"""The player's floor from their trail (1.4.11, TrailFloor.lua; Kooki3z 2026-12-11, "will fix a lot of the route
flipping"). The game gives no height, so where floors stack the floor is a guess: the height band, the floor followed
along the grids. The last spots the player walked are kept, and where floors stack the walk is played back on each
floor's grid by its links: the floor the walk stays on is the one walked on. A tie-breaker (after a login, a /reload,
a teleport with no NPC near) and a stabilizer (a floor change with no evidence waits for the trail to agree for a few
yards, never one look).

Maraudon's outer cave (the world grid): a lower passage (78) runs west under the upper one (87-88) from (-1180, 2918);
walked 30 yd west on the lower one, the upper one's cells have no links along that line 10 yd back (a wall), so the
trail stays on the lower one only."""

import pytest

from test_frame_budget import _VM_CLOCK, VM_HOOK, VM_PER_MS
from test_map_redraw import game  # noqa: F401

START, END, STEPS = (-1180.0, 2918.0), (-1210.0, 2918.0), 12  # (2.5 yd a step)


@pytest.fixture
def cave(game):  # noqa: F811
    lua, ns = game
    N, WG, TF, HB = ns.Nav, ns.WorldGrid, ns.TrailFloor, ns.HeightBand
    st = ns.settings.gps
    was, here, on = st.worldGrid, HB.Here, TF.ON
    st.worldGrid = True
    WG.Set(True)
    lua.execute("IsIndoors = function() return true end")
    try:
        yield lua, ns
    finally:
        lua.execute("IsIndoors = function() return false end")
        HB.Here, TF.ON = here, on
        st.worldGrid = was
        WG.Set(bool(was))
        N.ResetGridTrack()


def _walk(lua, ns, every, band=None):
    """The floor followed at each step of the walk west on the lower passage, a look `every` seconds; `band(k)`: the
    height band at step k ((lo, hi) or None)."""
    N, TF, HB = ns.Nav, ns.TrailFloor, ns.HeightBand
    own = HB.Here
    setband = lua.eval("function(HB, own, lo, hi) if lo then HB.Here = function() return { { lo, hi } } end "
                       "else HB.Here = own end end")
    N.ResetGridTrack()
    lua.execute("AGPS_T = 5000")
    zs = []
    try:
        for k in range(STEPS + 1):
            x = START[0] + (END[0] - START[0]) * k / STEPS
            y = START[1] + (END[1] - START[1]) * k / STEPS
            lua.execute(f"AGPS_T = AGPS_T + {every}")
            b = band(k) if band else None
            setband(HB, own, *(b or (None, None)))
            TF.Note(1, x, y)
            zs.append(N.TrackGridZ(1, x, y))
    finally:
        setband(HB, own, None, None)
    return zs


def _flips(zs):
    """Times the floor followed went to another floor (4 yd or more) and back."""
    known = [z for z in zs if z is not None]
    return sum(1 for a, b in zip(known, known[1:]) if abs(a - b) >= 4)


def test_a_band_flickering_at_its_edge_flips_the_floor_and_the_trail_holds_it(cave):
    """The band from range checks at its edge: one look the lower passage, the next the upper one (an NPC at the edge
    of an item's range), each look a while after the last (a route's job: the tracker starts again each time). The
    band alone flips the floor followed back and forth; with the trail, once it's TrailFloor's AGREE_YD long (a few
    steps: before that it doesn't tell, as before), the floor stays the lower passage's."""
    lua, ns = cave
    TF = ns.TrailFloor

    def band(k):
        return (70.0, 83.0) if k % 2 == 0 else (84.0, 95.0)

    told = int(TF.AGREE_YD // 2.5) + 1  # (the step from which the trail is long enough to tell)
    TF.ON = False
    off = _walk(lua, ns, 6, band)
    assert _flips(off[told:]) >= 2, off
    TF.ON = True
    on = _walk(lua, ns, 6, band)
    assert _flips(on[told:]) == 0, on
    assert all(z is not None and abs(z - 78) <= 3 for z in on[told:]), on


def test_after_a_teleport_with_no_npc_near_the_trail_picks_the_floor_walked_on_within_a_few_steps(cave):
    """Put on the lower passage at a stroke (a teleport, a /reload: nothing followed before) with no NPC near for the
    band, the tracker starts on the upper passage's floor and follows it (its heights within a step all the way); the
    trail, 10 yd walked, is off the upper one's links and on the lower one's all the way: the lower one, once that has
    held TrailFloor's SWITCH_YD."""
    lua, ns = cave
    TF = ns.TrailFloor
    TF.ON = False
    off = _walk(lua, ns, 0.4)
    assert off[-1] is not None and abs(off[-1] - 88) <= 2, off  # (without the trail: on the floor over the player)
    TF.ON = True
    on = _walk(lua, ns, 0.4)
    first = next((k for k, z in enumerate(on) if z is not None and abs(z - 78) <= 3), None)
    assert first is not None and first <= STEPS, on
    assert all(z is not None and abs(z - 78) <= 3 for z in on[first:]), on


def test_the_city_grid_is_left_to_its_own_following(game):  # noqa: F811
    """Not the city grid: on Orgrimmar's bank ledge the ledge top's floor has no link back 3 yd on (a 3 yd cell) while
    the Cleft of Shadow under it runs on unbroken, and a trail played back there took the Cleft (CI, test_navfeatures'
    ledge and test_wind_rider_ramp). Walked to the ledge's top and the city grid's floor followed started again: as
    without the trail (none picked, not the Cleft's -1)."""
    lua, ns = game
    CG, TF = ns.CityGrid, ns.TrailFloor
    st = ns.settings.gps
    was, on = st.cityGrid, TF.ON
    st.cityGrid = True
    try:
        out = {}
        for flag in (False, True):
            TF.ON = flag
            TF.Reset()
            for k in range(5):
                TF.Note(1, 1643.0 - 2.375 * k, -4295.0 - 1.375 * k)
            CG.track = None
            lua.execute("AGPS_T = (AGPS_T or 0) + 0.4")
            out[flag] = CG.TrackFloor(1, 1633.5, -4300.5, None)
        assert out[True] == out[False], out
        assert out[True] is None or out[True] > 20, out
    finally:
        TF.ON = on
        TF.Reset()
        CG.track = None
        st.cityGrid = was


def test_the_trail_is_capped_spaced_and_started_again_on_a_teleport_or_another_level(game):  # noqa: F811
    lua, ns = game
    TF = ns.TrailFloor
    TF.Reset()
    for k in range(200):
        TF.Note(1, 100.0 + k * 1.0, 50.0)
    t = TF.trail
    assert t.n == TF.N
    assert all(abs(t[k + 1][1] - t[k][1]) >= TF.STEP_YD - 1e-6 for k in range(1, t.n))
    gen = TF.gen
    TF.Note(1, 100.0 + 199 + TF.JUMP_YD + 5, 50.0)  # (a teleport)
    assert TF.trail.n == 1 and TF.gen > gen
    TF.Note(0, 0.0, 0.0)  # (another continent)
    assert TF.trail.n == 1 and TF.trail.level == 0
    TF.Reset()


def test_the_winner_needs_the_agreed_yards_and_a_margin(game):  # noqa: F811
    lua, ns = game
    TF = ns.TrailFloor
    W = lambda xs: TF.Winner(lua.eval("{" + ",".join(str(x) for x in xs) + "}"))  # noqa: E731
    assert W([30, 10]) == 1
    assert W([10, 30, 5]) == 2
    assert W([30, 28]) is None  # (both walked on: no telling)
    assert W([TF.AGREE_YD - 1, 0]) is None  # (too short a trail yet)


def test_the_trail_costs_little_in_a_frame(cave):
    """On the slow client's instruction clock (test_frame_budget's): a look with the trail (32 spots, every stacked
    floor played back) costs at most a couple of ms more than without, and none is over the step budget."""
    lua, ns = cave
    N, TF = ns.Nav, ns.TrailFloor
    clock = lua.eval(_VM_CLOCK)

    def worst(flag):
        TF.ON = flag
        N.ResetGridTrack()
        TF.Reset()
        lua.execute("AGPS_T = 9000")
        # (a full trail first: walked in from the east on the lower passage)
        for k in range(TF.N):
            TF.Note(1, START[0] + 2.5 * (TF.N - k), START[1])
        top = 0.0
        for k in range(STEPS + 1):
            x = START[0] + (END[0] - START[0]) * k / STEPS
            lua.execute("AGPS_T = AGPS_T + 0.25")
            TF.Note(1, x, START[1])
            undo = clock(VM_PER_MS, VM_HOOK)
            try:
                a = lua.eval("AGPS_VM")
                N.TrackGridZ(1, x, START[1])
                top = max(top, (lua.eval("AGPS_VM") - a) / VM_PER_MS)
            finally:
                undo()
        return top

    without, with_ = worst(False), worst(True)
    assert with_ <= without + 2.0, (without, with_)
    assert with_ <= 6.0, with_
