-- Quick Search's key, chosen by the player (1.4.16, Kooki3z: "make it a whatsnew question off by default if the user
-- would rather have ctrl+s do a quick search", then "allow setting another binding on that page as well"). One row,
-- the same in What's New (WhatsNew.lua's W.ROWS) and in Options > Keys and buttons (Options.lua), so both match:
--   - a box, off by default: "Use Ctrl+S for Quick Search (replaces the game's Toggle Sound key)". Ticked shows CTRL-S
--     is Quick Search's now; ticking it gives CTRL-S to Quick Search (any other key it had goes); unticking gives CTRL-S
--     back to Toggle Sound when that's what it had, else leaves it free (Core.lua's SK.SetCtrlS).
--   - "Quick search key" with Set Key and Clear, and the key it has now. Set Key waits for the next key (Shift, Ctrl
--     or Alt with it); Escape cancels; Set Key's right-click or Clear takes the key off. A key another action has asks
--     first, on one line: "Ctrl-X is used by <action>. Replace It?" with Replace and Cancel; only Replace changes it. A
--     key of their own turns the Ctrl+S box off (CTRL-S given back as above).
-- Out of combat only: in a fight the change waits for its end, the row saying so (SK.later, Core's
-- PLAYER_REGEN_ENABLED).
local _, ns = ...
local L = ns.L or setmetatable({}, { __index = function(_, k) return k end })
local Format = ns.Format or string.format

local QK = {}
ns.QuickSearchKey = QK

