"""Ranked seasons (2026-12-09, the owner: "ranks on goldfang.gg for the leaderboard like league of legends or
something"; chose WoW's metals for the tiers, three-month seasons, a day's gold an hour out in the world against your
level band, and the rank shown to party members with Goldfang). Design: docs/fun-design.md.

A *match* is a character's day (UTC) with MATCH_HOURS or more out in the world: its gold an hour (coin, and loot at what
it sells for: the companion's week_stats, so no trade, mail, AH or bank money) set against that day's players in its
level band. Its standing (the share of the band below it) wins or loses Fang Points; the first PLACEMENT matches of a
season place it instead. A day settles SETTLE_AFTER after it ends, so a companion that sends late still counts; one that
arrives after its day settled is set against the day's stored band. Only the leaderboards' opted-in characters play,
from established installs (the owner's blocks apply), under the band's plausibility cap.

Pure functions here; the tables and the requests are in server/app.py (Store.ranked_*).
"""
from __future__ import annotations

import bisect
import calendar

TIERS = ("Copper", "Bronze", "Iron", "Silver", "Gold", "Mithril", "Thorium", "Arcanite")
TIER_FP, DIV_FP = 400, 100           # Fang Points a tier (four divisions, IV to I) and a division
TOP_NAME, TOP_N = "Goldfang", 25     # the top of each region's ladder, from Arcanite up
TOP_FROM = TIER_FP * (len(TIERS) - 1)
MATCH_HOURS = 0.5                    # out in the world, for a day to be a match
MIN_BAND = 5                         # installs in a band's day, for its matches to count (fewer: no match that day)
SETTLE_AFTER = 12 * 3600             # after its day ends
MATCH_MAX_AGE = 8                    # days: an older day that never got its match doesn't get one
PLACEMENT = 5                        # matches that place you in a season
# a placement's mean standing as a tier: the share of players each tier's first division is meant to be above
TIER_AT = (0.0, 0.15, 0.30, 0.45, 0.70, 0.88, 0.96, 0.99)
DECAY_FROM = TIER_FP * 5             # Mithril and up lose points after DECAY_AFTER days without a match
DECAY_AFTER, DECAY_FP = 14, 25       # ...DECAY_FP a day, down to DECAY_FROM
SEASON_DAYS = 91


def _utc(y: int, m: int, d: int) -> int:
    return calendar.timegm((y, m, d, 0, 0, 0))


# (id, name, start, end): the preseason runs until the owner starts Season 1 (no badges are kept from it)
SEASONS = ((0, "Preseason", _utc(2026, 12, 10), None),)


def season_of(t: int, seasons=SEASONS):
    """the season a moment is in, (id, name, start, end), or None before the first"""
    got = None
    for s in seasons:
        if t >= s[2] and (s[3] is None or t < s[3]):
            got = s
    return got


def tier(fp: int) -> tuple[str, int, int]:
    """(tier, division 4..1, points into the division) for a season's Fang Points. Arcanite I keeps counting past 100"""
    fp = max(0, int(fp))
    t = min(fp // TIER_FP, len(TIERS) - 1)
    within = fp - t * TIER_FP
    step = min(within // DIV_FP, 3)
    return TIERS[t], 4 - step, within - step * DIV_FP


def label(fp: int) -> str:
    name, div, _ = tier(fp)
    return f"{name} {('IV', 'III', 'II', 'I')[4 - div]}"


def standing(gph: float, band: list) -> float:
    """the share of a band's day (sorted gold an hour) below this, ties counted half"""
    if not band:
        return 0.5
    lo, hi = bisect.bisect_left(band, gph), bisect.bisect_right(band, gph)
    return (lo + (hi - lo) / 2) / len(band)


def points(pct: float) -> int:
    """a match's Fang Points: a win (the band's top half) +18 to +32 by how far up, a loss -14 to -24 by how far down"""
    if pct >= 0.5:
        return 18 + round(14 * (pct - 0.5) * 2)
    return -(14 + round(10 * (0.5 - pct) * 2))


def placement_fp(mean_pct: float) -> int:
    """where placement puts you: the tier your mean standing reaches, and the division by how far into it"""
    p = min(max(mean_pct, 0.0), 1.0)
    t = max(i for i, at in enumerate(TIER_AT) if p >= at)
    if t == len(TIERS) - 1:
        return t * TIER_FP
    frac = (p - TIER_AT[t]) / (TIER_AT[t + 1] - TIER_AT[t])
    return t * TIER_FP + min(int(frac * 4), 3) * DIV_FP


def decayed(fp: int, last_day: int | None, today: int) -> int:
    """the points after time away: from Mithril up, DECAY_FP a day past DECAY_AFTER days without a match"""
    if fp < DECAY_FROM or last_day is None:
        return fp
    away = today - last_day - DECAY_AFTER
    return max(DECAY_FROM, fp - DECAY_FP * away) if away > 0 else fp


def settles_by(now: int) -> int:
    """the newest day (UTC day number) that has settled by now"""
    return (now - SETTLE_AFTER) // 86400 - 1
