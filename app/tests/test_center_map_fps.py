"""The center map's frame cost while it's kept shown (1.4.5, Kooki3z on 1.4.4: "center map causes major fps drop, need to
look into that"). Heading-up, every turn of the player redrew it 20 times a second: the land's tiles laid out again and
the walkable ground's pieces cut from them again (GPSFrame's G.CenterWalkableQuads), every enemy or elite area's rows
cut into up to 48 faded pieces each (G.CenterRowPieces), their spans kept in order one by one (G.AvoidedRows), a
second Nav.Status for a panel it never shows, and walking, a floor picker it never shows decoding the world grid's
tiles in the frame (MapExtras' LookFloors). Now a turn turns the pieces it drew (G.TurnedTiles), a row is cut only in
the faded ring, the rows' spans are swept from sorted ends, each tile's and strip's values are set only when they
change, and the outlines' trace finds the faint art's walkable cells by a lookup (CM.WalkRects), half its work.

Measured by the slow client's instruction clock (test_frame_budget's _VM_CLOCK, VM_PER_MS: the same on every machine),
the center map's own OnUpdate only (its redraws, its outlines' slices), standing still, walking and turning at a
keyboard's rate, with the faint art on (the default), in a city, a cave and an enemy city; and the Lua garbage it makes
a second (the stand-in's own setters, which keep what they're given in tables, swapped for ones that don't: the
game's widget calls make no Lua garbage). The numbers on 1.4.4 and now are in each bound's comment."""

import math

import pytest

from test_center_map import DEFIAS, HIDE_MAPS, STORMWIND

FPS = 60
TURN = math.pi  # (radians a second: a keyboard turn)
WALK = 7.0  # (yards a second: running)
# (the stand-in's setters that keep their values in new tables or strings: no garbage of the addon's)
_QUIET = """(function()
  local mt = getmetatable(CreateFrame("Frame"))
  local old = mt.__index
  local function noop() end
  local quiet = { SetPoint = true, SetTexCoord = true, SetVertexColor = true, SetColorTexture = true }
  mt.__index = function(t, k)
    if quiet[k] then return noop end
    return old(t, k)
  end
  return function() mt.__index = old end
end)"""


def _shown(spot, indoors, faction):
    from azerothgps.gameharness import start
    lua, ns = start()
    lua.execute(HIDE_MAPS)
    lua.execute(f'UnitFactionGroup = function() return "{faction}", "{faction}" end')
    ns.CharDB().faction = faction
    # (the game's way: the Router's jobs in the background's slices, the world grid's tiles the center map asks for
    # (CM.WantTiles) decoded there, not at once in the frame as the tests' default)
    ns.Router.WARM, ns.Router.SYNC_WALKS = True, False
    st = ns.settings.gps
    st.worldGrid = True
    assert st.centerMapArt is not False  # (the faint art: on by default since 1.4.4)
    st.centerMapKeep = True
    cont, x, y = spot
    lua.execute(f"AGPS_NS.Geo.override = {{ x = {x}, y = {y}, cont = {cont}, facing = 0, "
                f"indoors = {'true' if indoors else 'nil'} }}")
    for name, d in ns.CityGridData.items():  # (read as the floor tracker reads it coming in: test_center_map's _stand)
        if (d.level or d.cont) == cont and d.x0 <= x < d.x0 + d.w * d.cell and d.y0 <= y < d.y0 + d.h * d.cell:
            ns.CityGrid.City(name)
    ns.GPS.SyncCenterMap()
    c = ns.centerMap
    assert c and c.centerOn
    lua.execute("""
      AGPS_FRAME = function(dt)
        for _, w in ipairs(AGPS_WIDGETS) do
          local f = w._scripts.OnUpdate
          if f and w._shown then f(w, dt) end
        end
      end""")
    return lua, ns, c


