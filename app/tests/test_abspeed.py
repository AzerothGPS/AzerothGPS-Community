"""agps ab-speed (abspeed.py): the turns it runs in, its numbers and its report. The runs themselves are CI's
("speed A/B" in tests.yml), a report and never a gate."""
from __future__ import annotations

import pytest

from azerothgps import abspeed as ab


def test_the_versions_take_turns_each_round_starting_with_the_other():
    assert ab.run_order(4) == [(0, "a"), (0, "b"), (1, "b"), (1, "a"), (2, "a"), (2, "b"), (3, "b"), (3, "a")]
    # (each version first as often as second over an even number of rounds: a machine slowing down falls on both)
    order = ab.run_order(6)
    firsts = [v for i, (_, v) in enumerate(order) if i % 2 == 0]
    assert firsts.count("a") == firsts.count("b") == 3
    assert ab.run_order(0) == []


TRIPS = [{"name": "one"}, {"name": "two"}]


def _run(rd, v, ms, instr, first=(100.0, 1000)):
    return {"round": rd, "version": v,
            "result": {"first": {"ms": first[0], "instr": first[1]},
                       "trips": [{"ms": m, "instr": i} for m, i in zip(ms, instr)]}}


def test_the_summary_takes_medians_and_the_rounds_paired_ratios():
    runs = [_run(0, "a", [10, 20], [1000, 2000]), _run(0, "b", [11, 22], [1100, 2000]),
            _run(1, "b", [12, 24], [1100, 2000]), _run(1, "a", [10, 20], [1000, 2000]),
            _run(2, "a", [30, 60], [1000, 2000]), _run(2, "b", [30, 60], [1100, 2000])]
    s = ab.summarize(TRIPS, runs)
    assert s["rounds"] == 3
    assert s["ratios"] == pytest.approx([33 / 30, 36 / 30, 1.0])
    assert s["ms_change"] == pytest.approx(0.1)  # (the median ratio)
    assert s["noise"] == pytest.approx(0.1)  # (half the ratios' range)
    assert s["a_ms"] == 30 and s["b_ms"] == 36
    assert s["a_instr"] == 3000 and s["b_instr"] == 3100
    assert s["instr_change"] == pytest.approx(0.1 / 3)
    one = s["rows"][0]
    assert (one["a_ms"], one["b_ms"], one["a_instr"], one["b_instr"]) == (10, 12, 1000, 1100)


def test_a_trip_that_failed_is_reported_and_left_out_of_the_totals():
    runs = [_run(0, "a", [10, 20], [1000, 2000]), _run(0, "b", [10, 20], [1000, 2000])]
    runs[1]["result"]["trips"][1] = {"error": "attempt to index a nil value"}
    s = ab.summarize(TRIPS, runs)
    assert s["rows"][1]["b_error"].startswith("attempt")
    assert s["b_ms"] is None and s["ms_change"] is None
    text = ab.report(s)
    assert "error: attempt to index a nil value" in text
    assert "n/a" in text


@pytest.mark.parametrize("share,noise,floor,want", [
    (0.02, None, ab.NOISE_FLOOR, "same"),
    (0.05, None, ab.NOISE_FLOOR, "slower"),
    (-0.05, None, ab.NOISE_FLOOR, "faster"),
    (0.05, 0.08, ab.NOISE_FLOOR, "same"),  # (within the rounds' own spread)
    (0.02, None, ab.INSTR_FLOOR, "slower"),  # (instructions don't swing: a smaller bar)
    (None, None, ab.NOISE_FLOOR, "n/a"),
])
def test_the_verdict_counts_noise_as_the_same(share, noise, floor, want):
    assert ab.verdict(share, noise, floor) == want


def test_the_report_lists_the_totals_and_the_trips_that_moved_most_first():
    runs = [_run(0, "a", [10, 20], [1_000_000, 2_000_000]), _run(0, "b", [10, 30], [1_000_000, 3_000_000])]
    text = ab.report(ab.summarize(TRIPS, runs), base="main", head="the PR", most=1)
    assert text.startswith("### Speed A/B: the PR (B) against main (A)")
    assert "| all trips, Lua instructions (M) | 3.00 | 4.00 | +33.3% | slower |" in text
    assert "Report only" in text
    lines = [ln for ln in text.splitlines() if ln.startswith("| two") or ln.startswith("| one")]
    assert len(lines) == 1 and lines[0].startswith("| two | 2.00 | 3.00 | +50.0%")
    assert text.isascii()  # (a step summary read anywhere)


def test_change_is_b_against_a():
    assert ab.change(100, 110) == pytest.approx(0.1)
    assert ab.change(0, 5) is None and ab.change(None, 5) is None
