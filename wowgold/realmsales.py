"""Sold per day on your own auction house, from the hourly Battle.net snapshots (release plan section 5).

A listing that vanishes between two snapshots was bought, cancelled or ran out. This module tells those apart as far as
the snapshots allow, then turns the hourly sales into a per-item sold-per-day figure with a coverage measure.

Classifying one vanished listing (classify_transition):
  * ran out: its expiry fell before the newer snapshot. Each listing carries bounds on when it expires, narrowed by
    every time_left bucket it was seen in (SHORT < 30 min, MEDIUM 30 min - 2 h, LONG 2 - 12 h, VERY_LONG 12 - 48 h) and,
    for one first seen right after it was posted, by the posting durations (2, 8 or 24 h). On house 114 (2026-11-12 to
    -22) every listing that vanished while SHORT was at its expiry, every one that vanished while LONG or VERY_LONG
    was early, and MEDIUM was mixed (68-77% at expiry): time_left alone can't settle MEDIUM, the bounds can.
  * cancelled: a commodity listing that vanished while a cheaper one of the same item sat there the whole hour. The
    commodity AH sells cheapest first, so it can't have been bought (on house 114 that was 10% of early vanishes).
    For items (gear and the like, bought one listing at a time) the same rule is weaker; it uses the item's variant
    (bonus lists) when known.
  * bought: anything else that vanished early, plus the part of a commodity stack that shrank.
What can't be told apart: a cancel of the cheapest listing (an undercut repost) reads as a sale. That is most of the
remaining over-count (house 114: listings called sold were reposted, same stack 0-20% cheaper, within the hour 30% of
the time against 17% for certain sales, partly bought stacks); sold_per_day reports it as it is and leaves any scaling
to the caller.

Turning that into sold per day (sold_per_day): the hours are grouped into 24-hour blocks counted back from the newest
snapshot; a transition longer than MAX_GAP (the PC was off, or the API's dump didn't change) is skipped, and the time it
covers doesn't count as watched. Each block with at least MIN_BLOCK_HOURS watched gives a rate (sold in the block x 24 /
hours watched); with 3 or more blocks each is capped at SPIKE_CAP x the item's median block rate (one buy-out day
doesn't carry it), and the estimate is the hours-weighted mean of the rates. (A plain median of the blocks was noisier:
with 3-7 blocks it throws most of the counts away, and for an item that sells every other day it is 0.) Each item also
gets the hours watched, the blocks used, the listings counted as sold, and a confidence 0-1. The watched hours are the
PC's: if it is never on at some hours of the day (house 114: 10-14 UTC), those hours are assumed to sell like the rest.

from_item_stats does the same aggregation over the older per-snapshot counts (ah_item_stats.gone_not_short_quantity,
which counts MEDIUM vanishes as sales and has no cancel rule), so the two can be compared; replay_raw runs the full
classifier over the raw hourly dumps the pipeline keeps in work/api/raw.

Wired in 2026-11-22 (the database section at the end): bnet.snapshot_house classifies each snapshot as it arrives,
backfill (python -m wowgold.realmsales backfill; the pipeline runs it once by itself) fills the history from the raw
dumps, and analytics.with_realm_sales uses per_item alongside the region numbers.
"""
from __future__ import annotations

import collections
import gzip
import json
import math
import re
import statistics
from dataclasses import dataclass, field
from pathlib import Path
from typing import Iterable

HOUR = 3600
DAY = 86400
# time_left buckets: remaining seconds [lo, hi)
BUCKETS = {"SHORT": (0, 30 * 60), "MEDIUM": (30 * 60, 2 * HOUR), "LONG": (2 * HOUR, 12 * HOUR), "VERY_LONG": (12 * HOUR, 48 * HOUR)}
DURATIONS = (2 * HOUR, 8 * HOUR, 24 * HOUR)   # what players can post for (house 114: new listings live 2, 8 or 24 h)
MAX_GAP = 90 * 60          # longer between two snapshots: the hours aren't counted (sales, expiries and cancels blur)
SLACK = 10 * 60            # Last-Modified isn't the exact moment of the data; expiries this close to a snapshot are
                           # treated as possibly on either side of it
