"""Shipped NPCs roaming about their own spots aren't new spots (1.4.6; Kooki3z 2026-12-02, worker-inbox item 214: "drop
some that claim new location if its known those NPCs roam within X amount of yards"). How far an NPC roams: the server
snapshot (the most a spawn wanders, or a patrol's path, plus 10 yd; npc_roam.py, Data/NpcRoam.lua), else 40 yd.
A sighting of a shipped NPC is kept (the addon: Volunteers.lua's V.Roaming) and accepted (the import: npc_roam.new_spot)
only when even the nearest place the NPC could be is farther than that from every shipped spot of it. The dashboard's
"new spot" rows of 2026-12-02 were wandering mobs: Moonrage Glutton (a patrol, 98 yd) and Ferocious Grizzled Bear
(wanders 10 yd: 20)."""

import json

import pytest

from azerothgps import npc_roam as NR
from azerothgps import volunteers as VO
from azerothgps.paths import ADDON_DIR
from test_volunteers_places_146 import _at, _on, _rows, _unit, game  # noqa: F401 (the fixture)

pytest.importorskip("lupa.lua51")

GLUTTON = (1779, 0, 286.0, 1118.0)  # (Moonrage Glutton's first shipped camp, Silverpine: a patrol)
BEAR = (1778, 0, 211.0, 1598.0)  # (Ferocious Grizzled Bear's: wanders 10 yd)


def test_how_far_each_npc_roams_from_the_database():
    roam = NR.read_snapshot()
    assert roam[1779] == pytest.approx(97.8)  # (its path reaches 87.8 yd from its spawn)
    assert roam[1778] == pytest.approx(20.0)  # (wanders 10)
    table = NR.roam_table()
    assert table[1779] == 98 and table[1778] == 20 and table[54] == 10  # (Corina Steele stands still: 0 + 10)
    assert NR.roam_yd(99999999, table) == NR.DEFAULT_YD == 40
    # (the shipped file is what the snapshot gives: `agps npc-roam --write` was run)
    assert NR.lua_text(roam, NR.shipped_ids()) == NR.FILE.read_text(encoding="utf-8")


def test_the_addon_drops_a_shipped_npc_roaming_about_its_spots(game):
    lua, ns = game
    V = ns.Volunteers
    _on(ns)
    lua.execute("CheckInteractDistance = function() return true end")  # (within ~10 yd: precision 10)
    assert V.RoamYd(1779) == 98 and V.RoamYd(1778) == 20 and V.RoamYd(99999999) == 40
    sp = V.KnownSpots(1779)
    assert list(sp.values())[:3] == [0, 286, 1118]
    assert V.KnownSpots(99999999) is False
    # the Glutton 80 yd off its camp: on its patrol, not kept
    nid, cont, x, y = GLUTTON
    _at(lua, x + 80, y, cont, 1000)
    _unit(lua, "target", nid, "Moonrage Glutton")
    assert V.Note("target")  # (looked at, its own fields noted)
    assert _rows(lua, ns, "records") == []
    # the bear 25 yd off its spawn, within 10 yd: 25 - 10 <= 20, roaming; 45 yd off (west, away from its others):
    # 45 - 10 > 20, a new spot, kept
    nid, cont, x, y = BEAR
    _at(lua, x + 25, y, cont, 1010)
    _unit(lua, "target", nid, "Ferocious Grizzled Bear")
    assert V.Note("target") and _rows(lua, ns, "records") == []
    _at(lua, x - 45, y, cont, 1020)
    assert V.Note("target")
    r, = _rows(lua, ns, "records")
    assert r.id == 1778 and r.prec == 10
    # an NPC we don't ship: always kept
    _unit(lua, "target", 99999999, "Somebody New")
    _at(lua, x + 25, y, cont, 1030)
    assert V.Note("target") and len(_rows(lua, ns, "records")) == 2


def test_the_import_judges_old_uploads_the_same_way(game, tmp_path):
    lua, ns = game
    V = ns.Volunteers

    def pack(recs):
        return "AGPSC2\n" + str(V.Pack(lua.table_from({i + 1: lua.table_from(r) for i, r in enumerate(recs)})))

    base = {"t": "n", "cont": 0, "prec": 28, "first": 1, "last": 2, "n": 1, "react": 2, "level": 12}
    recs = [dict(base, id=1779, x=GLUTTON[2] + 90.0, y=GLUTTON[3], name="Moonrage Glutton"),  # (on its patrol)
            dict(base, id=1778, x=BEAR[2] + 40.0, y=BEAR[3], name="Ferocious Grizzled Bear"),  # (40 - 28 <= 20)
            dict(base, id=1778, x=BEAR[2] + 300.0, y=BEAR[3], name="Ferocious Grizzled Bear", prec=10),  # (far off)
            dict(base, id=99999999, x=100.0, y=100.0, name="Somebody New")]
    files = []
    for i in range(3):
        f = tmp_path / f"s{i}.json"
        f.write_text(json.dumps({"meta": {"install": f"i{i}"}, "data": pack(recs)}), encoding="utf-8")
        files.append(str(f))
    rep = VO.run(files, log=lambda *a: None, addon=ADDON_DIR)
    assert sorted((p["id"], round(p["x"])) for p in rep["roaming"]) == [(1778, 251), (1779, 376)]
    assert sorted(p["id"] for p in rep["accepted"]) == [1778, 99999999]
    assert all(not p.get("roaming") for p in rep["pending"])
    # (the rule itself, as the dashboard uses it: a spot on another map is new)
    table = NR.roam_table()
    spots = NR.shipped_spots()[1778]
    assert not NR.new_spot(1778, 0, BEAR[2] + 25, BEAR[3], 10, spots, table)
    assert NR.new_spot(1778, 0, BEAR[2] - 45, BEAR[3], 10, spots, table)
    assert NR.new_spot(1778, 1, BEAR[2], BEAR[3], 0, spots, table)
