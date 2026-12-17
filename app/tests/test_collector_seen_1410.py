"""The Collector app's last upload (1.4.10, item 267; Kooki3z 2026-12-09: the upload reminder nagged him though the
Collector app had sent everything, as the addon couldn't see the app's uploads). The app writes CollectorSeen.lua
(AzerothGPS_CollectorApp = { lastUpload, through, store }) after each upload; shipped as an empty stub in the toc. The
reminder isn't due within 3 days of an upload; the sweep drops records the app uploaded (last seen by `through`,
unchanged since login), never one it didn't; install-addon never writes over the app's copy. Synthetic records only."""

from pathlib import Path
from types import SimpleNamespace

import pytest

from azerothgps import cli
from azerothgps.paths import ADDON_DIR, REPO

pytest.importorskip("lupa.lua51")

DAY = 86400
NOW = 1765000000
FOREVER = 231000  # (WoW Forever's own NPC ids: nobody's data has them)
SID = "abc123def"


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
      AzerothGPS_Collected = nil
      AzerothGPS_CollectorApp = {{}}
    """)
    ns.inCombat = False
    ns.settings.gps.volunteerRole = "collector"
    yield lua, ns
    ns.settings.gps.volunteerRole = "none"
    lua.execute("AzerothGPS_CollectorApp = {}; AzerothGPS_Collected = nil")
    ns.Volunteers.MarkUploaded()


def _store(lua, rows, sid=SID):
    """A store of NPC records {key: (first days ago, last days ago, n)}, as at login: the app's word read, the
    reminder's snapshot taken."""
    body = ", ".join(
        f'["{k}"] = {{ t = "n", id = {FOREVER + i}, cont = 0, x = {i * 100}, y = 0, prec = 28, '
        f'first = {NOW - int(f * DAY)}, last = {NOW - int(la * DAY)}, n = {n} }}'
        for i, (k, (f, la, n)) in enumerate(rows.items()))
    s = f'"{sid}"' if sid else "nil"
    lua.execute(f"""AzerothGPS_Collected = {{ v = 1, sid = {s}, records = {{ {body} }} }}
      AGPS_NS.Volunteers.MarkUploaded({NOW})
      AGPS_NS.CollectorReminder.atLoad = AGPS_NS.CollectorReminder.Snapshot()""")


def _app(lua, last_days=None, through_days=None, store=SID, raw=None):
    if raw is not None:
        lua.execute(f"AzerothGPS_CollectorApp = {raw}")
        return
    f = []
    if last_days is not None:
        f.append(f"lastUpload = {NOW - int(last_days * DAY)}")
    if through_days is not None:
        f.append(f"through = {NOW - int(through_days * DAY)}")
    if store:
        f.append(f'store = "{store}"')
    lua.execute(f"AzerothGPS_CollectorApp = {{ {', '.join(f)} }}")


def _keys(lua):
    t = lua.eval("AzerothGPS_Collected.records")
    return sorted(t.keys())


def _sweep(V, now=NOW):
    V.SweepReset()
    for _ in range(200):
        V.SweepStep(now)


def test_the_stub_ships_empty_in_the_toc_before_its_readers():
    toc = [ln.strip() for ln in (ADDON_DIR / "AzerothGPS.toc").read_text(encoding="utf-8").splitlines()]
    assert "CollectorSeen.lua" in toc
    i = toc.index("CollectorSeen.lua")
    assert i < toc.index("Volunteers.lua") < toc.index("VolunteersReminder.lua")
    src = (ADDON_DIR / "CollectorSeen.lua").read_text(encoding="utf-8")
    assert "lastUpload =" not in src.split("\n")[-2]  # (the shipped stub isn't one the app wrote)
    assert not cli.app_wrote_collector_seen(ADDON_DIR / "CollectorSeen.lua")
    # (it's in AzerothGPS only, never a world grid region folder)
    assert not list(ADDON_DIR.parent.glob("AzerothGPS_WG*/CollectorSeen.lua"))


