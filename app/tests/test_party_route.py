"""Route to a party member as they move (item 15, 1.4.10): a stop on a group member that follows them (PartyFollow.lua),
from the right-click on their icon (G.MemberChoice), a double-click or the controller's A over it, or /agps routeto.
The whole addon (gameharness), the group's positions through the map's own G.party.io.members (the dev hook)."""
import pytest

pytest.importorskip("lupa.lua51")

PX, PY = 2254.0, 293.0  # (Brill: the harness's player)


def _game():
    from azerothgps.gameharness import start
    lua, ns = start()
    ns.Nav.FUN = False
    lua.execute("""
      AGPS_PRINTS = {} AGPS_NS.Print = function(m) AGPS_PRINTS[#AGPS_PRINTS + 1] = m end
      AGPS_MEMBERS = { { name = "Anna Smith", cont = 0, x = 2300.0, y = 330.0, class = "MAGE" } }
      AGPS_NS.GPS.party.io.members = function() return AGPS_MEMBERS end
      RegionalUniqueNamesEnabled = function() return true end -- (WoW Forever's "First Surname")
    """)
    return lua, ns


def _prints(lua):
    return [str(v) for v in lua.eval("AGPS_PRINTS").values()]


def _follow(ns):
    return [(round(d.x), round(d.y), d.cont, str(d.name), d.follow) for d in ns.Nav.stops.values()]


def test_routing_to_a_member_follows_them_as_they_move():
    lua, ns = _game()
    N, PF = ns.Nav, ns.PartyFollow
    N.SetDestination(-9000.0, 400.0, 0, "Somewhere else")
    assert PF.Start("Anna")  # (the short name, as typed)
    assert _follow(ns) == [(2300, 330, 0, "Anna Smith", "Anna Smith")]
    assert N.dest.follow == "Anna Smith" and PF.Following() == "Anna Smith"
    assert "Routing to Anna Smith" in _prints(lua)[-1]
    # a few yards: the stop stays (no new route each step)
    lua.execute("AGPS_MEMBERS[1].x = 2305.0 AGPS_T = AGPS_T + 10")
    PF.Tick()
    assert _follow(ns)[0][:2] == (2300, 330)
    # far enough: moved, but not again within PF.MIN_SECONDS
    lua.execute("AGPS_MEMBERS[1].x = 2400.0")
    PF.Tick()
    assert _follow(ns)[0][:2] == (2400, 330)
    lua.execute("AGPS_MEMBERS[1].x = 2500.0 AGPS_T = AGPS_T + 1")
    PF.Tick()
    assert _follow(ns)[0][:2] == (2400, 330)
    lua.execute(f"AGPS_T = AGPS_T + {PF.MIN_SECONDS}")
    PF.Tick()
    assert _follow(ns)[0][:2] == (2500, 330)
    # another continent: at once
    lua.execute("AGPS_MEMBERS[1].cont = 1 AGPS_MEMBERS[1].x = 100.0")
    PF.Tick()
    assert _follow(ns)[0][:3] == (100, 330, 1)
    # kept over a /reload (the stop's field saved with it)
    N.Restore()
    assert N.stops[1].follow == "Anna Smith"


def test_reaching_them_holds_instead_of_finishing():
    lua, ns = _game()
    N, PF = ns.Nav, ns.PartyFollow
    PF.Start("Anna Smith")
    assert N.StaysOnArrival(N.dest)


def test_no_position_keeps_the_last_seen_spot_then_follows_again():
    lua, ns = _game()
    N, PF = ns.Nav, ns.PartyFollow
    PF.Start("Anna Smith")
    # in an instance: no position (UnitPosition nil), still in the group (their unit there)
    lua.execute("""
      AGPS_MEMBERS = {}
      UnitExists = function(u) return u == "party1" end
      UnitName = function(u) if u == "party1" then return "Anna", "Smith" end return "Tester" end
    """)
    PF.Tick()
    assert _follow(ns) == [(2300, 330, 0, "Anna Smith (last seen)", "Anna Smith")]
    said = len(_prints(lua))
    assert "last seen" in _prints(lua)[-1]
    PF.Tick()
    assert len(_prints(lua)) == said  # (said once)
    # back on the map: followed again, named again
    lua.execute("AGPS_MEMBERS = { { name = 'Anna Smith', cont = 0, x = 2600.0, y = 330.0 } } AGPS_T = AGPS_T + 30")
    PF.Tick()
    assert _follow(ns) == [(2600, 330, 0, "Anna Smith", "Anna Smith")]
    assert "on the map again" in _prints(lua)[-1]


