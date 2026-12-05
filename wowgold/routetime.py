"""How long a built levelling route takes to a level, measured one way for every use (2026-11-24): the journey builder
(wowgold.journey.build) picks between its own variants with it, and the same measure is used to review routes.

The route's steps as you'd walk them (walk_of: each where it's done, the giver, the hand-in, the objectives nearest
to where you were), then the time (hours: the walk, each zone's own size, the trips between zones by the flight paths
you've learnt, round the camps well over you, the kills; XP from objectives' kills and hand-ins at your level)."""
from __future__ import annotations

import math

from . import guide as G
from . import walkratio as WR

RACE_BITS = {"Human": 1, "Orc": 2, "Dwarf": 4, "NightElf": 8, "Scourge": 16, "Tauren": 32, "Gnome": 64, "Troll": 128,
             "Skyborne": None}


def walk_of(db: dict, steps: str, race: str | None = None, solo: bool = False, left_out: set | None = None) -> list:
    """[(kind, quest, map, x, y)] along Goldfang's route for the race (other races' starting zones and class legs
    left out; race None: every leg), each step where it's done: the giver, the hand-in, the objectives nearest to where you were.
    solo: as a player who leaves out dungeon and group quests (the spare quests, "s<quest>", in their place); else
    the spare quests are left out. left_out: the quests such a player leaves out, when not those (2026-11-25: the
    play-through says no to dungeon quests and takes group ones, as the guide offers them)."""
    quests, npcs, objects, items = db["quests"], db["npcs"], db["objects"], db["items"]
    maps = db.get("maps") or {}
    bit = RACE_BITS.get(race)
    out, zone, pos, on = [], None, None, True
    spare = {int(t[1:]) for t in steps.split() if t[0] == "s" and t[1:].isdigit()}
    dung = {int(t[1:]) for ds in (db.get("dungeons") or {}).values() for d in ds.values() for t in d["steps"]
            if t[0] == "c"}

    def grouped(q):
        if left_out is not None:
            return q in left_out
        return q in dung or bool((quests.get(q) or {}).get("grp"))

    def xp(q):
        x = quests.get(q) or {}
        return x.get("gx") or x.get("xp") or 0
    turned, debt, seen = set(), 0.0, set()   # (the game's rule: a spare quest is done when quests left out before it are
    if solo:                             # worth more than the spares already turned on)
        for t in steps.split():
            if t[0] == "s" and t[1:].isdigit():
                q = int(t[1:])
                if debt > 0:
                    turned.add(q)
                    debt -= xp(q)
            elif t[0] in "apct":
                for x in t[1:].replace("|", "+").split("+"):
                    if x.isdigit() and int(x) not in seen:
                        seen.add(int(x))
                        if grouped(int(x)):
                            debt += xp(int(x))

    def out_of_it(q):
        if q in spare:
            return q not in turned
        return solo and grouped(q)

    def spot(thing, z, near):
        pts = ((thing or {}).get("spawns") or {}).get(z)
        if not pts:
            return None
        return tuple(min(pts, key=lambda p: (p[0] - near[0]) ** 2 + (p[1] - near[1]) ** 2)) if near else tuple(pts[0])
    for s in steps.split():
        k = s[0]
        if k == "z":
            z = int(s[1:])
            if z != zone:
                pos = None
            zone, on = z, True
            continue
        if k == "r":
            races = int(s[1:])
            on = True if race is None else bool(bit and races & bit) if race != "Skyborne" else races >= 1 << 32
            continue
        if k == "k":
            on = False
            continue
        if not on or k not in "acpt":
            continue
        ids = [int(x) for x in s[1:].replace("|", "+").split("+") if x.isdigit() and not out_of_it(int(x))]
        q = quests.get(ids[0]) if ids else None
        if not q:
            continue
        if k in "ap":
            who = G._who(q.get("start") or {}, npcs, objects)
            if who is None:   # (a quest an item starts: where an object holds the item, journey's Quest.objstart)
                for i in (q.get("start") or {}).get("i") or []:
                    for o in (items.get(i) or {}).get("o") or []:
                        if objects.get(o) and spot(objects[o], zone, pos):
                            who = objects[o]
                            break
                    if who:
                        break
            p = spot(who, zone, pos)
        elif k == "t":
            p = spot(G._who(q.get("finish") or {}, npcs, objects), zone, pos)
        else:
            p = G._objective_pos(q, zone, pos or (50.0, 50.0), npcs, objects, items)
        if p is None:
            continue
        pos = p
        kind = {"a": "accept", "p": "accept", "t": "turnin", "c": "objective"}[k]
        for q2 in ids:
            out.append((kind, q2, int(maps.get(zone) or zone), p[0], p[1]))
    return out


