"""Gold-making opportunities for the Ledgerwright plan and AH panel.

  * outcomes:      how your own auctions end (sold / expired / cancelled) per item, from Ledgerwright's mailbox log
                   (0.8.0+) or TSM's accounting, whichever saw more of them. Feeds "stop posting what doesn't sell".
  * flips:         listings in the latest hourly AH snapshot priced well under what you could resell them for, after
                   the 5% cut and the deposit, for items that sell often. Commodities only (stackable goods): the AH
                   panel's Flip tab re-checks the live price before every purchase.
  * vendor_flips:  limited-stock vendor items (SkillUpForever LimitedStock) that sell on the AH for well over the
                   vendor price, with where the vendor stands (Questie's NPC spawns).
  * gather_zones:  your node rate and gold per hour per zone, from Ledgerwright's loot log.

Everything here reads the database and the addons' data files; nothing is sent anywhere.
"""
from __future__ import annotations

import math
import time

import pandas as pd

from . import analytics as A
from . import goldmethods as GM   # (resale held to a vendor's selling price: Black Lotus at 50g)

# ---- outcomes
MIN_TRIES = 3            # auctions before your own sell rate replaces the region's

# ---- flips
FLIP_MIN_SOLD_PER_DAY = 5.0   # region-wide: only things that sell every day, so a flip doesn't trap your gold
FLIP_MIN_MARGIN = 0.15        # profit after the cut and deposit, as a share of what you pay
FLIP_MIN_PROFIT = 100         # copper per flip line; smaller isn't worth the clicks, and one new cheap listing strands it (Stag Meat +46c, 2026-11-14)
FLIP_DAYS_OF_SALES = 0.1      # buy at most this share of a day's region-wide sales of an item
FLIP_LIMIT = 12
# Hold flips (2026-11-14, the user's choice to test against strict flips): bought well under what the item sells for
# over time, to relist at that price and hold until it sells, even when cheaper listings sit in front right now.
HOLD_MIN_MARGIN = 0.30          # 30%+ under what it sells for, after the cut and the deposits you'd expect to lose
HOLD_MIN_SOLD_PER_DAY = 50.0    # very liquid only: it has to sell while you hold it
HOLD_MAX_DROP = -0.05           # price flat or rising over the trend window (in a slide, holding sells for less)
HOLD_LIMIT = 8

# ---- vendor flips
VENDOR_MIN_SOLD_PER_DAY = 0.2
VENDOR_MIN_MARGIN = 0.5
VENDOR_MIN_PROFIT = 100
VENDOR_LIMIT = 10
# slow sellers (under this many region sales a day) are valued at the lower of the region's sale price and your realm's
# market value: the region price is set on realms with more buyers (Barbaric Bracers: 3g 40s region, 1g 46s here)
VENDOR_SLOW_PER_DAY = 5.0

# Lowest level of each Classic zone by uiMapID (cities 0), so the plan only sends you to vendors you can reach.
# Classic reference data; Forever may have changed some. Moonglade (1450) by the way in, Felwood's Timbermaw tunnel
# or Winterspring, not its own (no mobs): 2026-12-14, the owner's level 1 bank sent there for a vendor flip (druids'
# Teleport: Moonglade, from 10: the addon's Plan.lua WAY_IN).
ZONE_MIN_LEVEL = {
    1411: 1, 1412: 1, 1413: 10, 1416: 30, 1417: 30, 1418: 35, 1419: 45, 1420: 1, 1421: 10, 1422: 51, 1423: 53, 1424: 20,
    1425: 40, 1426: 1, 1427: 43, 1428: 50, 1429: 1, 1430: 55, 1431: 18, 1432: 10, 1433: 15, 1434: 30, 1435: 35, 1436: 10,
    1437: 20, 1438: 1, 1439: 10, 1440: 18, 1441: 25, 1442: 15, 1443: 30, 1444: 40, 1445: 35, 1446: 40, 1447: 45, 1448: 48,
    1449: 48, 1450: 48, 1451: 55, 1452: 55, 1453: 0, 1454: 0, 1455: 0, 1456: 0, 1457: 0, 1458: 0,
}

# ---- zones
ZONE_MIN_HOURS = 0.1          # show a zone once you've gathered there this long (labelled until MIN_HOURS)


def _df(con, sql, params=()):
    return pd.read_sql_query(sql, con, params=params)


# ----------------------------------------------------------------------------- outcomes


def outcomes(con) -> pd.DataFrame:
    """Per item: auctions sold / expired / cancelled, tries (their sum) and st (sold / tries), from the source that
    saw more of that item's auctions (Ledgerwright's mailbox log and TSM's accounting see the same mails, so they're
    not added together). Counts are auctions, not units: an expired stack of 20 is one failed try."""
    rows = []
    try:
        lw = _df(con, "SELECT item_id, result FROM addon_outcomes WHERE item_id IS NOT NULL")
    except Exception:  # noqa: BLE001  (older database)
        lw = pd.DataFrame(columns=["item_id", "result"])
    if not lw.empty:
        c = lw.groupby(["item_id", "result"]).size().unstack(fill_value=0)
        c["source"] = "Goldfang"
        rows.append(c)
    tx = A.tsm_transactions(con)
    parts = {}
    s = tx["tsm_sales"]
    if not s.empty:
        parts["sold"] = s[s["source"] == "Auction"].groupby("item_id").size()
    for t, k in (("tsm_expired", "expired"), ("tsm_cancelled", "cancelled")):
        if not tx[t].empty:
            parts[k] = tx[t].groupby("item_id").size()
    if parts:
        c = pd.DataFrame(parts).fillna(0)
        c["source"] = "TSM"
        rows.append(c)
    if not rows:
        return pd.DataFrame(columns=["item_id", "sold", "expired", "cancelled", "tries", "st", "source"])
    out = pd.concat(rows)
    for k in ("sold", "expired", "cancelled"):
        if k not in out:
            out[k] = 0
    out[["sold", "expired", "cancelled"]] = out[["sold", "expired", "cancelled"]].fillna(0).astype(int)
    out["tries"] = out["sold"] + out["expired"] + out["cancelled"]
    out.index.name = "item_id"
    out = out.reset_index().sort_values("tries").drop_duplicates("item_id", keep="last")
    out = out[out["item_id"].notna() & (out["tries"] > 0)]
    out["item_id"] = out["item_id"].astype(int)
    out["st"] = out["sold"] / out["tries"]
    return out.reset_index(drop=True)


