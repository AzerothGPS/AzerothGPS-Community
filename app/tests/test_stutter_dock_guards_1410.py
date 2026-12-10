"""The map's dock icons never work the docks' guard check out in a frame of the game's (the stutter sweep, 2026-12-09,
Kooki3z: "not having fps drop for players is more important").

Nav.TransportUsable looks at the guards round both docks of a boat or zeppelin (128 looks each), building the guards'
buckets at the first: 17 ms of the map's first draw at login on the slow client's clock. The map now asks
Nav.TransportUsableNow: not worked out yet, nil (no icon) and every transport worked out in a background job, then the map
drawn again. The answers are TransportUsable's; the tests' way is as before."""

import pytest

from test_frame_budget import _VM_CLOCK, VM_HOOK, VM_PER_MS

ASK_MS = 2


@pytest.fixture(scope="module")
def game():
    pytest.importorskip("lupa.lua51")
    from azerothgps.gameharness import start
    lua, ns = start(pre='UnitFactionGroup = function() return "Horde", "Horde" end; AGPS_LEVEL = 30')
    ns.CharDB().faction = "Horde"
    return lua, ns


def _guarded_rows(lua, ns):
    """The transports whose answer is the guards' (no faction of their own)."""
    return [t for t in ns.Transports.values() if t["faction"] is None and t[8] in ("boat", "zeppelin")]


def test_the_dock_icons_never_check_the_guards_in_the_frame(game):
    lua, ns = game
    R, N = ns.Router, ns.Nav
    rows = _guarded_rows(lua, ns)
    assert rows, "no boats or zeppelins without a faction"
    R.HostileChanged()
    R.WARM, R.SYNC_WALKS = True, False
    try:
        undo = lua.eval(_VM_CLOCK)(VM_PER_MS, VM_HOOK)
        try:
            a = lua.eval("AGPS_VM")
            first = [N.TransportUsableNow(t) for t in rows]
            ms = (lua.eval("AGPS_VM") - a) / VM_PER_MS
        finally:
            undo()
        assert ms < ASK_MS, f"the dock icons' check took {ms:.1f} ms of the frame"
        assert all(v is None for v in first), "worked out in the frame"
        lua.eval("function(R) while R.HasWork() do R.Pump(math.huge, function() return 0 end) end end")(R)
        got = [N.TransportUsableNow(t) for t in rows]
    finally:
        R.WARM, R.SYNC_WALKS = False, True
    want = [N.TransportUsable(t) for t in rows]
    assert got == want
    assert any(want) and not all(want), "the guards decide nothing here"


def test_the_tests_way_answers_at_once(game):
    lua, ns = game
    rows = _guarded_rows(lua, ns)
    assert [ns.Nav.TransportUsableNow(t) for t in rows] == [ns.Nav.TransportUsable(t) for t in rows]
