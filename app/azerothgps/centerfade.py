"""The center map's soft-edge masks (1.4.3; GPSFrame's G.CenterMask): white, clear at the edge, solid inside, for every
fade the options offer (G.CENTER_FADE_RANGE, steps of 5) and every shape (G.CENTER_SHAPES): Round, fading over the
outer `pct` percent of the radius; Square, of the half side; and the screen corners' TL, TR, BL, BR: a quarter of a
circle round that corner through the two corners beside it (2 radii), fading as the round one, its two sides on the corner with a light fade
(LIGHT_PCT, GPSFrame's G.CENTER_LIGHT_PCT). Our own art: Media/CenterFade/<shape><pct>.tga, 32 x 32 (drawn stretched,
smooth), the TGAs as coast.tga writes them. `python -P -m azerothgps.centerfade` writes them; test_center_map.py
checks they're current."""

from __future__ import annotations

from pathlib import Path

import numpy as np

from .coast import tga
from .paths import ADDON_DIR

OUT = ADDON_DIR / "Media" / "CenterFade"
SIZE = 32
FADES = range(5, 41, 5)
LIGHT_PCT = 4
CORNERS = {"TL": (-1, 1), "TR": (1, 1), "BL": (-1, -1), "BR": (1, -1)}  # (its corner: x right, y up)


def fade(shape: str, pct: int, x: np.ndarray, y: np.ndarray) -> np.ndarray:
    """The fade (0-1) at (x, y), the map's half side 1, y up: GPSFrame's G.CenterFade."""
    w = pct / 100
    if shape in CORNERS:
        sx, sy = CORNERS[shape]
        d = np.sqrt((x - sx) ** 2 + (y - sy) ** 2)
        f = np.clip((2 - d) / w, 0, 1)
        wl = LIGHT_PCT / 100
        return np.minimum(f, np.minimum(np.clip((1 - sx * x) / wl, 0, 1), np.clip((1 - sy * y) / wl, 0, 1)))
    d = np.sqrt(x * x + y * y) if shape == "Round" else np.maximum(np.abs(x), np.abs(y))
    return np.clip((1 - d) / w, 0, 1)


def mask(shape: str, pct: int, size: int = SIZE) -> np.ndarray:
    """The alpha (0-255), row 0 the top."""
    c = (np.arange(size) + 0.5) / size * 2 - 1  # (-1 .. 1 across, the pixels' middles)
    x, y = np.meshgrid(c, -c)  # (row 0 the top: y up)
    return np.round(fade(shape, pct, x, y) * 255).astype(np.uint8)


def files() -> dict[str, bytes]:
    out = {}
    for shape in ("Round", "Square", *CORNERS):
        for pct in FADES:
            out[f"{shape}{pct}.tga"] = tga(mask(shape, pct))
    return out


def write(folder: Path = OUT) -> list[Path]:
    folder.mkdir(parents=True, exist_ok=True)
    for old in folder.glob("*.tga"):
        old.unlink()
    written = []
    for name, data in files().items():
        p = folder / name
        p.write_bytes(data)
        written.append(p)
    return written


if __name__ == "__main__":
    for p in write():
        print(p)
