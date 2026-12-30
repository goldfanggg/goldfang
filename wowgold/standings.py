"""The standing with a faction a quest asks for, in the routes (2026-12-28: every route had the quests of both centaur
clans in Desolace, whose every quest takes five times as much off the other, and the play-through counted all their XP).
From the game's own quest file (wowgold.standings_data, tools/forever_quests.py standings).

A route does a faction's quests in the order their standing opens: a quest that asks for more than you'd have by then
costs the kills that are missing (its own objective, spread over the mobs whose deaths count), and one that would take
more than MOST_KILLS isn't on it. Of two factions whose quests undo each other (feuds) a route keeps one (SIDES)."""
from __future__ import annotations

import math
import os

try:
    from .standings_data import GIVES, KILLS, NEEDS, START
except ImportError:   # (none read: as before)
    GIVES, KILLS, NEEDS, START = {}, {}, {}, {}

MOST_KILLS = 200    # kills a route goes for a standing, at most (an hour or two, and they pay a kill's XP)
MOST_MOBS = 6       # kinds of mob they're spread over: the ones with the most places
# the faction each route keeps of the two that undo each other, by route (journey's and guide.build_steps' names); each
# chosen by the play-through (tools/playthrough.py). GF_FEUD_SIDE, "H=92,H.solo=93": an experiment's
# (2026-12-28, today's routes with either clan's quests after its "Buying Friendship", every race to 60, 280 runs: the
# Gelkis' about as long as none at all, the Magram's 3 to 6 h quicker on three routes of four; the Horde's with group
# quests on is even with their first two, 1.7 h slower with all of them)
SIDES = {"H": 93, "H.solo": 93, "A": 93, "A.solo": 93}


def feuds() -> set[frozenset]:
    """{the two factions of each feud}: a quest that gives one takes at least as much off the other"""
    out = set()
    for v in GIVES.values():
        for f, a in v:
            out |= {frozenset((f, g)) for g, b in v if a > 0 and b <= -a and g in START}
    return out


def faction_of(q: int) -> int | None:
    """the faction of a feud a quest is for: the one it gives, or asks for"""
    sides = {f for x in feuds_cached() for f in x}
    for f, a in GIVES.get(q) or []:
        if a > 0 and f in sides:
            return f
    return next((f for f, _ in NEEDS.get(q) or [] if f in sides), None)


_FEUDS: list = []


def feuds_cached() -> set[frozenset]:
    if not _FEUDS:
        _FEUDS.append(feuds())
    return _FEUDS[0]


def side(route: str) -> int | None:
    """the faction a route ("H", "H.solo", "H.all" as "H"...) keeps"""
    own = dict(p.split("=") for p in (os.environ.get("GF_FEUD_SIDE") or "").split(",") if "=" in p)
    key = route if route in SIDES else route.split(".", 1)[0]
    return int(own[key]) if key in own else SIDES.get(key)


def other_side(route: str, quests) -> set[int]:
    """the quests of quests the route leaves out: those of the faction it doesn't keep"""
    keep = side(route)
    if keep is None:
        return set()
    against = {f for x in feuds_cached() if keep in x for f in x if f != keep}
    return {q for q in quests if faction_of(q) in against}


def plan(quests: dict, npcs: dict, items: dict) -> tuple[dict, dict, set]:
    """({quest: {mob: kills}}, {quest: the quests done before it for their standing}, the quests no route gets the
    standing for) among quests (one side's, wowgold.guide.guide_quests): each faction's in the order they open"""
    kills, after, never = {}, {}, set()
    for f, start in START.items():
        mine = {q for q in quests if any(a == f for a, _ in NEEDS.get(q) or []) or any(a == f and n > 0 for a, n in GIVES.get(q) or [])}
        if not any(NEEDS.get(q) for q in mine):
            continue
        need = {q: max((n for a, n in NEEDS.get(q) or [] if a == f), default=-42000) for q in mine}
        # (not counted on: one for a crafter, or whose item nobody in the data drops or holds)
        gives = {q: sum(n for a, n in GIVES.get(q) or [] if a == f) if anyones(quests[q], items) else 0 for q in mine}
        mobs = sorted((m for m in KILLS.get(f) or {} if places(npcs, m) > 1), key=lambda m: (-places(npcs, m), m))[:MOST_MOBS]
        each = min((KILLS[f][m] for m in mobs), default=0)
        have, done, left = start, [], set(mine)
        while left:
            def can(q):
                x = quests[q]
                return (all(p not in left for p in x.get("pre") or [])
                        and (not x.get("pre1") or any(p not in left for p in x["pre1"])))
            ready = [q for q in left if can(q)]
            if not ready:
                never |= {q for q in left if need[q] > have}
                break
            # (what's open now, the most standing first; else the one that asks for the least)
            q = min(ready, key=lambda q: (max(need[q] - have, 0), -gives[q], quests[q].get("lvl") or 0, q))
            left.discard(q)
            if need[q] > have:
                n = math.ceil((need[q] - have) / each) if each else MOST_KILLS + 1
                if n > MOST_KILLS:
                    never.add(q)
                    continue
                share = math.ceil(n / len(mobs))
                kills[q] = {m: share for m in mobs}
                have = need[q]
            # the quests whose standing it goes by: the fewest, the most giving first (its own chain's are before it anyway)
            if need[q] > start:
                short, first = need[q] - start - sum(kills[q].values()) * each if q in kills else need[q] - start, []
                for p in sorted(done, key=lambda p: (-gives[p], p)):
                    if short <= 0 or gives[p] <= 0:
                        break
                    first.append(p)
                    short -= gives[p]
                if first:
                    after[q] = first
            have += gives[q]
            done.append(q)
    return kills, after, never


