"""Nearest by travel time (1.4.10, Track C item 7, approved by Kooki3z: "Nearby services by real travel time";
NearTravel.lua). Search Places and Quick Find ranked what's on the player's land by straight-line yards: the innkeeper
over the mountains came before one a shorter trip off. Now the cheap estimate (the yards) orders everything, the first
few are worked out in the background (the planner's way there: flights, boats, the tram, zones too high; its walks along
the world grid's sketch, not in a capital), and the list is put in order again; Quick Find waits for its nearest to be
worked out and takes the quickest. A better trainer (a higher rank) or a vendor that also repairs close by is hinted
at. Through the whole addon (gameharness), in the GPS window and the game's world map."""

import pytest

pytest.importorskip("lupa.lua51")

from test_hud_on_top import _open_world_map, game, wm  # noqa: E402,F401

# (the north edge of the Swamp of Sorrows: Lakeshire's inn is nearer in a straight line, over the mountains; Darkshire's
# is the quicker trip. Found by sweeping spots for a straight-line nearest that isn't the quickest)
SWAMP = (-10800.0, -3000.0, 0)
TRADE = (-8830.0, 630.0, 0)  # (Stormwind's Trade District)
DWARVEN = (-8428.0, 604.0, 0)  # (Stormwind's Dwarven District, by Dane Lindgren, Journeyman Blacksmith)
GOLDSHIRE_SUPPLIES = (-9494.0, 84.0, 0)  # (by Tharynn Bouden, Trade Supplies: sells, doesn't repair)


@pytest.fixture
def at(game):
    lua, ns = game
    cdb = ns.CharDB()
    was = (ns.db.npcs, ns.db.pins, cdb.faction)
    ns.db.npcs, ns.db.pins = lua.eval("{}"), lua.eval("{}")
    cdb.faction = "Alliance"
    lua.execute("AGPS_NT_POS = AGPS_POS AGPS_PRINTED = {}")
    lua.execute("""
      AGPS_NT_PRINT = AGPS_NS.Print
      AGPS_NS.Print = function(msg) AGPS_PRINTED[#AGPS_PRINTED + 1] = tostring(msg) end
    """)
    ns.NearTravel.Forget()
    ns.Nav.Clear()

    def put(spot):
        lua.execute(f"AGPS_POS = {{ {spot[0]}, {spot[1]}, {spot[2]} }}")
        return lua, ns
    yield put
    lua.execute("AGPS_POS = AGPS_NT_POS AGPS_NS.Print = AGPS_NT_PRINT")
    ns.Router.SYNC_WALKS = True
    ns.NearTravel.Forget()
    ns.Nav.Clear()
    ns.db.npcs, ns.db.pins, cdb.faction = was


def _printed(lua):
    return list(lua.eval("AGPS_PRINTED").values())


def _list(t):
    return [t[i] for i in range(1, len(t) + 1)]


def _stop(ns):
    """The stop picked (confirmed first, as the map does after its moment of quiet), or None."""
    if ns.GPS.PendingStop(1):
        ns.GPS.ConfirmRoute()
    return str(ns.Nav.stops[1].name) if ns.Nav.stops[1] else None


def _innkeeper(ns):
    for e in _list(ns.GPS.QuickFindEntries()):
        if str(e.kind) == "innkeeper":
            return e
    raise AssertionError("no Innkeeper in Quick Find")


def test_the_straight_line_nearest_is_the_cheap_estimate_before_anything_is_worked_out(at):
    lua, ns = at(SWAMP)
    c = _list(ns.GPS.QuickFindCandidates("innkeeper"))
    yds = [e.yd for e in c]
    assert yds == sorted(yds)
    assert str(c[0].name) == "Innkeeper Brianna"  # (Lakeshire's, over the mountains)
    assert ns.NearTravel.Secs(c[0]) is None


