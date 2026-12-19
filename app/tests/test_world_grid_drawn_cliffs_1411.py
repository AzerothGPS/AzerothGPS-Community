"""The player's own cliff walls on the world grid (1.4.11; found by running test_fall_spells, test_spell_jumping and
test_immune_jumps with AGPS_TEST_WORLD_GRID=1, the players' routing, which CI doesn't): with the grid on,

- Passability's drop limit (its cliffs' ways down, the ground's and the drawn walls') was set by the Router's own
  RouteOne alone: Router.TRACK_DROP_MAX (14 yd) till a Router route had run, so a 50 yd drawn cliff with Slow Fall
  walked round its end, and the first trip after a login off Un'Goro's rim too (WorldGrid.Costs sets it now);
- the grid's walk down it was plain walks, no drop: no "Cast Slow Fall, then jump down" (Router.Route marks the drawn
  cliffs' drops on the grid's walk, Router.MarkBigDrops' `wallsOnly`);
- a wall edited in place (its points or heights, as many tracks as before) kept the grid's walks found before (its
  cost key has the tracks' count; Record.Changed forgets them now, WorldGrid.ForgetRoutes);
- the jump planner's ban of a jump down a drawn cliff reached 10 yd along it, not its 150 (Nav.JumpBannedAlong's
  `line`): the grid crossed the same cliff 23 yd over and the planner decided it again.

Each test turns the world grid on itself, so CI (grid off) runs them too."""

import pytest

pytest.importorskip("lupa")

from test_fall_spells import FEATHERS, HIGH, LOW, MAGE, NO_FEATHERS, WALL, drop_step, kinds  # noqa: E402

WALL_DEEP = WALL.replace("cl = { 80, 80, 80 }", "cl = { 280, 280, 280 }")  # (250 yd: past Slow Fall's 196)


@pytest.fixture
def grid_cliff():
    from azerothgps.gameharness import start

    lua, ns = start()
    ns.WorldGrid.Set(True)
    # (no mob camps: the Stormsnouts and Hecklefangs by the wall (levels 18-20) are 4 over the harness's 14, and 1.4.16
    # keeps a walk out of their aggro reach, 160.8 yd down for 150; this is the cliff's way down alone)
    packed = ns.MobAreasPacked
    ns.MobAreasPacked = ""
    ns.db.tracks = lua.eval(WALL)
    ns.Passability.RefreshWalls()

    def be(*code):
        for c in code:
            lua.execute(c)
        ns.FallSpells.Refresh()
        ns.Router.Reset()

    def route(a=HIGH, b=LOW):
        ns.Router.Reset()
        return ns.Router.Route(1, *a, *b, lua.table(offroad=True))

    yield lua, ns, be, route
    ns.db.tracks = lua.eval("{}")
    ns.MobAreasPacked = packed
    ns.Passability.RefreshWalls()
    ns.WorldGrid.Set(False)


def test_slow_fall_goes_down_a_drawn_cliff_on_the_world_grid_and_says_to_cast(grid_cliff):
    lua, ns, be, route = grid_cliff
    be(MAGE, NO_FEATHERS)
    r = route()
    assert r.worldGrid and r.length > 200  # (no feathers: round the wall's end)
    be(FEATHERS)
    r = route()
    assert r.worldGrid and r.length < 160, r.length
    assert ns.Router.KIND_DROP in kinds(r)
    m, text = drop_step(lua, ns, r)
    assert m is not None and abs(m.dropYd - 50) < 1, m and m.dropYd
    assert "Cast Slow Fall" in text and "jump down" in text, text
    assert route(LOW, HIGH).length > 200  # (never up it)


def test_a_wall_edited_in_place_is_routed_again_on_the_world_grid(grid_cliff):
    """The same one track, its heights changed (the dev editor's Edit Wall, then Record.Changed as after any edit): the
    grid's walk down the 50 yd cliff is not kept for the 250 yd one."""
    lua, ns, be, route = grid_cliff
    be(MAGE, FEATHERS)
    assert route().length < 160
    ns.db.tracks = lua.eval(WALL_DEEP)
    ns.Record.Changed()
    be()
    r = route()
    assert r.length > 200 and ns.Router.KIND_DROP not in kinds(r), r.length


def test_a_planner_ban_reaches_along_the_drawn_cliff_it_is_on(grid_cliff):
    """An auto ban (the spell-jump planner's) whose top is on a drawn cliff reaches its whole r along that wall; a spot
    ban (Avoid This Jump) its 10 yd; another wall 100 yd off is never reached by the line rule."""
    lua, ns, be, route = grid_cliff
    N = ns.Nav
    line = lua.eval("{ -1580,-2000, -1500,-2000, -1420,-2000 }")
    other = lua.eval("{ -1580,-2100, -1500,-2100, -1420,-2100 }")
    try:
        N.jumpBans = lua.eval("{ { cont = 1, x = -1540, y = -2000, auto = 'k', r = 150 } }")
        assert N.JumpBannedAlong(1, -1500, -2000, -1420, -2000, line)  # (40 yd along it: the same cliff)
        assert not N.JumpBannedAlong(1, -1500, -2000, -1420, -2000)  # (no line: the spot's 10 yd, as before)
        assert not N.JumpBannedAlong(1, -1500, -2100, -1420, -2100, other)  # (not on that wall)
        N.jumpBans = lua.eval("{ { cont = 1, x = -1540, y = -2000 } }")
        assert not N.JumpBannedAlong(1, -1500, -2000, -1420, -2000, line)  # (Avoid This Jump: its spot only)
    finally:
        N.jumpBans = lua.eval("{}")


def test_the_first_trip_after_a_login_off_un_goro_s_rim_with_slow_fall():
    """A fresh session, no route worked out yet (no Router.RouteOne to set Passability's drop limit): the world grid's
    trip off Un'Goro's rim with Slow Fall and feathers goes down it (test_spell_jumping's, which passed only after other
    trips; alone it walked 1,154 yd round)."""
    from azerothgps.gameharness import start
    from test_spell_jumping import UNGORO_RIM, UNGORO_RIVER, drops

    lua, ns = start()
    N, st = ns.Nav, ns.settings.gps
    ns.WorldGrid.Set(True)
    try:
        st.zoom, st.fastestOrder = 300, False
        ns.CharDB().faction = "Horde"
        lua.execute(MAGE)
        lua.execute("GetItemCount = function(id) return id == 17056 and 5 or 0 end")
        ns.FallSpells.Refresh()
        ns.Router.Reset()
        lua.execute(f"AGPS_MAP = 1413 AGPS_POS = {{ {UNGORO_RIM[0]}, {UNGORO_RIM[1]}, 1 }}")
        N.SetStops(lua.eval(f"{{ {{ x = {UNGORO_RIVER[0]}, y = {UNGORO_RIVER[1]}, cont = 1, name = 'stop' }} }}"),
                   False, "red")
        N.Invalidate(True, True)
        ns.GPS.Follow()
        for _ in range(16):
            lua.execute("AGPS_T = AGPS_T + 0.5")
            ns.GPS.Update()
        r = N.route
        assert r.totalYards < 1000 and drops(ns, r) >= 1, r.totalYards
    finally:
        N.Clear()
        ns.WorldGrid.Set(False)
