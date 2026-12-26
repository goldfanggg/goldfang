"""Daily backups of the SQLite database (the only copy of the price history and your session data).

Once a day the pipeline copies data/wowgold.sqlite with SQLite's online backup API (safe while the
pipeline or dashboard has it open), checks the copy (PRAGMA quick_check), gzips it into
data/backups/wowgold-YYYY-MM-DD.sqlite.gz and keeps the newest `keep_backups` (default 7).

Restore (with the pipeline task stopped):
    python -m wowgold.backup restore data/backups/wowgold-2026-11-14.sqlite.gz
The current database is first moved aside to data/wowgold.sqlite.before-restore. The companion does this by itself when
the database turns out damaged (recover).
"""
from __future__ import annotations

import datetime as dt
import gc
import gzip
import shutil
import sqlite3
import sys
import zlib
from pathlib import Path

PREFIX, SUFFIX = "wowgold-", ".sqlite.gz"


def backups(dest: Path) -> list[Path]:
    """Backups in dest, oldest first."""
    return sorted(dest.glob(f"{PREFIX}*{SUFFIX}")) if dest.is_dir() else []


def prune(dest: Path, keep: int) -> int:
    """the newest `keep` backups kept, the rest removed; how many went"""
    old = backups(dest)[:-keep] if keep > 0 else []
    for p in old:
        p.unlink()
    return len(old)


def daily(db: Path, dest: Path, keep: int = 7, today: dt.date | None = None) -> str:
    """Back up db once per day. Returns a short log line."""
    today = today or dt.date.today()
    out = dest / f"{PREFIX}{today.isoformat()}{SUFFIX}"
    if out.exists():
        n = prune(dest, keep)   # (a lower keep takes effect the same day: 2026-12-19, the disk cap)
        return f"backup: today's exists ({out.name}){f', removed {n} old' if n else ''}"
    if not db.exists():
        return "backup: no database yet"
    dest.mkdir(parents=True, exist_ok=True)
    tmp = dest / (out.name + ".tmp")
    raw = dest / (out.stem + ".part")   # the uncompressed copy, removed after gzip
    try:
        src = sqlite3.connect(db)
        dst = sqlite3.connect(raw)
        with dst:
            src.backup(dst)
        src.close()
        check = dst.execute("PRAGMA quick_check").fetchone()[0]
        dst.close()
        if check != "ok":
            raise RuntimeError(f"copy failed quick_check: {check}")
        with open(raw, "rb") as f, gzip.open(tmp, "wb", compresslevel=6) as g:
            shutil.copyfileobj(f, g, 1 << 20)
        tmp.replace(out)
    finally:
        for p in (raw, tmp):
            if p.exists():
                p.unlink()
    n = prune(dest, keep)
    mb = out.stat().st_size / 1e6
    return f"backup: {out.name} ({mb:.0f} MB){f', removed {n} old' if n else ''}"


def _aside(db: Path) -> list[tuple[Path, Path]]:
    """db and its -wal and -shm moved to <db>.before-restore: all or none. Its -wal left behind was replayed into the
    restored copy, damage and all (2026-12-22, a review)"""
    done = []
    try:
        for end in ("-wal", "-shm", ""):
            p, to = db.with_name(db.name + end), db.with_name(db.name + ".before-restore" + end)
            to.unlink(missing_ok=True)
            if p.exists():
                p.replace(to)
                done.append((p, to))
    except OSError:   # (in use)
        for p, to in reversed(done):
            to.replace(p)
        raise
    return done


def damaged(db: Path) -> bool:
    """SQLite itself says db is damaged (not: in use, missing or on a full drive)"""
    if not db.exists():
        return False
    con = None
    try:
        con = sqlite3.connect(f"{db.resolve().as_uri()}?mode=ro", uri=True)
        return con.execute("PRAGMA quick_check(1)").fetchone()[0] != "ok"
    except sqlite3.OperationalError:
        return False
    except sqlite3.DatabaseError:
        return True
    finally:
        if con is not None:
            con.close()


def recover(db: Path, dest: Path) -> Path | None:
    """a damaged db replaced with the newest backup that's sound; the backup used, or None (not damaged, or none).
    A backup that's bad itself is passed over; anything else (a full drive, a file in use) is raised, not an older
    backup taken for it (2026-12-22, a review)"""
    if not damaged(db):
        return None
    gc.collect()   # (a connection the failed run dropped is closed now: Windows won't move a file that's open)
    for gz in reversed(backups(dest)):
        try:
            restore(gz, db)
            return gz
        except (gzip.BadGzipFile, EOFError, zlib.error, BadBackup):   # (that one's no good: the one before it)
            continue
    return None


class BadBackup(RuntimeError):
    """a backup that unpacks to something SQLite calls damaged"""


def restore(gz: Path, db: Path) -> Path:
    """Replace db with the backup gz; the current db is kept as <db>.before-restore."""
    if not gz.exists():
        raise FileNotFoundError(gz)
    part = db.with_name(db.name + ".restoring")
    try:
        with gzip.open(gz, "rb") as g, open(part, "wb") as f:
            shutil.copyfileobj(g, f, 1 << 20)
        con = sqlite3.connect(part)
        try:
            check = con.execute("PRAGMA quick_check").fetchone()[0]
        except sqlite3.OperationalError:
            raise
        except sqlite3.DatabaseError as e:
            check = str(e)
        finally:
            con.close()
        if check != "ok":
            raise BadBackup(f"backup failed quick_check: {check}")
        moved = _aside(db)
        try:
            part.replace(db)
        except OSError:   # (the old one back in its place: no database at all would start an empty one)
            for p, to in reversed(moved):
                to.replace(p)
            raise
    finally:
        part.unlink(missing_ok=True)
    return db


def main(argv=None) -> int:
    from .pipeline import load_config
    from .paths import project_root
    argv = sys.argv[1:] if argv is None else argv
    root = project_root()
    cfg = load_config(root)
    db = root / cfg["db_path"]
    dest = root / cfg.get("backup_dir", "data/backups")
    if argv[:1] == ["restore"] and len(argv) == 2:
        print(f"restored {restore(Path(argv[1]), db)}")
    elif argv[:1] == ["now"]:
        print(daily(db, dest, int(cfg.get("keep_backups", 7))))
    else:
        for p in backups(dest):
            print(f"{p.name}  {p.stat().st_size / 1e6:.0f} MB")
        print("usage: python -m wowgold.backup [now | restore <file>]")
    return 0


if __name__ == "__main__":
    sys.exit(main())
