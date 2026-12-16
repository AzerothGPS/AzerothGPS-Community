"""Dungeons and raids as their own levels (Data/Instances.lua): routing inside, and in through
the portal from outside. The addon's Lua runs under lupa (see test_addon_lua.py)."""

import math

import pytest

from test_addon_lua import ADDON, env, load, nav_env  # noqa: F401 (fixtures)

pytest.importorskip("lupa")

DM = 20036  # the Deadmines' level (instances.LEVEL_BASE + its MapID)
WC = 20043  # Wailing Caverns'
SCHOLO = 20289  # Scholomance's
DM_INSIDE = (-14.6, -385.5)  # where the portal puts you
DM_PORTAL = (-11208.7, 1675.9)  # its way in, in the Defias Hideout's mine
VANCLEEF = (-87.4, -819.9)
SENTINEL_HILL = (-10630.0, 1040.0)  # Westfall, on the continent


@pytest.fixture
def inst_env(nav_env):  # noqa: F811
    lua, ns = nav_env
    # (as the toc: the caves and capitals too; the instances after them)
    load(lua, ns, "Data/Terrain.lua", "Passability.lua", "Data/Cities.lua", "Data/Caves.lua", "Data/Capitals.lua",
         "Data/Instances.lua")
    ns.Router.Reset()
    ns.Router.SYNC_WALKS = True
    return lua, ns


def pts_kinds(r):
    flat = [r.pts[i] for i in range(1, len(r.pts) + 1)]
    kinds = [r.kinds[i] for i in range(1, len(r.kinds) + 1)]
    return [(flat[i], flat[i + 1]) for i in range(0, len(flat), 2)], kinds


def boss(ns, level, name):
    bs = ns.Instances[level].bosses
    return next(bs[i] for i in range(1, len(bs) + 1) if bs[i][1] == name)


def test_instances_load_as_levels(inst_env):
    lua, ns = inst_env
    lvl = ns.CityLevels[DM]
    assert lvl.base == 36 and lvl.instance and lvl.name == "Deadmines"
    assert ns.Geo.Base(DM) == 36
    assert ns.Nav.PlayerLevel(36) == DM  # (the game reports the instance's map inside it)
    assert ns.Nav.PlayerLevel(0) == 0
    inst = ns.Instances[DM]
    names = [inst.bosses[i][1] for i in range(1, len(inst.bosses) + 1)]
    assert "Edwin VanCleef" in names and "Rhahk'Zor" in names
    b = boss(ns, DM, "Edwin VanCleef")
    assert b.order and len(b.enc) >= 1
    assert ns.Passability.IsOpen(DM, *DM_INSIDE)
    assert ns.Nav.CityHeight(DM, *DM_INSIDE) == pytest.approx(62, abs=4)  # (the entering spot's height)


def test_route_to_a_boss_follows_the_instances_roads(inst_env):
    lua, ns = inst_env
    R, P = ns.Router, ns.Passability
    # (from the way in, at its height, to VanCleef on his ship's deck: the floors told apart by height)
    e = ns.Instances[DM].entrances[1]
    r = R.Route(DM, *DM_INSIDE, *VANCLEEF, lua.table(offroad=False, z=e[6], tz=boss(ns, DM, "Edwin VanCleef")[5]))
    pts, kinds = pts_kinds(r)
    assert r.length > 800  # (down the mine, through the foundry, out to the cove)
    road = sum(math.dist(pts[i], pts[i + 1]) for i, k in enumerate(kinds) if k == 0)
    assert road / r.length > 0.9
    assert math.dist(pts[-1], VANCLEEF) < 1
    # only short steps off the roads (on and off them): no cutting through the rock (the grid
    # here is the top floor only, so the floors under it are judged by the builder's 3D check)
    for i, k in enumerate(kinds):
        if k == 1:
            assert math.dist(pts[i], pts[i + 1]) < 25, (pts[i], pts[i + 1])


def test_scholomances_boss_routes_keep_to_the_floors_from_its_way_in(inst_env):
    # (agps instances --check flagged every Scholomance boss: a 31 yd jump at road (182, 127). Its way in
    # (z 137) is over a hall (z 110) whose road runs right under it, and the check routed without heights:
    # the start took that road, a floor down. The check's route (instances.boss_route) has the way in's
    # height and the boss's, as G.SuggestedPath in game: along the corridor and down its ramp.)
    from azerothgps.instances import JUMP_MAX, boss_route
    lua, ns = inst_env
    R = ns.Router
    info = ns.Instances[SCHOLO]
    le = info.entrances[1]  # { continent, x, y, x, y, z inside }
    entrances = [(le[1], le[2], le[3], None, le[4], le[5], le[6])]  # (as instances.entrances')
    bs = info.bosses
    n = 0
    for i in range(1, len(bs) + 1):
        if bs[i][3] is None:
            continue
        b = {"name": bs[i][1], "x": bs[i][3], "y": bs[i][4], "z": bs[i][5]}
        e, r = boss_route(lua, R, SCHOLO, entrances, b)
        assert r and r.zs, b["name"]
        pts, kinds = pts_kinds(r)
        zs = [r.zs[k] for k in range(1, len(r.zs) + 1)]
        assert abs(zs[0] - e[6]) < JUMP_MAX, (b["name"], zs[0], e[6])  # (on the way in's floor, not under it)
        assert abs(zs[-1] - b["z"]) < JUMP_MAX, (b["name"], zs[-1], b["z"])
        # (and from floor to floor by stairs and ramps: no step between two points climbs or falls more than
        # a stair's grade, except a drop off a ledge)
        for k, kd in enumerate(kinds):
            if kd != R.KIND_DROP:
                d = math.dist(pts[k], pts[k + 1])
                assert abs(zs[k + 1] - zs[k]) <= JUMP_MAX + d, (b["name"], pts[k], pts[k + 1], zs[k], zs[k + 1])
        n += 1
    assert n >= 10


def test_gnomeregans_lift_is_taken_and_said(inst_env):
    # (asked: the dungeons' lifts, roads/lifts.py) Gnomeregan's elevator between its upper hall and the floor
    # 44 yd under it: a lift road (source 5), taken down and up, "Take the lift down"
    lua, ns = inst_env
    R = ns.Router
    load(lua, ns, "Turns.lua")
    G = 20090
    for (a, za), (b, zb), kind, text in ((((-790.0, 300.0), -272.0), ((-835.0, 340.0), -316.0), R.KIND_LIFT_DOWN, "Take the lift down"),
                                         (((-835.0, 340.0), -316.0), ((-790.0, 300.0), -272.0), R.KIND_LIFT_UP, "Take the lift up")):
        R.Reset()
        r = R.Route(G, a[0], a[1], b[0], b[1], lua.table(offroad=False, z=za, tz=zb))
        assert r, (a, b)
        _, kinds = pts_kinds(r)
        assert kind in kinds, (a, b, sorted(set(kinds)))
        part = lua.table(pts=r.pts, kinds=r.kinds, cont=G, stop=1)
        ms = ns.Turns.Maneuvers(ns.Turns.Path(lua.table(parts=lua.table(part))))
        assert any(str(ms[i].text) == text for i in range(1, len(ms) + 1)), text


