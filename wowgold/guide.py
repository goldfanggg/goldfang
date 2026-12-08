"""Goldfang's levelling guide (release plan section 8b, the owner's choice on 2026-11-16: an auto-built guide with an
on-screen arrow, before the public release). Built from Goldfang's own route (wowgold.questdb.route_order: zones by
gold per level, quests in walking order) and its quest database (givers, objectives, turn-ins, where they stand).

The guide is a list of steps per faction, each "a<quest>" (accept), "c<quest>" (do its objectives) or "t<quest>" (hand
it in), each leg starting with "z<map>" (where it is: the game weighs zones by what's left in them), a starting zone's
legs then "r<races>" (only those races get them), a class quest chain's "k<class bits>" (class_legs). Per leg of the route (one zone, one level band) it goes hub by hub in
loops (leg_map_steps): accept what the hub's givers offer, do those quests' objectives nearest first, come back and hand
them in, and pick up a follow-up as soon as the quest before it is handed in. The game (Guide.lua) works out where you are in it from your quest log, so the order only has to be sensible,
not followed exactly: anything done, too low or not for you is skipped.
"""
from __future__ import annotations

import os
import re

HUB_DIST = 4.0      # map percent: givers this close together are one hub
# each faction's capitals and starting zones: a quest whose giver stands only in the other side's is never yours
# (2026-11-16 in game: a Tauren was sent to Darnassus for an Alliance quest the data didn't mark with a faction)
HOME = {"H": {"Durotar", "Mulgore", "Tirisfal Glades", "Orgrimmar", "Thunder Bluff", "Undercity"},
        "A": {"Elwynn Forest", "Dun Morogh", "Teldrassil", "Stormwind City", "Ironforge", "Darnassus"}}
GREY_GAP = 6        # (the game skips a quest once it is grey: QuestDB.lua ns.GreyLevel, the game's steps)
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
CROSS_LEGS = 12
# objectives this many levels or more over where you are by then wait for the end of the leg (2026-11-23, the owner:
# "yes do all 4", from the review of how good guides handle hard quests: a target 2+ levels over you is deferred to
# the end of the zone, when you've levelled into it)
HARD_OVER = 2
# a timed quest (2026-11-23, the owner: "yes do the timed quests too"): only when its estimated minutes fit within
# TIMER_SHARE of its time limit (as good guides do), never taken early for later, and done as soon as it's taken; an
# escort ("escort", questdb) likewise never taken early, and done at once
TIMER_SHARE = 0.6
TIMER_OTHER_MAP = 8.0   # minutes: a timed quest's hand-in in another zone (a flight or a long run), roughly
# ...and no more than CROSS_LEVELS over the leg it's picked up in (2026-11-23, the owner asked for a review of how good
# guides handle this: they carry a quest to a hand-in about 3 zones or 6 levels on, and leave the rest)
CROSS_LEVELS = 6
# a giver up to PASS_DIST from where you do a step's objectives, whose quest is done at the same spot (within
# MERGE_DIST), is talked to first (2026-11-23 in game: Hana'zua stands among the scorpids; Sarkoth came much later)
PASS_DIST = 8.0
LOG_CAP = 36        # quests open at once: Forever's log holds 40 (2026-11-23, the owner: "In wow forever you can hold 40
                    # quests at a time"; it was 16 of Classic's 20), room left for ones you pick up yourself
# a quest given at a camp you're at, done in another zone (2026-11-23, the owner: "cross zone quests can be picked up, if
# they're worth it for the guide type ... just make sure to wrap them into an optimal path"): taken there, done when the
# route reaches that zone, within CROSS_LEGS legs and if it fits that leg's levels
MERGE_DIST, MERGE_MAX = 4.0, 4   # objectives this close together (map percent) are one step, up to this many quests
# (2026-11-17, the whole route assessed: "if there's a questgiver in an area where we're questing, do we pick that up?")
# a quest whose giver stands at a camp or in the field a leg already goes to joins the leg when its objectives are
# within ABSORB_DIST of where the leg goes, or it pays at least the leg's gold per XP (worth the detour); from
# LEVEL_BELOW under the leg's lowest quest to LEVEL_OVER over its highest
ABSORB_DIST = 10.0
LEVEL_BELOW, LEVEL_OVER = 5, 3   # (a quest 5 under you still gives full XP)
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
STARTER_BANDS = ((0, 5), (6, 9), (10, STARTER_MAX))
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


def leg_steps(qids: list, zone: int, quests: dict, npcs: dict, objects: dict, items: dict) -> list:
    """One leg's steps, hub by hub (see the module docstring). qids: the leg's quests in walking order."""
    return leg_map_steps(qids, zone, quests, npcs, objects, items)[1]


class _Traced(list):
    """A leg's steps that call back on each one (leg_map_steps' trace: wowgold.routeaudit's why)."""
    def __init__(self, hook):
        super().__init__()
        self.hook = hook

    def append(self, x):
        super().append(x)
        self.hook(x)


