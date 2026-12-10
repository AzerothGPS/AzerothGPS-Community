"""The Shopping List held for 1.4.11 (item 264, Kooki3z 2026-12-09: "Shopping List: moved ENTIRELY to 1.4.11"): Core.lua's
ns.FEATURE_SHOPPING off, none of it loads or runs: no map menu button or its flyout, no Options section or New tags, no
/agps shop or its help line, no shopping events or town check, no leaving-town reminder; the saved list and settings
left as they are. With the gate on (gameharness.start(shopping=True), as the test_shopping_*.py files run) it's all
there again."""

import pytest

SHOP_KEYS = {"shopButton", "shopBank", "shopAutoBuy", "shopSpendPct", "shopRepair", "shopReminder"}
# (what Shopping.lua's Sh.Init and ShoppingRoute.lua's Sh.Events listen for)
SHOP_EVENTS = ("BAG_UPDATE_DELAYED", "PLAYER_LEVEL_UP", "PLAYER_UPDATE_RESTING", "ZONE_CHANGED", "ZONE_CHANGED_NEW_AREA",
               "ZONE_CHANGED_INDOORS", "MERCHANT_SHOW", "MERCHANT_CLOSED")
WILDS = "{ x = 2600.0, y = 800.0, cont = 0, name = 'Tirisfal wilds' }"  # (out of Brill: test_shopping_remind.py's)


def _start(shopping):
    pytest.importorskip("lupa.lua51")
    from azerothgps.gameharness import start
    return start(shopping=shopping)


@pytest.fixture(scope="module")
def off():
    return _start(False)


@pytest.fixture(scope="module")
def on():
    return _start(True)


def _quick_ids(ns):
    return {str(t.id) for t in ns.GPS.QUICK.values()}


def _control_keys(ns):
    ns.Options.EnsureBuilt()
    return {str(c.key) for c in ns.Options.settingControls.values()}


def _registered(lua, event):
    ws = lua.eval("AGPS_WIDGETS")
    return sum(1 for i in range(1, len(ws) + 1) if ws[i]._events and ws[i]._events[event])


def _chat(lua, msg):
    lua.execute("""
      AGPS_CHAT = {}
      DEFAULT_CHAT_FRAME = { AddMessage = function(self, s) AGPS_CHAT[#AGPS_CHAT + 1] = s end }
    """)
    lua.eval("SlashCmdList.AZEROTHGPS")(msg)
    c = lua.eval("AGPS_CHAT")
    return [str(c[i]) for i in range(1, len(c) + 1)]


def test_the_gate_is_off_for_1_4_10_and_nothing_loads(off):
    lua, ns = off
    assert ns.FEATURE_SHOPPING is False
    assert ns.Shopping is None


def test_no_map_menu_button_and_no_flyout(off, on):
    lua, ns = off
    assert "shopList" not in _quick_ids(ns)
    assert ns.GPS.MENU_FLYOUTS.shopList is None
    # (on: both there, as before)
    assert "shopList" in _quick_ids(on[1])
    assert on[1].GPS.MENU_FLYOUTS.shopList is not None


def test_no_options_section_rows_or_new_tags(off, on):
    lua, ns = off
    O = ns.Options
    keys = _control_keys(ns)
    assert not (SHOP_KEYS & keys)
    assert not O.HasSection("Routing", "Shopping list")
    assert not (SHOP_KEYS & {str(k) for k in O.NEW_TAGS.keys()})
    # (every tag left has its control: no tag for a setting that isn't shown, test_new_tags.py's first check)
    for k in O.NEW_TAGS.keys():
        k = str(k)
        if not k.startswith("bind:"):
            assert k in keys, k
    # (off, the options are the same as on but for the Shopping list's: nothing else lost with it)
    on_keys = _control_keys(on[1])
    assert SHOP_KEYS <= on_keys
    assert keys == on_keys - SHOP_KEYS
    assert on[1].Options.HasSection("Routing", "Shopping list")
    assert {str(on[1].Options.NEW_TAGS[k]) for k in SHOP_KEYS} == {"1.4.11"}


def test_every_new_or_changed_option_has_its_tag_with_the_gate_off():
    # (test_new_tags.py's own check runs with the gate on; this one as 1.4.10 ships)
    import json
    import pathlib

    from azerothgps import optionspec
    snap = json.loads((pathlib.Path(__file__).parent / "data" / "options_release.json").read_text(encoding="utf-8"))
    lua, ns = _start(False)
    O = ns.Options
    now = optionspec.specs(lua, ns)
    was = snap["options"]
    for key in SHOP_KEYS:
        assert not now[key].get("control"), key
    missing = []
    for key, spec in sorted(now.items()):
        if not spec.get("control") or key == "volunteerRole":
            continue
        old = was.get(key)
        if old and old.get("control") and optionspec.compared(old) == optionspec.compared(spec):
            continue
        tag = O.NEW_TAGS[key]
        if not (isinstance(tag, str) and O.VersionAtLeast(tag, snap["next"])):
            missing.append(key)
    assert not missing


def test_no_slash_command_or_help_line(off, on):
    lua, ns = off
    said = _chat(lua, "shop")
    # (an unknown word: the help, without /agps shop in it)
    assert any("/agps whatsnew" in s for s in said)
    assert not any("/agps shop" in s for s in said)
    assert not any("/agps shop" in s for s in _chat(lua, "help"))
    lua2, ns2 = on
    assert any("/agps shop" in s for s in _chat(lua2, "help"))


def test_no_shopping_events_or_town_check(off, on):
    lua, ns = off
    lua2, ns2 = on
    assert ns2.Shopping.frame is not None
    for ev in SHOP_EVENTS:
        # (on, the Shopping List's own frame is one more listening; off, it isn't made)
        assert ns2.Shopping.frame._events[ev], ev
        assert _registered(lua, ev) == _registered(lua2, ev) - 1, ev
    # (the events fired off: nothing breaks, nothing of the list's runs)
    for ev in SHOP_EVENTS:
        lua.eval("AGPS_FIRE")(ev)
    assert ns.Shopping is None


def test_no_leaving_town_reminder_and_no_vendor_stops(off):
    lua, ns = off
    G, N = ns.GPS, ns.Nav
    N.SetStops(lua.eval("{ %s }" % WILDS))
    try:
        panel = G.navText.GetParent(G.navText)
        G.LayoutGroupRows(panel, G.navText, True)
        assert not [r for r in (G.groupRows or {}).values() if r._shown]
        assert not any(d.shop for d in N.stops.values())
    finally:
        N.Clear()


def test_saved_list_and_settings_left_as_they_are(off):
    lua, ns = off
    c = ns.CharDB()
    c.shopList = lua.eval("{ { item = 159, want = 20 } }")
    st = ns.settings.gps
    st.shopButton, st.shopAutoBuy = False, True
    for ev in SHOP_EVENTS:
        lua.eval("AGPS_FIRE")(ev)
    c = ns.CharDB()
    assert c.shopList is not None and c.shopList[1].item == 159 and c.shopList[1].want == 20
    assert st.shopButton is False and st.shopAutoBuy is True
    # (the settings' defaults kept too: a saved value read the same when the gate's back on in 1.4.11)
    assert SHOP_KEYS <= {str(k) for k in ns.DEFAULTS.gps.keys()}
