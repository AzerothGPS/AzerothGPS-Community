"""1.4.12 perf sweep: a continent's cave entrances are worked out in the background for the map's redraws.

G.CaveEntrances made them in the frame of the first redraw that showed caves (kept per continent after): ~3.5 ms of the
Shopping List and multi-stop routes' first redraws on the slow client (Kooki3z's saved data, unsampled). A redraw now
asks with `later`: not made yet, a background job of the Router's makes them, pausing in its slices (G.CAVE_BREATHE),
shown by the map's next redraw once they're in (no redraw forced: on the center map that was a full one in its
idle frames, test_center_map_fps); none shown meanwhile. Asked without it (or with the tests' SYNC_WALKS),
made at once as before.

This failed on main: made in the frame."""

import pytest

from test_map_redraw import game  # noqa: F401


def _forget(lua):
    # (the module's kept lists: none for the test's continent)
    lua.execute("""
      local G = AGPS_NS.GPS
      local i = 1
      while true do
        local name, v = debug.getupvalue(G.BuildCaveEntrances or G.CaveEntrances, i)
        if not name then break end
        if name == "caveEntrances" then for k in pairs(v) do v[k] = nil end end
        i = i + 1
      end
    """)


def test_a_redraw_has_the_cave_entrances_made_in_the_background(game):  # noqa: F811
    lua, ns = game
    G, R = ns.GPS, ns.Router
    _forget(lua)
    redraws = []
    redraw = G.Redraw
    R.WARM, R.SYNC_WALKS = True, False
    try:
        G.Redraw = lambda *a: redraws.append(1)
        meanwhile = G.CaveEntrances(0, True)
        assert not any(True for _ in meanwhile.values())  # (none shown meanwhile)
        assert R.HasWork()
        lua.execute("""
          local R = AGPS_NS.Router
          for _ = 1, 500 do
            if not R.HasWork() then break end
            R.Pump(debugprofilestop() + 1, debugprofilestop)
          end
        """)
        assert not R.HasWork() and redraws == []  # (none forced: the next one shows them)
        made = G.CaveEntrances(0, True)
        assert sum(1 for _ in made.values()) > 10
        assert lua.eval("rawequal")(made, G.CaveEntrances(0))
    finally:
        G.Redraw = redraw
        R.WARM, R.SYNC_WALKS = False, True


def test_asked_outside_a_redraw_they_are_made_at_once_the_same(game):  # noqa: F811
    lua, ns = game
    G = ns.GPS
    _forget(lua)
    at_once = [(float(e.x), float(e.y), str(e.name)) for e in G.CaveEntrances(0).values()]
    _forget(lua)
    R = ns.Router
    R.WARM, R.SYNC_WALKS = True, False
    try:
        G.CaveEntrances(0, True)
        lua.execute("""
          local R = AGPS_NS.Router
          for _ = 1, 500 do
            if not R.HasWork() then break end
            R.Pump(debugprofilestop() + 1, debugprofilestop)
          end
        """)
    finally:
        R.WARM, R.SYNC_WALKS = False, True
    later = [(float(e.x), float(e.y), str(e.name)) for e in G.CaveEntrances(0).values()]
    assert later == at_once and len(at_once) > 10
