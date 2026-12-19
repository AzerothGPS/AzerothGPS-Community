"""The map's quest turn-in mark, our own "?" (`agps questmarks`; 1.4.15, Kooki3z: "render the '?' icon to scale, looks
blurry right now"). The game's own (Interface\\GossipFrame\\ActiveQuestIcon) is 16 px art: the map draws it 16 px times
Icon size (20 at Medium, 24 at Large, 32 at Extra large), so the client blew it up by its LINEAR filter (nothing above
LINEAR may be asked: it crashes WoW Forever), and it blurred. Drawn here from numbers alone, nothing of the game's: a
gold "?" (lighter at the top) in a dark outline, as the game's quest marks look. 1.4.16 (Kooki3z: "make our quest turn
in icon closer to this", the game's and Questie's "?"): a bold round hook, a short leaning stem and a round dot, bright
yellow deepening to orange gold, a thin near-black outline; hinted to whole pixels, the smallest sizes drawn by hand.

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

# The "?"'s colors, as the game's quest marks (its own ActiveQuestIcon and Questie's): a bright yellow lighter at the
# top, deepening to an orange gold down the stem; the dot bright again; a thin near-black outline.
GOLD = ((0.0, (255, 240, 64)), (0.30, (254, 200, 20)), (0.70, (249, 160, 26)))  # (down the hook and stem: v, color)
DOT_IN, DOT_OUT = (255, 240, 60), (250, 200, 24)  # (the dot: its middle, its rim)
OUTLINE = (35, 30, 30)
BEVEL = 0.86  # (the fill's edge this much of its color, full a pixel or so in: a soft bevel)

# The glyph in units of its fill height (outline not counted), y down, x from the bowl's left side: a wide round hook
# whose top is its thickest, a left end rounded a little below the bowl's middle, the stroke swinging down and left
# from the right side into a short stem leaning a little, and a round dot under it, left of the bowl's middle.
BOWL_CX, BOWL_RX = 0.305, 0.205  # (the hook's centerline: its middle across and half width)
RY, START, END = 0.19, 198, -38  # (its half height; its left end and right end, in degrees round from the right)
HALF_TOP, HALF_END, HALF_RIGHT = 0.112, 0.09, 0.108  # (the stroke's half width at its top, left end, right side)
STEM_X, STEM_W = 0.275, 0.205 # (the stem's middle across and width)
BEND_Y = 0.21  # (below the hook's middle, where the stem begins)
LEAN = 0.04  # (the stem's top this much right of its foot: the lean)
DOT_D = 0.235  # (the dot's width; its foot is the fill's foot)
GAP = 0.06  # (between the stem's foot and the dot: at least a pixel, the outlines meet over it)


# The smallest sizes drawn by hand, pixel by pixel (# the gold, + gold half in the outline's color: a rounded corner;
# the outline goes round both, the dot's rows after the blank one): too few pixels for the curves above to land well.
# The same hook, counter, stem and dot.
HAND = {
    10: (
        "..........",
        "...+##+...",
        "..##..##..",
        "..+...##..",
        ".....##...",
        "....##....",
        "..........",
        "....##....",
        "....##....",
        "..........",
    ),
    12: (
        "............",
        "....+##+....",
        "...######...",
        "...##..##...",
        "...+..###...",
        ".....##+....",
        ".....##.....",
        ".....##.....",
        "............",
        ".....##.....",
        ".....##.....",
        "............",
    ),
    14: (
        "..............",
        "....+####+....",
        "...########...",
        "...###..###...",
        "...##...###...",
        "...+...###+...",
        "......###.....",
        ".....+###.....",
        ".....###......",
        "..............",
        ".....+#+......",
        ".....###......",
        ".....+#+......",
        "..............",
    ),
}


def _bezier(p0, p1, p2, p3, k: int) -> list[tuple[float, float]]:
    """k points along the cubic Bezier p0..p3."""
    t = np.linspace(0, 1, k)[:, None]
    p = (1 - t) ** 3 * np.array(p0) + 3 * (1 - t) ** 2 * t * np.array(p1) + 3 * (1 - t) * t * t * np.array(p2) \
        + t ** 3 * np.array(p3)
    return [tuple(q) for q in p]


def _layout(n: int) -> dict:
    """The glyph's numbers in pixels at n px, hinted: the outline a whole number of pixels, the fill's top and foot, the
    stem's sides and the dot's sides on pixel edges (the parts small sizes are read by)."""
    margin = int(0.04 * n)  # (none up to 24 px: every pixel for the glyph)
    o = max(1, round((n - 2 * margin) / 20))  # (the outline: 1 px up to the medium sizes, as the game's)
    top = margin + o
    f = n - 2 * (margin + o)  # (the fill's height)
    stem_w = max(2, round(STEM_W * f))
    dot_d = max(3, round(DOT_D * f))
    gap = max(1, round(GAP * f))
    width = 2 * (BOWL_CX + 0.0) * f  # (the hook's outer width: its left side to its right)
    x0 = (n - width) / 2
    stem_left = x0 + STEM_X * f - stem_w / 2
    x0 += round(stem_left) - stem_left
    foot = top + f
    stem_x = x0 + STEM_X * f
    dot_x = stem_x + (dot_d - stem_w) % 2 / 2  # (both on pixel edges: the dot half a pixel right if need be)
    return dict(o=o, top=top, f=f, x0=x0, stem_w=stem_w, dot_d=dot_d, foot=foot, stem_x=stem_x, dot_x=dot_x,
                stem_foot=foot - dot_d - gap)


def _stroke(n: int, L: dict) -> list[tuple[float, float, float]]:
    """The hook and stem's centerline in pixels, each point with the stroke's half width there."""
    f, x0, top = L["f"], L["x0"], L["top"]
    cx = x0 + BOWL_CX * f
    rx = BOWL_RX * f
    cy = top + HALF_TOP * f + RY * f  # (its top's outer edge on the fill's top)
    ry = cy - top - HALF_TOP * f
    pts = []
    for a in np.linspace(START, END, 46):  # (from the left end, a little below the middle, over the top to right-below)
        r = np.radians(a)
        if a >= 90:
            h = HALF_END + (HALF_TOP - HALF_END) * (1 - (a - 90) / (START - 90)) ** 0.7
        else:
            h = HALF_TOP + (HALF_RIGHT - HALF_TOP) * (90 - a) / (90 - END)
        pts.append((cx + rx * np.cos(r), cy - ry * np.sin(r), h * f))
    sx, half = L["stem_x"], L["stem_w"] / 2
    end = L["stem_foot"] - half  # (the stem's round foot ends at stem_foot)
    p0 = pts[-1][:2]
    mid = (sx + LEAN * f, cy + BEND_Y * f)  # (where the swing down from the right side meets the stem)
    r = np.radians(END)
    tx, ty = rx * np.sin(r), ry * np.cos(r)  # (the hook's heading at its end: down and left)
    k = 0.06 * f / np.hypot(tx, ty)
    down = (sx - mid[0], end - mid[1])  # (the stem's own heading, to its foot)
    j = 0.06 * f / np.hypot(*down)
    bend = _bezier(p0, (p0[0] + tx * k, p0[1] + ty * k), (mid[0] - down[0] * j, mid[1] - down[1] * j), mid, 14)
    for i, (x, y) in enumerate(bend[1:], 1):
        t = i / (len(bend) - 1)
        pts.append((x, y, (HALF_RIGHT * f) * (1 - t) + half * t))
    if end > mid[1]:  # (the stem's foot on whole pixels, where it meets the dot)
        pts.append((sx, end, half))
    return pts


def _sdf_stroke(x: np.ndarray, y: np.ndarray, pts) -> np.ndarray:
    """Each grid point's distance outside the stroke (negative inside): a round-ended pen of changing width."""
    d = np.full(np.broadcast(x, y).shape, np.inf)
    for (ax, ay, ar), (bx, by, br) in zip(pts, pts[1:]):
        vx, vy = bx - ax, by - ay
        t = np.clip(((x - ax) * vx + (y - ay) * vy) / max(vx * vx + vy * vy, 1e-12), 0, 1)
        d = np.minimum(d, np.hypot(x - (ax + t * vx), y - (ay + t * vy)) - (ar + t * (br - ar)))
    return d


