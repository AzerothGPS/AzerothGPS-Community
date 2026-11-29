"""Textured auto maps (1.4.3, look (b) of the mock-ups, Kooki3z 2026-11-28): the cell-drawn maps of Data/AutoMaps.lua
(item 115) filled with the game's own interior art from a nearby or same-style model, tiled (Data/AutoArt.lua,
`agps auto-art [--write]`; GPSFrame's G.LayoutAutoMap).

Nothing of the game's art ships: the addon points at the game's own minimap block fileIDs at runtime (SetTexture, as
G.LayoutInterior does for every model with art), and this table is only numbers, each style a few clean squares
("swatches") of those blocks:

- a cave takes the art of the nearest cave with art (Data/Caves.lua's rows that have an ns.Interiors placement), the
  first whose model gives clean swatches (no water, no dark holes, no furniture: `swatches`);
- a building takes its race's style by its model's name (Data/Indoors.lua's "Town: model" nearest it, BUILDING_RULES),
  each style's art from the models in STYLE_SOURCES (those have art; the night elves' and trolls' own buildings don't,
  which is why they are auto maps).

Swatches are squares of one block (one BLP: a piece of map is one texture) at the game's own 2 px a yard, all of a
style one size (its tile, mirrored every other tile at runtime) and close in color, so mixing them per tile breaks up
the repeat without patches. The picks need the client's files (`agps auto-art`); the table they make is checked
without it (test_auto_art.py: the picks re-derived from the shipped data, the crops in their blocks).
"""

from __future__ import annotations

import io
import math
import re
from pathlib import Path

import numpy as np

from . import automaps as A
from .paths import ADDON_DIR

FILE = ADDON_DIR / "Data" / "AutoArt.lua"
DATA = ADDON_DIR / "Data"
SIZES = (48, 40, 32, 28, 24)  # swatch sizes tried, biggest first (px, 2 a yard: 24 to 12 yd tiles)
SWATCHES = 3  # the most swatches a style keeps
MARGIN = 2  # px: a swatch this far clear of anything unclean (a wall's dark edge bleeding in when filtered)
STEP = 2  # px: the positions tried
SUB = 4  # a swatch's uniformity: its luminance in SUB x SUB parts
UNIFORM_MAX = 0.13  # their spread past this: not floor (a rug, a table, a wall's edge)
BUSY_WEIGHT = 0.5  # the spread: the parts' standard deviation plus this times the mean luminance step between pixels
# (a carpet's bands: sharp edges the parts' means don't see)
COLOR_WEIGHT = 0.5  # and this times its colors' standard deviation (a hive's green roots, a path across the rock)
COLOR_NEAR = 0.07  # a style's other swatches: their mean color this close to its first (RGB 0..1, the largest channel)
DARK_SUM, WATER_BLUE = 90, 20  # (as the mock-ups' test: r+g+b over this, blue not more than red + this)
CAVE_REACH_YD = 2500  # a cave's art from no farther than this

# A building's style by its model's name (and its town's), the first rule that matches.
BUILDING_RULES = [
    (r"nightelf|darnass|moonglade", "nightelf"),
    (r"troll|zandalar|revantusk|shadowprey", "troll"),
    (r"tauren|mulgore|thunderbluff", "tauren"),
    (r"orc|grommash|razor", "orc"),
    (r"dwarf|snow_|wet_|anvilmar|ironforge|thelsamar", "dwarf"),
    (r"goblin|ratchet|bootybay|gadget", "goblin"),
    (r"gnome", "gnome"),
    (r"undead|ziggurat|brill|tirisfal", "undead"),
    (r"shrine|chapel|cathedral|tomb|crypt", "stone"),
    (r"", "human"),
]
# Each building style's art: models that have it, in order (the first that gives swatches; more only to fill up).
STYLE_SOURCES = {
    "nightelf": ("darnassis", "nightelfoutpost", "nightelfabbey"),
    "troll": ("troll_hotel01", "trollburrow", "orchut"),
    "tauren": ("taurenlonghouse", "taurenhutbig", "taurenhuntertent"),
    "orc": ("orcinn", "orcgreathall", "orcmedium"),
    "dwarf": ("snow_inn", "wet_inn", "snow_2story"),
    "goblin": ("ratchet_inn", "kl_tanaris_goblinbld_a", "bootybay_house1"),
    "gnome": ("gnomehuttwostory", "gnomehut"),
    "undead": ("duskwood_inn", "duskwoodabandoned_inn", "duskwood_humantwostory"),
    "stone": (),  # (none clean: the chapels' and the cathedral's floors are carpets and grates; Uther's Tomb stays plain)
    "human": ("humantwostory", "goldshireblacksmith", "westfall_inn"),
}
# A style's blocks tried before the rest of its models' (the boards Kooki3z picked in the mock-ups: Darnassus's purple-brown
# floors, the axis-aligned ones first; 2026-11-28)
STYLE_HINTS = {"nightelf": (217023, 217033, 217048)}
CAVE_SKIP = re.compile(r"crypt|barrow")  # (not a cave's rock: a crypt's tiles and grates, a barrow's purple trim)
SPREAD_MORE = 1.1  # a style's other swatches: their spread at most this times its first's (+ 0.003): no roots or tubes
BLOCK_RE = re.compile(r"^world/minimaps/wmo/(?:.*/)?([^/]+)_\d{3}_\d{2}_\d{2}\.blp$")


