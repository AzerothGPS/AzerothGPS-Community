"""The direction arrow's 3D look (`agps arrow3d`; Kooki3z for 1.4.3: "a 3D arrow like it", a faceted low-poly arrowhead,
keeping the arrow's color theme). Our own: a small faceted arrowhead made from numbers here (MESH: 10 vertices, 12
faces: a raised ridge down its middle, swept-back wings, a notch in its tail, a flat underside), drawn by our own tiny
rasterizer (numpy, flat shading: a key light from the upper left, a weak fill, a soft rim from behind, a glint along the
ridge and the top edges, a dark outline so it reads on any ground). Nothing traced or taken from any picture.

Frames: YAWS (36) turns, every 10 degrees counterclockwise from pointing straight ahead (away from the camera), times
TILTS (3): the nose 30 degrees up, level, 30 degrees down; seen from a third-person camera CAMERA_ELEV_DEG above, as
the game's camera behind the character. Each CELL_PX square, the arrow round its middle, all at one scale (it never
grows or shrinks as it turns). One atlas, Media/Arrow3D/Arrow3D.tga (ATLAS_W x ATLAS_H, power-of-two, RLE 32-bit like
the charms), frame i = tilt_row * 36 + yaw at column i % COLS, row i // COLS (Arrow.lua's A.Arrow3DCoords).

Neutral: light gray, tinted in the game by SetVertexColor with the arrow's own colors (green on course, white for a
turn, red behind you, orange at a jump, gray while working out a route, blue on a flight or paused), as the classic
arrow is: the shading is in the gray's lightness, so every color keeps it.
"""
from __future__ import annotations

import math
import struct
from pathlib import Path

import numpy as np

ADDON_DIR = Path(__file__).resolve().parents[2] / "addon" / "AzerothGPS"
ATLAS_FILE = ADDON_DIR / "Media" / "Arrow3D" / "Arrow3D.tga"
STEEP_FILE = ADDON_DIR / "Media" / "Arrow3D" / "Arrow3DSteep.tga"

YAWS = 36  # (every 10 degrees; Arrow.lua's A.ARROW3D_YAWS)
TILTS = (30.0, 0.0, -30.0)  # (the atlas' tilt rows: nose up, level, nose down; Arrow.lua's tilt 1, 0, -1)
# The steep tilts (1.4.7, Kooki3z: "lets add more angles to the arrow instead, like if the location is above but behind
# me I should see the bottom of the arrow but pointing up"): a floor up or down (Arrow.lua's tilt 2 and -2, A.FloorTilt),
# every turn, in a second atlas, STEEP_FILE (loaded only when a floor tilt shows). Steeper than the camera's
# CAMERA_ELEV_DEG, so pointing back at the viewer and up the arrow's underside shows, and pointing back and down its top
# tips toward the viewer; at 30 degrees, under the camera's 45, the top shows from every side. 70, not 60: at 60 the
# belly behind was a sliver (15 degrees off edge-on). And each steep frame rolled round its own nose (_facing_roll) to
# open its face to the camera, the side it already shows kept (top or underside): turned to the side, a steep flat
# arrowhead is otherwise seen edge-on.
STEEP_TILTS = (70.0, -70.0)
CELL_PX = 128
COLS, ROWS = 16, 8  # (128 cells; 108 used)
ATLAS_W, ATLAS_H = COLS * CELL_PX, ROWS * CELL_PX
CAMERA_ELEV_DEG = 45.0
CAMERA_DIST = 7.0  # (model units; a mild perspective)
SS = 4  # (each pixel sampled SS x SS times)
FIT_PX = 58.0  # (the farthest point of any frame this far from the cell's middle: a margin for the outline and a
# few degrees' turn in the game)

