"""Stats for Goldfang's Stats tab (2026-11-15: "there's a web based dashboard, can that be built in game?").

The dashboard's tables and charts, precomputed small for Data.lua (plan.stats): the game draws them, it computes
nothing. Same analytics functions as dashboard/app.py, so both show the same numbers.

  gold       total gold across your characters over time (a line), and each character's latest
  inventory  gold tied up in what each character holds (bags, bank, mail, on the AH) and the most valuable items
  selling    per item: sold / expired / cancelled, sell-through, takings; median hours from post to sale; the best hour
             and day to post (once there are enough snapshots)
  movers     the biggest price moves among items that actually trade
  margins    crafting margins (crafts you know or can learn, real markets), each with its profit by day
  sessions   recent play sessions with their gold per hour; gathering per session; gold per /played hour
"""
from __future__ import annotations

import math

import pandas as pd

from . import analytics as A

GOLD_POINTS = 60          # the gold line: at most this many points
MOVER_MIN_SOLD = 20.0     # region sales a day for a price move to matter
MOVER_MIN_VALUE = 10000   # and copper changing hands a day (24c writs and 45c Holiday Spices led the list; 2026-12-23)
MOVERS = 8                # up and down each
SELL_ROWS = 15
MARGIN_ROWS = 15
MOVER_KEEPS = 0.5     # a mover's last 3 days, as a share of what the list's pace a day would make of them
SESSION_ROWS = 20
INV_TOP = 10


def _i(x):
    return None if x is None or (isinstance(x, float) and math.isnan(x)) or pd.isna(x) else int(round(float(x)))


def _f(x, nd=2):
    return None if x is None or (isinstance(x, float) and math.isnan(x)) or pd.isna(x) else round(float(x), nd)


def _only(df: pd.DataFrame, keep, col: str = "character") -> pd.DataFrame:
    """the rows of this ruleset's characters (wowgold.rulesets.keeper; all of them with no `keep`)"""
    if keep is None or df.empty or col not in df:
        return df
    return df[df[col].map(keep)]


def gold(con, keep=None) -> dict:
    gh = _only(A.gold_history(con), keep)
    if gh.empty:
        return {}
    tot = gh.pivot_table(index="ts", columns="character", values="copper", aggfunc="last").sort_index().ffill()
    total = tot.sum(axis=1)
    if len(total) > GOLD_POINTS:   # keep the shape: the last value in each of GOLD_POINTS equal time slices
        t = pd.Series(total.index, index=total.index)
        slices = pd.cut(t, GOLD_POINTS, labels=False)
        total = total.groupby(slices.values).last().set_axis(t.groupby(slices.values).last().values)
    latest = gh.sort_values("ts").groupby("character").tail(1)
    return {"series": [{"t": int(t), "c": int(c)} for t, c in total.items()],
            "chars": [{"char": r.character, "c": int(r.copper), "t": int(r.ts), "src": r.source}
                      for r in latest.sort_values("copper", ascending=False).itertuples()]}


def inventory(con, keep=None) -> dict:
    inv = _only(A.inventory_value(con), keep)
    if inv.empty:
        return {}
    inv = inv[inv["location"] != "auction sold"]   # sold: gold on its way, not stock
    where = {"bags": "bags", "bank": "bank", "mail": "mail", "auction returns": "mail", "auctions": "ah"}
    by = {}
    for r in inv.itertuples():
        c = by.setdefault(r.character, {"char": r.character, "v": 0})
        k = where.get(r.location, "other")
        v = 0 if r.value != r.value else int(r.value)
        c[k] = c.get(k, 0) + v
        c["v"] += v
    top = (inv.groupby("item_id").agg(qty=("quantity", "sum"), v=("value", "sum")).reset_index()
           .sort_values("v", ascending=False).head(INV_TOP))
    return {"chars": sorted(by.values(), key=lambda c: -c["v"]),
            "top": [{"item": int(r.item_id), "qty": int(r.qty), "v": _i(r.v)} for r in top.itertuples() if _i(r.v)]}


def selling(con) -> dict:
    out = {}
    st = A.sell_through(con)
    if not st.empty:
        st = st.groupby("item_id").agg(sold=("sold", "sum"), expired=("expired", "sum"), cancelled=("cancelled", "sum"),
                                        rev=("revenue_net", "sum")).reset_index()
        st["tries"] = st["sold"] + st["expired"] + st["cancelled"]
        st = st[st["tries"] > 0].sort_values("rev", ascending=False).head(SELL_ROWS)
        out["items"] = [{"item": int(r.item_id), "sold": _i(r.sold), "exp": _i(r.expired), "can": _i(r.cancelled),
                         "rate": _f(r.sold / r.tries), "rev": _i(r.rev)} for r in st.itertuples()]
    d = A.days_to_sell(con)
    if not d.empty:
        out["hours"], out["sales"] = _f(d["hours_to_sell"].median(), 1), int(len(d))
    tp = A.time_patterns(con)
    out["span"] = _f(tp.get("span_days") or 0, 1)
    for key, col, n in (("by_hour", "hour", 24), ("by_dow", "dow", 7)):
        df = tp.get(key)
        if df is not None and not df.empty:
            out[key] = [_i(v) or 0 for v in df["est_sold_value"].tolist()][:n]
            out[key + "_labels"] = [str(x) for x in df[col].tolist()][:n]
    return out