def zone_names(db: dict) -> dict:
    """{the game's map: zone name}, and {zone: its name} for a zone without one (walk_of's map is the zone then).
    2026-11-25: the journey builder's database has no maps yet (questdb.build adds them after the route), so every
    zone was nameless here: each walk at a default zone's size and the trips between zones free"""
    zones = db.get("zones") or {}
    out = {}
    for z, m in (db.get("maps") or {}).items():
        out.setdefault(m, zones.get(z, str(m)))
    for z, n in zones.items():
        out.setdefault(z, n)
    return out


# The time along a walk, measured as the play-through (tools/playthrough.py, the judge of the guide) plays it (2026-11-25:
# this had been the planner's own measure, each quest's estimated minutes and its kills' XP at the planner's count, in
# the walk's order, and it disagreed with the play-through: on the installed route it had the Orc warlock's Fast at 95 h
# to 60 and Gold at 104 h, the play-through 109 and 94 h; of 24 ways to build Fast it chose the Orc's 13th quickest and
# the Human's 11th). What it got wrong: the trips between zones were free (the builder's database has no maps yet:
# zone_names); the quests' kills paid the planner's count of them, half as much again as the play-through's, so the
# route's quests seemed to pay their way (Fast took fewest and the Orc ground 373k XP, Gold 128k); and falling behind
# the route's levels cost nothing, where the guide passes over the quests that go grey, sends you back for those that
# were too high, and has you grind when there's nothing for your level. Now the guide's own choice of each step
# (Guide.lua's: what's left on the map you're on first, in the route's order, then the route's first; a quest more than
# RED_GAP over you waits, a grey one is passed over, a hand-in gone grey waits until you're on its map; nothing to do:
# grind up to where the next quest opens) and the play-through's time: on foot at RUN_YPS (riding from MOUNT_LEVEL:
# run_yps), round the camps well over you (Camps), the trips as the guide has you take them (Travel, below); TALK_SECS
# a step; each objective's kills (its mobs, two for each item or object) at kill_time's for your level, each the XP of a
# kill at your level; a quest's XP at hand-in with the game's cut for one well under you; grinding at GRIND_SHARE of a
# kill every kill_time. (Until 2026-11-30 on foot and KILL_SECS a kill at every level: the figures below.) Measured on
# those 24 ways a side, each played to 60: correlation with the play-through 0.86 (Human warrior) and 0.78 (Orc
# warlock), from 0.30 and -0.44; the quickest chosen for both. 2026-11-26, with Travel and Camps, the 24 ways each side
# builds with live prices and with coin (cap2s), played by an Orc, an Undead, a Human and a Night Elf: correlation
# 0.79-0.94 (from 0.61-0.91), the play-through's quickest chosen in all four; it reads a few hours under for the
# Alliance and over for the Horde (the kills here at KILL_SECS each, the play-through's quicker; and the guide's own
# order, which takes the route's steps a zone at a time across its visits, so not always the route's)
RUN_YPS = 7.0
TALK_SECS = 5.0
KILL_SECS = 25.0     # (a kill's time with no level given; by level, kill_time)
GRIND_SHARE = 0.6
# Riding and a kill's time by level (2026-11-30, the owner: bring the builder in line with the play-through, so the
# route is built and judged by one physics; this module holds them, tools/playthrough.py takes them from here). Both had
# been flat at every level, here and in the play-through, and the play-through's warrior did 40-60 (2.93M XP, 72% of the
# way to 60) at 51-64k XP an hour, past every human benchmark: a vanilla record holder's ~41k, the best grinding spots at
# 50-55 30-50k, an ordinary player at 50 ~26.5k (the time-to-60 research, 2026-11-28).
# The mount: Forever gives riding at 40 with the first mount free, 60% faster; from MOUNT_LEVEL every walk on foot is at
# RUN_YPS * MOUNT_SPEED (alone it made 40-60 faster still, so it came in with the kill time below).
MOUNT_LEVEL, MOUNT_SPEED = 40, 1.6
# A kill's whole time (the fight, the rest, the loot and finding the next) by your level, an expert's: points (level,
# seconds) with a straight line between, held past the last. 25 s at 1-5 and 33 at 10 as measured from the owner's
# characters' loot log (the corpse-to-corpse gaps); held at 33 to 30, so 1-40 stays near the record holder's hours; then
# 42 at 40, 55 at 50, 62 at 60. Warriors rest the most of any melee class (no self-heal), Forever's solo fights run
# 10-15 s, and the research puts a warrior's whole kill in the 40s and 50s at 35-50 s; the curve is steeper because it
# stands in for what isn't modelled (deaths, mobs taken by other players, longer stops). With the mount, the
# play-through's warrior does 40-60 at ~45k XP an hour (Alliance; ~49k Horde) and 1-60 in 111-117 h: an expert's pace
KILL_PACE = ((1, 25.0), (5, 25.0), (10, 33.0), (30, 33.0), (40, 42.0), (50, 55.0), (60, 62.0))


