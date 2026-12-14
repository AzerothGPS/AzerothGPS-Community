"""Options > Performance's presets and knobs (1.4.12, Kooki3z: "more tweakable knobs in Options > Performance, so players
on weaker PCs can choose smoothness over speed"; Options.lua's O.KNOBS, O.UsePreset): each knob sets its constant, the
presets set the right values, Balanced is exactly the code's defaults (nothing written), Custom once a knob moves, a
profile's knobs applied when it's used, saved data from before the knobs loads with nothing lost, the Ease off setting
(Scheduler.lua's S.AutoScale) slows the slices only while frames are slow, and on the slow client Smooth's worst frame
is under Fast's while Fast's route comes sooner."""

import pytest

# The 1.4.11 values of the knobs' constants (Balanced must be these; a perf lane changing one updates it here too).
OLD = {
    ("Sched", "TOTAL_MS"): 6, ("GPS", "KEEP_MS"): 1, ("GPS", "KEEP_SHARE"): 1 / 16, ("GPS", "WARM_MS"): 5,
    ("GPS", "WARM_SHARE"): 0.25, ("Router", "NODE_LINK_MS"): 12, ("Nav", "SWIM_FRAME_MS"): 2,
    ("CenterMap", "SLICE_MS"): 2, ("Layers", "AREA_BUDGET_MS"): 2, ("GPS", "EDGE_MS"): 2, ("GPS", "GLIDE_HZ"): 5,
    ("GPS", "MINIMAP_ROUTE_HZ"): 20, ("Nav", "LOOP_AHEAD"): 4, ("Nav", "TRACK_STILL_EVERY"): 2,
}
# Each knob: its constants (the first is its value), and the Smooth and Fast values.
KNOBS = {
    "perfBackgroundMs": ([("Sched", "TOTAL_MS")], 3, 9),
    "perfRouteMs": ([("GPS", "KEEP_MS"), ("GPS", "KEEP_SHARE")], 0.5, 2),
    "perfLoadMs": ([("GPS", "WARM_MS"), ("GPS", "WARM_SHARE")], 2, 8),
    "perfLinkMs": ([("Router", "NODE_LINK_MS")], 4, 16),
    "perfWaterMs": ([("Nav", "SWIM_FRAME_MS")], 1, 3),
    "perfOutlineMs": ([("CenterMap", "SLICE_MS"), ("Layers", "AREA_BUDGET_MS"), ("GPS", "EDGE_MS")], 1, 3),
    "perfGlideHz": ([("GPS", "GLIDE_HZ")], 3, 5),
    "perfMinimapHz": ([("GPS", "MINIMAP_ROUTE_HZ")], 10, 20),
    "perfStillSeconds": ([("Nav", "TRACK_STILL_EVERY")], 4, 1),  # (seconds between looks: higher is smoother)
    "perfLoopAhead": ([("Nav", "LOOP_AHEAD")], 2, 6),
}
# (the stutter lane's CityGrid.TRACK_STILL_EVERY, PR #1387, joins perfStillSeconds once it's in: checked when it is)
PERF_KEYS = ("hz", "rerouteSeconds", "stopsAhead", "gentleBackground", "arrowHz")


def _start(**kw):
    pytest.importorskip("lupa.lua51")
    from azerothgps.gameharness import start
    return start(**kw)


@pytest.fixture()
def game():
    return _start()


def _const(ns, mod, field):
    return ns[mod][field]


