"""Hide in combat, faded (item 276, 1.4.11, a player's suggestion): with "Hide the map" (`combatHideMap`) the map's
opacity steps down to 0 as combat starts and only then is it hidden; after combat it's shown again at 0 and steps back
up to its usual opacity. Only the opacity changes on the way (Core.lua's ns.NewCombatFade, about ns.COMBAT_FADE_SEC).
The arrow's "Hide the direction arrow" (`combatHideArrow`) fades the same. Secure buttons still hide at once."""

import pytest

HIDE_MAPS = "for _, n in ipairs({ 'WorldMapFrame', 'TaxiFrame', 'FlightMapFrame' }) do if _G[n] then _G[n]:Hide() end end"
STEP = 0.05  # (a frame's time: 0.3 s of fade is 6 of them)


@pytest.fixture(scope="module")
def game():
    pytest.importorskip("lupa.lua51")
    from azerothgps.gameharness import start
    lua, ns = start()
    ns.Nav.FUN = False
    lua.execute(HIDE_MAPS)
    return lua, ns


@pytest.fixture
def map_on(game):
    lua, ns = game
    st = ns.settings.gps
    keys = ["shown", "minimized", "combatHideMap", "combatHideArrow", "alpha", "combatAlpha", "useWorldMap", "arrow",
            "clickThroughCombat", "clickThroughMoving", "arrowLocked"]
    was = {k: st[k] for k in keys}
    st.shown, st.minimized, st.alpha, st.combatAlpha = True, False, 0.8, None
    ns.inCombat = False
    ns.GPS.ApplySettings()
    ns.Arrow.Apply()
    yield lua, ns, st
    ns.inCombat = False
    for k, v in was.items():
        st[k] = v
    ns.GPS.ApplySettings()
    ns.Arrow.Apply()
    for fd in (ns.GPS.CombatFade(), ns.Arrow.CombatFade()):
        while fd.running:
            fd.driver._scripts.OnUpdate(fd.driver, 1)
    ns.GPS.UpdateFade(0.1)  # (the map's mouse back as the settings have it)


def _combat(lua, ns, on):
    """As Core.lua's CombatChanged on PLAYER_REGEN_DISABLED / _ENABLED (the lockdown on just after)."""
    ns.inCombat = on
    ns.GPS.ApplySettings()
    ns.Arrow.Apply()


def _steps(fd, frame, n=20):
    """The fade's frames: the window's alpha (and shown) at each, till it's done."""
    seen = []
    for _ in range(n):
        if not fd.running:
            break
        fd.driver._scripts.OnUpdate(fd.driver, STEP)
        seen.append((round(frame._alpha, 4), bool(frame._shown)))
    return seen


def test_the_map_fades_out_then_hides_and_fades_back_in(map_on):
    lua, ns, st = map_on
    G = ns.GPS
    frame = lua.globals().AzerothGPSFrame
    st.combatHideMap = True
    assert frame._shown and frame._alpha == pytest.approx(0.8)
    _combat(lua, ns, True)
    fd = G.CombatFade()
    assert frame._shown, "still shown as the fight starts: it fades first"
    assert fd.running
    seen = _steps(fd, frame)
    alphas = [a for a, _ in seen]
    assert len(seen) >= 4, f"a fade, not a jump: {seen}"
    assert all(b <= a + 1e-9 for a, b in zip(alphas, alphas[1:])), alphas
    assert alphas[0] < 0.8 and alphas[-1] == 0
    assert all(s for _, s in seen[:-1]), "shown while it fades"
    assert not frame._shown and not fd.running, "hidden once faded out"
    # after the fight: shown at once, from 0, back up to its usual opacity
    _combat(lua, ns, False)
    assert frame._shown and frame._alpha == pytest.approx(0)
    seen = _steps(fd, frame)
    alphas = [a for a, _ in seen]
    assert len(seen) >= 4 and all(b >= a - 1e-9 for a, b in zip(alphas, alphas[1:])), alphas
    assert alphas[-1] == pytest.approx(0.8) and frame._alpha == pytest.approx(0.8)
    assert all(s for _, s in seen)


def test_combat_ending_mid_fade_turns_it_back(map_on):
    lua, ns, st = map_on
    fd = ns.GPS.CombatFade()
    frame = lua.globals().AzerothGPSFrame
    st.combatHideMap = True
    _combat(lua, ns, True)
    _steps(fd, frame, n=2)
    mid = frame._alpha
    assert 0 < mid < 0.8 and frame._shown
    _combat(lua, ns, False)
    seen = _steps(fd, frame)
    assert seen[0][0] > mid and frame._alpha == pytest.approx(0.8) and frame._shown


def test_off_it_stays_as_it_was(map_on):
    lua, ns, st = map_on
    frame = lua.globals().AzerothGPSFrame
    st.combatHideMap, st.combatAlpha = False, 0.5
    _combat(lua, ns, True)
    assert frame._shown and frame._alpha == pytest.approx(0.5) and not ns.GPS.CombatFade().running


def test_a_hidden_map_is_not_shown_to_fade(map_on):
    lua, ns, st = map_on
    frame = lua.globals().AzerothGPSFrame
    st.combatHideMap, st.shown = True, False
    ns.GPS.ApplySettings()
    assert not frame._shown
    _combat(lua, ns, True)
    assert not frame._shown and not ns.GPS.CombatFade().running


