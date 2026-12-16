"""Ways in that ask for something (1.4.13, Kooki3z 2026-12-15, after the Transpolyporter: "check for other conditions
like that"). The server's teleports into the raids ask a quest done or an item in the bags (the CMaNGOS dump's
areatrigger_teleport: required_quest_done, required_item):
- Molten Core's window by Lothos Riftwaker asks "Attunement to the Core" (7848); the Molten Bridge in Blackrock Depths
  asks nothing more. Unattuned, the route goes through Blackrock Depths; attuned, straight to the window.
- The Orb of Command by Blackrock Spire's door takes a character with "Blackhand's Command" (7761) done straight into
  Blackwing Lair; anyone else goes through Upper Blackrock Spire (whose way into the lair asks the same quest: the
  steps say so).
- Onyxia's Lair asks the Drakefire Amulet in the bags, Naxxramas its attunement (9378): no other way in, so the route
  still goes to the door and the steps say what it asks.
(instances.EXTRA_WAYS_IN, instances.way_in_gates, Nav.RideGateOpen, Nav.OutsideInstances' `needs`)"""

import pytest

MC, BWL, ONYXIA, NAXX, BRD, BRS = 20409, 20469, 20249, 20533, 20230, 20229
BURNING_STEPPES = (1428, -7900.0, -1800.0)
DUSTWALLOW = (1445, -4500.0, -3500.0)
PLAGUELANDS = (1423, 2300.0, -5300.0)


@pytest.fixture(scope="module")
def game():
    pytest.importorskip("lupa.lua51")
    from azerothgps.gameharness import start
    lua, ns = start()
    ns.Nav.FUN = False
    ns.CharDB().faction = "Horde"
    lua.execute('UnitFactionGroup = function() return "Horde", "Horde" end')
    lua.execute("AGPS_BAGS, AGPS_QUESTS_DONE = {}, {}; GetItemCount = function(id) return AGPS_BAGS[id] or 0 end; "
                "if C_Item then C_Item.GetItemCount = GetItemCount end; "
                "C_QuestLog.IsQuestFlaggedCompleted = function(q) return AGPS_QUESTS_DONE[q] == true end")
    return lua, ns


def _have(lua, ns, item=None, quest=None):
    lua.execute("AGPS_BAGS, AGPS_QUESTS_DONE = {}, {}")
    if item:
        lua.execute(f"AGPS_BAGS[{item}] = 1")
    if quest:
        lua.execute(f"AGPS_QUESTS_DONE[{quest}] = true")
    ns.Nav.FlightsChanged()


def _row(lua, frm, to):
    return lua.eval(f"(function() for _, t in ipairs(AGPS_NS.Transports) do if t[1] == {frm} and t[4] == {to} "
                    "then return t end end end)()")


def _steps(lua, ns, start, lvl, boss=1):
    N, G = ns.Nav, ns.GPS
    b = ns.Instances[lvl].bosses[boss]
    mp, x, y = start
    lua.execute(f"AGPS_MAP = {mp}; AGPS_POS = {{ {x}, {y}, 0 }}")
    N.SetStops(lua.eval(f"{{ {{ x = {b[3]}, y = {b[4]}, cont = {lvl} }} }}"), False, "red")
    for _ in range(30):
        lua.execute("AGPS_T = (AGPS_T or 1000) + 0.5")
        G.Update()
    text = N.StepsText(99)
    N.Clear()
    return text


def test_the_rows_carry_the_servers_gates(game):
    lua, _ns = game
    window = _row(lua, 0, MC)
    assert window.quest == 7848 and window.needs is None  # (the window's own: the bridge asks no quest)
    bridge = _row(lua, BRD, MC)
    assert bridge is not None and bridge.quest is None and bridge.item is None
    orb = _row(lua, 0, BWL)
    assert orb.quest == 7761 and orb.called == "Orb of Command"
    assert _row(lua, BRS, BWL).needs.quest == 7761 and _row(lua, BRS, BWL).quest is None
    assert _row(lua, 1, ONYXIA).needs.item == 16309 and _row(lua, 1, ONYXIA).item is None
    assert _row(lua, 0, NAXX).needs.quest == 9378


def test_unattuned_molten_core_is_through_blackrock_depths(game):
    lua, ns = game
    _have(lua, ns)
    steps = _steps(lua, ns, BURNING_STEPPES, MC)
    assert "portal (Blackrock Depths)" in steps, steps
    assert "portal (Molten Core)" not in steps, steps


