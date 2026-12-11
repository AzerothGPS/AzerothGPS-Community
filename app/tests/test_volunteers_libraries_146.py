"""Libraries and the other places WoW Forever added for the data volunteers and the search (1.4.6, Kooki3z 2026-12-03:
"for the collector/scanner, find libraries too. look up other things added in wow forever like this to track locations
of for search database and potentially icons later").

A WoW Forever library is where its library books are turned in: the librarians (Owen Thadd in Undercity's Magic
Quarter, Garion Wendell in Stormwind's Wizard's Sanctum, title "Librarian"), beside the game's own "Library" spell
focus (2309, an object players never see: a mage's Study needs it). The Scanner notes a librarian as an NPC line of
kind "library"; WoW Forever's barbers (a "Barber" title, the "Barbershop Chair") and guild vaults likewise. A camp's
stations (WoW Forever's Camping: an anvil, a fermenter, a campfire a player sets down) are never places: never noted.
Search finds "library" nearest first, as an anvil (Data/CraftStations.lua, `agps craft-stations`); the import's
accepted libraries, barbers and guild vaults go into it too."""

import json
import math
import re

import pytest

from azerothgps import craftstations as CS
from azerothgps import volunteers as VO

pytest.importorskip("lupa.lua51")

UNDERCITY = (1650.0, 230.0, 0)  # (the Undercity's ring, near the Magic Quarter)
STORMWIND = (-8930.0, 800.0, 0)  # (Stormwind's Mage Quarter)


@pytest.fixture()
def game():
    from azerothgps.gameharness import start
    lua, ns = start()
    lua.execute("""
      AzerothGPS_Collected = nil
      AGPS_COMBAT = false
      InCombatLockdown = function() return AGPS_COMBAT end
      UnitAffectingCombat = function() return AGPS_COMBAT end
      AGPS_TIP_TEXT = nil
      AGPS_TIP_GUID = "GameObject-0-1-0-1-1685-0000AB"
      AGPSTipTextLeft1 = { GetText = function() return AGPS_TIP_TEXT end }
      AGPS_TIP = { GetName = function() return "AGPSTip" end, GetUnit = function() return nil end,
        GetOwner = function() return UIParent end,
        GetTooltipData = function() return { guid = AGPS_TIP_GUID } end }
      AGPS_UNITS = {}
      local function u(t) return AGPS_UNITS[t] end
      UnitExists = function(t) return u(t) ~= nil end
      UnitGUID = function(t) return u(t) and u(t).guid end
      UnitName = function(t) if t == "player" then return "Me" end return u(t) and u(t).name end
      UnitIsPlayer = function(t) return false end
      UnitPlayerControlled = function(t) return false end
      UnitLevel = function(t) return u(t) and u(t).level end
      UnitReaction = function(t) return u(t) and u(t).react end
      UnitClassification = function(t) return u(t) and u(t).cls or "normal" end
      CheckInteractDistance = function() return false end
    """)
    ns.settings.gps.volunteerRole = "none"
    ns.Volunteers.Refresh()
    lua.execute("AzerothGPS_Collected = nil")
    yield lua, ns
    ns.settings.gps.volunteerRole = "none"
    ns.Volunteers.Refresh()


def _on(ns, role="scanner"):
    ns.settings.gps.volunteerRole = role
    ns.Volunteers.Refresh()


def _rows(lua, tbl):
    t = lua.eval("AzerothGPS_Collected")
    if t is None or t[tbl] is None:
        return []
    return [t[tbl][k] for k in t[tbl].keys()]


def _hover(lua, ns, text, oid=1685):
    lua.execute(f'AGPS_TIP_TEXT = "{text}"; AGPS_TIP_GUID = "GameObject-0-1-0-1-{oid}-0000AB"')
    lua.execute("AGPS_T = (AGPS_T or 1000) + 6")
    return ns.Volunteers.OnTooltip(lua.eval("AGPS_TIP"))


def _unit(lua, token, id, name, level=40, react=6):
    lua.execute(f"""AGPS_UNITS["{token}"] = {{ guid = "Creature-0-1-0-1-{id}-0000ABCD01", name = "{name}",
      level = {level}, react = {react}, cls = "normal" }}""")


# The Scanner ---------------------------------------------------------------------------------------------------------

