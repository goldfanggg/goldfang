"""The price feed (2026-11-25, the owner: "cant they pull the ah data from a resource I host after I pull it?"; players
won't make Battle.net API keys). The author's own API pull works out each auction house's prices, and the share server
sends them to Goldfang installs, so a companion without keys has prices from the first run.

Blizzard's Developer API Terms of Use (checked 2026-11-25, last updated 2019-10-01) allow distributing the data "to end
users for their personal use via Your Application", not to anyone else (2.5, 2.9), free (2.2), credited to Blizzard
(2.13) and nothing older than 30 days (2.18). So:
  - the feed is the figures Goldfang works out (market, cheapest, listed, sold a day, sale price, sale rate, flips) from the
    last OWN_DAYS of snapshots, never the raw listings, and the server sends it only to registered installs;
  - the producer's own snapshots are kept OWN_DAYS + 1 (8), the file is refused past PRICES_MAX_AGE (29 days)
    by the server and here;
  - SOURCE goes with it, and the companion shows it.

    python -m wowgold.pricefeed produce [--region us,eu] [--houses 114,115] [--upload]   # the author's side
    python -m wowgold.pricefeed fetch                                     # a player's side: download the feed

The producer keeps its own database per region (data/pricefeed.sqlite for the US, data/pricefeed-<region>.sqlite for
another), apart from your own pipeline's.
"""
from __future__ import annotations

import argparse
import gzip
import json
import os
import time
import urllib.error
import urllib.request
import zlib
from pathlib import Path

from . import net

SOURCE = "Auction house data from Blizzard Entertainment's World of Warcraft API, worked out by Goldfang"
MAX_AGE = 29 * 86400        # Blizzard's API terms: nothing older than 30 days
FIELDS = ("market", "min", "listed", "auctions", "spd", "sale", "rate")


# ------------------------------------------------------------------------------------------------ the author's side
def house_rows(con, house: int) -> dict:
    """{item: [market, min, listed, auctions, sold a day, sale price, sale rate]} for one house from con's snapshots"""
    from . import analytics as A
    old = A.HOUSE_ID
    A.HOUSE_ID = house
    try:
        latest = A._df(con, """
            SELECT s.item_id, s.market_unit, s.min_unit, s.quantity, s.n_auctions, sn.last_modified
            FROM ah_item_stats s JOIN ah_snapshots sn USING(snapshot_id)
            WHERE sn.snapshot_id IN (SELECT MAX(snapshot_id) FROM ah_snapshots WHERE house_id=? GROUP BY kind)""", (house,))
        own = A.own_market(con)
    finally:
        A.HOUSE_ID = old
    if latest.empty:
        return {}
    latest = latest.sort_values("last_modified").drop_duplicates("item_id", keep="last")
    own = {int(r.item_id): r for r in own.itertuples()} if not own.empty else {}

    def num(v, nd=0):
        try:
            f = float(v)
        except (TypeError, ValueError):
            return None
        if f != f:
            return None
        return int(round(f)) if nd == 0 else round(f, nd)
    out = {}
    for r in latest.itertuples():
        o = own.get(int(r.item_id))
        out[int(r.item_id)] = [num(r.market_unit), num(r.min_unit), num(r.quantity), num(r.n_auctions),
                               num(o.own_spd, 2) if o is not None else None, num(o.own_sale) if o is not None else None,
                               num(o.own_rate, 3) if o is not None else None]
    return out


# ---- each house's price history (2026-11-28, the owner: "Sure", to raid prep's "should the server send each house's
# price history"): a house priced from the feed alone (another ruleset's, or any player without API keys) had no
# snapshots of its own, so no trends, no dips or rises, no low and high, and no pre-raid price for the raid-week watch
# ("noHistory": every raid verdict "watch"). The producer has the hourly snapshots, so it works those out as the
# companion does from its own (opportunities.price_trends, raidprep._history and baseline) and sends them per house:
#   chg7, hrs7   the change over the last TREND_DAYS (7) and the hours it spans: the trend, and a slide
#   chg2, hrs2   over DIP_DAYS (2): dips and rises
#   chg3, hrs3   over SLIDE_RECENT_DAYS (3): a slide still falling
#   lo7, hi7     the lowest and highest market price over the 7 days
#   base         the median market price over the BASELINE_DAYS (7) before raids open, before then the last 7 days:
#                from feed_daily, the producer's daily medians kept DAILY_DAYS (the snapshots are kept 8 days; the
#                pre-raid week is needed to Dec 23, the last selling day)
# ---- each version's price (2026-12-19, the owner on two tooltips: "why doesnt the tool tip ref the item, different
# versions are worth different prices"): an item with a random suffix sells "of the Bear" and "of the Eagle" at prices
# nine times apart (house 114: the median item with versions, the dearest against the cheapest). Most versions have one
# or two listings up at a time, so a version's price is the median of its snapshots' over VAR_DAYS, and only a version
# seen in VAR_SEEN snapshots or more gets one (the game falls back to the item's price, "all versions", for the rest).
#   market   the median of the version's market price in each snapshot it was in
#   listed   how many are up now (the newest snapshot; 0 if none)
#   seen     the snapshots it was in
VAR_FIELDS = ("market", "listed", "seen")
VAR_DAYS, VAR_SEEN = 7, 3


