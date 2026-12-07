"""The data volunteers' store swept (1.4.7; Kooki3z 2026-12-04: "if the data they have isn't shipped by a collector in a
week or its not in the search DB by then maybe we drop it", so AzerothGPS_Collected doesn't fill up over days and
weeks). A record goes when (a) it's now known (a regular-game NPC we don't ship, or a shipped NPC about its own spots,
an addon update having shipped it), (b) a Collector took it (`sent`), or (c) it was first seen V.KEEP_DAYS ago. A
Collector's records (the desktop app's to upload) follow (a) and (c) only. A slice a tick, never the whole store in one
frame. Nothing outside AzerothGPS_Collected is touched. Synthetic records only."""

import pytest

from test_volunteers_places_146 import _on, game  # noqa: F401 (the fixture)

pytest.importorskip("lupa.lua51")

NOW = 1765000000
DAY = 86400
RABBIT = 721  # (a regular-game NPC we don't ship)
FOREVER = 231000  # (WoW Forever's own: nobody's data has it)
BEAR = (1778, 0, 211.0, 1598.0)  # (Ferocious Grizzled Bear, shipped: wanders 10 yd)


def _put(lua, tbl, key, **f):
    fields = ", ".join(f"{k} = {v!r}" if not isinstance(v, str) else f'{k} = "{v}"' for k, v in f.items())
    lua.execute(f"""local t = AzerothGPS_Collected or {{ v = 1, records = {{}} }}
      AzerothGPS_Collected = t
      t["{tbl}"] = t["{tbl}"] or {{}}
      t["{tbl}"]["{key}"] = {{ {fields} }}""")


def _npc(lua, key, id, x, y, first, **more):
    _put(lua, "records", key, t="n", id=id, name="Somebody", cont=0, x=x, y=y, prec=28, react=4, level=5,
         first=first, last=first, n=1, **more)


def _keys(lua, tbl):
    t = lua.eval(f"AzerothGPS_Collected and AzerothGPS_Collected['{tbl}']")
    return sorted(t.keys()) if t is not None else []


def _sweep(V, now=NOW):
    V.SweepReset()
    for _ in range(1000):
        V.SweepStep(now)
    # (a pass ends; the next isn't due till SWEEP_EVERY later)


def test_each_drop_rule_for_a_scanner(game):
    lua, ns = game
    V = ns.Volunteers
    _on(ns)
    assert V.KEEP_DAYS == 14  # (1.4.9, Kooki3z 2026-12-06: "make it 14 days"; a week before)
    _npc(lua, "known", RABBIT, 100, 100, NOW - DAY)  # (a) known, not shipped
    _npc(lua, "roaming", BEAR[0], BEAR[2] + 5, BEAR[3], NOW - DAY)  # (a) shipped, about its own spot
    _npc(lua, "newspot", BEAR[0], BEAR[2] + 300, BEAR[3], NOW - DAY)  # shipped, a new spot: kept
    _npc(lua, "sent", FOREVER, 300, 300, NOW - DAY, sent=NOW - 100)  # (b) handed on
    _npc(lua, "old", FOREVER, 400, 400, NOW - 15 * DAY)  # (c) over 14 days old, never delivered
    _npc(lua, "fresh", FOREVER, 500, 500, NOW - 13 * DAY)  # kept (a week old was dropped before 1.4.9)
    _put(lua, "objects", "o-old", t="o", kind="anvil", cont=0, x=1.0, y=1.0, prec=5, first=NOW - 14 * DAY, last=NOW, n=1)
    _put(lua, "objects", "o-sent", t="o", kind="anvil", cont=0, x=2.0, y=2.0, prec=5, first=NOW, last=NOW, n=1,
         sent=NOW)
    _put(lua, "objects", "o-fresh", t="o", kind="anvil", cont=0, x=3.0, y=3.0, prec=5, first=NOW - DAY, last=NOW, n=1)
    _put(lua, "notable", "u-old", t="u", kind="rare", id=61, cont=0, prec=10, first=NOW - 20 * DAY, last=NOW, n=1)
    _put(lua, "links", "l-fresh", t="l", kind="portal", c1=0, c2=1, first=NOW - DAY, last=NOW, n=1)
    _put(lua, "flips", "f-sent", t="f", cont=0, x=5.0, y=5.0, why="r", first=NOW, last=NOW, n=1, sent=NOW)
    _sweep(V)
    assert _keys(lua, "records") == ["fresh", "newspot"]
    assert _keys(lua, "objects") == ["o-fresh"]
    assert _keys(lua, "notable") == [] and _keys(lua, "links") == ["l-fresh"] and _keys(lua, "flips") == []