def test_route_from_outside_to_a_boss_takes_the_portal(inst_env):
    lua, ns = inst_env
    N = ns.Nav
    legs, secs = N.Plan(0, *SENTINEL_HILL, 7.0, lua.table(x=VANCLEEF[0], y=VANCLEEF[1], cont=DM))
    kinds = ["ride" if legs[i].ride else "walk" for i in range(1, len(legs) + 1)]
    assert kinds == ["walk", "ride", "walk"]
    ride = legs[2].ride
    assert ride[8] == "portal" and {ride[1], ride[4]} == {0, DM}
    assert legs[1].cont == 0 and legs[3].cont == DM
    # the walk to the portal ends in the mine under Moonbrook, and the one inside starts
    # where the portal puts you
    assert math.dist((legs[1].x2, legs[1].y2), (-11208.7, 1675.9)) < 10
    assert math.dist((legs[3].x1, legs[3].y1), DM_INSIDE) < 1
    # the route from outside: walked on the continent to the portal, and there it ends (the walk inside is the
    # dungeon's map's, once in: test_a_stop_inside_a_dungeon_is_routed_to_its_portal)
    N.SetStops(lua.table(lua.table(x=VANCLEEF[0], y=VANCLEEF[1], cont=DM, name="Edwin VanCleef")))
    r = N.Route(*SENTINEL_HILL, 0)
    assert r and r.parts
    conts = [r.parts[i].cont for i in range(1, len(r.parts) + 1)]
    assert set(conts) == {0}
    last = r.parts[len(r.parts)].pts
    assert math.dist((last[len(last) - 1], last[len(last)]), DM_PORTAL) < 10
    assert r.rideSeconds == 0


def near_the_deadmines_portal(lua, ns, yd=11.0):
    """The player in the Defias Hideout's mine, `yd` from the Deadmines' portal (Kooki3z's report, 2026-11-23)."""
    x, y = DM_PORTAL[0] + yd * math.cos(math.radians(60)), DM_PORTAL[1] + yd * math.sin(math.radians(60))
    ns.Geo.SetOverride(lua.eval(f"{{ x = {x}, y = {y}, cont = 0, z = 25, indoors = true }}"))
    return x, y


def steps_of(N):
    st = N.Steps()
    return [st[i] for i in range(1, len(st) + 1)]


def test_a_stop_inside_a_dungeon_is_routed_to_its_portal(inst_env):
    # (Kooki3z, 11 yd from the Deadmines' portal with a stop inside: "853 yd, 2m 17s" and "Walk 842 yd to your
    # destination" after the portal; "routing to a spot in the dungeon should only ever lead to the dungeon entrance")
    lua, ns = inst_env
    N = ns.Nav
    x, y = near_the_deadmines_portal(lua, ns)
    N.SetStops(lua.table(lua.table(x=VANCLEEF[0], y=VANCLEEF[1], cont=DM, name="Edwin VanCleef")))
    r = N.Route(x, y, 0)
    # the distance and the time are the portal's: 11 yd, a couple of seconds, no portal ride, nothing inside
    assert r.length == pytest.approx(11, abs=2)
    assert r.walkYards == pytest.approx(11, abs=2) and r.totalYards == pytest.approx(11, abs=2)
    assert r.rideSeconds == 0 and r.totalRide == 0
    assert N.TripSecs(r.walkYards, r.swimYards, r.rideSeconds, 7) < 3
    assert all(r.parts[i].cont == 0 for i in range(1, len(r.parts) + 1))
    # the directions: the walk to the portal, then what's next inside in one line
    steps = steps_of(N)
    assert len(steps) == 2
    assert steps[0].startswith("Walk 11 yd to the portal (Deadmines)")
    assert steps[1].startswith("Then inside: ") and steps[1].endswith("Edwin VanCleef")
    # the panel: at the portal, board it; no walk inside counted in its times
    status = N.Status(x, y, 0)
    assert "Board the portal to Deadmines" in status
    assert "2m" not in status and "842" not in status and "853" not in status
    # the arrow arrives at the portal
    T = ns.Turns
    if T:
        path = T.Path(r)
        assert path.total == pytest.approx(11, abs=2)


def test_further_off_the_panel_says_to_the_portal(inst_env):
    lua, ns = inst_env
    N = ns.Nav
    N.SetStops(lua.table(lua.table(x=VANCLEEF[0], y=VANCLEEF[1], cont=DM, name="Edwin VanCleef")))
    r = N.Route(*SENTINEL_HILL, 0)
    status = N.Status(*SENTINEL_HILL, 0)
    assert "to the portal (then to Deadmines)" in status
    steps = steps_of(N)
    assert any(s.startswith("Then inside: ") for s in steps)
    assert not any(s.startswith("Take the portal") for s in steps)
    assert r.totalYards == r.walkYards  # (nothing past the portal)


def test_inside_the_dungeon_the_walk_inside_is_routed(inst_env):
    lua, ns = inst_env
    N = ns.Nav
    e = ns.Instances[DM].entrances[1]
    ns.Geo.SetOverride(lua.eval(f"{{ x = {DM_INSIDE[0]}, y = {DM_INSIDE[1]}, cont = {DM}, z = {e[6]} }}"))
    N.SetStops(lua.table(lua.table(x=VANCLEEF[0], y=VANCLEEF[1], cont=DM, name="Edwin VanCleef")))
    r = N.Route(*DM_INSIDE, DM)
    assert r.length > 800 and r.walkYards > 800  # (down the mine, through the foundry, out to the cove)
    assert all(r.parts[i].cont == DM for i in range(1, len(r.parts) + 1))
    assert not any(s.startswith("Then inside") for s in steps_of(N))


def test_later_stops_count_no_walk_inside_a_dungeon(inst_env):
    # (a stop after one inside: from the portal out, not through the mine; two stops inside: nothing between them)
    lua, ns = inst_env
    N = ns.Nav
    x, y = near_the_deadmines_portal(lua, ns)
    rz = boss(ns, DM, "Rhahk'Zor")
    N.SetStops(lua.table(
        lua.table(x=rz[3], y=rz[4], cont=DM, name="Rhahk'Zor"),
        lua.table(x=VANCLEEF[0], y=VANCLEEF[1], cont=DM, name="Edwin VanCleef"),
        lua.table(x=SENTINEL_HILL[0], y=SENTINEL_HILL[1], cont=0, name="Sentinel Hill")))
    r = N.Route(x, y, 0)
    names = [N.stops[i].name for i in range(1, len(N.stops) + 1)]
    assert names == ["Rhahk'Zor", "Edwin VanCleef", "Sentinel Hill"]  # (the listed order: the fastest too)
    sts = {names[i - 1]: r.stretches[i] for i in range(1, len(names) + 1)}
    assert sts["Rhahk'Zor"].walk == pytest.approx(11, abs=2)
    # the stretch between the two bosses: all inside, nothing counted
    assert sts["Edwin VanCleef"].walk == 0 and sts["Edwin VanCleef"].ride == 0
    # the stretch out to Sentinel Hill: from the portal's end on the continent, the walk inside left out
    out = sts["Sentinel Hill"]
    legs = [out.legs[i] for i in range(1, len(out.legs) + 1)]
    assert not any(not leg.ride and leg.cont == DM for leg in legs)
    first = next(leg for leg in legs if not leg.ride)
    assert math.dist((first.x1, first.y1), DM_PORTAL) < 10
    assert r.totalYards == pytest.approx(sts["Rhahk'Zor"].walk + out.walk)
    steps = steps_of(N)
    assert sum(1 for s in steps if s.startswith("Then inside: ")) == 2


