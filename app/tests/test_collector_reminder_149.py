"""The Collector's upload reminder (1.4.9; Kooki3z 2026-12-06: "add a notification for collectors that if they still have
2 weeks of data they didn't upload thats its going to be lost and provide links to the website and the collector app,
thank them again for participating", then "make it 14 days": V.KEEP_DAYS). VolunteersReminder.lua: once a real login,
out of combat, a Collector whose oldest record is half of KEEP_DAYS old is told how much they hold, when the next goes,
where to upload (Copy Link to the website and the Collector app) and thanked. Never a Scanner, Neither, an empty store,
in combat, a /reload, or after Don't Show Again. Synthetic records only."""

import pytest

pytest.importorskip("lupa.lua51")

DAY = 86400
NOW = 1765000000
LINKS = {"contribute": "https://azerothgps.com/contribute/", "collector": "https://azerothgps.com/collector/"}


@pytest.fixture()
def game():
    from azerothgps.gameharness import start
    lua, ns = start()
    lua.execute(f"""
      AGPS_COMBAT = false
      InCombatLockdown = function() return AGPS_COMBAT end
      UnitAffectingCombat = function() return AGPS_COMBAT end
      AGPS_NOW = {NOW}
      time = function() return AGPS_NOW end
      AGPS_PRINTED = {{}}
      AGPS_NS.Print = function(s) AGPS_PRINTED[#AGPS_PRINTED + 1] = s end
      AzerothGPS_Collected = nil
    """)
    ns.inCombat = False
    ns.settings.gps.volunteerRole = "none"
    yield lua, ns
    ns.settings.gps.volunteerRole = "none"


def _store(lua, ages_days, tbl="records"):
    """A store with one record per age (days before NOW), its snapshot taken as at login."""
    rows = ", ".join(
        f'["k{i}"] = {{ t = "n", id = {231000 + i}, cont = 0, x = {i * 100}, y = 0, prec = 28, '
        f'first = {NOW - int(a * DAY)}, last = {NOW}, n = 1 }}' for i, a in enumerate(ages_days))
    lua.execute(f"""AzerothGPS_Collected = {{ v = 1, {tbl} = {{ {rows} }} }}
      AGPS_NS.CollectorReminder.atLoad = AGPS_NS.CollectorReminder.Snapshot()""")


def _login(lua, ns, initial=True, reload=False):
    R = ns.CollectorReminder
    R.asked, R.shown, R.waiting, R.tries = None, None, None, None
    if R.window:
        R.window.Hide(R.window)
    lua.execute("AGPS_AFTER = {}; C_Timer = C_Timer or {}; C_Timer.After = function(s, fn) AGPS_AFTER[#AGPS_AFTER + 1] = fn end")
    R.OnEnteringWorld(initial, reload)
    for fn in list(lua.eval("AGPS_AFTER").values()):
        fn()
    return R.Shown()


def test_keep_days_is_fourteen_for_everyone():
    from azerothgps.gameharness import start
    _, ns = start()
    assert ns.Volunteers.KEEP_DAYS == 14
    assert ns.CollectorReminder.REMIND_SHARE == 0.5
    assert ns.DEFAULTS.gps.collectorReminder is True
    assert ns.DEFAULTS.gps.volunteerRole == "none"  # (nobody defaulted into volunteering)


def test_shown_for_a_collector_with_old_records(game):
    lua, ns = game
    ns.settings.gps.volunteerRole = "collector"
    _store(lua, [8, 2, 1])
    assert _login(lua, ns)
    f = ns.CollectorReminder.window
    # (ns.Window: the GPS frame with the corner logo, test_map_redraw's popup tests; Escape closes it)
    assert "AzerothGPSCollectorReminder" in [str(x) for x in lua.globals().UISpecialFrames.values()]
    assert f.top is not None and f.close is not None
    # once a login only: a /reload or a loading screen after doesn't show it again
    assert not _login(lua, ns, initial=False, reload=True)
    assert not _login(lua, ns, initial=False, reload=False)


