"""The map's first enemy-area lay, or one at a far other scale, is worked out in the background (1.4.12, frame cost).

Opening the world map with the route shown (sweep round 2's world map, Kooki3z's saved data) laid the guards' and elites'
areas again at the world map's scale, ~3.3-6.7 ms of an 18 ms frame on the slow client (G.LayAvoided, every circle's
rows). Now the map's first lay, one on another continent, or one at a scale more than G.AVOIDED_PRELAY_JUMP times the last
lay's (or a share of it) is worked out in a background job (G.PrelayAvoided), the areas not drawn till it's in; the next
redraw takes it: the same strips as a lay there. A zoom glide's small steps are laid in the redraw, as before.

Slow client's instruction clock (test_frame_budget's _VM_CLOCK)."""

import pytest

from test_avoided_rows_cost_1412 import flight  # noqa: F401 (the fixture: flying Tarren Mill to Undercity zoomed in)

JUMP_MS = 1.0  # (the redraw's G.LayAvoided at the far scale; #1442's head: 4.0 ms)

STRIPS = """function(G)
  local out = {}
  for _, p in ipairs({ { G.avoidedStrips, G.avoidedStripN }, { G.eliteStrips, G.eliteStripN } }) do
    for i = 1, p[2] or 0 do
      local t = p[1][i]
      out[#out + 1] = string.format("%.5f %.5f %.5f", t.sx, t.sy, t.sw)
    end
    out[#out + 1] = "|"
  end
  return table.concat(out, ";"), (G.avoidedStripN or 0) + (G.eliteStripN or 0)
end"""

TIMED = """function(G)
  local orig, ms = G.LayAvoided, 0
  G.LayAvoided = function(...)
    local t = debugprofilestop()
    local r = orig(...)
    ms = ms + debugprofilestop() - t
    return r
  end
  local ok, err = pcall(G.Update)
  G.LayAvoided = orig
  if not ok then error(err) end
  return ms
end"""


def test_a_far_scale_s_lay_is_worked_out_in_the_background(flight):  # noqa: F811
    from test_frame_budget import VM_HOOK, VM_PER_MS, _VM_CLOCK
    lua, ns, (x0, y0, x1, y1) = flight
    G, R = ns.GPS, ns.Router
    st = ns.settings.gps
    strips, timed = lua.eval(STRIPS), lua.eval(TIMED)
    pump = lua.eval("function(R) for _ = 1, 400 do if not R.HasWork() then return end "
                    "R.Pump(debugprofilestop() + 4, debugprofilestop) AGPS_T = AGPS_T + 1 / 60 end end")
    lua.execute(f"AGPS_POS[1], AGPS_POS[2] = {x0 + (x1 - x0) * 0.4}, {y0 + (y1 - y0) * 0.4}")
    zoom = st.zoom
    try:
        G.Update()
        _, n_near = strips(G)
        assert n_near > 50  # (areas in view zoomed in)
        st.zoom = zoom * 6  # (out: the scale a sixth of the last lay's)
        undo = lua.eval(_VM_CLOCK)(VM_PER_MS, VM_HOOK)
        R.WARM, R.SYNC_WALKS = True, False
        try:
            ms = timed(G)
            _, n_meanwhile = strips(G)
            pump(R)
            lua.execute("AGPS_T = AGPS_T + 0.05")
            G.Update()
        finally:
            undo()
            R.WARM, R.SYNC_WALKS = False, True
        took, n = strips(G)
        print(f"the far scale's redraw: {ms:.2f} ms in G.LayAvoided (cap {JUMP_MS}); "
              f"{n_meanwhile} strips meanwhile, {n} after")
        assert ms < JUMP_MS
        assert n_meanwhile == 0
        G.avLay, G.avPre = None, None
        G.Update()  # (laid here, the tests' way: as before)
        fresh, _ = strips(G)
        assert took == fresh and n > 0
    finally:
        st.zoom = zoom
        G.Update()
