"""A map icon that is a stop keeps its own look, with a small green tick in its corner (Kooki3z, 2026-12-06, for 1.4.9:
"instead of showing the non ring icon for the destination set indicator, show the same ring + icon but with a small
green checkmark in the corner instead as the indicator that is a stop"). Till then a stop made from an icon dropped the
map's icon for the stop's pin (the stop pins' size, lifted off the spot) and a stop with no icon of its own (a dungeon's
entrance, a place) put a raid marker over it.

The whole addon (gameharness) at the Crossroads, with a herb and a vein gathered round it and a pin of the player's: each
kind gets the badge (GPSFrame's G.StopBadge) when it is a stop, not before, and loses it after (the stop removed, or
reached); the icon's texture is never swapped; the stop's pin over it only its hover and clicks. In the GPS window and
in the game's world map (`useWorldMap`); the minimap's next stop too."""

import pytest

pytest.importorskip("lupa.lua51")

from test_world_map_host import SETUP as WM_SETUP  # noqa: E402

HERE = (-441.8, -2596.1)  # (the Crossroads' flight master)
PLAYER = (HERE[0] - 60, HERE[1] + 50)  # (out of the way: no stop reached by standing on it)
HERB = (HERE[0] + 40, HERE[1] + 30, "Peacebloom", "herb")
ORE = (HERE[0] - 40, HERE[1] + 30, "Copper Vein", "ore")
PIN = (HERE[0] + 20, HERE[1] - 60)
BADGE_DIR = "Interface\\AddOns\\AzerothGPS\\Media\\StopCheck"


@pytest.fixture(scope="module", params=["window", "worldmap"])
def game(request):
    from azerothgps.gameharness import start
    lua, ns = start()
    G, st = ns.GPS, ns.settings.gps
    ns.Nav.FUN = False
    ns.CharDB().faction = "Horde"
    lua.execute('UnitFactionGroup = function() return "Horde", "Horde" end')
    lua.execute(f"AGPS_MAP = 1413; AGPS_POS[1], AGPS_POS[2], AGPS_POS[3] = {PLAYER[0]}, {PLAYER[1]}, 1; "
                "AGPS_T = AGPS_T + 10")
    st.layerHerbs, st.layerOre = True, True
    st.useFlights = False  # (no detour to learn the Crossroads' flight path: its pin is that icon, not a stop's)
    add = lua.eval("function(cont, x, y, name, kind) return AGPS_NS.Layers.AddNode(cont, x, y, name, kind) end")
    for x, y, name, kind in (HERB, ORE):
        assert add(1, x, y, name, kind)
    lua.execute(f"""table.insert(AGPS_NS.Pins.Own(), {{ level = 1, x = {PIN[0]}, y = {PIN[1]},
      icon = "INV_Misc_Herb_07", name = "My pin", time = 12345 }})""")
    if request.param == "worldmap":
        lua.execute(WM_SETUP)
        st.shown, st.minimized, st.replaceMinimap = True, None, False
        st.useWorldMap = True
        G.ApplySettings()
        lua.globals().ToggleWorldMap()
        assert G.WorldMapHosted()
    else:
        assert not G.WorldMapHosted()
    ns.Nav.Clear()
    G.Follow()
    st.zoom = 400
    _redraw(lua, ns)
    return lua, ns


def _redraw(lua, ns, n=2):
    for _ in range(n):
        lua.execute("AGPS_T = AGPS_T + 1")
        ns.GPS.Redraw()
        ns.GPS.Update()


def _icons(ns):
    """The map's icons shown: { key: button }, a key per kind (the herb, the vein, the flight master, the dungeon, the
    pin)."""
    out = {}
    for b in ns.GPS.poiButtons.values():
        if not b._shown:
            continue
        if b.kind == 4 and b.name in (HERB[2], ORE[2]):
            out[b.name] = b
        elif b.kind == 1:
            out["flight master"] = b
        elif b.kind == 6:
            out["dungeon"] = b
        elif b.kind == 12:
            out["pin"] = b
    return out


def _same(lua, a, b):
    return lua.eval("rawequal")(a, b)


def _badge_on(t):
    badge = t.stopBadge
    return bool(badge is not None and badge._shown and badge.agpsOn)


def _stop_from(b):
    """A stop as a double-click on icon `b` makes one (G.AddStopAt's: its spot, its name, its icon's `stopTex`)."""
    tex = b.stopTex
    tex = "nil" if tex is None else repr(tex) if isinstance(tex, str) else str(tex)
    return f"{{ x = {b.wx}, y = {b.wy}, cont = {b.level or 1}, name = {b.name!r}, tex = {tex} }}"