def run_yps(level=None) -> float:
    """yards a second on foot at a level: RUN_YPS, mounted from MOUNT_LEVEL (MOUNT_SPEED times it); no level, on foot"""
    return RUN_YPS * MOUNT_SPEED if level is not None and level >= MOUNT_LEVEL else RUN_YPS


def kill_time(level=None, pace=KILL_PACE) -> float:
    """a kill's whole time at a level along pace's points (KILL_PACE: by default an expert's); no level, KILL_SECS"""
    if level is None or not pace:
        return KILL_SECS
    if level <= pace[0][0]:
        return pace[0][1]
    for (l0, s0), (l1, s1) in zip(pace, pace[1:]):
        if level <= l1:
            return s0 + (s1 - s0) * (level - l0) / (l1 - l0)
    return pace[-1][1]
RED_GAP = 5          # (Guide.lua's)
CONTINENT_YARDS = 36000.0   # (a continent map's span, about: the play-through's)

# The trips as the guide has you take them (2026-11-26: Travel.lua's twin; the trips had been the walk or a flight from
# anywhere at TRIP_SEC and TRIP_YPS, and against the play-through, seven of the Alliance's ways to 60, they read 10 to 20 h
# short, the most of it where the route went most between zones: you fly only where you've learnt the flight paths, and
# walk to the flight master and from where you land; so the builder ranked the ways wrongly, 0.01 h ahead a 4 h loss).
# A flight master of your side within FP_NEAR yards that you haven't talked to: to it first, its flight path learnt. A
# step FAR or more away: the quickest way with the flight paths you know (walk to one, fly to another at FLY_YPS and
# FLY_SECS, walk from it), or the Horde's zeppelin between Undercity and Grom'gol when that's 2 minutes quicker. Another
# continent: the dock whose crossing goes nearest (a flight to it when that's quicker), BOAT_SECS over, landing at its
# dock. No hearthstone (the play-through uses it a few times, minutes in all)
FAR, FP_NEAR = 1500.0, 450.0
FLY_YPS, FLY_SECS = 30.0, 20.0
BOAT_SECS = 240.0
# (Travel.lua's TRANSPORT: side, from (zone, x, y), to; a test holds them the same)
DOCKS = (
    ("H", (14, 50.8, 13.6), (85, 60.7, 58.8)), ("H", (85, 60.7, 58.8), (14, 50.8, 13.6)),
    ("H", (14, 50.6, 12.6), (33, 31.6, 29.1)), ("H", (33, 31.6, 29.1), (14, 50.6, 12.6)),
    ("H", (85, 61.9, 59.0), (33, 31.4, 29.5)), ("H", (33, 31.4, 29.5), (85, 61.9, 59.0)),
    ("B", (17, 63.7, 38.6), (33, 25.9, 73.1)), ("B", (33, 25.9, 73.1), (17, 63.7, 38.6)),
    ("A", (11, 4.6, 57.1), (15, 71.6, 56.4)), ("A", (15, 71.6, 56.4), (11, 4.6, 57.1)),
    ("A", (11, 5.0, 63.4), (148, 32.4, 43.8)), ("A", (148, 32.4, 43.8), (11, 5.0, 63.4)),
)



