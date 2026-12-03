"""Options > Keys and buttons, "Where each one goes" (1.4.5, item 175, Kooki3z 2026-12-01, a screenshot: setting
Repair from Quick Find to "Menu, up" left an empty gap row after City Locations, the search's own row never drawn, and
the last row, Import and Share, over the Search buttons title and its text). The table has a row for every search on
the map, made as it gets there, and grows and shrinks with everything under it moved to fit, as on a fresh open."""

import pytest

pytest.importorskip("lupa.lua51")


@pytest.fixture(scope="module")
def game():
    from azerothgps.gameharness import start
    lua, ns = start()
    ns.Options.Show()
    return lua, ns


def _y(w):
    pt = w._pt
    return float(pt[5] if pt[5] is not None else pt[3])  # (TOPLEFT, frame, TOPLEFT, x, y or TOPLEFT, x, y)


SAME = None


def _same(lua, a, b):
    global SAME
    SAME = SAME or lua.eval("function(a, b) return a == b end")
    return SAME(a, b)


def _page_rows(lua, ns):
    O = ns.Options
    tbl = O.quickTable
    for p in O.search.pages.values():
        if p and p.rows and any(_same(lua, r.w, tbl) for r in p.rows.values()):
            return p
    raise AssertionError("no page holds the table")


def _check(lua, ns, want_id=None, want_place=None):
    O = ns.Options
    tbl = O.quickTable
    p = _page_rows(lua, ns)
    shown = []
    for k, row in lua.eval("function(t) local o = {} for _, c in ipairs({ t:GetChildren() }) do o[#o + 1] = c end return o end")(tbl).items():
        if row._shown and row.id is not None:
            shown.append(row)
    ys = sorted((_y(r) for r in shown), reverse=True)
    # (one under the other, 24 apart from the top: no gap, none on another)
    assert ys == [-(i * 24.0) for i in range(len(ys))], ys
    assert tbl.rowsShown == len(shown)
    # (the Search buttons title under the table's last row)
    head = next(r for r in p.rows.values() if r.header and str(r.w._text) == "Search buttons")
    bottom = _y(tbl) - len(shown) * 24
    assert _y(head.w) <= bottom - 10, (_y(head.w), bottom)
    if want_id:
        row = next((r for r in shown if str(r.id) == want_id), None)
        assert row is not None, want_id
        assert row.icon._shown is not False and str(row.label._text) and row.icon._tex is not None
        assert row.boxes[want_place]._checked
        return row
    return None


def test_a_search_moved_to_the_map_gets_its_row_and_the_page_moves_down(game):
    lua, ns = game
    O, S = ns.Options, ns.Searches
    r = S.List()[1]
    rid = str(r.id)
    qid = "cs:" + rid
    try:
        S.SetPlace(rid, "quickFind")
        O.Apply()
        n0 = O.quickTable.rowsShown
        _check(lua, ns)
        S.SetPlace(rid, "menuUp")
        O.Apply()
        assert O.quickTable.rowsShown == n0 + 1
        row = _check(lua, ns, qid, "menuUp")
        assert str(row.label._text) == str(S.Name(r))
        # (ticked there: moved like the other rows)
        box = row.boxes["menuRight"]
        box._scripts.OnClick(box)
        assert str(S.Place(S.Get(rid)[0])) == "menuRight"
        _check(lua, ns, qid, "menuRight")
        # back to Quick Find: its row gone, the page as before
        S.SetPlace(rid, "quickFind")
        O.Apply()
        assert O.quickTable.rowsShown == n0
        _check(lua, ns)
    finally:
        S.SetPlace(rid, "quickFind")
        O.Apply()


def test_hidden_in_the_table_puts_a_search_back_in_quick_find(game):
    lua, ns = game
    O, S = ns.Options, ns.Searches
    r = S.List()[1]
    rid = str(r.id)
    try:
        S.SetPlace(rid, "barUp")
        O.Apply()
        row = _check(lua, ns, "cs:" + rid, "barUp")
        box = row.boxes["hidden"]
        box._scripts.OnClick(box)
        assert str(S.Place(S.Get(rid)[0])) == "quickFind"
        _check(lua, ns)
    finally:
        S.SetPlace(rid, "quickFind")
        O.Apply()
