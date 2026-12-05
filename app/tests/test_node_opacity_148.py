"""Herb and ore icon opacity (1.4.8, Kooki3z 2026-12-05: opacity sliders for the herb icons and the ore icons).

Options > Map icons' Herb icon opacity and Ore icon opacity (`herbIconOpacity`, `oreIconOpacity`, percent,
G.NODE_ALPHA_RANGE) fade the gathering nodes' icons (Layers.Marks' `node`, GPSFrame's G.NodeAlpha) in the GPS window,
in the game's world map and on the minimap. Only the icons' alpha: the other icons, the sizes and the art stay as they
were, and the defaults leave the map as it was."""

import pytest

from test_map_layers import _draw, _host_world_map, game, gps  # noqa: F401  (the fixtures)

MARK = 4  # (GPSFrame's DrawPois kind for a Layers mark: herbs and ore among them)


def _buttons(lua, ns, node):
    """The first map's shown icon buttons of the gathering node kind `node` ("herb", "ore")."""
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
            if w._shown and mine(w, c) and w.kind == MARK and w.node == node and w.wx is not None]


def _alphas(lua, ns, node):
    return {(round(b.wx, 1), round(b.wy, 1)): b._alpha for b in _buttons(lua, ns, node)}


def _redraw(lua, ns):
    ns.GPS.ApplySettings()  # (as the Options window's Apply: settings drive what's drawn, G.drawVersion)
    ns.GPS.LayersChanged()
    _draw(lua, ns.GPS)


@pytest.fixture
def nodes(gps):
    """A herb and a vein beside the player, both layers on, the opacities unset."""
    lua, ns = gps
    st, db = ns.settings.gps, ns.db
    was = {k: st[k] for k in ("herbIconOpacity", "oreIconOpacity", "layerHerbs", "layerOre", "nodeFilter", "zoom")}
    saved_nodes = db.nodes
    db.nodes = lua.eval("{}")
    st.herbIconOpacity, st.oreIconOpacity = None, None
    st.layerHerbs, st.layerOre, st.nodeFilter = True, True, lua.eval("{}")
    st.zoom = 400
    x, y, cont = tuple(ns.Geo.PlayerWorld())[:3]
    ns.Layers.AddNode(cont, x + 30, y, "Peacebloom", "herb")
    ns.Layers.AddNode(cont, x, y + 30, "Copper Vein", "ore")
    yield lua, ns
    db.nodes = saved_nodes
    for k, v in was.items():
        st[k] = v
    ns.GPS.LayersChanged()


def test_the_defaults_leave_the_icons_as_they_were(nodes):
    lua, ns = nodes
    G, D = ns.GPS, ns.DEFAULTS.gps
    assert D.herbIconOpacity == 100 and D.oreIconOpacity == 100
    assert G.NodeAlpha("herb") == 1 and G.NodeAlpha("ore") == 1
    assert G.NodeAlpha(None) == 1 and G.NodeAlpha("quest") == 1  # (only herbs and ore)
    _redraw(lua, ns)
    for node in ("herb", "ore"):
        bs = _buttons(lua, ns, node)
        assert bs, node
        assert all(b._alpha > 0 for b in bs)


@pytest.mark.parametrize("world_map", [False, True])
def test_the_opacity_fades_only_its_own_icons_on_both_maps(nodes, world_map):
    lua, ns = nodes
    st = ns.settings.gps
    if world_map:
        _host_world_map(lua, ns)
        st.zoom = 400
    _redraw(lua, ns)
    herbs, ores = _alphas(lua, ns, "herb"), _alphas(lua, ns, "ore")
    assert herbs and ores
    st.herbIconOpacity = 40
    _redraw(lua, ns)
    faded = _alphas(lua, ns, "herb")
    assert faded.keys() == herbs.keys()
    assert all(abs(faded[k] - herbs[k] * 0.4) < 1e-6 for k in herbs), (faded, herbs)
    assert _alphas(lua, ns, "ore") == ores  # (the ore as it was)
    st.oreIconOpacity = 70
    _redraw(lua, ns)
    ofaded = _alphas(lua, ns, "ore")
    assert all(abs(ofaded[k] - ores[k] * 0.7) < 1e-6 for k in ores), (ofaded, ores)
    # (back to 100: as before)
    st.herbIconOpacity, st.oreIconOpacity = 100, 100
    _redraw(lua, ns)
    assert _alphas(lua, ns, "herb") == herbs and _alphas(lua, ns, "ore") == ores


