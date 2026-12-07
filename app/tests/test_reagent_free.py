"""Reagents the game doesn't ask for (1.4.10, Kooki3z 2026-12-07: WoW Forever's new Legacy System skill makes spells no
longer need reagents; routes then take the teleports, water walking and spell jumps without the reagent in the bags).

Reagents.lua, shared by Teleports.lua, FallSpells.lua and Nav.lua's water walking. A reagent counts as waived when:
- the skill (the client's "Reagent Economy", 1225503, a Legacy System trait, or a class's own aura) is known and its
  class mask covers the spell: the mage's teleports and portals (the client's data has no Slow Fall, Levitate or Water
  Walking in any class's mask, so the skill alone doesn't waive those), or
- the game says the spell is usable (C_Spell.IsSpellUsable / IsUsableSpell) with none of its reagent in the bags.
Not usable and no skill: the reagent counts as before. With the reagent in the bags: as before (its count). A waived
reagent leaves casts unlimited (math.huge) but the cooldowns as they are, and the directions drop the reagent's count."""

import math

import pytest

from test_addon_lua import env, load, nav_env  # noqa: F401 (fixtures)
from test_fall_spells import HIGH, LOW, WALL, kinds

pytest.importorskip("lupa")

DUROTAR = (300.0, -4700.0)
RUNE = 17031
SKILL = 1225503


# ---- the shared check ---------------------------------------------------------------------------------------------

def _reagents(env, known=(), usable=(), items=None, auras=()):
    lua, ns = env
    load(lua, ns, "Reagents.lua")
    lua.execute(f"""
      AGPS_KNOWN = {{ {", ".join(f"[{k}] = true" for k in known)} }}
      AGPS_USABLE = {{ {", ".join(f"[{k}] = true" for k in usable)} }}
      AGPS_ITEMS = {{ {", ".join(f"[{k}] = {v}" for k, v in (items or {}).items())} }}
      AGPS_AURAS = {{ {", ".join(f"[{k}] = true" for k in auras)} }}
      IsPlayerSpell = function(id) return AGPS_KNOWN[id] or false end
      GetItemCount = function(id) return AGPS_ITEMS[id] or 0 end
      C_Spell = {{ IsSpellUsable = function(id) return AGPS_USABLE[id] or false, false end }}
      C_UnitAuras = {{ GetPlayerAuraBySpellID = function(id) if AGPS_AURAS[id] then return {{ spellId = id }} end end }}
    """)
    return ns.Reagents


def test_the_skill_waives_a_mages_rune(env):  # noqa: F811
    R = _reagents(env, known=(SKILL,))
    assert R.SkillKnown() and R.Waived(3561, RUNE) and R.Waived(10059, 17032)


def test_a_class_aura_on_counts_as_the_skill(env):  # noqa: F811
    R = _reagents(env, auras=(1262638,))
    assert R.SkillKnown() and R.Waived(3567, RUNE)


def test_the_skill_alone_doesnt_waive_what_its_class_masks_dont_cover(env):  # noqa: F811
    """The client's data: no class's Reagent Economy mask has Slow Fall, Levitate or Water Walking."""
    R = _reagents(env, known=(SKILL,))
    assert not R.Waived(130, 17056) and not R.Waived(1706, 17056) and not R.Waived(546, 17058)


def test_usable_with_none_in_the_bags_is_waived(env):  # noqa: F811
    R = _reagents(env, usable=(1706,))
    assert not R.SkillKnown() and R.Waived(1706, 17056)


def test_not_usable_and_no_skill_is_not_waived(env):  # noqa: F811
    R = _reagents(env)
    assert not R.Waived(3561, RUNE) and not R.Waived(1706, 17056)


def test_with_the_reagent_in_the_bags_its_count_is_what_counts(env):  # noqa: F811
    R = _reagents(env, usable=(1706,), items={17056: 3})
    assert not R.Waived(1706, 17056)


