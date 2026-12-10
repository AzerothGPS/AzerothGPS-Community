"""1.4.10's farming route changes held for 1.4.11 (item 246, Kooki3z 2026-12-10: "lets move farming route changes to
1.4.11, we didn't put it in a whats new image and this obviously needs more work"): Core.lua's ns.FEATURE_FARMING off,
FarmSession.lua and FarmTarget.lua don't load (ns.Farm nil): no progress bar, no Farming targets window (a whole zone's
right-click starts the loop at once, as in 1.4.9), no saved farming session taken up again; no faint whole loop; Node
respawn time back to 1.4.9's 10 minutes and Only the loop's nodes while farming off, their Options rows, map menu
settings and New tags gone; the tutorial's Herbs and ore section 1.4.9's again. Skip nodes reached recently (1.4.9) and
Draw a Farming Area stay. With the gate on (gameharness.start(farming=True), the tests' default) it's all there."""

import functools

import pytest

pytest.importorskip("lupa.lua51")

HELD = {"farmRespawnMin", "farmLoopNodesOnly", "farmWholeLoop"}
HELD_STEPS = {"The progress bar", "Farm a whole zone", "Respawn time"}


def _start(farming):
    from azerothgps.gameharness import start
    return start(farming=farming)


@pytest.fixture(scope="module")
def off():
    return _start(False)


@pytest.fixture(scope="module")
def on():
    return _start(True)


def _control_keys(ns):
    ns.Options.EnsureBuilt()
    return {str(c.key) for c in ns.Options.settingControls.values()}


def _flyout_keys(ns):
    f = ns.GPS.MENU_FLYOUTS
    return {str(k) for id_ in ("gather", "herbs", "ore") for k in f[id_]["keys"].values()}


def _gather_section(ns):
    ns.Tutorial.BuildSections()
    sec = ns.Tutorial.byId["gather"]
    return sec, [str(s.title) for s in sec.steps.values()]


def test_the_gate_is_off_for_1_4_10_and_farmings_new_parts_dont_load(off):
    lua, ns = off
    assert ns.FEATURE_FARMING is False
    assert ns.Farm is None
    keys = _control_keys(ns)
    assert not (HELD & keys) and "farmNodeCooldown" in keys  # (1.4.9's Skip nodes reached recently stays)
    assert not (HELD & set(str(k) for k in ns.Options.NEW_TAGS.keys()))
    fk = _flyout_keys(ns)
    assert not (HELD & fk) and "farmNodeCooldown" in fk
    sec, titles = _gather_section(ns)
    assert not (HELD_STEPS & set(titles)) and "Draw a farming area" in titles and sec.updated is None
    loop = next(s for s in sec.steps.values() if str(s.title) == "A loop route")
    assert "drawn (" in str(loop.text()) and "fainter" not in str(loop.text())
    # (a saved respawn time or Only the loop's nodes off: 1.4.9's 10 minutes, every node shown)
    ns.settings.gps.farmRespawnMin = 5
    assert ns.Nav.FarmRespawnMin() == 10
    assert ns.Nav.FarmLoopNodesOnly() is False


def test_off_a_whole_zones_right_click_starts_at_once_with_no_bar_or_whole_loop(monkeypatch):
    from azerothgps import gameharness
    monkeypatch.setattr(gameharness, "start", functools.partial(gameharness.start, farming=False))
    from test_farming_whole_zone import _start_zone
    lua, ns, want = _start_zone()
    G, N = ns.GPS, ns.Nav
    assert G.FarmWholeZone()
    assert N.loop and len(N.stops) == len(want)  # (no Farming targets window first: the loop at once)
    assert ns.Farm is None and N.LoopNodeKeys() is None and not G.LoopLegsOn()
    # (a farming session in the saved data, a 1.4.10 test build's: nothing takes it up)
    ns.CharDB().farm = lua.eval("{ start = 1, size = 3 }")
    G.Redraw()
    assert ns.Farm is None


def test_with_the_gate_on_it_is_all_there(on):
    lua, ns = on
    assert ns.FEATURE_FARMING is True and ns.Farm is not None and ns.Farm.ShowPlan
    assert HELD <= _control_keys(ns)
    assert all(str(ns.Options.NEW_TAGS[k]) == "1.4.11" for k in HELD)
    assert {"farmRespawnMin", "farmLoopNodesOnly"} <= _flyout_keys(ns)
    sec, titles = _gather_section(ns)
    assert HELD_STEPS <= set(titles) and str(sec.updated) == "1.4.10"
    ns.settings.gps.farmRespawnMin = 5
    assert ns.Nav.FarmRespawnMin() == 5