def test_the_stub_loads_empty_and_keeps_the_apps_values():
    from lupa.lua51 import LuaRuntime
    lua = LuaRuntime(unpack_returned_tuples=True)
    code = (ADDON_DIR / "CollectorSeen.lua").read_text(encoding="utf-8")
    lua.execute(code)
    t = lua.eval("AzerothGPS_CollectorApp")
    assert t is not None and len(list(t.keys())) == 0
    lua.execute("AzerothGPS_CollectorApp = { lastUpload = 5 }")
    lua.execute(code)
    assert lua.eval("AzerothGPS_CollectorApp.lastUpload") == 5


def test_the_harness_loads_the_stub(game):
    from azerothgps.gameharness import start
    lua, ns = start()
    assert lua.eval("type(AzerothGPS_CollectorApp)") == "table"
    assert ns.Volunteers.AppSeen() is None  # (the stub: nothing)


def test_the_release_zip_takes_the_stub():
    # release.yml zips addon/AzerothGPS whole (leaving out dot files) and checks every toc file is in it
    yml = REPO / ".github" / "workflows" / "release.yml"
    if not yml.is_file():
        pytest.skip("no release workflow in this repo")
    assert 'AzerothGPS $(ls -d AzerothGPS_WG* 2>/dev/null) -x \'*/.*\'' in yml.read_text(encoding="utf-8")
    import subprocess
    assert (ADDON_DIR / "CollectorSeen.lua").is_file()
    ignored = subprocess.run(["git", "check-ignore", "-q", "addon/AzerothGPS/CollectorSeen.lua"], cwd=REPO)
    assert ignored.returncode == 1  # (not git-ignored: committed, so the release has it)


def test_no_reminder_with_a_fresh_upload(game):
    lua, ns = game
    R = ns.CollectorReminder
    _app(lua, last_days=1, through_days=1.5)
    _store(lua, {"old": (10, 10, 1), "new": (0.5, 0.5, 1)})
    assert not R.Due(R.atLoad, NOW)
    # (the store as the app uploaded it isn't counted: only the one record since)
    assert R.atLoad.n == 1


def test_a_reminder_with_a_stale_upload(game):
    lua, ns = game
    R = ns.CollectorReminder
    _app(lua, last_days=4, through_days=12)
    _store(lua, {"old": (10, 10, 1), "new": (0.5, 0.5, 1)})
    assert R.Due(R.atLoad, NOW)
    # and with none at all (the stub): as before
    _app(lua, raw="{}")
    _store(lua, {"old": (10, 10, 1)})
    assert R.Due(R.atLoad, NOW)


@pytest.mark.parametrize("raw", [
    '{ lastUpload = "soon" }', "{ lastUpload = -5 }", "{ lastUpload = 0/0 }", "{ lastUpload = math.huge }",
    f"{{ lastUpload = {NOW + 2 * DAY} }}",  # (the future: a wrong clock)
    f'{{ lastUpload = {NOW - DAY}, store = "someone-else" }}',  # (another account's upload)
    '"garbage"', "nil",
])
def test_garbage_is_ignored(game, raw):
    lua, ns = game
    R = ns.CollectorReminder
    _app(lua, raw=raw)
    _store(lua, {"old": (10, 10, 1)})
    assert R.Due(R.atLoad, NOW)
    assert ns.Volunteers.AppSeen(NOW) is None


def test_a_store_from_before_its_sid_takes_only_the_reminder(game):
    lua, ns = game
    R, V = ns.CollectorReminder, ns.Volunteers
    _app(lua, last_days=1, through_days=1)
    _store(lua, {"old": (10, 10, 1)}, sid=None)
    assert not R.Due(R.atLoad, NOW)  # (an upload's lastUpload)
    _sweep(V)
    assert _keys(lua) == ["old"]  # (but nothing dropped: whose store the app read isn't known)


