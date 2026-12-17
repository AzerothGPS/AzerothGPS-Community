"""The vendor index (what every vendor sells: G.VendorIndex) is made in the search's slices (the 1.4.14 performance lane,
Kooki3z: smooth frames first).

The search panel's background job makes the shipped NPCs' entries in slices (G.ShippedNpcEntries, G.SearchBreathe), but
the vendor index it asks for first was made whole inside one slice: 9 ms and 2.4 MB in the game harness the first time
(the shipped lists read, Layers.VendorItems, and the index). Now both pause by the same slice clock (23 slices of 1 ms,
276 KB at most); asked in the frame meanwhile (Quick Find, the Shopping List) it's made there whole
as before, and the job's own build keeps that one."""

import pytest

SLICE_MS = 1
MOST_SLICE_KB = 600  # (a slice's garbage at most; the build is 2,400 KB, all in one slice before)


@pytest.fixture(scope="module")
def game():
    pytest.importorskip("lupa.lua51")
    from azerothgps.gameharness import start
    lua, ns = start()
    return lua, ns


def _job(lua, ns):
    """The index asked for in a Router background job (as the search's); returns a pump of one slice: (ms, KB, done)."""
    R, G = ns.Router, ns.GPS
    G.vendorIndex = None
    ns.Layers.vendorItems = None  # (the shipped vendors' lists read again too: Layers.VendorItems, paused the same way)
    R.WARM, R.SYNC_WALKS = True, False
    lua.execute("AGPS_VI = nil")
    R.Background("vendor-index-test", lua.eval("function() AGPS_VI = AGPS_NS.GPS.VendorIndex() return true end"))
    return lua.eval(f"""function(R)
      local c = function() return os.clock() * 1000 end
      collectgarbage('collect'); collectgarbage('stop')
      local kb, a = collectgarbage('count'), c()
      R.Pump(c() + {SLICE_MS}, c)
      local ms, used = c() - a, collectgarbage('count') - kb
      collectgarbage('restart')
      return ms, used, AGPS_VI ~= nil
    end""")


def _summary(idx):
    return (len(idx["items"]), sum(1 for _ in idx["sellers"].items()), sum(1 for _ in idx["stock"].items()))


def test_the_vendor_index_is_made_in_slices(game):
    lua, ns = game
    R = ns.Router
    pump = _job(lua, ns)
    try:
        slices, worst_kb = 0, 0.0
        for _ in range(500):
            ms, kb, done = pump(R)
            slices += 1
            worst_kb = max(worst_kb, kb)
            if done:
                break
        assert done, "the vendor index never finished in the background"
        assert slices >= 3, f"the vendor index was made in {slices} slice(s)"
        assert worst_kb < MOST_SLICE_KB, f"a slice of the vendor index made {worst_kb:.0f} KB"
    finally:
        R.WARM, R.SYNC_WALKS = False, True
    whole = ns.GPS.vendorIndex
    ns.GPS.vendorIndex = None
    assert _summary(ns.GPS.VendorIndex()) == _summary(whole), "the sliced index isn't the whole one"


def test_asked_in_the_frame_while_its_build_is_paused(game):
    lua, ns = game
    R, G = ns.Router, ns.GPS
    pump = _job(lua, ns)
    try:
        _, _, done = pump(R)
        assert not done
        now = G.VendorIndex()  # (the frame's own ask: made whole there)
        assert now is not None and len(now["items"]) > 100
        for _ in range(500):
            _, _, done = pump(R)
            if done:
                break
        assert done
        same = lua.eval("function(a, b, c) return rawequal(a, b) and rawequal(b, c) end")
        assert same(lua.globals().AGPS_VI, now, G.vendorIndex), "the paused build replaced the newer index"
    finally:
        R.WARM, R.SYNC_WALKS = False, True


if __name__ == "__main__":
    pytest.main([__file__, "-q"])
