"""Data volunteers, the scanning (1.4.6, items 187/194; docs/volunteers.md, Volunteers.lua). Scanner by default since
Kooki3z 2026-12-02 (test_volunteer_default_146.py); these tests start from Neither: nothing listens, nothing is kept. A Scanner or Collector notes the NPCs it looks at (out of combat, never a player or a
pet, never a secret value): one record per NPC, 20 yd cell and level, its count and last time going up, the most
precise spot kept; at most MAX_RECORDS, the handed-on ones going first; Delete my data takes it all away."""

import pytest

pytest.importorskip("lupa.lua51")

GUID = "Creature-0-1-0-1-{id}-0000ABCD{n:02d}"


@pytest.fixture()
def game():
    from azerothgps.gameharness import start
    lua, ns = start()
    lua.execute("""
      AGPS_UNITS = {}
      local function u(t) return AGPS_UNITS[t] end
      UnitExists = function(t) return u(t) ~= nil end
      UnitGUID = function(t) return u(t) and u(t).guid end
      UnitName = function(t) return u(t) and u(t).name end
      UnitIsPlayer = function(t) return u(t) and u(t).player or false end
      UnitPlayerControlled = function(t) return u(t) and u(t).pet or false end
      UnitLevel = function(t) return u(t) and u(t).level end
      UnitReaction = function(t) return u(t) and u(t).react end
      UnitIsPVP = function(t) return false end
      UnitClassification = function(t) return "normal" end
      CheckInteractDistance = function(t, i) return u(t) and u(t).near and i >= u(t).near or false end
      AGPS_COMBAT = false
      InCombatLockdown = function() return AGPS_COMBAT end
      UnitAffectingCombat = function() return AGPS_COMBAT end
      AzerothGPS_Collected = nil
    """)
    ns.settings.gps.volunteerRole = "none"  # (each test picks its role; Neither to start)
    ns.Volunteers.Refresh()
    lua.execute("AzerothGPS_Collected = nil")
    yield lua, ns
    ns.settings.gps.volunteerRole = "none"
    ns.Volunteers.Refresh()


def _unit(lua, token, id, n=1, name="Kirin Tor Guard", level=60, react=4, near=None, player=False, pet=False):
    lua.execute(f"""AGPS_UNITS["{token}"] = {{ guid = "{GUID.format(id=id, n=n)}", name = "{name}", level = {level},
      react = {react}, near = {near or 'nil'}, player = {str(player).lower()}, pet = {str(pet).lower()} }}""")


def _recs(lua):
    t = lua.eval("AzerothGPS_Collected")
    return [] if t is None else [t.records[k] for k in t.records.keys()]


def _tick(lua, s=6):
    lua.execute(f"AGPS_T = (AGPS_T or 1000) + {s}")


def test_neither_nothing_listens_or_is_kept(game):
    lua, ns = game
    V = ns.Volunteers
    assert ns.settings.gps.volunteerRole == "none" and V.Role() == "none"
    _unit(lua, "mouseover", 31839)
    assert not V.Note("mouseover")
    assert lua.eval("AzerothGPS_Collected") is None


def test_a_scanner_notes_an_npc_once_per_cell_and_keeps_the_best_spot(game):
    lua, ns = game
    V = ns.Volunteers
    ns.settings.gps.volunteerRole = "scanner"
    V.Refresh()
    _unit(lua, "mouseover", 31839)
    assert V.Note("mouseover")
    r = _recs(lua)
    assert len(r) == 1 and r[0].id == 31839 and str(r[0].name) == "Kirin Tor Guard" and r[0].prec == V.PRECISION["plate"]
    assert not V.Note("mouseover")  # (the same NPC within THROTTLE seconds: not looked at again)
    _tick(lua)
    _unit(lua, "target", 31839, near=3)  # (now within interact range: the better spot kept)
    assert V.Note("target")
    r = _recs(lua)
    assert len(r) == 1 and r[0].n == 2 and r[0].prec == V.PRECISION["interact"]
    _tick(lua)
    _unit(lua, "npc", 31840, n=2, name="Archmage", react=5)
    assert V.Note("npc", True)
    assert len(_recs(lua)) == 2


