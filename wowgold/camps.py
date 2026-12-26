"""Camps of hostile mobs, for the arrow to go round (2026-11-25, the owner: "shouldn't the pathing just avoid those areas
rather than have me walk through them?").

Every NPC in Questie's Forever data that isn't friendly to your side (its friendlyToFaction is empty, or the other
side's: an aggressive mob, or the other faction's guards), its spawns grouped into camps: spawns of one mob within LINK
map percent of each other, two or more. A camp is a circle (the middle of its spawns, out to the farthest) with its
levels; Goldfang's arrow goes round the camps 3 or more levels over you (Paths.lua, ns.DangerVia). Neutral beasts
(plainstriders, kodos: friendly to both sides in the data) aren't camps: they leave you alone.

Quests.lua carries them per area: "x,y,r,min,max,e,f,name;..." (map percent; e: 1 elite, 2 underground, 3 both; f: the
side it's friendly to, "" for none).

Underground (2026-12-12 in game, the owner at 28 in Hillsbrad, the arrow round "a level 31-32 camp", the Ferocious Yetis
in their cave under the hill: "the quest was just straight forwards, there's no reason to go in the cave"): a mob whose
Classic spawns are nearly all well under the ground (wowgold/underground_data.py, tools/terrain.py underground) makes
camps you meet only inside: the way on the surface doesn't go round them; a step inside still counts them."""
from __future__ import annotations

import math
from collections import defaultdict

from . import questie as Q
from .underground_data import UNDERGROUND

LINK = 4.0        # map percent: spawns of one mob this close are one camp
MIN_SPAWNS = 2    # a lone spawn isn't a camp (a wanderer, a rare)
MIN_LEVEL = 4     # under this nothing's a danger to anyone it's over by 3
MAX_R = 15.0      # map percent: a camp wider than this is a mob spread over the zone, not a place to go round
# Forever's own NPCs (ids from FOREVER_ID) with no side in the data, ODD_OVER levels or more over their area's usual mob:
# not camps (2026-11-27 in game, the owner at Deathguard Bartholomew: the arrow said "elite camp, level 60 (Harvest
# Golem V000-A)" in Brill and went round it; 52 spawns of a level 60 elite in Tirisfal's fields, 160 in Westfall's)
FOREVER_ID, ODD_OVER = 200000, 20
# a Forever NPC with no side (the data hasn't one) within TOWN_NEAR map percent of one side's NPCs is one of the town's,
# not a camp (2026-12-01 in game, the owner in the Barrens, the arrow to Thunder Bluff's trainer: "camp, level 47 (Sky
# Earthtotem)", a Forever NPC on Thunder Bluff's mesas among the Bluffwatchers)
TOWN_NEAR = 6.0
# a Forever NPC's spots PATROL_MIN or more, each about PATROL_STEP map percent or less from the next: where one mob
# roams, not a camp (2026-12-08 in game, the owner in the Charred Vale: "Elite camp, level 25" under every harpy and the
# Gaea Dirt Mound, from Primordial Anomaly's 52 spots strung 0.7% apart along a path: one roaming elite, a circle over
# the vale). 420 of Forever's 1,973 groups; Classic's own camps aren't touched
PATROL_MIN, PATROL_STEP = 20, 1.0


def _clusters(pts: list) -> list[list]:
    """single-link groups of points within LINK of each other"""
    left = list(pts)
    out = []
    while left:
        group = [left.pop()]
        i = 0
        while i < len(group):
            gx, gy = group[i]
            near = [p for p in left if (p[0] - gx) ** 2 + (p[1] - gy) ** 2 <= LINK ** 2]
            for p in near:
                left.remove(p)
            group += near
            i += 1
        out.append(group)
    return out