def test_route_out_of_an_instance_takes_the_portal_back(inst_env):
    lua, ns = inst_env
    legs, _ = ns.Nav.Plan(DM, *VANCLEEF, 7.0, lua.table(x=SENTINEL_HILL[0], y=SENTINEL_HILL[1], cont=0))
    rides = [legs[i].ride for i in range(1, len(legs) + 1) if legs[i].ride]
    assert len(rides) == 1 and rides[0][8] == "portal"


def test_continent_trips_take_no_portal(inst_env):
    lua, ns = inst_env
    # (Westfall to Stormwind: walked; a portal only leads into its instance)
    legs, _ = ns.Nav.Plan(0, *SENTINEL_HILL, 7.0, lua.table(x=-8900.0, y=560.0, cont=0))
    assert all(not legs[i].ride or legs[i].ride[8] != "portal" for i in range(1, len(legs) + 1))


def test_wailing_caverns_portal_is_in_its_cave(inst_env):
    lua, ns = inst_env
    rows = ns.Transports
    portal = next(rows[i] for i in range(1, len(rows) + 1) if rows[i][8] == "portal" and rows[i][4] == WC)
    assert portal[1] == 1
    # (the portal is down in the cave in front of the Wailing Caverns: over its floor)
    v = ns.Passability.OverlayRaw(1, portal[2], portal[3])
    v, grid = v if isinstance(v, tuple) else (v, None)
    assert grid is not None and grid.cave


THANES = 23065  # the Hall of Thanes' level
THANES_DOOR = (-4822.27, -932.42, 399.04)  # where the game takes you in: stood at in game, under Ironforge


def test_hall_of_thanes_entrance_is_where_the_game_takes_you_in(inst_env):
    # (placed from guides 117 yd off, by Ironforge's High Seat and with no height; measured in game 2026-11-22: under
    # the city, between the Mystic Ward and the Great Forge, 100 yd below its streets)
    import json
    from pathlib import Path

    from azerothgps.instances import ENTRANCES, measured_entrance_z
    lua, ns = inst_env
    x, y, z = THANES_DOOR
    e = ns.Instances[THANES].entrances
    assert len(e) == 1 and e[1][1] == 0 and math.dist((e[1][2], e[1][3]), (x, y)) < 3
    rows = ns.Transports
    portal = next(rows[i] for i in range(1, len(rows) + 1) if rows[i][8] == "portal" and rows[i][4] == THANES)
    assert portal[1] == 0 and math.dist((portal[2], portal[3]), (x, y)) < 3
    assert portal.z1 == pytest.approx(z, abs=3)  # (the walk there ends on its floor, not the streets at 502)
    assert portal[9] == "Dun Morogh"
    known = json.loads(Path(ENTRANCES).read_text(encoding="utf-8"))["3065"]
    assert len(known) == 1 and math.dist(known[0][1:3], (x, y)) < 3 and known[0][3] == pytest.approx(z, abs=3)
    assert measured_entrance_z(3065, 0, *known[0][1:3]) == pytest.approx(z, abs=3)
    assert measured_entrance_z(36, 0, -11208.7, 1675.9) is None  # (the Deadmines': no height measured)
    # a trip there from Ironforge's gate ends at it (the portal, then where it puts you)
    legs, _ = ns.Nav.Plan(0, -5020.0, -830.0, 7.0, lua.table(x=-105.5, y=0.8, cont=THANES))
    assert legs[2].ride and legs[2].ride[8] == "portal"
    assert math.dist((legs[1].x2, legs[1].y2), (x, y)) < 3


def test_instance_map_view_helpers(inst_env):
    lua, ns = inst_env
    load(lua, ns, "GPSFrame.lua")
    G, P = ns.GPS, ns.Passability
    assert G.InstanceOf(DM) == DM and G.InstanceOf(0) is None and G.InstanceOf(10001) is None
    # the map fitted to the instance's grid: every boss and the way in are on it
    x0, x1, y0, y1 = P.GridBounds(DM)
    inst = ns.Instances[DM]
    for i in range(1, len(inst.bosses) + 1):
        b = inst.bosses[i]
        assert x0 <= b[3] <= x1 and y0 <= b[4] <= y1, b[1]
    assert x0 <= DM_INSIDE[0] <= x1 and y0 <= DM_INSIDE[1] <= y1
    # its floors filled in on the map (no art for dungeons): runs of open ground, and the outline
    for lvl in (DM, 20033):  # (Shadowfang Keep: showed nothing but thin lines over the game world)
        bx0, bx1, by0, by1 = P.GridBounds(lvl)
        G.ClearEdges()
        e = G.BlockEdges(lvl, (bx0 + bx1) / 2, (by0 + by1) / 2, max(bx1 - bx0, by1 - by0) / 2)
        assert len(e) > 400 and len(e.fill) > 300 and e.step <= 4
    # entrance icons per continent, at the continent end of the portal
    ents = G.InstanceEntrances(0)
    dm = [ents[i] for i in range(1, len(ents) + 1) if ents[i].level == DM]
    assert len(dm) == 1 and dm[0].cont == 0 and dm[0].x == pytest.approx(-11208.7, abs=0.2)
    names1 = {G.InstanceEntrances(1)[i].name for i in range(1, len(G.InstanceEntrances(1)) + 1)}
    assert "Wailing Caverns" in names1 and "Deadmines" not in names1
    # the Scarlet Monastery's wings share a spot: one icon on a continent's map
    sm = [ents[i] for i in range(1, len(ents) + 1) if "Scarlet Monastery" in ents[i].name]
    if len(sm) > 1:
        assert any(not e.shared for e in sm) and any(e.shared for e in sm)


def test_boss_kills_mark_boss_stops_done(inst_env):
    lua, ns = inst_env
    load(lua, ns, "GPSFrame.lua")
    N, G = ns.Nav, ns.GPS
    lua.execute('GetInstanceInfo = function() return "Deadmines", "party", 1, "Normal", 5, 0, false, 36 end')
    lua.execute("time = function() return 1000 end")
    assert N.CurrentInstance() == DM
    assert N.NpcOf("Creature-0-5250-36-12-639-00001A2B3C") == 639
    assert N.NpcOf("Player-5250-0ABCDEF1") is None
    # the route: the bosses in the usual order, the optional ones left out
    stops, dead = G.BossStops(DM)
    names = [stops[i].name for i in range(1, len(stops) + 1)]
    assert names[0] == "Rhahk'Zor" and names[-1] == "Edwin VanCleef" and dead == 0
    assert "Miner Johnson" not in names and "Cookie" not in names
    N.SetStops(stops, True)  # (kept in that order: a dungeon's level)
    assert N.stops[1].name == "Rhahk'Zor" and N.stops[1].boss == 644
    rz = boss(ns, DM, "Rhahk'Zor")
    # standing at the boss doesn't count: it has to die
    N.Status(rz[3], rz[4], 36)
    assert N.stops[1].name == "Rhahk'Zor"
    # its death in the combat log (by NPC entry): on to the next one
    assert N.BossKilled(DM, 644) == 1
    N.Status(rz[3], rz[4], 36)
    assert N.stops[1].name == "Sneed"
    # ENCOUNTER_END's DungeonEncounter id, from anywhere in the dungeon
    sneed = boss(ns, DM, "Sneed")
    assert N.BossKilled(DM, None, sneed.enc[1]) == 1
    N.Status(*DM_INSIDE, 36)
    assert N.stops[1].name == "Gilnid"
    # a new boss route leaves out the dead ones
    stops, dead = G.BossStops(DM)
    assert dead == 2 and stops[1].name == "Gilnid"
    # another instance, or hours later: started over
    lua.execute("time = function() return 1000 + 4 * 3600 end")
    assert not N.BossDead(lua.table(cont=DM, boss=644))
    assert N.BossKilled(WC, None, None, "no such boss") == 0
    assert not N.BossDead(lua.table(cont=DM, boss=644))


