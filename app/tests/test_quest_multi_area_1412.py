"""A quest whose area is in more than one part (1.4.12, Kooki3z, Stranglethorn Vale's world map: one quest's areas west
of Nesingwary's Expedition and by Kurzen's Compound, "these 2 areas are the same quest but routing only goes to the
quest icon, we need to consider either area that is closest. Also for quest areas that have more than 1 location ...
color code those as a light color like the route's get colored so they match and easily stand out").

* A quest stop goes to the part of its area that costs least from the player (Nav.CheckQuestParts / PickParts), not
  to the quest's icon, once its area's parts are traced (Layers.QuestAreaSpots), whatever made the stop.
* Picked again only when it matters: the player PART_REPICK_YD on, the stops or the areas changed, and never more often
  than every PART_REPICK_GAP seconds; no change for less than PART_GAIN_SECONDS.
* A part the stop was moved into gone (its objective done): into what's left of the area.
* All the parts of such a quest drawn in one light color (its stop's leg color when it's on the route), filled and
  outlined a little more; a one-part area stays the plain blue.

The whole addon (gameharness) with real traced areas: the map's quest blobs, as test_hidden_area_146.py."""

import time

import pytest

pytest.importorskip("lupa.lua51")

SPLIT, SINGLE, SPLIT2, SINGLE2 = 7, 8, 9, 10  # (SPLIT2: another quest in two parts, far corners; SINGLE2: one part)
A_UV, B_UV, ONE_UV = (0.35, 0.35), (0.65, 0.65), (0.5, 0.2)  # (the split quest's two parts; the one-part quest's)
R2 = 0.06 ** 2


@pytest.fixture(scope="module")
def game():
    from azerothgps.gameharness import start
    lua, ns = start()
    ns.Nav.FUN = False
    cdb = ns.CharDB()
    for k in ("rxpFollow", "zygorFollow"):
        cdb[k] = False
    lua.execute(f"""
      AGPS_OLD_QL = C_QuestLog
      AGPS_LOG = {{ {SPLIT}, {SINGLE}, {SPLIT2}, {SINGLE2} }}
      AGPS_DONE = {{}}
      AGPS_OBJ, AGPS_FIN = "0/6 Shadowmaw Panther slain", false
      AGPS_PARTS = {{ {{ {A_UV[0]}, {A_UV[1]} }}, {{ {B_UV[0]}, {B_UV[1]} }} }}
      C_QuestLog = setmetatable({{
        GetQuestsOnMap = function() return {{ {{ questID = {SPLIT}, x = {A_UV[0]}, y = {A_UV[1]} }},
          {{ questID = {SINGLE}, x = {ONE_UV[0]}, y = {ONE_UV[1]} }}, {{ questID = {SPLIT2}, x = 0.2, y = 0.8 }},
          {{ questID = {SINGLE2}, x = 0.5, y = 0.85 }} }} end,
        IsComplete = function(q) return AGPS_DONE[q] == true end,
        IsOnQuest = function() return true end,
        GetQuestObjectives = function(q)
          if q ~= {SPLIT} then return {{ {{ text = "0/1 Page", finished = false }} }} end
          return {{ {{ text = "0/8 Panther slain", finished = false }}, {{ text = AGPS_OBJ, finished = AGPS_FIN }} }}
        end,
        GetTitleForQuestID = function(q) return ({{ [{SPLIT}] = "Panther Mastery", [{SPLIT2}] = "Raptor Mastery" }})[q]
          or "Green Hills" end,
        GetNumQuestLogEntries = function() return #AGPS_LOG, #AGPS_LOG end,
        GetInfo = function(i) return AGPS_LOG[i] and {{ questID = AGPS_LOG[i] }} end,
      }}, {{ __index = AGPS_OLD_QL }})
      AGPS_OLD_BLOB = C_Minimap
      C_Minimap = {{ IsInsideQuestBlob = function(q, u, v)
        if q == {SPLIT} then
          for _, p in ipairs(AGPS_PARTS) do
            if (u - p[1]) ^ 2 + (v - p[2]) ^ 2 <= {R2} then return true end
          end
          return false
        end
        if q == {SPLIT2} then return (u - 0.2) ^ 2 + (v - 0.8) ^ 2 <= 0.0016 or (u - 0.8) ^ 2 + (v - 0.2) ^ 2 <= 0.0016 end
        if q == {SINGLE2} then return (u - 0.5) ^ 2 + (v - 0.85) ^ 2 <= 0.0016 end
        return q == {SINGLE} and (u - {ONE_UV[0]}) ^ 2 + (v - {ONE_UV[1]}) ^ 2 <= 0.0025
      end }}
    """)
    st = ns.settings.gps
    st.layerQuests, st.layerQuestAreas = True, True
    _trace(lua, ns)
    yield lua, ns
    lua.execute("C_QuestLog = AGPS_OLD_QL C_Minimap = AGPS_OLD_BLOB")


