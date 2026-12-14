"""The enemy areas are laid ahead while flying, not in the redraw that needs them (1.4.12, frame cost).

The guards' and elites' areas are filled as the union of their circles, a strip per 2-pixel row (G.AvoidedRows), laid
round an anchor and kept while the view stays within AVOIDED_PAN_SHARE of the map's half of it. Flying from Tarren Mill
to Undercity zoomed in, 62 elite circles came into view (Hillsbrad's and Silverpine's camps), and each redraw that laid
them again (the view past the margin, every couple of seconds) worked out 3,600 circle rows: ~16 ms of a 21.9 ms frame on
the slow client (sweep round 2's flight, Kooki3z's saved data). Now the view past half the margin has the next lay (round
its spot then) worked out in a background job, G.PrelayAvoided, and the redraw past the margin takes it: the same strips
as a lay there in the redraw. The rows' cut is also tighter (no calls in a circle's rows): the same rows as before.

The circles here are the flight's own (its worst frame's, read from the sweep)."""

import pytest

LAY_MS = 6  # (the most of one redraw in G.LayAvoided flying, slow client; main: ~16 ms)
STEPS = 1800  # (frames of the flight, a redraw every third: 20 a second at 60 fps)

PHASE = 1.3484978540773
CIRCLES = [
    (-243.1906, -380.8575, 60.0858), (-189.9717, -370.5571, 60.0858), (-308.4266, -320.7717, 60.0858), (-231.1734, -313.9047, 60.0858),
    (31.4876, -104.4627, 60.0858), (4.0197, -68.4112, 51.5021), (33.2043, -32.3597, 60.0858), (-85.2506, -20.3425, 60.0858),
    (7.4532, 0.2584, 60.0858), (127.6249, 8.8421, 60.0858), (-33.7485, 8.8421, 60.0858), (156.8094, 36.3099, 60.0858),
    (-2.8472, 36.3099, 60.0858), (36.6378, 43.1768, 60.0858), (117.3245, 44.8936, 60.0858), (132.7751, 68.9279, 60.0858),
    (-16.5811, 70.6446, 60.0858), (-71.5167, 99.8292, 51.5021), (-68.0833, 144.4644, 60.0858), (-90.4009, 259.4858, 60.0858),
    (-304.9931, -269.2695, 60.0858), (-176.2378, -262.4026, 60.0858), (-244.9073, -255.5356, 60.0858), (-351.3451, -241.8017, 54.9356),
    (-359.9288, -240.0850, 54.9356), (-332.4609, -224.6343, 54.9356), (-337.6112, -222.9176, 54.9356), (-189.9717, -214.3339, 51.5021),
    (-239.7571, -209.1837, 60.0858), (-193.4052, -207.4670, 60.0858), (-135.0361, -205.7502, 60.0858), (-291.2592, -205.7502, 54.9356),
    (-359.9288, -202.3167, 54.9356), (-356.4953, -186.8661, 54.9356), (-330.7442, -185.1494, 54.9356), (-392.5468, -171.4155, 54.9356),
    (-365.0790, -166.2652, 54.9356), (-294.6927, -164.5485, 54.9356), (-128.1691, -159.3983, 60.0858), (-172.8043, -155.9648, 54.9356),
    (-349.6283, -152.5313, 54.9356), (-239.7571, -143.9476, 51.5021), (-329.0275, -143.9476, 54.9356), (-327.3107, -138.7974, 54.9356),
    (-239.7571, -104.4627, 60.0858), (-128.1691, -97.5957, 60.0858), (-358.2120, -97.5957, 60.0858), (-303.2764, -95.8790, 60.0858),
    (-203.7056, -49.5270, 60.0858), (-255.2077, -37.5099, 60.0858), (-157.3536, -35.7931, 60.0858), (-304.9931, -34.0764, 60.0858),
    (-361.6455, -34.0764, 60.0858), (-138.4695, 15.7090, 60.0858), (-217.4395, 39.7433, 56.6524), (-135.0361, 74.0781, 60.0858),
    (-135.0361, 139.3142, 60.0858), (-234.6069, 194.2498, 60.0858), (-176.2378, 197.6833, 54.9356), (-227.7399, 250.9021, 60.0858),
    (-184.8215, 252.6189, 60.0858), (-179.6712, 295.5373, 51.5021),
]

