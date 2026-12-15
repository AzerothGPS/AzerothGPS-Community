"""1.4.13 (Kooki3z 2026-12-14, a Collector: "i just went into the drowned city instance myself and reloaded, make sure
that was tracked"). It wasn't: no link in his saved store, none in the Collector app's uploads.

What the client reports there (its Map.db2 row, decrypted with the key the game's hotfix cache holds: The Drowned City
is map 2970, InstanceType 1, a dungeon; its door under the water of the Vile Reef in Stranglethorn Vale): IsInInstance
true, "party"; GetInstanceInfo "The Drowned City", "party", ..., 2970; UnitPosition nothing. With just that, the door
was noted. It was lost two ways the addon's own rules made, the checks marked so failed before the fix:

- any spell of the player's cast within SELF_CAST_S of the door was taken for their own teleport (a druid's Aquatic
  Form on the swim in, a heal on the way: his character is a druid, swimming there);
- a look between maps (the spot gone, the game not in the dungeon yet) forgot the last spot outside, so the first look
  inside had nothing to link from.

Now only a teleport cast counts, a look with no spot keeps the last one, and a door into any map of its own counts
(a dungeon, a map whose spot the game hides, another map than the continents'), never a boat's, a zeppelin's or a
skycutter's crossing, nor a battleground's queue.

And the review ships such a door: a dungeon our data doesn't have becomes one of its own in Data/VolunteerPlaces.lua
(its map only, its way in, named as the game named it to the volunteer), under the same ship rule as every find
(Kooki3z's own or 2+ outside reporters ship; one outside reporter waits); the addon takes it in as a dungeon the
search, the map's icons and a route reach."""

import pytest

from azerothgps import volunteer_homes as VH
from test_volunteer_homes_148 import ELWYNN, _finds, _one, link, world  # noqa: F401 (fixture)
from test_volunteers_review_daily import ME, OTHER1, OTHER2

pytest.importorskip("lupa.lua51")

DOOR = (-12345.0, 840.0)  # (in the Vile Reef's water, Stranglethorn Vale: where the swim in ended)
DROWNED = '"The Drowned City", "party", 1, "Normal", 5, 0, false, 2970, 0, nil'
OUTSIDE = '"Eastern Kingdoms", "none", 0, "", 0, 0, false, 0, 0, nil'


def _fresh():
    """A client as the `game` fixture's, a Collector."""
    from azerothgps.gameharness import start
    lua, ns = start()
    ns.settings.gps.volunteerRole = "collector"
    ns.Volunteers.Refresh()
    lua.execute(f"""
      AzerothGPS_Collected = nil
      AGPS_SPELLS = {{}}
      C_Spell = {{ GetSpellInfo = function(id) return AGPS_SPELLS[id] end }}
      IsSpellKnown = function(id) return AGPS_SPELLS[id] ~= nil end
      IsSwimming = function() return true end
      IsInInstance = function() return false, "none" end
      GetInstanceInfo = function() return {OUTSIDE} end
    """)
    return lua, ns


@pytest.fixture()
def game():
    lua, ns = _fresh()
    yield lua, ns
    ns.settings.gps.volunteerRole = "none"
    ns.Volunteers.Refresh()


def _swim_to_the_door(lua, ns, t0=100, n=10):
    """The swim up to the door, a look a second."""
    for i in range(n):
        t = t0 + i
        lua.execute(f"AGPS_POS = {{ {DOOR[0] - 2 * (n - i)}, {DOOR[1]}, 0 }}; AGPS_T = {t}")
        ns.Volunteers.LinkSample(t)
    return t0 + n - 1


def _inside(lua, info=DROWNED, inst='true, "party"'):
    lua.execute(f"""IsInInstance = function() return {inst} end
      GetInstanceInfo = function() return {info} end
      UnitPosition = function() return nil end""")


def _links(lua):
    t = lua.eval("AzerothGPS_Collected")
    if t is None or t.links is None:
        return []
    return [t.links[k] for k in t.links.keys()]


def _cast(lua, ns, sid, t, name, ms=0):
    lua.execute(f'AGPS_SPELLS[{sid}] = {{ name = "{name}", castTime = {ms} }}; AGPS_T = {t}')
    ns.Volunteers.OnCast(sid)


# ---- the addon: noting the door -------------------------------------------------------------------------------------

