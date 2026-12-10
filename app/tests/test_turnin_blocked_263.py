"""Item 263 (Kooki3z 2026-12-09, 1.4.10 test build): "[ADDON_ACTION_BLOCKED] AddOn 'AzerothGPS' tried to call the
protected function 'UNKNOWN()'" while turning in a quest, RestedXP's guide followed and a route to the quest's NPC.

The game's error window showed only the stack's last lines (ns.Timed's pcall). AzerothGPS's own forbiddenLog (the
WTF file, 2026-12-06) had twenty of the same block, whole: Nav.NpcReached's CheckInteractDistance on the targeted NPC,
asked by every redraw and arrow update (Nav.Status, IntoBuildingText). This client blocks that call in combat, and a
pcall doesn't stop the block. Now it goes through ns.InteractDistance: never in combat, and after any block not again
for a while. A blocked action also says which timed handler ran (ns.currentTimed) in forbiddenLog and ns.db.errors.

The harness's guard (wowmock.lua): AGPS_BLOCKED lists what the game would block in combat: a secure frame's protected
methods, and CheckInteractDistance here (AGPS_COMBAT_ONLY_OUT)."""

import pytest

pytest.importorskip("lupa.lua51")

DELLIS = 5386  # (Acolyte Dellis, Stormwind's library, upstairs)
DELLIS_XYZ = (-8850.8, 829.8, 104.8)
DELLIS_QUEST = 1363
GUID = f"Creature-0-1-0-1-{DELLIS}-0000ABCDEF"
EVENTS = ["GOSSIP_SHOW", "QUEST_DETAIL", "QUEST_PROGRESS", "QUEST_COMPLETE", "QUEST_TURNED_IN", "QUEST_FINISHED",
          "QUEST_LOG_UPDATE", "QUEST_REMOVED", "GOSSIP_CLOSED", "UNIT_QUEST_LOG_CHANGED", "PLAYER_TARGET_CHANGED"]


@pytest.fixture(scope="module")
def game():
    from azerothgps.gameharness import start
    lua, ns = start()
    ns.Nav.FUN = False
    x, y, _ = DELLIS_XYZ
    # (RestedXP's guide followed, its step the turn-in at Acolyte Dellis: tests/test_guide_follow_stale_241.py's stub)
    lua.execute(f"""
      AGPS_STEPS = {{}}
      for i = 1, 12 do AGPS_STEPS[i] = {{ index = i, active = true }} end
      AGPS_STEPS[1].elements = {{ {{ tag = "turnin", questId = {DELLIS_QUEST} }} }}
      RXP = {{ currentGuide = {{ steps = AGPS_STEPS, name = "Stormwind" }} }}
      RXPG_ARROW = {{ element = {{ wx = {x}, wy = {y}, instance = 0, step = AGPS_STEPS[1] }} }}
      AGPS_CID_CALLS = 0
      AGPS_CID = function() AGPS_CID_CALLS = AGPS_CID_CALLS + 1 return true end
      CheckInteractDistance = AGPS_COMBAT_ONLY_OUT("CheckInteractDistance", function(...) return AGPS_CID(...) end)
      UnitAffectingCombat = function() return InCombatLockdown() end
    """)
    ns.CharDB().rxpFollow = False
    ns.RestedXP.Toggle()
    assert ns.RestedXP.On()
    return lua, ns


def _route(lua, ns):
    x, y, z = DELLIS_XYZ
    ns.Nav.SetStops(lua.eval(f"{{ {{ x = {x}, y = {y}, z = {z}, cont = 0, name = 'Acolyte Dellis', "
                             f"npcId = {DELLIS}, npcName = 'Acolyte Dellis', quest = {DELLIS_QUEST} }} }}"),
                    False, "red")
    lua.execute(f"AGPS_GUIDS = {{ target = '{GUID}' }}")


