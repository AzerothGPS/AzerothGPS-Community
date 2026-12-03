"""Issue #1048 (QA c116-rt-c: walking zoomed in on a long off-road leg from Brill's square, AzerothGPS's work over the
limit of 50 ms a second): what the route's upkeep on the minimap and the arrow does again at every step.

- The first part of the route as followed is a new trimmed copy every Nav.TRIM_MOVED_YD walked: its pieces' stretches
  in the other faction's guards' reach (Nav.HostileSpans, memoized per part) were sampled again for every piece near
  the player at each draw of the map and the minimap. Its pieces after the first are the whole part's own and are read
  from there (Nav.trimmedOf).
- The minimap's route looked at the route's pieces within its whole width round the player (four times what it shows)
  and sampled the guards along each before culling it.
- The arrow looked for the point it aims at along the path every frame (Turns.Target): now once the player has moved
  Arrow.TARGET_STILL_YD, or the path is new."""

import math

from test_avoided_zones import _as, _at
from test_map_redraw import game  # noqa: F401

HILLS = "{ { x = 2867, y = 792, cont = 0, name = 'Hills' } }"


def _count(lua, tbl, key):
    """Counts the calls of tbl[key] (its wrapper put back by the returned function)."""
    return lua.eval("""function(T, key)
      local c = { n = 0 }
      local f = T[key]
      T[key] = function(...) c.n = c.n + 1 return f(...) end
      return c, function() T[key] = f end
    end""")(tbl, key)


def test_walking_samples_the_guards_along_the_route_once_not_at_every_step(game):  # noqa: F811
    lua, ns = game
    N, G, R, st = ns.Nav, ns.GPS, ns.Router, ns.settings.gps
    lua.execute("AGPS_UFG = UnitFactionGroup AGPS_POS_WAS = AGPS_POS")
    saved, zoom = ns.CharDB().faction, st.zoom
    st.minimapRoute = True
    undo = None
    try:
        _as(lua, ns, "Alliance")  # (Brill's Horde guards all round)
        N.Clear()
        x, y = 2300.0, 300.0
        _at(lua, x, y, 0)
        lua.execute("AGPS_T = AGPS_T + 1")
        G.Follow()
        G.SetZoom(60)
        N.SetStops(lua.eval(HILLS), False, "red")
        for _ in range(3):
            lua.execute("AGPS_T = AGPS_T + 1")
            G.Update()
        r = N.route
        assert r and N.EnemySide()
        d = math.hypot(2867 - x, 792 - y)
        ux, uy = (2867 - x) / d, (792 - y) / d
        G.UpdateMinimapRoute(True)
        c, undo = _count(lua, R, "HostileAt")
        per_step, followed, same = [], 0, lua.eval("rawequal")
        for _ in range(20):  # (a step each TRIM_MOVED_YD and a bit: the first part trimmed each time)
            x, y = x + ux * 2.5, y + uy * 2.5
            _at(lua, x, y, 0)
            lua.execute("AGPS_T = AGPS_T + 0.4")
            n, was = c.n, N.route.fullFirst
            N.Route(x, y, 0)
            G.UpdateMinimapRoute(True)
            if same(N.route.fullFirst, was) and N.trimmedOf[N.route.parts[1]] is not None:
                followed += 1  # (the same route, followed: its first part trimmed again; a recalculation samples anew)
                per_step.append(c.n - n)
        assert followed >= 10, followed
        # (only the trimmed first piece is sampled again, a few samples: before, every piece near the player, each step)
        piece = R.HOSTILE_STEP
        assert max(per_step) <= math.ceil(60 / piece) + 2, per_step
        # (and the guards' stretches are the same as the whole part's)
        part, tr = N.route.parts[1], N.trimmedOf[N.route.parts[1]]
        assert tr is not None
        full, off = tr[1], tr[2]
        for i in range(2, len(part.kinds) + 1):
            a, b = N.HostileSpans(part, i), N.HostileSpans(full, i + off)
            assert (a and list(a.values())) == (b and list(b.values()))
    finally:
        if undo:
            undo()
        N.Clear()
        st.zoom = zoom
        ns.CharDB().faction = saved
        lua.execute("UnitFactionGroup = AGPS_UFG AGPS_POS = AGPS_POS_WAS AGPS_T = AGPS_T + 1")
        G.Follow()
        G.Update()


