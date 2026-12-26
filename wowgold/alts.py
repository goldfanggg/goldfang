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

import math
import time

import pandas as pd

from . import analytics as A

MAIL_MIN = 500           # copper: a mail line under 5s of value isn't worth the mailbox stop
GOLD_RESERVE = 2000      # copper an alt keeps (repairs, a deposit or two)
GOLD_TRAIN_MIN = 500   # copper: a training fee this far short is worth a letter (the audit, 2026-12-22)
GOLD_MIN = 10000         # toward the goal: under a gold isn't worth a letter ("Mail 39s 52c to Cy Frost", a 57 with 900g to go)
NEAR_SKILL = 50          # points of a climb another character's mats are mailed for: past that they're sold (below)
MOUNT_LEVELS = range(25, 41)   # from here on what a character has is its own first mount's (the riding at 40)
SAVING = range(30, 41)   # saving for that mount
NEAR_MOUNT = range(35, 40)   # and close enough to it that the others' spare gold goes there before a later goal
NOT_CRAFTS = ("Mining", "Herbalism", "Skinning", "Fishing", "Cooking", "First Aid")
DEAR_RANK = 10000        # copper: a rank's fee worth weighing
MOUNT_COST = 1000000     # copper: Apprentice Riding with the mount (advisor.py's note)
BANK_LEVEL = 4
HOUR_WORTH = (3000, 5000, 13000, 25000, 50000, 100000, 200000)   # copper an hour at 0, 10, 20 ... 60 (Plan.lua's)
CRAFT_WORTH = 1.5        # minutes a craft is worth at least, to have its materials mailed
LETTER_MINS = 2.5        # ...and when they come from another character, the letter sent there and fetched here
SPELL_LEVELS = 4         # it also keeps its class spells for this many levels ahead
TRAIN_SOON = 10        # points under a cap from which the training is worth a trip: the errands and the Gold page alike
SELL_MIN = 1000          # copper per item line
SELL_MIN_PER_DAY = 5.0
VENDOR_CLOSE = 1.04        # a vendor's price this close to the AH's after its cut: the deposits make up the rest
SELL_LIMIT = 4
TRADER_DAYS = 14
RESOLD = ("flip", "hold", "snipe", "vendor", "reset")
RANK_NAMES = {150: "Journeyman", 225: "Expert", 300: "Artisan"}


def minute_worth(level: int | None) -> float:
    """copper a minute of play is worth at a level (the addon's ns.MinuteWorth, Plan.lua)"""
    lv = max(1, min(60, level or 1)) / 10
    i = min(5, int(lv))
    return (HOUR_WORTH[i] + (HOUR_WORTH[i + 1] - HOUR_WORTH[i]) * (lv - i)) / 60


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
                                "capped": cur >= cap, "soon": cur >= cap - TRAIN_SOON})
                break
    return out


def rank_waits(prof: str, level: int | None, cls: str | None, gold: float, pl: dict | None, fee: float) -> str | None:
    """why a crafting profession's dear rank isn't worth its fee yet, or None. Its skill only goes up by crafting, and
    the crafts after it cost more than they bring in, or the gold is the first mount's (2026-12-23, the advice review: 5g
    of a level 35's 12g for Artisan Enchanting, whose next 25 points cost 45g more, "do")"""
    from .goldmethods import quest_rides
    nxt = next((m for m in (pl or {}).get("milestones") or [] if (m.get("skill") or 0) > (pl.get("from") or 0)), None)
    # (gathering's Artisan: what it opens grows where level 40s go; "Train Herbalism, 5g" to a level 27 with 7g)
    if prof in ("Mining", "Herbalism", "Skinning") and fee >= DEAR_RANK and (level or 60) < NEAR_MOUNT[0] and gold < 4 * fee:
        return "Not yet: what it opens is in zones for level 40 and up. Your gold does more for you until then."
    if prof in NOT_CRAFTS or fee < DEAR_RANK or not nxt:
        return None
    left, net = gold - fee, nxt.get("net") or 0
    if net > 0 and left < net:
        return f"Not yet: the points after it, to {nxt['skill']}, cost about {A.money(net)} more than their crafts bring in."
    if level in SAVING and not quest_rides(cls, 40) and left < MOUNT_COST and (net > 0 or left < (nxt.get("capital") or 0)):
        return "Not yet: your first mount comes before it."
    return None


