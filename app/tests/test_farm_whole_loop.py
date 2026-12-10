"""The whole farming loop drawn (1.4.10, item 246 idea c; option farmWholeLoop, on by default).

A farming loop routes and draws only the next few stops (Nav.PlannedStops: the next and LOOP_AHEAD more). The rest of
the loop is drawn faintly on a layer of its own (GPSFrame's DrawLoopLegs), laid once when the loop, a leg's way, the
zoom or the turn changes, and slid with the view between (no lines touched per frame). A leg the route already walked
(each new route's legs between two of the loop's stops, G.HarvestLoopLegs; kept by the two nodes' keys) is drawn along
its way, the others as a straight faint line till then: nothing is searched for it. The minimap and the center map draw
only the live legs. In the GPS window and the game's world map. A frame budget: a 60-node loop, the layer laid at most
once while the player walks, the redraws with it no slower than LOOP_COST_RATIO of those without.
"""

import math
import time

import pytest

pytest.importorskip("lupa.lua51")

from test_farming_area_draw import _start, _tick  # noqa: E402
from test_farming_node_cooldown import _clock, _reach  # noqa: E402


def _game(world_map=False, nodes=12, radius=150):
    lua, ns = _start(False, world_map)
    _clock(lua)
    ns.settings.gps.farmNodeCooldown = False
    x, y, level = ns.Tutorial.Here()
    pts = []
    for k in range(nodes):
        a = 2 * math.pi * k / nodes
        pts.append(f"{{ x = {x + radius * math.cos(a):.1f}, y = {y + radius * math.sin(a):.1f}, cont = {level}, "
                   f"name = 'Peacebloom' }}")
    ns.Nav.SetLoop(lua.eval("{" + ", ".join(pts) + "}"), x, y)
    assert ns.Nav.loop and len(ns.Nav.stops) == nodes
    for _ in range(3):
        _tick(lua, ns)
    return lua, ns


def _layer(ns):
    return ns.GPS.LoopLegsState()


def _legs_expected(ns):
    N = ns.Nav
    return len(N.stops) - N.PlannedStops() + 1  # (the legs past the live ones, and the one closing the loop)


@pytest.mark.parametrize("world_map", [False, True], ids=["window", "world-map"])
def test_every_leg_past_the_live_ones_is_drawn_on_its_own_layer(world_map):
    lua, ns = _game(world_map)
    st = _layer(ns)
    assert st and st.shown
    assert st.legs == _legs_expected(ns) and st.straight == st.legs  # (none walked yet: straight, faint)
    assert 0 < st.lines <= ns.GPS.LOOP_LEGS_MAX


def test_the_option_off_or_no_loop_draws_none():
    lua, ns = _game()
    ns.settings.gps.farmWholeLoop = False
    _tick(lua, ns)
    assert not _layer(ns).shown
    ns.settings.gps.farmWholeLoop = True
    _tick(lua, ns)
    assert _layer(ns).shown
    ns.Nav.Clear()
    _tick(lua, ns)
    assert not _layer(ns).shown


def test_legs_the_route_walked_are_kept_and_drawn_along_their_way():
    lua, ns = _game()
    G, N = ns.GPS, ns.Nav
    for _ in range(60):  # (the route to the next stops worked out)
        _tick(lua, ns, 0.25)
        if N.route and not N.route.pending:
            break
    _tick(lua, ns)
    kept = G.LoopLegsCached()
    assert kept >= N.PlannedStops() - 1  # (the live route's legs between two nodes)
    # round the loop past the live ones: the legs walked before are now drawn along their way
    for _ in range(N.PlannedStops()):
        _reach(lua, ns)
        for _ in range(40):
            _tick(lua, ns, 0.25)
            if N.route and not N.route.pending:
                break
    _tick(lua, ns)
    st = _layer(ns)
    assert st.legs == _legs_expected(ns) and st.straight < st.legs


def test_the_cache_goes_with_the_loop():
    lua, ns = _game()
    for _ in range(40):
        _tick(lua, ns, 0.25)
    assert ns.GPS.LoopLegsCached() > 0
    ns.Nav.Clear()
    _tick(lua, ns)
    assert ns.GPS.LoopLegsCached() == 0


def test_the_layer_is_laid_once_and_slid_while_walking():
    """Frame budget: the loop's lines are laid when something changes, never per frame."""
    lua, ns = _game(nodes=60, radius=400)
    G = ns.GPS
    lays = G.LoopLegsState().lays
    x, y, level = ns.Tutorial.Here()
    for k in range(60):  # (walking a few yards a frame, the map following)
        lua.execute(f"AGPS_POS = {{ {x + k * 0.4}, {y}, {level} }}")
        _tick(lua, ns, 0.05)
    st = G.LoopLegsState()
    assert st.lays - lays <= 1, "the loop's layer was laid again while walking"
    assert st.lines <= G.LOOP_LEGS_MAX


def test_turning_the_map_lays_it_at_most_a_few_times_a_second():
    lua, ns = _game(nodes=60, radius=400)
    G = ns.GPS
    ns.settings.gps.rotate = True
    lays = G.LoopLegsState().lays
    for k in range(40):  # (2 s of turning, 20 redraws a second)
        lua.execute(f"GetPlayerFacing = function() return {k * 0.05} end")
        _tick(lua, ns, 0.05)
    assert G.LoopLegsState().lays - lays <= 2 / G.LOOP_REBUILD_GAP + 1


@pytest.mark.timing
def test_a_sixty_node_loop_costs_the_redraws_little():
    """The redraw with the whole loop shown, against the same without it (the layer off): its frames no slower than
    LOOP_COST_RATIO, the laying itself under LOOP_LAY_MS."""
    lua, ns = _game(nodes=60, radius=400)
    G = ns.GPS
    x, y, level = ns.Tutorial.Here()

    def frames(on):
        ns.settings.gps.farmWholeLoop = on
        _tick(lua, ns)
        t0 = time.perf_counter()
        for k in range(80):
            lua.execute(f"AGPS_POS = {{ {x + (k % 20) * 0.4}, {y}, {level} }}")
            G.Redraw()
        return (time.perf_counter() - t0) / 80

    off = min(frames(False) for _ in range(2))
    on = min(frames(True) for _ in range(2))
    assert on <= off * G.LOOP_COST_RATIO + 0.0005, (on, off)
    # laying it: the zoom changed, all 60 legs again
    ns.settings.gps.zoom = ns.settings.gps.zoom * 1.5
    t0 = time.perf_counter()
    G.Redraw()
    assert (time.perf_counter() - t0) * 1000 < G.LOOP_LAY_MS + off * 1000 * 3


def test_the_minimap_square_draws_only_the_live_legs():
    lua, ns = _game()
    lua.execute("AGPS_NS.GPS.MinimapMode = function() return true end")
    _tick(lua, ns)
    assert not _layer(ns).shown


def test_the_option_is_in_options_with_its_new_tag():
    lua, ns = _game()
    assert ns.settings.gps.farmWholeLoop is True
    O = ns.Options
    O.Show()
    keys = [str(c.key) for c in O.settingControls.values()]
    assert keys.count("farmWholeLoop") == 1 and str(O.NEW_TAGS.farmWholeLoop) == "1.4.11"  # (held for 1.4.11: ns.FEATURE_FARMING)
