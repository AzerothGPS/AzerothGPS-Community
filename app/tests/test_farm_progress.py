"""A farming route's progress bar (1.4.10, item 246 idea a; idea from Gathering Guide Forever by cjber, ideas only).

FarmSession.lua: while a farming loop runs, a session counts the nodes gathered (the gathering cast's
UNIT_SPELLCAST_SUCCEEDED, as Layers saves the node; never the combat log) and the items the loot window shows right
after (LOOT_OPENED), and the loop's stops reached (the place in the loop, the lap). It lives as long as the loop and
is saved with the stops (a /reload keeps it). GPSFrame's G.LayoutFarmBar shows it in the directions: the place in the
loop over a thin gold bar, the nodes, minutes and nodes an hour under it. Through the whole addon (gameharness), in
the GPS window and the game's world map.
"""

import pytest

pytest.importorskip("lupa.lua51")

from test_farming_area_draw import INSIDE, _draw_with_mouse, _start, _start_drawing, _tick  # noqa: E402
from test_farming_node_cooldown import _clock, _reach, _reload  # noqa: E402

LOOT = """
  AGPS_LOOT = nil
  GetNumLootItems = function() return AGPS_LOOT and #AGPS_LOOT or 0 end
  GetLootSlotType = function(i) return 1 end
  GetLootSlotInfo = function(i) local s = AGPS_LOOT[i] return s.icon, s.name, s.n, nil, 1, false, false end
  GetLootSlotLink = function(i) local s = AGPS_LOOT[i]
    return s.id and ("|cffffffff|Hitem:" .. s.id .. "::::::::|h[" .. s.name .. "]|h|r") or nil end
"""


def _game(world_map=False):
    lua, ns = _start(False, world_map)
    _clock(lua)
    lua.execute(LOOT)
    ns.settings.gps.farmNodeCooldown = False
    return lua, ns


def _loop(lua, ns):
    _start_drawing(lua, ns)
    _draw_with_mouse(lua, ns)
    assert ns.Nav.loop and len(ns.Nav.stops) >= len(INSIDE)  # (and the nodes gathered here before, saved)


_casts = [0]


def _gather(lua, name="Copper Vein", spell=2575, loot=(("Copper Ore", 2770, 2),)):
    """A gathering cast on `name` that succeeds, then its loot window (`loot`: (item, id, count) each)."""
    _casts[0] += 1
    guid = f"Cast-farm-{_casts[0]}"
    slots = ", ".join(f"{{ icon = 1, name = '{n}', id = {i or 'nil'}, n = {c} }}" for n, i, c in loot)
    lua.execute(f"""
      AGPS_FIRE("UNIT_SPELLCAST_SENT", "player", "{name}", "{guid}", {spell})
      AGPS_FIRE("UNIT_SPELLCAST_SUCCEEDED", "player", "{guid}", {spell})
      AGPS_LOOT = {{ {slots} }}
      AGPS_FIRE("LOOT_OPENED")
      AGPS_LOOT = nil
    """)


def _bar(lua, ns):
    for _ in range(2):
        _tick(lua, ns)
    b = ns.GPS.farmBar
    if not (b and b.IsShown(b)):
        return None
    return str(b.top.GetText(b.top)), str(b.bottom.GetText(b.bottom))


@pytest.mark.parametrize("world_map", [False, True], ids=["window", "world-map"])
def test_the_bar_shows_the_place_in_the_loop_and_the_nodes_gathered(world_map):
    lua, ns = _game(world_map)
    F = ns.Farm
    assert _bar(lua, ns) is None and F.Session() is None
    _loop(lua, ns)
    assert F.Session() and F.Session().size == len(INSIDE)
    assert _bar(lua, ns) == ("Lap 1: node 1 of 4", "Gathered 0 in 0 min")
    _gather(lua)
    _gather(lua, "Peacebloom", 2366, (("Peacebloom", 2447, 1), ("Silverleaf", 765, 1)))
    _gather(lua)
    s = F.Session()
    assert s.nodes == 3
    assert F.ItemCount(2770) == 4 and F.ItemCount(2447) == 1 and F.ItemCount(765) == 1
    assert _bar(lua, ns) == ("Lap 1: node 1 of 4", "Gathered 3 in 0 min")
    _clock(lua, 30 * 60)  # (half an hour on: 3 nodes, 6 an hour)
    assert _bar(lua, ns) == ("Lap 1: node 1 of 4", "Gathered 3 in 30 min (6 an hour)")


