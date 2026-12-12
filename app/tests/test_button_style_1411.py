"""One button look and one +/- look everywhere (1.4.11, Kooki3z 2026-12-11: "anywhere we are using default red buttons,
I want to update these to the new button style, this should be standard just like the template used for windows with
the AzerothGPS logos. Also anywhere "+/-" buttons are used I want these to simply be yellow + or - that highlight white
when hovered, this is also a new standard"). Buttons.lua's UI.GoldButton / UI.NewButton (the setup's gold outline) and
UI.SignButton / UI.SkinSign (a plain yellow "+" or "-", white under the mouse or a controller's focus). No addon file
makes the game's red panel buttons or uses its PlusButton / MinusButton art again."""

import re
from pathlib import Path

from test_setup import _start
from test_whatsnew import UPDATING

ADDONS = Path(__file__).resolve().parents[2] / "addon"
# (the game's red panel buttons, and its +/- art)
RED = re.compile(r"UIPanelButton(?:Gray|NoTooltip|DynamicResize)?Template|GameMenuButtonTemplate|"
                 r"UIMenuButtonStretchTemplate|MagicButtonTemplate|SharedButton(?:Small|Large)?Template|"
                 r"UIPanelSquareButton")
SIGNS = re.compile(r"UI-(?:Plus|Minus)Button|(?:Plus|Minus)Button-(?:Up|Down|Hilight|Disabled)", re.I)


def _addon_files():
    """Every Lua and XML file of the addons we ship, but the world grid's data folders (AzerothGPS_WG*)."""
    for folder in sorted(ADDONS.iterdir()):
        if not folder.is_dir() or folder.name.startswith("AzerothGPS_WG"):
            continue
        for p in sorted(folder.rglob("*")):
            if p.suffix.lower() in (".lua", ".xml"):
                yield p


def _code(p):
    """The file's lines without their comments (a comment naming the old template is fine)."""
    out = []
    for i, line in enumerate(p.read_text(encoding="utf-8", errors="replace").splitlines(), 1):
        if p.suffix.lower() == ".lua":
            line = line.split("--", 1)[0]
        out.append((i, line))
    return out


def test_no_addon_file_makes_the_game_s_red_buttons_or_its_plus_minus_art():
    files = list(_addon_files())
    assert any(p.name == "Buttons.lua" for p in files)
    bad = []
    for p in files:
        if p.name.endswith(".toc"):
            continue
        for i, line in _code(p):
            if RED.search(line) or SIGNS.search(line):
                bad.append(f"{p.relative_to(ADDONS)}:{i}: {line.strip()}")
    assert not bad, "use ns.UI.GoldButton / ns.UI.NewButton / ns.UI.SignButton (Buttons.lua):\n" + "\n".join(bad)


def test_the_shared_helpers_load_first_and_the_setup_uses_them():
    lua, ns = _start(saved=UPDATING)
    toc = (ADDONS / "AzerothGPS" / "AzerothGPS.toc").read_text(encoding="utf-8").splitlines()
    # (early, before every file that makes a button; Scheduler.lua stays right after Core.lua, test_scheduler.py)
    assert toc.index("Buttons.lua") == toc.index("Scheduler.lua") + 1 == toc.index("Core.lua") + 2
    assert lua.eval("AGPS_NS.Setup.GoldButton == AGPS_NS.UI.GoldButton and AGPS_NS.Setup.SkinGold == AGPS_NS.UI.SkinGold")
    assert lua.eval("AGPS_NS.Setup.GOLD == AGPS_NS.UI.GOLD")


def test_a_gold_button_keeps_its_look_through_a_later_handler_and_looks_off_disabled():
    lua, ns = _start(saved=UPDATING)
    b = ns.UI.NewButton(lua.globals().UIParent)
    assert b.agpsGold and str(b.agpsGoldState) == "normal" and b._h == 22
    lua.execute("AGPS_TIP = 0")
    # (a tooltip handler set after it's made: the hover look still comes with it)
    b.SetScript(b, "OnEnter", lua.eval("function() AGPS_TIP = AGPS_TIP + 1 end"))
    b._scripts.OnEnter(b)
    assert str(b.agpsGoldState) == "hover" and lua.eval("AGPS_TIP") == 1
    b._scripts.OnLeave(b)
    assert str(b.agpsGoldState) == "normal"
    b.Disable(b)
    assert str(b.agpsGoldState) == "off"
    b.Enable(b)
    b.SetFocused(b, True)  # (a controller's focus: lit as under the mouse)
    assert str(b.agpsGoldState) == "hover"
    p = ns.UI.GoldButton(lua.globals().UIParent, "Next", None, True)
    assert str(p.agpsGoldState) == "primary" and p._w >= 90


