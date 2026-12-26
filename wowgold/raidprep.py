"""Raid prep: raids open on analytics.RAID_UNLOCK (Dec 9), and raid consumables (potions, elixirs, flasks, the raid buff
foods in BUFF_FOODS, scrolls, sharpening stones and weightstones, level 45+) get more buyers from then on.

For the most traded of them (by market_size: the region's sold/day or your house's lately, whichever is higher; not
what vendors sell without limit), and any your professions make or you hold, this reports, from the hourly AH
snapshots:
  * the price now, its low and high over the snapshot history (TREND_DAYS), the trend, and what it sells for
    region-wide (TSM DBRegionSaleAvg);
  * a verdict:
      risen    - up 10%+ in 2 days (opportunities.rises): rises have mostly fallen back, so wait for it;
      buy      - flat (>= HOLD_MAX_DROP), or dipped 10%+ in 2 days (opportunities.dips; "dip" is set), and
                 RAID_MIN_MARGIN+ under what it sells for region-wide after the cut and the deposits you'd expect to
                 lose, and not sliding (see slide()): stock up, to post in raid week;
      watch    - neither.
    (Until 2026-11-15 a 10%+ drop was "falling: wait". The advice scorecard found the opposite: after a two-day drop
    the next day's price was up a median 3.7%, so a dip is now a time to buy, not to wait.)
  * for "buy": how many (what a RAID_SHARE of raid-week sales would take over RAID_SELL_DAYS days) and the cost at
    today's listings.

It does not predict the raid-week price. The target is what the item sells for region-wide now; more buyers should
hold it there or above, but that is a judgement, not data, and it's said so wherever it's shown.
"""
from __future__ import annotations

import math

import pandas as pd

from . import analytics as A
from . import opportunities as O

SUBCLASSES = {"Potions", "Elixirs", "Flasks", "Food & Drink", "Scrolls", "Other", "Item Enhancement"}
MIN_LEVEL = 45
MIN_SOLD_PER_DAY = 5.0
RAID_MIN_MARGIN = 0.25
RAID_SHARE = 0.10          # your share of a day's region sales once raids open
RAID_SELL_DAYS = 3         # the first days of raid week
LIMIT = 12
SKIP_PROFS = {"Cooking", "First Aid", "Fishing"}   # not ones you're investing in

# Food & Drink counts only for these raid buff foods (2026-11-28, the owner: "sure", replacing any food level 45+,
# which filled the list with plain food and drink). The Classic raid foods, each id checked against the items table:
# Forever's own foods (Savory Turtle Stew, Sage's Tea, the smoothies...) sell well, but nothing in the item data says
# which of them give a buff, so they stay out until that's known; Dirge's Kickin' Chimaerok Chops isn't in Forever's
# items, and Juicy Bear Burger is a later expansion's.
BUFF_FOODS = {
    20452: "Smoked Desert Dumplings",     # Strength
    13928: "Grilled Squid",               # Agility
    18254: "Runn Tum Tuber Surprise",     # Intellect
    13931: "Nightfin Soup",               # mana every 5 sec
    13932: "Poached Sunscale Salmon",     # health every 5 sec
    13927: "Cooked Glossy Mightfish",     # Stamina
    12218: "Monster Omelet",              # Stamina and Spirit
    18045: "Tender Wolf Steak",           # Stamina and Spirit
}

# A raid mat is held for raid week (annotate) only while it isn't sliding: down SLIDE_PER_DAY or more a day over the
# trend window (opportunities.price_trends, TREND_DAYS). Holding an item that keeps falling loses money: what it would
# have sold for today is more than it fetches a week on, unless raid week lifts it by more than the slide took, and
# nothing shows that it will (2026-11-28, the owner: "whatever you think is best"). Such an item is posted as usual,
# and the Market tab says why ("still falling: not held"). The fall has to span SLIDE_MIN_HOURS (a drop inside the
# last two days is a dip, opportunities.dips, and dips have tended to bounce) and still be going on: down at least half
# that rate a day over the last SLIDE_RECENT_DAYS too. On house 114 (2026-11-28) Greater Shadow Protection Potion was
# down 31% over the week (-6% a day) but up again over the last three days: it has stopped falling, so it's held;
# Flask of the Titans, -9% a day over the week and -8% over the last three days, isn't.
SLIDE_PER_DAY = -0.05
SLIDE_MIN_HOURS = 72
SLIDE_RECENT_DAYS = 3


