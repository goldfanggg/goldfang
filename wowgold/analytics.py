"""Phase 2 analytics over data/wowgold.sqlite. Every function returns a pandas DataFrame
(copper for money) and copes with empty tables, because the economy and our history are new.

Key conventions (verified, see docs/data-formats.md):
* TSM sale prices are NET of the 5% AH cut: price = (bid - cut) / quantity.
* TSM does not record AH deposits. Lost deposits (expired/cancelled) are ESTIMATED as
  DEPOSIT_RATE x vendor sell price x quantity. Calibrate DEPOSIT_RATE in wowgold.toml once known.
* "est_sold" from API snapshots = listings that vanished (or shrank) before reaching SHORT time left.
  It includes cancellations, so treat it as an upper bound; the region's sold-per-day figure scales it (OWN_SPD_SCALE).
"""
from __future__ import annotations

import contextlib
import datetime as dt
import math
import sqlite3
import threading
import time
from functools import lru_cache
from pathlib import Path

import pandas as pd

from . import groups as groups_mod
from . import skillup

AH_CUT = 0.05
OVERSUPPLY_DAYS = 14         # listed on your AH / region sold per day above this: don't craft more
DEPOSIT_RATE = 0.15          # fraction of vendor sell price per listing; ESTIMATE until calibrated
def load_events() -> list[dict]:
    """Dated Forever events from wowgold/events.json (release plan: no dates in the code)."""
    import json
    from pathlib import Path
    try:
        return json.loads((Path(__file__).parent / "events.json").read_text(encoding="utf-8")).get("events", [])
    except (OSError, ValueError):
        return []


def event(kind: str) -> dict | None:
    """The next event of a kind (or the latest past one when none is ahead)."""
    evs = sorted((e for e in load_events() if e.get("kind") == kind and e.get("date")), key=lambda e: e["date"])
    today = dt.date.today().isoformat()
    ahead = [e for e in evs if e["date"] >= today]
    return (ahead or evs[-1:] or [None])[0]


def load_house(ruleset: str = "Normal") -> int | None:
    """Your auction house: data/house.json, written by the pipeline when it finds it (bnet.detect_house) or set by
    hand ({"house_id": 114}). None until then. Another ruleset's (2026-11-27: each has its own auction houses) is under
    "rulesets" there: {"house_id": 114, "rulesets": {"PvP": {"house_id": 113, ...}}}"""
    import json
    from .paths import project_root
    try:
        d = json.loads((project_root() / "data" / "house.json").read_text(encoding="utf-8"))
        if ruleset != "Normal":
            d = (d.get("rulesets") or {})[ruleset]
        return int(d["house_id"])
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        return None


_raids = event("raids")
RAID_UNLOCK = dt.date.fromisoformat(_raids["date"]) if _raids else dt.date(2026, 12, 9)
HOUSE_ID = load_house()
HOUSE_SIDE = None   # the faction HOUSE_ID belongs to, "H" or "A", when it's known (pipeline._house_side)
EVENTS = [(dt.date.fromisoformat(e["date"]), e["name"]) for e in load_events() if e.get("kind") == "raids"]


def money(c) -> str:
    if c is None or (isinstance(c, float) and math.isnan(c)):
        return "—"
    c = int(round(c))
    sign = "-" if c < 0 else ""
    c = abs(c)
    g, s, cc = c // 10000, (c // 100) % 100, c % 100
    return sign + (f"{g}g {s:02d}s {cc:02d}c" if g else f"{s}s {cc:02d}c" if s else f"{cc}c")


def net_sale(price, vendor=0, lost=0) -> float:
    """what one item brings in: the better of the AH after its cut (and the deposits it loses on the way to a sale: lost,
    opportunities.unit_deposits_lost) and a vendor (no price: the vendor's)"""
    ah = price * (1 - AH_CUT) - lost if price is not None and price == price else 0.0
    return float(max(ah, vendor if vendor is not None and vendor == vendor else 0))


def deposit(rate: float, dep_min: int, vendor_unit, qty: int) -> float:
    """an auction's deposit (addon.deposit_model's rate and minimum)"""
    return max(float(dep_min or 0), rate * (vendor_unit or 0) * qty)


def _df(con, sql, params=()):
    return pd.read_sql_query(sql, con, params=params)


# ----------------------------------------------------------------------------- the run cache
# 2026-12-08: an hourly export asked for the current prices ~190 times and the house's price history several times, each
# read again from the database (178 s of a 438 s export). Inside run_cache() (the addon export, the weekly report) an
# answer is kept for the same connection, the same globals it reads (the ruleset, house, TSM and feed: priced_for swaps
# them) and the same database: con.total_changes (this connection's writes) and PRAGMA data_version (other connections'
# commits), so a new snapshot or import is read again. Outside one nothing is kept: each call reads as it always has.
# Per thread (the companion's window can read prices while its pipeline exports).
_RUN = threading.local()


@contextlib.contextmanager
def run_cache():
    if getattr(_RUN, "entries", None) is not None:      # (inside one already: that one's)
        yield
        return
    _RUN.entries, _RUN.saved = [], {}
    try:
        yield
    finally:
        _RUN.entries = _RUN.saved = None


def _same(a, b) -> bool:
    return a is b or (type(a) is type(b) and isinstance(a, (int, float, str, type(None))) and a == b)


def cached(name, con, deps: tuple, build):
    """build()'s answer, kept in the run cache under name, con, the database's state and deps (what else it depends on:
    the same objects, or equal numbers and text); build() itself outside a run cache. The answer is shared: copy it."""
    run = getattr(_RUN, "entries", None)
    if run is None:
        return build()
    try:
        state = (con.total_changes, con.execute("PRAGMA data_version").fetchone()[0])
    except (sqlite3.Error, AttributeError):
        return build()
    for e in run:
        if e[0] == name and e[1] is con and e[2] == state and len(e[3]) == len(deps) and all(map(_same, e[3], deps)):
            return e[4]
    value = build()
    run[:] = [e for e in run if not (e[0] == name and e[1] is con and e[2] != state)]   # (the database moved on)
    run.append((name, con, state, deps, value))
    return value


def saved_file(path) -> dict:
    """a SavedVariables file read (luasv.load_savedvariables), once a run cache while it's the same on disk: one update
    read the same megabyte 30 times, a third of its time (2026-12-22). Shared: read it, never change it"""
    from .luasv import load_savedvariables
    kept = getattr(_RUN, "saved", None)
    if kept is None:
        return load_savedvariables(path)
    st = Path(path).stat()
    key = (str(path), st.st_mtime_ns, st.st_size)
    if key not in kept:
        kept[key] = load_savedvariables(path)
    return kept[key]


def _local_day(ts: pd.Series) -> pd.Series:
    return pd.to_datetime(ts, unit="s", utc=True).dt.tz_convert(dt.datetime.now().astimezone().tzinfo).dt.date


# ----------------------------------------------------------------------------- reference data


def item_names(con) -> pd.DataFrame:
    # items the Battle.net API doesn't know (404) carry Questie's name (questie.fill_item_names), else "item 12345",
    # so names never come out as "nan"
    return _df(con, "SELECT item_id, CASE WHEN name IS NOT NULL THEN name ELSE 'item ' || item_id END AS name, quality, item_class, "
                    "item_subclass, level, required_level, sell_price FROM items WHERE status=200 OR status=404")


@lru_cache(maxsize=2)
def _skillup(addons: str):
    T = skillup.load(addons)
    return T, skillup.recipes(T)


# Listed as vendor mats by SkillUp's source (LibPeriodicTable) but no vendor sells them on Forever: the AH is the only
# source, so a "vendor price" would make anything crafted from them look free.
NOT_SOLD_BY_VENDORS = {
    15409,   # Refined Deeprock Salt: made with a Salt Shaker; 40s "vendor" vs ~17-20g on the AH (Cured Rugged Hide showed +17g each)
}


# what merchants in the game charge now where it differs from the recipe data (wowgold.vendorcheck, set each run from
# your saved data): {item: copper a unit, no discount}. Blizzard changes vendor prices without notes (2026-12-07)
VENDOR_SEEN: dict[int, int] = {}
# what the vendors you've visited have (wowgold.vendorcheck.stock, set the same way): {npc: {t, all, items}}
VENDOR_STOCK: dict[int, dict] = {}


def vendor_prices(addons: str | None, seen_prices: bool = True) -> tuple[dict[int, int], dict[int, int]]:
    """(vendor BUY prices for reagents, vendor SELL prices) from SkillUpForever, with what you saw merchants charge in
    their place where it's changed (VENDOR_SEEN; seen_prices=False: the data's alone)."""
    if not addons:
        return {}, {}
    T, _ = _skillup(addons)
    buy = {int(k): int(v) for k, v in (T.get("VendorPrices") or {}).items() if int(k) not in NOT_SOLD_BY_VENDORS}
    if seen_prices and VENDOR_SEEN:
        buy.update({i: p for i, p in VENDOR_SEEN.items() if i in buy})
    sell = {int(k): int(v) for k, v in (T.get("ItemSellPrices") or {}).items()}
    return buy, sell


def vendor_sells(con, addons: str | None = None) -> dict[int, int]:
    """{item: what a vendor pays for one}, the one lookup for it: the recipe data (the installed SkillUpForever's, else
    the companion's copy), then the item API's, then the quest data's. The API's alone is empty without Blizzard keys,
    as most players are."""
    _, data = vendor_prices(addons or "-")   # ("-": no AddOns folder here, so the companion's copy)
    known: dict = {}
    for sql in ("SELECT item, sell FROM classic_items WHERE sell > 0",
                "SELECT item_id, sell_price FROM items WHERE status=200 AND sell_price > 0"):
        try:
            known.update((int(i), v) for i, v in con.execute(sql))
        except sqlite3.OperationalError:   # (no quest data yet)
            pass
    known.update((i, v) for i, v in data.items() if v)
    return known


# ----------------------------------------------------------------------------- prices


RESET_CAP = 1.5