# The arrowhead, x right, y forward (its nose), z up. Ours: a wide, swept chevron with a ridge peaking a third of the
# way back, its tail notched.
VERTS = np.array([
    (0.00, 1.00, 0.02),    # 0 nose
    (-0.78, -0.66, 0.04),  # 1 left wing tip, top
    (0.78, -0.66, 0.04),   # 2 right wing tip, top
    (0.00, -0.30, 0.12),   # 3 tail notch, top
    (0.00, 0.02, 0.34),    # 4 ridge peak
    (-0.78, -0.66, -0.06),  # 5 left wing tip, under
    (0.78, -0.66, -0.06),  # 6 right wing tip, under
    (0.00, -0.30, -0.06),  # 7 tail notch, under
    (0.00, 0.00, -0.12),   # 8 the underside's middle (a shallow keel)
    (0.00, 1.00, -0.04),   # 9 nose, under
], float)
# Faces, counterclockwise seen from outside; part: 0 top, 1 side, 2 under (each its own lightness)
FACES = [
    ((0, 4, 1), 0), ((0, 2, 4), 0),          # the front facets either side of the ridge
    ((4, 3, 1), 0), ((4, 2, 3), 0),          # the back facets, down to the notch
    ((0, 1, 5, 9), 1), ((0, 9, 6, 2), 1),    # the leading edges' bevels
    ((1, 3, 7, 5), 1), ((2, 6, 7, 3), 1),    # the notch's walls
    ((9, 5, 8), 2), ((9, 8, 6), 2),          # the underside
    ((5, 7, 8), 2), ((6, 8, 7), 2),
]
# The edges that glint: the ridge (nose to peak to notch) and the top's leading edges
GLINT_EDGES = ((0, 4), (4, 3), (0, 1), (0, 2))
ALBEDO = (0.94, 0.80, 0.62)  # (top, side, under)

KEY = np.array((-0.55, 0.72, 0.42))  # (camera space: x right, y up, z toward the viewer; from the upper left)
FILL = np.array((0.65, -0.15, 0.55))
RIM = np.array((0.45, 0.55, -0.70))  # (from behind, upper right)
KEY, FILL, RIM = (v / np.linalg.norm(v) for v in (KEY, FILL, RIM))
HALF = (KEY + np.array((0.0, 0.0, 1.0)))
HALF /= np.linalg.norm(HALF)
# (Kooki3z's first look in game, 1.4.3: "can we tone down the brightness overall? colors are just to light": a darker
# gray, less fill and rim, a smaller, dimmer glint; the facets kept apart by the key light)
BRIGHTNESS = 0.68  # (everything's lightness times this: the one knob to make the whole arrow lighter or darker)
AMBIENT, DIFFUSE, FILL_K, RIM_K, SPEC_K, SPEC_POW = 0.24, 0.76, 0.05, 0.12, 0.10, 32.0
GLINT_PX = 0.8  # (the ridge and edge highlight's width, pixels)
GLINT = (0.80, 0.15)  # (its lightness before BRIGHTNESS: base, plus this much more where a face takes the key light)
SPARKLE_PX = 4.0  # (the sparkle at the ridge's peak: its arms' reach, pixels)
SPARKLE = 0.95  # (its lightness at the middle before BRIGHTNESS)
OUTLINE = 0.10  # (the outline's lightness)
OUTLINE_ALPHA = 0.85


def _rot(yaw_deg: float, tilt_deg: float) -> np.ndarray:
    """Model to world: the nose tilted up by tilt, then turned counterclockwise (seen from above) by yaw; a steep tilt's
    (STEEP_TILTS) first rolled round the nose to face the camera (_facing_roll)."""
    t, y = math.radians(tilt_deg), math.radians(yaw_deg)
    pitch = np.array(((1, 0, 0), (0, math.cos(t), -math.sin(t)), (0, math.sin(t), math.cos(t))))
    turn = np.array(((math.cos(y), -math.sin(y), 0), (math.sin(y), math.cos(y), 0), (0, 0, 1)))
    m = turn @ pitch
    if tilt_deg in STEEP_TILTS:
        m = m @ _facing_roll(m)
    return m


ROLL_OPEN = 1.0  # (the roll times how far off edge-on, sin: none at it, all of it face on; 2.0 left 37-degree steps)


