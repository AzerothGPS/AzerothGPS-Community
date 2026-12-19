"""Off the route a little, the plan kept (1.4.3, Kooki3z: "in 1.4.3 id like to try to reduce what is recalculated when
a player doesnt follow the route exactly. Simply going around a building on the other side than the route suggests can
trigger a reroute of the entire route to take 10s of seconds before directions come back").

Nav's Rejoin, in steps: a short way back onto the walk ahead (its rides, teleports and later stops kept), else that walk
again from the player to its end, else the whole trip as before. The way back on has a walk's own costs (the roads or
shortcuts slider among them) and never sends the player back the way they came ("rejoin should follow road preference
rules so a rejoin cant tell a player to backtrack"). Meanwhile the directions stay: the route shown, never the stand-in.

The trips run as the game runs them: frames, the background's slices (GPS.PumpSearches) by a Lua instruction clock
(VM_PER_MS, the reference dev PC's route work, as the cave sweep's), city and world routing on."""

from __future__ import annotations

import math

import pytest

pytest.importorskip("lupa.lua51")

VM_PER_MS, VM_HOOK = 120000, 1000
FPS = 30.0
WALK = 7.0  # (yd a second, on foot)
SETTLE_S = 2.0  # (off the route found, the route from where the player went within this much of the game's time)

ORGRIMMAR = dict(side="Horde", level=24, cont=1, a=(1630.0, -4380.0), b=(271.0, -4650.0))  # (Valley of Strength to Razor Hill)
STORMWIND = dict(side="Alliance", level=30, cont=0, a=(-8830.0, 640.0), b=(-9250.0, -2150.0), fly=True)  # (to Lakeshire)
DUROTAR = dict(side="Horde", level=30, cont=1, a=(271.0, -4650.0), b=(-441.0, -2596.0), fly=True)  # (Razor Hill to the Crossroads)
CAVE = dict(side="Horde", level=60, cont=1, a=(-817.9, -1862.7), b=(-666.9, -2226.7), z=-5.0)  # (into the Wailing Caverns)