def leg_map_steps(qids: list, zone: int, quests: dict, npcs: dict, objects: dict, items: dict, start=None,
                  trace: list | None = None, state: dict | None = None) -> tuple:
    """(the map the leg is on, its steps). The loop a guide goes round (2026-11-17 audit against the built route): at a
    hub, accept what its givers offer (at most LOG_CAP open), hand straight back what ends right there with nothing to do
    (a breadcrumb to the next NPC), do the objectives nearest first, come back and hand in nearest first, pick up the
    follow-ups, round again until the hub has nothing left; then the next hub. Hand-ins on another map (a delivery to a
    capital) wait for the end of the leg, as do quests from givers on another map; a quest that starts from an item has
    no accept step (you can't walk to it: it drops), only its objectives and hand-in, which the game shows once it's in
    your log.

    state (2026-11-23, the owner: "I dont think each area needs to be fully segregated, but the flow of the quests needs
    to be optimal for what we're trying to achieve in the area"): one leg on to the next on the same map. In: "carry",
    quests done and still to hand in (handed in as the walk passes their NPC, within HUB_DIST), "pos" (where the last
    leg ended: the walk starts there), "earned" (your XP so far); with "defer", the hand-ins out of this leg's area are
    left in "carry" for the next leg instead of a trip at its end. Out: "carry", "pos", "earned"."""
    leg = [q for q in qids if q in quests]
    leg += [q for q in (state or {}).get("left") or [] if q in quests and q not in leg]   # (left by the last leg)
    # (state) "pickups": quests to take here and do in a later leg (another zone); "held": ones taken earlier, done here
    pickups = [q for q in (state or {}).get("pickups") or [] if q in quests and q not in leg]
    held = {q for q in (state or {}).get("held") or [] if q in quests}
    leg += pickups + [q for q in held if q not in leg]
    in_leg = set(leg)
    # the map the leg is on: quests are filed under their sub-zone (Northshire Valley), spawns under the zone's map
    # (Elwynn Forest), so it's the map most of the leg's givers stand on
    from collections import Counter
    maps = Counter()
    for q in leg:
        w = _who(quests[q].get("start") or {}, npcs, objects)
        for z in (w or {}).get("spawns") or {}:
            maps[z] += 1
    zone = maps.most_common(1)[0][0] if maps else zone

    def here(thing, near=None):   # its spawn on this map (nearest to `near`), or None if it isn't on it
        pts = ((thing or {}).get("spawns") or {}).get(zone)
        if not pts:
            return None
        return tuple(pts[0]) if near is None else tuple(min(pts, key=lambda p: (p[0] - near[0]) ** 2 + (p[1] - near[1]) ** 2))

    starter = {q: _who(quests[q].get("start") or {}, npcs, objects) for q in leg}
    giver = {q: here(starter[q]) for q in leg}
    finisher = {q: _who(quests[q].get("finish") or {}, npcs, objects) for q in leg}
    has_obj = {q: _objective_pos(quests[q], zone, (50.0, 50.0), npcs, objects, items) is not None for q in leg}
    from_item = {q for q in leg if starter[q] is None}
    local = [q for q in leg if giver[q] is not None]   # givers on this map: the hubs; the rest at the end
    # hubs: givers close together, in the walking order of their first quest
    hubs: list[list] = []
    for q in local:
        for h in hubs:
            if _dist(giver[q], giver[h[0]]) <= HUB_DIST:
                h.append(q)
                break
        else:
            hubs.append([q])
    steps, accepted, objdone, handed = [], set(), set(), set()
    if trace is not None:   # (a debugging aid: why a quest whose giver is beside a step wasn't taken there)
        def _note(step):
            for q in local:
                if q not in accepted and pos is not None and _dist(giver[q], pos) <= HUB_DIST:
                    trace.append((step, q, ready(q), ready(q, soft=False), fits(q), room(), est, lvl(q)))
        steps = _Traced(_note)
    home = None             # the hub this round started from: the walk's loop ends back there
    open_, later = [], []   # accepted and not handed in; done, handed in on another map at the end of the leg
    holding = []            # picked up here for a later leg (pickups)
    hard = []               # objectives over you, left for the end of the leg (HARD_OVER)
    for q in leg:
        if q in held:       # taken in an earlier leg: no accept step, its objectives and hand-in here
            accepted.add(q)
            open_.append(q)
    pos = (state or {}).get("pos")
    carrying = []           # done in an earlier leg, handed in as you pass (state)
    for q in (state or {}).get("carry") or []:
        if q in quests and q not in in_leg:
            finisher[q] = _who(quests[q].get("finish") or {}, npcs, objects)
            has_obj[q] = False
            accepted.add(q)
            carrying.append(q)
    # about where you are by now (the level of what you've handed in): a quest more than LEVEL_AHEAD over that waits for
    # a later round (2026-11-17: Mulgore sent you into Sharptusk's level 5 cave as the second thing you do at level 1)
    lvl = lambda q: quests[q].get("lvl") or 0
    # (start: the level the route has you arriving at, else the leg's lowest quest; then the XP you've earned: KILL_SHARE)
    est = max(min((lvl(q) for q in leg), default=0), int(start or 0))
    from .advisor import XP_TO_NEXT
    earned = sum(XP_TO_NEXT.get(lv, 0) for lv in range(1, max(est, 1)))
    # (a quest taken here for later: once the game lets you take it)
    fits = lambda q: lvl(q) <= est + LEVEL_AHEAD or (q in pickups and (quests[q].get("req") or 0) <= est)

    level_of = level_of_xp
    if state and state.get("earned"):
        earned = max(earned, state["earned"])
        est = max(est, level_of(earned))

    def away(p):   # out of the leg's area (AWAY_DIST; a capital is one area)
        return (p is not None and bool(local) and zone not in CITY_ZONES
                and all(_dist(p, giver[g]) > AWAY_DIST for g in local))

    # the quest before it in its chain ("next" in the data, 76 quests with no prerequisite listed: A Humble Task's second
    # part was offered beside the first), handed in first while it's in this leg; the end of the leg doesn't wait for it
    # (some are breadcrumbs you don't need)
    before = {}
    for p in leg:
        n = quests[p].get("next")
        if n in in_leg and n != p:
            before.setdefault(n, []).append(p)

    scope = in_leg | set(carrying)   # (a quest carried from the last leg is still to hand in: wait for it too)

    def ready(q, soft=True):   # its prerequisites in this leg are handed in (earlier legs': the game's to check)
        pre = [p for p in (quests[q].get("pre") or []) if p in scope]
        any_ = [p for p in (quests[q].get("pre1") or []) if p in scope]
        return (all(p in handed for p in pre) and (not any_ or any(p in handed for p in any_))
                and (not soft or all(p in handed for p in before.get(q, []))))

    def accept(q):
        accepted.add(q)
        if q in pickups:    # for a later leg: in your log, nothing to do here
            holding.append(q)
        else:
            open_.append(q)
        if q not in from_item:
            steps.append(f"{'p' if q in pickups else 'a'}{q}")   # (p: taken here for later, Guide.lua says where)

    def room():   # (the hand-ins waiting for the end of the leg, those carried, and those held for later are too)
        return (len(open_) + len(later) + len(carrying) + len(holding) + len(hard)
                + int((state or {}).get("holding") or 0) < LOG_CAP)

    def hand_in_carried(q):
        nonlocal pos, est, earned
        earned += (quests[q].get("xp") or quests[q].get("xpe") or 0) + (quests[q].get("kxp") or 0)
        est = max(est, lvl(q), level_of(earned))
        handed.add(q)
        carrying.remove(q)
        pos = here(finisher[q], pos) or pos
        steps.append(f"t{q}")

    def hand_in(q):
        nonlocal pos, est, earned
        earned += (quests[q].get("xp") or quests[q].get("xpe") or 0) + (quests[q].get("kxp") or 0)
        est = max(est, lvl(q), level_of(earned))
        handed.add(q)
        open_.remove(q)
        pos = here(finisher[q], pos) or pos
        steps.append(f"t{q}")   # (last: a trace sees the hand-in done, from where it's done)

    def pick_up_here():   # what's now ready from givers right here, up to the cap
        for q in local:
            if q not in accepted and ready(q) and fits(q) and room() and _dist(giver[q], pos) <= HUB_DIST:
                accept(q)

    def settle():   # hand back at once what ends right here with nothing left to do, and pick up what that unlocks
        while True:
            c = next((q for q in carrying if _dist(here(finisher[q], pos), pos) <= HUB_DIST), None)
            if c is not None:   # one carried from an earlier leg, its NPC here
                hand_in_carried(c)
                pick_up_here()
                continue
            q = next((q for q in open_ if (q in objdone or not has_obj[q])
                      and _dist(here(finisher[q], pos), pos) <= HUB_DIST), None)
            if q is None:
                return
            hand_in(q)
            pick_up_here()

    while True:   # rounds of the hubs: what's for your level each time round, then back for what's grown into it
        progressed = False
        for hub in hubs:
            while True:
                fresh = [q for q in hub if q not in accepted and ready(q) and fits(q)]
                if not fresh:
                    break
                pos = home = giver[fresh[0]]   # (home: where this round's hand-ins mostly are)
                if not room():   # the log is full of hand-ins elsewhere: that trip now
                    for q in later:
                        steps.append(f"t{q}")
                        handed.add(q)
                    later.clear()
                took = False
                for q in fresh:
                    if room():
                        accept(q)
                        took = True
                if not took and not open_:   # the log's full of quests carried for later: nothing more here now
                    break
                progressed = True
                # (2026-11-23 audit: a giver a few yards off, grouped into the next hub, was a trip back of its own)
                pick_up_here()
                settle()
                while open_:
                    # one walk, nearest first: the objectives still to do, and the hand-ins of what's done (a talk-to
                    # quest is handed in as you pass its NPC, not after the whole loop)
                    spots = {q: _objective_pos(quests[q], zone, pos, npcs, objects, items) for q in open_ if q not in objdone}
                    objdone.update(q for q, p in spots.items() if p is None)   # nothing to do on this map but hand in
                    for q in [q for q in open_ if q in objdone and away(here(finisher[q], pos))]:
                        later.append(q)   # handed in out of the area: at the end of the leg
                        open_.remove(q)
                    ends = {q: here(finisher[q], pos) for q in open_ if q in objdone}
                    cands = [(_dist(p, pos), "c", q, p) for q, p in spots.items() if p] + \
                            [(_dist(p, pos), "t", q, p) for q, p in ends.items() if p]
                    if cands:   # (a carried hand-in on the way: its NPC nearer than the next thing to do)
                        cands += [(_dist(p, pos), "t", q, p) for q in carrying for p in [here(finisher[q], pos)]
                                  if p and _dist(p, pos) <= min(c[0] for c in cands)]
                    if not cands:   # all that's left is handed in on another map: at the end of the leg
                        later.extend(open_)
                        open_.clear()
                        break
                    # (objectives HARD_OVER over you: once nothing else is left here, else at the end of the leg)
                    easy = [c for c in cands if not (c[1] == "c" and lvl(c[2]) >= est + HARD_OVER
                                                     and not (quests[c[2]].get("timer") or quests[c[2]].get("escort")))]
                    timed = [c for c in easy if quests[c[2]].get("timer") or quests[c[2]].get("escort")]
                    if timed:   # (a timed quest's objectives and hand-in before anything else: the clock's running)
                        easy = timed
                    if not easy:
                        for _, _, r, _ in cands:
                            open_.remove(r)
                            hard.append(r)
                        continue
                    # the first stop of the shortest loop through what's left and back to the hub (_tour_first)
                    _, k, q, p = _tour_first(easy, pos, home)
                    if k == "c":
                        # a giver standing where you're about to do this (Hana'zua among the scorpids, 2026-11-23): take
                        # what fits from them first, so it's done in the same step. Fits by the level you'll be by the
                        # end of it: the kills of what's open here
                        then = max(est, level_of(earned + sum(quests[o].get("kxp") or 0 for o, op in spots.items()
                                                              if op and _dist(op, p) <= MERGE_DIST)))
                        for r in local:
                            if (r in accepted or not (ready(r) and lvl(r) <= then + LEVEL_AHEAD and room())
                                    or _dist(giver[r], p) > PASS_DIST):
                                continue
                            o = _objective_pos(quests[r], zone, p, npcs, objects, items)
                            if _dist(giver[r], p) <= HUB_DIST or (o is not None and _dist(o, p) <= MERGE_DIST):
                                accept(r)
                                spots[r] = _objective_pos(quests[r], zone, p, npcs, objects, items)
                                if spots[r] is None:
                                    objdone.add(r)
                        # objectives in the same spot are one step, as a guide has it ("kill the scouts and collect
                        # their notes"): every other open quest with something to do within MERGE_DIST of here
                        near = sorted((_dist(o, p), r) for r in spots if r != q and spots[r]
                                      for o in [_objective_pos(quests[r], zone, p, npcs, objects, items)]
                                      if _dist(o, p) <= MERGE_DIST)
                        group = [q] + [r for _, r in near][:MERGE_MAX - 1]
                        steps.append("c" + "+".join(str(r) for r in group))
                        objdone.update(group)
                        pos = p
                        continue
                    if q in carrying:
                        hand_in_carried(q)
                    else:
                        hand_in(q)
                    pick_up_here()   # its follow-ups (and anything else now unlocked) from givers right here
                    settle()
        if not progressed:
            waiting = [q for q in local if q not in accepted and ready(q)]
            if not waiting or not room():   # (a full log: they wait for the end of the leg)
                break
            est = max(est, min(lvl(q) for q in waiting) - LEVEL_AHEAD)   # you've levelled into the next of them
    # the end of the leg: what's left in the area (quests whose prerequisite came late, givers on other maps, quests from
    # items), then the hand-ins out of the area nearest first, each followed by what it opens (2026-11-23 audit: they
    # went in a fixed order, and a quest a far hand-in opened waited for the end of all of them)
    objectives_nowhere = [q for q in leg if q in accepted and not has_obj[q] and q not in pickups
                          and any((quests[q].get("obj") or {}).values())]
    # the hard ones, by now nearer your level: nearest first, each done and handed in (or with those out of the area)
    while hard:
        q = min(hard, key=lambda r: _dist(_objective_pos(quests[r], zone, pos, npcs, objects, items), pos)
                if pos else 0)
        hard.remove(q)
        p = _objective_pos(quests[q], zone, pos, npcs, objects, items)
        steps.append(f"c{q}")
        objdone.add(q)
        pos = p or pos
        open_.append(q)
    # what's still open (a quest held from an earlier leg in a leg with no camps of its own, so no walk): its
    # objectives, then its hand-in here or with the others out of the area
    for q in list(open_):
        if q not in objdone and has_obj.get(q):
            steps.append(f"c{q}")
            objdone.add(q)
        if here(finisher[q], pos) and not away(here(finisher[q], pos)):
            hand_in(q)
        else:
            open_.remove(q)
            later.append(q)
    pending = list(later)
    later.clear()

    def hand_in_late(q):
        nonlocal pos, est, earned
        earned += (quests[q].get("xp") or quests[q].get("xpe") or 0) + (quests[q].get("kxp") or 0)
        est = max(est, lvl(q), level_of(earned))
        handed.add(q)
        pending.remove(q)
        pos = here(finisher[q], pos) or pos
        steps.append(f"t{q}")

    def leftovers():   # what's ready now, a quest at a time (accept, its objectives, hand it in)
        more = True
        while more:
            more = False
            for q in leg:
                if q not in accepted and ready(q, soft=False):
                    accept(q)
                    if q in pickups:
                        continue
                    if has_obj[q]:
                        steps.append(f"c{q}")
                    hand_in(q)
                    more = True
    leftovers()
    if state is not None and state.get("defer"):   # the next leg is on this map: they go on with you
        state["carry"] = pending + carrying
        # and what's still to take here (the next part of a chain whose hand-in went on): the next leg's
        state["left"] = [q for q in leg if q not in accepted]
    else:
        pending += carrying
        carrying.clear()
        while pending:   # the hand-ins out of the area, nearest first, and what each opens
            q = min(pending, key=lambda q: _dist(here(finisher[q], pos), pos) if here(finisher[q], pos) and pos else 10 ** 9)
            hand_in_late(q)
            leftovers()
        if state is not None:
            state["carry"] = []
    if state is not None:
        state["pos"], state["earned"] = pos, earned
        state["picked"] = list(holding)
    # objectives the walk had nowhere to do (another zone, a dungeon): their step at the end of the leg, so the guide
    # still says to do them (the hand-in waits in the game until they're done)
    for q in objectives_nowhere:
        if f"c{q}" not in steps:
            steps.append(f"c{q}")
    return zone, steps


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
YD_PER_MIN = 400.0                     # on foot, ~7 yards a second
MOUNT_LEVEL, MOUNT_YD_PER_MIN = 40, 640.0   # your first mount (Forever: at 40), 60% quicker
# how big each zone is, yards (width, height): the game's own sizes as Goldfang measures them (GoldfangDB.mapYards, the
# addon's ns.MapYards, read in by wowgold.ingest), else Classic's (2026-11-24, the owner: "fix hillsbrad too": every
# zone had been taken as 1,200 yards across, a quarter of Hillsbrad and an eighth of the Barrens, so a walk to the far
# end of a zone and back read as 3 minutes and the route kept them)
ZONE_YARDS = {
    "Alterac Mountains": (2800.0, 1866.7), "Arathi Highlands": (3600.0, 2400.0), "Badlands": (2487.5, 1658.3),
    "Blasted Lands": (3350.0, 2233.3), "Burning Steppes": (2929.2, 1952.1), "Deadwind Pass": (2500.0, 1666.6),
    "Dun Morogh": (4925.0, 3283.3), "Duskwood": (2700.0, 1800.0), "Eastern Plaguelands": (4031.3, 2687.5),
    "Elwynn Forest": (3470.8, 2314.6), "Hillsbrad Foothills": (4850.0, 3233.3), "Loch Modan": (2758.3, 1839.6),
    "Redridge Mountains": (2170.8, 1447.9), "Searing Gorge": (2231.3, 1487.5), "Silverpine Forest": (4200.0, 2800.0),
    "Stranglethorn Vale": (6381.3, 4254.2), "Swamp of Sorrows": (2293.8, 1529.2), "The Hinterlands": (3850.0, 2566.7),
    "Tirisfal Glades": (4518.8, 3012.5), "Westfall": (3500.0, 2333.3), "Western Plaguelands": (4300.0, 2866.7),
    "Wetlands": (4135.4, 2756.3), "Stormwind City": (1737.5, 1158.3), "Ironforge": (790.6, 527.6),
    "Undercity": (959.4, 640.1),
    "Ashenvale": (5766.7, 3843.8), "Azshara": (5070.8, 3381.3), "Darkshore": (6550.0, 4366.7),
    "Desolace": (4495.8, 2997.9), "Durotar": (5287.5, 3525.0), "Dustwallow Marsh": (5250.0, 3500.0),
    "Felwood": (5750.0, 3833.3), "Feralas": (6950.0, 4633.3), "Moonglade": (2308.3, 1539.6), "Mulgore": (5450.0, 3633.3),
    "Orgrimmar": (1402.6, 935.4), "Silithus": (3483.3, 2322.9), "Stonetalon Mountains": (4883.3, 3256.3),
    "Tanaris": (6900.0, 4600.0), "Teldrassil": (5091.7, 3393.8), "The Barrens": (10133.3, 6756.3),
    "Thousand Needles": (4400.0, 2933.3), "Thunder Bluff": (1043.8, 695.8), "Un'Goro Crater": (3700.0, 2466.7),
    "Winterspring": (7100.0, 4733.3), "Darnassus": (1058.3, 705.7),
}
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
# (2026-11-21 review of the paths on the real data: Fast was only 5% quicker than Gold, as it kept every slow quest in a
# zone; always the best quest for your level would be twice as quick) the fast path leaves out a quest paying under
# FAST_KEEP of the usual XP per minute at its level (within FAST_BAND levels), unless a quest it keeps needs it first
FAST_KEEP, FAST_BAND = 0.7, 3   # (0.5: 74 h to 60; 0.7: 70 h; 0.9: 67 h but twice the quests taken too early)
# (same review) the completionist's legs: a zone's quests in chunks of COMPLETE_BAND levels (5-level slices hopped
# between zones 114 times), and nothing that needs level 60 or a raid (the guide ends at 60)
COMPLETE_BAND = 7
RAIDS = {"Molten Core", "Onyxia's Lair", "Blackwing Lair", "Zul'Gurub", "Ruins of Ahn'Qiraj", "Temple of Ahn'Qiraj",
         "Naxxramas"}