def test_never_a_player_a_pet_in_combat_or_a_secret(game):
    lua, ns = game
    V = ns.Volunteers
    ns.settings.gps.volunteerRole = "collector"
    _unit(lua, "target", 1, player=True)
    assert not V.Note("target")
    _tick(lua)
    _unit(lua, "target", 2, n=2, pet=True)
    assert not V.Note("target")
    _tick(lua)
    _unit(lua, "target", 3, n=3)
    lua.execute("AGPS_COMBAT = true")
    try:
        assert not V.Note("target")
    finally:
        lua.execute("AGPS_COMBAT = false")
    lua.execute('AGPS_UNITS["target"].guid = "Player-1-0000ABCD"')
    _tick(lua)
    assert not V.Note("target")
    assert V.NpcId("GameObject-0-1-0-1-5000-0") is None and V.NpcId("Creature-0-1-0-1-5000-0") == 5000
    assert _recs(lua) == []


def test_capped_handed_on_first_and_delete_my_data(game):
    lua, ns = game
    V = ns.Volunteers
    ns.settings.gps.volunteerRole = "scanner"
    was = V.MAX_RECORDS
    V.MAX_RECORDS = 3
    try:
        recs = V.Store().records
        for k, (last, sent) in enumerate(((10, False), (20, True), (30, False), (40, False))):
            recs[f"k{k}"] = lua.table_from({"id": k, "last": last, "sent": sent or None})
        assert V.Trim(recs) == 1
        assert sorted(str(k) for k in recs.keys()) == ["k0", "k2", "k3"]  # (the handed-on one went first)
        assert V.Counts() == (3, 0)
        V.DeleteAll()
        assert lua.eval("AzerothGPS_Collected") is None and V.Counts() == (0, 0)
    finally:
        V.MAX_RECORDS = was


def test_the_npcs_own_fields_once_per_id_never_health(game):
    # (item 203 B: as much as the client shows: title, type, family, classification, faction group, sex, levels seen)
    lua, ns = game
    V = ns.Volunteers
    ns.settings.gps.volunteerRole = "scanner"
    lua.execute("""
      UnitCreatureType = function() return "Humanoid" end
      UnitCreatureFamily = function() return nil end
      UnitClassification = function() return "elite" end
      UnitFactionGroup = function() return "Alliance" end
      UnitSex = function() return 2 end
      UnitHealthMax = function() error("secret") end
      C_TooltipInfo = { GetUnit = function() return { lines = { { leftText = "Kirin Tor Guard" },
        { leftText = "<Kirin Tor>" } } } end }
    """)
    _unit(lua, "target", 31839, level=60)
    assert V.Note("target")
    _tick(lua)
    _unit(lua, "target", 31839, n=2, level=62)
    assert V.Note("target")
    n = V.Store().npcs[31839]
    assert str(n.title) == "<Kirin Tor>" and str(n.ctype) == "Humanoid" and str(n.cls) == "elite"
    assert str(n.fgroup) == "Alliance" and n.sex == 2 and n.lmin == 60 and n.lmax == 62
    assert n.health is None and n.family is None


def test_a_window_the_player_opened_its_wares_training_and_quests(game):
    lua, ns = game
    V = ns.Volunteers
    ns.settings.gps.volunteerRole = "collector"
    _unit(lua, "npc", 1257, name="Keldric Boucher", react=5)
    lua.execute("""
      GetMerchantNumItems = function() return 2 end
      GetMerchantItemID = function(i) return ({ 2901, 5956 })[i] end
      C_MerchantFrame = { GetItemInfo = function(i) return { price = ({ 81, 18 })[i], numAvailable = ({ -1, 3 })[i],
        hasExtendedCost = false } end }
      CanMerchantRepair = function() return true end
      GetQuestID = function() return 783 end
    """)
    assert V.NoteWindow("MERCHANT_SHOW") and V.NoteWindow("QUEST_DETAIL")
    n = V.Store().npcs[1257]
    sells = [(s.item, s.price, s.stock) for s in n.sells.values()]
    assert sells == [(2901, 81, None), (5956, 18, 3)] and n.repairs is True
    assert list(n.offers.values()) == [783]
    ns.settings.gps.volunteerRole = "none"
    assert not V.NoteWindow("MERCHANT_SHOW")  # (Neither: nothing)
    ns.settings.gps.volunteerRole = "scanner"
    assert V.NoteObject("mailbox") and len(list(V.Store().objects.keys())) == 1


