"""The volunteers' dashboard files (1.4.6, item 203 A; volunteer_dashboard.py): fake website submissions in both upload
formats (AGPSC1's NPC records, AGPSC2's typed ones) against a small shipped data folder; what's new and what isn't,
the maintainer's own uploads as "You", the threshold (1 now, 3 when passed), the six files' shapes (JSON only, no NaN,
no names), the bucket without a read grant said in one line."""

import json
import math

import pytest

from azerothgps import volunteer_dashboard as VD
from azerothgps import volunteers as VO

ME = "aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa"
T0 = 1796262928  # (2026-12-03 in the client's time())


def b36(v: int) -> str:
    if v < 0:
        return "-" + b36(-v)
    s = ""
    while True:
        v, r = divmod(v, 36)
        s = "0123456789abcdefghijklmnopqrstuvwxyz"[r] + s
        if not v:
            return s


def c(v):
    return "" if v is None else b36(round(v * 10))


def npc(nid, cont, x, y, z=None, name="Someone", level=20, react=2, tags=(), n=1, t=T0):
    f = [b36(nid), b36(cont), c(x), c(y), c(z), b36(10), b36(react), b36(level), b36(t), b36(t), b36(n), name]
    return ",".join(f + (["+".join(tags)] if tags else []))


def typed(t, *fields, tags=()):
    out = ["!" + t] + ["" if v is None else str(v) for v in fields]
    return ",".join(out + (["+".join(tags)] if tags else []))


def obj(kind, cont, x, y, z=None, name="Thing", sub=None):
    return typed("o", kind, "", b36(cont), c(x), c(y), c(z), b36(10), "", b36(T0), b36(T0), "1", name, sub)


def notable(kind, nid, cont, x, y, name, level=60, cls="rare"):
    return typed("u", kind, b36(nid), b36(cont), c(x), c(y), "", b36(10), "", b36(level), cls, "", b36(T0), b36(T0),
                 "1", name, "")


def link(kind, c1, x1, y1, c2, x2, y2, name="Portal to Somewhere"):
    return typed("l", kind, b36(c1), c(x1), c(y1), "", "", b36(c2), c(x2), c(y2), "", "", b36(T0), b36(T0), "1", name)


def flip(cont, x, y, zb, za, why="t", sub="The Bank"):
    return typed("f", b36(cont), c(x), c(y), "", "", c(zb), c(za), "", "", "", "", why, b36(T0), b36(T0), "2", "",
                 sub)


SHIPPED = {
    "Npcs.lua": "-- id|name|subname|services|trainer|side|spawns\nlocal _, ns = ...\nns.NpcsPacked = [==[\n"
                "100|Shipped Vendor|Trade Goods|v||H|0 500.0 1600.0 100.0\n]==]\n",
    "Mobs.lua": "local _, ns = ...\nns.MobsPacked = [==[\n"
                "200|Shipped Wolf|10|11|B|0|0 1000 1000 50 10 0 0 10 0 0\n]==]\n",
    "QuestNpcs.lua": "local _, ns = ...\nns.QuestEndersPacked = [==[\n7 300\n]==]\n",
    "Hostile.lua": "-- ns.HostileGuards: the header's own mention\nlocal _, ns = ...\nns.Hostile = {\n  [0] = {\n"
                   "    A = {-100,-100,45,2000,2000,45},\n    H = {},\n  },\n}\nns.HostileGuards = {\n  [0] = {\n"
                   "    A = { who = { [2405] = \"A Deathguard\" },\n      at = {0,2405} },\n  },\n}\n",
    "Instances.lua": "local _, ns = ...\nns.Instances[20033] = { name = \"Shadowfang Keep\", map = 33,\n  bosses = {\n"
                     "    { \"Rethilgore\", 3914, -252.1, 2123.1, 81.2, enc = { 2748 }, order = 1 },\n  },\n}\n",
    "CraftStations.lua": "local _, ns = ...\nns.CraftStations = {\n  [0] = \"a,2,300.0,300.0,10.0;\",\n}\n",
    "Maps.lua": "local _, ns = ...\nns.Maps = {\n  [21] = { name = \"Silverpine Forest\", type = 3 },\n"
                "  [1420] = { name = \"Tirisfal Glades\", type = 3 },\n}\n",
    # (rows 440-499: x 0..2133; columns 0-449 nothing, 450-479 Silverpine (y 1067..2067), then Tirisfal)
    "Zones.lua": "local _, ns = ...\nns.Zones = {}\nns.Zones[0] = { chunk = 33.3333, rows = {\n"
                 + "".join(f"  [{r}] = {{0,450,21,30,1420,32}},\n" for r in range(440, 500)) + "} }\n",
}


