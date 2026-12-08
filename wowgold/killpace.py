"""Kill pace: how long a kill takes, by class and level, from Goldfang's loot log (2026-11-28, the owner: "yes build step
2", after the play-through's flat 25 s a kill turned out quicker than the owner's characters past the first levels,
and too little of their own data to replace it: "if we can get more users using it and then collate the data ... then
we can adapt it for classes or specs that kill slower").

A kill's time is the seconds from one corpse looted to the next, on the same character: the fight, the rest after it,
the loot and the walk to the next mob. Several items off one corpse (the same second and mob) are one corpse. Left out
(2026-12-07, the owner's play to 24 against the play-through: unfiltered, his own pace read 4.5 h slow to 60, filtered
2.0 h):
  - a gap of GAP_MAX or more: a walk to the next camp, a town, a break (it was 240 s; the play-through counts the walks
    between camps on its own, so a kill's time mustn't carry them too);
  - a gap with a quest handed in inside it: the walk to the quest giver and the talk are the route's, not a kill's;
  - a corpse in a dungeon (a zone the addon's minutes mark as one): a party's pulls aren't a kill on your own.
Each gap is filed under the character's class and the 5-level band it was in (the sharing's LEVEL_BAND): its level at
that moment, from the session's starting level and the XP since (a session that runs from 2 to 7 is no longer all filed
under 0-4), the session's starting level where the XP isn't known.

    rows(con)      -> [[class, band, kills, mean seconds, median seconds]]   (what sharing sends: no times, no names)
    measured(con)  -> [{"cls", "band", "kills", "mean", "median", "chars"}]   (the same with how many characters are
                      behind each, for killtime.use_measured, which wants killtime.MIN_CHARACTERS of them)
"""
from __future__ import annotations

import bisect
import statistics

GAP_MAX = 120     # seconds: a longer gap isn't one kill to the next
MIN_KILLS = 10    # a class and band with fewer isn't sent (one pull's worth says nothing)
LEVEL_BAND = 5


def _band(level) -> int | None:
    return int(level) // LEVEL_BAND * LEVEL_BAND if level else None


def _levels():
    """the XP from level 1 to the start of each level (the game's: advisor.XP_TO_NEXT)"""
    from .advisor import XP_TO_NEXT
    at, x = [0, 0], 0
    for lv in range(1, 60):
        x += XP_TO_NEXT[lv]
        at.append(x)
    return at   # at[L]: the XP total at the start of level L


def _level_of(total: float, at: list) -> int:
    return max(1, min(60, bisect.bisect_right(at, total) - 1))


def _dungeon_zones(con) -> set:
    try:
        return {z for (z,) in con.execute("SELECT DISTINCT zone FROM addon_minutes WHERE dungeon = 1 AND zone IS NOT NULL")}
    except Exception:  # noqa: BLE001  (a database from before the column)
        return set()


def gaps_by_character(con) -> dict:
    """{(class, band): {character: [seconds, ...]}} over the whole loot log, the rules above applied"""
    try:
        cls = {c: k for c, k in con.execute("SELECT character, class FROM addon_characters WHERE class IS NOT NULL")}
        sess = {}
        for c, s, e, lv, x0 in con.execute("SELECT character, start, COALESCE(stop, start), start_level, start_xp_total "
                                           "FROM addon_sessions WHERE start_level IS NOT NULL ORDER BY start"):
            sess.setdefault(c, []).append((s, e, lv, x0))
        loot = con.execute("SELECT DISTINCT character, t, zone FROM addon_loot WHERE kind = 'mob' AND npc IS NOT NULL "
                           "ORDER BY character, t").fetchall()
    except Exception:  # noqa: BLE001  (a database from before these tables)
        return {}
    try:
        quests = {}
        for c, t in con.execute("SELECT character, t FROM addon_quests ORDER BY t"):
            quests.setdefault(c, []).append(t)
    except Exception:  # noqa: BLE001
        quests = {}
    try:
        minutes = {}
        for c, t, xp in con.execute("SELECT character, t, xp FROM addon_minutes ORDER BY t"):
            minutes.setdefault(c, ([], []))
            ts, cum = minutes[c]
            ts.append(t)
            cum.append((cum[-1] if cum else 0) + (xp or 0))
    except Exception:  # noqa: BLE001
        minutes = {}
    dungeons = _dungeon_zones(con)
    at = None

    def xp_until(c, t0, t):
        """the XP the minutes recorded from t0 to t"""
        ts, cum = minutes.get(c, ([], []))
        i0, i1 = bisect.bisect_left(ts, t0), bisect.bisect_right(ts, t)
        if i1 <= i0:
            return 0
        return cum[i1 - 1] - (cum[i0 - 1] if i0 else 0)

    def level(c, t):
        nonlocal at
        for s, e, lv, x0 in sess.get(c, ()):
            if s <= t <= e:
                if x0 is None or c not in minutes:
                    return lv
                at = at or _levels()
                return max(int(lv), _level_of(x0 + xp_until(c, s, t), at))
        return None
    out, prev = {}, {}
    for c, t, zone in loot:
        p = prev.get(c)
        prev[c] = t
        if p is None or not 0 < t - p < GAP_MAX or c not in cls:
            continue
        if zone is not None and zone in dungeons:
            continue
        qs = quests.get(c)
        if qs:
            i = bisect.bisect_right(qs, p)
            if i < len(qs) and qs[i] <= t:   # (a hand-in after the last corpse and by this one)
                continue
        band = _band(level(c, t))
        if band is not None:
            out.setdefault((str(cls[c]).upper(), band), {}).setdefault(c, []).append(int(t - p))
    return out


def gaps(con) -> dict:
    """{(class, band): [seconds, ...]} over the whole loot log (every character's together)"""
    return {k: [g for each in v.values() for g in each] for k, v in gaps_by_character(con).items()}


def rows(con) -> list[list]:
    """[[class, band, kills, mean seconds, median seconds]] for each class and band with MIN_KILLS+ kills"""
    return [[r["cls"], r["band"], r["kills"], r["mean"], r["median"]] for r in measured(con)]


def measured(con) -> list[dict]:
    """[{"cls", "band", "kills", "mean", "median", "chars"}] for each class and band with MIN_KILLS+ kills; chars: how
    many characters' kills are in it"""
    out = []
    for (c, band), per in sorted(gaps_by_character(con).items()):
        g = [x for each in per.values() for x in each]
        if len(g) >= MIN_KILLS:
            out.append({"cls": c, "band": band, "kills": len(g), "mean": round(statistics.mean(g), 1),
                        "median": round(float(statistics.median(g)), 1), "chars": len(per)})
    return out
