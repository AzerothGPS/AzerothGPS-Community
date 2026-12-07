"""Route color and the first stop's raid icon (1.4.9, Kooki3z 2026-12-06).

"can we add an option here in route color for pink for the first one, also a setting "Match raid icon" and this be the
new default setting which keeps the blue square anyway. Remove blue from the dropdown. So 3 options, Raid icon color,
pink, or rainbow. Also, add a new section to allow players to start with another raid icon and its route color in the
raid icon rotation instead of square."

- Options > Map's Route color: Match raid icon (the default), Pink, Rainbow, in that order. `routeColor` keeps its
  key; 1.4.8's "blue" (and nothing saved, or a value no version had) is Match raid icon, Rainbow stays.
- Match raid icon: each leg in the color of the stop it leads to; a lone stop with the square keeps the usual blues, so
  nobody on the defaults sees a change. A stop drawn with a map icon (the green check) keeps its rotation's color.
- First stop's raid icon (`firstStopMarker`, square by default): the rotation starts there and wraps round in the usual
  order (square, star, triangle, diamond, moon, circle); cross or skull first, then the usual six.
- Pink and Rainbow don't change with the first icon. The map, the GPS map in the world map and the minimap's line.
- "For all stops" under Route color (`routeColorAllStops`, off by default; Kooki3z 2026-12-06): off, Pink or Rainbow is
  the first stop's leg only, the legs after it match their raid icons; ticked, every leg. Gray with Match raid icon.
"""

import pytest

pytest.importorskip("lupa.lua51")

BLUE = "0.05,0.28,0.85"  # (the usual route blue, GPSFrame's ROAD_COLORS[3])
PINK = "1.00,0.40,0.78"  # Nav.PINK
MM_BLUE = "0.30,0.80,1.00"  # (the minimap's usual light blue, G.MINIMAP_ROUTE_COLOR)
STAR, CIRCLE, DIAMOND, TRIANGLE, MOON, SQUARE, CROSS, SKULL = range(1, 9)
NEAR = (2050, 520)  # (stops near the harness player, Tirisfal: the map at zoom 600 shows their legs)
NEXT = (2150, 420)


@pytest.fixture(scope="module")
def game():
    from azerothgps.gameharness import start

    lua, ns = start()
    ns.Nav.FUN = False
    return lua, ns


@pytest.fixture
def st(game):
    lua, ns = game
    s = ns.settings.gps
    was = (s.routeColor, s.firstStopMarker, s.routeSlopeShade, s.zoom, s.minimapRoute, s.fastestOrder,
           s.routeColorAllStops)
    s.fastestOrder = False  # (the stops in the order given)
    s.routeSlopeShade = False  # (the colors as they are, not lighter uphill)
    s.zoom = 600
    try:
        yield s
    finally:
        (s.routeColor, s.firstStopMarker, s.routeSlopeShade, s.zoom, s.minimapRoute, s.fastestOrder,
         s.routeColorAllStops) = was
        ns.Looks.Apply()
        ns.Nav.Clear()


def _hex(c):
    return "%.2f,%.2f,%.2f" % (c[1], c[2], c[3])


def _marker(ns, m):
    return _hex(ns.Nav.MARKER_COLORS[m])


def _has(ns, colors, m):
    """Marker `m`'s color on the map: on the roads, or its darker shade off them."""
    c = ns.Nav.MARKER_COLORS[m]
    return _marker(ns, m) in colors or "%.2f,%.2f,%.2f" % (c[1] * 0.7, c[2] * 0.7, c[3] * 0.7) in colors


def _colors(lua):
    return {str(w._vc) if w._vc else str(w._tex).replace("color:", "") for w in lua.eval("AGPS_WIDGETS").values()
            if w._kind == "Line" and w._shown}


def _minimap(ns):
    G = ns.GPS
    n = G.UpdateMinimapRoute(True)
    return {str(G.minimapRoute.lines[i]._tex).replace("color:", "")[:14] for i in range(1, n + 1)}


def _route(lua, ns, *stops, icons=None):
    """The stops (with their raid icons, or the rotation's), routed and drawn: the map's line colors."""
    N = ns.Nav
    N.Clear()
    rows = []
    for i, (x, y) in enumerate(stops):
        icon = f", icon = {icons[i]}" if icons else ""
        rows.append(f"{{ x = {x}, y = {y}, cont = 0, name = 'stop {i + 1}'{icon} }}")
    N.SetStops(lua.eval("{ " + ", ".join(rows) + " }"), False, "red")
    ns.Looks.Apply()
    for t in range(4):
        lua.execute("AGPS_T = (AGPS_T or 2000) + 1")
        ns.GPS.Update()
    assert N.route
    return _colors(lua)


