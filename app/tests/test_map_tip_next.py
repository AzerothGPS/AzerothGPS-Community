"""The tip popup's Next Tip (1.4.11, Kooki3z: "add button that says Next Tip here"): a gold button in the popup's empty
bottom-right corner shows the next tip in the same popup, "Tip N of M" with it, after the last the first. Kept as the
last tip shown (the strip's next is the one after it). With a tip's Open Settings both on the bottom row, Next Tip the
rightmost. The controller's D-pad right presses it."""

import pytest

pytest.importorskip("lupa.lua51")

from test_map_tips import _close, _open, g, game  # noqa: F401,E402


def _popup_for(lua, ns, i):
    MT = ns.MapTips
    p = MT.OpenMore(ns.GPS, i)
    assert p is not None and p._shown and p.index == i
    return p


def test_next_tip_shows_the_next_one_updates_the_count_and_wraps(g):
    lua, ns = g
    MT = ns.MapTips
    n = MT.Count()
    try:
        p = _popup_for(lua, ns, 1)
        nx = p.nextTip
        assert nx is not None and nx._shown and str(nx.GetText(nx)) == "Next Tip"
        assert nx.agpsGold  # (the setup's gold button: the button standard)
        pt = nx._pts["BOTTOMRIGHT"]
        assert lua.eval("rawequal")(pt[2], p) and pt[3] == "BOTTOMRIGHT"  # (its bottom-right corner)
        nx._scripts.OnClick(nx)
        assert p._shown and p.index == 2
        assert str(p.foot._text) == "Tip 2 of %d" % n
        assert str(p.body._text) == str(MT.TIPS[2].more)
        assert ns.db.mapTipLast == 2  # (seen: the strip goes on after it)
        # (the last one, then round to the first)
        _popup_for(lua, ns, n)
        nx._scripts.OnClick(nx)
        assert p.index == 1 and str(p.foot._text) == "Tip 1 of %d" % n
        # (the strip's next tip, the menu opened: the one after the popup's last)
        p.Hide(p)
        tip = _open(ns)
        assert tip._shown and tip.index == 2
    finally:
        _close(ns)
        p = MT.Popup()
        if p is not None:
            p.Hide(p)


def test_with_open_settings_both_on_the_bottom_row_next_tip_rightmost(g):
    lua, ns = g
    MT = ns.MapTips
    i = next(k for k in range(1, MT.Count() + 1) if MT.HasTarget(MT.TIPS[k]))
    try:
        p = _popup_for(lua, ns, i)
        assert p.open._shown and p.nextTip._shown
        pt = p.open._pts["BOTTOMRIGHT"]
        assert lua.eval("rawequal")(pt[2], p.nextTip) and pt[3] == "BOTTOMLEFT" and pt[4] < 0
        # (wide enough for the count, both buttons and the gaps)
        need = 18 + p.foot.GetStringWidth(p.foot) + 2 * MT.ROW_GAP + p.nextTip.GetWidth(p.nextTip) + 14 \
            + p.open.GetWidth(p.open) + MT.ROW_GAP
        assert p._w >= need
    finally:
        p = MT.Popup()
        if p is not None:
            p.Hide(p)


def test_the_controllers_dpad_right_presses_it(g):
    lua, ns = g
    MT = ns.MapTips
    try:
        p = _popup_for(lua, ns, 3)
        assert MT.PadRun(lua.table_from({"panRight": True})) is True
        assert p._shown and p.index == 4
        # (closed: not ours)
        p.Hide(p)
        assert MT.NextTip() is None
    finally:
        p = MT.Popup()
        if p is not None:
            p.Hide(p)
