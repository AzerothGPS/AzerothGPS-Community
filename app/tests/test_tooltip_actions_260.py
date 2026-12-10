"""Tooltip action lines in one color (item 260, Kooki3z 2026-12-09): in every AzerothGPS tooltip, a line telling the
player about an action ("Shift-click: ...", "Right-click: ...", "Double-click: ...", "Ctrl-click: ...", "Drag: ...",
"Mouse wheel ...", a controller button's "A: ...") is the light blue of the map's quest tooltips ("Double-click: add
as a stop"), through one helper (Core.lua's ns.TipAction, ns.TipActionTitle, ns.TipActionText), never a color of
its own."""

import re
from pathlib import Path

import pytest

ADDON = Path(__file__).resolve().parents[2] / "addon" / "AzerothGPS"

# the quest tooltip's blue, as it has been since its "Double-click: add as a stop" line (image 458's tooltip)
QUEST_BLUE = (0.4, 0.8, 1.0)

# an L key that tells of an action: "X-click: ...", "Drag: ...", "Drag to ...", "Mouse wheel ..."
ACTION_KEY = re.compile(
    r"^(?:(?:Shift|Right|Double|Ctrl|Alt|Left|Middle)[- ]click\b|(?:Shift|Ctrl|Alt) \+ |Click:|Drag(?::| to )|Mouse wheel)")
KEY = re.compile(r"""(?<![\w.])L\[\s*"((?:[^"\\\n]|\\.)*)"\s*\]""")
# a tooltip call: any AddLine / AddDoubleLine, a tooltip's SetText, and the same through pcall(tip.AddLine, tip, ...)
CALL = re.compile(
    r"(?:[:.](?:AddLine|AddDoubleLine)\s*\("
    r"|(?:GameTooltip|\btip|\btt|Tooltip)\s*:\s*SetText\s*\("
    r"|pcall\(\s*[\w.]+\.(?:AddLine|AddDoubleLine|SetText)\s*,)")
PAD_LABEL = re.compile(r"ActionLabel|ActionIcon|KeyLabel")
COLOR = re.compile(r"0\.4\s*,\s*0\.8\s*,\s*1(?![\d.])")


def _code_files():
    for p in sorted(ADDON.rglob("*.lua")):
        rel = p.relative_to(ADDON).parts
        if rel[0] in ("Locales", "Data") or (rel[0] == "Atlas" and rel[1] == "Data"):
            continue
        yield p


def _strip_comments(src: str) -> str:
    """The code without its comments, strings kept (a "--" in a string is left alone)."""
    out, i, n = [], 0, len(src)
    while i < n:
        c = src[i]
        if c in "\"'":
            j = i + 1
            while j < n and src[j] != c and src[j] != "\n":
                j += 2 if src[j] == "\\" else 1
            out.append(src[i:j + 1])
            i = j + 1
        elif src.startswith("--", i):
            m = re.match(r"--\[(=*)\[.*?\]\1\]", src[i:], flags=re.S)
            if m:
                i += m.end()
            else:
                j = src.find("\n", i)
                i = n if j < 0 else j
        else:
            out.append(c)
            i += 1
    return "".join(out)


def _args(src: str, start: int) -> str:
    """The text from `start` to the call's closing parenthesis (strings skipped)."""
    depth, i, n = 1, start, len(src)
    while i < n and depth:
        c = src[i]
        if c in "\"'":
            j = i + 1
            while j < n and src[j] != c:
                j += 2 if src[j] == "\\" else 1
            i = j + 1
            continue
        if c == "(":
            depth += 1
        elif c == ")":
            depth -= 1
        i += 1
    return src[start:i - 1]


def _tooltip_calls():
    for p in _code_files():
        src = _strip_comments(p.read_text(encoding="utf-8"))
        for m in CALL.finditer(src):
            yield p, src.count("\n", 0, m.start()) + 1, _args(src, m.end())


def test_no_tooltip_action_line_is_added_without_the_helper():
    # (an action line's AddLine / SetText of its own: its own color, not the one blue; ns.TipAction instead)
    bad = []
    for p, line, args in _tooltip_calls():
        keys = KEY.findall(args)
        if any(ACTION_KEY.match(k) for k in keys) or (
                any(k.startswith("%s: ") for k in keys) and PAD_LABEL.search(args)):
            bad.append(f"{p.name}:{line}: {args.strip()[:100]}")
    assert not bad, "tooltip action lines not through ns.TipAction:\n" + "\n".join(bad)


def test_the_action_blue_is_written_in_one_place_only():
    # (no per-file copies of the color in a tooltip's lines: the helper's ns.TIP_ACTION alone)
    bad = [f"{p.name}:{line}" for p, line, args in _tooltip_calls() if COLOR.search(args)]
    assert not bad, bad
    core = (ADDON / "Core.lua").read_text(encoding="utf-8")
    assert re.search(r"ns\.TIP_ACTION\s*=\s*\{\s*0\.4,\s*0\.8,\s*1\s*\}", core)
    hexes = {p.name for p in _code_files() if "66ccff" in p.read_text(encoding="utf-8").lower()}
    assert hexes == {"Core.lua"}, hexes


def test_action_lines_say_x_click_colon_action():
    # (Kooki3z: "Right-click: its settings", not "Right-click for its settings"; the same "X-click: action" everywhere)
    src = "\n".join(_strip_comments(p.read_text(encoding="utf-8")) for p in _code_files())
    bad = sorted({k for k in KEY.findall(src) if re.match(r"^(?:Shift|Right|Double|Ctrl|Alt|Left)-click (?:for|to) ", k)})
    assert not bad, bad


