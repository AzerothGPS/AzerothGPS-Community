"""The NPCs RestedXP's steps target that the search's data left out, backfilled from the world database (item 279,
1.4.11; Kooki3z 2026-12-10: "yes backfill them from the db").

A scan of the guides' `.target` names found 102 that neither Data/Npcs.lua nor Data/Mobs.lua had: npcs.py's rules
leave out NPCs with nothing to talk about (Narm Faulk, the Lazy Peons), guards and patrols, so a step's Target button
had no spot or id for them. npcs.py's GUIDE_FILE now has their spawns near the steps that target them (GUIDE_SQL,
pick_guide_rows), shipped as the server snapshot's."""

from collections import defaultdict

import pytest

from azerothgps import npcs as NP
from azerothgps.paths import ADDON_DIR

NPCS = ADDON_DIR / "Data" / "Npcs.lua"

# (name, the guide step's point (cont, x, y), the shipped spawn's id)
STEPS = (
    ("Narm Faulk", (0, -5784.3, -2055.2), 6177),          # Dun Morogh, "Talk to Narm Faulk" (a dwarf's corpse)
    ("Lazy Peon", (1, -628.5, -4340.8), 10556),           # Valley of Trials, one of the peons the quest wakes
    ("Deathguard Kel", (0, 2437.0, 359.1), 12428),        # Brill
    ("Grunt Kor'ja", (1, 170.6, -4770.2), 12430),         # Durotar
    ("Sentinel Shaya", (1, 9675.8, 900.0), 12429),        # Teldrassil
    ("Baeo Sharpstrike", (2991, 3712.1, 563.9), 258289),  # Zephras Isle
)


@pytest.fixture(scope="module")
def game():
    pytest.importorskip("lupa.lua51")
    from azerothgps.gameharness import start
    return start()


@pytest.mark.parametrize("name,point,nid", STEPS, ids=[s[0] for s in STEPS])
def test_a_backfilled_npc_is_its_guide_steps_npc(game, name, point, nid):
    lua, ns = game
    cont, x, y = point
    n = ns.Layers.GuideNpc(cont, x, y, f"Talk to {name}")
    assert n is not None, f"{name}: no NPC at its guide step"
    assert int(n.id) == nid and str(n.name) == name
    assert ((n.x - x) ** 2 + (n.y - y) ** 2) ** 0.5 <= ns.Layers.GUIDE_NPC_YD


def test_a_patrol_far_from_its_spawn_is_the_target_steps_npc(game):
    """Deathguard Terrence patrols Brill's road: his spawn is 128 yd from the step, his path 1 yd. The `.target` step
    (Layers.GuideTargetNpc, #1315's) attaches him and keeps its own point."""
    lua, ns = game
    if not ns.Layers.GuideTargetNpc:
        pytest.skip("Layers.GuideTargetNpc not in this build")
    t = ns.Layers.GuideTargetNpc(0, 2225.8, 254.6, lua.eval("{ 'Deathguard Terrence' }"))
    assert t is not None and int(t.id) == 1738 and 100 < t.d <= ns.Layers.GUIDE_TARGET_YD


def test_every_guide_file_npc_ships_as_the_snapshots():
    text = NPCS.read_text(encoding="utf-8")
    server = set(text.rstrip().splitlines()[-1].split(": ", 1)[1].split())
    ids = {int(ln.split("|", 1)[0]) for ln in text.splitlines() if ln[:1].isdigit()}
    rows = NP.server_rows(NP.GUIDE_FILE)
    assert 20 <= len({r["id"] for r in rows}) and len(rows) <= 60  # (small: only the spawns near the steps)
    for r in rows:
        assert int(r["id"]) in ids and r["id"] in server, r["name"]
    # (the generic many-spawn names: only the spawns by the steps, not their 50 or 23)
    assert sum(r["name"] == "Ironforge Mountaineer" for r in rows) == 2
    assert sum(r["name"] == "Dun Morogh Mountaineer" for r in rows) == 1


def _row(guid, nid, name, x, y, cont=0, movement=0, path="", faction=35, npcflag=0, extra=0):
    return {"guid": str(guid), "id": str(nid), "map": str(cont), "x": str(x), "y": str(y), "z": "10",
            "movement": str(movement), "name": name, "subname": "", "faction": str(faction), "npcflag": str(npcflag),
            "type": "7", "unit_flags": "0", "flags_extra": str(extra), "event": "0", "path": path}


def test_the_picker_keeps_the_spawns_near_the_steps_and_flags_the_rest():
    rows = [_row(1, 10, "Peon", 0, 0), _row(2, 10, "Peon", 500, 0), _row(3, 10, "Peon", 2000, 0),
            _row(4, 11, "Walker", 300, 0, movement=2, path="10,0;300,0"), _row(5, 12, "Far", 400, 0),
            _row(6, 13, "Inside", 0, 0, cont=369)]
    targets = {"Peon": [(0, 5, 0), (0, 495, 0)], "Walker": [(0, 12, 0)], "Far": [(0, 0, 0)], "Inside": [(0, 0, 0)]}
    kept, notes = NP.pick_guide_rows(rows, targets)
    assert sorted(r["guid"] for r in kept) == ["1", "2", "4"]  # (not the peon far from every step)
    kinds = {(n, k) for n, k, _ in notes}
    assert ("Walker", "patrol") in kinds and ("Far", "far") in kinds and ("Inside", "elsewhere") in kinds


def test_a_guide_npc_ships_with_nothing_to_talk_about_but_never_hostile():
    alliance = {"Faction": 1, "FactionGroup": 3, "FriendGroup": 2, "EnemyGroup": 12, "Enemies": [0], "Friend": [0]}
    horde = {"Faction": 2, "FactionGroup": 5, "FriendGroup": 4, "EnemyGroup": 10, "Enemies": [0], "Friend": [0]}
    ft = {35: {"Faction": 35, "FactionGroup": 0, "FriendGroup": 0, "EnemyGroup": 0, "Enemies": [0], "Friend": [1, 2]},
          14: {"Faction": 14, "FactionGroup": 8, "FriendGroup": 0, "EnemyGroup": 1, "Enemies": [0], "Friend": [0]}}
    rows = [_row(1, 20, "Lazy One", 0, 0), _row(2, 21, "Mean One", 50, 0, faction=14),
            _row(3, 22, "Gate Guard", 90, 0, extra=0x8000, npcflag=1)]
    npcs, report = {}, defaultdict(int)
    NP._add_guide(npcs, report, ft, alliance, horde, rows=rows)
    assert set(npcs) == {20, 22} and npcs[20]["from"] == "server" and npcs[20]["svc"] == ""
    assert report["guide: hostile"] == 1 and report["guide"] == 2
