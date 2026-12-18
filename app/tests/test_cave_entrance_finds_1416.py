"""Caves' ways in from the data volunteers (1.4.16; Kooki3z 2026-12-17, after Riverglades' Twilight camp at 48.0, 49.2
drew the cave under it on his minimap: "we need to track for new cave entrances").

- The addon (VolunteersPlaces.lua's V.CaveWaySample, opted-in volunteers only): the game saying indoors or out
  (IsIndoors; the minimap's MINIMAP_UPDATE_ZOOM, ZONE_CHANGED*, and the second's look the volunteers already make) notes
  an "e" record where no way in is known near: kind, spot, map, subzone, the way the player went, "cave" over a known
  cave's cells with its key's number, else "open". Never a capital, a building, an instance, nor with Neither.
- Packed and read back the same in Lua and Python (VolunteersComm.lua's V.TYPES and volunteers.py's TYPES), and handed
  only to a Collector that reads it (V.FORMAT 4).
- The daily review (volunteer_review.py, volunteer_caves.py): sightings within a few yards are one opening; Kooki3z's
  own or 2+ outside reporters ship it as one more way into its cave (Data/VolunteerPlaces.lua, added at load to
  Data/Caves.lua's row), with a CHANGELOG count; one outside reporter, or no cave known there, is held and listed.
- A "g" or "e" record in an upload no longer stops the review (the dashboard's places took every typed record for one:
  "unknown typed record 'g'", 1.4.11's guide NPCs)."""

import json

import pytest

from azerothgps import volunteer_caves as VC
from azerothgps import volunteer_dashboard as VD
from azerothgps import volunteer_homes as VH
from azerothgps import volunteers as VO
from test_addon_lua import env  # noqa: F401 (fixture)
from test_volunteer_homes_148 import ELWYNN, _finds, world  # noqa: F401 (fixture)
from test_volunteers_review_daily import ME, OTHER1, OTHER2, T0, b36, c, rec

RIVERGLADES = (-8057.5, -4219.7)  # (48.0, 49.2 in Riverglades, map 2548: the Twilight camp over the cave)
CAVES = """local _, ns = ...
ns.Caves = ns.Caves or {}
ns.Caves[0] = {
  { "Jasperlode Mine", "cave71446", -9154.7, -594.4, { -9170,-600 } },
}
ns.Caves[1] = {
}
"""


def cave_way(kind, x, y, ck=71446, at="cave", cont=0, mapid=ELWYNN, sub="Jasperlode Mine", d=90, first=T0):
    return rec("e", kind, b36(cont), c(x), c(y), c(50.0), b36(mapid), b36(d), at, b36(ck) if ck else "", b36(first),
               b36(first), "1", sub)


# ---- the addon: noting a way in -------------------------------------------------------------------------------------

def _fresh():
    from azerothgps.gameharness import start
    lua, ns = start()
    ns.settings.gps.volunteerRole = "collector"
    ns.Volunteers.Refresh()
    lua.execute("AzerothGPS_Collected = nil; IsIndoors = function() return AGPS_INDOORS == true end")
    return lua, ns


@pytest.fixture(scope="module")
def game():
    pytest.importorskip("lupa.lua51")
    lua, ns = _fresh()
    yield lua, ns
    ns.settings.gps.volunteerRole = "none"
    ns.Volunteers.Refresh()


def _ways(lua):
    t = lua.eval("AzerothGPS_Collected")
    if t is None or t.caveways is None:
        return []
    return [t.caveways[k] for k in t.caveways.keys()]


def _step(lua, ns, x, y, t, indoors, cont=0):
    lua.execute(f"AGPS_POS = {{ {x}, {y}, {cont} }}; AGPS_T = {t}; AGPS_INDOORS = {'true' if indoors else 'false'}")
    return ns.Volunteers.CaveWaySample(t)


def _walk_in(lua, ns, x, y, t0, dx=0.0, dy=3.0):
    """A second outside walking (+dx, +dy) a second, then a step that goes indoors: the record, or None."""
    _step(lua, ns, x - 2 * dx, y - 2 * dy, t0, False)
    _step(lua, ns, x - dx, y - dy, t0 + 1, False)
    return _step(lua, ns, x, y, t0 + 2, True)


def _reset(lua, ns):
    lua.execute("AzerothGPS_Collected = nil")
    ns.Volunteers.caveWas, ns.Volunteers.caveXY, ns.Volunteers.caveLast = None, None, None