def _run(lua, frame, t, frames, x, y, walk, turn):
    """`frames` frames from AGPS_T `t` at (x, y): the time the center map's OnUpdate took in each (slow-client ms), the
    Lua KB it made, the clock and x after."""
    lua.execute("AGPS_CM_MS, AGPS_CM_KB = {}, 0")
    fac = 0.0
    for i in range(frames):
        t += 1 / FPS
        if walk:
            x += WALK / FPS
        if turn:
            fac = (fac + TURN / FPS) % (2 * math.pi)
        lua.execute(f"AGPS_T = {t}; local o = AGPS_NS.Geo.override; o.x, o.y, o.facing = {x}, {y}, {fac}")
        frame(1 / FPS)
    return list(lua.eval("AGPS_CM_MS").values()), float(lua.eval("AGPS_CM_KB")), t, x


# (bounds: slow-client ms a frame on average and the worst frame, by mode, and KB of garbage a second; by this test on
# the reference dev PC, 2026-11-30, 1.4.4 then now: average (worst) ms a frame, garbage turning)
CASES = {
    # (1.4.4: idle 0.12 (6.4), turning 4.75 (16.5), walking 2.55 (17.3); 2.9 MB a second turning.
    # Now: 0.11 (4.4), 2.65 (12.3), 2.24 (14.5); 0.3 MB. Walking: mostly the outlines' trace, CM.SLICE_MS a frame)
    "Stormwind": (STORMWIND, None, "Alliance", {"idle": (0.5, 10), "turn": (5, 20), "walk": (4, 25)}, 1500),
    # (the raised roof's 1366 tiles and pieces and the elites' areas, 594 pieces, all turned each redraw. 1.4.4: 0.20
    # (26.2), 21.6 (66.4), 5.25 (197: the floor picker it never shows decoding a world grid tile, MapExtras'
    # LookFloors); 34 MB a second. Now: 0.13 (9.8), 8.3 (36.9), 2.9 (48.2); 1.1 MB)
    "the Defias Hideout": (DEFIAS, True, "Alliance", {"idle": (0.5, 20), "turn": (14, 55), "walk": (5, 90)}, 2500),
    # (an enemy city, its guards' areas over the whole map. 1.4.4: 0.54 (107), 37.7 (120), 12.0 (126); 31 MB a second.
    # Now: 0.23 (31.9), 13.6 (45), 5.2 (49); 1.3 MB)
    "Stormwind as the Horde": (STORMWIND, None, "Horde", {"idle": (0.6, 60), "turn": (23, 75), "walk": (8, 80)}, 3200),
}


# (1.4.5, Kooki3z 2026-12-01: "when using the center map above 70% size its very stuttering when turning, also have the
# map size behave like resizing the gps map": a bigger center map shows more ground at the same scale (Center map zoom
# at the default 45%), and turning keeps the tiles it turned as long as a still view's instead of laying and cutting
# them again every 2 s, a frame that grows with its size. Turning's worst frame at 100%, before then now: Stormwind 29.6
# then 15.6 ms, the Defias Hideout 42.6 then 25.9. Walking past what's laid lays more ground at the big sizes: Stormwind
# 28 ms at 100%, the others under their own bounds)
BIG_WALK = {"Stormwind": (4, 35)}
# (1.4.5, item 161, Kooki3z 2026-12-01: "the turning framerate of the map itself seems low, not smooth": turning, the
# center map redraws CENTER_TURN_HZ (30, Kooki3z: "try 30") a second at any size, not 10 over BIG_MAP: Stormwind's turn at 100% 2.1 then
# 4.6 ms a frame on average, the Defias Hideout 3.5 then 8.1, the Horde's Stormwind 7.3 then 17.1)
BIG_TURN = {"Stormwind": (8, 20), "Stormwind as the Horde": (28, 75)}


