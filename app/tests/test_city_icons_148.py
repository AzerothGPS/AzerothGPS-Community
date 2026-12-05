"""City icons and the flight masters' icons (1.4.8, Kooki3z: "Would it be possible to toggle the tower icons that mark
cities on the map and adjust their size, as well as the size of the flight master icons?").

Options > Map icons' Show city icons (`layerCityIcons`, also Map Layers' City icons) shows or hides the capitals' tower
icons (GPSFrame's POI kind 5) in the GPS window and in the game's world map; City icon size and Flight master icon size
(`cityIconSize`, `taxiIconSize`, percent, G.ICON_PCT_RANGE) size them, on whole screen pixels, their buttons (the hover
and click area) with them. The defaults leave the map as it was."""

import pytest

from test_map_layers import ZOOM, _draw, _host_world_map, game, gps  # noqa: F401  (the fixtures)

CITY, TAXI = 5, 1


def _buttons(lua, ns, kind):
    """The first map's shown icon buttons of POI `kind` (its canvas's own)."""
    mine = lua.eval("""function(w, c)
      local p = w
      while p do
        if rawequal(p, c) then return true end
        p = p.GetParent and p:GetParent() or nil
      end
      return false
    end""")
    c = ns.GPS.Canvas()
    return [w for w in lua.eval("AGPS_WIDGETS").values()
            if w._shown and mine(w, c) and w.kind == kind and w.wx is not None]


def _ppu(lua, ns, b):
    return ns.PixelsPerUnit(b.GetEffectiveScale(b))


def _redraw(lua, ns):
    ns.GPS.LayersChanged()
    _draw(lua, ns.GPS)


@pytest.fixture
def icons(gps):
    lua, ns = gps
    st = ns.settings.gps
    # (a 1440p screen: 1.875 pixels a UI unit, so whole pixels aren't whole units)
    old = lua.eval("GetPhysicalScreenSize")
    lua.execute("GetPhysicalScreenSize = function() return 2560, 1440 end")
    was = {k: st[k] for k in ("layerCityIcons", "cityIconSize", "taxiIconSize", "iconSize")}
    st.layerCityIcons, st.cityIconSize, st.taxiIconSize = None, None, None
    yield lua, ns
    lua.globals().GetPhysicalScreenSize = old
    for k, v in was.items():
        st[k] = v
    ns.GPS.LayersChanged()


def test_the_defaults_leave_the_map_as_it_was(icons):
    lua, ns = icons
    G, D = ns.GPS, ns.DEFAULTS.gps
    assert D.layerCityIcons is True and D.cityIconSize == 100 and D.taxiIconSize == 100
    assert G.IconPct("cityIconSize") == 100 and G.IconPct("taxiIconSize") == 100
    _redraw(lua, ns)
    k = G.PoiScale()
    cities, taxis = _buttons(lua, ns, CITY), _buttons(lua, ns, TAXI)
    assert cities and taxis
    # (the sizes they always had: 20 and 16 UI units times Icon size, as G.PoiSize set them)
    assert all(abs(b._w - 20 * k) < 1e-9 and abs(b._h - 20 * k) < 1e-9 for b in cities)
    assert all(abs(b._w - 16 * k) < 1e-9 and abs(b._h - 16 * k) < 1e-9 for b in taxis)
    # (at 100 the same path as before: nothing snapped)
    b = lua.eval("CreateFrame('Button')")
    assert G.PoiSizePct(b, 20, 100, G.Canvas()) is False and abs(b._w - 20 * G.poiScaleNow) < 1e-9


def test_the_toggle_hides_and_shows_the_city_icons_in_the_gps_window(icons):
    lua, ns = icons
    st = ns.settings.gps
    _redraw(lua, ns)
    before = len(_buttons(lua, ns, CITY))
    assert before > 0
    st.layerCityIcons = False
    _redraw(lua, ns)
    assert len(_buttons(lua, ns, CITY)) == 0
    assert len(_buttons(lua, ns, TAXI)) > 0  # (only the city icons)
    st.layerCityIcons = True
    _redraw(lua, ns)
    assert len(_buttons(lua, ns, CITY)) == before


