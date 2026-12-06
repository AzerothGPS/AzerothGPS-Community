"""Data volunteers, beyond the NPCs (1.4.6; Kooki3z 2026-12-02: "Just say data volunteer because we need to expand this
to cooking fires, anvils, moonwells, anytime a path seems to flip direction while being followed", and "Portals, bosses,
rare spawns, etc"). VolunteersPlaces.lua: objects hovered or used, NPCs worth their own line, portal and instance links;
VolunteersFlips.lua: a route that turned back on the player following it; VolunteersComm.lua's typed records ("!o",
"!u", "!l", "!f") packed, handed on and read back by `agps volunteers import`. Neither: nothing."""

import json

import pytest

from azerothgps import volunteers as VO

pytest.importorskip("lupa.lua51")


@pytest.fixture()
def game():
    from azerothgps.gameharness import start
    lua, ns = start()
    lua.execute("""
      AzerothGPS_Collected = nil
      AGPS_COMBAT = false
      InCombatLockdown = function() return AGPS_COMBAT end
      UnitAffectingCombat = function() return AGPS_COMBAT end
      AGPS_TIP_TEXT = nil
      AGPSTipTextLeft1 = { GetText = function() return AGPS_TIP_TEXT end }
      AGPS_TIP = { GetName = function() return "AGPSTip" end, GetUnit = function() return nil end,
        GetOwner = function() return UIParent end,
        GetTooltipData = function() return { guid = "GameObject-0-1-0-1-1685-0000AB" } end }
      AGPS_UNITS = {}
      local function u(t) return AGPS_UNITS[t] end
      UnitExists = function(t) return u(t) ~= nil end
      UnitGUID = function(t) return u(t) and u(t).guid end
      UnitName = function(t) if t == "player" then return "Me" end return u(t) and u(t).name end
      UnitIsPlayer = function(t) return false end
      UnitPlayerControlled = function(t) return false end
      UnitLevel = function(t) return u(t) and u(t).level end
      UnitReaction = function(t) return u(t) and u(t).react end
      UnitClassification = function(t) return u(t) and u(t).cls or "normal" end
      CheckInteractDistance = function() return false end
    """)
    ns.settings.gps.volunteerRole = "none"  # (Scanner by default since 2026-12-02: each test picks its role)
    ns.Volunteers.Refresh()
    lua.execute("AzerothGPS_Collected = nil")
    yield lua, ns
    ns.settings.gps.volunteerRole = "none"
    ns.Volunteers.Refresh()


def _on(ns, role="scanner"):
    ns.settings.gps.volunteerRole = role
    ns.Volunteers.Refresh()


def _rows(lua, ns, tbl):
    t = lua.eval("AzerothGPS_Collected")
    if t is None or t[tbl] is None:
        return []
    return [t[tbl][k] for k in t[tbl].keys()]


def _at(lua, x, y, cont=0, t=None):
    lua.execute(f"AGPS_POS = {{ {x}, {y}, {cont} }}")
    if t is not None:
        lua.execute(f"AGPS_T = {t}")


def _hover(lua, ns, text):
    lua.execute(f'AGPS_TIP_TEXT = "{text}"')
    return ns.Volunteers.OnTooltip(lua.eval("AGPS_TIP"))


# Objects -------------------------------------------------------------------------------------------------------------

def test_objects_hovered_or_used_of_the_kinds_we_want_only(game):
    lua, ns = game
    V = ns.Volunteers
    assert not _hover(lua, ns, "Anvil") and lua.eval("AzerothGPS_Collected") is None  # (Neither: nothing)
    _on(ns)
    assert V.ObjectKind("Anvil") == "anvil" and V.ObjectKind("Heated Forge") == "forge"
    assert V.ObjectKind("Cooking Fire") == "fire" and V.ObjectKind("Moon Well") == "moonwell"
    assert V.ObjectKind("Ironforge") is None and V.ObjectKind("Peacebloom") is None  # (never a herb, ore, a chest)
    assert V.ObjectKind("Portal to Orgrimmar") == "portal" and V.ObjectKind("Meeting Stone") == "stone"
    assert _hover(lua, ns, "Anvil")
    assert not _hover(lua, ns, "Anvil")  # (the same name within HOVER_THROTTLE)
    assert not _hover(lua, ns, "Copper Vein")
    o, = _rows(lua, ns, "objects")
    assert str(o.kind) == "anvil" and o.oid == 1685 and o.prec == V.OBJECT_PREC["hover"] and str(o.t) == "o"
    assert str(o.sub) == "Brill" and o.x == 2254.0
    # used: interact range, the better spot kept, one record
    lua.execute("AGPS_T = (AGPS_T or 1000) + 10")
    lua.execute("""C_TradeSkillUI = { GetAllRecipeIDs = function() return { 1, 2 } end,
      GetRecipeRequirements = function(id) return { { name = "Anvil", met = true }, { name = "Forge", met = false } } end }""")
    assert V.NoteCraftTools() == 1
    o, = _rows(lua, ns, "objects")
    assert o.n == 2 and o.prec == V.OBJECT_PREC["used"]
    assert V.NoteObject("mailbox") is not None and len(_rows(lua, ns, "objects")) == 2
    lua.execute("AGPS_COMBAT = true")
    assert V.NoteObject("mailbox") is None  # (out of combat only)
    lua.execute("AGPS_COMBAT = false")