def test_the_sweep_drops_what_the_app_uploaded(game):
    lua, ns = game
    V = ns.Volunteers
    _app(lua, last_days=1, through_days=2)
    _store(lua, {"up": (10, 3, 4), "edge": (2, 2, 1), "after": (3, 1.5, 2), "new": (0.2, 0.2, 1)})
    _sweep(V)
    assert _keys(lua) == ["after", "new"]


def test_the_sweep_keeps_anything_changed_or_added_since_login(game):
    lua, ns = game
    V = ns.Volunteers
    _app(lua, last_days=1, through_days=2)
    _store(lua, {"up": (10, 3, 4), "seen-again": (10, 3, 1)})
    # seen again this session: its count up (and its last time), not uploaded like that yet
    lua.execute(f"AzerothGPS_Collected.records['seen-again'].n = 2")
    # a Scanner's old record handed in this session: last seen before `through`, but never uploaded
    lua.execute(f"""AzerothGPS_Collected.records['handed'] = {{ t = "n", id = {FOREVER + 50}, cont = 0, x = 5, y = 5,
      prec = 28, first = {NOW - 5 * DAY}, last = {NOW - 5 * DAY}, n = 1 }}""")
    _sweep(V)
    assert _keys(lua) == ["handed", "seen-again"]


def test_another_accounts_upload_drops_nothing(game):
    lua, ns = game
    V = ns.Volunteers
    _app(lua, last_days=1, through_days=1, store="someone-else")
    _store(lua, {"up": (10, 3, 4)})
    _sweep(V)
    assert _keys(lua) == ["up"]


def test_a_store_gets_its_sid(game):
    lua, ns = game
    V = ns.Volunteers
    lua.execute("AzerothGPS_Collected = { v = 1, records = {} }")
    V.EnsureSid(lua.eval("AzerothGPS_Collected"))
    sid = lua.eval("AzerothGPS_Collected.sid")
    assert isinstance(sid, str) and len(sid) >= 8
    V.EnsureSid(lua.eval("AzerothGPS_Collected"))
    assert lua.eval("AzerothGPS_Collected.sid") == sid  # (kept)
    lua.execute("AzerothGPS_Collected = nil")
    assert isinstance(V.Store().sid, str)


def _install(tmp_path, monkeypatch, extra=None):
    monkeypatch.setattr(cli, "EXTRA_INSTALLS", extra or Path(tmp_path / "none"))
    monkeypatch.setattr("azerothgps.hpa.refresh", lambda: None)
    return cli.cmd_install_addon(SimpleNamespace(wow_path=str(tmp_path / "World of Warcraft"), flavor="_forever_",
                                                 dev=False))


def test_install_keeps_the_apps_collector_seen(tmp_path, monkeypatch):
    real = tmp_path / "World of Warcraft" / "_forever_" / "Interface" / "AddOns"
    other = tmp_path / "Other" / "beta" / "Interface" / "AddOns"
    fresh = tmp_path / "Fresh" / "beta" / "Interface" / "AddOns"
    for d in (real, other, fresh):
        d.mkdir(parents=True)
    apps = "AzerothGPS_CollectorApp = { lastUpload = 1765000000, through = 1764990000, store = \"x\" }\n"
    (real / "AzerothGPS").mkdir()
    (real / "AzerothGPS" / "CollectorSeen.lua").write_text(apps, encoding="utf-8")
    (other / "AzerothGPS").mkdir()
    (other / "AzerothGPS" / "CollectorSeen.lua").write_text("-- an old copy\n", encoding="utf-8")
    listed = tmp_path / "installs"
    listed.write_text(f"{other}\n{fresh}\n", encoding="utf-8")
    assert _install(tmp_path, monkeypatch, listed) == 0
    stub = (ADDON_DIR / "CollectorSeen.lua").read_bytes()
    assert (real / "AzerothGPS" / "CollectorSeen.lua").read_text(encoding="utf-8") == apps  # (the app's: kept)
    assert (other / "AzerothGPS" / "CollectorSeen.lua").read_bytes() == stub  # (not the app's: the stub)
    assert (fresh / "AzerothGPS" / "CollectorSeen.lua").read_bytes() == stub  # (none there: the stub)
    assert (real / "AzerothGPS" / "Volunteers.lua").is_file()  # (the rest copied as ever)


