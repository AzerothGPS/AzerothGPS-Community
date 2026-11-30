"""The flight's own info with no route followed, and Request Stop (1.4.4, Kooki3z: "when canceling or pausing route on a
flight, still show the rest of the flight duration, destination, and ETA with blue flight arrow until player lands, also
during flights, consider a player uses "Request Stop" which stops the flight on the next stop").

On a flight with the route cleared or paused (or none set, the flight picked on the flight map) the arrow window keeps
"Flying to <flight master>", "lands in" and the clock time it lands at, the arrow up and blue, until landing; nothing is
worked out again for it. Request Stop (the game's TaxiRequestEarlyLanding, hooked) lands at the next flight master on
the flight's way: that one is shown, its own time, and a route goes on from there."""

import pytest

TARREN_MILL, UNDERCITY = "Tarren Mill, Hillsbrad", "Undercity, Tirisfal"
SENTINEL_HILL, STORMWIND, MENETHIL = "Sentinel Hill, Westfall", "Stormwind, Elwynn", "Menethil Harbor, Wetlands"
BLUE = "0.60,0.80,1.00"

# (the game's functions the files hook as they load: the flight map's click and Request Stop)
HOOKS = ("AGPS_HOOKS = {}\n"
         "TakeTaxiNode = function() end\n"
         "TaxiRequestEarlyLanding = function() end\n"
         "hooksecurefunc = function(name, fn) AGPS_HOOKS[name] = fn end\n")


def _masters(lua):
    out = {}
    for p in lua.eval("AGPS_NS.Pois[0]").values():
        if p[1] == 1:
            out[p[4]] = (p[5], p[2], p[3])
    return out


def _session(faction, names, hops=None):
    """The addon loaded as a `faction` character, the flight map open at names[0] (slot 1) with names[1:] in slots 2...;
    `hops`: { slot: [slots it stops over to it, its own last] } the game's flight map routes (GetNumRoutes)."""
    pytest.importorskip("lupa.lua51")
    from azerothgps.gameharness import start
    pre = ("AGPS_ST = 50000; GetServerTime = function() return AGPS_ST end; "
           "UnitOnTaxi = function() return false end; "
           f'UnitFactionGroup = function() return "{faction}", "{faction}" end\n')
    lua, ns = start(saved=pre, pre=HOOKS)
    ns.Nav.FUN = False
    masters = _masters(lua)
    nodes = ", ".join(f"{{ nodeID = {masters[n][0]}, slotIndex = {i + 1}, state = {0 if i == 0 else 1}, name = '{n}' }}"
                      for i, n in enumerate(names))
    lua.execute(f"""
      NumTaxiNodes = function() return {len(names)} end
      TaxiNodeGetType = function(i) return i == 1 and 'CURRENT' or 'REACHABLE' end
      AGPS_TAXI_NAMES = {{ {", ".join(repr(n) for n in names)} }}
      TaxiNodeName = function(i) return AGPS_TAXI_NAMES[i] end
      GetTaxiMapID = function() return 1415 end
      C_TaxiMap.GetAllTaxiNodes = function() return {{ {nodes} }} end
    """)
    if hops:
        lua.execute("AGPS_ROUTES = {" + ", ".join(f"[{s}] = {{ {', '.join(map(str, h))} }}" for s, h in hops.items())
                    + "}\nGetNumRoutes = function(slot) return AGPS_ROUTES[slot] and #AGPS_ROUTES[slot] or 1 end\n"
                    "TaxiGetNodeSlot = function(slot, i) return AGPS_ROUTES[slot] and AGPS_ROUTES[slot][i] or slot end")
    cdb = ns.CharDB()
    cdb.faction = faction
    known = "".join(f"{{ nodeID = {m[0]}, known = true }}, " for m in masters.values())
    cdb.taxiNodes = lua.eval(f"{{ [1415] = {{ nodes = {{ {known} }} }} }}")
    ns.Nav.FlightsChanged()
    return lua, ns, masters