def test_reaching_the_loops_stops_moves_the_place_and_the_lap():
    lua, ns = _game()
    F = ns.Farm
    _loop(lua, ns)
    for k in range(1, len(INSIDE)):
        _reach(lua, ns)
        assert _bar(lua, ns)[0] == f"Lap 1: node {k + 1} of 4"
        assert abs(F.Row().frac - k / 4) < 1e-9
    _reach(lua, ns)
    assert _bar(lua, ns)[0] == "Lap 2: node 1 of 4"
    assert F.Row().frac == 0


def test_the_rate_waits_for_a_minute_of_farming():
    lua, ns = _game()
    _loop(lua, ns)
    _gather(lua)
    _clock(lua, 10)  # (one node in 10 s isn't 360 an hour)
    assert _bar(lua, ns)[1] == "Gathered 1 in 0 min"
    _clock(lua, 50)
    assert _bar(lua, ns)[1] == "Gathered 1 in 1 min (60 an hour)"


def test_a_reload_keeps_the_session():
    lua, ns = _game()
    _loop(lua, ns)
    _gather(lua)
    _gather(lua)
    _reach(lua, ns)
    _clock(lua, 120)
    lua2, ns2 = _reload(lua, ns, 60)
    lua2.execute(LOOT)
    s = ns2.Farm.Session()
    assert s and s.nodes == 2 and s.reached == 1 and ns2.Farm.ItemCount(2770) == 4
    assert _bar(lua2, ns2) == ("Lap 1: node 2 of 4", "Gathered 2 in 3 min (40 an hour)")
    _gather(lua2)
    assert ns2.Farm.Session().nodes == 3


def test_the_session_ends_with_the_loop_and_gathering_without_one_counts_nothing():
    lua, ns = _game()
    F = ns.Farm
    _gather(lua)
    assert F.Session() is None and ns.CharDB().farm is None
    _loop(lua, ns)
    _gather(lua)
    assert F.Session().nodes == 1
    ns.Nav.Clear()
    assert F.Session() is None and ns.CharDB().farm is None
    assert _bar(lua, ns) is None
    # (a plain route to one node: no loop, no bar)
    x, y, level = ns.Tutorial.Here()
    ns.Nav.SetStops(lua.eval(f"{{ {{ x = {x + 60}, y = {y + 40}, cont = {level}, name = 'Peacebloom' }} }}"))
    _gather(lua)
    assert F.Session() is None and _bar(lua, ns) is None


def test_a_new_loop_starts_a_new_session():
    lua, ns = _game()
    _loop(lua, ns)
    _gather(lua)
    assert ns.Farm.Session().nodes == 1
    ns.Nav.Clear()
    _loop(lua, ns)
    assert ns.Farm.Session().nodes == 0


def test_the_bars_text_is_set_only_when_it_changes():
    """Nothing per frame: the row is made again on a count or a minute; the frames only place it."""
    lua, ns = _game()
    _loop(lua, ns)
    _bar(lua, ns)
    b = ns.GPS.farmBar
    lua.execute("""
      AGPS_BAR_SETS = 0
      local b = AGPS_NS.GPS.farmBar
      for _, t in ipairs({ b.top, b.bottom }) do
        local set = t.SetText
        t.SetText = function(...) AGPS_BAR_SETS = AGPS_BAR_SETS + 1 return set(...) end
      end
    """)
    row = ns.Farm.Row()
    for _ in range(40):
        _tick(lua, ns)
    assert lua.eval("AGPS_BAR_SETS") == 0 and lua.eval("rawequal")(ns.Farm.Row(), row)
    _gather(lua)
    _bar(lua, ns)
    assert lua.eval("AGPS_BAR_SETS") == 2
    assert lua.eval("rawequal")(b, ns.GPS.farmBar)  # (made once)


