"""Arrow tattoos (1.4.9, Kooki3z: "a dropdown for the directions arrow that puts a faction tattoo on it", Horde or
Alliance; Options > Directions' Arrow tattoo, `arrowTattoo`). The emblems are the game client's own faction logos
(Kooki3z picked them from candidates, 2026-12-07), copied from the client into app/art/arrow-tattoos/ as the bake source
(LOGOS: the Horde's Interface\\Timer\\Horde-Logo, the Alliance's Interface\\PVPRankBadges\\PVPRankAlliance), their
emblem shape (the Horde's red, the Alliance's gold lion and scrollwork; not the blue shield) as black ink at INK_ALPHA,
the faded opacity of Kooki3z's own drawings. Those (app/art/arrow-tattoos/arrow_<faction>.png: frame 36, level and
straight ahead, 4x nearest-neighbor, its gray times WORKING_GRAY, the emblem painted on in faded black ink; divided by
that same base, made again here from render(0, 0), they leave his ink) stay as the look reference: each logo is placed
where his emblem is on frame 36, as tall, centered on it (reference_ink, ink_map). That ink is put on the arrowhead's
top facets in the model's own (x, y) and on the notch's two walls (the tail's faces seen from behind), so every frame
draws it where those faces are, in their perspective, hidden where they are (a steep frame's underside). Drawn by
arrow3d.py's own projection and rasterizer at the arrow's own resolution, from `agps arrow3d`.

Drawn as an overlay, not baked into copies of the arrow: the ink is black, and black under the arrow's tint
(SetVertexColor multiplies) is the same black, so a baked copy would look exactly as the overlay over the tinted arrow
does; the overlay is far smaller (clear but for the ink) and the arrow's own atlases stay as they are. The overlay is
never tinted: the ink reads the same on every state color. Overlay atlases match the arrow's frame for frame (same
cells, Arrow.lua's A.Arrow3DCoords and SetRotation for both): Media/ArrowTattoo/<Faction>.tga and <Faction>Steep.tga.
The 3D arrow only (Kooki3z: "no need for classic arrow, no tattoo option for that"): with Classic picked the option is
grayed out and nothing is drawn.
"""
from __future__ import annotations

from pathlib import Path

import numpy as np

from .arrow3d import (ADDON_DIR, CAMERA_DIST, CELL_PX, COLORS, COLS, FACES, ROWS, SS, STEEP_TILTS,
                      TILTS, VERTS, YAWS, _camera, _fill_tri, _outward, _rot, _tris, atlas, fit_scale, frame_box,
                      frame_index, project, render, tga_rle)

TATTOO_SRC_DIR = Path(__file__).resolve().parents[1] / "art" / "arrow-tattoos"
TATTOO_DIR = ADDON_DIR / "Media" / "ArrowTattoo"
TATTOOS = {"horde": "Horde", "alliance": "Alliance"}  # (Arrow.lua's A.TATTOOS: the saved value, the files' name)
# the client's logos (file, its path in the client, fileID), and how their emblem is told from the rest: "red" (the
# Horde's), "gold" (the Alliance's lion and scrollwork, not its blue shield)
LOGOS = {"horde": ("client_horde-logo.png", "Interface\\Timer\\Horde-Logo", 516953, "red"),
         "alliance": ("client_alliance-logo.png", "Interface\\PVPRankBadges\\PVPRankAlliance", 136781, "gold")}
