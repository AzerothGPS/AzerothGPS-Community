"""A world grid tile is decoded into lists kept for the next one (1.4.12, GC churn).

A route's searches and its swims and heights read the world grid's tiles (WorldGrid's WG.Tile), each decoded the first
time from its string: lists of its tokens, heights and links, a table for every cell, and the record's characters, about
2 MB of garbage a tile for 46 KB kept. With the roads built, a new route's tiles were the most of its garbage. Now the
decoding's lists are a scratch set kept for the next decoding (one set for each decoding at once: each pauses, and
another job may decode meanwhile), given back with the tiles and when the background queue runs dry (kept, ~1.2 MB
between routes put the session's memory over its budget, test_memory_session).

The same: tiles decoded each with fresh lists against the same decoded in another order with the lists reused, and two
decoded at once, round each other's pauses. The garbage: KB a tile under CAP_KB (main: about 1960; now about 320)."""

import random

import pytest

CAP_KB = 700


@pytest.fixture(scope="module")
def game():
    pytest.importorskip("lupa.lua51")
    from azerothgps.gameharness import start
    lua, ns = start()
    ns.settings.gps.worldGrid = True
    ns.WorldGrid.Set(True)
    return lua, ns


KEYS = """function(WG, cont, x0, y0, r)
  local c = WG.Cont(cont)
  local keys = {}
  for gx = -r, r do
    for gy = -r, r do
      local key = WG.CellKey(c, math.floor((x0 + gx * 533) / c.cell), math.floor((y0 + gy * 533) / c.cell))
      if key then keys[#keys + 1] = key end
    end
  end
  return keys
end"""

# (each tile's decoding, as it's kept: its surfaces' string, its cells' counts, its base and count)
PRINT = """function(t)
  if not t then return "none" end
  return t.n .. "|" .. t.cells .. "|" .. t.s .. "|" .. table.concat(t.base, ",")
end"""


def _keys(lua, ns):
    WG = ns.WorldGrid
    out = []
    for cont, x0, y0 in [(1, 1050.0, -4100.0), (1, -5440.0, -2420.0), (0, -9460.0, 60.0)]:
        ks = lua.eval(KEYS)(WG, cont, x0, y0, 3)
        out += [(cont, ks[i]) for i in range(1, len(ks) + 1)]
    return out


def test_tiles_decoded_with_the_lists_reused_are_the_same(game):
    lua, ns = game
    WG = ns.WorldGrid
    pr = lua.eval(PRINT)
    keys = _keys(lua, ns)
    want = {}
    for cont, key in keys:
        WG.TrimTiles(0)  # (no tile kept, and no lists: each decoded with fresh ones)
        want[(cont, key)] = pr(WG.Tile(WG.Cont(cont), key))
    assert sum(v != "none" for v in want.values()) > 60
    WG.TrimTiles(0)
    order = list(keys)
    random.Random(1412).shuffle(order)
    got = {}
    for cont, key in order:
        got[(cont, key)] = pr(WG.Tile(WG.Cont(cont), key))
    assert WG.ScratchSets() == 1  # (one set, reused for every tile)
    for k in keys:
        assert got[k] == want[k], k


def test_two_tiles_decoded_at_once_each_have_their_own_lists(game):
    lua, ns = game
    WG = ns.WorldGrid
    pr = lua.eval(PRINT)
    keys = [k for k in _keys(lua, ns) if k[0] == 1][:12]
    want = {}
    for cont, key in keys:
        WG.TrimTiles(0)
        want[(cont, key)] = pr(WG.Tile(WG.Cont(cont), key))
    WG.TrimTiles(0)
    # (two jobs, each decoding its half, resumed in turn: every look at the clock a pause)
    both = lua.eval("""function(WG, R, pr, a, b)
      local was = R.SliceOver
      R.SliceOver = function() return coroutine.running() ~= nil end
      local res = {}
      local function job(list)
        return coroutine.create(function()
          for i = 1, #list, 2 do res[list[i] .. ":" .. list[i + 1]] = pr(WG.Tile(WG.Cont(list[i]), list[i + 1])) end
        end)
      end
      local ca, cb = job(a), job(b)
      local most = 0
      while coroutine.status(ca) ~= "dead" or coroutine.status(cb) ~= "dead" do
        for _, co in ipairs({ ca, cb }) do
          if coroutine.status(co) ~= "dead" then
            local ok, err = coroutine.resume(co)
            if not ok then R.SliceOver = was error(err) end
          end
        end
        most = math.max(most, WG.ScratchSets())
      end
      R.SliceOver = was
      return res, most
    end""")
    half = len(keys) // 2
    flat = lambda ks: lua.table_from([v for k in ks for v in k])  # noqa: E731
    res, _ = both(WG, ns.Router, pr, flat(keys[:half]), flat(keys[half:]))
    for cont, key in keys:
        assert res[f"{cont}:{key}"] == want[(cont, key)], (cont, key)
    assert WG.ScratchSets() == 2  # (two decoded at once: two sets)
    WG.TrimTiles(0)
    assert WG.ScratchSets() == 0  # (given back with the tiles)


def test_a_tiles_decoding_makes_less_garbage(game):
    lua, ns = game
    WG = ns.WorldGrid
    keys = _keys(lua, ns)
    WG.TrimTiles(0)
    measure = lua.eval("""function(WG, keys)
      local made, n = 0, 0
      for i = 1, #keys, 2 do
        local c = WG.Cont(keys[i])
        collectgarbage("collect")
        collectgarbage("stop")
        local k0 = collectgarbage("count")
        local t = WG.Tile(c, keys[i + 1])
        local d = collectgarbage("count") - k0
        collectgarbage("restart")
        if t then made, n = made + d, n + 1 end
      end
      return made / n
    end""")
    kb = measure(WG, lua.table_from([v for k in keys for v in k]))
    print(f"a tile's decoding: {kb:.0f} KB made")
    assert kb < CAP_KB, f"{kb:.0f} KB a tile"


def test_the_lists_are_given_back_when_the_background_work_is_done(game):
    lua, ns = game
    WG, R = ns.WorldGrid, ns.Router
    keys = [k for k in _keys(lua, ns) if k[0] == 1][:4]
    WG.TrimTiles(0)
    run = lua.eval("""function(WG, R, keys)
      local was = R.SYNC_WALKS
      R.SYNC_WALKS = false
      R.Background("tiletest", function()
        for i = 1, #keys, 2 do WG.Tile(WG.Cont(keys[i]), keys[i + 1]) end
        return true
      end)
      local n = 0
      local now = function() return os.clock() * 1000 end
      while R.HasWork() and n < 5000 do
        R.Pump(now() + 4, now)
        n = n + 1
      end
      R.SYNC_WALKS = was
      return WG.ScratchSets()
    end""")
    left = run(WG, R, lua.table_from([v for k in keys for v in k]))
    assert left == 0  # (none kept once the queue's done)