def test_the_knobs_are_the_ones_listed_and_balanced_is_the_old_defaults(game):
    lua, ns = game
    O, st = ns.Options, ns.settings.gps
    assert [str(k.key) for k in O.KNOBS.values()] == ["perfBackgroundMs", "perfRouteMs", "perfLoadMs", "perfLinkMs",
                                                       "perfWaterMs", "perfOutlineMs", "perfGlideHz", "perfMinimapHz",
                                                       "perfStillSeconds", "perfLoopAhead"]
    # (a fresh install: Balanced, every knob following it, nothing of the code's touched)
    assert st.perfPreset == "balanced" and st.perfAuto is False and O.PresetNow() == "balanced"
    for key in KNOBS:
        assert st[key] is False, key
    for (mod, field), v in OLD.items():
        assert _const(ns, mod, field) == v, (mod, field)
    # (and after picking another preset and Balanced again: the same values, exactly)
    O.UsePreset("smooth")
    O.UsePreset("balanced")
    for (mod, field), v in OLD.items():
        assert _const(ns, mod, field) == v, (mod, field)
    for k in PERF_KEYS:
        assert st[k] == ns.DEFAULTS.gps[k], k
    # (the slices the pump asks for, as before the knobs: 1 ms keeping a route up at 60 fps, a quarter of the frame up
    # to 5 ms for a new one; gentle 0.5 and 10% up to 2)
    G = ns.GPS
    assert G.PumpBudget(16, False) == 1 and G.PumpBudget(16, True) == 4 and G.PumpBudget(40, True) == 5
    st.gentleBackground = True
    try:
        assert G.PumpBudget(16, False) == 0.5 and G.PumpBudget(16, True) == 1.6 and G.PumpBudget(40, True) == 4 * 0.5
        assert ns.Sched.Total() == 2.5
    finally:
        st.gentleBackground = False
    assert ns.Sched.Total() == 6


def test_each_knob_sets_its_constants_and_back(game):
    lua, ns = game
    O, st = ns.Options, ns.settings.gps
    for key, (targets, smooth, fast) in KNOBS.items():
        k = O.KNOB_BY_KEY[key]
        base = k.base
        assert base == OLD[targets[0]]
        olds = [_const(ns, m, f) for m, f in targets]
        for v in (k.min, k.max, smooth, fast):
            if v == base:
                continue
            O.SetKnob(key, v)
            assert st[key] == v and O.KnobValue(key) == v
            assert _const(ns, *targets[0]) == v, (key, v)
            for (m, f), old in zip(targets[1:], olds[1:]):  # (the others scaled with it)
                assert _const(ns, m, f) == pytest.approx(old * v / base), (key, m, f)
            assert O.PresetNow() == "custom"
        O.SetKnob(key, k.max + 100)  # (kept in its range)
        assert st[key] == k.max and _const(ns, *targets[0]) == k.max
        O.SetKnob(key, False)  # (following the preset again: the constants exactly as they were)
        assert [_const(ns, m, f) for m, f in targets] == olds, key
        assert O.PresetNow() == "balanced"


def test_the_presets_set_the_right_values(game):
    lua, ns = game
    O, st = ns.Options, ns.settings.gps
    O.UsePreset("smooth")
    assert O.PresetNow() == "smooth" and st.perfPreset == "smooth"
    for k in PERF_KEYS:
        assert st[k] == O.LOW_END[k], k
    assert st.autoPauseRouting is True and O.IsLowEnd()  # (as the low-end settings did)
    for key, (targets, smooth, fast) in KNOBS.items():
        assert st[key] is False and O.KnobValue(key) == smooth, key
        assert _const(ns, *targets[0]) == smooth, key
    O.UsePreset("fast")
    assert O.PresetNow() == "fast"
    for k in PERF_KEYS:
        assert st[k] == ns.DEFAULTS.gps[k], k
    for key, (targets, smooth, fast) in KNOBS.items():
        assert O.KnobValue(key) == fast and _const(ns, *targets[0]) == fast, key
    # (lower is smoother on every knob: Smooth <= Balanced <= Fast; seconds between looks the other way round)
    for k in O.KNOBS.values():
        s, f = O.KnobPresetValue(k, "smooth"), O.KnobPresetValue(k, "fast")
        assert (s >= k.base >= f) if k.inverse else (s <= k.base <= f), k.key
    if ns.CityGrid.TRACK_STILL_EVERY is not None:
        assert ns.CityGrid.TRACK_STILL_EVERY == 1  # (Fast: the city levels' look with Nav's)
    # (a knob moved: Custom, the others still the preset's)
    O.SetKnob("perfLinkMs", 6)
    assert O.PresetNow() == "custom" and O.KnobValue("perfBackgroundMs") == 9 and ns.Router.NODE_LINK_MS == 6
    # (one of the older settings moved: Custom too)
    O.UsePreset("fast")
    st.hz = 10
    assert O.PresetNow() == "custom"
    O.UsePreset("balanced")
    assert O.PresetNow() == "balanced" and st.hz == 20 and ns.Router.NODE_LINK_MS == 12
    # (the names other code used: the Smooth preset and Balanced)
    O.UseLowEnd()
    assert O.PresetNow() == "smooth"
    O.PerfDefaults()
    assert O.PresetNow() == "balanced"