def test_a_unit_item_or_ui_tooltip_is_not_an_object(game):
    lua, ns = game
    _on(ns)
    lua.execute("AGPS_TIP.GetUnit = function() return 'Anvil', 'mouseover' end")
    assert not _hover(lua, ns, "Anvil")
    lua.execute("AGPS_TIP.GetUnit = function() return nil end; AGPS_TIP.GetOwner = function() return Minimap end")
    assert not _hover(lua, ns, "Anvil")
    assert _rows(lua, ns, "objects") == []


# NPCs worth their own line -------------------------------------------------------------------------------------------

def _unit(lua, token, id, name, level=60, react=2, cls="normal"):
    lua.execute(f"""AGPS_UNITS["{token}"] = {{ guid = "Creature-0-1-0-1-{id}-0000ABCD01", name = "{name}",
      level = {level}, react = {react}, cls = "{cls}" }}""")


def test_rares_bosses_and_the_like_get_their_own_line(game):
    lua, ns = game
    V = ns.Volunteers
    _on(ns)
    _unit(lua, "mouseover", 61, "Thuros Lightfingers", cls="rare")
    assert V.Note("mouseover")
    _unit(lua, "target", 448, "Hogger", level=-1, cls="elite")
    lua.execute("AGPS_T = (AGPS_T or 1000) + 6")
    assert V.Note("target")
    _unit(lua, "nameplate1", 210000, "Defias Thug")  # (an id we don't know: 1.4.7 skips a known one we don't ship)
    assert V.Note("nameplate1")
    rows = {str(r.kind): r for r in _rows(lua, ns, "notable")}
    assert set(rows) == {"rare", "boss"} and rows["rare"].id == 61 and rows["boss"].level == -1
    assert len(_rows(lua, ns, "records")) == 3  # (their NPC records as ever)
    # a rare seen again in the same cell: counted; elsewhere: another spot (its spawn points and path)
    lua.execute("AGPS_T = AGPS_T + 6")
    assert V.Note("mouseover")
    _at(lua, 2354.0, 293.0)
    lua.execute("AGPS_T = AGPS_T + 6")
    assert V.Note("mouseover")
    rares = [r for r in _rows(lua, ns, "notable") if str(r.kind) == "rare"]
    assert sorted(r.n for r in rares) == [1, 2]
    assert V.NotableKind("normal", 30, "Ironforge Guard", None, 5, False) == "guard"
    assert V.NotableKind("normal", 30, "Innkeeper Allison", "<Innkeeper>", 5, False) == "inn"
    assert V.NotableKind("elite", 30, "Ogre", None, 2, False) == "elite"
    assert V.NotableKind("elite", 30, "Ogre", None, 2, True) is None  # (an instance's elites: every one, no)
    # a kill: just that the boss is there
    assert V.NoteKill(1144, "Hogger") is not None
    assert any(str(r.kind) == "kill" and r.id == 1144 for r in _rows(lua, ns, "notable"))


def test_a_flight_master_keeps_its_node(game):
    lua, ns = game
    V = ns.Volunteers
    _on(ns)
    _unit(lua, "npc", 2389, "Zarise", react=5)
    lua.execute("C_TaxiMap = { GetAllTaxiNodes = function() return { { nodeID = 11, state = 0 }, { nodeID = 12, state = 1 } } end }")
    assert V.NoteTalking("flight", V.TaxiNodeHere()) is not None
    r, = _rows(lua, ns, "notable")
    assert str(r.kind) == "flight" and r.ex == 11 and r.prec == V.PRECISION["interact"]


# Links ---------------------------------------------------------------------------------------------------------------

