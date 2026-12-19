"""The other faction's guards from the data volunteers' finds (1.4.16; Kooki3z 2026-12-18: "yes build guard importing for
1.4.16 but should only be for NPCs that would flag players of the opposing faction for PvP"). Till now the daily review
listed every guard (313 on 12-17, a Stone Guardian in Un'Goro and a Forsaken Bodyguard in Arathi among them) and
shipped none.

- the addon's guard line ("u", kind "guard") says in its `ex` whether the guard is PvP flagged and whose (V.GuardEx);
  the other faction's PvP guards, hostile to the player, get a guard line too; every reader takes the record as before;
- the review's gate (volunteer_guards.pvp_side): a 1.4.16 sighting's flag, else Data/Hostile.lua's guards, else what
  the sightings prove it isn't; the rest held;
- the places (guard_places): grouped within PLACE_YD, one covered by our enemy ground already adds nothing, the ship
  rule per place; into overrides/volunteer_homes.json and Data/VolunteerGuards.lua;
- the addon reads them into ns.Hostile and ns.HostileGuards, and a route bends round one."""

import json
import math

import pytest

from azerothgps import volunteer_guards as VG
from azerothgps import volunteer_homes as VH
from azerothgps import volunteer_review as VR
from azerothgps import volunteers as VO
from azerothgps.npcs import lua_text

ME = "aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa"
OTHER1 = "bbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb"
OTHER2 = "cccccccccccccccccccccccccccccccc"
T0 = 1796262928
ELWYNN = 1429


# ---- the gate, one find ------------------------------------------------------------------------------------------

class _Shipped:
    def __init__(self, ids=None, factions=None):
        self.guard_ids = ids or {}
        self.factions = factions or {}


def _item(ex=None, kind="guard", t="u", react=None, pf=None, me=False, reps=("r1",)):
    r = {"kind": kind, "ex": ex, "react": react, "pf": pf}
    return {"t": t, "r": r, "me": me, "reporters": set(reps)}


def _row(nid=900, x=-9000.0, y=500.0):
    return {"id": nid, "name": "Some Guard", "x": x, "y": y, "subkind": "guard"}


def _decide(g, shipped=None, fg=None, cont=0, approved=False, row=None):
    return VG.decide({}, row or _row(), g, shipped or _Shipped(), fg, cont, ELWYNN, lambda c, m: c, approved)


def test_only_a_pvp_flagged_guard_of_a_faction_counts():
    d = _decide([_item(VG.EX_ALLIANCE)])
    assert d["cat"] == "ship_guard" and d["payload"]["side"] == "H"  # (the Alliance's: enemy ground for the Horde)
    assert _decide([_item(VG.EX_HORDE)])["payload"]["side"] == "A"
    no = _decide([_item(VG.EX_NONE)])  # (a Stone Guardian, a Forsaken Bodyguard: no PvP flag)
    assert no["cat"] == "listed" and no["why"][0].startswith(VG.REJECT)
    assert _decide([_item(VG.EX_ALLIANCE), _item(VG.EX_NONE)])["cat"] == "held"  # (its sightings disagree)
    assert _decide([_item()])["cat"] == "held" and _decide([_item()])["why"] == [VG.UNKNOWN]  # (an older addon's)
    assert all(d.get("guard") for d in (no, _decide([_item()])))


def test_an_older_sighting_counts_by_the_shipped_guards_or_is_rejected_by_what_it_proves():
    shipped = _Shipped(ids={(0, "A"): {900}})  # (Data/Hostile.lua's: hostile.py made it a Horde PvP guard)
    d = _decide([_item()], shipped)
    assert d["cat"] == "ship_guard" and d["payload"]["side"] == "A"
    assert _decide([_item()], fg="n")["why"][0].startswith(VG.REJECT)  # (a neutral faction's)
    both = [_item(t="n", kind=None, react=5, pf="a"), _item(t="n", kind=None, react=4, pf="h")]
    assert _decide(both + [_item()])["why"][0].startswith(VG.REJECT)  # (friendly or neutral to both: a goblin town's)
    monster = [_item(t="n", kind=None, react=2, pf="a"), _item(t="n", kind=None, react=1, pf="h")]
    assert _decide(monster + [_item()])["why"][0].startswith(VG.REJECT)
    # (an install's proven faction isn't a sighting's: one player with characters of both factions made Ironforge's
    # Iron Kingsguard look neutral to both, the 12-18 dry run; without each sighting's own, held)
    installs = _Shipped(factions={"r1": "A", "r2": "H"})
    by_install = [_item(t="n", kind=None, react=5, reps=("r1",)), _item(t="n", kind=None, react=4, reps=("r2",))]
    assert _decide(by_install + [_item()], installs)["why"] == [VG.UNKNOWN]
    one = [_item(t="n", kind=None, react=5, pf="a")]
    assert _decide(one + [_item()], fg="a")["why"] == [VG.UNKNOWN]  # (a faction's, its flag unknown: held)
    assert _decide(one + [_item()], fg="a", approved=True)["payload"]["side"] == "H"  # (Kooki3z approved it)
    assert _decide([_item(VG.EX_ALLIANCE)], cont=1)["cat"] == "ship_guard"
    assert _decide([_item(VG.EX_ALLIANCE)], cont=2991)["cat"] == "listed"  # (no enemy ground off the continents)


