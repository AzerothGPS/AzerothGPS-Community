"""Data volunteers' NPC info (1.4.8, Kooki3z 2026-12-05, the volunteer-data audit's C1, C2, C3, C5, C7, C9, P5, P8):
an NPC's own info ("i": title, faction, services as Data/Npcs.lua's letters, trainer kind, flight node, quests) and a
vendor's stock ("v") are kept, handed on and exported; a sighting carries the NPC's faction and the reporter's; an NPC
whose window showed what it offers is never skipped; a 1.4.7 Collector is handed only what it reads; batches are sized
by bytes; a Scanner's problem reports are handed to a Collector; the export says the addon's version and language.
The review fills a new NPC's sub, svc, trainer and side from its info, holds a new NPC "waiting for NPC info" until one
has come in (Kooki3z 2026-12-05), adds the letters a shipped NPC lacks, takes the NPC lines' kinds as services, and
keeps a vendor's stock for the search."""

import json
import re

import pytest

from azerothgps import npcspots
from azerothgps import volunteers as VO
from test_volunteers_places_146 import _at, _on, _rows, _unit, game  # noqa: F401 (the fixture)
from test_volunteers_review_daily import ME, OTHER1, OTHER2, b36, info, npc, notable, world  # noqa: F401
from test_volunteers_skip_known_147 import FOREVER, TOWNSFOLK

pytest.importorskip("lupa.lua51")


def _window_api(lua, items=(117, 159, 4540), repairs=True):
    lua.execute(f"""
      AGPS_ITEMS = {{ {", ".join(map(str, items))} }}
      GetMerchantNumItems = function() return #AGPS_ITEMS end
      GetMerchantItemID = function(i) return AGPS_ITEMS[i] end
      GetMerchantItemInfo = function(i) return "x", nil, 10, 1, -1, true, false, false end
      CanMerchantRepair = function() return {"true" if repairs else "false"} end
      UnitFactionGroup = function(u)
        if u == "player" then return "Horde" end
        return AGPS_UNITS[u] and AGPS_UNITS[u].fg
      end
      C_TooltipInfo = {{ GetUnit = function(u)
        local t = AGPS_UNITS[u]
        return {{ lines = {{ {{ leftText = t and t.name }}, {{ leftText = t and t.title }}, {{ leftText = "Level 30" }} }} }}
      end }}
      GetNumAvailableQuests = function() return 2 end
      GetAvailableQuestInfo = function(i) return false, 0, false, false, 120 + i end
      GetNumActiveQuests = function() return 1 end
      GetActiveQuestID = function(i) return 456 end
      IsTradeskillTrainer = function() return true end
      GetNumTrainerServices = function() return 0 end
    """)


def _npc(lua, id, name, title="Trade Goods", fg="Horde", react=5):
    _unit(lua, "npc", id, name, level=30, react=react)
    lua.execute(f'AGPS_UNITS.npc.title = "{title}"; AGPS_UNITS.npc.fg = "{fg}"')


def _open(V, ev):
    V.NoteWindow(ev)
    V.Note("npc", True)


def test_a_merchant_window_keeps_a_classic_id_with_its_info_and_stock(game):
    lua, ns = game
    V = ns.Volunteers
    _on(ns)
    _window_api(lua)
    _at(lua, 1000, 1000, 0, 2000)
    assert V.SkipId(TOWNSFOLK)  # (the regular game's, known, not shipped: skipped by sight)
    # a gossip window with nothing in it: still skipped
    lua.execute("C_GossipInfo = { GetOptions = function() return {} end, GetAvailableQuests = function() return {} end,"
                " GetActiveQuests = function() return {} end }")
    _npc(lua, TOWNSFOLK, "Watcher Blomberg")
    _open(V, "GOSSIP_SHOW")
    assert _rows(lua, ns, "records") == [] and _rows(lua, ns, "npcinfo") == []
    # its merchant window: kept, a classic id we don't ship (decision 4)
    _open(V, "MERCHANT_SHOW")
    assert V.Windowed(TOWNSFOLK) and not V.SkipRecord(_rows(lua, ns, "records")[0])
    (rec,) = _rows(lua, ns, "records")
    assert rec.id == TOWNSFOLK and str(rec.fg) == "h" and str(rec.pf) == "h" and rec.prec == 5
    (inf,) = _rows(lua, ns, "npcinfo")
    assert str(inf.svc) == "gvr" and str(inf.fg) == "h" and str(inf.title) == "Trade Goods" and inf.lmin == 30
    (stock,) = _rows(lua, ns, "vendors")
    assert list(stock["items"].values()) == [117, 159, 4540]
    # the export reads back field by field, headed with the addon's version and language
    head, body = VO.split_header(str(V.ExportText()))
    assert head["format"] == 3 and head["locale"] and head["addon"]
    typed = VO.unpack_typed_all(body)
    assert typed["n"][0]["fg"] == "h" and typed["n"][0]["pf"] == "h"
    assert typed["i"][0]["svc"] == "gvr" and typed["i"][0]["title"] == "Trade Goods"
    assert typed["v"][0]["items"] == [117, 159, 4540]
    t = lua.eval("AzerothGPS_Collected")
    assert str(t.addon) == str(ns.VERSION) and t.locale


