"""What's New's pictures (`agps whatsnew-art`): 1.4.10's (`--set 1.4.10`, the default, at the end: PANELS_SHOTS),
1.4.9's (`--set 1.4.9`: TATTOO_SHOTS, no longer shipped) and 1.4.3's (`--set 1.4.3`), kept for Options' and the
setup's center map cards.

1.4.3's: Kooki3z's two screenshots of the center map over Stormwind's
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


# 1.4.9's popup (Kooki3z 2026-12-07, approved from the preview: "everything else is good"): his two screenshots, the pink
# route on the map (Route color and First stop's raid icon) at the left and a map button's right-click settings panel
# at the top right, with our 3D arrow wearing a faction tattoo under the panel; one picture per tattoo (TATTOOS), the
# same but for the arrow's ink, so the popup's swap doesn't jump. Each in the top left of a CANVAS, like 1.4.3's.
TATTOO_PX = PX  # (512 x 352: as 1.4.3's, so it's shown at its own pixels in the popup)
TATTOO_NAME = "tattoo"  # (Media/WhatsNew/tattooHorde.tga and tattooAlliance.tga; WhatsNew.lua's W.IMAGE .. faction)
TATTOOS = ("Horde", "Alliance")  # (Media/ArrowTattoo/<faction>.tga's names, Arrow.lua's A.TATTOOS)
# (his screenshot, the box cropped from it): the map with the pink route, shrunk to the picture's height (never grown);
# the right-click panel at its own pixels, top right
TATTOO_SHOTS = {
    "route": ("01-route-color-pink-first-raid-icon.webp", (508, 0, 830, 488)),
    "panel": ("02-flight-masters-right-click-panel.png", (101, 16, 380, 243)),
}
TATTOO_FEATHER = (14, 6)  # (the map's edges fade over this many pixels, the panel's)
TATTOO_PANEL_AT = (2, 6)  # (the panel's gap from the picture's right edge, from its top)
TATTOO_SEED = 1490


def _feather(im: Image.Image, f: int) -> Image.Image:
    a = np.asarray(im.convert("RGBA"), np.float32).copy()
    h, w = a.shape[:2]
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    edge = np.minimum(np.minimum(xx, w - 1 - xx), np.minimum(yy, h - 1 - yy))
    a[..., 3] *= np.clip(edge / f, 0, 1)
    return Image.fromarray(a.astype(np.uint8), "RGBA")


def _tattooed_arrow(faction: str):
    """The 3D arrow, level and straight ahead, on-course green, with `faction`'s tattoo over it (the overlay atlas'
    same frame, as Arrow.lua draws it: never tinted), cut to its drawn pixels; None without the art."""
    from . import arrow3d
    media = Path(__file__).resolve().parents[2] / "addon" / "AzerothGPS" / "Media"
    base, ink = media / "Arrow3D" / "Arrow3D.tga", media / "ArrowTattoo" / f"{faction}.tga"
    if not (base.exists() and ink.exists()):
        return None
    x, y = arrow3d.frame_box(arrow3d.frame_index(0, 0))
    c = arrow3d.CELL_PX
    f = arrow3d.read_tga(base)[y:y + c, x:x + c].astype(np.float32)
    f[..., :3] *= np.array(ARROW_GREEN, np.float32)[None, None, :]
    a = Image.fromarray(np.clip(f, 0, 255).astype(np.uint8), "RGBA")
    a.alpha_composite(Image.fromarray(arrow3d.read_tga(ink)[y:y + c, x:x + c].astype(np.uint8), "RGBA"))
    return a.crop(a.getbbox())


def render_tattoo(faction: str, shots_dir: Path) -> Image.Image:
    """1.4.9's picture with `faction`'s tattoo on the arrow, TATTOO_PX."""
    w, h = TATTOO_PX
    rng = np.random.default_rng(TATTOO_SEED)  # (the backdrop: 1.4.3's look, its own seed)
    pic = _backdrop_seeded(w, h, rng)
    file, box = TATTOO_SHOTS["route"]
    with Image.open(shots_dir / file) as im:
        assert box[2] <= im.width and box[3] <= im.height, (file, im.size, box)
        part = im.convert("RGB").crop(box)
    mw = round(part.width * h / part.height)
    assert mw <= part.width  # (shrunk, never grown)
    pic.alpha_composite(_feather(part.resize((mw, h), Image.LANCZOS), TATTOO_FEATHER[0]), (0, 0))
    file, box = TATTOO_SHOTS["panel"]
    with Image.open(shots_dir / file) as im:
        assert box[2] <= im.width and box[3] <= im.height, (file, im.size, box)
        panel = im.convert("RGBA").crop(box)  # (its own pixels)
    px0 = w - panel.width - TATTOO_PANEL_AT[0]
    pic.alpha_composite(_feather(panel, TATTOO_FEATHER[1]), (px0, TATTOO_PANEL_AT[1]))
    arrow = _tattooed_arrow(faction)
    if arrow is not None:  # (its own pixels, centered under the panel)
        top = TATTOO_PANEL_AT[1] + panel.height
        pic.alpha_composite(arrow, (px0 + (panel.width - arrow.width) // 2, top + (h - top - arrow.height) // 2))
    return pic


def _backdrop_seeded(w: int, h: int, rng) -> Image.Image:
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


def write_tattoo(media: Path, shots_dir: Path) -> list[Path]:
    """Media/WhatsNew/tattooHorde.tga and tattooAlliance.tga: each picture in the top left of its canvas, RGBA."""
    out = []
    for faction in TATTOOS:
        canvas = Image.new("RGBA", CANVAS, (0, 0, 0, 0))
        canvas.paste(render_tattoo(faction, shots_dir), (0, 0))
        p = media / "WhatsNew" / f"{TATTOO_NAME}{faction}.tga"
        p.parent.mkdir(parents=True, exist_ok=True)
        canvas.save(p, compression=None)
        out.append(p)
    return out


# 1.4.10's popup (Kooki3z 2026-12-10, from the 1.4.9-style preview: "use the Saved Routes shot instead for the whats
# new, but use more of the screenshot to fill the space give each section a clear divide so it doesn't mesh together in
# 1 image"): three of his screenshots as three framed panels, the quest panel across the top, No-Go Areas and Saved
# Routes side by side under it. Each panel is a crop scaled down (never grown) to fill its cell edge to edge, framed in
# the GPS window's dark-and-gold border, with a dark gap between the cells (no feathering: the three never blend).
PANELS_PX = PX  # (512 x 352: as 1.4.9's, shown at its own pixels in the popup)
PANELS_NAME = "panels1410"  # (Media/WhatsNew/panels1410.tga; WhatsNew.lua's W.IMAGE)
# (his screenshot, the box cropped from it: left, top, right, bottom)
PANELS_SHOTS = {
    # the quest info panel (title, objectives, text) and the map's quest tooltip with its blue action lines
    "quest": ("questview.png", (56, 72, 628, 262)),
    # the no-go area and the route bending round it; the top edge under the route's coils (x ~380, y 40-122)
    "nogo": ("nogo.png", (196, 136, 812, 556)),
    # the Saved Routes popup: title, name box, Save Route, the saved route's row, Load / Rename / Delete
    "saved": ("savedroutes.png", (298, 6, 722, 306)),
}
# (the Saved Routes button's own tooltip lay over the popup's left edge, x 280-338, y 114-204, so its last letters stood
# in the crop: that strip is covered with the popup's own edge and empty list from just under it, x 296-340, the rows
# PANELS_PATCH_FROM, as tall as the tooltip; no feature's pixels are changed)
PANELS_PATCH = ("saved", (296, 112, 340, 207))
PANELS_PATCH_FROM = (212, 276)  # (the source rows, repeated as needed: under the tooltip, above Load)
PANELS_GAP = 3  # (the dark gap between cells and round the picture's edge)
PANELS_TOP_H = 168  # (the top row's cell height; the bottom row takes the rest)
PANELS_GAP_COLOR = (10, 10, 12, 255)
PANELS_FRAME = ((96, 74, 34, 255), (200, 164, 84, 255))  # (the border's outer dark gold, inner gold line)


def _panel_shot(shots_dir: Path, key: str) -> Image.Image:
    file, box = PANELS_SHOTS[key]
    with Image.open(shots_dir / file) as im:
        assert box[0] >= 0 and box[1] >= 0 and box[2] <= im.width and box[3] <= im.height, (file, im.size, box)
        im = im.convert("RGB")
    if PANELS_PATCH[0] == key:
        x0, y0, x1, y1 = PANELS_PATCH[1]
        f0, f1 = PANELS_PATCH_FROM
        y = y0
        while y < y1:
            n = min(f1 - f0, y1 - y)
            im.paste(im.crop((x0, f0, x1, f0 + n)), (x0, y))
            y += n
    return im.crop(box)


def _framed(part: Image.Image, w: int, h: int) -> Image.Image:
    """`part` scaled to cover a w x h cell (cut to the cell's shape round its center; shrunk, never grown), with a
    2-pixel border: dark gold outside, a gold line inside."""
    s = max(w / part.width, h / part.height)
    assert s <= 1.0 + 1e-9, (part.size, w, h)  # (shrunk, never grown)
    rw, rh = max(w, round(part.width * s)), max(h, round(part.height * s))
    im = part.resize((rw, rh), Image.LANCZOS)
    x0, y0 = (rw - w) // 2, (rh - h) // 2
    im = im.crop((x0, y0, x0 + w, y0 + h)).convert("RGBA")
    d = ImageDraw.Draw(im)
    d.rectangle([0, 0, w - 1, h - 1], outline=PANELS_FRAME[0])
    d.rectangle([1, 1, w - 2, h - 2], outline=PANELS_FRAME[1])
    return im


def panel_cells() -> dict[str, tuple[int, int, int, int]]:
    """Each panel's cell in the picture (left, top, width, height): the quest panel across the top, No-Go Areas and
    Saved Routes under it, their widths split so each crop fills its cell at about its own shape."""
    w, h = PANELS_PX
    g = PANELS_GAP
    top_h = PANELS_TOP_H
    bh = h - top_h - 3 * g
    inner = w - 3 * g
    # (the bottom row's split: each cell's width in proportion to its crop's shape at the row's height)
    an = [(PANELS_SHOTS[k][1][2] - PANELS_SHOTS[k][1][0]) / (PANELS_SHOTS[k][1][3] - PANELS_SHOTS[k][1][1])
          for k in ("nogo", "saved")]
    nw = round(inner * an[0] / (an[0] + an[1]))
    return {
        "quest": (g, g, w - 2 * g, top_h),
        "nogo": (g, 2 * g + top_h, nw, bh),
        "saved": (2 * g + nw, 2 * g + top_h, inner - nw, bh),
    }


def render_panels(shots_dir: Path) -> Image.Image:
    """1.4.10's picture, PANELS_PX: the three framed panels on a dark ground."""
    pic = Image.new("RGBA", PANELS_PX, PANELS_GAP_COLOR)
    for key, (x, y, cw, ch) in panel_cells().items():
        pic.alpha_composite(_framed(_panel_shot(shots_dir, key), cw, ch), (x, y))
    return pic


def write_panels(media: Path, shots_dir: Path) -> list[Path]:
    """Media/WhatsNew/panels1410.tga: the picture in the top left of its CANVAS, RGBA, 32-bit."""
    canvas = Image.new("RGBA", CANVAS, (0, 0, 0, 0))
    canvas.paste(render_panels(shots_dir), (0, 0))
    p = media / "WhatsNew" / f"{PANELS_NAME}.tga"
    p.parent.mkdir(parents=True, exist_ok=True)
    canvas.save(p, compression=None)
    return [p]


if __name__ == "__main__":
    import sys
    root = Path(__file__).resolve().parents[2]
    for p in write(root / "addon" / "AzerothGPS" / "Media", Path(sys.argv[1])):
        print(p)
