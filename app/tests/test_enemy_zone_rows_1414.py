"""The map's guard zones make no new rows per redraw (the 1.4.14 performance lane, Kooki3z: smooth frames first).

The map asks Nav for the enemy guard and elite circles in its view every redraw (GPS.LayAvoided -> N.EnemyZonesShown ->
N.EnemyZonesIn), and each circle came back as a new { x, y, r, i, area } table every time, with a new "taken" set and an
empty table per empty tile: 23 KB an ask round the Crossroads, and an idle frame by Brill 28 KB of garbage in the game
harness. Now each circle's row is made once per guard list and handed out again (read only), the set is reused: 2 KB an
ask, 18.5 KB an idle frame. A changed list or circle gets fresh rows."""

import pytest

BOX = (-1500.0, -3700.0, 500.0, -1700.0)  # (the Barrens round the Crossroads: Alliance guards and elites in it)
MOST_KB = 4  # (an ask's own garbage once its rows are made: the result list; it was 23 KB)


@pytest.fixture(scope="module")
def game():
    pytest.importorskip("lupa.lua51")
    from azerothgps.gameharness import start
    lua, ns = start(pre='UnitFactionGroup = function() return "Horde", "Horde" end; AGPS_LEVEL = 30')
    ns.CharDB().faction = "Horde"
    return lua, ns


def _ask(lua):
    return lua.eval(f"""(function()
      local N = AGPS_NS.Nav
      local a = N.EnemyZonesIn(1, {BOX[0]}, {BOX[1]}, {BOX[2]}, {BOX[3]})
      collectgarbage('collect'); collectgarbage('stop')
      local kb = collectgarbage('count')
      local b = N.EnemyZonesIn(1, {BOX[0]}, {BOX[1]}, {BOX[2]}, {BOX[3]})
      local used = collectgarbage('count') - kb
      collectgarbage('restart')
      local same = #a == #b
      for k = 1, #a do same = same and rawequal(a[k], b[k]) end
      return #a, used, same
    end)()""")


def test_the_zones_in_view_are_the_same_rows_each_redraw(game):
    lua, _ = game
    n, used, same = _ask(lua)
    assert n > 10, "no guard circles in the box: the test's place moved"
    assert same, "each redraw made new rows for the same circles"
    assert used < MOST_KB, f"asking again for the zones in view made {used:.1f} KB of garbage"


def test_a_changed_circle_gets_a_fresh_row(game):
    lua, ns = game
    N = ns.Nav
    lst = ns.Hostile[1][N.EnemySide()]
    first = N.EnemyZonesIn(1, *BOX)
    i = int(first[1][4])
    old = lst[i + 2]
    try:
        lst[i + 2] = old + 7
        again = N.EnemyZonesIn(1, *BOX)
        row = next(z for z in again.values() if int(z[4]) == i)
        assert row[3] == old + 7
    finally:
        lst[i + 2] = old
    row = next(z for z in N.EnemyZonesIn(1, *BOX).values() if int(z[4]) == i)
    assert row[3] == old


def test_the_zones_are_what_they_were(game):
    """(the same circles, places, sizes and elite areas as a fresh row each time gave)"""
    lua, ns = game
    N = ns.Nav
    lst = ns.Hostile[1][N.EnemySide()]
    got = sorted((int(z[4]), z[1], z[2], z[3], z[5]) for z in N.EnemyZonesIn(1, *BOX).values())
    area = lst["area"]
    want = sorted((i, lst[i], lst[i + 1], lst[i + 2], area[i] if area else None) for i, *_ in got)
    assert got == want


if __name__ == "__main__":
    pytest.main([__file__, "-q"])
