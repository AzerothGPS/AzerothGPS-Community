"""The data volunteers' finds with a shipped home since 1.4.8 (Kooki3z 2026-12-05; volunteer_homes.py), and Dalaran on
Eastern Kingdoms (the audit's gap 14). Made-up website submissions only, against a small shipped data folder, run
through `agps volunteers review` (volunteer_review.py):

- each place keyed by the level its map is on (VD.level_key): Undercity's map apart from the ruins over it; Dalaran's
  spots on Eastern Kingdoms as reported (its zone "Dalaran" by its fence in Data/FinePatches.lua);
- WoW Forever's own enemies into Data/Mobs.lua (the regular game's stay listed);
- stations on Zephras Isle into Data/CraftStations.lua;
- portals (one-way rows), dungeons' ways in and flight masters' nodes the client lacks into Data/VolunteerPlaces.lua,
  which the addon adds at load to ns.Transports, ns.Instances' entrances and ns.Pois; the planner takes a one-way
  portal from its first end only;
- the ship rule (Kooki3z's own, or 2+ outside reporters; one outside reporter waits), a second run changing nothing,
  and a player's portal never shipping."""

import json

import pytest

from azerothgps import craftstations as CS
from azerothgps import volunteer_dashboard as VD
from azerothgps import volunteer_homes as VH
from azerothgps import volunteer_review as VR
from azerothgps.mobs import lua_text as mobs_lua, read_spawns
from azerothgps.npcs import lua_text
from azerothgps.paths import ADDON_DIR
from test_addon_lua import ADDON, env, load, nav_env  # noqa: F401 (fixtures)
from test_volunteers_review_daily import CHANGELOG, ME, OTHER1, OTHER2, PINS, T0, b36, c, rec

ELWYNN, ALTERAC, STORMWIND, UNDERCITY, TIRISFAL, ISLE = 1429, 1416, 1453, 1458, 1420, 2521
DALARAN_SPOT = (303.1, 372.3)  # (a volunteer's Arcane Sentry: zone "City of Dalaran", map 1416, instance 0)
FENCE_CELL = (36, 44)  # (DALARAN_SPOT's cell: VD.FENCE_CELL yards)

MAPS = """local _, ns = ...
ns.Maps = {
  [1416] = { name = "Alterac Mountains", type = 3, parent = 1415, continent = 0, areaId = 36,
    bounds = { -366.67, -2016.67, 1500.00, 783.33 },
  },
  [1420] = { name = "Tirisfal Glades", type = 3, parent = 1415, continent = 0, areaId = 85,
    bounds = { 1000.00, -1000.00, 3500.00, 1500.00 },
  },
  [1429] = { name = "Elwynn Forest", type = 3, parent = 1415, continent = 0, areaId = 12,
    bounds = { -10000.00, -1000.00, -8000.00, 2000.00 },
  },
  [1453] = { name = "Stormwind City", type = 3, parent = 1415, continent = 0, areaId = 1519,
    bounds = { -9154.17, -14.58, -7995.83, 1722.92 },
  },
  [1458] = { name = "Undercity", type = 3, parent = 1415, continent = 0, areaId = 1497,
    bounds = { 1237.84, -86.18, 1877.95, 873.19 },
  },
  [2521] = { name = "Zephras Isle", type = 3, parent = 947, continent = 2991, areaId = 16593,
    bounds = { 1247.92, -1331.25, 4956.25, 4231.25 },
  },
}
"""
FINE = ("local _, ns = ...\nns.FinePatchBoxes = {\n}\nns.FinePatchFences = {\n"
        f'  [0] = {{ {{ id = 1001, name = "Dalaran", cells = "{FENCE_CELL[0]},{FENCE_CELL[1]},1,1|0-0" }} }},\n}}\n')
POIS = ('local _, ns = ...\nns.Pois = {\n  [0] = {\n    {1,-8832.8,478.6,"Stormwind, Elwynn",2,"A"}, '
        '{3,183.3,283.3,"Dalaran",36,279},\n  },\n}\nns.AreaSpots = {\n}\n')
