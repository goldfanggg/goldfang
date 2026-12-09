"""Goal-driven gold advisor: compares the ways you could make gold right now, toward a goal
(default: 100g for the level-40 mount), using your own data wherever it exists.

Every option carries: expected gold, hours, gold/hour, capital needed, confidence and a one-line reason.
Confidence is explicit: "measured" (from your logs), "market" (from AH data), "estimate" (stated assumptions).

Facts used (verified 2026-11-11):
* Forever uses the Classic XP-per-level table (matches the client's maxXP for levels 1, 6, 11, 26).
* Mount: Apprentice Riding at 40 costs 100g with the first mount included (90g at Honored), per several
  guides citing Blizzard; some say Paladin/Warlock get a class-mount quest instead (unconfirmed).
"""
from __future__ import annotations

import sqlite3
from bisect import bisect_right
from dataclasses import asdict, dataclass, field

import pandas as pd

from . import analytics as A
from .gathering_ref import MINING_NODES

# XP needed to go from level L to L+1 (Classic; verified against Forever's maxXP at 1, 6, 11, 26)
XP_TO_NEXT = {1: 400, 2: 900, 3: 1400, 4: 2100, 5: 2800, 6: 3600, 7: 4500, 8: 5400, 9: 6500, 10: 7600,
              11: 8800, 12: 10100, 13: 11400, 14: 12900, 15: 14400, 16: 16000, 17: 17700, 18: 19400,
              19: 21300, 20: 23200, 21: 25200, 22: 27300, 23: 29400, 24: 31700, 25: 34000, 26: 36400,
              27: 38900, 28: 41400, 29: 44300, 30: 47400, 31: 50800, 32: 54500, 33: 58600, 34: 62800,
              35: 67100, 36: 71600, 37: 76100, 38: 80800, 39: 85700, 40: 90700, 41: 95800, 42: 101000,
              43: 106300, 44: 111800, 45: 117500, 46: 123200, 47: 129100, 48: 135100, 49: 141200, 50: 147500,
              51: 153900, 52: 160400, 53: 167100, 54: 173900, 55: 180800, 56: 187900, 57: 195000, 58: 202300,
              59: 209800}
# the XP from level 1 to the start of each level (XP_AT[L], L 1-60), and the level a total is at: one table and one
# search for everything that turns XP into a level (2026-12-08: guide, journey and killpace each had their own;
# journey's search kept, the planner asks millions of times)
XP_AT = [0, 0]
for _lv in range(1, 60):
    XP_AT.append(XP_AT[-1] + XP_TO_NEXT[_lv])
del _lv
_REACH = XP_AT[2:]   # (the XP that reaches levels 2-60)


def level_of_xp(xp: float) -> int:
    """the level a character is at with this much XP from level 1"""
    return min(60, 1 + bisect_right(_REACH, xp))

GOAL_DEFAULT = {"name": "Mount at 40", "target": 1_000_000, "level": 40}

# Rough Classic yields per mining node (assumption, replaced by your own log once it has data)
NODE_YIELD = {"ore": 2.0, "stone": 0.6, "gem": 0.04}
STONES = {2835, 2836, 2838, 7912, 12365}
ORES = {2770, 2771, 2775, 2772, 2776, 3858, 7911, 10620, 11370}
NODES_PER_HOUR_DEDICATED = 25      # assumption for a farming route
NODES_PER_HOUR_QUESTING = 6        # assumption for nodes you pass while questing
RARE_NODES = {"Silver Vein", "Gold Vein", "Truesilver Deposit"}   # spawn in place of common nodes, can't be farmed alone


@dataclass
class Option:
    key: str
    title: str
    gold: float | None = None        # expected copper gained
    hours: float | None = None
    capital: float = 0.0             # copper needed up front
    confidence: str = "estimate"     # measured | market | estimate
    why: str = ""
    verdict: str = "do"              # do | consider | not yet | required
    steps: list[str] = field(default_factory=list)

    @property
    def gph(self):
        return self.gold / self.hours if self.gold is not None and self.hours else None


# ----------------------------------------------------------------------------- leveling


def total_xp(level: int, xp: int) -> int:
    """the XP from level 1 to xp into level"""
    return XP_AT[max(1, level)] + xp


