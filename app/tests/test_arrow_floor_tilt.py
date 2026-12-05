"""Tilt the arrow for stairs and floors (1.4.7, Kooki3z: "floor tilt"): Options > Directions, `arrowTilt`, on by
default; Arrow.lua's A.FloorTilt and A.ShowFloorBadge. The game gives no player height, so it's the addon's own floors:
following the route, stairs or a ramp to another floor just ahead (Turns.Stairs, as the directions' "Stairs up") tilt
the arrow up or down; with Arrow points straight at the next stop, the stop's height against the floor the player is
followed on (Nav's N.PlayerFloorZ). Level where a floor is unknown, and with the option off. Shown as the 3D arrow's nose
(A.tilt) and, on either style, the stairs badge by the arrow. The same in the GPS window and in the world map."""

import math
import struct

import pytest

from azerothgps import arrow3d
from test_arrow_to_stop import STOP, _route, _shown, game, mode  # noqa: F401


def _path(lua, ns, zs):
    """A road walk east from (100, 100) on Eastern Kingdoms, 5 yd a point, with heights `zs`."""
    pts = []
    for i in range(len(zs)):
        pts += [100.0 + i * 5, 100.0]
    part = lua.table(cont=0, pts=lua.table(*pts), kinds=lua.table(*([0] * (len(zs) - 1))), stop=1,
                     zs=lua.table(*[float(z) for z in zs]))
    return ns.Turns.Path(lua.table(parts=lua.table(part), legs=lua.table(lua.table(walk=True))))


UP = [10, 10, 10, 14, 18, 18, 18, 18]  # (stairs up starting 10 yd ahead)
DOWN = [10, 10, 10, 6, 2, 2, 2, 2]
FLAT = [10] * 8
FAR = [10] * 8 + [14, 18, 18, 18]  # (stairs up 40 yd ahead: past A.FLOOR_TILT_AHEAD_YD)


def test_stairs_just_ahead_tilt_the_arrow_up_or_down(game):  # noqa: F811
    lua, ns = game
    A = ns.Arrow
    assert ns.DEFAULTS.gps.arrowTilt is True  # (on by default)
    assert A.FloorTilt(_path(lua, ns, UP), 100.0, 100.0, 0) == 1
    assert A.FloorTilt(_path(lua, ns, DOWN), 100.0, 100.0, 0) == -1
    assert A.FloorTilt(_path(lua, ns, FLAT), 100.0, 100.0, 0) == 0  # (no floor change: level)
    assert A.FloorTilt(_path(lua, ns, FAR), 100.0, 100.0, 0) == 0  # (not yet)


def test_no_heights_or_no_route_stays_level(game):  # noqa: F811
    lua, ns = game
    A = ns.Arrow
    pts = lua.table(100.0, 100.0, 105.0, 100.0, 110.0, 100.0)
    part = lua.table(cont=0, pts=pts, kinds=lua.table(0, 0), stop=1)
    path = ns.Turns.Path(lua.table(parts=lua.table(part), legs=lua.table(lua.table(walk=True))))
    assert A.FloorTilt(path, 100.0, 100.0, 0) == 0
    assert A.FloorTilt(None, 100.0, 100.0, 0) == 0
    assert A.FloorTilt(_path(lua, ns, UP), None, None, 0) == 0


def test_the_option_off_stays_level(game):  # noqa: F811
    lua, ns = game
    A, st = ns.Arrow, ns.settings.gps
    st.arrowTilt = False
    try:
        assert A.FloorTilt(_path(lua, ns, UP), 100.0, 100.0, 0) == 0
        assert A.FloorTilt(_path(lua, ns, DOWN), 100.0, 100.0, 0) == 0
    finally:
        st.arrowTilt = True


def _player_floor(lua, z):
    """Stand-in for the floor the addon follows the player on (nil: unknown)."""
    lua.execute("AGPS_REAL_PFZ = AGPS_REAL_PFZ or AGPS_NS.Nav.PlayerFloorZ")
    lua.execute(f"AGPS_NS.Nav.PlayerFloorZ = function() return {'nil' if z is None else z} end")


