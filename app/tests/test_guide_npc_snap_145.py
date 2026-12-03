"""A guide step at an NPC is that NPC's stop, with its height (Kooki3z 2026-11-30: "if the step is to go to a NPC and its
X, Y matches our data then route to the NPC instead so we know height"), and a flight's way on from its landing starts
on the flight master's floor (Kooki3z 2026-11-30, landing at Thunder Bluff with RestedXP's "Talk to Innkeeper Pala" step
next: "fix thunderbluff flight master, this is what I see when I landed", the route down off the bluff and round).

RestedXP's step is `.goto Thunder Bluff,45.814,64.711`: Pala's spot. Within Layers.GUIDE_NPC_YD (10 yd, its continent,
2D) of a shipped NPC a step's stop is that NPC's (the one its text names, else the nearest); its name stays the step's.
On a flight the way on from the landing was searched from no height: from the ground under Tal, 177 yd up on the bluff."""

import pytest

PALA = (-1300.3, 38.5, 129.3)
PALA_STEP = (-1302.1, 41.9)  # (a few yards off, as a guide's map point can be)
TAL = (-1193.2, 26.1)


@pytest.fixture(scope="module")
def game():
    pytest.importorskip("lupa.lua51")
    from azerothgps.gameharness import start
    lua, ns = start(saved="UnitFactionGroup = function() return 'Horde', 'Horde' end; AGPS_LEVEL = 30\n")
    ns.Nav.FUN = False
    cdb = ns.CharDB()
    cdb.faction = "Horde"
    nodes = "".join(f"{{ nodeID = {n}, known = true }}, " for n in (22, 23, 25, 29, 30, 77))
    cdb.taxiNodes = lua.eval(f"{{ [1414] = {{ nodes = {{ {nodes} }} }} }}")
    ns.Nav.FlightsChanged()
    lua.execute("AGPS_REAL_TAXI_CURRENT = AGPS_NS.Taxi.Current; AGPS_REAL_ON_TAXI = UnitOnTaxi")
    return lua, ns


@pytest.fixture()
def clean(game):
    lua, ns = game
    yield lua, ns
    lua.execute("AGPS_NS.Taxi.Current = AGPS_REAL_TAXI_CURRENT; UnitOnTaxi = AGPS_REAL_ON_TAXI")
    ns.Nav.Clear()


def _insert(lua, ns, x, y, text, z="nil", cont=1):
    N = ns.Nav
    N.Clear()
    assert N.InsertStop(lua.eval(f"{{ x = {x}, y = {y}, z = {z}, cont = {cont}, name = {text!r}, npcText = {text!r}, "
                                 f"rxp = '116:test' }}"), 1, True)
    return N.stops[1]


def _update(lua, ns, n):
    for _ in range(n):
        lua.execute("AGPS_T = (AGPS_T or 1000) + 0.5")
        ns.GPS.Update()


def test_restedxps_innkeeper_step_is_pala_on_the_rise(clean):
    lua, ns = clean
    s = _insert(lua, ns, *PALA_STEP, "Talk to Innkeeper Pala")
    assert (s.x, s.y, s.z) == pytest.approx(PALA)
    assert str(s.npcName) == "Innkeeper Pala" and str(s.name) == "Talk to Innkeeper Pala"


def test_landing_at_thunder_bluff_the_way_on_crosses_the_rise_in_the_air_and_after(clean):
    lua, ns = clean
    N = ns.Nav
    # (on the flight's final approach over Mulgore, north of the bluff, when the step comes up)
    lua.execute("""
      AGPS_FLY = { from = "Sun Rock Retreat, Stonetalon Mountains", to = "Thunder Bluff, Mulgore", start = AGPS_T or 1000 }
      AGPS_NS.Taxi.Current = function() return AGPS_FLY end
      UnitOnTaxi = function() return true end
      AGPS_MAP = 1412; AGPS_POS = { -1000, 150, 1 }
    """)
    _insert(lua, ns, *PALA_STEP, "Talk to Innkeeper Pala")
    _update(lua, ns, 30)
    r = N.route
    assert r is not None and r.flying is not None
    assert r.walkYards < 220, r.walkYards  # (was 267: from the ground under Tal, round and back up)
    assert len(r.legs) == 2  # (the flight, the walk: no lift)
    # (landed by Tal: the route from there at once, over the rise)
    lua.execute(f"""
      UnitOnTaxi = function() return false end
      AGPS_NS.Taxi.Current = AGPS_REAL_TAXI_CURRENT
      AGPS_MAP = 1456; AGPS_POS = {{ {TAL[0]}, {TAL[1]}, 1 }}
    """)
    _update(lua, ns, 2)
    r = N.route
    assert r is not None and not r.flying
    assert not any(r.legs[i].ride for i in range(1, len(r.legs) + 1))
    assert r.totalYards < 220, r.totalYards