def flights(svc: str) -> list:
    """[(npc, friendly to, zone, x, y)] the flight masters in questdb's services string for "flight" ("id@f@name@zone:
    x,y,...|zone:..."), each zone's first spot as Travel.lua's flightMasters() reads them"""
    out = []
    for entry in (svc or "").split("#"):
        parts = entry.split("@", 3)
        if len(parts) < 4 or not parts[0].isdigit():
            continue
        for zp in parts[3].split("|"):
            z, _, pts = zp.partition(":")
            v = pts.split(",")
            if z.isdigit() and len(v) >= 2:
                out.append((int(parts[0]), parts[1], int(z), float(v[0]), float(v[1])))
    return out


class Camps:
    """the yards more a walk on one map takes going round camps of mobs well over you, as the arrow takes you
    (Danger.lua; the play-through's --camps, 2026-11-26: 3 h of the Human's 88 to 60, none of it in this measure);
    only walks shorter than FAR (a longer one may be a flight)"""

    def __init__(self, db: dict, f: str, zn: dict):
        from . import camps as CM
        self.CM, self.f, self.zn = CM, f, zn
        maps = db.get("maps") or {}
        self.camps = {int(maps.get(int(z)) or int(z)): CM.parse(v) for z, v in (db.get("camps") or {}).items()}
        self._danger, self._memo = {}, {}

    def extra(self, m, a, b, level: int) -> float:
        lst0 = self.camps.get(m)
        if not lst0:
            return 0.0
        w, h = G.zone_yards(self.zn.get(m))
        pa, pb = (a[0] * w / 100, a[1] * h / 100), (b[0] * w / 100, b[1] * h / 100)
        straight = ((pa[0] - pb[0]) ** 2 + (pa[1] - pb[1]) ** 2) ** 0.5
        if straight >= FAR or straight <= 0:
            return 0.0
        key = (m, level, round(a[0], 1), round(a[1], 1), round(b[0], 1), round(b[1], 1))
        v = self._memo.get(key)
        if v is None:
            lst = self._danger.get((m, level))
            if lst is None:
                lst = self._danger[(m, level)] = self.CM.dangers(lst0, level, self.f, w, h)
            v = self._memo[key] = max(0.0, self.CM.path_yards(lst, pa, pb) - straight) if lst else 0.0
        return v

