"""The Goldfang icon in the logo's bone-and-gold colours (2026-11-16, the owner: "make the in-game icon match too"):
a bone "g", its fang left gold, and the warm glow behind it turned ember red. Made from the original
(docs/goldfang-icon.png, kept as it is):

    python tools/recolour_icon.py     # -> docs/goldfang-icon-bone.png (512) and addon/Goldfang/Assets/icon.png (64)

The addon's title bars, the addon list, the companion's tray icon (built from Assets/icon.png) and the site's tab icon
all use these.
"""
from __future__ import annotations

from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFilter

ROOT = Path(__file__).resolve().parent.parent
FANG = [(170, 330), (176, 300), (195, 270), (230, 258), (250, 256), (272, 270), (262, 282), (240, 302), (224, 330),
        (216, 362), (214, 400), (222, 440), (234, 474), (224, 476), (196, 440), (178, 400), (170, 360)]   # the crescent only


def ramp(L, stops):
    L = np.clip(L, 0, 255)
    return np.dstack([np.interp(L, [s[0] for s in stops], [s[1][c] for s in stops]) for c in range(3)])


def recolour() -> Image.Image:
    im = Image.open(ROOT / "docs" / "goldfang-icon.png").convert("RGBA")
    a = np.asarray(im).astype(np.float32)
    rgb, alpha = a[..., :3], a[..., 3]
    lum = 0.3 * rgb[..., 0] + 0.55 * rgb[..., 1] + 0.15 * rgb[..., 2]
    mx = rgb.max(axis=2)
    # the letter (bright, thick) against the glow behind it
    letter = Image.fromarray(((mx > 70) * 255).astype(np.uint8)).filter(ImageFilter.MaxFilter(3)).filter(ImageFilter.GaussianBlur(1.5))
    letter = np.asarray(letter).astype(np.float32) / 255
    fang = Image.new("L", im.size, 0)
    ImageDraw.Draw(fang).polygon(FANG, fill=255)
    fang = np.asarray(fang.filter(ImageFilter.GaussianBlur(1.5))).astype(np.float32) / 255 * letter
    bone = ramp(lum * 1.08, [(0, (0, 0, 0)), (60, (70, 64, 58)), (140, (176, 168, 156)), (200, (226, 220, 208)),
                             (255, (255, 252, 244))])
    glow = ramp(lum * 1.3, [(0, (4, 3, 3)), (20, (30, 6, 4)), (60, (92, 18, 10)), (120, (160, 46, 18)), (255, (230, 110, 46))])
    out = glow * (1 - letter[..., None]) + bone * letter[..., None]
    out = out * (1 - fang[..., None]) + np.clip(rgb * 1.08, 0, 255) * fang[..., None]
    return Image.fromarray(np.dstack([np.clip(out, 0, 255), alpha]).astype(np.uint8), "RGBA")


def main() -> None:
    img = recolour()
    img.save(ROOT / "docs" / "goldfang-icon-bone.png")
    img.resize((64, 64), Image.LANCZOS).save(ROOT / "addon" / "Goldfang" / "Assets" / "icon.png")
    print("docs/goldfang-icon-bone.png, addon/Goldfang/Assets/icon.png")


if __name__ == "__main__":
    main()