def _trace(lua, ns):
    L = ns.Layers
    x, y, c = L.MapToWorld(1411, 0.5, 0.5)
    L.Areas(c, x, y, 1e6, lua.table(1411))
    L.TraceAll()


@pytest.fixture(autouse=True)
def _clear(game):
    yield
    game[1].Nav.Clear()


def _w(ns, uv):
    x, y, c = ns.Layers.MapToWorld(1411, *uv)
    return float(x), float(y), int(c)


def _at(lua, x, y, cont):
    lua.execute(f"AGPS_POS[1], AGPS_POS[2], AGPS_POS[3] = {x}, {y}, {cont}")


def _quest_stop(lua, ns, **extra):
    """A stop as a click on the split quest's map icon makes it (GPSFrame's AddStopAt, then Nav.QuestStop)."""
    x, y, c = _w(ns, A_UV)
    d = lua.table(x=x, y=y, cont=c, name="Panther Mastery", **extra)
    ns.Nav.QuestStop(d, SPLIT)
    return d


def _reset_tints(lua):
    """No colors kept yet (this character's saved ones too)."""
    lua.execute("AGPS_NS.CharDB().questAreaTints = nil AGPS_NS.GPS.areaTintOf = {}")


def _same(lua, a, b):
    return bool(lua.eval("rawequal")(a, b))


def _in(ns, q, d):
    return bool(ns.Layers.AreaContains(q, d.cont, d.x, d.y))


def _now(lua):
    return float(lua.eval("GetTime()"))


def _look(lua, ns, secs):
    """N.CheckQuestParts `secs` seconds on; the picks so far."""
    lua.execute(f"AGPS_T = AGPS_T + {secs}")
    ns.Nav.CheckQuestParts(_now(lua))
    return int(ns.Nav.partLook.picks or 0)


def test_the_split_area_is_traced_in_two_parts_and_the_other_in_one(game):
    lua, ns = game
    L = ns.Layers
    parts = L.QuestAreaSpots(SPLIT)
    assert parts is not None and len(parts) == 2
    assert L.QuestAreaSpots(SINGLE) is None and L.QuestMultiArea(SPLIT) and not L.QuestMultiArea(SINGLE)
    assert len(L.QuestAreaSpots(SINGLE, True)) == 1  # (in one part: its spot, for a stop whose part is gone)
    # (worked out once per change of the areas: the same table again)
    assert _same(lua, L.QuestAreaSpots(SPLIT), parts)
    for p in parts.values():
        assert L.AreaContains(SPLIT, p.cont, p.x, p.y)


def test_a_quest_icon_stop_goes_to_the_part_nearest_the_player(game):
    lua, ns = game
    N = ns.Nav
    bx, by, c = _w(ns, (B_UV[0] + 0.02, B_UV[1] + 0.1))  # (just south of the far part from the icon)
    _at(lua, bx, by, c)
    N.SetStops(lua.table(_quest_stop(lua, ns)))
    d = N.stops[1]
    assert _in(ns, SPLIT, d) and d.parts is None  # (at the quest's icon, in part A, the parts not read yet)
    _look(lua, ns, 10)
    d = N.stops[1]
    assert len(d.parts) == 2 and d.inPart
    b = _w(ns, B_UV)
    assert (d.x - b[0]) ** 2 + (d.y - b[1]) ** 2 < 150 ** 2, "went to the far part, not the near one"
    # (from by part A instead: the icon's part kept, nothing moved)
    N.SetStops(lua.table(_quest_stop(lua, ns)))
    ax, ay, c = _w(ns, (A_UV[0] - 0.02, A_UV[1] - 0.1))
    _at(lua, ax, ay, c)
    _look(lua, ns, 10)
    d = N.stops[1]
    a = _w(ns, A_UV)
    assert (d.x, d.y) == (a[0], a[1]) and not d.inPart