def kill_xp(x: dict, items: dict, drops: dict) -> int:
    """About the XP of the kills a quest's objectives take: each mob to kill, and for an item that drops, the kills its
    drop rate takes (UNKNOWN_DROP when the data has none); a kill at the quest's level is worth Classic's level * 5 + 45.
    An item from objects takes no kills."""
    obj, counts = x.get("obj") or {}, x.get("counts") or {}
    kills = sum(counts.get(n) or 8 for n in obj.get("n") or [])
    for i in obj.get("i") or []:
        need = counts.get(i) or 6
        rate = _drop_rate(i, items, drops)
        if rate:
            kills += need / max(rate, 0.05)
        elif not (items.get(i) or {}).get("o"):
            kills += need / UNKNOWN_DROP
    # (no more kills than fit in the quest's time, quest_minutes' cap: 2026-11-24, a few rare drops read as 173,600 XP)
    kills = min(kills, MAX_QUEST_MIN / KILL_MIN)
    return int(kills * ((x.get("lvl") or 1) * 5 + 45))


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
    obj, counts = x.get("obj") or {}, x.get("counts") or {}
    m = TALK_MIN
    for n in obj.get("n") or []:
        m += KILL_MIN * (counts.get(n) or 8)
    for o in obj.get("o") or []:
        m += OBJ_MIN * (counts.get(o) or 5)
    for i in obj.get("i") or []:
        need = counts.get(i) or 6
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


