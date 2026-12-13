"""Never a "?" with nothing to answer (Kooki3z 2026-12-13, a recording: a quest route of 14 stops in Stranglethorn, the
"?" over the minimap's logo lit, the logo clicked, the map opened and no question anywhere). The route's yes-or-no
questions ("Take it?", "Risk enemy territory?", no way round the guards, "Keep this route?") share one box (GPSFrame's
G.Confirm): one asked while another was up took its place, and the first was let go with no answer, its "asking"
(Nav.hostileAsking) left set. G.PendingQuestion counted it as waiting for ever, and a click had nothing to bring up.
Now a question let go isn't waited on (Nav.DropLetGoAsks: asked again by its own check), the route's questions wait for
the one up (Nav.ConfirmUp), and the logo clicked under a lit "?" brings the question up as the "?" does."""

from test_elite_prompt import _ask, _route, char  # noqa: F401
from test_map_redraw import game, minimap  # noqa: F401

# (Dun Morogh, Gol'Bolar Quarry to past Dun Algaz: through Kharanos's guards, test_elite_prompt)
QUARRY, ALGAZ = (-5659.9, -1389.3), (-5193.4, -2083.7)


def test_take_it_let_go_by_another_question_leaves_no_question_mark_and_is_asked_again(char):  # noqa: F811
    lua, ns, be = char
    G, N = ns.GPS, ns.Nav
    be("Horde", 60)
    _route(lua, ns, 0, QUARRY, ALGAZ)
    asked = _ask(lua, ns)
    assert asked and not asked[0][1], asked
    first = G.PendingQuestion()
    assert "Alliance guards" in str(first.text._text) and N.hostileAsking is not None
    # ("Keep this route?" asked meanwhile, as Nav's zones-too-high check did: in the same box, the first let go)
    kept = []
    G.ConfirmRedRoute(lua.eval("{ { 'Stranglethorn Vale', 30, 45 } }"), lambda *a: kept.append("yes"),
                      lambda *a: kept.append("no"))
    box = G.PendingQuestion()
    assert "Keep this route?" in str(box.text._text)
    box.yes._scripts.OnClick(box.yes, "LeftButton")
    assert kept == ["yes"]
    # (nothing up now: nothing waiting, no "?"; it was True for ever, the click bringing nothing up)
    assert G.PendingQuestion() is None and not G.AskWanted()
    assert N.hostileAsking is None
    # (the next look at the route asks "Take it?" again)
    lua.execute("AGPS_NS.Nav.hostileLook.route = nil AGPS_NS.Nav.hostileLook.at = -1e9")
    again = _ask(lua, ns)
    assert again and not again[0][1], again
    box = G.PendingQuestion()
    assert type(box) is not bool and "Alliance guards" in str(box.text._text) and N.hostileAsking is not None


def test_the_route_questions_wait_for_the_one_up(char):  # noqa: F811
    """One at a time: "Take it?" isn't asked over another of the route's questions (it'd let that one go), only once
    that one's answered."""
    lua, ns, be = char
    G, N = ns.GPS, ns.Nav
    be("Horde", 60)
    _route(lua, ns, 0, QUARRY, ALGAZ)
    answered = []
    G.Confirm("Keep this route?", lambda *a: answered.append("yes"), lambda *a: answered.append("no"))
    assert N.ConfirmUp()
    assert _ask(lua, ns) == [] and N.hostileAsking is None
    box = G.PendingQuestion()
    assert "Keep this route?" in str(box.text._text)
    box.yes._scripts.OnClick(box.yes, "LeftButton")
    assert answered == ["yes"] and not N.ConfirmUp()
    lua.execute("AGPS_NS.Nav.hostileLook.route = nil AGPS_NS.Nav.hostileLook.at = -1e9")
    asked = _ask(lua, ns)
    assert asked and "Alliance guards" in str(G.PendingQuestion().text._text)


def test_a_question_left_up_from_another_trip_doesnt_hold_back_the_new_trips(char):  # noqa: F811
    """Waiting their turn only for a question about the trip as it is: "Take it?" left up unanswered, the route
    cleared and another trip set, the new trip's question is asked (in its place), not held back for ever behind one
    whose answer does nothing now (CI on #1380: an earlier test's "Keep this route?" left up held back the next)."""
    lua, ns, be = char
    G, N = ns.GPS, ns.Nav
    be("Horde", 60)
    _route(lua, ns, 0, QUARRY, ALGAZ)
    assert _ask(lua, ns)
    old = G.PendingQuestion()
    assert "Alliance guards" in str(old.text._text) and N.ConfirmUp()
    trip = N.trip
    _route(lua, ns, 0, QUARRY, ALGAZ)  # (cleared, set again: a new trip, the old question still up)
    assert N.trip != trip and old._shown and not old.answered
    assert not N.ConfirmUp()
    asked = _ask(lua, ns)
    assert asked and not asked[0][1], asked
    box = G.PendingQuestion()
    assert "Alliance guards" in str(box.text._text) and N.hostileAsking is not None and N.ConfirmUp()


def test_the_logo_clicked_under_a_lit_question_mark_brings_the_question_up(minimap):  # noqa: F811
    """The "?" is small, over the logo: the logo clicked opened the map, with nothing to answer while the question was
    one to be asked again (paused for the guards, its question closed). Now the logo asks it, as the "?" does, and its
    tooltip says so."""
    lua, ns = minimap
    G, st, N = ns.GPS, ns.settings.gps, ns.Nav
    st.replaceMinimap = True
    G.ApplySettings()
    N.SetStops(lua.eval("{ { x = 2050, y = 520, cont = 0, name = 'stop' } }"), False, "red")
    b = G.mmButton
    try:
        assert G.MinimapMode() and G.PendingQuestion() is None
        N.SetPaused(True, "guards")
        assert G.AskWanted()
        b._scripts.OnEnter(b)
        assert str(lua.eval("GameTooltip._text")) == "A question is waiting: click to answer"
        b._scripts.OnClick(b, "LeftButton")
        box = G.PendingQuestion()
        assert G.mmState.expanded and type(box) is not bool and G.ShownUp(box)
        assert "Take the way past them?" in str(box.text._text)
        box.no._scripts.OnClick(box.no, "LeftButton")
        assert G.PendingQuestion() is None
        # (nothing waiting: the logo as before, the map back to the square)
        b._scripts.OnClick(b, "LeftButton")
        assert not G.mmState.expanded
    finally:
        if G.mmState.expanded:
            G.SetMinimapExpanded(False)
        N.SetPaused(False)
        N.Clear()
