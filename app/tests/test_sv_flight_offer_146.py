"""Is This Elwynn? offered on a flight (1.4.6, item 218, Kooki3z 2026-12-03: "When boarding a flight, if player has
Streetview installed, take over directions or route steps with a 10 sec countdown question to play a round of Is this
Elwynn with a play button. If pressed start 1 round with bots normal difficulty").

As a flight takes off, with StreetView's public API there (AzerothGPS_StreetView.StartRound, StreetView 1.0.10) and able
to start a game: the directions say "Play a round of Is This Elwynn?" with the seconds left and a Play button for 10 s.
Play starts one round against bots at Normal. At 0, landed, in combat or the player's route changed: the directions as
before. Once a flight; never in combat; Options' "Offer Is This Elwynn? on flights" (on by default) turns it off. Without
StreetView, or an older one with no API: nothing offered. The whole addon (gameharness), the flight map as
test_flight_info_no_route.py."""

import pytest

pytest.importorskip("lupa.lua51")

import test_flight_info_no_route as F  # noqa: E402

OFFER = "Play a round of Is This Elwynn?"


def _sv(lua, api=True, can=True):
    """A stand-in for StreetView's public API (api=False: an older StreetView, its global with no StartRound)."""
    lua.execute(f"""
      AGPS_SV_CALLS = {{}}
      AzerothGPS_StreetView = {{ API = 1 }}
      if {str(api).lower()} then
        AzerothGPS_StreetView.CanStartRound = function() if {str(can).lower()} then return true end return false, "busy" end
        AzerothGPS_StreetView.StartRound = function(o)
          AGPS_SV_CALLS[#AGPS_SV_CALLS + 1] = {{ rounds = o.rounds, bots = o.bots, difficulty = o.difficulty }}
          return true
        end
      end
    """)


def _session(**sv):
    lua, ns, masters = F._session("Alliance", [F.SENTINEL_HILL, F.STORMWIND, F.MENETHIL])
    lua.execute("InCombatLockdown = function() return AGPS_FIGHT == true end")
    if sv.get("installed", True):
        _sv(lua, sv.get("api", True), sv.get("can", True))
    return lua, ns, masters


def _take_off(lua, ns, masters, stop=None):
    x, y = F._board(lua, ns, masters, F.SENTINEL_HILL, 3, stop)
    F._tick(lua, ns, 1)
    return x, y


def _text(ns):
    A = ns.Arrow
    return str(A.line1._text or ""), str(A.line2._text or "")


def _button(ns):
    b = ns.Arrow.svPlayButton
    return b if b is not None and b._shown else None


def test_a_flight_taking_off_offers_a_round_and_play_starts_one_against_bots_at_normal():
    lua, ns, masters = _session()
    _take_off(lua, ns, masters)
    top, under = _text(ns)
    assert OFFER in top and "One round against bots, Normal (10 s)" in under
    b = _button(ns)
    assert b is not None and str(b._text) == "Play"
    assert str(ns.Arrow.arrowTex._vc) == F.BLUE  # (the arrow as on the flight)
    F._tick(lua, ns, 6)  # (counting down: 3 s)
    assert "(7 s)" in _text(ns)[1]
    b._scripts.OnClick(b, "LeftButton")
    calls = lua.eval("AGPS_SV_CALLS")
    assert len(calls) == 1 and calls[1].rounds == 1 and calls[1].bots is True and calls[1].difficulty == "normal"
    F._tick(lua, ns, 1)
    assert OFFER not in _text(ns)[0] and _button(ns) is None


def test_at_zero_the_directions_come_back_and_it_s_offered_once_a_flight():
    lua, ns, masters = _session()
    _take_off(lua, ns, masters)
    assert OFFER in _text(ns)[0]
    F._tick(lua, ns, 21)  # (10 s and more)
    assert OFFER not in _text(ns)[0] and _button(ns) is None
    assert "Flying to" in F._arrow_text(lua)
    F._tick(lua, ns, 10)
    assert OFFER not in _text(ns)[0]  # (once a flight)
    assert len(lua.eval("AGPS_SV_CALLS")) == 0


def test_the_player_s_route_change_ends_it():
    lua, ns, masters = _session()
    _, mx, my = masters[F.MENETHIL]
    _take_off(lua, ns, masters, (mx + 40, my))  # (a route on, its flight taken)
    assert OFFER in _text(ns)[0]
    ns.Nav.Clear()  # (the player's: the route cleared)
    F._tick(lua, ns, 1)
    assert OFFER not in _text(ns)[0] and _button(ns) is None


@pytest.mark.parametrize("why", ["no streetview", "an older streetview", "can't start now", "option off", "in combat"])
def test_no_offer(why):
    sv = {"no streetview": {"installed": False}, "an older streetview": {"api": False},
          "can't start now": {"can": False}}.get(why, {})
    lua, ns, masters = _session(**sv)
    if why == "option off":
        ns.settings.gps.svFlightOffer = False
    if why == "in combat":
        lua.execute("AGPS_FIGHT = true")
    _take_off(lua, ns, masters)
    F._tick(lua, ns, 2)
    assert OFFER not in _text(ns)[0] and _button(ns) is None
    assert "Flying to" in F._arrow_text(lua)


def test_combat_ends_an_offer_on_screen():
    lua, ns, masters = _session()
    _take_off(lua, ns, masters)
    assert OFFER in _text(ns)[0]
    lua.execute("AGPS_FIGHT = true")
    F._tick(lua, ns, 1)
    assert OFFER not in _text(ns)[0] and _button(ns) is None


