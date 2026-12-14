"""1.4.12 perf sweep: the map's gathering nodes, those shown made once (Layers.ShownNodes), not looked at each redraw.

Lay.Marks looked at every node near the map's view and asked each whether it shows (the Herbs and Ore layers, Find
Herbs and Ore's picks, Available). With a few picked from Kooki3z's 7,300 nodes on Kalimdor, a zoomed-out map window
looked at ~1,350 for 5 shown on each redraw: panning it with a controller, 16 ms of a 43 ms frame on the slow client.
Now the nodes shown are made once for the list and the picks (and again when one changes), and only those are looked
at near the view: the same marks, in the same order.

The cost check failed on main."""

import random

import pytest

CONT = 1
CALL_INSTRUCTIONS = 60_000  # a redraw's nodes, warm (main: ~120k for this view, now ~4k)
NAMES = ["Peacebloom", "Silverleaf", "Earthroot", "Mageroyal", "Briarthorn", "Copper Vein", "Tin Vein", "Silver Vein"]
RARE = "Wild Steelbloom"


@pytest.fixture(scope="module")
def game():
    pytest.importorskip("lupa.lua51")
    from azerothgps.gameharness import start
    lua, ns = start(pre="""
      GetProfessions = function() return 1, 2, nil, nil, nil end
      GetProfessionInfo = function(i)
        if i == 1 then return "Herbalism", 136246, 120, 300, 2, 0, 182 end
        return "Mining", 136248, 120, 300, 2, 0, 186
      end
      GetNumSkillLines = function() return 0 end
    """)
    return lua, ns


@pytest.fixture(autouse=True)
def nodes(game):
    """7,300 nodes over 8 km, 5 in 1,000 the rare one, the layers on, nothing picked."""
    lua, ns = game
    st = ns.settings.gps
    st.nodeAvailable, st.layerHerbs, st.layerOre, st.layerQuests, st.layerCity = False, True, True, False, False
    st.layerMailboxes = False
    st.nodeFilter = lua.eval("{}")
    rnd = random.Random(1412)
    rows = []
    for i in range(7300):
        name = RARE if i % 200 == 7 else NAMES[i % len(NAMES)]
        rows.append((round(rnd.uniform(-4000, 4000), 1), round(rnd.uniform(-4000, 4000), 1), name))
    lua.execute("AGPS_NODES_ROWS = {}")
    add = lua.eval("function(x, y, name) AGPS_NODES_ROWS[#AGPS_NODES_ROWS + 1] = "
                   "{ x, y, name, AGPS_NS.Layers.NodeKind(name), 1 } end")
    for x, y, name in rows:
        add(x, y, name)
    ns.db.nodes = lua.eval(f"{{ [{CONT}] = AGPS_NODES_ROWS }}")
    ns.Layers.OnSkillChanged()
    yield rows


def _marks(lua, ns, cx, cy, reach):
    return [(m[1], m[2], str(m[4])) for m in ns.Layers.Marks(CONT, cx, cy, reach, lua.table()).values()]


def _expected(lua, ns, rows, cx, cy, reach, picked=None, kinds=("herb", "ore"), skill=None):
    """Every node, each looked at (the old way): near, its kind's layer on, picked (or none picked), gatherable."""
    Lay = ns.Layers
    out = []
    for x, y, name in rows:
        kind = str(Lay.NodeKind(name))
        if abs(x - cx) <= reach and abs(y - cy) <= reach and kind in kinds and (picked is None or name in picked):
            if skill is None or skill >= Lay.NodeSkill(name):
                out.append((x, y, name))
    return out[:int(Lay.MAX_MARKS)]


def test_the_same_marks_as_every_node_looked_at(game, nodes):
    lua, ns = game
    Lay, st = ns.Layers, ns.settings.gps
    views = [(0, 0, 2049), (-1500, 900, 600), (3000, -3000, 1200), (100, 100, 150)]
    for cx, cy, reach in views:  # (nothing picked: every node, by the grid)
        assert _marks(lua, ns, cx, cy, reach) == _expected(lua, ns, nodes, cx, cy, reach)
    Lay.SetNodeFilter(RARE, True)
    for cx, cy, reach in views:
        assert _marks(lua, ns, cx, cy, reach) == _expected(lua, ns, nodes, cx, cy, reach, {RARE})
    Lay.SetNodeFilter("Peacebloom", True)  # (a second pick: made again)
    for cx, cy, reach in views:
        assert _marks(lua, ns, cx, cy, reach) == _expected(lua, ns, nodes, cx, cy, reach, {RARE, "Peacebloom"})
    st.layerHerbs = False  # (a layer off)
    for cx, cy, reach in views:
        assert _marks(lua, ns, cx, cy, reach) == _expected(lua, ns, nodes, cx, cy, reach, {RARE, "Peacebloom"}, ("ore",))
    st.layerHerbs = True
    Lay.SetNodeFilter(None, False)
    Lay.SetAvailableOnly(True)  # (Available: the skill's only, 120 here)
    for cx, cy, reach in views:
        assert _marks(lua, ns, cx, cy, reach) == _expected(lua, ns, nodes, cx, cy, reach, skill=120)