def test_the_drowned_city_as_the_client_reports_it_is_a_door(game):
    lua, ns = game
    t = _swim_to_the_door(lua, ns)
    _inside(lua)
    lua.execute(f"AGPS_T = {t + 4}")
    got = ns.Volunteers.LinkSample(t + 4)
    assert got is not None and str(got.kind) == "instance" and str(got.name) == "The Drowned City"
    assert (got.c1, got.c2, got.x2) == (0, 2970, None) and abs(got.x1 - (DOOR[0] - 2)) < 0.1


def test_a_spell_of_the_players_own_on_the_way_in_is_no_teleport(game):
    """(failed before: Aquatic Form, a known spell, 5 s before the door was read as the druid's own teleport)"""
    lua, ns = game
    t = _swim_to_the_door(lua, ns)
    _cast(lua, ns, 1066, t - 4, "Aquatic Form")
    _cast(lua, ns, 5185, t - 1, "Healing Touch", 3000)
    _inside(lua)
    lua.execute(f"AGPS_T = {t + 4}")
    got = ns.Volunteers.LinkSample(t + 4)
    assert got is not None and str(got.name) == "The Drowned City"


def test_a_look_between_maps_keeps_the_last_spot_outside(game):
    """(failed before: the look with no spot, not yet in the dungeon, forgot the spot outside: no link)"""
    lua, ns = game
    t = _swim_to_the_door(lua, ns)
    lua.execute("UnitPosition = function() return nil end")  # (the loading screen's: still "none", map 0)
    lua.execute(f"AGPS_T = {t + 1}")
    assert ns.Volunteers.LinkSample(t + 1) is None
    assert ns.Volunteers.lastSpot is not None and ns.Volunteers.lastSpot.cont == 0
    _inside(lua)
    lua.execute(f"AGPS_T = {t + 6}")
    got = ns.Volunteers.LinkSample(t + 6)
    assert got is not None and got.c2 == 2970 and got.x1 is not None


def test_a_spot_kept_too_long_is_let_go(game):
    lua, ns = game
    t = _swim_to_the_door(lua, ns)
    lua.execute("UnitPosition = function() return nil end")
    gap = t + ns.Volunteers.LINK_GAP + 5
    lua.execute(f"AGPS_T = {gap}")
    assert ns.Volunteers.LinkSample(gap) is None and ns.Volunteers.lastSpot is None


def test_the_players_own_teleport_is_still_theirs(game):
    lua, ns = game
    for sid, name, ms in ((8690, "Hearthstone", 10000), (3561, "Teleport: Stormwind", 10000),
                          (900001, "Recall to the Isle", 0), (900002, "Mystic Gateway", 6000)):
        lua.execute("AzerothGPS_Collected = nil; IsInInstance = function() return false, 'none' end; "
                    f"GetInstanceInfo = function() return {OUTSIDE} end")
        ns.Volunteers.lastSpot = None
        t = _swim_to_the_door(lua, ns)
        _cast(lua, ns, sid, t - 2, name, ms)
        _inside(lua)
        lua.execute(f"AGPS_T = {t + 4}")
        assert ns.Volunteers.LinkSample(t + 4) is None, name
        assert ns.Volunteers.TeleportCast(sid), name
    assert not ns.Volunteers.TeleportCast(1066)  # (Aquatic Form: instant, not a teleport's name)


def test_the_cast_event_reaches_it(game):
    """The game's UNIT_SPELLCAST_SUCCEEDED (unit, cast GUID, spell id) through the events frame: a heal no teleport."""
    lua, ns = game
    t = _swim_to_the_door(lua, ns)
    lua.execute(f'AGPS_SPELLS[774] = {{ name = "Rejuvenation", castTime = 0 }}; AGPS_T = {t}')
    before = ns.Volunteers.selfCastAt
    ns.Volunteers.OnCast(774)
    assert ns.Volunteers.selfCastAt == before
    lua.execute(f'AGPS_SPELLS[8690] = {{ name = "Hearthstone", castTime = 10000 }}')
    ns.Volunteers.OnCast(8690)
    assert ns.Volunteers.selfCastAt == t


