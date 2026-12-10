"""Farming routes, 1.4.10 (item 246, idea from Gathering Guide Forever by cjber; ideas only, none of its code):

- "Node respawn time" (gps.farmRespawnMin: 5, 10, 15, 20 or 30 minutes, 10 by default): how long "Skip nodes reached
  recently" (gps.farmNodeCooldown) passes a reached node by (Nav's N.FarmCooldownSec);
- "Only the loop's nodes while farming" (gps.farmLoopNodesOnly, on by default): while a farming loop runs, the map's
  herbs and ore are its own nodes only (Nav's N.LoopNodeKeys, asked by Layers' Lay.Marks), in the GPS window and the
  game's world map; the rest come back when the loop ends. Worked out when the stops change, never per frame.
"""

import pytest

pytest.importorskip("lupa.lua51")

from test_farming_area_draw import INSIDE, OUTSIDE, _draw_with_mouse, _start, _start_drawing, _tick  # noqa: E402
from test_farming_node_cooldown import T0, _clock, _keys, _reach, _reload  # noqa: E402


def _game(world_map=False, cooldown=True):
    lua, ns = _start(False, world_map)
    _clock(lua)
    ns.settings.gps.farmNodeCooldown = cooldown
    return lua, ns


def _loop(lua, ns):
    _start_drawing(lua, ns)
    _draw_with_mouse(lua, ns)
    assert ns.Nav.loop and len(ns.Nav.stops) == len(INSIDE)


def _node_names(lua, ns):
    """The herb and ore names Layers would draw round the player (the GPS window's, the world map's, the minimap's)."""
    x, y, level = ns.Tutorial.Here()
    marks = lua.eval("function(c, x, y) return AGPS_NS.Layers.Marks(c, x, y, 3000, {}, c) end")(level, x, y)
    return sorted(str(m[4]) for m in marks.values() if m[16])


ALL = sorted(n for _, _, n, _ in INSIDE + [OUTSIDE])
LOOP = sorted(n for _, _, n, _ in INSIDE)


def test_the_defaults_and_their_controls():
    lua, ns = _start(False, False)
    st, N, O = ns.settings.gps, ns.Nav, ns.Options
    assert st.farmRespawnMin == 10 and st.farmLoopNodesOnly is True
    assert N.FarmCooldownSec() == 600
    O.Show()
    keys = [str(c.key) for c in O.settingControls.values()]
    for k in ("farmRespawnMin", "farmLoopNodesOnly"):
        assert keys.count(k) == 1, k
        assert str(O.NEW_TAGS[k]) == "1.4.11"  # (held for 1.4.11: ns.FEATURE_FARMING)
    assert keys.index("farmNodeCooldown") < keys.index("farmRespawnMin") < keys.index("farmLoopNodesOnly")


@pytest.mark.parametrize("minutes", [5, 10, 15, 20, 30])
def test_a_reached_node_is_skipped_for_the_chosen_time(minutes):
    lua, ns = _game()
    N = ns.Nav
    ns.settings.gps.farmRespawnMin = minutes
    _loop(lua, ns)
    first = _reach(lua, ns)
    d = next(d for d in N.stops.values() if str(N.NodeKey(d)) == first)
    assert N.FarmCoolLeft(d) == minutes * 60
    _clock(lua, minutes * 60 - 1)
    assert N.FarmCoolLeft(d) == 1
    _clock(lua, 1)
    assert N.FarmCoolLeft(d) is None
    N.PruneFarmReached()
    assert ns.db.farmReached is None  # (the store pruned at the chosen time)


@pytest.mark.parametrize("bad", [0, 7, 45, "x", None])
def test_an_unknown_respawn_time_reads_as_ten_minutes(bad):
    lua, ns = _game()
    ns.settings.gps.farmRespawnMin = bad
    assert ns.Nav.FarmRespawnMin() == 10 and ns.Nav.FarmCooldownSec() == 600


def test_a_shorter_time_chosen_mid_loop_routes_to_a_node_ready_now():
    lua, ns = _game()
    N = ns.Nav
    ns.settings.gps.farmRespawnMin = 30
    _loop(lua, ns)
    start = _keys(ns)
    for _ in start:  # (round them all, 2 minutes apart: every one cooling down for 30 minutes)
        _reach(lua, ns)
        _clock(lua, 120)
    assert N.farmAllCool
    # 5 minutes chosen in Options: those reached 5 minutes ago or more are ready (the first two), next
    spec = ns.Options.SettingSpec("farmRespawnMin")
    assert spec
    ns.settings.gps.farmRespawnMin = 5
    N.FarmCooldownTurnedOn()
    assert N.FarmCoolLeft(N.stops[1]) is None
    assert not N.farmAllCool


