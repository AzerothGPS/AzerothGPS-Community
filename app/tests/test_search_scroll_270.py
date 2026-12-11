"""Search Places' list scrolls on past the rows shown (1.4.11 item 270, Kooki3z 2026-12-10: "use the arrow key (or
controller) to continue down the list here and not be limited to just these closest results"). The window keeps its
8 rows; Down past the last one scrolls on to the further matches, nearest first, Up goes back, the mouse wheel scrolls
too, and an "N of M" under the rows says where the list is. More results are asked for only as the list nears the
end of those found (twice as many each time), and the big sorts that takes pause by the clock in the background."""

import pytest

N = 30  # matches in all, in the stand-in search


@pytest.fixture(scope="module")
def game():
    pytest.importorskip("lupa.lua51")
    from azerothgps.gameharness import start
    lua, ns = start()
    ns.Nav.FUN = False
    lua.execute("AGPS_T = AGPS_T + 1")
    ns.GPS.Update()
    return lua, ns


@pytest.fixture()
def search(game):
    """The search panel open on "po" with N matches; each search's `max` recorded, picks recorded instead of made."""
    lua, ns = game
    G = ns.GPS
    lua.execute("""
      local G = AGPS_NS.GPS
      AGPS_SCROLL_REAL = { G.SearchPlaces, G.AddStopAt }
      AGPS_ALL = {}
      for i = 1, %d do
        AGPS_ALL[i] = { name = "Portal " .. i, sub = "Place", x = i * 10.0, y = 0.0, cont = 1, yd = i * 10 }
      end
      AGPS_ASKED, AGPS_PICKED = {}, {}
      G.SearchPlaces = function(text, max)
        if #(text or "") < 2 then return {} end
        AGPS_ASKED[#AGPS_ASKED + 1] = max
        local out = {}
        for i = 1, math.min(max, #AGPS_ALL) do out[i] = AGPS_ALL[i] end
        G.searchTotal = #AGPS_ALL
        return out
      end
      G.AddStopAt = function(x, y, name) AGPS_PICKED[#AGPS_PICKED + 1] = name return true end
    """ % N)
    panel = G.searchPanel
    G.FocusSearch()
    type_text(panel.box, "po")
    try:
        yield lua, ns, panel
    finally:
        lua.execute("""
          local G = AGPS_NS.GPS
          G.SearchPlaces, G.AddStopAt = unpack(AGPS_SCROLL_REAL)
        """)
        panel.Hide(panel)


def type_text(box, text):
    box._text = text
    box._scripts.OnTextChanged(box)


def arrow(box, key, times=1):
    for _ in range(times):
        box._scripts.OnArrowPressed(box, key)


def rows(lua, panel):
    same = lua.eval("rawequal")
    out = [w for w in lua.eval("AGPS_WIDGETS").values() if same(w._parent, panel) and w.index is not None]
    return sorted(out, key=lambda r: r.index)


def shown(lua, panel):
    """The names on the rows shown, top to bottom."""
    return [str(r.entry.name) for r in rows(lua, panel) if r._shown]


def lit(lua, panel):
    return [str(r.entry.name) for r in rows(lua, panel) if r._shown and r.hl._shown]


def asked(lua):
    return [int(v) for v in lua.eval("AGPS_ASKED").values()]


def hint(panel):
    return str(panel.more._text) if panel.more._shown else None


def test_eight_rows_shown_of_more_found_with_an_n_of_m(search):
    lua, ns, panel = search
    G = ns.GPS
    assert G.SEARCH_ROWS == 8
    assert asked(lua)[-1] == G.SEARCH_FIRST  # (a window and a half's worth found at first, not all of them)
    assert shown(lua, panel) == [f"Portal {i}" for i in range(1, 9)]
    assert G.SearchCount() == G.SEARCH_FIRST
    assert hint(panel) == "1-8 of 30"


def test_down_past_the_last_row_scrolls_on_and_up_goes_back(search):
    lua, ns, panel = search
    box = panel.box
    h = panel.GetHeight(panel)
    arrow(box, "DOWN", 8)
    assert panel.sel == 8 and panel.off == 0 and lit(lua, panel) == ["Portal 8"]
    arrow(box, "DOWN")  # (past the last row: on to the 9th, the list one row down)
    assert panel.sel == 9 and panel.off == 1
    assert shown(lua, panel) == [f"Portal {i}" for i in range(2, 10)] and lit(lua, panel) == ["Portal 9"]
    assert hint(panel) == "9 of 30"
    # (within a window's rows of the end of those found: more asked for, twice as many)
    assert asked(lua)[-1] == 2 * ns.GPS.SEARCH_FIRST
    arrow(box, "DOWN", 40)  # (on to the very last match, and it stops there)
    assert panel.sel == N and lit(lua, panel) == [f"Portal {N}"]
    assert shown(lua, panel) == [f"Portal {i}" for i in range(N - 7, N + 1)]
    assert hint(panel) == f"{N} of {N}"
    assert panel.GetHeight(panel) == h  # (the window keeps its size)
    arrow(box, "UP", 8)
    assert panel.sel == N - 8 and panel.off == N - 9 and lit(lua, panel) == [f"Portal {N - 8}"]
    arrow(box, "UP", 40)
    assert panel.sel == 1 and panel.off == 0 and shown(lua, panel)[0] == "Portal 1"


