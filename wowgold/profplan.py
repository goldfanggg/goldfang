"""A crafting profession as an investment (built for Blacksmithing on Tarn Ember; works for any crafting profession).

Two questions, answered from your realm's prices and SkillUpForever's recipe data:

1. What does it cost to level, realistically? The cheapest path skill point by skill point (the recipe with the lowest
   expected cost per point: its mats, minus what the product brings back, over the chance of a skill-up), with:
   * mats at what they sell for (your own ore too: using it means not selling it), vendor mats at the vendor price;
   * products resold at the AH only as many as the market absorbs (ABSORB_SHARE of a day's region sales, over
     HORIZON_DAYS); the rest go to a vendor. The old calculator resold everything, so it planned 132 Bronze
     Shortswords for a market that buys a handful a day;
   * the trainer's rank fees at each cap (Expert, Artisan), and the character level each rank needs: the path stops
     where your level does.
2. What does it earn once there? Every recipe that makes a profit at what its product sells for, with the skill it
   needs and how many a week the market takes, so "profit per craft" comes with "how many you can sell".
"""
from __future__ import annotations

import math

from . import analytics as A

ABSORB_SHARE = 0.10      # your share of a day's region-wide sales of a product
HORIZON_DAYS = 7         # sold over about a week; beyond that it's a vendor sale
MILESTONES = (125, 150, 200, 225, 250, 300)
EARN_MIN_PROFIT = 500    # copper per craft: smaller isn't a reason to level
EARN_LIMIT = 8


def _sale(p, vbuy):
    """f(item) -> copper it sells for: the vendor's price for vendor mats, else min(price, region sale price)."""
    def f(i):
        if vbuy.get(i):
            return float(vbuy[i])
        if i not in p.index:
            return None
        r = p.loc[i]
        price, sale = r["price"], r["DBRegionSaleAvg"]
        if price != price or not price:
            return None
        return float(min(price, sale)) if sale == sale and sale else float(price)
    return f


def _chance(th, skill):
    if not th:
        return 0.0
    _o, y, _g, gr = th
    if skill >= gr:
        return 0.0
    return 1.0 if skill < y else (gr - skill) / (gr - y)


