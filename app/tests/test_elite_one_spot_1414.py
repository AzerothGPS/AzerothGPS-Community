"""One avoidance spot per gathered elite (1.4.14, Kooki3z 2026-12-16: "if sightings are the same elite name then just
pick 1 spot to avoid"). His world map south of Rog'mar past Terral's Watch showed about 13 gold circles strung along
the road and river: all Ghostmaw (the data volunteers' "Geisterrachen", one patrolling elite, 15 sightings), each
sighting its own area. mobs.py's gathered_elites now chains a gathered elite's sightings of one name on one level that
lie within GATHERED_ONE_YD of each other into one elite, and keeps one spot for it: the sighting nearest the group's
middle (a place it was really seen, not a point between two in a wall or the river). Same-named elites farther apart,
or on another continent, stay their own. Data/Elites.lua is the one source of the router's elite areas (Router's
InstallElites, EliteExit/EliteFree) and both maps' gold circles, so they all get the one spot."""

import math

from azerothgps import mobs as M
from azerothgps import volunteer_homes as VH
from test_elite_areas import _areas

# Ghostmaw's sightings as overrides/volunteer_homes.json has them (id 263380, the German client's name)
GHOSTMAW = [(0, -8724.8, -4503.5, 6.4), (0, -8672.0, -4177.8, 9.0), (0, -8524.0, -3975.5, 11.5),
            (0, -8347.0, -4128.4, 8.9), (0, -8264.5, -4217.3, 10.9), (0, -8153.5, -4506.0, 12.5),
            (0, -8126.2, -4409.4, 24.7), (0, -8079.0, -4580.4, 22.1), (0, -8017.0, -4595.9, 14.7),
            (0, -7966.9, -4553.9, 13.8), (0, -7931.5, -4597.5, 11.1), (0, -7865.3, -4749.5, 11.9),
            (0, -7860.8, -4694.9, 11.2), (0, -7841.0, -4651.0, 10.4), (0, -7808.3, -4713.4, 11.5)]


def _homes(*mobs):
    return {"mobs": {str(i): m for i, m in enumerate(mobs, start=300900)}}


def _mob(name, lo, hi, rank, spawns):
    return {"name": name, "lo": lo, "hi": hi, "rank": rank, "spawns": [list(s) for s in spawns]}


def _nearest_middle(pts):
    mx, my = sum(p[1] for p in pts) / len(pts), sum(p[2] for p in pts) / len(pts)
    return min(pts, key=lambda p: math.hypot(p[1] - mx, p[2] - my))


def test_ghostmaws_sightings_are_one_spot():
    extra, rep = M.gathered_elites(_homes(_mob("Geisterrachen", 42, 42, 1, GHOSTMAW)), [])
    spot = _nearest_middle(GHOSTMAW)
    assert extra == [(0, spot[1], spot[2], 42, 42, "B", 0.0, "Geisterrachen", M.ELITE_MIN)]
    assert rep == {"added": 1, "the same elite's other sightings": len(GHOSTMAW) - 1}
    areas = M.elite_areas(extra)
    assert [len(a["circles"]) for a in areas[0]] == [1]


def test_same_named_elites_far_apart_or_elsewhere_stay_their_own():
    far = (0, -8153.5 + 3 * M.GATHERED_ONE_YD, -4506.0, 10.0)   # (another of that name, far off: its own)
    kalimdor = (1, -8153.5, -4506.0, 10.0)                      # (the same spot on another continent: its own)
    extra, rep = M.gathered_elites(_homes(_mob("Geisterrachen", 42, 42, 1, GHOSTMAW + [far, kalimdor])), [])
    assert len(extra) == 3 and rep["added"] == 3
    assert sorted((e[0], e[1]) for e in extra) == sorted([(0, _nearest_middle(GHOSTMAW)[1]), (0, far[1]),
                                                          (1, kalimdor[1])])


def test_other_names_nearby_are_other_elites():
    # (Blademaster Kaijo by Ghostmaw's south end: another elite, its own spot)
    homes = _homes(_mob("Geisterrachen", 42, 42, 1, GHOSTMAW),
                   _mob("Blademaster Kaijo", 42, 42, 1, [(0, -7750.2, -4796.9, 18.8), (0, -7725.5, -4698.0, 13.4)]))
    extra, _ = M.gathered_elites(homes, [])
    assert sorted(e[7] for e in extra) == ["Blademaster Kaijo", "Geisterrachen"]


def test_a_chain_at_the_dumps_area_is_the_dumps():
    # (a patrolling elite the dump has in an area, seen along its path: that area is its one spot, nothing more)
    dump = [(0, -8724.8 + 10 + 15 * i, -4503.5, 42, 42, "B", 0.0, "Geisterrachen") for i in range(M.ELITE_MIN)]
    extra, rep = M.gathered_elites(_homes(_mob("Geisterrachen", 42, 42, 1, GHOSTMAW)), dump)
    assert extra == [] and rep == {"the dump's own": len(GHOSTMAW)}


def test_a_chain_at_a_lone_dump_spawn_is_one_spot_there():
    # (Silverpine's Son of Arugal: the dump's lone spawn, no area by itself; players' 14 sightings along its way chain
    # to it: its one spot is the dump's spawn, an area now, as before the sightings made one, but one circle)
    dump = [(0, -8724.8 + 10, -4503.5, 42, 42, "B", 0.0, "Geisterrachen")]
    extra, rep = M.gathered_elites(_homes(_mob("Geisterrachen", 42, 42, 1, GHOSTMAW)), dump)
    assert extra == [(0, -8714.8, -4503.5, 42, 42, "B", 0.0, "Geisterrachen", M.ELITE_MIN)]
    assert rep == {"at the dump's spawn": 1, "the same elite's other sightings": len(GHOSTMAW) - 1}
    areas = M.elite_areas(dump + extra)
    assert [a["circles"] for a in areas[0]] == [[(-8715, -4504, 30)]]


def test_the_shipped_file_has_one_circle_for_ghostmaw():
    homes = VH.load()
    (m,) = [m for m in homes["mobs"].values() if m["name"] == "Geisterrachen"]
    seen = {(round(x), round(y)) for lv, x, y, *_ in m["spawns"] if lv == 0}
    assert len(seen) > 10
    circles = [(cx, cy) for a in _areas()[0] for cx, cy, _ in a[3]
               if any(abs(cx - sx) <= 1 and abs(cy - sy) <= 1 for sx, sy in seen)]
    assert len(circles) == 1, circles
