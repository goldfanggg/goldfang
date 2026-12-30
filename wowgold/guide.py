"""Goldfang's levelling guide (release plan section 8b, the owner's choice on 2026-11-16: an auto-built guide with an
on-screen arrow, before the public release). The route is one journey (wowgold.journey, since 2026-11-23); this module
is the guide's quest pool (guide_quests), the time each quest takes (quest_minutes, plan_minutes), the class quest
chains (class_legs), the dungeon and event guides, and build_steps, which files the journey's route for each side.

The guide is a list of steps per faction, each "a<quest>" (accept), "c<quest>" (do its objectives) or "t<quest>" (hand
it in), each leg starting with "z<map>" (where it is: the game weighs zones by what's left in them), a starting zone's
legs then "r<races>" (only those races get them), a class quest chain's "k<class bits>" (class_legs). The game
(Guide.lua) works out where you are in it from your quest log, so the order only has to be sensible, not followed
exactly: anything done, too low or not for you is skipped. (The leg-by-leg builder before the journey, leg_map_steps and
refine_legs, was removed 2026-12-16 with its tests: the guide review's stage 8.)
"""
from __future__ import annotations

import math
import os
import re

from . import mapworld as MW
from .killtime import DUNGEONS

HUB_DIST = 4.0      # map percent: givers this close together are one hub
# each faction's capitals and starting zones: a quest whose giver stands only in the other side's is never yours
# (2026-11-16 in game: a Tauren was sent to Darnassus for an Alliance quest the data didn't mark with a faction)
HOME = {"H": {"Durotar", "Mulgore", "Tirisfal Glades", "Orgrimmar", "Thunder Bluff", "Undercity"},
        "A": {"Elwynn Forest", "Dun Morogh", "Teldrassil", "Stormwind City", "Ironforge", "Darnassus"}}
CLASS_SORTS = {-61, -81, -82, -141, -161, -162, -261, -262, -263}   # Questie's class quest categories
LEVEL_AHEAD = 2     # a loop takes quests up to this many levels over where you are by then
# where you are by then (2026-11-23 in game: Sarkoth, level 5, waited for "a later round" while you killed scorpids
# beside its giver at level 4): the XP of what you've handed in and of the kills its objectives take (kill_xp: x["kxp"])
# Forever's own quests (The Adventurer's journals, Camping 101, The Great Outdoors) are filed under a category of
# Forever's, not a zone: each is filed under the zone of the nearest quest giver to where it starts, on the same map
# within REFILE_DIST (2026-11-23 in game: the Lost Journal beside the Den was never picked up). Camping 101 is one per
# profession; the game only offers yours (QuestDB.lua: ns.QuestEligible checks the skill)
FOREVER_SORTS = {-666, -676}
REFILE_DIST = 8.0
# a hand-in this far (map percent, ~300 yards) from every giver of the leg is out of its area (2026-11-23 in game:
# Report to Sen'jin Village was handed in at Sen'jin, then back to the Valley of Trials for Sarkoth): it's handed in at
# the end of the leg, as hand-ins on another map are
AWAY_DIST = 6.0
# a capital's map is a few hundred yards across: all one area (2026-11-23 audit: Stormwind's hand-ins read as trips away)
CITY_ZONES = {1519, 1537, 1657, 1637, 1638, 1497}   # Stormwind, Ironforge, Darnassus, Orgrimmar, Thunder Bluff, Undercity
# objectives this many levels or more over where you are by then wait for the end of the leg (2026-11-23, the owner:
# "yes do all 4", from the review of how good guides handle hard quests: a target 2+ levels over you is deferred to
# the end of the zone, when you've levelled into it)
HARD_OVER = 2
# a timed quest (2026-11-23, the owner: "yes do the timed quests too"): only when its estimated minutes fit within
# TIMER_SHARE of its time limit (as good guides do), never taken early for later, and done as soon as it's taken; an
# escort ("escort", questdb) likewise never taken early, and done at once
TIMER_SHARE = 0.6
TIMER_OTHER_MAP = 8.0   # minutes: a timed quest's hand-in in another zone (a flight or a long run), roughly
# a giver up to PASS_DIST from where you do a step's objectives, whose quest is done at the same spot (within
# MERGE_DIST), is talked to first (2026-11-23 in game: Hana'zua stands among the scorpids; Sarkoth came much later)
PASS_DIST = 8.0
LOG_CAP = 36        # quests open at once: Forever's log holds 40 (2026-11-23, the owner: "In wow forever you can hold 40
                    # quests at a time"; it was 16 of Classic's 20), room left for ones you pick up yourself
MERGE_DIST, MERGE_MAX = 4.0, 4   # objectives this close together (map percent) are one step, up to this many quests
# each race's starting zone (2026-11-17 audit: the route started every Horde race in Durotar, then Tirisfal, with no
# Mulgore at all): its quests up to STARTER_MAX are a leg of their own, marked "r<races>" so only those races get it.
# Race bits as Quests.lua's: 2^(race id - 1)
STARTER_MAX = 14
STARTERS = {"H": {"Durotar": 2 | 128, "Mulgore": 32, "Tirisfal Glades": 16, "Zephras Isle": 1 << 33},
            "A": {"Elwynn Forest": 1, "Dun Morogh": 4 | 64, "Teldrassil": 8, "Zephras Isle": 1 << 32}}
# the starting areas inside them, as the quest data names a quest's zone (questroute's route reads zones by name)
STARTER_AREAS = {"Valley of Trials": "Durotar", "Red Cloud Mesa": "Mulgore", "Camp Narache": "Mulgore",
                 "Deathknell": "Tirisfal Glades", "Northshire Valley": "Elwynn Forest", "Coldridge Valley": "Dun Morogh",
                 "Shadowglen": "Teldrassil"}
# where each starting area puts you (map percent): its first camp is walked from there (2026-11-22 in game: a new Orc was
# sent into Gornek's cave first, then back out to Kaltunk, who stands where you appear, then into the cave again).
# Classic's; Zephras Isle's isn't known, so its walk starts at its busiest giver
STARTER_SPAWNS = {"Durotar": (43.3, 68.6), "Mulgore": (44.2, 76.1), "Tirisfal Glades": (30.2, 71.7),
                  "Elwynn Forest": (48.2, 42.0), "Dun Morogh": (29.9, 71.2), "Teldrassil": (58.6, 44.4)}   # a starting zone in level order: its first camp, then the town
# class quests (2026-11-17, the owner: "work class quests into the route"): a quest for one class is out of the gold
# route and in a leg of its own per chain, "k<class bits>" after its "z<map>" (class bits as the game's: 2^(class id - 1)),
# in chain order; the game puts your class's steps first when your level fits (Guide.lua). Up to CLASS_MAX (the guide
# stops at 60), none that needs a dungeon or a raid. "a<q>|<q>": the same quest from several givers (the data's
# exclusiveTo with the same name, or two chains that open the same way: Halgar's and Gan'rul's Summons both lead to a
# Creature of the Void), or the first steps of two chains that rule each other out: one step, the game offers the nearest
CLASS_MAX = 59


def _pos(thing: dict | None, zone: int, near: tuple | None = None) -> tuple | None:
    """The spawn of an NPC or object in `zone` (nearest to `near` if given), else its first spawn anywhere."""
    if not thing:
        return None
    sp = thing.get("spawns") or {}
    pts = sp.get(zone)
    if not pts:
        return None if near else (tuple(next(iter(sp.values()))[0]) if sp else None)
    if near is None:
        return tuple(pts[0])
    return tuple(min(pts, key=lambda p: (p[0] - near[0]) ** 2 + (p[1] - near[1]) ** 2))


def _dist(a, b) -> float:
    if a is None or b is None:
        return 1e9
    return ((a[0] - b[0]) ** 2 + (a[1] - b[1]) ** 2) ** 0.5


TOUR_MAX = 7   # stops planned as one loop at most (the nearest ones; past that the next pick is the nearest)
TOUR_SLACK = 3.0   # map percent: stops up to this much farther than the nearest are in the loop (measured 2026-11-23:
                   # 2 to 12 tried, 3 shortened all six routes, 0.2 to 0.8%; more pulled far stops in ahead of the hub)


