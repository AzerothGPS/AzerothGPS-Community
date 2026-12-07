-- Reagents the game doesn't ask for (1.4.10, Kooki3z 2026-12-07: WoW Forever's new Legacy System skill makes spells
-- no longer need reagents; routes then take the teleports, water walking and spell jumps without the reagent in the
-- bags). One check for Teleports.lua (Rune of Teleportation), FallSpells.lua (Light Feather) and Nav.lua's water
-- walking (Fish Oil, Light Feather). A reagent counts as waived when either says so:
--
-- 1. The skill, from this client's own data (build 1.60.1.71309, read 2026-12-07: SpellName, Spell, SpellEffect,
--    SpellClassOptions, SpellReagents, TraitDefinition): "Reagent Economy" (1225503, "Your class abilities no longer
--    require reagents purchaseable from vendors."), a Legacy System trait (TraitDefinition rows 135517 and 141634).
--    Each class has its own "Reagent Economy" aura (SpellEffect aura 256, no reagent use, -100%) whose spell class
--    mask names the spells it covers: 1262638 mage, the Teleports and Portals (and Arcane Brilliance); 1262650
--    priest, the Prayers; 1262643 shaman, Reincarnation; 1262636 druid, 1262647 paladin, 1262654 warlock, 1262662
--    rogue. Slow Fall, Levitate and Water Walking aren't in any of those masks, so the skill alone waives only
--    R.SKILL_COVERS here.
-- 2. The game's own word: the spell usable (C_Spell.IsSpellUsable / IsUsableSpell) with none of its reagent in the
--    bags. Usable means the game doesn't want the reagent (the skill on a spell the client's data doesn't list, or a
--    later change to the game). Not usable can be for other reasons (combat, a form, indoors, mana): then the
--    reagent counts as before, so this never takes a spell away.
-- Cooldowns stay as they are (whether the skill also takes them away isn't known yet: asked Kooki3z).
local _, ns = ...

local R = {}
ns.Reagents = R

R.SKILL_SPELL = 1225503 -- Reagent Economy (the Legacy System trait)
-- (the classes' own Reagent Economy auras)
R.CLASS_AURAS = { 1262636, 1262638, 1262643, 1262647, 1262650, 1262654, 1262662 }
-- The spells with a reagent the skill waives that routes use (the mage aura's class mask, SpellClassOptions).
R.SKILL_COVERS = {
  [3561] = true, [3562] = true, [3563] = true, [3565] = true, [3566] = true, [3567] = true, -- Teleport
  [1297659] = true, -- (Teleport: Dalaran)
  [10059] = true, [11416] = true, [11417] = true, [11418] = true, [11419] = true, [11420] = true, -- Portal
}

local function Secret(v) return ns.IsSecret ~= nil and ns.IsSecret(v) end

local function Known(id)
  local f = IsPlayerSpell or IsSpellKnown
  if not f then return false end
  local ok, v = pcall(f, id)
  return ok and not Secret(v) and v == true
end

local function AuraOn(id)
  local get = C_UnitAuras and C_UnitAuras.GetPlayerAuraBySpellID
  if not get then return false end
  local ok, a = pcall(get, id)
  return ok and a ~= nil
end

-- Items: C_Item in newer clients, the old global in older ones (0 when the client can't say).
function R.Count(item)
  local get = (C_Item and C_Item.GetItemCount) or GetItemCount
  if not get then return 0 end
  local ok, n = pcall(get, item)
  return ok and type(n) == "number" and not Secret(n) and n or 0
end

-- Whether the character has the Legacy System's Reagent Economy (the trait, or its class aura).
function R.SkillKnown()
  if Known(R.SKILL_SPELL) then return true end
  for _, id in ipairs(R.CLASS_AURAS) do
    if Known(id) or AuraOn(id) then return true end
  end
  return false
end

-- Whether the game says `spell` can be cast now (false when it can't say).
function R.Usable(spell)
  local f = (C_Spell and C_Spell.IsSpellUsable) or IsUsableSpell
  if not f then return false end
  local ok, v = pcall(f, spell)
  if not ok or v == nil or Secret(v) then return false end
  return v and true or false
end

-- Whether `spell` needs no `reagent` now: the skill covers it, or the game says it's usable with none in the bags.
-- (With the reagent in the bags: false, the count is what's used.)
function R.Waived(spell, reagent)
  if not spell then return false end
  if R.SKILL_COVERS[spell] and R.SkillKnown() then return true end
  if reagent and R.Count(reagent) > 0 then return false end
  return R.Usable(spell)
end