def test_no_route_is_worked_out_from_up_in_the_air(clean):
    lua, ns = clean
    N = ns.Nav
    # (a flight whose landing can't be told, no route yet: none from the spot over the land under the flight)
    lua.execute("""
      AGPS_FLY = { from = "Sun Rock Retreat, Stonetalon Mountains", start = AGPS_T or 1000 }
      AGPS_NS.Taxi.Current = function() return AGPS_FLY end
      UnitOnTaxi = function() return true end
      AGPS_MAP = 1412; AGPS_POS = { -1000, 150, 1 }
    """)
    N.Clear()
    N.SetStops(lua.eval(f"{{ {{ x = {PALA[0]}, y = {PALA[1]}, z = {PALA[2]}, cont = 1 }} }}"), False, "red")
    _update(lua, ns, 6)
    assert N.route is None


def _two_npcs_near(lua):
    """Two shipped NPCs of different names 2-6 yd apart on Kalimdor: (a, b) as (name, x, y, z)."""
    lua.execute("""
      AGPS_PAIR = nil
      local list = AGPS_NS.Layers.ShippedNpcs()
      local cells = {}
      for _, n in ipairs(list) do
        local sp = n.spawns
        for i = 1, #sp - 3, 4 do
          if sp[i] == 1 then
            local k = math.floor(sp[i + 1] / 8) * 100000 + math.floor(sp[i + 2] / 8)
            cells[k] = cells[k] or {}
            table.insert(cells[k], { n.name, sp[i + 1], sp[i + 2], sp[i + 3] })
          end
        end
      end
      for _, c in pairs(cells) do
        for i = 1, #c do
          for j = i + 1, #c do
            local d = math.sqrt((c[i][2] - c[j][2]) ^ 2 + (c[i][3] - c[j][3]) ^ 2)
            if not AGPS_PAIR and d >= 2 and d <= 6 and c[i][1] ~= c[j][1] and not c[i][1]:find(c[j][1], 1, true)
                and not c[j][1]:find(c[i][1], 1, true) then
              AGPS_PAIR = { c[i], c[j] }
            end
          end
        end
      end
    """)
    p = lua.eval("AGPS_PAIR")
    assert p is not None
    return tuple(p[1][k] for k in range(1, 5)), tuple(p[2][k] for k in range(1, 5))


def test_a_step_by_two_npcs_is_the_one_it_names_else_the_nearest(clean):
    lua, ns = clean
    a, b = _two_npcs_near(lua)
    # (a point a quarter of the way from a to b: a is nearer)
    x, y = a[1] + (b[1] - a[1]) * 0.25, a[2] + (b[2] - a[2]) * 0.25
    s = _insert(lua, ns, x, y, f"Talk to {b[0]}")
    assert str(s.npcName) == str(b[0]) and (s.x, s.y) == pytest.approx((b[1], b[2]))
    s = _insert(lua, ns, x, y, "Go here")
    assert str(s.npcName) == str(a[0]) and (s.x, s.y) == pytest.approx((a[1], a[2]))


def test_a_step_far_from_any_npc_is_unchanged(clean):
    lua, ns = clean
    x, y = -1800.0, 1600.0  # (Mulgore's open ground, north of Thunder Bluff's mesas)
    assert ns.Layers.GuideNpc(1, x, y, "Kill Plainstriders") is None
    s = _insert(lua, ns, x, y, "Kill Plainstriders", z=155.0)
    assert (s.x, s.y, s.z) == (x, y, 155.0) and s.npcId is None
