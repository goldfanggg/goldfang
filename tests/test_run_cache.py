"""The hourly export stops redoing the same work (2026-12-08): the current prices, the price trends and the house's
history kept in a run cache, the trends worked out for every item at once, the weekly report once a day, one Lua
string quoting and one read-only open. Every answer the same as before."""
import datetime as dt
import random
import sqlite3
import time

import pandas as pd
import pytest

from wowgold import analytics as A
from wowgold import opportunities as O
from wowgold import pricefeed as PF
from wowgold.db import connect, connect_ro

NOW = int(time.time()) // 3600 * 3600


def _snapshots(con, house, rows, kind="commodities"):
    """rows: {hours ago: {item: price}}; a snapshot each, newest last"""
    sid = con.execute("SELECT COALESCE(MAX(snapshot_id), 0) FROM ah_snapshots").fetchone()[0]
    for k in sorted(rows, reverse=True):
        sid += 1
        ts = NOW - k * 3600
        con.execute("INSERT INTO ah_snapshots VALUES (?,?,?,?,?,?,?,?)", (sid, house, kind, ts, ts, 3, None, 1))
        for item, p in rows[k].items():
            con.execute("INSERT INTO ah_item_stats VALUES (?,?,?,?,?,?,?,?,?,?,?,?)",
                        (sid, item, 2, 40, p, p, p, p, 0, 0, 0, 0))
    con.commit()


def _old_price_trends(con, days):
    """opportunities.price_trends as it was before 2026-12-08 (item by item), the reference"""
    rows = pd.read_sql_query(
        "SELECT s.item_id, sn.last_modified AS t, s.market_unit FROM ah_item_stats s JOIN ah_snapshots sn "
        "ON sn.snapshot_id = s.snapshot_id WHERE sn.house_id=? AND s.market_unit > 0 AND sn.last_modified >= "
        "(SELECT MAX(last_modified) FROM ah_snapshots WHERE house_id=?) - ?", con, params=(A.HOUSE_ID, A.HOUSE_ID, days * 86400))
    out = {}
    if rows.empty:
        return O.feed_trends(days)
    edge = O.TREND_EDGE_HOURS * 3600
    for iid, g in rows.groupby("item_id"):
        t0, t1 = g["t"].min(), g["t"].max()
        hours = (t1 - t0) / 3600
        if hours < O.TREND_MIN_HOURS or len(g) < 6:
            continue
        first = g.loc[g["t"] <= t0 + edge, "market_unit"].median()
        last = g.loc[g["t"] >= t1 - edge, "market_unit"].median()
        if first and first > 0:
            out[int(iid)] = (float(last / first - 1), float(hours))
    return out


@pytest.fixture
def market(tmp_path):
    rnd = random.Random(7)
    con = connect(tmp_path / "m.sqlite")
    rows = {}
    for k in range(8 * 24, -1, -1):
        if rnd.random() < 0.1:
            continue                                   # (missed hours: uneven edges, even and odd counts)
        r = {i: rnd.randint(50, 90000) for i in range(100, 160) if rnd.random() < 0.8}
        r[7] = 1000 + k                                # every hour: a steady fall
        if k < 20:
            r[8] = 500 + k                             # under TREND_MIN_HOURS of history
        if k % 30 == 0:
            r[9] = 300                                 # under 6 rows
        rows[k] = r
    _snapshots(con, 114, rows)
    _snapshots(con, 115, {k: {7: 5} for k in range(0, 60)})           # another house's: left out
    _snapshots(con, 114, {0: {100: 0}}, kind="items")                  # the newest snapshot has no market price
    return con


def test_price_trends_are_the_same_as_item_by_item(market):
    for days in (7, 2, 3, 5, 9):
        old = _old_price_trends(market, days)
        assert old and O.price_trends(market, days) == old
        with A.run_cache():
            assert O.price_trends(market, days) == old and O.price_trends(market, days) == old
    rows = pd.read_sql_query("SELECT s.item_id, sn.last_modified AS t, s.market_unit FROM ah_item_stats s JOIN "
                             "ah_snapshots sn USING(snapshot_id) WHERE sn.house_id=114 AND s.market_unit > 0", market)
    assert PF.trends(rows, 2) == _old_price_trends(market, 2)


