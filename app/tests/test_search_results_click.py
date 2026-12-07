"""Search Places' results always take the click (a player on 1.4.8: "sometimes ... when I search for a person ... I
can't click on them to open and start the route ... the only thing that helps is refreshing the page", a /reload).

Something that lives until a /reload, sitting between the mouse and a result row. Found:
- The world map's level passes (G.SetLevelTree) set each row's level as a number of its own and put it back to that
  after; the panel, lifted each time it opens (ns.RaiseOver), then lay over the rows made before, its backdrop (which
  takes the mouse) taking their clicks for good. Same on the v1.4.8 tag. Now the rows (and their Pin buttons, the box)
  are placed over the panel by the panel (G.PlaceSearchLevels), left out of those passes.
- In the world map (whose canvas draws all by level, a strata meaning nothing) the panel opened at the level
  ns.RaiseOver gave it, under the map's icons, until the level pass a second later: lifted as it opens now.
- The Quest Route icons' full-screen click-catcher was shown before the icons were filled in: an error there left it
  out over everything (the search's rows too) with the icons' frame hidden, and G.CloseQuestWays returned early on that,
  so nothing shut it until a /reload.
- Opening the search left the other pop-outs where it opens (Quick Find's, the Quest Route icons and their catcher, a
  group's) out over it.
- A result with no spot errored halfway through its click.
And each time it opens the panel puts its own state right (G.HealSearchPanel): the panel, rows and Pins taking the mouse,
enabled, with their own clicks and levels. With the frames' levels and stratas as the game's (test_hud_on_top's model:
a frame's level from its parent's unless set, a strata passed down)."""

import pytest

from test_hud_on_top import _open_world_map, _world_map_pins, game, wm  # noqa: F401

ENTRIES = """
  return {
    { name = "Rekkul", sub = "Poison Vendor, Orgrimmar", x = 1800.0, y = -4400.0, cont = 1, npc = 1234 },
    { name = "Red Rocks", sub = "Place", x = -1000.0, y = 500.0, cont = 1 },
    { name = "Rebel Camp", sub = "Place", x = -11000.0, y = -500.0, cont = 0, yd = 11300 },
    { name = "Renzik", sub = "Stranglethorn Vale", x = -12000.0, y = 100.0, cont = 0, npc = 1235 },
    { name = "Rexxar", sub = "Wandering", npc = 1236 },
  }
"""


@pytest.fixture
def search(game):  # noqa: F811
    """Search Places with the entries above (as many as the text's letters less one); picks recorded, not made."""
    lua, ns = game
    lua.execute("""
      local G = AGPS_NS.GPS
      AGPS_SEARCH_REAL = { G.SearchPlaces, G.AddStopAt, IsShiftKeyDown, InCombatLockdown }
      AGPS_ENTRIES = (function() """ + ENTRIES + """ end)()
      AGPS_PICKED = {}
      G.SearchPlaces = function(text)
        local out = {}
        for i = 1, math.min(#(text or "") - 1, #AGPS_ENTRIES) do out[i] = AGPS_ENTRIES[i] end
        return out
      end
      G.AddStopAt = function(x, y, name) AGPS_PICKED[#AGPS_PICKED + 1] = name return true end
      IsShiftKeyDown = function() return false end
    """)
    try:
        yield lua, ns
    finally:
        lua.execute("""
          local G = AGPS_NS.GPS
          G.SearchPlaces, G.AddStopAt, IsShiftKeyDown, InCombatLockdown = unpack(AGPS_SEARCH_REAL)
        """)
        ns.inCombat = None
        p = ns.GPS.searchPanel
        p.Hide(p)
        if ns.GPS.quickFindOpen:
            ns.GPS.SetQuickFindOpen(False)
        ns.GPS.CloseQuestWays()


def _open(G):
    """The search opened by its button (the game runs OnShow as it shows; the stand-in doesn't)."""
    p = G.searchPanel
    if p._shown:
        p.Hide(p)
    G.searchButton._scripts.OnClick(G.searchButton, "LeftButton")
    assert p._shown
    p._scripts.OnShow(p)
    return p


def _type(p, text):
    p.box._text = text
    p.box._scripts.OnTextChanged(p.box)


def _rows(lua, p):
    same = lua.eval("rawequal")
    out = [k for k in lua.eval("AGPS_WIDGETS").values() if same(k._parent, p) and k.index is not None]
    return sorted(out, key=lambda r: r.index)


def _shown_rows(lua, p):
    return [r for r in _rows(lua, p) if r._shown]


def _order(lua, f, wm):
    return lua.globals().AGPS_ORDER(f, wm)


