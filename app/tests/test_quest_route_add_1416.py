"""The Quest Route menu's Turn-ins and Objectives menus, and putting new quests and turn-ins into the Quest Route on
(1.4.16; QuestWays.lua, Nav.lua, Options.lua; the whole addon, gameharness).

Kooki3z 2026-12-17: "in the quest route menu, extend the options to a sub menu to turn in and objectives, add current
options to it and add toggles to include new quests and/or turn ins in the current quest route".

- The Quest Route button's right-click row: Fastest order, Lowest level first, Turn-ins, Objectives, Tracked quests
  only, This zone only, Quest Route options. Turn-ins and Objectives are menus in Turn-ins only's and Objectives only's
  old places: clicked, their toggles come out of them the other way (as a Map Layers group's layers), one menu at a
  time. Turn-ins: Turn-ins only, Add turn-ins to the current quest route (`questAddTurnins`). Objectives: Objectives
  only, Add new quests to the current quest route (`questAddNew`). Each old toggle is still there, once.
- The two new toggles are settings of their own, on by default (a saved game without them: on), with the same words in
  Options > Routing > Quest Route; clicked, they never make the route again.
- On a Quest Route the player made (Nav.OnWholeQuestRoute), "reroute by itself" off: a quest picked up has its
  objectives put in, and a finished quest its turn-in, each where it adds the least way, the rest of the route in its
  order, a moment after (G.QueueQuestAdd). "Reroute by itself" on: the whole route made again, as before. Off: only the
  Sprint icon pulses, "reroute by itself" or not. Never outside a Quest Route: no route, a route to one quest, the
  player's own stops.
- With a controller: A on a menu pops its toggles out, the focus on the first; the D-pad moves over them; B puts them
  in, the focus back on the menu's icon.

The quest log is test_quest_route_choices.py's stub: its quests around Brill on Tirisfal Glades' map.
"""

import pytest

from test_controller import _press
from test_quest_route_choices import BRILL, _names, _order, game, quests  # noqa: F401
from test_quest_route_menu import _icon, _point, _right_click, _row, _sub, menu  # noqa: F401
from test_quest_route_menu_pad import _focus_qr, _hints_on, _sel, _tick_hints, padmenu  # noqa: F401

P_, Q_, R_ = 701, 702, 703


@pytest.fixture
def adds(game, quests):
    """The two new settings as given (on, "reroute by itself" off); the queue empty; all put back afterward."""
    lua, ns = game
    G, st = ns.GPS, ns.settings.gps
    was = (st.questAddNew, st.questAddTurnins, st.fastestOrder)
    st.questAddNew = st.questAddTurnins = True
    st.fastestOrder = True
    G.questAddQueue, G.questAddPending = lua.eval("{}"), None
    yield quests
    st.questAddNew, st.questAddTurnins, st.fastestOrder = was
    G.questAddQueue, G.questAddPending = lua.eval("{}"), None


def _log(quests, r=False, p_done=False):
    """P 100 yd and Q 400 yd north of Brill; R (picked up when `r`) 250 yd, between them."""
    qs = [{"id": P_, "title": "Pigs", "dx": 100, "done": p_done}, {"id": Q_, "title": "Quills", "dx": 400}]
    if r:
        qs.append({"id": R_, "title": "Rats", "dx": 250})
    quests(*qs)


def _accept(lua, ns, qid):
    """Quest `qid` picked up (QUEST_ACCEPTED: questLogIndex, questID), then the moment after."""
    lua.eval("AGPS_FIRE")("QUEST_ACCEPTED", 1, qid)
    return _moment(ns)


def _moment(ns):
    """The moment after: the timers asked for (the harness's C_Timer.After runs nothing) run."""
    G = ns.GPS
    n = 0
    if G.questAddPending:
        G.questAddPending = None
        n = G.QuestAddTick()
    if G.autoQuestPending:
        G.autoQuestPending = None
        G.AutoQuestTick()
    return n


