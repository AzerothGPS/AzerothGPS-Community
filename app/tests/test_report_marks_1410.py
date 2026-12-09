"""Map marks in Report a Problem (1.4.10, Track C item 3; VolunteersMarks.lua, volunteers.py's marks_of).

With the report window open, Mark the Map puts it aside and the map takes marks: a left click (not a drag) drops one
of the kind picked in the bar where it was clicked, in the GPS window and the game's world map alike; a right-click on
a mark takes it off; Undo the last; at most 20; Done brings the report back with "N map marks attached". A controller:
A at the crosshair, X undo, Y the next kind, B done. They're drawn on our own map layer, go with the report as strict
lines under its first line (never cut by the website's limit), and the app reads them back into the filed issue and
GeoJSON for whoever fixes roads and walls. Volunteers only, as the Report button is.
"""

import json

import pytest

pytest.importorskip("lupa.lua51")

from test_farming_area_draw import PAD_STUBS, WM_SETUP, _click, _tap, _tick  # noqa: E402

from azerothgps import volunteers as VO  # noqa: E402


def _game(world_map=False):
    from azerothgps.gameharness import start
    lua, ns = start()
    st = ns.settings.gps
    if world_map:
        lua.execute(WM_SETUP)
        st.shown, st.minimized = True, None
        st.useWorldMap = True
        ns.GPS.ApplySettings()
        lua.globals().ToggleWorldMap()
        assert ns.GPS.WorldMapHosted()
    st.volunteerRole = "scanner"
    ns.Volunteers.Refresh()
    _tick(lua, ns)
    return lua, ns


def _open_and_mark(lua, ns):
    V, M = ns.Volunteers, ns.ReportMarks
    assert V.OpenReport()
    assert V.panel.markBtn.IsShown(V.panel.markBtn)
    _click(lua, V.panel.markBtn)
    assert M.on and not V.panel.IsShown(V.panel)
    assert M.bar.IsShown(M.bar)
    return V, M


def _click_map(lua, ns, dx_ui, dy_ui, button="LeftButton", drag=0):
    """The pointer `dx_ui`, `dy_ui` UI units from the map's middle: pressed, (dragged), let go."""
    f = lua.eval("AzerothGPSFrame")
    c = ns.GPS.Canvas()
    cx, cy = lua.eval("function(c) return c:GetCenter() end")(c)
    sc = lua.eval("function(c) return c:GetEffectiveScale() end")(c)
    cursor = lua.eval("function(a, b) GetCursorPosition = function() return a, b end end")
    cursor((cx + dx_ui) * sc, (cy + dy_ui) * sc)
    f._scripts.OnMouseDown(f, button)
    if drag:
        cursor((cx + dx_ui + drag) * sc, (cy + dy_ui) * sc)
        lua.eval("function(f) f:GetScript('OnUpdate')(f, 0.05) end")(f)
    f._scripts.OnMouseUp(f, button)


def _marks(ns):
    return [(str(m.kind), m.cont, round(m.x, 1), round(m.y, 1)) for m in ns.ReportMarks.marks.values()]


