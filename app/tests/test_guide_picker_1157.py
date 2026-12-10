"""Which leveling guide the route follows (1.4.10, issue #1157: a player with Zygor and RestedXP both installed found the
route waiting on a RestedXP step while following Zygor, "no way for me to choose either one"; Kooki3z 2026-12-10:
"add showing buttons for all installed guides but only allow one to be active at a time").

The cause: the setup's guide page ("Follow the guide", Setup.lua's S.SetGuideFollow) turned on the first loaded guide in
a fixed order, RestedXP before Zygor, every time. Now the guide buttons on the map menu are the picker (one per guide
loaded, lit while followed, one at a time), Options > Routing has the same choice, the pick is kept per character and
is the one the setup's page turns on again, and before any pick the guide in use (its window shown) wins."""

import pytest

pytest.importorskip("lupa.lua51")

import test_zygor as TZ  # noqa: E402

RXP = "RXPG_ARROW = { element = { wx = 330.0, wy = 2270.0, instance = 0, step = { index = 3, active = true } } }"
GUIDES = ("RestedXP", "Zygor", "Polestar", "Questify", "AzerothPilot", "OpenXP", "FlowUp", "Guidelime", "Dugi")


def _game(rxp=True):
    lua, ns = TZ._game(off=False)  # (Zygor loaded, a fresh character: nothing saved)
    if rxp:
        lua.execute(RXP)
    return lua, ns


def _tick(lua, ns, n=4):
    for _ in range(n):
        lua.execute("AGPS_T = AGPS_T + 0.5")
        ns.GuidePicker.Sync()
        ns.Zygor.Tick()
        ns.RestedXP.Tick()


def _on(ns):
    return [k for k in GUIDES if ns[k].On()]


def _shown_slots(ns):
    return [str(t.id) for t in ns.GPS.QuickSlots().values()]


def _slot(ns, sid):
    return next(t for t in ns.GPS.QuickSlots().values() if str(t.id) == sid)


def _click(ns, sid):
    b = _slot(ns, sid).button
    b._scripts.OnClick(b, "LeftButton")


def _tooltip(lua, ns, sid):
    lua.execute("AGPS_TIP = {} AGPS_ADD = GameTooltip.AddLine GameTooltip.AddLine = function(self, t, ...) "
                "AGPS_TIP[#AGPS_TIP + 1] = t return AGPS_ADD(self, t, ...) end")
    b = _slot(ns, sid).button
    b._scripts.OnEnter(b)
    lines = [str(v) for v in lua.globals().AGPS_TIP.values()]
    lua.execute("GameTooltip.AddLine = AGPS_ADD AGPS_TIP = nil")
    return lines


def test_two_guides_loaded_show_both_buttons_and_choosing_zygor_follows_zygor_not_restedxp():
    lua, ns = _game()
    GP = ns.GuidePicker
    assert list(GP.Loaded().values()) == ["RestedXP", "Zygor"]
    slots = _shown_slots(ns)
    assert "rxpRoute" in slots and "zygorRoute" in slots
    # (each says what a click does, in the action blue, and that it's one at a time)
    tip = _tooltip(lua, ns, "zygorRoute")
    assert "Click: follow this guide." in tip
    assert any("Only one guide is followed at a time" in t for t in tip)
    # (RestedXP on first, as the old default had it)
    _click(ns, "rxpRoute")
    _tick(lua, ns)
    assert _on(ns) == ["RestedXP"] and _slot(ns, "rxpRoute").isOn() and not _slot(ns, "zygorRoute").isOn()
    # (Zygor picked: the route follows Zygor's step, RestedXP's stop gone, only Zygor lit)
    _click(ns, "zygorRoute")
    _tick(lua, ns)
    assert _on(ns) == ["Zygor"]
    stops = list(ns.Nav.stops.values())
    assert [bool(d.zygor) for d in stops] == [True] and not any(d.rxp for d in stops)
    assert "Razor Hill" in str(stops[0].name)
    assert _slot(ns, "zygorRoute").isOn() and not _slot(ns, "rxpRoute").isOn()
    assert ns.Nav.guideWaiting != "RestedXP"
    assert "Click: stop following this guide." in _tooltip(lua, ns, "zygorRoute")
    # (the choice kept per character)
    assert ns.CharDB().guidePick == "Zygor" and GP.Get() == "Zygor"
    # (the active one clicked again: guide following off, the guides' own off state)
    _click(ns, "zygorRoute")
    assert _on(ns) == [] and GP.Get() == "off" and ns.CharDB().guidePick == "Zygor"


def test_the_choice_persists_and_the_setup_s_follow_the_guide_turns_on_the_picked_one():
    lua, ns = _game()
    ns.GuidePicker.Pick("Zygor")
    ns.GuidePicker.Pick("Zygor")  # (off again)
    assert _on(ns) == []
    ns.Setup.SetGuideFollow(True)  # (before 1.4.10: RestedXP, the first in the order, every time)
    assert _on(ns) == ["Zygor"] and ns.CharDB().rxpFollow is False
    assert ns.CharDB().guidePick == "Zygor"


def test_with_nothing_picked_the_guide_whose_window_is_shown_wins():
    lua, ns = _game()
    lua.execute("RXPFrame = CreateFrame('Frame') RXPFrame:Hide() ZygorGuidesViewerFrame = CreateFrame('Frame') "
                "ZygorGuidesViewerFrame:Show()")
    assert ns.GuidePicker.Default() == "Zygor"
    ns.Setup.SetGuideFollow(True)
    assert _on(ns) == ["Zygor"]
    # (both shown, or neither known: the old order, RestedXP first)
    lua, ns = _game()
    assert ns.GuidePicker.Default() == "RestedXP"


def test_two_guides_saved_on_keep_only_the_picked_one():
    lua, ns = _game()
    cdb = ns.CharDB()
    cdb.rxpFollow, cdb.zygorFollow, cdb.guidePick = True, True, "Zygor"
    _tick(lua, ns)
    assert _on(ns) == ["Zygor"]
    assert not any(d.rxp for d in ns.Nav.stops.values())


def test_the_options_choice_is_the_same_picker():
    lua, ns = _game()
    GP = ns.GuidePicker
    GP.Set("Zygor")
    assert _on(ns) == ["Zygor"] and GP.Get() == "Zygor"
    GP.Set("RestedXP")
    assert _on(ns) == ["RestedXP"]
    GP.Set("off")
    assert _on(ns) == [] and GP.Get() == "off"
    c = ns.Options.SettingSpec("guidePick")
    assert c is not None and str(c.page) == "Routing"
    vals = [str(o.value) for o in c.spec.options.values()]
    assert vals == ["RestedXP", "Zygor", "off"]


def test_one_guide_alone_keeps_its_one_button_and_no_switch_line():
    lua, ns = TZ._game(off=False)  # (Zygor only)
    assert list(ns.GuidePicker.Loaded().values()) == ["Zygor"]
    assert "rxpRoute" not in _shown_slots(ns) and "zygorRoute" in _shown_slots(ns)
    tip = _tooltip(lua, ns, "zygorRoute")
    assert "Click: follow this guide." in tip
    assert not any("Only one guide is followed at a time" in t for t in tip)
