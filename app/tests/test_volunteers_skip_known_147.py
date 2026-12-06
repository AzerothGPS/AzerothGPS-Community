"""Data volunteers skip known NPCs (1.4.7; Kooki3z 2026-12-04: "skip known NPCs entirely"). Volunteering is for WoW
Forever's own NPCs and new spots of the NPCs we ship. The regular game's NPCs the server snapshot knows but we don't
ship (critters, wild beasts, plain townsfolk, untracked enemies: 854 of 2026-12-04's 986 NPC finds) are neither kept
nor sent (Volunteers.lua's V.SkipId, Data/NpcKnown.lua from `agps npc-known`, npc_known.py). Old records of them stay
saved (keep data forever) but aren't handed on or exported; the import, the dashboard and the daily review count them
"known, skipped". A rare's or a boss's own line is kept as before. Synthetic records only."""

import json

import pytest

from azerothgps import npc_known as NK
from azerothgps import npc_roam as NR
from azerothgps import volunteer_dashboard as VD
from azerothgps import volunteers as VO
from azerothgps.paths import ADDON_DIR
from test_volunteers_places_146 import _at, _on, _rows, _unit, game  # noqa: F401 (the fixture)

pytest.importorskip("lupa.lua51")

RABBIT = 721  # (the regular game's critter: the snapshot knows it, we don't ship it)
TOWNSFOLK = 1000  # (Watcher Blomberg: known, not shipped)
FOREVER_LOW = 185334  # (a WoW Forever NPC under 200000 that no snapshot knows: why the set is exact, not a range)
FOREVER = 231000  # (WoW Forever's own range)
BEAR = (1778, 0, 211.0, 1598.0)  # (Ferocious Grizzled Bear, shipped: wanders 10 yd)


def test_the_known_set_from_the_snapshot():
    runs = NK.known_table()
    assert NK.is_known(RABBIT, runs) and NK.is_known(TOWNSFOLK, runs) and NK.is_known(1, runs)
    assert not NK.is_known(FOREVER_LOW, runs) and not NK.is_known(FOREVER, runs) and not NK.is_known(31839, runs)
    # (the snapshot's own WoW Forever ids, 200000 and up, aren't "known": Vuldren, Zephras Isle)
    assert any(a >= NK.CUSTOM_ID for a, _ in NK.read_snapshot()) and not NK.is_known(250873, runs)
    assert all(b < NK.CUSTOM_ID for _, b in runs)
    shipped = {i for i, v in NR.shipped_spots().items() if v}
    assert NK.skipped(RABBIT, shipped, runs) and not NK.skipped(BEAR[0], shipped, runs)
    # (the shipped file is what the snapshot gives: `agps npc-known --write` was run; small)
    assert NK.lua_text(NK.read_snapshot()) == NK.FILE.read_text(encoding="utf-8")
    assert NK.FILE.stat().st_size < 6000
    assert NK.unpacked(NK.packed([(1, 3), (7, 7), (10, 12)])) == [(1, 3), (7, 7), (10, 12)]


