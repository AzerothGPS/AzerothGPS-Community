"""Find Herbs and Ore: node variants that give the same thing at the same skill are one row (Kooki3z 2026-12-09, item
258: "Ooze Covered Rich Thorium Vein 275" listed apart from "Rich Thorium Vein 275"). One name (the plain node's), the
variants in its tooltip, the counts summed, every variant shown on the map and in a farming area with its row, a
different skill its own row, and a variant picked before kept as its row."""

import pytest

TIRISFAL = 1420

# (WoW Forever's own: no classic loot data, merged by name)
FOREVER_ONLY = {"Poor Copper Vein", "Stunted Silverleaf"}

GROUPS = {
    "Copper Vein": ["Poor Copper Vein"],
    "Silverleaf": ["Stunted Silverleaf"],
    "Silver Vein": ["Ooze Covered Silver Vein"],
    "Gold Vein": ["Ooze Covered Gold Vein"],
    "Mithril Deposit": ["Ooze Covered Mithril Deposit"],
    "Truesilver Deposit": ["Ooze Covered Truesilver Deposit"],
    "Small Thorium Vein": ["Ooze Covered Thorium Vein"],
    "Rich Thorium Vein": ["Hakkari Thorium Vein", "Ooze Covered Rich Thorium Vein"],
}


@pytest.fixture(scope="module")
def game():
    pytest.importorskip("lupa.lua51")
    from azerothgps.gameharness import start
    lua, ns = start(pre="""
      GetProfessions = function() return 1, 2, nil, nil, nil end
      GetProfessionInfo = function(i)
        if i == 1 then return "Herbalism", 136246, 300, 300, 2, 0, 182 end
        return "Mining", 136248, 300, 300, 2, 0, 186
      end
      GetNumSkillLines = function() return 0 end
    """)
    return lua, ns


@pytest.fixture(autouse=True)
def fresh(game):
    lua, ns = game
    st = ns.settings.gps
    st.nodeAvailable, st.layerHerbs, st.layerOre = False, True, True
    st.nodeFilter = lua.eval("{}")
    ns.db.nodes = lua.table()
    ns.Layers.OnSkillChanged()
    yield
    if ns.Layers.finder:
        ns.Layers.finder.Hide(ns.Layers.finder)


def _d(t):
    return {str(k): v for k, v in t.items()}


def test_the_groups_are_same_item_and_same_skill(game):
    lua, ns = game
    Lay = ns.Layers
    variants = {k: str(v) for k, v in _d(Lay.NODE_VARIANTS).items()}
    items, skills = _d(Lay.NODE_ITEMS), _d(Lay.NODE_SKILL)
    kinds = {str(n): k for k, names in _d(Lay.KNOWN_NODES).items() for n in names.values()}
    got = {}
    for v, base in variants.items():
        got.setdefault(base, []).append(v)
    assert {b: sorted(vs) for b, vs in got.items()} == GROUPS
    for v, base in variants.items():
        assert base not in variants, v  # (one step: a plain name is never a variant)
        assert kinds[v] == kinds[base] and skills[v] == skills[base], v
        if v in FOREVER_ONLY:
            assert v not in items
        else:
            assert items[v] == items[base], v
    # (every node of NODE_ITEMS sharing an item and a skill is in one group; a different skill stays apart)
    by = {}
    for name, item in items.items():
        by.setdefault((item, skills[name]), set()).add(Lay.NodeBase(name))
    assert all(len(bases) == 1 for bases in by.values()), by
    assert Lay.NodeBase("Ooze Covered Thorium Vein") == "Small Thorium Vein"
    assert Lay.NodeBase("Small Thorium Vein") != Lay.NodeBase("Rich Thorium Vein")
    assert Lay.NodeBase("Lesser Bloodstone Deposit") == "Lesser Bloodstone Deposit"


def test_the_finder_shows_one_row_per_group_under_the_plain_name(game):
    lua, ns = game
    rows = {str(e.name): e for e in ns.Layers.NodeNames("").values()}
    for base, vs in GROUPS.items():
        assert base in rows
        assert [str(n) for n in rows[base].variants.values()] == vs
        for v in vs:
            assert v not in rows
    assert rows["Rich Thorium Vein"].skill == 275 and rows["Small Thorium Vein"].skill == 245
    assert rows["Lesser Bloodstone Deposit"].variants is None
    # (found by a variant's name too)
    found = [str(e.name) for e in ns.Layers.NodeNames("ooze covered rich").values()]
    assert found == ["Rich Thorium Vein"]


