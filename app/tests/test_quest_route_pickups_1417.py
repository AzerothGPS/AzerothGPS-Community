"""The Quest Route's "Include quests to pick up" (1.4.17; QuestWays.lua, QuestieData.lua, Layers.lua, Nav.lua; the whole
addon, gameharness).

Kooki3z 2026-12-18, of "Add new quests to the current quest route": "this is the expected function of this or add another
button that can be enabled to for quest route to include quests to pick up and require questie or questieDB which ever
has the quest pickup info to be installed and say it in the tooltip if the user doesn't have it installed".

- Which quests: Questie's (its database is the QuestieDB addon's; which ones the character can take is Questie's own
  QuestieDB.IsDoable), read at run time only, nothing copied or saved. Not in the log, not done already, the level it
  needs reached and not gray, someone or something to pick it up from, then Questie's check (faction, race, class, the
  quests before it).
- Looked through a slice a frame, never all at once; the answer kept for the session and looked at again on a quest
  picked up, turned in, or a level gained.
- The toggle: a round icon in the Quest Route menu's row and a check box in Options > Routing > Quest Route, off by
  default; one of What's routed (Turn-ins only, Objectives only, Tracked quests only: at most one of the four on).
  Without Questie: grayed, can't be turned on, its tooltip saying why in the tooltip's normal yellow.
- The stops: "Pick up: <quest>" with the game's "!", at the quest giver (our NPC data first, Questie's last), ordered in
  with the rest; done once the quest is accepted, its objectives put in by "Add new quests to the current quest route".

A mocked Questie here (its loader's modules: QuestieDB's Query*Single, QuestPointers, IsDoable; ZoneDB), and the quest
log stub of test_quest_route_choices.py around Brill.
"""

import pytest

from test_quest_route_add_1416 import _accept, _moment  # noqa: F401
from test_quest_route_choices import BRILL, _names, _order, game, quests  # noqa: F401
from test_quest_route_menu import _icon, _lit, _right_click, _row, menu  # noqa: F401

TIRISFAL_AREA, TIRISFAL_MAP = 85, 1420
SILVERPINE_AREA, SILVERPINE_MAP = 130, 1421

MOCK = """
AGPS_QCALLS, AGPS_DOABLE = 0, 0
AGPS_FLAGGED = {}
local npcs, objects, quests = {}, {}, {}
AGPS_QNPCS, AGPS_QOBJECTS, AGPS_QQUESTS = npcs, objects, quests
local function get(t) return function(id, key)
  AGPS_QCALLS = AGPS_QCALLS + 1
  if AGPS_QERROR then error("Questie broke") end
  local r = t[id]
  return r and r[key]
end end
local qpointers = {}
AGPS_QQPOINTERS = qpointers
local zdb = {}
function zdb:GetUiMapIdByAreaId(area) return ({ [85] = 1420, [130] = 1421 })[area] end
-- (Questie's own check, as it reads its data: the faction's races, one of the quests before it done)
local function doable(id)
  AGPS_DOABLE = AGPS_DOABLE + 1
  local q = quests[id]
  if not q then return false end
  if q.requiredRaces == "A" and UnitFactionGroup("player") == "Horde" then return false end
  if q.preQuestSingle then
    local any = false
    for _, p in ipairs(q.preQuestSingle) do if AGPS_FLAGGED[p] then any = true end end
    if not any then return false end
  end
  return true
end
Questie = { started = true }
QuestieLoader = { _modules = { QuestieDB = { NPCPointers = {}, QuestPointers = qpointers, QueryNPCSingle = get(npcs),
  QueryObjectSingle = get(objects), QueryQuestSingle = get(quests), IsDoable = doable }, ZoneDB = zdb } }
"""

AVAILABLE, COMPLETED, ALLIANCE, NO_PRE, TOO_HIGH, FOLLOW_UP, GRAY, IN_LOG, ITEM, SILVERPINE = range(801, 811)
GIVER, OURS, FAR_GIVER = 990101, 990102, 990103


def _pct(ns, x, y, ui=TIRISFAL_MAP):
    b = ns.Maps[ui].bounds
    return (b[4] - y) / (b[4] - b[2]) * 100, (b[3] - x) / (b[3] - b[1]) * 100