def test_a_hidden_map_of_its_own_outside_any_instance_is_a_door(game):
    """A map whose spot the game hides though IsInInstance says no (its own id from GetInstanceInfo)."""
    lua, ns = game
    t = _swim_to_the_door(lua, ns)
    _inside(lua, info='"Sunken Grotto", "none", 0, "", 0, 0, false, 3333, 0, nil', inst='false, "none"')
    lua.execute(f"AGPS_T = {t + 3}")
    got = ns.Volunteers.LinkSample(t + 3)
    assert got is not None and got.c2 == 3333 and str(got.name) == "Sunken Grotto"
    # (and out again: its door from the inside, to the spot outside)
    lua.execute(f"""IsInInstance = function() return false, "none" end
      GetInstanceInfo = function() return {OUTSIDE} end
      UnitPosition = function() return {DOOR[0]}, {DOOR[1]}, 0, 0 end; AGPS_T = {t + 60}""")
    back = ns.Volunteers.LinkSample(t + 60)
    assert back is not None and back.c1 == 3333 and back.c2 == 0 and str(back.name) == "Sunken Grotto"


def test_a_map_of_its_own_with_its_spot_shown_is_a_door(game):
    lua, ns = game
    t = _swim_to_the_door(lua, ns)
    lua.execute(f"""UnitPosition = function() return 4500, -2000, 0, 2995 end
      GetInstanceInfo = function() return "Hyjal Crater", "none", 0, "", 0, 0, false, 2995, 0, nil end
      AGPS_T = {t + 3}""")
    got = ns.Volunteers.LinkSample(t + 3)
    assert got is not None and str(got.kind) == "instance" and got.c2 == 2995 and got.x2 == 4500
    assert str(got.name) == "Hyjal Crater"


def test_boats_skycutters_and_queues_are_no_doors(game):
    lua, ns = game
    V = ns.Volunteers
    # a boat: Eastern Kingdoms to Kalimdor, no portal seen
    t = _swim_to_the_door(lua, ns)
    lua.execute(f"UnitPosition = function() return -1000, -3700, 0, 1 end; AGPS_T = {t + 20}")
    assert V.LinkSample(t + 20) is None
    # a skycutter: Kalimdor to its own map to Zephras Isle
    lua.execute(f"UnitPosition = function() return 10, 10, 0, 3218 end; AGPS_T = {t + 21}")
    assert V.LinkSample(t + 21) is None
    lua.execute(f"UnitPosition = function() return 2500, 1000, 0, 2991 end; AGPS_T = {t + 40}")
    assert V.LinkSample(t + 40) is None
    # a battleground's queue
    lua.execute(f"UnitPosition = function() return -1000, -3700, 0, 1 end; AGPS_T = {t + 100}")
    V.LinkSample(t + 100)
    _inside(lua, info='"Warsong Gulch", "pvp", 0, "", 10, 0, false, 489, 10, nil', inst='true, "pvp"')
    lua.execute(f"AGPS_T = {t + 110}")
    assert V.LinkSample(t + 110) is None
    assert _links(lua) == []


def test_the_dungeon_finder_is_still_no_door(game):
    lua, ns = game
    t = _swim_to_the_door(lua, ns)
    lua.execute("IsInLFGDungeon = function() return true end")
    _inside(lua)
    lua.execute(f"AGPS_T = {t + 4}")
    assert ns.Volunteers.LinkSample(t + 4) is None


# ---- the review: shipping it ------------------------------------------------------------------------------------------

def _door(name="The Drowned City", mapid=2970, x=-9300.0, y=200.0):
    return link("instance", 0, x, y, ELWYNN, mapid, None, None, None, name)


def test_kooki3z_s_own_door_to_a_dungeon_our_data_lacks_ships_as_one_of_its_own(world):
    world["submit"]("s9", ME, [_door()])
    res = world["go"]()
    d = _one(res, name="The Drowned City")
    assert d["cat"] == "ship_entrance", d["why"]
    p = d["payload"]
    assert (p["map"], p["new"], p["cont"], p["x"], p["y"]) == (2970, True, 0, -9300.0, 200.0)
    doc = VH.load(world["hfile"])
    assert doc["dungeons"] == {"2970": {"name": "The Drowned City"}}
    assert doc["entrances"]["2970"] == [[0, -9300.0, 200.0]]
    text = (world["data"] / VH.PLACES_FILE).read_text(encoding="utf-8")
    assert '[22970] = { map = 2970, name = "The Drowned City" },' in text
    assert "[22970] = { { 0, -9300.0, 200.0 } }" in text
    assert "a dungeon new to the data" in res["text"]
    # (a second run: nothing more)
    before = (world["data"] / VH.PLACES_FILE).read_bytes(), world["hfile"].read_bytes()
    again = world["go"]()
    assert ((world["data"] / VH.PLACES_FILE).read_bytes(), world["hfile"].read_bytes()) == before
    assert "overrides/volunteer_homes.json" not in again["changed"]