def _rows_over_the_panel(lua, p, wm=False):
    """Each result row shown, and its Pin button, over the panel (whose backdrop takes the mouse), the Pin over its row;
    the box over the panel too."""
    o = _order(lua, p, wm)
    bad = []
    for r in _shown_rows(lua, p):
        if _order(lua, r, wm) <= o:
            bad.append(f"row {r.index} at {_order(lua, r, wm)} under the panel at {o}")
        if _order(lua, r.pin, wm) <= _order(lua, r, wm):
            bad.append(f"row {r.index}'s Pin under its row")
    if _order(lua, p.box, wm) <= o:
        bad.append("the box under the panel")
    assert not bad, "; ".join(bad)


def _click(lua, r):
    r._scripts.OnClick(r, "LeftButton")
    return list(lua.eval("AGPS_PICKED").values())


def test_rows_stay_over_the_panel_through_the_world_map_and_back(search, wm):  # noqa: F811
    """Search in the GPS window, then in the world map (more letters typed, its level pass each second, shut and opened
    again), then back in the window: every row over the panel each time. (On v1.4.8 the second row ended under the
    panel back in the window, for good.)"""
    lua, ns = search
    G = ns.GPS
    p = _open(G)
    _type(p, "re")
    _rows_over_the_panel(lua, p)
    p.Hide(p)
    _open_world_map(lua, ns)
    _world_map_pins(lua, [2000, 2900])
    p = _open(G)
    _type(p, "reb")
    _rows_over_the_panel(lua, p, wm=True)
    for text in ("rebe", "rebel", "rebe"):
        lua.execute("AGPS_T = AGPS_T + 1.5")
        G.WorldMapTick()
        G.Update()
        _type(p, text)
        _rows_over_the_panel(lua, p, wm=True)
    p.Hide(p)
    p = _open(G)
    _type(p, "rebel")
    _rows_over_the_panel(lua, p, wm=True)
    lua.globals().ToggleWorldMap()  # (closed: the map back in its window)
    G.Update()
    assert not G.WorldMapHosted()
    p.Hide(p)
    p = _open(G)
    _type(p, "rebel")
    assert len(_shown_rows(lua, p)) == 4
    _rows_over_the_panel(lua, p)
    for r in _shown_rows(lua, p):
        assert lua.globals().AGPS_MOUSE_OF(r)
    assert _click(lua, _shown_rows(lua, p)[1]) == ["Red Rocks"]


def test_in_the_world_map_it_opens_over_the_maps_icons_at_once(search, wm):  # noqa: F811
    """Not at ns.RaiseOver's level until the world map's next level pass: in its canvas a strata means nothing."""
    lua, ns = search
    G = ns.GPS
    _open_world_map(lua, ns)
    pins = _world_map_pins(lua, [2000, 2900])
    p = _open(G)
    _type(p, "rebe")
    level = lua.globals().AGPS_LEVEL_OF
    top = max([level(pin) for pin in pins] + [level(G.hudLayer)])
    assert level(p) > top
    for r in _shown_rows(lua, p):
        assert level(r) > level(p)


def test_opening_it_puts_its_own_state_right(search):
    """Whatever left a row or the panel off the mouse (disabled, its mouse off, its click gone or another's, under the
    panel), the next time the search opens it's put right, as a /reload would."""
    lua, ns = search
    G = ns.GPS
    p = _open(G)
    _type(p, "rebel")
    rows = _shown_rows(lua, p)
    assert len(rows) == 4
    lua.eval("""function(p, rows)
      p:EnableMouse(false)
      rows[1]:Disable()
      rows[2]:EnableMouse(false)
      rows[3]:SetScript("OnClick", nil)
      rows[4]:SetScript("OnClick", function() end)
      rows[1]:SetFrameLevel(1)
      rows[2].pin:SetFrameLevel(1)
      p.box:SetFrameLevel(1)
    end""")(p, lua.table_from(rows))
    p.Hide(p)
    p = _open(G)
    _type(p, "rebel")
    assert p._mouse is True
    _rows_over_the_panel(lua, p)
    for r in _shown_rows(lua, p):
        assert r._enabled is not False and lua.globals().AGPS_MOUSE_OF(r)
        assert lua.globals().AGPS_MOUSE_OF(r.pin)
    picked = []
    for r in _shown_rows(lua, p):
        picked = _click(lua, r)
        p = _open(G)
        _type(p, "rebel")
    assert picked == ["Rekkul", "Red Rocks", "Rebel Camp", "Renzik"]


def test_more_letters_and_reopening_click_the_entry_shown(search):
    """Rows are reused: each click is the entry its row shows now, after more letters, fewer, and the panel shut and
    opened again."""
    lua, ns = search
    G = ns.GPS
    p = _open(G)
    _type(p, "rebel")
    _type(p, "re")
    rows = _shown_rows(lua, p)
    assert [str(r.entry.name) for r in rows] == ["Rekkul"]
    p.Hide(p)
    p = _open(G)
    _type(p, "reb")
    assert _click(lua, _shown_rows(lua, p)[1]) == ["Red Rocks"]
    p = _open(G)
    assert not _shown_rows(lua, p)  # (opened empty: no rows from the last search left out)