def _icons(ns):
    return [ns.Nav.stops[i].icon for i in range(1, len(ns.Nav.stops) + 1)]


# --- the choices ---------------------------------------------------------------------------------------------------

def test_route_color_has_four_choices_in_order_and_no_blue(game):
    lua, ns = game
    c = ns.Options.SettingSpec("routeColor")
    opts = [c.control.options[i] for i in range(1, len(c.control.options) + 1)]
    assert [str(o.value) for o in opts] == ["marker", "pink", "black", "rainbow"]
    assert [str(o.text) for o in opts] == ["Match raid icon", "Pink", "Black", "Rainbow"]
    assert list(ns.Nav.ROUTE_COLORS.values()) == ["marker", "pink", "black", "rainbow"]


def test_the_defaults_are_match_raid_icon_and_the_square(game):
    lua, ns = game
    assert ns.DEFAULTS.gps.routeColor == "marker" and ns.DEFAULTS.gps.firstStopMarker == SQUARE
    assert ns.Nav.RouteColorMode() == "marker" and ns.Nav.FirstMarker() == SQUARE


def test_first_stops_raid_icon_lists_six_with_their_icons_no_cross_or_skull(game):
    # (Kooki3z 2026-12-06: "cross and skull shouldn't be in the list at all")
    lua, ns = game
    c = ns.Options.SettingSpec("firstStopMarker")
    assert c is not None and str(c.page) == "Map"
    opts = [c.control.options[i] for i in range(1, len(c.control.options) + 1)]
    assert [o.value for o in opts] == [STAR, CIRCLE, DIAMOND, TRIANGLE, MOON, SQUARE]
    for m, o in zip(range(1, 7), opts):
        assert f"UI-RaidTargetingIcon_{m}:" in str(o.text)
    assert [str(o.text).split("|t ")[1] for o in opts] == ["Star", "Circle", "Diamond", "Triangle", "Moon", "Square"]
    # (right after Route color, in the same section)
    keys = [str(c.key) for c in ns.Options.settingControls.values()]
    assert keys.index("routeColorAllStops") == keys.index("routeColor") + 1
    assert keys.index("firstStopMarker") == keys.index("routeColor") + 2


def test_new_strings_are_in_every_language():
    import pathlib
    import re

    root = pathlib.Path(__file__).resolve().parents[2] / "addon" / "AzerothGPS" / "Locales"
    keys = ["Match raid icon", "Pink", 'The way to your first stop is pink, or the whole route with \\"For all stops\\".',
            "First stop's raid icon", "For all stops", "Black",
            'The way to your first stop is black, or the whole route with \\"For all stops\\".',
            "Use this color for every part of the route. Unticked, only the way to your first stop takes it, and the rest "
            "match their raid icons.",
            "Each part of the route takes the color of the raid icon on the stop it leads to. A single stop with the "
            "square keeps the usual blue."]
    langs = [p for p in root.glob("*.lua") if p.name != "Locales.lua"]
    assert len(langs) == 10
    for p in langs:
        text = p.read_text(encoding="utf-8")
        for k in keys:
            assert re.search(r'^L\["' + re.escape(k) + r'"\] = "', text, re.M), (p.name, k)
        assert 'L["The raid icon your first stop gets.' in text, p.name


# --- migration -----------------------------------------------------------------------------------------------------