def _add(ns):
    Lay = ns.Layers
    x, y, cont = Lay.MapToWorld(TIRISFAL, 0.4, 0.5)
    assert Lay.AddNode(cont, x, y, "Rich Thorium Vein", "ore")
    assert Lay.AddNode(cont, x + 60, y, "Ooze Covered Rich Thorium Vein", "ore")
    assert Lay.AddNode(cont, x + 120, y, "Hakkari Thorium Vein", "ore")
    assert Lay.AddNode(cont, x, y + 60, "Small Thorium Vein", "ore")
    return x, y, cont


def test_the_count_sums_the_variants_and_the_tooltip_names_them(game):
    lua, ns = game
    Lay = ns.Layers
    _add(ns)
    f = Lay.ShowNodeFinder()
    f.box.SetText(f.box, "thorium")
    f.Refresh()
    r = next(r for r in f.rows.values() if r._shown and str(r.entry.name) == "Rich Thorium Vein")
    assert r.entry.count == 3
    assert str(r.text._text) == "Rich Thorium Vein  |cff9d9d9dore, 3 known|r"
    s = next(r for r in f.rows.values() if r._shown and str(r.entry.name) == "Small Thorium Vein")
    assert s.entry.count == 1  # (a different skill: its own row, its own count)
    lines = []
    lua.globals().GameTooltip.AddLine = lambda self, text, *a: lines.append(str(text))
    r._scripts.OnEnter(r)
    assert lines == ["Also: Hakkari Thorium Vein, Ooze Covered Rich Thorium Vein"]
    f.box.SetText(f.box, "")


def _marks(lua, ns, x, y, cont):
    ns.Layers.version = ns.Layers.version + 1
    ms = ns.Layers.Marks(cont, x, y, 400, lua.table(), cont)
    return sorted(str(m[4]) for m in ms.values())


def test_picking_the_row_shows_every_variant_on_the_map_and_in_a_farming_area(game):
    lua, ns = game
    Lay = ns.Layers
    x, y, cont = _add(ns)
    f = Lay.ShowNodeFinder()
    f.box.SetText(f.box, "rich thorium")
    f.Refresh()
    r = next(r for r in f.rows.values() if r._shown and str(r.entry.name) == "Rich Thorium Vein")
    r._scripts.OnClick(r)
    assert sorted(str(k) for k in ns.settings.gps.nodeFilter) == ["Rich Thorium Vein"]
    assert _marks(lua, ns, x, y, cont) == ["Hakkari Thorium Vein", "Ooze Covered Rich Thorium Vein", "Rich Thorium Vein"]
    poly = lua.eval(f"{{ {x - 300}, {y - 300}, {x + 300}, {y - 300}, {x + 300}, {y + 300}, {x - 300}, {y + 300} }}")
    inside = Lay.NodesInPolygon(cont, poly, None, Lay.NodeFilter())
    assert sorted(str(n.name) for n in inside.values()) == [
        "Hakkari Thorium Vein", "Ooze Covered Rich Thorium Vein", "Rich Thorium Vein"]
    r._scripts.OnClick(r)  # (again: off, nothing picked)
    assert Lay.NodeFilter() is None
    f.box.SetText(f.box, "")


def test_a_variant_picked_before_keeps_working_as_its_row(game):
    lua, ns = game
    Lay = ns.Layers
    x, y, cont = _add(ns)
    st = ns.settings.gps
    st.nodeFilter = lua.eval('{ ["Ooze Covered Rich Thorium Vein"] = true, ["Peacebloom"] = true }')
    f = Lay.NodeFilter()
    assert sorted(str(k) for k in f) == ["Peacebloom", "Rich Thorium Vein"]
    assert _marks(lua, ns, x, y, cont) == ["Hakkari Thorium Vein", "Ooze Covered Rich Thorium Vein", "Rich Thorium Vein"]
    rows = {str(e.name): e for e in Lay.NodeNames("thorium").values()}
    assert rows["Rich Thorium Vein"].picked and not rows["Small Thorium Vein"].picked
    assert "Showing only: Peacebloom, Rich Thorium Vein" in str(Lay.FilterText())
    # (unpicking a variant by its old name takes its whole row off)
    Lay.SetNodeFilter("Ooze Covered Rich Thorium Vein", False)
    assert sorted(str(k) for k in st.nodeFilter) == ["Peacebloom"]


def test_available_unticking_a_merged_row_hides_all_its_variants(game):
    lua, ns = game
    Lay = ns.Layers
    x, y, cont = _add(ns)
    Lay.SetAvailableOnly(True)
    try:
        Lay.PickAvailableBut("Ooze Covered Rich Thorium Vein")
        f = Lay.NodeFilter()
        assert f["Rich Thorium Vein"] is None and f["Small Thorium Vein"] is True
        assert all(Lay.NODE_VARIANTS[k] is None for k in f)
        assert _marks(lua, ns, x, y, cont) == ["Small Thorium Vein"]
    finally:
        Lay.SetAvailableOnly(False)