# ------------------------------------------------------------------------------------------------ in the game harness
pytest.importorskip("lupa.lua51")


@pytest.fixture(scope="module")
def game():
    from azerothgps.gameharness import start
    lua, ns = start()
    yield lua, ns


def _recording(lua):
    """GameTooltip's lines from here on, each (text, r, g, b), and a function putting its own back."""
    lua.execute("""
      AGPS_TA_LINES = {}
      AGPS_TA_OLD = { a = GameTooltip.AddLine, s = GameTooltip.SetText }
      GameTooltip.AddLine = function(_, t, r, g, b) AGPS_TA_LINES[#AGPS_TA_LINES + 1] = { tostring(t), r, g, b } end
      GameTooltip.SetText = function(_, t, r, g, b) AGPS_TA_LINES[#AGPS_TA_LINES + 1] = { tostring(t), r, g, b } end
    """)

    def lines():
        t = lua.eval("AGPS_TA_LINES")
        return [(str(t[i][1]), t[i][2], t[i][3], t[i][4]) for i in range(1, len(t) + 1)]

    def restore():
        lua.execute("GameTooltip.AddLine, GameTooltip.SetText = AGPS_TA_OLD.a, AGPS_TA_OLD.s")
    return lines, restore


def _color(lines, text):
    hit = [l for l in lines if l[0] == text]
    assert hit, (text, lines)
    return tuple(round(float(v), 3) for v in hit[0][1:])


def test_the_helpers_color_is_the_quest_tooltips_blue(game):
    lua, ns = game
    assert tuple(float(ns.TIP_ACTION[i]) for i in (1, 2, 3)) == QUEST_BLUE
    # (the color code the same color: 0.4, 0.8, 1 of 255)
    assert str(ns.TIP_ACTION_HEX).lower() == "|cff" + "".join("%02x" % round(v * 255) for v in QUEST_BLUE)
    assert str(ns.TipActionText("A\nB")) == "|cff66ccffA|r\n|cff66ccffB|r"


def test_a_map_icons_tooltip_its_double_click_and_quest_area_lines_in_the_one_blue(game):
    # the map's icon tooltip (a quest's: "Double-click: add as a stop"), and the quest's area line, gray before
    lua, ns = game
    G = ns.GPS
    lua.execute("""
      AGPS_TA_B = CreateFrame("Button")
      AGPS_TA_QACL = AGPS_NS.GPS.QuestAreaClickLine
      AGPS_NS.GPS.QuestAreaClickLine = function() return "Shift-click: hide this quest's area" end
    """)
    lines, restore = _recording(lua)
    try:
        # (the POI buttons' OnEnter, the same function for every map icon: G.poiButtons')
        b = lua.eval("AGPS_TA_B")
        b.name, b.note = "Somewhere", None
        enter = next((x._scripts.OnEnter for x in G.poiButtons.values() if x._scripts and x._scripts.OnEnter), None)
        if enter is None:
            G.Update()
            enter = next(x._scripts.OnEnter for x in G.poiButtons.values() if x._scripts and x._scripts.OnEnter)
        enter(b)
        said = lines()
    finally:
        restore()
        lua.execute("AGPS_NS.GPS.QuestAreaClickLine = AGPS_TA_QACL")
    assert _color(said, "Double-click: add as a stop") == QUEST_BLUE
    assert _color(said, "Shift-click: hide this quest's area") == QUEST_BLUE


def test_a_map_menu_buttons_right_click_line_in_the_blue(game):
    # ("Right-click for its settings." in gray before; Kooki3z: "Right-click: its settings", blue)
    lua, ns = game
    G = ns.GPS
    b = lua.eval("{ agpsRightClick = true }")
    lines, restore = _recording(lua)
    try:
        G.AddRightClickTip(b)
        said = lines()
    finally:
        restore()
    assert _color(said, "Right-click: its settings") == QUEST_BLUE


def test_the_shopping_list_buttons_tip_has_its_shift_click_in_the_blue_and_no_options_path():
    # (the screenshot: "Shift-click: edit your list." in the description's yellow, and "The list and its settings:
    # Options > Routing > Shopping list": the list has its own window now)
    # (the Shopping List held for 1.4.11 behind its gate, item 264: tested on)
    from azerothgps.gameharness import start
    lua, ns = start(shopping=True)
    tip = str(ns.Shopping.ButtonTip())
    assert "|cff66ccffShift-click: edit your list|r" in tip
    assert "Options > Routing" not in tip


def test_a_swims_right_click_line_is_blue_and_a_swim_that_stays_says_so_in_gray(game):
    lua, ns = game
    G = ns.GPS
    lines, restore = _recording(lua)
    try:
        G.AddTipLines(lua.globals().GameTooltip, lua.eval(
            '{ title = "Swim", lines = { "40 yd", "Right-click: avoid swimming for this stop" } }'))
        G.AddTipLines(lua.globals().GameTooltip, lua.eval(
            '{ title = "Swim", lines = { "No way round by land: this swim stays." }, noAction = true }'))
        said = lines()
    finally:
        restore()
    assert _color(said, "Right-click: avoid swimming for this stop") == QUEST_BLUE
    assert _color(said, "No way round by land: this swim stays.") == (0.7, 0.7, 0.7)