@pytest.fixture
def data(tmp_path):
    d = tmp_path / "Data"
    d.mkdir()
    for name, text in SHIPPED.items():
        (d / name).write_text(text, encoding="utf-8")
    return d


def put(cache, day, sub, records, install="", credit="", reports=(), header=""):
    p = cache / day.replace("-", "/") / f"{sub}.json"
    p.parent.mkdir(parents=True, exist_ok=True)
    meta = {"v": 1, "at": f"{day}T03:00:00+00:00", "records": len(records), "reports": len(reports),
            "credit": credit, "install": install}
    p.write_text(json.dumps({"meta": meta, "data": header + ";".join(records), "reports": list(reports)}),
                 encoding="utf-8")
    return p


@pytest.fixture
def cache(tmp_path):
    cc = tmp_path / "cache"
    # day 1: the maintainer's own upload (AGPSC1 shape, as the website stores it: no header)
    put(cc, "2026-12-02", "a" * 32, [
        npc(100, 0, 505.0, 1605.0, name="Shipped Vendor", react=5),        # shipped, within 40 yd: not new
        npc(100, 0, 700.0, 1600.0, name="Shipped Vendor", react=5),        # shipped id, 200 yd away: new spot
        npc(2405, 0, 2010.0, 1990.0, name="A Deathguard", react=5),        # a guard (Hostile.lua): not new
        npc(200, 0, 1015.0, 1000.0, name="Shipped Wolf"),                  # a mob's camp (Mobs.lua): not new
        npc(300, 0, 10.0, 10.0, name="Quest Giver", react=5),              # QuestNpcs.lua only: known, no spot
        npc(256317, 0, 520.0, 1620.0, name="Animated Broom", react=5),     # new id, custom
    ], install=ME)
    # day 2: two players, one with a credit name; AGPSC2 typed records and reports
    put(cc, "2026-12-03", "b" * 32, [
        npc(999, 0, 520.0, 1620.0, z=101.5, name="New Fellow", tags=("t1",)),
        notable("rare", 5000, 0, 900.0, 1500.0, "Rare Beast"),
        notable("kill", 2748, 20033, 0.0, 0.0, "Rethilgore", cls="boss"),  # a shipped encounter: not new
        obj("anvil", 0, 302.0, 301.0, 10.0, "Anvil"),                       # a shipped station: not new
        obj("mailbox", 0, 510.0, 1610.0, None, "Mailbox", "The Sepulcher"),
        link("portal", 0, 510.0, 1610.0, 1, 1600.0, -4400.0),
        flip(0, 515.0, 1615.0, 100.0, 120.0),
        flip(0, 520.0, 1612.0, 100.0, 120.0, why="r"),
    ], install="b" * 16, credit="Kindly Person", header="AGPSC2\n", reports=[
        {"kind": "route", "text": "x" * 450, "debug": "where: cont=0, x=515.0, y=1615.0, map=21", "version": "1.4.6",
         "at": T0},
        {"kind": "route", "text": "x" * 450, "debug": "where: cont=0, x=515.0, y=1615.0, map=21", "version": "1.4.6",
         "at": T0},  # (the same again: once)
    ])
    put(cc, "2026-12-03", "c" * 32, [npc(999, 0, 522.0, 1622.0, name="New Fellow", tags=("t2", "t3")),
                                     flip(0, 516.0, 1614.0, 100.0, 120.0)], credit="Another One")
    (cc / "2026" / "12" / "03" / "broken.json").write_text("{not json", encoding="utf-8")
    return cc


def _build(cache, data, tmp_path, **kw):
    out = tmp_path / "out"
    rel = [{"tag_name": "v0.2.0", "published_at": "2026-12-01T00:00:00Z",
            "assets": [{"name": "Setup.exe", "download_count": 7}, {"name": "Portable.zip", "download_count": 2}]}]
    written = VD.build(cache, out, data_dir=data, me_installs={ME}, release_list=rel, release_status="ok", s3="ok",
                       log=lambda *_: None, **kw)
    files = {}
    for name in written:
        text = (out / name).read_text(encoding="utf-8")
        files[name] = json.loads(text, parse_constant=lambda v: pytest.fail(f"{name}: {v} in the JSON"))
        assert set(files[name]) == {"rows", "meta"} and files[name]["meta"]["script"].startswith("agps volunteers")
        assert len(files[name]["rows"]) == written[name]
    return files, out


