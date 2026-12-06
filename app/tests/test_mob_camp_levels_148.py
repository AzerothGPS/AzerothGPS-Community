"""Each enemy camp shows its own levels (1.4.8, Kooki3z 2026-12-05: searching "Murloc Warrior" showed the Riverglades
camp as 15-41; "split by camp"). Since #1124 the data volunteers' WoW Forever enemies are one more camp on the regular
game's line of the same name (volunteer_homes.write_mobs), and the line's levels were the lowest and highest of all.
Now a camp keeps its own (mobs.spawns_text's `lo,hi:` groups): Riverglades' Murloc Warriors their 40-41, the regular
game's camps the dump's 15-16, and the line's 15-41 only where no one camp is meant."""
import pytest

from azerothgps import volunteer_homes as VH
from azerothgps.mobs import camps, levels_of, read_camps, read_spawns, spawns_text
from azerothgps.paths import ADDON_DIR

MOBS = ADDON_DIR / "Data" / "Mobs.lua"
RIVERGLADES = (-8974.0, -5174.0, 0)  # (a volunteer's Murloc Warrior camp, overrides/volunteer_homes.json's 256801)
WESTFALL = (-10562.0, 2133.0, 0)  # (the dump's first Murloc Warrior camp, on the Westfall coast)


def _line(mob_id: str) -> list[str]:
    body = MOBS.read_text(encoding="utf-8").split("ns.MobsPacked = [==[", 1)[1].split("]==]", 1)[0]
    (ln,) = [ln for ln in body.strip().splitlines() if ln.startswith(mob_id + "|")]
    return ln.split("|")


def _camp_at(cs: list, x: float, y: float) -> tuple:
    return min(cs, key=lambda c: (c[1] - x) ** 2 + (c[2] - y) ** 2)


def test_the_data_keeps_each_murloc_warrior_camps_own_levels():
    f = _line("171")
    assert f[1:4] == ["Murloc Warrior", "15", "41"]  # (the line's: all its camps')
    cs = read_camps(f[6], int(f[2]), int(f[3]))
    rg = _camp_at(cs, *RIVERGLADES[:2])
    assert abs(rg[1] - RIVERGLADES[0]) < 1 and abs(rg[2] - RIVERGLADES[1]) < 1
    assert rg[4:] == (40, 41)  # (Riverglades: the volunteers' levels)
    wf = _camp_at(cs, *WESTFALL[:2])
    assert abs(wf[1] - WESTFALL[0]) < 1 and wf[4:] == (15, 16)  # (the regular game's: the dump's)
    assert {c[4:] for c in cs} == {(15, 16), (40, 41)}
    assert [c[:4] for c in cs] == read_spawns(f[6])  # (the spots as before)


def test_the_packing_writes_a_camps_own_levels_only_when_they_differ():
    spawns = [(0, 10.2, 20.0, 5.0, 15, 16), (0, 30.0, 20.0, 5.4, 15, 15), (0, 100.0, 50.0, 6.0, 40, 41),
              (1, -5.0, 7.0, -2.0, 15, 16)]
    kept = camps(spawns, 25)
    assert kept == [(0, 10.2, 20.0, 5.0, 15, 16), (0, 100.0, 50.0, 6.0, 40, 41), (1, -5.0, 7.0, -2.0, 15, 16)]
    assert levels_of(kept, 0, 0) == (15, 41)
    text = spawns_text(kept, 15, 41)
    assert text == "15,16:0 10 20 5;40,41:0 100 50 6;15,16:1 -5 7 -2"
    assert read_camps(text, 15, 41) == [(0, 10, 20, 5, 15, 16), (0, 100, 50, 6, 40, 41), (1, -5, 7, -2, 15, 16)]
    # (one range for all: no groups of their own, as before 1.4.8)
    assert spawns_text([(0, 10, 20, 5, 15, 16), (0, 100, 50, 6, 15, 16)], 15, 16) == "0 10 20 5 90 30 1"