@pytest.mark.parametrize("world_map", [False, True], ids=["window", "world-map"])
def test_a_click_on_the_map_drops_a_mark_of_the_kind_picked_where_it_was_clicked(world_map):
    lua, ns = _game(world_map)
    V, M = _open_and_mark(lua, ns)
    G = ns.GPS
    stops = len(list(ns.Nav.stops.values()))
    _click_map(lua, ns, 40, 0)
    x, y, level, _ = G.ReportMarkSpot(40, 0)
    assert _marks(ns) == [("road", level, round(x, 1), round(y, 1))]
    # (a kind picked in the bar: the next ones of it)
    wall = next(b for b in M.bar.kinds.values() if b.kind == "wall")
    _click(lua, wall)
    _click_map(lua, ns, -30, 25)
    assert [k for k, *_ in _marks(ns)] == ["road", "wall"]
    # (a drag pans the map: no mark; a double-click makes no stop; nothing else the click did)
    _click_map(lua, ns, 0, 0, drag=30)
    assert len(_marks(ns)) == 2
    _click_map(lua, ns, -30, 25)
    assert len(list(ns.Nav.stops.values())) == stops and G.PendingStop(1) is None
    # (drawn on the map, on our own layer)
    _tick(lua, ns)
    G.Redraw()
    _tick(lua, ns, 1)
    shown = [b for b in M.Pins().values() if b.IsShown(b)]
    assert len(shown) == 3
    assert all(lua.eval("rawequal")(b.GetParent(b), G.keepLayer) for b in shown)
    # Done: the report back, its marks said under the box
    _click(lua, M.bar.done)
    assert not M.on and V.panel.IsShown(V.panel) and not M.bar.IsShown(M.bar)
    assert str(V.panel.marksLine._text) == "3 map marks attached"


def test_right_click_a_mark_removes_it_undo_and_at_most_twenty():
    lua, ns = _game()
    V, M = _open_and_mark(lua, ns)
    for i in range(22):
        _click_map(lua, ns, -100 + i * 9, 10)
    assert len(_marks(ns)) == M.MAX == 20
    assert str(M.bar.count._text) == "20/20"
    G = ns.GPS
    G.Redraw()
    _tick(lua, ns, 1)
    pin = M.Pins()[3]
    assert pin.IsShown(pin) and pin.index == 3
    third = _marks(ns)[3]
    _click(lua, pin, "RightButton")
    assert len(_marks(ns)) == 19 and _marks(ns)[2] == third  # (the 4th is 3rd now)
    _click(lua, M.bar.undo)
    assert len(_marks(ns)) == 18
    # (a right-click on the map itself while marking: no zoom out, no swim question; nothing)
    s = G.view.s
    _click_map(lua, ns, 50, 50, "RightButton")
    assert len(_marks(ns)) == 18 and G.view.s == s


def test_the_marks_go_with_the_report_under_its_first_line_and_the_app_reads_them():
    lua, ns = _game()
    V, M = _open_and_mark(lua, ns)
    _click_map(lua, ns, 40, 0)
    floor = next(b for b in M.bar.kinds.values() if b.kind == "floor")
    _click(lua, floor)
    _click_map(lua, ns, -40, 20)
    want = [(str(m.kind), m.cont, m.x, m.y) for m in M.marks.values()]
    _click(lua, M.bar.done)
    # What's Sent shows them
    V.ShowSent(True)
    sent = str(V.panel.sent.edit._text)
    lines = sent.split("\n")
    assert lines[0] == "AzerothGPS problem report"
    assert lines[1] == "marks (2):" and lines[2].startswith("  mark 1: kind=road cont=")
    _click(lua, V.panel.send)
    r = V.Store().reports[1]
    debug = str(r.debug)
    assert debug == sent and len(debug) <= V.REPORT_DEBUG_MAX
    got = VO.marks_of(debug)
    assert [(m["kind"], m["cont"]) for m in got] == [(k, c) for k, c, _, _ in want]
    for m, (_, _, x, y) in zip(got, want):
        assert abs(m["x"] - x) <= 0.05 and abs(m["y"] - y) <= 0.05
    # (sent: the marks gone, the map clear of them)
    assert len(_marks(ns)) == 0 and not M.on
    # the next report starts with none
    assert V.OpenReport() and str(V.panel.marksLine._text) == ""


def test_a_long_capture_never_loses_the_marks_to_the_websites_cut():
    lua, ns = _game()
    V, M = _open_and_mark(lua, ns)
    for i in range(20):
        _click_map(lua, ns, -100 + i * 9, 10)
    _click(lua, M.bar.done)
    V.panel.debug = "AzerothGPS problem report\n" + "\n".join("x" * 100 for _ in range(80))
    text = str(V.SentText())
    assert len(text) <= V.REPORT_DEBUG_MAX and text.endswith("(cut)")
    assert len(VO.marks_of(text)) == 20