def test_the_six_files_and_whats_new(cache, data, tmp_path):
    f, out = _build(cache, data, tmp_path)
    assert sorted(f) == ["app.json", "flips.json", "new_finds.json", "reports.json", "totals.json", "zones.json"]
    finds = f["new_finds.json"]["rows"]
    got = {(r["kind"], r["id"], r["why_new"]) for r in finds}
    assert ("npc", 100, "new spot") in got and ("npc", 256317, "new id") in got and ("npc", 999, "new id") in got
    assert ("rare", 5000, "new id") in got and ("portal", None, "not in shipped data") in got
    # (the mailbox: a shipped list of them since 1.4.11, item 273, none near it: a new spot)
    assert any(r["kind"] == "object" and r["name"] == "Mailbox" and r["why_new"] == "new spot" for r in finds)
    assert not {i for _, i, _ in got} & {2405, 200, 300, 2748}  # (guard, mob, quest NPC, shipped encounter)
    assert len([r for r in finds if r["id"] == 100]) == 1  # (the one within 40 yd isn't)
    assert len([r for r in finds if r["kind"] == "object"]) == 1  # (the shipped anvil isn't)
    broom = next(r for r in finds if r["id"] == 256317)
    assert broom["custom"] and broom["found_by"] == "You" and broom["zone"] == "Silverpine Forest"
    assert broom["reaction"] == "friendly" and broom["level"] == "20"
    fellow = next(r for r in finds if r["id"] == 999)
    assert fellow["reporters"] == 3 and fellow["sightings"] == 2 and fellow["found_by"] == "Players"
    assert fellow["first_seen"] == "2026-12-03" and not fellow["custom"] and fellow["places"] == 1
    # (a place's height and subzone stay in find_groups, `volunteers review`'s; the dashboard's row is one per find)
    shipped = VD.Shipped(data)
    places = {r["id"] if r["id"] else r["kind"]: r for r, _ in VD.find_groups(
        VD._items(VD.load(cache), lambda *a: False), shipped, 1)}
    assert places[999]["height"] == 101.5 and places["object"]["subzone"] == "The Sepulcher"
    # (newest first)
    assert [r["first_seen"] for r in finds] == sorted((r["first_seen"] for r in finds), reverse=True)


def test_a_shipped_spot_without_height_wants_one(data, tmp_path):
    cc = tmp_path / "c2"
    put(cc, "2026-12-03", "d" * 32, [npc(2405, 0, 2005.0, 2005.0, z=None, name="A Deathguard", react=5),
                                     npc(2405, 0, 2006.0, 2006.0, z=55.0, name="A Deathguard", react=5)])
    f, _ = _build(cc, data, tmp_path)
    # (a guard's circle has no height, but no guard's height is wanted: not new)
    assert f["new_finds.json"]["rows"] == []
    sh = VD.Shipped(data)
    sh.spots[100].append((0, 3000.0, 3000.0, None, True))
    assert sh.why_new_npc(100, 0, 3001.0, 3001.0, 20.0) == "new height"
    assert sh.why_new_npc(100, 0, 3001.0, 3001.0, None) == ""


def test_a_known_npc_is_a_new_spot_only_past_how_far_it_roams(data):
    # (item 214, Kooki3z 2026-12-02: wandering mobs filled "new spot"; the same rule as the addon's V.Roaming and
    # `volunteers import`: Data/NpcRoam.lua's distance, else 40 yd, plus the sighting's precision)
    from azerothgps import npc_roam
    sh = VD.Shipped(data)
    sh.ids.update({100, 101})
    sh.spots[100].append((0, 3000.0, 3000.0, 50.0, True))
    sh.spots[101].append((0, 3000.0, 3000.0, 50.0, True))
    sh.roam[100] = 90.0  # (a bear that wanders far)
    assert sh.why_new_npc(100, 0, 3070.0, 3000.0, 51.0) == ""  # (70 yd: roaming)
    assert sh.why_new_npc(100, 0, 3100.0, 3000.0, 51.0) == "new spot"
    assert sh.why_new_npc(100, 0, 3100.0, 3000.0, 51.0, 28) == ""  # (90 + 28 reaches it)
    assert sh.why_new_npc(101, 0, 3045.0, 3000.0, 51.0) == "new spot"  # (no distance: the default)
    assert sh.why_new_npc(101, 0, 3035.0, 3000.0, 51.0) == "" and npc_roam.DEFAULT_YD == 40.0
    assert sh.why_new_npc(100, 1, 3000.0, 3000.0, 51.0) == "new spot"  # (another continent)
    # (the real shipped table is read)
    real = VD.Shipped(VD.ADDON_DIR / "Data")
    assert real.roam and real.roam == npc_roam.roam_table()