def _real_player_floor(lua):
    lua.execute("if AGPS_REAL_PFZ then AGPS_NS.Nav.PlayerFloorZ = AGPS_REAL_PFZ end")


def test_straight_at_the_stop_tilts_by_the_stops_floor_against_the_players(game):  # noqa: F811
    lua, ns = game
    N, A, st = ns.Nav, ns.Arrow, ns.settings.gps
    st.arrowToStop = True
    try:
        px, py = _route(lua, ns)  # (the stop, Undercity's bridge, at z -62)
        assert N.dest.z == pytest.approx(-62)
        flat = _path(lua, ns, UP)  # (the route's own stairs don't count in this mode)
        _player_floor(lua, -55)
        assert A.FloorTilt(flat, px, py, 0) == -1  # (the stop a floor down)
        _player_floor(lua, -70)
        assert A.FloorTilt(flat, px, py, 0) == 1  # (a floor up)
        _player_floor(lua, -63)
        assert A.FloorTilt(flat, px, py, 0) == 0  # (the same floor: within A.FLOOR_TILT_Z)
        _player_floor(lua, None)
        assert A.FloorTilt(flat, px, py, 0) == 0  # (the player's floor unknown: level, never a guess)
        _player_floor(lua, -55)
        z = N.dest.z
        N.dest.z = None
        try:
            assert A.FloorTilt(flat, px, py, 0) == 0  # (the stop's floor unknown)
        finally:
            N.dest.z = z
        st.arrowTilt = False
        assert A.FloorTilt(flat, px, py, 0) == 0
    finally:
        st.arrowTilt = True
        st.arrowToStop = False
        _real_player_floor(lua)
        N.Clear()


def _no_badge(lua, ns):
    """Nothing by the arrow for a floor (Kooki3z: "lets remove the stairs icon"): no texture in the arrow's window
    shows the stairs icons (GPSFrame's G.SetStairsIcon; the map's stop markers keep theirs)."""
    A = ns.Arrow
    assert A.floorBadge is None and A.ShowFloorBadge is None
    win = lua.globals().AzerothGPSArrow
    stairs = ("poi-door-up", "poi-door-down", "Arrow-Up-Up", "Arrow-Down-Up")
    seen = 0
    for w in lua.globals().AGPS_WIDGETS.values():
        p = w._parent
        while p is not None and not lua.eval("rawequal")(p, win):
            p = p._parent
        if p is None:
            continue
        seen += 1
        got = " ".join(str(w[k]) for k in ("_tex", "_atlas") if w[k] is not None)
        assert not (w._shown and any(s in got for s in stairs)), got
    assert seen > 3  # (the arrow window's own textures were looked at)


@pytest.mark.parametrize("style", ["3d", "classic"])
def test_the_arrow_window_shows_it_in_both_map_modes(game, mode, style):  # noqa: F811
    lua, ns = game
    A, st = ns.Arrow, ns.settings.gps
    was = st.arrowStyle
    st.arrowStyle = style
    A.Apply()
    steep = 2 if A.SteepKnown() else 1
    try:
        _route(lua, ns)  # (Undercity's stairs down to the bridge, 10 yd ahead)
        _shown(lua, ns)
        assert A.floorTilt == -1
        assert A.tilt == (-steep if A.styleShown == "3d" else 0)  # (the 3D arrow's nose steeply down; classic flat)
        if A.styleShown == "3d":
            assert A.steepShown == (steep == 2)
            assert str(A.arrowTex._tex) == (A.ARROW3D_STEEP_FILE if steep == 2 else A.ARROW3D_FILE)
        _no_badge(lua, ns)
        st.arrowTilt = False
        _shown(lua, ns)
        assert A.floorTilt == 0 and A.tilt == 0
        if A.styleShown == "3d":
            assert not A.steepShown and str(A.arrowTex._tex) == A.ARROW3D_FILE  # (back to the first atlas)
        # straight at the stop, the player's floor unknown: level
        st.arrowTilt, st.arrowToStop = True, True
        _player_floor(lua, None)
        _shown(lua, ns)
        assert A.floorTilt == 0 and A.tilt == 0
        _player_floor(lua, -55)  # (and known, a floor over the stop's)
        _shown(lua, ns)
        assert A.floorTilt == -1 and A.tilt == (-steep if A.styleShown == "3d" else 0)
        _no_badge(lua, ns)
    finally:
        st.arrowTilt, st.arrowToStop, st.arrowStyle = True, False, was
        _real_player_floor(lua)
        A.Apply()


