"""Goldfang's slow moments in game, as the companion keeps and shows them (2026-12-06, the owner: "is there a way we can
pre-emptively do something to detect that it will stutter?" -> "yes do all three"). The addon times its own work
(addon/Goldfang/Speed.lua) and notes in GoldfangDB.speed each handler, pass or frame update that took over 5 ms in one go:
its tag, the worst, how many times, when last, and what you were doing at its worst few. Each run the companion reads
that list (ingest) into addon_slow, replacing what was there (the game's list is the one kept: a reset there clears it
here), and the window's home page shows the worst few (Api.state's "slow").

Shared with error reports (2026-12-06, share.PARTS["errors"]: on unless turned off, under "Share my game data"): each
upload carries the list as it is (share_rows), for the Goldfang team (the share server's --slow), never published. A row
is the version, the tag, the worst ms and how many times, and at the worst only: the 5-level band, the zone, in a fight
or not, the guide step's kind, how many quests in the log and quest items in the bags. No times, no names: a tag or zone
with one of your characters' names (or a folder, BattleTag or email) in it has it taken out, or the zone goes."""
from __future__ import annotations

import json
import re

TABLE = """CREATE TABLE IF NOT EXISTS addon_slow (
    tag TEXT PRIMARY KEY, worst REAL NOT NULL, n INTEGER NOT NULL, last INTEGER, version TEXT, doing TEXT NOT NULL DEFAULT '[]'
) WITHOUT ROWID"""
MAX_ROWS = 60   # (the addon keeps 40 tags; a hand-edited file can't fill the database)
# what the share server takes (server.app's SLOW_TAG_RE and the rest: a test keeps them agreeing); a row it wouldn't is
# left out here, so one odd tag can't hold the whole upload up
TAG_RE = re.compile(r"^[A-Za-z0-9 _.:#,'()/<>+&-]{1,120}$")
VERSION_RE = re.compile(r"^[A-Za-z0-9.+-]{1,20}$")
KIND_RE = re.compile(r"^[a-z]{1,8}$")


def _rows(x) -> list:
    if isinstance(x, list):
        return x
    if isinstance(x, dict):
        return [x[k] for k in sorted(k for k in x if isinstance(k, int))]
    return []


def _num(v):
    return v if isinstance(v, (int, float)) and not isinstance(v, bool) else None


def ingest(con, db: dict) -> dict:
    """GoldfangDB.speed into addon_slow (nothing there, an addon from before it: the table as it was).
    {"slow_spots": n, "slow_worst": "tag 13.2 ms"} for the run log"""
    con.execute(TABLE)
    speed = db.get("speed") if isinstance(db, dict) else None
    if not isinstance(speed, dict):
        return {}
    tags = speed.get("tags") if isinstance(speed.get("tags"), dict) else {}
    rows = []
    for tag, r in tags.items():
        if not isinstance(r, dict) or _num(r.get("worst")) is None:
            continue
        doing = []
        for e in _rows(r.get("w")):
            if isinstance(e, dict):
                doing.append({k: e[k] for k in ("ms", "t", "z", "c", "k", "l", "q", "lv")
                              if isinstance(e.get(k), (int, float, str)) and not isinstance(e.get(k), bool)})
        rows.append((str(tag)[:120], float(r["worst"]), int(_num(r.get("n")) or 1), _num(r.get("last")),
                     str(r["v"])[:20] if isinstance(r.get("v"), str) else None, json.dumps(doing[:5])))
    rows.sort(key=lambda x: -x[1])
    con.execute("DELETE FROM addon_slow")
    con.executemany("INSERT OR REPLACE INTO addon_slow VALUES (?,?,?,?,?,?)", rows[:MAX_ROWS])
    out = {"slow_spots": len(rows[:MAX_ROWS])}
    if rows:
        out["slow_worst"] = f"{rows[0][0]} {rows[0][1]:.1f} ms ({rows[0][2]}x)"
    return out


def top(con, n: int = 3) -> list[dict]:
    """the worst n: [{tag, worst, n, last, version}] (no table yet: [])"""
    try:
        cur = con.execute("SELECT tag, worst, n, last, version FROM addon_slow ORDER BY worst DESC, tag LIMIT ?", (n,))
    except Exception:  # noqa: BLE001  (a database from before it)
        return []
    return [{"tag": t, "worst": w, "n": c, "last": at, "version": v} for t, w, c, at, v in cur]


def _int(v, lo: int, hi: int):
    return int(v) if isinstance(v, (int, float)) and not isinstance(v, bool) and lo <= v <= hi else None


def share_rows(con, names: list) -> list:
    """the upload's "slow" (share.bundle): [version, tag, worst ms, times, band, zone, fight 1/0, step kind, quests in the
    log, quest items], the worst first; your characters' names (and folders, BattleTags, emails) out of the tag, and a
    zone that had one dropped. [] with no table yet"""
    from .share import _band, clean_error
    try:
        rows = con.execute("SELECT tag, worst, n, version, doing FROM addon_slow ORDER BY worst DESC, tag LIMIT ?",
                           (MAX_ROWS,)).fetchall()
    except Exception:  # noqa: BLE001  (a database from before it)
        return []
    out = []
    for tag, worst, n, version, doing in rows:
        tag = clean_error(str(tag), names, 120).strip()
        if not TAG_RE.match(tag) or not isinstance(worst, (int, float)):
            continue
        try:
            w = json.loads(doing or "[]")
        except ValueError:
            w = []
        e = w[0] if w and isinstance(w[0], dict) else {}
        zone = e.get("z") if isinstance(e.get("z"), str) else None
        if zone is not None:
            zone = zone.strip()[:64]
            if not zone or clean_error(zone, names, 64) != zone:
                zone = None
        lv = _int(e.get("lv"), 1, 60)
        kind = e.get("k") if isinstance(e.get("k"), str) and KIND_RE.match(e["k"]) else None
        out.append([version if isinstance(version, str) and VERSION_RE.match(version) else None, tag,
                    round(min(max(float(worst), 0.0), 60000.0), 1), min(max(int(n or 1), 1), 10 ** 7), _band(lv) if lv else None, zone,
                    (1 if e.get("c") else 0) if e else None, kind, _int(e.get("l"), 0, 1000), _int(e.get("q"), 0, 100000)])
    return out


def words(rows: list[dict]) -> str:
    """one line: "QUEST_LOG_UPDATE 13.2 ms (83 times) · Next box 6.1 ms (once)" """
    return " · ".join(f"{r['tag']} {r['worst']:.1f} ms ({'once' if r['n'] == 1 else str(r['n']) + ' times'})" for r in rows)


def main() -> int:
    """python -m wowgold.slowspots: the list as the companion last read it"""
    from .companion import home, read_db
    try:
        with read_db(home()) as con:
            rows = top(con, MAX_ROWS)
    except FileNotFoundError:
        rows = []
    if not rows:
        print("No slow moments on record (the addon lists any over 5 ms in Details > Settings > Help > Speed).")
    for r in rows:
        print(f"{r['worst']:6.1f} ms  {r['n']:5d}x  {r['tag']}" + (f"  ({r['version']})" if r["version"] else ""))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