MIN_BLOCK_HOURS = 6        # a 24-hour block needs this many watched hours to give a rate (house 114's PC is on
                           # 9-12 h a day: a 12 h threshold left 2 blocks in 11 days)
SPIKE_CAP = 3.0            # a block's rate counts up to this many times the item's median block rate
PRICE_EPS = 1e-9


@dataclass
class Listing:
    item: int
    qty: int
    unit: float | None
    exp_lo: float          # it expires no earlier than this (unix) ...
    exp_hi: float          # ... and no later than this
    variant: str = ""      # items: bonus lists etc., so a cheaper listing of another variant doesn't count as a substitute


@dataclass
class Hour:
    """What one transition (t0 -> t1) did to each item: units and listings, by fate. Floats: a listing whose expiry
    straddles the newer snapshot is split between expired and early by how much of its expiry window lies past it."""
    t0: int
    t1: int
    items: dict = field(default_factory=lambda: collections.defaultdict(lambda: collections.Counter()))


def bounds(ts: float, time_left: str | None) -> tuple[float, float]:
    lo, hi = BUCKETS.get(time_left or "", (0, 48 * HOUR))
    return ts + lo, ts + hi


def posted_bounds(prev_ts: float, ts: float, time_left: str | None) -> tuple[float, float]:
    """Expiry bounds for a listing first seen at ts that wasn't there at prev_ts: posted in (prev_ts, ts] for one of
    DURATIONS, and consistent with the bucket it shows (by more than SLACK: a 2 h listing posted right at ts sits on
    the MEDIUM/LONG edge, and shouldn't widen a LONG one's bounds to 2 h)."""
    lo, hi = bounds(ts, time_left)
    fits = [(prev_ts + d, ts + d) for d in DURATIONS if prev_ts + d < hi - SLACK and ts + d > lo + SLACK]
    if not fits:
        return lo, hi
    return max(lo, min(a for a, _ in fits)), min(hi, max(b for _, b in fits))


def expired_share(lst: Listing, t1: float, slack: float = SLACK) -> float:
    """How likely a listing that vanished by t1 ran out rather than went early: 1 if it was due before t1, 0 if it
    couldn't have been, else the part of its expiry window before t1 (+ slack)."""
    cut = t1 + slack
    if lst.exp_hi <= cut:
        return 1.0
    if lst.exp_lo >= cut:
        return 0.0
    return (cut - lst.exp_lo) / max(lst.exp_hi - lst.exp_lo, 1.0)


def frontiers(prev: dict[int, Listing], cur_qty: dict[int, int]) -> dict[tuple, float]:
    """The cheapest listing still there at the newer snapshot, per (item, variant): it sat there the whole time, so
    nothing dearer of that item could have been bought from the commodity AH (it fills cheapest first)."""
    front: dict = {}
    for aid, l in prev.items():
        if aid in cur_qty and l.unit is not None:
            k = (l.item, l.variant)
            if l.unit < front.get(k, math.inf):
                front[k] = l.unit
    return front


def listing_fate(l: Listing, now_qty: int | None, t1: float, frontier: float = math.inf, use_frontier: bool = True) -> dict:
    """What happened to one listing by t1 (now_qty: its quantity then, None if gone), in units and listings:
    {q_sold, n_sold, n_partial, q_cancelled, n_cancelled, q_expired, n_expired} (missing = 0)."""
    if now_qty is not None:
        return {"q_sold": l.qty - now_qty, "n_partial": 1} if now_qty < l.qty else {}   # a commodity stack partly bought
    f = {}
    e = expired_share(l, t1)
    if e:
        f["q_expired"], f["n_expired"] = e * l.qty, e
    early = 1.0 - e
    if early:
        if use_frontier and l.unit is not None and l.unit > frontier * (1 + PRICE_EPS):
            f["q_cancelled"], f["n_cancelled"] = early * l.qty, early
        else:
            f["q_sold"], f["n_sold"] = early * l.qty, early
    return f


