"""NPC data volunteers, the hand-offs (1.4.6; VolunteersComm.lua): records packed and back, cut into chunks under the
255-byte limit; a Collector's announcement heard, a Scanner whispers its notes, the Collector keeps them (tagged by a
hash of who sent them, never the name) and answers, and only then are they marked handed on. Malformed or too many
from one sender: dropped. Nothing at all while Neither."""

import pytest

pytest.importorskip("lupa.lua51")


@pytest.fixture()
def game():
    from azerothgps.gameharness import start
    lua, ns = start()
    lua.execute("""
      AGPS_SENT = {}
      AGPS_NS.Import.io.send = function(prefix, msg, channel, target)
        AGPS_SENT[#AGPS_SENT + 1] = { prefix = prefix, msg = msg, channel = channel, target = target }
        return 0
      end
      AzerothGPS_Collected = nil
      UnitName = function(u) if u == "player" then return "Me" end end
      C_Map = C_Map or {}
      C_Map.GetBestMapForUnit = function() return 1420 end
      IsInInstance = function() return false end
      InCombatLockdown = function() return false end
      UnitIsAFK = function() return false end
    """)
    ns.settings.gps.volunteerRole = "none"  # (Scanner by default since 2026-12-02: each test picks its role)
    ns.Volunteers.Refresh()
    lua.execute("AzerothGPS_Collected = nil")
    yield lua, ns
    ns.settings.gps.volunteerRole = "none"


def _sent(lua):
    return [(str(m.channel), str(m.target) if m.target else None, str(m.msg)) for m in lua.eval("AGPS_SENT").values()]


REC = {"id": 31839, "cont": 0, "x": 5803.4, "y": 652.1, "z": 640.5, "prec": 28, "react": 4, "level": 60,
       "first": 1764600000, "last": 1764600100, "n": 3, "name": "Kirin Tor Guard"}


def test_pack_and_unpack_round_trip_and_malformed_is_dropped(game):
    lua, ns = game
    V = ns.Volunteers
    packed = V.Pack(lua.table_from([lua.table_from(REC), lua.table_from(dict(REC, id=5, z=None, react=None, name="A;b,c"))]))
    back = V.Unpack(packed)
    assert len(back) == 2
    r = back[1]
    assert r.id == 31839 and abs(r.x - 5803.4) < 0.11 and abs(r.z - 640.5) < 0.11 and str(r.name) == "Kirin Tor Guard"
    assert back[2].z is None and back[2].react is None and str(back[2].name) == "A b c"
    assert len(V.Unpack("1,2,3")) == 0 and len(V.Unpack("zz,0,0,0,,999,,,0,0,1,X")) == 0  # (precision out of range)
    chunks = V.Chunks("b1", "x" * 500)
    assert len(chunks) == 3 and all(len(str(c).encode()) < 255 for c in chunks.values())


def test_a_scanner_hands_off_to_a_collector_heard_and_marks_on_its_answer(game):
    lua, ns = game
    V = ns.Volunteers
    ns.settings.gps.volunteerRole = "scanner"
    V.Store().records["k1"] = lua.table_from(REC)
    lua.execute("AGPS_T = (AGPS_T or 1000) + 1")
    V.OnMessage("AGPSv1", "C\t1420", "CHANNEL", "Col-Realm")
    assert V.CollectorNear(lua.eval("GetTime()")) == "Col-Realm"
    batch = V.HandOff("Col-Realm")
    sent = _sent(lua)
    assert batch and sent and all(ch == "WHISPER" and to == "Col-Realm" for ch, to, _ in sent)
    assert V.Store().records["k1"].sent is None  # (not until the answer)
    V.OnMessage("AGPSv1", "A\t" + str(batch), "WHISPER", "Col-Realm")
    assert V.Store().records["k1"].sent


def test_a_collector_keeps_whats_handed_to_it_tagged_never_named_and_answers(game):
    lua, ns = game
    V = ns.Volunteers
    ns.settings.gps.volunteerRole = "collector"
    msgs = V.Chunks("b7", V.Pack(lua.table_from([lua.table_from(REC)])))
    for m in msgs.values():
        V.OnMessage("AGPSv1", str(m), "WHISPER", "Scan-Realm")
    recs = list(V.Store().records.values())
    assert len(recs) == 1 and recs[0].n == 3 and len(list(recs[0].tags.values())) == 1
    assert "Scan" not in str(recs[0].tags[1])  # (a hash, not the name)
    assert _sent(lua)[-1] == ("WHISPER", "Scan-Realm", "A\tb7")
    # the same NPC from another scanner: one record, two tags
    for m in V.Chunks("b8", V.Pack(lua.table_from([lua.table_from(REC)]))).values():
        V.OnMessage("AGPSv1", str(m), "WHISPER", "Other-Realm")
    recs = list(V.Store().records.values())
    assert len(recs) == 1 and recs[0].n == 6 and len(list(recs[0].tags.values())) == 2


def test_too_many_from_one_sender_or_neither_takes_nothing(game):
    lua, ns = game
    V = ns.Volunteers
    ns.settings.gps.volunteerRole = "collector"
    was = V.PER_SENDER_HOUR
    V.PER_SENDER_HOUR = 0
    try:
        for m in V.Chunks("b9", V.Pack(lua.table_from([lua.table_from(REC)]))).values():
            V.OnMessage("AGPSv1", str(m), "WHISPER", "Spam-Realm")
        assert lua.eval("AzerothGPS_Collected") is None or not list(V.Store().records.keys())
    finally:
        V.PER_SENDER_HOUR = was
    ns.settings.gps.volunteerRole = "none"
    V.OnMessage("AGPSv1", "C\t1420", "CHANNEL", "Col2-Realm")
    assert V.collectors["Col2-Realm"] is None