def _tour_first(cands: list, start, end):
    """The first stop of the shortest walk from `start` through every candidate and on to `end` (where the hand-ins
    are; None: nowhere in particular). cands: [(distance from start, kind, quest, point)]. 2026-11-23, the owner on the
    Sen'jin loop ("whats the reasoning for that?", then "yes do all of it"): the walk went to the nearest stop each time,
    which can leave a far one for last and a long way back to the hand-ins. Held-Karp over the TOUR_MAX nearest; ties as
    before, a hand-in first at the same spot, then the nearer."""
    order = sorted(cands, key=lambda c: (c[0], c[1] == "c"))
    if len(order) <= 1 or start is None:
        return order[0]
    # only the stops around here: one far off (a quest carried from earlier) is done later, as the walk comes to it,
    # not pulled into this loop (the first try took Stranglethorn's far objective before the hub's follow-ups)
    pts = [c for c in order if c[0] <= order[0][0] + TOUR_SLACK][:TOUR_MAX]
    if len(pts) <= 1:
        return order[0]
    n = len(pts)
    d = [[_dist(a[3], b[3]) for b in pts] for a in pts]
    to_end = [_dist(a[3], end) if end is not None else 0.0 for a in pts]
    # g[mask][j]: the shortest walk from stop j through the rest of mask (j in it), then to the end
    g = [[0.0] * n for _ in range(1 << n)]
    for mask in range(1, 1 << n):
        for j in range(n):
            if not mask >> j & 1:
                continue
            rest = mask & ~(1 << j)
            if not rest:
                g[mask][j] = to_end[j]
                continue
            g[mask][j] = min(d[j][k] + g[rest][k] for k in range(n) if rest >> k & 1)
    full = (1 << n) - 1
    cost = [pts[j][0] + g[full][j] for j in range(n)]
    best = min(range(n), key=lambda j: (round(cost[j], 6), j))
    # (a hand-in where the chosen stop is: first, as before)
    for c in pts:
        if c[1] == "t" and _dist(c[3], pts[best][3]) < 0.5:
            return c
    return pts[best]


def _who(g: dict, npcs: dict, objects: dict):
    """The NPC or object of a giver/finisher group {"n", "o", "i"}."""
    for n in g.get("n") or []:
        if n in npcs:
            return npcs[n]
    for o in g.get("o") or []:
        if o in objects:
            return objects[o]
    return None


def objective_places(x: dict, npcs: dict, objects: dict, items: dict) -> list[set]:
    """Where each of a quest's objectives is found: for each, the zones of every mob and object it comes from (an item's:
    what drops it and what holds it), by their spawns' maps, else the zone the data files them under (a dungeon's mobs
    have no spawns in the data, only their zone). An empty set: the data has no place for it."""
    obj = x.get("obj") or {}
    parts = [[npcs.get(n)] for n in obj.get("n") or []] + [[objects.get(o)] for o in obj.get("o") or []]
    for i in obj.get("i") or []:
        it = items.get(i) or {}
        parts.append([npcs.get(n) for n in it.get("n") or []] + [objects.get(o) for o in it.get("o") or []])
    out = []
    for srcs in parts:
        places = set()
        for t in srcs:
            if t:
                places |= set(t.get("spawns") or ()) or ({t["zone"]} if t.get("zone") else set())
        out.append(places)
    return out


def inside_objective(x: dict, npcs: dict, objects: dict, items: dict, inside) -> bool:
    """One of a quest's objectives is found only inside: every place it comes from is one inside(zone) says yes to.
    The one rule for "this quest is done in that dungeon" (2026-12-06 in game, the owner at Ratchet on a Tauren warrior
    at 24: Blueleaf Tubers' tubers grow only in Razorfen Kraul, and the Next box sent him to Mebok Mizzyrix's feet,
    "this quest is wrong I'm meant to go do something somewhere else"): the dungeon guides (dungeon_guides), the solo
    quests (guide_quests), the class quests (class_legs) and the planner's pool (journey.pool_of: a raid's) all ask
    it, each with its own inside: one dungeon's zones, any instance, a raid. The game's Dungeons.lua knows a dungeon's
    quests by the dungeon guides' steps (ns.DungeonOfQuest), so by this rule too."""
    return any(p and all(inside(z) for z in p) for p in objective_places(x, npcs, objects, items))


def instance_quest(x: dict, db: dict, kinds=None) -> bool:
    """Done in an instance: filed under one, or an objective found only inside one (inside_objective). kinds: the
    instances' names (mobfarm.INSTANCES, every dungeon and raid, by default)"""
    from .mobfarm import INSTANCES
    kinds = INSTANCES if kinds is None else kinds
    zones = db.get("zones") or {}
    inside = lambda z: zones.get(z) in kinds
    return inside(x.get("zone")) or inside_objective(x, db.get("npcs") or {}, db.get("objects") or {},
                                                     db.get("items") or {}, inside)


def _objective_pos(q: dict, zone: int, near, npcs: dict, objects: dict, items: dict):
    """Where a quest's objectives are, nearest first: its mobs, objects, or the mobs/objects that drop its items."""
    obj = q.get("obj") or {}
    cands = [npcs.get(n) for n in obj.get("n") or []] + [objects.get(o) for o in obj.get("o") or []]
    for i in obj.get("i") or []:
        it = items.get(i) or {}
        cands += [npcs.get(n) for n in it.get("n") or []] + [objects.get(o) for o in it.get("o") or []]
    best = None
    for c in cands:
        p = _pos(c, zone, near or (50.0, 50.0))
        if p and (best is None or _dist(p, near) < _dist(best, near)):
            best = p
    return best


# quests that aren't levelling, whatever their level or XP (2026-11-27, the owner: skip them): Forever's account rewards
# ("Legacy Reward: Spectral Bear Cub", claimed from one NPC: with their level's usual XP the route made a trip to Ratchet
# at ~56 for two of them), the PvP weeklies ("Field of Honor: Week 2") and the Craftsman's Writs (a crafted item each,
# and the data doesn't say which profession: every class was sent for them on the Completionist path). Their steps come
# out of the built route (drop_quests) rather than out of the planner's pool: left out of the pool, the planner chose
# another route, Orc 3.6 h quicker to 60 in the play-through but Human 6.4 h and Night Elf 4.1 h slower; taken out
# after, every race within 0.2 h of the route with them, the same to 25. The cloth donations too ("A Donation of
# Mageweave", 2026-11-28, the owner: yes, after a play-through spent 94 minutes at 59 gathering 60 Mageweave Cloth for
# one): a reputation turn-in of cloth you farm or buy, not levelling (Details > Reputation keeps them)
NOT_LEVELLING = re.compile(r"^(Legacy Reward:|Field of Honor\b|Craftsman's Writ\b|A Donation of\b|Additional Runecloth\b)")


# the quests the route carries this many levels before their next step, left out of the shipped route (long_carries;
# questdb._long_out; 0: off). Measured 2026-12-05 on the play-through (warriors, no dungeons, the kept route on the
# release's data; hours to 60 and quests carried 3+ h, Tauren/Orc/Undead/Human): off 130.0/130.2/129.0/124.4 h and
# 145/147/141/105; 6 levels +1.5/-0.4/+1.9/+2.1 h, carried -7 to -10%; 8 levels +0.7/-0.6/+1.1/-0.2 h, -3 to -8%;
# 10 levels +0.2/-0.7/+0.6/-0.2 h, -3 to -6% (the Undead 0.3 h later to 25 at every setting). Not adopted: some races
# slower, and it removes few carries (15-20 quests a route; the rest of the long ones span fewer levels).
# 2026-12-06 (the owner: "I think we should be doing loops for the most part anyway ... I don't really see why we'd have
# 40 quests unless the guide is not handing quests in early enough"): from the accept to the quest's LAST step
# (LONG_CARRY_TO "last"), so a quest done at once and handed in 20 levels on counts too (The Absent Minded Prospector,
# taken at 21 and handed in at 46; Crushridge Bounty done at 34 and handed in at 57), the dungeons' quests and what they
# need first kept (questdb._dungeon_quests); the levelling route only (questdb._long_out_of). Played to 60 (--camps --field --bags, no dungeons; Tauren, Orc, Human,
# Night Elf warriors, Undead priest, Troll shaman, Dwarf paladin, Gnome mage, Orc hunter, Human priest, Tauren druid),
# 8 levels: -1.9 to +1.5 h, +0.3 on average; the log's mean 15-19 -> 12-16 (finished ones in it ~10 -> ~8), its most
# 35-40 -> 31-37, hours with 30+ in it 1-7 -> 0-5. 10 levels: -1.0 to +0.9 h, +0.0 on average, the mean 1 more. With
# dungeons the hours went with the runs the play-through made (6-24): without the runs' hours within -1.5 to +0.7 h
LONG_CARRY = float(os.environ.get("GF_LONG_CARRY") or 8)
LONG_CARRY_TO = os.environ.get("GF_LONG_CARRY_TO") or "last"   # "last": the quest's last step; "next": its next one


