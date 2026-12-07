"""AzerothGPS's own errors kept across sessions (ns.KeepError, ns.db.errors) and the memory and CPU line in Report a
Problem's text (ns.ResourceLine, Volunteers' V.Capture). 1.4.10, Track B item 5."""
import pytest


@pytest.fixture()
def game():
    from azerothgps.gameharness import start
    lua, ns = start()
    ns.db.errors = lua.eval("{}")
    yield lua, ns


def _errors(lua, ns):
    return [ns.db.errors[i] for i in range(1, int(lua.eval("#AGPS_NS.db.errors")) + 1)]


def test_the_same_error_is_one_entry_counted_with_first_and_last_time(game):
    lua, ns = game
    lua.execute("time = function() return AGPS_WALL end AGPS_WALL = 1000")
    ns.KeepError("tick", "Interface/AddOns/AzerothGPS/Nav.lua:120: attempt to index nil (number 5) table: 0x1a2b")
    lua.execute("AGPS_WALL = 2000")
    ns.KeepError("tick", "Interface/AddOns/AzerothGPS/Nav.lua:120: attempt to index nil (number 9) table: 0x77ff")
    ns.KeepError("tick", "Interface/AddOns/AzerothGPS/Nav.lua:121: attempt to index nil (number 9) table: 0x77ff")
    es = _errors(lua, ns)
    assert len(es) == 2  # (another line is another place: its own kind)
    first = next(e for e in es if ":120:" in str(e.err))
    assert first.n == 2 and first.first == 1000 and first.time == 2000
    assert "number 9" in str(first.err)  # (the newest's message)
    assert str(first.version) == str(ns.VERSION)
    assert str(first.sig) == str(ns.ErrorSig("tick", "C:/Game/Interface/AddOns/AzerothGPS/Nav.lua:120: attempt to index nil (number 1) table: 0x0"))
    # (the newest kind last: a repeat moves to the end)
    ns.KeepError("tick", "Interface/AddOns/AzerothGPS/Nav.lua:120: attempt to index nil (number 1) table: 0x1")
    assert ":120:" in str(_errors(lua, ns)[-1].err) and _errors(lua, ns)[-1].n == 3


def test_only_the_last_kinds_are_kept(game):
    lua, ns = game
    for i in range(ns.ERRORS_MAX + 7):
        ns.KeepError(f"part{i}", "boom")
    es = _errors(lua, ns)
    assert len(es) == ns.ERRORS_MAX
    assert str(es[0].what) == "part7" and str(es[-1].what) == f"part{ns.ERRORS_MAX + 6}"


def test_old_entries_without_a_signature_still_group(game):
    # (1.4.9's list: plain entries, no sig or count)
    lua, ns = game
    ns.db.errors = lua.eval("{ { what = 'tick', err = 'x.lua:3: bad 1', time = 5 } }")
    ns.KeepError("tick", "x.lua:3: bad 2")
    es = _errors(lua, ns)
    assert len(es) == 1 and es[0].n == 2 and es[0].first == 5


def test_map_errors_go_to_the_store(game):
    lua, ns = game
    ns.GPS.LogError("wall outline", "GPSFrame.lua:10: oops 1")
    ns.GPS.LogError("wall outline", "GPSFrame.lua:10: oops 2")
    es = _errors(lua, ns)
    assert len(es) == 1 and es[0].n == 2 and str(es[0].what) == "wall outline"


def test_a_timed_handlers_error_is_kept_and_still_raised(game):
    # (our own script handlers, ns.Timed: kept, then raised again unchanged for the game's error window)
    lua, ns = game
    f = lua.eval("AGPS_NS.Timed('test handler', function(a) if a == 1 then error('handler broke', 0) end end)")
    f(2)
    assert len(_errors(lua, ns)) == 0
    with pytest.raises(Exception) as ex:
        f(1)
    assert "handler broke" in str(ex.value)
    es = _errors(lua, ns)
    assert len(es) == 1 and str(es[0].what) == "script: test handler" and "handler broke" in str(es[0].err)
    # (one kept inside an outer handler too: counted once)
    outer = lua.eval("function(inner) return AGPS_NS.Timed('outer handler', function() inner(1) end) end")(f)
    with pytest.raises(Exception):
        outer()
    es = _errors(lua, ns)
    assert len(es) == 1 and es[0].n == 2