def test_attuned_molten_core_is_the_window(game):
    lua, ns = game
    try:
        _have(lua, ns, quest=7848)
        steps = _steps(lua, ns, BURNING_STEPPES, MC)
    finally:
        _have(lua, ns)
    assert "portal (Molten Core)" in steps, steps
    assert "Blackrock Depths" not in steps, steps


def test_with_blackhands_command_the_orb_takes_you_into_blackwing_lair(game):
    lua, ns = game
    try:
        _have(lua, ns, quest=7761)
        steps = _steps(lua, ns, BURNING_STEPPES, BWL)
    finally:
        _have(lua, ns)
    assert "Orb of Command (Blackwing Lair)" in steps, steps
    assert "Blackrock Spire" not in steps and "You need" not in steps, steps


def test_without_it_blackwing_lair_is_through_the_spire_and_says_what_it_asks(game):
    lua, ns = game
    _have(lua, ns)
    steps = _steps(lua, ns, BURNING_STEPPES, BWL)
    assert "Orb of Command" not in steps, steps
    assert "portal (Blackrock Spire)" in steps, steps
    assert "You need the quest Blackhand's Command done to go in" in steps, steps


@pytest.mark.parametrize("lvl,start,item,quest,text", [
    (ONYXIA, DUSTWALLOW, 16309, None, "You need Drakefire Amulet in your bags to go in"),
    (NAXX, PLAGUELANDS, None, 9378, "You need the quest The Dread Citadel - Naxxramas done to go in"),
], ids=["onyxia", "naxxramas"])
def test_a_raid_with_one_way_in_still_goes_to_its_door_and_says_what_it_asks(game, lvl, start, item, quest, text):
    lua, ns = game
    name = ns.Instances[lvl].name
    _have(lua, ns)
    without = _steps(lua, ns, start, lvl)
    assert f"portal ({name})" in without and text in without, without
    try:
        _have(lua, ns, item=item, quest=quest)
        held = _steps(lua, ns, start, lvl)
    finally:
        _have(lua, ns)
    assert f"portal ({name})" in held and "You need" not in held, held


def test_the_item_is_named_as_the_game_names_it(game):
    lua, ns = game
    N = ns.Nav
    lua.execute("AGPS_GII = GetItemInfo; GetItemInfo = function(id) if id == 16309 then return 'Drachenfeueramulett' end end")
    try:
        assert "Drachenfeueramulett" in N.NeedsText(lua.eval("{ item = 16309, name = 'Drakefire Amulet' }"))
    finally:
        lua.execute("GetItemInfo = AGPS_GII")


def test_the_gates_come_from_the_servers_teleports():
    from azerothgps.instances import EXTRA_WAYS_IN, gate_lua, way_in_gates

    tele = [
        {"name": "The Molten Bridge", "map": 409, "item": 0, "quest": 0},
        {"name": "The Molten Core Window Entrance", "map": 409, "item": 0, "quest": 7848},
        {"name": "Onyxia's Lair - Entering", "map": 249, "item": 16309, "quest": 0},
        {"name": "Naxxramas (Exit)", "map": 533, "item": 0, "quest": 9378},
        {"name": "Naxxramas (Entrance)", "map": 533, "item": 0, "quest": 9378},
        {"name": "Deadmines - Entering", "map": 36, "item": 0, "quest": 0},
    ]
    assert way_in_gates(409, ["The Molten Core Window Entrance"], tele) == [{"quest": 7848}]
    assert way_in_gates(249, ["Onyxia's Lair - Entering"], tele) == [{"needs": {"item": 16309}}]
    assert way_in_gates(533, ["Naxxramas (Exit)"], tele) == [{"needs": {"quest": 9378}}]
    assert way_in_gates(36, ["Deadmines - Entering"], tele) == [None]
    names = {"i16309": "Drakefire Amulet"}
    assert gate_lua({"needs": {"item": 16309}}, names) == ', needs = { item = 16309, name = "Drakefire Amulet" }'
    assert gate_lua({"quest": 7848}) == ", quest = 7848"
    orb = next(w for w in EXTRA_WAYS_IN if w.get("called") == "Orb of Command")
    assert orb["quest"] == 7761 and orb["map"] == 469