def _per_day(tr) -> float | None:
    return (1 + tr[0]) ** (24 / tr[1]) - 1 if tr and tr[1] > 0 and tr[0] > -1 else None


def slide(tr, recent=None) -> float | None:
    """The change a day (compounded) over the trend window when it's a slide, else None. tr: the price_trends entry
    (change, hours) over TREND_DAYS; recent: the one over SLIDE_RECENT_DAYS (a slide is still falling there)."""
    week, lately = _per_day(tr), _per_day(recent)
    if week is None or lately is None or tr[1] < SLIDE_MIN_HOURS:
        return None
    return round(week, 3) if week <= SLIDE_PER_DAY and lately <= SLIDE_PER_DAY / 2 else None


def _history(con, days: int = O.TREND_DAYS) -> pd.DataFrame:
    """item_id -> low, high over the snapshot history (market_unit, the cheapest 15% of listings); for a house with no
    snapshots of yours, the price feed's 7 days (analytics.FEED_HIST, 2026-11-28)."""
    df = O._df(con, "SELECT s.item_id, MIN(s.market_unit) AS low, MAX(s.market_unit) AS high FROM ah_item_stats s "
                      "JOIN ah_snapshots sn ON sn.snapshot_id = s.snapshot_id WHERE sn.house_id=? AND s.market_unit > 0 "
                      "AND sn.last_modified >= (SELECT MAX(last_modified) FROM ah_snapshots WHERE house_id=?) - ? "
                      "GROUP BY s.item_id", (A.HOUSE_ID, A.HOUSE_ID, days * 86400)).set_index("item_id")
    if df.empty and A.FEED_HIST:
        rows = [(int(i), h["lo7"], h["hi7"]) for i, h in A.FEED_HIST.items() if h.get("lo7") and h.get("hi7")]
        if rows:
            df = pd.DataFrame(rows, columns=["item_id", "low", "high"]).set_index("item_id")
    return df


def market_size(p: pd.DataFrame) -> pd.Series:
    """Sold a day, to pick the raid list by and size a stock-up: the region's (TSM's, or the price feed's), or your
    own house's lately on the region's scale (realm sold/day / analytics.measured_ratio) when that's higher. 2026-11-28:
    the region figures read from the TSM app's data, when it's installed, are a long average that lags the level-60
    market as players reach 60. On house 114 Flask of the Titans read 3 a day there against ~12 by the house's own
    sales (the feed's region figure 19), Greater Arcane Elixir 14 against ~110, so the flasks and protection potions
    were missing from the list and vendor food filled it."""
    region = pd.to_numeric(p["DBRegionSoldPerDay"], errors="coerce")
    if "realm_sold_per_day" not in p.columns:
        return region
    realm = pd.to_numeric(p["realm_sold_per_day"], errors="coerce")
    conf = pd.to_numeric(p.get("realm_spd_conf", pd.Series(0.0, index=p.index)), errors="coerce").fillna(0)
    busy = (region >= A.REALM_BUSY_SPD) & (conf >= A.REALM_MIN_CONF) & realm.notna()
    here = (realm / A.measured_ratio(realm[busy], region[busy])).where(conf >= A.REALM_MIN_CONF)
    return pd.concat([region, here], axis=1).max(axis=1)


def _vendor_stocked(con, items) -> set:
    """Items a vendor sells without a limit (the Classic vendor lists): plain food and the like, not raid
    consumables, and the vendor's stock meets any raid demand (Alterac Swiss was a 2026-11-28 "stock up")."""
    items = sorted({int(i) for i in items})
    if con is None or not items:
        return set()
    try:
        return {int(r[0]) for r in con.execute(
            "SELECT DISTINCT item FROM classic_vendor WHERE (maxcount IS NULL OR maxcount = 0) AND item IN (%s)"
            % ",".join("?" * len(items)), items)}
    except Exception:  # noqa: BLE001  (no Classic data imported yet)
        return set()


