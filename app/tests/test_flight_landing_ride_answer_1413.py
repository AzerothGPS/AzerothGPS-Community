"""On a flight, the way on from the landing is its own, not the stop's ride answer from where the flight was boarded
(1.4.13).

Kooki3z 2026-12-15 (Horde, a 1.4.13 test build), on a flight to Freewind Post with his stop at the top of the Great
Lift: "why tell me to fly to freewind post, then back to camp taurajo then run down?" From Freewind Post the way is
the walk to the Great Lift and the ride up, about 4 minutes.

On a flight the route on from the landing (Nav's RideOn) is worked out in the background. Its ride check for the
landing's square was still queued, and RideInstead fell back to the stop's last answer, "rides". That answer had been
worked out at the boarding spot, where the ride (the flight to Freewind) did win. With no plan kept for it, the
landing took its own plan with a ride wanted: the flight on to Camp Taurajo and a walk back south. With the boarding
spot's plan kept, it walked from the landing back to the boarding flight master to fly to Freewind again. Once the
landing's own check said "walk", the route on stayed as it was until landing.

Now a ride's landing uses its own square's answer only, the plan's own way meanwhile, and the way on is worked out
again until that answer is in."""

import pytest

FREEWIND, TAURAJO, THUNDER_BLUFF = ("Freewind Post, Thousand Needles", "Camp Taurajo, The Barrens",
                                    "Thunder Bluff, Mulgore")
LIFT_TOP_STOP = (-4614.0, -1852.4)  # (Brave Moonhorn, up by the Great Lift's top)

HOOKS = ("AGPS_HOOKS = {}\n"
         "TakeTaxiNode = function() end\n"
         "TaxiRequestEarlyLanding = function() end\n"
         "hooksecurefunc = function(name, fn) AGPS_HOOKS[name] = fn end\n")


def _session(board_at):
    pytest.importorskip("lupa.lua51")
    from azerothgps.gameharness import start
    pre = ("AGPS_ST = 50000; GetServerTime = function() return AGPS_ST end; "
           'UnitOnTaxi = function() return false end; UnitFactionGroup = function() return "Horde", "Horde" end\n')
    lua, ns = start(saved=pre, pre=HOOKS)
    ns.Nav.FUN = False
    masters = {}
    for p in lua.eval("AGPS_NS.Pois[1]").values():
        if p[1] == 1:
            masters[p[4]] = (p[5], p[2], p[3])
    names = [board_at, FREEWIND] + [n for n in (TAURAJO, THUNDER_BLUFF) if n != board_at]
    nodes = ", ".join(f"{{ nodeID = {masters[n][0]}, slotIndex = {i + 1}, state = {0 if i == 0 else 1}, "
                      f"name = [[{n}]] }}" for i, n in enumerate(names))
    lua.execute(f"""
      NumTaxiNodes = function() return {len(names)} end
      TaxiNodeGetType = function(i) return i == 1 and 'CURRENT' or 'REACHABLE' end
      AGPS_TAXI_NAMES = {{ {", ".join("[[" + n + "]]" for n in names)} }}
      TaxiNodeName = function(i) return AGPS_TAXI_NAMES[i] end
      GetTaxiMapID = function() return 1414 end
      C_TaxiMap.GetAllTaxiNodes = function() return {{ {nodes} }} end
    """)
    cdb = ns.CharDB()
    cdb.faction = "Horde"
    known = "".join(f"{{ nodeID = {masters[n][0]}, known = true }}, " for n in names)
    cdb.taxiNodes = lua.eval(f"{{ [1414] = {{ nodes = {{ {known} }} }} }}")
    ns.Nav.FlightsChanged()
    return lua, ns, masters


