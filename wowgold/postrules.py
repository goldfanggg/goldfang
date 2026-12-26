"""Posting rules per item from your TSM groups and Auctioning operations (2026-11-15), read from TSM's saved data when
it's installed, so Goldfang's AH panel posts by your own rules whether TSM is loaded or not.

For every item in a group of your main TSM profile: the group's first Auctioning operation (inherited from parent
groups), its minPrice / normalPrice / maxPrice / undercut evaluated to copper with today's prices
(wowgold.tsm_price, the same evaluator the profile audit uses), and its postCap. Accounting sources (avgbuy,
smartavgbuy, avgsell, ...) come from your own transactions (analytics.tsm_transactions: TSM's, then Goldfang's).
A price that can't be evaluated (a source with no data on Forever) is left out; the panel then keeps its own min.
"""
from __future__ import annotations

import collections
import time
from pathlib import Path

from . import analytics as A
from .audit_tsm import ACCOUNTING, Profile, build_source_fn
from .forever_items import ForeverItemIndex, item_id
from .tsm_price import INVALID, Evaluator


def _prices(con) -> dict:
    """{source (lower case): {"i:123": value}} from the latest TSM AppHelper blocks."""
    out = collections.defaultdict(dict)
    for item, source, value in con.execute(
            "SELECT v.item, v.source, v.value FROM apphelper_values v JOIN apphelper_blocks b USING(block_id) "
            "WHERE b.block_id IN (SELECT MAX(block_id) FROM apphelper_blocks GROUP BY tag, realm)"):
        out[str(source).lower()][item] = float(value)
    return dict(out)


def _accounting(con) -> dict:
    """{source: {"i:123": copper}} for TSM's accounting sources, from your transactions."""
    tx = A.tsm_transactions(con)
    out = {}
    for key, kind in (("tsm_buys", "buy"), ("tsm_sales", "sell")):
        df = tx[key]
        if df.empty:
            continue
        df = df.dropna(subset=["item_id"])
        g = df.assign(v=df["price"] * df["quantity"]).groupby("item_id")
        avg = (g["v"].sum() / g["quantity"].sum()).to_dict()
        out[f"avg{kind}"] = {f"i:{int(k)}": float(v) for k, v in avg.items()}
        out[f"min{kind}"] = {f"i:{int(k)}": float(v) for k, v in g["price"].min().to_dict().items()}
        out[f"max{kind}"] = {f"i:{int(k)}": float(v) for k, v in g["price"].max().to_dict().items()}
    if "avgbuy" in out:
        out["smartavgbuy"] = out["avgbuy"]   # TSM: the average of the purchases that make up what you hold; close enough
    return out


RULES_FRESH = 86400   # a rule worked out from prices older than this isn't today's


def _old_prices(con) -> bool:
    """the prices your rules are worked out from are over a day old: their app hasn't run since. (2026-12-23, the advice
    review: with prices two days old, a third of the owner's 5,807 rules had a min over the cheapest listing, so the AH
    panel held them: Copper Ore not under 2s 8c at 1s 50c)"""
    try:
        t = con.execute("SELECT MAX(download_time) FROM apphelper_blocks").fetchone()[0]
    except Exception:  # noqa: BLE001  (no such table: nothing to go by)
        return False
    return bool(t) and time.time() - int(t) > RULES_FRESH


