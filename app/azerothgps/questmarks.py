"""The map's quest turn-in mark, our own "?" (`agps questmarks`; 1.4.15, Kooki3z: "render the '?' icon to scale, looks
blurry right now"). The game's own (Interface\\GossipFrame\\ActiveQuestIcon) is 16 px art: the map draws it 16 px times
Icon size (20 at Medium, 24 at Large, 32 at Extra large), so the client blew it up by its LINEAR filter (nothing above
LINEAR may be asked: it crashes WoW Forever), and it blurred. Drawn here from numbers alone, nothing of the game's: a
gold "?" (lighter at the top) in a dark outline, as the game's quest marks look.

Media/QuestMarks/TurnIn_<px>.tga at each of ICON_PX pixels, drawn at that size (8 times over, averaged down: its edges
smooth, never resampled in the game), in the top-left corner of the smallest square power-of-two canvas that holds it
(as toolicons.py's); GPSFrame's G.OWN_ICON_ART picks the size nearest the mark's pixels on the screen (the map's own:
exactly one of these, on whole pixels) and shows only the drawing (SetTexCoord). Keep in step with G.OWN_ICON_ART's sizes.
"""
from __future__ import annotations

from pathlib import Path

import numpy as np

from .coast import RING_SIZES, tga_rgba

MARKS_DIR = Path(__file__).resolve().parents[2] / "addon" / "AzerothGPS" / "Media" / "QuestMarks"
ICON_PX = RING_SIZES  # (the map icons' sizes: 16 times each Icon size among them)
SUPER = 8  # (drawn this many times over each way, then averaged down)

TOP = (255, 236, 120)  # (the "?": its gold, lighter at the top)
BOTTOM = (240, 170, 0)
OUTLINE = (40, 22, 0)


def _centerline() -> list[tuple[float, float]]:
    """The "?"'s stroke (without its dot) as points in a 1 x 1 box, y down: the hook's arc from its left end over the
    top round to the right, then down to the stem's foot."""
    cx, cy, r = 0.5, 0.33, 0.19
    pts = []
    for i in range(25):  # (from 200 degrees, left and a little down, clockwise over the top to 35 degrees below right)
        a = np.radians(200 - i * (235 / 24))
        pts.append((cx + r * np.cos(a), cy - r * np.sin(a)))
    pts.append((0.5, 0.56))  # (the hook's tail in to the middle)
    pts.append((0.5, 0.66))  # (the stem's foot)
    return pts


def _distance(x: np.ndarray, y: np.ndarray, pts) -> np.ndarray:
    """Each grid point's distance to the polyline `pts`."""
    d = np.full(x.shape, np.inf)
    for (ax, ay), (bx, by) in zip(pts, pts[1:]):
        vx, vy = bx - ax, by - ay
        t = np.clip(((x - ax) * vx + (y - ay) * vy) / (vx * vx + vy * vy), 0, 1)
        d = np.minimum(d, np.hypot(x - (ax + t * vx), y - (ay + t * vy)))
    return d


def turnin(n: int) -> np.ndarray:
    """The "?", n x n RGBA."""
    m = n * SUPER
    g = (np.arange(m) + 0.5) / m
    x, y = g[None, :], g[:, None]
    stroke = _distance(x, y, _centerline())
    dot = np.hypot(x - 0.5, y - 0.83)
    half = 0.075  # (the stroke's half width)
    dot_r = 0.085
    edge = max(0.06, 1.2 / n)  # (the outline: at least a pixel and a bit, wherever it's drawn)
    fill = (stroke <= half) | (dot <= dot_r)
    line = (stroke <= half + edge) | (dot <= dot_r + edge)
    k = np.clip((y - 0.1) / 0.8, 0, 1)[..., None]
    gold = np.array(TOP, float) * (1 - k) + np.array(BOTTOM, float) * k
    rgb = np.zeros((m, m, 3))
    rgb[...] = OUTLINE
    rgb = np.where(fill[..., None], gold, rgb)
    a = line.astype(float)
    # averaged down, premultiplied (clear edges don't darken)
    pre = (rgb * a[..., None]).reshape(n, SUPER, n, SUPER, 3).mean(axis=(1, 3))
    alpha = a.reshape(n, SUPER, n, SUPER).mean(axis=(1, 3))
    out = np.zeros((n, n, 4), np.uint8)
    seen = alpha > 0
    out[..., :3][seen] = np.clip(pre[seen] / alpha[seen][:, None] + 0.5, 0, 255).astype(np.uint8)
    out[..., 3] = np.clip(alpha * 255 + 0.5, 0, 255).astype(np.uint8)
    return out


def canvas_side(n: int) -> int:
    """The square power-of-two canvas an n px drawing sits in (its top-left corner)."""
    pot = 1
    while pot < n:
        pot *= 2
    return pot


def on_canvas(n: int) -> np.ndarray:
    side = canvas_side(n)
    out = np.zeros((side, side, 4), np.uint8)
    out[:n, :n] = turnin(n)
    return out


def icon_file(n: int, marks_dir: Path | None = None) -> Path:
    return (marks_dir or MARKS_DIR) / f"TurnIn_{n}.tga"


def write(marks_dir: Path | None = None) -> list[Path]:
    """Every size (only files that changed rewritten; stale ones of ours removed). Returns the files."""
    marks_dir = marks_dir or MARKS_DIR
    marks_dir.mkdir(parents=True, exist_ok=True)
    keep = []
    for n in ICON_PX:
        f = icon_file(n, marks_dir)
        data = tga_rgba(on_canvas(n))
        if not f.exists() or f.read_bytes() != data:
            f.write_bytes(data)
        keep.append(f)
    for f in marks_dir.glob("*.tga"):
        if f not in keep:
            f.unlink()
    return keep


def preview(out_dir: Path, scale: int = 8) -> list[Path]:
    """Every size side by side, enlarged `scale` times on a dark and a light ground (PNG), to look at."""
    from PIL import Image
    out_dir.mkdir(parents=True, exist_ok=True)
    files = []
    for ground, name in (((30, 30, 34), "dark"), ((200, 190, 160), "light")):
        h = max(ICON_PX) + 4
        w = sum(ICON_PX) + 2 * (len(ICON_PX) + 1)
        sheet = np.zeros((h, w, 3), float)
        sheet[...] = ground
        x = 2
        for n in ICON_PX:
            art = turnin(n).astype(float)
            a = art[..., 3:] / 255
            sub = sheet[2:2 + n, x:x + n]
            sheet[2:2 + n, x:x + n] = sub * (1 - a) + art[..., :3] * a
            x += n + 2
        img = Image.fromarray(np.clip(sheet + 0.5, 0, 255).astype(np.uint8))
        img = img.resize((w * scale, h * scale), Image.NEAREST)
        p = out_dir / f"turnin_{name}.png"
        img.save(p)
        files.append(p)
    return files
