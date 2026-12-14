"""1.4.12 perf sweep: the world map's first frames (the GPS in the game's world map, the route open).

On the slow client (Kooki3z's saved data, unsampled) opening it made a 32 ms frame and the next a 25 ms one:
- the world map tick's once-a-second walk of the game's frame tree (G.SetLevelTree, ~4.6 ms) ran in the frame of the
  map's first redraw; now it waits for a frame the map didn't redraw in;
- the city locations' marks (a continent's places, their heights, names and icons looked up, each against the guards'
  saved ones) were worked out in every redraw, ~4.6 ms at the world map's zoom; now kept (Lay.CityMarks) till
  Lay.version, the faction or the saved data change.

These failed on main: no Lay.CityMarks; the tree walked in the redraw's frame."""

import pytest

from test_map_redraw import game  # noqa: F401
from test_world_map_host import SETUP

COUNT = """
return function(f, ...)
  local n = 0
  debug.sethook(function() n = n + 1 end, "", 1)
  f(...)
  debug.sethook()
  return n
end
"""


def _marks(lua, ns):
    st = ns.settings.gps
    lua.execute("""
      local db = AGPS_NS.db
      db.cityRevealed = db.cityRevealed or {}
      for ui in pairs(AGPS_NS.CityPlaces or {}) do db.cityRevealed[ui] = true end
    """)
    st.layerCity = True
    Lay = ns.Layers
    return lambda: Lay.Marks(1, -1000.0, -3000.0, 1e6, lua.table_from([]), 1, False, lua.table_from({}))


def test_the_city_marks_are_kept_between_redraws(game):  # noqa: F811
    lua, ns = game
    marks = _marks(lua, ns)
    first = marks()
    count = lua.execute(COUNT)
    again = count(marks)
    out = marks()
    assert sum(1 for _ in out.values()) == sum(1 for _ in first.values()) > 0
    # (main: the places worked out again, ~27k instructions with every city revealed; now only their marks put)
    assert again < 12000, again


def test_a_city_location_saved_or_moved_shows_at_once(game):  # noqa: F811
    lua, ns = game
    Lay = ns.Layers
    marks = _marks(lua, ns)
    marks()
    c = Lay.AddCityPoi(1, -1000.0, -3000.0, "AGPS Test Place", None)
    names = [str(m[4]) for m in marks().values()]
    assert "AGPS Test Place" in names
    Lay.AddCityPoi(1, -1005.0, -3000.0, "AGPS Test Place", None)  # (the same, moved: updated in place)
    xs = [float(m[1]) for m in marks().values() if str(m[4]) == "AGPS Test Place"]
    assert xs == [-1005.0]
    lua.execute("""
      for lc, list in pairs(AGPS_NS.Layers.CityDB()) do
        for i = #list, 1, -1 do if list[i][3] == "AGPS Test Place" then table.remove(list, i) end end
      end
      AGPS_NS.Layers.version = AGPS_NS.Layers.version + 1
    """)
    assert c


def test_the_level_tree_waits_for_a_frame_the_map_did_not_redraw_in(game):  # noqa: F811
    lua, ns = game
    G, st = ns.GPS, ns.settings.gps
    lua.execute(SETUP)
    was = {k: st[k] for k in ("useWorldMap", "shown", "minimized")}
    walked = []
    tree = G.SetLevelTree
    try:
        st.shown, st.minimized, st.useWorldMap = True, None, True
        G.ApplySettings()
        lua.globals().AzerothGPS_ToggleMap()
        assert G.WorldMapHosted()
        G.SetLevelTree = lambda *a: walked.append(1) or tree(*a)
        lua.execute("AGPS_T = AGPS_T + 2")
        G.redrawAt = lua.eval("GetTime()")  # (the map redrew in this frame)
        G.WorldMapTick()
        assert walked == []
        lua.execute("AGPS_T = AGPS_T + 0.02")  # (the next frame, no redraw)
        G.WorldMapTick()
        assert walked == [1]
    finally:
        G.SetLevelTree = tree
        lua.execute("WorldMapFrame:Hide() ToggleWorldMap = nil")
        for k, v in was.items():
            st[k] = v
        G.WorldMapChanged()
        G.ApplySettings()


def test_a_redraw_has_the_city_marks_worked_out_in_the_background(game):  # noqa: F811
    lua, ns = game
    Lay, R = ns.Layers, ns.Router
    _marks(lua, ns)
    lua.execute("AGPS_NS.Layers.version = AGPS_NS.Layers.version + 1")  # (none kept)
    redraws = []
    redraw = ns.GPS.Redraw
    R.WARM, R.SYNC_WALKS = True, False
    try:
        ns.GPS.Redraw = lambda *a: redraws.append(1)
        meanwhile = Lay.CityMarks(1, 1, True)  # (the last ones of this continent, or none, meanwhile)
        assert R.HasWork()
        lua.execute("""
          local R = AGPS_NS.Router
          for _ = 1, 200 do
            if not R.HasWork() then break end
            R.Pump(debugprofilestop() + 1, debugprofilestop)
          end
        """)
        assert not R.HasWork() and redraws == [1]
        kept = Lay.CityMarks(1, 1, True)
        assert any(True for _ in kept.values()) and not lua.eval("rawequal")(kept, meanwhile)
        assert lua.eval("rawequal")(kept, Lay.CityMarks(1, 1, True))
    finally:
        ns.GPS.Redraw = redraw
        R.WARM, R.SYNC_WALKS = False, True
