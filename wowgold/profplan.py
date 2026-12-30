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
from . import skillup as SU

ABSORB_SHARE = 0.10      # your share of a day's region-wide sales of a product
WEEK_MAKE = 70           # crafts of one thing in a week by one player, ten a day (Today.lua's LEARN_MAKE): 239 Dragonbreath Chili
                         # "+71g a week" here and "~20g 93s a week" beside Learn it (2026-12-23, the advice review)
HORIZON_DAYS = 7         # sold over about a week; beyond that it's a vendor sale
MILESTONES = (125, 150, 200, 225, 250, 300)
EARN_MIN_RETURN = 0.2    # ...nor one that returns under this of its mats: the crafting page skips it (Plan.lua's MIN_BUY_ROI)
EARN_MIN_PROFIT = 500    # copper per craft: smaller isn't a reason to level
EARN_LIMIT = 8
COOLDOWN_MAX = 600       # seconds: a recipe on a longer cooldown (a transmute, Mooncloth) isn't a way to climb
SCROLL_COMMON = 10       # a recipe item with this many on your AH now can be counted on, a drop or not
SCROLL_MIN_SPD = 0.5     # a recipe item on the AH, none listed now: bought only if the region sells this many a day
# use what you own first: buying beats making it from your own stock only when it saves more than this share of what
# the stock would sell for AND more than OWN_SAVE_MIN copper over the stretch (about a post's deposit, cut and time)
OWN_SAVE_SHARE = 0.25
OWN_SAVE_MIN = 500
# ...and your stock goes first, for the gray soonest, only while a point from it costs under STOCK_RATIO times the
# best other way's (2026-12-14: Coarse Grinding Stone at 84, ~114c a point against ~6c)
STOCK_RATIO = 3
# each craft's own cost (your time casting it, and posting what it makes), and what the AH takes counted at RESALE_SURE of
# its price (not all of it sells, and deposits are lost on what doesn't): a recipe needing many crafts a point no longer
# looks free when its product barely beats its mats (2026-12-14, the owner at 103: Copper Claymore x20 for one point
# at 5%, made from his copper bars to sell at about what the bars were worth, "surely the other way around is more
# optimal?"). Tuned on his climb from 88: 99 crafts to 150 -> 89, ~0.7g less in mats; from 103, 64 crafts
CRAFT_EFFORT = 3          # copper a craft for each level of yours: your time, ~90c a craft at 30, 30c at 10
RESALE_SURE = 0.85
# the recipes your last plan chose stay unless another is this much cheaper a point (2026-12-14, the owner: "these
# instructions are changing all the time, set a plan so I can follow it"; the hourly prices swapped Golden Rod for
# Heavy Bronze Mace mid-stretch)
STICK = 0.2
# a recipe that's only learned or sold away from your cities costs a trip too, this many minutes of your time, spread over
# the points it's good for (at most TRIP_POINTS): of two that cost about the same, the one in the city goes first
TRIP_MINS, TRIP_POINTS = 12, 25
# the trainers who are the only ones to teach something and that not every character can go to: inside a dungeon (side ""),
# or the other side's. For a companion with no quest data to read where
# they stand from
FEW_CAN_REACH = {8696: ("Henry Stern", ""), 11073: ("Annora", ""), 2818: ("Slagg", "H")}
# a drop is "on your way" when mobs that drop it are from DROP_BEHIND levels under you to DROP_AHEAD over you
DROP_BEHIND, DROP_AHEAD = 3, 8
DROP_MIN_RATE = 0.05     # drop_sources: mobs that drop it at least this share of kills (where Classic's rates say)
KEEP_LIMIT = 8           # drops listed in the plan's `keep`
FREE_YELLOW = 50         # free_spells: a starting recipe goes yellow by this skill
RANK_NAMES = {75: "Apprentice", 150: "Journeyman", 225: "Expert", 300: "Artisan"}


LATER_POINTS = 50   # what you bought is kept for recipes this many points ahead ...
LATER_LEFT = 10     # ... that stay orange or yellow for this many


def _buy(p, vbuy):
    """f(item) -> copper one costs to buy today: the vendor's price for vendor mats, else what it costs on your AH now
    (analytics buy_price: the cheapest listed, not held to a reset cap), else what it sells for. 2026-12-20, "yes switch
    the plan to today's AH prices\""""
    sale = _sale(p, vbuy)

    def f(i):
        if vbuy.get(i):
            return float(vbuy[i])
        if i in p.index and "buy_price" in p.columns:
            b = p.loc[i, "buy_price"]
            if b == b and b:
                return float(b)
        return sale(i)
    return f


def _sale(p, vbuy):
    """f(item) -> copper it sells for: min(price, region sale price), and no more than a vendor asks for one; None without
    a price. (2026-12-23, the advice review: it was the vendor's price for anything a vendor stocks, so a climb's 54 Heavy
    Dynamite counted 14s each, a goblin's price for the two he has, where the AH pays 4s: "+5g 78s" for a stretch that
    comes out about even. What a mat costs to buy is _buy's)"""
    def f(i):
        if i not in p.index:
            return None
        r = p.loc[i]
        price, sale = r["price"], r["DBRegionSaleAvg"]
        if price != price or not price:
            return None
        return float(min(price, sale if sale == sale and sale else price, vbuy.get(i) or price))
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


def trainer_ranks(T: dict) -> dict:
    """{profession line: [[cap, fee, skill, level], ...]}: the ranks a trainer teaches you. The trainers' data has Fishing's
    Artisan too, which only Nat Pagle's quest gives: a rank with a quest or a book is that, not a visit to a trainer
    (2026-12-23, the advice review: "Visit the Fishing trainer for Artisan (1g)", and no such trainer to name)"""
    out = {}
    for line, rows in (T.get("TrainerRanks") or {}).items():
        other = {r[0] for k in ("RankBooks", "RankQuests") for r in (T.get(k) or {}).get(line) or []}
        out[line] = [r for r in rows if r[0] not in other]
    return out