def house_variants(con, house: int) -> dict:
    """{item: {variant: [..VAR_FIELDS]}} for one house's items with two or more versions priced (bnet.variant_stats)"""
    import statistics
    rows = con.execute(
        "SELECT v.item_id, v.variant, v.market_unit, v.quantity, sn.snapshot_id FROM ah_variant_stats v JOIN ah_snapshots sn "
        "ON sn.snapshot_id = v.snapshot_id WHERE sn.house_id=? AND sn.kind='items' AND v.market_unit > 0 AND "
        "sn.last_modified >= (SELECT MAX(last_modified) FROM ah_snapshots WHERE house_id=? AND kind='items') - ?",
        (house, house, VAR_DAYS * 86400)).fetchall()
    if not rows:
        return {}
    newest = max(r[4] for r in rows)
    by: dict = {}
    for iid, v, m, q, sid in rows:
        e = by.setdefault(iid, {}).setdefault(v, [[], 0])
        e[0].append(m)
        if sid == newest:
            e[1] = q
    out = {}
    for iid, vs in by.items():
        keep = {v: [int(round(statistics.median(ms))), q, len(ms)] for v, (ms, q) in vs.items() if len(ms) >= VAR_SEEN}
        if len(keep) >= 2:
            out[iid] = keep
    return out


def vars_for(feed: dict, house: int | None) -> dict:
    """{item: {variant: {VAR_FIELDS name: value}}} of a house in the feed, or {} (an older feed has none)"""
    h = (feed.get("houses") or {}).get(str(house)) if house else None
    names = feed.get("varFields") or []
    return {int(i): {v: dict(zip(names, x)) for v, x in vs.items()} for i, vs in (h or {}).get("vars", {}).items()}


HIST_FIELDS = ("chg7", "hrs7", "chg2", "hrs2", "chg3", "hrs3", "lo7", "hi7", "base")
DAILY_DAYS = 29   # (Blizzard's API terms: nothing older than 30 days)


def _ensure_daily(con) -> None:
    con.execute("CREATE TABLE IF NOT EXISTS feed_daily (house_id INTEGER, item_id INTEGER, day TEXT, med INTEGER, "
                "PRIMARY KEY (house_id, item_id, day))")