INSTANCES = """local _, ns = ...
ns.CityLevels = ns.CityLevels or {}
ns.Instances = ns.Instances or {}
ns.CityLevels[22959] = { base = 2959, name = "City of Dalaran", instance = true, terrain = true }
ns.Instances[22959] = { name = "City of Dalaran", map = 2959, raid = false, terrain = true, entrances = { { 0, -97.9, 240.1 } }, bosses = { } }
ns.CityLevels[20033] = { base = 33, name = "Shadowfang Keep", instance = true }
ns.Instances[20033] = { name = "Shadowfang Keep", map = 33, raid = false,
  entrances = { { 0, -233.0, 1567.5, -228.2, 2111.4, 76.9 } },
  bosses = {
  },
}
"""


def npc(nid, x, y, z=60.0, name="Someone", react=5, cont=0, mapid=ELWYNN, zone="Elwynn Forest"):
    return rec("n", b36(nid), b36(cont), c(x), c(y), c(z), "floor", "out", b36(5), b36(mapid) if mapid else "",
               b36(react) if react else "", b36(20), b36(T0), b36(T0), "1", name, zone, "")


def obj(kind, x, y, z=55.0, name="Anvil", cont=0, mapid=ELWYNN):
    return rec("o", kind, "", b36(cont), c(x), c(y), c(z), b36(5), b36(mapid), b36(T0), b36(T0), "1", name, "")


def link(kind, c1, x1, y1, m1, c2, x2, y2, m2, name, z1=None, z2=None):
    return rec("l", kind, b36(c1), c(x1), c(y1), c(z1), b36(m1) if m1 else "", b36(c2), c(x2), c(y2), c(z2),
               b36(m2) if m2 else "", b36(T0), b36(T0), "1", name)


def flight_master(nid, node, x, y, name, cont=0, mapid=ELWYNN, sub="Goldshire"):
    return rec("u", "flight", b36(nid), b36(cont), c(x), c(y), c(40.0), b36(5), b36(mapid), b36(30), "normal",
               b36(node), b36(T0), b36(T0), "1", name, sub)