def test_no_snapshots_in_the_window_is_the_feeds_and_none_qualifying_is_empty(tmp_path, monkeypatch):
    con = connect(tmp_path / "e.sqlite")
    monkeypatch.setattr(A, "FEED_HIST", {13444: {"chg7": 0.1, "hrs7": 100, "chg2": -0.2, "hrs2": 40}})
    assert O.price_trends(con) == _old_price_trends(con, 7) == {13444: (0.1, 100.0)}
    _snapshots(con, 114, {k: {7: 100} for k in range(3)})      # 3 hours: nothing qualifies, and not the feed's
    assert O.price_trends(con, 2) == _old_price_trends(con, 2) == {}


def _prices_db(tmp_path):
    con = connect(tmp_path / "p.sqlite")
    _snapshots(con, 114, {k: {2589: 100 + k, 2592: 400} for k in range(1, 30)})
    return con


def test_current_prices_are_worked_out_once_a_run_and_again_when_the_data_changes(tmp_path, monkeypatch):
    con = _prices_db(tmp_path)
    monkeypatch.setattr(A, "USE_TSM", False)
    built = []
    real = A._current_prices
    monkeypatch.setattr(A, "_current_prices", lambda c: built.append(1) or real(c))
    plain = A.current_prices(con)
    A.current_prices(con)
    assert len(built) == 2                       # (outside a run cache: every call reads)
    with A.run_cache():
        a = A.current_prices(con)
        a.loc[:, "price"] = -1                   # (a caller's changes stay its own)
        b = A.current_prices(con)
        assert len(built) == 3
        pd.testing.assert_frame_equal(b, plain)
        _snapshots(con, 114, {0: {2589: 5000}})  # a new snapshot: read again
        assert A.current_prices(con).set_index("item_id").at[2589, "api_market"] == 5000 and len(built) == 4
        monkeypatch.setattr(A, "HOUSE_ID", 115)  # another house (priced_for): its own
        assert A.current_prices(con).empty and len(built) == 5
        monkeypatch.setattr(A, "HOUSE_ID", 114)
        A.current_prices(con)
        assert len(built) == 5
        other = sqlite3.connect(tmp_path / "p.sqlite")   # another connection's commit: read again
        other.execute("UPDATE items SET name = 'x' WHERE item_id = 1")
        other.execute("INSERT INTO runs(started_at) VALUES (1)")
        other.commit()
        A.current_prices(con)
        assert len(built) == 6
    A.current_prices(con)
    assert len(built) == 7


def test_another_thread_reads_for_itself(tmp_path):
    import threading
    con = sqlite3.connect(tmp_path / "t.sqlite", check_same_thread=False)
    built = []
    with A.run_cache():
        A.cached("x", con, (), lambda: built.append(1))
        A.cached("x", con, (), lambda: built.append(1))
        t = threading.Thread(target=lambda: A.cached("x", con, (), lambda: built.append(1)))
        t.start()
        t.join()
    assert len(built) == 2


def test_a_cached_answer_sets_feed_used_as_the_call_that_worked_it_out(tmp_path, monkeypatch):
    con = connect(tmp_path / "f.sqlite")                     # no snapshots: the price feed's
    monkeypatch.setattr(A, "USE_TSM", False)
    monkeypatch.setattr(A, "FEED", {2589: [60, 58, 400, 12, 300.0, 61, 0.6]})
    monkeypatch.setattr(A, "FEED_AT", NOW)
    with A.run_cache():
        assert A.current_prices(con).set_index("item_id").at[2589, "price_source"] == "feed" and A.FEED_USED
        A.FEED_USED = False
        A.current_prices(con)
        assert A.FEED_USED
        monkeypatch.setattr(A, "FEED", {})                   # (a new feed object: worked out again)
        assert A.current_prices(con).empty and not A.FEED_USED


def test_the_history_and_its_trends_are_read_once_a_run(tmp_path, monkeypatch):
    con = _prices_db(tmp_path)
    reads = []
    real = A.snapshot_history
    monkeypatch.setattr(A, "snapshot_history", lambda c: reads.append(1) or real(c))
    plain_d, plain_t = A.daily_history(con), A.trends(con)
    with A.run_cache():
        for _ in range(3):
            pd.testing.assert_frame_equal(A.daily_history(con), plain_d)
            pd.testing.assert_frame_equal(A.trends(con), plain_t)
    assert len(reads) == 2 + 1


