"""The player's own faction's towns (Nav.OwnTowns: the guards' towns, Router.HostileTowns) are never worked out in a frame
of the game's (the stutter sweep, 2026-12-09, Kooki3z: "not having fps drop for players is more important").

The Shopping list's town check (Shopping.lua's Sh.Tick, every few seconds) asked Nav.OwnTowns from its timer, and the
first ask of a session joined every guard of the continent into towns there: 245 ms and 35 MB in one frame on the slow
client's clock, a few seconds after login, in the sweep's login, Thousand Needles and Orgrimmar runs alike. Now they're
worked out in the background warm-up (Router.WarmUp) and, asked before that's done, in a background job of their own:
the frame's answer is "not known yet" (not in town, not remembered) until then. The tests' way (synchronous) is as
before."""

import pytest

from test_frame_budget import _VM_CLOCK, VM_HOOK, VM_PER_MS

CROSSROADS = (-450.0, -2650.0)  # (a Horde town, not a capital: Nav.InCapital answers first there)
FRAME_MS = 16


@pytest.fixture(scope="module")
def game():
    pytest.importorskip("lupa.lua51")
    from azerothgps.gameharness import start
    lua, ns = start(pre='UnitFactionGroup = function() return "Horde", "Horde" end; AGPS_LEVEL = 30',
                     shopping=True)  # (the Shopping List held for 1.4.11 behind its gate, item 264: tested on)
    ns.CharDB().faction = "Horde"
    ns.Nav.FUN = False
    return lua, ns


def _drain(lua, ns):
    lua.eval("function(R) while R.HasWork() do R.Pump(math.huge, function() return 0 end) end end")(ns.Router)


def _fresh(lua, ns):
    """The guards' towns forgotten (as at login), the game's way: background work."""
    R = ns.Router
    R.HostileChanged()
    lua.execute(f"AGPS_MAP = 1413; AGPS_POS = {{ {CROSSROADS[0]}, {CROSSROADS[1]}, 1 }}; AGPS_T = (AGPS_T or 100) + 1")
    ns.Nav.ownTowns = lua.eval("{ n = 0 }")
    ns.Shopping.inTown = False
    R.WARM, R.SYNC_WALKS = True, False


def test_the_town_check_never_works_the_towns_out_in_its_frame(game):
    lua, ns = game
    R, Sh = ns.Router, ns.Shopping
    _fresh(lua, ns)
    try:
        assert R.HostileTownsReady(1, "A") is None
        undo = lua.eval(_VM_CLOCK)(VM_PER_MS, VM_HOOK)
        try:
            a = lua.eval("AGPS_VM")
            Sh.Tick()
            ms = (lua.eval("AGPS_VM") - a) / VM_PER_MS
        finally:
            undo()
        assert R.HostileTownsReady(1, "A") is None, "the towns were worked out in the frame"
        assert ms < FRAME_MS, f"the town check took {ms:.0f} ms of its frame"
        assert ns.Nav.ownTowns["A:1:-450:-2650"] is None, "a not-known-yet answer was remembered"
        _drain(lua, ns)  # (the background job)
        assert R.HostileTownsReady(1, "A") is not None
        Sh.Tick()
        assert ns.Nav.OwnTowns(1, *CROSSROADS), "the Crossroads isn't a Horde town"
    finally:
        R.WARM, R.SYNC_WALKS = False, True


def test_the_warm_up_works_the_towns_out(game):
    lua, ns = game
    R = ns.Router
    _fresh(lua, ns)
    try:
        assert R.HostileTownsReady(1, "A") is None
        R.WarmUp(1, *CROSSROADS)
        _drain(lua, ns)
        assert R.HostileTownsReady(1, "A") is not None
    finally:
        R.WARM, R.SYNC_WALKS = False, True


def test_the_tests_way_answers_at_once(game):
    lua, ns = game
    R = ns.Router
    R.HostileChanged()
    ns.Nav.ownTowns = lua.eval("{ n = 0 }")
    assert R.HostileTownsReady(1, "A") is None
    assert ns.Nav.OwnTowns(1, *CROSSROADS)
    assert R.HostileTownsReady(1, "A") is not None