@pytest.mark.parametrize("world_map", [False, True], ids=["window", "world-map"])
def test_only_the_loops_nodes_show_while_it_runs(world_map):
    lua, ns = _game(world_map, cooldown=False)
    assert _node_names(lua, ns) == ALL
    v = ns.Layers.version
    _loop(lua, ns)
    assert ns.Layers.version > v, "the icons aren't gathered again"
    assert _node_names(lua, ns) == LOOP
    # reaching nodes turns the loop round: the same nodes, nothing gathered again
    v = ns.Layers.version
    _reach(lua, ns)
    assert ns.Layers.version == v
    assert _node_names(lua, ns) == LOOP
    for _ in range(5):
        _tick(lua, ns)
    # the route cleared: every node back
    ns.Nav.Clear()
    assert ns.Layers.version > v
    assert _node_names(lua, ns) == ALL


def test_the_option_off_shows_every_node_during_the_loop():
    lua, ns = _game(cooldown=False)
    _loop(lua, ns)
    assert _node_names(lua, ns) == LOOP
    v = ns.Layers.version
    ns.settings.gps.farmLoopNodesOnly = False
    ns.Nav.FarmLoopNodesChanged()
    assert ns.Layers.version > v
    assert _node_names(lua, ns) == ALL
    ns.settings.gps.farmLoopNodesOnly = True
    ns.Nav.FarmLoopNodesChanged()
    assert _node_names(lua, ns) == LOOP


def test_a_single_node_route_or_a_plain_route_hides_nothing():
    lua, ns = _game(cooldown=False)
    x, y, level = ns.Tutorial.Here()
    ns.Nav.SetStops(lua.eval(f"{{ {{ x = {x + 60}, y = {y + 40}, cont = {level}, name = 'Peacebloom' }} }}"))
    assert not ns.Nav.loop
    assert _node_names(lua, ns) == ALL


def test_a_reload_keeps_only_the_loops_nodes():
    lua, ns = _game(cooldown=False)
    _loop(lua, ns)
    _reach(lua, ns)
    lua2, ns2 = _reload(lua, ns, 30)
    assert ns2.Nav.loop
    assert ns2.Nav.LoopNodeKeys() is not None
    assert _node_names(lua2, ns2) == LOOP


def test_the_new_strings_are_in_every_language():
    from azerothgps.paths import ADDON_DIR
    loc = ADDON_DIR / "Locales"
    for code in ("deDE", "esES", "esMX", "frFR", "itIT", "koKR", "ptBR", "ruRU", "zhCN", "zhTW"):
        text = (loc / f"{code}.lua").read_text(encoding="utf-8")
        for s in ("Skip nodes reached recently", "Node respawn time", "Only the loop's nodes while farming",
                  "Farming routes pass by herbs and ore you reached recently, while they respawn. Set how long under Node respawn time.",
                  "How long a farming route passes by a node you reached, while Skip nodes reached recently is on.",
                  "While a farming route runs, the map shows only the herbs and ore it visits. The others come back when it ends."):
            assert f'L["{s}"] = "' in text, (code, s)


@pytest.mark.parametrize("group", ["gather", "herbs", "ore"])
def test_the_herbs_ore_and_farming_flyouts_have_them(group):
    lua, ns = _game(cooldown=False)
    keys = [str(r.key) for r in ns.GPS.FlyoutRows(group).values()]
    assert keys[-3:] == ["farmNodeCooldown", "farmRespawnMin", "farmLoopNodesOnly"]


def test_nothing_is_worked_out_per_frame():
    """The loop's node set is made when the stops change; frames only read it."""
    lua, ns = _game(cooldown=False)
    _loop(lua, ns)
    lua.execute("""
      AGPS_SYNCS = 0
      local f = AGPS_NS.Nav.SyncLoopNodes
      AGPS_NS.Nav.SyncLoopNodes = function(...) AGPS_SYNCS = AGPS_SYNCS + 1 return f(...) end
    """)
    for _ in range(30):
        _tick(lua, ns)
    assert lua.eval("AGPS_SYNCS") == 0
    assert T0  # (the clock as test_farming_node_cooldown's)