def keeps(con, addons: str | None, char: str, level: int | None, cls: str | None, prof_plans: dict, held: dict, value) -> tuple:
    """(copper a character keeps before its gold goes to another's goal, what for): its first mount from MOUNT_LEVELS on
    (not a class whose quest gives it), its next class spells, and the materials its own profession plans still have to
    buy. (2026-12-22, the advice review: a level 39 with 75g was told to mail 74g 80s of it, one level before the mount,
    beside a step to spend 93s on materials)"""
    from .gamedata import training_cost
    from .goldmethods import quest_rides
    out, why = GOLD_RESERVE, []
    if level in MOUNT_LEVELS and not quest_rides(cls, 40):
        out, why = out + MOUNT_COST, why + ["its mount"]
    if cls and level and BANK_LEVEL < level < 60:   # (a bank character, left at its first levels, trains nothing)
        try:
            spells = training_cost(con, addons, str(cls).upper(), int(level) + 1, int(level) + SPELL_LEVELS)[0]
        except Exception:  # noqa: BLE001  (no training data: nothing for it)
            spells = 0
        if spells:
            out, why = out + int(spells), why + ["its next spells"]
    mats, left = 0.0, dict(held)
    for pl in (prof_plans or {}).values():
        for m in pl.get("matsNow") or []:
            if not m.get("vendor"):
                i, q = int(m["item"]), int(m["qty"])
                own = min(q, left.get(i, 0))
                left[i] = left.get(i, 0) - own
                mats += (q - own) * value(i)
    if mats:
        out, why = out + int(mats), why + ["its materials"]
    return out, why


def climb_keep(plans: dict, held: dict) -> dict:
    """{item: how many} the whole of a character's climbs use, with what it holds that their mats are made from (the ore
    for the bars): not to be sold or mailed away. The addon's ns.CraftKeep, for every character (2026-12-23, the advice
    review: "Sell Iron Ore x29, Strong Flux x4" beside a climb that smelts the one and uses 61 of the other)"""
    out: dict[int, int] = {}
    for pl in (plans or {}).values():
        need, info = {}, {}
        for m in pl.get("milestones") or []:
            if (m.get("skill") or 0) > (pl.get("from") or 0):
                for x in m.get("mats") or []:
                    i = int(x["item"])
                    need[i] = need.get(i, 0) + int(x.get("qty") or 0)
                    info.setdefault(i, x)
        raws: dict[int, int] = {}

        def walk(recipes, item, qty, depth):
            r = recipes.get(item)
            for inp in (r.get("inputs") or []) if r and depth < 4 else []:
                i = int(inp["item"])
                want = int(inp.get("qty") or 1) * math.ceil(qty / (r.get("out") or 1))
                own = min(want, max(0, held.get(i, 0) - need.get(i, 0) - raws.get(i, 0)))
                if own:
                    raws[i] = raws.get(i, 0) + own
                if want > own:
                    walk(recipes, i, want - own, depth + 1)
        for i, x in info.items():
            mk, own = x.get("make") or {}, x.get("own") or {}
            way = mk if mk.get("recipes") else own if own.get("known") is not False else {}
            short = need[i] - held.get(i, 0)
            if short > 0 and not x.get("buyOver"):
                walk({int(r["item"]): r for r in way.get("recipes") or []}, i, short, 1)
        for part in (need, raws):
            for i, q in part.items():
                out[i] = out.get(i, 0) + q
    return out


def mailable(a: str | None, b: str | None) -> bool:
    """characters of these two sides ("H" / "A", None unknown) can mail each other: Forever has no mail across factions
    (2026-12-22, the product review). An unknown side counts as the same, so older data loses nothing."""
    return not (a and b and a != b)