def test_a_result_with_no_spot_or_an_error_never_blocks_the_next_click(search):
    """A result with no spot is said so in chat (no error halfway through); an error in one click leaves nothing set:
    the next result clicked is a stop."""
    lua, ns = search
    G = ns.GPS
    p = _open(G)
    _type(p, "rebelxx")  # (all five: the last, Rexxar, wanders, no spot)
    rows = _shown_rows(lua, p)
    assert len(rows) == 5
    lua.execute("AGPS_PRINTED = {} AGPS_PRINT_REAL = AGPS_NS.Print AGPS_NS.Print = function(s) table.insert(AGPS_PRINTED, s) end")
    try:
        assert _click(lua, rows[4]) == []
        assert "no spot known" in " ".join(lua.eval("AGPS_PRINTED").values())
    finally:
        lua.execute("AGPS_NS.Print = AGPS_PRINT_REAL")
    lua.execute("""
      local G = AGPS_NS.GPS
      AGPS_ADD_REAL = G.AddStopAt
      G.AddStopAt = function() error("boom") end
    """)
    p = _open(G)
    _type(p, "rebel")
    ok = lua.eval("function(r) return (pcall(r._scripts.OnClick, r, 'LeftButton')) end")(_shown_rows(lua, p)[0])
    assert ok is False
    lua.execute("AGPS_NS.GPS.AddStopAt = AGPS_ADD_REAL")
    p = _open(G)
    _type(p, "rebel")
    assert _click(lua, _shown_rows(lua, p)[3]) == ["Renzik"]  # (another zone's NPC)


def test_in_combat_the_results_click_as_ever(search):
    lua, ns = search
    G = ns.GPS
    lua.execute("InCombatLockdown = function() return true end")
    ns.inCombat = True
    p = _open(G)
    _type(p, "rebe")
    _rows_over_the_panel(lua, p)
    assert _click(lua, _shown_rows(lua, p)[2]) == ["Rebel Camp"]


def test_opening_it_shuts_the_other_pop_outs_where_it_opens(search):
    """Quick Find's flyout and the Quest Route icons with their full-screen click-catcher (over everything: the rows
    too) shut as the search opens, whichever way it opens (its button, the Quick Search key, Quick Find's right-click);
    the Quest Route icons opening shut the search."""
    lua, ns = search
    G = ns.GPS
    qf = next(t.button for t in G.QUICK.values() if t.id == "quickFind")
    qf.Show(qf)
    for how in ("button", "key", "fill"):
        G.SetQuickFindOpen(True)
        assert G.quickFindOpen
        if how == "button":
            p = _open(G)
        else:
            if how == "key":
                G.FocusSearch()
            else:
                G.FillSearch("rebel")
            p = G.searchPanel
            assert p._shown
            p._scripts.OnShow(p)
        assert not G.quickFindOpen, how
        p.Hide(p)
    m = G.OpenQuestWays(G.questRouteButton)
    assert m is not None and m._shown and m.catch._shown
    p = _open(G)
    assert not m._shown and not m.catch._shown
    G.OpenQuestWays(G.questRouteButton)
    assert not p._shown  # (one pop-out at a time)
    G.CloseQuestWays()


def test_a_quest_route_catcher_left_out_by_an_error_is_shut(search):
    """An error as the Quest Route icons open (filling them in) left the full-screen catcher shown with the icons'
    frame hidden: nothing shut it and it took every click. Now the frame shows first, and shutting shuts a catcher left
    out anyway."""
    lua, ns = search
    G = ns.GPS
    lua.execute("AGPS_RQW = AGPS_NS.GPS.RefreshQuestWays AGPS_NS.GPS.RefreshQuestWays = function() error('boom') end")
    try:
        ok = lua.eval("function(G) return (pcall(G.OpenQuestWays, G.questRouteButton)) end")(G)
        assert ok is False
    finally:
        lua.execute("AGPS_NS.GPS.RefreshQuestWays = AGPS_RQW")
    m = G.questWays
    assert m._shown  # (so its clock and G.CloseQuestWays shut it)
    m.catch._scripts.OnClick(m.catch, "LeftButton")
    assert not m._shown and not m.catch._shown
    # (and one left out with the frame hidden, as v1.4.8 could: shut too)
    m.catch.Show(m.catch)
    G.CloseQuestWays()
    assert not m.catch._shown
    m.catch.Show(m.catch)
    _open(G)
    assert not m.catch._shown