# ---------------------------------------------------------------------------- without TSM (release plan section 5)
# nothing of an item sold lately: what you hold of it is worth no more than this, or NO_SALE_VENDOR_X times its vendor
# price (one asking price of 99,999g made 5 junk items worth 500,000g; a thin market's plausible price stays)
NO_SALE_MAX = 100_000
NO_SALE_VENDOR_X = 100
OWN_DAYS = 7              # the window Goldfang's own sale estimates look at
# the price feed for your house (wowgold.pricefeed; the pipeline sets it when you have no Battle.net API keys):
# {item: [market, min, listed, auctions, sold a day, sale price, sale rate]} worked out from Blizzard's API by the author's
# pull, and FEED_AT, when it was
FEED: dict = {}
FEED_AT = 0
FEED_USED = False   # current_prices used FEED this run (Prices.lua's credit to Blizzard, whatever else priced it)
FEED_REGION: dict = {}   # item -> [sold a day, sale price, sale rate] over every house in the feed (pricefeed.region_rows):
                         # without TSM, the region columns (2026-11-26)
# the house's price history from the feed (pricefeed.hist_for: {item: {chg7, hrs7, chg2, hrs2, chg3, hrs3, lo7, hi7,
# base}}), for a house with no snapshots of its own: its trends, low and high, and pre-raid price (2026-11-28)
FEED_HIST: dict = {}
# the house's sales by hour of the day from the feed (pricefeed.hours_for: 24 shares, UTC), for one without snapshots
FEED_HOURS: list | None = None
# the region's raid lockout price pattern from the feed (pricefeed.lockout_of: {resetDay, weeks, items}), or {}
FEED_LOCKOUT: dict = {}
# each version's price from the feed (pricefeed.vars_for: {item: {variant: {market, listed, seen}}}): an item with random
# suffixes priced per suffix (2026-12-19)
FEED_VARS: dict = {}
FEED_FLIPS: dict = {}   # the house's flips from the price feed (pricefeed.flips_for): for a PC without listings of its own


def feed_frame() -> pd.DataFrame:
    """FEED as current_prices' columns: the API's (api_market, api_min, listed_qty, listed_auctions, api_ts) and
    own_market's (own_spd, own_sale, own_rate)"""
    rows = [(int(i), *(list(v) + [None] * 7)[:7]) for i, v in FEED.items()]
    df = pd.DataFrame(rows, columns=["item_id", "api_market", "api_min", "listed_qty", "listed_auctions",
                                     "own_spd", "own_sale", "own_rate"])
    for c in df.columns[1:]:
        df[c] = pd.to_numeric(df[c], errors="coerce")
    df["api_ts"] = FEED_AT
    return df


# the ruleset these prices are for (2026-11-27: each ruleset has its own auction houses, wowgold.rulesets): HOUSE_ID is
# its house, and your own AH scans and live prices are read for it alone. Normal unless addon.export prices another
RULESET = "Normal"
USE_TSM = True            # pipeline sets it from wowgold.toml's tsm ("auto": when the TSM app's data is there)
# Calibrated 2026-11-15 on house 114 (2,164 items selling 5+ a day): units vanishing before their last hours run
# 9.5x the region's sold per day (cancels and reposts count), and their early share 1.8x the region's sale rate.
OWN_SPD_SCALE = 9.5
OWN_RATE_SCALE = 1.8


# Those estimates' sale average is the usual asking price, and what seldom sells goes for less than it's listed at.
# Measured 2026-12-23 on 7,800 items of a house with both figures: TSM's sale average over it is 0.41 (median) under 0.3
# sold a day, 0.81 under 1, and 0.94 to 0.99 from there (left as it is).
ASKED_SHARE = ((0.3, 0.41), (1.0, 0.81))


def asked_share(spd: pd.Series) -> pd.Series:
    """the share of its asking price an item that seldom sells really brings, by its region sales a day"""
    spd, out = pd.to_numeric(spd, errors="coerce"), pd.Series(1.0, index=spd.index)
    for under, share in reversed(ASKED_SHARE):
        out = out.where(~(spd < under), share)
    return out


def own_market(con, days: int = OWN_DAYS) -> pd.DataFrame:
    """Goldfang's own versions of TSM's sale numbers, from the hourly snapshots of your auction house (listings that
    vanished before their last hours were bought or cancelled; ones that vanished while short ran out):
      own_spd  - units vanishing early a day / OWN_SPD_SCALE   (TSM: DBRegionSoldPerDay; median ratio 1.01, 78% within 2x)
      own_sale - the median market price (cheapest 15%) of the window  (TSM: DBRegionSaleAvg; 1.02, 93% within 2x).
                 Not the vanished listings' prices: a cancelled troll listing counts as vanished (Linen Cloth "sold" at 82g)
      own_rate - the early share of vanished units / OWN_RATE_SCALE (TSM: DBRegionSaleRate; 91% within 2x)
    Your realm, not the region."""
    df = _df(con, """
        SELECT s.item_id, SUM(s.gone_not_short_quantity) AS bought, SUM(s.gone_quantity) AS gone, COUNT(*) AS n
        FROM ah_item_stats s JOIN ah_snapshots sn USING(snapshot_id)
        WHERE sn.house_id=? AND s.gone_quantity IS NOT NULL
          AND sn.last_modified >= (SELECT MAX(last_modified) FROM ah_snapshots WHERE house_id=?) - ?
        GROUP BY s.item_id""", (HOUSE_ID, HOUSE_ID, days * 86400))
    med = _df(con, """
        SELECT s.item_id, s.market_unit FROM ah_item_stats s JOIN ah_snapshots sn USING(snapshot_id)
        WHERE sn.house_id=? AND s.market_unit > 0
          AND sn.last_modified >= (SELECT MAX(last_modified) FROM ah_snapshots WHERE house_id=?) - ?""",
              (HOUSE_ID, HOUSE_ID, days * 86400))
    if df.empty:
        return pd.DataFrame(columns=["item_id", "own_spd", "own_sale", "own_rate"])
    span = _df(con, "SELECT MIN(last_modified) AS a, MAX(last_modified) AS b FROM ah_snapshots WHERE house_id=? AND last_modified >= "
                    "(SELECT MAX(last_modified) FROM ah_snapshots WHERE house_id=?) - ?", (HOUSE_ID, HOUSE_ID, days * 86400))
    d = max((float(span["b"].iloc[0]) - float(span["a"].iloc[0])) / 86400, 1 / 24)
    df["own_spd"] = df["bought"] / d / OWN_SPD_SCALE
    df["own_rate"] = (df["bought"] / df["gone"] / OWN_RATE_SCALE).clip(0.05, 1.0).where(df["gone"] > 0)
    df = df.merge(med.groupby("item_id")["market_unit"].median().rename("own_sale").reset_index(), on="item_id", how="left")
    return df[["item_id", "own_spd", "own_sale", "own_rate"]]


# ---------------------------------------------------------------------------- when the house sells
# The hours of the day a house sells most (2026-11-29, the owner: "work on all" of the gold ideas, smarter selling:
# "the best hours to post"). Each hourly snapshot's listings bought since the one before (gone, not run out) are that
# hour's sales; each busy item's day is made into shares (so ammo and cloth don't drown the rest), and the shares
# averaged over the items. 24 shares by UTC hour, or None with too little to go on.
HOURS_MIN_ITEMS = 30        # items with HOURS_ITEM_UNITS bought in the window
HOURS_ITEM_UNITS = 20
HOURS_MIN_DAYS = 3
HOURS_GAP = (40 * 60, 80 * 60)   # seconds since the snapshot before: an hourly one
HOURS_MIN_SHARE = 0.20      # a 4-hour window with less than this of the day's sales isn't worth a "post then"


