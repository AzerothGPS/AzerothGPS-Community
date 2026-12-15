"""The gold elite areas (and the red guard areas) stay on their spot of the ground when the map is panned (Kooki3z
2026-12-14, a video in Scarlet Monastery: Cathedral, "elite mobs move around the map with panning": the map and its
terrain slid with the drag, the gold circles stayed where they were on the screen). The areas are laid only over the
land's map (G.LayAvoided, `if not inst`); a dungeon's map left the last ones laid outside up, hung off their anchor at
the offset they had there, so they sat still on the screen whatever the dungeon's map did. Entering a dungeon (or any
redraw that doesn't lay them) now takes them down, once."""

import math

import pytest

from test_world_map_host import SETUP as WM_SETUP

RFD = (-4498.0, -2241.0)  # (among the Razorfen Downs elites, 33-36: test_elite_areas)
RFD_INSTANCE = 129


@pytest.fixture(scope="module")
def game():
    pytest.importorskip("lupa.lua51")
    from azerothgps.gameharness import start
    lua, ns = start()
    ns.Nav.FUN = False
    return lua, ns


@pytest.fixture
def at_rfd(game):
    """A Horde player of 45 outside Razorfen Downs (its elites avoided), the GPS map open, north up."""
    lua, ns = game
    st, N = ns.settings.gps, ns.Nav
    was = {k: st[k] for k in ("showAvoided", "avoidElites", "eliteOffset", "useWorldMap", "shown", "minimized",
                              "rotate", "zoom")}
    lua.execute("AGPS_EP = { UnitFactionGroup, AGPS_POS, AGPS_LEVEL, UnitPosition, GetInstanceInfo }")
    saved_faction = ns.CharDB().faction
    lua.execute("UnitFactionGroup = function() return 'Horde' end AGPS_LEVEL = 45")
    ns.CharDB().faction = "Horde"
    st.showAvoided, st.avoidElites, st.eliteOffset, st.shown, st.minimized = True, None, None, True, None
    st.rotate = False
    x, y = RFD
    lua.execute(f"AGPS_POS = {{ {x}, {y}, 1 }}")
    N.Clear()
    N.route = None
    ns.GPS.ApplySettings()
    ns.GPS.Follow()
    ns.GPS.SetZoom(300)
    yield lua, ns
    lua.execute("""
      UnitFactionGroup, AGPS_POS, AGPS_LEVEL, UnitPosition, GetInstanceInfo =
        AGPS_EP[1], AGPS_EP[2], AGPS_EP[3], AGPS_EP[4], AGPS_EP[5]
      if WorldMapFrame then WorldMapFrame:Hide() end
      ToggleWorldMap = nil
    """)
    N.Clear()
    N.route = None
    ns.CharDB().faction = saved_faction
    for k, v in was.items():
        st[k] = v
    ns.GPS.WorldMapChanged()
    ns.GPS.ApplySettings()
    ns.GPS.Follow()
    lua.execute("AGPS_T = AGPS_T + 5")
    ns.GPS.Update()


def _draw(lua, G):
    lua.execute("AGPS_T = AGPS_T + 5")
    G.Update()
    G.Redraw()
    G.Update()


def _off(w):
    """A widget's single CENTER point's offset (x, y), or (0, 0)."""
    p = w._pt
    if not p:
        return 0.0, 0.0
    return float(p[4] or 0), float(p[5] or 0)


def _world(G, Geo, ox, oy):
    """Where on the ground (x, y) a spot `ox`, `oy` pixels from the marks' layer's own middle is, by the view that layer
    was laid round (G.markView) and where the layer is on the canvas now."""
    mv = G.markView
    mx, my = _off(G.markLayer)
    dx, dy = Geo.Rotate(ox + mx, oy + my, -(mv.rot or 0))
    # (Geo.ScreenOffset(cx, cy, x, y) = (cy - y, x - cx) in yards)
    return mv.x + dy / mv.s, mv.y - dx / mv.s