class Travel:
    """the guide's way between two places for side f: seconds, and the flight paths you learn on the way (Travel.lua,
    the note above). Places as place() has them: (continent, x, y) in yards"""

    def __init__(self, db: dict, f: str, place):
        maps = db.get("maps") or {}

        def at(z, x, y):
            return place(int(maps.get(z) or z), x, y)
        self.fms = [at(z, x, y) for _, side, z, x, y in db.get("flights") or () if not side or f in side]
        self.docks = [(at(*a), at(*b)) for side, a, b in DOCKS if side in (f, "B")]
        self.known = []   # (the flight masters you've learnt)

    @staticmethod
    def yards(a, b):
        return ((a[1] - b[1]) ** 2 + (a[2] - b[2]) ** 2) ** 0.5 if a[0] == b[0] else None

    def learn(self, here, level=None):
        """(seconds, where you are): to a flight master within FP_NEAR whose flight path you haven't learnt, learnt (on
        foot or riding at your level: run_yps)"""
        best, by = None, None
        for fm in self.fms:
            if fm not in self.known:
                y = self.yards(here, fm)
                if y is not None and (by is None or y < by):
                    best, by = fm, y
        if best is None or by > FP_NEAR:
            return 0.0, here
        self.known.append(best)
        return by / run_yps(level) + TALK_SECS, best

    def quickest(self, a, b, level=None):
        """(seconds, from, to) a to b on one continent: walking (or riding, at your level), or the flight that gets you
        there soonest"""
        walk = self.yards(a, b)
        if walk is None:
            return None, None, None
        yps = run_yps(level)
        best, bf, bt = walk / yps, None, None
        to_b = [self.yards(t, b) for t in self.known]
        for f in self.known:
            fa = self.yards(a, f)
            if fa is None or fa / yps >= best:
                continue
            for t, tb in zip(self.known, to_b):
                if t is not f and tb is not None:
                    ft = self.yards(f, t)
                    if ft is not None:
                        s = fa / yps + ft / FLY_YPS + FLY_SECS + tb / yps
                        if s < best:
                            best, bf, bt = s, f, t
        return best, bf, bt

    def fly(self, a, f1, f2, level=None):
        """seconds: to flight master f1 on foot (or riding), the flight to f2"""
        return self.yards(a, f1) / run_yps(level) + TALK_SECS + self.yards(f1, f2) / FLY_YPS + FLY_SECS

    def to_dock(self, a, dock, level=None):
        """seconds to a dock: a flight on the way when it's quicker and the dock is FAR, else on foot"""
        d = self.yards(a, dock) or 0.0
        if d >= FAR:
            _, f1, f2 = self.quickest(a, dock, level)
            if f1 is not None:
                return self.fly(a, f1, f2, level) + (self.yards(f2, dock) or 0.0) / run_yps(level)
        return d / run_yps(level)

    def go(self, a, b, hops=3, level=None):
        """seconds from a to b (at your level: riding from MOUNT_LEVEL)"""
        if a[0] != b[0]:   # another continent: the dock whose crossing gets you nearest
            best = None
            for fr, to in self.docks:
                if fr[0] == a[0] and to[0] == b[0]:
                    y = self.yards(a, fr) + self.yards(to, b)
                    if best is None or y < best[0]:
                        best = (y, fr, to)
            if best is None:   # (Forever's own lands: a world of their own)
                return BOAT_SECS
            _, fr, to = best
            return self.to_dock(a, fr, level) + TALK_SECS + BOAT_SECS + (self.go(to, b, hops - 1, level) if hops > 0 else 0.0)
        d = self.yards(a, b)
        yps = run_yps(level)
        if d < FAR or hops <= 0:
            return d / yps
        secs, f1, f2 = self.quickest(a, b, level)
        best = None   # (a crossing with both docks here: 2 minutes quicker than the rest)
        for fr, to in self.docks:
            if fr[0] == a[0] and to[0] == a[0]:
                s = self.quickest(a, fr, level)[0] + BOAT_SECS + self.quickest(to, b, level)[0]
                if s < secs - 120 and (best is None or s < best[0]):
                    best = (s, fr, to)
        if best is not None:
            _, fr, to = best
            return self.to_dock(a, fr, level) + TALK_SECS + BOAT_SECS + self.go(to, b, hops - 1, level)
        if f1 is not None and d / yps - secs > 60:
            return self.fly(a, f1, f2, level) + self.go(f2, b, hops - 1, level)
        return d / yps


def objective_kills(x: dict) -> int:
    """the kills a quest's objectives take as the play-through counts them: each mob, two for each item or object"""
    obj, counts = x.get("obj") or {}, x.get("counts") or {}
    n = sum(counts.get(i) or 1 for i in obj.get("n") or [])
    return n + sum(2 * (counts.get(i) or 1) for g in ("o", "i") for i in obj.get(g) or [])


def kill_xp_at(level: int) -> float:
    """a kill's XP at your level (Classic's level * 5 + 45)"""
    return level * 5 + 45.0


