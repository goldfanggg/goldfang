"""Dungeon runs as you played them (2026-12-07, the owner approved recording rested XP and the group's size): each run's
XP an hour inside, split into what changes it apart from the game's rates, so routetime.FOREVER_DUNGEON_XP can be
refined on real runs once there are enough of them (it isn't changed here).

A run: a character's minutes in one instance (the addon's dungeon minutes, by zone) with less than RUN_GAP between
them (run_ids: activity's dungeon rates split them the same way). For each:
  - hours inside (the minutes' time out in the world), XP, and the quest XP handed in inside it (quests aren't the
    model's mob XP: taken out of the kill XP);
  - rested: the rested XP used (Goldfang after 0.29.47 records the pool's drop each minute: the bonus the kills got; it
    doubles a kill's XP while the pool lasts). Known only on the minutes that recorded it: rested_share is over those;
  - party: the group's size, and how many were in the instance with you (time-weighted over the minutes that have it);
    a party under five gives each more XP (killtime.xp_share: the game's group bonus over the members near);
  - kill_xph: the kill XP an hour; base_xph without the rested bonus; norm_xph that as a party of five would have had
    it (base x xp_share(5) / xp_share(the members inside)): what routetime.dungeon_run models, so ratio (norm over
    the model's at your level) is the XP rule times the clear speed against the model's; raw_ratio the kill XP an
    hour as played over the model's (rested and party left in: the runs from before they were recorded have only it).

    runs(con, char=None)  -> [run dict, oldest first]
    summary(runs)         -> totals over the runs (hours-weighted)
"""
from __future__ import annotations

from .killtime import DUNGEONS

PARTY = 5
# the Classic dungeons' names (as the game's zone text has them, in lower case) and their areas (Quests.lua's dungeon
# ids, killtime.GAME's "dungeon" keys): killtime.DUNGEONS' (2026-12-08: one table of them)
AREAS = {n.lower(): area for area, _, names in DUNGEONS for n in names}
RUN_GAP = 20 * 60    # minutes in the same instance with less than this between them are one run


def run_ids(rows) -> list:
    """each minute's run, numbered from 0, for rows of (character, t, zone) in order (by character, then time): a new
    run when the character or the instance changes or more than RUN_GAP passes. 2026-12-08: the one splitting, here
    and activity's dungeon rates (which had their own, a run counted again when another instance came between)"""
    out, prev, n = [], None, -1
    for c, t, zone in rows:
        if prev is None or prev[0] != c or prev[2] != zone or t - prev[1] > RUN_GAP:
            n += 1
        out.append(n)
        prev = (c, t, zone)
    return out


def area_of(zone: str | None) -> int | None:
    return AREAS.get(str(zone or "").strip().lower())


def _minutes(con, char=None) -> list:
    cols = {r[1] for r in con.execute("PRAGMA table_info(addon_minutes)")}
    extra = ", ".join(c if c in cols else "NULL" for c in ("rested_xp", "party", "party_inside"))
    sql = (f"SELECT character, t, field_secs, xp, zone, {extra} FROM addon_minutes WHERE COALESCE(dungeon, 0) = 1 "
           "AND zone IS NOT NULL" + (" AND character = ?" if char else "") + " ORDER BY character, t")
    return con.execute(sql, (char,) if char else ()).fetchall()


def _wmean(pairs) -> float | None:
    """the time-weighted mean of (value, seconds) pairs with a value; None if none"""
    pairs = [(v, s) for v, s in pairs if v is not None]
    w = sum(s for _, s in pairs)
    return sum(v * s for v, s in pairs) / w if w > 0 else None


def _quest_xp(con, char, lo, hi) -> int:
    try:
        r = con.execute("SELECT COALESCE(SUM(xp), 0) FROM addon_quests WHERE character = ? AND t > ? AND t <= ?",
                        (char, lo, hi)).fetchone()
        return int(r[0] or 0)
    except Exception:  # noqa: BLE001  (a database from before the table)
        return 0


def _model_xph(level, area):
    """the model's XP an hour inside a run at your level (routetime.dungeon_run, a party of five, the class average)"""
    if level is None or area is None:
        return None
    from . import routetime as RT
    secs, xp, _ = RT.dungeon_run(level, area)
    return xp / secs * 3600 if secs > 0 else None