# (Kooki3z 2026-12-16: a new game account's saved file, first alphabetically, made Collector 0.1.9 read and upload
# only that account; its CollectorSeen.lua then named the new account's store, so this account's reminder came back.
# The app now uploads every account and keeps each store's upload in `stores`, by sid; the top-level fields are the
# account saved last, for addons before this one.)
def _stores(lua, mine=None, other=(0.5, 0.5)):
    """CollectorSeen.lua as the app writes it for two accounts: the top level the other one's (saved last)."""
    rows = [f'["someone-else"] = {{ lastUpload = {NOW - int(other[0] * DAY)}, through = {NOW - int(other[1] * DAY)} }}']
    if mine:
        rows.append(f'["{SID}"] = {{ lastUpload = {NOW - int(mine[0] * DAY)}, through = {NOW - int(mine[1] * DAY)} }}')
    lua.execute(f"""AzerothGPS_CollectorApp = {{ lastUpload = {NOW - int(other[0] * DAY)},
      through = {NOW - int(other[1] * DAY)}, store = "someone-else", stores = {{ {', '.join(rows)} }} }}""")


def test_this_stores_own_upload_is_read_from_stores(game):
    lua, ns = game
    R, V = ns.CollectorReminder, ns.Volunteers
    _stores(lua, mine=(1, 2))
    _store(lua, {"up": (10, 3, 4), "after": (3, 1.5, 2), "new": (0.2, 0.2, 1)})
    seen = V.AppSeen(NOW)
    assert seen is not None and seen.lastUpload == NOW - DAY and seen.through == NOW - 2 * DAY
    assert not R.Due(R.atLoad, NOW)
    _sweep(V)
    assert _keys(lua) == ["after", "new"]


def test_another_stores_entry_says_nothing_about_this_one(game):
    lua, ns = game
    R, V = ns.CollectorReminder, ns.Volunteers
    _stores(lua, mine=None)
    _store(lua, {"up": (10, 3, 4)})
    assert V.AppSeen(NOW) is None
    assert R.Due(R.atLoad, NOW)
    _sweep(V)
    assert _keys(lua) == ["up"]


def test_a_stale_own_entry_wins_over_a_fresh_top_level_of_another(game):
    lua, ns = game
    R = ns.CollectorReminder
    _stores(lua, mine=(4, 12), other=(0.1, 0.1))
    _store(lua, {"old": (10, 10, 1)})
    assert R.Due(R.atLoad, NOW)


@pytest.mark.parametrize("raw", [
    f'{{ store = "{SID}", lastUpload = {NOW - DAY}, stores = "garbage" }}',
    f'{{ store = "{SID}", lastUpload = {NOW - DAY}, stores = {{ ["{SID}"] = "garbage" }} }}',
])
def test_a_bad_stores_map_falls_back_to_the_top_level(game, raw):
    lua, ns = game
    _app(lua, raw=raw)
    _store(lua, {"old": (10, 10, 1)})
    seen = ns.Volunteers.AppSeen(NOW)
    assert seen is not None and seen.lastUpload == NOW - DAY


def test_garbage_in_this_stores_entry_is_ignored(game):
    lua, ns = game
    _app(lua, raw=f'{{ stores = {{ ["{SID}"] = {{ lastUpload = "soon", through = -5 }} }} }}')
    _store(lua, {"old": (10, 10, 1)})
    assert ns.Volunteers.AppSeen(NOW) is None


def test_install_keeps_an_app_file_with_stores(tmp_path):
    f = tmp_path / "CollectorSeen.lua"
    f.write_text("-- Written by the AzerothGPS Collector app\nAzerothGPS_CollectorApp = { lastUpload = 1765000000, "
                 'through = 1764990000, store = "x", stores = { ["x"] = { lastUpload = 1765000000 } } }\n',
                 encoding="utf-8")
    assert cli.app_wrote_collector_seen(f)
