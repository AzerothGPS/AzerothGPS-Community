"""Elite areas and mob camps from the NPCs players gather (1.4.13, Kooki3z 2026-12-14: "elite enemy areas must also
come from the NPCs players gather, not only from the shipped creature database"). mobs.py's gathered_elites: the data
volunteers' shipped enemies (overrides/volunteer_homes.json, which only finds that passed the ship rule reach: Kooki3z's
own, or 2+ outside reporters') classified elite, rare elite or world boss, with a level, join the dump's elites in
Data/Elites.lua: a new area where the dump has none, a wider area where they join one, nothing for one the dump has
(the same mob counted once). Their plain enemies are camps in Data/Mobs.lua (volunteer_homes.write_mobs; R.CampExtra
reads them), counted by gathered_camps."""

import json

from azerothgps import mobs as M
from azerothgps import volunteer_homes as VH
from azerothgps import volunteer_review as VR
from test_volunteer_homes_148 import ELWYNN, _one, npc, world  # noqa: F401 (fixture)
from test_volunteers_review_daily import ME, OTHER1, OTHER2, T0, b36, c, rec

# the dump's elites: a camp of three (30-32) on Kalimdor, as build() gives them (with their names)
DUMP = [(1, 100.0 + 15 * i, 200.0, 30, 32, "B", 0.0, "Razorfen Battleguard") for i in range(3)]


def _homes(*mobs):
    return {"mobs": {str(i): m for i, m in enumerate(mobs, start=300900)}}


def _mob(name, lo, hi, rank, *spawns):
    return {"name": name, "lo": lo, "hi": hi, "rank": rank, "spawns": [list(s) for s in spawns]}


def test_a_gathered_elite_camp_makes_an_area_where_the_dump_has_none():
    homes = _homes(_mob("Blackmaw Champion", 55, 57, 1, (1, 4000.0, -5000.0, 100.0)))
    extra, rep = M.gathered_elites(homes, DUMP)
    assert rep == {"added": 1}
    assert extra == [(1, 4000.0, -5000.0, 55, 57, "B", 0.0, "Blackmaw Champion", M.ELITE_MIN)]
    areas = M.elite_areas(DUMP + extra)
    assert len(areas[1]) == 2
    (new,) = [a for a in areas[1] if a["lo"] == 55]
    assert (new["hi"], new["side"], new["gathered"], new["n"]) == (57, "B", M.ELITE_MIN, M.ELITE_MIN)
    assert new["circles"] == [(4000, -5000, round(M.ELITE_YD + M.ELITE_CELL_YD / 2))]
    assert M.gathered_counts(areas) == (1, 0)
    assert "{ 55, 57, \"B\", { 4000,-5000,30 } }" in M.elites_lua(areas)


def test_a_gathered_elite_near_an_area_widens_its_levels_and_circles():
    # (another elite of WoW Forever's 60 yd east of the dump's camp, higher: the same area, to 35, one circle more)
    homes = _homes(_mob("Razorfen Warden", 35, 35, 1, (1, 190.0, 200.0, 50.0)))
    extra, _ = M.gathered_elites(homes, DUMP)
    before = M.elite_areas(DUMP)[1][0]
    areas = M.elite_areas(DUMP + extra)
    (a, more) = areas[1]
    assert (before["lo"], before["hi"]) == (30, 32) and (a["lo"], a["hi"]) == (30, 35)
    # (the dump's circles as they were, first; the gathered one after every dump area, an area of its own with the
    # widened levels: the Router numbers a town by its first circle's place, test_regress_142's Stromgarde)
    assert a["circles"] == before["circles"] and more["extends"]
    assert more["circles"] == [(190, 200, 30)] and (more["lo"], more["hi"], more["side"]) == (30, 35, "B")
    assert M.gathered_counts(areas) == (0, 1)


def test_gathered_areas_never_renumber_the_dumps():
    # (Router.HostileTowns: an area's town is its first circle's place in the list; a gathered area or circle before a
    # dump area's moved Stromgarde's keep off its number, test_regress_142)
    west = [(1, -5000.0, 200.0, 40, 40, "B", 0.0, "Far West Elite", M.ELITE_MIN)]  # (sorts first by x)
    near = [(1, 190.0, 200.0, 35, 35, "B", 0.0, "Razorfen Warden", M.ELITE_MIN)]
    dump2 = DUMP + [(1, 5000.0 + 15 * i, 0.0, 50, 50, "B", 0.0, "Far East Elite") for i in range(3)]
    base = M.elite_areas(dump2)[1]
    got = M.elite_areas(dump2 + west + near)[1]
    assert [a["circles"] for a in got[:len(base)]] == [a["circles"] for a in base]
    assert [a.get("extends", False) for a in got[len(base):]] in ([False, True], [True, False])


