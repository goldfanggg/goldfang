"""The levelling route, checked (2026-11-23, the owner after the Valley of Trials: "I've found a lot of issues within the
first area I'm scared that the rest of the routing is going to be really bad"; asked for "the audit"): each faction's
built guide (wowgold.guide.build_steps), leg by leg, for the mistakes seen there, so they're found by the numbers
rather than one in-game report at a time.

  passed     a quest whose giver you walk past while doing objectives at the same spot (giver within guide.PASS_DIST,
             its objectives within guide.MERGE_DIST), that fitted your level then, picked up only later in the leg
             (Sarkoth among the scorpids)
  away       a hand-in out of the leg's area (guide.AWAY_DIST from every giver of the leg) with more of the leg after it
             (Report to Sen'jin Village before the rest of the valley)
  revisit    a quest taken on a trip back to its giver's camp, BACK_FAR or more away and back, when it was there to take
             (ready and for your level) the time before
Your level along the way is the build's own estimate (the XP of quests handed in and their kills: guide.kill_xp). A
quest that needs a profession (Camping 101) is left out of passed and revisit: the game only offers it with the skill.
  left out   a quest you could take (your side, its level within the leg's), whose giver stands within guide.HUB_DIST of a
             giver the leg uses, that's in no step of the route (the Lost Journal by the Den)

python -m wowgold.routeaudit [H|A ...]: the totals and the worst legs. audit(db, f) for the tests.
"""
from __future__ import annotations

import sys

from . import guide as G
from .advisor import XP_TO_NEXT

BACK_FAR = 12.0   # map percent: going this far from a camp and back is a trip back
SHOW = 12         # worst legs listed


def _legs(steps: list[str]) -> list[tuple[int, list[str]]]:
    """[(map, its steps)], split at each "z<map>" onto another map: legs one after another on the same map are one
    stretch (2026-11-23, the owner: "I dont think each area needs to be fully segregated, but the flow of the quests
    needs to be optimal for what we're trying to achieve in the area")."""
    out, cur = [], None
    for s in steps:
        if s.startswith("z"):
            if cur is None or cur[0] != int(s[1:]):
                cur = (int(s[1:]), [])
                out.append(cur)
        elif cur:
            cur[1].append(s)
    return out


def _ids(s: str) -> list[int]:
    return [int(x) for x in s[1:].replace("|", "+").split("+") if x.isdigit()]


def _spot(thing, zone, near):
    pts = ((thing or {}).get("spawns") or {}).get(zone)
    if not pts:
        return None
    return tuple(min(pts, key=lambda p: (p[0] - near[0]) ** 2 + (p[1] - near[1]) ** 2)) if near else tuple(pts[0])