# mobs over or under you (2026-12-01, the owner, a level 12 sent to harpies of 14 to 18; then "teach the planner the new
# physics"): a quest's mobs at their own level (camps.fight_level), the fight and rest OVER_FIGHT longer a level over
# you (UNDER_FIGHT shorter a level under, to FIGHT_FLOOR), a death now and then from DEATH_FROM levels over (DEATH_P a
# kill each level from it, DEATH_SECS each), and the XP the game's: 5% more a level over (4 at most), less under by its
# zero-difference levels. One physics for the builder (hours, below) and the play-through (tools/playthrough.py)
SEARCH_SECS = 10.0   # of a kill's time: finding the next (the rest is the fight and the rest after it)
OVER_FIGHT, UNDER_FIGHT, FIGHT_FLOOR = 0.20, 0.05, 0.75
DEATH_FROM, DEATH_P, DEATH_SECS = 3, 0.03, 150.0
ZERO_DIFF = ((7, 5), (9, 6), (11, 7), (15, 8), (19, 9), (29, 11), (39, 12), (44, 13), (49, 14), (54, 15), (59, 16), (60, 17))
OWN_OVER = 2         # levels: objectives whose fight is more than this over you wait (Guide.lua's OWN_OVER)


def mob_xp(level: int, mob, n: float = 1) -> float:
    """n kills' XP at level of mobs of level mob (None: one a level under you, as before)"""
    if mob is None:
        return kill_xp_at(max(level - 1, 1)) * n
    base = level * 5 + 45.0
    if mob >= level:
        return base * (1 + 0.05 * min(mob - level, 4)) * n
    zd = next((z for top, z in ZERO_DIFF if level <= top), 17)
    return max(0.0, base * (1 - (level - mob) / zd)) * n


def fight_factor(level, mob) -> float:
    """a kill's fight and rest at level against a mob of level mob, against one at yours (1: no mob level)"""
    if level is None or mob is None:
        return 1.0
    d = mob - level
    return 1 + OVER_FIGHT * d if d > 0 else max(FIGHT_FLOOR, 1 + UNDER_FIGHT * d)


def death_secs(level, mob) -> float:
    """a kill's share of dying to mobs well over you: DEATH_P a kill each level from DEATH_FROM, DEATH_SECS each"""
    if level is None or mob is None or mob - level < DEATH_FROM:
        return 0.0
    return DEATH_P * (mob - level - DEATH_FROM + 1) * DEATH_SECS


def kill_secs_at(level, mob, n: float = 1, pace=None) -> float:
    """n kills' whole time at level against mobs of level mob: the fight (fight_factor) and finding the next"""
    k = kill_time(level, pace) if pace is not None else kill_time(level)
    return n * ((k - SEARCH_SECS) * fight_factor(level, mob) + death_secs(level, mob) + SEARCH_SECS)


def hand_in_xp(xp: float, level: int, lvl: int) -> float:
    """a quest's XP handed in at your level: the game's cut for one 6 or more under you (80, 60, 40, 20%, then 10%)"""
    d = level - lvl
    return xp * (1.0 if d <= 5 else 0.8 if d == 6 else 0.6 if d == 7 else 0.4 if d == 8 else 0.2 if d == 9 else 0.1)


