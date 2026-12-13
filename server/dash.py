"""Your dashboard on goldfang.gg (2026-12-02, the owner: "a login process on the site and add dashboards for users based on
their data? That way it incentivizes users to use the companion"; then "yes go with your recommendations").

Logging in takes no password and no e-mail: the companion, which holds its install's token, asks for a one-time login
(login_start) and opens the site with it, or shows its short code to type on a phone; the site swaps either for a session
(login) that lasts SESSION_DAYS. Only hashes of the codes and sessions are kept. An account is a set of installs (one
for now; more PCs linked later, and a Battle.net login could be another way into the same account).

The dashboard (me) shows what your installs already share, beside what everyone's do (the region's published file: the
trust-weighted medians). The one thing kept for it (2026-12-03, the owner: "Dashboard is very weak ... even just more
visuals to represent the data"): a row a day of each install's totals (app.py's history), so it can show them over time.
"""
from __future__ import annotations

import gzip
import hashlib
import hmac
import json
import secrets
import statistics
from pathlib import Path

LOGIN_SECS = 600              # a login code lasts this long
SESSION_DAYS = 30             # a session lasts this long
SHORT_ALPHABET = "ABCDEFGHJKMNPQRSTVWXYZ23456789"   # (no 0/O, 1/I/L, U: typed on a phone)
SHORT_LEN = 8
MAX_FAILS_HOUR = 10           # wrong codes from one address in an hour: then 429 for the rest of it
MAX_FAILS_NET_HOUR = 60       # ...and from its network (an IPv4 /24, an IPv6 /48: one host has 65,536 /64s)
MAX_LOGINS_HOUR = 12          # login codes an account may ask for in an hour
MAX_SESSIONS = 20             # sessions an account may hold (the oldest go)
SALES_DAYS = 30               # your auctions on the dashboard: the last this many days
TOP = 12                      # rows in a list
HISTORY_DAYS = 180            # your history on the dashboard: the last this many days
MAX_PATHS = 30_000            # stretches walked sent for one map (the most walked first)
PATH_GRID = 200               # the addon's walked squares per map side (Paths.lua GRID)
# your quest times beside everyone's: how many times as long you took, in these steps (quicker on the left)
RATIO_EDGES = (0.5, 0.75, 0.9, 1.1, 1.33, 2.0)

SCHEMA = """
CREATE TABLE IF NOT EXISTS accounts (account TEXT PRIMARY KEY, created INTEGER) WITHOUT ROWID;
CREATE TABLE IF NOT EXISTS account_installs (install TEXT PRIMARY KEY, account TEXT NOT NULL, linked INTEGER) WITHOUT ROWID;
CREATE INDEX IF NOT EXISTS account_installs_account ON account_installs (account);
CREATE TABLE IF NOT EXISTS logins (code_hash TEXT PRIMARY KEY, short_hash TEXT, account TEXT NOT NULL, made INTEGER,
                                   expires INTEGER) WITHOUT ROWID;
CREATE INDEX IF NOT EXISTS logins_short ON logins (short_hash);
CREATE TABLE IF NOT EXISTS sessions (sid_hash TEXT PRIMARY KEY, account TEXT NOT NULL, created INTEGER, expires INTEGER)
                                     WITHOUT ROWID;
CREATE INDEX IF NOT EXISTS sessions_account ON sessions (account);
CREATE TABLE IF NOT EXISTS login_fails (ip_hash TEXT, t INTEGER);
CREATE INDEX IF NOT EXISTS login_fails_ip ON login_fails (ip_hash, t);
CREATE TABLE IF NOT EXISTS login_log (account TEXT, t INTEGER);
CREATE INDEX IF NOT EXISTS login_log_account ON login_log (account, t);
"""


def _h(s: str, key: bytes | None = None) -> str:
    """a code's or session's hash: keyed with the server's key when there is one (2026-12-02, the security review: a short
    code has 39 bits, so a plain hash in a copy of the database gave the live ones back in seconds)"""
    if key:
        return hmac.new(key, b"dash:" + s.encode(), hashlib.sha256).hexdigest()
    return hashlib.sha256(s.encode()).hexdigest()


def _short() -> str:
    return "".join(secrets.choice(SHORT_ALPHABET) for _ in range(SHORT_LEN))