def test_cancel_or_closing_the_report_clears_the_marks():
    lua, ns = _game()
    V, M = _open_and_mark(lua, ns)
    _click_map(lua, ns, 40, 0)
    _click(lua, M.bar.done)
    assert len(_marks(ns)) == 1
    lua.eval("function(f) f:Hide() local h = f:GetScript('OnHide') if h then h(f) end end")(V.panel)
    assert len(_marks(ns)) == 0
    assert not V.AddReport("bogus", "", "")  # (unchanged: a known kind only)


def test_neither_reports_and_marks_too():
    # (1.4.10, Kooki3z 2026-12-08: Report a Problem for everyone; marking needs the report open)
    lua, ns = _game()
    ns.settings.gps.volunteerRole = "none"
    ns.Volunteers.Refresh()
    assert not ns.ReportMarks.Start()
    assert ns.Volunteers.OpenReport()
    assert ns.ReportMarks.Start()


def test_a_controller_marks_at_the_crosshair():
    lua, ns = _game()
    lua.execute(PAD_STUBS)
    ns.db.padOffered = True
    ns.settings.gps.padControl = True
    ns.Pad.used = True
    _tick(lua, ns)
    assert ns.Pad.Apply()
    V, M = ns.Volunteers, ns.ReportMarks
    assert V.OpenReport()
    # (the report's buttons by the D-pad with the keyboard closed: Mark the Map among them)
    t = V.KeysTarget()
    assert any(lua.eval("rawequal")(b, V.panel.markBtn) for b in t.PadButtons().values())
    assert M.Start() and ns.Pad.Marking()
    G = ns.GPS
    x, y, level = ns.Tutorial.Here()
    G.LookAt(level, x + 60, y + 30)
    _tick(lua, ns)
    _tap(lua, "PAD1")  # A: a mark at the crosshair
    cx, cy, cl, _ = G.ReportMarkSpot(0, 0)
    assert _marks(ns) == [("road", cl, round(cx, 1), round(cy, 1))]
    _tap(lua, "PAD4")  # Y: the next kind
    assert M.kind == "wall"
    _tap(lua, "PAD1")
    _tap(lua, "PAD3")  # X: the last one off
    assert [k for k, *_ in _marks(ns)] == ["road"]
    assert "Drop Mark" in str(ns.Pad.LegendText())
    _tap(lua, "PAD2")  # B: done, the report back
    assert not M.on and V.panel.IsShown(V.panel)


# --- the app's side: the filed issue and the road fixers' GeoJSON ---------------------------------------------------

DEBUG = ("AzerothGPS problem report\nmarks (3):\n  mark 1: kind=road cont=0 x=-8913.2 y=554.1 z=93.4\n"
         "  mark 2: kind=wall cont=1 x=1500.0 y=-4400.5 z=-\n  mark 3: kind=nope cont=0 x=1.0 y=2.0 z=-\n"
         "mark 4: kind=road cont=0 x=1.0 y=2.0 z=3.0; rm -rf\nwhere: x=1")


def test_marks_of_reads_only_strict_lines():
    got = VO.marks_of(DEBUG)
    assert got == [{"n": 1, "kind": "road", "cont": 0, "x": -8913.2, "y": 554.1, "z": 93.4},
                   {"n": 2, "kind": "wall", "cont": 1, "x": 1500.0, "y": -4400.5, "z": None}]
    many = "\n".join(f"  mark {i}: kind=other cont=0 x={i}.0 y=0.0 z=-" for i in range(1, 31))
    assert len(VO.marks_of(many)) == VO.MARKS_MAX == 20
    assert VO.marks_of("") == [] and VO.marks_of(None) == []