class Trip:
    """A trip set and settled at `a`, the player walked along it as the game runs it."""

    def __init__(self, sc):
        from azerothgps.gameharness import start
        from azerothgps import tripsweep as ts

        self.sc = sc
        lua, ns = start()
        self.lua, self.ns = lua, ns
        R, N, WG, CG = ns.Router, ns.Nav, ns.WorldGrid, ns.CityGrid
        N.FUN = False
        st = ns.settings.gps
        st.worldGrid, st.cityGrid = True, True
        WG.Set(True)
        CG.Set(True)
        lua.execute(f"AGPS_LEVEL = {sc['level']}; UnitFactionGroup = function() return '{sc['side']}', '{sc['side']}' end; "
                    "IsPlayerSpell = function() return false end; IsIndoors = function() return AGPS_INDOORS end; "
                    "AGPS_INDOORS = false")
        ns.CharDB().faction = sc["side"]
        ns.FallSpells.Refresh()
        if sc.get("fly"):
            fac = "H" if sc["side"] == "Horde" else "A"
            known = {1415: ts._masters(ns, 0, fac), 1414: ts._masters(ns, 1, fac)}
            ns.CharDB().taxiNodes = lua.eval("{ " + ", ".join(
                f"[{m}] = {{ nodes = {{ " + "".join(f"{{ nodeID = {n}, known = true }}, " for n in ids) + "} }"
                for m, ids in known.items()) + " }")
            ns.Teleports.Changed()
            N.FlightsChanged()
        cont, a = sc["cont"], sc["a"]
        lua.execute(f"AGPS_POS = {{ {a[0]}, {a[1]}, {cont} }}; AGPS_T = 900")
        R.WARM, R.SYNC_WALKS = True, False
        N.TRIP_RECHECK = False  # (the timed whole-trip re-check: its plans aren't the stray's; test_trip_recheck.py)
        # (a stray just past the edge kept a moment first, 1.4.17's Nav.OffGrace: off here, these strays' own way back on
        # at once; the grace's own walk is test_steady_reroute_1417.py's)
        N.OFF_GRACE_SECONDS = 0
        real = lua.eval("function() return os.clock() * 1000 end")
        R.WarmUp(cont, a[0], a[1])
        while R.HasWork():
            R.Pump(real() + 50, real)
        lua.execute(f"""
          AGPS_VM = 0
          local every, per_ms = {VM_HOOK}, {VM_PER_MS}
          local sethook, create = debug.sethook, coroutine.create
          local function count() AGPS_VM = AGPS_VM + every end
          sethook(count, "", every)
          coroutine.create = function(f) local co = create(f) sethook(co, count, "", every) return co end
          debugprofilestop = function() return AGPS_T * 1000 + AGPS_VM / per_ms end
          AGPS_COMPUTES, AGPS_ASKS = 0, 0
          local R = AGPS_NS.Router
          local bg = R.Background
          R.Background = function(key, fn, done, first, ...)
            -- (a reroute off the route: the whole trip's, first in the queue, or a way back on)
            local k = tostring(key)
            if (first and k:find("^route:")) or k:find("^rejoin:") then AGPS_ASKS = AGPS_ASKS + 1 end
            return bg(key, fn, done, first, ...)
          end
          local N = AGPS_NS.Nav
          local plan = N.Plan
          N.Plan = function(...) AGPS_COMPUTES = AGPS_COMPUTES + 1 return plan(...) end
        """)
        self.t = 1000.0
        self.pos = list(a)
        self.indoors = False
        b = sc["b"]
        stop = f"{{ {{ x = {b[0]}, y = {b[1]}, cont = {cont}, name = 'stop'" + (
            f", z = {sc['z']}" if sc.get("z") is not None else "") + " } }"
        lua.execute(f"AGPS_T = {self.t}")
        N.SetStops(lua.eval(stop), False, "red")
        for _ in range(int(240 * FPS)):
            self.frame()
            if N.route and not N.route.pending and not R.HasWork():
                break
        self.r0 = N.route
        assert self.r0 and self.r0.fullFirst and not self.r0.pending, "no settled route with a walk first"
        full = self.r0.fullFirst
        pts = [full.pts[i] for i in range(1, len(full.pts) + 1)]
        self.path = list(zip(pts[0::2], pts[1::2]))
        self.cum = [0.0]
        for (ax, ay), (bx, by) in zip(self.path, self.path[1:]):
            self.cum.append(self.cum[-1] + math.hypot(bx - ax, by - ay))
        fz = [full.fz[i] if full.fz and full.fz[i] else None for i in range(1, len(self.path) + 1)]
        ground = [WG.GroundZ(cont, x, y) for (x, y) in self.path]
        self.under = [bool(z is not None and g is not None and z < g - 5) for z, g in zip(fz, ground)]

    def stop(self):
        self.lua.execute("debug.sethook()")
        self.ns.Router.WARM, self.ns.Router.SYNC_WALKS = False, True

    def frame(self):
        lua, N, G = self.lua, self.ns.Nav, self.ns.GPS
        self.t += 1 / FPS
        lua.execute(f"AGPS_T = {self.t}; AGPS_INDOORS = {'true' if self.indoors else 'false'}; "
                    f"AGPS_POS[1], AGPS_POS[2] = {self.pos[0]}, {self.pos[1]}")
        N.Status(self.pos[0], self.pos[1], self.sc["cont"])
        # (what the arrow shows: its text after Nav.Status, before the frame's background slice, whose finished search
        # may drop the route (Nav.Invalidate) till the next Status puts the one kept back. The route held while it's
        # worked out again counts, 1.4.17's Nav.Shown: drawn and followed meanwhile)
        r = N.Shown(N.route, self.pos[0], self.pos[1], self.sc["cont"])
        self.shown = not (r is None or N.StandInShown() or (N.warming and N.holding is None))
        G.PumpSearches()

    def at(self, s):
        """The point `s` yards along the settled walk, its direction, and whether it's under the ground there."""
        path, cum = self.path, self.cum
        for i in range(len(path) - 1):
            if cum[i + 1] >= s:
                L = max(cum[i + 1] - cum[i], 1e-9)
                f = (s - cum[i]) / L
                (ax, ay), (bx, by) = path[i], path[i + 1]
                return ax + (bx - ax) * f, ay + (by - ay) * f, (bx - ax) / L, (by - ay) / L, self.under[i] and self.under[i + 1]
        (ax, ay), (bx, by) = path[-2], path[-1]
        L = max(math.hypot(bx - ax, by - ay), 1e-9)
        return bx, by, (bx - ax) / L, (by - ay) / L, self.under[-1]

    def walk_to(self, s1):
        s = 0.0
        while s < s1:
            s = min(s1, s + WALK / FPS)
            x, y, _, _, u = self.at(s)
            self.pos[:] = [x, y]
            self.indoors = u
            self.frame()

    def detour(self, s1, length, off, side):
        """A way off the walk from `s1` yards along it and back onto it `length` yards on, the other side of what's beside
        it: out to `off` yd beside it (`side` +1 left, -1 right) over a third, along, back over the last third, at
        walking speed."""
        out = []
        n = max(2, int(length / (WALK / FPS)))
        for k in range(1, n + 1):
            u = k / n
            x, y, dx, dy, under = self.at(s1 + length * u)
            o = off * side * min(1.0, 3 * u, 3 * (1 - u))
            out.append((x - dy * o, y + dx * o, under))
        return out

    def off_walk(self, x, y):
        best = 1e18
        for (ax, ay), (bx, by) in zip(self.path, self.path[1:]):
            vx, vy = bx - ax, by - ay
            L2 = vx * vx + vy * vy
            t = max(0.0, min(1.0, ((x - ax) * vx + (y - ay) * vy) / L2)) if L2 > 0 else 0.0
            best = min(best, (ax + vx * t - x) ** 2 + (ay + vy * t - y) ** 2)
        return math.sqrt(best)

    def along(self, x, y, s_min=0.0):
        """How far along the settled walk the point nearest (x, y) is, from `s_min` on; and how far from it."""
        best, at = 1e18, None
        for i, ((ax, ay), (bx, by)) in enumerate(zip(self.path, self.path[1:])):
            if self.cum[i + 1] < s_min:
                continue
            vx, vy = bx - ax, by - ay
            L2 = vx * vx + vy * vy
            t = max(0.0, min(1.0, ((x - ax) * vx + (y - ay) * vy) / L2)) if L2 > 0 else 0.0
            d = (ax + vx * t - x) ** 2 + (ay + vy * t - y) ** 2
            if d < best:
                best, at = d, max(s_min, self.cum[i] + (self.cum[i + 1] - self.cum[i]) * t)
        return at, math.sqrt(best)

    def stray(self, pts, linger_s=20.0):
        """Walk `pts`, then stand at the last: each frame's directions (shown or not), when the route was asked for again
        off the walk and when it came back from where the player is, the Lua instructions between, and each way back
        on put in (its points and where the player was going)."""
        lua, ns = self.lua, self.ns
        N, R = ns.Nav, ns.Router

        def count():
            return int(lua.globals().AGPS_ASKS)
        c0 = count()
        res = dict(blank=0, frames=0, asked=None, back=None, instr=None, rejoins=[], computes=0)
        vm_ask = None
        prev = (self.pos[0], self.pos[1])
        last_heading = None
        lua.execute("AGPS_COMPUTES = 0")
        walked = pts + [pts[-1]] * int(FPS * linger_s)
        for k, (x, y, under) in enumerate(walked):
            heading = (x - prev[0], y - prev[1])
            if math.hypot(*heading) > 0.01:
                last_heading = heading
            prev = (x, y)
            self.pos[:] = [x, y]
            self.indoors = under
            before = N.route
            vm = lua.globals().AGPS_VM
            self.frame()
            res["frames"] += 1
            r = N.route
            if not self.shown:
                res["blank"] += 1
            if res["asked"] is None and (N.Rerouting() or count() > c0):
                res["asked"], vm_ask = k, vm
            if r is not None and r is not before and r.rejoined == "rejoin":
                rp = [r.pts[i] for i in range(1, len(r.pts) + 1)]
                res["rejoins"].append(dict(pts=list(zip(rp[0::2], rp[1::2])), at=(x, y),
                                           heading=last_heading if k else None, consumed=float(before.consumed or 0)
                                           if before is not None else 0.0))
            if res["back"] is None and res["asked"] is not None and r is not None and not r.pending \
                    and not N.Rerouting() and self.off_walk(x, y) > 3 and math.hypot(r.pts[1] - x, r.pts[2] - y) <= 8:
                res["back"] = k
                res["instr"] = lua.globals().AGPS_VM - vm_ask
                res["computes_back"] = int(lua.globals().AGPS_COMPUTES)  # (plans till then: the stray's own)
            # (and no check of a way back on still to come, Nav.RejoinCheckDue: asked once it has stood a moment)
            if k >= len(pts) and not R.HasWork() and r is not None and not r.pending and N.rejoinCheckDue is None:
                break
        res["computes"] = int(lua.globals().AGPS_COMPUTES)
        s = N.stats
        res.update(rejoined=int(s.rejoins or 0) if s else 0, legs=int(s.legReplans or 0) if s else 0,
                   full=int(s.fullReplans or 0) if s else 0)
        res["settle_s"] = None if res["back"] is None else (res["back"] - res["asked"]) / FPS
        return res


