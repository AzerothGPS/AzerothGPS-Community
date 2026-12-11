"""Data volunteers in 1.4.7 (VolunteersComm.lua, VolunteersHello.lua, VolunteersWho.lua; docs/volunteers.md section
7). A Scanner's announcement lists it heard with its role and zone; a volunteer known only from its hand-off is heard
too (its zone and role, and V.OnHeard told); the hidden channel's late join no longer loses the first announcement.
A player who isn't a volunteer sends nothing, and AzerothGPS shows nothing about other players (no icons, no hello). Collectors share with each other: their own notes and what they merged, tags kept and
unioned, each record to a Collector once and never back where it came from, so it ends; a Scanner's note goes again
only to a Collector that uploads. 1.4.6 clients read the new messages' old fields. The pipeline counts one record
through several Collectors once. Synthetic data only: nothing is sent anywhere."""

import pytest

pytest.importorskip("lupa.lua51")


REC = {"id": 31839, "cont": 0, "x": 5803.4, "y": 652.1, "z": 640.5, "prec": 28, "react": 4, "level": 60,
       "first": 1764600000, "last": 1764600100, "n": 3, "name": "Kirin Tor Guard"}
REC2 = dict(REC, id=31840, x=5900.0, first=1764600200, last=1764600300, n=1, name="Kirin Tor Mage")