@pytest.mark.parametrize("how", ["flyout", "button", "searches-row"])
def test_quick_find_takes_the_quickest_innkeeper_not_the_straight_line_nearest(at, how):
    lua, ns = at(SWAMP)
    G, NT = ns.GPS, ns.NearTravel
    e = _innkeeper(ns)
    if how == "flyout":
        got = G.QuickFindClick(e)
    elif how == "button":  # (the controller's A presses the same button: Pad.lua clicks it)
        G.SetQuickFindOpen(True)
        b = G.quickFindButtons[e.kind]
        b._scripts.OnClick(b, "LeftButton")
        got = None
    else:
        got = ns.Searches.Run(e.row)
    assert _stop(ns) == "Innkeeper Trelayne"  # (Darkshire's)
    if got is not None:
        assert str(got.name) == "Innkeeper Trelayne"
    by_name = {str(x.name): x for x in _list(G.QuickFindCandidates("innkeeper"))}
    brianna, trelayne = by_name["Innkeeper Brianna"], by_name["Innkeeper Trelayne"]
    assert brianna.yd < trelayne.yd  # (nearer in a straight line ...)
    assert NT.Secs(trelayne) + 60 < NT.Secs(brianna)  # (... a minute and more slower)


def test_the_search_lists_by_travel_time_and_shows_it_beside_the_yards(at):
    lua, ns = at(SWAMP)
    G, NT = ns.GPS, ns.NearTravel
    G.FillSearch("innkeeper")  # (the panel open with the word typed: its first rows worked out, put in order again)
    res = _list(G.SearchPlaces("innkeeper", 8))
    here = [e for e in res if e.yd is not None]
    assert str(here[0].name) == "Innkeeper Trelayne"
    keys = [NT.OrderYards(e, e.yd) for e in here]
    assert keys == sorted(keys)
    known = [e for e in here if e.secs is not None]
    assert len(known) >= 3
    for e in known:
        row = str(G.SearchRowText(e))
        assert str(ns.Nav.FormatDistance(e.yd)) in row and f"({ns.Nav.FormatTime(e.secs)})" in row
    G.searchPanel.Hide(G.searchPanel)


def test_in_a_city_the_nearest_stays_the_nearest(at):
    lua, ns = at(TRADE)
    G = ns.GPS
    G.QuickFindClick(lua.eval("{ kind = 'repair', label = 'Repair' }"))
    assert _stop(ns) in ("Marda Weller", "Gunther Weller")  # (the Trade District's own, 14 yd)
    c = _list(G.QuickFindCandidates("repair"))
    # (Old Town's, 200 yd: worked out without the world grid's sketch, which went round the canals: about a walk)
    for e in c:
        s = ns.NearTravel.Secs(e)
        if s is not None and e.yd < 250:
            assert s < e.yd * ns.Nav.WALK_FACTOR / 5 + 5, (str(e.name), e.yd, s)


def test_the_tram_counts(at):
    lua, ns = at(TRADE)
    NT = ns.NearTravel
    c = _list(ns.GPS.QuickFindCandidates("innkeeper"))
    NT.Refine(lua.table_from(c), None, 12)
    by_name = {str(x.name): x for x in c}
    fire = by_name["Innkeeper Firebrew"]  # (Ironforge's, 4.2k yd away: by the Deeprun Tram)
    secs = NT.Secs(fire)
    assert secs is not None and secs < fire.yd * ns.Nav.WALK_FACTOR / 7 * 0.6, secs


def test_the_work_is_done_in_the_background_never_in_the_frame(at):
    lua, ns = at(SWAMP)
    G, R, NT = ns.GPS, ns.Router, ns.NearTravel
    R.SYNC_WALKS = False
    lua.execute("AGPS_AFTER = {} C_Timer.After = function(s, fn) AGPS_AFTER[#AGPS_AFTER + 1] = fn end")
    got = G.QuickFindClick(_innkeeper(ns))
    assert got is None and _stop(ns) is None  # (nothing picked in the click's frame)
    assert R.Queued("neartravel")
    assert NT.Secs(_list(G.QuickFindCandidates("innkeeper"))[0]) is None
    pump = lua.eval("function(R) local n = 0 while R.HasWork() and n < 100000 do n = n + 1 "
                    "R.Pump(math.huge, function() return 0 end) end return n end")
    pump(R)
    assert _stop(ns) == "Innkeeper Trelayne"
    # (the wait's timer, run later, picks nothing again)
    for f in _list(lua.eval("AGPS_AFTER")):
        f()
    assert ns.Nav.stops[2] is None and not ns.GPS.PendingStop(1)


