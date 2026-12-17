"""1.4.14, Kooki3z: "The boat to powderfuse port timer is way off".

WoW Forever's own boat, Steamwheedle Port (Tanaris) to Eastwind Shore (Riverglades, by Powderfuse Port), isn't in the
1.12 dump's timetables, so `agps gen-addon-data` worked its cycle out from the path's length alone: 3149 yd at 30 yd/s
plus the client's two 60 s stops, 225.0 s. That leaves out the ship speeding up from each dock and slowing to the next
(and the stops' real 62.5 s, DOCK_SECONDS): on the six two-dock boats and zeppelins the dump does time, the same sum
comes out 45-60 s short of the server's cycle. Departures other players shared on the live realm (2026-12-16) put this
boat's at 273.1 s: side 1 at 1797471474 and again at 1797473386, 7 cycles later (1912 s; and 1797437343, 132 cycles
before the last, 36043 s). At 225 s the timer lost 48 s a cycle: 11 minutes after a fresh shared departure (side 2,
1797470809) it was 102 s off the boat's next departure from Steamwheedle Port, and that departure, when another
player shared it, was thrown out as "wild" (more than a quarter of a cycle off), so the wrong timetable stayed."""

from __future__ import annotations

import re
from pathlib import Path

import pytest

ROW = ("Steamwheedle Port, Tanaris", "Eastwind Shore, Riverglades")
TRANSPORTS = Path(__file__).resolve().parents[2] / "addon" / "AzerothGPS" / "Data" / "Transports.lua"
# Departures shared on the live realm, 2026-12-16 (Kooki3z's SavedVariables, rideLog): (side, server time)
SIDE2_DEP = 1797470809  # 20:26:58, taken
SIDE1_DEP = 1797471474  # 20:37:55, thrown out as "wild" at 225 s
SIDE1_DEP_LATER = 1797473386  # 21:09:51, 7 cycles on
LIVE_CYCLE = (SIDE1_DEP_LATER - SIDE1_DEP) / 7  # 273.1


def _row_text():
    return next(line for line in TRANSPORTS.read_text(encoding="utf-8").splitlines()
                if f'"{ROW[0]}", "{ROW[1]}"' in line)


def test_the_rows_cycle_is_the_live_servers():
    row = _row_text()
    cycle = float(re.search(r"cycle = ([\d.]+)", row).group(1))
    assert abs(cycle - LIVE_CYCLE) <= 0.5, cycle
    vals = {k: float(re.search(rf"\b{k} = ([\d.]+)", row).group(1)) for k in ("ride1", "ride2", "wait1", "wait2")}
    assert abs(sum(vals.values()) - cycle) <= 0.2, vals
    assert vals["wait1"] == vals["wait2"] == 62.5
    assert "server = true" in row  # (timed on the live server: its rides learned within RIDE_LEARN)


def test_an_untimed_paths_cycle_counts_speeding_up_and_slowing_down():
    # The six two-dock timetables the dump has, against the generator's cycle from their paths' lengths alone (the
    # TaxiPathNode legs between the two stops, yd): within 8 s each (the length alone at 30 yd/s and 60 s stops was
    # 36-49 s short of every one)
    from azerothgps.addon_data import path_cycle

    dump = {  # path id: (leg 1, leg 2, the server's cycle)
        241: (2787, 3045, 350.818), 285: (2426, 1619, 303.463), 292: (2441, 2536, 329.313),
        293: (2219, 2301, 316.251), 295: (2154, 1770, 295.579), 302: (3300, 2389, 356.284),
    }
    for pid, (a, b, cycle) in dump.items():
        assert abs(path_cycle(a, b) - cycle) <= 8, (pid, path_cycle(a, b), cycle)
    # and this boat's legs (1561 and 1588 yd) come within 5 s of the live server's
    assert abs(path_cycle(1561, 1588) - LIVE_CYCLE) <= 5


@pytest.fixture()
def taxi():
    pytest.importorskip("lupa.lua51")
    from azerothgps.gameharness import start
    lua, ns = start()
    ns.db.transports = lua.eval("{}")
    ns.Taxi.SharedReset()
    yield lua, ns
    ns.db.transports = lua.eval("{}")
    ns.Taxi.SharedReset()


def _index(ns):
    return next(k for k in range(1, len(ns.Transports) + 1)
                if (ns.Transports[k][9], ns.Transports[k][10]) == ROW)


def test_the_live_departures_line_up_with_the_timer(taxi):
    lua, ns = taxi
    T = ns.Taxi
    i = _index(ns)
    # the side 2 departure shared at 20:26:58, then the side 1 one 11 minutes on: in step with it, not "wild"
    assert T.SharedDeparture(i, 2, SIDE2_DEP, None, "a", SIDE2_DEP + 30)[0] == "taken"
    arr, dep, _ = T.TransportTimes(i, 1, SIDE1_DEP - 200)
    assert abs(dep - 200) <= 25, dep  # (it said 102 s off at 225 s)
    assert T.SharedDeparture(i, 1, SIDE1_DEP, None, "b", SIDE1_DEP + 30)[0] == "taken"
    # and from it, the next one seen 7 cycles (32 minutes) later is where the timer says
    arr, dep, _ = T.TransportTimes(i, 1, SIDE1_DEP_LATER - 100)
    assert abs(dep - 100) <= 3, dep


def test_a_timetable_timed_again_leaves_the_baked_walks_fresh(tmp_path):
    # (the walks are baked between the docks, on foot: a cycle, rides, waits, the planner's seconds or the header's build
    # changing reach none of them, so Data/Walks.lua isn't stale for it; a dock moved still is)
    from azerothgps import walkbake as wb

    row = _row_text()
    other = row.replace("cycle = 273.1", "cycle = 225.0").replace("wait1 = 62.5", "wait1 = 60").replace(
        ", server = true", "").replace(" 194, \"boat\"", " 172, \"boat\"")
    a, b, c = tmp_path / "a.lua", tmp_path / "b.lua", tmp_path / "c.lua"
    a.write_text("-- GENERATED from client 1\n" + row + "\n", encoding="utf-8")
    b.write_text("-- GENERATED from client 2\n" + other + "\n", encoding="utf-8")
    c.write_text("-- GENERATED from client 1\n" + row.replace("-6932.6", "-6900.0") + "\n", encoding="utf-8")
    assert other != row
    assert wb._walk_input("Transports.lua", a) == wb._walk_input("Transports.lua", b)
    assert wb._walk_input("Transports.lua", a) != wb._walk_input("Transports.lua", c)