# ---- places ---------------------------------------------------------------------------------------------------------

def _ship(nid, x, y, side="H", cont=0, me=False, outside=("o1",)):
    return {"cat": "ship_guard", "why": [], "guard": True, "payload": {
        "id": nid, "name": f"Guard {nid}", "cont": cont, "side": side, "x": x, "y": y, "me": me,
        "outside": sorted(outside)}}


def test_guards_near_each_other_are_one_place_with_a_guards_reach():
    finds = [_ship(1, 0.0, 0.0, me=True), _ship(2, 30.0, 0.0), _ship(3, 400.0, 0.0, me=True),
             _ship(4, 10.0, 0.0, side="A", me=True)]
    VG.guard_places(finds, {}, 2)
    p1, p2, p3, p4 = (d["payload"]["place"] for d in finds)
    assert p1 == p2 and p1 != p3 and p4 != p1  # (one place; another far off; the other side's its own)
    cont, side, x, y, r, gid, name = p1
    assert (cont, side, x, y) == (0, "H", 15.0, 0.0) and r == round(15 + VG.GUARD_REACH)
    assert p3[4] == round(VG.GUARD_REACH)  # (one guard: the dump's merged guards' reach)
    assert r <= VG.PLACE_YD + VG.GUARD_REACH
    again = [_ship(2, 30.0, 0.0), _ship(1, 0.0, 0.0, me=True)]  # (the same finds in another order: the same place)
    VG.guard_places(again, {}, 2)
    assert again[0]["payload"]["place"] == p1


def test_a_place_inside_our_enemy_ground_adds_nothing():
    circles = {(0, "H"): [(0.0, 0.0, 45.0)]}
    inside = [_ship(1, 10.0, 0.0, me=True), _ship(2, 20.0, 10.0, me=True)]
    VG.guard_places(inside, circles, 2)
    assert all(d["cat"] == "listed" and d["why"][0].startswith("a guard inside") for d in inside)
    half = [_ship(1, 10.0, 0.0, me=True), _ship(2, 60.0, 0.0, me=True)]  # (one guard past it: the place ships)
    VG.guard_places(half, circles, 2)
    assert all(d["cat"] == "ship_guard" for d in half)
    other_side = [_ship(1, 10.0, 0.0, side="A", me=True)]
    VG.guard_places(other_side, circles, 2)
    assert other_side[0]["cat"] == "ship_guard"
    doc = {"guards": [{"cont": 0, "side": "A", "x": 0.0, "y": 0.0, "r": 45, "id": 1, "name": "G"}]}
    shipped_before = [_ship(1, 10.0, 0.0, side="A", me=True)]  # (a place shipped here before)
    VG.guard_places(shipped_before, {}, 2, doc)
    assert shipped_before[0]["cat"] == "listed"


def test_a_place_ships_under_the_ship_rule():
    one = [_ship(1, 0.0, 0.0, outside=("o1",)), _ship(2, 20.0, 0.0, outside=("o1",))]
    VG.guard_places(one, {}, VR.HOLD_BELOW)
    assert all(d["cat"] == "held" for d in one)  # (one outside player, however many guards)
    two = [_ship(1, 0.0, 0.0, outside=("o1",)), _ship(2, 20.0, 0.0, outside=("o2",))]
    VG.guard_places(two, {}, VR.HOLD_BELOW)
    assert all(d["cat"] == "ship_guard" for d in two)  # (two independent reporters among its guards)
    mine = [_ship(1, 0.0, 0.0, me=True, outside=())]
    VG.guard_places(mine, {}, VR.HOLD_BELOW)
    assert mine[0]["cat"] == "ship_guard"


