"""A quest finished on a quest route, the route made again by itself, without a hitch (1.4.11; the whole addon, gameharness).

Kooki3z 2026-12-13, on the 1.4.11 test build: "rerouting after a quest completes during quest route still causes fps drop
for a couple seconds". With "Quest route: reroute by itself" on (questAutoReroute), a quest finished makes the quest
route again 1.5 s later (Nav.CheckQuestsDone, GPS.AutoQuestTick, GPS.QuestRoute), and all of it ran in one frame:

- each stop's walkable spot and height looked up again (Nav's Copy: N.GuessStopZ), a tile of the map's ground read for
  each (Ground.lua), though the route had them all but the new turn-in: most of the frame. Now the stops the route has
  keep theirs (N.StopsMade, N.StopAsMade), and new ones are looked up a frame each before the route is set
  (N.PrepareStops, N.StepPrepare); the route shown stays meanwhile.
- the fastest order of up to 7 stops tried every order (5,040 for 7) in the frame. Now an order that can't beat the best
  found is dropped as it's made (N.BestOrder), the order chosen the same.
- the turn-in NPCs' list read whole at the first turn-in stop of a session (Layers.QuestEnders): now a quest at a time.

The frames go by the slow client's instruction clock (test_frame_budget's _VM_CLOCK, VM_PER_MS), the same on every
machine and run. On main the frame the route was made again in ran 44 ms (6 quests) to 99 ms (7 quests); here about
16 ms, the frames around it as they were.

The quest log is a stub (test_quest_route_choices'), its quests around Brill."""

import random

import pytest

from test_frame_budget import _VM_CLOCK, VM_HOOK, VM_PER_MS
import test_quest_route_choices as qc

FPS = 30
QUESTS = [(101, "Rats", 40, 30), (102, "Bats", 380, -250), (103, "Wolves", -420, 300), (104, "Spiders", 600, 450),
          (105, "Bears", -650, -500), (106, "Gnolls", 200, 700), (107, "Boars", -300, -700)]
CAP_MS = 20  # (the frames before it ~13 ms; Nav's STUTTER_MS, a frame the stutter watch counts, is 25)


def _stub_source():
    """The quest log stub's Lua, test_quest_route_choices' fixture's."""
    src = open(qc.__file__, encoding="utf-8").read()
    return src.split('lua.execute("""', 1)[1].split('""")', 1)[0]


def _session(quests):
    pytest.importorskip("lupa.lua51")
    from azerothgps.gameharness import start

    lua, ns = start()
    ns.Nav.FUN = False
    lua.execute('UnitFactionGroup = function() return "Horde", "Horde" end; AGPS_LEVEL = 12')
    ns.CharDB().faction = "Horde"
    lua.execute(_stub_source())
    lua.execute("""
      C_QuestLog = AGPS_QL_STUB
      AGPS_TIMERS = {}
      C_Timer.After = function(s, f) AGPS_TIMERS[#AGPS_TIMERS + 1] = { AGPS_T + s, f } end
      -- (a frame: the timers due, then every shown frame's OnUpdate, as the game runs them)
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
    """)
    ns.Layers.ShippedNpcs()  # (read by the login's warm-up in game, Layers.ShippedNpcsLater: not this test's frames)
    st = ns.settings.gps
    st.questAutoReroute = st.fastestOrder = True
    st.questZoneOnly = st.questTrackedOnly = False

    def set_log(done=()):
        rows = []
        for qid, title, dx, dy in quests:
            u, v = qc._uv(ns, qc.BRILL[0] + dx, qc.BRILL[1] + dy)
            rows.append(f"{{ id = {qid}, title = '{title}', level = 12, u = {u}, v = {v}"
                        f"{', done = true' if qid in done else ''} }}")
        lua.execute("AGPS_QL = { " + ", ".join(rows) + " }")

    set_log()
    return lua, ns, set_log


def _names(ns):
    N = ns.Nav
    return [str(N.stops[i].name) for i in range(1, len(N.stops) + 1)]