def _board(lua, ns, masters, at, slot, stop=None, learned=None):
    """At flight master `at`, the route to `stop` set (or none), slot `slot` clicked on the flight map, taken off."""
    if learned:
        a, b, secs = learned
        ns.CharDB().flights[f"{a} > {b}"] = lua.eval(f"{{ from = '{a}', to = '{b}', seconds = {secs}, samples = 1 }}")
        ns.Nav.FlightsChanged()
    _, x, y = masters[at]
    lua.execute(f"AGPS_MAP = 1424; AGPS_POS = {{ {x}, {y}, 0 }}; AGPS_T = 1000")
    if stop:
        ns.Nav.SetStops(lua.eval(f"{{ {{ x = {stop[0]}, y = {stop[1]}, cont = 0 }} }}"), False, "red")
    _tick(lua, ns, 10)
    lua.eval("AGPS_HOOKS.TakeTaxiNode")(slot)
    lua.execute("UnitOnTaxi = function() return true end")
    return x, y


def _tick(lua, ns, n=1, step=0.5):
    arrow = lua.globals().AzerothGPSArrow
    for _ in range(n):
        lua.execute(f"AGPS_T = AGPS_T + {step}; AGPS_ST = AGPS_ST + {step}")
        ns.GPS.Update()
        arrow._scripts.OnUpdate(arrow, 1)


def _fly(lua, ns, x, y, to, seconds, frac=0.004, step=0.5):
    """Carried towards (to) for `seconds`, everything looked at each step. The player's (x, y)."""
    tx, ty = to
    for _ in range(int(seconds / step)):
        x += (tx - x) * frac
        y += (ty - y) * frac
        lua.execute(f"AGPS_POS = {{ {x}, {y}, 0 }}")
        _tick(lua, ns, 1, step)
    return x, y


def _lines(ns):
    A = ns.Arrow
    return [str(A.line1._text or "")] + [str(w._text or "") for w in _dir_lines(ns)]


def _dir_lines(ns):
    l1 = ns.Arrow.line1
    return [w for w in l1._parent._children.values() if w is not l1 and w._text is not None] \
        if hasattr(l1._parent, "_children") and l1._parent._children else []


def _arrow_text(lua):
    return " | ".join(str(w._text) for w in lua.eval("AGPS_WIDGETS").values()
                      if w._text and w._parent is not None and w._parent._name == "AzerothGPSDirections")


def _land(lua, ns, masters, at):
    _, x, y = masters[at]
    lua.execute(f"UnitOnTaxi = function() return false end; AGPS_POS = {{ {x}, {y}, 0 }}")
    _tick(lua, ns, 4)


def _assert_flight_shown(lua, ns, to, paused=False):
    text = _arrow_text(lua)
    assert f"Flying to {to}" in text and "lands in" in text and "Lands at" in text, text
    if paused:
        assert "Routing is paused" in text, text
    assert str(ns.Arrow.arrowTex._vc) == BLUE  # (the flight's blue arrow, up)
    assert lua.globals().AzerothGPSArrow._alpha != 0 and lua.globals().AzerothGPSDirections._alpha != 0
    status = ns.Nav.Status(*[v for v in (lua.eval("AGPS_POS")[1], lua.eval("AGPS_POS")[2])], 0)
    assert status and f"Flying to {to}" in status, status