def _queued(ns):
    return {int(k): str(v) for k, v in ns.GPS.questAddQueue.items()}


# --- the menus ------------------------------------------------------------------------------------------------------

def test_every_old_toggle_is_still_there_once_turn_ins_and_objectives_in_their_menus(menu):
    lua, ns = menu
    G = ns.GPS
    _right_click(ns)
    row = [str(b.id) for b in _row(ns)]
    assert row == ["fastest", "low", "turninsMenu", "objectivesMenu", "pickups", "tracked", "zone", "options"]
    found = {w: "row" for w in row}
    for menu_id in ("turninsMenu", "objectivesMenu"):
        (m,) = [b for b in _row(ns) if b.id == menu_id]
        m._scripts.OnClick(m, "LeftButton")
        assert str(G.questWays.sub) == menu_id and m.ring._shown  # (its gold ring lit while out)
        for b in _sub(ns):
            assert str(b.id) not in found, b.id  # (moved, never doubled)
            found[str(b.id)] = menu_id
    assert found == {"fastest": "row", "low": "row", "turninsMenu": "row", "objectivesMenu": "row", "pickups": "row",
                     "tracked": "row",
                     "zone": "row", "options": "row", "turnins": "turninsMenu", "addTurnins": "turninsMenu",
                     "objectives": "objectivesMenu", "addNew": "objectivesMenu"}
    # every toggle of G.QUEST_WAYS reachable from the menu
    assert {str(e.id) for e in G.QUEST_WAYS.values()} <= set(found)
    # the menus' and new toggles' names: sentence case
    for b in _row(ns) + _sub(ns):
        t = str(b.text)
        assert t[0].isupper() and t[1:] == t[1:].lower() or "Quest Route" in t, t


def test_one_menu_out_at_a_time_and_a_click_puts_it_in(menu):
    lua, ns = menu
    G = ns.GPS
    _right_click(ns)
    (t,) = [b for b in _row(ns) if b.id == "turninsMenu"]
    (o,) = [b for b in _row(ns) if b.id == "objectivesMenu"]
    t._scripts.OnClick(t, "LeftButton")
    assert [str(b.id) for b in _sub(ns)] == ["turnins", "addTurnins"]
    o._scripts.OnClick(o, "LeftButton")
    assert [str(b.id) for b in _sub(ns)] == ["objectives", "addNew"] and not t.ring._shown and o.ring._shown
    o._scripts.OnClick(o, "LeftButton")
    assert _sub(ns) == [] and G.QuestWaysOpen() and not o.ring._shown  # (the row stays out)
    # a toggle in it: the menu stays out, as the row does
    _icon(ns, "addNew")._scripts.OnClick(_icon(ns, "addNew"), "LeftButton")
    assert str(G.questWays.sub) == "objectivesMenu" and G.QuestWaysOpen()
    # everything in: the menu's toggles too, and the next time out none is
    G.CloseQuestWays()
    assert not any(b._shown for b in G.questWays.subButtons.values())
    _right_click(ns)
    assert _sub(ns) == [] and G.questWays.sub is None


@pytest.mark.parametrize("where", ["menuUp", "barUp", "menuRight", "barRight"])
def test_a_menus_toggles_come_out_the_other_way_from_the_row(menu, where):
    lua, ns = menu
    G, st = ns.GPS, ns.settings.gps
    same = lua.eval("rawequal")
    quick = st.quick
    lua.execute("AGPS_NS.settings.gps.quick = {}")
    st.quick.questRoute = where
    try:
        G.LayoutQuick()
        _right_click(ns)
        icon = _icon(ns, "turnins")  # (Turn-ins opened)
        (m,) = [b for b in _row(ns) if b.id == "turninsMenu"]
        sideways = where.endswith("Up")  # (the row going right: its menus' toggles up; a column: right)
        for j, b in enumerate(_sub(ns)):
            p, rel, r, x, y = _point(b)
            assert same(rel, m)
            if sideways:
                assert (p, r, x, y) == ("BOTTOM", "TOP", 0, 4 + j * G.QUICK_STEP_MENU)
            else:
                assert (p, r, x, y) == ("LEFT", "RIGHT", 4 + j * G.QUICK_STEP_BAR, 0)
            assert b._strata == "FULLSCREEN_DIALOG" and b._level > G.questWays.catch._level  # (over the catcher)
        assert icon._shown
    finally:
        G.CloseQuestWays()
        st.quick = quick
        G.LayoutQuick()


