"""Issue #1080 (1.4.7): a player walking with the world map open at 1,181 yd (0.3 px a yard) had the whole map redrawn 5
times a second, each for half a pixel's move. Zoomed out, a move alone redraws once the player has gone GLIDE_MIN_PX
pixels on the map (the laid layers glide meanwhile), at least every GLIDE_MAX_HOLD for the directions' yards; zoomed in
(GLIDE_OUT_S pixels a yard or more), at the glide's rate as before. The world map's redraw notes in the debug log say why each one came."""

import pytest

from test_map_redraw import game  # noqa: F401
from test_world_map_host import wm  # noqa: F401


def _walk(lua, ns, zoom, seconds=5, speed=7.0):
    G, N, st = ns.GPS, ns.Nav, ns.settings.gps
    st.useWorldMap = True
    st.zoom = zoom
    G.ApplySettings()
    lua.globals().AzerothGPS_ToggleMap()
    assert G.WorldMapHosted()
    frame = lua.globals().AzerothGPSFrame
    lua.execute("AGPS_POS = { 2280.0, 290.0, 0 }")
    N.SetStops(lua.eval("{ { x = 2600.0, y = 293.0, cont = 0, name = 's' } }"), False, "red")
    for _ in range(150):  # (the route worked out and drawn, settled)
        lua.execute("AGPS_T = AGPS_T + 0.05")
        frame._scripts.OnUpdate(frame, 0.05)
        G.WorldMapTick()
    lua.execute("AGPS_UPD = { n = 0 } AGPS_UPD_REAL = AGPS_NS.GPS.Update\n"
                "AGPS_NS.GPS.Update = function(...) AGPS_UPD.n = AGPS_UPD.n + 1 return AGPS_UPD_REAL(...) end")
    try:
        for _ in range(int(seconds * 60)):
            lua.execute(f"AGPS_T = AGPS_T + 1/60; AGPS_POS[1] = AGPS_POS[1] + {speed}/60")
            frame._scripts.OnUpdate(frame, 1 / 60)
            G.WorldMapTick()
        return int(lua.eval("AGPS_UPD.n"))
    finally:
        lua.execute("AGPS_NS.GPS.Update = AGPS_UPD_REAL")
        lua.globals().AzerothGPS_ToggleMap()
        N.Clear()


def test_walking_with_the_world_map_zoomed_out_redraws_about_once_a_second(wm):  # noqa: F811
    lua, ns = wm
    n = _walk(lua, ns, 1181.1)
    assert 3 <= n <= 7, n  # (13 on 1.4.6 in this walk)


def test_riding_with_the_world_map_zoomed_out_still_redraws_as_it_goes(wm):  # noqa: F811
    lua, ns = wm
    n = _walk(lua, ns, 1181.1, speed=40.0)  # (a flight's speed: the glide's own limit, GLIDE_MAX_SHARE, still redraws)
    assert n >= 5, n


def test_the_world_maps_redraw_note_says_why(wm):  # noqa: F811
    lua, ns = wm
    G = ns.GPS
    kept = []
    lua.globals().AGPS_KEEP = kept
    lua.execute("""
      AGPS_DBG_WAS = AGPS_NS.Debug
      AGPS_NOTES = {}
      AGPS_NS.Debug = setmetatable({ Keep = function(what, f) AGPS_NOTES[#AGPS_NOTES + 1] = { what, f.why } end },
        { __index = AGPS_DBG_WAS })
    """)
    try:
        _walk(lua, ns, 1181.1, seconds=2)
        notes = [(str(n[1]), n[2]) for n in lua.eval("AGPS_NOTES").values()]
        redraws = [why for what, why in notes if what == "redraw in the world map"]
        assert redraws and all(w in ("forced", "overlay", "moved", "idle") for w in redraws), notes
        assert "moved" in redraws, notes
    finally:
        lua.execute("AGPS_NS.Debug = AGPS_DBG_WAS")
