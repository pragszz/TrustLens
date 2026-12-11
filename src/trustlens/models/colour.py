"""Tiny pixel-level colour reader used by the mock VLM and as a cheap real signal."""
from __future__ import annotations

import numpy as np
from PIL import Image

PALETTE = {
    "black": (20, 20, 20), "white": (245, 245, 245), "red": (200, 30, 40), "blue": (40, 70, 200),
    "green": (40, 150, 60), "yellow": (235, 205, 40), "brown": (120, 75, 40), "grey": (128, 128, 128),
    "pink": (235, 130, 170), "purple": (120, 50, 160), "orange": (240, 130, 30), "beige": (220, 200, 165),
    "navy": (25, 35, 90), "silver": (190, 190, 200), "gold": (200, 165, 60),
}


def nearest_colour(rgb: tuple[float, float, float]) -> str:
    best, bd = "grey", 1e9
    for name, ref in PALETTE.items():
        d = sum((a - b) ** 2 for a, b in zip(rgb, ref))
        if d < bd:
            best, bd = name, d
    return best


def dominant_colour(img: Image.Image) -> str | None:
    """Mean colour of the non-background pixels (background = near-white)."""
    a = np.asarray(img.convert("RGB").resize((96, 96)), dtype=np.float32)
    # background = median of the border pixels (works for white-on-grey and dark-on-white)
    border = np.concatenate([a[0], a[-1], a[:, 0], a[:, -1]])
    bg = np.median(border, axis=0)
    a = a.reshape(-1, 3)
    fg = a[np.abs(a - bg).sum(axis=1) > 45]
    if len(fg) < 50:
        return None
    # median is robust to small printed text on the product
    return nearest_colour(tuple(np.median(fg, axis=0)))
