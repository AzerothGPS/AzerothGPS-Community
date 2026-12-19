"""The options' "New" tags (1.4.3, Kooki3z 2026-11-28: "a "New" tiny text ... when new settings are added/changed and
once player mouses over it or controller highlights it it goes away"; Options.lua's O.NEW_TAGS): a small "New" after a
tagged setting's label, its section's title and its page's name in the list; hovering it or a controller's highlight
marks it seen, account-wide (ns.db.newSeen, by the release it's tagged with); a section's and a page's go with their
last; a later release on the same setting shows it again; Options > Help's Clear New Tags clears them all."""

import pytest


def _start(saved=None):
    pytest.importorskip("lupa.lua51")
    from azerothgps.gameharness import start
    return start(saved=saved, shopping=True)  # (the Shopping List held for 1.4.11 behind its gate, item 264: tested on)


def _newest(O):
    vs = [str(v) for v in O.NEW_TAGS.values()]
    return max(vs, key=lambda v: tuple(int(x) for x in v.split(".")))


def _oldest(O):
    vs = [str(v) for v in O.NEW_TAGS.values()]
    return min(vs, key=lambda v: tuple(int(x) for x in v.split(".")))


def _ready(lua, ns):
    O = ns.Options
    O.Show()
    # (the harness's own version is an old one's; running the oldest tagged release, every tag in the table shows: its
    # own and the later ones')
    O.RUNNING_VERSION = _oldest(O)
    ns.db.newSeen = None
    O.RefreshNewTags()
    return O


@pytest.fixture()
def game():
    lua, ns = _start()
    O = _ready(lua, ns)
    yield lua, ns, O
    O.RUNNING_VERSION = None


def _is(lua, a, b):
    return bool(lua.eval("rawequal")(a, b))


def _items(O):
    return {str(it.id): it for it in O.newTags["items"].values()}


def _shown(it):
    return bool(it.badge._shown)


def _section(O, it):
    return O.newTags.sections[it.section]


def _tab(O, page_id):
    b = O.newTags.tabs[O.pages[page_id].index]
    return bool(b and b._shown)


def _hover(frame):
    frame._scripts["OnEnter"](frame)
    leave = frame._scripts["OnLeave"]
    if leave:
        leave(frame)


def _control(it):
    # (the control's own frame that takes the hover: a checkbox, a slider's holder, a dropdown, the key's Set button)
    if it.frames and it.frames[1] is not None:
        return it.frames[1]
    return it.label._parent if str(it.id) != "bind:AZEROTHGPS_CENTERMAP" else it.label


def test_every_tag_is_a_real_setting_or_key_and_gets_its_badge(game):
    lua, ns, O = game
    items = _items(O)
    tags = {str(k): str(v) for k, v in O.NEW_TAGS.items()}
    assert tags, "the table is empty"
    keys = {str(c.key) for c in ns.Options.settingControls.values()}
    for tag, v in tags.items():
        assert all(p.isdigit() for p in v.split(".")) and len(v.split(".")) == 3, (tag, v)
        if tag.startswith("bind:"):
            assert ns.Options.keyBinds[tag[5:]] is not None, tag
        else:
            assert tag in keys, f"{tag}: no control with that setting"
        assert tag in items, f"{tag}: no badge made"
    # (1.4.3's: the center map, its key and textured interior maps; never Share my route with Shortest Path's addons,
    # on by default and untagged, Kooki3z 2026-11-29)
    assert {"texturedInteriors", "centerMapSize", "centerMapAlpha", "centerMapZoom", "centerMapRotate",
            "centerMapOutlines", "centerMapArt", "bind:AZEROTHGPS_CENTERMAP", "arrowStyle"} <= set(items)
    assert "shareRouteSpf" not in tags and "shareRouteSpf" not in items
    # (1.4.4's: Arrow style again, the 3D arrow its default now, Kooki3z: "make the 3d arrow default")
    assert tags["arrowStyle"] == "1.4.4"


