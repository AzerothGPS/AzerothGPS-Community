"""A kill toward a quest objective on a quest route costs almost nothing (1.4.12; the whole addon, gameharness).

Kooki3z 2026-12-13, on the 1.4.11 test build: "during a quest route, CPU usage spikes to about 20% after every kill". A
kill fires UNIT_QUEST_LOG_CHANGED, QUEST_WATCH_UPDATE and QUEST_LOG_UPDATE two or three times, and ends the fight
(PLAYER_REGEN_ENABLED; PLAYER_REGEN_DISABLED as it started). What ran for it:

- each fight's start and end applied the whole map's settings again (Core's CombatChanged: G.ApplySettings, its tiles
  and icons placed again by G.drawVersion, and the arrow's A.Apply), with no combat option on to change anything; and
  the use button's handler forced a redraw at the fight's end, the button shown or not.
- each QUEST_LOG_UPDATE cleared the maps' quest lists and the areas' lists, read the whole log and looked for quests
  newly finished, though "Boar slain: 3/8" going to 4/8 changes no stop and no area. Now the frame's events are one
  look (Layers.ApplyQuestLog) and a look finding the same quests and finished objectives (Layers.QuestLogSig) does
  nothing; the quest panel is filled once a frame.
- an objective finished traces its quest's area again (only that quest's), and the trace's last step, the outline and
  fill of up to 200 x 200 samples, ran in one frame: 60-80 ms on the slow client's clock. Now a few columns and rows a
  step within the frame's budget (Layers.OutlineStep, Layers.FillStep).

Frames go by the slow client's instruction clock (test_frame_budget's _VM_CLOCK, VM_PER_MS). On main a fight and its
kill cost about 14 ms over the next 2 s, the frame the fight ended in ~10 ms over the frames around it; here about 1 ms,
and no frame over them.

The quest log is test_quest_route_choices' stub, its quests round Brill, each with one kill objective and a round area.
"""

import math
import random

import pytest

from test_frame_budget import _VM_CLOCK, VM_HOOK, VM_PER_MS
import test_quest_complete_hitch_1411 as h
import test_quest_route_choices as qc

FPS = 30
KILLS = 4
CAP_KILL_MS = 4  # (over the 2 s after a kill, over the 2 s before it; main ~14)
CAP_FRAME_OVER_MS = 4  # (the kill window's worst frame over the idle window's; main ~10)
CAP_TRACE_FRAME_MS = 16  # (a quest area traced again: its worst frame; main 60-80)


def _quests(n):
    out = list(h.QUESTS)
    for i in range(n - len(out)):
        a = i * 2.4
        r = 450 * (1 + i % 3)
        out.append((200 + i, f"Q{i}", r * math.cos(a), r * math.sin(a)))
    return out[:n]


_OBJECTIVES = """
  AGPS_KILLS = {}
  AGPS_OBJ_READS = 0
  C_QuestLog.GetQuestObjectives = function(id)
    AGPS_OBJ_READS = AGPS_OBJ_READS + 1
    local n = AGPS_KILLS[id] or 0
    return { { text = ('Boar slain: %d/8'):format(n), type = 'monster', finished = n >= 8, numFulfilled = n,
      numRequired = 8 } }
  end
  AGPS_MAP_READS = 0
  local onMap = C_QuestLog.GetQuestsOnMap
  C_QuestLog.GetQuestsOnMap = function(m) AGPS_MAP_READS = AGPS_MAP_READS + 1 return onMap(m) end
  -- (each quest's area: a circle round its icon on Tirisfal, gone once its objective is done)
  C_Minimap = C_Minimap or {}
  C_Minimap.IsInsideQuestBlob = function(q, u, v)
    for _, e in ipairs(AGPS_QL) do
      if e.id == q and e.u and not (AGPS_KILLS[q] and AGPS_KILLS[q] >= 8) then
        return (u - e.u) ^ 2 + (v - e.v) ^ 2 <= 0.0009
      end
    end
    return false
  end
"""


def _session(n=12):
    lua, ns, set_log = h._session(_quests(n))
    lua.execute(_OBJECTIVES)
    return lua, ns, set_log


def _kill_events(qid):
    """A fight from frame 0, its kill at frame 30 (1 s on): the events the game fires, in their order."""
    return {0: [("PLAYER_REGEN_DISABLED",)],
            30: [("UNIT_QUEST_LOG_CHANGED", "player"), ("QUEST_WATCH_UPDATE", qid), ("QUEST_LOG_UPDATE",),
                 ("QUEST_LOG_UPDATE",)],
            31: [("PLAYER_REGEN_ENABLED",)],
            33: [("QUEST_LOG_UPDATE",)],
            45: [("QUEST_LOG_UPDATE",)]}  # (the loot's)