def test_instance_maps_use_the_games_minimap_art(inst_env):
    lua, ns = inst_env
    load(lua, ns, "Data/Interiors.lua", "Data/Instances.lua", "GPSFrame.lua")  # (Interiors.lua first, as the toc)
    G, P = ns.GPS, ns.Passability
    lua.execute("GetMinimapZoneText = function() return '' end IsIndoors = function() return true end")
    with_art = []
    for lvl in sorted(int(k) for k in ns.Instances.keys()):
        mid = ns.CityLevels[lvl].base
        places = ns.Interiors[mid]
        if not places:
            continue
        with_art.append(ns.Instances[lvl].name)
        # its models' art lies over its walk grid (same coordinates)
        x0, x1, y0, y1 = P.GridBounds(lvl)
        over = [places[i] for i in range(1, len(places) + 1)
                if places[i][8] >= x0 and places[i][6] <= x1 and places[i][9] >= y0 and places[i][7] <= y1]
        assert over, ns.Instances[lvl].name
        cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
        zoom = max(x1 - x0, y1 - y0) / 2
        assert len(G.LayoutInstanceArt(cx, cy, lvl, 0, zoom, 200)) > 0, ns.Instances[lvl].name
    assert "Shadowfang Keep" in with_art and "Deadmines" in with_art and len(with_art) >= 20
    # floors: stacked ones apart (Shadowfang Keep's), a cave going down one (the Stockade's)
    SFK = 20033
    floors = G.InstanceFloors(SFK)
    assert len(floors) >= 3 and len(G.InstanceFloors(20034)) == 1
    lows = [floors[i][1] for i in range(1, len(floors) + 1)]
    assert lows == sorted(lows)
    # one floor's art is less than all of them
    x0, x1, y0, y1 = P.GridBounds(SFK)
    cx, cy, zoom = (x0 + x1) / 2, (y0 + y1) / 2, max(x1 - x0, y1 - y0) / 2
    every = len(G.LayoutInstanceArt(cx, cy, SFK, 0, zoom, 200))
    top = len(G.LayoutInstanceArt(cx, cy, SFK, 0, zoom, 200, floors[len(floors)]))
    assert 0 < top < every
    # the player's floor, by height: the one they stand on (counted from the top)
    ns.settings = lua.eval("{ gps = { zoom = 150 } }")
    assert G.ShownFloor(SFK, floors[1][1] + 1) == len(floors)
    assert G.ShownFloor(SFK, floors[len(floors)][1] + 1) == 1
    assert G.ShownFloor(SFK, None) == 0  # (not in it: all of them)


def test_right_click_leaves_a_dungeons_map_for_the_view_it_came_from(inst_env):
    lua, ns = inst_env
    load(lua, ns, "GPSFrame.lua")
    G = ns.GPS
    ns.settings = lua.eval("{ gps = { zoom = 500 } }")
    # from the terrain view, looking somewhere (not following)
    lua.eval("function(G) G.BrowseToTerrain() end")(G)  # (no browse: nothing happens)
    G.ShowEntrance(lua.table(0, -11208.7, 1675.9))  # the Deadmines' entrance, terrain view
    G.SetZoom(700)
    G.ShowInstance(DM)
    browse, free = G.BrowseState()
    assert free.instance == DM and free.cont == DM
    G.TerrainZoomOut()  # right-click (terrain style)
    browse, free = G.BrowseState()
    assert browse is None and free.cont == 0 and free.x == pytest.approx(-11208.7)
    assert ns.settings.gps.zoom == pytest.approx(700)  # (its zoom too)
    # from a zone's map (World Map style): back to that map
    westfall = next(k for k in ns.Maps.keys() if ns.Maps[k].name == "Westfall" and ns.Maps[k].type == 3)
    G.Browse(westfall)
    G.ShowInstance(DM)
    assert G.BrowseState()[0] is None
    G.ZoomOut()  # right-click (map style)
    assert G.BrowseState()[0] == westfall
    # following the player: back to following
    G.Follow()
    G.ShowInstance(DM)
    G.TerrainZoomOut()
    assert G.BrowseState()[1] is None


def test_plus_and_minus_step_a_dungeons_floors(inst_env):
    lua, ns = inst_env
    load(lua, ns, "Data/Interiors.lua", "Data/Instances.lua", "GPSFrame.lua")
    G = ns.GPS
    ns.settings = lua.eval("{ gps = { zoom = 500 } }")
    lua.execute("UnitPosition = function() return nil end")
    SFK = 20033
    n = len(G.InstanceFloors(SFK))
    G.ShowInstance(SFK)
    fit = ns.settings.gps.zoom
    assert G.ShownFloor(SFK, None) == 0  # all floors
    assert not G.FloorStep(True)  # (above all of them: nothing)
    for k in range(1, n + 1):  # "-": down from the top, the zoom kept
        assert G.FloorStep(False)
        assert G.ShownFloor(SFK, None) == k and ns.settings.gps.zoom == fit
    assert not G.FloorStep(False)  # (the bottom floor)
    for k in range(n - 1, -1, -1):  # "+": back up, then all of them
        assert G.FloorStep(True) and G.ShownFloor(SFK, None) == k
    # one floor only (the Stockade): no stepping
    G.ShowInstance(20034)
    assert not G.FloorStep(False)


def test_dungeon_route_holds_off_other_routes(inst_env):
    lua, ns = inst_env
    load(lua, ns, "GPSFrame.lua")
    N, G = ns.Nav, ns.GPS
    ns.settings = lua.eval("{ gps = { zoom = 500, dungeonRoute = true } }")
    ns.Print = lua.eval("function() end")
    lua.execute('GetInstanceInfo = function() return "Deadmines", "party", 1, "Normal", 5, 0, false, 36 end')
    lua.execute("UnitPosition = function() return -14.6, -385.5, 62, 36 end")
    G.DungeonEntered()  # in: its boss route
    assert N.stops[1].name == "Rhahk'Zor" and N.DungeonLocked()
    other = lua.table(x=-100.0, y=-500.0, cont=DM, name="somewhere")
    assert not N.SetStops(lua.table(other))  # held off
    assert not N.AddStop(other)
    assert N.stops[1].name == "Rhahk'Zor"
    G.DungeonEntered()  # (a /reload in there: kept, not started over)
    assert N.stops[1].name == "Rhahk'Zor"
    G.SetDungeonRoute(False)  # off: routes are the player's
    assert len(N.stops) == 0 and not N.DungeonLocked()
    assert N.SetStops(lua.table(other))
    G.SetDungeonRoute(True)  # back on in there: the boss route again
    assert N.stops[1].name == "Rhahk'Zor"
    # out of the dungeon: its boss route ends
    lua.execute('GetInstanceInfo = function() return "Westfall", "none", 0, "", 0, 0, false, 0 end')
    G.DungeonEntered()
    assert len(N.stops) == 0 and not N.DungeonLocked()
    # the position hidden in there: not started
    lua.execute('GetInstanceInfo = function() return "Deadmines", "party", 1, "Normal", 5, 0, false, 36 end')
    lua.execute("UnitPosition = function() return nil end")
    G.DungeonEntered()
    assert len(N.stops) == 0