def test_saved_route_colors_move_to_match_raid_icon_and_rainbow_stays():
    from azerothgps.gameharness import start

    lua, ns = start(saved='AzerothGPSDB = { settings = { gps = { routeColor = "blue" } }, profiles = { '
                          'Rain = { gps = { routeColor = "rainbow" } }, Pink = { gps = { routeColor = "pink" } }, '
                          'Odd = { gps = { routeColor = "gold", firstStopMarker = 12 } }, '
                          'Skull = { gps = { firstStopMarker = 8 } }, Cross = { gps = { firstStopMarker = 7 } }, '
                          'Moon = { gps = { firstStopMarker = 5 } }, Black = { gps = { routeColor = "black" } }, '
                          'Empty = { gps = {} } } }')
    P = ns.db.profiles
    assert ns.settings.gps.routeColor == "marker"  # (Blue: Match raid icon)
    assert P.Rain.gps.routeColor == "rainbow" and P.Pink.gps.routeColor == "pink"
    assert P.Odd.gps.routeColor == "marker" and P.Odd.gps.firstStopMarker is None
    assert P.Black.gps.routeColor == "black"
    # (cross and skull aren't offered any more: the square; a moon stays)
    assert P.Skull.gps.firstStopMarker is None and P.Cross.gps.firstStopMarker is None
    assert P.Moon.gps.firstStopMarker == MOON
    ns.UseProfile("Skull")
    assert ns.settings.gps.firstStopMarker == SQUARE and ns.Nav.FirstMarker() == SQUARE
    assert P.Empty.gps.routeColor is None  # (nothing saved: the default fills it)
    ns.UseProfile("Empty")
    assert ns.settings.gps.routeColor == "marker" and ns.settings.gps.firstStopMarker == SQUARE
    ns.UseProfile("Rain")
    assert ns.Nav.RouteColorMode() == "rainbow"


def test_nothing_saved_is_match_raid_icon():
    from azerothgps.gameharness import start

    lua, ns = start(saved="AzerothGPSDB = { settings = { gps = {} } }")
    assert ns.settings.gps.routeColor == "marker" and ns.settings.gps.firstStopMarker == SQUARE


def test_an_old_value_read_before_the_fix_still_draws_as_match_raid_icon(game, st):
    lua, ns = game
    st.routeColor = "blue"
    assert ns.Nav.RouteColorMode() == "marker"
    assert ns.Looks.RouteLook() is None


# --- the rotation --------------------------------------------------------------------------------------------------

def test_the_rotation_starts_at_the_square_by_default(game, st):
    lua, ns = game
    st.firstStopMarker = SQUARE
    assert [ns.Nav.MarkerFor(k) for k in range(1, 8)] == [SQUARE, STAR, TRIANGLE, DIAMOND, MOON, CIRCLE, SQUARE]


@pytest.mark.parametrize("first,order", [
    (TRIANGLE, [TRIANGLE, DIAMOND, MOON, CIRCLE, SQUARE, STAR, TRIANGLE]),
    (CIRCLE, [CIRCLE, SQUARE, STAR, TRIANGLE, DIAMOND, MOON, CIRCLE]),  # (wraps round at once)
    (STAR, [STAR, TRIANGLE, DIAMOND, MOON, CIRCLE, SQUARE, STAR]),
    (MOON, [MOON, CIRCLE, SQUARE, STAR, TRIANGLE, DIAMOND, MOON]),
])
def test_the_rotation_starts_at_the_chosen_icon_and_wraps_round(game, st, first, order):
    lua, ns = game
    st.firstStopMarker = first
    assert [ns.Nav.MarkerFor(k) for k in range(1, len(order) + 1)] == order


@pytest.mark.parametrize("first", [STAR, CIRCLE, DIAMOND, TRIANGLE, MOON, SQUARE])
def test_the_rotation_never_reaches_cross_or_skull(game, st, first):
    lua, ns = game
    st.firstStopMarker = first
    icons = [ns.Nav.MarkerFor(k) for k in range(1, 25)]
    assert CROSS not in icons and SKULL not in icons and icons[:6] == icons[6:12]


def test_placed_stops_take_the_rotation_from_the_chosen_icon(game, st):
    lua, ns = game
    N = ns.Nav
    st.firstStopMarker = MOON
    assert N.NextMarker(lua.table()) == MOON
    N.SetStops(lua.eval("{ { x = 2050, y = 520, cont = 0 }, { x = 2150, y = 420, cont = 0 }, "
                        "{ x = 2250, y = 420, cont = 0 } }"), False, "red")
    assert _icons(ns) == [MOON, CIRCLE, SQUARE]
    assert N.NextMarker(N.stops) == STAR
    # (the first stop reached: its icon is free again, the next one placed takes the first free in the rotation)
    reached = lua.eval("{ { icon = %d }, { icon = %d } }" % (CIRCLE, SQUARE))
    assert N.NextMarker(reached) == MOON


