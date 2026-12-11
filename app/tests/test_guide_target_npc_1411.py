"""A guide step's "target X" picks X, never the nearest other NPC (1.4.11, item 279, Kooki3z 2026-12-10 in Orgrimmar's
Cleft of Shadow: "step was to target Craven, our targeting went to Mirket, i want to make sure any new NPCs detected are
being considered for targeting updates in guides too").

RestedXP's step (its Hardcore 20-30 guide) is `.goto Orgrimmar,44.70,52.00`, ">>Talk to |cRXP_FRIENDLY_Craven|r",
">>He patrols in the Cleft of Shadows", `.target Craven Drok`. Its point is 1.5 yd from Mirket's shipped spawn (the
Warlock Trainer) and 23.6 yd from Craven Drok's; the step's text says "Craven", not "Craven Drok", so Layers.GuideNpc
named nobody and fell back to the NPC nearest the point: Mirket, whose name the Target button's macro then targeted
and marked. Now the step's `.target` names go with it (RestedXP.lua's X.Targets) and only an NPC of one of those names
is the step's (Layers.GuideTargetNpc), from every NPC list the addon keeps: the shipped spawns (the volunteers' finds
merged in each update), the NPCs the player talked to (ns.db.npcs) and the volunteers' own sightings. None known: the
step keeps its point, the Target button targets the name, and the miss goes to the data volunteers' channel ("g")."""

import pytest

CRAVEN_ID, MIRKET_ID = 5639, 3325
# (Orgrimmar 44.70, 52.00 in world yards: the map's bounds, x 2273.88 .. 1338.46 and y -3680.6 .. -5083.21)
STEP = (2273.88 - 0.52 * 935.42, -3680.6 - 0.447 * 1402.61)
TEXT = "Talk to Craven He patrols in the Cleft of Shadows"


@pytest.fixture(scope="module")
def game():
    pytest.importorskip("lupa.lua51")
    from azerothgps.gameharness import start
    lua, ns = start(saved="UnitFactionGroup = function() return 'Horde', 'Horde' end; AGPS_LEVEL = 30\n")
    ns.Nav.FUN = False
    return lua, ns


@pytest.fixture()
def clean(game):
    lua, ns = game
    lua.execute("AGPS_NS.Nav.guideMisses = {}; AGPS_NS.Volunteers.guideWanted = {}; AzerothGPS_Collected = nil")
    ns.settings.gps.volunteerRole = "none"
    yield lua, ns
    ns.Nav.Clear()
    lua.execute("""
      AGPS_NS.db.npcs[999001] = nil; AGPS_NS.db.npcs[CRAVEN_ID or 5639] = nil
      AzerothGPS_Collected = nil
    """)
    ns.settings.gps.volunteerRole = "none"


def _insert(lua, ns, x, y, text, targets=None, cont=1):
    N = ns.Nav
    N.Clear()
    t = "nil" if targets is None else "{ " + ", ".join(repr(v) for v in targets) + " }"
    assert N.InsertStop(lua.eval(f"{{ x = {x}, y = {y}, cont = {cont}, name = {text!r}, npcText = {text!r}, "
                                 f"npcTargets = {t}, rxp = '4566:test' }}"), 1, True)
    return N.stops[1]


def test_the_shipped_data_has_both_and_mirket_is_nearest_the_point(game):
    lua, ns = game
    _, by_id, _ = ns.Layers.ShippedNpcs()
    assert str(by_id[CRAVEN_ID].name) == "Craven Drok" and str(by_id[MIRKET_ID].name) == "Mirket"
    # (the old way, no target names: the nearest, Mirket, as Kooki3z saw)
    n = ns.Layers.GuideNpc(1, STEP[0], STEP[1], TEXT)
    assert n is not None and n.id == MIRKET_ID


def test_restedxps_target_line_is_read_from_the_step(game):
    lua, ns = game
    X = ns.RestedXP
    t = X.Targets(lua.eval("""{ elements = {
      { tag = "goto", text = nil },
      { tag = "accept", text = "Accept Alliance Relations", questId = 1431 },
      { tag = "target", textOnly = true, targets = { "Craven Drok" }, unitlist = { "Craven Drok" } } } }"""))
    assert [str(t[i]) for i in range(1, len(t) + 1)] == ["Craven Drok"]
    # (no `.target`: the friendly NPCs its text names in RestedXP's own color tag)
    t = X.Targets(lua.eval("""{ elements = { { tag = "goto", text = ">>Talk to |cRXP_FRIENDLY_Craven|r" } } }"""))
    assert [str(t[i]) for i in range(1, len(t) + 1)] == ["Craven"]
    assert X.Targets(lua.eval("{ elements = { { tag = 'goto', text = 'Go here' } } }")) is None


def test_the_craven_drok_step_targets_craven_drok_not_mirket(clean):
    lua, ns = clean
    s = _insert(lua, ns, *STEP, TEXT, ["Craven Drok"])
    assert s.npcId == CRAVEN_ID and str(s.npcName) == "Craven Drok"
    # (he patrols, 23 yd off: the step keeps the guide's own point)
    assert (s.x, s.y) == pytest.approx(STEP)
    assert "/targetexact Craven Drok" in str(ns.GPS.TargetNpcMacro(s))
    # (the text's "Craven" alone, RestedXP's color tag: him too, never Mirket)
    s = _insert(lua, ns, *STEP, TEXT, ["Craven"])
    assert s.npcId == CRAVEN_ID


