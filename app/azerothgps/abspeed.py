"""A/B speed: the same route trips timed on two versions of the addon, in turns, on one machine.

`agps ab-speed --against BASE` routes a fixed list of trips with the addon as it is at BASE (version A: its Lua files put
back, as route-quality does) and as it is in the working tree (version B), in rounds that take turns (A B, then B A, ...),
each run a fresh process. Each trip is timed two ways:

- **Lua instructions** (a count hook every `HOOK_EVERY` instructions): the same work counts the same on any machine and
  under any load, so a change in it is the change's own;
- **CPU milliseconds** (the process's thread time): what a player waits, but it swings with the machine's other work.
  Rounds that take turns put A and B under the same load; the median of the rounds and the spread of the rounds' paired
  B/A ratios (the noise) are reported.

It reports, never judges: CI shows the table in the job's summary and passes (tests.yml "speed A/B"). The wall-clock
limits the timing tests had flaked under load; a change's cost is read here instead.
"""
from __future__ import annotations

import json
import math
import os
import random
import statistics
import subprocess
import sys
import tempfile
import time
from pathlib import Path

HOOK_EVERY = 10000  # (instructions a count: a hook call every 1000 cost the trips about a third more CPU time)
# (8 trips: a run about 60 s on a dev PC, twice that on CI's runners; 6 runs in 3 rounds fit the job's limit)
TRIPS, ROUNDS, SEED = 8, 3, 7
# (a CPU time difference within this share, or within the rounds' own spread, is reported as noise; instructions, which
# don't swing, within INSTR_FLOOR)
NOISE_FLOOR, INSTR_FLOOR = 0.03, 0.01

# The count hook on the main thread and on every coroutine the addon makes (Lua 5.1 keeps a hook's function per thread:
# a new coroutine inherits the count but calls nothing).
_COUNTER = """(function(every)
  AGPS_INSTR = 0
  local sethook, create = debug.sethook, coroutine.create
  local function count() AGPS_INSTR = AGPS_INSTR + every end
  sethook(count, "", every)
  coroutine.create = function(f)
    local co = create(f)
    sethook(co, count, "", every)
    return co
  end
end)"""


def run_order(rounds: int) -> list[tuple[int, str]]:
    """(round, version) in the order run: A B, B A, A B, ... (a drift in the machine's speed over the run falls on both)."""
    out = []
    for r in range(rounds):
        pair = ("a", "b") if r % 2 == 0 else ("b", "a")
        out += [(r, v) for v in pair]
    return out


def draw_trips(ns, count: int, seed: int) -> list[dict]:
    """`count` trips between towns and named places, as route-quality draws them: { cont, side, level, from, to, name }."""
    from . import tripsweep as ts

    rnd = random.Random(seed)
    out = []
    while len(out) < count:
        cont = rnd.choice((0, 1))
        side = rnd.choice(("Horde", "Alliance"))
        level = rnd.choice(ts.LEVELS)
        places = ts._places(ns, cont)
        a = b = None
        for _ in range(200):
            a, b = rnd.choice(places), rnd.choice(places)
            if ts.TRIP_MIN_YD <= math.hypot(a[0] - b[0], a[1] - b[1]) <= ts.TRIP_MAX_YD:
                break
        out.append({"cont": cont, "side": side, "level": level, "from": [a[0], a[1]], "to": [b[0], b[1]],
                    "name": f"{side[0]}{level} {a[2]} -> {b[2]}"})
    return out


def _route_once(lua, ns, trip: dict) -> None:
    N = ns.Nav
    lua.execute(f"AGPS_LEVEL = {int(trip['level'])}; UnitFactionGroup = function() return '{trip['side']}' end")
    ns.CharDB().faction = trip["side"]
    (ax, ay), (bx, by), cont = trip["from"], trip["to"], int(trip["cont"])
    N.Clear()
    lua.execute(f"AGPS_POS[1], AGPS_POS[2], AGPS_POS[3] = {ax}, {ay}, {cont}")
    N.SetStops(lua.eval(f"{{ {{ x = {bx}, y = {by}, cont = {cont}, name = 'stop' }} }}"), False, "red")
    N.Invalidate(True, True)
    ns.Router.WallsChanged()  # (each trip's walks searched afresh: none left from the trip before)
    N.Route(ax, ay, cont)