class _Clock:
    """The frames as the game runs them, timed by the slow client's instruction clock."""

    def __init__(self, lua):
        self.lua = lua
        self.frame = lua.eval("AGPS_FRAME")
        self.fire = lua.eval("AGPS_FIRE")
        self.t = float(lua.eval("AGPS_T"))

    def run(self, frames, events=None, **kw):
        """(total ms, worst frame ms, garbage KB) over `frames` frames; `events`: { frame: [(event, args...)] }.
        each=True: [(ms, kb) each frame] instead."""
        lua = self.lua
        total, worst, kb = 0.0, 0.0, 0.0
        each = []
        for i in range(frames):
            self.t += 1 / FPS
            lua.execute(f"AGPS_T = {self.t}")
            lua.execute("collectgarbage('stop'); AGPS_KB = collectgarbage('count')")
            a = lua.eval("AGPS_VM")
            for ev in (events or {}).get(i, []):
                self.fire(*ev)
            self.frame(1 / FPS)
            ms = (lua.eval("AGPS_VM") - a) / VM_PER_MS
            fkb = float(lua.eval("collectgarbage('count') - AGPS_KB"))
            lua.execute("collectgarbage('restart')")
            each.append((ms, fkb))
            kb += fkb
            total += ms
            worst = max(worst, ms)
        if kw.get("each"):
            return each
        return total, worst, kb


def _noop(events):
    return {i: [("AGPS_NOTHING",)] * len(evs) for i, evs in events.items()}


def _kills(real):
    """The frames of KILLS kills on a quest route, 2 s each from a fight's start: [(ms, kb) per frame] per kill, and the
    session. `real` False: the same session with no-op events in their place (the yardstick: nothing else differs)."""
    lua, ns, _ = _session()
    lua.execute("math.randomseed(1412)")
    N, G, Lay = ns.Nav, ns.GPS, ns.Layers
    undo = lua.eval(_VM_CLOCK)(VM_PER_MS, VM_HOOK)
    retry = Lay.AREA_EMPTY_RETRY
    Lay.AREA_EMPTY_RETRY = 1e9  # (an area found empty looked for again now and then: not this test's frames)
    clock = _Clock(lua)
    try:
        G.QuestRoute()
        clock.run(FPS * 3)
        d = N.stops[1]
        qid = int(d.quest)
        lua.execute(f"AGPS_POS[1], AGPS_POS[2] = {d.x}, {d.y}")  # (at the first quest's spot, killing its boars)
        clock.run(FPS * 20, {0: [("QUEST_LOG_UPDATE",)]})  # (its areas traced, the route settled; the log read)
        assert N.OnQuestRoute() and N.questing and list(N.questing.values()) == [qid], "not in the quest's area"
        stops = [str(N.stops[i].name) for i in range(1, len(N.stops) + 1)]
        changes = Lay.questLogChanges
        out = []
        for k in range(1, KILLS + 1):
            events = _kill_events(qid)
            lua.execute(f"AGPS_KILLS[{qid}] = {k}")
            out.append(clock.run(FPS * 2, events if real else _noop(events), each=True))
        assert [str(N.stops[i].name) for i in range(1, len(N.stops) + 1)] == stops  # (the same stops, same order)
        if real:
            assert Lay.questLogChanges == changes  # (counts only: nothing read again)
        return out
    finally:
        undo()
        Lay.AREA_EMPTY_RETRY = retry


def test_a_kill_on_a_quest_route_costs_almost_nothing():
    base, kills = _kills(False), _kills(True)
    rows = []
    for a, b in zip(base, kills):
        ms = sum(f[0] for f in b) - sum(f[0] for f in a)
        kb = sum(f[1] for f in b) - sum(f[1] for f in a)
        # (the window's frames by cost, each against the same rank without the kill: a frame of periodic work (a
        # redraw) that lands a frame earlier or later isn't the kill's, as "the same frame" read it on the combined tree)
        over = max(fb - fa for fa, fb in zip(sorted(f[0] for f in a), sorted(f[0] for f in b)))
        rows.append((ms, over, max(f[0] for f in b), kb))
    for k, (ms, over, worst, kb) in enumerate(rows, 1):
        print(f"kill {k}: +{ms:.2f} ms over 2 s, worst frame {worst:.2f} ms (+{over:.2f} ms over the same-ranked frame "
              f"without the kill), +{kb:.0f} KB")
    mean = sum(r[0] for r in rows) / len(rows)
    assert mean < CAP_KILL_MS, f"a kill cost {mean:.1f} ms over the next 2 s (rows {rows})"
    over = max(r[1] for r in rows)
    assert over < CAP_FRAME_OVER_MS, f"a kill's frame ran {over:.1f} ms over the same-ranked frame without it (rows {rows})"