def _mix(c0, c1, k):
    return np.array(c0, float) * (1 - k) + np.array(c1, float) * k


def _gold(v: np.ndarray) -> np.ndarray:
    """The gold at each v down the fill (0 its top, 1 its foot): RGB, one more axis."""
    v = np.asarray(v, float)[..., None]
    (v0, c0), (v1, c1), (v2, c2) = GOLD
    return np.where(v <= v1, _mix(c0, c1, np.clip((v - v0) / (v1 - v0), 0, 1)),
                    _mix(c1, c2, np.clip((v - v1) / (v2 - v1), 0, 1)))


def _hand(n: int) -> np.ndarray:
    """The "?" of HAND[n], n x n RGBA: its gold (the dot's below its blank row), each pixel at the gold's edge a little
    deeper; the outline every pixel beside it, half seen where it only touches a corner (the round look)."""
    rows = HAND[n]
    fill = np.array([[c in "#+" for c in r] for r in rows])
    soft = np.array([[c == "+" for c in r] for r in rows])
    ys = np.nonzero(fill.any(axis=1))[0]
    top, foot = ys[0], ys[-1]
    blank = [y for y in range(top, foot) if not fill[y].any()]
    dot_top = blank[-1] + 1
    pad = np.pad(fill, 1)
    side = pad[:-2, 1:-1] | pad[2:, 1:-1] | pad[1:-1, :-2] | pad[1:-1, 2:]
    corner = pad[:-2, :-2] | pad[:-2, 2:] | pad[2:, :-2] | pad[2:, 2:]
    edge = fill & ~(pad[:-2, 1:-1] & pad[2:, 1:-1] & pad[1:-1, :-2] & pad[1:-1, 2:])
    out = np.zeros((n, n, 4), np.uint8)
    for y in range(n):
        v = (y + 0.5 - top) / (foot + 1 - top)
        for x in range(n):
            if fill[y, x]:
                if y >= dot_top:
                    c = _mix(DOT_IN, DOT_OUT, 0.5 if edge[y, x] else 0.0)
                else:
                    c = _gold(np.array(v))
                    if edge[y, x]:
                        c = c * (BEVEL + 1) / 2
                if soft[y, x]:
                    c = _mix(c, OUTLINE, 0.5)
                out[y, x] = (*np.clip(c + 0.5, 0, 255).astype(np.uint8), 255)
            elif side[y, x] or corner[y, x]:
                out[y, x] = (*OUTLINE, 255 if side[y, x] else 120)
    return out