INK_ALPHA = 0.52  # (the ink's opacity at its darkest: Kooki3z's drawings', 1 - painted / base)
WORKING_GRAY = 0.6  # (the reference's base: frame 36's gray times this)
REF_UP = 4  # (the reference's pixels per atlas pixel)
INK_UP = 16  # (the logo's ink drawn this many pixels per atlas pixel on frame 36, the decal read from it)
INK_MIN = 0.06  # (less than this off the base is rounding in the reference, not ink)
INK_BASE_MIN = 12  # (the base's gray under this, the outline: no ink read there)
REF_INK_LINE = 0.15  # (the reference's ink at least this: its emblem's box)
DECAL_UNITS = 0.0025  # (the decal's grid in model units)
DECAL_BOX = (-0.85, 0.85, -0.75, 1.05)  # (x from, x to, y from, y to: round the arrowhead's top)
TOP = [i for i, (_, part) in enumerate(FACES) if part == 0]
# The overlay atlases at the arrow's own resolution (Kooki3z 2026-12-07, half of it looked blurry): INK_CELL_PX cells,
# the same COLS x ROWS (so the same texture coordinates frame for frame).
INK_DOWN = 1
INK_CELL_PX = CELL_PX // INK_DOWN
INK_ATLAS_W, INK_ATLAS_H = COLS * INK_CELL_PX, ROWS * INK_CELL_PX


def tattoo_source(faction: str) -> np.ndarray:
    """Kooki3z's reference drawing's RGBA (512, 512, 4) uint8."""
    from PIL import Image

    return np.asarray(Image.open(TATTOO_SRC_DIR / f"arrow_{faction}.png").convert("RGBA"))


def tattoo_base() -> np.ndarray:
    """The plain base the reference was painted on: frame 36 (render(0, 0)) REF_UP x nearest, gray times WORKING_GRAY."""
    f = render(0.0, 0.0).astype(float)
    f[..., :3] *= WORKING_GRAY
    return np.repeat(np.repeat(f, REF_UP, 0), REF_UP, 1)


def reference_ink(faction: str) -> np.ndarray:
    """Kooki3z's drawing's ink opacity (0..1) on its pixels: 1 - painted / base where the arrow is opaque."""
    src, base = tattoo_source(faction).astype(float), tattoo_base()
    b, s = base[..., :3].mean(axis=2), src[..., :3].mean(axis=2)
    ok = (base[..., 3] >= 250) & (b >= INK_BASE_MIN)
    ink = np.where(ok, 1.0 - s / np.maximum(b, 1.0), 0.0)
    ink = np.clip(ink, 0.0, 1.0)
    ink[ink < INK_MIN] = 0.0
    return ink


def logo_mask(faction: str) -> np.ndarray:
    """The client logo's emblem (0..1) on its own pixels: its red (the Horde's) or gold (the Alliance's) parts."""
    from PIL import Image

    name, _, _, kind = LOGOS[faction]
    px = np.asarray(Image.open(TATTOO_SRC_DIR / name).convert("RGBA")).astype(float)
    r, g, b, a = (px[..., i] for i in range(4))
    m = np.clip(((r - np.maximum(g, b)) if kind == "red" else (np.minimum(r, g) - b)) - 25, 0, 50) / 50
    return m * a / 255


def emblem_box(faction: str) -> tuple[float, float, float]:
    """Kooki3z's emblem on frame 36 (center x, center y, height) in atlas pixels."""
    ys, xs = np.nonzero(reference_ink(faction) >= REF_INK_LINE)
    return ((xs.min() + xs.max() + 1) / 2 / REF_UP, (ys.min() + ys.max() + 1) / 2 / REF_UP,
            (ys.max() - ys.min() + 1) / REF_UP)


def ink_map(faction: str) -> np.ndarray:
    """The ink's opacity (0..1) on frame 36, INK_UP pixels per atlas pixel: the logo's emblem as tall as Kooki3z's and
    centered on it, its own proportions kept, black at INK_ALPHA."""
    from PIL import Image

    m = logo_mask(faction)
    ys, xs = np.nonzero(m > 0.05)
    crop = m[ys.min():ys.max() + 1, xs.min():xs.max() + 1]
    cx, cy, ht = (v * INK_UP for v in emblem_box(faction))
    k = ht / crop.shape[0]
    w, h = max(1, int(round(crop.shape[1] * k))), max(1, int(round(ht)))
    big = Image.fromarray((crop * 255).astype(np.uint8), "L").resize((w, h), Image.LANCZOS)
    n = CELL_PX * INK_UP
    out = np.zeros((n, n))
    x0, y0 = int(round(cx - w / 2)), int(round(cy - h / 2))
    out[y0:y0 + h, x0:x0 + w] = np.clip(np.asarray(big).astype(float) / 255, 0, 1)
    return out * INK_ALPHA