def test_a_dungeons_map_shows_the_usual_way_through(inst_env):
    lua, ns = inst_env
    load(lua, ns, "GPSFrame.lua")
    G = ns.GPS
    order = G.BossOrder(DM)
    names = [order[i][1] for i in range(1, len(order) + 1)]
    assert names[0] == "Rhahk'Zor" and names[-1] == "Edwin VanCleef" and "Cookie" not in names
    path, zs, legs = G.SuggestedPath(DM)
    pts = [(path[i], path[i + 1]) for i in range(1, len(path), 2)]
    assert len(legs) == len(order)  # (a stretch to each boss)
    assert len(pts) > 20
    assert math.hypot(pts[0][0] - DM_INSIDE[0], pts[0][1] - DM_INSIDE[1]) < 1  # from the way in
    last = order[len(order)]
    assert math.hypot(pts[-1][0] - last[3], pts[-1][1] - last[4]) < 15  # to the last boss
    # past every boss, in order
    at = 0
    for b in names:
        row = boss(ns, DM, b)
        near = [k for k, (x, y) in enumerate(pts) if k >= at and math.hypot(x - row[3], y - row[4]) < 15]
        assert near, b
        at = near[0]
    # no long straight cuts (a gap the floors don't quite close is crossed within layers.GAP_MAX)
    for (x1, y1), (x2, y2) in zip(pts, pts[1:]):
        assert math.hypot(x2 - x1, y2 - y1) <= 60, ((x1, y1), (x2, y2))


def test_a_kill_moves_the_dungeons_map_on_to_the_next_boss(inst_env):
    lua, ns = inst_env
    load(lua, ns, "GPSFrame.lua")
    G, N = ns.GPS, ns.Nav
    lua.execute("time = function() return 1000 end")
    i, b = G.NextBoss(DM)
    assert i == 1 and b[1] == "Rhahk'Zor"
    N.BossKilled(DM, 644)  # Rhahk'Zor
    i, b = G.NextBoss(DM)
    assert i == 2 and b[1] == "Sneed"
    for row in G.BossOrder(DM).values():
        N.BossKilled(DM, row[2])
    assert G.NextBoss(DM) is None  # (all down)


def test_wow_forevers_own_dungeons_have_their_map_bosses_and_entrances(inst_env):
    # Karazhan Crypts (map 2875): no walk network (no spawns anywhere), but its terrain's minimap
    # tiles for its map, its bosses from the client's encounters (no spots), its way in (researched)
    lua, ns = inst_env
    load(lua, ns, "Data/Minimap.lua", "Data/Interiors.lua", "Data/Instances.lua", "GPSFrame.lua")
    G, N = ns.GPS, ns.Nav
    KC = 22875
    lvl = ns.CityLevels[KC]
    assert lvl and lvl.instance and lvl.terrain and lvl.base == 2875
    assert ns.MinimapTiles[2875] is not None
    x0, x1, y0, y1 = G.InstanceBounds(KC)
    assert x1 - x0 > 500 and y1 - y0 > 500  # (its tiles)
    ents = G.InstanceEntrances(0)
    kc = [ents[i] for i in range(1, len(ents) + 1) if ents[i].level == KC]
    assert kc and kc[0].x == pytest.approx(-11100.0, abs=1)  # (Deadwind Pass, behind Karazhan)
    # the bosses: no spots, so no boss route, but the next one and kills (by name) count
    lua.execute("time = function() return 1000 end")
    i, b = G.NextBoss(KC)
    assert i == 1 and b[3] is None
    stops, dead = G.BossStops(KC)
    assert len(stops) == 0 and dead == 0
    assert N.BossKilled(KC, None, None, b[1]) == 1
    assert G.NextBoss(KC)[0] == 2  # (on to the second: the first's name counted it, not all of them)


def test_an_instance_with_no_map_yet_opens_nothing(inst_env):
    # (Kooki3z, 2026-11-23: a click on Nightmare Grove, new in this client, showed the Eastern Kingdoms' art with a few
    # of its tiles pasted on, far apart; "if there are no maps yet for something new just make left click do nothing",
    # and its tooltip says so)
    lua, ns = inst_env
    load(lua, ns, "Data/Minimap.lua", "Data/Interiors.lua", "Data/Instances.lua", "GPSFrame.lua")
    G = ns.GPS
    ns.settings = lua.eval("{ gps = { zoom = 500 } }")
    NG, KC = 22832, 22875
    assert ns.CityLevels[NG] and ns.MinimapTiles[2832] is not None  # (tiles, but in patches far apart)
    assert not G.InstanceHasMap(NG)
    assert G.InstanceHasMap(DM) and G.InstanceHasMap(KC)  # (a floor grid; one piece of tiles)
    G.ShowEntrance(lua.table(0, -10382.7, -408.7))  # (its way in in Duskwood, terrain view)
    assert not G.ShowInstance(NG)
    browse, free = G.BrowseState()
    assert free.instance is None and free.cont == 0 and free.x == pytest.approx(-10382.7)
    # a view of it saved before: back to following
    G.ApplyView(lua.eval(f"{{ x = 0, y = 0, cont = {NG}, instance = {NG} }}"))
    assert G.BrowseState()[1] is None
    # the maps there are still open
    assert G.ShowInstance(DM) and G.BrowseState()[1].instance == DM
    assert G.ShowInstance(KC) and G.BrowseState()[1].instance == KC
    # every locale says it
    for loc in ("deDE", "esES", "esMX", "frFR", "itIT", "koKR", "ptBR", "ruRU", "zhCN", "zhTW"):
        text = (ADDON / "Locales" / f"{loc}.lua").read_text(encoding="utf-8")
        assert 'L["Map and routes inside coming soon"]' in text and 'L["Then inside: %s"]' in text, loc


