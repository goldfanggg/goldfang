"""Battle.net Developer API Terms: "a maximum 30-day TTL ... for all Data obtained through our APIs" (2026-11-15)."""
import os
import time

from wowgold import bnet
from wowgold import db as D
from wowgold import pipeline

DAY = 86400


def test_api_data_over_30_days_is_deleted(tmp_path):
    con = D.connect(tmp_path / "t.sqlite")
    now = int(time.time())
    for sid, age in ((1, 31), (2, 29)):
        t = now - age * DAY
        con.execute("INSERT INTO ah_snapshots VALUES (?,114,'items',?,?,1,NULL,NULL)", (sid, t, t))
        con.execute("INSERT INTO ah_item_stats (snapshot_id, item_id, n_auctions, quantity, market_unit) VALUES (?,7,1,1,100)", (sid,))
    con.executemany("INSERT INTO items (item_id, name, status, fetched_at) VALUES (?,?,?,?)",
                    [(1, "old", 200, now - 31 * DAY), (2, "fresh", 200, now - DAY), (3, "Questie name", 404, now - 40 * DAY)])
    assert bnet.prune_api_data(con, now, ttl_days=30) == {"snapshots": 1, "stats": 1, "items": 1, "listings": 0}
    assert [r[0] for r in con.execute("SELECT snapshot_id FROM ah_snapshots")] == [2]
    assert sorted(r[0] for r in con.execute("SELECT item_id FROM items")) == [2, 3]   # a 404 holds no API data


def test_items_are_refetched_before_they_expire(tmp_path, monkeypatch):
    con = D.connect(tmp_path / "t.sqlite")
    now = int(time.time())
    con.execute("INSERT INTO ah_snapshots VALUES (1,114,'items',?,?,1,NULL,NULL)", (now, now))
    con.executemany("INSERT INTO ah_item_stats (snapshot_id, item_id, n_auctions, quantity) VALUES (1,?,1,1)", [(i,) for i in (1, 2, 3)])
    con.executemany("INSERT INTO items (item_id, name, status, fetched_at) VALUES (?,?,200,?)",
                    [(1, "a", now - 21 * DAY), (2, "b", now - DAY)])
    asked = []
    monkeypatch.setattr(bnet, "_fetch_item", lambda client, i, ns: (asked.append(i), (i, 404, None))[1])
    bnet.update_items(con, client=None, max_new=10)
    assert sorted(asked) == [1, 3]          # 3 is new, 1 is 21 days old; 2 is fresh


def test_weekly_reports_over_30_days_are_removed(tmp_path):
    old, new = tmp_path / "weekly-2026-W40.html", tmp_path / "weekly-2026-W46.html"
    for p in (old, new):
        p.write_text("x")
    os.utime(old, (time.time() - 31 * DAY,) * 2)
    assert pipeline.prune_reports(tmp_path, 30) == 1 and new.exists() and not old.exists()


def test_backups_never_hold_api_data_past_30_days():
    from wowgold import pipeline
    assert bnet.DB_TTL_DAYS + pipeline.DEFAULTS["keep_backups"] <= bnet.API_TTL_DAYS