@pytest.mark.parametrize("size", [45, 90, 100])
@pytest.mark.parametrize("where", list(CASES))
def test_the_center_map_kept_shown_is_cheap_standing_walking_and_turning(where, size):
    pytest.importorskip("lupa.lua51")
    from test_frame_budget import _VM_CLOCK, VM_HOOK, VM_PER_MS
    spot, indoors, faction, bounds, most_kb = CASES[where]
    if size > 45 and where in BIG_WALK:
        bounds = dict(bounds, walk=BIG_WALK[where])
    if size > 45 and where in BIG_TURN:
        bounds = dict(bounds, turn=BIG_TURN[where])
    lua, ns, c = _shown(spot, indoors, faction)
    ns.settings.gps.centerMapSize = size
    ns.GPS.SyncCenterMap()
    ns.GPS.ApplySettings()
    cv = c.Canvas()
    host = cv.GetParent(cv)  # (the center map's frame: its OnUpdate redraws it and pumps its outlines' trace)
    lua.execute("AGPS_T = AGPS_T + 1")
    host._scripts.OnUpdate(host, 1)
    # (the same scale at any size, Center map zoom's 120 yd at 45%: more ground shown)
    v = c.markView
    assert v.half / v.s == pytest.approx(120 * size / 45, rel=0.02)
    cv = c.Canvas()
    host = cv.GetParent(cv)  # (the center map's frame: its OnUpdate redraws it and pumps its outlines' trace)
    on_update = host._scripts.OnUpdate
    assert on_update
    # (its own OnUpdate timed and its garbage counted; the other maps', the arrow's and the pump's run as ever)
    lua.eval("""function(f, fn)
      f._scripts.OnUpdate = function(...)
        local a, k = debugprofilestop(), collectgarbage("count")
        fn(...)
        AGPS_CM_KB = AGPS_CM_KB + collectgarbage("count") - k
        AGPS_CM_MS[#AGPS_CM_MS + 1] = debugprofilestop() - a
      end
    end""")(host, on_update)
    frame = lua.eval("AGPS_FRAME")
    cont, x, y = spot
    t = float(lua.eval("AGPS_T"))
    _, _, t, x = _run(lua, frame, t, FPS * 20, x, y, False, False)  # (its trace in, the tiles decoded, settled)
    assert ns.CenterMap.stats.traces > 0 and ns.CenterMap.stats.shown > 0
    undo = lua.eval(_VM_CLOCK)(VM_PER_MS, VM_HOOK)
    quiet = lua.eval(_QUIET)()
    lua.execute("collectgarbage('stop')")
    seen = {}
    try:
        for mode, walk, turn in (("idle", False, False), ("turn", False, True), ("walk", True, False)):
            ms, kb, t, x = _run(lua, frame, t, FPS * 4, x, y, walk, turn)
            avg, worst = sum(ms) / len(ms), max(ms)
            seen[mode] = (avg, worst, kb / 4)
    finally:
        lua.execute("collectgarbage('restart')")
        quiet()
        undo()
    report = ", ".join(f"{m} {a:.2f} ms a frame (worst {w:.1f}), {k:.0f} KB/s" for m, (a, w, k) in seen.items())
    print(f"{where} at {size}%: {report}")
    for mode, (most_avg, most_worst) in bounds.items():
        avg, worst, kbs = seen[mode]
        assert avg < most_avg, f"{where}, {mode}: {avg:.2f} ms a frame on the slow client; {report}"
        assert worst < most_worst, f"{where}, {mode}: a {worst:.1f} ms frame on the slow client; {report}"
        assert kbs < most_kb, f"{where}, {mode}: {kbs:.0f} KB of garbage a second; {report}"


def _tiles(lua, c):
    """The center map's tiles and walkable pieces as drawn: (file, x, y, w, h, turn, u0, u1, v0, v1) each, on the
    canvas round its middle (their layer's offset added), sorted."""
    rows = lua.eval("""function(layer)
      local pt, out = layer._pt, {}
      local ox, oy = pt[4] or 0, pt[5] or 0
      for _, w in ipairs(AGPS_WIDGETS) do
        if rawequal(w._parent, layer) and w.qShown then
          out[#out + 1] = { tostring(w.fid), w.qx + ox, w.qy + oy, w.qw, w.qh, w.qr, w.u0, w.u1, w.v0, w.v1 }
        end
      end
      return out
    end""")(c.quadLayer)
    out = []
    for r in rows.values():
        v = list(r.values())
        out.append((v[0], round(v[1], 3), round(v[2], 3), round(v[3], 3), round(v[4], 3), round(v[5] % (2 * math.pi), 4),
                    round(v[6], 5), round(v[7], 5), round(v[8], 5), round(v[9], 5)))
    return sorted(out)