def later_of(r):
    """What a route has after its walk from the player: its other parts (as objects), legs, and later stretches."""
    parts = [r.parts[i] for i in range(2, len(r.parts) + 1)]
    legs = [r.legs[i] for i in range(2, len(r.legs) + 1)]
    stretches = [r.stretches[i] for i in range(2, len(r.stretches) + 1)] if r.stretches else []
    return parts, legs, stretches


def assert_ahead(trip, rj):
    """A way back on joins the walk ahead of how far along it the player had got, and its first yards never turn back
    toward where they left it against the way they were going."""
    pts = rj["pts"]
    # (where it meets the settled walk: its first point within a yard of it, past the stray's own start)
    s_left = rj["consumed"]
    lx, ly, _, _, _ = trip.at(s_left)
    px, py = pts[0]
    s_near, _ = trip.along(px, py, s_left)
    joined = None
    for x, y in pts[1:]:
        s, d = trip.along(x, y, s_left)
        if d <= 1.0:
            joined = s
            break
    assert joined is not None and joined >= s_near - 1, (joined, s_near)
    h = rj["heading"]
    if h:
        walked, q = 0.0, None
        for (ax, ay), (bx, by) in zip(pts, pts[1:]):
            seg = math.hypot(bx - ax, by - ay)
            if walked + seg >= 10:
                f = (10 - walked) / seg
                q = (ax + (bx - ax) * f, ay + (by - ay) * f)
                break
            walked += seg
        if q:
            v = (q[0] - px, q[1] - py)
            cos = (v[0] * h[0] + v[1] * h[1]) / (math.hypot(*v) * math.hypot(*h))
            back = cos < -0.5 and math.hypot(q[0] - lx, q[1] - ly) < math.hypot(px - lx, py - ly)
            assert not back, f"turned back: cos {cos:.2f} toward where they left"


# (the capitals' city grids, round what's beside the walk on both sides; and the open world's, a road with a flight on
# after it)
@pytest.mark.parametrize("where, s1, length, off", [("orgrimmar", 40, 50, 14), ("stormwind", 40, 50, 14),
                                                     ("durotar", 60, 80, 45)])
@pytest.mark.parametrize("side", [1, -1])
def test_a_small_stray_rejoins_ahead_with_the_plan_kept_and_directions_every_frame(where, s1, length, off, side):
    trip = Trip({"orgrimmar": ORGRIMMAR, "stormwind": STORMWIND, "durotar": DUROTAR}[where])
    N = trip.ns.Nav
    try:
        trip.walk_to(s1)
        before = N.route
        parts, legs, stretches = later_of(before)
        res = trip.stray(trip.detour(s1, length, off, side))
        print(where, side, {k: v for k, v in res.items() if k != "rejoins"})
        assert res["asked"] is not None, "never off the route"
        assert res["full"] == 0, f"the whole trip worked out again ({N.rejoinWhy})"
        assert res["rejoined"] + res["legs"] > 0
        assert res["blank"] == 0, f"{res['blank']} frames with no directions"
        assert res["computes_back"] == 0  # (no plan: no ride, teleport or stop weighed again)
        assert res["settle_s"] is not None and res["settle_s"] <= SETTLE_S, res
        for rj in res["rejoins"]:
            assert_ahead(trip, rj)
        # (the later legs, rides and stops as they were: the same objects)
        p2, l2, s2 = later_of(N.route)
        same = trip.lua.eval("rawequal")
        assert len(p2) == len(parts) and all(same(a, b) for a, b in zip(p2, parts))
        assert len(l2) == len(legs) and all(same(a, b) for a, b in zip(l2, legs))
        assert len(s2) == len(stretches) and all(same(a, b) for a, b in zip(s2, stretches))
    finally:
        trip.stop()


# (Kooki3z's "10s of seconds": round a building in the open with the whole trip worked out again, its walk a grid search
# queued at 1 ms a frame and the route shown in the meantime the stand-in, "Working out the route...")
def test_the_stray_settles_far_sooner_than_working_the_whole_trip_out_again():
    out = {}
    for first in (False, True):
        trip = Trip(DUROTAR)
        trip.ns.Nav.REJOIN_FIRST = first
        try:
            trip.walk_to(60)
            out[first] = trip.stray(trip.detour(60, 80, 45, 1))
        finally:
            trip.stop()
    old, new = out[False], out[True]
    print("whole trip", {k: v for k, v in old.items() if k != "rejoins"})
    print("rejoin", {k: v for k, v in new.items() if k != "rejoins"})
    assert new["blank"] == 0 and new["full"] == 0
    assert new["settle_s"] is not None and new["settle_s"] <= SETTLE_S
    assert new["instr"] < old["instr"] if old["instr"] else True
    assert old["computes_back"] > 0 and new["computes_back"] == 0


def test_a_stray_in_a_cave_keeps_the_trip_and_its_directions():
    trip = Trip(CAVE)
    N = trip.ns.Nav
    try:
        total = trip.cum[-1]
        s1 = max(10.0, total - 70)
        assert trip.at(s1)[4], "not under the ground there"
        trip.walk_to(s1)
        res = trip.stray(trip.detour(s1, 40, 10, 1))
        print({k: v for k, v in res.items() if k != "rejoins"})
        assert res["blank"] == 0, f"{res['blank']} frames with no directions"
        assert res["full"] == 0, N.rejoinWhy
    finally:
        trip.stop()


