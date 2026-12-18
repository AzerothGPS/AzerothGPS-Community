"""Up on the ground over a cave, the map as the minimap shows the land, not the cave's inside map (1.4.16).

Kooki3z's screenshot 2026-12-17: "on top of cave but showing on minimap like im in it". Riverglades at 48.0, 49.2 (the
Twilight camp), outdoors on the hill; the square showed the cave under it (model 114557: a dark floor plan, a pool).

G.CityInterior takes a map whose middle is in one huge, nearly all indoors model as a city inside a mountain
(Ironforge's), and G.PlayerCityWmo then counts any indoor room of that model round the player as the player's (Forever
says outdoors in Ironforge's halls, #426). Riverglades' middle is in that cave's model (305 yd across): the whole zone
was taken for a mountain city, the cave its hall, and its map came up over the ground anywhere above it. A mountain
city is a city's own map, one level under its zone (`zoneParent`), as the capitals' list (G.InteriorCities) has it."""

import pytest

pytest.importorskip("lupa.lua51")

RIVERGLADES = 2548
SPOT = (0.480, 0.492)  # (map u, v: Kooki3z's 48.0, 49.2)


@pytest.fixture(scope="module")
def game():
    from azerothgps.gameharness import start
    lua, ns = start(pre='UnitFactionGroup = function() return "Alliance", "Alliance" end; AGPS_LEVEL = 30')
    ns.CharDB().faction = "Alliance"
    ns.Nav.FUN = False
    st = ns.settings.gps
    st.shown, st.minimized, st.arrow, st.arrowShown = True, None, False, False
    # (Kooki3z's: the map as the minimap, square, the seamless style, the insides' art)
    st.replaceMinimap, st.replaceMinimapKeepSquare, st.replaceMinimapSize = True, True, "large"
    st.style, st.interiors, st.texturedInteriors, st.zoom = "seamless", True, True, 150
    b = ns.Maps[RIVERGLADES].bounds
    x, y = b[3] - SPOT[1] * (b[3] - b[1]), b[4] - SPOT[0] * (b[4] - b[2])
    lua.execute(f"AGPS_MAP = {RIVERGLADES}; AGPS_POS = {{ {x}, {y}, 0 }}; AGPS_T = 1000")
    lua.execute("IsIndoors = function() return false end")  # (up on the hill: the game says outdoors)
    ns.GPS.ApplySettings()
    return lua, ns, x, y


def test_the_spot_is_over_the_caves_model(game):
    """(the test's premise: the spot is in the cave model's footprint, its rooms indoors)"""
    lua, ns, x, y = game
    G = ns.GPS
    place, _, room = G.FindInterior(x, y, 0, 0, "", True, None, None, None)
    assert place is not None and place[1] == 114557 and room["in"]


def test_a_zone_is_never_a_mountain_city(game):
    lua, ns, x, y = game
    G = ns.GPS
    assert G.CityInterior(RIVERGLADES) is None
    assert G.PlayerCityWmo() is None
    # (the general rule: no zone's own map, only a city's under its zone; Ironforge and Undercity still are)
    zones = [k for k in ns.Maps.keys() if not ns.Maps[k].zoneParent and G.CityInterior(k) is not None]
    assert zones == []
    ids = {ns.Maps[k].name: k for k in ns.Maps.keys() if ns.Maps[k].type == 3}
    assert G.CityInterior(ids["Ironforge"]) is not None and G.CityInterior(ids["Undercity"]) is not None


@pytest.mark.parametrize("zoom", [60, 150, 300])
def test_minimap_shows_the_land_over_the_cave(game, zoom):
    lua, ns, x, y = game
    G = ns.GPS
    ns.settings.gps.zoom = zoom
    for g in (G, ns.mapClone):
        if g:
            g.Redraw()
            g.Update(0.5)
    assert G.shownInside is None, "the cave's inside map shown over the ground above it"


def test_indoors_in_the_cave_still_shows_its_map(game):
    """In the cave (the game says indoors) its map shows, as any cave's model."""
    lua, ns, x, y = game
    G = ns.GPS
    lua.execute("IsIndoors = function() return true end")
    try:
        ns.settings.gps.zoom = 150
        G.Redraw()
        G.Update(0.5)
        assert G.shownInside == 114557
    finally:
        lua.execute("IsIndoors = function() return false end")
        G.Redraw()
        G.Update(0.5)
