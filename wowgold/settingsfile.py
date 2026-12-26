"""wowgold.toml read and written so it can't be lost (2026-12-22, the product review: a full disk or a power cut while it
was being written left it empty, and one bad line made it unreadable; the next save then wrote a file with nothing but the
changed setting in it: the game folder, the sharing and update choices all back to their defaults)."""
from __future__ import annotations

import os
import re
import shutil
import threading
import time
import tomllib
from pathlib import Path

NAME = "wowgold.toml"
_lock = threading.Lock()


def parse(text: str) -> tuple[dict, list[str]]:
    """the settings in it, and the lines that couldn't be read (skipped: the rest still counts)"""
    try:
        return tomllib.loads(text), []
    except ValueError:
        pass
    out, table, bad = {}, None, []
    for line in text.splitlines():
        if not line.strip() or line.lstrip().startswith("#"):
            continue
        head = re.fullmatch(r"\s*\[([\w.-]+)\]\s*(#.*)?", line)
        if head:
            table = out
            for k in head[1].split("."):
                table = table.setdefault(k, {})
                if not isinstance(table, dict):   # (a name used for a setting already)
                    table = {}
            continue
        try:
            got = tomllib.loads(line)
        except ValueError:
            # (a Windows path typed in by hand, its backslashes not doubled: what it plainly says)
            m = re.fullmatch(r'\s*([\w-]+)\s*=\s*"([^"]*)"\s*(#.*)?', line)
            if not m:
                bad.append(line.strip())
                continue
            got = {m[1]: m[2]}
        (out if table is None else table).update(got)
    return out, bad


def read(root: Path) -> dict:
    """the settings, or {}: from the copy kept beside the file when the file is empty (or full of nothing)"""
    if not (root / NAME).exists():
        return {}   # (no settings yet: an old copy isn't them)
    for name in (NAME, NAME + ".bak"):
        text = ""
        # (another program, a virus scanner say, can hold it a moment. The copy is one save older, so the file itself is
        # waited for longer: up to ~2 seconds)
        for wait in (0.05, 0.2, 0.5, 1.2, 0) if name == NAME else (0.05, 0.2, 0):
            try:
                text = (root / name).read_text(encoding="utf-8-sig", errors="replace").replace("\0", "")
                break
            except FileNotFoundError:
                break
            except OSError:
                time.sleep(wait)
        if text.strip():
            return parse(text)[0]
    return {}


def write(root: Path, text: str) -> Path:
    """written beside the file and swapped in: there's always a whole one. The one before is kept as .bak, and one with
    lines that couldn't be read as .broken"""
    p = root / NAME
    tmp = root / (NAME + ".tmp")
    with _lock:
        with open(tmp, "w", encoding="utf-8") as fh:
            fh.write(text)
            fh.flush()
            os.fsync(fh.fileno())
        try:
            old = p.read_text(encoding="utf-8-sig", errors="replace")
            if old.replace("\0", "").strip():
                shutil.copyfile(p, root / (NAME + (".broken" if parse(old)[1] else ".bak")))
        except OSError:
            pass
        for wait in (0.05, 0.2, 0.5, None):   # (held a moment by another program, as above)
            try:
                os.replace(tmp, p)
                break
            except PermissionError:
                if wait is None:
                    raise
                time.sleep(wait)
    return p