def test_the_threshold_is_one_now_and_three_when_asked(cache, data, tmp_path):
    f, _ = _build(cache, data, tmp_path)
    finds = f["new_finds.json"]["rows"]
    assert all(r["status"] == "accepted" for r in finds) and f["new_finds.json"]["meta"]["min_reporters"] == 1
    f, _ = _build(cache, data, tmp_path, need=3)
    st = {r["id"]: r["status"] for r in f["new_finds.json"]["rows"] if r["id"]}
    assert st[999] == "accepted" and st[256317] == "pending" and st[5000] == "pending"
    assert f["new_finds.json"]["meta"]["min_reporters"] == 3


def test_totals_zones_reports_app_flips(cache, data, tmp_path):
    f, out = _build(cache, data, tmp_path)
    t = {r["date"]: r for r in f["totals.json"]["rows"]}
    assert list(t) == ["2026-12-02", "2026-12-03"]
    assert t["2026-12-02"]["submissions"] == 1 and t["2026-12-02"]["you_submissions"] == 1
    assert t["2026-12-02"]["records_received"] == 6 and t["2026-12-02"]["records_new"] == 2
    d2 = t["2026-12-03"]
    assert d2["submissions"] == 2 and d2["uploaders"] == 2 and d2["reports"] == 2
    assert (d2["npc"], d2["rare"], d2["boss"], d2["object"], d2["portal"], d2["flip"]) == (2, 1, 1, 2, 1, 3)
    assert f["totals.json"]["meta"]["credit_names"] == 2 and f["totals.json"]["meta"]["uploaders_all_days"] == 3
    z = f["zones.json"]["rows"]
    assert z[0]["zone"] == "Silverpine Forest" and z[0]["records"] >= z[-1]["records"]
    r = f["reports.json"]["rows"]
    assert len(r) == 1 and len(r[0]["text"]) == 200 and r[0]["zone"] == "Silverpine Forest"
    assert r[0]["found_by"] == "Players" and f["reports.json"]["meta"]["by_kind"]["route"] == 1
    app = f["app.json"]
    assert [(x["version"], x["count"]) for x in app["rows"] if x["section"] == "download"] == [("v0.2.0", 7), ("v0.2.0", 2)]
    assert app["meta"]["installs"] == 2 and app["meta"]["downloads_total"] == 9
    # unique Collector app users (install ids), counted, never listed: me and one player
    assert {x["version"]: x["count"] for x in app["rows"] if x["section"] == "collectors"} == {
        "all": 2, "players": 1, "you": 1, "last 7 days": 2}
    fl = f["flips.json"]["rows"]
    assert len(fl) == 1 and fl[0]["count"] == 6 and fl[0]["reports"] == 3 and fl[0]["reporters"] == 2
    assert (fl[0]["floor_before"], fl[0]["floor_after"], fl[0]["rebuilt"]) == (100.0, 120.0, 1)
    assert fl[0]["subzone"] == "The Bank" and fl[0]["last_seen"] == "2026-12-03"
    # no names but the game's: no credit names, no install ids, no local user folders
    every = "".join((out / n).read_text(encoding="utf-8") for n in f)
    for bad in ("Kindly Person", "Another One", ME, "b" * 16, "Users"):
        assert bad not in every


def test_my_reporter_tag_marks_my_records_in_others_uploads(data, tmp_path):
    cc = tmp_path / "c3"
    put(cc, "2026-12-02", "e" * 32, [npc(999, 0, 520.0, 1620.0, tags=("me1",)),
                                     npc(998, 0, 530.0, 1620.0, tags=("me1",))], install=ME)
    put(cc, "2026-12-03", "f" * 32, [npc(997, 0, 700.0, 1620.0, tags=("me1", "o1")),
                                     npc(996, 0, 900.0, 1620.0, tags=("o2",))], install="c" * 16)
    f, _ = _build(cc, data, tmp_path)
    by = {r["id"]: r["found_by"] for r in f["new_finds.json"]["rows"]}
    assert by == {999: "You", 998: "You", 997: "You", 996: "Players"}