def test_the_homes_file_and_the_data_file_keep_the_places_once_and_sorted(tmp_path):
    p = tmp_path / "homes.json"
    doc = VH.load(p)
    finds = [_ship(68, -9000.0, 500.0, me=True), _ship(69, -9010.0, 500.0, me=True)]
    VG.guard_places(finds, {}, 2)
    assert VH.add_to_doc(doc, dict(finds[0], cat="ship_guard"))
    assert not VH.add_to_doc(doc, dict(finds[1], cat="ship_guard"))  # (its place is in)
    VH.save(doc, p)
    text = p.read_text(encoding="utf-8")
    VH.save(VH.load(p), p)
    assert p.read_text(encoding="utf-8") == text and '"guards": [' in text
    old = tmp_path / "old.json"  # (a file with no guards: unchanged by a save)
    VH.save(VH.load(old), old)
    assert '"guards"' not in old.read_text(encoding="utf-8")
    addon = tmp_path / "addon"
    (addon / "Data").mkdir(parents=True)
    assert VG.write_guards(addon, doc) and not VG.write_guards(addon, doc)
    lua = (addon / "Data" / VG.GUARDS_FILE).read_text(encoding="utf-8")
    assert '{ 0, "H", -9005.0, 500.0, 50, 68, "Guard 68" },' in lua
    assert "Guard 68" in VH.describe(dict(finds[0], cat="ship_guard"))
    assert "2 guarded places now avoided" in VH.bullet_text({"guards": 2})
    assert "1 guarded place now avoided" in VH.bullet_text({"guards": 1})


def test_the_shipped_file_is_the_homes_files_and_loads_after_hostile():
    """Data/VolunteerGuards.lua is overrides/volunteer_homes.json's (a hand edit or a stale file fails here), and loads
    right after Data/Hostile.lua (its circles go into Hostile's lists)."""
    from azerothgps.paths import ADDON_DIR
    assert (ADDON_DIR / "Data" / VG.GUARDS_FILE).read_text(encoding="utf-8") == VG.guards_lua(VH.load())
    toc = [ln.strip() for ln in (ADDON_DIR / "AzerothGPS.toc").read_text(encoding="utf-8").splitlines()]
    assert toc.index("Data\\VolunteerGuards.lua") == toc.index("Data\\Hostile.lua") + 1


def test_a_volunteer_guards_change_keeps_the_walk_bake_fresh():
    # (the daily review ships it: the bake's planner weights take the new guards at the next refresh, the routes
    # themselves bend round them at once; a stale bake every day would turn every daily PR red)
    from azerothgps import walkbake as wb
    assert VG.GUARDS_FILE not in wb.INPUT_FILES


# ---- the daily review --------------------------------------------------------------------------------------------

def b36(v: int) -> str:
    if v < 0:
        return "-" + b36(-v)
    s = ""
    while True:
        v, r = divmod(v, 36)
        s = "0123456789abcdefghijklmnopqrstuvwxyz"[r] + s
        if not v:
            return s


def c(v):
    return "" if v is None else b36(round(v * 10))


def guard(nid, x, y, name, ex=None, cont=0):
    """A guard's line ("u"), as the addon packs it: `ex` its PvP flag and faction (1.4.16), none from an older one."""
    return ",".join(["!u", "guard", b36(nid), b36(cont), c(x), c(y), "", b36(10), b36(ELWYNN), b36(30), "normal",
                     "" if ex is None else b36(ex), b36(T0), b36(T0), "1", name, ""])


MAPS = """local _, ns = ...
ns.Maps = {
  [1429] = { name = "Elwynn Forest", type = 3, parent = 1415, continent = 0, areaId = 12,
    bounds = { -10000.00, -1000.00, -8000.00, 2000.00 },
  },
}
"""
PINS = ("-- Generated by `agps pins`. Don't edit by hand.\nlocal _, ns = ...\nns.SharedPins = {\n}\n"
        "ns.PinsIn = { }\n")
HOSTILE = """local _, ns = ...
ns.Hostile = {
  [0] = {
    A = {-9500,0,45},
    H = {},
    a = {},
    h = {},
  },
}
ns.HostileGuards = {
  [0] = {
    A = { who = { [866] = "Stonard Grunt" },
      at = {866} },
    H = { who = {  },
      at = {} },
  },
}
"""
CHANGELOG = "# Changelog\n\n## 1.4.16 (in progress)\n\n### Fixed\n\n- Something fixed.\n\n## 1.4.15\n\n- Older.\n"