def time_trips(trips: list[dict], replace: dict | None = None) -> dict:
    """One run: a fresh harness with `replace`'s files (None: the working tree's), each trip routed and timed.
    { "first": the first route's cost (the road networks built), "trips": [{ ms, instr } or { error }] }."""
    from .gameharness import start

    lua, ns = start(replace=replace)
    ns.Nav.FUN = False
    ns.settings.gps.fastestOrder = False
    ns.settings.gps.roadTolerance = 0  # (pinned: a changed default isn't the speed)
    lua.eval(_COUNTER)(HOOK_EVERY)
    g = lua.globals()

    def measure(trip):
        i0, t0 = g.AGPS_INSTR, time.thread_time()
        try:
            _route_once(lua, ns, trip)
        except Exception as e:  # (a failure in the addon's Lua: reported, not timed)
            return {"error": str(e)[:200]}
        return {"ms": round((time.thread_time() - t0) * 1000, 2), "instr": int(g.AGPS_INSTR - i0)}

    first = measure(trips[0]) if trips else {}
    return {"first": first, "trips": [measure(t) for t in trips]}


# ------------------------------------------------------------------------------------------------ the numbers

def _median(xs: list[float]) -> float | None:
    xs = [x for x in xs if x is not None]
    return statistics.median(xs) if xs else None


def summarize(trips: list[dict], runs: list[dict]) -> dict:
    """`runs`: [{ round, version, result (time_trips') }]. Per trip and in all: each version's median CPU ms and
    instructions, B against A, and the noise: the spread of the rounds' paired B/A ratios of the total CPU time."""
    by = {"a": [], "b": []}
    for run in runs:
        by[run["version"]].append(run)
    rows = []
    for i, trip in enumerate(trips):
        row = {"name": trip["name"]}
        for v in ("a", "b"):
            res = [r["result"]["trips"][i] for r in by[v]]
            errs = [x["error"] for x in res if "error" in x]
            row[f"{v}_ms"] = _median([x.get("ms") for x in res])
            row[f"{v}_instr"] = _median([x.get("instr") for x in res])
            if errs:
                row[f"{v}_error"] = errs[0]
        rows.append(row)

    def total(run, key):
        vals = [x.get(key) for x in run["result"]["trips"]]
        return None if any(x is None for x in vals) else sum(vals)

    # (each round's pair: B's total over A's, CPU time)
    ratios = []
    rounds = sorted({r["round"] for r in runs})
    for rd in rounds:
        a = [r for r in by["a"] if r["round"] == rd]
        b = [r for r in by["b"] if r["round"] == rd]
        if a and b:
            ta, tb = total(a[0], "ms"), total(b[0], "ms")
            if ta and tb is not None:
                ratios.append(tb / ta)
    out = {"rows": rows, "rounds": len(rounds), "ratios": [round(x, 4) for x in ratios]}
    for v in ("a", "b"):
        out[f"{v}_ms"] = _median([total(r, "ms") for r in by[v]])
        out[f"{v}_instr"] = _median([total(r, "instr") for r in by[v]])
        out[f"{v}_first_ms"] = _median([r["result"]["first"].get("ms") for r in by[v]])
        out[f"{v}_first_instr"] = _median([r["result"]["first"].get("instr") for r in by[v]])
    out["ms_change"] = _median(ratios) - 1 if ratios else None
    out["noise"] = (max(ratios) - min(ratios)) / 2 if len(ratios) > 1 else None
    out["instr_change"] = change(out["a_instr"], out["b_instr"])
    return out


def change(a: float | None, b: float | None) -> float | None:
    """B against A as a share (+0.10: 10% more), None when either is missing or A is 0."""
    if a is None or b is None or a == 0:
        return None
    return b / a - 1


def verdict(share: float | None, noise: float | None, floor: float = NOISE_FLOOR) -> str:
    """How B compares, a change within `floor` or the noise (`noise`: a share too) reported as the same."""
    if share is None:
        return "n/a"
    if abs(share) <= max(floor, noise or 0):
        return "same"
    return "slower" if share > 0 else "faster"


def _pct(x: float | None) -> str:
    return "n/a" if x is None else f"{x * 100:+.1f}%"


def _num(x: float | None, fmt: str = "{:.1f}") -> str:
    return "n/a" if x is None else fmt.format(x)


