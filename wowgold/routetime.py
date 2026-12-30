"""How long a built levelling route takes to a level, measured one way for every use (2026-11-24): the journey builder
(wowgold.journey.build) picks between its own variants with it, and the same measure is used to review routes.

The route's steps as you'd walk them (walk_of: each where it's done, the giver, the hand-in, the objectives nearest
to where you were), then the time (hours: the walk, each zone's own size, the trips between zones by the flight paths
you've learnt, round the camps well over you, the kills; XP from objectives' kills and hand-ins at your level)."""
from __future__ import annotations

import heapq
import math

from . import caves_data as _CD
from . import guide as G
from . import killtime as KT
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
# play-through's warrior does 40-60 at ~45k XP an hour (Alliance; ~49k Horde) and 1-60 in 111-117 h: an expert's pace.
# 2026-12-05: no longer the default; kept for comparison (the play-through's GF_KILL_PACE=curve). The default is now
# wowgold.killtime's, built from the game's numbers (the mob's health, your class's damage, the rest after) and by class:
# a warrior's comes out close to this curve from 40 (49 s at 40, 56 at 50, 63 at 60) and slower at 15-40 (38-46 s against
# 33), a hunter's and a caster's quicker from the 30s
KILL_PACE = ((1, 25.0), (5, 25.0), (10, 33.0), (30, 33.0), (40, 42.0), (50, 55.0), (60, 62.0))
# The mount is bought, not given (2026-12-06, the clock made honest): Forever's riding at 40 comes with the first mount
# but the training costs MOUNT_COST (Apprentice Riding, 100 g with the mount: wowgold.advisor's facts, Goldfang's own
# goal; 90 g at Honored, not counted: not every player is), so you ride from the first moment at MOUNT_LEVEL or after
# that your money covers it (the play-through's: quest money, your kills' coin and loot at a vendor's price
# (killtime.loot), less your training; the builder's: the quests' money and the kills' loot). MOUNT_TRIP_SECS: the trip
# to your riding trainer, judgement (a capital's flight master, a walk to the trainer and back; about 5 minutes)
MOUNT_COST = 1_000_000          # copper
MOUNT_TRIP_SECS = 300.0
# Class training paid before the mount (2026-12-17, the builder's 40-50 against the play-through, the owner: "work on the
# 40-50 piece"): the builder's money was the quests' money and the kills' loot alone, so it bought the mount at 40-42,
# while the play-through, which pays its trainer, bought it at 45-49; it rode most of 40-50 that's walked, and planned
# 40-50 2.8-4.1 h quicker than it plays (the walking; elites and kills came out even). The copper each level's new
# spells cost at the class trainer, all ranks, averaged over the nine classes (the builder's route is every class's;
# classic_trainer, cmangos's public data, wowgold.classicdb; a warrior's sum to 40 is 52 g, the average 51 g), paid as
# your money comes in, before the mount
TRAIN_DUE = {4: 183, 6: 231, 8: 456, 10: 1200, 12: 2347, 14: 3611, 16: 4856, 18: 7333, 20: 16883, 22: 14333,
             24: 21928, 26: 22011, 28: 32361, 30: 53706, 32: 45950, 34: 48467, 36: 56756, 38: 59344, 40: 123173,
             42: 88344, 44: 90650, 46: 119228, 48: 112430, 50: 158542, 52: 157533, 54: 150411, 56: 165278,
             58: 194267, 60: 282581}


def run_yps(level=None, mounted=None) -> float:
    """yards a second on foot at a level: RUN_YPS, riding (MOUNT_SPEED times it) when mounted, or with mounted None from
    MOUNT_LEVEL (as it was to 2026-12-06); no level, on foot"""
    if mounted is None:
        mounted = level is not None and level >= MOUNT_LEVEL
    return RUN_YPS * MOUNT_SPEED if mounted else RUN_YPS


def kill_time(level=None, pace=None, cls=None, elite=False, group=1, kit=None) -> float:
    """a kill's whole time at a level: wowgold.killtime's model for the class (cls None: the average over the classes,
    the builder's, whose route is every class's; measured pace first where it's been published), or along pace's points
    (level, seconds) when given (KILL_PACE, the curve to 2026-12-05; an elite or a group scaled from it as the model
    scales them); no level, KILL_SECS. kit: the class quests' tools lacked and weapon (killtime.kill_time's)"""
    if level is None:
        return KILL_SECS
    if not pace:
        return KT.kill_time(level, cls, elite, group, kit)
    if level <= pace[0][0]:
        s = pace[0][1]
    else:
        s = pace[-1][1]
        for (l0, s0), (l1, s1) in zip(pace, pace[1:]):
            if level <= l1:
                s = s0 + (s1 - s0) * (level - l0) / (l1 - l0)
                break
    if elite or group != 1 or kit:
        s *= KT.kill_time(level, cls, elite, group, kit) / KT.kill_time(level, cls)
    return s