def _qnpc(lua, ns, id, name, x, y, area=TIRISFAL_AREA, ui=TIRISFAL_MAP, side="H"):
    u, v = _pct(ns, x, y, ui)
    lua.execute(f"""AGPS_QNPCS[{id}] = {{ name = "{name}", friendlyToFaction = "{side}",
      spawns = {{ [{area}] = {{ {{ {u}, {v} }} }} }} }}""")


def _qquest(lua, id, name, level=12, need=10, starter=GIVER, extra=""):
    started = f"{{ {{ {starter} }} }}" if starter else "{ nil, nil, { 1234 } }"
    lua.execute(f"""AGPS_QQUESTS[{id}] = {{ name = "{name}", questLevel = {level}, requiredLevel = {need},
      startedBy = {started} {extra} }} AGPS_QQPOINTERS[{id}] = true""")


@pytest.fixture
def questie(game, quests):
    """A Questie with ten quests (the player a level 14 Horde in Brill): one to take, one done, one the Alliance's, one
    whose quest before isn't done, one too high, one whose quest before is done (its giver one our data has too), one
    gray, one in the log, one from an item, one in Silverpine."""
    lua, ns = game
    G, N, st = ns.GPS, ns.Nav, ns.settings.gps
    was = (st.questIncludePickups, st.useQuestieData, ns.db.npcs, st.questAddNew, st.questAutoReroute)
    ns.db.npcs = lua.eval("{}")
    st.useQuestieData, st.questIncludePickups, st.questAddNew, st.questAutoReroute = True, False, True, False
    lua.execute(MOCK)
    lua.execute("AGPS_QL_STUB.IsQuestFlaggedCompleted = function(id) return AGPS_FLAGGED[id] == true end")
    bx, by = BRILL
    _qnpc(lua, ns, GIVER, "Deathguard Pick", bx + 60, by)
    _qnpc(lua, ns, OURS, "Apothecary Ours", bx + 300, by + 300)  # (Questie's spot: ours wins)
    # (talked to: our own data's spot and floor)
    lua.execute(f"AGPS_NS.db.npcs[{OURS}] = {{ name = 'Apothecary Ours', cont = 0, x = {bx}, y = {by + 80}, z = 61.5 }}")
    sb = ns.Maps[SILVERPINE_MAP].bounds
    _qnpc(lua, ns, FAR_GIVER, "Silverpine Courier", (sb[1] + sb[3]) / 2, (sb[2] + sb[4]) / 2, SILVERPINE_AREA,
          SILVERPINE_MAP)
    _qquest(lua, AVAILABLE, "Fresh Start")
    _qquest(lua, COMPLETED, "Old News")
    _qquest(lua, ALLIANCE, "For the Alliance", extra=', requiredRaces = "A"')
    _qquest(lua, NO_PRE, "Second Step", extra=", preQuestSingle = { 899 }")
    _qquest(lua, TOO_HIGH, "Too Hard", level=30, need=28)
    _qquest(lua, FOLLOW_UP, "Follow Up", level=13, starter=OURS, extra=", preQuestSingle = { 802 }")
    _qquest(lua, GRAY, "Gray Chore", level=5, need=1)
    _qquest(lua, IN_LOG, "In The Log")
    _qquest(lua, ITEM, "From An Item", starter=None)
    _qquest(lua, SILVERPINE, "Silverpine Errand", starter=FAR_GIVER)
    lua.execute(f"AGPS_FLAGGED[{COMPLETED}] = true")
    quests({"id": IN_LOG, "title": "In The Log", "dx": 200, "level": 12})
    ns.QuestieData.Reset()
    N.pickupDropped = lua.eval("{}")
    G.pickupWaiting, G.pickupAddPending = None, None
    if G.askBox is None:  # (the quests fixture puts its question box back after: made once, as a question does)
        G.Ask("AzerothGPSGroupQuest", "?", "Keep", "Leave Out", lua.eval("function() end"), lua.eval("function() end"))
        G.askBox._shown = False
    yield lua, ns
    lua.execute("Questie = nil QuestieLoader = nil AGPS_QERROR = nil rawset(AGPS_QL_STUB, 'IsQuestFlaggedCompleted', nil)")
    ns.QuestieData.Reset()
    N.pickupDropped = lua.eval("{}")
    G.pickupWaiting, G.pickupAddPending = None, None
    (st.questIncludePickups, st.useQuestieData, ns.db.npcs, st.questAddNew, st.questAutoReroute) = was
    G.CloseQuestWays()