@pytest.mark.parametrize("n", [6, 7])
def test_a_quest_finished_on_a_quest_route_remakes_it_with_no_frame_over_budget(n):
    lua, ns, set_log = _session(QUESTS[:n])
    N, R, G = ns.Nav, ns.Router, ns.GPS
    undo = lua.eval(_VM_CLOCK)(VM_PER_MS, VM_HOOK)
    R.WARM, R.SYNC_WALKS = True, False  # (the game's way)
    frame = lua.eval("AGPS_FRAME")
    t = [float(lua.eval("AGPS_T"))]

    def tick(frames):
        """The frames' worst, in the slow client's ms."""
        worst = 0
        for _ in range(frames):
            t[0] += 1 / FPS
            lua.execute(f"AGPS_T = {t[0]}")
            a = lua.eval("AGPS_VM")
            frame(1 / FPS)
            worst = max(worst, (lua.eval("AGPS_VM") - a) / VM_PER_MS)
        return worst

    try:
        G.QuestRoute()
        tick(FPS * 3)
        assert len(N.stops) == n and N.OnQuestRoute(), _names(ns)
        d = N.stops[1]
        lua.execute(f"AGPS_POS[1], AGPS_POS[2] = {d.x}, {d.y}")  # (at the first quest's spot, doing it)
        before = tick(FPS * 3)
        first = int(d.quest)
        set_log(done=(first,))
        lua.execute("AGPS_FIRE('QUEST_LOG_UPDATE')")
        worst = tick(FPS * 4)  # (made again 1.5 s on, G.AUTO_QUEST_DELAY)
        names = _names(ns)
        assert names[0] == "Turn in: " + str(d.name).replace("Turn in: ", "") and len(names) == n, names
        assert not N.questRouteStale
        print(f"{n} quests: worst frame {worst:.1f} ms through the reroute, {before:.1f} ms before it")
        assert worst < CAP_MS, f"a frame of {worst:.1f} ms as the quest route was made again ({before:.1f} ms before)"
    finally:
        undo()
        R.WARM, R.SYNC_WALKS = False, True


def test_the_route_shown_stays_till_the_new_stops_are_ready():
    lua, ns, set_log = _session(QUESTS[:4])
    N, R, G = ns.Nav, ns.Router, ns.GPS
    G.QuestRoute()  # (at once in the tests' way, Router.SYNC_WALKS)
    was = _names(ns)
    assert len(was) == 4
    R.WARM, R.SYNC_WALKS = True, False
    try:
        set_log(done=(int(N.stops[1].quest),))
        G.QuestRoute()
        assert N.preparing and _names(ns) == was  # (the turn-in's spot still to look up: the old stops kept)
        for _ in range(5):
            lua.execute("AGPS_T = AGPS_T + 0.05")
            if N.preparing:
                N.StepPrepare()
        assert not N.preparing and _names(ns) != was and any(s.startswith("Turn in: ") for s in _names(ns))
    finally:
        R.WARM, R.SYNC_WALKS = False, True


def test_a_newer_quest_route_or_another_route_wins_over_one_being_made_ready():
    lua, ns, set_log = _session(QUESTS[:3])
    N, R, G = ns.Nav, ns.Router, ns.GPS
    R.WARM, R.SYNC_WALKS = True, False
    try:
        G.QuestRoute()
        assert N.preparing
        N.SetStops(lua.eval("{ { x = 2000, y = 200, cont = 0, name = 'mine' } }"), False, True)  # (the player's own)
        for _ in range(10):
            lua.execute("AGPS_T = AGPS_T + 0.05")
            if N.preparing:
                N.StepPrepare()
        assert _names(ns) == ["mine"]
    finally:
        R.WARM, R.SYNC_WALKS = False, True


def test_stops_set_again_keep_their_spots_and_heights_and_look_up_only_new_ones():
    lua, ns, _ = _session(QUESTS[:1])
    N = ns.Nav
    lua.execute("""
      AGPS_GUESSES = 0
      local N = AGPS_NS.Nav
      local f = N.GuessStopZ
      N.GuessStopZ = function(...) AGPS_GUESSES = AGPS_GUESSES + 1 return f(...) end
    """)
    stops = ("{ { x = 2300, y = 330, cont = 0, name = 'a', questRoute = true, quest = 1 },"
             " { x = 2150, y = 200, cont = 0, name = 'b', questRoute = true, quest = 2 } }")
    N.SetStops(lua.eval(stops), False, True)
    first = int(lua.eval("AGPS_GUESSES"))
    assert first == 2
    keys = ("x", "y", "z", "zSource", "groundZ", "guessZ", "snapped")
    had = [{k: N.stops[i][k] for k in keys} for i in (1, 2)]
    N.SetStops(lua.eval(stops[:-1] + ", { x = 2400, y = 100, cont = 0, name = 'c', questRoute = true, quest = 3 } }"),
               False, True)
    assert int(lua.eval("AGPS_GUESSES")) == first + 1  # (only the new one)
    assert [{k: N.stops[i][k] for k in keys} for i in (1, 2)] == had
    # (another stop at the same place, named otherwise, or not a quest route's: its own)
    N.SetStops(lua.eval(stops), False, True)
    N.SetStops(lua.eval("{ { x = 2300, y = 330, cont = 0, name = 'other', questRoute = true, quest = 1 } }"), False, True)
    assert int(lua.eval("AGPS_GUESSES")) == first + 2
    N.SetStops(lua.eval(stops), False, True)
    N.SetStops(lua.eval("{ { x = 2300, y = 330, cont = 0, name = 'a' } }"), False, True)
    assert int(lua.eval("AGPS_GUESSES")) == first + 5  # (the quest route's two again after 'other', then the plain one)