def test_the_new_toggles_share_their_setting_with_options_and_never_remake_the_route(menu, adds):
    lua, ns = menu
    G, N, O, st = ns.GPS, ns.Nav, ns.Options, ns.settings.gps
    _log(adds)
    G.QuestRoute()
    before, v = _order(ns), N.Version()
    O.Show()
    O.Refresh()
    try:
        ctl = {c.key: c.control for c in O.settingControls.values() if not c.mirror}
        _right_click(ns)
        for way, key in (("addNew", "questAddNew"), ("addTurnins", "questAddTurnins")):
            b = _icon(ns, way)
            assert b.ring._shown and ctl[key].GetChecked(ctl[key]) is True  # (on by default, both places)
            b._scripts.OnClick(b, "LeftButton")
            assert st[key] is False and not b.ring._shown and b.iconTex._desat
            assert ctl[key].GetChecked(ctl[key]) is False
            cb = ctl[key]
            cb.SetChecked(cb, True)
            cb._scripts.OnClick(cb)
            assert st[key] is True and b.ring._shown
            # the same words in both places
            assert str(b.text) == str(O.SettingSpec(key).spec.label)
        assert _order(ns) == before and N.Version() == v  # (the route as it was: not made again)
        # the slash command sets them, and makes no route either
        N.Clear()
        lua.eval("function(m) SlashCmdList.AZEROTHGPS(m) end")("questroute addnew off")
        assert st.questAddNew is False and len(N.stops) == 0
        lua.eval("function(m) SlashCmdList.AZEROTHGPS(m) end")("questroute addturnins off")
        assert st.questAddTurnins is False and len(N.stops) == 0
    finally:
        st.questAddNew = st.questAddTurnins = True
        lua.execute("if AzerothGPSOptions then AzerothGPSOptions:Hide() end")


# --- the settings ---------------------------------------------------------------------------------------------------

def test_on_by_default_and_an_old_saved_game_gets_them_on():
    pytest.importorskip("lupa.lua51")
    from azerothgps.gameharness import start

    lua, ns = start()
    assert ns.DEFAULTS.gps.questAddNew is True and ns.DEFAULTS.gps.questAddTurnins is True
    assert ns.Nav.QuestAddNew() and ns.Nav.QuestAddTurnins()
    # a 1.4.15 save (neither key), the old Quest Route settings kept as they were
    lua2, ns2 = start(saved="AzerothGPSDB = { settings = { gps = { questAutoReroute = true, questTurninsOnly = true, "
                            "questLevelOrder = \"low\" } } }")
    st = ns2.settings.gps
    assert st.questAddNew is not False and st.questAddTurnins is not False
    assert ns2.Nav.QuestAddNew() and ns2.Nav.QuestAddTurnins()
    assert st.questAutoReroute is True and st.questTurninsOnly is True and st.questLevelOrder == "low"
    # turned off: stays off over a reload
    lua3, ns3 = start(saved="AzerothGPSDB = { settings = { gps = { questAddNew = false, questAddTurnins = false } } }")
    assert ns3.settings.gps.questAddNew is False and not ns3.Nav.QuestAddNew()
    assert ns3.settings.gps.questAddTurnins is False and not ns3.Nav.QuestAddTurnins()


