"""Downstairs or upstairs (2026-11-27, the owner couldn't find the Captured Scarlet Zealot: he's in the cellar of the
Gallows' End Tavern in Brill, and the arrow pointed at the inn). The game gives an addon no height for you or for anyone,
but Classic's spawns (the cmangos classic-db dump, public data) have one: a quest NPC or object well below the ground
around it is downstairs (a cellar, a crypt, a lower floor), well above it upstairs.

"The ground around it" is judged locally, never by height alone (Undercity is all under the ground, Thunder Bluff all on
top of mesas): the other spawns within RADIUS yards that stand on things (NPCs that walk, and objects that sit on a
floor: chairs, doors, chests, herbs and ore, mailboxes, books; not hanging lights or banners, not event decorations),
those more than MAX_DZ yards above or below left out (the Ruins of Lordaeron over Undercity, the valley under a mesa).
A plane is fitted to them, robustly (Tukey's biweight, so the cellar's own guards and the inn's upper floor don't pull
it), which follows a hillside; the spawn's height above or below that plane is how far up or down it is. Only a
clear floor's height counts (BELOW, ABOVE yards), with enough of the ground found (MIN_GROUND spawns on it, of
MIN_KINDS different things) and the plane not tilted like a cliff (MAX_SLOPE): a hill or a dip is never a floor.

Each NPC and object with at most MAX_SPAWNS spawns is judged at every spawn; it's flagged when they all agree.
"""
from __future__ import annotations

import math

RADIUS = 40.0        # yards round the spawn that count as "around it"
MAX_DZ = 20.0        # yards up or down past which a spawn is another level altogether (not the ground here)
BELOW = 4.0          # yards under the ground: downstairs (a floor is ~5-7 yards; Brill's cellar 7)
ABOVE = 4.5          # yards over it: upstairs
GROUND_BAND = 2.0    # yards from the plane that count as on the ground
MIN_GROUND = 6       # spawns found on the ground round it...
MIN_KINDS = 3        # ...of this many different NPCs or objects
MAX_SLOPE = 0.45     # the ground's tilt (yards up a yard across) past which it's a slope, not a floor
MAX_FLOOR = 11.0     # yards: farther up or down than a floor or two is a terrace or a cliff (Undercity's rings, a mesa)
STACK = 12.0         # yards: the ground's own spawns this near across, over or under it (it's in a building, not by a drop)
MAX_SPAWNS = 4       # NPCs and objects with more spawns than this aren't judged (a mob camp, a field of crates)
TUKEY = 3.0          # the robust fit's width (yards): farther from the plane counts for nothing
CELL = RADIUS

# object types that sit on a floor or on the ground (gameobject_template.type): 0 door, 1 button, 2 quest giver,
# 3 chest (and herbs, ore), 7 chair, 8 spell focus (a fire, an anvil), 9 text (a book), 10 goober (most quest objects),
# 19 mailbox, 23 meeting stone. Not 5 (generic: hanging lights, banners, bats on the ceiling) or 6 (traps)
FLOOR_OBJECTS = frozenset({0, 1, 2, 3, 7, 8, 9, 10, 19, 23})
AIR = 4              # creature_template.InhabitType 4: flies (not standing on anything)


def _fit(pts, w):
    """Weighted least squares z = a*x + b*y + c over pts [(x, y, z)]: (a, b, c), or None when it's degenerate."""
    sw = sx = sy = sz = sxx = sxy = syy = sxz = syz = 0.0
    for (x, y, z), wi in zip(pts, w):
        if wi <= 0:
            continue
        sw += wi; sx += wi * x; sy += wi * y; sz += wi * z
        sxx += wi * x * x; sxy += wi * x * y; syy += wi * y * y; sxz += wi * x * z; syz += wi * y * z
    if sw <= 0:
        return None
    # normal equations [[sxx sxy sx] [sxy syy sy] [sx sy sw]] (a b c) = (sxz syz sz)
    m = [[sxx, sxy, sx, sxz], [sxy, syy, sy, syz], [sx, sy, sw, sz]]
    for col in range(3):
        piv = max(range(col, 3), key=lambda r: abs(m[r][col]))
        if abs(m[piv][col]) < 1e-9:
            return None
        m[col], m[piv] = m[piv], m[col]
        for r in range(3):
            if r != col:
                f = m[r][col] / m[col][col]
                for k in range(col, 4):
                    m[r][k] -= f * m[col][k]
    return m[0][3] / m[0][0], m[1][3] / m[1][1], m[2][3] / m[2][2]


