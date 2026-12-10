"""Skip nodes reached in the last 10 minutes (1.4.9; Nav's N.FarmSkipCooling, the option gps.farmNodeCooldown).

Kooki3z 2026-12-06: "add a off by default 10 min timer to not route to a farming node that was reached in the last 10
minutes". Through the whole addon as the game runs it (gameharness), the loop made by drawing an area and by the whole
zone's right-click, in the GPS window and the game's world map; the clock (`time()`) mocked:
- off (the default): the loop goes round as before, nothing remembered;
- on: a node reached is passed by for 10 minutes, then routed to again;
- every node cooling down: the one ready soonest is next, said once, and reaching it early doesn't spin the loop;
- a /reload keeps the timers (saved in ns.db.farmReached), and old ones are pruned.
"""

import pytest

pytest.importorskip("lupa.lua51")

from test_farming_area_draw import (INSIDE, _draw_with_mouse, _prints, _start, _start_drawing,  # noqa: E402
                                    _tick)
from test_flight_reload import DUMP  # noqa: E402

COOL = 600
T0 = 1_800_000_000
CLOCK = f"AGPS_NOW = {T0}; time = function() return AGPS_NOW end"
ALL_COOL = "All farming nodes were reached recently. The next one is ready in {} min."


def _clock(lua, seconds=None):
    if seconds is None:
        lua.execute(CLOCK)
    else:
        lua.execute(f"AGPS_NOW = AGPS_NOW + {seconds}")


def _game(world_map=False, on=True):
    lua, ns = _start(False, world_map)
    _clock(lua)
    if on:
        ns.settings.gps.farmNodeCooldown = True
    return lua, ns


def _drawn_loop(lua, ns):
    _start_drawing(lua, ns)
    _draw_with_mouse(lua, ns)


def _zone_loop(lua, ns):
    assert ns.GPS.FarmWholeZone()
    assert ns.Farm.StartPlan()  # (the zone's window: Start Farming, every item on All)


def _keys(ns):
    return [str(ns.Nav.NodeKey(d)) for d in ns.Nav.stops.values()]


def _names(ns):
    return [str(d.name) for d in ns.Nav.stops.values()]


def _reach(lua, ns, frames=3):
    """The player walks onto the loop's next node (its own arrival): the key reached."""
    d = ns.Nav.stops[1]
    key = str(ns.Nav.NodeKey(d))
    lua.execute(f"AGPS_POS = {{ {d.x}, {d.y}, {d.cont} }}")
    for _ in range(frames):
        _tick(lua, ns)
    return key


def _the_loop(lua, ns, how):
    (_drawn_loop if how == "drawn" else _zone_loop)(lua, ns)
    assert ns.Nav.loop and len(ns.Nav.stops) >= len(INSIDE)


def test_the_option_is_off_by_default_and_a_control_in_options():
    lua, ns = _start(False, False)
    assert ns.settings.gps.farmNodeCooldown is False
    ns.Options.Show()
    keys = [str(c.key) for c in ns.Options.settingControls.values()]
    assert keys.count("farmNodeCooldown") == 1
    assert str(ns.Options.NEW_TAGS.farmNodeCooldown) == "1.4.9"


@pytest.mark.parametrize("how", ["drawn", "zone"])
def test_off_the_loop_goes_round_as_before_and_nothing_is_remembered(how):
    lua, ns = _game(on=False)
    _the_loop(lua, ns, how)
    start = _keys(ns)
    n = len(start)
    for k in range(n):
        reached = _reach(lua, ns)
        assert reached == start[k]
        assert _keys(ns) == start[k + 1:] + start[:k + 1]  # (reached: to the end, on to the next)
        _clock(lua, 20)
    # round once in 20 s a node: the first one again, routed to at once (no 10-minute wait)
    assert _keys(ns) == start
    assert _reach(lua, ns) == start[0]
    assert _keys(ns) == start[1:] + start[:1]
    assert ns.db.farmReached is None