_ALL_ORDERS = """(function(n, cost, ok)
  -- (OrderStops' every order tried, as before 1.4.11's hitch fix: the yardstick)
  local best, bestT
  local order, used = {}, {}
  local function total(o)
    local t, prev = 0, 1
    for _, j in ipairs(o) do t, prev = t + cost[prev][j], j end
    return t
  end
  local function perm(k)
    if k > n then
      local t = total(order)
      if not bestT or t < bestT then best, bestT = { unpack(order) }, t end
      return
    end
    for j = 2, n + 1 do
      if not used[j] and ok(j, used) then
        used[j], order[k] = true, j
        perm(k + 1)
        used[j] = false
      end
    end
  end
  perm(1)
  return best, bestT
end)"""


def test_the_fastest_order_is_the_one_trying_every_order_finds():
    lua, ns, _ = _session(QUESTS[:1])
    N = ns.Nav
    every = lua.eval(_ALL_ORDERS)
    make_ok = lua.eval("""function(needs)
      return function(j, used)
        for _, k in ipairs(needs[j] or {}) do if not used[k] then return false end end
        return true
      end
    end""")
    rng = random.Random(1411)
    for trial in range(300):
        n = rng.randint(2, 7)
        ties = trial % 3 == 0  # (whole seconds from a few: many orders as fast)
        cost = {}
        for i in range(1, n + 2):
            cost[i] = {}
            for j in range(2, n + 2):
                if i == j:
                    cost[i][j] = 0
                elif ties:
                    cost[i][j] = rng.choice([10, 20, 30])
                elif trial % 17 == 0 and rng.random() < 0.1:
                    cost[i][j] = float("inf")  # (no way)
                else:
                    cost[i][j] = rng.uniform(5, 900)
        needs = {}
        for j in range(2, n + 2):  # (a turn-in after its objective, now and then)
            if rng.random() < 0.3:
                k = rng.randint(2, n + 1)
                if k < j:
                    needs[j] = [k]
        ct = lua.table_from({i: lua.table_from(row) for i, row in cost.items()})
        nt = lua.table_from({j: lua.table_from({1: ks[0]}) for j, ks in needs.items()})
        ok = make_ok(nt)
        want, want_t = every(n, ct, ok)
        got, got_t = N.BestOrder(n, ct, ok)
        assert list(got.values()) == list(want.values()), (trial, n, cost, needs)
        assert got_t == want_t


def test_the_turn_in_npcs_are_looked_up_a_quest_at_a_time_as_read_whole():
    lua, ns, _ = _session(QUESTS[:1])
    Lay = ns.Layers
    packed = str(ns.QuestEndersPacked)
    whole = {}
    for line in packed.splitlines():
        if line.strip():
            q, ids = line.split()
            whole[int(q)] = [int(i) for i in ids.split(",")]
    assert len(whole) > 100
    Lay.questEnders = None
    for q in list(whole)[:: max(1, len(whole) // 400)] + [list(whole)[0], list(whole)[-1]]:
        got = Lay.QuestEnders(q)
        assert got is not None and list(got.values()) == whole[q], q
    assert Lay.QuestEnders(999999) is None and Lay.QuestEnders(999999) is None
    assert Lay.QuestEnders(None) is None
    # (a quest whose number ends another's, 12 in 112: not taken for it)
    missing = next(q for q in range(1, 100000) if q not in whole and any(k % (10 ** len(str(q))) == q for k in whole))
    assert Lay.QuestEnders(missing) is None
