"""What's New's pictures for 1.4.3 (`agps whatsnew-art`): Kooki3z's two screenshots of the center map over Stormwind's
Trade District, the 3D direction arrow beside them.

Media/WhatsNew/centerMap.tga (shown normally) and centerMapArt.tga (shown while "Faint map art under the center map"
is ticked) are cropped from his own screenshots (Kooki3z 2026-11-29, "use these 2": the center map held in game, north
up, a route going north-west; one with the faint map art off, one with it on). The fifth exception in CLAUDE.md's
rules; the screenshots themselves stay out of git (`--shots`: the folder they're in). Both crops are the same size round the player's arrow
(SHOTS: the boxes), at the same scale, so swapping them doesn't jump; their edges fade into a soft backdrop
made from numbers, and the 3D arrow (a frame of our own Media/Arrow3D/Arrow3D.tga, arrow3d.py's, in its on-course green)
stands on that backdrop to the right. Each picture's pixels (PX) in the top left of a power-of-two canvas (CANVAS), as
WhatsNew.lua's W.IMAGE_PX / W.IMAGE_CANVAS say.
"""
from __future__ import annotations

from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFilter

PX = (512, 352)  # (the picture: his crops are taller than wide, at about 0.62 of their pixels)
CANVAS = (512, 512)  # (its TGA: a power of two each way)
NAME = "centerMap"
# The picture's name: (his screenshot, the box cropped from it: left, top, right, bottom), faint art off, then on. His
# two crops differ in size; the same scale, the "on" one's map 50, 14 pixels right and down of the "off" one's
# (matched on the outlines and icons), so these boxes are the same ground round the player, the whole map's outlines.
SHOTS = {
    NAME: ("whatsnew-faint-art-off.png", (0, 25, 570, 595)),
    NAME + "Art": ("whatsnew-faint-art-on.webp", (50, 39, 620, 609)),
}
SHOT_X = 4  # (the crop's left edge in the picture)
FEATHER = 20  # (its edges fade into the backdrop over this many pixels)
ARROW_PX = 128  # (the 3D arrow beside it: its own frame's pixels)
ARROW_GREEN = (0.45, 1, 0.45)  # (Arrow.lua's on-course color, arrow3d.COLORS)
SEED = 1430


def _backdrop(w: int, h: int) -> Image.Image:
    """A soft, out-of-focus dusk made from numbers: dark blue-gray stone, blotches, a vignette."""
    rng = np.random.default_rng(SEED)
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    img = np.ones((h, w, 3), np.float32) * np.array([44, 52, 66], np.float32)
    blot = Image.new("L", (w, h), 128)
    d = ImageDraw.Draw(blot)
    for _ in range(60):
        cx, cy, r = rng.uniform(0, w), rng.uniform(0, h), rng.uniform(8, 30)
        d.ellipse([cx - r, cy - r * 0.6, cx + r, cy + r * 0.6], fill=int(rng.uniform(100, 160)))
    blot = np.asarray(blot.filter(ImageFilter.GaussianBlur(10)), np.float32) / 128.0
    img = img * blot[..., None]
    v = ((xx - w / 2) / (w / 2)) ** 2 + ((yy - h / 2) / (h / 2)) ** 2
    img = img * (1 - 0.35 * np.clip(v, 0, 1))[..., None]
    return Image.fromarray(np.clip(img, 0, 255).astype(np.uint8), "RGB").convert("RGBA")


def _arrow3d():
    """The 3D arrow, level and straight ahead, tinted on-course green, as RGBA; None without its art."""
    from . import arrow3d
    tga = Path(__file__).resolve().parents[2] / "addon" / "AzerothGPS" / "Media" / "Arrow3D" / "Arrow3D.tga"
    if not tga.exists():
        return None
    at = arrow3d.read_tga(tga)
    x, y = arrow3d.frame_box(arrow3d.frame_index(0, 0))
    f = at[y:y + arrow3d.CELL_PX, x:x + arrow3d.CELL_PX].astype(np.float32)
    f[..., :3] *= np.array(ARROW_GREEN, np.float32)[None, None, :]
    return Image.fromarray(np.clip(f, 0, 255).astype(np.uint8), "RGBA")


def crop(shot: Path, box: tuple[int, int, int, int]) -> Image.Image:
    """The screenshot's `box`, scaled to the picture's height, its edges feathered."""
    with Image.open(shot) as im:
        im = im.convert("RGB")
        x0, y0, x1, y1 = box
        assert x0 >= 0 and y0 >= 0 and x1 <= im.width and y1 <= im.height, (shot, im.size, box)
        part = im.crop(box)
        cw, ch = x1 - x0, y1 - y0
    h = PX[1]
    w = round(cw * h / ch)
    part = part.resize((w, h), Image.LANCZOS).convert("RGBA")
    a = np.asarray(part, np.float32).copy()
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    edge = np.minimum(np.minimum(xx, w - 1 - xx), np.minimum(yy, h - 1 - yy))
    a[..., 3] = 255 * np.clip(edge / FEATHER, 0, 1)
    return Image.fromarray(a.astype(np.uint8), "RGBA")


def render(name: str, shots_dir: Path) -> Image.Image:
    """Picture `name` (centerMap or centerMapArt), PX: its crop on the backdrop, the 3D arrow beside it."""
    file, box = SHOTS[name]
    pic = _backdrop(*PX)
    part = crop(shots_dir / file, box)
    pic.alpha_composite(part, (SHOT_X, 0))
    arrow = _arrow3d()
    if arrow is not None:
        left = SHOT_X + part.width
        side = ARROW_PX
        a = arrow.resize((side, side), Image.LANCZOS)
        pic.alpha_composite(a, (int(left + (PX[0] - left - side) / 2), (PX[1] - side) // 2))
    return pic


def write(media: Path, shots_dir: Path) -> list[Path]:
    """Media/WhatsNew/centerMap.tga and centerMapArt.tga: each picture in the top left of its canvas, RGBA, 32-bit."""
    out = []
    for name in SHOTS:
        canvas = Image.new("RGBA", CANVAS, (0, 0, 0, 0))
        canvas.paste(render(name, shots_dir).convert("RGBA"), (0, 0))
        p = media / "WhatsNew" / f"{name}.tga"
        p.parent.mkdir(parents=True, exist_ok=True)
        canvas.save(p, compression=None)
        out.append(p)
    return out


if __name__ == "__main__":
    import sys
    root = Path(__file__).resolve().parents[2]
    for p in write(root / "addon" / "AzerothGPS" / "Media", Path(sys.argv[1])):
        print(p)