# a character's level now (2026-12-08): three tables record it and each place read one of them, so they could disagree
# (character_xp is written only when DataStore has the XP; Goldfang's addon_characters only while Goldfang runs; one of
# the owner's characters read 14 in one and 15 in another): the newest observation of any of them
LEVEL_SOURCES = tuple(f"SELECT character, MAX({t}), level FROM {table} WHERE level IS NOT NULL GROUP BY character"
                      for table, t in (("character_played", "observed_at"), ("character_xp", "observed_at"),
                                       ("addon_characters", "COALESCE(t, 0)")))


def levels(con) -> dict:
    """{character: its level now}: the newest of the levels recorded for it (LEVEL_SOURCES)"""
    best = {}
    for sql in LEVEL_SOURCES:
        try:
            rows = con.execute(sql).fetchall()
        except sqlite3.OperationalError:   # (a database from before the table)
            continue
        for c, t, lv in rows:
            if c not in best or (t or 0) > best[c][0]:
                best[c] = (t or 0, int(lv))
    return {c: lv for c, (_, lv) in best.items()}


def xp_check(con) -> list[str]:
    """Warn if Forever's maxXP ever disagrees with the table (so we notice if Blizzard changes it)."""
    bad = []
    for char, lvl, mx in con.execute("SELECT character, level, max_xp FROM character_xp"):
        if lvl in XP_TO_NEXT and XP_TO_NEXT[lvl] != mx:
            bad.append(f"{char}: level {lvl} needs {mx} XP in game, table says {XP_TO_NEXT[lvl]}")
    return bad


def leveling(con, char: str, target_level: int) -> dict:
    """XP/hour from your sessions when the addon has logged XP, else lifetime average from /played; the hours to
    target_level by hours_rising, and "xp_left_now": the XP left weighed as hours_rising weighs it (each level's XP at
    the share of an hour's XP it is worth at your level now), the XP activity.plan_for's modes are measured against.
    2026-12-08: the time to level was worked two ways, here (the rate rising with level, rested XP in it) and in
    activity's plan (flat, without rested XP); now one: the rate without rested XP (activity's: rested XP doubles a
    kill's while it lasts, so it isn't your pace), rising as here, for both"""
    r = con.execute("SELECT level, xp, max_xp, played_seconds, observed_at FROM character_xp WHERE character=? "
                    "ORDER BY observed_at DESC LIMIT 1", (char,)).fetchone()
    if not r:
        return {}
    level, xp, _mx, played, _t = r
    if level >= target_level:
        return {"level": level, "xp_left": 0, "xp_left_now": 0, "hours_left": 0, "xp_per_hour": None, "source": "done"}
    xp_left = total_xp(target_level, 0) - total_xp(level, xp)
    xp_left_now = hours_rising(level, xp, target_level, 1.0)   # (the hours at 1 XP an hour now: the XP weighed)
    xph, source = None, None
    try:   # measured: XP per hour out in the world (Ledgerwright's activity log: not resting, not AFK), latest 10 h
        rows = con.execute("SELECT field_secs, xp - COALESCE(rested_xp, 0) FROM addon_minutes WHERE character=? "
                           "AND field_secs > 0 ORDER BY t DESC LIMIT 600", (char,)).fetchall()
        secs, gained = sum(r[0] for r in rows), sum(r[1] for r in rows)
        if secs >= 3600 and gained > 0:
            xph, source = gained / (secs / 3600), f"your time out in the world ({secs / 3600:.1f} h logged)"
    except sqlite3.OperationalError:
        pass
    try:   # else: XP gained per hour in recent addon sessions (includes time in town)
        if xph is not None:
            raise sqlite3.OperationalError("already measured")
        rows = con.execute("SELECT start, stop, start_xp_total, stop_xp_total FROM addon_sessions WHERE character=? "
                           "AND stop IS NOT NULL AND start_xp_total IS NOT NULL AND stop_xp_total IS NOT NULL "
                           "ORDER BY start DESC LIMIT 10", (char,)).fetchall()
        secs = sum(b - a for a, b, _, _ in rows)
        gained = sum(y - x for _, _, x, y in rows)
        try:   # (less the rested XP the minutes recorded in them; the lifetime average below can't tell it apart)
            gained -= sum(con.execute("SELECT COALESCE(SUM(rested_xp), 0) FROM addon_minutes WHERE character=? "
                                      "AND t > ? AND t <= ?", (char, a, b + 60)).fetchone()[0] for a, b, _, _ in rows)
        except sqlite3.OperationalError:   # (a database from before rested XP was recorded)
            pass
        if secs >= 3600 and gained > 0:
            xph, source = gained / (secs / 3600), "measured (your recent sessions)"
    except sqlite3.OperationalError:
        pass
    if xph is None and played:
        # lifetime average understates later levels a little (higher levels give more XP per hour)
        xph, source = total_xp(level, xp) / (played / 3600), "lifetime average from /played"
    return {"level": level, "xp_left": xp_left, "xp_left_now": xp_left_now, "xp_per_hour": xph,
            "hours_left": hours_rising(level, xp, target_level, xph) if xph else None, "source": source}