REF = """function(circles, row, lim, out, clipR, phase)
  local spare = out
  out = out or {}
  local nOut = 0
  local function Put(y, a, b)
    nOut = nOut + 1
    local r = out[nOut]
    if r and spare then
      r[1], r[2], r[3] = y, a, b
    else
      out[nOut] = { y, a, b }
    end
  end
  local function Done()
    for i = #out, nOut + 1, -1 do out[i] = nil end
    return out
  end
  if #circles == 0 then return Done() end
  local y0, y1 = math.huge, -math.huge
  for _, c in ipairs(circles) do
    y0, y1 = math.min(y0, c[2] - c[3]), math.max(y1, c[2] + c[3])
  end
  -- (the rows on a grid fixed to the world, `phase`: a row's top where the continent's origin falls, mod `row`; and
  -- clipped at the view's edge by whole rows. From the lowest circle's bottom, or -lim, they moved with the view and the
  -- circles in it, each layout cutting the circles into other rows and the outline wobbling; item 240)
  if phase then y0 = phase + math.floor((y0 - phase) / row) * row end
  if y0 < -lim then y0 = y0 + math.floor((-lim - y0) / row) * row end
  y1 = math.min(y1, lim)
  if y1 <= y0 then return Done() end
  local n = math.ceil((y1 - y0) / row - 0.5)
  local byL, byR, cnt = {}, {}, {} -- (cnt[k]: row k's spans this call)
  local sqrt, abs, mx, mn = math.sqrt, math.abs, math.max, math.min
  local R2 = clipR and clipR * clipR
  for _, c in ipairs(circles) do
    local cx, cy, r = c[1], c[2], c[3]
    local k0 = mx(0, math.ceil((cy - r - y0) / row - 0.5))
    local k1 = mn(n - 1, math.floor((cy + r - y0) / row - 0.5))
    if clipR and sqrt(cx * cx + cy * cy) - r >= clipR then k1 = -1 end -- (wholly outside it)
    for k = k0, k1 do
      local yk = y0 + row / 2 + k * row
      local d = yk - cy
      if abs(d) < r then
        local w = sqrt(r * r - d * d)
        local a, b = mx(cx - w, -lim), mn(cx + w, lim)
        if R2 then -- (outside the circle's chord at this row: not seen)
          local e2 = R2 - yk * yk
          if e2 <= 0 then
            b = a
          else
            local xe = sqrt(e2)
            if b <= -xe or a >= xe then b = a end
          end
        end
        if b > a then
          local L, Rr = byL[k], byR[k]
          if not L then
            L, Rr = {}, {}
            byL[k], byR[k] = L, Rr
          end
          local m = (cnt[k] or 0) + 1
          L[m], Rr[m] = a, b
          cnt[k] = m
        end
      end
    end
  end
  local sort = table.sort
  for k = 0, n - 1 do
    local m = cnt[k]
    if m then
      local L, Rr = byL[k], byR[k]
      for i = #L, m + 1, -1 do L[i], Rr[i] = nil, nil end -- (the last call's longer list cut to this one's)
      if m > 1 then
        sort(L)
        sort(Rr)
      end
      local y = y0 + row / 2 + k * row
      -- (a left end at a right end's spot joins them: spans touching are one, as before)
      local i, j, on, start = 1, 1, 0, nil
      while j <= m do
        if i <= m and L[i] <= Rr[j] then
          if on == 0 then start = L[i] end
          on = on + 1
          i = i + 1
        else
          on = on - 1
          if on == 0 then Put(y, start, Rr[j]) end
          j = j + 1
        end
      end
    end
  end
  return Done()
end
"""

COUNT = """function(f, ...)
  local n = 0
  debug.sethook(function() n = n + 100 end, "", 100)
  local out = f(...)
  debug.sethook()
  return n, out
end"""

DUMP = """function(rows)
  local s = {}
  for i, r in ipairs(rows) do s[i] = string.format("%.9g %.9g %.9g", r[1], r[2], r[3]) end
  return #rows .. ":" .. table.concat(s, ";")
end"""


@pytest.fixture(scope="module")
def game():
    pytest.importorskip("lupa.lua51")
    from azerothgps.gameharness import start
    lua, ns = start()
    circles = lua.eval("{" + ", ".join(f"{{ {x}, {y}, {r} }}" for x, y, r in CIRCLES) + "}")
    return lua, ns, circles


FLIGHT = """function(G, R, x0, y0, x1, y1, steps, pump)
  local orig = G.LayAvoided
  local lay, worst, n = 0, 0, 0
  G.LayAvoided = function(...)
    local t = debugprofilestop()
    local r = orig(...)
    lay = lay + debugprofilestop() - t
    return r
  end
  local ok, err = pcall(function()
    for i = 1, steps do
      local f = i / steps
      AGPS_T = AGPS_T + 1 / 60
      AGPS_POS[1], AGPS_POS[2] = x0 + (x1 - x0) * f, y0 + (y1 - y0) * f
      if i % 3 == 1 then
        lay = 0
        G.Update()
        n = n + 1
        if lay > worst then worst = lay end
      else
        pump(R, 2)
      end
    end
  end)
  G.LayAvoided = orig
  if not ok then error(err) end
  return worst, n
end"""


@pytest.fixture(scope="module")
def flight():
    pytest.importorskip("lupa.lua51")
    from azerothgps.gameharness import start
    from test_flight_info_no_route import TARREN_MILL, UNDERCITY, _masters
    lua, ns = start(pre='UnitFactionGroup = function() return "Horde", "Horde" end; AGPS_LEVEL = 30')
    G, N = ns.GPS, ns.Nav
    N.FUN = False
    ns.CharDB().faction = "Horde"
    st = ns.settings.gps
    st.shown, st.minimized = True, None
    st.showAvoided, st.zoom = True, 116.5  # (the sweep's: Kooki3z's zoom, 200-pixel half)
    G.ApplySettings()
    m = _masters(lua)
    _, x0, y0 = m[TARREN_MILL]
    _, x1, y1 = m[UNDERCITY]
    lua.execute(f"AGPS_MAP = 1424; AGPS_POS = {{ {x0}, {y0}, 0 }}; AGPS_T = 1000")
    for _ in range(5):
        G.Update()
    return lua, ns, (x0, y0, x1, y1)