def test_a_portal_taken_is_a_link_from_where_to_where(game):
    lua, ns = game
    V = ns.Volunteers
    _on(ns)
    _at(lua, -8990.0, 860.0, 0, t=100)
    assert V.LinkSample(100) is None
    assert _hover(lua, ns, "Portal to Darnassus")
    _at(lua, 9660.0, 2510.0, 1, t=104)
    link = V.LinkSample(104)
    assert link is not None and str(link.kind) == "portal" and str(link.name) == "Portal to Darnassus"
    assert link.c1 == 0 and link.c2 == 1 and link.x1 == -8990.0 and link.x2 == 9660.0
    # a hearthstone just cast: the player's own, no link (even with a portal hovered before)
    _at(lua, 9660.0, 2510.0, 1, t=200)
    V.LinkSample(200)
    assert _hover(lua, ns, "Portal to Darnassus") is not None
    lua.execute("IsSpellKnown = function() return false end; IsPlayerSpell = function() return false end")
    V.OnCast(8690)
    _at(lua, 2254.0, 293.0, 0, t=205)
    assert V.LinkSample(205) is None
    # a walk, a flight: no link
    _at(lua, 2260.0, 293.0, 0, t=300)
    V.LinkSample(300)
    _at(lua, 2270.0, 293.0, 0, t=301)
    assert V.LinkSample(301) is None
    assert len(_rows(lua, ns, "links")) == 1


def test_an_instance_door_is_a_link_but_not_the_dungeon_finder(game):
    lua, ns = game
    V = ns.Volunteers
    _on(ns)
    _at(lua, -11208.0, 1672.0, 0, t=100)
    V.LinkSample(100)
    lua.execute("""IsInInstance = function() return true, "party" end
      GetInstanceInfo = function() return "The Deadmines", "party", 1, "", 5, 0, false, 36, 0 end
      UnitPosition = function() return nil end""")
    lua.execute("AGPS_T = 110")
    link = V.LinkSample(110)
    assert link is not None and str(link.kind) == "instance" and str(link.name) == "The Deadmines"
    assert link.c2 == 36 and link.x2 is None and link.x1 == -11208.0
    lua.execute("IsPartyLFG = function() return true end")
    lua.execute("IsInInstance = function() return false, 'none' end; UnitPosition = function() return 1, 2, 0, 0 end")
    assert V.LinkSample(120) is None  # (out through the finder: no link)


# Route flips ---------------------------------------------------------------------------------------------------------

def _route(lua, pts, fz=None, cont=0):
    flat = ", ".join(f"{x}, {y}" for x, y in pts)
    zs = ", ".join(str(z) for z in (fz or [])) if fz else ""
    lua.execute(f"""AGPS_NS.Nav.route = {{ fullFirst = {{ cont = {cont}, pts = {{ {flat} }}, fz = {{ {zs} }} }},
      followIdx = 1 }}
      AGPS_NS.Nav.dest = {{ x = 2500, y = 293, cont = {cont}, z = 30, name = "Stop" }}""")


def _walk(lua, ns, x0, step, n, t0, y=293.0):
    got = None
    for i in range(n):
        _at(lua, x0 + step * i, y, 0, t=t0 + i)
        r = ns.Volunteers.FlipSample(t0 + i)
        got = got or r
    return got


def test_a_route_that_turns_back_on_a_player_following_it_is_a_flip(game):
    lua, ns = game
    V = ns.Volunteers
    _route(lua, [(2200, 293), (2500, 293)], [20, 30])
    assert _walk(lua, ns, 2200, 2.0, 6, 100) is None and lua.eval("AzerothGPS_Collected") is None  # (Neither)
    _on(ns)
    assert _walk(lua, ns, 2200, 2.0, 6, 200) is None  # (followed: no flip)
    # the route worked out again, its first leg back the way the player came (a wrong floor's guess), the player going on
    _route(lua, [(2214, 293), (2150, 293), (2140, 300)], [40, 41, 42])
    f = _walk(lua, ns, 2214, 2.0, 3, 206)
    assert f is not None and str(f.why) == "r" and str(f.t) == "f"
    assert f.zb == 20 + 10 * (2210 - 2200) / 300 or abs(f.zb - 20.3) < 0.2
    assert f.za == pytest.approx(40, abs=1) and f.dx == 2500 and f.dz == 30
    assert str(f.legs).count("/") == 2 and str(f.sub) == "Brill"
    # quiet for FLIP_QUIET, then the same spot again: one record, counted
    _route(lua, [(2200, 293), (2500, 293)], [20, 30])
    _walk(lua, ns, 2200, 2.0, 6, 300)
    _route(lua, [(2214, 293), (2150, 293)], [40, 41])
    _walk(lua, ns, 2214, 2.0, 3, 306)
    flips = _rows(lua, ns, "flips")
    assert len(flips) == 1 and flips[0].n == 2


