"""1.4.5, item 162 (Kooki3z 2026-12-01, a RestedXP step in Hillsbrad's town hall "stuck routing"): the road network is
built again when the side it's built for changes (R.HostileSide: the faction's guards, the elite areas' level, a ghost
run). In the game that build is a background job (R.WARM) all the other jobs waited behind, 10 s of work on the live
client: every new route stayed on "Working out the route..." after a level up or a death. Now the network as it was
keeps routing while the new one is built (R.RebuildGraph), then is swapped in."""

import pytest

lupa = pytest.importorskip("lupa.lua51")

HALL, ME = (-378.7, 186.7), (-402.1, 164.3)  # (Hillsbrad's town hall and the player by it, Kooki3z's trip)


def test_a_new_side_routes_on_the_old_network_while_the_new_one_is_built():
    from azerothgps.gameharness import start
    lua, ns = start(saved="UnitFactionGroup = function() return 'Horde', 'Horde' end; AGPS_LEVEL = 31\n")
    ns.CharDB().faction = "Horde"
    R = ns.Router
    R.SYNC_WALKS = True
    old = R.Route(0, *ME, *HALL, lua.table_from({"offroad": True}))
    assert old and old.length < 60
    g0 = R.DebugGraph(0)
    side0 = g0.side
    # (the side changes: the guards no longer avoided)
    ns.settings.gps.avoidHostile = False
    try:
        assert R.HostileSide() != side0
        R.WARM, R.SYNC_WALKS = True, False
        r = R.Route(0, *ME, *HALL, lua.table_from({"offroad": True}))
        # (the old network answers at once; the new one is a background job)
        assert lua.eval("rawequal")(R.DebugGraph(0), g0)
        assert R.HasWork()
        jobs = lua.eval("""(function()
          local _, jobs = debug.getupvalue(AGPS_NS.Router.HasWork, 1)
          local out = {} for _, j in ipairs(jobs) do out[#out + 1] = tostring(j.key) end return out end)()""")
        assert any(str(k).startswith("rebuild:0:") for k in jobs.values())
        # (its slices run: the new network in, built for the new side)
        lua.execute("AGPS_PUMP = function() return AGPS_NS.Router.Pump(debugprofilestop() + 1e9, debugprofilestop) end")
        for _ in range(50):
            lua.eval("AGPS_PUMP")()
            if not R.HasWork():
                break
        g1 = R.DebugGraph(0)
        assert g1 and not lua.eval("rawequal")(g1, g0) and g1.side == R.HostileSide()
        assert R.Route(0, *ME, *HALL, lua.table_from({"offroad": True})) is not None
    finally:
        ns.settings.gps.avoidHostile = None
        R.WARM, R.SYNC_WALKS = False, True