def test_a_bad_saved_first_icon_reads_as_the_square(game, st):
    lua, ns = game
    for bad in (0, 9, 2.5, "x", CROSS, SKULL):
        st.firstStopMarker = bad
        assert ns.Nav.FirstMarker() == SQUARE


# --- the colors on the map -----------------------------------------------------------------------------------------

def test_default_lone_square_stop_is_the_usual_blue(game, st):
    lua, ns = game
    st.routeColor, st.firstStopMarker = "marker", SQUARE
    colors = _route(lua, ns, NEAR)
    assert BLUE in colors and not _has(ns, colors, SQUARE)
    assert MM_BLUE in _minimap(ns)


def test_a_lone_stop_with_another_first_icon_takes_its_color(game, st):
    lua, ns = game
    st.routeColor, st.firstStopMarker = "marker", TRIANGLE
    colors = _route(lua, ns, NEAR)
    assert _icons(ns) == [TRIANGLE]
    assert _has(ns, colors, TRIANGLE) and BLUE not in colors
    assert _marker(ns, TRIANGLE) in _minimap(ns)


def test_each_leg_is_the_color_of_the_stop_it_leads_to(game, st):
    lua, ns = game
    st.routeColor, st.firstStopMarker = "marker", SQUARE
    colors = _route(lua, ns, NEAR, NEXT)
    assert _icons(ns) == [SQUARE, STAR]
    assert _has(ns, colors, SQUARE) and _has(ns, colors, STAR)
    # (the minimap: the way to the next stop only, the square's leg)
    mm = _minimap(ns)
    assert MM_BLUE in mm and _marker(ns, STAR) not in mm


def test_leg_colors_follow_the_chosen_first_icon(game, st):
    lua, ns = game
    st.routeColor, st.firstStopMarker = "marker", MOON
    colors = _route(lua, ns, NEAR, NEXT)
    assert _icons(ns) == [MOON, CIRCLE]
    assert _has(ns, colors, MOON) and _has(ns, colors, CIRCLE) and not _has(ns, colors, SQUARE)


def test_an_icon_stop_with_the_check_keeps_its_rotation_color(game, st):
    # (since 1.4.9's stop-check badge a stop made from a map icon shows its icon and a green check, not a marker: its
    # leg still takes the color of its rotation slot)
    lua, ns = game
    N = ns.Nav
    st.routeColor, st.firstStopMarker = "marker", SQUARE
    N.Clear()
    N.SetStops(lua.eval("{ { x = 2050, y = 520, cont = 0, name = 'Inn', tex = 'Interface\\\\Icons\\\\INV_Misc_Bag_08' }, "
                        "{ x = 2150, y = 420, cont = 0, name = 'Vendor', tex = 'Interface\\\\Icons\\\\INV_Misc_Bag_08' } }"),
               False, "red")
    for _ in range(4):
        lua.execute("AGPS_T = (AGPS_T or 2000) + 1")
        ns.GPS.Update()
    assert _icons(ns) == [SQUARE, STAR] and N.stops[1].tex
    assert _has(ns, _colors(lua), SQUARE) and _has(ns, _colors(lua), STAR)
    assert lua.eval("rawequal")(N.StopLegColor(N.stops[2], True), N.MARKER_COLORS[STAR])


def test_for_all_stops_is_off_by_default_and_gray_with_match_raid_icon(game, st):
    lua, ns = game
    O = ns.Options
    assert ns.DEFAULTS.gps.routeColorAllStops is False and ns.Nav.RouteAllStops() is False
    c = O.SettingSpec("routeColorAllStops")
    assert c is not None and str(c.page) == "Map"
    for mode, on in (("marker", False), ("pink", True), ("black", True), ("rainbow", True), ("marker", False)):
        st.routeColor = mode
        O.Refresh()
        assert c.control.agpsOn is on, mode


@pytest.mark.parametrize("first", [SQUARE, TRIANGLE, MOON])
def test_pink_first_stop_only_the_rest_match_their_icons(game, st, first):
    lua, ns = game
    st.routeColor, st.firstStopMarker, st.routeColorAllStops = "pink", first, False
    one = _route(lua, ns, NEAR)  # (a lone stop: its leg is the first, all pink)
    assert PINK in one and BLUE not in one and not _has(ns, one, first)
    assert PINK in _minimap(ns)
    two = _route(lua, ns, NEAR, NEXT)
    second = ns.Nav.stops[2].icon
    assert PINK in two and not _has(ns, two, first) and _has(ns, two, second)


