"""A new NPC's side from its reporters (2026-12-05 audit): uploads carry no faction, and a sighting's reaction is the
reporter's, so an NPC friendly to Horde players only had shipped as side "B" and Alliance players were sent to it.
A reporter's faction is read from how they saw the shipped one-faction NPCs (volunteer_review.reporter_factions); a
new NPC ships "B" only when both factions' reporters saw it friendly, "A" or "H" when one's did, else it's held
(proven_side). Camp NPCs players put down never ship (npcs.camp_npc, as `agps npcs`). The review also bakes
Data/NpcRoam.lua for the NPCs it ships (write_roam)."""

from azerothgps import npc_roam as NR
from azerothgps import volunteer_review as VR

SIDES = {1: "A", 2: "A", 3: "A", 11: "H", 12: "H", 13: "H", 20: "B"}


def it(nid, react, *reps, t="n"):
    return {"t": t, "r": {"id": nid, "react": react}, "reporters": set(reps)}


def seen(rep, side_ids, react):
    return [it(i, react, rep) for i in side_ids]


def test_a_reporters_faction_from_the_one_faction_npcs():
    items = (seen("ally", (1, 2, 3), 5) + seen("horde", (11, 12, 13), 6)
             + seen("horde2", (1, 2, 3), 1)  # (hostile to the Alliance's: Horde)
             + seen("few", (1, 2), 5)  # (two sightings: not enough)
             + seen("mixed", (1, 2), 5) + seen("mixed", (11, 12), 5)  # (both: unknown)
             + [it(20, 5, "both")] * 5)  # (a "B" NPC tells nothing)
    got = VR.reporter_factions(items, SIDES)
    assert got == {"ally": "A", "horde": "H", "horde2": "H"}


def test_the_side_a_new_npc_ships_with():
    fac = {"ally": "A", "horde": "H", "horde2": "H"}
    assert VR.proven_side([it(300, 5, "horde"), it(300, 5, "horde2")], fac) == "H"
    assert VR.proven_side([it(300, 5, "horde"), it(300, 2, "ally")], fac) == "H"
    assert VR.proven_side([it(300, 5, "horde"), it(300, 5, "ally")], fac) == "B"
    assert VR.proven_side([it(300, 5, "stranger")], fac) is None  # (no reporter of a known faction)
    assert VR.proven_side([it(300, 5, "horde"), it(300, 2, "horde2")], fac) is None  # (Horde's own disagree)
    assert VR.proven_side([it(300, None, "horde")], fac) is None


def test_a_volunteers_npc_keeps_its_side_in_the_data():
    from azerothgps import npcspots
    doc = {"npcs": {"300700": {"name": "Horde Only", "side": "H", "spawns": [[1, 10.0, 20.0, 30.0]]},
                    "300701": {"name": "Older Entry", "spawns": [[1, 40.0, 20.0, 30.0]]}}}
    npcs = {}
    npcspots.add_volunteer_npcs(npcs, doc)
    assert npcs[300700]["side"] == "H" and npcs[300701]["side"] == "B"


def test_the_review_bakes_the_roam_of_what_it_ships(tmp_path):
    data = tmp_path / "Data"
    data.mkdir()
    (data / "Npcs.lua").write_text("ns.NpcsPacked = [==[\n300800|Someone||||H|1 1.0 2.0 3.0\n]==]\n", encoding="utf-8")
    assert VR.write_roam(tmp_path)
    assert (data / "NpcRoam.lua").read_text(encoding="utf-8") == NR.lua_text(NR.read_snapshot(), {300800})
    assert not VR.write_roam(tmp_path)  # (a second run changes nothing)


def test_a_find_failing_the_route_tests_is_marked_and_listed(tmp_path):
    import json
    (tmp_path / VR.STATE_FILE).write_text(json.dumps({"finds": {"npc:1:0:5:5": {"status": "ship_npc"}}, "flips": {}}),
                                          encoding="utf-8")
    assert VR.mark_failed_checks(tmp_path, {"npc:1:0:5:5": "the walk grids don't reach it", "npc:2:0:0:0": "x"}) == [
        "npc:2:0:0:0"]
    st = json.loads((tmp_path / VR.STATE_FILE).read_text(encoding="utf-8"))
    assert st["finds"]["npc:1:0:5:5"]["failed_check"] == "the walk grids don't reach it"
