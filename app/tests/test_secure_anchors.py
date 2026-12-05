"""Secure (protected) buttons are never anchored to our insecure frames.

WoW Forever 1.60.1 refuses it: "Action[SetPoint] failed because[Cannot anchor protected frames to regions]" (the
AzerothGPS-Scout addon's 0.2.2 error, fixed in Scout 0.2.3). The harness's stand-in (wowmock.lua: AnchorOK) fails the
same way for SetPoint and SetAllPoints, so every harness test catches it; these tests check the stand-in itself and the
addon's way round it, ns.AnchorSecure (Core.lua): anchored to UIParent at the region's spot, following it."""

import pytest


@pytest.fixture()
def game():
    pytest.importorskip("lupa.lua51")
    from azerothgps.gameharness import start
    lua, ns = start()
    lua.execute("AGPS_COMBAT = false InCombatLockdown = function() return AGPS_COMBAT end")
    return lua, ns


def _pcall(lua, code):
    return lua.eval(f"{{ pcall(function() {code} end) }}")


def test_the_stand_in_refuses_a_protected_frame_anchored_to_a_region(game):
    lua, _ = game
    lua.execute("""
      AGPS_WIN = CreateFrame("Frame", nil, UIParent)
      AGPS_SB = CreateFrame("Button", nil, UIParent, "UIPanelButtonTemplate, SecureActionButtonTemplate")
      AGPS_SB2 = CreateFrame("Button", nil, UIParent, "SecureActionButtonTemplate")
      AGPS_INNER = CreateFrame("Button", nil, AGPS_WIN, "SecureActionButtonTemplate")
    """)
    for code in ('AGPS_SB:SetPoint("CENTER", AGPS_WIN, "CENTER")',
                 'AGPS_SB:SetAllPoints(AGPS_WIN)',
                 'AGPS_SB:SetPoint("CENTER", AGPS_WIN:CreateTexture(), "CENTER")',
                 'AGPS_INNER:SetPoint("CENTER")',  # (no relative frame: its parent, insecure)
                 'AGPS_INNER:SetPoint("CENTER", 4, 4)',
                 'AGPS_INNER:SetAllPoints()'):
        ok = _pcall(lua, code)
        assert ok[1] is False and "Cannot anchor protected frames to regions" in str(ok[2]), code
    for code in ('AGPS_SB:SetPoint("CENTER", UIParent, "CENTER", 10, 10)',
                 'AGPS_SB:SetPoint("CENTER")',  # (its parent: UIParent)
                 'AGPS_SB:SetAllPoints(UIParent)',
                 'AGPS_SB:SetPoint("TOP", "UIParent", "TOP")',
                 'AGPS_SB:SetPoint("CENTER", AGPS_SB2, "CENTER")',  # (another protected frame)
                 'AGPS_WIN:SetPoint("CENTER", AGPS_SB, "CENTER")',  # (an insecure frame on a protected one)
                 'AGPS_SB:CreateTexture():SetAllPoints(AGPS_WIN)'):
        ok = _pcall(lua, code)
        assert ok[1] is True, (code, ok[2])


def _region(lua, left, bottom, width, height, scale=1):
    lua.execute(f"""
      AGPS_R = CreateFrame("Frame", nil, UIParent)
      AGPS_R.GetLeft = function() return AGPS_RL end
      AGPS_R.GetRight = function() return AGPS_RL and AGPS_RL + AGPS_RW end
      AGPS_R.GetBottom = function() return AGPS_RB end
      AGPS_R.GetTop = function() return AGPS_RB and AGPS_RB + AGPS_RH end
      AGPS_R.GetEffectiveScale = function() return AGPS_RS end
      AGPS_RL, AGPS_RB, AGPS_RW, AGPS_RH, AGPS_RS = {left}, {bottom}, {width}, {height}, {scale}
    """)


def _tick(lua, b):
    lua.eval("function(b) b._scripts.OnUpdate(b, 0.016) end")(b)


def test_anchor_secure_puts_it_on_uiparent_at_the_regions_spot_and_follows_it(game):
    lua, ns = game
    _region(lua, 100, 200, 300, 50)
    b = lua.eval('CreateFrame("Button", nil, UIParent, "SecureActionButtonTemplate")')
    assert ns.AnchorSecure(b, lua.eval("AGPS_R"), lua.eval('{ { "BOTTOMRIGHT", "BOTTOMRIGHT", -5, 5 } }'))
    pt = b._pts["BOTTOMRIGHT"]
    assert lua.eval("function(b) return b._pts.BOTTOMRIGHT[2] == UIParent end")(b)
    assert (pt[3], pt[4], pt[5]) == ("BOTTOMLEFT", 400 - 5, 200 + 5)
    # (the region dragged: the button follows on its next frame)
    lua.execute("AGPS_RL, AGPS_RB = 50, 20")
    _tick(lua, b)
    assert (b._pts["BOTTOMRIGHT"][4], b._pts["BOTTOMRIGHT"][5]) == (350 - 5, 20 + 5)
    # (the region at twice the scale: its edges in screen terms, the offsets still the button's own)
    lua.execute("AGPS_RS = 2")
    _tick(lua, b)
    assert (b._pts["BOTTOMRIGHT"][4], b._pts["BOTTOMRIGHT"][5]) == (700 - 5, 40 + 5)
    # (unchanged: not set again)
    lua.eval("""function(b)
      AGPS_SETS = 0
      local orig = b.SetPoint
      b.SetPoint = function(s, ...) AGPS_SETS = AGPS_SETS + 1 return orig(s, ...) end
    end""")(b)
    _tick(lua, b)
    assert lua.eval("AGPS_SETS") == 0


