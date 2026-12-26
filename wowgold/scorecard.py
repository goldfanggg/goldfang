"""Advice scorecard (2026-11-15: "score Goldfang's past advice against what happened, so you know which advice to
trust"). Three checks, each with its sample size so a thin one reads as thin:

  * resale: what flips, holds, snipes, resets and vendor flips made (opportunities.flip_results), and, for buys made
    since 0.18.1 (addon_purchases.expect), what they sold for against what the AH panel expected;
  * posts: your posts (Auctionator's post log: item, time, unit price) by how far over the AH market they were when
    you posted, and how many of each sold within POST_WINDOW hours (a sale of that item after the post) or came back;
  * price calls: a backtest of the "dipped" call (down FALLING+ over the trend window; since 2026-11-15 the advice
    is "hold, it tends to bounce" and "a dip is a time to buy") and the "steady" call (flat or rising,
    opportunities.HOLD_MAX_DROP), from the hourly snapshots: at each anchor, was the price HORIZON_H later up or flat
    (dipped: the bounce came) or within STEADY_BAND (steady: holding held)? Before 2026-11-15 the dipped call was
    "falling: wait" and was scored on the price falling further: 42% vs 56% for any item, which is why it flipped.

The quest-gold model's own check (measured vs model) is questroute.calibration; the addon shows it with these.
"""
from __future__ import annotations

import time

import pandas as pd

from . import analytics as A
from . import opportunities as O

POST_WINDOW = 49          # hours: the longest auction (48 h) plus the mail
POST_BUCKETS = ((-1e9, 0.0, "at or under the market"), (0.0, 0.10, "up to 10% over"), (0.10, 1e9, "10%+ over"))
HORIZON_H = 24            # price calls: checked a day later (the history is days old; widen as it grows)
LOOKBACK_H = 48           # the trend each call is made from (opportunities uses up to 7 days)
ANCHOR_EVERY_H = 6
STEADY_BAND = 0.10
MIN_SNAPSHOTS = 24        # an item needs this many hourly prices to be backtested
MIN_SAMPLE = 10           # below this a share is shown but called "too few to judge"


def _df(con, q, args=()):
    return pd.read_sql_query(q, con, params=args)


def resale(con, addons, dep_rate: float, dep_min: int = 0, now: int | None = None, keep=None) -> dict:
    fr = O.flip_results(con, addons, dep_rate, dep_min, days=30, keep=keep) or {}
    out = {"by": {k: {x: (round(v[x]) if isinstance(v.get(x), float) else v.get(x)) for x in ("bought", "sold", "profit")}
                  for k, v in (fr.get("by") or {}).items()}}
    # expected vs got: each purchase with an expected unit, against the sales that follow it, oldest purchase first and no
    # more than was bought (2026-12-22, the product review: what you farmed and sold later counted as the flip's)
    q = ",".join("?" * len(O.RESOLD))
    buys = _df(con, f"SELECT character, t, item_id, qty, unit, expect FROM addon_purchases WHERE expect IS NOT NULL OR source IN ({q}) "
                    "ORDER BY t", O.RESOLD)
    sales = _df(con, "SELECT character, t, item_id, qty, money FROM addon_outcomes WHERE result='sold' AND money > 0 AND qty > 0 ORDER BY t")
    if keep is not None:
        buys, sales = (d[d["character"].map(keep)] if not d.empty else d for d in (buys, sales))
    if not buys["expect"].notna().any():
        out["expect"] = {"n": 0}
        return out
    vsell = O._vendor_sell(con, addons)
    ratios, expected = [], int(buys["expect"].notna().sum())
    for iid, b in buys.groupby("item_id"):
        lots = [{"t": r.t, "left": int(r.qty or 1), "expect": r.expect, "n": 0, "got": 0.0} for r in b.itertuples()]
        for s in sales[sales["item_id"] == iid].itertuples():
            each = (float(s.money) - A.deposit(dep_rate, dep_min, vsell(int(iid)), int(s.qty))) / int(s.qty)   # (net of the
            need = int(s.qty)                                                                       # cut; the deposit isn't takings)
            for lot in lots:
                take = min(lot["left"], need) if lot["t"] < s.t else 0
                lot["left"], lot["n"], lot["got"], need = lot["left"] - take, lot["n"] + take, lot["got"] + take * each, need - take
        ratios += [x["got"] / x["n"] / (float(x["expect"]) * (1 - A.AH_CUT)) for x in lots if x["n"] and x["expect"] and x["expect"] == x["expect"]]
    out["expect"] = {"n": len(ratios), "ratio": round(sum(ratios) / len(ratios), 2) if ratios else None,
                     "waiting": expected - len(ratios)}
    return out