def _avail(ns):
    s = ns.QuestieData.avail
    return sorted(int(k) for k in s.set.keys()) if s else None


def _pickups(ns):
    N = ns.Nav
    return [N.stops[i] for i in range(1, len(N.stops) + 1) if N.stops[i].pickup]


# --- which quests -------------------------------------------------------------------------------------------------

def test_the_quests_to_pick_up_are_questies_by_its_own_check(questie):
    lua, ns = questie
    QZ = ns.QuestieData
    assert QZ.PickupsReady() and QZ.PickupsWhyNot() is None
    assert QZ.LookAvailable(True)
    # not done, not in the log, the level reached and not gray, from an NPC, Questie's IsDoable (faction, quests before)
    assert _avail(ns) == [AVAILABLE, FOLLOW_UP, SILVERPINE]
    # (the cheap checks first: Questie's check only for the ones they leave, the done, in the log, too high, gray and
    # item ones never asked about)
    assert lua.eval("AGPS_DOABLE") == 5  # (available, Alliance's, no quest before, follow-up, Silverpine)
    # the level: gray at 14 is 8 and under (the classic rule, the game giving no green range here)
    assert QZ.GrayLevel(14) == 8 and QZ.GrayLevel(5) == 0 and QZ.GrayLevel(50) == 39
    lua.execute("AGPS_LEVEL = 4")
    try:
        QZ.LookAvailable(True)
        assert _avail(ns) == [GRAY]  # (the others need level 10; the level 5 one isn't gray at 4)
    finally:
        lua.execute("AGPS_LEVEL = nil")


def test_questie_breaking_or_absent_finds_none_and_errors_nothing(questie):
    lua, ns = questie
    QZ = ns.QuestieData
    lua.execute("AGPS_QERROR = true")
    QZ.LookAvailable(True)
    assert _avail(ns) == []
    lua.execute("AGPS_QERROR = nil Questie.started = false")
    QZ.Reset()
    assert QZ.PickupsWhyNot() == "starting" and QZ.Available() is None and QZ.availLook is None
    assert ns.Layers.PickupStops(False) is not None and len(ns.Layers.PickupStops(False)) == 0
    lua.execute("Questie = nil")
    assert QZ.PickupsWhyNot() == "missing"
    lua.execute("Questie = { started = true }")
    ns.settings.gps.useQuestieData = False
    assert QZ.PickupsWhyNot() == "off"


# --- the toggle ---------------------------------------------------------------------------------------------------

def test_off_by_default_and_a_second_control_in_options(questie):
    lua, ns = questie
    assert ns.DEFAULTS.gps.questIncludePickups is False
    e = ns.GPS.QuestWayEntry("pickups")
    assert str(e.key) == "questIncludePickups" and str(e.group) == "what" and str(e.word) == "pickups"
    assert str(e.label) == "Include quests to pick up"
    spec = ns.Options.SettingSpec("questIncludePickups").spec
    assert str(spec.label) == str(e.label) and "Needs Questie installed" in str(spec.tip)
    assert spec.enabled()  # (Questie here)