def test_picking_again_is_held_back_until_it_matters(game):
    lua, ns = game
    N = ns.Nav
    bx, by, c = _w(ns, (B_UV[0], B_UV[1] + 0.1))
    _at(lua, bx, by, c)
    N.SetStops(lua.table(_quest_stop(lua, ns)))
    picks = _look(lua, ns, 10)
    assert N.stops[1].inPart
    # (every frame between: nothing, not even a look)
    at = N.partLook.at
    for _ in range(50):
        lua.execute("AGPS_T = AGPS_T + 0.016")
        assert not N.CheckQuestParts(_now(lua))
    assert N.partLook.at == at or N.partLook.at - at < 1.01
    # (walked a little: no pick)
    _at(lua, bx + 40, by, c)
    assert _look(lua, ns, 10) == picks
    # (over by the other part, but too soon after the last pick: none yet)
    ax, ay, _ = _w(ns, (A_UV[0], A_UV[1] - 0.1))
    _at(lua, ax, ay, c)
    lua.execute(f"AGPS_T = AGPS_T + 0.5")
    N.partLook.pickAt = _now(lua)
    assert _look(lua, ns, 1.5) == picks and (N.stops[1].x, N.stops[1].y) != _w(ns, A_UV)[:2]
    # (the gap gone by: picked again, the near part now)
    assert _look(lua, ns, N.PART_REPICK_GAP) == picks + 1
    d = N.stops[1]
    a = _w(ns, A_UV)
    assert (d.x - a[0]) ** 2 + (d.y - a[1]) ** 2 < 150 ** 2
    # (and there it stays: looked at again from the same spot, no flip-flop)
    for _ in range(5):
        _look(lua, ns, N.PART_REPICK_GAP + 1)
    assert (N.stops[1].x, N.stops[1].y) == (d.x, d.y)


def test_no_pick_for_a_turn_in_a_plain_stop_or_a_loop(game):
    lua, ns = game
    N = ns.Nav
    bx, by, c = _w(ns, (B_UV[0], B_UV[1] + 0.1))
    _at(lua, bx, by, c)
    ax, ay, _ = _w(ns, A_UV)
    N.SetStops(lua.table(lua.table(x=ax, y=ay, cont=c, name="Somewhere")))
    _look(lua, ns, 10)
    assert (N.stops[1].x, N.stops[1].y) == (ax, ay)
    N.SetStops(lua.table(lua.table(x=ax, y=ay, cont=c, name="Turn in", quest=SPLIT, turnin=True)))
    _look(lua, ns, 10)
    assert (N.stops[1].x, N.stops[1].y) == (ax, ay) and N.stops[1].parts is None


def test_a_part_gone_moves_the_stop_into_what_is_left(game):
    lua, ns = game
    N, L = ns.Nav, ns.Layers
    bx, by, c = _w(ns, (B_UV[0], B_UV[1] + 0.1))
    _at(lua, bx, by, c)
    N.SetStops(lua.table(_quest_stop(lua, ns)))
    _look(lua, ns, 10)
    assert N.stops[1].inPart and len(N.stops[1].parts) == 2
    try:
        # (part B's objective done: the area traced again, part A alone)
        lua.execute(f"""AGPS_PARTS = {{ {{ {A_UV[0]}, {A_UV[1]} }} }} AGPS_OBJ, AGPS_FIN = "6/6 Shadowmaw Panther slain", true """)
        lua.execute("AGPS_T = AGPS_T + 5")
        _trace(lua, ns)
        assert L.QuestAreaSpots(SPLIT) is None
        _look(lua, ns, 10)
        d = N.stops[1]
        assert d.parts is None and _in(ns, SPLIT, d)
        a = _w(ns, A_UV)
        assert (d.x - a[0]) ** 2 + (d.y - a[1]) ** 2 < 150 ** 2
    finally:
        lua.execute(f"""AGPS_PARTS = {{ {{ {A_UV[0]}, {A_UV[1]} }}, {{ {B_UV[0]}, {B_UV[1]} }} }}
          AGPS_OBJ, AGPS_FIN = "0/6 Shadowmaw Panther slain", false AGPS_T = AGPS_T + 5""")
        _trace(lua, ns)
    assert len(L.QuestAreaSpots(SPLIT)) == 2


