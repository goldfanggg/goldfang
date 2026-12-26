"""Each house's price history in the feed (2026-11-28, the owner: "Sure"): a house priced from the feed alone had no
trends, dips, rises, low and high or pre-raid price ("noHistory": every raid verdict "watch"). The producer works them
out from its hourly pulls, the same way the companion does from its own, and the companion uses them where it has
no snapshots of the house."""
import datetime as dt
import time

import pandas as pd

from wowgold import analytics as A
from wowgold import opportunities as O
from wowgold import pricefeed as PF
from wowgold import raidprep as RP
from wowgold.db import connect

NOW = int(time.time()) // 3600 * 3600


def _hourly(con, house, prices, hours=7 * 24):
    """hourly snapshots of each item ({item: fn(hours ago) -> price}) over `hours`, newest at NOW"""
    sid = con.execute("SELECT COALESCE(MAX(snapshot_id), 0) FROM ah_snapshots").fetchone()[0]
    for k in range(hours, -1, -1):
        sid += 1
        ts = NOW - k * 3600
        con.execute("INSERT INTO ah_snapshots VALUES (?,?,?,?,?,?,?,?)", (sid, house, "commodities", ts, ts, 3, None, 1))
        for item, fn in prices.items():
            p = int(fn(k))
            con.execute("INSERT INTO ah_item_stats VALUES (?,?,?,?,?,?,?,?,?,?,?,?)",
                        (sid, item, 2, 40, p, p, p, p, 0, 0, 0, 0))
    con.commit()