def plan(con, addons: str, chars: dict, char: str, prof: str, level: int | None = None, target: int = 300) -> dict | None:
    from . import skillup
    T, R = A._skillup(addons)
    line = {v: k for k, v in skillup.SKILL_LINES.items()}.get(prof)
    info = chars.get(char, {}).get(prof)
    if not info or line is None or info.get("rank") is None:
        return None
    th = T.get("Thresholds") or {}
    fees = {int(k): v for k, v in (T.get("TrainerFees") or {}).items()}
    ranks = sorted((T.get("TrainerRanks") or {}).get(line) or [], key=lambda r: r[0])   # [cap, fee, skill, level]
    vbuy, vsell = A.vendor_prices(addons)
    p = A.current_prices(con).set_index("item_id")
    sale = _sale(p, vbuy)
    names = p["name"].to_dict()
    spd = {k: v for k, v in p["DBRegionSoldPerDay"].to_dict().items() if v == v}

    recipes = {}
    for sp, r in R.items():
        if r["skill_line"] != line or not r["output"]:
            continue
        cost, ok = 0.0, True
        for i, q in r["reagents"]:
            c = sale(i)
            if c is None:
                ok = False
                break
            cost += c * q
        if not ok:
            continue
        item, q = r["output"]
        recipes[sp] = {"item": item, "q": q, "cost": cost, "sale": sale(item), "vendor": (vsell.get(item) or 0),
                       "absorb": max(0, int((spd.get(item) or 0) * ABSORB_SHARE * HORIZON_DAYS)), "th": th.get(sp),
                       "fee": fees.get(sp)}

    # mats this character can make in another profession (a Miner smelts Bronze Bar): the cheaper of buying and making
    other = {}
    for p2, inf2 in chars.get(char, {}).items():
        if p2 == prof:
            continue
        for s in inf2.get("spells") or []:
            r2 = R.get(s)
            if r2 and r2.get("output"):
                other.setdefault(r2["output"][0], (p2, r2["reagents"], r2["output"][1]))

    def route(i, depth=0):
        """The cheapest way to get one `i`: (cost, {item to buy: qty per one i}, [items you make, in order]).
        Buying it, or making it from its inputs, each got the cheapest way (Bronze Bar: buy it, or smelt Copper and
        Tin Bars, each bought or smelted from ore)."""
        direct = sale(i)
        best = (direct, {i: 1.0}, []) if direct is not None else None
        m = other.get(i)
        if m and depth <= 2:
            prof2, reag, made_q = m
            cost, leaves, crafts = 0.0, {}, []
            for j, q in reag:
                rj = route(j, depth + 1)
                if rj is None:
                    return best
                cost += rj[0] * q
                for k, v in rj[1].items():
                    leaves[k] = leaves.get(k, 0) + v * q / made_q
                crafts += [c for c in rj[2] if c not in crafts]
            cost /= made_q
            if best is None or cost < best[0] - 1e-9:
                best = (cost, leaves, crafts + [i])
        return best

    def mat_info(i, qty):
        price = sale(i)
        out = {"item": i, "name": names.get(i), "qty": int(math.ceil(qty)), "vendor": bool(vbuy.get(i)),
               "price": int(price) if price is not None else None}
        r = route(i)
        if r and r[2]:
            out["make"] = {"prof": other[i][0], "cost": int(round(r[0])),
                           "crafts": [{"item": c, "name": names.get(c)} for c in r[2]],
                           # each made item's recipe, so the game can count bars already part-made (Copper Bar in your bags)
                           "recipes": [{"item": c, "out": other[c][2], "inputs": [{"item": j, "qty": q} for j, q in other[c][1]]}
                                       for c in r[2]],
                           "buy": [{"item": k, "name": names.get(k), "per": round(v, 4), "price": int(round(sale(k))),
                                    "vendor": bool(vbuy.get(k))} for k, v in r[1].items()]}
        return out

    known = set(info["spells"])
    skill, cap = info["rank"], info["max"]
    runs, seg_mats = [], {}   # this milestone's crafts in order, and its mats
    made, crafts, mats_used, seg = {}, {}, {}, {}
    mats_now, first_cap = {}, None   # the next stretch: up to the cap you'll be at after any rank due now
    capital = net = 0.0
    training, stop, milestones = [], None, []
    def close_milestone():
        nonlocal seg, runs, seg_mats
        # what this stretch crafts, most first
        top = sorted(seg.items(), key=lambda kv: -kv[1])[:3]
        steps = []
        for x in runs:
            rr = recipes[x["sp"]]
            n = int(math.ceil(x["n"] - 1e-9))
            steps.append({"item": rr["item"], "name": names.get(rr["item"]), "n": n, "from": x["from"], "to": x["to"], "spell": x["sp"],
                          "ah": min(n, int(round(x["ah"]))), "sale": int(rr["sale"]) if rr["sale"] else None,
                          "vendor": int(rr["vendor"]), "made": rr["q"], "learn": x["learn"],
                          "reagents": [{"item": i, "name": names.get(i), "qty": q} for i, q in R[x["sp"]]["reagents"]]})
        milestones.append({"skill": skill, "capital": int(capital), "net": int(net),
                           "crafts": [{"name": names.get(recipes[k]["item"]), "n": int(math.ceil(v))} for k, v in top],
                           "steps": steps,
                           "mats": sorted((mat_info(i, q) for i, q in seg_mats.items() if q >= 0.5), key=lambda m: -m["qty"])})
        seg, runs, seg_mats = {}, [], {}

    while skill < min(target, 300):
        if skill >= cap:
            nxt = next((r for r in ranks if r[0] > cap), None)
            if not nxt:
                stop = "no higher rank to train"
                break
            new_cap, fee, need_skill, need_level = nxt
            if level is not None and level < need_level:
                stop = f"the next rank (to {new_cap}) needs level {need_level}"
                break
            training.append({"cap": new_cap, "fee": fee, "level": need_level})
            capital += fee
            net += fee
            cap = new_cap
            continue
        if first_cap is None:
            first_cap = cap
        best = None
        for sp, r in recipes.items():
            if sp not in known and not (r["fee"] and r["fee"][1] <= skill):
                continue
            ch = _chance(r["th"], skill)
            if ch <= 0:
                continue
            n = made.get(sp, 0)
            back = (r["sale"] * (1 - A.AH_CUT) if r["sale"] and n < r["absorb"] else r["vendor"]) * r["q"]
            learn = r["fee"][0] if sp not in known else 0
            per_point = (r["cost"] - back) / ch + learn
            if best is None or per_point < best[0]:
                best = (per_point, sp, ch, back, learn)
        if not best:
            stop = f"no recipe gives skill-ups at {skill} (a recipe from a drop or quest may be needed)"
            break
        _, sp, ch, back, learn = best
        r = recipes[sp]
        if not (runs and runs[-1]["sp"] == sp):
            runs.append({"sp": sp, "from": skill, "n": 0.0, "ah": 0.0, "learn": 0})
        run = runs[-1]
        run["n"] += 1 / ch
        run["to"] = skill + 1
        if r["sale"] and made.get(sp, 0) < r["absorb"]:
            run["ah"] += 1 / ch
        if learn:
            run["learn"] = learn
            known.add(sp)
            capital += learn
            net += learn
            training.append({"recipe": names.get(recipes[sp]["item"]) or str(sp), "fee": learn})
        capital += r["cost"] / ch
        net += (r["cost"] - back) / ch
        made[sp] = made.get(sp, 0) + 1 / ch
        crafts[sp] = crafts.get(sp, 0) + 1 / ch
        seg[sp] = seg.get(sp, 0) + 1 / ch
        for i, q in R[sp]["reagents"]:
            mats_used[i] = mats_used.get(i, 0) + q / ch
            seg_mats[i] = seg_mats.get(i, 0) + q / ch
            if cap == first_cap:
                mats_now[i] = mats_now.get(i, 0) + q / ch
        skill += 1
        if skill in MILESTONES or skill >= min(target, 300):
            close_milestone()

    if seg:
        close_milestone()   # stopped between milestones (a cap, a level): the crafts up to there

    path = [{"item": recipes[sp]["item"], "name": names.get(recipes[sp]["item"]), "n": int(math.ceil(n))}
            for sp, n in crafts.items() if n >= 0.5]
    mats = sorted(({"item": i, "name": names.get(i), "qty": int(math.ceil(q)), "vendor": bool(vbuy.get(i))}
                   for i, q in mats_used.items() if q >= 0.5), key=lambda m: -m["qty"])
    now = sorted(({"item": i, "name": names.get(i), "qty": int(math.ceil(q)), "vendor": bool(vbuy.get(i))}
                  for i, q in mats_now.items() if q >= 0.5), key=lambda m: -m["qty"])
    return {"char": char, "prof": prof, "from": info["rank"], "capNow": info["max"], "to": skill, "cap": cap, "level": level, "stop": stop,
            "capital": int(capital), "net": int(net), "training": training, "path": path, "mats": mats[:10], "matsNow": now[:10],
            "stretchCap": first_cap,
            "milestones": milestones, "earn": earnings(recipes, names, spd)}