def legs_by_level(quests: dict, npcs: dict, objects: dict, band: int = COMPLETE_BAND) -> list:
    """The completionist's legs: every quest, by the map its giver stands on, each map's quests in chunks of `band`
    levels from the lowest, chunks in level order ([{zone, quests, start}]: refine_legs carries the chains)."""
    from .questdb import _walk
    by = {}
    for q, x in quests.items():
        g = _who(x.get("start") or {}, npcs, objects)
        sp = (g or {}).get("spawns") or {}
        m = next(iter(sp), None) or (x.get("zone") if isinstance(x.get("zone"), int) and x["zone"] > 0 else None)
        if m is not None:
            by.setdefault(int(m), []).append(q)
    chunks = []
    for m, qs in by.items():
        qs.sort(key=lambda q: quests[q].get("lvl") or 0)
        cur = []
        for q in qs + [None]:
            if q is None or (cur and (quests[q].get("lvl") or 0) > (quests[cur[0]].get("lvl") or 0) + band):
                lo = quests[cur[0]].get("lvl") or 1
                chunks.append((lo, -len(cur), m, cur))
                cur = []
            if q is not None:
                cur.append(q)
    return [{"zone": m, "quests": _walk(qs, m, quests, npcs), "start": max(1, lo)} for lo, _, m, qs in sorted(chunks)]