def audit(db: dict, f: str, key: str | None = None) -> dict:
    """{"legs": [{map, zone, lo, hi, passed, away, backtrack, left_out, examples}], "totals": {...}} for faction f's
    route (db["steps"][key or f]; built with wowgold.guide.build_steps when the db has none)."""
    quests = G.guide_quests(db, f)
    # the fast path leaves slow quests out on purpose: judged against its own pool
    pool = set(G.fast_pool({q: x for q, x in quests.items() if not G.one_class(x)})) if (key or "").endswith(".fast") else None
    allq = db.get("quests") or {}
    npcs, objects, items, zones = db.get("npcs") or {}, db.get("objects") or {}, db.get("items") or {}, db.get("zones") or {}
    steps = (db.get("steps") or {}).get(key or f)
    if steps is None:
        steps = G.build_steps(db, (f,), paths=("levelling",)).get(f, "")
    steps = ["a" + s[1:] if s.startswith("p") else s for s in steps.split()]   # (p: an accept for later)
    in_route = {q for s in steps if s[:1] in "act" for q in _ids(s)}
    from .gamedata import ALLIANCE_RACES, HORDE_RACES, SKYBORNE
    mask = (HORDE_RACES if f == "H" else ALLIANCE_RACES) | SKYBORNE[f]
    lvl = lambda q: (quests.get(q) or allq.get(q) or {}).get("lvl") or 0
    name = lambda q: (quests.get(q) or allq.get(q) or {}).get("name") or str(q)
    from .mobfarm import INSTANCES
    from .questroute import BATTLEGROUNDS
    group = INSTANCES | BATTLEGROUNDS | G.RAIDS
    legs = []
    stretches = _legs(steps)
    for li, (zone, ls) in enumerate(stretches):
        maps_after = {m for m, _ in stretches[li + 1:]}
        qs = [q for s in ls if s[:1] in "act" for q in _ids(s) if q in quests]
        if not qs:
            continue
        lo, hi = min(lvl(q) for q in qs), max(lvl(q) for q in qs)
        pos, path = None, []   # [(i, step, spot)]
        for i, s in enumerate(ls):
            k, ids = s[:1], [q for q in _ids(s) if q in quests]
            if not ids or k not in "act":
                continue
            q = ids[0]
            if k == "a":
                p = _spot(G._who(quests[q].get("start") or {}, npcs, objects), zone, pos)
            elif k == "t":
                p = _spot(G._who(quests[q].get("finish") or {}, npcs, objects), zone, pos)
            else:
                p = G._objective_pos(quests[q], zone, pos or (50.0, 50.0), npcs, objects, items)
            if p:
                path.append((i, s, p))
                pos = p
        givers = {q: _spot(G._who(quests[q].get("start") or {}, npcs, objects), zone, None) for q in qs}
        camps = [p for p in givers.values() if p]
        accepted_at = {}
        for i, s, p in path:
            if s.startswith("a"):
                for q in _ids(s):
                    accepted_at.setdefault(q, i)
        # your level at each step: the XP of what's handed in before it, kills included, from the leg's lowest level
        # (at an objectives step, by its end: its kills counted, as the build does)
        kxp = lambda q: (quests.get(q) or {}).get("kxp") or G.kill_xp(quests.get(q) or {}, items, db.get("drops") or {})
        level_at, earned = {}, sum(XP_TO_NEXT.get(lv, 0) for lv in range(1, max(lo, 1)))
        for i, s, p in path:
            level_at[i] = G.level_of_xp(earned + (sum(kxp(q) for q in _ids(s)) if s.startswith("c") else 0))
            if s.startswith("t"):
                for q in _ids(s):
                    earned += ((quests.get(q) or {}).get("xp") or (quests.get(q) or {}).get("xpe") or 0) + kxp(q)
        fits = lambda r, i: lvl(r) <= level_at.get(i, lo) + G.LEVEL_AHEAD and not quests[r].get("skill")
        # could it be taken by step i: its prerequisites in the leg handed in by then, all of "pre", one of "pre1", and
        # the quest before it in its chain ("next"), as the build waits for them (leg_map_steps' ready)
        before = {}
        for p0 in qs:
            nx = quests[p0].get("next")
            if nx in qs and nx != p0:
                before.setdefault(nx, []).append(p0)

        def ready_at(r, i):
            done = lambda p0: p0 not in qs or handed_by.get(p0, 10 ** 9) <= i
            any_ = [p0 for p0 in (quests[r].get("pre1") or []) if p0 in qs]
            return (all(done(p0) for p0 in quests[r].get("pre") or []) and (not any_ or any(done(p0) for p0 in any_))
                    and all(done(p0) for p0 in before.get(r, [])))
        ex, found = [], []
        # passed: a giver at a "c" step's spot whose quest is accepted after it (and could have been then: its
        # prerequisites in the leg already handed in)
        passed = 0
        handed_by = {}
        for i, s, p in path:
            if s.startswith("t"):
                for q in _ids(s):
                    handed_by.setdefault(q, i)
        for i, s, p in path:
            if not s.startswith("c"):
                continue
            for r, gp in givers.items():
                if not gp or accepted_at.get(r, -1) <= i or G._dist(gp, p) > G.PASS_DIST:
                    continue
                o = G._objective_pos(quests[r], zone, p, npcs, objects, items)
                if o is None or G._dist(o, p) > G.MERGE_DIST:
                    continue
                if not ready_at(r, i):
                    continue
                if not fits(r, i):
                    continue
                passed += 1
                ex.append(f"passed {name(r)} ({lvl(r)}) at {name(_ids(s)[0])}")
                found.append(("passed", r, s))
        # away: a hand-in far from every giver of the leg, with steps of the leg back in its area after it (a capital is
        # one area)
        away = 0
        for n, (i, s, p) in enumerate(path if zone not in G.CITY_ZONES else []):
            if s.startswith("t") and camps and all(G._dist(p, c) > G.AWAY_DIST for c in camps):
                if any(not all(G._dist(p2, c) > G.AWAY_DIST for c in camps) for _, _, p2 in path[n + 1:]):
                    away += 1
                    ex.append(f"away: {s[:1]} {name(_ids(s)[0])} before the rest of the leg")
        # revisit: accepted on a trip back to a camp where it was there to take the time before
        back = 0
        for n, (j, s, p) in enumerate(path):
            if not s.startswith("a"):
                continue
            r = _ids(s)[0]
            if r not in quests:
                continue
            far = False
            for i, s0, p0 in reversed(path[:n]):
                if G._dist(p0, p) >= BACK_FAR:
                    far = True
                elif far and G._dist(p0, p) <= G.HUB_DIST:
                    if ready_at(r, i) and fits(r, i):
                        back += 1
                        ex.append(f"revisit: {name(r)} ({lvl(r)}) could have been taken at {s0[:1]} {name(_ids(s0)[0])}")
                        found.append(("revisit", r, s0))
                    break
        # left out: takeable quests at the leg's camps, in its level range, in no step of the route
        left = 0
        for q, x in allq.items():
            if q in in_route or x.get("ev") or x.get("repeat") or (x.get("races") and not x["races"] & mask):
                continue
            if pool is not None and q not in pool:
                continue
            z = x.get("zone")
            if isinstance(z, int) and z < 0 and z not in G.FOREVER_SORTS:   # a profession's or a class's own: by design
                continue
            if zones.get(z) in group:   # a dungeon's, a raid's or a battleground's: the solo route leaves them out
                continue
            if not any((x.get("obj") or {}).values()):   # a breadcrumb to where the route doesn't go: out by design
                fin = G._who(x.get("finish") or {}, npcs, objects)
                fm = set(((fin or {}).get("spawns") or {}))
                if fm and not fm & (maps_after | {zone}) and not {zones.get(m) for m in fm} & G.CITIES:
                    continue
            if not (lo - 2 <= (x.get("lvl") or 0) <= hi + 2) or (x.get("req") or 0) > hi:
                continue
            gp = _spot(G._who(x.get("start") or {}, npcs, objects), zone, None)
            if gp and any(G._dist(gp, c) <= G.HUB_DIST for c in camps):
                left += 1
                ex.append(f"left out: {x.get('name')} ({x.get('lvl')}, filed under {zones.get(x.get('zone'), x.get('zone'))})")
        legs.append({"map": zone, "zone": zones.get(zone, str(zone)), "lo": lo, "hi": hi, "quests": len(set(qs)),
                     "passed": passed, "away": away, "revisit": back, "left_out": left, "examples": ex,
                     "found": found})
    totals = {k: sum(l[k] for l in legs) for k in ("passed", "away", "revisit", "left_out", "quests")}
    totals["legs"] = len(legs)
    return {"legs": legs, "totals": totals}