# ---------------------------------------------------------------------------------------------- the shipped data
def wmos(text: str | None = None) -> dict:
    """Data/Interiors.lua's models: {wmo: [(indoor, [(fileID, bx, by, w, h)])]} (each group's blocks)."""
    text = text or (DATA / "Interiors.lua").read_text(encoding="utf-8")
    out = {}
    for m in re.finditer(r"^  \[(\d+)\] = \{ groups = \{\n(.*?)\n  \} \},?$", text, re.M | re.S):
        groups = []
        for gl in m.group(2).splitlines():
            g = re.search(r'\["in"\] = (\w+), blocks = \{(.*)\}\}', gl)
            if g:
                bl = [tuple(int(v) for v in b.split(",")) for b in re.findall(r"\{([\d,]+)\}", g.group(2))]
                groups.append((g.group(1) == "true", bl))
        out[int(m.group(1))] = groups
    return out


def auto_maps(text: str | None = None) -> list:
    """Data/AutoMaps.lua's maps: [(cont, key, name, kind, middle X, middle Y)]."""
    text = text or A.FILE.read_text(encoding="utf-8")
    out, cont = [], None
    cell = float(re.search(r"ns\.AutoMaps = \{ cell = ([\d.]+) \}", text).group(1))
    for line in text.splitlines():
        m = re.match(r"ns\.AutoMaps\[(\d+)\] = \{", line)
        if m:
            cont = int(m.group(1))
            continue
        m = re.match(r'  \{ "(\w+)", "(.*?)", "(\w+)", ([-\d.]+), ([-\d.]+), (\d+), (\d+),', line)
        if m and cont is not None:
            key, name, kind, x0, y0, h, w = m.groups()
            out.append((cont, key, name, kind, float(x0) - int(h) * cell / 2, float(y0) - int(w) * cell / 2))
    return out


def caves_with_art(caves_text: str | None = None, placed: dict | None = None) -> list:
    """The caves of Data/Caves.lua with art (an ns.Interiors placement at their spot, as G.CaveArt finds it):
    [(cont, wmo, x, y)], in the file's order."""
    caves_text = caves_text or (DATA / "Caves.lua").read_text(encoding="utf-8")
    placed = placed if placed is not None else A.interiors_placed()
    out = []
    for cont in (0, 1):
        for _name, _key, x, y in re.findall(r'\{ "([^"]*)", "(cave\d+)", ([-\d.]+), ([-\d.]+),',
                                            A._lua_rows(caves_text, f"ns.Caves[{cont}] = {{")):
            x, y = float(x), float(y)
            p = next((p for p in placed.get(cont, ()) if abs(p[1] - x) <= A.ART_YD and abs(p[2] - y) <= A.ART_YD), None)
            if p:
                out.append((cont, p[0], p[1], p[2]))
    return out


def cave_candidates(cont: int, x: float, y: float, art: list) -> list:
    """The models of the caves with art round (x, y) on `cont`, nearest first (each model once; ties by id):
    [(yards, wmo)] within CAVE_REACH_YD."""
    best: dict = {}
    for c, wmo, px, py in art:
        if c != cont:
            continue
        d = math.hypot(px - x, py - y)
        if d <= CAVE_REACH_YD and d < best.get(wmo, math.inf):
            best[wmo] = d
    return sorted(((d, w) for w, d in best.items()), key=lambda t: (round(t[0], 3), t[1]))