def test_a_collectors_unsent_merged_records_are_kept_under_keep_days(game):
    lua, ns = game
    V = ns.Volunteers
    _on(ns, "collector")
    lua.execute('AGPS_TAGS = { "ab12cd" }')
    _npc(lua, "merged", FOREVER, 300, 300, NOW - 13 * DAY)
    lua.execute("AzerothGPS_Collected.records.merged.tags = AGPS_TAGS")
    _npc(lua, "merged-sent", FOREVER, 400, 400, NOW - DAY, sent=NOW)  # (the app's to upload: (b) isn't a Collector's)
    _npc(lua, "merged-old", FOREVER, 500, 500, NOW - 15 * DAY)
    _npc(lua, "merged-known", RABBIT, 600, 600, NOW - DAY)
    _sweep(V)
    assert _keys(lua, "records") == ["merged", "merged-sent"]


def test_the_sweep_does_a_slice_a_tick(game):
    lua, ns = game
    V = ns.Volunteers
    _on(ns)
    n = 3 * V.SWEEP_SLICE + 7
    lua.execute(f"""AzerothGPS_Collected = {{ v = 1, records = {{}} }}
      for i = 1, {n} do
        AzerothGPS_Collected.records["k" .. i] = {{ t = "n", id = {FOREVER}, cont = 0, x = i * 100, y = 0, prec = 28,
          first = {NOW - 15 * DAY}, last = {NOW}, n = 1 }}
      end""")
    V.SweepReset()
    assert V.SweepStep(NOW) == V.SWEEP_SLICE  # (one tick: a slice, never the whole store)
    assert len(_keys(lua, "records")) == n - V.SWEEP_SLICE
    # (a sighting saved between ticks doesn't break the walk)
    _npc(lua, "new", FOREVER, 99999, 0, NOW)
    assert V.SweepStep(NOW) <= V.SWEEP_SLICE
    for _ in range(10):
        assert V.SweepStep(NOW) <= V.SWEEP_SLICE
    # (one the table's rehash moved past the cursor waits for the next pass: at most a few)
    assert "new" in _keys(lua, "records") and len(_keys(lua, "records")) <= 1 + V.SWEEP_SLICE
    # the pass over, the next one isn't due till SWEEP_EVERY later
    _npc(lua, "older", FOREVER, 88888, 0, NOW - 15 * DAY)
    assert V.SweepStep(NOW + 10) == 0 and "older" in _keys(lua, "records")
    for _ in range(10):
        V.SweepStep(NOW + V.SWEEP_EVERY + 10)
    assert _keys(lua, "records") == ["new"]


def test_saved_data_outside_the_volunteer_store_is_untouched(game):
    lua, ns = game
    V = ns.Volunteers
    _on(ns)
    lua.execute(f"""AGPS_OTHER = {{ pins = {{ a = {{ first = 1, sent = 1 }} }}, paths = {{ {{ first = 1 }} }} }}
      AzerothGPS_Paths = AGPS_OTHER
      AGPS_NS.db = AGPS_NS.db or {{}}
      AGPS_NS.db.agpsSweepProbe = {{ first = 1, sent = 1, id = {RABBIT} }}""")
    _npc(lua, "old", FOREVER, 400, 400, NOW - 15 * DAY)
    lua.execute('AzerothGPS_Collected.npcs = { [721] = { title = "x" } }; AzerothGPS_Collected.reports = { { kind = "route" } }')
    _sweep(V)
    assert _keys(lua, "records") == []
    assert lua.eval("AzerothGPS_Paths.pins.a.sent") == 1 and lua.eval("#AzerothGPS_Paths.paths") == 1
    assert lua.eval("AGPS_NS.db.agpsSweepProbe.id") == RABBIT
    assert lua.eval("AzerothGPS_Collected.npcs[721].title") == "x" and lua.eval("#AzerothGPS_Collected.reports") == 1


@pytest.mark.parametrize("role", ["scanner", "collector"])
def test_an_npc_shipped_by_an_update_drops_its_records_at_the_shipped_spot(game, role):
    """Kooki3z's question: records of an NPC we didn't ship; an addon update ships it. The next sweep drops the records
    at its shipped spot, sent or not; one beyond its roam range of every shipped spot is kept, a new spot. The check
    runs against the data loaded this session (V.KnownSpots made again for new data, never a stale answer)."""
    lua, ns = game
    V = ns.Volunteers
    _on(ns, role)
    _npc(lua, "at-spot", FOREVER, 300, 300, NOW - DAY)
    # (a Collector's taken by another: sent; a Scanner's not yet, else rule (b) would drop it anyway)
    _npc(lua, "at-spot-sent", FOREVER, 320, 300, NOW - DAY, **({"sent": NOW} if role == "collector" else {}))
    _npc(lua, "far", FOREVER, 900, 900, NOW - DAY)
    assert V.KnownSpots(FOREVER) is False  # (before the update: not shipped, and that answer cached)
    _sweep(V)
    assert _keys(lua, "records") == ["at-spot", "at-spot-sent", "far"]
    # the update: Data/Npcs.lua now ships it at (300, 300)
    lua.execute(f'AGPS_NS.NpcsPacked = AGPS_NS.NpcsPacked .. "\\n{FOREVER}|Kirin Tor Guard|||||0 300 300 10\\n"')
    assert list(V.KnownSpots(FOREVER).values())[:3] == [0, 300, 300]
    _sweep(V)
    assert _keys(lua, "records") == ["far"]
