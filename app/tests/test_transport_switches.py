"""Boats, zeppelins and the tram on or off as a whole; teleports: permanent items only (1.4.10, item 12).

From the MMO ideas list (RuneLite's Shortest Path: "switch every transport type on or off", "permanent items only"),
approved by Kooki3z for 1.4.10. Options > Routing > Ways to travel: Use boats, Use zeppelins, Use the Deeprun Tram (on by
default: routes as before), and under Use class teleports and teleport items, Permanent items only (off by default).
- A kind off: none of its rides in any route (Nav.RideKindOn, checked in Nav.RideAllowed, the same filter each ride's
  own tick in the list at the page's end goes through); each ride's own tick kept for when the kind is on again.
- The teleporters, Undercity's lifts and the dungeons' ways in have no switch (often the only way to a place).
- Permanent items only: teleport items with charges (WoW Forever's Everlook Transporter, 260820) left out; the
  hearthstone, the spells and the engineers' two kept.
- The options are controls in Options (New tags, the controller ticks them) and in the map menu's Ways to travel
  flyout; a dock right-clicked while its kind is off asks to turn the kind on again (window and world map).
"""

import pytest

from test_addon_lua import env, load, nav_env  # noqa: F401 (fixtures)
from test_controller import _control, _is, _opts, _press, pad  # noqa: F401 (fixture)
from test_travel_extras import DUROTAR, _teleports

pytest.importorskip("lupa.lua51")

KEYS = ("useBoats", "useZeppelins", "useTram")


def _row(ns, kind, a=None):
    for i in range(1, len(ns.Transports) + 1):
        t = ns.Transports[i]
        if t[8] == kind and (a is None or str(t[9]).startswith(a)):
            return i, t
    raise AssertionError(kind)


def _kinds(lua, ns, cont, px, py, d):
    legs, _ = ns.Nav.Plan(cont, px, py, 7.0, lua.eval("function(c, x, y) return { cont = c, x = x, y = y } end")(*d))
    assert legs, "no plan"
    return [str(legs[i].ride[8]) for i in range(1, len(legs) + 1) if legs[i].ride]


# (from beside one end to beside the other: the ride the best way with it on)
TRIPS = {
    "useZeppelins": ("zeppelin", (0, 1600.0, 240.0), (1, 1600.0, -4400.0)),  # (Undercity to Orgrimmar)
    "useBoats": ("boat", (0, -3709.5 + 30, -575.1 + 30), (1, 6406.2 - 30, 823.1)),  # (Menethil to Auberdine)
    "useTram": ("tram", (0, -8346.5, 514.0), (0, -4840.3, -1330.5)),  # (Stormwind to Ironforge)
}


@pytest.mark.parametrize("key", KEYS)
def test_a_kind_off_is_in_no_route_and_on_again_as_before(nav_env, key):  # noqa: F811
    lua, ns = nav_env
    ns.settings = lua.eval("{ gps = {} }")
    kind, (c, x, y), d = TRIPS[key]
    assert kind in _kinds(lua, ns, c, x, y, d), "with it on (the default) the trip takes it"
    ns.settings.gps[key] = False
    ns.Nav.OptionsChanged()
    assert not ns.Nav.RideKindOn(kind)
    assert kind not in _kinds(lua, ns, c, x, y, d)
    for _, t in ((i, ns.Transports[i]) for i in range(1, len(ns.Transports) + 1)):
        if t[8] == kind:
            assert not ns.Nav.RideAllowed(t)
    ns.settings.gps[key] = True
    ns.Nav.OptionsChanged()
    assert kind in _kinds(lua, ns, c, x, y, d)


def test_the_other_kinds_and_each_rides_own_tick_stay(nav_env):  # noqa: F811
    lua, ns = nav_env
    ns.settings = lua.eval("{ gps = { useBoats = false } }")
    N = ns.Nav
    _, zep = _row(ns, "zeppelin")
    _, boat = _row(ns, "boat")
    _, tele = _row(ns, "teleporter")
    assert N.RideAllowed(zep) and N.RideAllowed(tele) and not N.RideAllowed(boat)
    # (a boat turned off on its own, then the kind back on: that boat stays off, the others on)
    N.SetRideAllowed(boat, False)
    ns.settings.gps.useBoats = True
    assert not N.RideAllowed(boat)
    _, other = next((i, ns.Transports[i]) for i in range(1, len(ns.Transports) + 1)
                    if ns.Transports[i][8] == "boat" and not lua.eval("rawequal")(ns.Transports[i], boat))
    assert N.RideAllowed(other)
    # (no switch for the teleporters, lifts and dungeons' ways in)
    for kind in ("teleporter", "lift", "portal"):
        assert N.RideKindOn(kind)
    assert set(dict(N.RIDE_KIND_KEYS.items())) == {"boat", "zeppelin", "tram"}