RED_GAP = 5          # (Guide.lua's)
CONTINENT_YARDS = 36000.0   # (what journey.GEO's hundredths are of; no map's own size)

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
FLY_YPS, FLY_SECS = 23.0, 20.0   # (FLY_YPS: the straight line of a flight the chart hasn't; its path is 1.4 times that)
BOAT_SECS = 240.0
# (Travel.lua's TRANSPORT: side, from (zone, x, y), to; a test holds them the same)
DOCKS = (
    ("H", (14, 50.8, 13.6), (85, 60.7, 58.8)), ("H", (85, 60.7, 58.8), (14, 50.8, 13.6)),
    ("H", (14, 50.6, 12.6), (33, 31.6, 29.1)), ("H", (33, 31.6, 29.1), (14, 50.6, 12.6)),
    ("H", (85, 61.9, 59.0), (33, 31.4, 29.5)), ("H", (33, 31.4, 29.5), (85, 61.9, 59.0)),
    ("B", (17, 63.7, 38.6), (33, 25.9, 73.1)), ("B", (33, 25.9, 73.1), (17, 63.7, 38.6)),
    ("A", (11, 5.0, 63.4), (15, 71.6, 56.4)), ("A", (15, 71.6, 56.4), (11, 5.0, 63.4)),
    ("A", (11, 4.6, 57.1), (148, 32.4, 43.8)), ("A", (148, 32.4, 43.8), (11, 4.6, 57.1)),
    ("A", (11, 4.6, 57.1), (267, 50.7, 70.4)), ("A", (267, 50.7, 70.4), (148, 32.4, 43.8)),
    ("A", (1519, 21.8, 56.9), (148, 30.5, 40.9)), ("A", (148, 30.5, 40.9), (1519, 21.8, 56.9)),
    ("A", (141, 54.9, 96.8), (148, 33.2, 40.1)), ("A", (148, 33.2, 40.1), (141, 54.9, 96.8)),
    ("A", (357, 31.0, 39.8), (357, 43.3, 42.8)), ("A", (357, 43.3, 42.8), (357, 31.0, 39.8)),
    ("B", (440, 68.6, 23.0), (16591, 80.6, 54.6)), ("B", (16591, 80.6, 54.6), (440, 68.6, 23.0)),
    ("A", (36, 12.8, 51.2), (16593, 65.8, 83.8)), ("A", (16593, 65.8, 83.8), (36, 12.8, 51.2)),
    ("H", (215, 34.3, 26.1), (16593, 57.8, 81.0)), ("H", (16593, 57.8, 81.0), (215, 34.3, 26.1)),
)


def flight_rows(known) -> dict:
    """{flight master: {flight master: seconds}} over the flight paths known (ids), stop by stop, by the game's own flight
    paths (flight_data.LEGS; Travel.lua's chartSecs is its twin)"""
    from .flight_data import LEGS
    known = set(known)
    nxt: dict = {}
    for (a, b), s in LEGS.items():
        if a in known and b in known:
            nxt.setdefault(a, []).append((b, s))
    out = {}
    for a in known:
        row, todo = {a: 0}, [(0, a)]
        while todo:
            d, at = heapq.heappop(todo)
            if d > row[at]:
                continue
            for b, s in nxt.get(at, ()):
                if d + s < row.get(b, 1e9):
                    row[b] = d + s
                    heapq.heappush(todo, (d + s, b))
        out[a] = row
    return out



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

_CHART: set = set()


def _charted() -> set:
    """the flight masters on the game's chart (flight_data.LEGS)"""
    if not _CHART:
        from .flight_data import LEGS
        _CHART.update(i for k in LEGS for i in k)
    return _CHART


class Travel:
    """the guide's way between two places for side f: seconds, and the flight paths you learn on the way (Travel.lua,
    the note above). Places as place() has them: (continent, x, y) in yards"""

    def __init__(self, db: dict, f: str, place):
        maps = db.get("maps") or {}

        def at(z, x, y):
            return place(int(maps.get(z) or z), x, y)
        self.fms, self.ids, self.rows = [], {}, {}   # (ids: a flight master's place -> which; rows: flight_rows of the known)
        for n, side, z, x, y in db.get("flights") or ():
            if not side or f in side:
                p = at(z, x, y)
                self.fms.append(p)
                self.ids[p] = n
        self.docks = [(at(*a), at(*b)) for side, a, b in DOCKS if side in (f, "B")]
        self.known = []   # (the flight masters you've learnt)
        self.mounted = None   # (riding: True or False as hours() has it; None, from MOUNT_LEVEL)

    def pace(self, level=None):
        """yards a second on the ground at your level, riding or not (run_yps)"""
        return run_yps(level, self.mounted)

    @staticmethod
    def yards(a, b):
        return ((a[1] - b[1]) ** 2 + (a[2] - b[2]) ** 2) ** 0.5 if a[0] == b[0] else None

    @classmethod
    def walk(cls, a, b):
        """yards on foot: FAR or more, the straight line times the walk over it (walkratio.far); nearer, the straight
        line (hours() adds the terrain on one map)"""
        d = cls.yards(a, b)
        return d if d is None or d < FAR else d * WR.far(on_map(a), on_map(b))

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
        self.rows = flight_rows(self.ids[k] for k in self.known if k in self.ids)
        return by / self.pace(level) + TALK_SECS, best

    def flight(self, f, t):
        """seconds from flight master f to t, both known, taking off and landing in; None: no flight joins them"""
        a, b = self.ids.get(f), self.ids.get(t)
        if a in _charted() and b in _charted():
            s = self.rows.get(a, {}).get(b)
            return None if s is None else s + FLY_SECS
        d = self.yards(f, t)
        return None if d is None else d / FLY_YPS + FLY_SECS

    def quickest(self, a, b, level=None):
        """(seconds, from, to) a to b on one continent: walking (or riding, at your level), or the flight that gets you
        there soonest"""
        walk = self.walk(a, b)
        if walk is None:
            return None, None, None
        yps = self.pace(level)
        best, bf, bt = walk / yps, None, None
        to_b = [self.walk(t, b) for t in self.known]
        for f in self.known:
            fa = self.walk(a, f)
            if fa is None or fa / yps >= best:
                continue
            for t, tb in zip(self.known, to_b):
                if t is not f and tb is not None:
                    ft = self.flight(f, t)
                    if ft is not None:
                        s = fa / yps + ft + tb / yps
                        if s < best:
                            best, bf, bt = s, f, t
        return best, bf, bt

    def fly(self, a, f1, f2, level=None):
        """seconds: to flight master f1 on foot (or riding), the flight to f2"""
        return self.walk(a, f1) / self.pace(level) + TALK_SECS + self.flight(f1, f2)

    def to_dock(self, a, dock, level=None):
        """seconds to a dock: a flight on the way when it's quicker and the dock is FAR, else on foot"""
        d = self.walk(a, dock) or 0.0
        if d >= FAR:
            _, f1, f2 = self.quickest(a, dock, level)
            if f1 is not None:
                return self.fly(a, f1, f2, level) + (self.walk(f2, dock) or 0.0) / self.pace(level)
        return d / self.pace(level)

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
        d = self.walk(a, b)
        yps = self.pace(level)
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


