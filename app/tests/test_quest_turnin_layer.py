"""Map Layers' Quest turn-ins (?) and the "?" drawn to scale (1.4.15, Kooki3z: "the '?' that show on the map without
questie installed, I want a toggle in map layers to show this icon regardless if questie is installed or not (off by
default when questie is installed) and render the '?' icon to scale, looks blurry right now").

`layerQuestTurnins`: "auto" (the default) reads as on without Questie, off with it (Layers' Lay.TurnInsSet), and draws as
before (Lay.TurnInsShown: Lay.QuestieTurnIns' rule); flipped, true or false is the player's and kept, on every map. The
mark is drawn on whole pixels (`exact`) with our own art (Media/QuestMarks, questmarks.py) at its exact size."""

import pytest

from test_addon_lua import ADDON, env, load  # noqa: F401  (the fixture)

from azerothgps import questmarks

QUESTS = """
  GetTime = function() return 10 end
  Questie = nil
  C_AddOns = nil
  IsAddOnLoaded = nil
  C_QuestLog = {
    GetQuestsOnMap = function() return { { questID = 7, x = 0.4, y = 0.6 }, { questID = 8, x = 0.5, y = 0.5 } } end,
    IsComplete = function(q) return q == 7 end,
    GetTitleForQuestID = function(q) return "Quest " .. q end,
  }
"""


@pytest.fixture
def lay(env):  # noqa: F811
    lua, ns = env
    ns.db = lua.eval("{}")
    ns.settings = lua.eval("{ gps = { layerQuests = true, layerQuestTurnins = 'auto' } }")
    lua.execute(QUESTS)
    load(lua, ns, "Data/Maps.lua", "Layers.lua")
    ns.OtherPins = lua.eval("{ On = function() return false end }")
    yield lua, ns
    lua.execute("Questie = nil C_AddOns = nil IsAddOnLoaded = nil")
    ns.OtherPins = None


def _marks(lua, ns, where=None):
    L = ns.Layers
    x, y, _ = L.MapToWorld(1411, 0.45, 0.55)
    return list(L.Marks(1, x, y, 1e6, lua.table(1411), 1, True, None, where).values())


def _icons(lua, ns, where=None):
    return sorted(str(m[3]) for m in _marks(lua, ns, where))


def test_the_default_follows_questie_and_the_layer_reads_it(lay):
    lua, ns = lay
    L, G, st = ns.Layers, ns.GPS, ns.settings.gps
    turnin, objective = L.ICON.turnin, L.ICON.objective
    both = sorted([turnin, objective])
    # no Questie: on, ours on every map
    assert L.TurnInsSet(st) is True and G.LayerSet("questTurnins") is True
    for where in (None, "worldmap", "minimap"):
        assert _icons(lua, ns, where) == both
    # Questie installed: off, ours left out as before (the GPS window without Questie's copies keeps them)
    lua.execute("Questie = { db = {} }")
    assert L.TurnInsSet(st) is False and G.LayerSet("questTurnins") is False
    assert _icons(lua, ns, "worldmap") == [objective] and _icons(lua, ns, "minimap") == [objective]
    assert _icons(lua, ns) == both
    ns.OtherPins = lua.eval("{ On = function() return true end }")
    assert _icons(lua, ns) == [objective]
    # an old save without the key (nil): read as "auto"
    st.layerQuestTurnins = None
    assert L.TurnInsSet(st) is False and _icons(lua, ns, "worldmap") == [objective]


def test_the_players_choice_sticks_with_questie_or_not(lay):
    lua, ns = lay
    L, G, st = ns.Layers, ns.GPS, ns.settings.gps
    turnin, objective = L.ICON.turnin, L.ICON.objective
    both = sorted([turnin, objective])
    lua.execute("Questie = { db = {} }")
    ns.OtherPins = lua.eval("{ On = function() return true end }")
    G.LayersChanged = lua.eval("function() end")  # (no maps here)
    assert G.SetLayer("questTurnins", True)
    assert st.layerQuestTurnins is True
    for where in (None, "worldmap", "minimap"):  # (ours with Questie: every map)
        assert _icons(lua, ns, where) == both
    lua.execute("Questie = nil")  # (Questie gone, back again: the choice kept)
    assert G.LayerSet("questTurnins") is True and st.layerQuestTurnins is True
    lua.execute("Questie = { db = {} }")
    assert G.LayerSet("questTurnins") is True
    # hidden without Questie: none anywhere, kept
    lua.execute("Questie = nil")
    G.SetLayer("questTurnins", False)
    assert st.layerQuestTurnins is False and G.LayerSet("questTurnins") is False
    for where in (None, "worldmap", "minimap"):
        assert _icons(lua, ns, where) == [objective]
    # Quests off: the turn-ins too (the layer needs it), its own setting untouched
    G.SetLayer("questTurnins", True)
    st.layerQuests = False
    assert _marks(lua, ns) == [] and not G.LayerOn("questTurnins") and st.layerQuestTurnins is True