def test_a_target_none_of_our_lists_has_keeps_the_point_and_targets_the_name(clean):
    lua, ns = clean
    s = _insert(lua, ns, *STEP, "Talk to Nobody Atall", ["Nobody Atall"])
    assert s.npcId is None and str(s.npcName) == "Nobody Atall" and s.npcTarget
    assert (s.x, s.y) == pytest.approx(STEP)
    ns.Nav.dest = s
    assert lua.eval("function(a) return AGPS_NS.GPS.TargetNpcCandidate() == a end")(s)
    assert str(ns.GPS.TargetNpcMacro(s)).find("/targetexact Nobody Atall") >= 0
    m = ns.Nav.guideMisses["nobody atall"]
    assert str(m.kind) == "missing" and m.n == 1


def test_a_newly_found_npc_is_picked_up_by_guide_targeting(clean):
    lua, ns = clean
    # (an NPC the player talked to, not in the shipped data: a new find, near the step)
    lua.execute(f"""
      AGPS_NS.db.npcs[999001] = {{ name = "Zarnok Newfound", cont = 1, x = {STEP[0] + 30}, y = {STEP[1]}, z = -10 }}
    """)
    s = _insert(lua, ns, *STEP, "Talk to Zarnok", ["Zarnok Newfound"])
    assert s.npcId == 999001 and str(s.npcName) == "Zarnok Newfound"
    # (a shipped NPC talked to somewhere else than its shipped spawn: where it really stands wins, nearer the point;
    # within GUIDE_NPC_YD the step is put at it, its height too)
    lua.execute(f"""
      AGPS_NS.db.npcs[{CRAVEN_ID}] = {{ name = "Craven Drok", cont = 1, x = {STEP[0] + 3}, y = {STEP[1] + 2}, z = -1.5 }}
    """)
    s = _insert(lua, ns, *STEP, TEXT, ["Craven Drok"])
    assert s.npcId == CRAVEN_ID and (s.x, s.y, s.z) == pytest.approx((STEP[0] + 3, STEP[1] + 2, -1.5))
    assert "craven drok" not in ns.Nav.guideMisses  # (found at the point: no miss)


def test_a_volunteers_sighting_is_picked_up_while_volunteering(clean):
    lua, ns = clean
    lua.execute(f"""
      AzerothGPS_Collected = {{ v = 1, records = {{
        ["999002:1:0:0:30"] = {{ id = 999002, name = "Brakka Seen", cont = 1, x = {STEP[0] - 40}, y = {STEP[1]},
          prec = 10, first = 1, last = 1, n = 1 }} }} }}
    """)
    s = _insert(lua, ns, *STEP, "Talk to Brakka", ["Brakka Seen"])
    assert s.npcId is None  # (Neither: the store isn't read)
    ns.settings.gps.volunteerRole = "scanner"
    s = _insert(lua, ns, *STEP, "Talk to Brakka", ["Brakka Seen"])
    assert s.npcId == 999002


def test_a_miss_goes_to_the_volunteers_channel_and_its_real_spot_when_seen(clean):
    lua, ns = clean
    V = ns.Volunteers
    _insert(lua, ns, *STEP, "Talk to Nobody Atall", ["Nobody Atall"])
    assert lua.eval("AzerothGPS_Collected") is None  # (Neither, the default: nothing kept)
    ns.settings.gps.volunteerRole = "scanner"
    _insert(lua, ns, *STEP, "Talk to Nobody Atall", ["Nobody Atall"])
    g = lua.eval("AzerothGPS_Collected.guidenpcs")
    rows = [g[k] for k in g]
    assert len(rows) == 1 and str(rows[0].kind) == "missing" and str(rows[0].name) == "Nobody Atall"
    assert (rows[0].x, rows[0].y) == pytest.approx(STEP, abs=0.1)
    assert V.GuideWanted("Nobody Atall")
    # (the player then targets it: its spot and id go in, "seen")
    assert V.GuideSeen(424242, "Nobody Atall", lua.eval(f"{{ x = {STEP[0] + 50}, y = {STEP[1]}, z = -9 }}"), 10) == 1
    r = rows[0]
    assert str(r.kind) == "seen" and r.id == 424242 and (r.nx, r.ny) == pytest.approx((STEP[0] + 50, STEP[1]))
    # (packed for the hand-off and the upload, and read back the same)
    text = V.Pack(lua.eval("function(r) r.t = 'g' return { r } end")(r))
    assert str(text).startswith("!g,seen,")
    back = V.Unpack(text)[1]
    assert str(back.name) == "Nobody Atall" and back.id == 424242 and back.prec == 10


def test_only_a_collector_that_reads_them_is_handed_the_guide_records(game):
    lua, ns = game
    # (a 1.4.10 Collector, format 2, would drop "!g" on reading it: kept for one that reads it)
    assert ns.Volunteers.TYPES.g.since == 3 and ns.Volunteers.FORMAT >= 3


def test_the_review_reads_and_lists_guide_npcs():
    from azerothgps import volunteers as VO
    from azerothgps import volunteer_review as VR
    item = "!g,seen,bmc,1,1c9z,-xfx,1ka,1cgp,-xkl,-5e,a,1,2,3,Craven Drok,rxp,Cleft of Shadow"
    r = VO.unpack_typed(item)
    assert r is not None and r["name"] == "Craven Drok" and r["id"] == int("bmc", 36) and r["kind"] == "seen"
    miss = VO.unpack_typed("!g,missing,,1,1c9z,-xfx,,,,,,1,2,1,Nobody Atall,rxp,")
    assert miss is not None and miss["kind"] == "missing"
    rows = VR.guide_npcs([{"typed": {"g": [r, miss]}}])
    assert [x["name"] for x in rows] == ["Nobody Atall", "Craven Drok"]
    assert rows[1]["nx"] is not None and rows[1]["kind"] == "seen"