def runs(con, char: str | None = None, model: bool = True) -> list[dict]:
    """each dungeon run of the character's (every character's when None), oldest first: see the module's notes"""
    from .killtime import xp_share
    from .share import _level_at
    level_at = _level_at(con)
    mins = _minutes(con, char)
    groups = []
    for (c, t, secs, xp, zone, rx, g, gi), i in zip(mins, run_ids((m[0], m[1], m[4]) for m in mins)):
        if i == len(groups):
            groups.append({"c": c, "zone": zone, "rows": []})
        groups[i]["rows"].append((t, secs or 0, xp or 0, rx, g, gi))
    out = []
    for run in groups:
        rows = run["rows"]
        secs = sum(r[1] for r in rows)
        if secs <= 0:
            continue
        hours = secs / 3600
        start, end = rows[0][0] - 60, rows[-1][0]
        xp = sum(r[2] for r in rows)
        qxp = min(_quest_xp(con, run["c"], start, end), xp)
        known = [r for r in rows if r[3] is not None]
        known_xp = sum(r[2] for r in known)
        rested = sum(r[3] for r in known)
        # the share of the XP that was rested bonus, on the minutes that recorded it (quest XP isn't rested: over the kills')
        kill_known = max(known_xp - qxp * (known_xp / xp if xp else 0), 0)
        # (at most half: rested XP doubles a kill's at most. A big turn-in in minutes that didn't record rested XP can
        # shrink kill_known to almost nothing and the share past 1, the base XP negative: the review, 2026-12-08)
        rested_share = min(0.5, rested / kill_known) if known and kill_known > 0 else None
        party = _wmean((r[4], r[1]) for r in rows)
        inside = _wmean((r[5], r[1]) for r in rows)
        kill = xp - qxp
        base = kill * (1 - rested_share) if rested_share is not None else None
        near = inside or party
        norm = base * xp_share(False, PARTY) / xp_share(False, max(1, round(near))) if base is not None and near else None
        level = level_at(run["c"], rows[0][0])
        area = area_of(run["zone"])
        mx = _model_xph(level, area) if model else None
        out.append({"character": run["c"], "zone": run["zone"], "area": area, "start": start, "end": end, "level": level,
                    "minutes": len(rows), "hours": hours, "xp": xp, "quest_xp": qxp, "kill_xp": kill,
                    "xph": xp / hours, "kill_xph": kill / hours,
                    "rested_xp": rested if known else None, "rested_cover": len(known) / len(rows),
                    "rested_share": rested_share, "party": party, "party_inside": inside,
                    "base_xph": base / hours if base is not None else None,
                    "norm_xph": norm / hours if norm is not None else None,
                    "model_xph": mx, "ratio": (norm / hours / mx) if (norm is not None and mx) else None,
                    "raw_ratio": kill / hours / mx if mx else None})
    return out


def summary(rs: list[dict]) -> dict:
    """over the runs, hours-weighted: hours, XP an hour (all, kills'), the rested share and party sizes where known, the
    normalized kill XP an hour and its ratio to the model's (the runs with both), and the FOREVER_DUNGEON_XP that ratio
    would make it if the clear speed were the model's (not applied: one figure among several)"""
    from . import routetime as RT
    h = sum(r["hours"] for r in rs)
    if h <= 0:
        return {"runs": 0, "hours": 0.0}
    w = lambda key: _wmean((r[key], r["hours"]) for r in rs)   # noqa: E731
    with_ratio = [r for r in rs if r["ratio"] is not None]
    ratio = _wmean((r["ratio"], r["hours"]) for r in with_ratio)
    raw = [r for r in rs if r["raw_ratio"] is not None]
    return {"runs": len(rs), "hours": h, "xph": sum(r["xp"] for r in rs) / h, "kill_xph": sum(r["kill_xp"] for r in rs) / h,
            "rested_share": w("rested_share"), "party": w("party"), "party_inside": w("party_inside"),
            "norm_xph": w("norm_xph"), "ratio": ratio, "ratio_runs": len(with_ratio),
            "raw_ratio": _wmean((r["raw_ratio"], r["hours"]) for r in raw), "raw_runs": len(raw),
            "factor_if_speed_matched": RT.FOREVER_DUNGEON_XP * ratio if ratio else None}