def sales_hours(con, house: int | None = None, days: int = OWN_DAYS) -> list | None:
    house = HOUSE_ID if house is None else house
    if house is None:
        return None
    # (only snapshots about an hour after the one before of their kind: one after a gap, the PC asleep or a failed pull,
    # holds several hours' sales and made those hours look busy)
    sn = _df(con, """SELECT snapshot_id, kind, last_modified AS t FROM ah_snapshots WHERE house_id=?
                     AND last_modified >= (SELECT MAX(last_modified) FROM ah_snapshots WHERE house_id=?) - ?
                     ORDER BY kind, last_modified""", (house, house, (days + 1) * 86400))
    if sn.empty or (sn["t"].max() - sn["t"].min()) < HOURS_MIN_DAYS * 86400:
        return None
    sn["gap"] = sn.groupby("kind")["t"].diff()
    ok = sn[(sn["gap"] >= HOURS_GAP[0]) & (sn["gap"] <= HOURS_GAP[1])]
    if ok.empty:
        return None
    df = _df(con, f"""
        SELECT s.item_id, s.snapshot_id, s.gone_not_short_quantity AS bought FROM ah_item_stats s
        WHERE s.gone_not_short_quantity > 0 AND s.snapshot_id IN ({",".join(str(int(i)) for i in ok["snapshot_id"])})""")
    if df.empty:
        return None
    df = df.merge(ok[["snapshot_id", "t"]], on="snapshot_id")
    df["h"] = ((df["t"] - 1800) // 3600 % 24).astype(int)   # (sold in the hour before the snapshot)
    per = df.groupby(["item_id", "h"])["bought"].sum().unstack(fill_value=0)
    per = per[per.sum(axis=1) >= HOURS_ITEM_UNITS]
    if len(per) < HOURS_MIN_ITEMS:
        return None
    per = per.reindex(columns=range(24), fill_value=0)
    shares = per.div(per.sum(axis=1), axis=0).mean(axis=0)
    return [round(float(x), 4) for x in shares]


def post_window(hours: list | None, width: int = 4, offset_s: int | None = None) -> dict | None:
    """the `width` hours in a row (yours: the PC's time zone, or offset_s from UTC) with most of the day's sales:
    {from, to, share}, or None"""
    if not hours or len(hours) != 24 or sum(hours) <= 0:
        return None
    import time as _t
    if offset_s is None:
        offset_s = _t.localtime().tm_gmtoff or 0
    total = float(sum(hours))
    best, at = -1.0, 0
    for h in range(24):
        s = sum(hours[(h + k) % 24] for k in range(width))
        if s > best:
            best, at = s, h
    if best / total < HOURS_MIN_SHARE * width / 4:
        return None
    start = (at + round(offset_s / 3600)) % 24
    return {"from": int(start), "to": int((start + width) % 24), "share": round(best / total, 3)}


# ---------------------------------------------------------------------------- realm sales (wowgold.realmsales)
# Sold per day on your own house from the hourly snapshots, vanished listings split into bought, cancelled and ran out
# (2026-11-22, the owner: "use it alongside the region numbers, not instead of them"). Checked against the owner's
# mailbox and the region numbers: it ranks items selling 100+ a day region-wide well (Spearman 0.83-0.89) at a steady
# ratio to region, is weak under ~20 a day, and some cancel-and-repost still reads as a sale.
# Realm sold/day is about this many times region's for busy items: realm / ratio is the realm figure on region's
# scale. The owner (2026-11-22): "use the measured value": each run measures it (measured_ratio, the median over the
# busy items with a confident realm figure); this is what it was on house 114 that day, used until REALM_RATIO_MIN_ITEMS
# such items exist (a new house, or a database from before the realm tables).
REALM_REGION_RATIO = 7.7
REALM_RATIO_MIN_ITEMS = 50
REALM_RATIO_RANGE = (2.0, 30.0)   # a measured ratio outside this is something broken, not the market: clipped to it
REALM_BUSY_SPD = 100.0       # region sold/day from which the realm figure is used alongside region's
REALM_MIN_CONF = 0.75        # realmsales.confidence the realm figure needs to be used at all
REALM_MAX_LIFT = 1.5         # alongside region's it can lower a busy item's sales freely but raise them at most this
                             # much: some cancel-and-repost reads as a sale (ammo ran 25x region on house 114, not 7x)
EXPIRES_SHARE = 0.2          # "mostly expires on your realm": realm under this share of what region predicts
EXPIRES_MIN_SPD = 20.0       # ...for items selling at least this many a day region-wide (under it the realm figure is weak)


def realm_sales(con, days: int = OWN_DAYS) -> pd.DataFrame:
    """Per item on your house (realmsales.per_item): realm_sold_per_day, realm_spd_conf, realm_expired_per_day and
    realm_seen_conf (how well its listings' fates are known, sold or ran out). Empty without classified snapshots."""
    cols = ["item_id", "realm_sold_per_day", "realm_spd_conf", "realm_expired_per_day", "realm_seen_conf"]
    if HOUSE_ID is None:
        return pd.DataFrame(columns=cols)
    from . import realmsales
    try:
        # a run asks for prices many times; the counts only change when a snapshot is classified (~1 s each read)
        newest = con.execute("SELECT MAX(snapshot_id), COUNT(*) FROM ah_fate_snapshots").fetchone()
        path = con.execute("PRAGMA database_list").fetchone()[2] or f"memory:{id(con)}"
        key = (path, HOUSE_ID, days, *newest)
        if key not in _REALM_CACHE:
            per = realmsales.per_item(con, HOUSE_ID, days)
            _REALM_CACHE.clear()
            _REALM_CACHE[key] = pd.DataFrame([(i, r.sold_per_day, r.confidence, r.expired_per_day, r.seen_confidence)
                                              for i, r in per.items()], columns=cols)
    except sqlite3.OperationalError:       # a database from before the realm sales tables
        return pd.DataFrame(columns=cols)
    return _REALM_CACHE[key].copy()


_REALM_CACHE: dict = {}


def with_realm_sales(df: pd.DataFrame, region: pd.Series, realm: pd.DataFrame) -> pd.DataFrame:
    """Adds the realm columns (realm_sales) and what the plan goes by:
      plan_sold_per_day - region sold/day (TSM's, else Goldfang's own estimate as before); for busy items
                          (REALM_BUSY_SPD+ region-wide, realm confidence REALM_MIN_CONF+) the mean of region's and the
                          realm figure on region's scale (/ the measured ratio: measured_ratio), at most REALM_MAX_LIFT x region's;
                          with no region figure, the realm one when it's confident
      mostly_expires    - the realm sells under EXPIRES_SHARE of what region predicts, and more of it runs out unsold
                          than sells (EXPIRES_MIN_SPD+ region-wide, fates known to REALM_MIN_CONF)
    region: TSM's DBRegionSoldPerDay (NaN without TSM), aligned with df. DBRegionSoldPerDay itself is left alone."""
    df = df.merge(realm, on="item_id", how="left")
    region = pd.to_numeric(region, errors="coerce").reset_index(drop=True)
    df = df.reset_index(drop=True)
    spd = pd.to_numeric(df["realm_sold_per_day"], errors="coerce")
    conf = pd.to_numeric(df["realm_spd_conf"], errors="coerce").fillna(0)
    busy = (region >= REALM_BUSY_SPD) & (conf >= REALM_MIN_CONF) & spd.notna()
    ratio = measured_ratio(spd[busy], region[busy])
    df.attrs["realm_region_ratio"] = ratio
    scaled = spd / ratio
    plan = pd.to_numeric(df["DBRegionSoldPerDay"], errors="coerce")
    plan = plan.where(~busy, ((region + scaled) / 2).clip(upper=region * REALM_MAX_LIFT))
    alone = region.isna() & (conf >= REALM_MIN_CONF) & spd.notna()
    df["plan_sold_per_day"] = plan.where(~alone, scaled)
    expired = pd.to_numeric(df["realm_expired_per_day"], errors="coerce").fillna(0)
    seen = pd.to_numeric(df["realm_seen_conf"], errors="coerce").fillna(0)
    df["mostly_expires"] = ((region >= EXPIRES_MIN_SPD) & (seen >= REALM_MIN_CONF) & spd.notna()
                            & (spd < region * ratio * EXPIRES_SHARE) & (expired > spd))
    return df


def measured_ratio(realm: pd.Series, region: pd.Series) -> float:
    """Realm sold/day over region's, the median over busy items with a confident realm figure (the median, as a few
    items read far off: ammo ran 25x on house 114, where most sit between 5 and 11). REALM_REGION_RATIO until there
    are REALM_RATIO_MIN_ITEMS of them; clipped to REALM_RATIO_RANGE."""
    r = (pd.to_numeric(realm, errors="coerce") / pd.to_numeric(region, errors="coerce")).replace([float("inf")], float("nan")).dropna()
    r = r[r > 0]
    if len(r) < REALM_RATIO_MIN_ITEMS:
        return REALM_REGION_RATIO
    return float(min(max(r.median(), REALM_RATIO_RANGE[0]), REALM_RATIO_RANGE[1]))


SCAN_DAYS = 7


def scan_prices(con, days: int = SCAN_DAYS) -> pd.DataFrame:
    """Prices from your own AH scans in game (addon_scans; Snipe browses in addon_live for items no scan has), for a
    player with no Battle.net API key (2026-11-15 review: without one the companion had no prices at all). In the
    API snapshot's columns: api_market = the median cheapest price over the last `days`, api_min and listed_qty from
    the newest scan. Not API data: kept as long as you like."""
    cut = int(__import__("time").time()) - days * 86400
    sc = _df(con, "SELECT item_id, t, min, qty FROM addon_scans WHERE t >= ? AND ruleset = ?", (cut, RULESET))
    live = _df(con, "SELECT item_id, t, price AS min FROM addon_live WHERE t >= ? AND ruleset = ?", (cut, RULESET))
    if sc.empty and live.empty:
        return pd.DataFrame(columns=["item_id", "api_market", "api_min", "listed_qty", "listed_auctions", "api_ts"])
    rows = []
    for src in (sc, live):
        if src.empty:
            continue
        latest = src.sort_values("t").groupby("item_id").tail(1).set_index("item_id")
        med = src.groupby("item_id")["min"].median()
        for iid in med.index:
            rows.append({"item_id": int(iid), "api_market": float(med[iid]), "api_min": float(latest.at[iid, "min"]),
                         "listed_qty": float(latest.at[iid, "qty"]) if "qty" in latest.columns and latest.at[iid, "qty"] == latest.at[iid, "qty"] else None,
                         "listed_auctions": None, "api_ts": int(latest.at[iid, "t"])})
    out = pd.DataFrame(rows)
    for c in ("api_market", "api_min", "listed_qty", "listed_auctions"):
        out[c] = pd.to_numeric(out[c], errors="coerce").astype(float)
    return out.drop_duplicates("item_id", keep="first")    # a full scan beats a Snipe browse price


# what current_prices reads besides the database (the run cache keys on them)
_PRICE_DEPS = ("RULESET", "HOUSE_ID", "USE_TSM", "FEED", "FEED_AT", "FEED_REGION", "OWN_SPD_SCALE", "OWN_RATE_SCALE",
               "RESET_CAP", "OVERSUPPLY_DAYS", "REALM_REGION_RATIO", "REALM_RATIO_MIN_ITEMS", "REALM_RATIO_RANGE",
               "REALM_BUSY_SPD", "REALM_MIN_CONF", "REALM_MAX_LIFT", "EXPIRES_SHARE", "EXPIRES_MIN_SPD",
               "own_market", "realm_sales", "scan_prices", "item_names", "feed_frame", "with_realm_sales")


def current_prices(con) -> pd.DataFrame:
    """One row per item: API (latest house snapshot) first, TSM realm/region values as fallback. Kept in a run cache
    (run_cache), FEED_USED set as the call that worked them out set it."""
    global FEED_USED

    def build():
        return _current_prices(con), FEED_USED
    df, FEED_USED = cached("current_prices", con, tuple(globals()[n] for n in _PRICE_DEPS), build)
    return df.copy()


def _current_prices(con) -> pd.DataFrame:
    api = _df(con, """
        SELECT s.item_id, s.market_unit AS api_market, s.min_unit AS api_min, s.quantity AS listed_qty,
               s.n_auctions AS listed_auctions, sn.last_modified AS api_ts
        FROM ah_item_stats s JOIN ah_snapshots sn USING(snapshot_id)
        WHERE sn.snapshot_id IN (SELECT MAX(snapshot_id) FROM ah_snapshots WHERE house_id=? GROUP BY kind)""", (HOUSE_ID,))
    # one row per item: if an item ever shows up in both the items and commodities snapshots, keep the newest
    api = api.sort_values("api_ts").drop_duplicates("item_id", keep="last")
    global FEED_USED
    scanned = api.empty
    fed = scanned and bool(FEED)
    FEED_USED = fed or (bool(FEED_REGION) and not USE_TSM)
    if fed:       # no snapshots of your own (no API key): the price feed's, worked out the same way (wowgold.pricefeed)
        feed = feed_frame()
        api, scanned = feed[["item_id", "api_market", "api_min", "listed_qty", "listed_auctions", "api_ts"]].copy(), False
    if scanned:   # no Battle.net snapshots of your house (no API key): your own scans in game
        api = scan_prices(con)
    tsm = pd.DataFrame() if not USE_TSM else _df(con, """
        SELECT CAST(substr(v.item, 3) AS INTEGER) AS item_id, v.source, v.value
        FROM apphelper_values v JOIN apphelper_blocks b USING(block_id)
        WHERE v.item GLOB 'i:[0-9]*' AND v.item NOT LIKE 'i:%:%'
          AND b.block_id IN (SELECT MAX(block_id) FROM apphelper_blocks GROUP BY tag, realm)
          AND v.source IN ('DBMarket','DBMinBuyout','DBRegionMarketAvg','DBRegionSaleAvg','DBRegionSoldPerDay','DBRegionSaleRate')""")
    if not tsm.empty:
        tsm = tsm.pivot_table(index="item_id", columns="source", values="value", aggfunc="last").reset_index()
    df = api.merge(tsm, on="item_id", how="outer") if not tsm.empty else api
    for c in ("DBMarket", "DBMinBuyout", "DBRegionMarketAvg", "DBRegionSaleAvg", "DBRegionSoldPerDay", "DBRegionSaleRate"):
        if c not in df:
            df[c] = float("nan")
    # without TSM (release plan section 5): Goldfang's own estimates from your house's snapshots, in TSM's columns, so
    # everything downstream works unchanged; sale_source says which it is (tooltips and the Market view show it)
    df["sale_source"] = "tsm"
    region = df["DBRegionSoldPerDay"].copy()        # TSM's own (NaN without it), before Goldfang's estimates fill in
    realm = realm_sales(con)
    if not USE_TSM:
        own = feed[["item_id", "own_spd", "own_sale", "own_rate"]].copy() if fed else own_market(con)
        if FEED_REGION:
            # the region's, over every house in the price feed (2026-11-26): first; your house's where it has none.
            # And your house alongside it as TSM's region and your realm figures go (with_realm_sales)
            reg = pd.DataFrame([(int(i), *(list(v) + [None] * 3)[:3]) for i, v in FEED_REGION.items()],
                               columns=["item_id", "reg_spd", "reg_sale", "reg_rate"])
            # (no listing of your whole house: the region's for everything you haven't scanned. 2026-11-27, another ruleset
            # whose house isn't found yet; 2026-12-22, a new player's, whose few scans left every other item without a price)
            df = df.merge(reg, on="item_id", how="outer" if scanned else "left")
            for col, est in (("DBRegionSoldPerDay", "reg_spd"), ("DBRegionSaleAvg", "reg_sale"), ("DBRegionSaleRate", "reg_rate")):
                df[col] = pd.to_numeric(df[col], errors="coerce").fillna(pd.to_numeric(df[est], errors="coerce"))
            df["sale_source"] = df["reg_spd"].notna().map({True: "goldfang_region", False: "goldfang"})
            region = pd.to_numeric(df["reg_spd"], errors="coerce")
            df = df.drop(columns=["reg_spd", "reg_sale", "reg_rate"])
            if realm.empty and not own.empty:
                # (no fates of your own: your house's own_spd, on the realm scale with_realm_sales divides back down by
                # measured_ratio: REALM_REGION_RATIO until there are enough busy items, then your house against the
                # region's. Not x OWN_SPD_SCALE: that put an item with no region figure at 1.23x what it was; 2026-11-26
                # review. Held to REALM_MAX_LIFT over the region's like any realm figure)
                realm = pd.DataFrame({"item_id": own["item_id"],
                                      "realm_sold_per_day": pd.to_numeric(own["own_spd"], errors="coerce") * REALM_REGION_RATIO,
                                      "realm_spd_conf": REALM_MIN_CONF, "realm_expired_per_day": float("nan"),
                                      "realm_seen_conf": 0.0})
        else:
            df["sale_source"] = "goldfang"
        df = df.merge(own, on="item_id", how="left")
        for col, est in (("DBRegionSoldPerDay", "own_spd"), ("DBRegionSaleAvg", "own_sale"), ("DBRegionSaleRate", "own_rate"),
                         ("DBMinBuyout", "api_min"), ("DBMarket", "api_market")):
            df[col] = pd.to_numeric(df[col], errors="coerce").fillna(pd.to_numeric(df[est], errors="coerce"))
        df = df.drop(columns=["own_spd", "own_sale", "own_rate"])
        df["DBRegionSaleAvg"] = df["DBRegionSaleAvg"] * asked_share(df["DBRegionSoldPerDay"])
    # your realm's own sold per day, alongside the region's (with_realm_sales: plan_sold_per_day, mostly_expires)
    df = with_realm_sales(df, region, realm)
    # Robust price: median of what's listed now (the live AH market, TSM's realm min buyout) and what actually sells
    # (the region sale average), so a single troll listing can't dominate. TSM's listing averages (DBMarket,
    # DBRegionMarketAvg) are left out: they include overpriced auctions that never sell, and in a falling launch
    # market they sat 40-150% over what things sold for (Runecloth 2026-11-13: 18s 82c listed avg vs 8s 50c sold).
    # With fewer than 3 sources a median is just a mean (item 833 had a 1.2M-gold troll region average and
    # a 21g sale average), so fall back to the lowest, which is conservative for valuations.
    pv = df[["api_market", "DBMinBuyout", "DBRegionSaleAvg"]]
    df["price"] = pv.median(axis=1, skipna=True).where(pv.notna().sum(axis=1) >= 3, pv.min(axis=1, skipna=True))
    # A market reset (someone buys out the cheap listings and relists high) makes both listing sources agree on a price
    # nobody pays: Waylaid Crate: Journeyman Fabrics on 2026-11-13 was listed at 84s, sold for ~17s 70c region-wide.
    # So the price never goes over RESET_CAP x what it sells for, where the item sells daily.
    sale = df["DBRegionSaleAvg"].where(df["DBRegionSoldPerDay"].fillna(0) >= 1)
    df["price"] = df["price"].where(sale.isna() | (df["price"] <= RESET_CAP * sale), RESET_CAP * sale)
    # What buying costs today: the mean of the cheapest 15% listed on your AH now (api_market), else its cheapest
    # listing, else the price. Not held to RESET_CAP: that's a value for what you hold or sell, and you can't buy under
    # the cheapest listing (2026-12-20, the owner: Copper Bar valued at 2s 55c, 1.5 x its 1s 70c region sale, with 3s
    # 45c the cheapest on the PvP AH, so the Buy tab's max skipped every mat of the crafts the plan said paid: "Why
    # does this say to do this in the gold tab if it's not going to let me buy the mats?"; "yes switch the plan to
    # today's AH prices"). Crafts and climbs cost what they buy at this (crafting_margins, profplan, the export)
    # (your own scans' api_market is a 7-day median, not today's: the newest scan's cheapest first there)
    now_cols = ["api_min", "api_market"] if scanned else ["api_market", "api_min"]
    df["buy_price"] = (pd.to_numeric(df[now_cols[0]], errors="coerce").fillna(pd.to_numeric(df[now_cols[1]], errors="coerce"))
                       .fillna(pd.to_numeric(df["DBMinBuyout"], errors="coerce")).fillna(df["price"]))
    df["price_source"] = df["api_market"].notna().map({True: "scan" if scanned else ("feed" if fed else "api+tsm")}).fillna(
        df["DBMarket"].notna().map({True: "tsm_realm"})).fillna("tsm_region")
    # Thin market: little trades (region-wide, or by your realm's figure where there's no region one), or almost
    # nothing listed on your AH right now.
    spd = df["plan_sold_per_day"]
    df["thin_market"] = (spd.fillna(0) < 1) | (df["listed_qty"].fillna(0) <= 2)
    # Oversupplied: what's listed on your AH would take more than OVERSUPPLY_DAYS of sales to clear (region-wide, with
    # your realm's alongside for busy items: with_realm_sales) (Sharpening Wheel on 2026-11-11: 1247 listed vs 21.5
    # sold/day = 58 days). Crafting more just sits there.
    df["days_of_supply"] = df["listed_qty"] / spd.where(spd > 0)
    df["oversupplied"] = df["days_of_supply"].fillna(0) > OVERSUPPLY_DAYS
    # Value changing hands per day in the region, at the robust price (DBRegionSaleAvg alone can be skewed by
    # one outlier sale; Dark Iron Ore showed a 20g sale average against a 56s market value on 2026-11-11).
    df["region_traded_per_day"] = df["price"].fillna(0) * df["DBRegionSoldPerDay"].fillna(0)
    # (whole ids, also when a frame started empty: an object index makes Series.get(id) look up by position)
    df["item_id"] = pd.to_numeric(df["item_id"], errors="coerce")
    df = df[df["item_id"].notna()].astype({"item_id": "int64"})
    df = df.merge(item_names(con), on="item_id", how="left")
    # items the Battle.net API doesn't know (404): "item 12345" rather than "nan" in the plan text
    missing = df["name"].isna()
    df.loc[missing, "name"] = ["item " + str(int(i)) for i in df.loc[missing, "item_id"]]
    return df


def snapshot_history(con) -> pd.DataFrame:
    """Hourly per-item rows from API snapshots."""
    df = _df(con, """
        SELECT s.item_id, sn.last_modified AS ts, sn.kind, s.market_unit, s.min_unit, s.median_unit, s.quantity,
               s.n_auctions, s.gone_not_short_quantity AS est_sold, s.gone_value AS est_sold_value
        FROM ah_item_stats s JOIN ah_snapshots sn USING(snapshot_id) WHERE sn.house_id=?""", (HOUSE_ID,))
    if not df.empty:
        df["time"] = pd.to_datetime(df["ts"], unit="s", utc=True).dt.tz_convert(dt.datetime.now().astimezone().tzinfo)
    return df


def daily_history(con) -> pd.DataFrame:
    """Per item and day (kept in a run cache: the house's whole history is read for it)."""
    return cached("daily_history", con, (HOUSE_ID, snapshot_history), lambda: _daily_history(con)).copy()


def _daily_history(con) -> pd.DataFrame:
    h = snapshot_history(con)
    if h.empty:
        return pd.DataFrame(columns=["item_id", "day", "market", "min", "listed_qty", "est_sold", "est_sold_value", "snapshots"])
    h["day"] = h["time"].dt.date
    g = h.groupby(["item_id", "day"])
    return g.agg(market=("market_unit", "median"), min=("min_unit", "min"), listed_qty=("quantity", "mean"),
                 est_sold=("est_sold", "sum"), est_sold_value=("est_sold_value", "sum"),
                 snapshots=("ts", "nunique")).reset_index()


# ----------------------------------------------------------------------------- trends


def trends(con, min_days: int = 2) -> pd.DataFrame:
    """Per item: price change vs 1 and 3 days ago, daily log-slope, demand spike vs trailing mean (kept in a run cache)."""
    return cached("trends", con, (HOUSE_ID, min_days, daily_history, item_names), lambda: _trends(con, min_days)).copy()


def _trends(con, min_days: int) -> pd.DataFrame:
    d = daily_history(con)
    if d.empty:
        return pd.DataFrame()
    out = []
    for iid, g in d.sort_values("day").groupby("item_id"):
        g = g.dropna(subset=["market"])
        if len(g) < min_days:
            continue
        p = g["market"].to_numpy()
        days = [(x - g["day"].iloc[0]).days for x in g["day"]]
        n = len(p)
        slope = None
        if n >= 3 and all(v > 0 for v in p):
            xs, ys = days, [math.log(v) for v in p]
            mx, my = sum(xs) / n, sum(ys) / n
            den = sum((x - mx) ** 2 for x in xs)
            slope = (math.exp(sum((x - mx) * (y - my) for x, y in zip(xs, ys)) / den) - 1) if den else None
        sold = g["est_sold"].fillna(0).to_numpy()
        base = sold[-8:-1].mean() if n >= 3 else float("nan")
        out.append({"item_id": iid, "days": n, "price_now": p[-1],
                    "chg_1d": p[-1] / p[-2] - 1 if n >= 2 and p[-2] else None,
                    "chg_3d": p[-1] / p[-4] - 1 if n >= 4 and p[-4] else None,
                    "daily_trend": slope, "est_sold_today": sold[-1], "est_sold_baseline": base,
                    "demand_ratio": (sold[-1] / base) if base and base > 0 else None})
    t = pd.DataFrame(out)
    if t.empty:
        return t
    t["decaying"] = pd.to_numeric(t["daily_trend"], errors="coerce").fillna(0) < -0.03
    t["demand_spike"] = pd.to_numeric(t["demand_ratio"], errors="coerce").fillna(0) >= 2.0
    return t.merge(item_names(con)[["item_id", "name", "item_class", "item_subclass"]], on="item_id", how="left")


def time_patterns(con) -> dict[str, pd.DataFrame]:
    """Est. sales by hour of day and day of week. Only meaningful after 7 / 14 days."""
    h = snapshot_history(con)
    if h.empty:
        return {"hours_of_data": 0}
    span_days = (h["ts"].max() - h["ts"].min()) / 86400
    h["hour"] = h["time"].dt.hour
    h["dow"] = h["time"].dt.day_name()
    by_hour = h.groupby("hour")["est_sold_value"].sum().reset_index()
    by_dow = h.groupby("dow")["est_sold_value"].sum().reset_index()
    return {"span_days": span_days, "by_hour": by_hour if span_days >= 7 else None, "by_dow": by_dow if span_days >= 14 else None}


# ----------------------------------------------------------------------------- crafting


def crafting_margins(con, addons: str, characters: dict | None = None) -> pd.DataFrame:
    """Every Forever recipe with an item output, priced at current market. Flags what you can craft."""
    T, recipes = _skillup(addons)
    thresholds = T.get("Thresholds") or {}
    trainer = {int(k): v for k, v in (T.get("TrainerFees") or {}).items()}      # spell -> [fee, req skill]
    scrolls = {int(k): v for k, v in (T.get("RecipeScrolls") or {}).items()}    # spell -> [recipe item, req skill]
    vbuy, vsell = vendor_prices(addons)
    prices = current_prices(con).set_index("item_id")
    from .goldmethods import capped_prices   # (a mat a vendor sells costs no more than that: Black Lotus at 50g)
    price = capped_prices(prices["price"].to_dict())
    buy = capped_prices(prices["buy_price"].to_dict())   # (a mat costs what buying it costs today: _current_prices)
    thin = prices["thin_market"].to_dict()
    names = prices["name"].to_dict()
    sold_pd = prices["DBRegionSoldPerDay"].to_dict()
    rate = prices["DBRegionSaleRate"].to_dict()
    from .opportunities import unit_deposits_lost, usual_prices
    lost = unit_deposits_lost(con, addons, rate, vsell)
    usual = usual_prices(con)
    learned, ranks = {}, {}
    for char, per in (characters or {}).items():
        for prof, info in per.items():
            for sp in info["spells"]:
                learned.setdefault(sp, []).append(char)
            if info.get("rank") is not None:
                ranks.setdefault(prof, {})[char] = info["rank"]
    rows = []
    for spell, r in recipes.items():
        if not r["output"] or not r["profession"]:
            continue
        out_item, out_qty = r["output"]
        cost, missing = 0.0, []
        for item, qty in r["reagents"]:
            p = vbuy.get(item) or buy.get(item)
            if p is None or (isinstance(p, float) and math.isnan(p)):
                missing.append(item)
            else:
                cost += p * qty
        sale = price.get(out_item)
        revenue, deposits, at_usual = None, 0.0, None
        if sale is not None and not math.isnan(sale):
            # (the deposits of the auctions that run out first come off, down to what a vendor pays; 2026-12-22, the
            # product review: a flip's profit had them off, a craft's not)
            ah = sale * (1 - AH_CUT)
            revenue = min(ah, net_sale(sale, vsell.get(out_item), lost(out_item))) * out_qty
            deposits = ah * out_qty - revenue
            # (the same at the lower of today's price and its usual one: a craft sells days from now. 2026-12-29, the
            # owner made a breastplate listed high that day: "so my gold making addon is losing me gold?")
            low = min(sale, usual.get(out_item) or sale)
            at_usual = min(low * (1 - AH_CUT), net_sale(low, vsell.get(out_item), lost(out_item))) * out_qty
        th = thresholds.get(spell)
        yellow = th[1] if isinstance(th, list) and len(th) > 1 else None
        orange = th[0] if isinstance(th, list) and th else None
        # Real learn requirement: trainer row, else the recipe item's requirement, else a non-placeholder orange.
        if spell in trainer:
            req, how, recipe_item = trainer[spell][1], f"trainer ({money(trainer[spell][0])})", None
        elif spell in scrolls:
            req, how, recipe_item = scrolls[spell][1], "recipe item", int(scrolls[spell][0])
        else:
            req, how, recipe_item = (orange if orange and orange > 1 else None), "unknown", None
        prof_ranks = ranks.get(r["profession"], {})
        can_learn = [c for c, rk in prof_ranks.items() if req is not None and rk >= req and c not in learned.get(spell, [])]
        profit = (revenue - cost) if revenue is not None and not missing else None
        profit_usual = (at_usual - cost) if at_usual is not None and not missing else None
        rows.append({"spell": spell, "profession": r["profession"], "item_id": out_item, "name": names.get(out_item),
                     "output_qty": out_qty, "cost": cost if not missing else None, "missing_prices": len(missing),
                     "revenue_net": revenue, "profit": profit, "profit_usual": profit_usual, "deposits_lost": deposits,
                     "margin": (profit / cost) if profit is not None and cost else None,
                     "region_sold_per_day": sold_pd.get(out_item), "region_sale_rate": rate.get(out_item),
                     "vendor_sell": vsell.get(out_item), "orange": orange, "yellow": yellow,
                     "required_skill": req, "learn_from": how, "recipe_item": recipe_item,
                     "recipe_item_price": buy.get(recipe_item) if recipe_item else None,   # (what buying it costs today)
                     "thin_market": bool(thin.get(out_item, True)),
                     "learned_by": ", ".join(learned.get(spell, [])), "learnable_by": ", ".join(can_learn)})
    df = pd.DataFrame(rows)
    if not df.empty:
        df["mine"] = df["learned_by"] != ""
    return df


def crafting_margin_history(con, addons: str, days: int = 14) -> pd.DataFrame:
    """Daily profit per recipe from daily median prices (API history only)."""
    T, recipes = _skillup(addons)
    vbuy, vsell = vendor_prices(addons)
    d = daily_history(con)
    if d.empty:
        return pd.DataFrame(columns=["spell", "day", "profit"])
    cutoff = max(d["day"]) - dt.timedelta(days=days)
    d = d[d["day"] >= cutoff]
    piv = d.pivot_table(index="day", columns="item_id", values="market")
    from .opportunities import unit_deposits_lost
    lost = unit_deposits_lost(con, addons, current_prices(con).set_index("item_id")["DBRegionSaleRate"].to_dict(), vsell)
    rows = []
    for spell, r in recipes.items():
        if not r["output"] or r["output"][0] not in piv:
            continue
        out_item, out_qty = r["output"]
        cols = [i for i, _ in r["reagents"] if i not in vbuy]
        if any(c not in piv for c in cols):
            continue
        for day in piv.index:
            sale = piv.at[day, out_item]
            cost = sum((vbuy.get(i) if i in vbuy else piv.at[day, i]) * q for i, q in r["reagents"])
            if pd.notna(sale) and pd.notna(cost):
                net = min(sale * (1 - AH_CUT), net_sale(sale, vsell.get(out_item), lost(out_item)))   # (as crafting_margins)
                rows.append({"spell": spell, "day": day, "profit": net * out_qty - cost})
    return pd.DataFrame(rows)


def newly_profitable(history: pd.DataFrame, lookback: int = 3) -> set[int]:
    """Recipes profitable on the latest day that were unprofitable on any of the previous `lookback` days."""
    out = set()
    if history.empty:
        return out
    for spell, g in history.sort_values("day").groupby("spell"):
        p = g["profit"].to_list()
        if len(p) >= 2 and p[-1] > 0 and any(x <= 0 for x in p[-1 - lookback:-1]):
            out.add(spell)
    return out


# ----------------------------------------------------------------------------- accounting


def sale_takings(con, addons: str | None = None):
    """f(item, qty, money) -> what a sold auction earned: its mail hands the deposit back with the takings, your own
    money, not revenue (TSM's records are without it already)"""
    model = []

    def takings(iid, qty, money) -> float:
        if not model:
            from .addon import deposit_model
            rate, low, _ = cached("deposit_model", con, (addons,), lambda: deposit_model(con, addons))
            model.append((rate, low, vendor_sells(con, addons)))
        rate, low, sells = model[0]
        return max((money or 0) - deposit(rate, low, sells.get(iid), int(qty or 1)), 0)
    return takings


def tsm_transactions(con, goldfang: bool = True, addons: str | None = None) -> dict[str, pd.DataFrame]:
    """Your AH and vendor transactions, in TSM's accounting shape. TSM's records, then (2026-11-15, Goldfang's own
    accounting) Goldfang's for everything after TSM's last record: its purchases from any window, the auction results
    from your mailbox and vendor sales. While TSM is loaded it sees every purchase too, so only what comes after it
    stops recording is added: nothing counts twice."""
    q = {t: _df(con, f"SELECT * FROM {t}") for t in ("tsm_sales", "tsm_buys", "tsm_expired", "tsm_cancelled", "tsm_income", "tsm_expense")}
    if goldfang:
        times = [int(q[t]["time"].max()) for t in ("tsm_sales", "tsm_buys", "tsm_expired", "tsm_cancelled")
                 if not q[t].empty and q[t]["time"].notna().any()]
        cutoff = max(times) if times else -1
        add = {"tsm_sales": [], "tsm_buys": [], "tsm_expired": [], "tsm_cancelled": []}
        takings = sale_takings(con, addons)
        row = lambda ch, t, iid, qty, **kw: dict(realm="Goldfang", item=f"i:{iid}", stack_size=1, quantity=int(qty), player=ch,
                                                 time=int(t), dup_index=0, first_run=0, **kw)
        try:
            for ch, t, iid, qty, unit, src in con.execute(
                    "SELECT character, t, item_id, qty, unit, source FROM addon_purchases WHERE t > ?", (cutoff,)):
                add["tsm_buys"].append(row(ch, t, iid, qty, price=int(unit), other_player=None,
                                           source="Vendor" if src in ("vendor", "merchant") else "Auction"))
            for ch, t, iid, qty, res, money in con.execute(
                    "SELECT character, t, item_id, qty, result, money FROM addon_outcomes WHERE t > ? AND item_id IS NOT NULL",
                    (cutoff,)):
                qty = int(qty or 1)
                if res == "sold" and money:
                    add["tsm_sales"].append(row(ch, t, iid, qty, price=int(round(takings(iid, qty, money) / qty)),
                                                 other_player=None, source="Auction"))
                elif res in ("expired", "cancelled"):
                    add["tsm_" + res].append(row(ch, t, iid, qty))
            for ch, t, iid, qty, money in con.execute(
                    "SELECT character, t, item_id, qty, money FROM addon_vendor_sales WHERE t > ?", (cutoff,)):
                add["tsm_sales"].append(row(ch, t, iid, qty, price=int(round(money / max(qty, 1))), other_player=None, source="Vendor"))
        except sqlite3.OperationalError:   # an older database without Goldfang's tables
            add = {}
        for t, extra in add.items():
            if extra:
                q[t] = pd.concat([q[t], pd.DataFrame(extra)], ignore_index=True) if not q[t].empty else pd.DataFrame(extra)
    for df in q.values():
        if "item" in df:
            df["item_id"] = df["item"].str.extract(r"^i:(\d+)", expand=False).astype("Int64")
    return q


def realized_profit(con, addons: str | None = None, crafted_items: set[int] | None = None,
                    deposit_rate: float = DEPOSIT_RATE) -> pd.DataFrame:
    """Per AH/COD sale: net revenue minus cost basis (FIFO purchases > craft cost > none)."""
    tx = tsm_transactions(con, addons=addons)
    sales = tx["tsm_sales"]
    if sales.empty:
        return pd.DataFrame()
    sales = sales[sales["source"].isin(["Auction", "COD"])].copy()
    if sales.empty:
        return pd.DataFrame()
    buys = tx["tsm_buys"].sort_values("time")
    lots: dict = {}
    for b in buys.itertuples():
        lots.setdefault(b.item_id, []).append([b.time, b.quantity, b.price])
    craft, mats = {}, {}
    if addons and crafted_items:
        m = crafting_margins(con, addons)
        mm = m[m["item_id"].isin(crafted_items)].dropna(subset=["cost"])
        each = mm["cost"] / mm["output_qty"]
        craft = each.groupby(mm["item_id"]).min().to_dict()
        recipes = _skillup(addons)[1]
        for i in each.groupby(mm["item_id"]).idxmin():
            uses = (recipes.get(mm.at[i, "spell"]) or {}).get("reagents", ())
            mats[mm.at[i, "item_id"]] = [(int(r), q / mm.at[i, "output_qty"]) for r, q in uses]

    def take_lots(item, need, t):
        """(what `need` of it, bought by time t, cost; how many weren't bought), oldest bought first, each used once"""
        cost = 0.0
        for lot in lots.get(item, []):
            if need <= 0:
                break
            if lot[0] <= t and lot[1] > 0:
                take = min(lot[1], need)
                cost, need = cost + take * lot[2], need - take
                lot[1] -= take
        return cost, need
    rows = []
    # (your crafts first: the mats they used are gone from what you bought, or ore bought for bars that sold was charged
    # again to ore you mined; 2026-12-22, the product review)
    sales["made"] = sales["item_id"].isin(list(craft))
    for s in sales.sort_values(["made", "time"], ascending=[False, True]).itertuples():
        cost, need = take_lots(s.item_id, s.quantity, s.time)
        basis = ["bought"] if need < s.quantity else []
        if need and s.item_id in craft:
            cost += need * craft[s.item_id]
            for r, q in mats.get(s.item_id, ()):
                take_lots(r, need * q, s.time)
            need = 0
            basis.append("crafted")
        rows.append({"time": s.time, "item_id": s.item_id, "quantity": s.quantity, "revenue_net": s.price * s.quantity,
                     "cost": cost, "basis": "+".join(sorted(set(basis))) or "gathered/looted (no cost)",
                     "unknown_cost_qty": need, "player": s.player})
    df = pd.DataFrame(rows).sort_values("time", kind="stable", ignore_index=True)
    df["profit"] = df["revenue_net"] - df["cost"]
    vsell = vendor_sells(con, addons)
    lost = []
    for t in ("tsm_expired", "tsm_cancelled"):
        e = tx[t]
        if not e.empty:
            lost.append(e.groupby("item_id")["quantity"].sum())
    if lost:
        lq = pd.concat(lost).groupby(level=0).sum()
        dep = {iid: q * vsell.get(int(iid), 0) * deposit_rate for iid, q in lq.items()}
        df["est_lost_deposits_item"] = df["item_id"].map(dep).fillna(0)
    else:
        df["est_lost_deposits_item"] = 0.0
    return df.merge(item_names(con)[["item_id", "name"]], on="item_id", how="left")


def deposits_gone(con, addons: str | None, since: float, until: float | None = None, keep=None) -> dict:
    """{item: deposits lost to your auctions of it that ran out or were canceled from `since` up to `until`}. keep: only
    these characters' (rulesets.keeper)"""
    from .addon import deposit_model
    rate, low, _ = deposit_model(con, addons)
    sells, tx, lost = vendor_sells(con, addons), tsm_transactions(con, addons=addons), {}
    for t in ("tsm_expired", "tsm_cancelled"):
        for r in tx[t].dropna(subset=["item_id"]).itertuples() if not tx[t].empty else ():
            iid, mine = int(r.item_id), keep is None or keep(str(r.player or "").split(" - ")[0])
            if mine and r.time >= since and (until is None or r.time < until):
                lost[iid] = lost.get(iid, 0) + deposit(rate, low, sells.get(iid), int(r.quantity))
    return lost


def sell_through(con) -> pd.DataFrame:
    """Per item, from TSM: units sold vs expired vs cancelled; plus Auctionator's pre-TSM aggregates."""
    tx = tsm_transactions(con)
    parts = {}
    s = tx["tsm_sales"]
    if not s.empty:
        s = s[s["source"].isin(["Auction", "COD"])]
        parts["sold"] = s.groupby("item_id")["quantity"].sum()
        parts["revenue_net"] = (s["price"] * s["quantity"]).groupby(s["item_id"]).sum()
    for t, k in (("tsm_expired", "expired"), ("tsm_cancelled", "cancelled")):
        if not tx[t].empty:
            parts[k] = tx[t].groupby("item_id")["quantity"].sum()
    tsm = pd.DataFrame(parts).fillna(0) if parts else pd.DataFrame()
    if not tsm.empty:
        for c in ("sold", "expired", "cancelled", "revenue_net"):
            if c not in tsm:
                tsm[c] = 0
        tot = tsm["sold"] + tsm["expired"] + tsm["cancelled"]
        tsm["sell_through"] = tsm["sold"] / tot.where(tot > 0)
        tsm["expire_rate"] = tsm["expired"] / tot.where(tot > 0)
        tsm["cancel_rate"] = tsm["cancelled"] / tot.where(tot > 0)
        tsm["source"] = "TSM"
        tsm = tsm.reset_index().rename(columns={"index": "item_id"})
    atr = _df(con, """SELECT a.item_id, a.units AS sold, a.net AS revenue_net, a.sales, a.posted, a.expired, a.cancelled, a.name
                      FROM auctionator_item_stats a
                      JOIN (SELECT realm, item_key, MAX(observed_at) m FROM auctionator_item_stats GROUP BY realm, item_key) l
                        ON a.realm=l.realm AND a.item_key=l.item_key AND a.observed_at=l.m""")
    if not atr.empty:
        tot = atr["sales"] + atr["expired"] + atr["cancelled"]
        atr["sell_through"] = atr["sales"] / tot.where(tot > 0)   # per auction (Auctionator counts auctions)
        atr["expire_rate"] = atr["expired"] / tot.where(tot > 0)
        atr["cancel_rate"] = atr["cancelled"] / tot.where(tot > 0)
        atr["source"] = "Auctionator (since Nov 7)"
    if tsm.empty and atr.empty:
        return pd.DataFrame()
    out = pd.concat([x for x in (tsm, atr) if not x.empty], ignore_index=True)
    names = item_names(con)[["item_id", "name"]].rename(columns={"name": "item_name"})
    out = out.merge(names, on="item_id", how="left")
    out["name"] = out["item_name"].fillna(out["name"]) if "name" in out else out["item_name"]
    return out.drop(columns=["item_name"])


def days_to_sell(con) -> pd.DataFrame:
    """Hours from your most recent Auctionator post of an item to each TSM auction sale of it."""
    sales = tsm_transactions(con)["tsm_sales"]
    posts = _df(con, "SELECT item_id, time FROM auctionator_posts ORDER BY time")
    if sales.empty or posts.empty:
        return pd.DataFrame()
    sales = sales[sales["source"] == "Auction"]
    rows = []
    by_item = posts.groupby("item_id")["time"].apply(list).to_dict()
    for s in sales.itertuples():
        prior = [t for t in by_item.get(s.item_id, []) if t <= s.time]
        if prior:
            rows.append({"item_id": s.item_id, "hours_to_sell": (s.time - prior[-1]) / 3600, "time": s.time})
    return pd.DataFrame(rows)


# ----------------------------------------------------------------------------- inventory & gold


MAIL_SENT_DAYS = 30   # mail sent to a character this long ago or more: returned or gone (the game's mail time)


def goldfang_mailboxes(db: dict | None, now: float | None = None) -> dict:
    """{character: {item: qty}}: each mailbox as Goldfang saw it when last opened (GoldfangDB.mailbox[name].items) plus
    what was mailed to that character since (.sent, newer than the snapshot and under MAIL_SENT_DAYS old). 2026-12-14,
    the owner: the inventory addon's mail record for his bank listed 210 Coarse Stone after he'd opened its empty
    mailbox and logged out (it adds what's sent and never takes out what's collected), and his warrior's crafting plan
    counted on it: "we should still count mailbox, but figure out a way for it to be correct"."""
    from .ingest import each, table_of   # (a bad value left out, not the whole plan stopped)
    now = time.time() if now is None else now
    out = {}

    def add(got: dict, items) -> None:
        @each(table_of(items).items())
        def _(x):
            got[int(x[0])] = got.get(int(x[0]), 0) + int(x[1] or 0)

    @each(table_of((db or {}).get("mailbox")).items())
    def _(x):
        name, b = x
        if not isinstance(b, dict):
            return
        t0 = float(b.get("t") or 0)
        got: dict = {}
        add(got, b.get("items"))
        sent = b.get("sent") or []

        @each(sent.values() if isinstance(sent, dict) else sent)
        def _(m):
            t = float((m or {}).get("t") or 0)
            if t > t0 and now - t < MAIL_SENT_DAYS * 86400:
                add(got, (m or {}).get("items"))
        if t0 or got:
            out[str(name)] = {i: q for i, q in got.items() if q > 0}
    return out


def _goldfang_db(con) -> dict | None:
    try:
        from .pipeline import latest_copy
        sv = latest_copy(con, "Goldfang.lua")
        return (saved_file(sv).get("GoldfangDB") or {}) if sv else None
    except Exception:  # noqa: BLE001  (a save file mid-write: the inventory addon's mail as before)
        return None


def gone(con) -> set[str]:
    """the characters forgotten in game (Settings > Bank and alts, GoldfangDB.gone: name -> when), for ones you deleted:
    nothing else says one is gone, and its last gold and bags counted for good (2026-12-22, the product review). Left out
    of gold, holdings, levels and professions; logging in on it brings it back"""
    g = (_goldfang_db(con) or {}).get("gone")
    return {str(n) for n in g} if isinstance(g, dict) else set()


def goldfang_held(db: dict | None) -> list[dict]:
    """What each character holds in its bags and bank by Goldfang's own count (GoldfangDB.held, Holdings.lua): rows as
    inventory_snapshots has them, less what is soulbound (bagsBound, bankBound). "told" False: a save from before it
    noted that, so inventory_value leaves gear out of it"""
    out = []
    held = (db or {}).get("held")
    for key, h in held.items() if isinstance(held, dict) else []:
        if not isinstance(h, dict):
            continue
        at = h.get("at") or h.get("bankAt")
        for part in ("bags", "bank"):
            counts, bound = h.get(part), h.get(part + "Bound")   # (item ids from 1 up without a gap would read as a list: none are)
            told, bound = bound is not None, bound if isinstance(bound, dict) else {}
            for iid, q in counts.items() if isinstance(counts, dict) else []:
                n = bound.get(iid)
                if isinstance(q, (int, float)) and isinstance(n, (int, float)):
                    q -= n
                if isinstance(iid, int) and isinstance(q, (int, float)) and q > 0:
                    out.append({"character": str(key).rsplit(" - ", 1)[0], "observed_at": int(at or time.time()),
                                "location": part, "item_id": iid, "quantity": int(q), "told": told})
    return out


def inventory_value(con, mailboxes: dict | None = None) -> pd.DataFrame:
    inv = _df(con, """SELECT i.* FROM inventory_snapshots i
                      JOIN (SELECT character, MAX(observed_at) m FROM inventory_snapshots GROUP BY character) l
                        ON i.character=l.character AND i.observed_at=l.m""")
    # each character's mail from Goldfang's own record where it has one (goldfang_mailboxes), not the inventory addon's
    gdb = _goldfang_db(con)
    # a character no inventory addon has recorded: Goldfang's own count (2026-12-22, the product review: without one the
    # companion thought every character held nothing, so plans bought mats you had), or one whose own count is over a day
    # newer: that addon was removed, and its last look stays for good
    own = pd.DataFrame(goldfang_held(gdb))
    if not own.empty:
        seen = inv.groupby("character")["observed_at"].max().to_dict() if not inv.empty else {}
        newer = own["observed_at"] > own["character"].map(seen).fillna(0) + 86400
        gear = {r[0] for r in con.execute("SELECT item_id FROM items WHERE item_class IN ('Weapon', 'Armor')")}
        if not inv.empty:
            # (its bank rows stay where Goldfang has never seen that bank: there's nothing newer to put in their place)
            banked = {str(k).rsplit(" - ", 1)[0] for k, h in (gdb.get("held") or {}).items()
                      if isinstance(h, dict) and h.get("bank") is not None}
            replaced = inv["character"].isin(set(own[newer]["character"]))
            inv = inv[~(replaced & ((inv["location"] != "bank") | inv["character"].isin(banked)))].reset_index(drop=True)
        own = own[newer & (own["told"].astype(bool) | ~own["item_id"].isin(gear))].drop(columns="told")
        if not own.empty:
            inv = pd.concat([inv, own], ignore_index=True) if not inv.empty else own.reset_index(drop=True)
    mb = goldfang_mailboxes(gdb) if mailboxes is None else mailboxes
    if mb and not inv.empty:
        obs = inv.groupby("character")["observed_at"].max().to_dict()
        inv = inv[~((inv["location"] == "mail") & inv["character"].isin(set(mb)))]
        rows = [{"character": c, "observed_at": int(obs.get(c, time.time())), "location": "mail", "item_id": i, "quantity": q}
                for c, items in mb.items() if c in obs for i, q in items.items()]
        if rows:
            inv = pd.concat([inv, pd.DataFrame(rows)], ignore_index=True)
    # Ledgerwright tracks auctions itself (posts, sales and returns as they happen); for characters it covers,
    # its list is used over Syndicator's, which only refreshes when the AH sends the full owned-auctions list.
    # Sold auctions and returns count until you open your mail (the gold or items are then in gold / Syndicator's mail).
    la = _df(con, "SELECT character, item_id, quantity, status, expires_at FROM addon_auctions")
    if not la.empty:
        now = time.time()
        la["location"] = ["auctions" if s == "active" and (e is None or e != e or e > now) else
                          "auction sold" if s == "sold" else "auction returns" for s, e in zip(la["status"], la["expires_at"])]
        la = la.groupby(["character", "location", "item_id"], as_index=False)["quantity"].sum()
        obs = inv.groupby("character")["observed_at"].max().to_dict() if not inv.empty else {}
        la["observed_at"] = la["character"].map(obs).fillna(int(time.time())).astype(int)
        if not inv.empty:
            inv = inv[~((inv["location"] == "auctions") & inv["character"].isin(set(la["character"])))]
        inv = pd.concat([inv, la[["character", "observed_at", "location", "item_id", "quantity"]]], ignore_index=True)
    if not inv.empty:
        inv = inv[~inv["character"].isin(gone(con))].reset_index(drop=True)
    if inv.empty:
        return inv
    p = current_prices(con).reindex(columns=["item_id", "price", "name", "DBRegionSoldPerDay", "realm_sold_per_day"])
    inv = inv.merge(p, on="item_id", how="left")
    cap = (inv["item_id"].map(vendor_sells(con)).fillna(0).astype(float) * NO_SALE_VENDOR_X).clip(lower=NO_SALE_MAX)
    # (capped only where no sale of it is known: none in the region, and none your own house's listings showed)
    unsold = (inv["DBRegionSoldPerDay"] == 0) & ~(pd.to_numeric(inv.pop("realm_sold_per_day"), errors="coerce") > 0)
    each = inv["price"].where(~(unsold & (inv["price"] > cap)), cap)
    inv["value"] = inv["quantity"] * each.fillna(0)
    return inv


def gold_history(con) -> pd.DataFrame:
    log = _df(con, "SELECT character, minute*60 AS ts, copper, 'tsm_log' AS source FROM gold_log")
    obs = _df(con, "SELECT character, observed_at AS ts, copper, source FROM gold_observations")
    df = pd.concat([log, obs], ignore_index=True)
    if df.empty:
        return df
    df = df[~df["character"].isin(gone(con))]
    df = df.sort_values("ts").drop_duplicates(["character", "ts"], keep="first")
    df["time"] = pd.to_datetime(df["ts"], unit="s", utc=True).dt.tz_convert(dt.datetime.now().astimezone().tzinfo)
    return df


def gold_per_played_hour(con) -> pd.DataFrame:
    """Between consecutive logouts: change in gold / change in /played, per character."""
    pl = _df(con, "SELECT character, observed_at, played_seconds, level FROM character_played ORDER BY character, observed_at")
    gold = _df(con, "SELECT character, observed_at, copper FROM gold_observations WHERE source='datastore'")
    if pl.empty or gold.empty:
        return pd.DataFrame()
    df = pl.merge(gold, on=["character", "observed_at"], how="inner").sort_values(["character", "observed_at"])
    df["d_played_h"] = df.groupby("character")["played_seconds"].diff() / 3600
    df["d_gold"] = df.groupby("character")["copper"].diff()
    df = df[df["d_played_h"] > 0.05]
    df["gold_per_hour"] = df["d_gold"] / df["d_played_h"]
    return df


# ----------------------------------------------------------------------------- gathering & groups


def gathering_value(con, addons: str, characters: dict) -> pd.DataFrame:
    """Value of your gathering professions' mats per day: TSM sales of them + change in held stock,
    divided by /played hours logged that day (all characters). Coarse until the addon logs sessions."""
    T, _ = _skillup(addons)
    gathered = {int(k) for k, v in (T.get("GatheredBy") or {}).items()
                if groups_mod.GATHERING.get(v) in {p for per in characters.values() for p in per}}
    if not gathered:
        return pd.DataFrame()
    from .goldmethods import capped_prices
    price = capped_prices(current_prices(con).set_index("item_id")["price"].to_dict())
    tx = tsm_transactions(con)["tsm_sales"]
    rows = {}
    if not tx.empty:
        s = tx[tx["item_id"].isin(gathered)].copy()
        s["day"] = _local_day(s["time"])
        for day, g in s.groupby("day"):
            rows.setdefault(day, {"sold_value": 0.0, "stock_change_value": 0.0})["sold_value"] += float((g["price"] * g["quantity"]).sum())
    inv = _df(con, "SELECT character, observed_at, item_id, SUM(quantity) q FROM inventory_snapshots GROUP BY character, observed_at, item_id")
    if not inv.empty:
        inv = inv[inv["item_id"].isin(gathered)]
        inv["value"] = inv["item_id"].map(price).fillna(0) * inv["q"]
        tot = inv.groupby(["character", "observed_at"])["value"].sum().reset_index().sort_values("observed_at")
        tot["delta"] = tot.groupby("character")["value"].diff()
        tot["day"] = _local_day(tot["observed_at"])
        for day, g in tot.dropna(subset=["delta"]).groupby("day"):
            rows.setdefault(day, {"sold_value": 0.0, "stock_change_value": 0.0})["stock_change_value"] += float(g["delta"].sum())
    pl = _df(con, "SELECT character, observed_at, played_seconds FROM character_played ORDER BY observed_at")
    played = {}
    if not pl.empty:
        pl["d"] = pl.groupby("character")["played_seconds"].diff()
        pl["day"] = _local_day(pl["observed_at"])
        played = (pl.dropna(subset=["d"]).groupby("day")["d"].sum() / 3600).to_dict()
    out = pd.DataFrame([{"day": d, **v, "played_hours": played.get(d)} for d, v in sorted(rows.items())])
    if not out.empty:
        out["value"] = out["sold_value"] + out["stock_change_value"]
        out["value_per_hour"] = out["value"] / out["played_hours"].where(out["played_hours"] > 0)
    return out


def tsm_item_groups(path: Path | None, profile: str | None = None) -> dict[int, str]:
    """item_id -> group path from a COPIED TradeSkillMaster.lua (current profile of the last character)."""
    if not path or not Path(path).exists():
        return {}
    from .luasv import load_savedvariables
    db = load_savedvariables(path)["TradeSkillMasterDB"]
    prof = profile or next(iter((db.get("_currentProfile") or {}).values()), None)
    items = db.get(f"p@{prof}@userData@items") or {}
    out = {}
    for k, g in items.items():
        m = k.split(":")
        if len(m) >= 2 and m[1].isdigit():
            out[int(m[1])] = g
    return out


def group_audit(con, item_groups: dict[int, str], depth: int = 4) -> pd.DataFrame:
    """Per group (first `depth` path levels): items, your sales/profit, inventory, market size."""
    if not item_groups:
        return pd.DataFrame()
    gdf = pd.DataFrame([{"item_id": i, "group": "`".join(g.split("`")[1:depth + 1]) or g} for i, g in item_groups.items()])
    prices = current_prices(con)[["item_id", "price", "region_traded_per_day", "listed_qty"]]
    gdf = gdf.merge(prices, on="item_id", how="left")
    gdf["market_per_day"] = gdf["region_traded_per_day"].fillna(0)
    st = sell_through(con)
    if not st.empty:
        st = st[st["source"] == "TSM"][["item_id", "sold", "revenue_net", "expired", "cancelled"]] if "source" in st else st
        gdf = gdf.merge(st, on="item_id", how="left")
    for c in ("sold", "revenue_net", "expired", "cancelled"):
        if c not in gdf:
            gdf[c] = 0
    inv = inventory_value(con)
    if not inv.empty:
        gdf = gdf.merge(inv.groupby("item_id")["value"].sum().rename("inventory_value").reset_index(), on="item_id", how="left")
    else:
        gdf["inventory_value"] = 0
    agg = gdf.groupby("group").agg(items=("item_id", "count"), items_on_ah=("listed_qty", lambda s: int(s.notna().sum())),
                                   region_market_per_day=("market_per_day", "sum"), units_sold=("sold", "sum"),
                                   revenue_net=("revenue_net", "sum"), expired=("expired", "sum"),
                                   cancelled=("cancelled", "sum"), inventory_value=("inventory_value", "sum")).reset_index()

    def verdict(r):
        if r["revenue_net"] > 0:
            return "earning"
        if r["inventory_value"] > 0:
            return "stock, no sales yet"
        if r["region_market_per_day"] < 10000 and r["items"] >= 20:
            return "dead weight (tiny market)"
        if r["region_market_per_day"] >= 100000:
            return "opportunity (big market, unused)"
        return "unused"
    agg["verdict"] = agg.apply(verdict, axis=1)
    return agg.sort_values(["revenue_net", "region_market_per_day"], ascending=False)


# ----------------------------------------------------------------------------- Ledgerwright addon logs


def sessions(con) -> pd.DataFrame:
    """Play sessions logged by the addon: duration, gold change, gold/hour (mail transfers included, but not moves between
    your own characters: own_money)."""
    s = _df(con, "SELECT * FROM addon_sessions WHERE stop IS NOT NULL ORDER BY start")
    if s.empty:
        return s
    s["hours"] = (s["stop"] - s["start"]) / 3600
    own = pd.to_numeric(s["own_money"], errors="coerce").fillna(0) if "own_money" in s else 0
    s["gold_change"] = s["stop_money"] - s["start_money"] - own
    s["gold_per_hour"] = s["gold_change"] / s["hours"].where(s["hours"] > 1 / 60)
    s["started"] = pd.to_datetime(s["start"], unit="s", utc=True).dt.tz_convert(dt.datetime.now().astimezone().tzinfo)
    return s


def gathering_sessions(con) -> pd.DataFrame:
    """Per session: value of mats the addon saw you gather (at current robust price) and value per hour."""
    s = sessions(con)
    g = _df(con, "SELECT * FROM addon_gathered")
    if s.empty or g.empty:
        return pd.DataFrame()
    from .goldmethods import capped_prices
    price = capped_prices(current_prices(con).set_index("item_id")["price"].to_dict())
    g["value"] = g["item_id"].map(price).fillna(0) * g["quantity"]
    rows = []
    for r in s.itertuples():
        w = g[(g["character"] == r.character) & (g["t"] >= r.start) & (g["t"] <= r.stop)]
        if w.empty:
            continue
        top = w.groupby("item_id")["quantity"].sum().sort_values(ascending=False)
        rows.append({"character": r.character, "started": r.started, "hours": r.hours, "zone": w["zone"].mode().iat[0] if w["zone"].notna().any() else None,
                     "items_gathered": int(w["quantity"].sum()), "value": float(w["value"].sum()),
                     "value_per_hour": float(w["value"].sum()) / r.hours if r.hours > 1 / 60 else None,
                     "top_item_id": int(top.index[0])})
    out = pd.DataFrame(rows)
    return out.merge(item_names(con)[["item_id", "name"]].rename(columns={"item_id": "top_item_id", "name": "top_item"}),
                     on="top_item_id", how="left") if not out.empty else out


def deposit_calibration(con, addons: str | None, window: int = 10) -> pd.DataFrame:
    """Match each logged deposit to the TSM post hint (same character, within `window` seconds) and
    compute deposit / (vendor sell x quantity). The median is the deposit_rate to put in wowgold.toml."""
    d = _df(con, "SELECT * FROM addon_deposits")
    h = _df(con, "SELECT * FROM tsm_post_hints")
    # Ledgerwright's auction list knows the item and posted quantity behind each auction ID (sold parts are
    # stored under -ID): an exact match, but only where it recorded the quantity at posting
    la = {(r[0], abs(int(r[1]))): (int(r[2]), int(r[3])) for r in
          con.execute("SELECT character, auction_id, item_id, posted_qty FROM addon_auctions WHERE posted_qty IS NOT NULL")}
    if d.empty or (h.empty and not la):
        return pd.DataFrame()
    if not h.empty:
        h["item_id"] = h["item"].str.extract(r"^i:(\d+)", expand=False).astype("Int64")
    vsell = vendor_sells(con, addons)
    names = item_names(con).set_index("item_id")
    rows = []
    for x in d.itertuples():
        exact = la.get((x.character, int(x.auction_id))) if x.auction_id == x.auction_id and x.auction_id is not None else None
        if exact:
            iid, qty = exact
        else:
            c = h[(h["character"] == x.character) & ((h["time"] - x.t).abs() <= window)] if not h.empty else h
            if len(c) != 1:   # ambiguous or unmatched
                continue
            iid, qty = int(c.iloc[0]["item_id"]), int(c.iloc[0]["quantity"])
        vs = vsell.get(iid)
        rows.append({"time": x.t, "item_id": iid, "name": names["name"].get(iid) if iid in names.index else None,
                     "quantity": qty, "deposit": x.copper, "vendor_sell": vs,
                     "rate": x.copper / (vs * qty) if vs else None, "matched": "auction id" if exact else "TSM post time"})
    return pd.DataFrame(rows)
