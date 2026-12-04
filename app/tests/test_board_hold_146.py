"""At a ride's boarding the arrow holds blue (1.4.6, item 216, Kooki3z 2026-12-03: "do the same thing with the arrived
paused blue arrow for routes boarding a flight at the flight master, arrow still spins within 2yds of the flight
master"). The walk ahead ending at a flight, zeppelin, boat or tram and the player within Arrow.BOARD_HOLD_YD of its end:
the Arrived look (held, the flight's blue, not turned), "Talk to the flight master" / "Board the zeppelin" under it, the
boarding's words on top; walked off past BOARD_HOLD_LEAVE_YD, the arrow leads again. The whole addon (gameharness), the
flight map's known flight masters as test_flight_info_no_route.py."""

import math

import pytest

pytest.importorskip("lupa.lua51")

import test_flight_info_no_route as F  # noqa: E402

BLUE = "0.60,0.80,1.00"


def _rotations(lua):
    lua.execute("""
      AGPS_ROTS = 0
      local t = AGPS_NS.Arrow.arrowTex
      t.SetRotation = function(s, r) s._rot = r AGPS_ROTS = AGPS_ROTS + 1 end
    """)


def _walk_end(ns):
    p, _ = ns.Turns.Ahead(ns.Nav.route, "x")
    n = len(p.pts)
    return p, float(p.pts[n - 1]), float(p.pts[n])


def _round(lua, ns, ex, ey, cont, yd):
    """Walked round the boarding at `yd` yards: the arrow's turns counted, what's shown at the last spot."""
    lua.execute("AGPS_ROTS = 0")
    for k in range(8):
        a = k * math.pi / 4
        lua.execute(f"AGPS_POS = {{ {ex + yd * math.cos(a)}, {ey + yd * math.sin(a)}, {cont} }}")
        F._tick(lua, ns, 2)
    A = ns.Arrow
    under = str(A.distText._text or "") if A.distText._shown else ""
    return int(lua.eval("AGPS_ROTS")), under, str(A.arrowTex._vc), str(A.line1._text or "")


@pytest.fixture(scope="module")
def flight():
    lua, ns, masters = F._session("Alliance", [F.SENTINEL_HILL, F.STORMWIND, F.MENETHIL])
    _rotations(lua)
    return lua, ns, masters


def test_at_the_flight_master_the_arrow_holds_blue_and_says_talk_to_the_flight_master(flight):
    lua, ns, masters = flight
    _, x, y = masters[F.SENTINEL_HILL]
    _, mx, my = masters[F.MENETHIL]
    lua.execute(f"AGPS_MAP = 1424; AGPS_POS = {{ {x + 30}, {y}, 0 }}; AGPS_T = 1000")
    ns.Nav.SetStops(lua.eval(f"{{ {{ x = {mx + 30}, y = {my}, cont = 0 }} }}"), False, "red")
    F._tick(lua, ns, 10)
    p, ex, ey = _walk_end(ns)
    assert p.ends == "ride" and p.ride[8] == "flight"
    # (on the way: led there, turning)
    rots, under, color, top = _round(lua, ns, ex, ey, 0, 12)
    assert rots > 0 and color != BLUE and "Talk to the flight master" not in under
    # (at the flight master, 1-2 yd: held, not turning round and round)
    for yd in (2, 1, 0.3):
        rots, under, color, top = _round(lua, ns, ex, ey, 0, yd)
        assert rots == 0, f"the arrow turned {rots} times {yd} yd from the flight master"
        assert "Talk to the flight master" in under and color == BLUE
        assert top == "Board the flight to Menethil Harbor, Wetlands"
    # (its talk range: still held at 4.5 yd)
    rots, under, _, _ = _round(lua, ns, ex, ey, 0, 4.5)
    assert rots == 0 and "Talk to the flight master" in under
    # (walked off: led again)
    rots, under, color, _ = _round(lua, ns, ex, ey, 0, 12)
    assert rots > 0 and color != BLUE and "Talk to the flight master" not in under
    ns.Nav.Clear()


def test_at_the_zeppelin_tower_the_arrow_holds_blue_too():
    lua, ns, _ = F._session("Horde", [])
    _rotations(lua)
    # (Durotar's tower to Tirisfal: Jaggedswine Farm's dock, the stop by Brill)
    lua.execute("AGPS_MAP = 1411; AGPS_POS = { 1340.0, -4658.0, 1 }; AGPS_T = 1000")
    ns.Nav.SetStops(lua.eval("{ { x = 2090.0, y = 293.0, cont = 0 } }"), False, "red")
    F._tick(lua, ns, 10)
    p, ex, ey = _walk_end(ns)
    assert p.ends == "ride" and p.ride[8] == "zeppelin"
    rots, under, color, top = _round(lua, ns, ex, ey, 1, 1.5)
    assert rots == 0 and "Board the zeppelin" in under and color == BLUE
    assert top.startswith("Board the zeppelin to ")
    rots, under, _, _ = _round(lua, ns, ex, ey, 1, 12)
    assert rots > 0 and "Board the zeppelin" not in under
