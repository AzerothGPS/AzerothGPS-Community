"""1.4.12: the flight masters to learn along the route (Nav.LearnOnRoute) looked at again in a background job.

Every 50 yd walked it went over every point of the route against every flight master not known yet, in the frame: in
Thunder Bluff with the city grid on (a long route out to Bloodhoof) about 14 ms of a redraw on the slow client's clock,
the walk's worst frames. Now a job pausing as its slice runs out does it, the last look shown meanwhile.
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from test_frame_budget import _VM_CLOCK, VM_HOOK, VM_PER_MS  # noqa: E402

from azerothgps.gameharness import start

LOOK_CAP_MS = 1.0  # (the look in the frame; it was ~14 ms at Thunder Bluff's lift)


def _thunder_bluff():
    lua, ns = start(pre='UnitFactionGroup = function() return "Horde", "Horde" end; AGPS_LEVEL = 30; AGPS_MAP = 1456')
    ns.CharDB().faction = "Horde"
    N = ns.Nav
    N.FUN = False
    ns.settings.gps.cityGrid = True
    ns.CityGrid.Set(True)
    lua.execute("AGPS_POS[1], AGPS_POS[2] = -1196, 29; AGPS_T = 1000")
    N.SetStops(lua.eval("{ { x = -2338, y = -375, cont = 1, name = 'Bloodhoof' } }"), False, "red")
    for _ in range(40):
        lua.execute("AGPS_T = AGPS_T + 3.5")
        ns.GPS.Update()
    assert N.route and N.route.parts
    return lua, ns


def _names(hint):
    return [hint[i].name for i in range(1, len(hint) + 1)] if hint else []


def test_the_look_runs_in_a_job_and_finds_what_the_frame_did():
    lua, ns = _thunder_bluff()
    N, R = ns.Nav, ns.Router
    r = N.route
    # (as before, in the frame: the answer to match)
    R.SYNC_WALKS = True
    r.learnAt = None
    want = _names(N.LearnOnRoute(r))
    assert want, "a flight master to learn along the way (the test needs one)"
    R.SYNC_WALKS, R.WARM = False, True
    pump = lua.eval("function(R, ms) return R.Pump(debugprofilestop() + ms, debugprofilestop) end")
    undo = lua.eval(_VM_CLOCK)(VM_PER_MS, VM_HOOK)
    try:
        # (walked on 50 yd: looked at again; the frame gets the last look straight away)
        r.consumed = (r.consumed or 0) + 50
        a = lua.eval("AGPS_VM")
        shown = N.LearnOnRoute(r)
        ms = (lua.eval("AGPS_VM") - a) / VM_PER_MS
        assert ms < LOOK_CAP_MS, f"the look took {ms:.2f} ms in the frame"
        assert _names(shown) == want
        # (the job's answer, in slices)
        for _ in range(200):
            pump(R, 4)
            if r.learnAt == (r.consumed // 50):
                break
        assert r.learnAt == r.consumed // 50
        assert _names(N.LearnOnRoute(r)) == want
    finally:
        undo()


def test_a_removed_detour_goes_at_once_while_the_job_works():
    lua, ns = _thunder_bluff()
    N, R = ns.Nav, ns.Router
    r = N.route
    R.SYNC_WALKS = True
    r.learnAt = None
    first = N.LearnOnRoute(r)
    assert first
    R.SYNC_WALKS, R.WARM = False, True
    N.SkipLearn(first[1].node)  # (right-click on its pin, Remove: the look asked again)
    shown = N.LearnOnRoute(r)
    assert first[1].node not in [h.node for h in (shown.values() if shown else [])]