@pytest.mark.parametrize("how", ["clear", "pause"])
def test_clearing_or_pausing_on_a_flight_keeps_its_info_and_blue_arrow_until_landing(how):
    lua, ns, masters = _session("Horde", [TARREN_MILL, UNDERCITY])
    x, y = _board(lua, ns, masters, TARREN_MILL, 2, stop=(-35.0, -935.0), learned=(TARREN_MILL, UNDERCITY, 400))
    uc = masters[UNDERCITY][1:]
    x, y = _fly(lua, ns, x, y, uc, 60)
    r = ns.Nav.route
    assert r and r.flying and r.flying.to == UNDERCITY  # (the routed flight, as before)
    left = r.flying.seconds
    if how == "clear":
        assert ns.GPS.ClearRoute()
    else:
        assert ns.Nav.SetPaused(True, "manual")
    v = ns.Nav.Version()
    x, y = _fly(lua, ns, x, y, uc, 20)
    _assert_flight_shown(lua, ns, UNDERCITY, paused=how == "pause")
    fi = ns.Nav.FlightInfo(x, y, 0)
    assert fi.seconds == pytest.approx(left - 20, abs=1.5)  # (the same countdown as the routed flight's)
    assert ns.Nav.route is None and ns.Nav.Version() == v  # (nothing worked out again for it)
    _land(lua, ns, masters, UNDERCITY)
    assert ns.Nav.FlightInfo(*masters[UNDERCITY][1:], 0) is None
    if how == "clear":  # (landed, no route: the arrow window hidden, as before)
        assert lua.globals().AzerothGPSDirections._alpha == 0
        assert ns.Nav.Status(*masters[UNDERCITY][1:], 0) is None
    else:  # (still paused: "Routing is paused" and the stop, as before)
        text = _arrow_text(lua)
        assert "Routing is paused" in text and "Flying to" not in text, text
        assert ns.Nav.route is None
    assert ns.CharDB().flights[f"{TARREN_MILL} > {UNDERCITY}"].samples == 2  # (its time learned, as always)


@pytest.mark.parametrize("style", ["classic", "3d"])
def test_a_flight_with_no_route_at_all_shows_its_info(style):
    lua, ns, masters = _session("Horde", [TARREN_MILL, UNDERCITY])
    ns.settings.gps.arrowStyle = style
    ns.Arrow.ApplyStyle()
    assert ns.Arrow.styleShown == style
    x, y = _board(lua, ns, masters, TARREN_MILL, 2)
    _fly(lua, ns, x, y, masters[UNDERCITY][1:], 10)
    _assert_flight_shown(lua, ns, UNDERCITY)
    assert ns.Nav.route is None


def test_a_routed_flight_is_as_before():
    lua, ns, masters = _session("Horde", [TARREN_MILL, UNDERCITY])
    x, y = _board(lua, ns, masters, TARREN_MILL, 2, stop=(-35.0, -935.0), learned=(TARREN_MILL, UNDERCITY, 400))
    _fly(lua, ns, x, y, masters[UNDERCITY][1:], 30)
    text = _arrow_text(lua)
    assert f"Flying to {UNDERCITY}" in text and "lands in" in text and "Lands at" not in text, text
    assert str(ns.Arrow.arrowTex._vc) == BLUE
    assert ns.Nav.route.flying.seconds == pytest.approx(400 - 30, abs=1.5)


def _request_stop(lua, ns):
    lua.eval("AGPS_HOOKS.TaxiRequestEarlyLanding")()
    _tick(lua, ns, 1)