def test_going_into_riverglades_cave_is_noted_as_an_open_way_in(game):
    lua, ns = game
    _reset(lua, ns)
    x, y = RIVERGLADES
    assert not ns.Volunteers.CaveWayKnown(0, x, y, ns.Volunteers.CAVE_KNOWN_YD)  # (no way in known there)
    assert not ns.Passability.BuildingAt(0, x, y)
    r = _walk_in(lua, ns, x, y, 1000)
    assert r is not None
    (w,) = _ways(lua)
    assert (w.kind, w.cont, round(w.x, 1), round(w.y, 1), w.at, w.ck, w.n) == ("in", 0, x, y, "open", None, 1)
    assert w.dir == 90  # (walking west, +y: a quarter turn counter-clockwise from north)
    # (and out again, the way back: one more record of its own kind)
    _step(lua, ns, x, y, 1099, True)
    _step(lua, ns, x, y - 3, 1100, False)
    kinds = sorted(w.kind for w in _ways(lua))
    assert kinds == ["in", "out"]
    assert next(w for w in _ways(lua) if w.kind == "out").dir == 270


def test_standing_in_the_opening_is_noted_once(game):
    lua, ns = game
    _reset(lua, ns)
    x, y = RIVERGLADES
    _walk_in(lua, ns, x, y, 2000)
    for i in range(6):  # (in, out, in... at the edge, a second apart)
        _step(lua, ns, x, y + 0.5 * (i % 2), 2003 + i, i % 2 == 1)
    ways = _ways(lua)
    assert [w.n for w in ways] == [1]


def test_no_change_and_no_volunteering_note_nothing(game):
    lua, ns = game
    _reset(lua, ns)
    x, y = RIVERGLADES
    _step(lua, ns, x, y, 3000, True)  # (the first look: nothing to change from)
    _step(lua, ns, x + 3, y, 3001, True)
    assert _ways(lua) == []
    ns.settings.gps.volunteerRole = "none"
    try:
        assert _walk_in(lua, ns, x, y, 3100) is None
        assert lua.eval("AzerothGPS_Collected") is None
    finally:
        ns.settings.gps.volunteerRole = "collector"


def test_a_known_way_in_a_building_and_an_instance_note_nothing(game):
    lua, ns = game
    _reset(lua, ns)
    cave = ns.Caves[0][1]
    wx, wy = cave[5][1], cave[5][2]
    assert _walk_in(lua, ns, wx + 5, wy, 4000) is None  # (5 yd off a way in Data/Caves.lua has)
    x, y = RIVERGLADES
    lua.execute("AGPS_REAL_BUILDING = AGPS_NS.Passability.BuildingAt; AGPS_NS.Passability.BuildingAt = "
                "function() return true end")
    try:
        assert _walk_in(lua, ns, x, y, 4100) is None
    finally:
        lua.execute("AGPS_NS.Passability.BuildingAt = AGPS_REAL_BUILDING")
    lua.execute('IsInInstance = function() return true, "party" end')
    try:
        assert _walk_in(lua, ns, x, y, 4200) is None
    finally:
        lua.execute('IsInInstance = function() return false, "none" end')
    assert _ways(lua) == []


def test_over_a_known_cave_it_names_the_cave(game):
    """A spot on a shipped cave's own cells, past CAVE_KNOWN_YD from its ways in (a mouth the data lacks): "cave" and
    the number of its key."""
    lua, ns = game
    _reset(lua, ns)
    got = lua.eval("""function()
      local P, V = AGPS_NS.Passability, AGPS_NS.Volunteers
      for _, c in ipairs(AGPS_NS.Caves[0]) do
        local n = tonumber(c[2]:match("^cave(%d+)$"))
        for dx = -60, 60, 4 do
          for dy = -60, 60, 4 do
            local x, y = c[3] + dx, c[4] + dy
            local v, g = P.OverlayRaw(0, x, y)
            if v == 0 and g and g.cave and g == AGPS_NS.Terrain[c[2]] and not V.CaveWayKnown(0, x, y, 30)
              and not P.BuildingAt(0, x, y) and not (P.CapitalGridAt and P.CapitalGridAt(0, x, y)) then
              return x, y, n
            end
          end
        end
      end
    end""")()
    assert got is not None
    x, y, n = got
    r = _walk_in(lua, ns, x, y, 5000)
    assert r is not None and (r.at, r.ck) == ("cave", n)