def test_a_volunteers_camp_joins_the_line_with_its_own_levels(tmp_path):
    data = tmp_path / "Data"
    data.mkdir()
    head = "local _, ns = ...\nns.MobsPacked = [==[\n"
    (data / "Mobs.lua").write_text(head + "171|Murloc Warrior|15|16|B|0|0 -10562 2133 -6 6 -32 10\n]==]\n",
                                   encoding="utf-8")
    doc = {"mobs": {"256801": {"name": "Murloc Warrior", "lo": 40, "hi": 41, "rank": 0,
                               "spawns": [[0, -8974.2, -5174.0, 0.8], [0, -10560.0, 2130.0, -6.0]]}}}
    assert VH.write_mobs(tmp_path, doc)
    f = (data / "Mobs.lua").read_text(encoding="utf-8").split("[==[\n")[1].split("\n")[0].split("|")
    assert f[2:4] == ["15", "41"]
    cs = read_camps(f[6], 15, 41)
    # (a sighting at a regular-game camp: that camp's levels take it in; one elsewhere: a camp with its own)
    assert sorted(cs) == [(0, -10562, 2133, -6, 15, 41), (0, -10556, 2101, 4, 15, 16), (0, -8974, -5174, 1, 40, 41)]
    assert not VH.write_mobs(tmp_path, doc)  # (a second run changes nothing)


@pytest.fixture(scope="module")
def game():
    pytest.importorskip("lupa.lua51")
    from azerothgps.gameharness import start
    lua, ns = start()
    was = ns.db.npcs, ns.CharDB().faction, lua.eval("AGPS_LEVEL")
    ns.db.npcs = lua.eval("{}")
    ns.CharDB().faction = "Alliance"
    ns.settings.gps.searchEnemies = True
    yield lua, ns
    ns.db.npcs, ns.CharDB().faction = was[0], was[1]
    lua.globals().AGPS_LEVEL = was[2]


def _warrior(lua, ns, at, level):
    lua.execute(f"AGPS_POS = {{ {at[0]}, {at[1]}, {at[2]} }} AGPS_LEVEL = {level}")
    res = ns.GPS.SearchPlaces("Murloc Warrior", 30)
    (e,) = [res[i] for i in range(1, len(res) + 1) if res[i].mob and str(res[i].name) == "Murloc Warrior"]
    return e


def test_riverglades_shows_its_own_levels_and_a_regular_camp_the_dumps(game):
    lua, ns = game
    G = ns.GPS
    e = _warrior(lua, ns, RIVERGLADES, 30)
    assert abs(e.x - RIVERGLADES[0]) < 1 and abs(e.y - RIVERGLADES[1]) < 1
    assert (e.lo, e.hi) == (40, 41) and (e.mob.lo, e.mob.hi) == (15, 41)
    assert "(40-41)|r Murloc Warrior" in str(G.SearchRowText(e))
    assert "15" not in str(G.MobLevelLabel(e, 30))
    e = _warrior(lua, ns, WESTFALL, 10)
    assert abs(e.x - WESTFALL[0]) < 1 and abs(e.y - WESTFALL[1]) < 1
    assert (e.lo, e.hi) == (15, 16)
    assert "(15-16)|r Murloc Warrior" in str(G.SearchRowText(e))
    # (the camp placed by a place typed with it: that camp's own too)
    res = G.SearchPlaces("murloc warrior westfall", 10)
    (w,) = [res[i] for i in range(1, len(res) + 1) if res[i].mob and str(res[i].name) == "Murloc Warrior"]
    assert str(G.LocateWorld(0, w.x, w.y)[1]) == "Westfall" and (w.lo, w.hi) == (15, 16)
    # (no camp yet: all its camps')
    m = ns.Layers.ShippedMobs()
    (mob,) = [m[i] for i in range(1, len(m) + 1) if m[i].id == 171]
    assert G.MobLevelLabel(lua.table(mob=mob), 10) == "|cffff1a1a(15-41)|r "
