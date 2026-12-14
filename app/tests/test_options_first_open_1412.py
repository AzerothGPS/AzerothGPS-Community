"""Options' first opening after a login without a hitch: its window built ahead, a part a frame (1.4.12, the load
hitches; the whole addon, gameharness).

On main the Options window was built in the frame it was first opened: 47 ms on the slow client's instruction clock
(every page, row and control; the zeppelins', boats' and tram's list the most of it). Now it is built ahead
O.PREBUILD_AFTER seconds after the login and out of a fight, O.PREBUILD_MS a frame (O.BuildBreathe between its pages
and rows), hidden; opened meanwhile, the rest is built at once.

The frames go by the slow client's instruction clock (test_frame_budget's _VM_CLOCK, VM_PER_MS)."""

import pytest

from test_frame_budget import _VM_CLOCK, VM_HOOK, VM_PER_MS

FPS = 30
OPEN_MS = 5  # (the first opening's frame; on main 47 ms)
CAP_MS = 9  # (a frame of the building ahead: its 4 ms share and a row's or a page's overrun)

# (C_Timer.After's timers kept from the start, the login's own among them)
PRE = """
  AGPS_TIMERS = {}
  C_Timer.After = function(s, f) AGPS_TIMERS[#AGPS_TIMERS + 1] = { AGPS_T + s, f } end
  AGPS_FRAME = function(dt)
    AGPS_T = AGPS_T + dt
    local due = {}
    for i = #AGPS_TIMERS, 1, -1 do
      if AGPS_TIMERS[i][1] <= AGPS_T then due[#due + 1] = table.remove(AGPS_TIMERS, i)[2] end
    end
    for _, f in ipairs(due) do f() end
  end
"""


def _game():
    pytest.importorskip("lupa.lua51")
    from azerothgps.gameharness import start

    lua, ns = start(pre=PRE)
    return lua, ns


def _frames(lua, secs):
    frame = lua.eval("AGPS_FRAME")
    out = []
    for _ in range(int(secs * FPS)):
        a = lua.eval("AGPS_VM")
        frame(1 / FPS)
        out.append((lua.eval("AGPS_VM") - a) / VM_PER_MS)
    return out


def test_the_first_opening_after_a_login_finds_it_built_and_no_frame_built_it_whole():
    lua, ns = _game()
    O = ns.Options
    undo = lua.eval(_VM_CLOCK)(VM_PER_MS, VM_HOOK)
    t = lua.eval("function(f) local a = AGPS_VM f() return (AGPS_VM - a) / %d end" % VM_PER_MS)
    try:
        frames = _frames(lua, 15)
        opened = t(O.Toggle)
    finally:
        undo()
    worst = max(frames)
    print(f"the first opening {opened:.1f} ms; the frames before it, the worst {worst:.1f} ms")
    assert O.IsShown()
    assert opened < OPEN_MS, f"the first opening ran {opened:.1f} ms (the window built in its frame)"
    assert worst < CAP_MS, f"a frame of the window's building ahead ran {worst:.1f} ms"


def test_opened_while_its_built_ahead_the_rest_is_built_at_once_and_it_works():
    lua, ns = _game()
    O = ns.Options
    undo = lua.eval(_VM_CLOCK)(VM_PER_MS, VM_HOOK)
    try:
        assert O.Prebuild()
        _frames(lua, 0.1)  # (a few parts)
        assert O.prebuild is not None
        O.Toggle()
    finally:
        undo()
    assert O.prebuild is None
    assert O.IsShown()
    assert O.ShowPageNamed("Minimap")
    O.Toggle()
    assert not O.IsShown()
    _frames(lua, 1)  # (its parts' timer, still due, does nothing now)
    O.Toggle()
    assert O.IsShown()


def test_in_a_fight_it_waits():
    lua, ns = _game()
    O = ns.Options
    lua.execute("InCombatLockdown = function() return true end")
    assert not O.Prebuild()
    assert O.prebuild is None
