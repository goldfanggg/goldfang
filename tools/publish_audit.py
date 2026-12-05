"""Before the repository goes public (release plan section 8): what in the tracked files and the commit history is
personal. Prints each finding by kind and file; changes nothing.

    python tools/publish_audit.py
"""
from __future__ import annotations

import collections
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
ALLOWED = {"Vzi"}            # the published author name


def patterns() -> dict[str, re.Pattern]:
    sys.path.insert(0, str(ROOT))
    names = set()
    try:
        import sqlite3
        con = sqlite3.connect(ROOT / "data" / "wowgold.sqlite")
        for sql in ("SELECT DISTINCT character FROM addon_sessions", "SELECT DISTINCT character FROM character_played"):
            names |= {c for (c,) in con.execute(sql) if c}
    except Exception:  # noqa: BLE001
        pass
    full = sorted(names, key=len, reverse=True)
    import getpass
    user = getpass.getuser()
    out = {"character (full name)": re.compile("|".join(re.escape(n) for n in full)) if full else None,
           "character (first name)": re.compile(r"\b(" + "|".join(re.escape(n.split()[0]) for n in full
                                                               if n.split()[0] not in ALLOWED and len(n.split()[0]) >= 3
                                                               and n.split()[0] != "Bank") + r")\b") if full else None,
           "account id": re.compile(r"\b\d{6,9}#\d\b"),
           "Windows user folder": re.compile(r"[Cc]:[\\/]+Users[\\/]+" + re.escape(user), re.I),
           "Windows user name": re.compile(r"\b" + re.escape(user) + r"\b", re.I),
           "email": re.compile(r"[\w.+-]+@[\w-]+\.[\w.]+")}
    return {k: v for k, v in out.items() if v is not None}


def main() -> int:
    pats = patterns()
    files = subprocess.run(["git", "ls-files"], cwd=ROOT, capture_output=True, text=True).stdout.split()
    hits = collections.defaultdict(lambda: collections.Counter())
    for f in files:
        p = ROOT / f
        if not p.is_file() or p.stat().st_size > 5_000_000:
            continue
        text = p.read_text(encoding="utf-8", errors="replace")
        for kind, rx in pats.items():
            n = len(rx.findall(text))
            if n:
                hits[kind][f] += n
    log = subprocess.run(["git", "log", "--format=%an <%ae>%n%s%n%b"], cwd=ROOT, capture_output=True, text=True).stdout
    for kind, rx in pats.items():
        n = len(rx.findall(log))
        if n:
            hits[kind]["(commit history)"] += n
    if not hits:
        print("Nothing personal found in tracked files or history.")
        return 0
    for kind, files_ in hits.items():
        print(f"{kind}: {sum(files_.values())} in {len(files_)} files")
        for f, n in files_.most_common(12):
            print(f"   {n:4d}  {f}")
    return 1


if __name__ == "__main__":
    sys.exit(main())