def building_model(cont: int, x: float, y: float, buildings: list | None = None) -> str:
    """The "Town: model" name of Data/Indoors.lua's building nearest (x, y) on `cont` ("" with none within its r)."""
    buildings = buildings if buildings is not None else A.indoor_buildings()
    best = None
    for c, name, bx, by, r in buildings:
        d = math.hypot(bx - x, by - y)
        if c == cont and d <= r + 20 and (best is None or d < best[0]):
            best = (d, name)
    return best[1] if best else ""


def building_style(model: str, town: str = "") -> str:
    """The style of a building by its model's name, else its town's (BUILDING_RULES)."""
    for text in (model.split(": ", 1)[-1], town):
        for pat, style in BUILDING_RULES[:-1]:
            if text and re.search(pat, text.lower()):
                return style
    return BUILDING_RULES[-1][1]


# ---------------------------------------------------------------------------------------------- picking swatches
def clean(rgba: np.ndarray) -> np.ndarray:
    """The pixels that can be floor (H x W bool): opaque, not dark (holes, walls' shadow), not water or glow."""
    a = rgba.astype(np.int32)
    r, g, b = a[..., 0], a[..., 1], a[..., 2]
    return (a[..., 3] > 250) & ((r + g + b) > DARK_SUM) & ~(b > r + WATER_BLUE)


def _box_sums(m: np.ndarray, size: int) -> np.ndarray:
    """Sums of `m` over every size x size square: [y, x] the one at that top-left corner."""
    ii = np.pad(m.astype(np.float64), ((1, 0), (1, 0))).cumsum(0).cumsum(1)
    return ii[size:, size:] - ii[:-size, size:] - ii[size:, :-size] + ii[:-size, :-size]


def block_swatches(rgba: np.ndarray, size: int) -> list:
    """The clean squares of `size` px in one block's image: [(spread, x, y, mean RGB 0..1)], least spread first.
    Each fully clean MARGIN px round too; its spread the standard deviation of its SUB x SUB parts' luminance plus
    BUSY_WEIGHT times its mean step between neighboring pixels and COLOR_WEIGHT times its colors' deviation."""
    H, W = rgba.shape[:2]
    full = size + 2 * MARGIN
    if H < full or W < full:
        return []
    ok = clean(rgba)
    sums = _box_sums(ok, full)
    rgb = rgba[..., :3].astype(np.float64) / 255
    lum = rgb @ np.array([0.299, 0.587, 0.114])
    part = size // SUB
    grad = np.zeros_like(lum)
    grad[:, 1:] += np.abs(np.diff(lum, axis=1))
    grad[1:, :] += np.abs(np.diff(lum, axis=0))
    gsum = _box_sums(grad, size)
    s1 = [_box_sums(rgb[..., k], size) for k in range(3)]
    s2 = [_box_sums(rgb[..., k] ** 2, size) for k in range(3)]
    out = []
    for y in range(0, H - full + 1, STEP):
        for x in range(0, W - full + 1, STEP):
            if sums[y, x] < full * full:
                continue
            sx, sy = x + MARGIN, y + MARGIN
            sq = lum[sy:sy + part * SUB, sx:sx + part * SUB].reshape(SUB, part, SUB, part).mean(axis=(1, 3))
            n = size * size
            var = sum(max(0.0, s2[k][sy, sx] / n - (s1[k][sy, sx] / n) ** 2) for k in range(3)) / 3
            spread = float(sq.std()) + BUSY_WEIGHT * float(gsum[sy, sx]) / n + COLOR_WEIGHT * math.sqrt(var)
            if spread <= UNIFORM_MAX:
                mean = rgb[sy:sy + size, sx:sx + size].reshape(-1, 3).mean(0)
                out.append((round(spread, 5), sx, sy, tuple(round(float(v), 4) for v in mean)))
    out.sort(key=lambda t: (t[0], t[2], t[1]))
    return out


def _overlap(a, b, size):
    return a[0] == b[0] and abs(a[1] - b[1]) < size and abs(a[2] - b[2]) < size