def test_one_outside_reporter_waits_two_ship(world):
    world["submit"]("s9", OTHER1, [_door("Blackmaw Hold", 2974, -9000.0, 600.0)])
    held = _one(world["go"](), name="Blackmaw Hold")
    assert held["cat"] == "held" and "only one outside reporter" in held["why"]
    world["submit"]("s10", OTHER2, [_door("Blackmaw Hold", 2974, -9004.0, 603.0)])
    d = _one(world["go"](), name="Blackmaw Hold")
    assert d["cat"] == "ship_entrance" and d["payload"]["new"]
    assert VH.load(world["hfile"])["dungeons"]["2974"] == {"name": "Blackmaw Hold"}


def test_battlegrounds_and_the_tram_never_become_dungeons(world):
    (world["data"] / "Transit.lua").write_text(
        'local _, ns = ...\nns.Instances[20369] = { name = "Deeprun Tram", map = 369, raid = false, transit = true, '
        'entrances = {}, bosses = {} }\n', encoding="utf-8")
    world["submit"]("s9", ME, [_door("Warsong Gulch", 489), _door("Deeprun Tram", 369, -8350.0, 640.0)])
    res = world["go"]()
    assert _one(res, name="Warsong Gulch")["cat"] == "listed"
    assert "battleground" in _one(res, name="Warsong Gulch")["why"][0]
    assert "between places" in _one(res, name="Deeprun Tram")["why"][0]
    assert "Darkspear" not in (world["data"] / VH.PLACES_FILE).read_text(encoding="utf-8")
    assert "battleground" in _one(res, name="Darkspear Islands")["why"][0]


# ---- the addon: taking the shipped dungeon in -----------------------------------------------------------------------

def test_the_shipped_dungeon_is_a_dungeon_the_addon_routes_to():
    from azerothgps.gameharness import start
    from test_flight_info_no_route import _tick
    doc = VH.load(None)
    doc["dungeons"] = {"2970": {"name": "The Drowned City"}}
    doc["entrances"] = dict(doc["entrances"], **{"2970": [[0, DOOR[0], DOOR[1]]]})
    pre = "AGPS_ST = 50000; GetServerTime = function() return AGPS_ST end\n"
    lua, ns = start(replace={"Data/VolunteerPlaces.lua": VH.places_lua(doc)}, saved=pre)
    info = ns.Instances[22970]
    assert info is not None and info.name == "The Drowned City" and info.volunteer
    assert ns.CityLevels[22970].instance and ns.Nav.IsInstanceLevel(22970)
    e = info.entrances[1]
    assert (e[1], e[2], e[3]) == (0, DOOR[0], DOOR[1])
    icons = [i for i in ns.GPS.InstanceEntrances(0).values() if i.level == 22970]
    assert len(icons) == 1 and icons[0].name == "The Drowned City"
    assert ns.Layers.InstanceNamed("The Drowned City") == 22970
    way = ns.GPS.InstanceStopEntrance(22970, 0, 0, 0, DOOR[0] + 300, DOOR[1])
    assert way is not None and (way.cont, way.x, way.y) == (0, DOOR[0], DOOR[1])
    # (the shipped data's own dungeon wins over a volunteer's of the same map)
    assert ns.Instances[20036].name == "Deadmines" and not ns.Instances[20036].volunteer
    # in it: the dungeon is known, the frame goes on
    st = ns.settings.gps
    st.shown, st.minimized = True, None
    ns.GPS.ApplySettings()
    lua.execute(f"AGPS_POS = {{ {DOOR[0] - 40}, {DOOR[1]}, 0 }}; AGPS_T = 1000")
    _tick(lua, ns, 4)
    lua.execute(f"""IsInInstance = function() return true, "party" end
      GetInstanceInfo = function() return {DROWNED} end
      UnitPosition = function() return nil end""")
    ns.GPS.DungeonEntered()
    assert ns.Nav.CurrentInstance() == 22970
    _tick(lua, ns, 6)