def test_the_collectors_files_are_only_read(tmp_path):
    folder = tmp_path / "AzerothGPS Collector"
    folder.mkdir()
    (folder / "config.json").write_text(json.dumps({"install": ME, "credit": "x"}), encoding="utf-8")
    (folder / "sent.json").write_text(json.dumps({"log": [{"ok": True, "id": "9" * 32}, {"ok": False}]}),
                                      encoding="utf-8")
    before = {p.name: p.read_bytes() for p in folder.iterdir()}
    assert VD.me_from_collector(folder) == ({ME}, {"9" * 32})
    assert {p.name: p.read_bytes() for p in folder.iterdir()} == before
    assert VD.me_from_collector(tmp_path / "none") == (set(), set())


class _Got:
    def __init__(self, rc, out="", err=""):
        self.returncode, self.stdout, self.stderr = rc, out, err


def test_no_read_grant_is_said_in_one_line(tmp_path, monkeypatch):
    monkeypatch.setattr(VD, "aws_exe", lambda: "aws")
    said = []
    denied = "An error occurred (AccessDenied) when calling the ListObjectsV2 operation: not authorized"
    assert VD.sync(tmp_path, said.append, run=lambda *a, **k: _Got(1, err=denied)) == "denied"
    assert said == ["S3: no read access to the bucket yet (s3://azerothgps-collect/collect/): using the files already "
                    "in the cache"]
    assert VD.sync(tmp_path, said.append, run=lambda *a, **k: _Got(0)) == "ok"
    rel, st = VD.releases(said.append, run=lambda *a, **k: _Got(0, out="[]"))
    assert rel == [] and st == "ok"
    rel, st = VD.releases(said.append, run=lambda *a, **k: _Got(0, out='[{"a": 1}]\n[{"b": 2}]'))
    assert rel == [{"a": 1}, {"b": 2}]


def test_the_real_shipped_data_knows_the_guards_and_mobs():
    # (2026-12-02: hostile mobs and guards looked new when only Npcs.lua was read)
    sh = VD.Shipped(VD.ADDON_DIR / "Data")
    for nid in (2406, 2405, 2621, 3556):
        assert nid in sh.ids, nid
    # (a WoW Forever id nobody has reported: 256317 was the example until the volunteers' finds shipped it, 1.4.8)
    assert 299999 not in sh.ids and 299999 >= VD.CUSTOM_ID
    assert sh.zone(0, 528.1, 1634.6) == "Silverpine Forest"
    assert sh.why_new_npc(3556, 0, 528.1, 1634.6, None) == ""


def test_the_typed_records_read_as_volunteers_reads_them():
    text = ";".join([obj("anvil", 0, 1.5, -2.5, 3.0, "Anvil", "Town"), notable("boss", 5, 0, 1, 2, "Big"),
                     link("portal", 0, 1, 2, 1, 3, 4), flip(0, 1, 2, 3, 4), "!x,1,2", "!o,bad"])
    got = VD.unpack_typed(text)
    assert [len(got[t]) for t in "oulf"] == [1, 1, 1, 1]
    o = got["o"][0]
    assert o["kind"] == "anvil" and o["x"] == 1.5 and o["y"] == -2.5 and o["sub"] == "Town" and o["tags"] == []
    assert math.isclose(got["f"][0]["za"], 4.0) and got["f"][0]["why"] == "t"
    # (the NPC reader leaves the typed ones out)
    assert VO.unpack(text) == []


def test_a_typed_npc_record_is_an_npc_not_a_route_flip():
    # (Kooki3z 2026-12-04: "I cant imagine the route flips are legit if they are somewhere floors are not present";
    # 596 of 598 "flips" were the Collector's typed NPC records ("!n", VolunteersComm.lua's V.TYPES.n) falling
    # through to flip)
    n = {"t": "n", "id": 3246, "cont": 1, "x": -671.0, "y": -2200.7, "z": 202.2, "prec": 37, "map": 1413, "react": 4,
         "level": 12, "first": T0, "last": T0, "n": 2, "name": "Fleeting Plainstrider", "sub": None, "tags": []}
    f = {"t": "f", "cont": 1, "x": -401.0, "y": -2641.5, "z": 96.5, "map": 1413, "zb": 96.4, "za": 97.1, "why": "t",
         "first": T0, "last": T0, "n": 2, "sub": "The Crossroads", "tags": []}
    sub = {"who": "w", "npcs": [], "typed": {"n": [n], "f": [f]}}
    items = VD._items([sub], lambda *a: False)
    assert sorted((i["kind"], i["key"][0]) for i in items) == [("flip", "flip"), ("npc", "npc")]
    with pytest.raises(ValueError):
        VD._kind_of("z", {})


