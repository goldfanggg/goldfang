"""Sold per day on your own auction house (wowgold.realmsales): vanished listings split into bought, cancelled and
ran out, then turned into a per-day rate over the hours the snapshots actually watched."""
import gzip
import json

import pytest

from wowgold import realmsales as R
from wowgold.db import connect

H = 3600
T = 1_800_000_000
ORE, SWORD = 2770, 15248


def snaps(tracker, *steps):
    """Feed (ts, [auction tuples]) steps; return the Hours that came back (None for skipped ones)."""
    return [tracker.step(ts, rows) for ts, rows in steps]


def fates(hour, item):
    return {k: round(v, 3) for k, v in hour.items[item].items() if v}


def test_a_listing_that_vanishes_while_short_ran_out():
    """SHORT means under 30 minutes left: gone an hour later is its expiry, not a sale (house 114: every one was)."""
    h = snaps(R.Tracker("commodities"), (T, [(1, ORE, 5, 100.0, "SHORT")]), (T + H, []))[1]
    assert fates(h, ORE) == {"q_expired": 5, "n_expired": 1}


def test_a_listing_that_vanishes_while_long_was_bought():
    """LONG means 2 h or more left, so gone within the hour is early: with nothing cheaper left behind, a sale."""
    h = snaps(R.Tracker("commodities"), (T, [(1, ORE, 5, 100.0, "LONG"), (2, ORE, 5, 120.0, "LONG")]),
              (T + H, [(2, ORE, 5, 120.0, "LONG")]))[1]
    assert fates(h, ORE) == {"q_sold": 5, "n_sold": 1}


def test_medium_is_settled_by_what_the_listing_showed_before():
    """MEDIUM (30 min - 2 h) can go either way, which is why counting every non-SHORT vanish as a sale overcounts
    (house 114: 68-77% of MEDIUM vanishes were expiries). Seen LONG an hour earlier, it had over an hour left: early.
    Seen MEDIUM an hour earlier too, it had under an hour left: it ran out. (The first is due at the newer snapshot at
    the earliest; Last-Modified isn't exact, so the SLACK minutes either side of it stay open.)"""
    tr = R.Tracker("commodities")
    hs = snaps(tr, (T, [(1, ORE, 1, 100.0, "LONG"), (2, ORE, 1, 100.0, "MEDIUM"), (9, ORE, 1, 100.0, "LONG")]),
               (T + H, [(1, ORE, 1, 100.0, "MEDIUM"), (2, ORE, 1, 100.0, "MEDIUM"), (9, ORE, 1, 100.0, "LONG")]),
               (T + 2 * H, [(9, ORE, 1, 100.0, "LONG")]))
    edge = R.SLACK / H                     # the part of its expiry window inside the slack
    assert fates(hs[2], ORE) == {"q_sold": round(1 - edge, 3), "n_sold": round(1 - edge, 3),
                                 "q_expired": round(1 + edge, 3), "n_expired": round(1 + edge, 3)}


def test_a_new_listing_gets_its_expiry_from_the_posting_durations():
    """A listing that wasn't there an hour ago was posted for 2, 8 or 24 h: a new MEDIUM one is a 2 h listing with
    1-2 h left, so if it's gone an hour later it didn't run out."""
    tr = R.Tracker("commodities")
    hs = snaps(tr, (T, []), (T + H, [(1, ORE, 1, 100.0, "MEDIUM"), (9, ORE, 1, 100.0, "LONG")]),
               (T + 2 * H, [(9, ORE, 1, 100.0, "LONG")]))
    assert (tr.listings[9].exp_lo, tr.listings[9].exp_hi) == (T + 8 * H, T + 9 * H)    # a new LONG one: 8 h, posted (T, T+H]
    f = fates(hs[2], ORE)                  # due in (T+2h, T+3h]: only the slack minutes count as maybe expired
    assert f["q_sold"] == pytest.approx(1 - R.SLACK / H, abs=1e-3) and f["q_sold"] > 0.8


def test_a_commodity_dearer_than_one_left_untouched_was_cancelled():
    """The commodity AH sells cheapest first: if the 100c listing sat there all hour, nobody bought the 150c one."""
    h = snaps(R.Tracker("commodities"), (T, [(1, ORE, 5, 100.0, "LONG"), (2, ORE, 5, 150.0, "LONG")]),
              (T + H, [(1, ORE, 5, 100.0, "LONG")]))[1]
    assert fates(h, ORE) == {"q_cancelled": 5, "n_cancelled": 1}


def test_a_stack_that_shrank_was_partly_bought():
    """Sellers can't take part of a stack back: what's missing from it was sold."""
    h = snaps(R.Tracker("commodities"), (T, [(1, ORE, 20, 100.0, "LONG")]), (T + H, [(1, ORE, 12, 100.0, "LONG")]))[1]
    assert fates(h, ORE) == {"q_sold": 8, "n_partial": 1}


def test_items_compare_only_with_the_same_variant():
    """Gear is bought one listing at a time and its variants (bonus lists: "of the Boar") aren't substitutes, so a
    cheaper listing of another variant doesn't make the dearer one a cancel; a cheaper one of the same variant does."""
    h = snaps(R.Tracker("items"), (T, [(1, SWORD, 1, 900.0, "LONG", "12725"), (2, SWORD, 1, 500.0, "LONG", "12730"),
                                       (3, SWORD, 1, 950.0, "LONG", "12730")]),
              (T + H, [(2, SWORD, 1, 500.0, "LONG", "12730")]))[1]
    assert fates(h, SWORD) == {"q_sold": 1, "n_sold": 1, "q_cancelled": 1, "n_cancelled": 1}
    h = snaps(R.Tracker("items", item_frontier=False), (T, [(1, SWORD, 1, 900.0, "LONG"), (2, SWORD, 1, 500.0, "LONG")]),
              (T + H, [(2, SWORD, 1, 500.0, "LONG")]))[1]
    assert fates(h, SWORD) == {"q_sold": 1, "n_sold": 1}