# ----------------------------------------------------------------------------- flips


OWN_TRIES = 10   # your own auctions of an item before your record of it counts, and what the region's rate counts as


def deposits_lost(dep: float, sale_rate) -> float:
    """Expected deposits lost before an auction sells: each try sells with the region's sale rate (TSM
    DBRegionSaleRate); unknown rate = one lost deposit, to be safe. Capped at 10 tries."""
    if sale_rate is None or sale_rate != sale_rate or sale_rate <= 0:
        return dep
    return dep * min(10.0, (1 - min(sale_rate, 1.0)) / max(sale_rate, 0.1))


def _vendor_sell(con, addons):
    sells = A.vendor_sells(con, addons)
    return lambda i: sells.get(i) or 0


def _auction_dep_lost(rate_dep: float, qty: int, dep_min: int, sale_rate) -> float:
    """Deposits you'd expect to lose posting `qty` units as one auction until it sells: the deposit is rate x vendor
    price x qty, but at least dep_min (the game's minimum per auction: 1s on Forever, measured from your posts), and it's
    lost each time the auction expires (deposits_lost). The minimum is what matters for cheap items: 8 Commonplace Herb
    Seeds (2c of deposit by the rate, 1s by the minimum, 41% sell) were a "+82c" hold flip that loses ~1s 40c in
    deposits on average (2026-11-14)."""
    return deposits_lost(max(float(dep_min or 0), rate_dep * qty), sale_rate)


def unit_deposits_lost(con, addons, sale_rates: dict, sells: dict | None = None):
    """f(item) -> the deposits you'd expect to lose for each one sold (deposits_lost), for what you make: by the rate alone,
    the least an auction asks is a whole lot's. sells: what vendors pay, when the caller has it"""
    from .addon import deposit_model
    rate = A.cached("deposit_model", con, (addons,), lambda: deposit_model(con, addons))[0]
    sells = A.vendor_sells(con, addons) if sells is None else sells
    # (your own record of it beside the region's rate, as so many more tries: 15 Heavy Bronze Maces sold and 56 expired in
    # a week, 18s of deposits lost for each sold, and the plan counted 9s. 2026-12-23, the advice review)
    try:
        own = {int(r.item_id): (int(r.sold), int(r.sold + r.expired)) for r in outcomes(con).itertuples() if r.sold + r.expired >= OWN_TRIES}
    except Exception:  # noqa: BLE001  (an older database)
        own = {}

    def rate_of(i):
        r = sale_rates.get(i)
        if i not in own:
            return r
        sold, tries = own[i]
        r = r if r is not None and r == r and r > 0 else sold / tries
        return (sold + OWN_TRIES * r) / (tries + OWN_TRIES)
    return lambda i: deposits_lost(rate * (sells.get(i) or 0), rate_of(i))


def _feed_flips(con, addons, deposit_rate: float, prices, dep_min: int) -> dict:
    """the price feed's flips for your house (pricefeed.flips_for), without items you have up for auction yourself (the
    cheap listing may be your own). The deposit is worked out again here: the producer has no vendor prices, and counted
    only the least an auction asks"""
    f = getattr(A, "FEED_FLIPS", None) or {}
    if not f:
        return {"at": None, "list": [], "hold": []}
    try:
        yours = {int(i) for i, in con.execute("SELECT DISTINCT item_id FROM addon_auctions WHERE status='active' AND item_id IS NOT NULL")}
    except Exception:  # noqa: BLE001  (an older database)
        yours = set()
    p = prices if prices is not None else A.current_prices(con)
    rates = dict(zip(p["item_id"], p["DBRegionSaleRate"]))
    vsell, out = _vendor_sell(con, addons), {"at": f["at"], "list": [], "hold": []}
    for k in ("list", "hold"):
        for x in f[k]:
            lost = _auction_dep_lost(deposit_rate * vsell(x["item"]), x["qty"], dep_min, rates.get(x["item"]))
            profit = min(x["profit"], int(round(x["qty"] * x["sell"] * (1 - A.AH_CUT) - lost - x["cost"])))
            if x["item"] not in yours and profit >= FLIP_MIN_PROFIT:
                out[k].append({**x, "profit": profit})
        out[k].sort(key=lambda r: -r["profit"])
    return out


