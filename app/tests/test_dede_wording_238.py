"""Item 238 (a German player via Kooki3z, 2026-12-09): the herb and ore finder's German wording.

The Available button's tooltip says what the state it's in does (one line for on, one for off), counts are grouped by
the language's own separator ("2.155 Fundorte"), ore nodes are "Erzvorkommen" (never "Ader"/"Adern"), and the German
text fits the finder's 300 px window."""

import re

import pytest

from test_node_skill import PRE

ADDON_W = 300  # (Lay.ShowNodeFinder's W)
ROW_W = ADDON_W - 28  # (its rows' width)
CHAR_W = 6  # (the stand-in widgets' text: 6 px a character, as test_locales' window test)
COLOR = re.compile(r"\|c[0-9a-fA-F]{8}|\|r")


def _shown(text: str) -> str:
    """What the font string shows: no color codes, "||" as one "|"."""
    return COLOR.sub("", text).replace("||", "|")


@pytest.fixture(scope="module")
def de():
    pytest.importorskip("lupa.lua51")
    from azerothgps.gameharness import start
    return start(pre=PRE, locale="deDE")


@pytest.fixture(scope="module")
def en():
    pytest.importorskip("lupa.lua51")
    from azerothgps.gameharness import start
    return start(pre=PRE)


def _tooltip(lua, ns, on: bool) -> list[str]:
    ns.settings.gps.nodeAvailable = on
    f = ns.Layers.ShowNodeFinder()
    lines = []
    lua.globals().GameTooltip.AddLine = lambda self, text, *a: lines.append(str(text))
    f.available._scripts.OnEnter(f.available)
    return lines


# ------------------------------------------------------------------------------------------------- the number helper
@pytest.mark.parametrize("loc, n, want", [
    ("enUS", 2155, "2,155"), ("deDE", 2155, "2.155"), ("deDE", 1234567, "1.234.567"), ("frFR", 2155, "2 155"),
    ("ruRU", 12345, "12 345"), ("esES", 2155, "2.155"), ("itIT", 2155, "2.155"), ("ptBR", 2155, "2.155"),
    ("koKR", 2155, "2,155"), ("deDE", 999, "999"), ("deDE", 0, "0"), ("deDE", -2155, "-2.155"),
])
def test_a_count_is_grouped_by_the_languages_separator_without_the_games_helper(en, loc, n, want):
    lua, ns = en
    g = lua.globals()
    keep_b, keep_l = g.BreakUpLargeNumbers, g.GetLocale
    try:
        g.BreakUpLargeNumbers = None
        lua.execute(f'GetLocale = function() return "{loc}" end')
        assert ns.Layers.Thousands(n) == want
    finally:
        g.BreakUpLargeNumbers, g.GetLocale = keep_b, keep_l


def test_a_count_uses_the_games_own_grouping_when_it_has_one(en):
    # (BreakUpLargeNumbers follows the client's language; the import's counts used it already, GM2Thousands)
    lua, ns = en
    g = lua.globals()
    keep = g.BreakUpLargeNumbers
    try:
        lua.execute('BreakUpLargeNumbers = function(n) return "game:" .. n end')
        assert ns.Layers.Thousands(2155) == "game:2155"
        assert lua.eval("rawequal")(ns.Layers.GM2Thousands, ns.Layers.Thousands)
    finally:
        g.BreakUpLargeNumbers = keep


# ------------------------------------------------------------------------------------------------- the tooltip
def test_the_available_tooltip_says_what_its_state_does(en):
    lua, ns = en
    on = _tooltip(lua, ns, True)
    off = _tooltip(lua, ns, False)
    assert any(s.startswith("Only the herbs and ore your current skill can gather") for s in on)
    assert not any(s.startswith("Every herb and ore shows") for s in on)
    assert any(s.startswith("Every herb and ore shows") for s in off)
    assert not any(s.startswith("Only the herbs and ore") for s in off)


def test_the_german_tooltip_and_skills_line_read_as_the_player_wrote_them(de):
    lua, ns = de
    on, off = _tooltip(lua, ns, True), _tooltip(lua, ns, False)
    assert any(s.startswith("Es werden nur Kräuter- und Erzvorkommen angezeigt") for s in on)
    assert any(s.startswith("Alle Kräuter- und Erzvorkommen werden angezeigt") for s in off)
    skills = [s for s in off if s.startswith("Aktuelle Fertigkeiten")]
    assert skills and _shown(skills[0]) == "Aktuelle Fertigkeiten: Kräuterkunde 100 | Bergbau 0"


# ------------------------------------------------------------------------------------------------- the German words
def test_the_german_finder_wording(de):
    lua, ns = de
    L, F = ns.L, ns.Format
    assert L["Find Herbs and Ore"] == "Kräuter- und Erzsuche"
    assert L["Type a name, then click herbs or veins to show only those on the map."] == (
        "Gib einen Namen ein und wähle anschließend ein Kraut oder Erzvorkommen aus, um es auf der Karte anzuzeigen.")
    lua.execute('AGPS_GL = GetLocale; GetLocale = function() return "deDE" end; '
                'AGPS_BU = BreakUpLargeNumbers; BreakUpLargeNumbers = nil')
    try:
        row = F(L["%s  |cff9d9d9dore, %s known|r"], "Kupfervorkommen", ns.Layers.Thousands(2155))
    finally:
        lua.execute("GetLocale = AGPS_GL; BreakUpLargeNumbers = AGPS_BU")
    assert _shown(row) == "Kupfervorkommen  Erz, 2.155 Fundorte"


def test_no_german_string_calls_an_ore_node_an_ader():
    from azerothgps import localeglossary as g
    for en, de in g.locale_pairs("deDE"):
        assert not re.search(r"(?<![a-zäöüß])adern?\b|(erz|kupfer|zinn|silber|gold|eisen|mithril|thorium)adern?\b",
                             de, re.I), (en, de)
    assert g.misses(g.load(), "deDE") == []


def test_the_glossarys_hand_terms_catch_an_ader(tmp_path):
    from azerothgps import localeglossary as g
    (tmp_path / "deDE.lua").write_text('L["Copper Vein"] = "Kupferader"\nL["veins"] = "Erzvorkommen"\n', encoding="utf-8")
    got = g.misses({"terms": []}, "deDE", tmp_path)
    assert [m[2] for m in got] == ["Copper Vein"]


# ------------------------------------------------------------------------------------------------- it fits
def test_the_german_finder_text_fits_its_window(de):
    lua, ns = de
    L, F = ns.L, ns.Format
    # (the title, beside the window's close button: 40 px kept for it)
    assert len(_shown(L["Find Herbs and Ore"])) * CHAR_W <= ADDON_W - 40
    # (a row with a long German name and a four-figure count, the most of one kind a player has: within the row)
    row = F(L["%s  |cff9d9d9dore, %s known|r"], "Reiches Thoriumvorkommen", "2.155")
    assert len(_shown(row)) * CHAR_W <= ROW_W, _shown(row)
    # (the skills line is a tooltip line added unwrapped: the tooltip widens to it, so it only has to stay a sane one
    # line, under 400 px at the most skill both can have)
    skills = F(L["Your skill: Herbalism %d, Mining %d"], 300, 300)
    assert len(_shown(skills)) * CHAR_W <= 400, _shown(skills)