QK.W = 540 -- (the row's width)
QK.H = 84 -- (its height: the box, the key line, the message line)
QK.rows = {}
local MODIFIER_KEYS = { LSHIFT = true, RSHIFT = true, LCTRL = true, RCTRL = true, LALT = true, RALT = true,
  LMETA = true, RMETA = true, UNKNOWN = true }

local function SK() return ns.SearchKey end
-- A key as the game writes it ("Ctrl-S").
function QK.KeyName(key)
  return GetBindingText and GetBindingText(key) or key
end
-- An action's name as Key Bindings shows it ("Toggle Sound"), else its id.
function QK.ActionName(action)
  local n = GetBindingName and GetBindingName(action)
  if type(n) == "string" and n ~= "" then return n end
  return action
end
-- Every row as the bindings are now (a change here, in another row, or after a fight).
function QK.RefreshAll()
  for _, r in ipairs(QK.rows) do r.Refresh() end
end

local function Tip(self, title, text)
  GameTooltip:SetOwner(self, "ANCHOR_RIGHT")
  GameTooltip:SetText(title, 1, 1, 1)
  if text then GameTooltip:AddLine(text, nil, nil, nil, true) end
  GameTooltip:Show()
end

-- The row in `parent` (placed by the caller). r.Refresh brings it up to date.
function QK.Row(parent)
  local r = CreateFrame("Frame", nil, parent)
  r:SetSize(QK.W, QK.H)
  -- (the Ctrl+S box)
  local cb = CreateFrame("CheckButton", nil, r, "UICheckButtonTemplate")
  cb:SetSize(24, 24)
  cb:SetPoint("TOPLEFT", r, "TOPLEFT", 0, 0)
  cb.label = cb:CreateFontString(nil, "ARTWORK", "GameFontHighlight")
  cb.label:SetPoint("LEFT", cb, "RIGHT", 2, 0)
  cb.label:SetText(L["Use Ctrl+S for Quick Search (replaces the game's Toggle Sound key)"])
  r.ctrlS = cb
  -- (the key line: its label, Set Key, Clear, the key it has)
  local label = r:CreateFontString(nil, "ARTWORK", "GameFontHighlight")
  label:SetPoint("TOPLEFT", r, "TOPLEFT", 4, -34)
  label:SetText(L["Quick search key"])
  r.label = label
  local set = ns.UI.GoldButton(r, L["Set Key"])
  set:SetPoint("LEFT", label, "RIGHT", 10, 0)
  r.set = set
  local clear = ns.UI.GoldButton(r, L["Clear"])
  clear:SetPoint("LEFT", set, "RIGHT", 6, 0)
  r.clear = clear
  local key = r:CreateFontString(nil, "ARTWORK", "GameFontNormal")
  key:SetPoint("LEFT", clear, "RIGHT", 10, 0)
  r.key = key
  -- (the message line: what happened, or the Replace It? question with its buttons)
  local msg = r:CreateFontString(nil, "ARTWORK", "GameFontHighlightSmall")
  msg:SetPoint("TOPLEFT", r, "TOPLEFT", 4, -64)
  msg:SetJustifyH("LEFT")
  r.msg = msg
  local replace = ns.UI.GoldButton(r, L["Replace"])
  replace:SetPoint("LEFT", msg, "RIGHT", 8, 0)
  replace:Hide()
  r.replace = replace
  local cancel = ns.UI.GoldButton(r, L["Cancel"])
  cancel:SetPoint("LEFT", replace, "RIGHT", 6, 0)
  cancel:Hide()
  r.cancel = cancel

  local function Ask(k)
    r.asking = k
    replace:SetShown(k ~= nil)
    cancel:SetShown(k ~= nil)
  end
  local function Say(text)
    Ask(nil)
    msg:SetText(text or "")
  end
  -- (what SK's call said)
  local function Result(res, before, k)
    if res == "wait" then
      Say(L["Changes after the fight."])
    elseif res == "bad" then
      Say(L["|cffff6060That key can't be used.|r"])
    elseif res == "conflict" then
      msg:SetText(Format(L["%s is used by %s. Replace It?"], QK.KeyName(k), QK.ActionName(before)))
      Ask(k)
    else
      Say("")
    end
    r.Refresh()
    return res
  end
  r.Result = Result

  local waiting = false
  local function Stop()
    waiting = false
    set:EnableKeyboard(false)
    r.Refresh()
  end
  r.waiting = function() return waiting end
  function r.Refresh()
    local S = SK()
    cb:SetChecked(S and S.CtrlSOn() or false)
    key:SetText(S and S.KeyText() or L["Not bound"])
    set:Label(waiting and L["Press a key..."] or L["Set Key"])
  end
  function r.Pick(k)
    local S = SK()
    if not S then return nil end
    local res, before = S.SetKey(k)
    return Result(res, before, k)
  end
  function r.Clear()
    waiting = false
    set:EnableKeyboard(false)
    local S = SK()
    return S and Result(S.ClearKey()) or nil
  end

  cb:SetScript("OnClick", function(self)
    local S = SK()
    if not S then return end
    Result(S.SetCtrlS(self:GetChecked() and true or false))
  end)
  cb:SetScript("OnEnter", function(self)
    Tip(self, L["Quick Search"], L["Ctrl+S opens the map with its search box ready to type in. Untick it and Ctrl+S goes back to Toggle Sound, if that's what it was."])
  end)
  cb:SetScript("OnLeave", GameTooltip_Hide)

  set:RegisterForClicks("LeftButtonUp", "RightButtonUp")
  set:SetScript("OnClick", function(_, button)
    if button == "RightButton" then return r.Clear() end
    Say("")
    if waiting then return Stop() end
    waiting = true
    set:EnableKeyboard(true)
    r.Refresh()
  end)
  set:SetScript("OnKeyDown", function(_, k)
    if not waiting then return end
    if k == "ESCAPE" then
      Stop()
      return
    end
    if MODIFIER_KEYS[k] then return end -- (the key itself to come)
    local full = (IsAltKeyDown() and "ALT-" or "") .. (IsControlKeyDown() and "CTRL-" or "")
      .. (IsShiftKeyDown() and "SHIFT-" or "") .. k
    Stop()
    r.Pick(full)
  end)
  -- (keyboard capture only while it waits: the character can still move with the row shown)
  set:EnableKeyboard(false)
  set:SetScript("OnHide", function() if waiting then Stop() end end)
  set:SetScript("OnEnter", function(self)
    Tip(self, L["Quick search key"], L["Click, then press a key (Shift, Ctrl or Alt with it if you like). It opens the map with its search box ready, so you can type a place at once. Escape cancels, right-click clears it. Also in the game's Key Bindings, under AddOns."])
  end)
  set:SetScript("OnLeave", GameTooltip_Hide)
  clear:SetScript("OnClick", function() r.Clear() end)
  replace:SetScript("OnClick", function()
    local k = r.asking
    local S = SK()
    if not (k and S) then return Say("") end
    Result(S.SetKey(k, true))
  end)
  cancel:SetScript("OnClick", function() Say("") end)
  r:SetScript("OnShow", function() r.Refresh() end)

  QK.rows[#QK.rows + 1] = r
  r.Refresh()
  return r
end

-- A binding changed (any row, or a change put off by a fight done): every row again.
if ns.SearchKey then
  ns.SearchKey.onChange = function()
    QK.RefreshAll()
  end
end