# --- inside a Quest Route -------------------------------------------------------------------------------------------

def test_a_quest_picked_up_goes_in_where_it_fits_the_rest_kept(game, adds):
    lua, ns = game
    G, N = ns.GPS, ns.Nav
    _log(adds)
    G.QuestRoute()
    assert _order(ns) == ["Pigs", "Quills"]
    kept = [N.stops[1], N.stops[2]]
    _log(adds, r=True)  # (Rats picked up: halfway between them)
    assert _queued(ns) == {} and _accept(lua, ns, R_) == 1
    assert _order(ns) == ["Pigs", "Rats", "Quills"], "not put where it adds the least way"
    same = lua.eval("rawequal")
    assert same(N.stops[1], kept[0]) and same(N.stops[3], kept[1])  # (the others' own stops, untouched)
    assert N.stops[2].questLog and N.OnWholeQuestRoute()  # (the Quest Route's own: a later quest goes in too)
    assert not N.questRouteStale  # (in already: no Sprint icon)
    assert any("Rats added to the route (1 stop)" in s for s in adds.said())
    assert not any("quest route button" in s for s in adds.said())


def test_a_finished_quests_turn_in_goes_in(game, adds):
    lua, ns = game
    G, N = ns.GPS, ns.Nav
    st = ns.settings.gps
    st.questObjectivesOnly = False
    _log(adds, r=True)
    G.QuestRoute()
    assert _order(ns) == ["Pigs", "Rats", "Quills"]
    _log(adds, r=True, p_done=True)
    assert N.CheckQuestsDone(ns.Layers.LogQuests()) == P_
    assert _queued(ns) == {P_: "turnin"} and not N.questRouteStale
    assert _moment(ns) == 1
    names = _order(ns)
    assert "Turn in: Pigs" in names and [n for n in names if not n.startswith("Turn in")] == ["Pigs", "Rats", "Quills"]
    assert not N.questRouteStale and N.OnWholeQuestRoute()


def test_reroute_by_itself_on_makes_the_whole_route_again_as_before(game, adds):
    lua, ns = game
    G, N, st = ns.GPS, ns.Nav, ns.settings.gps
    st.questAutoReroute, ns.db.questAutoAsked = True, True
    _log(adds)
    G.QuestRoute()
    _log(adds, r=True)
    lua.eval("AGPS_FIRE")("QUEST_ACCEPTED", 1, R_)
    assert _queued(ns) == {} and N.questRouteStale  # (made again, not put in)
    _moment(ns)
    assert _names(ns) == ["Pigs", "Quills", "Rats"] and not N.questRouteStale


@pytest.mark.parametrize("auto", [False, True])
def test_off_only_the_sprint_icon_pulses(game, adds, auto):
    lua, ns = game
    G, N, st = ns.GPS, ns.Nav, ns.settings.gps
    st.questAutoReroute, ns.db.questAutoAsked = auto, True
    st.questAddNew = st.questAddTurnins = False
    _log(adds)
    G.QuestRoute()
    _log(adds, r=True)
    _accept(lua, ns, R_)
    assert _names(ns) == ["Pigs", "Quills"] and N.questRouteStale and _queued(ns) == {}
    assert any("New quest: click the quest route button" in s for s in adds.said())
    N.questRouteStale = None
    _log(adds, r=True, p_done=True)
    assert N.CheckQuestsDone(ns.Layers.LogQuests()) == P_
    _moment(ns)
    assert "Turn in: Pigs" not in _names(ns) and N.questRouteStale and _queued(ns) == {}
    # the Sprint icon clicked: the whole route made again, with both
    G.QuestRerouteClick()
    assert "Rats" in _names(ns) and "Turn in: Pigs" in _names(ns)