@pytest.mark.parametrize("world_map", [False, True], ids=["window", "world-map"])
@pytest.mark.parametrize("how", ["drawn", "zone"])
def test_on_a_node_reached_is_passed_by_for_ten_minutes_then_routed_to_again(how, world_map):
    lua, ns = _game(world_map)
    N = ns.Nav
    _the_loop(lua, ns, how)
    first = _keys(ns)[0]
    _reach(lua, ns)
    assert ns.db.farmReached[first] == T0
    assert N.FarmCoolLeft(N.stops[len(N.stops)]) == COOL
    assert _keys(ns)[-1] == first
    # the loop made again from the same spot (the first node the nearest): passed by, the next one first
    _clock(lua, 60)
    N.Clear()
    _the_loop(lua, ns, how)
    keys = _keys(ns)
    assert keys[0] != first and first in keys
    assert keys[-1] == first, "the node cooling down isn't left till last"
    assert N.dest and str(N.NodeKey(N.dest)) == keys[0]
    for _ in range(40):  # (its route worked out, to the next node)
        _tick(lua, ns, 0.5)
        if N.route and not N.route.pending:
            break
    assert N.route and not N.route.pending
    # 10 minutes after it was reached: ready, the nearest again, first
    _clock(lua, COOL - 60)
    assert N.FarmCoolLeft(N.stops[len(N.stops)]) is None
    N.Clear()
    lua.execute(f"AGPS_POS = {{ {ns.Tutorial.Here()[0]}, {ns.Tutorial.Here()[1]}, {ns.Tutorial.Here()[2]} }}")
    _the_loop(lua, ns, how)
    assert _keys(ns)[0] == first