def test_several_stops_the_part_on_the_way_is_taken(game):
    """Multi-stop: the split quest's stop between two stops by part B goes to part B (Nav.OrderStops, its parts read
    from the traced areas), with fastest order on or off."""
    lua, ns = game
    N = ns.Nav
    bx, by, c = _w(ns, (B_UV[0], B_UV[1] + 0.1))
    _at(lua, bx, by, c)
    near1 = lua.table(x=bx + 30, y=by, cont=c, name="One")
    near2 = lua.table(x=bx - 30, y=by - 30, cont=c, name="Two")
    N.SetStops(lua.table(near1, _quest_stop(lua, ns), near2))
    _look(lua, ns, 10)
    q = next(N.stops[i] for i in range(1, len(N.stops) + 1) if N.stops[i].quest == SPLIT)
    b = _w(ns, B_UV)
    assert q.inPart and (q.x - b[0]) ** 2 + (q.y - b[1]) ** 2 < 150 ** 2
    # (the fastest order's own choice: OrderStops weighs the parts too)
    N.SetStops(lua.table(_quest_stop(lua, ns), near1, near2))
    N.RefreshQuestParts()
    N.OrderStops(bx, by, c)
    q = next(N.stops[i] for i in range(1, len(N.stops) + 1) if N.stops[i].quest == SPLIT)
    assert (q.x - b[0]) ** 2 + (q.y - b[1]) ** 2 < 150 ** 2


def test_the_shortlist_keeps_the_nearest_parts(game):
    lua, ns = game
    N = ns.Nav
    parts = lua.table(*[lua.table(x=float(100 * k), y=0.0, cont=1) for k in (9, 1, 7, 2, 8, 3)])
    got = sorted(N.PartShortlist(parts, lua.table(x=0.0, y=0.0, cont=1)).values())
    assert got == [2, 4, 6]  # (100, 200 and 300 yd away)
    few = lua.table(lua.table(x=1.0, y=0.0, cont=1), lua.table(x=2.0, y=0.0, cont=1))
    assert sorted(N.PartShortlist(few, lua.table(x=0.0, y=0.0, cont=1)).values()) == [1, 2]


def _draw(lua, ns):
    G = ns.GPS
    G.Redraw()
    lua.execute("AGPS_T = AGPS_T + 5")  # (past the areas' refresh)
    G.Update()


def _drawn_tints(lua, ns):
    """{ quest id: its fills' colors } as drawn: each fill's color matched to the quest whose area holds its middle."""
    G = ns.GPS
    return [G.areaFills[i].agpsTint for i in range(1, int(G.areaFillUsed) + 1)]


def _rgb(c):
    return tuple(round(float(c[i]), 3) for i in (1, 2, 3))


