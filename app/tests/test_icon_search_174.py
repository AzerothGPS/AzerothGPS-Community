"""Choose Icon's search by name (1.4.5, item 174, Kooki3z 2026-12-01: "why is the search only for file id? why doesn't
this icon come back if I search water shield?"). The game's macro icons are file ids on this client; the icons' names
(every icon file's, the spells' and the items' with their icons) come from the client's own data, `agps icon-names`,
in the load-on-demand folder AzerothGPS_WGIcons, loaded the first time the picker opens (never at login)."""

import pytest

pytest.importorskip("lupa.lua51")

WATER_SHIELD = 132315  # (ability_shaman_watershield: Water Shield's icon, SpellMisc)


@pytest.fixture(scope="module")
def game():
    from azerothgps.gameharness import start
    lua, ns = start()
    return lua, ns


def _search(lua, ns, text):
    S = ns.Searches
    pk = S.picker
    pk.search.SetText(pk.search, text)
    pk.search._scripts.OnTextChanged(pk.search)
    return [pk.list[i] for i in range(1, len(pk.list) + 1)]


def test_not_loaded_at_login_loaded_when_the_picker_opens(game):
    lua, ns = game
    S = ns.Searches
    assert S.iconFile is None and lua.eval("AzerothGPS_IconNames") is None
    S.Edit(None)
    S.OpenPicker()
    assert S.iconFile is not None and S.iconFile[WATER_SHIELD] == "ability_shaman_watershield"
    assert lua.eval("AzerothGPS_IconNames") is None  # (its strings let go once read)


def test_water_shield_by_its_spell_name_first(game):
    lua, ns = game
    got = _search(lua, ns, "water shield")
    assert got[0] == WATER_SHIELD
    assert str(ns.Searches.IconLabel(WATER_SHIELD)) == "Water Shield (ability_shaman_watershield)"


def test_by_the_icon_file_s_name_run_together_too(game):
    lua, ns = game
    assert WATER_SHIELD in _search(lua, ns, "watershield")[:5]
    assert WATER_SHIELD in _search(lua, ns, "shaman_watershield")[:5]


def test_an_item_s_name(game):
    lua, ns = game
    got = _search(lua, ns, "worn shortsword")
    assert got and isinstance(got[0], (int, float))
    assert "worn shortsword" in str(ns.Searches.IconLabel(got[0])).lower()


def test_a_file_id_still_works(game):
    lua, ns = game
    lua.globals().AGPS_PK = ns.Searches.picker
    lua.execute("AGPS_PK.probe.GetTextureFileID = function() return 1 end")
    got = _search(lua, ns, str(WATER_SHIELD))
    assert got[0] == WATER_SHIELD


def test_the_tooltip_and_the_editor_show_the_name(game):
    lua, ns = game
    S = ns.Searches
    got = _search(lua, ns, "water shield")
    pk = S.picker
    cell = next(c for c in pk.cells.values() if c._shown and c.value == WATER_SHIELD)
    lua.execute("AGPS_TIP = nil GameTooltip.SetText = function(self, t) AGPS_TIP = t end")
    cell._scripts.OnEnter(cell)
    assert str(lua.eval("AGPS_TIP")) == "Water Shield (ability_shaman_watershield)"
    cell._scripts.OnClick(cell)
    assert str(S.editor.iconName._text) == "Water Shield (ability_shaman_watershield)"


def test_the_folder_is_shipped_and_installed_with_the_world_grid_s(game):
    # (the install and the release zip take every AzerothGPS_WG* folder whole: cli.py's install, release.yml)
    from azerothgps import iconnames as IN
    from azerothgps.paths import ADDON_DIR
    folder = ADDON_DIR.parent / IN.FOLDER
    assert IN.FOLDER.startswith("AzerothGPS_WG")
    toc = (folder / f"{IN.FOLDER}.toc").read_text(encoding="utf-8")
    assert "## LoadOnDemand: 1" in toc and "IconNames.lua" in toc
    assert (folder / IN.FILE).stat().st_size < 2_500_000