# The steep frames (Kooki3z: "lets add more angles to the arrow instead, like if the location is above but behind me I
# should see the bottom of the arrow but pointing up"): a floor's tilt is 2 (up) or -2 (down), drawn from the second
# atlas (arrow3d.py's STEEP_TILTS), the yaw the arrow's way as ever.

def _steep_known(lua, known):
    lua.execute("AGPS_REAL_AFK = AGPS_REAL_AFK or AGPS_NS.GPS.ArtFileKnown")
    lua.execute("AGPS_NS.GPS.ArtFileKnown = function(f) "
                f"if f == AGPS_NS.Arrow.ARROW3D_STEEP_FILE then return {'true' if known else 'false'} end "
                "return AGPS_REAL_AFK(f) end")


def _real_steep_known(lua):
    lua.execute("if AGPS_REAL_AFK then AGPS_NS.GPS.ArtFileKnown = AGPS_REAL_AFK end")


@pytest.mark.parametrize("way,deg", [("ahead", 0), ("behind", 180)])
@pytest.mark.parametrize("floor,tilt", [("up", 2), ("level", 0), ("down", -2)])
def test_the_frame_is_the_way_and_the_floor(game, way, deg, floor, tilt):  # noqa: F811
    lua, ns = game
    A = ns.Arrow
    i, rest, steep = A.Arrow3DFrame(math.radians(deg), tilt)
    assert rest == pytest.approx(0)
    k = deg // 10
    if tilt:
        assert steep and i == arrow3d.steep_index(k, tilt)
    else:
        assert not steep and i == arrow3d.frame_index(k, 0)


def _face(lua, ns, px, py, x, y, deg):
    """The player turned so the spot (x, y) is `deg` round from straight ahead."""
    f = ns.Turns.RelativeAngle(px, py, 0.0, x, y) - math.radians(deg)
    lua.execute(f"GetPlayerFacing = function() return {f} end")
    assert math.degrees(abs(math.remainder(ns.Turns.RelativeAngle(px, py, f, x, y) - math.radians(deg),
                                           2 * math.pi))) < 1e-6


@pytest.mark.parametrize("way,deg", [("ahead", 0), ("behind", 180)])
@pytest.mark.parametrize("floor,pz,tilt", [("above", -70, 2), ("same", -62, 0), ("below", -55, -2),
                                           ("unknown", None, 0)])