def test_a_node_added_or_confirmed_shows(game, nodes):
    lua, ns = game
    Lay = ns.Layers
    Lay.SetNodeFilter(RARE, True)
    before = _marks(lua, ns, 0, 0, 2049)
    assert Lay.AddNode(CONT, 5.0, 5.0, RARE)  # (a new one: the list longer)
    assert (5.0, 5.0, RARE) in _marks(lua, ns, 0, 0, 2049) and len(before) < int(Lay.MAX_MARKS)
    Lay.AddNode(CONT, 50.0, 50.0, "Peacebloom", None, True)  # (imported, not confirmed: kept apart)
    lua.execute(f"local l = AGPS_NS.db.nodes[{CONT}]; l[#l][3] = 'Herb'")  # (an import's placeholder name)
    assert not any(m[2] == RARE and m[0] == 50.0 for m in _marks(lua, ns, 0, 0, 2049))
    lua.execute(f"local l = AGPS_NS.db.nodes[{CONT}]; l[#l][4] = 'herb'")
    Lay.AddNode(CONT, 50.0, 50.0, RARE)  # (gathered there: confirmed as the rare one, the same list)
    assert (50.0, 50.0, RARE) in _marks(lua, ns, 0, 0, 2049)


def test_a_redraw_looks_only_at_the_nodes_shown(game, nodes):
    lua, ns = game
    Lay = ns.Layers
    Lay.SetNodeFilter(RARE, True)
    for _ in range(20):  # (the first redraws: the shown ones made, a slice each, Lay.SHOWN_BUILD_STEP)
        _marks(lua, ns, 0, 0, 2049)
    count = lua.eval("""function(f)
      local n = 0
      debug.sethook(function() n = n + 100 end, '', 100)
      f()
      debug.sethook()
      return n
    end""")
    used = count(lambda: _marks(lua, ns, 300, -200, 2049))
    print(f"a redraw's nodes: {used} Lua instructions (cap {CALL_INSTRUCTIONS})")
    assert used < CALL_INSTRUCTIONS




SLICE_INSTRUCTIONS = 40_000  # a redraw's share of making the shown ones (#1437: ~260k in one, ~17.5 ms slow client)


@pytest.mark.parametrize("avail", [False, True], ids=["all", "available"])
def test_the_shown_nodes_are_made_a_slice_a_redraw(game, nodes, avail):
    """The shown nodes made after a pick (Available on or off): 7,300 nodes, each asked Lay.NodeShown and Lay.IsNode
    in one redraw, were ~17.5 ms of the first redraw on the slow client, twice at login (the skill read after the
    first), the multi-stop sweep's 41 ms frame (1.4.12). Now a slice a redraw (Lay.SHOWN_BUILD_STEP), those near
    looked at one by one meanwhile, as before: no redraw spends much making them, and each shows the same marks."""
    lua, ns = game
    Lay = ns.Layers
    Lay.SetAvailableOnly(avail)
    Lay.SetNodeFilter(RARE, True)
    lua.execute("""
      AGPS_SHOWN_N = 0
      local made = AGPS_NS.Layers.ShownNodes
      AGPS_SHOWN_WAS = made
      AGPS_NS.Layers.ShownNodes = function(...)
        local n = 0
        debug.sethook(function() n = n + 100 end, '', 100)
        local a = made(...)
        debug.sethook()
        AGPS_SHOWN_N = AGPS_SHOWN_N + n
        return a
      end
    """)
    want = _expected(lua, ns, nodes, 300, -200, 600, {RARE}, skill=120 if avail else None)
    used, got = [], []
    try:
        for _ in range(16):  # (the redraws while it's made, and after)
            lua.execute("AGPS_SHOWN_N = 0")
            got.append(_marks(lua, ns, 300, -200, 600))
            used.append(int(lua.eval("AGPS_SHOWN_N")))
    finally:
        lua.execute("AGPS_NS.Layers.ShownNodes = AGPS_SHOWN_WAS")
        Lay.SetNodeFilter(None, False)
        Lay.SetAvailableOnly(False)
    print(f"each redraw's making of the shown nodes: {used} Lua instructions (cap {SLICE_INSTRUCTIONS})")
    assert all(g == want for g in got)
    assert used[-1] < 1_000  # (made whole: kept)
    assert max(used) < SLICE_INSTRUCTIONS