def _text_w(text, latin=6.5, wide=11.0):
    """A generous estimate of a small font's width in px (the harness's GetStringWidth is a stand-in): CJK and Hangul
    wide, the rest at a small font's widest average."""
    return sum(wide if ord(c) >= 0x1100 else latin for c in text)


def test_the_in_use_label_fits_inside_the_page_in_every_language(game):
    # (Kooki3z 2026-12-13: "In use: Balanced" beside the preset buttons ran past the page's right edge, "Balancec".
    # Now on its own line under them, the page's width, wrapping; and the buttons' row fits too)
    import re
    from pathlib import Path
    lua, ns = game
    O = ns.Options
    O.Show()
    O.Refresh()
    fs, page_w = O.presetNowText, O.PAGE_W
    pt = fs._pt  # (SetPoint("TOPLEFT", x, y): on the page's left, under the buttons, not anchored beside one)
    assert str(pt[1]) == "TOPLEFT" and isinstance(pt[2], (int, float)) and isinstance(pt[3], (int, float)), list(pt.values())
    x = float(pt[2])
    assert fs._w and x + fs._w <= page_w - 28, (x, fs._w)  # (the page's notes' own right edge: PAGE_W - 48 at indent 4)
    assert fs._wrap is True and str(fs._justify) == "LEFT"
    # (the longest it can read, in each language: "In use: " and the longest of the four names, Custom too)
    locdir = Path(__file__).resolve().parents[2] / "addon" / "AzerothGPS" / "Locales"
    keys = ["In use: %s", "Smooth", "Balanced", "Fast", "Custom"]
    langs = {"enUS": {k: k for k in keys}}
    for f in sorted(locdir.glob("*.lua")):
        src = f.read_text(encoding="utf-8")
        got = {}
        for k in keys:
            m = re.search(r'^L\["' + re.escape(k) + r'"\] = "(.*)"\s*$', src, re.M)
            if m:
                got[k] = m.group(1)
        if got:
            assert set(got) == set(keys), f.name
            langs[f.stem] = got
    assert len(langs) == 11
    for code, t in langs.items():
        longest = max((t[k] for k in ("Smooth", "Balanced", "Fast", "Custom")), key=_text_w)
        label = t["In use: %s"].replace("%s", longest)
        assert _text_w(label) <= fs._w, (code, label)
        # (and the three buttons, each grown to its text (Button), side by side with their gaps)
        row = sum(max(100, _text_w(t[k], 8.0, 14.0) + 24) for k in ("Smooth", "Balanced", "Fast")) + 2 * 6
        assert 20 + row <= page_w - 28, (code, row)


def test_the_performance_page_has_the_preset_row_and_a_slider_per_knob(game):
    lua, ns = game
    O, st = ns.Options, ns.settings.gps
    O.Show()
    O.ShowPage("Performance")
    O.Refresh()
    b = O.presetButtons
    assert {str(p) for p in b.keys()} == {"smooth", "balanced", "fast"}
    on = lambda p: bool(b[p].IsEnabled(b[p]))
    assert [str(b[p].GetText(b[p])) for p in ("smooth", "balanced", "fast")] == ["Smooth", "Balanced", "Fast"]
    assert str(O.presetNowText._text) == "In use: Balanced" and not on("balanced") and on("smooth")
    b["smooth"]._scripts["OnClick"](b["smooth"])
    assert O.PresetNow() == "smooth" and str(O.presetNowText._text) == "In use: Smooth" and not on("smooth")
    sliders = {str(c.key): c.control for c in O.settingControls.values() if str(c.key) in KNOBS}
    assert set(sliders) == set(KNOBS)
    for key, holder in sliders.items():
        k = O.KNOB_BY_KEY[key]
        assert str(holder.agpsSpec.tip).endswith("more FPS drop."), key  # (each says what it trades)
        assert holder.agpsSpec.get() == O.KnobValue(key)
    # (a slider moved: the player's own value, Custom)
    s = sliders["perfBackgroundMs"].slider
    s._scripts["OnValueChanged"](s, 4)
    assert st.perfBackgroundMs == 4 and ns.Sched.TOTAL_MS == 4 and str(O.presetNowText._text) == "In use: Custom"
    b["balanced"]._scripts["OnClick"](b["balanced"])
    assert ns.Sched.TOTAL_MS == 6 and st.perfBackgroundMs is False
    assert str(sliders["perfBackgroundMs"].valueText._text) == "6 ms"