def test_without_questie_the_toggle_is_grayed_and_cant_turn_on(questie):
    lua, ns = questie
    G, st = ns.GPS, ns.settings.gps
    lua.execute("Questie = nil")
    said = []
    ns.Print = lambda m: said.append(str(m))
    _right_click(ns)
    b = _icon(ns, "pickups")
    assert _lit(b) is False and b.on is False
    assert str(b.why) == "Needs Questie installed: it knows which quests you can pick up."
    # clicked: never on, said why; the saved setting untouched
    b._scripts.OnClick(b, "LeftButton")
    assert st.questIncludePickups is False and not G.QuestToggleOn("pickups") and _lit(b) is False
    assert said[-1] == "Needs Questie installed: it knows which quests you can pick up."
    assert G.SetQuestToggle("pickups", True) is False and st.questIncludePickups is False
    # (a saved "on" from a session with Questie: off now, kept as it was)
    st.questIncludePickups = True
    assert not G.QuestToggleOn("pickups") and not G.PickupsOn()
    st.questIncludePickups = False
    # its tooltip: the line why, in the tooltip's normal yellow (never red)
    lines = []
    lua.execute("AGPS_OLD_TIP = { S = GameTooltip.SetText, A = GameTooltip.AddLine }")
    lua.globals().GameTooltip.SetText = lambda self, text, *a: lines.append(("title", str(text)))
    lua.globals().GameTooltip.AddLine = lambda self, text, r=None, g=None, bb=None, *a: lines.append(
        (str(text), r, g, bb))
    try:
        b._scripts.OnEnter(b)
    finally:
        lua.execute("GameTooltip.SetText = AGPS_OLD_TIP.S GameTooltip.AddLine = AGPS_OLD_TIP.A")
    assert lines[0] == ("title", "Include quests to pick up")
    assert ("Needs Questie installed: it knows which quests you can pick up.", 1, 0.82, 0) in lines
    # Options: grayed too
    assert not ns.Options.SettingSpec("questIncludePickups").spec.enabled()
    # still starting, or our option to read it off: said so
    lua.execute("Questie = { started = false }")
    assert str(G.QuestWayWhyNot("pickups")) == "Questie is still starting up; try again in a moment."
    lua.execute("Questie.started = true")
    st.useQuestieData = False
    assert "Use Questie's NPC data when installed" in str(G.QuestWayWhyNot("pickups"))
    st.useQuestieData = True
    assert G.QuestWayWhyNot("pickups") is None and G.QuestToggle("pickups", True) is not False
    assert st.questIncludePickups is True


def test_one_of_whats_routed_at_most_one_on(questie):
    lua, ns = questie
    G, st = ns.GPS, ns.settings.gps
    for other, key in (("turnins", "questTurninsOnly"), ("objectives", "questObjectivesOnly"),
                       ("tracked", "questTrackedOnly")):
        G.SetQuestToggle(other, True)
        assert st[key] is True
        G.SetQuestToggle("pickups", True)  # (on: the other off)
        assert st.questIncludePickups is True and st[key] is False
        G.SetQuestToggle(other, True)  # (the other on: this one off)
        assert st.questIncludePickups is False and st[key] is True
        G.SetQuestToggle(other, False)
    # This zone only and the order: with anything
    G.SetQuestToggle("pickups", True)
    G.SetQuestToggle("zone", True)
    G.SetQuestToggle("low", True)
    assert st.questIncludePickups is True and st.questZoneOnly is True and st.questLevelOrder == "low"
    G.SetQuestToggle("zone", False)
    G.SetQuestToggle("fastest", True)
    # /agps questroute pickups
    assert str(G.QuestWayByWord("pickups")) == "pickups"


def test_add_new_quests_says_it_only_takes_quests_just_picked_up(questie):
    lua, ns = questie
    e = ns.GPS.QuestWayEntry("addNew")
    assert "just picked up" in str(e.tip) and "Include quests to pick up" in str(e.tip)
    tip = str(ns.Options.SettingSpec("questAddNew").spec.tip)
    assert "just picked up" in tip and "Include quests to pick up" in tip


# --- the stops ----------------------------------------------------------------------------------------------------