def test_an_old_client_without_c_spell_asks_is_usable_spell(env):  # noqa: F811
    lua, ns = env
    R = _reagents(env)
    lua.execute("C_Spell = nil; IsUsableSpell = function(id) if id == 546 then return 1, nil end return nil, nil end")
    assert R.Waived(546, 17058) and not R.Waived(1706, 17056)


def test_an_error_or_a_secret_reads_as_not_usable(env):  # noqa: F811
    lua, ns = env
    R = _reagents(env)
    lua.execute("C_Spell = { IsSpellUsable = function() error('no') end }")
    assert not R.Waived(1706, 17056)
    lua.execute("C_Spell = { IsSpellUsable = function() return 'secret' end }")
    ns.IsSecret = lua.eval("function(v) return v == 'secret' end")
    assert not R.Waived(1706, 17056)


# ---- teleports ----------------------------------------------------------------------------------------------------

def _teleports(lua, ns):
    load(lua, ns, "Data/Pois.lua", "Teleports.lua")
    lua.execute("""
      AGPS_ITEMS, AGPS_KNOWN, AGPS_USABLE = {}, { [3567] = true }, {}
      GetItemCount = function(id) return AGPS_ITEMS[id] or 0 end
      GetItemCooldown = function() return 0, 0, 1 end
      GetBindLocation = function() return "Brill" end
      IsPlayerSpell = function(id) return AGPS_KNOWN[id] or false end
      C_Spell = { IsSpellUsable = function(id) return AGPS_USABLE[id] or false, false end,
                  GetSpellCooldown = function() return { startTime = 0, duration = 0 } end }
      UnitFactionGroup = function() return "Horde" end
      UnitPosition = function() return 300.0, -4700.0, 0, 1 end
    """)
    ns.settings = lua.eval("{ gps = { useHearthstone = false, useTeleports = true } }")
    ns.SpellName = lua.eval("function() return nil end")
    T = ns.Teleports

    def spells(code=""):
        lua.execute(code)
        T.Changed()
        rows = T.Available(1, *DUROTAR)
        return [rows[i].spell for i in range(1, len(rows) + 1) if rows[i].spell]

    return spells


def test_a_mage_with_the_skill_and_no_runes_is_offered_the_teleport(nav_env):  # noqa: F811
    spells = _teleports(*nav_env)
    assert spells() == []  # (no rune, no skill, not usable: as before)
    assert spells(f"AGPS_KNOWN[{SKILL}] = true") == [3567]


def test_a_mage_whose_teleport_the_game_says_is_usable_without_a_rune(nav_env):  # noqa: F811
    spells = _teleports(*nav_env)
    assert spells("AGPS_USABLE[3567] = true") == [3567]


def test_a_mage_with_runes_as_before(nav_env):  # noqa: F811
    spells = _teleports(*nav_env)
    assert spells(f"AGPS_ITEMS[{RUNE}] = 4") == [3567]


def test_the_skill_keeps_the_teleports_cooldown(nav_env):  # noqa: F811
    """Whether the skill takes cooldowns away isn't known: a teleport on its cooldown is waited for, not offered now."""
    lua, ns = nav_env
    spells = _teleports(lua, ns)
    lua.execute("AGPS_T = 1000; GetTime = function() return AGPS_T end")
    assert spells(f"""AGPS_KNOWN[{SKILL}] = true
      C_Spell.GetSpellCooldown = function(id)
        if id == 3567 then return {{ startTime = AGPS_T - 60, duration = 900 }} end
        return {{ startTime = 0, duration = 0 }}
      end""") == []


# ---- spell jumps --------------------------------------------------------------------------------------------------

PRIEST = "IsPlayerSpell = function(id) return id == 1706 or id == AGPS_SKILL end"
NO_FEATHERS = "GetItemCount = function() return 0 end"
FEATHERS = "GetItemCount = function(id) return id == 17056 and 5 or 0 end"