def flips(con, addons: str | None, deposit_rate: float, prices: pd.DataFrame | None = None, dep_min: int = 0) -> dict:
    """{"at": snapshot time, "list": [{item, qty, max, cost, sell, profit, spd}], "hold": [...same, hold = true]} from
    the latest commodity snapshot. "list" are strict flips, "hold" are hold flips (HOLD_*: priced against what it sells
    for over time, not against the listings in front of it, so they may sit until those sell).

    For each liquid item: take listings cheapest first, as many as clear FLIP_MIN_MARGIN (the dearest of them) against the
    resale price. Resale = the lower of the robust market price and 1c under the next listing left after your buys, since
    that's what you'd have to beat. Deposits: the whole lot posted as one auction, at least dep_min per auction, times
    the expected tries before it sells (_auction_dep_lost)."""
    snap = con.execute("SELECT MAX(last_modified) FROM ah_snapshots WHERE house_id=? AND kind='commodities'", (A.HOUSE_ID,)).fetchone()
    # no API keys of your own: the price feed's, worked out from every listing there. Keys you took out leave their last
    # listings for weeks: a day past the feed's, they're as good as none (2026-12-22)
    feed_at = (getattr(A, "FEED_FLIPS", None) or {}).get("at") or 0
    if not snap or not snap[0] or feed_at - snap[0] > 86400:
        return _feed_flips(con, addons, deposit_rate, prices, dep_min)
    p = GM.cap_frame(prices if prices is not None else A.current_prices(con)).set_index("item_id")
    ok = _liquid(p)
    if ok.empty:
        return {"at": int(snap[0]), "list": [], "hold": []}
    # (a price's auctions together: the next row read as the next ask, so a price split over two lost the flip)
    lst = _df(con, "SELECT item_id, SUM(quantity) AS quantity, unit_price FROM ah_last_listings WHERE house_id=? AND "
                   "kind='commodities' AND unit_price > 0 GROUP BY item_id, unit_price ORDER BY item_id, unit_price",
              (A.HOUSE_ID,))
    lst = lst[lst["item_id"].isin(ok.index)]
    # your own active listings aren't flips (the snapshot doesn't name sellers: match item and price)
    try:
        mine = {(int(i), int(b)) for i, b in con.execute("SELECT item_id, buyout FROM addon_auctions WHERE status='active' AND buyout IS NOT NULL")}
    except Exception:  # noqa: BLE001
        mine = set()
    vsell = _vendor_sell(con, addons)
    spiked = _spiked(con)
    try:
        trends = price_trends(con)
    except Exception:  # noqa: BLE001  (no history: no hold flips, which need a flat or rising price)
        trends = {}
    realm = _realm_medians(con)
    lows, falls = usual_lows(con), _falls(con)
    out, hold = [], []
    for iid, g in lst.groupby("item_id"):
        iid = int(iid)
        if spiked(iid):
            continue
        price, spd = _resale(ok.loc[iid], realm.get(iid)), float(ok.at[iid, "spd"])
        rate_dep, sr = deposit_rate * vsell(iid), ok.at[iid, "DBRegionSaleRate"]
        price = _under_usual(price, lows.get(iid), 0) * falls(iid)
        cap = max(1, int(spd * FLIP_DAYS_OF_SALES))
        levels = [(float(r.unit_price), int(r.quantity)) for r in g.itertuples() if (iid, int(r.unit_price)) not in mine]
        best = None
        taken, cost = 0, 0.0
        for i, (unit, qty) in enumerate(levels):
            q = min(qty, cap - taken)
            if q <= 0:
                break
            rest = levels[i + 1][0] if q == qty and i + 1 < len(levels) else unit   # next ask once this level is gone
            sell = min(price, rest - 1)
            lost = _auction_dep_lost(rate_dep, taken + q, dep_min, sr)
            net = sell * (1 - A.AH_CUT) - lost / (taken + q)
            if price * (1 - A.AH_CUT) < unit * (1 + FLIP_MIN_MARGIN):
                break                      # too dear whatever is listed behind it
            taken, cost = taken + q, cost + q * unit
            # (a price with another just behind it, or a lone cheap one with a whole deposit on it, doesn't end the look: 34
            # at 39c, one at 45c and the next at 90c is a flip of all 35. 2026-12-22, the product review)
            if net < unit * (1 + FLIP_MIN_MARGIN):
                continue
            profit = taken * net - cost
            if profit >= FLIP_MIN_PROFIT and (best is None or profit > best["profit"]):
                best = {"item": iid, "qty": taken, "max": int(math.ceil(unit)), "cost": int(round(cost)),
                        "sell": int(sell), "profit": int(round(profit)), "spd": round(spd, 1)}
        if best:
            out.append(best)
            continue
        # not a strict flip: a hold flip? priced against what it sells for, whatever is listed in front of it
        tr = trends.get(iid)
        if spd < HOLD_MIN_SOLD_PER_DAY or not tr or tr[0] < HOLD_MAX_DROP:
            continue
        taken, cost, h = 0, 0.0, None
        for unit, qty in levels:
            q = min(qty, cap - taken)
            if q <= 0:
                break
            net = price * (1 - A.AH_CUT) - _auction_dep_lost(rate_dep, taken + q, dep_min, sr) / (taken + q)
            if price * (1 - A.AH_CUT) < unit * (1 + HOLD_MIN_MARGIN):
                break
            taken, cost = taken + q, cost + q * unit
            if net < unit * (1 + HOLD_MIN_MARGIN):
                continue
            h = {"item": iid, "qty": taken, "max": int(math.ceil(unit)), "cost": int(round(cost)), "sell": int(price),
                 "profit": int(round(taken * net - cost)), "spd": round(spd, 1), "hold": True}
        if h and h["profit"] >= FLIP_MIN_PROFIT:
            hold.append(h)
    out.sort(key=lambda r: -r["profit"])
    hold.sort(key=lambda r: -r["profit"])
    return {"at": int(snap[0]), "list": out[:FLIP_LIMIT], "hold": hold[:HOLD_LIMIT]}


def _liquid(p: pd.DataFrame) -> pd.DataFrame:
    """The items flips and Snipe consider, with "spd" the sales a day they go by: FLIP_MIN_SOLD_PER_DAY+ (region-wide,
    with your realm's alongside for busy items: analytics.with_realm_sales), not thin, not oversupplied, priced, and not
    an item that mostly runs out unsold on your realm (bought to resell, it would sit)."""
    spd = p["plan_sold_per_day"] if "plan_sold_per_day" in p.columns else p["DBRegionSoldPerDay"]
    expires = p["mostly_expires"].fillna(False).astype(bool) if "mostly_expires" in p.columns else False
    ok = p[(spd.fillna(0) >= FLIP_MIN_SOLD_PER_DAY) & ~p["thin_market"] & ~p["oversupplied"] & p["price"].notna() & ~expires]
    return ok.assign(spd=spd.reindex(ok.index).astype(float))


SPIKE = 0.5     # up 50%+ over the trend window: likely a market reset, not a price to buy against


def _resale(r, realm=None) -> float:
    """What a flip or snipe can count on reselling at: the price, but never over what the item sells for region-wide
    (TSM DBRegionSaleAvg), nor over its typical price on this realm (`realm`: the median AH market price over the
    trend window, _realm_medians). Buying "under the market" only pays if the market is what buyers pay here: Scroll of
    Liminal Passage sells for 11s region-wide but swings 5s 50c-24s here around a ~9s middle (a hold flip at 7s 39c,
    2026-11-14, then sat under its floor)."""
    price, sale = float(r["price"]), r.get("DBRegionSaleAvg")
    out = min(price, float(sale)) if sale == sale and sale is not None and sale > 0 else price
    if realm is not None and realm == realm and realm > 0:
        out = min(out, float(realm))
    return out


# A recipe any vendor sells for silver goes for a small part of the gold it's listed at, the smaller the more times
# its cost is asked (71 of them, 2026-12-23: 0.75 at up to 5x, 0.40 at 15-50x, 0.29 over): Pattern: Raptor Hide Harness,
# 25s at a vendor, listed at 8g 75s and sold for 2g 21s, was "+8g 04s"
VENDOR_ASKED, VENDOR_ASKED_AT, VENDOR_ASKED_FALL = 0.75, 5.0, 0.4