def test_permanent_items_only_leaves_out_the_items_with_charges(nav_env):  # noqa: F811
    lua, ns = nav_env
    T = _teleports(lua, ns)
    lua.execute("""
      AGPS_ITEMS = { [6948] = 1, [260820] = 1, [18984] = 1 }
      IsEquippedItem = function(id) return id == 260820 end
      IsUsableItem = function() return true end
      IsPlayerSpell = function(id) return id == 20222 end -- (Goblin Engineer: the Ripper's specialization)
    """)
    T.Changed()

    def items():
        rows = T.Available(1, *DUROTAR)
        return sorted(int(rows[i].item) for i in range(1, len(rows) + 1) if rows[i].item)

    assert items() == [6948, 18984, 260820]  # (off, the default: as before)
    ns.settings.gps.teleportsPermanentOnly = True
    T.Changed()
    assert items() == [6948, 18984]
    ns.settings.gps.teleportsPermanentOnly = False
    T.Changed()
    assert items() == [6948, 18984, 260820]
    assert sorted(int(T.ITEMS[i][1]) for i in range(1, len(T.ITEMS) + 1) if T.ITEMS[i].charges) == [260819, 260820]


def test_defaults_controls_new_tags_and_the_flyout(pad):  # noqa: F811
    lua, ns = pad
    st, O = ns.settings.gps, ns.Options
    for key in KEYS:
        assert st[key] is True
    assert st.teleportsPermanentOnly is False
    O.Show()
    found = {str(c.key): c for c in O.settingControls.values() if not c.mirror}
    for key in KEYS + ("teleportsPermanentOnly",):
        assert key in found and str(found[key].page) == "Routing", key
        assert str(O.NEW_TAGS[key]) == "1.4.10"
    keys = list(ns.GPS.MENU_FLYOUTS.hearth["keys"].values())  # (the map menu's Ways to travel, right-clicked)
    for key in KEYS + ("teleportsPermanentOnly",):
        assert key in keys
    # (Permanent items only grays with Use class teleports and teleport items off)
    st.useTeleports = False
    O.Apply()
    assert found["teleportsPermanentOnly"].control.agpsOn is False
    st.useTeleports = True
    O.Apply()
    assert found["teleportsPermanentOnly"].control.agpsOn is True


@pytest.mark.parametrize("key", KEYS)
def test_the_controller_ticks_them(pad, key):  # noqa: F811
    lua, ns = pad
    O, P, PO = _opts(lua, ns)
    st = ns.settings.gps
    O.ShowPage("Routing")
    cb = _control(ns, key)
    assert PO.FocusOn(cb) and _is(lua, PO.focus, cb)
    _press(lua, "PAD1")
    assert st[key] is False
    _press(lua, "PAD1")
    assert st[key] is True


def _game(world_map):
    from test_farming_area_draw import _start
    return _start(False, world_map)


@pytest.mark.parametrize("world_map", [False, True], ids=["window", "world-map"])
@pytest.mark.parametrize("key,kind,word", [("useBoats", "boat", "Boats"), ("useZeppelins", "zeppelin", "Zeppelins"),
                                           ("useTram", "tram", "Deeprun Tram")])
def test_a_dock_right_clicked_with_its_kind_off_asks_to_turn_it_on(world_map, key, kind, word):
    lua, ns = _game(world_map)
    G, st = ns.GPS, ns.settings.gps
    i, t = _row(ns, kind)
    st[key] = False
    ns.Nav.OptionsChanged()
    G.AskRideOff(lua.eval("function(i) return { i, 1 } end")(i))
    box = G.askBox
    assert box and box._shown and word in str(box.text._text if box.text else "")
    box.yes._scripts.OnClick(box.yes)
    assert st[key] is True and ns.Nav.RideAllowed(t)
    # (on: the usual question for that one ride)
    G.AskRideOff(lua.eval("function(i) return { i, 1 } end")(i))
    assert "Don't use the" in str(G.askBox.text._text)


def test_every_string_is_in_all_ten_locales():
    import pathlib
    import re
    root = pathlib.Path(__file__).resolve().parents[2] / "addon" / "AzerothGPS"
    src = "".join((root / f).read_text(encoding="utf-8") for f in ("Options.lua", "GPSFrame.lua"))
    keys = ["Permanent items only", "Use boats", "Use zeppelins", "Use the Deeprun Tram",
            "Boats are turned off in Options -> Routing. Use boats in routes again?",
            "Zeppelins are turned off in Options -> Routing. Use zeppelins in routes again?",
            "The Deeprun Tram is turned off in Options -> Routing. Use it in routes again?"]
    for k in keys:
        assert f'L["{k}"]' in src, k
    for loc in ("deDE", "esES", "esMX", "frFR", "itIT", "koKR", "ptBR", "ruRU", "zhCN", "zhTW"):
        text = (root / "Locales" / f"{loc}.lua").read_text(encoding="utf-8")
        for k in keys:
            assert re.search(r'^L\["' + re.escape(k) + r'"\] = "', text, re.M), (loc, k)