@pytest.fixture
def world(tmp_path, monkeypatch):
    monkeypatch.setattr(VR, "floor_problem", lambda *a: None)
    monkeypatch.setattr(VR, "route_problem", lambda *a: None)
    addon = tmp_path / "addon"
    (addon / "Data").mkdir(parents=True)
    npcs = {100: {"name": "Shipped Vendor", "sub": "Trade Goods", "svc": "v", "trainer": "", "side": "A",
                  "spawns": [(0, -9400.0, 100.0, 50.0)], "moves": False}}
    (addon / "Data" / "Npcs.lua").write_text(lua_text(npcs), encoding="utf-8", newline="\n")
    (addon / "Data" / "Maps.lua").write_text(MAPS, encoding="utf-8")
    (addon / "Data" / "Pins.lua").write_text(PINS, encoding="utf-8")
    (addon / "Data" / "Hostile.lua").write_text(HOSTILE, encoding="utf-8")
    log = tmp_path / "CHANGELOG.md"
    log.write_text(CHANGELOG, encoding="utf-8")
    cache = tmp_path / "dash" / "cache"
    day = cache / "2026" / "12" / "18"
    day.mkdir(parents=True)

    def submit(sid, install, records):
        (day / f"{sid}.json").write_text(json.dumps({"meta": {"install": install},
                                                     "data": "AGPSC3 1.4.16 enUS\n" + ";".join(records),
                                                     "reports": []}), encoding="utf-8")

    submit("s1", ME, [
        guard(801, -9100, 700, "Stormwind Guard", VG.EX_ALLIANCE),   # Kooki3z's own, PvP flagged: ships
        guard(807, -9125, 700, "Stormwind Guard", VG.EX_ALLIANCE),   # beside it: the same place
        guard(805, -9300, 1200, "Stone Guardian", VG.EX_NONE),        # no PvP flag: rejected
        guard(806, -9490, 10, "Horde Guard", VG.EX_HORDE),            # inside the shipped circle: nothing new
        guard(866, -9300, 1500, "Stonard Grunt"),                     # an older addon's, a shipped Horde guard: ships
        guard(808, -9600, -600, "Kirin Tor Guard"),                   # an older addon's, unknown: held
    ])
    submit("s2", OTHER1, [guard(802, -9600, 800, "Horde Guard", VG.EX_HORDE),   # one outside reporter: held
                          guard(804, -9700, -500, "Horde Grunt", VG.EX_HORDE)])
    submit("s3", OTHER2, [guard(804, -9702, -502, "Horde Grunt", VG.EX_HORDE)])  # two outside reporters: ships

    def go(**kw):
        args = dict(addon=addon, volunteer_file=tmp_path / "overrides" / "volunteer_finds.json",
                    homes_file=tmp_path / "overrides" / "volunteer_homes.json", changelog_file=log, need=1,
                    me_installs={ME}, file_issues=False, filer=lambda *a, **k: [], today="2026-12-18",
                    log=lambda *_: None)
        args.update(kw)
        return VR.review(cache, tmp_path / "summary.md", **args)

    return {"go": go, "addon": addon, "log": log, "tmp": tmp_path}


def _by(res):
    return {d["row"]["id"]: d for d in res["finds"]}


def test_the_review_ships_the_pvp_guards_places(world):
    res = world["go"]()
    by = _by(res)
    assert by[801]["cat"] == by[807]["cat"] == "ship_guard"
    assert by[801]["payload"]["place"] == by[807]["payload"]["place"]
    assert by[804]["cat"] == "ship_guard" and by[804]["payload"]["side"] == "A"
    assert by[866]["cat"] == "ship_guard" and by[866]["payload"]["side"] == "A"
    assert by[805]["cat"] == "listed" and by[805]["why"][0].startswith(VG.REJECT)
    assert by[806]["cat"] == "listed" and by[806]["why"][0].startswith("a guard inside")
    assert by[802]["cat"] == "held" and "only one outside reporter" in by[802]["why"][0]
    assert by[808]["cat"] == "held" and by[808]["why"] == [VG.UNKNOWN]
    assert res["shipped_homes"]["guards"] == 3
    lua = (world["addon"] / "Data" / VG.GUARDS_FILE).read_text(encoding="utf-8")
    assert lua.count('"Stormwind Guard"') == 1 and '"Horde Grunt"' in lua and '"Stonard Grunt"' in lua
    assert "Stone Guardian" not in lua and "Kirin Tor Guard" not in lua and '"Horde Guard"' not in lua
    assert "- Data volunteers found 3 guarded places now avoided." in world["log"].read_text(encoding="utf-8")
    text = res["text"]
    assert "## The other faction's guards" in text and "Stone Guardian" in text and "Kirin Tor Guard" in text
    assert ME not in text and OTHER1 not in text  # (no install ids)
    # a second run changes nothing
    before = lua
    res2 = world["go"]()
    assert res2["changed"] == [] and (world["addon"] / "Data" / VG.GUARDS_FILE).read_text(encoding="utf-8") == before