def _misplaced(lua, ns):
    """The elite areas' shown strips and hover circles not on an elite circle of the land's: [(what, x, y), ...]."""
    G, Geo = ns.GPS, ns.Geo
    circles = []
    for a in ns.EliteAreas[1].values():
        c = a[4]
        for k in range(1, len(c) + 1, 3):
            circles.append((c[k], c[k + 1], c[k + 2]))
    anchor = G.avoidedAnchor
    ax, ay = _off(anchor) if anchor else (0.0, 0.0)
    is_ = lua.eval("rawequal")
    tol = 2.5 / G.markView.s + 1  # (a row's height and a yard)

    def on_area(x, y, pad):
        return any(math.hypot(x - cx, y - cy) <= r + pad for cx, cy, r in circles)

    bad = []
    for i in range(1, (G.eliteStripN or 0) + 1):
        t = G.eliteStrips[i]
        if not t._shown:
            continue
        rel = t._pt[2]
        bx, by = (ax, ay) if anchor and is_(rel, anchor) else (0.0, 0.0)
        tx, ty = _off(t)
        x, y = _world(G, Geo, bx + tx, by + ty)
        if not on_area(x, y, tol):
            bad.append(("strip", round(x), round(y)))
    for i in range(1, (G.avoidedUsed or 0) + 1):
        f = G.avoidedPool[i]
        if not (f._shown and f.agpsElite):
            continue
        rel = f._pt[2]
        bx, by = (ax, ay) if anchor and is_(rel, anchor) else (0.0, 0.0)
        fx, fy = _off(f)
        x, y = _world(G, Geo, bx + fx, by + fy)
        if not any(math.hypot(x - cx, y - cy) <= tol for cx, cy, _ in circles):
            bad.append(("circle", round(x), round(y)))
    return bad


def _shown_elites(G):
    n = sum(1 for i in range(1, (G.eliteStripN or 0) + 1) if G.eliteStrips[i]._shown)
    n += sum(1 for i in range(1, (G.avoidedUsed or 0) + 1) if G.avoidedPool[i]._shown)
    return n


def _pan_and_check(lua, ns, steps=((120, 60), (-40, 90), (200, -150))):
    G = ns.GPS
    for dx, dy in steps:
        G.PadPan(dx, dy)
        _draw(lua, G)
        assert not _misplaced(lua, ns), _misplaced(lua, ns)[:5]


def _enter_rfd(lua):
    lua.execute(f"""
      UnitPosition = function() return nil end
      GetInstanceInfo = function() return "Razorfen Downs", "party", 1, "Normal", 5, 0, false, {RFD_INSTANCE} end
    """)


def test_panning_outside_keeps_the_elite_areas_on_the_ground(at_rfd):
    lua, ns = at_rfd
    G = ns.GPS
    _draw(lua, G)
    assert G.eliteStripN > 0 and _shown_elites(G) > 0, "no elite area drawn at Razorfen Downs"
    assert not _misplaced(lua, ns)
    _pan_and_check(lua, ns)


def test_panning_a_dungeons_map_leaves_no_elite_area_behind(at_rfd):
    """The video's case: elites drawn outside, then inside the dungeon its map panned. The land's areas don't belong on
    a dungeon's map: none up, so none left standing still while the map moves."""
    lua, ns = at_rfd
    G = ns.GPS
    _draw(lua, G)
    assert _shown_elites(G) > 0
    _enter_rfd(lua)
    _draw(lua, G)
    _pan_and_check(lua, ns)
    assert _shown_elites(G) == 0, "the land's elite areas left up over the dungeon's map"
    assert G.avoidedStripN == 0 or not any(G.avoidedStrips[i]._shown for i in range(1, G.avoidedStripN + 1))
    assert G.AvoidedAt() is None  # (no stale hover circle under the cursor either)
    # (out again: laid as before, on the ground)
    lua.execute("UnitPosition, GetInstanceInfo = AGPS_EP[4], AGPS_EP[5]")
    G.Follow()
    _draw(lua, G)
    assert _shown_elites(G) > 0 and not _misplaced(lua, ns)


def test_the_same_in_world_map_mode(at_rfd):
    lua, ns = at_rfd
    G, st = ns.GPS, ns.settings.gps
    lua.execute(WM_SETUP)
    st.useWorldMap = True
    G.ApplySettings()
    lua.globals().ToggleWorldMap()
    assert G.WorldMapHosted()
    _draw(lua, G)
    assert _shown_elites(G) > 0
    _pan_and_check(lua, ns)
    _enter_rfd(lua)
    _draw(lua, G)
    _pan_and_check(lua, ns)
    assert _shown_elites(G) == 0