@pytest.fixture
def cliff():
    from azerothgps.gameharness import start

    lua, ns = start()
    ns.db.tracks = lua.eval(WALL)
    ns.Passability.RefreshWalls()
    lua.execute("AGPS_SKILL = -1; AGPS_USABLE = {}; C_Spell = { IsSpellUsable = function(id) return AGPS_USABLE[id] or false, false end }")

    def be(*code):
        for c in code:
            lua.execute(c)
        ns.FallSpells.Refresh()
        ns.Router.Reset()

    def route(a=HIGH, b=LOW):
        ns.Router.Reset()
        return ns.Router.Route(1, *a, *b, lua.table(offroad=True))

    def levitate():
        S = ns.FallSpells.SPELLS
        return next(S[i] for i in range(1, len(S) + 1) if S[i].ids and S[i].ids[1] == 1706)

    yield lua, ns, be, route, levitate
    ns.db.tracks = lua.eval("{}")
    ns.Passability.RefreshWalls()


def test_a_priest_without_feathers_levitates_down_when_the_game_says_its_usable(cliff):
    lua, ns, be, route, levitate = cliff
    be(PRIEST, NO_FEATHERS)
    assert ns.Nav.SafeDrop() < 45 and route().length > 200  # (as before: no feathers, round the wall)
    be("AGPS_USABLE[1706] = true")
    assert ns.Nav.SafeDrop() > 50
    assert ns.FallSpells.UsesLeft(levitate()) == math.inf  # (no limit on the casts)
    r = route()
    assert r.length < 160 and ns.Router.KIND_DROP in kinds(r)


def test_the_skill_alone_doesnt_give_a_priest_levitate_without_feathers(cliff):
    """The client's data: the priest's Reagent Economy covers the Prayers, not Levitate."""
    lua, ns, be, route, levitate = cliff
    be(PRIEST, NO_FEATHERS, f"AGPS_SKILL = {SKILL}")
    assert ns.Nav.SafeDrop() < 45 and route().length > 200


def test_a_priest_with_feathers_as_before(cliff):
    lua, ns, be, route, levitate = cliff
    be(PRIEST, FEATHERS, "AGPS_USABLE[1706] = true")
    assert ns.FallSpells.UsesLeft(levitate()) == 5
    assert route().length < 160


def test_the_use_button_casts_without_feathers_when_waived(cliff):
    lua, ns, be, route, levitate = cliff
    be(PRIEST, NO_FEATHERS, "AGPS_USABLE[1706] = true")
    c = ns.FallSpells.Current()
    assert c and c.id == 1706
    t = ns.FallSpells.CastRow(c)
    assert t is not None and t.spell == 1706


# ---- water walking ------------------------------------------------------------------------------------------------

def _water(lua, ns, code):
    lua.execute("""
      C_Spell = { IsSpellUsable = function(id) return AGPS_USABLE[id] or false, false end }
      IsPlayerSpell = function(id) return id == 546 end
      IsSpellKnown = IsPlayerSpell
      C_UnitAuras = { GetPlayerAuraBySpellID = function() return nil end }
      AGPS_USABLE, AGPS_ITEMS = {}, {}
      GetItemCount = function(id) return AGPS_ITEMS[id] or 0 end
    """)
    lua.execute(code)
    ns.Nav.ForgetWaterFast()
    return ns.Nav.WaterFast()


def test_water_walking_without_fish_oil_when_the_game_says_its_usable(nav_env):  # noqa: F811
    lua, ns = nav_env
    assert _water(lua, ns, "") is None  # (no Fish Oil, not usable: swum, as before)
    fast = _water(lua, ns, "AGPS_USABLE[546] = true")
    assert fast is not None and fast.spell == 546 and "Fish Oil" not in fast.name and fast.count is None


def test_water_walking_with_fish_oil_says_how_many_as_before(nav_env):  # noqa: F811
    lua, ns = nav_env
    fast = _water(lua, ns, "AGPS_ITEMS[17058] = 5; AGPS_USABLE[546] = true")
    assert fast.spell == 546 and fast.name.endswith("(Fish Oil: 5)"), fast.name