def test_the_events_that_say_indoors_or_out_are_listened_to(game):
    lua, ns = game
    _reset(lua, ns)
    frame = lua.eval("""function()
      for _, w in ipairs(AGPS_WIDGETS) do
        if w._events and w._events.TAXIMAP_OPENED and w._events.MINIMAP_UPDATE_ZOOM then return w end
      end
    end""")()
    assert frame is not None
    assert frame._events["ZONE_CHANGED_INDOORS"] and frame._events["ZONE_CHANGED"]
    x, y = RIVERGLADES
    _step(lua, ns, x, y - 3, 6000, False)
    lua.execute(f"AGPS_POS = {{ {x}, {y}, 0 }}; AGPS_T = 6000.5; AGPS_INDOORS = true")
    frame._scripts.OnEvent(frame, "MINIMAP_UPDATE_ZOOM")
    assert [w.kind for w in _ways(lua)] == ["in"]


# ---- packing ----------------------------------------------------------------------------------------------------------

def test_the_record_packs_and_reads_back_in_lua_and_python(game):
    lua, ns = game
    V = ns.Volunteers
    r = lua.eval("""{ t = "e", kind = "in", cont = 0, x = -8057.5, y = -4219.7, z = 12.3, map = 2548, dir = 90,
      at = "open", first = 1796262928, last = 1796262990, n = 2, sub = "Twilight Camp", tags = { "ab12" } }""")
    text = V.PackTyped("e", r)
    assert text.startswith("!e,in,0,")
    back = V.UnpackTyped(lua.eval("function(s) return { strsplit(',', s) } end")(text))
    assert (back.kind, back.x, back.y, back.z, back.map, back.dir, back.at, back.ck, back.n, back.sub) == \
        ("in", -8057.5, -4219.7, 12.3, 2548, 90, "open", None, 2, "Twilight Camp")
    py = VO.unpack_typed(text)
    assert py["t"] == "e" and (py["x"], py["y"], py["dir"], py["at"], py["sub"], py["tags"]) == \
        (-8057.5, -4219.7, 90, "open", "Twilight Camp", ["ab12"])
    # (Lua's field list is Python's, letter by letter)
    spec = lua.eval("function() local o = {} for i, f in ipairs(AGPS_NS.Volunteers.TYPES.e.fields) do o[i] = f end "
                    "return o end")()
    assert [spec[i] for i in range(1, len(spec) + 1)] == VO.TYPES["e"][1]
    assert V.TYPES.e.tbl == VO.TYPES["e"][0] == "caveways"
    assert V.FORMAT >= V.TYPES.e.since == 4


def test_the_export_carries_them(game):
    lua, ns = game
    _reset(lua, ns)
    _walk_in(lua, ns, *RIVERGLADES, 7000)
    text = ns.Volunteers.ExportText()
    assert ";!e,in," in text or "\n!e,in," in text


# ---- the review -------------------------------------------------------------------------------------------------------

def test_guide_npcs_and_cave_ways_do_not_stop_the_dashboard():
    """1.4.11's "g" records stopped `VD._items` (ValueError: unknown typed record 'g'), and so the daily review."""
    g = {"t": "g", "kind": "missing", "id": None, "cont": 1, "x": 1.0, "y": 2.0, "map": None, "first": T0,
         "last": T0, "n": 1, "name": "Nobody", "tags": []}
    e = {"t": "e", "kind": "in", "cont": 0, "x": 1.0, "y": 2.0, "z": None, "map": ELWYNN, "dir": None, "at": "open",
         "ck": None, "first": T0, "last": T0, "n": 1, "sub": None, "tags": []}
    sub = {"id": "s", "who": "install:x", "day": "2026-12-17", "install": "x", "credit": "", "npcs": [],
           "typed": {"g": [g], "e": [e]}, "reports": []}
    assert VD._items([sub], lambda s, t: False) == []
    caves = VD._items([sub], lambda s, t: False, caves=True)
    assert [(i["t"], i["kind"]) for i in caves] == [("e", "cave")]
    places = VO.typed_places([("x", {"g": [g], "e": [e]})])
    assert "caveways" not in places and "guidenpcs" not in places


