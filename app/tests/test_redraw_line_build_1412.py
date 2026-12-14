"""A long route's lines in view built for less each redraw while walking, drawn the same (1.4.12; the whole addon,
gameharness).

On foot along a 21 km route (Brill to Stormwind, flights and rides off), each redraw (5 a second) builds the lines of
the route's stretches near the view: for each, its floor's, its side's and its slope's look, the other faction's guards
and the swims (G.FloorFade, G.SideFade, G.SlopeColor, Nav.HostileSpans and SwimSpans), and its ends on the screen.
The followed first part (Nav trims it to the player every 2 yd) had each of those look up again, for every stretch,
which piece of the whole first part it was; now that's done once a redraw (G.TrimMap). And its ends on the screen took a
call to Geo.ScreenOffset and one to Geo.Rotate (a cosine and a sine) a point; now the turn's cosine and sine are worked
out once a redraw, the same numbers.

The redraws go by the slow client's instruction clock (test_frame_budget's _VM_CLOCK, VM_PER_MS), the same on every
machine and run: the route's stretches built (EachSegmentNear's callbacks, the GPS map's and the minimap's) took
2.0 ms a redraw on main, 1.6 ms here. The lines drawn are the same with G.trimMap off."""

import math

import pytest

from test_frame_budget import _VM_CLOCK, VM_HOOK, VM_PER_MS

STEP_S = 0.2  # (a redraw while walking: GPS.GLIDE_HZ, 5 a second)
WALK_YD = 1.4  # (yards a step: 7 yd/s)
STEPS = 80
CAP_MS = 1.85  # (the stretches built a redraw: main 2.0 ms, here 1.6)


@pytest.fixture(scope="module")
def walk():
    pytest.importorskip("lupa.lua51")
    from azerothgps.gameharness import start

    lua, ns = start()
    G, N = ns.GPS, ns.Nav
    N.FUN = False
    st = ns.settings.gps
    st.useFlights, st.avoidHighZones, st.avoidHostile = False, False, False
    for t in list((ns.Transports or lua.eval("{}")).values()):
        N.skipRides[N.RideKey(t)] = True
    lua.execute("AGPS_T = 1000")
    N.SetStops(lua.eval("{ { x = -8913, y = 554, cont = 0, name = 'Stormwind' } }"), False, "red")
    for _ in range(60):
        lua.execute("AGPS_T = AGPS_T + 3.5")
        G.Update()
    part = N.route.parts[1]
    pts = [(part.pts[i], part.pts[i + 1]) for i in range(1, len(part.pts), 2)]
    assert sum(math.dist(a, b) for a, b in zip(pts, pts[1:])) > 15000
    spots, cur, seg, left = [], pts[0], 0, 0.0
    while seg < len(pts) - 1 and len(spots) <= STEPS:
        while left > 0 and seg < len(pts) - 1:
            d = math.dist(cur, pts[seg + 1])
            if d <= left:
                cur, seg, left = pts[seg + 1], seg + 1, left - d
            else:
                f = left / d
                cur = (cur[0] + (pts[seg + 1][0] - cur[0]) * f, cur[1] + (pts[seg + 1][1] - cur[1]) * f)
                left = 0
        spots.append(cur)
        left += WALK_YD
    return lua, ns, spots[1:]


def _drawn(lua, G):
    pool, n = G.DrawnSegs()
    return [tuple(pool[k][j] if not lua.eval("type")(pool[k][j]) == "table" else tuple(pool[k][j].values())
                  for j in range(1, 14)) for k in range(1, n + 1)]


def test_walking_a_long_route_builds_its_lines_in_view_under_budget(walk):
    lua, ns, spots = walk
    G = ns.GPS
    lua.eval("""function(G)
        AGPS_CB, AGPS_CBN, AGPS_CB_WAS = 0, 0, G.EachSegmentNear
        G.EachSegmentNear = function(route, view, x, y, r, fn, ...)
          return AGPS_CB_WAS(route, view, x, y, r, function(...)
            local a = AGPS_VM
            fn(...)
            AGPS_CB, AGPS_CBN = AGPS_CB + (AGPS_VM - a), AGPS_CBN + 1
          end, ...)
        end
      end""")(G)
    undo = lua.eval(_VM_CLOCK)(VM_PER_MS, VM_HOOK)
    per = []
    try:
        for x, y in spots:
            lua.execute(f"AGPS_T = AGPS_T + {STEP_S}; AGPS_POS[1], AGPS_POS[2] = {x}, {y}")
            a = lua.eval("AGPS_CB")
            G.Update()
            per.append((lua.eval("AGPS_CB") - a) / VM_PER_MS)
    finally:
        undo()
        G.EachSegmentNear = lua.eval("AGPS_CB_WAS")
    mid = sorted(per)[len(per) // 2]
    print(f"{len(per)} redraws, {lua.eval('AGPS_CBN') / len(per):.0f} stretches a redraw: "
          f"built in {sum(per) / len(per):.2f} ms a redraw (median {mid:.2f})")
    assert sum(per) / len(per) < CAP_MS, f"{sum(per) / len(per):.2f} ms a redraw building the route's lines in view"


def test_the_lines_drawn_are_the_same_read_once_a_redraw(walk):
    lua, ns, spots = walk
    G = ns.GPS
    seen, trimmed = 0, 0
    G.lineKeep = False  # (each redraw drawn afresh, G.KeepRouteSet: the looks read each time)
    try:
        for x, y in spots[::6]:
            lua.execute(f"AGPS_T = AGPS_T + {STEP_S}; AGPS_POS[1], AGPS_POS[2] = {x}, {y}")
            G.trimMap = True
            G.Update()
            on = _drawn(lua, G)
            trimmed += G.TrimMap(ns.Nav.route) is not None  # (the followed first part, trimmed)
            G.trimMap = False
            lua.execute("AGPS_T = AGPS_T + 0.0001")
            G.Poke()
            G.Update()
            off = _drawn(lua, G)
            assert on == off
            seen += len(on)
    finally:
        G.trimMap, G.lineKeep = True, True
    assert seen > 100 and trimmed >= 5