def _bilinear(img: np.ndarray, x: np.ndarray, y: np.ndarray) -> np.ndarray:
    """img (h, w) at pixel coordinates x, y (pixel i's middle at i), 0 outside."""
    h, w = img.shape
    x0, y0 = np.floor(x).astype(int), np.floor(y).astype(int)
    fx, fy = x - x0, y - y0
    out = np.zeros(x.shape)
    for dy, wy in ((0, 1 - fy), (1, fy)):
        for dx, wx in ((0, 1 - fx), (1, fx)):
            xi, yi = x0 + dx, y0 + dy
            ok = (xi >= 0) & (xi < w) & (yi >= 0) & (yi < h)
            v = np.zeros(x.shape)
            v[ok] = img[yi[ok], xi[ok]]
            out += v * wx * wy
    return out


def _top_height(x: np.ndarray, y: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """The top facets' height z at model (x, y), and whether (x, y) is on the top at all."""
    z = np.full(x.shape, np.nan)
    for i in TOP:
        a, b, c = (VERTS[k] for k in FACES[i][0])
        det = (b[1] - c[1]) * (a[0] - c[0]) + (c[0] - b[0]) * (a[1] - c[1])
        w0 = ((b[1] - c[1]) * (x - c[0]) + (c[0] - b[0]) * (y - c[1])) / det
        w1 = ((c[1] - a[1]) * (x - c[0]) + (a[0] - c[0]) * (y - c[1])) / det
        w2 = 1 - w0 - w1
        on = (w0 >= -1e-9) & (w1 >= -1e-9) & (w2 >= -1e-9) & np.isnan(z)
        z[on] = (w0 * a[2] + w1 * b[2] + w2 * c[2])[on]
    return z, ~np.isnan(z)


# The notch's walls (the tail's two faces under the top's back edges, seen from behind): the source's ink runs onto them,
# so they take it too. Each face index: its corners (tip top, notch top, notch under, tip under), read on a grid of
# (s from the wing tip to the notch, v from the top edge down) WALL_GRID big.
WALLS = {6: (1, 3, 7, 5), 7: (2, 3, 7, 6)}
WALL_GRID = (256, 48)


def _source_ink_at(pts: np.ndarray, ink: np.ndarray) -> np.ndarray:
    """The source's ink where frame 36 (level, straight ahead) draws model points `pts` (..., 3)."""
    cam, at = _camera()
    c = (pts @ _rot(0.0, 0.0).T - at) @ cam.T
    depth = -c[..., 2]
    sx = c[..., 0] * CAMERA_DIST / depth
    sy = c[..., 1] * CAMERA_DIST / depth
    scale = fit_scale()
    px = (CELL_PX / 2 + sx * scale) * INK_UP - 0.5  # (the ink map's pixel coordinates, a pixel's middle at its index)
    py = (CELL_PX / 2 - sy * scale) * INK_UP - 0.5
    return _bilinear(ink, px, py)


def _wall_point(w, s_, v_):
    t0, t1, b1, b0 = (VERTS[k] for k in w)
    top = t0[None] + (t1 - t0)[None] * s_[..., None]
    bot = b0[None] + (b1 - b0)[None] * s_[..., None]
    return top + (bot - top) * v_[..., None]


def decal(faction: str) -> dict:
    """The ink on the arrowhead read from the source where frame 36 draws each point: "top", the top facets' by the
    model's (x, y) (rows by y from DECAL_BOX's top, columns by x), and "walls", each notch wall's by (s, v) (WALLS)."""
    ink = ink_map(faction)
    x0, x1, y0, y1 = DECAL_BOX
    xs = np.arange(x0, x1, DECAL_UNITS) + DECAL_UNITS / 2
    ys = np.arange(y1, y0, -DECAL_UNITS) - DECAL_UNITS / 2
    X, Y = np.meshgrid(xs, ys)
    Z, on = _top_height(X, Y)
    top = _source_ink_at(np.stack([X, Y, np.nan_to_num(Z)], axis=-1), ink)
    top[~on] = 0.0
    ns_, nv = WALL_GRID
    S_, V = np.meshgrid((np.arange(ns_) + 0.5) / ns_, (np.arange(nv) + 0.5) / nv)
    walls = {i: _source_ink_at(_wall_point(w, S_, V), ink) for i, w in WALLS.items()}
    return {"top": top, "walls": walls}


def _decal_at(dec: dict, x: np.ndarray, y: np.ndarray) -> np.ndarray:
    x0, _, _, y1 = DECAL_BOX
    return _bilinear(dec["top"], (x - x0) / DECAL_UNITS - 0.5, (y1 - y) / DECAL_UNITS - 0.5)


def _wall_at(dec: dict, idx: int, model: np.ndarray) -> np.ndarray:
    """A notch wall's ink at model points on it."""
    t0, t1, b1, b0 = (VERTS[k] for k in WALLS[idx])
    s_ = np.clip((model[:, 0] - t0[0]) / (t1[0] - t0[0]), 0, 1)
    zt = t0[2] + (t1[2] - t0[2]) * s_
    zb = b0[2] + (b1[2] - b0[2]) * s_
    v_ = np.clip((zt - model[:, 2]) / np.maximum(zt - zb, 1e-9), 0, 1)
    ns_, nv = WALL_GRID
    return _bilinear(dec["walls"][idx], s_ * ns_ - 0.5, v_ * nv - 0.5)


def render_ink(yaw_deg: float, tilt_deg: float, decals: list, scale: float | None = None) -> list:
    """Each decal's ink for one frame: (INK_CELL_PX, INK_CELL_PX, 4) uint8 each, black with the ink's opacity, only
    where the arrowhead's top (and the notch's walls) is seen (the same faces, depths and supersampling as render, then INK_DOWN times
    smaller)."""
    scale = scale or fit_scale()
    n = CELL_PX * SS
    xy, depth, cpts = project(yaw_deg, tilt_deg)
    sx = n / 2 + xy[:, 0] * scale * SS
    sy = n / 2 - xy[:, 1] * scale * SS
    rot = _camera()[0] @ _rot(yaw_deg, tilt_deg)
    ids = np.full((n, n), -1.0)
    zbuf = np.full((n, n), np.inf)
    seen = {}
    for idx, (poly, part) in enumerate(FACES):
        nrm = rot @ _outward(poly)
        seen[idx] = float(nrm @ -cpts[list(poly)].mean(axis=0)) > 0
        if not seen[idx]:
            continue
        for a, b, c in _tris(poly):
            _fill_tri(ids, zbuf, (sx[a], sy[a], depth[a]), (sx[b], sy[b], depth[b]), (sx[c], sy[c], depth[c]), idx)
    cam, at = _camera()
    m = _rot(yaw_deg, tilt_deg)
    X, Y = np.meshgrid(np.arange(n) + 0.5, np.arange(n) + 0.5)
    ray = np.stack([(X - n / 2) / (scale * SS) / CAMERA_DIST, -(Y - n / 2) / (scale * SS) / CAMERA_DIST,
                    -np.ones_like(X)], axis=-1)
    fine = [np.zeros((n, n)) for _ in decals]
    for idx in TOP + list(WALLS):
        if not seen[idx]:
            continue
        mask = ids == idx
        if not mask.any():
            continue
        p = cpts[list(FACES[idx][0])]
        nc = np.cross(p[1] - p[0], p[2] - p[0])
        r = ray[mask]
        t = (nc @ p[0]) / (r @ nc)
        model = ((r * t[:, None]) @ cam + at) @ m
        for k, dec in enumerate(decals):
            fine[k][mask] = _wall_at(dec, idx, model) if idx in WALLS else _decal_at(dec, model[:, 0], model[:, 1])
    out = []
    for f in fine:
        a = f.reshape(INK_CELL_PX, SS * INK_DOWN, INK_CELL_PX, SS * INK_DOWN).mean(axis=(1, 3))
        px = np.zeros((INK_CELL_PX, INK_CELL_PX, 4), np.uint8)
        px[..., 3] = np.clip(np.round(np.clip(a, 0, 1) * 31) * 8.23, 0, 255).astype(np.uint8)  # (steps of 8: runs)
        out.append(px)
    return out


def ink_box(i: int) -> tuple[int, int]:
    """(x, y) of frame i's cell in an overlay atlas, top left (frame_box at INK_CELL_PX)."""
    return (i % COLS) * INK_CELL_PX, (i // COLS) * INK_CELL_PX


def tattoo_atlases(factions=None) -> dict:
    """{faction: (atlas, steep atlas)}: the ink of every frame of Arrow3D.tga and Arrow3DSteep.tga, in the same cells."""
    factions = list(factions or TATTOOS)
    decals = [decal(f) for f in factions]
    scale = fit_scale()
    main = [np.zeros((INK_ATLAS_H, INK_ATLAS_W, 4), np.uint8) for _ in factions]
    steep = [np.zeros((INK_ATLAS_H, INK_ATLAS_W, 4), np.uint8) for _ in factions]
    c = INK_CELL_PX
    for t_i, tilt in enumerate(TILTS):
        for k in range(YAWS):
            x, y = ink_box(t_i * YAWS + k)
            for j, px in enumerate(render_ink(k * 360.0 / YAWS, tilt, decals, scale)):
                main[j][y:y + c, x:x + c] = px
    for t_i, tilt in enumerate(STEEP_TILTS):
        for k in range(YAWS):
            x, y = ink_box(t_i * YAWS + k)
            for j, px in enumerate(render_ink(k * 360.0 / YAWS, tilt, decals, scale)):
                steep[j][y:y + c, x:x + c] = px
    return {f: (main[j], steep[j]) for j, f in enumerate(factions)}


def tattoo_files(faction: str) -> tuple[Path, Path]:
    """Media/ArrowTattoo/<Faction>.tga and <Faction>Steep.tga."""
    name = TATTOOS[faction]
    return (TATTOO_DIR / f"{name}.tga", TATTOO_DIR / f"{name}Steep.tga")


def write_tattoos(out_dir: Path | None = None) -> list[Path]:
    """Every faction's two overlays (each rewritten only when it changed)."""
    out = []
    for faction, (main, steep) in tattoo_atlases().items():
        files = tattoo_files(faction)
        if out_dir is not None:
            files = tuple(out_dir / f.name for f in files)
        files[0].parent.mkdir(parents=True, exist_ok=True)
        for f, px in zip(files, (main, steep)):
            data = tga_rle(px)
            if not f.exists() or f.read_bytes() != data:
                f.write_bytes(data)
            out.append(f)
    return out


# the states the tattoo previews show (Arrow.lua's colors)
TATTOO_PREVIEW_STATES = {"green (on course)": COLORS["on course"], "white (turn)": COLORS["turn"],
                         "red (behind you)": COLORS["behind you"], "gray (working out)": COLORS["working"],
                         "blue (flight / paused)": COLORS["flight / paused"]}
TATTOO_PREVIEW_ANGLES = ((0, 0), (4, 1), (31, -1))  # (yaw step, tilt): straight level, 40 left nose up, 50 right down


def _over(dst: np.ndarray, src: np.ndarray) -> np.ndarray:
    """src (RGBA uint8) over dst (RGBA float 0..255)."""
    a = src[..., 3:4].astype(float) / 255.0
    out = dst.copy()
    out[..., :3] = src[..., :3] * a + dst[..., :3] * (1 - a)
    out[..., 3:4] = 255 * (a + dst[..., 3:4] / 255.0 * (1 - a))
    return out


PREVIEW_SIZES = (58, 128)  # (the arrow's size in game: the default arrowPx, and the largest, the atlas 1:1)


def tattoo_preview(out_dir: Path) -> list[Path]:
    """Sheets to look at, one per tattoo (and none): the 3D arrow in TATTOO_PREVIEW_STATES' colors at
    TATTOO_PREVIEW_ANGLES at each of PREVIEW_SIZES as drawn in the game (never scaled up: the default size by area, the
    largest pixel for pixel), then a row straight ahead at the atlas' own pixels 2x nearest-neighbor, to check the
    detail. Over a mid gray."""
    from PIL import Image, ImageDraw

    out_dir.mkdir(parents=True, exist_ok=True)
    at = atlas()
    inks = tattoo_atlases()
    pad, lab = 10, 14
    states = list(TATTOO_PREVIEW_STATES.items())
    files = []

    def tinted(px, rgb):
        f = px.astype(float)
        f[..., :3] *= np.array(rgb)[None, None, :]
        return np.clip(f, 0, 255).astype(np.uint8)

    def cell(i, rgb, faction):
        fx, fy = frame_box(i)
        img = _over(np.zeros((CELL_PX, CELL_PX, 4)), tinted(at[fy:fy + CELL_PX, fx:fx + CELL_PX], rgb))
        if faction:
            ix, iy = ink_box(i)
            img = _over(img, inks[faction][0][iy:iy + INK_CELL_PX, ix:ix + INK_CELL_PX])
        return Image.fromarray(np.clip(img, 0, 255).astype(np.uint8), "RGBA")

    big = 2 * CELL_PX
    for faction in [None] + list(TATTOOS):
        W = pad + len(states) * (max(PREVIEW_SIZES[-1], big) + pad)
        H = 24 + sum(lab + len(TATTOO_PREVIEW_ANGLES) * (n + 4) + pad for n in PREVIEW_SIZES) + lab + big + pad
        sheet = Image.new("RGBA", (W, H), (70, 74, 80, 255))
        d = ImageDraw.Draw(sheet)
        d.text((pad, 4), f"3D arrow, tattoo: {TATTOOS.get(faction, 'None')}", fill=(240, 240, 240, 255))
        y = 24
        col = max(PREVIEW_SIZES[-1], big) + pad
        for n in PREVIEW_SIZES:
            d.text((pad, y), f"{n} px, as in the game" + (" (default size)" if n == 58 else " (largest size, 1:1)"),
                   fill=(240, 240, 240, 255))
            y += lab
            for r, (yaw_k, tilt) in enumerate(TATTOO_PREVIEW_ANGLES):
                for j, (name, rgb) in enumerate(states):
                    pic = cell(frame_index(yaw_k, tilt), rgb, faction)
                    if n != CELL_PX:
                        pic = pic.resize((n, n), Image.BOX)
                    sheet.alpha_composite(pic, (pad + j * col, y))
                y += n + 4
            y += pad
        d.text((pad, y), "2x nearest-neighbor of the atlas' own pixels, straight ahead and level: "
               + ", ".join(n for n, _ in states), fill=(240, 240, 240, 255))
        y += lab
        for j, (name, rgb) in enumerate(states):
            sheet.alpha_composite(cell(frame_index(0, 0), rgb, faction).resize((big, big), Image.NEAREST),
                                  (pad + j * col, y))
        p = out_dir / f"3d_{faction or 'none'}.png"
        sheet.save(p)
        files.append(p)
    return files
