"""1.4.11: falls into deep water, and lava's cost.

Into deep water (Data/Liquids.lua's deep cells, liquids.DEEP_LAND_YD of water over the whole cell): a fall lands with no
damage whatever the class, so the world grid's far drops take one past the drop limit (WorldGrid.WATER_DROP_MAX), said
"Jump into the water", no fall spell asked for. Not into shallow water, not while swimming's left out, and not while the
player walks on water (Water Walking up or counted on: the water's top lands as hard as the ground), when only a fall
spell's reach counts. Thandol Span: its deck over the river, 60 yd up.

Lava (Data/Liquids.lua's lava cells: the terrain's magma (not slime: harmless), and the models' own, Blackrock Mountain's): a floor in
it costs Passability.LAVA_COST a yard on the world grid and the fine patches, as the capitals' navmesh prices magma; the
terrain's lava is closed in the Router's own grid (world grid off) and its prepared blocks (Data/TerrainHPA.lua).
"""

import math
import re
from pathlib import Path

import pytest

from test_map_redraw import game  # noqa: F401
from test_spell_jumping import MAGE, feathers, trip, world_grid  # noqa: F401
from test_dun_algaz_spell_jump import runs

pytest.importorskip("lupa")

ADDON = Path(__file__).resolve().parents[2] / "addon" / "AzerothGPS"
WARRIOR = ("IsPlayerSpell = function() return false end", feathers(0))
# (Thandol Span's deck, and the river under its arch)
SPAN, RIVER = (-2425.0, -2417.0), (-2400.0, -2380.0)
WATER_WALKING = ("AGPS_WW = AGPS_NS.Nav.WaterFast "
                 "AGPS_NS.Nav.WaterFast = function() return { active = true, spell = 546, name = 'Water Walking' } end "
                 "AGPS_NS.Passability.SetWaterFast(true)")
DRY = "AGPS_NS.Nav.WaterFast = AGPS_WW AGPS_NS.Passability.SetWaterFast(false)"


def big_drops(ns, r):
    plain = ns.Nav.PlainSafeDrop()
    return [(part, i, dz) for part, i, dz in runs(ns, r) if dz and dz > plain + 0.5]


def span(trip, *setup):
    return trip("{}", *setup, a=SPAN, b=RIVER, cont=0, uimap=1437)


def test_the_river_under_the_span_is_deep_and_its_deck_is_not(game):  # noqa: F811
    lua, ns = game
    P = ns.Passability
    assert P.DeepWaterAt(0, *RIVER)
    assert not P.DeepWaterAt(0, *SPAN)
    assert not P.DeepWaterAt(0, 2254.0, 293.0)  # (Undercity's ruins: dry land)


def test_a_warrior_jumps_off_the_span_into_the_river(game, trip, world_grid):  # noqa: F811
    lua, ns = game
    N, G = ns.Nav, ns.GPS
    ns.WorldGrid.Reset()
    r = span(trip, *WARRIOR)
    big = big_drops(ns, r)
    assert big and big[0][2] > 40 and r.totalYards < 300, (r.totalYards, [(i, dz) for _, i, dz in runs(ns, r)])
    part, i, _ = big[0]
    assert ns.Router.WaterDrop(part.pts, part.kinds, i)
    # (said "Jump into the water", no spell asked for, none counted)
    _, ms = ns.Turns.Ahead(r)
    m = [ms[j] for j in range(1, len(ms) + 1) if ms[j].kind == "drop"]
    assert m and m[0].water and "Jump into the water" in m[0].text, [str(ms[j].text) for j in range(1, len(ms) + 1)]
    assert ns.FallSpells.NextDrop() is None
    assert len(N.SpellJumps(r)) == 0
    G.Update()
    assert G.jumpSegN > 0
    info = G.JumpInfo(G.jumpSegs[1])
    assert info.water and not info.spell
    assert G.JumpTip(info).title == "Jump into the water"


def test_into_shallow_water_the_fall_is_not_taken(game, trip, world_grid):  # noqa: F811
    lua, ns = game
    P = ns.Passability
    lua.execute("AGPS_DW = AGPS_NS.Passability.DeepWaterAt "
                "AGPS_NS.Passability.DeepWaterAt = function() return false end")
    try:
        ns.WorldGrid.Reset()
        r = span(trip, *WARRIOR)
        assert not big_drops(ns, r) and r.totalYards > 600, r.totalYards
    finally:
        lua.execute("AGPS_NS.Passability.DeepWaterAt = AGPS_DW")
        ns.WorldGrid.Reset()
    assert P.DeepWaterAt(0, *RIVER)


def test_swimming_left_out_takes_no_fall_into_the_water(game, trip, world_grid):  # noqa: F811
    lua, ns = game
    st = ns.settings.gps
    was = st.allowSwim
    st.allowSwim = False
    try:
        ns.WorldGrid.Reset()
        r = span(trip, *WARRIOR)
        assert not any(ns.Router.WaterDrop(p.pts, p.kinds, i) for p, i, _ in big_drops(ns, r))
    finally:
        st.allowSwim = was
        ns.WorldGrid.Reset()


