-- The Quest Route button's choices (asked 2026-11-22: "lets extend the quest route button with a sub menu to route in
-- different ways like by level, turn ins only, tracked quest only, etc"; then, for 1.3.14: "make these quick buttons
-- that can be toggled on/off. If any of them conflict with another auto turn it on/off like picking turn-ins only and
-- tracked quests only for example, only 1 should be on at a time or both off"; then, of the text menu that was: "this
-- still isn't sub menu buttons, should be like the ammo button, expand into more icons with on/off toggles").
-- Right-click the button: round icon buttons pop out of it as Quick Find's do (G.QUICK_FIND, the one with Ammo; the
-- same round buttons, G.NewRoundButton, the same way out and spacing: right of a column going up, up from a row going
-- right), one per toggle and one for Quest Route options. On: full color in a lit gold ring; off: gray and dimmed.
-- Each is a saved Quest Route option (Options > Routing > Quest Route is their home; these are a second control for
-- them), and a left-click of the button makes the route by them.
--
-- The toggles and their groups (at most one on in a group, or none):
--   Order: Lowest level first (`questLevelOrder` "low"). Fastest order is the other: on while Lowest level first
--     isn't, turning it on turns that off (clicked while on it stays on: Lowest level first turns it off).
--     (About to turn gray first: removed, item 197, Kooki3z 2026-12-01)
--   What's routed: Turn-ins only (`questTurninsOnly`), Objectives only (`questObjectivesOnly`), Tracked quests only
--     (`questTrackedOnly`): one turned on turns the other two off. The Options page's check boxes keep the same rule
--     (G.SetQuestToggle).
--     Include quests to pick up (`questIncludePickups`, 1.4.17) is one of them too: the other three each keep the
--     route to quests in your log (some of them), the quests to pick up are ones not in it yet, so it makes no sense
--     with any of them on. Without Questie it's grayed and can't be turned on (`needs`, G.QuestWayWhyNot).
--   This zone only (`questZoneOnly`): its own, with anything.
-- A toggle clicked on a quest route makes it again at once with the new options; on any other route (or none) it's
-- only saved. The icons stay out for more; they go in on a click anywhere else, the button again, B or Escape (Escape
-- shuts only them: not the map, nor the game's menu), and as Quick Find's do (GROUP_IDLE untouched, or the button
-- gone). Quests left out (Leave Out, a removed stop) stay out.
--
-- Turn-ins and Objectives (1.4.16, Kooki3z 2026-12-17: "in the quest route menu, extend the options to a sub menu to turn
-- in and objectives, add current options to it and add toggles to include new quests and/or turn ins in the current
-- quest route"): two of the icons are menus of their own (G.QUEST_WAY_MENUS), in Turn-ins only's and Objectives only's
-- old places. Clicked, its toggles pop out of it the other way, as a Map Layers group's layers do (a column out of the
-- row, a row out of the column; one menu out at a time): Turn-ins holds Turn-ins only and Add turn-ins to the current
-- quest route (`questAddTurnins`), Objectives holds Objectives only and Add new quests to the current quest route
-- (`questAddNew`). Those two never make the route again when clicked (`keep`): they say what happens later, inside a
-- Quest Route only (Nav's N.OnQuestPickedUp, N.CheckQuestsDone; G.QueueQuestAdd below). A menu icon is never on or off:
-- full color, its gold ring lit while its toggles are out; its tooltip lists them, each green when on.
--
-- All our own frames, never the game's menus (MenuUtil, dropdowns): with the game's controller UI on, the game's menus
-- with an addon's entries got AzerothGPS blocked (issue #887). /agps questroute <way> [off] turns a toggle on (or off)
-- as the icons do, then makes the quest route (a controller's macro).
--
-- With a controller (asked 2026-11-22 for 1.3.14: "add controller support for quest route sub menu, just fade between
-- the 2 buttons for activating and opening the submenu"): the button in the map menu's focus, its hint fades from the
-- button that presses it (Set Stop's, A) to the one that opens the icons (Remove's, X: its right-click) and back
-- (Pad.lua's HintTargets, SWAP_SECONDS). Out: the map menu's focus ring moves over the icons as over Quick Find's
-- (Pad.MenuButtons: up and right the next, down and left the one before, round at the ends), starting on the first;
-- A turns the one in focus on or off (they stay out), B (or X again) shuts them, the focus back on the button. A on Turn-ins
-- or Objectives pops its toggles out, the focus on the first; the D-pad moves over them as over the row, and B puts
-- them back in, the focus on their menu's icon.
local _, ns = ...
local L = ns.L
local G = ns.GPS
local Format = ns.Format or string.format

-- Each toggle: `key` the setting it is (with `value`: on when the setting is that), `group` the ones of which at most
-- one is on; `icon` its round button's picture, `tip` its tooltip's line.
G.QUEST_WAYS = {
  { id = "fastest", word = "fastest", label = L["Fastest order"], group = "order",
    icon = "Interface\\Icons\\INV_Boots_02",
    tip = L["Visits your quests in the quickest order."] },
  { id = "low", word = "low", label = L["Lowest level first"], key = "questLevelOrder", value = "low", group = "order",
    icon = "Interface\\Icons\\Spell_ChargePositive",
    tip = L["Visits your lowest-level quests first."] },
  { id = "turnins", word = "turnins", label = L["Turn-ins only"], key = "questTurninsOnly", group = "what",
    icon = "Interface\\GossipFrame\\ActiveQuestIcon", sub = "turninsMenu",
    tip = L["Only goes to quests that are ready to turn in."] },
  -- (1.4.16: inside a Quest Route only; `keep`: clicked, the route isn't made again)
  { id = "addTurnins", word = "addturnins", label = L["Add turn-ins to the current quest route"], key = "questAddTurnins",
    icon = "Interface\\Icons\\INV_Letter_15", sub = "turninsMenu", keep = true,
    tip = L["Finished quests' turn-ins go into the Quest Route you're on."] },
  { id = "objectives", word = "objectives", label = L["Objectives only"], key = "questObjectivesOnly", group = "what",
    icon = "Interface\\GossipFrame\\AvailableQuestIcon", sub = "objectivesMenu",
    tip = L["Only goes to quest objectives, not turn-ins."] },
  -- (its tip, 1.4.17: only quests just picked up; the quests not picked up yet are Include quests to pick up's)
  { id = "addNew", word = "addnew", label = L["Add new quests to the current quest route"], key = "questAddNew",
    icon = "Interface\\Icons\\INV_Misc_Note_02", sub = "objectivesMenu", keep = true,
    tip = L["Only quests you've just picked up go into the Quest Route you're on. For quests you haven't picked up yet, turn on Include quests to pick up."] },
  -- (1.4.17, Kooki3z 2026-12-18: "add another button that can be enabled to for quest route to include quests to pick
  -- up and require questie or questieDB which ever has the quest pickup info to be installed and say it in the tooltip
  -- if the user doesn't have it installed". Questie's: QuestieData.lua's QZ.Available, Layers.PickupStops. In What's
  -- routed: with Turn-ins only, Objectives only or Tracked quests only on it would make no sense. `needs`: grayed and
  -- never on without Questie, its tooltip saying why)
  { id = "pickups", word = "pickups", label = L["Include quests to pick up"], key = "questIncludePickups", group = "what",
    needs = "questie", icon = "Interface\\Icons\\INV_Scroll_03",
    tip = L["Also goes to the quest givers of quests you can pick up now, as Questie shows them."] },
  { id = "tracked", word = "tracked", label = L["Tracked quests only"], key = "questTrackedOnly", group = "what",
    icon = "Interface\\Icons\\INV_Misc_Eye_01",
    tip = L["Only goes to the quests you're tracking."] },
  { id = "zone", word = "zone", label = L["This zone only"], key = "questZoneOnly",
    icon = "Interface\\Icons\\INV_Misc_Map_01",
    tip = L["Only goes to quests in the zone you're in."] },
}

-- The two menus (1.4.16): their icon in the row, their toggles (G.QUEST_WAYS' with `sub` the menu's id) out of it.
G.QUEST_WAY_MENUS = {
  turninsMenu = { label = L["Turn-ins"], icon = "Interface\\Icons\\INV_Misc_Coin_02",
    tip = L["Click for the Quest Route's turn-in options."] },
  objectivesMenu = { label = L["Objectives"], icon = "Interface\\Icons\\INV_Sword_04",
    tip = L["Click for the Quest Route's objective options."] },
}

local function Settings() return ns.settings and ns.settings.gps or {} end

function G.QuestWayEntry(id)
  for _, e in ipairs(G.QUEST_WAYS) do
    if e.id == id then return e end
  end
  return nil
end
-- What a toggle that `needs` Questie says while it can't be turned on (QuestieData's QZ.PickupsWhyNot): not
-- installed (or not the Questie we know), still starting, or our option to read it off. The tooltip's normal yellow.
G.QUEST_WAY_NEEDS = {
  missing = L["Needs Questie installed: it knows which quests you can pick up."],
  starting = L["Questie is still starting up; try again in a moment."],
  off = L["Needs \"Use Questie's NPC data when installed\" on (Options > General)."],
}
-- Why toggle `id` can't be turned on now: its line, or nil when it can (or needs nothing).
function G.QuestWayWhyNot(id)
  local e = G.QuestWayEntry(id)
  if not (e and e.needs == "questie") then return nil end
  local QZ = ns.QuestieData
  local why = "missing"
  if QZ and QZ.PickupsWhyNot then why = QZ.PickupsWhyNot() end
  return why and (G.QUEST_WAY_NEEDS[why] or G.QUEST_WAY_NEEDS.missing) or nil
end
-- Whether toggle `id` is on (the saved options; one that can't be now, off, its setting kept as it is).
function G.QuestToggleOn(id)
  local e = G.QuestWayEntry(id)
  if not e then return false end
  if e.needs and G.QuestWayWhyNot(id) then return false end
  local st = Settings()
  if e.id == "fastest" then
    return st.questLevelOrder ~= "low"
  end
  if e.value then return st[e.key] == e.value end
  return st[e.key] and true or false
end
-- Turn toggle `id` on or off, the others of its group off when it goes on. Fastest order on: both level orders off;
-- Fastest order off: nothing (it's what's left with neither on). Returns whether a toggle changed.
function G.SetQuestToggle(id, on)
  local e = G.QuestWayEntry(id)
  if not e then return false end
  local st = Settings()
  on = on and true or false
  if on and e.needs and G.QuestWayWhyNot(id) then return false end -- (can't be: grayed, G.QuestWayWhyNot)
  local before = {}
  for _, o in ipairs(G.QUEST_WAYS) do before[o.id] = G.QuestToggleOn(o.id) end
  if e.id == "fastest" then
    if on then st.questLevelOrder = "off" end
  elseif e.value then
    if on then
      st[e.key] = e.value
    elseif st[e.key] == e.value then
      st[e.key] = "off"
    end
  else
    st[e.key] = on
    if on and e.group then
      for _, o in ipairs(G.QUEST_WAYS) do
        if o.group == e.group and o ~= e and o.key and not o.value then st[o.key] = false end
      end
    end
  end
  -- (quests to pick up wanted: Questie's looked through ahead, a slice a frame, QuestieData's QZ.Available)
  if e.needs == "questie" and on and ns.QuestieData and ns.QuestieData.Available then ns.QuestieData.Available() end
  for _, o in ipairs(G.QUEST_WAYS) do
    if before[o.id] ~= G.QuestToggleOn(o.id) then return true end
  end
  return false
end
-- What the quest route takes by the saved options: "turnin" (turn-ins only), "objectives" (no turn-ins) or nil (both).
function G.QuestOnly()
  local st = Settings()
  if st.questTurninsOnly then return "turnin" end
  if st.questObjectivesOnly then return "objectives" end
  return nil
end
-- `stops` (Layers.QuestStops') with only the turn-ins (`only` "turnin") or none of them ("objectives"); nil: all.
function G.QuestWayStops(stops, only)
  if not only then return stops end
  local out = {}
  for _, d in ipairs(stops) do
    if (only == "turnin") == (d.turnin and true or false) then out[#out + 1] = d end
  end
  return out
end
-- /agps questroute <word>: the toggle by its word (fastest, low, turnins, objectives, tracked, zone), or nil.
function G.QuestWayByWord(word)
  word = tostring(word or ""):lower()
  for _, e in ipairs(G.QUEST_WAYS) do
    if e.word == word then return e.id end
  end
  return nil
end
-- Toggle `id` turned on or off by the player (`on` nil: flipped): saved, the options window's controls and the menu
-- shown again, and a quest route made again with it at once (`always`: the quest route made whatever the route is,
-- the slash command's). Returns whether a toggle changed.
function G.QuestToggle(id, on, always)
  if on == nil then on = not G.QuestToggleOn(id) end
  -- (grayed: never on; said why, as its tooltip does)
  local why = on and G.QuestWayWhyNot(id)
  if why then
    G.RefreshQuestWays()
    if ns.Print then ns.Print(why) end
    return false
  end
  local changed = G.SetQuestToggle(id, on)
  if changed and ns.Options and ns.Options.Refresh then ns.Options.Refresh() end
  G.RefreshQuestWays()
  local N = ns.Nav
  -- (Add new quests, Add turn-ins: what a Quest Route does later, nothing to make again now; the slash command's too)
  local e = G.QuestWayEntry(id)
  if e and e.keep then return changed end
  if always or (changed and N and N.OnWholeQuestRoute and N.OnWholeQuestRoute()) then
    G.QuestRoute()
    -- (a group quest's question came up: the menu shut, so the question takes the next click)
    if G.askBox and G.askBox.IsShown and G.askBox:IsShown() then G.CloseQuestWays() end
  end
  return changed
end

-- Put in by itself (1.4.16) -----------------------------------------------------------------------------------------

-- A quest picked up ("new": its objectives) or finished ("turnin": its turn-in) on a Quest Route, with "Add new quests
-- to the current quest route" or "Add turn-ins to the current quest route" on and "reroute by itself" off (Nav's
-- N.OnQuestPickedUp, N.CheckQuestsDone): its stops put into the route a moment later (the quest log's areas come in
-- after the event, as for G.AutoQuestRoute), each where it adds the least way (straight distances from the player
-- through the stops, the cheapest insertion), the rest of the route kept in its order. Not in combat (the game hides
-- quest locations then) or while a question is up: tried again after. Only into a Quest Route still on
-- (N.OnWholeQuestRoute), never one started; by the Quest Route's own options (this zone only, tracked quests only,
-- turn-ins only, objectives only, quests left out). A group quest not asked about yet: the whole Quest Route made again
-- instead, which asks.
G.QUEST_ADD_DELAY = 1.5
G.questAddQueue = {} -- questID -> "new" or "turnin"
function G.QueueQuestAdd(id, kind)
  id = tonumber(id)
  if not id then return false end
  if G.questAddQueue[id] ~= "turnin" then G.questAddQueue[id] = kind end
  if G.questAddPending then return true end
  G.questAddPending = true
  local after = C_Timer and C_Timer.After
  if after then after(G.QUEST_ADD_DELAY, G.QuestAddTick) else G.QuestAddTick() end
  return true
end
function G.QuestAddTick()
  G.questAddPending = nil
  local N = ns.Nav
  if not (N and N.OnWholeQuestRoute and N.OnWholeQuestRoute()) then
    G.questAddQueue = {}
    return 0
  end
  local asking = G.askBox and G.askBox.IsShown and G.askBox:IsShown()
  if (InCombatLockdown and InCombatLockdown()) or asking or N.DungeonLocked() then
    if next(G.questAddQueue) then
      G.questAddPending = true
      local after = C_Timer and C_Timer.After
      if after then after(G.QUEST_ADD_DELAY, G.QuestAddTick) end
    end
    return 0
  end
  local queue = G.questAddQueue
  G.questAddQueue = {}
  local ids = {}
  for id in pairs(queue) do ids[#ids + 1] = id end
  table.sort(ids)
  local added = 0
  for _, id in ipairs(ids) do added = added + (G.AddQuestToRoute(id, queue[id]) or 0) end
  return added
end

-- Quests to pick up (1.4.17) ---------------------------------------------------------------------------------------

-- Whether the Quest Route takes quests to pick up: Include quests to pick up on, and Questie there to say which.
function G.PickupsOn() return G.QuestToggleOn("pickups") end
-- Questie's quests looked through again (QuestieData's QZ.Available, a slice a frame: the first look, or after a quest
-- picked up or turned in, or a level gained): on a Quest Route the player made, the new ones to pick up put in where
-- they fit, the rest of the route kept, a moment later and not in combat (as a quest picked up is, G.QueueQuestAdd);
-- a Quest Route asked for while the first look was under way, nothing routed meanwhile: made now.
function G.OnPickupsLooked()
  if not G.PickupsOn() then
    G.pickupWaiting = nil
    return
  end
  local N = ns.Nav
  if N.OnWholeQuestRoute() then
    G.pickupWaiting = nil
    G.QueuePickupAdd()
  elseif G.pickupWaiting then
    G.pickupWaiting = nil
    if #N.stops == 0 then G.QuestRoute() end
  end
end
function G.QueuePickupAdd()
  if G.pickupAddPending then return end
  G.pickupAddPending = true
  local after = C_Timer and C_Timer.After
  if after then after(G.QUEST_ADD_DELAY, G.PickupAddTick) else G.PickupAddTick() end
end
function G.PickupAddTick()
  G.pickupAddPending = nil
  local N = ns.Nav
  if not (G.PickupsOn() and N.OnWholeQuestRoute()) then return 0 end
  local asking = G.askBox and G.askBox.IsShown and G.askBox:IsShown()
  if (InCombatLockdown and InCombatLockdown()) or asking or N.DungeonLocked() then
    local after = C_Timer and C_Timer.After
    if after then
      G.pickupAddPending = true
      after(G.QUEST_ADD_DELAY, G.PickupAddTick)
    end
    return 0
  end
  return G.AddPickupsToRoute()
end
-- The quests to pick up the Quest Route on hasn't yet (Layers.PickupStops, by its options) put in, each where it adds
-- the least way (G.QuestInsertAt). Said in chat. How many went in.
function G.AddPickupsToRoute()
  local Lay, N = ns.Layers, ns.Nav
  if not (N.OnWholeQuestRoute() and Lay and Lay.PickupStops) then return 0 end
  local found = Lay.PickupStops(Settings().questZoneOnly)
  if not found then return 0 end -- (still being looked up: told again when done)
  local had = {}
  for _, d in ipairs(N.stops) do
    if d.pickup and d.quest then had[d.quest] = true end
  end
  local px, py, cont = ns.Geo.PlayerWorld()
  local from = px and { x = px, y = py, cont = cont } or nil
  local added, first = 0, nil
  for _, d in ipairs(found) do
    if not had[d.quest] and not N.QuestDropped(d) then
      d.questLog = true -- (the Quest Route's own: N.OnWholeQuestRoute)
      if not N.InsertQuestStop(d, G.QuestInsertAt(d, from)) then break end
      added, first = added + 1, first or d
    end
  end
  if added == 1 then
    ns.Print(Format(L["Quest Route: %s added to the route (1 stop)."], first.name))
  elseif added > 1 then
    ns.Print(Format(L["Quest Route: %d quests to pick up added to the route."], added))
  end
  return added
end

-- Straight distance from `a` to `b` (world yards), a stop on another continent (or none) far.
G.QUEST_ADD_FAR = 100000
local function Leg(a, b)
  local Geo = ns.Geo
  if not (a and b and a.x and b.x) then return G.QUEST_ADD_FAR end
  if a.cont ~= b.cont and not (Geo and Geo.Base and Geo.Base(a.cont) == Geo.Base(b.cont)) then return G.QUEST_ADD_FAR end
  return math.sqrt((a.x - b.x) ^ 2 + (a.y - b.y) ^ 2)
end
-- Where stop `d` adds the least way to the route (1: before the next stop; #stops + 1: last), from the player (`from`,
-- { x, y, cont }). The next stop stays first while it's being done (arrived at, its spot reached, its quest done).
function G.QuestInsertAt(d, from)
  local stops = ns.Nav.stops
  local n = #stops
  if n == 0 then return 1 end
  local first = stops[1]
  local busy = ns.Nav.arrivedAt or first.spotReached or first.questDone
  local best, bestCost
  for at = busy and 2 or 1, n + 1 do
    local prev = at == 1 and from or stops[at - 1]
    local nxt = stops[at]
    local cost = Leg(prev, d) + (nxt and (Leg(d, nxt) - Leg(prev, nxt)) or 0)
    if not bestCost or cost < bestCost - 0.01 then best, bestCost = at, cost end
  end
  return best
end
-- Quest `id`'s stops of `kind` ("new": its objectives; "turnin": its turn-in) put into the Quest Route on, each where
-- it fits (G.QuestInsertAt). Said in chat. How many went in.
function G.AddQuestToRoute(id, kind)
  local N, Lay = ns.Nav, ns.Layers
  if not (N.OnWholeQuestRoute() and Lay and Lay.QuestStops) then return 0 end
  local st = Settings()
  local only = G.QuestOnly()
  if (kind == "turnin" and only == "objectives") or (kind ~= "turnin" and only == "turnin") then return 0 end
  local found = Lay.QuestStops(st.questZoneOnly, st.questTrackedOnly, { [id] = true }) or {}
  local mine = {}
  for _, d in ipairs(found) do
    if d.quest == id and (kind == "turnin") == (d.turnin and true or false) and not N.QuestDropped(d)
        and not (not d.turnin and G.groupChoice[id] == "leave") then
      mine[#mine + 1] = d
    end
  end
  if #mine == 0 then return 0 end
  -- (a group or red quest not asked about yet: the whole Quest Route made again, which asks; as "reroute by itself")
  if kind ~= "turnin" and #G.GroupQuestsToAsk(mine) > 0 then
    G.QuestRoute()
    return 0
  end
  local had = {}
  for _, d in ipairs(N.stops) do
    if d.quest then had[d.quest .. ":" .. tostring(d.turnin and true or false) .. ":" .. tostring(d.name)] = true end
  end
  local px, py, cont = ns.Geo.PlayerWorld()
  local from = px and { x = px, y = py, cont = cont } or nil
  local added = 0
  for _, d in ipairs(mine) do
    if not had[d.quest .. ":" .. tostring(d.turnin and true or false) .. ":" .. tostring(d.name)] then
      d.questLog = true -- (the Quest Route's own: N.OnWholeQuestRoute)
      if not N.InsertQuestStop(d, G.QuestInsertAt(d, from)) then break end
      added = added + 1
    end
  end
  if added > 0 then
    local title = mine[1].questTitle or mine[1].name or tostring(id)
    ns.Print(added == 1 and Format(L["Quest Route: %s added to the route (1 stop)."], title)
      or Format(L["Quest Route: %s added to the route (%d stops)."], title, added))
  end
  return added
end

-- The icons --------------------------------------------------------------------------------------------------------

G.QUEST_WAYS_SIZE = 26 -- (Quick Find's round buttons' size)
G.QUEST_WAYS_OFF_ALPHA = 0.45 -- (an off toggle: gray and dimmed, as the quick buttons' toggles show off, G.RefreshQuick)
G.QUEST_WAYS_RING_ALPHA = 0.9 -- (an on toggle: full color in a lit gold ring, G.MakeGlow's, steady)
G.QUEST_WAYS_OPTIONS_ICON = "Interface\\Icons\\INV_Misc_Gear_01"

-- An icon clicked: a toggle flipped, the icons kept out; Turn-ins or Objectives: its toggles out (or in again); Quest
-- Route options shuts them and opens Options > Routing at Quest Route.
function G.QuestWayPick(id)
  if G.QUEST_WAY_MENUS[id] then return G.ToggleQuestWaySub(id) end
  if id == "options" then
    G.CloseQuestWays()
    local O = ns.Options
    if O and O.ShowSettingsAt then O.ShowSettingsAt("Routing", L["Quest Route"]) end
    return true
  end
  G.QuestToggle(id)
  return true
end

-- The icons as shown, in their order out from the button: { id, text, tip, icon, on } (`on` nil: no on or off, the
-- menus and Quest Route options; `menu`: Turn-ins or Objectives), the toggles and menus then Quest Route options. With
-- `sub` (a menu's id): that menu's toggles, in their order out from its icon.
function G.QuestWayList(sub)
  local out, seen = {}, {}
  for _, e in ipairs(G.QUEST_WAYS) do
    if e.noIcon then -- (none now)
    elseif sub then
      if e.sub == sub then
        out[#out + 1] = { id = e.id, text = e.label, tip = e.tip, icon = e.icon, on = G.QuestToggleOn(e.id),
          why = G.QuestWayWhyNot(e.id) }
      end
    elseif e.sub then
      local mdef = G.QUEST_WAY_MENUS[e.sub]
      if not seen[e.sub] and mdef then
        seen[e.sub] = true
        out[#out + 1] = { id = e.sub, text = mdef.label, tip = mdef.tip, icon = mdef.icon, menu = true }
      end
    else
      out[#out + 1] = { id = e.id, text = e.label, tip = e.tip, icon = e.icon, on = G.QuestToggleOn(e.id),
        why = G.QuestWayWhyNot(e.id) }
    end
  end
  if not sub then
    out[#out + 1] = { id = "options", text = L["Quest Route options..."], icon = G.QUEST_WAYS_OPTIONS_ICON,
      tip = L["Opens the Quest Route settings."] }
  end
  return out
end

-- An icon's tooltip: its name, what it does, and On or Off.
function G.QuestWayTip(b)
  GameTooltip:SetOwner(b, "ANCHOR_RIGHT")
  GameTooltip:SetText(b.text or "", 1, 1, 1)
  if b.tip then GameTooltip:AddLine(b.tip, nil, nil, nil, true) end
  if b.on == true then
    GameTooltip:AddLine(L["On"], 0.3, 1, 0.3)
  elseif b.on == false then
    GameTooltip:AddLine(L["Off"], 0.6, 0.6, 0.6)
  end
  -- (grayed, it can't be turned on now: why, in the tooltip's normal yellow; G.QuestWayWhyNot)
  if b.why then GameTooltip:AddLine(b.why, 1, 0.82, 0, true) end
  -- (a menu: its toggles, each green when on, gray when off)
  if b.menu then
    for _, r in ipairs(G.QuestWayList(b.id)) do
      if r.on then GameTooltip:AddLine(r.text, 0.3, 1, 0.3) else GameTooltip:AddLine(r.text, 0.6, 0.6, 0.6) end
    end
  end
  GameTooltip:Show()
end

local function Combat() return (InCombatLockdown and InCombatLockdown()) and true or false end

-- What's open: a frame of ours with no size (its keys, its clock), the click-catcher under the icons, and the icons
-- themselves, made on the Quest Route button's own parent (the map's buttons, wherever the map is).
local function Build()
  local m = CreateFrame("Frame", nil, UIParent)
  m:SetSize(1, 1)
  m:SetPoint("BOTTOMLEFT")
  m.buttons = {}
  m.subButtons = {} -- (a menu's toggles, Turn-ins' or Objectives', out of its icon: G.OpenQuestWaySub)
  -- (a click anywhere else shuts them: under the icons, over everything else; on the Quest Route button, its
  -- left-click goes on to it, a route as ever. Made on the icons' parent with them, G.PlaceQuestWaysCatch: in the
  -- game's map canvas a strata means nothing, all of it drawn as one layer by level, and one on UIParent at
  -- FULLSCREEN_DIALOG lay over the whole world map window, the icons too: no hover, a click on one only shut them;
  -- Kooki3z 2026-12-05: "doesn't recognize the mouse hover or selection on the game map. clicks through the buttons")
  local catch = CreateFrame("Button", nil, UIParent)
  catch:SetFrameStrata("FULLSCREEN_DIALOG")
  catch:SetAllPoints(UIParent)
  catch:RegisterForClicks("LeftButtonUp", "RightButtonUp")
  catch:SetScript("OnClick", function(_, mouse)
    local owner = m.owner
    G.CloseQuestWays()
    if mouse == "LeftButton" and owner and owner:IsMouseOver() then
      local click = owner:GetScript("OnClick")
      if click then click(owner, "LeftButton") end
    end
  end)
  catch:Hide()
  -- (the catcher in the map's canvas is clipped to it: a mouse button down anywhere off it, on a frame not ours, shuts
  -- them too; that click goes on to what it's on)
  if m.RegisterEvent then pcall(m.RegisterEvent, m, "GLOBAL_MOUSE_DOWN") end
  m:SetScript("OnEvent", function(self, event)
    if event == "GLOBAL_MOUSE_DOWN" and self:IsShown() and not G.QuestWaysOwnsMouse() then G.CloseQuestWays() end
  end)
  m.catch = catch
  -- (shut with its button: the map closed, the map menu shut; and as Quick Find shuts, GROUP_IDLE untouched)
  m:SetScript("OnUpdate", function(self, dt)
    local b = self.owner
    if not (b and b:IsVisible()) then G.CloseQuestWays() return end
    G.PlaceQuestWaysLevels(self) -- (the map's levels set again meanwhile, G.SetLevelTree: the icons kept over it)
    local over = b:IsMouseOver() or G.QuestWaysMouseOver() or G.QuestWaysSel() ~= nil
    self.idle = over and 0 or (self.idle or 0) + (dt or 0)
    if self.idle >= (G.GROUP_IDLE or 8) then G.CloseQuestWays() return end
    if G.mapMenu then G.mapMenu.idle = 0 end
  end)
  if ns.TimeScript then ns.TimeScript(m, "OnUpdate", "map buttons") end
  -- (Escape shuts the icons only, taken from the game out of combat: not the map, nor the game's menu. Every other key
  -- goes on to the game; in combat the keys can't be taken, so Escape shuts them and goes on too: G.QuestWaysKey)
  m:SetScript("OnKeyDown", function(self, key) G.QuestWaysKey(self, key) end)
  m:Hide()
  return m
end
function G.QuestWaysKey(m, key)
  local eat = key == "ESCAPE" and not Combat()
  if m.SetPropagateKeyboardInput then pcall(m.SetPropagateKeyboardInput, m, not eat) end
  if key == "ESCAPE" then G.CloseQuestWays() end
end
-- The keys while open: only out of combat (in it, a keyboard-taking frame couldn't let the other keys through).
function G.QuestWaysKeys(m)
  if not m.EnableKeyboard then return end
  local on = not Combat()
  if on and m.SetPropagateKeyboardInput then on = pcall(m.SetPropagateKeyboardInput, m, true) end
  m:EnableKeyboard(on and true or false)
end

-- The highest level of the frames shown in `f`'s tree, a few deep, the icons and their catcher not counted.
local function TreeTop(m, f, depth, best)
  best = math.max(best or 0, f.GetFrameLevel and f:GetFrameLevel() or 0)
  if depth > 0 and f.GetChildren then
    for _, kid in ipairs({ f:GetChildren() }) do
      if type(kid) == "table" and kid ~= m.catch and not kid.agpsQuestWay and (not kid.IsShown or kid:IsShown()) then
        best = TreeTop(m, kid, depth - 1, best)
      end
    end
  end
  return best
end
G.QUEST_WAYS_LEVEL_MAX = 9990 -- (the game's frame levels end at 10000)
-- The catcher on the icons' parent, both over everything of the map's buttons there: the catcher one over the highest,
-- the icons one over it. In their strata, FULLSCREEN_DIALOG, out of the game's map canvas; in it, by level alone.
function G.PlaceQuestWaysLevels(m, force)
  local owner, catch = m and m.owner, m and m.catch
  if not (owner and catch) then return end
  local list = G.QuestWaysAllButtons()
  local cl = catch:GetFrameLevel() or 0
  if not force then
    local ok = cl > (owner:GetFrameLevel() or 0)
    for _, b in ipairs(list) do ok = ok and (b:GetFrameLevel() or 0) > cl end
    if ok then return end
  end
  local parent = owner:GetParent() or UIParent
  cl = math.min(G.QUEST_WAYS_LEVEL_MAX, TreeTop(m, parent, 4) + 1)
  if catch:GetFrameLevel() ~= cl then catch:SetFrameLevel(cl) end
  for _, b in ipairs(list) do
    if b:GetFrameLevel() ~= cl + 1 then b:SetFrameLevel(cl + 1) end
  end
end
-- Whether the mouse is on the icons, their catcher or the Quest Route button (a click there is theirs); true when the
-- game can't say.
function G.QuestWaysOwnsMouse()
  local m = G.questWays
  local f
  local foci = rawget(_G, "GetMouseFoci")
  if foci then
    local ok, list = pcall(foci)
    if not ok then return true end
    f = type(list) == "table" and list[1] or nil
  elseif rawget(_G, "GetMouseFocus") then
    f = GetMouseFocus()
  else
    return true
  end
  local n = 0
  while type(f) == "table" and n < 4 do
    if m and (f == m.catch or f == m.owner or f.agpsQuestWay) then return true end
    f, n = f.GetParent and f:GetParent() or nil, n + 1
  end
  return false
end

-- Icon `i` of `pool` (m.buttons, the row's; m.subButtons, a menu's) made the first time, on `parent`: Quick Find's round
-- button.
local function Icon(m, i, parent, pool)
  pool = pool or m.buttons
  local b = pool[i]
  if b then
    if b:GetParent() ~= parent then b:SetParent(parent) end
    return b
  end
  local icon
  b, icon = G.NewRoundButton(parent, G.QUEST_WAYS_SIZE, "Interface\\Icons\\INV_Misc_QuestionMark")
  b.iconTex = icon
  b.agpsQuestWay = true
  b.agpsQuestWaySub = (pool == m.subButtons) or nil -- (a menu's toggle: G.QuestWaySubSel)
  b.ring = G.MakeGlow(b)
  b.ring:SetAlpha(G.QUEST_WAYS_RING_ALPHA)
  b.ring:Hide()
  b:RegisterForClicks("LeftButtonUp", "RightButtonUp")
  b:SetScript("OnClick", function(self) if self.id then G.QuestWayPick(self.id) end end)
  b:SetScript("OnEnter", function(self)
    if G.questWays then G.questWays.idle = 0 end
    G.QuestWayTip(self)
  end)
  b:Hide()
  pool[i] = b
  return b
end

-- The icons' pictures and on or off as the saved options are now (a toggle clicked, or one it turned off); a menu's
-- gold ring lit while its toggles are out.
local function RefreshList(m, list, pool)
  for i, r in ipairs(list) do
    local b = pool[i]
    if b then
      b.id, b.on, b.text, b.tip, b.menu, b.why = r.id, r.on, r.text, r.tip, r.menu, r.why
      if b.iconPath ~= r.icon then
        G.SetButtonIcon(b.iconTex, r.icon)
        b.iconPath = r.icon
      end
      local lit = r.on ~= false
      b.iconTex:SetDesaturated(not lit)
      b.iconTex:SetAlpha(lit and 1 or G.QUEST_WAYS_OFF_ALPHA)
      b.ring:SetShown(r.on == true or (r.menu and m.sub == r.id) or false)
      if b:IsShown() and GameTooltip:GetOwner() == b then G.QuestWayTip(b) end
    end
  end
end
function G.RefreshQuestWays()
  local m = G.questWays
  if not m then return end
  RefreshList(m, G.QuestWayList(), m.buttons)
  if m.sub then RefreshList(m, G.QuestWayList(m.sub), m.subButtons) end
end

function G.QuestWaysOpen()
  return (G.questWays and G.questWays:IsShown()) and true or false
end
-- The icons out, in their order from the button.
function G.QuestWaysButtons()
  local m = G.questWays
  local out = {}
  if not (m and m:IsShown()) then return out end
  for i = 1, m.count or 0 do
    local b = m.buttons[i]
    if b and b:IsShown() then out[#out + 1] = b end
  end
  return out
end
-- The open menu's toggles out (Turn-ins' or Objectives'), in their order from its icon; none while no menu is out.
function G.QuestWaySubButtons()
  local m = G.questWays
  local out = {}
  if not (m and m:IsShown() and m.sub) then return out end
  for i = 1, m.subCount or 0 do
    local b = m.subButtons[i]
    if b and b:IsShown() then out[#out + 1] = b end
  end
  return out
end
-- Every icon out: the row's, then the open menu's.
function G.QuestWaysAllButtons()
  local out = G.QuestWaysButtons()
  for _, b in ipairs(G.QuestWaySubButtons()) do out[#out + 1] = b end
  return out
end
-- The icon of the menu that's out (Turn-ins' or Objectives'), or nil.
function G.QuestWayMenuIcon()
  local m = G.questWays
  if not (m and m.sub) then return nil end
  for _, b in ipairs(G.QuestWaysButtons()) do
    if b.id == m.sub then return b end
  end
  return nil
end
function G.QuestWaysMouseOver()
  for _, b in ipairs(G.QuestWaysAllButtons()) do
    if b:IsMouseOver() then return true end
  end
  return false
end
-- Menu `id`'s toggles out of its icon (Turn-ins', Objectives'), the other way from the row as a Map Layers group's
-- layers: up from a row going right, right of a column going up. The other menu's put in first. Nil when it can't.
function G.OpenQuestWaySub(id)
  local m = G.questWays
  if not (m and m:IsShown() and G.QUEST_WAY_MENUS[id]) then return nil end
  G.CloseQuestWaySub()
  local icon
  for _, b in ipairs(G.QuestWaysButtons()) do
    if b.id == id then icon = b end
  end
  if not icon then return nil end
  m.sub = id
  local parent = icon:GetParent() or UIParent
  local list = G.QuestWayList(id)
  for j = 1, #list do
    local b = Icon(m, j, parent, m.subButtons)
    b:ClearAllPoints()
    if m.sideways then
      b:SetPoint("BOTTOM", icon, "TOP", 0, 4 + (j - 1) * G.QUICK_STEP_MENU)
    else
      b:SetPoint("LEFT", icon, "RIGHT", 4 + (j - 1) * G.QUICK_STEP_BAR, 0)
    end
    b:SetFrameStrata("FULLSCREEN_DIALOG")
    b:SetAlpha(1)
    b:Show()
  end
  for j = #list + 1, #m.subButtons do m.subButtons[j]:Hide() end
  m.subCount = #list
  G.RefreshQuestWays()
  G.PlaceQuestWaysLevels(m, true)
  m.idle = 0
  -- (with the controller: its focus on the first of them)
  if G.QuestWaysPadOn() then
    local P = ns.Pad
    P.SetFocus(nil)
    P.SetFocus(m.subButtons[1])
  end
  return m.subButtons[1]
end
-- The open menu's toggles put in (the row stays out). True when one was out.
function G.CloseQuestWaySub()
  local m = G.questWays
  if not (m and m.sub) then return false end
  m.sub, m.subCount = nil, 0
  for _, b in pairs(m.subButtons) do
    if GameTooltip:GetOwner() == b then GameTooltip:Hide() end
    b:Hide()
  end
  G.RefreshQuestWays()
  return true
end
function G.ToggleQuestWaySub(id)
  local m = G.questWays
  if m and m.sub == id then
    G.CloseQuestWaySub()
    return true
  end
  return G.OpenQuestWaySub(id) ~= nil
end
function G.CloseQuestWays()
  local m = G.questWays
  if not m then return end
  -- (its catcher and icons too while the frame itself isn't shown: left out by an error as they opened, the catcher
  -- over the whole screen ate every click, the search's results' too, and this returned early, till a /reload)
  if not m:IsShown() then
    if m.catch and m.catch:IsShown() then m.catch:Hide() end
    for _, pool in ipairs({ m.buttons, m.subButtons or {} }) do
      for _, b in pairs(pool) do
        if b:IsShown() then b:Hide() end
      end
    end
    m.sub = nil
    return
  end
  local P = ns.Pad
  local sel = G.QuestWaysSel()
  m:Hide()
  m.sub = nil
  if m.catch then m.catch:Hide() end
  for _, pool in ipairs({ m.buttons, m.subButtons or {} }) do
    for _, b in pairs(pool) do
      if GameTooltip:GetOwner() == b then GameTooltip:Hide() end
      b:Hide()
    end
  end
  if sel and P and P.SetFocus then P.SetFocus(nil) end
end
-- Out from `owner` (the Quest Route button) as Quick Find's: from a column going up, a row going right; from a row
-- going right, a column going up. Quick Find's and a group's flyouts shut meanwhile (they'd lie over each other).
function G.OpenQuestWays(owner)
  owner = owner or G.questRouteButton
  if not owner then return nil end
  G.questWays = G.questWays or Build()
  local m = G.questWays
  m.owner = owner
  -- (shown first: whatever goes wrong below, G.CloseQuestWays and its clock still shut the icons and the catcher)
  m.idle = 0
  m:Show()
  if G.CloseMenuFlyout then G.CloseMenuFlyout() end -- (another button's settings flyout: shut, MenuFlyouts.lua)
  -- (the search: it opens beside its button, its rows under these icons and their catcher)
  local sp = G.searchPanel
  if sp and sp:IsShown() then sp:Hide() end
  if G.quickFindOpen and G.SetQuickFindOpen then G.SetQuickFindOpen(false) end
  if G.CloseOpenGroup then G.CloseOpenGroup() end
  local where
  for _, t in ipairs(G.QUICK or {}) do
    if t.id == "questRoute" then where = t.where end
  end
  local sideways = where == "barUp" or where == "menuUp"
  local parent = owner:GetParent() or UIParent
  local list = G.QuestWayList()
  for j = 1, #list do
    local b = Icon(m, j, parent)
    b:ClearAllPoints()
    if sideways then
      b:SetPoint("LEFT", owner, "RIGHT", 4 + (j - 1) * G.QUICK_STEP_BAR, 0)
    else
      b:SetPoint("BOTTOM", owner, "TOP", 0, 4 + (j - 1) * G.QUICK_STEP_MENU)
    end
    -- (over the click-catcher: its strata, a level above it, G.PlaceQuestWaysLevels)
    b:SetFrameStrata("FULLSCREEN_DIALOG")
    b:SetAlpha(1)
    b:Show()
  end
  for j = #list + 1, #m.buttons do m.buttons[j]:Hide() end
  m.count = #list
  m.sideways = sideways
  -- (no menu's toggles out yet: Turn-ins' and Objectives' come out when theirs is clicked)
  m.sub, m.subCount = nil, 0
  for _, b in pairs(m.subButtons) do b:Hide() end
  -- (the catcher with the icons, on their parent: drawn where they are, G.PlaceQuestWaysLevels)
  local catch = m.catch
  if catch:GetParent() ~= parent then
    catch:SetParent(parent)
    catch:SetFrameStrata("FULLSCREEN_DIALOG")
    catch:ClearAllPoints()
    catch:SetAllPoints(UIParent)
  end
  catch:Show()
  G.RefreshQuestWays()
  if GameTooltip:GetOwner() == owner then GameTooltip:Hide() end
  if G.mapMenu then G.mapMenu.idle = 0 end
  m.idle = 0
  G.PlaceQuestWaysLevels(m, true)
  G.QuestWaysKeys(m)
  -- (with the controller: its focus on the first icon, the one next to the button)
  if G.QuestWaysPadOn() then
    local P = ns.Pad
    P.SetFocus(nil)
    P.SetFocus(m.buttons[1])
  end
  return m
end
function G.ToggleQuestWays(owner)
  if G.QuestWaysOpen() then
    G.CloseQuestWays()
    return false
  end
  return G.OpenQuestWays(owner) ~= nil
end

-- The controller ------------------------------------------------------------------------------------------------------

-- The controller in use on the map (its buttons bound, a pad pressed since the mouse was).
function G.QuestWaysPadOn()
  local P = ns.Pad
  return (P and P.bound and P.used and P.SetFocus) and true or false
end
-- The icon in the controller's focus (Pad's gold ring round it, its tooltip shown), or nil.
function G.QuestWaysSel()
  local P = ns.Pad
  local f = P and P.focus
  if not f then return nil end
  for _, b in ipairs(G.QuestWaysAllButtons()) do
    if b == f then return b end
  end
  return nil
end
-- Whether the controller's focus is on one of the open menu's toggles (Turn-ins', Objectives').
function G.QuestWaySubSel()
  local f = G.QuestWaysSel()
  return (f and f.agpsQuestWaySub) and true or false
end
-- The focus `step` icons on, round at the ends (none in focus: the first): over the open menu's toggles while it's on
-- one of them, else over the row (a menu's toggles put in as the focus leaves its icon).
function G.QuestWaysMove(step)
  local sub = G.QuestWaySubSel()
  if not sub and step ~= 0 then G.CloseQuestWaySub() end
  local list = sub and G.QuestWaySubButtons() or G.QuestWaysButtons()
  local P = ns.Pad
  if #list == 0 or not (P and P.SetFocus) then return false end
  local at
  for i, b in ipairs(list) do
    if b == P.focus then at = i end
  end
  P.SetFocus(at and list[((at - 1 + step) % #list) + 1] or list[1])
  return true
end
-- Shut, the controller's focus back on the button that opened them; on a menu's toggle, only those put in, the focus
-- back on the menu's icon.
function G.QuestWaysBack()
  if G.QuestWaySubSel() then
    local icon = G.QuestWayMenuIcon()
    G.CloseQuestWaySub()
    local P = ns.Pad
    if P and P.SetFocus and icon then
      P.SetFocus(nil)
      P.SetFocus(icon)
    end
    return true
  end
  local m = G.questWays
  local owner = m and m.owner
  G.CloseQuestWays()
  local P = ns.Pad
  if P and owner and owner:IsShown() and P.MenuOpen and P.MenuOpen() then
    P.SetFocus(nil) -- (its tooltip again, as the focus coming onto it shows)
    P.SetFocus(owner)
  end
  return true
end
-- A pad's controls while the icons are out (`has`: the pressed controls' ids, Pad.Run's): true when taken, nil to leave
-- them to the map menu's (Map menu: shut with it). As in Quick Find: up and right the next icon, down and left the one
-- before; A turns the one in focus on or off (they stay out), B or X shuts them.
function G.QuestWaysPad(has)
  if not G.QuestWaysOpen() then return nil end
  if has.panUp or has.panRight then return G.QuestWaysMove(1) end
  if has.panDown or has.panLeft then return G.QuestWaysMove(-1) end
  if has.select or has.yes or has.click then
    local b = G.QuestWaysSel()
    if not b then return G.QuestWaysMove(0) end
    local P = ns.Pad
    local owner = G.questWays.owner
    G.QuestWayPick(b.id)
    -- (a toggle: still out, the focus where it was; a menu: its toggles out, the focus on the first, or put in again,
    -- the focus on its icon)
    if G.QuestWaysOpen() then
      if b.menu and not G.QuestWaySubSel() and P and P.SetFocus and P.focus ~= b then
        P.SetFocus(nil)
        P.SetFocus(b)
      end
      return true
    end
    -- (shut by Quest Route options or a question: the map menu still open, the focus back on the button; shut, the
    -- map's own marks)
    if P and P.MenuOpen and P.MenuOpen() then
      if owner and owner:IsShown() then P.SetFocus(owner) end
    elseif P then
      P.SetFocus(nil)
      if P.ShowMarks then P.ShowMarks(P.bound) end
    end
    return true
  end
  if has.back or has.remove then return G.QuestWaysBack() end
  if has.menu then
    G.CloseQuestWays()
    return nil
  end
  return true -- (the rest: nothing while they're out)
end
