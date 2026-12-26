"""The line on the map and the minimap is the arrow's own way, wherever you go meanwhile.

2026-12-24 in game, the owner swimming up Desolace's coast, "routing sucks here": the arrow said 610 yards to Azore
Aldamort, and the map drew 2,683, back by way of Shadowprey, where the line had been worked out. Kept "while you're on
it", and its first point is moved to you as you go, so you always were."""
import math
import random
import sys
from pathlib import Path

import pytest

sys.path[:0] = [str(Path(__file__).resolve().parents[1] / "tools")]
import arrow_walk as AW  # noqa: E402

YARDS = 120      # the drawn line this much longer or shorter than the arrow's way is another way


def follow(m, to, pts, level=32, race="Tauren", cls="warrior", step=6):
    """(looks, looks where the drawn line wasn't the arrow's way, the first of them) going from point to point of pts,
    wherever the arrow points"""
    L, ns, world, names, area_of, H = AW.boot(race, cls)
    mock, g = L.globals().MOCK, world[m]
    sx, sy = g[3] / 100, g[4] / 100
    mock.lvl, mock.gametime = level, mock.gametime + 1000
    x, y = pts[0]
    mock.map, mock.px, mock.py = m, x / 100, y / 100
    H.to(area_of.get(m), m, *to)
    points = L.eval("function(ns, H, x, y) local was = ns.GuideMapPoints; ns.GuideMapPoints = function() return "
                    "{ { n = 1, x = x, y = y, where = H.t, title = 'step' } } end; ns.GuideWayReset(); return was end")
    was = points(ns, H, *to)
    looks, wrong, first = 0, 0, None
    try:
        for tx, ty in pts[1:]:
            while (d := math.hypot((tx - x) * sx, (ty - y) * sy)) > step:
                x, y = x + (tx - x) * step / d, y + (ty - y) * step / d
                mock.px, mock.py, mock.gametime = x / 100, y / 100, mock.gametime + step / 4.7
                got = H.look()
                line = [(p.x, p.y) for p in ns.GuideWay(m, True).fromYou.values()]
                yards = sum(math.hypot((a[0] - b[0]) * sx, (a[1] - b[1]) * sy) for a, b in zip(line, line[1:]))
                looks += 1
                if abs(yards - got[0]) > YARDS:
                    wrong += 1
                    first = first or (round(x, 1), round(y, 1), round(got[0]), round(yards))
    finally:
        ns.GuideMapPoints = was
        ns.GuideWayReset()
    return looks, wrong, first


@pytest.mark.parametrize("pts", [
    [(22.5, 70), (24, 55), (27, 43), (31, 36.6)],      # (Shadowprey to where the owner stood)
    [(23, 69), (31, 36.6)],
    [(24, 69), (19, 60), (19, 45), (25, 38), (31, 36.6)]])
def test_the_drawn_way_is_the_arrows_up_desolaces_coast(pts):
    looks, wrong, first = follow(1443, (38.9, 27.2), pts)
    assert looks > 100 and wrong == 0, (wrong, looks, first)


def strays(seed, n, maps=(1413, 1441, 1443, 1446, 1417, 1424, 1434, 1445)):
    """n goes the player's own way, zigzag across a zone with a step at a random spot: what follow says, added up"""
    r, looks, wrong, firsts = random.Random(seed), 0, 0, []
    for _ in range(n):
        m = r.choice(maps)
        spot = lambda: (r.uniform(25, 75), r.uniform(25, 75))  # noqa: E731
        a, w, f = follow(m, spot(), [spot() for _ in range(3)], step=12)
        looks, wrong = looks + a, wrong + w
        if f:
            firsts.append((m, w, a, f))
    return looks, wrong, firsts


def test_the_drawn_way_is_the_arrows_wherever_you_go():
    looks, wrong, firsts = strays(7, 6)
    assert looks > 1000 and wrong <= looks * 0.02, (wrong, looks, firsts)
