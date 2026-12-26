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


def test_a_restore_leaves_nothing_of_the_old_database_behind(tmp_path):
    # 2026-12-22, a review: its -wal stayed, and SQLite replayed the damaged rows into the restored copy
    db, dest = tmp_path / "wowgold.sqlite", tmp_path / "backups"
    con = sqlite3.connect(db)
    con.execute("PRAGMA journal_mode=wal")
    con.execute("CREATE TABLE t(x)")
    con.execute("INSERT INTO t VALUES ('good')")
    con.commit()
    backup.daily(db, dest)
    con.execute("PRAGMA wal_checkpoint(TRUNCATE)")
    con.executemany("INSERT INTO t VALUES (?)", [("bad",)] * 500)
    con.commit()
    left = (tmp_path / "wowgold.sqlite-wal").read_bytes()
    con.close()
    (tmp_path / "wowgold.sqlite-wal").write_bytes(left)     # (as the PC going off mid-write leaves it)
    backup.restore(backup.backups(dest)[-1], db)
    con = sqlite3.connect(db)
    assert con.execute("SELECT x FROM t").fetchall() == [("good",)]
    con.close()


def test_the_restore_command_puts_the_named_backup_back_and_nothing_else_does(tmp_path, monkeypatch, capsys):
    from wowgold import paths, pipeline
    monkeypatch.setattr(paths, "project_root", lambda: tmp_path)
    monkeypatch.setattr(pipeline, "load_config", lambda root: {"db_path": "data/wowgold.sqlite"})
    db, dest = tmp_path / "data" / "wowgold.sqlite", tmp_path / "data" / "backups"
    db.parent.mkdir()
    _db(db, 3)

    def rows():
        con = sqlite3.connect(db)
        n = con.execute("SELECT count(*) FROM t").fetchone()[0]
        con.close()
        return n
    assert backup.main(["now"]) == 0
    (made,) = backup.backups(dest)
    _db(db, 2)
    for argv in ([], ["restore"], ["restore", str(made), "x"], ["now", str(made)]):
        assert backup.main(argv) == 0 and rows() == 5, argv
    assert "usage: " in capsys.readouterr().out
    assert backup.main(["restore", str(made)]) == 0 and rows() == 3
    assert "restored" in capsys.readouterr().out
