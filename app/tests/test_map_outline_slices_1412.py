"""The map's outline (the terrain's impassable edges, G.BlockEdges) worked out in slices that keep to their share
of the frame (1.4.12, the load hitches; the whole addon, gameharness).

Replayed offline, a frame 4.8 s after leaving Ragefire Chasm ran 253 ms on the slow client's clock: the new
outline's work (EdgeWork, pumped by G.PumpEdges) yielded once per sample row and not at all in its fill and borders
after them. A resume ran 30-40 ms outdoors and 108 ms in a dungeon's map (its 128 samples a side). Now it looks at
the clock every G.EDGE_BREATHE samples and after each row, and pauses when its share (G.EDGE_MS, the scheduler's
grant) is spent.

The frames go by the slow client's instruction clock (test_frame_budget's _VM_CLOCK, VM_PER_MS)."""

import pytest

from test_frame_budget import _VM_CLOCK, VM_HOOK, VM_PER_MS

CAP_MS = 8  # (a pump's worst: its 2 ms share and a sample row's or a P.At's overrun)
SPOTS = [
    ("Orgrimmar", 1, 1630.0, -4380.0, 300),
    ("Orgrimmar zoomed out", 1, 1811.0, -4410.0, 1200),
    ("Ragefire Chasm", 20389, 0.0, -20.0, 600),
    ("Brill", 0, 2250.0, 250.0, 600),
]


@pytest.fixture(scope="module")
def game():
    pytest.importorskip("lupa.lua51")
    from azerothgps.gameharness import start

    lua, ns = start()
    ns.Passability.IsOpen(0, 2250.0, 250.0)  # (the walls built first: they are the walls PR's, not the outline's)
    return lua, ns


def _outline(lua, ns, cont, x, y, zoom):
    """The outline worked out at once (no clock): the yardstick."""
    G = ns.GPS
    G.ClearEdges()
    return lua.eval("""function(G, c, x, y, z)
      local was = debugprofilestop
      debugprofilestop = nil
      local s = G.BlockEdges(c, x, y, z)
      debugprofilestop = was
      local out = {}
      for i = 1, #s do out[i] = s[i] end
      for i = 1, #s.fill do out[#out + 1] = s.fill[i] end
      return table.concat(out, ",")
    end""")(G, cont, x, y, zoom)


@pytest.mark.parametrize("name,cont,x,y,zoom", SPOTS, ids=[s[0] for s in SPOTS])
def test_the_outline_is_worked_out_in_slices_within_the_frames_share(game, name, cont, x, y, zoom):
    lua, ns = game
    G = ns.GPS
    want = _outline(lua, ns, cont, x, y, zoom)
    G.ClearEdges()
    undo = lua.eval(_VM_CLOCK)(VM_PER_MS, VM_HOOK)
    try:
        run = lua.eval("""function(G, c, x, y, z)
          G.BlockEdges(c, x, y, z)
          local worst, n = 0, 0
          while n < 20000 do
            local a = AGPS_VM
            G.PumpEdges()
            local ms = (AGPS_VM - a) / %d
            if ms > worst then worst = ms end
            n = n + 1
            AGPS_T = AGPS_T + 1 / 30
            local s = G.BlockEdges(c, x, y, z)
            if s.step then
              local out = {}
              for i = 1, #s do out[i] = s[i] end
              for i = 1, #s.fill do out[#out + 1] = s.fill[i] end
              return worst, n, table.concat(out, ",")
            end
          end
          return worst, n, nil
        end""" % VM_PER_MS)
        worst, n, got = run(G, cont, x, y, zoom)
    finally:
        undo()
    print(f"{name}: {n} frames, the worst {worst:.1f} ms")
    assert got == want
    assert worst < CAP_MS, f"{name}: a frame's outline work ran {worst:.1f} ms"
