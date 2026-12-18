"""Mailboxes (1.4.11, item 273, Kooki3z 2026-12-10: "add mailbox locations"). Data/CraftStations.lua's "p" entries
(`agps craft-stations`): the game server's mailboxes a data volunteer saw too (data/mailboxes.tsv, verify_mailboxes),
each at the server's height; and the volunteers' opened ones the daily review ships (volunteer_review: never one only
hovered). Found by "mailbox" (and the game's own word for it), nearest first; a stop made from one at its height, so
its floor; Map Layers' Mailboxes (off by default) draws them on the map and the minimap as Layers' marks, which Icon
stack and the icon distance sliders take as any other."""

import math

import pytest

from azerothgps import craftstations as CS
from azerothgps.paths import ADDON_DIR

BOOTY_BAY = (-14430.0, 480.0, 0)  # (between its two mailboxes, the upper one by the inn and the lower one)
UPPER_BB = (-14462.0, 480.0, 26.9)  # (the inn's mailbox: up on the town's top walkway)


def _rows():
    text = (ADDON_DIR / "Data" / CS.FILE).read_text(encoding="utf-8")
    import re
    names = re.findall(r'^  "(.*)",$', text.split("ns.CraftStations = {")[0], re.M)
    out = []
    for cont, packed in re.findall(r'\[(-?\d+)\] = "([^"]*)"', text):
        for e in packed.split(";"):
            if e:
                k, i, x, y, z = e.split(",")
                out.append((int(cont), k, names[int(i) - 1], float(x), float(y), float(z)))
    return out


def test_verify_keeps_only_the_server_mailboxes_a_volunteer_saw():
    server = [{"cont": 0, "x": 0.0, "y": 0.0, "z": 1.0}, {"cont": 0, "x": 500.0, "y": 0.0, "z": 1.0},
              {"cont": 1, "x": 0.0, "y": 0.0, "z": 1.0}]
    seen = [{"cont": 0, "x": 8.0, "y": 6.0, "reporters": 3}, {"cont": 0, "x": 0.0, "y": 0.0, "reporters": 2}]
    kept, dropped = CS.verify_mailboxes(server, seen)
    assert [(m["cont"], m["x"]) for m in kept] == [(0, 0.0)] and kept[0]["seen"] == 5
    assert [(m["cont"], m["x"]) for m in dropped] == [(0, 500.0), (1, 0.0)]  # (too far; another continent's)


def test_the_shipped_mailboxes_are_the_verified_ones_at_the_servers_heights():
    tsv = CS.server_mailboxes(CS.MAILBOX_TSV)
    assert len(tsv) >= 50 and all(int(r["seen"]) >= 1 for r in tsv)
    mail = [r for r in _rows() if r[1] == "p"]
    assert all(r[2] == "Mailbox" for r in mail)
    for r in tsv:  # (each one in, at its own height)
        assert any(m[0] == r["cont"] and math.hypot(m[3] - r["x"], m[4] - r["y"]) < 0.2 and abs(m[5] - r["z"]) < 0.2
                   for m in mail), r
    # (the server's only: GM Island's never ships, nor any spot off the two continents)
    assert not any(m[3] > 15000 for m in mail) and {m[0] for m in mail} <= {0, 1}
    # (the other stations are as they were)
    assert sum(1 for r in _rows() if r[1] == "a") > 100


@pytest.fixture(scope="module")
def game():
    pytest.importorskip("lupa.lua51")
    from azerothgps.gameharness import start
    lua, ns = start()
    ns.Nav.FUN = False
    ns.CharDB().faction = "Horde"
    return lua, ns


def _at(lua, p):
    lua.execute(f"AGPS_POS[1], AGPS_POS[2], AGPS_POS[3] = {p[0]}, {p[1]}, {p[2]}")


def test_mailbox_finds_the_nearest_with_its_height(game):
    lua, ns = game
    G = ns.GPS
    _at(lua, BOOTY_BAY)
    e = G.QuickFindNearest("mailbox")
    assert e is not None and str(e.station) == "mailbox" and str(e.name) == "Mailbox"
    assert math.dist((e.x, e.y), BOOTY_BAY[:2]) < 80 and e.z is not None
    got = G.SearchPlaces("mailb", 8)  # (begun: three letters or more)
    assert len(got) and all(str(x.station or "") == "mailbox" for x in got.values())


