"""The shipped NPCs (Data/Npcs.lua's one string, Layers.ShippedNpcs) are never read in a frame of the game's (the stutter
sweep, 2026-12-09, Kooki3z: "not having fps drop for players is more important").

Read at the first ask, the 15k lines were about 80 ms of the map's frame on the slow client's clock (the map's NPC dots
in a building, Orgrimmar). Now the login warm-up (Router.WarmUp) reads them in slices, and the map's NPC dots asked before
that's done start a background read of their own and draw none till then. The tests' way (synchronous) is as before."""

import pytest

from test_frame_budget import _VM_CLOCK, VM_HOOK, VM_PER_MS

ORGRIMMAR = (1630.0, -4380.0)
FRAME_MS = 16
ASK_MS = 2  # (read already: a look-up. Read in the frame: 15 ms of Lua here, its string matching more on top)


@pytest.fixture(scope="module")
def game():
    pytest.importorskip("lupa.lua51")
    from azerothgps.gameharness import start
    return start()


def _forget(ns):
    Lay = ns.Layers
    Lay.shippedFrom, Lay.shippedNpcs, Lay.shippedById, Lay.shippedByName = None, None, None, None


def _slices(lua, ns):
    """Every background slice to the end; the worst one's ms (slow client's clock)."""
    return lua.eval("""function(R, mk, per, hook)
          local undo = mk(per, hook)
          local worst = 0
          local now = function() return AGPS_VM / per end
          while R.HasWork() do
            local a = AGPS_VM
            R.Pump(now() + 4, now)
            worst = math.max(worst, (AGPS_VM - a) / per)
          end
          undo()
          return worst
        end""")(ns.Router, lua.eval(_VM_CLOCK), VM_PER_MS, VM_HOOK)


def _ask_ms(lua, ns):
    undo = lua.eval(_VM_CLOCK)(VM_PER_MS, VM_HOOK)
    try:
        a = lua.eval("AGPS_VM")
        out = ns.Layers.ShippedNpcs()[0]
        return (lua.eval("AGPS_VM") - a) / VM_PER_MS, out
    finally:
        undo()


def test_after_the_warm_up_the_first_ask_is_cheap(game):
    lua, ns = game
    R = ns.Router
    want = len(ns.Layers.ShippedNpcs()[0])
    assert want > 1000
    _forget(ns)
    R.Reset()
    R.WARM, R.SYNC_WALKS = True, False
    try:
        R.WarmUp(1, *ORGRIMMAR)
        worst = _slices(lua, ns)
        ms, out = _ask_ms(lua, ns)
    finally:
        R.WARM, R.SYNC_WALKS = False, True
    assert ms < ASK_MS, f"the first ask after the warm-up read them in its frame: {ms:.1f} ms"
    assert len(out) == want
    assert worst < 2 * FRAME_MS, f"a warm-up slice ran {worst:.0f} ms"


def test_the_maps_npc_dots_never_read_them_in_the_frame(game):
    lua, ns = game
    R, G, Lay = ns.Router, ns.GPS, ns.Layers
    _forget(ns)
    R.WARM, R.SYNC_WALKS = True, False
    try:
        place = lua.eval("{ 'stutter-test-model', 1, 2, 0, 0, 0, 0, 1, 1 }")
        undo = lua.eval(_VM_CLOCK)(VM_PER_MS, VM_HOOK)
        try:
            a = lua.eval("AGPS_VM")
            dots = G.InteriorNpcs(place, None, None, 1)
            ms = (lua.eval("AGPS_VM") - a) / VM_PER_MS
        finally:
            undo()
        assert ms < ASK_MS, f"the map's NPC dots took {ms:.1f} ms of the frame"
        assert len(dots) == 0
        assert not Lay.ShippedNpcsReady()
        _slices(lua, ns)
        assert Lay.ShippedNpcsReady()
    finally:
        R.WARM, R.SYNC_WALKS = False, True


def test_a_read_in_a_frame_meanwhile_is_kept(game):
    """(the background read finishing after one in a frame: the tables already handed out stay the ones)"""
    lua, ns = game
    R, Lay = ns.Router, ns.Layers
    _forget(ns)
    R.WARM, R.SYNC_WALKS = True, False
    try:
        assert Lay.ShippedNpcsLater()
        R.WARM, R.SYNC_WALKS = False, True
        first = Lay.ShippedNpcs()[0]
        R.WARM, R.SYNC_WALKS = True, False
        _slices(lua, ns)
        assert lua.eval("rawequal")(Lay.ShippedNpcs()[0], first)
    finally:
        R.WARM, R.SYNC_WALKS = False, True
