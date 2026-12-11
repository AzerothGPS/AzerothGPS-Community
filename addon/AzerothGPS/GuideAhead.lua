-- Guide steps ahead (1.4.5, item 169, Kooki3z 2026-12-01: "add option for leveling guides to create stops up to 3
-- total. Basically if there are stops you can create ahead of the current stop I want you to go ahead and route to
-- them as well. no more than 3 stops at a time"; off by default, item 170). With "Route this many guide steps ahead"
-- above 1, the guide's next steps that have a place become stops after the step you're on, in the guide's own order
-- (never reordered), named by their step's text, at their NPC where the step names one (Nav's N.InsertStop). When the
-- guide moves on, the step you were on is done (its module drops its stop) and the list is made again: always up to
-- that many. Never a step the guide marks optional or skipped; a step on another continent than the one you're on ends the list.
-- Only where the guide lets its step list be read: RestedXP and Zygor (their whole guide), OpenXP (the next step's
-- pin on its map: one ahead at most). Polestar, Questify, FlowUp and Azeroth Pilot hand over only the step you're on.
local _, ns = ...

local GA = {}
ns.GuideAhead = GA

GA.MAX = 3
GA.FIELDS = { "rxp", "zygor", "polestar", "questify", "apr", "openxp", "flowup", "guidelime", "dugi" }

-- The steps to route to in all, from the setting: 1 (off: the step you're on alone) to 3.
function GA.Count()
  local st = ns.settings and ns.settings.gps
  local n = math.floor(tonumber(st and st.guideStepsAhead) or 1)
  return math.max(1, math.min(GA.MAX, n))
end

-- The route's stops ahead for guide `field`: { { index, stop }, ... } in their order.
function GA.Stops(field)
  local out = {}
  for i, d in ipairs(ns.Nav and ns.Nav.stops or {}) do
    if d.guideAhead == field then out[#out + 1] = { i, d } end
  end
  return out
end

-- Whether `d` is a guide's stop, the step it's on or one ahead (Nav: done when the guide says, no snapping).
function GA.IsGuideStop(d)
  if type(d) ~= "table" then return false end
  if d.guideAhead then return true end
  for _, f in ipairs(GA.FIELDS) do
    if d[f] then return true end
  end
  return false
end

-- The guide `field`'s steps ahead made `want` ({ { x, y, cont, z, name, guide, npcText, key }, ... }, the guide's order,
-- after the step it's on): those no longer ahead taken out, the rest put in right after the step's own stop (or after
-- the last of them), in order. Nothing ahead with the setting at 1, or the guide's own stop gone.
function GA.Sync(field, want)
  local N = ns.Nav
  if not N then return false end
  local n = GA.Count() - 1
  local at
  for i, d in ipairs(N.stops) do
    if d[field] then at = i break end
  end
  local list = {}
  if at and n > 0 and type(want) == "table" then
    local cur = N.stops[at]
    local G = ns.Geo
    local base = G and G.Base and G.Base(cur.cont) or cur.cont
    for _, w in ipairs(want) do
      if #list >= n then break end
      local wb = G and G.Base and G.Base(w.cont) or w.cont
      -- (another continent: the guide goes there first, so nothing from there on; the step you're on's own place again:
      -- not added)
      if wb ~= base then break end
      if w.key and w.key ~= cur[field] then list[#list + 1] = w end
    end
  end
  -- (what's there already the same, in the same order right after the step: nothing to do)
  local have = GA.Stops(field)
  local same = #have == #list
  for k = 1, #list do
    if not same then break end
    local h = have[k]
    same = h[2].aheadKey == list[k].key and h[1] == at + k
  end
  if same then return false end
  -- (the guide's own changes, not the player's: N.ByCode, item 206)
  for k = #have, 1, -1 do N.ByCode(N.RemoveStop, have[k][1]) end
  if not at then return true end
  for i, d in ipairs(N.stops) do
    if d[field] then at = i break end
  end
  for k, w in ipairs(list) do
    N.InsertStop({ x = w.x, y = w.y, z = w.z, cont = w.cont, name = w.name, guide = w.guide, npcText = w.npcText,
      npcTargets = w.npcTargets, castSpell = w.castSpell, castItem = w.castItem, guideAhead = field, aheadKey = w.key }, at + k, true)
  end
  return true
end