def record_daily(con, house: int, now: int | None = None) -> int:
    """feed_daily's rows for the house's last two days (today's so far, and yesterday's whole): the median market price
    of each day's snapshots (UTC days). Older days stay as they were; past DAILY_DAYS they go. Rows written"""
    import pandas as pd
    _ensure_daily(con)
    now = int(now or time.time())
    since = (now // 86400 - 1) * 86400
    df = pd.read_sql_query("SELECT s.item_id, sn.last_modified AS t, s.market_unit FROM ah_item_stats s JOIN ah_snapshots "
                           "sn ON sn.snapshot_id = s.snapshot_id WHERE sn.house_id=? AND s.market_unit > 0 AND "
                           "sn.last_modified >= ?", con, params=(house, since))
    n = 0
    if not df.empty:
        df["day"] = pd.to_datetime(df["t"], unit="s", utc=True).dt.strftime("%Y-%m-%d")
        med = df.groupby(["item_id", "day"])["market_unit"].median().round().astype(int)
        rows = [(house, int(i), d, int(v)) for (i, d), v in med.items()]
        con.executemany("INSERT OR REPLACE INTO feed_daily VALUES (?,?,?,?)", rows)
        n = len(rows)
    cut = time.strftime("%Y-%m-%d", time.gmtime(now - DAILY_DAYS * 86400))
    con.execute("DELETE FROM feed_daily WHERE house_id=? AND day < ?", (house, cut))
    return n


def trends(rows, days: int) -> dict:
    """{item: (change, hours)} as opportunities.price_trends works them out, over rows (item_id, t, market_unit) of one
    house, all at once (2026-12-08: the same code, opportunities.trends_of)"""
    from . import opportunities as O
    if rows.empty:
        return {}
    return O.trends_of(rows, rows["t"].max() - days * 86400)


def house_hist(con, house: int, now: int | None = None) -> dict:
    """{item: [..HIST_FIELDS]} for one house, from con's snapshots and feed_daily"""
    import datetime as dt
    import pandas as pd
    from . import analytics as A, opportunities as O, raidprep as RP
    _ensure_daily(con)
    rows = pd.read_sql_query("SELECT s.item_id, sn.last_modified AS t, s.market_unit FROM ah_item_stats s JOIN "
                             "ah_snapshots sn ON sn.snapshot_id = s.snapshot_id WHERE sn.house_id=? AND s.market_unit > 0 "
                             "AND sn.last_modified >= (SELECT MAX(last_modified) FROM ah_snapshots WHERE house_id=?) - ?",
                             con, params=(house, house, O.TREND_DAYS * 86400))
    t7, t2, t3 = (trends(rows, d) for d in (O.TREND_DAYS, O.DIP_DAYS, RP.SLIDE_RECENT_DAYS))
    lohi = rows.groupby("item_id")["market_unit"].agg(["min", "max"]) if not rows.empty else None
    # the pre-raid price: the days before raids open, or before then the last BASELINE_DAYS up to today
    today = dt.datetime.fromtimestamp(int(now or time.time()), dt.timezone.utc).date()
    end = min(today + dt.timedelta(days=1), A.RAID_UNLOCK)
    lo_day = (end - dt.timedelta(days=RP.BASELINE_DAYS)).isoformat()
    daily = pd.read_sql_query("SELECT item_id, med FROM feed_daily WHERE house_id=? AND day >= ? AND day < ?", con,
                              params=(house, lo_day, end.isoformat()))
    base = daily.groupby("item_id")["med"].median().round().astype(int).to_dict() if not daily.empty else {}
    out = {}
    for iid in sorted(set(t7) | set(t2) | set(t3) | set(base) | (set(lohi.index) if lohi is not None else set())):
        v = []
        for t in (t7, t2, t3):
            c = t.get(iid)
            v += [round(c[0], 3), int(round(c[1]))] if c else [None, None]
        if lohi is not None and iid in lohi.index:
            v += [int(lohi.at[iid, "min"]), int(lohi.at[iid, "max"])]
        else:
            v += [None, None]
        v.append(int(base[iid]) if iid in base else None)
        out[int(iid)] = v
    return out


# ---- the raid lockout's price pattern (2026-12-15, the engagement review's "weekly ritual for raid night", the owner:
# "build the measured version"). The review said raid mats sell best the day before the reset; the one lockout so far
# (raids opened Dec 9) had them highest on the days after it. So it's measured, never assumed: from feed_daily, each
# house's day medians by day of the lockout (0 the reset's weekday: Tuesday in the Americas, Wednesday in Europe and
# Asia's), each against that house's median for the week, the median across houses; an item's best day is sent only
# when LOCKOUT_WEEKS whole lockouts since raids opened have it LOCKOUT_LIFT or more over the week on average, and each
# of them has it at least half that (one week's spike isn't a pattern), from LOCKOUT_HOUSES or more houses a day.
#   lockout = {"resetDay": the reset's weekday (0 Monday), "weeks": whole lockouts measured,
#              "items": {item: [best day (0-6 from the reset), its lift (0.18: 18% over the week), lockouts]}}
LOCKOUT_WEEKS = 2
LOCKOUT_LIFT = 0.10
LOCKOUT_HOUSES = 4
RESET_WEEKDAY = {"us": 1, "eu": 2, "kr": 2, "tw": 2}


def lockout(con, region: str, now: int | None = None) -> dict:
    """the region's lockout pattern from feed_daily (above), or {} before raids open"""
    import datetime as dt
    import pandas as pd
    from . import analytics as A
    _ensure_daily(con)
    wd = RESET_WEEKDAY.get(region, 1)
    today = dt.datetime.fromtimestamp(int(now or time.time()), dt.timezone.utc).date()
    start = A.RAID_UNLOCK - dt.timedelta(days=(A.RAID_UNLOCK.weekday() - wd) % 7)   # (the lockout raids opened in)
    out = {"resetDay": wd, "weeks": 0, "items": {}}
    whole = (today - start).days // 7   # (whole lockouts before today's)
    if whole <= 0:
        return out
    df = pd.read_sql_query("SELECT house_id, item_id, day, med FROM feed_daily WHERE day >= ? AND day < ? AND med > 0",
                           con, params=(start.isoformat(), (start + dt.timedelta(days=7 * whole)).isoformat()))
    out["weeks"] = whole
    if df.empty:
        return out
    days = (pd.to_datetime(df["day"]).dt.date - start).map(lambda d: d.days)
    df = df.assign(week=days // 7, idx=days % 7)
    key = ["house_id", "item_id", "week"]
    df = df[df.groupby(key)["med"].transform("count") == 7]        # (a house's whole week of the item)
    if df.empty:
        return out
    df = df.assign(rel=df["med"] / df.groupby(key)["med"].transform("median"))
    prof = df.groupby(["item_id", "week", "idx"]).agg(rel=("rel", "median"), n=("house_id", "nunique")).reset_index()
    prof = prof[prof["n"] >= LOCKOUT_HOUSES]
    for item, g in prof.groupby("item_id"):
        weeks = [w for w, x in g.groupby("week") if len(x) == 7]
        if len(weeks) < LOCKOUT_WEEKS:
            continue
        g = g[g["week"].isin(weeks)]
        mean = g.groupby("idx")["rel"].mean()
        best = int(mean.idxmax())
        lift = float(mean[best]) - 1
        if lift < LOCKOUT_LIFT:
            continue
        if (g[g["idx"] == best]["rel"] < 1 + LOCKOUT_LIFT / 2).any():
            continue
        out["items"][str(int(item))] = [best, round(lift, 3), len(weeks)]
    return out


def lockout_line(items: dict) -> str:
    """the pattern's items as one line for the addon, "|13510=1,25,2|...": item, its best day, percent over, weeks. (2026-12-23:
    2,260 items the day two whole lockouts were in, a Lua table each: 301 KB in every player's memory; the line is 30)"""
    return "".join(f"|{int(i)}={v[0]},{round(v[1] * 100)},{v[2]}" for i, v in sorted(items.items(), key=lambda kv: int(kv[0])))


def lockout_of(feed: dict) -> dict:
    """the feed's lockout pattern: {"resetDay", "weeks", "items": {item: (best, lift, lockouts)}}, or {} (an older
    feed, or a bad one)"""
    lo = feed.get("lockout") if isinstance(feed, dict) else None
    if not isinstance(lo, dict) or not isinstance(lo.get("items"), dict):
        return {}
    items = {}
    for i, v in lo["items"].items():
        if (isinstance(v, list) and len(v) == 3 and isinstance(v[0], int) and 0 <= v[0] <= 6
                and isinstance(v[1], (int, float)) and isinstance(v[2], int)):
            items[int(i)] = (v[0], float(v[1]), v[2])
    return {"resetDay": int(lo.get("resetDay") or 0), "weeks": int(lo.get("weeks") or 0), "items": items}


# Each house's flips (2026-12-22, the product review: only a PC with its own API keys has the listings flips are found in,
# so a player on the feed never had one, though the store page promises them). Worked out here from the producer's newest
# listings by the companion's own rule (opportunities.flips), and sent as figures: what to buy, how many, under what price
FLIP_FIELDS = ("item", "qty", "max", "cost", "sell", "profit", "spd", "hold")
FLIP_DEPOSIT = (0.2, 100)      # an auction's deposit: 20% of the vendor price, 1s at least (addon.deposit_model's figures)
FLIP_MAX_AGE = 24 * 3600       # an older feed's flips are gone by now


def house_flips(con, house: int, region: dict) -> list:
    """[[FLIP_FIELDS]] of one house, strict flips then hold flips; region: region_rows of the whole feed"""
    from . import analytics as A
    from . import opportunities as O
    kept = {k: getattr(A, k) for k in ("HOUSE_ID", "USE_TSM", "FEED", "FEED_REGION", "FEED_USED", "FEED_HIST")}
    A.HOUSE_ID, A.USE_TSM, A.FEED, A.FEED_REGION, A.FEED_HIST = house, False, {}, region, {}
    try:
        f = O.flips(con, None, FLIP_DEPOSIT[0], dep_min=FLIP_DEPOSIT[1])
    finally:
        for k, v in kept.items():
            setattr(A, k, v)
    return [[int(x.get(k) or 0) if k != "spd" else x["spd"] for k in FLIP_FIELDS] for x in f["list"] + f["hold"]]


def flips_for(feed: dict, house: int | None, now: float | None = None) -> dict:
    """{"at", "list", "hold"} as opportunities.flips gives them, from a house in the feed; {} without any (an older feed,
    or one past FLIP_MAX_AGE)"""
    h = (feed.get("houses") or {}).get(str(house)) if house else None
    names, rows = feed.get("flipFields") or [], (h or {}).get("flips")
    at = int((h or {}).get("at") or 0)
    if not isinstance(rows, list) or not set(FLIP_FIELDS) <= set(names) or (now or time.time()) - at > FLIP_MAX_AGE:
        return {}
    out = {"at": at, "list": [], "hold": []}
    for r in rows:
        if not (isinstance(r, list) and len(r) == len(names) and all(isinstance(x, (int, float)) for x in r)):
            continue
        x = dict(zip(names, r))
        if x["item"] > 0 and x["qty"] > 0 and x["max"] > 0 and x["sell"] > x["max"]:
            hold = x.pop("hold")
            out["hold" if hold else "list"].append({**{k: x[k] for k in FLIP_FIELDS if k != "hold"}, **({"hold": True} if hold else {})})
    return out


def build(con, houses: list[dict], region: str, now: int | None = None) -> dict:
    """the feed: {v, at, region, source, fields, histFields, houses: {house: {name, at, items, hist}}}"""
    now = int(now or time.time())
    out = {"v": 1, "at": now, "region": region, "source": SOURCE, "fields": list(FIELDS),
           "histFields": list(HIST_FIELDS), "varFields": list(VAR_FIELDS), "flipFields": list(FLIP_FIELDS),
           "houses": {}}
    for h in houses:
        rows = house_rows(con, int(h["id"]))
        if not rows:
            continue
        at = con.execute("SELECT MAX(last_modified) FROM ah_snapshots WHERE house_id=?", (int(h["id"]),)).fetchone()[0]
        hist = house_hist(con, int(h["id"]), now)
        out["houses"][str(h["id"])] = {"name": h.get("name") or "", "at": int(at or now),
                                       "items": {str(i): v for i, v in sorted(rows.items())},
                                       "hist": {str(i): v for i, v in hist.items() if i in rows}}
        try:   # (when it sells most, by UTC hour: the Post tab's "most sales between", 2026-11-29)
            from . import analytics as A
            hrs = A.sales_hours(con, int(h["id"]))
        except Exception:  # noqa: BLE001  (only adds)
            hrs = None
        if hrs:
            out["houses"][str(h["id"])]["hours"] = [int(round(x * 1000)) for x in hrs]
        try:   # (each version's price: house_variants)
            vs = house_variants(con, int(h["id"]))
        except Exception:  # noqa: BLE001  (only adds; a database from before ah_variant_stats has none)
            vs = {}
        if vs:
            out["houses"][str(h["id"])]["vars"] = {str(i): v for i, v in sorted(vs.items())}
    sold = region_rows(out)
    for hid, h in out["houses"].items():
        try:
            h["flips"] = house_flips(con, int(hid), sold)
        except Exception:  # noqa: BLE001  (only adds)
            pass
    try:   # (the raid lockout's price pattern, measured across the region's houses: lockout() above)
        out["lockout"] = lockout(con, region, now)
    except Exception:  # noqa: BLE001  (only adds)
        pass
    # (its time is its newest house's, not now: a run whose pulls all failed sends what it had with its old time, and
    # the server's health page shows it going stale; 2026-11-26 review)
    if out["houses"]:
        out["at"] = min(now, max(h["at"] for h in out["houses"].values()))
    return out


REGIONS = ("us", "eu", "kr", "tw")   # (the share server's)


def store_paths(root: Path, region: str) -> tuple[Path, Path]:
    """the producer's snapshot database and raw-listings folder for a region. Each region has its own: Forever's houses
    have the same ids in the US and the EU (110-125, checked 2026-11-28) and the tables are keyed by house. The US keeps
    the names it had before there were two (the VPS's database carries on)"""
    if region == "us":
        return root / "data" / "pricefeed.sqlite", root / "data" / "pricefeed_raw"
    return root / "data" / f"pricefeed-{region}.sqlite", root / "data" / f"pricefeed_raw-{region}"


def namespace_for(api: dict, region: str) -> str:
    """the dynamic namespace for a region: wowgold.toml's api.namespace, its "-us" swapped for the region's"""
    ns = api.get("namespace") or "dynamic-forever-us"
    return ns[:-3] + "-" + region if ns.endswith("-us") and region != "us" else ns


def regions_of(cfg: dict, given: str = "") -> list[str]:
    """the regions to produce: --region (comma list), else wowgold.toml's prices.regions, else api.region (auto: us)"""
    rs = ([r.strip().lower() for r in given.split(",") if r.strip()] if given
          else [str(r).lower() for r in (cfg.get("prices") or {}).get("regions") or []])
    if not rs:
        r = (cfg.get("api") or {}).get("region") or "us"
        rs = [r if r != "auto" else "us"]
    bad = [r for r in rs if r not in REGIONS]
    if bad:
        raise ValueError(f"unknown region {', '.join(bad)} (one of {', '.join(REGIONS)})")
    return list(dict.fromkeys(rs))


def produce(root: Path, cfg: dict, only: list[int] | None = None, upload: bool = False, log=print,
            region: str | None = None) -> Path:
    """pull every house of the region (or only these), work out the feed, write data/prices-<region>.json.gz; send it
    to the share server with upload (GOLDFANG_ADMIN_KEY). region: wowgold.toml's api.region (auto: us) if not given"""
    from . import bnet
    from .db import connect
    if region is None:
        region = (cfg.get("api") or {}).get("region") or "us"
        region = region if region != "auto" else "us"
    api = cfg.get("api") or {}
    ruleset, ns = api.get("ruleset", 2), namespace_for(api, region)
    tag = "pricefeed:" if region == "us" else f"pricefeed {region}:"
    client = bnet.Client.from_env(region)
    db, raw = store_paths(root, region)
    con = connect(db)
    try:
        hs = bnet.houses(client, ruleset, ns)
        if not hs and not only:   # (the API's list failed: nothing to work out, and an empty feed mustn't go out)
            raise RuntimeError(f"no {region} auction houses from the API (an outage or a refused call): nothing sent")
        if only:
            hs = [h for h in hs if h["id"] in only] or [{"id": h, "name": ""} for h in only]
        run = int(time.time())
        for h in hs:
            try:
                r = bnet.snapshot_house(con, client, run, raw, h["id"], ruleset, ns)
                log(f"{tag} house {h['id']} {h.get('name') or ''}: {r}")
            except Exception as e:  # noqa: BLE001  (one house failing doesn't stop the rest)
                con.rollback()   # (never a snapshot without its prices)
                log(f"{tag} house {h['id']} FAILED ({type(e).__name__}: {e})")
            con.commit()
        for h in hs:   # (each house's daily medians, for its pre-raid price once the snapshots are gone)
            try:
                record_daily(con, int(h["id"]))
            except Exception as e:  # noqa: BLE001
                log(f"{tag} house {h['id']} daily prices FAILED ({type(e).__name__}: {e})")
        con.commit()
        # (the feed looks at the last OWN_DAYS: a day more kept, not bnet's 23. Well inside the 30-day rule either way)
        from .analytics import OWN_DAYS
        bnet.prune_api_data(con, ttl_days=OWN_DAYS + 1)
        bnet.prune_raw(raw, 1)            # (the raw listings aren't needed once worked out)
        con.commit()
        feed = build(con, hs, region)
    finally:
        con.close()
    out = root / "data" / f"prices-{region}.json.gz"
    out.parent.mkdir(parents=True, exist_ok=True)
    body = gzip.compress(json.dumps(feed, separators=(",", ":")).encode())
    out.write_bytes(body)
    log(f"{tag} {len(feed['houses'])} houses, {sum(len(h['items']) for h in feed['houses'].values())} item rows, "
        f"{len(body) // 1024} KB, {getattr(client, 'calls', '?')} API calls -> {out}")
    if upload and not feed["houses"]:
        log(f"{tag} not sent (no house had prices)")
    elif upload:
        from .share import DEFAULT_SERVER, _safe_server
        # (https only, as every other request with a key: 2026-11-30, the second security pass)
        server = _safe_server((cfg.get("share") or {}).get("server", DEFAULT_SERVER))
        key = os.environ.get("GOLDFANG_ADMIN_KEY")
        if not key:
            log(f"{tag} not sent (GOLDFANG_ADMIN_KEY isn't set)")
        else:
            req = urllib.request.Request(f"{server}/v1/prices/{region}", data=body, method="POST",
                                         headers={"X-Admin": key, "Content-Type": "application/gzip"})
            try:
                with net.urlopen(req, timeout=120) as r:
                    log(f"{tag} sent ({r.read().decode()[:200]})")
            except urllib.error.HTTPError as e:
                if e.code != 409:
                    raise
                # (the server held it back as far off the last one: server/app.py feed_shift; the next agreeing is taken)
                log(f"{tag} HELD BACK by the server ({e.read().decode('utf-8', 'replace')[:200]})")
    return out


def produce_regions(root: Path, cfg: dict, regions: list[str], only: list[int] | None = None, upload: bool = False,
                    log=print) -> dict:
    """produce for each region in turn (2026-11-28, the owner: "I think we should be grabbing the other region data
    too"): each its own database, file and upload; one region failing doesn't stop the next. {region: path or None}.
    The API's limit (36,000 calls an hour) is per client, across regions: a run is ~31 calls a region"""
    out = {}
    for region in regions:
        try:
            out[region] = produce(root, cfg, only, upload, log, region=region)
        except Exception as e:  # noqa: BLE001
            log(f"pricefeed {region}: FAILED ({type(e).__name__}: {e})")
            out[region] = None
    return out


# ------------------------------------------------------------------------------------------------ a player's side
# A price feed far off the last one is held back (2026-12-19, the security review's M3: "Refuse a price feed far off the
# last one, in the companion and on the server"): one broken Blizzard answer or a tampered file would otherwise reprice
# every player at once. Judged across auction houses (one house alone can double overnight): the middle of each house's
# middle price change, over items in both feeds. A real shift isn't stuck: the next feed agreeing with the one held back
# is taken. The same rule as server/app.py's feed_shift (tests/test_feedcheck.py runs both on the same cases)
SHIFT_LIMIT = 3.0          # prices this many times higher, or lower, than the last feed's
SHIFT_MIN_ITEMS = 20       # items a house needs in both feeds to be judged
# Between feeds close together, each house and each item is judged too (2026-12-20, the security review's L1: changing
# only the 20 or 30 items worth flipping left the middle of the middles at 1.0). Measured on the producer's own hourly
# snapshots, 48 hours of US and EU: no house's middle change ever left 1.0, and no item seen in 5 houses moved 5 times
# in 6 hours. A day apart a few items really do, so feeds further apart get only the checks above
ITEM_LIMIT = 5.0           # one item's price this many times the last feed's (its middle change across houses)
ITEM_MIN_HOUSES = 5        # houses an item needs in both feeds to be judged
ITEM_HOURS = 6             # feeds at most this many hours apart get the house and item checks


def _feed_price(row):
    if isinstance(row, (list, tuple)):
        for v in row[:2]:   # (market, then the lowest listed)
            if isinstance(v, (int, float)) and v > 0:
                return float(v)
    return None


def feed_shift(old: dict, new: dict, limit: float = SHIFT_LIMIT) -> str:
    """why `new` is held back against `old` ('' if it isn't): most houses or item prices gone, or prices `limit` times
    off across houses"""
    import statistics
    oh, nh = (old or {}).get("houses"), (new or {}).get("houses")
    if not isinstance(oh, dict) or not isinstance(nh, dict) or not oh:
        return ""
    if len(oh) >= 4 and len(nh) < len(oh) * 0.5:
        return f"only {len(nh)} of the last feed's {len(oh)} auction houses"
    ratios, n_old, n_new, per_item = {}, 0, 0, {}
    for k in set(oh) & set(nh):
        oi = (oh[k] or {}).get("items") if isinstance(oh[k], dict) else None
        ni = (nh[k] or {}).get("items") if isinstance(nh[k], dict) else None
        if not isinstance(oi, dict) or not isinstance(ni, dict):
            continue
        n_old, n_new = n_old + len(oi), n_new + len(ni)
        rs = []
        for i in set(oi) & set(ni):
            a, b = _feed_price(oi[i]), _feed_price(ni[i])
            if a and b:
                rs.append(b / a)
                per_item.setdefault(i, []).append(b / a)
        if len(rs) >= SHIFT_MIN_ITEMS:
            ratios[k] = statistics.median(rs)
    if n_old >= 200 and n_new < n_old * 0.3:
        return f"only {n_new} item prices where the last feed had {n_old}"
    if ratios:
        m = statistics.median(ratios.values())
        if m > limit or m < 1 / limit:
            return f"prices {m:.2f} times the last feed's"
    oa, na = old.get("at"), new.get("at")
    if not (isinstance(oa, (int, float)) and isinstance(na, (int, float)) and abs(na - oa) <= ITEM_HOURS * 3600):
        return ""
    for k, m in sorted(ratios.items()):
        if m > limit or m < 1 / limit:
            name = nh[k].get("name") if isinstance(nh[k].get("name"), str) else ""
            return f"prices at house {k}{' (' + name[:40] + ')' if name else ''} {m:.2f} times the last feed's"
    off = sorted((i for i, rs in per_item.items() if len(rs) >= ITEM_MIN_HOUSES
                  and not 1 / ITEM_LIMIT <= statistics.median(rs) <= ITEM_LIMIT), key=str)
    if off:
        return (f"{len(off)} item{'s' if len(off) > 1 else ''} priced over {ITEM_LIMIT:g} times the last feed's across "
                f"auction houses ({', '.join(map(str, off[:5]))}{', ...' if len(off) > 5 else ''})")
    return ""


class FeedHeld(Exception):
    """a downloaded feed held back (feed_shift): the last one stays in use"""


FEED_UNPACKED = 60_000_000   # bytes a feed may unpack to (today's ~10 MB; 2026-12-20, the security review: 300 MB
# of JSON could take the companion past a gigabyte)
FETCH_EVERY = 30 * 60   # a feed downloaded (or found unchanged) this recently isn't asked for again (it changes hourly)


def fetch(region: str, server: str, root: Path, now: float | None = None) -> Path:
    """download the feed (registering this install for a token first if it has none): data/prices-<region>.json.gz.
    2026-12-19, the owner's traffic projection (2.7 MB a download, every update): not asked for again within FETCH_EVERY,
    and asked with the ETag of the one held, so an unchanged feed comes back 304 with no body"""
    from . import share
    import urllib.error
    out = root / "data" / f"prices-{region}.json.gz"
    tagf = out.with_name(f"prices-{region}.etag")
    now = now or time.time()
    if out.is_file() and 0 <= now - out.stat().st_mtime < FETCH_EVERY:
        return out
    for attempt in range(2):
        install, token = share.credentials(root, server)
        headers = {"X-Install": install, "X-Token": token}
        try:
            if out.is_file() and tagf.is_file():
                headers["If-None-Match"] = tagf.read_text(encoding="ascii").strip()[:100]
        except (OSError, UnicodeError):
            pass
        req = urllib.request.Request(f"{share._safe_server(server)}/v1/prices/{region}.json.gz", headers=headers)
        try:
            with net.urlopen(req, timeout=120) as r:
                tag = (getattr(r, "headers", None) or {}).get("ETag") or ""
                body = net.read(r)
            break
        except urllib.error.HTTPError as e:
            if e.code == 304 and out.is_file():   # (unchanged: the one held stays, its time marks the check)
                os.utime(out, (now, now))
                return out
            # (403: the server doesn't know our token, its database reset: register again, once; 2026-11-26 review)
            if e.code == 403 and attempt == 0:
                share.forget_token(root)
                continue
            raise
    out.parent.mkdir(parents=True, exist_ok=True)
    held = out.with_name(f"prices-{region}.held.json.gz")
    try:
        got = json.loads(net.gunzip(body, FEED_UNPACKED))
    except (OSError, ValueError, zlib.error):
        got = None
    if not (isinstance(got, dict) and isinstance(got.get("houses"), dict)):   # (never over the last good one)
        raise ValueError("the price feed's download can't be read; the last one stays in use")
    last = load(region, root)
    why = feed_shift(last, got) if last else ""
    if why:   # (held back, unless the one held back last time agrees with it: a real shift, two feeds in a row)
        try:   # (a newer feed, not the held one downloaded again: 2026-12-20, the security review's L1)
            h = json.loads(net.gunzip(held.read_bytes(), FEED_UNPACKED)) if held.is_file() else None
            agree = bool(h) and not feed_shift(h, got) and int(got.get("at") or 0) > int(h.get("at") or 0)
        except (OSError, ValueError, AttributeError, TypeError):
            agree = False
        if not agree:
            held.write_bytes(body)
            raise FeedHeld(f"held back: {why}; the last feed stays in use")
    held.unlink(missing_ok=True)
    tmp = out.with_suffix(".tmp")
    tmp.write_bytes(body)
    tmp.replace(out)
    # (only an accepted feed's tag: one held back is downloaded again, as before, so the next agrees or not)
    if tag and len(tag) <= 100 and tag.isascii():
        tagf.write_text(tag, encoding="ascii")
    else:
        tagf.unlink(missing_ok=True)
    return out


def load(region: str, root: Path, now: float | None = None) -> dict:
    """the downloaded feed, or {} (none, unreadable, or past MAX_AGE: deleted, the 30-day rule)"""
    p = root / "data" / f"prices-{region}.json.gz"
    if not p.is_file():
        return {}
    try:
        feed = json.loads(net.gunzip(p.read_bytes(), FEED_UNPACKED))
    except (OSError, ValueError):
        return {}
    if not isinstance(feed, dict) or feed.get("v") != 1 or int(feed.get("at") or 0) < (now or time.time()) - MAX_AGE:
        p.unlink(missing_ok=True)
        return {}
    return feed


DETECT_MIN, DETECT_LEAD = 5, 1.5   # as bnet.detect_house


def detect(con, feed: dict, recent_days: int = 3, ruleset: str = "Normal", faction: str | None = None,
           taken: set | None = None) -> dict:
    """which house in the feed is yours: the one whose cheapest prices match what your game saw at the AH (within 3%)
    in the last few days, as bnet.detect_house. {house, score, scores, reason}; house None if unclear.
    For one ruleset (2026-11-27, each has its own auction houses): what you saw on that ruleset's characters, among the
    houses of your faction ("H" | "A", and the neutral ones) not taken by another ruleset."""
    since = int(time.time()) - recent_days * 86400
    live = dict(con.execute("SELECT item_id, price FROM addon_live WHERE t >= ? AND ruleset = ? GROUP BY item_id "
                            "HAVING t = MAX(t)", (since, ruleset)))
    if not live:
        return {"house": None, "scores": {}, "reason": "no AH visits recorded yet: open the auction house in game, then run again"}
    word = {"H": "Horde", "A": "Alliance"}.get(faction or "")
    scores = {}
    for hid, h in (feed.get("houses") or {}).items():
        if int(hid) in (taken or set()):
            continue
        if word and word not in (h.get("name") or "") and NEUTRAL not in (h.get("name") or ""):
            continue
        items = h.get("items") or {}
        scores[int(hid)] = sum(1 for i, p in live.items()
                               if (items.get(str(i)) or [None, None])[1] and abs(items[str(i)][1] - p) <= 0.03 * p)
    ranked = sorted(scores.items(), key=lambda kv: -kv[1])
    if not ranked or ranked[0][1] < DETECT_MIN or (len(ranked) > 1 and ranked[0][1] < DETECT_LEAD * max(ranked[1][1], 1)):
        return {"house": None, "scores": scores, "reason": "no clear match yet: visit the AH again so Goldfang sees more prices"}
    return {"house": ranked[0][0], "score": ranked[0][1], "scores": scores, "reason": "matched your AH visits"}


REGION_FIELDS = ("spd", "sale", "rate")
# set so the medians match the region figures players already use (2026-11-26, the feed 11 h old, busy items): sold a
# day, the faction houses' mean read 0.72 of theirs (all houses' 0.50: the neutral houses sell next to nothing), so x
# 1.40; the sale price, the houses' median read 1.22 of their sale average (the quiet houses list higher), weighted by
# what each sells 1.05; the sale rate, weighted by sales, 1.02 (1.15 with slow sellers: left). Your own house alone read 1.02 of their sale
# average. Measure again when the feed has a few days (tools/region_check.py, on the author's PC)
# Rechecked 2026-11-28 with the feed ~45 h old: at 1.40 sold a day read 1.21 of the region figures (middle half
# 0.89-1.70), the sale price 1.03 (68% within 25%) and the rate 1.03, so 1.16 (median 1.00, 0.74-1.41 as on 11-26).
# The 11 h window of 11-26 ran mostly overnight: house 114's own sales over whole days read 1.40-1.60 of the region
# figures (1.57 over 7 days, 1.59 over 2), not the 1.1-1.2 that window gave.
REGION_SCALE = 1.16
# another region's own scale, once it can be measured (2026-11-28: the EU feed added; its sold a day can't be checked
# against TSM's EU region figures on the author's PC, a US account, so the EU goes by the US value until it is)
REGION_SCALES: dict = {}
RATE_SCALE = 1.0
NEUTRAL = "Blackwater"   # the neutral auction houses' name: not in the region's figures


def region_rows(feed: dict) -> dict:
    """{item: [sold a day, sale price, sale rate]} over the faction houses in the feed (2026-11-26, the owner:
    region-wide figures from the all-house pull, "Sure build that too"): sold a day the houses' mean (a house with none
    of it counts 0) x REGION_SCALE, as a region figure is a realm's average; the sale price the houses' median,
    weighted by what each sells; the sale rate the houses', weighted the same, x RATE_SCALE. Worked out here, from the
    houses the feed already has. The scale is the feed's region's (REGION_SCALES), else REGION_SCALE (the US's)."""
    ix = {f: k for k, f in enumerate(FIELDS)}
    scale = REGION_SCALES.get(feed.get("region"), REGION_SCALE)
    live = [h for h in (feed.get("houses") or {}).values() if h.get("items") and NEUTRAL not in (h.get("name") or "")]
    per: dict = {}
    for h in live:
        for i, v in h["items"].items():
            per.setdefault(int(i), []).append(list(v) + [None] * (len(FIELDS) - len(v)))
    out = {}
    for i, vs in per.items():
        spds = [v[ix["spd"]] for v in vs if v[ix["spd"]] is not None]
        sales = sorted((v[ix["sale"]], v[ix["spd"]] or 0) for v in vs if v[ix["sale"]])
        rates = [(v[ix["rate"]], v[ix["spd"]] or 0) for v in vs if v[ix["rate"]] is not None]
        spd = round(sum(spds) / len(live) * scale, 2) if spds else None
        if spd == 0 and sum(spds) > 0:
            spd = 0.01   # (some house saw it sell: rounding mustn't say none did, inventory_value caps those)
        sale = None
        w = sum(s for _, s in sales)
        if sales and w > 0:   # (the price half the sales were at or under)
            acc = 0.0
            for p, s in sales:
                acc += s
                if acc >= w / 2:
                    sale = p
                    break
        elif sales:           # (nothing sold anywhere: the houses' plain median)
            m = len(sales) // 2
            sale = sales[m][0] if len(sales) % 2 else int(round((sales[m - 1][0] + sales[m][0]) / 2))
        rate = None
        if rates:
            w = sum(s for _, s in rates)
            rate = round((sum(r * s for r, s in rates) / w if w > 0 else sum(r for r, _ in rates) / len(rates))
                         * RATE_SCALE, 3)
        out[i] = [spd, sale, rate]
    return out


def rows_for(feed: dict, house: int | None) -> dict:
    """{item: [..FIELDS]} of a house in the feed, or {}"""
    h = (feed.get("houses") or {}).get(str(house)) if house else None
    return {int(i): v for i, v in (h or {}).get("items", {}).items()}


def hours_for(feed: dict, house: int | None) -> list | None:
    """a house's sales by UTC hour from the feed (24 shares), or None (none: an older feed, or too little data)"""
    h = (feed.get("houses") or {}).get(str(house)) if house else None
    v = (h or {}).get("hours")
    if not (isinstance(v, list) and len(v) == 24 and all(isinstance(x, (int, float)) and 0 <= x <= 1000 for x in v)):
        return None
    return [x / 1000 for x in v]


def hist_for(feed: dict, house: int | None) -> dict:
    """{item: {HIST_FIELDS name: value}} of a house in the feed (its price history), or {} (none: an older feed).
    By the feed's own histFields, so a field added later or moved doesn't misread"""
    h = (feed.get("houses") or {}).get(str(house)) if house else None
    names = feed.get("histFields") or []
    return {int(i): {n: x for n, x in zip(names, v) if x is not None} for i, v in (h or {}).get("hist", {}).items()}


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("what", choices=("produce", "fetch"))
    ap.add_argument("--houses", default="", help="produce: only these house ids (comma list)")
    ap.add_argument("--upload", action="store_true", help="produce: send it to the share server (GOLDFANG_ADMIN_KEY)")
    ap.add_argument("--region", default="", help="produce: these regions (comma list, e.g. us,eu); default "
                    "wowgold.toml's prices.regions, else api.region")
    a = ap.parse_args(argv)
    from .paths import project_root
    from .pipeline import load_config
    root = project_root()
    cfg = load_config(root)
    if a.what == "produce":
        got = produce_regions(root, cfg, regions_of(cfg, a.region),
                              [int(x) for x in a.houses.split(",") if x.strip()] or None, a.upload)
        return 0 if all(got.values()) else 1   # (a region that failed shows in systemd as a failed run)
    else:
        from .share import DEFAULT_SERVER
        region = regions_of({"api": cfg.get("api") or {}}, a.region)[0]
        print(fetch(region, (cfg.get("share") or {}).get("server", DEFAULT_SERVER), root))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