def vendor_asked(price: float, buy: float) -> float:
    return price * VENDOR_ASKED * min(1.0, (VENDOR_ASKED_AT / max(price / max(buy, 1), 1e-9)) ** VENDOR_ASKED_FALL)


# The bait guard (2026-12-21): a price is only a bargain if the item isn't often that cheap. Backtested on 3 weeks of the
# owner's hourly snapshots under the flip rule, resale = what you'd have to undercut over the next 2 days: a price the item
# was at or under in more than a quarter of the last week's hours lost money 19% of the time for trade goods and 33% for
# the rest; rarer ones 8% and 10%. (Hiding what had been cheap 4 hours running was tried: it only told 22% from 11%.)
USUAL_LOW = 0.25


def usual_lows(con, days: int = 7) -> dict:
    """{item: the price its cheapest listing was at or under in USUAL_LOW of the last `days` of hourly snapshots}, for items
    with at least a day of them"""
    def build():
        rows = _df(con, "SELECT s.item_id, s.min_unit FROM ah_item_stats s JOIN ah_snapshots sn ON sn.snapshot_id = s.snapshot_id "
                        "WHERE sn.house_id=? AND s.min_unit > 0 AND sn.last_modified >= "
                        "(SELECT MAX(last_modified) FROM ah_snapshots WHERE house_id=?) - ?", (A.HOUSE_ID, A.HOUSE_ID, days * 86400))
        if rows.empty:
            return {}
        g = rows.groupby("item_id")["min_unit"]
        n, low = g.size(), g.quantile(USUAL_LOW)
        return {int(i): float(low[i]) for i in low.index if n[i] >= REALM_MIN_SNAPSHOTS}
    return A.cached(("usual_lows", days), con, (A.HOUSE_ID, USUAL_LOW), build)


def _under_usual(price: float, low, lost: float) -> float:
    """the resale price held so that only a listing 5%+ under the item's usual low (usual_lows) can clear the margin"""
    if not low:
        return price
    return min(price, (low / 1.05 * (1 + FLIP_MIN_MARGIN) + lost) / (1 - A.AH_CUT))


def _realm_medians(con, days: int = 7) -> dict:
    """{item: median AH market price (cheapest 15% of listings) over the last `days` of hourly snapshots}, for items
    with at least a day of them (REALM_MIN_SNAPSHOTS)."""
    rows = _df(con, "SELECT s.item_id, s.market_unit FROM ah_item_stats s JOIN ah_snapshots sn ON sn.snapshot_id = s.snapshot_id "
                    "WHERE sn.house_id=? AND s.market_unit > 0 AND sn.last_modified >= "
                    "(SELECT MAX(last_modified) FROM ah_snapshots WHERE house_id=?) - ?", (A.HOUSE_ID, A.HOUSE_ID, days * 86400))
    if rows.empty:
        return {}
    g = rows.groupby("item_id")["market_unit"]
    n, med = g.size(), g.median()
    return {int(i): float(med[i]) for i in med.index if n[i] >= REALM_MIN_SNAPSHOTS}


REALM_MIN_SNAPSHOTS = 24


def _spiked(con):
    """f(item) -> True when its AH price jumped SPIKE+ over the trend window (a reset: someone bought out the cheap
    listings and relisted high), or RISEN+ over the last 2 days (rises have mostly fallen back: 2026-11-15). Buying
    below a raised price is buying above what it will sell for."""
    try:
        tr, up = price_trends(con), rises(con)
    except Exception:  # noqa: BLE001  (no snapshot history: nothing is a spike)
        tr, up = {}, {}
    return lambda iid: (tr.get(int(iid)) or (0, 0))[0] >= SPIKE or int(iid) in up


# A sliding price (raidprep.slide: down 5%+ a day over the week and still falling) will be lower when it's resold: FALL_DAYS
# of the fall come off the resale. 2026-12-24, the play review: a flip of something down 17% a day. On three weeks of the
# owner's hourly snapshots, resale = what's asked over the next 2 days, bargains on sliding items lost money 33% of the time
# against 11% on steady ones; with this 81% of the bargains are left, and 15% of those lose instead of 19%
FALL_DAYS = 2


def _falls(con):
    """f(item) -> what of its price is left after FALL_DAYS of its slide (1.0: not sliding)"""
    from . import raidprep as RP
    try:
        week, late = price_trends(con), price_trends(con, RP.SLIDE_RECENT_DAYS)
    except Exception:  # noqa: BLE001  (no snapshot history: nothing slides)
        week, late = {}, {}
    return lambda iid: (1 + (RP.slide(week.get(int(iid)), late.get(int(iid))) or 0.0)) ** FALL_DAYS


def snipe_prices(con, addons: str | None, deposit_rate: float, prices: pd.DataFrame | None = None, dep_min: int = 0) -> dict:
    """The AH panel's Snipe scan: {item: {"s": sells for, "d": deposits lost per sale, "c": cap, "g": 1 if not a
    commodity}} for every liquid item (_liquid: FLIP_MIN_SOLD_PER_DAY+ sales a day, not thin, not oversupplied, not
    mostly running out unsold here). In game one click browses the whole AH (cheapest listing per item) and flags items listed under
    (s x 0.95 - d) / (1 + FLIP_MIN_MARGIN). Commodities then get a live search and the flip rule on their listings
    (resale capped 1c under the listings left, at most `c` units); anything else (gear, BoE) is only listed for you
    to check, since one price per item can't tell a good random suffix from a bad one."""
    p = GM.cap_frame(prices if prices is not None else A.current_prices(con)).set_index("item_id")
    ok = _liquid(p)
    commodities = {int(r[0]) for r in con.execute(
        "SELECT DISTINCT item_id FROM ah_last_listings WHERE house_id=? AND kind='commodities'", (A.HOUSE_ID,))}
    vsell = _vendor_sell(con, addons)
    spiked = _spiked(con)
    realm = _realm_medians(con)
    lows, falls = usual_lows(con), _falls(con)
    out = {}
    for iid, r in ok.iterrows():
        iid = int(iid)
        if spiked(iid):
            continue
        sell, spd = _resale(r, realm.get(iid)), float(r["spd"])
        dl = _auction_dep_lost(deposit_rate * vsell(iid), 1, dep_min, r["DBRegionSaleRate"])   # often a single unit
        sell = _under_usual(sell, lows.get(iid), dl) * falls(iid)
        if (sell * (1 - A.AH_CUT) - dl) / (1 + FLIP_MIN_MARGIN) < 1:
            continue                                     # nothing could ever be cheap enough
        row = {"s": int(sell), "d": int(math.ceil(dl)), "c": max(1, int(spd * FLIP_DAYS_OF_SALES))}
        if iid not in commodities:
            row["g"] = 1
        out[iid] = row
    return out