def test_a_tagged_settings_row_its_section_and_its_page_show_new(game):
    lua, ns, O = game
    items = _items(O)
    for it in items.values():
        assert _shown(it) and str(it.badge._text) == "New", it.id
        # (after the label: anchored to its right, on the label's own frame)
        assert _is(lua, it.badge._parent, it.label._parent)
    centre = items["centerMapSize"]
    assert str(_section(O, centre).label._text) == "Center map" and _section(O, centre).badge._shown
    assert _tab(O, "Map") and _tab(O, "Routing")  # (1.4.5: Routing's guide steps ahead and order by level)
    # (no tag: no badge; a page with none, none in the list)
    assert not any(str(it.id) == "dirTextStyle" for it in O.newTags["items"].values())
    assert _tab(O, "Directions")  # (Arrow style, the 3D arrow)
    assert O.newTags.tabs[O.pages["Tools"].index] is None
    assert _tab(O, "Performance")  # (1.4.12: its presets' Ease off and the knobs)
    assert O.newTags.tabs[O.pages["General"].index] is not None  # (1.4.6: NPC data volunteer)


def test_hovering_a_setting_clears_its_new_and_its_sections_goes_with_the_last(game):
    lua, ns, O = game
    items = _items(O)
    centre = [it for it in items.values() if str(it.id).startswith(("centerMap", "bind:"))]
    sec = _section(O, centre[0])
    assert all(_is(lua, it.section, centre[0].section) for it in centre)
    for it in centre[:-1]:
        _hover(_control(it))
        assert not _shown(it) and str(ns.db.newSeen[it.id]) == str(O.NEW_TAGS[it.id])
        assert sec.badge._shown  # (others in the section still unseen)
    last = centre[-1]
    _hover(_control(last))
    assert not _shown(last) and not sec.badge._shown
    assert _tab(O, "Map")  # (Textured interior maps, also on Map, not seen yet)
    _hover(_control(items["texturedInteriors"]))
    assert _tab(O, "Map")  # (1.4.5's Show the crosshair, also on Map)
    _hover(_control(items["showCrosshair"]))
    assert _tab(O, "Map")  # (1.4.7's Map style and Show building insides, also on Map)
    _hover(_control(items["style"]))
    _hover(_control(items["noMapInsides"]))
    assert _tab(O, "Map")  # (1.4.9's Route color, For all stops and First stop's raid icon, also on Map)
    _hover(_control(items["routeColor"]))
    _hover(_control(items["firstStopMarker"]))
    _hover(_control(items["routeColorAllStops"]))
    assert _tab(O, "Map")  # (1.4.10's Show tips when the map menu opens, also on Map; item 252)
    _hover(_control(items["mapTips"]))
    assert not _tab(O, "Map")
    assert _tab(O, "Directions")
    style = next(c.control for c in O.settingControls.values() if str(c.key) == "arrowStyle")
    _hover(style[1])  # (a choice: hovering one of its radio buttons)
    assert _tab(O, "Directions")  # (1.4.7's Arrow points straight at the next stop, also on Directions)
    _hover(_control(items["arrowToStop"]))
    _hover(_control(items["arrowTilt"]))  # (1.4.7: Tilt the arrow for stairs and floors)
    assert _tab(O, "Directions")  # (1.4.9's Arrow tattoo, also on Directions)
    _hover(_control(items["arrowTattoo"]))
    assert not _tab(O, "Directions")
    assert _tab(O, "Routing")
    _hover(_control(items["questAreaShiftClick"]))  # (1.4.5, Map Layers: item 202)
    for key in ("layerCityIcons", "cityIconSize", "taxiIconSize",  # (1.4.8, Map icons: city icons, their sizes)
                "herbIconOpacity", "oreIconOpacity",  # (1.4.8, Map icons: herb and ore icon opacity)
                "farmNodeCooldown",  # (1.4.9, Map icons: Skip nodes reached recently)
                "iconStack", "farmRespawnMin", "farmLoopNodesOnly", "farmWholeLoop",
                "layerMailboxes", "iconYdMailboxes",
                "questAreaFillOpacity",  # (1.4.13, Map icons: Quest area fill opacity)
                "layerQuestTurnins"):  # (1.4.15, Map icons: Quest turn-ins (?))  # (1.4.13, Map icons: Quest area fill opacity)  # (1.4.11, item 273: Mailboxes and its slider)  # (1.4.10, item 246: Node respawn time, loop's nodes only)
        _hover(_control(items[key]))
    vr = next(c.control for c in O.settingControls.values() if str(c.key) == "volunteerRole")
    _hover(vr[1])  # (1.4.6, General)
    _hover(_control(items["useQuestieData"]))  # (1.4.6, General: Questie's NPC data)
    _hover(_control(items["collectorReminder"]))  # (1.4.9, General: Remind me to upload my collected data)
    _hover(_control(items["svFlightOffer"]))  # (1.4.6, Quick buttons: Is This Elwynn? on flights, item 218)
    _hover(_control(items["avoidNoGo"]))  # (1.4.10, Routing: Avoid my no-go areas, NoGo.lua)
    gp = next(c.control for c in O.settingControls.values() if str(c.key) == "guidePick")
    _hover(gp[1])  # (1.4.10, Routing, Leveling guides: Route follows this guide; issue #1157)
    for key in ("guideStepsAhead", "questLevelOrder"):
        c = next(c.control for c in O.settingControls.values() if str(c.key) == key)
        _hover(c[1] if key == "questLevelOrder" else _control(items[key]))
    assert _tab(O, "Routing")  # (1.4.10's Use boats, zeppelins, the tram, Permanent items only and Fly instead of a long walk, on Routing)
    for key in ("useBoats", "useZeppelins", "useTram", "teleportsPermanentOnly", "flyAllowance",
                "questAddNew", "questAddTurnins",  # (1.4.16, Routing, Quest Route: Add new quests / Add turn-ins)
                "questIncludePickups"):  # (1.4.17, Routing, Quest Route: Include quests to pick up)
        _hover(_control(items[key]))
    assert _tab(O, "Routing")  # (1.4.10's Shopping list section, last on Routing since 2026-12-08)
    _hover(_control(items["shopButton"]))
    _hover(_control(items["shopBank"]))
    _hover(_control(items["shopAutoBuy"]))
    _hover(_control(items["shopRepair"]))
    _hover(_control(items["shopReminder"]))
    spend = next(c.control for c in O.settingControls.values() if str(c.key) == "shopSpendPct")
    _hover(spend)
    assert not _tab(O, "Routing")
    assert _tab(O, "Performance")  # (1.4.12: Ease off when the frame rate drops and the knobs, Options' O.KNOBS)
    for key in ["perfAuto", "roughFirst"] + [str(k.key) for k in O.KNOBS.values()]:  # (1.4.15: Show a quick route first)
        _hover(_control(items[key]))
    assert not _tab(O, "Performance")
    assert not any(_shown(it) for it in items.values())