def _cave_world(world):
    (world["data"] / "Caves.lua").write_text(CAVES, encoding="utf-8", newline="\n")
    sub = world["submit"]
    # (a mouth of Jasperlode Mine the data lacks, 50 yd from its known one: two outside players agree)
    sub("c1", OTHER1, [cave_way("in", -9140.0, -560.0), cave_way("out", -9142.0, -561.0, d=270)])
    sub("c2", OTHER2, [cave_way("in", -9139.0, -559.0, first=T0 + 60)])
    # (one outside player's only, another mouth: held)
    sub("c3", OTHER1, [cave_way("in", -9300.0, 100.0, first=T0 + 120)])
    # (Kooki3z's own where no cave is known: held for a look, never shipped by itself)
    sub("c4", ME, [cave_way("in", -9600.0, 500.0, ck=None, at="open", sub="Some Camp")])
    # (by the known mouth: listed)
    sub("c5", OTHER2, [cave_way("in", -9165.0, -598.0, first=T0 + 180)])
    sub("c6", OTHER1, [cave_way("in", -9166.0, -597.0, first=T0 + 240)])


def _cave_finds(res):
    return [d for d in res["finds"] if d["ident"][0] == "cave"]


def test_two_players_agreeing_ship_one_more_way_into_the_cave(world):
    _cave_world(world)
    res = world["go"]()
    by = {(round(d["row"]["x"]), round(d["row"]["y"])): d for d in _cave_finds(res)}
    ship = by[(-9140, -560)]
    assert ship["cat"] == "ship_cave" and ship["payload"]["cave"] == "cave71446"
    assert ship["payload"]["name"] == "Jasperlode Mine" and ship["row"]["reporters"] == 2
    assert by[(-9300, 100)]["cat"] == "held" and by[(-9300, 100)]["why"] == ["only one outside reporter"]
    assert by[(-9600, 500)]["cat"] == "held" and by[(-9600, 500)]["why"] == [VC.OPEN_WHY]
    assert by[(-9166, -598)]["cat"] == "listed" and by[(-9166, -598)]["why"] == ["a cave's known way in"]

    places = (world["data"] / VH.PLACES_FILE).read_text(encoding="utf-8")
    assert '[0] = { { -9140.3, -560.0, "cave71446", "Jasperlode Mine" } },' in places
    homes = json.loads(world["hfile"].read_text(encoding="utf-8"))
    assert homes["caves"] == [[0, -9140.3, -560.0, "cave71446", "Jasperlode Mine"]]
    log = world["log"].read_text(encoding="utf-8")
    assert "1 cave way in" in log
    assert "## Held for Kooki3z" in res["text"] and "cave way in \"Some Camp\"" in res["text"]
    assert "way into Jasperlode Mine (cave71446" in res["text"]


def test_a_second_run_changes_nothing_and_an_approved_open_one_ships(world):
    _cave_world(world)
    res = world["go"]()
    files = [world["data"] / VH.PLACES_FILE, world["hfile"], world["log"]]
    before = {str(p): p.read_bytes() for p in files}
    world["go"]()
    assert {str(p): p.read_bytes() for p in files} == before
    key = next(d["key"] for d in _cave_finds(res) if d["row"]["x"] == -9600.0)
    res = world["go"](approve=[key])
    d = next(d for d in _cave_finds(res) if d["row"]["x"] == -9600.0)
    assert d["cat"] == "ship_cave" and d["payload"]["cave"] == ""
    places = (world["data"] / VH.PLACES_FILE).read_text(encoding="utf-8")
    assert '{ -9600.0, 500.0, "", "Some Camp" }' in places
    assert "2 cave ways in" in world["log"].read_text(encoding="utf-8")


# ---- in the addon: the shipped ways in --------------------------------------------------------------------------------

def test_shipped_ways_in_load_into_the_caves_and_the_found_list(env):
    lua, ns = env
    run = lua.eval("function(src, name, ns) assert(load(src, '@' .. name))('AzerothGPS', ns) end")
    run(CAVES, "Caves.lua", ns)
    doc = {"mobs": {}, "portals": [], "entrances": {}, "flights": {}, "caves": [
        [0, -9140.3, -560.0, "cave71446", "Jasperlode Mine"],
        [0, -9172.0, -602.0, "cave71446", "Jasperlode Mine"],  # (3 yd off its known mouth: that one)
        [0, -9600.0, 500.0, "", "Some Camp"]]}
    run(VH.places_lua(doc), "VolunteerPlaces.lua", ns)
    w = ns.Caves[0][1][5]
    assert [w[i] for i in range(1, len(w) + 1)] == [-9170, -600, -9140.3, -560.0]
    f = ns.CaveWaysFound[0]
    assert len(f) == 1 and (f[1][1], f[1][2], f[1][3]) == (-9600.0, 500.0, "Some Camp")
