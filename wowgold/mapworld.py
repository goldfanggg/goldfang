"""Where a point of a zone map is in the world, in yards, by the game's own numbers (mapworld_data.py, tools/map_world.py).

2026-12-24, the play review: the planner and the play-through placed the zones by hand-typed percents of a continent taken
for a square 36,000 yards a side. Kalimdor's map is 36,800 by 24,533: north to south every trip read half as long again,
the zones 1.7 times too far apart in the middle, and the sizes of Mulgore, Hillsbrad and the Eastern Plaguelands were
Classic's. Every distance between zones comes from here now."""
from __future__ import annotations

from . import mapworld_data as _D

BY_NAME = {v[6]: v for v in _D.MAPS.values()}
BY_AREA = {v[1]: v for v in _D.MAPS.values()}
KALIMDOR, AZEROTH = 1, 0   # (the game's instance maps)


def size(name):
    """(width, height) in yards of a zone's map by its name, or None"""
    v = BY_NAME.get(name)
    return (v[5], v[4]) if v else None


def world(m, x: float, y: float):
    """(instance map, north, west) in yards of a point (percent) of map m: the game's map id, or its area's; None: no map"""
    v = _D.MAPS.get(m) or BY_AREA.get(m)
    return (v[0], v[2] - v[4] * y / 100, v[3] - v[5] * x / 100) if v else None


def centre(name):
    """(instance map, north, west) of the middle of a zone's map by its name, or None"""
    v = BY_NAME.get(name)
    return (v[0], v[2] - v[4] / 2, v[3] - v[5] / 2) if v else None


def geo(name, span: float):
    """("K" or "E", east, south) of the middle of a zone's map from the world's middle, in hundredths of span yards: the
    planner's place for a zone (journey.GEO)"""
    c, north, west = centre(name)
    return "K" if c == KALIMDOR else "E", -west / span * 100, -north / span * 100