def rules(con, addons: str | None) -> dict:
    """{item_id: {g, op, mn, nm, mx, uc, cap}}; {} without a TSM profile copy, or when TSM's prices aren't in use (its
    rules are built from them): then the AH panel's own defaults apply (undercut 1c, never under 80% of the market,
    the market price when nobody else is selling)."""
    if not A.USE_TSM or _old_prices(con):
        return {}
    from .addon import _tsm_db, _tsm_main_profile
    db = _tsm_db(con)
    if not db or not addons:
        return {}
    name = _tsm_main_profile(db)
    if not name:
        return {}
    prof = Profile(db, name)
    prices = _prices(con)
    acct = _accounting(con)
    ah_items = set().union(*(set(v) for v in prices.values())) if prices else set()
    index = ForeverItemIndex.build(Path(addons), ah_items)
    _, vendor = A.vendor_prices(addons)
    installed = {p.name for p in Path(addons).iterdir() if p.is_dir()}
    ev_ref = [None]
    base = build_source_fn(prices, index, dict(vendor), installed, prof, ev_ref)

    # what the offline audit can only call "maybe", with real values (2026-11-15: a profile's prices are often built
    # from crafting, vendorbuy, smartavgbuy and item info, so nothing evaluated without them)
    buy, _ = A.vendor_prices(addons)
    info = {int(r[0]): r[1:] for r in con.execute("SELECT item_id, quality, level, required_level, sell_price FROM items WHERE status=200")}
    sell = A.vendor_sells(con, addons)   # (SkillUp's list alone misses some: Iron Ore)
    craft = {}
    try:
        from .addon import known_characters
        cm = A.crafting_margins(con, addons, known_characters(con, addons))
        if not cm.empty:
            cm = cm.dropna(subset=["item_id", "cost"])
            cm = cm[cm["missing_prices"].fillna("") == ""] if "missing_prices" in cm else cm
            per = (cm["cost"] / cm["output_qty"].fillna(1).clip(lower=1)).groupby(cm["item_id"].astype(int)).min()
            craft = per.to_dict()
    except Exception:  # noqa: BLE001  (crafting cost only fills in one source)
        pass
    QUALITY, LEVEL, REQ = 0, 1, 2

    def source_fn(src: str, item: str):
        iid = item_id(item)
        if src in ACCOUNTING and src in acct:
            v = acct[src].get(item) or acct[src].get(f"i:{iid}")
            return float(v) if v else INVALID
        if src == "crafting":
            v = craft.get(iid)
            return float(v) if v else INVALID
        if src == "vendorbuy":
            v = buy.get(iid)
            return float(v) if v else INVALID
        if src == "matprice":
            v = prices.get("dbmarket", {}).get(f"i:{iid}")
            return float(v) if v else INVALID
        if src in ("itemquality", "itemlevel", "requiredlevel") and iid in info:
            v = info[iid][{"itemquality": QUALITY, "itemlevel": LEVEL, "requiredlevel": REQ}[src]]
            return float(v) if v is not None else INVALID
        if src == "vendorsell":
            v = sell.get(iid)
            return float(v) if v else INVALID
        if src in ("destroy", "convert"):
            return INVALID
        return base(src, item)

    ev = Evaluator(source_fn, prof.custom)
    ev_ref[0] = ev
    num = lambda v: int(round(v)) if isinstance(v, float) and v == v and v > 0 else None
    out = {}
    for item, group in prof.items.items():
        iid = item_id(item)
        if iid is None or not index.exists(iid) or not group:
            continue
        ops = prof.group_ops(group, "Auctioning")
        if not ops:
            continue
        op = ops[0]
        field = lambda f: prof.op_field("Auctioning", op, f)
        vals = {}
        for key, f in (("mn", "minPrice"), ("nm", "normalPrice"), ("mx", "maxPrice"), ("uc", "undercut")):
            text = field(f)
            if text is not None:
                v = ev.evaluate(str(text), f"i:{iid}")
                # an undercut of 0c is a rule too (post at the lowest price, not under it)
                vals[key] = (int(round(v)) if isinstance(v, float) and v == v and v >= 0 else None) if key == "uc" else num(v)
        if not vals.get("mn"):
            continue
        try:
            cap = int(field("postCap") or 0) or None
        except (TypeError, ValueError):
            cap = None
        out[iid] = {"g": group.split("`")[-1], "op": op, "cap": cap, **{k: v for k, v in vals.items() if v is not None}}
    return out