def test_hours_after_a_gap_are_not_counted():
    """After the PC was off the diff covers many hours: sales, expiries and cancels blur, so the transition is skipped
    (and the listings' expiry bounds restart from what the newer snapshot shows)."""
    tr = R.Tracker("commodities")
    hs = snaps(tr, (T, [(1, ORE, 5, 100.0, "LONG")]), (T + 5 * H, []), (T + 6 * H, []))
    assert hs[1] is None and hs[2] is not None and not hs[2].items


def rows(*per_hour):
    """(t0, t1, {item: counts}) transitions an hour apart, starting at T."""
    return [(T + i * H, T + (i + 1) * H, items) for i, items in enumerate(per_hour)]


def test_sold_per_day_is_per_watched_hour():
    """12 watched hours selling 2 an hour is 48 a day: the rate scales by the hours watched, not by the calendar."""
    est = R.sold_per_day(rows(*[{ORE: {"q_sold": 2, "n_sold": 1}}] * 12))
    e = est[ORE]
    assert e.sold_per_day == pytest.approx(48) and e.hours == pytest.approx(12) and e.blocks == 1


def test_a_block_with_too_few_watched_hours_gives_no_rate():
    """Two hours of a day say little about the day: under MIN_BLOCK_HOURS the block is left out."""
    assert R.sold_per_day(rows({ORE: {"q_sold": 5, "n_sold": 1}}, {ORE: {"q_sold": 5, "n_sold": 1}})) == {}


def _days(per_day: list[float], hours: int = 8):
    """Blocks of `hours` watched hours, one block per day (newest last), selling per_day[i] spread over its hours."""
    out = []
    for d, q in enumerate(per_day):
        for h in range(hours):
            t0 = T + d * 86400 + h * H
            out.append((t0, t0 + H, {ORE: {"q_sold": q / hours, "n_sold": q / hours}} if q else {}))
    return out


def test_one_buy_out_day_is_capped():
    """Someone buying out the market one day shouldn't set the rate: each block counts up to SPIKE_CAP x the median."""
    e = R.sold_per_day(_days([30, 30, 30, 3000]))[ORE]     # blocks watched 8 h: 90/day x3, then 9000/day
    assert e.method == "capped"
    assert e.sold_per_day == pytest.approx((90 * 3 + 270) / 4)


def test_an_item_selling_some_days_is_averaged_not_zeroed():
    """A median over days of an item that sells every other day is 0: it gets the pooled rate instead."""
    e = R.sold_per_day(_days([0, 6, 0, 0, 6]))[ORE]
    assert e.method == "pooled" and e.sold_per_day == pytest.approx(12 * 24 / 40)       # 12 sold in 40 watched hours


def test_confidence_grows_with_days_and_sales():
    """Few days or few sales is a guess; three days and 25+ sales is as good as it gets."""
    assert R.confidence(1, 1) < R.confidence(3, 4) < R.confidence(3, 25) == 1.0
    assert R.confidence(0, 0) == 0


def test_from_item_stats_skips_the_snapshot_after_a_gap(tmp_path):
    """What the database keeps today: gone_not_short_quantity per snapshot. A snapshot 5 h after the previous one
    counts everything gone in those 5 h, so it's left out."""
    con = connect(tmp_path / "db.sqlite")
    for sid, ts, gone in ((1, T, None), (2, T + H, 4), (3, T + 6 * H, 50), (4, T + 7 * H, 2)):
        con.execute("INSERT INTO ah_snapshots VALUES (?,114,'commodities',?,?,1,NULL,1)", (sid, ts, ts))
        con.execute("INSERT INTO ah_item_stats VALUES (?,?,1,1,1,1,1,1,?,?,?,0)", (sid, ORE, gone, gone, gone))
    tr = R.from_item_stats(con)
    assert [(t0 - T, t1 - T) for t0, t1, _ in tr] == [(0, H), (6 * H, 7 * H)]
    assert [items[ORE]["q_sold"] for _, _, items in tr] == [4, 2]


def test_replay_raw_reads_the_pipelines_dumps(tmp_path):
    """The raw hourly dumps (as bnet.snapshot_house saves them) replay through the classifier, both kinds merged into
    one transition per hour, so the hours count once."""
    def dump(kind, ts, auctions):
        (tmp_path / f"house114_{kind}_{ts}.json.gz").write_bytes(gzip.compress(json.dumps({"auctions": auctions}).encode()))
    dump("commodities", T, [{"id": 1, "item": {"id": ORE}, "quantity": 5, "unit_price": 100, "time_left": "LONG"}])
    dump("commodities", T + H, [])
    dump("items", T + 2, [{"id": 7, "item": {"id": SWORD, "bonus_lists": [12725]}, "buyout": 900, "quantity": 1, "time_left": "SHORT"}])
    dump("items", T + H + 2, [])
    tr = R.replay_raw(tmp_path)
    assert len(tr) == 1
    _, _, items = tr[0]
    assert items[ORE]["q_sold"] == 5 and items[SWORD]["q_expired"] == 1