def report(res: dict, f: str, show: int = SHOW) -> str:
    t = res["totals"]
    out = [f"{f}: {t['legs']} legs, {t['quests']} quests: {t['passed']} givers passed, {t['away']} trips away mid-leg, "
           f"{t['revisit']} trips back for a quest that was there before, {t['left_out']} left out at its camps"]
    worst = sorted(res["legs"], key=lambda l: -(l["passed"] + l["away"] + l["revisit"] + l["left_out"]))
    for l in worst[:show]:
        if not (l["passed"] or l["away"] or l["revisit"] or l["left_out"]):
            break
        out.append(f"  {l['zone']} {l['lo']}-{l['hi']} ({l['quests']} quests): passed {l['passed']}, away {l['away']}, "
                   f"revisit {l['revisit']}, left out {l['left_out']}")
        for e in l["examples"][:4]:
            out.append(f"      {e}")
    return "\n".join(out)


def main(argv=None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    from . import dryrun as D, questdb as QD
    from .db import connect
    from .paths import project_root
    from .pipeline import load_config
    root = project_root()
    cfg = load_config(root)
    inst, _ = D.discover()
    db = QD.build(connect(root / cfg["db_path"]), str(inst.parent), set(), None, factions=("H", "A"))
    if not db:
        print("no quest data: the quest database the companion reads isn't installed")
        return 1
    for f in argv or ["H", "A"]:
        print(report(audit(db, f), f))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