# (far off, heading elsewhere: the whole trip again, its rides weighed from where the player went)
def test_a_big_stray_works_the_whole_trip_out_again():
    trip = Trip(DUROTAR)
    N = trip.ns.Nav
    try:
        trip.walk_to(60)
        x, y, dx, dy, _ = trip.at(60)
        pts = []
        for k in range(1, int(450 / (WALK / FPS))):  # (straight out from the walk, 450 yd)
            o = k * WALK / FPS
            pts.append((x - dy * o, y + dx * o, False))
        res = trip.stray(pts, linger_s=30)
        print({k: v for k, v in res.items() if k != "rejoins"})
        # (the whole trip again from where the player went, its rides weighed again: escalated to, the background's after
        # a way back on taken (Nav.CheckRejoin), or the route kept up as they stand there; not left a way back on)
        print("shown", N.route.rejoined, N.stats.rejoinSwaps)
        assert res["full"] + int(N.stats.rejoinSwaps or 0) > 0 or not N.route.rejoined
        assert res["computes"] > 0
    finally:
        trip.stop()


# A way back on is the walk the trip itself would take there: a stop set there has the same walk (its length and its
# cost as planning weighs it), at the slider's default 0 and at its +10.
@pytest.mark.parametrize("tolerance", [0, 10])
def test_the_way_back_on_costs_as_the_trips_own_walk(tolerance):
    from azerothgps.gameharness import start

    lua, ns = start()
    N, R, WG, CG = ns.Nav, ns.Router, ns.WorldGrid, ns.CityGrid
    N.FUN = False
    st = ns.settings.gps
    st.worldGrid, st.cityGrid, st.roadTolerance = True, True, tolerance
    WG.Set(True)
    CG.Set(True)
    lua.execute("AGPS_LEVEL = 30; UnitFactionGroup = function() return 'Horde', 'Horde' end")
    ns.CharDB().faction = "Horde"
    # (beside the Razor Hill road, to a spot on it ahead)
    px, py, tx, ty = 330.0, -4700.0, 120.0, -4740.0
    lua.execute(f"AGPS_POS = {{ {px}, {py}, 1 }}")
    N.SetStops(lua.eval(f"{{ {{ x = {tx}, y = {ty}, cont = 1, name = 'stop' }} }}"), False, "red")
    r = N.Route(px, py, 1)
    assert r and r.fullFirst and not r.pending
    full = r.fullFirst
    trip_pts = [full.pts[i] for i in range(1, len(full.pts) + 1)]
    WG.Reset()  # (searched again, not the trip's walk remembered)
    lw = N.RejoinWalk(N.RejoinOpts(1, px, py, False, 1), 1, px, py, tx, ty, N.StopZ(N.dest), None)
    assert lw
    rj_pts = [lw.pts[i] for i in range(1, len(lw.pts) + 1)]
    walk = N.Speeds()[1]
    w_trip = N.WeighedWalk(1, full.pts, walk)
    w_rj = N.WeighedWalk(1, lw.pts, walk)
    assert abs(lw.length - r.legs[1].yards) < 0.5, (lw.length, r.legs[1].yards)
    assert abs(w_trip - w_rj) <= 1e-6 * w_trip, (w_trip, w_rj)
    assert trip_pts == rj_pts


# The only ways back on head back the way the player came (round the building's near end, behind them): none taken,
# the walk worked out again from where they are instead. (The grid's answers made so: each way back on turns back toward
# where they left the walk and meets it behind them)
def test_a_stray_whose_only_way_back_on_is_behind_replans_its_walk():
    trip = Trip(DUROTAR)
    lua, ns = trip.lua, trip.ns
    N = ns.Nav
    try:
        trip.walk_to(60)
        old = N.route
        x, y, dx, dy, _ = trip.at(60)
        lx, ly = x, y
        # (the player 20 yd beside the walk a little on, going on along it)
        px, py = x + dx * 15 - dy * 20, y + dy * 15 + dx * 20
        N.trail = lua.eval(f"{{ cont = 1, {{ {px - dx * 12}, {py - dy * 12} }} }}")
        lua.execute(f"""
          local R = AGPS_NS.Router
          AGPS_REAL_ROUTE = R.Route
          AGPS_ASKED = {{ back = 0, walk = 0 }}
          R.Route = function(cont, sx, sy, tx, ty, o)
            if o and o.crossCap then
              -- (back toward where they left the walk, onto it there, then along it to the join)
              AGPS_ASKED.back = AGPS_ASKED.back + 1
              local r = AGPS_REAL_ROUTE(cont, sx, sy, tx, ty, o)
              return {{ pts = {{ sx, sy, {lx}, {ly}, tx, ty }}, kinds = {{ 1, 1 }}, length = r and r.length or 60, road = 0 }}
            end
            AGPS_ASKED.walk = AGPS_ASKED.walk + 1
            return AGPS_REAL_ROUTE(cont, sx, sy, tx, ty, o)
          end
        """)
        R = ns.Router
        R.SYNC_WALKS = True
        try:
            rj, why = N.Rejoin(old, px, py, 1, False)
        finally:
            R.SYNC_WALKS = False
            lua.execute("AGPS_NS.Router.Route = AGPS_REAL_ROUTE")
        asked = lua.eval("AGPS_ASKED")
        # (each join further on tried: the diagonal one, 1.25 x the 20 yd off, then 20, 40 and 80 yd on)
        assert int(asked.back) == N.REJOIN_TRIES + 1
        assert why == "leg" and rj and rj.rejoined == "leg", N.rejoinWhy
        assert int(asked.walk) == 1
        assert math.hypot(rj.pts[1] - px, rj.pts[2] - py) < 1
    finally:
        trip.stop()


# (the player off the city grid's floors, the Valley of Heroes spot of the 1.4.3 hearthstone fix: no floor of the grid
# under them. Nothing breaks: the route from them, or the trip as before, the directions kept meanwhile)
def test_a_stray_onto_a_spot_with_no_city_grid_floor_keeps_the_directions():
    trip = Trip(ORGRIMMAR)
    N = trip.ns.Nav
    try:
        trip.walk_to(40)
        x, y, dx, dy, _ = trip.at(40)
        pts = []
        for k in range(1, 60):  # (straight off the walk into whatever's beside it, no snapping)
            o = k * WALK / FPS
            pts.append((x - dy * o + dx * k * 0.05, y + dx * o + dy * k * 0.05, False))
        res = trip.stray(pts)
        print({k: v for k, v in res.items() if k != "rejoins"})
        assert res["blank"] == 0
        assert N.route is not None
    finally:
        trip.stop()


