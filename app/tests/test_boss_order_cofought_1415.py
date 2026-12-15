"""A boss fought with another (the order step's npcs, or the encounter's own name for the fight) takes that step's place
in the usual order and isn't a stop of its own. Before, it had no order, so the dungeon map's usual way went back to it
after the last boss (Uldaman's "The Lost Dwarves" after Archaedas, Scholomance's Vectus after Gandling)."""

from azerothgps import instances as INS


def _boss(name, npc, index):
    return {"name": name, "npc": npc, "x": 0.0, "y": 0.0, "z": 0.0, "enc": [index + 500], "index": index, "spawns": 1}


def _order(inst_name, bosses):
    inst = INS.Instance(1, inst_name, False, None)
    inst.bosses = bosses
    orders = [o for o in INS.boss_order() if inst_name in o[0]]
    assert orders, inst_name
    missing = INS.order_bosses(inst, orders)
    return inst, missing


def test_the_lost_dwarves_take_baelogs_place_not_the_last():
    inst, missing = _order("Uldaman", [
        _boss("Revelosh", 6910, 0), _boss("The Lost Dwarves", 6906, 1), _boss("Ironaya", 7228, 2),
        _boss("Archaedas", 2748, 7), _boss("Baelog", 6906, 8)])
    by = {b["name"]: b for b in inst.bosses}
    assert by["Baelog"]["order"] == 0 and not by["Baelog"]["optional"]
    assert by["The Lost Dwarves"]["order"] == 0 and by["The Lost Dwarves"]["optional"]
    stops = [b["name"] for b in inst.bosses if not b["optional"]]
    assert stops[-1] == "Archaedas"
    assert "The Lost Dwarves" not in stops


def test_bosses_fought_together_share_the_step():
    inst, _m = _order("Scholomance", [
        _boss("Marduk Blackpool", 10433, 4), _boss("Vectus", 10432, 5), _boss("Darkmaster Gandling", 1853, 12)])
    by = {b["name"]: b for b in inst.bosses}
    assert by["Vectus"]["order"] == by["Marduk Blackpool"]["order"]
    assert by["Vectus"]["optional"] and not by["Marduk Blackpool"]["optional"]
    assert [b["name"] for b in inst.bosses if not b["optional"]][-1] == "Darkmaster Gandling"


def test_every_shipped_order_has_no_boss_left_after_the_last():
    """The generated data: no boss without a place in the order where the instance has one (Hazzas, The Seven, Princess
    Moira, Cho'Rush the Observer were). Checked against the json the generator reads."""
    doc = INS.boss_order()
    names = {INS._key(n) for _keys, steps in doc for s in steps for n in [s.get("boss") or ""] + list(s.get("npcs") or [])}
    for n in ("The Lost Dwarves", "Hazzas", "Vectus", "The Seven", "Princess Moira Bronzebeard", "Cho'Rush the Observer",
              "Silithid Royalty", "Twin Emperors"):
        assert INS._key(n) in names, n


def test_the_shipped_data_has_no_stop_left_out_of_the_order():
    """Data/Instances.lua (regenerated with the fix): in an instance whose bosses have a usual order, every boss that's a
    stop of the usual way (not optional) has its place in it, so the dotted way never goes back after the last boss."""
    import re
    from pathlib import Path

    text = (Path(INS.__file__).resolve().parents[2] / "addon" / "AzerothGPS" / "Data" / "Instances.lua").read_text(
        encoding="utf-8")
    bad = []
    for m in re.finditer(r'ns\.Instances\[\d+\] = \{ name = "([^"]*)", map = \d+, raid = \w+,(.*?)\n  \} \}', text, re.S):
        rows = re.findall(r'^    \{ "([^"]*)", -?\d+, [^\n]*?enc = \{[^}]*\}([^\n]*)\},$', m.group(2), re.M)
        if not any("order =" in rest for _n, rest in rows):
            continue
        bad += [(m.group(1), n) for n, rest in rows if "order =" not in rest and "optional" not in rest]
    assert bad == []