# ----------------------------------------------------------------------------- vendor flips


# Winter Veil's vendors, there a couple of weeks a year: what only they sell isn't to be counted on
VEIL = (13420, 13429, 13432, 13433, 13435)
# where you'd be to craft anyway, with an auction house, a bank and trainers: by side, their maps
CITIES = {"H": {1454, 1456, 1458}, "A": {1453, 1455, 1457}}


def recipe_vendors(con, addons: str | None, faction: str):
    """item -> (places, always): [{map, x, y, lvl, who}] of the vendors your side can buy it from, the ones that always
    have it first, and whether any of them does: False when each has only a few at a time (Classic's vendor table, the
    recipe data's list and what your visits found), None when no vendor of it is known. (2026-12-23, the advice review:
    "Buy Recipe: X from a vendor first", and not a word of which; 2026-12-26, the owner, on Plans: Massive Iron Axe, one
    at a time at both its vendors: "I don think the guide should route to rare plans")"""
    from . import gamedata as G, vendorcheck
    T, _ = A._skillup(addons) if addons else ({}, None)
    limited = vendorcheck.limited(T.get("LimitedStock") or {}, A.VENDOR_STOCK)
    npcs = G.npcs(addons) if addons else {}

    def places(item):
        out, few = [], {int(n) for n in limited.get(int(item)) or {}} | set(VEIL)
        # (one you've seen selling it first, and none whose whole list hadn't it: 2026-12-23)
        saw = [n for n, s in A.VENDOR_STOCK.items() if int(item) in s["items"]]
        who = sorted(few - set(VEIL))
        try:
            for npc, count in con.execute("SELECT npc, maxcount FROM classic_vendor WHERE item=? ORDER BY npc", (int(item),)):
                if npc not in who:
                    who.append(npc)
                if count and not (npc in saw and A.VENDOR_STOCK[npc]["items"][int(item)] is None):
                    few.add(npc)
        except Exception:  # noqa: BLE001  (an older database: no table)
            pass
        who = saw + [n for n in who if n not in saw and not (n in A.VENDOR_STOCK and A.VENDOR_STOCK[n]["all"])]
        if not npcs:   # (no quest data here to say where they stand)
            return [], (any(n not in few for n in who) if who else None)
        always = None if not who else False
        home = CITIES.get(faction) or CITIES["H"] | CITIES["A"]
        # (the ones that always have it first, and of those the ones in a city of yours)
        for npc in sorted(who, key=lambda n: (n in few, (npcs.get(int(n)) or {}).get("map") not in home)):
            loc = npcs.get(int(npc))
            if loc and (faction not in ("A", "H") or loc["side"] in (faction, "B")):
                if npc in few and always:
                    break   # (nobody's sent to one who may be out of it)
                always = npc not in few
                out.append({"map": loc["map"], "x": round(loc["x"], 1), "y": round(loc["y"], 1), "lvl": ZONE_MIN_LEVEL.get(loc["map"]),
                            **({"who": loc["name"]} if loc.get("name") else {})})
        return out[:5], always   # (the game picks the quickest to get to)
    return places


# the Darkmoon Faire's, there one week a month: "Enchanted Leather, Elwynn Forest" to a Horde hunter (2026-12-23)
FAIRE = range(14822, 14872)


def vendor_flips(con, addons: str | None, deposit_rate: float, faction: str = "H", prices: pd.DataFrame | None = None,
                 dep_min: int = 0) -> list:
    """[{item, buy, stock, sell, profit, spd, where: [{map, x, y, lvl}]}]: limited-stock vendor items worth reselling,
    at vendors your faction can use (lvl = the zone's lowest level). buy = SkillUp's vendor price, else the item API's
    purchase price."""
    if not addons:
        return []
    from . import gamedata as G, vendorcheck
    T, _ = A._skillup(addons)
    limited = vendorcheck.limited(T.get("LimitedStock") or {}, A.VENDOR_STOCK)
    if not limited:
        return []
    vbuy, _ = A.vendor_prices(addons)
    api_buy = {int(r[0]): r[1] for r in con.execute("SELECT item_id, purchase_price FROM items WHERE status=200 AND purchase_price > 0")}
    p = (prices if prices is not None else A.current_prices(con)).set_index("item_id")
    npcs = G.npcs(addons)   # vendor places from Questie's NPC spawns
    vsell = _vendor_sell(con, addons)
    out = []
    for k, vendors in limited.items():
        iid = int(k)
        buy = vbuy.get(iid) or api_buy.get(iid)
        if not buy or iid not in p.index:
            continue
        price, spd = p.at[iid, "price"], p.at[iid, "DBRegionSoldPerDay"]
        if price == price and price:
            price = _resale(p.loc[iid])   # what it sells for, not what it's listed at (Runecloth Bag: 8g 18s vs 5g 46s)
            realm = p.at[iid, "DBMarket"] if "DBMarket" in p.columns else None
            if spd == spd and spd < VENDOR_SLOW_PER_DAY and realm == realm and realm and realm > 0:
                price = min(price, float(realm))
            if str(p["sale_source"].get(iid, "tsm") if "sale_source" in p.columns else "tsm") != "tsm":
                price = min(price, vendor_asked(price, buy))
        if price != price or not price or spd != spd or spd < VENDOR_MIN_SOLD_PER_DAY:
            continue
        profit = price * (1 - A.AH_CUT) - _auction_dep_lost(deposit_rate * vsell(iid), 1, dep_min, p.at[iid, "DBRegionSaleRate"]) - buy
        if profit < max(VENDOR_MIN_PROFIT, VENDOR_MIN_MARGIN * buy):
            continue
        where, stock = [], 0
        for npc, n in (vendors or {}).items():
            loc = npcs.get(int(npc))
            if loc and int(npc) not in FAIRE and (faction == "B" or loc["side"] in (faction, "B")):
                where.append({"map": loc["map"], "x": round(loc["x"], 1), "y": round(loc["y"], 1),
                              "lvl": ZONE_MIN_LEVEL.get(loc["map"]), "npc": int(npc)})
                stock = max(stock, int(n or 1))
        if where:
            out.append({"item": iid, "buy": int(buy), "stock": stock, "sell": int(price), "profit": int(round(profit)),
                        "spd": round(float(spd), 1), "where": where})
    out.sort(key=lambda r: -r["profit"] * min(r["spd"], 1))
    return out[:VENDOR_LIMIT]