def test_a_held_guard_approved_ships_its_place(world):
    key = _by(world["go"]())[802]["key"]
    assert _by(world["go"](approve=[key]))[802]["cat"] == "ship_guard"


def test_a_dry_run_writes_nothing(world):
    res = world["go"](dry_run=True)
    assert not (world["addon"] / "Data" / VG.GUARDS_FILE).exists()
    assert "3 guarded place(s) would ship" in res["text"]


# ---- the addon ------------------------------------------------------------------------------------------------------

@pytest.fixture()
def scanner():
    pytest.importorskip("lupa.lua51")
    from azerothgps.gameharness import start
    lua, ns = start()
    lua.execute("""
      AzerothGPS_Collected = nil
      InCombatLockdown = function() return false end
      UnitAffectingCombat = function() return false end
      AGPS_UNITS = {}
      local function u(t) return AGPS_UNITS[t] end
      UnitExists = function(t) return u(t) ~= nil end
      UnitGUID = function(t) return u(t) and u(t).guid end
      UnitName = function(t) if t == "player" then return "Me" end return u(t) and u(t).name end
      UnitIsPlayer = function(t) return false end
      UnitPlayerControlled = function(t) return false end
      UnitLevel = function(t) return u(t) and u(t).level end
      UnitReaction = function(t) return u(t) and u(t).react end
      UnitClassification = function(t) return u(t) and u(t).cls or "normal" end
      UnitIsPVP = function(t) if u(t) and u(t).secret then error("secret") end return u(t) and u(t).pvp end
      UnitFactionGroup = function(t)
        if t == "player" then return "Horde", "Horde" end
        return u(t) and u(t).fg, u(t) and u(t).fg
      end
      CheckInteractDistance = function() return false end
    """)
    ns.settings.gps.volunteerRole = "scanner"
    ns.Volunteers.Refresh()
    yield lua, ns
    ns.settings.gps.volunteerRole = "none"
    ns.Volunteers.Refresh()


def _unit(lua, token, nid, name, react, pvp=False, fg=None, secret=False):
    lua.execute(f"""AGPS_UNITS["{token}"] = {{ guid = "Creature-0-1-0-1-{nid}-0000ABCD01", name = "{name}",
      level = 55, react = {react}, cls = "elite", pvp = {"true" if pvp else "false"},
      fg = {('"' + fg + '"') if fg else "nil"}, secret = {"true" if secret else "false"} }}""")


def _guards(lua):
    t = lua.eval("AzerothGPS_Collected")
    rows = [t.notable[k] for k in t.notable.keys()] if t is not None and t.notable is not None else []
    return {r.id: r for r in rows if str(r.kind) == "guard"}


