"""Herbs and ore down in a cave at half opacity (1.4.11, Kooki3z 2026-12-11: "for nodes in caves even outside of
farming routing being set, set those to 50% opacity as well").

The Herbs and Ore map layers (Layers.Marks' 17th, `cave`: Lay.NodeInCave) draw a node down in a cave at
Lay.CAVE_NODE_ALPHA, no farming loop running: in the GPS window, in the game's world map and on the minimap. The
others as they were; the cave's icons still take the mouse. Each spot is looked up once (Lay.caveMemo)."""

import pytest

from test_map_layers import _draw, _host_world_map, game, gps  # noqa: F401  (the fixtures)

MARK = 4  # (GPSFrame's DrawPois kind for a Layers mark)
CONT = 0
# (Kooki3z's own Iron Deposits by the Drywhisker gorge, Arathi Highlands: one well inside the cave's tunnels, one on
# the gorge's open floor)
CAVE = (-955.6, -3934.5)
OPEN = (-1009.3, -3714.3)
HERE = (-985.0, -3830.0)  # (the player: between them)


def _buttons(lua, ns):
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
            if w._shown and mine(w, c) and w.kind == MARK and w.node == "ore" and w.wx is not None]


def _near(table, p):
    k = min(table, key=lambda q: (q[0] - p[0]) ** 2 + (q[1] - p[1]) ** 2)
    assert (k[0] - p[0]) ** 2 + (k[1] - p[1]) ** 2 < 4, (k, p)
    return table[k]


@pytest.fixture
def caves(gps):
    lua, ns = gps
    st, db = ns.settings.gps, ns.db
    was = {k: st[k] for k in ("layerHerbs", "layerOre", "nodeFilter", "zoom", "oreIconOpacity")}
    saved_nodes = db.nodes
    db.nodes = lua.eval("{}")
    st.layerHerbs, st.layerOre, st.nodeFilter, st.oreIconOpacity = True, True, lua.eval("{}"), None
    st.zoom = 400
    lua.execute(f"AGPS_POS = {{ {HERE[0]}, {HERE[1]}, 0 }}")
    for p in (CAVE, OPEN):
        ns.Layers.AddNode(CONT, p[0], p[1], "Iron Deposit", "ore")
    assert not ns.Nav.loop  # (no farming loop)
    yield lua, ns
    ns.Layers.CAVE_NODE_ALPHA = 0.5
    db.nodes = saved_nodes
    for k, v in was.items():
        st[k] = v
    lua.execute("AGPS_POS = nil")
    ns.GPS.LayersChanged()


def test_the_lookup_and_its_memo(caves):
    lua, ns = caves
    Lay = ns.Layers
    assert Lay.NodeInCave(CONT, *CAVE) is True
    assert Lay.NodeInCave(CONT, *OPEN) is False
    assert Lay.NodeInCave(CONT, -5000.0, -5000.0) is False  # (no cave grid there)
    # (a node asked once: the router not asked again while the continent's grids stay as they are)
    c, o = lua.eval("{}"), lua.eval("{}")
    assert Lay.NodeInCave(CONT, CAVE[0], CAVE[1], c) is True and Lay.NodeInCave(CONT, OPEN[0], OPEN[1], o) is False
    R = ns.Router
    real = R.InCaveGrid
    calls = lua.eval("{ n = 0 }")
    R.InCaveGrid = lua.eval("function(t, f) return function(...) t.n = t.n + 1 return f(...) end end")(calls, real)
    try:
        for _ in range(5):
            assert Lay.NodeInCave(CONT, CAVE[0], CAVE[1], c) is True
            assert Lay.NodeInCave(CONT, OPEN[0], OPEN[1], o) is False
        assert calls.n == 0
        # (and a whole redraw of the map's marks: none asked again)
        ns.Layers.Marks(CONT, HERE[0], HERE[1], 400, lua.table_from([1417]), None)
        n = calls.n
        ns.Layers.Marks(CONT, HERE[0], HERE[1], 400, lua.table_from([1417]), None)
        assert calls.n == n
    finally:
        R.InCaveGrid = real


def test_the_marks_carry_the_cave_flag(caves):
    lua, ns = caves
    marks = ns.Layers.Marks(CONT, HERE[0], HERE[1], 400, lua.table_from([1417]), None)
    got = {(m[1], m[2]): m[17] for m in marks.values() if m[16] == "ore"}
    assert _near(got, CAVE) is True and _near(got, OPEN) is not True


@pytest.mark.parametrize("world_map", [False, True])
def test_a_cave_node_at_half_an_open_air_node_as_it_was(caves, world_map):
    lua, ns = caves
    G, st = ns.GPS, ns.settings.gps
    if world_map:
        _host_world_map(lua, ns)
        st.zoom = 400
    lua.execute(f"AGPS_POS = {{ {HERE[0]}, {HERE[1]}, 0 }}")

    def alphas():
        G.ApplySettings()
        G.LayersChanged()
        _draw(lua, G)
        bs = _buttons(lua, ns)
        return {(b.wx, b.wy): (b._alpha if b._alpha is not None else 1) for b in bs}, bs

    ns.Layers.CAVE_NODE_ALPHA = 1  # (the same draw with no cave dimming: each icon's own alpha, its center fade)
    plain, _ = alphas()
    ns.Layers.CAVE_NODE_ALPHA = 0.5
    got, bs = alphas()
    assert _near(plain, CAVE) > 0 and _near(plain, OPEN) > 0
    assert _near(got, CAVE) == pytest.approx(0.5 * _near(plain, CAVE))
    assert _near(got, OPEN) == pytest.approx(_near(plain, OPEN))
    if not world_map:
        assert _near(got, OPEN) == pytest.approx(1.0)  # (the GPS window's: full)
    # (the cave's icon takes the mouse as the open-air one does: hover and clicks as ever)
    def pick(p):
        return min(bs, key=lambda w: (w.wx - p[0]) ** 2 + (w.wy - p[1]) ** 2)
    c, o = pick(CAVE), pick(OPEN)
    assert c._scripts.OnEnter is not None and o._scripts.OnEnter is not None
    assert c.IsMouseEnabled(c) == o.IsMouseEnabled(o)


def test_the_minimap_icons(caves):
    lua, ns = caves
    G = ns.GPS
    icons = G.MinimapIconList(HERE[0], HERE[1], CONT, 400)
    alpha = {(i[1], i[2]): i[9] for i in icons.values() if i[9] is not None}
    assert _near(alpha, CAVE) == pytest.approx(0.5 * G.NodeAlpha("ore"))
    assert _near(alpha, OPEN) == pytest.approx(G.NodeAlpha("ore"))