def test_the_weekly_report_is_written_once_a_day_in_the_pipeline(tmp_path, monkeypatch):
    from wowgold import report as R
    con = _prices_db(tmp_path)
    monkeypatch.setattr(R, "discover", lambda *a: type("P", (), {"addons": tmp_path})())
    built = []
    monkeypatch.setattr(R, "build", lambda *a: built.append(1) or "<html></html>")
    cfg = {"db_path": "p.sqlite", "install_dir": None, "account": None}
    out = R.write_weekly(tmp_path, cfg, con=con, once_a_day=True)
    assert out.is_file() and R.write_weekly(tmp_path, cfg, con=con, once_a_day=True) == out and len(built) == 1
    R.write_weekly(tmp_path, cfg, con=con)                    # (by hand: always)
    assert len(built) == 2
    old = time.time() - 86400 - 60
    import os
    os.utime(out, (old, old))                                 # written yesterday: again today
    R.write_weekly(tmp_path, cfg, con=con, once_a_day=True)
    assert len(built) == 3 and dt.date.fromtimestamp(out.stat().st_mtime) == dt.date.today()


# ---- Lua string quoting: one function (luapack.lua_str), the shipped files' bytes as they were

def _old_to_lua(v):
    return '"' + v.replace("\\", "\\\\").replace('"', '\\"').replace("\n", "\\n").replace("\r", "") + '"'


def _old_questdb(s):
    return '"' + str(s).replace("\\", "\\\\").replace('"', '\\"').replace("\n", " ").replace("\r", " ").replace("\0", "") + '"'


def _old_esc(s):
    return str(s).replace("\\", "\\\\").replace('"', '\\"').replace("\r", " ").replace("\n", " ")


SAMPLES = ["", "plain", 'say "hi"', "back\\slash", "two\nlines", "crlf\r\nend", "tab\there", "Zul'Farrak ]] [[",
           "Ragefire Chasm\\n", "Café Señor Ünter", "日本語", "x\\\"y", "end\\"]


def _random_strings(n=500):
    rnd = random.Random(3)
    pool = list('ab "\\\n\r\t]=[é日') + ["\\n", '\\"']
    return ["".join(rnd.choice(pool) for _ in range(rnd.randint(0, 12))) for _ in range(n)]


def test_the_shipped_and_data_files_quote_as_they_did():
    from wowgold import addon as AD
    from wowgold import luapack as LP
    from wowgold import questdb as QD
    for s in SAMPLES + _random_strings():
        assert AD.to_lua(s) == _old_to_lua(s)
        assert QD._lua_str(s) == _old_questdb(s) and QD._lua_str(s + "\0") == _old_questdb(s + "\0")
        assert LP._esc(s) == _old_esc(s)


def test_a_quoted_string_comes_back_as_it_went_in():
    lupa = pytest.importorskip("lupa")
    from wowgold.luapack import lua_str
    L = lupa.LuaRuntime(encoding=None)
    for s in SAMPLES + _random_strings() + ["nul\0" + "1 then", "\0\0", "z\x01\x7f"]:
        assert L.execute("return " + lua_str(s)) == s.encode("utf-8"), s
        assert L.execute("return " + lua_str(s, oneline=True)) == s.replace("\r", " ").replace("\n", " ").encode("utf-8")


def test_read_only_opening_reads_and_never_writes(tmp_path):
    p = tmp_path / "Games #2 50% off" / "r.sqlite"
    p.parent.mkdir()
    w = sqlite3.connect(p)
    w.execute("CREATE TABLE t (x)")
    w.execute("INSERT INTO t VALUES (1)")
    w.commit()
    w.close()
    for con in (connect_ro(p), connect_ro(p, timeout=1, immutable=True)):
        assert con.execute("SELECT x FROM t").fetchall() == [(1,)]
        with pytest.raises(sqlite3.OperationalError):
            con.execute("INSERT INTO t VALUES (2)")
        con.close()