def hours_rising(level: int, xp: int, target_level: int, xph: float) -> float:
    """hours from (level, xp) to target_level at xph now, the rate rising level by level as a kill's XP does
    (routetime.kill_xp_at: Classic's level * 5 + 45). 2026-11-29, research on time to 60 ("Levelling time to 60 on
    Forever"): a rate measured at 15 held to 40 said ~128 h for the owner's level 15; XP an hour grows with level
    (ordinary players are at ~26.5k an hour at 50 against ~8k at 15), and a kill's XP alone more than doubles 15 -> 40.
    Kill XP is the lower bound of that growth, so this still leans long"""
    from .routetime import kill_xp_at
    base = kill_xp_at(level)
    hours = 0.0
    for lv in range(level, target_level):
        need = XP_TO_NEXT[lv] - (xp if lv == level else 0)
        hours += max(0, need) / (xph * kill_xp_at(lv) / base)
    return hours


# ----------------------------------------------------------------------------- goal


def net_worth(con, ruleset: str | None = None, reserved: dict | None = None) -> dict:
    """Gold and what sells, across your characters; with `ruleset`, that ruleset's only (2026-11-27, wowgold.rulesets:
    another ruleset's gold can't be mailed over, so it never counts toward this one's goal). reserved: {item: qty} your
    profession climbs will use (profplan's "uses"): that much of what you hold isn't counted, its worth in
    "kept_goods" (2026-12-09, the owner: "why is this saying I have 40g", 10g of it gold, 6g of it Copper Ore for
    smelting)."""
    gh = A.gold_history(con)
    inv = A.inventory_value(con)
    if ruleset is not None:
        from . import rulesets as R
        known = R.by_character(con)
        if not gh.empty:
            gh = gh[gh["character"].map(lambda c: known.get(c, R.NORMAL) == ruleset)]
        if not inv.empty:
            inv = inv[inv["character"].map(lambda c: known.get(c, R.NORMAL) == ruleset)]
    gold = gh.sort_values("ts").groupby("character").tail(1)["copper"].sum() if not gh.empty else 0
    liquid = 0.0
    if not inv.empty:
        p = A.current_prices(con).set_index("item_id")
        thin = inv["item_id"].map(p["thin_market"].to_dict())
        inv = inv[~thin.map(lambda v: True if v is None or v != v else bool(v))]
        liquid = float((inv["value"] * (1 - A.AH_CUT)).sum())
    kept = 0.0
    if reserved and not inv.empty:
        by = inv.groupby("item_id").agg(q=("quantity", "sum"), v=("value", "sum"))
        for iid, r in by.iterrows():
            need = reserved.get(int(iid)) or 0
            if need > 0 and r["q"] > 0:
                kept += float(r["v"]) * min(1.0, need / float(r["q"])) * (1 - A.AH_CUT)
        liquid -= kept
    return {"gold": float(gold), "liquid_goods": liquid, "kept_goods": kept, "total": float(gold) + liquid}


def goal_status(con, char: str, goal: dict = GOAL_DEFAULT, ruleset: str | None = None, reserved: dict | None = None) -> dict:
    nw = net_worth(con, ruleset, reserved)
    lv = leveling(con, char, goal["level"])
    left = max(0.0, goal["target"] - nw["total"])
    hours = lv.get("hours_left")
    return {**goal, **nw, "remaining": left, "pct": min(1.0, nw["total"] / goal["target"]) if goal["target"] > 0 else 1.0,
            "char": char,
            "level": lv.get("level"), "hours_to_level": hours, "xp_per_hour": lv.get("xp_per_hour"),
            "xp_source": lv.get("source"), "need_gph": left / hours if hours else None}


# ----------------------------------------------------------------------------- options


def _price_maps(con):
    """(price, sold a day, thin, name) by item for advice: prices held to a vendor's selling price (goldmethods)"""
    from .goldmethods import capped_prices
    p = A.current_prices(con).set_index("item_id")
    return capped_prices(p["price"].to_dict()), p["DBRegionSoldPerDay"].to_dict(), p["thin_market"].to_dict(), p["name"].to_dict()


