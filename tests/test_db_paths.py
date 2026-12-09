"""Databases opened read-only by URI from folders with a space, # or % in their names (the 2026-12-08 review: an
f"file:{path}" URI cut the path at a #; Path.as_uri() encodes them)."""
import sqlite3
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent


@pytest.fixture
def odd_db(tmp_path):
    d = tmp_path / "Games #2 50% off"
    d.mkdir()
    p = d / "wowgold.db"
    con = sqlite3.connect(p)
    con.execute("CREATE TABLE runs (run_id INTEGER PRIMARY KEY, started_at INTEGER, status TEXT, notes TEXT)")
    con.commit()
    con.close()
    return p


def test_backup_check_reads_the_file_itself(odd_db):
    # (a cut URI opened no file at all and called it intact: a broken copy must fail)
    sys.path.insert(0, str(ROOT / "tools"))
    import pull_backups
    assert pull_backups.intact(odd_db)
    odd_db.write_bytes(b"SQLite format 3" + bytes(1) + bytes([255]) * 4000)
    assert not pull_backups.intact(odd_db)


def test_privacy_check_reads_its_names(odd_db):
    from collections import defaultdict
    from wowgold import publiccheck
    con = sqlite3.connect(odd_db)
    con.execute("CREATE TABLE character_xp (character TEXT)")
    con.execute("INSERT INTO character_xp VALUES ('Testchar - Realm')")
    con.commit()
    con.close()
    found = defaultdict(set)
    publiccheck._db_values(odd_db, found)
    assert "Testchar" in found["character"]