def test_a_duplicate_of_a_dump_spawn_changes_nothing():
    # (the dump's own Razorfen Battleguard, seen by players 12 yd off its spawn, as WoW Forever's id: counted once)
    homes = _homes(_mob("Razorfen Battleguard", 30, 33, 1, (1, 112.0, 200.0, 50.0)))
    extra, rep = M.gathered_elites(homes, DUMP)
    assert extra == [] and rep == {"the dump's own": 1}
    assert M.elite_areas(DUMP + extra) == M.elite_areas(DUMP)
    assert M.elites_lua(M.elite_areas(DUMP + extra)) == M.elites_lua(M.elite_areas(DUMP))


def test_what_never_makes_an_area():
    homes = _homes(
        _mob("Kobold Vermin", 1, 2, 0, (0, -9000.0, -100.0, 50.0)),                  # (a plain enemy: a camp)
        _mob("Lone Rare", 40, 40, 2, (0, 2000.0, 2000.0, 50.0)),                     # (one rare elite: no area)
        _mob("Unseen Brute", 0, 0, 1, (0, 3000.0, 3000.0, 50.0)),                    # (no level seen)
        _mob("Apothecary Elite", 45, 45, 1, (10001, 1600.0, 240.0, -60.0)))          # (in Undercity)
    extra, rep = M.gathered_elites(homes, [])
    assert rep == {"added": 1, "no level seen": 1, "not outdoors on the continents or Zephras Isle": 1}
    assert [e[7] for e in extra] == ["Lone Rare"] and extra[0][8] == 1
    assert M.elite_areas(extra) == {}


def test_the_side_is_the_dumps_mob_of_that_name_else_both():
    homes = _homes(_mob("Crossroads Elite", 50, 50, 1, (1, 5000.0, 5000.0, 0.0)),
                   _mob("Theramore Sentry", 55, 55, 1, (1, 6000.0, 6000.0, 0.0)),
                   dict(_mob("Unknown Elite", 40, 40, 1, (1, 7000.0, 7000.0, 0.0)), side="A"))
    extra, _ = M.gathered_elites(homes, [], {"Crossroads Elite": {"side": "A"}})
    assert {e[7]: e[5] for e in extra} == {"Crossroads Elite": "A", "Theramore Sentry": "B", "Unknown Elite": "A"}


def test_gathered_plain_enemies_count_the_camps_the_dump_lacks():
    mobs = {"Murloc Warrior": {"spawns": [(0, -10562.0, 2133.0, -6.0, 15, 16)]}}
    homes = _homes(_mob("Murloc Warrior", 40, 41, 0, (0, -8974.2, -5174.0, 0.8), (0, -10560.0, 2130.0, -6.0)),
                   _mob("Forever Ravager", 20, 20, 0, (0, -8000.0, 300.0, 60.0), (0, -8010.0, 300.0, 60.0)),
                   _mob("Blackmaw Champion", 57, 57, 1, (1, 4000.0, -5000.0, 100.0)))
    # (Riverglades' camp: new; the one at the dump's camp: not; the Ravager's two 10 yd apart: one; the elite: an area)
    assert M.gathered_camps(homes, mobs) == 2


def test_the_shipped_elites_have_the_gathered_ones():
    # (overrides/volunteer_homes.json's elites in Data/Elites.lua: `agps mobs --write` was run with them)
    from test_elite_areas import _areas

    homes = VH.load()
    elites = [m for k, m in homes["mobs"].items()
              if M.GATHERED_WEIGHT.get(m["rank"]) == M.ELITE_MIN and m["lo"] and k not in M.GATHERED_HELD]
    assert elites, "no gathered elites to check"
    areas = _areas()
    reach = M.GATHERED_SAME_YD + 1
    for m in elites:
        seen = [(lv, x, y) for lv, x, y, _ in m["spawns"] if lv in M.GATHERED_LEVELS]
        # (each elite, its sightings chained (1.4.14: one spot each, test_elite_one_spot_1414), in an area: its own
        # spot's, or the dump's of its name within GATHERED_SAME_YD of one of them)
        for g in M.same_elite(seen):
            assert any((cx - x) ** 2 + (cy - y) ** 2 <= (r + reach) ** 2 for lv, x, y in g
                       for a in areas.get(g[0][0], ()) for cx, cy, r in a[3]), (m["name"], g[0])


