"""What's new on Blizzard's hotfix page since it was last read (2026-12-22: flasks kept their old recipes for 11 days,
because the game's files Goldfang reads never have Blizzard's server-side changes).

    python tools/hotfixes.py            # the new lines, those about gold and professions first
    python tools/hotfixes.py --read     # ...and mark them read (after checking them against our data)

What was read is kept in tools/hotfixes_read.json (a short hash a line, no text). Run it before each release.
"""
from __future__ import annotations

import hashlib
import html
import json
import re
import sys
import urllib.request
from pathlib import Path

URL = "https://worldofwarcraft.blizzard.com/en-us/news/24315281"
SEEN = Path(__file__).with_name("hotfixes_read.json")
OURS = re.compile(r"gold|silver|copper|vendor|sell|price|cost|auction|recipe|pattern|formula|schematic|\bplans\b|reagent|require|"
                  r"skill|alchem|herb|mining|ore\b|vein|node|fish|cook|enchant|tailor|leather|blacksmith|engineer|bind|bound|"
                  r"tradable|drop|loot|reputation|writ|crate|experience|level|quest|mount|riding|flight|respawn|per hour", re.I)


def lines(page: str) -> list[str]:
    """the page's list items and headings, as plain text"""
    body = re.search(r"<article.*?</article>", page, re.S | re.I)
    page = re.sub(r"<(script|style)\b.*?</\1>", " ", body.group(0) if body else page, flags=re.S | re.I)
    page = re.sub(r"</?(?:li|ul|ol|p|h\d|div|br|section)\b[^>]*>", "\n", page, flags=re.I)
    out = [re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", "", x))).strip() for x in page.split("\n")]
    return list(dict.fromkeys(x for x in out if len(x) > 12))


def key(line: str) -> str:
    return hashlib.sha1(line.lower().encode("utf-8")).hexdigest()[:12]


def new_lines(page: str, seen: set) -> tuple[list[str], list[str]]:
    """(ours, others): the lines not read yet, those about what Goldfang's data covers first"""
    fresh = [x for x in lines(page) if key(x) not in seen]
    return [x for x in fresh if OURS.search(x)], [x for x in fresh if not OURS.search(x)]


def main(argv=None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    req = urllib.request.Request(URL, headers={"User-Agent": "Mozilla/5.0 (hotfix reader)"})
    with urllib.request.urlopen(req, timeout=30) as r:
        page = r.read().decode("utf-8", "replace")
    if len(lines(page)) < 50:
        print("The page came back almost empty: nothing compared. Read it in a browser:", URL)
        return 1
    seen = set(json.loads(SEEN.read_text(encoding="utf-8"))) if SEEN.exists() else set()
    ours, others = new_lines(page, seen)
    print(f"{len(ours)} new lines to check against our data, {len(others)} others")
    for x in ours:
        print("  *", x)
    if "--read" in argv:
        SEEN.write_text(json.dumps(sorted(seen | {key(x) for x in lines(page)})), encoding="utf-8")
        print("marked read")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