# (with 1.4.3's floor commit, Nav.HoldWay: where floors stack the way is kept and every recalculation starts on its
# floor) A way back on from a committed stretch starts on the committed floor, and is the same way on: the commit
# carried onto it, never held off as "another way"
def test_a_way_back_on_from_a_committed_stretch_starts_on_its_floor_and_keeps_the_commit():
    trip = Trip(DUROTAR)
    lua, ns = trip.lua, trip.ns
    N, R = ns.Nav, ns.Router
    try:
        trip.walk_to(60)
        old = N.route
        full = old.fullFirst
        z = N.FC.WayZ(full, 1, 0) or 20.0
        x, y, dx, dy, _ = trip.at(60)
        px, py = x + dx * 10 - dy * 20, y + dy * 10 + dx * 20
        N.trail = lua.eval(f"{{ cont = 1, {{ {px - dx * 12}, {py - dy * 12} }} }}")
        cm = lua.eval("function(full, r, z) return { full = full, route = r, cum = r.cum, version = r.version, z = z, "
                      "x = 0, y = 0, at = 0 } end")(full, old, z)
        N.FC.commit = cm
        assert N.RejoinFloor(cm, old) == z
        lua.execute("""
          local R = AGPS_NS.Router
          AGPS_REAL_ROUTE, AGPS_STARTS = R.Route, {}
          R.Route = function(cont, sx, sy, tx, ty, o)
            AGPS_STARTS[#AGPS_STARTS + 1] = { z = o and o.z, commit = o and o.floorCommit }
            return AGPS_REAL_ROUTE(cont, sx, sy, tx, ty, o)
          end
        """)
        R.SYNC_WALKS = True
        try:
            rj, why = N.Rejoin(old, px, py, 1, False, N.RejoinFloor(cm, old))
        finally:
            R.SYNC_WALKS = False
            lua.execute("AGPS_NS.Router.Route = AGPS_REAL_ROUTE")
        starts = list(lua.eval("AGPS_STARTS").values())
        assert rj and starts, N.rejoinWhy
        assert all(s.z == z and s.commit for s in starts)
        N.CarryCommit(old, rj)
        same = lua.eval("rawequal")
        assert same(N.FC.commit, cm) and same(cm.full, rj.fullFirst)
        assert N.HoldWay(old, rj, px, py) is None  # (not held off)
    finally:
        trip.ns.Nav.FC.commit = None
        trip.stop()


# After a way back on, the whole trip worked out again in the background (Kooki3z: a rejoin can come out up to ~3%
# longer: "recalculate in the background"), taken only when clearly better (Nav.RejoinBetter: 5% or 20 s of the trip,
# or the walk from the player 10 yd and 5% shorter, its rides the same), from where the player is, never through a
# committed stack of floors another way. The ways back on here are made longer than the grid's (on `bulge` yd past
# their join and back, the Router's answers made so): the background's own is the trip's real one.
BULGE_LUA = """function(bulge)
  local R = AGPS_NS.Router
  AGPS_REAL_ROUTE = AGPS_REAL_ROUTE or R.Route
  R.Route = function(cont, sx, sy, tx, ty, o)
    local r = AGPS_REAL_ROUTE(cont, sx, sy, tx, ty, o)
    if not (o and o.crossCap and r and r.pts and #r.pts >= 4) or r.pending then return r end
    -- (on past its end, along its last piece, and back to it)
    local n = #r.pts
    local ax, ay, bx, by = r.pts[n - 3], r.pts[n - 2], r.pts[n - 1], r.pts[n]
    local L = math.sqrt((bx - ax) ^ 2 + (by - ay) ^ 2)
    if L < 0.5 then return r end
    local pts, kinds = {}, {}
    for k = 1, n do pts[k] = r.pts[k] end
    for k = 1, #r.kinds do kinds[k] = r.kinds[k] end
    pts[#pts + 1], pts[#pts + 2] = bx + (bx - ax) / L * bulge, by + (by - ay) / L * bulge
    pts[#pts + 1], pts[#pts + 2] = bx, by
    kinds[#kinds + 1], kinds[#kinds + 2] = 1, 1
    local extra = 2 * bulge
    return { pts = pts, kinds = kinds, length = r.length + extra, road = r.road or 0 }
  end
end"""


def _rejoined_then_stand(trip, bulge, stand_s=20.0):
    """Stormwind's stray (40 yd on, round 14 yd to the side), the ways back on made 2 x `bulge` yd longer; the
    player stops where the first is put in. The stray's result, and the route's cost before and after the check."""
    lua, ns = trip.lua, trip.ns
    N = ns.Nav
    lua.eval(BULGE_LUA)(bulge)
    try:
        trip.walk_to(40)
        pts = trip.detour(40, 50, 14, -1)
        walk = N.Speeds()[1]
        out = {"cost": None}
        before = trip.stray(pts[:120], linger_s=0.1)
        assert before["rejoined"] >= 1, N.rejoinWhy
        r = N.route
        out["cost"] = N.RouteCost(r, walk)
        res = trip.stray([pts[119]] * 2, linger_s=stand_s)
        res["before"] = before
        res["cost"] = N.RouteCost(N.route, walk)
        out.update(res)
        return out
    finally:
        lua.execute("AGPS_NS.Router.Route = AGPS_REAL_ROUTE")


def test_a_longer_way_back_on_is_swapped_for_the_whole_trips_shorter_route():
    trip = Trip(STORMWIND)
    N = trip.ns.Nav
    try:
        res = _rejoined_then_stand(trip, 25)
        print({k: v for k, v in res.items() if k not in ("rejoins", "before")}, N.lastRejoinCheck)
        assert int(N.stats.rejoinSwaps or 0) >= 1, N.lastRejoinCheck
        assert res["cost"] < res["before"]["cost"] if "cost" in res["before"] else True
        assert res["blank"] == 0 and res["before"]["blank"] == 0  # (directions every frame, the swap too)
        assert not N.route.rejoined  # (the whole trip's own route)
    finally:
        trip.stop()