def test_the_report_button_keeps_a_report_with_the_debug_text(game):
    # (item 200 B: volunteers only; the kind, a line, the debug text; at most REPORTS_MAX kept)
    lua, ns = game
    V = ns.Volunteers
    assert V.OpenReport()  # (1.4.10: Neither may report too, test_report_everyone_1410.py)
    ns.settings.gps.volunteerRole = "scanner"
    assert V.OpenReport()
    assert V.AddReport("route", "Went through|the wall\nhere", "DEBUG")
    assert not V.AddReport("spam", "x", "d")
    r = V.Store().reports[1]
    assert str(r.kind) == "route" and str(r.text) == "Went through the wall here" and str(r.debug) == "DEBUG"
    was = V.REPORTS_MAX
    V.REPORTS_MAX = 3
    try:
        for i in range(5):
            V.AddReport("other", str(i), "")
        assert [str(x.text) for x in V.Store().reports.values()] == ["2", "3", "4"]
    finally:
        V.REPORTS_MAX = was


def test_the_report_line_takes_the_controllers_keyboard(game):
    # (item 200 B: "the description uses the pop-up keyboard (auto-open)")
    lua, ns = game
    V, K = ns.Volunteers, ns.PadKeys
    ns.settings.gps.volunteerRole = "scanner"
    assert V.OpenReport()
    t = V.KeysTarget()
    assert t is not None and lua.eval("rawequal")(K.Target(), t)
    t.PadSetText("x" * 600)
    assert len(str(t.box.GetText(t.box))) == V.REPORT_LINE == 500
    assert str(V.panel.count._text) == "500/500" and not V.panel.hint._shown


def _portrait_template(lua):
    # (the client's PortraitFrameTemplate's parts, as test_map_redraw's ns.Window test gives them: the window's frame)
    lua.execute("""
      AGPS_REAL_CF = AGPS_REAL_CF or CreateFrame
      CreateFrame = function(kind, name, parent, template)
        local w = AGPS_REAL_CF(kind, name, parent, template)
        if template == "PortraitFrameTemplate" then
          w.NineSlice, w.Bg, w.PortraitContainer = AGPS_REAL_CF("Frame"), w:CreateTexture(), AGPS_REAL_CF("Frame")
          w.PortraitContainer.portrait = w:CreateTexture()
          w.TitleContainer = AGPS_REAL_CF("Frame")
          w.TitleContainer.TitleText = w:CreateFontString()
          w.CloseButton = AGPS_REAL_CF("Button")
          w.SetBorder = function(self, layout) self.agpsBorder = layout end
          w.SetTitle = function(self, text) self.TitleContainer.TitleText:SetText(text) end
        end
        return w
      end""")