def hours(db: dict, f: str, walk: list, level: int = 60, start_xp: float = 0.0, finish: bool = False) -> tuple:
    """(hours, quest XP, the level reached) along walk until you reach level, played as the guide has you play it (the
    note above). finish: a route that ends short of level has the rest ground (2026-11-24: the builder's choice between
    its variants; fast had picked one that ran out at 59, its hours being only to there)."""
    from .advisor import XP_TO_NEXT
    from .journey import GEO
    quests = db["quests"]
    G.estimate_xp(quests)
    zn = zone_names(db)
    lv, xp = 1, float(start_xp)   # (your level and the XP into it)
    while lv < 60 and xp >= XP_TO_NEXT[lv]:
        xp -= XP_TO_NEXT[lv]
        lv += 1
    sec, qxp = 0.0, 0.0

    def gain(v):
        nonlocal lv, xp
        xp += v
        while lv < 60 and xp >= XP_TO_NEXT[lv]:
            xp -= XP_TO_NEXT[lv]
            lv += 1

    def grind_to(to):
        nonlocal sec
        while lv < min(to, 60):
            need = XP_TO_NEXT[lv] - xp
            sec += need / kill_xp_at(lv) * kill_time(lv) / GRIND_SHARE
            gain(need)

    def place(m, x, y):
        name = zn.get(m)
        g = GEO.get(name)
        w, h = G.zone_yards(name)
        if not g:
            return name, x / 100 * w, y / 100 * h
        return (g[0], g[1] / 100 * CONTINENT_YARDS - w / 2 + x / 100 * w,
                g[2] / 100 * CONTINENT_YARDS - h / 2 + y / 100 * h)
    steps, seen = [], set()   # (each quest's step once: the first)
    for k, q, m, x, y in walk:
        if q in quests and (k, q) not in seen:
            seen.add((k, q))
            steps.append((k, q, m, x, y))
    from . import camps as CM
    mob_lv, olvl = {}, {}   # (each quest's mobs' level, and the level its objectives are done from: Guide.lua's hold)
    for _, q, *_ in steps:
        if q not in mob_lv:
            fl = CM.fight_level(quests[q], db.get("npcs") or {}, db.get("items") or {})
            mob_lv[q] = fl[0] if fl else None
            olvl[q] = max(quests[q].get("lvl") or 1, int(fl[0])) if fl else (quests[q].get("lvl") or 1)
    taken = {q for k, q, *_ in steps if k == "accept"}
    has_obj = {q for k, q, *_ in steps if k == "objective"}
    on_route = {q for _, q, *_ in steps}
    log, done, passed = {}, set(), set()   # (log: quest -> its objectives done)
    here = None
    trip = Travel(db, f, place)
    camps = Camps(db, f, zn)

    def status(i):
        """"todo", "wait" (not yet) or "gone" (done, or passed over: never)"""
        k, q, m, _, _ = steps[i]
        if q in passed or q in done:
            return "gone"
        Q = quests[q]
        lvl = Q.get("lvl") or 1
        if k == "accept" or (k == "objective" and q not in log and q not in taken):   # (or an item starts it)
            if q in log:
                return "gone"
            if lvl <= G.grey_level(lv):
                passed.add(q)
                return "gone"
            if lvl > lv + RED_GAP:
                return "wait"
            for r in Q.get("pre") or ():
                if r in on_route and r not in done:
                    return "gone" if r in passed else "wait"
            return "todo"
        if k == "objective":
            if q in log and not log[q] and olvl[q] - OWN_OVER > lv:   # (its mobs over you: Guide.lua's hold)
                return "wait"
            return "wait" if q not in log else "gone" if log[q] else "todo"
        if q not in log:
            return "wait" if q in taken or q in has_obj else "todo"   # (nothing but the hand-in: an item's quest)
        if not log[q] or (lvl <= G.grey_level(lv) and here is not None and m != here[0]):
            return "wait"
        return "todo"
    pending = list(range(len(steps)))
    while pending and lv < level:
        pick, gone = None, []
        for mine in ((True, False) if here is not None else (False,)):   # (the map you're on first)
            for j, i in enumerate(pending):
                if mine and steps[i][2] != here[0]:
                    continue
                s = status(i)
                if s == "gone":
                    gone.append(j)
                elif s == "todo":
                    pick = j
                    break
            if pick is not None:
                break
        if pick is None:   # nothing for your level: grind to where the next quest opens
            # (Guide.lua's GrindDue: up to the next accept more than RED_GAP above you; none, and the route's done for
            # you: finish grinds the rest. 2026-11-26: it was the lowest accept waiting, and one waiting on the quest
            # before it, not on your level, ended the walk: an Orc at 35 ground the rest to 60, 176 h, the play-through 109)
            nxt = min((quests[steps[i][1]].get("lvl") or 1 for i in pending if steps[i][0] == "accept"
                       and steps[i][1] not in passed and steps[i][1] not in log
                       and (quests[steps[i][1]].get("lvl") or 1) > lv + RED_GAP), default=None)
            if nxt is None:
                break
            grind_to(min(nxt - RED_GAP, level))
            continue
        k, q, m, x, y = steps[pending[pick]]
        for j in sorted(set(gone + [pick]), reverse=True):
            del pending[j]
        if here is not None:
            got, a = trip.learn(place(*here), lv)   # (a flight master close by: its flight path first)
            sec += got + trip.go(a, place(m, x, y), level=lv)
            if got == 0.0 and here[0] == m:   # (on foot, or riding, on one map: round the camps well over you)
                sec += camps.extra(m, here[1:], (x, y), lv) / run_yps(lv)
                # (and over the terrain, round mountains and up lifts: walkratio, a walk not a flight)
                pa, pb = place(*here), place(m, x, y)
                straight = math.dist(pa[1:], pb[1:])
                if straight < FAR:
                    sec += straight * (WR.factor(m, here[1:], (x, y), by_map=True) - 1.0) / run_yps(lv)
        here = (m, x, y)
        sec += TALK_SECS
        Q = quests[q]
        if k == "accept":
            log[q] = q not in has_obj
        elif k == "objective":
            log[q] = True
            n = objective_kills(Q)
            sec += kill_secs_at(lv, mob_lv.get(q), n)
            gain(mob_xp(lv, mob_lv.get(q), n))
        else:
            log.pop(q, None)
            done.add(q)
            v = hand_in_xp(Q.get("xp") or Q.get("gx") or Q.get("xpe") or 0, lv, Q.get("lvl") or 1)
            qxp += v
            gain(v)
    reached = lv
    if finish:
        grind_to(level)
    return sec / 3600, qxp, reached


