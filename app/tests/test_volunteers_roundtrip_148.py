"""Data volunteers end to end (1.4.8, Kooki3z 2026-12-05, the volunteer-data audit's P7): a Scanner opens a vendor's
window; its sighting, NPC info and stock are handed to a Collector in game; the Collector app packs the Collector's
saved data and uploads it; the website's function checks it and stores it; the dashboard loads it and the daily
review ships the NPC with its title, services and side, and keeps its stock for the search.

The Collector app and the website live in their own repositories. Each stage runs when its checkout is found:
AGPS_COLLECTOR_DIR and AGPS_WEBSITE_DIR, else AzerothGPS-Collector and AzerothGPS-Website beside this checkout. When
one is missing, its stage is stood in for by the addon's own export (the Collector app's) or by storing the upload as
it came (the website's)."""

import importlib.util
import json
import os
import sys
from pathlib import Path

import pytest

from azerothgps import npcspots
from test_volunteers_npc_info_148 import _npc, _open, _window_api
from test_volunteers_places_146 import _at, _on, game  # noqa: F401 (the fixture)
from test_volunteers_review_daily import ME, world  # noqa: F401 (the fixture)
from test_volunteers_skip_known_147 import FOREVER

pytest.importorskip("lupa.lua51")

REPO = Path(__file__).resolve().parents[2]


def _sibling(env, name):
    p = Path(os.environ.get(env) or REPO.parent / name)
    return p if p.is_dir() else None


def _collector():
    root = _sibling("AGPS_COLLECTOR_DIR", "AzerothGPS-Collector")
    if not root or not (root / "collector" / "collect.py").exists():
        return None
    sys.path.insert(0, str(root))
    try:
        from collector import collect
        from collector import luaparse  # noqa: F401 (the app's own reader is what made `collected`)
    finally:
        sys.path.remove(str(root))
    return collect if hasattr(collect, "HEADER3") else None  # (an older checkout: no 1.4.8 records)


def _website():
    root = _sibling("AGPS_WEBSITE_DIR", "AzerothGPS-Website")
    path = root / "lambda" / "report.py" if root else None
    if not path or not path.exists():
        return None
    spec = importlib.util.spec_from_file_location("agps_site_report_148", path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod if hasattr(mod, "COLLECT_HEADER3") else None


def _py(v):
    """A Lua table as the Collector app's reader gives it: a list for 1..n, else a dict."""
    if hasattr(v, "keys") and hasattr(v, "values"):
        keys = list(v.keys())
        if keys and all(isinstance(k, int) for k in keys) and sorted(keys) == list(range(1, len(keys) + 1)):
            return [_py(v[k]) for k in sorted(keys)]
        return {str(k): _py(v[k]) for k in keys}
    return v


def test_a_vendor_seen_in_game_ships_with_its_info(game, world):
    lua, ns = game
    V = ns.Volunteers
    _window_api(lua, items=(117, 159, 4540))
    lua.execute("""AGPS_SENT = {}
      AGPS_NS.Import.io.send = function(prefix, msg, channel, target)
        AGPS_SENT[#AGPS_SENT + 1] = msg
        return 0
      end
      C_Timer.After = function(_, fn) fn() end
      C_Map = C_Map or {}
      C_Map.GetBestMapForUnit = function() return 1429 end""")
    # 1. a Scanner in Elwynn opens a vendor's window
    _on(ns, "scanner")
    _at(lua, -9150, 750, 0, 2000)
    _npc(lua, FOREVER, "Hesper Coilworth", title="Trade Goods", fg="Alliance")
    _open(V, "MERCHANT_SHOW")
    assert [str(r.svc) for r in [lua.eval("AzerothGPS_Collected").npcinfo[str(FOREVER)]]] == ["vr"]
    # 2. it hands them to a 1.4.8 Collector nearby
    V.OnMessage("AGPSv1", "C\t1429\t\t2", "CHANNEL", "Keeper-Realm")
    assert V.HandOff("Keeper-Realm")
    sent = [str(m) for m in lua.eval("AGPS_SENT").values()]
    assert sent and all(m.startswith("R\t") for m in sent)
    # (the Collector's side: a fresh saved table, the whispers in)
    lua.execute("AzerothGPS_Collected = nil; AGPS_SENT = {}")
    _on(ns, "collector")
    for m in sent:
        V.OnMessage("AGPSv1", m, "WHISPER", "Scout-Realm")
    collected = _py(lua.eval("AzerothGPS_Collected"))
    assert str(FOREVER) in collected["npcinfo"] and str(FOREVER) in collected["vendors"]
    assert any(r.get("fg") == "a" and r.get("pf") == "h" for r in collected["records"].values())
    # 3. the Collector app uploads the Collector's saved data
    app = _collector()
    if app:
        bodies = []
        entry = app.Sender(world["tmp"] / "collector-app").upload(
            collected, "", ME, now=100, post=lambda path, body: bodies.append(body) or {"ok": True, "id": "a" * 32})
        assert entry and entry["ok"]
        (body,) = bodies
        assert body["app"] == app.VERSION
    else:
        body = {"data": str(V.ExportText()), "install": ME, "credit": ""}
    assert body["data"].startswith("AGPSC3 ")
    # 4. the website's function checks it and stores it
    site = _website()
    if site:
        got, credit, install, reports = site.check_collect(body)
        assert got["dropped"] == 0 and got["records"]
        stored = {"meta": {"v": 1, "records": len(got["records"]), "credit": credit, "install": install,
                           "addon": got["addon"], "locale": got["locale"], "app": got["app"]},
                  "data": ";".join(got["records"]), "reports": reports}
        assert got["addon"] == str(ns.VERSION)
    else:
        stored = {"meta": {"install": ME}, "data": body["data"]}
    day = world["cache"] / "2026" / "12" / "03"
    day.mkdir(parents=True, exist_ok=True)
    (day / "rt1.json").write_text(json.dumps(stored), encoding="utf-8")
    # 5. the dashboard loads it, the review ships the NPC from its info and keeps its stock
    from azerothgps import volunteer_dashboard as VD
    (sub,) = [s for s in VD.load(world["cache"]) if s["id"] == "rt1"]
    assert sub["addon"] == str(ns.VERSION) and sub["locale"]
    assert [r["id"] for r in sub["typed"]["i"]] == [FOREVER]
    res = world["go"]()
    (d,) = [d for d in res["finds"] if d["row"]["id"] == FOREVER]
    assert d["cat"] == "ship_npc", d
    _, npcs = npcspots.parse_lua((world["addon"] / "Data" / "Npcs.lua").read_text(encoding="utf-8"))
    n = npcs[FOREVER]
    assert (n["sub"], n["svc"], n["side"]) == ("Trade Goods", "vr", "A")
    assert npcspots.load_volunteers(world["vfile"])["vendors"][str(FOREVER)] == [117, 159, 4540]