# A quest the data knows nothing of but its objectives (2026-12-06: Forever's own, about half the quests the route hands
# in at 50-60; the data has no XP for them, Questie's objectives carry no counts and Classic's tables don't have them):
# it's taken as its level's usual quest in both, the usual XP (guide.estimate_xp, the play-through's xp_of) and now the
# usual count of each objective, the mean count of that kind (a mob, an object, an item) on the quests of its level
# that have counts (USUAL_NEAR levels either way; the mean, not the middle: the work adds up, and the middle of a kind
# where most ask for one, a named mob or its head, and many for ten is one). It had been 1 each: such a quest paid a
# level 60's 6,600 XP for a kill or two, and 50-60 ran at 50-60k XP an hour, past every human benchmark
# (reports/Levelling time to 60 on Forever.md)
USUAL_NEAR = 3


# An item asked for by the hundred comes many at a time, not one a kill (2026-12-27: Desolace's two asking for 426 bones
# each read as 8.5 and 10 h in the play-through, 90 minutes in the guide's own estimate). STACKS: how many at a time where
# players have said ("2 undead spawn and is enough to get the 426 bones"; "big bones on the ground also gives 10-20");
# any other over MANY: MANY_STACK (judgement, the big bones' upper end)
MANY, MANY_STACK = 60, 20
STACKS = {254842: 213, 254663: 15}


def takes(i, need):
    """how many times item i is taken (a kill's loot, an object opened) to have need of it"""
    if not need or need <= MANY:
        return need
    return math.ceil(need / STACKS.get(i, MANY_STACK))


def usual_counts(rows) -> dict:
    """{level: {"n": count, "o": count, "i": count}}: the mean count (rounded) of each kind of objective on the quests
    of each level that have counts. rows: (level, {"n": [counts], "o": [...], "i": [...]}) a quest"""
    by: dict = {}
    for lvl, kinds in rows:
        if not lvl:
            continue
        for k, cs in kinds.items():
            by.setdefault(int(lvl), {}).setdefault(k, []).extend(int(c) for c in cs if c)
    out = {}
    for lv in by:
        out[lv] = {}
        for k in ("n", "o", "i"):
            near = [c for d in range(USUAL_NEAR + 1) for l in {lv - d, lv + d} for c in (by.get(l) or {}).get(k, [])]
            if near:
                out[lv][k] = max(1, round(sum(near) / len(near)))
    return out


def usual_of(usual: dict | None, lvl, kind: str) -> int:
    """the usual count of an objective of kind at quest level lvl (usual_counts'; the nearest level that has one; 1)"""
    if not usual or not lvl:
        return 1
    lvl = int(lvl)
    for d in range(0, 61):
        for l in (lvl - d, lvl + d):
            v = (usual.get(l) or {}).get(kind)
            if v:
                return v
    return 1


def db_usual_counts(quests: dict) -> dict:
    """usual_counts over the builder's quests (their "counts" against their objectives), kept for that dict"""
    key = id(quests)
    got = _USUAL.get(key)
    if got is None or got[0] is not quests:
        rows = []
        for x in quests.values():
            obj, counts = x.get("obj") or {}, x.get("counts") or {}
            if counts and x.get("xp"):
                rows.append((x.get("lvl"), {k: [(takes(i, counts.get(i)) if k == "i" else counts.get(i)) or 1 for i in obj.get(k) or []]
                                             for k in ("n", "o", "i")}))
        got = _USUAL[key] = (quests, usual_counts(rows))
    return got[1]
_USUAL: dict = {}


UNIQUE_SPAWNS = 3   # spawn points: a named mob, one of it (the play-through's FIELD_UNIQUE)


def objective_kills(x: dict, usual: dict | None = None, npcs: dict | None = None, items: dict | None = None) -> int:
    """the kills a quest's objectives take as the play-through counts them: each mob, two for each item or object; a
    quest with neither XP nor counts in the data at its level's usual counts (usual: usual_counts'), but one of a named
    mob or an item only named mobs drop (UNIQUE_SPAWNS or fewer spawn points in npcs)"""
    obj, counts = x.get("obj") or {}, x.get("counts") or {}
    guess = usual is not None and not counts and not x.get("xp")

    def named(mobs):
        if not (npcs and mobs):
            return False
        return all(sum(len(p) for p in ((npcs.get(m) or {}).get("spawns") or {}).values()) <= UNIQUE_SPAWNS for m in mobs)

    def c(i, k):
        if counts.get(i):
            return takes(i, counts[i]) if k == "i" else counts[i]
        if not guess or named([i] if k == "n" else ((items or {}).get(i) or {}).get("n") or [] if k == "i" else []):
            return 1
        return usual_of(usual, x.get("lvl"), k)
    n = sum(c(i, "n") for i in obj.get("n") or [])
    if items is None:   # (no item data: every item and object two kills, as before 2026-12-06)
        return n + sum(2 * c(i, g) for g in ("o", "i") for i in obj.get(g) or [])
    return n + sum(2 * c(i, "i") for i in obj.get("i") or [] if (items.get(i) or {}).get("n"))