# the gold paths' targets (2026-11-24, the owner): your first mount at 40 (Goldfang's goal, 100g by default) and 1,000g
# at 60 for the epic one (Classic's riding and mount), in copper
MOUNT_TARGETS = ((40, 1_000_000), (60, 10_000_000))


def gold_by_level(db: dict, walk: list, start_xp: float = 0.0) -> dict:
    """{level: copper the quests along walk paid (their money, rewards and their kills' loot: the "gv") before you
    reached that level}, for each target level, and "end": all of it"""
    quests = db["quests"]
    drops = db.get("drops") or {}
    xp, gold, seen, out = start_xp, 0.0, set(), {}
    marks = sorted(lv for lv, _ in MOUNT_TARGETS)
    from . import journey as JY
    for k, q, *_ in walk:
        Q = quests.get(q)
        if not Q:
            continue
        if k == "objective" and ("c", q) not in seen:
            seen.add(("c", q))
            xp += G.kill_xp(Q, db["items"], drops)
        if k == "turnin" and ("t", q) not in seen:
            seen.add(("t", q))
            lv = G.level_of_xp(xp)
            xp += JY.quest_xp(type("Q", (), {"xp": Q.get("gx") or Q.get("xp") or Q.get("xpe") or 0, "lvl": Q.get("lvl") or 1})(), lv)
            gold += Q.get("gv") or Q.get("money") or 0
        # (a level reached on any step, a kill as well as a hand-in: 2026-11-24, one reached on a kill was missed)
        for m in marks:
            if m not in out and G.level_of_xp(xp) >= m:
                out[m] = gold
    for m in marks:
        out.setdefault(m, gold)
    out["end"] = gold
    return out


def mount_hours(db: dict, f: str, walk: list, farm_gph, worth: float = 1.0, start_xp: float = 0.0) -> tuple:
    """(hours, levelling hours, farming hours, the level the route's quests reach): the time to 60 along walk, plus
    worth times the farming the mounts still need (MOUNT_TARGETS: what the route's quests haven't paid by then, at
    farm_gph(level) copper an hour, the best farm just under that level). The gold paths' measure, as hours is the fast
    one's."""
    h, _, reached = hours(db, f, walk, start_xp=start_xp, finish=True)
    got = gold_by_level(db, walk, start_xp)
    farm, have, prev = 0.0, 0.0, 0.0
    for lv, need in MOUNT_TARGETS:
        have += got[lv] - prev
        prev = got[lv]
        short = max(0.0, need - have)
        farm += short / max(farm_gph(lv - 2), 1.0)
        have = max(0.0, have - need)   # (bought: what's over carries on)
    return h + worth * farm, h, farm, reached