def _here_sale(con) -> dict:
    """{item: what it has sold for on your house lately} without TSM: the median AH price over the snapshot window
    (analytics.own_market's own_sale; for a house with no snapshots of yours, the price feed's, worked out the same
    way). Without TSM the realm market column is the listing right now, and capping the target at it meant the
    target never cleared RAID_MIN_MARGIN over the price: no stock-up could ever show (2026-11-28)."""
    if A.USE_TSM:
        return {}
    try:
        own = A.own_market(con)
    except Exception:  # noqa: BLE001
        own = pd.DataFrame()
    if not own.empty:
        return {int(r.item_id): float(r.own_sale) for r in own.itertuples() if r.own_sale == r.own_sale and r.own_sale}
    return {int(i): float(v[5]) for i, v in (A.FEED or {}).items() if len(v) > 5 and v[5]}


def watch(con, addons: str | None, chars: dict, deposit_rate: float, held: dict | None = None,
          prices: pd.DataFrame | None = None, dep_min: int = 0) -> dict:
    """{"days": days to raids, "list": [{item, now, low, high, sale, spd, trend, verdict, qty?, cost?, profit?,
    make?: {prof, skill, you}, held?, slide?: the change a day when it's sliding}], "noHistory"?: no price history
    for this auction house (no trends: every verdict is "watch")}"""
    import datetime as dt
    p = (prices if prices is not None else A.current_prices(con)).set_index("item_id")
    p = p.assign(_spd=market_size(p))
    req = pd.to_numeric(p["required_level"], errors="coerce").fillna(0)
    ok = p[(p["item_class"] == "Consumable") & p["item_subclass"].isin(SUBCLASSES)
           & (p[["level", "required_level"]].apply(pd.to_numeric, errors="coerce").fillna(0).max(axis=1) >= MIN_LEVEL)
           # (Forever's profession stations, Sewing Machine or Molten Foundry, are Consumable/Other at item level 60 with
           # no level to use them: 2026-11-28, a Molten Foundry was the one "stock up". Stones and oils have one)
           & ((p["item_subclass"] != "Other") | (req > 0))
           & ((p["item_subclass"] != "Food & Drink") | p.index.isin(list(BUFF_FOODS)))
           & (p["_spd"].fillna(0) >= MIN_SOLD_PER_DAY) & p["price"].notna() & p["DBRegionSaleAvg"].notna()]
    ok = ok[~ok.index.isin(_vendor_stocked(con, ok.index))]
    out = {"days": (A.RAID_UNLOCK - dt.date.today()).days, "list": []}
    if ok.empty:
        return out
    hist = _history(con)
    trends = O.price_trends(con)
    if not trends:
        out["noHistory"] = True   # (another ruleset's house priced from the feed alone, or under a day of snapshots)
    here = _here_sale(con)
    dips, rises = O.dips(con), O.rises(con)
    recent = O.price_trends(con, days=SLIDE_RECENT_DAYS)
    vsell = O._vendor_sell(con, addons)
    held = held or {}

    # who could make it: a recipe of one of your crafting professions (the skill the trainer teaches it at, else its
    # orange threshold, else yellow: SkillUp often has orange as 1), and your skill now
    make = {}
    if addons:
        from . import skillup
        T, R = A._skillup(addons)
        th = T.get("Thresholds") or {}
        fees = {int(k): v for k, v in (T.get("TrainerFees") or {}).items()}
        line_name = skillup.SKILL_LINES
        for sp, r in R.items():
            prof = line_name.get(r["skill_line"])
            if not r["output"] or not prof or prof in SKIP_PROFS:
                continue
            item = r["output"][0]
            if item not in ok.index:
                continue
            for char, per in chars.items():
                info = per.get(prof)
                if info and info.get("rank") is not None:
                    t, fee = th.get(sp), fees.get(sp)
                    t = list(t.values()) if isinstance(t, dict) else t
                    if fee and isinstance(fee, list) and len(fee) > 1 and fee[1]:
                        skill = int(fee[1])
                    elif t:
                        skill = int(t[0] if t[0] > 1 else t[1])
                    else:
                        skill = None
                    cur = make.get(item)
                    if not cur or (skill or 999) < (cur["skill"] or 999):
                        make[item] = {"prof": prof, "skill": skill, "you": info["rank"], "who": char}

    lst = O._df(con, "SELECT item_id, quantity, unit_price FROM ah_last_listings WHERE house_id=? AND kind='commodities' "
                     "AND unit_price > 0 ORDER BY item_id, unit_price", (A.HOUSE_ID,))
    levels = {int(i): [(float(r.unit_price), int(r.quantity)) for r in g.itertuples()] for i, g in lst.groupby("item_id")}

    rows = []
    for iid, r in ok.iterrows():
        iid = int(iid)
        now, sale, spd = float(r["price"]), float(r["DBRegionSaleAvg"]), float(r["_spd"])
        realm = here.get(iid) or r.get("DBMarket")
        if realm == realm and realm and realm > 0:
            sale = min(sale, float(realm))   # what it sells for here: the region price is set on busier realms
        tr = trends.get(iid)
        trend = tr[0] if tr else None
        low = float(hist.at[iid, "low"]) if iid in hist.index else None
        high = float(hist.at[iid, "high"]) if iid in hist.index else None
        cap = max(1, int(math.ceil(spd * RAID_SHARE * RAID_SELL_DAYS)))

        def net_of(lot):   # a unit, posted `lot` to one auction: the minimum deposit is the auction's, not each unit's
            lost = O._auction_dep_lost(deposit_rate * vsell(iid), lot, dep_min, r["DBRegionSaleRate"])
            return sale * (1 - A.AH_CUT) - lost / lot
        net = net_of(cap)
        row = {"item": iid, "now": int(now), "low": int(low) if low else None, "high": int(high) if high else None,
               "sale": int(sale), "spd": round(spd, 1), "trend": round(trend, 2) if trend is not None else None}
        dip = iid in dips
        if dip:
            row["dip"] = True
        sl = slide(tr, recent.get(iid))
        if sl is not None:
            row["slide"] = sl   # (not held in the week before, and no stock-up: buying it to hold is holding it)
        if iid in rises:   # flipped 2026-11-15 (advice scorecard): a rise was "steady: stock up"; rises have fallen back
            row["verdict"], row["rise"] = "risen", round(rises[iid], 2)
        elif (trend is not None and sl is None and (trend >= O.HOLD_MAX_DROP or dip)
              and net >= now * (1 + RAID_MIN_MARGIN)):
            row["verdict"] = "buy"
            taken, cost, got, spent = 0, 0.0, 0, 0.0
            # (no listings of its own to read, the price feed's houses: what's listed, at what buying costs)
            buy, listed = r.get("buy_price"), r.get("listed_qty")
            if listed is not None and listed == listed:
                count = int(listed)
            else:   # (no count: a price seen listed has some, else nothing is listed and there's none to buy)
                on_sale = any((r.get(c) or 0) > 0 for c in ("api_min", "api_market", "DBMinBuyout"))
                count = cap if on_sale or "listed_qty" not in r.index else 0
            seen = [(float(buy) if buy == buy and buy else now, count)]
            for unit, qty in levels.get(iid, seen):
                q = min(qty, cap - got)
                if q <= 0:
                    break
                got, spent = got + q, spent + q * unit
                # (as far as the dearest price that still pays, on the lot it makes: one cheap one alone, a lot of 1
                # with the whole minimum deposit on it, ended the look; 2026-12-22, a review)
                if net_of(got) >= unit * (1 + RAID_MIN_MARGIN):
                    taken, cost = got, spent
            if taken:
                net = net_of(taken)
                row.update(qty=taken, cost=int(round(cost)), profit=int(round(taken * net - cost)))
            else:
                row["verdict"] = "watch"
        else:
            row["verdict"] = "watch"
        if iid in make:
            row["make"] = make[iid]
        if held.get(iid):
            row["held"] = int(held[iid])
        rows.append(row)
    # the biggest markets, plus anything you make or hold
    rows.sort(key=lambda x: -x["sale"] * x["spd"])   # gold traded a day
    top = rows[:LIMIT]
    # a raid buff food always among them (2026-11-28, the owner: "yes do ... food"): the busiest of BUFF_FOODS when none
    # made the top LIMIT on its own (flasks and potions trade more gold a day, so food fell off the list)
    if not any(x["item"] in BUFF_FOODS for x in top):
        food = next((x for x in rows[LIMIT:] if x["item"] in BUFF_FOODS), None)
        if food:
            top.append(food)
    extra = [x for x in rows[LIMIT:] if (x.get("make") or x.get("held")) and x not in top]
    out["list"] = top + extra[:6]
    return out