def classify_transition(prev: dict[int, Listing], cur_qty: dict[int, int], kind: str, t0: int, t1: int,
                        item_frontier: bool = True) -> Hour:
    """One snapshot to the next. prev: auction_id -> Listing at t0; cur_qty: auction_id -> quantity at t1.
    Fates per item (units 'q_*', listings 'n_*'): sold, cancelled (a cheaper one sat there all hour), expired."""
    out = Hour(t0, t1)
    front = frontiers(prev, cur_qty)
    use = kind == "commodities" or item_frontier
    for aid, l in prev.items():
        f = listing_fate(l, cur_qty.get(aid), t1, front.get((l.item, l.variant), math.inf), use)
        if f:
            out.items[l.item].update(f)
    return out


class Tracker:
    """Feeds one house's snapshots of one kind ('items' or 'commodities') in time order; keeps each listing's expiry
    bounds between snapshots and returns an Hour for each transition no longer than max_gap (None otherwise)."""

    def __init__(self, kind: str, max_gap: int = MAX_GAP, item_frontier: bool = True):
        self.kind, self.max_gap, self.item_frontier = kind, max_gap, item_frontier
        self.listings: dict[int, Listing] = {}
        self.ts: int | None = None

    def step(self, ts: int, auctions: Iterable[tuple]) -> Hour | None:
        """auctions: (auction_id, item_id, quantity, unit_price|None, time_left[, variant])."""
        rows = list(auctions)
        prev_ts, prev = self.ts, self.listings
        ok = prev_ts is not None and 0 < ts - prev_ts <= self.max_gap
        hour = classify_transition(prev, {r[0]: r[2] for r in rows}, self.kind, prev_ts, ts, self.item_frontier) if ok else None
        self.listings, self.ts = carry(prev, prev_ts, ts, rows, ok), ts
        return hour


def carry(prev: dict[int, Listing], prev_ts: int | None, ts: int, rows: list[tuple], ok: bool) -> dict[int, Listing]:
    """The listings at ts with their expiry bounds: a listing seen before keeps the narrower of its old bounds and its
    new bucket's; a new one (ok: the previous snapshot was within the gap) gets the posting durations'."""
    nxt: dict[int, Listing] = {}
    for r in rows:
        aid, iid, q, unit, tl = r[:5]
        var = r[5] if len(r) > 5 else ""
        lo, hi = bounds(ts, tl)
        old = prev.get(aid)
        if old is not None:
            lo, hi = max(lo, old.exp_lo), min(hi, old.exp_hi)
            if lo > hi:                          # bucket edges vs Last-Modified jitter: trust the newer bucket
                lo, hi = bounds(ts, tl)
        elif ok:
            lo, hi = posted_bounds(prev_ts, ts, tl)
        nxt[aid] = Listing(iid, q, unit, lo, hi, var)
    return nxt


# ----------------------------------------------------------------------------- per day


@dataclass
class Estimate:
    item_id: int
    sold_per_day: float
    blocks: int            # 24-hour blocks that gave a rate
    hours: float           # watched hours in those blocks (the item's coverage)
    sold_listings: float   # listings counted as sold in them (partial commodity buys count one each)
    confidence: float      # 0-1: enough watched days, and enough sales to go on
    method: str            # 'capped' (blocks capped at SPIKE_CAP x their median) | 'pooled' (sparse item, or < 3 blocks)