def _facing_roll(m: np.ndarray) -> np.ndarray:
    """A roll round the model's nose (y) turning its face (z) as far toward the camera as it goes, keeping the side seen."""
    e = math.radians(CAMERA_ELEV_DEG)
    to_cam = np.array((0.0, -math.cos(e), math.sin(e)))  # (from the arrow toward the camera)
    vm = m.T @ to_cam
    phi = math.atan2(vm[0], vm[2]) if vm[2] >= 0 else math.atan2(-vm[0], -vm[2])
    # (only part of the way near edge-on, none at it: rolled all the way, the frames either side of the turn where the
    # side seen changes were a top and an underside, a flip from one 10-degree frame to the next; Kooki3z's 1.4.7 test
    # video, "reduce the jitteryness of the arrow")
    s = abs(vm[2]) / max(1e-9, math.hypot(vm[0], vm[2]))
    phi *= min(1.0, ROLL_OPEN * s)
    return np.array(((math.cos(phi), 0, math.sin(phi)), (0, 1, 0), (-math.sin(phi), 0, math.cos(phi))))


def _camera() -> tuple[np.ndarray, np.ndarray]:
    """World to camera rows (right, up, toward the viewer) and the camera's place."""
    e = math.radians(CAMERA_ELEV_DEG)
    fwd = np.array((0.0, math.cos(e), -math.sin(e)))
    up = np.array((0.0, math.sin(e), math.cos(e)))
    right = np.array((1.0, 0.0, 0.0))
    return np.array((right, up, -fwd)), -fwd * CAMERA_DIST


def project(yaw_deg: float, tilt_deg: float) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """The vertices on the screen (x right, y up; units at focal length 1), their depth (bigger: farther) and their
    places in camera space (the camera at 0, looking down -z)."""
    m, (cam, at) = _rot(yaw_deg, tilt_deg), _camera()
    world = VERTS @ m.T
    c = (world - at) @ cam.T
    depth = -c[:, 2]
    xy = c[:, :2] * (CAMERA_DIST / depth)[:, None]
    return xy, depth, c


def fit_scale() -> float:
    """Pixels per screen unit, one for every frame: the farthest point of any frame FIT_PX from the middle."""
    far = 0.0
    for tilt in TILTS:
        for k in range(YAWS):
            xy, _, _ = project(k * 360.0 / YAWS, tilt)
            far = max(far, float(np.abs(xy).max()))
    return FIT_PX / far


MIDDLE = np.array((0.0, -0.05, 0.0))  # (inside the arrowhead: each face's normal turned away from it)


def _outward(poly) -> np.ndarray:
    """A face's outward normal in the model."""
    p = VERTS[list(poly)]
    n = np.cross(p[1] - p[0], p[2] - p[0])
    n /= np.linalg.norm(n) or 1.0
    return n if n @ (p.mean(axis=0) - MIDDLE) >= 0 else -n


def _shade(n: np.ndarray, part: int) -> float:
    """A face's lightness (0..1) by its camera-space normal."""
    diff = max(0.0, float(n @ KEY))
    fill = max(0.0, float(n @ FILL))
    rim = max(0.0, float(n @ RIM)) * (1 - abs(float(n[2]))) ** 1.5
    spec = max(0.0, float(n @ HALF)) ** SPEC_POW
    v = ALBEDO[part] * (AMBIENT + DIFFUSE * diff + FILL_K * fill) + RIM_K * rim + SPEC_K * spec
    return min(1.0, v * BRIGHTNESS)


def _tris(poly):
    return [(poly[0], poly[i], poly[i + 1]) for i in range(1, len(poly) - 1)]


