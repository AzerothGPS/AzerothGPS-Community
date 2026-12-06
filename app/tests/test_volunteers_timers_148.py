"""Boat and zeppelin timers shared between data volunteers in 1.4.8 (VolunteersTimers.lua, Taxi.lua's
T.SharedDeparture; docs/volunteers.md section 12). A departure another volunteer saw fixes a drifted timer; a single
wild value is ignored; the player's own departure wins; the sending is rate-limited and nothing goes at login. Who
sent a timer is never kept. Synthetic data only: nothing is sent anywhere."""

import pytest

pytest.importorskip("lupa.lua51")

RATCHET = ("Ratchet, The Barrens", "Booty Bay, Stranglethorn Vale")
S0 = 1764600000  # (server time of the first departure in each test)


def _start(name="Me", role="scanner"):
    from azerothgps.gameharness import start
    lua, ns = start()
    lua.execute(f"""
      AGPS_SENT = {{}}
      AGPS_NS.Import.io.send = function(prefix, msg, channel, target)
        AGPS_SENT[#AGPS_SENT + 1] = {{ prefix = prefix, msg = msg, channel = channel, target = target }}
        return 0
      end
      UnitName = function(u) if u == "player" then return "{name}" end end
      GetNormalizedRealmName = function() return "Realm" end
      GetChannelName = function() return 5 end
      C_Map = C_Map or {{}}
      C_Map.GetBestMapForUnit = function() return 1413 end
      IsInInstance = function() return false end
      InCombatLockdown = function() return false end
      UnitIsAFK = function() return false end
      AGPS_ST = {S0}
      GetServerTime = function() return AGPS_ST end
    """)
    ns.settings.gps.volunteerRole = role
    ns.Volunteers.Refresh()
    ns.Volunteers.TimerReset()
    ns.db.transports = lua.eval("{}")
    return lua, ns


@pytest.fixture()
def game():
    lua, ns = _start()
    yield lua, ns
    ns.settings.gps.volunteerRole = "none"


def _row(ns, a, b):
    return next(k for k in range(1, len(ns.Transports) + 1)
                if ns.Transports[k][9] == a and ns.Transports[k][10] == b)


def _seen(ns, i):
    t = ns.Transports[i]
    return ns.Taxi.Sightings()[f"{t[9]} | {t[10]}"]


def _hear(lua, ns, sender, i, side, at, cycle=None):
    """A "D" another volunteer sent, heard as the game hands it over; what became of it."""
    V = ns.Volunteers
    lua.execute(f"AGPS_ST = {int(at) + 30}")  # (heard a little after it left)
    msg = V.TimerMessage(V.TransportTag(i), side, at, cycle)
    lua.execute("AGPS_NS.db.rideLog = {}")
    V.OnMessage("AGPSv1", msg, "CHANNEL", sender)
    log = lua.eval("AGPS_NS.db.rideLog")
    return str(log[1]) if len(log) else None


def _next_dep(ns, i, side, now):
    _, dep, _ = ns.Taxi.TransportTimes(i, side, now)
    return dep


def _what(r):
    return r[0] if isinstance(r, tuple) else r


def _dsent(lua):
    return [m for m in _sent(lua) if m[1].startswith("D\t")]


def _sent(lua):
    out = [(str(m.channel), str(m.msg)) for m in lua.eval("AGPS_SENT").values()]
    lua.execute("AGPS_SENT = {}")
    return out