def test_every_window_says_its_service_and_quest_greeting_its_quests(game):
    lua, ns = game
    V = ns.Volunteers
    _on(ns)
    _window_api(lua)
    _at(lua, 1000, 1000, 0, 2000)
    _npc(lua, FOREVER, "Kirin Tor Steward", title="Innkeeper")
    for ev in ("AUCTION_HOUSE_SHOW", "PET_STABLE_SHOW", "BANKFRAME_OPENED", "CONFIRM_BINDER", "TRAINER_SHOW",
               "QUEST_GREETING"):
        assert V.WINDOW[ev]
        _open(V, ev)
    (inf,) = _rows(lua, ns, "npcinfo")
    assert str(inf.svc) == "qtibas" and str(inf.tk) == "trade"
    assert list(inf.qo.values()) == [121, 122] and list(inf.qt.values()) == [456]
    lua.execute("GetQuestID = function() return 789 end")
    _open(V, "QUEST_COMPLETE")
    assert list(_rows(lua, ns, "npcinfo")[0].qt.values()) == [456, 789]


def test_a_collector_joins_info_and_a_1_4_7_collector_gets_only_what_it_reads(game):
    lua, ns = game
    V = ns.Volunteers
    _on(ns)
    _window_api(lua)
    _at(lua, 1000, 1000, 0, 2000)
    lua.execute("""AGPS_SENT = {}
      AGPS_NS.Import.io.send = function(prefix, msg, channel, target)
        AGPS_SENT[#AGPS_SENT + 1] = msg
        return 0
      end
      C_Timer.After = function(_, fn) fn() end
      C_Map = C_Map or {}
      C_Map.GetBestMapForUnit = function() return 1420 end""")
    _npc(lua, FOREVER, "Kirin Tor Quartermaster")
    _open(V, "MERCHANT_SHOW")
    # a 1.4.7 Collector (no format said): the old "n", no "i" or "v"
    V.OnMessage("AGPSv1", "C\t1420", "CHANNEL", "Old-Realm")
    assert V.HandOff("Old-Realm")
    body = "".join(str(m).split("\t")[3] for m in lua.eval("AGPS_SENT").values())
    items = body.split(";")
    assert [i[:2] for i in items] == ["!n"] and len(items[0].split(",")) in (18, 19)
    # a 1.4.8 one: all of it
    lua.execute("AGPS_SENT = {}")
    V.OnMessage("AGPSv1", "C\t1420\t\t2", "CHANNEL", "New-Realm")
    assert V.HandOff("New-Realm")
    body = "".join(str(m).split("\t")[3] for m in lua.eval("AGPS_SENT").values())
    assert sorted(i[:2] for i in body.split(";")) == ["!i", "!n", "!v"]
    # a Collector joins two volunteers' info of one NPC: the services together
    packed = str(V.Pack(lua.table_from([lua.table_from({"t": "i", "id": FOREVER, "name": "Kirin Tor Quartermaster",
                                                        "svc": "t", "first": 1, "last": 3000, "n": 1,
                                                        "qo": lua.table_from([5])})])))
    _on(ns, "collector")
    for m in V.Chunks("b1", packed).values():
        V.OnMessage("AGPSv1", str(m), "WHISPER", "Scan-Realm")
    (inf,) = _rows(lua, ns, "npcinfo")
    assert str(inf.svc) == "vtr" and list(inf.qo.values()) == [5] and str(V.Tag("Scan-Realm")) in [str(t) for t in inf.tags.values()]
    # an older addon's sighting (17 fields) still reads
    old = VO.split_header(str(V.ExportText()))[1].split(";")
    legacy = ",".join(next(i for i in old if i.startswith("!n")).split(",")[:18])
    assert len(V.Unpack(legacy)) == 1 and VO.unpack_typed(legacy)["pf"] is None