def test_the_addon_skips_a_known_npc_and_keeps_forever_ones_and_new_spots(game):
    lua, ns = game
    V = ns.Volunteers
    _on(ns)
    assert V.KnownId(RABBIT) and V.KnownId(TOWNSFOLK) and not V.KnownId(FOREVER_LOW) and not V.KnownId(FOREVER)
    assert V.SkipId(RABBIT) and not V.SkipId(BEAR[0]) and not V.SkipId(FOREVER)
    nid, cont, x, y = BEAR
    # a known regular-game NPC: looked at, nothing kept (not even its own fields)
    _at(lua, x + 500, y, cont, 1000)
    _unit(lua, "target", RABBIT, "Rabbit", level=1, react=4)
    assert V.Note("target")
    assert _rows(lua, ns, "records") == []
    t = lua.eval("AzerothGPS_Collected")
    assert t is None or t.npcs is None or t.npcs[RABBIT] is None
    # WoW Forever's own, under and over 200000: kept
    _unit(lua, "target", FOREVER_LOW, "Isaac Pearson")
    _at(lua, x + 500, y, cont, 1010)
    assert V.Note("target")
    _unit(lua, "target", FOREVER, "Kirin Tor Guard")
    _at(lua, x + 520, y, cont, 1020)
    assert V.Note("target")
    assert sorted(r.id for r in _rows(lua, ns, "records")) == [FOREVER_LOW, FOREVER]
    # a shipped NPC 45 yd off its spawn (within 10 yd): a new spot, kept; about its spot: not
    lua.execute("CheckInteractDistance = function() return true end")
    _unit(lua, "target", nid, "Ferocious Grizzled Bear")
    _at(lua, x + 25, y, cont, 1030)
    assert V.Note("target") and len(_rows(lua, ns, "records")) == 2
    _at(lua, x - 45, y, cont, 1040)
    assert V.Note("target")
    assert sorted(r.id for r in _rows(lua, ns, "records")) == [nid, FOREVER_LOW, FOREVER]
    # (V.Sight itself, as VolunteersRange's solved spots call it: the same rule)
    assert V.Sight(RABBIT, "Rabbit", 1, 4, 10, V.Here(), x, y) is None


def test_a_known_rare_still_gets_its_own_line(game):
    lua, ns = game
    V = ns.Volunteers
    _on(ns)
    _at(lua, 100, 100, 0, 1000)
    _unit(lua, "target", TOWNSFOLK, "Watcher Blomberg", cls="rare")
    assert V.Note("target")
    rows = _rows(lua, ns, "notable")
    assert [(str(r.kind), r.id) for r in rows] == [("rare", TOWNSFOLK)]
    assert _rows(lua, ns, "records") == []


def _old(lua, key, id, name, x):
    lua.execute(f"""local t = AzerothGPS_Collected or {{ v = 1, records = {{}} }}
      AzerothGPS_Collected = t
      t.records["{key}"] = {{ t = "n", id = {id}, name = "{name}", cont = 0, x = {x}, y = 100, prec = 28, react = 4,
        level = 5, first = 1764600000, last = 1764600100, n = 2 }}""")


def test_old_known_records_stay_saved_but_are_not_handed_on_or_exported(game):
    lua, ns = game
    V = ns.Volunteers
    _on(ns)
    # (an older build's records: two of the regular game's NPCs we don't ship, one of WoW Forever's)
    _old(lua, "a", RABBIT, "Rabbit", 100)
    _old(lua, "b", TOWNSFOLK, "Watcher Blomberg", 200)
    _old(lua, "c", FOREVER, "Kirin Tor Guard", 300)
    assert V.SkipRecord(lua.eval("AzerothGPS_Collected.records.a"))
    assert not V.SkipRecord(lua.eval("AzerothGPS_Collected.records.c"))
    # export: only WoW Forever's
    back = VO.sightings(VO.split_header(str(V.ExportText()))[1])
    assert [r["id"] for r in back] == [FOREVER]
    # hand-off: only WoW Forever's whispered
    lua.execute("""AGPS_SENT = {}
      AGPS_NS.Import.io.send = function(prefix, msg, channel, target)
        AGPS_SENT[#AGPS_SENT + 1] = msg
        return 0
      end
      C_Timer.After = function(_, fn) fn() end -- (#1079: a batch's later chunks a moment later; at once here)""")
    assert V.HandOff("Col-Realm")
    sent = "".join(str(m).split("\t")[3] for m in lua.eval("AGPS_SENT").values())  # (#1079 adds fields after it)
    assert [r["id"] for r in VO.sightings(sent)] == [FOREVER]
    # nothing deleted: all three still saved, the skipped ones never marked sent
    recs = lua.eval("AzerothGPS_Collected.records")
    assert sorted(recs.keys()) == ["a", "b", "c"] and recs["a"].sent is None and recs["b"].sent is None
    assert V.Counts()[0] == 3


def _pack(lua, ns, recs):
    V = ns.Volunteers
    return "AGPSC2\n" + str(V.Pack(lua.table_from({i + 1: lua.table_from(r) for i, r in enumerate(recs)})))