def test_an_underwater_door_is_noted(game):
    """Kooki3z 2026-12-14: the door is under the Vile Reef's water. Each look on the swim down: the spot (UnitPosition
    gives it under water as on land), swimming and under the surface, the height the sea bed's, not away, not the
    dungeon finder's; the loading screen's look with no spot; then the dungeon. Aquatic Form cast on the dive."""
    lua, ns = game
    V = ns.Volunteers
    lua.execute("""IsSubmerged = function() return true end
      AGPS_NS.Nav.Swimming = function() return true end
      AGPS_NS.Nav.Indoors = function() return false end
      AGPS_SEABED = -32.5
      AGPS_NS.Volunteers.HeightHere = function() return AGPS_SEABED, "ground" end""")
    t = _swim_to_the_door(lua, ns)
    w = V.lastSpot
    assert w is not None and w.cont == 0 and w.z == -32.5 and not w.away and not w.lfg and not w.inst
    _cast(lua, ns, 1066, t - 1, "Aquatic Form")
    lua.execute("UnitPosition = function() return nil end")
    lua.execute(f"AGPS_T = {t + 1}")
    assert V.LinkSample(t + 1) is None and V.lastSpot.z == -32.5
    _inside(lua)
    lua.execute(f"AGPS_T = {t + 5}")
    got = V.LinkSample(t + 5)
    assert got is not None and str(got.name) == "The Drowned City" and got.c2 == 2970
    assert got.z1 == -32.5 and abs(got.x1 - (DOOR[0] - 2)) < 0.1  # (the door's spot and depth, the sea bed's)


# ---- every volunteer, raids too (Kooki3z 2026-12-14: "make sure to have the dungeon/raid entrance fix work for any
# volunteer") ---------------------------------------------------------------------------------------------------------
# The roles: Collector, Scanner (the default: a role never set is one) and Neither (nothing noted). A Scanner's door
# goes to a Collector in game as a typed "l" record and on from there with the Collector's upload; a Collector's own
# goes with its upload. The review takes both alike: a link is a link, whoever's file it came in.

HYJAL = '"Hyjal Summit", "raid", 14, "Normal", 30, 0, false, 2981, 0, nil'
GATE = (-9300.0, 200.0)  # (a made-up door in Elwynn Forest: the `world` fixture's map)


def _walk_in(lua, ns, at=GATE, info=HYJAL, inst='true, "raid"', t0=100):
    """A walk up to a door at `at` (Elwynn's map) and through it; the link noted, or None."""
    lua.execute("C_Map = C_Map or {}; C_Map.GetBestMapForUnit = function() return 1429 end")
    for i in range(6):
        lua.execute(f"AGPS_POS = {{ {at[0] - 2 * (6 - i)}, {at[1]}, 0 }}; AGPS_T = {t0 + i}")
        ns.Volunteers.LinkSample(t0 + i)
    _inside(lua, info, inst)
    lua.execute(f"AGPS_T = {t0 + 8}")
    return ns.Volunteers.LinkSample(t0 + 8)


def _comm(lua, name):
    lua.execute(f"""AGPS_SENT = {{}}
      AGPS_NS.Import.io.send = function(prefix, msg, channel, target)
        AGPS_SENT[#AGPS_SENT + 1] = msg
        return 0
      end
      C_Timer.After = function(_, fn) fn() end
      UnitName = function(u) if u == "player" then return "{name}" end end
      GetNormalizedRealmName = function() return "Realm" end
      InCombatLockdown = function() return false end
      UnitIsAFK = function() return false end""")


def _upload(world, sid, install, text):
    """A Collector's upload as the website stores it (the addon's export: what the Collector app sends)."""
    import json
    day = world["cache"] / "2026" / "12" / "02"
    day.mkdir(parents=True, exist_ok=True)
    (day / f"{sid}.json").write_text(json.dumps({"meta": {"install": install}, "data": str(text)}), encoding="utf-8")


def _out(lua, t):
    """Out of the raid again, back by its door."""
    lua.execute(f"""IsInInstance = function() return false, "none" end
      GetInstanceInfo = function() return {OUTSIDE} end
      UnitPosition = function() return AGPS_POS[1], AGPS_POS[2], 0, AGPS_POS[3] end
      AGPS_POS = {{ {GATE[0] - 2}, {GATE[1]}, 0 }}; AGPS_T = {t}""")


