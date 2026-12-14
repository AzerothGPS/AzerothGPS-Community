"""A route's swims and the pulled way's heights read the world grid without making garbage (1.4.12, GC churn).

Kooki3z's StutterAlert on 1.4.11: AzerothGPS 1.19 ms every frame, 527 stutters, its memory peaking at 555 MB before
the collector caught up. A route's swims (Nav's N.GridWaterSpans) sample the world grid every 2 yards and asked
WorldGrid's SurfacesAt for each sample: a list, and a table for every surface in the cell, only to read the nearest
one's height and flags; the pulled way's heights (WorldGrid's SurfaceNear) did the same. Now WG.NearestSurface answers
SurfacesAt(...)[1] itself, the same cells in the same order, and makes nothing.

The same answers: NearestSurface against SurfacesAt's first over thousands of spots and heights, and a long route's
swims summed alike. The garbage: the swims of a route's pieces under ALLOC_CAP_KB (main: several MB)."""

import random

import pytest

ALLOC_CAP_KB = 64


@pytest.fixture(scope="module")
def game():
    pytest.importorskip("lupa.lua51")
    from azerothgps.gameharness import start
    lua, ns = start()
    st = ns.settings.gps
    st.worldGrid = True
    ns.WorldGrid.Set(True)
    ns.CharDB().faction = "Horde"
    lua.execute('UnitFactionGroup = function() return "Horde", "Horde" end')
    return lua, ns


# (open land, a river's banks, the coast, hills: Durotar, the Southfury, Thousand Needles, Ashenvale's lake)
SPOTS = [(1, 271.0, -4650.0), (1, 1050.0, -4100.0), (1, -5440.0, -2420.0), (1, 2040.0, -1320.0), (1, 1360.0, -4950.0),
         (0, 2254.0, 900.0), (0, -9460.0, 60.0)]


def test_nearest_surface_is_surfaces_at_first(game):
    lua, ns = game
    WG = ns.WorldGrid
    check = lua.eval("""function(WG, c, x, y, z, decoded)
      local all = WG.SurfacesAt(c, x, y, z, decoded)
      local sz, sf, id = WG.NearestSurface(c, x, y, z, decoded)
      local a = all[1]
      if not a then return sz == nil, 0 end
      return sz == a.z and sf == a.f and id == a.id, #all
    end""")
    rnd = random.Random(1412)
    n, multi = 0, 0
    for cont, x0, y0 in SPOTS:
        c = WG.Cont(cont)
        assert c, cont
        for _ in range(400):
            x, y = x0 + rnd.uniform(-300, 300), y0 + rnd.uniform(-300, 300)
            z = rnd.choice([None, rnd.uniform(-60, 200)])
            same, k = check(WG, c, x, y, z, False)
            assert same, (cont, x, y, z)
            n, multi = n + 1, multi + (k > 1)
        same, _ = check(WG, c, x0, y0, 50.0, True)  # (only the tiles decoded already)
        assert same
    assert n == 400 * len(SPOTS) and multi > 50  # (enough spots with floors over floors: the order mattered)


def _route_part(lua, ns, cont, pts, zs):
    return lua.eval("function(c, p, z) return { cont = c, pts = p, fz = z, kinds = {} } end")(
        cont, lua.table_from(pts), lua.table_from(zs))


def test_a_routes_swims_are_the_same_and_make_no_garbage(game):
    lua, ns = game
    N, WG, R = ns.Nav, ns.WorldGrid, ns.Router
    # (a long piece along the Southfury and across it: banks, the river, a bridge)
    pts, zs = [], []
    rnd = random.Random(7)
    x, y = 1050.0, -4100.0
    for i in range(40):
        pts += [x, y]
        zs.append(rnd.uniform(-5, 40))
        x, y = x + rnd.uniform(-60, 60), y + rnd.uniform(20, 80)
    part = _route_part(lua, ns, 1, pts, zs)
    c = WG.Cont(1)
    assert c
    sync = R.SYNC_WALKS
    R.SYNC_WALKS = True  # (no frame's share: the whole piece at once)
    ref = lua.eval("""function(N, WG, part)
      -- (the swims as main worked them out: SurfacesAt's first at each sample; every tile the piece reads decoded
      -- by it, so the decoding's own tables aren't counted below)
      local out = {}
      local pts, fz = part.pts, part.fz
      for i = 1, #pts / 2 - 1 do
        local x1, y1, x2, y2 = pts[2 * i - 1], pts[2 * i], pts[2 * i + 1], pts[2 * i + 2]
        local len = math.sqrt((x2 - x1) ^ 2 + (y2 - y1) ^ 2)
        local n = math.max(1, math.floor(len / N.GRID_SWIM_STEP + 0.5))
        local c = WG.Cont(part.cont)
        local spans, from = {}, nil
        for s = 0, n - 1 do
          local t = (s + 0.5) / n
          local z = fz[i] + (fz[i + 1] - fz[i]) * t
          local s0 = WG.SurfacesAt(c, x1 + (x2 - x1) * t, y1 + (y2 - y1) * t, z)[1]
          local wet = s0 and math.abs(s0.z - z) <= N.GRID_SWIM_NEAR_Z and s0.f % 2 == 1 or false
          if wet and not from then from = s / n end
          if not wet and from then spans[#spans + 1], spans[#spans + 2], from = from, s / n, nil end
        end
        if from then spans[#spans + 1], spans[#spans + 2] = from, 1 end
        out[i] = #spans > 0 and table.concat(spans, ",") or "-"
      end
      return table.concat(out, ";")
    end""")(N, WG, part)
    measure = lua.eval("""function(N, part)
      local out = {}
      collectgarbage("collect")
      collectgarbage("stop")
      local kb0 = collectgarbage("count")
      local res = {}
      for i = 1, #part.pts / 2 - 1 do res[i] = N.GridWaterSpans(part, i) end
      local kb = collectgarbage("count") - kb0
      collectgarbage("restart")
      for i = 1, #res do out[i] = type(res[i]) == "table" and #res[i] > 0 and table.concat(res[i], ",") or "-" end
      return table.concat(out, ";"), kb
    end""")
    try:
        measure(N, part)  # (once first: the tiles round each piece decoded, N.WantSwimTiles's, not counted)
        got, kb = measure(N, part)
    finally:
        R.SYNC_WALKS = sync
    assert got == ref
    assert "," in got  # (some water on it: a swim to compare)
    print(f"a route's swims: {kb:.1f} KB made")
    assert kb < ALLOC_CAP_KB, f"a route's swims made {kb:.0f} KB of garbage"