# What your characters gather or make that raid prep touches (2026-11-14 research, research_notes/Raid unlock price
# moves/notes.md). Dec 9 opens Onyxia, Barrow Deeps and Hyjal Summit. Levelling mats fall as players pass those
# levels: sell them as you go.
# role: "levelling" (sell as you go), "raid" (watch: raid demand may lift it; held Dec 2-8, posted from Dec 9),
# "fire" (fire resistance gear and its patterns: "wait", only if Molten Core is announced; none listed now).
# Fire mats are raid mats (2026-11-28, the owner: "probably"): Onyxia is a fire fight and Blizzard says to build fire
# resistance, so Elemental Fire, Heart of Fire, Small Flame Sac and the fire protection potions are watched and held
# like the others. Fire Oil (the other Fire Protection Potion mat) is left out: ~16c with 2,000 listed, barely over
# its vendor price, so there's nothing in holding it.
# (item, role, profession that gathers or makes it, skill it takes, how, note). Who supplies it is worked out from
# your characters' professions (supply_who), not written in (release plan section 1).
SUPPLY = [
    (2772, "levelling", "Mining", 125, "mines", ""), (3575, "levelling", "Mining", 125, "smelts", ""),
    (2838, "levelling", "Mining", 125, "mines", ""), (3858, "raid", "Mining", 175, "mines", ""),
    (3860, "raid", "Mining", 175, "smelts", "Goblin Sapper Charges need it (Unstable Trigger)"),
    (7912, "raid", "Mining", 175, "mines", ""), (4234, "levelling", "Skinning", 100, "skins", ""),
    (4304, "raid", "Skinning", 150, "skins", "has held its price"),
    (14047, "raid", None, None, None, "drops at 50+: Runecloth and Heavy Runecloth Bandages"),
    (7068, "raid", None, None, None, "drops from fire elementals: Greater Fire Protection Potions"),
    (7077, "raid", None, None, None, "drops from fire elementals: fire resistance gear, or Elemental Fire (Alchemy 300)"),
    (4402, "raid", None, None, None, "drops from whelps and dragonkin: Fire Protection Potions"),
    (13457, "raid", "Alchemy", 290, "makes", "from Elemental Fire and Dreamfoil; the recipe drops"),
    (6049, "raid", "Alchemy", 165, "makes", "from Small Flame Sac and Fire Oil"),
]