def test_a_count_going_up_reads_nothing_again_and_an_objective_done_traces_only_its_quest():
    lua, ns, _ = _session(6)
    N, G, Lay = ns.Nav, ns.GPS, ns.Layers
    G.QuestRoute()
    fire = lua.eval("AGPS_FIRE")
    tick = lua.eval("function() AGPS_T = AGPS_T + 1 / 30; AGPS_FRAME(1 / 30) end")
    for _ in range(FPS * 3):
        tick()
    Lay.TraceAll()
    qid = int(N.stops[1].quest)
    lua.execute("""
      AGPS_DONE_LOOKS = 0
      local N = AGPS_NS.Nav
      local f = N.CheckQuestsDone
      N.CheckQuestsDone = function(...) AGPS_DONE_LOOKS = AGPS_DONE_LOOKS + 1 return f(...) end
    """)
    fire("QUEST_LOG_UPDATE")  # (the log read, as at login)
    tick()
    v, dv, changes = N.Version(), G.drawVersion, Lay.questLogChanges
    lua.execute("AGPS_MAP_READS, AGPS_DONE_LOOKS = 0, 0")
    for k in range(1, 4):  # (three kills, three events each in one frame)
        lua.execute(f"AGPS_KILLS[{qid}] = {k}")
        for _ in range(3):
            fire("QUEST_LOG_UPDATE")
        assert Lay.questLogDue  # (looked at at the frame's end, once)
        tick()
        assert not Lay.questLogDue
    assert Lay.questLogChanges == changes and int(lua.eval("AGPS_DONE_LOOKS")) == 0
    assert N.Version() == v and G.drawVersion == dv  # (no route made again, nothing placed again)
    # (the lists read as often as without the kills: every AREA_LIST_TTL and QUEST_TTL, not at each event)
    assert int(lua.eval("AGPS_MAP_READS")) <= 2
    # the objective done: one look, its quest traced again, no other
    lua.execute("""
      AGPS_TRACED = {}
      local hit = C_Minimap.IsInsideQuestBlob
      C_Minimap.IsInsideQuestBlob = function(q, ...) AGPS_TRACED[q] = true return hit(q, ...) end
    """)
    lua.execute(f"AGPS_KILLS[{qid}] = 8")
    fire("QUEST_LOG_UPDATE")
    fire("QUEST_LOG_UPDATE")
    tick()
    assert Lay.questLogChanges == changes + 1 and int(lua.eval("AGPS_DONE_LOOKS")) == 1
    for _ in range(FPS * 3):
        tick()
    Lay.TraceAll()
    traced = sorted(int(k) for k in lua.eval("AGPS_TRACED").keys())
    assert traced == [qid], traced


def test_the_quest_panel_is_filled_once_a_frame():
    lua, ns, _ = _session(3)
    QP = ns.QuestPanel
    qid = int(_quests(3)[0][0])
    if not QP.Show(qid, "gps"):
        pytest.skip("no quest panel host in the harness")
    lua.execute("""
      AGPS_FILLS = 0
      local QP = AGPS_NS.QuestPanel
      local f = QP.Fill
      QP.Fill = function(...) AGPS_FILLS = AGPS_FILLS + 1 return f(...) end
    """)
    fire = lua.eval("AGPS_FIRE")
    lua.execute(f"AGPS_KILLS[{qid}] = 5")
    for _ in range(3):
        fire("QUEST_LOG_UPDATE")
    assert int(lua.eval("AGPS_FILLS")) == 0
    QP.OnUpdate(1 / FPS)
    QP.OnUpdate(1 / FPS)
    assert int(lua.eval("AGPS_FILLS")) == 1
    assert "5/8" in str(QP.frame.body.GetText(QP.frame.body))