def test_flying_lays_the_enemy_areas_ahead(flight):
    from test_frame_budget import VM_HOOK, VM_PER_MS, _VM_CLOCK
    lua, ns, (x0, y0, x1, y1) = flight
    G, R = ns.GPS, ns.Router
    pump = lua.eval("function(R, ms) return R.Pump(debugprofilestop() + ms, debugprofilestop) end")
    undo = lua.eval(_VM_CLOCK)(VM_PER_MS, VM_HOOK)
    R.WARM, R.SYNC_WALKS = True, False  # (the game's way: the next lay in the background)
    try:
        worst, n = lua.eval(FLIGHT)(G, R, x0, y0, x1, y1, STEPS, pump)
    finally:
        undo()
        R.WARM, R.SYNC_WALKS = False, True
    print(f"{n} redraws flying, the most of one laying the enemy areas {worst:.1f} ms (cap {LAY_MS})")
    assert n >= STEPS // 3
    assert worst < LAY_MS


ADOPT = """function(G, cont)
  local v = G.markView
  local s, rot, half = v.s, v.rot, v.half
  local margin = half * G.AVOIDED_PAN_SHARE
  local px, py = v.x, v.y
  local function strips()
    local out = {}
    for _, p in ipairs({ { G.avoidedStrips, G.avoidedStripN }, { G.eliteStrips, G.eliteStripN } }) do
      for i = 1, p[2] or 0 do
        local t = p[1][i]
        out[#out + 1] = string.format("%.6f %.6f %.6f", t.sx, t.sy, t.sw)
      end
      out[#out + 1] = "|"
    end
    return table.concat(out, ";")
  end
  local was = G.AVOIDED_PRELAY
  G.AVOIDED_PRELAY, G.avLay, G.avPre = false, nil, nil
  G.LayAvoided(px, py, cont, rot, s, half) -- (laid there in the redraw, as before)
  local fresh, n = strips(), G.avoidedStripN + G.eliteStripN
  G.PrelayAvoided(px, py, cont, rot, s, half, margin) -- (worked out ahead round the same spot)
  local A = G.avLay
  G.avLay = { ax = px + 2 * margin / s, ay = py, s = A.s, rot = A.rot, half = A.half, cont = A.cont, used = A.used,
    zones = A.zones } -- (the anchor far behind: the view past its margin)
  G.LayAvoided(px + 0.3 * margin / s, py, cont, rot, s, half)
  local took = G.avLay.ax == px and G.avLay.ay == py and G.avPre == nil
  local adopted = strips()
  G.AVOIDED_PRELAY = was
  return fresh, adopted, took, n
end"""


def test_a_lay_worked_out_ahead_is_the_same(flight):
    lua, ns, (x0, y0, x1, y1) = flight
    G = ns.GPS
    for f in (0.3, 0.55):  # (two spots on the flight with elite areas in view)
        lua.execute(f"AGPS_POS[1], AGPS_POS[2] = {x0 + (x1 - x0) * f}, {y0 + (y1 - y0) * f}")
        G.Update()
        fresh, adopted, took, n = lua.eval(ADOPT)(G, 0)
        assert took  # (the lay worked out ahead taken, round its own spot)
        assert n > 50  # (areas in view)
        assert adopted == fresh


@pytest.mark.parametrize("clip,phase,lim", [(None, PHASE, 400.0), (None, None, 400.0), (180.0, PHASE, 200.0),
                                            (None, PHASE, 150.0), (95.0, None, 120.0)],
                         ids=["flight", "no-grid", "center-map", "tight", "small-clip"])
def test_the_same_rows_as_before(game, clip, phase, lim):
    lua, ns, circles = game
    G = ns.GPS
    ref, dump = lua.eval(REF), lua.eval(DUMP)
    for row in (2, 3):
        want = dump(ref(circles, row, lim, None, clip, phase))
        spare = lua.eval("{ { 0, 0, 0 }, { 0, 0, 0 } }")  # (an out table reused, as the redraws pass theirs)
        assert dump(G.AvoidedRows(circles, row, lim, spare, clip, phase)) == want
        assert dump(G.AvoidedRows(circles, row, lim, None, clip, phase)) == want
    few = lua.eval("{ { 10, 20, 30 }, { 15, 25, 30 }, { -200, 50, 8 } }")
    assert dump(G.AvoidedRows(few, 2, lim, None, clip, phase)) == dump(ref(few, 2, lim, None, clip, phase))
    assert dump(G.AvoidedRows(lua.table(), 2, lim, None, clip, phase)) == "0:"