def test_a_way_back_on_only_marginally_longer_is_kept():
    trip = Trip(STORMWIND)
    N = trip.ns.Nav
    try:
        res = _rejoined_then_stand(trip, 1.5)  # (3 yd longer)
        print({k: v for k, v in res.items() if k not in ("rejoins", "before")}, N.lastRejoinCheck)
        assert int(N.stats.rejoinSwaps or 0) == 0, N.lastRejoinCheck
        assert int(N.stats.rejoinChecksKept or 0) >= 1, N.lastRejoinCheck
        assert res["blank"] == 0
    finally:
        trip.stop()


def test_the_threshold_for_a_clearly_better_route():
    from azerothgps.gameharness import start
    lua, ns = start()
    N = ns.Nav
    mk = lua.eval("function(t, ride, len) return { totalYards = t, totalRide = ride, length = len, legs = {} } end")
    walk = 7.0
    assert N.RejoinBetter(mk(1000, 0, 200), mk(940, 0, 140), walk)  # (6% of the trip)
    assert N.RejoinBetter(mk(5000, 100, 500), mk(4850, 100, 350), walk)  # (150 yd: 21 s)
    assert N.RejoinBetter(mk(1000, 60, 134), mk(988, 60, 122), walk)  # (the walk 12 yd and 9% shorter, same rides)
    assert not N.RejoinBetter(mk(1000, 60, 134), mk(997, 60, 131), walk)  # (3 yd: marginal)
    assert not N.RejoinBetter(mk(1000, 60, 400), mk(985, 60, 388), walk)  # (the walk 3% shorter: marginal)


# (mid-switchback, the floor commit's: the way through stacked floors kept, so the background's other way isn't taken
# however much shorter)
def test_nothing_is_swapped_mid_switchback():
    trip = Trip(STORMWIND)
    lua, ns = trip.lua, trip.ns
    N = ns.Nav
    # (the way back on committed to as it's put in, as on a switchback's stacked turns; the floors stacking all along
    # it, and the background's route another way)
    lua.execute("""
      local N = AGPS_NS.Nav
      AGPS_REAL = { N.CheckRejoin, N.StackedHere, N.SameWay }
      N.CheckRejoin = function(rj, cont, offroad)
        N.FC.commit = { full = rj.fullFirst, route = rj, cum = rj.cum, version = rj.version,
          z = N.FC.WayZ(rj.fullFirst, 1, 0) or 0, x = N.playerX, y = N.playerY, at = GetTime(), consumed = 0, best = 0 }
        return AGPS_REAL[1](rj, cont, offroad)
      end
      N.StackedHere = function() return true end
      N.SameWay = function() return false end
    """)
    try:
        res = _rejoined_then_stand(trip, 25)
        print({k: v for k, v in res.items() if k not in ("rejoins", "before")}, N.lastRejoinCheck)
        assert int(N.stats.rejoinSwaps or 0) == 0
        assert int(N.stats.rejoinChecksHeld or 0) >= 1, N.lastRejoinCheck
        assert res["blank"] == 0
    finally:
        lua.execute("local N = AGPS_NS.Nav; N.CheckRejoin, N.StackedHere, N.SameWay = AGPS_REAL[1], AGPS_REAL[2], "
                    "AGPS_REAL[3]; N.FC.commit = nil")
        trip.stop()


# The way back on merges ahead at a slant (1.4.3, Kooki3z at Road tolerance +0 on the Gold Road north of the
# Crossroads: "the line often suggests a 90 degree angle to get back on the path ... I'd expect a more diagonal 45
# degree-ish leg to merge up ahead with collision quickly worked out between current position and that merge point").
# The player beside the road, `off` yd from it, going along it: the join REJOIN_AHEAD_SHARE x off ahead, its first
# yards forward and well under 90 degrees from the way the walk goes, the walk to it the grid's own search.
GOLD_ROAD = dict(side="Horde", level=30, cont=1, a=(403.0, -2650.0), b=(-441.0, -2596.0))  # (south to the Crossroads)


def _beside(trip, s, off, side):
    """The player `off` yd beside the settled walk `s` yd along it (`side` +1 left, -1 right), going along it: their
    spot, the walk's way there, and the trail behind them (Nav.Heading)."""
    x, y, dx, dy, _ = trip.at(s)
    px, py = x - dy * off * side, y + dx * off * side
    trip.ns.Nav.trail = trip.lua.eval(f"{{ cont = {trip.sc['cont']}, {{ {px - dx * 12}, {py - dy * 12} }} }}")
    return px, py, dx, dy


def _rejoin_at_once(trip, old, px, py):
    R = trip.ns.Router
    R.SYNC_WALKS = True
    try:
        return trip.ns.Nav.Rejoin(old, px, py, trip.sc["cont"], False)
    finally:
        R.SYNC_WALKS = False


def _first_leg(pts, px, py, yd=10.0):
    """The point `yd` along a way's points from its start (px, py)."""
    walked = 0.0
    for (ax, ay), (bx, by) in zip(pts, pts[1:]):
        seg = math.hypot(bx - ax, by - ay)
        if seg > 0 and walked + seg >= yd:
            f = (yd - walked) / seg
            return ax + (bx - ax) * f, ay + (by - ay) * f
        walked += seg
    return pts[-1]


def _angle(trip, rj, px, py, dx, dy):
    pts = [(rj.pts[i], rj.pts[i + 1]) for i in range(1, len(rj.pts), 2)]
    qx, qy = _first_leg(pts, px, py)
    vx, vy = qx - px, qy - py
    L = math.hypot(vx, vy)
    cos = (vx * dx + vy * dy) / L
    return math.degrees(math.acos(max(-1.0, min(1.0, cos)))), pts


@pytest.mark.parametrize("side", [1, -1])
def test_an_open_ground_stray_at_plus_0_merges_ahead_at_a_slant_not_straight_across(side):
    trip = Trip(GOLD_ROAD)
    ns = trip.ns
    N = ns.Nav
    ns.settings.gps.roadTolerance = 0
    try:
        trip.walk_to(100)
        old = N.route
        s_near = 110.0
        px, py, dx, dy = _beside(trip, s_near, 40, side)
        out = {}
        for share in (0, N.REJOIN_AHEAD_SHARE):  # (0: the join 20 yd on, as before)
            was = N.REJOIN_AHEAD_SHARE
            N.REJOIN_AHEAD_SHARE = share
            try:
                rj, why = _rejoin_at_once(trip, old, px, py)
            finally:
                N.REJOIN_AHEAD_SHARE = was
            assert why == "rejoin" and rj, N.rejoinWhy
            ang, pts = _angle(trip, rj, px, py, dx, dy)
            # (where it meets the walk: its first point within 1.5 yd of it)
            joined = next((trip.along(x, y, s_near - 20)[0] for x, y in pts[1:]
                           if trip.along(x, y, s_near - 20)[1] <= 1.5), None)
            out[share] = (ang, joined)
        print(side, out)
        before, after = out[0], out[N.REJOIN_AHEAD_SHARE]
        assert before[0] >= 60  # (straight across, nearly: the old join 20 yd on)
        assert after[0] <= 55, f"{after[0]:.0f} degrees off the walk's way"  # (and forward: under 90)
        assert after[1] is not None and after[1] >= s_near + 30, after  # (merging ahead by about how far off they were)
    finally:
        trip.stop()


