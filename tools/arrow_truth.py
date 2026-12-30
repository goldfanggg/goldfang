"""Where the arrow would turn you away from ground you've walked (2026-12-28, the owner: "find the arrow pointing the wrong
way a lot these days", 72 yards from an auctioneer up an open path in Thunder Bluff, the arrow behind them "180 yd, the way
around"). The squares a player really walked (Paths.lua) are the truth: two of them walked between nearly straight have no
wall between them, so a walking map that says "blocked" there points the arrow the wrong way.

    python -W ignore tools/arrow_truth.py <a copy of SavedVariables Goldfang.lua> [--n=400] [--min=30 --max=150]"""
from __future__ import annotations

import collections
import heapq
import math
import random
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "tools"), str(ROOT / "tests")]
GRID = 200


def walked(sv: str) -> dict:
    """{UI map: {square: set(squares walked to from it)}} of a saved file's paths"""
    text = Path(sv).read_text(encoding="utf-8", errors="replace")
    i = text.index('\n["paths"] = {')
    part = text[i:]
    out, cur = {}, None
    depth = 0
    for line in part.split("\n")[1:]:
        m = re.match(r"\[(\d+)\] = \{", line)
        if m and depth == 2:
            cur = int(m[1])
        m2 = re.match(r'\["es"\] = "([^"]*)"', line)
        if m2 and cur and cur not in out:
            g = collections.defaultdict(set)
            for k in re.findall(r"(\d+):\d+", m2[1]):
                a, b = divmod(int(k), GRID * GRID)
                g[a].add(b)
                g[b].add(a)
            out[cur] = g
        depth += line.count("{") - line.count("}")
        if depth <= 0:
            break
    return out


def pairs(g, w, lo, hi, n, rnd):
    """[(a, b, straight yards)]: walked between at most 1.2 times the straight line (squares zigzag: 1.08 at worst)"""
    sx, sy = w[3] / GRID, w[4] / GRID

    def yd(a, b):
        return math.hypot((a // GRID - b // GRID) * sx, (a % GRID - b % GRID) * sy)
    out, keys = [], sorted(g)
    for _ in range(n * 3):
        if len(out) >= n or not keys:
            break
        s = rnd.choice(keys)
        d, h, near = {s: 0.0}, [(0.0, s)], []
        while h:
            c, a = heapq.heappop(h)
            if c > d[a] or c > hi * 1.2:
                continue
            if lo <= yd(s, a) <= hi and c <= 1.2 * yd(s, a):
                near.append(a)
            for b in g[a]:
                # (a jump of 3 or more squares isn't a walk seen step by step)
                if max(abs(a // GRID - b // GRID), abs(a % GRID - b % GRID)) <= 2 and c + yd(a, b) < d.get(b, 1e9):
                    d[b] = c + yd(a, b)
                    heapq.heappush(h, (d[b], b))
        if near:
            b = rnd.choice(near)
            out.append((s, b, yd(s, b)))
    return out


def main(argv):
    import arrow_walk as AW
    opt = dict(a[2:].split("=", 1) for a in argv if a.startswith("--") and "=" in a)
    lo, hi, n = float(opt.get("min", 30)), float(opt.get("max", 150)), int(opt.get("n", 400))
    L, ns, world, *_ = AW.boot("Tauren", "Warrior")
    rnd, tot, bad = random.Random(3), 0, 0
    for m, g in sorted(walked(argv[0]).items()):
        w = world.get(m)
        if not w or w[3] > 12000:
            continue

        def spot(c):
            return (-(w[2] + (c % GRID + 0.5) / GRID * w[4]), -(w[1] + (c // GRID + 0.5) / GRID * w[3]))
        P = pairs(g, w, lo, hi, n, rnd)
        k = away = 0
        ex = []
        for a, b, d in P:
            s, e = spot(a), spot(b)
            if ns.WalkLineOpen(w[0], *s, *e) is False:
                k += 1
                p = ns.WalkPath(w[0], *s, *e, True, None)
                if isinstance(p, tuple) and p[0] and p[1] > 1.5 * d:
                    away += 1
                    ex.append((round(d), round(p[1]), round((a // GRID + .5) / 2, 1), round((a % GRID + .5) / 2, 1)))
        if len(P) >= 20:
            tot += len(P)
            bad += k
            print(f"map {m}: {len(P)} stretches walked, the walking map says blocked {k / len(P):.0%}, sent well round {away / len(P):.0%} {ex[:3]}")
    print(f"in all {tot}, blocked {bad / max(tot, 1):.1%}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
