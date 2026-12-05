"""Kill pace: how long a kill takes, by class and level, from Goldfang's loot log (2026-11-28, the owner: "yes build step
2", after the play-through's flat 25 s a kill turned out quicker than the owner's characters past the first levels,
and too little of their own data to replace it: "if we can get more users using it and then collate the data ... then
we can adapt it for classes or specs that kill slower").

A kill's time is the seconds from one corpse looted to the next, on the same character: the fight, the rest after it,
the loot and the walk to the next mob. Gaps of GAP_MAX or more are something else (a walk to the next camp, a town, a
break) and left out, as are several items off one corpse (the same second and mob). Each gap is filed under the
character's class and the 5-level band it was in (the sharing's LEVEL_BAND), from the session it fell in.

    rows(con)   -> [[class, band, kills, mean seconds, median seconds]]   (what sharing sends: no times, no names)
"""
from __future__ import annotations

import statistics

GAP_MAX = 240     # seconds: a longer gap isn't one kill to the next
MIN_KILLS = 10    # a class and band with fewer isn't sent (one pull's worth says nothing)
LEVEL_BAND = 5


def _band(level) -> int | None:
    return int(level) // LEVEL_BAND * LEVEL_BAND if level else None


def gaps(con) -> dict:
    """{(class, band): [seconds, ...]} over the whole loot log"""
    try:
        cls = {c: k for c, k in con.execute("SELECT character, class FROM addon_characters WHERE class IS NOT NULL")}
        sess = {}
        for c, s, e, lv in con.execute("SELECT character, start, COALESCE(stop, start), start_level FROM addon_sessions "
                                       "WHERE start_level IS NOT NULL ORDER BY start"):
            sess.setdefault(c, []).append((s, e, lv))
        loot = con.execute("SELECT DISTINCT character, t, npc FROM addon_loot WHERE kind = 'mob' AND npc IS NOT NULL "
                           "ORDER BY character, t").fetchall()
    except Exception:  # noqa: BLE001  (a database from before these tables)
        return {}

    def level(c, t):
        for s, e, lv in sess.get(c, ()):
            if s <= t <= e:
                return lv
        return None
    out, prev = {}, {}
    for c, t, _npc in loot:
        p = prev.get(c)
        prev[c] = t
        if p is None or not 0 < t - p < GAP_MAX or c not in cls:
            continue
        band = _band(level(c, t))
        if band is not None:
            out.setdefault((str(cls[c]).upper(), band), []).append(int(t - p))
    return out


def rows(con) -> list[list]:
    """[[class, band, kills, mean seconds, median seconds]] for each class and band with MIN_KILLS+ kills"""
    out = []
    for (c, band), g in sorted(gaps(con).items()):
        if len(g) >= MIN_KILLS:
            out.append([c, band, len(g), round(statistics.mean(g), 1), round(float(statistics.median(g)), 1)])
    return out
