"""Enemy areas, shipped (1.4.17, Kooki3z 2026-12-18: "should calculate aggro range and proximity of areas and ship those
for routing. Maybe a concentration of enemies have a higher weight?" and "a single enemy spot probably shouldn't have any
weight at all"). mobareas.py works out, when the data is built, each spawn's aggro circle (mobareas.AREA_REACH_YD), the
areas (circles overlapping or within NEAR_GAP_YD, chained) and each spot's density (the spawns whose circles overlap its
own; 0 for a lone enemy), per side, into Data/MobAreas.lua; Router.CampIndex only reads it (test_mob_camps.py)."""
from pathlib import Path

from azerothgps import mobareas as MA
from azerothgps.mobs import CAMP_YD

ADDON = Path(__file__).resolve().parents[2] / "addon" / "AzerothGPS"


def _dens(spawns):
    """{(x, y, side): density} of mobareas' packed string for `spawns` (level, x, y, lo, hi, side)."""
    return {(x, y, sd): d for _, x, y, lo, hi, sd, d in MA.read_packed(MA.packed(spawns))}


def test_lone_near_and_overlapping():
    # (one alone: 0; two whose circles overlap, 50 yd apart at most: 2 each; 55 or 70 apart, near, not overlapping: 1
    # each; 75 apart: each alone)
    assert _dens([(1, 0, 0, 10, 11, "B")]) == {(0, 0, 3): 0}
    assert _dens([(1, 0, 0, 10, 11, "B"), (1, 40, 0, 10, 11, "B")]) == {(0, 0, 3): 2, (40, 0, 3): 2}
    assert _dens([(1, 0, 0, 10, 11, "B"), (1, 55, 0, 10, 11, "B")]) == {(0, 0, 3): 1, (55, 0, 3): 1}
    assert _dens([(1, 0, 0, 10, 11, "B"), (1, 70, 0, 10, 11, "B")]) == {(0, 0, 3): 1, (70, 0, 3): 1}
    assert _dens([(1, 0, 0, 10, 11, "B"), (1, 75, 0, 10, 11, "B")]) == {(0, 0, 3): 0, (75, 0, 3): 0}
    # (a chain: the middle one's circle overlaps both, the ends' only it)
    assert _dens([(1, 0, 0, 10, 11, "B"), (1, 45, 0, 10, 11, "B"), (1, 90, 0, 10, 11, "B")]) == \
        {(0, 0, 3): 2, (45, 0, 3): 3, (90, 0, 3): 2}
    # (another level, another continent: not near)
    assert _dens([(1, 0, 0, 10, 11, "B"), (0, 20, 0, 10, 11, "B")]) == {(0, 0, 3): 0, (20, 0, 3): 0}


def test_a_mob_by_a_pair_is_not_alone():
    """route-quality's A10 Wildbend River -> The Cleft (#1575's first CI run): Auberdine's dock, a Darkshore Thresher 63 and
    72 yd from a pair of them (12-14, a level 10's "about their level": 29 yd reach each, a few yards between). Alone, it
    was free, and the walk went 111 yd round to pass it instead of the pair; the gate called it worse."""
    d = _dens([(1, 6519, 742, 12, 14, "B"), (1, 6580, 766, 12, 14, "B"), (1, 6588, 721, 12, 14, "B")])
    assert d == {(6519, 742, 3): 1, (6580, 766, 3): 2, (6588, 721, 3): 2}


def test_spawns_this_near_are_one_spot_counting_both():
    got = MA.read_packed(MA.packed([(1, 0, 0, 10, 11, "B"), (1, 6, 0, 10, 11, "B")]))
    assert got == [(1, 3, 0, 10, 11, 3, 2)]  # (one spot at their middle, two spawns: never lone)