def test_a_batch_is_sized_by_its_bytes(game):
    lua, ns = game
    V = ns.Volunteers
    _on(ns)
    lua.execute("""AGPS_SENT = {}
      AGPS_NS.Import.io.send = function(prefix, msg, channel, target)
        AGPS_SENT[#AGPS_SENT + 1] = msg
        return 0
      end
      C_Timer.After = function(_, fn) fn() end
      C_Map = C_Map or {}
      C_Map.GetBestMapForUnit = function() return 1420 end""")
    for i in range(50):
        V.MergeTyped(lua.table_from({"t": "v", "id": 300000 + i, "name": "Vendor " + "x" * 50,
                                     "items": lua.table_from(list(range(100000, 100150))), "first": 1, "last": 1,
                                     "n": 1}))
    V.OnMessage("AGPSv1", "C\t1420\t\t2", "CHANNEL", "New-Realm")
    assert V.HandOff("New-Realm")
    sent = list(lua.eval("AGPS_SENT").values())
    assert 50 < len(sent) <= V.MAX_CHUNKS  # (50 big records would be ~170 chunks: fewer went)
    assert str(sent[0]).split("\t")[2] == f"1/{len(sent)}"


def test_a_scanners_report_is_handed_to_a_collector(game):
    lua, ns = game
    V = ns.Volunteers
    _on(ns)
    lua.execute("""AGPS_SENT = {}
      AGPS_NS.Import.io.send = function(prefix, msg, channel, target)
        AGPS_SENT[#AGPS_SENT + 1] = msg
        return 0
      end
      C_Timer.After = function(_, fn) fn() end""")
    debug = "where: cont 0\n" + "a~b|c%d\t" * 400
    assert V.AddReport("route", "it went up, the tower", debug)
    V.OnMessage("AGPSv1", "C\t1420", "CHANNEL", "Old-Realm")
    assert V.HandOffReport("Old-Realm") is None  # (a 1.4.7 Collector reads no reports)
    V.OnMessage("AGPSv1", "C\t1420\tu\t2", "CHANNEL", "Up-Realm")
    batch = V.HandOffReport("Up-Realm")
    sent = [str(m) for m in lua.eval("AGPS_SENT").values()]
    assert batch and all(m.startswith("P\t") and len(m.encode()) < 255 for m in sent)
    # the Collector's side: kept once, answered
    saved = lua.eval("AzerothGPS_Collected")
    lua.globals().AzerothGPS_Collected = None
    _on(ns, "collector")
    for m in sent + sent:
        V.OnMessage("AGPSv1", m, "WHISPER", "Scan-Realm")
    (rep,) = _rows(lua, ns, "reports")
    assert str(rep.kind) == "route" and str(rep.text) == "it went up, the tower" and str(rep.debug) == debug[:6000]
    assert str(list(lua.eval("AGPS_SENT").values())[-1]) == "A\t" + str(batch)
    # the Scanner's: marked with an uploading Collector, never sent again
    lua.globals().AzerothGPS_Collected = saved
    _on(ns, "scanner")
    V.OnMessage("AGPSv1", "A\t" + str(batch), "WHISPER", "Up-Realm")
    (mine,) = _rows(lua, ns, "reports")
    assert mine.up and V.HandOffReport("Up-Realm") is None


def test_the_record_types_are_the_same_in_the_addon_and_the_pipeline(game):
    """P8: V.TYPES (VolunteersComm.lua) and volunteers.TYPES field for field, the older forms too."""
    lua, ns = game
    V = ns.Volunteers
    lua_types = {str(t): (str(ty.tbl), [str(f) for f in ty.fields.values()], ty.legacy) for t, ty in V.TYPES.items()}
    assert {t: (tbl, fields) for t, (tbl, fields, _) in lua_types.items()} == {t: (tbl, list(f)) for t, (tbl, f)
                                                                               in VO.TYPES.items()}
    assert {t: legacy for t, (_, _, legacy) in lua_types.items() if legacy} == VO.LEGACY
    assert set(str(x) for x in V.TYPE_ORDER.values()) | {"n"} == set(VO.TYPES)


# The review ----------------------------------------------------------------------------------------------------------

def _submit(world, sid, install, records):
    day = world["cache"] / "2026" / "12" / "02"
    day.mkdir(parents=True, exist_ok=True)
    (day / f"{sid}.json").write_text(json.dumps({"meta": {"install": install},
                                                 "data": "AGPSC3 1.4.8 enUS\n" + ";".join(records)}),
                                     encoding="utf-8")


def _by(res):
    return {d["row"]["id"]: d for d in res["finds"] if d["row"]["id"] is not None}


