"""Daily backups of the SQLite database (the only copy of the price history and your session data).

Once a day the pipeline copies data/wowgold.sqlite with SQLite's online backup API (safe while the
pipeline or dashboard has it open), checks the copy (PRAGMA quick_check), gzips it into
data/backups/wowgold-YYYY-MM-DD.sqlite.gz and keeps the newest `keep_backups` (default 7).

Restore (with the pipeline task stopped):
    python -m wowgold.backup restore data/backups/wowgold-2026-11-14.sqlite.gz
The current database is first moved aside to data/wowgold.sqlite.before-restore.
"""
from __future__ import annotations

import datetime as dt
import gzip
import shutil
import sqlite3
import sys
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


def restore(gz: Path, db: Path) -> Path:
    """Replace db with the backup gz; the current db is kept as <db>.before-restore."""
    if not gz.exists():
        raise FileNotFoundError(gz)
    part = db.with_name(db.name + ".restoring")
    with gzip.open(gz, "rb") as g, open(part, "wb") as f:
        shutil.copyfileobj(g, f, 1 << 20)
    con = sqlite3.connect(part)
    check = con.execute("PRAGMA quick_check").fetchone()[0]
    con.close()
    if check != "ok":
        part.unlink()
        raise RuntimeError(f"backup failed quick_check: {check}")
    if db.exists():
        db.replace(db.with_name(db.name + ".before-restore"))
    part.replace(db)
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