def test_leaving_the_group_ends_it_and_a_route_change_ends_it():
    lua, ns = _game()
    N, PF = ns.Nav, ns.PartyFollow
    PF.Start("Anna Smith")
    lua.execute("AGPS_MEMBERS = {}")
    PF.Tick()
    assert PF.Following() == "Anna Smith"  # (a loading screen's moment: not yet)
    lua.execute(f"AGPS_T = AGPS_T + {PF.GONE_SECONDS}")
    PF.Tick()
    assert _follow(ns) == [] and PF.Following() is None
    assert "left your group" in _prints(lua)[-1]
    # the player sets another route: nothing follows any more
    lua.execute("AGPS_MEMBERS = { { name = 'Anna Smith', cont = 0, x = 2300.0, y = 330.0 } }")
    PF.Start("Anna Smith")
    N.SetDestination(-9000.0, 400.0, 0, "Somewhere else")
    lua.execute("AGPS_T = AGPS_T + 30 AGPS_MEMBERS[1].x = 2900.0")
    PF.Tick()
    assert [str(d.name) for d in N.stops.values()] == ["Somewhere else"] and PF.Following() is None


def test_someone_not_in_the_group_is_refused():
    lua, ns = _game()
    assert not ns.PartyFollow.Start("Nobody")
    assert ns.Nav.stops[1] is None
    assert "isn't in your group" in _prints(lua)[-1]


def test_the_slash_command():
    lua, ns = _game()
    lua.execute('SlashCmdList.AZEROTHGPS("routeto Anna")')
    assert ns.PartyFollow.Following() == "Anna Smith"
    lua.execute('SlashCmdList.AZEROTHGPS("routeto off")')
    assert ns.PartyFollow.Following() is None and ns.Nav.stops[1] is None
    # nothing named: the one member there is
    lua.execute('SlashCmdList.AZEROTHGPS("routeto")')
    assert ns.PartyFollow.Following() == "Anna Smith"
    # a unit token
    lua.execute("""
      UnitExists = function(u) return u == "party2" end
      UnitName = function(u) if u == "party2" then return "Anna", "Smith" end return "Tester" end
    """)
    ns.Nav.Clear()
    lua.execute('SlashCmdList.AZEROTHGPS("routeto party2")')
    assert ns.PartyFollow.Following() == "Anna Smith"


def test_the_member_question_routes_or_asks():
    lua, ns = _game()
    G = ns.GPS
    lua.execute("AGPS_ASKED = {} AGPS_NS.Import.AskForRoute = function(n) AGPS_ASKED[#AGPS_ASKED + 1] = n return true end")
    assert G.MemberChoice("Anna Smith")
    f = lua.eval("AGPS_NS.lastAsk")
    assert str(f.yes.GetText(f.yes)) == "Route to Them" and str(f.no.GetText(f.no)) == "Ask for Their Route"
    f.no.GetScript(f.no, "OnClick")(f.no)
    assert list(lua.eval("AGPS_ASKED").values()) == ["Anna Smith"] and ns.PartyFollow.Following() is None
    G.MemberChoice("Anna Smith")
    f = lua.eval("AGPS_NS.lastAsk")
    f.yes.GetScript(f.yes, "OnClick")(f.yes)
    assert ns.PartyFollow.Following() == "Anna Smith"
    assert len(list(lua.eval("AGPS_ASKED").values())) == 1


def test_the_map_icon_double_click_and_the_controllers_a():
    lua, ns = _game()
    G = ns.GPS
    lua.execute(f"AGPS_MEMBERS = {{ {{ name = 'Anna Smith', cont = 0, x = {PX + 20}, y = {PY}, class = 'MAGE' }} }}")
    ns.settings.gps.showParty = True
    assert G.DrawParty(PX, PY, 0, 1, 0) == 1  # (the map's party icons, as its redraw draws them)
    pins = [b for b in G.partyPins.values() if b._shown]
    assert len(pins) == 1 and pins[0].name == "Anna Smith"
    b = pins[0]
    assert b.wx == pytest.approx(PX + 20) and b.wy == pytest.approx(PY)
    b.GetScript(b, "OnDoubleClick")(b, "LeftButton")
    assert ns.PartyFollow.Following() == "Anna Smith"
    # the controller's A over it (Pad.IconAt: the icon under the crosshair, its double-click)
    ns.Nav.Clear()
    lua.execute(f"AGPS_NS.GPS.PadView = function() return {PX + 20}, {PY}, 0, 1 end")
    icon = ns.Pad.IconAt()
    assert icon is not None and icon.name == "Anna Smith"
    icon.GetScript(icon, "OnDoubleClick")(icon, "LeftButton")
    assert ns.PartyFollow.Following() == "Anna Smith"