def test_the_quest_routes_own_options_hold(game, adds):
    lua, ns = game
    G, N, st = ns.GPS, ns.Nav, ns.settings.gps
    # Turn-ins only: a quest picked up has nothing to put in
    st.questTurninsOnly = True
    _log(adds, p_done=True)
    G.QuestRoute()
    assert _names(ns) == ["Turn in: Pigs"]
    _log(adds, r=True, p_done=True)
    _accept(lua, ns, R_)
    assert _names(ns) == ["Turn in: Pigs"] and _queued(ns) == {}
    # Objectives only: no turn-in
    st.questTurninsOnly, st.questObjectivesOnly = False, True
    _log(adds, r=True)
    G.QuestRoute()
    _log(adds, r=True, p_done=True)
    N.CheckQuestsDone(ns.Layers.LogQuests())
    _moment(ns)
    assert not any(n.startswith("Turn in") for n in _names(ns))
    st.questObjectivesOnly = False
    # tracked quests only: an untracked one picked up isn't put in
    st.questTrackedOnly = True
    adds({"id": P_, "title": "Pigs", "dx": 100, "tracked": True})
    G.QuestRoute()
    adds({"id": P_, "title": "Pigs", "dx": 100, "tracked": True}, {"id": R_, "title": "Rats", "dx": 250})
    _accept(lua, ns, R_)
    assert _names(ns) == ["Pigs"]
    # a quest left out stays out
    st.questTrackedOnly = False
    _log(adds)
    G.QuestRoute()
    G.groupChoice[R_] = "leave"
    _log(adds, r=True)
    _accept(lua, ns, R_)
    assert "Rats" not in _names(ns)


def test_the_stop_being_done_stays_first(game, adds):
    lua, ns = game
    G, N = ns.GPS, ns.Nav
    stops = lua.eval(f"""{{
      {{ x = {BRILL[0] + 300}, y = {BRILL[1]}, cont = 0, name = "A", spotReached = true }},
      {{ x = {BRILL[0] + 600}, y = {BRILL[1]}, cont = 0, name = "B" }} }}""")
    N.stops = stops
    near = lua.eval(f"{{ x = {BRILL[0] + 10}, y = {BRILL[1]}, cont = 0 }}")
    me = lua.eval(f"{{ x = {BRILL[0]}, y = {BRILL[1]}, cont = 0 }}")
    assert G.QuestInsertAt(near, me) == 2  # (right by the player, but the next stop is being done: after it)
    stops[1].spotReached = None
    assert G.QuestInsertAt(near, me) == 1
    far = lua.eval(f"{{ x = {BRILL[0] + 900}, y = {BRILL[1]}, cont = 0 }}")
    assert G.QuestInsertAt(far, me) == 3
    other = lua.eval(f"{{ x = {BRILL[0] + 450}, y = {BRILL[1]}, cont = 1 }}")  # (another continent: last)
    assert G.QuestInsertAt(other, me) == 3
    N.stops = lua.eval("{}")


# --- never outside one ----------------------------------------------------------------------------------------------

def test_never_outside_a_quest_route(game, adds):
    lua, ns = game
    G, N = ns.GPS, ns.Nav
    # no route
    _log(adds, r=True)
    _accept(lua, ns, R_)
    _log(adds, r=True, p_done=True)
    N.CheckQuestsDone(ns.Layers.LogQuests())
    _moment(ns)
    assert len(N.stops) == 0 and _queued(ns) == {} and not N.questRouteStale
    # a route to one quest
    _log(adds)
    assert G.RouteToQuest(Q_)
    _log(adds, r=True)
    _accept(lua, ns, R_)
    _log(adds, r=True, p_done=True)
    N.CheckQuestsDone(ns.Layers.LogQuests())
    _moment(ns)
    assert _names(ns) == ["Quills"] and _queued(ns) == {} and not N.questRouteStale
    # the player's own stops
    N.SetStops(lua.eval(f"{{ {{ x = {BRILL[0] + 300}, y = {BRILL[1]}, cont = 0, name = 'Mine' }} }}"), True)
    _log(adds)
    _accept(lua, ns, R_)
    assert _order(ns) == ["Mine"] and _queued(ns) == {}
    # queued on a Quest Route, which is gone by the moment after: nothing put in, nothing started
    _log(adds)
    G.QuestRoute()
    _log(adds, r=True)
    lua.eval("AGPS_FIRE")("QUEST_ACCEPTED", 1, R_)
    assert _queued(ns) == {R_: "new"}
    N.Clear()
    assert _moment(ns) == 0 and len(N.stops) == 0 and _queued(ns) == {}