def test_enter_and_a_click_take_the_scrolled_row(search):
    lua, ns, panel = search
    box = panel.box
    arrow(box, "DOWN", 12)
    box._scripts.OnEnterPressed(box)
    assert [str(v) for v in lua.eval("AGPS_PICKED").values()] == ["Portal 12"]
    ns.GPS.FocusSearch()
    type_text(box, "po")
    assert panel.off == 0 and panel.sel is None  # (a new text: back at the top)
    arrow(box, "DOWN", 10)
    r = rows(lua, panel)[0]  # (the top row, scrolled: the 3rd)
    r._scripts.OnEnter(r)
    assert panel.sel == 3
    r._scripts.OnClick(r, "LeftButton")
    assert [str(v) for v in lua.eval("AGPS_PICKED").values()] == ["Portal 12", "Portal 3"]


def test_the_mouse_wheel_scrolls_the_list(search):
    lua, ns, panel = search
    wheel = panel._scripts.OnMouseWheel
    assert wheel is not None
    wheel(panel, -1)
    assert panel.off == 1 and shown(lua, panel)[0] == "Portal 2" and hint(panel) == "2-9 of 30"
    for _ in range(40):
        wheel(panel, -1)
    assert shown(lua, panel)[-1] == f"Portal {N}"  # (more found as it neared the end)
    for _ in range(40):
        wheel(panel, 1)
    assert panel.off == 0 and shown(lua, panel)[0] == "Portal 1"
    arrow(panel.box, "DOWN")  # (nothing highlighted: the first row shown)
    assert panel.sel == 1
    for _ in range(12):  # (the highlighted one wheeled out of sight: Enter still takes it)
        wheel(panel, -1)
    assert panel.off == 12
    panel.box._scripts.OnEnterPressed(panel.box)
    assert [str(v) for v in lua.eval("AGPS_PICKED").values()] == ["Portal 1"]


def test_down_on_the_last_found_waits_for_the_next_ones(search):
    lua, ns, panel = search
    G = ns.GPS
    G.SetSearchHighlight(G.SEARCH_FIRST, True)  # (on the last one found, more not asked for yet)
    assert G.SearchCount() == G.SEARCH_FIRST
    arrow(panel.box, "DOWN")
    assert G.SearchCount() == N and panel.sel == G.SEARCH_FIRST + 1


def test_few_matches_no_hint_and_the_old_ends(search):
    lua, ns, panel = search
    lua.execute("for i = 6, #AGPS_ALL do AGPS_ALL[i] = nil end")
    type_text(panel.box, "por")
    assert hint(panel) is None and len(shown(lua, panel)) == 5
    arrow(panel.box, "DOWN", 9)
    assert panel.sel == 5 and asked(lua)[-1] == ns.GPS.SEARCH_FIRST  # (no more asked for: all were found)


def test_the_real_search_says_how_many_match(game):
    lua, ns = game
    G = ns.GPS
    few = G.SearchPlaces("inn", 3)
    total = G.searchTotal
    more = G.SearchPlaces("inn", 40)
    n = len(list(more.values()))
    assert len(list(few.values())) == 3 and total >= n > 3
    # (the first ones the same when more are asked for: the list goes on, it doesn't change)
    assert [str(e.name) for e in list(more.values())[:3]] == [str(e.name) for e in few.values()]


def test_the_big_sort_matches_table_sort_and_pauses_in_a_job(game):
    lua, ns = game
    ok = lua.execute("""
      local G = AGPS_NS.GPS
      local t, u = {}, {}
      for i = 1, 500 do t[i] = (i * 7919) % 1009 u[i] = t[i] end
      G.SortBreathing(t, function(a, b) return a < b end)
      table.sort(u)
      for i = 1, 500 do if t[i] ~= u[i] then return false end end
      local top = G.TopN(u, 100, function(a, b) return a > b end)
      if #top ~= 100 or top[1] ~= u[500] or top[100] ~= u[401] then return false end
      -- (in a background job with its slice used up: it pauses, then finishes)
      local R = AGPS_NS.Router
      local was = R.SliceOver
      R.SliceOver = function() return true end
      local co = coroutine.create(function() return G.SortBreathing(t, function(a, b) return a > b end) end)
      local yields = 0
      while true do
        local fine = coroutine.resume(co)
        if not fine then R.SliceOver = was return "err" end
        if coroutine.status(co) == "dead" then break end
        yields = yields + 1
      end
      R.SliceOver = was
      return yields > 10 and t[1] == u[500] and t[500] == u[1]
    """)
    assert ok is True, ok