def render(yaw_deg: float, tilt_deg: float, scale: float | None = None) -> np.ndarray:
    """One frame: (CELL_PX, CELL_PX, 4) uint8, gray (r = g = b) with its alpha."""
    scale = scale or fit_scale()
    n = CELL_PX * SS
    xy, depth, cpts = project(yaw_deg, tilt_deg)
    sx = n / 2 + xy[:, 0] * scale * SS
    sy = n / 2 - xy[:, 1] * scale * SS
    rot = _camera()[0] @ _rot(yaw_deg, tilt_deg)
    color = np.zeros((n, n))
    zbuf = np.full((n, n), np.inf)
    lit = {}
    for idx, (poly, part) in enumerate(FACES):
        nrm = rot @ _outward(poly)
        seen = float(nrm @ -cpts[list(poly)].mean(axis=0)) > 0  # (facing the camera)
        lit[idx] = nrm if seen else None
        if not seen:
            continue
        v = _shade(nrm, part)
        for a, b, c in _tris(poly):
            _fill_tri(color, zbuf, (sx[a], sy[a], depth[a]), (sx[b], sy[b], depth[b]), (sx[c], sy[c], depth[c]), v)
    cover = np.isfinite(zbuf)
    # the glint: the ridge and the leading edges a bright line where seen, brighter the more a face beside it takes
    # the key light
    for a, b in GLINT_EDGES:
        faces = [lit[i] for i, (poly, _) in enumerate(FACES) if a in poly and b in poly]
        faces = [f for f in faces if f is not None]
        if not faces:
            continue
        g = max(max(0.0, float(f @ HALF)) for f in faces)
        k = max(max(0.0, float(f @ KEY)) for f in faces)
        bright = min(1.0, (GLINT[0] + GLINT[1] * max(g ** 6, k)) * BRIGHTNESS)
        _line(color, zbuf, (sx[a], sy[a], depth[a]), (sx[b], sy[b], depth[b]), GLINT_PX * SS / 2, bright)
    # a small four-pointed sparkle at the ridge's peak (where the top is seen: not on a steep frame's underside)
    if any(lit[i] is not None for i, (poly, part) in enumerate(FACES) if part == 0 and 4 in poly):
        _sparkle(color, cover, sx[4], sy[4], SPARKLE_PX * SS)
    # down to pixels (the coverage the alpha), then the outline under it
    a = cover.reshape(CELL_PX, SS, CELL_PX, SS).mean(axis=(1, 3))
    c = (color * cover).reshape(CELL_PX, SS, CELL_PX, SS).mean(axis=(1, 3))
    lum = np.divide(c, a, out=np.zeros_like(c), where=a > 0)
    ring = _dilate(a) * OUTLINE_ALPHA
    out_a = a + ring * (1 - a)
    out_l = np.divide(lum * a + OUTLINE * ring * (1 - a), out_a, out=np.zeros_like(a), where=out_a > 0)
    px = np.zeros((CELL_PX, CELL_PX, 4), np.uint8)
    # (lightness and alpha in steps of 4 and 8: flat facets stay flat runs, the file small)
    q = np.round(np.clip(out_l, 0, 1) * 63) * 4.05
    px[..., :3] = np.clip(q, 0, 255).astype(np.uint8)[..., None]
    al = np.round(np.clip(out_a, 0, 1) * 31) * 8.23
    px[..., 3] = np.clip(al, 0, 255).astype(np.uint8)
    px[px[..., 3] == 0, :3] = 0
    return px


def _fill_tri(color, zbuf, p0, p1, p2, v):
    xs, ys = (p0[0], p1[0], p2[0]), (p0[1], p1[1], p2[1])
    n = color.shape[0]
    x0, x1 = max(0, int(math.floor(min(xs)))), min(n - 1, int(math.ceil(max(xs))))
    y0, y1 = max(0, int(math.floor(min(ys)))), min(n - 1, int(math.ceil(max(ys))))
    if x1 < x0 or y1 < y0:
        return
    X, Y = np.meshgrid(np.arange(x0, x1 + 1) + 0.5, np.arange(y0, y1 + 1) + 0.5)
    det = (p1[1] - p2[1]) * (p0[0] - p2[0]) + (p2[0] - p1[0]) * (p0[1] - p2[1])
    if abs(det) < 1e-9:
        return
    w0 = ((p1[1] - p2[1]) * (X - p2[0]) + (p2[0] - p1[0]) * (Y - p2[1])) / det
    w1 = ((p2[1] - p0[1]) * (X - p2[0]) + (p0[0] - p2[0]) * (Y - p2[1])) / det
    w2 = 1 - w0 - w1
    inside = (w0 >= 0) & (w1 >= 0) & (w2 >= 0)
    z = w0 * p0[2] + w1 * p1[2] + w2 * p2[2]
    zb = zbuf[y0:y1 + 1, x0:x1 + 1]
    win = inside & (z < zb)
    zb[win] = z[win]
    color[y0:y1 + 1, x0:x1 + 1][win] = v