def supply_who(prof: str | None, skill: int | None, how: str | None, note: str, chars: dict | None) -> str:
    """"Tarn mines it", "Lira at Skinning 150", "Mining 175" (none of yours has it), or just the note."""
    parts = []
    if prof:
        have = sorted(((c, (p.get(prof) or {}).get("rank") or 0) for c, p in (chars or {}).items() if p.get(prof)),
                      key=lambda x: -x[1])
        if have and have[0][1] >= (skill or 0):
            parts.append(f"{have[0][0].split()[0]} {how} it")
        elif have:
            parts.append(f"{have[0][0].split()[0]} from {prof} {skill}")   # ("Ed at Mining 175" read as if they were)
        else:
            parts.append(f"{prof} {skill}")
    if note:
        parts.append(note)
    return ": ".join(parts) if len(parts) == 2 and not note.startswith("has") else "; ".join(parts)
SUPPLY_NOTES = (A.event("raids") or {}).get("notes", []) + [   # the raid notes are in wowgold/events.json
    "Leveling mats (Iron, Heavy Stone, Heavy Leather) fall as players pass those levels: sell as you go, don't hoard.",
]


def supply(con, held: dict | None = None, prices: pd.DataFrame | None = None, chars: dict | None = None,
           skip=()) -> list:
    """[{item, role, who, now, sale, spd, trend, verdict, held?, slide?}] for SUPPLY, leaving out the items in skip
    (those already on the raid consumables list: a fire protection potion can be on both). verdict: "sell" (a
    levelling mat), "hold" (dipped 10%+: dips have bounced, so hold a day rather than sell into one), "risen",
    "watch" (raid mats), "wait" (fire resistance gear: no Molten Core date yet). slide: see slide()."""
    p = (prices if prices is not None else A.current_prices(con)).set_index("item_id")
    trends, recent = O.price_trends(con), O.price_trends(con, days=SLIDE_RECENT_DAYS)
    dips, rises = O.dips(con), O.rises(con)
    held = held or {}
    out = []
    skip = {int(i) for i in skip}
    for iid, role, prof, skill, how, note in SUPPLY:
        if iid in skip:
            continue
        who = supply_who(prof, skill, how, note, chars)
        if iid not in p.index or not (p.at[iid, "price"] == p.at[iid, "price"]):
            continue
        r = p.loc[iid]
        tr = trends.get(iid)
        trend = round(float(tr[0]), 2) if tr else None
        if role == "fire":
            verdict = "wait"
        elif int(iid) in dips:
            verdict = "hold"       # dipped 10%+ in 2 days: flipped 2026-11-15 (advice scorecard); it used to be "sell"
        elif int(iid) in rises:
            verdict = "risen"      # up 10%+ in 2 days: sell into it (flipped 2026-11-15; it was "watch")
        elif role == "levelling":
            verdict = "sell"
        else:
            verdict = "watch"
        sale = r.get("DBRegionSaleAvg")
        row = {"item": int(iid), "role": role, "who": who, "now": int(r["price"]), "verdict": verdict, "trend": trend,
               "sale": int(sale) if sale == sale and sale else None,
               "spd": round(float(r["DBRegionSoldPerDay"]), 1) if r.get("DBRegionSoldPerDay") == r.get("DBRegionSoldPerDay") else None}
        sl = slide(tr, recent.get(iid)) if role == "raid" else None
        if sl is not None:
            row["slide"] = sl
        if held.get(iid):
            row["held"] = int(held[iid])
        out.append(row)
    return out


