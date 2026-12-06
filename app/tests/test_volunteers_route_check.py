"""The daily review walks each new NPC spot on the grids before shipping it: a volunteer's height is
the player's map ground, under Booty Bay's docks the sea bed, which floor_problem passes (it is on the terrain) and the
world-coverage test then fails on (2026-12-06's PR #1154: 30 such spots, CI red). A spot the grids don't reach is
listed with why and marked in the state, never shipped; later runs list it without walking it again."""

from __future__ import annotations

import json

import pytest

from azerothgps import volunteer_review as VR
from test_volunteers_review_daily import _by, world  # noqa: F401 (the fixture)


def test_a_new_spot_the_grids_dont_reach_is_listed_and_marked_not_shipped(world, monkeypatch):  # noqa: F811
    asked = []

    def route_problem(level, x, y, z, name=""):
        asked.append((name, round(x), round(y)))
        return "the walk grids don't reach it (nofloor, overhead)" if (round(x), round(y)) == (-8900, 1200) else None
    monkeypatch.setattr(VR, "route_problem", route_problem)
    res = world["go"]()
    d = _by(res)[100]
    assert d["cat"] == "listed" and d["why"] == ["the walk grids don't reach it (nofloor, overhead)"]
    npcs = (world["addon"] / "Data" / "Npcs.lua").read_text(encoding="utf-8")
    assert "-8900" not in npcs
    assert _by(res)[300500]["cat"] == "ship_npc"  # (one the grids reach still ships)
    state = json.loads((world["cache"].parent / VR.STATE_FILE).read_text(encoding="utf-8"))
    assert state["finds"][d["key"]]["failed_check"].startswith("the walk grids don't reach it")
    assert ("Shipped Vendor", -8900, 1200) in asked

    asked.clear()
    res = world["go"]()
    assert _by(res)[100]["cat"] == "listed"
    assert ("Shipped Vendor", -8900, 1200) not in asked  # (marked: not walked again)
    assert not any(a[1:] == (-9000, 500) for a in asked)  # (shipped already: not walked again)


def test_a_dry_run_walks_nothing(world, monkeypatch):  # noqa: F811
    monkeypatch.setattr(VR, "route_problem", lambda *a: pytest.fail("walked"))
    world["go"](dry_run=True)


def test_the_walk_finds_booty_bays_sea_bed_and_passes_its_dock():
    pytest.importorskip("lupa.lua51")
    # (Zarena Cromwind: a volunteer's spot at the sea bed under the dock, and her shipped spawn up on it)
    assert VR.route_problem(0, -14411.9, 431.0, -4.8, "Zarena Cromwind")
    assert VR.route_problem(0, -14379.1, 412.7, 6.8, "Zarena Cromwind") is None
    assert VR.route_problem(530, 0.0, 0.0, 0.0) is None  # (no world grid there: not walked)
    # (in a capital the city grid's, as test_world_coverage leaves them to the coverage sweep: Ironforge's Great Forge)
    assert VR.route_problem(0, -4820.0, -1160.0, 502.0, "Groum Stonebeard") is None
