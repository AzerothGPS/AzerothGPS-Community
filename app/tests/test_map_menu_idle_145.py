"""The map menu closes by itself after 20 seconds untouched (MENU_IDLE), with the mouse (1.4.5, Kooki3z 2026-12-02: "map
menu is suppose to close after 20s untouched and it doesn't now").

With a controller connected (Kooki3z's PC has an Xbox and a DualSense paired) and controller support on (the default),
the pad is bound while the map is open, and Pad.Tick held the menu open every frame while it was shown, whether the
pad or the mouse was in use: a mouse player's menu never closed. Now the pad holds it only while it's in use
(Pad.used); its presses keep it open anyway (Pad.MenuRun).

Every shown frame's OnUpdate runs here, as the game runs them, the clock (GetTime) along with them."""

import pytest

pytest.importorskip("lupa.lua51")

from test_controller import PAD_STUBS  # noqa: E402

FRAMES = r"""
function AGPS_VISIBLE(w)
  local n = 0
  while w and w ~= UIParent and n < 60 do
    if not w._shown then return false end
    w = w._parent
    n = n + 1
  end
  return true
end
-- `secs` of frames of `dt` seconds: every visible frame's OnUpdate, GetTime along
function AGPS_RUN(secs, dt)
  dt = dt or 0.25
  for _ = 1, math.floor(secs / dt + 0.5) do
    AGPS_T = AGPS_T + dt
    local list = {}
    for _, w in ipairs(AGPS_WIDGETS) do list[#list + 1] = w end
    for _, w in ipairs(list) do
      local f = w._scripts and w._scripts.OnUpdate
      if f and AGPS_VISIBLE(w) then f(w, dt) end
    end
  end
end
AGPS_HOVER = false
"""


@pytest.fixture(scope="module")
def game():
    from azerothgps.gameharness import start
    lua, ns = start()
    lua.execute(PAD_STUBS)
    lua.execute(FRAMES)
    ns.Nav.FUN = False
    ns.db.padOffered = True
    G = ns.GPS
    lua.globals().AGPS_TMP = G.mapButton
    lua.execute("AGPS_TMP.IsMouseOver = function() return AGPS_HOVER end AGPS_TMP = nil")
    return lua, ns


@pytest.fixture(params=["window", "world map"])
def mode(request, game):
    lua, ns = game
    G, st = ns.GPS, ns.settings.gps
    was = (st.useWorldMap, st.shown, st.minimized, st.padControl)
    st.shown, st.minimized, st.padControl = True, None, True
    if request.param == "world map":
        from test_world_map_host import SETUP
        lua.execute(SETUP)
        st.useWorldMap = True
        G.ApplySettings()
        lua.globals().AzerothGPS_ToggleMap()
        assert G.WorldMapHosted() and lua.eval("AGPS_VISIBLE")(G.mapButton)
    else:
        st.useWorldMap = False
        G.ApplySettings()
    lua.globals().AGPS_HOVER = False
    yield lua, ns
    G.mapMenu.Hide(G.mapMenu)
    ns.Pad.used = False
    lua.execute("AGPS_PAD.enabled = true if WorldMapFrame then WorldMapFrame:Hide() end ToggleWorldMap = nil")
    st.useWorldMap, st.shown, st.minimized, st.padControl = was
    G.WorldMapChanged()
    G.ApplySettings()


def _open(lua, ns):
    G = ns.GPS
    m = G.mapMenu
    if m._shown:
        m.Hide(m)
    G.mapButton._scripts.OnClick(G.mapButton)
    if m._scripts.OnShow:
        m._scripts.OnShow(m)  # (the game runs it as it shows; the stand-in's Show doesn't)
    assert m._shown and lua.eval("AGPS_VISIBLE")(m)  # (on the screen: its OnUpdate runs)
    return m


def _run(lua, secs):
    lua.eval("AGPS_RUN")(secs)


def _no_pad(lua, ns):
    lua.execute("AGPS_PAD.enabled = false")
    ns.Pad.Apply()
    assert not ns.Pad.bound


def test_the_map_menu_closes_after_20_seconds_untouched(mode):
    lua, ns = mode
    _no_pad(lua, ns)
    m = _open(lua, ns)
    _run(lua, 19.5)
    assert m._shown
    _run(lua, 1)
    assert not m._shown


def test_a_hover_keeps_it_open_and_it_closes_20_seconds_after(mode):
    lua, ns = mode
    _no_pad(lua, ns)
    m = _open(lua, ns)
    _run(lua, 15)
    lua.globals().AGPS_HOVER = True
    _run(lua, 1)  # (over it from 15 s to 16 s)
    lua.globals().AGPS_HOVER = False
    _run(lua, 9)
    assert m._shown  # (25 s)
    _run(lua, 10.5)
    assert m._shown  # (35.5 s: 19.5 s since)
    _run(lua, 1)
    assert not m._shown  # (36.5 s)


def test_with_a_controller_connected_the_mouse_s_menu_still_closes(mode):
    lua, ns = mode
    ns.Pad.used = False  # (the mouse in use)
    ns.Pad.Apply()
    assert ns.Pad.bound  # (a controller connected and the map open: the pad's buttons bound)
    m = _open(lua, ns)
    _run(lua, 21)
    assert not m._shown


def test_the_controller_in_use_still_holds_its_menu(mode):
    lua, ns = mode
    ns.Pad.used = True
    ns.Pad.Apply()
    assert ns.Pad.bound
    m = _open(lua, ns)
    assert ns.Pad.MenuOpen()
    _run(lua, 25)
    assert m._shown