def test_a_librarian_or_a_barber_is_its_own_line(game):
    lua, ns = game
    V = ns.Volunteers
    assert V.NotableKind("normal", 40, "Owen Thadd", "Librarian", 6, False) == "library"
    assert V.NotableKind("normal", 30, "Milton Sheaf", "<Librarian>", 5, False) == "library"
    assert V.NotableKind("normal", 30, "Edine Sharphorn", "Barber", 5, False) == "barber"
    assert V.NotableKind("normal", 30, "Edine Sharphorn", "Barber", 2, False) is None  # (a hostile one: no)
    _on(ns)
    lua.execute("V_TITLE = nil; AGPS_NS.Volunteers.TitleOf = function() return V_TITLE end")
    _unit(lua, "mouseover", 211022, "Owen Thadd")
    lua.execute('V_TITLE = "Librarian"')
    assert V.Note("mouseover")
    # the turn-in librarians by their ids too: Garion Wendell (whose title the game may not give)
    _unit(lua, "target", 211033, "Garion Wendell", react=5)
    lua.execute("V_TITLE = nil; AGPS_T = (AGPS_T or 1000) + 6")
    assert V.Note("target")
    got = {r.id: str(r.kind) for r in _rows(lua, "notable")}
    assert got == {211022: "library", 211033: "library"}


def test_barber_chairs_guild_vaults_and_libraries_are_objects(game):
    lua, ns = game
    V = ns.Volunteers
    assert V.ObjectKind("Barbershop Chair") == "barber"
    assert V.ObjectKind("Guild Vault") == "guildvault"
    assert V.ObjectKind("Library") == "library" and V.ObjectKind("The Library") == "library"
    assert V.ObjectKind("Librarian's Desk") is None and V.ObjectKind("Andron's Bookshelf") is None
    _on(ns)
    assert _hover(lua, ns, "Barbershop Chair", 659191)
    assert _hover(lua, ns, "Guild Vault", 630861)
    kinds = sorted(str(o.kind) for o in _rows(lua, "objects"))
    assert kinds == ["barber", "guildvault"]


def test_a_camps_stations_are_never_noted(game):
    # (WoW Forever's Camping: a player sets down an anvil, a fermenter, a campfire; gone when they leave. Never a place)
    lua, ns = game
    V = ns.Volunteers
    _on(ns)
    assert not _hover(lua, ns, "Anvil", 612125)  # (the camp's Anvil, by its id)
    assert not _hover(lua, ns, "Basic Campfire", 706992)
    assert not _hover(lua, ns, "Basic Campfire", 1)  # (by its name when the id isn't the camp's)
    assert not _hover(lua, ns, "Expert Campfire", 1)
    assert _rows(lua, "objects") == []
    assert _hover(lua, ns, "Anvil", 1685)  # (a town's anvil as ever)
    assert len(_rows(lua, "objects")) == 1
    # a crafting window opened by the player's own camp: its anvil met is the camp's, not a place
    lua.execute("AzerothGPS_Collected = nil")
    lua.execute("""C_TradeSkillUI = { GetAllRecipeIDs = function() return { 1 } end,
      GetRecipeRequirements = function(id) return { { name = "Anvil", met = true } } end }""")
    lua.execute("IsSpellKnown = function() return false end; IsPlayerSpell = function() return false end")
    V.OnCast(1307175)  # (the camp's Anvil set down)
    assert V.NoteCraftTools() == 0
    lua.execute("AGPS_POS[1] = AGPS_POS[1] + 200")  # (away from the camp)
    assert V.NoteCraftTools() == 1


def test_the_camp_list_is_the_same_in_the_addon_and_the_import():
    from azerothgps.paths import ADDON_DIR
    text = (ADDON_DIR / "VolunteersPlaces.lua").read_text(encoding="utf-8")
    block = re.search(r"V\.PLACED_OBJECTS = \{(.*?)\n\}", text, re.S).group(1)
    ids = {int(i) for i in re.findall(r"\[(\d+)\]", block)}
    assert ids == set(VO.PLACED_OBJECTS) and 612125 in ids and 706992 in ids
    names = set(re.findall(r'\["([^"]+)"\]', re.search(r"V\.PLACED_NAMES = \{(.*?)\}", text, re.S).group(1)))
    assert names == set(VO.PLACED_NAMES)


def test_a_library_line_packs_and_reads_back(game):
    lua, ns = game
    V = ns.Volunteers
    _on(ns)
    lua.execute("AGPS_NS.Volunteers.TitleOf = function() return 'Librarian' end")
    _unit(lua, "mouseover", 211022, "Owen Thadd")
    assert V.Note("mouseover")
    body = VO.split_header(str(V.ExportText()))[1]
    u, = VO.unpack_typed_all(body)["u"]
    assert u["kind"] == "library" and u["id"] == 211022 and u["name"] == "Owen Thadd"


# The import ----------------------------------------------------------------------------------------------------------

