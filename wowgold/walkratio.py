"""The walk on foot over the straight line between two points of a zone, for the route planner (journey), its measure
(routetime) and the play-through (tools/playthrough.py): stage 2 of the walking map (2026-12-01, the owner: "work on
improvements and simulate what you need to"). The guide in the game walks the walking map itself (Walk.lua); these ask
millions of times, so walkratio_data.py (tools/terrain.py ratios, from WoW Forever's own terrain) holds per zone a
lattice of points and the walk between each two over their straight line. Two points: their lattice points' ratio (1
in one lattice square: the straight line, as before). No data for a zone: 1."""
from __future__ import annotations

import base64

try:
    from . import walkratio_data as _D
except ImportError:   # (none built yet: the straight line everywhere)
    _D = None

UNREACHED = 2.5      # no way on foot inside the zone between them (an island, a cave's other side): this many times
MAX_FACTOR = 4.0     # the most a walk counts over its straight line
_bytes: dict = {}


def _zone(area):
    if _D is None:
        return None
    b = _bytes.get(area)
    if b is None:
        z = _D.ZONES.get(area)
        b = _bytes[area] = base64.b64decode(z[3]) if z else b""
    return b or None


def area_of_map(ui_map) -> int | None:
    """the Questie area whose lattice a game map (ui map id) goes by"""
    return _D.MAPS.get(ui_map) if _D is not None else None


def factor(area, a, b, by_map: bool = False) -> float:
    """the walk between a and b (map percent, (x, y)) on zone area (Questie's; by_map: the game's ui map id) over their
    straight line: 1 or more"""
    if a is None or b is None:
        return 1.0
    if by_map:   # (a game map id; or, where the caller has no maps yet, the Questie area itself: the route build's)
        area = area_of_map(area) or (area if _D is not None and area in _D.ZONES else None)
    q = _zone(area) if area is not None else None
    if not q:
        return 1.0
    L = _D.LATTICE

    def cell(p):
        ix = min(L - 1, max(0, int(p[0] / 100 * L)))
        iy = min(L - 1, max(0, int(p[1] / 100 * L)))
        return iy * L + ix
    i, j = cell(a), cell(b)
    if i == j:
        return 1.0
    v = q[i * L * L + j]
    if v == _D.RATIO_NONE:
        return UNREACHED
    return min(MAX_FACTOR, 1.0 + v / _D.RATIO_STEP)