def test_the_report_window_is_an_azerothgps_window_over_everything(game):
    # (Kooki3z 2026-12-02: "must use the AzerothGPS window theme" and always on top: it opened behind the map popped
    # out of the minimap) ns.Window's frame and small corner logo, the title; the setup's gold buttons (item 179) with
    # Title Case labels; at the strata over every AzerothGPS window, raised as it shows
    lua, ns = game
    V = ns.Volunteers
    ns.settings.gps.volunteerRole = "scanner"
    _portrait_template(lua)
    try:
        assert V.OpenReport()
    finally:
        lua.execute("CreateFrame = AGPS_REAL_CF")
    f = V.panel
    assert lua.eval("rawequal")(f, lua.eval("AzerothGPSReportPanel")) and f._shown
    c = f.chrome
    assert c is not None and c.agpsBorder == "ButtonFrameTemplateNoPortrait"
    assert c.TitleContainer.TitleText._text == "Report a Problem"
    assert f.logo is not None and f.logo.units == ns.POPUP_LOGO_UNITS
    assert f._strata == ns.POPUP_OVER_STRATA == V.REPORT_STRATA
    assert "AzerothGPSReportPanel" in list(lua.globals().UISpecialFrames.values())  # (Escape closes it)
    for b in (f.send, f.cancel, *f.kinds.values()):
        assert b.agpsGold and b.agpsBg is not None  # (the gold outline style)
    assert f.send.agpsPrimary and (str(f.send._text), str(f.cancel._text)) == ("Report", "Cancel")
    assert str(f.sentToggle._text) == "Show What's Sent"
    # a kind picked: its button lit, the others not
    f.kinds[1]._scripts.OnClick(f.kinds[1])
    assert f.kind == "route" and f.kinds[1].agpsSelected and not f.kinds[2].agpsSelected
    f.cancel._scripts.OnClick(f.cancel)
    assert not f._shown


def test_the_report_box_is_a_multi_line_box_with_a_hint_and_a_counter(game):
    # (Kooki3z 2026-12-02: "larger, like a real multi-line text field": several lines, scrolling, a border, a hint,
    # 500 characters and a counter)
    lua, ns = game
    V = ns.Volunteers
    ns.settings.gps.volunteerRole = "scanner"
    assert V.OpenReport()
    f = V.panel
    box = f.box
    assert box._kind == "EditBox" and box.GetMaxLetters(box) == V.REPORT_LINE == 500
    assert f.boxFrame._h >= 100 and lua.eval("rawequal")(f.boxFrame.scroll._child, box)  # (several lines, scrolling)
    assert f.boxFrame.SetBackdropBorderColor is not None
    assert f.hint._shown and str(f.hint._text) == "What happened? Where were you going?"
    assert str(f.count._text) == "0/500"
    box._text = "It went\nthrough the wall"
    box._scripts.OnTextChanged(box, True)
    assert not f.hint._shown and str(f.count._text) == "24/500"
    f.send._scripts.OnClick(f.send)
    r = V.Store().reports[1]
    assert str(r.kind) == "other" and str(r.text) == "It went through the wall" and str(r.debug) == str(f.debug)
    assert V.OpenReport() and str(f.box._text) == "" and f.hint._shown and f.kind is None  # (afresh each time)


def test_show_whats_sent_shows_exactly_the_captured_text(game):
    # (Kooki3z 2026-12-02: "make it obvious the debug info goes along": the line under the box, and Show What's Sent
    # opening a read-only box with exactly what goes)
    lua, ns = game
    V = ns.Volunteers
    ns.settings.gps.volunteerRole = "scanner"
    assert V.OpenReport()
    f = V.panel
    assert str(f.attached._text) == "Your position, route, settings and recent errors are attached."
    assert not f.sent._shown and f._h == V.REPORT_H
    f.sentToggle._scripts.OnClick(f.sentToggle)
    assert f.sent._shown and f._h > V.REPORT_H and str(f.sentToggle._text) == "Hide What's Sent"
    edit = f.sent.edit
    assert str(edit._text) == str(f.debug) and str(f.debug).startswith("AzerothGPS problem report")
    edit._text = "typed over"
    edit._scripts.OnTextChanged(edit, True)  # (read only: put back)
    assert str(edit._text) == str(f.debug)
    f.sentToggle._scripts.OnClick(f.sentToggle)
    assert not f.sent._shown and f._h == V.REPORT_H
    f.send._scripts.OnClick(f.send)
    assert str(V.Store().reports[1].debug) == str(f.debug)