def earnings(recipes: dict, names: dict, spd: dict) -> list:
    """Recipes that make EARN_MIN_PROFIT+ per craft at what the product sells for: [{item, name, skill, profit,
    per_week, weekly, source}], best weekly first. skill None = no SkillUp skill data (usually a drop or quest recipe);
    per_week = what ABSORB_SHARE of the region's sales would let you sell."""
    out = []
    for sp, r in recipes.items():
        if not r["sale"]:
            continue
        profit = r["sale"] * r["q"] * (1 - A.AH_CUT) - r["cost"]
        if profit < EARN_MIN_PROFIT:
            continue
        per_week = (spd.get(r["item"]) or 0) * ABSORB_SHARE * 7
        if per_week < 1:
            continue
        # the skill to learn it: the trainer's, else the orange threshold (SkillUp often has 1 there), else yellow
        th, fee = r["th"], r["fee"]
        skill = (fee[1] if fee and len(fee) > 1 and fee[1] else None) or ((th[0] if th[0] > 1 else th[1]) if th else None)
        out.append({"item": r["item"], "name": names.get(r["item"]), "skill": skill,
                    "profit": int(profit), "per_week": round(per_week, 1), "weekly": int(profit * per_week),
                    "source": "trainer" if r["fee"] else "recipe"})
    out.sort(key=lambda x: -x["weekly"])
    return out[:EARN_LIMIT]