def objective_gathers(x: dict, usual: dict | None = None, npcs: dict | None = None, items: dict | None = None) -> int:
    """what a quest's objectives have you gather, not kill (the play-through's gathers, 2026-12-06): each object to use,
    each item no mob drops (only objects hold it), one each; objective_kills has the rest"""
    obj, counts = x.get("obj") or {}, x.get("counts") or {}
    guess = usual is not None and not counts and not x.get("xp")

    def c(i, k):
        n = counts.get(i)
        return (takes(i, n) if k == "i" else n) or (usual_of(usual, x.get("lvl"), k) if guess else 1)
    return (sum(c(i, "o") for i in obj.get("o") or [])
            + sum(c(i, "i") for i in obj.get("i") or [] if not ((items or {}).get(i) or {}).get("n")))


# a gather's time (the play-through's GATHER_SECS): finding the next, opening it (judgement: the game's "Opening" and
# gathering casts run 1.5-5 s), taking it
OPEN_SECS = 3.0
GATHER_SECS = KT.SEARCH_SECS + OPEN_SECS + KT.LOOT_SECS


def kill_xp_at(level: int) -> float:
    """a kill's XP at your level (Classic's level * 5 + 45): the one definition, the planner's, the play-through's
    (tools/playthrough.py), the guide's and the advice's (2026-12-08: each had its own copy)"""
    return level * 5 + 45.0


# mobs over or under you (2026-12-01, the owner, a level 12 sent to harpies of 14 to 18; then "teach the planner the new
# physics"): a quest's mobs at their own level (camps.fight_level), the fight and rest OVER_FIGHT longer a level over
# you (UNDER_FIGHT shorter a level under, to FIGHT_FLOOR), a death now and then from DEATH_FROM levels over (DEATH_P a
# kill each level from it, DEATH_SECS each), and the XP the game's: 5% more a level over (4 at most), less under by its
# zero-difference levels. One physics for the builder (hours, below) and the play-through (tools/playthrough.py)
SEARCH_SECS = KT.SEARCH_SECS   # of a kill's time: finding the next, 10 s (the rest is the fight and the rest after it)
OVER_FIGHT, UNDER_FIGHT, FIGHT_FLOOR = 0.20, 0.05, 0.75
DEATH_FROM, DEATH_P, DEATH_SECS = 3, 0.03, 150.0
ZERO_DIFF = ((7, 5), (9, 6), (11, 7), (15, 8), (19, 9), (29, 11), (39, 12), (44, 13), (49, 14), (54, 15), (59, 16), (60, 17))
WAY_IN_ON = True     # (a cave's way in priced: way_in; off for a before and after)
OWN_OVER = 2         # levels: objectives whose fight is more than this over you wait (Guide.lua's OWN_OVER)


def mob_xp(level: int, mob, n: float = 1, elite: bool = False, group: int = 1) -> float:
    """n kills' XP at level of mobs of level mob (None: one a level under you, as before); an elite's ELITE_XP times it,
    and in a group your share (killtime.xp_share: the game's)"""
    s = KT.xp_share(elite, group)
    if mob is None:
        return kill_xp_at(max(level - 1, 1)) * n * s
    base = kill_xp_at(level)
    if mob >= level:
        return base * (1 + 0.05 * min(mob - level, 4)) * n * s
    zd = next((z for top, z in ZERO_DIFF if level <= top), 17)
    return max(0.0, base * (1 - (level - mob) / zd)) * n * s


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


# The way in to a cave (2026-12-27 in game, the owner in the Kurzen cave for one quest, "the amount of mobs and how close
# they were was not worth the effort"): the mobs beside it that no quest asks for (caves_data.WAY_IN, tools/cave_ways.py),
# fought with nothing to find, their XP yours; again only once they're back (WAY_BACK seconds). A mob sees you from
# SIGHT yards at its level, one less each level under you: under BESIDE and you walk past some. And CROWD_DEATH: the
# owner's log from 25 on, 5 of 7 deaths to mobs with CROWD of their own near enough to be fetched, a quarter of the kills
SIGHT, BESIDE, WAY_BACK = 20.0, 12.0, 300.0
CROWD, CROWD_DEATH = 3.0, 0.015   # (few deaths: the rate's rough; it's 2-3 s a kill)


def way_in(q, level, was, sec, one_kill):
    """(seconds, XP, kills, visit) of the way in to quest q's cave at level; was: the visit way_in gave last (None: none
    yet); sec: the time now; one_kill(mob): a kill's seconds with no finding. Nothing for a quest not in a cave"""
    row = _CD.WAY_IN.get(int(q)) if WAY_IN_ON else None
    if not row:
        return 0.0, 0.0, 0.0, was
    cave, n, mob, near = row[:4]
    n *= min(1.0, max(0.0, (SIGHT - max(0.0, level - mob)) / BESIDE))
    fought = was[2] if was and was[0] == cave and sec - was[1] <= WAY_BACK else 0.0
    k = max(0.0, n - fought)
    each = one_kill(mob) + (CROWD_DEATH * DEATH_SECS if near >= CROWD else 0.0)
    return k * each, mob_xp(level, mob, k), k, (cave, sec + k * each, max(n, fought))


