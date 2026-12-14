"""How full the saved file is, counted after a login without a hitch (1.4.12, the login hitch; the whole addon,
gameharness).

Kooki3z's StutterAlert over 11 hours of 1.4.11: AzerothGPS's worst frame 499 ms, a login hitch among them. Replayed
offline with his saved data, a frame 5 s after the login ran 268 ms on the slow client's clock: ns.SavedNotice (how full
the one saved file is, said from 25% up; Core.lua) walked every value of AzerothGPSDB in the timer's frame, 257 ms of
it (his gathering nodes alone are 110k entries). Now the count is a background job pausing every SAVED_COUNT_PACE entries
as its slice runs out (ns.SavedNoticeLater); the notice, when there's one, comes a moment later with the same share.

The frames go by the slow client's instruction clock (test_frame_budget's _VM_CLOCK, VM_PER_MS), the same on every
machine and run."""

import random

import pytest

from test_frame_budget import _VM_CLOCK, VM_HOOK, VM_PER_MS

FPS = 30
CAP_MS = 25  # (Nav's STUTTER_MS: a frame the stutter watch counts. On main the count's frame ran ~250 ms here)
NODES = 36000  # (gathering nodes saved, in Kalimdor (the map in Brill draws none): twice Kooki3z's, past the notice's 25%)

# (C_Timer.After's timers kept from the start, the login's own (the count's 5 s one) among them)
PRE = """
  AGPS_TIMERS = {}
  C_Timer.After = function(s, f) AGPS_TIMERS[#AGPS_TIMERS + 1] = { AGPS_T + s, f } end
  AGPS_FRAME = function(dt)
    local due = {}
    for i = #AGPS_TIMERS, 1, -1 do
      if AGPS_TIMERS[i][1] <= AGPS_T then due[#due + 1] = table.remove(AGPS_TIMERS, i)[2] end
    end
    for _, f in ipairs(due) do f() end
    for _, w in ipairs(AGPS_WIDGETS) do
      local f = w._scripts.OnUpdate
      if f and w._shown then f(w, dt) end
    end
  end
"""


def _saved(n):
    rng = random.Random(1412)
    names = [("Peacebloom", "herb"), ("Silverleaf", "herb"), ("Copper Vein", "ore"), ("Tin Vein", "ore")]
    rows = []
    for _ in range(n):
        name, kind = rng.choice(names)
        rows.append(f"{{ {rng.uniform(-8000, 10000):.1f}, {rng.uniform(-5000, 3000):.1f}, '{name}', '{kind}', 1 }}")
    return "AzerothGPSDB = { nodes = { [1] = { " + ", ".join(rows) + " } } }"


@pytest.fixture(scope="module")
def saved():
    return _saved(NODES)


def _game(saved):
    pytest.importorskip("lupa.lua51")
    from azerothgps.gameharness import start

    lua, ns = start(saved=saved, pre=PRE)
    ns.Nav.FUN = False
    lua.execute("AGPS_PRINTS = {} AGPS_NS.Print = function(m) AGPS_PRINTS[#AGPS_PRINTS + 1] = m end")
    return lua, ns


def test_the_saved_files_count_after_a_login_runs_in_slices_and_says_the_same(saved):
    lua, ns = _game(saved)
    R = ns.Router
    want = ns.SavedValues(lua.globals().AzerothGPSDB) / ns.SAVED_LIMIT  # (counted at once, the tests' way)
    assert want > ns.SAVED_NOTICES[1]
    R.WARM, R.SYNC_WALKS = True, False  # (the game's way)
    frame = lua.eval("AGPS_FRAME")
    drain = lua.eval("function(R) while R.HasWork() do R.Pump(1e18, function() return 0 end) end end")
    t = float(lua.eval("AGPS_T"))
    # (the login's first second, its warm-up's work (the roads built) done at once after each frame: the count queues
    # behind it, and in the slow client's slices Eastern Kingdoms' takes a minute and more, test_road_loading's)
    for _ in range(FPS):
        t += 1 / FPS
        lua.execute(f"AGPS_T = {t}")
        frame(1 / FPS)
        drain(R)
    undo = lua.eval(_VM_CLOCK)(VM_PER_MS, VM_HOOK)
    ns.savedShare = None
    worst, at, n = 0, None, FPS
    try:
        while n < FPS * 20 and not (ns.savedShare and n > FPS * 6):
            t += 1 / FPS
            lua.execute(f"AGPS_T = {t}")
            a = lua.eval("AGPS_VM")
            frame(1 / FPS)
            ms = (lua.eval("AGPS_VM") - a) / VM_PER_MS
            if n >= FPS * 4 and ms > worst:  # (from a second before the count's timer: the login's own frames apart)
                worst, at = ms, n / FPS
            n += 1
    finally:
        undo()
        R.WARM, R.SYNC_WALKS = False, True
    print(f"counted by {n / FPS:.1f} s; the worst frame from 4 s on {worst:.1f} ms at {at} s")
    assert ns.savedShare is not None, "never counted"
    assert abs(ns.savedShare - want) * ns.SAVED_LIMIT < 50, (ns.savedShare, want)  # (the session's own few since)
    assert any("your saved data is" in str(m) for m in lua.eval("AGPS_PRINTS").values())
    assert worst < CAP_MS, f"a frame of {worst:.1f} ms at {at} s as the saved file was counted"


def test_a_table_changed_while_its_counted_is_walked_again_and_never_breaks_the_count():
    lua, ns = _game(None)
    got = lua.eval("""function(ns)
      -- (the pause, every SAVED_COUNT_PACE entries: entries taken out and put in meanwhile, as the game might)
      local t = { list = {} }
      for i = 1, 3000 do t.list["k" .. i] = "v" .. i end
      local was = ns.SAVED_COUNT_PACE
      ns.SAVED_COUNT_PACE = 7
      AzerothGPSDB_TEST = t
      local co = coroutine.create(function() return ns.SavedValuesPaced(t, coroutine.yield) end)
      local ok, n = coroutine.resume(co)
      local round = 0
      while coroutine.status(co) ~= "dead" do
        round = round + 1
        for k in pairs(t.list) do t.list[k] = nil break end -- (one gone)
        t.list["new" .. round] = "n" .. round -- (one new)
        ok, n = coroutine.resume(co)
        assert(ok, n)
      end
      ns.SAVED_COUNT_PACE = was
      return n, round
    end""")(ns)
    n, rounds = got
    assert rounds > 100
    assert n >= 3000  # (the values there all along counted, each once; the new ones maybe)
