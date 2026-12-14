"""1.4.12 perf sweep: a route found in a background job is taken up in a slice of its own (Router.PauseUnlessLeft).

A route job's `done` follows the route found from the player (Nav's Apply and Follow), ~4.5 ms on the slow client for a
21 km trip, in the same slice of R.Pump's as the job's end: with the job's last pieces that slice ran past 9 ms (the
take-up test, test_route_takeup_1412). Now, with less than Nav.TAKEUP_MS of the slice left, the job ends the slice with
its pause (a pause alone was resumed at once, the slice not over yet) and is taken up in the next.

These failed on main: no Router.PauseUnlessLeft."""

import pytest


@pytest.fixture(scope="module")
def game():
    pytest.importorskip("lupa.lua51")
    from azerothgps.gameharness import start

    lua, ns = start()
    return lua, ns


RUN = """
return function(R, stopAt, ms)
  local t, log = 0, {}
  local now = function() return t end
  R.Background("agps-test:a", function()
    t = t + stopAt
    log[#log + 1] = "a works"
    local paused = R.PauseUnlessLeft(ms)
    log[#log + 1] = paused and "a paused" or "a on"
    return "found"
  end, function(res) log[#log + 1] = "a done " .. tostring(res) end)
  R.Background("agps-test:b", function()
    log[#log + 1] = "b works"
    return true
  end, function() log[#log + 1] = "b done" end)
  local pumps = 0
  while R.HasWork() and pumps < 10 do
    pumps = pumps + 1
    log[#log + 1] = "pump " .. pumps
    R.Pump(t + 6, now)
  end
  return table.concat(log, ", ")
end
"""


def _run(game, stop_at, ms):
    lua, ns = game
    R = ns.Router
    was = R.WARM, R.SYNC_WALKS
    R.WARM, R.SYNC_WALKS = True, False
    try:
        return lua.execute(RUN)(R, stop_at, ms)
    finally:
        R.WARM, R.SYNC_WALKS = was


def test_a_job_near_its_slices_end_ends_it_and_is_taken_up_in_the_next(game):
    # (5.5 of the 6 ms slice used: less than 5 left, the slice ends with the pause; job b waits for the next one too)
    assert _run(game, 5.5, 5) == "pump 1, a works, pump 2, a paused, a done found, b works, b done"


def test_a_job_with_time_left_is_taken_up_at_once(game):
    assert _run(game, 0.5, 5) == "pump 1, a works, a on, a done found, b works, b done"


def test_outside_a_job_no_pause(game):
    lua, ns = game
    assert lua.eval("function(R) return R.PauseUnlessLeft(5) end")(ns.Router) is False


def test_nav_takes_a_found_route_up_through_it(game):
    lua, ns = game
    N = ns.Nav
    assert N.TAKEUP_MS == 5
    assert lua.eval("function(N) local t = {} return N.TakeUpLater(t) == t end")(N)  # (outside a job: as it was)
    assert N.TakeUpLater(None) is None