def report(s: dict, base: str = "base", head: str = "head", most: int = 10) -> str:
    """The summary as Markdown: the totals and the trips whose instructions moved most."""
    lines = [f"### Speed A/B: {head} (B) against {base} (A)", "",
             f"{len(s['rows'])} route trips, {s['rounds']} rounds taking turns on this runner. Report only: never fails "
             "the PR. Instructions are the steady number (the same work counts the same under any load); CPU time is "
             "the median of the rounds, its noise the spread of the rounds' paired B/A ratios.", "",
             "| | A | B | change | |", "|---|---:|---:|---:|---|"]
    ic, mc = s.get("instr_change"), s.get("ms_change")
    lines.append(f"| all trips, Lua instructions (M) | {_num(_m(s['a_instr']), '{:.2f}')} | "
                 f"{_num(_m(s['b_instr']), '{:.2f}')} | {_pct(ic)} | {verdict(ic, None, INSTR_FLOOR)} |")
    lines.append(f"| all trips, CPU ms | {_num(s['a_ms'])} | {_num(s['b_ms'])} | {_pct(mc)} "
                 f"(noise {'n/a' if s['noise'] is None else '+/-' + _num(s['noise'] * 100) + '%'}) | {verdict(mc, s['noise'])} |")
    fc = change(s.get("a_first_instr"), s.get("b_first_instr"))
    lines.append(f"| first route (road networks built), instructions (M) | {_num(_m(s.get('a_first_instr')), '{:.2f}')} | "
                 f"{_num(_m(s.get('b_first_instr')), '{:.2f}')} | {_pct(fc)} | {verdict(fc, None, INSTR_FLOOR)} |")
    moved = sorted(s["rows"], key=lambda r: -abs(change(r.get("a_instr"), r.get("b_instr")) or 0))
    lines += ["", f"The {min(most, len(moved))} trips whose instructions moved most:", "",
              "| trip | A M instr | B M instr | change | A ms | B ms | change |",
              "|---|---:|---:|---:|---:|---:|---:|"]
    for r in moved[:most]:
        err = r.get("a_error") or r.get("b_error")
        if err:
            lines.append(f"| {r['name']} | error: {err[:80]} | | | | | |")
            continue
        lines.append(f"| {r['name']} | {_num(_m(r['a_instr']), '{:.2f}')} | {_num(_m(r['b_instr']), '{:.2f}')} | "
                     f"{_pct(change(r['a_instr'], r['b_instr']))} | {_num(r['a_ms'])} | {_num(r['b_ms'])} | "
                     f"{_pct(change(r['a_ms'], r['b_ms']))} |")
    return "\n".join(lines) + "\n"


def _m(x: float | None) -> float | None:
    return None if x is None else x / 1e6


# ------------------------------------------------------------------------------------------------ the run

def _child(spec_path: str, out_path: str) -> int:
    spec = json.loads(Path(spec_path).read_text(encoding="utf-8"))
    res = time_trips(spec["trips"], spec.get("replace"))
    Path(out_path).write_text(json.dumps(res), encoding="utf-8")
    return 0


def run(against: str, trips: int = TRIPS, rounds: int = ROUNDS, seed: int = SEED, log=print) -> dict:
    """Both versions timed in turns, each run its own process. The trips are drawn from the working tree's places."""
    from .gameharness import start
    from .routequality import _older_files

    older = _older_files(against)
    log(f"ab-speed: {trips} trips, {rounds} rounds; {against}: {len(older)} addon files differ")
    _, ns = start()
    trip_list = draw_trips(ns, trips, seed)
    del ns
    runs = []
    with tempfile.TemporaryDirectory() as tmp:
        for v in ("a", "b"):
            Path(tmp, f"{v}.json").write_text(json.dumps({"trips": trip_list, "replace": older if v == "a" else None}),
                                              encoding="utf-8")
        for rd, v in run_order(rounds):
            out = Path(tmp, f"out-{rd}-{v}.json")
            t0 = time.perf_counter()
            subprocess.run([sys.executable, "-P", "-m", "azerothgps.abspeed", "_child", str(Path(tmp, f"{v}.json")),
                            str(out)], check=True, env={**os.environ})
            res = json.loads(out.read_text(encoding="utf-8"))
            runs.append({"round": rd, "version": v, "result": res})
            log(f"  round {rd + 1} {v.upper()}: {time.perf_counter() - t0:.0f} s")
    s = summarize(trip_list, runs)
    s.update(against=against, seed=seed, differing=sorted(older))
    return s


if __name__ == "__main__" and len(sys.argv) == 4 and sys.argv[1] == "_child":
    sys.exit(_child(sys.argv[2], sys.argv[3]))