@pytest.fixture
def world(tmp_path, monkeypatch):
    # (as test_volunteers_review_daily's: the made-up spots are off the real floors, the reporters have no faction)
    monkeypatch.setattr(VR, "floor_problem", lambda *a: None)
    monkeypatch.setattr(VR, "route_problem", lambda *a: None)  # (the grids' walk: test_volunteers_route_check)
    monkeypatch.setattr(VR, "proven_side", lambda g, factions: "A")
    monkeypatch.setattr(VR, "NEW_NPCS_WAIT_FOR_INFO", False)
    addon = tmp_path / "addon"
    data = addon / "Data"
    data.mkdir(parents=True)
    npcs = {100: {"name": "Shipped Vendor", "sub": "", "svc": "v", "trainer": "", "side": "A",
                  "spawns": [(0, -9400.0, 100.0, 50.0)], "moves": False}}
    (data / "Npcs.lua").write_text(lua_text(npcs), encoding="utf-8", newline="\n")
    mobs = {"Kobold Vermin": {"id": 6, "name": "Kobold Vermin", "lo": 1, "hi": 2, "side": "B", "rank": 0,
                              "spawns": [(0, -9000.0, -100.0, 50.0)]},
            "Riverglades Lurker": {"id": 300700, "name": "Riverglades Lurker", "lo": 30, "hi": 31, "side": "B",
                                   "rank": 0, "spawns": [(0, -8500.0, -500.0, 40.0)]}}
    (data / "Mobs.lua").write_text(mobs_lua(mobs), encoding="utf-8", newline="\n")
    for name, text in (("Maps.lua", MAPS), ("Pins.lua", PINS), ("FinePatches.lua", FINE), ("Pois.lua", POIS),
                       ("Instances.lua", INSTANCES)):
        (data / name).write_text(text, encoding="utf-8", newline="\n")
    tsv = tmp_path / "stations.tsv"
    tsv.write_text("guid\tid\tname\tfocus\tmap\tposition_x\tposition_y\tposition_z\tPhaseId\tPhaseGroup\t"
                   "spawntimesecs\tev\n1\t1\tAnvil\t1\t0\t-9500\t50\t40\t0\t0\t0\t0\n", encoding="utf-8")
    vfile = tmp_path / "overrides" / "volunteer_finds.json"
    CS.write(tsv, addon, log=lambda *_: None, volunteer_file=vfile)
    log = tmp_path / "CHANGELOG.md"
    log.write_text(CHANGELOG, encoding="utf-8")
    cache = tmp_path / "dash" / "cache"
    day = cache / "2026" / "12" / "05"
    day.mkdir(parents=True)

    def submit(sid, install, records):
        (day / f"{sid}.json").write_text(json.dumps({"meta": {"install": install},
                                                     "data": "AGPSC2\n" + ";".join(records)}), encoding="utf-8")

    submit("s1", ME, [
        npc(300600, *DALARAN_SPOT, z=42.0, name="Arcane Sentinel Vex", mapid=ALTERAC, zone="City of Dalaran"),
        npc(300601, -8000.0, 300.0, name="Forever Ravager", react=2),          # WoW Forever's own enemy: ships
        npc(300601, -8003.0, 302.0, name="Forever Ravager", react=2),
        npc(300700, -8200.0, -700.0, name="Riverglades Lurker", react=1),      # a shipped one's new camp: ships
        npc(40, -8100.0, 900.0, name="Kobold Miner", react=2),                 # the regular game's: listed
        npc(300610, 1600.0, 240.0, z=-60.0, name="Deathguard Morn", mapid=UNDERCITY, zone="Undercity"),
        npc(300610, 1605.0, 245.0, z=62.0, name="Deathguard Morn", mapid=TIRISFAL, zone="Tirisfal Glades"),
        obj("fire", 2500.0, 1000.0, z=30.0, name="Cooking Fire", cont=2991, mapid=ISLE),  # Zephras Isle: ships
        link("portal", 0, 446.2, 447.7, ALTERAC, 0, -8830.0, 640.0, STORMWIND, "Skyborne Portal to Stormwind",
             z1=42.0, z2=94.0),
        link("portal", 0, -8900.0, 500.0, ELWYNN, 0, -4600.0, -900.0, None, "Portal to Ironforge"),  # a mage's
        link("instance", 2959, None, None, ALTERAC, 0, 340.0, 426.0, ALTERAC, "City of Dalaran"),   # its door
        link("instance", 0, -231.0, 1572.0, 1421, 33, None, None, None, "Shadowfang Keep"),         # known
        link("instance", 0, -5039.9, -1269.4, 1455, 2997, None, None, None, "Darkspear Islands"),   # not ours
        link("instance", 2959, None, None, None, 0, -308.0, 99.0, 1415, "City of Dalaran"),       # mid loading
        flight_master(300620, 999, -9050.0, 450.0, "Wing Tender Aldo"),        # a node the client lacks: ships
        flight_master(300621, 2, -8835.0, 480.0, "Dungar Longdrink"),          # the client's own node
    ])
    submit("s2", OTHER1, [npc(300602, -8050.0, 350.0, name="Lone Stalker", react=2)])  # one outside reporter
    filed = []

    def go(**kw):
        args = dict(addon=addon, volunteer_file=vfile, changelog_file=log, tsv=tsv, need=1, me_installs={ME},
                    file_issues=False, filer=lambda *a, **k: [], today="2026-12-05", log=lambda *_: None)
        args.update(kw)
        return VR.review(cache, tmp_path / "summary.md", **args)

    return {"go": go, "addon": addon, "data": data, "vfile": vfile, "hfile": vfile.parent / "volunteer_homes.json",
            "log": log, "cache": cache, "tmp": tmp_path, "filed": filed, "submit": submit}


def _finds(res, **match):
    return [d for d in res["finds"] if all(d["row"].get(k) == v for k, v in match.items())]


def _one(res, **match):
    got = _finds(res, **match)
    assert len(got) == 1, (match, [(d["row"].get("name"), d["cat"], d["why"]) for d in got])
    return got[0]


# ---- Dalaran and the maps' levels ------------------------------------------------------------------------------------

def test_level_key():
    assert VD.level_key(0, UNDERCITY) == 10001
    assert VD.level_key(0, ALTERAC) == 0  # (Dalaran: Eastern Kingdoms, as reported)
    assert VD.level_key(0, None) == 0 and VD.level_key(2959, ALTERAC) == 2959 and VD.level_key(2991, ISLE) == 2991


def test_dalaran_zone_from_the_shipped_fence():
    """The shipped Data/FinePatches.lua's Dalaran fence names the city's spots; outside it, Data/Zones.lua's zone."""
    from azerothgps.finepatch import fence_cells_of

    sh = VD.Shipped(ADDON_DIR / "Data")
    assert sh.towns and sh.towns[0][2] == "Dalaran"
    text = (ADDON_DIR / "Data" / "FinePatches.lua").read_text(encoding="utf-8")
    cells = text.split('name = "Dalaran", cells = "', 1)[1].split('"', 1)[0]
    assert VD.fence_cells(cells) == fence_cells_of(cells)
    assert sh.zone(0, *DALARAN_SPOT) == "Dalaran"
    assert sh.zone(0, 438.8, 444.2) == "Dalaran"  # (the Sky Enclave)
    assert sh.zone(0, -593.8, 399.0) != "Dalaran"  # (a bear in Hillsbrad)
    assert sh.zone(0, 610.7, -1722.8) == "Alterac Mountains"