def _blocks(newest: int, t: int) -> int:
    return int((newest - t) // DAY)


def confidence(blocks: int, listings: float) -> float:
    """0-1. Half of it from days watched (3 or more = full), half from how many sales it rests on (Poisson: the
    relative error of n counts is 1/sqrt(n); 25 or more = full)."""
    d = min(blocks, 3) / 3
    n = min(math.sqrt(max(listings, 0)) / 5, 1.0)
    return round(0.5 * d + 0.5 * n, 2)


def sold_per_day(hours: Iterable[tuple[int, int, dict]], days: int = 7, min_block_hours: float = MIN_BLOCK_HOURS,
                 newest: int | None = None, field_q: str = "q_sold", field_n: str = "n_sold") -> dict[int, Estimate]:
    """hours: (t0, t1, {item: counts}) for every transition that counts (gaps already left out). Only the last `days`
    24-hour blocks before `newest` (default: the newest t1). Items that never sold in a usable block are left out:
    every item listed that isn't in the result sold 0 in the hours watched."""
    hours = list(hours)
    if not hours:
        return {}
    newest = newest or max(h[1] for h in hours)
    watched = collections.Counter()
    sold = collections.defaultdict(collections.Counter)
    lists = collections.defaultdict(collections.Counter)
    for t0, t1, items in hours:
        b = _blocks(newest, t1)
        if b >= days or t1 > newest:
            continue
        watched[b] += (t1 - t0) / HOUR
        for iid, c in items.items():
            q = c.get(field_q, 0)
            if q:
                sold[iid][b] += q
                lists[iid][b] += c.get(field_n, 0) + c.get("n_partial", 0)
    use = [b for b, h in watched.items() if h >= min_block_hours]
    if not use:
        return {}
    hours_used = sum(watched[b] for b in use)
    out = {}
    for iid, per in sold.items():
        rates = [per.get(b, 0) * 24 / watched[b] for b in use]
        med = statistics.median(rates)
        if med > 0 and len(use) >= 3:
            # one buy-out day can't carry it: no block counts for more than SPIKE_CAP x the typical one
            rates, how = [min(r, SPIKE_CAP * med) for r in rates], "capped"
        else:
            how = "pooled"
        v = sum(r * watched[b] for r, b in zip(rates, use)) / hours_used
        n = sum(lists[iid].get(b, 0) for b in use)
        out[iid] = Estimate(iid, v, len(use), hours_used, n, confidence(len(use), n), how)
    return out


# ----------------------------------------------------------------------------- sources


def _ts(p: Path) -> int:
    m = re.search(r"_(\d+)\.json", p.name)
    return int(m.group(1)) if m else 0


def _variant(item: dict) -> str:
    bl = item.get("bonus_lists")
    return ",".join(map(str, sorted(bl))) if bl else ""


def parse_dump(kind: str, body: bytes) -> list[tuple]:
    """A raw auctions dump (as bnet.snapshot_house saves it) -> (auction_id, item, qty, unit, time_left, variant)."""
    return parse_auctions(kind, json.loads(body).get("auctions") or [])


def parse_auctions(kind: str, auctions: list[dict]) -> list[tuple]:
    """The API's auctions list -> (auction_id, item, qty, unit, time_left, variant)."""
    out = []
    for a in auctions:
        q = int(a.get("quantity", 1)) or 1
        if kind == "commodities":
            unit = a.get("unit_price")
        else:
            bo = a.get("buyout")
            unit = bo / q if bo else None
        out.append((int(a["id"]), int(a["item"]["id"]), q, float(unit) if unit else None, a.get("time_left"),
                    "" if kind == "commodities" else _variant(a["item"])))
    return out


def replay_raw(raw_dir: str | Path, house_id: int = 114, item_frontier: bool = True) -> list[tuple[int, int, dict]]:
    """Run the classifier over the raw dumps in raw_dir (house{id}_{kind}_{last_modified}.json.gz). Returns the usable
    transitions of both kinds as (t0, t1, {item: counts}), items and commodities merged by transition."""
    out = []
    for kind in ("commodities", "items"):
        tr = Tracker(kind, item_frontier=item_frontier)
        for p in sorted(Path(raw_dir).glob(f"house{house_id}_{kind}_*.json.gz"), key=_ts):
            h = tr.step(_ts(p), parse_dump(kind, gzip.decompress(p.read_bytes())))
            if h is not None:
                out.append((h.t0, h.t1, {i: dict(c) for i, c in h.items.items()}))
    return _merge_kinds(out)


def _merge_kinds(rows: list[tuple[int, int, dict]]) -> list[tuple[int, int, dict]]:
    """The two kinds of one house are snapshotted together: one row per transition, so its hours count once."""
    by = {}
    for t0, t1, items in rows:
        key = (round(t0 / 600), round(t1 / 600))      # the two dumps' Last-Modified differ by a few seconds
        if key not in by:
            by[key] = (t0, t1, collections.defaultdict(collections.Counter))
        for i, c in items.items():
            by[key][2][i].update(c)
    return [(t0, t1, {i: dict(c) for i, c in items.items()}) for t0, t1, items in sorted(by.values(), key=lambda r: r[1])]


def from_item_stats(con, house_id: int = 114, max_gap: int = MAX_GAP) -> list[tuple[int, int, dict]]:
    """The transitions the database has now: ah_item_stats.gone_not_short_quantity as 'q_sold' (vanished while not
    SHORT: MEDIUM ones that ran out and cancels count too) and gone_auctions as 'n_sold'. Snapshots more than max_gap
    after the previous one of their kind are left out (their 'gone' covers the whole gap)."""
    snaps = con.execute("SELECT snapshot_id, kind, last_modified FROM ah_snapshots WHERE house_id=? ORDER BY kind, last_modified",
                        (house_id,)).fetchall()
    keep, last = {}, {}
    for sid, kind, ts in snaps:
        p = last.get(kind)
        if p is not None and 0 < ts - p <= max_gap:
            keep[sid] = (p, ts)
        last[kind] = ts
    rows = collections.defaultdict(dict)
    for sid, iid, gq, gn in con.execute("SELECT snapshot_id, item_id, gone_not_short_quantity, gone_auctions FROM ah_item_stats "
                                        "WHERE gone_quantity IS NOT NULL AND gone_not_short_quantity > 0"):
        if sid in keep:
            rows[sid][iid] = {"q_sold": gq, "n_sold": gn or 0}
    return _merge_kinds([(keep[s][0], keep[s][1], rows.get(s, {})) for s in keep])


def estimate(con=None, raw_dir: str | Path | None = None, house_id: int = 114, days: int = 7) -> dict[int, Estimate]:
    """Sold per day per item on your house: from the raw dumps when there are any (the full classifier), else from
    the database's per-snapshot counts."""
    if raw_dir is not None and any(Path(raw_dir).glob(f"house{house_id}_*.json.gz")):
        return sold_per_day(replay_raw(raw_dir, house_id), days)
    if con is None:
        return {}
    return sold_per_day(from_item_stats(con, house_id), days)


# ----------------------------------------------------------------------------- the database (2026-11-22, the owner:
# "use it alongside the region numbers, not instead of them")
#
# bnet.snapshot_house classifies each new snapshot against the last one as it arrives (snapshot_step) and keeps the
# counts per item (ah_item_fates) and which snapshots were classified, with the one before (ah_fate_snapshots, so the
# watched hours are known even for an hour nothing sold in); the last listings' expiry bounds are kept beside them
# (ah_last_bounds) so the next hour starts from what the hours before narrowed them to. backfill fills the same tables
# once from the raw dumps. The old ah_item_stats.gone_* columns are written as before.


def fate_counts(hour: Hour) -> dict[int, tuple]:
    """{item: (units sold, listings sold (a partly bought stack counts one), units cancelled, units ran out, listings
    ran out)}."""
    out = {}
    for iid, c in hour.items.items():
        v = (c.get("q_sold", 0), c.get("n_sold", 0) + c.get("n_partial", 0), c.get("q_cancelled", 0), c.get("q_expired", 0),
             c.get("n_expired", 0))
        if any(v):
            out[int(iid)] = tuple(float(x) for x in v)
    return out


def store_fates(con, snapshot_id: int, t0: int, hour: Hour) -> None:
    """One classified transition (prev snapshot at t0 -> this one), replacing any kept before (so backfill can rerun)."""
    con.execute("DELETE FROM ah_item_fates WHERE snapshot_id=?", (snapshot_id,))
    con.execute("INSERT OR REPLACE INTO ah_fate_snapshots(snapshot_id, prev_modified) VALUES (?,?)", (snapshot_id, int(t0)))
    con.executemany("INSERT INTO ah_item_fates(snapshot_id, item_id, sold_quantity, sold_auctions, cancelled_quantity, "
                    "expired_quantity, expired_auctions) VALUES (?,?,?,?,?,?,?)", [(snapshot_id, i, *v) for i, v in fate_counts(hour).items()])


def last_listings(con, house_id: int, kind: str, prev_ts: int | None) -> dict[int, Listing]:
    """The listings of the newest snapshot kept (ah_last_listings) with their expiry bounds. One with no bounds kept
    (stored before they were) gets its time_left bucket's at prev_ts, as a first snapshot would."""
    out = {}
    for aid, iid, q, u, tl, lo, hi, var in con.execute(
            "SELECT l.auction_id, l.item_id, l.quantity, l.unit_price, l.time_left, b.exp_lo, b.exp_hi, b.variant "
            "FROM ah_last_listings l LEFT JOIN ah_last_bounds b "
            "ON b.house_id = l.house_id AND b.kind = l.kind AND b.auction_id = l.auction_id WHERE l.house_id=? AND l.kind=?",
            (house_id, kind)):
        if lo is None or hi is None:
            if prev_ts is None:
                continue
            lo, hi = bounds(prev_ts, tl)
        out[int(aid)] = Listing(int(iid), int(q), u, float(lo), float(hi), var or "")
    return out


def store_bounds(con, house_id: int, kind: str, listings: dict[int, Listing]) -> None:
    con.execute("DELETE FROM ah_last_bounds WHERE house_id=? AND kind=?", (house_id, kind))
    con.executemany("INSERT INTO ah_last_bounds(house_id, kind, auction_id, exp_lo, exp_hi, variant) VALUES (?,?,?,?,?,?)",
                    [(house_id, kind, aid, l.exp_lo, l.exp_hi, l.variant) for aid, l in listings.items()])


def snapshot_step(con, house_id: int, kind: str, snapshot_id: int, prev_ts: int | None, ts: int,
                  rows: list[tuple]) -> Hour | None:
    """A new snapshot (rows: parse_auctions) against the last one kept (at prev_ts): stores the fates when the gap is
    within MAX_GAP, and the new listings' bounds either way (as Tracker.step computes them). Call it before
    ah_last_listings is replaced."""
    prev = last_listings(con, house_id, kind, prev_ts)
    ok = prev_ts is not None and 0 < ts - prev_ts <= MAX_GAP
    hour = None
    if ok:
        hour = classify_transition(prev, {r[0]: r[2] for r in rows}, kind, prev_ts, ts)
        store_fates(con, snapshot_id, prev_ts, hour)
    store_bounds(con, house_id, kind, carry(prev, prev_ts, ts, rows, ok))
    return hour


def backfill(con, raw_dir: str | Path, house_id: int = 114) -> dict:
    """The classifier over the raw dumps (work/api/raw), stored for every snapshot the database still has, so the
    estimate doesn't start from nothing; then the newest listings' bounds, so the live diff carries on from there.
    Safe to run again: each snapshot's counts are replaced, nothing else is touched. Doesn't commit."""
    snaps = {(k, int(lm)): int(sid) for sid, k, lm in con.execute(
        "SELECT snapshot_id, kind, last_modified FROM ah_snapshots WHERE house_id=?", (house_id,))}
    newest: dict[str, int] = {}
    for k, lm in snaps:
        newest[k] = max(newest.get(k, lm), lm)
    out = {"dumps": 0, "stored": 0, "bounds": []}
    for kind in ("commodities", "items"):
        tr = Tracker(kind)
        for p in sorted(Path(raw_dir).glob(f"house{house_id}_{kind}_*.json.gz"), key=_ts):
            prev_ts, ts = tr.ts, _ts(p)
            try:
                rows = parse_dump(kind, gzip.decompress(p.read_bytes()))
            except (OSError, ValueError, EOFError):     # a half-written or damaged dump: a gap, as if the PC was off
                tr.listings, tr.ts = {}, None
                continue
            h = tr.step(ts, rows)
            out["dumps"] += 1
            sid = snaps.get((kind, ts))
            if h is not None and sid is not None:
                store_fates(con, sid, prev_ts, h)
                out["stored"] += 1
        if tr.ts is not None and tr.ts == newest.get(kind):
            store_bounds(con, house_id, kind, tr.listings)
            out["bounds"].append(kind)
    return out


def needs_backfill(con, house_id: int) -> bool:
    """Nothing classified yet for this house (the first run after this was added, or a new house)."""
    return con.execute("SELECT 1 FROM ah_fate_snapshots f JOIN ah_snapshots s USING(snapshot_id) WHERE s.house_id=? LIMIT 1",
                       (house_id,)).fetchone() is None


def from_fates(con, house_id: int = 114, days: int = 7) -> list[tuple[int, int, dict]]:
    """The classified transitions the database keeps, newest `days` (+1, for the block edges), both kinds merged:
    (t0, t1, {item: {q_sold, n_sold, q_cancelled, q_expired, n_expired}}) for sold_per_day."""
    snaps = con.execute("SELECT f.snapshot_id, f.prev_modified, s.last_modified FROM ah_fate_snapshots f "
                        "JOIN ah_snapshots s USING(snapshot_id) WHERE s.house_id=? ORDER BY s.last_modified", (house_id,)).fetchall()
    if not snaps:
        return []
    cut = snaps[-1][2] - (days + 1) * DAY
    keep = {sid: (int(t0), int(t1)) for sid, t0, t1 in snaps if t1 >= cut and 0 < t1 - t0 <= MAX_GAP}
    items: dict = collections.defaultdict(dict)
    for sid, iid, sq, sn, cq, eq, en in con.execute(
            "SELECT f.snapshot_id, f.item_id, f.sold_quantity, f.sold_auctions, f.cancelled_quantity, f.expired_quantity, "
            "f.expired_auctions "
            "FROM ah_item_fates f JOIN ah_snapshots s USING(snapshot_id) WHERE s.house_id=? AND s.last_modified >= ?",
            (house_id, cut)):
        if sid in keep:
            items[sid][int(iid)] = {"q_sold": sq or 0, "n_sold": sn or 0, "q_cancelled": cq or 0, "q_expired": eq or 0,
                                   "n_expired": en or 0}
    return _merge_kinds([(t0, t1, items.get(sid, {})) for sid, (t0, t1) in keep.items()])


@dataclass
class RealmSales:
    item_id: int
    sold_per_day: float        # 0: it ran out (or was cancelled) in the hours watched but never sold
    confidence: float          # of sold_per_day (confidence(): days watched and listings sold)
    expired_per_day: float     # units that ran out unsold, a day
    sold_listings: float
    expired_listings: float
    seen_confidence: float     # the same over every listing that sold or ran out: how well its fate is known


def per_item(con, house_id: int = 114, days: int = 7) -> dict[int, RealmSales]:
    """Sold and ran out per day per item on your house, from what the database keeps (bnet.snapshot_house, backfill).
    An item that ran out in the hours watched but never sold is in it with sold_per_day 0 and the confidence the days
    watched alone give."""
    tr = from_fates(con, house_id, days)
    sold = sold_per_day(tr, days)
    ran_out = sold_per_day(tr, days, field_q="q_expired", field_n="n_expired")
    out = {}
    for iid in set(sold) | set(ran_out):
        s, e = sold.get(iid), ran_out.get(iid)
        blocks = (s or e).blocks
        n_sold, n_exp = (s.sold_listings if s else 0.0), (e.sold_listings if e else 0.0)
        out[iid] = RealmSales(iid, s.sold_per_day if s else 0.0, s.confidence if s else confidence(blocks, 0),
                              e.sold_per_day if e else 0.0, n_sold, n_exp, confidence(blocks, n_sold + n_exp))
    return out


def main(argv=None) -> int:
    """python -m wowgold.realmsales backfill [--db PATH] [--raw DIR] [--house N]: fill the realm sales history once
    from the raw dumps (the pipeline does it by itself the first time it finds none)."""
    import argparse
    from .paths import project_root
    ap = argparse.ArgumentParser(prog="python -m wowgold.realmsales", description=main.__doc__)
    ap.add_argument("command", choices=["backfill"])
    ap.add_argument("--db", default=str(project_root() / "data" / "wowgold.sqlite"))
    ap.add_argument("--raw", default=str(project_root() / "work" / "api" / "raw"))
    ap.add_argument("--house", type=int, default=None, help="default: data/house.json, else 114")
    a = ap.parse_args(argv)
    from .db import connect
    house = a.house
    if house is None:
        from .analytics import load_house
        house = load_house() or 114
    con = connect(a.db)
    res = backfill(con, a.raw, house)
    con.commit()
    print(f"realm sales backfill, house {house}: {res['dumps']} dumps read, {res['stored']} hours stored, "
          f"expiry bounds carried for {', '.join(res['bounds']) or 'none'}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
