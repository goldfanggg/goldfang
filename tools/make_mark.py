"""The Goldfang mark: the "g" of the icon alone, with a real alpha channel, for the windows' top-left corners
(2026-11-27, the owner: "pull the 'g' with a transparent background and have it overlap the corner in a larger size").

The letter's shape (and so its alpha) comes from the original gold art (docs/goldfang-icon.png: the "g" on a dark glow),
its colours from the in-game icon's bone-and-gold recolour (tools/recolour_icon.py: a bone "g", its fang left gold);
the glow behind it is dropped and a soft dark shadow put round the letter so it reads over the game world too.

    python tools/make_mark.py     # -> addon/Goldfang/Assets/mark.png (128x256: width and height powers of two)
"""
from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFilter

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))
from recolour_icon import FANG, ramp  # noqa: E402

OUT_W, OUT_H = 128, 256
LO, HI = 52, 108       # brightness (the brightest channel) from where the letter starts to where it's solid
SHADOW = 0.75          # the shadow's strongest alpha


def mark() -> Image.Image:
    src = Image.open(ROOT / "docs" / "goldfang-icon.png").convert("RGB")
    rgb = np.asarray(src).astype(np.float32)
    mx = rgb.max(axis=2)
    lum = 0.3 * rgb[..., 0] + 0.55 * rgb[..., 1] + 0.15 * rgb[..., 2]
    # alpha: a ramp on brightness, kept to the letter and a few pixels round it (the glow behind it is dropped)
    soft = np.clip((mx - LO) / (HI - LO), 0, 1)
    core = Image.fromarray(((mx > 95) * 255).astype(np.uint8))
    near = np.asarray(core.filter(ImageFilter.MaxFilter(7)).filter(ImageFilter.GaussianBlur(1.5))).astype(np.float32) / 255
    alpha = soft * near
    # close hairline cracks in the dark bevels (not the letter's cuts: a 3-pixel closing at 512)
    a8 = Image.fromarray((alpha * 255).astype(np.uint8))
    alpha = np.asarray(a8.filter(ImageFilter.MaxFilter(3)).filter(ImageFilter.MinFilter(3))).astype(np.float32) / 255
    alpha = np.maximum(alpha, soft * near)
    # colours: the bone "g" and the gold fang, as the in-game icon has them
    bone = ramp(lum * 1.08, [(0, (0, 0, 0)), (60, (70, 64, 58)), (140, (176, 168, 156)), (200, (226, 220, 208)),
                             (255, (255, 252, 244))])
    fang = Image.new("L", src.size, 0)
    ImageDraw.Draw(fang).polygon(FANG, fill=255)
    fang = np.asarray(fang.filter(ImageFilter.GaussianBlur(1.5))).astype(np.float32)[..., None] / 255
    col = bone * (1 - fang) + np.clip(rgb * 1.08, 0, 255) * fang
    # a soft dark shadow round the letter, a little down and right
    sh = Image.fromarray((alpha * 255).astype(np.uint8)).filter(ImageFilter.MaxFilter(5)).filter(ImageFilter.GaussianBlur(7))
    sh = np.roll(np.roll(np.asarray(sh).astype(np.float32) / 255 * SHADOW, 4, axis=0), 3, axis=1)
    # the letter over its shadow (shadow colour black)
    out_a = alpha + sh * (1 - alpha)
    out_rgb = np.where(out_a[..., None] > 0, col * alpha[..., None] / np.maximum(out_a[..., None], 1e-6), 0)
    img = Image.fromarray(np.dstack([np.clip(out_rgb, 0, 255), np.clip(out_a * 255, 0, 255)]).astype(np.uint8), "RGBA")
    # crop to what's there, then fit the 128x256 canvas (scaled on premultiplied colours: no light fringes)
    l, t, r, b = img.getbbox()
    img = img.crop((l, t, r, b))
    scale = min((OUT_W - 4) / img.width, (OUT_H - 4) / img.height)
    w, h = max(1, round(img.width * scale)), max(1, round(img.height * scale))
    img = img.convert("RGBa").resize((w, h), Image.LANCZOS).convert("RGBA")
    canvas = Image.new("RGBA", (OUT_W, OUT_H), (0, 0, 0, 0))
    canvas.paste(img, ((OUT_W - w) // 2, (OUT_H - h) // 2))
    return canvas


def main() -> None:
    img = mark()
    img.save(ROOT / "addon" / "Goldfang" / "Assets" / "mark.png", optimize=True)
    print("addon/Goldfang/Assets/mark.png", img.size)


if __name__ == "__main__":
    main()