@pytest.mark.parametrize("first", [SQUARE, TRIANGLE, MOON])
def test_pink_for_all_stops_is_pink_everywhere_whatever_the_first_icon(game, st, first):
    lua, ns = game
    st.routeColor, st.firstStopMarker, st.routeColorAllStops = "pink", first, True
    one = _route(lua, ns, NEAR)
    assert PINK in one and BLUE not in one and not _has(ns, one, first)
    assert PINK in _minimap(ns)
    two = _route(lua, ns, NEAR, NEXT)
    second = ns.Nav.stops[2].icon
    assert PINK in two and not _has(ns, two, first) and not _has(ns, two, second)


def _rainbow(ns):
    G = ns.GPS
    return {"%.2f,%.2f,%.2f" % tuple(G.RAINBOW[s][k] for k in (1, 2, 3))
            for i in range(1, G.RAINBOW_STEPS + 1) for s in (i, -i)}


@pytest.mark.parametrize("first", [SQUARE, TRIANGLE, MOON])
def test_rainbow_first_stop_only_the_rest_match_their_icons(game, st, first):
    lua, ns = game
    rainbow = _rainbow(ns)
    st.routeColor, st.firstStopMarker, st.routeColorAllStops = "rainbow", first, False
    one = _route(lua, ns, NEAR)
    assert len(one & rainbow) >= 2 and BLUE not in one
    two = _route(lua, ns, NEAR, NEXT)
    assert len(two & rainbow) >= 2 and not _has(ns, two - rainbow, first)
    assert _has(ns, two - rainbow, ns.Nav.stops[2].icon)
    assert MM_BLUE in _minimap(ns)  # (the minimap's line as before)


@pytest.mark.parametrize("first", [SQUARE, TRIANGLE, MOON])
def test_rainbow_for_all_stops_is_the_rainbow_everywhere_whatever_the_first_icon(game, st, first):
    lua, ns = game
    rainbow = _rainbow(ns)
    st.routeColor, st.firstStopMarker, st.routeColorAllStops = "rainbow", first, True
    one = _route(lua, ns, NEAR)
    assert len(one & rainbow) >= 2 and BLUE not in one
    two = _route(lua, ns, NEAR, NEXT)
    assert len(two & rainbow) >= 2 and not _has(ns, two - rainbow, first)
    assert not _has(ns, two - rainbow, ns.Nav.stops[2].icon)
    assert MM_BLUE in _minimap(ns)


BLACK, BLACK_RIDE = "0.06,0.06,0.06", "0.30,0.30,0.30"  # Nav.BLACK, Nav.BLACK_RIDE


@pytest.mark.parametrize("first", [SQUARE, TRIANGLE, MOON])
def test_black_first_stop_only_the_rest_match_their_icons(game, st, first):
    lua, ns = game
    st.routeColor, st.firstStopMarker, st.routeColorAllStops = "black", first, False
    one = _route(lua, ns, NEAR)
    assert BLACK in one and BLUE not in one and not _has(ns, one, first)
    assert BLACK in _minimap(ns)
    two = _route(lua, ns, NEAR, NEXT)
    assert BLACK in two and not _has(ns, two, first) and _has(ns, two, ns.Nav.stops[2].icon)


@pytest.mark.parametrize("first", [SQUARE, TRIANGLE, MOON])
def test_black_for_all_stops_is_black_everywhere(game, st, first):
    lua, ns = game
    st.routeColor, st.firstStopMarker, st.routeColorAllStops = "black", first, True
    one = _route(lua, ns, NEAR)
    assert BLACK in one and BLUE not in one
    two = _route(lua, ns, NEAR, NEXT)
    assert BLACK in two and not _has(ns, two, first) and not _has(ns, two, ns.Nav.stops[2].icon)
    assert ns.Looks.RouteLook().every and _hex(ns.Looks.RouteLook().shade) == BLACK_RIDE  # (rides a dark gray)


def test_the_world_map_window_gets_the_same_look(game, st):
    lua, ns = game
    st.routeColor = "pink"
    ns.Looks.Apply()
    c = ns.mapClone
    if c:
        assert c.ownRouteLook is ns.GPS.ownRouteLook and c.ownRouteLook.every
    st.routeColor = "marker"
    ns.Looks.Apply()
    if c:
        assert c.ownRouteLook is None