def test_loot_without_a_gathering_cast_isnt_counted():
    lua, ns = _game()
    _loop(lua, ns)
    lua.execute("""
      AGPS_LOOT = { { icon = 1, name = 'Linen Cloth', id = 2589, n = 3 } }
      AGPS_FIRE("LOOT_OPENED")
      AGPS_LOOT = nil
    """)
    assert ns.Farm.ItemCount(2589) == 0 and ns.Farm.Session().nodes == 0


def test_the_new_strings_are_in_every_language():
    from azerothgps.paths import ADDON_DIR
    loc = ADDON_DIR / "Locales"
    for code in ("deDE", "esES", "esMX", "frFR", "itIT", "koKR", "ptBR", "ruRU", "zhCN", "zhTW"):
        text = (loc / f"{code}.lua").read_text(encoding="utf-8")
        for s in ("Lap %d: node %d of %d", "Gathered %d in %d min (%d an hour)", "Gathered %d in %d min"):
            assert f'L["{s}"] = "' in text, (code, s)


def test_in_a_farming_loop_the_bar_takes_the_more_steps_lines_place():
    """Kooki3z 2026-12-11: "during a farming loop, lets replace this ... 36 more steps line here with the progress bar".
    No "... N more steps" under the stops listed: the bar right there, under the last one, and only once."""
    lua, ns = _game()
    N, G = ns.Nav, ns.GPS
    _loop(lua, ns)
    _bar(lua, ns)
    steps = N.Steps()
    assert len(steps) > 3  # (more than the three listed: a normal route would say "... N more steps")
    assert "more step" not in str(N.StepsText(3))
    for _ in range(3):
        _tick(lua, ns)
    st = G.stepsText
    assert "more step" not in str(st.GetText(st) or "")
    b = G.farmBar
    assert b.IsShown(b)
    pt = b._pts["TOPLEFT"]
    # (right under the directions' last line (the steps', or the status's with them folded): the first slot, no row
    # before it)
    assert lua.eval("rawequal")(pt[2], st) or lua.eval("rawequal")(pt[2], G.navText)
    assert pt[3] == "BOTTOMLEFT" and pt[5] == -4, (pt[3], pt[4], pt[5])
    # (its height fixed: the panel doesn't move as it fills)
    assert G.FarmBarInSteps() and G.LayoutGroupRows(b.GetParent(b), st, True) == G.FARM_BAR_H + 4
    bars = [w for w in lua.eval("AGPS_WIDGETS").values() if w.top is not None and w.fill is not None and w._shown
            and lua.eval("rawequal")(w.GetParent(w), b.GetParent(b))]
    assert len(bars) == 1  # (once in the panel; the arrow's directions have their own, Arrow's A.SyncFarmBar)


def test_a_normal_route_still_says_how_many_more_steps():
    lua, ns = _game()
    N = ns.Nav
    x, y, cont = tuple(ns.Geo.PlayerWorld())[:3]
    stops = ", ".join(f"{{ x = {x + 60 * i}, y = {y + 40 * (i % 2)}, cont = {cont}, name = 'Stop {i}' }}" for i in range(1, 7))
    N.SetStops(lua.eval("{ " + stops + " }"), False)
    for _ in range(30):
        _tick(lua, ns)
    assert not N.loop and not N.FarmBarInSteps()
    if len(N.Steps()) > 3:
        assert "more step" in str(N.StepsText(3))
    else:
        pytest.skip("route has too few steps")


# The arrow's directions in the harness: every frame's bottom is 100 (wowmock), so no room for a row. The panel's bottom set
# to leave `fit` rows of the arrow's 14 under its text: FillRows' (100 - bottom - 6) / RowH.
def _arrow_rows(lua, ns, fit, times=6):
    lua.execute(f"""
      local A = AGPS_NS.Arrow
      A.dir.GetBottom = function() return 100 - 6 - 14 * {fit} - 1 end
      for i = 1, {times} do
        AGPS_T = AGPS_T + 0.5
        A.frame:GetScript("OnUpdate")(A.frame, 0.5)
      end
    """)
    A = ns.Arrow
    return [str(r.GetText(r)) for r in (A.rows[i] for i in range(1, len(A.rows) + 1)) if r._shown]