def _recs():
    base = {"t": "n", "cont": 0, "prec": 28, "first": 1764600000, "last": 1764600100, "n": 1, "react": 4, "level": 5}
    return [dict(base, id=RABBIT, x=100.0, y=100.0, name="Rabbit"),
            dict(base, id=TOWNSFOLK, x=900.0, y=900.0, name="Watcher Blomberg"),
            dict(base, id=FOREVER, x=300.0, y=300.0, name="Kirin Tor Guard"),
            dict(base, id=BEAR[0], x=BEAR[2] + 300.0, y=BEAR[3], name="Ferocious Grizzled Bear", prec=10)]


def test_the_import_counts_old_uploads_known_skipped(game, tmp_path):
    lua, ns = game
    f = tmp_path / "s.json"
    f.write_text(json.dumps({"meta": {"install": "i1"}, "data": _pack(lua, ns, _recs())}), encoding="utf-8")
    logs = []
    rep = VO.run([str(f)], log=logs.append, addon=ADDON_DIR)
    assert sorted(p["id"] for p in rep["known"]) == [RABBIT, TOWNSFOLK]
    assert sorted(p["id"] for p in rep["accepted"]) == [BEAR[0], FOREVER]
    assert all(not p.get("known") for p in rep["pending"])
    assert "2 known, skipped" in logs[0]


def test_the_dashboard_and_review_count_them_known_not_new(game, tmp_path):
    lua, ns = game
    day = tmp_path / "cache" / "2026" / "12" / "04"
    day.mkdir(parents=True)
    (day / "a.json").write_text(json.dumps({"meta": {"install": "i1", "at": "2026-12-04T10:00:00+00:00"},
                                            "data": _pack(lua, ns, _recs())}), encoding="utf-8")
    shipped = VD.Shipped(ADDON_DIR / "Data")
    assert shipped.is_skipped(RABBIT) and not shipped.is_skipped(FOREVER) and not shipped.is_skipped(BEAR[0])
    assert shipped.why_new_npc(RABBIT, 0, 100.0, 100.0, None) == "known"
    assert shipped.why_new_npc(RABBIT, 0, 100.0, 100.0, None, skip_known=False) == "new id"
    out = tmp_path / "out"
    VD.build(tmp_path / "cache", out, log=lambda *a: None)
    finds = json.loads((out / "new_finds.json").read_text(encoding="utf-8"))
    assert sorted(r["id"] for r in finds["rows"]) == [BEAR[0], FOREVER]
    assert finds["meta"]["known_skipped"] == 2 and finds["meta"]["known_skipped_records"] == 2
    day_row, = json.loads((out / "totals.json").read_text(encoding="utf-8"))["rows"]
    assert day_row["records_received"] == 4 and day_row["records_new"] == 2 and day_row["records_known"] == 2
    # a rare's own line ("u") of a known NPC keeps its place a find, as before
    items = VD._items(VD.load(tmp_path / "cache"), lambda *a: False)
    u = dict(items[0], t="u", kind="rare", r=dict(items[0]["r"], kind="rare"))
    known = []
    rows = VD.find_groups(items + [u], shipped, 1, known)
    assert sorted(r["id"] for r, _ in rows) == [RABBIT, BEAR[0], FOREVER]
    assert [g[0]["r"]["id"] for g in known] == [TOWNSFOLK]


def test_the_daily_review_says_known_skipped(game, tmp_path):
    from azerothgps import volunteer_review as VR
    lua, ns = game
    day = tmp_path / "cache" / "2026" / "12" / "04"
    day.mkdir(parents=True)
    (day / "a.json").write_text(json.dumps({"meta": {"install": "i1", "at": "2026-12-04T10:00:00+00:00"},
                                            "data": _pack(lua, ns, _recs())}), encoding="utf-8")
    res = VR.review(tmp_path / "cache", None, state_dir=tmp_path, dry_run=True, file_issues=False,
                    filer=lambda *a, **k: [], today="2026-12-04", log=lambda *a: None)
    assert res["known"] == 2 and res["known_records"] == 2
    assert sorted(d["row"]["id"] for d in res["finds"]) == [BEAR[0], FOREVER]
    assert "known, skipped" in res["text"]