def test_the_turnin_mark_is_drawn_exact_with_our_own_art(lay):
    lua, ns = lay
    L = ns.Layers
    m = next(m for m in _marks(lua, ns) if m[3] == L.ICON.turnin)
    assert m[15] is True  # (`exact`: on whole pixels)
    assert ns.GPS.OWN_ICON_ART[L.ICON.turnin] is not None


def test_the_icon_size_math_lands_on_whole_pixels_of_its_own_art(env):  # noqa: F811
    lua, ns = env
    G = ns.GPS
    own = G.OWN_ICON_ART["Interface\\GossipFrame\\ActiveQuestIcon"]
    sizes = [int(n) for n in own.sizes.values()]
    assert sizes == list(questmarks.ICON_PX)
    # the map draws it G.ICON_PX times Icon size, on whole pixels: each of those is a size drawn, shown 1:1
    for k in G.ICON_SIZES.values():
        px = G.ICON_PX * k
        assert px == int(px) and int(px) in sizes, k
        f, tc, n = G.OwnArtFile(own, px)
        side = questmarks.canvas_side(int(px))
        assert n == px and tc == pytest.approx(px / side) and side & (side - 1) == 0
        assert str(f).endswith(f"TurnIn_{int(px)}.tga")
    # off-size (the minimap's icons, not on whole pixels): the nearest size
    assert G.OwnArtFile(own, 12.6)[2] == 12 and G.OwnArtFile(own, 100)[2] == 64
    # the shipped files: what questmarks.py makes, each on its power-of-two canvas
    from azerothgps.coast import tga_rgba
    for n in sizes:
        f = questmarks.icon_file(n)
        assert f.read_bytes() == tga_rgba(questmarks.on_canvas(n)), n
    assert sorted(p.name for p in questmarks.MARKS_DIR.glob("*")) == sorted(f"TurnIn_{n}.tga" for n in sizes)


def test_scaled_icon_shows_only_the_drawing_and_never_filters(env):  # noqa: F811
    lua, ns = env
    G = ns.GPS
    t = lua.eval("""{
      agpsSrc = "Interface\\\\GossipFrame\\\\ActiveQuestIcon",
      SetTexCoord = function(self, ...) self.tc = { ... } end,
      SetTexture = function(self, f, ...) self.tex, self.filterArgs = f, select('#', ...) end,
      GetTextureFileID = function() return 1 end,
    }""")
    t.agpsOwnArt = G.OWN_ICON_ART[t.agpsSrc]
    assert G.ScaledIconAt(t, 20, False) is True
    assert str(t.tex).endswith("QuestMarks\\TurnIn_20.tga") and t.scaledFile == t.tex
    assert list(t.tc.values()) == [0, pytest.approx(20 / 32), 0, pytest.approx(20 / 32)]
    assert t.filterArgs == 0  # (no filter mode asked: the client's default, never above LINEAR)
    assert G.ScaledIconAt(t, 16, False) is True and list(t.tc.values()) == [0, 1, 0, 1]
    # a button showing the same game file without `agpsOwnArt`: the game's scaled copies, as before
    load(lua, ns, "Data/IconSizes.lua")
    t.agpsOwnArt = None
    assert G.ScaledIconAt(t, 12, False) is True
    assert "QuestMarks" not in str(t.tex) and "gossipframe_activequesticon_12" in str(t.tex)
    assert list(t.tc.values()) == [0, 1, 0, 1]


def test_every_locale_names_the_layer():
    for p in (ADDON / "Locales").glob("*.lua"):
        if p.name != "Locales.lua":
            assert 'L["Quest turn-ins (?)"]' in p.read_text(encoding="utf-8"), p.name