def test_every_quest_area_in_view_gets_its_own_color_one_part_or_more(game):
    """(Kooki3z on 1.4.12's test build: "for all quest areas ... they all should get a unique color, 1 area or not")
    every quest in view its own color, the one-part quests too; a quest's parts share its color."""
    lua, ns = game
    G = ns.GPS
    x, y, c = _w(ns, (0.5, 0.5))
    _at(lua, x, y, c)
    _reset_tints(lua)
    t = G.QuestAreaTints()
    cols = {q: _rgb(t[q]) for q in (SPLIT, SINGLE, SPLIT2, SINGLE2)}
    assert all(t[q] for q in cols)
    assert len(set(cols.values())) == 4, cols  # (no two alike)
    # (Colorized Quest Areas 0.1.2's palette, so the two addons match: mint, peach, lemon, rose first)
    pal = [_rgb(G.AreaTint(k)) for k in range(1, 41)]
    assert pal[:4] == [(0.55, 1.0, 0.7), (1.0, 0.72, 0.5), (1.0, 0.96, 0.6), (1.0, 0.7, 0.8)]
    assert len(G.AREA_TINTS) == 12 and len(set(pal)) == len(pal)  # (past 12: more, never one again)
    for p in pal:
        assert max(p) >= 0.85 and min(p) >= 0.39  # (light, readable over the map)
    # (in quest id order: the lower id the first color)
    assert [cols[q] for q in sorted(cols)] == pal[:4]


def test_two_single_area_quests_get_different_colors(game):
    lua, ns = game
    G = ns.GPS
    x, y, c = _w(ns, (0.5, 0.5))
    _at(lua, x, y, c)
    _reset_tints(lua)
    keep = G.MinimapMode
    try:
        t = G.QuestAreaTints()
        assert ns.Layers.QuestAreaSpots(SINGLE) is None and ns.Layers.QuestAreaSpots(SINGLE2) is None
        assert t[SINGLE] and t[SINGLE2] and _rgb(t[SINGLE]) != _rgb(t[SINGLE2])
        # (drawn so: every fill a palette color, none the old plain blue)
        lua.execute("AGPS_NS.GPS.MinimapMode = function() return false end")
        lua.execute("AGPS_NS.GPS.SetZoom(3000)")
        _draw(lua, ns)
        drawn = {_rgb(f) for f in _drawn_tints(lua, ns)}
        assert _rgb(t[SINGLE]) in drawn and _rgb(t[SINGLE2]) in drawn and (0.45, 0.6, 1.0) not in drawn
    finally:
        G.MinimapMode = keep
        _draw(lua, ns)


def test_colors_are_kept_over_a_reload(game):
    """Kept per character (saved): a /reload, which starts G.areaTintOf afresh, gives each quest its color again."""
    lua, ns = game
    G = ns.GPS
    x, y, c = _w(ns, (0.5, 0.5))
    _reset_tints(lua)
    lua.execute(f"AGPS_NS.GPS.areaTintOf = {{ [{SINGLE2}] = 5 }}")  # (given before: kept)
    t = G.QuestAreaTints()
    before = {q: _rgb(t[q]) for q in (SPLIT, SINGLE, SPLIT2, SINGLE2)}
    assert before[SINGLE2] == _rgb(G.AREA_TINTS[5])
    saved = lua.eval("AGPS_NS.CharDB().questAreaTints")
    assert int(saved[SINGLE2]) == 5 and all(saved[q] for q in before)
    lua.execute("AGPS_NS.GPS.areaTintOf = {}")  # (a /reload: the saved data alone)
    t = G.QuestAreaTints()
    assert {q: _rgb(t[q]) for q in before} == before


def test_a_quests_color_stays_put_across_redraws_and_others_finishing(game):
    lua, ns = game
    G = ns.GPS
    x, y, c = _w(ns, (0.5, 0.5))
    _reset_tints(lua)
    reach = 1e5
    b = _rgb(G.QuestAreaTints()[SPLIT2])
    for _ in range(3):
        assert _rgb(G.QuestAreaTints()[SPLIT2]) == b
    lua.execute(f"AGPS_DONE[{SPLIT}] = true")
    try:
        t = G.QuestAreaTints()
        assert not t[SPLIT] and _rgb(t[SPLIT2]) == b  # (the other quest gone: its color stays, not shifted to the first)
    finally:
        lua.execute(f"AGPS_DONE[{SPLIT}] = nil")
    assert _rgb(G.QuestAreaTints()[SPLIT2]) == b


