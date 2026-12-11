"""Item 239 (Kooki3z 2026-12-09): "searching results while on a route running causes lag".

Each key typed ran a pass over every place and NPC in the frame: 25-75 ms a key with no route, 150-165 ms with one
(its garbage collected on the route's frames). Now keys typed fast run one search, G.SEARCH_DEBOUNCE after the last,
and the search is a background job that pauses when the frame's slice is used up.
"""
import time

import pytest

pytest.importorskip("lupa.lua51")

FPS = 60
KEYS = "flight mas"  # (ten keys)


@pytest.fixture(scope="module")
def routed():
    from azerothgps.gameharness import start

    lua, ns = start()
    ns.Nav.FUN = False
    R = ns.Router
    R.WARM, R.SYNC_WALKS = True, False
    lua.execute("""
      AGPS_FRAME = function(dt)
        for _, w in ipairs(AGPS_WIDGETS) do
          local f = w._scripts.OnUpdate
          if f and w._shown then f(w, dt) end
        end
      end
      local G = AGPS_NS.GPS
      AGPS_239 = { searches = 0, finished = 0, inHandler = 0, resumes = 0, worst = 0, handler = false }
      local sp = G.SearchPlaces
      AGPS_239.texts = {}
      G.SearchPlaces = function(...)
        AGPS_239.searches = AGPS_239.searches + 1
        local where = debug.traceback("", 2):gsub("%s+", " "):sub(1, 200)
        AGPS_239.texts[#AGPS_239.texts + 1] = tostring((...)) .. " @" .. string.format("%.2f", AGPS_T) .. where
        if AGPS_239.handler then AGPS_239.inHandler = AGPS_239.inHandler + 1 end
        local r = sp(...)
        AGPS_239.finished = AGPS_239.finished + 1
        return r
      end
      -- (the search jobs queued and done: one queued behind the route's work hasn't searched yet, _settle)
      AGPS_239.queued, AGPS_239.done = 0, 0
      local R = AGPS_NS.Router
      local bg = R.Background
      R.Background = function(key, fn, done, ...)
        if key ~= "search" then return bg(key, fn, done, ...) end
        local first, low, dropped = ...
        local ok = bg(key, fn, function(...)
          AGPS_239.done = AGPS_239.done + 1
          return done(...)
        end, first, low, function(...)
          AGPS_239.done = AGPS_239.done + 1 -- (dropped: searched again by the panel, item 239)
          if dropped then return dropped(...) end
        end)
        if ok then AGPS_239.queued = AGPS_239.queued + 1 end
        return ok
      end
      -- (each resume of background work timed while watched: its longest one is what a frame pays)
      local resume = coroutine.resume
      coroutine.resume = function(co, ...)
        local t0 = os.clock()
        local r = { resume(co, ...) }
        local ms = (os.clock() - t0) * 1000
        if AGPS_239.watch then
          AGPS_239.resumes = AGPS_239.resumes + 1
          if ms > AGPS_239.worst then AGPS_239.worst = ms end
        end
        return unpack(r)
      end
    """)
    frame = lua.eval("AGPS_FRAME")
    t = [float(lua.eval("AGPS_T"))]

    def step(n=1):
        for _ in range(n):
            t[0] += 1 / FPS
            lua.execute(f"AGPS_T = {t[0]}")
            frame(1 / FPS)

    N = ns.Nav
    N.SetStops(lua.eval("{ { x = 2867, y = 792, cont = 0, name = 'Hills' } }"), False, "red")
    for _ in range(FPS * 90):
        if N.route:
            break
        step()
    assert N.route, "no route"
    step(FPS * 5)
    for _ in range(FPS * 10):
        if N.route:
            break
        step()
    assert N.route
    G = ns.GPS
    G.FocusSearch()
    return lua, ns, step, G.searchPanel.box


