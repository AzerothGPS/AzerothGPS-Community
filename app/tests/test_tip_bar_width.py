"""The map tip's strip stays left of Confirm Route (1.4.11, Kooki3z: "can we make sure the tips window doesn't go past
this green line?"): its right edge, the X with it, kept short of Confirm Route / Clear Route, the coordinates line or
other frames at its height on the map's bottom (MapTips.ClearOfRight), a 6-unit gap; the width it had without them when
none shows. Placed again while shown, as they come and go and the map is sized. A tip too long for one line there wraps
to two, the strip growing upward; past that the client's "..." and the whole tip in its tooltip."""

import pytest

pytest.importorskip("lupa.lua51")

from test_map_tips import _close, _open, _tick, g, game  # noqa: F401,E402

# (the button layer's bottom left at 100, 100 on the screen; Confirm Route 200 to 328 across, 40 to 62 up on it)
RB_LEFT = 200


def _setup(lua, ns):
    G = ns.GPS
    top, rb = G.topLayer, G.routeButton
    top.GetLeft = lua.eval("function() return 100 end")
    top.GetBottom = lua.eval("function() return 100 end")
    top.GetWidth = lua.eval("function() return 700 end")
    rb.GetRect = lua.eval("function() return 100 + %d, 100 + 40, 128, 22 end" % RB_LEFT)
    return top, rb


def _restore(ns):
    G = ns.GPS
    G.topLayer.GetLeft = G.topLayer.GetBottom = G.topLayer.GetWidth = None
    G.routeButton.GetRect = None
    if G.tips:
        G.tips.text.GetUnboundedStringWidth = None


def _right(ns, tip):
    G = ns.GPS
    x0 = (G.MAP_BUTTON_INSET or 3) + (G.MAP_BUTTON or 32) + ns.MapTips.GAP
    return x0 + tip._w


def _text_width(lua, ns, w):
    ns.GPS.tips.text.GetUnboundedStringWidth = lua.eval("function() return %d end" % w)


def test_its_right_edge_stays_left_of_confirm_route_and_full_width_without_it(g):
    lua, ns = g
    MT = ns.MapTips
    top, rb = _setup(lua, ns)
    try:
        MT.Make(ns.GPS)
        _text_width(lua, ns, 260)  # (one line: wider than the room left of Confirm Route, not the map's)
        rb.Hide(rb)
        tip = _open(ns)
        assert tip._shown
        full = tip._w
        assert _right(ns, tip) > RB_LEFT  # (without Confirm Route: as wide as its text, past where it would be)
        _close(ns)
        rb.Show(rb)
        tip = _open(ns)
        assert tip._shown and _right(ns, tip) <= RB_LEFT - MT.CLEAR_GAP
        # (Confirm Route hidden while it shows: back to the full width on its next placing, a quarter second on)
        rb.Hide(rb)
        _tick(tip, MT.REPLACE_EVERY + 0.01)
        assert tip._shown and tip._w == full
        rb.Show(rb)
        _tick(tip, MT.REPLACE_EVERY + 0.01)
        assert _right(ns, tip) <= RB_LEFT - MT.CLEAR_GAP
        # (a frame below its height, the coordinates line under Confirm Route: not in its way)
        rb.GetRect = lua.eval("function() return 100 + %d, 100 + 2, 128, 12 end" % RB_LEFT)
        _tick(tip, MT.REPLACE_EVERY + 0.01)
        assert tip._w == full
    finally:
        _close(ns)
        rb.Show(rb)
        _restore(ns)


def test_a_long_tip_wraps_to_two_lines_growing_upward(g):
    lua, ns = g
    MT = ns.MapTips
    top, rb = _setup(lua, ns)
    try:
        MT.Make(ns.GPS)
        rb.Show(rb)
        _text_width(lua, ns, 40)  # (short: one line, as before)
        tip = _open(ns)
        assert tip._h == MT.H and tip.text._wrap is False
        _close(ns)
        _text_width(lua, ns, 600)  # (too long for the room left of Confirm Route: two lines)
        tip = _open(ns)
        assert tip._shown and tip._h == MT.H2 and tip.text._wrap is True
        assert tip._pts["BOTTOMLEFT"] is not None  # (its bottom kept: it grows upward)
        assert _right(ns, tip) <= RB_LEFT - MT.CLEAR_GAP
        # (the whole tip on the mouse over, past what two lines show)
        lua.execute("AGPS_TIP_LINES = {} "
                    "GameTooltip.AddLine = function(s, t, ...) AGPS_TIP_LINES[#AGPS_TIP_LINES + 1] = t end")
        tip._scripts.OnEnter(tip)
        lines = [str(v) for v in lua.globals().AGPS_TIP_LINES.values()]
        assert str(tip.tip.text) in lines
        # (short again: back to one line)
        _close(ns)
        _text_width(lua, ns, 40)
        tip = _open(ns)
        assert tip._h == MT.H and tip.text._wrap is False
    finally:
        lua.execute("GameTooltip.AddLine = nil")
        _close(ns)
        _restore(ns)


def test_no_room_left_of_confirm_route_no_tip(g):
    lua, ns = g
    MT = ns.MapTips
    top, rb = _setup(lua, ns)
    try:
        MT.Make(ns.GPS)
        rb.Show(rb)
        rb.GetRect = lua.eval("function() return 100 + 120, 100 + 40, 128, 22 end")  # (the smallest map: right by it)
        tip = _open(ns)
        assert not tip._shown
    finally:
        _close(ns)
        _restore(ns)