def _norm_short(s: str) -> str:
    """a typed short code as it was made: capitals, no spaces or dashes"""
    return "".join(ch for ch in str(s or "").upper() if ch.isalnum())


def account_of(c, install: str, now: int) -> str:
    """the install's account, made the first time"""
    row = c.execute("SELECT account FROM account_installs WHERE install=?", (install,)).fetchone()
    if row:
        return row[0]
    account = secrets.token_hex(12)
    c.execute("INSERT INTO accounts VALUES (?,?)", (account, now))
    c.execute("INSERT INTO account_installs VALUES (?,?,?)", (install, account, now))
    return account


def login_start(c, install: str, now: int, key: bytes | None = None) -> tuple[int, dict]:
    """(status, answer): a one-time login for an install the caller has checked (its token): {code, short, expires}"""
    account = account_of(c, install, now)
    # (every one asked for counts, used or not: 2026-12-02, the security review: a used one's row goes, so the count of
    # rows let an install make sessions without end)
    n = c.execute("SELECT COUNT(*) FROM login_log WHERE account=? AND t > ?", (account, now - 3600)).fetchone()[0]
    if n >= MAX_LOGINS_HOUR:
        return 429, {"error": "too many logins just now: try again in a while"}
    c.execute("INSERT INTO login_log VALUES (?,?)", (account, now))
    code, short = secrets.token_urlsafe(32), _short()
    c.execute("INSERT INTO logins VALUES (?,?,?,?,?)", (_h(code, key), _h(short, key), account, now, now + LOGIN_SECS))
    return 200, {"ok": True, "code": code, "short": short[:4] + "-" + short[4:], "expires": LOGIN_SECS}


def _too_many(c, ip_h: str, net_h: str, now: int) -> bool:
    if ip_h and c.execute("SELECT COUNT(*) FROM login_fails WHERE ip_hash=? AND t > ?",
                          (ip_h, now - 3600)).fetchone()[0] >= MAX_FAILS_HOUR:
        return True
    return bool(net_h) and c.execute("SELECT COUNT(*) FROM login_fails WHERE ip_hash=? AND t > ?",
                                     ("net:" + net_h, now - 3600)).fetchone()[0] >= MAX_FAILS_NET_HOUR


def login(c, body: bytes, ip_h: str, now: int, net_h: str = "", key: bytes | None = None) -> tuple[int, dict]:
    """(status, answer): a login code (the link's) or short code (typed) swapped for a session: {session, expires}.
    A right code always works; wrong ones are counted per address and per network, and past the limit only wrong ones
    are refused outright (2026-12-02, the security review: the limit came first, so someone else on your address, a
    shared one at a university or a phone network, could lock you out for an hour)"""
    try:
        b = json.loads(body or b"{}")
    except ValueError:
        return 400, {"error": "bad body"}
    if not isinstance(b, dict):
        return 400, {"error": "bad body"}
    code, short = b.get("code"), b.get("short")
    row = None
    blocked = _too_many(c, ip_h, net_h, now)
    if isinstance(code, str) and 20 <= len(code) <= 100:
        row = c.execute("SELECT code_hash, account, expires FROM logins WHERE code_hash=?", (_h(code, key),)).fetchone()
    elif isinstance(short, str) and len(short) <= 20 and not blocked:   # (past the limit, no more guessing short codes)
        s = _norm_short(short)
        if len(s) == SHORT_LEN:
            row = c.execute("SELECT code_hash, account, expires FROM logins WHERE short_hash=?", (_h(s, key),)).fetchone()
    if not row or row[2] < now:
        if blocked:
            return 429, {"error": "too many wrong codes: try again in an hour"}
        if ip_h:
            c.execute("INSERT INTO login_fails VALUES (?,?)", (ip_h, now))
        if net_h:
            c.execute("INSERT INTO login_fails VALUES (?,?)", ("net:" + net_h, now))
        return 403, {"error": "that code isn't right, or it's over 10 minutes old: open the dashboard from the companion again"}
    c.execute("DELETE FROM logins WHERE code_hash=?", (row[0],))   # (once)
    session = secrets.token_urlsafe(32)
    sid = _h(session, key)
    c.execute("INSERT INTO sessions VALUES (?,?,?,?)", (sid, row[1], now, now + SESSION_DAYS * 86400))
    # (the oldest sessions go past MAX_SESSIONS; never the one just made: 2026-12-02, the security review, a tie on the
    # second took it)
    c.execute("DELETE FROM sessions WHERE account=? AND sid_hash != ? AND sid_hash NOT IN (SELECT sid_hash FROM sessions "
              "WHERE account=? AND sid_hash != ? ORDER BY created DESC LIMIT ?)", (row[1], sid, row[1], sid, MAX_SESSIONS - 1))
    return 200, {"ok": True, "session": session, "expires": SESSION_DAYS * 86400}