def test_the_quest_route_goes_to_the_givers_ordered_in_with_the_rest(questie):
    lua, ns = questie
    G, N, st = ns.GPS, ns.Nav, ns.settings.gps
    ns.QuestieData.LookAvailable(True)
    G.QuestRoute()
    assert _names(ns) == ["In The Log"]  # (off: as before)
    G.SetQuestToggle("pickups", True)
    G.QuestRoute()
    assert sorted(_names(ns)) == sorted(["In The Log", "Pick up: Fresh Start", "Pick up: Follow Up",
                                         "Pick up: Silverpine Errand"])
    picks = {str(d.name): d for d in _pickups(ns)}
    bang = "Interface\\GossipFrame\\AvailableQuestIcon"
    assert str(N.QUEST_BANG) == bang
    for d in picks.values():
        assert str(d.tex) == bang and d.questRoute and d.questLog and d.pickup and not d.turnin
        assert str(N.StopIcon(d)) == bang
    # its giver: Questie's NPC where only Questie knows it (no height), ours where we do (our spot and floor)
    fresh, follow = picks["Pick up: Fresh Start"], picks["Pick up: Follow Up"]
    assert fresh.npcId == GIVER and fresh.noHeight and fresh.quest == AVAILABLE
    assert follow.npcId == OURS and not follow.noHeight and follow.z == pytest.approx(61.5)
    assert follow.x == pytest.approx(BRILL[0], abs=3) and follow.y == pytest.approx(BRILL[1] + 80, abs=3)
    assert follow.questLevel == 13  # (Questie's level: "Lowest level first" bands it)
    # ordered in: the nearest first, the far one last
    assert str(N.stops[len(N.stops)].name) == "Pick up: Silverpine Errand"
    # This zone only: not the Silverpine one
    st.questZoneOnly = True
    try:
        G.QuestRoute()
        assert "Pick up: Silverpine Errand" not in _names(ns) and "Pick up: Fresh Start" in _names(ns)
    finally:
        st.questZoneOnly = False
    # never one the player took off this session (not saved: the quest isn't in the log to keep it for)
    (i,) = [i for i in range(1, len(N.stops) + 1) if str(N.stops[i].name) == "Pick up: Fresh Start"]
    before = len(N.questDropped)
    N.RemoveStop(i)
    assert N.pickupDropped[AVAILABLE] and len(N.questDropped) == before
    G.QuestRoute()
    assert "Pick up: Fresh Start" not in _names(ns) and "Pick up: Follow Up" in _names(ns)


def test_accepting_the_quest_is_the_stop_done_and_its_objectives_join(questie, quests):
    lua, ns = questie
    G, N = ns.GPS, ns.Nav
    QZ = ns.QuestieData
    QZ.LookAvailable(True)
    G.SetQuestToggle("pickups", True)
    G.QuestRoute()
    (fresh,) = [d for d in _pickups(ns) if d.quest == AVAILABLE]
    assert not N.QuestStopDone(fresh)  # (not in the log: not done for that, as a quest stop would be)
    # accepted: in the log, at its own spot north of Brill
    quests({"id": IN_LOG, "title": "In The Log", "dx": 200, "level": 12},
           {"id": AVAILABLE, "title": "Fresh Start", "dx": 90, "level": 12})
    _accept(lua, ns, AVAILABLE)
    assert N.QuestStopDone(fresh)
    assert "Fresh Start" in _names(ns)  # (its objectives put in: "Add new quests to the current quest route")
    N.PruneQuestStops()
    if N.stops[1].pickup and N.stops[1].quest == AVAILABLE:  # (the next stop: done by its quest, moves on)
        N.QuestCheck(BRILL[0], BRILL[1], 0)
        assert N.stops[1].questDone
    else:
        assert "Pick up: Fresh Start" not in _names(ns)
    # Questie's answer: out of it at once, a new look started (the quests that ruled it out)
    assert AVAILABLE not in (_avail(ns) or []) and QZ.availLook is not None


def test_a_quest_turned_in_or_a_level_gained_looks_again_only_when_wanted(questie):
    lua, ns = questie
    QZ, st = ns.QuestieData, ns.settings.gps
    QZ.LookAvailable(True)
    calls = lua.eval("AGPS_QCALLS")
    assert QZ.Available() is not None and QZ.availLook is None and lua.eval("AGPS_QCALLS") == calls  # (kept)
    # off: marked out of date, no look spent
    lua.eval("AGPS_FIRE")("QUEST_TURNED_IN", COMPLETED, 0, 0)
    assert QZ.avail.stale and QZ.availLook is None
    # on: looked at again, the old answer meanwhile
    st.questIncludePickups = True
    lua.eval("AGPS_FIRE")("QUEST_TURNED_IN", COMPLETED, 0, 0)
    assert QZ.availLook is not None and _avail(ns) == [AVAILABLE, FOLLOW_UP, SILVERPINE]
    QZ.availLook = None
    assert QZ.PickupsChanged("level") and QZ.availLook is not None


