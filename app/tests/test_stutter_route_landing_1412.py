"""The frames after a new route lands, on the slow client, no frame over budget (1.4.12, the knobs lane's lead, #1393).

With Options > Performance's presets (#1393) the frames while a route was worked out obeyed the knobs, but the ones
right after it landed were 40-56 ms on the slow client's clock under every preset: the map's first redraw of the route
did all of its look-ups in that one frame. Each of the route's stretches had its slope looked up for the shading
(G.SlopeLevel), the height profile along the walk was built (MapExtras' MX.Profile, ground looks a few yards apart), and
every one of the faction's flight masters on the continent was weighed against every stretch (Nav.LearnOnRoute). Then
the route's first full answer weighed its ends' legs against the guards by them (Router's addGoal and addStart,
HostileExtra) 10-14 ms past its slice.

Now the slopes and the profile get G.ROUTE_LOOK_MS of a redraw (the Scheduler's "looks" job), and the rest comes on the
next redraws, with the stretches not looked up yet drawn plain meanwhile. The flight masters are only weighed when
they're within reach of a part's box (the same answer), and the ends' legs pause by the clock. On main the frame the
route landed in was 43 ms; here about 21.

The route is test_frame_budget's and the knobs': from Loch Modan's hills to the bay, worked out from nothing, 30 frames
a second, the frames timed by the slow client's instruction clock (_VM_CLOCK, VM_PER_MS)."""

import pytest

from test_frame_budget import _VM_CLOCK, VM_HOOK, VM_PER_MS

pytest.importorskip("lupa.lua51")

FPS = 30
AFTER_S = 5  # (the frames from the landing on, this many seconds of them)
CAP_MS = 30  # (main: 43 ms, the frame it landed in)


def _run():
    from azerothgps.gameharness import start
    lua, ns = start()
    N, R, G, MX = ns.Nav, ns.Router, ns.GPS, ns.MapExtras
    lua.execute('UnitFactionGroup = function() return "Alliance", "Alliance" end; AGPS_LEVEL = 12')
    ns.CharDB().faction = "Alliance"
    lua.execute("AGPS_POS[1], AGPS_POS[2], AGPS_POS[3] = -3700.0, -900.0, 0")
    R.Reset()  # (nothing built: as after a .go onto the continent)
    undo = lua.eval(_VM_CLOCK)(VM_PER_MS, VM_HOOK)
    R.WARM, R.SYNC_WALKS = True, False
    lua.execute("""
      AGPS_FRAME = function(dt)
        local a = AGPS_VM
        for _, w in ipairs(AGPS_WIDGETS) do
          local f = w._scripts.OnUpdate
          if f and w._shown then f(w, dt) end
        end
        return (AGPS_VM - a) / %d
      end""" % VM_PER_MS)
    frame = lua.eval("AGPS_FRAME")
    ms, landed = [], None
    try:
        N.SetStops(lua.eval("{ { x = -1650, y = -1900, cont = 0, name = 'bay' } }"), False, "red")
        t = float(lua.eval("AGPS_T"))
        for i in range(FPS * 600):
            t += 1 / FPS
            lua.execute(f"AGPS_T = {t}")
            ms.append(frame(1 / FPS))
            if landed is None and N.route:
                landed = i
            if landed is not None and i >= landed + FPS * AFTER_S:
                break
    finally:
        undo()
        R.WARM, R.SYNC_WALKS = False, True
    return lua, ns, ms, landed


@pytest.fixture(scope="module")
def run():
    return _run()


def test_the_frames_after_a_new_route_lands_stay_under_budget(run):
    lua, ns, ms, landed = run
    assert landed is not None, "the route never landed"
    after = ms[landed:]
    worst = max(after)
    at = after.index(worst)
    print(f"route landed at frame {landed}: that frame {after[0]:.1f} ms, worst of the {AFTER_S} s after "
          f"{worst:.1f} ms ({at} frames on)")
    assert worst < CAP_MS, f"a frame of {worst:.1f} ms, {at} frames after the route landed"


def test_the_route_is_all_looked_up_a_few_seconds_on(run):
    """(the slopes and the profile left for later redraws came: nothing still waiting, the strip's profile built)"""
    lua, ns, ms, landed = run
    G, MX, N = ns.GPS, ns.MapExtras, ns.Nav
    assert not G.looksLeft, "the route's look-ups still not done 5 s after it landed"
    assert not list(MX.profileJobs.items()), "a height profile still being built"
    part, _ = MX.ProfilePart(N.route)
    assert part is not None
    assert MX.profileCache[part] is not None, "the walk's profile never built"


def test_the_tests_way_looks_everything_up_at_once():
    """(Router.SYNC_WALKS, the tests' default: no slice, every stretch's slope and the profile in the one redraw)"""
    from azerothgps.gameharness import start
    lua, ns = start()
    G = ns.GPS
    assert not G.LooksSliced()
    G.Update()
    assert G.lookBudget is None and not G.looksLeft


def test_a_profile_with_every_points_height_its_own_is_built_over_redraws_too():
    """(a world grid's route: every point has a height of its own (zs), so the build never took the ground-look branch,
    the one that paused, and a long walk's profile was 3.4 ms of one redraw with about 1 ms of its slice left, the
    redraw lane on the world map with Kooki3z's saved data. Now the own-heights branch pauses by the clock too)"""
    from azerothgps.gameharness import start
    lua, ns = start()
    MX = ns.MapExtras
    undo = lua.eval(_VM_CLOCK)(VM_PER_MS, VM_HOOK)
    try:
        # (a 2,000 yd walk in Elwynn, a point every 5 yd, each with its own height)
        part = lua.eval("""(function()
          local pts, zs, kinds = {}, {}, {}
          for i = 1, 400 do
            pts[2 * i - 1], pts[2 * i] = -9000 + 5 * i, 100
            zs[i] = 60 + (i % 7)
            kinds[i] = "walk"
          end
          return { pts = pts, zs = zs, kinds = kinds, cont = 0 }
        end)()""")
        # (a redraw's slice: a little of it, the profile's look-ups given what's left)
        G = lua.eval("""{ lookBudget = 0.2, lookUsed = 0, LookRoom = function() return true end }""")
        lua.eval("function(G) G.LookSpent = function(ms) G.lookUsed = G.lookUsed + ms end end")(G)
        calls = 0
        p = None
        while p is None and calls < 2000:
            calls += 1
            G.lookUsed = 0
            p = MX.Profile(part, G)
    finally:
        undo()
    assert p is not None, "the profile never built"
    assert calls > 1, "the whole profile built in one redraw's slice"
    # (the same profile as at once)
    MX.profileCache[part] = None
    whole = MX.Profile(part)
    assert int(p.len) == int(whole.len) and len(p.s) == len(whole.s)