def test_a_guards_line_says_its_pvp_flag_and_faction(scanner):
    lua, ns = scanner
    V = ns.Volunteers
    lua.execute("AGPS_T = 5000")
    _unit(lua, "target", 68, "Stormwind City Guard", react=2, pvp=True, fg="Alliance")  # (the other faction's)
    assert V.Note("target")
    _unit(lua, "target", 3296, "Orgrimmar Grunt", react=5, pvp=True, fg="Horde")
    lua.execute("AGPS_T = AGPS_T + 6")
    assert V.Note("target")
    _unit(lua, "target", 6560, "Stone Guardian", react=4, pvp=False)  # (Un'Goro's: no flag, no faction)
    lua.execute("AGPS_T = AGPS_T + 6")
    assert V.Note("target")
    _unit(lua, "target", 2621, "Hammerfall Grunt", react=4, secret=True)  # (a hidden flag: not known)
    lua.execute("AGPS_T = AGPS_T + 6")
    assert V.Note("target")
    _unit(lua, "target", 2240, "Syndicate Guard", react=2, pvp=False)  # (a hostile guard with no flag: no line)
    lua.execute("AGPS_T = AGPS_T + 6")
    V.Note("target")
    g = _guards(lua)
    assert g[68].ex == V.GUARD_EX.a and g[3296].ex == V.GUARD_EX.h and g[6560].ex == V.GUARD_EX.none
    assert g[2621].ex is None and 2240 not in g
    assert (V.GUARD_EX.a, V.GUARD_EX.h, V.GUARD_EX.none) == (VG.EX_ALLIANCE, VG.EX_HORDE, VG.EX_NONE)
    # (packed as ever, and read back by the review's reader: no new field, no new type)
    packed = V.PackTyped("u", g[68])
    r = VO.unpack_typed(packed)
    assert r["kind"] == "guard" and r["ex"] == VG.EX_ALLIANCE and r["id"] == 68
    assert V.NotableKind("normal", 30, "Ironforge Guard", None, 5, False) == "guard"
    assert V.NotableKind("elite", 55, "Stormwind City Guard", None, 2, False) == "elite"  # (no flag given: as before)
    assert V.NotableKind("elite", 55, "Stormwind City Guard", None, 2, False, True) == "guard"


C = (2258.0, 521.0, 45)  # (on the road north of Brill, Tirisfal Glades)
BRILL, NORTH = (2254.0, 293.0), (2000.0, 700.0)


@pytest.fixture(scope="module")
def horde():
    pytest.importorskip("lupa.lua51")
    from azerothgps.gameharness import start
    doc = {"guards": [{"cont": 0, "side": "H", "x": C[0], "y": C[1], "r": C[2], "id": 68,
                       "name": "Stormwind City Guard"}]}
    lua, ns = start(pre='UnitFactionGroup = function() return "Horde", "Horde" end; AGPS_LEVEL = 30',
                    replace={"Data/VolunteerGuards.lua": VG.guards_lua(doc)})
    ns.CharDB().faction = "Horde"
    ns.Nav.FUN = False
    ns.settings.gps.avoidElites = False
    yield lua, ns
    ns.settings.gps.avoidHostile = True


def test_the_addon_reads_the_new_circles_into_the_guards(horde):
    lua, ns = horde
    lst, g = ns.Hostile[0].H, ns.HostileGuards[0].H
    n = len(lst)
    assert [lst[n - 2], lst[n - 1], lst[n]] == list(C)
    assert len(g.at) == n // 3 and g.at[n // 3] == 68 and g.who[68] == "Stormwind City Guard"
    hit = ns.Router.HostileAt(0, C[0] + 20, C[1], "H")  # (Horde players: inside it, the new circle)
    assert hit == (True, n - 2)


def test_a_route_bends_round_a_new_guarded_place(horde):
    lua, ns = horde

    def inside(avoid):
        ns.settings.gps.avoidHostile = avoid
        ns.Nav.Clear()
        ns.Router.Reset()
        lua.execute(f"AGPS_POS[1], AGPS_POS[2] = {BRILL[0]}, {BRILL[1]}; AGPS_T = (AGPS_T or 1000) + 5")
        ns.Nav.SetStops(lua.eval(f"{{ {{ x = {NORTH[0]}, y = {NORTH[1]}, cont = 0, name = 'north' }} }}"), False, "red")
        for _ in range(12):
            lua.execute("AGPS_T = AGPS_T + 0.5")
            ns.GPS.Update()
        r = ns.Nav.route
        assert r and r.parts and r.parts[1], "no route"
        pts = []
        for k in range(1, len(r.parts) + 1):
            p = r.parts[k]
            pts += [(p.pts[i], p.pts[i + 1]) for i in range(1, len(p.pts), 2)]
        yd = 0.0
        for a, b in zip(pts, pts[1:]):
            n = max(1, int(math.dist(a, b) / 2))
            for j in range(n):
                x, y = a[0] + (b[0] - a[0]) * j / n, a[1] + (b[1] - a[1]) * j / n
                if math.dist((x, y), C[:2]) <= C[2]:
                    yd += math.dist(a, b) / n
        return yd

    assert inside(False) > 50  # (the road runs through it: with the guards not avoided, straight on)
    assert inside(True) == 0  # (avoided: round it, as the dump's guards)


if __name__ == "__main__":
    pytest.main([__file__, "-q"])