@pytest.mark.parametrize("world_map", [False, True], ids=["window", "world-map"])
def test_a_farming_loops_arrow_directions_have_the_bar_not_more_stops(world_map):
    """Kooki3z 2026-12-12, his screenshot: the route panel had the bar ("Lap 1: node 1 of 44"), the arrow's directions
    under it still ended "... 40 more stops". There too: the bar in that line's place, once, its place fixed as it
    fills. A normal route's directions keep "... N more stops"."""
    lua, ns = _game(world_map)
    A = ns.Arrow
    _loop(lua, ns)
    assert _bar(lua, ns) == ("Lap 1: node 1 of 4", "Gathered 0 in 0 min")
    # (room for 4 rows: the bar takes 3 of them, one stop listed of the loop's 3 after the next, no "more stops")
    rows = _arrow_rows(lua, ns, 4)
    assert len(rows) == 1 and not any("more stop" in r for r in rows), rows
    b = A.farmBar
    assert b is not None and b._shown and str(b.top.GetText(b.top)) == "Lap 1: node 1 of 4"
    assert str(b.bottom.GetText(b.bottom)) == "Gathered 0 in 0 min"
    pt = b._pts["TOPLEFT"]
    assert lua.eval("rawequal")(pt[2], A.farmUnder) and pt[3] == "BOTTOMLEFT" and pt[5] == -6 - 14, pt
    bars = [w for w in lua.eval("AGPS_WIDGETS").values() if w.top is not None and w.fill is not None and w._shown
            and lua.eval("rawequal")(w.GetParent(w), A.dir)]
    assert len(bars) == 1
    # (gathering fills it: its text new, its place the same; not placed again while the rows above stay)
    calls = []
    real = b.SetPoint
    b.SetPoint = lambda *a: calls.append(a) or real(*a)
    _gather(lua)
    _arrow_rows(lua, ns, 4)
    assert str(b.bottom.GetText(b.bottom)).startswith("Gathered 1 in") and b._shown
    assert calls == [] and b._pts["TOPLEFT"][5] == -6 - 14
    # (room for every stop: all listed, the bar under the last)
    rows = _arrow_rows(lua, ns, 12)
    assert len(rows) == len(ns.Nav.stops) - 1 and not any("more stop" in r for r in rows)
    assert b._shown and b._pts["TOPLEFT"][5] == -6 - 14 * len(rows)
    # (no room for the bar: the line as before)
    _arrow_rows(lua, ns, 2)
    assert not b._shown
    # (the loop ended: gone)
    ns.Nav.Clear()
    _arrow_rows(lua, ns, 4)
    assert not b._shown


def test_a_normal_routes_arrow_directions_still_say_more_stops():
    lua, ns = _game()
    N = ns.Nav
    x, y, cont = tuple(ns.Geo.PlayerWorld())[:3]
    stops = ", ".join(f"{{ x = {x + 60 * i}, y = {y + 40 * (i % 2)}, cont = {cont}, name = 'Stop {i}' }}" for i in range(1, 7))
    N.SetStops(lua.eval("{ " + stops + " }"), False)
    for _ in range(30):
        _tick(lua, ns)
    assert not N.loop and not N.FarmBarInSteps()
    rows = _arrow_rows(lua, ns, 4)
    assert len(rows) == 4 and "more stops" in rows[-1], rows
    assert ns.Arrow.farmBar is None or not ns.Arrow.farmBar._shown


def test_a_farming_loops_compact_panel_has_the_bar_not_more_steps():
    """The panel detached and sized by its corner (G.NavFixed): its own fit of the steps, the bar in the "... N more
    steps" place there too, kept while the bar alone fits."""
    lua, ns = _game()
    G, st = ns.GPS, ns.settings.gps
    _loop(lua, ns)
    st.navPanelDetached, st.stepsCollapsed = True, False
    G.ApplySettings()
    G.SizeNavDetached(300, 12 + 2 * 12 + 4 - 2 + 14 * 4 + G.FARM_BAR_H + 4)
    G.navPanelSig = None
    for _ in range(3):
        _tick(lua, ns)
    assert G.NavFixed() and G.FarmBarInSteps()
    assert "more step" not in str(G.stepsText.GetText(G.stepsText) or "")
    assert "more stops round the loop" not in str(G.stepsText.GetText(G.stepsText) or "")
    assert G.farmBar._shown