# A wall between the player and the walk (a wall of the player's own, Passability's): the way back on still goes round
# it, the grid's search, never the straight line through it.
def test_the_slanted_way_back_on_still_goes_round_a_wall_between():
    trip = Trip(GOLD_ROAD)
    lua, ns = trip.lua, trip.ns
    N, P, R, WG = ns.Nav, ns.Passability, ns.Router, ns.WorldGrid
    ns.settings.gps.roadTolerance = 0
    try:
        trip.walk_to(100)
        old = N.route
        s_near, off = 110.0, 40
        px, py, dx, dy = _beside(trip, s_near, off, 1)
        # (a wall along the walk halfway out, from behind the player to past where the slant would cross it)
        a = trip.at(s_near - 40)
        b = trip.at(s_near + 45)
        h = off / 2
        wall = (a[0] - a[3] * h, a[1] + a[2] * h, b[0] - b[3] * h, b[1] + b[2] * h)
        if ns.db.tracks is None:
            ns.db.tracks = lua.table()
        k = len(ns.db.tracks) + 1
        ns.db.tracks[k] = lua.table_from(dict(op="wall", continent=1, pts=lua.table(*wall), time=999999101))
        try:
            P.RefreshWalls()
            R.WallsChanged()
            WG.routes, WG.order, WG.targets = lua.table(), lua.table(), lua.table()
            rj, why = _rejoin_at_once(trip, old, px, py)
            assert rj and why in ("rejoin", "leg"), N.rejoinWhy
            pts = [(rj.pts[i], rj.pts[i + 1]) for i in range(1, len(rj.pts), 2)]
            # (its way back on, up to where it meets the walk)
            way = []
            for x, y in pts:
                way.append((x, y))
                if len(way) > 1 and trip.along(x, y, s_near - 20)[1] <= 1.5:
                    break
            crossing = [i for i in range(len(way) - 1) if P.CrossesWall(1, *way[i], *way[i + 1])]
            print(why, [(round(x, 1), round(y, 1)) for x, y in way])
            assert crossing == [], crossing
            # (the slant straight to its join would have gone through it)
            jx, jy, _, _, _ = trip.at(s_near + N.REJOIN_AHEAD_SHARE * off)
            assert P.CrossesWall(1, px, py, jx, jy)
            assert len(way) >= 3  # (round its end: not one straight piece)
        finally:
            ns.db.tracks[k] = None
            P.RefreshWalls()
            R.WallsChanged()
    finally:
        trip.stop()


# One reroute job at a time, and the memory it leaves bounded (1.4.3, Kooki3z while testing the rejoins: "the memory
# gets high so I want to make sure only 1 reroute is being worked at a time"). Down the Gold Road for over two minutes,
# off the walk 30-50 yd and back every half minute, either side: at no frame more than one of a way back on, the whole
# trip worked out again or the background check of a way back on queued (Router's queue, their keys); the check made
# slow here (15 s of the game's time), so the strays after it land while it's still running: superseded, dropped. The
# Lua heap after a full collection is no bigger than a little drawing and searching leaves at the end, and the world
# grid's lists of found walks by target stay within its cache.
SLOW_CHECK_LUA = """
local R = AGPS_NS.Router
local bg = R.Background
R.Background = function(key, fn, ...)
  if tostring(key):find("^rejoin:check:") then
    local f = fn
    fn = function(...)
      local t0 = GetTime()
      while GetTime() < t0 + 15 do coroutine.yield() end
      return f(...)
    end
  end
  return bg(key, fn, ...)
end
AGPS_REROUTE_MAX, AGPS_REROUTE_OVER = 0, {}
function AGPS_COUNT_REROUTES()
  local n, keys = 0, {}
  for _, j in ipairs(R.JobList()) do
    if j.key:find("^rejoin:") or j.key:find("^route:") then
      n = n + 1
      keys[#keys + 1] = j.key
    end
  end
  if n > AGPS_REROUTE_MAX then AGPS_REROUTE_MAX = n end
  if n > 1 and #AGPS_REROUTE_OVER < 5 then AGPS_REROUTE_OVER[#AGPS_REROUTE_OVER + 1] = table.concat(keys, " ") end
  return n
end
function AGPS_LIVE_KB() collectgarbage("collect") collectgarbage("collect") return collectgarbage("count") end
"""


