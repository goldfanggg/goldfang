"""Windowless launcher for the scheduled task (run with pythonw.exe).

Runs `wowgold.pipeline` once and appends its output to work/pipeline.log (trimmed to ~2 MB).
"""
import contextlib
import datetime as dt
import os
import sys
import traceback
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
LOG = ROOT / "work" / "pipeline.log"


def main() -> int:
    os.chdir(ROOT)
    sys.path.insert(0, str(ROOT))
    LOG.parent.mkdir(parents=True, exist_ok=True)
    if LOG.exists() and LOG.stat().st_size > 2_000_000:
        LOG.write_text(LOG.read_text(encoding="utf-8", errors="replace")[-1_000_000:], encoding="utf-8")
    with open(LOG, "a", encoding="utf-8") as fh, contextlib.redirect_stdout(fh), contextlib.redirect_stderr(fh):
        print(f"\n===== {dt.datetime.now():%Y-%m-%d %H:%M:%S} =====", flush=True)
        try:
            from wowgold import pipeline
            return pipeline.main([])
        except SystemExit as e:
            print(f"exit: {e}", flush=True)
            return int(e.code) if isinstance(e.code, int) else 1
        except Exception:
            traceback.print_exc()
            return 1


if __name__ == "__main__":
    sys.exit(main())