def test_a_sliders_bar_and_a_choice_or_dropdown_take_the_hover_too(game):
    lua, ns, O = game
    it = _items(O)["centerMapZoom"]
    holder = it.label._parent
    _hover(holder.slider)
    assert not _shown(it) and not O.IsNew("centerMapZoom")
    # (the key's Set button: its badge after the button)
    kb = _items(O)["bind:AZEROTHGPS_CENTERMAP"]
    _hover(kb.label)
    assert not _shown(kb)


def test_seen_state_is_saved_account_wide_and_read_at_login(game):
    lua, ns, O = game
    items = _items(O)
    _hover(_control(items["texturedInteriors"]))
    assert lua.eval("rawequal(AGPS_NS.db, AzerothGPSDB)")
    v = str(O.NEW_TAGS["texturedInteriors"])
    assert str(lua.eval("AzerothGPSDB.newSeen.texturedInteriors")) == v
    lua2, ns2 = _start(saved='AzerothGPSDB = { newSeen = { texturedInteriors = "%s" } }' % v)
    O2 = ns2.Options
    O2.Show()
    O2.RUNNING_VERSION = _oldest(O2)
    O2.RefreshNewTags()
    items2 = _items(O2)
    assert not _shown(items2["texturedInteriors"]) and _shown(items2["centerMapSize"])
    assert str(ns2.db.newSeen.texturedInteriors) == v


def test_a_later_release_on_the_same_setting_shows_it_again(game):
    lua, ns, O = game
    it = _items(O)["texturedInteriors"]
    old = str(O.NEW_TAGS["texturedInteriors"])
    _hover(_control(it))
    assert not _shown(it)
    try:
        major, minor, patch = (int(x) for x in old.split("."))
        O.NEW_TAGS["texturedInteriors"] = f"{major}.{minor}.{patch + 1}"
        O.RefreshNewTags()
        assert _shown(it) and _tab(O, "Map")
        _hover(_control(it))
        assert not _shown(it) and str(ns.db.newSeen.texturedInteriors) == f"{major}.{minor}.{patch + 1}"
    finally:
        O.NEW_TAGS["texturedInteriors"] = old