def test_each_side_counts_its_own_enemies():
    # (the Alliance's enemy and the Horde's side by side: each alone for the side it is an enemy of)
    assert _dens([(1, 0, 0, 10, 11, "A"), (1, 30, 0, 10, 11, "H")]) == {(0, 0, 1): 0, (30, 0, 2): 0}
    # (both's next to the Alliance's: a pair for the Alliance, alone for the Horde; written once with both densities)
    text = MA.packed([(1, 0, 0, 10, 11, "B"), (1, 30, 0, 10, 11, "A")])
    assert ",4:" in text
    assert _dens([(1, 0, 0, 10, 11, "B"), (1, 30, 0, 10, 11, "A")]) == {(0, 0, 1): 2, (0, 0, 2): 0, (30, 0, 1): 2}


def test_the_densest_is_written_as_nine():
    pack = [(1, dx, dy, 10, 11, "B") for dx in range(0, 40, 9) for dy in range(0, 40, 9)]
    assert max(_dens(pack).values()) == MA.DENSITY_MAX


def test_spawns_take_their_camps_levels_and_the_volunteers_camps_count():
    mobs = ("1|Boar|5|9|B|0|1 0 0 0;8,9:1 1000 0 0\n2|Ogre|30|31|B|1|1 500 0 0\n"
            "3|Murloc|15|41|B|0|15,16:1 2000 0 0;40,41:1 3000 0 0")
    raw = {"Boar": {"spawns": [(1, 0.0, 0.0, 0.0, 5, 6), (1, 10.0, 0.0, 0.0, 5, 6), (1, 1010.0, 0.0, 0.0, 8, 9)]},
           "Ogre": {"spawns": [(1, 500.0, 0.0, 0.0, 30, 31)]},
           "Murloc": {"spawns": [(1, 2000.0, 0.0, 0.0, 15, 16), (1, 3000.0, 5.0, 0.0, 15, 16)]}}
    got = sorted(MA.spawns_of(mobs, raw))
    # (the elite left to the elite areas; each dump spawn with its camp's levels, WoW Forever's 40-41 where a volunteer saw
    # them; the camp of 8-9 the dump spawn by it)
    assert got == [(1, 0.0, 0.0, 5, 9, "B"), (1, 10.0, 0.0, 5, 9, "B"), (1, 1010.0, 0.0, 8, 9, "B"),
                   (1, 2000.0, 0.0, 15, 16, "B"), (1, 3000.0, 5.0, 40, 41, "B")]
    # (a camp with no dump spawn within CAMP_YD, a volunteer's: one spawn of its own)
    more = mobs.replace("1 3000 0 0", f"1 3000 0 0 {int(CAMP_YD) + 400} 0 0")
    assert (1, 3000.0 + int(CAMP_YD) + 400, 0.0, 40, 41, "B") in MA.spawns_of(more, raw)
    # (no dump: each camp one spawn)
    assert len(MA.spawns_of(mobs)) == 4


def test_refresh_needs_the_dump(tmp_path):
    (tmp_path / "Data").mkdir()
    assert MA.refresh(tmp_path, data=tmp_path / "no-data") is None


def test_the_shipped_areas():
    """Data/MobAreas.lua: generated, in the toc right after Data/Mobs.lua (read at the first search, Router.CampIndex),
    compact, and most spots in a group."""
    p = ADDON / "Data" / MA.FILE_NAME
    text = p.read_text(encoding="utf-8")
    assert text.startswith("-- GENERATED by `agps mobs --write` (mobareas.py)")
    assert p.stat().st_size < 450_000
    toc = [ln.strip() for ln in (ADDON / "AzerothGPS.toc").read_text(encoding="utf-8").splitlines()]
    assert toc.index("Data\\MobAreas.lua") == toc.index("Data\\Mobs.lua") + 1
    spots = MA.read_packed(text)
    assert len(spots) > 30000
    lone = sum(1 for s in spots if s[6] == 0)
    assert 0 < lone < len(spots) * 0.1
    assert {s[0] for s in spots} >= {0, 1}