def test_straight_at_a_stop_above_behind_shows_the_steep_frame(game, mode, way, deg, floor, pz, tilt):  # noqa: F811
    lua, ns = game
    A, st = ns.Arrow, ns.settings.gps
    was = st.arrowStyle
    st.arrowStyle, st.arrowToStop = "3d", True
    _steep_known(lua, True)
    A.Apply()
    try:
        if A.styleShown != "3d":
            pytest.skip("the 3D art isn't known in this harness")
        px, py = _route(lua, ns)
        _player_floor(lua, pz)
        _face(lua, ns, px, py, STOP[0], STOP[1], deg)
        _shown(lua, ns)
        assert A.tilt == tilt
        want = arrow3d.steep_index(deg // 10, tilt) if tilt else arrow3d.frame_index(deg // 10, 0)
        assert A.frame3D == want and A.steepShown == (tilt != 0)
        assert str(A.arrowTex._tex) == (A.ARROW3D_STEEP_FILE if tilt else A.ARROW3D_FILE)
        assert str(A.arrowTex._filter) == "LINEAR"  # (never above LINEAR)
        # the steep file not loaded yet (a /reload, not a relog): the 30-degree frames stand in
        _steep_known(lua, False)
        _shown(lua, ns)
        assert A.tilt == tilt // 2 and not A.steepShown and str(A.arrowTex._tex) == A.ARROW3D_FILE
    finally:
        st.arrowStyle, st.arrowToStop = was, False
        _real_steep_known(lua)
        _real_player_floor(lua)
        A.Apply()
        ns.Nav.Clear()


def test_the_steep_frames_show_the_underside_behind_and_above_and_the_top_ahead():
    cam = arrow3d._camera()[0]

    def top_seen(yaw, tilt):
        return float((cam @ arrow3d._rot(yaw, tilt) @ (0.0, 0.0, 1.0))[2]) > 0  # (z: toward the viewer)

    up, down = arrow3d.STEEP_TILTS
    assert up > arrow3d.CAMERA_ELEV_DEG and -down > arrow3d.CAMERA_ELEV_DEG
    assert top_seen(0, up)  # (ahead and up: its top, the nose tipped up away from you)
    assert not top_seen(180, up)  # (behind and up: its underside, pointing back up)
    assert top_seen(180, down)  # (behind and down: its top, tipping down toward you)
    assert top_seen(180, 30.0)  # (the 30-degree frames never showed it: why the steep ones)
    # rolled toward the camera, but smoothly: one turn to the next never flips between top and underside (the 1.4.7
    # test video's "jitteryness": rolled all the way, they did), and seen edge-on only at the turn where the side changes
    for t in arrow3d.STEEP_TILTS:
        ns_ = [cam @ arrow3d._rot(k * 10.0, t) @ (0.0, 0.0, 1.0) for k in range(arrow3d.YAWS + 1)]
        for k in range(arrow3d.YAWS):
            step = math.degrees(math.acos(max(-1.0, min(1.0, float(ns_[k] @ ns_[k + 1])))))
            assert step < 25, (t, k * 10, step)
        side = [float(n[2]) > 0 for n in ns_]
        changes = [k for k in range(arrow3d.YAWS) if side[k] != side[k + 1]]
        assert len(changes) == 2, (t, changes)  # (a top half way round and an underside half)
        thin = [k for k in range(arrow3d.YAWS) if abs(float(ns_[k][2])) < 0.3]
        assert all(min(abs(k - c), abs(k - c - 1)) <= 1 for k in thin for c in [min(changes, key=lambda c: abs(c - k))]), (t, thin)


def test_the_steep_atlas_is_power_of_two_and_what_arrow3d_draws():
    data = arrow3d.STEEP_FILE.read_bytes()
    w, h = struct.unpack("<HH", data[12:16])
    assert (data[2], data[16]) == (10, 32) and (w, h) == (2048, 1024)
    assert len(data) < 700 * 1024
    px = arrow3d.read_tga(data)
    c, n = arrow3d.CELL_PX, arrow3d.YAWS * len(arrow3d.STEEP_TILTS)
    for i in range(arrow3d.COLS * arrow3d.ROWS):
        x, y = arrow3d.frame_box(i)
        a = px[y:y + c, x:x + c, 3]
        if i >= n:
            assert not a.any(), i
            continue
        assert a.max() == 255, i
        assert not a[:3].any() and not a[-3:].any() and not a[:, :3].any() and not a[:, -3:].any(), i
        rgb = px[y:y + c, x:x + c, :3]
        assert (rgb[..., 0] == rgb[..., 1]).all() and (rgb[..., 1] == rgb[..., 2]).all(), i
    assert data == arrow3d.tga_rle(arrow3d.steep_atlas())
