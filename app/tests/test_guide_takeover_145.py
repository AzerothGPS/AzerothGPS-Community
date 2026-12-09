"""A leveling guide's route never takes the map over (a player's report on the released 1.4.4.2, relayed by Kooki3z
2026-12-02: "Zygor will get set to 'On' and I cant interact with any of the map options such as rested XP, quest route,
etc.").

Causes, both in 1.4.4.2 already (1.4.5's item 206 kept them):
* every guide's route was on by itself with its addon loaded (Zygor's where RestedXP's wasn't on): a player with
  Zygor installed had Zygor Route on without picking it;
* a guide turned off at the player's own route change only while it still pointed at the same place. Zygor moving on
  (a goal done, its arrow turned to another goal or step) as the player picked Quest Route, RestedXP Route or a place on
  the map, or Zygor's arrow off then, read as a new step: the guide put its stop back first over the player's route,
  and stayed on, each time.

Now a guide is on only when the player picks it (its button, the setup's guide page), and any route change of the
player's turns it off, wherever it points. The setups a player may have: Zygor with a guide loaded, Zygor with its
arrow off, Zygor and RestedXP both, a fresh install with Zygor (the setup's guide page)."""

import pytest

pytest.importorskip("lupa.lua51")

import test_zygor as TZ  # noqa: E402

RXP = "RXPG_ARROW = { element = { wx = 330.0, wy = 2270.0, instance = 0, step = { index = 3, active = true } } }"
GUIDES = ("RestedXP", "Zygor", "Polestar", "Questify", "AzerothPilot", "OpenXP", "FlowUp", "Guidelime", "Dugi")


def _game(rxp=False):
    lua, ns = TZ._game(off=False)  # (a fresh character: nothing saved)
    if rxp:
        lua.execute(RXP)
    return lua, ns


def _tick(lua, ns, n=4):
    for _ in range(n):
        lua.execute("AGPS_T = AGPS_T + 0.5")
        ns.Zygor.Tick()
        if ns.RestedXP.On():
            ns.RestedXP.Tick()


def _names(ns):
    return [str(d.name) for d in ns.Nav.stops.values()]


def _zygor_stops(ns):
    return [d for d in ns.Nav.stops.values() if d.zygor]


def _zygor_moves_on(lua, goal=3, x=0.55):
    """Zygor's arrow on another goal and place (a goal done, or the arrow turned to the next)."""
    lua.execute(f"local w = ZygorGuidesViewer.Pointer.DestinationWaypoint w.goal.num = {goal} w.x = {x}")


def _on(ns):
    return [k for k in GUIDES if ns[k].On()]


def _slot(ns, sid):
    return next(t for t in ns.GPS.QuickSlots().values() if str(t.id) == sid)


def _click(ns, sid):
    """A quick button clicked on the map (its own OnClick, as the game runs it)."""
    t = _slot(ns, sid)
    b = t.button
    b._scripts.OnClick(b, "LeftButton")


def _quest_stops(lua):
    """Quest Route's quest log: one objective far from Zygor's step."""
    lua.execute("""
      AGPS_NS.Layers.QuestStops = function()
        return { { x = -9100.0, y = 300.0, cont = 0, name = "Boar Hunt", quests = { 9001 } } }, { elsewhere = 0, untracked = 0, missing = {} }
      end
    """)


@pytest.mark.parametrize("rxp", [False, True], ids=["zygor", "zygor and restedxp"])
def test_no_guide_is_on_by_itself(rxp):
    lua, ns = _game(rxp)
    _tick(lua, ns)
    assert _on(ns) == [] and _names(ns) == []
    assert ns.CharDB().zygorFollow is None and ns.CharDB().rxpFollow is None
    assert not _slot(ns, "zygorRoute").isOn()


def test_with_zygor_s_arrow_off_it_s_not_on_and_comes_back_to_nothing():
    lua, ns = _game()
    lua.execute("AGPS_Z_WAY = ZygorGuidesViewer.Pointer.DestinationWaypoint "
                "ZygorGuidesViewer.Pointer.DestinationWaypoint = nil")
    _tick(lua, ns)
    ns.Nav.SetDestination(-9000.0, 400.0, 0, "Player's place")
    lua.execute("ZygorGuidesViewer.Pointer.DestinationWaypoint = AGPS_Z_WAY")  # (the arrow back)
    _tick(lua, ns)
    assert _on(ns) == [] and _names(ns) == ["Player's place"]


def test_picked_with_its_arrow_off_a_player_s_route_turns_it_off_for_good():
    lua, ns = _game()
    _click(ns, "zygorRoute")
    assert ns.Zygor.On()
    lua.execute("AGPS_Z_WAY = ZygorGuidesViewer.Pointer.DestinationWaypoint "
                "ZygorGuidesViewer.Pointer.DestinationWaypoint = nil")
    _tick(lua, ns)
    ns.Nav.SetDestination(-9000.0, 400.0, 0, "Player's place")
    _tick(lua, ns)
    lua.execute("ZygorGuidesViewer.Pointer.DestinationWaypoint = AGPS_Z_WAY")
    _tick(lua, ns)
    assert not ns.Zygor.On() and _names(ns) == ["Player's place"]


def test_a_map_place_picked_as_zygor_moves_on_takes_over():
    lua, ns = _game()
    _click(ns, "zygorRoute")
    _tick(lua, ns)
    assert ns.Zygor.On() and len(_zygor_stops(ns)) == 1
    ns.Nav.SetDestination(-9000.0, 400.0, 0, "Player's place")
    _zygor_moves_on(lua)
    _tick(lua, ns)
    assert not ns.Zygor.On() and _names(ns) == ["Player's place"] and _zygor_stops(ns) == []
    assert ns.CharDB().zygorFollow is False


def test_quest_route_clicked_as_zygor_moves_on_takes_over():
    lua, ns = _game()
    _quest_stops(lua)
    _click(ns, "zygorRoute")
    _tick(lua, ns)
    assert ns.Zygor.On()
    _click(ns, "questRoute")
    assert "Boar Hunt" in _names(ns)
    _zygor_moves_on(lua)
    _tick(lua, ns)
    assert not ns.Zygor.On() and _zygor_stops(ns) == [] and "Boar Hunt" in _names(ns)


def test_restedxp_route_clicked_takes_over_from_zygor():
    lua, ns = _game(rxp=True)
    _click(ns, "zygorRoute")
    _tick(lua, ns)
    assert _on(ns) == ["Zygor"]
    _click(ns, "rxpRoute")
    _zygor_moves_on(lua)
    _tick(lua, ns)
    assert _on(ns) == ["RestedXP"] and _zygor_stops(ns) == []
    assert [bool(d.rxp) for d in ns.Nav.stops.values()] == [True]
    # (and back: Zygor's button takes over from RestedXP's)
    _click(ns, "zygorRoute")
    _tick(lua, ns)
    assert _on(ns) == ["Zygor"] and len(_zygor_stops(ns)) == 1


def test_the_setup_s_guide_page_picks_one_guide_on_a_fresh_install():
    lua, ns = _game(rxp=True)
    S = ns.Setup
    assert not S.GuideFollow()
    S.SetGuideFollow(True)  # (Follow the guide: the player's pick)
    assert _on(ns) == ["RestedXP"] and ns.CharDB().zygorFollow is False
    S.SetGuideFollow(False)
    assert _on(ns) == []
    lua, ns = _game()  # (Zygor alone)
    ns.Setup.SetGuideFollow(True)
    assert _on(ns) == ["Zygor"]