def fast_pool(quests: dict) -> dict:
    """The fast path's quests: the ones paying at least FAST_KEEP of the usual XP per minute at their level, and what
    they need first; each with the planner's "gold" set to its XP weighted by its XP a minute."""
    xp = lambda q: quests[q].get("gx") or quests[q].get("xp") or quests[q].get("xpe") or 0
    rate = {q: xp(q) / max(quests[q].get("mins") or 1, 0.5) for q in quests}
    by_lvl = {}
    for q in quests:
        by_lvl.setdefault(int(quests[q].get("lvl") or 0), []).append(rate[q])
    usual = {}
    for lv in by_lvl:
        near = sorted(r for l2 in range(lv - FAST_BAND, lv + FAST_BAND + 1) for r in by_lvl.get(l2, []))
        usual[lv] = near[len(near) // 2] if near else 0
    keep = {q for q in quests if rate[q] >= FAST_KEEP * usual[int(quests[q].get("lvl") or 0)]}
    before = {}
    for q, x in quests.items():
        n = x.get("next")
        if n in quests:
            before.setdefault(n, []).append(q)
    todo = list(keep)
    while todo:   # what a kept quest needs first comes too
        q = todo.pop()
        for p in (quests[q].get("pre") or []) + (quests[q].get("pre1") or [])[:1] + before.get(q, [])[:1]:
            if p in quests and p not in keep:
                keep.add(p)
                todo.append(p)
    return {q: dict(quests[q], gv=xp(q) ** 2 / max(quests[q].get("mins") or 1, 0.5)) for q in keep}


# dungeon guides (release plan 8c, 2026-11-17, the owner: "dungeon quest guides would be good too, I also think advice on
# when to run them optimally"): Classic's five-player dungeons, each with its quests for your side, the levels it's
# worth most at (the most XP from its quests you can take and that aren't grey), and the steps for a run: pick-ups,
# the dungeon, hand-ins
CLASSIC_DUNGEONS = (2437, 718, 1581, 209, 719, 717, 721, 491, 796, 722, 1337, 1176, 2100, 1477, 1584, 1583, 2557, 2057,
                    2017)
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
                         "lvl": min(lvl(q) for q in members)})
    legs.sort(key=lambda g: (g["lvl"], g["cls"]))
    return legs