def opt_sell_inventory(con, char: str) -> Option | None:
    inv = A.inventory_value(con)
    if inv.empty:
        return None
    price, spd, thin, names = _price_maps(con)
    meta = {r[0]: r[1] for r in con.execute("SELECT item_id, item_class FROM items")}
    mine = inv[(inv["character"] == char) & (inv["location"].isin(["bags", "bank"]))]
    mine = mine[~mine["item_id"].map(lambda i: meta.get(i) in ("Consumable", "Projectile"))]
    mine = mine[~mine["item_id"].map(lambda i: thin.get(i, True))]
    if mine.empty:
        return None
    g = mine.groupby("item_id")["quantity"].sum()
    rows = sorted(((i, q, q * price.get(i, 0) * (1 - A.AH_CUT)) for i, q in g.items()), key=lambda x: -x[2])
    total = sum(v for _, _, v in rows)
    if total < 5000:
        return None
    top = ", ".join(f"{names.get(i, i)} x{q}" for i, q, _ in rows[:4])
    return Option("sell", "Sell your spare stock (one-off)", gold=total, hours=None, confidence="market",
                  why=f"{A.money(total)} after the AH cut, already in your bags/bank: {top}",
                  steps=[f"Post from the Goldfang AH panel (Post tab): {top}"])


def _xp_rate(x: float) -> str:
    """an XP rate as it reads: "10.9k", "850" """
    return f"{x / 1000:.1f}k" if x >= 1000 else f"{x:.0f}"


def opt_level(con, char: str, goal: dict) -> Option | None:
    lv = leveling(con, char, goal["level"])
    if not lv or not lv.get("hours_left"):
        return None
    gph = measured_gph(con, char)
    gold = gph * lv["hours_left"] if gph else None
    return Option("level", f"Level to {goal['level']} (quests, mobs, vendor loot)", gold=gold, hours=lv["hours_left"],
                  confidence="measured" if gph else "estimate", verdict="required",
                  # (2026-12-07, the text audit: no nested parentheses, the XP rate readable)
                  why=(f"~{lv['hours_left']:.0f} h to {goal['level']} at your pace ({_xp_rate(lv['xp_per_hour'])} XP/h), faster "
                       f"as you level. "
                       + (f"Out in the world you earn ~{A.money(gph)}/h (money + gathered goods)." if gph else
                          "Gold/hour out in the world is measured once you've played 30+ min outside cities.")),
                  steps=["Quest/level: the mount needs level 40 anyway"])


FIELD_HOURS_MIN = 0.5   # measured rates need at least this much time out in the world


def field_rate(con, char: str) -> dict | None:
    """What an hour out in the world earns this character (Ledgerwright 0.5.1+ sessions): money earned outside
    AH/mail/bank/trade windows (quest rewards, loot, vendor sales, minus repairs), plus what was gathered in that
    time at market value after the AH cut. Time in cities, inns and AFK doesn't count."""
    rows = con.execute("""SELECT start, COALESCE(stop, start), field_seconds, field_money FROM addon_sessions
                          WHERE character=? AND field_seconds > 0""", (char,)).fetchall()
    secs = sum(r[2] for r in rows)
    if secs < FIELD_HOURS_MIN * 3600:
        return None
    money = sum(r[3] or 0 for r in rows)
    from .goldmethods import capped_prices   # (held to a vendor's selling price: Black Lotus at 50g)
    price = capped_prices(A.current_prices(con).set_index("item_id")["price"].to_dict())
    gathered = 0.0
    for start, stop, _, _ in rows:
        for iid, q in con.execute("SELECT item_id, SUM(quantity) FROM addon_gathered WHERE character=? AND t BETWEEN ? AND ? "
                                  "GROUP BY item_id", (char, start, stop + 60)):
            p = price.get(iid)
            if p == p and p:
                gathered += q * p * (1 - A.AH_CUT)
    hours = secs / 3600
    return {"hours": hours, "money": money, "gathered": gathered, "gph": (money + gathered) / hours}


def measured_gph(con, char: str):
    r = field_rate(con, char)
    return r["gph"] if r else None


def node_value(node: str, price: dict) -> float:
    v = 0.0
    for i in MINING_NODES.get(node, []):
        p = price.get(i)
        if p is None or p != p:
            continue
        v += p * (NODE_YIELD["ore"] if i in ORES else NODE_YIELD["stone"] if i in STONES else NODE_YIELD["gem"])
    return v * (1 - A.AH_CUT)