# ---- the ship rule: only what the review ships becomes an area ------------------------------------------------------

def elite_line(nid, x, y, name, level=40, cls="elite", mapid=ELWYNN):
    return rec("u", "elite", b36(nid), "0", c(x), c(y), c(50.0), b36(10), b36(mapid), b36(level), cls, "", b36(T0),
               b36(T0), "1", name, "")


def test_the_ship_rule_decides_which_gathered_elites_become_areas(world, monkeypatch):  # noqa: F811
    built = []
    monkeypatch.setattr(VR, "refresh_elites", lambda addon, homes: built.append(json.dumps(homes)) or True)
    world["submit"]("e1", ME, [npc(300801, -9300.0, 600.0, name="Defias Enforcer", react=2),
                               elite_line(300801, -9300.0, 600.0, "Defias Enforcer")])  # (Kooki3z's own: ships)
    world["submit"]("e2", OTHER1, [npc(300802, -9500.0, 900.0, name="Lone Brute", react=2),
                                   elite_line(300802, -9500.0, 900.0, "Lone Brute")])  # (one outside reporter: waits)
    for sid, who in (("e3", OTHER1), ("e4", OTHER2)):  # (two outside reporters: ships)
        world["submit"](sid, who, [npc(300803, -9700.0, 1200.0, name="Twin Seen Ogre", react=2),
                                   elite_line(300803, -9700.0, 1200.0, "Twin Seen Ogre", level=44)])
    res = world["go"]()
    assert _one(res, id=300801)["cat"] == "ship_mob" and _one(res, id=300801)["payload"]["rank"] == 1
    lone = _one(res, id=300802)
    assert lone["cat"] == "held" and "only one outside reporter" in lone["why"]
    assert _one(res, id=300803)["cat"] == "ship_mob"
    homes = json.loads(world["hfile"].read_text(encoding="utf-8"))
    extra, _ = M.gathered_elites(homes, [])
    assert sorted(e[7] for e in extra) == ["Defias Enforcer", "Twin Seen Ogre"]
    assert {e[7]: e[4] for e in extra}["Twin Seen Ogre"] == 44  # (the levels its sightings saw)
    # (the review rebuilds Data/Elites.lua when an elite ships, with what shipped)
    assert len(built) == 1 and "Lone Brute" not in built[0] and "Defias Enforcer" in built[0]
    assert "addon/AzerothGPS/Data/Elites.lua" in res["changed"]
    # (a second run ships nothing new: no rebuild)
    world["go"]()
    assert len(built) == 1
    # (Kooki3z approves the held one: it ships, and is an area next time)
    world["go"](approve=[lone["key"]])
    homes = json.loads(world["hfile"].read_text(encoding="utf-8"))
    assert "Lone Brute" in [e[7] for e in M.gathered_elites(homes, [])[0]] and len(built) == 2


def test_no_dump_here_leaves_the_elites_file_alone(tmp_path):
    assert M.refresh_elites(tmp_path / "addon", {"mobs": {}}, data=tmp_path / "nodata") is None
    assert not (tmp_path / "addon").exists()


def test_theramore_elites_are_the_hordes_enemies_only_and_held_out_of_the_areas():
    # (Kooki3z's coordinator 2026-12-14: the Theramore Elites are Alliance guards; the Arcane Sentry stays both's.
    # 2026-12-15: their two road camps, 1,500 yd from Theramore, held out of 1.4.13's areas, GATHERED_HELD: their area
    # made Orgrimmar's walk to Thousand Needles load four Eastern Kingdoms map regions, test_memory_session)
    from test_elite_areas import _areas

    homes = VH.load()
    assert homes["mobs"]["269453"]["name"] == "Theramore Elite" and homes["mobs"]["269453"]["side"] == "H"
    assert "269453" in M.GATHERED_HELD
    extra, rep = M.gathered_elites(homes, [])
    assert "Theramore Elite" not in [e[7] for e in extra] and rep["held out (GATHERED_HELD)"] == 2
    by_spot = {(cx, cy): a[2] for list_ in _areas().values() for a in list_ for cx, cy, _ in a[3]}
    assert (-2411, -3781) not in by_spot and (-2354, -3746) not in by_spot
    assert by_spot[(-56, 33)] == "B"  # (the Arcane Sentry near Dalaran)
    mobs = (M.ELITES_FILE.parent / "Mobs.lua").read_text(encoding="utf-8")
    assert "\n269453|Theramore Elite|55|55|H|1|" in mobs  # (still in the search, the Horde's enemy)