@pytest.mark.parametrize("level,first,last,also", [
    (22999, "Witherfang", "Rath'mael", ("The Butcher", "Bjork")),  # (the Ruins of Lordaeron: round its U, clockwise)
    (23065, "Faldrim Anvilmar", "Durgen Dirgehammer", ("Infurnus", "Plunder")),  # (the Hall of Thanes)
])
def test_guide_placed_dungeons_have_their_usual_way_through(inst_env, level, first, last, also):
    # (asked 2026-11-06) WoW Forever's own dungeons have no spawns or ways in in the server's data: where you appear
    # and the bosses stand come from public guides' maps fitted onto the game's minimap art
    # (overrides/instance_spots.json, instances.add_guide_spots), so they're built like the others: their roads, the
    # usual way through past every boss in order, the boss route
    lua, ns = inst_env
    load(lua, ns, "Data/Minimap.lua", "Data/Interiors.lua", "Data/Instances.lua", "GPSFrame.lua")
    G = ns.GPS
    inst = ns.Instances[level]
    assert inst and not inst.terrain and len(inst.entrances) == 1
    order = G.BossOrder(level)
    names = [order[i][1] for i in range(1, len(order) + 1)]
    assert names[0] == first and names[-1] == last and all(n in names for n in also)
    stops, _dead = G.BossStops(level)
    assert len(stops) == len(order)  # (a boss route: every boss has its spot)
    path, _zs, legs = G.SuggestedPath(level)
    pts = [(path[i], path[i + 1]) for i in range(1, len(path), 2)]
    assert len(legs) == len(order) and len(pts) > 20
    at = 0
    for n in names:  # (past every boss, in order)
        row = boss(ns, level, n)
        near = [k for k, (x, y) in enumerate(pts) if k >= at and math.hypot(x - row[3], y - row[4]) < 20]
        assert near, n
        at = near[0]
    P = ns.Passability
    for (x1, y1), (x2, y2) in zip(pts, pts[1:]):  # (no cuts through walls: open floor all along, a long hall too)
        n = max(1, int(math.hypot(x2 - x1, y2 - y1) / 2))
        shut = sum(not P.IsOpen(level, x1 + (x2 - x1) * k / n, y1 + (y2 - y1) * k / n) for k in range(n + 1))
        assert shut <= 2 or n <= 5, ((x1, y1), (x2, y2), shut)  # (a few yards onto a boss's spot: closed there)


def test_the_ruins_of_lordaeron_keep_their_terrain_art_under_their_buildings(inst_env):
    # (a guide-placed dungeon on its terrain: its minimap tiles drawn under its models' art, the streets round its
    # buildings; the Hall of Thanes' terrain is a flat placeholder, its models' art alone)
    lua, ns = inst_env
    load(lua, ns, "Data/Minimap.lua", "Data/Interiors.lua", "Data/Instances.lua", "GPSFrame.lua")
    G = ns.GPS
    assert ns.CityLevels[22999].terrain and ns.MinimapTiles[2999] is not None
    assert not ns.CityLevels[23065].terrain
    e = ns.Instances[22999].entrances[1]
    quads = G.LayoutDungeon(e[4], e[5], 22999, 0, 300, 200)
    assert len(quads) > 4


def test_show_world_browses_the_world_map(inst_env):
    lua, ns = inst_env
    load(lua, ns, "GPSFrame.lua")
    G = ns.GPS
    ns.settings = lua.eval("{ gps = { zoom = 500 } }")
    G.ShowWorld()
    browse, free = G.BrowseState()
    assert browse is not None and ns.Maps[browse].worldFrames  # (the world map: both continents)
    G.Follow()
    assert G.BrowseState()[0] is None


def test_zephras_isle_is_an_inset_on_the_world_map(inst_env):
    lua, ns = inst_env
    load(lua, ns, "GPSFrame.lua")
    G = ns.GPS
    ns.settings = lua.eval("{ gps = { zoom = 500 } }")
    it = G.InsetAt(0.48, 0.1)  # (in the sea north of the Maelstrom)
    assert it is not None and ns.Maps[it.map].name == "Zephras Isle" and ns.Maps[it.map].continent == 2991
    assert G.InsetAt(0.2, 0.5) is None  # (Kalimdor)
    b = lua.table(-100.0, -200.0, 900.0, 1300.0)
    ib = G.InsetBounds(it, b)  # (its rectangle inside the world map's, north-west corner at u0, v0)
    assert ib[4] == pytest.approx(1300 - it.u0 * 1500) and ib[3] == pytest.approx(900 - it.v0 * 1000)
    # the world map opens for a character on Zephras Isle too (no place of its own on the art)
    ns.Geo.PlayerWorld = lua.eval("function() return 3000, 1000, 2991 end")
    G.ShowWorld()
    browse, _ = G.BrowseState()
    assert browse is not None and ns.Maps[browse].worldFrames
    # clicked from the terrain view: the island's terrain, all of it in view
    G.OpenInset(it)
    browse, free = G.BrowseState()
    assert browse is None and free.cont == 2991 and ns.settings.gps.zoom >= 2000
    # clicked in a map style: its map
    ns.settings.gps.style = "zone"
    G.ShowWorld()
    G.OpenInset(it)
    assert G.BrowseState()[0] == it.map
    G.Follow()


def test_no_terrain_view_in_the_open_sea(inst_env):
    lua, ns = inst_env
    load(lua, ns, "Data/Minimap.lua", "GPSFrame.lua")
    G = ns.GPS
    assert G.HasTerrain(0, -9460.0, 60.0)  # Goldshire
    assert not G.HasTerrain(0, -10500.0, 5200.0)  # (the sea far west of Westfall: the terrain view would be black)


def test_the_wheel_keeps_a_looked_at_terrain_view_terrain(inst_env):
    lua, ns = inst_env
    load(lua, ns, "GPSFrame.lua")
    G = ns.GPS
    ns.settings = lua.eval("{ gps = { zoom = 500 } }")
    G.LookAt(0, -9460.0, 60.0, 2950.0)  # (another addon's view, wider than the wheel's own limit)
    for _ in range(10):
        z = G.WheelZoom(1.25)
    assert z == pytest.approx(2950.0) and z < G.MINIMAP_MAX_ZOOM  # (never out to map art)
    assert G.WheelZoom(0.8) == pytest.approx(2360.0)  # (in, as usual)
    for _ in range(10):
        z = G.WheelZoom(1.25)
    assert z == pytest.approx(2500.0)  # (back out: up to the wheel's own limit)
    # a map being browsed still zooms out freely
    westfall = next(k for k in ns.Maps.keys() if ns.Maps[k].name == "Westfall" and ns.Maps[k].type == 3)
    G.Browse(westfall)
    z0 = G.WheelZoom(1.0)
    assert G.WheelZoom(1.25) == pytest.approx(z0 * 1.25)
    G.Follow()

def test_blackrock_depths_entrance_has_its_measured_height(inst_env):
    # (Kooki3z stood at Blackrock Depths' way in, 2026-11-23: (-7179.5, -922.7), z 166.2, deep inside Blackrock Mountain
    # with its floors stacked: the walk there ends on that floor)
    import math
    lua, ns = inst_env
    rows = ns.Transports
    portal = next(rows[i] for i in range(1, len(rows) + 1) if rows[i][8] == "portal" and rows[i][4] == 20230)
    assert math.dist((portal[2], portal[3]), (-7179.5, -922.7)) < 3
    assert portal.z1 == pytest.approx(166.2, abs=3)



def _portals(ns):
    rows = ns.Transports
    return [rows[i] for i in range(1, len(rows) + 1) if rows[i][8] == "portal"]


def test_every_entrance_has_its_height(inst_env):
    # (Kooki3z, 2026-11-23, after two were measured by hand: "Can you determine this automatically for all dungeon/raid
    # entrances?" instances.entrance_height: measured, else the server's exit teleport, else the client's trigger, else
    # the floor there; each checked against the floors at the spot)
    _, ns = inst_env
    portals = _portals(ns)
    assert len(portals) >= 40
    assert all(isinstance(p.z1, (int, float)) for p in portals), [p[10] for p in portals if p.z1 is None]


