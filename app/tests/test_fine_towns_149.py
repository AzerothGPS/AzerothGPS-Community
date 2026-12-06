"""1.4.9 (Kooki3z 2026-12-06): every town held back from its 2 yd grid switched on with its buildings fenced (Brill's,
finepatch.WALLED_ROOFED), then checked by routes into, out of and round its buildings with the patch on and off, the
world grid and the city grid on, each route's line walked at a body's height against the world meshes' collision.
Kept (finepatch.TOWNS_149): those whose NPCs were all still reached and whose routes went through fewer walls with it.
The rest are back in finepatch.WALLED_HELD, each with why (NPCs lost, a route with no way, more routes through walls,
over the settle budget; Thelsamar and the Crossroads for their old reasons, test_frame_budget and test_rejoin_143)."""

import math

import pytest

from azerothgps import finepatch as FP

lupa = pytest.importorskip("lupa.lua51")

KEPT = ["Cenarion Hold", "Elwynn Forest -9476,50", "Mulgore -2278,-390", "The Barrens 1044,-2129",
        "Winterspring 6740,-4673", "Mulgore -2903,-246", "Ratchet"]
HELD = ["Loch Modan -5340,-2972", "The Barrens -446,-2631", "Tower of Azora", "Theramore", "Splintertree Post", "Burning Steppes -8377,-2757",
        "Thousand Needles -5443,-2432", "Eastern Plaguelands 2290,-5318", "Tanaris -7161,-3773", "Felwood 5123,-346",
        "Deathknell", "Flame Crest", "Valley of Trials", "Caer Darrow", "Razor Hill"]
HORDE = {"Mulgore -2278,-390", "Mulgore -2903,-246"}
NPCS = 6  # (each town's first fenced NPCs routed to)


def test_the_kept_are_walled_and_fenced_the_rest_held():
    walled = [w[1] for w in FP.WALLED]
    held = {w[1] for w in FP.WALLED_HELD}
    assert FP.TOWNS_149 == KEPT
    assert set(KEPT) <= set(walled) and set(KEPT) <= FP.WALLED_ROOFED and set(KEPT) <= FP.WALLED_OPEN
    assert set(HELD) <= held and not set(walled) & held
    assert not set(HELD) & (FP.WALLED_ROOFED | FP.WALLED_OPEN)


def test_each_kept_town_s_patch_is_shipped():
    boxes = FP.shipped_boxes()
    for name in KEPT:
        c, _n, x0, y0, x1, y1 = next(w for w in FP.WALLED if w[1] == name)
        mx, my = (x0 + x1) / 2, (y0 + y1) / 2
        _bake, bs = boxes.get(c, ("", []))
        assert any(bx0 <= mx <= bx1 and by0 <= my <= by1 for bx0, by0, bx1, by1 in bs), name


@pytest.fixture(scope="module")
def game():
    from azerothgps.gameharness import start
    lua, ns = start()
    ns.Nav.FUN = False
    st = ns.settings.gps
    st.worldGrid, st.cityGrid = True, True
    ns.WorldGrid.Set(True)
    ns.CityGrid.Set(True)
    lua.execute("AGPS_LEVEL = 60")
    yield lua, ns
    st.finePatches = None


@pytest.mark.parametrize("name", KEPT)
def test_each_kept_town_s_npcs_are_reached_in_by_their_doors(game, name):
    """Routes from outside the town into its fenced NPCs (its buildings' insides): as many reached on their floors with
    the patch as without, none with no way."""
    from test_cave_inside_routes import points, settle

    lua, ns = game
    faction = "Horde" if name in HORDE else "Alliance"
    lua.execute(f"UnitFactionGroup = function() return '{faction}' end")
    ns.CharDB().faction = faction
    c, _n, x0, y0, x1, y1 = next(w for w in FP.WALLED if w[1] == name)
    npcs = []
    for n in ns.Layers.ShippedNpcs()[c].values():
        sp = n.spawns
        for i in range(1, len(sp) - 2, 4):
            if sp[i] == c and x0 <= sp[i + 1] <= x1 and y0 <= sp[i + 2] <= y1:
                npcs.append((float(sp[i + 1]), float(sp[i + 2]), float(sp[i + 3])))
    # (a town with none in its buildings: its NPCs round them, The Barrens 1044,-2129's)
    fenced = ([q for q in npcs if ns.FinePatch.GroundFenceAt(c, q[0], q[1])] or npcs)[:NPCS]
    assert fenced, f"{name}: no NPC"
    mx, my = (x0 + x1) / 2, (y0 + y1) / 2
    starts = [(x1 + 40, my), (x0 - 40, my), (mx, y1 + 40), (mx, y0 - 40)]

    def reached(on):
        ns.settings.gps.finePatches = None if on else False
        got = noway = 0
        for q in fenced:
            s = min(starts, key=lambda p: math.dist(p, q[:2]))
            _ticks, r, _nodes = settle(lua, ns, s, q[:2], f"{q[2]}", cont=c)
            if r is None or r.noWay:
                noway += 1
                continue
            end = points(r)[-1]
            if math.dist(end[:2], q[:2]) < 5 and end[2] is not None and abs(end[2] - q[2]) < 3:
                got += 1
        return got, noway

    try:
        on, off = reached(True), reached(False)
    finally:
        ns.settings.gps.finePatches = None
    assert on[1] == 0, (name, "no way with the patch", on)
    assert on[0] >= off[0], (name, on, off)  # (no NPC lost its floor with the patch)