def places(npcs: dict, m: int) -> int:
    return sum(len(p) for p in ((npcs.get(m) or {}).get("spawns") or {}).values())


def anyones(x: dict, items: dict) -> bool:
    """any character can do the quest: no profession, no crafted item, and its items are found somewhere"""
    return not x.get("skill") and not x.get("craft") and all(
        i == x.get("src") or (items.get(i) or {}).get("n") or (items.get(i) or {}).get("o") for i in (x.get("obj") or {}).get("i") or [])


def apply(db: dict, factions=("H", "A")) -> int:
    """The kills a standing takes as the quest's own objective, in the quest database (so the planner, the minutes, the
    play-through and the guide in the game all have them), and a quest that only carries what you're handed at the level
    of the quest before it: Buying Friendship, level 45, is a walk between two camps, open to a level 30 who has done the
    level 40 one before it. How many quests changed"""
    from .guide import guide_quests
    quests, npcs, changed = db.get("quests") or {}, db.get("npcs") or {}, set()
    for q in GIVES:
        x = quests.get(q)
        if not x or not any(a > 0 for _, a in GIVES[q]) or not faction_of(q):
            continue
        obj = x.get("obj") or {}
        before = [quests[p].get("lvl") or 0 for p in [*(x.get("pre") or []), *(x.get("pre1") or [])] if p in quests]
        if not obj.get("n") and not obj.get("o") and set(obj.get("i") or []) <= {x.get("src")} and before and max(before) < (x.get("lvl") or 0):
            x["lvl"] = max(before)
            changed.add(q)
    for f in factions:
        for q, mobs in plan(guide_quests(db, f, dungeons=True), npcs, db.get("items") or {})[0].items():
            x = quests[q]
            obj, counts = dict(x.get("obj") or {}), dict(x.get("counts") or {})
            obj["n"] = sorted(set(obj.get("n") or []) | set(mobs))
            for m, n in mobs.items():
                counts[m] = max(counts.get(m) or 0, n)
            x["obj"], x["counts"] = obj, counts
            changed.add(q)
    return len(changed)


def out_of_reach(steps: str, route: str, quests: dict) -> set[int]:
    """the quests a kept route has and nobody can do on it as it stands: the other faction's of a feud, one whose
    standing the hand-ins before it don't add up to (nor kills of its own: apply), and what needs any of those"""
    order = [int(t[1:]) for t in steps.split() if t[:1] == "t" and t[1:].isdigit()]
    out = other_side(route, set(order) | {q for q in NEEDS if q in quests})
    have = dict(START)
    for q in order:
        x = quests.get(q) or {}
        if any(p in out for p in x.get("pre") or []) or (x.get("pre1") and all(p in out for p in x["pre1"])):
            out.add(q)
        for f, n in NEEDS.get(q) or []:
            if q not in out and have.get(f, 0) < n:
                if set((x.get("obj") or {}).get("n") or []) & set(KILLS.get(f) or {}):
                    have[f] = n
                else:
                    out.add(q)
        if q not in out:
            for f, a in GIVES.get(q) or []:
                have[f] = have.get(f, 0) + a
    return out


def shipped(quests: dict) -> tuple[dict, dict]:
    """what the guide in the game goes by: ({quest: faction x 100000 + 1 + the standing it needs}, {faction: its
    rival}). (The 1: Neutral is a standing of 0, and one to wait for from below it: Barkskin Beginnings.) 0
    where its own kills get you it (apply), or it asks for none but is one side's of a feud"""
    out = {}
    for q in sorted((set(NEEDS) | set(GIVES)) & set(quests)):
        f = faction_of(q)
        need = [(n, a) for a, n in NEEDS.get(q) or [] if f is None or a == f]
        if not need and f is None:
            continue
        n, f = max(need) if need else (-1, f)
        if set((quests[q].get("obj") or {}).get("n") or []) & set(KILLS.get(f) or {}):
            n = -1
        out[q] = f * 100000 + max(n, -1) + 1
    return out, {f: g for x in feuds_cached() for f in x for g in x if g != f}