def test_a_turn_turns_the_tiles_it_drew_the_same_as_laying_them_again():
    # (G.TurnedTiles: the round center map turning with the player places the pieces it drew last turned round its
    # middle, the walkable ground's not cut again; what it shows is what laying them out afresh at that turn shows)
    pytest.importorskip("lupa.lua51")
    lua, ns, c = _shown(STORMWIND, None, "Alliance")
    frame = lua.eval("AGPS_FRAME")
    cont, x, y = STORMWIND
    t = float(lua.eval("AGPS_T"))
    _, _, t, x = _run(lua, frame, t, FPS * 20, x, y, False, False)
    c.drawVersion = c.drawVersion + 1  # (laid out just now: within TILE_REFRESH)
    c.Update()
    lt = c.laidTiles
    assert lt.drawn and len(lt.drawn) > 50 and c.TurnedTiles(lt, lt.laidSig)
    laid = lt.quads
    lua.execute("AGPS_NS.Geo.override.facing = 0.7")
    for _ in range(6):  # (a redraw or two at the turn)
        t += 1 / FPS
        lua.execute(f"AGPS_T = {t}")
        frame(1 / FPS)
    lt = c.laidTiles
    same = lua.eval("rawequal")
    assert same(lt.quads, laid) and abs(lt.rot - lt.baseRot) > 0.5  # (turned, not laid out again)
    turned = _tiles(lua, c)
    c.drawVersion = c.drawVersion + 1  # (a forced redraw: laid out afresh at this turn)
    c.Update()
    assert not same(c.laidTiles.quads, laid) and c.laidTiles.baseRot == c.laidTiles.rot
    fresh = _tiles(lua, c)
    assert len(turned) == len(fresh) > 50
    for a, b in zip(turned, fresh):
        assert a[0] == b[0] and a[3:5] == b[3:5] and a[6:] == b[6:], (a, b)
        assert abs(a[1] - b[1]) < 0.01 and abs(a[2] - b[2]) < 0.01 and abs(a[5] - b[5]) < 1e-3, (a, b)


def test_turning_the_square_center_map_lays_its_tiles_out_again():
    # (its corners reach past the round one's: the tiles laid out to 1.42 x the zoom don't cover them at every turn)
    pytest.importorskip("lupa.lua51")
    lua, ns, c = _shown(STORMWIND, None, "Alliance")
    ns.settings.gps.centerMapShape = "square"
    ns.GPS.ApplySettings()
    frame = lua.eval("AGPS_FRAME")
    cont, x, y = STORMWIND
    t = float(lua.eval("AGPS_T"))
    _, _, t, x = _run(lua, frame, t, FPS * 20, x, y, False, False)
    lt = c.laidTiles
    assert lt.drawn and not c.TurnedTiles(lt, lt.laidSig)
    laid = lt.quads
    lua.execute("AGPS_NS.Geo.override.facing = 0.7")
    for _ in range(6):
        t += 1 / FPS
        lua.execute(f"AGPS_T = {t}")
        frame(1 / FPS)
    assert not lua.eval("rawequal")(c.laidTiles.quads, laid)


@pytest.mark.parametrize("size", [45, 100])
def test_turning_the_center_map_redraws_it_thirty_times_a_second_at_any_size(size):
    # (item 161: at 100% it turned 10 times a second, BIG_MAP_HZ's cap for a big GPS map; standing it stays as before)
    pytest.importorskip("lupa.lua51")
    spot, indoors, faction, _bounds, _kb = CASES["Stormwind"]
    lua, ns, c = _shown(spot, indoors, faction)
    ns.settings.gps.centerMapSize = size
    ns.GPS.SyncCenterMap()
    ns.GPS.ApplySettings()
    frame = lua.eval("AGPS_FRAME")
    cont, x, y = spot
    t = float(lua.eval("AGPS_T"))
    _, _, t, x = _run(lua, frame, t, FPS * 10, x, y, False, False)
    seen, fac = set(), 0.0
    for _ in range(FPS * 2):
        t += 1 / FPS
        fac = (fac + TURN / FPS) % (2 * math.pi)
        lua.execute(f"AGPS_T = {t}; local o = AGPS_NS.Geo.override; o.facing = {fac}")
        frame(1 / FPS)
        seen.add(round(float(c.drawnFacing), 4))
    assert len(seen) >= 2 * 30 - 4, len(seen)  # (about 30 a second, not 10 or 20)