def test_a_shared_departure_fixes_a_drifted_timer(game):
    lua, ns = game
    T = ns.Taxi
    i = _row(ns, *RATCHET)
    t = ns.Transports[i]
    real = t.cycle + 1.2  # (the server's cycle, a little off the data's: 1.2 s a cycle)
    T.Departed(i, 1, S0)  # the player rode it four hours ago
    now = S0 + 4 * 3600
    truth = S0 + 41 * real  # (the server's next departure from Ratchet)
    assert abs(_next_dep(ns, i, 1, now) - (truth - now)) > 40  # drifted ~50 s
    # another volunteer saw it leave Ratchet a few minutes ago
    log = _hear(lua, ns, "Ann Rose", i, 1, S0 + 40 * real, real)
    assert "taken" in log
    s = _seen(ns, i)
    assert s.shared and s.at == pytest.approx(S0 + 40 * real, abs=1) and s.own == S0
    assert _next_dep(ns, i, 1, now) == pytest.approx(truth - now, abs=2.5)
    # one sender's cycle alone doesn't change the cycle (no match with the player's own timetable)
    assert s.cycle is None
    # a second volunteer agreeing: the cycle too, so it stays right an hour on
    log = _hear(lua, ns, "Bob Stone", i, 1, S0 + 41 * real, real)
    assert "taken" in log and "cycle" in log
    assert _seen(ns, i).cycle == pytest.approx(real, abs=0.02)
    later = S0 + 52 * real - 10
    assert _next_dep(ns, i, 1, later) == pytest.approx(10, abs=1.5)
    # the saved shape: the player's own departures kept, nothing about who sent it
    s = _seen(ns, i)
    assert s.dep1 == S0 and s.dep2 is None
    keys = {str(k) for k in s.keys()}
    assert keys <= {"side", "at", "cycle", "dep1", "dep2", "ride1", "ride2", "own", "shared"}
    assert "Ann" not in str(list(s.values())) and "Bob" not in str(list(s.values()))


def test_a_single_wild_value_is_ignored(game):
    lua, ns = game
    T = ns.Taxi
    i = _row(ns, *RATCHET)
    t = ns.Transports[i]
    T.Departed(i, 1, S0)  # the player's own, three hours old (past OWN_FRESH: shared ones may move it)
    on = S0 + 30 * t.cycle  # (on the player's timetable)
    # far off it (a third of a cycle), one sender: ignored
    assert "wild" in _hear(lua, ns, "Ann Rose", i, 1, on + t.cycle / 3)
    assert _seen(ns, i).at == S0 and not _seen(ns, i).shared
    # the same sender again doesn't agree with itself
    assert "wild" in _hear(lua, ns, "Ann Rose", i, 1, on + t.cycle + t.cycle / 3)
    # a cycle far off the data's (past CYCLE_SHARPEN) is dropped, even from a departure on time
    _hear(lua, ns, "Cat Moon", i, 1, on, t.cycle * 1.1)
    assert _seen(ns, i).cycle is None
    # in the future, or older than SHARED_MAX_AGE: dropped
    lua.execute(f"AGPS_ST = {int(on)}")
    assert _what(T.SharedDeparture(i, 1, on + 300, None, "x", on)) == "future"
    assert _what(T.SharedDeparture(i, 1, on - 7 * 3600, None, "x", on)) == "old"
    # malformed: nothing at all
    V = ns.Volunteers
    for bad in ("D", "D\tzzzzzz\t1\t1", f"D\t{V.TransportTag(i)}\t3\t1", f"D\t{V.TransportTag(i)}\t1\t!!"):
        V.OnMessage("AGPSv1", bad, "CHANNEL", "Dan Fox")
    # a second sender agreeing with the far-off one (a server restart moved the timetable): now it's taken
    assert "taken" in _hear(lua, ns, "Eve Hill", i, 1, on + 2 * t.cycle + t.cycle / 3 + 2)
    assert _seen(ns, i).shared


def test_your_own_sighting_wins(game):
    lua, ns = game
    T = ns.Taxi
    i = _row(ns, *RATCHET)
    t = ns.Transports[i]
    real = t.cycle + 0.4
    own = S0
    T.Departed(i, 1, own)
    # ten minutes on, another volunteer says it left 20 s off the player's timetable: the player's own stays
    assert "own" in _hear(lua, ns, "Ann Rose", i, 1, own + 2 * t.cycle + 20, real)
    s = _seen(ns, i)
    assert s.at == own and not s.shared and s.cycle is None
    # one older than the player's own (and past OWN_FRESH): never replaces it either
    lua.execute(f"AGPS_ST = {own + 3 * 3600}")
    assert _what(T.SharedDeparture(i, 1, own - 600, None, "x", own + 3 * 3600)) == "older"
    # one that matches the player's own timetable within PHASE_MATCH sharpens the cycle from the player's own departure
    log = _hear(lua, ns, "Bob Stone", i, 1, own + 10 * real, real)
    assert "own" in log and "cycle" in log
    assert _seen(ns, i).cycle == pytest.approx(real, abs=0.01) and _seen(ns, i).at == own
    # and the player's next own departure replaces a shared timetable
    T.SharedReset()
    _seen(ns, i).own = own - 52 * real  # (more than OWN_FRESH ago, on the timetable)
    _seen(ns, i).at = own - 52 * real
    assert "taken" in _hear(lua, ns, "Cat Moon", i, 1, own + 40 * real)
    assert _seen(ns, i).shared
    T.Departed(i, 1, own + 41 * real + 1)
    s = _seen(ns, i)
    assert not s.shared and s.own == own + 41 * real + 1 and s.at == s.own