# ----------------------------------------------------------------------------- best gathering zone


# ----------------------------------------------------------------------------- did the flips pay?

RESULT_DAYS = 14
RESOLD = ("flip", "hold", "snipe", "vendor", "reset")   # bought to sell again (plan buys are crafting mats)


def flip_results(con, addons: str | None, dep_rate: float, dep_min: int = 0, days: int = RESULT_DAYS, keep=None) -> dict:
    """What your flips, snipes, vendor flips and resets made in the last `days`: each purchase is matched, oldest
    first, to the sales of that item after it (mailbox outcomes), up to the amount bought. A sale's mail money includes
    the deposit coming back, so the deposit (rate x vendor price, at least dep_min) comes off it; an expired or canceled
    auction of that item after a purchase loses its deposit. Returns {bought, cost, sold, revenue, profit, unsold, unsold_cost,
    expired, by: {source: {...}}, items: [{item, bought, sold, profit}]} or {} with no purchases. keep: only these
    characters' (rulesets.keeper)."""
    since = int(time.time()) - days * 86400
    q = ",".join("?" * len(RESOLD))
    buys = _df(con, f"SELECT character, t, item_id, qty, unit, source FROM addon_purchases WHERE t >= ? AND source IN ({q}) ORDER BY t",
               (since, *RESOLD))
    if keep is not None and not buys.empty:
        buys = buys[buys["character"].map(keep)]
    if buys.empty:
        return {}
    outs = _df(con, "SELECT character, t, item_id, qty, result, money FROM addon_outcomes WHERE t >= ? ORDER BY t", (since,))
    if keep is not None and not outs.empty:
        outs = outs[outs["character"].map(keep)]
    vsell = _vendor_sell(con, addons)

    def dep(iid, qty):
        return A.deposit(dep_rate, dep_min, vsell(iid), qty)

    tot = {"bought": 0, "cost": 0.0, "sold": 0, "revenue": 0.0, "profit": 0.0, "unsold": 0, "unsold_cost": 0.0, "expired": 0}
    by, items = {}, []
    for iid, b in buys.groupby("item_id"):
        iid = int(iid)
        lots = [[int(r.t), int(r.qty), float(r.unit), r.source] for r in b.itertuples()]   # [t, left, unit, source]
        o = outs[(outs["item_id"] == iid) & (outs["t"] >= lots[0][0])] if not outs.empty else outs
        it = {"item": iid, "bought": int(b["qty"].sum()), "sold": 0, "profit": 0.0}
        for r in o.itertuples():
            if r.result in ("expired", "cancelled"):   # (canceling loses the deposit too; 2026-12-22, the product review)
                lost = dep(iid, int(r.qty or 1))
                it["profit"] -= lost
                tot["expired"] += r.result == "expired"
                # the deposit belongs to units still unsold: the oldest purchase that has some left
                src = next((lot[3] for lot in lots if lot[1] > 0 and lot[0] <= r.t), lots[-1][3])
                by.setdefault(src, {"profit": 0.0, "bought": 0, "sold": 0})["profit"] -= lost
                continue
            if r.result != "sold" or not r.money or r.money != r.money:   # no money (NaN): not a sale we can value
                continue
            per = (float(r.money) - dep(iid, int(r.qty or 1))) / max(int(r.qty or 1), 1)   # net of the deposit coming back
            need = int(r.qty or 1)
            for lot in lots:
                if need <= 0:
                    break
                if lot[1] <= 0 or lot[0] > r.t:
                    continue
                take = min(lot[1], need)
                lot[1], need = lot[1] - take, need - take
                gain = take * (per - lot[2])
                it["sold"] += take
                it["profit"] += gain
                tot["sold"] += take
                tot["revenue"] += take * per
                tot["profit"] += gain
                s = by.setdefault(lot[3], {"profit": 0.0, "bought": 0, "sold": 0})
                s["profit"] += gain
                s["sold"] += take
        for lot in lots:
            tot["unsold"] += lot[1]
            tot["unsold_cost"] += lot[1] * lot[2]
        for r in b.itertuples():
            tot["bought"] += int(r.qty)
            tot["cost"] += int(r.qty) * float(r.unit)
            by.setdefault(r.source, {"profit": 0.0, "bought": 0, "sold": 0})["bought"] += int(r.qty)
        items.append(it)
    tot["profit"] = sum(i["profit"] for i in items)   # sales minus cost, less deposits lost to expiries and cancels
    items.sort(key=lambda x: x["profit"])
    out = {k: (int(round(v)) if isinstance(v, float) else v) for k, v in tot.items()}
    out["by"] = {k: {kk: int(round(vv)) for kk, vv in v.items()} for k, v in by.items()}
    out["items"] = [{k: (int(round(v)) if isinstance(v, float) else v) for k, v in i.items()} for i in items]
    out["days"] = days
    return out


# ----------------------------------------------------------------------------- price trends

TREND_DAYS = 7
TREND_MIN_HOURS = 24      # need at least a day between the first and last snapshots
TREND_EDGE_HOURS = 12     # compare the median of the first 12 h with the median of the last 12 h
FALLING = -0.10           # down 10%+ over the window
DIP_DAYS = 2              # a "dip": down FALLING+ over the last 2 days. The advice scorecard (2026-11-15) found these
                          # bounce (next day: median +3.7%, 49% up 5%+ vs 31% of all items), so dips mean hold / buy