@pytest.mark.parametrize("level, name, z", [
    (20230, "Blackrock Depths", 166.2),  # measured in game; the exit teleport puts you at 166.1
    (23065, "The Hall of Thanes", 399.0),  # measured in game (under Ironforge, its streets at 502)
    (20036, "Deadmines", 24.6),  # the exit teleport, in the mine (Moonbrook's ground over it: 66.6)
    (20189, "Scarlet Monastery: Graveyard", 160.3),  # the wings' exit teleports, on the courtyard (the ground: 154)
    (20189, "Scarlet Monastery: Cathedral", 160.3),
    (20189, "Scarlet Monastery: Armory", 160.3),
    (20189, "Scarlet Monastery: Library", 160.3),
    (20409, "Molten Core", 180.9),  # the exit teleport, in Blackrock Mountain (the peak over it: 815.7)
    (20329, "Stratholme: Main Gate", 142.8),  # no exit teleport: the gate's floor nearest where you appear inside
    (20469, "Blackwing Lair", 116.8),
    (22999, "Ruins of Lordaeron", 70.4),  # measured in game (its floors there: 57.8 and 70.4)  # from Upper Blackrock Spire's orb: its road there (the trigger's middle: 120.6)
])
def test_entrance_heights_match_their_sources(inst_env, level, name, z):
    _, ns = inst_env
    from azerothgps.instances import EXTRA_WAYS_IN

    # (the ways in written by hand have their own ends: Molten Core's over the Molten Bridge, Blackwing Lair's orb)
    extra = {(round(w["from"][1]), round(w["from"][2])) for w in EXTRA_WAYS_IN}
    hits = [p for p in _portals(ns) if p[4] == level and p[10] == name and (round(p[2]), round(p[3])) not in extra]
    assert hits and all(p.z1 == pytest.approx(z, abs=3) for p in hits), [(p[10], p.z1) for p in hits]


def test_the_walk_to_blackrock_depths_from_searing_gorge_ends_on_its_floor():
    # (Searing Gorge's side of Blackrock Mountain to inside Blackrock Depths: the walk to its portal is routed to the
    # door's floor deep in the mountain (166), not the mountain's terrain over it (274) or Molten Core's ledge)
    from azerothgps.gameharness import start
    lua, ns = start()
    G, N, R = ns.GPS, ns.Nav, ns.Router
    portal = next(p for p in _portals(ns) if p[4] == 20230)
    seen = []
    route = R.Route

    def spy(cont, sx, sy, tx, ty, opts=None):
        seen.append((cont, tx, ty, opts and opts.tz))
        return route(cont, sx, sy, tx, ty, opts)

    R.Route = spy
    try:
        lua.execute("AGPS_POS[1], AGPS_POS[2], AGPS_POS[3] = -7012.5, -1065.1, 0")
        N.SetStops(lua.eval("{ { x = 456.9, y = 34.1, cont = 20230, name = 'Blackrock Depths' } }"), False, "red")
        G.Follow()
        for _ in range(10):
            lua.execute("AGPS_T = AGPS_T + 0.5")
            G.Update()
        st = N.route.stretches[1]
        legs = [st.legs[i] for i in range(1, len(st.legs) + 1)]
        # (the route ends at the portal: the walk inside is the dungeon's map's, N.OutsideInstances)
        assert st.inside and st.inside.ride[8] == "portal" and st.inside.ride[4] == 20230
        walk = legs[-1]
        assert walk.walk and (walk.x2, walk.y2) == (portal[2], portal[3])
        tz = [t for c, x, y, t in seen if c == 0 and (x, y) == (portal[2], portal[3])]
        assert tz and all(t == pytest.approx(166.2, abs=3) for t in tz)
        part = N.route.parts[1]
        assert math.dist((part.pts[len(part.pts) - 1], part.pts[len(part.pts)]), (portal[2], portal[3])) < 3
    finally:
        R.Route = route
        N.Clear()


class _Floors:
    def __init__(self, fl):
        self.fl = fl

    def at(self, cont, x, y):
        return self.fl


def _inst(map_id=36):
    from azerothgps.instances import Instance
    return Instance(map_id, "Test", False, None)


def test_entrance_height_takes_the_best_source_and_checks_the_floor():
    from azerothgps.instances import ENTRANCE_SNAP, entrance_height
    server = {"teleports": [{"id": 1, "name": "Out", "map": 0, "x": 10.0, "y": 20.0, "z": 101.0}]}
    trig = [{"ID": 7, "ContinentID": 0, "Pos": (300.0, 300.0, 55.0)}]
    e = (0, 10.0, 20.0, 101.0, 500.0, 500.0, 0.0, "In")
    # the exit teleport's height, on a model floor a yard under it (the terrain far over: the cave's roof)
    h = entrance_height(_inst(), e, server, trig, _Floors([(100.0, "model"), (160.0, "terrain")]))
    assert (h["z"], h["source"], h["off"], h["snapped"]) == (101.0, "exit teleport", False, False)
    # off every floor by a few yards: onto the nearest
    h = entrance_height(_inst(), e, server, trig, _Floors([(94.0, "model")]))
    assert h["z"] == 94.0 and h["snapped"]
    # off by more than ENTRANCE_SNAP: kept, flagged
    h = entrance_height(_inst(), e, server, trig, _Floors([(101.0 - ENTRANCE_SNAP - 5, "terrain")]))
    assert h["z"] == 101.0 and h["off"]
    # no height: a client trigger near the spot gives one
    e2 = (0, 305.0, 300.0, None, 900.0, 900.0, 0.0, "In")
    h = entrance_height(_inst(), e2, server, trig, _Floors([(54.0, "terrain")]))
    assert (h["z"], h["source"]) == (55.0, "entrance trigger")
    # nothing: the floor there, the terrain's; the one nearest where you appear when the instance is in the world's
    # own coordinates (Stratholme's main gate)
    e3 = (0, 1000.0, 1000.0, None, 5000.0, 5000.0, 0.0, "In")
    assert entrance_height(_inst(), e3, server, trig, _Floors([(30.0, "model"), (12.0, "terrain")]))["z"] == 12.0
    e4 = (0, 1000.0, 1000.0, None, 1010.0, 1005.0, 31.0, "In")
    assert entrance_height(_inst(), e4, server, trig, _Floors([(30.0, "model"), (12.0, "terrain")]))["z"] == 30.0


def test_a_measured_entrance_comes_first_and_moves_the_spot():
    # (Blackrock Depths': stood at 1.2 yd from the server's exit teleport; a full `instances --write` kept the server's
    # spot and lost the height when the match was within 1 yd)
    from azerothgps.instances import entrance_height, measured_entrance
    assert measured_entrance(230, 0, -7178.4, -922.2) == pytest.approx((-7179.5, -922.7, 166.2))
    assert measured_entrance(2999, 0, 1805.0, 186.0) == pytest.approx((1804.8, 179.7, 70.4))  # (6.3 yd off)
    e = (0, -7179.5, -922.7, 166.1, 456.9, 34.1, -68.1, "Blackrock Depths - Entering")
    h = entrance_height(_inst(230), e, {"teleports": []}, [], _Floors([(274.3, "terrain")]))
    assert (h["z"], h["source"]) == (166.2, "measured")


