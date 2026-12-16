"""What each character should do when you log in on it: the to-dos that move the goal, in one short list.

Per character (from the latest Syndicator bags/bank/mail and DataStore professions):
  * train  - a profession rank you qualify for now (TrainerRanks: skill and level), most urgent when you're capped;
  * mail   - mats this character holds that another character's profession needs: its next stretch of levelling
             (wowgold.profplan, up to the current cap) or a craft in the plan. Only MAIL_MIN+ of value per item,
             since it costs a mailbox stop on both ends;
  * gold   - gold over GOLD_RESERVE, mailed to the goal's owner, unless this character trades (it bought something
             to resell in the last TRADER_DAYS: its gold is flip capital);
  * sell   - liquid things it holds that nobody needs (SELL_MIN+ each, selling SELL_MIN_PER_DAY+ a day region-wide).

Nothing crosses rulesets (2026-11-27, wowgold.rulesets: the game refuses mail between them): mats go to a character on
the same ruleset, gold to that ruleset's goal owner, and "nobody needs it" means nobody there.
"""
from __future__ import annotations

import time

import pandas as pd

from . import analytics as A

MAIL_MIN = 500           # copper: a mail line under 5s of value isn't worth the mailbox stop
GOLD_RESERVE = 2000      # copper an alt keeps (repairs, a deposit or two)
GOLD_MIN = 2000          # don't suggest mailing less than this
SELL_MIN = 1000          # copper per item line
SELL_MIN_PER_DAY = 5.0
SELL_LIMIT = 4
TRADER_DAYS = 14
RESOLD = ("flip", "hold", "snipe", "vendor", "reset")
RANK_NAMES = {150: "Journeyman", 225: "Expert", 300: "Artisan"}


def _levels(con) -> dict:
    from .advisor import levels
    return levels(con)


def _traders(con, days: int = TRADER_DAYS) -> set:
    try:
        rows = con.execute(f"SELECT DISTINCT character FROM addon_purchases WHERE t >= ? AND source IN "
                           f"({','.join('?' * len(RESOLD))})", (int(time.time()) - days * 86400, *RESOLD)).fetchall()
    except Exception:  # noqa: BLE001  (no purchase log yet)
        return set()
    return {r[0] for r in rows}


def trainable(chars: dict, ranks_by_line: dict, line_of: dict, levels: dict) -> list:
    """[{char, prof, cap, new_cap, fee, capped}] for ranks each character qualifies for now."""
    out = []
    for char, per in chars.items():
        lvl = levels.get(char)
        for prof, info in per.items():
            cur, cap, line = info.get("rank"), info.get("max"), line_of.get(prof)
            if cur is None or cap is None or line is None:
                continue
            for new_cap, fee, req_skill, req_level in sorted(ranks_by_line.get(line, []), key=lambda r: r[0]):
                if new_cap <= cap:
                    continue
                if cur >= req_skill and (lvl is None or lvl >= req_level):
                    out.append({"char": char, "prof": prof, "cap": cap, "new_cap": new_cap, "fee": int(fee),
                                "capped": cur >= cap})
                break
    return out