def movers(con, prices: pd.DataFrame | None = None) -> dict:
    tr = A.trends(con)
    if tr.empty:
        return {}
    p = (prices if prices is not None else A.current_prices(con))[["item_id", "DBRegionSoldPerDay"]]
    tr = tr.merge(p, on="item_id", how="left")
    tr = tr[(tr["DBRegionSoldPerDay"].fillna(0) >= MOVER_MIN_SOLD) & (tr["days"] >= 2) & tr["daily_trend"].notna()
            & (tr["price_now"].fillna(0) * tr["DBRegionSoldPerDay"].fillna(0) >= MOVER_MIN_VALUE)]
    # (its last 3 days go the way the list says: Fused Wiring was "+12%/day" beside "3 days -13%")
    d3 = pd.to_numeric(tr["chg_3d"], errors="coerce")
    # (... and at half the list's pace or more: Demonsage "+10%/day" beside "1 day -2%, 3 days +2%", risen the week before
    # and flat since. 2026-12-24, the play review)
    pace = (1 + tr["daily_trend"].clip(lower=-0.99)) ** 3 - 1
    tr = tr[d3.isna() | (d3 / pace.where(pace != 0) >= MOVER_KEEPS)]
    row = lambda r: {"item": int(r.item_id), "now": _i(r.price_now), "d1": _f(r.chg_1d), "d3": _f(r.chg_3d),
                     "trend": _f(r.daily_trend), "spd": _f(r.DBRegionSoldPerDay, 0)}
    up = tr.sort_values("daily_trend", ascending=False).head(MOVERS)
    down = tr.sort_values("daily_trend").head(MOVERS)
    return {"up": [row(r) for r in up.itertuples() if r.daily_trend > 0],
            "down": [row(r) for r in down.itertuples() if r.daily_trend < 0]}


def margins(con, addons: str | None, chars: dict) -> list:
    if not addons:
        return []
    cm = A.crafting_margins(con, addons, chars)
    if cm.empty:
        return []
    cm = cm[(cm["mine"] | (cm["learnable_by"].fillna("") != "")) & ~cm["thin_market"].fillna(False) & cm["profit"].notna()]
    # (one row a product, its best way, and the best you know: "Essence of Water" twice, from two transmutes. 2026-12-24)
    top = cm.sort_values("profit", ascending=False).drop_duplicates(["item_id", "mine"]).head(MARGIN_ROWS)
    hist = A.crafting_margin_history(con, addons, days=14)
    by = {sp: g.sort_values("day")["profit"].tolist() for sp, g in hist.groupby("spell")} if not hist.empty else {}
    out = []
    for r in top.itertuples():
        out.append({"spell": int(r.spell), "item": _i(r.item_id), "prof": r.profession, "cost": _i(r.cost),
                    "net": _i(r.revenue_net), "profit": _i(r.profit), "margin": _f(r.margin),
                    "spd": _f(r.region_sold_per_day, 0), "mine": bool(r.mine),
                    "learn": (r.learnable_by or None) if not r.mine else None,
                    "hist": [_i(v) or 0 for v in by.get(int(r.spell), [])]})
    return out


LEDGER_ROWS = 25
PROFIT_DAYS = 30