def test_the_look_is_a_slice_a_frame_and_the_route_waits_for_the_first(questie, quests):
    lua, ns = questie
    G, N, QZ = ns.GPS, ns.Nav, ns.QuestieData
    for k in range(30):
        _qquest(lua, 820 + k, f"Filler {k}", need=50)  # (too high: cheap to rule out)
    lua.execute("""AGPS_TIMERS = {} AGPS_OLDAFTER = C_Timer.After
      C_Timer.After = function(_, f) AGPS_TIMERS[#AGPS_TIMERS + 1] = f end
      AGPS_PICKS = 0 AGPS_OLDCAN = AGPS_NS.QuestieData.CanPickUp
      AGPS_NS.QuestieData.CanPickUp = function(...) AGPS_PICKS = AGPS_PICKS + 1 return AGPS_OLDCAN(...) end""")
    said = []
    ns.Print = lambda m: said.append(str(m))
    QZ.AVAIL_CHUNK = 8
    try:
        quests()  # (nothing in the log)
        G.SetQuestToggle("pickups", True)
        assert QZ.availLook is not None and QZ.avail is None  # (started when turned on, not done in the frame)
        G.QuestRoute()
        assert len(N.stops) == 0 and G.pickupWaiting
        assert said[-1] == "Quest Route: looking up the quests you can pick up; they're added in a moment."
        ticks = 0
        while lua.eval("#AGPS_TIMERS") > 0:
            lua.execute("AGPS_PICKS = 0 local f = table.remove(AGPS_TIMERS, 1) f()")
            assert lua.eval("AGPS_PICKS") <= 8
            ticks += 1
            assert ticks < 50
        # (nothing in the log now: In The Log is one to pick up too)
        assert ticks >= 5 and QZ.availLook is None and _avail(ns) == [AVAILABLE, FOLLOW_UP, IN_LOG, SILVERPINE]
        # the look done: the Quest Route asked for made now, with them
        assert not G.pickupWaiting and sorted(_names(ns)) == sorted(
            ["Pick up: Fresh Start", "Pick up: Follow Up", "Pick up: In The Log", "Pick up: Silverpine Errand"])
        assert said[-1].startswith("Quest Route: 4 stops (0 to do, 0 to turn in, 4 to pick up)")
    finally:
        QZ.AVAIL_CHUNK = 150
        lua.execute("""C_Timer.After = AGPS_OLDAFTER AGPS_TIMERS = nil
          AGPS_NS.QuestieData.CanPickUp = AGPS_OLDCAN AGPS_OLDCAN = nil""")


def test_new_quests_to_pick_up_slot_into_the_route_on(questie):
    lua, ns = questie
    G, N, QZ = ns.GPS, ns.Nav, ns.QuestieData
    lua.execute(f"AGPS_FLAGGED[{COMPLETED}] = nil")  # (Follow Up's quest before not done yet)
    QZ.LookAvailable(True)
    G.SetQuestToggle("pickups", True)
    G.QuestRoute()
    assert "Pick up: Follow Up" not in _names(ns) and "Pick up: Fresh Start" in _names(ns)
    order = _order(ns)
    # its quest before turned in: the new look finds it, put in where it fits, the rest kept in its order
    lua.execute(f"AGPS_FLAGGED[{COMPLETED}] = true")
    QZ.LookAvailable(True)
    assert G.pickupAddPending
    G.pickupAddPending = None
    assert G.PickupAddTick() == 1
    assert [n for n in _order(ns) if n != "Pick up: Follow Up"] == order and "Pick up: Follow Up" in _names(ns)
    # a look again: nothing new, nothing doubled
    QZ.LookAvailable(True)
    G.pickupAddPending = None
    assert G.PickupAddTick() == 0
    # never outside a Quest Route
    N.Clear()
    QZ.LookAvailable(True)
    assert not G.pickupAddPending and len(N.stops) == 0


def test_the_file_reads_questie_only():
    from azerothgps.paths import ADDON_DIR
    text = (ADDON_DIR / "QuestieData.lua").read_text(encoding="utf-8")
    for bad in ("ns.db", "CharDB", "AzerothGPSDB", "ImportModule(", "loadstring", "setfenv"):
        assert bad not in text, bad
    # (Questie's own check, never a copy of it: IsDoable called, pcall'd)
    assert "pcall(db.IsDoable, id)" in text
