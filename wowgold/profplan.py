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

2026-12-07, the skill-up coach (the owner: "there's actually nothing in there for cooking", and "I have loads of copper
ore in my bank. Why isn't it saying to use the materials I already have"):
   * Cooking and First Aid are planned like the crafting professions; their higher ranks come from a book (Expert) and
     a quest (Artisan), not only the trainer (SkillUp's RankBooks, RankQuests): each training entry says which (`how`);
   * a meat that drops from mobs your level is about to kill ("on your way": mobs from DROP_BEHIND under your level to
     DROP_AHEAD over it) costs what a vendor would give for it: you keep it as you go instead of buying it. Each such
     mat carries `drop` (who drops it, where) and the plan's `keep` lists them by zone for the guide's "keep it" line;
   * use what you own first (a general rule, every profession): a mat this character can make from inputs it (or an
     alt on its realm, by mail) holds gets `own`, the recipes to make it, even when buying it would be a few copper
     cheaper. Buying wins only when it saves a clear amount: more than OWN_SAVE_SHARE of what selling those inputs would
     bring and more than OWN_SAVE_MIN in all (posting the inputs, the deposit and the wait cost about that much).
     Recipes a profession teaches on its own (Smelt Copper with Mining) count as known even when no recipe scan has
     seen them (free_spells); so do those the game told Goldfang you know (IsPlayerSpell, GoldfangDB.known).
"""
from __future__ import annotations

import math

from . import analytics as A

ABSORB_SHARE = 0.10      # your share of a day's region-wide sales of a product
HORIZON_DAYS = 7         # sold over about a week; beyond that it's a vendor sale
MILESTONES = (125, 150, 200, 225, 250, 300)
EARN_MIN_PROFIT = 500    # copper per craft: smaller isn't a reason to level
EARN_LIMIT = 8
# use what you own first: buying beats making it from your own stock only when it saves more than this share of what
# the stock would sell for AND more than OWN_SAVE_MIN copper over the stretch (about a post's deposit, cut and time)
OWN_SAVE_SHARE = 0.25
OWN_SAVE_MIN = 500
# a drop is "on your way" when mobs that drop it are from DROP_BEHIND levels under you to DROP_AHEAD over you
DROP_BEHIND, DROP_AHEAD = 3, 8
DROP_MIN_RATE = 0.05     # drop_sources: mobs that drop it at least this share of kills (where Classic's rates say)
KEEP_LIMIT = 8           # drops listed in the plan's `keep`
FREE_YELLOW = 50         # free_spells: a starting recipe goes yellow by this skill
RANK_NAMES = {75: "Apprentice", 150: "Journeyman", 225: "Expert", 300: "Artisan"}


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


def free_spells(T: dict, R: dict, line: int) -> set:
    """The recipes a profession teaches on its own, with no trainer fee and no recipe item (Smelt Copper with Mining,
    Charred Wolf Meat with Cooking): known by anyone who has it, whether or not a recipe scan has seen them (Smelting
    has its own window, which may never have been opened). Only a starting recipe: learnable at 1, yellow by
    FREE_YELLOW, and an ordinary skill band (orange, yellow, green, grey apart): the data has quest, event and season
    recipes with no fee and no recipe item too, and those bands say they aren't (Dark Iron Bar is 230 all through)."""
    th = T.get("Thresholds") or {}
    paid = {int(k) for k in (T.get("TrainerFees") or {})} | {int(k) for k in (T.get("TrainerInferred") or {})}
    taught = {int(k) for k in (T.get("RecipeScrolls") or {})}
    out = set()
    for sp, r in R.items():
        t = th.get(sp)
        if r.get("skill_line") != line or not r.get("output") or not t or len(t) < 4 or sp in paid or sp in taught:
            continue
        if t[0] <= 1 and t[1] <= FREE_YELLOW and t[1] < t[2] < t[3]:
            out.add(sp)
    return out


def rank_list(T: dict, line: int, faction: str | None = None) -> list:
    """Every higher rank of a profession: [cap, fee, skill, level, how, ref] in cap order. how: "trainer", "book" (ref:
    the book's item, sold by a vendor) or "quest" (ref: the quest, your side's when `faction` is given). The trainer's
    where there's one for that cap."""
    out = {}
    for r in (T.get("TrainerRanks") or {}).get(line) or []:
        out[r[0]] = [r[0], r[1], r[2], r[3], "trainer", None]
    for r in (T.get("RankBooks") or {}).get(line) or []:   # [cap, item, price, skill, level]
        out.setdefault(r[0], [r[0], r[2], r[3], r[4], "book", r[1]])
    for r in (T.get("RankQuests") or {}).get(line) or []:  # [cap, quest, skill, level, side]
        mine = faction is not None and len(r) > 4 and r[4] == faction
        if r[0] not in out or (mine and out[r[0]][4] == "quest"):
            out[r[0]] = [r[0], 0, r[2], r[3], "quest", r[1]]
    return [out[k] for k in sorted(out)]


def drop_sources(addons: str | None, items, con=None) -> dict:
    """{item: [{npc, name, min, max, zone}]}: the ordinary mobs (not elites) that drop each item on Forever (Questie's
    drops), with their levels and zone (an area id, the quest data's); {} without the quest data. Where Classic's loot
    tables (classicdb's classic_drops) have the item, only the mobs that drop it at least DROP_MIN_RATE of kills: a
    rare drop isn't worth keeping an eye out for."""
    from . import questie as Q
    out = {}
    if not addons or not Q.available(addons):
        return out
    rates = {}
    if con is not None:
        try:
            q = ",".join(str(int(i)) for i in items) or "0"
            for npc, item, r in con.execute(f"SELECT npc, item, per_kill FROM classic_drops WHERE item IN ({q})"):
                rates.setdefault(int(item), {})[int(npc)] = r
        except Exception:  # noqa: BLE001  (no Classic data: every mob that drops it)
            rates = {}
    meta = Q._meta(addons)
    for i in items:
        rows = []
        known_rates = rates.get(int(i))
        for n in Q.drops(addons, int(i)):
            if known_rates and (known_rates.get(int(n)) or 0) < DROP_MIN_RATE:
                continue
            r = Q._row(meta, f"X-Npc-{n}-S")
            # (not an elite, not friendly to either side: Clam Meat's list has the vendors that sell it)
            if not isinstance(r, dict) or not r.get(1) or r.get(6) or r.get(13) or not isinstance(r.get(9), int) \
                    or not r.get(4):
                continue
            rows.append({"npc": int(n), "name": r.get(1), "min": int(r.get(4)), "max": int(r.get(5) or r.get(4)),
                         "zone": int(r.get(9))})
        if rows:
            out[int(i)] = rows
    return out


def _near_level(x: dict, level: int | None) -> bool:
    return level is None or (x["max"] >= level - DROP_BEHIND and x["min"] <= level + DROP_AHEAD)


def plan(con, addons: str, chars: dict, char: str, prof: str, level: int | None = None, target: int = 300,
         stock: dict | None = None, alts: dict | None = None, drops: dict | None = None,
         faction: str | None = None) -> dict | None:
    """stock: {item: qty} this character holds (bags, bank, mail); alts: {item: {character: qty}} what its alts on the
    same realm hold (mailable); drops: drop_sources() of the reagents (Cooking's meats); faction: "H" or "A" (the
    Artisan quest). Each only adds: without them the plan is as before."""
    from . import skillup
    T, R = A._skillup(addons)
    lines = {v: k for k, v in skillup.SKILL_LINES.items()}
    line = lines.get(prof)
    info = chars.get(char, {}).get(prof)
    if not info or line is None or info.get("rank") is None:
        return None
    stock, alts, drops = stock or {}, alts or {}, drops or {}
    th = T.get("Thresholds") or {}
    fees = {int(k): v for k, v in (T.get("TrainerFees") or {}).items()}
    ranks = rank_list(T, line, faction)   # [cap, fee, skill, level, how, ref]
    vbuy, vsell = A.vendor_prices(addons)
    from .goldmethods import cap_frame   # (a mat a vendor sells costs no more than that: Black Lotus at 50g)
    p = cap_frame(A.current_prices(con)).set_index("item_id")
    sale = _sale(p, vbuy)
    names = p["name"].to_dict()
    spd = {k: v for k, v in p["DBRegionSoldPerDay"].to_dict().items() if v == v}
    on_way = {i for i, rows in drops.items() if any(_near_level(x, level) for x in rows)}

    def cost_of(i):
        """what one `i` costs as a reagent: a drop on your way, what a vendor gives for it (you keep it as you go
        rather than buy it); anything else what it sells for"""
        if i in on_way and not vbuy.get(i):
            c = sale(i)
            v = float(vsell.get(i) or 0)
            return v if c is None else min(c, v)
        return sale(i)

    recipes = {}
    for sp, r in R.items():
        if r["skill_line"] != line or not r["output"]:
            continue
        cost, ok = 0.0, True
        for i, q in r["reagents"]:
            c = cost_of(i)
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

    # mats this character can make in another profession (a Miner smelts Bronze Bar): the cheaper of buying and making.
    # The recipes it knows: a recipe scan's, the game's (IsPlayerSpell, merged in by the caller) and those the
    # profession teaches on its own (free_spells)
    other = {}
    for p2, inf2 in chars.get(char, {}).items():
        if p2 == prof:
            continue
        known2 = set(inf2.get("spells") or [])
        if lines.get(p2) is not None and inf2.get("rank"):
            known2 |= free_spells(T, R, lines[p2])
        for s in sorted(known2):
            r2 = R.get(s)
            if r2 and r2.get("output"):
                other.setdefault(r2["output"][0], (p2, r2["reagents"], r2["output"][1], s))
    # ...and the trainer's recipes of those professions you're skilled enough for that no scan has seen (Smelt Tin):
    # only for using what you own, and only once the game confirms you know them (`own`'s known = false: the game asks
    # IsPlayerSpell; Goldfang records the answer, GoldfangDB.known, so the next plan has it)
    maybe = {}
    for p2, inf2 in chars.get(char, {}).items():
        if p2 == prof or lines.get(p2) is None or not inf2.get("rank"):
            continue
        for s, r2 in R.items():
            f = fees.get(s)
            if r2.get("skill_line") == lines[p2] and r2.get("output") and f and len(f) > 1 and (f[1] or 0) <= inf2["rank"] \
                    and r2["output"][0] not in other:
                maybe.setdefault(r2["output"][0], (p2, r2["reagents"], r2["output"][1], s))
    makers = {**maybe, **other}

    def route(i, depth=0):
        """The cheapest way to get one `i`: (cost, {item to buy: qty per one i}, [items you make, in order]).
        Buying it, or making it from its inputs, each got the cheapest way (Bronze Bar: buy it, or smelt Copper and
        Tin Bars, each bought or smelted from ore)."""
        direct = sale(i)
        best = (direct, {i: 1.0}, []) if direct is not None else None
        m = other.get(i)
        if m and depth <= 2:
            prof2, reag, made_q, _sp = m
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

    def owned(i):
        return (stock.get(i) or 0) + sum((alts.get(i) or {}).values())

    def own_chain(i, depth=0):
        """the items you'd make, inputs first, to turn what you own into `i` (Copper and Tin Bar, then Bronze Bar);
        [] when you own none of what goes into it"""
        m = makers.get(i)
        if not m or depth > 2:
            return []
        chain = []
        for j, _q in m[1]:
            if owned(j) <= 0:
                chain += [c for c in own_chain(j, depth + 1) if c not in chain]
        if chain or any(owned(j) > 0 for j, _q in m[1]):
            return chain + [i]
        return []

    def own_makes(i, qty):
        """(how many of `qty` your own stock makes, what selling the stock it uses would bring after the cut)"""
        pool, used = {}, {}

        def take(j, q):
            if j not in pool:
                pool[j] = owned(j)
            n = min(pool[j], q)
            pool[j] -= n
            used[j] = used.get(j, 0) + n
            return n

        def make(j, q, depth):
            got = take(j, q) if depth else 0
            m = makers.get(j)
            if got >= q or not m or depth > 2:
                return got
            _p2, reag, made_q, _sp = m
            crafts = int(math.ceil((q - got) / made_q))
            can = crafts
            for k, kq in reag:
                can = min(can, int(make(k, kq * crafts, depth + 1) // kq))
            return got + can * made_q

        n = make(i, qty, 0)
        value = sum(q * (sale(j) or 0) * (1 - A.AH_CUT) for j, q in used.items() if q > 0)
        return min(n, qty), value

    def recipe_rows(chain):
        # each made item's recipe, so the game can count bars already part-made (Copper Bar in your bags), and the
        # spell, so it can ask the game whether you know it (IsPlayerSpell)
        return [{"item": c, "out": makers[c][2], "spell": makers[c][3],
                 "inputs": [{"item": j, "qty": q} for j, q in makers[c][1]]} for c in chain]

    def mat_info(i, qty):
        price = sale(i)
        out = {"item": i, "name": names.get(i), "qty": int(math.ceil(qty)), "vendor": bool(vbuy.get(i)),
               "price": int(price) if price is not None else None}
        r = route(i)
        if r and r[2]:
            out["make"] = {"prof": other[i][0], "cost": int(round(r[0])),
                           "crafts": [{"item": c, "name": names.get(c)} for c in r[2]],
                           "recipes": recipe_rows(r[2]),
                           "buy": [{"item": k, "name": names.get(k), "per": round(v, 4), "price": int(round(sale(k))),
                                    "vendor": bool(vbuy.get(k))} for k, v in r[1].items()]}
        elif i in makers and not vbuy.get(i):
            # use what you own first: you hold ore you can smelt into these bars. Buying wins only when it clearly saves
            chain = own_chain(i)
            n, value = own_makes(i, qty) if chain else (0, 0.0)
            if n > 0 and (price is None or value - n * price <= max(OWN_SAVE_MIN, OWN_SAVE_SHARE * value)):
                out["own"] = {"prof": makers[i][0], "n": int(n), "value": int(round(value)),
                              "known": all(c in other for c in chain),
                              "crafts": [{"item": c, "name": names.get(c)} for c in chain], "recipes": recipe_rows(chain)}
        if i in drops:   # (who drops it and where: the game's "keep it as you go")
            rows = sorted(drops[i], key=lambda x: (x["min"], x["npc"]))
            zones = []
            for x in rows:
                if x["zone"] not in zones:
                    zones.append(x["zone"])
            out["drop"] = {"on": i in on_way, "mobs": [x["name"] for x in rows[:3]], "zones": zones[:3],
                           "min": min(x["min"] for x in rows), "max": max(x["max"] for x in rows)}
        return out

    known = set(info["spells"]) | free_spells(T, R, line)
    # the reagents you hold, used up as the climb goes (2026-12-08, the owner's Cooking at 75: 95 Rainbow Fin Albacore
    # and "need 32 Raw Rainbow Fin Albacore" with 57 Longjaw Mud Snapper in the bags. Each recipe was priced at what its
    # reagents cost to buy, so stock you already hold didn't count). While you hold a reagent it costs what you'd get
    # for it (after the AH's cut; a vendor's price if it doesn't sell), not what you'd pay: the recipes your stock makes
    # go first, and buying starts when it runs out
    left = {}

    def held(i):
        if i not in left:
            left[i] = float(owned(i))
        return left[i]

    def own_value(i):
        c, s2 = cost_of(i), sale(i)
        v = s2 * (1 - A.AH_CUT) if s2 is not None else float(vsell.get(i) or 0)
        return min(c, v) if c is not None else v

    def covered(sp, ch):
        return all(held(i) >= q / ch - 1e-9 for i, q in R[sp]["reagents"])

    def craft_cost(sp, ch, stocked=False):
        """over the 1/ch crafts a skill point with sp takes: (its cost to choose by: your stock at what it'd sell for
        less OWN_SAVE_SHARE, as for mats you'd make from your own stock: buying wins only when it clearly saves; the
        rest at what it costs, OWN_SAVE_SHARE more while another recipe your stock covers is there: stocked), (its
        cost to you: the stock at what it'd sell for), (the gold spent)"""
        choose = worth = spend = 0.0
        for i, q in R[sp]["reagents"]:
            need = q / ch
            mine = min(held(i), need)
            bought = (need - mine) * cost_of(i)
            choose += mine * own_value(i) * (1 - OWN_SAVE_SHARE) + bought * ((1 + OWN_SAVE_SHARE) if stocked else 1)
            worth += mine * own_value(i) + bought
            spend += bought
        return choose, worth, spend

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
            new_cap, fee, need_skill, need_level, how, ref = nxt
            if level is not None and level < need_level:
                stop = f"the next rank (to {new_cap}) needs level {need_level}"
                break
            t = {"cap": new_cap, "fee": fee, "level": need_level}
            if how != "trainer":   # (a book from a vendor, or a quest: Cooking's and First Aid's Expert and Artisan)
                t["how"] = how
                t["item" if how == "book" else "quest"] = ref
                if how == "book":
                    t["itemName"] = names.get(ref)
            t["skill"] = need_skill
            training.append(t)
            capital += fee
            net += fee
            cap = new_cap
            continue
        if first_cap is None:
            first_cap = cap
        best = None
        usable = []
        for sp, r in recipes.items():
            if sp not in known and not (r["fee"] and r["fee"][1] <= skill):
                continue
            ch = _chance(r["th"], skill)
            if ch > 0:
                usable.append((sp, r, ch))
        # (a recipe your stock covers this point, known now: buying for another must clearly save)
        stocked = any(sp in known and covered(sp, ch) for sp, _r, ch in usable)
        cands = []
        for sp, r, ch in usable:
            n = made.get(sp, 0)
            back = (r["sale"] * (1 - A.AH_CUT) if r["sale"] and n < r["absorb"] else r["vendor"]) * r["q"]
            learn = r["fee"][0] if sp not in known else 0
            choose, _worth, _spend = craft_cost(sp, ch, stocked)
            per_point = choose - back / ch + learn
            cands.append((per_point, sp, ch, back, learn))
            if best is None or per_point < best[0]:
                best = (per_point, sp, ch, back, learn)
        # Stock that goes gray soonest goes first (2026-12-08, the owner: Charred Wolf Meat and Roasted Boar Meat
        # "should have been suggested first as they wouldnt give a skill up for much longer"). Cheapest point by point
        # left a recipe your stock covered to go gray unused while one that keeps working was cooked first. So among the
        # recipes your stock covers and that are worth using at all, the one that goes gray first: worth using when
        # its points cost no more than the best way that doesn't use stock, or not clearly more (OWN_SAVE_SHARE of the
        # stock's worth a point, or OWN_SAVE_MIN over the points the stock gives before it goes gray). Stringy Wolf
        # Meat at 1s on the AH for a 25% green recipe is ~4s a point: it stays out (and `unused` says sell it)
        if best is not None:
            pick = None
            for c in cands:
                pp, sp, ch, back, learn = c
                if learn or not covered(sp, ch):
                    continue
                alt = min((o[0] for o in cands if o[1] != sp), default=None)   # (the best other way to the point)
                if alt is not None and pp > alt:
                    stock_pt = craft_cost(sp, ch)[1]   # (the stock's worth a point)
                    gray = (recipes[sp]["th"] or [None] * 4)[3] or 999
                    n = min(int(held(i) // q) for i, q in R[sp]["reagents"])
                    points = min(max(0, gray - skill), n * ch)
                    extra = pp - alt
                    if extra > OWN_SAVE_SHARE * stock_pt and extra * points > OWN_SAVE_MIN:
                        continue
                g = (recipes[sp]["th"] or [None] * 4)[3] or 999
                if pick is None or (g, pp) < pick[0]:
                    pick = ((g, pp), c)
            if pick is not None:
                best = pick[1]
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
        _choose, worth, spend = craft_cost(sp, ch)
        capital += spend
        net += worth - back / ch
        for i, q in R[sp]["reagents"]:   # (your stock used)
            left[i] = max(0.0, held(i) - q / ch)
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
    out = {"char": char, "prof": prof, "from": info["rank"], "capNow": info["max"], "to": skill, "cap": cap, "level": level,
           "stop": stop, "capital": int(capital), "net": int(net), "training": training, "path": path, "mats": mats[:10],
           "matsNow": now[:10], "stretchCap": first_cap, "milestones": milestones, "earn": earnings(recipes, names, spd),
           # every material the climb uses (mats is its top 10): what you hold of these isn't mount money (advisor's
           # net_worth, 2026-12-09); taken out before the data file is written (addon.export)
           "uses": {int(i): int(math.ceil(q)) for i, q in mats_used.items() if q >= 0.5}}
    # the drops on your way the climb uses, by zone (area id: up to 3 mob names): the guide's "keep it as you go"
    keep = []
    for i, q in sorted(mats_used.items(), key=lambda kv: -kv[1]):
        if i in on_way and q >= 0.5 and len(keep) < KEEP_LIMIT:
            zones = {}
            for x in drops[i]:
                if _near_level(x, level):
                    zs = zones.setdefault(x["zone"], [])
                    if x["name"] not in zs and len(zs) < 3:
                        zs.append(x["name"])
            keep.append({"item": i, "name": names.get(i), "need": int(math.ceil(q)), "zones": zones})
    if keep:
        out["keep"] = keep
    # your stock of this profession's reagents the climb leaves unused (2026-12-08, the owner: "now I have the meat but
    # no use for it?"): what to do with it instead: the AH, at its price after the cut, where it sells; else a vendor
    reagent_of = {}
    for sp in known:
        if sp in R and R[sp].get("skill_line") == line:
            for i, _q in R[sp]["reagents"]:
                reagent_of.setdefault(i, []).append(sp)
    unused = []
    for i in reagent_of:
        have = int(stock.get(i) or 0)
        if have <= 0 or mats_used.get(i, 0) >= have - 0.5:
            continue
        n = int(have - math.ceil(mats_used.get(i, 0) - 1e-9))   # (what's left after the steps' whole crafts)
        if n <= 0:
            continue
        price = sale(i)
        liquid = (spd.get(i) or 0) >= 1
        each = int(price * (1 - A.AH_CUT)) if price is not None and liquid else None
        unused.append({"item": i, "name": names.get(i), "qty": n, "ah": each, "vendor": int(vsell.get(i) or 0)})
    if unused:
        out["unused"] = sorted(unused, key=lambda u: -(u["ah"] or u["vendor"] or 0) * u["qty"])[:KEEP_LIMIT]
    # what your alts hold of the mats and of what you'd make them from: the game asks you to mail it over
    used = set()
    for m in milestones:
        for x in m["mats"]:
            used.add(x["item"])
            for r in ((x.get("own") or {}).get("recipes") or []) + ((x.get("make") or {}).get("recipes") or []):
                used |= {j["item"] for j in r["inputs"]}
    held = {}
    for i in sorted(used):
        v = {c: int(n) for c, n in (alts.get(i) or {}).items() if n and int(n) > 0}
        if v:
            held[i] = v
    if held:
        out["altStock"] = held
    return out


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