def test_dalaran_find_ships_on_eastern_kingdoms_at_its_reported_spot(world):
    res = world["go"]()
    d = _one(res, id=300600)
    assert d["cat"] == "ship_npc" and d["payload"]["spawn"] == [0, *DALARAN_SPOT, 42.0]
    assert d["row"]["zone"] == "Dalaran"
    assert "Dalaran /" in res["text"] or "Dalaran (" in res["text"]


def test_undercity_and_the_ruins_over_it_are_two_places(world):
    res = world["go"]()
    got = sorted((d["payload"]["spawn"][0], d["payload"]["spawn"][3]) for d in _finds(res, id=300610))
    assert got == [(0, 62.0), (10001, -60.0)]


# ---- enemies ---------------------------------------------------------------------------------------------------------

def test_forever_enemies_ship_into_mobs_lua(world):
    res = world["go"]()
    assert _one(res, id=300601)["cat"] == "ship_mob"
    assert _one(res, id=300700)["cat"] == "ship_mob" and not _one(res, id=300700)["payload"]["new_id"]
    assert _one(res, id=40)["cat"] == "listed"  # (the dump's mobs: Data/Mobs.lua's camps)
    lone = _one(res, id=300602)
    assert lone["cat"] == "held" and "only one outside reporter" in lone["why"]
    lines = {ln.split("|")[0]: ln.split("|") for ln in
             (world["data"] / "Mobs.lua").read_text(encoding="utf-8").split("[==[\n")[1].split("]==]")[0].split("\n")
             if ln}
    assert lines["300601"][1:6] == ["Forever Ravager", "20", "20", "B", "0"]
    assert read_spawns(lines["300601"][6]) == [(0, -8002, 301, 60)]  # (two sightings 4 yd apart: one camp)
    assert sorted(read_spawns(lines["300700"][6])) == [(0, -8500, -500, 40), (0, -8200, -700, 60)]
    assert "300602" not in lines and "40" not in lines and lines["6"][1] == "Kobold Vermin"
    homes = json.loads(world["hfile"].read_text(encoding="utf-8"))
    assert set(homes["mobs"]) == {"300601", "300700"}
    sec = world["log"].read_text(encoding="utf-8").split("## 1.4.6")[0]
    assert ("- Data volunteers found 2 more enemies for the search, 1 portal, 1 dungeon way in and 1 flight master."
            in sec)


def test_new_enemies_get_their_roam_too(world, monkeypatch):
    # (Data/NpcRoam.lua lists the ids Npcs.lua and Mobs.lua ship: a run that only adds enemies rewrites it too, else
    # test_volunteer_roam_146 goes red on the data PR, #1124)
    from azerothgps import npc_roam as NR
    monkeypatch.setattr(NR, "read_snapshot", lambda *a, **k: {300601: 25.0, 6: 10.0})
    monkeypatch.setattr(VR, "write_npcs", lambda *a: False)  # (the NPC finds wait, as on 2026-12-05)
    res = world["go"]()
    assert "addon/AzerothGPS/Data/Npcs.lua" not in res["changed"]  # (a homes-only run)
    assert "addon/AzerothGPS/Data/NpcRoam.lua" in res["changed"]
    roam = (world["data"] / "NpcRoam.lua").read_text(encoding="utf-8")
    assert roam == NR.lua_text(NR.read_snapshot(), NR.shipped_ids(world["addon"]))
    assert "\n25:300601\n" in roam
    assert "addon/AzerothGPS/Data/NpcRoam.lua" not in world["go"]()["changed"]  # (a second run changes nothing)


def test_approving_a_held_enemy_ships_it(world):
    res = world["go"]()
    key = _one(res, id=300602)["key"]
    res = world["go"](approve=[key])
    assert _one(res, id=300602)["cat"] == "ship_mob"
    assert "|Lone Stalker|" in (world["data"] / "Mobs.lua").read_text(encoding="utf-8")