def ledger(con, addons: str | None, chars: dict, keep=None) -> dict:
    """Recent transactions (TSM's, then Goldfang's own: analytics.tsm_transactions) and profit by item over the last
    PROFIT_DAYS (sale takings minus what you paid: FIFO purchases, else today's mat cost for what you craft)."""
    import time as _t
    tx = A.tsm_transactions(con, addons=addons)
    rows = []
    for kind, key in (("sale", "tsm_sales"), ("buy", "tsm_buys"), ("expired", "tsm_expired"), ("cancelled", "tsm_cancelled")):
        df = tx[key]
        if df.empty:
            continue
        for r in df.dropna(subset=["item_id"]).itertuples():
            k = kind
            if kind in ("sale", "buy") and getattr(r, "source", "") == "Vendor":
                k = "vendor " + kind
            price = getattr(r, "price", None)
            rows.append({"t": int(r.time), "k": k, "item": int(r.item_id), "qty": _i(r.quantity),
                         "unit": _i(price) if price is not None else None, "char": str(r.player or "").split(" - ")[0] or None})
    if keep is not None:
        rows = [r for r in rows if keep(r["char"])]
    rows.sort(key=lambda x: -x["t"])
    out = {"recent": rows[:LEDGER_ROWS]}
    crafted = set()
    if addons:
        try:
            cm = A.crafting_margins(con, addons, chars)
            crafted = set(cm.loc[cm["mine"], "item_id"].dropna().astype(int)) if not cm.empty else set()
        except Exception:  # noqa: BLE001  (crafted items only refine the cost basis)
            pass
    p = _only(A.realized_profit(con, addons, crafted), keep, "player")
    if not p.empty:
        p = p[p["time"] >= _t.time() - PROFIT_DAYS * 86400]
        by = (p.groupby("item_id").agg(units=("quantity", "sum"), rev=("revenue_net", "sum"), cost=("cost", "sum"),
                                       profit=("profit", "sum"), basis=("basis", "first")).reset_index()
              .sort_values("profit", ascending=False))
        item = lambda r: {"item": int(r.item_id), "units": _i(r.units), "rev": _i(r.rev), "cost": _i(r.cost), "profit": _i(r.profit),
                          "basis": r.basis if isinstance(r.basis, str) else None}
        # deposits lost to auctions that ran out or were cancelled in these days come off the profit
        lost = A.deposits_gone(con, addons, _t.time() - PROFIT_DAYS * 86400, keep=keep)
        by["profit"] -= by["item_id"].map(lambda i: lost.get(int(i), 0))
        by = by.sort_values("profit", ascending=False)
        out["best"] = [item(r) for r in by.head(8).itertuples()]
        out["worst"] = [item(r) for r in by[by["profit"] < 0].tail(5).itertuples()]
        out["total"] = {"rev": _i(p["revenue_net"].sum()), "cost": _i(p["cost"].sum()), "profit": _i(p["profit"].sum() - sum(lost.values())), "days": PROFIT_DAYS}
    return out


def sessions(con, keep=None) -> dict:
    s = _only(A.sessions(con), keep)
    out = {}
    if not s.empty:
        s = s[s["hours"] >= 1 / 60].sort_values("start", ascending=False).head(SESSION_ROWS)
        # an end read during logout (0 gold) with no later session to repair it from: unknown, not a loss
        unknown = lambda r: r.stop_money == 0 and (r.start_money or 0) > 0
        out["list"] = [{"char": r.character, "t": int(r.start), "h": _f(r.hours), "zone": r.zone if isinstance(r.zone, str) else None,
                        "g": None if unknown(r) else _i(r.gold_change), "gph": None if unknown(r) else _i(r.gold_per_hour),
                        "lvl": _i(r.level), "field": _i(r.field_money)} for r in s.itertuples()]
    gs = _only(A.gathering_sessions(con), keep)
    if not gs.empty:
        gs = gs.sort_values("started", ascending=False).head(12)
        out["gathering"] = [{"char": r.character, "t": int(pd.Timestamp(r.started).timestamp()), "h": _f(r.hours),
                             "zone": r.zone if isinstance(r.zone, str) else None, "n": _i(r.items_gathered),
                             "top": _i(r.top_item_id), "v": _i(r.value), "vph": _i(r.value_per_hour)} for r in gs.itertuples()]
    gph = _only(A.gold_per_played_hour(con), keep)
    if not gph.empty:
        gph = gph.dropna(subset=["gold_per_hour"]).sort_values("observed_at", ascending=False).head(10)
        out["played"] = [{"char": r.character, "t": int(r.observed_at), "h": _f(r.d_played_h), "g": _i(r.d_gold),
                          "gph": _i(r.gold_per_hour)} for r in gph.itertuples()]
    return out


def build(con, addons: str | None, chars: dict, prices: pd.DataFrame | None = None, keep=None) -> dict:
    """plan.stats; each part on its own, so one failing leaves the rest (its error is kept). keep: only this ruleset's
    characters (wowgold.rulesets.keeper; 2026-11-27, gold, holdings, the ledger and sessions were every ruleset's)."""
    out = {}
    for key, fn in (("gold", lambda: gold(con, keep)), ("inventory", lambda: inventory(con, keep)), ("selling", lambda: selling(con)),
                    ("movers", lambda: movers(con, prices)), ("margins", lambda: margins(con, addons, chars)),
                    ("ledger", lambda: ledger(con, addons, chars, keep)),
                    ("sessions", lambda: sessions(con, keep))):
        try:
            out[key] = fn()
        except Exception as e:  # noqa: BLE001  (a stats section never breaks the export)
            out[key] = {"error": f"{type(e).__name__}: {e}"}
    return out


def item_ids(stats: dict) -> set:
    """Every item the stats name, so Data.lua carries their names."""
    ids = set()
    inv, sell, mv, ses, led = (stats.get(k) or {} for k in ("inventory", "selling", "movers", "sessions", "ledger"))
    for x in ((inv.get("top") or []) + (sell.get("items") or []) + (mv.get("up") or []) + (mv.get("down") or [])
              + (led.get("recent") or []) + (led.get("best") or []) + (led.get("worst") or [])):
        ids.add(x["item"])
    for x in stats.get("margins") or []:
        if isinstance(x, dict) and x.get("item"):
            ids.add(x["item"])
    for x in ses.get("gathering") or []:
        if x.get("top"):
            ids.add(x["top"])
    return ids
