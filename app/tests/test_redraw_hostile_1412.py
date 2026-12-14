"""A long route's redraw asks the other faction's side once, not for every piece (1.4.12, a performance release: the
steady cost of a long route's redraw while walking, the map's full redraw G.GLIDE_HZ times a second).

Nav.HostileSpans (the route's stretches in the other faction's guards' reach, drawn red) is kept per piece, but it
asked Nav.EnemySide first on every call: the player's level, the elite settings, Router.EliteMin's levels and a new key
string. The map's redraw asked it for each piece near the view, again in Nav.EachRoutePiece for each red or swum piece,
and once more for a followed route's trimmed first part (its pieces read from the whole part's). Now the map's and the
minimap's route drawing work the side out once (Nav.DrawSide) and the pieces read it (Nav.SideNow).

Measured by the slow client's instruction clock (test_frame_budget's _VM_CLOCK, VM_PER_MS: the same on every machine
and run), walking a Horde player's route from Brill to Southshore (5.7 km) at a run, the map redrawn 5 times a second.
On main Nav.HostileSpans took 1.3 ms of each 7.2 ms redraw; now 0.3 of 6.5. The line drawn is the same: red through
Southshore's guards, the redraw's segments as before."""

import math

import pytest

from test_frame_budget import _VM_CLOCK, VM_HOOK, VM_PER_MS

BRILL = (2254.0, 293.0)
SOUTHSHORE = (-850.0, -530.0)
HZ = 5  # (G.GLIDE_HZ: the map's full redraws a second walking)
RUN = 7.0  # (yards a second)
REDRAWS = 60
HOSTILE_MS = 0.6  # (Nav.HostileSpans' share of a redraw, slow-client ms: 1.3 on main, 0.3 now)


@pytest.fixture(scope="module")
def game():
    pytest.importorskip("lupa.lua51")
    from azerothgps.gameharness import start

    lua, ns = start(pre='UnitFactionGroup = function() return "Horde", "Horde" end; AGPS_LEVEL = 30')
    ns.CharDB().faction = "Horde"
    ns.Nav.FUN = False
    lua.execute(f"AGPS_POS[1], AGPS_POS[2] = {BRILL[0]}, {BRILL[1]}; AGPS_T = 1000")
    ns.Nav.SetStops(lua.eval(f"{{ {{ x = {SOUTHSHORE[0]}, y = {SOUTHSHORE[1]}, cont = 0, name = 'Southshore' }} }}"),
                    False, "red")
    for _ in range(3):
        lua.execute("AGPS_T = AGPS_T + 0.2")
        ns.GPS.Update()
    r = ns.Nav.route
    assert r and r.parts and r.parts[1], "no route to Southshore"
    part = r.parts[1]
    pts = [(part.pts[i], part.pts[i + 1]) for i in range(1, len(part.pts), 2)]
    return lua, ns, pts


def _walk(pts, yards):
    """Points `yards` apart along the polyline `pts`."""
    out, cur, seg, left = [], pts[0], 0, 0.0
    while seg < len(pts) - 1:
        left += yards
        while left > 0 and seg < len(pts) - 1:
            d = math.dist(cur, pts[seg + 1])
            if d <= left:
                cur, seg, left = pts[seg + 1], seg + 1, left - d
            else:
                f = left / d
                cur = (cur[0] + (pts[seg + 1][0] - cur[0]) * f, cur[1] + (pts[seg + 1][1] - cur[1]) * f)
                left = 0
        out.append(cur)
    return out


def test_walking_a_long_route_the_red_pieces_cost_little_of_each_redraw(game):
    lua, ns, pts = game
    lua.execute("""
      AGPS_HS = 0
      local N = AGPS_NS.Nav
      local f = N.HostileSpans
      AGPS_HS_REAL = f
      N.HostileSpans = function(...)
        local a = AGPS_VM
        local v = f(...)
        AGPS_HS = AGPS_HS + (AGPS_VM - a)
        return v
      end""")
    undo = lua.eval(_VM_CLOCK)(VM_PER_MS, VM_HOOK)
    try:
        spots = _walk(pts, RUN / HZ)[:REDRAWS]
        total = []
        for x, y in spots:
            lua.execute(f"AGPS_T = AGPS_T + {1 / HZ}; AGPS_POS[1], AGPS_POS[2] = {x}, {y}")
            a = lua.eval("AGPS_VM")
            ns.GPS.Update()
            total.append((lua.eval("AGPS_VM") - a) / VM_PER_MS)
        hs = float(lua.eval("AGPS_HS")) / VM_PER_MS / len(spots)
    finally:
        undo()
        lua.execute("AGPS_NS.Nav.HostileSpans = AGPS_HS_REAL")
    steady = sorted(total)[len(total) // 2]
    print(f"Nav.HostileSpans {hs:.2f} ms a redraw; redraw median {steady:.2f} ms")
    assert hs < HOSTILE_MS, f"the red pieces took {hs:.2f} ms of each redraw (median redraw {steady:.2f} ms)"


def _segs(lua):
    return lua.eval("""(function()
      local pool, n = AGPS_NS.GPS.DrawnSegs()
      local out = {}
      for i = 1, n do
        local s = pool[i]
        local c = s[5]
        if type(c) == "table" then c = string.format("%.4f,%.4f,%.4f", c[1], c[2], c[3]) end
        out[i] = string.format("%.3f %.3f %.3f %.3f %s %s %s %s %s", s[1], s[2], s[3], s[4], tostring(c),
          tostring(s[6]), tostring(s[7]), tostring(s[9]), tostring(s[10]))
      end
      return table.concat(out, "\\n")
    end)()""")


def test_the_route_through_the_enemy_town_is_drawn_red_as_before(game):
    """At Southshore's edge: red pieces drawn, and the same segments with the side asked for every piece (main's way)."""
    lua, ns, pts = game
    N = ns.Nav
    near = _walk(pts, 5.0)
    x, y = next(p for p in near if math.dist(p, SOUTHSHORE) < 260)
    lua.execute(f"AGPS_T = AGPS_T + 0.2; AGPS_POS[1], AGPS_POS[2] = {x}, {y}")
    ns.GPS.Update()
    lua.execute("AGPS_T = AGPS_T + 0.2")
    ns.GPS.Update()
    now = _segs(lua)
    red = "%.4f,%.4f,%.4f" % tuple(N.HOSTILE_COLOR[k] for k in (1, 2, 3))
    assert red in now, "no red piece drawn at Southshore's edge"
    lua.execute("AGPS_DS = AGPS_NS.Nav.DrawSide; AGPS_NS.Nav.DrawSide = function() end")
    try:
        ns.GPS.Update()
        was = _segs(lua)
    finally:
        lua.execute("AGPS_NS.Nav.DrawSide = AGPS_DS")
    assert now == was


def test_the_side_kept_for_a_redraw_is_gone_the_next_frame(game):
    """(a redraw that failed after Nav.DrawSide(true): the side asked afresh in a later frame, never a stale one)"""
    lua, ns, _ = game
    N = ns.Nav
    N.DrawSide(True)
    assert N.SideNow() == N.EnemySide()
    lua.execute("AGPS_T = AGPS_T + 0.05")
    ns.CharDB().faction = "Alliance"
    try:
        assert N.SideNow() == N.EnemySide() and str(N.SideNow()).find("A") >= 0
    finally:
        ns.CharDB().faction = "Horde"
        N.DrawSide()