def sides(con, chars) -> dict:
    """{char: "H" / "A" / None} (gamedata.character_faction)"""
    from .gamedata import character_faction
    return {c: character_faction(con, c) for c in chars}


def plans(con, addons: str, chars: dict, inv: pd.DataFrame, prof_plans: dict, crafts: list, prices: pd.DataFrame,
          gold: dict, owner: str | dict | None, rulesets: dict | None = None, own_use: set | None = None) -> dict:
    """{char: {"level", "gold", "trader", "ruleset", "todo": [{kind, title, sub, item?, qty?, to?, value?, fee?}]}}

    owner: the goal's character, or {ruleset: goal character}; rulesets: {char: ruleset} (wowgold.rulesets.by_character;
    a character not in it is Normal). own_use: the items never in a "Sell" line (potions, ammo, tools: yours to use)."""
    from . import skillup
    from . import rulesets as R
    from .profplan import EARN_MIN_RETURN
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

    def level_of(c):   # (the craft's makers: the lowest, whose time is worth least)
        return min((levels.get(w.strip()) or 1 for w in (c.get("who") or "").split(",") if w.strip()), default=1)

    held = {}
    if inv is not None and not inv.empty:
        h = inv[inv["location"].isin(["bags", "bank", "mail"])]
        for (char, iid, loc), q in h.groupby(["character", "item_id", "location"])["quantity"].sum().items():
            held.setdefault(char, {}).setdefault(int(iid), {})[loc] = int(q)

    # who needs what: the next stretch of each profession plan (below, by its milestones; matsNow, to the profession's cap,
    # for a plan without them), then the plan's crafts
    need: dict[tuple[str, int], int] = {}
    why: dict[tuple[str, int], str] = {}
    gains: dict[tuple[str, int], float] = {}   # what the crafts a letter is for bring in
    for char, per in (prof_plans or {}).items():
        for prof, pl in per.items():
            for m in pl.get("matsNow") or [] if not pl.get("milestones") else []:
                if not m.get("vendor"):
                    k = (char, int(m["item"]))
                    need[k] = need.get(k, 0) + int(m["qty"])
                    why.setdefault(k, f"{prof} {pl.get('from')} to {pl.get('stretchCap') or pl.get('capNow')}")
    for c in crafts or []:
        # (nor for one that returns under a fifth of its mats, which its own page skips: "Mail Heavy Hide x10 for crafting
        # Cured Heavy Hide", "Skip: only 15% return". 2026-12-23, the advice review)
        if c.get("profit") is not None and c.get("cost") and c["profit"] < EARN_MIN_RETURN * c["cost"]:
            continue
        if c.get("profit") is not None and c["profit"] * int(c.get("suggest") or 1) < CRAFT_WORTH * minute_worth(level_of(c)):
            continue   # (their own page drops it as not worth the time: "Mail Copper Bar x9" to a 60 "for crafting Copper Modulator")
        # (one of those who can make it gets the materials, whoever holds the most of them: each got the whole lot, twice
        # the materials for one plan. 2026-12-22, the product review)
        makers = [w.strip() for w in (c.get("who") or "").split(",") if w.strip()]
        mats = [int(r["item"]) for r in c.get("reagents") or [] if not r.get("vendor")]
        for who in sorted(makers, key=lambda w: -sum(sum(held.get(w, {}).get(i, {}).values()) for i in mats))[:1]:
            for r in c.get("reagents") or []:
                if r.get("vendor"):
                    continue
                k = (who, int(r["item"]))
                need[k] = need.get(k, 0) + int(r["qty"]) * int(c.get("suggest") or 1)
                why.setdefault(k, f"crafting {c.get('name')}")
                gains[k] = gains.get(k, 0) + (c["profit"] * int(c.get("suggest") or 1) if c.get("profit") is not None else math.inf)

    everyone = set(chars) | set(levels) | set(gold) | set(held)
    climbs = {c: climb_keep(p, {i: sum(q.values()) for i, q in held.get(c, {}).items()}) for c, p in (prof_plans or {}).items()}
    stays = lambda c, i: max(need.get((c, i), 0), climbs.get(c, {}).get(i, 0))
    side = sides(con, everyone | {who for who, _ in need} | set(owners.values()))
    # (mail: the same ruleset and the same side)
    can = lambda a, b: rs(a) == rs(b) and mailable(side.get(a), side.get(b))
    # ...and what the climb's next stretch makes its mats from, held by the others: its page says "Mail from your alts: Tin
    # Ore x12 (Bank Ember)", and Bank Ember's own line was "Sell Tin Ore x12" (2026-12-23, the advice review). The stretch in
    # hand and NEAR_SKILL points, not the whole way to the cap: a level 57 with 65s was to mail 19 Mageweave Cloth to a
    # tailor of 49, who can use it from 140
    base = dict(need)
    for char, per in (prof_plans or {}).items():
        wants: dict[int, int] = {}
        pool = {}
        for c in held:
            if c == char or can(c, char):
                for i, q in held[c].items():
                    pool[i] = pool.get(i, 0) + max(0, sum(q.values()) - (0 if c == char else max(need.get((c, i), 0), climbs.get(c, {}).get(i, 0))))
        for prof, pl in per.items():
            at = pl.get("from") or 0
            nxt = [m for m in pl.get("milestones") or [] if (m.get("skill") or 0) > at]
            nxt = nxt[:1] + [m for m in nxt[1:] if m["skill"] <= at + NEAR_SKILL]
            sold = {int(x["item"]) for m in nxt for x in m.get("mats") or [] if x.get("vendor")}   # (a vendor has it: not by mail)
            for i, q in climb_keep({prof: {**pl, "milestones": nxt}}, pool).items():
                if pool.get(i) and i not in sold:
                    wants[i] = wants.get(i, 0) + q
                    need[(char, i)] = base.get((char, i), 0) + wants[i]
                    why.setdefault((char, i), f"{prof} {at} to {nxt[-1]['skill']}")
    # gold: first what another character needs for its training fees, then the rest to the goal's owner
    from .addon import character_classes
    from .profplan import trainer_ranks
    classes = character_classes(con)
    ranks = [t for t in trainable(chars, trainer_ranks(T), line_of, levels)
             if not rank_waits(t["prof"], levels.get(t["char"]), classes.get(t["char"]), int(gold.get(t["char"]) or 0),
                               ((prof_plans or {}).get(t["char"]) or {}).get(t["prof"]), t["fee"])]
    keep, keep_why = {}, {}
    for c in everyone:
        keep[c], keep_why[c] = keeps(con, addons, c, levels.get(c), classes.get(c), (prof_plans or {}).get(c),
                                     {i: sum(x.values()) for i, x in held.get(c, {}).items()}, value)
    short = {c: max(0, sum(t["fee"] for t in ranks if t["char"] == c) - int(gold.get(c) or 0)) for c in everyone}
    # (a first mount a few levels off, before a later goal: 2026-12-23, the advice review: a bank character's 10g to the
    # level 47's epic mount, with a level 38 of theirs 96g short of its first)
    from .goldmethods import quest_rides
    riders = {c: max(0, MOUNT_COST - int(gold.get(c) or 0)) for c in everyone
              if levels.get(c) in NEAR_MOUNT and not quest_rides(classes.get(c), 40) and c != owner_of(c)}
    gold_to: dict[str, list] = {}
    for char in sorted(everyone, key=lambda c: (c == owner_of(c), -int(gold.get(c) or 0))):   # alts give before the goal's owner
        spare = int(gold.get(char) or 0) - GOLD_RESERVE - (sum(t["fee"] for t in ranks if t["char"] == char))
        if char in traders or spare <= 0:
            continue
        for who in sorted(short):
            # (a few copper short is a kill or two away, not a letter from another character: "Mail 55c to Lira Ember")
            if who != char and can(char, who) and short[who] >= GOLD_TRAIN_MIN and spare >= GOLD_TRAIN_MIN:
                give = min(spare, short[who])
                gold_to.setdefault(char, []).append((who, give, "for its training"))
                short[who] -= give
                spare -= give
        spare -= keep[char] - GOLD_RESERVE   # (a training fee elsewhere may use it; a goal may not)
        for who in sorted(riders, key=lambda c: (-levels[c], c)):
            if who != char and char not in riders and can(char, who) and min(spare, riders[who]) >= GOLD_MIN:
                give = min(spare, riders[who])
                gold_to.setdefault(char, []).append((who, give, "toward its first mount at 40"))
                riders[who] -= give
                spare -= give
        goal_owner = owner_of(char)
        if goal_owner and char != goal_owner and spare >= GOLD_MIN and can(char, goal_owner):
            # (one sum to one character: "25s 50c, 78g 68s" in one letter)
            mine = gold_to.setdefault(char, [])
            train = next((x for x in mine if x[0] == goal_owner), None)
            if train:
                mine[mine.index(train)] = (goal_owner, train[1] + spare, "for its training and toward the goal")
            else:
                mine.append((goal_owner, spare, "toward the goal"))
    # materials for another character: only what it doesn't hold itself, each lot from one character and never twice (a
    # bank mailed 134 Linen Cloth and 18 Wool Cloth to one that held 55 and 59: 2026-12-22, the advice review), and what a
    # character's own plans need stays with it (2026-12-15, the owner: "why would I mail my cloth to a char with first aid
    # when I have tailoring?"). A trader gives first, then who holds the most
    letters: dict[str, list] = {}
    mailed: dict[tuple[str, int], int] = {}
    total = lambda c, i: sum(held.get(c, {}).get(i, {}).values())
    for (who, iid), qty in sorted(need.items(), key=lambda kv: -kv[1] * value(kv[0][1])):
        lack = qty - total(who, iid)
        for char in sorted(everyone, key=lambda c: (c not in traders, -total(c, iid), c)):
            if lack <= 0:
                break
            if char == who or not can(char, who) or not total(char, iid):
                continue
            q = min(lack, total(char, iid) - mailed.get((char, iid), 0) - stays(char, iid))
            if q <= 0 or q * value(iid) < MAIL_MIN:
                continue
            # (a letter for a craft takes your time on both characters: "Mail Raw Brilliant Smallfish x7, for crafting Fish
            # Bowl", +1s 8c a bowl. 2026-12-23, the advice review)
            # (what your time brings in is your best character's: a bank's level 1 is still you)
            if why[(who, iid)].startswith("crafting ") and gains.get((who, iid), 0) < LETTER_MINS * minute_worth(
                    max(levels.get(c) or 1 for c in everyone if c == who or can(c, who))):
                continue
            mailed[(char, iid)] = mailed.get((char, iid), 0) + q
            lack -= q
            letters.setdefault(char, []).append((who, iid, q))
    # ...and what another's climb uses further on, kept where it is till then: a bank's lines read "Sell Wool Cloth x48, Silk
    # Cloth x62" with a First Aid climb of 57 to 225 on another character that uses 256 and 70 of them. (2026-12-24, the
    # play review; the owner: "I buy a lot of mats that it later tells me to post and then at some point I'll need it")
    holds: dict[str, list] = {}
    held_for: dict[tuple[str, int], int] = {}
    for who, wanted in sorted(climbs.items()):
        cheap = {int(x["item"]) for pl in ((prof_plans or {}).get(who) or {}).values() for m in pl.get("milestones") or []
                 for x in m.get("mats") or [] if x.get("vendor")}
        for iid, qty in sorted(wanted.items()):
            lack = qty - total(who, iid) - sum(q for ls in letters.values() for w, i, q in ls if (w, i) == (who, iid))
            for char in sorted(everyone, key=lambda c: (-total(c, iid), c)):
                if lack <= 0 or iid in cheap:
                    break
                if char == who or not can(char, who):
                    continue
                q = min(lack, total(char, iid) - mailed.get((char, iid), 0) - stays(char, iid) - held_for.get((char, iid), 0))
                if q > 0:
                    prof = next((p for p, pl in ((prof_plans or {}).get(who) or {}).items() if iid in climb_keep({p: pl}, {})), None)
                    held_for[(char, iid)] = held_for.get((char, iid), 0) + q
                    lack -= q
                    holds.setdefault(char, []).append({"item": iid, "qty": q, "to": who, "prof": prof or "crafting"})
    try:
        vendor = A.vendor_sells(con, addons)
    except Exception:  # noqa: BLE001  (no item data: the AH's price alone)
        vendor = {}
    out = {}
    for char in sorted(everyone):
        todo = []
        for t in sorted(ranks, key=lambda x: not x["capped"]):
            if t["char"] == char and t["soon"]:
                todo.append({"kind": "train", "title": f"Train {RANK_NAMES.get(t['new_cap'], '')} {t['prof']}".replace("  ", " "),
                             "sub": f"Cap {t['cap']} to {t['new_cap']}" + (": you're capped, skill-ups are being lost" if t["capped"] else ""),
                             "prof": t["prof"], "fee": t["fee"], "urgent": t["capped"]})
        mine = held.get(char, {})
        for who, iid, q in letters.get(char, []):
            where = " (in the bank)" if mine[iid].get("bank", 0) >= q and not mine[iid].get("bags") else ""
            todo.append({"kind": "mail", "title": f"Mail {names.get(iid, f'item {iid}')} x{q} to {who}",
                         "sub": f"For {why.get((who, iid), 'a craft')}{where}", "item": iid, "qty": q, "to": who,
                         "value": int(q * value(iid))})
        g = int(gold.get(char) or 0)
        for who, give, why_ in gold_to.get(char, []):
            todo.append({"kind": "gold", "title": f"Mail {A.money(give)} to {who}",
                         "sub": f"{why_.capitalize()}; keeps {A.money(keep[char])} here"
                                + (f" for {' and '.join(filter(None, [', '.join(keep_why[char][:-1]), keep_why[char][-1]]))}" if keep_why[char] else ""),
                         "to": who, "value": give, "keep": keep[char], **({"goal": True} if why_.startswith("toward") else {})})
        sells = []
        for iid, locs in mine.items():
            # (what's over its own needs and what it mails: it never sold a thing any character needed one of)
            q = sum(locs.values()) - mailed.get((char, iid), 0) - stays(char, iid) - held_for.get((char, iid), 0)
            # ("Sell Healing Potion x36" here, "kept for you to use" on every other page: 2026-12-23, the advice review)
            if q <= 0 or (own_use and iid in own_use):
                continue
            s = spd.get(iid)
            v = q * value(iid) * (1 - A.AH_CUT)
            if s != s or s is None or s < SELL_MIN_PER_DAY or v < SELL_MIN:
                continue
            where = " (in the bank)" if locs.get("bank", 0) >= q else " (in the mailbox)" if locs.get("mail", 0) >= q else ""
            # (a vendor gives as much: its own page says so. 2026-12-23, "Sell Khadgar's Whisker x20, on the AH")
            if (vendor.get(iid) or 0) * VENDOR_CLOSE >= value(iid) * (1 - A.AH_CUT):
                sells.append({"kind": "sell", "title": f"Sell {names.get(iid, f'item {iid}')} x{q}", "item": iid, "qty": q,
                              "sub": f"To a vendor, who pays as much as the AH{where}", "value": int(q * vendor[iid])})
                continue
            sells.append({"kind": "sell", "title": f"Sell {names.get(iid, f'item {iid}')} x{q}", "sub": f"On the AH{where}",
                          "item": iid, "qty": q, "value": int(v)})
        sells.sort(key=lambda x: -x["value"])
        todo += sells[:SELL_LIMIT]
        out[char] = {"level": levels.get(char), "gold": g if gold.get(char) is not None else None, "trader": char in traders and char != owner_of(char),
                     "ruleset": rs(char), "todo": todo, **({"holds": holds[char]} if holds.get(char) else {}),
                     "profs": {p: f"{i['rank']}/{i['max']}" for p, i in (chars.get(char) or {}).items() if i.get("rank") is not None}}
    return out