def _start(name="Me", role="collector"):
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
      C_Map = C_Map or {{}}
      C_Map.GetBestMapForUnit = function() return 1420 end
      IsInInstance = function() return false end
      InCombatLockdown = function() return false end
      UnitIsAFK = function() return false end
    """)
    ns.settings.gps.volunteerRole = role
    ns.Volunteers.Refresh()
    lua.execute("AzerothGPS_Collected = nil")
    return lua, ns


@pytest.fixture()
def game():
    lua, ns = _start()
    yield lua, ns
    ns.settings.gps.volunteerRole = "none"


def _sent(lua):
    out = [(str(m.channel), str(m.target) if m.target else None, str(m.msg)) for m in lua.eval("AGPS_SENT").values()]
    lua.execute("AGPS_SENT = {}")
    return out


def _put(lua, ns, key, rec, **more):
    if key is None:  # (the key V.Merge keeps it under: NPC, continent, 20 yd cell, level)
        key = f"{rec['id']}:{rec['cont']}:{int(rec['x'] // 20)}:{int(rec['y'] // 20)}:{rec['level']}"
    ns.Volunteers.Store().records[key] = lua.table_from(dict(rec, **more))
    r = ns.Volunteers.Store().records[key]
    if "tags" in more:
        r.tags = lua.table_from(more["tags"])
    return r


def _tags(r):
    return sorted(str(t) for t in r.tags.values()) if r.tags else []


# ---- 1. who's heard ------------------------------------------------------------------------------------------------

def test_a_scanners_announcement_lists_it_heard_with_its_role_and_zone(game):
    lua, ns = game
    V = ns.Volunteers
    V.OnMessage("AGPSv1", "S\t1411", "CHANNEL", "Scan-Realm")
    h = V.heard["Scan-Realm"]
    assert str(h.role) == "scanner" and h.zone == 1411 and not h.uploads
    V.OnMessage("AGPSv1", "C\t1420\tu", "CHANNEL", "Col-Realm")
    assert str(V.heard["Col-Realm"].role) == "collector" and V.heard["Col-Realm"].uploads
    assert V.collectors["Col-Realm"].u
    V.OnMessage("AGPSv1", "C\t1420", "CHANNEL", "Col-Realm")  # (a 1.4.6 Collector, or one that doesn't upload)
    assert not V.heard["Col-Realm"].uploads and not V.collectors["Col-Realm"].u
    # (a Collector turned Scanner: no hand-offs go to it any more)
    V.OnMessage("AGPSv1", "S\t1420", "CHANNEL", "Col-Realm")
    assert V.collectors["Col-Realm"] is None and str(V.heard["Col-Realm"].role) == "scanner"


def test_a_volunteer_known_only_from_its_hand_off_gets_its_zone_and_role(game):
    lua, ns = game
    V = ns.Volunteers
    lua.execute("""
      AGPS_HEARD = {}
      AGPS_NS.Volunteers.OnHeard = function(sender, kind, zone)
        AGPS_HEARD[#AGPS_HEARD + 1] = sender .. " " .. kind .. " " .. tostring(zone)
      end
    """)
    # a 1.4.6 Scanner's hand-off: no zone, no role in it, and no announcement ever heard
    for m in V.Chunks("b1", V.Pack(lua.table_from([lua.table_from(REC)]))).values():
        V.OnMessage("AGPSv1", str(m), "WHISPER", "Kookies-Realm")
    h = V.heard["Kookies-Realm"]
    assert str(h.role) == "scanner" and h.zone == 1420 and h.records == 1  # (it whispers Collectors in its zone)
    # a 1.4.7 Collector sharing with us says its zone and role in the chunks
    for m in V.Chunks("b2", V.Pack(lua.table_from([lua.table_from(REC2)])), 1411, "c").values():
        V.OnMessage("AGPSv1", str(m), "WHISPER", "Thrallbro-Realm")
    assert str(V.heard["Thrallbro-Realm"].role) == "collector" and V.heard["Thrallbro-Realm"].zone == 1411
    # told on, for whoever listens (AzerothGPS itself does nothing with it); a 1.4.6 hello only that
    V.OnMessage("AGPSv1", "H\t1.4.6", "CHANNEL", "Oldie-Realm")
    assert list(lua.eval("AGPS_HEARD").values()) == ["Kookies-Realm S 1420", "Thrallbro-Realm C 1411",
                                                      "Oldie-Realm H 1.4.6"]
    assert V.heard["Oldie-Realm"] is None


def test_the_first_announcement_waits_for_the_channels_late_join(game):
    lua, ns = game
    V = ns.Volunteers
    lua.execute("""
      AGPS_CH, AGPS_JOINS = 0, 0
      GetChannelName = function() return AGPS_CH end
      JoinTemporaryChannel = function() AGPS_JOINS = AGPS_JOINS + 1 end
      IsInGuild = function() return true end
    """)
    ns.settings.gps.volunteerRole = "scanner"
    V.Refresh()
    lua.execute("AGPS_SENT = {} AGPS_T = AGPS_T + 1000")
    for _ in range(V.CHANNEL_WAIT):
        V.Tick()
    assert [str(m.msg) for m in lua.eval("AGPS_SENT").values()] == []
    assert lua.eval("AGPS_JOINS") >= 1
    lua.execute("AGPS_CH = 5")
    V.Tick()
    assert ("CHANNEL", "S\t1420") in [(str(m.channel), str(m.msg)) for m in lua.eval("AGPS_SENT").values()]
    # (a channel that never joins, the custom channels full: GUILD still hears it after the tries)
    lua.execute("AGPS_CH = 0 AGPS_SENT = {} AGPS_T = AGPS_T + 1000")
    for _ in range(V.CHANNEL_WAIT + 1):
        V.Tick()
    assert [(str(m.channel), str(m.msg)) for m in lua.eval("AGPS_SENT").values()] == [("GUILD", "S\t1420")]


# ---- 2. Collectors share -------------------------------------------------------------------------------------------

def test_a_collector_shares_its_own_and_merged_records_once_each_and_never_back(game):
    lua, ns = game
    V = ns.Volunteers
    own = _put(lua, ns, "own", REC)
    merged = _put(lua, ns, "merged", REC2, tags=["aaaaaa"])
    merged.to = V.AddTo(None, V.Tag("Scan-Realm"))  # (handed to us by that Scanner)
    for who in ("ColA-Realm", "ColB-Realm"):
        V.OnMessage("AGPSv1", "C\t1420", "CHANNEL", who)
    _sent(lua)
    batch = V.HandOff("ColA-Realm")
    msgs = _sent(lua)
    assert batch and msgs and all(ch == "WHISPER" and to == "ColA-Realm" for ch, to, _ in msgs)
    assert all(len(m.encode()) < 255 and m.endswith("\t1420\tc") for _, _, m in msgs)
    got = V.Unpack("".join(m.split("\t")[3] for _, _, m in msgs))
    assert len(got) == 2
    me = str(V.MyTag())
    assert _tags(own) == [me]  # (the player's own, tagged as it goes: counted once, by it)
    assert sorted(_tags(r) for r in got.values()) == [["aaaaaa"], [me]]
    V.OnMessage("AGPSv1", "A\t" + str(batch), "WHISPER", "ColB-Realm")  # (an answer from the wrong one: nothing)
    assert own.sent is None
    V.OnMessage("AGPSv1", "A\t" + str(batch), "WHISPER", "ColA-Realm")
    assert own.sent and V.HasTo(own.to, V.Tag("ColA-Realm")) and V.HasTo(merged.to, V.Tag("ColA-Realm"))
    assert V.HandOff("ColA-Realm") is None  # (never twice to the same one)
    assert V.HandOff("ColB-Realm")  # (the other one gets them too)


def test_records_spread_among_three_collectors_and_it_ends(game):
    """Three Collectors, each with its own note of the same NPC and one of its own: hand-offs run until nothing's left
    to send. Every Collector ends with every record, the shared NPC with all three tags, and it stops."""
    names = ["Ann", "Bob", "Cid"]
    worlds = {n: _start(n) for n in names}
    try:
        for i, n in enumerate(names):
            lua, ns = worlds[n]
            _put(lua, ns, None, REC)
            _put(lua, ns, None, dict(REC2, id=40000 + i, first=1764600500 + i))
            for other in names:
                if other != n:
                    ns.Volunteers.OnMessage("AGPSv1", "C\t1420", "CHANNEL", other + "-Realm")
        rounds, total = 0, 0
        while True:
            rounds += 1
            assert rounds < 50, "the hand-offs never end"
            moved = 0
            for n in names:
                lua, ns = worlds[n]
                lua.execute("AGPS_T = AGPS_T + 31")
                for to in names:
                    if to == n:
                        continue
                    if not ns.Volunteers.HandOff(to + "-Realm"):
                        continue
                    moved += 1
                    # deliver the chunks; the answer back
                    rl, rns = worlds[to]
                    for _, _, m in _sent(lua):
                        rns.Volunteers.OnMessage("AGPSv1", m, "WHISPER", n + "-Realm")
                    for _, target, m in _sent(rl):
                        assert target == n + "-Realm"
                        ns.Volunteers.OnMessage("AGPSv1", m, "WHISPER", to + "-Realm")
            total += moved
            if not moved:
                break
        assert total <= 3 * 2 * 3  # (bounded: tags only grow, each growth one more round at most)
        for n in names:
            lua, ns = worlds[n]
            recs = list(ns.Volunteers.Store().records.values())
            ids = sorted(int(r.id) for r in recs)
            assert ids == [31839, 40000, 40001, 40002], n
            shared = next(r for r in recs if int(r.id) == 31839)
            assert _tags(shared) == sorted(str(ns.Volunteers.Tag(x + "-Realm")) for x in names), n
            assert len(_tags(shared)) <= ns.Volunteers.TAGS_MAX
            assert all(ns.Volunteers.HandOff(x + "-Realm") is None for x in names if x != n)
    finally:
        for lua, ns in worlds.values():
            ns.settings.gps.volunteerRole = "none"


def test_merging_unions_tags_capped_and_a_known_report_isnt_counted_twice(game):
    lua, ns = game
    V = ns.Volunteers
    first = ["t1", "t2", "t3", "t4", "t5", "t6"]
    V.Merge(lua.table_from([lua.table_from(dict(REC, tags=lua.table_from(first)))]), "zz")
    r = next(iter(V.Store().records.values()))
    assert r.n == 3 and _tags(r) == sorted(first)
    r.to = V.AddTo(None, "abc")
    # the same reports again via another Collector: no new tag, the count not added, its sharing kept
    V.Merge(lua.table_from([lua.table_from(dict(REC, tags=lua.table_from(first[:3])))]), "zz")
    assert r.n == 3 and V.HasTo(r.to, "abc")
    # new reporters: unioned, capped at TAGS_MAX, counted, and shared again
    V.Merge(lua.table_from([lua.table_from(dict(REC, n=2, tags=lua.table_from(["t5", "t7", "t8", "t9"])))]), "zz")
    assert r.n == 5 and len(_tags(r)) == V.TAGS_MAX and "t7" in _tags(r) and r.to is None
    # typed records the same way
    o = {"t": "o", "kind": "anvil", "cont": 0, "x": 10.0, "y": 20.0, "prec": 5, "first": 1, "last": 2, "n": 2,
         "name": "Anvil"}
    a = V.MergeTyped(lua.table_from(o), lua.table_from(["t1"]))
    V.MergeTyped(lua.table_from(o), lua.table_from(["t1"]))
    assert a.n == 2 and _tags(a) == ["t1"]
    V.MergeTyped(lua.table_from(o), lua.table_from(["t2"]))
    assert a.n == 4 and _tags(a) == ["t1", "t2"]


def test_a_scanners_note_goes_again_only_to_a_collector_that_uploads(game):
    lua, ns = game
    V = ns.Volunteers
    ns.settings.gps.volunteerRole = "scanner"
    V.Refresh()
    r = _put(lua, ns, "k", REC)
    V.OnMessage("AGPSv1", "C\t1420", "CHANNEL", "Plain-Realm")
    V.OnMessage("AGPSv1", "C\t1420", "CHANNEL", "Other-Realm")
    b = V.HandOff("Plain-Realm")
    assert all(m.endswith("\t1420\ts") for _, _, m in _sent(lua))
    V.OnMessage("AGPSv1", "A\t" + str(b), "WHISPER", "Plain-Realm")
    assert r.sent and V.HandOff("Other-Realm") is None  # (with a Collector: done, unless one uploads)
    V.OnMessage("AGPSv1", "C\t1420\tu", "CHANNEL", "Up-Realm")
    assert V.CollectorNear(lua.eval("GetTime()")) == "Up-Realm"  # (the one that uploads first)
    b = V.HandOff("Up-Realm")
    assert b
    _sent(lua)
    V.OnMessage("AGPSv1", "A\t" + str(b), "WHISPER", "Up-Realm")
    assert r.up and V.HandOff("Other-Realm") is None


def test_an_uploading_collector_says_so_and_the_tick_hands_to_it_first(game):
    lua, ns = game
    V = ns.Volunteers
    lua.execute("GetChannelName = function() return 5 end")
    ns.settings.gps.volunteerUploads = True
    try:
        _put(lua, ns, "k", REC)
        lua.execute("AGPS_T = (AGPS_T or 0) + 1000")
        V.OnMessage("AGPSv1", "C\t1420", "CHANNEL", "Plain-Realm")
        V.OnMessage("AGPSv1", "C\t1420\tu", "CHANNEL", "Up-Realm")
        V.Tick()
        sent = _sent(lua)
        assert ("CHANNEL", "5", "C\t1420\tu\t3") in sent  # (the record format it reads: 3 since 1.4.11's "g")
        assert {to for ch, to, _ in sent if ch == "WHISPER"} == {"Up-Realm"}
        assert all(m.endswith("\tcu") for ch, _, m in sent if ch == "WHISPER")
    finally:
        ns.settings.gps.volunteerUploads = None


def test_old_clients_read_the_new_messages_and_new_ones_read_the_old(game):
    lua, ns = game
    V = ns.Volunteers
    msgs = [str(m) for m in V.Chunks("b9", V.Pack(lua.table_from([lua.table_from(REC)] * 6)), 1420, "cu").values()]
    assert len(msgs) > 1 and all(len(m.encode()) < 255 for m in msgs)
    # (1.4.6 read "kind, batch, i/n, chunk" and nothing after)
    old = "".join(m.split("\t")[3] for m in msgs)
    assert len(V.Unpack(old)) == 6
    assert int("C\t1420\tu".split("\t")[1]) == 1420  # (1.4.6's tonumber(a) of an announcement)
    # a 1.4.6 Scanner's hand-off (no tail) and its pending answer still work here
    for m in V.Chunks("b10", V.Pack(lua.table_from([lua.table_from(REC)]))).values():
        V.OnMessage("AGPSv1", str(m), "WHISPER", "Old-Realm")
    assert _sent(lua)[-1] == ("WHISPER", "Old-Realm", "A\tb10")
    r = next(iter(V.Store().records.values()))
    assert _tags(r) == [str(V.Tag("Old-Realm"))] and V.HasTo(r.to, V.Tag("Old-Realm"))
    # a 1.4.6 Collector answers with "A\t<batch>" as before
    V.OnMessage("AGPSv1", "C\t1420", "CHANNEL", "Old2-Realm")
    b = V.HandOff("Old2-Realm")
    V.OnMessage("AGPSv1", "A\t" + str(b), "WHISPER", "Old2-Realm")
    assert r.sent and V.HasTo(r.to, V.Tag("Old2-Realm"))


def test_the_pipeline_counts_one_record_through_several_collectors_once():
    from azerothgps import volunteers as VO
    rec = {"id": 31839, "cont": 0, "x": 5803.4, "y": 652.1, "z": None, "prec": 28, "react": 4, "level": 60,
           "first": 1764600000, "last": 1764600100, "n": 3, "name": "Kirin Tor Guard", "map": None}
    # the same two reporters' record uploaded by two Collectors; and a third player's own, untagged, uploaded by their
    # own app before it went to a Collector tagged with them
    subs = [("install:a", [dict(rec, tags=["aaaaaa", "bbbbbb"])]),
            ("install:b", [dict(rec, tags=["bbbbbb", "aaaaaa"])]),
            ("install:c", [dict(rec, first=1764600999, tags=[])]),
            ("install:b", [dict(rec, first=1764600999, tags=["cccccc"])])]
    ps = VO.places(subs, min_reporters=1)
    assert len(ps) == 1 and ps[0]["reporters"] == 3
    # typed records the same way
    o = {"kind": "anvil", "oid": None, "cont": 0, "x": 10.0, "y": 20.0, "z": None, "prec": 5, "map": None,
         "first": 5, "last": 6, "n": 1, "name": "Anvil", "sub": None}
    tsubs = [("install:a", {"o": [dict(o, tags=["aaaaaa"])]}), ("install:b", {"o": [dict(o, tags=["aaaaaa"])]}),
             ("install:z", {"o": [dict(o, tags=[])]})]
    rows = VO.typed_places(tsubs, min_reporters=1)["objects"]
    assert len(rows) == 1 and rows[0]["reporters"] == 1
    # (two players' untagged records are still two)
    assert VO.places([("install:a", [dict(rec, tags=[])]), ("install:b", [dict(rec, first=1, tags=[])])],
                     min_reporters=1)[0]["reporters"] == 2


def test_one_players_sighting_under_two_tags_counts_once():
    # (a 1.4.7 test build tagged the player's own records "First-Realm"; a Collector hearing them tags "First Surname":
    # the same sighting, same first and last seen, under two tags, was two reporters, and two ship a find)
    from azerothgps import volunteers as VO
    from azerothgps import volunteer_dashboard as VD  # noqa: F401  (the dashboard and the review count the same way)
    rec = {"id": 31839, "cont": 0, "x": 5803.4, "y": 652.1, "z": None, "prec": 28, "react": 4, "level": 60,
           "first": 1764600000, "last": 1764600100, "n": 3, "name": "Kirin Tor Guard", "map": None}
    subs = [("install:a", [dict(rec, tags=["badtag"])]), ("install:b", [dict(rec, x=5805.0, tags=["goodtg"])])]
    assert VO.places(subs, min_reporters=1)[0]["reporters"] == 1
    # a Collector's merge of two players stays two; another player's own sighting (its own times) is another
    subs += [("install:c", [dict(rec, tags=["aaaaaa", "bbbbbb"])]),
             ("install:d", [dict(rec, first=1764600500, last=1764600600, tags=["dddddd"])])]
    assert VO.places(subs, min_reporters=1)[0]["reporters"] == 4  # (badtag = goodtg, aaaaaa, bbbbbb, dddddd)
    # copies with another last seen aren't taken for the same (a record seen again later is the player's own anyway)
    assert VO.places([("install:a", [dict(rec, tags=["badtag"])]),
                      ("install:b", [dict(rec, last=1764600900, tags=["goodtg"])])], min_reporters=1)[0]["reporters"] == 2
    # typed records too
    o = {"kind": "anvil", "oid": None, "cont": 0, "x": 10.0, "y": 20.0, "z": None, "prec": 5, "map": None,
         "first": 5, "last": 6, "n": 1, "name": "Anvil", "sub": None}
    rows = VO.typed_places([("install:a", {"o": [dict(o, tags=["badtag"])]}),
                            ("install:b", {"o": [dict(o, tags=["goodtg"])]})], min_reporters=1)["objects"]
    assert rows[0]["reporters"] == 1


# ---- the work per message (1.4.7: a 1.4.6 player's stutters, 941 ms and 44.8 MB in a frame of hand-off chunks) ----

def test_a_big_hand_off_is_merged_a_slice_a_frame_with_no_whole_store_lists(game):
    lua, ns = game
    V = ns.Volunteers
    # a Collector with a full store already: 4000 NPC records
    lua.execute("""
      local recs = AGPS_NS.Volunteers.Store().records
      for i = 1, 4000 do
        recs["k" .. i] = { t = "n", id = 100000 + i, cont = 0, x = i, y = 0, prec = 40, first = 1, last = 1, n = 1,
          name = "Old" }
      end
      AGPS_TABLES = 0
      local trim = AGPS_NS.Volunteers.TrimTable
      AGPS_TRIMS = 0
      AGPS_NS.Volunteers.TrimTable = function(...) AGPS_TRIMS = AGPS_TRIMS + 1 return trim(...) end
      AGPS_AFTER = {}
      C_Timer = C_Timer or {}
      C_Timer.After = function(_, fn) AGPS_AFTER[#AGPS_AFTER + 1] = fn end
    """)
    typed = [{"t": "n", "id": 200000 + i, "cont": 0, "x": 10.0 * i, "y": 5.0, "prec": 10, "first": 1, "last": 2,
              "n": 1, "name": "New"} for i in range(50)]
    msgs = V.Chunks("big", V.Pack(lua.table_from([lua.table_from(r) for r in typed])), 1420, "s")
    assert len(msgs) > 5
    gc = lua.eval("function() collectgarbage('collect') collectgarbage('stop') return collectgarbage('count') end")
    count = lua.eval("function() local k = collectgarbage('count') collectgarbage('restart') return k end")
    before = gc()
    for m in msgs.values():
        V.OnMessage("AGPSv1", str(m), "WHISPER", "Scan-Realm")
    grew_kb = count() - before
    # (this frame: one slice merged, each table trimmed once, not a list of the store per record)
    assert lua.eval("AGPS_TRIMS") <= 2
    assert grew_kb < 2048, grew_kb  # (1.4.6: a 3-field table per stored record per merged record, tens of MB)
    left = len([r for r in V.Store().records.values() if str(r.name) == "New"])
    assert left == V.MERGE_PER_FRAME
    assert not [m for m in _sent(lua) if m[2].startswith("A	")]  # (answered once all of it's in)
    # the next frames merge the rest, then the answer
    for _ in range(10):
        lua.execute("local fns = AGPS_AFTER AGPS_AFTER = {} for _, fn in ipairs(fns) do fn() end")
    assert len([r for r in V.Store().records.values() if str(r.name) == "New"]) == 50
    assert ("WHISPER", "Scan-Realm", "A	big") in _sent(lua)


def test_a_hand_off_with_nothing_new_isnt_looked_for_again(game):
    lua, ns = game
    V = ns.Volunteers
    _put(lua, ns, "k", REC)
    V.OnMessage("AGPSv1", "C	1420", "CHANNEL", "Col-Realm")
    b = V.HandOff("Col-Realm")
    V.OnMessage("AGPSv1", "A	" + str(b), "WHISPER", "Col-Realm")
    _sent(lua)
    lua.execute("""
      AGPS_OK = 0
      local ok = AGPS_NS.Volunteers.ShareOk
      AGPS_NS.Volunteers.ShareOk = function(...) AGPS_OK = AGPS_OK + 1 return ok(...) end
    """)
    assert V.HandOff("Col-Realm") is None
    looked = lua.eval("AGPS_OK")
    assert looked >= 1
    for _ in range(5):
        assert V.HandOff("Col-Realm") is None
    assert lua.eval("AGPS_OK") == looked  # (the store unchanged: not looked through again)
    _put(lua, ns, None, REC2)
    lua.execute("AGPS_NS.Volunteers.changed = AGPS_NS.Volunteers.changed + 1")
    assert V.HandOff("Col-Realm")  # (something new: it goes)


def test_whos_here_is_asked_once_and_answered_by_whisper_in_the_same_map_only(game):
    lua, ns = game
    V = ns.Volunteers
    lua.execute("GetChannelName = function() return 5 end AGPS_SENT = {} AGPS_T = AGPS_T + 1000")
    V.Tick()
    sent = [(str(m.channel), str(m.msg)) for m in lua.eval("AGPS_SENT").values()]
    assert ("CHANNEL", "Q\t1420") in sent and ("GUILD", "Q\t1420") not in sent
    lua.execute("AGPS_SENT = {} AGPS_T = AGPS_T + 400")
    V.Tick()
    assert not [m for m in lua.eval("AGPS_SENT").values() if str(m.msg).startswith("Q")]  # (once a session)
    # answering: a Scanner here answers the asker alone, by whisper, its role only
    ns.settings.gps.volunteerRole = "scanner"
    V.Refresh()
    lua.execute("AGPS_SENT = {} C_Timer.After = function(_, fn) fn() end")  # (the answer's moment: at once here)
    V.OnMessage("AGPSv1", "Q\t1420", "CHANNEL", "Asker-Realm")
    got = [(str(m.channel), str(m.target), str(m.msg)) for m in lua.eval("AGPS_SENT").values()]
    assert got == [("WHISPER", "Asker-Realm", "S\t1420")]
    lua.execute("AGPS_SENT = {}")
    V.OnMessage("AGPSv1", "Q\t1420", "CHANNEL", "Asker-Realm")  # (the same asker again: not yet)
    V.OnMessage("AGPSv1", "Q\t1411", "CHANNEL", "Faraway-Realm")  # (another map: not ours to answer)
    assert len(list(lua.eval("AGPS_SENT").values())) == 0
    for i in range(V.WHO_PER_MINUTE + 5):  # (a crowd asking: WHO_PER_MINUTE answers a minute at most)
        V.OnMessage("AGPSv1", "Q\t1420", "CHANNEL", f"A{i}-Realm")
    assert len(list(lua.eval("AGPS_SENT").values())) == V.WHO_PER_MINUTE - 1


def test_a_player_who_isnt_a_volunteer_sends_nothing_and_shows_nothing(game):
    lua, ns = game
    V = ns.Volunteers
    ns.settings.gps.volunteerRole = "none"
    V.Refresh()
    lua.execute("""GetChannelName = function() return 5 end IsInGuild = function() return true end
      AGPS_SENT = {} AGPS_T = AGPS_T + 1000 C_Timer.After = function(_, fn) fn() end""")
    for ev in ("PLAYER_LOGIN", "PLAYER_ENTERING_WORLD", "ZONE_CHANGED_NEW_AREA", "PLAYER_TARGET_CHANGED"):
        lua.eval("AGPS_FIRE")(ev)
    V.Tick()
    V.OnMessage("AGPSv1", "Q\t1420", "CHANNEL", "Asker-Realm")
    V.OnMessage("AGPSv1", "H\t1.4.6", "CHANNEL", "Oldie-Realm")
    V.OnMessage("AGPSv1", "C\t1420", "CHANNEL", "Col-Realm")
    assert list(lua.eval("AGPS_SENT").values()) == []
    assert V.heard["Col-Realm"] is None
    # the icons, the hello and the players seen are gone from AzerothGPS, options and all
    for gone in ("users", "HeardUser", "SayHello", "RefreshIcons", "PlateIcon", "TargetIcon", "TooltipUnit",
                 "UserKind", "NewerRelease", "HelloOn", "IconsOn", "Listening"):
        assert V[gone] is None, gone
    assert lua.eval("TargetFrame and TargetFrame.agpsUser") is None
    assert ns.settings.gps.helloShare is None and ns.settings.gps.playerIcons is None


def test_on_wow_forever_the_players_own_messages_and_tag_go_by_first_name_and_surname(game):
    lua, ns = game
    V = ns.Volunteers
    lua.execute("""UnitName = function(u) if u == "player" then return "Kookies", "Rose" end end""")
    assert V.IsMe("Kookies Rose") and V.IsMe("Kookies Rose-Realm") and V.IsMe("Kookies-Realm")
    assert not V.IsMe("Kookies Bloom") and not V.IsMe("Noralana Rose")
    assert V.MyTag() == V.Tag("Kookies Rose")  # (as a Collector hearing the player tags them)
    lua.execute("AGPS_SENT = {}")
    V.OnMessage("AGPSv1", "C\t1420", "CHANNEL", "Kookies Rose")  # (our own, heard back: nothing)
    assert V.collectors["Kookies Rose"] is None
    V.OnMessage("AGPSv1", "C\t1420", "CHANNEL", "Kookies Bloom")
    assert V.collectors["Kookies Bloom"] is not None