def route_levels(route: str, quests: dict) -> list:
    """the level you're at, about, at each of route's steps: each leg's ("z") middle quest level of what it takes, never
    going down (a leg of low leftovers doesn't take you back)"""
    toks = route.split()
    out, at, leg, lvls = [], 0.0, [], []

    def close():
        nonlocal at
        if lvls:
            lvls.sort()
            at = max(at, float(lvls[len(lvls) // 2]))
        out.extend([at] * len(leg))
        leg.clear(), lvls.clear()
    for t in toks:
        if t[0] in "zk" and leg:
            close()
        leg.append(t)
        if t[0] in "ap" and re.fullmatch(r"[a-z][0-9+|]+", t):
            for i in re.split(r"[+|]", t[1:]):
                lv = (quests.get(int(i)) or {}).get("lvl")
                if lv:
                    lvls.append(lv)
    close()
    return out


def long_carries(route: str, quests: dict, levels: float, to: str = "next", keep=()) -> set:
    """the quests route takes levels or more (route_levels) before its next step of them, objectives or hand-in (to
    "next"), or before its last (to "last": done at once and handed in levels on counts too): in the log all that while,
    a slot of the 40 and its items in your bags (2026-12-05, the owner: "a quest sitting in the log for hours is a real
    cost"). Not one a quest later on the route needs first (its pre), nor keep's, nor a class leg's ("k")"""
    toks = route.split()
    lv = route_levels(route, quests)
    first, nxt, last, mine = {}, {}, {}, set()
    for i, t in enumerate(toks):
        if t[0] == "k":
            break
        if t[0] in "apct" and re.fullmatch(r"[a-z][0-9+|]+", t):
            for s in re.split(r"[+|]", t[1:]):
                q = int(s)
                mine.add(q)
                if t[0] in "ap":
                    first.setdefault(q, i)
                elif q in first:
                    nxt.setdefault(q, i)
                    last[q] = i
    needed = set(keep)
    for q in mine:
        x = quests.get(q) or {}
        needed |= set(x.get("pre") or []) | set(x.get("pre1") or [])
    end = last if to == "last" else nxt
    return {q for q, i in first.items() if q in end and q not in needed and lv[end[q]] - lv[i] >= levels}


def route_quests(route: str) -> set:
    """the quest ids route's steps name (drop_quests' steps)"""
    out = set()
    for t in route.split():
        if t[0] in "apcts" and re.fullmatch(r"[a-z][0-9+|]+", t):
            out |= {int(i) for i in re.split(r"[+|]", t[1:])}
    return out


def fill_objectives(route: str, quests: dict) -> str:
    """route's steps with a "c" step for each quest it hands in whose data has objectives the route has no step for,
    just before its hand-in (2026-12-02: the route checked on QuestieDB 1.1.7 met 1.1.9's data, which gave 13 of its
    Mount Hyjal and other quests objectives they hadn't had, Kits and Cats and Meet the Elders among them; the guide
    never sent you to do them, so they and the quests after them were never handed in: 7 to 10 h more to 60 in the
    play-through). A route meets newer quest data whenever it's laid over another's: the release's on a player's
    QuestieDB, the kept route in the route check"""
    toks = route.split()
    doing = set()
    for t in toks:
        if t[0] == "c" and re.fullmatch(r"[a-z][0-9+|]+", t):
            doing |= {int(i) for i in re.split(r"[+|]", t[1:])}
    out = []
    for t in toks:
        if t[0] == "t" and re.fullmatch(r"[a-z][0-9+|]+", t):
            for i in re.split(r"[+|]", t[1:]):
                q = int(i)
                o = (quests.get(q) or {}).get("obj") or {}
                if q not in doing and any(o.get(k) for k in ("n", "o", "i")):
                    out.append(f"c{q}")
                    doing.add(q)
        out.append(t)
    return " ".join(out)


# a quest only a giver on the move all over a zone has: off the leveling routes (2026-12-26 in game, the owner after
# Bodyguard for Hire, whose Cork Gizelton walks Desolace with his caravan, 4,760 yards round, and offers it only while it
# stops, about once an hour: "ran all over the map for this guy", then "just found him... no quest"). The next longest
# round of a giver on the routes is 2,100 yards; the full route keeps them
ROAMS = 3000   # yards round


def roaming_quests(db: dict) -> set:
    """the quests every giver of which walks ROAMS yards or more"""
    npcs, names, yards = db.get("npcs") or {}, db.get("zones") or {}, db.get("yards") or {}

    def far(n):
        for m, p in ((npcs.get(n) or {}).get("path") or {}).items():
            size = yards.get(names.get(m)) or zone_yards(names.get(m) or m)
            w, h = size
            if sum(math.hypot((a[0] - b[0]) * w / 100, (a[1] - b[1]) * h / 100) for a, b in zip(p, p[1:])) >= ROAMS:
                return True
        return False
    out = set()
    for q, x in (db.get("quests") or {}).items():
        s = x.get("start") or {}
        if s.get("n") and not s.get("o") and not s.get("i") and all(far(n) for n in s["n"]):
            out.add(q)
    return out


def drop_quests(route: str, out: set) -> str:
    """route's steps ("z14 a12 c12+13 t7|9 ...") without these quests: each step's other quests stay, a step with none left
    goes, and a leg ("z") with no step left (the Barrens' trip to Ratchet at ~56 for the Legacy Rewards)"""
    keep = []
    for t in route.split():
        if t[0] in "apcts" and re.fullmatch(r"[a-z][0-9+|]+", t):
            parts = re.split(r"([+|])", t[1:])
            kept = [(("" if k == 0 else parts[2 * k - 1]), i) for k, i in enumerate(parts[0::2]) if int(i) not in out]
            if not kept:
                continue
            t = t[0] + kept[0][1] + "".join(sep + i for sep, i in kept[1:])
        keep.append(t)
    return " ".join(t for i, t in enumerate(keep) if t[0] != "z" or (i + 1 < len(keep) and keep[i + 1][0] != "z"))


def guide_quests(db: dict, f: str, dungeons: bool = False, repeatables: bool = False) -> dict:
    """The quests the guide can use for faction f: solo questing (no dungeon or battleground quests: 2026-11-16 in game it
    sent a level 30 to a level 22 Blackfathom Deeps quest across the continent), no repeatables, nothing you can't take
    for long after its level (a mount at 60 filed at level 1), nothing filed under a profession or an event rather than
    a zone (class quests stay: the game checks your class), nothing whose giver is the other faction's. dungeons: the
    completionist path's, with dungeon quests (battlegrounds still out); repeatables: the reputation plans' turn-ins."""
    from .gamedata import ALLIANCE_RACES, HORDE_RACES, SKYBORNE
    from .mobfarm import INSTANCES
    from .questroute import BATTLEGROUNDS
    zones, npcs, objects = db.get("zones") or {}, db.get("npcs") or {}, db.get("objects") or {}
    group = BATTLEGROUNDS if dungeons else INSTANCES | BATTLEGROUNDS
    other = "A" if f == "H" else "H"
    mask = (HORDE_RACES if f == "H" else ALLIANCE_RACES) | SKYBORNE[f]

    def theirs(x):   # its giver is the other faction's (an NPC only they can talk to), or stands only in their home
        g = _who(x.get("start") or {}, npcs, objects)
        if g and g.get("f") == other:
            return True
        places = {zones.get(z) for z in ((g or {}).get("spawns") or {})}
        return bool(places) and places <= HOME[other]
    quests = db.get("quests") or {}
    refiled = _refile_forever(quests, npcs, objects)
    # (solo: nor one with an objective found only inside an instance, wherever it's filed: instance_quest, 2026-12-06;
    # a class quest's chain is class_legs', which leaves those out by the same rule and what comes after them)
    inside = (lambda x: False) if dungeons else (lambda x: not one_class(x) and instance_quest(x, db, INSTANCES))
    # (an event's quests are its own guide's, wowgold.events: a few are filed under a zone, the war effort's and the faire's)
    # (a class quest of level -1, the data's "your level", is in: class_legs, 2026-11-25)
    return {q: refiled.get(q, x) for q, x in quests.items()
            if not x.get("ev") and zones.get(x.get("zone")) not in group and (repeatables or not x.get("repeat"))
            and not inside(x)
            and ((x.get("req") or 0) <= (x.get("lvl") or 0) + 10 or (one_class(x) and (x.get("lvl") or 0) < 0))
            and (not isinstance(x.get("zone"), int) or x["zone"] > 0 or x["zone"] in CLASS_SORTS or q in refiled)
            and (not x.get("races") or x["races"] & mask) and not theirs(x)
            and not (x.get("timer") and timed_minutes(x, npcs, objects) * 60 > TIMER_SHARE * x["timer"])}


def timed_minutes(x: dict, npcs: dict, objects: dict) -> float:
    """About how long a timed quest takes from taking it to handing it in: its minutes (the objectives and the walk out to
    them) and the walk from its giver to where it's handed in, TIMER_OTHER_MAP when that's another zone."""
    m = x.get("mins") or x.get("est") or 0
    g, f = _who(x.get("start") or {}, npcs, objects), _who(x.get("finish") or {}, npcs, objects)
    gs, fs = (g or {}).get("spawns") or {}, (f or {}).get("spawns") or {}
    same = next((z for z in gs if z in fs), None)
    if same is not None:
        return m + walk_min(_dist(tuple(gs[same][0]), tuple(fs[same][0])), same, x.get("lvl") or 1)
    return m + (TIMER_OTHER_MAP if gs and fs else 0)


def _refile_forever(quests: dict, npcs: dict, objects: dict) -> dict:
    """{quest: a copy filed under a zone} for Forever's own quests (FOREVER_SORTS): the zone of the quest giver nearest
    to where it starts, on the same map and within REFILE_DIST; none near, it stays out."""
    todo = {q: x for q, x in quests.items() if x.get("zone") in FOREVER_SORTS}
    if not todo:
        return {}
    by_map: dict = {}
    for q, x in quests.items():
        z = x.get("zone")
        if not (isinstance(z, int) and z > 0):
            continue
        g = _who(x.get("start") or {}, npcs, objects)
        for m, pts in ((g or {}).get("spawns") or {}).items():
            for p in pts[:3]:
                by_map.setdefault(m, []).append((tuple(p), z))
    out = {}
    for q, x in todo.items():
        g = _who(x.get("start") or {}, npcs, objects)
        best = None
        for m, pts in ((g or {}).get("spawns") or {}).items():
            for p in pts:
                for o, z in by_map.get(m, []):
                    d = _dist(tuple(p), o)
                    if d <= REFILE_DIST and (best is None or d < best[0]):
                        best = (d, z)
        if best:
            out[q] = dict(x, zone=best[1])
    return out


# routes (release plan 8c, 2026-11-17, the owner: "a fast path, a gold focused path ... a completionist path"; 2026-11-25,
# "collapse the paths as you described": Fast, Balanced and Gold, chosen from one set of ways, all picked the same one,
# so two routes and the gold a toggle in the game, Mount money): per faction, "H" the levelling route (the quickest to
# 60), "H.all" the completionist's (every quest, zone by zone in level order, dungeon and group quests included) and
# "H.money" the quests after 60 that pay well enough, which the game adds after the levelling route with Mount money on,
# and "H.solo" the levelling route planned without group and elite quests, which the game takes with Group quests off
# (Guide.lua, Settings > Route)
PATHS = ("levelling", "all")
ROUTE_KEYS = {"levelling": "", "all": ".all", "money": ".money", "solo": ".solo"}   # (the steps' keys: the faction's letter and this)
# a quest's time, roughly: talking to its giver and back, each kill, each object, walking out to the objectives and back
TALK_MIN, KILL_MIN, OBJ_MIN = 1.0, 0.5, 0.4
MAX_QUEST_MIN = 90.0   # the longest a quest's estimate runs (quest_minutes, kill_xp)
# on foot: 400 yards a minute, 6.67 a second, a little under the game's 7 (routetime.RUN_YPS, Travel.lua's RUN) as an
# allowance for ground that isn't a straight line (2026-12-16: the game's 7 here played 0.5 to 3.1 h slower to 60 for
# the four races; tests/test_shared_constants.py)
YD_PER_MIN = 400.0
MOUNT_LEVEL, MOUNT_YD_PER_MIN = 40, 640.0   # your first mount (Forever: at 40), 60% quicker
# how big each zone is, yards (width, height): the game's own sizes as Goldfang measures them (GoldfangDB.mapYards, the
# addon's ns.MapYards, read in by wowgold.ingest), else from the game's files (2026-11-24, the owner: "fix hillsbrad too": every
# zone had been taken as 1,200 yards across, a quarter of Hillsbrad and an eighth of the Barrens, so a walk to the far
# end of a zone and back read as 3 minutes and the route kept them)
ZONE_YARDS = {n: (v[5], v[4]) for n, v in MW.BY_NAME.items()}   # (2026-12-24: the game's own table, wowgold.mapworld;
#                                                 Classic's before: Mulgore, Hillsbrad and Eastern Plaguelands wrong)
DEFAULT_YARDS = (4500.0, 3000.0)   # a zone with neither (Forever's own, until Goldfang has measured it)
_ZONE_NAME: dict = {}   # zone id -> name, and the measured sizes, for the database being built (set_zones)
_YARDS: dict = {}


def set_zones(db: dict) -> None:
    """The zone names and measured sizes walk_min goes by: the quest database's (wowgold.questdb.build)."""
    _ZONE_NAME.clear()
    _ZONE_NAME.update(db.get("zones") or {})
    _YARDS.clear()
    _YARDS.update(db.get("yards") or {})


def zone_yards(zone) -> tuple:
    """(width, height) in yards of a zone (its id or name)"""
    name = zone if isinstance(zone, str) else _ZONE_NAME.get(zone)
    return _YARDS.get(name) or ZONE_YARDS.get(name) or DEFAULT_YARDS


def yd_per_pct(zone) -> float:
    """yards in one map percent of a zone (the mean of across and down: a walk goes both ways)"""
    w, h = zone_yards(zone)
    return (w + h) / 200


def walk_min(pct: float, zone, level: int = 1) -> float:
    """minutes to walk pct map percent in a zone, at a level (on your mount from MOUNT_LEVEL)"""
    return pct * yd_per_pct(zone) / (MOUNT_YD_PER_MIN if level >= MOUNT_LEVEL else YD_PER_MIN)
UNKNOWN_DROP = 0.35                    # an item's drop chance when the data has none
# nothing that needs level 60 or a raid (the guide ends at 60)
RAIDS = {"Molten Core", "Onyxia's Lair", "Blackwing Lair", "Zul'Gurub", "Ruins of Ahn'Qiraj", "Temple of Ahn'Qiraj",
         "Naxxramas"}


def kill_xp(x: dict, items: dict, drops: dict) -> int:
    """About the XP of the kills a quest's objectives take: each mob to kill, and for an item that drops, the kills its
    drop rate takes (UNKNOWN_DROP when the data has none); a kill at the quest's level is worth Classic's level * 5 + 45.
    An item from objects takes no kills."""
    from .routetime import kill_xp_at, takes
    obj, counts = x.get("obj") or {}, x.get("counts") or {}
    kills = sum(counts.get(n) or 8 for n in obj.get("n") or [])
    for i in obj.get("i") or []:
        need = takes(i, counts.get(i)) or 6
        rate = _drop_rate(i, items, drops)
        if rate:
            kills += need / max(rate, 0.05)
        elif not (items.get(i) or {}).get("o"):
            kills += need / UNKNOWN_DROP
    # (no more kills than fit in the quest's time, quest_minutes' cap: 2026-11-24, a few rare drops read as 173,600 XP)
    kills = min(kills, MAX_QUEST_MIN / KILL_MIN)
    return int(kills * kill_xp_at(x.get("lvl") or 1))


GATHER_OVER = 0.1   # an item that's also picked up from objects is gathered, unless it drops this often or more


def _drop_rate(i, items: dict, drops: dict):
    """the best drop rate of a quest item, or None: none known, or it's gathered from objects and only rarely drops
    (2026-11-24: Un'Goro's power crystals lie about the crater and drop one time in a thousand; read as drops, Crystals
    of Power took 90 minutes of kills)"""
    rate = max((r for r, _, _ in drops.get(i) or [] if r and r > 0), default=None)
    if rate and rate < GATHER_OVER and (items.get(i) or {}).get("o"):
        return None
    return rate


def quest_minutes(x: dict, npcs: dict, objects: dict, items: dict, drops: dict) -> float:
    """About how long a quest takes, in minutes (the fast path's XP per minute; Quests.lua's mins)."""
    from .routetime import takes
    obj, counts = x.get("obj") or {}, x.get("counts") or {}
    m = TALK_MIN
    for n in obj.get("n") or []:
        m += KILL_MIN * (counts.get(n) or 8)
    for o in obj.get("o") or []:
        m += OBJ_MIN * (counts.get(o) or 5)
    for i in obj.get("i") or []:
        need = takes(i, counts.get(i)) or 6
        rate = _drop_rate(i, items, drops)
        if rate:
            m += KILL_MIN * need / max(rate, 0.05)
        elif (items.get(i) or {}).get("o"):
            m += OBJ_MIN * need
        else:
            m += KILL_MIN * need / UNKNOWN_DROP
    g = _who(x.get("start") or {}, npcs, objects)
    sp = (g or {}).get("spawns") or {}
    if sp:
        zone = next(iter(sp))
        gp = tuple(sp[zone][0])
        op = _objective_pos(x, zone, gp, npcs, objects, items)
        if op:
            m += walk_min(2 * _dist(gp, op), zone, x.get("lvl") or 1)
    return round(min(m, MAX_QUEST_MIN), 1)


# your own quest times (2026-11-22, the owner wants the companion to use your own quest times: Learn.lua records how long
# each quest took you, accept to hand-in, and the game already prefers them; the companion's Fast path still ranked by
# the estimate): the middle of the times kept (the lower of the two middle ones, as the game's ns.LearnedMinutes), from
# LEARNED_SAMPLES or more, held to LEARNED_RANGE times the estimate. A time is accept to hand-in, so a quest picked up
# with five others at a hub and handed in with them reads the whole hub's time, and one left in the log while you went
# elsewhere reads hours (the game keeps up to 240 minutes); a 0 is a talk-to handed straight back. Held rather than
# thrown away: a quest that really takes you four times the guess still moves the plan that way, and no one time
# turns it upside down
LEARNED_SAMPLES = 2   # (2026-11-25, the owner plays at their own pace: one slow go isn't how long a quest takes)
LEARNED_RANGE = (0.25, 4.0)
LEARNED_FLOOR = 0.5    # minutes: the least a learned time counts as (the fast path's own floor)
# a step you got stuck on (2026-11-22, the owner, on what the guide should do with them: "Lower its priority"): how long
# it usually stays first in the guide (Learn.lua's stuck, the last 5 stalls of 10 minutes or more, the middle one) is its
# minutes when that's slower, so the Fast path puts it later or leaves it out once it's no longer worth the XP; nothing is
# removed outright. A stall can only make a quest slower, and counts up to STUCK_CAP (the game's longest quest time).
# 2026-11-22, the owner, on how stalls were measured: "pause the clock while you're AFK or in a city, and use the typical
# stall rather than the longest" (the game's clock now stops then; the middle one here, as the game's ns.LearnedStall)
STUCK_CAP = 240.0


def middle_minutes(raw) -> float | None:
    """A list of minutes as Learn.lua keeps them ("m,m,m"; an old plain number reads as a list of one) -> the middle one
    (the lower of the two middle ones, as the game's), or None; what isn't a number is passed over."""
    import math
    ms = []
    for v in str(raw if raw is not None else "").split(","):
        try:
            m = float(v)
        except ValueError:
            continue
        if math.isfinite(m) and m >= 0:
            ms.append(m)
    if not ms:
        return None
    ms.sort()
    return ms[(len(ms) + 1) // 2 - 1]


def learned_quests(con) -> dict[int, dict]:
    """{quest: {"times": [minutes, ...], "stuck": minutes or None}}: what Learn.lua recorded (learn_quests,
    wowgold.ingest.ingest_learning); {} without any (a database from before learning has no table)."""
    out = {}
    try:
        rows = con.execute("SELECT quest, minutes, stuck FROM learn_quests "
                           "WHERE (minutes IS NOT NULL AND minutes != '') OR stuck IS NOT NULL").fetchall()
    except Exception:  # noqa: BLE001  (no table: nothing learned)
        return {}
    for q, raw, stuck in rows:
        import math
        ms = []
        for v in str(raw or "").split(","):
            try:
                m = float(v)
            except ValueError:
                continue
            if math.isfinite(m) and m >= 0:
                ms.append(m)
        st = middle_minutes(stuck)   # (the typical stall: wowgold.ingest keeps it; a list or a number reads the same)
        st = st if st and st > 0 else None
        if ms or st:
            out[int(q)] = {"times": ms, "stuck": st}
    return out


def own_minutes(estimate: float, learned: dict | None) -> float:
    """A quest's minutes from what Goldfang learned of it (learned_quests): your own times when there are
    LEARNED_SAMPLES, held to LEARNED_RANGE of the estimate (else the estimate), never under LEARNED_FLOOR; with no
    estimate (none, or 0) your own with only that floor; then its stall, when that's slower (up to STUCK_CAP). The game's
    rule is the same (Learn.lua's ns.QuestMinutes: 2026-11-22 review, with no estimate it took yours and this gave half a
    minute)."""
    if not learned:
        return estimate
    m = estimate
    ms = sorted(learned.get("times") or [])
    if len(ms) >= LEARNED_SAMPLES:
        mid = ms[(len(ms) + 1) // 2 - 1]
        if estimate and estimate > 0:
            mid = min(max(mid, estimate * LEARNED_RANGE[0]), estimate * LEARNED_RANGE[1])
        m = round(max(mid, LEARNED_FLOOR), 1)
    st = min(middle_minutes(learned.get("stuck")) or 0, STUCK_CAP)
    return round(st, 1) if st > (m or 0) else m


# dungeon guides (release plan 8c, 2026-11-17, the owner: "dungeon quest guides would be good too, I also think advice on
# when to run them optimally"): Classic's five-player dungeons, each with its quests for your side, the levels it's
# worth most at (the most XP from its quests you can take and that aren't grey), and the steps for a run: pick-ups,
# the dungeon, hand-ins
CLASSIC_DUNGEONS = tuple(area for area, _, _ in DUNGEONS)   # (killtime's table of them, 2026-12-08)
# WoW Forever's own (mobfarm.FOREVER_INSTANCES; their entrances from QuestieDB 1.1.9's dungeon table, 2026-12-02): the
# Hall of Thanes, Ruins of Lordaeron, Excavation Site: Wetlands, City of Dalaran, the Drowned City, Krol'dok Stronghold,
# Alcaz Prison, Blackmaw Hold, the Shaper's Terrace
FOREVER_DUNGEONS = (16919, 16611, 16732, 16544, 16550, 16842, 16620, 16554, 16667)
WINDOW = 0.8   # the levels a dungeon pays this share of its best or more


def grey_level(level: int) -> int:
    """The highest quest level that's grey at your level (the game's steps; QuestDB.lua's ns.GreyLevel)."""
    if level <= 5:
        return 0
    if level <= 39:
        return level - 5 - level // 10
    if level <= 59:
        return level - 1 - level // 5
    return level - 9


CHAIN_MAX = 5     # a dungeon quest's chain: this many quests before it and after it, at most
CHAIN_UNDER = 10  # ...none more than this many levels under the dungeon's lowest
CHAIN_STEP = 5    # ...and a quest after one no more than this many levels over it
CHAIN_KEEP = 8    # ...and the nearest this many each way
LATER_OVER = 12   # levels over a dungeon's middle quest: one that sends you back there later


def chains(qs: list, quests: dict, upto: int = 60, low: int = 0) -> tuple[list, list]:
    """the quests in the chains of a dungeon's quests (qs) that aren't themselves done inside: (the ones before, the
    farthest back first; the ones after, in order). Before: all of "pre", the first of "pre1"; after: "next". Only your
    side's (quests). 2026-12-02 in game, the owner, of Ragefire Chasm: "you're missing a quest": its guide had Hidden
    Enemies' third part, killing Jergosh and Bazzalan inside, and not the two before it (Thrall's, and Lieutenant's
    Insignia in Durotar), so it was never offered, nor the two hand-ins after it in Orgrimmar"""
    inside = set(qs)
    back, fwd = {}, {}
    can = lambda q: (quests[q].get("req") or quests[q].get("lvl") or 0) <= upto and (quests[q].get("lvl") or 0) >= low
    front = list(qs)
    for depth in range(1, CHAIN_MAX + 1):
        nxt_front = []
        for q in front:
            x = quests[q]
            for p in (x.get("pre") or []) + (x.get("pre1") or [])[:1]:
                if p in quests and p not in inside and p not in back and p not in fwd and can(p):
                    back[p] = depth
                    nxt_front.append(p)
        front = nxt_front
    front = list(qs)
    for depth in range(1, CHAIN_MAX + 1):
        nxt_front = []
        for q in front:
            n = quests[q].get("next")
            # (and no more than CHAIN_STEP levels over the one before it: Gnomeregan's Rig Wars, 35, went on to Spirit
            # Totem, 52)
            if (n in quests and n not in inside and n not in back and n not in fwd and can(n)
                    and (quests[n].get("lvl") or 0) <= (quests[q].get("lvl") or 0) + CHAIN_STEP):
                fwd[n] = depth
                nxt_front.append(n)
        front = nxt_front
    # (the CHAIN_KEEP nearest each way: the level 60 dungeons' quests link into long chains, Upper Blackrock Spire's had
    # 49 before and 12 after, over the addon's memory budget)
    back = dict(sorted(back.items(), key=lambda kv: (kv[1], kv[0]))[:CHAIN_KEEP])
    fwd = dict(sorted(fwd.items(), key=lambda kv: (kv[1], kv[0]))[:CHAIN_KEEP])
    return (sorted(back, key=lambda q: (-back[q], q)), sorted(fwd, key=lambda q: (fwd[q], q)))


def dungeon_guides(db: dict, f: str, table: dict) -> dict:
    """{dungeon area: {name, lo, hi, best, n, xp, gold, entrances, steps}} for faction f (table: gamedata.dungeons)."""
    from .questdb import _walk
    quests = guide_quests(db, f, dungeons=True)
    npcs, objects, items = db.get("npcs") or {}, db.get("objects") or {}, db.get("items") or {}
    xp = lambda q: quests[q].get("gx") or quests[q].get("xp") or quests[q].get("xpe") or 0
    gold = lambda q: quests[q].get("gv") or quests[q].get("money") or 0
    out = {}
    for did in CLASSIC_DUNGEONS + FOREVER_DUNGEONS:
        d = table.get(did)
        if not d:
            continue
        ids = {did, *d["alt"]}

        def inside(x):
            # (filed under the dungeon, or an objective found only there: every mob and object it comes from inside.
            # Any one inside counted, 2026-12-03: Thelsamar Blood Sausages' Boar Intestines drop from boars in Razorfen
            # Kraul and from plenty outside; Rite of Vision's Well Stone from one Maraudon mob and Mulgore's well; the
            # shamans' Elemental Mastery's elements all over the world. They were those dungeons' quests: their guides
            # took them, their level windows stretched (Gnomeregan's to 59), and they were left out for a player who
            # said no to dungeon quests). The one rule, inside_objective (the solo route's and the class quests' too)
            return x.get("zone") in ids or inside_objective(x, npcs, objects, items, lambda z: z in ids)
        qs = [q for q, x in quests.items() if inside(x) and xp(q) > 0]
        if not qs:
            continue
        lvl = lambda q: quests[q].get("lvl") or 0
        # (its own quests, not ones that send you back there LATER_OVER levels on: the City of Dalaran has four of level 33
        # and three of 52-60 for the Alliance, who were told "run at 56-60" of a level 28-33 dungeon. 2026-12-23, the
        # advice review)
        mid = sorted(map(lvl, qs))[(len(qs) - 1) // 2]
        qs = [q for q in qs if lvl(q) <= mid + LATER_OVER]
        req = lambda q: quests[q].get("req") or lvl(q)
        worth = {L: sum(xp(q) for q in qs if req(q) <= L and grey_level(L) < lvl(q) <= L + 4) for L in range(1, 61)}
        top = max(worth.values())
        if top <= 0:
            continue
        good = [L for L, v in worth.items() if v >= WINDOW * top]
        # (a chain's quests you can take by the top of its levels: Sunken Temple's Eranikus quest ends a level 60 raid
        # chain that starts in Silithus)
        # (and none more than CHAIN_UNDER levels under its lowest: Maraudon had Mulgore's Rite of Vision chain, levels
        # 6-14, through a quest the data puts in it)
        before, after = chains(qs, quests, max(good), min(good) - CHAIN_UNDER)
        best = max(worth, key=lambda L: (worth[L], -L))
        # the run: pick-ups by where their givers stand (walking order on each map), the dungeon, the hand-ins
        by_map = {}
        for q in qs:
            g = _who(quests[q].get("start") or {}, npcs, objects)
            m = next(iter((g or {}).get("spawns") or {}), None)
            by_map.setdefault(m, []).append(q)
        order = []
        for m, these in sorted(by_map.items(), key=lambda kv: (kv[0] is None, -len(kv[1]))):
            order += _walk(these, m, quests, npcs) if m is not None else sorted(these, key=lvl)
        has_obj = lambda q: any((quests[q].get("obj") or {}).values())

        def outside(these):   # a chain's quests outside the dungeon, one after another: accept, do (C), hand in
            out_ = []
            for q in these:
                if _who(quests[q].get("start") or {}, npcs, objects):
                    out_.append(f"a{q}")
                if has_obj(q):
                    out_.append(f"C{q}")
                out_.append(f"t{q}")
            return out_
        steps = outside(before)
        steps += [f"a{q}" for q in order if _who(quests[q].get("start") or {}, npcs, objects)]
        steps += [f"c{q}" for q in order if has_obj(q)]
        steps += [f"t{q}" for q in order]
        steps += outside(after)
        every = qs + before + after
        out[did] = {"name": d["name"], "lo": min(good), "hi": max(good), "best": best, "n": len(every),
                    "xp": sum(xp(q) for q in every), "gold": sum(gold(q) for q in every), "entrances": d["entrances"],
                    "steps": steps}
    return out


def event_guides(db: dict, f: str) -> dict:
    """{event id: steps} for faction f (wowgold.events, Events.lua): each event's quests your side can take, by where
    their givers stand (the map with most first, walking order on each): pick-ups, objectives, hand-ins, map by map; a
    repeatable turn-in as r<quest> at the end (listed, not walked: the game never marks it done). Every level and
    dungeon is in: an event is a guide you pick, and the game checks the level you need."""
    from .gamedata import ALLIANCE_RACES, HORDE_RACES, SKYBORNE
    from .questdb import _walk
    npcs, objects, zones = db.get("npcs") or {}, db.get("objects") or {}, db.get("zones") or {}
    other = "A" if f == "H" else "H"
    mask = (HORDE_RACES if f == "H" else ALLIANCE_RACES) | SKYBORNE[f]

    def theirs(x):   # as guide_quests: the other faction's giver, or one standing only in their home
        g = _who(x.get("start") or {}, npcs, objects)
        if g and g.get("f") == other:
            return True
        places = {zones.get(z) for z in ((g or {}).get("spawns") or {})}
        return bool(places) and places <= HOME[other]
    per = {}
    for q, x in (db.get("quests") or {}).items():
        if x.get("ev") and (not x.get("races") or x["races"] & mask) and not theirs(x):
            per.setdefault(x["ev"], {})[q] = x
    out = {}
    for ev, quests in per.items():
        once = {q: x for q, x in quests.items() if not x.get("repeat")}
        lvl = lambda q: (quests[q].get("req") or quests[q].get("lvl") or 0, q)
        by_map = {}
        for q in once:
            g = _who(once[q].get("start") or {}, npcs, objects)
            by_map.setdefault(next(iter((g or {}).get("spawns") or {}), None), []).append(q)
        steps = []
        for m, these in sorted(by_map.items(), key=lambda kv: (kv[0] is None, -len(kv[1]), kv[0] or 0)):
            order = _walk(these, m, once, npcs) if m is not None else sorted(these, key=lvl)
            steps += [f"a{q}" for q in order if _who(once[q].get("start") or {}, npcs, objects)]
            steps += [f"c{q}" for q in order if any((once[q].get("obj") or {}).values())]
            steps += [f"t{q}" for q in order]
        steps += [f"r{q}" for q in sorted((q for q in quests if q not in once), key=lvl)]
        out[ev] = steps
    return out


def one_class(x: dict) -> bool:
    """A quest for one class (a class quest; a mask of several classes is an ordinary quest that leaves some out)."""
    m = x.get("cls") or 0
    return m > 0 and m & (m - 1) == 0


def class_legs(quests: dict, npcs: dict, objects: dict, items: dict, zones: dict) -> list[dict]:
    """The class quests as chains: [{"zone": map of its first giver, "cls": class bits, "steps": [...]}, ...] in level
    order (see CLASS_MAX). quests: the faction's (guide_quests)."""
    from .mobfarm import INSTANCES
    cq = {q: x for q, x in quests.items() if one_class(x)}
    # (a level under 1 is the data's "your level": the level you can take it at, 2026-11-25)
    lvl = lambda q: (cq[q].get("lvl") or 0) if (cq[q].get("lvl") or 0) > 0 else (cq[q].get("req") or 0)

    def inside(x):   # an objective only found in a dungeon or a raid (inside_objective: the one rule)
        return inside_objective(x, npcs, objects, items, lambda z: zones.get(z) in INSTANCES)
    before = {}
    for q, x in cq.items():
        n = x.get("next")
        if n in cq and n != q:
            before.setdefault(n, []).append(q)
    pre = lambda q: [p for p in cq[q].get("pre") or [] if p in cq]
    soft = lambda q: [p for p in (cq[q].get("pre1") or []) + before.get(q, []) if p in cq]
    # (and one that needs a quest the guide hasn't got, 2026-11-25, the play-through: a warlock's The Binding and News of
    # Dogran were on the route without Hearts of the Pure and Blind Cazul before them, the data's level -1, so left out
    # of the faction's quests: never offered. A negative id is the data's "while you have it", not a quest done)
    def missing(x):
        pre = [p for p in x.get("pre") or [] if p > 0]
        pre1 = [p for p in x.get("pre1") or [] if p > 0]
        return any(p not in quests for p in pre) or bool(pre1 and not any(p in quests for p in pre1))
    out = {q for q, x in cq.items() if (x.get("name") or "").startswith("<") or lvl(q) > CLASS_MAX
           or (x.get("req") or 0) > CLASS_MAX or inside(x) or missing(x)}
    changed = True
    while changed:   # a chain stops where a step is out: what comes after it can't be had
        changed = False
        for q in cq:
            if q not in out and (any(p in out for p in pre(q)) or (soft(q) and all(p in out for p in soft(q)))):
                out.add(q)
                changed = True
    keep = [q for q in cq if q not in out]
    # the same quest from several givers: one step
    up = {q: q for q in keep}

    def find(q):
        while up[q] != q:
            up[q] = up[up[q]]
            q = up[q]
        return q

    def join(a, b):
        up[find(a)] = find(b)
    for q in keep:
        for e in cq[q].get("excl") or []:   # (it also rules out other chains: the Undead warrior's and the rest's)
            if e in up and cq[e]["name"] == cq[q]["name"]:
                join(q, e)
    roots = [q for q in keep if not pre(q) and not soft(q)]
    for i, a in enumerate(roots):
        for b in roots[i + 1:]:
            xa, xb = cq[a], cq[b]
            na, nb = cq.get(xa.get("next")), cq.get(xb.get("next"))
            if (na and nb and na["name"] == nb["name"] and xa["cls"] == xb["cls"] and xa.get("races") == xb.get("races")
                    and xa.get("req") == xb.get("req")):
                join(a, b)
    # two chains that rule each other out (the Undead warrior's Dillinger and everyone else's Uzzek; Piercing the Veil
    # and Vile Familiars): their first steps are one, the nearest offered; the game drops the other once you're on one
    kids = {}
    for q in keep:
        for p in pre(q) + soft(q):
            kids.setdefault(p, []).append(q)

    def reach(r):
        seen, todo = set(), [r]
        while todo:
            q = todo.pop()
            if q not in seen and q in up:
                seen.add(q)
                todo += kids.get(q, [])
        return seen
    rules = {r: {e for q in reach(r) for e in cq[q].get("excl") or []} for r in roots}
    areas = {r: reach(r) for r in roots}
    for i, a in enumerate(roots):
        for b in roots[i + 1:]:
            # (at about the same level: a choice later on, the warlock's two orbs at 40, isn't a way into the chain at 35)
            if (cq[a]["cls"] == cq[b]["cls"] and abs(lvl(a) - lvl(b)) <= 1
                    and (rules[a] & areas[b] or rules[b] & areas[a])):
                join(a, b)
    alt = {}
    for q in keep:
        alt.setdefault(find(q), []).append(q)
    unit = {q: tuple(sorted(alt[find(q)])) for q in keep}
    # chains: the quests linked by prerequisites, next in chain and the same quest from several givers
    comp = {q: q for q in keep}

    def cfind(q):
        while comp[q] != q:
            comp[q] = comp[comp[q]]
            q = comp[q]
        return q
    for q in keep:
        for p in pre(q) + soft(q) + list(unit[q]):
            if p in comp:
                comp[cfind(p)] = cfind(q)
    chains = {}
    for q in keep:
        chains.setdefault(cfind(q), []).append(q)
    legs = []
    for members in chains.values():
        # chain order: a step once what comes before it is placed (the lowest level first)
        units = sorted({unit[q] for q in members}, key=lambda u: (min(lvl(q) for q in u), min(u)))
        need = {u: {unit[p] for q in u for p in pre(q) + soft(q) if p in unit} - {u} for u in units}
        order, placed = [], set()
        while len(order) < len(units):
            u = next((u for u in units if u not in placed and need[u] <= placed), None)
            if u is None:   # a loop in the data: the rest by level
                u = next(u for u in units if u not in placed)
            order.append(u)
            placed.add(u)
        steps, zone = [], None
        for u in order:
            ids = "|".join(str(q) for q in u)
            gs = [g for g in (_who(cq[q].get("start") or {}, npcs, objects) for q in u) if g is not None]
            if zone is None and gs and gs[0].get("spawns"):
                zone = next(iter(gs[0]["spawns"]))
            if gs:   # (a quest that starts from an item: no accept step, it's in your log once it drops)
                steps.append(f"a{ids}")
            if any(any((cq[q].get("obj") or {}).values()) for q in u):
                steps.append(f"c{ids}")
            steps.append(f"t{ids}")
        if steps:
            legs.append({"zone": zone or 0, "cls": cq[order[0][0]]["cls"], "steps": steps,
                         "lvl": min(lvl(q) for q in members),
                         # (any of its quests limited to races in the data: those say whose it is, not its zone)
                         "raced": any((cq[q].get("races") or 0) > 0 for q in members)})
    legs.sort(key=lambda g: (g["lvl"], g["cls"]))
    return legs


CITIES = {"Orgrimmar", "Thunder Bluff", "Undercity", "Stormwind City", "Ironforge", "Darnassus"}


def estimate_xp(quests: dict) -> int:
    """Sets "xpe" on each quest the data gives no XP for: the middle XP of the quests of its level that have one (2026-11-23,
    the left-out quests: ~1,000 a side had none, most of them Forever's own, and the route only plans quests with XP, so
    Stop the Screeching, The People's Militia and the like were never in it). For planning the route only: Quests.lua
    keeps the data's own (none). Placeholders stay out: no level, or a name starting "DND". Returns how many it set."""
    by_level: dict = {}
    for x in quests.values():
        if (x.get("xp") or 0) > 0 and (x.get("lvl") or 0) > 0:
            by_level.setdefault(x["lvl"], []).append(x["xp"])
    mid = {lv: sorted(v)[len(v) // 2] for lv, v in by_level.items()}
    n = 0
    for x in quests.values():
        lv = x.get("lvl") or 0
        if (x.get("xp") or 0) > 0 or lv <= 0 or str(x.get("name") or "").startswith("DND"):
            continue
        near = next((mid[l] for d in range(0, 4) for l in (lv - d, lv + d) if l in mid), None)
        if near:
            x["xpe"] = near
            n += 1
    return n


def plan_minutes(db: dict) -> None:
    """Each quest's planning figures, as build_steps sets them before the journey: "xpe" (estimate_xp), "kxp" (its kills'
    XP), "est" (quest_minutes) and "mins" (yours where Goldfang learned it, own_minutes). Alone for a route kept as it was
    while the new one is judged (wowgold.routeguard): Quests.lua's minutes go by the data of now either way"""
    npcs, objects, items, drops = (db.get(k) or {} for k in ("npcs", "objects", "items", "drops"))
    learned = db.get("learned") or {}
    estimate_xp(db.get("quests") or {})   # (quests the data gives no XP for: planned with their level's usual XP)
    for q, x in (db.get("quests") or {}).items():
        x["kxp"] = kill_xp(x, items, drops)   # (leg_map_steps: where you are by then)
        x["est"] = quest_minutes(x, npcs, objects, items, drops)
        x["mins"] = own_minutes(x["est"], learned.get(q))

# the levelling route's other ways, each as the route would be filed, when the route guard asks ({} before build_steps:
# {faction: [{"h", "pick", "trim", "tail", "steps"}]}, journey.ALTS); None, the default: none kept
ROUTE_ALTS = None


def build_steps(db: dict, factions=("H",), paths=PATHS) -> dict[str, str]:
    """{"H": "a7 c7 t7 ...", "H.all": ..., "H.money": ..., "A": ...}: the guide for each faction and route (PATHS, and
    with the levelling route the quests after 60 for Mount money: ROUTE_KEYS), from
    the quest database (wowgold.questdb.build). Sets each quest's "mins" on the way, for planning: the estimate
    (quest_minutes), or what Goldfang learned of it where db["learned"] (learned_quests) has it: your own time, a stall
    (own_minutes); and "est", the estimate alone, which is what Quests.lua carries (2026-11-22 review: Quests.lua had
    yours, and the game put yours on again, ns.QuestMinutes, held to the range twice)."""
    from .questdb import _walk, route_legs
    zones = db.get("zones") or {}
    npcs = db.get("npcs") or {}
    objects, items, drops = db.get("objects") or {}, db.get("items") or {}, db.get("drops") or {}
    zone_id = {name: z for z, name in zones.items()}
    # (the zones' measured sizes, db's own: every walk, the camps' detours and the builder's measure go by them.
    # 2026-12-07: they were set only by questdb.build, so a build in a process of its own, the route guard's
    # (python -m wowgold.routeguard) and tools/route_time.py's, planned with Classic's sizes and Forever's zones at
    # DEFAULT_YARDS, and came out another route than tools/route_check.py's on the same data: the Orc 140.3 h to 60
    # against 145.7)
    if db.get("zones") or db.get("yards"):
        set_zones(db)
    plan_minutes(db)
    # the route: one journey, the completionist's, with the levelling route as the same journey with fewer stops
    # (wowgold.journey, 2026-11-23: the owner chose "Yes, rebuild" after the legs and rounds sent Durotar's walk out and
    # back from Razor Hill a dozen times and the 30s across the sea and back by turns)
    from . import journey as JY
    out = {}
    # each side's journeys, its solo route's too, built side by side where it pays (journey.builds; 2026-12-07)
    tasks = [(f, tuple(paths), False) for f in factions]
    if "levelling" in paths:
        tasks += [(f, ("levelling",), True) for f in factions]
    built = dict(zip(tasks, JY.builds(db, tasks, ROUTE_ALTS is not None)))
    for f in factions:
        everything = guide_quests(db, f)
        classes = []
        for leg in class_legs(everything, npcs, objects, items, zones):
            # (a class leg in a race's starting zone is that race's: Forever's Skyborne class quests on Zephras Isle have
            # no race in the data, and a Tauren warrior's Class quests listed The Warrior's Path there; 2026-12-15)
            race = not leg.get("raced") and STARTERS.get(f, {}).get(zones.get(leg["zone"]) or "")
            classes += [f"z{leg['zone']}"] + ([f"r{race}"] if race else []) + [f"k{leg['cls']}"] + leg["steps"]
        routes, ways = built[(f, tuple(paths), False)]
        out_q = {q for q, x in (db.get("quests") or {}).items() if NOT_LEVELLING.match(str(x.get("name") or ""))}
        roams = out_q | roaming_quests(db)   # (the full route keeps those)
        routes = {k: drop_quests(" ".join(v), out_q if k == "all" else roams).split() for k, v in routes.items()}
        out_q = roams
        if ROUTE_ALTS is not None and ways:   # (each way filed as the levelling route is: below)
            ROUTE_ALTS[f] = [dict(w, steps=" ".join(drop_quests(" ".join(w["steps"]), out_q).split() + classes))
                             for w in ways]
        for path in paths:
            steps = list(routes.get(path) or []) + classes
            if steps:
                out[f + ROUTE_KEYS[path]] = " ".join(steps)
        if routes.get("money"):   # (no class quests: the levelling route has them)
            out[f + ROUTE_KEYS["money"]] = " ".join(routes["money"])
        # the levelling route planned without group and elite quests, for Group quests off (wowgold.journey's no_group;
        # Guide.lua takes it then). Only where it differs from the levelling route
        if "levelling" in paths and out.get(f):
            solo, sways = built[(f, ("levelling",), True)]
            solo = drop_quests(" ".join(solo.get("levelling") or []), out_q).split()
            if ROUTE_ALTS is not None and sways:   # (the solo route's ways, filed as it is: the guard plays them too)
                ROUTE_ALTS[f + ROUTE_KEYS["solo"]] = [
                    dict(w, steps=" ".join(drop_quests(" ".join(w["steps"]), out_q).split() + classes)) for w in sways]
            if solo:
                solo = " ".join(solo + classes)
                if solo != out[f]:
                    out[f + ROUTE_KEYS["solo"]] = solo
    # (a route's pruning can take what gave a later quest its standing: that one goes too. 2026-12-28, Barkskin Beginnings)
    from .standings import out_of_reach
    qs = db.get("quests") or {}
    reach = lambda k, v: drop_quests(v, out_of_reach(v, k, qs))
    for ways in (ROUTE_ALTS or {}).items():
        for w in ways[1]:
            w["steps"] = reach(ways[0], w["steps"])
    return {k: reach(k, v) for k, v in out.items()}