def test_the_issue_lists_the_marks_and_the_geojson_has_them(tmp_path):
    rep = {"kind": "route", "text": "No road here", "debug": DEBUG, "version": "1.4.10"}
    plain = {"kind": "other", "text": "Slow", "debug": "AzerothGPS problem report", "version": "1.4.10"}
    (tmp_path / "s.json").write_text(json.dumps({"meta": {}, "data": "", "reports": [rep, plain]}))
    got = VO.reports_of([str(tmp_path / "s.json")])
    title, body = VO.issue_text(got[0])
    assert title == "[Player report: Wrong route, 2 map marks] No road here"
    assert "| 1 | Road missing | 0 | -8913.2 | 554.1 | 93.4 |" in body and "| 2 | Wall here | 1 | 1500.0 | -4400.5 | - |" in body
    assert body.index("Map marks") < body.index("<details>")
    t2, b2 = VO.issue_text(got[1])
    assert t2 == "[Player report: Other] Slow" and "Map marks" not in b2
    gj = VO.marks_geojson(got)
    assert gj["type"] == "FeatureCollection" and len(gj["features"]) == 2
    f = gj["features"][0]
    assert f["geometry"] == {"type": "Point", "coordinates": [-8913.2, 554.1]}
    assert f["properties"]["kind"] == "road" and f["properties"]["z"] == 93.4 and f["properties"]["report"] == got[0]["key"]
    assert "z" not in gj["features"][1]["properties"]
    # (the CLI: --marks-out writes them)
    from azerothgps import cli
    out = tmp_path / "marks.geojson"
    filed = tmp_path / "filed.json"
    was = cli.DATA
    cli.DATA = tmp_path
    try:
        assert cli.main(["volunteers", "reports", str(tmp_path / "s.json"), "--marks-out", str(out)]) == 0
    finally:
        cli.DATA = was
    assert len(json.loads(out.read_text())["features"]) == 2
    assert not filed.exists()


def test_a_players_own_saved_file_is_read_too(tmp_path):
    # (the road watcher snapshots WTF's AzerothGPS.lua: AzerothGPS_Collected's reports, a Lua array)
    sv = tmp_path / "AzerothGPS.lua"
    sv.write_text('AzerothGPSDB = {}\nAzerothGPS_Collected = {\n["v"] = 1,\n["reports"] = {\n{\n["kind"] = "map",\n'
                  '["text"] = "wall",\n["debug"] = "AzerothGPS problem report\\nmarks (1):\\n  mark 1: kind=wall cont=0 '
                  'x=10.0 y=20.0 z=-",\n["version"] = "1.4.10",\n},\n},\n}\n', encoding="utf-8")
    got = VO.reports_of([str(sv)])
    assert len(got) == 1 and VO.marks_of(got[0]["debug"])[0]["kind"] == "wall"


def test_the_bar_is_an_azerothgps_window_and_closing_it_ends_the_marking():
    # (ns.Window like every popup, test_map_redraw's test_every_popup_window_is_made_with_ns_window; its X or Escape:
    # done, the report back with its marks)
    lua, ns = _game()
    V, M = _open_and_mark(lua, ns)
    _click_map(lua, ns, 40, 0)
    lua.eval("function(f) f:Hide() local h = f:GetScript('OnHide') if h then h(f) end end")(M.bar)
    assert not M.on and V.panel.IsShown(V.panel) and len(_marks(ns)) == 1


@pytest.mark.parametrize("locale", ["enUS", "deDE", "esES", "esMX", "frFR", "itIT", "koKR", "ptBR", "ruRU", "zhCN",
                                    "zhTW"])
