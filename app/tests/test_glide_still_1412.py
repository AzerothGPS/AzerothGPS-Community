"""The map's layers aren't set in place again every frame when nothing moved (1.4.12, frame cost; gameharness).

Kooki3z's StutterAlert on 1.4.11: AzerothGPS 1.19 ms every frame over 11 hours of play, the top addon by far. Between
redraws the map slides its laid layers with the player every frame (G.GlidePan: the tiles', the icons', the marks',
the quest areas', the farming loop's), each by a SetPoint. Standing still it set the same point on each layer every
frame, and the game lays out every texture and line of a layer again when its point is set: hundreds on the tiles' and
the route's layers. Now a layer already where it belongs (G.GLIDE_SAME_UNITS) isn't set again; a step still moves it
the same frame."""

import pytest

FPS = 60


@pytest.fixture(scope="module")
def walk():
    pytest.importorskip("lupa.lua51")
    from azerothgps.gameharness import start

    lua, ns = start(pre='UnitFactionGroup = function() return "Horde", "Horde" end; AGPS_LEVEL = 30')
    ns.Nav.FUN = False
    ns.CharDB().faction = "Horde"
    lua.execute("AGPS_MAP = 1411; AGPS_POS = { -600.0, -4250.0, 1 }")  # (Durotar, out in the open)
    st = ns.settings.gps
    st.shown, st.minimized = True, None
    ns.GPS.ApplySettings()
    lua.execute("AGPS_T = AGPS_T + 5")
    ns.GPS.Redraw()
    ns.GPS.Update()
    # (each SetPoint on the layers the glide moves, counted)
    lua.execute("AGPS_SETS = 0")
    count = lua.eval("""function(layers)
      for _, l in ipairs(layers) do
        local mt = getmetatable(l).__index
        local set = type(mt) == "table" and mt.SetPoint or mt(l, "SetPoint")
        l.SetPoint = function(...) AGPS_SETS = AGPS_SETS + 1 return set(...) end
        -- (the point given back as the game does: the mock's GetPoint is a fixed stand-in other tests read)
        l.GetNumPoints = function(s) local n = 0 for _ in pairs(s._pts or {}) do n = n + 1 end return n end
        l.GetPoint = function(s)
          local p = s._pt
          if p then return p[1], p[2], p[3], p[4] or 0, p[5] or 0 end
          return "CENTER", nil, "CENTER", 0, 0
        end
      end
    end""")
    G = ns.GPS
    layers = [x for x in (G.quadLayer, G.poiLayer, G.markLayer) if x is not None]
    count(lua.table_from(layers))
    return lua, ns


def _frames(lua, ns, n, step=0.0):
    sets = []
    for _ in range(n):
        if step:
            lua.execute(f"AGPS_POS[1] = AGPS_POS[1] + {step}")
        lua.execute("AGPS_SETS = 0")
        ns.GPS.GlidePan()
        sets.append(int(lua.eval("AGPS_SETS")))
    return sets


def test_standing_still_the_layers_are_not_set_again(walk):
    lua, ns = walk
    _frames(lua, ns, 2)  # (put where they belong)
    assert ns.GPS.glided, "the map isn't gliding here: nothing to measure"
    sets = _frames(lua, ns, FPS)
    assert sum(sets) == 0, f"{sum(sets)} SetPoints on the map's layers in a second standing still"


def test_a_step_still_moves_the_layers_the_same_frame(walk):
    lua, ns = walk
    _frames(lua, ns, 2)
    G = ns.GPS
    before = lua.eval("function(l) local _, _, _, x, y = l:GetPoint(1) return x, y end")
    x0 = before(G.quadLayer)
    sets = _frames(lua, ns, 5, step=0.5)
    assert all(n >= 1 for n in sets), sets
    assert before(G.quadLayer) != x0