def _set_stops(lua, ns, buttons):
    ns.Nav.SetStops(lua.eval("{ " + ", ".join(_stop_from(b) for b in buttons) + " }"), False, "red")
    _redraw(lua, ns)


def _stop_pins(ns):
    return [p for p in ns.GPS.stopPins.values() if p._shown and p.stopD]


@pytest.fixture
def clear(game):
    lua, ns = game
    yield lua, ns
    ns.Nav.Clear()
    _redraw(lua, ns)


KINDS = ("Peacebloom", "Copper Vein", "flight master", "dungeon", "pin")


def test_every_kind_of_icon_is_on_the_map_with_no_badge_before_it_is_a_stop(clear):
    lua, ns = clear
    icons = _icons(ns)
    assert set(KINDS) <= set(icons), sorted(icons)
    for k in KINDS:
        assert not _badge_on(icons[k].icon), k


@pytest.mark.parametrize("kind", KINDS)
def test_an_icon_made_a_stop_keeps_its_look_and_gets_the_badge(clear, kind):
    lua, ns = clear
    G = ns.GPS
    b = _icons(ns)[kind]
    tex, src, w, h = str(b.icon._tex), str(b.icon.agpsSrc), b._w, b._h
    ring = bool(b.icon.ring and b.icon.ring._shown)
    _set_stops(lua, ns, [b])
    now = _icons(ns)[kind]
    assert now._shown and now.icon._shown
    # (no texture swap: the same art, the same size, its ring as before)
    assert str(now.icon._tex) == tex and str(now.icon.agpsSrc) == src, kind
    assert (now._w, now._h) == (w, h), kind
    assert bool(now.icon.ring and now.icon.ring._shown) == ring, kind
    # (the badge: in the bottom-right corner, its size by the icon's on the screen, on whole pixels)
    assert _badge_on(now.icon), kind
    badge = now.icon.stopBadge
    assert str(badge._tex).startswith(BADGE_DIR) or "ReadyCheck-Ready" in str(badge._tex)
    pt = badge._pts["BOTTOMRIGHT"]
    assert _same(lua, pt[2], now.icon) and pt[3] == "BOTTOMRIGHT"
    ppu = ns.PixelsPerUnit(now.GetEffectiveScale(now))
    px = badge._w * ppu
    assert abs(px - round(px)) < 1e-6 and int(round(px)) in (6, 8, 10, 12, 14, 16), px
    assert int(round(px)) == G.StopBadgePx(now.icon.GetWidth(now.icon) * ppu)
    assert badge._filter is None  # (the client's own filter: never above LINEAR)
    # (the stop's pin over it: its art hidden, on the icon's spot at its size, for the stop's tooltip and right-click)
    (pin,) = _stop_pins(ns)
    assert _same(lua, pin.covered, now)
    assert not pin.icon._shown and not _badge_on(pin.icon)
    assert _same(lua, pin._pts["CENTER"][2], now)
    assert (pin._w, pin._h) == tuple(now.GetSize(now))
    assert _same(lua, G.stopCover[pin.stopD], now)


def test_every_stop_of_a_multi_stop_route_gets_the_badge_and_loses_it_when_removed(clear):
    lua, ns = clear
    icons = _icons(ns)
    _set_stops(lua, ns, [icons[k] for k in KINDS])
    now = _icons(ns)
    for k in KINDS:
        assert _badge_on(now[k].icon), k
    assert len(_stop_pins(ns)) == len(KINDS)
    # (the first removed, as its right-click does: its icon back to normal, the others still stops)
    first = ns.Nav.stops[1].name
    ns.Nav.RemoveStop(1)
    _redraw(lua, ns)
    now = _icons(ns)
    for k in KINDS:
        name = now[k].name
        assert _badge_on(now[k].icon) == (name != first), (k, name, first)
    ns.Nav.Clear()
    _redraw(lua, ns)
    now = _icons(ns)
    for k in KINDS:
        assert not _badge_on(now[k].icon), k
        assert now[k].icon._shown
    assert not _stop_pins(ns)