@pytest.mark.parametrize("role", ["collector", "scanner", None])
def test_every_volunteer_notes_a_raids_door_as_a_raids(game, role):
    lua, ns = game
    ns.settings.gps.volunteerRole = role  # (None: never set, a Scanner)
    ns.Volunteers.Refresh()
    got = _walk_in(lua, ns)
    assert got is not None and str(got.kind) == "raid" and got.c2 == 2981 and str(got.name) == "Hyjal Summit"
    assert [str(r.kind) for r in _links(lua)] == ["raid"]
    # (and out again: the raid's door from inside, kind "raid" too)
    _out(lua, 130)
    out = ns.Volunteers.LinkSample(130)
    assert out is not None and str(out.kind) == "raid" and out.c1 == 2981


def test_neither_notes_nothing(game):
    lua, ns = game
    ns.settings.gps.volunteerRole = "none"
    ns.Volunteers.Refresh()
    _walk_in(lua, ns)
    assert _links(lua) == []


@pytest.mark.parametrize("info,inst,kind", [
    (DROWNED, 'true, "party"', "instance"),
    ('"Tol Barad Peninsula", "scenario", 0, "", 5, 0, false, 3300, 0, nil', 'true, "scenario"', "instance"),
    ('"Fungal Folly", "delve", 0, "", 5, 0, false, 3301, 0, nil', 'true, "delve"', "instance"),
    ('"Warsong Gulch", "pvp", 0, "", 10, 0, false, 489, 0, nil', 'true, "pvp"', None),
    ('"Nagrand Arena", "arena", 0, "", 2, 0, false, 559, 0, nil', 'true, "arena"', None),
])
def test_dungeons_scenarios_and_delves_are_doors_queues_are_not(game, info, inst, kind):
    """WoW Forever's client has dungeons, raids and battlegrounds (Map.db2's instance types 1, 2, 3); a scenario's or
    a delve's map, should one come, is a door's as a dungeon's."""
    lua, ns = game
    got = _walk_in(lua, ns, info=info, inst=inst)
    assert (str(got.kind) if got is not None else None) == kind


def test_a_scanners_raid_door_reaches_a_collector_and_waits_out_the_raid(game):
    """The Scanner path end to end in game: noted inside the raid, nothing sent there (Quiet), handed off once out,
    packed as "!l", and the Collector keeps it with the Scanner's tag; its export (the Collector app's upload) has it."""
    lua, ns = game
    V = ns.Volunteers
    _comm(lua, "Scout")
    ns.settings.gps.volunteerRole = "scanner"
    V.Refresh()
    scout = str(V.MyTag())
    V.OnMessage("AGPSv1", "C\t1429\tu\t3", "CHANNEL", "Keeper-Realm")
    assert _walk_in(lua, ns) is not None
    V.Tick()  # (in the raid: nothing goes)
    assert [str(m) for m in lua.eval("AGPS_SENT").values()] == []
    (r,) = _links(lua)
    assert r.sent is None and r.up is None
    # out again, the hand-off: the "l" type is in what a Scanner sends
    _out(lua, 130)
    assert "l" in [str(c) for c in V.TYPE_ORDER.values()]
    assert V.HandOff("Keeper-Realm")
    sent = [str(m) for m in lua.eval("AGPS_SENT").values()]
    assert sent and all(m.startswith("R\t") for m in sent)
    packed = V.Unpack("".join(m.split("\t")[3] for m in sent))
    links = [x for x in packed.values() if str(x.t) == "l"]
    assert [str(x.kind) for x in links] == ["raid"]
    # the Collector's side: a fresh saved table, the whispers in
    lua.execute("AzerothGPS_Collected = nil; AGPS_SENT = {}")
    _comm(lua, "Keeper")
    ns.settings.gps.volunteerRole = "collector"
    V.Refresh()
    for m in sent:
        V.OnMessage("AGPSv1", m, "WHISPER", "Scout-Realm")
    kept = [x for x in _links(lua) if str(x.kind) == "raid" and x.c2 == 2981]
    assert len(kept) == 1 and [str(t) for t in kept[0].tags.values()] == [scout]
    text = str(V.ExportText())
    assert text.startswith("AGPSC3 ") and "!l,raid," in text and "Hyjal Summit" in text


