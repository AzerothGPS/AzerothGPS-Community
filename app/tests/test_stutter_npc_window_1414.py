"""The first NPC window opened in a capital doesn't read every shipped NPC in its frame (1.4.14, Kooki3z's StutterAlert
2026-12-16 on 1.4.13: the first auctioneer opened in Orgrimmar, a 147 ms frame, 36 ms of it AzerothGPS's).

The window's NPC was looked up in the shipped NPCs for its height (Lay.ShippedSpawnZ): read for the first time there,
the whole 15k-line list in the window's frame, about 24 ms and 4.4 MB in the game harness. Now, not read yet, they're
read in a background job and the height is put on after (Lay.NpcZLater): the floor followed anchored to it while the
player is still by the NPC, and the record's height kept as before."""

import pytest

pytest.importorskip("lupa.lua51")

WABANG = 8724  # (Auctioneer Wabang, Orgrimmar's Valley of Strength: shipped at 1667.6, -4463.8, 20.1)
AT = (1667.0, -4462.0)
KB_BUDGET = 400  # (made in the window's frame: the read was about 4400)


@pytest.fixture(scope="module")
def game():
    from azerothgps.gameharness import start
    lua, ns = start()
    ns.Nav.FUN = False
    return lua, ns


def _drain(lua, ns):
    lua.eval("function(R) while R.HasWork() do R.Pump(math.huge, function() return 0 end) end end")(ns.Router)


def test_first_auctioneer_window_in_orgrimmar_reads_no_shipped_npcs_in_its_frame(game):
    lua, ns = game
    R, Lay = ns.Router, ns.Layers
    R.WARM, R.SYNC_WALKS = True, False  # (the game's way: background jobs in slices)
    try:
        _drain(lua, ns)
        Lay.shippedNpcs, Lay.shippedFrom = None, None  # (not read yet: nothing asked for them this session)
        if ns.db.npcs:
            ns.db.npcs[WABANG] = None
        lua.execute(f"AGPS_POS = {{ {AT[0]}, {AT[1]}, 1 }}")
        lua.execute(f"AGPS_GUIDS = {{ npc = 'Creature-0-1-1-1-{WABANG}-0000ABCDEF' }} AGPS_OLD_UN = UnitName "
                    "UnitName = function(u) if u == 'npc' then return 'Auctioneer Wabang' end return AGPS_OLD_UN(u) end")
        kb = lua.eval("""function()
          collectgarbage('collect') collectgarbage('stop')
          local k0 = collectgarbage('count')
          AGPS_FIRE('AUCTION_HOUSE_SHOW')
          local kb = collectgarbage('count') - k0
          collectgarbage('restart')
          return kb
        end""")()
        assert kb < KB_BUDGET, f"{kb:.0f} KB made in the auctioneer window's frame"
        assert not Lay.ShippedNpcsReady()  # (read later, not in the frame)
        rec = ns.db.npcs[WABANG]
        assert rec is not None and rec.name == "Auctioneer Wabang"  # (noted at once, as before)
        _drain(lua, ns)  # (the background job reads them; the height is put on after)
        assert Lay.ShippedNpcsReady()
        assert len(list(Lay.npcZPending.values())) == 0
    finally:
        lua.execute("AGPS_GUIDS = nil if AGPS_OLD_UN then UnitName = AGPS_OLD_UN end AGPS_POS = { 2254.0, 293.0, 0 }")
        R.WARM, R.SYNC_WALKS = False, True


def test_with_the_shipped_npcs_read_the_height_is_found_in_the_frame_as_before(game):
    lua, ns = game
    Lay = ns.Layers
    Lay.ShippedNpcs()
    assert Lay.ShippedNpcsReady()
    assert Lay.ShippedSpawnZ(WABANG, "Auctioneer Wabang", 1, AT[0], AT[1]) == pytest.approx(20.1)
    # (the tests' way, no background jobs: nothing put off)
    assert Lay.NpcZLater(WABANG, "Auctioneer Wabang", 1, AT[0], AT[1]) is False
    assert len(list(Lay.npcZPending.values())) == 0