def test_every_node_cooling_down_waits_for_the_soonest_said_once_without_spinning():
    lua, ns = _game()
    N = ns.Nav
    _drawn_loop(lua, ns)
    start = _keys(ns)
    said = _prints(lua)
    for _ in start:  # (round them all, 30 s apart)
        _reach(lua, ns)
        _clock(lua, 30)
    # every one cooling down: the first reached is ready soonest, next; said once
    assert _keys(ns) == start
    left = N.FarmCoolLeft(N.stops[1])
    assert left == COOL - 30 * len(start)
    want = ALL_COOL.format(-(-(left + 30) // 60))  # (said at the last one reached, 30 s before now)
    assert said() == [want]
    # walking onto it early: not reached, the loop doesn't turn, nothing said again, the route not made again
    _reach(lua, ns, frames=1)
    v = N.Version()
    for _ in range(20):
        _tick(lua, ns)
    assert N.Version() == v and _keys(ns) == start and said() == [want]
    assert ns.db.farmReached[start[0]] == T0  # (not stamped again)
    # ready: reached there, on to the next (also ready soonest of the rest)
    _clock(lua, left)
    _tick(lua, ns)
    assert _keys(ns) == start[1:] + start[:1]
    assert ns.db.farmReached[start[0]] == T0 + 30 * len(start) + left
    assert said() == [want]  # (still all cooling: not said again)


def test_one_node_ready_again_ends_the_wait_and_says_it_again_next_time():
    lua, ns = _game()
    N = ns.Nav
    _drawn_loop(lua, ns)
    start = _keys(ns)
    said = _prints(lua)
    for _ in start:
        _reach(lua, ns)
    assert len(said()) == 1
    _clock(lua, COOL)  # (all ready again)
    _reach(lua, ns)
    assert N.farmAllCool is None
    assert len(said()) == 1


def test_turning_it_on_mid_loop_moves_on_from_a_node_cooling_down():
    lua, ns = _game()
    N = ns.Nav
    _drawn_loop(lua, ns)
    start = _keys(ns)
    _reach(lua, ns)  # (start[0] reached, on)
    ns.settings.gps.farmNodeCooldown = False
    for _ in start[1:]:
        _reach(lua, ns)  # (round the rest, off: not remembered)
    assert _keys(ns)[0] == start[0] and list(ns.db.farmReached.keys()) == [start[0]]
    ns.settings.gps.farmNodeCooldown = True
    N.FarmCooldownTurnedOn()
    assert _keys(ns) == start[1:] + start[:1]


def _reload(lua, ns, gap):
    """A /reload `gap` seconds on: the saved variables written and the addon loaded again from them."""
    from azerothgps.gameharness import start
    lua.eval("AGPS_FIRE")("PLAYER_LOGOUT")
    text = lua.execute(DUMP)()
    now = int(lua.eval("AGPS_NOW")) + gap
    pos = lua.eval("AGPS_POS")
    lua2, ns2 = start(saved=text, pre=f"AGPS_NOW = {now}; time = function() return AGPS_NOW end")
    lua2.execute(f"AGPS_POS = {{ {pos[1]}, {pos[2]}, {pos[3]} }}")
    return lua2, ns2


@pytest.mark.parametrize("world_map", [False, True], ids=["window", "world-map"])
def test_a_reload_keeps_the_timers(world_map):
    lua, ns = _game(world_map)
    _drawn_loop(lua, ns)
    start = _keys(ns)
    _reach(lua, ns)
    _reach(lua, ns)
    _clock(lua, 120)
    lua2, ns2 = _reload(lua, ns, 30)
    N = ns2.Nav
    assert ns2.settings.gps.farmNodeCooldown is True
    assert ns2.db.farmReached[start[0]] == T0 and ns2.db.farmReached[start[1]] == T0
    assert N.loop and _keys(ns2) == start[2:] + start[:2]  # (the loop as it was)
    d0 = next(d for d in N.stops.values() if str(N.NodeKey(d)) == start[0])
    assert N.FarmCoolLeft(d0) == COOL - 150
    # the area drawn again: those two still passed by
    N.Clear()
    lua2.execute(f"AGPS_POS = {{ {d0.x}, {d0.y}, {d0.cont} }}")
    _tick(lua2, ns2)
    _drawn_loop(lua2, ns2)
    keys = _keys(ns2)
    assert keys[0] not in start[:2] and set(keys[-2:]) == set(start[:2])


def test_old_timers_are_pruned_and_the_store_goes_when_empty():
    lua, ns = _game()
    N = ns.Nav
    ns.db.farmReached = lua.eval(f"""{{ ["0:1:1"] = {T0 - COOL - 1}, ["0:2:2"] = {T0 - COOL}, ["0:3:3"] = {T0 - 60},
      ["0:4:4"] = "x", ["0:5:5"] = {T0 + 100000} }}""")
    N.Restore()  # (at login)
    assert dict(ns.db.farmReached.items()) == {"0:3:3": T0 - 60}
    # reaching a node prunes too: the one now old gone, the new one in
    _clock(lua, COOL - 30)
    _drawn_loop(lua, ns)
    key = _reach(lua, ns)
    assert dict(ns.db.farmReached.items()) == {key: T0 + COOL - 30}
    _clock(lua, COOL)
    N.PruneFarmReached()
    assert ns.db.farmReached is None
    # (a reload's prune of a store that was all old: gone, the saved variables' key with it)
    ns.db.farmReached = lua.eval(f"{{ ['0:1:1'] = {T0} }}")
    N.Restore()
    assert ns.db.farmReached is None


def test_the_new_strings_are_in_every_language():
    from azerothgps.paths import ADDON_DIR
    loc = ADDON_DIR / "Locales"
    for code in ("deDE", "esES", "esMX", "frFR", "itIT", "koKR", "ptBR", "ruRU", "zhCN", "zhTW"):
        text = (loc / f"{code}.lua").read_text(encoding="utf-8")
        for s in ("Skip nodes reached recently",  # (1.4.10: how long a choice, test_farming_respawn_loop_nodes)
                  "All farming nodes were reached recently. The next one is ready in %d min."):
            assert f'L["{s}"] = "' in text, (code, s)
        assert text.count("%d") >= 1


@pytest.mark.parametrize("world_map", [False, True], ids=["window", "world-map"])
def test_the_herbs_ore_and_farming_flyout_turns_it_on_and_off(world_map):
    """Option A's right-click panel on Herbs, Ore and Farming (MenuFlyouts.lua): its line is Options' own control."""
    lua, ns = _game(world_map, on=False)
    G, st = ns.GPS, ns.settings.gps
    assert "farmNodeCooldown" in [str(r.key) for r in G.FlyoutRows("gather").values()]
    b = G.groupOf["gather"].button
    b._scripts.OnClick(b, "RightButton")
    (r,) = [r for r in G.menuFlyout.lines.values() if r.spec and str(r.spec.key) == "farmNodeCooldown"]
    assert r.box._checked is False
    r.box._checked = True  # (the game ticks it, then OnClick)
    r.box._scripts.OnClick(r.box)
    assert st.farmNodeCooldown is True
    assert ns.Options.SettingSpec("farmNodeCooldown").control._checked is True
    r.box._checked = False
    r.box._scripts.OnClick(r.box)
    assert st.farmNodeCooldown is False