def plans(con, addons: str, chars: dict, inv: pd.DataFrame, prof_plans: dict, crafts: list, prices: pd.DataFrame,
          gold: dict, owner: str | dict | None, rulesets: dict | None = None) -> dict:
    """{char: {"level", "gold", "trader", "ruleset", "todo": [{kind, title, sub, item?, qty?, to?, value?, fee?}]}}

    owner: the goal's character, or {ruleset: goal character}; rulesets: {char: ruleset} (wowgold.rulesets.by_character;
    a character not in it is Normal)."""
    from . import skillup
    from . import rulesets as R
    known = rulesets or {}
    rs = lambda c: known.get(c, R.NORMAL)
    owners = owner if isinstance(owner, dict) else ({rs(owner): owner} if owner else {})
    owner_of = lambda c: owners.get(rs(c))   # the goal's character on c's ruleset
    T, _ = A._skillup(addons)
    line_of = {v: k for k, v in skillup.SKILL_LINES.items()}
    levels = _levels(con)
    traders = _traders(con)
    price = prices["price"] if "price" in prices.columns else pd.Series(dtype=float)
    sale = prices["DBRegionSaleAvg"] if "DBRegionSaleAvg" in prices.columns else pd.Series(dtype=float)
    spd = prices["DBRegionSoldPerDay"] if "DBRegionSoldPerDay" in prices.columns else pd.Series(dtype=float)
    names = prices["name"].dropna().to_dict() if "name" in prices.columns else {}

    def value(i):
        p, s = price.get(i), sale.get(i)
        if p != p or p is None:
            return 0.0
        return float(min(p, s)) if s == s and s else float(p)

    # who needs what: the next stretch of each profession plan, then the plan's crafts
    need: dict[tuple[str, int], int] = {}
    why: dict[tuple[str, int], str] = {}
    for char, per in (prof_plans or {}).items():
        for prof, pl in per.items():
            for m in pl.get("matsNow") or []:
                if not m.get("vendor"):
                    k = (char, int(m["item"]))
                    need[k] = need.get(k, 0) + int(m["qty"])
                    why.setdefault(k, f"{prof} {pl.get('from')} to {pl.get('stretchCap') or pl.get('capNow')}")
    for c in crafts or []:
        for who in (c.get("who") or "").split(","):
            who = who.strip()
            if not who:
                continue
            for r in c.get("reagents") or []:
                if r.get("vendor"):
                    continue
                k = (who, int(r["item"]))
                need[k] = need.get(k, 0) + int(r["qty"]) * int(c.get("suggest") or 1)
                why.setdefault(k, f"crafting {c.get('name')}")

    held = {}
    if inv is not None and not inv.empty:
        h = inv[inv["location"].isin(["bags", "bank", "mail"])]
        for (char, iid, loc), q in h.groupby(["character", "item_id", "location"])["quantity"].sum().items():
            held.setdefault(char, {}).setdefault(int(iid), {})[loc] = int(q)

    everyone = set(chars) | set(levels) | set(gold) | set(held)
    ranks = trainable(chars, T.get("TrainerRanks") or {}, line_of, levels)
    # gold: first what another character needs for its training fees, then the rest to the goal's owner
    short = {c: max(0, sum(t["fee"] for t in ranks if t["char"] == c) - int(gold.get(c) or 0)) for c in everyone}
    gold_to: dict[str, list] = {}
    for char in sorted(everyone, key=lambda c: (c == owner_of(c), -int(gold.get(c) or 0))):   # alts give before the goal's owner
        spare = int(gold.get(char) or 0) - GOLD_RESERVE - (sum(t["fee"] for t in ranks if t["char"] == char))
        if char in traders or spare <= 0:
            continue
        for who in sorted(short):
            if who != char and rs(who) == rs(char) and short[who] > 0 and spare > 0:
                give = min(spare, short[who])
                gold_to.setdefault(char, []).append((who, give, "for its training"))
                short[who] -= give
                spare -= give
        goal_owner = owner_of(char)
        if goal_owner and char != goal_owner and spare >= GOLD_MIN:
            gold_to.setdefault(char, []).append((goal_owner, spare, "toward the goal"))
    out = {}
    for char in sorted(everyone):
        todo = []
        for t in sorted(ranks, key=lambda x: not x["capped"]):
            if t["char"] == char:
                todo.append({"kind": "train", "title": f"Train {RANK_NAMES.get(t['new_cap'], '')} {t['prof']}".replace("  ", " "),
                             "sub": f"Cap {t['cap']} to {t['new_cap']}" + (": you're capped, skill-ups are being lost" if t["capped"] else ""),
                             "prof": t["prof"], "fee": t["fee"], "urgent": t["capped"]})
        mine = held.get(char, {})
        mailed = {}
        for (who, iid), qty in sorted(need.items(), key=lambda kv: -kv[1] * value(kv[0][1])):
            if who == char or rs(who) != rs(char) or iid not in mine:
                continue
            # (what this character's own plans need stays here: only the rest is mailed. 2026-12-15, the owner: "why
            # would I mail my cloth to a char with first aid when I have tailoring?", 47 Linen Cloth to an alt's First
            # Aid while this character's Tailoring needed 42 for its Bolts of Linen Cloth)
            have = sum(mine[iid].values()) - mailed.get(iid, 0) - need.get((char, iid), 0)
            q = min(have, qty)
            v = q * value(iid)
            if q <= 0 or v < MAIL_MIN:
                continue
            mailed[iid] = mailed.get(iid, 0) + q
            where = " (in the bank)" if mine[iid].get("bank", 0) >= q and not mine[iid].get("bags") else ""
            todo.append({"kind": "mail", "title": f"Mail {names.get(iid, f'item {iid}')} x{q} to {who}",
                         "sub": f"For {why.get((who, iid), 'a craft')}{where}", "item": iid, "qty": q, "to": who,
                         "value": int(v)})
        g = int(gold.get(char) or 0)
        for who, give, why_ in gold_to.get(char, []):
            todo.append({"kind": "gold", "title": f"Mail {A.money(give)} to {who}",
                         "sub": f"{why_.capitalize()}; keeps {A.money(GOLD_RESERVE)} here", "to": who, "value": give,
                         "keep": GOLD_RESERVE})
        sells = []
        for iid, locs in mine.items():
            q = sum(locs.values()) - mailed.get(iid, 0)
            if q <= 0 or any(k[1] == iid and rs(k[0]) == rs(char) for k in need):
                continue
            s = spd.get(iid)
            v = q * value(iid) * (1 - A.AH_CUT)
            if s != s or s is None or s < SELL_MIN_PER_DAY or v < SELL_MIN:
                continue
            where = " (in the bank)" if locs.get("bank", 0) >= q else " (in the mailbox)" if locs.get("mail", 0) >= q else ""
            sells.append({"kind": "sell", "title": f"Sell {names.get(iid, f'item {iid}')} x{q}", "sub": f"On the AH{where}",
                          "item": iid, "qty": q, "value": int(v)})
        sells.sort(key=lambda x: -x["value"])
        todo += sells[:SELL_LIMIT]
        out[char] = {"level": levels.get(char), "gold": g, "trader": char in traders and char != owner_of(char),
                     "ruleset": rs(char), "todo": todo,
                     "profs": {p: f"{i['rank']}/{i['max']}" for p, i in (chars.get(char) or {}).items() if i.get("rank") is not None}}
    return out
