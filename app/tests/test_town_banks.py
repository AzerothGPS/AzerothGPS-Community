"""The towns' banks (1.4.11, Kooki3z: "consider other places there are banks like ratchet, add those like a city icon"):
Booty Bay, Ratchet, Gadgetzan, Everlook and Powderfuse Port each get one bank icon at their bankers (ns.TownBanks,
Data/CityPlaces.lua), the capitals' bank icon and hover ("Fuzruckle (Banker)"). With no city guard there to ask, they
show whenever the City locations layer is on; a bank whose bankers are one faction's shows for that faction alone. The
search finds them ("bank", "Ratchet Bank") and a stop made from one goes to its banker, as a capital's bank."""

import pytest

TOWNS = {  # (town: continent and the bankers' ids, Data/Npcs.lua's service "b")
    "Booty Bay": (0, {2625, 8123}),
    "Ratchet": (1, {3496, 8119}),
    "Gadgetzan": (1, {7799, 8124}),
    "Everlook": (1, {13917}),
    "Powderfuse Port": (0, {257292, 257294, 260543}),
}


@pytest.fixture(scope="module")
def game():
    pytest.importorskip("lupa.lua51")
    from azerothgps.gameharness import start
    lua, ns = start()
    ns.Nav.FUN = False
    return lua, ns


@pytest.fixture()
def clean(game):
    lua, ns = game
    db = ns.db
    was = db.cityRevealed
    db.cityRevealed = None  # (no guard talked to anywhere)
    ns.Nav.Clear()
    yield lua, ns
    db.cityRevealed = was
    ns.Nav.Clear()
    ns.GPS.PendingStops(lua.table())


def _banks(lua, ns, cont=None):
    L = ns.Layers
    got = L.TownBanks(cont) if cont is not None else L.TownBanks()
    return [got[i] for i in range(1, len(got) + 1)]


def _bankers(lua, ns, ids):
    lst, by_id, _ = ns.Layers.ShippedNpcs()
    out = []
    for i in ids:
        sp = by_id[i].spawns
        out += [(sp[k], sp[k + 1], sp[k + 2], sp[k + 3]) for k in range(1, len(sp) + 1, 4)]
    return out


def test_each_town_gets_one_bank_at_its_bankers(clean):
    lua, ns = clean
    G = ns.GPS
    banks = _banks(lua, ns)
    names = [str(b[3]) for b in banks]
    assert sorted(names) == sorted(f"{t} Bank" for t in TOWNS)
    for b in banks:
        town = str(b.town)
        cont, ids = TOWNS[town]
        assert b.cont == cont
        spawns = _bankers(lua, ns, ids)
        # (at a banker of that town, on the floor they stand on: within a few yards and their height)
        near = [s for s in spawns if s[0] == cont and (s[1] - b[1]) ** 2 + (s[2] - b[2]) ** 2 <= 5 ** 2]
        assert near and abs(near[0][3] - b.z) < 1, town
        # (the capitals' hover: the banker's name and title)
        label = str(G.MinimapTipText(str(b[3]), None, True, cont, b[1], b[2]))
        assert label.endswith("(Banker)"), label
    # (on their own continent only, once each)
    for cont in (0, 1):
        shown = [str(b[3]) for b in _banks(lua, ns, cont)]
        for town, (c, _) in TOWNS.items():
            assert shown.count(f"{town} Bank") == (1 if c == cont else 0), (town, cont)


def test_on_the_map_with_the_city_layer_and_not_without(clean):
    lua, ns = clean
    st = ns.settings.gps
    was = st.layerCity
    b = next(b for b in _banks(lua, ns) if str(b.town) == "Ratchet")
    try:
        st.layerCity = True
        marks = ns.Layers.Marks(1, b[1], b[2], 300.0, lua.table())
        got = [m for m in marks.values() if str(m[4]) == "Ratchet Bank"]
        assert len(got) == 1 and got[0][14]  # (one, with no guard talked to; a city place's: its NPC's hover)
        assert str(got[0][3]) == str(ns.Layers.CityIcon("Orgrimmar Bank"))  # (the capitals' bank icon)
        st.layerCity = False
        marks = ns.Layers.Marks(1, b[1], b[2], 300.0, lua.table())
        assert not [m for m in marks.values() if str(m[4]) == "Ratchet Bank"]
    finally:
        st.layerCity = was


def test_a_one_faction_bank_shows_for_that_faction_alone(clean):
    lua, ns = clean
    cdb = ns.CharDB()
    was = cdb.faction
    lua.execute("AGPS_TB_UFG = UnitFactionGroup")
    lua.execute("table.insert(AGPS_NS.TownBanks, { 'Testtown Bank', town = 'Testtown', cont = 1, x = 0, y = 0, z = 0,"
                " side = 'H' })")
    try:
        cdb.faction = "Horde"
        assert "Testtown Bank" in [str(b[3]) for b in _banks(lua, ns, 1)]
        cdb.faction = "Alliance"
        names = [str(b[3]) for b in _banks(lua, ns, 1)]
        assert "Testtown Bank" not in names and "Ratchet Bank" in names  # (the neutral towns' for both)
        lua.execute("UnitFactionGroup = function() return 'Alliance' end")
        known = ns.Layers.KnownPlaces(True)
        fulls = [str(p.full) for p in known.values()]
        assert "Testtown Bank" not in fulls and "Ratchet Bank" in fulls
    finally:
        lua.execute("table.remove(AGPS_NS.TownBanks) UnitFactionGroup = AGPS_TB_UFG")
        cdb.faction = was


def test_the_search_finds_it_and_its_stop_goes_to_the_banker(clean):
    lua, ns = clean
    G = ns.GPS
    res = G.SearchPlacesPlain("Ratchet Bank", 20)
    hits = [r for r in res.values() if str(r.place or "") == "Ratchet Bank"]
    assert hits and str(hits[0].name) == "Bank" and "Ratchet" in str(hits[0].sub)
    res = G.SearchPlacesPlain("bank", 50)
    assert any(str(r.place or "") == "Ratchet Bank" for r in res.values())
    e = hits[0]
    G.AddStopAt(e.x, e.y, e.place, e.cont, e.tex, e.z)
    p = G.PendingStops()
    stop = p[len(p)]
    assert stop.npcId in TOWNS["Ratchet"][1] and stop.place == "Ratchet Bank"