def _serialize(lua, value, depth=0):
    t = lua.eval("type")(value)
    if t == "table":
        parts = []
        for k, v in value.items():
            key = f"[{k}]" if isinstance(k, (int, float)) else f"[{_q(str(k))}]"
            parts.append(f"{key} = {_serialize(lua, v, depth + 1)}")
        return "{ " + ", ".join(parts) + " }"
    if t == "string":
        return _q(str(value))
    if t == "boolean":
        return "true" if value else "false"
    return repr(value)


def _q(s):
    return '"' + s.replace("\\", "\\\\").replace('"', '\\"').replace("\n", "\\n") + '"'


def test_the_errors_come_back_after_a_reload():
    from azerothgps.gameharness import start
    lua, ns = start()
    ns.db.errors = lua.eval("{}")
    ns.KeepError("tick", "Nav.lua:5: first session")
    ns.KeepError("tick", "Nav.lua:5: first session")
    saved = "AzerothGPSDB = { errors = " + _serialize(lua, ns.db.errors) + " }"
    lua2, ns2 = start(saved=saved)
    es = _errors(lua2, ns2)
    e = next(e for e in es if "first session" in str(e.err))
    assert e.n == 2
    ns2.KeepError("tick", "Nav.lua:5: first session")
    assert next(e for e in _errors(lua2, ns2) if "first session" in str(e.err)).n == 3


def test_the_report_has_the_errors_and_the_memory_and_cpu_line(game):
    lua, ns = game
    V = ns.Volunteers
    lua.execute("""
      UpdateAddOnMemoryUsage = function() AGPS_MEM_UPDATED = true end
      GetAddOnMemoryUsage = function(name) if name == "AzerothGPS" then return 42 * 1024 end return 0 end
      GetCVar = function(k) if k == "scriptProfile" then return "0" end return nil end
      C_AddOnProfiler = nil
    """)
    ns.KeepError("tick", "Nav.lua:7: kept for the report")
    ns.KeepError("tick", "Nav.lua:7: kept for the report")
    text = str(V.Capture())
    assert "resources: memory 42.0 MB, CPU profiling off" in text
    assert lua.eval("AGPS_MEM_UPDATED") is True
    line = next(s for s in text.splitlines() if "kept for the report" in s)
    assert "n=2" in line and "version=" in line and "what=tick" in line
    # (near the top: never cut with the rest)
    assert text.splitlines().index(next(s for s in text.splitlines() if s.startswith("resources: "))) == 2


def test_the_cpu_line_with_profiling_on(game):
    lua, ns = game
    lua.execute("""
      GetAddOnMemoryUsage = function() return 2048 end
      GetCVar = function(k) if k == "scriptProfile" then return "1" end return nil end
      UpdateAddOnCPUUsage = function() end
      GetAddOnCPUUsage = function() return 1500 end
      C_AddOnProfiler = nil
    """)
    line = str(ns.ResourceLine())
    assert line.startswith("memory 2.0 MB, CPU 1500 ms since the UI loaded")
    # (the client's own profiler, where it has one, first)
    lua.execute("""
      Enum = Enum or {}
      Enum.AddOnProfilerMetric = { RecentAverageTime = 1, PeakTime = 2 }
      C_AddOnProfiler = { IsEnabled = function() return true end,
        GetAddOnMetric = function(name, m) if m == 1 then return 0.42 end return 7.5 end }
    """)
    assert "CPU 0.42 ms a frame (recent), peak 7.5 ms" in str(ns.ResourceLine())
    # (no memory function at all: said, nothing fails)
    lua.execute("GetAddOnMemoryUsage = nil UpdateAddOnMemoryUsage = nil C_AddOnProfiler = nil GetCVar = nil")
    assert str(ns.ResourceLine()) == "memory ?, CPU profiling off"