def test_the_toggle_hides_and_shows_the_city_icons_in_the_world_map(icons):
    lua, ns = icons
    st = ns.settings.gps
    _host_world_map(lua, ns)
    st.zoom = ZOOM
    _redraw(lua, ns)
    before = len(_buttons(lua, ns, CITY))
    assert before > 0
    st.layerCityIcons = False
    _redraw(lua, ns)
    assert len(_buttons(lua, ns, CITY)) == 0
    st.layerCityIcons = True
    _redraw(lua, ns)
    assert len(_buttons(lua, ns, CITY)) == before


def test_the_options_controls_and_the_map_layers_toggle(icons):
    lua, ns = icons
    O, G = ns.Options, ns.GPS
    O.Show()
    found = {str(c.key): c for c in O.settingControls.values() if not c.mirror}
    for key in ("layerCityIcons", "cityIconSize", "taxiIconSize"):
        assert key in found and str(found[key].page) == "Layers", key
        assert O.NEW_TAGS[key] == "1.4.8"
    # (the Map Layers' City icons is the same setting)
    assert str(G.layerById["cityIcons"].key) == "layerCityIcons" and G.LayerOn("cityIcons")
    assert "cityIcons" in list(G.LAYER_GROUPS[3].layers.values())
    # (the sliders gray while their icons are hidden)
    ns.settings.gps.layerCityIcons = False
    O.Apply()
    assert found["cityIconSize"].control.agpsOn is False
    ns.settings.gps.layerCityIcons = True
    O.Apply()
    assert found["cityIconSize"].control.agpsOn is True


@pytest.mark.parametrize("world_map", [False, True])
@pytest.mark.parametrize("key,kind,units,pct", [("cityIconSize", CITY, 20, 200), ("cityIconSize", CITY, 20, 50),
                                                 ("taxiIconSize", TAXI, 16, 150), ("taxiIconSize", TAXI, 16, 70)])
def test_the_sizes_apply_on_whole_pixels_with_the_hit_area(icons, world_map, key, kind, units, pct):
    lua, ns = icons
    G, st = ns.GPS, ns.settings.gps
    if world_map:
        _host_world_map(lua, ns)
        st.zoom = ZOOM
    st[key] = pct
    _redraw(lua, ns)
    bs = _buttons(lua, ns, kind)
    assert bs
    for b in bs:
        ppu = _ppu(lua, ns, b)
        px = b._w * ppu
        want = units * G.PoiScale() * pct / 100 * ppu
        # (square, an even number of whole pixels, the nearest to the size asked)
        assert abs(b._w - b._h) < 1e-9
        assert abs(px - round(px)) < 1e-6 and round(px) % 2 == 0
        assert abs(px - want) <= 1 + 1e-6, (px, want)
        # (the icon fills its button, PoiButton's SetAllPoints: the hover and click area is the icon's size)
    # (the other kind keeps its size)
    other, ounits = (TAXI, 16) if kind == CITY else (CITY, 20)
    assert all(abs(o._w - ounits * G.PoiScale()) < 1e-9 for o in _buttons(lua, ns, other))


def test_the_percent_is_kept_in_its_range():
    pytest.importorskip("lupa.lua51")
    from azerothgps.gameharness import start
    lua, ns = start()
    G, st = ns.GPS, ns.settings.gps
    lo, hi, step = (G.ICON_PCT_RANGE[i] for i in (1, 2, 3))
    assert (lo, hi, step) == (50, 200, 10)
    for v, want in ((None, 100), ("x", 100), (10, 50), (500, 200), (149.6, 150), (100, 100)):
        st.cityIconSize = v
        assert G.IconPct("cityIconSize") == want, v