def kill_secs_at(level, mob, n: float = 1, pace=None, cls=None, elite: bool = False, group: int = 1) -> float:
    """n kills' whole time at level against mobs of level mob: the fight (fight_factor) and finding the next; elites
    and a group's kills as killtime has them"""
    if group > 1 and not elite:   # (the party's kills go n at a time: the whole kill's nth, as killtime's _model; with
        # fight_factor on the nth less the whole finding time, a harder mob died sooner)
        return kill_secs_at(level, mob, n, pace, cls) / min(5, group)
    k = kill_time(level, pace, cls, elite, group)
    return n * ((k - SEARCH_SECS) * fight_factor(level, mob) + death_secs(level, mob) + SEARCH_SECS)


# Elites and groups (2026-12-06, the clock made honest): a quest's elites had been killed at a normal mob's time and pay,
# alone, so the leveling route's group quests (Guide.lua's Group quests, "yes" by default) were free XP: the route
# with them was 25-30 h quicker to 60 than the one planned without them. Now an elite is killed as killtime has it: on
# your own when one fight leaves you standing (killtime.survives: hunters and warlocks, whose pets hold it, or one well
# under you), else with a group, the smallest that survives it (2 to 5), found in GROUP_FIND_SECS (judgement: asking
# in the zone's channel, waiting, meeting up: about ten minutes of /played a quest, none when you already quest in a
# group: grouped questing, the play-through's --group), the kills shared and their XP split as the game splits it.
# A group found stays for the zone's next elite quests while they come within GROUP_KEEP_SECS (judgement: a group made
# for one elite quest does the others there with you, then breaks up)
GROUP_FIND_SECS = 600.0
GROUP_KEEP_SECS = 1800.0


def elite_party(level, mob=None, cls=None, group: int = 1, kit=None) -> int:
    """the party you kill an elite of level mob with: your own group (group, when more than 1) if it survives the fight,
    else the smallest that does (killtime.survives), at most 5"""
    lv = float(level)
    m = None if mob is None else float(mob)
    for n in range(max(1, int(group)), 6):
        if KT.survives(lv, cls, True, n, m, kit):
            return n
    return 5


# A dungeon run (2026-12-06, the play-through's --dungeons: a flat hour a run, its XP the solo grinding rate's): the run
# as the game's numbers have it. Finding the group DUNGEON_FIND_SECS (judgement: a party of five for a dungeon takes
# longer to gather than a pair for a quest, and the walk to the meeting stone; ~15 minutes). Inside, the part of the
# dungeon the run needs (share: the quests you're there for against the dungeon's, at least DUNGEON_MIN_SHARE, the way
# to its first bosses) of its hostile spawns (killtime GAME["dungeon"], the dump's; Forever's own dungeons, not in it:
# DUNGEON_DEFAULT's spawns at your level): their health over the party's damage (PARTY_DPS of five of you: a tank and a
# healer deal less, judgement) and each pull's overhead (PULL_MOBS a pull, PULL_SECS: the pull, the loot, the walk on
# and the drinks between, judgement). Their XP the game's for each mob at its own level (GAME["dungeon"]'s weights:
# elites ELITE_XP, bosses their ExperienceMultiplier's 2 on top) in a party of five (killtime.xp_share: the group bonus
# shared five ways), at Forever's FOREVER_DUNGEON_XP of Classic's. A whole clear comes to what players say one takes:
# Ragefire Chasm at 15 and the Deadmines at 20 ~45 min, Wailing Caverns ~65, Scarlet Monastery's four wings at 35 ~2 h,
# Blackrock Depths at 55 ~5 h (a quest run of half of it ~2.6 h).
# 2026-12-07, checked against the owner's two runs (a Tauren warrior: Ragefire Chasm at 16, 0.47 h inside, 5.2k XP;
# Wailing Caverns at 22, 2.08 h, 17.9k): 8.6-11k XP an hour inside against the model's ~5k. The dump's spawns had
# missed every spawn whose creature its spawn group picks (the Stockade 28 of 105, Zul'Farrak 129 of 276, the Sunken
# Temple 157 of 338, Gnomeregan 253 of 399), each mob's XP came from the dungeon's middle level, bosses' double XP
# wasn't counted, and FOREVER_DUNGEON_XP was 0.45 (Conquest Capped's estimate). Blizzard's 8 Nov hotfix, "Experience
# rewarded for all enemy kills in dungeons increased by 50%", is reported by its community manager as 40% to 60% of
# Classic Era's (guided.news, 10 Nov; Eurogamer's own sum was 36%, Conquest Capped's 45%, testers 40-60%): 0.60, the
# one figure from Blizzard, and the one nearer the owner's runs. The rest of the gap (about 1.5x) isn't the game's
# rules: rested XP (doubles kill XP; the minutes don't record it), a party under five, a faster clear; not fitted on two
# runs. 2026-12-07: the minutes now record rested XP used and the group's size, and wowgold.dungeonruns measures each run
# against this model (tools/dungeon_runs.py); with the quest XP handed in inside taken out, the two runs' kill XP an
# hour is 1.15x the model's (rested and party size not known for them). Refine this factor once runs with both recorded
# are in
DUNGEON_FIND_SECS = 900.0
DUNGEON_MIN_SHARE = 0.35
PARTY = 5
PARTY_DPS = 0.8
PULL_MOBS, PULL_SECS = 3.0, 30.0
FOREVER_DUNGEON_XP = 0.60
DUNGEON_DEFAULT = (250, 0.6)   # (spawns, elites' share) of a dungeon not in the dump: about the Classic ones' middle


