"""Craftsman's Writs (2026-12-22, from the owner's "new methods to make gold"): 150 one-time quests on Forever, each started by a
writ you can buy, each asking for one crafted item and paying a coin pouch and trade reputation. Many cost less than the
pouch pays, and the game has no list of the ones you've done (Blizzard's hotfix notes of 8 December say so).

`python -m wowgold.writs <AddOns folder>` writes addon/Goldfang/WritData.lua from the quest data: which quest, which writ,
which item, and where it's handed in. What it all costs is worked out in the game (Writs.lua).

One item each: the quest text says "requesting 1 ..." on the five looked at (Lesser Mana Potion, Dreamless Sleep Potion,
Solid Sharpening Stone, Mithril Frag Bomb, Mithril Spurs)."""
from __future__ import annotations

import re
import sys
from pathlib import Path

from . import questie as Q

TITLE = "Craftsman's Writ: "
TIERS = {10: 1, 20: 2, 35: 3}   # the level the quest data asks -> Journeyman, Expert, Artisan
ADDON_FILE = Path(__file__).resolve().parents[1] / "addon" / "Goldfang" / "WritData.lua"


def _first(v, n):
    """the n-th part (1 first) of a row that's a list or a dict by number"""
    if isinstance(v, dict):
        return v.get(n)
    return v[n - 1] if isinstance(v, list) and len(v) >= n else None


def rows(meta: dict) -> list[tuple]:
    """[(quest, writ, item, tier, area, x, y, who), ...] by quest; a writ with a part missing is left out"""
    out = []
    for k in meta:
        g = re.fullmatch(r"X-Quest-(\d+)-S", k)
        if not g or int(g[1]) < 90000:   # (Forever's own quests)
            continue
        q, r = int(g[1]), Q._row(meta, k)
        if not isinstance(r, dict) or not str(r.get(1)).startswith(TITLE) or r.get(4) not in TIERS:
            continue
        writ = _first(Q._row(meta, f"X-Quest-{q}-2"), 3)
        asks = [x[0] for x in _first(Q._row(meta, f"X-Quest-{q}-10"), 3) or [] if isinstance(x, list) and x]
        item = [i for i in asks if i not in (writ or [])]
        ends = Q._row(meta, f"X-Quest-{q}-3")
        npc, obj = _first(ends, 1), _first(ends, 2)
        if not writ or len(item) != 1 or not (npc or obj):
            continue
        kind, who, field = ("Npc", npc[0], 7) if npc else ("Object", obj[0], 4)
        spots = Q.zone_map(Q._row(meta, f"X-{kind}-{who}-{field}"))
        name = _first(Q._row(meta, f"X-{kind}-{who}-S"), 1)
        place = next(((z, p[0]) for z, p in sorted((spots or {}).items(), key=lambda s: -len(s[1]))
                      if p and p[0][0] is not None and p[0][0] >= 0), None) if isinstance(spots, dict) else None
        if place:
            z, (x, y) = place[0], place[1][:2]
            out.append((q, writ[0], item[0], TIERS[r[4]], z, round(x, 1), round(y, 1), str(name or "")))
    return sorted(out)


def render_lua(data: list[tuple]) -> str:
    lines = []
    for r in data:
        assert not re.search(r"[,\\|\n\[\]]", r[7]), r   # (it's in a [[ ]] string, its parts split at commas)
        lines.append(",".join(f"{v:g}" if isinstance(v, float) else str(v) for v in r))
    return ("-- Craftsman's Writs: \"quest,writ,item it asks for,tier,area,x,y,who takes it\", one a line, read by Writs.lua.\n"
            "-- Generated: python -m wowgold.writs. Don't edit.\n"
            "local _, ns = ...\n"
            "ns.writData = [[\n" + "\n".join(lines) + "\n]]\n")


def main(argv=None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    data = rows(Q._meta(argv[0]))
    if len(data) < 100:
        print(f"only {len(data)} writs found: nothing written")
        return 1
    ADDON_FILE.write_text(render_lua(data), encoding="utf-8", newline="\n")
    print(f"wrote {ADDON_FILE}: {len(data)} writs")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