@pytest.mark.parametrize("game_hops", [True, False], ids=["flight-map-hops", "network-hops"])
@pytest.mark.parametrize("routed", [True, False], ids=["routed", "no-route"])
def test_request_stop_lands_at_the_next_flight_master_on_the_way(game_hops, routed):
    lua, ns, masters = _session("Alliance", [SENTINEL_HILL, STORMWIND, MENETHIL],
                                hops={3: [2, 3]} if game_hops else None)
    stop = (-3792.3, -783.3) if routed else None  # (Menethil's)
    x, y = _board(lua, ns, masters, SENTINEL_HILL, 3, stop=stop)
    f = ns.Taxi.Current()
    assert f.to == MENETHIL
    if game_hops:
        assert list(f.hops.values()) == [masters[n][0] for n in (SENTINEL_HILL, STORMWIND, MENETHIL)]
    sw = masters[STORMWIND][1:]
    x, y = _fly(lua, ns, x, y, sw, 20)  # (on the way to Stormwind, over it to Menethil)
    full_left = ns.Nav.route.flying.seconds if routed else ns.Nav.FlightInfo(x, y, 0).seconds
    if routed:
        assert ns.Nav.route.flying.to == MENETHIL
    _request_stop(lua, ns)
    f = ns.Taxi.Current()
    assert (f.to, f.early, f.fullTo) == (STORMWIND, "next", MENETHIL)
    assert ns.CharDB().flying.to == STORMWIND  # (kept for a /reload in the air)
    _tick(lua, ns, 2)
    text = _arrow_text(lua)
    assert f"Flying to {STORMWIND}" in text and MENETHIL not in text.split("|")[0], text
    assert str(ns.Arrow.arrowTex._vc) == BLUE
    # (its own time: what's left to Stormwind, under the whole flight's)
    left = ns.Nav.route.flying.seconds if routed else ns.Nav.FlightInfo(x, y, 0).seconds
    dist = ((sw[0] - x) ** 2 + (sw[1] - y) ** 2) ** 0.5
    assert left >= dist / (ns.Nav.FLIGHT_SPEED * ns.Nav.FlightSpeedFactor()) - 1
    assert left < full_left - 10, (left, full_left)
    if routed:
        assert ns.Nav.route.flying.to == STORMWIND
        assert ns.Nav.route.legs[1].ride[10] == STORMWIND
    # (a second Request Stop changes nothing)
    _request_stop(lua, ns)
    assert ns.Taxi.Current().to == STORMWIND
    # landed at Stormwind: cleared; a route goes on from there, its time not learned as Sentinel Hill > Menethil's
    _land(lua, ns, masters, STORMWIND)
    assert ns.Taxi.Current() is None and ns.CharDB().flying is None
    assert ns.Nav.FlightInfo(*sw, 0) is None
    flights = ns.CharDB().flights
    assert flights[f"{SENTINEL_HILL} > {MENETHIL}"] is None and flights[f"{SENTINEL_HILL} > {STORMWIND}"] is None
    if routed:
        _tick(lua, ns, 6)
        r = ns.Nav.route
        assert r and not r.flying, "the route didn't go on from Stormwind"
    else:
        assert ns.Nav.route is None


def test_request_stop_where_the_next_flight_master_cant_be_told():
    # (a flight not picked on the flight map, a quest's: where it lands isn't known, nor its stops)
    lua, ns, masters = _session("Horde", [TARREN_MILL, UNDERCITY])
    _, x, y = masters[TARREN_MILL]
    lua.execute(f"AGPS_MAP = 1424; AGPS_POS = {{ {x}, {y}, 0 }}; AGPS_T = 1000; UnitOnTaxi = function() return true end")
    _tick(lua, ns, 4)
    assert ns.Nav.FlightInfo(x, y, 0) is None  # (nothing known to show)
    _request_stop(lua, ns)
    _tick(lua, ns, 2)
    text = _arrow_text(lua)
    assert "Flying to the next stop" in text and "landing time unknown" in text, text
    assert "Lands at" not in text
    assert str(ns.Arrow.arrowTex._vc) == BLUE


def test_request_stop_on_the_last_leg_changes_nothing():
    lua, ns, masters = _session("Alliance", [SENTINEL_HILL, STORMWIND, MENETHIL], hops={3: [2, 3]})
    x, y = _board(lua, ns, masters, SENTINEL_HILL, 3)
    # (past Stormwind, on its way to Menethil)
    _, sx, sy = masters[STORMWIND]
    _, mx, my = masters[MENETHIL]
    x, y = sx + (mx - sx) * 0.3, sy + (my - sy) * 0.3
    lua.execute(f"AGPS_POS = {{ {x}, {y}, 0 }}")
    _tick(lua, ns, 2)
    _request_stop(lua, ns)
    f = ns.Taxi.Current()
    assert (f.to, f.early) == (MENETHIL, "last")
    assert f"Flying to {MENETHIL}" in _arrow_text(lua)