def test_an_older_releases_tags_never_show(game):
    lua, ns, O = game
    major, minor, patch = (int(x) for x in _newest(O).split("."))
    O.RUNNING_VERSION = f"{major}.{minor}.{patch + 1}"
    O.RefreshNewTags()
    assert not any(_shown(it) for it in _items(O).values())
    assert not any(b._shown for b in O.newTags.tabs.values())
    assert not any(s.badge._shown for s in O.newTags.sections.values())
    assert O.VersionAtLeast("1.4.10", "1.4.9") and not O.VersionAtLeast("1.4.2", "1.4.3")


def test_clear_new_tags_on_the_help_page_clears_them_all(game):
    lua, ns, O = game
    b = O.clearNewButton
    assert str(b._text) == "Clear New Tags"
    help_page = O.pages["Help"].child
    assert _is(lua, b._parent, help_page) or _is(lua, b._parent._parent, help_page)
    b._scripts["OnClick"](b)
    assert not any(_shown(it) for it in _items(O).values())
    assert not any(bb._shown for bb in O.newTags.tabs.values())
    assert not any(s.badge._shown for s in O.newTags.sections.values())
    assert all(str(ns.db.newSeen[k]) == str(v) for k, v in O.NEW_TAGS.items())


def test_a_folded_section_hides_its_rows_badges_and_the_search_shows_them(game):
    lua, ns, O = game
    it = _items(O)["centerMapRotate"]
    p = O.search.pages[O.pages["Map"].index]
    head = next(r for r in p.rows.values() if r.header and str(r.w._text) == "Center map")
    try:
        head.foldButton._scripts["OnClick"](head.foldButton)  # (folded)
        assert not it.label._parent._shown and _section(O, it).badge._shown  # (the row hidden: its badge with it)
        O.Search("turn the center map")
        assert it.label._parent._shown and _shown(it)  # (in the results: its badge too)
        O.Search("")
    finally:
        ns.db.optFold = None
        O.Search("")
        O.ApplyAllFolds()
    assert _shown(it)


# (Kooki3z, 2026-11-28: "Mouse over for the New labels don't clear them": hovering the label's text, or the tag, counts
# as the control's. Each fired through the frame's own OnEnter, the scripts as the window left them.)
@pytest.fixture()
def labelled():
    lua, ns = _start()
    O = ns.Options
    newest = _newest(O)
    O.NEW_TAGS["distanceUnits"] = newest  # (a dropdown tagged too, before the window's built)
    try:
        O = _ready(lua, ns)
        yield lua, ns, O
    finally:
        O.NEW_TAGS["distanceUnits"] = None
        O.RUNNING_VERSION = None


def _enter(frame):
    script = frame._scripts["OnEnter"]
    assert script, "no OnEnter"
    script(frame)


def _over(lua, it, region):
    hs = [h for h in it.hovers.values() if lua.eval("function(h, r) return h._pts.TOPLEFT[2] == r end")(h, region)]
    assert len(hs) == 1, "no hover area over it"
    return hs[0]


def _is_shown(lua, w):
    return bool(lua.eval("function(w) return w:IsShown() end")(w))


@pytest.mark.parametrize("key, kind", [("centerMapRotate", "checkbox"), ("centerMapZoom", "slider"),
                                       ("distanceUnits", "dropdown"), ("bind:AZEROTHGPS_CENTERMAP", "key")])
def test_hovering_just_the_label_text_clears_the_tag(labelled, key, kind):
    lua, ns, O = labelled
    it = _items(O)[key]
    text = O.keyBinds["AZEROTHGPS_CENTERMAP"].label if kind == "key" else it.label
    assert str(text._kind) == "FontString" and str(text._text)
    h = _over(lua, it, text)
    assert _is_shown(lua, it.badge) and _is_shown(lua, h)
    assert h.agpsNoPad  # (never a stop for a controller's moves)
    _enter(h)
    assert not _is_shown(lua, it.badge) and not O.IsNew(key)
    assert not any(_is_shown(lua, x) for x in it.hovers.values())  # (gone with the tag: nothing over the row)


@pytest.mark.parametrize("key", ["centerMapRotate", "distanceUnits"])
def test_hovering_the_tag_itself_clears_it(labelled, key):
    lua, ns, O = labelled
    it = _items(O)[key]
    _enter(_over(lua, it, it.badge))
    assert not _is_shown(lua, it.badge)


