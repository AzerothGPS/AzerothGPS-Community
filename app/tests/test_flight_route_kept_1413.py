"""On a flight the route is one route, not a new one every redraw; on landing the flight is gone at once (1.4.13).

Kooki3z 2026-12-15 on 1.4.13 (main 76d176e7), a flight Undercity -> Hammerfall with a 9.3k yd walk on to Dun Morogh:
the map's route flickered and its far end (the walk into Dun Morogh) was never drawn zoomed out, and after landing the
directions stayed on "Flying to Hammerfall, Arathi - lands in 0s" with AzerothGPS's work at 114 ms a second.

On a flight (and a boat, a zeppelin, the tram) Nav's RideOn made a new route table at every look (each redraw): the
map's kept lines (G.KeepRouteSet, keyed by the route) were thrown away every redraw and only G.ROUTE_LINES_MS of
stretches built again, nearest along the route first, so the far end never came; and each new route queued background
jobs of its own (the guard zones near it, "enemynear:<route>", first in the queue; the flight part's inside/outside
places, "inside-fade:<pts>"), hundreds over a flight. On landing the route's job was queued behind all of them, the
flight shown meanwhile (N.route still the flight's, and kept over a provisional answer by N.KeepOld).

Now the ride's route is kept and only its ride leg (the line from the player to the landing, its seconds) is made again,
the ride's own line asks no inside/outside places, and on landing the flight is dropped at once."""

import pytest

from test_flight_info_no_route import TARREN_MILL, UNDERCITY, _arrow_text, _board, _session, _tick

BRILL = (2270.0, 250.0)  # (on from Undercity's landing)

QUEUE = """function()
  local R = AGPS_NS.Router
  local i = 1
  while true do
    local n, v = debug.getupvalue(R.Pump, i)
    if not n then return nil end
    if n == 'walkJobs' then
      local out = {}
      for k, j in ipairs(v) do out[k] = tostring(j.key) end
      return out
    end
    i = i + 1
  end
end"""


def _queued(lua, prefix):
    keys = lua.eval(QUEUE)()
    return [k for k in keys.values() if k.startswith(prefix)]


def _flying():
    lua, ns, masters = _session("Horde", [TARREN_MILL, UNDERCITY])
    x, y = _board(lua, ns, masters, TARREN_MILL, 2, BRILL, learned=(TARREN_MILL, UNDERCITY, 120))
    _tick(lua, ns, 6)  # (the way on from the landing worked out: the tests' at once)
    R = ns.Router
    R.WARM, R.SYNC_WALKS = True, False  # (the game's way: background jobs queued, not run in the frame)
    return lua, ns, masters, x, y


def _fly_ticks(lua, ns, masters, x, y, n, frac=0.02):
    _, ux, uy = masters[UNDERCITY]
    routes, keeps, secs = [], [], []
    for _ in range(n):
        x += (ux - x) * frac
        y += (uy - y) * frac
        lua.execute(f"AGPS_POS = {{ {x}, {y}, 0 }}")
        _tick(lua, ns, 1, 0.25)
        routes.append(ns.Nav.route)
        secs.append(ns.Nav.route.flying.seconds if ns.Nav.route and ns.Nav.route.flying else None)
        keeps.append(lua.eval("tostring")(ns.GPS.routeKeep) if ns.GPS.routeKeep is not None else None)
    return x, y, routes, keeps, secs


def test_a_flight_is_one_route_its_map_lines_kept_and_no_jobs_pile_up():
    pytest.importorskip("lupa.lua51")
    lua, ns, masters, x, y = _flying()
    G = ns.GPS
    G.SetZoom(ns.settings.gps.zoom * 4)  # (wide: the walk on from the landing in view, as in the video)
    try:
        enemy0, fade0 = len(_queued(lua, "enemynear:")), len(_queued(lua, "inside-fade:"))
        kept0 = G.keptStretches
        x, y, routes, keeps, secs = _fly_ticks(lua, ns, masters, x, y, 6)  # (1.5 s: inside KEEP_ROUTE_LINES_SECS)
        assert all(r is not None and r.flying is not None for r in routes), "not flying"
        # (the ride leg counts down on the one route)
        ids = {lua.eval("tostring")(r) for r in routes}  # (the Lua tables', not the wrappers')
        assert len(ids) == 1, f"{len(ids)} routes in 6 looks on one flight"
        assert secs[-1] < secs[0], secs
        # (the map's kept lines kept from redraw to redraw, not thrown away with a new route each time)
        assert len({k for k in keeps if k is not None}) == 1, "the map's kept lines started afresh every redraw"
        assert G.keptStretches > kept0
        x, y, _, _, _ = _fly_ticks(lua, ns, masters, x, y, 40)
        # (no background job of its own for every look of the flight's route)
        # (the walk on's parts' inside/outside places once each; none for the ride leg, made again at every look)
        enemy, fade = len(_queued(lua, "enemynear:")) - enemy0, len(_queued(lua, "inside-fade:")) - fade0
        walk_parts = len(ns.Nav.route.parts) - 1
        assert enemy <= 1 and fade <= walk_parts, \
            f"{enemy} enemynear and {fade} inside-fade jobs queued over a flight ({walk_parts} parts on from the landing)"
    finally:
        G.SetZoom(ns.settings.gps.zoom / 4)


def test_on_landing_the_flight_is_gone_at_once():
    pytest.importorskip("lupa.lua51")
    lua, ns, masters, x, y = _flying()
    x, y, _, _, _ = _fly_ticks(lua, ns, masters, x, y, 30, frac=0.2)
    assert ns.Nav.route.flying is not None
    _, ux, uy = masters[UNDERCITY]
    lua.execute(f"UnitOnTaxi = function() return false end; AGPS_POS = {{ {ux}, {uy}, 0 }}")
    _tick(lua, ns, 2)
    r = ns.Nav.route
    assert r is None or r.flying is None, "landed: the flight still the route shown"
    status = ns.Nav.Status(ux, uy, 0) or ""
    assert "Flying to" not in status and "lands in" not in status, status
    if lua.globals().AzerothGPSDirections._alpha != 0:
        text = _arrow_text(lua)
        assert "Flying to" not in text and "lands in" not in text, text
    # (and the way on from the landing comes as ever)
    R = ns.Router
    R.WARM, R.SYNC_WALKS = False, True
    _tick(lua, ns, 4)
    r = ns.Nav.route
    assert r is not None and r.flying is None and not r.pending
    assert lua.globals().AzerothGPSDirections._alpha != 0
    assert "Flying to" not in _arrow_text(lua)