# ---- one row per find (2026-12-05, Kooki3z: the dashboard data is "too long, compress that"; VD.rollup) -----------
# (one row a place made 9,578 rows and 5 MB; one row per NPC id, an object or portal by kind and name, with its places
# counted, only the fields the page shows, compact JSON; the places stay in find_groups for `volunteers review`)

def _rollup_build(tmp_path, need=1):
    cache, out = tmp_path / "rc", tmp_path / "rout"
    put(cache, "2026-12-03", "a" * 32, [npc(300001, 0, 100.0, 100.0, level=20, tags=("p1",)),
                                        npc(300001, 0, 900.0, 100.0, level=22, tags=("p1",)),  # (another place)
                                        npc(300002, 0, 100.0, 900.0, tags=("p1",))], install="i" * 16)
    put(cache, "2026-12-04", "b" * 32, [npc(300001, 1, 100.0, 100.0, react=5, tags=("p2",), t=T0 + 86400)],
        install=ME)  # (Kalimdor, mine)
    before = {p: p.read_bytes() for p in cache.rglob("*.json")}
    written = VD.build(cache, out, data_dir=tmp_path / "nodata", me_installs={ME}, need=need, release_list=[],
                       log=lambda *_: None)
    assert {p: p.read_bytes() for p in cache.rglob("*.json")} == before  # (the cache is only read)
    return written, out


def _read(out, name):
    return json.loads((out / name).read_text(encoding="utf-8"))


def test_one_row_per_npc_id_with_its_places_counted(tmp_path):
    written, out = _rollup_build(tmp_path)
    f = _read(out, "new_finds.json")
    assert written["new_finds.json"] == 2 and len(f["rows"]) == 2
    one = next(r for r in f["rows"] if r["id"] == 300001)
    assert (one["places"], one["zone_count"], one["sightings"], one["reporters"]) == (3, 2, 3, 2)
    assert one["zone"] == "Eastern Kingdoms" and one["zones"] == "Eastern Kingdoms; Kalimdor"
    assert one["found_by"] == "You" and one["level"] == "20-22" and one["reaction"] == "hostile/friendly"
    assert one["custom"] and one["why_new"] == "new id" and one["first_seen"] == "2026-12-03"
    assert f["meta"]["places"] == 4 and f["meta"]["accepted"] == 2
    assert [r["id"] for r in f["rows"]] == [300001, 300002]  # (both first seen 12-03: then the most places)
    assert set(one) == {"kind", "subkind", "name", "id", "custom", "title", "why_new", "zone", "zones", "zone_count",
                        "places", "sightings", "reporters", "status", "found_by", "level", "reaction", "first_seen"}
    z = {r["zone"]: r for r in _read(out, "zones.json")["rows"]}
    assert z["Eastern Kingdoms"]["new_finds"] == 2 and z["Kalimdor"]["new_finds"] == 1  # (a find once per zone)
    for name in written:  # (compact: one line, no indent)
        text = (out / name).read_text(encoding="utf-8")
        assert text.count("\n") == 1 and '": ' not in text


def test_a_find_is_accepted_when_any_place_is(tmp_path):
    _, out = _rollup_build(tmp_path, need=2)
    assert {r["id"]: r["status"] for r in _read(out, "new_finds.json")["rows"]} == {300001: "pending",
                                                                                   300002: "pending"}
    rows = [({"id": 7, "kind": "npc", "subkind": "", "name": "A", "custom": False, "title": "", "why_new": w,
              "zone": "Z", "sightings": 1, "reporters": 1, "status": s, "found_by": "Players", "first_seen": None},
             [{"key": ("npc", 7, 0), "r": {}, "reporters": {"x"}}]) for w, s in (("new spot", "pending"),
                                                                               ("new height", "accepted"))]
    got, = VD.rollup(rows)
    assert got["status"] == "accepted" and got["why_new"] == "new spot, new height" and got["places"] == 2