def test_a_sign_is_yellow_white_lit_and_gray_off():
    lua, ns = _start(saved=UPDATING)
    lua.execute("""
      AGPS_COLORS = {}
      local UI = AGPS_NS.UI
      AGPS_SIGN = UI.SignButton(UIParent, "+", 22, 20, function() AGPS_SIGN_CLICKED = true end)
      local fs = AGPS_SIGN.sign
      function fs:SetTextColor(r, g, b) AGPS_COLORS[#AGPS_COLORS + 1] = string.format("%.2f,%.2f,%.2f", r, g, b) end
      UI.SignLook(AGPS_SIGN)
    """)
    b = lua.eval("AGPS_SIGN")
    colors = lua.eval("AGPS_COLORS")
    assert str(b.sign._text) == "+" and lua.eval("AGPS_SIGN.label == AGPS_SIGN.sign") and b._w == 22 and b._h == 20
    assert colors[len(colors)] == "1.00,0.82,0.00" and str(b.agpsSignState) == "normal"  # (the game's yellow)
    b.SetScript(b, "OnEnter", lua.eval("function() end"))  # (a tooltip set later: still white under the mouse)
    b._scripts.OnEnter(b)
    assert colors[len(colors)] == "1.00,1.00,1.00" and str(b.agpsSignState) == "hover"
    b._scripts.OnLeave(b)
    assert colors[len(colors)] == "1.00,0.82,0.00"
    b.SetFocused(b, True)
    assert str(b.agpsSignState) == "hover"
    b.SetFocused(b, False)
    b.SetEnabled(b, False)
    assert str(b.agpsSignState) == "off"
    b.SetEnabled(b, True)
    b.SetSign(b, "-")
    assert str(b.sign._text) == "-"
    b._scripts.OnClick(b)
    assert lua.eval("AGPS_SIGN_CLICKED")
    # (no frame or background: only its glyph)
    assert b.agpsBg is None


def test_the_popups_question_buttons_are_gold():
    lua, ns = _start(saved=UPDATING)
    ns.Ask("AGPSTestAsk", "Go?", "Yes", "No", None, None)
    f = lua.eval("AGPS_NS.lastAsk") or lua.eval("_G.AGPSTestAsk")
    assert f is not None
    assert f.yes.agpsGold and f.no.agpsGold and f.yes.agpsPrimary and not f.no.agpsPrimary


def test_options_folds_the_route_panel_and_the_floor_bars_use_the_sign():
    lua, ns = _start(saved=UPDATING)
    O, G = ns.Options, ns.GPS
    O.Show()
    heads = [r for p in O.search.pages.values() for r in p.rows.values() if r.header and r.foldButton]
    assert heads and all(r.foldButton.agpsSign and r.foldButton.sign for r in heads)
    for b in (G.stepsToggle, G.stepsMore, G.importButton):
        assert b.agpsSign and b.agpsBg is None, b
    assert str(G.stepsToggle.label._text) == "-" and str(G.stepsMore.label._text) == "+"
    assert str(G.importButton.sign._text) == "+"
    mx = G.mx
    if mx and mx.bar:
        assert mx.bar.up.agpsSign and mx.bar.down.agpsSign


def test_the_converted_windows_buttons_are_gold():
    lua, ns = _start(saved=UPDATING)
    F = ns.Faq
    F.Open()
    assert F.window.close.agpsGold
    ns.Import.Toggle()
    imp = lua.eval("AzerothGPSImport")
    assert imp.go.agpsGold and imp.mine.agpsGold
    assert ns.GPS.confirmRouteBtn.agpsGold