def _bearer(auth: str) -> str | None:
    if not auth or auth[:7].lower() != "bearer ":
        return None
    sid = auth[7:].strip()
    return sid if 20 <= len(sid) <= 100 else None


def session_account(c, auth: str, now: int, key: bytes | None = None) -> str | None:
    """the account of an "Authorization: Bearer <session>" header, or None"""
    sid = _bearer(auth)
    if not sid:
        return None
    row = c.execute("SELECT account, expires FROM sessions WHERE sid_hash=?", (_h(sid, key),)).fetchone()
    return row[0] if row and row[1] >= now else None


ADMINS_KEY = "admins"   # meta: the installs whose accounts may open the admin page (JSON list; --admin adds one)


def admin_installs(c) -> list[str]:
    row = c.execute("SELECT v FROM meta WHERE k=?", (ADMINS_KEY,)).fetchone()
    try:
        got = json.loads(row[0]) if row else []
    except ValueError:
        return []
    return [str(i) for i in got if isinstance(i, str)]


def is_admin(c, account: str | None) -> bool:
    """an account the author marked (2026-12-11, the owner: "can we add an admin dashboard to the site where I can skim
    through and click accept?"): one of its installs is in meta's admins. Only the author's own command adds one"""
    if not account:
        return False
    admins = set(admin_installs(c))
    return bool(admins) and any(i in admins for (i,) in
                                c.execute("SELECT install FROM account_installs WHERE account=?", (account,)))


def logout(c, auth: str, key: bytes | None = None) -> None:
    sid = _bearer(auth)
    if sid:
        c.execute("DELETE FROM sessions WHERE sid_hash=?", (_h(sid, key),))


def end_sessions(c, install: str) -> None:
    """an install left out (--block): its account's sessions end"""
    c.execute("DELETE FROM sessions WHERE account IN (SELECT account FROM account_installs WHERE install=?)", (install,))


def prune(c, now: int) -> None:
    c.execute("DELETE FROM logins WHERE expires < ?", (now,))
    c.execute("DELETE FROM sessions WHERE expires < ?", (now,))
    c.execute("DELETE FROM login_fails WHERE t < ?", (now - 3600,))
    c.execute("DELETE FROM login_log WHERE t < ?", (now - 3600,))


_pub_cache: dict = {}   # region -> (mtime, the published file parsed): read once each time the hourly publish changes it


def _published(pub: Path, region: str) -> dict:
    p = pub / f"{region}.json.gz"
    if not (region and region.isalpha() and p.is_file()):
        return {}
    try:
        mt = p.stat().st_mtime
        hit = _pub_cache.get(region)
        if hit and hit[0] == mt:
            return hit[1]
        d = json.loads(gzip.decompress(p.read_bytes()))
        _pub_cache[region] = (mt, d)
        return d
    except (OSError, ValueError):
        return {}


def _band_label(level) -> str:
    lv = int(level or 0)
    return "1-29" if lv < 30 else "30-49" if lv < 50 else "50-60"