def pick(blocks: list, image, sizes=SIZES, n: int = SWATCHES):
    """A style's swatches from `blocks` ([(fileID, bx, by, w, h)], in preference order; `image(fileID)` its RGBA
    array): (size, [(fileID, x, y, w, h)]) or None. The biggest size with a clean square; its first the least spread
    (ties: the earlier block, then the top-left), the others the next least spread whose mean color is within
    COLOR_NEAR of the first's and that don't overlap one already in, another block's first."""
    imgs = {}
    for b in blocks:
        if b[0] not in imgs:
            im = image(b[0])
            if im is not None and im.shape[0] == b[4] and im.shape[1] == b[3]:
                imgs[b[0]] = im
    for size in sizes:
        cands = []
        for order, b in enumerate(blocks):
            im = imgs.get(b[0])
            if im is None:
                continue
            for spread, x, y, mean in block_swatches(im, size):
                cands.append((spread, order, y, x, b, mean))
        if not cands:
            continue
        cands.sort(key=lambda t: t[:4])
        first = cands[0]
        chosen = [first]
        for other_block in (True, False):
            for c in cands[1:]:
                if len(chosen) >= n:
                    break
                if c in chosen or (other_block and any(c[4][0] == k[4][0] for k in chosen)):
                    continue
                if c[0] > first[0] * SPREAD_MORE + 0.003 or max(abs(p - q) for p, q in zip(c[5], first[5])) > COLOR_NEAR:
                    continue
                if any(_overlap((c[4][0], c[3], c[2]), (k[4][0], k[3], k[2]), size) for k in chosen):
                    continue
                chosen.append(c)
        return size, [(c[4][0], c[3], c[2], c[4][3], c[4][4]) for c in chosen]
    return None


def model_blocks(groups: list) -> list:
    """A model's blocks, its indoor groups' first (a city's indoor rooms over its streets and grass), each once."""
    out, seen = [], set()
    for want in (True, False):
        for indoor, bl in groups:
            if indoor == want:
                for b in bl:
                    if b[0] not in seen:
                        seen.add(b[0])
                        out.append(b)
    return out


def model_name(groups: list, name) -> str:
    """A model's name by its minimap blocks' file names (`name(fileID)`: the listfile's path): "md_mushroomcave"."""
    for _indoor, bl in groups:
        for b in bl:
            m = BLOCK_RE.match((name(b[0]) or "").lower())
            if m:
                return m.group(1)
    return ""


# ---------------------------------------------------------------------------------------------- the table
def build(name, image, log=print, maps: list | None = None, models: dict | None = None,
          art: list | None = None, buildings: list | None = None) -> dict:
    """The style table: {"styles": {style: (wmo, size, [swatches])}, "maps": {cont: {key: style}}}. `name(fileID)`:
    a file's listfile path; `image(fileID)`: a BLP's RGBA array (None: unreadable)."""
    maps = maps if maps is not None else auto_maps()
    models = models if models is not None else wmos()
    art = art if art is not None else caves_with_art()
    buildings = buildings if buildings is not None else A.indoor_buildings()
    names = {w: model_name(g, name) for w, g in models.items()}
    by_name: dict = {}
    for w in sorted(models):
        if names[w]:
            by_name.setdefault(names[w], []).append(w)
    picked: dict = {}  # wmo -> (size, swatches) or None

    def of(wmo):
        if wmo not in picked:
            picked[wmo] = pick(model_blocks(models.get(wmo, [])), image)
        return picked[wmo]

    styles: dict = {}
    out_maps: dict = {}
    for cont, key, town, kind, x, y in maps:
        style = None
        if kind == "cave":
            for d, wmo in cave_candidates(cont, x, y, art):
                if CAVE_SKIP.search(names.get(wmo) or ""):
                    continue
                got = of(wmo)
                if got:
                    style = names.get(wmo) or str(wmo)
                    if style in styles and styles[style][0] != wmo:
                        style = f"{style}_{wmo}"
                    styles.setdefault(style, (wmo,) + got)
                    log(f"  {key} {town!r}: {style} ({d:.0f} yd)")
                    break
        else:
            model = building_model(cont, x, y, buildings)
            style = building_style(model, town)
            hint = [b for w in sorted(models) for b in model_blocks(models[w]) if b[0] in STYLE_HINTS.get(style, ())]
            hint.sort(key=lambda b: STYLE_HINTS[style].index(b[0]))
            if style not in styles and hint:
                got = pick(hint, image)
                if got:
                    wmo = next(w for w in sorted(models) if any(b[0] == hint[0][0] for _i, bl in models[w] for b in bl))
                    styles[style] = (wmo,) + got
            if style not in styles:
                got = None
                for src in STYLE_SOURCES[style]:
                    for wmo in by_name.get(src, ()):
                        got = of(wmo)
                        if got:
                            styles[style] = (wmo,) + got
                            break
                    if got:
                        break
            if style not in styles:
                style = None
            log(f"  {key} {town!r} ({model}): {style}")
        if style:
            out_maps.setdefault(cont, {})[key] = style
        else:
            log(f"  {key} {town!r}: no art found, plain")
    return {"styles": styles, "maps": out_maps}