def _line(color, zbuf, p0, p1, half_w, v):
    n = color.shape[0]
    pad = half_w + 1
    x0, x1 = max(0, int(min(p0[0], p1[0]) - pad)), min(n - 1, int(max(p0[0], p1[0]) + pad))
    y0, y1 = max(0, int(min(p0[1], p1[1]) - pad)), min(n - 1, int(max(p0[1], p1[1]) + pad))
    if x1 < x0 or y1 < y0:
        return
    X, Y = np.meshgrid(np.arange(x0, x1 + 1) + 0.5, np.arange(y0, y1 + 1) + 0.5)
    dx, dy = p1[0] - p0[0], p1[1] - p0[1]
    L2 = dx * dx + dy * dy or 1e-9
    t = np.clip(((X - p0[0]) * dx + (Y - p0[1]) * dy) / L2, 0, 1)
    d = np.hypot(X - (p0[0] + t * dx), Y - (p0[1] + t * dy))
    z = p0[2] + t * (p1[2] - p0[2])
    zb = zbuf[y0:y1 + 1, x0:x1 + 1]
    on = (d <= half_w) & np.isfinite(zb) & (z <= zb + 0.04)
    sub = color[y0:y1 + 1, x0:x1 + 1]
    sub[on] = np.maximum(sub[on], v)


def _sparkle(color, cover, cx, cy, r):
    n = color.shape[0]
    X, Y = np.meshgrid(np.arange(n) + 0.5, np.arange(n) + 0.5)
    dx, dy = np.abs(X - cx), np.abs(Y - cy)
    star = np.maximum(np.clip(1 - dx / r, 0, 1) * (dy < SS * 0.6), np.clip(1 - dy / r, 0, 1) * (dx < SS * 0.6))
    star = np.maximum(star, np.clip(1 - np.hypot(dx, dy) / (r * 0.28), 0, 1))
    on = cover & (star > 0)
    color[on] = np.maximum(color[on], np.minimum(1.0, (0.8 + 0.2 * star[on]) * SPARKLE * BRIGHTNESS))


def _dilate(a: np.ndarray) -> np.ndarray:
    """Each pixel's largest neighbor's coverage (8 around it), for the outline."""
    p = np.pad(a, 1)
    h, w = a.shape
    return np.max([p[1 + dy:1 + dy + h, 1 + dx:1 + dx + w] for dy in (-1, 0, 1) for dx in (-1, 0, 1)], axis=0)


def frame_index(yaw_k: int, tilt: int) -> int:
    """The atlas frame of yaw step `yaw_k` (0..35) and tilt 1 up, 0 level, -1 down."""
    row = {1: 0, 0: 1, -1: 2}[tilt]
    return row * YAWS + yaw_k % YAWS


def steep_index(yaw_k: int, tilt: int) -> int:
    """The steep atlas' frame of yaw step `yaw_k` and tilt 2 (a floor up) or -2 (a floor down)."""
    return {2: 0, -2: 1}[tilt] * YAWS + yaw_k % YAWS