def test_a_profiles_knobs_are_applied_when_its_used(game):
    lua, ns = game
    O = ns.Options
    assert ns.NewProfile("slow pc")
    O.UsePreset("smooth")
    assert ns.Router.NODE_LINK_MS == 4
    ns.UseProfile(None)  # (Default: Balanced)
    assert ns.Router.NODE_LINK_MS == 12 and O.PresetNow() == "balanced"
    ns.UseProfile("slow pc")
    assert ns.Router.NODE_LINK_MS == 4 and O.PresetNow() == "smooth"
    ns.UseProfile(None)


# Saved data from 1.4.11 (no knob settings): a low-end player's, with a route length and a profile.
OLD_SAVED = """AzerothGPSDB = { version = 2, settings = { gps = { hz = 10, rerouteSeconds = 6, stopsAhead = 1,
  gentleBackground = true, arrowHz = 20, autoPauseRouting = true, zoom = 800, rotate = true } },
  profiles = { ["Alt"] = { gps = { hz = 15 } } } }"""


def test_saved_data_from_before_the_knobs_loads_with_nothing_lost():
    lua, ns = _start(saved=OLD_SAVED)
    O, st = ns.Options, ns.settings.gps
    # (every old setting as it was)
    assert (st.hz, st.rerouteSeconds, st.stopsAhead, st.gentleBackground, st.arrowHz) == (10, 6, 1, True, 20)
    assert st.autoPauseRouting is True and st.zoom == 800 and st.rotate is True
    # (the new ones added at their defaults: Balanced, each knob following it; the code's constants untouched)
    assert st.perfPreset == "balanced" and st.perfAuto is False
    for key in KNOBS:
        assert st[key] is False
    for (mod, field), v in OLD.items():
        assert _const(ns, mod, field) == v
    # (the old low-end values aren't Balanced's: shown as Custom, never changed by the update)
    assert O.PresetNow() == "custom" and O.IsLowEnd()
    assert ns.UseProfile("Alt")
    assert ns.settings.gps.hz == 15 and ns.settings.gps.perfPreset == "balanced"


def test_a_knob_another_file_adds_is_wired_in_the_same_way(game):
    # (the other 1.4.12 perf lanes' constants: O.AddKnob with their module and constant)
    lua, ns = game
    O, st = ns.Options, ns.settings.gps
    mod = lua.eval("{ BUDGET = 8, BUDGET_SHARE = 0.5 }")
    k = O.AddKnob(lua.eval("""function(mod) return { key = "perfTestMs", section = "work", min = 2, max = 16, step = 2,
      smooth = 4, fast = 12, targets = { { mod, "BUDGET" }, { mod, "BUDGET_SHARE" } } } end""")(mod))
    try:
        assert k.base == 8 and O.KnobValue("perfTestMs") == 8
        O.UsePreset("smooth")
        assert mod.BUDGET == 4 and mod.BUDGET_SHARE == 0.25
        O.UsePreset("fast")
        assert mod.BUDGET == 12 and mod.BUDGET_SHARE == 0.75
        O.UsePreset("balanced")
        assert mod.BUDGET == 8 and mod.BUDGET_SHARE == 0.5
        O.SetKnob("perfTestMs", 2)
        assert mod.BUDGET == 2 and O.PresetNow() == "custom"
        # (a module that isn't loaded: no knob, nothing breaks)
        assert O.AddKnob(lua.eval("{ key = 'perfNone', targets = { { nil, 'X' } } }")) is None
    finally:
        O.UsePreset("balanced")
        for i, kk in enumerate(O.KNOBS.values(), 1):
            if str(kk.key) == "perfTestMs":
                lua.eval("table.remove")(O.KNOBS, i)
                break
        O.KNOB_BY_KEY["perfTestMs"] = None