def test_the_capture_has_what_a_wrong_route_needs_and_no_names(game):
    # (Kooki3z 2026-12-02: versions, the position with its map, zone, subzone and instance, the route with its stops,
    # legs and floor heights, why it was last worked out again, the settings, recent errors, the client build, the
    # guide; never names of other players or chat)
    lua, ns = game
    V, N = ns.Volunteers, ns.Nav
    lua.execute("""
      GetRealZoneText = function() return "Elwynn Forest" end
      GetSubZoneText = function() return "Goldshire" end
      IsInInstance = function() return false, "none" end
      AGPS_UNITS.party1 = { name = "Partyfriend", player = true }
      UnitName = function(t) if t == "player" then return "Mycharname" end return AGPS_UNITS[t] and AGPS_UNITS[t].name end
    """)
    try:
        N.SetStops(lua.eval("{ { x = -9460, y = 60, cont = 0, name = 'Partyfriend' }, { x = -9000, y = 300, cont = 0, z = 70, name = 'Brill' } }"), False, "red")
        N.NoteRebuild("a test reason")
        ns.db.errors = lua.eval("{ { what = 'tick', time = 1, err = 'Mycharname broke it', stack = 'a\\nb' } }")
        text = str(V.Capture())
    finally:
        N.Clear()
        ns.db.errors = lua.eval("{}")
    first = text.splitlines()[:2]
    assert first[0] == "AzerothGPS problem report" and "version=" in first[1] and "game=" in first[1]
    where = next(line for line in text.splitlines() if line.startswith("where: "))
    for k in ("cont=", "x=", "map=", "zone=Elwynn Forest", "subzone=Goldshire", "instance=", "floor=", "level="):
        assert k in where, k
    assert "guides: " in text and "route: " in text and "stops=2" in text
    assert "stop 2: Brill (0, -9000, 300) z=70" in text
    assert "worked out again" in text and "a test reason" in text
    assert "errors (1):" in text and "settings changed: " in text and "performance" in text
    assert "Partyfriend" not in text and "Mycharname" not in text and "<name> broke it" in text
    assert len(text) <= V.REPORT_DEBUG_MAX


def test_the_capture_is_cut_to_what_the_website_keeps(game):
    lua, ns = game
    V = ns.Volunteers
    ns.db.errors = lua.eval("{}")
    for i in range(400):
        ns.db.errors[i + 1] = lua.eval(f"{{ what = 'e{i}', time = {i}, err = '{'x' * 60}' }}")
    was = V.CAPTURE_ERRORS
    V.CAPTURE_ERRORS = 400
    try:
        text = str(V.Capture())
    finally:
        V.CAPTURE_ERRORS = was
        ns.db.errors = lua.eval("{}")
    assert len(text) <= V.REPORT_DEBUG_MAX and text.endswith("\n(cut)")


def test_names_take_unitnames_realm_and_guildinfos_extra_values(game):
    # (1.4.6, Kooki3z's What's Sent showed "Volunteers.lua:576: attempt to compare string with number": UnitName gives
    # the name AND the realm, and add(Safe(UnitName, u)) passed the realm on as `min`. The realm of a player from
    # another realm is a name never sent too.)
    lua, ns = game
    V = ns.Volunteers
    lua.execute("""
      AGPS_UNITS.party1 = { name = "Partyfriend", realm = "Otherrealm", player = true }
      AGPS_UNITS.target = { name = "Targetguy", realm = "Farrealm", player = true }
      UnitName = function(t)
        if t == "player" then return "Mycharname", "Homerealm" end
        local u = AGPS_UNITS[t]
        if u then return u.name, u.realm end
      end
      GetRealmName = function() return "Homerealm" end
      GetGuildInfo = function() return "My Guild", "Officer", 1, "Homerealm" end
    """)
    names = [str(n) for n in V.Names().values()]
    for n in ("Mycharname", "Partyfriend", "Otherrealm", "Targetguy", "Farrealm", "Homerealm", "My Guild"):
        assert n in names, n
    assert "Officer" not in names
    assert str(V.Scrub("Partyfriend-Otherrealm in My Guild")) == "<name>-<name> in <name>"