def test_the_marks_count_is_on_its_own_line_and_under_no_button(locale):
    # (item 223, Kooki3z 2026-12-08: "5 map marks" sat between Mark the Map and Cancel, Cancel over it) The count, at
    # its longest (20), clear of every button, the What's Sent toggle and the "... attached" line, inside the window,
    # in every language; with the keyboard closed for a controller it's the same window.
    from azerothgps.gameharness import start
    from test_map_extras import _overlap, _rect

    lua, ns = start(locale=locale)
    ns.settings.gps.volunteerRole = "scanner"
    ns.Volunteers.Refresh()
    V, M = ns.Volunteers, ns.ReportMarks
    assert V.OpenReport()
    for i in range(M.MAX):
        assert M.Add(0, -8800.0 + i, 640.0, None, "road")
    p = V.panel
    line = p.marksLine
    text = str(line._text)
    assert "20" in text
    # (the mock's strings are all 40 wide: this one as wide as the game draws it, near enough, GameFontHighlightSmall)
    est = sum(12 if ord(ch) >= 0x2E80 else 7 for ch in text)
    lua.eval("function(w, n) w.GetStringWidth = function() return n end end")(line, est)
    W, H = V.REPORT_W, V.REPORT_H
    r = _rect(lua, line, p, W, H)
    assert r is not None and r[2] - r[0] > 0
    assert r[0] >= 0 and r[2] <= W and r[1] >= 0 and r[3] <= H, (locale, r)
    others = [p.markBtn, p.cancel, p.send, p.sentToggle, p.attached] + list(p.kinds.values())
    for w in others:
        o = _rect(lua, w, p, W, H)
        assert o is not None and not _overlap(r, o), (locale, str(line._text), r, o)


@pytest.mark.parametrize("world_map", [False, True], ids=["window", "world-map"])
def test_five_marks_stay_shown_on_whole_pixels_while_the_map_follows_and_zooms(world_map):
    # (item 222, Kooki3z 2026-12-08: five marks in the Barrens flashed, and sometimes went and came back, while the map
    # followed him and zoomed) Kept, never made again, on whole pixels as the party's pins (a round-masked dot at a
    # fraction of a pixel shimmers as the map slides), its color not set again while its kind is the same.
    lua, ns = _game(world_map)
    V, M = _open_and_mark(lua, ns)
    G = ns.GPS
    for dx, dy in ((40, 0), (-30, 25), (0, 50), (60, -40), (-50, -30)):
        _click_map(lua, ns, dx, dy)
    assert len(_marks(ns)) == 5
    G.Redraw()
    _tick(lua, ns)
    pins = dict(M.Pins())
    assert len([b for b in pins.values() if b.IsShown(b)]) == 5
    colors = lua.eval("""function(pins)
      local n = { 0 }
      for _, b in pairs(pins) do
        local set = b.dot.SetColorTexture
        b.dot.SetColorTexture = function(...) n[1] = n[1] + 1 return set(...) end
      end
      return n
    end""")(M.Pins())
    same = lua.eval("rawequal")
    snap = lua.eval("""function(b)
      local p = b._pts.CENTER
      local x, y = AGPS_NS.GPS.SnapPoint(AGPS_NS.GPS.markLayer, p[4], p[5])
      return math.abs(x - p[4]) < 1e-6 and math.abs(y - p[5]) < 1e-6
    end""")
    ppu = lua.eval("function() return AGPS_NS.PixelsPerUnit(AGPS_NS.GPS.markLayer:GetEffectiveScale()) end")
    for k in range(60):
        lua.execute("AGPS_POS[1] = AGPS_POS[1] + 0.13 AGPS_POS[2] = AGPS_POS[2] + 0.07")
        if k == 20:
            G.SetZoom(lua.eval("AGPS_NS.settings.gps.zoom") * 1.15)  # (zoomed out a step: all five still in view)
        _tick(lua, ns)
        shown = [b for b in M.Pins().values() if b.IsShown(b)]
        assert len(shown) == 5, k
        for b in shown:
            assert snap(b), k
            assert abs(b._w * ppu() - round(b._w * ppu())) < 1e-6 and round(b._w * ppu()) % 2 == 0
    assert all(same(pins[i], M.Pins()[i]) for i in pins)
    assert colors[1] == 0  # (the same five kinds: the masked dots not colored again)