def test_no_flip_standing_on_a_hairpin_near_the_stop_on_a_taxi_or_a_simulated_player(game):
    lua, ns = game
    _on(ns)
    # a hairpin: the way back is the route's own, later; the piece walked stays the nearest's earliest
    _route(lua, [(2200, 293), (2230, 293), (2230, 294.5), (2100, 294.5)], [20, 21, 21, 22])
    assert _walk(lua, ns, 2200, 2.0, 12, 100) is None
    # standing still: no flip
    _route(lua, [(2200, 293), (2500, 293)])
    _walk(lua, ns, 2200, 2.0, 5, 200)
    _route(lua, [(2208, 293), (2150, 293)])
    assert _walk(lua, ns, 2208, 0.0, 4, 205) is None
    # near the stop: walking past it turns the arrow round
    lua.execute("AGPS_NS.Nav.dest.x = 2215")
    _route(lua, [(2200, 293), (2500, 293)])
    lua.execute("AGPS_NS.Nav.dest.x = 2215")
    _walk(lua, ns, 2200, 2.0, 5, 300)
    _route(lua, [(2210, 293), (2150, 293)])
    lua.execute("AGPS_NS.Nav.dest.x = 2215")
    assert _walk(lua, ns, 2210, 2.0, 3, 305) is None
    # on a taxi
    lua.execute("UnitOnTaxi = function() return true end")
    _route(lua, [(2200, 293), (2500, 293)])
    _walk(lua, ns, 2200, 2.0, 5, 400)
    _route(lua, [(2210, 293), (2150, 293)])
    assert _walk(lua, ns, 2210, 2.0, 3, 405) is None
    lua.execute("UnitOnTaxi = function() return false end")
    assert _rows(lua, ns, "flips") == []
    assert ns.Volunteers.AngleOff(0, 3.14159) == pytest.approx(180, abs=0.1)


# Packed, handed on, read back ------------------------------------------------------------------------------------------

def test_typed_records_pack_hand_off_and_read_back(game):
    lua, ns = game
    V = ns.Volunteers
    _on(ns)
    _hover(lua, ns, "Anvil")
    _unit(lua, "mouseover", 61, "Thuros Lightfingers", cls="rare")
    V.Note("mouseover")
    V.MergeTyped(lua.table_from({"t": "f", "cont": 0, "x": 2210.0, "y": 293.0, "zb": 20.3, "za": 40.0, "why": "r",
                                 "first": 1, "last": 2, "n": 1, "legs": "1:2:3/4:5:", "sub": "Brill"}))
    V.MergeTyped(lua.table_from({"t": "l", "kind": "portal", "c1": 0, "x1": -8990.0, "y1": 860.0, "c2": 1,
                                 "first": 1, "last": 1, "n": 1, "name": "Portal to Darnassus"}))
    text = str(V.ExportText())
    head, body = VO.split_header(text)
    assert head["format"] == 3  # (1.4.8: "AGPSC3 <addon version> <locale>")
    items = body.split(";")
    assert sorted(i[:2] for i in items if i.startswith("!")) == ["!f", "!i", "!l", "!n", "!o", "!u"]  # (the NPC's: "n"; its info "i", 1.4.8)
    back = V.Unpack(body)
    assert sorted(str(r.t) for r in back.values()) == ["f", "i", "l", "n", "o", "u"]
    # an older reader leaves them all out; ours reads them field by field
    assert VO.unpack(body) == []
    typed = VO.unpack_typed_all(body)
    assert len(typed["n"]) == 1 and typed["n"][0]["id"] == 61 and len(VO.sightings(body)) == 1
    assert typed["o"][0]["kind"] == "anvil" and typed["u"][0]["kind"] == "rare" and typed["l"][0]["x2"] is None
    assert typed["f"][0]["zb"] == pytest.approx(20.3) and typed["f"][0]["legs"] == "1:2:3/4:5:"
    assert VO.unpack_typed("!o,anvil,,0,,,,999,,1,1,1,Anvil,") is None  # (precision out of range)
    assert VO.unpack_typed("!o,Anvil!,,0,,,,9,,1,1,1,Anvil,") is None
    assert VO.unpack_typed("!f,0,1,2,,,,,,,,,r,1,1,1,,,Bob") is None  # (never a name for a tag)
    # a Scanner hands them all on; a Collector keeps them tagged and answers; marked handed on then
    lua.execute("""AGPS_SENT = {}
      AGPS_NS.Import.io.send = function(prefix, msg, channel, target) AGPS_SENT[#AGPS_SENT + 1] = msg return 0 end
      C_Timer.After = function(_, fn) fn() end -- (1.4.7: a batch's chunks after its first a moment later; at once here)""")
    batch = V.HandOff("Col-Realm")
    msgs = [str(m) for m in lua.eval("AGPS_SENT").values()]
    saved = lua.eval("AzerothGPS_Collected")
    lua.execute("AzerothGPS_Collected = nil")
    _on(ns, "collector")
    for m in msgs:
        V.OnMessage("AGPSv1", m, "WHISPER", "Scan-Realm")
    got = lua.eval("AzerothGPS_Collected")
    assert len(list(got.objects.keys())) == 1 and len(list(got.flips.keys())) == 1 and len(list(got.links.keys())) == 1
    o = list(got.objects.values())[0]
    assert len(list(o.tags.values())) == 1 and "Scan" not in str(o.tags[1])
    lua.globals().AzerothGPS_Collected = saved
    _on(ns, "scanner")
    V.OnMessage("AGPSv1", "A\t" + str(batch), "WHISPER", "Col-Realm")
    assert all(r.sent for r in _rows(lua, ns, "objects") + _rows(lua, ns, "flips") + _rows(lua, ns, "notable"))
    assert V.Counts()[0] == 6  # (1.4.8: the NPC's info "i" counted too)