def _tick(lua, ns, n=1, step=0.5):
    arrow = lua.globals().AzerothGPSArrow
    pump = lua.eval("function(R) local n = 0 while R.HasWork() and n < 200 do "
                    "R.Pump(math.huge, function() return 0 end) n = n + 1 end end")
    for _ in range(n):
        lua.execute(f"AGPS_T = AGPS_T + {step}; AGPS_ST = AGPS_ST + {step}")
        ns.GPS.Update()
        arrow._scripts.OnUpdate(arrow, 1)
        if ns.Router.WARM and not ns.Router.SYNC_WALKS:
            pump(ns.Router)  # (the game's background jobs, run between looks)


def _flights(ns, r):
    """The route's rides after the one flown: [(from, to), ...]."""
    out = []
    for si in range(1, len(r.stretches) + 1):
        st = r.stretches[si]
        legs = st.legs if st else None
        for li in range(1, len(legs) + 1 if legs else 1):
            leg = legs[li]
            if leg.ride is not None and leg.ride[8] == "flight" and not leg.ride.flying:
                out.append((str(leg.ride[9]), str(leg.ride[10])))
    return out


def _lift_up(ns, r):
    R = ns.Router
    for p in range(1, len(r.parts) + 1):
        kinds = r.parts[p].kinds
        if kinds and R.KIND_LIFT_UP in list(kinds.values()):
            return True
    return False


@pytest.mark.parametrize("board_at", [THUNDER_BLUFF, TAURAJO])
def test_on_the_flight_to_freewind_the_way_on_rides_the_great_lift_not_another_flight(board_at):
    lua, ns, masters = _session(board_at)
    _, x, y = masters[board_at]
    lua.execute(f"AGPS_MAP = 1413; AGPS_LEVEL = 31; AGPS_POS = {{ {x}, {y}, 1 }}; AGPS_T = 1000")
    ns.Nav.SetStops(lua.eval(f"{{ {{ x = {LIFT_TOP_STOP[0]}, y = {LIFT_TOP_STOP[1]}, cont = 1 }} }}"), False, "red")
    _tick(lua, ns, 30)
    # (the game's way from here on: the searches and the ride checks in the background)
    ns.Router.WARM, ns.Router.SYNC_WALKS = True, False
    lua.eval("AGPS_HOOKS.TakeTaxiNode")(2)
    lua.execute("UnitOnTaxi = function() return true end")
    _, fx, fy = masters[FREEWIND]
    for _ in range(40):
        x += (fx - x) * 0.03
        y += (fy - y) * 0.03
        lua.execute(f"AGPS_POS = {{ {x}, {y}, 1 }}")
        _tick(lua, ns)
    r = ns.Nav.route
    assert r is not None and r.flying is not None and r.flying.to == FREEWIND
    steps = str(ns.Nav.StepsText(99))
    assert _flights(ns, r) == [], steps  # (was: on to Camp Taurajo, or back to the boarding flight master)
    assert "Take the flight" not in steps, steps
    assert _lift_up(ns, r), steps  # (up the Great Lift)
    # (landed: the same way, walked from Freewind Post)
    lua.execute(f"UnitOnTaxi = function() return false end; AGPS_POS = {{ {fx}, {fy}, 1 }}; AGPS_MAP = 1441")
    _tick(lua, ns, 10)
    r = ns.Nav.route
    steps = str(ns.Nav.StepsText(99))
    assert r is not None and r.flying is None and _flights(ns, r) == [] and _lift_up(ns, r), steps


def test_standing_at_freewind_post_the_way_up_is_the_great_lift():
    lua, ns, masters = _session(FREEWIND)
    _, x, y = masters[FREEWIND]
    lua.execute(f"AGPS_MAP = 1441; AGPS_LEVEL = 31; AGPS_POS = {{ {x}, {y}, 1 }}; AGPS_T = 1000")
    ns.Nav.SetStops(lua.eval(f"{{ {{ x = {LIFT_TOP_STOP[0]}, y = {LIFT_TOP_STOP[1]}, cont = 1 }} }}"), False, "red")
    _tick(lua, ns, 40)
    r = ns.Nav.route
    steps = str(ns.Nav.StepsText(99))
    assert r is not None and _flights(ns, r) == [] and _lift_up(ns, r), steps
