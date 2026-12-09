"""Item 237 (Kooki3z 2026-12-08): enemy ground learns from NPC finds. Talen (3846), an Alliance quest giver at the Zoram
Strand, stood 81 yd from the dump's spawn, so the only circle near him ("h", light, at 3470,847 r20) missed where he
really is. The data volunteers' finds of the regular game's NPCs hostile to their reporters now ship their spots
(volunteer_review -> volunteer_homes' "enemy_spots", under the ship rule), and hostile.py puts each one-side PvP NPC's
circle there: an NPC the dump has once, found 30 yd or more off it, moved."""

import math
import re
from pathlib import Path

import pytest

from azerothgps import hostile as H
from azerothgps import volunteer_homes as VH

ADDON = Path(__file__).resolve().parents[2] / "addon" / "AzerothGPS"
TALEN = (3511.5, 777.9)


def _spawn(e, x, y, guid, s="h", reach=20.0, mp=1):
    return (mp, s, x, y, reach, e, guid, False)


def test_a_find_far_off_an_npcs_only_spawn_moves_it():
    spawns = [_spawn("3846", 3470.0, 847.0, "g1"), _spawn("99", 0.0, 0.0, "g2")]
    out, n = H.apply_finds(spawns, {"3846": "h", "99": "h"}, {"3846": [(1, *TALEN)]})
    at = [(sp[2], sp[3]) for sp in out if sp[5] == "3846"]
    assert at == [TALEN] and n == {"added": 1, "moved": 1, "unknown": 0}
    assert [sp for sp in out if sp[5] == "3846"][0][4] == H.LIGHT_YD  # (not a guard: the light reach)
    assert any(sp[5] == "99" for sp in out)  # (the others as they were)


def test_a_find_at_the_dump_spot_adds_nothing():
    spawns = [_spawn("5", 100.0, 100.0, "g1")]
    out, n = H.apply_finds(spawns, {"5": "h"}, {"5": [(1, 110.0, 105.0)]})
    assert out == spawns and n["added"] == 0 and n["moved"] == 0


def test_an_npc_with_many_spawns_keeps_them_and_gets_the_find_too():
    spawns = [_spawn("7", 0.0, 0.0, "g1", "H", 35.0), _spawn("7", 500.0, 0.0, "g2", "H", 35.0)]
    out, n = H.apply_finds(spawns, {"7": "H"}, {"7": [(1, 1000.0, 0.0)]})
    assert len(out) == 3 and n == {"added": 1, "moved": 0, "unknown": 0}
    assert out[-1][4] == H.GUARD_YD  # (a guard: the guard's reach)


def test_an_npc_the_dump_doesnt_make_a_pvp_npc_adds_no_ground():
    out, n = H.apply_finds([], {}, {"1234": [(1, 0.0, 0.0)]})
    assert out == [] and n["unknown"] == 1


def test_the_homes_file_keeps_enemy_spots_sorted_and_once(tmp_path):
    p = tmp_path / "homes.json"
    doc = VH.load(p)
    d = {"cat": "ship_enemy_spot", "payload": {"id": 3846, "name": "Talen", "cont": 1, "x": 3511.5, "y": 777.9}}
    assert VH.add_to_doc(doc, d)
    assert not VH.add_to_doc(doc, dict(d, payload=dict(d["payload"], x=3520.0)))  # (within ENEMY_SAME_YD: that one)
    VH.save(doc, p)
    text = p.read_text(encoding="utf-8")
    VH.save(VH.load(p), p)
    assert p.read_text(encoding="utf-8") == text  # (the same finds, the same file)
    assert H.enemy_finds(p) == {"3846": [(1, 3511.5, 777.9)]}
    assert "Talen" in VH.describe(d)


def _decide(nid, cont=1, mapid=1440, trust=None, approved=False, fg="a"):
    row = {"id": nid, "name": "Talen", "x": 3511.5, "y": 777.9}
    return VH.decide_enemy_spot({}, row, trust, cont, mapid, 5, {}, None, approved, lambda *a: None, fg)


def test_the_review_ships_a_regular_enemys_spot_under_the_ship_rule():
    assert _decide(3846)["cat"] == "ship_enemy_spot"
    assert _decide(3846, trust="one outside reporter")["cat"] == "held"
    assert _decide(VH.CUSTOM_ID + 1) is None  # (WoW Forever's own: Data/Mobs.lua's, decide_mob)
    assert _decide(3846, fg="n") is None and _decide(3846, fg=None) is None  # (a mob, hostile to both: no side)
    assert "1 other-faction NPC where routes now keep off" in VH.bullet_text({"enemy_spots": 1})


def test_talens_spot_is_enemy_ground_for_horde_players():
    """(the shipped data: his find in overrides/volunteer_homes.json, Data/Hostile.lua regenerated)"""
    text = (ADDON / "Data" / "Hostile.lua").read_text(encoding="utf-8")
    kalimdor = text[text.index("[1] = {"):]
    m = re.search(r"\n    h = \{([^}]*)\}", kalimdor)
    nums = [float(v) for v in m.group(1).split(",") if v]
    circles = [nums[k:k + 3] for k in range(0, len(nums), 3)]
    assert any(math.dist((x, y), TALEN) <= r for x, y, r in circles)
    assert not any(math.dist((x, y), (3470.0, 847.0)) < 10 for x, y, _ in circles)  # (the dump's spot: moved)
    assert "3846" in H.enemy_finds()


if __name__ == "__main__":
    pytest.main([__file__, "-q"])