def test_in_combat_it_is_left_alone_and_unanchor_lets_go(game):
    lua, ns = game
    _region(lua, 100, 200, 300, 50)
    b = lua.eval('CreateFrame("Button", nil, UIParent, "SecureActionButtonTemplate")')
    ns.AnchorSecure(b, lua.eval("AGPS_R"), lua.eval('{ { "CENTER", "CENTER" } }'))
    assert (b._pts["CENTER"][4], b._pts["CENTER"][5]) == (250, 225)
    lua.execute("AGPS_COMBAT = true AGPS_RL = 0")
    _tick(lua, b)
    assert b._pts["CENTER"][4] == 250  # (a secure button can't move in a fight)
    assert not ns.AnchorSecure(b, lua.eval("AGPS_R"), lua.eval('{ { "CENTER", "CENTER" } }'))
    lua.execute("AGPS_COMBAT = false")
    ns.UnanchorSecure(b)
    _tick(lua, b)
    assert not lua.eval("function(b) return next(b._pts) end")(b)  # (anchored to nothing, not following)


def test_a_region_not_laid_out_yet_puts_it_off_the_screen_till_it_is(game):
    lua, ns = game
    _region(lua, 100, 200, 300, 50)
    lua.execute("AGPS_RL = nil")
    b = lua.eval('CreateFrame("Button", nil, UIParent, "SecureActionButtonTemplate")')
    assert not ns.AnchorSecure(b, lua.eval("AGPS_R"), lua.eval('{ { "CENTER", "CENTER" } }'))
    assert b._pt[4] < -500 and b._pt[5] < -500
    lua.execute("AGPS_RL = 100")
    _tick(lua, b)
    assert (b._pts["CENTER"][4], b._pts["CENTER"][5]) == (250, 225)


def test_the_reload_button_lies_over_its_plain_button_without_anchoring_to_it(game):
    lua, ns = game
    _region(lua, 100, 200, 120, 22)
    lua.execute("""
      AGPS_WIN = CreateFrame("Frame", nil, UIParent)
      AGPS_R:SetText("Reload UI")
    """)
    b = ns.SecureReloadButton(lua.eval("AGPS_R"), lua.eval("AGPS_WIN"), "AzerothGPSTestReload")
    assert b is not None and b._protected
    b.Sync()  # (raised before: SetAllPoints(over))
    assert b._shown and b._text == "Reload UI"
    tl, br = b._pts["TOPLEFT"], b._pts["BOTTOMRIGHT"]
    assert lua.eval("function(b) return b._pts.TOPLEFT[2] == UIParent and b._pts.BOTTOMRIGHT[2] == UIParent end")(b)
    assert (tl[4], tl[5], br[4], br[5]) == (100, 222, 220, 200)
    lua.execute("AGPS_RL = 300")  # (its window dragged)
    _tick(lua, b)
    assert (b._pts["TOPLEFT"][4], b._pts["BOTTOMRIGHT"][4]) == (300, 420)


def test_the_maps_and_the_arrows_use_buttons_and_the_target_button_go_on_uiparent(game):
    lua, ns = game
    G, A = ns.GPS, ns.Arrow
    on = lua.eval("""function(b, region)
      for _, p in pairs(b._pts) do if p[2] ~= UIParent then return false end end
      return next(b._pts) ~= nil and b.secureAnchor.region == region
    end""")
    t = lua.eval("{ item = 6948, [8] = 'your Hearthstone', [10] = 'Orgrimmar' }")
    lua.execute("AGPS_NS.GPS.MinimapMode = function() return false end")  # (the map's panel shows its button)
    assert G.useBtn is not None and G.useBtn._protected
    G.UpdateUseButton(t)  # (raised before: SetPoint on the directions panel)
    assert G.useBtn._shown and on(G.useBtn, G.useBtn.panel)
    arrow_btn = lua.eval("AzerothGPSArrowUseButton")
    assert arrow_btn is not None and arrow_btn._protected
    A.SetUse(t)  # (raised before: SetPoint on the arrow's panel)
    assert arrow_btn._shown and on(arrow_btn, A.frame)
    b = lua.eval('CreateFrame("Button", nil, UIParent, "SecureActionButtonTemplate")')
    for spot in ("sprint", "corner", "map", "use"):
        panel = A.dir if spot in ("sprint", "corner") else G.navPanel
        G.PlaceTargetButton(b, panel, spot)
        assert on(b, A.stale if spot == "sprint" else panel), spot