def _market_at(series: pd.DataFrame, t: int):
    """The market price at the latest snapshot at or before t (series: t, market_unit sorted by t)."""
    s = series[series["t"] <= t]
    return float(s["market_unit"].iloc[-1]) if not s.empty else None


def posts(con, now: int | None = None) -> dict:
    now = int(now or time.time())
    ps = _df(con, "SELECT item_id, time AS t, price, quantity FROM auctionator_posts WHERE price > 0")
    if ps.empty:
        return {"n": 0, "buckets": []}
    items = sorted({int(i) for i in ps["item_id"]})
    q = ",".join("?" * len(items))
    hist = _df(con, f"SELECT s.item_id, sn.last_modified AS t, s.market_unit FROM ah_item_stats s JOIN ah_snapshots sn "
                    f"ON sn.snapshot_id = s.snapshot_id WHERE sn.house_id=? AND s.market_unit > 0 AND s.item_id IN ({q}) "
                    f"ORDER BY sn.last_modified", (A.HOUSE_ID, *items))
    tx = A.tsm_transactions(con, goldfang=False)   # (its items read "i:2853": never equal to an item's number)
    tsm = lambda name: tx[name][["item_id", "time"]].rename(columns={"time": "t"}) if not tx[name].empty else pd.DataFrame(columns=["item_id", "t"])
    sold = pd.concat([tsm("tsm_sales"),
                      _df(con, f"SELECT item_id, t FROM addon_outcomes WHERE result='sold' AND item_id IN ({q})", tuple(items))])
    back = pd.concat([tsm("tsm_expired"), tsm("tsm_cancelled"),
                      _df(con, f"SELECT item_id, t FROM addon_outcomes WHERE result IN ('expired', 'cancelled') AND item_id IN ({q})",
                          tuple(items))])
    by_item = {int(i): g for i, g in hist.groupby("item_id")}
    rows = []
    for p in ps.itertuples():
        iid, t = int(p.item_id), int(p.t)
        m = _market_at(by_item[iid], t) if iid in by_item else None
        if not m:
            continue
        end = t + POST_WINDOW * 3600
        if ((sold["item_id"] == iid) & (sold["t"] > t) & (sold["t"] <= end)).any():
            res = "sold"
        elif ((back["item_id"] == iid) & (back["t"] > t) & (back["t"] <= end)).any():
            res = "back"
        elif end > now:
            res = "pending"
        else:
            res = "unknown"
        rows.append({"over": float(p.price) / m - 1, "res": res})
    out = []
    for lo, hi, label in POST_BUCKETS:
        b = [r for r in rows if lo < r["over"] <= hi] if lo > -1e8 else [r for r in rows if r["over"] <= hi]
        done = [r for r in b if r["res"] in ("sold", "back")]
        n_sold = sum(1 for r in done if r["res"] == "sold")
        out.append({"label": label, "n": len(b), "sold": n_sold, "back": len(done) - n_sold,
                    "pending": sum(1 for r in b if r["res"] == "pending"), "rate": round(n_sold / len(done), 2) if done else None})
    return {"n": len(rows), "buckets": out}


LIQUID = 5.0              # region sales a day: the items the advice is about (raid prep uses the same)


