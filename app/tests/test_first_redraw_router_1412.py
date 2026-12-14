"""A map redraw's first asks of the road graph and the elite areas cost it little (1.4.12, frame cost).

The Shopping List's and the multi-stop's first redraws (sweep round 2, Kooki3z's saved data) were 16-20 ms on the slow
client, much of it tables made the first time the redraw asked for them:
- the road graph's warm-up queued from the redraw (Router.WarmUp) timed the clock's bench (R.WarmRate) and counted every
  road (R.WarmExpect) right there, for its loading share: ~3.5 ms. Now both in the warm-up's own job.
- the merged elite lists (ns.Hostile[cont]["H+11"], InstallElites) made at their first look, every guard and elite
  circle copied: ~2 ms. Asked in a frame of the game's they're made in a background job (pausing past its slices), the
  guards' list alone meanwhile; in a job, or the tests' way, at once as before.

Instructions counted in the frame's call (the slow client runs 18,000 a ms)."""

import pytest

CALL_INSTRUCTIONS = 6_000  # (main: the warm-up's ask ~60k, the elite list's ~26k)

COUNT = """function(f, ...)
  local n = 0
  debug.sethook(function() n = n + 100 end, "", 100)
  local a, b = f(...)
  debug.sethook()
  return n, a, b
end"""


@pytest.fixture()
def game():
    pytest.importorskip("lupa.lua51")
    from azerothgps.gameharness import start
    lua, ns = start(pre='UnitFactionGroup = function() return "Alliance", "Alliance" end; '
                        'UnitLevel = function() return 11 end')
    lua.execute("AGPS_T = 1000")
    return lua, ns


def _drain(lua, R):
    lua.eval("function(R) for _ = 1, 20000 do if not R.HasWork() then return end "
             "R.Pump(debugprofilestop() + 50, debugprofilestop) end end")(R)


def test_a_warm_up_asked_in_a_frame_costs_it_little(game):
    lua, ns = game
    R = ns.Router
    count = lua.eval(COUNT)
    R.WARM, R.SYNC_WALKS = True, False
    try:
        used, queued, _ = count(R.WarmUp, 0, -9000.0, 500.0)
        print(f"the warm-up's ask in the frame: {used} Lua instructions (cap {CALL_INSTRUCTIONS})")
        assert queued
        assert used < CALL_INSTRUCTIONS
        _drain(lua, R)
        assert R.GraphReady(0)
        assert lua.eval("AGPS_NS.Router.warmRate") and lua.eval("AGPS_NS.Router.warmRate") > 0
    finally:
        R.WARM, R.SYNC_WALKS = False, True


ELITES = """function(cont, key)
  local t = AGPS_NS.Hostile and AGPS_NS.Hostile[cont]
  return t and t[key]
end"""

DUMP = """function(list)
  if not list then return "nil" end
  local s = {}
  for i = 1, #list do s[i] = string.format("%.3f", list[i]) end
  return #list .. ":" .. tostring(list.guardN) .. ":" .. table.concat(s, ",")
end"""


def test_the_player_s_elite_list_is_made_in_the_warm_up(game):
    lua, ns = game
    R = ns.Router
    lua.execute("AGPS_NS.Nav.Faction = function() return 'A' end")
    key = R.EnemyKey(True, "A", R.EliteMin())  # (an Alliance level 11's: the Horde's guards and the elite areas)
    assert key and "+" in key
    count, elites, dump = lua.eval(COUNT), lua.eval(ELITES), lua.eval(DUMP)
    want = dump(elites(0, key))  # (the tests' way: made at once)
    assert want != "nil" and int(want.split(":")[0]) > int(want.split(":")[1])  # (elite circles past the guards)
    R.DropEliteLists()
    R.WARM, R.SYNC_WALKS = True, False
    try:
        assert R.WarmUp(0, -9000.0, 500.0)
        _drain(lua, R)
        used, got, _ = count(elites, 0, key)  # (a redraw's first ask after the warm-up)
        print(f"an elite list's first ask in the frame after the warm-up: {used} Lua instructions "
              f"(cap {CALL_INSTRUCTIONS})")
        assert used < CALL_INSTRUCTIONS
        assert dump(got) == want  # (whole: the same)
    finally:
        R.WARM, R.SYNC_WALKS = False, True
