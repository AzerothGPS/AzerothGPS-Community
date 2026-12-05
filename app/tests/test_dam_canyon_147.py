"""Stonewrought Dam's north face (Kooki3z 2026-12-04, a Horde mage: off the dam into the canyon below with Slow Fall,
"definately is i just did it"). Two things kept the world grid off it:

- A sheer face whose foot is the very next cell was no drop at all. The bake links a step down into a neighbor cell up
  to its DROP_MAX (39 yd) only, and the far drops (WorldGrid.FarDrops) looked from a cell out. The dam's walkway (about
  299) stands straight over the river bed at its foot (176): 123 yd down within one cell. Past the bake's reach the next
  cell's floor is now a far drop too (WG.SHEER_DROP_MIN), gated by the drop limit as any: a mage with Slow Fall jumps
  off, a warrior doesn't.
- A road link baked to end on a cell's side (744 of the Eastern Kingdoms' links) was read as the next cell's surface:
  the search stepped to unrelated surfaces, or past a cell's last one, and failed on a nil (a mage's trip from the dam
  to Menethil Harbor, the search wide past the Hillsbrad coast). WorldGrid.LinkEndCell finds the surface's own cell.

The canyon on from the pool's north end (the gorge's rapids and falls, about 178 down to 114, then down to the
Wetlands' lowland at about 8) is closed in both grids (the terrain grid's too-steep quads, no walk mesh): no route takes
it yet, so nothing here asks for the whole way down.
"""

import pytest

from test_map_redraw import game  # noqa: F401
from test_spell_jumping import MAGE, feathers, trip, world_grid  # noqa: F401

pytest.importorskip("lupa")

DAM = (-4730.0, -3260.0)  # (on the dam's walkway, Loch Modan's side of the canyon)
POOL = (-4600.0, -3300.0)  # (the pool at the dam's foot, its water at 178)
MENETHIL = (-3792.0, -828.0)
WARRIOR = "IsPlayerSpell = function() return false end"


def falls(ns, r):
    """Each drop's fall on route r (the biggest along a run of drop pieces)."""
    R = ns.Router
    out = []
    for p in range(1, len(r.parts) + 1):
        part = r.parts[p]
        for i in range(1, len(part.pts) // 2):
            if part.kinds[i] == R.KIND_DROP and (i == 1 or part.kinds[i - 1] != R.KIND_DROP):
                dz = R.DropFall(part.pts, part.kinds, i)
                out.append(dz[0] if isinstance(dz, tuple) else (dz or 0))
    return out


def test_every_road_link_s_end_cell_holds_its_surface(game, world_grid):  # noqa: F811
    lua, ns = game
    bad = lua.eval("""function(cont)
      local WG = AGPS_NS.WorldGrid
      local c = WG.Cont(cont)
      for rk in pairs(c.d.regions) do
        local rx, ry = rk:match("(%d+):(%d+)")
        WG.LoadRegion(c, tonumber(rx), tonumber(ry))
      end
      local bad, n = 0, 0
      for _, L in ipairs(c.links) do
        n = n + 1
        local ci = WG.LinkEndCell(c, L)
        local t = WG.Tile(c, L.bkey)
        local s = L.b - L.bkey * WG.SHIFT
        local f = ci and WG.First(t, ci)
        if not (ci and s >= f and s < f + WG.Count(t, ci)) then bad = bad + 1 end
      end
      return bad, n
    end""")
    for cont in (0, 1):
        b, n = bad(cont)
        assert n > 1000 and b == 0, (cont, b, n)


def test_a_mage_with_slow_fall_jumps_off_the_dam_into_the_canyon(game, trip, world_grid):  # noqa: F811
    lua, ns = game
    r = trip("{}", MAGE, feathers(5), a=DAM, b=POOL, cont=0, uimap=1432, faction="Horde")
    big = [dz for dz in falls(ns, r) if dz > ns.Nav.PlainSafeDrop() + 0.5]
    assert big and 100 < max(big) < 140, falls(ns, r)
    assert r.totalYards < 300, r.totalYards
    _, ms = ns.Turns.Ahead(r)
    m = [ms[j] for j in range(1, len(ms) + 1) if ms[j].kind == "drop"]
    assert m and m[0].dropYd > 100
    text = ns.Turns.NowText(m[0], lua.eval("function(v) return string.format('%d yd', v) end"))
    assert "Slow Fall" in text and "jump down" in text, text


def test_without_a_fall_spell_nobody_jumps_off_the_dam(game, trip, world_grid):  # noqa: F811
    lua, ns = game
    for setup in ((WARRIOR, feathers(0)), (MAGE, feathers(0)),
                  (MAGE, feathers(5), "AGPS_NS.settings.gps.useClassSpells = false")):
        try:
            r = trip("{}", *setup, a=DAM, b=POOL, cont=0, uimap=1432, faction="Horde")
            assert all(dz <= ns.Nav.PlainSafeDrop() + 0.5 for dz in falls(ns, r)), (setup, falls(ns, r))
        finally:
            ns.settings.gps.useClassSpells = True


def test_a_mage_s_trip_from_the_dam_to_menethil_is_worked_out(game, trip, world_grid):  # noqa: F811
    """(it failed on a road link's end read as the next cell's surface: WorldGrid.LinkEndCell)"""
    lua, ns = game
    r = trip("{}", MAGE, feathers(5), a=DAM, b=MENETHIL, cont=0, uimap=1437, faction="Horde")
    assert r and r.parts and len(r.parts) >= 1