@pytest.mark.parametrize("case", ["scanner", "none", "empty", "young", "reminders off"])
def test_not_shown(game, case):
    lua, ns = game
    ns.settings.gps.volunteerRole = {"scanner": "scanner", "none": "none"}.get(case, "collector")
    _store(lua, [] if case == "empty" else [6.9] if case == "young" else [10])
    if case == "reminders off":
        ns.settings.gps.collectorReminder = False
    assert not _login(lua, ns)
    assert ns.settings.gps.volunteerRole == {"scanner": "scanner", "none": "none"}.get(case, "collector")


def test_in_combat_it_waits_for_the_fight_to_end(game):
    lua, ns = game
    ns.settings.gps.volunteerRole = "collector"
    _store(lua, [9])
    lua.execute("AGPS_COMBAT = true")
    assert not _login(lua, ns)
    assert ns.CollectorReminder.waiting
    lua.execute("AGPS_COMBAT = false")
    ns.CollectorReminder.OnCombatEnded()
    assert ns.CollectorReminder.Shown()


def test_the_text_has_the_count_the_age_and_the_days(game):
    lua, ns = game
    ns.settings.gps.volunteerRole = "collector"
    _store(lua, [9.5, 3, 0.2])
    assert _login(lua, ns)
    lines = ns.CollectorReminder.window.lines
    assert str(lines.count) == "You're holding 3 collected records."
    assert str(lines.age) == "The oldest was first seen 9 days ago."
    assert "removed 14 days after it was first seen" in str(lines.rule)
    assert str(lines.next) == "The next records go in about 4 days."
    assert lines.full is None
    assert "Collector app send it for you" in str(lines.how)
    assert str(lines.thanks).startswith("Thank you again for collecting.")
    f = ns.CollectorReminder.window
    assert str(f.count.GetText(f.count)) == "You're holding 3 collected records."


def test_the_text_past_fourteen_days_and_one_record(game):
    lua, ns = game
    ns.settings.gps.volunteerRole = "collector"
    _store(lua, [15])
    lines = ns.CollectorReminder.Lines(ns.CollectorReminder.atLoad, NOW)
    assert str(lines.count) == "You're holding 1 collected record."
    assert str(lines.age) == "The oldest was first seen 15 days ago."
    assert "past 14 days" in str(lines.next) and "log out or reload" in str(lines.next)
    _store(lua, [13.5])
    assert str(ns.CollectorReminder.Lines(ns.CollectorReminder.atLoad, NOW).next) == \
        "The next records go in less than a day."


def test_a_full_table_says_its_oldest_are_being_replaced(game):
    lua, ns = game
    ns.settings.gps.volunteerRole = "collector"
    lua.execute("AGPS_NS.Volunteers.CAPS.links_was = AGPS_NS.Volunteers.CAPS.links; AGPS_NS.Volunteers.CAPS.links = 2")
    try:
        _store(lua, [8, 1], tbl="links")
        snap = ns.CollectorReminder.atLoad
        assert snap.full and snap.n == 2
        assert "replaced by new ones" in str(ns.CollectorReminder.Lines(snap, NOW).full)
    finally:
        lua.execute("AGPS_NS.Volunteers.CAPS.links = AGPS_NS.Volunteers.CAPS.links_was")


def test_counted_before_the_logins_sweep(game):
    """The login's snapshot is the store as saved: records past KEEP_DAYS the sweep drops in its first pass are in it."""
    lua, ns = game
    ns.settings.gps.volunteerRole = "collector"
    _store(lua, [20, 1])
    V = ns.Volunteers
    V.SweepReset()
    for _ in range(50):
        V.SweepStep(NOW)
    assert len(list(lua.eval("AzerothGPS_Collected.records").keys())) == 1  # (the 20-day one swept)
    assert ns.CollectorReminder.atLoad.n == 2
    assert _login(lua, ns)
    assert str(ns.CollectorReminder.window.lines.age) == "The oldest was first seen 20 days ago."


def test_the_links_copy(game):
    lua, ns = game
    ns.settings.gps.volunteerRole = "collector"
    _store(lua, [8])
    assert _login(lua, ns)
    f = ns.CollectorReminder.window
    for lid, url in LINKS.items():
        b = f["copy_" + lid]
        assert str(b.GetText(b)) == "Copy Link"
        b._scripts["OnClick"](b)
        win = lua.eval("AzerothGPSCopyLine")
        assert win._shown and str(win.edit.GetText(win.edit)) == url
    texts = [str(l.line._text) for l in f.links.values()]
    assert any("azerothgps.com/contribute" in t for t in texts) and any("azerothgps.com/collector" in t for t in texts)
    assert str(f.close.GetText(f.close)) == "Close" and str(f.never.GetText(f.never)) == "Don't Show Again"