def rank_list(T: dict, line: int, faction: str | None = None) -> list:
    """Every higher rank of a profession: [cap, fee, skill, level, how, ref] in cap order. how: "trainer", "book" (ref:
    the book's item, sold by a vendor) or "quest" (ref: the quest, your side's when `faction` is given). The trainer's
    where there's one for that cap."""
    out = {}
    for r in trainer_ranks(T).get(line) or []:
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
         faction: str | None = None, prev: set | None = None) -> dict | None:
    """The climb (_plan's docstring). Mats the climb uses that this profession makes (Rough Grinding Stone for a
    Blacksmith's Copper Daggers and Silver Rods) are made as steps of the climb, each worth what buying it would cost up
    to the number the climb uses (2026-12-14, the owner at Blacksmithing 38: "why is it suggesting making daggers over
    the grinding stone at this level?", with 77 Rough Grinding Stones on the buy list and 156 Rough Stone on the sell
    list; making them gave skill-ups the plan didn't count). A first pass finds what the climb uses of them, the second
    plans with that credit."""
    kw = dict(level=level, target=target, stock=stock, alts=alts, drops=drops, faction=faction, prev=prev)
    first = _plan(con, addons, chars, char, prof, **kw)
    need = (first or {}).pop("_selfMats", None)
    if not need:
        return first
    second = _plan(con, addons, chars, char, prof, credit=need, **kw)
    if second is not None:
        second.pop("_selfMats", None)
    return second