def test_a_stop_at_a_mailbox_keeps_its_floor(game):
    lua, ns = game
    G, N = ns.GPS, ns.Nav
    N.Clear()
    _at(lua, (-14300.0, 400.0, 0))
    upper = next(x for x in G.SearchPlaces("mailbox", 30).values()
                 if math.hypot(x.x - UPPER_BB[0], x.y - UPPER_BB[1]) < 3)
    assert abs(upper.z - UPPER_BB[2]) < 0.2
    G.PickSearchEntry(upper)  # (as a search result clicked, or Quick Find's)
    d = G.PendingStop(1) or N.stops[len(N.stops)]
    assert d is not None and str(d.name) == "Mailbox" and d.z is not None and abs(d.z - UPPER_BB[2]) < 0.2
    G.ConfirmRoute()
    assert str(N.dest.name) == "Mailbox" and abs(N.dest.z - UPPER_BB[2]) < 0.2
    N.Clear()


def test_the_layer_is_off_by_default_and_draws_marks_on_the_map_and_minimap(game):
    lua, ns = game
    G, Lay, st = ns.GPS, ns.Layers, ns.settings.gps
    assert ns.DEFAULTS.gps.layerMailboxes is False and G.layerById.mailboxes.key == "layerMailboxes"
    assert not G.LayerOn("mailboxes")
    _at(lua, BOOTY_BAY)
    marks = lambda shown=None: [m for m in Lay.Marks(0, BOOTY_BAY[0], BOOTY_BAY[1], 300, lua.table(), None, None, shown,
                                                     None).values() if str(m[4]) == "Mailbox"]  # noqa: E731
    was = st.layerMailboxes
    try:
        st.layerMailboxes = None  # (an older saved setting: off, as the default)
        assert marks() == []
        G.SetLayer("mailboxes", True)
        got = marks()
        assert len(got) >= 2 and all(m[13] is not None for m in got)  # (each at its height: its floor)
        assert any(abs(m[13] - UPPER_BB[2]) < 0.2 for m in got)
        assert str(got[0][3]) == str(Lay.MAILBOX_ICON) and "Double-click" in str(got[0][5])
        # (the icon distance slider's: past it, none)
        assert marks(lua.table_from({"mailboxes": False})) == []
        # (the minimap's icons: the same marks, by the minimap's own layers since 1.4.16)
        mml = ns.LayerView(st, "minimap")
        assert not [i for i in G.MinimapIconList(BOOTY_BAY[0], BOOTY_BAY[1], 0, 300).values() if str(i.name) == "Mailbox"]
        mml.layerMailboxes = True
        mm = [i for i in G.MinimapIconList(BOOTY_BAY[0], BOOTY_BAY[1], 0, 300).values() if str(i.name) == "Mailbox"]
        assert len(mm) == len(got)
        G.SetLayer("mailboxes", False)
        mml.layerMailboxes = False
        assert marks() == [] and not [i for i in G.MinimapIconList(BOOTY_BAY[0], BOOTY_BAY[1], 0, 300).values()
                                      if str(i.name) == "Mailbox"]
    finally:
        st.layerMailboxes = was


def test_the_marks_stack_as_other_map_icons():
    # (Layers' marks are DrawPois' kind 4: IconSpread moves and stacks them with Icon stack on)
    text = (ADDON_DIR / "IconSpread.lua").read_text(encoding="utf-8")
    assert "[4] = true" in text.split("S.MOVABLE =")[1].splitlines()[0]


def test_the_review_ships_an_opened_mailbox_never_one_only_hovered():
    from azerothgps import volunteer_review as VR
    assert VR.STATIONS["mailbox"] == "mailbox" and CS.CODES["mailbox"] == "p"

    class Shipped:
        zone_rows = {}

    def find(prec):
        it = {"cont": 0, "key": ("obj", "mailbox", 0, 0), "me": True, "reporters": {"x"},
              "r": {"prec": prec, "map": 1429}}
        row = {"status": "accepted", "kind": "object", "name": "Mailbox", "x": -9060.0, "y": 460.0, "height": 55.0}
        maps = {1429: (0, (-10000.0, -1000.0, -8000.0, 2000.0))}
        return VR._decide(row, [it], Shipped(), maps, False)

    VR_floor = VR.floor_problem
    VR.floor_problem = lambda *a: None
    try:
        opened, hovered = find(10), find(60)
    finally:
        VR.floor_problem = VR_floor
    assert opened["cat"] == "ship_station" and opened["payload"]["kind"] == "mailbox"
    assert hovered["cat"] == "listed" and "hovered" in hovered["why"][0]
