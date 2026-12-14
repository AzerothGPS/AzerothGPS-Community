"""Another level's stretches solid and faded (1.4.12, Kooki3z): routing from down in a city of its own level (Undercity's)
the route's stretches up top were drawn thin, faint and dotted. Now they keep their own look (a road solid, a ride
dotted, at their own width), faded as the other side of an entrance (InsideFade's ALPHA, the 1.4.11 cave and building
fade), so outside while inside and inside while outside look alike. With the whole addon (gameharness)."""

import pytest

from test_map_layers import _draw, game, gps  # noqa: F401  (the fixtures)

UC = 10001  # (Undercity's level, on Eastern Kingdoms: its coordinates the continent's)
DOWN = (1560.0, 228.0)  # (the Trade Quarter's raised ring)


@pytest.fixture
def below(gps):
    """The player down in Undercity, a route out of it: its first part on the city's level, the rest up top."""
    lua, ns = gps
    G, N, st = ns.GPS, ns.Nav, ns.settings.gps
    was = (N.Route, N.PlayerLevel, N.LearnOnRoute, st.zoom, st.routeSlopeShade, G.lineMerge)
    x, y = DOWN
    route = lua.eval(f"""{{ parts = {{
      {{ cont = {UC}, stop = 1, pts = {{ {x}, {y}, {x + 10}, {y}, {x + 20}, {y} }}, kinds = {{ 0, 0 }} }},
      {{ cont = 0, stop = 1, pts = {{ {x + 20}, {y}, {x + 30}, {y}, {x + 40}, {y}, {x + 50}, {y} }},
        kinds = {{ 0, 0, 2 }} }},
    }} }}""")
    lua.globals().AGPS_FAKE_ROUTE = route
    lua.execute(f"""
      AGPS_POS = {{ {x}, {y}, 0 }}; AGPS_T = AGPS_T + 1
      AGPS_NS.Nav.Route = function() return AGPS_FAKE_ROUTE end
      AGPS_NS.Nav.PlayerLevel = function(c) if c == 0 then return {UC} end return c end
      AGPS_NS.Nav.LearnOnRoute = function() return {{}} end
    """)
    st.zoom, st.routeSlopeShade = 400, False
    G.lineMerge = False
    try:
        yield lua, ns
    finally:
        N.Route, N.PlayerLevel, N.LearnOnRoute, st.zoom, st.routeSlopeShade, G.lineMerge = was
        lua.execute("AGPS_POS = nil; AGPS_FAKE_ROUTE = nil")


def _route_lines(lua, ns):
    """The map's route lines: (alpha, width, dotted) each, in drawn order."""
    G = ns.GPS
    G.Follow()
    _draw(lua, G)
    segs, n = G.DrawnSegs()
    return [(round(segs[i][7], 3), segs[i][6], bool(segs[i][9])) for i in range(1, n + 1) if segs[i][8]]


def test_another_levels_stretches_are_solid_and_faded(below):
    lua, ns = below
    a = ns.InsideFade.ALPHA
    assert a == 0.5
    lines = _route_lines(lua, ns)
    here = [ln for ln in lines if ln[0] == 1]
    up = [ln for ln in lines if ln[0] != 1]
    assert here and up, lines
    # (the city's own stretches: full, a road's solid width)
    assert all(not dotted and w == 5 for _, w, dotted in here), here
    # (up top: faded at ALPHA, not 0.45; the roads solid at a road's width, not thin and dotted)
    assert all(alpha == a for alpha, _, _ in up), up
    roads = [ln for ln in up if ln[1] == 5]
    assert roads and all(not dotted for _, _, dotted in roads), up
    # (a ride keeps its own dotted look, its own width, faded the same)
    rides = [ln for ln in up if ln[1] == 4]
    assert rides and all(dotted for _, _, dotted in rides), up