# Only the dips that bounce (2026-12-09, the owner: five things held off the AH panel, Sanguine Handwraps among them,
# "why are these not being suggested to be posted, when there's clearly profit?"). Over 17 days of hourly snapshots,
# 44,181 dips: the next day's median was +0.0% for all of them, -1.0% for items selling under 1 a day, and -5.0% where
# the price was already back at its 7-day median (a spike wearing off, as the Handwraps': 46% down in 2 days, 10% in 7,
# 3.9 a day). Items selling DIP_MIN_SOLD+ a day region-wide that were down FALLING+ over the TREND_DAYS too: +14.2%
# (59% up 5%+, 24% down 5%+; n 4,011, 1,529 items); the rest of the 5+ a day ones +1.1%, under 5 a day +0.0%.
# (The 7-day change stands in for "under its 7-day median", +16.9%, as the price feed sends it for houses with no
# snapshots of yours.)
DIP_MIN_SOLD = 5.0


def dips(con) -> dict:
    """{item: change} for items down FALLING+ over the last DIP_DAYS days (the window the scorecard backtested) that
    also sell DIP_MIN_SOLD+ a day region-wide and are down FALLING+ over TREND_DAYS: the dips that have bounced."""
    two = price_trends(con, days=DIP_DAYS)
    if not two:
        return {}
    week = price_trends(con, days=TREND_DAYS)
    sold = _region_sold(con)
    return {i: chg for i, (chg, _) in two.items()
            if chg <= FALLING and i in week and week[i][0] <= FALLING and sold.get(i, 0) >= DIP_MIN_SOLD}


def _region_sold(con) -> dict:
    """{item: region sold per day} (the auction data's)"""
    p = A.current_prices(con)
    if p.empty or "DBRegionSoldPerDay" not in p:
        return {}
    return {int(i): float(v) for i, v in zip(p["item_id"], p["DBRegionSoldPerDay"].fillna(0))}


RISEN = 0.10              # up 10%+ over the last 2 days. The other half of the scorecard's finding (2026-11-15): flat items
                          # held (9% fell 10%+ next day, vs 31% of all), but risers fell back (+5-20%: next day median
                          # -6.8%; +20%+: median -29.9%, 77% fell 10%+). So a rise means sell into it, don't buy or hold


def rises(con) -> dict:
    """{item: change} for items up RISEN+ over the last DIP_DAYS days."""
    return {i: chg for i, (chg, _) in price_trends(con, days=DIP_DAYS).items() if chg >= RISEN}


def price_trends(con, days: int = TREND_DAYS) -> dict:
    """{item: (change, hours)}: the AH market price (cheapest 15% of listings) at the end of the last `days` of hourly
    snapshots vs the start, as a fraction (-0.18 = down 18%), and how many hours that spans.
    2026-12-08: an export asked 27 times (154 s), each reading the week again and going item by item. Now the week is
    read once and every item worked out at once (trends_of, the price feed's math too), kept in a run cache."""
    def build():   # (None: no snapshots in the window, the feed's then)
        rows, newest = _trend_rows(con, max(days, TREND_DAYS))
        if newest is None or not (rows["t"] >= newest - days * 86400).any():
            return None
        return trends_of(rows, newest - days * 86400)
    out = A.cached(("price_trends", days), con, (A.HOUSE_ID, TREND_EDGE_HOURS, TREND_MIN_HOURS, _trend_rows), build)
    return feed_trends(days) if out is None else dict(out)


def _trend_rows(con, days: int):
    """(rows (item_id, t, market_unit) of the house's last `days` of snapshots, the newest snapshot's time or None)"""
    def build():
        newest = con.execute("SELECT MAX(last_modified) FROM ah_snapshots WHERE house_id=?", (A.HOUSE_ID,)).fetchone()[0]
        rows = _df(con, "SELECT s.item_id, sn.last_modified AS t, s.market_unit FROM ah_item_stats s JOIN ah_snapshots sn "
                        "ON sn.snapshot_id = s.snapshot_id WHERE sn.house_id=? AND s.market_unit > 0 AND sn.last_modified >= ?",
                   (A.HOUSE_ID, (newest or 0) - days * 86400))
        return rows, newest
    return A.cached(("trend_rows", days), con, (A.HOUSE_ID,), build)


def trends_of(rows: pd.DataFrame, since) -> dict:
    """price_trends' {item: (change, hours)} over rows (item_id, t, market_unit) from `since` on, every item at once
    (also the price feed's, pricefeed.trends): an item spanning TREND_MIN_HOURS+ with 6+ rows, the median of its first
    TREND_EDGE_HOURS against the median of its last"""
    g = rows[rows["t"] >= since]
    if g.empty:
        return {}
    by = g.groupby("item_id")["t"]
    t0, t1 = by.transform("min"), by.transform("max")
    edge = TREND_EDGE_HOURS * 3600
    first = g[g["t"] <= t0 + edge].groupby("item_id")["market_unit"].median()
    last = g[g["t"] >= t1 - edge].groupby("item_id")["market_unit"].median()
    span = (by.max() - by.min()) / 3600
    count = by.size()
    out = {}
    for iid, f in first.items():
        h = float(span[iid])
        if h < TREND_MIN_HOURS or count[iid] < 6 or not f or f <= 0:
            continue
        out[int(iid)] = (float(last[iid] / f - 1), h)
    return out


FEED_WINDOWS = {7: "7", 2: "2", 3: "3"}   # days -> the feed's chg/hrs field (pricefeed.HIST_FIELDS)


def feed_trends(days: int) -> dict:
    """price_trends from the price feed's history of the house (analytics.FEED_HIST), for a house with no snapshots
    of your own (2026-11-28): the producer works them out the same way from its hourly pulls. {} for a window it
    doesn't send"""
    w = FEED_WINDOWS.get(days)
    if not w or not A.FEED_HIST:
        return {}
    return {int(i): (float(h["chg" + w]), float(h.get("hrs" + w) or 0)) for i, h in A.FEED_HIST.items()
            if h.get("chg" + w) is not None}


# the low and high on item tooltips (2026-11-30, the owner: price history on tooltips, "so a player can tell whether
# today's price is a good one before buying or posting"): only with HISTORY_MIN_HOURS (3 days) of snapshots between
# the first and the last, else too little to call a low or a high
HISTORY_MIN_HOURS = 72