def _settle(lua, ns, step):
    # (till every search begun has finished and been shown, nothing waiting on the last key: by its work, not the
    # clock, so a loaded runner's short slices only take more frames; at most 30 s of them)
    for _ in range(FPS * 30):
        c = lua.eval("AGPS_239")
        if not ns.GPS.SearchPending() and c.done == c.queued and c.finished == c.searches:
            break
        step()
    step(2)


def _type(lua, box, text):
    box._text = text
    lua.execute("AGPS_239.handler = true")
    t0 = time.perf_counter()
    box._scripts.OnTextChanged(box, True)  # (typed by the player: the game's userInput)
    ms = (time.perf_counter() - t0) * 1000
    lua.execute("AGPS_239.handler = false")
    return ms


def test_ten_keys_with_a_route_run_one_search_not_ten_and_never_replan(routed):
    lua, ns, step, box = routed
    G, N = ns.GPS, ns.Nav
    _type(lua, box, "")
    step(FPS)
    lua.execute("AGPS_239.searches, AGPS_239.finished, AGPS_239.inHandler, AGPS_239.texts = 0, 0, 0, {}")
    runs = G.SearchesRun()
    version, route = N.Version(), N.route
    handler = []
    for i in range(1, len(KEYS) + 1):
        handler.append(_type(lua, box, KEYS[:i]))
        step(6)  # (a key every 0.1 s)
    step(FPS)  # (a pause: the last text searched)
    _settle(lua, ns, step)
    c = lua.eval("AGPS_239")
    assert c.inHandler == 0, "a key's handler searched in the frame"
    texts = [str(c.texts[i]) for i in range(1, len(c.texts) + 1)]
    # (the keys' own: the first, and one after the last; NearTravel's re-sorts of the results shown come on top, at
    # most its ROUNDS a text)
    assert G.SearchesRun() - runs <= 3, f"{G.SearchesRun() - runs} searches for {len(KEYS)} keys typed fast: {texts}"
    assert c.searches <= 3 + ns.NearTravel.ROUNDS, texts
    assert not G.SearchPending()
    assert G.SearchCount() > 0
    assert N.Version() == version and N.route is not None, "typing in the search replanned the route"
    assert max(handler) < 20, f"a key's handler ran {max(handler):.0f} ms"  # (150-165 ms before; ~0 now)


def test_what_shows_is_the_last_text_typed(routed):
    lua, ns, step, box = routed
    G = ns.GPS
    for i in range(1, 4):
        _type(lua, box, "inn"[:i])
        step(2)
    step(FPS)
    _settle(lua, ns, step)
    want = len(G.SearchPlaces("inn", G.SEARCH_FIRST))  # (the panel finds a window and a half: item 270)
    assert want > 0 and G.SearchCount() == want and not G.SearchPending()


def test_enter_right_after_typing_picks_from_the_text_typed(routed):
    lua, ns, step, box = routed
    G = ns.GPS
    _type(lua, box, "")
    step(FPS)
    _type(lua, box, "v")
    step(1)
    _type(lua, box, "ve")
    assert G.SearchPending()
    lua.execute("AGPS_NS.Router.SYNC_WALKS = true")  # (the flush's search at once, as tests run jobs)
    try:
        assert G.SearchFlush()
    finally:
        lua.execute("AGPS_NS.Router.SYNC_WALKS = false")
    assert not G.SearchPending() and G.SearchCount() > 0


def test_the_search_job_pauses_in_short_slices(routed):
    lua, ns, step, box = routed
    _type(lua, box, "")
    step(FPS)
    lua.execute("AGPS_239.watch, AGPS_239.worst, AGPS_239.resumes = true, 0, 0")
    _type(lua, box, "vendor")
    step(FPS)
    lua.execute("AGPS_239.watch = false")
    worst = float(lua.eval("AGPS_239.worst"))
    # (one pass in one go was 25-150 ms; a slice's own budget is far less, with a CI runner's margin)
    assert worst < 3 * float(ns.Nav.STUTTER_MS), f"a resume of background work ran {worst:.0f} ms"