def test_each_controls_own_onenter_clears_it_at_once_and_keeps_its_tooltip(labelled):
    lua, ns, O = labelled
    items = _items(O)
    for key in ("centerMapRotate", "centerMapZoom", "distanceUnits", "bind:AZEROTHGPS_CENTERMAP"):
        it = items[key]
        frames = list(it.frames.values())
        assert frames and all(f.agpsNewId == key for f in frames)
        lua.execute("GameTooltip._agpsOwner = nil  GameTooltip.SetOwner = function(t, o) t._agpsOwner = o end")
        f = frames[-1] if key == "centerMapZoom" else frames[0]  # (a slider's: its bar, where its tooltip is)
        _enter(f)  # (the control's own OnEnter: its tooltip, then the tag seen)
        assert not _is_shown(lua, it.badge), key
        if key != "distanceUnits":  # (the game's dropdown's tooltip is the template's, not in the stand-in)
            assert _is(lua, lua.eval("GameTooltip._agpsOwner"), f), key


def test_the_hover_areas_never_take_a_click(labelled):
    lua, ns, O = labelled
    lua.execute("""
      AGPS_HOV = {}
      local O = AGPS_NS.Options
      for _, it in ipairs(O.newTags.items) do
        for _, h in ipairs(it.hovers) do AGPS_HOV[#AGPS_HOV + 1] = h end
      end
    """)
    hovers = lua.eval("AGPS_HOV")
    assert len(hovers) > 0
    for i in range(1, len(hovers) + 1):
        h = hovers[i]
        assert not h._scripts["OnClick"] and not h._scripts["OnMouseDown"] and not h._scripts["OnMouseUp"]


# --- every new or changed option tagged (item 196, Kooki3z 2026-12-01: "make sure any new options are getting the New
# label notification"; also options whose default, range or choices changed) ---------------------------------------------

# (changed on purpose with no tag, Kooki3z's call; key: why)
NO_TAG = {"volunteerRole": "1.4.7.1 hotfix: Neither by default again (opt-in); the page asks those who never picked"}


def test_every_new_or_changed_option_has_its_new_tag():
    import json
    import pathlib

    from azerothgps import optionspec
    snap = json.loads((pathlib.Path(__file__).parent / "data" / "options_release.json").read_text(encoding="utf-8"))
    coming = snap["next"]
    # (the shipped gates, as the snapshot was written: the Shopping List is off in 1.4.12, on its own branch with no
    # version yet; its options get their tags when it ships)
    from azerothgps.gameharness import start
    lua, ns = start(shopping=False)
    O = ns.Options
    now = optionspec.specs(lua, ns)
    was = snap["options"]
    missing = []
    for key, spec in sorted(now.items()):
        if not spec.get("control") or key in NO_TAG:
            continue
        old = was.get(key)
        if old and old.get("control") and optionspec.compared(old) == optionspec.compared(spec):
            continue
        tag = O.NEW_TAGS[key]
        if not (isinstance(tag, str) and O.VersionAtLeast(tag, coming)):
            why = "new" if not (old and old.get("control")) else "changed: %s -> %s" % (
                {k: v for k, v in optionspec.compared(old).items() if optionspec.compared(spec)[k] != v},
                {k: v for k, v in optionspec.compared(spec).items() if optionspec.compared(old)[k] != v})
            missing.append((key, why, tag))
    assert not missing, (f"options new or changed since {snap['release']} without a \"{coming}\" New tag "
                         f"(O.NEW_TAGS): {missing}")


def test_the_release_snapshot_is_the_last_release():
    # (after a release, the snapshot is written again from its tag: optionspec.py's docstring)
    import json
    import pathlib
    snap = json.loads((pathlib.Path(__file__).parent / "data" / "options_release.json").read_text(encoding="utf-8"))
    toc = (pathlib.Path(__file__).resolve().parents[2] / "addon" / "AzerothGPS" / "AzerothGPS.toc").read_text(encoding="utf-8")
    version = [ln.split(":", 1)[1].strip() for ln in toc.splitlines() if ln.startswith("## Version:")][0]
    nums = lambda v: tuple(int(x) for x in v.split("."))
    # (the addon is the snapshot's release while the coming one is being made, or the coming one once it's bumped)
    assert nums(snap["release"]) <= nums(version) <= nums(snap["next"]) or version == snap["next"], (version, snap)