def _plan(con, addons: str, chars: dict, char: str, prof: str, level: int | None = None, target: int = 300,
          stock: dict | None = None, alts: dict | None = None, drops: dict | None = None,
          faction: str | None = None, credit: dict | None = None, prev: set | None = None) -> dict | None:
    """stock: {item: qty} this character holds (bags, bank, mail); alts: {item: {character: qty}} what its alts on the
    same realm hold (mailable); drops: drop_sources() of the reagents (Cooking's meats); faction: "H" or "A" (the
    Artisan quest); prev: the spells the last plan chose (they stay unless another is STICK cheaper a point; out's
    "changed" says when one gave way). Each only adds: without them the plan is as before."""
    prev = set(prev or ())
    changed = None
    from . import gamedata as GD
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
    buy = _buy(p, vbuy)   # (what a mat costs you: today's AH; what you make sells for: sale)
    # (what the AH has never listed is named from the game's own data: "Greater Magic Wand x113, ? x2", for the Runed
    # Silver Rod the climb makes last. 2026-12-23, the advice review)
    try:
        names = {int(i): n for i, n in con.execute("SELECT item, name FROM classic_item_facts") if n}
    except Exception:  # noqa: BLE001  (a database from before it)
        names = {}
    names.update({i: n for i, n in p["name"].to_dict().items() if isinstance(n, str)})
    spd = {k: v for k, v in p["DBRegionSoldPerDay"].to_dict().items() if v == v}
    from .opportunities import unit_deposits_lost
    lost = unit_deposits_lost(con, addons, p["DBRegionSaleRate"].to_dict() if "DBRegionSaleRate" in p else {}, vsell)
    on_way = {i for i, rows in drops.items() if any(_near_level(x, level) for x in rows)}

    def cost_of(i):
        """what one `i` costs as a reagent: a drop on your way, what a vendor gives for it (you keep it as you go
        rather than buy it); anything else what it sells for"""
        if i in on_way and not vbuy.get(i):
            c = sale(i)
            v = float(vsell.get(i) or 0)
            return v if c is None else min(c, v)
        return buy(i)

    def get_for(i):
        """what selling one `i` brings: the AH's price after its cut where it sells every day, or a vendor's"""
        s, v = sale(i), float(vsell.get(i) or 0)
        return max(v, s * (1 - A.AH_CUT)) if s is not None and (spd.get(i) or 0) >= 1 else v

    def worth_of(i):
        """what using one `i` costs you, bought or not: a drop on your way is nothing to buy, and still worth what it
        sells for. (2026-12-23, the advice review: 90 Gingerbread Cookies "pay for themselves, +1g 75s" to a level 4:
        that was the 90 Small Eggs in them, 2s each on the AH)"""
        c = cost_of(i)
        return max(c, min(get_for(i), buy(i) if buy(i) is not None else float("inf"))) if c is not None and i in on_way and not vbuy.get(i) else c

    # a recipe no trainer teaches, learned from its recipe item bought from a vendor (its price) or, failing that, on the
    # AH where one sells (2026-12-20: the climb only knew trainer recipes, so Tailoring stopped at 255, Cooking at 280
    # and First Aid at 210 for a new character, "a recipe from a drop or quest may be needed"). Its price is the
    # recipe's fee; where it comes from is the recipe's `scroll`. A vendor recipe for the other faction: not this one
    # A rare one is never a step: sold only on the AH (a drop), or by vendors that have a few at a time (2026-12-26, the
    # owner on Plans: Massive Iron Axe, one at a time in Stranglethorn: "I don think the guide should route to rare
    # plans"), unless you hold its recipe item, or SCROLL_COMMON of it are on your AH (2026-12-27, the owner's yes: with no
    # drops at all Leatherworking from 1 went from 17g to 542g, and Tailoring stopped at 275). Where the climb stops for want of one, out's `carry` names it
    scrolls = {int(k): v for k, v in (T.get("RecipeScrolls") or {}).items()}
    sides = {int(k): v for k, v in (T.get("VendorPatternSides") or {}).items()}

    from .alts import minute_worth
    from .opportunities import CITIES, recipe_vendors
    vendors = recipe_vendors(con, addons, faction)
    cities = CITIES.get(faction) or CITIES["H"] | CITIES["A"]
    trip = TRIP_MINS * minute_worth(level or 30)

    def scroll_of(sp):
        """(price, skill, {item, where}, rare) for a recipe learned from a recipe item you can buy or hold, or None"""
        sc = scrolls.get(sp)
        if not sc or len(sc) < 2:
            return None
        it, req = int(sc[0]), int(sc[1] or 1)
        side = sides.get(it)
        mine = (stock.get(it) or 0) > 0
        row = p.loc[it] if it in p.index else {}
        listed = row.get("listed_qty")
        common = listed == listed and (listed or 0) >= SCROLL_COMMON
        at, always = vendors(it) if vbuy.get(it) else (None, None)
        if not (always is False and common and not mine) and vbuy.get(it) and not (side in ("A", "H") and faction in ("A", "H") and side != faction):
            # (`open`: a vendor of yours always has it, or the AH has plenty. The game lets go of a stretch it kept that counts on one without)
            return (float(vbuy[it]), req, {"item": it, "where": "vendor", **({"places": at} if at else {}),
                                           **({} if always is False else {"open": True})}, always is False and not mine)
        if it in p.index:
            price, spd_ = row.get("price"), row.get("DBRegionSoldPerDay")
            if price == price and price and ((listed == listed and (listed or 0) > 0) or (spd_ == spd_ and (spd_ or 0) >= SCROLL_MIN_SPD)):
                # (you buy one: the cheapest listed on your AH now, else what buying costs, as a mat; not what it's worth.
                # 2026-12-24, the owner, "cost doesnt match": plans at 13s 94c in the plan, 75s the cheapest on the AH)
                # (not _buy's: that's the vendor's price where one sells it, the other faction's too)
                now = next((float(v) for v in (row.get("api_min"), row.get("buy_price")) if v == v and v), float(price))
                return now, req, {"item": it, "where": "ah", **({"open": True} if common else {})}, not mine and not common
        # (one in your bags or bank, whatever it goes for)
        return (max(1.0, float(vsell.get(it) or 0)), req, {"item": it, "where": "ah"}, False) if mine else None

    known_all = set(info.get("spells") or []) | free_spells(T, R, line)
    # who teaches each trainer recipe, of your side's: {map, ...}. None: nobody known to (no list for it). One whose only
    # teachers are inside a dungeon, or the other side's, is no recipe to count on, nor one with no fee and nobody listed
    # (2026-12-26, the owner at Cooking 179, "Make Goldthorn Tea until 200", which only Henry Stern teaches, inside
    # Razorfen Downs, for a fee of 0 the game read as nothing to learn: "I don't know the skill")
    npcs = GD.npcs(addons) if addons else {}
    lists = {int(k): v for k, v in skillup._rows(T.get("TrainerSets"))}
    taught_by = {int(k): [int(n) for n in lists.get(int(v)) or []] for k, v in skillup._rows(T.get("RecipeTrainerSets"))}

    def teachers(sp):
        """(the maps they stand on, one who's inside somewhere) or None"""
        who = taught_by.get(sp)
        if not who:
            return None
        if not npcs:   # (by the few who can't be reached; the others' maps aren't known)
            sided = [n for n in who if n not in FEW_CAN_REACH or faction not in ("A", "H") or FEW_CAN_REACH[n][1] == faction]
            return (cities, None) if sided else (set(), next((n for n in who if not FEW_CAN_REACH[n][1]), None))
        return ({npcs[n]["map"] for n in who if n in npcs and (faction not in ("A", "H") or npcs[n]["side"] in (faction, "B"))},
                next((n for n in who if n not in npcs), None))

    def scroll_info(sp):
        """a recipe learned from a recipe item: {buy: {item, name, where}} ("vendor" or "ah"), else {}"""
        sc = recipes.get(sp, {}).get("scroll")
        return {"buy": {**sc, "name": names.get(sc["item"])}} if sc else {}
    recipes = {}
    for sp, r in R.items():
        if r["skill_line"] != line or not r["output"]:
            continue
        cost, ok = 0.0, True
        for i, q in r["reagents"]:
            c = worth_of(i)
            if c is None:
                ok = False
                break
            cost += c * q
        if not ok:
            continue
        item, q = r["output"]
        recipes[sp] = {"item": item, "q": q, "cost": cost, "sale": sale(item), "vendor": (vsell.get(item) or 0),
                       "lost": lost(item), "th": th.get(sp),
                       "absorb": max(0, int((spd.get(item) or 0) * ABSORB_SHARE * HORIZON_DAYS)),
                       "fee": fees.get(sp), "cd": (R[sp].get("cooldown") or 0) > COOLDOWN_MAX,
                       "cooldown": R[sp].get("cooldown") or 0}
        r1 = recipes[sp]
        if r1["fee"] is not None and sp not in known_all:
            t = teachers(sp)
            if (t is not None and not t[0]) or (t is None and not r1["fee"][0]):
                r1["fee"] = None   # (its recipe item then, if there is one)
                if t and t[1]:
                    r1["inside"] = t[1]
            else:
                r1["away"] = bool(t) and not (t[0] & cities)
                if not r1["fee"][0]:   # (free, but still to be learned: the game goes by a fee)
                    r1["fee"] = [1, *r1["fee"][1:]]
        if recipes[sp]["fee"] is None and sp not in known_all:
            sc = scroll_of(sp)
            if sc:
                recipes[sp]["fee"], recipes[sp]["scroll"], recipes[sp]["rare"] = [sc[0], sc[1]], sc[2], sc[3]
                at = sc[2].get("places")
                recipes[sp]["away"] = bool(at) and not (stock.get(sc[2]["item"]) or 0) and not any(x["map"] in cities for x in at)
            elif r1.get("inside"):   # (known of, for `carry`; never a step)
                r1["fee"], r1["rare"] = [max(1, fees[sp][0]), *fees[sp][1:]], True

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
    # ...and the profession you're levelling: a mat the climb uses that a recipe of its own you know makes (2026-12-14,
    # the owner's Blacksmithing at 36: "Why is this saying for me to buy mats that I either have myself or can craft?",
    # 79 Rough Grinding Stones to buy with 160 Rough Stone in the bank, and the Rough Stone on the sell list). After
    # the other professions', which go first
    for s in sorted(set(info.get("spells") or []) | free_spells(T, R, line)):
        r2 = R.get(s)
        if r2 and r2.get("skill_line") == line and r2.get("output") and r2["output"][0] not in other:
            other[r2["output"][0]] = (prof, r2["reagents"], r2["output"][1], s)
    makers = {**maybe, **other}

    def route(i, depth=0):
        """The cheapest way to get one `i`: (cost, {item to buy: qty per one i}, [items you make, in order]).
        Buying it, or making it from its inputs, each got the cheapest way (Bronze Bar: buy it, or smelt Copper and
        Tin Bars, each bought or smelted from ore)."""
        direct = buy(i)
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

    def full_chain(i, depth=0):
        """the items you'd make, inputs first, to make `i` from what it's made of all the way down (Copper and Tin Bar,
        then Bronze Bar), whatever you hold: the game counts what you hold when you look (2026-12-14, the owner's Silver
        Ore mined after the companion's run: Silver Bar was only a buy, as no ore was held when the plan was made)"""
        m = makers.get(i)
        if not m or depth > 2:
            return []
        chain = []
        for j, _q in m[1]:
            chain += [c for c in full_chain(j, depth + 1) if c not in chain]
        return chain + [i]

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
        return min(n, qty), value, {j: q for j, q in used.items() if q > 0 and j != i}

    def recipe_rows(chain):
        # each made item's recipe, so the game can count bars already part-made (Copper Bar in your bags), and the
        # spell, so it can ask the game whether you know it (IsPlayerSpell)
        return [{"item": c, "out": makers[c][2], "spell": makers[c][3],
                 "inputs": [{"item": j, "qty": q} for j, q in makers[c][1]]} for c in chain]

    def leaves(i):
        """what you'd buy to make one `i` from what it's made of all the way down: {item: qty}, None when one has no price.
        The game weighs these against buying `i` at the prices you check there (2026-12-22)"""
        out = {}

        def down(j, q, depth):
            m = makers.get(j)
            if depth and (not m or depth > 2 or vbuy.get(j)):
                out[j] = out.get(j, 0) + q
                return
            for k, kq in m[1]:
                down(k, q * kq / m[2], depth + 1)
        down(i, 1.0, 0)
        return out if all(buy(j) is not None for j in out) else None

    def buy_rows(got):
        return [{"item": k, "name": names.get(k), "per": round(v, 4), "price": int(round(buy(k))), "vendor": bool(vbuy.get(k))}
                for k, v in got.items()]

    own_used = {}   # (your stock the mats' own recipes use, mat_info: the climb uses it, so it isn't for sale)

    def mat_info(i, qty):
        price = buy(i)
        out = {"item": i, "name": names.get(i), "qty": int(math.ceil(qty)), "vendor": bool(vbuy.get(i)),
               "price": int(price) if price is not None else None}
        r = route(i)
        if r and r[2]:
            out["make"] = {"prof": other[i][0], "cost": int(round(r[0])),
                           "crafts": [{"item": c, "name": names.get(c)} for c in r[2]],
                           "recipes": recipe_rows(r[2]),
                           "buy": buy_rows(r[1])}
        elif i in makers and not vbuy.get(i):
            # use what you own first: you hold ore you can smelt into these bars. Buying wins only when it clearly saves
            chain = own_chain(i)
            n, value, uses = own_makes(i, qty) if chain else (0, 0.0, {})
            if not chain:
                chain = full_chain(i)   # (none held now: the recipes still, for what you pick up before you craft)
            if chain and (price is None or value - n * price <= max(OWN_SAVE_MIN, OWN_SAVE_SHARE * value)):
                for k, q in uses.items():   # (what it uses of your stock: not on the sell list, `unused`)
                    own_used[k] = own_used.get(k, 0) + q
                out["own"] = {"prof": makers[i][0], "n": int(n), "value": int(round(value)),
                              "known": all(c in other for c in chain),
                              "crafts": [{"item": c, "name": names.get(c)} for c in chain], "recipes": recipe_rows(chain)}
                raw = leaves(i) if chain == full_chain(i) else None
                if raw:
                    out["own"]["buy"] = buy_rows(raw)
            elif chain and n > 0 and uses:
                # (buying it clearly saves over making it from what you hold: said why, and what you hold to sell instead.
                # 2026-12-14, the owner: "Why does this say to buy silverbars when I have ore?", Silver Ore 8s 84c, the
                # bar ~5s 37c; "yes do that")
                j, q = max(uses.items(), key=lambda kv: kv[1])
                out["buyOver"] = {"item": int(j), "name": names.get(j), "qty": int(q),
                                  "each": int(round((sale(j) or 0) * (1 - A.AH_CUT)))}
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
        c, s2 = worth_of(i), sale(i)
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
            bought = (need - mine) * worth_of(i)
            choose += mine * own_value(i) * (1 - OWN_SAVE_SHARE) + bought * ((1 + OWN_SAVE_SHARE) if stocked else 1)
            worth += mine * own_value(i) + bought
            spend += (need - mine) * cost_of(i)   # (a drop on your way: kept as you go, not bought)
        return choose, worth, spend

    def ah_items(sp, ch):
        """of the items (not crafts) the 1/ch crafts of a point make, how many go to the AH: what the market still
        takes ("absorb", items), and none where a vendor pays as much"""
        r = recipes[sp]
        if A.net_sale(r["sale"]) <= r["vendor"]:
            return 0.0
        return max(0.0, min(r["q"] / ch, r["absorb"] - made.get(sp, 0) * r["q"]))

    skill, cap = info["rank"], info["max"]
    runs, seg_mats = [], {}   # this milestone's crafts in order, and its mats
    made, crafts, mats_used, seg = {}, {}, {}, {}
    # (mats this profession makes, the climb's own: what's left of the credit (plan's second pass), and the ones made
    # and not yet used by a milestone's mats)
    credit_left = {int(i): float(q) for i, q in (credit or {}).items()}
    self_made = {}
    mats_now, first_cap = {}, None   # the next stretch: up to the cap you'll be at after any rank due now
    capital = net = 0.0
    training, stop, milestones = [], None, []
    def own_mats(seg_mats):
        """a milestone's mats less what the climb has made of them (made, not yet used: self_made)"""
        out_ = {}
        for i, q in seg_mats.items():
            use = min(q, self_made.get(i, 0))
            if use > 0:
                self_made[i] -= use
            out_[i] = q - use
        return out_

    def close_milestone():
        nonlocal seg, runs, seg_mats
        # what this stretch crafts, most first
        top = sorted(seg.items(), key=lambda kv: -kv[1])[:3]
        steps = []
        for x in runs:
            rr = recipes[x["sp"]]
            n = int(math.ceil(x["n"] - 1e-9))
            steps.append({"item": rr["item"], "name": names.get(rr["item"]), "n": n, "from": x["from"], "to": x["to"], "spell": x["sp"],
                          # ("ah" and "n" are crafts; a batch of several is listed if any of it sells there)
                          "ah": min(n, int(math.ceil(x["ah"] - 1e-9) if rr["q"] > 1 else round(x["ah"]))), "sale": int(rr["sale"]) if rr["sale"] else None,
                          "vendor": int(rr["vendor"]), "made": rr["q"], "learn": x["learn"], **scroll_info(x["sp"]),
                          "reagents": [{"item": i, "name": names.get(i), "qty": q} for i, q in R[x["sp"]]["reagents"]],
                          **({"later": int(round(x["later"]))} if x.get("later", 0) >= 0.5 else {}),
                          # (where it turns yellow and gray: the checklist counts what's left from your skill by the
                          # chance of each point, 2026-12-20 "yes do the skill-target counts")
                          **({"yg": [int(rr["th"][1]), int(rr["th"][3])]} if rr["th"] and len(rr["th"]) > 3
                             and rr["th"][1] and rr["th"][3] else {}),
                          # (the skill to learn it, its trainer's or where its orange starts: the checklist's "do
                          # these meanwhile" when a step waits on a mat, 2026-12-14)
                          **({"req": int(rq)} if (rq := ((rr["fee"] or [None, None])[1] if rr["fee"] and len(rr["fee"]) > 1
                                                       else (rr["th"] or [None])[0])) else {})})
        milestones.append({"skill": skill, "capital": int(capital), "net": int(net),
                           "crafts": [{"name": names.get(recipes[k]["item"]), "n": int(math.ceil(v))} for k, v in top],
                           "steps": steps,
                           "mats": sorted((mat_info(i, q) for i, q in own_mats(seg_mats).items() if q >= 0.5),
                                          key=lambda m: -m["qty"])})
        seg, runs, seg_mats = {}, [], {}

    carry = None

    def carry_on(at):
        """the rare recipe that would carry the climb on from skill `at`: the one that lasts longest, up to where one you
        can be sure of takes over; then the cheapest. {spell, name, recipe, item, where, places, fee, to}, or None"""
        def gives(sp, r, s):
            return not r["cd"] and (sp in known or (r["fee"] and r["fee"][1] <= s)) and _chance(r["th"], s) > 0
        sure = [(sp, r) for sp, r in recipes.items() if not r.get("rare")]
        best = None
        for sp, r in recipes.items():
            if not r.get("rare") or not gives(sp, r, at):
                continue
            to = at + 1
            while to < min(target, 300) and gives(sp, r, to) and not any(gives(*o, to) for o in sure):
                to += 1
            if best is None or (-to, r["fee"][0]) < best[0]:
                best = ((-to, r["fee"][0]), sp, to)
        if not best:
            return None
        r = recipes[best[1]]
        if r.get("scroll"):
            src = {**r["scroll"], "name": names.get(r["scroll"]["item"])}
        else:
            src = {"where": "inside", "who": FEW_CAN_REACH.get(r["inside"], (None,))[0] or (GD._npc_rows(addons).get(r["inside"]) or {}).get(1)}
        return {**src, "spell": int(best[1]), "makes": names.get(r["item"]), "fee": int(r["fee"][0]), "to": best[2]}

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
            if r["cd"] or (sp not in known and not (r["fee"] and r["fee"][1] <= skill and not r.get("rare"))):
                continue
            ch = _chance(r["th"], skill)
            if ch > 0:
                usable.append((sp, r, ch))
        # (a recipe your stock covers this point, known now: buying for another must clearly save)
        stocked = any(sp in known and covered(sp, ch) for sp, _r, ch in usable)
        cands, gold_only, raw = [], {}, {}
        effort = CRAFT_EFFORT * max(1, level or 30)
        for sp, r, ch in usable:
            share = ah_items(sp, ch) * ch / r["q"]   # (of this point's items, the part that sells on the AH)
            ah = A.net_sale(r["sale"])
            back = (share * ah + (1 - share) * r["vendor"]) * r["q"]
            # (to choose by; what's reported stays at the price)
            back_sure = (share * max(ah * RESALE_SURE, r["vendor"]) + (1 - share) * r["vendor"]) * r["q"]
            if credit_left.get(r["item"], 0) > 0 and r["sale"]:   # (one the climb uses: not bought now)
                # (as many as are still needed: the point's crafts beyond them are worth what they'd sell for)
                back = max(back, r["sale"] * min(r["q"], credit_left[r["item"]] * ch))
                back_sure = max(back_sure, r["sale"] * min(r["q"], credit_left[r["item"]] * ch))   # (a saving, not a sale)
            learn = r["fee"][0] if sp not in known else 0
            choose, _worth, _spend = craft_cost(sp, ch, stocked)
            # (a craft's profit counts once a point, not once a craft: at 5%, twenty profitable crafts made a point look
            # free, a money-maker, not a skill-up. 2026-12-14, the owner at 103, Copper Daggers x20 from his copper bars)
            net_c = choose - back_sure / ch
            per_point = (net_c if net_c > 0 else net_c * ch) + learn + effort / ch
            if learn and r.get("away"):
                per_point += trip / max(1, min(TRIP_POINTS, ((r["th"] or [0, 0, 0])[2] or 0) - skill))
            raw[sp] = per_point
            if sp in prev:   # (the plan you're following: another must be STICK cheaper a point to take its place)
                per_point -= STICK * abs(per_point)
            cands.append((per_point, sp, ch, back, learn))
            gold_only[sp] = per_point - effort / ch   # (the stock rule's: your stock first, whatever the crafts)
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
                # (not to make more of something you hold and nothing in the climb needs: it only adds to what's for
                # sale. 2026-12-14, the owner at 88: "Make Coarse Grinding Stone x18" at 5% beside "sell 15 Coarse
                # Grinding Stone")
                if held(recipes[sp]["item"]) >= 1 and credit_left.get(recipes[sp]["item"], 0) <= 0 \
                        and not any(recipes[sp]["item"] == i for i, _q in R[sp]["reagents"]):
                    continue
                pp = gold_only.get(sp, pp)   # (gold alone here: using stock you hold is the point, not the crafts)
                alt = min((gold_only.get(o[1], o[0]) for o in cands if o[1] != sp), default=None)   # (the best other way)
                if alt is not None and pp > alt:
                    stock_pt = craft_cost(sp, ch)[1]   # (the stock's worth a point)
                    gray = (recipes[sp]["th"] or [None] * 4)[3] or 999
                    n = min(int(held(i) // q) for i, q in R[sp]["reagents"])
                    points = min(max(0, gray - skill), n * ch)
                    extra = pp - alt
                    # (or a point costs STOCK_RATIO times the best other way: a few points left before gray took dozens
                    # of crafts that cost little in all, so the 5s bar let them through. 2026-12-14, the owner at 84:
                    # Coarse Grinding Stone x54 "for 6 skills?", ~114c a point against ~6c. Wolf meat worth next to
                    # nothing, 2026-12-08's, still goes first)
                    if extra > OWN_SAVE_SHARE * stock_pt and (extra * points > OWN_SAVE_MIN or pp > STOCK_RATIO * max(alt, 1)):
                        continue
                g = (recipes[sp]["th"] or [None] * 4)[3] or 999
                if pick is None or (g, pp) < pick[0]:
                    pick = ((g, pp), c)
            if pick is not None:
                best = pick[1]
        # a mat the climb uses that this profession makes, while it still gives skill-ups: first (2026-12-14, the owner
        # at Blacksmithing 38, the Rough Grinding Stones his daggers and rods need: made anyway, so each one made while
        # it's orange or yellow is a skill-up for nothing more; made after the daggers and sharpening stones, they'd be
        # gray, and the climb would make them only as mats)
        # (while it's yellow or better: at green, ten crafts a point is busywork; it's made when a step needs it.
        # 2026-12-14, the owner at 84: "Make Coarse Grinding Stone x54, 84 to 90: you think this is a wise move for 6
        # skills?")
        mine = [c for c in cands if credit_left.get(recipes[c[1]]["item"], 0) > 0
                and skill < ((recipes[c[1]]["th"] or [0, 0, 0, 0])[2] or 0)]
        if mine:
            best = min(mine)
        if not best:
            carry = carry_on(skill)
            stop = f"no recipe you can be sure to get gives skill-ups at {skill}" + ("" if carry else " (one from a drop or a quest may be needed)")
            break
        _, sp, ch, back, learn = best
        # (the next stretch's first recipe that took another's place: said why, once)
        if prev and changed is None and not milestones and sp not in prev:
            olds = [o for o in raw if o in prev]
            if olds:
                o = min(olds, key=lambda k: raw[k])
                ow, nw = raw[o], raw[sp]
                changed = {"from": names.get(recipes[o]["item"]), "to": names.get(recipes[sp]["item"]), "at": skill,
                           "pct": int(round(100 * (ow - nw) / ow)) if ow > 0 and nw >= 0 else None}
        r = recipes[sp]
        if not (runs and runs[-1]["sp"] == sp):
            runs.append({"sp": sp, "from": skill, "n": 0.0, "ah": 0.0, "learn": 0})
        run = runs[-1]
        run["n"] += 1 / ch
        run["to"] = skill + 1
        run["ah"] += ah_items(sp, ch) / r["q"]   # (in crafts, as "n": the game times it by "made")
        if learn:
            run["learn"] = learn
            known.add(sp)
            capital += learn
            net += learn
            training.append({"recipe": names.get(recipes[sp]["item"]) or str(sp), "fee": learn, **scroll_info(sp)})
        _choose, worth, spend = craft_cost(sp, ch)
        capital += spend
        net += worth - back / ch
        for i, q in R[sp]["reagents"]:   # (your stock used)
            left[i] = max(0.0, held(i) - q / ch)
        if credit_left.get(r["item"], 0) > 0:   # (made for the climb: yours for the steps that use it)
            got = r["q"] / ch
            run["later"] = run.get("later", 0.0) + got
            credit_left[r["item"]] -= got
            left[r["item"]] = held(r["item"]) + got
            self_made[r["item"]] = self_made.get(r["item"], 0) + got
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

    # what the same climb costs the usual way (2026-12-15, the owner: the companion's features as reasons to get it, the
    # saving first): every material bought at your realm's prices, each point the recipe whose bought mats cost least
    # a point (its fee to learn it included), and what you make sold to a vendor. Same start, same end, same rank fees:
    # the plan's net less this is what reselling at the market's pace, your own stock and the drops on your way save
    usual = sum(t.get("fee") or 0 for t in training if t.get("cap"))
    known_u = set(info["spells"]) | free_spells(T, R, line)
    buy_cost = {}
    for sp, r in recipes.items():
        c = 0.0
        for i, q in R[sp]["reagents"]:
            s2 = buy(i)
            if s2 is None:
                c = None
                break
            c += s2 * q
        if c is not None:
            buy_cost[sp] = c - (r["vendor"] or 0) * r["q"]
    for s in range(info["rank"], skill):
        best_u = None
        for sp, c in buy_cost.items():
            r = recipes[sp]
            if r["cd"] or (sp not in known_u and not (r["fee"] and r["fee"][1] <= s and not r.get("rare"))):
                continue
            ch = _chance(r["th"], s)
            if ch <= 0:
                continue
            pp = c / ch + (r["fee"][0] if sp not in known_u else 0)
            if best_u is None or pp < best_u[0]:
                best_u = (pp, sp)
        if best_u is None:
            usual = None   # (the usual way can't get there from what's priced: no figure)
            break
        usual += best_u[0]
        known_u.add(best_u[1])

    path = [{"item": recipes[sp]["item"], "name": names.get(recipes[sp]["item"]), "n": int(math.ceil(n)),   # (crafts)
             **({"made": recipes[sp]["q"]} if recipes[sp]["q"] > 1 else {})}
            for sp, n in crafts.items() if n >= 0.5]
    mats = sorted(({"item": i, "name": names.get(i), "qty": int(math.ceil(q)), "vendor": bool(vbuy.get(i))}
                   for i, q in mats_used.items() if q >= 0.5), key=lambda m: -m["qty"])
    now = sorted(({"item": i, "name": names.get(i), "qty": int(math.ceil(q)), "vendor": bool(vbuy.get(i))}
                  for i, q in mats_now.items() if q >= 0.5), key=lambda m: -m["qty"])
    out = {"char": char, "prof": prof, "from": info["rank"], "capNow": info["max"], "to": skill, "cap": cap, "level": level,
           "stop": stop, "capital": int(capital), "net": int(net), "training": training, "path": path, "mats": mats[:10],
           "matsNow": now[:10], "stretchCap": first_cap, "milestones": milestones, "earn": earnings(recipes, names, spd, set(info["spells"]) | free_spells(T, R, line)),
           # every material the climb uses (mats is its top 10): what you hold of these isn't mount money (advisor's
           # net_worth, 2026-12-09); taken out before the data file is written (addon.export)
           "uses": {int(i): int(math.ceil(q)) for i, q in mats_used.items() if q >= 0.5}}
    if credit is None:
        line_out = {r["output"][0] for r in R.values() if r.get("skill_line") == line and r.get("output")}
        # (the next stretch's, its first milestone: not the whole climb's, which made 133 Coarse Grinding Stones between
        # 75 and 90 for steps up to 300 the hourly plan may well change; 48 were used before 141)
        first_m = milestones[0]["mats"] if milestones else []
        sm = {int(x["item"]): float(x["qty"]) for x in first_m if x["item"] in line_out and x["qty"] >= 0.5}
        if sm:
            out["_selfMats"] = sm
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
    if usual is not None and skill > info["rank"]:
        out["usual"] = int(round(usual))
    if changed:
        out["changed"] = changed
    if carry:
        out["carry"] = carry
    # what the recipes of the next LATER_POINTS points use, whether the climb goes by them or not, and from what skill:
    # {item: skill}. What you bought for the plan and it no longer wants is kept for these (Crafting.lua's keepBought).
    # (2026-12-23, the owner: "I seem to buy a lot of mats that it later tells me to post and then at some point I'll
    # need it"). A recipe you know or can buy, that still gives most of a point a craft for LATER_LEFT points more
    later = {}
    for sp, r in recipes.items():
        if not r["th"] or r.get("rare") or not (sp in known_all or sp in free_spells(T, R, line) or r["fee"]):
            continue
        at = max(info["rank"], r["th"][0], (r["fee"][1] or 0) if r["fee"] and len(r["fee"]) > 1 and sp not in known_all else 0)
        if at > info["rank"] + LATER_POINTS or r["th"][2] - at < LATER_LEFT:
            continue
        mats = [i for i, _q in R[sp]["reagents"]]
        for _ in range(3):   # (and what those are made from: ore for its bars)
            for i in mats:
                if not vbuy.get(i):   # (a vendor always has it: "Put in the bank: Ice Cold Milk x3, Mild Spices x20")
                    later[i] = min(later.get(i, at), at)
            mats = [i for m in mats if m in makers for i, _q in makers[m][1]]
    if later:
        out["later"] = {int(i): int(at) for i, at in sorted(later.items())}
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
        use = mats_used.get(i, 0) + own_used.get(i, 0)   # (the steps' crafts, and the mats made from your stock)
        if have <= 0 or use >= have - 0.5:
            continue
        n = int(have - math.ceil(use - 1e-9))   # (what's left after the steps' whole crafts)
        if n <= 0:
            continue
        price = sale(i)
        liquid = (spd.get(i) or 0) >= 1
        ah = A.net_sale(price)
        each = int(ah) if liquid and ah > (vsell.get(i) or 0) else None   # (else a vendor: it pays as much)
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


def earnings(recipes: dict, names: dict, spd: dict, known=()) -> list:
    """Recipes that make EARN_MIN_PROFIT+ per craft at what the product sells for: [{item, name, skill, profit,
    per_week, weekly, source}], best weekly first. skill None = no SkillUp skill data (usually a drop or quest recipe).
    The game and the companion say "X each, ~N a week", so both are in items, never crafts (a craft of 200 bullets):
    profit = copper per item, per_week = items ABSORB_SHARE of the region's sales would let you sell."""
    out = []
    for sp, r in recipes.items():
        if not r["sale"]:
            continue
        # (a craft's, less the deposits lost on the way to a sale; 2026-12-22, the product review)
        profit = A.net_sale(r["sale"], r["vendor"], r.get("lost") or 0) * r["q"] - r["cost"]
        # (2026-12-23, the advice review: Enchanted Leather "+31g 75s a week" beside "Skip: only 9% return")
        if profit < EARN_MIN_PROFIT or profit < EARN_MIN_RETURN * r["cost"]:
            continue
        per_week = min((spd.get(r["item"]) or 0) * ABSORB_SHARE * 7, WEEK_MAKE * r["q"])
        cd = r.get("cooldown") or 0
        if cd > COOLDOWN_MAX:   # (a transmute every 2 days: 3.5 a week, however many the market takes)
            per_week = min(per_week, 7 * 86400 / cd * r["q"])
        if per_week < 1:
            continue
        # the skill to learn it: the trainer's, else the orange threshold (SkillUp often has 1 there), else yellow
        th, fee = r["th"], r["fee"]
        skill = (fee[1] if fee and len(fee) > 1 and fee[1] else None) or ((th[0] if th[0] > 1 else th[1]) if th else None)
        # (spell, known and the trainer's fee: the Gold page's "Learn Arcanite Bar", Today.lua. 2026-12-23)
        out.append({"item": r["item"], "name": names.get(r["item"]), "skill": skill, "spell": int(sp),
                    "cost": int(r["cost"] / r["q"]),
                    **({"known": True} if sp in known else {"fee": int(fee[0])} if fee and fee[0] and not r.get("scroll") else {}),
                    "profit": int(profit / r["q"]), "per_week": round(per_week, 1),
                    "weekly": int(profit * per_week / r["q"]),
                    "source": "recipe" if r.get("scroll") or not r["fee"] else "trainer",
                    **({"cooldown": int(cd)} if cd > COOLDOWN_MAX else {}),
                    **({"shared": True} if sp in SU.TRANSMUTES else {}),
                    **({"buy": {**r["scroll"], "name": names.get(r["scroll"]["item"]), "price": int(fee[0])}} if r.get("scroll") else {})})
    out.sort(key=lambda x: -x["weekly"])
    # (one row a product, its best way: "Essence of Water" twice, from two transmutes. 2026-12-24, the play review)
    seen: set[int] = set()
    return [x for x in out if not (x["item"] in seen or seen.add(x["item"]))][:EARN_LIMIT]


# ----------------------------------------------------------------------------- choosing a profession
COMPARE_PROFS = ("Alchemy", "Blacksmithing", "Enchanting", "Engineering", "Leatherworking", "Tailoring", "Cooking",
                 "First Aid")
COMPARE_HOURS = 12   # compare() is worked out afresh this often (prices move slowly; all eight take ~20 s)
COMPARE_CALC = 6     # bump when a change alters compare()'s figures: kept rows worked out the old way are dropped
                     # (2: earnings count items, not crafts; 4: they lose the deposits of auctions that run out; 5: none under EARN_MIN_RETURN; 6: no rare recipes)


def compare(con, addons: str, faction: str | None = None, profs=COMPARE_PROFS) -> list:
    """Every profession's climb from 1 to 300 for a new character, on your auction house's prices now: which to pick
    (2026-12-20, the owner: "yes" to a side-by-side after a site's "alchemy is only 18g to get from 1-300 while
    tailoring is 430g" post). The same climb as your own plans (plan()), with nothing in your bags and no level gate:
    [{prof, net, capital, usual, train, crafts, steps, to, stop, mats: top 3, earn: top 2}], cheapest net first.
    net = what it costs once the products sell at the market's pace; capital = the gold it needs at the most;
    usual = everything bought and every product sold to a vendor (what a shopping-list guide would say)."""
    out = []
    for prof in profs:
        chars = {"_new": {prof: {"rank": 1, "max": 75, "spells": []}}}
        try:
            pl = plan(con, addons, chars, "_new", prof, level=None, faction=faction)
        except Exception:  # noqa: BLE001  (one profession's data can't stop the others)
            pl = None
        if not pl or pl["to"] <= 1:
            continue
        crafts = sum(p["n"] for p in pl["path"])
        steps = sum(len(m.get("steps") or []) for m in pl["milestones"])
        out.append({"prof": prof, "net": pl["net"], "capital": pl["capital"], "usual": pl.get("usual"),
                    "train": int(sum(t.get("fee") or 0 for t in pl["training"] if t.get("cap"))),
                    "recipes": int(sum(t.get("fee") or 0 for t in pl["training"] if not t.get("cap"))),
                    "crafts": int(crafts), "steps": steps, "to": pl["to"], "stop": pl["stop"], **({"carry": pl["carry"]} if pl.get("carry") else {}),
                    "mats": [{"item": m["item"], "name": m["name"], "qty": m["qty"]} for m in pl["mats"][:3]],
                    "earn": [{k: e[k] for k in ("item", "name", "profit", "per_week", "weekly", "skill", "cooldown")
                              if k in e} for e in pl["earn"][:2]]})
    out.sort(key=lambda r: (r["to"] < 300, r["net"]))
    return out


COMPARE_TABLE = """CREATE TABLE IF NOT EXISTS prof_compare (house INTEGER NOT NULL, faction TEXT NOT NULL, t REAL NOT NULL,
                                                      rows TEXT NOT NULL, PRIMARY KEY (house, faction))"""


def compare_cached(con, addons: str, house: int, faction: str | None = None, now: float | None = None) -> dict:
    """compare() for this house, kept in the companion's database and worked out afresh every COMPARE_HOURS:
    {at, rows}. The pipeline's run after each play session costs nothing in between."""
    import json
    import time
    now = time.time() if now is None else now
    fac = faction or ""
    con.execute(COMPARE_TABLE)
    row = con.execute("SELECT t, rows FROM prof_compare WHERE house=? AND faction=?", (int(house), fac)).fetchone()
    kept = json.loads(row[1]) if row else None
    if not (isinstance(kept, dict) and kept.get("calc") == COMPARE_CALC):
        row = None
    if row and now - row[0] < COMPARE_HOURS * 3600:
        return {"at": int(row[0]), "rows": kept["rows"]}
    rows = compare(con, addons, faction)
    if rows:
        con.execute("INSERT OR REPLACE INTO prof_compare VALUES (?, ?, ?, ?)",
                    (int(house), fac, now, json.dumps({"calc": COMPARE_CALC, "rows": rows})))
        con.commit()
        return {"at": int(now), "rows": rows}
    return {"at": int(row[0]), "rows": kept["rows"]} if row else {}