def height_over_ground(spot, ground) -> float | None:
    """Yards the spot (x, y, z) stands over the ground round it (negative: under it), from ground [(x, y, z, kind)]
    (the other spawns near it, any distance and height: the ones that count are picked here), or None when the
    ground isn't clear enough to say (too few spawns on it, too few kinds, or a slope)."""
    sx, sy, sz = spot
    pts, kinds = [], []
    for x, y, z, kind in ground:
        dx, dy, dz = x - sx, y - sy, z - sz
        if dx * dx + dy * dy <= RADIUS * RADIUS and abs(dz) <= MAX_DZ:
            pts.append((dx, dy, dz))
            kinds.append(kind)
    if len(pts) < MIN_GROUND:
        return None
    # start flat at the median height, then reweight (Tukey's biweight) a few times
    zs = sorted(p[2] for p in pts)
    plane = (0.0, 0.0, zs[len(zs) // 2])
    for _ in range(8):
        a, b, c = plane
        w = []
        for x, y, z in pts:
            u = (z - (a * x + b * y + c)) / TUKEY
            w.append((1 - u * u) ** 2 if abs(u) < 1 else 0.0)
        got = _fit(pts, w)
        if got is None:
            # (all on one line, or too few left: a level floor through those that are on it)
            on = [z for (x, y, z), wi in zip(pts, w) if wi > 0]
            if not on:
                return None
            got = (0.0, 0.0, sum(on) / len(on))
        if max(abs(g - p) for g, p in zip(got, plane)) < 0.01:
            plane = got
            break
        plane = got
    a, b, c = plane
    if math.hypot(a, b) > MAX_SLOPE:
        return None
    h = -c   # (the spot is at 0, 0, 0: the plane's height there is c)
    res = [(z - (a * x + b * y + c), x * x + y * y, k) for (x, y, z), k in zip(pts, kinds)]
    on = [k for r, _, k in res if abs(r) <= GROUND_BAND]
    if len(on) < MIN_GROUND or len(set(on)) < MIN_KINDS:
        return None
    if abs(h) < min(BELOW, ABOVE):
        return h   # (on the ground: nothing more to check)
    # a floor up or down, not a terrace beside the ground: no more than a floor or two away, the ground's spawns close
    # by across (over or under it), and the spot's own level not busier than the ground (Booty Bay's decks, a city's
    # two rings: neither is the ground)
    own = sum(1 for r, _, _ in res if abs(r - h) <= GROUND_BAND)
    if abs(h) > MAX_FLOOR or own > len(on) or not any(abs(r) <= GROUND_BAND and d2 <= STACK * STACK for r, d2, _ in res):
        return None
    return h


def floor_of(heights) -> int:
    """-1 downstairs, 1 upstairs, 0 neither, from a thing's spawns' heights over the ground (None: not judged): every
    spawn judged must agree, and at least one must be"""
    hs = [h for h in heights if h is not None]
    if not hs or len(hs) < len(heights):
        return 0
    if all(h <= -BELOW for h in hs):
        return -1
    if all(h >= ABOVE for h in hs):
        return 1
    return 0


def floors(spawns, ground) -> dict:
    """{(kind, id): -1 or 1} for the NPCs and objects downstairs or upstairs.
    spawns: [(kind "n"/"o", id, map, x, y, z)] for the things to judge (each with all its spawns);
    ground: [(kind, id, map, x, y, z)] for everything standing on something (ground_points)."""
    grid = {}
    for kind, i, m, x, y, z in ground:
        grid.setdefault((m, int(x // CELL), int(y // CELL)), []).append((x, y, z, (kind, i)))
    by_thing = {}
    for kind, i, m, x, y, z in spawns:
        by_thing.setdefault((kind, i), []).append((m, x, y, z))
    out = {}
    for key, pts in by_thing.items():
        if len(pts) > MAX_SPAWNS:
            continue
        heights = []
        for m, x, y, z in pts:
            cx, cy = int(x // CELL), int(y // CELL)
            near = [g for gx in (cx - 1, cx, cx + 1) for gy in (cy - 1, cy, cy + 1) for g in grid.get((m, gx, gy), ())
                    if g[3] != key]   # (not its own other spawns)
            heights.append(height_over_ground((x, y, z), near))
        f = floor_of(heights)
        if f:
            out[key] = f
    return out


def ground_points(data: dict, cols: dict) -> list:
    """[(kind, id, map, x, y, z)]: every spawn in the dump standing on something (not flying, not an object hung up or a
    trap, not one an event puts there: a Hallow's End pumpkin, a Winter Veil present)"""
    def ix(table, *names):
        cs = cols.get(table) or []
        return [cs.index(n) for n in names] if all(n in cs for n in names) else None
    out = []
    events = set()
    for t in ("game_event_creature", "game_event_gameobject"):
        i = ix(t, "guid", "event")
        for r in data.get(t) or () if i else ():
            if int(r[i[1]]) > 0:
                events.add((t[11], int(r[i[0]])))   # ("c" or "g", guid)
    ti = ix("creature_template", "Entry", "InhabitType")
    air = {int(r[ti[0]]) for r in data.get("creature_template") or () if int(r[ti[1]]) == AIR} if ti else set()
    oi = ix("gameobject_template", "entry", "type")
    floor_objs = {int(r[oi[0]]) for r in data.get("gameobject_template") or () if int(r[oi[1]]) in FLOOR_OBJECTS} if oi else set()
    for table, kind, ok in (("creature", "n", lambda e: e not in air), ("gameobject", "o", lambda e: e in floor_objs)):
        i = ix(table, "guid", "id", "map", "position_x", "position_y", "position_z")
        if not i:
            continue
        tag = "c" if kind == "n" else "g"
        main = _main_spawn(data, cols, table)
        for r in data.get(table) or ():
            e = main.get(int(r[i[0]]), 0)
            if e and ok(e) and (tag, int(r[i[0]])) not in events:
                out.append((kind, e, int(r[i[2]]), float(r[i[3]]), float(r[i[4]]), float(r[i[5]])))
    return out


def all_spawns(data: dict, cols: dict) -> list:
    """[(kind, id, map, x, y, z)]: the spawns of every NPC and of every object that sits on something (FLOOR_OBJECTS:
    not a sign or a lamp hung on a wall), the things judged (events' own spawns too)"""
    oi = [cols.get("gameobject_template", []).index(n) for n in ("entry", "type")]         if all(n in cols.get("gameobject_template", []) for n in ("entry", "type")) else None
    floor_objs = {int(r[oi[0]]) for r in data.get("gameobject_template") or () if int(r[oi[1]]) in FLOOR_OBJECTS} if oi else set()
    from .classicdb import spawn_places
    # (an NPC or object at each spawn the game may put it at: its id 0 ones too, classicdb.spawn_entries; 2026-12-07:
    # 3,614 object spawns, the Plaguelands' Plaguebloom, the Sunken Temple's Atal'ai Artifacts, had been left out)
    out = [("n", e, int(m), float(x), float(y), float(z))
           for e, pts in spawn_places(data, cols, "map", "position_x", "position_y", "position_z").items()
           for _, m, x, y, z in pts]
    out += [("o", e, int(m), float(x), float(y), float(z))
            for e, pts in spawn_places(data, cols, "map", "position_x", "position_y", "position_z", kind="gameobject").items()
            if e in floor_objs for _, m, x, y, z in pts]
    return out


def _main_spawn(data: dict, cols: dict, table: str = "creature") -> dict:
    """{guid: the creature (or object, table "gameobject") it most often is} (classicdb.spawn_entries: an id 0 spawn's
    pick too), a spawn being one point of ground whichever stands there"""
    from .classicdb import spawn_entries
    return {g: max(es, key=lambda x: (x[1], -x[0]))[0] for g, es in spawn_entries(data, cols, table).items() if es}