def test_the_import_lists_floor_issues_by_place_and_accepts_objects_on_three_reporters(game, tmp_path):
    lua, ns = game
    V = ns.Volunteers

    def pack(recs):
        return str(V.Pack(lua.table_from([lua.table_from(r) for r in recs])))
    obj = {"t": "o", "kind": "anvil", "cont": 0, "x": 100.0, "y": 200.0, "z": 50.0, "prec": 10, "first": 1, "last": 2,
           "n": 1, "name": "Anvil"}
    flip = {"t": "f", "cont": 0, "x": 2210.0, "y": 293.0, "map": 1420, "zb": 20.0, "za": 40.0, "why": "r",
            "first": 1, "last": 2, "n": 2, "sub": "Brill"}
    for i, extra in enumerate(([], [], [])):
        (tmp_path / f"s{i}.json").write_text(json.dumps({"meta": {"install": f"{i:016x}"},
                                                         "data": "AGPSC2\n" + pack([obj, dict(flip, x=2210.0 + i)])}))
    (tmp_path / "scout.txt").write_text("AGPSC2\n" + pack([dict(flip, x=-50.0, y=-50.0, sub="Elsewhere")]))
    files = [str(p) for p in sorted(tmp_path.glob("s*"))]
    report = VO.run(files, None, log=lambda *_: None)
    o, = report["objects"]
    assert o["accepted"] and o["reporters"] == 3 and o["kind"] == "anvil"
    issues = report["possible_floor_issues"]
    assert [(f["sub"], f["reporters"], f["seen"]) for f in issues] == [("Brill", 3, 6), ("Elsewhere", 1, 2)]
    assert issues[0]["floors"] == [(20.0, 40.0)] and issues[0]["rebuilt"] == 3 and not issues[0]["accepted"]


def test_an_older_builds_mailbox_waits_till_noted_again(game):
    # (the 1.4.6 test build kept a mailbox with no precision or name: never sent half, filled in when seen again)
    lua, ns = game
    V = ns.Volunteers
    _on(ns)
    key = V.KeyOf("o", lua.table_from({"kind": "mailbox", "cont": 0, "x": 2254.0, "y": 293.0}))
    V.Store().objects = lua.table_from({key: lua.table_from({"kind": "mailbox", "cont": 0, "x": 2254.0, "y": 293.0,
                                                              "first": 1, "last": 1, "n": 1})})
    assert "!o" not in str(V.ExportText()) and V.HandOff("Col-Realm") is None
    assert V.NoteObject("mailbox") is not None
    o, = _rows(lua, ns, "objects")
    assert o.n == 2 and str(o.name) == "Mailbox" and o.prec == V.OBJECT_PREC["used"]
    assert "!o,mailbox," in str(V.ExportText())