def test_past_twelve_quests_the_colors_go_on_round_the_wheel_without_blue(game):
    """More quests than the twelve: as Colorized Quest Areas, n = k - 12, hue frac(n * 0.618...) * 280 with the blue band
    184 to 264 skipped, saturation 0.45 for even n else 0.6; each quest its own, none twice."""
    lua, ns = game
    G = ns.GPS
    import colorsys
    _reset_tints(lua)
    ids = lua.table(*range(100, 130))
    t = G.AssignAreaTints(ids)
    cols = [_rgb(t[100 + k]) for k in range(30)]
    assert len(set(cols)) == 30
    for k in range(13, 31):
        n = k - 12
        h = (n * 0.6180339887 % 1) * 280
        h = h + 80 if h >= 184 else h
        want = colorsys.hsv_to_rgb(h / 360, 0.45 if n % 2 == 0 else 0.6, 1)
        assert _rgb(G.AreaTint(k)) == tuple(round(v, 3) for v in want)
        assert not 184 <= h < 264
    # (a quest kept its index; a lower id asking for the same one wins it, the higher one takes the lowest free)
    _reset_tints(lua)
    lua.execute("AGPS_NS.GPS.areaTintOf = { [201] = 2, [202] = 2 }")
    t = G.AssignAreaTints(lua.table(201, 202, 203))
    assert _rgb(t[201]) == _rgb(G.AreaTint(2)) and _rgb(t[202]) == _rgb(G.AreaTint(1))
    assert _rgb(t[203]) == _rgb(G.AreaTint(3))
    # (kept by a quest in the log whose area isn't traced: not given away)
    _reset_tints(lua)
    lua.execute("AGPS_NS.GPS.areaTintOf = { [300] = 1 }")
    t = G.AssignAreaTints(lua.table(301))
    assert _rgb(t[301]) == _rgb(G.AreaTint(2))


def _route(lua, ns, *quest_icons):
    """The route: a stop for each (quest, raid icon), at the quest's icon."""
    stops = []
    for q, icon in quest_icons:
        uv = {SPLIT: A_UV, SINGLE: ONE_UV, SPLIT2: (0.2, 0.8)}[q]
        x, y, c = _w(ns, uv)
        stops.append(lua.table(x=x, y=y, cont=c, name=f"Quest {q}", quest=q, questRoute=True, icon=icon))
    ns.Nav.SetStops(lua.table(*stops))


def test_route_quests_areas_take_their_raid_icon_color(game):
    """(Kooki3z: "if a quest route is made, have the quest area colors match the raid icon color used for the route")
    every area of a route quest, one part or more, in a light tint of its stop's raid icon color; quests not on the
    route keep the palette, away from the route's colors."""
    lua, ns = game
    G, N = ns.GPS, ns.Nav
    st = ns.settings.gps
    st.layerQuestAreasMinimap = True
    x, y, c = _w(ns, (0.5, 0.5))
    _at(lua, x, y, c)
    _reset_tints(lua)
    keep = G.MinimapMode
    try:
        _route(lua, ns, (SPLIT, 4), (SINGLE, 1))  # (triangle: green; star: yellow)
        t = G.QuestAreaTints()
        assert _rgb(t[SPLIT]) == _rgb(G.IconShade(4, 1)) and _rgb(t[SINGLE]) == _rgb(G.IconShade(1, 1))
        green = _rgb(N.MARKER_COLORS[4])
        tint = _rgb(t[SPLIT])
        assert tint != green and all(tint[i] >= green[i] for i in range(3))  # (light: towards white)
        # (the other split quest: the palette, none near the route's green or yellow)
        other = _rgb(t[SPLIT2])
        assert other in [_rgb(G.AreaTint(k)) for k in range(1, 41)]
        for icon in (4, 1):
            m = _rgb(N.MARKER_COLORS[icon])
            assert sum(abs(p - q) for p, q in zip(other, m)) >= G.AREA_TINT_CLASH
        # (drawn so: the map, then the minimap square)
        lua.execute("AGPS_NS.GPS.MinimapMode = function() return false end")
        lua.execute("AGPS_NS.GPS.SetZoom(3000)")
        _draw(lua, ns)
        drawn = {_rgb(f) for f in _drawn_tints(lua, ns)}
        assert tint in drawn and _rgb(G.IconShade(1, 1)) in drawn and other in drawn
        lua.execute("AGPS_NS.GPS.MinimapMode = function() return true end")
        _draw(lua, ns)
        assert tint in {_rgb(f) for f in _drawn_tints(lua, ns)}
    finally:
        G.MinimapMode = keep
        N.Clear()
        _draw(lua, ns)


