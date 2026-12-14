"""1.4.12 perf sweep: the next level's elite areas are made ahead, not in the first frame after a level-up.

The guards' and elite areas' key (Router.EnemyKey, by R.EliteMin) changes at most level-ups: the elite areas avoided
from the new level. Its list and its buckets were made the first time the route's guards were looked at after the
level-up, in a frame of the map's (the minimap's guard shading, Nav.HostileSpans): 16-30 ms of the slow client's frame
on three level-ups walking the Barrens with Kooki3z's settings. Now the next level's are made ahead in the background:
at the login's warm-up (Router.WarmUp) and after each level-up (Nav.OnLevelUp, Router.WarmNextElitesLater).

The frame check failed on main."""

import pytest

from test_frame_budget import VM_HOOK, VM_PER_MS, _VM_CLOCK

FIRST_LOOK_MS = 2.0  # the first look at the new key's guards after the level-up (main: its list and buckets made)
SPOT = (-440.0, -2650.0)  # (the Barrens, by the Crossroads)


def _game():
    pytest.importorskip("lupa.lua51")
    from azerothgps.gameharness import start
    lua, ns = start()
    lua.execute('UnitFactionGroup = function() return "Horde", "Horde" end; AGPS_MAP = 1413; '
                f"AGPS_POS = {{ {SPOT[0]}, {SPOT[1]}, 1 }}")
    ns.CharDB().faction = "Horde"
    return lua, ns


def _key_at(lua, ns, lvl):
    lua.execute(f"AGPS_LEVEL = {lvl}")
    return ns.Nav.EnemySide()


def _changing_level(lua, ns):
    """A level whose next two level-ups each change the key."""
    for lvl in range(15, 55):
        a, b, c = (_key_at(lua, ns, v) for v in (lvl, lvl + 1, lvl + 2))
        if a != b and b != c and c is not None:
            return lvl
    pytest.skip("no level whose next two level-ups change the elite key")


def _first_look_ms(lua, ns):
    R = ns.Router
    side = ns.Nav.EnemySide()
    undo = lua.eval(_VM_CLOCK)(VM_PER_MS, VM_HOOK)
    try:
        clock = lua.eval("function() return debugprofilestop() end")
        a = clock()
        R.HostileAt(1, SPOT[0], SPOT[1], side)
        return clock() - a
    finally:
        undo()


def _drain(lua, ns):
    R = ns.Router
    clock = lua.eval("function() return debugprofilestop() end")
    while R.HasWork():
        R.Pump(clock() + 5, clock)


def test_after_a_level_up_the_next_levels_elite_areas_are_ready():
    lua, ns = _game()
    N, R = ns.Nav, ns.Router
    lvl = _changing_level(lua, ns)
    lua.execute(f"AGPS_LEVEL = {lvl}")
    R.HostileAt(1, SPOT[0], SPOT[1], N.EnemySide())  # (this level's: made already, as by its own play)
    R.WARM, R.SYNC_WALKS = True, False
    try:
        lua.execute(f"AGPS_LEVEL = {lvl + 1}")
        R.HostileAt(1, SPOT[0], SPOT[1], N.EnemySide())  # (the first level-up's: made, as by the login's warm-up)
        N.OnLevelUp()  # (a moment after PLAYER_LEVEL_UP: the game's level is new)
        _drain(lua, ns)
        lua.execute(f"AGPS_LEVEL = {lvl + 2}")  # (the next level-up)
        took = _first_look_ms(lua, ns)
    finally:
        R.WARM, R.SYNC_WALKS = False, True
    print(f"first look after the level-up: {took:.2f} ms")
    assert took < FIRST_LOOK_MS, f"the new level's guards first looked at took {took:.1f} ms on the slow client"


def test_the_logins_warm_up_makes_the_next_levels_ready():
    lua, ns = _game()
    N, R = ns.Nav, ns.Router
    lvl = _changing_level(lua, ns)
    lua.execute(f"AGPS_LEVEL = {lvl}")
    R.WARM, R.SYNC_WALKS = True, False
    try:
        assert R.WarmUp(1, SPOT[0], SPOT[1])
        _drain(lua, ns)
        lua.execute(f"AGPS_LEVEL = {lvl + 1}")
        took = _first_look_ms(lua, ns)
    finally:
        R.WARM, R.SYNC_WALKS = False, True
    assert took < FIRST_LOOK_MS, f"the first level-up's guards first looked at took {took:.1f} ms on the slow client"


def test_the_same_guards_either_way():
    lua, ns = _game()
    N, R = ns.Nav, ns.Router
    lvl = _changing_level(lua, ns)
    lua.execute(f"AGPS_LEVEL = {lvl}")
    pts = [(SPOT[0] + dx, SPOT[1] + dy) for dx in range(-3000, 3001, 250) for dy in range(-3000, 3001, 250)]
    lua.execute(f"AGPS_LEVEL = {lvl + 1}")
    side = N.EnemySide()
    want = [bool(R.HostileAt(1, x, y, side)) for x, y in pts]  # (made at once)
    lua2, ns2 = _game()
    lua2.execute(f"AGPS_LEVEL = {lvl}")
    ns2.Router.WarmNextElites(1)  # (made ahead)
    lua2.execute(f"AGPS_LEVEL = {lvl + 1}")
    assert ns2.Nav.EnemySide() == side
    assert [bool(ns2.Router.HostileAt(1, x, y, side)) for x, y in pts] == want
    assert any(want)