def dungeon_run(level, area=None, share: float = 1.0, cls=None) -> tuple:
    """(seconds inside, XP for you, mobs killed) of a run of the dungeon (its area: Quests.lua's dungeon id) at your
    level, the share of it the run needs (DUNGEON_MIN_SHARE at least); finding the group not counted (DUNGEON_FIND_SECS)"""
    lv = max(1.0, min(60.0, float(level)))
    d = (KT.GAME.get("dungeon") or {}).get(int(area)) if area is not None else None
    if d:
        spawns, mob, elite_share, health = d[:4]
        weights = d[4] if len(d) > 4 else ((mob, spawns * (1 + elite_share * (KT.ELITE_XP - 1))),)
    else:
        spawns, elite_share = DUNGEON_DEFAULT
        mob = lv
        eh = KT.elite_scale(lv)[0]
        normal = KT._between({k: v[0] for k, v in KT.GAME["mob"].items()}, lv)
        health = spawns * normal * (1 + elite_share * (eh - 1))
        weights = ((mob, spawns * (1 + elite_share * (KT.ELITE_XP - 1))),)
    part = max(DUNGEON_MIN_SHARE, min(1.0, float(share)))
    dps = PARTY * PARTY_DPS * KT.parts(lv, cls)["dps"] if cls else \
        PARTY * PARTY_DPS * sum(KT.parts(lv, c)["dps"] for c in KT.CLASSES) / len(KT.CLASSES)
    n = spawns * part
    secs = health * part / max(dps, 1.0) + n / PULL_MOBS * PULL_SECS
    # (each mob's XP at its own level: weights, the dump's spawns by level with the elites' and bosses' multipliers)
    xp = part * sum(w * mob_xp(int(lv), m, 1) for m, w in weights) * KT.xp_share(False, PARTY) * FOREVER_DUNGEON_XP
    return secs, xp, n


# a dungeon run is worth its time when its XP an hour beats the route's questing at your level (2026-12-07: the guide
# offered whichever dungeon was at its best, and the play-through's Orc warrior ran Blackrock Depths at 57 and Blackrock
# Spire at 59, 8 h slower to 60 than questing on). The guide (Dungeons.lua's ns.DungeonAdvice) adds its quests' XP
# inside, those you have left; from here, the rest: what a whole run takes and its mobs give at each level of the
# dungeon's window (dungeon_run, the class average), the way round the run from where the route has you at that level
# (dungeon_worth: the play-through's Orc at 41 went from Kalimdor to Scarlet Monastery for a run of an hour, 40-45 three
# hours slower), finding the group, the least share of it a run is, and the route's XP an hour at each level (hours
# along the route, each side's races together). Measured on the play-through to 60 (warrior, dungeons on): Orc 152.0 ->
# 143.6 h, Human 154.0 -> 139.1 h (without dungeons 143.1 and 139.5). SIDE_RACES: the races a side's pace is measured on (the first: where the
# route has you)
SIDE_RACES = {"H": ("Orc", "Troll", "Tauren", "Scourge"), "A": ("Human", "Dwarf", "NightElf", "Gnome")}
PACE_SPAN = 1      # levels each side of one its pace is the average over (a level's own is uneven: a hub's hand-ins at once)
DUNGEON_WORTH = 0.55   # a run is offered at this share of the route's XP an hour or more (2026-12-07, the owner: "go with 55%":
                      # a player who turns dungeons on gets 4-5 runs to 60, not 1, and still reaches 60 sooner than before the rule;
                      # XP only counts here, not a run's gear or rewards)
WORTH_MARGIN = 5   # levels each side of a dungeon's window its numbers are shipped for (the guide's window may differ)


def on_map(p):
    """a place (_placer's: continent, east, south in yards) as walkratio.far takes it: (instance map, north, west)"""
    return ({"K": 1, "E": 0}.get(p[0], p[0]), -p[2], -p[1])


def _placer(db: dict):
    """place(map, x, y) -> (continent, x, y) in yards, as hours() places a step"""
    from .journey import GEO
    zn = zone_names(db)

    def place(m, x, y):
        name = zn.get(m)
        g = GEO.get(name)
        w, h = G.zone_yards(name)
        if not g:
            return name, x / 100 * w, y / 100 * h
        return (g[0], g[1] / 100 * CONTINENT_YARDS - w / 2 + x / 100 * w,
                g[2] / 100 * CONTINENT_YARDS - h / 2 + y / 100 * h)
    return place


def route_pace(db: dict, f: str, steps: str, at: dict | None = None) -> dict:
    """{level: XP an hour} along the route (steps) for side f: each of its races' hours by level (hours' marks), the
    levels' XP over their time, PACE_SPAN levels each side. at: filled with where the side's first race is as it
    reaches each level"""
    from .advisor import XP_TO_NEXT
    per = {}
    for i, race in enumerate(SIDE_RACES.get(f, ())):
        marks = {1: 0.0}
        hours(db, f, walk_of(db, steps, race), marks=marks, where=at if i == 0 else None)
        for L in range(1, 60):
            if L in marks and L + 1 in marks and marks[L + 1] > marks[L]:
                per.setdefault(L, []).append((XP_TO_NEXT[L], marks[L + 1] - marks[L]))
    out = {}
    for L in range(1, 60):
        xp = sum(x for k in range(L - PACE_SPAN, L + PACE_SPAN + 1) for x, _ in per.get(k, ()))
        secs = sum(s for k in range(L - PACE_SPAN, L + PACE_SPAN + 1) for _, s in per.get(k, ()))
        if secs > 0:
            out[L] = xp / secs * 3600
    return out