def test_a_raid_icon_used_again_gives_another_shade_of_it(game):
    lua, ns = game
    G, N = ns.GPS, ns.Nav
    x, y, c = _w(ns, (0.5, 0.5))
    _reset_tints(lua)
    try:
        _route(lua, ns, (SPLIT, 4), (SINGLE, 1), (SPLIT2, 4))
        t = G.QuestAreaTints()
        a, b = _rgb(t[SPLIT]), _rgb(t[SPLIT2])
        assert a == _rgb(G.IconShade(4, 1)) and b == _rgb(G.IconShade(4, 2))
        assert sum(abs(p - q) for p, q in zip(a, b)) > 0.15  # (told apart)
        # (the same hue: green the strongest channel in both, red and blue below it)
        for col in (a, b):
            assert col[1] == max(col) and col[0] < col[1] and col[2] < col[1]
        # (more uses still: each its own shade)
        shades = {_rgb(G.IconShade(4, k)) for k in range(1, len(G.AREA_SHADES) + 1)}
        assert len(shades) == len(G.AREA_SHADES)
    finally:
        N.Clear()


def test_the_route_cleared_brings_the_palette_colors_back(game):
    lua, ns = game
    G, N = ns.GPS, ns.Nav
    x, y, c = _w(ns, (0.5, 0.5))
    _reset_tints(lua)
    plain = G.QuestAreaTints()
    a, b = _rgb(plain[SPLIT]), _rgb(plain[SPLIT2])
    assert a == _rgb(G.AREA_TINTS[1]) and b == _rgb(G.AREA_TINTS[3])  # (by quest id: 7, 8, 9)
    one = _rgb(plain[SINGLE])
    try:
        _route(lua, ns, (SPLIT, 1))  # (star: yellow, near the light yellow)
        t = G.QuestAreaTints()
        assert _rgb(t[SPLIT]) == _rgb(G.IconShade(1, 1))
        assert _rgb(t[SPLIT2]) != b  # (the light yellow left to the route's yellow for the while)
    finally:
        N.Clear()
    t = G.QuestAreaTints()
    assert _rgb(t[SPLIT]) == a and _rgb(t[SPLIT2]) == b
    assert _rgb(t[SINGLE]) == one  # (one part, not on the route: its own color, as before)


def test_colored_areas_are_light_fill_020_and_a_2px_outline_at_06(game):
    """(Kooki3z on the 1.4.12 test build: "these are too view blocking, need lower opacity") a tinted area's outline is
    lighter than the plain blue's: the ground and roads read through, the route's line stands out. Its fill: 0.1 in
    1.4.12, 0.2 since 1.4.13 (Kooki3z: "make fill opacity 20% as default for quest areas"), no heavier than the blue's."""
    lua, ns = game
    G, N = ns.GPS, ns.Nav
    assert G.AREA_MULTI_FILL_ALPHA == pytest.approx(0.2) and G.AREA_MULTI_FILL_ALPHA <= G.AREA_FILL_ALPHA
    assert G.AREA_MULTI_THICK <= 3 and G.AREA_MULTI_LINE_ALPHA < G.AREA_LINE_ALPHA
    x, y, c = _w(ns, (0.5, 0.5))
    _at(lua, x, y, c)
    keep = G.MinimapMode
    _reset_tints(lua)
    try:
        lua.execute("AGPS_NS.GPS.MinimapMode = function() return false end")
        lua.execute("AGPS_NS.GPS.SetZoom(3000)")
        _draw(lua, ns)
        # (each fill and line drawn again with what it's given recorded: color, alpha, thickness)
        lua.execute("""
          local G = AGPS_NS.GPS
          AGPS_SET = {}
          local function rec(o)
            o.agpsTint = nil
            o.SetColorTexture = function(s, r, g, b, a) AGPS_SET[s] = { r, g, b, a, AGPS_SET[s] and AGPS_SET[s][5] } end
            o.SetThickness = function(s, t) AGPS_SET[s] = AGPS_SET[s] or {} AGPS_SET[s][5] = t end
          end
          for _, t in pairs(G.areaFills) do rec(t) end
          for _, l in pairs(G.areaLines) do rec(l) end""")
        _draw(lua, ns)
        got = [tuple(v[k] if k in v else None for k in range(1, 6)) for v in lua.eval("AGPS_SET").values()]
        fills = [g for g in got if g[4] is None]
        lines = [g for g in got if g[4] is not None]
        plain = (0.45, 0.6, 1)
        tinted_fills = [g for g in fills if (round(g[0], 2), round(g[1], 2), round(g[2], 2)) != plain]
        assert tinted_fills and len(tinted_fills) == len(fills)  # (every area its own color now: none plain)
        assert all(g[3] == pytest.approx(G.AREA_MULTI_FILL_ALPHA) for g in tinted_fills)
        tinted_lines = [g for g in lines if (round(g[0], 2), round(g[1], 2), round(g[2], 2)) != plain]
        assert tinted_lines and all(g[3] == pytest.approx(G.AREA_MULTI_LINE_ALPHA) and g[4] == G.AREA_MULTI_THICK
                                    for g in tinted_lines)
    finally:
        G.MinimapMode = keep
        _reset_tints(lua)
        lua.execute("""for o in pairs(AGPS_SET or {}) do o.SetColorTexture, o.SetThickness, o.agpsTint = nil, nil, nil end""")
        _draw(lua, ns)