def test_the_rate_limit_holds(game):
    lua, ns = game
    T, V = ns.Taxi, ns.Volunteers
    i = _row(ns, *RATCHET)
    t = ns.Transports[i]
    # login: saved sightings are never sent
    T.Departed(i, 1, S0 - 600)
    lua.execute("AGPS_T = AGPS_T + 1000")
    V.Tick()
    assert _dsent(lua) == []
    # a departure the player saw: once, on the volunteers' channel, tiny
    T.Departed(i, 1, S0)
    T.OnOwnDeparture(i, 1, S0)
    out = _dsent(lua)
    assert out == [("CHANNEL", V.TimerMessage(V.TransportTag(i), 1, S0))] and len(out[0][1]) < 40
    # the next one within TIMER_GAP waits; a later one replaces it; it goes once the gap is up, once
    T.OnOwnDeparture(i, 2, S0 + int(t.ride1 + t.wait2))
    lua.execute("AGPS_T = AGPS_T + 5")
    T.OnOwnDeparture(i, 1, S0 + 351)
    V.Tick()
    assert _dsent(lua) == []
    lua.execute(f"AGPS_T = AGPS_T + {V.TIMER_GAP}")
    V.Tick()
    V.Tick()
    assert _dsent(lua) == [("CHANNEL", V.TimerMessage(V.TransportTag(i), 1, S0 + 351))]
    # the same departure again, later: never twice
    lua.execute("AGPS_T = AGPS_T + 1000")
    T.OnOwnDeparture(i, 1, S0 + 351)
    V.Tick()
    assert _dsent(lua) == []
    # in combat: it waits
    lua.execute("InCombatLockdown = function() return true end AGPS_T = AGPS_T + 1000")
    T.OnOwnDeparture(i, 2, S0 + 2000)
    V.Tick()
    assert _dsent(lua) == []
    lua.execute("InCombatLockdown = function() return false end")
    V.Tick()
    assert len(_dsent(lua)) == 1
    # heard: at most TIMER_PER_SENDER_HOUR from one sender
    lua.execute("""
      AGPS_TOOK = 0
      local took = AGPS_NS.Taxi.SharedDeparture
      AGPS_NS.Taxi.SharedDeparture = function(...) AGPS_TOOK = AGPS_TOOK + 1 return took(...) end
    """)
    for k in range(V.TIMER_PER_SENDER_HOUR + 5):
        V.OnMessage("AGPSv1", V.TimerMessage(V.TransportTag(i), 1, S0 + k), "CHANNEL", "Spam Mer")
    assert lua.eval("AGPS_TOOK") == V.TIMER_PER_SENDER_HOUR
    V.OnMessage("AGPSv1", V.TimerMessage(V.TransportTag(i), 1, S0), "CHANNEL", "Ann Rose")  # (another: heard)
    assert lua.eval("AGPS_TOOK") == V.TIMER_PER_SENDER_HOUR + 1
    # not a volunteer: nothing sent, nothing heard
    ns.settings.gps.volunteerRole = "none"
    V.Refresh()
    V.TimerReset()
    lua.execute("AGPS_T = AGPS_T + 1000 AGPS_TOOK = 0")
    T.OnOwnDeparture(i, 1, S0 + 5000)
    V.Tick()
    assert _dsent(lua) == []
    V.OnMessage("AGPSv1", V.TimerMessage(V.TransportTag(i), 1, S0 + 5000), "CHANNEL", "Ann Rose")
    assert lua.eval("AGPS_TOOK") == 0