def opt_mining(con, char: str, chars: dict, addons: str) -> Option | None:
    per = chars.get(char, {})
    if "Mining" not in per or per["Mining"].get("rank") is None:
        return None
    rank = per["Mining"]["rank"]
    T, _ = A._skillup(addons)
    from .gathering_ref import node_skills
    skill = {k: v[1] for k, v in node_skills(T).items()}
    price, _, _, _ = _price_maps(con)
    can = [(n, node_value(n, price)) for n in MINING_NODES if skill.get(n) is not None and skill[n] <= rank]
    if not can:
        return None
    common = [(n, v) for n, v in can if n not in RARE_NODES] or can
    best, val = max(common, key=lambda x: x[1])
    rare = [(n, v) for n, v in can if n in RARE_NODES and v > val]
    bonus = (" " + ", ".join(f"{n}s are rarer but worth ~{A.money(v)} each" for n, v in rare) + ".") if rare else ""
    nxt = sorted((skill[n], n) for n in MINING_NODES if skill.get(n) is not None and skill[n] > rank)
    unlock = f" At Mining {nxt[0][0]} you unlock {nxt[0][1]} (~{A.money(node_value(nxt[0][1], price))}/node)." if nxt else ""
    gph = val * NODES_PER_HOUR_DEDICATED
    confidence, pace = "estimate", f"on a farming route of ~{NODES_PER_HOUR_DEDICATED} nodes/h"
    try:   # your own measured pace, as the route uses it (activity.rates), instead of the generic 25 nodes/h
        from . import activity
        g = activity.rates(con, char, chars, addons).get("gathering")
        if g and str(g.get("source", "")).startswith(("measured", "your pace")):
            import re
            gph, confidence = g["gph"], "measured"
            m = re.search(r"(\d+) nodes/h", str(g["source"]))
            pace = f"at your {m.group(1)} nodes/h" if m else "at your pace"
    except Exception:  # noqa: BLE001  (the estimate stands)
        pass
    return Option("mine", f"Mine {best}s (and level Mining for free)", gold=gph, hours=1.0, confidence=confidence,
                  # (2026-12-07, the text audit: "after the cut" was jargon)
                  why=(f"~{A.money(val)} a {best} after AH fees (rough Classic yields) · {pace}: ~{A.money(gph)}/h, and "
                       f"every node you pass while questing is free money.{bonus}{unlock}"),
                  steps=[f"Mine {best}s and anything else on your way; sell ore raw (don't smelt Silver)"])


def opt_training(con, chars: dict, addons: str) -> list[Option]:
    T, _ = A._skillup(addons)
    from . import skillup
    line_of = {v: k for k, v in skillup.SKILL_LINES.items()}
    lv_now = levels(con)
    out = []
    for char, per in chars.items():
        for prof, info in per.items():
            cur, cap, line = info.get("rank"), info.get("max"), line_of.get(prof)
            if cur is None or cap is None or line is None or cur < cap:
                continue
            for new_cap, fee, req_skill, req_level in (T.get("TrainerRanks") or {}).get(line, []):
                if new_cap > cap and cur >= req_skill and lv_now.get(char, 0) >= req_level:
                    out.append(Option(f"train:{char}:{prof}", f"Train {prof} on {char} (cap {cap} -> {new_cap})",
                                      gold=-fee, hours=0.1, capital=fee, confidence="market", verdict="do",
                                      why=f"{char} is capped at {cur}/{cap}: no skill-ups until trained. Costs {A.money(fee)}.",
                                      steps=[f"{char}: visit the {prof} trainer ({A.money(fee)})"]))
                    break
    return out


def profession_investment(con, addons: str, chars: dict, char: str, prof: str) -> dict | None:
    """Cheapest path from the current skill to the current cap (wowgold.profplan: products resold only as the market
    absorbs them, the rest vendored; mats at what they sell for, your own ore too)."""
    from . import profplan
    info = chars.get(char, {}).get(prof)
    if not info:
        return None
    pl = profplan.plan(con, addons, chars, char, prof, target=info.get("max") or 0)
    if not pl:
        return None
    spd = A.current_prices(con).set_index("item_id")["DBRegionSoldPerDay"].to_dict()
    path = [(x["name"] or str(x["item"]), x["n"], (spd.get(x["item"]) or 0)) for x in pl["path"]]
    sell_days = max((n / max(v * profplan.ABSORB_SHARE, 0.5) for _, n, v in path), default=0)
    return {"char": char, "prof": prof, "from": pl["from"], "to": pl["to"], "cap": info.get("max"), "capital": pl["capital"],
            "net_cost": pl["net"], "path": path, "sell_days": min(sell_days, profplan.HORIZON_DAYS),
            "new_recipes": sum(1 for t in pl["training"] if "recipe" in t)}


