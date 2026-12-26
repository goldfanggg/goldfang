"""The vendor prices Goldfang uses, checked against what merchants in the game charge (2026-12-15, the owner: "yes build
the vendor price check", after Blizzard cut six dungeon materials' vendor price from 2.50g to 50s on 2026-12-07 without a
word in the hotfix notes).

The addon writes down each merchant's prices as you open it (GoldfangDB.merchantSeen: {item: "price:stack:time:npc"},
Vendor.lua). One visit's items share a time, and a merchant takes the same share off everything it sells: your standing
with its faction (5% at Friendly up to 20% at Exalted) and Forever's Bartering perk (10%). So the visit's discount is the
one most of its items fit, and an item that doesn't fit it has a new price: its price now is what you saw, the discount
taken back off. Those prices replace the recipe data's (analytics.VENDOR_SEEN), so flips, crafting plans and costs use
them, and the plan lists them (plan.vendorChanged) for the Flips page."""
from __future__ import annotations

import time

REP = (1.0, 0.95, 0.90, 0.85, 0.80)
BARTER = (1.0, 0.90)
DISCOUNTS = sorted({round(r * b, 4) for r in REP for b in BARTER}, reverse=True)
TOL = 0.03          # a price within 3% (and a copper a unit) of the expected one is the same price, rounding apart
KEEP_DAYS = 30      # a sighting older than this says nothing about now
SHOW_DAYS = 14      # how long a change is listed for you


def parse(seen) -> dict[int, dict]:
    """GoldfangDB.merchantSeen -> {item: {price, stack, t, npc}}; bad rows left out"""
    out = {}
    # (a table whose keys run 1, 2, 3... reads as a list: its keys are the places, from 1)
    rows = seen.items() if isinstance(seen, dict) else enumerate(seen, 1) if isinstance(seen, list) else []
    for k, v in rows:
        try:
            parts = str(v).split(":")
            price, stack, t = int(float(parts[0])), max(1, int(parts[1])), int(parts[2])
            npc = int(parts[3]) if len(parts) > 3 and parts[3] else 0
            item = int(k)
        except (ValueError, IndexError, TypeError):
            continue
        if price > 0:
            out[item] = {"price": price, "stack": stack, "t": t, "npc": npc}
    return out


def _fits(price: int, base: float, stack: int, d: float) -> bool:
    want = base * stack * d
    return abs(price - want) <= max(TOL * want, stack + 1)


def check(seen: dict[int, dict], vbuy: dict[int, int], now: int | None = None) -> tuple[dict[int, int], list[dict]]:
    """(overrides {item: price now, a unit, no discount}, changes [{item, was, now, t, npc}], newest first) from
    parse()'s sightings against the data's vendor prices"""
    now = int(now or time.time())
    visits: dict[int, list[int]] = {}
    for item, s in seen.items():
        if now - s["t"] <= KEEP_DAYS * 86400 and vbuy.get(item):
            visits.setdefault(s["t"], []).append(item)
    overrides, changes = {}, []
    for t, items in visits.items():
        # the visit's discount: the one most of its items fit (the larger on a tie: no discount assumed first)
        best, fit = None, -1
        for d in DISCOUNTS:
            n = sum(1 for i in items if _fits(seen[i]["price"], vbuy[i], seen[i]["stack"], d))
            if n > fit:
                best, fit = d, n
        for i in items:
            s, base = seen[i], vbuy[i]
            if fit > 0 and _fits(s["price"], base, s["stack"], best):
                continue
            if fit <= 0 and any(_fits(s["price"], base, s["stack"], d) for d in DISCOUNTS):
                continue   # (nothing else here to tell the discount by: any discount explains it)
            d = best if fit > 0 else 1.0   # (nothing tells the discount, and no save records your standing: none)
            new = int(round(s["price"] / s["stack"] / d))
            overrides[i] = new
            changes.append({"item": i, "was": int(base), "now": new, "t": t, "npc": s["npc"]})
    changes.sort(key=lambda c: -c["t"])
    return overrides, changes


def from_save(sv, addons: str | None, now: int | None = None) -> tuple[dict[int, int], list[dict]]:
    """check() on a save file's GoldfangDB.merchantSeen, against the recipe data's vendor prices; ({}, []) without"""
    if not sv or not addons:
        return {}, []
    from . import analytics as A
    try:
        db = A.saved_file(sv).get("GoldfangDB") or {}
    except Exception:  # noqa: BLE001  (a save file mid-write: next hour's run)
        return {}, []
    seen = parse(db.get("merchantSeen"))
    if not seen:
        return {}, []
    vbuy, _ = A.vendor_prices(addons, seen_prices=False)
    return check(seen, vbuy, now)


STOCK_DAYS = 60     # a vendor's list this old still says what it has


def stock(seen, now: int | None = None) -> dict[int, dict]:
    """GoldfangDB.vendorStock -> {npc: {t, all (its whole list was shown), items: {item: None, or of limited stock the most
    you've seen}}}: what vendors on Forever really have (2026-12-23); bad rows left out"""
    now = int(now or time.time())
    out = {}
    rows = seen.items() if isinstance(seen, dict) else enumerate(seen, 1) if isinstance(seen, list) else []
    for npc, v in rows:
        try:
            head, _, body = str(v).partition(";")
            t, full = head.split(":")
            items = {int(i): int(n) if n else None for i, _, n in (x.partition("=") for x in body.split(",") if x)}
            if items and now - int(t) <= STOCK_DAYS * 86400:
                out[int(npc)] = {"t": int(t), "all": full == "1", "items": items}
        except (ValueError, TypeError):
            continue
    return out


def stock_from_save(sv) -> dict[int, dict]:
    if not sv:
        return {}
    from . import analytics as A
    try:
        return stock((A.saved_file(sv).get("GoldfangDB") or {}).get("vendorStock"))
    except Exception:  # noqa: BLE001  (a save file mid-write: next hour's run)
        return {}


def limited(data: dict, seen: dict[int, dict]) -> dict[int, dict[int, int]]:
    """the recipe data's {item: {npc: how many}} of limited stock, as your visits found it: what a vendor had is added, and
    a vendor whose whole list you've seen without the item, or with no end of it, is left out"""
    out = {int(i): {int(n): int(k or 1) for n, k in (v or {}).items()} for i, v in data.items()}
    for npc, s in seen.items():
        for item, n in s["items"].items():
            if n is not None:
                out.setdefault(item, {})[npc] = max(n, out.get(item, {}).get(npc, 0), 1)
        for item in [i for i, v in out.items() if npc in v]:
            if item not in s["items"] and s["all"] or item in s["items"] and s["items"][item] is None:
                del out[item][npc]
    return {i: v for i, v in out.items() if v}


def shown(changes: list[dict], now: int | None = None) -> list[dict]:
    """the changes seen in the last SHOW_DAYS, for the Flips page"""
    now = int(now or time.time())
    return [c for c in changes if now - c["t"] <= SHOW_DAYS * 86400]