def test_a_stop_reached_loses_its_badge(clear):
    lua, ns = clear
    icons = _icons(ns)
    herb, ore = icons["Peacebloom"], icons["Copper Vein"]
    hx, hy = herb.wx, herb.wy
    _set_stops(lua, ns, [herb, ore])
    now = _icons(ns)
    assert _badge_on(now["Peacebloom"].icon) and _badge_on(now["Copper Vein"].icon)
    # (the player walks onto the herb: arrived, the next stop the vein)
    lua.execute(f"AGPS_POS[1], AGPS_POS[2] = {hx}, {hy}")
    for _ in range(8):
        lua.execute("AGPS_T = AGPS_T + 0.5")
        ns.GPS.Update()
    _redraw(lua, ns)
    assert len(ns.Nav.stops) == 1 and ns.Nav.stops[1].name == ORE[2]
    now = _icons(ns)
    assert not _badge_on(now["Peacebloom"].icon)
    assert _badge_on(now["Copper Vein"].icon)
    lua.execute(f"AGPS_POS[1], AGPS_POS[2] = {PLAYER[0]}, {PLAYER[1]}")


def test_a_stop_on_bare_ground_keeps_its_raid_marker_with_no_badge(clear):
    lua, ns = clear
    ns.Nav.SetStops(lua.eval(f"{{ {{ x = {HERE[0] - 150}, y = {HERE[1] - 150}, cont = 1, name = 'Ground' }} }}"),
                    False, "red")
    _redraw(lua, ns)
    (pin,) = _stop_pins(ns)
    assert pin.icon._shown and "RaidTargetingIcon" in str(pin.icon._tex)
    assert not pin.covered and not _badge_on(pin.icon)
    for b in _icons(ns).values():
        assert not _badge_on(b.icon)


def test_an_icons_stop_with_its_icon_not_drawn_shows_the_icon_on_its_pin_with_the_badge(clear):
    lua, ns = clear
    st = ns.settings.gps
    herb = _icons(ns)["Peacebloom"]
    tex = herb.stopTex
    _set_stops(lua, ns, [herb])
    st.layerHerbs = False  # (herbs hidden on the map: the stop's pin draws the herb itself)
    try:
        _redraw(lua, ns)
        assert "Peacebloom" not in _icons(ns)
        (pin,) = _stop_pins(ns)
        assert not pin.covered and pin.icon._shown
        assert str(pin.icon.agpsSrc) == str(tex)
        assert _badge_on(pin.icon)
    finally:
        st.layerHerbs = True
        _redraw(lua, ns)
    (pin,) = _stop_pins(ns)
    assert pin.covered and not pin.icon._shown


def test_the_badge_files_are_whole_pixel_sizes_the_addon_ships(game):
    lua, ns = game
    G = ns.GPS
    from azerothgps import coast
    assert tuple(G.STOP_BADGE_SIZES.values()) == coast.STOP_CHECK_SIZES
    for n in coast.STOP_CHECK_SIZES:
        assert coast.stop_check_file(n).read_bytes() == coast.tga_rgba(coast.stop_check(n)), n
    assert G.StopBadgePx(16) == 6 and G.StopBadgePx(24) == 8 and G.StopBadgePx(32) == 12
    assert G.StopBadgePx(80) == 16


def test_the_minimaps_next_stop_is_its_icon_with_the_badge(clear):
    lua, ns = clear
    G = ns.GPS
    herb = _icons(ns)["Peacebloom"]
    tex = herb.stopTex
    _set_stops(lua, ns, [herb])
    G.Update()  # (the route worked out)
    assert ns.Nav.route
    assert G.UpdateMinimapRoute(True) > 0
    mm = G.minimapRoute.stop
    assert mm._shown
    assert str(mm.agpsSrc) == str(tex)
    assert _badge_on(mm)
    # (a raid marker's stop: no badge there)
    ns.Nav.SetStops(lua.eval(f"{{ {{ x = {HERE[0] - 150}, y = {HERE[1] - 150}, cont = 1, name = 'Ground' }} }}"),
                    False, "red")
    G.Update()
    G.UpdateMinimapRoute(True)
    assert mm._shown and "RaidTargetingIcon" in str(mm._tex) and not _badge_on(mm)
    ns.Nav.SetStops(lua.eval("{ " + _stop_from(_icons(ns)["Peacebloom"]) + " }"), False, "red")
    G.Update()
    G.UpdateMinimapRoute(True)
    assert _badge_on(mm)
    ns.Nav.Clear()
    G.UpdateMinimapRoute(True)
    assert not mm._shown and not _badge_on(mm)
    assert not (mm.ring and mm.ring._shown)