def _leg_map(qids, quests: dict, npcs: dict, objects: dict, default):
    """The map a leg is on: quests are filed under their sub-zone (Northshire Valley), spawns under the zone's map
    (Elwynn Forest), so it's the map most of the leg's givers stand on."""
    from collections import Counter
    maps = Counter()
    for q in qids:
        w = _who(quests[q].get("start") or {}, npcs, objects)
        for z in (w or {}).get("spawns") or {}:
            maps[z] += 1
    return maps.most_common(1)[0][0] if maps else default


CITIES = {"Orgrimmar", "Thunder Bluff", "Undercity", "Stormwind City", "Ironforge", "Darnassus"}


def refine_legs(legs: list, quests: dict, npcs: dict, objects: dict, items: dict, path: str = "gold",
                zones: dict | None = None) -> list:
    """The route's legs ([{zone, quests}], in order) made into what a guide does in each place (2026-11-17, the owner:
    "if there's a questgiver in an area where we're questing, do we pick that up or would it be fully separate?", and
    chains that pay little at first and more later):
    - a quest whose giver stands at one of the leg's camps or where its objectives are, and fits its levels, joins it if
      it's on the way (objectives within ABSORB_DIST of where the leg goes, or none) or pays the leg's gold per XP; that
      takes it out of a later leg too (one visit, not two);
    - a chain goes on: a quest's follow-ups join its leg (their giver anywhere: a capital's next step for this zone)
      when they fit its levels and are on the way or pay, else the later leg on their giver's map that fits;
    - a quest whose prerequisite isn't in the route gets it, in the latest earlier leg on its giver's map that fits.
    Round until nothing changes; then each leg's quests in walking order."""
    from .questdb import _walk
    lvl = lambda q: quests[q].get("lvl") or 0
    gold = lambda q: quests[q].get("gv") or quests[q].get("money") or 0
    xp = lambda q: quests[q].get("gx") or quests[q].get("xp") or quests[q].get("xpe") or 0
    mins = lambda q: quests[q].get("mins") or quests[q].get("est") or 5.0
    L = []
    for g in legs:
        qs = [q for q in g["quests"] if q in quests]
        if qs:
            lv = [lvl(q) for q in qs]
            L.append({"map": _leg_map(qs, quests, npcs, objects, g["zone"]), "quests": qs, "lo": min(lv), "hi": max(lv),
                      "start": g.get("start"),
                      "rate": sum(gold(q) for q in qs) / max(sum(xp(q) for q in qs), 1),
                      "xpm": sum(xp(q) for q in qs) / max(sum(mins(q) for q in qs), 1)})
    where = {}
    for i, g in enumerate(L):
        for q in list(g["quests"]):
            if q in where:
                g["quests"].remove(q)   # a quest in two legs: its first place
            else:
                where[q] = i
    follow = {}
    for q, x in quests.items():
        for p in (x.get("pre") or []) + (x.get("pre1") or []):
            follow.setdefault(p, []).append(q)
    pts = lambda thing, m: [tuple(p) for p in ((thing or {}).get("spawns") or {}).get(m) or []]
    giver = lambda q, m: pts(_who(quests[q].get("start") or {}, npcs, objects), m)
    by_map = {}
    for q in quests:
        for m in ((_who(quests[q].get("start") or {}, npcs, objects) or {}).get("spawns") or {}):
            by_map.setdefault(m, []).append(q)

    def placed_by(p, i):
        return p in where and where[p] <= i

    def can_take(q, i):   # its prerequisites are in the route by leg i (ones the guide can't use: the game's to check)
        x = quests[q]
        pre = [p for p in x.get("pre") or [] if p in quests]
        pre1 = [p for p in x.get("pre1") or [] if p in quests]
        return all(placed_by(p, i) for p in pre) and (not pre1 or any(placed_by(p, i) for p in pre1))

    def fits(q, g):
        return g["lo"] - LEVEL_BELOW <= lvl(q) <= g["hi"] + LEVEL_OVER

    def done_on(q, m):   # is it done on map m: its objectives there, or (nothing to do) its hand-in there
        if any((quests[q].get("obj") or {}).values()):
            return _objective_pos(quests[q], m, (50.0, 50.0), npcs, objects, items) is not None
        fin = _who(quests[q].get("finish") or {}, npcs, objects)
        return bool(((fin or {}).get("spawns") or {}).get(m))

    def area(g):   # where the leg goes: its givers and its objectives
        out = []
        for q in g["quests"]:
            gp = giver(q, g["map"])
            if gp:
                out.append(gp[0])
            o = _objective_pos(quests[q], g["map"], gp[0] if gp else (50.0, 50.0), npcs, objects, items)
            if o:
                out.append(o)
        return out

    def on_the_way(q, g, places):
        if not any((quests[q].get("obj") or {}).values()):
            return True   # talk-to, delivery: nothing to go out for
        best = min((_dist(_objective_pos(quests[q], g["map"], a, npcs, objects, items), a) for a in places), default=1e9)
        if best <= ABSORB_DIST:
            return True
        return worth(q, g)

    def worth(q, g):   # worth the time for this path: pays what the leg does or levels you as fast (gold), levels you as
        # fast (fast), any (the completionist's) (2026-11-23, the left-out quests: a gold route still wants the XP, the
        # less grinding the better; its minutes include the walk out to it)
        if path == "all":
            return True
        fast = xp(q) > 0 and xp(q) / max(mins(q), 1) >= g["xpm"]
        if path == "fast":
            return fast
        return xp(q) > 0 and (gold(q) / xp(q) >= g["rate"] or fast)

    def move(q, i):
        j = where.get(q)
        if j is not None:
            L[j]["quests"].remove(q)
        L[i]["quests"].append(q)
        where[q] = i

    for _ in range(6):
        changed = False
        for i, g in enumerate(L):
            places = area(g)
            mine = list(g["quests"])
            # givers at its camps and in its fields
            for q in by_map.get(g["map"], []):
                if (where.get(q, 1e9) <= i or not can_take(q, i) or (quests[q].get("req") or 0) > g["hi"] + LEVEL_OVER
                        or min((_dist(p, a) for p in giver(q, g["map"]) for a in places), default=1e9) > HUB_DIST):
                    continue
                if done_on(q, g["map"]):
                    if fits(q, g) and on_the_way(q, g, places):
                        move(q, i)
                        changed = True
                    continue
                if q in where or (quests[q].get("timer") or quests[q].get("escort")):   # (a timed quest isn't taken for later)
                    continue
                # done in another zone: picked up here, done in the first later leg on its map that fits it (within
                # CROSS_LEGS) if it's worth it there; with none, from here as before (a trip at the end) if it's worth it
                k = next((k for k in range(i + 1, min(len(L), i + 1 + CROSS_LEGS))
                          if done_on(q, L[k]["map"]) and fits(q, L[k]) and L[k]["lo"] <= g["hi"] + CROSS_LEVELS), None)
                if k is not None:
                    # (a delivery, nothing to do but hand it in there: always)
                    if worth(q, L[k]) or not any((quests[q].get("obj") or {}).values()):
                        move(q, k)
                        L[k].setdefault("held", []).append(q)
                        g.setdefault("pickups", []).append(q)
                        changed = True
                elif fits(q, g) and on_the_way(q, g, places):
                    move(q, i)
                    changed = True
            # the chains its quests start
            for p in mine:
                for q in follow.get(p, []):
                    if where.get(q, 1e9) <= i or not can_take(q, i):
                        continue
                    if fits(q, g) and on_the_way(q, g, places):
                        # done elsewhere: picked up here, done in the next leg that goes there (else from here, as before)
                        k = None if done_on(q, g["map"]) or (quests[q].get("timer") or quests[q].get("escort")) else next(
                            (k for k in range(i + 1, min(len(L), i + 1 + CROSS_LEGS))
                             if done_on(q, L[k]["map"]) and fits(q, L[k]) and L[k]["lo"] <= g["hi"] + CROSS_LEVELS), None)
                        if k is not None and q in (L[k].get("held") or []):
                            continue   # (already: picked up here, done there)
                        if k is not None:
                            move(q, k)
                            L[k].setdefault("held", []).append(q)
                            g.setdefault("pickups", []).append(q)
                        else:
                            move(q, i)
                        changed = True
                    elif q not in where:   # later: the next leg on its giver's map that fits
                        k = next((k for k in range(i + 1, len(L)) if giver(q, L[k]["map"]) and fits(q, L[k])), None)
                        if k is not None:
                            move(q, k)
                            changed = True
        # prerequisites the route doesn't have
        for i, g in enumerate(L):
            for q in list(g["quests"]):
                x = quests[q]
                need = [p for p in x.get("pre") or [] if p in quests and not placed_by(p, i)]
                pre1 = [p for p in x.get("pre1") or [] if p in quests]
                if pre1 and not any(placed_by(p, i) for p in pre1):
                    need.append(pre1[0])
                for p in need:
                    k = next((k for k in range(i, -1, -1) if giver(p, L[k]["map"]) and fits(p, L[k]) and can_take(p, k)), None)
                    if k is not None and where.get(p, 1e9) > k:
                        move(p, k)
                        changed = True
        if not changed:
            break
    # a breadcrumb (nothing to do but hand it in) to another zone: carried to the next leg there (within CROSS_LEGS and
    # CROSS_LEVELS), else left out, unless a quest in the route needs it first (2026-11-23, the owner: "yes do all 4":
    # a breadcrumb only if its destination is on the route)
    needed = {p for g in L for q in g["quests"] for p in (quests[q].get("pre") or []) + (quests[q].get("pre1") or [])}
    zones_of = zones or {}
    for i, g in enumerate(L):
        for q in list(g["quests"]):
            if (any((quests[q].get("obj") or {}).values()) or done_on(q, g["map"]) or q in (g.get("held") or [])
                    or q in needed or (quests[q].get("timer") or quests[q].get("escort"))):   # (one a quest in the route needs first stays where it is: its chain with it)
                continue
            # (a breadcrumb costs only a log slot to carry: the next visit to its destination within 2 * CROSS_LEVELS;
            # one the route reaches only later than that, or a capital's you go to anyway to train: from here as before)
            later_visits = [k for k in range(i + 1, len(L)) if done_on(q, L[k]["map"])]
            k = next((k for k in later_visits if L[k]["lo"] <= g["hi"] + 2 * CROSS_LEVELS), None)
            fin = _who(quests[q].get("finish") or {}, npcs, objects)
            to_city = any(zones_of.get(m) in CITIES for m in ((fin or {}).get("spawns") or {}))
            if k is not None:
                move(q, k)
                L[k].setdefault("held", []).append(q)
                g.setdefault("pickups", []).append(q)
            elif not later_visits and not to_city:   # (the route never goes there: left out)
                g["quests"].remove(q)
                where.pop(q, None)
    # and the other way round: a quest in a leg whose giver isn't on its map (Terror of the Desert Skies: given in
    # Stranglethorn, done in the Badlands) is picked up in the latest earlier leg that goes past its giver
    for k, g in enumerate(L):
        for q in list(g["quests"]):
            if giver(q, g["map"]) or q in (g.get("held") or []) or (quests[q].get("timer") or quests[q].get("escort")):
                continue
            for i in range(k - 1, max(-1, k - 1 - CROSS_LEGS), -1):
                h = L[i]
                if g["lo"] > h["hi"] + CROSS_LEVELS:
                    break
                if (giver(q, h["map"]) and can_take(q, i) and (quests[q].get("req") or 0) <= h["hi"] + LEVEL_OVER
                        and min((_dist(p, a) for p in giver(q, h["map"]) for a in area(h)), default=1e9) <= HUB_DIST):
                    h.setdefault("pickups", []).append(q)
                    g.setdefault("held", []).append(q)
                    break
    for g in L:   # (a quest moved on again since: picked up and held where it is now)
        g["held"] = [q for q in dict.fromkeys(g.get("held") or []) if q in g["quests"]]
    held_at = {q for g in L for q in g["held"]}
    for g in L:
        g["pickups"] = [q for q in dict.fromkeys(g.get("pickups") or []) if q in held_at and q not in g["quests"]]
    return [{"zone": g["map"], "quests": _walk(g["quests"], g["map"], quests, npcs), "start": g.get("start"),
             "pickups": g.get("pickups") or [], "held": g.get("held") or []}
            for g in L if g["quests"] or g.get("pickups")]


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


