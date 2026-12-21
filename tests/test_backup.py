import datetime as dt
import gzip
import sqlite3

from wowgold import backup


def _db(path, n):
    con = sqlite3.connect(path)
    con.execute("CREATE TABLE IF NOT EXISTS t(x)")
    con.executemany("INSERT INTO t VALUES (?)", [(i,) for i in range(n)])
    con.commit()
    con.close()


def test_daily_backup_once_a_day_keeps_the_newest_and_restores(tmp_path):
    db, dest = tmp_path / "wowgold.sqlite", tmp_path / "backups"
    _db(db, 3)
    day = dt.date(2026, 11, 1)
    for i in range(9):
        assert "removed" in backup.daily(db, dest, keep=7, today=day + dt.timedelta(days=i)) or i < 7
    names = [p.name for p in backup.backups(dest)]
    assert names == [f"wowgold-2026-11-{d:02d}.sqlite.gz" for d in range(3, 10)]
    # a second run the same day does nothing; no temp files left behind
    assert "exists" in backup.daily(db, dest, keep=7, today=day + dt.timedelta(days=8))
    assert sorted(p.name for p in dest.iterdir()) == names
    # a lower keep (2026-12-19, the disk cap: 7 to 3) takes effect the same day, not after the next day's backup
    assert "removed 4 old" in backup.daily(db, dest, keep=3, today=day + dt.timedelta(days=8))
    names = names[-3:]
    # the backup is a real, readable database
    raw = gzip.decompress((dest / names[-1]).read_bytes())
    assert raw.startswith(b"SQLite format 3")
    # restore: newer rows go, the old database is kept aside
    _db(db, 5)
    backup.restore(dest / names[-1], db)
    con = sqlite3.connect(db)
    assert con.execute("SELECT count(*) FROM t").fetchone()[0] == 3
    con.close()
    assert (tmp_path / "wowgold.sqlite.before-restore").exists()


def test_no_database_no_backup(tmp_path):
    assert backup.daily(tmp_path / "missing.sqlite", tmp_path / "b") == "backup: no database yet"
    assert not (tmp_path / "b").exists()
