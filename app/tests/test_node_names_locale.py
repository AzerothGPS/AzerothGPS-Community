"""Find Herbs and Ore on a client in another language than English: one row per node, in the client's language
(reported 2026-12-15 from a German client, again after 1.4.10's German wording and variants: "Copper Vein  Erz, keins
bekannt" listed above "Kupfervorkommen  Erz, 153 Fundorte" and "Mageres Kupfervorkommen  Erz, 21 Fundorte", the same
for Tin and "Zinnvorkommen").

The node tables are by the English names (KNOWN_NODES, NODE_SKILL, NODE_ITEMS, NODE_VARIANTS); a German client's
nodes are named in German, learned from their tooltips, so the English KNOWN_NODES name was a row of its own, the
German variant wasn't grouped (NODE_VARIANTS has "Poor Copper Vein"), and the German names' skill was read as 1.
Data/NodeNames.lua (agps node-names, AzerothCore's gameobject_template_locale and the names seen on WoW Forever's
clients) maps each language's names to the English ones."""

import re

import pytest

from azerothgps.node_names import HAND, LOCALES, OUT, known_nodes

TIRISFAL = 1420


def _professions(skill=300):
    return f"""
      GetProfessions = function() return 1, 2, nil, nil, nil end
      GetProfessionInfo = function(i)
        if i == 1 then return "Kräuterkunde", 136246, {skill}, 300, 2, 0, 182 end
        return "Bergbau", 136248, {skill}, 300, 2, 0, 186
      end
      GetNumSkillLines = function() return 0 end
    """


@pytest.fixture(scope="module")
def german():
    pytest.importorskip("lupa.lua51")
    from azerothgps.gameharness import start
    lua, ns = start(locale="deDE", pre=_professions())
    _german_spells(lua)
    return lua, ns


def _german_spells(lua):
    """The gathering spells' names on a German client (Lay.LearnNode reads the tooltip's profession line by them)."""
    lua.execute("AGPS_NS.SpellName = function(id) return ({ [2575] = 'Bergbau', [2366] = 'Kräuterkunde' })[id] end")


@pytest.fixture(autouse=True)
def fresh(request):
    if "german" not in request.fixturenames:
        yield
        return
    lua, ns = request.getfixturevalue("german")
    st = ns.settings.gps
    st.nodeAvailable, st.layerHerbs, st.layerOre = False, True, True
    st.nodeFilter = lua.eval("{}")
    ns.db.nodes = lua.table()
    ns.Layers.OnSkillChanged()
    yield