def test_ease_off_slows_the_slices_only_while_frames_are_slow(game):
    lua, ns = game
    S, st = ns.Sched, ns.settings.gps

    def frames(ms, n=40):
        t = float(lua.eval("AGPS_T"))
        for _ in range(n):
            t += ms / 1000
            S.AutoFrame(t)
        lua.execute(f"AGPS_T = {t}")

    frames(100)
    assert S.AutoScale() == 1 and S.Total() == 6  # (off: nothing changes, slow frames or not)
    st.perfAuto = True
    try:
        frames(16)
        assert S.AutoScale() == 1 and S.Total() == 6
        frames(50)
        assert S.AutoScale() == pytest.approx(0.5, rel=0.02)
        assert S.Grant("center", 2) == pytest.approx(1, rel=0.02)  # (a job's slice halved too)
        frames(200)
        assert S.AutoScale() == S.AUTO_MIN
        assert S.Grant("center", 2) >= S.FLOOR_MS  # (slowed, never stopped)
        S.AutoFrame(float(lua.eval("AGPS_T")) + 5)  # (a loading screen: not a frame's time)
        assert S.AutoScale() == S.AUTO_MIN
        frames(16, 60)
        assert S.AutoScale() == 1  # (smooth again: full slices)
    finally:
        st.perfAuto = False


# The slow client (test_frame_budget's _VM_CLOCK: the Lua VM's instructions as the time, a client 8x slower than a dev
# PC, the same on every machine): a route from Loch Modan's hills to the bay worked out from nothing (no roads built),
# 30 frames a second. Smooth's worst frame is under Fast's, and Fast's route lands sooner (the trade each knob states).
# (Measured 2026-12-13: Smooth's worst frame 23.9 ms before Fast's route lands, Fast's 30.1; Fast's route in 104 s,
# Balanced's 166, Smooth's 334)
def _slow_client_run(preset, frames_max, stop_when_routed):
    from test_frame_budget import _VM_CLOCK, VM_HOOK, VM_PER_MS
    lua, ns = _start()
    N, R, O = ns.Nav, ns.Router, ns.Options
    lua.execute('UnitFactionGroup = function() return "Alliance", "Alliance" end; AGPS_LEVEL = 12')
    ns.CharDB().faction = "Alliance"
    lua.execute("AGPS_POS[1], AGPS_POS[2], AGPS_POS[3] = -3700.0, -900.0, 0")
    O.UsePreset(preset)
    R.Reset()
    undo = lua.eval(_VM_CLOCK)(VM_PER_MS, VM_HOOK)
    R.WARM, R.SYNC_WALKS = True, False
    lua.execute("""
      AGPS_FRAME = function(dt)
        local a = debugprofilestop()
        for _, w in ipairs(AGPS_WIDGETS) do
          local f = w._scripts.OnUpdate
          if f and w._shown then f(w, dt) end
        end
        return debugprofilestop() - a
      end""")
    frame = lua.eval("AGPS_FRAME")
    ms, routed = [], None
    try:
        N.SetStops(lua.eval("{ { x = -1650, y = -1900, cont = 0, name = 'bay' } }"), False, "red")
        fps, t = 30, float(lua.eval("AGPS_T"))
        for i in range(frames_max):
            t += 1 / fps
            lua.execute(f"AGPS_T = {t}")
            ms.append(frame(1 / fps))
            if N.route and routed is None:
                routed = i
                if stop_when_routed:
                    break
    finally:
        undo()
        R.WARM, R.SYNC_WALKS = False, True
    return ms, routed


def test_on_the_slow_client_smooth_has_a_lower_worst_frame_than_fast():
    fast, fast_at = _slow_client_run("fast", 30 * 300, True)
    assert fast_at is not None, "Fast's route never landed"
    smooth, smooth_at = _slow_client_run("smooth", fast_at + 1, False)
    # (the frames while the route is worked out, the same frames for both: up to Fast's landing)
    worst_fast, worst_smooth = max(fast[:fast_at]), max(smooth[:fast_at])
    p90 = lambda xs: sorted(xs)[int(len(xs) * 0.9)]
    print(f"Fast lands at frame {fast_at}; worst frame Smooth {worst_smooth:.1f} ms, Fast {worst_fast:.1f} ms; "
          f"90th percentile Smooth {p90(smooth[:fast_at]):.1f}, Fast {p90(fast[:fast_at]):.1f}")
    assert worst_smooth < worst_fast
    assert p90(smooth[:fast_at]) < p90(fast[:fast_at])
    assert smooth_at is None  # (and the trade: Smooth's route not in yet when Fast's landed)