def opt_investments(con, addons: str, chars: dict, char: str, budget: float) -> list[Option]:
    out = []
    m = A.crafting_margins(con, addons, chars)
    for prof in chars.get(char, {}):
        if prof in ("Mining", "Skinning", "Herbalism", "Fishing", "Cooking", "First Aid"):
            continue   # gathering, and the secondary professions: not what this list is for (as the Smithing tab)
        inv = profession_investment(con, addons, chars, char, prof)
        if not inv or inv["to"] <= inv["from"]:
            continue
        # what becomes craftable up to the next caps (profitable, liquid-ish), per day
        unlock = m[(m["profession"] == prof) & (m["profit"] > 0) & ~m["thin_market"] & m["required_skill"].notna()
                   & (m["required_skill"] > inv["from"]) & (m["required_skill"] <= inv["cap"] + 75)]
        unlock = unlock.assign(perday=unlock["profit"] * unlock["region_sold_per_day"].fillna(0).clip(upper=20) * 0.1)
        top = unlock.sort_values("perday", ascending=False).head(3)
        unlock_txt = ", ".join(f"{r.name} (+{A.money(r.profit)}, {r.region_sold_per_day or 0:.0f}/day)" for r in top.itertuples())
        path_txt = ", ".join(f"{n} x{c}" for n, c, _ in inv["path"])
        net = inv["net_cost"]
        affordable = inv["capital"] <= budget
        verdict = "consider" if affordable and net <= inv["capital"] * 0.2 else "not yet"
        why = (f"{prof} {inv['from']} -> {inv['to']}: ~{A.money(inv['capital'])} of mats up front, "
               f"{'profit' if net < 0 else 'net cost'} ~{A.money(abs(net))} after reselling the products "
               f"(path: {path_txt}; selling them takes ~{inv['sell_days']:.0f} days at a modest share of the market).")
        if not affordable:
            why += (f" Not yet: you'd need ~{A.money(inv['capital'])} of working capital. Until then, ore and mats you hold "
                    f"earn more sold than spent on skill-ups that only break even.")
        if unlock_txt:
            why += f" Unlocks soon after: {unlock_txt}."
        # no gold/hour: the return arrives over the days it takes to sell the products
        out.append(Option(f"invest:{prof}", f"Level {prof} to {inv['to']} as an investment", gold=-net,
                          hours=None, capital=inv["capital"],
                          confidence="market", verdict=verdict, why=why,
                          steps=[f"{prof}: craft {path_txt}" if affordable else f"{prof}: revisit when you have ~{A.money(inv['capital'])}"]))
    return out


