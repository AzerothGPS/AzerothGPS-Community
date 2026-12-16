"""A question's window grows to fit its text (1.4.13).

Reported by Kooki3z (screenshot, test build main 76d176e7): "This route goes through Dun Algaz, Helm's Bed Lake, North
Gate Outpost (Alliance guards). Take it?" ran its third line behind the Yes and No buttons. The window's height came
from the text's GetStringHeight, measured while the window was hidden and its text's width only given by two anchors
(not laid out yet): one line's height, the buttons pinned to the window's bottom over the rest.

Every question (G.Confirm, G.ConfirmHostile, ..., all ns.Ask) now gives its text the window's width less its margins
before measuring it (ns.FitAsk), measures again once shown, and hangs its buttons under the text. The stand-in here
wraps the text only at a width it was given, as the game does before a layout: unwrapped (one line) otherwise.
"""

import math

import pytest

from test_setup import _start
from test_whatsnew import UPDATING

CHAR_W, LINE_H = 7, 14  # (GameFontHighlight, near enough)


@pytest.fixture(scope="module")
def game():
    return _start(saved=UPDATING)


def _wrap_like_the_game(lua, fs):
    """fs measured as the game measures a text not laid out: wrapped at the width it was given, else one line."""
    fn = lua.eval(f"""
      function(s)
        local text = tostring(s._text or "")
        if text == "" then return 0 end
        local lines = 0
        for para in (text .. "\\n"):gmatch("(.-)\\n") do
          local px = #para * {CHAR_W}
          lines = lines + (s._w and math.max(1, math.ceil(px / s._w)) or 1)
        end
        return lines * {LINE_H}
      end
    """)
    fs.GetStringHeight = fn


def _offset(pt):
    """A SetPoint's recorded call -> (relative region or None, relative point, y)."""
    vals = list(pt.values())
    if len(vals) >= 5:
        return vals[1], vals[2], vals[4]
    return None, vals[0], vals[2] if len(vals) >= 3 else 0


def _shown_height(f):
    """The text's height as it shows, laid out: wrapped at the window's width less its margins."""
    width = (f.fitW or 300) - 2 * 16
    return sum(max(1, math.ceil(len(p) * CHAR_W / width)) for p in str(f.text._text).split("\n")) * LINE_H


def _layout(lua, f, shown=None):
    """(text top, text bottom, the shown buttons' tops and bottoms, the window's height), down from its top, as the game
    lays it out: the text as tall as it shows (`shown`, else _shown_height), whatever was measured."""
    H = f._h
    same = lua.eval("rawequal")
    text_pt = f.text._pts["TOPLEFT"]
    _, _, ty = _offset(text_pt)
    t_top = -ty
    t_bot = t_top + (shown if shown is not None else _shown_height(f))
    out = []
    for b in (f.yes, f.no):
        if not b._shown:
            continue
        bh = b._h or 22
        for point, pt in b._pts.items():
            rel, relpoint, y = _offset(pt)
            if point.startswith("BOTTOM") and (rel is None or same(rel, f)) and relpoint.startswith("BOTTOM"):
                bottom = H - y
                out.append((bottom - bh, bottom))
            elif point.startswith("TOP") and same(rel, f.text) and relpoint.startswith("BOTTOM"):
                top = t_bot - y
                out.append((top, top + bh))
            else:
                raise AssertionError(f"button anchored a way the test can't place: {point} {relpoint}")
    return t_top, t_bot, out, H


TOWNS = ["Dun Algaz", "Helm's Bed Lake", "North Gate Outpost"]


@pytest.mark.parametrize("towns", [
    TOWNS,
    TOWNS + ["Thelsamar", "Algaz Station", "Menethil Harbor", "Dun Modr", "Greenwarden's Grove", "Farstrider Lodge"],
])
def test_a_long_town_list_stays_above_the_buttons(game, towns):
    lua, ns = game
    # (the window made by a short question first, as in play: the long one reuses it)
    nothing = lua.eval("function() end")
    ns.GPS.Confirm("Go?", nothing, nothing)
    f = lua.eval("AGPS_NS.lastAsk")
    _wrap_like_the_game(lua, f.text)
    ns.GPS.ConfirmHostile(lua.table_from(towns), "H", nothing, nothing)
    assert lua.eval("rawequal")(f, lua.eval("AGPS_NS.lastAsk")), "the same window, asked again"
    f = lua.eval("AGPS_NS.lastAsk")
    text = str(f.text._text)
    assert "Alliance guards" in text and towns[-1] in text
    lines = math.ceil(len(text) * CHAR_W / ((f.fitW or 300) - 2 * (ns.ASK_PAD or 16)))
    assert lines >= 3, "the test's question should wrap to three lines or more"

    t_top, t_bot, buttons, H = _layout(lua, f)
    assert buttons, "no buttons shown"
    for top, bottom in buttons:
        assert t_bot <= top, f"text bottom {t_bot} runs behind a button (its top {top})"
        assert bottom <= H, f"a button (bottom {bottom}) hangs out of the window ({H} tall)"
    assert t_bot - t_top == lines * LINE_H


def test_a_question_with_a_checkbox_keeps_the_box_between_text_and_buttons(game):
    lua, ns = game
    ns.Ask("AGPSTestConfirmFitCheck", "Go?", "Yes", "No", None, None)
    f = lua.eval("AGPS_NS.lastAsk")
    _wrap_like_the_game(lua, f.text)
    long = "This route goes through " + ", ".join(TOWNS * 3) + " (Alliance guards). Take it?"
    ns.Ask("AGPSTestConfirmFitCheck", long, "Yes", "No", None, None, lua.table_from({"check": "Don't ask again"}))
    t_top, t_bot, buttons, H = _layout(lua, f)
    for top, bottom in buttons:
        assert t_bot + ns.ASK_CHECK_ROOM <= top
        assert bottom <= H
    # (the next question without one: no room kept for it)
    ns.Ask("AGPSTestConfirmFitCheck", long, "Yes", "No", None, None)
    t_top, t_bot, buttons, H2 = _layout(lua, f)
    assert H2 == H - ns.ASK_CHECK_ROOM
    for top, _ in buttons:
        assert top == t_bot + ns.ASK_TEXT_GAP


def test_the_window_is_measured_again_once_shown(game):
    lua, ns = game
    ns.Ask("AGPSTestConfirmFitRefit", "Go?", "Yes", "No", None, None)
    f = lua.eval("AGPS_NS.lastAsk")
    assert f.refit
    f.text.GetStringHeight = lua.eval("function() return 70 end")  # (laid out now: the game's own measure)
    f._scripts.OnUpdate(f, 0.01)
    assert not f.refit
    t_top, t_bot, buttons, H = _layout(lua, f, shown=70)
    for top, bottom in buttons:
        assert t_bot <= top and bottom <= H


def test_a_single_button_message_fits_too(game):
    lua, ns = game
    ns.Ask("AGPSTestConfirmFitSingle", "Hi", "OK", None, None, None)
    f = lua.eval("AGPS_NS.lastAsk")
    _wrap_like_the_game(lua, f.text)
    ns.Ask("AGPSTestConfirmFitSingle", "word " * 80, "OK", None, None, None, lua.table_from({"single": True}))
    t_top, t_bot, buttons, H = _layout(lua, f)
    assert len(buttons) == 1
    top, bottom = buttons[0]
    assert t_bot <= top and bottom <= H