def calls(con, now: int | None = None, liquid: set | None = None) -> dict:
    """Backtest of the falling / steady calls over the hourly snapshots, for `liquid` items (None = all). "base" is how
    often any of those items fell (or held) over the same horizon: a call is only worth something if it beats that."""
    h = _df(con, "SELECT s.item_id, sn.last_modified AS t, s.market_unit FROM ah_item_stats s JOIN ah_snapshots sn "
                 "ON sn.snapshot_id = s.snapshot_id WHERE sn.house_id=? AND s.market_unit > 0", (A.HOUSE_ID,))
    res = {"horizon": HORIZON_H, "lookback": LOOKBACK_H, "falling": {"n": 0, "right": 0}, "steady": {"n": 0, "right": 0},
           "risen": {"n": 0, "right": 0}, "anchors": 0,
           "base": {"n": 0, "fell": 0, "rose": 0, "held": 0}}
    if h.empty:
        res["hoursNeeded"] = LOOKBACK_H + HORIZON_H
        return res
    t0, t1 = int(h["t"].min()), int(h["t"].max())
    first = t0 + LOOKBACK_H * 3600
    last = t1 - HORIZON_H * 3600
    if last < first:
        res["hoursNeeded"] = round((first - last) / 3600)
        return res
    anchors = list(range(first, last + 1, ANCHOR_EVERY_H * 3600))
    res["anchors"] = len(anchors)
    edge = O.TREND_EDGE_HOURS * 3600
    counts = h.groupby("item_id")["t"].count()
    h = h[h["item_id"].isin(counts[counts >= MIN_SNAPSHOTS].index)]
    if liquid is not None:
        h = h[h["item_id"].isin(liquid)]
    res["items"] = int(h["item_id"].nunique())
    for _, g in h.groupby("item_id"):
        ts, ps = g["t"].to_numpy(), g["market_unit"].to_numpy()

        def med(a, b):
            sel = ps[(ts >= a) & (ts <= b)]
            return float(pd.Series(sel).median()) if len(sel) else None
        for T in anchors:
            start = med(T - LOOKBACK_H * 3600, T - LOOKBACK_H * 3600 + edge)
            at = med(T - edge, T)
            later = med(T + HORIZON_H * 3600 - edge / 2, T + HORIZON_H * 3600 + edge / 2)
            if not (start and at and later):
                continue
            trend, nxt = at / start - 1, later / at - 1
            res["base"]["n"] += 1
            res["base"]["fell"] += int(nxt < 0)
            res["base"]["rose"] += int(nxt >= 0)
            res["base"]["held"] += int(nxt >= -STEADY_BAND)
            if trend <= O.FALLING:
                res["falling"]["n"] += 1
                res["falling"]["right"] += int(nxt >= 0)
            elif trend >= O.RISEN:     # "risen: sell into it" (2026-11-15): right when it fell back
                res["risen"]["n"] += 1
                res["risen"]["right"] += int(nxt < 0)
            elif trend >= O.HOLD_MAX_DROP:   # "steady: fine to hold", now flat items only
                res["steady"]["n"] += 1
                res["steady"]["right"] += int(nxt >= -STEADY_BAND)
    for k in ("falling", "steady", "risen"):
        n = res[k]["n"]
        res[k]["rate"] = round(res[k]["right"] / n, 2) if n else None
    b = res["base"]
    b["fellRate"] = round(b["fell"] / b["n"], 2) if b["n"] else None
    b["roseRate"] = round(b["rose"] / b["n"], 2) if b["n"] else None
    b["heldRate"] = round(b["held"] / b["n"], 2) if b["n"] else None
    res["days"] = round((t1 - t0) / 86400, 1)
    return res


def _liquid(con) -> set:
    p = A.current_prices(con)
    return {int(i) for i in p.loc[p["DBRegionSoldPerDay"].fillna(0) >= LIQUID, "item_id"]}


def build(con, addons, dep_rate: float, dep_min: int = 0, keep=None, normal: bool = True) -> dict:
    """keep: only these characters' purchases and sales (rulesets.keeper). normal: False on another ruleset, whose posts
    can't be told apart: the record of them names no character, and they're the Normal ruleset's by far"""
    out = {"minSample": MIN_SAMPLE}
    for key, fn in (("resale", lambda: resale(con, addons, dep_rate, dep_min, keep=keep)),
                    ("posts", lambda: posts(con) if normal else {"n": 0, "buckets": []}), ("calls", lambda: calls(con, liquid=_liquid(con)))):
        try:
            out[key] = fn()
        except Exception as e:  # noqa: BLE001  (each check stands alone)
            out[key] = {"error": f"{type(e).__name__}: {e}"}
    return out