def test_dont_show_again(game):
    lua, ns = game
    ns.settings.gps.volunteerRole = "collector"
    _store(lua, [8])
    assert _login(lua, ns)
    f = ns.CollectorReminder.window
    f.never._scripts["OnClick"](f.never)
    assert not ns.CollectorReminder.Shown()
    assert ns.settings.gps.collectorReminder is False
    assert "Options > General" in str(lua.eval("AGPS_PRINTED[#AGPS_PRINTED]"))
    assert not _login(lua, ns)  # (the next login)
    _store(lua, [9, 0.1])  # (new data since: still off, Options turns it back on)
    assert not _login(lua, ns)
    ns.settings.gps.collectorReminder = True
    assert _login(lua, ns)


def test_the_option_is_under_data_volunteer_and_gray_unless_a_collector(game):
    lua, ns = game
    O = ns.Options
    assert O.ShowPage("General") is True
    c = [c for c in O.settingControls.values() if c.key == "collectorReminder"]
    assert len(c) == 1 and c[0].page == "General"


def test_slash_upload(game):
    lua, ns = game
    R = ns.CollectorReminder
    _store(lua, [1])
    ns.settings.gps.volunteerRole = "scanner"
    assert not R.Slash()
    assert "Only Collectors" in str(lua.eval("AGPS_PRINTED[#AGPS_PRINTED]"))
    ns.settings.gps.volunteerRole = "collector"
    ns.settings.gps.collectorReminder = False
    assert R.Slash() and R.Shown()  # (any time, Don't Show Again or not)
    assert str(R.window.lines.age) == "The oldest was first seen a day ago."
    R.window.Hide(R.window)
    lua.execute("AzerothGPS_Collected = nil")
    assert not R.Slash()
    assert "no collected data" in str(lua.eval("AGPS_PRINTED[#AGPS_PRINTED]"))


def test_every_string_is_in_all_ten_locales():
    import re
    from pathlib import Path
    addon = Path(__file__).resolve().parents[2] / "addon" / "AzerothGPS"
    src = (addon / "VolunteersReminder.lua").read_text(encoding="utf-8")
    keys = set(re.findall(r'L\["((?:[^"\\]|\\.)*)"\]', src))
    keys |= {"Remind me to upload my collected data",
             "/agps upload              (a Collector: how much collected data you hold, and where to upload it)"}
    assert len(keys) >= 18
    for loc in ("deDE", "esES", "esMX", "frFR", "itIT", "koKR", "ptBR", "ruRU", "zhCN", "zhTW"):
        text = (addon / "Locales" / f"{loc}.lua").read_text(encoding="utf-8")
        missing = [k for k in keys if f'L["{k}"] =' not in text]
        assert not missing, (loc, missing)


def test_the_options_tooltip_points_to_the_collector_app_in_every_locale():
    """Kooki3z 2026-12-06: the option's tooltip ends by naming the Collector app, which uploads by itself."""
    from pathlib import Path
    addon = Path(__file__).resolve().parents[2] / "addon" / "AzerothGPS"
    key = ("As a Collector, once your oldest record is %d days old you're reminded at login to upload your data: "
           "records are removed %d days after they were first seen, uploaded or not. "
           "(Use the AzerothGPS Collector app for Windows to do this automatically.)")
    assert f'L["{key}"]' in (addon / "Options.lua").read_text(encoding="utf-8")
    for loc in ("deDE", "esES", "esMX", "frFR", "itIT", "koKR", "ptBR", "ruRU", "zhCN", "zhTW"):
        text = (addon / "Locales" / f"{loc}.lua").read_text(encoding="utf-8")
        line = next((ln for ln in text.splitlines() if ln.startswith(f'L["{key}"] = "')), None)
        assert line is not None, loc
        value = line.split('"] = "', 1)[1]
        assert "AzerothGPS Collector" in value and "Windows" in value and value.count("%d") == 2, loc