def _turn_in(lua, ns):
    """The player by the NPC, the route still to her: redraws, arrow and guide ticks, the turn-in's events."""
    x, y, _ = DELLIS_XYZ
    N, G = ns.Nav, ns.GPS
    for i in range(4):
        px, py = x + 7 - i, y - 2
        lua.execute(f"AGPS_POS[1], AGPS_POS[2], AGPS_POS[3] = {px}, {py}, 0 AGPS_T = AGPS_T + 0.5")
        N.Status(px, py, 0)
        N.IntoBuildingText(px, py, 0)
        G.Update()
        ns.RestedXP.Tick()
        G.UpdateTargetButton()
    for e in EVENTS:
        lua.globals().AGPS_FIRE(e, "player") if e == "UNIT_QUEST_LOG_CHANGED" else lua.globals().AGPS_FIRE(e)
    lua.globals().AGPS_FIRE("QUEST_TURNED_IN", DELLIS_QUEST, 0, 0)
    # (the guide on to its next step)
    lua.execute("AGPS_STEPS[1].completed = true AGPS_STEPS[1].active = false "
                "RXPG_ARROW.element = { wx = -8800.0, wy = 700.0, instance = 0, step = AGPS_STEPS[2] }")
    ns.RestedXP.Tick()
    G.Update()


def _blocked(lua):
    return list(lua.eval("AGPS_BLOCKED").values()) + list(lua.eval("AGPS_PROTECTED").values())


def test_out_of_combat_the_npc_range_check_is_asked(game):
    # (the sequence reaches the check: the in-combat test below is no empty pass)
    lua, ns = game
    lua.execute("AGPS_BLOCKED = {} AGPS_CID_CALLS = 0 InCombatLockdown = function() return false end")
    ns.interactBlockedAt = None
    _route(lua, ns)
    _turn_in(lua, ns)
    assert lua.eval("AGPS_CID_CALLS") > 0
    assert _blocked(lua) == []


def test_a_turn_in_in_combat_blocks_nothing(game):
    lua, ns = game
    lua.execute("AGPS_BLOCKED = {} AGPS_PROTECTED = {} AGPS_CID_CALLS = 0 InCombatLockdown = function() return true end")
    ns.interactBlockedAt = None
    try:
        _route(lua, ns)
        _turn_in(lua, ns)
        assert _blocked(lua) == []
        assert lua.eval("AGPS_CID_CALLS") == 0
        assert ns.Nav.dest is None or not ns.Nav.NpcReached(ns.Nav.dest)
    finally:
        lua.execute("InCombatLockdown = function() return false end")


def test_a_block_names_the_timed_handler_and_stops_the_checks(game):
    lua, ns = game
    db = ns.db
    db.forbiddenLog = None
    lua.execute("AGPS_BLOCKED = {} InCombatLockdown = function() return false end")
    ns.interactBlockedAt = None
    # (a block out of combat too, as another of the client's rules might: the check called inside a timed handler)
    lua.execute("AGPS_CID = function() AGPS_CID_CALLS = AGPS_CID_CALLS + 1 AGPS_BLOCK('CheckInteractDistance') "
                "return nil end AGPS_CID_CALLS = 0")
    try:
        lua.execute("AGPS_TIMED_FN = AGPS_NS.Timed('events (test 263)', function() "
                    "return AGPS_NS.InteractDistance('target', 3) end)")
        lua.eval("AGPS_TIMED_FN")()
        log = list(db.forbiddenLog.values())
        assert log and log[-1].timed == "events (test 263)" and log[-1].interact
        assert log[-1].event == "ADDON_ACTION_BLOCKED" and log[-1].func == "UNKNOWN()"
        kept = [e for e in db.errors.values() if str(e.what).startswith("blocked: events (test 263)")]
        assert kept, list(e.what for e in db.errors.values())
        assert ns.currentTimed is None  # (set back after the handler)
        # (then not asked again for a while: one block, not one a frame)
        lua.execute("AGPS_T = AGPS_T + 10")
        for _ in range(5):
            assert ns.InteractDistance("target", 3) is None
        assert lua.eval("AGPS_CID_CALLS") == 1
        lua.execute(f"AGPS_T = AGPS_T + {ns.INTERACT_BLOCK_WAIT + 1}")
        ns.InteractDistance("target", 3)
        assert lua.eval("AGPS_CID_CALLS") == 2
    finally:
        lua.execute("AGPS_CID = function() AGPS_CID_CALLS = AGPS_CID_CALLS + 1 return true end")
        ns.interactBlockedAt = None


def test_the_harness_guard_sees_a_secure_frame_touched_in_combat(game):
    # (the guard itself: the Target button's secure frame set in combat is listed)
    lua, ns = game
    lua.execute("AGPS_BLOCKED = {} InCombatLockdown = function() return true end")
    try:
        b = lua.eval("AzerothGPSTargetButton")
        b.SetAttribute(b, "type", None)
        assert any("SetAttribute" in s for s in _blocked(lua))
    finally:
        lua.execute("InCombatLockdown = function() return false end AGPS_BLOCKED = {}")