@pytest.mark.parametrize("level", [
    20230,  # Blackrock Depths: its door 108 yd under the side of Blackrock Mountain (Kooki3z's report)
    20036,  # the Deadmines: in the mine under Moonbrook
    20043,  # Wailing Caverns: in its cave under the Barrens
    20249,  # Onyxia's Lair, a raid: in its cave in Dustwallow Marsh
])
def test_a_dungeons_icon_stop_is_its_door_and_not_reached_from_the_ground_over_it(level):
    # (Kooki3z 2026-11-23, on the side of Blackrock Mountain with Blackrock Depths' icon double-clicked: "Arrive at
    # destination, 6 yd, 0 s", "this is on the mountain, says I'm here"; the stop was the icon's spot with no height)
    from azerothgps.gameharness import start
    lua, ns = start()
    G, N = ns.GPS, ns.Nav
    portal = next(p for p in _portals(ns) if p[4] == level)
    cont = portal[1]
    ents = G.InstanceEntrances(cont)
    e = next(ents[i] for i in range(1, len(ents) + 1) if ents[i].level == level)
    assert e.x == pytest.approx(portal[2]) and e.y == pytest.approx(portal[3])
    # on the ground right over its door, outdoors
    x, y = portal[2] + 4, portal[3] + 4
    lua.execute("IsIndoors = function() return AGPS_INDOORS end; AGPS_INDOORS = false")
    lua.execute(f"AGPS_POS[1], AGPS_POS[2], AGPS_POS[3] = {x}, {y}, {cont}")
    assert G.AddStopAt(e.x, e.y, e.name, e.cont)  # (its icon double-clicked)
    G.ConfirmRoute()
    try:
        for _ in range(10):
            lua.execute("AGPS_T = AGPS_T + 0.5")
            G.Update()
        # the stop is its door, at the door's height
        d = N.stops[1]
        assert d and d.z == pytest.approx(portal.z1)
        assert N.EntranceUnderGround(d)
        # not "Arrived" up there: by the way in, not straight down through the ground
        status = str(N.Status(x, y, cont))
        assert "Arrived" not in status, status
        assert N.stops[1] and N.route
        part = N.route.parts[1]
        assert N.route.length > 20 and len(part.pts) > 4, (N.route.length, len(part.pts))
        # in at its door (indoors): there
        lua.execute(f"AGPS_INDOORS = true; AGPS_POS[1], AGPS_POS[2] = {portal[2] + 1}, {portal[3]}")
        assert "Arrived" in str(N.Status(portal[2] + 1, portal[3], cont))
    finally:
        N.Clear()


def _walk_the_route(lua, ns, x, y, cont, steps=60, stride=4.0):
    """Walks the player along the route as drawn, `stride` yd a step; returns the maneuvers seen and the last status."""
    G, N, T = ns.GPS, ns.Nav, ns.Turns
    seen, status = [], None
    for _ in range(steps):
        for _ in range(2):
            lua.execute("AGPS_T = AGPS_T + 0.5")
            G.Update()
        status = str(N.Status(x, y, cont))
        if "Arrived" in status or not N.route:
            break
        _, ms = T.Ahead(N.route, "stop")
        seen += [str(ms[i].text) for i in range(1, len(ms) + 1)] if ms else []
        p = N.route.parts[1]
        pts = [(p.pts[i], p.pts[i + 1]) for i in range(1, len(p.pts), 2)]
        left = stride
        for (ax, ay), (bx, by) in zip(pts, pts[1:]):
            if math.dist((x, y), (ax, ay)) > 0.01 and left == stride:
                ax, ay = x, y
            d = math.dist((ax, ay), (bx, by))
            if d >= left:
                x, y = ax + (bx - ax) * left / d, ay + (by - ay) * left / d
                break
            x, y, left = bx, by, left - d
        lua.execute(f"AGPS_POS[1], AGPS_POS[2] = {x}, {y}")
    return seen, status


@pytest.mark.parametrize("level,start,floor", [
    # Blackrock Spire: its entrance halls, floors over each other; the upper one 273 by his recorded walk (1795411101),
    # 266 while the walk's road had its end heights only, straight between (1.4.2: Router.ZBends)
    (20229, (-7546.0, -1270.0), 273.0),
    (20230, (-7200.0, -950.0), None),  # Blackrock Depths: the hall to its door
])
def test_a_dungeons_door_in_halls_under_a_mountain_is_walked_on_their_floor_and_arrived_at(level, start, floor):
    # (Kooki3z 2026-11-23, in Blackrock Spire's entrance halls with its door the stop: "said 3 yd up then went away",
    # "Continue straight, then make a U-turn in 37 yd". The halls' floors weren't followed (not a capital, a building or
    # a layered cave), so the route started on whichever floor's road was nearest. "Maybe for floor routing we use the
    # same logic we do for NPCs": followed as in a building, N.InHallsUnderGround, the door's height its floor)
    from azerothgps.gameharness import start as start_game
    lua, ns = start_game()
    G, N = ns.GPS, ns.Nav
    portal = next(p for p in _portals(ns) if p[4] == level)
    x, y = start
    lua.execute("IsIndoors = function() return true end")
    lua.execute(f"AGPS_POS[1], AGPS_POS[2], AGPS_POS[3] = {x}, {y}, 0")
    assert N.InHallsUnderGround(0, portal[2], portal[3]) or N.InHallsUnderGround(0, x, y)
    ents = G.InstanceEntrances(0)
    e = next(ents[i] for i in range(1, len(ents) + 1) if ents[i].level == level)
    assert G.AddStopAt(e.x, e.y, e.name, e.cont)
    G.ConfirmRoute()
    try:
        for _ in range(4):
            lua.execute("AGPS_T = AGPS_T + 0.5")
            G.Update()
        if floor:
            assert N.FollowedZ(0) == pytest.approx(floor, abs=2)  # (its floor followed, as in a building)
        seen, status = _walk_the_route(lua, ns, x, y, 0)
        assert not any("U-turn" in s for s in seen), seen
        assert "Arrived" in status, status
    finally:
        N.Clear()


def test_at_the_door_of_a_dungeon_with_a_stop_inside_it_is_arrived(inst_env):
    # (Kooki3z 2026-11-23: "if player gets to the entrance or anything and it says 0 yds 0 s then we arrived (assuming
    # floor is correct)". A stop inside the Deadmines: the route ends at its door (N.OutsideInstances); there, 0 yd)
    lua, ns = inst_env
    N = ns.Nav
    x, y = near_the_deadmines_portal(lua, ns)
    N.SetStops(lua.table(lua.table(x=VANCLEEF[0], y=VANCLEEF[1], cont=DM, name="Edwin VanCleef")))
    r = N.Route(x, y, 0)
    assert r.length > 5 and "Arrived" not in str(N.Status(x, y, 0))
    p = r.parts[len(r.parts)]
    ex, ey = p.pts[len(p.pts) - 1], p.pts[len(p.pts)]
    assert math.dist((ex, ey), DM_PORTAL) < 3
    ns.Geo.SetOverride(lua.eval(f"{{ x = {ex}, y = {ey}, cont = 0, z = 25, indoors = true }}"))
    lua.execute("GetTime = function() return 100 end")
    assert "Arrived" in str(N.Status(ex, ey, 0))
    assert N.dest is None