def dungeon_worth(db: dict, steps: dict, dungeons: dict) -> dict:
    """{side: {"pace": {level: XP an hour}, "runs": {dungeon: {level: (seconds inside, mob XP, seconds outside)}}}}
    for each side with a route (steps' side key, guide.ROUTE_KEYS' levelling one) and dungeons (guide.dungeon_guides'):
    a whole run's inside, the guide scaling it to the share its quests are; outside, the way round the run from where
    the route has you at that level: its quests' givers, the entrance, their hand-ins and back (nearest first; Travel,
    every flight path of your side known). The play-through's Orc warrior ran Blackrock Spire at 58 and its hand-ins,
    in Kargath, Orgrimmar and the Burning Steppes, were still in the log at 60"""
    out = {}
    maps = db.get("maps") or {}
    quests, npcs, objects = db.get("quests") or {}, db.get("npcs") or {}, db.get("objects") or {}
    place = _placer(db)

    def at(who):   # (an NPC or object's first spot, placed)
        for z, pts in ((who or {}).get("spawns") or {}).items():
            if pts:
                return place(int(maps.get(z) or z), pts[0][0], pts[0][1])
        return None
    for f, ds in (dungeons or {}).items():
        route = (steps or {}).get(f)
        if not route or not ds:
            continue
        where = {}
        pace = route_pace(db, f, route, where)
        trip = Travel(db, f, place)
        trip.known = list(trip.fms)
        kept = {}

        def go(a, b, L):
            key = (a, b, L >= MOUNT_LEVEL)
            if key not in kept:
                kept[key] = trip.go(a, b, level=L)
            return kept[key]

        def tour(a, pts, b, L):   # (a, each of pts nearest first, then b)
            # (in a fixed order, so a tie breaks the same way every run: a set's order changed with the hash seed, and
            # ns.qdb.drun came out different on each build; 2026-12-08)
            secs, left = 0.0, sorted(pts, key=repr)
            while left:
                nxt = min(left, key=lambda p: go(a, p, L))
                secs += go(a, nxt, L)
                left.remove(nxt)
                a = nxt
            return secs + go(a, b, L)
        spots, last = {}, None
        for L in range(1, 61):   # (where the route has you at each level: the last place reached by then)
            last = where.get(L) or last
            spots[L] = last
        runs = {}
        for did, d in ds.items():
            ents = [place(int(maps.get(a) or a), x, y) for a, x, y in d.get("entrances") or ()]
            inside = [int(t[1:]) for t in d["steps"] if t[0] == "c" and int(t[1:]) in quests]
            givers = {p for p in (at(G._who(quests[q].get("start") or {}, npcs, objects)) for q in inside) if p}
            ends = {p for p in (at(G._who(quests[q].get("finish") or {}, npcs, objects)) for q in inside) if p}
            per = {}
            for L in range(max(1, int(d["lo"]) - WORTH_MARGIN), min(60, int(d["hi"]) + WORTH_MARGIN) + 1):
                secs, xp = dungeon_run(L, did)[:2]
                way = 0.0
                if spots.get(L) and ents:
                    me = place(*spots[L])
                    e = min(sorted(ents, key=repr), key=lambda p: go(me, p, L))
                    way = tour(me, givers, e, L) + tour(e, ends, me, L)
                per[L] = (secs, xp, way)
            runs[did] = per
        out[f] = {"pace": pace, "runs": runs}
    return out


def hand_in_xp(xp: float, level: int, lvl: int) -> float:
    """a quest's XP handed in at your level: the game's cut for one 6 or more under you (80, 60, 40, 20%, then 10%).
    The one definition (2026-12-08): journey.quest_xp and the play-through's hand_in_xp are this"""
    d = level - lvl
    return xp * (1.0 if d <= 5 else 0.8 if d == 6 else 0.6 if d == 7 else 0.4 if d == 8 else 0.2 if d == 9 else 0.1)


