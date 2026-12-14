"""The map's icon buttons cost nothing a frame while no tooltip is up (1.4.12, frame cost; the whole addon, gameharness).

Kooki3z's StutterAlert on 1.4.11: AzerothGPS 1.19 ms every frame over 11 hours of play, the top addon by far. Each of
the map's icon buttons (GPSFrame's PoiButton: the flight masters, docks, NPCs, quests, city towers) had an OnUpdate of
its own, for a dock's tooltip counting down, run every frame of every shown button for nothing: some 45 of them on the
map in a city, 0.32 ms a frame of the stutter lane's probe standing still. Now a button's OnUpdate is set only while a
dock's tooltip is up on it (G.PoiDockTick), and taken off as it goes.

The frames go by the slow client's instruction clock (test_frame_budget's VM_PER_MS), counted finer here (every 50
instructions) since the costs are small."""

import pytest

from test_frame_budget import VM_PER_MS

EVERY = 50
FRAMES = 120
CAP_MS = 0.02  # (main: ~0.1-0.3 ms a frame with a city's icons shown)

CLOCK = """(function(every)
  AGPS_VM = 0
  debug.sethook(function() AGPS_VM = AGPS_VM + every end, "", every)
  return function() debug.sethook() end
end)"""


@pytest.fixture(scope="module")
def city():
    pytest.importorskip("lupa.lua51")
    from azerothgps.gameharness import start

    lua, ns = start(pre='UnitFactionGroup = function() return "Horde", "Horde" end; AGPS_LEVEL = 30')
    ns.Nav.FUN = False
    ns.CharDB().faction = "Horde"
    lua.execute("AGPS_MAP = 1454; AGPS_POS = { 1630.0, -4380.0, 1 }")  # (Orgrimmar)
    st = ns.settings.gps
    st.shown, st.minimized = True, None
    ns.GPS.ApplySettings()
    lua.execute("AGPS_T = AGPS_T + 5")
    ns.GPS.Redraw()
    ns.GPS.Update()
    return lua, ns


def _shown_buttons(ns):
    return [b for b in ns.GPS.poiButtons.values() if b._shown]


def test_a_city_map_has_icon_buttons_shown(city):
    lua, ns = city
    assert len(_shown_buttons(ns)) >= 5


def test_no_icon_button_runs_an_onupdate_with_no_tooltip_up(city):
    lua, ns = city
    lua.execute("GameTooltip:SetOwner(UIParent)")
    running = [b for b in _shown_buttons(ns) if b._scripts.OnUpdate]
    assert not running, f"{len(running)} of the map's icon buttons run an OnUpdate every frame"


def test_the_icon_buttons_cost_under_the_cap_a_frame(city):
    lua, ns = city
    buttons = _shown_buttons(ns)
    undo = lua.eval(CLOCK)(EVERY)
    try:
        run = lua.eval("""function(bs, n)
          local a = AGPS_VM
          for _ = 1, n do
            for i = 1, #bs do
              local f = bs[i]._scripts.OnUpdate
              if f then f(bs[i], 1 / 60) end
            end
          end
          return AGPS_VM - a
        end""")
        lua.execute("GameTooltip:SetOwner(UIParent)")
        vm = run(lua.table_from(buttons), FRAMES)
    finally:
        undo()
    ms = vm / VM_PER_MS / FRAMES
    print(f"{len(buttons)} icon buttons: {ms:.4f} ms a frame")
    assert ms < CAP_MS, f"the map's {len(buttons)} icon buttons cost {ms:.3f} ms a frame"


def test_a_docks_tooltip_still_counts_down_and_stops_when_it_goes(city):
    lua, ns = city
    G = ns.GPS
    b = G.poiButtons[1]
    was = b.dock
    lua.execute("AGPS_DOCK_CALLS = 0")
    old = G.DockTimes
    G.DockTimes = lua.eval("function() AGPS_DOCK_CALLS = AGPS_DOCK_CALLS + 1 return nil, { 'Leaves in 0:42' } end")
    try:
        b.dock = lua.eval("{ 1, 1 }")
        b._scripts.OnEnter(b)
        tick = b._scripts.OnUpdate
        assert tick, "a dock's tooltip up: its countdown runs"
        assert lua.eval("function(b) return GameTooltip:GetOwner() == b end")(b)
        for _ in range(70):  # (a second and more at 60 fps: the countdown's line refreshed)
            f = b._scripts.OnUpdate
            if f:
                f(b, 1 / 60)
        assert lua.eval("AGPS_DOCK_CALLS") >= 1 and b.note == "Leaves in 0:42"
        b._scripts.OnLeave(b)
        assert not b._scripts.OnUpdate, "the tooltip gone: no OnUpdate left on the button"
        # (the tooltip taken by something else without a leave: the countdown takes itself off)
        b._scripts.OnEnter(b)
        lua.execute("GameTooltip:SetOwner(UIParent)")
        b._scripts.OnUpdate(b, 1 / 60)
        assert not b._scripts.OnUpdate
        # (a button that isn't a dock: none set)
        b.dock = None
        b._scripts.OnEnter(b)
        assert not b._scripts.OnUpdate
        b._scripts.OnLeave(b)
    finally:
        G.DockTimes = old
        b.dock = was