# ---------------------------------------------------------------------------- raid-week watch (2026-11-15)
# "Record today's prices for raid items as a baseline, then put buy-by / sell-when steps on Today and flag moves as
# they happen." The baseline is the median AH price (market_unit) over the BASELINE_DAYS before raids open, from the
# hourly snapshots; until then, over the last BASELINE_DAYS so far (it settles on Dec 9).
BASELINE_DAYS = 7
HOLD_DAYS = 7          # the week before raids open: keep raid mats for it
BUY_BY_DAYS = 2        # stock up by two days before (Dec 7): the last days are when everyone else does
# Raid weeks: Dec 9 to Dec 23 (2026-11-28, the owner: "sure"; it was Dec 9 to 14). The research (research_notes/Raid
# unlock price moves/notes.md) has the highest consumable prices from raid week to about two weeks on, with spikes on
# raid nights, and prices falling back from the third week as farmers catch up: so sell through those two weeks, and
# post what's left on the last day
SELL_DAYS = 15
SELL_UP = 0.10         # post once it's 10% over its pre-raid price; on the last day (Dec 23), post anyway
MOVE = 0.15            # a move worth showing: 15% either way against the baseline


def phase(today=None) -> dict:
    """{name, days, buyBy, sellUntil}: "before" (more than HOLD_DAYS out), "week" (the HOLD_DAYS before), "open"
    (raid week and the next: SELL_DAYS from Dec 9), "after"."""
    import datetime as dt
    today = today or dt.date.today()
    days = (A.RAID_UNLOCK - today).days
    name = "before" if days > HOLD_DAYS else "week" if days > 0 else "open" if days > -SELL_DAYS else "after"
    fmt = lambda d: f"{d:%b} {d.day}"
    # unlockAt and the rules: the game works the phase out again from its own clock, so data from before a change of
    # phase doesn't keep holding raid mats into raid week (2026-11-23 rehearsal)
    unlock_at = int(dt.datetime.combine(A.RAID_UNLOCK, dt.time()).timestamp())
    # (holdFrom/holdTo: the days raid mats stay off the Post list, also the pre-raid price's days; 2026-11-28, the
    # Market tab says the dates rather than "the week before")
    return {"name": name, "days": days, "buyBy": fmt(A.RAID_UNLOCK - dt.timedelta(days=BUY_BY_DAYS)),
            "holdFrom": fmt(A.RAID_UNLOCK - dt.timedelta(days=HOLD_DAYS)), "holdTo": fmt(A.RAID_UNLOCK - dt.timedelta(days=1)),
            "opens": fmt(A.RAID_UNLOCK), "sellUntil": fmt(A.RAID_UNLOCK + dt.timedelta(days=SELL_DAYS - 1)),
            "unlockAt": unlock_at, "holdDays": HOLD_DAYS, "sellDays": SELL_DAYS, "sellUp": SELL_UP}