def test_the_option_is_on_by_default_and_tagged_new():
    lua, ns, _ = _session()
    assert ns.settings.gps.svFlightOffer is not False
    assert ns.Options.NEW_TAGS["svFlightOffer"] == "1.4.6"


# The Play button in the first-run setup's gold look (1.4.6, Kooki3z 2026-12-03: "for the play button for is this elwynn
# on a flight, make it the same button theme we use for setup"): Setup.lua's own button (S.GoldButton, S.SkinGold), the
# forward one's look as the setup's Next; as wide as its text (90 at least), 22 high, inside the directions panel.
def test_the_play_button_wears_the_setup_s_gold_look():
    lua, ns, masters = _session()
    _take_off(lua, ns, masters)
    b = _button(ns)
    assert b is not None and str(b._text) == "Play"
    assert b.agpsGold and b.agpsPrimary and b.agpsBg is not None and len(b.agpsEdge) == 4
    assert str(b.agpsGoldState) == "primary"
    assert b._scripts.OnEnter is not None  # (brighter under the mouse, as the setup's)
    b._scripts.OnEnter(b)
    assert b.agpsHover
    b._scripts.OnLeave(b)
    assert lua.eval("AGPS_NS.Arrow.svPlayButton:GetParent() == AGPS_NS.Arrow.dir")  # (in the directions panel, under the countdown)


def _pad(lua, used=True):
    """A controller connected (test_controller's fake pad); `used`: its input seen (the game's GAME_PAD_ACTIVE_CHANGED)."""
    import test_controller as C
    lua.execute(C.PAD_STUBS)
    if used:
        _pad_event(lua, "GAME_PAD_ACTIVE_CHANGED", "true")


def _pad_event(lua, event, arg="nil"):
    lua.execute(f"AzerothGPSPadOwner._scripts.OnEvent(AzerothGPSPadOwner, '{event}', {arg})")


@pytest.mark.parametrize("map_open", [True, False])
def test_a_controller_s_a_plays_and_lets_go_after(map_open):
    lua, ns, masters = _session()
    if not map_open:  # (the map closed: A ours, an override binding as the setup's; open: the map's Yes)
        lua.execute("AzerothGPSFrame:Hide()")
    _pad(lua)
    _take_off(lua, ns, masters)
    assert bool(ns.Pad.bound) == map_open and bool(ns.Arrow.svPadBound) != map_open
    # (the pad's own first-use question, a button for Show/Hide GPS waited for: answered, A then the offer's)
    lua.execute("if AGPS_NS.Pad.Capturing() then AGPS_NS.Pad.CancelCapture() end; "
                "if AGPS_NS.lastAsk then AGPS_NS.lastAsk:Hide() end")
    b = _button(ns)
    assert b is not None and str(b._text) != "Play" and "Play" in str(b._text)  # (the pad's A shown on it)
    assert lua.eval("AGPS_BINDS.PAD1") is not None
    assert lua.eval("AGPS_PRESS")("PAD1", True)
    calls = lua.eval("AGPS_SV_CALLS")
    assert len(calls) == 1 and calls[1].rounds == 1 and calls[1].bots is True and calls[1].difficulty == "normal"
    F._tick(lua, ns, 1)
    assert _button(ns) is None
    assert lua.eval("AGPS_BINDS.PAD1") is None or ns.Pad.bound  # (ours gone; the map's own, if it's open)


def test_a_controller_s_a_lets_go_at_zero_and_before_combat():
    lua, ns, masters = _session()
    _pad(lua)
    _take_off(lua, ns, masters)
    assert lua.eval("AGPS_BINDS.PAD1") is not None
    F._tick(lua, ns, 21)
    assert _button(ns) is None and len(lua.eval("AGPS_SV_CALLS")) == 0
    assert lua.eval("AGPS_BINDS.PAD1") is None or ns.Pad.bound
    lua2, ns2, masters2 = _session()
    _pad(lua2)
    _take_off(lua2, ns2, masters2)
    ns2.Pad.Clear()  # (PLAYER_REGEN_DISABLED: before the lockdown)
    assert lua2.eval("AGPS_BINDS.PAD1") is None


# The pad's A on the button, and A taken, only with a controller detected (Kooki3z 2026-12-03: "the controller icon
# should only be displayed if a controller is detected"): its input seen, as the map's own pad hints (Pad.used); a
# client that reports a device with none in use (Pad.Device alone) shows "Play". Live while the offer is up.
@pytest.mark.parametrize("how", ["a device reported, no controller input", "no device"])
def test_no_controller_detected_the_button_reads_play_and_a_is_not_taken(how):
    lua, ns, masters = _session()
    _pad(lua, used=False)
    if how == "no device":
        lua.execute("AGPS_PAD.id = -1")
    _take_off(lua, ns, masters)
    b = _button(ns)
    assert b is not None and str(b._text) == "Play"
    assert lua.eval("AGPS_BINDS.PAD1") is None or ns.Pad.bound


def test_a_controller_connecting_and_going_while_the_offer_is_up():
    lua, ns, masters = _session()
    _pad(lua, used=False)
    _take_off(lua, ns, masters)
    b = _button(ns)
    assert str(b._text) == "Play"
    _pad_event(lua, "GAME_PAD_ACTIVE_CHANGED", "true")  # (the controller picked up)
    F._tick(lua, ns, 1)
    assert str(b._text) != "Play" and "Play" in str(b._text)
    assert lua.eval("AGPS_BINDS.PAD1") is not None
    _pad_event(lua, "GAME_PAD_DISCONNECTED")
    F._tick(lua, ns, 1)
    assert str(b._text) == "Play" and _button(ns) is not None
    assert lua.eval("AGPS_BINDS.PAD1") is None or ns.Pad.bound