def hours(db: dict, f: str, walk: list, level: int = 60, start_xp: float = 0.0, finish: bool = False,
          marks: dict | None = None, where: dict | None = None) -> tuple:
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
    usual = db_usual_counts(quests)
    pug = None   # (a group found for elites: its map and until when it stays)
    money, mounted = 0.0, False   # (copper: the quests' money and the kills' loot; the mount bought: MOUNT_COST)
    owed = 0.0   # (training due and not paid yet: TRAIN_DUE; none at the start, as no money: a run from partway starts
    #             square)

    def gain(v):
        nonlocal lv, xp, owed
        xp += v
        while lv < 60 and xp >= XP_TO_NEXT[lv]:
            xp -= XP_TO_NEXT[lv]
            lv += 1
            owed += TRAIN_DUE.get(lv, 0)
            if marks is not None:   # (marks: the seconds played when each level's reached, dungeon_worth's pace)
                marks[lv] = sec
            if where is not None:   # (where: where you are then, (map, x, y): dungeon_worth's way to a dungeon)
                where[lv] = here

    def earn(c):
        """copper earned; the mount bought once you're MOUNT_LEVEL and it's covered"""
        nonlocal money, mounted, sec, owed
        money += c
        paid = min(owed, money)   # (the trainer first: TRAIN_DUE)
        money -= paid
        owed -= paid
        if not mounted and lv >= MOUNT_LEVEL and money >= MOUNT_COST:
            money -= MOUNT_COST
            mounted = trip.mounted = True
            sec += MOUNT_TRIP_SECS

    def grind_to(to):
        nonlocal sec
        while lv < min(to, 60):
            need = XP_TO_NEXT[lv] - xp
            kills = need / kill_xp_at(lv)
            sec += kills * kill_time(lv) / GRIND_SHARE
            at = lv
            gain(need)
            earn(kills * KT.loot(at))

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
            # (held only as Guide.lua's holdOf holds: a quest with a fight level, not a group quest. 2026-12-17, the
            # Orc's 20-40 read 9.5 h over the play-through: every quest with no fight level (a delivery, an item
            # nothing at its level drops) and every group quest was held to its level - OWN_OVER, so the zone was
            # left with them and came back to: Humbert's Sword, The Tear of the Moons, Raising Spirits)
            olvl[q] = int(fl[0]) if fl and not quests[q].get("grp") else 0
    taken = {q for k, q, *_ in steps if k == "accept"}
    has_obj = {q for k, q, *_ in steps if k == "objective"}
    on_route = {q for _, q, *_ in steps}
    log, done, passed = {}, set(), set()   # (log: quest -> its objectives done)
    cave = None   # (the cave you were last in: way_in)
    here = None
    trip = Travel(db, f, place)
    trip.mounted = False   # (on foot until the mount's bought: earn)
    camps = Camps(db, f, zn)

    def needed(r):
        """r is a quest you'd have to do yourself (not a class quest: the class legs', which the walk leaves out)"""
        return r in quests and not G.one_class(quests[r])

    def unlocked(q):
        """as the game offers it (QuestDB.lua's QuestEligible): all of pre handed in and one of pre1. One the walk
        doesn't do is never met (2026-12-22: it had been taken for done, its follow-up's XP free)"""
        Q = quests[q]
        for r in Q.get("pre") or ():
            if r not in done:
                if r in on_route and r not in passed:
                    return "wait"
                if r in passed or needed(r):
                    passed.add(q)
                    return "gone"
        one = Q.get("pre1") or ()
        if one and not any(r in done for r in one):
            if any(r in on_route and r not in passed for r in one):
                return "wait"
            if all(r in passed or needed(r) for r in one):
                passed.add(q)
                return "gone"
        return "todo"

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
            return unlocked(q)
        if k == "objective":
            if q in log and not log[q] and olvl[q] - OWN_OVER > lv:   # (its mobs over you: Guide.lua's hold)
                return "wait"
            return "wait" if q not in log else "gone" if log[q] else "todo"
        if q not in log:   # (nothing but the hand-in: an item's quest)
            return "wait" if q in taken or q in has_obj else unlocked(q)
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
            # (or to where an objective held for its mobs is released, if that's sooner: GrindDue's held. Without it,
            # nothing else being left, the walk ended with the objective and all after it undone)
            to = min((olvl[q] - OWN_OVER for q in (steps[i][1] for i in pending if steps[i][0] == "objective")
                      if q in log and not log[q] and olvl[q] - OWN_OVER > lv), default=None)
            if nxt is not None:
                to = nxt - RED_GAP if to is None else min(to, nxt - RED_GAP)
            if to is None:
                break
            grind_to(min(to, level))
            continue
        k, q, m, x, y = steps[pending[pick]]
        for j in sorted(set(gone + [pick]), reverse=True):
            del pending[j]
        if here is not None:
            got, a = trip.learn(place(*here), lv)   # (a flight master close by: its flight path first)
            sec += got + trip.go(a, place(m, x, y), level=lv)
            if got == 0.0 and here[0] == m:   # (on foot, or riding, on one map: round the camps well over you)
                sec += camps.extra(m, here[1:], (x, y), lv) / run_yps(lv, mounted)
                # (and over the terrain, round mountains and up lifts: walkratio, a walk not a flight)
                pa, pb = place(*here), place(m, x, y)
                straight = math.dist(pa[1:], pb[1:])
                if straight < FAR:
                    sec += straight * (WR.factor(m, here[1:], (x, y), by_map=True) - 1.0) / run_yps(lv, mounted)
            elif got == 0.0:   # (into the next zone, near: the same)
                pa, pb = place(*here), place(m, x, y)
                if pa[0] == pb[0] and math.dist(pa[1:], pb[1:]) < FAR:
                    sec += math.dist(pa[1:], pb[1:]) * (WR.far(on_map(pa), on_map(pb)) - 1.0) / run_yps(lv, mounted)
        here = (m, x, y)
        sec += TALK_SECS
        Q = quests[q]
        if k == "accept":
            log[q] = q not in has_obj
        elif k == "objective":
            log[q] = True
            more, wxp, wk, cave = way_in(q, lv, cave, sec, lambda mb: kill_secs_at(lv, mb) - SEARCH_SECS)   # (a cave's way in)
            sec += more
            at = lv
            gain(wxp)
            earn(wk * KT.loot(at))
            n = objective_kills(Q, usual, db.get("npcs"), db.get("items") or {})
            sec += objective_gathers(Q, usual, db.get("npcs"), db.get("items") or {}) * GATHER_SECS
            mob, at = mob_lv.get(q), lv
            if (Q.get("grp") or 0) > 1:   # (a group quest: its mobs elite, the builder's data has no rank for each)
                party = elite_party(lv, mob)
                fight = kill_secs_at(lv, mob, n, elite=True, group=party)
                if party > 1 and not (pug and pug[0] == m and sec <= pug[1]):   # (a group found here still with you)
                    fight += GROUP_FIND_SECS
                pug = (m, sec + fight + GROUP_KEEP_SECS) if party > 1 else pug
                sec += fight
                gain(mob_xp(lv, mob, n, elite=True, group=party))
            else:
                sec += kill_secs_at(lv, mob, n)
                gain(mob_xp(lv, mob, n))
            earn(n * KT.loot(at))
        else:
            log.pop(q, None)
            done.add(q)
            v = hand_in_xp(Q.get("xp") or Q.get("gx") or Q.get("xpe") or 0, lv, Q.get("lvl") or 1)
            qxp += v
            gain(v)
            earn(Q.get("money") or 0)
    reached = lv
    if finish:
        grind_to(level)
    return sec / 3600, qxp, reached