def level_of_xp(xp: float) -> int:
    """The level a character is at with this much XP from level 1 (advisor.XP_TO_NEXT)."""
    from .advisor import XP_TO_NEXT
    lv = 1
    while lv < 60 and xp >= XP_TO_NEXT.get(lv, 10 ** 9):
        xp -= XP_TO_NEXT[lv]
        lv += 1
    return lv


def _starter_bands(qs: list, zone, quests: dict, npcs: dict, objects: dict) -> list[list]:
    """A starting zone's quests in STARTER_BANDS by level, except that a quest you can take by the end of a band, whose
    giver stands at one of that band's camps (within HUB_DIST), goes with it (2026-11-23 in game: The Adventurer, level
    6 from level 4, has its journal beside the Den, but went with Razor Hill's quests and was never picked up there)."""
    lvl = lambda q: quests[q].get("lvl") or 0
    bands = [[q for q in qs if lo <= lvl(q) <= hi] for lo, hi in STARTER_BANDS]

    def spot(q):
        pts = ((_who(quests[q].get("start") or {}, npcs, objects) or {}).get("spawns") or {}).get(zone)
        return tuple(pts[0]) if pts else None
    for i in range(1, len(bands)):
        hi = STARTER_BANDS[i - 1][1]
        camps = [p for p in (spot(q) for q in bands[i - 1]) if p]
        move = [q for q in bands[i] if (quests[q].get("req") or 0) <= hi and spot(q)
                and any(_dist(spot(q), c) <= HUB_DIST for c in camps)]
        for q in move:
            bands[i].remove(q)
            bands[i - 1].append(q)
    return bands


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
            classes += [f"z{leg['zone']}", f"k{leg['cls']}"] + leg["steps"]
        routes, ways = built[(f, tuple(paths), False)]
        out_q = {q for q, x in (db.get("quests") or {}).items() if NOT_LEVELLING.match(str(x.get("name") or ""))}
        routes = {k: drop_quests(" ".join(v), out_q).split() for k, v in routes.items()}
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
    return out