def test_the_arrow_fades_the_same(map_on):
    lua, ns, st = map_on
    A = ns.Arrow
    st.arrow, st.combatHideArrow = True, True
    A.Apply()
    A.alphaOn[A.frame] = True  # (as the arrow's update had shown it: a route on)
    A.frame.SetAlpha(A.frame, 1)
    assert A.frame._shown
    _combat(lua, ns, True)
    fd = A.CombatFade()
    assert A.frame._shown and fd.running
    seen = _steps(fd, A.frame)
    alphas = [a for a, _ in seen]
    assert len(seen) >= 4 and alphas[-1] == 0 and all(b <= a + 1e-9 for a, b in zip(alphas, alphas[1:])), alphas
    assert not A.frame._shown
    _combat(lua, ns, False)
    assert A.frame._shown and A.frame._alpha == pytest.approx(0)
    seen = _steps(fd, A.frame)
    assert seen[-1][0] == pytest.approx(1) and A.frame._shown


def test_secure_buttons_still_hide_at_once(game):
    """Their own PLAYER_REGEN_DISABLED handlers: not tied to the fade."""
    from pathlib import Path
    src = (Path(__file__).resolve().parents[2] / "addon" / "AzerothGPS" / "GPSFrame.lua").read_text(encoding="utf-8")
    i = src.index("function G.NewUseButton")
    body = src[i:src.index("function G.MakeUseButton", i)]
    assert 'e == "PLAYER_REGEN_DISABLED"' in body and "b:Hide()" in body
    assert "CombatFade" not in body


def _record_mouse(lua):
    """The stand-in's widgets remember EnableMouse (the game's do): each taking the mouse to start with."""
    lua.execute("""
      for _, w in pairs(AGPS_WIDGETS) do
        if rawget(w, 'EnableMouse') == nil then
          w._mouse = true
          w.EnableMouse = function(s, v) s._mouse = v and true or false end
          w.IsMouseEnabled = function(s) return s._mouse == true end
        end
      end""")


def _takes_mouse(lua, frame):
    """The map's frames that take the mouse now (it and every frame in it)."""
    count = lua.eval("""function(f)
      local n = 0
      local function walk(x)
        if x._mouse then n = n + 1 end
        for _, c in ipairs({ x:GetChildren() }) do walk(c) end
      end
      walk(f)
      return n
    end""")
    return count(frame)


def test_the_map_takes_no_clicks_from_the_fights_start(map_on):
    """Kooki3z, 2026-12-11: nothing on the map clicked once combat starts, not only after the 0.3 s fade."""
    lua, ns, st = map_on
    G = ns.GPS
    frame = lua.globals().AzerothGPSFrame
    st.combatHideMap, st.clickThroughCombat, st.clickThroughMoving = True, False, False
    _record_mouse(lua)
    G.ApplySettings()  # (the frames that set their own mouse, set as they would: the nav panel's lock)
    G.UpdateFade(0)
    before = _takes_mouse(lua, frame)
    assert before > 0
    _combat(lua, ns, True)
    assert frame._shown and G.CombatFade().running, "still fading"
    assert _takes_mouse(lua, frame) == 0, "click-through at once"
    G.UpdateFade(0.1)  # (the map's own checks mid-fade keep it so)
    assert _takes_mouse(lua, frame) == 0
    _steps(G.CombatFade(), frame)
    _combat(lua, ns, False)
    _steps(G.CombatFade(), frame)
    G.UpdateFade(0.1)
    assert _takes_mouse(lua, frame) == before, "clicks again after the fight"


def test_without_the_hide_it_takes_clicks_in_combat_as_before(map_on):
    lua, ns, st = map_on
    G = ns.GPS
    frame = lua.globals().AzerothGPSFrame
    st.combatHideMap, st.clickThroughCombat, st.clickThroughMoving = False, False, False
    _record_mouse(lua)
    G.ApplySettings()  # (the frames that set their own mouse, set as they would: the nav panel's lock)
    G.UpdateFade(0)
    before = _takes_mouse(lua, frame)
    _combat(lua, ns, True)
    G.UpdateFade(0.1)
    assert _takes_mouse(lua, frame) == before > 0


def test_the_arrow_takes_no_clicks_from_the_fights_start(map_on):
    lua, ns, st = map_on
    A = ns.Arrow
    st.arrow, st.combatHideArrow, st.clickThroughCombat, st.arrowLocked = True, True, False, False
    A.Apply()
    A.alphaOn[A.frame] = True
    _record_mouse(lua)
    assert A.frame._mouse
    _combat(lua, ns, True)
    assert A.frame._shown and not A.frame._mouse


def test_minimap_and_world_map_modes_are_left_as_they_were():
    """Kooki3z, 2026-12-11: the game's world map keeps the map as it was (no hide, no fade); the minimap square too."""
    from pathlib import Path
    src = (Path(__file__).resolve().parents[2] / "addon" / "AzerothGPS" / "GPSFrame.lua").read_text(encoding="utf-8")
    want = src[src.index("cf.Want("):].split("\n", 1)[0]
    assert "not mmOn" in want and "not host" in want