def test_the_minimap_route_looks_only_at_the_pieces_it_can_show(game):  # noqa: F811
    lua, ns = game
    N, G, st = ns.Nav, ns.GPS, ns.settings.gps
    lua.execute("AGPS_POS_WAS = AGPS_POS")
    st.minimapRoute = True
    undo = None
    try:
        N.Clear()
        _at(lua, 2300.0, 300.0, 0)
        lua.execute("AGPS_T = AGPS_T + 1")
        N.SetStops(lua.eval(HILLS), False, "red")
        for _ in range(3):
            lua.execute("AGPS_T = AGPS_T + 1")
            G.Update()
        yards = ns.Layers.MinimapYards()
        reach = yards * (math.sqrt(2) / 2 + 0.02)  # (the minimap square's corner: half its diagonal, and a little)
        seen = lua.eval("{}")
        lua.globals().AGPS_SEEN = seen
        orig = lua.eval("function(N) local f = N.HostileSpans N.HostileSpans = function(part, i) "
                        "local p = part.pts AGPS_SEEN[#AGPS_SEEN + 1] = { p[2 * i - 1], p[2 * i], p[2 * i + 1], p[2 * i + 2] } "
                        "return f(part, i) end return function() N.HostileSpans = f end end")
        undo = orig(N)
        G.UpdateMinimapRoute(True)
        assert G.minimapRoute.used > 0
        assert len(seen) > 0
        for i in range(1, len(seen) + 1):  # (every piece looked at reaches into the square round the player)
            x1, y1, x2, y2 = seen[i][1], seen[i][2], seen[i][3], seen[i][4]
            assert not (min(x1, x2) > 2300 + reach or max(x1, x2) < 2300 - reach
                        or min(y1, y2) > 300 + reach or max(y1, y2) < 300 - reach)
    finally:
        if undo:
            undo()
        N.Clear()
        lua.execute("AGPS_POS = AGPS_POS_WAS AGPS_T = AGPS_T + 1")
        G.Update()


def test_the_arrow_looks_for_its_aim_as_the_player_moves_not_every_frame(game):  # noqa: F811
    lua, ns = game
    N, G, T, A, st = ns.Nav, ns.GPS, ns.Turns, ns.Arrow, ns.settings.gps
    frame, arrow = lua.globals().AzerothGPSFrame, lua.globals().AzerothGPSArrow
    lua.execute("AGPS_POS_WAS = AGPS_POS AGPS_REAL_FACING, AGPS_FACING = GetPlayerFacing, 0 "
                "GetPlayerFacing = function() return AGPS_FACING end")
    fps, undo = 60, None
    try:
        N.Clear()
        x, y = 2300.0, 300.0
        _at(lua, x, y, 0)
        lua.execute("AGPS_T = AGPS_T + 1")
        N.SetStops(lua.eval(HILLS), False, "red")
        for _ in range(60):
            lua.execute(f"AGPS_T = AGPS_T + {1 / fps}")
            frame._scripts.OnUpdate(frame, 1 / fps)
            arrow._scripts.OnUpdate(arrow, 1 / fps)
        d = math.hypot(2867 - x, 792 - y)
        ux, uy = (2867 - x) / d, (792 - y) / d
        base = math.atan2(-uy, ux)
        c, undo = _count(lua, T, "Target")
        secs, speed = 5, 7
        for k in range(fps * secs):
            x, y = x + ux * speed / fps, y + uy * speed / fps
            lua.execute(f"AGPS_POS[1], AGPS_POS[2] = {x}, {y} AGPS_FACING = {base + 0.2 * math.sin(k / 9)} "
                        f"AGPS_T = AGPS_T + {1 / fps}")
            frame._scripts.OnUpdate(frame, 1 / fps)
            arrow._scripts.OnUpdate(arrow, 1 / fps)
        # (each TARGET_STILL_YD walked, and each new path, 4 a second: 300 before, one a frame)
        most = secs * (speed / A.TARGET_STILL_YD + 1 / 0.25) + 5
        assert 0 < c.n <= most, c.n
        assert c.n < fps * secs / 2
        # the aim is the one looked for from about here: within TARGET_STILL_YD of the player's spot
        tm = A.targetMemo
        assert math.hypot(tm.x - x, tm.y - y) < A.TARGET_STILL_YD + 1e-9
    finally:
        if undo:
            undo()
        N.Clear()
        lua.execute("GetPlayerFacing = AGPS_REAL_FACING AGPS_POS = AGPS_POS_WAS AGPS_T = AGPS_T + 1")
        G.Update()