def test_nothing_runs_each_frame():
    # (the queue runs on a timer after the quest event; no frame script of its own)
    from pathlib import Path

    src = (Path(__file__).resolve().parents[2] / "addon" / "AzerothGPS" / "QuestWays.lua").read_text(encoding="utf-8")
    code = "\n".join(line.split("--")[0] for line in src.splitlines())
    # (the icons' own clock while they're out, and its timing's name: both there before 1.4.16)
    assert code.count('"OnUpdate"') == 2 and code.count("SetScript(\"OnUpdate\"") == 1


# --- the controller -------------------------------------------------------------------------------------------------

def test_the_controller_goes_into_a_menu_and_back(padmenu):
    lua, ns = padmenu
    G, P, st = ns.GPS, ns.Pad, ns.settings.gps
    same = lua.eval("rawequal")
    was = st.questAddNew
    try:
        st.questAddNew = True
        qr = _focus_qr(lua, ns)
        _press(lua, "PAD3")
        for _ in range(3):
            _press(lua, "PADDUP")
        assert _sel(ns) == "objectivesMenu"
        menu_icon = P.focus
        _press(lua, "PAD1")  # (A: its toggles out, the focus on the first)
        assert _sel(ns) == "objectives" and [str(b.id) for b in _sub(ns)] == ["objectives", "addNew"]
        # the map menu's list has them too; Back's hint over the menu's icon now
        mb = P.MenuButtons()
        assert [str(mb[i].id) for i in range(1, len(mb) + 1)][-2:] == ["objectives", "addNew"]
        _tick_hints(lua, P, 0.1)
        assert "back" in _hints_on(lua, ns, menu_icon) and "back" not in _hints_on(lua, ns, qr)
        # the D-pad over its toggles, round at the ends
        _press(lua, "PADDUP")
        assert _sel(ns) == "addNew"
        _press(lua, "PADDUP")
        assert _sel(ns) == "objectives"
        _press(lua, "PADDDOWN")
        assert _sel(ns) == "addNew"
        _press(lua, "PAD1")  # (A: toggled, still out)
        assert st.questAddNew is False and _sel(ns) == "addNew" and G.QuestWaysOpen()
        _press(lua, "PAD1")
        assert st.questAddNew is True
        # B: its toggles in, the focus back on the menu's icon; on along the row from there
        _press(lua, "PAD2")
        assert G.QuestWaysOpen() and _sub(ns) == [] and same(P.focus, menu_icon)
        _press(lua, "PADDUP")
        assert _sel(ns) == "pickups"  # (1.4.17: Include quests to pick up, after Objectives)
        _press(lua, "PADDUP")
        assert _sel(ns) == "tracked"
        # into Turn-ins, then moving off its icon along the row puts them in
        for _ in range(3):
            _press(lua, "PADDDOWN")
        assert _sel(ns) == "turninsMenu"
        _press(lua, "PAD1")
        assert _sel(ns) == "turnins"
        _press(lua, "PAD2")
        _press(lua, "PADDDOWN")
        assert _sel(ns) == "low" and _sub(ns) == []
        # B again: everything in, the focus on the Quest Route button
        _press(lua, "PAD2")
        assert not G.QuestWaysOpen() and same(P.focus, qr)
    finally:
        st.questAddNew = was
