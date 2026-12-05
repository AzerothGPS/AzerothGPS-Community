"""The data volunteers' section (1.4.6; Kooki3z 2026-12-02): at the bottom of Options > General, with what volunteering
gives (the in-game Report a Problem button) and the two ways a Collector sends its data, each with a Copy Link (the
game can't open links: the copy window, Import.lua's I.ShowCopyLine); the setup's volunteers page says the same, with
the same Copy Link rows."""

import pytest

pytest.importorskip("lupa.lua51")

LINKS = {"contribute": "https://azerothgps.com/contribute/", "collector": "https://azerothgps.com/collector/"}


@pytest.fixture()
def game():
    from azerothgps.gameharness import start
    lua, ns = start()
    yield lua, ns


def _texts(lua, frame):
    """Every text on an options page, in the order it was made (top to bottom)."""
    got = lua.eval("""function(page)
      local out = {}
      for _, w in ipairs(AGPS_WIDGETS) do
        local p, on = w._parent, false
        while p do
          if p == page then on = true break end
          p = p._parent
        end
        if on and type(w._text) == "string" then out[#out + 1] = w._text end
      end
      return out
    end""")(frame)
    return [str(t) for t in got.values()]


def test_the_volunteers_section_is_the_last_on_general_with_copy_links(game):
    lua, ns = game
    O = ns.Options
    assert O.ShowPage("General") is True
    page = O.pages["General"].child
    texts = _texts(lua, page)
    heads = [t for t in texts if t in ("Help improve AzerothGPS", "Language and units", "Chat", "Search")]
    assert heads and heads[-1] == "Help improve AzerothGPS"  # (the bottom section now)
    joined = " ".join(texts[len(texts) - 1 - texts[::-1].index("Help improve AzerothGPS"):])
    assert "Report a Problem button sends us debug information" in joined
    assert "azerothgps.com/contribute" in joined and "azerothgps.com/collector" in joined
    assert "Collected:" in joined and "Never players, chat" in joined
    for lid, url in LINKS.items():
        b = O["copyLink_" + lid]
        assert b is not None and str(b.GetText(b)) == "Copy Link"
        b._scripts["OnClick"](b)
        win = lua.eval("AzerothGPSCopyLine")
        assert win._shown and str(win.edit.GetText(win.edit)) == url


def _same(lua, a, b):
    return bool(lua.eval("rawequal")(a, b))


def _volunteers_page(lua, ns):
    """The setup opened on the volunteers' page alone (as an updating player gets it), its panel."""
    S = ns.Setup
    S.PAGES = None
    S.OpenVolunteers()
    assert S.Shown() and str(S.pages[S.at].id) == "volunteers"
    return S, S.window.panels.volunteers


def test_the_setup_volunteers_page_is_a_radio_list_picked_with_the_controller(game):
    lua, ns = game
    S, pn = _volunteers_page(lua, ns)
    assert len(list(S.window.cards.values())) == 0 or not any(c._shown for c in S.window.cards.values())
    radios = list(pn.radios.values())
    assert [str(b.role) for b in radios] == ["none", "scanner", "collector"]
    assert [str(b.name._text) for b in radios] == ["Neither", "Scanner", "Collector"]
    assert str(radios[0].desc._text) == "Nothing is scanned, sent or kept."
    assert str(radios[1].desc._text).startswith("Notes the NPCs and places you see")
    # (1.4.7.1, opt-in: the page asks, nothing picked on it; the controller's focus on the first)
    assert [b.dot.GetChecked(b.dot) for b in radios] == [False, False, False]
    assert _same(lua, S.focus, radios[0])
    S.PadDo("a")
    assert str(ns.settings.gps.volunteerRole) == "none" and ns.db.volunteerPicked is True
    assert [b.dot.GetChecked(b.dot) for b in radios] == [True, False, False]
    S.PadDo("down")
    S.PadDo("down")
    assert _same(lua, S.focus, radios[2])
    S.PadDo("a")
    assert str(ns.settings.gps.volunteerRole) == "collector"
    S.PadDo("down")  # (on to the Copy Links)
    assert str(S.focus.GetText(S.focus)) == "Copy Link"


def test_the_setup_volunteers_page_has_the_same_lines_and_copy_links(game):
    lua, ns = game
    S, pn = _volunteers_page(lua, ns)
    texts = [str(t._text) for t in pn.texts.values()]
    assert any("Report a Problem button sends us debug information" in t for t in texts)
    assert any(t.startswith("Collectors send their collected data") for t in texts)
    assert any(t.startswith("Collected:") and "Never players, chat" in t for t in texts)
    assert texts[-1] == ("Nothing is scanned or sent unless you pick Scanner or Collector. Change it any time in "
                         "Options > General.")
    for lid, url in LINKS.items():
        b = pn["copy_" + lid]
        assert str(b.GetText(b)) == "Copy Link"
        b._scripts["OnClick"](b, "LeftButton")
        assert str(lua.eval("AzerothGPSCopyLine").edit.GetText(lua.eval("AzerothGPSCopyLine").edit)) == url
    # (the copy window's title: the link's, and the /way line's again for a stop)
    ns.Import.ShowCopyLine("/way 1 2")
    assert str(lua.eval("AzerothGPSCopyLine").edit.GetText(lua.eval("AzerothGPSCopyLine").edit)) == "/way 1 2"


def test_the_setup_volunteers_text_wraps_within_the_window(game):
    lua, ns = game
    S, pn = _volunteers_page(lua, ns)
    f = S.window
    x = pn._pts["TOPLEFT"][4]  # (anchored at the window's TOPLEFT, x in)
    assert x >= 16
    assert pn._w + x <= S.W - 16  # (the panel inside the window, a margin each side)
    for t in pn.texts.values():  # (every line of text: wrapped, no wider than the panel)
        assert t._wrap is True and t._w is not None and t._w <= pn._w
    for b in pn.radios.values():
        assert b._w <= pn._w and b.desc._w + 24 <= pn._w
    for lid in LINKS:
        row = pn["copy_" + lid]._parent
        assert row._w <= pn._w
    # (the window tall enough for the panel: it grows to it)
    assert f._h >= -f.top + 44 + pn._h