def test_repeated_strays_keep_one_reroute_job_at_a_time_and_memory_bounded():
    trip = Trip(GOLD_ROAD)
    lua, ns = trip.lua, trip.ns
    N, WG = ns.Nav, ns.WorldGrid
    ns.settings.gps.roadTolerance = 0
    lua.execute(SLOW_CHECK_LUA)
    count, live = lua.eval("AGPS_COUNT_REROUTES"), lua.eval("AGPS_LIVE_KB")
    try:
        total = trip.cum[-1]
        s, seg, side, frames = 0.0, 0, 1, 0
        live0 = None
        while s < total - 40:
            stray = seg % 2 == 1
            dur = 18.0 if stray else 12.0
            off = 30 + 10 * ((seg // 2) % 3)
            for k in range(int(dur * FPS)):
                s = min(total - 1, s + WALK / FPS)
                x, y, dx, dy, u = trip.at(s)
                if stray:
                    t = k / FPS
                    o = off * side * min(1.0, t / 6.0, max(0.0, (dur - t) / 6.0))
                    x, y = x - dy * o, y + dx * o
                trip.pos[:] = [x, y]
                trip.indoors = u
                trip.frame()
                frames += 1
                assert count() <= 1, list(lua.eval("AGPS_REROUTE_OVER").values())
                if frames == int(10 * FPS):
                    live0 = live()
            if stray:
                side = -side
            seg += 1
        live1 = live()
        st = N.stats
        stats = {k: int(st[k] or 0) for k in ("rejoins", "legReplans", "fullReplans", "rejoinChecksDropped",
                                                "rejoinChecksKept", "rejoinSwaps", "rejoinKeptOverReplan")}
        targets = sum(1 for _ in WG.targets.keys())
        print(f"{frames / FPS:.0f} s, live {live0 / 1024:.1f} -> {live1 / 1024:.1f} MB, targets {targets}", stats)
        assert frames / FPS >= 120
        assert stats["rejoins"] + stats["legReplans"] >= 4  # (strayed and came back, again and again)
        # (checks of the way back on made, and dropped once the stray after it superseded one. Whether a check is still
        # waiting when the next stray comes hangs on the instruction clock: an empty loop added to Nav.Status took this
        # walk from 3 ways back on and a leg (one check dropped) to 4 ways back on (none dropped), 1.4.17)
        assert stats["rejoinChecksDropped"] + stats["rejoinChecksKept"] >= 1
        assert int(lua.eval("AGPS_REROUTE_MAX")) == 1
        assert live1 - live0 < 1024, f"{(live1 - live0) / 1024:.2f} MB more held after {frames / FPS:.0f} s"
        assert targets <= int(WG.CACHE)
    finally:
        trip.stop()


# Orgrimmar's Valley of Strength to the bank (1.4.3, Kooki3z: "took the green path now it wants me to merge backwards
# on the path to jump down where it wants for me to get to the bank"). The trip is planned from the passage under the
# Valley's west side, up and off a ledge by the Valley's north end (a drop) and round to the bank; the player walks
# down the Valley's own way to the bank's door instead. The floor followed stayed the passage's under them, and every
# walk again went back up to the ledge, 210 yd for a bank 24 yd off. Now the walk from the floor the player is on:
# forward to the bank, never back up to the drop.
VALLEY_BANK = dict(side="Horde", level=24, cont=1, a=(1585.0, -4285.0), b=(1627.3, -4376.1), z=11.8)


def test_a_stray_past_the_planned_drop_goes_on_to_the_bank_not_back_to_the_ledge():
    trip = Trip(VALLEY_BANK)

    ns = trip.ns
    N = ns.Nav
    try:
        full = trip.r0.fullFirst
        kinds = [full.kinds[i] for i in range(1, len(full.kinds) + 1)]
        drops = [trip.path[i] for i, k in enumerate(kinds) if k == ns.Router.KIND_DROP]
        assert drops, "the planned route has no drop off the ledge"
        dx0, dy0 = drops[0]
        a, end = VALLEY_BANK["a"], (1604.0, -4382.0)  # (by the bank's door, the Valley's south-east)
        n = int(math.hypot(end[0] - a[0], end[1] - a[1]) / (WALK / FPS))
        pts = [(a[0] + (end[0] - a[0]) * k / n, a[1] + (end[1] - a[1]) * k / n, False) for k in range(1, n + 1)]
        res = trip.stray(pts, linger_s=15)
        r = N.route
        rp = [(r.pts[i], r.pts[i + 1]) for i in range(1, len(r.pts), 2)]
        print({k: v for k, v in res.items() if k != "rejoins"}, N.rejoinWhy, round(r.length), rp[:4])
        assert res["blank"] == 0
        assert r.length < 60, f"{r.length:.0f} yd for a bank {math.hypot(end[0] - 1627.3, end[1] + 4376.1):.0f} yd off"
        near_drop = min(math.hypot(x - dx0, y - dy0) for x, y in rp)
        assert near_drop > 40, f"back up to the ledge's drop ({near_drop:.0f} yd from it)"
    finally:
        trip.stop()


def test_a_stray_while_the_last_way_back_on_is_checked_drops_that_check():
    # (the repeated strays' walk above leaves it to the instruction clock whether a check is still waiting when the next
    # stray comes, 1.4.17: here it is made to. The same walk till a way back on's check is queued (SLOW_CHECK_LUA holds
    # it 15 s of game time), then straight over to the road's other side while it waits: that stray's own way back on
    # drops the check, one reroute job at a time)
    trip = Trip(GOLD_ROAD)
    lua, ns = trip.lua, trip.ns
    N = ns.Nav
    ns.settings.gps.roadTolerance = 0
    lua.execute(SLOW_CHECK_LUA)
    count = lua.eval("AGPS_COUNT_REROUTES")
    checking = lua.eval("function() for _, j in ipairs(AGPS_NS.Router.JobList()) do"
                        " if j.key:find('^rejoin:check:') then return true end end return false end")

    def stat(k):
        return int(N.stats[k] or 0) if N.stats else 0

    def frame(s, o):
        x, y, dx, dy, u = trip.at(s)
        trip.pos[:] = [x - dy * o, y + dx * o]
        trip.indoors = u
        trip.frame()
        assert count() <= 1, list(lua.eval("AGPS_REROUTE_OVER").values())

    try:
        total = trip.cum[-1]
        s, seg, side, o, queued = 0.0, 0, 1, 0.0, False
        while not queued and s < total - 200:  # (the walk above, till a check waits)
            stray = seg % 2 == 1
            dur = 18.0 if stray else 12.0
            off = 30 + 10 * ((seg // 2) % 3)
            for k in range(int(dur * FPS)):
                s += WALK / FPS
                t = k / FPS
                o = off * side * min(1.0, t / 6.0, max(0.0, (dur - t) / 6.0)) if stray else 0.0
                frame(s, o)
                if checking():
                    queued = True
                    break
            if stray:
                side = -side
            seg += 1
        assert queued, N.stats
        dropped, start = stat("rejoinChecksDropped"), o
        to = -40.0 if start >= 0 else 40.0
        for k in range(int(12.0 * FPS)):  # (over to the other side, 40 yd off, while the check waits)
            s += WALK / FPS
            frame(s, start + (to - start) * min(1.0, k / FPS / 4.0))
            if stat("rejoinChecksDropped") > dropped:
                break
        assert stat("rejoinChecksDropped") > dropped, dict(N.stats)
        assert int(lua.eval("AGPS_REROUTE_MAX")) == 1
    finally:
        trip.stop()