def test_quick_find_gives_up_waiting_and_takes_the_nearest_known(at):
    lua, ns = at(SWAMP)
    G, R = ns.GPS, ns.Router
    R.SYNC_WALKS = False
    lua.execute("AGPS_AFTER = {} C_Timer.After = function(s, fn) AGPS_AFTER[#AGPS_AFTER + 1] = fn end")
    G.QuickFindClick(_innkeeper(ns))
    assert _stop(ns) is None
    for f in _list(lua.eval("AGPS_AFTER")):  # (WAIT_SECS later, nothing worked out yet: by the yards, as before)
        f()
    assert _stop(ns) == "Innkeeper Brianna"


def test_a_higher_rank_trainer_close_by_is_hinted_at(at):
    lua, ns = at(DWARVEN)
    G, NT = ns.GPS, ns.NearTravel
    res = _list(G.SearchPlaces("blacksmithing trainer", 8))
    NT.Refine(lua.table_from(res), None, 8)
    res = _list(G.SearchPlaces("blacksmithing trainer", 8))
    dane = [e for e in res if str(e.name) == "Dane Lindgren"][0]
    better, extra, why = NT.Better(dane, lua.table_from(res))
    assert str(better.name) == "Therum Deepforge" and str(why) == "rank" and extra < 10
    text = str(NT.HintText(better, extra, why))
    assert "Therum Deepforge" in text and "higher ranks" in text
    # (the higher one has none better; the hint rides in the row's tooltip and is said when the row is picked)
    therum = [e for e in res if str(e.name) == "Therum Deepforge"][0]
    assert NT.Better(therum, lua.table_from(res)) is None


def test_a_vendor_that_also_repairs_close_by_is_hinted_at_by_quick_find(at):
    lua, ns = at(GOLDSHIRE_SUPPLIES)
    G = ns.GPS
    # (volunteers found Nordun Steadysight, a traveling salesman who repairs, a few yards off: he'd be the nearest
    # vendor and need no hint, so this test leaves him out)
    lua.execute("""
      AGPS_NT_PACKED = AGPS_NS.NpcsPacked
      AGPS_NS.NpcsPacked = tostring(AGPS_NT_PACKED):gsub("268238|Nordun Steadysight|[^\\n]*\\n?", "")
      AGPS_NS.NearTravel.Forget()
    """)
    try:
        G.QuickFindClick(lua.eval("{ kind = 'vendor', label = 'Vendor' }"))
        assert _stop(ns) == "Tharynn Bouden"
        _repair_hint_checks(at, lua, ns, G)
    finally:
        lua.execute("AGPS_NS.NpcsPacked = AGPS_NT_PACKED AGPS_NS.NearTravel.Forget()")


def _repair_hint_checks(at, lua, ns, G):
    said = [m for m in _printed(lua) if "also repairs" in m]
    assert len(said) == 1, _printed(lua)
    # (none for a repair vendor picked)
    lua.execute("AGPS_PRINTED = {}")
    ns.Nav.Clear()
    at(TRADE)
    G.QuickFindClick(lua.eval("{ kind = 'repair', label = 'Repair' }"))
    assert not [m for m in _printed(lua) if m.startswith("Tip:")]


def test_the_search_row_picked_says_the_hint(at):
    lua, ns = at(DWARVEN)
    G = ns.GPS
    G.FillSearch("blacksmithing trainer")
    p = G.searchPanel
    same = lua.eval("rawequal")
    rows = sorted([k for k in lua.eval("AGPS_WIDGETS").values() if same(k._parent, p) and k.index is not None
                   and k._shown], key=lambda r: r.index)
    dane = [r for r in rows if str(r.entry.name) == "Dane Lindgren"]
    assert dane and dane[0].entry.better
    dane[0]._scripts.OnClick(dane[0], "LeftButton")
    assert _stop(ns) == "Dane Lindgren"
    assert [m for m in _printed(lua) if "Therum Deepforge" in m and "higher ranks" in m]


def test_in_the_world_map_too(at, wm):  # noqa: F811
    lua, ns = at(SWAMP)
    _open_world_map(lua, ns)
    assert ns.GPS.WorldMapHosted()
    ns.GPS.QuickFindClick(_innkeeper(ns))
    assert _stop(ns) == "Innkeeper Trelayne"