def _patrol(g: list) -> bool:
    """a roaming mob's path, not a camp: PATROL_MIN spots or more, each PATROL_STEP or less from its nearest (median)"""
    if len(g) < PATROL_MIN:
        return False
    nn = sorted(min(((x - a) ** 2 + (y - b) ** 2) ** 0.5 for (a, b) in g if (a, b) != (x, y)) for (x, y) in g)
    return nn[len(nn) // 2] <= PATROL_STEP


def build(addons: str) -> dict[int, str]:
    """{area: "x,y,r,min,max,e,f,name;..."} for every hostile mob's camps; {} without QuestieDB"""
    meta = Q._meta(addons)
    if not meta:
        return {}
    camps = defaultdict(list)
    towns = defaultdict(list)   # (area -> where one side's NPCs stand, every spawn: the towns)
    for k in meta:
        if not (k.startswith("X-Npc-") and k.endswith("-S")):
            continue
        r = Q._row(meta, k)
        s = {i + 1: v for i, v in enumerate(r)} if isinstance(r, list) else (r if isinstance(r, dict) else {})
        name, lo, hi, rank, friend = s.get(1), s.get(4), s.get(5) or s.get(4), s.get(6), s.get(13)
        if not name or not isinstance(lo, int) or not isinstance(hi, int) or hi < MIN_LEVEL:
            continue
        if friend == "AH":   # (neutral, or friendly to both: leaves you alone)
            continue
        if isinstance(friend, str) and friend not in ("A", "H"):
            continue
        nid = int(k.split('-')[2]) if k.split('-')[2].isdigit() else 0
        # (gives or takes quests, Questie's questStarts and questEnds: a townsperson, side or none in the data; Bashana
        # Runetotem in Thunder Bluff)
        if Q._row(meta, f"X-Npc-{k.split('-')[2]}-10") or Q._row(meta, f"X-Npc-{k.split('-')[2]}-11"):
            continue
        spawns = Q.zone_map(Q._row(meta, f"X-Npc-{k.split('-')[2]}-7"))
        if not isinstance(spawns, dict):
            continue
        for area, pts in spawns.items():
            if not isinstance(area, int) or not isinstance(pts, list):
                continue
            xy = {(round(p[0], 1), round(p[1], 1)) for p in pts
                  if isinstance(p, list) and len(p) >= 2 and all(isinstance(c, (int, float)) for c in p[:2]) and p[0] >= 0}
            if friend in ("A", "H"):
                towns[area].extend(xy)
            for g in _clusters(sorted(xy)):
                if len(g) < MIN_SPAWNS:
                    continue
                if nid >= FOREVER_ID and _patrol(g):
                    continue
                cx, cy = sum(p[0] for p in g) / len(g), sum(p[1] for p in g) / len(g)
                rad = max(((p[0] - cx) ** 2 + (p[1] - cy) ** 2) ** 0.5 for p in g)
                if rad > MAX_R:
                    continue
                elite = (1 if rank in (1, 2, 3) else 0) + (2 if nid in UNDERGROUND else 0)
                camps[area].append((round(cx, 1), round(cy, 1), round(rad, 1), lo, hi, elite, friend or "",
                                    str(name).replace(";", " ").replace(",", " "), nid))
    for area, v in camps.items():   # (ODD_OVER: an area's usual mob, the middle of its camps' top levels)
        his = sorted(c[4] for c in v)
        usual = his[len(his) // 2]
        here = towns.get(area) or []

        def in_town(c):
            return any((c[0] - o[0]) ** 2 + (c[1] - o[1]) ** 2 <= TOWN_NEAR ** 2 for o in here)
        camps[area] = [c for c in v if not (c[8] >= FOREVER_ID and not c[6] and (c[4] >= usual + ODD_OVER or in_town(c)))]
    return {a: ";".join("%s,%s,%s,%d,%d,%d,%s,%s" % c[:8] for c in sorted(v)) for a, v in sorted(camps.items()) if v}


# ------------------------------------------------------------------------------------------------ the way round
# The same as Danger.lua's (the arrow), for the route planner's walking cost (journey.Journey.detour) and the
# play-through: a camp is in the way when its lowest level (an elite ELITE_PLUS more) is DANGER_OVER or more over yours
DANGER_OVER, ELITE_PLUS, PAD, SIDE, DEPTH = 3, 3, 20.0, 1.3, 3


SIDES = ("", "A", "H")
ANY_LEVEL, ANY_CODE = 9999, 77   # (a level the data has none of: "??")


def pack(s: str) -> str:
    """build's text for an area as the addon keeps it (guide format 2, 2026-12-23 memory pass: 179 KB of text, a mob's name
    once a camp): "!" and "name,camps" for each mob, comma-separated, a camp nine characters from "0" up: x, y and r in
    tenths of a percent (two each, base 32), its lowest and highest level, elite + 4 * side. As text when one doesn't fit"""
    two = lambda v: chr(48 + v // 32) + chr(48 + v % 32)
    by: dict[str, list] = {}
    for c in s.split(";"):
        p = c.split(",")
        try:
            x, y, r = (round(float(v) * 10) for v in p[:3])
            lo, hi = (ANY_CODE if int(v) == ANY_LEVEL else int(v) if int(v) < ANY_CODE else -1 for v in p[3:5])
            if len(p) != 8 or not p[7] or min(lo, hi) < 0 or not all(0 <= v < 1024 for v in (x, y, r)):
                return s
            by.setdefault(p[7], []).append(two(x) + two(y) + two(r) + chr(48 + lo) + chr(48 + hi)
                                           + chr(48 + int(p[5]) + 4 * SIDES.index(p[6])))
        except ValueError:
            return s
    out = "!" + ",".join(f"{n},{''.join(v)}" for n, v in sorted(by.items()))
    return out if parse(out) == sorted(parse(s), key=_order) else s


def _order(c: tuple) -> tuple:
    return c[:5] + (c[5] + 2 * c[8], c[6], c[7])   # (build's: the text's fields in turn)


def _unpack(s: str) -> list[tuple]:
    out, v = [], s[1:].split(",")
    for name, p in zip(v[::2], v[1::2]):
        n = [ord(ch) - 48 for ch in p]
        for k in range(0, len(n), 9):
            a, b, c, d, e, f, lo, hi, g = n[k:k + 9]
            out.append(((a * 32 + b) / 10, (c * 32 + d) / 10, (e * 32 + f) / 10, ANY_LEVEL if lo == ANY_CODE else lo,
                        ANY_LEVEL if hi == ANY_CODE else hi, g % 2 == 1, SIDES[g // 4], name, g % 4 >= 2))
    return sorted(out, key=_order)


def parse(s: str) -> list[tuple]:
    """an area's camps, as text or packed -> [(x, y, r, lo, hi, elite, friendly to, name, underground), ...]"""
    if (s or "").startswith("!"):
        return _unpack(s)
    out = []
    for c in (s or "").split(";"):
        p = c.split(",")
        if len(p) >= 8:
            out.append((float(p[0]), float(p[1]), float(p[2]), int(p[3]), int(p[4]), p[5] in ("1", "3"), p[6], p[7],
                        p[5] in ("2", "3")))
    return out


def dangers(camps: list[tuple], level: int, side: str, w: float, h: float) -> list[tuple]:
    """the camps well over you, in yards: [(x, y, R), ...] (not the underground ones: the way's on the surface)"""
    return [(c[0] * w / 100, c[1] * h / 100, c[2] * (w + h) / 200 + PAD) for c in camps
            if c[6] != side and c[3] + (ELITE_PLUS if c[5] else 0) >= level + DANGER_OVER and not (len(c) > 8 and c[8])]


def _first_in(lst, a, b):
    (ax, ay), (bx, by) = a, b
    dx, dy = bx - ax, by - ay
    len2 = dx * dx + dy * dy
    if len2 <= 0:
        return None
    best, bt = None, None
    for d in lst:
        x, y, R = d
        if (x - ax) ** 2 + (y - ay) ** 2 <= R * R or (x - bx) ** 2 + (y - by) ** 2 <= R * R:
            continue
        t = ((x - ax) * dx + (y - ay) * dy) / len2
        if 0 < t < 1:
            qx, qy = ax + t * dx, ay + t * dy
            if (x - qx) ** 2 + (y - qy) ** 2 < R * R and (bt is None or t < bt):
                best, bt = d, t
    return best


def _in_any(lst, x, y) -> bool:
    return any((d[0] - x) ** 2 + (d[1] - y) ** 2 <= d[2] * d[2] for d in lst)


def via(lst, a, b):
    """where to head from a to b (yards) to go round the camps in lst, or None: straight"""
    d = _first_in(lst, a, b)
    if d is None:
        return None
    ax, ay = a
    bx, by = b
    wx = wy = None
    for _ in range(DEPTH):
        dx, dy = bx - ax, by - ay
        ln = (dx * dx + dy * dy) ** 0.5
        nx, ny = -dy / ln, dx / ln
        out = d[2] * SIDE + PAD
        best = None
        for s in (1, -1):
            cx, cy = d[0] + s * nx * out, d[1] + s * ny * out
            l = ((cx - ax) ** 2 + (cy - ay) ** 2) ** 0.5 + ((bx - cx) ** 2 + (by - cy) ** 2) ** 0.5
            if _in_any(lst, cx, cy):
                l *= 4
            if best is None or l < best[0]:
                best = (l, cx, cy)
        wx, wy = best[1], best[2]
        nxt = _first_in(lst, a, (wx, wy))
        if nxt is None or nxt is d:
            break
        d, bx, by = nxt, wx, wy
    return wx, wy


def path_yards(lst, a, b, hops: int = 8) -> float:
    """the walk from a to b (yards) going round the camps in lst, as the arrow takes you"""
    total, cur = 0.0, a
    for _ in range(hops):
        v = via(lst, cur, b)
        if v is None:
            break
        total += ((v[0] - cur[0]) ** 2 + (v[1] - cur[1]) ** 2) ** 0.5
        cur = v
    return total + ((b[0] - cur[0]) ** 2 + (b[1] - cur[1]) ** 2) ** 0.5


# ------------------------------------------------------------------------------------------------ the guide's hold
# Danger.lua's ns.DangerLift, the same (2026-11-27, the owner, on a level 6 priest sent to Seeking Refuge, an escort whose
# giver stands on the edge of the Vile Fin camp): a quest whose giver or objectives are in a camp well over you is held
# until you're clear of it. The game holds it from your live level (Guide.lua); the planner takes the level it's clear
# from as the quest's own required level (journey.HOLD), so the route plans it where you'll be by then.
HOLD_OVER, HOLD_BAND, HOLD_SHARE = 2, 1, 0.5
HOLD_NEAR, HOLD_NEAR_ESCORT, HOLD_MIN, HOLD_POP, HOLD_TOP, HOLD_ODD = 60.0, 100.0, 3, 5, 63, 10


def _mob_points(camps: dict, npcs: dict, yards) -> dict:
    """{area: {mob name: [(x, y) yards, ...]}}: each camp's mob's spawns on its area, from the quest data's NPCs (as
    Danger.lua's mobsOf has them)"""
    want = defaultdict(set)
    for a, lst in camps.items():
        for c in lst:
            want[c[7]].add(a)
    out: dict = defaultdict(lambda: defaultdict(list))
    for n in npcs.values():
        areas = want.get(n.get("name"))
        if not areas:
            continue
        for a, pts in (n.get("spawns") or {}).items():
            if a in areas:
                w, h = yards(a)
                out[a][n["name"]] += [(p[0] * w / 100, p[1] * h / 100) for p in pts]
    return out


def lift_of(spawns: dict, escort, own: set, qlvl, camps: dict, mobs: dict, yards) -> int:
    """the level a giver's or an objective's spawns ({area: [(x, y), ...]} map percent) are clear of camps well over you
    from (0: never held): Danger.lua's ns.DangerLift. camps: {area: parse()}; mobs: _mob_points"""
    over = HOLD_OVER if escort else DANGER_OVER
    near = HOLD_NEAR_ESCORT if escort else HOLD_NEAR
    lifts = []
    for a, pts in (spawns or {}).items():
        lst = camps.get(a)
        w, h = yards(a) if lst else (0, 0)
        for p in pts:
            best = 0
            if lst and w and h:
                x, y = p[0] * w / 100, p[1] * h / 100
                for c in lst:
                    lv = c[3] + (ELITE_PLUS if c[5] else 0) - over + 1
                    if lv <= best or c[6] != "" or c[3] > HOLD_TOP or (qlvl and c[3] >= qlvl + HOLD_ODD):
                        continue
                    if c[7] in own and qlvl and c[4] <= qlvl + HOLD_BAND:
                        continue
                    cx, cy, R = c[0] * w / 100, c[1] * h / 100, c[2] * (w + h) / 200 + PAD
                    d2 = (cx - x) ** 2 + (cy - y) ** 2
                    if d2 > (R + near) ** 2:
                        continue
                    mp = mobs.get(a, {}).get(c[7])
                    if mp is None:
                        ok = R - PAD <= HOLD_NEAR and d2 <= R * R
                    else:
                        ok = len(mp) >= HOLD_POP and sum(1 for m in mp if (m[0] - x) ** 2 + (m[1] - y) ** 2 <= near * near) >= HOLD_MIN
                    if ok:
                        best = lv
            lifts.append(best)
    if not lifts:
        return 0
    lifts.sort(reverse=True)
    return lifts[max(1, math.ceil(len(lifts) * HOLD_SHARE)) - 1]


FIGHT_TOP = 63  # levels: an NPC over this isn't a mob (Forever's 9999; Danger.lua's HOLD_TOP)
FIGHT_NEAR = 3  # levels over the quest's: a kind at most this far over it is one it's done on (Guide.lua's FIGHT_NEAR)
FIGHT_POP = 5   # spawns: a kind with fewer is a named one, counted only when there's nothing else (Guide.lua's fightLevel)


def fight_level(x: dict, npcs: dict, items: dict):
    """(level, lowest, highest, commonest's name) you fight at for a quest's objectives: its kill objectives' mobs and
    its items' droppers, each kind by how many of it there are (a named one only when there's nothing else), at the
    middle of its levels; None with no mobs to fight. Guide.lua's fightLevel, its twin (2026-12-01 in game, the owner, a
    level 12 sent to Harpy Raiders, a level 15 quest whose talons drop from harpies of 14 to 18: "why am i being sent
    here at level 12?")"""
    o = x.get("obj") or {}
    kinds = set(o.get("n") or [])
    for i in o.get("i") or []:
        kinds |= set((items.get(i) or {}).get("n") or [])
    rows = []
    for n in kinds:
        m = npcs.get(n) or {}
        if m.get("min") is None or m.get("max") is None or m["max"] > FIGHT_TOP or m.get("f"):
            continue   # (not WoW Forever's level 9999: an NPC no mob is; nor a friendly one, someone to speak to)
            # (a neutral dropper of its items is passed over here too; the game's fightLevel counts it since 2026-12-13.
            # Counted here as well, the route planned round what it holds: the play-through to 60 Orc -0.8 h, Human
            # +5.5 h; in the game only, +0.5 and +1.3 h. Left as it was)
        rows.append((m, sum(len(p) for p in (m.get("spawns") or {}).values())))
    # (the kinds you can fight at the quest's own level, FIGHT_NEAR over it at most: an item many mobs drop is had from
    # those; none of them and there's no fight to go by: the data's odd)
    rows = [(m, c) for m, c in rows if m["min"] <= int(x.get("lvl") or 0) + FIGHT_NEAR]
    common = any(c >= FIGHT_POP for _, c in rows)
    use = [(m, max(1, c)) for m, c in rows if not common or c >= FIGHT_POP]
    if not use:
        return None
    w = sum(c for _, c in use)
    lvl = sum(c * (m["min"] + min(m["max"], m["min"] + 2)) / 2 for m, c in use) / w   # (a spread of 2 at most: 16-60)
    top = max(use, key=lambda r: r[1])[0]
    return lvl, min(m["min"] for m, _ in use), max(m["max"] for m, _ in use), top.get("name")


def hold_lifts(db: dict, quests: dict | None = None) -> dict[int, int]:
    """{quest: the level it's no longer held from (Guide.lua's holdOf: its giver's and its objectives', the higher)} for
    the quests with a hold (over 1); not group quests. The zones' sizes: the database's (as guide.set_zones has them)."""
    from . import guide as G
    camps = {int(a): parse(v) for a, v in (db.get("camps") or {}).items()}
    if not camps:
        return {}
    npcs, objects, items = db.get("npcs") or {}, db.get("objects") or {}, db.get("items") or {}
    names, measured = db.get("zones") or {}, db.get("yards") or {}

    def yards(a):
        n = names.get(a)
        return measured.get(n) or G.ZONE_YARDS.get(n) or G.DEFAULT_YARDS
    mobs = _mob_points(camps, npcs, yards)
    out = {}
    for q, x in (quests if quests is not None else db.get("quests") or {}).items():
        if x.get("grp"):
            continue
        o = x.get("obj") or {}
        own, things = set(), []
        for n in o.get("n") or []:
            if n in npcs:
                own.add(npcs[n].get("name"))
                things.append(npcs[n].get("spawns") or {})
        for ob in o.get("o") or []:
            if ob in objects:
                things.append(objects[ob].get("spawns") or {})
        for i in o.get("i") or []:
            it = items.get(i) or {}
            allp = defaultdict(list)
            for n in it.get("n") or []:
                if n in npcs:
                    own.add(npcs[n].get("name"))
                    for a, pts in (npcs[n].get("spawns") or {}).items():
                        allp[a] += pts
            for ob in it.get("o") or []:
                for a, pts in ((objects.get(ob) or {}).get("spawns") or {}).items():
                    allp[a] += pts
            if allp:
                things.append(allp)
        st = x.get("start") or {}
        # (the game's giver: the first NPC, else the first object)
        who = next((npcs[n] for n in st.get("n") or [] if n in npcs), None) or \
            next((objects[ob] for ob in st.get("o") or [] if ob in objects), None)
        lvl = x.get("lvl")
        g = lift_of(who.get("spawns") or {}, x.get("escort"), own, lvl, camps, mobs, yards) if who else 0
        ol = max([lift_of(t, x.get("escort"), own, lvl, camps, mobs, yards) for t in things] or [0])
        if g > 1 or ol > 1:
            out[q] = max(g, ol)
    return out


# ------------------------------------------------------------------------------------------------ sparse mobs
# A quest done as you go (journey.SPREAD_CELLS: its mobs over the whole zone) only when they're thin on the ground too:
# each of its spawns, from every spawn in the data (not the route data's sample), has SPARSE_NEAR or fewer others within
# SPARSE_R yards, the middle one of them (2026-11-25, the play-through with mobs found as the land has them: of ~300
# quests spread over their zone, 175 had 11 or more neighbours, plentiful and met anyway; holding them all to the end of
# a visit cost walking. Raptor Thieves 4, The Zhevra 5, Plainstrider Menace 7)
SPARSE_R, SPARSE_NEAR = 150.0, 6


def mark_sparse(db: dict, addons: str) -> int:
    """sets each quest's "spread" (True / False) in db: spread over its zone (journey.is_spread) and sparse; the number
    marked True. Needs the zones' sizes (guide.set_zones)."""
    from . import guide as G
    from . import journey as JY
    meta = Q._meta(addons)
    if not meta:
        return 0
    npcs, objects, items = db.get("npcs") or {}, db.get("objects") or {}, db.get("items") or {}
    cache = {}

    def full(nid):
        if nid not in cache:
            raw = Q.zone_map(Q._row(meta, f"X-Npc-{nid}-7"))
            d = defaultdict(list)
            for a, pts in (raw.items() if isinstance(raw, dict) else []):
                for p in pts if isinstance(pts, list) else []:
                    if isinstance(p, list) and len(p) >= 2 and all(isinstance(c, (int, float)) for c in p[:2]) and p[0] >= 0:
                        d[a].append((p[0], p[1]))
            cache[nid] = d
        return cache[nid]
    n = 0
    for x in (db.get("quests") or {}).values():
        x["spread"] = False
        if not JY.is_spread(x, npcs, objects, items):
            continue
        o = x.get("obj") or {}
        mobs = list(o.get("n") or [])
        for i in o.get("i") or []:
            mobs += (items.get(i) or {}).get("n") or []
        per = defaultdict(list)
        for m in mobs:
            for a, pts in full(m).items():
                per[a] += pts
        if not per:   # (objects only: not met as you go, 2026-11-25: Filthy Paws' Miners' Gear was left to the end of
            continue  # Loch Modan and walked to from 1,474 yards)
        a = max(per, key=lambda k: len(per[k]))
        w, h = G.zone_yards(a)
        if not (w and h):
            continue
        yp = [(p[0] * w / 100, p[1] * h / 100) for p in per[a]]
        near = sorted(sum(1 for b in yp if (b[0] - c[0]) ** 2 + (b[1] - c[1]) ** 2 <= SPARSE_R ** 2) - 1 for c in yp)
        if near[len(near) // 2] <= SPARSE_NEAR:
            x["spread"] = True
            n += 1
    return n
