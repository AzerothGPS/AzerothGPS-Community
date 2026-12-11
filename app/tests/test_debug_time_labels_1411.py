"""The debug log's timings say whether they are one frame's time or wall time across frames (1.4.11, item 272 cause 2).

A player's debug log said "build roads 44.7 s" and "next stop 13 s": a cold cache's road network built in the
background warm-up, sliced a few ms a frame by the pump, at 10 fps. That is wall time across hundreds of frames, never a
frame stalled, but the perf line read it as a 44.7 s "max" and counted it "over 16 ms". Now a timing that ended frames
after it began is kept apart: "across frames: 1 run, longest 49.9 s wall time over 500 frames, worst slice 5.0 ms", and
a one-frame timing says "max 12.0 ms frame time" (Core.lua's ns.PerfEnd, ns.PerfRunLabel, ns.PerfLine)."""

import pytest

pytest.importorskip("lupa.lua51")


@pytest.fixture(scope="module")
def game():
    from azerothgps.gameharness import start
    lua, ns = start()
    ns.Nav.FUN = False
    return lua, ns


@pytest.fixture(autouse=True)
def _clock(game):
    """A clock of our own (ms): AGPS_CLK, moved by the tests; the timings started over."""
    lua, ns = game
    lua.execute("AGPS_DPS_WAS, AGPS_CLK = debugprofilestop, 1e6 debugprofilestop = function() return AGPS_CLK end")
    ns.perf = lua.table()
    yield
    lua.execute("debugprofilestop = AGPS_DPS_WAS")
    ns.perf = lua.table()


def _frame(lua, ms):
    """A frame begins `ms` after the last: the clock moved, Core.lua's frame tick run (its OnUpdate)."""
    lua.execute(f"AGPS_CLK = AGPS_CLK + {ms} AGPS_NS.PerfFrameTick()")


def test_a_one_frame_timing_is_labeled_frame_time(game):
    lua, ns = game
    _frame(lua, 100)
    lua.execute("""
      local ns = AGPS_NS
      local t0 = ns.PerfStart()
      AGPS_CLK = AGPS_CLK + 12
      ns.PerfEnd("test: one frame", t0)
    """)
    p = ns.perf["test: one frame"]
    assert p.n == 1 and p.max == 12 and p.wn is None
    line = ns.PerfLine("test: one frame", p, 1)
    assert "max 12.0 ms frame time" in line
    assert "across frames" not in line
    assert "wall time" not in line
    assert ns.PerfRunLabel(12, 1) == "12.0 ms frame time"


def test_a_sliced_background_job_is_labeled_wall_time_over_its_frames(game):
    lua, ns = game
    R = ns.Router
    was = R.SYNC_WALKS
    R.SYNC_WALKS = False
    try:
        # (a background job timed from its start to its end, 5 ms of work a frame over 500 frames, 100 ms a frame)
        lua.execute("""
          local ns = AGPS_NS
          AGPS_JOB_DONE = false
          ns.Router.Background("test: sliced job", function()
            local t0 = ns.PerfStart()
            for i = 1, 500 do
              AGPS_CLK = AGPS_CLK + 5
              if i < 500 then coroutine.yield() end
            end
            ns.PerfEnd("test: sliced job", t0)
          end, function() AGPS_JOB_DONE = true end, "now")
        """)
        pump = lua.eval("function() return AGPS_NS.Router.Pump(debugprofilestop() + 5, debugprofilestop) end")
        for _ in range(500):
            _frame(lua, 95)
            pump()
        assert lua.globals().AGPS_JOB_DONE
    finally:
        R.SYNC_WALKS = was
    p = ns.perf["test: sliced job"]
    # (not a frame's time: no "max", nothing "over 16 ms")
    assert p.n == 0 and p.slow == 0 and p.max == 0
    assert p.wn == 1 and p.wframes == 500
    assert p.wmax == pytest.approx(499 * 100 + 5)
    assert p.wslice == pytest.approx(5)
    assert p.wwork == pytest.approx(500 * 5)  # (its ms/s: the slices' time, not the wall time)
    line = ns.PerfLine("router: build roads", p, 60)
    assert line == ("router: build roads: 41.67 ms/s; across frames: 1 run, "
                    "longest 49.9 s wall time over 500 frames, worst slice 5.0 ms")
    assert ns.PerfMaxText(p) == "longest 49.9 s wall time over 500 frames, worst slice 5.0 ms"


def test_the_debug_log_and_perf_report_use_the_labels(game):
    lua, ns = game
    ns.PerfAdd("test: redraw", 3)
    ns.PerfAddFrames("test: build", 44700, 512, False, 5, 2560)
    text = ns.Debug.Text()
    assert "test: redraw:" in text and "max 3.0 ms frame time" in text
    assert "test: build:" in text and "longest 44.7 s wall time over 512 frames, worst slice 5.0 ms" in text
    rep = "\n".join(ns.PerfReport().values())
    assert "max 3.0 ms frame time" in rep
    assert "longest 44.7 s wall time over 512 frames, worst slice 5.0 ms" in rep


def test_a_timing_past_the_frames_remembered_says_so(game):
    lua, ns = game
    assert ns.PerfRunLabel(600000, 4096, None, True) == "600.0 s wall time over 4096+ frames"


def test_the_cli_perf_row_reads_the_same():
    from azerothgps.cli import perf_wall_label
    r = {"wn": 1, "wmax": 44700, "wframes": 512, "wslice": 5}
    assert perf_wall_label(r) == "1 run, longest 44.7 s wall time over 512 frames, worst slice 5.0 ms"