def opt_flips(con, budget: float, min_per_day: float = 20, limit: int = 8) -> Option | None:
    """Listings in the latest API snapshot priced well below what the item actually sells for region-wide."""
    p = A.current_prices(con).set_index("item_id")
    ref = p[["DBRegionSaleAvg", "DBMarket", "DBRegionSoldPerDay", "name"]].dropna(subset=["DBRegionSaleAvg"])
    ref = ref[ref["DBRegionSoldPerDay"] >= min_per_day]
    if ref.empty:
        return None
    # commodities only: gear shares an item id across random suffixes ("of the Monkey"), so one price doesn't fit
    lst = pd.read_sql_query("SELECT item_id, quantity, unit_price FROM ah_last_listings WHERE house_id=? AND kind='commodities' "
                            "AND unit_price IS NOT NULL",
                            con, params=(A.HOUSE_ID,))
    lst = lst[lst["item_id"].isin(ref.index)]
    if lst.empty:
        return None
    lst = lst.join(ref, on="item_id")
    # current median from the latest snapshot: in a deflating week-one economy yesterday's averages sit above
    # today's prices, so judging "cheap" against them alone would buy into a falling market
    med = pd.read_sql_query("""SELECT s.item_id, s.median_unit FROM ah_item_stats s WHERE s.snapshot_id =
                               (SELECT MAX(snapshot_id) FROM ah_snapshots WHERE house_id=? AND kind='commodities')""",
                            con, params=(A.HOUSE_ID,)).set_index("item_id")["median_unit"]
    lst["median_now"] = lst["item_id"].map(med)
    lst["resale"] = lst[["DBRegionSaleAvg", "DBMarket", "median_now"]].min(axis=1) * (1 - A.AH_CUT)
    lst["margin"] = lst["resale"] - lst["unit_price"]
    lst = lst[(lst["margin"] > 0) & (lst["unit_price"] <= 0.7 * lst["resale"] / (1 - A.AH_CUT))]
    if lst.empty:
        return None
    lst = lst.sort_values("margin", ascending=False)
    spent, gain, picks = 0.0, 0.0, {}
    for r in lst.itertuples():
        cost = r.unit_price * r.quantity
        if spent + cost > budget:
            continue
        spent += cost
        gain += r.margin * r.quantity
        k = picks.setdefault(r.item_id, [r.name, 0, r.unit_price])
        k[1] += r.quantity
        k[2] = max(k[2], r.unit_price)
        if len(picks) >= limit:
            break
    if not picks:
        return Option("flip", "Flip underpriced listings", gold=None, hours=0.5, capital=float(lst.iloc[0]["unit_price"]),
                      confidence="market", verdict="not yet",
                      why=f"{len(lst)} underpriced listings exist, but none fit your budget of {A.money(budget)}.")
    names = ", ".join(f"{n} x{q}" for n, q, _ in picks.values())
    return Option("flip", "Flip underpriced listings", gold=gain, hours=0.5, capital=spent, confidence="market",
                  verdict="consider",
                  why=(f"From the last hourly AH snapshot: {names}. Buy for {A.money(spent)}, resell at the region sale "
                       f"price for ~{A.money(gain)} after the cut. Listings may already be gone, and week-one prices are falling, "
                       f"so only flip what sells fast; the AH panel's Flip tab checks each one live first."),
                  steps=[f"Goldfang AH panel > Flip: {names}"])


def goal_character(con, goal: dict, ruleset: str | None = None) -> str | None:
    """Whose goal it is: [goal] character in wowgold.toml, else your highest-level character. With `ruleset`, one on
    that ruleset (2026-11-27, wowgold.rulesets: each ruleset's characters work toward their own): the goal's character
    if it's there, else that ruleset's highest-level character (None if it has none)."""
    from . import rulesets as R
    known = R.by_character(con) if ruleset is not None else {}
    here = lambda c: ruleset is None or known.get(c, R.NORMAL) == ruleset
    if goal.get("character") and here(goal["character"]):
        return goal["character"]
    lv = levels(con)
    return next((c for c in sorted(lv, key=lambda c: -lv[c]) if here(c)), None)


CLASS_MOUNT_40 = {"PALADIN": "Warhorse", "WARLOCK": "Felsteed"}


def class_goal(goal: dict, cls: str | None, con=None) -> dict:
    """A mount goal at a level whose mount the goal character's class quests give (goldmethods.quest_rides: Paladins and
    Warlocks, 2026-12-08, the owner: "yes do both"): no mount money at 40 (the Warhorse and Felsteed quests cost
    nothing; the training on the way is still added, with_class_training), and at 60 what the class mount's quest chain
    costs at today's prices instead of the riding (goldmethods.class_mount_cost). classQuest: the mount it gives."""
    from .goldmethods import CLASS_MOUNT, class_mount_cost, quest_rides
    lvl, c = goal.get("level"), str(cls or "").upper()
    name = str(goal.get("name") or "").lower()
    # (a mount goal, or the next-goal idea named for the class mount, "Charger at 60": its cost kept current too)
    mount = "mount" in name or (c in CLASS_MOUNT and name.startswith(CLASS_MOUNT[c]["name"].lower()))
    if not (lvl and mount and quest_rides(c, lvl)):
        return goal
    if lvl < 60:
        return dict(goal, target=0, class_quest=CLASS_MOUNT_40.get(c, "class mount"))
    price = lambda _i: None  # noqa: E731
    if con is not None:
        try:
            col = A.current_prices(con).set_index("item_id")["price"]
            price = lambda i: (float(col[i]) if i in col.index and col[i] == col[i] else None)  # noqa: E731
        except Exception:  # noqa: BLE001  (no prices yet: the quests' own gold alone)
            pass
    cost = class_mount_cost(c, price)
    return dict(goal, target=cost[0], class_quest=CLASS_MOUNT[c]["name"], class_quest_unpriced=len(cost[1])) if cost else goal