PRICES = {13444: lambda k: 10000 - k * 20,               # rising over the week
          13457: lambda k: 3000 + k * 15,                # falling (a slide)
          2589: lambda k: 50 + (k % 24) // 6}            # flat, wobbling within the day


def test_the_feeds_trends_are_the_companions_own(tmp_path, monkeypatch):
    con = connect(tmp_path / "feed.sqlite")
    _hourly(con, 114, PRICES)
    monkeypatch.setattr(A, "HOUSE_ID", 114)
    rows = pd.read_sql_query("SELECT s.item_id, sn.last_modified AS t, s.market_unit FROM ah_item_stats s JOIN "
                             "ah_snapshots sn USING(snapshot_id) WHERE sn.house_id=114", con)
    for days in (7, 2, 3):
        mine, feed = O.price_trends(con, days), PF.trends(rows, days)
        assert set(mine) == set(feed) == set(PRICES)
        for i in mine:
            assert abs(mine[i][0] - feed[i][0]) < 1e-9 and abs(mine[i][1] - feed[i][1]) < 1e-9


def test_the_feed_carries_each_houses_history_and_the_companion_reads_it(tmp_path, monkeypatch):
    # (raids not open yet, whatever today is: the pre-raid price is then the last week's median. From 2026-12-15 the
    # test's week fell after the real Dec 9 and its "base" was an hour's price)
    monkeypatch.setattr(A, "RAID_UNLOCK", dt.datetime.fromtimestamp(NOW, dt.timezone.utc).date() + dt.timedelta(days=30))
    con = connect(tmp_path / "feed.sqlite")
    _hourly(con, 114, PRICES)
    # the daily medians: the last two days each run; days before then as they were recorded
    for back in range(6, -1, -1):
        assert PF.record_daily(con, 114, NOW - back * 86400) > 0
    feed = PF.build(con, [{"id": 114, "name": "Horde"}], "us", now=NOW)
    assert feed["histFields"] == list(PF.HIST_FIELDS)
    h = PF.hist_for(feed, 114)
    assert set(h) == set(PRICES) and PF.hist_for(feed, 999) == {} and PF.hist_for({"houses": {}}, 114) == {}
    up, down, flat = h[13444], h[13457], h[2589]
    assert up["chg7"] > 0.1 and down["chg7"] < -0.2 and abs(flat["chg7"]) < 0.05
    assert up["hrs7"] == 168 and up["lo7"] == 10000 - 168 * 20 and up["hi7"] == 10000
    assert 10000 - 168 * 20 < up["base"] < 10000                       # (the week's median, before raids open)
    # an older feed (no histFields) or a house without hist: nothing, not a misread
    assert PF.hist_for({"houses": {"114": {"items": {}, "hist": {"1": [0.1]}}}}, 114) == {1: {}}

    # the companion, with no snapshots of house 113, prices it from the feed's history
    mine = connect(tmp_path / "mine.sqlite")
    monkeypatch.setattr(A, "HOUSE_ID", 113)
    monkeypatch.setattr(A, "FEED_HIST", {})
    assert O.price_trends(mine) == {} and RP._history(mine).empty and RP.baseline(mine, [13444]) == {}
    monkeypatch.setattr(A, "FEED_HIST", h)
    t = O.price_trends(mine)
    assert t[13444] == (up["chg7"], 168.0) and O.price_trends(mine, days=O.DIP_DAYS)[13444][0] == up["chg2"]
    assert 13457 in O.price_trends(mine, days=RP.SLIDE_RECENT_DAYS) and O.price_trends(mine, days=5) == {}
    assert RP.slide(t[13457], O.price_trends(mine, days=RP.SLIDE_RECENT_DAYS)[13457]) is not None
    assert RP._history(mine).loc[13444, "low"] == up["lo7"]
    assert RP.baseline(mine, [13444, 2589, 1]) == {13444: up["base"], 2589: flat["base"]}
    # a house with snapshots of your own goes by them, not the feed
    _hourly(mine, 113, {13444: lambda k: 500})
    assert abs(O.price_trends(mine)[13444][0]) < 1e-9 and RP.baseline(mine, [13444]) == {13444: 500}


def test_the_pre_raid_price_holds_once_raids_open_and_the_daily_medians_go_after_29_days(tmp_path, monkeypatch):
    con = connect(tmp_path / "feed.sqlite")
    PF._ensure_daily(con)
    unlock = dt.date(2026, 12, 9)
    monkeypatch.setattr(A, "RAID_UNLOCK", unlock)
    days = [(unlock + dt.timedelta(days=d)).isoformat() for d in range(-10, 8)]
    # 100 a day before raids open, 300 from then on
    con.executemany("INSERT INTO feed_daily VALUES (114, 13444, ?, ?)",
                    [(d, 100 if d < unlock.isoformat() else 300) for d in days])
    con.execute("INSERT INTO feed_daily VALUES (114, 13444, '2026-10-01', 999)")
    con.commit()
    after = int(dt.datetime.combine(unlock + dt.timedelta(days=7), dt.time(12), dt.timezone.utc).timestamp())
    before = int(dt.datetime.combine(unlock - dt.timedelta(days=1), dt.time(12), dt.timezone.utc).timestamp())
    base = lambda now: (PF.house_hist(con, 114, now).get(13444) or [None] * 9)[8]
    assert base(after) == 100 and base(before) == 100
    PF.record_daily(con, 114, after)
    assert con.execute("SELECT COUNT(*) FROM feed_daily WHERE day='2026-10-01'").fetchone()[0] == 0


def test_a_day_past_the_last_two_keeps_the_price_it_was_given(tmp_path):
    """older snapshots are thinned out, so a day worked out again from what's left would read wrong"""
    con = connect(tmp_path / "feed.sqlite")
    _hourly(con, 114, {2589: lambda k: 50})
    day = lambda back: time.strftime("%Y-%m-%d", time.gmtime(NOW - back * 86400))   # noqa: E731
    PF._ensure_daily(con)
    con.executemany("INSERT INTO feed_daily VALUES (114, 2589, ?, 77)", [(day(b),) for b in (0, 1, 2, 5)])
    PF.record_daily(con, 114, NOW)
    got = dict(con.execute("SELECT day, med FROM feed_daily WHERE item_id=2589"))
    assert got == {day(0): 50, day(1): 50, day(2): 77, day(5): 77}


def test_the_hours_an_auction_house_sells_most_go_out_as_thousandths(tmp_path, monkeypatch):
    con = connect(tmp_path / "feed.sqlite")
    _hourly(con, 114, {2589: lambda k: 50})
    monkeypatch.setattr(A, "sales_hours", lambda c, house=None, **kw: [0.5, 0.0415] + [0.02] * 22)
    h = PF.build(con, [{"id": 114, "name": "Horde"}], "us", now=NOW)["houses"]["114"]["hours"]
    assert len(h) == 24 and h[0] == 500 and h[1] in (41, 42) and h[2] == 20