def test_frame_cost(game):
    """The look every frame costs next to nothing (no pick, no table), and the areas drawn with their tints cost about
    what they did plain."""
    lua, ns = game
    N, G = ns.Nav, ns.GPS
    bx, by, c = _w(ns, (B_UV[0], B_UV[1] + 0.1))
    _at(lua, bx, by, c)
    N.SetStops(lua.table(_quest_stop(lua, ns)))
    _look(lua, ns, 10)
    n = 2000
    t0 = time.perf_counter()
    lua.execute(f"""
      local N, t = AGPS_NS.Nav, GetTime()
      for i = 1, {n} do N.CheckQuestParts(t + i * 0.016) end
    """)
    per_call_us = (time.perf_counter() - t0) / n * 1e6
    print(f"CheckQuestParts per frame: {per_call_us:.2f} us")
    assert per_call_us < 200
    # (its look once a second, nothing due: the player read, no pick)
    t0 = time.perf_counter()
    lua.execute(f"""
      local N, t = AGPS_NS.Nav, GetTime() + 100
      for i = 1, {n} do N.CheckQuestParts(t + i * 1.01) end
    """)
    look_us = (time.perf_counter() - t0) / n * 1e6
    print(f"CheckQuestParts look (once a second): {look_us:.2f} us")
    assert look_us < 500
    # (a pick itself, two parts: in the background in the game)
    k = 50
    t0 = time.perf_counter()
    for _ in range(k):
        N.PickParts(bx, by, c)
    pick_ms = (time.perf_counter() - t0) / k * 1000
    print(f"PickParts (2 parts): {pick_ms:.3f} ms")
    assert pick_ms < 20
    # (the areas drawn again: tinted against plain, best of several)
    x, y, c = _w(ns, (0.5, 0.5))
    _at(lua, x, y, c)
    lua.execute("AGPS_NS.GPS.SetZoom(3000)")

    def best(k=8):
        out = []
        for _ in range(k):
            lua.execute("AGPS_T = AGPS_T + 5")
            t = time.perf_counter()
            G.Redraw()
            G.Update()
            out.append(time.perf_counter() - t)
        return min(out)
    tinted = best()
    real = G.QuestAreaTints
    try:
        G.QuestAreaTints = lua.eval(
            "function() return setmetatable({}, { __index = function() return false end }) end")
        plain = best()
    finally:
        G.QuestAreaTints = real
    print(f"redraw with areas: tinted {tinted * 1000:.2f} ms, plain {plain * 1000:.2f} ms")
    assert tinted < plain * 1.25 + 0.002