def test_a_fight_applies_the_map_again_only_when_a_combat_option_changes_it():
    lua, ns, _ = _session(1)
    G, A = ns.GPS, ns.Arrow
    lua.execute("""
      AGPS_APPLIED, AGPS_ARROW_APPLIED = 0, 0
      local G, A = AGPS_NS.GPS, AGPS_NS.Arrow
      local g, a = G.ApplySettings, A.Apply
      G.ApplySettings = function(...) AGPS_APPLIED = AGPS_APPLIED + 1 return g(...) end
      A.Apply = function(...) AGPS_ARROW_APPLIED = AGPS_ARROW_APPLIED + 1 return a(...) end
    """)
    fire = lua.eval("AGPS_FIRE")

    def fight():
        lua.execute("AGPS_APPLIED, AGPS_ARROW_APPLIED = 0, 0")
        fire("PLAYER_REGEN_DISABLED")
        fire("PLAYER_REGEN_ENABLED")
        return int(lua.eval("AGPS_APPLIED")), int(lua.eval("AGPS_ARROW_APPLIED"))

    st = ns.settings.gps
    st.combatHideMap = st.combatHideArrow = False
    st.combatAlpha, st.arrowCombatAlpha = None, 1
    assert fight() == (0, 0)
    st.combatAlpha = st.alpha  # (the same opacity in combat: nothing to change)
    assert fight() == (0, 0)
    st.combatAlpha = 0.5
    assert fight()[0] == 2
    st.combatAlpha = None
    st.arrowCombatAlpha = 0.4
    assert fight()[1] == 2
    st.arrowCombatAlpha = 1
    st.combatHideMap = True
    assert fight()[0] == 2
    st.combatHideMap = False
    st.combatHideArrow = True
    assert fight()[1] == 2


def test_the_outline_and_fill_made_a_few_columns_at_a_time_are_the_whole_ones():
    lua, ns, _ = _session(1)
    Lay = ns.Layers
    rng = random.Random(1412)
    run = lua.eval("""function(g, nu, nv, step)
      local inside = function(i, j) return g[j * nu + i] end
      local L = AGPS_NS.Layers
      local whole = L.Outline(inside, nu, nv)
      local o = L.OutlineStart(inside, nu, nv)
      local n = 0
      while not L.OutlineStep(o, 0, function() return 1 end) do n = n + 1 end  -- (a column a step)
      local same = #whole == #o.out
      for k = 1, #whole do if whole[k] ~= o.out[k] then same = false end end
      local toWorld = function(u, v) return u * 3, v * 5 end
      local fw = L.FillRects(inside, nu, nv, toWorld) or {}
      local f = L.FillStart(inside, nu, nv, toWorld)
      while not L.FillStep(f, 0, function() return 1 end) do end
      local fs = f.result or {}
      local key = function(t)
        local rs = {}
        for k = 1, #t - 3, 4 do rs[#rs + 1] = table.concat({ t[k], t[k + 1], t[k + 2], t[k + 3] }, ",") end
        table.sort(rs)
        return table.concat(rs, ";")
      end
      return same, key(fw) == key(fs), n
    end""")
    for _ in range(60):
        nu, nv = rng.randint(1, 30), rng.randint(1, 30)
        p = rng.random()
        g = lua.table_from({k: rng.random() < p for k in range(nu * nv)})
        same, fill_same, steps = run(g, nu, nv, 1)
        assert same and fill_same, (nu, nv)
        assert steps == nu  # (nu + 1 columns: one a step)


def test_a_quest_area_traced_again_has_no_long_frame():
    lua, ns, _ = _session(1)
    Lay = ns.Layers
    # (a big area: the fine pass at its most samples, AREA_FINE_MAX a side)
    lua.execute("""
      C_Minimap.IsInsideQuestBlob = function(q, u, v) return (u - 0.5) ^ 2 + (v - 0.5) ^ 2 <= 0.09 end
      C_QuestLog.GetQuestsOnMap = function(m)
        if m ~= 1420 then return {} end
        return { { questID = 101, x = 0.5, y = 0.5 } }
      end
    """)
    undo = lua.eval(_VM_CLOCK)(VM_PER_MS, VM_HOOK)
    clock = _Clock(lua)
    try:
        worst = 0.0
        maps = lua.table(1420)
        b = ns.Maps[1420].bounds
        cx, cy = (b[1] + b[3]) / 2, (b[2] + b[4]) / 2
        Lay.Areas(0, cx, cy, 1e6, maps)
        clock.run(5)  # (the map's first frames: not the trace's)
        for _ in range(FPS * 30):
            a = lua.eval("AGPS_VM")
            clock.run(1)
            worst = max(worst, (lua.eval("AGPS_VM") - a) / VM_PER_MS)
            if len(Lay.Areas(0, cx, cy, 1e6, maps)) > 0:
                break
        assert len(Lay.Areas(0, cx, cy, 1e6, maps)) > 0, "never traced"
        print(f"worst frame while tracing: {worst:.1f} ms")
        assert worst < CAP_TRACE_FRAME_MS, f"a frame of {worst:.1f} ms while a quest area was traced"
    finally:
        undo()
