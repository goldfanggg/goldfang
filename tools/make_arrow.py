"""Goldfang's arrow as a 3D arrowhead lying on the ground ahead of you, seen from behind and above, pre-rendered at 64
headings into one sheet (2026-11-16, the owner: "arrow is very flat and like it's pointing upwards and not forwards").
The addon shows the frame for the way to turn (Arrow.lua), so it reads as "that way", not "up". Our own shape and
gold: a faceted, notched arrowhead, the left facets lit and the right in shadow.

    python tools/make_arrow.py      # -> addon/Goldfang/Assets/arrow.png (1024 x 1024: 8 x 8 frames of 128 px)

Frame k points k * 360/64 degrees anticlockwise (to the left) of straight ahead, as GetPlayerFacing turns.
"""
from __future__ import annotations

import math
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "addon" / "Goldfang" / "Assets" / "arrow.png"
FRAMES, COLS, CELL, SS = 64, 8, 128, 4          # frames, per row, pixels each, supersampling

# the arrowhead on the ground (x right, y up, z ahead): tip ahead, two wings back, a notch between them
H = 0.22                                          # its thickness at the ridge
TIP, LW, RW, NOTCH = (0.0, 1.45), (-0.66, -0.55), (0.66, -0.55), (0.0, 0.0)


def mesh():
    """Faces as (points [(x, y, z)], base colour): two faceted tops meeting at a raised ridge, and the side walls."""
    def top(x, z, ridge):
        return (x, H if ridge else H * 0.35, z)
    t_tip, t_notch = top(*TIP, True), top(*NOTCH, True)
    t_lw, t_rw = top(*LW, False), top(*RW, False)
    b = {k: (p[0], 0.0, p[1]) for k, p in (("tip", TIP), ("lw", LW), ("rw", RW), ("notch", NOTCH))}
    gold_hi, gold_lo, side = (255, 214, 92), (196, 140, 32), (120, 78, 14)
    faces = [
        ([t_tip, t_lw, t_notch], gold_hi),          # left top facet
        ([t_tip, t_notch, t_rw], gold_lo),          # right top facet
        ([t_tip, b["tip"], b["lw"], t_lw], side),   # outer walls
        ([t_rw, b["rw"], b["tip"], t_tip], side),
        ([t_lw, b["lw"], b["notch"], t_notch], side),   # the notch's walls
        ([t_notch, b["notch"], b["rw"], t_rw], side),
    ]
    return faces


LIGHT = np.array([-0.55, 0.75, 0.35])
LIGHT = LIGHT / np.linalg.norm(LIGHT)
CAM = np.array([0.0, 7.4, -6.6])                  # behind and above you (far back: little distortion)
LOOK = np.array([0.0, 0.0, 0.25])
FOV = 4.4


def project(p):
    """World point -> (screen x, screen y, depth), a perspective camera at CAM looking at LOOK."""
    fwd = LOOK - CAM
    fwd = fwd / np.linalg.norm(fwd)
    right = np.cross(np.array([0, 1.0, 0]), fwd)
    right = right / np.linalg.norm(right)
    up = np.cross(fwd, right)
    v = np.asarray(p) - CAM
    z = v @ fwd
    return (v @ right) / z * FOV, (v @ up) / z * FOV, z


def frame(yaw: float) -> Image.Image:
    size = CELL * SS
    img = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    c, s = math.cos(yaw), math.sin(yaw)
    rot = lambda p: (p[0] * c - p[2] * s, p[1], p[0] * s + p[2] * c)   # anticlockwise seen from above: + turns left
    drawn = []
    for pts, colour in mesh():
        w = [np.array(rot(p)) for p in pts]
        n = np.cross(w[1] - w[0], w[2] - w[0])
        n = n / (np.linalg.norm(n) or 1)
        centre = sum(w) / len(w)
        if n @ (CAM - centre) <= 0:                # facing away from the camera
            n = -n
        shade = 0.55 + 0.6 * max(0.0, float(n @ LIGHT))
        col = tuple(min(255, int(ch * shade)) for ch in colour)
        proj = [project(p) for p in w]
        depth = sum(p[2] for p in proj) / len(proj)
        drawn.append((depth, [(size / 2 + p[0] * size * 0.95, size * 0.58 - p[1] * size * 0.95) for p in proj], col))
    # a soft shadow under it
    sh = [project(np.array(rot((x, 0.0, z)))) for x, z in (TIP, RW, NOTCH, LW)]
    d.polygon([(size / 2 + p[0] * size * 0.95 + SS * 3, size * 0.58 - p[1] * size * 0.95 + SS * 4) for p in sh],
              fill=(0, 0, 0, 90))
    for _, poly, col in sorted(drawn, key=lambda t: -t[0]):   # far faces first
        d.polygon(poly, fill=col + (255,), outline=(36, 22, 4, 255), width=SS)
    return img.resize((CELL, CELL), Image.LANCZOS)


def main() -> None:
    rows = math.ceil(FRAMES / COLS)
    sheet = Image.new("RGBA", (COLS * CELL, rows * CELL), (0, 0, 0, 0))
    for k in range(FRAMES):
        sheet.paste(frame(2 * math.pi * k / FRAMES), ((k % COLS) * CELL, (k // COLS) * CELL))
    sheet.save(OUT)
    print(OUT)


if __name__ == "__main__":
    main()