def _sub(tmp_path, i, recs, lua, ns):
    packed = str(ns.Volunteers.Pack(lua.table_from([lua.table_from(r) for r in recs])))
    p = tmp_path / f"s{i}.json"
    p.write_text(json.dumps({"meta": {"install": f"{i:016x}"}, "data": "AGPSC2\n" + packed}))
    return str(p)


def test_the_import_leaves_out_a_camps_stations_and_lists_the_new_kinds(game, tmp_path):
    lua, ns = game
    camp = {"t": "o", "kind": "anvil", "oid": 612125, "cont": 0, "x": 100.0, "y": 200.0, "z": 50.0, "prec": 60,
            "first": 1, "last": 2, "n": 1, "name": "Anvil"}
    fire = dict(camp, kind="fire", oid=None, name="Basic Campfire", x=500.0)
    lib = {"t": "u", "kind": "library", "id": 211022, "cont": 0, "x": 1666.7, "y": 170.1, "z": -62.0, "prec": 10,
           "first": 1, "last": 2, "n": 1, "name": "Owen Thadd", "sub": "Magic Quarter"}
    lines = []
    report = VO.run([_sub(tmp_path, 0, [camp, fire, lib], lua, ns)], None, log=lines.append)
    assert report["objects"] == []  # (an older build's camp stations: never places)
    n, = report["notable"]
    assert n["kind"] == "library" and n["accepted"]
    assert any("library 1" in str(x) for x in lines)
    rows = CS.volunteer_rows(report)
    assert rows == [{"kind": "library", "name": "Owen Thadd", "cont": 0, "x": 1666.7, "y": 170.1, "z": -62.0}]


# The search ----------------------------------------------------------------------------------------------------------

def test_the_data_has_the_libraries():
    # (with the stations `agps volunteers review` shipped, overrides/volunteer_finds.json: written with the rest, 1.4.8)
    rows = CS.merged(CS.load(CS.TSV) + CS.SEEDS + CS.load_mailboxes() + CS.shipped_volunteer_rows())  # (1.4.11: mailboxes)
    libs = [r for r in rows if r["kind"] == "library"]
    names = {r["name"] for r in libs}
    assert {"Owen Thadd (library books)", "Garion Wendell (library books)"} <= names
    assert all(r["cont"] == 0 for r in libs)
    from azerothgps.paths import ADDON_DIR
    text = (ADDON_DIR / "Data" / CS.FILE).read_text(encoding="utf-8")
    assert text == CS.lua_text(rows)  # (the shipped file is what `agps craft-stations` writes)
    assert "Owen Thadd (library books)" in text and re.search(r"[;\"]l,\d+,1666\.7,170\.1,-62\.0", text)


@pytest.fixture(scope="module")
def search():
    from azerothgps.gameharness import start
    lua, ns = start()
    ns.Nav.FUN = False
    ns.CharDB().faction = "Horde"
    return lua, ns


def _at(lua, p):
    lua.execute(f"AGPS_POS[1], AGPS_POS[2], AGPS_POS[3] = {p[0]}, {p[1]}, {p[2]}")


def test_library_finds_the_nearest_one(search):
    lua, ns = search
    G = ns.GPS
    _at(lua, UNDERCITY)
    e = G.QuickFindNearest("library")
    assert e is not None and str(e.station) == "library" and "Owen Thadd" in str(e.sub)
    assert math.dist((e.x, e.y), (1666.7, 170.1)) < 1 and e.z == pytest.approx(-62.0)
    assert G.QuickFindNearest("libraries") is not None
    _at(lua, STORMWIND)
    e = G.QuickFindNearest("library")
    assert e is not None and "Garion Wendell" in str(e.sub)
    got = G.SearchPlaces("owen thadd", 8)
    assert any(str(x.station or "") == "library" for x in got.values())


def test_library_search_has_exactly_the_two_turn_ins(search):
    # (Kooki3z 2026-12-03: only the library books' two librarians; never the capitals' old libraries, never the books.
    # A volunteer's library ships only once he approves it: 2026-12-07, Ironforge's two and Milton Sheaf)
    lua, ns = search
    G = ns.GPS
    _at(lua, UNDERCITY)
    libs = [e for e in G.SearchPlacesPlain("library", 400).values() if str(e.station or "") == "library"]
    approved = ["Library", "Milton Sheaf (library books)", "The Library"]
    assert sorted(str(e.sub) for e in libs) == sorted(
        ["Garion Wendell (library books)", "Owen Thadd (library books)"] + approved)
    assert sorted(r["name"] for r in CS.SEEDS) == ["Garion Wendell (library books)", "Owen Thadd (library books)"]
    shipped = [r["name"] for r in CS.shipped_volunteer_rows() if r["kind"] == "library"]
    assert set(approved) <= set(shipped) and "Donyal Tovald (library books)" not in shipped
