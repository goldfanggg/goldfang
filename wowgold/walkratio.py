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

FAR_NONE = 1.4       # a walk between zones where the table has no point: about the middle of them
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
    """the Questie area whose lattice a game map (ui map id) goes by; one with no lattice (Forever's own Zephras Isle),
    the game's own area for it (2026-12-29: None left the island's quests out of the route search)"""
    area = _D.MAPS.get(ui_map) if _D is not None else None
    if area is None:
        from .mapworld_data import MAPS
        area = MAPS[ui_map][1] if ui_map in MAPS else None
    return area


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


_far: dict = {}


def _far_table(cont):
    t = _far.get(cont)
    if t is None:
        z = getattr(_D, "FAR", {}).get(cont) if _D is not None else None
        t = _far[cont] = (z[0], z[1], z[2], z[3], {k: i for i, k in enumerate(z[4])}, base64.b64decode(z[5])) if z else ()
    return t


def far(a, b) -> float:
    """the walk between two world points ((instance map, north, west), yards) over their straight line, for the ways from
    zone to zone: by a lattice of points over the whole continent (terrain.py ratios, FAR_STEP yards). 1 without the
    tables, on two continents or in one lattice square. (2026-12-24: such a walk had counted as a straight line)"""
    if _D is None or a is None or b is None or a[0] != b[0]:
        return 1.0
    t = _far_table(a[0])
    if not t:
        return 1.0
    step, north, west, cols, nodes, q = t

    def node(p):
        r, c = int((north - p[1]) // step), int((west - p[2]) // step)
        for dr, dc in ((0, 0), (0, 1), (1, 0), (0, -1), (-1, 0), (1, 1), (1, -1), (-1, 1), (-1, -1)):
            i = nodes.get((r + dr) * cols + c + dc)
            if i is not None:
                return i
        return None
    i, j = node(a), node(b)
    if i == j and i is not None:
        return 1.0
    if i is None or j is None:
        return FAR_NONE
    v = q[i * len(nodes) + j]
    if v == _D.RATIO_NONE:
        return UNREACHED
    return min(MAX_FACTOR, 1.0 + v / _D.RATIO_STEP)