def test_a_new_npc_waits_for_its_info_and_ships_once_it_comes(world, monkeypatch):
    from azerothgps import volunteer_review as VR
    monkeypatch.setattr(VR, "NEW_NPCS_WAIT_FOR_INFO", True)  # (the world fixture takes every NPC's info as come in)
    _submit(world, "w1", ME, [npc(300600, -9100, 700, name="Hesper Coil")])
    res = world["go"]()
    assert _by(res)[100]["cat"] == "ship_npc"  # (more spots of an NPC we ship never wait)
    d = _by(res)[300600]
    assert d["cat"] == "held" and d["why"][0].startswith("waiting for NPC info")
    _, npcs = npcspots.parse_lua((world["addon"] / "Data" / "Npcs.lua").read_text(encoding="utf-8"))
    assert 300600 not in npcs
    assert "waiting for NPC info" in res["text"]
    # its info comes in (a 1.4.8 client): it ships by itself, its title, services, trainer and side from it
    _submit(world, "w2", OTHER1, [info(300600, "Hesper Coil", "Mining Trainer", "h", "gt", tk="trade")])
    res = world["go"]()
    assert _by(res)[300600]["cat"] == "ship_npc"
    _, npcs = npcspots.parse_lua((world["addon"] / "Data" / "Npcs.lua").read_text(encoding="utf-8"))
    n = npcs[300600]
    assert (n["sub"], n["svc"], n["trainer"], n["side"]) == ("Mining Trainer", "gt", "Mining", "H")


def test_shipped_npcs_get_the_letters_they_lack_and_vendors_their_stock(world):
    # (Shipped Vendor, 100: "v" in our data; two players saw its trainer window and its stock)
    stock = "!v," + ",".join([b36(100), "Shipped Vendor", "/".join(map(b36, (117, 159))), b36(1), b36(2), "1"])
    _submit(world, "w3", OTHER1, [info(100, "Shipped Vendor", "Trade Goods", "a", "vt"), stock])
    _submit(world, "w4", OTHER2, [info(100, "Shipped Vendor", "Trade Goods", "a", "vtr"), stock])
    # (one outside player alone: not trusted for a shipped NPC's letters)
    _submit(world, "w5", OTHER1, [info(3248, "Barrens Giraffe", "", "n", "b")])
    res = world["go"]()
    _, npcs = npcspots.parse_lua((world["addon"] / "Data" / "Npcs.lua").read_text(encoding="utf-8"))
    assert npcs[100]["svc"] == "vtr" and npcs[100]["side"] == "A"
    doc = npcspots.load_volunteers(world["vfile"])
    assert doc["vendors"]["100"] == [117, 159] and doc["npcs"]["100"]["svc"] == "tr"  # (the letters it lacked)
    assert res["added"]["services"] == 1 and res["added"]["vendors"] == 1
    # (a classic id whose window showed a service: no longer listed with the critters)
    assert _by(res)[3248]["cat"] == "ship_npc" and _by(res)[3248]["payload"]["svc"] == "b"
    # the doc keeps them through a regeneration
    npcs2 = {100: {"name": "Shipped Vendor", "sub": "", "svc": "v", "trainer": "", "side": "A",
                   "spawns": [(0, -9400.0, 100.0, 50.0)]}}
    npcspots.add_volunteer_npcs(npcs2, doc)
    assert npcs2[100]["svc"] == "vtr"


def test_an_npc_lines_kinds_are_services(world):
    # (P5: an innkeeper's and a flight master's own lines, a classic id we don't ship: never "critters")
    _submit(world, "w6", ME, [notable("inn", 6740, -9200, 900, "Innkeeper Farley", cls="normal"),
                              notable("flight", 352, -9210, 920, "Dungar Longdrink", cls="normal")])
    from azerothgps import volunteer_dashboard as VD
    from azerothgps import volunteer_review as VR
    subs = VD.load(world["cache"])
    got = VR.gather_info(subs, lambda s, t: s["install"] == ME)
    assert got[6740]["svc"] == "i" and got[352]["svc"] == "f" and got[6740]["trusted"]
    assert not VR.info_ready(got[6740])  # (no "i" record: a new NPC still waits for one)


def test_the_header_says_the_addon_and_its_language():
    assert VO.split_header("AGPSC3 1.4.8 deDE\n!n,1") == ({"format": 3, "addon": "1.4.8", "locale": "deDE"}, "!n,1")
    assert VO.split_header("AGPSC2\nx") == ({"format": 2}, "x")
    assert VO.split_header("garbage") == ({}, "garbage")
    assert re.match(r"^AGPSC3 ", "AGPSC3 1.4.8 enUS\n")