def price_lohi(con, days: int = TREND_DAYS, min_hours: int = HISTORY_MIN_HOURS) -> dict:
    """{item: (low, high)}: the lowest and highest AH market price (market_unit, the cheapest 15% of listings) over the
    last `days` of your house's hourly snapshots, as the price feed's lo7 and hi7 (pricefeed.house_hist), for items whose
    snapshots span min_hours or more (and 6+ of them, as price_trends). A house with no snapshots of yours: the feed's
    history (analytics.FEED_HIST), where its 7-day window spans min_hours."""
    rows = _df(con, "SELECT s.item_id, MIN(s.market_unit) AS lo, MAX(s.market_unit) AS hi, MIN(sn.last_modified) AS t0, "
                    "MAX(sn.last_modified) AS t1, COUNT(*) AS n FROM ah_item_stats s JOIN ah_snapshots sn "
                    "ON sn.snapshot_id = s.snapshot_id WHERE sn.house_id=? AND s.market_unit > 0 AND sn.last_modified >= "
                    "(SELECT MAX(last_modified) FROM ah_snapshots WHERE house_id=?) - ? GROUP BY s.item_id",
               (A.HOUSE_ID, A.HOUSE_ID, days * 86400))
    if rows.empty:
        if days != TREND_DAYS or not A.FEED_HIST:
            return {}
        return {int(i): (int(h["lo7"]), int(h["hi7"])) for i, h in A.FEED_HIST.items()
                if h.get("lo7") and h.get("hi7") and (h.get("hrs7") or 0) >= min_hours}
    ok = (rows["t1"] - rows["t0"] >= min_hours * 3600) & (rows["n"] >= 6)
    return {int(r.item_id): (int(r.lo), int(r.hi)) for r in rows[ok].itertuples(index=False)}


def usual_prices(con) -> dict:
    """{item: its usual price}: the median of the last TREND_DAYS of your house's hourly snapshots, for items spanning
    HISTORY_MIN_HOURS. A house with no snapshots of yours: the middle of its price now and 2, 3 and 7 days ago, from the
    price feed (within 25% of the hourly median for 91% of items, today's price for 75%: 2026-12-29). Never the feed's
    "base": from the day raids opened that's the price of the week before"""
    def build():
        rows, newest = _trend_rows(con, TREND_DAYS)
        if newest is None or rows.empty:
            return None
        rows = rows[rows["t"] >= newest - TREND_DAYS * 86400]
        g = rows.groupby("item_id")
        ok = (g["t"].max() - g["t"].min() >= HISTORY_MIN_HOURS * 3600) & (g.size() >= 6)
        return {int(i): float(v) for i, v in g["market_unit"].median()[ok].items()}
    out = A.cached("usual_prices", con, (A.HOUSE_ID, TREND_DAYS, HISTORY_MIN_HOURS, _trend_rows), build)
    if out is not None:
        return dict(out)
    from statistics import median
    out = {}
    for i, h in A.FEED_HIST.items():
        now = (A.FEED.get(i) or A.FEED.get(str(i)) or [None])[0]
        if not now or h.get("chg7") is None or (h.get("hrs7") or 0) < HISTORY_MIN_HOURS:
            continue
        ago = [h.get("chg" + w) for w in FEED_WINDOWS.values()]
        out[int(i)] = float(median([now] + [now / (1 + c) for c in ago if c is not None and c > -1]))
    return out


def gather_zones(con, char: str, addons: str | None) -> dict:
    """{profession: [{zone, hours, nodes, nph, gph}]}, best gold per hour first.

    Hours: minutes the activity log labels "gathering" (wowgold.activity), each placed in the zone of the nearest node
    loot within 10 minutes. Nodes: node loots in that zone during those minutes. A loot's zone is its own (0.8.0+) or,
    for older rows, the zone the gathering log noted for the same items. Value: what you'd get for the loot."""
    from . import activity
    from . import groups as G
    m = activity.classify(con, char)
    if m.empty:
        return {}
    m = m[m["mode"] == "gathering"]
    if m.empty:
        return {}
    loot = _df(con, "SELECT t, item_id, qty, zone FROM addon_loot WHERE character=? AND kind='node' AND item_id > 0 ORDER BY t",
               (char,))
    if loot.empty:
        return {}
    gz = _df(con, "SELECT t AS gt, zone AS gzone FROM addon_gathered WHERE character=? AND zone IS NOT NULL ORDER BY t", (char,))
    if not gz.empty:
        loot = pd.merge_asof(loot, gz, left_on="t", right_on="gt", direction="nearest", tolerance=5)
        loot["zone"] = loot["zone"].fillna(loot["gzone"])
    loot = loot.dropna(subset=["zone"])
    if loot.empty:
        return {}
    by_prof = {}
    if addons:
        T, _ = A._skillup(addons)
        by_prof = {int(k): G.GATHERING.get(v) for k, v in (T.get("GatheredBy") or {}).items()}
    values = activity.item_values(con, addons)
    loot["value"] = [q * values.get(int(i), 0) for i, q in zip(loot["item_id"], loot["qty"])]
    loot["prof"] = [by_prof.get(int(i)) for i in loot["item_id"]]
    nodes = loot.groupby("t").agg(zone=("zone", "first"), value=("value", "sum"),
                                  prof=("prof", lambda s: s.dropna().mode().iloc[0] if s.notna().any() else "Gathering")).reset_index()
    nodes = nodes.sort_values("t")
    m = m.sort_values("t")
    near = pd.merge_asof(m[["t", "field_secs"]], nodes[["t", "zone", "prof"]].rename(columns={"t": "nt"}), left_on="t",
                         right_on="nt", direction="nearest")
    near = near[(near["nt"] - near["t"]).abs() <= 600]
    if near.empty:
        return {}
    # nodes looted during gathering minutes: each node belongs to the minute bucket that closes at or after it
    nb = pd.merge_asof(nodes, m[["t"]].rename(columns={"t": "bt"}), left_on="t", right_on="bt", direction="forward")
    nb = nb[(nb["bt"] - nb["t"]) <= 60]
    out = {}
    for (prof, zone), g in near.groupby(["prof", "zone"]):
        hours = g["field_secs"].sum() / 3600
        if hours < ZONE_MIN_HOURS:
            continue
        n = nb[(nb["zone"] == zone) & (nb["prof"] == prof)]
        out.setdefault(prof, []).append({"zone": zone, "hours": round(hours, 2), "nodes": int(len(n)),
                                         "nph": round(len(n) / hours, 1), "gph": int(round(n["value"].sum() / hours))})
    for prof in out:
        out[prof].sort(key=lambda r: -r["gph"])
    return out