def me(c, account: str, pub: Path, now: int) -> dict:
    """your dashboard: what your installs share, each beside everyone's (the published medians)"""
    installs = [i for (i,) in c.execute("SELECT install FROM account_installs WHERE account=?", (account,))]
    q = ",".join("?" * len(installs))
    if not installs:
        return {"ok": True, "installs": 0}
    first = c.execute(f"SELECT MIN(first), MAX(last) FROM installs WHERE install IN ({q})", installs).fetchone()
    row = c.execute(f"SELECT region FROM uploads WHERE install IN ({q}) AND region IS NOT NULL ORDER BY t DESC LIMIT 1",
                    installs).fetchone()
    region = row[0] if row else None
    everyone = _published(pub, region) if region else {}
    out = {"ok": True, "installs": len(installs), "region": region, "since": first[0], "last": first[1], "at": now,
           "contributors": everyone.get("contributors")}

    # the week: each character's gold an hour out in the world, beside everyone's in its band ("How you compare")
    week = []
    for band, earned, hours in c.execute(f"SELECT band, earned, hours FROM week WHERE install IN ({q}) ORDER BY band DESC",
                                         installs):
        if hours and hours > 0:
            week.append({"band": band, "earned": earned, "hours": round(hours, 1), "gph": int(earned / hours),
                         "label": _band_label(band)})
    out["week"] = week
    out["compare"] = everyone.get("compare") or {}

    # gold and XP an hour by zone and what you were doing, beside everyone's in the same zone, band and activity
    theirs = {(r["zone"], r["band"], r["kind"]): r for r in everyone.get("rates") or []}
    rates = {}
    for zone, band, kind, hours, gold, xp in c.execute(
            f"SELECT zone, band, kind, hours, gold, xp FROM rates WHERE install IN ({q})", installs):
        r = rates.setdefault((zone, band, kind), [0.0, 0, 0])
        r[0] += hours or 0
        r[1] += gold or 0
        r[2] += xp or 0
    out["rates"] = sorted(({"zone": z, "band": b, "kind": k, "hours": round(h, 1), "gph": int(g / h), "xph": int(x / h),
                            "everyone": ({"gph": theirs[(z, b, k)]["gph"], "xph": theirs[(z, b, k)]["xph"],
                                          "installs": theirs[(z, b, k)]["installs"]} if (z, b, k) in theirs else None)}
                           for (z, b, k), (h, g, x) in rates.items() if h >= 0.25), key=lambda r: -r["hours"])[:TOP * 2]

    # kill pace: seconds a kill by class and band, beside everyone's
    theirs = {(r["cls"], r["band"]): r for r in everyone.get("pace") or []}
    out["pace"] = [{"cls": cls, "band": band, "kills": kills, "mean": round(mean, 1), "median": round(median, 1),
                    "everyone": ({"median": theirs[(cls, band)].get("median"), "installs": theirs[(cls, band)].get("installs")}
                                 if (cls, band) in theirs else None)}
                   for cls, band, kills, mean, median in c.execute(
                       f"SELECT cls, band, kills, mean, median FROM pace WHERE install IN ({q}) ORDER BY band", installs)]

    # quests you've timed: your middle time beside everyone's; the ones you were quickest and slowest at
    times = everyone.get("questtimes") or {}
    mine = {}
    for quest, mins in c.execute(f"SELECT quest, minutes FROM learn_quests WHERE install IN ({q}) AND minutes IS NOT NULL",
                                 installs):
        vals = [int(v) for v in str(mins).split(",") if v.isdigit() and int(v) > 0]
        if vals:
            mine[quest] = statistics.median(vals)
    rows = [{"quest": qq, "mins": round(m, 1), "everyone": times[str(qq)][0] if str(qq) in times else None}
            for qq, m in mine.items()]
    vs = [r for r in rows if r["everyone"]]
    vs.sort(key=lambda r: r["mins"] / max(r["everyone"], 0.5))
    ratio = lambda r: r["mins"] / max(r["everyone"], 0.5)
    out["quests"] = {"timed": len(rows), "compared": len(vs),
                     "quickest": [r for r in vs if ratio(r) < 1][:TOP // 2],            # (quicker than most players)
                     "slowest": [r for r in vs[::-1] if ratio(r) > 1][:TOP // 2],       # (slower than most)
                     "median_ratio": round(statistics.median([r["mins"] / max(r["everyone"], 0.5) for r in vs]), 2) if vs else None}
    steps = [0] * (len(RATIO_EDGES) + 1)   # (how many quests took you each step of everyone's time, quicker first)
    for r in vs:
        steps[sum(1 for e in RATIO_EDGES if ratio(r) >= e)] += 1
    out["quests"]["ratio_steps"] = {"edges": list(RATIO_EDGES), "n": steps}

    # your auctions over the last SALES_DAYS: sold, expired, cancelled and the gold they made, by item
    # (a sale's day is the epoch second its day began, as the companion sends it: share.bundle. 2026-12-03: this was
    # compared with a day number, so every sale ever counted, not the last SALES_DAYS)
    day0 = (now // 86400 - SALES_DAYS) * 86400
    items = {}
    for item, unit, result, n in c.execute(
            f"SELECT item, unit, result, n FROM sales WHERE install IN ({q}) AND day >= ?", (*installs, day0)):
        r = items.setdefault(item, {"item": item, "sold": 0, "expired": 0, "cancelled": 0, "gold": 0})
        key = {"s": "sold", "e": "expired", "c": "cancelled"}[result]
        r[key] += n
        if result == "s" and unit and unit > 0:
            r["gold"] += unit * n
    lst = sorted(items.values(), key=lambda r: -r["gold"])
    total = {k: sum(r[k] for r in lst) for k in ("sold", "expired", "cancelled", "gold")}
    out["sales"] = {"days": SALES_DAYS, "total": total, "items": lst[:TOP]}

    extra(c, installs, q, out, now)

    # what you share (the companion's settings: each part fills a part of this page)
    out["shared"] = {k: bool(c.execute(f"SELECT 1 FROM {t} WHERE install IN ({q}) LIMIT 1", installs).fetchone())
                     for k, t in (("gold", "rates"), ("week", "week"), ("pace", "pace"), ("quests", "learn_quests"),
                                  ("auctions", "sales"), ("prices", "scans"))}
    return out


def extra(c, installs: list, q: str, out: dict, now: int) -> None:
    """the dashboard's charts (2026-12-03): totals, where the time went, quests by level, kills and loot, gathering,
    auctions a day, your history, your characters on the leaderboard, your reports and where you've walked"""
    # totals out in the world, and by what you were doing (out in the open, in dungeons)
    kinds = []
    for kind, h, g, x in c.execute(f"SELECT kind, SUM(hours), SUM(gold), SUM(xp) FROM rates WHERE install IN ({q}) "
                                   "GROUP BY kind ORDER BY 2 DESC", installs):
        if h:
            kinds.append({"kind": kind, "hours": round(h, 1), "gold": int(g or 0), "xp": int(x or 0)})
    out["kinds"] = kinds
    qn, qx, qg = c.execute(f"SELECT COUNT(DISTINCT quest), COALESCE(SUM(xp), 0), COALESCE(SUM(money), 0) FROM quests "
                           f"WHERE install IN ({q})", installs).fetchone()
    kn = c.execute(f"SELECT COALESCE(SUM(corpses), 0) FROM kills WHERE install IN ({q})", installs).fetchone()[0]
    out["totals"] = {"hours": round(sum(k["hours"] for k in kinds), 1), "gold": sum(k["gold"] for k in kinds),
                     "xp": sum(k["xp"] for k in kinds), "quests": qn, "quest_xp": int(qx), "quest_gold": int(qg), "kills": int(kn)}

    # quests done by level band (5 levels), and your quest times beside everyone's in steps
    by = {}
    for band, n, x, g in c.execute(f"SELECT band, COUNT(*), SUM(xp), SUM(money) FROM quests WHERE install IN ({q}) "
                                   "AND band IS NOT NULL GROUP BY band", installs):
        b = by.setdefault(int(band) // 5 * 5, [0, 0, 0])
        b[0] += n
        b[1] += int(x or 0)
        b[2] += int(g or 0)
    qd = out.setdefault("quests", {})
    qd["by_band"] = [{"band": b, "n": v[0], "xp": v[1], "gold": v[2]} for b, v in sorted(by.items())]

    # kills, loot and gathering: the most first
    out["kills"] = [{"npc": npc, "n": int(n)} for npc, n in c.execute(
        f"SELECT npc, SUM(corpses) FROM kills WHERE install IN ({q}) GROUP BY npc ORDER BY 2 DESC LIMIT ?", (*installs, TOP))]
    out["drops"] = [{"item": item, "n": int(n)} for item, n in c.execute(
        f"SELECT item, SUM(qty) FROM drops WHERE install IN ({q}) GROUP BY item ORDER BY 2 DESC LIMIT ?", (*installs, TOP))]
    out["nodes"] = [{"zone": zone, "item": item, "n": int(n)} for zone, item, n in c.execute(
        f"SELECT zone, item, SUM(qty) FROM nodes WHERE install IN ({q}) GROUP BY zone, item ORDER BY 3 DESC LIMIT ?",
        (*installs, TOP))]

    # your auctions a day, over the same days as the list
    day0 = (now // 86400 - SALES_DAYS) * 86400   # (the epoch second a day began: as above)
    days = {}
    for day, unit, result, n in c.execute(f"SELECT day, unit, result, n FROM sales WHERE install IN ({q}) AND day >= ?",
                                          (*installs, day0)):
        d = days.setdefault(day // 86400, {"day": day // 86400, "gold": 0, "sold": 0, "expired": 0, "cancelled": 0})
        d[{"s": "sold", "e": "expired", "c": "cancelled"}[result]] += n
        if result == "s" and unit and unit > 0:
            d["gold"] += unit * n
    out.setdefault("sales", {})["by_day"] = [days[k] for k in sorted(days)]

    # your history: each day's totals, an install that didn't send that day counted at its last ones
    rows = {}
    for inst, day, *v in c.execute(f"SELECT install, day, quests, xp, kills, hours, gold, week_earned, week_hours, band "
                                   f"FROM history WHERE install IN ({q}) ORDER BY day", installs):
        rows.setdefault(inst, []).append((day, v))
    all_days = sorted({d for xs in rows.values() for d, _ in xs if d > now // 86400 - HISTORY_DAYS})
    hist, at = [], {i: -1 for i in rows}
    for day in all_days:
        t = [0, 0, 0, 0.0, 0, 0, 0.0, None]
        for inst, xs in rows.items():
            while at[inst] + 1 < len(xs) and xs[at[inst] + 1][0] <= day:
                at[inst] += 1
            if at[inst] >= 0:
                v = xs[at[inst]][1]
                for i in range(7):
                    t[i] += v[i] or 0
                if v[7] is not None:
                    t[7] = max(t[7] or 0, v[7])
        hist.append({"day": day, "quests": t[0], "xp": t[1], "kills": t[2], "hours": round(t[3], 1), "gold": t[4],
                     "week_earned": t[5], "week_hours": round(t[6], 1), "band": t[7]})
    out["history"] = hist

    # your characters on the leaderboard (only those you put on it, as it shows them)
    out["board"] = [{"name": name, "level": level, "earned": earned, "hours": round(hours or 0, 1), "streak": streak,
                     "state": state or "pending"}
                    for name, level, earned, hours, streak, state in c.execute(
                        f"SELECT b.name, b.level, b.earned, b.hours, b.streak, n.state FROM board b LEFT JOIN names n "
                        f"ON n.name = b.name WHERE b.install IN ({q}) ORDER BY b.earned DESC", installs)]

    # your reports (what you wrote, when; the newest first)
    out["reports"] = [{"t": t, "kind": kind, "version": version, "what": what} for t, kind, version, what in c.execute(
        f"SELECT t, kind, version, what FROM reports WHERE install IN ({q}) ORDER BY t DESC LIMIT 10", installs)]

    # where you've walked: the maps, the most walked first (their stretches: paths())
    out["walked"] = [{"map": m, "stretches": int(n), "times": int(t)} for m, n, t in c.execute(
        f"SELECT map, COUNT(*), SUM(n) FROM learn_paths WHERE install IN ({q}) GROUP BY map ORDER BY 3 DESC", installs)]


def paths(c, account: str, map_id: int) -> dict:
    """your dashboard's map: [[square, square, times]] the account's installs walked on one map (PATH_GRID squares a
    side, a square x * PATH_GRID + y), the most walked first"""
    installs = [i for (i,) in c.execute("SELECT install FROM account_installs WHERE account=?", (account,))]
    if not installs:
        return {"ok": True, "map": map_id, "grid": PATH_GRID, "edges": []}
    q = ",".join("?" * len(installs))
    edges = [[a, b, int(n)] for a, b, n in c.execute(
        f"SELECT a, b, SUM(n) FROM learn_paths WHERE install IN ({q}) AND map=? GROUP BY a, b ORDER BY 3 DESC LIMIT ?",
        (*installs, map_id, MAX_PATHS))]
    return {"ok": True, "map": map_id, "grid": PATH_GRID, "edges": edges}
