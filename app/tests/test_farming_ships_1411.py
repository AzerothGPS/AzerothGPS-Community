"""Farming ships in 1.4.11 (Kooki3z 2026-12-12): Core.lua's ns.FEATURE_FARMING is on in the shipped file, and the
Shopping List (moved to 1.4.12) stays off. The tests' harness can still turn farming off (test_farming_gate_1410)."""

import re
from pathlib import Path

import pytest

CORE = Path(__file__).resolve().parents[2] / "addon" / "AzerothGPS" / "Core.lua"


def _gate(name):
    m = re.search(r"^ns\.%s = (true|false)$" % name, CORE.read_text(encoding="utf-8"), re.M)
    assert m, name + " not found in Core.lua"
    return m.group(1)


def test_farming_is_on_in_the_shipped_core():
    assert _gate("FEATURE_FARMING") == "true"


def test_the_shopping_list_stays_off_until_1_4_12():
    assert _gate("FEATURE_SHOPPING") == "false"


def test_the_game_loads_farming_with_nothing_turned_on_by_the_harness():
    pytest.importorskip("lupa.lua51")
    from azerothgps.gameharness import start
    lua, ns = start()
    assert ns.FEATURE_FARMING is True and ns.Farm is not None
    assert ns.FEATURE_SHOPPING is False and ns.Shopping is None
