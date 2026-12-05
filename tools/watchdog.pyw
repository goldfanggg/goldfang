"""Windowless launcher for the "WoWGold watchdog" scheduled task (pythonw.exe): checks the pipeline is running and
shows a Windows notification when it isn't (wowgold/watchdog.py). Output goes to work/watchdog.log."""
import contextlib
import datetime as dt
import os
import sys
import traceback
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
LOG = ROOT / "work" / "watchdog.log"

if __name__ == "__main__":
    os.chdir(ROOT)
    sys.path.insert(0, str(ROOT))
    LOG.parent.mkdir(parents=True, exist_ok=True)
    if LOG.exists() and LOG.stat().st_size > 200_000:
        LOG.write_text(LOG.read_text(encoding="utf-8", errors="replace")[-100_000:], encoding="utf-8")
    with open(LOG, "a", encoding="utf-8") as fh, contextlib.redirect_stdout(fh), contextlib.redirect_stderr(fh):
        try:
            from wowgold import watchdog
            said = watchdog.main(ROOT)
            print(f"{dt.datetime.now():%Y-%m-%d %H:%M} ok" + "".join(f"; told: {p['title']}" for p in said), flush=True)
        except Exception:
            print(f"{dt.datetime.now():%Y-%m-%d %H:%M} error", flush=True)
            traceback.print_exc()