def baseline(con, items, now: int | None = None) -> dict:
    """{item: median market_unit} over the BASELINE_DAYS before raids open (before that: the last BASELINE_DAYS). For
    a house with no snapshots of yours: the price feed's, the producer's daily medians over the same days
    (analytics.FEED_HIST "base", 2026-11-28; kept past the snapshots' 8 days, to the last selling day)"""
    import datetime as dt
    import time
    items = sorted({int(i) for i in items})
    if not items:
        return {}
    unlock = int(dt.datetime.combine(A.RAID_UNLOCK, dt.time()).timestamp())
    end = min(int(now or time.time()), unlock)
    q = ("SELECT s.item_id, s.market_unit FROM ah_item_stats s JOIN ah_snapshots sn ON sn.snapshot_id = s.snapshot_id "
         "WHERE sn.house_id=? AND s.market_unit > 0 AND sn.last_modified >= ? AND sn.last_modified < ? AND s.item_id IN (%s)"
         % ",".join("?" * len(items)))
    df = O._df(con, q, (A.HOUSE_ID, end - BASELINE_DAYS * 86400, end + 1, *items))
    if df.empty:
        want = set(items)
        return {int(i): int(h["base"]) for i, h in (A.FEED_HIST or {}).items() if int(i) in want and h.get("base")}
    return {} if df.empty else {int(k): int(v) for k, v in df.groupby("item_id")["market_unit"].median().items()}


def annotate(raid: dict, con, today=None, now: int | None = None) -> dict:
    """Adds the raid-week watch to raid prep: raid["phase"], each row's base (pre-raid price) and move (now against
    it), raid["moves"] (rows moved MOVE+ either way), raid["hold"] (items to keep off the AH in the week before; not
    the ones sliding, raid["notHeld"]) and per row "sell" from Dec 9: "now" (SELL_UP+ over its base, or the last
    day) or "wait"."""
    ph = phase(today)
    raid["phase"] = ph
    rows = list(raid.get("list", [])) + list(raid.get("supply", []))
    base = baseline(con, [x["item"] for x in rows], now)
    raid["baseLocked"] = ph["name"] in ("open", "after")
    moves, hold, not_held = [], [], []
    for x in rows:
        raidish = x.get("role") == "raid" or ("role" not in x and x.get("verdict") in ("buy", "watch"))
        # (holding needs no pre-raid price, as the game's own RaidWatch has it: 2026-11-28, a house priced from the
        # feed alone has none, and its raid mats went to the Post list in the week before)
        if raidish and ph["name"] == "week":
            # (not one that's sliding: holding it a week loses what it falls; it goes on the Post list as usual and
            # says "still falling: not held". slide() has why)
            (not_held if x.get("slide") is not None else hold).append(x["item"])
        b = base.get(x["item"])
        if not b:
            continue
        x["base"] = b
        x["move"] = round(x["now"] / b - 1, 3)
        # before Dec 9 the "baseline" is only this week's median: a move against it is the weekly trend, already shown
        if raid["baseLocked"] and abs(x["move"]) >= MOVE:
            moves.append({"item": x["item"], "now": x["now"], "base": b, "move": x["move"], "held": x.get("held")})
        if raidish and ph["name"] == "open":
            x["sell"] = "now" if (x["move"] >= SELL_UP or ph["days"] <= -(SELL_DAYS - 1)) else "wait"
    raid["moves"] = sorted(moves, key=lambda m: -abs(m["move"]))[:10]
    raid["hold"] = sorted(set(hold) - set(not_held))
    raid["notHeld"] = sorted(set(not_held))
    return raid