def test_walking_on_water_the_fall_lands_hard_slow_fall_or_the_long_way(game, trip, world_grid):  # noqa: F811
    lua, ns = game
    N = ns.Nav
    try:
        # (a warrior on water: the deck's fall onto the water's top would hurt, so the way round)
        ns.WorldGrid.Reset()
        r = span(trip, *WARRIOR, WATER_WALKING)
        assert ns.Passability.waterFast
        assert not big_drops(ns, r) and r.totalYards > 600, r.totalYards
        # (a mage on water: Slow Fall's jump, a spell jump, not "into the water")
        ns.WorldGrid.Reset()
        r = span(trip, MAGE, feathers(5), WATER_WALKING)
        big = big_drops(ns, r)
        assert big and r.totalYards < 300, r.totalYards
        part, i, _ = big[0]
        assert not ns.Router.WaterDrop(part.pts, part.kinds, i)
        assert len(N.SpellJumps(r)) >= 1
    finally:
        lua.execute(DRY)
        ns.WorldGrid.Reset()


# ---------------------------------------------------------------------------------------------------------- lava
C = 1600 / 3 / 64


def lava_points(ns, r, cont=0):
    L = ns.Passability.LavaCells(cont)
    n = 0
    for p in range(1, len(r.parts) + 1):
        pts = r.parts[p].pts
        for i in range(1, len(pts) // 2 + 1):
            x, y = pts[2 * i - 1], pts[2 * i]
            if L.top[math.floor(x / C) * 65536 + math.floor(y / C)] is not None:
                n += 1
    return n


def test_the_liquids_data_is_small_and_in_the_terrain_s_frame():
    text = (ADDON / "Data" / "Liquids.lua").read_text(encoding="utf-8")
    assert len(text) < 250_000
    terrain = (ADDON / "Data" / "Terrain.lua").read_text(encoding="utf-8")
    for cont in (0, 1):
        m = re.search(r"\[%d\] = \{ tx0 = (\d+), ty0 = (\d+), cell = [\d.]+, w = (\d+), h = (\d+)" % cont, text)
        t = re.search(r"\[%d\] = \{[^}]*?tx0 = (\d+), ty0 = (\d+)" % cont, terrain)
        assert m and t and m.group(1, 2) == t.group(1, 2), (cont, m and m.groups(), t and t.groups())
    # (the toc loads it before Passability.lua)
    toc = (ADDON / "AzerothGPS.toc").read_text(encoding="utf-8").splitlines()
    assert toc.index("Data\\Liquids.lua") < toc.index("Passability.lua")


@pytest.mark.parametrize("x,y", [(-7300.0, -900.0), (-7900.0, -1200.0), (-6800.0, -1200.0)],
                         ids=["blackrock_mountain", "burning_steppes", "searing_gorge"])
def test_there_is_lava_where_the_game_has_it(game, x, y):  # noqa: F811
    lua, ns = game
    P = ns.Passability
    assert P.LavaIn(0, x - 150, y - 150, x + 150, y + 150)
    assert not P.LavaIn(0, -8900, 450, -8700, 650)  # (Stormwind's)


# (Burning Steppes: a lava flow between two spots on its rock, north to south across it)
FLOW_N, FLOW_S = (-7900.0, -1110.0), (-7910.0, -1370.0)


def lava_yards(ns, r, cont=0, skip=10.0):
    """The route's yards over lava cells (as the map has them, any height), its first and last `skip` yards left out."""
    L = ns.Passability.LavaCells(cont)
    pts = []
    for p in range(1, len(r.parts) + 1):
        q = r.parts[p].pts
        pts += [(q[2 * i - 1], q[2 * i]) for i in range(1, len(q) // 2 + 1)]
    total = sum(math.dist(a, b) for a, b in zip(pts, pts[1:]))
    yd, run = 0.0, 0.0
    for (x0, y0), (x1, y1) in zip(pts, pts[1:]):
        seg = math.dist((x0, y0), (x1, y1))
        n = max(1, int(seg))
        for k in range(n):
            t = (k + 0.5) / n
            at = run + seg * t
            if skip <= at <= total - skip:
                x, y = x0 + (x1 - x0) * t, y0 + (y1 - y0) * t
                if L.top[math.floor(x / C) * 65536 + math.floor(y / C)] is not None:
                    yd += seg / n
        run += seg
    return yd


def flow(trip):
    return trip("{}", *WARRIOR, a=FLOW_N, b=FLOW_S, cont=0, uimap=1428)


def test_the_world_grid_goes_round_burning_steppes_lava(game, trip, world_grid):  # noqa: F811
    lua, ns = game
    P = ns.Passability
    ns.WorldGrid.Reset()
    r = flow(trip)
    on, yd = lava_yards(ns, r), r.totalYards
    # (and with no lava cost, as before 1.4.11: straight through it)
    lua.execute("AGPS_LC = AGPS_NS.Passability.LavaCells AGPS_NS.Passability.LavaCells = function() return nil end")
    try:
        ns.WorldGrid.Reset()
        r = flow(trip)
        lua.execute("AGPS_NS.Passability.LavaCells = AGPS_LC")
        off = lava_yards(ns, r)
    finally:
        lua.execute("AGPS_NS.Passability.LavaCells = AGPS_LC")
        ns.WorldGrid.Reset()
    assert off > 20 and on < off / 2, (on, off, yd)
    assert P.LAVA_COST == 50  # (the capitals' navmesh's magma cost, navmesh.AREA_COST)


def test_world_routing_off_goes_round_the_lava_too(game, trip):  # noqa: F811
    lua, ns = game
    r = flow(trip)
    assert r and lava_yards(ns, r) < 20, lava_yards(ns, r)