# ---- stations, portals, ways in, flight masters ------------------------------------------------------------------------

def test_station_on_zephras_isle_ships(world):
    res = world["go"]()
    d = [d for d in res["finds"] if d["row"].get("subkind") == "fire"]
    assert len(d) == 1 and d[0]["cat"] == "ship_station"
    assert '[2991] = "c,' in (world["data"] / "CraftStations.lua").read_text(encoding="utf-8")


def test_portals_ways_in_and_flight_masters(world):
    res = world["go"]()
    sky = _one(res, name="Skyborne Portal to Stormwind")
    assert sky["cat"] == "ship_portal"
    p = sky["payload"]
    assert (p["c1"], p["x1"], p["y1"], p["c2"], p["x2"], p["y2"]) == (0, 446.2, 447.7, 0, -8830.0, 640.0)
    assert (p["from"], p["to"]) == ("Alterac Mountains", "Stormwind City")  # (no Data/Zones.lua here: the maps')
    mage = _one(res, name="Portal to Ironforge")
    assert mage["cat"] == "listed" and "player's portal" in mage["why"][0]

    door = [d for d in _finds(res, name="City of Dalaran") if d["cat"] != "listed"]
    assert len(door) == 1
    door = door[0]
    assert door["cat"] == "ship_entrance" and door["payload"]["map"] == 2959
    assert (door["payload"]["cont"], door["payload"]["x"], door["payload"]["y"]) == (0, 340.0, 426.0)
    assert _one(res, name="Shadowfang Keep")["why"] == ["a dungeon's known way in"]
    assert "battleground" in _one(res, name="Darkspear Islands")["why"][0]  # (1.4.13: never a new dungeon)

    fm = [d for d in res["finds"] if d["ident"][0] == "flight"]
    assert [(d["ident"][1], d["cat"]) for d in fm] == [(999, "ship_flight")]  # (node 2 is the client's)

    text = (world["data"] / VH.PLACES_FILE).read_text(encoding="utf-8")
    assert "Skyborne" in text and "oneway = true" in text and "Portal to Ironforge" not in text
    assert "[22959] = { { 0, 340.0, 426.0 } }" in text
    assert '{1,-9050.0,450.0,"Goldshire, Elwynn Forest",999,""}' in text
    assert "Shipped:" not in res["text"] and "portal \"Skyborne Portal to Stormwind\"" in res["text"]


def test_second_run_changes_nothing(world):
    world["go"]()
    files = [world["data"] / n for n in ("Npcs.lua", "Mobs.lua", "CraftStations.lua", VH.PLACES_FILE)] + \
        [world["vfile"], world["hfile"], world["log"]]
    before = {str(p): p.read_bytes() for p in files}
    res = world["go"]()
    assert {str(p): p.read_bytes() for p in files} == before
    assert res["changed"] == []


def test_homes_file_is_stable(tmp_path):
    doc = VH.load(tmp_path / "none.json")
    doc["mobs"]["300601"] = {"name": "X", "lo": 1, "hi": 2, "rank": 0, "spawns": [[0, 2.0, 1.0, 0.0], [0, 1.0, 1.0, 0.0]]}
    doc["flights"]["999"] = {"name": "A, B", "npc": 1, "cont": 0, "x": 1.0, "y": 2.0, "z": None, "side": ""}
    VH.save(doc, tmp_path / "h.json")
    again = VH.load(tmp_path / "h.json")
    VH.save(again, tmp_path / "h2.json")
    assert (tmp_path / "h.json").read_bytes() == (tmp_path / "h2.json").read_bytes()
    assert again["mobs"]["300601"]["spawns"][0] == [0, 1.0, 1.0, 0.0]


def test_the_shipped_places_file_is_the_generators():
    """Data/VolunteerPlaces.lua is overrides/volunteer_homes.json's (a hand edit or a stale file fails here), and the toc
    loads it after the data it adds to."""
    text = (ADDON_DIR / "Data" / VH.PLACES_FILE).read_text(encoding="utf-8")
    assert text == VH.places_lua(VH.load())
    toc = (ADDON_DIR / "AzerothGPS.toc").read_text(encoding="utf-8").split()
    at = toc.index("Data\\VolunteerPlaces.lua")
    assert all(toc.index(f"Data\\{n}") < at for n in ("Pois.lua", "Transports.lua", "Instances.lua"))


# ---- in the addon -------------------------------------------------------------------------------------------------------