def _k(s: str) -> str:
    return s if re.fullmatch(r"[A-Za-z_]\w*", s) else '["' + s + '"]'


def autoart_lua(table: dict, version: str = "") -> str:
    lines = [
        f"-- GENERATED by `agps auto-art --write` (app/azerothgps/autoart.py){' from client ' + version if version else ''}."
        " Do not edit by hand.",
        "-- The auto maps' art (1.4.3, G.LayoutAutoMap): the game's own minimap blocks, pointed at by fileID, nothing",
        "-- shipped. styles: name = { the model the art is from, the swatches' size (px, 2 a yard: a tile of half as many",
        "-- yards), { fileID, x, y (the swatch's top-left px), w, h (the block's size) }, ... }; per continent: map key =",
        "-- its style.",
        "local _, ns = ...",
        "ns.AutoArt = { styles = {",
    ]
    for s in sorted(table["styles"]):
        wmo, size, sw = table["styles"][s]
        body = ", ".join("{ %d, %d, %d, %d, %d }" % t for t in sw)
        lines.append(f"  {_k(s)} = {{ {wmo}, {size}, {body} }},")
    lines.append("} }")
    for cont in sorted(table["maps"]):
        m = table["maps"][cont]
        lines.append(f"ns.AutoArt[{cont}] = {{")
        for k in sorted(m):
            lines.append(f'  {k} = "{m[k]}",')
        lines.append("}")
    return "\n".join(lines) + "\n"


def read(text: str | None = None) -> dict:
    """Data/AutoArt.lua back: {"styles": {style: (wmo, size, [swatches])}, "maps": {cont: {key: style}}}."""
    text = text or FILE.read_text(encoding="utf-8")
    styles = {}
    for m in re.finditer(r'^  (?:\["([^"]+)"\]|(\w+)) = \{ (\d+), (\d+), (.*) \},$', text, re.M):
        sw = [tuple(int(v) for v in t.split(",")) for t in re.findall(r"\{ ([\d, ]+) \}", m.group(5))]
        styles[m.group(1) or m.group(2)] = (int(m.group(3)), int(m.group(4)), sw)
    maps = {}
    for m in re.finditer(r"^ns\.AutoArt\[(\d+)\] = \{\n(.*?)^\}", text, re.M | re.S):
        maps[int(m.group(1))] = dict(re.findall(r'^  (\w+) = "([^"]+)",$', m.group(2), re.M))
    return {"styles": styles, "maps": maps}


def client_image(cd):
    """`image(fileID)` for `build` from the client's files (CASC)."""
    from PIL import Image

    def image(fid):
        try:
            return np.asarray(Image.open(io.BytesIO(cd.casc.read(fid))).convert("RGBA"))
        except Exception:  # (a file this client lacks)
            return None
    return image


def render_swatches(table: dict, image, out: Path) -> None:
    """A sheet of every style's swatches (data/debug/autoart/swatches.png), each 3 x its size, its name over it."""
    from PIL import Image, ImageDraw

    rows = sorted(table["styles"].items())
    W = 160 + 3 * 3 * max(s[1] for _n, s in rows) + 40
    H = sum(3 * s[1] + 20 for _n, s in rows) + 10
    sheet = Image.new("RGB", (W, H), (28, 28, 28))
    d = ImageDraw.Draw(sheet)
    y = 10
    for nm, (wmo, size, sw) in rows:
        d.text((8, y), f"{nm}\n{wmo}\n{size} px", fill=(235, 225, 200))
        for i, (fid, x0, y0, _w, _h) in enumerate(sw):
            im = Image.fromarray(image(fid)).crop((x0, y0, x0 + size, y0 + size)).resize((3 * size, 3 * size))
            sheet.paste(im.convert("RGB"), (160 + i * (3 * size + 8), y))
        y += 3 * size + 20
    sheet.save(out)