def _relayed(name="Scout", day=0):
    """A Scanner's raid door (its own client, `day` days on) through a Collector in game: the Collector's export.
    (Two players' records alike to the second are taken for one's copies: volunteers.same_reporters)"""
    lua, ns = _fresh()
    V = ns.Volunteers
    lua.execute(f"time = function() return 1765000000 + {day} * 86400 + math.floor(AGPS_T or 0) end")
    _comm(lua, name)
    ns.settings.gps.volunteerRole = "scanner"
    V.Refresh()
    V.OnMessage("AGPSv1", "C\t1429\tu\t3", "CHANNEL", "Keeper-Realm")
    _walk_in(lua, ns)
    _out(lua, 130)
    assert V.HandOff("Keeper-Realm")
    sent = [str(m) for m in lua.eval("AGPS_SENT").values()]
    lua.execute("AzerothGPS_Collected = nil; AGPS_SENT = {}")
    _comm(lua, "Keeper")
    ns.settings.gps.volunteerRole = "collector"
    V.Refresh()
    for m in sent:
        V.OnMessage("AGPSv1", m, "WHISPER", f"{name}-Realm")
    return str(V.ExportText())


def test_a_raid_door_relayed_from_scanners_ships_as_a_raid(world):
    """Two Scanners' finds, each relayed by a Collector that isn't Kooki3z's: two outside reporters, the raid ships
    (raid = true in Data/VolunteerPlaces.lua); one alone waits, as every find does."""
    _upload(world, "u1", OTHER1, _relayed("Scout"))
    res = world["go"]()
    ds = _finds(res, name="Hyjal Summit")
    assert len(ds) == 1 and all(d["cat"] == "held" and "only one outside reporter" in " ".join(d["why"]) for d in ds)
    _upload(world, "u2", OTHER2, _relayed("Ranger", day=1))
    res = world["go"]()
    ds = _finds(res, name="Hyjal Summit")
    assert len(ds) == 1 and ds[0]["row"]["reporters"] == 2 and ds and all(d["cat"] == "ship_entrance" for d in ds), [d["why"] for d in ds]
    p = ds[0]["payload"]
    assert (p["map"], p["new"], p["raid"]) == (2981, True, True)
    doc = VH.load(world["hfile"])
    assert doc["dungeons"] == {"2981": {"name": "Hyjal Summit", "raid": True}} and len(doc["entrances"]["2981"]) == 1
    text = (world["data"] / VH.PLACES_FILE).read_text(encoding="utf-8")
    assert '[22981] = { map = 2981, name = "Hyjal Summit", raid = true },' in text
    assert "a raid new to the data" in res["text"]


def test_a_collectors_own_raid_door_ships_from_its_upload(game, world):
    lua, ns = game
    _comm(lua, "Keeper")
    assert _walk_in(lua, ns) is not None
    _upload(world, "u3", ME, ns.Volunteers.ExportText())
    ds = _finds(world["go"](), name="Hyjal Summit")
    assert ds and all(d["cat"] == "ship_entrance" and d["payload"]["raid"] is True for d in ds), ds


def test_an_older_addons_instance_and_a_new_ones_raid_are_one_door(world):
    """An older addon calls a raid's door "instance": its reporter and a 1.4.13 one's "raid" count together."""
    world["submit"]("s9", OTHER1, [link("instance", 0, *GATE, ELWYNN, 2981, None, None, None, "Hyjal Summit")])
    world["submit"]("s10", OTHER2, [link("raid", 0, *GATE, ELWYNN, 2981, None, None, None, "Hyjal Summit")])
    d = _one(world["go"](), name="Hyjal Summit")
    assert d["cat"] == "ship_entrance" and d["payload"]["raid"] is True, d["why"]


def test_the_shipped_raid_is_a_raid_in_the_addon():
    from azerothgps.gameharness import start
    doc = VH.load(None)
    doc["dungeons"] = {"2981": {"name": "Hyjal Summit", "raid": True}}
    doc["entrances"] = dict(doc["entrances"], **{"2981": [[0, GATE[0], GATE[1]]]})
    lua, ns = start(replace={"Data/VolunteerPlaces.lua": VH.places_lua(doc)})
    if ns.Instances[22981] is None or not ns.Instances[22981].volunteer:
        pytest.skip("Hyjal Summit is in the shipped data now")
    assert ns.Instances[22981].raid and ns.CityLevels[22981].raid
