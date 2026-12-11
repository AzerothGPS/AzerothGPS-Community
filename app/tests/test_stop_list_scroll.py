"""A long list of stops scrolls (1.4.11, Kooki3z: "make the window scrollable if past this spot on expanded list like
the quest preview does"): with all the steps shown, the route panel on the map ends a little above the map's bottom
controls (Clear Route, the height profile strip), and past that its steps show as many whole lines as fit, the wheel over
it scrolling them (never zooming the map); detached, above the screen's bottom. A list that fits is laid out as before."""

import pytest

from test_map_redraw import game  # noqa: F401
from test_route_panel import KEYS, _route
from test_world_map_host import SETUP


def _steps(n):
    return "\n".join(("|cffffffff" if i == 1 else "|cffb0b0b0") + "%d. Walk 249 yd to Iron Deposit 26s|r" % i
                     for i in range(1, n + 1))


@pytest.fixture
def sl(game):  # noqa: F811
    lua, ns = game
    lua.execute(SETUP)
    st, G = ns.settings.gps, ns.GPS
    was = {k: st[k] for k in KEYS}
    st.shown, st.minimized = True, None
    st.navPanelDetached, st.navPanelDetachedHeight, st.navPanelPoint = False, None, None
    st.stepsAll, st.stepsCollapsed = True, False
    G.ApplySettings()
    old_steps = ns.Nav.StepsText
    lua.execute("AGPS_STEPS_N = 41")
    ns.Nav.StepsText = lua.eval("""function() local t = {}
      for i = 1, AGPS_STEPS_N do
        t[i] = (i == 1 and '|cffffffff' or '|cffb0b0b0') .. i .. '. Walk 249 yd to Iron Deposit 26s|r'
      end
      return table.concat(t, '\\n') end""")
    # (the map's window: the panel's top at 480, Clear Route's at 80, the map's bottom at 40; the strip hidden)
    p, rb = G.navPanel, G.routeButton
    p.GetTop = lua.eval("function() return 480 end")
    rb.GetTop = lua.eval("function() return 80 end")
    rb.Show(rb)
    G.navHome.GetBottom = lua.eval("function() return 40 end")
    if G.mx and G.mx.strip:
        G.mx.strip.Hide(G.mx.strip)
    frame = lua.eval("AzerothGPSFrame")
    yield lua, ns
    p.GetTop, rb.GetTop, G.navHome.GetBottom, p.IsMouseOver = None, None, None, None
    ns.Nav.StepsText = old_steps
    for k, v in was.items():
        st[k] = v
    frame.Show(frame)
    ns.Nav.Clear()
    ns.GPS.WorldMapChanged()
    ns.GPS.ApplySettings()


def _lay(lua, ns, n):
    lua.execute("AGPS_STEPS_N = %d" % n)
    _route(lua, ns)
    ns.GPS.navPanelSig = None
    ns.GPS.Update()
    return str(ns.GPS.stepsText._text).split("\n")


def test_a_41_stop_list_ends_above_clear_route_and_scrolls(sl):
    lua, ns = sl
    G = ns.GPS
    lines = _lay(lua, ns, 41)
    assert G.navPanel._shown and G.stepsText._shown
    assert G.stepsAllText is not None and 3 <= G.stepsFit < 41
    assert len(lines) == G.stepsFit and lines == _steps(41).split("\n")[:G.stepsFit]  # (from the top: step 1)
    # (the panel's bottom stays above Clear Route's top, with the gap)
    assert 480 - G.navPanel._h >= 80 + G.STEPS_FLOOR_GAP - 0.01
    # (the most that fits: one line more would cross it)
    assert 480 - (G.navPanel._h + 14) < 80 + G.STEPS_FLOOR_GAP
    # (the wheel over the panel: down a notch, three lines; the map's zoom untouched)
    G.navPanel.IsMouseOver = lua.eval("function() return true end")
    zoom = ns.settings.gps.zoom
    frame = lua.eval("AzerothGPSFrame")
    frame._scripts.OnMouseWheel(frame, -1)
    assert ns.settings.gps.zoom == zoom
    lines = str(G.stepsText._text).split("\n")
    assert lines[0].startswith("|cffb0b0b04. ") and len(lines) == G.stepsFit
    # (to the end and no further: the last step on the bottom line)
    for _ in range(30):
        G.StepsWheel(-1)
    lines = str(G.stepsText._text).split("\n")
    assert lines[-1].startswith("|cffb0b0b041. ") and len(lines) == G.stepsFit
    for _ in range(30):
        G.StepsWheel(1)
    assert str(G.stepsText._text).split("\n")[0].startswith("|cffffffff1. ")
    # (the times ticking keep where it was; a stop reached, the list one shorter: back to the top)
    G.StepsWheel(-1)
    _lay(lua, ns, 41)
    assert G.stepsScroll == 3
    _lay(lua, ns, 40)
    assert G.stepsScroll == 0 and str(G.stepsText._text).startswith("|cffffffff1. ")
    # (away from the panel the wheel zooms the map, as before)
    G.navPanel.IsMouseOver = lua.eval("function() return false end")
    assert not G.StepsWheel(-1)


def test_the_room_follows_the_maps_size(sl):
    lua, ns = sl
    G = ns.GPS
    _lay(lua, ns, 41)
    fit = G.stepsFit
    G.routeButton.GetTop = lua.eval("function() return 200 end")  # (a shorter window: Clear Route higher up)
    _lay(lua, ns, 41)
    assert G.stepsFit < fit and 480 - G.navPanel._h >= 200 + G.STEPS_FLOOR_GAP - 0.01
    # (with no update forced: the room is in the panel's signature, so the next update lays it out again)
    G.routeButton.GetTop = lua.eval("function() return 80 end")
    G.Update()
    assert G.stepsFit == fit


def test_a_5_stop_list_does_not_scroll(sl):
    lua, ns = sl
    G = ns.GPS
    lines = _lay(lua, ns, 5)
    assert G.stepsAllText is None and lines == _steps(5).split("\n")
    assert G.navPanel._h == 12 + 12 + 12 + 4  # (as before: the status, its margins, the steps' measured height)
    G.navPanel.IsMouseOver = lua.eval("function() return true end")
    assert not G.StepsWheel(-1)


def test_detached_it_scrolls_above_the_screens_bottom(sl):
    lua, ns = sl
    G, st = ns.GPS, ns.settings.gps
    st.navPanelDetached = True
    G.ApplySettings()
    G.navPanel.GetTop = lua.eval("function() return 300 end")
    _lay(lua, ns, 41)
    assert G.stepsAllText is not None and 300 - G.navPanel._h >= G.STEPS_FLOOR_GAP - 0.01
    assert G.navWheelOn  # (the panel takes the wheel itself while its steps scroll)
    # (sized by its corner: its own fit, "... N more steps", no scrolling)
    G.SizeNavDetached(300, 200)
    lines = _lay(lua, ns, 41)
    assert G.stepsAllText is None and len(lines) < 41 and not G.navWheelOn