def frame_box(i: int) -> tuple[int, int]:
    """(x, y) of frame i's cell in the atlas, top left."""
    return (i % COLS) * CELL_PX, (i // COLS) * CELL_PX


def atlas() -> np.ndarray:
    """Every frame in its cell: (ATLAS_H, ATLAS_W, 4) uint8."""
    scale = fit_scale()
    out = np.zeros((ATLAS_H, ATLAS_W, 4), np.uint8)
    for t_i, tilt in enumerate(TILTS):
        for k in range(YAWS):
            i = t_i * YAWS + k
            x, y = frame_box(i)
            out[y:y + CELL_PX, x:x + CELL_PX] = render(k * 360.0 / YAWS, tilt, scale)
    return out


def steep_atlas() -> np.ndarray:
    """The steep tilts' frames, at the same scale as the first atlas' (ATLAS_H, ATLAS_W, 4): up 0..35, down 36..71."""
    scale = fit_scale()
    out = np.zeros((ATLAS_H, ATLAS_W, 4), np.uint8)
    for t_i, tilt in enumerate(STEEP_TILTS):
        for k in range(YAWS):
            x, y = frame_box(t_i * YAWS + k)
            out[y:y + CELL_PX, x:x + CELL_PX] = render(k * 360.0 / YAWS, tilt, scale)
    return out


def tga_rle(px: np.ndarray) -> bytes:
    """A 32-bit run-length encoded TGA (type 10) of RGBA pixels `px` (row 0 the top; stored bottom up), as the charms
    are: runs of one pixel repeated and raw packets, up to 128 each, never across a row."""
    h, w = px.shape[:2]
    head = struct.pack("<BBBHHBHHHHBB", 0, 0, 10, 0, 0, 0, 0, 0, w, h, 32, 8)
    bgra = np.ascontiguousarray(px[::-1][..., [2, 1, 0, 3]])
    rows = bgra.view(np.uint32).reshape(h, w)
    out = bytearray(head)
    for r in rows:
        raw = r.tobytes()
        i = 0
        while i < w:
            j = i + 1
            while j < w and j - i < 128 and r[j] == r[i]:
                j += 1
            if j - i >= 2:
                out.append(0x80 | (j - i - 1))
                out += raw[4 * i:4 * i + 4]
                i = j
                continue
            j = i + 1  # (a raw packet: till two alike in a row start a run)
            while j < w and j - i < 128 and not (j + 1 < w and r[j] == r[j + 1]):
                j += 1
            out.append(j - i - 1)
            out += raw[4 * i:4 * j]
            i = j
    return bytes(out)


def read_tga(path_or_bytes) -> np.ndarray:
    """RGBA pixels (row 0 the top) of an uncompressed (2) or run-length (10) 32-bit TGA."""
    data = path_or_bytes if isinstance(path_or_bytes, (bytes, bytearray)) else Path(path_or_bytes).read_bytes()
    idlen, kind = data[0], data[2]
    w, h = struct.unpack("<HH", data[12:16])
    assert data[16] == 32 and kind in (2, 10)
    pos = 18 + idlen
    if kind == 2:
        px = np.frombuffer(data[pos:pos + w * h * 4], np.uint8).reshape(h, w, 4)
    else:
        buf = bytearray()
        need = w * h * 4
        while len(buf) < need:
            c = data[pos]
            pos += 1
            k = (c & 0x7F) + 1
            if c & 0x80:
                buf += data[pos:pos + 4] * k
                pos += 4
            else:
                buf += data[pos:pos + 4 * k]
                pos += 4 * k
        px = np.frombuffer(bytes(buf), np.uint8).reshape(h, w, 4)
    px = px[..., [2, 1, 0, 3]]
    return px if data[17] & 0x20 else px[::-1]


def write(path: Path | None = None, steep_path: Path | None = None) -> Path:
    """Media/Arrow3D/Arrow3D.tga and Arrow3DSteep.tga (each rewritten only when it changed)."""
    path = path or ATLAS_FILE
    steep_path = steep_path or STEEP_FILE
    path.parent.mkdir(parents=True, exist_ok=True)
    for f, px in ((path, atlas()), (steep_path, steep_atlas())):
        data = tga_rle(px)
        if not f.exists() or f.read_bytes() != data:
            f.write_bytes(data)
    return path


# The arrow's colors (Arrow.lua's, SetVertexColor): the states the previews show
COLORS = {
    "on course": (0.45, 1, 0.45),
    "turn": (1, 1, 1),
    "behind you": (1, 0.45, 0.35),
    "jump": (1, 0.55, 0.1),
    "working": (0.6, 0.6, 0.6),
    "no route": (0.5, 0.5, 0.5),
    "flight / paused": (0.6, 0.8, 1),
    "shore": (0.35, 0.75, 1),
}


def preview(out_dir: Path) -> list[Path]:
    """Pictures to look at: every frame (sheet.png), the color states (colors.png) and a few mock-ups of the arrow
    by the directions over a made-up ground (mockup_*.png). Nothing from the game: the ground is a gradient."""
    from PIL import Image, ImageDraw

    out_dir.mkdir(parents=True, exist_ok=True)
    files = []
    at = atlas()
    used = at[:3 * YAWS // COLS * CELL_PX + CELL_PX]
    sheet = Image.new("RGBA", (COLS * CELL_PX, (3 * YAWS + COLS - 1) // COLS * CELL_PX), (52, 56, 62, 255))
    sheet.alpha_composite(Image.fromarray(np.ascontiguousarray(used[:sheet.height])))
    d = ImageDraw.Draw(sheet)
    for t_i, tilt in enumerate(TILTS):
        for k in range(YAWS):
            x, y = frame_box(t_i * YAWS + k)
            d.text((x + 3, y + 2), f"{k * 10}/{int(tilt):+d}", fill=(170, 170, 170, 255))
    p = out_dir / "sheet.png"
    sheet.save(p)
    files.append(p)

    def tinted(frame, rgb):
        f = frame.astype(float)
        f[..., :3] *= np.array(rgb)[None, None, :]
        return Image.fromarray(np.clip(f, 0, 255).astype(np.uint8))

    def cell(i):
        x, y = frame_box(i)
        return at[y:y + CELL_PX, x:x + CELL_PX]

    cols = Image.new("RGBA", (len(COLORS) * CELL_PX, 3 * CELL_PX + 20), (40, 44, 50, 255))
    d = ImageDraw.Draw(cols)
    for j, (name, rgb) in enumerate(COLORS.items()):
        d.text((j * CELL_PX + 4, 3 * CELL_PX + 4), name, fill=(220, 220, 220, 255))
        for t_i, yaw_k in enumerate((0, 4, 33)):
            cols.alpha_composite(tinted(cell(frame_index(yaw_k, 1 - t_i)), rgb), (j * CELL_PX, t_i * CELL_PX))
    p = out_dir / "colors.png"
    cols.save(p)
    files.append(p)

    # mock-ups: the arrow beside a directions panel over a made-up sky and ground
    W, H = 760, 300
    scenes = [("mockup_level_on_course.png", 0, 0, "on course", "Continue straight, then turn left in 120 yd"),
              ("mockup_turn_left.png", 6, 0, "turn", "Turn left in 20 yd"),
              ("mockup_uphill.png", 35, 1, "on course", "Slight right in 60 yd   12 yd up"),
              ("mockup_downhill_jump.png", 2, -1, "jump", "Jump down here (12 yd)"),
              ("mockup_behind.png", 18, 0, "behind you", "Turn around"),
              ("mockup_working.png", 0, 0, "working", "Working out the route...")]
    for name, yaw_k, tilt, state, text in scenes:
        yy = np.linspace(0, 1, H)[:, None, None]
        sky = np.array((120, 160, 205)) * (1 - yy) + np.array((190, 210, 225)) * yy
        ground = np.array((92, 110, 62)) * (1 - yy) + np.array((60, 74, 40)) * yy
        bg = np.where(yy < 0.45, sky, ground) * np.ones((1, W, 1))
        img = Image.fromarray(bg.astype(np.uint8), "RGB").convert("RGBA")
        panel = Image.new("RGBA", (380, 100), (0, 0, 0, 140))
        img.alpha_composite(panel, (200, 100))
        img.alpha_composite(Image.new("RGBA", (84, 100), (0, 0, 0, 140)), (116, 100))
        arrow = tinted(cell(frame_index(yaw_k, tilt)), COLORS[state]).resize((76, 76), Image.BILINEAR)
        img.alpha_composite(arrow, (120, 112))
        d = ImageDraw.Draw(img)
        d.text((210, 110), text, fill=(255, 209, 0, 255))
        d.text((210, 130), "toward Razor Hill", fill=(230, 230, 230, 255))
        d.text((210, 160), "Orgrimmar  840 yd  1 min 10 s", fill=(255, 255, 255, 255))
        d.text((10, 10), f"3D arrow: {state}, yaw {yaw_k * 10} deg, tilt {('up', 'level', 'down')[1 - tilt]}",
               fill=(20, 20, 20, 255))
        p = out_dir / name
        img.save(p)
        files.append(p)
    return files
