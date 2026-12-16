"""The Transpolyporter (asked 2026-12-15, 1.4.13): Booty Bay's teleporter pad by Chief Engineer Scooty to the pad outside
Gnomeregan in Dun Morogh, and back. Only for a character with the Goblin Transponder (item 9173) in the bags and its
quest ("Gnomer-gooooone!", 2843) done: routes take it when it's faster, and never show it to anyone else
(addon_data.GATED_TELEPORTERS, Nav.RideGateOpen)."""

import re
from pathlib import Path

import pytest

TRANSPORTS = Path(__file__).resolve().parents[2] / "addon" / "AzerothGPS" / "Data" / "Transports.lua"
BOOTY_BAY = (1434, -14300.0, 530.0)  # (uiMap, x, y: Booty Bay's docks)
DUN_MOROGH = (1426, -5600.0, -500.0)  # (by Kharanos, in Dun Morogh)
ROW = "(function() for _, t in ipairs(AGPS_NS.Transports) do if t.called == 'Transpolyporter' then return t end end end)()"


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


def _have(lua, ns, item, quest):
    lua.execute(f"AGPS_BAGS[9173] = {1 if item else 'nil'}; AGPS_QUESTS_DONE[2843] = {'true' if quest else 'nil'}")
    ns.Nav.FlightsChanged()


def _steps(lua, ns, start, stop):
    N, G = ns.Nav, ns.GPS
    mp, x, y = start
    lua.execute(f"AGPS_MAP = {mp}; AGPS_POS = {{ {x}, {y}, 0 }}")
    N.SetStops(lua.eval(f"{{ {{ x = {stop[1]}, y = {stop[2]}, cont = 0 }} }}"), False, "red")
    for _ in range(30):
        lua.execute("AGPS_T = (AGPS_T or 1000) + 0.5")
        G.Update()
    text = N.StepsText(99)
    N.Clear()
    return text


def test_the_row_is_the_servers_pads_both_ways_with_its_item_and_quest():
    from azerothgps.addon_data import GATED_TELEPORTERS

    g = next(g for g in GATED_TELEPORTERS if g["called"] == "Transpolyporter")
    assert (g["item"], g["quest"]) == (9173, 2843)
    (c1, x1, y1, _), (c2, x2, y2, _) = g["ends"]
    assert (c1, round(x1), round(y1)) == (0, -14468, 458)  # (Booty Bay's pad, gameobject 142172)
    assert (c2, round(x2), round(y2)) == (0, -5097, 750)  # (Gnomeregan's, 142175)
    row = next(line for line in TRANSPORTS.read_text(encoding="utf-8").splitlines() if 'called = "Transpolyporter"' in line)
    assert '"Booty Bay, Stranglethorn Vale", "Gnomeregan, Dun Morogh", "teleporter"' in row, row
    assert "item = 9173, quest = 2843" in row and "oneway" not in row, row


def test_only_with_the_transponder_in_the_bags_and_the_quest_done(game):
    lua, ns = game
    N = ns.Nav
    t = lua.eval(ROW)
    try:
        _have(lua, ns, False, False)
        assert not N.RideGateOpen(t) and not N.TransportUsable(t) and N.TransportUsableNow(t) is False
        _have(lua, ns, False, True)  # (the item banked or thrown away)
        assert not N.TransportUsable(t)
        _have(lua, ns, True, False)
        assert not N.TransportUsable(t)
        _have(lua, ns, True, True)
        assert N.RideGateOpen(t) and N.TransportUsable(t)
        # (a client without the quest call: the item alone)
        lua.execute("AGPS_QDONE_FN = C_QuestLog.IsQuestFlaggedCompleted; C_QuestLog.IsQuestFlaggedCompleted = nil")
        _have(lua, ns, True, False)
        assert N.RideGateOpen(t)
    finally:
        lua.execute("C_QuestLog.IsQuestFlaggedCompleted = AGPS_QDONE_FN or C_QuestLog.IsQuestFlaggedCompleted")
        _have(lua, ns, False, False)


def test_with_the_transponder_booty_bay_to_dun_morogh_takes_it(game):
    lua, ns = game
    try:
        _have(lua, ns, True, True)
        steps = _steps(lua, ns, BOOTY_BAY, DUN_MOROGH)
    finally:
        _have(lua, ns, False, False)
    assert "Take the Transpolyporter to Gnomeregan, Dun Morogh" in steps, steps


def test_with_the_transponder_dun_morogh_to_booty_bay_takes_it_back(game):
    lua, ns = game
    try:
        _have(lua, ns, True, True)
        steps = _steps(lua, ns, DUN_MOROGH, BOOTY_BAY)
    finally:
        _have(lua, ns, False, False)
    assert re.search(r"Walk [^|]* to the Transpolyporter \(Gnomeregan, Dun Morogh\)", steps), steps
    assert "Take the Transpolyporter to Booty Bay, Stranglethorn Vale" in steps, steps


@pytest.mark.parametrize("item,quest", [(False, False), (False, True), (True, False)],
                         ids=["neither", "quest-only", "item-only"])
def test_without_it_the_route_never_mentions_it(game, item, quest):
    lua, ns = game
    try:
        _have(lua, ns, item, quest)
        steps = _steps(lua, ns, BOOTY_BAY, DUN_MOROGH)
    finally:
        _have(lua, ns, False, False)
    assert "Walk" in steps, steps  # (a plan)
    assert "Transpolyporter" not in steps and "Gnomeregan, Dun Morogh" not in steps, steps
