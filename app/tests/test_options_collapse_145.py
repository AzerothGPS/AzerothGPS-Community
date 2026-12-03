"""Options: a collapsed section hides every kind of row, and it stays hidden (Kooki3z 2026-11-30, a screenshot of
Options > Map with Map style collapsed: its map style dropdown drew over the open Center map section's opacity slider,
and a "Blue" color dropdown sat under "Faint art outside the walkable ground"). The dropdowns' own refreshes (shown by
the controller UI setting) showed them again after the fold hid them. The controller's navigation skips them too, and
the search still finds a setting in a collapsed section, opening it while it shows."""

import pytest


@pytest.fixture(scope="module")
def game():
    pytest.importorskip("lupa.lua51")
    from azerothgps.gameharness import start
    lua, ns = start()
    ns.Options.Show()
    return lua, ns


def _pages(lua, ns):
    O = ns.Options
    out = []
    for pid, pg in O.pages.items():
        p = O.search.pages[pg.index]
        if p and p.rows and not p.whole and any(r.header and r.foldKey for r in p.rows.values()):
            out.append((str(pid), pg, p))
    return out


def _widgets(row):
    ws = [row.w]
    if row.extras:
        ws += list(row.extras.values())
    return ws


def _sections(p):
    """Each foldable header with the rows under it (up to the next header)."""
    rows = list(p.rows.values())
    out, cur = [], None
    for r in rows:
        if r.header:
            cur = (r, []) if r.foldKey else None
            if cur:
                out.append(cur)
        elif cur:
            cur[1].append(r)
    return out


def test_every_section_collapsed_shows_none_of_its_rows_after_the_controls_refresh(game):
    lua, ns = game
    O = ns.Options
    G = ns.GPS
    real = G.ControllerUI
    pages = _pages(lua, ns)
    assert len(pages) >= 3
    try:
        for ui in (False, True, False):
            G.ControllerUI = lua.eval("function() return %s end" % ("true" if ui else "false"))
            for pid, pg, p in pages:
                for head, under in _sections(p):
                    if not O.Folded(head):
                        head.foldButton._scripts["OnClick"](head.foldButton)
                    assert O.Folded(head), (pid, str(head.w._text))
                # (the controls' refreshes, as a setting changed or the window opened again)
                O.Apply()
                O.Refresh()
                for head, under in _sections(p):
                    for r in under:
                        for w in _widgets(r):
                            assert not w._shown, (pid, ui, str(head.w._text), str(getattr(r.w, "_text", "") or ""))
                # (what's shown, the titles, one under the other: nothing left over another)
                ys = [r.w._pt[3] for r in p.rows.values() if r.w._shown]
                assert ys == sorted(ys, reverse=True), pid
                assert len(set(ys)) == len(ys), pid
                # (opened again: its rows back, as their settings say)
                for head, under in _sections(p):
                    head.foldButton._scripts["OnClick"](head.foldButton)
                    assert not O.Folded(head)
                assert any(w._shown for _, under in _sections(p) for r in under for w in _widgets(r)), pid
    finally:
        G.ControllerUI = real
        ns.db.optFold = None
        O.Search("")
        O.Refresh()


def test_the_map_page_s_map_style_dropdown_stays_hidden_under_its_collapsed_section(game):
    lua, ns = game
    O = ns.Options
    p = O.search.pages[O.pages["Map"].index]
    secs = _sections(p)
    head, under = next((h, u) for h, u in secs if str(h.w._text) == "Map style")
    drops = [w for r in under for w in _widgets(r) if w.padGet is not None]
    assert drops, "Map style has a dropdown"
    try:
        if not O.Folded(head):
            head.foldButton._scripts["OnClick"](head.foldButton)
        for ui in ("false", "true"):
            ns.GPS.ControllerUI = lua.eval("function() return %s end" % ui)
            O.Apply()
            assert not any(w._shown for w in drops), ui
    finally:
        ns.GPS.ControllerUI = lua.eval("function() return false end")
        ns.db.optFold = None
        O.Refresh()


def test_the_controller_skips_a_collapsed_section_s_rows_and_the_search_finds_them(game):
    lua, ns = game
    O, PO = ns.Options, ns.Pad.Opt
    pg = O.pages["Map"]
    p = O.search.pages[pg.index]
    head, under = next((h, u) for h, u in _sections(p) if str(h.w._text) == "Map style")
    try:
        if not O.Folded(head):
            head.foldButton._scripts["OnClick"](head.foldButton)
        O.Apply()
        PO.ShowPage(pg.index)
        lua.execute("AGPS_PO_LIVE = AGPS_NS.Pad.Active AGPS_NS.Pad.Active = function() return true end")
        for r in PO.Rows().values():
            for f in [v for k, v in r.items() if isinstance(k, int)]:
                assert f._shown
                assert not any(f == w for rr in under for w in _widgets(rr))
        # (the search: a setting in it found and shown, its section open while it shows)
        O.Search("map style")
        assert any(w._shown for r in under for w in _widgets(r))
        O.Search("")
        assert O.Folded(head) and not any(w._shown for r in under for w in _widgets(r))
    finally:
        lua.execute("if AGPS_PO_LIVE then AGPS_NS.Pad.Active = AGPS_PO_LIVE end")
        ns.db.optFold = None
        O.Refresh()