def _add_players_nodes(ns):
    """The German player's: 153 Kupfervorkommen, 21 Mageres Kupfervorkommen, Zinnvorkommen, each learned from its
    tooltip first; and a GatherMate2 import's English Copper Vein (GM2_NODES are English on every client)."""
    Lay = ns.Layers
    for name in ("Kupfervorkommen", "Mageres Kupfervorkommen", "Zinnvorkommen"):
        assert Lay.LearnNode(name, "Bergbau") == "ore"
    x, y, cont = Lay.MapToWorld(TIRISFAL, 0.2, 0.2)
    for i in range(153):
        assert Lay.AddNode(cont, x + 50 * (i % 20), y + 50 * (i // 20), "Kupfervorkommen", "ore")
    for i in range(21):
        assert Lay.AddNode(cont, x + 25 + 50 * i, y - 500, "Mageres Kupfervorkommen", "ore")
    for i in range(4):
        assert Lay.AddNode(cont, x + 50 * i, y - 900, "Zinnvorkommen", "ore")
    assert Lay.AddNode(cont, x, y - 1400, "Copper Vein", "ore", True)
    return x, y, cont


def _rows(ns, q=""):
    return {str(e.name): e for e in ns.Layers.NodeNames(q).values()}


def test_copper_and_tin_are_one_row_each_in_german(german):
    lua, ns = german
    _add_players_nodes(ns)
    rows = _rows(ns)
    english = sorted(n for n in rows if n in known_nodes())
    assert english == [], f"English rows on a German client: {english}"
    assert "Mageres Kupfervorkommen" not in rows and "Kupferader" not in rows
    copper = rows["Kupfervorkommen"]
    assert copper.count == 153 + 21 + 1
    assert [str(v) for v in copper.variants.values()] == ["Mageres Kupfervorkommen"]
    tin = rows["Zinnvorkommen"]
    assert tin.count == 4 and tin.variants is None
    # (the skill by the English name's: Tin 65, not 1)
    assert tin.skill == 65 and copper.skill == 1


def test_the_finder_window_shows_the_german_rows(german):
    lua, ns = german
    _add_players_nodes(ns)
    Lay = ns.Layers
    f = Lay.ShowNodeFinder()
    try:
        f.box.SetText(f.box, "kupfer")
        f.Refresh()
        shown = [str(r.text._text) for r in f.rows.values() if r._shown]
        assert len(shown) == 1 and shown[0].startswith("Kupfervorkommen ")
        assert "175" in shown[0]
        # (found by the English name too)
        f.box.SetText(f.box, "copper")
        f.Refresh()
        assert [str(r.entry.name) for r in f.rows.values() if r._shown] == ["Kupfervorkommen"]
    finally:
        f.box.SetText(f.box, "")
        f.Hide(f)


def test_a_node_never_met_shows_by_its_german_name(german):
    lua, ns = german
    rows = _rows(ns, "silber")
    assert "Silbervorkommen" in rows and rows["Silbervorkommen"].count == 0
    assert rows["Silbervorkommen"].skill == 75
    assert "Silberblatt" in rows  # (a herb: Silverleaf)
    assert "Silver Vein" not in _rows(ns)


def test_picking_the_row_shows_the_variant_and_the_english_import(german):
    lua, ns = german
    Lay = ns.Layers
    x, y, cont = _add_players_nodes(ns)
    Lay.SetNodeFilter("Kupfervorkommen", True)
    assert sorted(str(k) for k in ns.settings.gps.nodeFilter) == ["Kupfervorkommen"]
    for name in ("Kupfervorkommen", "Mageres Kupfervorkommen", "Copper Vein"):
        assert Lay.NodeShown(name, "ore")
    assert not Lay.NodeShown("Zinnvorkommen", "ore")
    # (a pick saved by another of its names is its row's)
    ns.settings.gps.nodeFilter = lua.eval('{ ["Copper Vein"] = true, ["Mageres Kupfervorkommen"] = true }')
    assert sorted(str(k) for k in Lay.NodeFilter()) == ["Kupfervorkommen"]


def test_skill_and_item_by_the_english_name(german):
    Lay = german[1].Layers
    assert Lay.NodeSkill("Reiches Thoriumvorkommen") == 275
    assert Lay.NodeSkill("Reiche Thoriumader") == 275  # (the older client's name)
    assert Lay.NodeItemID("Kupfervorkommen") == 2770 and Lay.NodeItemID("Copper Vein") == 2770
    # (WoW Forever's own Poor Copper Vein: its item learned from its loot, as on an English client)
    assert Lay.NodeItemID("Mageres Kupfervorkommen") is None and Lay.NodeItemID("Poor Copper Vein") is None
    assert Lay.NodeKind("Eisenvorkommen") == "ore" and Lay.NodeKind("Friedensblume") == "herb"


def test_a_variant_only_its_name_tells_is_grouped_and_a_word_part_is_not(german):
    Lay = german[1].Layers
    # (WoW Forever's own Stunted Silverleaf, its German name not in the data: "Silberblatt" in it as a word)
    assert Lay.LearnNode("Verkümmertes Silberblatt", "Kräuterkunde") == "herb"
    assert str(Lay.NodeBase("Verkümmertes Silberblatt")) == "Silberblatt"
    rows = _rows(german[1], "silberblatt")
    assert [str(v) for v in rows["Silberblatt"].variants.values()] == ["Verkümmertes Silberblatt"]
    # (a name holding another only inside a word is its own row)
    assert Lay.LearnNode("Uraltkupfervorkommen", "Bergbau") == "ore"
    assert str(Lay.NodeBase("Uraltkupfervorkommen")) == "Uraltkupfervorkommen"
    # (another kind's name inside is no match)
    assert Lay.LearnNode("Kupfervorkommen-Moos", "Kräuterkunde") == "herb"
    assert str(Lay.NodeBase("Kupfervorkommen-Moos")) == "Kupfervorkommen-Moos"


# ---- Data/NodeNames.lua, every language ----

def _file_names():
    """{ locale: { English: [names] } } as Data/NodeNames.lua has them."""
    text = OUT.read_text(encoding="utf-8")
    out, loc = {}, None
    for line in text.splitlines():
        m = re.match(r"  (\w{4}) = \{$", line)
        if m:
            loc = out.setdefault(m.group(1), {})
            continue
        m = re.match(r'    \["(.+?)"\] = \{ (.*) \},$', line)
        if m and loc is not None:
            loc[m.group(1)] = re.findall(r'"((?:[^"\\]|\\.)*)"', m.group(2))
    return out


def test_every_language_names_every_node():
    names = _file_names()
    nodes = known_nodes()
    forever_own = {"Poor Copper Vein", "Stunted Silverleaf"}  # (WoW Forever's: in no dump)
    assert sorted(names) == sorted(LOCALES)
    for loc in LOCALES:
        missing = sorted(set(nodes) - forever_own - set(names[loc]))
        assert missing == [], f"{loc}: no name for {missing}"
        assert set(names[loc]) <= set(nodes)
        seen = {}
        for en, lst in names[loc].items():
            assert lst and len(set(lst)) == len(lst)
            for n in lst:
                assert seen.setdefault(n, en) == en, f"{loc}: {n} is {seen[n]} and {en}"
                assert n == n.strip() and n not in nodes
        for en, hand in HAND.get(loc, {}).items():
            assert names[loc][en][:len(hand)] == hand  # (the client's own name shown first)


@pytest.mark.parametrize("locale", ["deDE", "frFR", "zhCN", "enUS", "itIT", "ptBR"])
def test_each_client_keeps_only_its_own_language(locale):
    pytest.importorskip("lupa.lua51")
    from azerothgps.gameharness import start
    lua, ns = start(locale=locale, pre=_professions())
    loc = ns.NodeNamesLoc
    names = _file_names()
    if locale in names:
        assert str(loc["Copper Vein"][1]) == names[locale]["Copper Vein"][0]
        rows = _rows(ns)
        # (no English row where the language has names)
        english = sorted(n for n in rows if n in known_nodes() and n in names[locale])
        assert english == [], f"{locale}: {english}"
        assert len(rows) == len(known_nodes()) - len(list(ns.Layers.NODE_VARIANTS.items()))  # (variants in their nodes' rows)
    else:
        assert loc is None
        rows = _rows(ns)
        assert "Copper Vein" in rows and "Poor Copper Vein" not in rows
        assert len(rows) == len(known_nodes()) - len(list(ns.Layers.NODE_VARIANTS.items()))