SKY = {"name": "Test Portal to Orgrimmar", "c1": 0, "x1": 1600.0, "y1": 240.0, "z1": None, "c2": 1, "x2": 1600.0,
       "y2": -4380.0, "z2": None, "from": "Undercity", "to": "Orgrimmar"}


def _run(lua, ns, text):
    lua.eval("function(src) return assert(load(src, '@VolunteerPlaces.lua')) end")(text)("AzerothGPS", ns)


def test_places_load_into_the_addon_s_data(env):
    lua, ns = env
    load(lua, ns, "Data/Pois.lua", "Data/Transports.lua")
    ns.Instances = lua.eval("{ [22959] = { entrances = { { 0, -97.9, 240.1 } } } }")
    n_rows, n_pois = len(ns.Transports), len(ns.Pois[0])
    doc = {"mobs": {}, "portals": [SKY], "entrances": {"2959": [[0, 340.0, 426.0], [0, -90.0, 245.0]]},
           "flights": {"999": {"name": "A, B", "npc": 1, "cont": 0, "x": 1.0, "y": 2.0, "z": None, "side": ""},
                       "2": {"name": "Stormwind", "npc": 2, "cont": 0, "x": 1.0, "y": 2.0, "z": None, "side": "A"}}}
    _run(lua, ns, VH.places_lua(doc))
    assert len(ns.Transports) == n_rows + 1
    t = ns.Transports[n_rows + 1]
    assert t[8] == "teleporter" and t.oneway and t[10] == "Orgrimmar"
    e = ns.Instances[22959].entrances
    assert len(e) == 2 and (e[2][1], e[2][2], e[2][3]) == (0, 340.0, 426.0)  # (the one 8 yd off the known: not added)
    assert len(ns.Pois[0]) == n_pois + 1 and ns.Pois[0][n_pois + 1][5] == 999  # (node 2 is there already)


def test_the_planner_takes_a_one_way_portal_from_its_first_end_only(nav_env):
    lua, ns = nav_env
    _run(lua, ns, VH.places_lua({"mobs": {}, "portals": [SKY], "entrances": {}, "flights": {}}))
    N = ns.Nav
    N.SetDestination(1650.0, -4400.0, 1, "Orgrimmar")
    legs, _ = N.Plan(0, 1600.0, 240.0, 7.0)
    rides = [legs[i].ride for i in range(1, len(legs) + 1) if legs[i].ride]
    assert [r[8] for r in rides] == ["teleporter"]  # (Undercity to Orgrimmar: through it)
    N.SetDestination(1650.0, 260.0, 0, "Undercity")
    legs, _ = N.Plan(1, 1600.0, -4380.0, 7.0)
    rides = [legs[i].ride for i in range(1, len(legs) + 1) if legs[i].ride]
    assert rides and all(r[8] != "teleporter" for r in rides)  # (back: never through it the wrong way)


def test_a_marked_enemy_camp_is_listed_not_shipped_till_approved(world):
    """1.4.13: mark_failed_checks holds an enemy's camp too, not only an NPC's spot. The 2026-12-11..14 daily PRs went
    red on CI (test_nogo_areas, test_enemy_territory: routes bent round newly shipped enemies) with no way to hold the
    enemy finds back, so each day's PR carried them again, stayed red and never merged."""
    d0 = _one(world["go"](dry_run=True), id=300601)  # (nothing written: the camp isn't in Mobs.lua yet)
    why = "test_nogo_areas: the route bends round its camp"
    st = world["cache"].parent / VR.STATE_FILE
    st.write_text(json.dumps({"finds": {d0["key"]: {"ident": d0["ident"], "cont": d0["cont"], "x": d0["row"]["x"],
                                                    "y": d0["row"]["y"], "name": "Forever Ravager", "kind": "npc",
                                                    "status": "ship_mob", "why": [], "first": "2026-12-05",
                                                    "last": "2026-12-05"}}, "flips": {}}), encoding="utf-8")
    assert VR.mark_failed_checks(world["cache"].parent, {d0["key"]: why}) == []
    res = world["go"]()
    d = _one(res, id=300601)
    assert d["cat"] == "listed" and d["why"] == [why], d
    assert "Forever Ravager" not in (world["data"] / "Mobs.lua").read_text(encoding="utf-8")
    assert _one(res, id=300700)["cat"] == "ship_mob"  # (another enemy's camp: not held)
