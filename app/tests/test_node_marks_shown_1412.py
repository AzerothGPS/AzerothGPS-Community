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




REDRAW_MS = 1.5  # (a redraw's nodes on the slow client while the shown ones are made; #1437: ~14 ms, #1441's first way 5-8)
PUMP_MS, MARGIN_MS = 4, 2


@pytest.mark.parametrize("avail", [False, True], ids=["all", "available"])
def test_the_shown_nodes_are_made_in_the_background(game, nodes, avail):
    """The shown nodes made after a pick (Available on or off): 7,300 nodes, each asked Lay.NodeShown and Lay.IsNode
    in one redraw, were ~17.5 ms of the first redraw on the slow client, twice at login (the skill read after the
    first), the multi-stop sweep's 41 ms frame (1.4.12). Made a slice a redraw instead, those near were looked at one
    by one meanwhile: thousands at the world map's zoom, 5-8 ms of its first frame. Now they're made in a background
    job (its slices short), the map drawing none till it's done: no redraw spends much on them, then the same marks.

    Slow client's instruction clock (test_frame_budget's _VM_CLOCK); the world map's reach, 2,049 yd."""
    from test_frame_budget import VM_HOOK, VM_PER_MS, _VM_CLOCK
    lua, ns = game
    Lay, R = ns.Layers, ns.Router
    Lay.SetAvailableOnly(avail)
    Lay.SetNodeFilter(RARE, True)
    want = _expected(lua, ns, nodes, 300, -200, 2049, {RARE}, skill=120 if avail else None)
    assert want
    pump = lua.eval("function(R, ms) local t = debugprofilestop() R.Pump(t + ms, debugprofilestop) "
                    "return debugprofilestop() - t end")
    undo = lua.eval(_VM_CLOCK)(VM_PER_MS, VM_HOOK)
    R.WARM, R.SYNC_WALKS = True, False  # (the game's way)
    redraws, slices, got = [], [], []
    try:
        for _ in range(40):
            lua.execute("AGPS_T = AGPS_T + 1 / 60")
            v0 = int(lua.eval("AGPS_VM"))
            got.append(_marks(lua, ns, 300, -200, 2049))
            redraws.append((int(lua.eval("AGPS_VM")) - v0) / VM_PER_MS)
            slices.append(pump(R, PUMP_MS))
            if got[-1] and len(got) > 3:
                break
    finally:
        undo()
        R.WARM, R.SYNC_WALKS = False, True
        Lay.SetNodeFilter(None, False)
        Lay.SetAvailableOnly(False)
    print(f"{len(got)} redraws, the most of one {max(redraws):.2f} ms (cap {REDRAW_MS}); "
          f"longest slice {max(slices):.1f} ms (cap {PUMP_MS + MARGIN_MS})")
    assert got[-1] == want  # (made: the same marks)
    assert all(g in ([], want) for g in got)  # (none drawn till then)
    assert max(redraws) < REDRAW_MS
    assert max(slices) < PUMP_MS + MARGIN_MS