def test_the_other_icons_and_the_sizes_stay(nodes):
    lua, ns = nodes
    st = ns.settings.gps

    def others():
        mine = lua.eval("""function(w, c)
          local p = w
          while p do
            if rawequal(p, c) then return true end
            p = p.GetParent and p:GetParent() or nil
          end
          return false
        end""")
        c = ns.GPS.Canvas()
        return sorted((round(w.wx, 1), round(w.wy, 1), w.kind, round((w._alpha if w._alpha is not None else 1), 6))
                      for w in lua.eval("AGPS_WIDGETS").values()
                      if w._shown and mine(w, c) and w.kind is not None and w.wx is not None and w.node is None)

    def sizes():
        return sorted((round(b._w, 6), round(b._h, 6)) for n in ("herb", "ore") for b in _buttons(lua, ns, n))

    _redraw(lua, ns)
    before, size = others(), sizes()
    assert before and size
    st.herbIconOpacity, st.oreIconOpacity = 10, 10
    _redraw(lua, ns)
    assert others() == before and sizes() == size


def test_the_minimap_icons_take_the_opacity(nodes):
    lua, ns = nodes
    G, st = ns.GPS, ns.settings.gps
    x, y, cont = tuple(ns.Geo.PlayerWorld())[:3]

    def alphas():
        out = {}
        for e in G.MinimapIconList(x, y, cont, 400).values():
            if str(e[4]) in ("Peacebloom", "Copper Vein") or str(e.name) in ("Peacebloom", "Copper Vein"):
                out[str(e.name)] = e[9]
        return out

    assert alphas() == {"Peacebloom": 1, "Copper Vein": 1}
    st.herbIconOpacity, st.oreIconOpacity = 25, 60
    a = alphas()
    assert abs(a["Peacebloom"] - 0.25) < 1e-9 and abs(a["Copper Vein"] - 0.6) < 1e-9


def test_the_options_sliders(nodes):
    lua, ns = nodes
    O, st = ns.Options, ns.settings.gps
    O.Show()
    found = {str(c.key): c for c in O.settingControls.values() if not c.mirror}
    for key in ("herbIconOpacity", "oreIconOpacity"):
        assert key in found and str(found[key].page) == "Layers", key
        assert O.NEW_TAGS[key] == "1.4.8"
    # (each grays while its icons are hidden)
    for key, layer in (("herbIconOpacity", "layerHerbs"), ("oreIconOpacity", "layerOre")):
        st[layer] = False
        O.Apply()
        assert found[key].control.agpsOn is False, key
        st[layer] = True
        O.Apply()
        assert found[key].control.agpsOn is True, key


def test_the_percent_is_kept_in_its_range():
    pytest.importorskip("lupa.lua51")
    from azerothgps.gameharness import start
    lua, ns = start()
    G, st = ns.GPS, ns.settings.gps
    lo, hi, step = (G.NODE_ALPHA_RANGE[i] for i in (1, 2, 3))
    assert (lo, hi, step) == (10, 100, 5)
    for v, want in ((None, 100), ("x", 100), (0, 10), (5, 10), (500, 100), (44.6, 45), (100, 100)):
        st.oreIconOpacity = v
        assert G.NodeAlphaPct("oreIconOpacity") == want, v
    st.oreIconOpacity = 50
    assert G.NodeAlpha("ore") == 0.5 and G.NodeAlpha("herb") == 1
