"""Crafting stations in the search (1.4.5, item 178, Kooki3z 2026-12-01: "If possible, add locations of cooking fires,
anvils, etc to the search database for professions"). Data/CraftStations.lua (`agps craft-stations`): the game
server's spell focus objects for anvils, forges, cooking fires and moonwells on both continents, with their heights;
found by their kind and by the object's own name ("campfire"), nearest first; Quick Find's Anvil, Forge and Cooking Fire
for a character with a profession that needs them."""

import math

import pytest

pytest.importorskip("lupa.lua51")

ORGRIMMAR = (1950.0, -4750.0, 1)  # (the Drag's way in, Orgrimmar)
RAZOR_HILL = (325.0, -4700.0, 1)


@pytest.fixture(scope="module")
def game():
    from azerothgps.gameharness import start
    lua, ns = start()
    ns.Nav.FUN = False
    ns.CharDB().faction = "Horde"
    return lua, ns


def _at(lua, p):
    lua.execute(f"AGPS_POS[1], AGPS_POS[2], AGPS_POS[3] = {p[0]}, {p[1]}, {p[2]}")


def test_the_data_counts_and_heights():
    from azerothgps import craftstations as CS
    from azerothgps.paths import ADDON_DIR
    text = (ADDON_DIR / "Data" / CS.FILE).read_text(encoding="utf-8")
    assert "[0] = " in text and "[1] = " in text
    assert len(text.encode()) < 80_000


def test_anvil_in_orgrimmar_finds_a_near_one(game):
    lua, ns = game
    G = ns.GPS
    _at(lua, ORGRIMMAR)
    e = G.QuickFindNearest("anvil")
    assert e is not None and str(e.station) == "anvil"
    assert math.dist((e.x, e.y), ORGRIMMAR[:2]) < 200 and e.z is not None
    f = G.QuickFindNearest("forge")
    assert f is not None and str(f.station) == "forge" and math.dist((f.x, f.y), ORGRIMMAR[:2]) < 200


def test_cooking_fire_and_campfire_near_a_town(game):
    lua, ns = game
    G = ns.GPS
    _at(lua, RAZOR_HILL)
    e = G.QuickFindNearest("cooking fire")
    assert e is not None and str(e.station) == "cooking fire" and math.dist((e.x, e.y), RAZOR_HILL[:2]) < 400
    got = G.SearchPlaces("campfire", 8)
    assert len(got) and any(str(x.station or "") == "cooking fire" for x in got.values())


def test_quick_find_shows_the_stations_only_to_a_crafter(game):
    lua, ns = game
    G, Lay = ns.GPS, ns.Layers
    kinds = lambda: [str(e.kind) for e in G.QuickFindEntries().values()]
    lua.execute("AGPS_NS.Layers.SkillLines = function() return {} end")
    assert "anvil" not in kinds() and "cooking fire" not in kinds()
    lua.execute("AGPS_NS.Layers.SkillLines = function() return { [164] = true } end")  # (a blacksmith)
    assert "anvil" in kinds() and "forge" in kinds() and "cooking fire" not in kinds()
    lua.execute("AGPS_NS.Layers.SkillLines = function() return { [185] = true } end")  # (a cook)
    assert "cooking fire" in kinds() and "anvil" not in kinds()
    e = next(e for e in G.QuickFindEntries().values() if str(e.kind) == "cooking fire")
    assert "Food" in str(G.QuickFindIcon(e))