def with_class_training(status: dict, addons: str | None, cls: str | None, goal: dict, con=None) -> dict:
    """Add the goal character's required class spells (levels after the current one up to the goal level) to the
    target: the mount alone understates what you need. Optional spells are reported but not added."""
    from . import gamedata as G
    lvl = status.get("level")
    if not (addons and cls and lvl):
        return status
    req, opt = G.training_cost(con, addons, cls, int(lvl) + 1, goal["level"])
    if not (req or opt):
        return status
    target = goal["target"] + req
    left = max(0.0, target - status["total"])
    hours = status.get("hours_to_level")
    return dict(status, cls=cls, training=req, training_optional=opt, target_total=target, remaining=left,
                pct=min(1.0, status["total"] / target) if target > 0 else 1.0, need_gph=left / hours if hours else None)


def projection(con, owner: str, status: dict, chars: dict, addons: str) -> dict:
    """Are you on track? Gold at the goal level if you keep earning what you earn out in the world now, and how many
    hours of dedicated farming (the owner's best gathering option) would cover any shortfall."""
    r = field_rate(con, owner)
    mine = opt_mining(con, owner, chars, addons) if addons else None
    farm = mine.gph if mine and mine.gph and mine.gph > 0 else None
    out = {"rate": r["gph"] if r else None, "rate_hours": r["hours"] if r else 0.0, "farm_gph": farm}
    hours = status.get("hours_to_level")
    if r and hours:
        target = status.get("target_total", status["target"])
        out["projected"] = status["total"] + r["gph"] * hours
        short = target - out["projected"]
        out["short"] = max(0.0, short)
        out["topup_hours"] = short / farm if farm and short > 0 else 0.0
    return out


def advise(con, addons: str, chars: dict, char: str, goal: dict = GOAL_DEFAULT, reserve: float = 1000,
           classes: dict | None = None, reserved: dict | None = None) -> dict:
    # One goal for the account (e.g. Tarn's mount): every character's gold counts, the goal character's level
    # sets the timeline. Alts get their own money-making options but no "level to 40" requirement.
    # 2026-11-27: one per ruleset (wowgold.rulesets, the owner: another ruleset's characters are hidden entirely): its own
    # goal character and only its characters' gold; nothing crosses rulesets
    from . import rulesets as R
    known = R.by_character(con)
    ruleset = R.of(con, char, known)
    owner = goal_character(con, goal, ruleset) or char
    goal = class_goal(goal, (classes or {}).get(owner), con)
    status = with_class_training(dict(goal_status(con, owner, goal, ruleset, reserved), owner=owner, ruleset=ruleset), addons,
                                 (classes or {}).get(owner), goal, con)
    status.update(projection(con, owner, status, chars, addons))
    if char == owner and addons:
        from . import activity
        lv = leveling(con, owner, goal["level"]) or {}
        gold_left = status.get("target_total", status["target"]) - status["total"]
        try:
            # (the XP left weighed by level, leveling's: a mode's hours are hours_rising's at its rate)
            status["plan"] = activity.plan_for(con, owner, chars, addons, lv.get("xp_left_now") or 0, gold_left,
                                              goal_level=goal["level"])
        except Exception as e:  # noqa: BLE001  the route is advice; never break the rest
            status["plan"] = {"error": f"{type(e).__name__}: {e}"}
    gold_char = next((r[0] for r in con.execute(
        "SELECT copper FROM gold_observations WHERE character=? ORDER BY observed_at DESC LIMIT 1", (char,))), 0)
    budget = max(0.0, (gold_char or 0) - reserve)
    opts: list[Option] = []
    for fn in (lambda: opt_sell_inventory(con, char), lambda: opt_mining(con, char, chars, addons),
               lambda: opt_level(con, char, goal) if char == owner else None, lambda: opt_flips(con, budget)):
        o = fn()
        if o:
            opts.append(o)
    # any character on this ruleset: training is cheap and unblocks skill-ups
    opts += opt_training(con, {c: v for c, v in chars.items() if known.get(c, R.NORMAL) == ruleset}, addons)
    opts += opt_investments(con, addons, chars, char, budget)

    order = {"required": 0, "do": 1, "consider": 2, "not yet": 3}
    # within a verdict: money you can take right now, then cheap unblockers (training), then hourly activities
    kind = lambda o: 0 if o.key == "sell" else 1 if o.key.startswith("train") else 2
    opts.sort(key=lambda o: (order.get(o.verdict, 9), kind(o), -(o.gph or 0)))
    return {"goal": status, "budget": budget, "options": [dict(asdict(o), gph=o.gph) for o in opts],
            "xp_warnings": xp_check(con)}