def turnin(n: int) -> np.ndarray:
    """The "?", n x n RGBA."""
    if n in HAND:
        return _hand(n)
    L = _layout(n)
    m = n * SUPER
    g = (np.arange(m) + 0.5) / SUPER  # (in pixels)
    x, y = g[None, :], g[:, None]
    stroke = _sdf_stroke(x, y, _stroke(n, L))
    r = L["dot_d"] / 2
    dcx, dcy = L["dot_x"], L["foot"] - r
    dot = np.hypot(x - dcx, (y - dcy)) - r
    sdf = np.minimum(stroke, dot)
    o = L["o"]
    fill, line = sdf <= 0, sdf <= o
    # the gold down the stroke, the dot lighter in its middle; each a little deeper at its edge (the bevel)
    v = np.clip((y - L["top"]) / L["f"], 0, 1)
    gold = _gold(v)
    dk = np.clip(np.hypot(x - dcx, (y - dcy) * 1.1) / r, 0, 1) ** 2
    gold = np.where((dot < stroke)[..., None], _mix(DOT_IN, DOT_OUT, dk[..., None]), gold)
    depth = np.clip(-sdf / max(1.0, 0.06 * L["f"]), 0, 1)
    gold = gold * (BEVEL + (1 - BEVEL) * depth)[..., None]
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
